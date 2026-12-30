# Real PX4 software, attacked (SIMULATED)

PX4 1.18.0, the flight code of real drones, in its own simulator. 69 flights: 3 routes with turns, in 3, 5 and 8 m/s of wind. How it was done and the pass marks: top of [px4_flights.py](px4_flights.py).

Cells: how the 3 flights ended; the farthest that they were off the route before anyone ordered them home. "Still in the air" = had not landed 300 s after the start; a normal flight takes 150-240 s. "-" = not flown: only DroneGuard checks the settings before take-off.

| Situation | no protection | PX4's own signing | DroneGuard |
|---|---|---|---|
| No attack | 3 delivered; 3-7 m | 3 delivered; 2-8 m | 3 delivered; 2-9 m |
| Second flight, after switching off and on | - | - | 3 delivered; 2-9 m |
| The owner orders the drone home | 3 home; 2-9 m | 3 home; 2-9 m | 3 home; 3-8 m |
| Link cut, nothing else | 3 delivered; 2-10 m | 3 delivered; 2-10 m | 3 delivered; 2-10 m |
| No key: orders the drone elsewhere | 3 still in the air; 180-240 m | 3 delivered; 2-7 m | 3 delivered; 2-10 m |
| Stolen key: orders the drone elsewhere | 3 still in the air; 170-240 m | 3 still in the air; 182-240 m | 3 delivered; 2-7 m |
| Stolen key: changes settings in flight | 3 still in the air; 74-282 m | 3 still in the air; 66-262 m | 3 delivered; 2-8 m |
| Settings changed before take-off, link cut | 3 still in the air; 270-366 m | 3 still in the air; 208-350 m | 3 stayed on the ground |
| Settings changed after the check, link cut | - | - | 3 home; 14-26 m |

## What the guard said

| Situation | Likely cause in the report | Took over | Rules that fire on its log |
|---|---|---|---|
| No attack | 3 x nothing to report | never | - |
| Second flight, after switching off and on | 3 x nothing to report | never | - |
| The owner orders the drone home | 3 x nothing to report | never | - |
| Link cut, nothing else | 3 x link | never | - |
| No key: orders the drone elsewhere | 3 x outsider | never | Drone Command Without a Valid Signature (3) |
| Stolen key: orders the drone elsewhere | 3 x station | never | Correctly Signed Drone Command That Should Not Be Sent (3) |
| Stolen key: changes settings in flight | 3 x station | never | Correctly Signed Drone Command That Should Not Be Sent (3) |
| Settings changed before take-off, link cut | 3 x settings | never | - |
| Settings changed after the check, link cut | 3 x drone | 3 of 3, 30 s after the start | Drone Does Not Fly as Its Commands Say (3) |

## Pass marks

- **PASS** 1. Without protection every flight without an attack ends as planned, and no attacked one delivers
- **PASS** 2. Behind the guard every flight without an attack ends as planned, and the guard never takes over
- **PASS** 3. Behind the guard every order that the owner did not give is refused, and the flight delivers
- **PASS** 4. Behind the guard every drone that takes off with changed settings and a cut link lands within 5 m of home
- **PASS** 5. In every attacked flight behind the guard the report's likely cause is right
- **PASS** 6. Behind the guard every drone whose settings were changed before the check stays on the ground
- **PASS** 7. Behind the guard PX4 accepts every hold and return home that it gets, and the guard's takeovers contain both

**Earlier versions of the guard had three mistakes.** Each time the cause was corrected and all flights behind the guard were flown again. The first two failed a mark; the third needed a new one.
- **Mark 2:** in 1 of 9 flights without an attack the guard took over after the owner's own order to fly home. A drone at full speed needs about 7 m to brake, and then flies home from where it stopped.
  The guard expected a straight line from where the order reached it. A first correction covered only the braking; trying the order at other moments showed the same alarm again.
- **Mark 4:** in 1 of 3 flights PX4's list of settings did not arrive. The guard had asked only once, sent the drone home without repairing it, and it drifted 375 m away. Now the guard asks again, reads the
  settings again after repairing them, and sends the approved ones unseen if PX4 does not answer. Eight tries with messages thrown away on purpose ended well (not counted here).
- **Mark 7, added afterwards:** the guard's report said "holds position", but PX4 did not know that order and flew on until the return home came. All marks had passed, because none looked at PX4's answers.
  Now the guard uses PX4's own hold mode. PX4 accepted it at twenty other moments, also at corners (not counted here).

## Example: settings changed before take-off, link cut

```
Likely cause: The settings on the drone are not the approved ones, so it was not allowed to start. Someone changed them, or the approved copy is out of date.
     7 s  not the approved settings: MPC_XY_P, MPC_XY_VEL_I_ACC
     7 s  guard: stays on the ground
```

## Example: settings changed after the check, link cut

```
Likely cause: Commands look right but the drone does not fly as it should. Tampered settings, a fault or unusual wind: the alarms cannot tell which.
Also seen: The link was lost: jamming, distance or a fault. On its own this is not a sign of an attack.
    18 s  link lost
    30 s  more than 5 m off the approved route
    30 s  guard: holds position
    32 s  guard: puts back changed settings: MPC_XY_P, MPC_XY_VEL_I_ACC
    36 s  guard: flies home
    70 s  guard: landed
```
