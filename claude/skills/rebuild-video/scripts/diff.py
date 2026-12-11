#!/usr/bin/env python3
"""Compare a render with the original, frame by frame: similarity, cuts, length, sound offset, worst moments.

    "$MEDIA_PY" diff.py ORIGINAL RENDER --out DIR [--worst 6] [--cut-tol 2] [--min-ssim 0.90]

Writes DIR/diff.json (all numbers), DIR/frames.csv (per frame) and DIR/diff_sheet.png: an SSIM strip with both cut
lists on top, then the worst moments as original | render | difference. Prints a verdict and exits 0 for MATCH,
1 for DIFFERS. The render is compared at the original's frame rate and size (resampled if they differ).

Checks (all must hold for MATCH): same picture size; frame count within 1; no missing or extra cuts (within --cut-tol
frames); mean SSIM >= --min-ssim; no stretch of --low-run seconds below --low-ssim; no stretch of --low-run seconds with
more than --max-changed % of the picture clearly changed (a wrong colour or word in a small area that SSIM misses);
sound present in both and offset within --max-offset-ms with a clear correlation peak. A per-shot table (original cuts)
shows where to look.
"""
import argparse
import csv
import math
import subprocess
from fractions import Fraction
from itertools import zip_longest
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw

from vidlib import CUT_W, FFMPEG, analysis_size, content_score, find_cuts, fps_of, luma, pick_frames, probe, \
    read_frames, ssim, tc, to_hsv, write_json
from frames import font

AUDIO_SR = 8000
CHANGED_LEVEL = 48          # a pixel counts as changed when a channel moves more than this (0-255); codec noise stays under


def per_frame(orig, rend, fps, size, resample):
    """SSIM, colour change and cut scores for every frame of both files."""
    cw = CUT_W
    ch = int(round(cw * size[1] / size[0]))
    rows, o_scores, r_scores = [], [], []
    o_prev = r_prev = None
    ostream = read_frames(orig, size)
    rstream = read_frames(rend, size, fps if resample else None)
    for i, (a, b) in enumerate(zip_longest(ostream, rstream)):
        row = {"frame": i, "time": round(float(Fraction(i) / fps), 4), "ssim": None, "colour_delta": None, "changed": None}
        if a is not None:
            h = to_hsv(cv2.resize(a, (cw, ch), interpolation=cv2.INTER_AREA))
            o_scores.append(0.0 if o_prev is None else content_score(o_prev, h))
            o_prev = h
        if b is not None:
            h = to_hsv(cv2.resize(b, (cw, ch), interpolation=cv2.INTER_AREA))
            r_scores.append(0.0 if r_prev is None else content_score(r_prev, h))
            r_prev = h
        if a is not None and b is not None:
            row["ssim"] = round(ssim(luma(a), luma(b)), 4)
            d = np.abs(a.astype(np.int16) - b.astype(np.int16))
            row["colour_delta"] = round(float(d.mean()) / 2.55, 2)
            row["changed"] = round(float((d.max(axis=2) > CHANGED_LEVEL).mean()) * 100, 2)
        rows.append(row)
    return rows, o_scores, r_scores


def match_cuts(oc, rc, tol):
    matched, used = [], set()
    for c in oc:
        near = [r for r in rc if r not in used and abs(r - c) <= tol]
        if near:
            r = min(near, key=lambda x: abs(x - c))
            used.add(r)
            matched.append({"original": c, "render": r, "offset_frames": r - c})
    missing = [c for c in oc if c not in {m["original"] for m in matched}]
    extra = [r for r in rc if r not in used]
    return matched, missing, extra


def audio(path, has):
    if not has:
        return None
    cmd = [FFMPEG, "-v", "error", "-nostdin", "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", str(AUDIO_SR), "-f", "f32le", "-"]
    data = subprocess.run(cmd, capture_output=True).stdout
    return np.frombuffer(data, np.float32).astype(np.float64)


def audio_offset(a, b, max_lag_s=1.0):
    """Lag (seconds) of b behind a at the cross-correlation peak, and the normalised peak height."""
    n = len(a) + len(b)
    size = 1 << (n - 1).bit_length()
    fa, fb = np.fft.rfft(a, size), np.fft.rfft(b, size)
    c = np.fft.irfft(np.conj(fa) * fb, size)            # c[k] = sum a[i] * b[i + k]
    m = int(max_lag_s * AUDIO_SR)
    lags = np.concatenate([np.arange(0, m + 1), np.arange(-m, 0)])
    vals = np.concatenate([c[:m + 1], c[-m:]])
    k = int(np.argmax(vals))
    norm = math.sqrt(float(np.dot(a, a)) * float(np.dot(b, b))) or 1.0
    return lags[k] / AUDIO_SR, float(vals[k] / norm)


def db(x):
    rms = math.sqrt(float(np.mean(x * x))) if len(x) else 0.0
    return round(20 * math.log10(rms), 2) if rms > 0 else None


def runs_where(rows, bad_row, fps):
    runs, start = [], None
    for r in rows + [None]:
        bad = r is not None and r["ssim"] is not None and bad_row(r)
        if bad and start is None:
            start = r["frame"]
        elif not bad and start is not None:
            end = r["frame"] if r is not None else len(rows)
            runs.append({"from": start, "to": end - 1, "seconds": round(float(Fraction(end - start) / fps), 3)})
            start = None
    return runs


def per_shot(rows, cuts, fps):
    starts = [0] + list(cuts)
    ends = list(cuts) + [len(rows)]
    table = []
    for k, (a, b) in enumerate(zip(starts, ends), 1):
        rs = [r for r in rows[a:b] if r["ssim"] is not None]
        if not rs:
            table.append({"shot": k, "frames": [a, b - 1], "ssim": None})
            continue
        w = min(rs, key=lambda r: r["ssim"])
        table.append({"shot": k, "frames": [a, b - 1], "start": round(float(Fraction(a) / fps), 3),
                      "ssim": round(sum(r["ssim"] for r in rs) / len(rs), 4),
                      "colour_delta": round(sum(r["colour_delta"] for r in rs) / len(rs), 2),
                      "changed": round(sum(r["changed"] for r in rs) / len(rs), 2), "worst_frame": w["frame"]})
    return table


def worst_moments(rows, k, sep, must=()):
    """The k worst frames (low SSIM plus changed area), at least `sep` frames apart, after the frames that must show
    (each flagged stretch and each missing or extra cut)."""
    valid = {r["frame"]: r for r in rows if r["ssim"] is not None}
    picked = []
    for f in must:
        if f in valid and all(abs(f - p["frame"]) >= sep for p in picked):
            picked.append(valid[f])
    for r in sorted(valid.values(), key=lambda r: (1 - r["ssim"]) + r["changed"] / 100, reverse=True):
        if len(picked) >= k:
            break
        if all(abs(r["frame"] - p["frame"]) >= sep for p in picked):
            picked.append(r)
    return sorted(picked, key=lambda r: r["frame"])


def heat(a, b):
    d = cv2.absdiff(cv2.cvtColor(a, cv2.COLOR_RGB2GRAY), cv2.cvtColor(b, cv2.COLOR_RGB2GRAY))
    d = np.clip(d.astype(np.float32) * 3, 0, 255).astype(np.uint8)
    return cv2.cvtColor(cv2.applyColorMap(d, cv2.COLORMAP_INFERNO), cv2.COLOR_BGR2RGB)


def sheet(path, orig, rend, rows, moments, ocuts, rcuts, size, fps, resample, summary):
    tw, th = size
    pad, head = 8, 24
    W = pad + 3 * (tw + pad)
    strip_h = 150
    H = 40 + strip_h + pad + len(moments) * (head + th + pad) + pad
    img = Image.new("RGB", (W, H), (20, 20, 24))
    d = ImageDraw.Draw(img)
    d.text((pad, 8), summary, fill=(240, 240, 245), font=font(18))
    # SSIM strip: 1.0 at the top, 0.0 at the bottom; cuts as ticks (green original, red render)
    x0, y0, sw = pad, 40, W - 2 * pad
    d.rectangle((x0, y0, x0 + sw, y0 + strip_h), fill=(34, 34, 40))
    n = max(len(rows), 1)
    pts = [(x0 + sw * r["frame"] / n, y0 + strip_h * (1 - r["ssim"])) for r in rows if r["ssim"] is not None]
    for y in (0.25, 0.5, 0.75):
        d.line((x0, y0 + strip_h * y, x0 + sw, y0 + strip_h * y), fill=(60, 60, 70))
    if len(pts) > 1:
        d.line(pts, fill=(120, 200, 255), width=2)
    for c in ocuts:
        x = x0 + sw * c / n
        d.line((x, y0, x, y0 + 14), fill=(80, 220, 120), width=3)
    for c in rcuts:
        x = x0 + sw * c / n
        d.line((x, y0 + strip_h - 14, x, y0 + strip_h), fill=(240, 80, 80), width=3)
    d.text((x0 + 6, y0 + 16), "SSIM per frame (top 1.0, bottom 0). Ticks: green = original cuts, red = render cuts",
           fill=(200, 200, 210), font=font(14))
    want = [m["frame"] for m in moments]
    of = pick_frames(orig, size, want)
    rf = pick_frames(rend, size, want, fps if resample else None)
    y = y0 + strip_h + pad
    for m in moments:
        i = m["frame"]
        d.text((pad, y + 4), f"frame {i}  {tc(float(Fraction(i) / fps))}   SSIM {m['ssim']:.3f}   colour change {m['colour_delta']:.1f}%"
               f"   changed {m['changed']:.1f}%"
               f"   (original | render | difference x3)", fill=(235, 235, 240), font=font(15))
        y += head
        a, b = of.get(i), rf.get(i)
        if a is not None and b is not None:
            for k, tile in enumerate((a, b, heat(a, b))):
                img.paste(Image.fromarray(tile), (pad + k * (tw + pad), y))
        y += th + pad
    img.save(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("original")
    ap.add_argument("render")
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=480, help="analysis width")
    ap.add_argument("--worst", type=int, default=6)
    ap.add_argument("--cut-tol", type=int, default=2, help="frames a cut may move and still match")
    ap.add_argument("--min-ssim", type=float, default=0.90)
    ap.add_argument("--low-ssim", type=float, default=0.60)
    ap.add_argument("--low-run", type=float, default=0.5, help="seconds")
    ap.add_argument("--max-changed", type=float, default=2.0, help="percent of the picture")
    ap.add_argument("--max-offset-ms", type=float, default=20.0)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    oi, ri = probe(a.original), probe(a.render)
    ofps, rfps = fps_of(oi), fps_of(ri)
    size = analysis_size(oi, a.width)
    resample = ofps != rfps
    rows, o_sc, r_sc = per_frame(a.original, a.render, ofps, size, resample)
    ocuts, rcuts = find_cuts(o_sc), find_cuts(r_sc)
    matched, missing, extra = match_cuts(ocuts, rcuts, a.cut_tol)
    vals = np.array([r["ssim"] for r in rows if r["ssim"] is not None]) if rows else np.array([])
    runs = [x for x in runs_where(rows, lambda r: r["ssim"] < a.low_ssim, ofps) if x["seconds"] >= a.low_run]
    changed = [x for x in runs_where(rows, lambda r: r["changed"] > a.max_changed, ofps) if x["seconds"] >= a.low_run]
    shots = per_shot(rows, ocuts, ofps)

    ao, ra = audio(a.original, oi["audio"]), audio(a.render, ri["audio"])
    snd = {"original": oi["audio"] is not None, "render": ri["audio"] is not None}
    if ao is not None and ra is not None and len(ao) and len(ra):
        lag, peak = audio_offset(ao, ra)
        snd.update({"offset_ms": round(float(lag) * 1000, 2), "peak": round(peak, 3), "original_db": db(ao), "render_db": db(ra)})

    checks = {
        "same size": (oi["video"]["display_width"], oi["video"]["display_height"]) == (ri["video"]["display_width"], ri["video"]["display_height"]),
        "frame count within 1": abs(len(o_sc) - len(r_sc)) <= 1,
        "no missing cuts": not missing,
        "no extra cuts": not extra,
        f"mean SSIM >= {a.min_ssim}": bool(len(vals)) and float(vals.mean()) >= a.min_ssim,
        f"no {a.low_run} s stretch below SSIM {a.low_ssim}": not runs,
        f"no {a.low_run} s stretch with over {a.max_changed:g}% of the picture changed": not changed,
        f"sound offset within {a.max_offset_ms:g} ms": "offset_ms" in snd and abs(snd["offset_ms"]) <= a.max_offset_ms and snd["peak"] >= 0.5,
    }
    checks = {k: bool(v) for k, v in checks.items()}
    verdict = "MATCH" if all(checks.values()) else "DIFFERS"
    worst_of = lambda run: min(rows[run["from"]:run["to"] + 1], key=lambda r: r["ssim"] - r["changed"] / 100)["frame"]
    must = [worst_of(x) for x in runs + changed] + missing + [min(e + 1, len(rows) - 1) for e in extra]
    moments = worst_moments(rows, a.worst, max(1, int(round(0.5 * float(ofps)))), must)
    report = {
        "verdict": verdict, "checks": checks,
        "original": {"file": oi["file"], "size": [oi["video"]["display_width"], oi["video"]["display_height"]],
                     "fps": oi["video"]["fps"], "frames": len(o_sc), "duration": oi["duration"]},
        "render": {"file": ri["file"], "size": [ri["video"]["display_width"], ri["video"]["display_height"]],
                   "fps": ri["video"]["fps"], "frames_compared": len(r_sc), "duration": ri["duration"],
                   "resampled_to_original_fps": resample},
        "duration_diff_s": round(ri["duration"] - oi["duration"], 4), "frame_diff": len(r_sc) - len(o_sc),
        "ssim": {"mean": round(float(vals.mean()), 4) if len(vals) else None, "min": round(float(vals.min()), 4) if len(vals) else None,
                 "p05": round(float(np.percentile(vals, 5)), 4) if len(vals) else None,
                 "frames_below_low": int((vals < a.low_ssim).sum()) if len(vals) else 0},
        "low_runs": runs, "changed_runs": changed, "shots": shots,
        "cuts": {"original": ocuts, "render": rcuts, "matched": matched, "missing": missing, "extra": extra},
        "sound": snd,
        "worst": moments,
    }
    write_json(out / "diff.json", report)
    with open(out / "frames.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["frame", "time", "ssim", "colour_delta_pct", "changed_pct", "original_cut", "render_cut"])
        so, sr = set(ocuts), set(rcuts)
        for r in rows:
            w.writerow([r["frame"], r["time"], r["ssim"], r["colour_delta"], r["changed"], int(r["frame"] in so), int(r["frame"] in sr)])
    s = report["ssim"]
    summary = (f"{verdict}: SSIM mean {s['mean']} min {s['min']} | frames {len(o_sc)} vs {len(r_sc)} | cuts {len(ocuts)} vs {len(rcuts)}"
               f" (missing {len(missing)}, extra {len(extra)}) | sound offset {snd.get('offset_ms', 'n/a')} ms")
    sheet(out / "diff_sheet.png", a.original, a.render, rows, moments, ocuts, rcuts, size, ofps, resample, summary)

    print(summary)
    for name, ok in checks.items():
        print(f"  {'ok  ' if ok else 'FAIL'} {name}")
    print(f"  size {report['original']['size']} vs {report['render']['size']}; fps {oi['video']['fps']} vs {ri['video']['fps']}"
          f"{' (render resampled)' if resample else ''}; duration diff {report['duration_diff_s']:+.4f} s")
    if matched:
        off = [m["offset_frames"] for m in matched]
        print(f"  matched cuts {len(matched)}, offsets in frames {off}")
    if missing:
        print(f"  missing cuts (original frames): {missing}")
    if extra:
        print(f"  extra cuts (render frames): {extra}")
    for r in runs:
        print(f"  low stretch: frames {r['from']}-{r['to']} ({r['seconds']} s) below SSIM {a.low_ssim}")
    for r in changed:
        print(f"  changed area: frames {r['from']}-{r['to']} ({r['seconds']} s) over {a.max_changed:g}% of the picture")
    print("  per shot (original cuts): shot  frames      SSIM    colour%  changed%  worst frame")
    for t in shots:
        if t["ssim"] is not None:
            print(f"    {t['shot']:>4}  {t['frames'][0]:>5}-{t['frames'][1]:<5}  {t['ssim']:.4f}  {t['colour_delta']:7.2f}  {t['changed']:8.2f}  {t['worst_frame']}")
    if "offset_ms" in snd:
        print(f"  sound: render {snd['offset_ms']:+.2f} ms behind the original (peak {snd['peak']}), "
              f"level {snd['original_db']} vs {snd['render_db']} dBFS")
    else:
        print(f"  sound: original {'yes' if snd['original'] else 'none'}, render {'yes' if snd['render'] else 'none'}")
    print(f"  worst frames: {', '.join(str(m['frame']) for m in moments)}")
    print(f"  -> {out / 'diff.json'}, {out / 'diff_sheet.png'}")
    raise SystemExit(0 if verdict == "MATCH" else 1)


if __name__ == "__main__":
    main()
