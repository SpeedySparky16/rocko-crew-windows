"""Short-form and finishing tools: flash-cut check, clean copy of a job, reel planning and reel rendering.

Reel look comes from the channel style file, key "reels" (all optional):
  {"logo": "", "logo_width": 210, "logo_seconds": 5, "font": "", "fonts_dir": "", "caption_size": 94,
   "caption_margin": 520, "words": 4}
House pattern: no title on screen, white captions with a soft drop shadow, logo slides in top left and out again.
"""
import json, os, shutil, subprocess, sys
from pathlib import Path

FPS = 30000 / 1001
FACE_SWIFT = r'''
import Vision
import AppKit
for p in CommandLine.arguments.dropFirst() {
    let img = NSImage(contentsOfFile: p)!.cgImage(forProposedRect: nil, context: nil, hints: nil)!
    let r = VNDetectFaceRectanglesRequest(); try! VNImageRequestHandler(cgImage: img).perform([r])
    print((r.results ?? []).map { String(format: "%.3f", $0.boundingBox.midX) }.joined(separator: ","))
}
'''


def flashes(ffmpeg, video, shortest=0.5):
    """Picture shots shorter than `shortest` seconds, measured from the frames: [(time, frames)]."""
    import numpy as np
    if not Path(video).is_file():
        sys.exit(f"ERROR: {video} not found")
    r = subprocess.run([ffmpeg, "-v", "error", "-i", str(video), "-vf", "scale=96:54,format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    if r.returncode:
        sys.exit(f"ERROR: could not read the picture of {video}: {r.stderr.decode(errors='replace')[-300:].strip()}")
    raw = r.stdout
    a = np.frombuffer(raw, np.uint8).reshape(-1, 54, 96).astype(float)
    d = np.abs(np.diff(a, axis=0)).mean((1, 2))
    cuts = [i + 1 for i in range(len(d)) if d[i] > 12 and d[i] > 2.5 * np.median(d[max(0, i - 8):i + 9]) + 4]
    edges = [0] + cuts + [len(a)]
    return [(x / FPS, y - x) for x, y in zip(edges, edges[1:]) if y - x < shortest * FPS]


def clean_job(job, new):
    """Copy a finished job's plan into a new job that renders in 4K with no on-screen graphics (source for reels)."""
    job, new = Path(job), Path(new)
    if new.exists():
        sys.exit(f"ERROR: {new} already exists: pick a new folder name")
    for need in ("project.json", "plan/aroll.json"):
        if not (job / need).is_file():
            sys.exit(f"ERROR: {job / need} not found: cleanjob copies a finished job")
    try:
        (new / "renders").mkdir(parents=True)
        for name in ("analysis", "plan", "music_suno", "project.json", "brief.md", "renders/stab", "renders/cards"):
            src = job / name
            if src.is_dir():
                shutil.copytree(src, new / name)
            elif src.is_file():
                shutil.copy(src, new / name)
        for f in (job / "renders").glob("*.json"):
            shutil.copy(f, new / "renders" / f.name)
        for sub in ("analysis", "plan", "renders", "qc", "work"):             # the same folders crew init makes
            (new / sub).mkdir(parents=True, exist_ok=True)
        p = json.loads((new / "project.json").read_text())
        p.update(width=3840, height=2160)
        (new / "project.json").write_text(json.dumps(p, indent=1))
        gfx = new / "plan" / "graphics.json"
        g = json.loads(gfx.read_text()) if gfx.exists() else {}            # a job without graphics is already clean
        g.update(cards=[], images=[], titles=[])
        g.setdefault("captions", {})["burn"] = False
        gfx.write_text(json.dumps(g, indent=1))
    except BaseException as e:
        shutil.rmtree(new, ignore_errors=True)                               # never leave a half-made copy behind
        sys.exit(f"ERROR: clean copy failed, nothing kept: {e}")


def plan_reels(ffmpeg, job, ranges, words=()):
    """ranges: [{"name":..,"ranges":[[start,end],..],"end":""}] on the clean render. Returns a spec with one part per shot,
    edges snapped to real cuts and a first-guess crop centre (faces on macOS, else middle). CHECK every part by eye.
    words: [(start, end, text)] spoken on the clean render. An edge never moves into or across speech; every move is printed."""
    job = Path(job)
    tl = json.loads((job / "plan" / "timeline.json").read_text())
    cuts = set()
    for layer in ("segments", "broll", "angles"):
        for s in tl[layer]:
            cuts.update([s["start_frame"] / FPS, (s["start_frame"] + s["frames"]) / FPS])

    def snap(name, edge, t, options):
        c = next(iter(options), t)
        if abs(c - t) > 1e-6:
            lo, hi = min(t, c), max(t, c)
            hit = [w for w in words if w[0] < hi - 0.02 and w[1] > lo + 0.02]
            if hit:
                print(f"  KEPT {edge} of {name} at {t:.2f}s: moving to the cut at {c:.2f}s would clip '{hit[0][2]}'")
            else:
                print(f"  MOVED {edge} of {name}: {t:.2f}s -> {c:.2f}s (onto a cut)")
                t = c
        inside = next((w for w in words if w[0] + 0.02 < t < w[1] - 0.02), None)
        if inside:
            print(f"  CHECK {edge} of {name} at {t:.2f}s is inside '{inside[2]}' ({inside[0]:.2f}-{inside[1]:.2f}s): move the range")
        return t

    shots = []
    for r in ranges:
        for a, z in r["ranges"]:
            a = snap(r["name"], "in-point", a, [c for c in sorted(cuts) if a <= c < a + 0.5])     # never open on a sliver
            z = snap(r["name"], "out-point", z, [c for c in sorted(cuts, reverse=True) if z - 0.5 < c <= z])
            pts = [a] + sorted(c for c in cuts if a + 0.1 < c < z - 0.1) + [z]
            shots += [(r["name"], p, q) for p, q in zip(pts, pts[1:])]
    work = job / "work" / "reel_frames"
    work.mkdir(parents=True, exist_ok=True)
    files = []
    for i, (_, a, z) in enumerate(shots):
        f = work / f"{i:03d}.jpg"
        files.append(str(f))
        subprocess.run([ffmpeg, "-v", "error", "-y", "-ss", f"{(a + z) / 2:.3f}", "-i", str(job / "renders" / "final.mp4"),
                        "-frames:v", "1", "-vf", "scale=1280:-2", str(f)], check=True)
    faces = [""] * len(shots)
    if sys.platform == "darwin" and shutil.which("swift"):
        swift = work / "faces.swift"
        swift.write_text(FACE_SWIFT)
        out = subprocess.run(["swift", str(swift), *files], capture_output=True, text=True)
        if out.returncode == 0:
            faces = (out.stdout.split("\n") + faces)[:len(shots)]
    w = (9 / 16) ** 2
    spec = []
    for r in ranges:
        parts = []
        for i, ((name, a, z), f) in enumerate(zip(shots, faces)):
            if name != r["name"]:
                continue
            xs = [float(v) for v in f.split(",") if v]
            centre = sum(xs) / len(xs) if xs else 0.5
            parts.append([round(a, 3), round(z, 3), round(min(1, max(0, (centre - w / 2) / (1 - w))), 3)])
            if z - a < 0.8:
                print(f"  SHORT shot in {name}: {a:.2f}-{z:.2f}  cover it (add picture-from, picture-to) or move the range")
        spec.append({"name": r["name"], "end": r.get("end"), "parts": parts})
    print(f"  frames to check: {work}")
    return spec


def render_reels(ffmpeg, clean, srt, spec, out, style):
    """spec parts: [start, end, crop_x 0..1, (picture_from, picture_to)] on the clean 16:9 render."""
    look = style.get("reels", {})
    logo = look.get("logo") or style.get("logos", {}).get("white", "")
    font = look.get("font") or style.get("font") or ("Helvetica Neue" if sys.platform == "darwin" else "Arial")
    fonts = look.get("fonts_dir") or str(Path.home() / "Library/Fonts")
    size, margin, words = look.get("caption_size", 94), look.get("caption_margin", 520), look.get("words", 4)
    seconds, width = look.get("logo_seconds", 5), look.get("logo_width", 210)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)

    def sec(t):
        h, m, s = t.split(":")
        return int(h) * 3600 + int(m) * 60 + float(s.replace(",", "."))

    def stamp(t):
        return f"{int(t // 3600)}:{int(t % 3600 // 60):02d}:{t % 60:05.2f}"

    def esc(p):
        return "'" + str(p).replace("\\", "/").replace(":", r"\:") + "'"

    cues = []
    for block in Path(srt).read_text(encoding="utf-8").strip().split("\n\n"):
        lines = block.split("\n")
        a, z = map(sec, lines[1].split(" --> "))
        cues.append((a, z, " ".join(lines[2:])))
    row = "Style: {},{},{},&H00FFFFFF,&H90000000,&H70000000,1,1.5,4,2,90,90,{}"
    head = "\n".join(["[Script Info]", "ScriptType: v4.00+", "YCbCr Matrix: TV.709", "PlayResX: 1080", "PlayResY: 1920", "[V4+ Styles]",
                      "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV",
                      row.format("Cap", font, size, margin), row.format("End", font, size - 10, margin + 280),
                      "[Events]", "Format: Layer,Start,End,Style,Text"]) + "\n"

    for reel in spec:
        events, graph, inputs, runs, pics, t = [], [], [], [], [], 0.0
        for part in reel["parts"]:
            a, z, x = part[:3]
            if runs and abs(runs[-1][1] - a) < 0.05:
                runs[-1][1] = z
            else:
                runs.append([a, z, t])
            va, vz = part[3:5] if len(part) > 3 else (a, z)
            frames = round((t + z - a) * FPS) - round(t * FPS)
            if frames > 0:
                pics.append((va, vz, x, frames))
            t += z - a
        for i, (va, vz, x, frames) in enumerate(pics):
            inputs += ["-ss", f"{max(0, va - 0.005):.3f}", "-t", f"{vz - va + 0.2:.3f}", "-i", str(clean)]
            speed = max((frames / FPS) / (vz - va), 1.0)
            graph.append(f"[{i}:v]setpts=(PTS-STARTPTS)*{speed:.5f},fps=30000/1001,trim=end_frame={frames},setpts=PTS-STARTPTS,"
                         f"crop=w=ih*9/16:h=ih:x=(iw-ih*9/16)*{x}:y=0,scale=1080:1920:flags=lanczos,setsar=1[v{i}]")
        for k, (a, z, offset) in enumerate(runs):
            i, d = len(pics) + k, z - a
            inputs += ["-ss", f"{a:.3f}", "-t", f"{d:.3f}", "-i", str(clean)]
            graph.append(f"[{i}:a]afade=t=in:d=0.04,afade=t=out:st={d - 0.08:.3f}:d=0.08[a{k}]")
            for ca, cz, text in cues:
                if cz <= a + 0.15 or ca >= z - 0.15:
                    continue
                w = text.split()
                groups = [" ".join(w[n:n + words]) for n in range(0, len(w), words)]
                total, at = sum(map(len, groups)), ca
                for g in groups:
                    dur = (cz - ca) * len(g) / total
                    s, e = max(at, a), min(at + dur, z)
                    at += dur
                    if e - s > 0.1:
                        events.append(f"Dialogue: 0,{stamp(offset + s - a)},{stamp(offset + e - a)},Cap,{{\\blur3}}{g}")
        if reel.get("end"):
            events.append(f"Dialogue: 1,{stamp(t - 2.6)},{stamp(t)},End,{{\\blur3}}{reel['end']}")
        ass = out / f"{reel['name']}.ass"
        ass.write_text(head + "\n".join(events) + "\n", encoding="utf-8")
        graph.append("".join(f"[v{i}]" for i in range(len(pics))) + f"concat=n={len(pics)}:v=1:a=0[vc]")
        graph.append("".join(f"[a{k}]" for k in range(len(runs))) + f"concat=n={len(runs)}:v=0:a=1[ac]")
        subs = f"[vc]subtitles={esc(ass)}" + (f":fontsdir={esc(fonts)}" if Path(fonts).is_dir() else "")
        extra = []
        if logo and Path(logo).is_file():
            extra = ["-loop", "1", "-framerate", "30000/1001", "-t", f"{t:.3f}", "-i", str(logo)]
            out_at = seconds - 0.5
            graph.append(f"[{len(pics) + len(runs)}:v]scale={width}:-1,format=rgba,split[l1][l2];"
                         "[l2]colorchannelmixer=rr=0:gg=0:bb=0:aa=0.45,pad=iw+24:ih+24:12:12:color=black@0,gblur=sigma=5[sh];"
                         "[l1]pad=iw+24:ih+24:8:8:color=black@0[fg];[sh][fg]overlay=format=auto,"
                         f"fade=t=in:st=0:d=0.4:alpha=1,fade=t=out:st={out_at}:d=0.5:alpha=1[lg]")
            slide = f"if(lt(t,0.5),-w+(w+48)*(1-pow(1-t/0.5,3)),if(lt(t,{out_at}),48,48-(w+48)*pow((t-{out_at})/0.5,3)))"
            graph.append(f"{subs}[vs];[vs][lg]overlay=x='{slide}':y=150:enable='lt(t,{seconds})':shortest=1[v]")
        else:
            print("  no logo in the style file: reel rendered without one")
            graph.append(f"{subs}[v]")
        # house rule: delivered in mono (left = right), like the long form; AAC intensity stereo off keeps L and R equal
        graph.append("[ac]aformat=channel_layouts=stereo,pan=stereo|c0=0.5*c0+0.5*c1|c1=0.5*c0+0.5*c1,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000[a]")
        dest = out / f"{reel['name']}.mp4"
        subprocess.run([ffmpeg, "-v", "error", "-y", *inputs, *extra, "-filter_complex", ";".join(graph),
                        "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-aac_pns", "0", "-aac_is", "0", "-b:a", "192k", "-movflags", "+faststart", str(dest)], check=True)
        short = flashes(ffmpeg, dest)
        print(f"{dest}  {t:.1f}s  " + ("flash check clean" if not short else
              "FLASH? " + ", ".join(f"{s:.2f}s ({n}f)" for s, n in short)))
