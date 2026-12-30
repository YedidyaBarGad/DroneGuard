"""python camera/test_real_flight.py: checks the arithmetic of real_flight.py on made-up data, without internet or AI."""
import struct, unittest
import flight_file, real_flight as T
from flight_file import GPS, PHOTO, TILT, TRUTH, Flight, records
from real_flight import *

GPS_CFG = json.loads((H / 'settings.json').read_text())['Edges']


def record(data, **head):
    h = b''.join(struct.pack('<I', len(k) + 1 + len(v)) + k.encode() + b'=' + v for k, v in head.items()); return struct.pack('<I', len(h)) + h + struct.pack('<I', len(data)) + data


class Perfect:
    """Stands in for the map comparison: always finds the true place, which the made-up photo carries as its text."""
    def fit(s, v, c):
        true = np.frombuffer(v.tobytes()[:16]); r, q = np.round((np.array([PX / 2 - true[1] / RES, PX / 2 + true[0] / RES]) - c) / CELL).astype(int) + K
        S = np.zeros((2 * K + 1, 2 * K + 1)); S[r, q] = 1; return S


def photos():
    out = {}
    for t in range(100, 301, 5):
        true, aim = np.array([2.0 * (t - 200), 10.0]), np.array([12.0, -9.0]); v = np.kron(np.random.default_rng(t).integers(0, 255, (5, 5, 3)), np.ones((40, 40, 1))).astype(np.uint8)      # patches: plain noise counts as an empty picture
        v.reshape(-1)[:16] = np.frombuffer((true + aim).tobytes(), np.uint8); out[t] = dict(view=v, aim=aim, seen=1.0, gps=true + 1, truth=true)
    return out


class Check(unittest.TestCase):
    def test_honest_gps_is_quiet(s): s.assertIsNone(replay(photos(), Perfect(), GPS_CFG, 300, 0, 0.0)['alarm'])

    def test_slide_is_caught(s):
        for k in range(8): r = replay(photos(), Perfect(), GPS_CFG, 120, np.pi / 4 * k, 1.0); s.assertTrue(r['caught'], r); s.assertLess(r['alarm'], 220)

    def test_false_alarm_before_the_attack_is_not_a_catch(s):
        P = photos()
        for p in P.values(): p['gps'] = p['gps'] + 60                         # GPS wrong from the first photo on
        r = replay(P, Perfect(), GPS_CFG, 180, 0, 1.0); s.assertLess(r['alarm'], 180); s.assertFalse(r['caught'])

    def test_leaning_drone_looks_to_the_side(s):
        jpg = cv2.imencode('.jpg', np.zeros((2048, 2448, 3), np.uint8))[1].tobytes(); a = np.radians(10)
        flat, up = ground(jpg, (0, 0, 0, 1), 80, T.L1)[1], ground(jpg, (0, -np.sin(a / 2), 0, np.cos(a / 2)), 80, T.L1)[1]       # drone faces east, then lifts its nose 10 degrees
        s.assertLess(np.abs(flat).max(), 4); s.assertAlmostEqual(up[0] - flat[0], 80 * np.tan(a), delta=.5); s.assertLess(abs(up[1] - flat[1]), 1)       # 4 m: the lens is not exactly centred

    def test_photo_and_position_saved_apart(s):
        topics = [PHOTO, TRUTH, GPS, TILT]; stamp = lambda t: struct.pack('<II', int(t), round(t % 1 * 1e9))
        def part(t, north, has):                                               # what a part of the file holds; the position tells the parts of the file apart
            data = {PHOTO: struct.pack('<I', 0) + struct.pack('<I', 3) + b'%03d' % t, TILT: struct.pack('<dddd', 0, 0, 0, 1)}; fix = b'\0' * 3 + struct.pack('<ddd', north, 0, 0)
            return record(b''.join(record(b'\0' * 16 + data.get(k, fix), op=b'\2', conn=struct.pack('<I', topics.index(k)), time=stamp(t)) for k in has), op=b'\5', compression=b'none')
        parts = [(50.0, 1, {PHOTO}), (50.25, 2, {TRUTH, GPS, TILT}), (90.0, 3, set(topics))]; file = {i: part(*p) for i, p in enumerate(parts)}
        F = Flight.__new__(Flight); F.url, F.start, F.topic, F.parts = '', 0, dict(enumerate(topics)), [(i, 0, t, has) for i, (t, _, has) in enumerate(parts)]
        real, flight_file.web = flight_file.web, lambda url, a, end: file[a]
        try:
            got = F.at(50.5); s.assertEqual((got['jpg'], got['truth'][0], got['t']), (b'050', 2, 50)); s.assertEqual(F.at(90)['truth'][0], 3)
            with s.assertRaises(AssertionError): F.at(70)
        finally: flight_file.web = real

    def test_reads_bag_records(s):
        one = record(b'hello', op=b'\2', conn=struct.pack('<I', 7)); got = list(records(one * 2)); s.assertEqual(len(got), 2); h, p, q = got[1]; s.assertEqual((h['op'], h['conn'][0], (one * 2)[p:q]), (b'\2', 7, b'hello'))


if __name__ == '__main__': unittest.main()
