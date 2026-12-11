#!/usr/bin/env python3
"""Genera SFX y música 100 % por código (sin samples de terceros, sin licencias).
Uso: python3 scripts/audio.py [--seconds 10] [--bpm 120]
Salida: public/sfx/*.wav y public/music/bed.wav (48 kHz, estéreo, 16 bits)."""
import argparse
import pathlib
import wave

import numpy as np

SR = 48000
ROOT = pathlib.Path(__file__).resolve().parent.parent
rng = np.random.default_rng(7)


def t(sec):
    return np.arange(int(sec * SR)) / SR


def env(n, a=0.005, d=0.2, curve=4.0):
    """Ataque lineal + caída exponencial."""
    x = np.arange(n) / SR
    att = np.clip(x / max(a, 1e-4), 0, 1)
    dec = np.exp(-curve * np.clip(x - a, 0, None) / max(d, 1e-4))
    return att * dec


def lowpass(x, cutoff):
    """Filtro de un polo (suave)."""
    a = np.exp(-2 * np.pi * cutoff / SR)
    y = np.empty_like(x)
    acc = 0.0
    for i, v in enumerate(x):
        acc = (1 - a) * v + a * acc
        y[i] = acc
    return y


def bandnoise(n, lo, hi):
    w = rng.standard_normal(n)
    return lowpass(w, hi) - lowpass(w, lo)


def stereo(x, width=0.0, pan=0.0):
    l = x * (1 - max(pan, 0)) ; r = x * (1 + min(pan, 0))
    if width:
        d = int(SR * 0.012 * width)
        r = np.concatenate([np.zeros(d), r[:-d]]) if d else r
    return np.stack([l, r], axis=1)


def save(path, x, peak=0.89):
    if x.ndim == 1:
        x = stereo(x)
    m = np.max(np.abs(x)) or 1
    x = x / m * peak
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((x * 32767).astype("<i2").tobytes())


# ------------------------------------------------------------------ SFX
def whoosh(dur=0.55, rise=0.6):
    n = int(dur * SR); x = t(dur)
    sweep = np.interp(x, [0, dur * rise, dur], [300, 3800, 900])
    out = np.zeros(n); w = rng.standard_normal(n); acc = 0.0
    for i in range(n):  # filtro paso bajo con corte que barre
        a = np.exp(-2 * np.pi * sweep[i] / SR); acc = (1 - a) * w[i] + a * acc; out[i] = acc
    shape = np.sin(np.pi * np.clip(x / dur, 0, 1)) ** 1.6
    return stereo(out * shape, width=1.0)


def pop(freq=900, dur=0.12):
    x = t(dur); f = freq * np.exp(-x * 18)
    ph = 2 * np.pi * np.cumsum(f) / SR
    return np.sin(ph) * env(len(x), 0.002, 0.05, 5)


def tap(dur=0.06):
    n = int(dur * SR)
    return bandnoise(n, 1500, 6000) * env(n, 0.0008, 0.012, 6) + 0.4 * pop(1800, dur)


def tick(freq=2400, dur=0.05):
    x = t(dur)
    return np.sin(2 * np.pi * freq * x) * env(len(x), 0.001, 0.02, 6)


def chime(base=1046.5, dur=1.4):
    """Campanita de éxito: arpegio mayor con parciales inarmónicos suaves."""
    out = np.zeros(int(dur * SR))
    for k, mult in enumerate([1, 1.25, 1.5, 2.0]):
        start = int(k * 0.07 * SR); x = t(dur - k * 0.07)
        f = base * mult
        tone = (np.sin(2 * np.pi * f * x) + 0.35 * np.sin(2 * np.pi * f * 2.76 * x) + 0.18 * np.sin(2 * np.pi * f * 5.4 * x))
        out[start:start + len(x)] += tone * env(len(x), 0.003, 0.5, 3.5) * (0.9 - 0.12 * k)
    return stereo(out, width=0.6)


def sparkle(dur=0.9):
    out = np.zeros(int(dur * SR))
    for _ in range(14):
        s = int(rng.uniform(0, dur - 0.15) * SR); f = rng.uniform(2500, 6500); x = t(0.12)
        out[s:s + len(x)] += np.sin(2 * np.pi * f * x) * env(len(x), 0.001, 0.05, 5) * rng.uniform(0.2, 0.6)
    return stereo(out * np.linspace(1, 0.4, len(out)), width=1.0)


def notify():
    a = pop(1318, 0.14); b = pop(1760, 0.18); out = np.zeros(int(0.32 * SR))
    out[:len(a)] += a; s = int(0.09 * SR); out[s:s + len(b)] += b
    return out


def impact(dur=1.2):
    x = t(dur); f = 120 * np.exp(-x * 7) + 38
    body = np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(x), 0.002, 0.45, 3)
    click = bandnoise(len(x), 800, 7000) * env(len(x), 0.0005, 0.02, 6) * 0.5
    return stereo(body + click, width=0.3)


def riser(dur=1.0):
    n = int(dur * SR); x = t(dur)
    f = np.interp(x, [0, dur], [200, 1800]); tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.25
    noise = bandnoise(n, 800, 6000) * 0.6
    return stereo((tone + noise) * (x / dur) ** 2.2, width=1.0)


# ------------------------------------------------------------------ música
def note_hz(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def pad(freqs, dur):
    x = t(dur); out = np.zeros(len(x))
    for f in freqs:
        for det in (-0.12, 0.0, 0.11):  # coro ligero
            ff = f * 2 ** (det / 12)
            out += np.sin(2 * np.pi * ff * x) + 0.3 * np.sin(2 * np.pi * 2 * ff * x)
    shape = np.minimum(1, x / 0.25) * np.minimum(1, (dur - x) / 0.3)
    return lowpass(out * shape, 2200)


def kick():
    x = t(0.35); f = 140 * np.exp(-x * 22) + 45
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(len(x), 0.001, 0.22, 3)


def hat():
    n = int(0.06 * SR); return bandnoise(n, 6000, 14000) * env(n, 0.0005, 0.03, 6)


def clap():
    n = int(0.18 * SR); out = np.zeros(n); b = bandnoise(n, 900, 4000)
    for k, off in enumerate([0, 0.011, 0.022]):
        s = int(off * SR); out[s:] += b[: n - s] * env(n - s, 0.0005, 0.06 if k == 2 else 0.01, 5)
    return out


def pluck(f, dur=0.35):
    x = t(dur)
    return (np.sin(2 * np.pi * f * x) + 0.4 * np.sin(2 * np.pi * 2 * f * x) + 0.15 * np.sin(2 * np.pi * 3 * f * x)) * env(len(x), 0.002, 0.12, 4)


def music(seconds, bpm, drop=0.0):
    beat = 60 / bpm; n = int(seconds * SR); L = np.zeros(n); R = np.zeros(n)
    # Do mayor luminoso: Cmaj9 – Am9 – Fmaj9 – G6 (un acorde por compás de 4 tiempos)
    prog = [[48, 55, 59, 62, 64], [45, 52, 55, 59, 60], [41, 48, 52, 55, 57], [43, 50, 55, 59, 64]]
    bar = 4 * beat; i = 0; pos = 0.0
    while pos < seconds:
        chord = [note_hz(m) for m in prog[i % 4]]; d = min(bar, seconds - pos)
        p = pad(chord, d) * 0.06; s = int(pos * SR)
        L[s:s + len(p)] += p; R[s:s + len(p)] += p
        bass = np.sin(2 * np.pi * note_hz(prog[i % 4][0] - 12) * t(d)) * 0.16 * np.minimum(1, t(d) / 0.02)
        L[s:s + len(bass)] += bass; R[s:s + len(bass)] += bass
        pos += bar; i += 1
    k, h, c = kick() * 0.55, hat() * 0.10, clap() * 0.22
    nb = int(seconds / beat)
    for b in range(nb):
        s = int(b * beat * SR)
        tb = b * beat
        if tb >= max(drop, 2 * beat) and tb < seconds - 1.6:  # entra el ritmo en el drop
            L[s:s + len(k)] += k[: n - s]; R[s:s + len(k)] += k[: n - s]
            if b % 2 == 1:
                L[s:s + len(c)] += c[: n - s] * 0.9; R[s:s + len(c)] += c[: n - s]
        for off, pan in ((0.5, 0.8), (0.75, 1.2)):
            hs = int((b + off) * beat * SR)
            if hs + len(h) < n and b >= 1:
                L[hs:hs + len(h)] += h * pan; R[hs:hs + len(h)] += h * (2 - pan)
    # melodía de plucks (arpegio del acorde) a corcheas después del drop
    if drop:
        step = beat / 2; k = 0; tt = drop
        while tt < seconds - 2.0:
            bar_i = int(tt // bar) % 4; notes = prog[bar_i][1:] + [prog[bar_i][2] + 12]
            pat = [0, 2, 1, 3, 2, 4, 1, 3]
            m = notes[pat[k % 8] % len(notes)] + 12
            pl = pluck(note_hz(m)) * 0.07; s0 = int(tt * SR); e = min(n, s0 + len(pl))
            pan = 0.7 if k % 2 else 1.3
            L[s0:e] += pl[: e - s0] * pan; R[s0:e] += pl[: e - s0] * (2 - pan)
            tt += step; k += 1
    fade = np.minimum(1, np.minimum(np.arange(n) / (0.4 * SR), (n - np.arange(n)) / (0.6 * SR)))
    return np.stack([L * fade, R * fade], axis=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--seconds", type=float, default=10); ap.add_argument("--bpm", type=float, default=120); ap.add_argument("--drop", type=float, default=0); ap.add_argument("--out", default="bed")
    a = ap.parse_args()
    sfx = ROOT / "public" / "sfx"
    save(sfx / "whoosh.wav", whoosh()); save(sfx / "whoosh-short.wav", whoosh(0.35, 0.5))
    save(sfx / "pop.wav", pop()); save(sfx / "pop-hi.wav", pop(1400, 0.1)); save(sfx / "tap.wav", tap())
    save(sfx / "tick.wav", tick(), 0.5); save(sfx / "chime.wav", chime()); save(sfx / "sparkle.wav", sparkle(), 0.6)
    save(sfx / "notify.wav", notify()); save(sfx / "impact.wav", impact()); save(sfx / "riser.wav", riser())
    save(ROOT / "public" / "music" / f"{a.out}.wav", music(a.seconds, a.bpm, a.drop), 0.8)
    print("listo:", sorted(p.name for p in sfx.iterdir()), "+ music/bed.wav")
