# DroneGuard fair-baseline results (SIMULATED data)

Alarm threshold of every defender except the fixed 5 m rule is calibrated on separate normal flights to allow about 10% of normal flights to raise any alarm. Cells: detection rate / median detection delay / median true off-route distance at detection.

Best-effort rule parameters (tuned on the tuning attacks only): b=0, g=0, w=0.
The Isolation Forest never saw any attack. Rules were tuned with attack examples (an advantage to the rules).

### Held-out test flights (same simulator settings as training)

| Defender | False-alarm flights | drift 0.1 m/s | drift 0.2 m/s | drift 0.4 m/s | burst 15 m | UNSEEN drift 0.3 m/s (right, late) |
|---|---|---|---|---|---|---|
| Fixed 5 m rule, not tuned | 0% | 100% / 54s / 5m | 100% / 29s / 6m | 100% / 16s / 6m | 99% / 4s / 15m | 100% / 21s / 6m |
| Fixed rule, calibrated | 20% | 100% / 29s / 3m | 100% / 17s / 3m | 100% / 10s / 4m | 99% / 3s / 14m | 100% / 12s / 4m |
| Best-effort rules (tuned) | 23% | 100% / 28s / 3m | 100% / 18s / 3m | 100% / 11s / 4m | 100% / 4s / 15m | 100% / 14s / 4m |
| Isolation Forest (all 14 features) | 19% | 64% / 53s / 5m | 89% / 40s / 5m | 100% / 28s / 10m | 100% / 3s / 14m | 84% / 23s / 7m |
| Isolation Forest (8 focused features) | 15% | 100% / 33s / 3m | 100% / 21s / 4m | 100% / 11s / 4m | 99% / 4s / 15m | 100% / 15s / 4m |
| Learned normal-model residual | 21% | 100% / 30s / 3m | 100% / 19s / 4m | 100% / 12s / 4m | 100% / 5s / 15m | 100% / 15s / 4m |

### Perturbed simulator (wind x1.6, gusts x1.5, GPS noise x1.5; no retraining or retuning)

| Defender | False-alarm flights | drift 0.1 m/s | drift 0.2 m/s | drift 0.4 m/s | burst 15 m | UNSEEN drift 0.3 m/s (right, late) |
|---|---|---|---|---|---|---|
| Fixed 5 m rule, not tuned | 9% | 99% / 50s / 5m | 100% / 29s / 6m | 99% / 17s / 6m | 100% / 4s / 15m | 99% / 21s / 6m |
| Fixed rule, calibrated | 76% | 99% / 24s / 3m | 100% / 14s / 3m | 99% / 10s / 4m | 100% / 3s / 14m | 99% / 12s / 3m |
| Best-effort rules (tuned) | 83% | 99% / 24s / 2m | 100% / 14s / 3m | 99% / 11s / 4m | 100% / 4s / 15m | 99% / 13s / 4m |
| Isolation Forest (all 14 features) | 49% | 88% / 42s / 4m | 96% / 28s / 5m | 99% / 16s / 6m | 100% / 3s / 14m | 93% / 16s / 5m |
| Isolation Forest (8 focused features) | 75% | 99% / 23s / 2m | 100% / 14s / 3m | 99% / 10s / 4m | 100% / 4s / 15m | 99% / 13s / 4m |
| Learned normal-model residual | 71% | 99% / 27s / 3m | 100% / 16s / 3m | 99% / 13s / 5m | 100% / 5s / 15m | 99% / 14s / 4m |