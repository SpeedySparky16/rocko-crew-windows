#!/usr/bin/env python3
"""Create (or show) an episode folder: python3 episode.py <Brand> <Series> <Episode name>
Folders land in ./outputs/2_Productions/<Brand>/<Series>/<date>_<Episode>/ (change BASE to use another drive)."""
import re, sys, time
from pathlib import Path

BASE = Path(__file__).resolve().parent / "outputs"
PARTS = ("1_Working", "2_Exports", "3_Finals", "4_Reels", "5_Thumbnails")

if len(sys.argv) < 4:
    sys.exit(__doc__)
clean = lambda s: re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_")
series = BASE / "2_Productions" / clean(sys.argv[1]) / clean(sys.argv[2])
name = clean(" ".join(sys.argv[3:]))
found = sorted(series.glob(f"*_{name}")) if series.is_dir() else []
episode = found[-1] if found else series / f"{time.strftime('%Y-%m-%d')}_{name}"
for part in PARTS:
    (episode / part).mkdir(parents=True, exist_ok=True)
print(episode)
