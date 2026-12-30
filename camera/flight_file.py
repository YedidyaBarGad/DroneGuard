"""Reads single moments of a recorded real flight (ROS bag) from the web, without downloading the whole file (8 to 19 GB).

The flights are from the MARS-LVIG dataset, University of Hong Kong, https://mars.hku.hk/dataset.html (CC BY-NC-SA 4.0, academic use only).
"""
import hashlib, os, pathlib, struct, time, urllib.error, urllib.request
import numpy as np
CACHE = pathlib.Path(__file__).resolve().parent.parent / 'data/camera/real'
PHOTO, TRUTH, GPS, TILT = '/left_camera/image/compressed', *('/dji_osdk_ros/' + x for x in ('rtk_position', 'gps_position', 'attitude'))
u32 = lambda b, p=0: struct.unpack_from('<I', b, p)[0]


def web(url, start=None, end=None):
    """The bytes start to end of a web file, or all of it. Kept on disk, so a second run does not ask again."""
    f = CACHE / hashlib.sha256(f'{url} {start} {end}'.encode()).hexdigest()[:20]
    if f.exists(): return f.read_bytes()
    for wait in (1, 3, 9, 27, None):
        try:
            r = urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'} | ({} if start is None else {'Range': f'bytes={start}-{end}'})), timeout=60)
            b = r.read()
            if start is None or (r.status == 206 and len(b) == end - start + 1): break
            why = f'the file server answered {r.status} with {len(b)} bytes'          # such as a page saying that too many people opened the file
        except (urllib.error.URLError, OSError) as e: why = str(e)
        if wait is None: raise SystemExit(f'Could not read the file ({why}). Try again later.')
        time.sleep(wait)
    CACHE.mkdir(parents=True, exist_ok=True); part = f.with_suffix(f'.{os.getpid()}.part'); part.write_bytes(b); part.replace(f)
    return b


def fields(b, p, end):
    out = {}
    while p < end: n = u32(b, p); k, _, v = b[p + 4:p + 4 + n].partition(b'='); out[k.decode()] = v; p += 4 + n
    return out


def records(b, p=0):
    """The records of a bag from position p: (header fields, start and end of the data)."""
    while p < len(b):
        a = p + 4 + u32(b, p); end = a + 4 + u32(b, a); yield fields(b, p + 4, a), a + 4, end; p = end


class Flight:
    def __init__(s, file, size):
        s.url = f'https://drive.usercontent.google.com/download?id={file}&export=download&confirm=t'; head = web(s.url, 0, 4999); assert head[:13] == b'#ROSBAG V2.0\n', 'this is not the flight file'
        index = struct.unpack('<Q', next(records(head, 13))[0]['index_pos'])[0]; b = web(s.url, index, size - 1); s.topic, parts = {}, []
        for h, a, end in records(b):
            if h['op'] == b'\7': s.topic[u32(h['conn'])] = h['topic'].decode()
            else: parts.append((*struct.unpack('<Q', h['chunk_pos']), np.dot(struct.unpack('<II', h['start_time']), (1, 1e-9)), {u32(b, p) for p in range(a, end, 8)}))
        s.start = parts[0][1]; s.length = parts[-1][1] - s.start
        s.parts = [(p, q[0] - 1, t - s.start, {s.topic[c] for c in has}) for (p, t, has), q in zip(parts, parts[1:] + [(index,)])]
    def at(s, t):
        """The photo nearest to second t, and what the drone measured at that moment. In some files the two are saved in different parts of the file.
        Times are when a message was saved: the camera's own clock is off by up to 3 s."""
        near = lambda has, t: min((p for p in s.parts if has <= p[3]), key=lambda p: abs(p[2] - t)); rest = {TRUTH, GPS, TILT}; use = [near(rest | {PHOTO}, t)]; got = {}
        if abs(use[0][2] - t) > 1: photo = near({PHOTO}, t); use = [photo, near(rest, photo[2])]
        assert abs(use[0][2] - t) < 1 and abs(use[-1][2] - use[0][2]) < 1, f'no photo with a position near second {t}'
        for a, end, *_ in use:
            b = web(s.url, a, end); h, a, end = next(records(b)); assert h['compression'] == b'none'; b = b[a:end]
            for h, p, q in records(b):
                if h['op'] == b'\2': got[s.topic[u32(h['conn'])]] = b[p:q], np.dot(struct.unpack('<II', h['time']), (1, 1e-9)) - s.start
        body = lambda k: got[k][0][16 + u32(got[k][0], 12):]                   # after the message header
        jpg = body(PHOTO); jpg = jpg[8 + u32(jpg):]
        place = lambda k: struct.unpack_from('<ddd', body(k), 3)         # latitude, longitude, height
        return dict(t=got[PHOTO][1], jpg=jpg, truth=place(TRUTH), gps=place(GPS), tilt=struct.unpack('<dddd', body(TILT)))
