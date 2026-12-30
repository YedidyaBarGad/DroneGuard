# How to run each part (all data SIMULATED)

Start with the [main README](../README.md). Run everything from this folder, after `pip install -r ../requirements.txt`.

## Drift experiment (experiment.py)
Run `python experiment.py [seed]` (a few minutes).
Files: sim.py (batched 2D quadcopter sim + labeled attack harness), features.py (onboard features),
experiment.py (defenders, matched false-alarm calibration, report), results*.md/json.

Method: every defender except the fixed 5 m rule gets its alarm threshold from separate normal flights so that
~10% of normal flights raise any alarm. Rules were tuned using attack examples; learned models saw only normal flights.

Known limits:
- Everything is a toy 2D simulator written by us. The drone holds its route like real ones (see below), but leaning into the wind takes no time and it does not slow down for corners.
- Attacks are our own scripts (slow drift, burst). Unsigned, replayed and forbidden commands are handled by the command gate, see below.
- 75 test flights per cell: differences of a few percent are noise. Results shown for 3 seeds in results*.md.
- Harsher wind/noise (perturbed set): every defender with a calibrated threshold then stops far more normal flights than planned; the fixed 5 m rule stops 3-9%.
- Isolation Forest was tried first as planned and performed worst; the residual model was added after seeing that.

## Autopilot check (autopilot.py)
Until 27 December 2026 the simulated drone was blown much farther off its route by wind than real drones are. The autopilot in `sim.py` now works like PX4's, with PX4's default gains and the
limits of a common delivery-size drone. [autopilot.md](autopilot.md) compares it with 32 real flights. The real flight data is not included, so `autopilot.py` cannot be rerun from this repository.
All results here were made again after the change.

## Command gate (gate.py)
Run `python gate.py` (a few minutes). The drone obeys a command only if it is signed with its key (HMAC-SHA256), at most 2 s old and newer than the
last one, and one of: setpoint, hold, return_home. Output: gate.md. It does not stop a stolen key. All SIMULATED.
A refused old command can be a copy of one that was obeyed (`replayed`), or a new one that a later command overtook (`out of order`). The second kind means that two senders may be using the key.

## Real PX4 software (px4_guard.py, px4_flights.py)
`px4_guard.py` is the guard for a real autopilot. It stands between the drone's radio and PX4, and speaks MAVLink, the message format real drones use:

1. **Before take-off** it reads all of PX4's settings (about 970, which took about 2 s) and compares them with an approved copy. If one differs, the drone stays on the ground and the report names the setting.
2. **From the radio** it passes on only packets with a valid MAVLink 2 signature that are at most 2 s old, newer than the last one, and a `hold`, a `return_home` or a sign of life. The two orders pass only in exactly one form: with a place or another flight mode added they are refused.
3. **In the air** it reads the GPS receiver's position. More than 5 m off the route for 3 s: it orders "hold" (PX4's own hold mode: PX4 1.18 answers "not supported" to MAVLink's hold order), puts back every setting that differs from the approved copy, reads them again, and then orders "return home".

The settings come as about 970 separate messages, and some can get lost. If any is missing, the guard asks again. On the ground a drone whose settings cannot be read does not start; in the air, after 15 s, the guard sends the approved value of every setting that differs or that PX4 did not report. It leaves out the counters and one sensor correction, see below.

**Settings that PX4 changes by itself.** After a normal flight up to nine settings were different. A simple comparison would have kept the drone on the ground before its second flight. So there are two groups:
- Counters (flight number, flight time, a checksum) do not steer the drone and are ignored.
- Corrections for its sensors do steer the drone. Ignored, they would be a place to hide a change. The guard puts them back without an alarm, writes that into its log, and reads all settings again.
  The price is that PX4 loses what it learned about its sensors in the last flight.

The list was measured on PX4's simulated drone; a drone with other sensors needs its own. When the owner changes a setting on purpose, a new approved copy is needed.

`px4_flights.py` flies PX4 1.18.0 in its own simulator (SIMULATED), without protection, with PX4's own signing and behind the guard. Result: [px4_flights.md](px4_flights.md).
The raw flights are in `px4_flights.jsonl`. The flights use PX4's published container and Docker Desktop on Windows; I did not try them on Linux or a Mac.

```
pip install -r ../requirements-px4.txt
python px4_guard.py            # the guard's self-test, no PX4 needed
python px4_flights.py table    # makes px4_flights.md again from the saved flights, no PX4 needed
python px4_flights.py          # flies what is missing in px4_flights.jsonl; delete that file to fly everything again
```

The guard checks the signature itself. The library pymavlink could do it, but its version 2.4.50 remembers a packet's time before it checks the signature, so a forged packet dated ahead would lock out
the owner. That is [known](https://github.com/ArduPilot/pymavlink/issues/1300) and fixed in its source since October 2026. The camera check does not run in these flights.

## Investigation step (investigate.py)
Run `python investigate.py [seed]` (about 1 min). Rules turn the refusals and alarms of one flight into a likely cause and a
timeline. Output: investigate*.md, with two example reports. It never controls the drone. All SIMULATED.

## Alarm log and rules (alarms.jsonl, rules/)
`dashboard.py` also writes its five flights as a log, one JSON line for each message. The flights are SIMULATED; the drone's name and the dates are made up.
The structure follows the [log format of PX4](https://docs.px4.io/main/en/dev_log/ulog_file_format), a widely used drone autopilot. The field names are Elastic's official ones:

| In a real PX4 log | Here |
|---|---|
| One log per flight, named after its start date and time | `flight` |
| Drone's unique ID (`sys_uuid`) | `device.id` |
| Microseconds since power-on | `timestamp_us` |
| Date and time, taken from GPS | `@timestamp` |
| Level (info, warning, critical) | `log.level` |
| Part of the drone that wrote it, such as `[commander]` | `event.provider` |
| Text, such as "Takeoff detected" | `message` |
| (not in PX4) | `count`: how many equal messages the line stands for |

PX4 sets its clock from GPS, so faked GPS could also shift the dates. The time since power-on does not depend on GPS, which is why both are kept.
A real PX4 log is a binary file that also holds sensor data many times a second; this log has only the messages. The gate, route, flight, fence, camera and guard
messages are our own: a PX4 drone does not write them.

An attacker can send thousands of commands and must not be able to bury everything else. The gate's first answer of each kind is written at once, after that one line a minute with the number in `count`.
Every refusal is in the log, and every accepted `hold` and `return_home`. Accepted route commands are not: they come every second.

What really happened in each flight is in `alarms_answers.jsonl`, so that the log itself does not give the answer away. The six rules use the Sigma format;
`test_guard.py` checks on these five flights that each one fires only where it should. No old commands are sent again in them; the rule for that fires in the month below.

`python month.py` (about a minute) makes the bigger log: November 2026, five drones, 1,000 normal and 20 attacked flights (`month.jsonl`, `month_answers.jsonl`), and
counts what the rules find ([month.md](month.md)). The setup, what is made up in it and what was corrected after the first two runs are at the top of [month.py](month.py). All SIMULATED.
The camera alarms in it are taken from the finished camera test. That test had no false camera alarm in 96 normal flights, so there is none here either; in a real month there could be some.

### The rules in a real Elastic (make_elastic_notebook.py)

`make_elastic_notebook.py` builds a notebook for Kaggle, a free online computer (what it needs is in its first lines). The notebook starts Elastic 9.5.9, loads the month and the six rules, and compares Elastic's alerts with ours.
The rules go through the official Sigma converter, and its output is used unchanged. The pass mark was written before the run: exactly the same alerts, with the same rule, time, drone and flight.

**Result on 27 December 2026: passed, 57 of 57, in both runs.**

| Rule | Ours | Elastic |
|---|---|---|
| Drone Does Not Fly as Its Commands Say | 6 | 6 |
| Drone GPS Position Does Not Match the Ground Below | 5 | 5 |
| Drone Command Without a Valid Signature | 18 | 18 |
| Drone Link Lost and Then GPS Position Wrong | 3 | 3 |
| Correctly Signed Drone Command That Should Not Be Sent | 7 | 7 |
| Old Drone Command Sent Again | 18 | 18 |

The raw files are in [elastic](elastic): the result, all alerts as Elastic wrote them, and the converted rules.
The alerts file has 63 lines: the 57 alerts, and 6 helper entries that Elastic keeps for the rule that links two events.
After that run I added one message to the rule for misused keys: a command that a later one overtook (`out of order`). It does not occur in the month, so our own count is still 57.
The new version of that rule has not run in Elastic yet.

This shows that the rules work the same way in a real tool. It says nothing about real attacks: the flights are simulated.

`kibana_dashboard.json` describes three graphs for Elastic's web page (Kibana): alerts per day by rule, alerts per drone, and flights with an alarm by the check that raised it.

![The three graphs in Kibana for the simulated month: alerts per day by rule, alerts per drone, and flights with an alarm by check](../docs/elastic_graphs.png)

*The simulated month in Kibana. 50 of the 53 flights with a lost link were not attacked, so no rule fires on a lost link alone.*

**Corrected after the first run:** two graphs left out the three alerts that link two events. Elastic dates such an alert with the moment it was found, not with the flight, so it fell outside November.
I changed the filter and ran everything again the same day. The graphs now show all 57 alerts, and the notebook checks that by itself.

## Dashboard (dashboard.py)
Open `dashboard.html` with a double-click: one file, no server, no internet. It replays one simulated delivery in five situations (normal, stolen key,
hidden drift, hidden drift with forged commands and a link cut, link cut and then faked GPS), each with and without the guard. The flight was first picked by a rule (the one with
the middle detection delay) and is kept since then, so that the saved photos still fit. To rebuild it, install `../requirements-camera.txt`, put `config.json` and `model.safetensors` from
[facebook/dinov2-small](https://huggingface.co/facebook/dinov2-small) in `../data/models/dinov2-small/`, and run `python dashboard.py [seed]` (about 5 min, most of it the camera check);
the page layout is in `dashboard_template.html`. All SIMULATED.

The map background is a real aerial photo (`aerial.jpg`, ©swisstopo, keep that credit visible). We chose the place, and the simulator
knows no buildings, trees or hills. The build downloads it only if the file is missing (about 3 MB); the page itself never needs internet.

The camera check (`../camera`) runs in all five situations; the faked-GPS scene also shows the pictures it compared. It compares the ground in the newest photo with one from 2020 or earlier (`../data/camera/demo_*.jpg`,
about 6.5 MB, downloaded once). How it was tested: `../camera/PROTOCOL.md`, `../camera/results.md` and, for the way home, `../camera/fly_home.md`.

## Four-run demo (layers.py)
Run `python layers.py [seed]` after `experiment.py [seed]`. It shows which protection layer stops which attack, with the
hold / return-home playbook in the loop and a link cut. Output: layers*.md. All SIMULATED.
Assumes that a drone with tampered autopilot settings still flies home when the guard orders it. With real PX4 that was not so, see above. Added after the first results were seen; detectors not retuned.
Since 27 December 2026 the guard's drift check is the fixed 5 m rule from `experiment.py`. The learned monitor it replaced is still in the table, for comparison.
