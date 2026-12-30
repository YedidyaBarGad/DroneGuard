"""Does the drone get home when it ignores GPS after the camera alarm? See PROTOCOL.md. GPS sliding at 1 m/s, AI camera.
Reads the finished flights of run_test.py, which fly home this way since the third run.
Run: python camera/fly_home.py     writes fly_home.md
"""
import json, pathlib
import numpy as np
H = pathlib.Path(__file__).resolve().parent; RATE = 1.0
caught = lambda x: x['rate'] == RATE and x['t0'] <= x['camera'] <= x['guard'] and RATE * (x['camera'] - x['t0']) < 100      # 100 m, as in run_test.py

P = json.loads((H / 'places.json').read_text(encoding='utf8'))['used']
C = [x for k in range(8, 32) for x in json.loads((H.parent / f'data/camera/test/AI_{k}.json').read_text()) if caught(x)]
far = np.array([x['from_home'] for x in C]); near = (far <= 25).mean()
L = ['# Flying home without GPS', '', '**Real aerial photos (©swisstopo), simulated flights, camera view not from a drone.** Rules: PROTOCOL.md. These are the flights of the third run.', '',
     f"**{'PASS' if near >= .75 else 'FAIL'}.** {(far <= 25).sum()} of {len(C)} caught flights ({near*100:.0f}%) were within 25 m of home at the end, without using GPS after the alarm. The mark was 75%. GPS sliding at {RATE:.0f} m/s; other speeds: results.md.", '',
     f"- Distance from home at the end: median {np.median(far):.0f} m, worst {far.max():.0f} m. {sum(x['ended'] for x in C)} of {len(C)} landed within 10 minutes, {sum(x['ended'] and x['from_home'] <= 25 for x in C)} of them within 25 m.",
     '', 'Flights that ended more than 25 m from home or did not land:', '', '| Place | Flight | Really from home | Landed |', '|---|---|---|---|']
L += [f"| {P[x['place']]['name']} | {x['flight']} | {x['from_home']:.0f} m | {'yes' if x['ended'] else 'no'} |" for x in C if x['from_home'] > 25 or not x['ended']]
(H / 'fly_home.md').write_text('\n'.join(L) + '\n', encoding='utf8'); print('\n'.join(L))
