// The bin's state machine: follows docs/protocol.md section 1.
//
//   STARTING --scale OK, chamber empty--> IDLE (sends READY)
//            (ERR:SCALE while the HX711 doesn't answer, ERR:HOME while the chute position is lost)
//   IDLE     --item seen-->               WEIGHING (sends ITEM)
//   WEIGHING --weight settled-->          WAITING (sends W:<g>,M:<0|1>)
//   WAITING  --SORT:<bin>-->              SORTING
//   WAITING  --HOLD, or 10 s timeout-->   HOLDING (timeout sends ERR:TIMEOUT)
//   HOLDING  --SORT:<bin>-->              SORTING (the user answered on the screen)
//   HOLDING  --item taken out-->          IDLE
//   SORTING  --mechanism finished-->      IDLE (sends DONE:<bin>), or HOLDING (ERR:STUCK)
//   IDLE     --MOVE:<bin> (by hand)-->    MOVING --finished--> IDLE (sends MOVED:<bin>)
//
// It only uses the Hardware interface, so it runs the same on the ESP32 and in the
// computer simulation (firmware/test).

#pragma once

#include <stdint.h>

#include "config.h"
#include "hardware.h"

class BinController {
public:
  enum State { STARTING, IDLE, WEIGHING, WAITING, SORTING, HOLDING, MOVING };

  explicit BinController(Hardware& hw);

  void begin();                       // after the hardware is set up
  void loop();                        // call as often as possible
  void feed(char c);                  // one character received from the laptop
  void handleLine(const char* line);  // one full line, without the newline

  State state() const { return state_; }
  static const char* stateName(State s);

private:
  void setState(State s);
  void updateItemSensor();
  void readScale();
  void trackZero(float g);
  void clearWeight();
  void startWeighing();
  void finishWeighing();
  void finishSort();
  void rearm();
  bool rearming(uint32_t t);
  float sampleSpread() const;
  static int parseBin(const char* arg);

  Hardware& hw_;
  State state_ = STARTING;
  uint32_t stateSince_ = 0;

  // IR sensor, debounced
  bool itemPresent_ = false;
  bool lastRaw_ = false;
  uint32_t rawSince_ = 0;

  // scale
  float samples_[SETTLE_SAMPLES] = {0};
  int sampleCount_ = 0;
  int sampleNext_ = 0;
  float lastGrams_ = 0;
  bool weightPresent_ = false;
  int heavyInRow_ = 0;
  int lightInRow_ = 0;
  int zeroCount_ = 0;                 // zero tracking window
  float zeroMin_ = 0, zeroMax_ = 0, zeroSum_ = 0;

  // metal sensor, sampled while weighing
  uint32_t lastMetalSample_ = 0;
  int metalCount_ = 0;

  uint32_t nextStartTry_ = 0;
  bool reportedNotEmpty_ = false;
  bool rearming_ = false;            // ignoring the sensors for a moment after DONE
  uint32_t rearmedAt_ = 0;
  int bin_ = 0;
  bool mechanismDone_ = false;
  uint32_t mechanismDoneAt_ = 0;

  char line_[40];
  int lineLen_ = 0;
  bool lineTooLong_ = false;
};
