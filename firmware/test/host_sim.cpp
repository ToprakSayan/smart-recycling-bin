// Runs the real controller (smart_bin/bin_controller.cpp) on a computer with simulated sensors.
//
// It reads protocol lines from stdin and writes the ESP's answers to stdout, exactly like
// the USB serial port. Lines starting with '#' control the simulated chamber:
//
//   #PUT <grams> <metal 0|1>   an item falls into the chamber
//   #PUTFLAT <grams>           same, but the IR sensor misses it (only the scale sees it)
//   #REMOVE                    the user takes the item out
//   #STUCK                     the next sort leaves the item in the chamber
//   #QUIT                      stop
//
// Options: --no-scale (HX711 missing), --item <grams> (an item is already in at power on),
//          --sort-ms <ms> (how long the mechanism takes, default 600),
//          --chute-lost (the ESP was reset while the chute was turning: HOME is needed).
//
// Build: g++ -std=c++17 -I ../smart_bin host_sim.cpp ../smart_bin/bin_controller.cpp -o host_sim
// tests/test_firmware.py builds it and drives it with the laptop's EspBridge and Cycle.

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <iostream>
#include <mutex>
#include <string>
#include <thread>

#include "bin_controller.h"

using Clock = std::chrono::steady_clock;

static const uint32_t SAMPLE_MS = 100;   // the HX711 gives 10 samples per second
static const uint32_t BOUNCE_MS = 200;   // the item bounces this long after landing

class SimHardware : public Hardware {
public:
  bool hasScale = true;
  bool itemIn = false;
  bool irBlind = false;
  bool itemMetal = false;
  float itemGrams = 0;
  uint32_t itemSince = 0;
  bool stuckNext = false;
  uint32_t sortMs = 600;
  bool chuteLost = false;

  uint32_t now() override {
    return (uint32_t)std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - start_).count();
  }
  bool itemSensed() override { return itemIn && !irBlind; }
  bool metalSensed() override { return itemIn && itemMetal; }

  bool scaleConnected() override { return hasScale; }
  bool scaleReady() override { return hasScale && now() >= nextSample_; }
  float readGrams() override {
    nextSample_ = now() + SAMPLE_MS;
    noise_ = -noise_;
    return load() - offset_;
  }
  void tareScale() override { offset_ = load(); }
  float calibrate(float knownGrams) override { return 420.0f * (load() - offset_) / knownGrams; }
  void zeroBy(float grams) override { offset_ += grams; }

  void startSort(int bin) override {
    sorting_ = true;
    sortEnd_ = now() + sortMs;
    stuck_ = stuckNext;
    stuckNext = false;
    std::fprintf(stderr, "sim: mechanism moving to bin %d\n", bin);
  }
  bool sortRunning() override { return sorting_; }
  bool chuteKnown() override { return !chuteLost; }
  void homeChute() override { chuteLost = false; }
  void update() override {
    if (sorting_ && now() >= sortEnd_) {
      sorting_ = false;
      if (!stuck_) itemIn = false;   // the item fell into the bin
    }
  }

  void sendLine(const char* line) override {
    std::fputs(line, stdout);
    std::fputc('\n', stdout);
    std::fflush(stdout);
  }

private:
  float load() {
    if (!itemIn) return 0.3f * noise_;
    uint32_t age = now() - itemSince;
    if (age < BOUNCE_MS) return itemGrams + 15.0f * noise_;   // still bouncing
    return itemGrams + 0.3f * noise_;                         // settled, small noise
  }

  Clock::time_point start_ = Clock::now();
  uint32_t nextSample_ = 0;
  float noise_ = 1.0f;
  float offset_ = 0;
  bool sorting_ = false;
  bool stuck_ = false;
  uint32_t sortEnd_ = 0;
};

static void simCommand(SimHardware& hw, const std::string& line) {
  char name[16] = {0};
  float grams = 0;
  int metal = 0;
  int n = std::sscanf(line.c_str(), "#%15s %f %d", name, &grams, &metal);
  if (n < 1) return;
  if (std::strcmp(name, "PUT") == 0 || std::strcmp(name, "PUTFLAT") == 0) {
    hw.itemIn = true;
    hw.irBlind = std::strcmp(name, "PUTFLAT") == 0;
    hw.itemGrams = grams;
    hw.itemMetal = metal != 0;
    hw.itemSince = hw.now();
  } else if (std::strcmp(name, "REMOVE") == 0) {
    hw.itemIn = false;
    hw.irBlind = false;
  } else if (std::strcmp(name, "STUCK") == 0) {
    hw.stuckNext = true;
  } else if (std::strcmp(name, "QUIT") == 0) {
    std::exit(0);
  }
}

int main(int argc, char** argv) {
  SimHardware hw;
  for (int i = 1; i < argc; i++) {
    if (std::strcmp(argv[i], "--no-scale") == 0) {
      hw.hasScale = false;
    } else if (std::strcmp(argv[i], "--item") == 0 && i + 1 < argc) {
      hw.itemIn = true;
      hw.itemGrams = (float)std::atof(argv[++i]);
    } else if (std::strcmp(argv[i], "--sort-ms") == 0 && i + 1 < argc) {
      hw.sortMs = (uint32_t)std::atoi(argv[++i]);
    } else if (std::strcmp(argv[i], "--chute-lost") == 0) {
      hw.chuteLost = true;
    }
  }

  std::mutex lock;
  std::deque<std::string> inbox;
  std::atomic<bool> inputClosed{false};
  std::thread reader([&] {
    std::string line;
    while (std::getline(std::cin, line)) {
      std::lock_guard<std::mutex> guard(lock);
      inbox.push_back(line);
    }
    inputClosed = true;
  });
  reader.detach();

  BinController controller(hw);
  controller.begin();
  for (;;) {
    std::deque<std::string> batch;
    {
      std::lock_guard<std::mutex> guard(lock);
      batch.swap(inbox);
    }
    for (const std::string& line : batch) {
      if (!line.empty() && line[0] == '#') {
        simCommand(hw, line);
      } else {
        for (char c : line) controller.feed(c);   // a "\r" from the laptop is passed on too
        controller.feed('\n');
      }
    }
    if (batch.empty() && inputClosed) return 0;
    controller.loop();
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
}
