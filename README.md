# DroneGuard

DroneGuard protects a delivery drone against forged commands, stolen keys and faked GPS. It has a [threat model](THREAT_MODEL.md), a signature check for commands, and six [detection rules](#detection-rules-and-alerts) that I ran in Elastic.

- **Stolen key:** in 6 simulated flights with [PX4](#tested-on-real-drone-software), the flight software of many real drones, PX4's own signing obeyed the attacker every time. DroneGuard refused every time.
- **Faked GPS:** on [12 recorded flights of a real drone](#tested-on-real-drone-footage), the camera check noticed all 576 attacks I added at 1 m/s and 437 of 576 at 2 m/s, with no false alarms.

All checks are made to run on the drone itself, so they do not need the radio link. I added every attack myself. I did not fly or attack a real drone.

![Dashboard at the end of a simulated flight with a faked GPS: the guarded drone is home, the unguarded one is 73 m off its route](docs/dashboard.png)

*A simulated flight with a faked GPS. With the guard (blue) the drone lands 17 m from home. Without it (orange) it ends 73 m off its route, while the GPS says it has arrived.*

**See it yourself:** download [dashboard.html](droneguard/dashboard.html) and open it. It is one file and needs no internet.

## What it stops

| Attack | What catches it | Result in the simulator |
|---|---|---|
| Forged commands, no key | Signature check (HMAC-SHA256) | All refused |
| Old commands sent again | Time and order check | All refused |
| Stolen key, changes a setting | List of allowed commands | Refused |
| Stolen key, slowly moves the route | Are the commands on the approved route? | Caught in all 225 flights, after 7-8 s |
| Drone drifts while its commands look right | More than 5 m off the route | Caught in all 225 flights, after about 30 s |
| Wind correction turned backwards | The same 5 m limit | Caught in 88-96% of flights |
| GPS position faked, sliding 1 m further every second | Camera compares the ground with a stored map (AI) | Caught in 92 of 96 flights, typically when it is 45 m wrong; in none without the camera |

**False alarms:** in a simulated month the guard stopped 2 of 1,000 normal flights, both because the GPS receiver failed. The camera check did not run on the other 998. It had no false alarm on 96 normal flights of its own test, so its true rate could be up to about 3%.

The [threat model](THREAT_MODEL.md) says who the attackers are, what is trusted and what is not covered. Sources: [gate.md](droneguard/gate.md), [layers.md](droneguard/layers.md), [camera/results.md](camera/results.md), [month.md](droneguard/month.md).

## Detection rules and alerts

The guard writes a log, [built like a real PX4 drone log](droneguard/README.md#alarm-log-and-rules-alarmsjsonl-rules). [Six rules](droneguard/rules) in Sigma format read it. One [links two events](droneguard/rules/link_cut_then_faked_gps.yml): the radio link is lost, and then the GPS is wrong on the same flight.

I ran them on a simulated month of 1,000 normal and 20 attacked flights. They raised **57 alerts, 37 right and 20 false**, and every attack had at least one right alert. The false ones come from a wrong clock, an old key, an operator's mistake or a broken GPS receiver. I made up how often these happen, so this is an exercise and not a forecast: [month.md](droneguard/month.md).

Then I loaded the month and the rules into Elastic 9.5.9, a log tool that security teams use. The official Sigma converter translated the rules, and I changed nothing by hand. Elastic raised the same 57 alerts: [details](droneguard/README.md#the-rules-in-a-real-elastic-make_elastic_notebookpy).

![Elastic's alerts page after the run: 57 alerts, 3 of them critical, 12 high and 42 medium](docs/elastic_alerts.png)

*The times are when Elastic found the alerts, not when the drones flew.*

## Try it

Made with Python 3.14:

```
pip install -r requirements.txt
cd droneguard
python -m unittest -v      # a few seconds
python gate.py             # attacks 225 simulated flights, a few minutes
```

| Read first | What it does |
|---|---|
| [gate.py](droneguard/gate.py) | Decides which commands the drone obeys |
| [investigate.py](droneguard/investigate.py) | Turns alarms into a likely cause, a timeline and log lines |
| [px4_guard.py](droneguard/px4_guard.py) | The guard for real PX4 software |

The other scripts are in [droneguard/README.md](droneguard/README.md). You can [recount the camera results](data/camera/README.md) without photos or a graphics card.

## Tested on real drone software

I put a version of the guard between the radio and PX4 1.18.0, the flight code of many real drones, running in PX4's own simulator. Each situation was flown on 3 routes, in 3, 5 and 8 m/s of wind.

| What happens | No protection | PX4's own signing | DroneGuard |
|---|---|---|---|
| No attack, or only the link is cut | 6 of 6 delivered | 6 of 6 delivered | 6 of 6 delivered |
| No key: orders the drone elsewhere | 0 of 3 | **3 of 3** | **3 of 3** |
| Stolen key: orders the drone elsewhere | 0 of 3 | 0 of 3 | **3 of 3** |
| Stolen key: changes settings in flight | 0 of 3 | 0 of 3 | **3 of 3** |
| Settings changed before take-off, link cut | 0 of 3 | 0 of 3 | **all 3 stayed on the ground** |
| Settings changed after the guard's check, link cut | not flown | not flown | **all 3 flew home** |

On a real drone, use PX4's [MAVLink 2 signing](https://mavlink.io/en/guide/message_signing.html). It cannot stop someone who has the key, so the guard also has a short list of allowed commands.

**Real PX4 proved my simulator wrong.** I had assumed that a drone with changed settings still flies home when the guard orders it. PX4 answered "accepted" and drifted on. Now the guard compares PX4's settings with an approved copy before take-off, and in the air it first puts the approved ones back.

**Earlier versions of the guard had three mistakes.** One took the owner's own order to fly home for an attack. One lost PX4's answer, did not repair the settings, and the drone drifted 375 m away. And PX4 had ignored the guard's "hold" all along, while my report said "holds position": I had checked that the order arrived, not what PX4 answered. I corrected each cause and flew every flight behind the guard again. The tests now check PX4's answers too; the guard itself does not yet.

Three flights for each case show that it works, not how often. The check only says no, it does not lock the motors. A change made after it is noticed only once the drone is off its route, up to 26 m in these flights. The camera check did not run here. [Results](droneguard/px4_flights.md), [how it was flown](droneguard/px4_flights.py).

## Tested on real drone footage

I ran the camera check on 12 recorded flights of a real drone at two places in Hong Kong, and shifted the recorded GPS position to imitate the attack. It caught all 576 attacks at 1 m/s and 437 of 576 at 2 m/s, with no false alarms. Simple edge matching, without AI, caught 355 and 30.

These are counts, not catch rates for other places: many attacks share the same photos. [Rules, written before the test](camera/REAL_FLIGHT.md), and [results](camera/results_real_flight.md).

## A mistake I found and fixed

An earlier version stopped 13% of normal flights. The main fault was in my simulator: wind pushed the drone about 7 m off its route, while real drones typically stay within 1 m. I rewrote the simulated autopilot to work like PX4, [checked it against 32 real flights](droneguard/autopilot.md) and ran every simulator test again.

With a realistic drone, a plain 5 m limit caught nearly as much as the AI model I had used for drift, without its false alarms. So I took the model out. The camera check is now the only part that uses AI.

## What did not work

I also tried AI for watching the drone's programs, for choosing a safe landing spot and for [matching single photos to a map](visloc/results.md). None of them passed the mark I had set before the test.

## How it was made

Claude Code, an AI coding tool, wrote most of the code. I chose what to build and test, and I questioned the results: when I asked whether the simulated wind was realistic, it turned out that [my simulator was wrong](#a-mistake-i-found-and-fixed).

## Limits

- **It has never run on a flying drone.** A recording can show that an attack is noticed, not that the drone gets home.
- **My simulator is simple.** The drone moves in 2D, and a cut link is only a line in the log.
- **Drift under 5 m is not noticed**, by design. In much stronger wind the limit also stopped 3-9% of normal flights.
- **The camera check needs a stored map and something to see.** Night, fog, snow and mountains were not tested, and it misses many attacks at 2 m/s.
- **Flying home without GPS is not exact.** In the simulator 77 of 92 drones landed within 10 minutes, and the worst ended 139 m from home.
- **Nobody who knows how it works has tried to fool it.**

What a stolen key can still do, and other gaps: [threat model](THREAT_MODEL.md#what-is-not-covered).

## Credits and licence

My code and texts are under the [MIT licence](LICENSE). The aerial photos, also those inside the dashboard and its screenshot, stay ©swisstopo.

[PX4](https://px4.io) (BSD licence) and [pymavlink](https://github.com/ArduPilot/pymavlink) (LGPL) are used unchanged and are not included here. The camera check uses [DINOv2-small](https://huggingface.co/facebook/dinov2-small) from Meta (Apache 2.0), unchanged. Real drone footage: [MARS-LVIG dataset](https://mars.hku.hk/dataset.html), University of Hong Kong (CC BY-NC-SA 4.0, academic use only; not included here). Its map: Aerial Photograph from Lands Department, Hong Kong, through the CSDI Portal. Related research is in [RELATED_WORK.md](RELATED_WORK.md).
