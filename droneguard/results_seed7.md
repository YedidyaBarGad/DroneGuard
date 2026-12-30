# DroneGuard fair-baseline results (SIMULATED data)

Alarm threshold of every defender except the fixed 5 m rule is calibrated on separate normal flights to allow about 10% of normal flights to raise any alarm. Cells: detection rate / median detection delay / median true off-route distance at detection.

Best-effort rule parameters (tuned on the tuning attacks only): b=0, g=0, w=0.
The Isolation Forest never saw any attack. Rules were tuned with attack examples (an advantage to the rules).

### Held-out test flights (same simulator settings as training)

| Defender | False-alarm flights | drift 0.1 m/s | drift 0.2 m/s | drift 0.4 m/s | burst 15 m | UNSEEN drift 0.3 m/s (right, late) |
|---|---|---|---|---|---|---|
| Fixed 5 m rule, not tuned | 0% | 100% / 53s / 5m | 99% / 28s / 5m | 100% / 16s / 6m | 100% / 4s / 15m | 100% / 21s / 6m |
| Fixed rule, calibrated | 11% | 100% / 33s / 3m | 100% / 19s / 4m | 100% / 11s / 4m | 100% / 3s / 14m | 100% / 13s / 4m |
| Best-effort rules (tuned) | 9% | 100% / 32s / 3m | 100% / 19s / 4m | 100% / 12s / 4m | 100% / 4s / 15m | 100% / 14s / 4m |
| Isolation Forest (all 14 features) | 7% | 28% / 60s / 5m | 52% / 44s / 6m | 81% / 36s / 8m | 67% / 4s / 13m | 32% / 26s / 6m |
| Isolation Forest (8 focused features) | 7% | 99% / 40s / 4m | 100% / 21s / 4m | 100% / 12s / 5m | 100% / 4s / 15m | 100% / 15s / 4m |
| Learned normal-model residual | 12% | 100% / 31s / 3m | 100% / 19s / 4m | 100% / 13s / 5m | 100% / 5s / 15m | 100% / 14s / 4m |

### Perturbed simulator (wind x1.6, gusts x1.5, GPS noise x1.5; no retraining or retuning)

| Defender | False-alarm flights | drift 0.1 m/s | drift 0.2 m/s | drift 0.4 m/s | burst 15 m | UNSEEN drift 0.3 m/s (right, late) |
|---|---|---|---|---|---|---|
| Fixed 5 m rule, not tuned | 3% | 100% / 47s / 5m | 100% / 27s / 5m | 100% / 16s / 6m | 100% / 4s / 15m | 100% / 20s / 6m |
| Fixed rule, calibrated | 55% | 100% / 22s / 3m | 100% / 18s / 3m | 100% / 11s / 4m | 100% / 3s / 14m | 100% / 13s / 4m |
| Best-effort rules (tuned) | 60% | 100% / 22s / 2m | 100% / 19s / 3m | 100% / 13s / 5m | 100% / 4s / 15m | 100% / 14s / 4m |
| Isolation Forest (all 14 features) | 25% | 65% / 52s / 4m | 83% / 41s / 6m | 93% / 32s / 9m | 84% / 3s / 14m | 55% / 21s / 6m |
| Isolation Forest (8 focused features) | 67% | 100% / 22s / 2m | 100% / 18s / 4m | 100% / 12s / 4m | 100% / 4s / 15m | 100% / 14s / 4m |
| Learned normal-model residual | 60% | 100% / 24s / 2m | 100% / 19s / 4m | 100% / 14s / 5m | 100% / 5s / 15m | 100% / 15s / 4m |