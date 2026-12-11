# GitHub repos worth adding to the Rocko team (research, 2026-12-10)

Method: web search plus the GitHub API for stars, licence, last push (read-only). Nothing was downloaded, installed or run. Stars are popularity, not safety: every pick still goes through Knox's review before install (addons/README.md) and the owner's yes.

## Already covered (do not duplicate)

## Tier 1: strongest fit, add next
| Repo | Stars | Licence | Last push | Why for Rocko | Role / risk |
|---|---|---|---|---|---|
| MakeMyClip/editor | 96 | MIT | 2026-12-07 | Local AI editor: removes silence and repeat takes, edits by transcript (whisper.cpp), captions, exports to FCP, Resolve, Premiere. CLI + MCP, no API key. Closest match to our crew's A-roll step | Very new and tiny, so read all of it first. Candidate helper for ec-aroll-editor / ec-flow-editor. Trial on a copy |
| WyattBlue/auto-editor | 6,384 | Unlicense | 2026-12-08 | Proven silence/motion cutting, exports timelines to Resolve and Premiere | Low risk, mature. Cheap first pass for dead air before the crew |
| Breakthrough/PySceneDetect | 5,804 | BSD-3 | 2026-12-05 | Reliable cut/scene detection; our cuts.py already does hard cuts, so this is an upgrade for dissolves and fades | Pure local Python |
| snakers4/silero-vad | 10,866 | MIT | 2026-11-26 | Accurate speech detection for A-roll and hunting audio (wind vs voice) | Local model. NOTE: WhisperX notes say never `--vad_method silero`; use it standalone |
| Rikorose/DeepFilterNet | 5,208 | custom (check) | 2026-11-06 | Noise removal for outdoor audio, wind, camp noise; speech-focused | Check licence text before use. Candidate for ec-audio-music |
| anthropics/skills | 206,709 | per skill | 2026-12-04 | Official examples; webapp-testing and mcp-builder are useful; skill-creator already used | We already have the document skills. Take webapp-testing only |
| obra/superpowers | 335,960 | MIT | 2026-12-10 | Process skills: verification-before-completion, systematic-debugging, writing-plans, writing-skills, dispatching-parallel-agents. Maps onto Tess/Sage/Rocko discipline | Borrow ideas, do not install wholesale; it can override our rules. Read before copying anything |

## Tier 2: useful, but a decision or a cost first
| Repo | Stars | Licence | Note |
|---|---|---|---|
| mutonby/openshorts | 10,423 | MIT | Long video to 9:16 shorts with moment detection and face-tracking. Overlaps ec-reels-editor. Study its face-tracking reframe and moment scoring; do not run its cloud tier (paid). Docker needed |
| Anil-matcha/AI-Youtube-Shorts-Generator | 6,771 | MIT | Same idea, simpler. Reference for highlight scoring |
| veedstudio/open-edit | 1,882 | Apache-2.0 | Agent-driven editing pipeline; its renderer is closed source, so reference only |
| google-ai-edge/mediapipe | 38,099 | Apache-2.0 | Face and pose tracking for reel crops, hunter-in-frame reframing |
| ollama/ollama | 189,858 | MIT | Local models so frames or transcripts never leave the Mac; supports our "no outside service" rule |
| microsoft/markitdown | 200,783 | MIT | Turns sponsor PDFs, decks and docs into text for Ada. Careful: partner and contract files are private-only |
| microsoft/playwright-mcp | 40,885 | Apache-2.0 | Browser driving for site checks (ContentKingMedia.com pages, dead space rule). Needs browser sign-in care, so ask first |
| upstash/context7 | 66,216 | MIT | Current library docs for Mack when building tools. Sends queries out to a service: ask first |
| wshobson/agents | 43,424 | MIT | Big plugin set; mostly software engineering. Only seo-analysis-monitoring, content-marketing and plugin-eval look relevant; borrow as reference |
| hesreallyhim/awesome-claude-code | 59,794 | custom | A directory, not a tool: use it as the place Coach/Ada search when we need a new agent pattern |
| VoltAgent/awesome-claude-code-subagents | 27,103 | MIT | Reference for agent prompt patterns. Not updated since 2026-11-02 |
| apify/apify-mcp-server | 20,235 | MIT | Our Apify connector already exists; no new install |
| ahujasid / DaVinci MCP (samuelgursky/davinci-resolve-mcp, 4,703, MIT) | | | Resolve MCP already connected through the app; compare only |

## Tier 3: not recommended
- InstaPy (GPL, automates logins and likes): breaks platform terms and puts accounts at risk.
- Instaloader (14,096, MIT): scrapes Instagram, works with logins; same account risk as Agent-Reach.
- firecrawl (AGPL-3.0): licence is a problem for commercial use; its MCP server is MIT but needs a paid key.
- ultralytics (AGPL-3.0): AGPL, avoid in client or brand work.
- ComfyUI (GPL-3.0, 150k stars): powerful for image gen, heavy, GPL; only if the owner wants AI thumbnails/art, and then as a separate decision.
- Remotion (source-available, not open source): already flagged in our catalog.
- twitter/the-algorithm: archived, reference only.
- Archon, browser-use, crawl4ai: general agent frameworks and scrapers that duplicate what we have or use logged-in browsers.

## Gaps these do NOT fill (no good repo found)
- Hunting/outdoor-specific editing (animal-in-frame detection, trail-cam style): no mature repo. mediapipe or a small detector would be a build.
- Social analytics for X and Reddit without logins: only paid Apify actors or the platforms' own APIs.
- YouTube Analytics MCP: YouTube MCP servers exist (ZubeidHendricks/youtube-mcp-server 620 stars, anaisbetts/mcp-youtube 555 stars) but are small and mostly transcripts/search; not a big upgrade over `topic_search.py`.

## Suggested next steps (each needs the owner's yes; nothing started)
1. Knox reviews MakeMyClip/editor, auto-editor, PySceneDetect, silero-vad and DeepFilterNet (read-only review, no install).
3. Mine superpowers and openshorts for patterns; write them into LEARN.md as lessons, not installs.

Sources: web searches 2026-12-10 (awesome-claude-code lists, MCP directories, video-editing repo roundups) and the GitHub API (stars, licence, last push) on the same date. Star counts move daily.
