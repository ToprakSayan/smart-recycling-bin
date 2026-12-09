// Tests for bin_controller.cpp and chute_math.h with a simulated clock: every millisecond is
// stepped by hand, so the timings (debounce, settling, timeouts) are checked exactly.
//
// 1. Unit tests: one behaviour each.
// 2. Random test: thousands of random sensor changes and laptop messages; after every step the
//    output must follow the protocol (see check_protocol below).
//
// Build and run (tests/test_firmware.py does this):
//   g++ -std=c++17 -I ../smart_bin controller_test.cpp ../smart_bin/bin_controller.cpp -o t && ./t

#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <random>
#include <string>
#include <vector>

#include "bin_controller.h"
#include "chute_math.h"

static int g_failures = 0;
static int g_checks = 0;
static const char* g_test = "";

#define CHECK(cond)                                                                   \
  do {                                                                                \
    g_checks++;                                                                       \
    if (!(cond)) {                                                                    \
      std::printf("FAIL [%s] line %d: %s\n", g_test, __LINE__, #cond);                \
      g_failures++;                                                                   \
    }                                                                                 \
  } while (0)

#define CHECK_STR(actual, expected)                                                   \
  do {                                                                                \
    g_checks++;                                                                       \
    std::string a_ = (actual), e_ = (expected);                                       \
    if (a_ != e_) {                                                                   \
      std::printf("FAIL [%s] line %d:\n   got      %s\n   expected %s\n", g_test,       \
                  __LINE__, a_.c_str(), e_.c_str());                                  \
      g_failures++;                                                                   \
    }                                                                                 \
  } while (0)

static bool after(uint32_t t, uint32_t deadline) { return (int32_t)(t - deadline) >= 0; }

// ---------- simulated board ----------

class FakeHardware : public Hardware {
public:
  uint32_t clock = 0;
  bool ir = false;
  bool metal = false;
  bool hasScale = true;
  bool scaleStopped = false;        // the HX711 stops sending samples
  float grams = 0;
  float noise = 0;                  // alternating +noise / -noise on every sample
  std::vector<float> script;        // samples to return first, before `grams`
  uint32_t samplePeriod = 100;      // 10 samples per second
  uint32_t nextSample = 0;
  int tares = 0;

  uint32_t sortDuration = 1000;
  bool stuckNext = false;           // the next sort leaves the item in the chamber
  uint32_t flashAfterSort = 0;      // the IR sees something this long right after a sort
  std::vector<int> sortCalls;
  int startSortWhileRunning = 0;

  std::vector<std::string> lines;
  std::vector<uint32_t> lineTimes;

  uint32_t now() override { return clock; }
  bool itemSensed() override { return ir || (flashing_ && !after(clock, flashUntil_)); }
  bool metalSensed() override { return metal; }
  bool scaleConnected() override { return hasScale; }
  bool scaleReady() override { return hasScale && !scaleStopped && after(clock, nextSample); }
  float readGrams() override {
    nextSample = clock + samplePeriod;
    if (!script.empty()) {
      float g = script.front();
      script.erase(script.begin());
      return g;
    }
    sign_ = -sign_;
    return grams + noise * sign_;
  }
  void tareScale() override { tares++; }
  float calFactor = 123.4f;         // what calibrate() returns, 0 = failed
  float calibrate(float) override { return calFactor; }
  void startSort(int bin) override {
    if (sorting_) startSortWhileRunning++;
    sortCalls.push_back(bin);
    sorting_ = true;
    sortEnd_ = clock + sortDuration;
  }
  bool sortRunning() override { return sorting_; }
  void update() override {
    if (sorting_ && after(clock, sortEnd_)) {
      sorting_ = false;
      if (stuckNext) {
        stuckNext = false;
      } else {                       // the item fell into the bin
        ir = false;
        metal = false;
        grams = 0;
        script.clear();
      }
      if (flashAfterSort) {
        flashing_ = true;
        flashUntil_ = clock + flashAfterSort;
      }
    }
  }
  void sendLine(const char* line) override {
    lines.push_back(line);
    lineTimes.push_back(clock);
  }

private:
  float sign_ = 1;
  bool sorting_ = false;
  uint32_t sortEnd_ = 0;
  bool flashing_ = false;
  uint32_t flashUntil_ = 0;
};

struct Rig {
  FakeHardware hw;
  BinController c{hw};

  explicit Rig(uint32_t start = 1000) {
    hw.clock = start;
    hw.nextSample = start;
  }
  void run(uint32_t ms) {
    for (uint32_t i = 0; i < ms; i++) {
      hw.clock++;
      c.loop();
    }
  }
  void send(const std::string& s) {
    for (char ch : s) c.feed(ch);
    c.feed('\n');
  }
  std::string take() {   // all lines since the last take(), joined with " | "
    std::string out;
    for (size_t i = 0; i < hw.lines.size(); i++) out += (i ? " | " : "") + hw.lines[i];
    hw.lines.clear();
    hw.lineTimes.clear();
    return out;
  }
  // run until a line starting with prefix is sent; returns the time it took, or -1
  long until(const std::string& prefix, uint32_t maxMs) {
    uint32_t start = hw.clock;
    size_t seen = hw.lines.size();
    for (uint32_t i = 0; i < maxMs; i++) {
      run(1);
      for (; seen < hw.lines.size(); seen++)
        if (hw.lines[seen].rfind(prefix, 0) == 0) return (long)(hw.clock - start);
    }
    return -1;
  }
  void boot() {
    c.begin();
    until("READY", 500);
  }
  // boot, drop an item, get to WAITING; leaves the lines unread
  void itemWaiting(float g, bool metal = false) {
    boot();
    take();
    hw.ir = true;
    hw.grams = g;
    hw.metal = metal;
    until("W:", 2000);
  }
};

// ---------- unit tests ----------

static void boot_sends_ready_after_zeroing_the_scale() {
  Rig r;
  r.boot();
  CHECK_STR(r.take(), "READY");
  CHECK(r.hw.tares == 1);
  CHECK(r.c.state() == BinController::IDLE);
}

static void missing_scale_is_reported_every_2_s_until_it_answers() {
  Rig r;
  r.hw.hasScale = false;
  r.c.begin();
  r.run(4500);
  CHECK_STR(r.take(), "ERR:SCALE | ERR:SCALE | ERR:SCALE");
  r.hw.hasScale = true;
  CHECK(r.until("READY", 2100) > 0);
}

static void item_left_inside_at_power_on_waits_until_taken_out() {
  Rig r;
  r.hw.ir = true;
  r.c.begin();
  r.run(5000);
  CHECK_STR(r.take(), "ERR:NOT_EMPTY");            // only once, not every 200 ms
  CHECK(r.hw.tares == 0);
  r.hw.ir = false;
  long t = r.until("READY", 1000);
  CHECK(t >= IR_CLEAR_MS && t <= IR_CLEAR_MS + 210);
}

static void flicker_at_power_on_is_not_an_item() {
  Rig r;
  r.hw.ir = true;                                  // the IR module's output glitches at power on
  r.c.begin();
  r.run(IR_PRESENT_MS - 50);
  r.hw.ir = false;
  r.run(1000);
  CHECK_STR(r.take(), "READY");
}

static void short_ir_flash_is_not_an_item() {
  Rig r;
  r.boot();
  r.take();
  r.hw.ir = true;                                  // a hand passing the opening
  r.run(IR_PRESENT_MS - 20);
  r.hw.ir = false;
  r.run(2000);
  CHECK_STR(r.take(), "");
}

static void item_is_reported_after_150_ms_and_weighed_within_1_s() {
  Rig r;
  r.boot();
  r.take();
  r.hw.ir = true;
  r.hw.grams = 25;
  r.hw.noise = 0.4f;
  long tItem = r.until("ITEM", 1000);
  CHECK(tItem >= IR_PRESENT_MS && tItem <= IR_PRESENT_MS + 2);
  long tW = r.until("W:", 1200);
  CHECK(tW >= WEIGH_MIN_MS && tW <= 1000);
  CHECK_STR(r.take(), "ITEM | W:25,M:0");
  CHECK(r.c.state() == BinController::WAITING);
}

static void bouncing_item_is_weighed_once_it_settles() {
  Rig r;
  r.boot();
  r.take();
  r.hw.ir = true;
  r.hw.grams = 25;
  r.hw.script = {80, -10, 60, 20, 31, 25.4f, 24.8f, 25.2f};
  r.until("ITEM", 1000);
  long tW = r.until("W:", 1200);
  CHECK(tW > 500);                                 // not before the bouncing samples are out
  CHECK_STR(r.take(), "ITEM | W:25,M:0");
}

static void weight_that_never_settles_is_sent_by_the_deadline() {
  Rig r;
  r.boot();
  r.take();
  r.hw.ir = true;
  r.hw.grams = 25;
  r.hw.noise = 15;                                 // 10 g / 40 g forever
  r.until("ITEM", 1000);
  long tW = r.until("W:", 1200);
  CHECK(tW >= WEIGH_MAX_MS - 1 && tW <= WEIGH_MAX_MS + 1);
  CHECK_STR(r.take(), "ITEM | W:25,M:0");          // the average of the last samples
}

static void negative_weight_is_sent_as_zero() {
  Rig r;
  r.boot();
  r.take();
  r.hw.ir = true;
  r.hw.grams = -3;
  r.until("W:", 2000);
  CHECK_STR(r.take(), "ITEM | W:0,M:0");
}

static void metal_must_be_seen_for_30_ms() {
  for (int activeMs : {15, 45}) {
    Rig r;
    r.boot();
    r.take();
    r.hw.ir = true;
    r.hw.grams = 40;
    r.until("ITEM", 1000);
    r.run(50);
    r.hw.metal = true;
    r.run((uint32_t)activeMs);
    r.hw.metal = false;
    r.until("W:", 1200);
    CHECK_STR(r.take(), activeMs == 15 ? "ITEM | W:40,M:0" : "ITEM | W:40,M:1");
  }
}

static void flat_item_the_ir_misses_is_found_by_weight() {
  Rig r;
  r.boot();
  r.take();
  r.hw.grams = 40;                                 // IR stays off
  long tItem = r.until("ITEM", 1000);
  CHECK(tItem > 0 && tItem <= 3 * 100 + 5);        // three heavy samples
  r.until("W:", 1200);
  CHECK_STR(r.take(), "ITEM | W:40,M:0");
}

static void small_weight_is_not_an_item() {
  Rig r;
  r.boot();
  r.take();
  r.hw.grams = WEIGHT_TRIGGER_G - 1;               // scale drift, a few grams
  r.run(3000);
  CHECK_STR(r.take(), "");
}

static void sort_sends_done_and_the_item_is_reported_once() {
  Rig r;
  r.itemWaiting(210);
  r.take();
  r.send("SORT:3");
  CHECK(r.hw.sortCalls.size() == 1 && r.hw.sortCalls[0] == 3);
  long t = r.until("DONE:", 3000);
  CHECK(t >= (long)r.hw.sortDuration && t <= (long)r.hw.sortDuration + 2);
  CHECK_STR(r.take(), "DONE:3");
  CHECK(r.c.state() == BinController::IDLE);
  r.run(3000);
  CHECK_STR(r.take(), "");
}

static void shaking_floor_after_done_is_not_a_new_item() {
  Rig r;
  r.itemWaiting(210);
  r.send("SORT:2");
  r.until("DONE:", 3000);
  r.take();
  r.hw.script = {9, 12, 8, 7, 0, 0};               // the floor bounces for ~0.4 s, then 0 g
  r.run(3000);
  CHECK_STR(r.take(), "");
  r.hw.ir = true;                                  // a real next item still works
  r.hw.grams = 30;
  r.until("W:", 2000);
  CHECK_STR(r.take(), "ITEM | W:30,M:0");
}

static void ir_flash_while_the_floor_closes_is_not_stuck() {
  Rig r;
  r.hw.flashAfterSort = IR_PRESENT_MS - 50;
  r.itemWaiting(100);
  r.take();
  r.send("SORT:1");
  r.until("DONE:", 3000);
  CHECK_STR(r.take(), "DONE:1");
}

static void stuck_item_is_reported_and_can_be_sorted_again() {
  Rig r;
  r.itemWaiting(100);
  r.take();
  r.hw.stuckNext = true;
  r.send("SORT:1");
  r.run(r.hw.sortDuration + IR_PRESENT_MS + 5);
  CHECK_STR(r.take(), "ERR:STUCK");
  CHECK(r.c.state() == BinController::HOLDING);
  r.send("SORT:1");                                // the laptop tries again
  r.until("DONE:", 3000);
  CHECK_STR(r.take(), "DONE:1");
}

static void held_item_waits_for_the_users_answer() {
  Rig r;
  r.itemWaiting(8);
  r.take();
  r.send("HOLD");
  CHECK(r.c.state() == BinController::HOLDING);
  r.run(DECISION_TIMEOUT_MS + 5000);
  CHECK_STR(r.take(), "");                         // no timeout while held
  r.send("SORT:2");
  r.until("DONE:", 3000);
  CHECK_STR(r.take(), "DONE:2");
}

static void no_answer_within_10_s_keeps_the_item() {
  Rig r;
  r.itemWaiting(20);
  uint32_t wAt = r.hw.lineTimes.back();
  r.take();
  r.until("ERR:TIMEOUT", DECISION_TIMEOUT_MS + 100);
  CHECK(r.hw.lineTimes.back() - wAt == DECISION_TIMEOUT_MS);
  CHECK_STR(r.take(), "ERR:TIMEOUT");
  CHECK(r.c.state() == BinController::HOLDING);
  r.send("SORT:3");
  r.until("DONE:", 3000);
  CHECK_STR(r.take(), "DONE:3");
}

static void held_item_taken_out_then_the_next_one() {
  Rig r;
  r.itemWaiting(60);
  r.send("HOLD");
  r.take();
  r.hw.ir = false;
  r.hw.grams = 0;
  r.run(1000);
  CHECK(r.c.state() == BinController::IDLE);
  CHECK_STR(r.take(), "");
  r.hw.ir = true;
  r.hw.grams = 33;
  r.until("W:", 2000);
  CHECK_STR(r.take(), "ITEM | W:33,M:0");
}

static void scale_that_stops_during_weighing_is_an_error() {
  Rig r;
  r.boot();
  r.take();
  r.hw.ir = true;
  r.hw.grams = 50;
  r.until("ITEM", 1000);
  r.hw.scaleStopped = true;
  r.run(1000);
  CHECK_STR(r.take(), "ITEM | ERR:SCALE");
  CHECK(r.c.state() == BinController::HOLDING);
}

static void broken_scale_readings_are_an_error_not_a_weight() {
  const float bad[] = {NAN, INFINITY, -INFINITY, 1e9f, -1e9f};
  for (float g : bad) {
    Rig r;
    r.boot();
    r.take();
    r.hw.ir = true;
    r.hw.grams = g;
    r.until("ITEM", 1000);
    r.run(1000);
    CHECK_STR(r.take(), "ITEM | ERR:SCALE");
    CHECK(r.c.state() == BinController::HOLDING);
    r.send("STATUS");
    std::string st = r.take();
    CHECK(st.rfind("STATUS:HOLDING,G:", 0) == 0);
  }
}

static void wrong_sort_messages() {
  Rig r;
  r.boot();
  r.take();
  for (const char* bad : {"SORT:0", "SORT:5", "SORT:", "SORT", "SORT:12", "SORT:a", "SORT:-1"}) {
    r.send(bad);
    CHECK_STR(r.take(), "ERR:BIN");
  }
  r.send("SORT:2");                                // nothing in the chamber
  CHECK_STR(r.take(), "ERR:NO_ITEM");
  r.hw.ir = true;
  r.hw.grams = 30;
  r.until("ITEM", 1000);
  r.take();
  r.send("SORT:2");                                // still weighing
  CHECK_STR(r.take(), "ERR:BUSY");
  r.until("W:", 1200);
  r.take();
  r.send("SORT:2");
  r.send("SORT:2");                                // a second one while moving
  CHECK_STR(r.take(), "ERR:BUSY");
  CHECK(r.hw.sortCalls.size() == 1);
  r.until("DONE:", 3000);
  CHECK_STR(r.take(), "DONE:2");
  CHECK(r.hw.startSortWhileRunning == 0);
}

static void hold_when_there_is_nothing_to_hold_is_ignored() {
  Rig r;
  r.boot();
  r.take();
  r.send("HOLD");
  CHECK(r.c.state() == BinController::IDLE);
  CHECK_STR(r.take(), "");
  r.hw.ir = true;
  r.hw.grams = 30;
  r.until("W:", 2000);
  r.send("SORT:4");
  r.send("HOLD");                                  // late HOLD while sorting
  r.until("DONE:", 3000);
  CHECK_STR(r.take(), "ITEM | W:30,M:0 | DONE:4");
}

static void tare_only_with_an_empty_chamber() {
  Rig r;
  r.hw.hasScale = false;
  r.c.begin();
  r.run(5);
  r.take();
  r.send("TARE");
  CHECK_STR(r.take(), "ERR:BUSY");                 // still starting
  r.hw.hasScale = true;
  r.until("READY", 2100);
  r.take();
  int before = r.hw.tares;
  r.send("TARE");
  CHECK(r.hw.tares == before + 1);
  CHECK_STR(r.take(), "");
  r.hw.ir = true;
  r.hw.grams = 40;
  r.until("W:", 2000);
  r.take();
  r.send("TARE");
  CHECK_STR(r.take(), "ERR:NOT_EMPTY");
  r.send("SORT:1");
  r.send("TARE");
  CHECK_STR(r.take(), "ERR:BUSY");
}

static void message_parsing() {
  Rig r;
  r.boot();
  r.take();
  r.send("ping");
  r.send("  PING  ");
  r.send("PING\r");
  r.send("");                                      // empty line: ignored
  r.send("\r");
  CHECK_STR(r.take(), "PONG | PONG | PONG");
  r.send("PINGG");
  r.send("SORT 2");
  CHECK_STR(r.take(), "ERR:UNKNOWN | ERR:UNKNOWN");
  r.send(std::string(39, 'A'));                    // fits in the buffer
  r.send(std::string(200, 'A'));                   // too long
  r.send("PING");                                  // the next line still works
  CHECK_STR(r.take(), "ERR:UNKNOWN | ERR:UNKNOWN | PONG");
  std::string junk;
  for (int i = 1; i < 256; i++)
    if (i != '\n') junk += (char)i;
  r.send(junk);                                    // every byte value
  r.send("PING");
  CHECK_STR(r.take(), "ERR:UNKNOWN | PONG");
}

static void manual_test_commands() {
  Rig r;
  r.boot();
  r.take();
  r.send("STATUS");
  CHECK_STR(r.take(), "STATUS:IDLE,G:0,M:0,IR:0");
  r.send("CAL:100");
  CHECK_STR(r.take(), "CAL:123.4");
  r.hw.calFactor = 0;                              // nothing on the scale
  r.send("CAL:100");
  CHECK_STR(r.take(), "ERR:CAL");
  r.hw.calFactor = -431.5f;                        // load cell wires swapped: negative is fine
  r.send("CAL:100");
  CHECK_STR(r.take(), "CAL:-431.5");
  for (const char* bad : {"CAL:", "CAL:abc", "CAL:-5", "CAL:0"}) {
    r.send(bad);
    CHECK_STR(r.take(), "ERR:CAL");
  }
  r.send("MOVE:9");
  CHECK_STR(r.take(), "ERR:BIN");
  r.send("MOVE:2");
  CHECK(r.c.state() == BinController::MOVING);
  r.send("MOVE:3");
  r.send("CAL:100");
  CHECK_STR(r.take(), "ERR:BUSY | ERR:BUSY");
  r.until("MOVED:", 3000);
  CHECK_STR(r.take(), "MOVED:2");
  CHECK(r.c.state() == BinController::IDLE);
  r.hw.ir = true;
  r.hw.grams = 30;
  r.until("W:", 2000);
  r.take();
  r.send("MOVE:1");                                // would drop the item: refused
  CHECK_STR(r.take(), "ERR:BUSY");
  r.send("STATUS");
  CHECK_STR(r.take(), "STATUS:WAITING,G:30,M:0,IR:1");
}

static void works_across_the_49_day_millis_wrap() {
  Rig r(0xFFFFFFFFu - 3000);                       // millis() overflows during the test
  r.hw.hasScale = false;
  r.c.begin();
  r.run(2500);
  r.hw.hasScale = true;
  r.until("READY", 2100);
  r.take();
  r.hw.ir = true;
  r.hw.grams = 25;
  r.until("W:", 2000);
  uint32_t wAt = r.hw.lineTimes.back();
  r.take();
  r.until("ERR:TIMEOUT", DECISION_TIMEOUT_MS + 100);
  CHECK((uint32_t)(r.hw.lineTimes.back() - wAt) == DECISION_TIMEOUT_MS);
  r.send("SORT:2");
  r.until("DONE:", 3000);
  CHECK_STR(r.take(), "ERR:TIMEOUT | DONE:2");
  CHECK(r.hw.clock < 0xFFFFFFFFu - 3000);          // the clock really wrapped
}

static void items_are_found_at_any_uptime() {
  // millis() values: just after power on, around 24.8 days (the sign bit), 37 days, just before 49.7 days
  const uint32_t starts[] = {1000u, 0x7FFFFF00u, 0x80000100u, 0xC0000000u, 0xFFFFF000u};
  for (uint32_t start : starts) {
    for (int flat = 0; flat <= 1; flat++) {        // seen by the IR, or only by weight
      Rig r(start);
      r.boot();
      CHECK_STR(r.take(), "READY");
      r.run(60000);                                // idle for a minute
      r.hw.ir = !flat;
      r.hw.grams = 30;
      CHECK(r.until("W:", 2000) > 0);
      CHECK_STR(r.take(), "ITEM | W:30,M:0");
      r.send("HOLD");                              // taken out by hand, then the next item
      r.hw.ir = false;
      r.hw.grams = 0;
      r.run(1000);
      r.hw.ir = !flat;
      r.hw.grams = 30;
      CHECK(r.until("W:", 2000) > 0);
      r.send("SORT:1");
      r.until("DONE:", 3000);
      CHECK_STR(r.take(), "ITEM | W:30,M:0 | DONE:1");
    }
  }
}

static void chute_takes_the_shorter_way() {
  const long rev = 4096;
  const long bins[4] = {0, 1024, 2048, 3072};
  CHECK(chuteTarget(0, 3072, rev, true) == -1024);    // bin 1 -> bin 4: back 90 degrees
  CHECK(chuteTarget(3072, 0, rev, true) == 4096);     // bin 4 -> bin 1: forward 90 degrees
  CHECK(chuteTarget(-1024, 2048, rev, true) == -2048); // bin 4 (after turning back) -> bin 3: back again
  long half = chuteTarget(0, 2048, rev, true);          // opposite bin: either way is half a turn
  CHECK(half == 2048 || half == -2048);
  CHECK(chuteTarget(5000, 3072, rev, false) == 3072);
  for (long current = -3 * rev; current <= 3 * rev; current += 37) {
    for (long bin : bins) {
      long target = chuteTarget(current, bin, rev, true);
      long move = target - current;
      CHECK(move >= -rev / 2 && move <= rev / 2);           // never more than half a turn
      CHECK(((target % rev) + rev) % rev == bin);           // and it ends over the bin
    }
  }
}

// ---------- random test ----------

static bool valid_line(const std::string& s) {
  static const char* fixed[] = {"READY", "ITEM", "PONG", "ERR:SCALE", "ERR:NOT_EMPTY", "ERR:TIMEOUT",
                                "ERR:STUCK", "ERR:BIN", "ERR:NO_ITEM", "ERR:BUSY", "ERR:UNKNOWN", "ERR:CAL"};
  for (const char* f : fixed)
    if (s == f) return true;
  int a, b, n = 0;
  if ((s.rfind("DONE:", 0) == 0 || s.rfind("MOVED:", 0) == 0) && s.size() == s.find(':') + 2) {
    char d = s.back();
    return d >= '1' && d <= '4';
  }
  if (std::sscanf(s.c_str(), "W:%d,M:%d%n", &a, &b, &n) == 2 && n == (int)s.size())
    return a >= 0 && a <= 99999 && (b == 0 || b == 1);
  char state[16];
  int m, ir;
  if (std::sscanf(s.c_str(), "STATUS:%15[A-Z],G:%d,M:%d,IR:%d%n", state, &a, &m, &ir, &n) == 4 &&
      n == (int)s.size())
    return true;
  float f;
  if (std::sscanf(s.c_str(), "CAL:%f%n", &f, &n) == 1 && n == (int)s.size()) return true;
  return false;
}

static void random_messages_and_sensors_follow_the_protocol(uint32_t seed, uint32_t startClock) {
  std::mt19937 rng(seed);
  auto pick = [&](int n) { return (int)(rng() % (uint32_t)n); };
  Rig r(startClock);
  r.hw.sortDuration = 300 + (uint32_t)pick(1500);
  r.c.begin();

  static const char* commands[] = {"PING", "SORT:1", "SORT:2", "SORT:3", "SORT:4", "SORT:2", "SORT:0",
                                   "SORT:9", "SORT:", "HOLD", "HOLD", "TARE", "STATUS", "CAL:100",
                                   "CAL:x", "MOVE:1", "MOVE:4", "MOVE:8", "sort:3", " hold ", "FOO", ""};
  const int nCommands = (int)(sizeof commands / sizeof commands[0]);

  bool expectW = false;           // ITEM sent, W: (or ERR:SCALE) not yet
  uint32_t itemAt = 0;
  int expectDone = 0;             // bin of an accepted SORT, until DONE or ERR:STUCK
  int expectMoved = 0;            // bin of an accepted MOVE, until MOVED
  bool answered = true;           // SORT or HOLD accepted since the last W:
  uint32_t wAt = 0;
  int readies = 0, items = 0, dones = 0;
  size_t seen = 0;

  for (int step = 0; step < 60000; step++) {
    int a = pick(100);
    if (a < 45) {
      r.run(1 + (uint32_t)pick(a < 40 ? 60 : 3000));
    } else if (a < 55) {
      r.hw.ir = !r.hw.ir;
    } else if (a < 63) {
      r.hw.grams = pick(4) == 0 ? 0 : (float)(pick(600) - 5);
      r.hw.noise = (float)pick(4);
      if (pick(40) == 0) {
        const float bad[] = {NAN, INFINITY, -INFINITY, 3e9f, -3e9f};
        r.hw.grams = bad[pick(5)];
      }
    } else if (a < 67) {
      r.hw.metal = !r.hw.metal;
    } else if (a < 68) {
      r.hw.scaleStopped = !r.hw.scaleStopped;
    } else if (a < 69) {
      r.hw.stuckNext = true;
    } else if (a < 70) {
      std::string junk;
      int len = pick(70);
      for (int i = 0; i < len; i++) {
        char ch = (char)(1 + pick(255));
        if (ch != '\n') junk += ch;
      }
      r.send(junk);
    } else {
      const char* cmd = commands[pick(nCommands)];
      BinController::State before = r.c.state();
      size_t calls = r.hw.sortCalls.size();
      r.send(cmd);
      bool started = r.hw.sortCalls.size() > calls;
      std::string up = cmd;
      for (char& ch : up) ch = (char)toupper((unsigned char)ch);
      if (started) {
        int bin = r.hw.sortCalls.back();
        if (up.find("SORT") != std::string::npos) {
          CHECK(before == BinController::WAITING || before == BinController::HOLDING);
          expectDone = bin;
          answered = true;
        } else {
          CHECK(before == BinController::IDLE);
          expectMoved = bin;
        }
      }
      if (up.find("HOLD") != std::string::npos && before == BinController::WAITING) answered = true;
    }

    for (; seen < r.hw.lines.size(); seen++) {
      const std::string& line = r.hw.lines[seen];
      uint32_t t = r.hw.lineTimes[seen];
      if (!valid_line(line)) {
        std::printf("FAIL [random %u] bad line: %s\n", seed, line.c_str());
        g_failures++;
        return;
      }
      if (line == "READY") {
        readies++;
        CHECK(readies == 1);
      } else if (line == "ITEM") {
        items++;
        CHECK(!expectW && expectDone == 0 && expectMoved == 0);
        expectW = true;
        itemAt = t;
      } else if (line.rfind("W:", 0) == 0) {
        CHECK(expectW);
        CHECK(t - itemAt <= 1000);                         // protocol: W: within 1 s
        expectW = false;
        answered = false;
        wAt = t;
      } else if (line == "ERR:SCALE" && expectW) {
        CHECK(t - itemAt <= 1000);
        expectW = false;
      } else if (line.rfind("DONE:", 0) == 0) {
        dones++;
        CHECK(expectDone == line.back() - '0');
        expectDone = 0;
      } else if (line == "ERR:STUCK") {
        CHECK(expectDone != 0);
        expectDone = 0;
      } else if (line.rfind("MOVED:", 0) == 0) {
        CHECK(expectMoved == line.back() - '0');
        expectMoved = 0;
      } else if (line == "ERR:TIMEOUT") {
        CHECK(!answered);
        CHECK(t - wAt == DECISION_TIMEOUT_MS);
        answered = true;
      }
    }
    if (g_failures > 20) return;
  }
  CHECK(r.hw.startSortWhileRunning == 0);
  CHECK(items > 50 && dones > 10);                         // the random run really sorted things
}

// ---------- main ----------

struct Test {
  const char* name;
  void (*fn)();
};

int main(int argc, char** argv) {
  int seeds = argc > 1 ? std::atoi(argv[1]) : 20;   // random runs, more = slower and more thorough
  const Test tests[] = {
      {"boot_sends_ready_after_zeroing_the_scale", boot_sends_ready_after_zeroing_the_scale},
      {"missing_scale_is_reported_every_2_s_until_it_answers", missing_scale_is_reported_every_2_s_until_it_answers},
      {"item_left_inside_at_power_on_waits_until_taken_out", item_left_inside_at_power_on_waits_until_taken_out},
      {"flicker_at_power_on_is_not_an_item", flicker_at_power_on_is_not_an_item},
      {"short_ir_flash_is_not_an_item", short_ir_flash_is_not_an_item},
      {"item_is_reported_after_150_ms_and_weighed_within_1_s", item_is_reported_after_150_ms_and_weighed_within_1_s},
      {"bouncing_item_is_weighed_once_it_settles", bouncing_item_is_weighed_once_it_settles},
      {"weight_that_never_settles_is_sent_by_the_deadline", weight_that_never_settles_is_sent_by_the_deadline},
      {"negative_weight_is_sent_as_zero", negative_weight_is_sent_as_zero},
      {"metal_must_be_seen_for_30_ms", metal_must_be_seen_for_30_ms},
      {"flat_item_the_ir_misses_is_found_by_weight", flat_item_the_ir_misses_is_found_by_weight},
      {"small_weight_is_not_an_item", small_weight_is_not_an_item},
      {"sort_sends_done_and_the_item_is_reported_once", sort_sends_done_and_the_item_is_reported_once},
      {"shaking_floor_after_done_is_not_a_new_item", shaking_floor_after_done_is_not_a_new_item},
      {"ir_flash_while_the_floor_closes_is_not_stuck", ir_flash_while_the_floor_closes_is_not_stuck},
      {"stuck_item_is_reported_and_can_be_sorted_again", stuck_item_is_reported_and_can_be_sorted_again},
      {"held_item_waits_for_the_users_answer", held_item_waits_for_the_users_answer},
      {"no_answer_within_10_s_keeps_the_item", no_answer_within_10_s_keeps_the_item},
      {"held_item_taken_out_then_the_next_one", held_item_taken_out_then_the_next_one},
      {"scale_that_stops_during_weighing_is_an_error", scale_that_stops_during_weighing_is_an_error},
      {"broken_scale_readings_are_an_error_not_a_weight", broken_scale_readings_are_an_error_not_a_weight},
      {"wrong_sort_messages", wrong_sort_messages},
      {"hold_when_there_is_nothing_to_hold_is_ignored", hold_when_there_is_nothing_to_hold_is_ignored},
      {"tare_only_with_an_empty_chamber", tare_only_with_an_empty_chamber},
      {"message_parsing", message_parsing},
      {"manual_test_commands", manual_test_commands},
      {"works_across_the_49_day_millis_wrap", works_across_the_49_day_millis_wrap},
      {"items_are_found_at_any_uptime", items_are_found_at_any_uptime},
      {"chute_takes_the_shorter_way", chute_takes_the_shorter_way},
  };
  for (const Test& t : tests) {
    g_test = t.name;
    int before = g_failures;
    t.fn();
    std::printf("%s %s\n", g_failures == before ? "ok  " : "FAIL", t.name);
  }

  int before = g_failures;
  for (int s = 1; s <= seeds; s++) {
    g_test = "random";
    // every third run starts just before the millis() wrap
    uint32_t start = s % 3 == 0 ? 0xFFFFFFFFu - (uint32_t)s * 7919u : 1000u * (uint32_t)s;
    random_messages_and_sensors_follow_the_protocol((uint32_t)s, start);
  }
  std::printf("%s random_messages_and_sensors_follow_the_protocol (%d runs x 60000 steps)\n",
              g_failures == before ? "ok  " : "FAIL", seeds);

  std::printf("\n%d checks, %d failed\n", g_checks, g_failures);
  return g_failures == 0 ? 0 : 1;
}
