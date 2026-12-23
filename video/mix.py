"""Final audio mix: voiceover from the HyperFrames render + ducked music + sfx, then -14 LUFS.

python video/mix.py video/out/render.mp4 video/out/near-miss-demo.mp4

The music is ducked by sentence timing, not by a compressor: from 0.15 s before each
voice clip in hf/index.html starts until 0.3 s after it ends, the music sits 18 dB
lower, with 0.4 s ramps. A compressor let the music jump back up in the pauses
between words.
"""
import re
import subprocess
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

HERE = Path(__file__).resolve().parent
B = HERE / "build"
DUCK_DB, PRE, POST, RAMP = -18.0, 0.15, 0.3, 0.4

src, dst = sys.argv[1], sys.argv[2]
html = (HERE / "hf" / "index.html").read_text(encoding="utf-8")
clips = [(float(s), float(d)) for s, d in
         re.findall(r'<audio id="vo\d+"[^>]*data-start="([\d.]+)" data-duration="([\d.]+)"', html)]

music, sr = sf.read(B / "music.wav", always_2d=True)
t = np.arange(len(music)) / sr
target = np.zeros(len(music))  # 1 while ducked
for s, d in clips:
    target[(t >= s - PRE) & (t <= s + d + POST)] = 1.0
# smooth the on/off mask into ramps of RAMP seconds
k = max(1, int(RAMP * sr))
padded = np.pad(target, (k // 2, k - k // 2 - 1), mode="edge")
c = np.concatenate([[0.0], np.cumsum(padded)])
env = (c[k:] - c[:-k]) / k  # moving average, same length as target
gain = 10 ** (DUCK_DB * env / 20)
ducked = B / "music_ducked.wav"
sf.write(ducked, music * gain[:, None] * 0.42, sr)

fc = (
    "[0:a]aresample=44100,aformat=channel_layouts=stereo[vo];"
    "[1:a]aresample=44100,aformat=channel_layouts=stereo[m];"
    "[2:a]aresample=44100,aformat=channel_layouts=stereo[fx];"
    "[m][vo][fx]amix=inputs=3:normalize=0:duration=first[mix];"
    "[mix]loudnorm=I=-14:TP=-1.5:LRA=11[out]"
)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-i", str(ducked), "-i", str(B / "sfx.wav"),
                "-filter_complex", fc, "-map", "0:v", "-map", "[out]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", dst], check=True)
print("wrote", dst)
