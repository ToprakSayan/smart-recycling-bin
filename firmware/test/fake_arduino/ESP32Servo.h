// Stand-in for the ESP32Servo library: board_test.cpp records every angle written.

#pragma once

#include <Arduino.h>

void servoWrite(int pin, int angle);

class Servo {
public:
  void setPeriodHertz(int hz) { (void)hz; }
  int attach(int pin, int minUs = 500, int maxUs = 2500) {
    (void)minUs;
    (void)maxUs;
    pin_ = pin;
    return 0;
  }
  void write(int angle) {
    if (pin_ >= 0) servoWrite(pin_, angle);
  }

private:
  int pin_ = -1;
};
