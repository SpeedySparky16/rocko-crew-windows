"""Handheld shake: measure it on every shot that is on screen, stabilise what needs it, and judge whether
the stabilised picture still looks natural.

plan/stabilize.json
  {"items":  [{"clip": id, "in": s, "out": s, "smoothing": 12, "why": ""}],     source seconds, stabilised
   "accept": [{"clip": id, "in": s, "out": s, "why": ""}]}                      shaky on purpose or no better option
"""
import hashlib, re, subprocess
from fractions import Fraction

import numpy as np

W, H = 320, 180
TRIES = (45, 30, 18)    # smoothing strengths, strongest first
SHAKY = 0.12            # jitter, % of frame width, rms after intentional movement is taken out
MAX_ZOOM = 1.12         # stabilising may not punch in further than this


def _frames(ffmpeg, path, start, count, vf):
    r = subprocess.run([ffmpeg, "-v", "error", "-nostdin", "-ss", f"{start:.4f}", "-i", str(path), "-frames:v", str(count),
                        "-vf", f"{vf}scale={W}:{H},format=gray", "-f", "rawvideo", "-"], capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-400:])
    n = len(r.stdout) // (W * H)
    return np.frombuffer(r.stdout[: n * W * H], np.uint8).reshape(n, H, W).astype(np.float32)


def _shift(a, b):
    """Translation of block b against block a by phase correlation, with sub-pixel peak, and its sharpness."""
    h, w = a.shape
    win = np.outer(np.hanning(h), np.hanning(w))
    fa, fb = np.fft.rfft2((a - a.mean()) * win), np.fft.rfft2((b - b.mean()) * win)
    x = fb * np.conj(fa)
    c = np.fft.irfft2(x / (np.abs(x) + 1e-6), s=a.shape)
    y, x_ = np.unravel_index(np.argmax(c), c.shape)
    peak = c[y, x_]

    def sub(m, z, p):
        d = m - 2 * z + p
        return 0.0 if abs(d) < 1e-9 else float(np.clip(0.5 * (m - p) / d, -0.5, 0.5))
    dy = y + sub(c[(y - 1) % h, x_], peak, c[(y + 1) % h, x_])
    dx = x_ + sub(c[y, (x_ - 1) % w], peak, c[y, (x_ + 1) % w])
    return np.array([dx - w if dx > w / 2 else dx, dy - h if dy > h / 2 else dy]), float(peak)


def _smooth(path, sigma):
    r = int(3 * sigma) + 1
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    out = np.empty_like(path)
    for i in range(path.shape[1]):
        p = path[:, i]
        pad = np.concatenate([2 * p[0] - p[1: r + 1][::-1], p, 2 * p[-1] - p[-r - 1: -1][::-1]]) if len(p) > r + 1 else \
            np.pad(p, r, mode="edge")
        out[:, i] = np.convolve(pad, k, "same")[r: r + len(p)]
    return out


def motion(frames, fps):
    """jitter: shake left after the intended movement; pan: that intended movement; wobble: how unevenly the
    parts of the frame jitter (people moving, parallax, or a warped picture)."""
    if len(frames) < 6:
        return {"jitter": 0.0, "pan": 0.0, "wobble": 0.0, "peak": 0.0, "frames": len(frames), "path": []}
    bh, bw = H // 3, W // 3
    glob, blocks = [], []
    for a, b in zip(frames, frames[1:]):
        v = []
        for r in range(3):
            for c in range(3):
                s, q = _shift(a[r * bh: (r + 1) * bh, c * bw: (c + 1) * bw], b[r * bh: (r + 1) * bh, c * bw: (c + 1) * bw])
                v.append((s, q))
        good = [s for s, q in v if q > 0.08] or [s for s, _ in v]
        g = np.median(np.array(good), axis=0)
        glob.append(g)
        blocks.append(np.array([s if q > 0.08 else g for s, q in v]) - g)
    glob = np.clip(np.array(glob), -25, 25)
    path = np.vstack([[0, 0], np.cumsum(glob, axis=0)])
    base = _smooth(path, 0.3 * fps)
    res = path - base
    dev = np.clip(np.array(blocks), -6, 6)
    dev = np.diff(dev, axis=0) if len(dev) > 1 else dev
    mag = np.linalg.norm(res, axis=1)
    return {"jitter": float(100 * np.sqrt((res ** 2).sum(axis=1).mean()) / W),
            "pan": float(100 * np.sqrt((np.diff(base, axis=0) ** 2).sum(axis=1).mean()) * fps / W),
            "wobble": float(100 * np.median(np.linalg.norm(dev, axis=2)) / W),
            "peak": float(100 * np.percentile(mag, 99) / W), "frames": len(frames), "path": np.round(path, 3).tolist()}


def crop_for(item):
    z = item.get("zoom", 1.0)
    return f"crop=iw/{z}:ih/{z}:(iw-iw/{z})*{item.get('x', 0.5)}:(ih-ih/{z})*{item.get('y', 0.5)}," if z > 1.001 else ""


def measure(j, media, ffmpeg, clip, start, dur, item=None):
    from crew import load, save
    fps = float(Fraction(j.cfg["fps"]))
    count = max(1, int(round(dur * fps)))
    vf = crop_for(item or {})
    key = f"{clip}|{start:.3f}|{count}|{vf}"
    cache = load(j.p("analysis", "shake_cache.json"), {})
    if key not in cache:
        r = motion(_frames(ffmpeg, media[clip]["path"], start, count, vf), fps)
        r.pop("path")
        cache[key] = r
        save(j.p("analysis", "shake_cache.json"), cache)
    return cache[key]


def plan(j):
    from crew import load
    p = load(j.p("plan", "stabilize.json"), {})
    return p.get("items", []), p.get("accept", [])


def covering(entries, clip, a, b, slack=0.05):
    return next((e for e in entries if e["clip"] == clip and e["in"] <= a + slack and e["out"] >= b - slack), None)


def shots(j, tl):
    """Every on-screen run of moving picture, with its source range and shake."""
    import polish
    from crew import ffmpeg_bin
    media, fps = j.media(), Fraction(tl["fps"])
    items, accept = plan(j)
    exe = ffmpeg_bin()
    out = []
    for at, n, layer, it in polish.visible_runs(tl):
        m = media[it["clip"]]
        if m.get("asset") or m["kind"] != "video" or n < 6:
            continue
        a = float((it["src_frame"] + at - it["start_frame"]) / fps)
        d = float(n / fps)
        r = measure(j, media, exe, it["clip"], a, d, it)
        state = "stabilised" if covering(items, it["clip"], a, a + d) else \
            "accepted" if covering(accept, it["clip"], a, a + d) else \
            "SHAKY" if r["jitter"] >= SHAKY else "steady"
        out.append({"at": float(at / fps), "dur": d, "layer": layer, "clip": it["clip"], "in": round(a, 3),
                    "out": round(a + d, 3), "zoom": it.get("zoom", 1.0), "x": it.get("x", 0.5), "y": it.get("y", 0.5),
                    "state": state, **r})
    return out


def render_range(j, media, ffmpeg, e, width, folder):
    """The stabilised copy of one source range, cached. Returns its path."""
    fps = Fraction(j.cfg["fps"])
    m = media[e["clip"]]
    f0, f1 = round(e["in"] * fps), round(e["out"] * fps)
    sm = int(e.get("smoothing", TRIES[1]))
    w = min(width, m["width"]) // 2 * 2
    tag = hashlib.sha1(f"{m['path']}|{f0}|{f1}|{sm}|{w}|v2".encode()).hexdigest()[:12]
    folder.mkdir(parents=True, exist_ok=True)
    out = folder / f"stab_{tag}.mp4"
    note = folder / f"stab_{tag}.zoom"                       # the punch-in vidstab really applied
    if out.is_file() and note.is_file():
        return out
    trf = folder / f"stab_{tag}.trf"
    cut = ["-ss", f"{float(f0 / fps):.4f}", "-i", m["path"], "-frames:v", str(f1 - f0 + 2), "-an"]
    pre = f"scale={w}:-2:flags=bicubic,format=yuv420p"

    def run(vf, tail, level="error"):
        r = subprocess.run([ffmpeg, "-v", level, "-nostdin", "-y", *cut, "-vf", vf, *tail], capture_output=True,
                           cwd=folder)
        if r.returncode:
            raise RuntimeError(r.stderr.decode(errors="replace")[-600:])
        return r.stderr.decode(errors="replace")
    run(f"{pre},vidstabdetect=shakiness=8:accuracy=15:stepsize=4:mincontrast=0.2:result={trf.name}", ["-f", "null", "-"])
    tmp = folder / f"part_{tag}.mp4"
    log = run(f"{pre},vidstabtransform=input={trf.name}:smoothing={sm}:optzoom=1:interpol=bicubic:maxangle=0.05,"
        "unsharp=5:5:0.4:3:3:0.2", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "12", "-pix_fmt", "yuv420p",
                                    "-color_range", "tv" if "pc" not in m.get("color", "") else "pc", tmp.name], "info")
    found = re.findall(r"Final zoom: (-?[\d.]+)", log)
    if not found:
        raise RuntimeError("vidstab did not report its zoom")
    note.write_text(str(round(1 / (1 - min(max(float(found[-1]), 0.0), 90.0) / 100), 4)))
    tmp.rename(out)
    return out


def whole_shot(tl, frame):
    """Source range of the whole on-screen shot at `frame`, so that cards splitting it never switch
    between the original and the stabilised copy in mid-shot."""
    import polish
    runs = list(polish.visible_runs(tl))
    i = next(i for i, (a, n, _, _) in enumerate(runs) if a <= frame < a + n)
    it = runs[i][3]
    lo = hi = i
    while lo and runs[lo - 1][3] is it:
        lo -= 1
    while hi + 1 < len(runs) and runs[hi + 1][3] is it:
        hi += 1
    start, end = runs[lo][0], runs[hi][0] + runs[hi][1]
    fps = Fraction(tl["fps"])
    return float((it["src_frame"] + start - it["start_frame"]) / fps), float((it["src_frame"] + end - it["start_frame"]) / fps)


def judge(j, media, ffmpeg, e, sheet=None):
    """Before and after, measured: is the shake really gone, how far did it punch in, did the picture warp."""
    fps = float(Fraction(j.cfg["fps"]))
    f0 = round(e["in"] * fps)
    count = max(6, round((e["out"] - e["in"]) * fps))
    path = render_range(j, media, ffmpeg, e, 1920, j.p("renders", "stab"))
    before = _frames(ffmpeg, media[e["clip"]]["path"], f0 / fps, count, "")
    after = _frames(ffmpeg, path, 0.0, count, "")
    b, a = motion(before, fps), motion(after, fps)
    zoom = float(path.with_suffix(".zoom").read_text())
    b.pop("path"), a.pop("path")
    better = a["jitter"] <= 0.65 * b["jitter"]
    natural = a["wobble"] <= 1.25 * b["wobble"] + 0.03 and zoom <= MAX_ZOOM
    verdict = "stabilise" if better and natural else "looks warped or over-cropped: find another shot or judge by eye" \
        if not natural else "little gain: keep original or find another shot"
    if sheet:
        n = min(len(before), len(after))
        picks = [int(i) for i in np.linspace(0, n - 1, 5)]
        top = np.hstack([before[i] for i in picks])
        bot = np.hstack([after[i] for i in picks])
        canvas = np.vstack([top, np.full((6, top.shape[1]), 255, np.float32), bot]).astype(np.uint8)
        subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "gray", "-s",
                        f"{canvas.shape[1]}x{canvas.shape[0]}", "-i", "-", "-frames:v", "1", str(sheet)],
                       input=canvas.tobytes(), check=True)
    return {"before": b, "after": a, "crop_estimate": round(zoom, 3), "verdict": verdict, "file": str(path)}


def tune(j, media, ffmpeg, e, sheet=None):
    """Strongest smoothing that helps and still looks natural."""
    best = None
    for sm in TRIES:
        r = judge(j, media, ffmpeg, {**e, "smoothing": sm}, sheet)
        r["smoothing"] = sm
        if r["verdict"] == "stabilise":
            return r
        if best is None or (r["crop_estimate"] <= MAX_ZOOM and r["after"]["jitter"] < best["after"]["jitter"]):
            best = r
    return best
