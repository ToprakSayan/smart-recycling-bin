// Every pin, timing and calibration value of the bin, in one place.
// Change the values here, not in the other files.
//
// Each value is wrapped in #ifndef so the computer simulation (firmware/test) can use
// shorter timings. On the ESP32 the values below are used as written.

#pragma once

// ---------- Serial link to the laptop (docs/protocol.md) ----------
#ifndef SERIAL_BAUD
#define SERIAL_BAUD 115200
#endif

// ---------- Pins (ESP32 DevKit) ----------
// Inputs use the internal pull-up, so do not move them to GPIO 34 to 39 (they have none).
// GPIO 6 to 11 are used by the flash chip, never use them. GPIO 16 and 17 are taken by the
// PSRAM on WROVER boards, so they are not used either.
#define PIN_IR          27   // IR obstacle sensor output
#define PIN_METAL       23   // PC817 output (collector), the metal sensor drives the PC817 LED
#define PIN_HX711_DT    19
#define PIN_HX711_SCK   18
#define PIN_SERVO       13   // SG90 signal, tips the chamber floor
#define PIN_STEPPER_IN1 25   // ULN2003 IN1 to IN4, turns the chute
#define PIN_STEPPER_IN2 26
#define PIN_STEPPER_IN3 32
#define PIN_STEPPER_IN4 33
#define PIN_STATUS_LED   2   // LED on the board: on while an item is in the chamber

// Most IR modules (FC-51) pull their output LOW when they see something.
#ifndef IR_ACTIVE_LOW
#define IR_ACTIVE_LOW    true
#endif
// Metal sensor through the PC817 with INPUT_PULLUP: metal pulls the pin LOW.
#ifndef METAL_ACTIVE_LOW
#define METAL_ACTIVE_LOW true
#endif

// ---------- IR sensor ----------
#ifndef IR_PRESENT_MS
#define IR_PRESENT_MS 150    // the IR must see the item this long before ITEM is sent
#endif
#ifndef IR_CLEAR_MS
#define IR_CLEAR_MS 500      // the IR must see nothing this long to count the chamber as empty
#endif

// ---------- Scale (HX711 + 1 kg load cell) ----------
// Find SCALE_FACTOR once: put a known weight in the empty chamber and send CAL:<grams>
// (for example CAL:100). The ESP answers CAL:<factor>; write that number here.
#ifndef SCALE_FACTOR
#define SCALE_FACTOR 420.0f
#endif
#define TARE_SAMPLES 10       // samples averaged when zeroing (about 1 s at 10 samples per second)
#define SETTLE_SAMPLES 4      // the last this many samples must agree ...
#define SETTLE_TOLERANCE_G 2.0f  // ... within this many grams
#ifndef WEIGH_MIN_MS
#define WEIGH_MIN_MS 300      // wait at least this long after ITEM, the item bounces when it lands
#endif
#ifndef WEIGH_MAX_MS
#define WEIGH_MAX_MS 850      // protocol: W: within 1 s after ITEM, so send the best value by then
#endif

// The IR can miss a flat item lying on the floor, so the weight also counts:
#define WEIGHT_TRIGGER_G 5.0f     // this much weight in 3 samples in a row = an item is in the chamber
#define EMPTY_MAX_G 3.0f          // below this in 3 samples in a row = no weight in the chamber
#define WEIGHT_TRIGGER_SAMPLES 3
#ifndef REARM_MS
#define REARM_MS 500              // after DONE, ignore the sensors this long (the floor is still shaking)
#endif

// ---------- Metal sensor ----------
#define METAL_SAMPLE_MS 10    // read the metal sensor every 10 ms while weighing
#define METAL_MIN_SAMPLES 3   // metal if it was active in at least 3 readings (30 ms)

// ---------- Waiting for the laptop ----------
#ifndef DECISION_TIMEOUT_MS
#define DECISION_TIMEOUT_MS 10000  // protocol: no SORT or HOLD within 10 s -> keep the item, ERR:TIMEOUT
#endif

// ---------- Mechanism: rotating chute (28BYJ-48) + tipping floor (SG90) ----------
// This follows the design in mechanical/README.md. If the conveyor works differently,
// only esp32_hardware.cpp (the "Mechanism" part) and these values need to change.
//
// The chute must point at bin 1 when the ESP is switched on: there is no home sensor.
#define CHUTE_STEPS_PER_REV 4096   // 28BYJ-48 in half-step mode
#define CHUTE_MAX_SPEED 900.0f     // steps per second; raise it if the motor keeps up, lower it if it skips
#define CHUTE_ACCELERATION 3000.0f // steps per second squared
// Chute position for bins 1 to 4, in steps from the start position (bin 1).
#define CHUTE_BIN1_STEPS 0
#define CHUTE_BIN2_STEPS 1024      // 90 degrees
#define CHUTE_BIN3_STEPS 2048      // 180 degrees
#define CHUTE_BIN4_STEPS 3072      // 270 degrees
#define CHUTE_SETTLE_MS 30         // coils stay on after the last step so the rotor gets there
#define CHUTE_SHORTEST_PATH true   // turn whichever way is shorter (false: never pass through 360/0)

#define FLOOR_CLOSED_DEG 0         // servo angle that holds the item in the chamber
#define FLOOR_OPEN_DEG 70          // servo angle that tips the item into the chute
#ifndef DROP_MS
#define DROP_MS 600                // how long the floor stays open
#endif
#ifndef FLOOR_CLOSE_MS
#define FLOOR_CLOSE_MS 250         // time for the floor to close again before DONE
#endif
// After sorting, if the IR still sees something for IR_PRESENT_MS, the item is stuck:
// ERR:STUCK instead of DONE. (A short flash of the falling item or the closing floor is ignored.)
#define CHECK_EMPTY_AFTER_SORT true

// ---------- Startup ----------
#define SCALE_RETRY_MS 2000   // while the HX711 does not answer, send ERR:SCALE this often
