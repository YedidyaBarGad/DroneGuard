# Investigation step: does it name the right cause? (SIMULATED, seed 7, 75 flights)

An alarm before the attack starts counts as a wrong cause, even if the name happens to fit.
Left out of every attack row: 0 flights that were over before the attack starts (the simulator jumps ahead where a route crosses itself).

| What happened | Right cause | Wrong cause | Of these, false alarm before the attack | Nothing named |
|---|---|---|---|---|
| No attack | 75 | 0 | 0 | 0 |
| Has the key: shifts the route | 75 | 0 | 0 | 0 |
| Has the key: sends a forbidden command | 75 | 0 | 0 | 0 |
| Drone drifts, commands look right | 75 | 0 | 0 | 0 |
| Wind compensation tampered with | 72 | 0 | 0 | 3 |
| No key: forged commands | 75 | 0 | 0 | 0 |
| Old commands replayed | 75 | 0 | 0 | 0 |
| Link lost, no attack | 75 | 0 | 0 | 0 |
| Drone drifts behind forged commands, link cut after 10 s | 75 | 0 | 0 | 0 |

The rows with refused commands or a lost link are nearly right by construction: the gate states the reason. The real test is the rows
where the drone drifts or the wind compensation is tampered with, and whether noise hides a serious alarm.

The link cut is only an entry in the log here; the simulated drone keeps flying the mission it has on board.

## Example: Has the key: shifts the route

```
Likely cause: Commands carry the right signature but are wrong. The control station or its key may be in the wrong hands; an operator mistake looks the same.
    57 s  accepted command leads off the approved route
    57 s  guard: holds position
    62 s  guard: flies home
   110 s  guard: arrived home
```

## Example: Drone drifts behind forged commands, link cut after 10 s

```
Likely cause: Commands look right but the drone does not fly as it should. Tampered settings, a fault or unusual wind: the alarms cannot tell which.
Also seen: Someone without the key is sending commands. They were refused.
Also seen: The link was lost: jamming, distance or a fault. On its own this is not a sign of an attack.
    80 s  command refused: bad signature (20 times, last at 90 s)
    90 s  link lost
   109 s  more than 5 m off the approved route
   109 s  guard: holds position
   114 s  guard: flies home
   197 s  guard: arrived home
```
