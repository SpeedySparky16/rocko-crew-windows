"""Finishing passes for crew.py: pause removal, pop zooms, colour grades, animated cards, captions,
bus mixing, and the reports the finishing agents read."""
import fnmatch, hashlib, json, re, shutil, subprocess
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import numpy as np

MIN_PART = 0.6          # shortest piece left after removing pauses


# ---------------------------------------------------------------- pause removal
def keep_ranges(fa, fb, removes, fps):
    """Frame ranges of [fa, fb) that survive the `remove` list (source seconds)."""
    cuts = sorted((max(fa, round(a * fps)), min(fb, round(b * fps))) for a, b in removes)
    keep, at = [], fa
    for a, b in cuts:
        if b - a < 2 or a < at:
            continue
        if 0 < a - at < round(MIN_PART * fps):                # the piece in between would flash: keep the pause instead
            continue
        if a > at:
            keep.append([at, a])
        at = b
    if fb > at:
        if keep and fb - at < round(MIN_PART * fps):
            keep[-1][1] = fb
        else:
            keep.append([at, fb])
    return keep or [[fa, fb]]


def locate(parts, offset, fps):
    """Timeline seconds for `offset` seconds into the segment as it was before pauses were removed."""
    src = parts[0]["orig_src"] + offset * float(fps)
    if offset < 0:
        return float(parts[0]["start_frame"] / fps) + offset
    for p in parts:
        if src < p["src_frame"] + p["frames"]:
            return float((p["start_frame"] + max(0.0, src - p["src_frame"])) / float(fps))
    last = parts[-1]
    over = src - (parts[0]["orig_src"] + parts[0]["orig_frames"])
    return float((last["start_frame"] + last["frames"] + max(0.0, over)) / float(fps))


def jump_zooms(segs, byid, angles, broll):
    """Where a removed pause leaves the same framing on both sides, punch in the picture after the cut,
    whether that is the main shot or a camera angle."""
    def top(f, main):
        for layer in (broll, angles):
            for x in layer:
                if x["start_frame"] <= f < x["start_frame"] + x["frames"]:
                    return x
        return main

    for parts in byid.values():
        for prev, p in zip(parts, parts[1:]):
            spec, f = p.get("jump_zoom"), p["start_frame"]
            before, after = top(f - 1, prev), top(f, p)
            if spec is False or before is after or after.get("pop"):
                continue
            if before["clip"] != after["clip"] or abs(before.get("zoom", 1.0) - after.get("zoom", 1.0)) > 0.05:
                continue                                      # the picture already changes here
            spec = spec if isinstance(spec, dict) else {}
            y = after.get("y", 0.5)
            after["zoom"] = min(2.0, after.get("zoom", 1.0) * spec.get("zoom", 1.16))
            after["x"], after["y"] = spec.get("x", after.get("x", 0.5)), spec.get("y", 0.35 if y == 0.5 else y)


# ---------------------------------------------------------------- pop zooms
def apply_zooms(items, segs, byid, angles, broll, fps, errors, warns):
    """A zoom pops in on whatever camera picture is showing (A-roll or angle) and pops out again."""
    q = lambda t: round(t * float(fps))
    out = list(angles)
    for n, z in enumerate(items):
        label = f"zooms[{n}]"
        parts = byid.get(z.get("over"))
        if not parts:
            errors.append(f"{label}: 'over' must name an a-roll segment id")
            continue
        z0, z1 = q(locate(parts, z.get("offset", 0), fps)), q(locate(parts, z.get("offset", 0) + z.get("dur", 0), fps))
        amount = z.get("zoom", 1.25)
        if not 1.05 <= amount <= 1.8 or z1 - z0 < q(0.4):
            errors.append(f"{label}: needs zoom 1.05-1.8 and at least 0.4s on screen")
            continue
        if any(b["start_frame"] < z1 and b["start_frame"] + b["frames"] > z0 for b in broll):
            warns.append(f"{label}: B-roll covers part of this zoom")
        edges = {z0, z1}
        for it in segs + out:
            for e in (it["start_frame"], it["start_frame"] + it["frames"]):
                if z0 < e < z1:
                    edges.add(e)
        edges = sorted(edges)
        popped = []
        for a, b in zip(edges, edges[1:]):
            base = next((x for x in out if x["start_frame"] <= a < x["start_frame"] + x["frames"]), None) or \
                next((s for s in segs if s["start_frame"] <= a < s["start_frame"] + s["frames"]), None)
            if not base:
                continue
            popped.append({"clip": base["clip"], "src_frame": base["src_frame"] + a - base["start_frame"],
                           "start_frame": a, "frames": b - a, "zoom": min(2.0, base.get("zoom", 1.0) * amount),
                           "x": z.get("x", base.get("x", 0.5)), "y": z.get("y", base.get("y", 0.4)),
                           "pop": True, "why": z.get("why", "")})
        rest = []
        for x in out:
            s, e = x["start_frame"], x["start_frame"] + x["frames"]
            if e <= z0 or s >= z1:
                rest.append(x)
                continue
            if s < z0:
                rest.append({**x, "frames": z0 - s})
            if e > z1:
                rest.append({**x, "start_frame": z1, "src_frame": x["src_frame"] + z1 - s, "frames": e - z1})
        out = rest + popped
    return sorted(out, key=lambda x: x["start_frame"])


# ---------------------------------------------------------------- colour
def read_cube(path):
    size, rows, head = 0, [], []
    for line in Path(path).read_text(errors="replace").splitlines():
        t = line.strip()
        if not t or t.startswith("#"):
            continue
        if t.upper().startswith("LUT_3D_SIZE"):
            size = int(t.split()[-1])
        elif re.match(r"^[-+.\d]", t):
            rows.append([float(v) for v in t.split()[:3]])
    if not size or len(rows) != size ** 3:
        raise ValueError(f"not a plain 3D cube: {path}")
    return size, np.array(rows, np.float64)


def grade_values(v, g):
    """ASC CDL (slope, offset, power, saturation), then optional shadow lift and a soft highlight shoulder."""
    cdl = g.get("cdl", {})
    v = v * np.array(cdl.get("slope", [1, 1, 1])) + np.array(cdl.get("offset", [0, 0, 0]))
    v = np.clip(v, 0, None) ** np.array(cdl.get("power", [1, 1, 1]))        # over-range stays until the shoulder
    luma = (v * [0.2126, 0.7152, 0.0722]).sum(axis=1, keepdims=True)
    v = luma + (v - luma) * cdl.get("sat", 1.0)
    knee, ceil = g.get("knee", 1.0), g.get("ceiling", 1.0)
    if knee < 1.0:                                           # roll the brightest values off instead of clipping them
        over = v > knee
        room = max(ceil - knee, 1e-3)
        v = np.where(over, knee + room * np.tanh((v - knee) / room), v)
    return np.clip(v, 0, 1)


def grade_for(colour, clip, seconds):
    """Merge every matching entry of plan/color.json in order; later entries refine earlier ones."""
    import fnmatch
    merged = {}
    for e in colour.get("grades", []):
        if fnmatch.fnmatch(clip, e.get("clip", "*")) and e.get("in", 0) <= seconds < e.get("out", 1e12):
            cdl = {**merged.get("cdl", {})}
            for k, val in e.get("cdl", {}).items():
                if k == "sat":
                    cdl[k] = cdl.get(k, 1.0) * val
                elif k == "offset":
                    cdl[k] = [a + b for a, b in zip(cdl.get(k, [0, 0, 0]), val)]
                else:
                    cdl[k] = [a * b for a, b in zip(cdl.get(k, [1, 1, 1]), val)]
            merged = {**merged, **{k: v for k, v in e.items() if k in ("knee", "ceiling")}, "cdl": cdl}
    return merged


def cube_for(j, clip, seconds):
    """Path of the LUT for this moment: the camera's conversion LUT with the shot's grade baked in."""
    import fnmatch
    luts = j.cfg.get("luts", {})
    base = next((v for k, v in luts.items() if fnmatch.fnmatch(clip, k)), None)
    colour = json.loads(j.p("plan", "color.json").read_text()) if j.p("plan", "color.json").exists() else None
    if not base or not colour:
        return base
    g = grade_for(colour, clip, seconds)
    if not g:
        return base
    key = hashlib.sha1((str(base) + json.dumps(g, sort_keys=True)).encode()).hexdigest()[:10]
    out = j.p("work", "luts", f"grade_{key}.cube")
    if not out.exists():
        size, v = read_cube(Path(base).expanduser())
        v = grade_values(v, g)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(f'TITLE "grade {key}"\nLUT_3D_SIZE {size}\n' + "\n".join("%.6f %.6f %.6f" % tuple(r) for r in v) + "\n")
    return str(out)


def midpoint(item, fps):
    if "grade_at" in item:                                   # a one-frame sample keeps its whole shot's grade
        return item["grade_at"]
    return float((item["src_frame"] + item["frames"] / 2) / fps)


def visible_runs(tl):
    """What is actually on screen, as runs: (start frame, frames, layer, item)."""
    marks = {0, tl["frames"]}
    for x in tl["segments"] + tl["broll"] + tl["angles"]:
        marks |= {x["start_frame"], x["start_frame"] + x["frames"]}
    marks = sorted(m for m in marks if 0 <= m <= tl["frames"])
    for a, b in zip(marks, marks[1:]):
        for layer in ("broll", "angles", "segments"):
            it = next((x for x in tl[layer] if x["start_frame"] <= a < x["start_frame"] + x["frames"]), None)
            if it:
                yield a, b - a, layer, it
                break


def frame_rgb(j, media, picture, item, src_frame, w, h):
    from crew import ffmpeg_bin
    fps = Fraction(j.cfg["fps"])
    m = media[item["clip"]]
    pre = ["-loop", "1"] if m["kind"] == "still" else ["-ss", f"{float(src_frame / fps):.4f}"]
    r = subprocess.run([ffmpeg_bin(), "-v", "error", "-nostdin", *pre, "-i", m["path"], "-frames:v", "1", "-vf",
                        picture(j, media, item, w, h) + ",format=rgb24", "-f", "rawvideo", "-"], capture_output=True)
    if r.returncode or len(r.stdout) < w * h * 3:
        raise RuntimeError(r.stderr.decode(errors="replace")[-400:])
    return np.frombuffer(r.stdout[: w * h * 3], np.uint8).reshape(h, w, 3)


def stats(img):
    v = img.reshape(-1, 3) / 255.0
    luma = v @ [0.2126, 0.7152, 0.0722]
    mid = v[(luma > 0.2) & (luma < 0.8)]
    mid = mid if len(mid) > 100 else v
    mx, mn = mid.max(axis=1), mid.min(axis=1)
    return {"p2": float(np.percentile(luma, 2)), "p50": float(np.percentile(luma, 50)), "p98": float(np.percentile(luma, 98)),
            "clip": float((v.max(axis=1) > 0.985).mean() * 100), "hot": float((luma > 0.9).mean() * 100),
            "rg": float(np.median(mid[:, 0]) / max(np.median(mid[:, 1]), 1e-3)),
            "bg": float(np.median(mid[:, 2]) / max(np.median(mid[:, 1]), 1e-3)),
            "sat": float(np.median((mx - mn) / np.maximum(mx, 1e-3)))}


def colour_report(j, tl, picture, only=None):
    """One graded frame of every shot on screen, with measurements and contact sheets."""
    media, fps = j.media(), Fraction(tl["fps"])
    runs = [r for r in visible_runs(tl) if not media[r[3]["clip"]].get("asset")]
    shots, seen = [], []
    for a, n, layer, it in runs:
        src = it["src_frame"] + a - it["start_frame"] + n // 2
        t = float(src / fps)
        if any(c == it["clip"] and abs(t - u) < 6 for c, u in seen):      # same clip, same moment: one sample is enough
            continue
        if only and not re.search(only, it["clip"]):
            continue
        seen.append((it["clip"], t))
        shots.append((a, layer, it, src, t))
    out = j.p("qc", "color")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    w, h = 480, 270
    rows, tiles = [], []
    for k, (a, layer, it, src, t) in enumerate(shots):
        img = frame_rgb(j, media, picture, {**it, "zoom": 1.0, "src_frame": src, "frames": 1, "grade_at": midpoint(it, fps)}, src, w, h)
        s = stats(img)
        rows.append(f"| {k} | {float(a/fps):.1f} | {it['clip']} | {t:.1f} | {s['p2']:.2f} | {s['p50']:.2f} | {s['p98']:.2f} | "
                    f"{s['hot']:.1f} | {s['clip']:.1f} | {s['rg']:.3f} | {s['bg']:.3f} | {s['sat']:.2f} |")
        tiles.append((k, img))
    ref = (json.loads(j.p("plan", "color.json").read_text()) if j.p("plan", "color.json").exists() else {}).get("reference")
    clips = sorted({it["clip"] for _, _, it, _, _ in shots})
    desc = lambda c: f"{c} ({media[c].get('vcodec') or media[c]['kind']} {media[c].get('width', 0)}x{media[c].get('height', 0)})"
    primary = [c for c in clips if ref and fnmatch.fnmatch(c, ref)]
    others = [c for c in clips if c not in primary]
    cams = (f"Reference (plan/color.json \"reference\": {ref}): {', '.join(map(desc, primary)) or 'not on screen'}. "
            if ref else "No reference camera set yet (plan/color.json \"reference\"). ")
    md = ["# Colour samples (after the current grade)", "",
          cams + f"Other clips sampled: {', '.join(map(desc, others)) or 'none'}.", "",
          "| # | at | clip | source s | black p2 | mid p50 | white p98 | % above 0.9 | % clipped | R/G mid | B/G mid | sat |",
          "|" + "---|" * 12, *rows]
    j.p("qc", "color", "stats.md").write_text("\n".join(md) + "\n")
    from crew import ffmpeg_bin
    cols = 4
    for page in range(0, len(tiles), 16):
        chunk = tiles[page: page + 16]
        canvas = np.zeros((((len(chunk) + cols - 1) // cols) * (h + 8), cols * (w + 8), 3), np.uint8)
        for i, (k, img) in enumerate(chunk):
            y, x = (i // cols) * (h + 8), (i % cols) * (w + 8)
            canvas[y: y + h, x: x + w] = img
            canvas[y: y + 26, x: x + 14 * len(str(k)) + 10] //= 4
            _digits(canvas, str(k), x + 6, y + 5)
        subprocess.run([ffmpeg_bin(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                        f"{canvas.shape[1]}x{canvas.shape[0]}", "-i", "-", "-frames:v", "1", str(out / f"sheet_{page//16+1}.jpg")],
                       input=canvas.tobytes(), check=True)
    return len(shots), out


_FONT = {"0": "111101101101111", "1": "010110010010111", "2": "111001111100111", "3": "111001111001111",
         "4": "101101111001001", "5": "111100111001111", "6": "111100111101111", "7": "111001001001001",
         "8": "111101111101111", "9": "111101111001111"}


def _digits(canvas, text, x, y, s=3):
    for ch in text:
        for i, bit in enumerate(_FONT.get(ch, "")):
            if bit == "1":
                canvas[y + (i // 3) * s: y + (i // 3 + 1) * s, x + (i % 3) * s: x + (i % 3 + 1) * s] = 255
        x += 4 * s


# ---------------------------------------------------------------- real time and continuity
def clock_offsets(j, media):
    """Seconds to add to each camera folder's clock to put every clip on one clock (the folder with most synced clips)."""
    when = lambda c: datetime.fromisoformat(media[c]["created"].replace("Z", "+00:00")).timestamp()
    found = {}
    for v, table in j.cfg.get("synced", {}).items():
        for o, r in table.items():
            if media[v].get("created") and media[o].get("created") and r.get("score", 0) >= 0.6:
                fv, fo = str(Path(media[v]["path"]).parent), str(Path(media[o]["path"]).parent)
                if fv != fo:          # v's time 0 is o's time `offset`
                    found.setdefault((fv, fo), []).append(when(o) + r["offset"] - when(v))
    out = {}
    for (fv, fo), d in found.items():
        if "7C" in fv and "7C" not in fo:
            out[fv] = float(np.median(d))
    return out


def real_time(media, offsets, clip, seconds):
    m = media[clip]
    if m.get("asset") or not m.get("created"):
        return None
    base = datetime.fromisoformat(m["created"].replace("Z", "+00:00")).timestamp()
    return base + offsets.get(str(Path(m["path"]).parent), 0.0) + seconds


def continuity_report(j, tl, picture):
    """Every picture change with the wall-clock time of what is shown, and the frames either side of it."""
    from crew import ffmpeg_bin, words_of
    media, fps = j.media(), Fraction(tl["fps"])
    off = clock_offsets(j, media)
    clock = lambda t: "-" if t is None else datetime.fromtimestamp(t).strftime("%H:%M:%S")
    runs = list(visible_runs(tl))
    rows, pairs, prev = [], [], None
    for a, n, layer, it in runs:
        src = it["src_frame"] + a - it["start_frame"]
        rt = real_time(media, off, it["clip"], float(src / fps))
        seg = next(s for s in tl["segments"] if s["start_frame"] <= a < s["start_frame"] + s["frames"])
        vo = real_time(media, off, seg["clip"], float((seg["src_frame"] + a - seg["start_frame"]) / fps))
        flags = []
        if layer == "broll" and rt and vo and abs(rt - vo) > 90:
            flags.append(f"cutaway shot {abs(rt-vo)/60:.0f} min {'before' if rt < vo else 'after'} the words")
        if prev and rt and prev[0]:
            if rt < prev[0] - 20:
                flags.append(f"clock goes BACK {(prev[0]-rt)/60:.1f} min")
            elif rt - prev[1] > 240:
                flags.append(f"skips ahead {(rt-prev[1])/60:.0f} min")
        k = len(rows)
        words = " ".join(w["w"] for w in words_of(j, seg["clip"])
                         if (seg["src_frame"] + a - seg["start_frame"]) / fps <= w["s"] <
                         (seg["src_frame"] + a - seg["start_frame"] + n) / fps)[:70]
        rows.append(f"| {k} | {float(a/fps):.1f} | {float(n/fps):.1f} | {layer} | {seg['id']} {seg['beat']} | {it['clip'][-12:]} @ "
                    f"{float(src/fps):.1f} | {clock(rt)} | {'; '.join(flags)} | {words} |")
        if prev:
            pairs.append((k, prev[2], prev[3], it, src))
        prev = (rt, (rt or 0) + float(n / fps), it, it["src_frame"] + a - it["start_frame"] + n - 1)
    out = j.p("qc", "continuity")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    md = ["# Picture changes in cut order", "", "Clock is the Pocket 3 clock; A7C clips are shifted onto it.", "",
          "| # | at | len | layer | segment | source | clock | flags | words |", "|" + "---|" * 9, *rows]
    (out / "changes.md").write_text("\n".join(md) + "\n")
    w, h, per = 384, 216, 8
    for page in range(0, len(pairs), per):
        chunk = pairs[page: page + per]
        canvas = np.zeros((len(chunk) * (h + 10), 2 * w + 24, 3), np.uint8)
        for i, (k, a_it, a_src, b_it, b_src) in enumerate(chunk):
            y = i * (h + 10)
            canvas[y: y + h, :w] = frame_rgb(j, media, picture, {**a_it, "src_frame": a_src, "frames": 1}, a_src, w, h)
            canvas[y: y + h, w + 24:] = frame_rgb(j, media, picture, {**b_it, "src_frame": b_src, "frames": 1}, b_src, w, h)
            canvas[y: y + 26, : 14 * len(str(k)) + 10] //= 4
            _digits(canvas, str(k), 6, y + 5)
        subprocess.run([ffmpeg_bin(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                        f"{canvas.shape[1]}x{canvas.shape[0]}", "-i", "-", "-frames:v", "1", str(out / f"joins_{page//per+1:02d}.jpg")],
                       input=canvas.tobytes(), check=True)
    return len(rows), out


# ---------------------------------------------------------------- pauses
def pauses_report(j, tl, mics, minimum=0.45):
    """Silences inside the spoken pieces, measured on the sound itself, with the words either side."""
    from crew import words_of, active_db
    media, fps, sr = j.media(), Fraction(tl["fps"]), 16000
    md = ["# Pauses inside the cut", "", "`remove` is a suggested source range for plan/aroll.json segments[].remove.", "",
          "| segment | at (cut) | pause s | remove | words before | words after |", "|" + "---|" * 6]
    total = 0.0
    for s in tl["segments"]:
        if media[s["clip"]].get("asset") or not s["text"].strip():
            continue
        t0, dur = float(s["src_frame"] / fps), float(s["frames"] / fps)
        x, _ = mics.mix(s["clip"], t0, dur, sr, s["mics"] or None)
        hop = sr // 50
        if len(x) < hop * 10:
            continue
        db = 20 * np.log10(np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1)) + 1e-9)
        loud = active_db(x, sr)
        thresh = min(loud - 18, max(np.percentile(db, 10) + 9, loud - 28))
        quiet = db < thresh
        words = words_of(j, s["clip"])
        i = 0
        while i < len(quiet):
            if not quiet[i]:
                i += 1
                continue
            k = i
            while k < len(quiet) and (quiet[k] or (k + 3 < len(quiet) and quiet[k + 1: k + 4].all() and k > i)):
                k += 1
            a, b = t0 + i * 0.02, t0 + k * 0.02
            i = k + 1
            if b - a < minimum:
                continue
            head, tail = a - t0 < 0.1, t0 + dur - b < 0.1
            ra, rb = (a if head else a + 0.14), (b if tail else b - 0.10)
            if rb - ra < 0.2:
                continue
            before = " ".join(w["w"] for w in words if t0 - 0.2 <= w["s"] < a + 0.1)[-45:]
            after = " ".join(w["w"] for w in words if b - 0.25 <= w["s"] < t0 + dur)[:45]
            total += rb - ra
            md.append(f"| {s.get('base', s['id'])} | {float(s['start_frame']/fps) + a - t0:.1f} | {b-a:.2f} | "
                      f"[{ra:.2f}, {rb:.2f}]{' (lead-in)' if head else ' (tail)' if tail else ''} | {before} | {after} |")
    md.insert(3, f"Removable in total if all were taken: {total:.1f}s")
    j.p("analysis", "pauses.md").write_text("\n".join(md) + "\n")
    return total


# ---------------------------------------------------------------- captions
WEAK_END = {"a", "an", "the", "and", "or", "but", "to", "of", "in", "on", "for", "with", "my", "your", "i", "i'm",
            "it's", "so", "that", "is", "if", "at", "this", "we", "just", "gonna", "going"}


def sentences(words):
    cur = []
    for w in words:
        if cur and (w["s"] - cur[-1]["e"] > 0.9 or cur[-1]["w"].rstrip('"')[-1:] in ".?!" or
                    (w.get("who") and cur[-1].get("who") and w["who"] != cur[-1]["who"]) or w.get("brk")):
            yield cur
            cur = []
        cur.append(w)
    if cur:
        yield cur


def split_cue(words, limit=76):
    """Break a long sentence where a reader would pause: after punctuation, before a joining word, never after a weak word."""
    text = " ".join(w["w"] for w in words)
    if len(text) <= limit or len(words) < 4:
        return [words]
    best, score = None, 1e9
    for i in range(2, len(words) - 1):
        left = len(" ".join(w["w"] for w in words[:i]))
        s = abs(left - len(text) / 2) / len(text) * 3
        last, nxt = words[i - 1]["w"].lower(), words[i]["w"].lower()
        if last[-1:] in ",;:—":
            s -= 1.2
        if words[i]["s"] - words[i - 1]["e"] > 0.25:
            s -= 0.7
        if nxt.strip(",.") in ("and", "but", "so", "because", "cause", "or", "then", "if", "when", "which"):
            s -= 0.5
        if last.strip(",.") in WEAK_END:
            s += 1.5
        if s < score:
            best, score = i, s
    return split_cue(words[:best], limit) + split_cue(words[best:], limit)


def two_lines(text, width=40):
    if len(text) <= width:
        return text
    parts = text.split()
    best = min(range(1, len(parts)), key=lambda i: max(len(" ".join(parts[:i])), len(" ".join(parts[i:]))) +
               (8 if parts[i - 1].lower().strip(",.") in WEAK_END else 0) - (6 if parts[i - 1][-1] in ",.?!" else 0))
    return " ".join(parts[:best]) + "\n" + " ".join(parts[best:])


def draft_cues(j, tl, words, fixes):
    """Sentence-shaped cues, stored in source time so later timing changes carry them along."""
    fix = lambda s: re.sub(r"[\w'-]+", lambda m: fixes.get(m[0], m[0]), s)
    byseg = {s["id"]: s for s in tl["segments"]}
    fps = Fraction(tl["fps"])
    cues = []
    for sent in sentences(words):
        for group in split_cue(sent):
            first, last = byseg[group[0]["seg"]], byseg[group[-1]["seg"]]
            src = lambda s, t: float(s["src_frame"] / fps) + t - float(s["start_frame"] / fps)
            text = re.sub(r"\s+", " ", fix(" ".join(w["w"] for w in group))).replace(" -", "-").strip()
            if not text:
                continue
            cues.append({"seg": first.get("base", first["id"]), "to_seg": last.get("base", last["id"]),
                         "clip": first["clip"], "in": round(src(first, group[0]["s"]), 2),
                         "to_clip": last["clip"], "out": round(src(last, group[-1]["e"]), 2), "text": two_lines(text)})
    return cues


def place_cues(tl, cues, warns=None):
    """Source-time cues onto the cut. Returns [(start, end, text)] in timeline seconds, tidied for reading."""
    fps = Fraction(tl["fps"])

    def where(clip, t, after, floor=0.0, seg=None):
        """Timeline time of a source moment. A moment can appear twice (hook reuse): exact hits beat near ones,
        and an end is looked for after its start."""
        found = []
        for s in tl["segments"]:
            if s["clip"] != clip or (seg and s.get("base", s["id"]) != seg):
                continue
            a, b = float(s["src_frame"] / fps), float((s["src_frame"] + s["frames"]) / fps)
            at = float(s["start_frame"] / fps)
            if a - 0.15 <= t <= b + 0.15:
                off = max(a - t, t - b, 0)
                found.append((off, at + min(max(t - a, 0), b - a)))
            else:
                gap = (a - t) if after else (t - b)
                if 0 < gap < 2.5:
                    found.append((1 + gap, at if after else at + b - a))
        found = [f for f in found if f[1] >= floor]
        if not found:
            return None
        return min(found, key=lambda f: (f[0], f[1] - floor))[1]

    out = []
    for c in cues:
        s = where(c["clip"], c["in"], True, seg=c.get("seg"))
        e = None if s is None else where(c.get("to_clip", c["clip"]), c["out"], False, s, c.get("to_seg"))
        if s is None or e is None:
            if warns is not None:
                warns.append(f"caption not in the cut any more: {c['text'][:40]!r}")
            continue
        out.append([s, max(e, s + 0.3), c["text"]])
    out.sort()
    total = float(tl["frames"] / fps)
    for i, c in enumerate(out):
        nxt = out[i + 1][0] if i + 1 < len(out) else total
        want = max(1.1, len(c[2]) / 17)                      # about 17 characters a second reads comfortably
        c[1] = min(max(c[1] + 0.25, c[0] + want), nxt - 0.04) if nxt - 0.04 > c[0] else c[1]
        if 0 < nxt - c[1] < 0.3:
            c[1] = nxt - 0.04
    return [tuple(c) for c in out]


# ---------------------------------------------------------------- animated cards
IN, OUT = 0.5, 0.45


def card_seconds(c):
    """3 to 5 seconds of hold depending on how much there is to read, plus the way in and out."""
    if c.get("kind") in ("caption", "logo") or c.get("exact_dur"):
        return c.get("dur", 3)
    read = 2.4 + 0.045 * len(c.get("title", "") + c.get("sub", ""))
    return round(min(5.0, max(3.0, c.get("hold", read))) + IN + OUT, 3)


def animate(ffmpeg_run, png, out, c, W, H, fps):
    d = c["dur"]
    kind = c.get("kind", "nametag")
    tin, tout = (0.14, 0.12) if kind == "caption" else (min(IN, d / 3), min(OUT, d / 3))
    D = int(0.04 * H) if kind == "caption" else int(0.16 * W if kind not in ("pill", "cta") else 0.14 * H)
    ease_in = f"pow(1-min(t/{tin},1),3)"
    ease_out = f"pow(max((t-{d - tout:.3f})/{tout},0),3)"
    move = f"{D}*({ease_in}+{ease_out})"
    x, y = (f"{D}+{move}", f"{D}") if kind in ("nametag", "quote") else (f"{D}", f"{D}+{move}" if kind == "pill" else f"{D}-{move}")
    vf = (f"format=rgba,fade=t=in:st=0:d={tin}:alpha=1,fade=t=out:st={d - tout:.3f}:d={tout}:alpha=1,"
          f"pad={W + 2*D}:{H + 2*D}:{D}:{D}:color=black@0,crop={W}:{H}:x='{x}':y='{y}',format=yuva444p10le")
    ffmpeg_run(["-loop", "1", "-framerate", fps, "-i", png, "-vf", vf, "-frames:v", round(d * Fraction(fps)),
                "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0",
                "-video_track_timescale", "30000", out])


# ---------------------------------------------------------------- buses
VOICE, NAT, ASSET, MUSIC_GAP, MUSIC_DUCK, SFX = -20.0, -31.0, -26.0, -28.0, 10.0, -26.0


def amp(db):
    return 10 ** (db / 20)


def run_filter(ffmpeg, x, sr, chain):
    r = subprocess.run([ffmpeg, "-v", "error", "-f", "f32le", "-ar", str(sr), "-ac", "1", "-i", "-", "-af", chain,
                        "-f", "f32le", "-ar", str(sr), "-ac", "1", "-"], input=x.astype("<f4").tobytes(), capture_output=True)
    if r.returncode:
        raise RuntimeError(r.stderr.decode(errors="replace")[-400:])
    y = np.frombuffer(r.stdout, "<f4").copy()
    return np.pad(y[: len(x)], (0, max(0, len(x) - len(y))))


def denoise(n, sr):
    d = sr // 40                                             # afftdn delays by 25 ms; take it off again
    return f"apad=pad_len={d},afftdn=nr={n},atrim=start_sample={d},asetpts=PTS-STARTPTS"


def envelope_db(x, sr, hop_s=0.02):
    hop = int(sr * hop_s)
    n = int(np.ceil(len(x) / hop))
    p = np.pad(x, (0, n * hop - len(x))).reshape(n, hop)
    return 20 * np.log10(np.sqrt((p ** 2).mean(axis=1)) + 1e-9), hop


def follow(target_db, hop_s, attack, release):
    """Smooth a gain curve in dB: fast to turn down (attack), slow to come back (release)."""
    out = np.empty_like(target_db)
    g = target_db[0]
    ka, kr = np.exp(-hop_s / max(attack, 1e-3)), np.exp(-hop_s / max(release, 1e-3))
    for i, t in enumerate(target_db):
        k = ka if t < g else kr
        g = t + (g - t) * k
        out[i] = g
    return out


def apply_curve(x, curve_db, hop):
    t = (np.arange(len(curve_db)) + 0.5) * hop
    return (x * 10 ** (np.interp(np.arange(len(x)), t, curve_db) / 20)).astype(np.float32)


def speech_mask(x, sr, words, hop_s=0.02):
    """Where someone is talking: the speech detector bundled with faster-whisper, plus the transcript."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    n = int(np.ceil(len(x) / int(sr * hop_s)))
    mask = np.zeros(n, bool)
    low = x[:: sr // 16000].astype(np.float32)
    for s in get_speech_timestamps(low, VadOptions(threshold=0.35, min_silence_duration_ms=200, speech_pad_ms=120)):
        mask[int(s["start"] / 16000 / hop_s): int(np.ceil(s["end"] / 16000 / hop_s))] = True
    for w in words:
        if w["e"] - w["s"] < 1.2:
            mask[int(max(0, w["s"] - 0.08) / hop_s): int((w["e"] + 0.12) / hop_s)] = True
    return mask


def ride_voice(x, sr, mask):
    """Even out the voice bus: ride speech toward one level and hold clatter between words well under it."""
    db, hop = envelope_db(x, sr)
    n = len(db)
    mask = np.pad(mask[:n], (0, max(0, n - len(mask))))
    gain = np.zeros(n)
    half = int(0.9 / 0.02)
    for i in range(n):
        lo, hi = max(0, i - half), min(n, i + half)
        win = db[lo:hi][mask[lo:hi] & (db[lo:hi] > -50)]
        if mask[i] and len(win) > 8:
            gain[i] = np.clip(VOICE - np.percentile(win, 85), -9, 5)
    # carry the speech gain through short gaps so that it does not pump
    idx = np.where(mask)[0]
    if len(idx):
        gain = np.interp(np.arange(n), idx, gain[idx])
    gain = follow(gain, 0.02, 0.12, 0.35)
    ceiling = np.where(mask, VOICE + 3.0, VOICE - 9.0)       # loudest allowed 20 ms block in and out of speech
    cap = np.minimum(0.0, ceiling - (db + gain))
    cap = np.minimum(cap, np.roll(cap, -1))                  # look one block ahead
    cap = follow(cap, 0.02, 0.004, 0.18)
    return apply_curve(x, gain + cap, hop)


def load_audio(ffmpeg, path, sr, start, dur):
    from audiosync import pcm
    return pcm(ffmpeg, path, 0, sr, start, dur)


def fades(x, sr, fin, fout):
    a, b = min(int(fin * sr), len(x) // 2), min(int(fout * sr), len(x) // 2)
    if a:
        x[:a] *= np.sin(np.linspace(0, np.pi / 2, a))
    if b:
        x[-b:] *= np.cos(np.linspace(0, np.pi / 2, b))
    return x


def place(bus, x, at, sr):
    i = int(round(at * sr))
    x = x[: max(0, len(bus) - i)]
    bus[i: i + len(x)] += x


# a gentle pocket in the music where a voice is understood (most of that sits about 2-5 kHz)
MUSIC_EQ = {"on": True, "freq": 3200, "q": 0.9, "gain_db": -5.0, "bridge_s": 2.5, "attack": 0.12, "release": 0.8}


def talk_envelope(talking, hop_s, bridge_s, attack, release):
    """0..1 per block: in while someone talks, held through short gaps, out only for long ones."""
    held = talking.copy()
    idx = np.where(talking)[0]
    for a, b in zip(idx, idx[1:]):
        if 1 < b - a <= bridge_s / hop_s:
            held[a:b] = True
    ahead = int(round(0.16 / hop_s))
    for i in np.where(held)[0]:
        held[max(0, i - ahead): i] = True
    return -follow(np.where(held, -1.0, 0.0), hop_s, attack, release), held


def band_power(x, sr, lo, hi):
    n = 4096
    if len(x) < n:
        return 0.0
    f = np.fft.rfftfreq(n, 1 / sr)
    sel = (f >= lo) & (f < hi)
    seg = x[: len(x) // n * n].reshape(-1, n) * np.hanning(n)
    return float((np.abs(np.fft.rfft(seg, axis=1)[:, sel]) ** 2).mean())


def duck_voice_band(music, voice, talking, hop, sr, spec, ffmpeg):
    """The music keeps its level but gives up the speech band while someone is talking."""
    eq = {**MUSIC_EQ, **spec}
    if not eq["on"] or not talking.any():
        return music, {"on": False}
    env, held = talk_envelope(talking, hop / sr, eq["bridge_s"], eq["attack"], eq["release"])
    full = np.interp(np.arange(len(music)), (np.arange(len(env)) + 0.5) * hop, env).astype(np.float32)
    dipped = run_filter(ffmpeg, music, sr, f"equalizer=f={eq['freq']}:t=q:w={eq['q']}:g={eq['gain_db']}")
    out = (music + (dipped - music) * full).astype(np.float32)

    def change(sel, lo, hi):
        a, b = band_power(music[sel], sr, lo, hi), band_power(out[sel], sr, lo, hi)
        return round(float(10 * np.log10((b + 1e-12) / (a + 1e-12))), 2) if a > 1e-9 else None
    inside, outside = full > 0.95, full < 0.05
    said = np.interp(np.arange(len(voice)), (np.arange(len(talking)) + 0.5) * hop, talking.astype(float))[: len(voice)] > 0.5
    bands = [(300, 1000), (1000, 2000), (2000, 3000), (3000, 4000), (4000, 5000), (5000, 6500), (6500, 10000)]
    total = sum(band_power(voice[said], sr, a, b) for a, b in bands) or 1.0
    return out, {"on": True, **eq, "seconds_in": round(float(inside.sum() / sr), 1),
                 "seconds_out": round(float(outside.sum() / sr), 1),
                 "music_change_db": {f"{a}-{b}": {"talking": change(inside, a, b), "long_gaps": change(outside, a, b)} for a, b in bands},
                 "voice_share_pct": {f"{a}-{b}": round(100 * band_power(voice[said], sr, a, b) / total, 1) for a, b in bands}}


def mix_buses(j, tl, sr, words, dialogue, active_db, ffmpeg):
    """Separate mono buses (voice, natural sound, intro/outro, music, effects), each leveled and limited."""
    media, fps = j.media(), Fraction(tl["fps"])
    au, v = tl["audio"], tl["audio"].get("voice", {})
    total = round(tl["frames"] / fps * sr)
    spoken = lambda s: not media[s["clip"]].get("asset") and bool(s["text"].strip())
    chans = v.get("channels", {"a7c": {"denoise": 16}})

    def channel(x, s):
        """Extra treatment for pieces that only have a weaker microphone."""
        if len(s["mics"]) == 1 and chans.get(s["mics"][0], {}).get("denoise"):
            return run_filter(ffmpeg, x, sr, denoise(chans[s["mics"][0]]["denoise"], sr))
        return x

    voice = dialogue(j, tl, sr, "mix", keep=spoken, target=VOICE, treat=channel)
    chain = []
    if v.get("highpass", 80):
        chain.append(f"highpass=f={v.get('highpass', 80)}")
    if v.get("denoise"):
        chain.append(denoise(v["denoise"], sr))
    if v.get("expander", True):
        chain.append(f"agate=threshold={amp(v.get('expander_db', -37)):.4f}:ratio=1.8:range=0.3:attack=8:release=250:knee=4")
    if v.get("compress", True):
        chain.append("acompressor=threshold=-24dB:ratio=4:attack=10:release=180:makeup=2.5:knee=6")
    voice = run_filter(ffmpeg, voice, sr, ",".join(chain) or "anull")
    mask = speech_mask(voice, sr, words)
    db, _ = envelope_db(voice, sr)
    talk = db[mask[: len(db)] & (db > -50)]
    if len(talk):
        voice *= amp(float(np.clip(VOICE - np.percentile(talk, 85), -10, 10)))
    if v.get("ride", True):
        voice = ride_voice(voice, sr, mask)
    if v.get("limiter", True):
        voice = run_filter(ffmpeg, voice, sr, f"alimiter=limit={amp(-7):.4f}:attack=5:release=60:level=disabled:latency=1")

    nat = dialogue(j, tl, sr, "mix", keep=lambda s: not media[s["clip"]].get("asset") and not s["text"].strip(), target=NAT)
    for b in tl["broll"]:
        if b["nat_db"] is None or not media[b["clip"]]["audio"]:
            continue
        x = load_audio(ffmpeg, media[b["clip"]]["path"], sr, float(b["src_frame"] / fps), float(b["frames"] / fps))
        if len(x) > sr // 4 and active_db(x, sr) > -70:
            x *= amp(float(np.clip(NAT + np.clip(b["nat_db"] + 24, -6, 3) - active_db(x, sr), -24, 12)))
            place(nat, fades(x, sr, 0.15, 0.2), float(b["start_frame"] / fps), sr)
    ndb, hop = envelope_db(nat, sr)                          # no clatter in natural sound louder than a quiet voice
    nat = apply_curve(nat, follow(np.minimum(0.0, (VOICE - 7) - ndb), 0.02, 0.004, 0.2), hop)

    asset = np.zeros(total, np.float32)
    for s in tl["segments"]:
        m = media[s["clip"]]
        if not m.get("asset") or not m["audio"] or s.get("mute"):
            continue
        x = load_audio(ffmpeg, m["path"], sr, float(s["src_frame"] / fps), float(s["frames"] / fps))
        if active_db(x, sr) > -70:
            x *= amp(ASSET - active_db(x, sr))
            place(asset, fades(x, sr, 0.05, 0.35), float(s["start_frame"] / fps), sr)

    # how far the music should be turned down: 1 where someone talks, with a hold so it does not bob between words
    vdb, hop = envelope_db(voice, sr)
    talking = mask[: len(vdb)] & (vdb > -42)
    talking = np.pad(talking, (0, len(vdb) - len(talking)))
    held = talking.copy()
    for i in np.where(talking)[0]:
        held[max(0, i - 8): i + 40] = True                   # 160 ms ahead, 800 ms after
    duck = follow(np.where(held, -1.0, 0.0), 0.02, 0.12, 0.6)
    duck_full = np.interp(np.arange(total), (np.arange(len(duck)) + 0.5) * hop, duck)

    music, sfx = np.zeros(total, np.float32), np.zeros(total, np.float32)
    for m in au.get("music", []):
        x = load_audio(ffmpeg, m["file"], sr, m.get("in", 0), m["dur"])
        if not len(x) or active_db(x, sr) < -70:
            continue
        x = x * amp(m.get("level", MUSIC_GAP) - active_db(x, sr))
        x = run_filter(ffmpeg, x, sr, "acompressor=threshold=-28dB:ratio=2.5:attack=20:release=300:knee=4")
        x *= amp(m.get("level", MUSIC_GAP) - active_db(x, sr))
        x = fades(x, sr, max(m.get("fade_in", 1.0), 0.15), max(m.get("fade_out", 2.0), 0.4))
        if m.get("duck", True):
            i = int(round(m["at"] * sr))
            d = duck_full[i: i + len(x)]
            x[: len(d)] *= 10 ** (d * m.get("duck_db", MUSIC_DUCK) / 20)
        place(music, x, m["at"], sr)
    music, report = duck_voice_band(music, voice, talking, hop, sr, au.get("music_eq", {}), ffmpeg)
    from crew import save
    save(j.p("analysis", "music_eq.json"), report)
    for m in au.get("sfx", []):
        x = load_audio(ffmpeg, m["file"], sr, m.get("in", 0), m["dur"])
        if len(x) and active_db(x, sr) > -70:
            x = x * amp(m.get("level", SFX) - active_db(x, sr))
            place(sfx, fades(x, sr, 0.02, 0.08), m["at"], sr)
    limit = lambda x, db: run_filter(ffmpeg, x, sr, f"alimiter=limit={amp(db):.4f}:attack=5:release=80:level=disabled:latency=1")
    return {"voice": voice, "natural": limit(nat, -12), "intro_outro": limit(asset, -9),
            "music": limit(music, -12), "effects": limit(sfx, -10)}


def too_loud(master, buses, sr, words_mask_voice):
    """400 ms windows of the finished sound that stand out above normal talking, and which bus caused them."""
    db, hop = envelope_db(master, sr, 0.1)
    k = 4
    mom = np.array([10 * np.log10(np.mean(10 ** (db[i: i + k] / 10)) + 1e-12) for i in range(0, max(1, len(db) - k))])
    vdb, _ = envelope_db(buses["voice"], sr, 0.1)
    talk = np.array([mom[i] for i in range(len(mom)) if vdb[i: i + k].max() > -35])
    if not len(talk):
        return 0.0, []
    ref = float(np.median(talk))
    hits, i = [], 0
    while i < len(mom):
        if mom[i] > ref + 3.5:
            j0 = i
            while i < len(mom) and mom[i] > ref + 3.5:
                i += 1
            a, b = int(j0 * hop), int((i + k) * hop)
            share = {n: float(np.mean(x[a:b] ** 2)) for n, x in buses.items()}
            hits.append((j0 * 0.1, (i - j0 + k) * 0.1, float(mom[j0:i].max() - ref), max(share, key=share.get)))
        i += 1
    return ref, hits
