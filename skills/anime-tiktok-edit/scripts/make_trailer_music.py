#!/usr/bin/env python3
"""Synthesize an original, royalty-free epic trailer percussion bed synced to an edit.

Mostly percussion, risers, sub booms and low drones, so it layers under an anime's own score
without clashing harmonically.

  python3 make_trailer_music.py --duration 34 --hits 18,24.1 --drop 30.3 -o music.wav
  --bpm 120          taiko grid; beats are aligned so one lands on the first hit
  --key-hz 73.42     drone root (D2)
Prints the taiko beat times (for --beats in tiktok_edit.py) as JSON on stdout.
Requires numpy and scipy.
"""

import argparse
import json
import wave

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 44100
rng = np.random.default_rng(7)


def env_exp(n, decay):
    return np.exp(-np.arange(n) / SR / decay)


def lp(x, hz, order=4):
    return sosfilt(butter(order, hz, "low", fs=SR, output="sos"), x)


def bp(x, lo, hi):
    return sosfilt(butter(2, [lo, hi], "band", fs=SR, output="sos"), x)


def add(buf, sig, t, gain=1.0):
    i = int(t * SR)
    if i >= len(buf) or i + len(sig) <= 0:
        return
    if i < 0:
        sig, i = sig[-i:], 0
    j = min(len(buf), i + len(sig))
    buf[i:j] += gain * sig[: j - i]


def taiko(strength=1.0):
    n = int(0.9 * SR)
    t = np.arange(n) / SR
    f = 55 + 70 * np.exp(-t * 30)
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(n, 0.22)
    skin = lp(rng.standard_normal(n), 1800) * env_exp(n, 0.035) * 0.6
    return (body + skin) * strength


def tick():
    n = int(0.05 * SR)
    return bp(rng.standard_normal(n), 6000, 12000) * env_exp(n, 0.008) * 0.25


def boom(length=3.0, f0=70, f1=28):
    n = int(length * SR)
    t = np.arange(n) / SR
    f = f1 + (f0 - f1) * np.exp(-t * 4)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env_exp(n, length / 3)


def braam(root, length=3.0):
    n = int(length * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for mult in (1, 1.5, 2, 3):
        for det in (-0.4, 0.0, 0.45):
            ph = 2 * np.pi * root * mult * (1 + det / 100) * t
            sig += 2 * ((ph / (2 * np.pi)) % 1) - 1
    sig = lp(sig, 900) / 12
    attack = np.minimum(1, t / 0.02)
    return sig * attack * env_exp(n, length / 2.5)


def crack():
    n = int(1.2 * SR)
    return lp(rng.standard_normal(n), 7000) * env_exp(n, 0.12) * 0.7


def riser(length):
    n = int(length * SR)
    t = np.arange(n) / SR
    noise = rng.standard_normal(n)
    out = np.zeros(n)
    seg = 2048
    for s in range(0, n, seg):
        frac = s / n
        lo = 300 + 5000 * frac**2
        out[s : s + seg] = bp(noise[s : s + seg], lo, lo * 1.8)
    return out * (t / length) ** 2.5 * 0.9


def drone(dur, root):
    n = int(dur * SR)
    t = np.arange(n) / SR
    sig = np.sin(2 * np.pi * root * t) + 0.5 * np.sin(2 * np.pi * root / 2 * t)
    sig += 0.25 * lp(2 * ((root * 2 * t) % 1) - 1, 400)
    lfo = 0.75 + 0.25 * np.sin(2 * np.pi * 0.2 * t)
    return sig * lfo * 0.35


def reverb(x, seconds=1.8, mix=0.25):
    n = int(seconds * SR)
    ir = rng.standard_normal(n) * env_exp(n, seconds / 5)
    ir = lp(ir, 5000)
    wet = fftconvolve(x, ir)[: len(x)]
    wet /= np.max(np.abs(wet)) + 1e-9
    return (1 - mix) * x / (np.max(np.abs(x)) + 1e-9) + mix * wet


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--duration", type=float, required=True)
    p.add_argument("--hits", default="", help="comma-separated big hit times")
    p.add_argument("--drop", type=float, help="the biggest impact (climax)")
    p.add_argument("--bpm", type=float, default=120)
    p.add_argument("--key-hz", type=float, default=73.42)
    p.add_argument("-o", "--output", default="music.wav")
    a = p.parse_args()

    D = a.duration
    hits = sorted(float(x) for x in a.hits.split(",") if x.strip())
    drop = a.drop
    events = sorted(hits + ([drop] if drop else []))
    first = events[0] if events else D / 2
    beat = 60 / a.bpm
    n = int((D + 2) * SR)
    L = np.zeros(n)
    R = np.zeros(n)

    def both(sig, t, g=1.0, pan=0.0):
        add(L, sig, t, g * (1 - max(0, pan)))
        add(R, sig, t, g * (1 + min(0, pan)))

    # drone swells in, gets louder towards the drop
    dr = drone(D + 1, a.key_hz) * np.linspace(0.4, 1.0, int((D + 1) * SR))
    both(dr, 0, 0.5)

    # taiko grid aligned to the first hit
    beats = []
    k0 = int(np.floor(first / beat))
    t0 = first - k0 * beat
    t = t0
    while t < D - 0.3:
        if not (drop and drop - 0.35 < t < drop):  # silence gap right before the drop
            beats.append(round(t, 3))
        t += beat
    for b in beats:
        prog = min(1.0, b / first) if b < first else 1.0
        g = 0.35 + 0.65 * prog
        both(taiko(), b, g, pan=0.15 * np.sin(b * 3))
        # off-beat ghost hits once the energy is up
        if b >= first or prog > 0.6:
            both(taiko(0.45), b + beat / 2, g * 0.6, pan=-0.2)
    # 16th ticks throughout
    t = t0
    while t < D:
        both(tick(), t, 0.5 + 0.5 * min(1, t / first), pan=0.4 * np.sin(t * 7))
        t += beat / 4
    # roll into each event
    for e in events:
        rt = e - 1.0
        step = beat / 4
        while rt < e - 0.05:
            if not (drop and e == drop and rt > drop - 0.35):
                both(taiko(0.5), rt, 0.4 + 0.6 * (1 - (e - rt)))
            rt += step
            step = max(beat / 8, step * 0.9)
        both(riser(min(3.0, e)), e - min(3.0, e), 0.5)

    for h in hits:
        both(braam(a.key_hz), h, 0.8)
        both(boom(2.5), h, 0.9)
        both(crack(), h, 0.6)
    if drop:
        both(braam(a.key_hz, 4.5), drop, 1.0)
        both(braam(a.key_hz * 0.5, 4.5), drop, 0.8)
        both(boom(4.5, 90, 24), drop, 1.3)
        both(crack(), drop, 1.0)

    L, R = reverb(L), reverb(R)
    # fade out the tail
    fo = int(1.2 * SR)
    end = int(D * SR)
    for ch in (L, R):
        ch[end - fo : end] *= np.linspace(1, 0, fo)
        ch[end:] = 0
    st = np.stack([L[:end], R[:end]], 1)
    st = np.tanh(st / (np.max(np.abs(st)) + 1e-9) * 1.6) * 0.89
    pcm = (st * 32767).astype("<i2")
    with wave.open(a.output, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(json.dumps({"beats": beats, "output": a.output}))


if __name__ == "__main__":
    main()
