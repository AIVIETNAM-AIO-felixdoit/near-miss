"""Synthesises the background music and sound effects for the demo video.

python video/music.py  -> video/build/music.wav, video/build/sfx.wav
Reads video/build/timing.json (written by make_hf.py) for the length and cue times.
Everything is generated here, so there is no licence to worry about.
"""
import json
import wave
from pathlib import Path

import numpy as np

B = Path(__file__).resolve().parent / "build"
T = json.loads((B / "timing.json").read_text())
SR = 44100
DUR = T["total"] + 0.5
N = int(SR * DUR)
t = np.arange(N) / SR
rng = np.random.default_rng(11)


def write(path, x):
    x = np.clip(x, -1, 1)
    st = np.stack([x, x], axis=1) if x.ndim == 1 else x
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((st * 32767).astype("<i2").tobytes())


def place(buf, sig, at, gain=1.0):
    i = int(at * SR)
    if i >= len(buf):
        return
    j = min(len(buf), i + len(sig))
    buf[i:j] += sig[: j - i] * gain


def note(freq, length, decay=3.5, bright=0.35):
    n = int(length * SR)
    tt = np.arange(n) / SR
    env = np.exp(-decay * tt) * np.minimum(1, tt / 0.004)
    # marimba-ish: fundamental + a quiet 4th harmonic that dies fast
    return env * (np.sin(2 * np.pi * freq * tt) + bright * np.exp(-12 * tt) * np.sin(2 * np.pi * freq * 4 * tt))


def midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


BPM = 96
beat = 60 / BPM
# C - Am - F - G, two bars each, 4/4
CHORDS = [[48, 52, 55], [45, 48, 52], [41, 45, 48], [43, 47, 50]]
ARP = [0, 1, 2, 1, 2, 0, 2, 1]  # chord-tone pattern per 8th note
music = np.zeros(N)
pad = np.zeros(N)
bar = 4 * beat
nbars = int(DUR / bar) + 1
for b in range(nbars):
    ch = CHORDS[(b // 2) % 4]
    t0 = b * bar
    # soft pad: three detuned sines with slow attack
    seg = int(bar * SR)
    tt = np.arange(seg) / SR
    env = np.minimum(1, tt / 0.6) * np.minimum(1, (bar - tt) / 0.6)
    p = sum(np.sin(2 * np.pi * midi(m + 12) * tt) + 0.5 * np.sin(2 * np.pi * midi(m + 12) * 1.003 * tt) for m in ch)
    place(pad, p * env * 0.05, t0)
    # bass on beats 1 and 3
    for k in (0, 2):
        place(music, note(midi(ch[0] - 12), 1.2, decay=2.5, bright=0.1), t0 + k * beat, 0.32)
    # marimba arpeggio in 8ths, an octave up
    for k in range(8):
        m = ch[ARP[k]] + 24
        place(music, note(midi(m), 0.6, decay=5.5), t0 + k * beat / 2, 0.16 if k % 2 == 0 else 0.11)
    # light shaker on off-beats
    for k in range(8):
        n = int(0.05 * SR)
        hh = rng.standard_normal(n) * np.exp(-np.arange(n) / SR * 90)
        hh = np.diff(hh, prepend=0)  # crude high-pass
        place(music, hh, t0 + k * beat / 2 + beat / 4, 0.035)

music = music + pad
# fade in/out
fade = np.minimum(1, t / 1.5) * np.minimum(1, (DUR - t) / 2.5)
music *= fade
music /= np.max(np.abs(music)) + 1e-9
music *= 0.5

# ------------------------------------------------------------ sfx
sfx = np.zeros(N)


def pop(freq=880, length=0.18):
    n = int(length * SR)
    tt = np.arange(n) / SR
    f = freq * (1 + 0.6 * np.exp(-tt * 40))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tt * 22)


def whoosh(length=0.7):
    n = int(length * SR)
    tt = np.arange(n) / SR
    x = rng.standard_normal(n)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    X *= np.exp(-((f - 1200) / 900) ** 2)
    x = np.fft.irfft(X, n)
    env = np.sin(np.pi * tt / length) ** 2
    return x / (np.max(np.abs(x)) + 1e-9) * env


def chime():
    return sum(note(midi(m), 1.6, decay=2.2, bright=0.2) * g for m, g in [(72, 1), (76, 0.8), (79, 0.7), (84, 0.5)])


sc = T["scenes"]
# scene transitions
for sid in ["problem", "numbers", "demo", "how", "outro"]:
    place(sfx, whoosh(), sc[sid]["start"] - 0.1, 0.12)
# intro: the first missed train and the cascade of -1 tags
intro = sc["intro"]
c = intro["cues"]
place(sfx, pop(520), intro["start"] + c[1][0] + 1.3, 0.25)
step = ((c[2][0] + c[2][1]) - c[2][0] + 0.6) / 9
for i in range(9):
    place(sfx, pop(620 + 25 * i, 0.12), intro["start"] + c[2][0] + 0.2 + i * step + 0.3, 0.14)
# title chimes
place(sfx, chime(), intro["start"] + c[2][0] + c[2][1] + 0.8, 0.12)
place(sfx, chime(), sc["outro"]["start"] + 0.3, 0.12)
# "Near Miss" reveal in the problem scene
pc = sc["problem"]["cues"]
place(sfx, chime(), sc["problem"]["start"] + pc[2][0] + pc[2][1] - 1.4, 0.10)

write(B / "music.wav", music)
write(B / "sfx.wav", sfx)
print("music", round(DUR, 2), "s")
