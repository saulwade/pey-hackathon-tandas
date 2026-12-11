#!/usr/bin/env python3
"""Música v2 compuesta sobre el mismo mapa de compases que src/Main.tsx (120 BPM, 1 compás = 2 s).
Secciones: intro 0-5 (sin batería, filtrada, build en compás 4) · DROP en 5 · completo 5-17 ·
ruptura 17-19 (golpes en los tiempos 0,2,4,6) · completo 19-24 · golpe final en 24 · cola hasta 26.
Uso: python3 scripts/music_v2.py  →  public/music/v2.wav"""
import sys, pathlib
sys.path.insert(0, str(pathlib.Path(__file__).parent))
import numpy as np
from audio import SR, ROOT, t, env, lowpass, bandnoise, save, note_hz, kick, hat, clap, pluck, impact, riser

BPM = 120; BEAT = 60 / BPM; BAR = 4 * BEAT
BARS = 26; DROP = 5; BREAK = (17, 19); END_HIT = 24
N = int((BARS * BAR + 1.0) * SR)
L = np.zeros(N); R = np.zeros(N)
PROG = [[48, 55, 59, 62, 64], [45, 52, 55, 59, 60], [41, 48, 52, 55, 57], [43, 50, 55, 59, 64]]  # Cmaj9 Am9 Fmaj9 G6


def add(x, at, gain=1.0, pan=0.0):
    s = int(at * SR)
    if s >= N: return
    if x.ndim == 2: l, r = x[:, 0], x[:, 1]
    else: l = r = x
    e = min(N, s + len(l))
    L[s:e] += l[: e - s] * gain * (1 - max(pan, 0)); R[s:e] += r[: e - s] * gain * (1 + min(pan, 0))


def bar_of(sec): return int(sec // BAR)
def full(b): return DROP <= b < END_HIT and not (BREAK[0] <= b < BREAK[1])


# ── pads (una vez por compás), con filtro que se abre en el intro
for b in range(BARS):
    ch = [note_hz(m) for m in PROG[b % 4]]; x = t(BAR)
    p = np.zeros(len(x))
    for f in ch:
        for det in (-0.1, 0, 0.1):
            ff = f * 2 ** (det / 12); p += np.sin(2 * np.pi * ff * x) + 0.25 * np.sin(2 * np.pi * 2 * ff * x)
    cutoff = 700 + 2300 * min(1, b / DROP) if b < DROP else 3200
    p = lowpass(p * np.minimum(1, x / 0.08) * np.minimum(1, (BAR - x) / 0.05 + 0.0), cutoff)
    if b >= END_HIT: p *= np.exp(-x * 0.6) * (1 if b == END_HIT else 0.4)
    add(p * 0.05, b * BAR)

# ── sidechain: los pads "respiran" con el kick en secciones completas
gain = np.ones(N)
for b in range(BARS):
    if full(b):
        for k in range(4):
            s0 = int((b * BAR + k * BEAT) * SR); seg = np.arange(int(BEAT * SR)) / SR
            g = 1 - 0.55 * np.exp(-seg / 0.11); e = min(N, s0 + len(g)); gain[s0:e] = g[: e - s0]
L *= gain; R *= gain

# ── bajo: raíz en corcheas sincopadas después del drop
for b in range(DROP, END_HIT):
    root = note_hz(PROG[b % 4][0] - 12)
    hits = [0, 1.5, 2, 3.5] if full(b) else [0, 2]
    for h in hits:
        x = t(BEAT * 0.9); y = np.sin(2 * np.pi * root * x) + 0.3 * np.sin(2 * np.pi * root * 2 * x)
        add(lowpass(y * env(len(x), 0.004, 0.35, 2.5), 900) * 0.2, b * BAR + h * BEAT)

# ── batería
K, H, CL = kick(), hat(), clap()
for b in range(BARS):
    for k in range(4):
        at = b * BAR + k * BEAT
        if full(b):
            add(K, at, 0.6)
            if k in (1, 3): add(CL, at, 0.22, 0.05)
            add(H, at + BEAT / 2, 0.1, 0.3); add(H, at + 3 * BEAT / 4, 0.05, -0.3)
        elif b < DROP and b >= 2:
            add(H, at + BEAT / 2, 0.05 + 0.02 * b, 0.2)   # el intro se va llenando
# build: redoble de clap que acelera en el compás 4 y en el final de la ruptura
for start, n in ((4 * BAR, 16), ((BREAK[1] - 0.5) * BAR, 8)):
    for i in range(n):
        add(CL, start + i * (BAR if n == 16 else BAR / 2) / n, 0.06 + 0.12 * i / n)

# ── golpes de la ruptura (tiempos 0,2,4,6) = cada frase "Sin…"
for i in range(4):
    at = BREAK[0] * BAR + i * 2 * BEAT
    add(K, at, 0.75); add(impact(0.9), at, 0.25)
    ch = PROG[(BREAK[0] + i // 2) % 4]
    stab = sum(np.sin(2 * np.pi * note_hz(m + 12) * t(0.5)) for m in ch[1:]) * env(int(0.5 * SR), 0.003, 0.25, 4)
    add(lowpass(stab, 4000) * 0.06, at)

# ── melodía de plucks en secciones completas
pat = [0, 2, 1, 3, 2, 4, 1, 3]
for b in range(DROP, END_HIT):
    if not full(b): continue
    notes = PROG[b % 4][1:] + [PROG[b % 4][2] + 12]
    for k in range(8):
        m = notes[pat[k] % len(notes)] + 12
        add(pluck(note_hz(m)) * 0.06, b * BAR + k * BEAT / 2, 1, 0.3 if k % 2 else -0.3)

# ── transiciones: riser al drop y al final de la ruptura; golpes en drop y logo
add(riser(BAR), (DROP - 1) * BAR, 0.35)
add(riser(BAR / 2), (BREAK[1] - 0.5) * BAR, 0.3)
for hit in (DROP, BREAK[1], END_HIT):
    add(impact(1.6), hit * BAR, 0.5 if hit != BREAK[1] else 0.3)

fade = np.minimum(1, np.minimum(np.arange(N) / (0.2 * SR), (N - np.arange(N)) / (1.2 * SR)))
save(ROOT / "public" / "music" / "v2.wav", np.stack([L * fade, R * fade], axis=1), 0.85)
print("listo: public/music/v2.wav", f"{N / SR:.1f} s")
