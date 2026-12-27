"""Aircraft that reflect the beacon GB3NGI on 144.482 MHz: finds them, follows them, and names the flight if there is an ADS-B receiver.

  python3 scatter.py 1798286400.iq ...     recorded cycles, one file for each 2 minutes; the name is when it began, seconds since 1970, an even minute
  receiver | python3 scatter.py -          live, from standard input, by this computer's clock

Input: 781.25 complex samples a second around 144.482 MHz, as pairs of 16 bit integers, low byte first, I and then Q. Aircraft are printed, and
with --log FILE also added to that file, one JSON object on each line. Flights are named only live, and only with station.json: see adsb.py.
Standard library only."""
import argparse, array, json, os, queue, sys, threading, time
import adsb, aircraft, beacon, jt65

CYCLE = int(beacon.CYCLE * beacon.RATE)
STAMP = "%Y-%m-%d %H:%M:%S"


class Scatter:
    """look() at one cycle after the other."""
    def __init__(self, flights=None):
        self.flights, self.tones = flights, None        # tones: of the beacon's JT65, always the same: from the last cycle in which it could be read
        self.last, self.n = {}, 0                       # number of the aircraft: (seconds since 1970, Hz, Hz/s) when last seen

    def look(self, x, at, rest=None):
        """x: the samples of one cycle that began at `at`, seconds since 1970. (what beacon.measure() says or None, the text of its JT65 or None, [aircraft])"""
        m = beacon.measure(x[:CYCLE], rest)
        if not m or not m[2]:
            return m, None, []
        said, out = jt65.decode(x, m[1] + beacon.TONE, beacon.RATE, rest), []
        self.tones = said["tones"] if said else self.tones
        for e in aircraft.echoes(x[:CYCLE], m[1], rest, self.tones):
            t, sure = at + e.pop("at"), e.pop("sure")
            n = aircraft.goes_on([(k,) + v for k, v in self.last.items()], t, e)
            if not n and not sure:
                continue
            if not n:
                self.n = n = self.n + 1
            self.last[n] = t, e["doppler"], e["drift"]
            flight = self.flights and self.flights.find(t, e["doppler"], e["drift"]) or dict.fromkeys(("flight", "km", "high"))
            out.append(dict(e, t=t, n=n, **flight))
        self.last = {k: v for k, v in self.last.items() if v[0] > at - 600}
        return m, said and said["text"], out


def samples(pcm):
    """Bytes to complex numbers."""
    v = array.array("h", pcm[:len(pcm) // 4 * 4])
    if sys.byteorder == "big":
        v.byteswap()
    return [complex(a, b) for a, b in zip(v[::2], v[1::2])]


def recorded(paths):
    """(seconds since 1970, samples) of each file."""
    for p in paths:
        try:
            at = int(os.path.splitext(os.path.basename(p))[0])
        except ValueError:
            sys.exit("%s: the name must be when it began, in seconds since 1970, like 1798286400.iq" % p)
        if at % 120:
            sys.exit("%s: a cycle begins at an even minute" % p)
        with open(p, "rb") as f:
            x = samples(f.read())
        yield at, x + [0j] * (CYCLE - len(x))


def live(f, now=time.time):
    """The same, of the stream f, cut at the even minutes. The first piece, begun late, is left out. Samples come late, never early, so that the smallest
    delay seen is the right one; it is worked out anew for each cycle, for the clock of a receiver is not this computer's."""
    piece, cycle, got, n, start, old, new = 128, None, [], 0, None, None, None
    while True:
        b = f.read(4 * piece)
        if len(b) < 4 * piece:
            return
        n += piece
        t = now() - n / beacon.RATE
        new = t if new is None else min(new, t)
        start = new if old is None else min(old, new)
        at = start + (n - piece) / beacon.RATE
        k = int(at // beacon.CYCLE)
        if k != cycle:
            if cycle is not None and len(got) > 0.95 * CYCLE:
                yield int(cycle * beacon.CYCLE), got[:CYCLE] + [0j] * (CYCLE - len(got))
            late = int(round((at - k * beacon.CYCLE) * beacon.RATE))
            cycle, got, old, new = k, [0j] * late if late < 2 * piece else [], new, None
        got += samples(b)


def ahead(cycles):
    """The same cycles, read in a thread of its own: while one is looked at, the next one is not lost."""
    q = queue.Queue(3)

    def run():
        for c in cycles:
            q.put(c)
        q.put(None)
    threading.Thread(target=run, daemon=True).start()
    while True:
        c = q.get()
        if c is None:
            return
        yield c


def line(e):
    s = "  aircraft %d  %s  %+7.1f Hz  %+5.2f Hz/s  %d dB" % (e["n"], time.strftime("%H:%M:%S", time.localtime(e["t"])), e["doppler"], e["drift"], e["db"])
    return s + ("  %s, %d km, %d m high" % (e["flight"], e["km"], e["high"]) if e["flight"] else "")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("files", nargs="+", metavar="FILE", help="recorded cycles, or - for standard input")
    a.add_argument("--log", help="add the aircraft to this file")
    a.add_argument("--station", default=os.path.join(os.path.dirname(os.path.abspath(__file__)), "station.json"), help="settings for the names of flights")
    o = a.parse_args()
    now, flights = o.files == ["-"], None
    if now:
        flights = adsb.Flights(adsb.station(o.station))
        flights.start()
    s = Scatter(flights)
    for at, x in ahead(live(sys.stdin.buffer)) if now else recorded(o.files):
        m, said, found = s.look(x, at)
        print("%s  %s%s" % (time.strftime("%Y-%m-%d %H:%M", time.localtime(at)), "beacon %.1f dB in 500 Hz, %+.1f Hz" % (m[0], m[1]) if m and m[2] else "beacon not heard", ', "%s"' % said if said else ""), flush=True)
        for e in found:
            print(line(e), flush=True)
            if o.log:
                with open(o.log, "a", encoding="utf-8") as f:
                    f.write(json.dumps(dict(e, time=time.strftime(STAMP, time.localtime(e["t"])))) + "\n")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
