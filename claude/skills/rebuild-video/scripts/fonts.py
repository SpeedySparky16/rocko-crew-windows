"""Copy free fonts from this Mac into a HyperFrames project, with their licence, and write the @font-face CSS.

Only fonts whose own name table says SIL Open Font License are accepted (the OFL text ships beside them). Families get our own alias
(e.g. "ec-display") so the HyperFrames compiler never looks them up on Google Fonts: every render stays offline.
Used by scaffold.py (captions) and by the style-episode skill. From the shell (prints the CSS to paste into a scene):

    "$MEDIA_PY" fonts.py PROJECT Anton-Regular.ttf:ec-display:400 Lato-Bold.ttf:ec-body:700
"""
import shutil
import sys
from pathlib import Path

try:
    from fontTools.ttLib import TTFont
except ImportError:
    sys.exit('fontTools missing: run with "$MEDIA_PY" (source addons/env.sh)')

FONT_DIRS = [Path.home() / "Library" / "Fonts", Path("/Library/Fonts")]
OFL_TEXT = Path(__file__).with_name("OFL-1.1.txt")


def find(file_name):
    for d in FONT_DIRS:
        p = d / file_name
        if p.exists():
            return p
    sys.exit(f"font {file_name} is not in {', '.join(map(str, FONT_DIRS))}: pick another free font in the kit")


def licence(path):
    name = TTFont(path, lazy=True)["name"]
    get = lambda i: (name.getDebugName(i) or "").strip()
    text, url = get(13), get(14)
    both = (text + " " + url).lower()
    kind = "OFL-1.1" if ("open font license" in both or "/ofl" in both or "openfontlicense" in both) else None
    return {"family": get(1), "copyright": get(0), "licence_text": text, "licence_url": url, "kind": kind}


def install(faces, project):
    """faces: [{"alias": "ec-display", "file": "Anton-Regular.ttf", "weight": 400, "style": "normal"}].
    Returns the @font-face CSS (paths relative to the project root, as HyperFrames wants)."""
    dest = Path(project) / "assets" / "fonts"
    dest.mkdir(parents=True, exist_ok=True)
    css = []
    for f in faces:
        src = find(f["file"])
        if not licence(src)["kind"]:
            sys.exit(f"{f['file']}: its name table names no SIL Open Font License; pick an OFL font")
        shutil.copy2(src, dest / src.name)
        fmt = "opentype" if src.suffix.lower() == ".otf" else "truetype"
        css.append(f'@font-face {{ font-family: "{f["alias"]}"; src: url("assets/fonts/{src.name}") format("{fmt}"); '
                   f'font-weight: {f.get("weight", 400)}; font-style: {f.get("style", "normal")}; }}')
    notes = []
    for p in sorted(dest.iterdir()):                      # every font in the folder, so repeated installs keep all notices
        if p.suffix.lower() in (".ttf", ".otf") and not p.name.startswith("._"):   # exFAT drives add ._ files
            lic = licence(p)
            notes.append(f"{p.name}  ({lic['family']}, unmodified copy)\n  {lic['copyright']}\n"
                         f"  Licence: {lic['kind']}. {lic['licence_text']} {lic['licence_url']}\n")
    text = "Fonts in this folder and their licences (read from each font's own name table).\n\n" + "\n".join(notes)
    (dest / "LICENSES.txt").write_text(text + "\n" + OFL_TEXT.read_text(encoding="utf-8"), encoding="utf-8")
    return "\n".join(dict.fromkeys(css))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    faces = []
    for arg in sys.argv[2:]:
        file, alias, weight = (arg.split(":") + ["", "400"])[:3]
        faces.append({"file": file, "alias": alias or "ec-" + Path(file).stem.lower(), "weight": int(weight or 400)})
    print(install(faces, sys.argv[1]))
