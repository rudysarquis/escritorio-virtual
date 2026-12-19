"""The office soundtrack: 18 lo-fi loops, three for each clock range, one of them with rain. The music is synthesized by this script
(numpy; no samples, no music service, no credential); the rain is a real recording, rain.mp3 beside it ("Light Rain
Distant Thunder July 5th 2016" by kvgarlic, CC0, https://freesound.org/people/kvgarlic/sounds/349454/). Each loop is rendered on a circle: every note, echo and raindrop that runs
past the end lands at the start, so it repeats without a seam. The same seed always gives the same piece.

    python3 tools/office-score/lofi.py [--out FOLDER] [id ...]        (numpy, and ffmpeg on the PATH or in $FFMPEG)

Without --out it writes app/office-score/*.mp3 and provenance.json. Then run tools/office-score/verify_audio.py.
"""
import argparse
import hashlib
import json
import multiprocessing
import os
import subprocess

import numpy as np

SR = 44100
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
SCORE = os.path.join(ROOT, "app", "office-score")

# chord shapes over the root: the left hand's notes stay close together, the way lo-fi piano is voiced
SHAPE = {"maj9": (4, 7, 11, 14), "maj7": (0, 4, 7, 11), "m9": (3, 7, 10, 14), "m7": (0, 3, 7, 10), "9": (4, 10, 14, 16),
         "13": (4, 10, 14, 21), "m11": (3, 10, 14, 17), "6": (0, 4, 7, 9), "7b9": (4, 10, 13, 16)}
# degrees in semitones from the key, one chord a bar (two where a pair is given)
PROG = {
    "home": [(5, "maj9"), (4, "m7"), (2, "m9"), (0, "maj9")],
    "walk": [(2, "m9"), (7, "13"), (0, "maj9"), (9, "m9")],
    "dusk": [(9, "m9"), (2, "m9"), (5, "maj9"), (4, "7b9")],
    "lift": [(0, "maj9"), (9, "m11"), (5, "maj9"), (7, "9")],
    "drift": [(5, "maj9"), (7, "6"), (4, "m7"), (9, "m9")],
    "blue": [(9, "m9"), (5, "maj7"), (0, "maj9"), (7, "13")],
}
# id, title, clock range, key (midi), tempo, bars, progression, second progression, drums, melody density, seed
TRACKS = [
    ("first-drops", "First Drops", "dawn", 51, 64, 16, "home", "drift", .35, .30, 11),
    ("fogged-glass", "Fogged Glass", "dawn", 53, 66, 20, "drift", "home", .45, .25, 12),
    ("umbrella-stand", "Umbrella Stand", "dawn", 48, 68, 20, "lift", "home", .5, .35, 13),
    ("warm-mug", "Warm Mug", "morning", 53, 76, 24, "walk", "lift", .85, .45, 21),
    ("puddle-steps", "Puddle Steps", "morning", 55, 80, 24, "lift", "walk", .95, .50, 22),
    ("bus-window", "Bus Window", "morning", 50, 74, 24, "home", "walk", .8, .40, 23),
    ("lunch-under-awning", "Lunch Under the Awning", "midday", 51, 82, 24, "walk", "home", 1.0, .50, 31),
    ("soft-static", "Soft Static", "midday", 48, 78, 24, "blue", "lift", .9, .40, 32),
    ("grey-noon", "Grey Noon", "midday", 54, 74, 24, "dusk", "walk", .85, .40, 33),
    ("deep-focus", "Deep Focus", "afternoon", 50, 72, 24, "dusk", "drift", .9, .25, 41),
    ("paper-and-rain", "Paper and Rain", "afternoon", 53, 76, 24, "drift", "blue", .9, .35, 42),
    ("slow-commit", "Slow Commit", "afternoon", 46, 70, 20, "blue", "home", .8, .30, 43),
    ("neon-puddles", "Neon Puddles", "evening", 49, 78, 24, "dusk", "blue", 1.0, .45, 51),
    ("last-train", "Last Train", "evening", 52, 74, 24, "walk", "dusk", .85, .40, 52),
    ("lamp-and-vinyl", "Lamp and Vinyl", "evening", 47, 70, 20, "home", "blue", .75, .35, 53),
    ("midnight-drizzle", "Midnight Drizzle", "night", 49, 66, 20, "dusk", "home", .55, .25, 61),
    ("roof-tiles", "Roof Tiles", "night", 51, 62, 16, "drift", "dusk", .4, .25, 62),
    ("sleeping-city", "Sleeping City", "night", 46, 60, 16, "home", "drift", .3, .20, 63),
]
# one track of each clock range has the rain
RAINY = {"first-drops", "puddle-steps", "lunch-under-awning", "paper-and-rain", "neon-puddles", "midnight-drizzle"}
hz = lambda m: 440 * 2 ** ((m - 69) / 12)


def band(x, low=0, high=SR / 2, slope=2):
    """A gentle band filter on the circle."""
    n = x.shape[-1]
    f = np.fft.rfftfreq(n, 1 / SR)
    g = 1 / np.sqrt(1 + (f / high) ** (2 * slope))
    if low:
        g = g * (f / low) ** slope / np.sqrt(1 + (f / low) ** (2 * slope))
    return np.fft.irfft(np.fft.rfft(x) * g, n)


def put(buf, at, sig, gain=1.0, pan=0.0):
    """Adds a sound at a sample, round the end; pan -1..1 (equal power)."""
    n, i = buf.shape[1], (int(at) + np.arange(len(sig))) % buf.shape[1]
    a = (pan + 1) * np.pi / 4
    np.add.at(buf[0], i, sig * gain * np.cos(a) * 1.414)
    np.add.at(buf[1], i, sig * gain * np.sin(a) * 1.414)


def keys(midi, sec, vel, rng):
    """A soft electric piano: a bell-like strike that fades into a round tone."""
    t = np.arange(int((sec + .5) * SR)) / SR
    f = hz(midi) * (1 + rng.normal(0, .0006))
    bark = np.sin(2 * np.pi * f * t) * np.exp(-t * 3.2) * .9 * vel
    tine = np.sin(2 * np.pi * f * 7.01 * t) * np.exp(-t * 16) * .10 * vel
    y = np.sin(2 * np.pi * f * t + bark + tine) + .22 * np.sin(4 * np.pi * f * t) * np.exp(-t * 4)
    env = np.minimum(t / .006, 1) * np.exp(-t * (.75 + midi / 120)) * np.clip((sec + .5 - t) / .5, 0, 1)
    return y * env * vel * (1 + .10 * np.sin(2 * np.pi * 4.3 * t + rng.uniform(0, 6)))


def pluck(midi, sec, vel):
    """The melody: a muted, guitar-like note."""
    t = np.arange(int(sec * SR)) / SR
    f = hz(midi) * (1 + .0025 * np.sin(2 * np.pi * 4.6 * t) * np.minimum(t * 2, 1))
    ph = 2 * np.pi * np.cumsum(f) / SR
    y = sum(np.sin(k * ph) * np.exp(-t * (1.6 + 1.9 * k)) / k ** 1.5 for k in range(1, 7))
    return y * np.minimum(t / .008, 1) * np.clip((sec - t) / .15, 0, 1) * vel


def bass(midi, sec, vel):
    t = np.arange(int(sec * SR)) / SR
    y = np.tanh(1.6 * (np.sin(2 * np.pi * hz(midi) * t) + .25 * np.sin(4 * np.pi * hz(midi) * t)))
    return y * np.minimum(t / .012, 1) * np.exp(-t * .9) * np.clip((sec - t) / .08, 0, 1) * vel


def kick(rng):
    t = np.arange(int(.32 * SR)) / SR
    return np.sin(2 * np.pi * (48 * t + 62 * (1 - np.exp(-t * 34)) / 34)) * np.exp(-t * 13) * np.minimum(t / .002, 1)


def snare(rng):
    t = np.arange(int(.26 * SR)) / SR
    n = band(rng.normal(0, 1, len(t)), 700, 4200)
    return (n * .55 * np.exp(-t * 21) + .5 * np.sin(2 * np.pi * 185 * t) * np.exp(-t * 28)) * np.minimum(t / .002, 1)


def hat(rng, length=.05):
    t = np.arange(int(length * 4 * SR)) / SR
    return band(rng.normal(0, 1, len(t)), 5200, 9500) * np.exp(-t / length * 1.6) * np.minimum(t / .001, 1)


def rain(n, rng):
    """A stretch of the rain recording as long as the piece, its end crossfaded into its start."""
    raw = subprocess.run([os.environ.get("FFMPEG", "ffmpeg"), "-v", "error", "-i", os.path.join(HERE, "rain.mp3"), "-f", "f32le",
                          "-ac", "2", "-ar", str(SR), "-"], capture_output=True, check=True).stdout
    x, fade = np.frombuffer(raw, np.float32).reshape(-1, 2).T.astype(float), 3 * SR
    i = int(rng.integers(0, x.shape[1] - n - fade))
    out, up = x[:, i:i + n].copy(), np.sqrt(np.linspace(0, 1, fade))
    out[:, :fade] = out[:, :fade] * up + x[:, i + n:i + n + fade] * up[::-1]
    return band(out, 120, 9000, 1)


def crackle(n, rng):
    out = np.zeros((2, n))
    for _ in range(int(n / SR * 7)):
        put(out, rng.integers(n), rng.normal(0, 1, rng.integers(8, 60)), min(.05, .010 * (1 + rng.pareto(2.5))), rng.uniform(-.6, .6))
    return band(out, 900, 7000, 1)


def room(x, rng, sec=1.5):
    n = x.shape[1]
    t = np.arange(int(sec * 3 * SR)) / SR
    wet = np.empty_like(x)
    for ch in range(2):
        ir = np.zeros(n)
        tail = rng.normal(0, 1, len(t)) * np.exp(-t / sec * 4) * np.minimum(t / .02, 1)
        ir[:len(t)] = tail[:n] / np.sqrt(np.sum(tail ** 2))
        wet[ch] = np.fft.irfft(np.fft.rfft(x[ch]) * np.fft.rfft(ir), n)
    return band(wet, 250, 3200, 1)


def wobble(x, rng):
    """Tape: the pitch leans slowly, whole turns a loop so the ends still meet."""
    n = x.shape[1]
    t, sec = np.arange(n) / n, n / SR
    at = np.arange(n, dtype=float)
    for rate, cents in ((.45, 5.0), (1.7, 1.6), (6.1, .5)):
        turns = max(1, round(rate * sec))
        depth = (2 ** (cents / 1200) - 1) * n / (2 * np.pi * turns)
        at += depth * np.sin(2 * np.pi * (turns * t + rng.uniform()))
    i = np.floor(at).astype(int)
    f = at - i
    return x[:, i % n] * (1 - f) + x[:, (i + 1) % n] * f


def compose(track):
    _, _, _, key, bpm, bars, first, second, drums, density, seed = track
    rng = np.random.default_rng(seed)
    beat = 60 / bpm * SR
    n = int(round(bars * 4 * beat))
    swing = .10 + .05 * rng.random()
    at = lambda bar, eighth: (bar * 4 + eighth / 2 + (swing if eighth % 2 else 0)) * beat + rng.normal(0, .006) * SR
    harm, lead, low, kit = (np.zeros((2, n)) for _ in range(4))
    duck = np.ones(n)
    scale = [0, 2, 4, 7, 9]
    motif = [(int(e), int(rng.integers(0, 5))) for e in sorted(rng.choice(8, size=4, replace=False))]
    K = kick(rng)
    for bar in range(bars):
        part = bar // 4
        sparse = part == 0 or (bars >= 24 and part == 4)          # the drums rest at the start and once more later
        degree, kind = PROG[second if part in (2, 3) else first][bar % 4]
        root = key + degree
        while root > 55:
            root -= 12
        voicing = sorted(m - 12 if m > 73 else m + 12 if m < 52 else m for m in (root + 12 + s for s in SHAPE[kind]))
        hits = [(0, 3.4, 1.0)] if sparse or rng.random() < .35 else [(0, 1.7, 1.0), (int(rng.choice([3, 5])), 1.8, .62)]
        for eighth, beats, vel in hits:
            for i, m in enumerate(voicing):                         # (the chord is rolled a little, like a hand)
                put(harm, at(bar, eighth) + i * rng.uniform(.006, .020) * SR, keys(m, beats * beat / SR, vel * rng.uniform(.55, .75), rng), .20, (i - 1.5) * .22)
        b = root - 12 if root - 12 >= 31 else root
        put(low, at(bar, 0), bass(b, 1.6 * beat / SR, .9), .30)
        if not sparse:
            put(low, at(bar, 5), bass(b + (7 if rng.random() < .4 and b + 7 < 50 else 0), 1.1 * beat / SR, .7), .28)
        # the melody answers every other bar, from one short idea that changes a little
        if bar % 2 == 1 or rng.random() < density * .5:
            for eighth, step in motif:
                if rng.random() < density + .22:
                    s = int(np.clip(step + rng.integers(-1, 2), 0, 6))
                    m = key + 12 + scale[s % 5] + 12 * (s // 5)
                    while m > 79:
                        m -= 12
                    put(lead, at(bar, eighth), pluck(m, rng.uniform(.7, 1.5) * beat / SR, rng.uniform(.5, .85)), .15, .18)
        if not sparse:
            for eighth in [0, 5] + ([7] if rng.random() < .25 else []):
                if eighth == 0 or rng.random() < drums:
                    p = at(bar, eighth)
                    put(kit, p, K, (.62 if eighth == 0 else .46) * (.55 + .45 * drums))
                    i = (int(p) + np.arange(int(.28 * SR))) % n
                    duck[i] = np.minimum(duck[i], 1 - .30 * np.exp(-np.arange(len(i)) / (.09 * SR)))
            for eighth in (2, 6):
                put(kit, at(bar, eighth) + .012 * SR, snare(rng), .30 * (.5 + .5 * drums) * rng.uniform(.85, 1.05), .05)
            for eighth in range(8):
                if rng.random() < .55 + .4 * drums:
                    put(kit, at(bar, eighth), hat(rng, .11 if eighth == 7 and rng.random() < .3 else .045), (.085 if eighth % 2 else .13) * rng.uniform(.6, 1.1), -.25)
    echo = sum(np.roll(lead, int(beat * .75 * k), axis=1)[::(-1 if k % 2 else 1)] * .42 ** k for k in (1, 2, 3))
    music = band(harm, 170, 3200) + 1.15 * band(lead + echo, 240, 3600)
    music = (music + .30 * room(music, rng)) * duck + .55 * band(low, 38, 480) * duck + band(kit, 45, 7500) + .05 * room(kit, rng, .6)
    music = band(np.tanh(wobble(music, rng) * 1.25) / 1.25, 30, 6500)
    level = lambda x: np.sqrt(np.mean(x ** 2))
    bed = rain(n, rng)
    rainy = track[0] in RAINY
    music /= level(music)
    bed /= level(bed)
    mix = music + bed * (10 ** (-17 / 20) if rainy else 0) + crackle(n, rng) * 2.2
    mix = np.tanh(mix / level(mix) * .1 * 1.6) / 1.6
    return mix * (.1 / level(mix))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=SCORE)
    ap.add_argument("ids", nargs="*")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    rows = []
    picked = [t for t in TRACKS if not a.ids or t[0] in a.ids]
    pool = multiprocessing.Pool(min(4, len(picked)))
    for track, x in zip(picked, pool.imap(compose, picked)):
        path = os.path.join(a.out, track[0] + ".mp3")
        subprocess.run([os.environ.get("FFMPEG", "ffmpeg"), "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-",
                        "-c:a", "libmp3lame", "-b:a", "160k", path], input=x.T.astype("<f4").tobytes(), check=True)
        data = open(path, "rb").read()
        rows.append({"id": track[0], "title": track[1], "phase": track[2], "bpm": track[4], "bars": track[5], "file": track[0] + ".mp3",
                     "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(), "seconds": round(x.shape[1] / SR, 2),
                     "rain": track[0] in RAINY, "generator": "tools/office-score/lofi.py", "seed": track[-1]})
        print(rows[-1]["id"], rows[-1]["seconds"], "s", flush=True)
    if not a.ids:
        about = ("Lo-fi loops, one of each clock range with rain, composed and synthesized by tools/office-score/lofi.py (no samples or music "
                 "service), under the project's own license (AGPL-3.0-or-later). Rain: \"Light Rain Distant Thunder July 5th 2016\" by "
                 "kvgarlic, CC0, https://freesound.org/people/kvgarlic/sounds/349454/.")
        with open(os.path.join(a.out, "provenance.json"), "w") as f:
            json.dump({"about": about, "tracks": rows}, f, indent=2)
            f.write("\n")


if __name__ == "__main__":
    main()
