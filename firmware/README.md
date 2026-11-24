# Firmware (ESP32)

Owner: Praneeth Nishshanka

The ESP32 reads the sensors, drives the motors and talks to the laptop over USB serial. It does not decide anything: the laptop decides, the ESP does what it is told and reports what it sees.

Board: ESP32 dev board from the professor. Program it with the Arduino IDE (ESP32 board package) or PlatformIO.

## Hardware

| Part | Power | Connection |
|---|---|---|
| IR sensor | ESP 3.3 V | 1 digital pin |
| HX711 + 1 kg load cell | ESP 3.3 V | DT, SCK |
| SG90 servo (tips the chamber floor) | 5 V charger | 1 PWM pin |
| 28BYJ-48 stepper + ULN2003 (turns the chute) | 5 V charger | 4 pins |
| LJ12A3-4-Z/BX metal sensor | 9 V battery | through a PC817 optocoupler |

## Pin map

Fill this in when the wiring is decided.

| Function | GPIO |
|---|---|
| IR sensor | |
| HX711 DT | |
| HX711 SCK | |
| Servo | |
| Stepper IN1 to IN4 | |
| Metal sensor (via PC817) | |

## Rules

1. Never connect more than 3.3 V to an ESP32 pin. It is not 5 V tolerant.
2. Power the motors from the 5 V charger, not from the ESP. A moving servo can reset the ESP.
3. Connect the ESP GND and the charger GND together, otherwise the motors can't read the signals.
4. Use a pin with an internal pull-up for the metal sensor input. GPIO 34 to 39 have none.

## Libraries

- HX711 (Bogdan Necula)
- ESP32Servo (Kevin Harrington)
- AccelStepper (Mike McCauley)

## Before the parts arrive

The [Wokwi](https://wokwi.com) simulator has an ESP32, a servo, a stepper and an HX711. You can write and test the code there.

## Protocol

Messages to and from the laptop are in [../docs/protocol.md](../docs/protocol.md). Test them by hand with the Arduino IDE Serial Monitor at 115200 baud, line ending "Newline".
