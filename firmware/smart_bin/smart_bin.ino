// Smart Recycling Bin, ESP32 firmware (Team 31, P02).
//
// The ESP32 reads the sensors, moves the mechanism and talks to the laptop over USB serial.
// It decides nothing: the laptop decides, the ESP does what it is told.
// Messages: docs/protocol.md. Pins and timings: config.h. How it works: ../README.md.

#include "bin_controller.h"
#include "config.h"
#include "esp32_hardware.h"

Esp32Hardware hardware;
BinController controller(hardware);

void setup() {
  Serial.begin(SERIAL_BAUD);
  pinMode(PIN_STATUS_LED, OUTPUT);
  hardware.begin();
  controller.begin();
}

void loop() {
  while (Serial.available() > 0) controller.feed((char)Serial.read());
  controller.loop();
  digitalWrite(PIN_STATUS_LED, controller.state() == BinController::IDLE ? LOW : HIGH);
}
