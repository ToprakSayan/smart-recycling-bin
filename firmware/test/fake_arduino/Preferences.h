// Stand-in for the ESP32 Preferences library (flash memory that survives resets): board_test.cpp
// keeps the values in memory for the whole run, so a simulated reset still finds them.

#pragma once

#include <Arduino.h>
#include <stddef.h>

double flashGet(const char* key, double missing);
void flashPut(const char* key, double value);

class Preferences {
public:
  bool begin(const char* name, bool readOnly = false) {
    (void)name;
    (void)readOnly;
    return true;
  }
  int32_t getLong(const char* key, int32_t missing = 0) { return (int32_t)flashGet(key, missing); }
  float getFloat(const char* key, float missing = 0) { return (float)flashGet(key, (double)missing); }
  size_t putFloat(const char* key, float value) {
    flashPut(key, (double)value);
    return 4;
  }
  size_t putLong(const char* key, int32_t value) {
    flashPut(key, value);
    return 4;
  }
  bool getBool(const char* key, bool missing = false) { return flashGet(key, missing ? 1 : 0) != 0.0; }
  size_t putBool(const char* key, bool value) {
    flashPut(key, value ? 1 : 0);
    return 1;
  }
};
