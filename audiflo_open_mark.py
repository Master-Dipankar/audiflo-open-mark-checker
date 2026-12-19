"""AudiFlo's open mark: check whether audio carries it.

AudiFlo (https://audiflo.app) marks the sound of every audio file its desktop app exports with an inaudible "open
mark" saying the file is AudiFlo's computer-generated speech. The mark's key is public, here, so anyone can check a
file without AudiFlo. It carries no information about the person who made the file.

    python audiflo_open_mark.py <file> [<file> ...]

Needs Python 3.9+, numpy, and ffmpeg on the PATH (to read any audio format). Reads at most the first 10 minutes.

How it works: spread spectrum in 4.5-7 kHz, in blocks of 0.2 s at 16 kHz, each block holding a guide pattern and
one of 32 patterns with a known sign; the copy repeats every 6.4 s. The checker finds where the blocks fall with the
guide, then measures how well every block's reading agrees with the known signs. Without the mark the score is
usually 0-4; 6 or more means the mark is there. A longer piece gives a surer answer: 30 s of speech is enough after
compression to MP3 or AAC at 64 kbps or more; a whole file survives much heavier compression.
"""
import math
import subprocess
import sys

import numpy as np

RATE = 16000
BLOCK = 3200
BAND_LOW, BAND_HIGH = 4500.0, 7000.0
STRENGTH = 0.07
PART = STRENGTH / math.sqrt(2)
LENGTH = 32
SEED = 0x41464F4D  # "AFOM": AudiFlo open mark, version 1
FOUND = 6.0
TAPS = 129
EDGE = 32


def _band_taps():
    half = TAPS // 2
    lo, hi = BAND_LOW / RATE, BAND_HIGH / RATE
    m = np.arange(TAPS) - half
    with np.errstate(divide="ignore", invalid="ignore"):
        sinc = lambda f: np.where(m == 0, 2 * f, np.sin(2 * np.pi * f * m) / (np.pi * np.where(m == 0, 1, m)))
        h = (sinc(hi) - sinc(lo)) * (0.54 - 0.46 * np.cos(2 * np.pi * np.arange(TAPS) / (TAPS - 1)))
    return h


_H = _band_taps()


def band_pass(x):
    """x filtered to the band: centred taps, the ends see silence beyond (as the app does)."""
    return np.convolve(x, _H, mode="same")


def _window():
    n = np.arange(BLOCK, dtype=np.float64)
    w = np.ones(BLOCK)
    w[:EDGE] = 0.5 - 0.5 * np.cos(np.pi * n[:EDGE] / EDGE)
    w[BLOCK - EDGE:] = 0.5 - 0.5 * np.cos(np.pi * (BLOCK - 1 - n[BLOCK - EDGE:]) / EDGE)
    return w


def make_key():
    """The guide, the 32 patterns and their signs, from the public seed (the same numbers as the app's)."""
    s = SEED
    pad = 256
    count = (LENGTH + 1) * BLOCK + 2 * pad
    raw = np.empty(count)
    for i in range(count):
        acc = 0.0
        for _ in range(4):
            s ^= (s << 13) & 0xFFFFFFFF
            s ^= s >> 17
            s ^= (s << 5) & 0xFFFFFFFF
            acc += (s & 0xFFFFFFFF) / 4294967296.0 - 0.5
        raw[i] = acc
    band = band_pass(raw)
    w = _window()

    def cut(b):
        v = band[pad + b * BLOCK: pad + (b + 1) * BLOCK] * w
        return v / math.sqrt(np.dot(v, v))

    guide = cut(LENGTH)
    patterns = []
    for b in range(LENGTH):
        v = cut(b)
        v = v - np.dot(v, guide) * guide
        patterns.append(v / math.sqrt(np.dot(v, v)))
    signs = []
    for _ in range(LENGTH):
        s ^= (s << 13) & 0xFFFFFFFF
        s ^= s >> 17
        s ^= (s << 5) & 0xFFFFFFFF
        signs.append(1.0 if (s & 0xFFFFFFFF) / 4294967296.0 - 0.5 >= 0 else -1.0)
    return guide, np.array(patterns), np.array(signs)


_KEY = None


def key():
    global _KEY
    if _KEY is None:
        _KEY = make_key()
    return _KEY


def _reads(audio):
    """For each of the few likeliest block positions: the blocks' readings against every pattern, normalised so a
    marked block reads its sign (+1 or -1)."""
    guide, patterns, _ = key()
    y = band_pass(np.asarray(audio, dtype=np.float64))
    if len(y) < 3 * BLOCK:
        return []
    c = np.correlate(y, guide, mode="valid")
    n = len(c)
    total = np.zeros(BLOCK)
    squares = np.zeros(BLOCK)
    for t in range(0, n, BLOCK):
        part = c[t:t + BLOCK]
        total[:len(part)] += part
        squares[:len(part)] += part * part
    with np.errstate(divide="ignore", invalid="ignore"):
        fold = np.where(squares > 0, total / np.sqrt(squares), 0.0)
    order = sorted(range(BLOCK), key=lambda t: -fold[t])[:4]
    sums = np.concatenate([[0.0], np.cumsum(y * y)])
    out = []
    win = 160
    g2 = guide * guide
    for t0 in order:
        count = (len(y) - t0) // BLOCK
        reads, places = [], []
        for b in range(count):
            at = t0 + b * BLOCK
            e = sums[at + BLOCK] - sums[at]
            if e <= 0:
                continue
            mean = e / BLOCK
            idx = np.arange(at, at + BLOCK)
            lo = np.maximum(0, idx - win // 2)
            hi = np.minimum(len(sums) - 1, idx + win // 2)
            f = np.minimum(1.0, np.sqrt((sums[hi] - sums[lo]) / (hi - lo) / mean))
            if np.sum(f * g2) < 0.3:
                continue
            seg = y[at:at + BLOCK]
            reads.append(np.clip(patterns @ seg / (PART * math.sqrt(e)), -3.0, 3.0))
            places.append(b)
        if len(reads) >= 10:
            out.append((np.array(reads), np.array(places)))
    return out


def score(audio):
    """How surely audio (mono, 16 kHz, any scale) carries the mark: usually 0-4 without it, FOUND or more with it."""
    _, _, signs = key()
    best = 0.0
    for reads, places in _reads(audio):
        rows = np.arange(len(places))
        for p in range(LENGTH):
            k = (places + p) % LENGTH
            r = reads[rows, k]
            power = np.dot(r, r)
            if power > 0:
                best = max(best, float(np.dot(signs[k], r) / math.sqrt(power)))
    return best


def decode(path, seconds=600):
    """Any audio file as mono 16 kHz samples (ffmpeg)."""
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-t", str(seconds), "-ac", "1", "-ar", str(RATE),
                          "-f", "f64le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.float64)


def main(argv):
    if not argv:
        print(__doc__.strip())
        return 2
    for path in argv:
        try:
            s = score(decode(path))
        except FileNotFoundError:
            print("ffmpeg isn't installed (or isn't on the PATH): it is needed to read audio files")
            return 1
        except subprocess.CalledProcessError:
            print(f"{path}: can't be read (is it an audio file?)")
            continue
        verdict = ("AudiFlo's open mark found: AudiFlo computer-generated speech" if s >= FOUND
                   else "not found" if s < 4.0 else "unclear: check a longer piece")
        print(f"{path}: {verdict} (score {s:.1f})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
