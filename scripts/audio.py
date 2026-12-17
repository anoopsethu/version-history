"""Soundtrack for the video: a light jingle plus a sound for every sticker, badge and slide.

Everything is synthesised here from sine waves and noise, so there are no audio files to license or
download. Standard library only.

    python3 scripts/audio.py --events events.json --duration 72.5 --out soundtrack.wav

events.json is a list of {"t": seconds, "type": "stick" | "pop" | "whoosh"}, as the template's VH.events() gives it.
"""
from __future__ import annotations

import argparse
import array
import json
import math
import random
import wave

RATE = 32000


def note_hz(n: int) -> float:
    """MIDI note number to frequency."""
    return 440.0 * 2 ** ((n - 69) / 12)


def add(buf, start_s: float, samples):
    i0 = int(start_s * RATE)
    n = len(buf)
    for k, v in enumerate(samples):
        j = i0 + k
        if 0 <= j < n:
            buf[j] += v


# ── instruments ──────────────────────────────────────────────────────────────
def marimba(hz: float, dur: float, amp: float):
    n = int(dur * RATE)
    w1, w4 = 2 * math.pi * hz / RATE, 2 * math.pi * hz * 4 / RATE
    return [amp * math.exp(-k / RATE * 7.5) * (math.sin(w1 * k) + .25 * math.exp(-k / RATE * 30) * math.sin(w4 * k)) for k in range(n)]


def bell(hz: float, dur: float, amp: float):
    n = int(dur * RATE)
    w1, w2, w3 = (2 * math.pi * hz * m / RATE for m in (1, 2.76, 5.4))
    return [amp * math.exp(-k / RATE * 3.2) * (math.sin(w1 * k) + .35 * math.sin(w2 * k) * math.exp(-k / RATE * 6) + .12 * math.sin(w3 * k) * math.exp(-k / RATE * 12))
            for k in range(n)]


def bass(hz: float, dur: float, amp: float):
    n = int(dur * RATE)
    w = 2 * math.pi * hz / RATE
    return [amp * min(1, k / 300) * math.exp(-k / RATE * 2.2) * (math.sin(w * k) + .2 * math.sin(2 * w * k)) for k in range(n)]


def shaker(dur: float, amp: float, rnd: random.Random):
    n = int(dur * RATE)
    out, prev = [], 0.0
    for k in range(n):
        x = rnd.uniform(-1, 1)
        out.append(amp * math.exp(-k / RATE * 60) * (x - prev))     # differenced noise: bright, airy
        prev = x
    return out


def stick_sound(rnd: random.Random):
    """A sticker pressed onto paper: a soft thump, a papery snap and a tiny tack."""
    n = int(.16 * RATE)
    f0 = rnd.uniform(150, 185)
    out, prev, phase = [], 0.0, 0.0
    for k in range(n):
        tt = k / RATE
        f = f0 * (1 - .45 * min(1, tt / .06))
        phase += 2 * math.pi * f / RATE
        thump = .9 * math.exp(-tt * 38) * math.sin(phase)
        x = rnd.uniform(-1, 1)
        snap = .55 * math.exp(-tt * 140) * (x - prev)
        prev = x
        tack = .18 * math.exp(-tt * 90) * math.sin(2 * math.pi * 2100 * tt)
        out.append(thump + snap + tack)
    return out


def pop_sound(rnd: random.Random):
    n = int(.09 * RATE)
    f0 = rnd.uniform(620, 720)
    out, phase = [], 0.0
    for k in range(n):
        tt = k / RATE
        phase += 2 * math.pi * f0 * (1 + .6 * min(1, tt / .05)) / RATE
        out.append(.5 * math.exp(-tt * 45) * math.sin(phase))
    return out


def whoosh_sound(rnd: random.Random):
    n = int(.5 * RATE)
    out, lp = [], 0.0
    for k in range(n):
        tt = k / RATE
        env = math.sin(math.pi * tt / .5) ** 2
        a = .02 + .25 * env                       # the filter opens and closes with the swell
        lp += a * (rnd.uniform(-1, 1) - lp)
        out.append(.35 * env * lp)
    return out


# ── the jingle: I–V–vi–IV in C, marimba arpeggios, a bell tune, soft bass and a shaker ──
def jingle(duration: float, buf, rnd: random.Random):
    bpm = 108
    beat = 60 / bpm
    chords = [(60, 64, 67), (55, 59, 62), (57, 60, 64), (53, 57, 60)]           # C, G, Am, F
    tune = [(76, 1), (79, 1), (81, 1), (79, 1), (74, 1), (76, 1), (79, 2), (72, 1), (76, 1), (79, 1), (81, 1), (79, 2), (76, 2)]
    bar = 4 * beat
    t, n_bar = 0.0, 0
    while t < duration:
        root = chords[n_bar % 4]
        add(buf, t, bass(note_hz(root[0] - 24), bar * .95, .22))
        pattern = [root[0], root[1], root[2], root[0] + 12, root[2], root[1], root[2], root[0] + 12]
        for k, nn in enumerate(pattern):
            add(buf, t + k * beat / 2, marimba(note_hz(nn), beat * 1.2, .11))
        for k in range(8):
            if k % 2:
                add(buf, t + k * beat / 2, shaker(.08, .05, rnd))
        if (n_bar // 4) % 2 == 1 and n_bar % 4 == 0:                            # the bell tune every other phrase
            tb = t
            for nn, length in tune:
                add(buf, tb, bell(note_hz(nn), beat * length * 1.6, .09))
                tb += beat * length / 2
        t += bar
        n_bar += 1


def build(events, duration: float, out_path: str):
    rnd = random.Random(2026)
    n = int((duration + .6) * RATE)
    music = array.array("f", [0.0]) * n
    jingle(duration, music, rnd)
    # gentle fade in and out
    fin, fout = int(.6 * RATE), int(1.8 * RATE)
    for k in range(min(fin, n)):
        music[k] *= k / fin
    for k in range(min(fout, n)):
        music[n - 1 - k] *= k / fout
    sfx = array.array("f", [0.0]) * n
    makers = {"stick": stick_sound, "pop": pop_sound, "whoosh": whoosh_sound}
    gains = {"stick": .55, "pop": .32, "whoosh": .28}
    for ev in events:
        mk = makers.get(ev.get("type"))
        if mk:
            add(sfx, float(ev["t"]), [v * gains[ev["type"]] for v in mk(rnd)])
    mix = [music[k] + sfx[k] for k in range(n)]
    peak = max(1e-6, max(abs(v) for v in mix))
    scale = .89 / peak if peak > .89 else 1.0
    pcm = array.array("h", (int(max(-1, min(1, v * scale)) * 32767) for v in mix))
    with wave.open(out_path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(pcm.tobytes())
    return out_path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--events", required=True)
    ap.add_argument("--duration", type=float, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    with open(a.events) as f:
        events = json.load(f)
    build(events, a.duration, a.out)
    print(f"soundtrack: {len(events)} sounds, {a.duration:.1f}s → {a.out}")


if __name__ == "__main__":
    main()
