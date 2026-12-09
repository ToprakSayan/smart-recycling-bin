#include "esp32_hardware.h"

#include <AccelStepper.h>
#include <Arduino.h>
#include <ESP32Servo.h>
#include <HX711.h>

#include "chute_math.h"
#include "config.h"

static HX711 scale;
static Servo floorServo;
// 28BYJ-48 with a ULN2003 board: AccelStepper wants the pins in the order IN1, IN3, IN2, IN4.
static AccelStepper chute(AccelStepper::HALF4WIRE, PIN_STEPPER_IN1, PIN_STEPPER_IN3,
                          PIN_STEPPER_IN2, PIN_STEPPER_IN4);

static const long BIN_STEPS[4] = {CHUTE_BIN1_STEPS, CHUTE_BIN2_STEPS, CHUTE_BIN3_STEPS,
                                  CHUTE_BIN4_STEPS};

void Esp32Hardware::begin() {
  pinMode(PIN_IR, INPUT_PULLUP);
  pinMode(PIN_METAL, INPUT_PULLUP);

  factor_ = SCALE_FACTOR;
  scale.begin(PIN_HX711_DT, PIN_HX711_SCK);
  scale.set_scale(factor_);

  floorServo.setPeriodHertz(50);
  floorServo.attach(PIN_SERVO, 500, 2400);
  floorServo.write(FLOOR_CLOSED_DEG);

  chute.setMaxSpeed(CHUTE_MAX_SPEED);
  chute.setAcceleration(CHUTE_ACCELERATION);
  chute.setCurrentPosition(0);   // no home sensor: the chute must point at bin 1 at power on
  chute.disableOutputs();        // no current through the coils while standing still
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

float Esp32Hardware::readGrams() { return scale.get_units(1); }

void Esp32Hardware::tareScale() { scale.tare(TARE_SAMPLES); }

float Esp32Hardware::calibrate(float knownGrams) {
  double raw = scale.get_value(TARE_SAMPLES);   // reading minus the tare offset
  double factor = raw / (double)knownGrams;     // negative if the load cell wires are swapped
  if (fabs(factor) < 1.0) return 0;             // almost nothing on the scale: keep the old factor
  factor_ = (float)factor;
  scale.set_scale(factor_);
  return factor_;
}

// ---------- Mechanism ----------
// Rotating chute + tipping floor (mechanical/README.md):
//   1. turn the chute to the bin (and hold it CHUTE_SETTLE_MS)
//   2. open the floor, the item falls   3. close the floor
// If the conveyor design is different, change startSort() and update() below.
// Nothing else in the firmware or in the laptop app has to change.

void Esp32Hardware::startSort(int bin) {
  long target = chuteTarget(chute.currentPosition(), BIN_STEPS[bin - 1], CHUTE_STEPS_PER_REV,
                            CHUTE_SHORTEST_PATH);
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
      if (millis() - phaseSince_ >= CHUTE_SETTLE_MS) {
        chute.disableOutputs();       // off before the servo moves: they never draw current together
        floorServo.write(FLOOR_OPEN_DEG);
        phase_ = DROPPING;
        phaseSince_ = millis();
      }
      break;
    case DROPPING:
      if (millis() - phaseSince_ >= DROP_MS) {
        floorServo.write(FLOOR_CLOSED_DEG);
        phase_ = CLOSING;
        phaseSince_ = millis();
      }
      break;
    case CLOSING:
      if (millis() - phaseSince_ >= FLOOR_CLOSE_MS) phase_ = READY_PHASE;
      break;
  }
}

void Esp32Hardware::sendLine(const char* line) {
  Serial.print(line);
  Serial.print('\n');   // protocol: every line ends with \n only
}
