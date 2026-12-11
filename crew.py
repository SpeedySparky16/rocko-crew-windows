#!/usr/bin/env python3
"""EditCrew toolbox: the deterministic half of the crew. Agents decide, this measures and renders.

Originals are only ever read. Everything is written inside the job folder.
Run through ./crew so the right Python is used.
"""
import argparse, fnmatch, json, math, os, re, shutil, subprocess, sys, urllib.parse
if __name__ == "__main__":
    sys.modules["crew"] = sys.modules[__name__]
import polish
import stabilize
from fractions import Fraction
from pathlib import Path
from xml.sax.saxutils import quoteattr

import social
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.dont_write_bytecode = True
VIDEO = {".mp4", ".mov", ".mxf", ".m4v", ".mkv", ".avi"}
AUDIO = {".wav", ".mp3", ".m4a", ".aif", ".aiff", ".flac"}
STILL = {".jpg", ".jpeg", ".png"}
FILLERS = {"um", "uh", "umm", "uhh", "erm", "hmm", "mm", "ah"}
TARGETS = {"youtube": (-14.0, -1.0), "social": (-14.0, -1.0), "broadcast": (-24.0, -2.0)}


def die(msg):
    sys.exit("ERROR: " + msg)


def load(p, default=None):
    p = Path(p)
    if not p.exists():
        if default is not None:
            return default
        die(f"missing {p}")
    try:
        return json.loads(p.read_text())
    except json.JSONDecodeError as e:
        die(f"{p} is not valid JSON: {e}")


def save(p, obj):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, indent=1))


# ---------- tools ----------
def ffmpeg_bin():
    cfg = load(ROOT / "config.json", {})
    for c in (os.environ.get("EDITCREW_FFMPEG"), cfg.get("ffmpeg"), shutil.which("ffmpeg")):
        if c and Path(c).exists() and subprocess.run([c, "-version"], capture_output=True).returncode == 0:
            return c
    die("no working ffmpeg. Set \"ffmpeg\" in config.json, then run ./crew doctor")


def ff(args, cwd=None, check=True):
    r = subprocess.run([ffmpeg_bin(), "-hide_banner", "-nostdin", "-y", *map(str, args)],
                       capture_output=True, text=True, errors="replace", cwd=cwd)
    if check and r.returncode:
        die("ffmpeg failed:\n" + r.stderr[-2500:])
    return r.stderr


def probe(path):
    """Parse `ffmpeg -i` so that no ffprobe is needed."""
    txt = ff(["-i", path], check=False)
    m = re.search(r"Duration: (\d+):(\d+):([\d.]+)", txt)
    dur = int(m[1]) * 3600 + int(m[2]) * 60 + float(m[3]) if m else 0.0
    info = {"duration": round(dur, 3), "width": 0, "height": 0, "fps": 0, "vcodec": None, "audio": [], "color": ""}
    for line in txt.splitlines():
        if "Stream #" in line and "Video:" in line and "attached pic" not in line and not info["vcodec"]:
            info["vcodec"] = line.split("Video:")[1].split()[0].strip(",")
            s = re.search(r", (\d{2,5})x(\d{2,5})", line)
            if s:
                info["width"], info["height"] = int(s[1]), int(s[2])
            f = re.search(r"([\d.]+) (?:fps|tbr)", line)
            if f:
                info["fps"] = float(f[1])
            c = re.search(r"yuv\w+\(([^)]*)\)", line)
            info["color"] = c[1] if c else ""
        elif "Stream #" in line and "Audio:" in line:
            info["audio"].append(line.split("Audio:")[1].strip())
    rot = re.search(r"rotation of (-?[\d.]+)", txt)
    if rot and abs(float(rot[1])) % 180 == 90:
        info["width"], info["height"] = info["height"], info["width"]
    tc = re.search(r"timecode\s*:\s*([\d:;]+)", txt)
    info["timecode"] = tc[1] if tc else None
    ct = re.search(r"creation_time\s*:\s*(\S+)", txt)
    info["created"] = ct[1] if ct else None
    return info


# ---------- job ----------
class Job:
    def __init__(self, path):
        self.dir = Path(path).expanduser().resolve()
        if not (self.dir / "project.json").exists():
            die(f"{self.dir} is not a job folder (run ./crew init)")
        self.cfg = load(self.dir / "project.json")

    def p(self, *a):
        return self.dir.joinpath(*a)

    def media(self):
        return load(self.p("analysis", "media.json"))

    def clip(self, cid):
        m = self.media()
        if cid not in m:
            die(f"unknown clip id '{cid}'. See analysis/media.json")
        return m[cid]


def brand_notes(style_name, series):
    """The brand's note and the series note, to be copied into the job brief."""
    folder = ROOT / "brands" / (style_name or "")
    if not style_name or not (folder / "BRAND.md").exists():
        return ""
    text = "\n" + (folder / "BRAND.md").read_text(encoding="utf-8")
    if series:
        f = folder / "series" / (series + ".md")
        if not f.exists():
            have = ", ".join(p.stem for p in sorted((folder / "series").glob("*.md"))) or "none"
            die(f"no series note '{series}' for {style_name} (have: {have}). Create {f} first.")
        text += "\n" + f.read_text(encoding="utf-8")
    return text


def cmd_brands(a):
    for d in sorted((ROOT / "brands").glob("*/BRAND.md")):
        if d.parent.name.startswith("_"):
            continue
        series = ", ".join(p.stem for p in sorted((d.parent / "series").glob("*.md")))
        style = "style file ok" if (ROOT / "styles" / (d.parent.name + ".json")).exists() else "NO style file"
        print(f"{d.parent.name}: series [{series or 'none yet'}], {style}")


def cmd_flashes(a):
    short = social.flashes(ffmpeg_bin(), a.video, a.shortest)
    for t, n in short:
        print(f"  FLASH {t:8.2f}s  {n} frame(s)")
    print("flash check clean" if not short else f"{len(short)} short shot(s): look at each and fix")


def cmd_cleanjob(a):
    src = Job(a.job)
    new = Path(a.new).expanduser().resolve()
    if new.exists():
        die(f"{new} already exists: pick a new folder name")
    social.clean_job(src.dir, new)
    print(f"Clean 4K job: {new}\nNext: crew build, then crew render --final on it")


def cmd_reelplan(a):
    j = Job(a.job)
    for need, how in ((j.p("plan", "timeline.json"), "crew build"), (j.p("renders", "final.mp4"), "crew render --final")):
        if not need.exists():
            die(f"{need} not found: run {how} on this job first")
    ranges = load(Path(a.ranges))
    if not isinstance(ranges, list) or not all(isinstance(r, dict) and r.get("name") and r.get("ranges") for r in ranges):
        die('ranges file must look like [{"name":"1_promo","ranges":[[0,13.7]],"end":"Full video on YouTube"}]')
    tl = load(j.p("plan", "timeline.json"))
    words = [(w["s"], w["e"], w["w"]) for w in timeline_words(j, tl)]
    spec = social.plan_reels(ffmpeg_bin(), j.dir, ranges, words)
    save(j.p("plan", "reels.json"), spec)
    print("-> plan/reels.json")


def cmd_reels(a):
    j = Job(a.job)
    for need, how in ((j.p("renders", "final.mp4"), "crew render --final"), (j.p("renders", "captions.srt"), "crew render --final"),
                      (j.p("plan", "reels.json"), "crew reelplan")):
        if not need.exists():
            die(f"{need} not found: run {how} on this job first")
    social.render_reels(ffmpeg_bin(), j.p("renders", "final.mp4"), j.p("renders", "captions.srt"),
                        load(j.p("plan", "reels.json")), j.p("reels"), style_of(j))


def cmd_init(a):
    d = Path(a.job).expanduser().resolve()
    if (d / "project.json").exists():
        die("job already exists")
    foot = [str(Path(f).expanduser().resolve()) for f in a.footage]
    for f in foot:
        if not Path(f).exists():
            die(f"footage not found: {f}")
        if d == Path(f) or Path(f) in d.parents:
            die("put the job folder outside the footage folder")
    if a.series and not a.style:
        die("--series needs --style")
    style_file = ROOT / "styles" / f"{a.style}.json"
    if a.style and not style_file.exists() and not (ROOT / "brands" / a.style / "BRAND.md").exists():
        die(f"unknown brand '{a.style}': no brands/{a.style}/BRAND.md or styles/{a.style}.json (see crew brands)")
    style = load(style_file) if a.style and style_file.exists() else {}     # a brand may have notes but no style file yet
    notes = brand_notes(a.style, a.series)
    for sub in ("analysis", "plan", "renders", "qc", "work"):
        (d / sub).mkdir(parents=True, exist_ok=True)
    save(d / "project.json", {"footage": foot, "delivery": a.delivery, "brand": a.style, "style": a.style if style else None,
                              "series": a.series, "width": 1920, "height": 1080,
                              "fps": "30000/1001", "mics": {}, "synced": {},
                              "luts": style.get("luts", {}), "grade": {}})
    shutil.copy(ROOT / "templates" / "brief.md", d / "brief.md")
    if style:
        with open(d / "brief.md", "a") as f:
            f.write(f"\n## House style: {style['name']}\n" + "".join(f"- {r}\n" for r in style.get("rules", [])))
    with open(d / "brief.md", "a", encoding="utf-8") as f:
        if a.style and not style:
            f.write(f"\n## No style file for {a.style} yet\n- No house cards, logo, LUT or music paths: use plain titles and only "
                    "assets the user names. Follow the brand notes below.\n")
        f.write(notes)
    print(f"Job created: {d}\nNext: fill in brief.md, then ./crew ingest \"{d}\"")


def style_of(j):
    if not j.cfg.get("style"):
        return {}
    text = (ROOT / "styles" / (j.cfg["style"] + ".json")).read_text(encoding="utf-8")
    return json.loads(text.replace("{" "{ROCKO}" "}", ROOT.as_posix()))


def mic_set(j):
    from audiosync import Mics
    return Mics(ffmpeg_bin(), j.media(), j.cfg, load(j.p("analysis", "mic_levels.json"), {}))


def keyed(table, cid):
    """project.json luts/grade: clip id or wildcard -> value"""
    return table.get(cid) or next((v for k, v in table.items() if fnmatch.fnmatch(cid, k)), None)


def cmd_ingest(a):
    j = Job(a.job)
    media, used = {}, set()
    for src in j.cfg["footage"]:
        s = Path(src)
        files = [s] if s.is_file() else sorted(s.rglob("*"))
        for f in files:
            ext = f.suffix.lower()
            if f.name.startswith(".") or ext not in VIDEO | AUDIO | STILL or j.dir in f.parents:
                continue
            cid = re.sub(r"[^A-Za-z0-9_-]+", "_", f.stem)
            n, base = 2, cid
            while cid in used:
                cid, n = f"{base}_{n}", n + 1
            used.add(cid)
            kind = "video" if ext in VIDEO else "audio" if ext in AUDIO else "still"
            info = probe(f)
            media[cid] = {"path": str(f), "kind": kind, **info}
    for name, path in style_of(j).get("assets", {}).items():
        if Path(path).is_file():
            media["asset_" + name] = {"path": path, "kind": "video", "asset": True, **probe(path)}
        else:
            print(f"  style asset missing: {path}")
    save(j.p("analysis", "media.json"), media)
    tot = sum(m["duration"] for m in media.values() if m["kind"] == "video" and not m.get("asset"))
    print(f"{len(media)} files, {tot/60:.1f} min of video -> analysis/media.json")
    for cid, m in media.items():
        print(f"  {cid:36} {m['kind']:5} {m['duration']:8.1f}s {m['width']}x{m['height']} {m['fps']:g}fps "
              f"{m['vcodec'] or ''} audio_tracks={len(m['audio'])}")


def select(media, clips, kinds=("video", "audio")):
    ids = clips or [c for c, m in media.items() if m["kind"] in kinds and not m.get("asset")]
    for c in ids:
        if c not in media:
            die(f"unknown clip id '{c}'")
    return ids


def cmd_transcribe(a):
    """Words are stored per clip in that clip's own time. With mics configured, a video clip is heard through
    its synced mics (automixed) and each word is labelled with the mic that heard it loudest."""
    import numpy as np, wave
    j = Job(a.job)
    media = j.media()
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        die("faster-whisper is not available in this Python. See config.json / README")
    cfg = load(ROOT / "config.json", {})
    mics = mic_set(j)
    model = None
    ids = select(media, a.clips, kinds=("video",) if mics.mics else ("video", "audio"))
    for cid in ids:
        m = media[cid]
        out = j.p("analysis", "transcripts", cid + ".json")
        use_mics = bool(m["kind"] == "video" and mics.names_for(cid))
        if (not m["audio"] and not use_mics) or (out.exists() and not a.force):
            continue
        if model is None:
            name = a.model or cfg.get("whisper_model", "base.en")
            try:
                model = WhisperModel(name, device="cpu", compute_type="int8", download_root=cfg.get("whisper_cache") or None,
                                     local_files_only=not a.allow_download)
            except Exception as e:
                cache = Path(cfg.get("whisper_cache") or "~/.cache/huggingface/hub").expanduser()
                have = sorted(d.name.split("faster-whisper-")[-1] for d in cache.glob("models--*faster-whisper-*"))
                die(f"whisper model '{name}' could not be loaded ({type(e).__name__}). Cached in {cache}: "
                    f"{', '.join(have) or 'none'}. Use --model with one of those; --allow-download fetches it (ask the owner first)")
        parts, active, names = [], [], []
        if use_mics:
            step = 300.0
            for start in np.arange(0, m["duration"], step):
                x, info = mics.mix(cid, float(start), min(step, m["duration"] - float(start)), 16000)
                parts.append(x)
                active.append(info["active"])
                names = info["mics"]
            samples, active = np.concatenate(parts), np.concatenate(active)
        else:
            if a.track >= len(m["audio"]):
                die(f"{cid} has only {len(m['audio'])} audio track(s)")
            from audiosync import pcm
            samples = pcm(ffmpeg_bin(), m["path"], a.track, 16000)
        segs, _ = model.transcribe(samples, language=a.language, word_timestamps=True, vad_filter=True,
                                   initial_prompt="Um, uh, so, like, I mean, you know.",
                                   condition_on_previous_text=False)
        words = []
        for sg in segs:
            for w in (sg.words or []):
                d = {"w": w.word.strip(), "s": round(w.start, 2), "e": round(w.end, 2), "p": round(w.probability, 2)}
                if use_mics and len(names) > 1:
                    near = active[int(w.start * 20): int(w.end * 20) + 1]
                    near = near[near >= 0]
                    if len(near):
                        mic = names[int(np.bincount(near).argmax())]
                        d["who"] = mics.mics[mic].get("who") or mic
                words.append(d)
        save(out, {"clip": cid, "mics": names, "words": words})
        save(j.p("analysis", "mic_levels.json"), mics.levels)
        print(f"  {cid}: {len(words)} words" + (f" via {', '.join(names)}" if names else ""), flush=True)
    cmd_pack(a)


def words_of(j, cid):
    return load(j.p("analysis", "transcripts", cid + ".json"), {"words": []})["words"]


def phrases(words, gap=0.5, maxlen=14.0):
    cur = []
    for w in words:
        if cur and (w.get("who") != cur[-1].get("who") or w["s"] - cur[-1]["e"] >= gap or w["e"] - cur[0]["s"] > maxlen
                    or (cur[-1]["w"][-1:] in ".?!" and w["e"] - cur[0]["s"] > 5)):
            yield cur
            cur = []
        cur.append(w)
    if cur:
        yield cur


def cmd_pack(a):
    j = Job(a.job)
    lines = ["# Transcript (clip_id, start-end in SOURCE seconds)",
             "Flags: [F]=has filler word  [R]=possible retake of the previous line  [?]=low confidence, verify", ""]
    media = j.media()
    for cid in sorted(media, key=lambda c: media[c].get("created") or c):
        words = words_of(j, cid)
        if not words:
            continue
        lines.append(f"## {cid}")
        prev = ""
        for ph in phrases(words):
            text = (ph[0]["who"] + ": " if ph[0].get("who") else "") + " ".join(w["w"] for w in ph)
            norm = re.sub(r"[^a-z ]", "", " ".join(w["w"] for w in ph).lower())
            flags = ""
            if any(re.sub(r"[^a-z]", "", w["w"].lower()) in FILLERS for w in ph):
                flags += "[F]"
            if len(norm.split()) >= 3 and norm.split()[:3] == prev.split()[:3]:
                flags += "[R]"
            if sum(w["p"] for w in ph) / len(ph) < 0.55:
                flags += "[?]"
            lines.append(f"{ph[0]['s']:8.2f}-{ph[-1]['e']:8.2f} {flags + ' ' if flags else ''}{text}")
            prev = norm
        lines.append("")
    j.p("analysis", "transcript.md").write_text("\n".join(lines))
    print("-> analysis/transcript.md")


def sheet(path, out, start, dur, count, cols=5):
    """Contact sheet of `count` frames, each stamped with its source time."""
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.parent / (out.stem + "_tiles")
    tmp.mkdir(exist_ok=True)
    for i in range(count):
        t = start + dur * (i + 0.5) / count
        label = f"{t:.1f}s".replace(":", r"\:")
        ff(["-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf",
            "scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2,"
            f"drawtext=fontfile=/System/Library/Fonts/Helvetica.ttc:text='{label}':x=6:y=6:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.7",
            "-q:v", "4", tmp / f"{i:03d}.jpg"], check=False)
    got = sorted(g for g in tmp.glob("*.jpg") if not g.name.startswith("."))   # skip macOS ._ files on exFAT drives
    if got:
        for i, g in enumerate(got):
            g.rename(tmp / f"s{i:03d}.jpg")
        ff(["-framerate", "1", "-i", tmp / "s%03d.jpg", "-vf", f"tile={cols}x{math.ceil(len(got)/cols)}",
            "-frames:v", "1", "-q:v", "3", out])
    shutil.rmtree(tmp)
    return len(got)


def loudness(path, stream="0:a:0", extra=()):
    txt = ff([*extra, "-i", path, "-map", stream, "-af", "ebur128=peak=true", "-f", "null", "-"], check=False)
    tail = txt[txt.rfind("Summary:"):]
    i = re.search(r"I:\s+(-?[\d.]+) LUFS", tail)
    pk = re.search(r"Peak:\s+(-?[\d.]+|-inf) dBFS", tail)
    return (float(i[1]) if i else None), (float(pk[1]) if pk and pk[1] != "-inf" else None)


def spans(txt, key):
    starts = [float(x) for x in re.findall(key + r"_start:\s*(-?[\d.]+)", txt)]
    ends = [float(x) for x in re.findall(key + r"_end:\s*(-?[\d.]+)", txt)]
    return [[round(s, 2), round(e, 2) if e is not None else None]
            for s, e in zip(starts, ends + [None] * (len(starts) - len(ends)))]


def cmd_analyze(a):
    j = Job(a.job)
    media = j.media()
    rep = load(j.p("analysis", "footage.json"), {})
    for cid in select(media, a.clips):
        m = media[cid]
        r = {}
        if m["audio"]:
            r["tracks"] = []
            for t in range(len(m["audio"])):
                i, pk = loudness(m["path"], f"0:a:{t}")
                r["tracks"].append({"track": t, "lufs": i, "peak_dbfs": pk, "clipping": pk is not None and pk > -0.1})
            txt = ff(["-i", m["path"], "-map", "0:a:0", "-af", "silencedetect=noise=-35dB:d=0.6", "-f", "null", "-"], check=False)
            r["silences"] = spans(txt, "silence")
        if m["kind"] == "video":
            txt = ff(["-i", m["path"], "-an", "-vf",
                      "fps=5,scale=320:-2,scdet=threshold=12,blackdetect=d=0.5,freezedetect=n=-55dB:d=3,metadata=print",
                      "-f", "null", "-"], check=False)
            r["scene_changes"] = sorted({round(float(x), 2) for x in re.findall(r"scd\.time[:=]\s*([\d.]+)", txt)})
            r["black"] = spans(txt, "black")
            r["frozen"] = spans(txt, "freeze")
            count = max(5, min(40, int(m["duration"] / a.every) + 1))
            sheet(m["path"], j.p("analysis", "sheets", cid + ".jpg"), 0, m["duration"], count)
            r["sheet"] = f"analysis/sheets/{cid}.jpg"
        rep[cid] = r
        save(j.p("analysis", "footage.json"), rep)
        print(f"  analyzed {cid}", flush=True)
    print("-> analysis/footage.json, analysis/sheets/")


def cmd_frames(a):
    j = Job(a.job)
    m = j.clip(a.clip)
    length = m.get("duration") or 0
    if a.start < 0 or a.end <= a.start or (length and a.start >= length):
        die(f"{a.clip} is {length:.1f}s long: give start and end inside it, end after start")
    end = min(a.end, length) if length else a.end
    if end < a.end:
        print(f"  {a.clip} ends at {length:.1f}s: sheet stops there")
    out = j.p("analysis", "frames", f"{a.clip}_{a.start:.1f}-{end:.1f}.jpg")
    if not sheet(m["path"], out, a.start, end - a.start, a.count):
        die(f"no frames could be read from {a.clip} between {a.start:.1f}s and {end:.1f}s; nothing written")
    print(out)


def cmd_channels(a):
    """Show whether the two sides of a stereo track carry different microphones."""
    import numpy as np
    from audiosync import pcm
    j = Job(a.job)
    media = j.media()
    for cid in select(media, a.clips):
        m = media[cid]
        for t, desc in enumerate(m["audio"]):
            mid = max(0.0, m["duration"] / 2 - 60)
            l = pcm(ffmpeg_bin(), m["path"], t, 8000, mid, 120, "left")
            if "mono" in desc or " 1 channels" in desc:
                print(f"{cid} track {t}: mono, level {20*np.log10(np.sqrt((l**2).mean())+1e-9):.0f} dB")
                continue
            r = pcm(ffmpeg_bin(), m["path"], t, 8000, mid, 120, "right")
            n = min(len(l), len(r))
            c = float(np.corrcoef(l[:n], r[:n])[0, 1]) if l.std() > 0 and r.std() > 0 else 0.0
            db = lambda x: 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-9)
            kind = "same signal on both sides" if c > 0.98 else "DIFFERENT mics per side, or true stereo" if c < 0.6 else "similar (likely stereo mic)"
            print(f"{cid} track {t} [{desc.split(',')[2].strip() if desc.count(',') > 1 else ''}]: L {db(l):.0f} dB, R {db(r):.0f} dB, correlation {c:.2f} -> {kind}")


def clock_check(media, synced):
    """Two devices keep a steady clock difference. Confident matches reveal it; a match that disagrees is a coincidence."""
    from datetime import datetime
    when = lambda c: datetime.fromisoformat(media[c]["created"].replace("Z", "+00:00")).timestamp() if media[c].get("created") else None
    pairs = {}
    for v, table in synced.items():
        for o, r in table.items():
            if when(v) is not None and when(o) is not None:
                key = (str(Path(media[v]["path"]).parent), str(Path(media[o]["path"]).parent))
                pairs.setdefault(key, []).append((v, o, r, when(o) - when(v) + r["offset"]))
    dropped = []
    for group in pairs.values():
        sure = sorted(d for _, _, r, d in group if r["score"] >= 0.6 and r["margin"] >= 3)
        if not sure:
            continue
        for v, o, r, d in group:
            if min(abs(d - x) for x in sure) > 20:
                del synced[v][o]
                dropped.append(f"{v} <-> {o} (clocks disagree by {min(abs(d-x) for x in sure):.0f}s, score {r['score']})")
    return dropped


def cmd_sync(a):
    """Line every other recording up with every video clip, by sound."""
    from audiosync import envelope, match
    j = Job(a.job)
    media = j.media()
    has = {c: m for c, m in media.items() if m["audio"] and not m.get("asset")}
    videos = [c for c in (a.videos or has) if c in has and has[c]["kind"] == "video"]
    others = [c for c in (a.others or has) if c in has]
    if not videos:
        die("no video clips with audio to sync against (every camera needs at least scratch audio)")
    envs = {}
    def env(cid, t):
        if (cid, t) not in envs:
            envs[cid, t] = envelope(ffmpeg_bin(), has[cid]["path"], t, j.p("work", "env", f"{cid}.{t}.npy"))
        return envs[cid, t]
    done = {}
    for v in videos:
        table = j.cfg["synced"].setdefault(v, {})
        for o in others:
            if o == v:
                continue
            if (o, v) in done:                      # the reverse of a pair already solved
                r = done[o, v]
                if r["good"]:
                    table[o] = {**r, "offset": round(-r["offset"] / (1 + r["drift"]), 3), "drift": round(-r["drift"], 8)}
                continue
            tries = [match(env(v, tv), env(o, to)) for tv in range(len(has[v]["audio"])) for to in range(len(has[o]["audio"]))]
            tries = [t for t in tries if t]
            if not tries:
                continue
            r = max(tries, key=lambda t: (t["good"], t["score"] * min(t["margin"], 4)))
            done[v, o] = r
            table.pop(o, None)
            if r["good"]:
                table[o] = r
                print(f"  {v} <-> {o}: offset {r['offset']:+.2f}s drift {r['drift']*1e6:+.0f}ppm score {r['score']} margin {r['margin']} overlap {r['overlap_s']:.0f}s", flush=True)
            elif a.verbose:
                print(f"  {v} x  {o}: no trustworthy match (score {r['score']}, margin {r['margin']}, agree {r['agree']})")
        save(j.p("project.json"), j.cfg)
    for line in clock_check(media, j.cfg["synced"]):
        print("  rejected by clock check:", line)
    save(j.p("project.json"), j.cfg)
    lone = [v for v in videos if not j.cfg["synced"].get(v)]
    print(f"synced {len(videos)-len(lone)}/{len(videos)} video clips -> project.json 'synced'")
    if lone:
        print("  no match for:", ", ".join(lone))


# ---------- timeline ----------
def snap_edges(words, s, e, pad_in, pad_out):
    """Never cut inside a word; then add a little air without reaching into the neighbour word."""
    for w in words:
        if w["s"] < s < w["e"]:
            s = w["s"]
        if w["s"] < e < w["e"]:
            e = w["e"]
    before = max([w["e"] for w in words if w["e"] <= s + 1e-3], default=0.0)
    after = min([w["s"] for w in words if w["s"] >= e - 1e-3], default=1e12)
    return max(s - pad_in, min(before, s), 0.0), min(e + pad_out, max(after, e))


def heard(w, a, b):
    """Is a word audible in [a, b]? Whisper often stretches a first word back into silence, so use overlap."""
    return min(w["e"], b) - max(w["s"], a) >= min(0.15, (w["e"] - w["s"]) / 2)


def covered(media, mics, video, name, t0, dur):
    spans_ = []
    for cid, off, drift in mics.sources(video, name):
        a = t0 * (1 + drift) + off
        lo, hi = max(a, 0), min(a + dur, media[cid]["duration"])
        if hi > lo:
            spans_.append((lo - a, hi - a))
    end = tot = 0.0
    for lo, hi in sorted(spans_):
        tot += max(0, hi - max(lo, end))
        end = max(end, hi)
    return tot / dur if dur else 0.0


def build(j):
    fps = Fraction(j.cfg["fps"])
    media = j.media()
    q = lambda t: round(t * fps)  # seconds -> frames
    aroll = load(j.p("plan", "aroll.json"))
    errors, warns, segs, cursor, ids = [], [], [], 0, set()
    mics = mic_set(j)
    for n, s in enumerate(aroll.get("segments", [])):
        sid = s.get("id") or f"a{n+1:03d}"
        if sid in ids:
            errors.append(f"duplicate segment id {sid}")
        ids.add(sid)
        m = media.get(s.get("clip"))
        if not m or m["kind"] != "video":
            errors.append(f"{sid}: clip '{s.get('clip')}' is not a known video")
            continue
        if not all(isinstance(s.get(k), (int, float)) for k in ("in", "out")):
            errors.append(f"{sid}: needs \"in\" and \"out\" in seconds of the clip")
            continue
        if not 0 <= s["in"] < s["out"] <= m["duration"] + 0.1:
            errors.append(f"{sid}: bad in/out {s['in']}-{s['out']} (clip is {m['duration']}s)")
            continue
        words = words_of(j, s["clip"])
        if s.get("exact"):          # measured by ear or meter where the transcript times are off: use as written
            a, b = max(s["in"] - s.get("pad_in", 0), 0.0), s["out"] + s.get("pad_out", 0)
        else:
            a, b = snap_edges(words, s["in"], s["out"], s.get("pad_in", 0.08), s.get("pad_out", 0.15))
        b = min(b, m["duration"])
        fa, frames = q(a), max(1, q(b) - q(a))
        t0, dur = float(fa / fps), float(frames / fps)
        if s.get("mics") and any(n not in mics.mics for n in s["mics"]):
            errors.append(f"{sid}: unknown mic in {s['mics']}")
            continue
        names = [] if m.get("asset") else mics.names_for(s["clip"], s.get("mics"))
        if mics.mics and not m.get("asset"):
            cover = max([covered(media, mics, s["clip"], n, t0, dur) for n in names] or [0])
            if cover < 0.98 and not s.get("mics"):      # preferred mics stop short here: fall to the next that covers
                for roles in (("shotgun", "boom", "recorder"), ("camera",)):
                    alt = [n for n in mics.mics if mics.mics[n].get("role") in roles and mics.sources(s["clip"], n)]
                    c = max([covered(media, mics, s["clip"], n, t0, dur) for n in alt] or [0])
                    if c >= 0.98:
                        names, cover = alt, c
                        warns.append(f"{sid}: main mics do not cover this range, using {', '.join(alt)}")
                        break
            if cover < 0.98:
                errors.append(f"{sid}: mics cover only {cover:.0%} of this range in {s['clip']} (run sync, or set \"mics\" on the segment)")
        elif not m["audio"]:
            warns.append(f"{sid}: no audio at all")
        keep = polish.keep_ranges(fa, fa + frames, s.get("remove", []), fps)
        for part, (ka, kb) in enumerate(keep):
            n_f = kb - ka
            k0, kd = float(ka / fps), float(n_f / fps)
            angles = {}
            for o, sy in j.cfg.get("synced", {}).get(s["clip"], {}).items():
                if media.get(o, {}).get("kind") == "video":
                    x = k0 * (1 + sy["drift"]) + sy["offset"]
                    if x >= 0 and x + kd <= media[o]["duration"]:
                        angles[o] = round(x, 3)
            said = "" if s.get("mute") else " ".join(w["w"] for w in words if heard(w, k0, k0 + kd))
            segs.append({"id": sid if not part else f"{sid}.{part+1}", "base": sid, "mute": bool(s.get("mute")),
                         "fade_out": float(s.get("fade_out", 0)) if part == len(keep) - 1 else 0.0, "gain_ranges": s.get("gain_ranges", []), "gain_db": float(s.get("gain_db", 0)) + float(s.get("part_gain", {}).get(str(part + 1), 0)), "beat": s.get("beat", ""), "clip": s["clip"],
                         "src_frame": ka, "frames": n_f, "orig_src": fa, "orig_frames": frames, "start_frame": cursor,
                         "mics": names, "only_mics": s.get("mics"), "zoom": s.get("zoom", 1.0), "x": s.get("x", 0.5),
                         "y": s.get("y", 0.5), "jump_zoom": s.get("jump_zoom"), "angles": angles,
                         "who": sorted({w["who"] for w in words if w.get("who") and heard(w, k0, k0 + kd)}), "text": said})
            cursor += n_f
    if not segs:
        errors.append("plan/aroll.json has no usable segments")
    total = float(cursor / fps)
    byid = {}
    for s in segs:
        byid.setdefault(s["base"], []).append(s)

    def anchor(item, label):
        """`over` (segment id) + `offset` survives re-ordering; `at` is absolute timeline seconds."""
        if "over" in item:
            if item["over"] not in byid:
                errors.append(f"{label}: unknown segment id {item['over']}")
                return None
            return polish.locate(byid[item["over"]], item.get("offset", 0), fps)
        if "at" in item:
            return item["at"]
        errors.append(f"{label}: needs 'over' or 'at'")
        return None

    broll = []
    for n, b in enumerate(load(j.p("plan", "broll.json"), {"items": []})["items"]):
        label = f"broll[{n}]"
        m = media.get(b.get("clip"))
        at = anchor(b, label)
        if not m or m["kind"] == "audio":
            errors.append(f"{label}: unknown picture clip '{b.get('clip')}'")
            continue
        if at is None:
            continue
        src, dur = b.get("in", 0.0), b.get("dur", 0)
        if dur <= 0:
            errors.append(f"{label}: dur must be > 0")
            continue
        if m["kind"] == "video" and src + dur > m["duration"] + 0.1:
            errors.append(f"{label}: runs past end of {b['clip']}")
            continue
        if at >= total:
            errors.append(f"{label}: starts after the end of the cut")
            continue
        if "over" in b and len(byid[b["over"]]) > 1:        # keep it ending on the same words after pauses went
            end = polish.locate(byid[b["over"]], b.get("offset", 0) + dur, fps)
            dur = max(end - at, min(dur, 1.2))
        sf = q(at)
        broll.append({"clip": b["clip"], "src_frame": q(src), "start_frame": sf,
                      "frames": min(q(dur), cursor - sf), "nat_db": b.get("nat_db"), "why": b.get("why", ""),
                      "zoom": b.get("zoom", 1.0), "x": b.get("x", 0.5), "y": b.get("y", 0.5)})
        if not 1.0 <= b.get("zoom", 1.0) <= 2.0:
            errors.append(f"{label}: zoom must be 1.0-2.0")
    broll.sort(key=lambda x: x["start_frame"])
    for x, y in zip(broll, broll[1:]):
        if x["start_frame"] + x["frames"] > y["start_frame"]:
            errors.append(f"b-roll overlap at {float(y['start_frame']/fps):.2f}s ({x['clip']} / {y['clip']})")
        if x["clip"] == y["clip"] and abs(x["src_frame"] - y["src_frame"]) < x["frames"]:
            warns.append(f"same b-roll moment used back to back: {x['clip']}")

    angles = []
    for n, g in enumerate(load(j.p("plan", "angles.json"), {"items": []})["items"]):
        label = f"angles[{n}]"
        parts = byid.get(g.get("over"))
        if not parts:
            errors.append(f"{label}: 'over' must name an a-roll segment id")
            continue
        first = parts[0]
        off = q(g.get("offset", 0))
        length = min(q(g.get("dur", 0)) or first["orig_frames"] - off, first["orig_frames"] - off)
        if off < 0 or length <= 0:
            errors.append(f"{label}: outside segment {first['base']}")
            continue
        zoom = g.get("zoom", 1.0)
        if not 1.0 <= zoom <= 2.0:
            errors.append(f"{label}: zoom must be 1.0-2.0")
        cam = g.get("clip", first["clip"])
        if cam == first["clip"] and zoom <= first["zoom"]:
            errors.append(f"{label}: same camera needs a zoom above {first['zoom']} to be a new shot")
            continue
        s0, s1 = first["orig_src"] + off, first["orig_src"] + off + length
        for seg in parts:
            lo, hi = max(s0, seg["src_frame"]), min(s1, seg["src_frame"] + seg["frames"])
            if hi - lo < 2:
                continue
            if cam == seg["clip"]:
                src = lo
            elif cam in seg["angles"]:
                src = q(seg["angles"][cam] + float((lo - seg["src_frame"]) / fps))
            else:
                errors.append(f"{label}: '{cam}' is not synced across segment {seg['id']} (available: {', '.join(seg['angles']) or 'none'})")
                continue
            angles.append({"clip": cam, "src_frame": src, "start_frame": seg["start_frame"] + lo - seg["src_frame"],
                           "frames": hi - lo, "zoom": zoom, "x": g.get("x", 0.5), "y": g.get("y", 0.5), "why": g.get("why", "")})
    angles.sort(key=lambda x: x["start_frame"])
    for x, y in zip(angles, angles[1:]):
        if x["start_frame"] + x["frames"] > y["start_frame"]:
            errors.append(f"angle items overlap at {float(y['start_frame']/fps):.2f}s")
    angles = polish.apply_zooms(load(j.p("plan", "zooms.json"), {"items": []})["items"], segs, byid, angles, broll,
                                fps, errors, warns)
    polish.jump_zooms(segs, byid, angles, broll)
    for g in angles:                      # a plain a-roll punch must not leave a same-camera angle looking identical
        under = next((x for x in segs if x["start_frame"] <= g["start_frame"] < x["start_frame"] + x["frames"]), None)
        if under and g["clip"] == under["clip"] and g["zoom"] <= under["zoom"]:
            g["zoom"] = min(2.0, under["zoom"] * 1.12)

    audio = load(j.p("plan", "audio.json"), {})
    for key in ("music", "sfx"):
        for n, it in enumerate(audio.get(key, [])):
            label = f"{key}[{n}]"
            f = Path(it.get("file", "")).expanduser()
            if not f.is_file():
                errors.append(f"{label}: file not found: {it.get('file')}")
                continue
            it["file"] = str(f.resolve())
            at = anchor(it, label)
            if at is None:
                continue
            it["at"] = at
            length = probe(f)["duration"]
            if it.get("until") in byid:
                it["dur"] = polish.locate(byid[it["until"]], 0, fps) + it.get("overlap", 1.0) - at
            it["dur"] = min(it.get("dur") or length, total - at, length - it.get("in", 0))
            if it["dur"] <= 0:
                errors.append(f"{label}: nothing to play")
            if not it.get("license"):
                warns.append(f"{label}: no 'license' note for {f.name}")

    gfx = load(j.p("plan", "graphics.json"), {})
    for key in ("titles", "images"):
        for n, it in enumerate(gfx.get(key, [])):
            at = anchor(it, f"{key}[{n}]")
            if at is None:
                continue
            it["at"] = at
            if at + it.get("dur", 3) > total + 0.05:
                warns.append(f"{key}[{n}] runs past the end")
            if key == "images":
                f = Path(it.get("file", "")).expanduser()
                if not f.is_file():
                    errors.append(f"images[{n}]: file not found: {it.get('file')}")
                it["file"] = str(f.resolve())
    style = style_of(j)
    cards = []
    for n, c in enumerate(gfx.get("cards", [])):
        label = f"cards[{n}]"
        person = style.get("people", {}).get(str(c.get("who", "")).lower(), {})
        if c.get("who") and not person:
            errors.append(f"{label}: '{c['who']}' is not in the style's people list")
        c = {**person, **c}
        c.setdefault("kind", "nametag")
        if c["kind"] not in ("nametag", "pill", "quote", "caption", "cta", "logo") or not c.get("title"):
            errors.append(f"{label}: needs kind nametag/pill/quote and a title (or who)")
            continue
        if c["kind"] == "logo":                                      # the animated logo over picture, with a tag under it
            f = Path(c.get("file") or style.get("logo_overlay", "")).expanduser()
            if not f.is_file():
                errors.append(f"{label}: logo animation with alpha not found: {f}")
                continue
            c["file"] = str(f.resolve())
            c.setdefault("dur", 4.5)
        at = anchor(c, label)
        if at is None:
            continue
        c["dur"] = polish.card_seconds(c)
        c["at"], c["dur"] = at, min(c["dur"], total - at)
        if c["dur"] < 1:
            errors.append(f"{label}: under 1s on screen")
        cards.append(c)
    gfx["cards"] = cards
    for cid, lut in j.cfg.get("luts", {}).items():
        if not Path(lut).expanduser().is_file():
            errors.append(f"LUT for {cid} not found: {lut}")
    tl = {"fps": j.cfg["fps"], "frames": cursor, "duration": round(total, 3), "segments": segs,
          "broll": broll, "angles": angles, "audio": audio, "graphics": gfx, "errors": errors, "warnings": warns}
    cap = gfx.get("captions") or {}
    words = timeline_words(j, tl)
    stored = load(j.p("plan", "captions.json")) if j.p("plan", "captions.json").exists() else None
    cues = stored["cues"] if stored else polish.draft_cues(j, tl, words, cap.get("fixes", {}))
    tl["cues"] = [list(c) for c in polish.place_cues(tl, cues, warns)]
    if cap.get("burn") == "hook":
        hooked = any(x["beat"] == "hook" for x in segs)          # the hook ends where the first other beat starts
        after = next((x for x in segs if x["beat"] != "hook"), None) if hooked else None
        end = float(after["start_frame"] / fps) if after else 12.0
        for a_, b_, text in tl["cues"]:
            if a_ < end - 0.2:
                host = next((x for x in segs if x["start_frame"] / fps - 0.02 <= a_ < (x["start_frame"] + x["frames"]) / fps), None)
                stop = min(end, max(float((x["start_frame"] + x["frames"]) / fps) for x in byid[host["base"]])) if host else end
                if stop - a_ < 1.0:                                  # a line that carries over the cut keeps its length
                    stop = end
                cards.append({"kind": "caption", "title": text, "at": a_, "dur": round(min(b_, stop) - a_, 3), "exact_dur": True})
    save(j.p("plan", "timeline.json"), tl)
    return tl


def cmd_build(a):
    tl = build(Job(a.job))
    print(f"cut length {tl['duration']:.1f}s, {len(tl['segments'])} a-roll, {len(tl['broll'])} b-roll")
    for w in tl["warnings"]:
        print("  warn:", w)
    for e in tl["errors"]:
        print("  ERROR:", e)
    if tl["errors"]:
        sys.exit(1)
    print("-> plan/timeline.json")


def timeline_words(j, tl):
    fps = Fraction(tl["fps"])
    out, said = [], set()
    for s in tl["segments"]:
        dur = float(s["frames"] / fps)
        src = float(s["src_frame"] / fps)
        at = float(s["start_frame"] / fps)
        if s.get("mute"):
            continue
        for w in words_of(j, s["clip"]):
            key = (s.get("base", s["id"]), w["s"])                # a word spanning a removed pause is said once
            if key not in said and heard(w, src, src + dur):
                said.add(key)
                out.append({"w": w["w"], "s": at + max(0, w["s"] - src), "e": at + min(dur, w["e"] - src), "seg": s["id"]})
    return out


def stamp(t, sep):
    t = max(0, t)
    ms = round(t * 1000)
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}" if sep == "," else f"{h}:{m:02d}:{s:02d}.{ms//10:02d}"


def caption_groups(words, n):
    cur = []
    for w in words:
        if cur and (len(cur) >= n or w["s"] - cur[-1]["e"] > 0.6 or w["seg"] != cur[-1]["seg"]
                    or cur[-1]["w"][-1:] in ".?!"):
            yield cur
            cur = []
        cur.append(w)
    if cur:
        yield cur


def merge_flashes(groups, shortest=0.5):
    """A cue too short to read (or of zero length) joins its neighbour."""
    out = []
    for g in groups:
        short = g[-1]["e"] - g[0]["s"] < shortest
        prev_short = out and out[-1][-1]["e"] - out[-1][0]["s"] < shortest
        if out and (short or prev_short) and g[0]["s"] - out[-1][-1]["e"] < 1.0:
            out[-1] = out[-1] + g
        else:
            out.append(g)
    return out


def write_text_files(j, tl, w, h):
    cap = tl["graphics"].get("captions") or {}
    srt = [f"{i}\n{stamp(a, ',')} --> {stamp(b, ',')}\n{t}\n" for i, (a, b, t) in enumerate(tl["cues"], 1)]
    j.p("renders", "captions.srt").write_text("\n".join(srt))
    font = tl["graphics"].get("font", "Helvetica Neue")
    k = h / 1080
    def style(name, size, align, ml, mv, bold=1):
        return (f"Style: {name},{font},{round(size*k)},&H00FFFFFF,&H00FFFFFF,&H00101010,&H80000000,{bold},0,0,0,"
                f"100,100,0,0,1,{max(1, round(3*k))},{max(1, round(1*k))},{align},{round(ml*k)},{round(ml*k)},{round(mv*k)},1")
    vertical = h > w
    has_tags = any(c["kind"] == "nametag" for c in tl["graphics"].get("cards", []))
    lines = ["[Script Info]", "ScriptType: v4.00+", "YCbCr Matrix: TV.709", f"PlayResX: {w}", f"PlayResY: {h}", "WrapStyle: 0", "",
             "[V4+ Styles]",
             "Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,"
             "ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding",
             style("caption", 34 if vertical else 52, 2, 80, 300 if vertical else 250 if has_tags else 70),
             style("title", 96, 5, 120, 0), style("lower_third", 52, 1, 110, 190), style("callout", 60, 8, 110, 110),
             "", "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text"]
    clean = lambda s: s.replace("{", "(").replace("}", ")").replace("\n", r"\N")
    if cap.get("burn") is True:
        for a_, b_, t_ in tl["cues"]:
            lines.append(f"Dialogue: 0,{stamp(a_, '.')},{stamp(b_, '.')},caption,,0,0,0,,{clean(t_)}")
    for t in tl["graphics"].get("titles", []):
        st = t.get("style", "lower_third")
        text = clean(t["text"])
        if t.get("sub"):
            text += r"\N{\fscx60\fscy60}" + clean(t["sub"])
        lines.append(f"Dialogue: 1,{stamp(t['at'], '.')},{stamp(t['at'] + t.get('dur', 3), '.')},{st},,0,0,0,,{{\\fad(200,200)}}{text}")
    j.p("work", "gfx.ass").write_text("\n".join(lines) + "\n")


# The plan files the render reads. Other files in plan/ (reels.json, notes, model picks) never make a render stale.
EDIT_PLANS = ("aroll", "broll", "angles", "zooms", "audio", "graphics", "captions", "color", "stabilize")


def plan_changed(j):
    """When the edit plan last changed (0 if there is none yet)."""
    times = [j.p("plan", f"{n}.json").stat().st_mtime for n in EDIT_PLANS if j.p("plan", f"{n}.json").exists()]
    return max(times, default=0.0)


def esc(p):
    return str(p).replace("\\", "\\\\").replace(":", r"\:").replace("'", r"\'")


def make_cards(j, tl, W, H, outdir):
    """Full-frame transparent PNG per card, so render and export place them identically."""
    tool = ROOT / "bin" / "card"
    if tl["graphics"].get("cards") and not tool.exists():
        tool.parent.mkdir(exist_ok=True)
        subprocess.run(["swiftc", "-O", str(ROOT / "styles" / "card.swift"), "-o", str(tool)], check=True)
    outdir.mkdir(parents=True, exist_ok=True)
    k = min(W / 1920, H / 1080) if W >= H else W / 1200
    out = []
    for n, c in enumerate(tl["graphics"].get("cards", [])):
        spec, raw, full = outdir / f"c{n}.json", outdir / f"c{n}_raw.png", outdir / f"card{n:02d}.png"
        ck = k * 1.35 if c.get("bolt") and H > W else k                 # reels: the bolt lower third needs to read on a phone
        save(spec, {**style_of(j).get("cards", {}), **c, "scale": ck, "frame_w": W, "kind": "tag" if c["kind"] == "logo" else c["kind"]})
        subprocess.run([str(tool), str(spec), str(raw)], check=True)
        if c["kind"] == "logo":
            moving = outdir / f"card{n:02d}.mov"
            logo_card(j, c, raw, moving, W, H, k)
            spec.unlink()
            raw.unlink()
            out.append((c, moving))
            continue
        if c["kind"] == "nametag" and c.get("bolt"):                 # the mark flashes in, the card slides out of it
            moving = outdir / f"card{n:02d}.mov"
            box = int.from_bytes(raw.read_bytes()[16:20], "big") - 140 * ck           # name box without its padding
            if box > W - 110 * ck:                                                    # a long name: shrink to stay on screen
                ck *= W / (box + 110 * ck)
                save(spec, {**load(spec), "scale": ck})
                subprocess.run([str(tool), str(spec), str(raw)], check=True)
            bolt_card(j, c, raw, moving, W, H, ck)
            spec.unlink()
            raw.unlink()
            out.append((c, moving))
            continue
        pos = {"cta": f"x=(W-w)/2:y=H-h-{(380 if H > W else -12)*k:.0f}", "nametag": f"x=-{15*k:.0f}:y=H-h+{4*k:.0f}", "pill": f"x=-{15*k:.0f}:y=-{15*k:.0f}",
               "quote": f"x={40*k:.0f}:y=(H-h)/2", "caption": f"x=(W-w)/2:y=H-h-{(40 if H <= W else 380)*k:.0f}"}[c["kind"]]
        if H > W and c["kind"] == "nametag":
            pos = f"x=(W-w)/2:y=H*0.66"
        ff(["-f", "lavfi", "-i", f"color=c=black@0.0:s={W}x{H},format=rgba", "-i", raw, "-filter_complex",
            f"[0][1]overlay={pos}:format=auto,format=rgba", "-frames:v", "1", full])
        spec.unlink()
        raw.unlink()
        moving = outdir / f"card{n:02d}.mov"
        polish.animate(ff, full, moving, c, W, H, j.cfg["fps"])
        full.unlink()
        out.append((c, moving))
    return out


def logo_card(j, c, tag, out, W, H, k):
    """Animated logo (a file with real alpha) bottom centre over the picture; the handle tag pops up under it."""
    fps, d = j.cfg["fps"], c["dur"]
    bw = int(626 * k) // 2 * 2                      # the R&A animation: art sits in the middle 270 of 480x270 lines
    bh = bw * 9 // 16 // 2 * 2
    x, y = (W - bw) // 2, int(H - (1080 - 620) * k)
    t0, ty = c.get("tag_at", 1.0), H - int(95 * k)   # when the tag pops, and its centre line
    graph = (f"[1:v]fps={fps},scale={bw}:{bh}:flags=lanczos,format=rgba,split[l][s];"
             f"[s]colorchannelmixer=rr=0:gg=0:bb=0:aa=0.55,pad={bw+80}:{bh+80}:40:40:color=black@0,boxblur=10:2[sh];"
             f"[2:v]format=rgba,fade=t=in:st={t0}:d=0.15:alpha=1[tg];"
             f"[0:v][sh]overlay={x-40}:{y-34}:format=auto:eof_action=repeat[a];"
             f"[a][l]overlay={x}:{y}:format=auto:eof_action=repeat[b];"
             f"[b][tg]overlay=x=(W-w)/2:y='{ty}-h/2+{int(36*k)}*pow(1-min(max(t-{t0},0)/0.3,1),3)':"
             f"enable='gte(t,{t0})':format=auto,fade=t=out:st={d-0.4:.3f}:d=0.4:alpha=1,format=yuva444p10le[v]")
    ff(["-f", "lavfi", "-i", f"color=c=black@0.0:s={W}x{H}:r={fps},format=rgba", "-i", c["file"],
        "-loop", "1", "-framerate", fps, "-i", tag, "-filter_complex", graph, "-map", "[v]", "-an",
        "-frames:v", round(d * Fraction(fps)), "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
        "-vendor", "apl0", "-video_track_timescale", "30000", out])


def bolt_card(j, c, panel, out, W, H, k):
    """Lower third for a person with a "bolt": the cut-out mark flashes in on the left, then the name panel slides out
    from behind it. The panel is masked along the mark's diagonal, so nothing shows left of the bolt."""
    fps, d = j.cfg["fps"], c["dur"]
    mark = c["bolt"]
    flash = c.get("bolt_flash") or mark
    intro = c.get("bolt_intro")                  # a short alpha video of the mark arriving, used instead of the flash
    go = c.get("bolt_go", 0.75 if intro else 0.3)                 # when the panel starts to slide
    mw, mh = (int.from_bytes(Path(mark).read_bytes()[i:i + 4], "big") for i in (16, 20))      # PNG header
    pw = int.from_bytes(panel.read_bytes()[16:20], "big")
    pad, side, bh = round(70 * k), round(162 * k), round(c.get("bolt_height", 236) * k)
    bw, over = round(bh * mw / mh), (bh - side) // 2          # the mark stands taller than the panel, top and bottom
    x = round(55 * k)
    y = (round(H * 0.66) if H > W else H - round(66 * k) - side - over)
    cw = pw - 2 * pad
    # where the panel stops showing: the bolt's diagonal (bottom left to top right), or a set share of an upright mark
    axis = f"{bw}*{c['bolt_clip']}" if "bolt_clip" in c else f"{bw}*(1-(Y+{over})/{bh})"
    graph = (f"[1:v]format=rgba,crop={cw}:{side}:{pad}:{pad}[p];"
             f"color=c=black@0.0:s={cw}x{side}:r={fps},format=rgba[c];"
             f"[c][p]overlay=x='-{cw}*pow(1-min(max(t-{go},0)/{c.get('bolt_slide', 0.5)},1),3)':y=0:enable='gte(t,{go})':format=auto:"
             f"eof_action=repeat,format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*clip(X-{axis},0,1)'[s];"
             f"[0:v][s]overlay={x}:{y + round(c.get('bolt_drop', 0) * bh)}:format=auto:eof_action=repeat[a];")
    out_fade = f"fade=t=out:st={d - 0.35:.3f}:d=0.35:alpha=1,format=yuva444p10le[v]"
    if intro and c.get("bolt_mask"):                # the panel only shows right of the mark's own outline
        graph = graph.replace(f"geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='alpha(X,Y)*clip(X-{axis},0,1)'[s];",
                              f"split[s0][s1];[s1]alphaextract[al];[3:v]format=gray,scale={bw}:{bh},crop={min(bw, cw)}:{side}:0:{over + round(c.get('bolt_drop', 0) * bh)},"
                              f"pad={cw}:{side}:0:0:white[mk];[al][mk]blend=all_mode=multiply[am];[s0][am]alphamerge[s];")
    if intro:
        graph += (f"[2:v]fps={fps},format=rgba,scale={bw}:{bh}:flags=lanczos[m];"
                  f"[a][m]overlay={x}:{y - over}:format=auto:eof_action=repeat,{out_fade}")
    else:
        graph += (f"[2:v]format=rgba,scale={bw}:{bh}:flags=lanczos[m];"
                  f"[3:v]format=rgba,scale={bw}:{bh}:flags=lanczos,fade=t=out:st=0.2:d=0.18:alpha=1[f];"
                  f"[a][m]overlay={x}:{y - over}:enable='gte(t,0.2)':format=auto[b];"
                  f"[b][f]overlay={x}:{y - over}:enable='lt(t,0.07)+gte(t,0.13)':format=auto:eof_action=pass,{out_fade}")
    still = lambda png: ["-loop", "1", "-framerate", fps, "-t", f"{d:.3f}", "-i", png]
    ff(["-f", "lavfi", "-i", f"color=c=black@0.0:s={W}x{H}:r={fps},format=rgba", *still(panel), *(["-i", intro, *(still(c["bolt_mask"]) if c.get("bolt_mask") else [])] if intro else [*still(mark), *still(flash)]),
        "-filter_complex", graph, "-map", "[v]", "-an", "-frames:v", round(d * Fraction(fps)), "-c:v", "prores_ks",
        "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-vendor", "apl0", "-video_track_timescale", "30000", out])


def cut_sentences(j, tl):
    """Talking pieces whose first or last frame lands in running speech, judged by level (word times are not
    reliable at pauses). A list to listen to, not a verdict."""
    import numpy as np
    fps, mics, media = Fraction(tl["fps"]), mic_set(j), j.media()
    parts = {}
    for s in tl["segments"]:
        if s["text"].strip() and not s.get("mute") and not media[s["clip"]].get("asset"):
            parts.setdefault(s["base"], []).append(s)
    found = []
    for base, p in parts.items():
        clip = p[0]["clip"]
        a, b = float(p[0]["src_frame"] / fps), float((p[-1]["src_frame"] + p[-1]["frames"]) / fps)
        lo_t = max(0.0, a - 3)
        x, _ = mics.mix(clip, lo_t, b + 3 - lo_t, 16000)
        n = len(x) // 160
        e = 20 * np.log10(np.sqrt((x[: n * 160].reshape(n, 160) ** 2).mean(axis=1)) + 1e-9)
        live = e[e > -100]                                       # past the end of a file is digital silence
        lo, hi = np.percentile(live, 8), np.percentile(live, 92)
        th = lo + 0.55 * (hi - lo)
        at = lambda u, v: e[max(0, int((u - lo_t) * 100)): int((v - lo_t) * 100)]
        for side, seg, inside, outside, when in (
                ("start", p[0], (a, a + 0.08), (a - 0.12, a), p[0]["start_frame"]),
                ("end", p[-1], (b - 0.08, b), (b, b + 0.12), p[-1]["start_frame"] + p[-1]["frames"])):
            i, o = at(*inside), at(*outside)
            if len(i) and len(o) and np.median(i) > th and np.median(o) > th:
                found.append(f"{base} {side} at {float(when / fps):.1f}s")
    return found


SPEECH_DB, NAT_DB, XFADE = -20.0, -30.0, 0.025     # level of talking and of natural sound before mastering; half a crossfade


def active_db(x, sr):
    """Level of the louder parts (85th percentile of 50 ms blocks): follows the voice, ignores pauses."""
    import numpy as np
    hop = sr // 20
    if len(x) < hop:
        return -90.0
    r = np.sqrt((x[: len(x) // hop * hop].reshape(-1, hop) ** 2).mean(axis=1))
    return float(20 * np.log10(np.percentile(r, 85) + 1e-9))


def level_gain(x, sr, talking):
    """Bring each piece to the same loudness so no cut jumps from loud to soft. Natural sound sits lower."""
    have = active_db(x, sr)
    if have < -70:
        return 1.0
    want = (SPEECH_DB if talking else NAT_DB) - have
    return float(10 ** (min(max(want, -12.0), 12.0 if talking else 6.0) / 20))


def dialogue(j, tl, sr, name="mix", keep=None, target=None, treat=None):
    """The whole dialogue track as one array. Every piece is levelled, and neighbours crossfade (equal power)
    over 50 ms using a little real sound from beyond the cut, so room tone never drops out or clicks."""
    import numpy as np
    fps, mics, media = Fraction(tl["fps"]), mic_set(j), j.media()
    total = round(tl["frames"] / fps * sr)
    y = np.zeros(total, np.float32)
    segs = tl["segments"]
    gains = {}

    def gain_of(s):
        """One gain for all pieces of a segment, so removing a pause never changes the level."""
        if s["base"] not in gains:
            parts = [p for p in segs if p["base"] == s["base"]]
            chunks = [mics.mix(p["clip"], float(p["src_frame"] / fps), float(p["frames"] / fps), sr, p["mics"] or None)[0] for p in parts]
            whole = np.concatenate(chunks)
            if treat:
                whole = treat(whole, s)
            talking = any(p["text"].strip() for p in parts)
            if target is None:
                gains[s["base"]] = level_gain(whole, sr, talking)
            else:
                have = active_db(whole, sr)
                gains[s["base"]] = 1.0 if have < -70 else float(10 ** (min(max(target - have, -18.0), 14.0 if talking else 6.0) / 20))
        return gains[s["base"]]

    for i, s in enumerate(segs):
        if keep and not keep(s):
            continue
        asset = bool(media[s["clip"]].get("asset"))
        a, b = round(s["start_frame"] / fps * sr), round((s["start_frame"] + s["frames"]) / fps * sr)
        t0 = float(s["src_frame"] / fps)
        h = int(XFADE * sr)
        left = h if i and not asset and t0 * sr >= h else 0
        right = h if i + 1 < len(segs) and not asset else 0
        n = b - a + left + right
        full, _ = mics.mix(s["clip"], t0 - left / sr, n / sr, sr, s["mics"] or None)
        full = np.pad(full[:n], (0, max(0, n - len(full))))
        gain = 1.0 if asset else gain_of(s)
        if name == "mix":
            x = full
        elif name in s["mics"] and not asset:
            x, _ = mics.read(s["clip"], name, t0 - left / sr, n / sr, sr)
            x = np.pad(x[:n], (0, max(0, n - len(x))))
        else:
            continue
        if treat and name == "mix":
            x = treat(x.astype(np.float32), s)
        gain *= 10 ** (min(max(s.get("gain_db", 0), -12), 12) / 20)       # a hand trim for one line
        if s.get("mute"):                                                # picture only: music carries it
            gain = 0.0
        x = (x * gain).astype(np.float32)
        for ra, rb, db in s.get("gain_ranges", []):                      # trim a stretch of source time, eased 150 ms
            when = t0 - left / sr + np.arange(len(x)) / sr
            weight = np.clip(np.minimum(when - ra, rb - when) / 0.15 + 0.5, 0, 1)
            x *= (10 ** (weight * min(max(db, -12), 12) / 20)).astype(np.float32)
        for edge, size, rising in (("in", 2 * left or min(int(0.02 * sr), n // 2), True),
                                   ("out", 2 * right or min(int(0.02 * sr), n // 2), False)):
            ramp = np.sin(np.linspace(0, np.pi / 2, size, dtype=np.float32))
            if rising:
                x[:size] *= ramp
            else:
                x[n - size:] *= ramp[::-1]
        lo, hi = a - left, min(a - left + n, total)
        y[lo:hi] += x[: hi - lo]
    save(j.p("analysis", "mic_levels.json"), mics.levels)
    over = np.abs(y) > 0.8                                  # soft knee instead of hard clipping on boosted peaks
    y[over] = np.sign(y[over]) * (0.8 + 0.19 * np.tanh((np.abs(y[over]) - 0.8) / 0.19))
    return y


def voice_track(j, tl, sr, folder):
    out = folder / "dialogue.wav"
    write_wav(out, dialogue(j, tl, sr), sr)
    return [out]


def write_wav(path, x, sr):
    import numpy as np, wave
    pcm16 = (np.clip(x, -1, 1) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.repeat(pcm16, 2).tobytes())


def picture(j, media, src, W, H):
    """filters that turn one source into a house-format shot"""
    vf = []
    graded = j.p("plan", "color.json").exists()
    lut = polish.cube_for(j, src["clip"], polish.midpoint(src, Fraction(j.cfg["fps"])) if src.get("frames") else 0)
    if lut:
        vf.append(f"lut3d='{esc(Path(lut).expanduser())}'")
    grade = keyed(j.cfg.get("grade", {}), src["clip"])
    if grade and not graded:
        vf.append(grade)
    z = src.get("zoom", 1.0)
    if z > 1.001:
        vf.append(f"crop=iw/{z}:ih/{z}:(iw-iw/{z})*{src.get('x', 0.5)}:(ih-ih/{z})*{src.get('y', 0.5)}")
    vf += [f"scale={W}:{H}:force_original_aspect_ratio=increase" if j.cfg.get("fill", True) else
           f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2",
           f"crop={W}:{H}", "setsar=1", f"fps={j.cfg['fps']}", "scale=out_range=tv", "format=yuv420p", "setparams=range=tv", "tpad=stop_mode=clone:stop_duration=2"]
    return ",".join(vf)


def cmd_render(a):
    j = Job(a.job)
    tl = build(j)
    if tl["errors"]:
        die("fix these first:\n  " + "\n  ".join(tl["errors"]))
    media, fps = j.media(), Fraction(tl["fps"])
    W, H = j.cfg["width"], j.cfg["height"]
    if not a.final:
        W, H = (W // 2) // 2 * 2, (H // 2) // 2 * 2
    work = j.p("work", "render")
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    vcodec = ["-c:v", "libx264", "-preset", "slow" if a.final else "veryfast", "-crf", "17" if a.final else "23", "-pix_fmt", "yuv420p"]

    # picture: cut the timeline wherever the visible source changes
    cards = make_cards(j, tl, W, H, work / "cards")
    spans_ = [{"start_frame": round(c["at"] * fps), "frames": round(c["dur"] * fps), "card": c, "png": png} for c, png in cards]
    marks = {0, tl["frames"]}
    for x in tl["segments"] + tl["broll"] + tl["angles"] + spans_:
        marks |= {x["start_frame"], x["start_frame"] + x["frames"]}
    marks = sorted(m for m in marks if 0 <= m <= tl["frames"])
    quick = int(os.environ.get("CREW_PICTURE_ONLY", 0))   # quick check: only the first N frames of picture, no sound
    if quick:
        quick = min(quick, tl["frames"])
        marks = sorted({m for m in marks if m < quick} | {quick})
    stab = stabilize.plan(j)[0]
    vlist = []
    for i, (m0, m1) in enumerate(zip(marks, marks[1:])):
        inside = lambda x: x["start_frame"] <= m0 < x["start_frame"] + x["frames"]
        src = next((b for layer in (tl["broll"], tl["angles"], tl["segments"]) for b in layer if inside(b)))
        m = media[src["clip"]]
        n = m1 - m0
        ss = float((src["src_frame"] + m0 - src["start_frame"]) / fps)
        inp = ["-loop", "1", "-i", m["path"]] if m["kind"] == "still" else ["-ss", f"{ss:.4f}", "-i", m["path"]]
        out = work / f"v{i:04d}.mp4"
        e = stabilize.covering(stab, src["clip"], *stabilize.whole_shot(tl, m0)) if m["kind"] == "video" else None
        if e:                                                # play the stabilised copy of this stretch instead
            copy = stabilize.render_range(j, media, ffmpeg_bin(), e, 3840 if a.final else 1920, j.p("renders", "stab"))
            inp = ["-ss", f"{ss - float(round(e['in'] * fps) / fps):.4f}", "-i", str(copy)]
        fc, last = [f"[0:v:0]{picture(j, media, src, W, H)},setpts=PTS-STARTPTS[v0]"], "v0"
        seg = next(x for x in tl["segments"] if inside(x))
        prev = next((x for x in tl["segments"] if x["start_frame"] + x["frames"] == seg["start_frame"]), None)
        if (src["clip"] == "asset_outro" and prev is not None and media[prev["clip"]]["kind"] == "video"
                and not media[prev["clip"]].get("asset") and not seg.get("fade_in_black")):
            # the end screen slides up OVER the picture that was playing (it keeps running underneath),
            # so there is no dip to black before the outro
            cont = float((prev["src_frame"] + prev["frames"] + m0 - seg["start_frame"]) / fps)
            inp = inp + ["-ss", f"{cont:.4f}", "-i", media[prev["clip"]]["path"]]
            fc = [f"[1:v:0]{picture(j, media, prev, W, H)},setpts=PTS-STARTPTS[bg]",
                  f"[0:v:0]scale={W}:{H},setsar=1,fps={j.cfg['fps']},format=yuva444p,setpts=PTS-STARTPTS[fg]",
                  "[bg][fg]overlay=0:0:format=auto,format=yuv420p[v0]"]
        if seg.get("fade_out"):                              # dip to black at the end of this segment
            end = seg["start_frame"] + seg["frames"]
            begin = end - round(seg["fade_out"] * fps)
            if m1 > begin:
                a0, span = max(m0, begin), end - begin
                fc[0] = fc[0][: -len("[v0]")] + (f",format=yuv420p,eq=eval=frame:brightness=0,fade=t=out:st="
                                                 f"{float((begin - m0) / fps):.4f}:d={float(span / fps):.4f}[v0]")
        active = [x for x in spans_ if x["start_frame"] <= m0 < x["start_frame"] + x["frames"]]
        for c, x in enumerate(active, 1):
            since = float((m0 - x["start_frame"]) / fps)          # how long the card has been up when this piece starts
            inp = inp + ["-ss", f"{max(0.0, since - 0.001):.4f}", "-i", str(x["png"])]
            fc.append(f"[{c}:v]setpts=PTS-STARTPTS[k{c}]")          # both start at zero, or the card blinks off on a cut
            fc.append(f"[{last}][k{c}]overlay=0:0:format=auto:eof_action=repeat,format=yuv420p[v{c}]")
            last = f"v{c}"
        ff([*inp, "-filter_complex", ";".join(fc), "-map", f"[{last}]", "-an", "-frames:v", n, *vcodec, "-video_track_timescale", "30000", out])
        vlist.append(out)
        print(f"  picture {i+1}/{len(marks)-1}", end="\r", flush=True)

    sr = 48000
    (work / "video.txt").write_text("".join(f"file '{f.name}'\n" for f in vlist))
    ff(["-f", "concat", "-safe", "0", "-i", "video.txt", "-c", "copy", "video.mp4"], cwd=work)
    if quick:
        shutil.copy(work / "video.mp4", j.p("renders", "picture_check.mp4"))
        print("picture check ->", j.p("renders", "picture_check.mp4"))
        return

    # mix: separate mono buses, each leveled and limited, then summed
    import numpy as np
    buses = polish.mix_buses(j, tl, sr, timeline_words(j, tl), dialogue, active_db, ffmpeg_bin())
    total_mix = np.sum(list(buses.values()), axis=0).astype(np.float32)
    peak = max(1.0, float(np.abs(total_mix).max()) / 0.98)
    write_wav(work / "mono.wav", total_mix / peak, sr)
    # peaks are trimmed first, so the loudness step can use one constant gain instead of riding quiet parts up
    ff(["-i", "mono.wav", "-af", "aresample=192000,alimiter=limit=0.316:attack=5:release=60:level=disabled:latency=1,"
        f"aresample={sr},pan=stereo|c0=c0|c1=c0", "-c:a", "pcm_s24le", "mix.wav"], cwd=work)

    # two-pass loudness
    lufs, tp = TARGETS[j.cfg["delivery"]]
    base = f"loudnorm=I={lufs}:TP={tp - 0.5}:LRA=11"
    txt = ff(["-i", "mix.wav", "-af", base + ":print_format=json", "-f", "null", "-"], cwd=work)
    st = json.loads(txt[txt.rfind("{"):txt.rfind("}") + 1])
    if st["input_i"] not in ("-inf", "inf"):
        base += (f":measured_I={st['input_i']}:measured_TP={st['input_tp']}:measured_LRA={st['input_lra']}"
                 f":measured_thresh={st['input_thresh']}:offset={st['target_offset']}:linear=true")
    ln = ff(["-i", "mix.wav", "-af", base + ":print_format=json", "-f", "null", "-"], cwd=work)
    if "dynamic" in ln[ln.rfind("{"):].lower():
        print("warn: loudness step fell back to dynamic gain riding; peaks are too high for the target")
    ff(["-i", "mix.wav", "-af", base + ",aresample=192000,alimiter=limit=0.75:attack=5:release=60:level=disabled:latency=1",
        "-ar", sr, "-c:a", "pcm_s24le", "master.wav"], cwd=work)
    shutil.copy(work / "master.wav", j.p("renders", "mix_master.wav"))
    from audiosync import pcm
    finished = pcm(ffmpeg_bin(), str(work / "master.wav"), 0, sr, channel="left")
    n_ = min(len(finished), len(total_mix))
    lift = float(np.sqrt(np.mean(finished[:n_] ** 2) / max(np.mean(total_mix[:n_] ** 2), 1e-12)))
    j.p("renders", "buses").mkdir(exist_ok=True)
    for name_, x_ in buses.items():                         # stems at the level they have in the finished mix
        write_wav(j.p("renders", "buses", f"bus_{name_}.wav"), np.clip(x_ * lift, -0.98, 0.98), sr)
    ref, hits = polish.too_loud(finished[:n_], {k_: v_[:n_] * lift for k_, v_ in buses.items()}, sr, None)
    save(j.p("analysis", "loud_moments.json"), {"talk_lufs_like": ref, "moments": hits})

    # graphics last, so nothing covers the text
    write_text_files(j, tl, W, H)
    shutil.copy(j.p("work", "gfx.ass"), work / "gfx.ass")
    inputs, fc, last, k = ["-i", "video.mp4", "-i", "master.wav"], [], "0:v", 2
    for im in tl["graphics"].get("images", []):
        inputs += ["-i", im["file"]]
        x, y = {"tl": ("40", "40"), "tr": ("W-w-40", "40"), "bl": ("40", "H-h-40"), "br": ("W-w-40", "H-h-40"),
                "center": ("(W-w)/2", "(H-h)/2")}[im.get("position", "tr")]
        fc.append(f"[{k}:v]scale={int(im.get('width', 0.15) * W)}:-1[i{k}]")
        fc.append(f"[{last}][i{k}]overlay={x}:{y}:enable='between(t,{im['at']},{im['at'] + im.get('dur', 3)})'[o{k}]")
        last, k = f"o{k}", k + 1
    fc.append(f"[{last}]ass=gfx.ass[vout]")
    out = j.p("renders", f"{'final' if a.final else 'preview'}.mp4")
    ff([*inputs, "-filter_complex", ";".join(fc), "-map", "[vout]", "-map", "1:a", *vcodec,
        "-c:a", "aac", "-aac_pns", "0", "-aac_is", "0", "-b:a", "320k" if a.final else "192k", "-movflags", "+faststart", "-t", tl["duration"], out], cwd=work)
    hold_true_peak(out, work, tp, "320k" if a.final else "192k", tl["duration"])
    shutil.rmtree(work)
    print(f"\n-> {out}\n-> renders/captions.srt")


def hold_true_peak(out, work, limit, bitrate, duration):
    """AAC encoding pushes peaks above the master's. Measure the finished file; if it is over, limit harder and redo the sound only."""
    ceiling = limit - 0.5
    for _ in range(3):
        txt = ff(["-i", out, "-vn", "-af", "loudnorm=print_format=json", "-f", "null", "-"])
        peak = float(json.loads(txt[txt.rfind("{"):txt.rfind("}") + 1])["input_tp"])
        if peak <= limit:
            return
        ceiling -= peak - limit + 0.3
        print(f"  true peak {peak} dBTP over {limit}: limiting to {ceiling:.1f}")
        fixed = work / "peakfix.mp4"
        ff(["-i", out, "-i", "master.wav", "-map", "0:v", "-map", "1:a", "-c:v", "copy",
            "-af", f"aresample=192000,alimiter=limit={10 ** (ceiling / 20):.4f}:level=disabled:attack=5:release=50,aresample=48000",
            "-c:a", "aac", "-aac_pns", "0", "-aac_is", "0", "-b:a", bitrate, "-movflags", "+faststart", "-t", duration, fixed], cwd=work)
        shutil.move(fixed, out)


def cmd_pauses(a):
    j = Job(a.job)
    tl = build(j)
    total = polish.pauses_report(j, tl, mic_set(j), a.min)
    print(f"{total:.1f}s of pause found -> analysis/pauses.md")


def cmd_continuity(a):
    j = Job(a.job)
    tl = build(j)
    n, out = polish.continuity_report(j, tl, picture)
    print(f"{n} picture changes -> {out}/changes.md and joins_*.jpg")


def cmd_color(a):
    j = Job(a.job)
    tl = build(j)
    if tl["errors"]:
        die("fix plan errors first")
    n, out = polish.colour_report(j, tl, picture, a.only)
    print(f"{n} shots -> {out}/stats.md and sheet_*.jpg")


def cmd_captions(a):
    j = Job(a.job)
    path = j.p("plan", "captions.json")
    if path.exists() and not a.force:
        die("plan/captions.json exists (use --force to draft it again; hand edits would be lost)")
    if path.exists():
        shutil.copy(path, j.p("plan", "captions.prev"))
        path.unlink()
    tl = build(j)
    cues = polish.draft_cues(j, tl, timeline_words(j, tl), (tl["graphics"].get("captions") or {}).get("fixes", {}))
    path.write_text(json.dumps({"cues": cues}, indent=1))
    print(f"{len(cues)} cues -> plan/captions.json")


def cmd_audit(a):
    """Things that only go wrong when the members' work is put together."""
    j = Job(a.job)
    tl = build(j)
    fps = Fraction(tl["fps"])
    sec = lambda f: float(f / fps)
    found = [f"plan error: {e}" for e in tl["errors"]] + [f"warning: {w}" for w in tl["warnings"]]
    cards = sorted(tl["graphics"]["cards"], key=lambda c: c["at"])
    for x, y in zip(cards, cards[1:]):
        if x["at"] + x["dur"] > y["at"] + 0.05:
            found.append(f"{y['at']:.1f}s: two graphics on screen at once ({x.get('title','')[:30]!r} / {y.get('title','')[:30]!r})")
    for c in cards:
        if c["kind"] == "caption":
            continue
        a_, b_ = c["at"], c["at"] + c["dur"]
        moves = [sec(x["start_frame"]) for x in tl["broll"] + tl["angles"] if a_ + 0.6 < sec(x["start_frame"]) < b_ - 0.6]
        if moves:
            found.append(f"{a_:.1f}s: picture changes under graphic {c.get('title','')[:30]!r} at {', '.join(f'{m:.1f}' for m in moves[:4])} (check it still fits)")
        if any(g.get("pop") and sec(g["start_frame"]) < b_ and sec(g["start_frame"] + g["frames"]) > a_ for g in tl["angles"]):
            found.append(f"{a_:.1f}s: pop zoom while graphic {c.get('title','')[:30]!r} is up (check the face is clear)")
    music = sorted(tl["audio"].get("music", []), key=lambda m: m["at"])
    for x, y in zip(music, music[1:]):
        over = x["at"] + x["dur"] - y["at"]
        if over > 2.5:
            found.append(f"{y['at']:.1f}s: two music cues overlap for {over:.1f}s")
    for s_ in tl["segments"]:
        if sec(s_["frames"]) < 0.6:
            found.append(f"{sec(s_['start_frame']):.1f}s: piece {s_['id']} is only {sec(s_['frames']):.2f}s")
    long_ = [f"{c[0]:.1f}s" for c in tl["cues"] if len(c[2]) / max(c[1] - c[0], 0.1) > 23]
    if long_:
        found.append(f"captions faster than 23 characters a second: {', '.join(long_[:12])}")
    loud = load(j.p("analysis", "loud_moments.json"), {"moments": []})["moments"]
    found += [f"{t_:.1f}s: {d_:.1f}s stands {x_:+.1f} dB above normal talking (mostly {bus})" for t_, d_, x_, bus in loud]
    pv = j.p("renders", "preview.mp4")
    if not pv.exists() or pv.stat().st_mtime < plan_changed(j):
        found.append("the preview is older than the plan: render again")
    text = "# Cross-check\n\n" + ("\n".join("- " + f for f in found) or "nothing found") + "\n"
    j.p("qc", "audit.md").write_text(text)
    print(text)


def cmd_shake(a):
    """Camera shake of every shot on screen; --clip measures a candidate; --judge tests the planned fixes."""
    j = Job(a.job)
    media = j.media()
    if a.clip:
        j.clip(a.clip)                                   # stops with the list to look in if the clip id is unknown
        if a.start is None or a.end is None or a.end <= a.start:
            die("--clip needs --start and --end in seconds of that clip, end after start (e.g. --start 12 --end 18)")
        r = stabilize.measure(j, media, ffmpeg_bin(), a.clip, a.start, a.end - a.start)
        print(f"{a.clip} {a.start}-{a.end}: jitter {r['jitter']:.3f}%  pan {r['pan']:.2f}%/s  wobble {r['wobble']:.3f}"
              f"  -> {'SHAKY' if r['jitter'] >= stabilize.SHAKY else 'steady'}")
        return
    tl = build(j)
    if a.judge:
        folder = j.p("qc", "shake")
        folder.mkdir(parents=True, exist_ok=True)
        md = ["# Stabilised ranges, before and after", "", "| # | clip | source | smoothing | jitter before | after | wobble before | after | crop | verdict |", "|" + "---|" * 10]
        spec = load(j.p("plan", "stabilize.json"))
        for n, e in enumerate(spec["items"]):
            r = stabilize.tune(j, media, ffmpeg_bin(), e, folder / f"judge_{n:02d}.jpg")
            e["smoothing"], e["verdict"] = r["smoothing"], r["verdict"]
            md.append(f"| {n} | {e['clip'][-12:]} | {e['in']:.1f}-{e['out']:.1f} | {r['smoothing']} | {r['before']['jitter']:.3f} | {r['after']['jitter']:.3f} | "
                      f"{r['before']['wobble']:.3f} | {r['after']['wobble']:.3f} | {r['crop_estimate']} | {r['verdict']} |")
        save(j.p("plan", "stabilize.json"), spec)
        j.p("qc", "shake_judge.md").write_text("\n".join(md) + "\n")
        print("\n".join(md))
        return
    rows = stabilize.shots(j, tl)
    save(j.p("qc", "shake.json"), rows)
    bad = [r for r in rows if r["state"] == "SHAKY"]
    md = ["# Camera shake, shot by shot", "",
          f"jitter = % of frame width after intended movement is removed; {stabilize.SHAKY} and up counts as shaky.",
          f"{len(rows)} shots, {len(bad)} shaky and not handled", "",
          "| at | len | layer | clip | source | zoom | jitter | pan %/s | wobble | state |", "|" + "---|" * 10]
    md += [f"| {r['at']:.1f} | {r['dur']:.1f} | {r['layer']} | {r['clip'][-12:]} | {r['in']:.1f}-{r['out']:.1f} | {r['zoom']:.2f} | "
           f"{r['jitter']:.3f} | {r['pan']:.1f} | {r['wobble']:.3f} | {r['state']} |" for r in rows]
    j.p("qc", "shake.md").write_text("\n".join(md) + "\n")
    print(md[3])
    for r in sorted(rows, key=lambda r: -r["jitter"])[:30]:
        print(f"{r['at']:6.1f}s {r['dur']:4.1f} {r['layer']:8} {r['clip']} {r['in']:.1f}-{r['out']:.1f} z{r['zoom']:.2f} jit {r['jitter']:.3f} pan {r['pan']:.1f} wob {r['wobble']:.3f} {r['state']}")


def cmd_smooth(a):
    """Measure the rendered sound at the cuts: speech level per segment and sudden steps."""
    j = Job(a.job)
    tl = build(j)
    import numpy as np
    from audiosync import pcm
    out = j.p("renders", "final.mp4" if a.final else "preview.mp4")
    if not out.is_file():
        die(f"render first: {out} is missing")
    sr, fps = 16000, Fraction(tl["fps"])
    x = pcm(ffmpeg_bin(), str(out), 0, sr)

    def db(v):
        return float(20 * np.log10(np.sqrt(np.mean(v ** 2)) + 1e-9)) if len(v) else -90.0
    rows = []
    for s in tl["segments"]:
        a0 = int(s["start_frame"] / fps * sr)
        v = x[a0: int((s["start_frame"] + s["frames"]) / fps * sr)]
        r = [db(v[i:i + 800]) for i in range(0, max(0, len(v) - 800), 800)]
        rows.append((s["id"], float(s["start_frame"] / fps), float(np.percentile(r, 85)) if r else -90.0, bool(s["text"])))
    spoken = [r[2] for r in rows if r[3]]
    md = ["# Smoothness", ""]
    if spoken:
        md.append(f"Spoken segments: median {np.median(spoken):.1f} dBFS, p10 {np.percentile(spoken, 10):.1f}, p90 {np.percentile(spoken, 90):.1f}")
    jumps = [(p, n) for p, n in zip(rows, rows[1:]) if p[3] and n[3] and abs(n[2] - p[2]) > 6]
    md += ["", f"## Speech-to-speech jumps over 6 dB: {len(jumps)}"]
    md += [f"- {n[1]:.1f}s {p[0]} -> {n[0]}: {p[2]:.1f} -> {n[2]:.1f} dBFS" for p, n in jumps]
    steps = []
    for s in tl["segments"][1:]:
        c = int(s["start_frame"] / fps * sr)
        d = db(x[c: c + 4000]) - db(x[max(0, c - 4000): c])
        if abs(d) > 15:
            steps.append(f"- {c / sr:.1f}s {s['id']}: {d:+.1f} dB within 250ms (check: pause or real step?)")
    md += ["", f"## Steps over 15 dB at a cut: {len(steps)}", *steps]
    j.p("qc", "smooth.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


def cmd_qc(a):
    j = Job(a.job)
    tl = build(j)
    name = "final" if a.final else "preview"
    out = j.p("renders", name + ".mp4")
    if not out.exists():
        die(f"render first: {out} not found")
    fps = Fraction(tl["fps"])
    checks = []
    add = lambda ok, name, detail="", level="FAIL": checks.append({"check": name, "result": "PASS" if ok else level, "detail": detail})
    add(not tl["errors"], "plan is valid", "; ".join(tl["errors"]))
    add(out.stat().st_mtime >= plan_changed(j), "render is newer than the plan", "re-render")
    info = probe(out)
    add(abs(info["duration"] - tl["duration"]) < 0.15, "duration matches plan", f"{info['duration']}s vs {tl['duration']}s")
    add(bool(info["audio"]), "has audio")
    want = j.cfg.get("target_seconds")
    if want:
        add(abs(tl["duration"] - want) <= want * 0.1, "length within 10% of target", f"{tl['duration']}s vs {want}s", "WARN")
    lufs, tp = TARGETS[j.cfg["delivery"]]
    i, pk = loudness(out)
    add(i is not None and abs(i - lufs) <= 1.0, f"loudness {lufs} LUFS +/-1", f"measured {i}")
    add(pk is not None and pk <= tp + 0.3, f"true peak <= {tp} dBTP", f"measured {pk}")
    txt = ff(["-i", out, "-vf", "blackdetect=d=0.1:pix_th=0.10,freezedetect=n=-60dB:d=4", "-af", "silencedetect=noise=-45dB:d=2", "-f", "null", "-"], check=False)
    for key, label, level in (("black", "no black frames", "FAIL"), ("freeze", "no frozen picture", "WARN"), ("silence", "no dead air over 2s", "WARN")):
        found = spans(txt, key)
        if key == "black":                                    # a planned dip to black is not a fault
            dips = [(float((x["start_frame"] + x["frames"]) / fps) - x["fade_out"], float((x["start_frame"] + x["frames"]) / fps) + 0.25)
                    for x in tl["segments"] if x.get("fade_out")]
            found = [f_ for f_ in found if not any(f_[0] >= a_ and (f_[1] or 1e9) <= b_ for a_, b_ in dips)]
        add(not found, label, ", ".join(f"{s}-{e}" for s, e in found[:12]), level)
    words = timeline_words(j, tl)
    fill = [f"{w['s']:.1f}s '{w['w']}'" for w in words if re.sub(r"[^a-z]", "", w["w"].lower()) in FILLERS]
    add(not fill, "no filler words left", ", ".join(fill[:15]), "WARN")
    rep = [f"{a_['s']:.1f}s '{a_['w']} {b_['w']}'" for a_, b_ in zip(words, words[1:])
           if a_["seg"] != b_["seg"] and re.sub(r"\W", "", a_["w"].lower()) == re.sub(r"\W", "", b_["w"].lower())]
    add(not rep, "no doubled word across a cut", ", ".join(rep), "WARN")
    import numpy as np
    shaky = [r_ for r_ in stabilize.shots(j, tl) if r_["state"] == "SHAKY"]
    add(not shaky, "no shaky shot left unhandled", ", ".join(f"{r_['at']:.1f}s" for r_ in shaky[:12]), "WARN")
    clipped = cut_sentences(j, tl)
    add(not clipped, "no sentence cut off at a cut (listen to these)", ", ".join(clipped), "WARN")
    seen = {}
    dup = []
    for s in [x for x in tl["segments"] if x["beat"] != "hook"]:      # a hook may tease a line that returns later
        for o in seen.get(s["clip"], []):
            if min(s["src_frame"] + s["frames"], o["src_frame"] + o["frames"]) - max(s["src_frame"], o["src_frame"]) > fps / 2:
                dup.append(f"{o['id']}/{s['id']}")
        seen.setdefault(s["clip"], []).append(s)
    add(not dup, "no a-roll moment used twice", ", ".join(dup), "WARN")
    short = [s["id"] for s in tl["segments"] if s["frames"] / fps < 0.6]
    add(not short, "no a-roll segment under 0.6s", ", ".join(short), "WARN")
    flash = social.flashes(ffmpeg_bin(), out)                 # the same measurement as `crew flashes`, on the render itself
    add(not flash, "no flash cuts in the render (crew flashes)", ", ".join(f"{t_:.2f}s ({n_} frames)" for t_, n_ in flash[:15]))
    flash = [f"{float(x['start_frame']/fps):.1f}s" for x in tl["broll"] if x["frames"] / fps < 1.2]
    add(not flash, "b-roll holds at least 1.2s", ", ".join(flash), "WARN")
    changes = sorted({x["start_frame"] for x in tl["segments"] + tl["broll"] + tl["angles"]} |
                     {x["start_frame"] + x["frames"] for x in tl["broll"] + tl["angles"]} | {0, tl["frames"]})
    limit = j.cfg.get("max_shot_seconds", 25)
    held = [f"{float(x/fps):.1f}s for {float((y-x)/fps):.0f}s" for x, y in zip(changes, changes[1:]) if (y - x) / fps > limit]
    add(not held, f"no single shot over {limit}s", ", ".join(held[:12]), "WARN")
    unused = [s["id"] for s in tl["segments"] if s["angles"] and s["frames"] / fps > 12
              and not any(s["start_frame"] <= g["start_frame"] < s["start_frame"] + s["frames"] for g in tl["angles"] + tl["broll"])]
    add(not unused, "long segments use the other synced angles", ", ".join(unused), "WARN")
    def seen(f):
        """the picture actually on screen at frame f: b-roll over angle over a-roll"""
        for layer in (tl["broll"], tl["angles"], tl["segments"]):
            for it in layer:
                if it["start_frame"] <= f < it["start_frame"] + it["frames"]:
                    return it["clip"], it.get("zoom", 1.0), it["src_frame"] + f - it["start_frame"]
    jumps = []
    for x, y in zip(tl["segments"], tl["segments"][1:]):
        p, n = seen(y["start_frame"] - 1), seen(y["start_frame"])
        if p and n and p[0] == n[0] and abs(p[1] - n[1]) < 0.1 and 1 < n[2] - p[2] < 20 * fps:
            jumps.append(f"{x['id']}/{y['id']}")
    add(not jumps, "no uncovered jump cuts", ", ".join(jumps[:30]), "WARN")
    runs, last = [], None
    for f in range(tl["frames"]):
        p = seen(f)
        key = (p[0], p[1], p[2] - f)
        if key != last:
            runs.append([f, 0])
            last = key
        runs[-1][1] += 1
    slivers = [f"{float(f / fps):.2f}s ({n} frames)" for f, n in runs if n / fps < 0.4]
    add(not slivers, "no slivers of a shot under 0.4s on screen", ", ".join(slivers[:20]))
    loud = load(j.p("analysis", "loud_moments.json"), {"moments": []})["moments"]
    add(not loud, "nothing stands out above normal talking (3.5 dB)",
        ", ".join(f"{t_:.1f}s {x_:+.1f}dB {bus}" for t_, d_, x_, bus in loud[:15]), "WARN")
    from audiosync import pcm as _pcm
    import numpy as np
    rendered = j.p("renders", "final.mp4" if a.final else "preview.mp4")
    if rendered.exists():
        L, R = (_pcm(ffmpeg_bin(), str(rendered), 0, 8000, channel=c_)[800:] for c_ in ("left", "right"))
        # skip the first 0.1 s: at 320k ffmpeg's AAC encoder leaves L and R up to 0.08 apart for ~5 ms of its first
        # frame even when the master is exactly dual-mono. A wrong channel layout differs all the way through.
        gap = np.abs(L - R) if len(L) else np.zeros(1)
        add(float(gap.max()) < 0.02, "sound is mono (left equals right)",
            "" if gap.max() < 0.02 else f"L and R differ by {float(gap.max()):.3f} at {0.1 + int(gap.argmax()) / 8000:.2f}s")
    import numpy as np
    from audiosync import pcm
    heard_sr = 16000
    sound = pcm(ffmpeg_bin(), str(out), 0, heard_sr)
    levels = [(s["id"], active_db(sound[int(s["start_frame"] / fps * heard_sr): int((s["start_frame"] + s["frames"]) / fps * heard_sr)], heard_sr))
              for s in tl["segments"] if len(s["text"].split()) >= 2 and not j.media()[s["clip"]].get("asset")]
    if levels:
        mid = float(np.median([v for _, v in levels]))
        uneven = [f"{i} {v - mid:+.0f} dB" for i, v in levels if abs(v - mid) > 5]
        add(not uneven, "talking is even across cuts (within 5 dB)", ", ".join(uneven[:15]), "WARN")
    opening = j.cfg.get("hook_seconds", 12)
    early = [x for x in changes if x / fps <= opening]
    slow = [f"{float(x / fps):.1f}s holds {float((y - x) / fps):.1f}s" for x, y in zip(early, early[1:]) if (y - x) / fps > j.cfg.get("hook_max_shot", 3.0)]
    add(not slow, f"hook moves fast (no shot over {j.cfg.get('hook_max_shot', 3.0)}s in the first {opening}s)", ", ".join(slow), "WARN")
    first = next((w["s"] for w in words), None)
    add(first is not None and first <= 1.5, "someone is talking within 1.5s of the start", f"first word at {first}", "WARN")
    for w in tl["warnings"]:
        add(False, "plan warning", w, "WARN")
    # a frame just before and after every cut, for eyes
    cuts = [float(s["start_frame"] / fps) for s in tl["segments"][1:]]
    sheets = []
    for old in j.p("qc").glob("cuts_*.jpg"):
        old.unlink()
    for page in range(0, len(cuts), 12):
        tmp = j.p("work", "cuts")
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        n = 0
        for c in cuts[page:page + 12]:
            for t in (c - 0.1, c + 0.1):
                label = f"cut {c:.1f}s {'before' if t < c else 'after'}"
                ff(["-ss", f"{t:.3f}", "-i", out, "-frames:v", "1", "-vf",
                    f"scale=320:180,drawtext=fontfile=/System/Library/Fonts/Helvetica.ttc:text='{label}':x=6:y=6:fontsize=16:fontcolor=white:box=1:boxcolor=black@0.7",
                    tmp / f"{n:03d}.jpg"])
                n += 1
        dest = j.p("qc", f"cuts_{page//12+1}.jpg")
        ff(["-framerate", "1", "-i", tmp / "%03d.jpg", "-vf", f"tile=4x{math.ceil(n/4)}", "-frames:v", "1", dest])
        shutil.rmtree(tmp)
        sheets.append(f"qc/{dest.name}")
    sheet(out, j.p("qc", "overview.jpg"), 0, info["duration"], 25)
    script = [f"[{float(s['start_frame']/fps):7.1f}s] {s['id']} ({s['beat']}) {s['text']}" for s in tl["segments"]]
    j.p("qc", "as_cut_script.md").write_text("# What the finished cut says\n\n" + "\n".join(script) + "\n")
    fails = sum(c["result"] == "FAIL" for c in checks)
    warns = sum(c["result"] == "WARN" for c in checks)
    md = [f"# QC: {name}.mp4", f"**{'FAIL' if fails else 'PASS'}**: {fails} failures, {warns} warnings", "",
          "| Result | Check | Detail |", "|---|---|---|"]
    md += [f"| {c['result']} | {c['check']} | {c['detail'] if c['result'] != 'PASS' else ''} |" for c in checks]
    md += ["", "Look at: qc/overview.jpg, " + ", ".join(sheets) + ", qc/as_cut_script.md"]
    j.p("qc", "qc_report.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))
    sys.exit(1 if fails else 0)


def export_audio(j, tl, folder):
    """Timeline-length dialogue files for the editor: the automix, and one stem per mic."""
    folder.mkdir(parents=True, exist_ok=True)
    sr = 48000
    names = ["mix"] + sorted({n for s in tl["segments"] for n in s["mics"]})
    out = []
    for name in names:
        path = folder / f"dialogue_{name}.wav"
        write_wav(path, dialogue(j, tl, sr, name), sr)
        out.append((str(path), "dialogue " + name, 0 if name == "mix" else -96))
    return out


MUTE = '<adjust-volume amount="-96dB"/>'


def sony_drop_frame(path):
    """Sony MP4s can carry a non-drop flag in the timecode track while the camera (and Resolve) count drop-frame.
    The camera's own metadata is right: bit 0x40 of the first LtcChange byte."""
    size = os.path.getsize(path)
    with open(path, "rb") as f:
        data = f.read(1_000_000)
        f.seek(max(0, size - 5_000_000))
        data += f.read()
    m = re.search(rb'<LtcChange frameCount="0" value="([0-9A-Fa-f]{8})"', data)
    return bool(int(m[1][:2], 16) & 0x40) if m else None


def punch(it, w, h):
    """FCPXML transform for a punch-in that keeps the same part of the picture as the render's crop.
    Position is in percent of frame height, right and up positive."""
    z = it["zoom"]
    px = -(z - 1) * (it.get("x", 0.5) - 0.5) * w / h * 100
    py = (z - 1) * (it.get("y", 0.5) - 0.5) * 100
    return f'<adjust-transform position="{px:.3f} {py:.3f}" scale="{z} {z}"/>'


def cmd_export(a):
    """FCPXML 1.10: opens in Final Cut Pro and in DaVinci Resolve (free or Studio) as a NEW timeline."""
    j = Job(a.job)
    tl = build(j)
    if tl["errors"]:
        die("fix plan errors first (./crew build)")
    media, fps = j.media(), Fraction(tl["fps"])
    fd = 1 / fps
    t = lambda frames: "0s" if not frames else f"{(frames * fd).numerator}/{(frames * fd).denominator}s"
    sec = lambda s: t(round(s * fps))
    res, ids = [f'<format id="r0" frameDuration="{t(1)}" width="{j.cfg["width"]}" height="{j.cfg["height"]}"/>'], {}

    def tc_frames(path):
        info = probe(path)
        if not info["timecode"] or not info["fps"]:
            return 0
        h, m, s, f = map(int, re.split("[:;]", info["timecode"]))
        nom = round(info["fps"])
        n = (h * 3600 + m * 60 + s) * nom + f
        sony = sony_drop_frame(path)
        if sony if sony is not None else ";" in info["timecode"]:
            mins = h * 60 + m
            n -= round(nom / 15) * (mins - mins // 10)
        rate = Fraction(nom * 1000, 1001) if abs(info["fps"] - nom) > 0.005 else Fraction(nom)
        return round(Fraction(n) / rate * fps)

    def asset(path, info=None):
        path = str(path)
        if path in ids:
            return ids[path]
        info = info or probe(path)
        aid = f"r{len(ids)+1}"
        still = Path(path).suffix.lower() in STILL
        start = 0 if still else tc_frames(path)
        attrs = f'id="{aid}" name={quoteattr(Path(path).stem)} start="{t(start)}" duration="{t(0) if still else sec(info["duration"])}"'
        if info["width"]:
            attrs += ' hasVideo="1" format="r0"'
        if info["audio"]:
            attrs += f' hasAudio="1" audioSources="{len(info["audio"])}" audioRate="48000"'
        res.append(f'<asset {attrs}><media-rep kind="original-media" src={quoteattr("file://" + urllib.parse.quote(path))}/></asset>')
        ids[path] = (aid, start)
        return ids[path]

    def clip(path, offset, start_frame, frames, extra="", children="", name=None):
        aid, tc = asset(path)
        still = Path(path).suffix.lower() in STILL
        tag = "video" if still else "asset-clip"
        return (f'<{tag} ref="{aid}" name={quoteattr(name or Path(path).stem)} offset="{t(offset)}" '
                f'start="{t(tc + start_frame)}" duration="{t(frames)}"{extra}>{children}</{tag}>')

    # every export gets its own folder of audio and cards, so a timeline imported earlier never changes under the editor
    import time
    outdir = j.p("renders", "export_" + time.strftime("%Y%m%d-%H%M%S"))
    audio_dir = outdir / "audio"
    stems = export_audio(j, tl, audio_dir)
    bus_dir = j.p("renders", "buses")
    if bus_dir.is_dir():
        for f in sorted(bus_dir.glob("bus_*.wav")):
            shutil.copy(f, audio_dir / f.name)
        stems = [(str(audio_dir / f.name), "BUS " + f.stem[4:], -96) for f in sorted(bus_dir.glob("bus_*.wav"))] + \
                [(p_, l_, -96) for p_, l_, _ in stems]
    # if the cut has been rendered since the last plan change, the timeline plays that exact mix and mutes the parts
    master = j.p("renders", "mix_master.wav")
    mixed = master.exists() and master.stat().st_mtime >= plan_changed(j)
    if mixed:
        shutil.copy(master, outdir / "mix_master.wav")
        stems = [(str(outdir / "mix_master.wav"), "FULL MIX as rendered", 0)] + [(path, label, -96) for path, label, _ in stems]
    connected = [(b["start_frame"], "b", b) for b in tl["broll"]] + [(g["start_frame"], "g", g) for g in tl["angles"]]
    for n, (c, png) in enumerate(make_cards(j, tl, j.cfg["width"], j.cfg["height"], outdir / "cards")):
        connected.append((round(c["at"] * fps), "c", {"file": str(png), "frames": round(c["dur"] * fps), "lane": 4 + n % 3}))
    for key, lane in (("music", -len(stems) - 1), ("sfx", -len(stems) - 3)):
        for n, m in enumerate(tl["audio"].get(key, [])):
            connected.append((round(m["at"] * fps), key, {**m, "lane": lane - (n % 2) * 2}))
    spine = []
    for s in tl["segments"]:
        m = media[s["clip"]]
        _, tc = asset(m["path"])
        kids, extra = [], ""
        silent = not m.get("asset")
        extra = ' srcEnable="video"' if silent else ""
        if s["start_frame"] == 0:      # dialogue: the mix on lane -1, each mic alone below it (muted)
            for n, (path, label, gain) in enumerate(stems):
                vol = f'<adjust-volume amount="{gain}dB"/>' if gain else ""
                kids.append((0, clip(path, tc + s["src_frame"], 0, tl["frames"], f' lane="-{n+1}"', vol, name=label)))
        for at, kind, it in connected:
            if not s["start_frame"] <= at < s["start_frame"] + s["frames"]:
                continue
            off = tc + s["src_frame"] + (at - s["start_frame"])
            if kind == "g":
                zoom = ""
                if it["zoom"] > 1.001:
                    zoom = punch(it, j.cfg["width"], j.cfg["height"])
                kids.append((1, clip(media[it["clip"]]["path"], off, it["src_frame"], it["frames"], ' lane="1" srcEnable="video"', zoom + MUTE, name="angle " + it["clip"])))
            elif kind == "c":
                kids.append((1, clip(it["file"], off, 0, it["frames"], f' lane="{it["lane"]}"')))
            elif kind == "b":
                vol = "" if it["nat_db"] is None else f'<adjust-volume amount="{it["nat_db"]}dB"/>'
                if (mixed or it["nat_db"] is None) and media[it["clip"]]["audio"]:
                    vol = MUTE
                src = ' srcEnable="video"' if it["nat_db"] is None and media[it["clip"]]["kind"] == "video" else ""
                kids.append((1, clip(media[it["clip"]]["path"], off, it["src_frame"], it["frames"], f' lane="2"{src}', (punch(it, j.cfg["width"], j.cfg["height"]) if it.get("zoom", 1.0) > 1.001 else "") + vol)))
            else:
                kids.append((1, clip(it["file"], off, round(it.get("in", 0) * fps), round(it["dur"] * fps),
                                     f' lane="{it["lane"]}"', f'<adjust-volume amount="{-96 if mixed else it.get("gain_db", -18)}dB"/>')))
        markers = f'<marker start="{t(tc + s["src_frame"])}" duration="{t(1)}" value={quoteattr(s["id"] + " " + s["beat"])}/>'
        for g in tl["graphics"].get("titles", []):
            at = round(g["at"] * fps)
            if s["start_frame"] <= at < s["start_frame"] + s["frames"]:
                markers += (f'<marker start="{t(tc + s["src_frame"] + at - s["start_frame"])}" duration="{t(1)}" '
                            f'value={quoteattr("TITLE " + g.get("style", "") + ": " + g["text"])}/>')
        # DTD order inside a clip: adjustments, anchored items, then markers
        spine.append(clip(m["path"], s["start_frame"], s["src_frame"], s["frames"], extra,
                          (punch(s, j.cfg["width"], j.cfg["height"]) if s.get("zoom", 1.0) > 1.001 else "") +
                          (MUTE if (silent or mixed) and m["audio"] else "") + "".join(x for _, x in kids) + markers))
    title = quoteattr(j.dir.name + " crew cut")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE fcpxml>\n<fcpxml version="1.10">\n'
           f'<resources>{"".join(res)}</resources>\n<library><event name={title}><project name={title}>'
           f'<sequence format="r0" duration="{t(tl["frames"])}" tcStart="0s" tcFormat="NDF" audioLayout="stereo" audioRate="48k">'
           f'<spine>\n{chr(10).join(spine)}\n</spine></sequence></project></event></library>\n</fcpxml>\n')
    out = j.p("renders", "timeline.fcpxml")
    out.write_text(xml)
    grades = []
    for layer in ("segments", "angles", "broll"):
        for it in tl[layer]:
            if not media[it["clip"]].get("asset"):
                cube = polish.cube_for(j, it["clip"], polish.midpoint(it, fps))
                if cube:
                    grades.append({"start": it["start_frame"], "frames": it["frames"], "clip": it["clip"], "layer": layer, "cube": cube})
    save(outdir / "grades.json", grades)
    save(j.p("renders", "grades.json"), grades)
    stab, wanted = stabilize.plan(j)[0], []
    for layer in ("segments", "angles", "broll"):
        for it in tl[layer]:
            a0 = float(it["src_frame"] / fps)
            if any(e["clip"] == it["clip"] and e["in"] < a0 + float(it["frames"] / fps) and e["out"] > a0 for e in stab):
                wanted.append({"start": it["start_frame"], "frames": it["frames"], "clip": it["clip"], "layer": layer})
    save(outdir / "stabilize.json", wanted)
    save(j.p("renders", "stabilize.json"), wanted)
    write_text_files(j, tl, j.cfg["width"], j.cfg["height"])
    print(f"-> {out}\n-> renders/captions.srt\nTitles are written as markers (Resolve did not show them in testing); LUTs, ducking and loudness are not carried over.")


def cmd_multicam(a):
    """One image per synced angle of a segment, same moments left to right."""
    j = Job(a.job)
    tl = build(j)
    s = next((x for x in tl["segments"] if x["id"] == a.segment), None) or die(f"no segment {a.segment}")
    fps, media = Fraction(tl["fps"]), j.media()
    dur = float(s["frames"] / fps)
    for cid, start in [(s["clip"], float(s["src_frame"] / fps))] + list(s["angles"].items()):
        out = j.p("analysis", "multicam", f"{s['id']}_{cid}.jpg")
        sheet(media[cid]["path"], out, start, dur, a.count, cols=a.count)
        print(f"{cid} (from {start:.2f}s) -> {out}")
    if not s["angles"]:
        print("no other synced angle covers this segment")


def cmd_size(a):
    """Cheap job-size numbers for the model lead, so it never has to read transcripts to size a job."""
    j = Job(a.job)
    media = load(j.p("analysis", "media.json"), {})
    if not media:
        die("run ingest first")
    words = [w for cid in media for w in words_of(j, cid)]
    foot = load(j.p("analysis", "footage.json"), {})
    chars = j.p("analysis", "transcript.md").stat().st_size if j.p("analysis", "transcript.md").exists() else 0
    tl = load(j.p("plan", "timeline.json"), {})
    kinds = [m["kind"] for m in media.values()]
    print(json.dumps({
        "delivery": j.cfg["delivery"], "target_seconds": j.cfg.get("target_seconds"),
        "video_files": kinds.count("video"), "audio_files": kinds.count("audio"), "stills": kinds.count("still"),
        "video_minutes": round(sum(m["duration"] for m in media.values() if m["kind"] == "video") / 60, 1),
        "transcribed_words": len(words), "transcript_tokens_approx": chars // 4,
        "low_confidence_share": round(sum(w["p"] < 0.55 for w in words) / len(words), 3) if words else None,
        "mics": len(j.cfg.get("mics", {})), "synced_video_clips": sum(bool(v) for v in j.cfg.get("synced", {}).values()),
        "luts": len(j.cfg.get("luts", {})),
        "clipping_clips": [c for c, r in foot.items() if any(t["clipping"] for t in r.get("tracks", []))],
        "cut_segments": len(tl.get("segments", [])), "broll_items": len(tl.get("broll", [])), "angle_items": len(tl.get("angles", [])), "cards": len(tl.get("graphics", {}).get("cards", [])),
        "plan_errors": len(tl.get("errors", [])),
    }, indent=1))


def cmd_doctor(a):
    exe = ffmpeg_bin()
    have = subprocess.run([exe, "-hide_banner", "-filters"], capture_output=True, text=True).stdout
    print("ffmpeg :", exe)
    missing = [f for f in ("ass", "drawtext", "lut3d", "loudnorm", "sidechaincompress", "ebur128", "scdet") if not re.search(rf"\b{f}\b", have)]
    print("filters:", "OK" if not missing else "MISSING " + ", ".join(missing))
    for mod in ("faster_whisper", "numpy"):
        try:
            __import__(mod)
            print(f"{mod:7}: OK")
        except ImportError:
            print(f"{mod:7}: MISSING (needed for {'transcribe' if mod != 'numpy' else 'sync'})")
    cfg = load(ROOT / "config.json", {})
    print("model  :", cfg.get("whisper_model", "base.en"), "cache:", cfg.get("whisper_cache", "(default)"))


def main():
    ap = argparse.ArgumentParser(prog="crew")
    sub = ap.add_subparsers(dest="cmd", required=True)
    def cmd(name, fn, job=True):
        p = sub.add_parser(name)
        p.set_defaults(fn=fn)
        if job:
            p.add_argument("job")
        return p
    cmd("doctor", cmd_doctor, False)
    p = cmd("init", cmd_init); p.add_argument("footage", nargs="+"); p.add_argument("--delivery", choices=TARGETS, default="youtube"); p.add_argument("--style"); p.add_argument("--series")
    cmd("brands", cmd_brands, False)
    p = cmd("flashes", cmd_flashes, False); p.add_argument("video"); p.add_argument("--shortest", type=float, default=0.5)
    p = cmd("cleanjob", cmd_cleanjob); p.add_argument("new")
    p = cmd("reelplan", cmd_reelplan); p.add_argument("ranges")
    cmd("reels", cmd_reels)
    cmd("ingest", cmd_ingest)
    p = cmd("transcribe", cmd_transcribe); p.add_argument("--clips", nargs="*"); p.add_argument("--track", type=int, default=0)
    p.add_argument("--model"); p.add_argument("--language", default="en"); p.add_argument("--force", action="store_true"); p.add_argument("--allow-download", action="store_true")
    cmd("pack", cmd_pack)
    p = cmd("analyze", cmd_analyze); p.add_argument("--clips", nargs="*"); p.add_argument("--every", type=float, default=20)
    p = cmd("frames", cmd_frames); p.add_argument("clip"); p.add_argument("start", type=float); p.add_argument("end", type=float); p.add_argument("--count", type=int, default=10)
    p = cmd("sync", cmd_sync); p.add_argument("--videos", nargs="*"); p.add_argument("--others", nargs="*"); p.add_argument("--verbose", action="store_true")
    p = cmd("channels", cmd_channels); p.add_argument("--clips", nargs="*")
    p = cmd("multicam", cmd_multicam); p.add_argument("segment"); p.add_argument("--count", type=int, default=4)
    cmd("build", cmd_build)
    p = cmd("render", cmd_render); p.add_argument("--final", action="store_true")
    p = cmd("qc", cmd_qc); p.add_argument("--final", action="store_true")
    p = cmd("smooth", cmd_smooth); p.add_argument("--final", action="store_true")
    p = cmd("pauses", cmd_pauses); p.add_argument("--min", type=float, default=0.45)
    cmd("continuity", cmd_continuity)
    p = cmd("shake", cmd_shake); p.add_argument("--clip"); p.add_argument("--start", type=float); p.add_argument("--end", type=float)
    p.add_argument("--judge", action="store_true")
    p = cmd("color", cmd_color); p.add_argument("--only")
    p = cmd("captions", cmd_captions); p.add_argument("--force", action="store_true")
    cmd("audit", cmd_audit)
    cmd("export", cmd_export)
    cmd("size", cmd_size)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
