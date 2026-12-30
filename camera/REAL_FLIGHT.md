# Camera check on a real flight: rules

Written 27 Dec 2026, **before any photo after second 100 was scored**.

**Question.** The camera check passed its test on simulated flights with a camera view cut from aerial photos. Does it also work with the camera of a real drone?

**Footage: real.** Flight HKairport03 of the [MARS-LVIG dataset](https://mars.hku.hk/dataset.html) (University of Hong Kong, CC BY-NC-SA 4.0, academic use only).
A DJI M300 flew over a model airfield in Hong Kong on 21 Dec 2022, 80 m high at 9 m/s, for about 4 minutes, with a camera pointing down.
**Map: real.** Aerial photo from the Hong Kong Lands Department, 0.6 m per pixel. Its year is not stated, so it may be newer than the flight.
**Attack: added by us.** We shift the recorded GPS position. The drone was not attacked, and the recording cannot react.

**Seen before writing these rules:** the map, the path and tilt of the whole flight, and the photos and scores of the first 100 seconds (practice). In practice we found how the
camera is mounted and centred the view on the ground the camera really sees, because the drone leans in the wind. We also chose to fill the
unseen corner with mirrored ground instead of smeared pixels (slightly better for both methods). In practice both methods lost the right place at seconds 98 to 100, when the drone
turned over the forest; we left that as it is. About 20 later photos were downloaded together with the path, but not
looked at or scored. **The settings of the check are the frozen ones** (`settings.json`).

**Test.** Seconds 100 to 300, one photo every 5 s.
- Honest GPS: the recorded GPS position, once.
- Faked GPS: it slides away at 1 or 2 m/s, from 6 start times (120 to 180 s) in 8 directions: 48 attacks for each speed.
- **Caught** = the alarm comes after the attack starts and before the drone is really 100 m from where it believes it is. The exact position (a few cm) comes from the recording.
- The same for edge matching (not AI) and AI (DINOv2-small, unchanged).

**Pass, for the AI:** no alarm with honest GPS, and at least 75% of the attacks at 1 m/s caught.

**What this cannot show, whatever the result**
- A catch rate for other flights: all 96 attacks use the same flight over the same place, so they are not independent.
- That AI is better than edge matching. One flight is too little for that.
- Flying home without GPS, or the other checks of the guard.

**Expected difficulty.** Around the airfield is forest on hills. We assume flat ground, so the scale is wrong over the slopes. The camera also sees slightly less than the check
compares; the rest is filled with mirrored ground.

## After the test

Run once on 27 Dec 2026, on a rented graphics card (Kaggle). The rules above were not changed. Result: [results_real_flight.md](results_real_flight.md).
For each method, three of its 97 runs were then repeated on a laptop and gave the same numbers. Three of the 31 catches at 2 m/s were close calls, 95 to 99 m off.

# Eleven more flights: rules

Written 27 Dec 2026, after the first flight passed and **before any photo from their test parts was looked at or scored**.

**Question.** Was the first flight luck, and does the check also work at a place it has never seen?

**Flights.** All eleven other Hong Kong flights in the dataset's download folder:
- **Airfield, 5 flights:** the same route as the first flight, at 3, 6 and 9 m/s, on the same day and in Oct 2023.
- **Island, 6 flights:** Cape D'Aguilar, 90 m high, at 3, 6 and 9 m/s, in Nov 2022 and Oct 2023. Coast, rocks, a few buildings and much open sea. **A new place.**

Left out: the six flights in Armenia, because we have no suitable free map, and three flights called "Featureless". Those are not in that folder, and part of them was flown only 20 m high,
too low for the 120 m view.

**Test.** The same as for the first flight: the same frozen settings, view, attacks (48 at 1 m/s and 48 at 2 m/s for each flight) and meaning of "caught".
The test part of a flight starts at least 5 s after the drone leaves the take-off point and ends at least 5 s before it comes down. The attacks start at six evenly spaced times,
from 20 s after the start to 120 s before the end. The times were set from the recorded positions and heights alone. The lens numbers for each group of flights come from the dataset.

**Practice.** Only the start of one island flight, HKisland03 up to second 120, to see that the view lands on the new map. It does. We first planned to stop at second 95. A fault in our
file reader then scored second 114 by mistake, so we moved the end of practice to 120 and the start of this flight's test to 125. The fault (photo and position are saved apart in some files)
is corrected. In practice, edge matching was misled by waves; we changed nothing because of it. The AI had not been run on the island when these rules were written.

**Pass, for the AI, each place on its own:** no alarm with honest GPS on any flight, and at least 75% of all attacks at 1 m/s caught.

**One change to edge matching:** the outlines of the map are drawn once instead of again for every photo. This is 10 times faster; all 97 runs of the first flight give the same alarms.

**What this cannot show:** still only two places, in daylight and good weather, with the same drone and camera. Flights over the same place are not independent, so we give counts for each flight
and no error margins.

**Expected difficulty.** Over open sea there is little to compare and waves can mislead, so an attack there may be noticed too late. The sea lies lower than the take-off point,
so the scale is slightly wrong over it.

## After the test

Run once on 27 Dec 2026 on Kaggle. The rules above were not changed. **Both places passed.** Result: [results_real_flight.md](results_real_flight.md).
- The AI gave no false alarm in about 70 minutes of flight, and at 1 m/s every alarm came before the drone was 90 m off (middle: about 46 m).
- At 2 m/s the AI missed 94 of 240 attacks over the airfield and 28 of 288 at the island. 21 of the 406 catches came with less than about 10 m to spare.
- One island flight was repeated on a laptop, all 97 runs for edge matching and four for the AI. The numbers were the same.
