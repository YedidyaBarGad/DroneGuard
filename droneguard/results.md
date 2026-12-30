# DroneGuard fair-baseline results (SIMULATED data)

Alarm threshold of every defender except the fixed 5 m rule is calibrated on separate normal flights to allow about 10% of normal flights to raise any alarm. Cells: detection rate / median detection delay / median true off-route distance at detection.

Best-effort rule parameters (tuned on the tuning attacks only): b=0, g=0, w=0.
The Isolation Forest never saw any attack. Rules were tuned with attack examples (an advantage to the rules).

### Held-out test flights (same simulator settings as training)

| Defender | False-alarm flights | drift 0.1 m/s | drift 0.2 m/s | drift 0.4 m/s | burst 15 m | UNSEEN drift 0.3 m/s (right, late) |
|---|---|---|---|---|---|---|
| Fixed 5 m rule, not tuned | 0% | 100% / 51s / 5m | 100% / 29s / 6m | 100% / 17s / 6m | 100% / 4s / 15m | 100% / 20s / 6m |
| Fixed rule, calibrated | 8% | 100% / 36s / 4m | 100% / 18s / 4m | 100% / 11s / 4m | 100% / 3s / 14m | 100% / 14s / 4m |
| Best-effort rules (tuned) | 12% | 100% / 33s / 3m | 100% / 19s / 4m | 100% / 13s / 5m | 100% / 4s / 15m | 100% / 15s / 4m |
| Isolation Forest (all 14 features) | 7% | 40% / 66s / 4m | 75% / 51s / 7m | 87% / 35s / 8m | 84% / 4s / 15m | 19% / 21s / 6m |
| Isolation Forest (8 focused features) | 16% | 100% / 37s / 4m | 100% / 19s / 4m | 100% / 13s / 5m | 100% / 4s / 15m | 99% / 16s / 5m |
| Learned normal-model residual | 19% | 100% / 31s / 3m | 100% / 19s / 3m | 100% / 13s / 5m | 100% / 5s / 15m | 100% / 15s / 4m |

### Perturbed simulator (wind x1.6, gusts x1.5, GPS noise x1.5; no retraining or retuning)

| Defender | False-alarm flights | drift 0.1 m/s | drift 0.2 m/s | drift 0.4 m/s | burst 15 m | UNSEEN drift 0.3 m/s (right, late) |
|---|---|---|---|---|---|---|
| Fixed 5 m rule, not tuned | 8% | 100% / 47s / 5m | 100% / 30s / 6m | 100% / 16s / 6m | 100% / 4s / 15m | 99% / 20s / 6m |
| Fixed rule, calibrated | 59% | 100% / 28s / 3m | 100% / 18s / 3m | 100% / 11s / 4m | 100% / 3s / 14m | 100% / 13s / 4m |
| Best-effort rules (tuned) | 67% | 100% / 29s / 3m | 100% / 18s / 3m | 100% / 12s / 4m | 100% / 4s / 15m | 100% / 12s / 3m |
| Isolation Forest (all 14 features) | 40% | 57% / 50s / 4m | 81% / 42s / 6m | 93% / 27s / 8m | 95% / 3s / 13m | 40% / 20s / 6m |
| Isolation Forest (8 focused features) | 77% | 100% / 26s / 2m | 100% / 16s / 3m | 100% / 11s / 4m | 100% / 4s / 15m | 99% / 14s / 4m |
| Learned normal-model residual | 75% | 100% / 29s / 3m | 100% / 19s / 4m | 100% / 12s / 4m | 100% / 5s / 15m | 100% / 13s / 4m |