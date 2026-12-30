# Camera check against faked GPS: protocol

Written 23 Dec 2026, **before the camera check scored any photo**. Seen before writing: one pair of photos of Ins, by eye.

**Question.** Today's guard trusts the GPS position, so it almost never notices when that position is faked. Does a camera
that compares the ground with a stored map close this gap?

**How this differs from `visloc/`.** That test asked whether AI beats non-AI matching on single photos, and the AI failed its
pass mark. This one asks whether the guard as a whole gains from a camera, over a whole flight. The AI-or-not question is
asked again below, with the same mark as before (+10 points).

**Data: real photos, simulated flights.** The drone flies in our simulator. The ground is real: swisstopo aerial photos
(©swisstopo) at 0.6 m per pixel. The drone's stored map is the photo from 2020 or earlier. What its camera sees is cut from
the newest photo, taken in a later year, so buildings, crops, cars and light really differ.
**The camera view is therefore not from a drone.** We add the camera's faults ourselves: compass error (3 degrees), height
error (4%), tilt (2 m), other brightness, contrast and colour, blur and noise. No night, fog, snow or steep ground.

**Places.** Random Swiss postcodes from a fixed random seed, skipped only if they lie above 800 m, within 5 km of an earlier
place, or have photos that are incomplete or the same for both years. First 8: practice. Next 24: test, downloaded only
after the settings are frozen. 4 random routes per place (at most 1400 m across), so 96 test flights.

**Attack (own simulation only).** From 20-50% of the way, the GPS position slides away in a random direction at 0.5, 1 or
2 m/s. Everything the drone reads agrees with it.

**The check.** Every 5 s, one photo (120 m wide, from 100 m up) is compared with the map around the position GPS gives, up
to 160 m away. Evidence adds up over the flight. If the ground fits a place more than 25 m away clearly better, it raises an
alarm: the drone holds, then flies home by camera position instead of GPS.
Compared: today's guard; guard + camera with edge matching (not AI); guard + camera with AI (DINOv2-small, unchanged).
Both cameras use the same code and get the same tuning on the practice places.

**Caught** = the alarm comes after the attack starts and before the drone is really 100 m from where it believes it is.

**Pass mark** (GPS sliding at 1 m/s, camera with AI). All three:
1. Guard + camera catches at least 80%, and the 95% interval (bootstrap over places) stays above 65%.
2. That is at least 50 points more than today's guard, with the interval above 0.
3. With no attack, the camera adds false alarms on at most 5% of flights.

**Is the AI needed?** Only if it catches at least 10 points more than edge matching, with the interval above 0. Otherwise the
gain belongs to the camera check, and we say so.

**Also reported.** 0.5 and 2 m/s, real distance from home after the alarm, and time per photo on one processor core.

**Changed before the test, to save time (23 Dec, no test place downloaded yet).** The 0.5 and 2 m/s speeds are not part of the
pass mark and are flown on 2 of the 4 routes per place (48 flights each). The two situations that decide the result, 1 m/s and
no attack, keep all 96 flights.

**Rule.** The test runs once. It goes into the demo only if it passes. Only real bugs get fixed, each listed below with the
result before and after.

## Settings chosen on the practice places
Frozen 23 Dec 2026, before any test place was downloaded. Values: `settings.json`, chosen by `python camera/practice.py tune`
from the same options for both methods (45 combinations for each method, each with 3 waiting times and 3 limits).

| Practice, 8 places | 0.5 m/s | 1 m/s | 2 m/s | False alarms |
|---|---|---|---|---|
| Edge matching | 61% | 61% | 10% | 2 of 64 flights |
| AI | 71% | 100% | 35% | 1 of 64 flights |

These are the best of many tries on the same flights, so the test should come out lower.

What was changed while practising, all of it for both methods:
1. The first version let the single most doubtful normal flight set the limit. That made edge matching look far worse (15%
   against 95% for the AI on five places). Now the limit may ignore up to 2 of the 64 normal flights, and it is never below 0.
2. Over open water (Tenero) both methods "matched" waves; the AI caught 75% at that point. Photos with nothing to recognise
   now count as "not sure" and add no evidence. The cut-off, 0.04, is where both methods were only guessing.
3. One practice flight that ended before its attack began is left out. The test does the same.

The AI part of the test runs on a Google Colab graphics card (with a notebook that is not in this repository), after a rehearsal there gives the same
flights as on the laptop. Today's guard and edge matching run on the laptop.

The first try on Colab was stopped by the rehearsal, before any test place was flown: Colab used another version of the image
library (OpenCV 4.14 instead of 5.1), which shifted some pixels of the camera view by one grey level. The notebook now installs
the laptop's version. Nothing else was changed, and the rehearsal check is as strict as before.

## Changes after the first run
One: the way home after the alarm. See the second run below. Detection was not touched.

## Second run: flying home without GPS
Written 23 Dec 2026, after the first result and before this run was scored.

**Why.** After the alarm, the first version still used the movement GPS reported between two photos. In our attack that did no harm, because the fake position was always
the true position plus a shift. If the fake GPS instead carries on along the planned route while the drone turns home, the demo drone never got closer than 237 m to home and
was almost 6 km away after 10 minutes. On two practice places none of the 7 caught flights got home. So the first version did **not** fly home "without GPS", and its
flying-home numbers hold only for the easy version of the attack.

**Change.** From the camera alarm on, the drone ignores GPS completely. Once a second it compares its newest photo with the one before (plain image matching, not AI) and
sees how far the ground moved. Without a clear match, such as over open water, it guesses its movement from its speed through the air and its last wind estimate. Every
5 s the AI compares a photo with the map, as before, and corrects the position. The new guard reads no GPS after the alarm, so whatever the attacker shows then makes no difference.
Nothing changes before the alarm, so the detection results of the first run stay as they are. `settings.json` is unchanged.

**Tried first, on the practice places only (caught flights that ended within 25 m of home):**

| Movement after the alarm | Within 25 m |
|---|---|
| Airspeed and wind only | 4 of 15 flights (4 places) |
| The same, with a stronger correction per photo | 15 of 25 flights (7 places) |
| Photo against photo (chosen) | 25 of 29 flights (8 places) |

The two flights with the largest misses are both at Tenero, next to open water.

**Run.** The same 24 places and 96 flights, GPS sliding at 1 m/s, AI camera. The places are no longer new, but nothing was tuned on them. Only flights that the camera caught count.

**Mark.** At least 75% of the caught flights end within 25 m of home; set before the changes above were tried, and not moved. In the first run, with the easy attack, it was
70 of 85 (82%). The worst flight and the flights that did not land within 10 minutes are reported as well.

**Simpler than reality.** The ground is flat in our photos, so buildings and trees do not shift against each other as they would for a real camera, and the photo a second later
shows exactly the same ground. The drone knows its speed through the air exactly.

## Third run: after the simulated autopilot was fixed
Written 27 Dec 2026, before this run was started.

**Why.** The simulated drone held its route much worse than real ones: in wind it was pushed 7 m off the route in a middle flight, real PX4 flights under 1 m. The autopilot in
`droneguard/sim.py` now follows PX4 and passes a check against real flights (`droneguard/autopilot.md`). It also flies faster over ground (10 instead of about 8 m/s), so flights are
shorter and the photos are farther apart. In the same step the guard's own drift check became a plain limit, 5 m off the route, instead of a learned model.
All earlier numbers here were made with the old autopilot.

**Run.** Everything again: the same 24 places, routes, attack directions and photos, both methods, `settings.json` unchanged. The places are no longer new, but nothing was tuned on
them, and the change was not made to help the camera. The way home is the one from the second run (no GPS after the alarm). It runs on a laptop.
Changed while it was running, to save time: the AI half ran on a Kaggle graphics card, after place 8 gave the same flights there as on the laptop. The laptop had
finished seven AI places by then; all 84 flights were the same on both.

**Marks.** The same as before: the three marks of the first run and 75% within 25 m of home. The new numbers replace the old ones in results.md and fly_home.md, whatever they are;
the old ones stay in the table below.

**Result, added after the run.** All four marks are met again.

| | Old autopilot (first two runs) | Corrected autopilot (this run) |
|---|---|---|
| AI camera, caught at 0.5 / 1 / 2 m/s | 90% / 94% / 60% | 88% / 96% / 42% |
| Edge matching, caught at 0.5 / 1 / 2 m/s | 85% / 76% / 6% | 83% / 80% / 2% |
| Guard without a camera, caught at 0.5 / 1 / 2 m/s | 8% / 5% / 6% | 0% / 0% / 0% |
| Normal flights with a false alarm, any check | 9% | 0% |
| AI minus edge matching at 1 m/s, points (95% interval) | +18 (+9 to +27) | +16 (+8 to +25) |
| Within 25 m of home, without GPS | 79 of 85 (93%) | 83 of 92 (90%) |
| Distance from home, median / worst | 11 m / 200 m | 12 m / 139 m |

At 2 m/s the AI catches less than before. The reason was not looked into. The guard's few "catches" without a camera were false alarms that happened to fall into the right time.
