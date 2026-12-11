"""Final audio mix: voiceover from the HyperFrames render + ducked music + sfx, then -14 LUFS.

python video/mix.py video/out/render.mp4 video/out/near-miss-demo.mp4
"""
import subprocess
import sys
from pathlib import Path

B = Path(__file__).resolve().parent / "build"
src, dst = sys.argv[1], sys.argv[2]
fc = (
    "[0:a]aresample=44100,aformat=channel_layouts=stereo,asplit=2[vo][key];"
    "[1:a]volume=0.42[m];"
    # duck the music under the voice: about -18 dB while someone speaks, 0.4 s release
    "[m][key]sidechaincompress=threshold=0.015:ratio=20:attack=80:release=450:knee=4[md];"
    "[2:a]volume=1.0[fx];"
    "[md][vo][fx]amix=inputs=3:normalize=0:duration=first[mix];"
    "[mix]loudnorm=I=-14:TP=-1.5:LRA=11[out]"
)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", src, "-i", str(B / "music.wav"), "-i", str(B / "sfx.wav"),
                "-filter_complex", fc, "-map", "0:v", "-map", "[out]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", dst], check=True)
print("wrote", dst)
