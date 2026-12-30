# Camera check against faked GPS: results

24 places, 96 flights with an attack at 1 m/s. Third run, with the corrected autopilot. **Real aerial photos (©swisstopo), simulated flights, camera view not from a drone.** See PROTOCOL.md.

**PASS.** GPS sliding at 1 m/s: guard + AI camera catches 96% (95% interval 92% to 99%), today's guard 0%.
The three marks: met, met, met.

**Is the AI needed? Yes, by the rule set before the test.** AI minus edge matching: +16 points (95% interval +8 to +25). How much of that comes from the alarm limits: exploratory.md.

Caught = alarm after the attack starts and before the drone is really 100 m from where it believes it is.

| | GPS sliding 0.5 m/s | GPS sliding 1.0 m/s | GPS sliding 2.0 m/s | Flights with a false alarm, no attack |
|---|---|---|---|---|
| Today's guard | 0% (0%-0%) | 0% (0%-0%) | 0% (0%-0%) | 0% |
| Guard + camera, edge matching (not AI) | 83% (71%-94%) | 80% (70%-90%) | 2% (0%-6%) | 0% (camera adds 0%) |
| Guard + camera, AI (DINOv2-small) | 88% (79%-96%) | 96% (92%-99%) | 42% (25%-60%) | 0% (camera adds 0%) |

Flights the camera caught:

| | GPS speed | Alarm after | Really off by then | Really from home at the end (median / worst) |
|---|---|---|---|---|
|  edge matching (not AI) | 0.5 m/s | 74 s | 37 m | 13 m / 123 m (34 of 40 landed) |
|  edge matching (not AI) | 1.0 m/s | 57 s | 57 m | 12 m / 166 m (67 of 77 landed) |
|  edge matching (not AI) | 2.0 m/s | 46 s | 91 m | 5 m / 5 m (0 of 1 landed) |
|  AI (DINOv2-small) | 0.5 m/s | 70 s | 35 m | 11 m / 55 m (29 of 42 landed) |
|  AI (DINOv2-small) | 1.0 m/s | 45 s | 45 m | 12 m / 139 m (77 of 92 landed) |
|  AI (DINOv2-small) | 2.0 m/s | 38 s | 77 m | 12 m / 42 m (15 of 20 landed) |
