"""Shared helpers for the rebuild-video scripts: probe, frame reading, cut scoring, SSIM.

Run the scripts with "$MEDIA_PY" after `source <EditCrew>/addons/env.sh` (numpy, opencv, pillow live there).
"""
import json
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path

try:
    import numpy as np
    import cv2
except ImportError:
    sys.exit('numpy/opencv missing: source addons/env.sh and run this script with "$MEDIA_PY"')

EC = Path(__file__).resolve().parents[4]          # .../EditCrew (this file lives in .claude/skills/rebuild-video/scripts)
FULL_FFMPEG = Path("/opt/homebrew/opt/ffmpeg-full/bin")   # the system ffprobe is broken (registry); prefer the full build


def _tool(name):
    p = FULL_FFMPEG / name
    if p.exists():
        return str(p)
    found = shutil.which(name)
    if not found:
        sys.exit(f"{name} not found: source addons/env.sh first")
    return found


FFMPEG, FFPROBE = _tool("ffmpeg"), _tool("ffprobe")

NTSC = {Fraction(24000, 1001): "23.976", Fraction(30000, 1001): "29.97", Fraction(48000, 1001): "47.952",
        Fraction(60000, 1001): "59.94", Fraction(120000, 1001): "119.88"}


def run(cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True, **kw)
    if r.returncode != 0:
        sys.exit(f"command failed: {' '.join(map(str, cmd))}\n{r.stderr.strip()[-1500:]}")
    return r


def frac(text):
    """'30000/1001' or '1:1' -> Fraction (None for 0/0, 0:1 or empty)."""
    text = (text or "").replace(":", "/")
    if not text or text.startswith("0/") or text == "0" or text.endswith("/0"):
        return None
    return Fraction(text)


def fps_name(f):
    if f is None:
        return "unknown"
    if f in NTSC:
        return f"{NTSC[f]} (NTSC {f.numerator}/{f.denominator})"
    return f"{float(f):g}" if f.denominator == 1 else f"{float(f):.4f} ({f.numerator}/{f.denominator})"


def probe(path):
    """Size, exact frame rate, duration, frame count and audio of a media file."""
    path = Path(path).resolve()
    if not path.exists():
        sys.exit(f"no such file: {path}")
    r = run([FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", "-count_packets", path])
    data = json.loads(r.stdout)
    fmt = data.get("format", {})
    out = {"file": str(path), "container": fmt.get("format_name"), "duration": float(fmt.get("duration") or 0),
           "size_bytes": int(fmt.get("size") or 0), "video": None, "audio": None}
    v = next((s for s in data["streams"] if s.get("codec_type") == "video"
              and not s.get("disposition", {}).get("attached_pic")), None)
    a = next((s for s in data["streams"] if s.get("codec_type") == "audio"), None)
    if v:
        r_fps, avg_fps = frac(v.get("r_frame_rate")), frac(v.get("avg_frame_rate"))
        fps = r_fps or avg_fps
        rot = 0
        for sd in v.get("side_data_list", []) or []:
            if "rotation" in sd:
                rot = int(round(float(sd["rotation"])))
        rot = rot or int(v.get("tags", {}).get("rotate", 0) or 0)
        w, h = int(v["width"]), int(v["height"])
        sar = frac(v.get("sample_aspect_ratio")) or Fraction(1)
        dw = int(round(w * sar)) if sar != 1 else w
        dw, dh = (h, dw) if abs(rot) % 180 == 90 else (dw, h)
        frames = int(v.get("nb_read_packets") or v.get("nb_frames") or 0)
        vdur = float(v.get("duration") or 0) or out["duration"]
        out["video"] = {
            "codec": v.get("codec_name"), "pix_fmt": v.get("pix_fmt"), "width": w, "height": h,
            "display_width": dw, "display_height": dh, "rotation": rot, "sar": str(sar),
            "fps": f"{fps.numerator}/{fps.denominator}" if fps else None, "fps_float": float(fps) if fps else None,
            "fps_name": fps_name(fps), "avg_fps": f"{avg_fps.numerator}/{avg_fps.denominator}" if avg_fps else None,
            "vfr": bool(r_fps and avg_fps and abs(float(r_fps) - float(avg_fps)) > 0.01),
            "frames": frames, "duration": vdur, "frames_duration": float(frames / fps) if fps and frames else None,
            "start_time": float(v.get("start_time") or 0),
        }
    if a:
        out["audio"] = {"codec": a.get("codec_name"), "sample_rate": int(a.get("sample_rate") or 0),
                        "channels": int(a.get("channels") or 0), "duration": float(a.get("duration") or 0),
                        "start_time": float(a.get("start_time") or 0)}
    return out


def fps_of(info):
    v = info.get("video")
    if not v or not v.get("fps"):
        sys.exit(f"{info['file']}: no video stream with a frame rate")
    return Fraction(v["fps"])


def analysis_size(info, width):
    """Even-sized analysis frame with the display aspect, no wider than the source."""
    v = info["video"]
    w = min(width, v["display_width"])
    h = int(round(w * v["display_height"] / v["display_width"] / 2)) * 2
    return w - w % 2, max(h, 2)


def read_frames(path, size, fps=None, gray=False):
    """Yield every decoded frame (in order) as a uint8 array at `size` (w, h). `fps` resamples first."""
    w, h = size
    vf = ([f"fps={fps}"] if fps else []) + [f"scale={w}:{h}:flags=area"]
    ch = 1 if gray else 3
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-i", str(path), "-map", "0:v:0", "-vf", ",".join(vf),
           "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "gray" if gray else "rgb24", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    n = w * h * ch
    try:
        while True:
            buf = proc.stdout.read(n)
            if len(buf) < n:
                break
            a = np.frombuffer(buf, np.uint8)
            yield a.reshape(h, w) if gray else a.reshape(h, w, 3)
    finally:
        proc.stdout.close()
        proc.wait()


def pick_frames(path, size, wanted, fps=None):
    """{frame_number: rgb array} for the wanted frame numbers (one decode pass, stops after the last)."""
    wanted, got = set(wanted), {}
    last = max(wanted) if wanted else -1
    for i, f in enumerate(read_frames(path, size, fps)):
        if i in wanted:
            got[i] = f.copy()
        if i >= last:
            break
    return got


# ---- cut detection -------------------------------------------------------------------------------------------
CUT_W = 128


def content_score(prev_hsv, hsv):
    """Mean absolute change of hue, saturation and value between two frames (0-255 scale)."""
    d = cv2.absdiff(prev_hsv, hsv).reshape(-1, 3).mean(axis=0)
    return float(d.mean())


def to_hsv(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV)


def find_cuts(scores, threshold=27.0, ratio=2.5, min_shot=6, window=12):
    """Frame numbers where a new shot starts. scores[i] compares frame i-1 to frame i (scores[0] = 0).
    A cut needs an absolute jump (threshold) AND a spike over the local median (ratio), so steady motion is not cut."""
    s = np.asarray(scores, dtype=np.float64)
    cand = []
    for i in range(1, len(s)):
        lo, hi = max(1, i - window), min(len(s), i + window + 1)
        local = np.concatenate([s[lo:i], s[i + 1:hi]])
        base = float(np.median(local)) if len(local) else 0.0
        if s[i] >= threshold and s[i] >= ratio * max(base, 1.0):
            cand.append(i)
    cuts = []
    for i in cand:                                    # keep the stronger of two candidates closer than min_shot
        if cuts and i - cuts[-1] < min_shot:
            if s[i] > s[cuts[-1]]:
                cuts[-1] = i
            continue
        cuts.append(i)
    return cuts


def shots_from_cuts(cuts, frames, fps):
    starts = [0] + [c for c in cuts if 0 < c < frames]
    ends = [c - 1 for c in starts[1:]] + [frames - 1]
    return [{"index": k + 1, "start_frame": s, "end_frame": e, "frames": e - s + 1,
             "start": round(float(Fraction(s) / fps), 6), "end": round(float(Fraction(e + 1) / fps), 6),
             "duration": round(float(Fraction(e - s + 1) / fps), 6)} for k, (s, e) in enumerate(zip(starts, ends))]


# ---- similarity ----------------------------------------------------------------------------------------------
def ssim(a, b):
    """Mean SSIM of two gray float32 images (Gaussian window 11, sigma 1.5)."""
    c1, c2 = (0.01 * 255) ** 2, (0.03 * 255) ** 2
    blur = lambda x: cv2.GaussianBlur(x, (11, 11), 1.5)
    mu_a, mu_b = blur(a), blur(b)
    aa, bb, ab = blur(a * a) - mu_a ** 2, blur(b * b) - mu_b ** 2, blur(a * b) - mu_a * mu_b
    m = ((2 * mu_a * mu_b + c1) * (2 * ab + c2)) / ((mu_a ** 2 + mu_b ** 2 + c1) * (aa + bb + c2))
    return float(m.mean())


def luma(rgb):
    return cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY).astype(np.float32)


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(obj, indent=1) + "\n", encoding="utf-8")


def tc(seconds):
    m, s = divmod(max(0.0, seconds), 60)
    return f"{int(m):02d}:{s:06.3f}"
