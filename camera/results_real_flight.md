# Camera check on real flights: results

Real drone footage and real maps. **The faked GPS was added by us, and all attacks on a flight use the same recording.** The numbers are attacks caught. Rules and limits: REAL_FLIGHT.md.

## First flight, over an airfield

**PASS.** The AI had to stay quiet with honest GPS (met) and catch at least 75% of the attacks at 1 m/s (met: 100%). Middle delay of the alarm at 1 m/s: AI 44 s, edge matching 55 s.

| Flight | AI: honest GPS | AI: 1 m/s | AI: 2 m/s | Edge matching: honest GPS | Edge matching: 1 m/s | Edge matching: 2 m/s |
|---|---|---|---|---|---|---|
| HKairport03 | no alarm | 48 of 48 | 31 of 48 | no alarm | 23 of 48 | 0 of 48 |

## Later flights over the same airfield

**PASS.** The AI had to stay quiet with honest GPS (met) and catch at least 75% of the attacks at 1 m/s (met: 100%). Middle delay of the alarm at 1 m/s: AI 45 s, edge matching 50 s.

| Flight | AI: honest GPS | AI: 1 m/s | AI: 2 m/s | Edge matching: honest GPS | Edge matching: 1 m/s | Edge matching: 2 m/s |
|---|---|---|---|---|---|---|
| HKairport01 | no alarm | 48 of 48 | 24 of 48 | no alarm | 25 of 48 | 0 of 48 |
| HKairport02 | no alarm | 48 of 48 | 30 of 48 | no alarm | 26 of 48 | 0 of 48 |
| HKairport_GNSS01 | no alarm | 48 of 48 | 26 of 48 | no alarm | 25 of 48 | 0 of 48 |
| HKairport_GNSS02 | no alarm | 48 of 48 | 32 of 48 | no alarm | 30 of 48 | 0 of 48 |
| HKairport_GNSS03 | no alarm | 48 of 48 | 34 of 48 | no alarm | 30 of 48 | 0 of 48 |
| **Together** | false alarms: 0 | 240 of 240 | 146 of 240 | false alarms: 0 | 136 of 240 | 0 of 240 |

## Island, a new place

**PASS.** The AI had to stay quiet with honest GPS (met) and catch at least 75% of the attacks at 1 m/s (met: 100%). Middle delay of the alarm at 1 m/s: AI 47 s, edge matching 72 s.

| Flight | AI: honest GPS | AI: 1 m/s | AI: 2 m/s | Edge matching: honest GPS | Edge matching: 1 m/s | Edge matching: 2 m/s |
|---|---|---|---|---|---|---|
| HKisland01 | no alarm | 48 of 48 | 42 of 48 | no alarm | 37 of 48 | 7 of 48 |
| HKisland02 | no alarm | 48 of 48 | 42 of 48 | no alarm | 36 of 48 | 8 of 48 |
| HKisland03 | no alarm | 48 of 48 | 46 of 48 | no alarm | 44 of 48 | 6 of 48 |
| HKisland_GNSS01 | no alarm | 48 of 48 | 45 of 48 | no alarm | 19 of 48 | 2 of 48 |
| HKisland_GNSS02 | no alarm | 48 of 48 | 41 of 48 | no alarm | 28 of 48 | 5 of 48 |
| HKisland_GNSS03 | no alarm | 48 of 48 | 44 of 48 | no alarm | 32 of 48 | 2 of 48 |
| **Together** | false alarms: 0 | 288 of 288 | 260 of 288 | false alarms: 0 | 196 of 288 | 30 of 288 |

The honest GPS was at most 2.8 m off. Footage: MARS-LVIG dataset, University of Hong Kong (CC BY-NC-SA 4.0). Map: Aerial Photograph from Lands Department, Hong Kong, through the CSDI Portal.
