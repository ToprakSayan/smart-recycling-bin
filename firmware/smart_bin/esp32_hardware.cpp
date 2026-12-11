#include "esp32_hardware.h"

#include <AccelStepper.h>
#include <Arduino.h>
#include <ESP32Servo.h>
#include <HX711.h>
#include <Preferences.h>

#include "chute_math.h"
#include "config.h"

static HX711 scale;
static Servo floorServo;
static Preferences store;   // flash memory: keeps the chute position through resets and power off
// 28BYJ-48 with a ULN2003 board: AccelStepper wants the pins in the order IN1, IN3, IN2, IN4.
static AccelStepper chute(AccelStepper::HALF4WIRE, PIN_STEPPER_IN1, PIN_STEPPER_IN3,
                          PIN_STEPPER_IN2, PIN_STEPPER_IN4);

static const double BIN_DEG[4] = {CHUTE_BIN1_DEG, CHUTE_BIN2_DEG, CHUTE_BIN3_DEG, CHUTE_BIN4_DEG};

void Esp32Hardware::begin() {
  pinMode(PIN_IR, INPUT_PULLUP);
  pinMode(PIN_METAL, INPUT_PULLUP);
  store.begin("smart_bin", false);

  // The last CAL result is kept in the flash; SCALE_FACTOR is only used until the first CAL.
  factor_ = store.getFloat("factor", SCALE_FACTOR);
  scale.begin(PIN_HX711_DT, PIN_HX711_SCK);
  // On the ESP32 the library leaves DT floating. With the pull-up an unplugged HX711 reads "not
  // ready" (ERR:SCALE) instead of random samples.
  pinMode(PIN_HX711_DT, INPUT_PULLUP);
  scale.set_scale(factor_);

  floorServo.setPeriodHertz(50);
  floorServo.attach(PIN_SERVO, 500, 2400);
  floorServo.write(FLOOR_CLOSED_DEG);

  chute.setMaxSpeed(CHUTE_MAX_SPEED);
  chute.setAcceleration(CHUTE_ACCELERATION);
  // No home sensor: the position comes from the flash. Nothing saved yet (the very first start):
  // the chute must point at bin 1. "moving" still set: the ESP was reset during a move.
  chute.setCurrentPosition(store.getLong("chute", 0));
  chuteKnown_ = !store.getBool("moving", false);
  chute.disableOutputs();        // no current through the coils while standing still
  phase_ = READY_PHASE;
}

uint32_t Esp32Hardware::now() { return millis(); }

bool Esp32Hardware::itemSensed() {
  return digitalRead(PIN_IR) == (IR_ACTIVE_LOW ? LOW : HIGH);
}

bool Esp32Hardware::metalSensed() {
  return digitalRead(PIN_METAL) == (METAL_ACTIVE_LOW ? LOW : HIGH);
}

// ---------- Scale ----------

bool Esp32Hardware::scaleConnected() { return scale.wait_ready_timeout(1000); }

bool Esp32Hardware::scaleReady() { return scale.is_ready(); }

float Esp32Hardware::readGrams() { return scale.get_units(1); }   // only called when scaleReady()

// Average of several raw samples, false if the HX711 stops answering. The library's own tare()
// and get_value() wait forever for a sample: with the scale cable off, TARE or CAL would freeze
// the ESP and it would never answer the laptop again.
static bool readRawAverage(int times, double& average) {
  long sum = 0;
  for (int i = 0; i < times; i++) {
    if (!scale.wait_ready_timeout(SCALE_SAMPLE_TIMEOUT_MS)) return false;
    sum += scale.read();
  }
  average = (double)sum / times;
  return true;
}

void Esp32Hardware::tareScale() {
  double raw;
  if (readRawAverage(TARE_SAMPLES, raw)) scale.set_offset(lround(raw));   // else keep the old zero
}

void Esp32Hardware::zeroBy(float grams) {
  scale.set_offset(scale.get_offset() + lround((double)grams * (double)factor_));
}

float Esp32Hardware::calibrate(float knownGrams) {
  double average;
  if (!readRawAverage(TARE_SAMPLES, average)) return 0;   // scale not answering: keep the old factor
  double raw = average - (double)scale.get_offset();      // reading minus the tare offset
  double factor = raw / (double)knownGrams;     // negative if the load cell wires are swapped
  if (fabs(factor) < 1.0) return 0;             // almost nothing on the scale: keep the old factor
  factor_ = (float)factor;
  scale.set_scale(factor_);
  store.putFloat("factor", factor_);            // kept through resets (the app resets the ESP)
  return factor_;
}

// ---------- Mechanism ----------
// Rotating chute + tipping floor (mechanical/README.md):
//   1. turn the chute to the bin (and hold it CHUTE_SETTLE_MS)
//   2. open the floor, the item falls   3. close the floor
// If the conveyor design is different, change startSort() and update() below.
// Nothing else in the firmware or in the laptop app has to change.

void Esp32Hardware::startSort(int bin) {
  long target = chuteTarget(chute.currentPosition(), BIN_DEG[bin - 1], CHUTE_STEPS_PER_REV,
                            CHUTE_SHORTEST_PATH);
  if (target != chute.currentPosition()) store.putBool("moving", true);   // cleared when it stops
  chute.enableOutputs();
  chute.moveTo(target);
  phase_ = TURNING;
  phaseSince_ = millis();
}

bool Esp32Hardware::sortRunning() { return phase_ != READY_PHASE; }

void Esp32Hardware::update() {
  switch (phase_) {
    case READY_PHASE:
      break;
    case TURNING:
      chute.run();
      if (chute.distanceToGo() == 0) {
        phase_ = SETTLING;
        phaseSince_ = millis();
      }
      break;
    case SETTLING:
      // The coils stay on a moment so the rotor really reaches the last step. Switched off at
      // once, it stops one half-step short and the error adds up over many sorts.
      if ((uint32_t)(millis() - phaseSince_) >= CHUTE_SETTLE_MS) {
        chute.disableOutputs();       // off before the servo moves: they never draw current together
        // Saved before the floor opens: if the servo pulls the 5 V down and resets the ESP, the
        // position is already safe.
        if (store.getBool("moving", false)) {
          store.putLong("chute", (int32_t)chute.currentPosition());
          store.putBool("moving", false);
        }
        floorServo.write(FLOOR_OPEN_DEG);
        phase_ = DROPPING;
        phaseSince_ = millis();
      }
      break;
    case DROPPING:
      if ((uint32_t)(millis() - phaseSince_) >= DROP_MS) {
        floorServo.write(FLOOR_CLOSED_DEG);
        phase_ = CLOSING;
        phaseSince_ = millis();
      }
      break;
    case CLOSING:
      if ((uint32_t)(millis() - phaseSince_) >= FLOOR_CLOSE_MS) phase_ = READY_PHASE;
      break;
  }
}

bool Esp32Hardware::chuteKnown() { return chuteKnown_; }

void Esp32Hardware::homeChute() {
  chute.setCurrentPosition(0);
  store.putLong("chute", 0);
  store.putBool("moving", false);
  chuteKnown_ = true;
}

void Esp32Hardware::sendLine(const char* line) {
  Serial.print(line);
  Serial.print('\n');   // protocol: every line ends with \n only
}
