# Threat model

**What is protected:** a delivery drone that flies a planned route by itself, and the people below it.
**What must stay true:** the drone obeys only its owner, stays on its approved route, and gets home when something is wrong.

## Attackers

Numbers in the last column are from [MITRE ATT&CK for ICS](https://attack.mitre.org/techniques/ics/), checked on 27 December 2026.

| Attacker can | Example | What stops it here | ATT&CK |
|---|---|---|---|
| Send radio messages, without the key | Forged route commands | Signature check | [T1692.001](https://attack.mitre.org/techniques/T1692/001/) Unauthorized Message: Command Message |
| Record and resend messages | Yesterday's "return home" | Commands older than 2 s, or not newer than the last one, are refused | T1692.001 |
| Use the real key (stolen, or an infected control laptop) | Moves the route a little every second | Route check | T1692.001 |
| Use the real key to change settings | Changes the wind setting | Not on the list of allowed commands | [T0836](https://attack.mitre.org/techniques/T0836/) Modify Parameter |
| Change the autopilot's settings before take-off (workshop access, or an infected setup laptop) | The drone drifts, or corrects the wind wrongly, while its commands look right | With PX4: all settings are compared with an approved copy before take-off. In the air, also in my own simulator: a plain limit of 5 m off the approved route. Alone, that limit missed 4-12% of the flights with a tampered wind correction | T0836 |
| Block the radio link | Jamming | Cannot be stopped. The checks run on the drone, so they keep working | [T1691.001](https://attack.mitre.org/techniques/T1691/001/) Block Operational Technology Message: Command Message |
| Fake the GPS signal | Position slides away by 1 m every second | Camera check; the drone then flies home without GPS | No exact match found |

## What is trusted

- The guard's own computer and software, including the stored key, the map and its copy of the approved settings.
- The autopilot's program, but not its settings. My own simulator assumes that a drone with changed settings still flies home when the guard orders it. Real PX4 accepted the order
  and drifted on, so the guard for PX4 [puts the approved settings back first](droneguard/px4_flights.md). A changed program could also lie about its settings.
- The approved route, loaded before take-off.
- The drone's own motion sensors and camera.
- The ground and drone clocks agree to within 2 seconds.

## What is not covered

| Gap | What could happen | What would close it |
|---|---|---|
| Restart forgets the last command | One old command could be replayed, up to 2 s after it was sent, or 4 s if the ground clock runs 2 s fast | Save the last command time |
| Clock taken from GPS (not tested) | Faked GPS time could make real commands look old, so they are refused | A clock that does not depend on GPS |
| Stolen key, commands that stay on the route | `hold` or `return_home` still work for the attacker. They look exactly like the owner's: the log lists them, but no alarm is raised. Dated a little ahead, they also make the drone refuse the owner's next commands; only then do the alarms point at the key | A second approval, or fast key replacement |
| Settings changed after the check before take-off | Noticed only in flight, after the climb, when the drone is already off its route. The delivery is lost | Check again right before the motors start, and in the air |
| The check only says no | It does not lock the motors. Someone at the drone could start it all the same | Let the guard itself give the start order |
| PX4 lists only the settings it is using | A changed setting that is not listed yet would not be compared. The one I tried was listed as soon as it was changed, and refused. An approved setting that is missing from the list does not stop the take-off | Ask for each setting by name |
| A way to the autopilot that does not pass the guard, such as its USB port or another computer on board | Commands there are not checked | PX4's own signing as well: it covers every connection. The guard would then have to sign its own orders too, which it does not do yet |
| GPS jammed or lost, guard for PX4 (tried without PX4) | If the receiver then reports position zero, the guard takes over and names the wrong cause. If it repeats its last position, the guard notices nothing | A separate alarm for lost GPS |
| The guard gives PX4 each hold and return home only once | If the order gets lost on the way, the drone does not obey, and the guard does not notice | Repeat it until PX4 confirms |
| Altitude, guard for PX4 | A drone that climbs above its route raises no alarm | A height limit |
| Attacker inside the guard's computer | Every check could be switched off | Secure boot, separate hardware |
| Faked GPS within 25 m of the true position | Not noticed | - |
| Flooding the radio link | Not tested | - |
| Reading the commands | They are signed, not encrypted | Encryption, if the route is secret |

An alarm also has a cost: an attacker who can trigger one makes the drone abandon its delivery.
