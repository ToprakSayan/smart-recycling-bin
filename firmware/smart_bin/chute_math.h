// Where the chute stepper has to go to reach a bin. No hardware code, so it is tested on the
// computer (firmware/test/controller_test.cpp).

#pragma once

#include <math.h>

// current:     the stepper's position now, in half-steps from bin 1 (any number of turns, + or -)
// binDeg:      the bin's angle from bin 1, 0 to 360
// stepsPerRev: half-steps in one turn; need not be a whole number (4075.77 for a 63.68:1 gearbox)
// shortest:    true = turn whichever way is shorter (at most half a turn), false = never pass 0
//
// Returns the position to move to. The turn count is worked out from the absolute position
// every time, so rounding to whole steps never adds up: the chute stays within half a step of
// the bin however many turns it has made.
inline long chuteTarget(long current, double binDeg, double stepsPerRev, bool shortest) {
  double bin = binDeg / 360.0 * stepsPerRev;                       // the bin in the first turn
  double turns = shortest ? floor(((double)current - bin) / stepsPerRev + 0.5) : 0.0;
  return lround(bin + turns * stepsPerRev);                        // the nearest copy of the bin
}
