#!/usr/bin/env python3
"""Scaffold an editable HyperFrames project that matches a source video: size, exact fps, length, shots and sound.

    "$MEDIA_PY" scaffold.py SOURCE --out PROJECT [--cuts cuts.json] [--graphic 1,3] [--words words.json --captions]

Every shot becomes one scene file, compositions/shotNN.html, mounted in index.html at its frame-exact place.
- Footage shots (default) show that stretch of the original, muted, cut from the original file: people on screen stay
  as filmed. Nothing is re-shot or generated.
- --graphic shots start empty on the background colour sampled from the shot, with reference frames in assets/ref/,
  for you to rebuild in HTML/CSS/GSAP.
The original sound plays once under everything (assets/source-audio.wav). --captions adds an editable caption layer
from words.py output. Writes rebuild.json (the shot list) and render.sh (renders at the source's exact fps).
"""
import argparse
import html
import json
import math
import shutil
import sys
from datetime import date
from fractions import Fraction
from pathlib import Path

import numpy as np
from PIL import Image

import fonts
from cuts import detect
from vidlib import EC, FFMPEG, fps_of, pick_frames, probe, run, write_json

GSAP_DIRS = sorted((EC / "tools" / "node" / "node_modules" / "hyperframes" / "dist" / "vendor" / "npm").glob("gsap@*"))
PLATE_LEAD = Fraction(1, 4)  # footage is read a quarter frame into each source frame, so rounding never shows its neighbour


def r6(x):
    return round(float(x), 6)


def floor6(x):
    """Scene start in whole microseconds, rounded down: never after its first frame, so that frame is never dropped."""
    return Fraction(math.floor(float(x) * 1_000_000), 1_000_000)


def bg_colour(rgb):
    """Most common colour of a frame (quantised), as #rrggbb."""
    q = (rgb // 16).reshape(-1, 3).astype(np.int32)
    keys, counts = np.unique(q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2], return_counts=True)
    k = int(keys[counts.argmax()])
    mask = (q[:, 0] * 256 + q[:, 1] * 16 + q[:, 2]) == k
    r, g, b = rgb.reshape(-1, 3)[mask].mean(axis=0)
    return f"#{int(r):02x}{int(g):02x}{int(b):02x}"


def plate(src, info, dest):
    v = info["video"]
    ok = (v["codec"] == "h264" and v["pix_fmt"] == "yuv420p" and not v["rotation"] and v["sar"] == "1"
          and any(c in (info["container"] or "") for c in ("mp4", "mov")))
    if ok:
        run([FFMPEG, "-v", "error", "-nostdin", "-i", src, "-map", "0:v:0", "-c", "copy", "-an", "-movflags", "+faststart", dest])
        return "copied (H.264 already)"
    run([FFMPEG, "-v", "error", "-nostdin", "-i", src, "-map", "0:v:0", "-an", "-c:v", "libx264", "-crf", "12",
         "-preset", "medium", "-pix_fmt", "yuv420p", "-fps_mode", "passthrough", "-movflags", "+faststart", dest])
    return "re-encoded to H.264 (CRF 12) for the browser"


SCENE = """<template>
  <style>
    #root {{ position: absolute; inset: 0; overflow: hidden; background: {bg}; }}
{css}
  </style>
  <div id="root" data-composition-id="{sid}" data-width="{W}" data-height="{H}">
{body}
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
{tweens}
    window.__timelines["{sid}"] = tl;
  </script>
</template>
"""


def footage_scene(sid, shot, W, H, dur, media_start):
    p = f"s{shot['index']:02d}-plate"
    css = f"    #{p} {{ position: absolute; left: 0; top: 0; width: {W}px; height: {H}px; object-fit: contain; }}"
    body = (f"    <!-- FOOTAGE, kept as cut from the original: shot {shot['index']}, source frames {shot['start_frame']}-"
            f"{shot['end_frame']} ({shot['start']:.3f}-{shot['end']:.3f} s).\n"
            f"         To rebuild it as graphics: delete the video, set the background and build here. -->\n"
            f'    <video id="{p}" class="clip" src="assets/source.mp4" data-start="0" data-duration="{r6(dur)}" '
            f'data-media-start="{r6(media_start)}" data-track-index="0" muted playsinline></video>')
    return SCENE.format(bg="#000", css=css, sid=sid, W=W, H=H, body=body, tweens="")


def graphic_scene(sid, shot, W, H, bg):
    st = f"s{shot['index']:02d}-stage"
    n = f"shot{shot['index']:02d}"
    css = f"    #{st} {{ position: absolute; inset: 0; }}"
    body = (f"    <!-- GRAPHIC: rebuild shot {shot['index']} here (source frames {shot['start_frame']}-{shot['end_frame']}, "
            f"{shot['duration']:.3f} s).\n         Reference frames: assets/ref/{n}_first.png, {n}_mid.png, {n}_last.png. "
            f"Background sampled from the middle frame.\n         Prefix every id with s{shot['index']:02d}-; "
            f"time tweens in seconds from the shot start. -->\n    <div id=\"{st}\"></div>")
    tweens = '    // tl.fromTo("#s%02d-title", { opacity: 0 }, { opacity: 1, duration: 0.5, ease: "power2.out" }, 0);' % shot["index"]
    return SCENE.format(bg=bg, css=css, sid=sid, W=W, H=H, body=body, tweens=tweens)


def captions_scene(caps, W, H, font_css):
    lines = []
    for k, c in enumerate(caps, 1):
        lines.append(f'    <div id="cap{k:03d}" class="clip cap" data-start="{r6(c["start"])}" '
                     f'data-duration="{r6(max(0.1, c["end"] - c["start"]))}">{html.escape(c["text"])}</div>')
    css = (font_css + "\n    .cap { position: absolute; left: 10%; right: 10%; bottom: 12%; text-align: center; color: #fff;\n"
           f"      font-family: \"ec-caption\", sans-serif; font-weight: 700; font-size: {round(H * 0.055)}px; line-height: 1.15;\n"
           "      text-shadow: 0 3px 10px rgba(0,0,0,.75); }")
    return SCENE.format(bg="transparent", css=css, sid="captions", W=W, H=H, body="\n".join(lines), tweens="")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source")
    ap.add_argument("--out", required=True, help="new project folder (must not exist or be empty)")
    ap.add_argument("--cuts", help="cuts.json from cuts.py (default: detect now with default settings)")
    ap.add_argument("--graphic", default="", help="shot numbers to rebuild as HTML graphics, e.g. 1,3")
    ap.add_argument("--words", help="words.json from words.py")
    ap.add_argument("--captions", action="store_true", help="add an editable caption layer from --words")
    a = ap.parse_args()

    src = str(Path(a.source).resolve())
    out = Path(a.out).resolve()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty: choose a new folder")
    if a.captions and not a.words:
        sys.exit("--captions needs --words (run words.py first)")
    info = probe(src)
    fps = fps_of(info)
    cuts = json.loads(Path(a.cuts).read_text(encoding="utf-8")) if a.cuts else detect(src)
    shots = cuts["shots"]
    frames = cuts["frames"]
    graphic = {int(x) for x in a.graphic.split(",") if x.strip()}
    unknown = graphic - {s["index"] for s in shots}
    if unknown:
        sys.exit(f"--graphic names shots that do not exist: {sorted(unknown)} (there are {len(shots)})")
    W, H = info["video"]["display_width"], info["video"]["display_height"]
    D = Fraction(frames) / fps

    for d in ("assets/ref", "compositions", "lib", "renders"):
        (out / d).mkdir(parents=True, exist_ok=True)
    if not GSAP_DIRS:
        sys.exit("GSAP not found in the local HyperFrames package (tools/node)")
    shutil.copy2(GSAP_DIRS[-1] / "dist" / "gsap.min.js", out / "lib" / "gsap.min.js")
    (out / "lib" / "NOTICE.txt").write_text(
        f"gsap.min.js: {GSAP_DIRS[-1].name}, copied from the local HyperFrames npm package (tools/node).\n"
        "GreenSock standard no-charge licence: https://gsap.com/standard-license\n", encoding="utf-8")

    plate_note = plate(src, info, out / "assets" / "source.mp4") if len(graphic) < len(shots) else "none (all shots graphic)"

    audio_html, audio_note = "", "none (the source has no sound)"
    if info["audio"]:
        run([FFMPEG, "-v", "error", "-nostdin", "-i", src, "-map", "0:a:0", "-c:a", "pcm_s16le", out / "assets" / "source-audio.wav"])
        offset = info["audio"]["start_time"] - info["video"]["start_time"]
        timing = f'data-start="{r6(max(offset, 0))}"' + (f' data-media-start="{r6(-offset)}"' if offset < 0 else "")
        audio_html = (f'      <audio id="source-audio" class="clip" src="assets/source-audio.wav" {timing} '
                      f'data-track-index="20" data-volume="1"></audio>')
        audio_note = f"assets/source-audio.wav (lossless copy; starts {offset:+.4f} s against the picture)"

    refs = {}
    want = {}
    for s in shots:
        if s["index"] in graphic:
            mid = (s["start_frame"] + s["end_frame"]) // 2
            want[s["index"]] = {"first": s["start_frame"], "mid": mid, "last": s["end_frame"]}
    got = pick_frames(src, (W, H), {n for v in want.values() for n in v.values()}) if want else {}

    hosts, manifest_shots = [], []
    for k, s in enumerate(shots):
        sid = f"shot{s['index']:02d}"
        b = floor6(Fraction(s["start_frame"]) / fps)
        e = D if k == len(shots) - 1 else floor6(Fraction(shots[k + 1]["start_frame"]) / fps)
        kind = "graphic" if s["index"] in graphic else "footage"
        if kind == "graphic":
            for name, n in want[s["index"]].items():
                p = out / "assets" / "ref" / f"{sid}_{name}.png"
                Image.fromarray(got[n]).save(p)
                refs.setdefault(sid, []).append(str(p.relative_to(out)))
            text = graphic_scene(sid, s, W, H, bg_colour(got[want[s["index"]]["mid"]]))
        else:
            text = footage_scene(sid, s, W, H, e - b, (Fraction(s["start_frame"]) + PLATE_LEAD) / fps)
        (out / "compositions" / f"{sid}.html").write_text(text, encoding="utf-8")
        hosts.append(f'      <div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" '
                     f'data-start="{r6(b)}" data-duration="{r6(e - b)}" data-track-index="0" data-track-kind="graphics" '
                     f'data-width="{W}" data-height="{H}" style="z-index: 1"></div>')
        manifest_shots.append({**s, "kind": kind, "scene": f"compositions/{sid}.html", "host_start": r6(b),
                               "host_duration": r6(e - b), "refs": refs.get(sid, [])})

    if a.captions:
        wj = json.loads(Path(a.words).read_text(encoding="utf-8"))
        css = fonts.install([{"alias": "ec-caption", "file": "Lato-Bold.ttf", "weight": 700}], out)
        css = "\n".join("    " + line for line in css.splitlines())
        (out / "compositions" / "captions.html").write_text(captions_scene(wj["captions"], W, H, css), encoding="utf-8")
        hosts.append(f'      <div id="captions" data-composition-id="captions" data-composition-src="compositions/captions.html" '
                     f'data-start="0" data-duration="{r6(D)}" data-track-index="1" data-track-kind="captions" '
                     f'data-width="{W}" data-height="{H}" style="z-index: 5"></div>')

    fps_text = f"{fps.numerator}/{fps.denominator}" if fps.denominator != 1 else str(fps.numerator)
    index = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <!-- Rebuild of {html.escape(Path(src).name)} made by rebuild-video scaffold.py on {date.today()}. Shot list: rebuild.json. -->
    <script src="lib/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: {W}px; height: {H}px; overflow: hidden; background: #000; }}
      #root {{ position: relative; width: 100%; height: 100%; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{r6(D)}" data-fps="{fps_text}" data-width="{W}" data-height="{H}">
{chr(10).join(hosts)}
{audio_html}
    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
    (out / "index.html").write_text(index, encoding="utf-8")
    (out / "render.sh").write_text(
        "#!/bin/sh\n# Render this rebuild at the source's exact frame rate (local render only).\nset -e\n"
        f'cd "$(dirname "$0")"\n. "{EC}/addons/env.sh"\n'
        f'hyperframes render . --fps {fps_text} --quality high -o "${{1:-renders/rebuild.mp4}}"\n', encoding="utf-8")
    (out / "render.sh").chmod(0o755)
    write_json(out / "rebuild.json", {
        "source": src, "made": str(date.today()), "width": W, "height": H, "fps": fps_text, "frames": frames,
        "duration": r6(D), "plate": plate_note, "audio": audio_note, "captions": bool(a.captions),
        "words": str(Path(a.words).resolve()) if a.words else None, "cuts_params": cuts.get("params"), "shots": manifest_shots})
    print(f"project {out}\n  {W}x{H} at {info['video']['fps_name']}, {frames} frames, {float(D):.3f} s")
    print(f"  {len(shots)} shots: {sum(s['kind'] == 'footage' for s in manifest_shots)} footage, {len(graphic)} graphic")
    print(f"  plate: {plate_note}\n  sound: {audio_note}")
    print(f"next: rebuild the graphic scenes, then `hyperframes check` and ./render.sh, then diff.py {src} renders/rebuild.mp4")


if __name__ == "__main__":
    main()
