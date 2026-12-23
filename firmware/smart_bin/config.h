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
// Calibrate once: put a known weight in the chamber and send CAL:<grams> (for example CAL:100).
// The ESP answers CAL:<factor> and keeps it in its flash memory, through resets and power off.
// SCALE_FACTOR is only used until the first CAL. Writing the CAL number here too is a good backup.
#ifndef SCALE_FACTOR
#define SCALE_FACTOR 420.0f
#endif
#define TARE_SAMPLES 10       // samples averaged when zeroing (about 1 s at 10 samples per second)
#define SCALE_SAMPLE_TIMEOUT_MS 300  // TARE / CAL give up if the HX711 sends no sample this long
#define SETTLE_SAMPLES 4      // the last this many samples must agree ...
#define SETTLE_TOLERANCE_G 2.0f  // ... within this many grams
#ifndef WEIGH_MIN_MS
#define WEIGH_MIN_MS 300      // wait at least this long after ITEM, the item bounces when it lands
#endif
#ifndef WEIGH_MAX_MS
#define WEIGH_MAX_MS 850      // protocol: W: within 1 s after ITEM, so send the best value by then
#endif

// Zero tracking: while the chamber is empty, if the reading stays within ZERO_TRACK_MAX_G of zero
// for ZERO_TRACK_SAMPLES samples in a row (and they agree within ZERO_TRACK_SPREAD_G), the scale is
// zeroed again. Slow drift then never adds up to a false item. A sudden jump of 5 g or more still
// counts as an item, so check STATUS shows G:0 after the floor has moved a few times.
#define ZERO_TRACK_MAX_G 3.0f
#define ZERO_TRACK_SPREAD_G 1.0f
#define ZERO_TRACK_SAMPLES 10     // one second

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
// There is no home sensor. The ESP keeps the chute position in its flash memory, so it survives
// a reset (the laptop app resets the ESP when it opens the port) and power off. The first time,
// or after turning the chute by hand, turn it to bin 1 and send HOME. If the ESP was reset while
// the chute was turning, it sends ERR:HOME instead of READY until it gets HOME.
//
// Half-steps in one turn of the chute. It need not be a whole number. Most 28BYJ-48 have a
// 63.68:1 gearbox: 4075.77. Some are exactly 64:1: 4096. If bin 1 creeps away when the chute keeps
// turning the same way, this is wrong for your motor: README bench step 7 "Steps per turn" shows how to measure it.
#ifndef CHUTE_STEPS_PER_REV
#define CHUTE_STEPS_PER_REV 4075.77
#endif
#define CHUTE_MAX_SPEED 900.0f     // steps per second; raise it if the motor keeps up, lower it if it skips
#define CHUTE_ACCELERATION 3000.0f // steps per second squared
// Where bins 1 to 4 are, in degrees from bin 1. Decimals are fine (for example 91.5).
#define CHUTE_BIN1_DEG 0.0
#define CHUTE_BIN2_DEG 90.0
#define CHUTE_BIN3_DEG 180.0
#define CHUTE_BIN4_DEG 270.0
#define CHUTE_SETTLE_MS 30         // coils stay on after the last step so the rotor gets there
#define CHUTE_SHORTEST_PATH true   // turn whichever way is shorter (false: never pass 0, but 270 degree moves take 4.6 s)

#define FLOOR_CLOSED_DEG 0         // servo angle that holds the item in the chamber
#define FLOOR_OPEN_DEG 45          // servo angle that tips the item into the chute. Not more than
                                   // 45: the metal sensor under the tray would hit the load cell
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
#define SCALE_RETRY_MS 2000   // while the HX711 does not answer (or the chute is lost), repeat the error this often
