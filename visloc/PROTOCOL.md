# Camera witness test: protocol

Written 22 Dec 2026, **before comparing any claimed positions on real photos**.

**Question.** When the drone's claimed position is false, does an AI image model notice more often than non-AI matching?

**Data.** Real drone photos and satellite maps from UAV-VisLoc (Zenodo 19603534): flights 01, 05, 06, 10. Flight 06 only
where the dataset lists map coordinates. False positions are created by us, on recorded data only.
From each flight, 8 runs of 5 photos in a row, evenly spaced, at least 90 m inside the map: up to 160 photos.

**Seen before writing this.** By eye, at true positions: 2 photos each from flights 05 and 10, and 6 from flight 06.
SIFT was tried on about 125 photos of 05 and 10 at true positions and gave no confident match. The edge matcher and the AI
had not been run on any real photo.

**Claims.** Each photo: its true position, and false positions 25, 50, 100 and 200 m away to the north, east, south and
west (skipped if outside the map).

**Methods.** The photo is compared with the map within 250 m of the claim. Score: best fit within 20 m of the claim minus
the best fit elsewhere. A low score raises an alarm. Nothing is trained or tuned on flight data.
- SIFT: matching points, counted by where they place the photo.
- **Edges**: edge directions (`edges.py`, standard settings).
- **AI**: DINOv2-small features, unchanged from the public model.
Edges and AI share the same search (`search.py`): photo width 100-294 m, turns of -6 to +6 degrees. Edges use 8% scale
steps and the AI 16%, because one AI feature covers 8.4 m.

**Primary metric.** Share of 100 m false claims that raise an alarm, single photos, each method at no more than 10% false
alarms on true claims. Flights count equally.
**Pass mark.** AI minus the better of SIFT and edges is at least +10 points, and the 95% bootstrap interval over runs is
above 0. Otherwise the AI fails.
**Secondary.** Other distances, each flight alone, the average score of 5 photos in a row, and false alarms when the
threshold comes from the other three flights.

**Limits known in advance.** Four flights only, taken from high up. The stated photo positions may be off by some tens of
metres, so 25 m may be impossible for every method.

**Rule.** Run once. Only real bugs get fixed, and each is listed here with the result before and after.

## Fixes after a code review, before any real photo was compared
Checked on generated images only (`unit_check.py`, not in this repository), no flight data used.
1. Edges no stronger than camera noise are now faded out. Before, noise of half a grey level on flat ground became a
   full-strength edge pattern, which would have handicapped the non-AI opponent. Assumed noise: 2 grey levels per original
   pixel, 1 after shrinking. A first try used 2 after shrinking; it also faded real edges, so it was corrected.
2. A blank photo now gives "not sure" for every method. "Not sure" raises no alarm, so on a false claim it counts as missed.
3. A shift of up to 1.2 m in `edges.similarity` was removed (the real test uses `search.py`, which did not have it).
4. Results record the best rival position and the software versions.

## Details fixed before looking at any real score
Written while the SIFT part was running, with no score opened. Scripts: `run_test.py` (scores), `analyse.py` (pass or fail); neither is in this repository.
- Flight 01 was also checked by eye before the test: 6 photos at their true positions, all matching the map.
- SIFT: ratio 0.8. Each match votes for the photo's centre, with the same width range (20% slack) and turns up to 15
  degrees. Fit = most votes within 10 m of each other. SIFT reads the map at 0.3 m per pixel, the other two at 0.6 m.
- SIFT scores are whole numbers, so many can tie. Ties raise no alarm, so its false alarms can end up below 10%.
- Rehearsal used a made-up flight only: 10 photos for SIFT and edges, 5 for the AI. The longer AI check on artificial
  scenes was stopped unfinished because it was too slow, so the AI has had less checking than the edges.
- The scoring script was tested on made-up scores with a known answer.

## Changes after the first run
None.
