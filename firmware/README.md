# Firmware (ESP32)

Owner: Praneeth Nishshanka

The ESP32 reads the sensors, drives the motors and talks to the laptop over USB serial. It does not decide anything: the laptop decides, the ESP does what it is told and reports what it sees. Messages: [../docs/protocol.md](../docs/protocol.md).

Board: ESP32 dev board from the professor.

## Files

| File | What it does |
|---|---|
| [smart_bin/smart_bin.ino](smart_bin/smart_bin.ino) | Starts everything, passes serial input to the controller |
| [smart_bin/config.h](smart_bin/config.h) | **Every pin, timing and calibration value.** Change values here only |
| [smart_bin/bin_controller.cpp](smart_bin/bin_controller.cpp) | The state machine: follows the protocol, no hardware code |
| [smart_bin/esp32_hardware.cpp](smart_bin/esp32_hardware.cpp) | The real parts: IR, HX711, metal sensor, chute stepper, floor servo |
| [smart_bin/hardware.h](smart_bin/hardware.h) | What the controller needs from the hardware |
| [test/host_sim.cpp](test/host_sim.cpp) | Runs the same controller on a computer with simulated sensors |
| [platformio.ini](platformio.ini) | PlatformIO build (optional, the Arduino IDE works too) |

## Build and upload

**Arduino IDE**
1. Boards Manager: install "esp32" by Espressif.
2. Library Manager: install **HX711** (Bogdan Necula), **ESP32Servo** (Kevin Harrington), **AccelStepper** (Mike McCauley).
3. Open `smart_bin/smart_bin.ino`, board "ESP32 Dev Module", choose the COM port, Upload.

**PlatformIO**: from this folder, `pio run -t upload`, then `pio device monitor`.

## Wiring

| Part | Power | ESP32 pin |
|---|---|---|
| IR sensor (FC-51) OUT | ESP 3.3 V | GPIO 27 |
| HX711 DT / SCK (+ 1 kg load cell) | ESP 3.3 V | GPIO 16 / GPIO 4 |
| SG90 servo signal (tips the chamber floor) | 5 V charger | GPIO 13 |
| ULN2003 IN1 / IN2 / IN3 / IN4 (28BYJ-48, turns the chute) | 5 V charger | GPIO 25 / 26 / 32 / 33 |
| LJ12A3-4-Z/BX metal sensor | 9 V battery | through a PC817: PC817 collector to GPIO 23, emitter to GND |
| Status LED (on the board) | | GPIO 2, on while an item is in the chamber |

The pins are in `config.h`. If you change the wiring, change them there.

Rules:
1. Never connect more than 3.3 V to an ESP32 pin. It is not 5 V tolerant.
2. Power the motors from the 5 V charger, not from the ESP. A moving servo can reset the ESP.
3. Connect the ESP GND and the charger GND together, otherwise the motors can't read the signals.
4. Inputs use the internal pull-up, so don't move them to GPIO 34 to 39 (no pull-up there). Never use GPIO 6 to 11.

## First test on the bench, step by step

Serial Monitor at 115200 baud, line ending "Newline". Type the commands in the input box.

1. **ESP alone.** Upload with nothing connected. You should see `ERR:SCALE` every 2 seconds: the HX711 is missing.
2. **Scale.** Connect the HX711 and the load cell, chamber empty, press reset. You should see `READY`. Type `PING`, you get `PONG`. Type `STATUS`, you get `STATUS:IDLE,G:0,M:0,IR:0`.
3. **Calibrate the scale** (once). Put a known weight in the chamber, for example 100 g. Wait for `ITEM` and `W:...`, then type `CAL:100`. The ESP answers `CAL:<number>`. Write that number into `SCALE_FACTOR` in `config.h` and upload again. Check: the same weight now gives `W:100,...`.
4. **IR sensor.** Hold your hand in front of it and type `STATUS`: `IR:1`. If it shows the opposite (1 when nothing is there), set `IR_ACTIVE_LOW` to `false`.
5. **Metal sensor.** Hold a can at the sensor face and type `STATUS`: `M:1`. If it is reversed, change `METAL_ACTIVE_LOW`.
6. **Mechanism.** Turn the chute to bin 1 by hand **before** switching on (there is no home sensor). Type `MOVE:2`, `MOVE:3`, `MOVE:4`, `MOVE:1`. Each one turns the chute, opens and closes the floor and answers `MOVED:<bin>`. Adjust `CHUTE_BIN2_STEPS` and the others until the chute stops exactly over each bin, and `FLOOR_OPEN_DEG` until the item falls cleanly.
7. **Whole cycle by hand.** Drop an item: `ITEM`, then `W:<grams>,M:<0|1>`. Type `SORT:2`: the item goes to bin 2 and you get `DONE:2`.
8. **With the laptop.** Close the Serial Monitor (only one program can use the port), then from the repository root: `python -m app.esp_console --port COM5` to watch the messages, and `python -m app.server --port COM5` for the whole system.

## How it works

```text
STARTING --scale OK, chamber empty-->  IDLE      sends READY
IDLE     --IR or scale sees an item--> WEIGHING  sends ITEM
WEIGHING --weight settled (< 1 s)-->   WAITING   sends W:<g>,M:<0|1>
WAITING  --SORT:<bin>-->               SORTING
WAITING  --HOLD, or 10 s timeout-->    HOLDING   (timeout sends ERR:TIMEOUT)
HOLDING  --SORT:<bin>-->               SORTING   the user answered on the screen
HOLDING  --item taken out-->           IDLE
SORTING  --mechanism finished-->       IDLE      sends DONE:<bin>, or ERR:STUCK if the item is still there
```

- The IR must see the item for 150 ms before `ITEM`, so a hand passing the opening doesn't count.
- The IR can miss a flat item lying on the floor, so 5 g or more on the scale also counts as an item.
- The weight is the average of the last 4 samples once they agree within 2 g. The metal sensor is read every 10 ms while weighing.
- After `DONE` the sensors are ignored for 0.5 s, so the shaking floor is not reported as a new item.
- Error codes are listed in [../docs/protocol.md](../docs/protocol.md).

## Timing

With the settings in `config.h` (28BYJ-48 in half-step mode, 900 steps/s), sorting takes:

| Chute move | Turn | Floor open and close | From `SORT` to `DONE` |
|---|---|---|---|
| Same bin | 0 s | 0.85 s | about 0.9 s |
| Next bin (90°) | about 1.4 s | 0.85 s | about 2.3 s |
| Opposite bin (180°) | about 2.6 s | 0.85 s | about 3.4 s |

Before `SORT` there is about 0.6 s for weighing, the photo and the model. So the 2 second target (from `ITEM` to `DONE`) is only reached for items that go to the bin the chute already points at. The 28BYJ-48 is slow. To go faster, raise `CHUTE_MAX_SPEED` as long as the motor doesn't skip steps, shorten `DROP_MS`, or choose a faster mechanism. The laptop waits up to 5 s for `DONE`, so the slow moves still work.

## If the conveyor works differently

The protocol doesn't change: the laptop only says which bin. Change `startSort()` and `update()` in `esp32_hardware.cpp` (the "Mechanism" part) and the mechanism values in `config.h`. The controller, the laptop app and the tests stay the same.

## Testing without the parts

`tests/test_firmware.py` compiles `bin_controller.cpp` for the computer and connects the laptop app's own code to it, with simulated sensors: the full cycle, metal items, flat items, holding, timeouts, a stuck item, wrong messages and startup errors. It needs a C++ compiler (g++, or `pip install ziglang`) and is skipped otherwise. From the repository root:

```
python -m unittest tests.test_firmware -v
```
