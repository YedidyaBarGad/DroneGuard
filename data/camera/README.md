# Raw scores of the camera tests

Numbers only, no photos. With these you can recount the results without the photos, the maps or a graphics card.
From the main folder, after `pip install -r requirements-camera.txt`:

| Command | What it recounts |
|---|---|
| `python camera/recheck.py` | The simulator test, with separate code. It stops if an alarm time does not match |
| `python camera/run_test.py summary` | [camera/results.md](../../camera/results.md) |
| `python camera/fly_home.py` | [camera/fly_home.md](../../camera/fly_home.md) |
| `python camera/real_flight.py summary` | [camera/results_real_flight.md](../../camera/results_real_flight.md) |

**`test/`: simulated flights over 24 places (8 to 31).** `AI_*` and `Edges_*` are the two methods, `guard.npz` has the alarm times of the other checks.
`rate` is how fast the GPS slides (m/s, 0 = no attack), `t0` when the attack starts, `guard` and `camera` when each raised an alarm (seconds, `Infinity` = never),
`from_home` how far from home the flight ended (m), and `doubt` the camera check's doubt at each photo, one every 5 s.

**`real/`: 12 recorded flights of a real drone, with the faked GPS added by me.** `start` is the second the attack starts, `angle` and `speed` where to and how fast the GPS slides, `alarm` the second of the alarm,
`caught` whether that was in time, and `doubt` as above. `gps_error` is the largest error of the honest GPS (m). Computed from the MARS-LVIG dataset; the footage itself is not included.
