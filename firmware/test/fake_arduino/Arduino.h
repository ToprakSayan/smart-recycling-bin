// Just enough of Arduino.h to build the firmware and AccelStepper on a computer.
// The functions are defined in board_test.cpp, which simulates the board and the bin around it.

#pragma once

#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define HIGH 1
#define LOW 0
#define INPUT 0x01
#define OUTPUT 0x03
#define INPUT_PULLUP 0x05

typedef bool boolean;
typedef uint8_t byte;

unsigned long millis();
unsigned long micros();
void delay(unsigned long ms);
void delayMicroseconds(unsigned int us);
void yield();
void pinMode(uint8_t pin, uint8_t mode);
void digitalWrite(uint8_t pin, uint8_t level);
int digitalRead(uint8_t pin);

// return by value (auto), not decltype(a > b ? a : b): that would be a reference to a parameter
template <class A, class B>
auto max(A a, B b) { return a > b ? a : b; }
template <class A, class B>
auto min(A a, B b) { return a < b ? a : b; }
#define constrain(amt, low, high) ((amt) < (low) ? (low) : ((amt) > (high) ? (high) : (amt)))

class FakeSerial {
public:
  void begin(unsigned long baud);
  int available();
  int read();
  void print(const char* s);
  void print(char c);
};
extern FakeSerial Serial;
