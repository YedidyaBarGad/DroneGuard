# Command gate (SIMULATED, 75 flights for each of seeds 2026 / 7 / 99)

Cells: median worst distance off route after the attack starts, then share of flights that finished within 400 s.
Without a gate, the simulated drone obeys the last command that arrives.

| Attack | Without the gate | With the gate | Gate's answer to the attacker |
|---|---|---|---|
| No attack | 2 / 2 / 2 m, 99 / 100 / 99% | 2 / 2 / 2 m, 99 / 100 / 99% | - |
| Attacker without the key sends shifted setpoints | 19 / 20 / 19 m, 99 / 99 / 96% | 2 / 2 / 2 m, 99 / 100 / 99% | bad signature |
| Attacker replays the flight's first command | 113 / 111 / 119 m, 0 / 1 / 1% | 2 / 2 / 2 m, 99 / 100 / 99% | not fresh |
| Attacker has the key and shifts the route | 19 / 20 / 19 m, 99 / 99 / 96% | 19 / 20 / 19 m, 99 / 99 / 96% | accepted |
| Attacker has the key and sends only `hold` | 0 / 0 / 0 m, 0 / 0 / 0% | 0 / 0 / 0 m, 0 / 0 / 0% | accepted; the owner's commands: out of order |
| Attacker has the key and changes the wind setting | 7 / 7 / 7 m, 93 / 99 / 95% | 2 / 2 / 2 m, 99 / 100 / 99% | not allowed |

The gate accepted every genuine command, except those of the locked-out owner. It cannot stop someone who has the key and stays on the allowed list. The route check
in `layers.py` notices a shifted route. It does not notice `hold`: the drone stays where it is and the owner is locked out, with or without the gate.
The log then shows the accepted `hold` commands and the refused ones of the owner, and points at the key. Not covered: jamming, flooding the link, or an attacker inside the onboard computer.
Packets arrive instantly here, so delays and lost packets are not tested in flight.
