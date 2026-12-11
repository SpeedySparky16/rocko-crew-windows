import json
"""List picture shots shorter than 0.5 s in a finished render (measured from the frames)."""
import subprocess, sys
import numpy as np
FF = json.load(open(__file__.rsplit("styles", 1)[0] + "config.json"))["ffmpeg"]
FPS = 30000 / 1001
raw = subprocess.run([FF, "-v", "error", "-i", sys.argv[1], "-vf", "scale=96:54,format=gray", "-f", "rawvideo", "-"],
                     capture_output=True, check=True).stdout
a = np.frombuffer(raw, np.uint8).reshape(-1, 54, 96).astype(float)
d = np.abs(np.diff(a, axis=0)).mean((1, 2))
cuts = [i + 1 for i in range(len(d)) if d[i] > 12 and d[i] > 2.5 * np.median(d[max(0, i - 8):i + 9]) + 4]
for x, y in zip(cuts, cuts[1:]):
    if y - x < 15:
        print(f"{x / FPS:7.2f}s frame {x} lasts {y - x}f  jump {d[x-1]:.0f}/{d[y-1]:.0f}")
