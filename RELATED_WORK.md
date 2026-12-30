# Related work

## Link cut, then faked GPS: is it a real attack?

Collected 23 Dec 2026. **Short answer:** researchers describe it, and each half has happened or been tested on real civilian drones. We found **no confirmed
case** of both together against a civilian drone.

| Source | What it says about the two steps | Kind of evidence |
|---|---|---|
| [Nassi and others](https://arxiv.org/pdf/1903.05155), Ben-Gurion University and Fujitsu, 2019, section VII-B | Names "a hybrid GPS spoofing and FPV jamming attack": the operator can no longer steer, and the drone cannot fly home by itself. Getting it home safely is listed as an open problem | Described, not tested |
| [Noh and others, "Tractor Beam"](https://syssec.kaist.ac.kr/pub/2019/noh_tops2019.pdf), KAIST, 2019, section 4 | Assumes in this order: the remote control is blocked, the drone flies on by GPS, then its GPS is faked. Meant for removing intruding drones | GPS faking tested on four consumer drones, in the field and in simulation. The paper does not report blocking the remote control in those tests |
| [Humphreys, statement to the US Congress](https://radionavlab.ae.utexas.edu/images/stories/files/papers/Testimony-Humphreys.pdf), 2012 | Only the second step: faked GPS sent a civilian drone into a dive. A safety pilot took over at about 10 feet (3 m) | Real field test. With the link cut, no pilot could have stepped in (our conclusion) |
| [US military drone captured by Iran](https://www.gpsworld.com/drone-hack/), 2011 | Exactly these two steps, in this order | **Only a claim** by an unnamed Iranian engineer. News reports quote US officials denying it, and the authors of the linked article call it "highly questionable" |
| [UK accident investigators](https://www.gov.uk/government/publications/aaib-record-only-uas-investigations-reviewed-december-2022-january-2023/aaib-record-only-uas-investigations-reviewed-december-2022-january-2023), January 2023 | Only the first step: a DJI drone lost its control link. No attack and no GPS problem mentioned | Real incident |
| [University of Texas](https://radionavlab.ae.utexas.edu/israels-gps-spoofing-disrupting-all-gps-dependent-operations/), July 2024 | Only the second step: faked GPS around Israel disturbed planes, ships and civilians. The stated purpose was to deter attacks | Real, over a wide area |

**Checked how:** the first three were read in their own text. The 2011 case was read in the linked article and on Wikipedia; the original newspaper report could not be opened.

**Not read, so do not quote:** a Portuguese thesis on stopping drones, by the author of the 2024 study "Jamming and Spoofing Techniques for Drone Neutralization".

### Did anyone test both steps together?
**No, not that we found.** The closest is [Rozenbeek's master's thesis](https://www.diva-portal.org/smash/get/diva2:1460807/FULLTEXT01.pdf) (KTH Stockholm, 2020). We read its sections on both steps, the results and the conclusion. It set out to study radio blocking together
with GPS faking, and says no earlier work had considered that combination (section 1.4). What it did:

| Test in the thesis | Result |
|---|---|
| Only the link lost | Drones flown by hand stop, wait and fly home. Drones on a pre-programmed route can keep flying without the link (conclusion) |
| Only GPS faked, indoors on a bench | Worked on all six drones tested |
| Only GPS faked, outdoors in flight | **Failed on all six:** none accepted the fake signal within 10-15 minutes |
| Link lost **and GPS blocked** (blocked, not faked) | Almost all landed by themselves at once; a self-built drone crashed. The link loss was imitated by putting the remote control in a metal box |

**What this means for the simulated flight:**
- **The order works for a delivery drone**, because it flies a pre-programmed route and can go on without the link. Our simulated drone does the same.
- **A crude attack would not look like our flight.** If the GPS signal is noticeably disturbed first, most of these drones simply land. Our flight assumes a careful attack, where
  the false position starts at the true one and then slides away. The thesis says that for drones that fly home when the link is lost, GPS would have to be taken over **before** the link is cut (section 7.6).
- **It is hard to do outdoors.** The thesis failed; KAIST (2019) and the University of Texas (2012) did it in field tests.

### The closest work to ours
[Siotia, Shankar and Nair, "A real-time, lightweight onboard security framework for UAVs"](https://www.sciencedirect.com/science/article/pii/S2590123026029555), Results in Engineering, July 2026. We read its sections on the attack, detection, results and limits.

| | Their paper | DroneGuard |
|---|---|---|
| Tested on | **A real drone**, 10 short flights | Our simulator, with real aerial photos; the camera check also on 12 recorded real flights; the command and route checks also with real PX4 software in its own simulator (27 flights with the guard) |
| Commands | Password check on commands such as return home and land | Signature, freshness and allowed commands, then the approved route |
| How faked GPS is noticed | A rule: GPS jumps further than the drone can have flown | AI camera check: the ground does not match the map |
| **Slow GPS faking** | **May be missed; the authors say so themselves** (discussion) | The case we test: 92 of 96 simulated flights caught at 1 m/s |
| Way home | Replays its recorded movement backwards | Reads no GPS; compares photos with each other and with the map |
| Distance from home after the attack | 6.2 m on average, 122 m without protection | 17 m in the demo flight; at 1 m/s, 83 of 92 flights within 25 m, 15 of them still in the air |
| Link cut | Not tested | In our simulator only an event in the log. In the PX4 flights (simulated too) the owner's messages really stop, and the guard notices after 10 s |
| GPS faking | False numbers put into the software, no radio signal | The same, in simulation |

The distances cannot be compared: other flights, other attacks, and theirs were real. They warn that their way home gets less exact on longer flights.
**We did not test our camera check against a check that uses motion sensors.**

**Can say:** "Researchers have described this attack." **Cannot say:** "This has happened to a civilian drone", "we are the first to defend against it", or "both steps
have been tested together".
