#!/usr/bin/env python3
"""audio_clean.py - wind, rumble and hiss cleanup for outdoor voice, plus a measured before/after.

Use: python3 audio_clean.py IN OUT [--strength light|normal|strong] [--measure]
Pure ffmpeg (the crew's, from config.json): high-pass for wind rumble, FFT denoise with adaptive noise tracking,
gentle gate for the gaps. Video stream is copied untouched. Never touches the original.
--measure reports the noise floor (quietest 10% of 50 ms blocks, dBFS) and loudness before and after, so a
change is a number, not a feeling. A speech-safe check: speech level may drop at most 1.5 dB or it says so.
Presets are starting points: listen to the result; strong can make voices watery.
"""
import argparse, json, re, shutil, subprocess, sys
from pathlib import Path
import numpy as np

def ffmpeg_path():
    cfg = Path(__file__).with_name("config.json")
    if cfg.exists():
        try:
            p = json.loads(cfg.read_text()).get("ffmpeg")
            if p and Path(p).exists(): return p
        except Exception: pass
    return shutil.which("ffmpeg") or "ffmpeg"

PRESETS = {
    "light":  "highpass=f=70,afftdn=nr=8:nf=-45:tn=1,agate=threshold=0.01:ratio=1.6:attack=20:release=250",
    "normal": "highpass=f=90,afftdn=nr=14:nf=-42:tn=1,agate=threshold=0.02:ratio=2.2:attack=15:release=250",
    "strong": "highpass=f=110,afftdn=nr=22:nf=-38:tn=1,afftdn=nr=8:nf=-40,agate=threshold=0.03:ratio=3:attack=10:release=200",
}

def decode(path):
    raw = subprocess.run([ffmpeg_path(), "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)

def stats(path):
    x = decode(path)
    n = 800  # 50 ms
    k = len(x) // n
    rms = np.sqrt((x[:k*n].reshape(k, n) ** 2).mean(axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    floor = float(np.percentile(db, 10)); speech = float(np.percentile(db, 90))
    return {"noise_floor_db": round(floor, 1), "loud_blocks_db": round(speech, 1), "range_db": round(speech - floor, 1)}

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"); ap.add_argument("out")
    ap.add_argument("--strength", choices=PRESETS, default="normal")
    ap.add_argument("--measure", action="store_true")
    a = ap.parse_args()
    if Path(a.inp).resolve() == Path(a.out).resolve(): sys.exit("output must be a different file than the original")
    ff = ffmpeg_path()
    has_video = b"Video:" in subprocess.run([ff, "-i", a.inp], capture_output=True).stderr
    cmd = [ff, "-v", "error", "-y", "-i", a.inp, "-af", PRESETS[a.strength]]
    acodec = ["-c:a", "pcm_s16le"] if a.out.lower().endswith(".wav") else ["-c:a", "aac", "-b:a", "256k"]
    cmd += (["-c:v", "copy"] if has_video else ["-vn"]) + acodec + [a.out]
    subprocess.run(cmd, check=True)
    print(f"wrote {a.out} ({a.strength})")
    if a.measure:
        b, c = stats(a.inp), stats(a.out)
        print("before", b); print("after ", c)
        d_floor = round(b["noise_floor_db"] - c["noise_floor_db"], 1)
        d_loud = round(c["loud_blocks_db"] - b["loud_blocks_db"], 1)
        print(f"noise floor lowered by {d_floor} dB; voice level changed {d_loud:+} dB")
        if d_loud < -1.5: print("WARNING: voice dropped more than 1.5 dB, use a lighter strength and listen")
        if d_floor < 3: print("NOTE: under 3 dB of cleanup, barely audible; try a stronger preset only if the noise bothers you")

if __name__ == "__main__":
    main()
