#!/usr/bin/env python3
"""Read-only check of a packaged Rocko install."""
import argparse, json, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ap = argparse.ArgumentParser()
ap.add_argument("--claude-dir", default=str(Path.home() / ".claude"))
claude = Path(ap.parse_args().claude_dir)
bad = 0


def line(ok, what):
    global bad
    bad += not ok
    print("PASS " if ok else "FAIL ", what)


cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8")) if (ROOT / "config.json").exists() else {}
line(bool(cfg), "config.json written (run install.py)")
for name in sorted(p.name for p in (ROOT / "claude" / "skills").iterdir()):
    f = claude / "skills" / name / "SKILL.md"
    line(f.exists() and "{{ROCKO}}" not in f.read_text(encoding="utf-8"), f"skill {name}")
for name in ("hyperframes", "hyperframes-cli", "hyperframes-registry", "media-use"):
    if (ROOT / "addons" / "hyperframes" / name / "SKILL.md").exists():
        line((claude / "skills" / name / "SKILL.md").exists(), f"skill {name}")
n = sum(1 for f in (ROOT / "addons").rglob("SKILL.md") if (claude / "skills" / f.parent.name / "SKILL.md").exists())
line(n > 0 or not (ROOT / "addons").exists(), f"{n} add-on skills installed globally")
nm = ROOT / "tools" / "node" / "node_modules" / "hyperframes"
line(nm.exists(), "HyperFrames built (tools/node npm install)")
for f in sorted((ROOT / "claude" / "agents").glob("*.md")):
    if not (claude / "agents" / f.name).exists():
        line(False, f"agent {f.stem}")
missing = []
for style in (ROOT / "styles").glob("*.json"):
    data = json.loads(style.read_text(encoding="utf-8").replace("{{ROCKO}}", ROOT.as_posix()))
    for person in data.get("people", {}).values():
        for key in ("bolt", "bolt_intro", "bolt_mask"):
            if key in person and not Path(person[key]).exists():
                missing.append(f"{style.stem}: {person[key]}")
        if "lower_third" in person:
            for shape in ("wide", "vertical"):
                if not (ROOT / "lower_thirds" / f"{person['lower_third']}_{shape}.mov").exists():
                    missing.append(f"{style.stem}: {person['lower_third']}_{shape}.mov")
line(not missing, "lower third files present " + "; ".join(missing[:3]))
if cfg:
    for args in (["brands"], ["doctor"]):
        r = subprocess.run([cfg["python"], str(ROOT / "crew.py"), *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
        print(r.stdout.strip())
        line(r.returncode == 0, "crew " + args[0])
print(f"\n{bad} problem(s)")
sys.exit(1 if bad else 0)
