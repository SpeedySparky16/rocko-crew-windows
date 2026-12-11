---
name: style-episode
description: Make a new explainer episode on the owner's topic in one of five original EditCrew style kits (collage, finance, animated science, 3D brand, 3D true-crime reconstruction) as an editable HyperFrames project, timed to the owner's own recorded voice. Free and local; our own replacement for the paid style-sampling. Use for "make an episode / explainer in the <kit> style about X".
---

# style-episode (EditCrew, free and local)

Five original kits of ours: a look (palette, free OFL fonts from this Mac, copied in with their licence) and reusable
scenes. They are not copies of any channel: no creator or show names, logos or one channel's signature look. Brand
colours and logo come only from `EditCrew/styles/<brand>.json`, one brand per video (never mix brand worlds). Everything
is offline: fonts, GSAP and three.js are copied into the project's `lib/` and `assets/`; no CDNs or web fonts, no
`hyperframes templates`, `reverse`, `billing`, `events`, `cloud` or other paid/online commands. The owner records the voice;
no generated voices.

Setup in every shell: `source {{ROCKO}}/addons/env.sh` (telemetry off, local
`hyperframes`), then `B={{ROCKO}}/.claude/skills/style-episode/build.py`.

## Kits (`kits/<kit>/`: kit.json look, components/*.html scenes, example.json, scene3d.js for 3D)
| kit | look | beat types (component fields) |
|---|---|---|
| finance | dark ledger grid, mono numbers | title (title, kicker, tickers[sym, chg, dir]), beat (text, highlight, stat{label, value, prefix, suffix, decimals, change, dir}), chart (title, note, unit, kind line/bar, points[label, value]), source, end |
| collage | paper, torn cut-outs, tape, marker | title (title, kicker), beat (text, highlight, note), diagram (title, nodes[label, note] 2-5), source, end |
| science | bright lab, rounded type, bubbles | title (title, kicker), beat (text, highlight, term{word, meaning}), diagram (title, kind steps/cycle, steps[label, detail] 2-5), source, end |
| brand3d | 3D studio, hero product on a pedestal | title (title, tagline, kicker), beat (text, highlight, kicker), features (title, features[name, detail] up to 4), source, end |
| crime3d | 3D night diorama, evidence markers, route | title (title, kicker, dateline), beat (text, highlight, label, focus), map (title, points[time, note, at]), source, end |

Every kit: source (heading, sources[label, detail], note) and end (line, cta, disclaimer; brand logo added
automatically). Each kit's `example.json` is a working episode to copy.

## Steps
1. **Episode file**: copy the kit's `example.json` into the job folder and write the owner's beats: one beat = one scene, each
   with `type`, `say` (the narration line) and its fields. Set `"example": true` only for invented data (it stamps
   EXAMPLE on charts, maps and sources). Real numbers need a real source in the source beat.
   placeholders from word count (kit minimums apply), the video is silent and shows "PLACEHOLDER TIMING · NO VOICE YET".
3. **Check and look**: in PROJECT `hyperframes check` (0 errors; `film_silent` is expected while silent), `./render.sh`,
   then a contact sheet: `"$MEDIA_PY" .../rebuild-video/scripts/frames.py renders/X.mp4 --every 0.75 --out sheet.png`.
   Read it for overlaps and clipping; fix the episode text (shorter lines) or the kit component, then rebuild.
4. **The owner's voice**: they record the `say` lines in order (pauses between beats help). Build into a new folder:
   `"$MEDIA_PY" $B episode.json --out PROJECT2 --voice take.wav` (WhisperX finds the words offline; `--words words.json`
   reuses a transcript). Each scene starts 0.25 s before its first spoken word; the voice plays under the video. Read the
   WARNING lines: a scene shorter than the kit's minimum gets its animation cut short (say more, or pause). Then step 3.
5. Hand over the render plus PROJECT (editable HTML: copy in `compositions/bNN.html`, look in each kit). `build.py`
   never overwrites: rebuild into a new folder, or edit the project by hand after the last build.

## 3D kits
`scene3d.js` draws the three.js scene from timeline time only (`hf-seek`), so renders are exact and repeatable. Camera
moves are per beat type and blend between beats. brand3d's product is a built-in invented mug: for a real product,
change `makeProduct()` (simple shapes) and the brand colours. crime3d's set (house, gate, path, pedestal, shed, hedge,
pond) is built in `buildSet()`; `focus`/`at` name those spots.

## True-crime care
Real cases only with the owner's go-ahead. Every claim needs a source on the source card; say "alleged" for anything not
proven in court; do not name private people or minors; no graphic reconstruction of violence; label the 3D as a
reconstruction. Respect victims and families.

## Status (2026-12-08)
Ready, not proven on a real episode. Tested: all five examples built, passed `hyperframes check` with 0 errors and
rendered (17.4-19.6 s, 1920x1080, 30 fps); the voice path with a `say` stand-in voice (scene starts followed the words,

## Limits
- Fixed 1920x1080 at 30 fps; no vertical version yet (make reels from the render with the reels skill).
- No music or sound effects: add them in the edit (audio step) after the voice build.
- Layouts are tuned for short lines (about 12 words a beat, 2-5 list items); longer text can overflow: check the sheet.
- The 3D sets are generic; matching a real product or place needs modelling work in scene3d.js.
