# Aircraft scatter from the beacon GB3NGI

GB3NGI sends on 144.482 MHz from Slieve Anorra, Co. Antrim (IO65VB). An aircraft near the path between the beacon and you reflects it, and a second, weaker signal stands beside the beacon's own: above it before the aircraft crosses the path, on it as it crosses, below it afterwards. This program finds these echoes, follows each aircraft, and with an ADS-B receiver names the flight.

```
2026-12-27 06:38  beacon -9.0 dB in 500 Hz, -44.3 Hz, "GB3NGI IO65VB"
  aircraft 2  06:38:12    -14.5 Hz  -0.60 Hz/s  -14 dB
  aircraft 2  06:38:35    -28.2 Hz  -0.55 Hz/s  -20 dB
```

For each echo: when, its Doppler shift from the beacon, how fast that changes, and its strength against the beacon.

## What you need

- Python 3.9 or later. Nothing else to install.
- A 2 m receiver that hears GB3NGI, and software that gives **781.25 complex samples a second** around 144.482 MHz, as pairs of 16 bit integers, low byte first, I and then Q. The beacon may be up to 150 Hz off. This program does not control a receiver, and does not change the sample rate.
- For live use, a clock right to a few tenths of a second (NTP).

## Use

```
python3 scatter.py 1798353480.iq        # recorded: one file for each 2 minutes
your-receiver | python3 scatter.py -    # live
python3 scatter.py - --log echoes.jsonl # also keep them, one JSON object on each line
python3 test.py                         # the tests, with made-up signals; under a minute
```

A recorded file is named after the time it began: seconds since 1970, at an even minute of UTC. Recordings must be listed in the order of time.

## Names of flights

Live only. Put a file `station.json` beside the program, with the address of a dump1090, readsb or SkyAware receiver and the place of your antenna:

```json
{"url": "http://receiver.local:8080", "lat": 53.0, "lon": -7.0, "height": 100}
```

`height` is in metres above the sea. The place must be right to about a kilometre: 4 km off can be 10 Hz off. The program asks for `data/aircraft.json` every 5 s and works out the shift that each aircraft must give. An echo gets a name only if exactly one flight fits within 4 Hz and 0.2 Hz/s. Git ignores `station.json`, as it says where you are.

## How it works

| File | |
|---|---|
| `scatter.py` | the program: cuts the samples into the beacon's cycles of 2 minutes, follows the aircraft |
| `beacon.py` | is the beacon there, how strong, and on which frequency |
| `jt65.py` | reads its JT65B message |
| `aircraft.py` | finds the echoes |
| `adsb.py` | which flight it was |

The beacon sends JT65B, Morse and a plain carrier in turn. The carrier is there for 38 s of the 120. The tones of the JT65 part are known once its message has been read, so they can be taken off again, which gives another 47 s of carrier. In both, the program adds up the power along straight lines of falling frequency, up to 260 Hz from the beacon. A line counts if it is 2.45 to 2.9 times the noise, or 2.0 to 2.35 times where an aircraft seen in the last minutes should be. Steady lines without the beacon, lines that rise, and pairs on both sides are left out.

An aircraft that is too weak, too close in frequency to the beacon (5.5 Hz) or that flies along the path is not seen.

## Another beacon

The times of its cycle and its JT65 tone are in `beacon.py`, its place and frequency in `adsb.py`, and the times used for echoes in `aircraft.py`. It must have a plain carrier in a fixed cycle.

## Licence

GPL, version 3: see `LICENSE`. The code comes from [Signals-Intelligence](https://github.com/nolanke/Signals-Intelligence), a monitor of the whole 2 m band.
