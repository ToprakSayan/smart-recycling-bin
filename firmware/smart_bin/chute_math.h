// Where the chute stepper has to go to reach a bin. No hardware code, so it is tested on the
// computer (firmware/test/controller_test.cpp).

#pragma once

// current:    the stepper's position now, in steps (can be negative or more than one turn)
// binSteps:   the bin's position within one turn, 0 to stepsPerRev - 1
// Returns the absolute position to move to. With shortest = true the chute turns whichever way
// is shorter, at most half a turn; with false it goes to binSteps of the same turn.
inline long chuteTarget(long current, long binSteps, long stepsPerRev, bool shortest) {
  if (!shortest) return binSteps;
  long here = ((current % stepsPerRev) + stepsPerRev) % stepsPerRev;
  long delta = binSteps - here;
  if (delta > stepsPerRev / 2) delta -= stepsPerRev;
  if (delta < -stepsPerRev / 2) delta += stepsPerRev;
  return current + delta;
}
