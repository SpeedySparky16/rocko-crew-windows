#!/usr/bin/env python3
"""Install Rocko from this folder (Mac or Windows). The folder stays where it is and holds all notes.
  python3 install.py                  (Windows: py install.py)
  --python P   use a Python that already has the packages     --ffmpeg F   use this ffmpeg
  --claude-dir D  install somewhere other than ~/.claude      --no-plugin  skip registering the team plugin
  --no-build   skip building the add-on tools (npm install, extra pip packages, browser)
  --no-addon-skills   do not install the add-on skills globally (Rocko still reads them from addons/)
Anything already installed under the same names is moved to <claude dir>/rocko-backups/ first."""
import argparse, json, os, shutil, subprocess, sys, time, venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NEEDS = ["numpy", "faster-whisper", "imageio-ffmpeg", "pillow"]
# free tools the add-ons use; each is tried on its own so one failure does not stop the rest
EXTRAS = ["auto-editor", "scenedetect[opencv]", "markitdown[pdf,docx,pptx,xlsx]", "yt-dlp", "silero-vad",
          "mediapipe", "opencv-python", "whisperx"]
PAID = {"style-sampling", "reverse-any-video"}      # need a paid HyperFrames plan: never installed
WIN = os.name == "nt"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--claude-dir", default=str(Path.home() / ".claude"))
    ap.add_argument("--python")
    ap.add_argument("--ffmpeg")
    ap.add_argument("--no-plugin", action="store_true")
    ap.add_argument("--no-build", action="store_true")
    ap.add_argument("--no-addon-skills", action="store_true")
    a = ap.parse_args()
    if sys.version_info < (3, 10):
        sys.exit("Python 3.10 or newer is needed")
    claude = Path(a.claude_dir).expanduser().resolve()
    backup = claude / "rocko-backups" / time.strftime("%Y%m%d-%H%M%S")

    python = a.python
    if not python:
        env = ROOT / ".venv"
        python = str(env / ("Scripts/python.exe" if WIN else "bin/python"))
        if not Path(python).exists():
            print("Creating", env)
            venv.create(env, with_pip=True)
        print("Installing", ", ".join(NEEDS), "(downloads from PyPI)")
        subprocess.run([python, "-m", "pip", "install", "--upgrade", *NEEDS], check=True)
    if not a.python:
        print("Downloading the speech model (base.en, about 150 MB)")
        subprocess.run([python, "-c", "import sys;from faster_whisper import WhisperModel;"
                        "WhisperModel('base.en',device='cpu',compute_type='int8',download_root=sys.argv[1])",
                        str(ROOT / ".venv" / "models")], check=False)
    full = Path("/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg")
    ffmpeg = a.ffmpeg or (str(full) if full.exists() else subprocess.run(
        [python, "-c", "import imageio_ffmpeg;print(imageio_ffmpeg.get_ffmpeg_exe())"],
        capture_output=True, text=True, check=True).stdout.strip())
    (ROOT / "config.json").write_text(json.dumps(
        {"python": python, "ffmpeg": ffmpeg, "whisper_model": "base.en", "whisper_cache": str(ROOT / ".venv" / "models")},
        indent=1), encoding="utf-8")

    sh = ROOT / "crew"
    sh.write_bytes(f'#!/bin/sh\nHERE=$(cd "$(dirname "$0")" && pwd)\nPYTHONUTF8=1 exec "{Path(python).as_posix()}" "$HERE/crew.py" "$@"\n'.encode())
    sh.chmod(0o755)
    (ROOT / "crew.cmd").write_bytes(f'@echo off\r\nset PYTHONUTF8=1\r\n"{python}" "%~dp0crew.py" %*\r\n'.encode())
    here, bin_dir = ROOT.as_posix(), Path(python).parent.as_posix()
    if WIN:                                   # Git Bash form of a Windows path for PATH
        bin_dir = "/" + bin_dir[0].lower() + bin_dir[2:]
    env_text = (f'# Source before using any add-on\nexport DO_NOT_TRACK=1 HYPERFRAMES_NO_TELEMETRY=1 HYPERFRAMES_SKIP_SKILLS=1 '
                f'HYPERFRAMES_NO_UPDATE_CHECK=1 HYPERFRAMES_NO_AUTO_INSTALL=1\nexport MEDIA_PY="{Path(python).as_posix()}"\n'
                f'export PATH="{bin_dir}:$PATH"\nexport HYPERFRAMES_CLI_ENTRY="{here}/tools/node/node_modules/hyperframes/bin/hyperframes.mjs"\n')
    if full.exists():
        env_text += 'export PATH="/opt/homebrew/opt/ffmpeg-full/bin:$PATH"\n'
    (ROOT / "addons").mkdir(exist_ok=True)
    (ROOT / "addons" / "env.sh").write_text(env_text, encoding="utf-8", newline="\n")

    def fill(text):
        return text.replace("{{PYTHON}}", Path(python).as_posix()).replace("{{ROCKO}}", here).replace("{{CLAUDE}}", claude.as_posix())

    def move_old(p):
        if p.exists() or p.is_symlink():
            dest = backup / p.parent.name / p.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(p), str(dest))

    def copy_filled(src, dest):
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            dest.write_text(fill(src.read_text(encoding="utf-8")), encoding="utf-8")
        except UnicodeDecodeError:
            shutil.copy(src, dest)

    skills = sorted(p for p in (ROOT / "claude" / "skills").iterdir() if p.is_dir())
    for s in skills:
        dest = claude / "skills" / s.name
        move_old(dest)
        for f in s.rglob("*"):
            if f.is_file() and not f.name.startswith("._"):
                copy_filled(f, dest / f.relative_to(s))
    # the HyperFrames skills (video from HTML, CLI, ready-made blocks, media) are installed globally too
    for name in ("hyperframes", "hyperframes-cli", "hyperframes-registry", "media-use"):
        s = ROOT / "addons" / "hyperframes" / name
        if (s / "SKILL.md").exists():
            move_old(claude / "skills" / name)
            for f in s.rglob("*"):
                if f.is_file() and not f.name.startswith("._"):
                    copy_filled(f, claude / "skills" / name / f.relative_to(s))
            skills.append(s)
    agents = sorted((ROOT / "claude" / "agents").glob("*.md"))     # edit crew (ec-*) and legal team (legal-*)
    for f in agents:
        move_old(claude / "agents" / f.name)
        copy_filled(f, claude / "agents" / f.name)
        if f.name.startswith("ec-"):
            copy_filled(f, claude / "skills" / "edit-crew" / "agents-copy" / f.name)

    # every add-on skill (content, three.js, ui-ux, ghost-editor, last30days ...) is installed globally too
    addon_skills = []
    if not a.no_addon_skills:
        have = {s.name for s in skills}
        top = []
        for f in sorted((ROOT / "addons").rglob("SKILL.md")):
            d = f.parent
            if "node_modules" in d.parts or "reference" in d.parts or "_incoming" in d.parts or d.name in PAID or d.name in have:
                continue
            if any(t in d.parents for t in top):         # a skill's own sub-skill: the parent covers it
                continue
            top.append(d)
        for d in top:
            move_old(claude / "skills" / d.name)
            for f in d.rglob("*"):
                if f.is_file() and not f.name.startswith("._") and "node_modules" not in f.parts:
                    copy_filled(f, claude / "skills" / d.name / f.relative_to(d))
            addon_skills.append(d.name)
        print(f"Installed {len(addon_skills)} add-on skills")

    if not a.no_build:                                  # build the tools the add-ons run on
        node = ROOT / "tools" / "node"
        npm = shutil.which("npm")
        if npm and (node / "package.json").exists():
            print("Installing HyperFrames and Playwright (npm install in tools/node)")
            subprocess.run([npm, "install", "--no-fund", "--no-audit"], cwd=node, shell=WIN, check=False)
            npx = shutil.which("npx")
            if npx:
                subprocess.run([npx, "playwright", "install", "chromium"], cwd=node, shell=WIN, check=False)
        else:
            print("Node.js not found: install it from nodejs.org, then run  npm install  in tools/node (video rebuilds need it)")
        for pkg in EXTRAS:
            print("Installing", pkg)
            r = subprocess.run([python, "-m", "pip", "install", pkg], capture_output=True, text=True)
            if r.returncode:
                print("  skipped", pkg, "(" + (r.stderr.strip().splitlines() or ["failed"])[-1][:120] + ")")

    if sys.platform == "darwin" and (ROOT / "styles" / "card.swift").exists():
        if shutil.which("swiftc"):
            (ROOT / "bin").mkdir(exist_ok=True)
            subprocess.run(["swiftc", "-O", str(ROOT / "styles" / "card.swift"), "-o", str(ROOT / "bin" / "card")], check=True)
        else:
            print("Install Apple's command line tools (xcode-select --install) for name cards.")

    cli = shutil.which("claude")
    steps = [["plugin", "marketplace", "add", str(ROOT / "plugin")], ["plugin", "install", "rocko-team@rocko-team"]]
    if cli and not a.no_plugin:
        for s in steps:
            subprocess.run([cli, *s])
    elif not a.no_plugin:
        print("\nAdd Rocko's team yourself:")
        for s in steps:
            print("  claude " + " ".join(f'"{x}"' if " " in x else x for x in s))

    print(f"\nInstalled {len(skills)} skills (+{len(addon_skills)} add-on skills) and {len(agents)} agents (editing crew and legal team) into {claude}")
    subprocess.run([python, str(ROOT / "check.py"), "--claude-dir", str(claude)])
    print("\nStart a new Claude Code session and type /rocko")


if __name__ == "__main__":
    main()
