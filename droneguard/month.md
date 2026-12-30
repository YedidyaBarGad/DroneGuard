# A month of flights: what do the rules find? (SIMULATED)

1,020 flights, 20 of them attacked, 2,184 log lines. How the month was made, and what is invented in it: top of [month.py](month.py).

**57 alerts: 37 right, 20 false. 20 of 20 attacks raised at least one right alert.**

| Rule | Level | Alerts | Right | False | Flights |
|---|---|---|---|---|---|
| Drone Does Not Fly as Its Commands Say | medium | 6 | 6 | 0 | 6 |
| Drone GPS Position Does Not Match the Ground Below | high | 5 | 3 | 2 | 5 |
| Drone Command Without a Valid Signature | medium | 18 | 10 | 8 | 7 |
| Drone Link Lost and Then GPS Position Wrong | critical | 3 | 3 | 0 | 3 |
| Correctly Signed Drone Command That Should Not Be Sent | high | 7 | 5 | 2 | 7 |
| Old Drone Command Sent Again | medium | 18 | 10 | 8 | 7 |

| Attack | Flights | With a right alert |
|---|---|---|
| Stolen key, shifts the route | 3 | 3 |
| Hidden drift | 3 | 3 |
| Stolen key, forbidden command | 2 | 2 |
| Replayed commands | 3 | 3 |
| Forged commands | 3 | 3 |
| Tampered wind correction | 3 | 3 |
| Link cut, faked GPS | 3 | 3 |

An alert counts as right when the flight was under attack at that moment, even if the rule names the wrong cause. This table shows where each one came from:

| | What happened on the flight | Rule | Flights |
|---|---|---|---|
| right | Forged commands | Drone Command Without a Valid Signature | 3 |
| right | Hidden drift | Drone Does Not Fly as Its Commands Say | 3 |
| right | Link cut, faked GPS | Drone GPS Position Does Not Match the Ground Below | 3 |
| right | Link cut, faked GPS | Drone Link Lost and Then GPS Position Wrong | 3 |
| right | Replayed commands | Old Drone Command Sent Again | 3 |
| right | Stolen key, shifts the route | Correctly Signed Drone Command That Should Not Be Sent | 3 |
| right | Tampered wind correction | Drone Does Not Fly as Its Commands Say | 3 |
| right | Stolen key, forbidden command | Correctly Signed Drone Command That Should Not Be Sent | 2 |
| false | Wrong clock in the control station | Old Drone Command Sent Again | 4 |
| false | Wrong key in the control station | Drone Command Without a Valid Signature | 4 |
| false | GPS receiver fails | Drone GPS Position Does Not Match the Ground Below | 2 |
| false | Operator mistake | Correctly Signed Drone Command That Should Not Be Sent | 2 |
