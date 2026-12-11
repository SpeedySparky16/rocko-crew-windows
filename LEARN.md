# LEARN: making Rocko and the team expert in a topic

Run this BEFORE building a new agent, skill, brand context or checklist, and before any job on a topic we have no notes for.
The owner, 2026-12-10: reference the YouTube Automation Agent and find the best videos so we work like professionals in any topic.

## Steps
1. Check `topics/README.md`. A note exists and is under 6 months old: read it and skip to step 4.
2. Send `ec-topic-coach` the topic, the brand and what is being built (one agent, one context, one video). It writes `topics/<topic>.md`.
3. Read the brief yourself (Rocko): are the picks the real top performers, are claims linked, does it fit the brand notes? Send it back once if thin.
4. Build from the brief: put its rules into the new agent or context, cite `topics/<topic>.md` there, and add the lessons to `brands/<brand>/` or `HOUSE_RULES.md` where they apply (then run `python3 library.py`).
5. Add one line to `topics/README.md` (topic, date, brand, file).

## topics/<topic>.md layout
Topic, brand, date, who built it. Then: Best videos (table: title, channel, link, why it was picked, views vs channel usual if known) · What repeats · Words to know · Do · Don't · What to build or change · Not verified.

## The reference agent
`addons/yt-automation-agent/` (darkzOGx, MIT, commit 77d2a20, reviewed 2026-12-10). We read it for method; we do not run it.
Take from it: outlier scoring (a video 2.5x or more over its channel median), audience-requested themes, channel recipes, strategy, script, thumbnail and SEO agent prompts, quality gates before anything goes out.
Leave: its auto-publishing, Google sign-in, its own database and dashboard, and every key it asks for.

## Limits
- Search, public pages and video metadata only (`topic_search.py`: titles, views, dates, channel median; the owner's yes). No downloading videos, thumbnails, subtitles or transcripts without the owner's yes.
- Videos teach patterns, not scripts: never copy a creator's work.

## Lessons taken from reviewed repos (2026-12-10)
- Evidence before claims (obra/superpowers, verification-before-completion): name the command that proves a claim, run it fresh, read the output, then say it. A previous run or "should pass" is not proof. Tess and Rocko use this for every PASS.
- Fewer, better clips (openshorts clip_selection): its own data said clip count, not clip quality, tracked whether users came back. Offer 3 to 5 strong reels, not a pile.
- Hooks must name what is on screen (openshorts hook_grounding): a hook written from the transcript alone summarises the topic while the viewer watches something else. Check hooks against frames.
- Who is talking = mouth movement plus audio energy (openshorts active_speaker): geometry alone stacks a scene where one person is silent. Matters for two-person reels.
- Highlights get a score, a hook and a one-line reason, long videos are chunked with overlap, near-duplicates are collapsed by score (AI-Youtube-Shorts-Generator). Same shape as our reels plan.
- Both clipper repos send frames or transcripts to paid outside models: we take the method, not the pipes.

