// Everything the controller needs from the board.
//
// esp32_hardware.cpp implements it with the real sensors and motors.
// firmware/test/host_sim.cpp implements it with simulated ones, so the controller
// (bin_controller.cpp) can be tested on a computer without any parts.

#pragma once

#include <stdint.h>

class Hardware {
public:
  virtual ~Hardware() {}

  virtual uint32_t now() = 0;               // milliseconds since start

  // Raw sensor readings, right now (the controller does the debouncing).
  virtual bool itemSensed() = 0;            // IR sensor sees something
  virtual bool metalSensed() = 0;           // metal sensor is active

  // Scale
  virtual bool scaleConnected() = 0;        // the HX711 answers at all
  virtual bool scaleReady() = 0;            // a new sample can be read without waiting
  virtual float readGrams() = 0;            // one sample in grams, after tare
  virtual void tareScale() = 0;             // zero the scale (blocks about one second)
  virtual float calibrate(float knownGrams) = 0;  // known weight on the scale -> new factor, 0 if it failed
  virtual void zeroBy(float grams) = 0;     // move the zero by this much, without blocking (zero tracking)

  // Mechanism
  virtual void startSort(int bin) = 0;      // start moving the item to bin 1 to 4
  virtual bool sortRunning() = 0;           // true until the mechanism has finished
  virtual void update() = 0;                // called on every loop, lets the motors move
  virtual bool chuteKnown() = 0;            // false if the ESP was reset while the chute was turning
  virtual void homeChute() = 0;             // the chute points at bin 1 now (turned there by hand)

  virtual void sendLine(const char* line) = 0;  // one message to the laptop, without "\n"
};
