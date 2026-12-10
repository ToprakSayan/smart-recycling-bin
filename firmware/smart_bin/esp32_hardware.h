// The real board: IR sensor, HX711 scale, metal sensor, chute stepper and floor servo.

#pragma once

#include "hardware.h"

class Esp32Hardware : public Hardware {
public:
  void begin();   // call once in setup(), before BinController::begin()

  uint32_t now() override;
  bool itemSensed() override;
  bool metalSensed() override;

  bool scaleConnected() override;
  bool scaleReady() override;
  float readGrams() override;
  void tareScale() override;
  float calibrate(float knownGrams) override;

  void zeroBy(float grams) override;

  void startSort(int bin) override;
  bool sortRunning() override;
  void update() override;
  bool chuteKnown() override;
  void homeChute() override;

  void sendLine(const char* line) override;

private:
  enum Phase { READY_PHASE, TURNING, SETTLING, DROPPING, CLOSING };
  Phase phase_ = READY_PHASE;
  uint32_t phaseSince_ = 0;
  float factor_ = 0;
  bool chuteKnown_ = true;
};
