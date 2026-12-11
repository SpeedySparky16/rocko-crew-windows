#!/usr/bin/env python3
"""speech_regions.py - find where a person is speaking (Silero VAD, local, no network).

Use: .venv-tools/bin/python speech_regions.py MEDIA [--out regions.json] [--threshold 0.5]
         [--min-speech 0.25] [--min-silence 0.35] [--pad 0.08]
Prints speech regions in seconds plus speech share and the longest gap. Works on any file ffmpeg can read.
Why not WhisperX's VAD: our notes say never use `--vad_method silero` there; this runs Silero by itself.
Sound that is only wind, engine or water is not speech, so it is left out: good for hunting footage.
"""
import argparse, json, subprocess, sys, shutil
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

def load_audio(path):
    cmd = [ffmpeg_path(), "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"]
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("media"); ap.add_argument("--out")
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--min-speech", type=float, default=0.25)
    ap.add_argument("--min-silence", type=float, default=0.35)
    ap.add_argument("--pad", type=float, default=0.08)
    a = ap.parse_args()
    import torch
    from silero_vad import load_silero_vad, get_speech_timestamps
    wav = load_audio(a.media)
    dur = len(wav) / 16000
    if dur < 0.2: sys.exit("no audio found")
    model = load_silero_vad()
    ts = get_speech_timestamps(torch.from_numpy(wav), model, sampling_rate=16000, threshold=a.threshold,
                               min_speech_duration_ms=int(a.min_speech*1000),
                               min_silence_duration_ms=int(a.min_silence*1000),
                               speech_pad_ms=int(a.pad*1000), return_seconds=True)
    regions = [[round(t["start"], 3), round(t["end"], 3)] for t in ts]
    speech = sum(e - s for s, e in regions)
    gaps = [regions[i+1][0] - regions[i][1] for i in range(len(regions)-1)]
    res = {"media": str(a.media), "duration": round(dur, 3), "regions": regions,
           "speech_seconds": round(speech, 2), "speech_share": round(speech / dur, 3),
           "longest_gap": round(max(gaps), 2) if gaps else 0.0,
           "lead_in": regions[0][0] if regions else round(dur, 2)}
    if a.out: Path(a.out).write_text(json.dumps(res, indent=1))
    print(f"{len(regions)} speech regions, {speech:.1f}s of {dur:.1f}s ({res['speech_share']*100:.0f}%), longest gap {res['longest_gap']}s, first speech at {res['lead_in']}s")
    for s, e in regions: print(f"  {s:8.2f} - {e:8.2f}")

if __name__ == "__main__":
    main()
