// The whole firmware on a simulated board: smart_bin.ino, esp32_hardware.cpp and
// bin_controller.cpp exactly as they go on the ESP32, with the real AccelStepper library.
// Only Arduino.h, HX711.h and ESP32Servo.h are stand-ins (test/fake_arduino).
//
// Around the board, a small model of the bin:
//   - the 28BYJ-48 follows the coil pattern on IN1 to IN4, half-step by half-step; a jump of
//     more than one half-step is a skipped step
//   - the floor follows the servo at MG996R speed under load (60 degrees in 0.2 s); when it is open more than
//     45 degrees the item falls into the bin under the chute (or between two bins)
//   - the load cell gives 10 samples per second; a new item bounces for 0.3 s, the floor shakes
//     for 0.3 s after closing; its real factor is 462 counts per gram (config.h guesses 420)
//   - with the HX711 unplugged, its DT pin floats: without a pull-up it reads like random samples
//   - flash memory (Preferences) that keeps its values through a simulated reset
//   - bytes from the laptop arrive at 115200 baud
//
// Build and run (tests/test_firmware.py does this; ACCEL = AccelStepper's src folder):
//   c++ -std=c++17 -DARDUINO=100 -I test/fake_arduino -I smart_bin -I $ACCEL test/board_test.cpp \
//       smart_bin/esp32_hardware.cpp smart_bin/bin_controller.cpp $ACCEL/AccelStepper.cpp -o b
//   ./b                  power on at 0
//   ./b 4279967296       power on 15 s before micros() wraps (71.6 minutes)
//   ./b 4294947296000    power on 20 s before millis() wraps (49.7 days)

#include <Arduino.h>

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <map>
#include <new>
#include <string>
#include <utility>
#include <vector>

#include "smart_bin.ino"   // setup(), loop() and the globals, as the Arduino IDE builds them

// ---------- the simulated bin ----------

namespace sim {

uint64_t us = 0;                  // time in microseconds
const uint64_t LOOP_US = 5;       // one pass of loop() on the ESP32

struct Item {
  bool present = false;
  float grams = 0;
  bool metal = false;
  bool flat = false;              // too flat for the IR sensor
  bool jammed = false;            // does not fall when the floor opens
  uint64_t placedAt = 0;
};
Item item;
float dust = 0;                   // dirt on the floor
bool scalePlugged = true;
const double TRUE_FACTOR = 462.0;
const long RAW_OFFSET = 81234;
uint64_t nextSample = 0;
int noiseSign = 1;

uint8_t modes[40];
uint8_t levels[40];

// chute motor
long motorPos = 0;                // half-steps, where the chute really is
int motorPhase = 0;
bool energized = false;
long moveFrom = 0;
long maxMove = 0;
uint64_t lastStep = 0;
bool lastStepValid = false;
uint64_t minInterval = UINT64_MAX;
long stepsTotal = 0;

// floor
int servoCmd = -1;
double floorAngle = FLOOR_CLOSED_DEG;
bool floorWasOpen = false;
uint64_t shakeUntil = 0;
int servoWrites = 0;

std::vector<int> landings;        // bin each item fell into, 0 = between two bins

std::deque<std::pair<uint64_t, char>> rx;
std::string tx;
std::vector<std::pair<uint64_t, std::string>> lines;
size_t taken = 0;

std::map<std::string, double> flash;   // what the ESP saved with Preferences
int flashWrites = 0;

int problems = 0;
std::vector<std::string> problemLog;

void problem(const std::string& what) {
  problems++;
  if (problemLog.size() < 20) problemLog.push_back(what + " at " + std::to_string(us / 1000) + " ms");
}

// The simulated motor turns once every CHUTE_STEPS_PER_REV half-steps, as config.h says.
const double BIN_DEG[4] = {CHUTE_BIN1_DEG, CHUTE_BIN2_DEG, CHUTE_BIN3_DEG, CHUTE_BIN4_DEG};

double chuteAngle() {
  double a = std::fmod((double)motorPos / CHUTE_STEPS_PER_REV * 360.0, 360.0);
  return a < 0 ? a + 360.0 : a;
}

double degreesFrom(int bin) {           // how far the chute really is from a bin
  double d = std::fabs(chuteAngle() - BIN_DEG[bin - 1]);
  return std::min(d, 360.0 - d);
}

int binUnderChute() {                   // within half a degree (a half-step is 0.09 degrees)
  for (int b = 1; b <= 4; b++)
    if (degreesFrom(b) < 0.5) return b;
  return 0;
}

// coil pattern (1 = IN1, 2 = IN2, 4 = IN3, 8 = IN4) -> half-step phase of the 28BYJ-48
const int PHASE_OF[16] = {-1, 0, 2, 1, 4, -1, 3, -1, 6, 7, -1, -1, 5, -1, -1, -1};

void sampleMotor() {
  int pattern = (levels[PIN_STEPPER_IN1] ? 1 : 0) | (levels[PIN_STEPPER_IN2] ? 2 : 0) |
                (levels[PIN_STEPPER_IN3] ? 4 : 0) | (levels[PIN_STEPPER_IN4] ? 8 : 0);
  if (pattern == 0) {
    // the rotor needs about a millisecond to follow a step: current cut sooner, it stops short
    if (energized && lastStepValid && us - lastStep < 5000)
      problem("coils off " + std::to_string(us - lastStep) + " us after the last step: the rotor does not get there");
    energized = false;
    return;
  }
  int phase = PHASE_OF[pattern];
  if (phase < 0) {
    problem("coil pattern that is not a half-step: " + std::to_string(pattern));
    return;
  }
  if (!energized) {
    energized = true;
    moveFrom = motorPos;
    lastStepValid = false;
  }
  int d = (phase - motorPhase + 8) % 8;
  if (d == 0) return;
  if (d == 1) {
    motorPos++;
  } else if (d == 7) {
    motorPos--;
  } else {
    problem("the motor would skip: jumped " + std::to_string(d) + " half-steps");
  }
  motorPhase = phase;
  stepsTotal++;
  if (lastStepValid && us - lastStep < minInterval) minInterval = us - lastStep;
  lastStep = us;
  lastStepValid = true;
  long moved = labs(motorPos - moveFrom);
  if (moved > maxMove) maxMove = moved;
}

void physics(uint64_t dt) {
  double deg = 300.0 * (double)dt / 1e6;   // MG996R under load: 60 degrees in 0.2 s
  if (servoCmd >= 0) {
    if (floorAngle < servoCmd) floorAngle = std::min<double>(servoCmd, floorAngle + deg);
    if (floorAngle > servoCmd) floorAngle = std::max<double>(servoCmd, floorAngle - deg);
  }
  bool open = floorAngle >= 45;
  if (open && item.present && !item.jammed) {
    item.present = false;
    if (energized) problem("the item fell while the chute was moving");
    landings.push_back(binUnderChute());
  }
  if (open) floorWasOpen = true;
  if (floorWasOpen && floorAngle <= FLOOR_CLOSED_DEG + 0.01) {
    floorWasOpen = false;
    shakeUntil = us + 300000;
  }
}

void advance(uint64_t dt) {
  us += dt;
  physics(dt);
  sampleMotor();
}

}  // namespace sim

// ---------- what the firmware sees: Arduino, HX711, servo ----------

FakeSerial Serial;

unsigned long millis() { return (unsigned long)(uint32_t)(sim::us / 1000); }
unsigned long micros() { return (unsigned long)(uint32_t)sim::us; }
void delay(unsigned long ms) { sim::advance(ms ? (uint64_t)ms * 1000 : 10); }
void delayMicroseconds(unsigned int d) { sim::advance(d); }
void yield() { sim::advance(1); }

void pinMode(uint8_t pin, uint8_t mode) {
  if (pin < 40) sim::modes[pin] = mode;
}

void digitalWrite(uint8_t pin, uint8_t level) {
  if (pin >= 40) return;
  if (sim::modes[pin] != OUTPUT) sim::problem("digitalWrite to pin " + std::to_string(pin) + " that is not an OUTPUT");
  sim::levels[pin] = level ? 1 : 0;
}

int digitalRead(uint8_t pin) {
  if (pin >= 40 || sim::modes[pin] != INPUT_PULLUP) sim::problem("digitalRead of pin " + std::to_string(pin) + " without INPUT_PULLUP");
  if (pin == PIN_IR) return sim::item.present && !sim::item.flat ? LOW : HIGH;     // FC-51: LOW = sees something
  if (pin == PIN_METAL) return sim::item.present && sim::item.metal ? LOW : HIGH;  // PC817 pulls LOW
  sim::problem("digitalRead of unknown pin " + std::to_string(pin));
  return HIGH;
}

void FakeSerial::begin(unsigned long baud) {
  if (baud != 115200) sim::problem("baud rate " + std::to_string(baud));
}

int FakeSerial::available() {
  int n = 0;
  for (const auto& b : sim::rx) {
    if (b.first > sim::us) break;
    n++;
  }
  return n;
}

int FakeSerial::read() {
  if (sim::rx.empty() || sim::rx.front().first > sim::us) return -1;
  char c = sim::rx.front().second;
  sim::rx.pop_front();
  return (unsigned char)c;
}

void FakeSerial::print(const char* s) {
  while (*s) print(*s++);
}

void FakeSerial::print(char c) {
  if (c == '\n') {
    sim::lines.push_back({sim::us, sim::tx});
    sim::tx.clear();
    return;
  }
  if (c < 32 || c > 126) sim::problem("sent a control character " + std::to_string((int)c));
  sim::tx += c;
}

// Unplugged, DT floats: with the pull-up it reads HIGH (not ready), without it random levels.
static bool dtFloatingLow() { return sim::modes[PIN_HX711_DT] != INPUT_PULLUP && (sim::us / 3000) % 2 == 0; }

bool hx711Ready() {
  if (!sim::scalePlugged) return dtFloatingLow();
  return sim::us >= sim::nextSample;
}

long hx711Read() {
  if (!sim::scalePlugged) {
    if (sim::modes[PIN_HX711_DT] == INPUT_PULLUP)
      sim::problem("read from an unplugged HX711 with the pull-up (the real read() would wait forever)");
    sim::advance(60);
    return (long)((sim::us * 2654435761ull) >> 40) & 0xFFFFFF;   // random bits from a floating pin
  }
  while (sim::us < sim::nextSample) sim::advance(10);   // read() waits for DOUT to go low
  sim::advance(60);                                      // 24 clock pulses
  sim::nextSample = (sim::us / 100000 + 1) * 100000;     // 10 samples per second
  double g = (double)sim::dust;
  if (sim::item.present) {
    uint64_t age = sim::us - sim::item.placedAt;         // a new item bounces
    double f = age < 100000 ? 1.8 : age < 200000 ? 0.55 : age < 300000 ? 1.15 : 1.0;
    g += (double)sim::item.grams * f;
  }
  sim::noiseSign = -sim::noiseSign;
  if (sim::us < sim::shakeUntil) g += 8.0 * sim::noiseSign;  // the floor shakes after closing
  g += 0.3 * sim::noiseSign;
  return sim::RAW_OFFSET + lround(sim::TRUE_FACTOR * g);
}

double flashGet(const char* key, double missing) {
  auto it = sim::flash.find(key);
  return it == sim::flash.end() ? missing : it->second;
}

void flashPut(const char* key, double value) {
  sim::flash[key] = value;
  sim::flashWrites++;
}

void servoWrite(int pin, int angle) {
  if (pin != PIN_SERVO) sim::problem("servo on pin " + std::to_string(pin));
  sim::sampleMotor();
  sim::servoWrites++;
  if (angle > FLOOR_CLOSED_DEG + 5 && angle != sim::servoCmd) {   // opening the floor
    if (sim::energized) sim::problem("the floor opened while the chute was moving");
    if (sim::binUnderChute() == 0) sim::problem("the floor opened with the chute between two bins");
  }
  sim::servoCmd = angle;
}

// ---------- test helpers ----------

static int g_failures = 0;
static int g_checks = 0;
static const char* g_test = "";

#define CHECK(cond)                                                              \
  do {                                                                           \
    g_checks++;                                                                  \
    if (!(cond)) {                                                               \
      std::printf("FAIL [%s] line %d: %s\n", g_test, __LINE__, #cond);           \
      g_failures++;                                                              \
    }                                                                            \
  } while (0)

#define CHECK_STR(actual, expected)                                              \
  do {                                                                           \
    g_checks++;                                                                  \
    std::string a_ = (actual), e_ = (expected);                                  \
    if (a_ != e_) {                                                              \
      std::printf("FAIL [%s] line %d:\n   got      %s\n   expected %s\n",          \
                  g_test, __LINE__, a_.c_str(), e_.c_str());                     \
      g_failures++;                                                              \
    }                                                                            \
  } while (0)

static void step() {
  loop();
  sim::advance(sim::LOOP_US);
}

static void runMs(double ms) {
  uint64_t end = sim::us + (uint64_t)(ms * 1000);
  while (sim::us < end) step();
}

static void send(const std::string& line) {
  uint64_t t = sim::us;
  for (char c : line + "\n") {
    t += 87;                      // 10 bits at 115200 baud
    sim::rx.push_back({t, c});
  }
}

// run until a line starting with prefix has been sent (and not taken yet); returns when, or 0
static uint64_t expect(const std::string& prefix, double timeoutMs) {
  uint64_t end = sim::us + (uint64_t)(timeoutMs * 1000);
  size_t i = sim::taken;
  while (true) {
    for (; i < sim::lines.size(); i++)
      if (sim::lines[i].second.rfind(prefix, 0) == 0) return sim::lines[i].first;
    if (sim::us >= end) return 0;
    step();
  }
}

// every line since the last take(), joined with " | "
static std::string take() {
  std::string out;
  for (size_t i = sim::taken; i < sim::lines.size(); i++)
    out += (i > sim::taken ? " | " : "") + sim::lines[i].second;
  sim::taken = sim::lines.size();
  return out;
}

static void put(float grams, bool metal = false, bool flat = false) {
  sim::item = sim::Item();
  sim::item.present = true;
  sim::item.grams = grams;
  sim::item.metal = metal;
  sim::item.flat = flat;
  sim::item.placedAt = sim::us;
}

static std::string status() {
  send("STATUS");
  expect("STATUS:", 50);
  return take();
}

static double msBetween(uint64_t a, uint64_t b) { return (double)(b - a) / 1000.0; }

// The ESP starts again: the laptop app opened the port, or the servo pulled the 5 V down.
// RAM is lost (fresh Esp32Hardware and BinController), the flash and the chute stay as they are.
static void resetBoard() {
  sim::lastStepValid = false;          // a move cut short is the point of some tests, not a fault
  for (uint8_t& level : sim::levels) level = 0;
  sim::sampleMotor();
  sim::rx.clear();
  hardware.~Esp32Hardware();
  new (&hardware) Esp32Hardware();
  controller.~BinController();
  new (&controller) BinController(hardware);
  setup();
}

static void sortTo(int bin, int grams) {   // drop an item, sort it, wait for DONE
  put((float)grams);
  CHECK(expect("W:", 2000) != 0);
  take();
  send("SORT:" + std::to_string(bin));
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:" + std::to_string(bin));
  runMs(600);
}

// ---------- scenarios, in order, on one board that stays powered ----------

static void power_on() {
  setup();
  uint64_t start = sim::us;
  uint64_t t = expect("READY", 3000);
  CHECK(t != 0);
  CHECK_STR(take(), "READY");
  std::printf("     READY %.0f ms after power on\n", msBetween(start, t));
  CHECK(sim::modes[PIN_IR] == INPUT_PULLUP && sim::modes[PIN_METAL] == INPUT_PULLUP);
  CHECK(sim::servoCmd == FLOOR_CLOSED_DEG);
  CHECK(!sim::energized);                         // no current in the coils while standing
  runMs(50);
  CHECK(sim::levels[PIN_STATUS_LED] == LOW);
  send("PING");
  CHECK(expect("PONG", 5) != 0);
  CHECK_STR(take(), "PONG");
}

static void calibration_with_a_known_weight() {
  put(100);
  CHECK(expect("W:", 2000) != 0);
  CHECK_STR(take(), "ITEM | W:110,M:0");          // 10 % off: config.h has 420, the cell is 462
  CHECK(sim::levels[PIN_STATUS_LED] == HIGH);
  send("CAL:100");
  CHECK(expect("CAL:", 2000) != 0);
  std::string cal = take();
  float factor = (float)std::atof(cal.c_str() + 4);
  std::printf("     %s (the load cell's real factor is %.1f)\n", cal.c_str(), sim::TRUE_FACTOR);
  CHECK(std::fabs((double)factor - sim::TRUE_FACTOR) < 1.0);
  send("HOLD");
  sim::item.present = false;                      // taken out by hand
  runMs(1000);
  CHECK_STR(status(), "STATUS:IDLE,G:0,M:0,IR:0");
}

static void every_move_between_the_four_bins() {
  // 17 items: every pair (from bin, to bin) once, the same bin included
  const int seq[] = {1, 1, 2, 1, 3, 1, 4, 2, 2, 3, 2, 4, 3, 3, 4, 4, 1};
  double worst[3] = {0, 0, 0};                     // same bin, 90 degrees, 180 degrees
  int writesBefore = sim::flashWrites;
  for (int i = 0; i < 17; i++) {
    int bin = seq[i];
    int grams = 30 + i;
    put((float)grams);
    CHECK(expect("W:", 2000) != 0);
    CHECK_STR(take(), "ITEM | W:" + std::to_string(grams) + ",M:0");
    long before = sim::motorPos;
    size_t landed = sim::landings.size();
    uint64_t t0 = sim::us;
    send("SORT:" + std::to_string(bin));
    uint64_t t1 = expect("DONE:", 6000);
    CHECK(t1 != 0);
    CHECK_STR(take(), "DONE:" + std::to_string(bin));
    CHECK(sim::landings.size() == landed + 1);
    if (sim::landings.size() == landed + 1) CHECK(sim::landings.back() == bin);
    double deg = (double)labs(sim::motorPos - before) / CHUTE_STEPS_PER_REV * 360.0;
    CHECK(deg < 0.1 || std::fabs(deg - 90) < 0.1 || std::fabs(deg - 180) < 0.1);
    int kind = deg < 45 ? 0 : deg < 135 ? 1 : 2;
    double ms = msBetween(t0, t1);
    if (ms > worst[kind]) worst[kind] = ms;
    CHECK(!sim::energized);
    runMs(5);
    CHECK(sim::levels[PIN_STATUS_LED] == LOW);
    runMs(300);
    CHECK_STR(take(), "");                         // the shaking floor is not a new item
  }
  std::printf("     SORT to DONE: same bin %.0f ms, 90 degrees %.0f ms, 180 degrees %.0f ms\n",
              worst[0], worst[1], worst[2]);
  std::printf("     chute: fastest step %.2f ms apart (%.0f half-steps/s), longest move %ld half-steps, "
              "%d flash writes for 17 sorts\n",
              (double)sim::minInterval / 1000.0, 1e6 / (double)sim::minInterval, sim::maxMove,
              sim::flashWrites - writesBefore);
  CHECK(worst[0] > 0 && worst[0] < 2000);          // the 2 s target holds for the same bin
  CHECK(worst[2] < 5000);                          // the laptop waits 5 s for DONE
  CHECK((double)sim::maxMove <= CHUTE_STEPS_PER_REV / 2 + 1);  // never more than half a turn
  CHECK((double)sim::minInterval >= 1e6 / (double)CHUTE_MAX_SPEED * 0.97);  // never faster than set
}

static void metal_item() {
  put(60, true);
  CHECK(expect("W:", 2000) != 0);
  CHECK_STR(take(), "ITEM | W:60,M:1");
  send("SORT:4");
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:4");
  CHECK(sim::landings.back() == 4);
  runMs(600);
}

static void flat_item_the_ir_cannot_see() {
  put(15, false, true);
  uint64_t t0 = sim::us;
  uint64_t t = expect("ITEM", 1000);
  CHECK(t != 0 && msBetween(t0, t) < 500);
  CHECK(expect("W:", 1000) != 0);
  CHECK_STR(take(), "ITEM | W:15,M:0");
  send("SORT:1");
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:1");
  CHECK(sim::landings.back() == 1);
  runMs(600);
}

static void jammed_item() {
  put(40);
  sim::item.jammed = true;
  CHECK(expect("W:", 2000) != 0);
  take();
  size_t landed = sim::landings.size();
  send("SORT:3");
  CHECK(expect("ERR:STUCK", 6000) != 0);
  CHECK_STR(take(), "ERR:STUCK");
  CHECK(sim::item.present && sim::landings.size() == landed);
  sim::item.jammed = false;                        // someone pushes it, the laptop tries again
  send("SORT:3");
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:3");
  CHECK(sim::landings.back() == 3);
  runMs(600);
}

static void no_answer_from_the_laptop() {
  put(25);
  uint64_t w = expect("W:", 2000);
  take();
  uint64_t t = expect("ERR:TIMEOUT", DECISION_TIMEOUT_MS + 500);
  CHECK(t != 0);
  CHECK(std::fabs(msBetween(w, t) - DECISION_TIMEOUT_MS) < 2);
  CHECK_STR(take(), "ERR:TIMEOUT");
  CHECK(sim::item.present);                        // kept in the chamber
  send("SORT:2");                                  // the user answered on the screen
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:2");
  CHECK(sim::landings.back() == 2);
  runMs(600);
}

static void held_item_taken_out_by_hand() {
  put(70);
  CHECK(expect("W:", 2000) != 0);
  take();
  send("HOLD");
  runMs(500);
  sim::item.present = false;
  runMs(1000);
  CHECK_STR(take(), "");
  CHECK_STR(status(), "STATUS:IDLE,G:0,M:0,IR:0");
}

static void tare_with_dirt_on_the_floor() {
  sim::dust = 4;                                   // below the 5 g trigger
  runMs(2000);
  CHECK_STR(take(), "");
  CHECK_STR(status(), "STATUS:IDLE,G:4,M:0,IR:0");
  send("TARE");
  runMs(1500);
  CHECK_STR(take(), "");
  CHECK_STR(status(), "STATUS:IDLE,G:0,M:0,IR:0");
  put(20);                                         // weighed without the dirt
  CHECK(expect("W:", 2000) != 0);
  CHECK_STR(take(), "ITEM | W:20,M:0");
  send("SORT:2");
  CHECK(expect("DONE:", 6000) != 0);
  take();
  runMs(600);
}

// README step 6: MOVE runs the whole mechanism with an empty chamber, to tune the bin positions
// and FLOOR_OPEN_DEG
static void move_by_hand_runs_the_mechanism_empty() {
  int writes = sim::servoWrites;
  size_t landed = sim::landings.size();
  send("MOVE:3");
  CHECK(expect("MOVED:", 5000) != 0);
  CHECK_STR(take(), "MOVED:3");
  CHECK(sim::binUnderChute() == 3);
  send("MOVE:1");
  CHECK(expect("MOVED:", 5000) != 0);
  CHECK_STR(take(), "MOVED:1");
  CHECK(sim::binUnderChute() == 1);
  CHECK(sim::servoWrites == writes + 4);          // floor opened and closed twice
  CHECK(sim::landings.size() == landed);          // nothing fell
  CHECK(!sim::energized);
  runMs(600);
}

static void scale_cable_comes_off() {
  CHECK(sim::modes[PIN_HX711_DT] == INPUT_PULLUP);  // else the floating pin looks like samples
  sim::scalePlugged = false;
  put(50);
  CHECK(expect("ERR:SCALE", 2000) != 0);
  CHECK_STR(take(), "ITEM | ERR:SCALE");
  sim::item.present = false;
  sim::scalePlugged = true;
  runMs(1500);
  CHECK_STR(status(), "STATUS:IDLE,G:0,M:0,IR:0");
  put(20);
  CHECK(expect("W:", 2000) != 0);
  CHECK_STR(take(), "ITEM | W:20,M:0");
  send("SORT:1");
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:1");
  runMs(600);
}

static void app_restart_keeps_the_chute_position() {
  sortTo(3, 30);
  resetBoard();                                   // the laptop app is started again
  CHECK(expect("READY", 3000) != 0);
  CHECK_STR(take(), "READY");                     // no ERR:HOME: the position was saved
  size_t landed = sim::landings.size();
  put(31);
  CHECK(expect("W:", 2000) != 0);
  CHECK_STR(take(), "ITEM | W:31,M:0");           // the CAL result was kept too
  send("SORT:1");                                 // the chute must really come back from bin 3
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:1");
  CHECK(sim::landings.size() == landed + 1 && sim::landings.back() == 1);
  runMs(600);
}

static void reset_by_the_servo_after_the_chute_stopped() {
  put(32);
  CHECK(expect("W:", 2000) != 0);
  take();
  send("SORT:4");
  while (sim::servoCmd != FLOOR_OPEN_DEG) step(); // the floor starts to open, the 5 V dips
  runMs(200);
  CHECK(sim::landings.back() == 4);
  resetBoard();
  CHECK(expect("READY", 3000) != 0);
  CHECK_STR(take(), "READY");                     // saved before the floor opened
  sortTo(2, 33);
  CHECK(sim::landings.back() == 2);
}

static void reset_while_the_chute_turns() {
  put(34);
  CHECK(expect("W:", 2000) != 0);
  take();
  send("SORT:3");                                 // from bin 2: a 90 degree move, about 1.4 s
  runMs(700);
  CHECK(sim::energized);                          // still turning
  resetBoard();
  CHECK(expect("ERR:HOME", 3000) != 0);
  CHECK_STR(take(), "ERR:HOME");                  // not READY: the position is lost
  send("SORT:3");
  CHECK(expect("ERR:", 100) != 0);
  CHECK_STR(take(), "ERR:NO_ITEM");               // nothing gets sorted to a wrong bin
  sim::motorPos = 0;                              // someone turns the chute to bin 1 by hand
  sim::motorPhase = 0;
  sim::item.present = false;                      // and takes the item out
  runMs(1000);
  take();
  send("HOME");
  CHECK(expect("READY", 3000) != 0);
  CHECK_STR(take(), "HOMED | READY");
  sortTo(2, 35);
  CHECK(sim::landings.back() == 2);
}

static void turning_the_same_way_many_times() {
  // 2, 3, 4, 1 again and again: the chute turns forward 5 full turns, passing 0 each time.
  double worst = 0;
  for (int turn = 0; turn < 5; turn++) {
    for (int bin : {2, 3, 4, 1}) {
      send("MOVE:" + std::to_string(bin));
      CHECK(expect("MOVED:", 5000) != 0);
      take();
      worst = std::max(worst, sim::degreesFrom(bin));
    }
  }
  std::printf("     5 turns the same way: the chute was at most %.3f degrees off a bin\n", worst);
  CHECK(worst < 0.1);
  runMs(600);
}

static void scale_drifts_slowly() {
  for (int s = 0; s < 60; s++) {                  // +0.15 g per second, 9 g in a minute
    sim::dust += 0.15f;
    runMs(1000);
  }
  CHECK_STR(take(), "");                          // never an item
  CHECK_STR(status(), "STATUS:IDLE,G:0,M:0,IR:0");
  put(25);                                        // items still weigh right
  CHECK(expect("W:", 2000) != 0);
  CHECK_STR(take(), "ITEM | W:25,M:0");
  send("SORT:1");
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:1");
  runMs(600);
}

// TARE and CAL wait for scale samples. With the cable off they must give up, not wait forever:
// the ESP has to keep answering the laptop, and the old zero and factor are kept.
static void tare_and_cal_with_the_scale_cable_off() {
  sim::scalePlugged = false;
  send("TARE");
  send("CAL:100");
  send("PING");
  CHECK(expect("PONG", 3000) != 0);
  CHECK_STR(take(), "ERR:CAL | PONG");
  sim::scalePlugged = true;
  runMs(500);
  CHECK_STR(status(), "STATUS:IDLE,G:0,M:0,IR:0");
  put(20);
  CHECK(expect("W:", 2000) != 0);
  CHECK_STR(take(), "ITEM | W:20,M:0");
  send("SORT:1");
  CHECK(expect("DONE:", 6000) != 0);
  CHECK_STR(take(), "DONE:1");
  runMs(600);
}

static void damaged_messages() {
  send(std::string("\x01\x02\xff garbage"));
  send(std::string(100, 'x'));
  send("sort:9");
  send("PING");
  runMs(50);
  CHECK_STR(take(), "ERR:UNKNOWN | ERR:UNKNOWN | ERR:BIN | PONG");
}

int main(int argc, char** argv) {
  uint64_t start = argc > 1 ? std::strtoull(argv[1], nullptr, 10) : 0;
  if (sizeof(unsigned long) != 4 && start > 0) {   // every start but 0 crosses a micros() wrap
    std::printf("skip: unsigned long is %d bytes here, so micros() would not wrap like on the ESP32\n",
                (int)sizeof(unsigned long));
    return 0;
  }
  sim::us = start;
  sim::nextSample = start;
  std::printf("power on at millis() = %lu, micros() = %lu\n", millis(), micros());

  struct Scenario {
    const char* name;
    void (*fn)();
  };
  const Scenario scenarios[] = {
      {"power_on", power_on},
      {"calibration_with_a_known_weight", calibration_with_a_known_weight},
      {"every_move_between_the_four_bins", every_move_between_the_four_bins},
      {"metal_item", metal_item},
      {"flat_item_the_ir_cannot_see", flat_item_the_ir_cannot_see},
      {"jammed_item", jammed_item},
      {"no_answer_from_the_laptop", no_answer_from_the_laptop},
      {"held_item_taken_out_by_hand", held_item_taken_out_by_hand},
      {"tare_with_dirt_on_the_floor", tare_with_dirt_on_the_floor},
      {"move_by_hand_runs_the_mechanism_empty", move_by_hand_runs_the_mechanism_empty},
      {"scale_cable_comes_off", scale_cable_comes_off},
      {"app_restart_keeps_the_chute_position", app_restart_keeps_the_chute_position},
      {"reset_by_the_servo_after_the_chute_stopped", reset_by_the_servo_after_the_chute_stopped},
      {"reset_while_the_chute_turns", reset_while_the_chute_turns},
      {"turning_the_same_way_many_times", turning_the_same_way_many_times},
      {"scale_drifts_slowly", scale_drifts_slowly},
      {"tare_and_cal_with_the_scale_cable_off", tare_and_cal_with_the_scale_cable_off},
      {"damaged_messages", damaged_messages},
  };
  for (const Scenario& s : scenarios) {
    g_test = s.name;
    int before = g_failures;
    int problemsBefore = sim::problems;
    s.fn();
    if (sim::problems != problemsBefore) g_failures++;
    std::printf("%s %s\n", g_failures == before ? "ok  " : "FAIL", s.name);
  }
  for (const std::string& p : sim::problemLog) std::printf("problem: %s\n", p.c_str());
  std::printf("\n%d checks, %d failed, %zu items sorted, %ld half-steps, %.0f s simulated\n",
              g_checks, g_failures, sim::landings.size(), sim::stepsTotal,
              (double)(sim::us - start) / 1e6);
  return g_failures == 0 && sim::problems == 0 ? 0 : 1;
}
