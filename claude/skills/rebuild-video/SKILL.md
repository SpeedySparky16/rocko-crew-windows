---
name: rebuild-video
description: Rebuild an existing video the owner has the right to use as an editable HyperFrames (HTML video) project, then check the render against the original frame by frame (similarity, cuts, length, sound offset, worst-moment sheet). Free and local; our own replacement for the paid reverse-any-video. Use for "rebuild / remake / recreate this video so we can edit it".
---

# rebuild-video (EditCrew, free and local)

footage cut from the original: no avatars, re-shoots, generated voices or face swaps. Everything runs on this Mac:
no `hyperframes reverse`, `templates`, `billing`, `events`, `cloud` or other paid/online commands; render locally.

Setup in every shell: `source {{ROCKO}}/addons/env.sh` (telemetry off, full ffmpeg, local
`hyperframes` 0.10.23, Apache-2.0), then `S={{ROCKO}}/.claude/skills/rebuild-video/scripts`.
Run the scripts with `"$MEDIA_PY"`.

## Steps
1. **Probe**: `"$MEDIA_PY" $S/probe.py SRC --json work/probe.json` - size, exact fps (29.97 = 30000/1001), frames, sound.
   Variable frame rate or rotation is printed; the scaffold re-encodes those to a clean H.264 plate.
2. **Cuts**: `"$MEDIA_PY" $S/cuts.py SRC --json work/cuts.json` - frame numbers of every hard cut and the shot list.
   Dissolves and fades are not found: add them with `--add 120,340`; drop false cuts with `--drop`.
3. **Look**: `"$MEDIA_PY" $S/frames.py SRC --sheet work/cuts.json --out work/sheet.png` and read the sheet.
   Exact stills: `--frames 0,72` or `--at 1.5`. Decide per shot: footage (people, real places, anything filmed) or
   graphic (titles, cards, charts, flat animation you can rebuild in HTML).
4. **Words** (if there is speech): `"$MEDIA_PY" $S/words.py SRC --out work/words.json` - WhisperX word times and
   caption lines, offline (English models are on this Mac; other languages: ask first).
5. **Scaffold**: `"$MEDIA_PY" $S/scaffold.py SRC --out PROJECT --cuts work/cuts.json --graphic 1,4 [--words work/words.json --captions]`
   Makes `index.html` (size, `data-fps`, exact length), one scene per shot in `compositions/shotNN.html` at its
   frame-exact time, the original sound once under everything, vendored GSAP (`lib/`), `rebuild.json` and `render.sh`.
   Footage scenes play that shot from the original (muted). Graphic scenes start empty on the sampled background with
   reference frames in `assets/ref/`. `--captions` adds an editable caption layer (only if the original has no burned-in captions).
6. **Rebuild the graphic scenes** in HTML/CSS/GSAP from the reference frames: measure positions and colours from the
   PNGs, prefix ids with `sNN-`, use `fromTo` tweens timed from the shot start. Fonts: only free OFL fonts on this Mac,
   copied with their licence: `"$MEDIA_PY" $S/fonts.py PROJECT Anton-Regular.ttf:ec-display:400` prints the @font-face
   to paste into the scene. Always name the alias first in `font-family` (other names make HyperFrames fetch Google Fonts).
   Brand work: colours and logo files from `EditCrew/styles/<brand>.json`; one brand per video.
7. **Check and render**: in PROJECT, `hyperframes check` (fix errors; craft warnings about the original's own design can
   stay), then `./render.sh` (exact fps, `--quality high`, writes `renders/rebuild.mp4`).
8. **Diff**: `"$MEDIA_PY" $S/diff.py SRC PROJECT/renders/rebuild.mp4 --out work/diff` and READ `work/diff/diff_sheet.png`.
   It prints MATCH or DIFFERS (exit 0/1), a per-shot table and writes `diff.json` and `frames.csv`. Fix the worst shot,
   re-render, diff again. Report the numbers and show the owner the sheet; a MATCH is evidence, not approval.

## Reading the diff
- SSIM 1.0 = identical. In the test a footage plate scored 0.98 (one re-encode) and the simple graphic rebuilds 0.996-0.999;
  busier graphics will score lower, so read the sheet, not only the number.
- `changed%` = share of the picture clearly different: catches a wrong word or colour that SSIM barely sees.
- Cuts match within 2 frames (`--cut-tol`); missing = in the original only, extra = in the render only.
- Sound offset is from cross-correlation: positive = the render is late. Over 20 ms fails.
- Tested 2026-12-08 on a synthetic 6.5 s 29.97 fps source (3 shots, text, `say` voice): rebuild MATCH (SSIM 0.993, cuts
  exact, sound 0 ms); a deliberately wrong build (cut 10 frames late, wrong title colour and word, sound +150 ms) was
  caught on every count. Not yet used on a real video.

## Limits
- Text or graphics burned into footage cannot be lifted out: keep such a shot as footage or rebuild it fully.
- No camera-move or object tracking: footage plates are used as they are.
- Diff compares at the original's fps and size; a different-size render fails "same size" on purpose.
- Long sources work but decode every frame (minutes for a long video); work on the part you need.
