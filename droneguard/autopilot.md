# Does the simulated drone hold its route like real ones?

32 real flights from the public PX4 Flight Review logs (CC-BY), 22 aircraft, against 600 simulated flights without an attack. Straight parts of the route only.

| | Real, middle flight | Real, worse tenth starts at | Simulated, middle flight | Within |
|---|---|---|---|---|
| Typical distance off route | 0.05 m | 0.26 m | 0.06 m | yes |
| 95% point of the flight | 0.18 m | 0.60 m | 0.28 m | yes |
| Worst moment | 0.44 m | 1.83 m | 0.72 m | yes |

**PASS** by the pass mark at the top of [autopilot.py](autopilot.py).

What this does not show: the wind in the real flights is not known, they were slower (about 5 m/s against 10 m/s), and their distance off route comes from the
drone's own position estimate. Turns are left out, because the logs do not say where the route's corners are.
