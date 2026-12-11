#!/usr/bin/env python3
"""reframe_track.py - follow the speaker's face with a smooth 9:16 crop (local; no network).

Use ($MEDIA_PY from addons/env.sh):
  $MEDIA_PY reframe_track.py IN.mp4 --plan plan.json            # analyse only, writes the x track + a report
  $MEDIA_PY reframe_track.py IN.mp4 --plan plan.json --render out.mp4 [--start S --dur D] [--size 1080x1920]
Reads a frame about 3x a second, finds faces (MediaPipe BlazeFace, models/blaze_face_short_range.tflite),
smooths the centre (dead zone + easing so the picture never jitters), and crops with an ffmpeg expression.
The report lists every stretch with NO face or MORE THAN ONE face: those need a human look (ec-reels-editor rule:
check every listed frame; backs, food and two people fool face finders). Where no face is found it holds the
last position (or centres if none yet). Output x is 0 (left) to 1 (right), the same scale as plan/reels.json.
Never edits the original.
"""
import argparse, json, shutil, subprocess, sys
from pathlib import Path
import cv2, numpy as np

HERE = Path(__file__).parent

def ffmpeg_path():
    cfg = HERE / "config.json"
    if cfg.exists():
        try:
            p = json.loads(cfg.read_text()).get("ffmpeg")
            if p and Path(p).exists(): return p
        except Exception: pass
    return shutil.which("ffmpeg") or "ffmpeg"

def _run(det, mp, img, ox, oy, W, H):
    out = []
    res = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.ascontiguousarray(img)))
    for d in res.detections:
        b = d.bounding_box
        out.append({"cx": (ox + b.origin_x + b.width / 2) / W, "cy": (oy + b.origin_y + b.height / 2) / H,
                    "w": b.width / W, "score": round(d.categories[0].score, 2)})
    return out

def find_faces(det, mp, rgb, W, H):
    """whole frame first; if nothing, zoom in on overlapping tiles (the finder is made for close faces, so a
    small face in a wide shot is only seen when enlarged). Duplicates from overlapping tiles are merged."""
    faces = _run(det, mp, rgb, 0, 0, W, H)
    if faces: return faces
    tw, th = int(W / 3), int(H * 0.7)
    found = []
    for k in range(5):
        ox = int(k * (W - tw) / 4)
        tile = rgb[0:th, ox:ox + tw]
        found += _run(det, mp, tile, ox, 0, W, H)
    merged = []
    for f in sorted(found, key=lambda f: -f["score"]):
        if all(abs(f["cx"] - m["cx"]) > 0.05 or abs(f["cy"] - m["cy"]) > 0.08 for m in merged): merged.append(f)
    return merged

def detect(path, start, dur, fps_sample=3.0, min_conf=0.5):
    import mediapipe as mp
    from mediapipe.tasks import python as mpp
    from mediapipe.tasks.python import vision
    model = HERE / "models" / "blaze_face_short_range.tflite"
    if not model.exists(): sys.exit(f"missing {model}")
    det = vision.FaceDetector.create_from_options(vision.FaceDetectorOptions(
        base_options=mpp.BaseOptions(model_asset_path=str(model)), min_detection_confidence=min_conf))
    cap = cv2.VideoCapture(str(path))
    W = cap.get(cv2.CAP_PROP_FRAME_WIDTH); H = cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
    fps = cap.get(cv2.CAP_PROP_FPS) or 30; total = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
    end = min(total, start + dur) if dur else total
    rows = []; t = start
    while t < end:
        cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000); ok, fr = cap.read()
        if not ok: break
        rgb = cv2.cvtColor(fr, cv2.COLOR_BGR2RGB)
        faces = find_faces(det, mp, rgb, W, H)
        rows.append({"t": round(t, 2), "faces": faces}); t += 1 / fps_sample
    cap.release()
    return rows, int(W), int(H), end

def pick_and_smooth(rows, dead=0.04, ease=0.35):
    """one x per sample: biggest face wins; dead zone ignores tiny moves; easing moves toward the target."""
    xs, cur, last_seen = [], None, None
    flags = []
    for r in rows:
        f = sorted(r["faces"], key=lambda f: -f["w"])
        if f:
            target = f[0]["cx"]; last_seen = target
        else:
            target = last_seen if last_seen is not None else 0.5
        if cur is None: cur = target
        elif abs(target - cur) > dead: cur += (target - cur) * ease
        xs.append(round(cur, 4))
        flags.append("none" if not f else ("multi" if len(f) > 1 else "ok"))
    return xs, flags

def runs(rows, flags, kind):
    out, start = [], None
    for i, fl in enumerate(flags + ["ok"]):
        if fl == kind and start is None: start = rows[i]["t"]
        if fl != kind and start is not None:
            out.append([start, rows[i - 1]["t"]]); start = None
    return out

def crop_expr(rows, xs, W, H, cw):
    """piecewise-linear crop x (pixels) over time, as an ffmpeg expression in t (seconds from the start of the cut)."""
    t0 = rows[0]["t"]; px = [min(max(x * W - cw / 2, 0), W - cw) for x in xs]
    parts = []
    for i in range(len(rows) - 1):
        a, b = rows[i]["t"] - t0, rows[i + 1]["t"] - t0
        parts.append(f"between(t,{a:.2f},{b:.2f})*({px[i]:.1f}+({px[i+1]-px[i]:.1f})*(t-{a:.2f})/{max(b-a,0.01):.2f})")
    return "+".join(parts) if parts else f"{px[0]:.1f}"

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video"); ap.add_argument("--plan", required=True)
    ap.add_argument("--render"); ap.add_argument("--start", type=float, default=0.0)
    ap.add_argument("--dur", type=float, default=0.0); ap.add_argument("--size", default="1080x1920")
    a = ap.parse_args()
    rows, W, H, end = detect(a.video, a.start, a.dur)
    if not rows: sys.exit("no frames read")
    xs, flags = pick_and_smooth(rows)
    ow, oh = map(int, a.size.split("x")); ch = H; cw = int(round(H * ow / oh / 2) * 2)
    if cw > W: sys.exit("source is narrower than the 9:16 crop: nothing to follow")
    none, multi = runs(rows, flags, "none"), runs(rows, flags, "multi")
    plan = {"video": str(a.video), "source": [W, H], "crop_w": cw, "start": a.start, "end": round(end, 2),
            "samples": [{"t": r["t"], "x": x, "faces": len(r["faces"])} for r, x in zip(rows, xs)],
            "no_face": none, "multi_face": multi,
            "face_share": round(sum(1 for f in flags if f != "none") / len(flags), 3)}
    Path(a.plan).write_text(json.dumps(plan, indent=1))
    print(f"{len(rows)} samples, faces found in {plan['face_share']*100:.0f}% | x range {min(xs):.2f}-{max(xs):.2f}")
    print("CHECK no-face stretches:", none or "none"); print("CHECK two-or-more-face stretches:", multi or "none")
    if a.render:
        expr = crop_expr(rows, xs, W, H, cw)
        vf = f"crop=w={cw}:h={H}:x='{expr}':y=0,scale={ow}:{oh}:flags=lanczos,setsar=1"
        cmd = [ffmpeg_path(), "-v", "error", "-y", "-ss", str(a.start)] + (["-t", str(a.dur)] if a.dur else []) + \
              ["-i", a.video, "-vf", vf, "-c:v", "libx264", "-crf", "17", "-preset", "medium", "-c:a", "aac", "-b:a", "192k", a.render]
        subprocess.run(cmd, check=True); print("wrote", a.render)

if __name__ == "__main__":
    main()
