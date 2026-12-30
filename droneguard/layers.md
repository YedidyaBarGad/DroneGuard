# Which layer stops which attack? (SIMULATED, seed 2026, 75 test flights)

Cells: detected / median delay / median peak distance off route (90th percentile). Flights where a false alarm had already sent the drone home before the attack are left out.

| Protection | False-alarm flights | Signed commands shift the route (0.2 m/s) | Hidden drift, commands look correct (0.2 m/s) | Tampered wind compensation, commands look correct |
|---|---|---|---|---|
| Geofence only | 0% | 0% / - / 20 m (23 m) | 0% / - / 20 m (23 m) | 0% / - / 7 m (8 m) |
| + setpoint check | 0% | 100% / 7 s / 2 m (3 m) | 0% / - / 20 m (23 m) | 0% / - / 7 m (8 m) |
| + setpoint check + 5 m limit | 0% | 100% / 7 s / 2 m (3 m) | 100% / 29 s / 6 m (7 m) | 88% / 61 s / 6 m (6 m) |
| + setpoint check + tuned rules | 7% | 100% / 7 s / 2 m (3 m) | 100% / 19 s / 4 m (5 m) | 100% / 21 s / 4 m (6 m) |
| + setpoint check + learned monitor | 13% | 100% / 7 s / 2 m (3 m) | 100% / 20 s / 4 m (5 m) | 100% / 20 s / 4 m (6 m) |
| *No attack, for reference* | | 2 m | 2 m | 2 m |

**Link cut 10 s after the attack starts** (5 m limit). A monitor on the ground can only alarm before the cut; the onboard one keeps working.

| Attack | Ground monitor detects | Onboard monitor detects | Reached home after alarm |
|---|---|---|---|
| Hidden drift, commands look correct (0.2 m/s) | 0% | 100% | 100% |
| Tampered wind compensation, commands look correct | 4% | 88% | 98% |
