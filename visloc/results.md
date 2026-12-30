# Camera witness results

Real drone photos and satellite maps (160 photos, 4 flights). **False positions are made up by us** on recorded data. See PROTOCOL.md.

**FAIL.** False claims 100 m away: AI minus the better non-AI method (Edges) = +18 points (95% interval -12 to +32). Pass mark: at least +10, interval above 0.

## Single photos

Share of false claims that raise an alarm, at no more than 10% false alarms.

| Method | False alarms | 25 m | 50 m | 100 m | 200 m | Preset threshold: false alarms / 100 m | Not sure |
|---|---|---|---|---|---|---|---|
| SIFT | 8% | 15% | 22% | 23% | 22% | 9% / 28% | 0% |
| Edges | 10% | 27% | 41% | 51% | 54% | 12% / 56% | 0% |
| AI (DINOv2-small) | 10% | 27% | 54% | 69% | 75% | 13% / 68% | 0% |

## Average of 5 photos in a row

Share of false claims that raise an alarm, at no more than 10% false alarms.

| Method | False alarms | 25 m | 50 m | 100 m | 200 m | Preset threshold: false alarms / 100 m | Not sure |
|---|---|---|---|---|---|---|---|
| SIFT | 9% | 25% | 38% | 38% | 38% | 9% / 40% | 0% |
| Edges | 9% | 28% | 53% | 69% | 71% | 12% / 70% | 0% |
| AI (DINOv2-small) | 9% | 27% | 65% | 80% | 88% | 9% / 82% | 0% |

## Each flight, single photos, 100 m (false alarms / detected)

| Method | 01 | 05 | 06 | 10 |
|---|---|---|---|---|
| SIFT | 28% / 45% | 2% / 5% | 0% / 43% | 0% / 0% |
| Edges | 25% / 54% | 12% / 60% | 0% / 77% | 2% / 14% |
| AI (DINOv2-small) | 22% / 69% | 5% / 62% | 0% / 86% | 12% / 58% |
