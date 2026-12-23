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
| [smart_bin/chute_math.h](smart_bin/chute_math.h) | Which way the chute turns to reach a bin |
| [test/](test) | Tests on the computer, see "Testing without the parts" below |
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
| HX711 DT / SCK (+ 1 kg load cell) | ESP 3.3 V | GPIO 19 / GPIO 18 |
| SG90 servo signal (tips the chamber floor) | 5 V charger | GPIO 13 |
| ULN2003 IN1 / IN2 / IN3 / IN4 (28BYJ-48, turns the chute) | 5 V charger | GPIO 25 / 26 / 32 / 33 |
| LJ12A3-4-Z/BX metal sensor | 9 V battery | through a PC817 (below): PC817 collector to GPIO 23, emitter to GND |
| Status LED (on the board) | | GPIO 2, on while an item is in the chamber |

The pins are in `config.h`. If you change the wiring, change them there.

Metal sensor through the PC817. The LJ12A3-4-Z/BX is an NPN sensor: when it sees metal it pulls its black wire to 0 V.

| From | To |
|---|---|
| Battery +9 V | 1 kΩ resistor, then PC817 anode (pin 1) |
| PC817 cathode (pin 2) | sensor black wire |
| Sensor brown / blue | battery +9 V / battery 0 V |
| PC817 collector (pin 4) / emitter (pin 3) | GPIO 23 / ESP GND |

Without the 1 kΩ resistor the PC817's LED burns out. The battery's 0 V stays apart from the ESP GND: keeping the 9 V away from the ESP is what the PC817 is for.

Rules:
1. Never connect more than 3.3 V to an ESP32 pin. It is not 5 V tolerant.
2. Power the motors from the 5 V charger, not from the ESP. Use a charger of 2 A or more and put a 470 µF capacitor across its 5 V and GND, near the motors (long leg, +, to 5 V). A moving servo or a weak charger can reset the ESP.
3. Connect the ESP GND and the charger GND together, otherwise the motors can't read the signals.
4. Inputs use the internal pull-up, so don't move them to GPIO 34 to 39 (no pull-up there). Never use GPIO 6 to 11 (flash chip). GPIO 16 and 17 are left free because some boards use them for extra memory (PSRAM).

## First test on the bench, step by step

Serial Monitor at 115200 baud, line ending "Newline". Type the commands in the input box.

1. **ESP alone.** Upload with nothing connected. You should see `ERR:SCALE` every 2 seconds: the HX711 is missing.
2. **Scale.** Connect the HX711 and the load cell, chamber empty, press reset. You should see `READY`. Type `PING`, you get `PONG`. Type `STATUS`, you get `STATUS:IDLE,G:0,M:0,IR:0`.
3. **Calibrate the scale** (once). Put a known weight in the chamber, for example 100 g, and type `CAL:100` (no need to wait for `ITEM`; if it answers `ERR:BUSY`, the ESP is still weighing: wait a second and send it again). The ESP answers `CAL:<number>` and keeps it in its flash memory, so it stays after a reset, a power cut or a new upload. Also write the number into `SCALE_FACTOR` in `config.h` as a backup (it is only used before the first `CAL`; to change the factor later, just send `CAL` again). Check: take the weight out, put it back, you get `W:100,...`. If `STATUS` shows a negative `G` with the weight on, the load cell wires are the other way round: `CAL` still works and gives a negative number, which is fine. `ERR:CAL` means the scale sees almost nothing: check the weight and the wiring, the old value is kept.
4. **IR sensor.** Hold your hand in front of it and type `STATUS`: `IR:1`. If it shows the opposite (1 when nothing is there), set `IR_ACTIVE_LOW` to `false`.
5. **Metal sensor.** Hold a can at the sensor face and type `STATUS`: `M:1`. If it is reversed, change `METAL_ACTIVE_LOW`.
6. **Mechanism.** Turn the chute to bin 1 by hand and type `HOME` (answer `HOMED`). There is no home sensor: from now on the ESP keeps the chute position in its flash memory (see "Chute position" below). Type `MOVE:2`, `MOVE:3`, `MOVE:4`, `MOVE:1`. Each one turns the chute, opens and closes the floor and answers `MOVED:<bin>` (only with an empty chamber, otherwise `ERR:BUSY`). If a bin is not exactly under the chute, change its angle (`CHUTE_BIN2_DEG` and the others). If an item does not fall cleanly, keep the floor open longer (`DROP_MS`). Do not set `FLOOR_OPEN_DEG` above 45: the metal sensor under the tray would hit the load cell.
7. **Steps per turn.** Put a mark on the chute and on bin 1. Type `MOVE:2`, `MOVE:3`, `MOVE:4`, `MOVE:1` ten times: the chute makes 10 full turns the same way and should stop exactly at bin 1. Most 28BYJ-48 motors need 4075.77 half-steps per turn (`CHUTE_STEPS_PER_REV`), some need 4096, and the difference is about 18° after 10 turns. If the chute ends D degrees past bin 1 (further in the direction it was turning), set `CHUTE_STEPS_PER_REV` to old / (1 + D / 3600); if it ends D degrees short, to old / (1 - D / 3600). Going back and forth (`MOVE:4`, `MOVE:1`) does not show this error, because there it cancels out.
8. **Zero.** After the moves, chamber empty, type `STATUS`: `G` should be 0. The ESP takes out slow drift of the scale by itself (up to 3 g, when the chamber is empty and the reading is steady for 1 s). If `G` stays away from 0, check that nothing touches the load cell or the chamber.
9. **Whole cycle by hand.** Drop an item: `ITEM`, then `W:<grams>,M:<0|1>`. Type `SORT:2`: the item goes to bin 2 and you get `DONE:2`.
10. **With the laptop.** Close the Serial Monitor (only one program can use the port), then from the repository root: `python -m app.esp_console --port COM5` to watch the messages, and `python -m app.server --port COM5` for the whole system. Both restart the ESP when they connect, the same way the upload does, because the ESP says `READY` only when it starts (just opening the port doesn't restart it reliably). To watch the ESP without restarting it, add `--no-reset` to `esp_console`.

## How it works

```text
STARTING --scale OK, chamber empty-->  IDLE      sends READY (else ERR:SCALE, ERR:HOME or ERR:NOT_EMPTY)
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
- After the last step the chute coils stay on for 30 ms, so the rotor really gets there, then they switch off before the floor opens. (Switched off at once, the chute stopped half a step short every time and drifted away from the bins.)
- After sorting, the IR must still see the item for 150 ms before `ERR:STUCK`, so the falling item or the closing floor doesn't count.
- After `DONE` the sensors are ignored for 0.5 s, so the shaking floor is not reported as a new item.
- A flat item that stays on the floor after sorting is not seen by the IR, so there is no `ERR:STUCK`. The scale then reports it as a new item and it is counted twice. If this happens, keep the floor open longer (`DROP_MS`).
- `STATUS` shows the weight with its sign, so swapped load cell wires show up as a negative `G`.
- Error codes are listed in [../docs/protocol.md](../docs/protocol.md).

## Chute position

There is no home sensor, so the ESP has to remember where the chute is. It saves the position in its flash memory after every move, before the floor opens, and keeps it through resets and power cuts. This matters because the laptop app restarts the ESP at every start (step 10), and a moving servo can reset it too.

If the ESP is reset while the chute is turning, it can't know where the chute stopped. Then it sends `ERR:HOME` every 2 s instead of `READY`, and the laptop app stops with `EspError: HOME`. To fix it:

1. Turn the chute to bin 1 by hand.
2. Open the Serial Monitor (115200, Newline) and type `HOME`. The ESP answers `HOMED`, then `READY`.
3. Close the Serial Monitor and start the app again.

Also send `HOME` whenever the chute was turned by hand, for example while building. A move writes the flash 3 times; the flash lasts far longer than this project needs.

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

Everything below runs on a computer, before any part arrives. It needs a C++ compiler (g++, or `pip install ziglang`); without one the tests are skipped. From the repository root:

```
python -m unittest tests.test_firmware -v
```

| Test | What it checks |
|---|---|
| [test/controller_test.cpp](test/controller_test.cpp) | The state machine with a simulated clock, millisecond by millisecond: every timing (debounce, settling, 10 s timeout), wrong and damaged messages, broken scale readings, 49 days without a reset, `HOME` and `ERR:HOME`, zero tracking. The chute math with 4096, 4076 and 4075.77 half-steps per turn. Then thousands of random sensor changes and messages, checking after every step that the output still follows the protocol |
| [test/board_test.cpp](test/board_test.cpp) | The whole firmware (`smart_bin.ino` and all of `smart_bin/`) with the real AccelStepper library on a simulated board and bin: every move between the 4 bins, and each item must really fall into the right bin. Also calibration, metal, flat and jammed items, timeout, TARE, MOVE, the scale cable coming off, slow scale drift, 5 turns the same way, and resets: the app starting again, the servo resetting the ESP, a reset while the chute turns (`ERR:HOME`, then `HOME`). Needs the AccelStepper source: run `pio run` here once, or install it in the Arduino IDE |
| [test/host_sim.cpp](test/host_sim.cpp) + [../tests/test_firmware.py](../tests/test_firmware.py) | The controller connected to the laptop app's own code (EspBridge, Cycle), as over the USB cable |

These tests don't replace the bench test above: they can't know the real sensor polarity, the real angles of the bins, the motor's real steps per turn or whether it has enough torque.
