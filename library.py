#!/usr/bin/env python3
"""Rebuild LIBRARY.md (every brand, series, design and style in one file) from the brand folders."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def build():
    out = ["# Brand library", "",
           "Everything known about each brand, its series, designs and styles. Rebuilt from `brands/` and `styles/` by",
           "`python3 library.py`. Add or change notes in those files (or just tell Rocko), not here.",
           "Brands never mix.", ""]
    brands = sorted(d for d in (HERE / "brands").iterdir() if d.is_dir() and not d.name.startswith("_"))
    out += ["| Brand | Series | Machine style |", "|---|---|---|"]
    for d in brands:
        series = ", ".join(sorted(p.stem for p in (d / "series").glob("*.md"))) or "none yet"
        style = f"styles/{d.name}.json" if (HERE / "styles" / f"{d.name}.json").exists() else "not set up"
        out.append(f"| {d.name} | {series} | {style} |")
    for d in brands:
        out += ["", "---", "", (d / "BRAND.md").read_text(encoding="utf-8").strip()]
        for p in sorted((d / "series").glob("*.md")):
            out += ["", p.read_text(encoding="utf-8").strip()]
        style = HERE / "styles" / f"{d.name}.json"
        if style.exists():
            data = json.loads(style.read_text(encoding="utf-8"))
            if data.get("colors"):
                out += ["", "### Style colors", ", ".join(f"{k} {v}" for k, v in data["colors"].items())]
            if data.get("reels"):
                out += ["", "### Reel settings", ", ".join(f"{k}: {v}" for k, v in data["reels"].items())]
    (HERE / "LIBRARY.md").write_text("\n".join(out) + "\n", encoding="utf-8")


if __name__ == "__main__":
    build()
    print(HERE / "LIBRARY.md")
