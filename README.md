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

**False alarms:** the guard stopped 2 of 1,000 normal flights in a simulated month, both because the GPS receiver failed. The camera check did not run on the other 998. Its own test had none in 96 normal flights, so its true rate could be up to about 3%.

Sources: [gate.md](droneguard/gate.md), [layers.md](droneguard/layers.md), [camera/results.md](camera/results.md), [month.md](droneguard/month.md).

## Detection rules and alerts

The guard writes a log, [built like a real PX4 drone log](droneguard/README.md#alarm-log-and-rules-alarmsjsonl-rules), and [six Sigma rules](droneguard/rules) read it. One [links two events](droneguard/rules/link_cut_then_faked_gps.yml): the radio link is lost, and then the GPS is wrong on the same flight.

On a simulated month of 1,000 normal and 20 attacked flights the rules raised **57 alerts, 37 right and 20 false**. Every attack had at least one right alert. I made up how often faults and mistakes happen, so this is an exercise and not a forecast: [month.md](droneguard/month.md).

I then ran the rules in Elastic 9.5.9, a log tool that security teams use. It raised the same 57 alerts: [details](droneguard/README.md#the-rules-in-a-real-elastic-make_elastic_notebookpy).

![Elastic's alerts page after the run: 57 alerts, 3 of them critical, 12 high and 42 medium](docs/elastic_alerts.png)

*The times are when Elastic found the alerts, not when the drones flew.*

## Tested on real drone software

I put a version of the guard between the radio and PX4 1.18.0, running in PX4's own simulator. The table counts deliveries, on 3 routes each.

| What happens | No protection | PX4's own signing | DroneGuard |
|---|---|---|---|
| No attack, or only the link is cut | 6 of 6 | 6 of 6 | 6 of 6 |
| No key: orders the drone elsewhere | 0 of 3 | **3 of 3** | **3 of 3** |
| Stolen key: orders the drone elsewhere, or changes its settings | 0 of 6 | 0 of 6 | **6 of 6** |
| Settings changed before take-off, link cut | 0 of 3 | 0 of 3 | **all 3 stayed on the ground** |
| Settings changed after the guard's check, link cut | not flown | not flown | **all 3 flew home** |

So few flights show that it works, not how often. PX4's [own signing](https://mavlink.io/en/guide/message_signing.html) cannot be switched on together with this guard yet, because the guard does not sign its own orders. [All flights](droneguard/px4_flights.md).

## Tested on real drone footage

I ran the camera check on 12 recorded flights of a real drone at two places in Hong Kong, and shifted the recorded GPS position to imitate the attack.

| GPS slides away by | Camera check (AI) | Edge matching, without AI |
|---|---|---|
| 1 m/s | **576 of 576 caught** | 355 of 576 |
| 2 m/s | **437 of 576 caught** | 30 of 576 |

Neither had a false alarm. Many attacks share the same photos, so these are counts, not catch rates for other places. [Rules, written before the test](camera/REAL_FLIGHT.md), and [results](camera/results_real_flight.md).

## Mistakes I fixed

- **My simulator was wrong about wind.** It blew drones about 7 m off their route, while real ones typically stay within 1 m. I corrected it, [checked it against 32 real flights](droneguard/autopilot.md) and ran every simulator test again. Then a plain 5 m limit caught nearly as much drift as my AI model and stopped no normal flight. The model stopped 9-16% of them, because I had set its limit to allow about 10%. So I took the model out.
- **The guard's "hold" never worked.** My report said "holds position", but PX4 had refused the order: I had checked that it arrived, not what PX4 answered. Two more mistakes are in the [PX4 results](droneguard/px4_flights.md).

I also tried AI for watching the drone's programs, choosing a landing spot and [matching single photos to a map](visloc/results.md). None passed the mark I had set before the test.

## Try it

Made with Python 3.14:

```
pip install -r requirements.txt
cd droneguard
python -m unittest -v      # a few seconds
python gate.py             # attacks 225 simulated flights, a few minutes
```

Read first: [gate.py](droneguard/gate.py) decides which commands the drone obeys, [investigate.py](droneguard/investigate.py) turns alarms into a likely cause, and [px4_guard.py](droneguard/px4_guard.py) is the guard for PX4. The rest is in [droneguard/README.md](droneguard/README.md).

## How it was made

Claude Code, an AI coding tool, wrote most of the code. I chose what to build and test, and I questioned the results: when I asked whether the simulated wind was realistic, it turned out that [my simulator was wrong](#mistakes-i-fixed).

## Limits

- **It has never run on a flying drone**, and my own simulator is simple.
- **Drift under 5 m is not noticed**, by design. In much stronger wind the limit also stopped 3-9% of normal flights.
- **The camera check needs a stored map and something to see.** Night, fog, snow and mountains were not tested.
- **Flying home without GPS is not exact.** In the simulator 77 of 92 drones landed within 10 minutes, and the worst ended 139 m from home.
- **Nobody who knows how it works has tried to fool it.** What a stolen key can still do, and other gaps: [threat model](THREAT_MODEL.md#what-is-not-covered).

## Credits and licence

My code and texts are under the [MIT licence](LICENSE). The aerial photos, also those inside the dashboard and its screenshot, stay ©swisstopo.

[PX4](https://px4.io) (BSD licence) and [pymavlink](https://github.com/ArduPilot/pymavlink) (LGPL) are used unchanged and are not included here. The camera check uses [DINOv2-small](https://huggingface.co/facebook/dinov2-small) from Meta (Apache 2.0), unchanged. Real drone footage: [MARS-LVIG dataset](https://mars.hku.hk/dataset.html), University of Hong Kong (CC BY-NC-SA 4.0, academic use only; not included here). Its map: Aerial Photograph from Lands Department, Hong Kong, through the CSDI Portal. Related research is in [RELATED_WORK.md](RELATED_WORK.md).
