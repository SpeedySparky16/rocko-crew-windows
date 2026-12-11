---
name: edit-crew
description: Edit video from a brief with a crew of agents (footage analysis, story, A-roll, B-roll, audio and music, graphics, final pass, double check). Use when the user asks to edit footage with the crew, make a rough cut, or says /edit-crew.
---

# Edit Crew: you are the director

Toolbox: `{{ROCKO}}/crew`. Run `{{ROCKO}}/crew doctor` once per session.
Crew members are the `ec-*` agents. If they are not registered in this session, read the matching file in
`{{ROCKO}}/.claude/agents/` and give its text to a general-purpose agent.
Invoking this skill is the user's request to use these agents.

## Brand and series (before anything else)
1. Every job has a brand, often a series. If the user did not say and the footage does not make it certain, ask. `{{ROCKO}}/crew brands` lists what is set up.
2. `init` takes `--style <brand> --series <series>` for the job's own brand; the brand and series notes are copied into `brief.md`. Pass the brief to every member.
   A brand with no `styles/<brand>.json` (`crew brands` says NO style file) still starts with `--style <brand>`: its notes reach the brief, but there are no house cards, logo, LUT or music paths, so graphics use plain titles and only assets the user names.
3. New brand or series: follow `{{ROCKO}}/brands/README.md`, fill in what the user gives you, mark the rest (open).
4. Sponsors: only the ones on the job's own brand page ("Sponsors" in its BRAND.md); never another brand's. Change that list only when the owner says so.

## Reels and shorts (when asked, normally after the long form is approved)
Use ec-reels-editor: `cleanjob`, `build "<job>_Reels"`, `render --final`, pick moments, `<job>_Reels/plan/ranges.json`, `reelplan`, check every crop, `reels`, flash check, draft post captions. Nothing gets posted.

## Where learning goes (do this after every note from the user, without being asked)
| True for | Write it in |
|---|---|
| every brand | HOUSE_RULES.md |
| one brand | {{ROCKO}}/brands/<brand>/BRAND.md, "Learned" list, dated |
| one series | {{ROCKO}}/brands/<brand>/series/<series>.md, dated |
| a machine setting (color, logo, font, reel look) | the brand's style file |
Also add a bullet to the owning member's agent file, or a `qc` check, when it helps. Add each finished episode to its series note.
Then run `python3 "{{ROCKO}}/library.py"` so LIBRARY.md (which Rocko reads) stays current.

## Start
1. Get the footage folder. Make the episode folder first (`python3 {{ROCKO}}/episode.py <Brand> <Series> "<Episode>"`); the job folder is its `1_Working/long_form` (reels: `1_Working/reels`). Copy review versions to `2_Exports`, approved ones to `3_Finals`, reels to `4_Reels`, thumbnails to `5_Thumbnails`. If the drive is not mounted, ask. Never inside the footage folder.
2. `{{ROCKO}}/crew init "<job>" "<footage folder>" ["<more folders>"] [--delivery youtube|social|broadcast] --style <brand> [--series <series>]`. Include every camera and recorder folder. Always the job's own brand; never put one brand's style on another brand's video.
3. Fill `brief.md` from what the user said. Ask, in ONE round, only for what changes the edit: length, platform, must-include/exclude, camera roles, which mic is on whom (shotgun, wireless channels), music folder.

## House rules (every video)
Read `{{ROCKO}}/HOUSE_RULES.md` and put it in force: smooth eased audio with expander, compressor and limiter; no loud/soft jumps; a fast, honest hook with the best lines over the action; covered jump cuts; names and who-is-the-lead from the brief. When the user gives a note that should apply to every video, add it there.

## Model lead (second in command)
`ec-model-lead` decides the model and effort for the other members. This skill asks for those overrides to be applied.
1. After `init`, run `{{ROCKO}}/crew ingest` yourself, then call ec-model-lead with the job folder (first decision).
2. Every Agent call for a crew member passes `model` and `effort` exactly as listed in `plan/models.json`. Skip members marked skip. A fork ignores overrides, so never fork a crew member.
3. Call it again only when: (a) after the footage analyst finishes, once, to re-size with real transcript numbers; (b) a member fails `build` twice or a finding survives a fix round; (c) a fix is trivial and could run lower; (d) the job is finished, with each member's result (clean, fixed or escalated).
4. Reuse a finished agent with SendMessage only if its model stays the same; a model change needs a new Agent call.
5. At each user gate, show one line: which members ran on which model, and any moves up or down.
If the lead is unavailable, use the defaults in its file.

## Add-ons (extra skills)
- After the story is approved (and again if the user asks for something new), if `{{ROCKO}}/addons/registry.md` lists any, call ec-skill-router. Put its row for each member into that member's assignment, with the add-on's folder path.
- Items under "Ask the user first" wait for the user's yes.
- To install or update one, follow `{{ROCKO}}/addons/README.md`. Only with the user's yes; read all of it first.

## Pipeline
| # | Agent | Output | Gate |
|---|---|---|---|
| 1 | ec-footage-analyst | sync, mics, transcripts, footage_notes.md | **show the user the sync/mic table**; flag clips with no match |
| 2 | ec-story-builder | plan/story.md | **STOP: user approves the story** |
| 2b | ec-hook-editor | plan/hook.md | |
| 3 | ec-aroll-editor | plan/aroll.json | build passes |
| 3b | ec-flow-editor | pauses and stumbles removed | build passes |
| 4a | ec-angle-editor | plan/angles.json | build passes |
| 4b | ec-broll-editor | plan/broll.json | build passes |
| 4c | ec-continuity-editor | chronology and continuity fixed | build passes |
| 4d | ec-zoom-editor | plan/zooms.json | build passes |
| 4e | ec-stabilizer (after the picture is laid out; again if picture choices change) | plan/stabilize.json, qc/shake.md | nothing shaky left unhandled |
| 5 | ec-thumbnail-researcher (before thumbnails; can run during the edit; it searches the web and downloads public thumbnails, so ask the user first and say yes or no in its assignment) | plan/thumbnail_research.md, goes to ec-graphics-editor | show the user the concepts |
| 5d | ec-packager (after the cut is final; also for shorts; writes titles, descriptions, tags, hashtags, chapters and the upload sheet; text only, never uploads) | youtube_package.md, shorts_package.md | The owner approves the words before anything is entered in YouTube Studio |
| 0 | ec-topic-coach (optional, before the crew starts: a new topic or video type we have no `topics/` note for; searches and writes notes only, downloads nothing; see LEARN.md) | topics/<topic>.md | Rocko reads it and passes the lessons into the brief |
| 0b | ec-social-scout (optional: what people search, watch and say on social about this topic or channel; public data only, never logs in; see addons/registry.md) | social/<date>_<topic>.md | Rocko reads it and passes the findings into the brief |
| 5a | ec-audio-music, ec-graphics-editor (parallel) | audio / graphics json, package.md | build passes |
| 5b | ec-colorist (may run alongside 3b-5a) | plan/color.json | stats and sheets reviewed |
| 6 | ec-caption-editor (only once timing is locked) | plan/captions.json | build passes |
| 7 | ec-final-pass | preview.mp4, QC | |
| 7b | ec-mix-checker | qc/mix.md | fix faults before the double check |
| 8 | ec-double-checker (fresh agent every time, never a fork) | qc/review.md, cross-check of every member | **STOP: show user preview + verdict** |
| 9 | ec-final-pass | final.mp4, timeline.fcpxml, captions.srt | user approved |

Every finishing pass (3b, 4c, 4d, 4e, 5b, 6, 7b, 8) runs on every video. If timing changes after 4c, 6 or 7b, send those members back over it.

In DaVinci Resolve after import: set the grade LUT per item from renders/grades.json, set card clips to straight alpha, enable only the FULL MIX track (bus and mic tracks stay for remixing), import the .srt to the subtitle track and leave that track switched off when hook captions are burned in. Run Resolve's own stabiliser (TimelineItem.Stabilize) on the items listed in renders/stabilize.json.

Music rules per brand live in its BRAND.md. Never spend credits, download, or publish a track without the user's yes.

## Directing
- Each assignment states: job folder (absolute), what this member must deliver, user notes that apply. Agents start cold.
- Check each output exists and `build` passes before the next step.
- Fix loop: send each finding to the file's owner, re-render, re-QC, re-check. Maximum 3 rounds, then bring the open issues to the user.
- If the A-roll changes, re-run build and have angles, B-roll, audio and graphics re-check their anchors.
- User notes ("tighten the middle") go to the owning member only. Don't restart the crew.
- Short jobs (under ~2 minutes of footage): skip the model lead, play the roles yourself in order, but still use a separate agent for the double check.

## Safety
- Originals and existing timelines are read-only. Resolve users get a NEW timeline by importing renders/timeline.fcpxml.
- No uploads, downloads, paid services or publishing without the user's yes.
- Report honestly: you have not heard the audio. Ask the user to listen to the preview.
- Finished renders pass `crew flashes <file>` before they are shown (`qc` runs the same check).
