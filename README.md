# Rocko for Windows: a video-editing crew and a general work team for Claude Code

Rocko is a head agent with a team behind it. Tell Rocko what you want; it plans, hands the work to the right specialist,
checks the result and reports back. Everything here is general: bring your own brands, footage and rules.
Built on a Mac and not yet tested on Windows: report anything that breaks.

## What is in it
- **Edit Crew** (`claude/agents/ec-*`): footage analysis, story, A-roll, B-roll, hooks, flow and zooms, audio and music, colour,
  stabilising, captions, graphics, final pass, a separate double checker, reels, packaging (titles, descriptions, tags).
- **General team** (`plugin/`): Pip, Dot, Mack, Sage, Ivy, Tess, Knox, Ada.
- **Legal team** (`claude/agents/legal-*`): contract review, drafting, Word redlines, a register. Not a lawyer; see `legal/README.md`.
- **House rules** (`HOUSE_RULES.md`): how a cut should feel, audio targets and limiter settings, flash-cut and colour checks, captions, reels.
- **Free local tools**: speech regions, silence cutting, scene detection, wind and hiss cleanup, face-following vertical crop, HyperFrames motion graphics. Catalogue: `addons/registry.md`.

## Install
1. Install Claude Code, Python 3.10+ and Git for Windows. Clone this repository somewhere permanent (for example `C:\Rocko`).
2. In that folder: `py install.py` (creates the environments and fills in paths; read what it prints). `py check.py` is a read-only health check.
3. Start a Claude Code session in the folder and type `/rocko` (or `/edit-crew`).

## Make it yours
- **Build your brand kit:** run `py brand_setup.py`. It interviews you in about 90 questions (identity, people and names, colours, fonts, logos, series, long form, reels, titles and thumbnails, voice, audio, colour grading, sponsors, assets) and builds `brands/<brand>/`, `styles/<brand>.json`, `brand_kit/<brand>/` (naming, voice, assets lists) and empty `assets/<brand>/` folders. It saves after each section; skip anything with Enter. Or type `/brand-kit` in Claude Code and answer in chat.
  By hand: copy `brands/_template/` to `brands/<your-brand>/`, fill in `BRAND.md`, run `py library.py`. Copy `styles/example.json` for colours and fonts.
- Your music, LUTs, fonts and footage are NOT included. Check licences before you publish anything. Add-ons keep their own licences.

## Not ready out of the box on Windows
rebuild-video and style-episode need Node plus `npm install` in `tools/node` and WhisperX. `speech_regions.py` needs `pip install silero-vad` and torch; `reframe_track.py` needs `pip install mediapipe opencv-python`.

## Ask-first rules (built in)
Rocko asks before spending money, using keys or logins, downloading, sending footage to a web service, posting, messaging anyone, or deleting, moving or overwriting files. Originals are read-only.
