# Which layer stops which attack? (SIMULATED, seed 99, 75 test flights)

Cells: detected / median delay / median peak distance off route (90th percentile). Flights where a false alarm had already sent the drone home before the attack are left out.

| Protection | False-alarm flights | Signed commands shift the route (0.2 m/s) | Hidden drift, commands look correct (0.2 m/s) | Tampered wind compensation, commands look correct |
|---|---|---|---|---|
| Geofence only | 0% | 0% / - / 20 m (25 m) | 0% / - / 20 m (25 m) | 0% / - / 6 m (8 m) |
| + setpoint check | 0% | 100% / 8 s / 2 m (3 m) | 0% / - / 20 m (25 m) | 0% / - / 6 m (8 m) |
| + setpoint check + 5 m limit | 0% | 100% / 8 s / 2 m (3 m) | 100% / 30 s / 6 m (8 m) | 95% / 25 s / 5 m (6 m) |
| + setpoint check + tuned rules | 24% | 100% / 7 s / 2 m (3 m) | 100% / 17 s / 4 m (5 m) | 100% / 13 s / 4 m (6 m) |
| + setpoint check + learned monitor | 16% | 100% / 7 s / 2 m (3 m) | 100% / 18 s / 4 m (5 m) | 100% / 14 s / 5 m (6 m) |
| *No attack, for reference* | | 2 m | 2 m | 2 m |

**Link cut 10 s after the attack starts** (5 m limit). A monitor on the ground can only alarm before the cut; the onboard one keeps working.

| Attack | Ground monitor detects | Onboard monitor detects | Reached home after alarm |
|---|---|---|---|
| Hidden drift, commands look correct (0.2 m/s) | 0% | 100% | 100% |
| Tampered wind compensation, commands look correct | 13% | 95% | 100% |
