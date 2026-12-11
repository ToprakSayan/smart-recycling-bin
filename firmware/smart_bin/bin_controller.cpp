#include "bin_controller.h"

#include <ctype.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

// true when time t has reached the deadline (works across the 49 day millis() wrap)
static bool reached(uint32_t t, uint32_t deadline) {
  return (int32_t)(t - deadline) >= 0;
}

// grams as a whole number for W: never negative, never too big for an int
static int toGrams(float g) {
  if (!(g > 0)) return 0;          // also catches NaN
  if (g > 99999) return 99999;
  return (int)(g + 0.5f);
}

// grams for STATUS: keeps the sign, so swapped load cell wires show up as a negative weight
static int signedGrams(float g) {
  if (!(g == g)) return 0;         // NaN
  if (g > 99999) return 99999;
  if (g < -99999) return -99999;
  return (int)lroundf(g);
}

BinController::BinController(Hardware& hw) : hw_(hw) {}

const char* BinController::stateName(State s) {
  switch (s) {
    case STARTING: return "STARTING";
    case IDLE: return "IDLE";
    case WEIGHING: return "WEIGHING";
    case WAITING: return "WAITING";
    case SORTING: return "SORTING";
    case HOLDING: return "HOLDING";
    case MOVING: return "MOVING";
  }
  return "?";
}

void BinController::begin() {
  uint32_t t = hw_.now();
  lastRaw_ = hw_.itemSensed();     // debounced like always: a flicker at power on is not an item
  itemPresent_ = false;
  rawSince_ = t;
  nextStartTry_ = t + IR_PRESENT_MS;
  setState(STARTING);
}

void BinController::setState(State s) {
  state_ = s;
  stateSince_ = hw_.now();
}

// ---------- every loop ----------

void BinController::loop() {
  hw_.update();
  updateItemSensor();
  if (state_ != STARTING) readScale();

  uint32_t t = hw_.now();
  uint32_t elapsed = t - stateSince_;

  switch (state_) {
    case STARTING:
      if (!reached(t, nextStartTry_)) break;
      if (!hw_.scaleConnected()) {
        hw_.sendLine("ERR:SCALE");
        nextStartTry_ = t + SCALE_RETRY_MS;
      } else if (!hw_.chuteKnown()) {
        hw_.sendLine("ERR:HOME");        // reset during a move: turn the chute to bin 1, send HOME
        nextStartTry_ = t + SCALE_RETRY_MS;
      } else if (itemPresent_) {
        if (!reportedNotEmpty_) hw_.sendLine("ERR:NOT_EMPTY");  // can't zero the scale with an item on it
        reportedNotEmpty_ = true;
        nextStartTry_ = t + 200;
      } else {
        hw_.tareScale();
        clearWeight();
        setState(IDLE);
        hw_.sendLine("READY");
      }
      break;

    case IDLE:
      if (rearming(t)) break;
      if (itemPresent_ || weightPresent_) startWeighing();
      break;

    case WEIGHING: {
      if (t - lastMetalSample_ >= METAL_SAMPLE_MS) {
        lastMetalSample_ = t;
        if (hw_.metalSensed()) metalCount_++;
      }
      bool settled = sampleCount_ >= SETTLE_SAMPLES && sampleSpread() <= SETTLE_TOLERANCE_G;
      if ((settled && elapsed >= WEIGH_MIN_MS) || elapsed >= WEIGH_MAX_MS) finishWeighing();
      break;
    }

    case WAITING:
      if (elapsed >= DECISION_TIMEOUT_MS) {
        hw_.sendLine("ERR:TIMEOUT");
        setState(HOLDING);
      }
      break;

    case HOLDING:
      if (!itemPresent_ && !weightPresent_) setState(IDLE);  // the user took the item out
      break;

    case SORTING: {
      if (hw_.sortRunning()) break;
      // The mechanism has finished. The chamber should be empty now.
      if (!mechanismDone_) {
        mechanismDone_ = true;
        mechanismDoneAt_ = t;
      }
      // how long the IR has seen something without a break since the mechanism finished
      uint32_t seenSince = (int32_t)(rawSince_ - mechanismDoneAt_) > 0 ? rawSince_ : mechanismDoneAt_;
      if (!CHECK_EMPTY_AFTER_SORT || !lastRaw_) {
        finishSort();
      } else if (t - seenSince >= IR_PRESENT_MS) {
        hw_.sendLine("ERR:STUCK");   // still there: the laptop shows an error and the item stays
        setState(HOLDING);
      }
      // otherwise wait: it may be the floor closing or the item still falling
      break;
    }

    case MOVING:
      if (!hw_.sortRunning()) {
        char msg[16];
        snprintf(msg, sizeof msg, "MOVED:%d", bin_);
        setState(IDLE);
        rearm();
        hw_.sendLine(msg);
      }
      break;
  }
}

void BinController::updateItemSensor() {
  bool raw = hw_.itemSensed();
  uint32_t t = hw_.now();
  if (raw != lastRaw_) {
    lastRaw_ = raw;
    rawSince_ = t;
  }
  uint32_t held = t - rawSince_;
  if (raw && !itemPresent_ && held >= IR_PRESENT_MS) itemPresent_ = true;
  if (!raw && itemPresent_ && held >= IR_CLEAR_MS) itemPresent_ = false;
}

void BinController::readScale() {
  if (!hw_.scaleReady()) return;
  float g = hw_.readGrams();
  lastGrams_ = g;

  heavyInRow_ = g >= WEIGHT_TRIGGER_G ? heavyInRow_ + 1 : 0;
  lightInRow_ = g < EMPTY_MAX_G ? lightInRow_ + 1 : 0;
  if (rearming(hw_.now())) heavyInRow_ = 0;  // floor still shaking after DONE: don't count
  if (heavyInRow_ >= WEIGHT_TRIGGER_SAMPLES) weightPresent_ = true;
  if (lightInRow_ >= WEIGHT_TRIGGER_SAMPLES) weightPresent_ = false;

  trackZero(g);

  if (state_ == WEIGHING) {
    samples_[sampleNext_] = g;
    sampleNext_ = (sampleNext_ + 1) % SETTLE_SAMPLES;
    if (sampleCount_ < SETTLE_SAMPLES) sampleCount_++;
  }
}

// Zero tracking (config.h): with an empty chamber, a small steady reading is drift, not an item.
void BinController::trackZero(float g) {
  bool empty = state_ == IDLE && !rearming(hw_.now()) && !lastRaw_ && !itemPresent_;
  if (!empty || !(fabsf(g) < ZERO_TRACK_MAX_G)) {
    zeroCount_ = 0;
    return;
  }
  if (zeroCount_ == 0 || g < zeroMin_) zeroMin_ = g;
  if (zeroCount_ == 0 || g > zeroMax_) zeroMax_ = g;
  zeroSum_ = zeroCount_ == 0 ? g : zeroSum_ + g;
  zeroCount_++;
  if (zeroMax_ - zeroMin_ > ZERO_TRACK_SPREAD_G) {   // still moving: start again from this sample
    zeroMin_ = zeroMax_ = zeroSum_ = g;
    zeroCount_ = 1;
  } else if (zeroCount_ >= ZERO_TRACK_SAMPLES) {
    float drift = zeroSum_ / (float)zeroCount_;
    if (fabsf(drift) >= 0.1f) hw_.zeroBy(drift);
    zeroCount_ = 0;
  }
}

void BinController::clearWeight() {
  sampleCount_ = 0;
  sampleNext_ = 0;
  weightPresent_ = false;
  heavyInRow_ = 0;
  lightInRow_ = 0;
}

float BinController::sampleSpread() const {
  float lo = samples_[0], hi = samples_[0];
  for (int i = 1; i < sampleCount_; i++) {
    if (samples_[i] < lo) lo = samples_[i];
    if (samples_[i] > hi) hi = samples_[i];
  }
  return hi - lo;
}

// ---------- one item ----------

void BinController::startWeighing() {
  sampleCount_ = 0;
  sampleNext_ = 0;
  metalCount_ = 0;
  lastMetalSample_ = hw_.now() - METAL_SAMPLE_MS;  // take the first metal reading right away
  setState(WEIGHING);
  hw_.sendLine("ITEM");
}

void BinController::finishWeighing() {
  if (sampleCount_ == 0) {          // the HX711 sent nothing for the whole window
    hw_.sendLine("ERR:SCALE");
    setState(HOLDING);
    return;
  }
  float sum = 0;
  for (int i = 0; i < sampleCount_; i++) sum += samples_[i];
  float avg = sum / (float)sampleCount_;
  if (!(fabsf(avg) < 100000)) {     // NaN, infinite or absurd: the scale is broken or not calibrated
    hw_.sendLine("ERR:SCALE");
    setState(HOLDING);
    return;
  }
  int grams = toGrams(avg);
  int metal = metalCount_ >= METAL_MIN_SAMPLES ? 1 : 0;

  char msg[24];
  snprintf(msg, sizeof msg, "W:%d,M:%d", grams, metal);
  setState(WAITING);
  hw_.sendLine(msg);
}

void BinController::finishSort() {
  char msg[16];
  snprintf(msg, sizeof msg, "DONE:%d", bin_);
  setState(IDLE);
  rearm();
  hw_.sendLine(msg);
}

// The item is gone: forget the old sensor readings and give the floor time to stop shaking,
// so the same item is not reported twice.
void BinController::rearm() {
  uint32_t t = hw_.now();
  lastRaw_ = hw_.itemSensed();
  itemPresent_ = false;
  rawSince_ = t;
  clearWeight();
  rearming_ = true;
  rearmedAt_ = t;
}

// true for REARM_MS after rearm(). A flag and a start time, not a deadline: a deadline compared
// with millis() goes wrong when the bin has been on for more than 24.8 days.
bool BinController::rearming(uint32_t t) {
  if (rearming_ && t - rearmedAt_ >= REARM_MS) rearming_ = false;
  return rearming_;
}

// ---------- messages from the laptop ----------

void BinController::feed(char c) {
  if (c == '\n') {
    if (lineTooLong_) {
      hw_.sendLine("ERR:UNKNOWN");
    } else {
      line_[lineLen_] = '\0';
      handleLine(line_);
    }
    lineLen_ = 0;
    lineTooLong_ = false;
  } else if (c == '\r') {
    // Windows line endings: ignore
  } else if (lineLen_ < (int)sizeof(line_) - 1) {
    line_[lineLen_++] = c;
  } else {
    lineTooLong_ = true;
  }
}

int BinController::parseBin(const char* arg) {
  if (arg[0] >= '1' && arg[0] <= '4' && arg[1] == '\0') return arg[0] - '0';
  return 0;
}

void BinController::handleLine(const char* line) {
  // copy without surrounding spaces, in upper case
  char buf[40];
  while (*line == ' ' || *line == '\t') line++;
  int n = 0;
  for (; line[n] && n < (int)sizeof(buf) - 1; n++) buf[n] = (char)toupper((unsigned char)line[n]);
  while (n > 0 && (buf[n - 1] == ' ' || buf[n - 1] == '\t')) n--;
  buf[n] = '\0';
  if (n == 0) return;

  const char* cmd = buf;
  const char* arg = "";
  char* colon = strchr(buf, ':');
  if (colon) {
    *colon = '\0';
    arg = colon + 1;
  }

  if (strcmp(cmd, "PING") == 0) {
    hw_.sendLine("PONG");

  } else if (strcmp(cmd, "SORT") == 0) {
    int bin = parseBin(arg);
    if (bin == 0) {
      hw_.sendLine("ERR:BIN");
    } else if (state_ == WAITING || state_ == HOLDING) {
      bin_ = bin;
      mechanismDone_ = false;
      setState(SORTING);
      hw_.startSort(bin);
    } else if (state_ == IDLE || state_ == STARTING) {
      hw_.sendLine("ERR:NO_ITEM");
    } else {
      hw_.sendLine("ERR:BUSY");      // already sorting, or still weighing
    }

  } else if (strcmp(cmd, "HOLD") == 0) {
    if (state_ == WAITING) setState(HOLDING);
    // in any other state there is nothing to hold, or it is already held

  } else if (strcmp(cmd, "TARE") == 0) {
    if (state_ == IDLE) {
      hw_.tareScale();
      clearWeight();
    } else if (state_ == STARTING || state_ == SORTING || state_ == MOVING) {
      hw_.sendLine("ERR:BUSY");
    } else {
      hw_.sendLine("ERR:NOT_EMPTY");
    }

  // ----- extra commands for testing by hand with the Serial Monitor (not used by the app) -----

  } else if (strcmp(cmd, "STATUS") == 0) {
    char msg[64];
    snprintf(msg, sizeof msg, "STATUS:%s,G:%d,M:%d,IR:%d", stateName(state_), signedGrams(lastGrams_),
             hw_.metalSensed() ? 1 : 0, hw_.itemSensed() ? 1 : 0);
    hw_.sendLine(msg);

  } else if (strcmp(cmd, "CAL") == 0) {
    float known = (float)atof(arg);
    if (known <= 0) {
      hw_.sendLine("ERR:CAL");
    } else if (state_ == STARTING || state_ == WEIGHING || state_ == SORTING || state_ == MOVING) {
      // WEIGHING too: calibrating blocks about 1 s, so W: would come later than the protocol allows
      hw_.sendLine("ERR:BUSY");
    } else {
      float factor = hw_.calibrate(known);
      if (factor == 0) {
        hw_.sendLine("ERR:CAL");     // nothing on the scale: the old factor is kept
      } else {
        char msg[32];
        snprintf(msg, sizeof msg, "CAL:%.1f", (double)factor);
        hw_.sendLine(msg);
      }
    }

  } else if (strcmp(cmd, "HOME") == 0) {
    // the chute was turned to bin 1 by hand
    if (state_ == SORTING || state_ == MOVING) {
      hw_.sendLine("ERR:BUSY");
    } else {
      hw_.homeChute();
      hw_.sendLine("HOMED");
      if (state_ == STARTING) nextStartTry_ = hw_.now();   // carry on starting right away
    }

  } else if (strcmp(cmd, "MOVE") == 0) {
    int bin = parseBin(arg);
    if (bin == 0) {
      hw_.sendLine("ERR:BIN");
    } else if (state_ == IDLE) {    // only with an empty chamber, it would drop a held item
      bin_ = bin;
      setState(MOVING);
      hw_.startSort(bin);
    } else {
      hw_.sendLine("ERR:BUSY");
    }

  } else {
    hw_.sendLine("ERR:UNKNOWN");
  }
}
