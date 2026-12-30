# Camera check: notes after the test

**Looked at after the result, so none of this changes the PASS in results.md.** Numbers: `python camera/recheck.py`.

## 1. How much of the gain is due to the AI?
Both methods got their alarm limit on the practice places. On the test flights neither camera raised a false alarm, so both limits were stricter than needed, and edge matching's most of all.
Below is the best limit for each, found afterwards on the test flights themselves.

**On the real drone footage the AI is clearly better, whatever the limit** (12 flights, 576 attacks at each speed, no false alarms):

| Limit | Edges: caught at 1 / 2 m/s | AI: caught at 1 / 2 m/s |
|---|---|---|
| As set before the test | 355 / 30 | 576 / 437 |
| Best one, found afterwards | 411 / 47 | 576 / 574 |

**In the simulator the AI's lead is not solid:**

| Normal flights with a false camera alarm | Edges: % caught at 0.5 / 1 / 2 m/s | AI: % caught at 0.5 / 1 / 2 m/s | AI minus edges at 1 m/s, points (95% interval) | at 2 m/s |
|---|---|---|---|---|
| 0% | 96 / 96 / 62 | 100 / 99 / 79 | +3 (-2 to +11) | +17 (-2 to +33) |
| up to 2% | 96 / 95 / 79 | 100 / 100 / 92 | +5 (0 to +12) | +12 (-4 to +29) |
| up to 5% | 98 / 97 / 90 | 100 / 99 / 100 | +2 (0 to +5) | +10 (+2 to +21) |
| up to 10% | 96 / 95 / 94 | 94 / 93 / 94 | -2 (-8 to +3) | 0 (-6 to +6) |

So the 16-point lead at 1 m/s in results.md comes mostly from where the limits were set. With the old autopilot the lead at 2 m/s looked solid (+50 points with no false alarms); with the corrected one it does not.
A likely reason why the simulator is easier for edge matching: its camera view is cut from an aerial photo, so it looks more like the map than real drone footage does. This was not tested.

## 2. What it did not catch (AI, 1 m/s, 4 of 96)
Two flights without an alarm (Derendingen, Middes) and two with an alarm that came too late (Guntmadingen, Mies).

## 3. Flying home by camera
See [fly_home.md](fly_home.md). One flight ended more than 100 m from home (Mies, 139 m); it is next to open water, where the camera can lose its place.

## 4. What was not tested
A real drone camera (tested later on 12 recorded flights: [results_real_flight.md](results_real_flight.md)), other heights, night, fog, snow, shadows of another season, hills, and an attacker who knows about the check.
GPS that is off by less than 25 m is not noticed by design.
Also not tested: whether comparing each photo with the one before, without a map or AI, would notice the faked GPS by itself.

## 5. Time per photo
Measured on one core of a laptop (Intel Core i5-1334U): 0.57 s to compare a photo with the map (AI), about 1 ms to compare two photos.
Not measured on a drone's computer.
