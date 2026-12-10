// Stand-in for the bogde/HX711 library. The math on top of read() is copied from the real
// library (get_value = average - offset, get_units = get_value / scale, tare = set offset), so
// the firmware's tare and calibration are tested as they will run. read() itself comes from the
// simulated load cell in board_test.cpp. Like the real library on the ESP32, begin() sets DT as a
// plain INPUT (no pull-up).

#pragma once

#include <Arduino.h>

bool hx711Ready();          // a new sample is waiting (DOUT low)
long hx711Read();           // waits for the next sample like the real read(), returns raw counts

class HX711 {
public:
  void begin(byte dout, byte sck, byte gain = 128) {
    (void)gain;
    pinMode(sck, OUTPUT);
    pinMode(dout, INPUT);
    begun_ = true;
  }
  bool is_ready() { return begun_ && hx711Ready(); }
  bool wait_ready_timeout(unsigned long timeout = 1000, unsigned long delay_ms = 0) {
    unsigned long started = millis();
    while (millis() - started < timeout) {
      if (is_ready()) return true;
      delay(delay_ms);
    }
    return false;
  }
  long read() { return hx711Read(); }
  long read_average(byte times = 10) {
    long sum = 0;
    for (byte i = 0; i < times; i++) sum += read();
    return sum / times;
  }
  double get_value(byte times = 1) { return read_average(times) - offset_; }
  float get_units(byte times = 1) { return (float)(get_value(times) / (double)scale_); }
  void tare(byte times = 10) { offset_ = read_average(times); }
  void set_scale(float scale = 1.f) { scale_ = scale; }
  float get_scale() { return scale_; }
  void set_offset(long offset = 0) { offset_ = offset; }
  long get_offset() { return offset_; }

private:
  bool begun_ = false;
  float scale_ = 1;
  long offset_ = 0;
};
