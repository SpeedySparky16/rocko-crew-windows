#!/usr/bin/env python3
"""Extract exact frames, or make a contact sheet of every shot.

    "$MEDIA_PY" frames.py SOURCE --frames 0,72,140 --out DIR        full-size PNGs named f000072.png
    "$MEDIA_PY" frames.py SOURCE --at 1.5,3.0 --out DIR              same, by time (frame = floor(t * fps))
    "$MEDIA_PY" frames.py SOURCE --sheet cuts.json --out sheet.png   first / middle / last frame of each shot
    "$MEDIA_PY" frames.py SOURCE --every 1.0 --out sheet.png         one frame per second, 6 across

Frame numbers count decoded frames from 0, the same numbering cuts.py and diff.py use.
"""
import argparse
import json
import math
from fractions import Fraction
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from vidlib import analysis_size, fps_of, pick_frames, probe, tc

THUMB_W = 320


def font(size):
    return ImageFont.load_default(size=size)


def label(img, text, size=15):
    d = ImageDraw.Draw(img)
    f = font(size)
    box = d.textbbox((0, 0), text, font=f)
    d.rectangle((0, 0, box[2] + 10, box[3] + 8), fill=(0, 0, 0))
    d.text((5, 3), text, fill=(255, 255, 255), font=f)
    return img


def save_full(source, info, frames, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    size = (info["video"]["display_width"], info["video"]["display_height"])
    got = pick_frames(source, size, frames)
    for n in sorted(frames):
        if n not in got:
            print(f"frame {n}: past the end ({info['video']['frames']} frames)")
            continue
        p = out / f"f{n:06d}.png"
        Image.fromarray(got[n]).save(p)
        print(p)


def sheet(source, info, rows, out, cols):
    """rows: list of (row label, [frame numbers])."""
    fps = fps_of(info)
    size = analysis_size(info, THUMB_W)
    wanted = sorted({n for _, ns in rows for n in ns})
    got = pick_frames(source, size, wanted)
    tw, th = size
    head, pad = 26, 6
    W = pad + cols * (tw + pad)
    H = sum(head + th + pad for _ in rows) + pad
    canvas = Image.new("RGB", (W, H), (24, 24, 28))
    d = ImageDraw.Draw(canvas)
    y = pad
    for text, ns in rows:
        d.text((pad, y + 4), text, fill=(235, 235, 240), font=font(16))
        y += head
        for k, n in enumerate(ns[:cols]):
            if n in got:
                tile = label(Image.fromarray(got[n]), f"f{n}  {tc(float(Fraction(n) / fps))}")
                canvas.paste(tile, (pad + k * (tw + pad), y))
        y += th + pad
    canvas.save(out)
    print(f"{out}  ({len(rows)} rows, {len(got)} frames)")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--out", required=True)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--frames", help="frame numbers, comma separated")
    g.add_argument("--at", help="times in seconds, comma separated")
    g.add_argument("--sheet", help="cuts.json from cuts.py")
    g.add_argument("--every", type=float, help="seconds between frames on a sheet")
    a = ap.parse_args()
    info = probe(a.source)
    fps = fps_of(info)
    total = info["video"]["frames"]
    if a.frames or a.at:
        if a.frames:
            ns = [int(x) for x in a.frames.split(",") if x.strip()]
        else:
            ns = [int(math.floor(float(x) * fps + 1e-6)) for x in a.at.split(",") if x.strip()]
        save_full(a.source, info, ns, a.out)
    elif a.sheet:
        cuts = json.loads(Path(a.sheet).read_text(encoding="utf-8"))
        rows = []
        for s in cuts["shots"]:
            mid = (s["start_frame"] + s["end_frame"]) // 2
            ns = sorted({s["start_frame"], mid, s["end_frame"]})
            rows.append((f"shot {s['index']}  frames {s['start_frame']}-{s['end_frame']}  "
                         f"{tc(s['start'])} - {tc(s['end'])}  ({s['duration']:.3f} s)", ns))
        sheet(a.source, info, rows, a.out, 3)
    else:
        step = max(1, int(round(a.every * fps)))
        ns = list(range(0, total, step))
        rows = [(f"frames {chunk[0]}-{chunk[-1]}", chunk) for chunk in (ns[i:i + 6] for i in range(0, len(ns), 6))]
        sheet(a.source, info, rows, a.out, 6)


if __name__ == "__main__":
    main()
