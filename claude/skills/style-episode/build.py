#!/usr/bin/env python3
"""Build a HyperFrames project for one episode in one of our style kits.

                         [--voice take.wav | --voice take.wav --words words.json]

EPISODE.json: {"title", "kit", "brand" (optional), "example": true when the data is invented, "beats": [...]}.
Each beat has a "type" (a component file in kits/<kit>/components/), "say" (the narration line) and the fields its
component uses (see the kit's example.json). One beat = one scene. A kit may hold kit.css / kit.js: shared style and
helpers every component pulls in with {{{kitcss}}} / {{{kitjs}}}.

Timing: with --voice scene changes follow the words they says (WhisperX via rebuild-video's
words.py, or --words from it) and the voice plays under the video. Without a voice every scene gets a placeholder
length from its word count, the video is silent, and a "PLACEHOLDER TIMING" tag is drawn on screen.

Brand: --brand <name> reads EditCrew/styles/<name>.json: its colours replace the kit's accent colours and its logo
goes on the end card. One brand per video; nothing from another brand is ever loaded. No brand = the kit's own look.
Offline: fonts are OFL files from this Mac (copied with their licence), GSAP and three.js are vendored into lib/.
"""
import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from difflib import SequenceMatcher
from pathlib import Path

HERE = Path(__file__).resolve().parent
EC = HERE.parents[2]
REBUILD = EC / ".claude" / "skills" / "rebuild-video" / "scripts"
sys.path.insert(0, str(REBUILD))
import fonts  # noqa: E402
from vidlib import FFMPEG, probe, run  # noqa: E402

KITS = HERE / "kits"
GSAP = sorted((EC / "tools" / "node" / "node_modules" / "hyperframes" / "dist" / "vendor" / "npm").glob("gsap@*"))
THREE = EC / "tools" / "remotion" / "node_modules" / "three"
W, H, FPS = 1920, 1080, 30
WORDS_PER_S = 2.6             # placeholder pace, about 156 words a minute
LEAD, TAIL = 0.25, 1.2        # a scene starts this long before its first word; the video ends this long after the last


# ---- tiny template engine: {{x}} escaped, {{{x}}} raw, {{#list}}..{{/list}}, {{^x}}..{{/x}} --------------------
TOKEN = re.compile(r"{{{\s*(?P<raw>[\w.]+)\s*}}}|{{\s*(?P<kind>[#^/]?)\s*(?P<key>[\w.]+)\s*}}")


def lookup(stack, key):
    if key == ".":
        return stack[-1]
    for ctx in reversed(stack):
        cur, ok = ctx, True
        for part in key.split("."):
            if isinstance(cur, dict) and part in cur:
                cur = cur[part]
            else:
                ok = False
                break
        if ok:
            return cur
    return None


def render(tpl, stack):
    out, pos = [], 0
    while True:
        m = TOKEN.search(tpl, pos)
        if not m:
            out.append(tpl[pos:])
            return "".join(out)
        out.append(tpl[pos:m.start()])
        if m.group("raw"):
            v = lookup(stack, m.group("raw"))
            out.append("" if v is None else str(v))
            pos = m.end()
            continue
        kind, key = m.group("kind"), m.group("key")
        if kind == "/":
            raise ValueError(f"template: stray {{{{/{key}}}}}")
        if not kind:
            v = lookup(stack, key)
            out.append(html.escape("" if v is None else str(v)))
            pos = m.end()
            continue
        close = re.compile(r"{{\s*([#^/])\s*" + re.escape(key) + r"\s*}}")
        depth, j = 1, m.end()
        while depth:
            n = close.search(tpl, j)
            if not n:
                raise ValueError(f"template: {{{{{kind}{key}}}}} is never closed")
            depth += 1 if n.group(1) in "#^" else -1
            j = n.end()
        inner, v = tpl[m.end():n.start()], lookup(stack, key)
        if kind == "#":
            if isinstance(v, list):
                out.extend(render(inner, stack + [item]) for item in v)
            elif v:
                out.append(render(inner, stack + [v] if isinstance(v, dict) else stack))
        elif not v:
            out.append(render(inner, stack))
        pos = j


# ---- timing ------------------------------------------------------------------------------------------------------
NUMBERS = {w: str(i) for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen "
                                            "fourteen fifteen sixteen seventeen eighteen nineteen twenty".split())}


def tokens(text):
    return [NUMBERS.get(t, t) for t in re.findall(r"[a-z0-9]+", text.lower().replace("%", " percent").replace("'", ""))]


def placeholder_timing(beats, kit):
    out, t = [], 0.0
    for b in beats:
        need = len(tokens(b.get("say", ""))) / WORDS_PER_S + 0.9
        dur = round(max(kit["min"].get(b["type"], 3.0), need), 1)
        out.append({"start": round(t, 3), "dur": dur})
        t += dur
    return out, []


def voice_timing(beats, words, kit):
    """Scene starts follow where each beat's words are spoken (script and transcript matched word by word)."""
    script, owner = [], []
    for k, b in enumerate(beats):
        for tok in tokens(b.get("say", "")):
            script.append(tok)
            owner.append(k)
    heard = [(tok, w) for w in words for tok in tokens(w["text"])]
    sm = SequenceMatcher(None, script, [h[0] for h in heard], autojunk=False)
    first, last = [None] * len(beats), [None] * len(beats)
    for blk in sm.get_matching_blocks():
        for i in range(blk.size):
            k, w = owner[blk.a + i], heard[blk.b + i][1]
            first[k] = w["start"] if first[k] is None else min(first[k], w["start"])
            last[k] = w["end"] if last[k] is None else max(last[k], w["end"])
    warnings = [f"beat {k + 1} ({beats[k]['type']}): none of its words were heard; its start is estimated"
                for k in range(len(beats)) if first[k] is None]
    known = [(k, first[k]) for k in range(len(beats)) if first[k] is not None]
    if not known:
        sys.exit("the voice and the script share no words: is this the right recording?")
    for k in range(len(beats)):                    # fill unheard beats between their heard neighbours
        if first[k] is None:
            before = [(i, t) for i, t in known if i < k]
            after = [(i, t) for i, t in known if i > k]
            if before and after:
                (i0, t0), (i1, t1) = before[-1], after[0]
                first[k] = t0 + (t1 - t0) * (k - i0) / (i1 - i0)
            elif before:
                first[k] = (last[before[-1][0]] or before[-1][1]) + 0.5 * (k - before[-1][0])
            else:
                first[k] = max(0.0, after[0][1] - 1.5 * (after[0][0] - k))
    starts = [0.0]
    for k in range(1, len(beats)):
        starts.append(max(first[k] - LEAD, starts[-1] + 1.0))
    end_speech = max(t for t in last if t is not None)
    end = max(end_speech + TAIL, starts[-1] + kit["min"].get(beats[-1]["type"], 3.0))
    ends = starts[1:] + [end]
    return [{"start": round(s, 3), "dur": round(e - s, 3)} for s, e in zip(starts, ends)], warnings


# ---- brand -------------------------------------------------------------------------------------------------------
def load_brand(name, kit, no_logo, project):
    path = EC / "styles" / f"{name}.json"
    if not path.exists():
        have = ", ".join(sorted(p.stem for p in (EC / "styles").glob("*.json")))
        sys.exit(f"no style file for brand '{name}' ({path}); brands with one: {have}. Ask the owner before inventing a look.")
    data = json.loads(path.read_text(encoding="utf-8"))
    colours = [v for k, v in data.get("colors", {}).items() if k not in ("card", "bg", "background", "ink", "text")]
    accents = {role: colours[i % len(colours)] for i, role in enumerate(kit["brand_roles"])} if colours else {}
    logo = None
    if not no_logo:
        logos = data.get("logos", {})
        order = ["white", "text_white"] if kit["logo_on"] == "dark" else ["black"]
        pick = next((logos[k] for k in order if k in logos), None) or next(iter(logos.values()), None)
        if pick:
            src = Path(pick)
            if not src.exists():
                sys.exit(f"brand logo not found: {src} (drive unplugged?). Plug it in or build with --no-logo.")
            dest = project / "assets" / "brand" / ("logo" + src.suffix.lower())
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest)
            logo = str(dest.relative_to(project))
    return {"name": data.get("name", name), "slug": name, "accents": accents, "logo": logo}


# ---- project -----------------------------------------------------------------------------------------------------
def decorate(beat):
    """Template helpers: 1-based index and first/last flags on list items, words of the title, highlighted text."""
    b = dict(beat)
    for key, val in beat.items():
        if isinstance(val, list) and val and all(isinstance(x, dict) for x in val):
            b[key] = [{**x, "i": i + 1, "i0": i, "first": i == 0, "last": i == len(val) - 1, "n": len(val)} for i, x in enumerate(val)]
    if isinstance(beat.get("title"), str):
        b["title_words"] = [{"w": w, "i": i + 1} for i, w in enumerate(beat["title"].split())]
    if isinstance(beat.get("text"), str):
        text, hl = html.escape(beat["text"]), beat.get("highlight")
        if hl and html.escape(hl) in text:
            text = text.replace(html.escape(hl), f'<span class="hl">{html.escape(hl)}</span>', 1)
        b["text_html"] = text
    return b


def vendor(project, kit):
    lib = project / "lib"
    lib.mkdir(parents=True, exist_ok=True)
    if not GSAP:
        sys.exit("GSAP not found in the local HyperFrames package (tools/node)")
    shutil.copy2(GSAP[-1] / "dist" / "gsap.min.js", lib / "gsap.min.js")
    notice = (f"gsap.min.js: {GSAP[-1].name} from the local HyperFrames npm package (tools/node); GreenSock standard "
              "no-charge licence, https://gsap.com/standard-license\n")
    if kit.get("three"):
        if not (THREE / "build" / "three.module.js").exists():
            sys.exit(f"three.js not found at {THREE}")
        t = lib / "three"
        (t / "addons").mkdir(parents=True, exist_ok=True)
        for f in ("three.module.js", "three.core.js"):
            shutil.copy2(THREE / "build" / f, t / f)
        shutil.copy2(THREE / "LICENSE", t / "LICENSE")
        for rel in kit.get("three_addons", []):
            dest = t / "addons" / rel
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(THREE / "examples" / "jsm" / rel, dest)
        version = json.loads((THREE / "package.json").read_text(encoding="utf-8"))["version"]
        notice += f"three/: three.js {version} (MIT, see three/LICENSE), copied from tools/remotion/node_modules/three\n"
    (lib / "NOTICE.txt").write_text(notice, encoding="utf-8")


def index_html(ep, kit_name, kit, palette_css, font_css, hosts, D, placeholder, voice, scene3d):
    three_head = ""
    if kit.get("three"):
        three_head = ('    <script type="importmap">{ "imports": { "three": "./lib/three/three.module.js", '
                      '"three/addons/": "./lib/three/addons/" } }</script>\n')
    gl = ('      <canvas id="gl" width="1920" height="1080" data-layout-ignore></canvas>\n' if kit.get("three") else "")
    tag = (f'      <div id="timing-tag" class="clip" data-start="0" data-duration="{D}" data-track-index="9" '
           'data-layout-ignore>PLACEHOLDER TIMING · NO VOICE YET</div>\n' if placeholder else "")
    audio = (f'      <audio id="voice" class="clip" src="assets/voice.wav" data-start="0" data-track-index="10" '
             'data-volume="1"></audio>\n' if voice else "")
    tail = ""
    if kit.get("three"):
        tail = ('    <script type="application/json" id="scene3d-data">' + json.dumps(scene3d).replace("</", "<\\/") + "</script>\n"
                "    <script>\n"
                "      window.__hf = window.__hf || {};\n"
                "      window.__hf.buildReady = window.__hf.buildReady || {};\n"
                "      window.__hf.buildReady.scene3d = new Promise(function (resolve, reject) {\n"
                "        window.__scene3dReady = { resolve: resolve, reject: reject };\n"
                "      });\n"
                "      window.addEventListener(\"error\", function (e) { window.__scene3dReady.reject(e.error || new Error(e.message)); });\n"
                "    </script>\n"
                '    <script type="module" src="assets/scene3d.js"></script>\n')
    return f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width={W}, height={H}" />
    <!-- {html.escape(ep['title'])}: style-episode kit "{kit_name}". Edit copy in compositions/, timing in timing.json (rebuild to apply). -->
    <script src="lib/gsap.min.js"></script>
{three_head}    <style>
{font_css}
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: {W}px; height: {H}px; overflow: hidden; }}
      #root {{ position: relative; width: 100%; height: 100%; {palette_css} background: var(--bg); }}
      #gl {{ position: absolute; left: 0; top: 0; width: {W}px; height: {H}px; display: block; z-index: 0; }}
      #timing-tag {{ position: absolute; right: 40px; top: 24px; z-index: 50; padding: 10px 18px; border-radius: 8px;
        background: rgba(255, 196, 0, 0.92); color: #111; font-family: "ec-body", sans-serif; font-weight: 700; font-size: 22px;
        letter-spacing: 1px; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{D}" data-fps="{FPS}" data-width="{W}" data-height="{H}">
{gl}{chr(10).join(hosts)}
{tag}{audio}    </div>
    <script>
      window.__timelines = window.__timelines || {{}};
      const tl = gsap.timeline({{ paused: true }});
      tl.set({{}}, {{}}, {D});
      window.__timelines["main"] = tl;
    </script>
{tail}  </body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episode")
    ap.add_argument("--out", required=True, help="new project folder (must not exist or be empty)")
    ap.add_argument("--kit", help="overrides the episode's kit")
    ap.add_argument("--brand", help="brand style file name in EditCrew/styles (one brand only)")
    ap.add_argument("--no-logo", action="store_true")
    ap.add_argument("--voice", help="the owner's recorded narration (any audio or video file)")
    ap.add_argument("--words", help="words.json for --voice (default: run WhisperX now)")
    a = ap.parse_args()

    ep_path = Path(a.episode).resolve()
    ep = json.loads(ep_path.read_text(encoding="utf-8"))
    kit_name = a.kit or ep.get("kit")
    kits = sorted(p.name for p in KITS.iterdir() if (p / "kit.json").exists())
    if kit_name not in kits:
        sys.exit(f"unknown kit '{kit_name}'; kits: {', '.join(kits)}")
    kit_dir = KITS / kit_name
    kit = json.loads((kit_dir / "kit.json").read_text(encoding="utf-8"))
    brand_name = a.brand or ep.get("brand")
    if a.brand and ep.get("brand") and a.brand != ep["brand"]:
        sys.exit(f"--brand {a.brand} differs from the episode's brand {ep['brand']}: one brand per video")
    if a.words and not a.voice:
        sys.exit("--words belongs to --voice")
    out = Path(a.out).resolve()
    if out.exists() and any(out.iterdir()):
        sys.exit(f"{out} is not empty: choose a new folder")
    beats = ep["beats"]
    missing = sorted({b["type"] for b in beats if not (kit_dir / "components" / f"{b['type']}.html").exists()})
    if missing:
        have = ", ".join(sorted(p.stem for p in (kit_dir / "components").glob("*.html")))
        sys.exit(f"kit {kit_name} has no component for: {', '.join(missing)} (it has {have})")

    for d in ("compositions", "assets", "renders"):
        (out / d).mkdir(parents=True, exist_ok=True)
    brand = load_brand(brand_name, kit, a.no_logo, out) if brand_name else None
    palette = {**kit["palette"], **(brand["accents"] if brand else {})}
    palette_css = " ".join(f"--{k}: {v};" for k, v in palette.items())
    font_css = fonts.install(kit["fonts"], out)
    font_css = "\n".join("      " + line for line in font_css.splitlines())
    vendor(out, kit)

    voice = None
    if a.voice:
        voice = str(Path(a.voice).resolve())
        if a.words:
            wj = json.loads(Path(a.words).read_text(encoding="utf-8"))
        else:
            wpath = out / "words.json"
            subprocess.run([sys.executable, str(REBUILD / "words.py"), voice, "--out", str(wpath)], check=True)
            wj = json.loads(wpath.read_text(encoding="utf-8"))
        timing, warnings = voice_timing(beats, wj["words"], kit)
        run([FFMPEG, "-v", "error", "-nostdin", "-i", voice, "-map", "0:a:0", "-ar", "48000", "-c:a", "pcm_s16le",
             out / "assets" / "voice.wav"])
        vdur = probe(out / "assets" / "voice.wav")["duration"]
        if timing[-1]["start"] + timing[-1]["dur"] < vdur:
            timing[-1]["dur"] = round(vdur - timing[-1]["start"] + 0.3, 3)
    else:
        timing, warnings = placeholder_timing(beats, kit)
    D = round(timing[-1]["start"] + timing[-1]["dur"], 3)
    for k, (b, t) in enumerate(zip(beats, timing)):
        need = kit["min"].get(b["type"], 3.0)
        if voice and t["dur"] < need - 0.05:
            warnings.append(f"scene b{k + 1:02d} ({b['type']}) is {t['dur']:.1f} s, under the kit's {need:.1f} s: its animation "
                            "will be cut short; leave a pause in the recording or say more there")

    shared = {k: (kit_dir / f"kit.{k}").read_text(encoding="utf-8") if (kit_dir / f"kit.{k}").exists() else "" for k in ("css", "js")}
    hosts, scene3d_beats = [], []
    for k, (b, t) in enumerate(zip(beats, timing)):
        sid = f"b{k + 1:02d}"
        ctx = {**decorate(b), "sid": sid, "index": k + 1, "total": len(beats), "dur": t["dur"],
               "out": round(max(t["dur"] - 0.45, 0.6), 3), "W": W, "H": H, "fontface": font_css, "palette": palette_css,
               "example": bool(ep.get("example")), "logo": brand["logo"] if brand else "", "episode_title": ep["title"],
               "json": json.dumps(b).replace("</", "<\\/"), "kitcss": shared["css"], "kitjs": shared["js"]}
        tpl = (kit_dir / "components" / f"{b['type']}.html").read_text(encoding="utf-8")
        (out / "compositions" / f"{sid}.html").write_text(render(tpl, [ctx]), encoding="utf-8")
        hosts.append(f'      <div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" '
                     f'data-start="{t["start"]}" data-duration="{t["dur"]}" data-track-index="1" data-track-kind="graphics" '
                     f'data-width="{W}" data-height="{H}" style="z-index: 2"></div>')
        scene3d_beats.append({**b, "start": t["start"], "dur": t["dur"]})

    scene3d = None
    if kit.get("three"):
        shutil.copy2(kit_dir / "scene3d.js", out / "assets" / "scene3d.js")
        scene3d = {"duration": D, "palette": palette, "example": bool(ep.get("example")), "beats": scene3d_beats}
    (out / "index.html").write_text(index_html(ep, kit_name, kit, palette_css, font_css, hosts, D, voice is None, voice, scene3d),
                                    encoding="utf-8")
    shutil.copy2(ep_path, out / "episode.json")
    (out / "timing.json").write_text(json.dumps({
        "mode": "voice" if voice else "placeholder (no voice yet: lengths from word count, silent video)",
        "voice": voice, "duration": D, "warnings": warnings,
        "scenes": [{"scene": f"b{k + 1:02d}", "type": b["type"], **t, "say": b.get("say", "")} for k, (b, t) in enumerate(zip(beats, timing))],
    }, indent=1) + "\n", encoding="utf-8")
    name = re.sub(r"[^a-z0-9]+", "-", ep["title"].lower()).strip("-")[:40] or "episode"
    (out / "render.sh").write_text(
        "#!/bin/sh\n# Local render only.\nset -e\n" f'cd "$(dirname "$0")"\n. "{EC}/addons/env.sh"\n'
        f'hyperframes render . --fps {FPS} --quality high -o "${{1:-renders/{name}.mp4}}"\n', encoding="utf-8")
    (out / "render.sh").chmod(0o755)

    print(f"project {out}\n  kit {kit_name}, brand {brand['name'] if brand else 'none (kit look)'}, {len(beats)} scenes, {D:.2f} s")
    print(f"  timing: {'voice ' + voice if voice else 'PLACEHOLDER (no voice yet)'}")
    for k, (b, t) in enumerate(zip(beats, timing)):
        print(f"    b{k + 1:02d} {b['type']:<9} {t['start']:6.2f} s  +{t['dur']:5.2f} s  {b.get('say', '')[:60]}")
    for w in warnings:
        print(f"  WARNING {w}")
    print("next: hyperframes check, ./render.sh, then look at frames (rebuild-video frames.py --every 1)")


if __name__ == "__main__":
    main()
