"""python3 test.py: everything against made-up signals and flights. About half a minute. No receiver, no network."""
import cmath, concurrent.futures, io, array, json, math, os, random, sys, tempfile
import adsb, aircraft as A, beacon as B, jt65 as J, scatter as S

DAY, BEGIN = 1798200000 // 120 * 120, 0.8837


def cycle(rnd, sent, lines, lost=None):
    """The beacon at -5 dB in 500 Hz, 45.2 Hz low, and lines of (dB, Hz from it at 77.25 s, Hz/s, only with the beacon); sent: its 126 tones of JT65; lost: s
    at which 4 samples are missing."""
    n = S.CYCLE
    x, keys, ph = [complex(rnd.gauss(0, 70), rnd.gauss(0, 70)) for _ in range(n + 9)], [], 0.0
    for k in range(n):
        t, f = k / B.RATE, None
        i = int((t - BEGIN) / J.SYMBOL) if t >= BEGIN else -1
        if 0 <= i < 126:
            f = B.TONE + sent[i] * J.TONE
        elif 64 < t < 90 or 103 < t:
            f = 0.0
        ph += 2 * math.pi * (f or 0) / B.RATE
        keys.append(None if f is None else cmath.exp(1j * ph))
    for db, hz, slope, keyed in [(-5, 0, 0, True)] + lines:
        a = math.sqrt(9800 * 500 / B.RATE * 10 ** (db / 10))
        for k, c in enumerate(keys):
            if c or not keyed:
                t = k / B.RATE - 77.25
                x[k] += a * (c if keyed else 1) * cmath.exp(2j * math.pi * ((hz - 45.2) * t + slope / 2 * t * t))
    if lost:
        del x[int(lost * B.RATE):int(lost * B.RATE) + 4]
    return x[:n]


def message(rnd):
    return J.tones([rnd.randrange(64) for _ in range(12)])


def false_ones():
    """What is no aircraft: the beacon alone, a whistle, hum on both sides, a line that rises, noise."""
    rnd = random.Random(8)
    sent, bad = message(rnd), []
    for what, lines in (("alone", []), ("whistle", [(-15, 60, 0, False)]), ("hum", [(-15, 50, 0, True), (-15, -50, 0, True)]), ("rising", [(-14, -90, 0.6, True)])):
        m, _, got = S.Scatter().look(cycle(rnd, sent, lines), DAY)
        if not m[2] or abs(m[1] + 45.2) > 1 or got:
            bad.append("%s: %s %s" % (what, m, got))
    m, _, got = S.Scatter().look([complex(rnd.gauss(0, 70), rnd.gauss(0, 70)) for _ in range(S.CYCLE)], DAY)
    return bad + (["noise: %s %s" % (m, got)] if m[2] or got else [])


def followed():
    """One aircraft in two cycles keeps its number, also through the beacon's JT65."""
    rnd = random.Random(21)
    s, sent, all = S.Scatter(), message(rnd), []
    for i in range(2):
        all += s.look(cycle(rnd, sent, [(-18, 14 - 0.3 * 120 * i, -0.3, True)]), DAY + 120 * i)[2]
    far = [e for e in all if abs(e["doppler"] - (14 - 0.3 * (e["t"] - DAY - 77.25))) > 1.6 or abs(e["drift"] + 0.3) > 0.15 or abs(e["db"] + 13) > 3]
    return ["%s" % all] if far or len(all) < 6 or {e["n"] for e in all} != {1} else []


def spoiled():
    """Lost samples, or another message than the known one, give no false aircraft."""
    rnd, bad = random.Random(5), []
    sent, other = message(rnd), message(rnd)
    for what, x, tones in (("lost", cycle(rnd, sent, [(-18, 14, -0.3, True)], 40), sent), ("another", cycle(rnd, sent, [(-18, 14, -0.3, True)]), other)):
        got = A.echoes(x, -45.2, None, tones)
        if not got or any(abs(e["doppler"] - (14 - 0.3 * (e["at"] - 77.25))) > 1.6 for e in got):
            bad.append("%s: %s" % (what, got))
    return bad


def flights():
    """The Doppler shift against the change of the whole way, on a round earth; the right flight of three, none if none or two fit; a receiver whose
    clock is wrong, and is put right."""
    bad, here, t0, R0 = [], (53.0, -7.0, 110), 1.8e9, 6371000.0

    def at(a, o, z):
        a, o = math.radians(a), math.radians(o)
        return (R0 + z) * math.cos(a) * math.cos(o), (R0 + z) * math.cos(a) * math.sin(o), (R0 + z) * math.sin(a)

    def way(p):
        p = at(p["lat"], p["lon"], p["alt_geom"] * 0.3048)
        return math.dist(p, at(*here)) + math.dist(p, at(*adsb.BEACON))

    def plane(t, name, lat, lon, gs, track, up, feet):
        d = gs * 0.514444 * t / R0
        return {"hex": name.lower(), "flight": name + "  ", "lat": lat + math.degrees(d * math.cos(math.radians(track))), "lon": lon + math.degrees(d * math.sin(math.radians(track)) / math.cos(math.radians(lat))),
                "alt_geom": feet + up * t / 60, "gs": gs, "track": track, "baro_rate": up, "seen_pos": 1.5}
    all = [("AAA1", 53.55, -7.1, 420, 115, 1500, 14000), ("BBB2", 53.9, -6.2, 450, 280, 0, 36000), ("CCC3", 53.2, -7.4, 300, 60, -900, 9000)]
    where = {"url": "", "lat": here[0], "lon": here[1], "height": here[2]}
    f, junk = adsb.Flights(where), [{"hex": "dead"}, {"hex": "x", "lat": 53, "lon": -7, "alt_baro": "ground", "gs": 3, "track": 0, "seen_pos": 1}]
    for t in range(0, 121, 5):
        f.add({"now": t0 - 1771 + t, "aircraft": [plane(t - 1.5, *a) for a in all] + junk}, t0 + t)
    seen = {e[4]: e for e in f.expected(t0 + 60)}
    for a in all:
        hz = -(way(plane(60.1, *a)) - way(plane(59.9, *a))) / 0.2 / adsb.WAVE
        e = seen.get(a[0])
        if not e or abs(e[0] - hz) > 2 or (f.find(t0 + 60, e[0] + 1.5, e[1] + 0.05) or {}).get("flight") != a[0]:        # the true earth is not round
            bad.append("%s: %.1f Hz, not %s" % (a[0], hz, e))
    e = seen.get("AAA1", (0,) * 5)
    if len(seen) != 3 or f.find(t0 + 60, e[0] + 9, e[1]) or f.find(t0 + 60, e[0], e[1] + 0.5) or f.find(t0 + 400, e[0], e[1]):
        bad.append("one that is not there")
    twin = adsb.Flights(where)
    for t in range(0, 121, 5):
        twin.add({"now": t0 + t, "aircraft": [plane(t - 1.5, *all[0]), dict(plane(t - 1.5, *all[0]), hex="z", flight="ZZZ9")]}, t0 + t)
    if twin.find(t0 + 60, e[0], e[1]):
        bad.append("two that fit")
    for t in range(125, 246, 5):
        f.add({"now": t0 + t, "aircraft": [plane(t - 1.5, *a) for a in all]}, t0 + t)
    if len(f.expected(t0 + 180)) != 3:
        bad.append("after its clock was put right")
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "station.json")
        if adsb.station(p):
            bad.append("no file")
        for s, want in ((dict(url="http://x/", lat=1, lon=2), dict(url="http://x", lat=1, lon=2, height=100)), (dict(url="http://x", lat=1, lon=2, height=5), dict(url="http://x", lat=1, lon=2, height=5)), (dict(url="file:///x", lat=1, lon=2), None), (dict(url="http://x"), None)):
            with open(p, "w") as g:
                json.dump(s, g)
            if adsb.station(p) != want:
                bad.append("settings %s" % s)
    return bad


def stream():
    """The live stream is cut at the even minutes, to a few ms, though its samples come late and in bursts; the piece begun late is left out."""
    rate, first, rnd = B.RATE, DAY + 47.3, random.Random(3)     # UTC of the first sample
    v = array.array("h", [w for k in range(int(330 * rate)) for w in (k % 30000, k // 30000)])
    f, clock = io.BytesIO(v.tobytes()), [0]

    def now():
        clock[0] += 128
        return first + clock[0] / rate + (0 if clock[0] % 1280 == 0 else rnd.random() * 0.4)
    got = [(at, int(x[1000].real) + 30000 * int(x[1000].imag)) for at, x in S.live(f, now)]
    want = [(DAY + 120 * i, (120 * i - 47.3) * rate + 1000) for i in (1, 2)]
    return [] if [a for a, _ in got] == [a for a, _ in want] and all(abs(g - w) < 0.01 * rate for (_, g), (_, w) in zip(got, want)) else ["%s, not %s" % (got, want)]


def run(name):
    return globals()[name]()


if __name__ == "__main__":
    names, ok = ("false_ones", "followed", "spoiled", "flights", "stream"), True
    with concurrent.futures.ProcessPoolExecutor(2) as pool:
        for name, bad in zip(names, pool.map(run, names)):
            print("%-10s %s" % (name, "WRONG: " + "; ".join(bad) if bad else "OK"))
            ok &= not bad
    print("PASSED" if ok else "FAILED")
    sys.exit(not ok)
