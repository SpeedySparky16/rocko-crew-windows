# Free and accessible prompt-based video editing: what's out there (checked 2026-12-03)

Figures come mostly from web search summaries and third-party sites. Check the vendor or repo page before relying on a price, limit or licence. None of these were installed or tested here.

## 1. Apps with a free tier (you type or click, no setup)
| Tool | Prompt editing | Free tier as reported | Catch |
|---|---|---|---|
| DaVinci Resolve (free) | Not built in | 4K export, no watermark | AI features, built-in assistant (MCP) link and, from 21.1, Python scripting are reported Studio-only (~$295 once). You have Studio. |
| CapCut | AI tools, metered | Usually no watermark, up to 4K desktop | Caption and AI limits; read the content terms before client work |
| Clipchamp | Light AI | 1080p, no watermark | Basic |
| Descript (Underlord) | Chat editing | ~60 media min, 100 one-time AI credits, 720p watermark | Underlord and filler removal reported restricted on free |
| Gling | Auto rough cut | ~1 hr media/month, watermark | Talking-head focused |
| Kapwing / VEED | Yes | 720p, watermark | Tight limits |
| Runway | Generative | One-time 125 credits | Generation more than editing |

## 2. Open-source "agent edits my footage" projects
| Project | Licence | How it works | Needs | Worth borrowing |
|---|---|---|---|---|
| [video-use](https://github.com/browser-use/video-use) | MIT | Transcript → plan → edit list → render → self-check | ElevenLabs key (paid service) | LLM reads a packed transcript, looks at frames only at decisions; never cut inside a word; 30 ms fades; approve plan first; 3-pass fix cap |
| [MakeMyClip](https://github.com/MakeMyClip/editor) | MIT | 19 local FFmpeg tools + timeline; exports FCPXML | Node 24, optional whisper.cpp | Deterministic tools, dry runs, clipped-word check |
| [open-edit](https://github.com/veedstudio/open-edit) | Apache-2.0 | Agent writes HTML scenes, renders, looks at frames | Node, ffmpeg; local WhisperX ~2 GB | Require word timings; quote price before spending |
| [FireRed-OpenStoryline](https://github.com/FireRedTeam/FireRed-OpenStoryline) | Apache-2.0 | Story-driven agent with web UI and MCP | Model API keys | Save a finished style as a reusable skill |
| [OpenMontage](https://github.com/calesthio/OpenMontage) | AGPL-3.0 | Large multi-pipeline production system | Optional paid generators | Pipeline-per-format idea; mind the copyleft |
| [HyperFrames](https://github.com/heygen-com/hyperframes) | Apache-2.0 | HTML → MP4 motion graphics | Node | Best candidate for our graphics upgrade |
| [Remotion](https://github.com/remotion-dev/remotion/blob/main/LICENSE.md) | Source-available | React → video | Node | Free for individuals and companies up to 3 people |
| [ghost-editor](https://github.com/kurbaitaev/ghost-editor), [free247editor](https://github.com/riecodes/free247editor) | check repo | Claude Code talking-head editors | varies | Style presets |

## 3. Driving DaVinci Resolve
- Resolve Studio 21.x has an AI assistant (MCP) connection; it is already connected to your Claude setup.
- Community: [samuelgursky/davinci-resolve-mcp](https://github.com/samuelgursky/davinci-resolve-mcp) (Studio); free-edition Lua bridges exist but are reported fragile after 21.1.

## 4. Free local building blocks
| Job | Tool | Licence (reported) |
|---|---|---|
| Speech to text | Whisper via [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (used here), [whisper.cpp](https://github.com/ggml-org/whisper.cpp) MIT, mlx-whisper MIT, [WhisperX](https://github.com/m-bain/whisperX) BSD (speaker labels) | |
| Cut, mix, render, measure | FFmpeg | LGPL/GPL |
| Silence cutting | [auto-editor](https://github.com/WyattBlue/auto-editor) | check repo |
| Shot detection | [PySceneDetect](https://github.com/Breakthrough/PySceneDetect); here FFmpeg `scdet` | check repo |

## 5. How people prompt edits
- Name the target, the result, what to keep, what not to add, what to report.
- Spoken track first, then B-roll, captions, music. One stage per prompt.
- Ask for the plan with timestamps and approve it before any cut.
- B-roll: own footage first, stock second, generated only with approval.
- Verify the rendered file, not the plan.

## 6. What went into Edit Crew
| Idea | Where |
|---|---|
| Sync by sound, gain-sharing automix, multicam layer | `sync`, `audiosync.py`, angle editor |
| Transcript-first, frames on demand | footage analyst, `pack`, `frames` |
| Story approval gate | skill pipeline |
| Word-boundary snapping, 30 ms fades | `build`, `render` |
| Graphics applied last | `render` |
| Measured loudness, rendered-output QC | `qc` |
| Separate critic, max 3 fix rounds | double checker |
| Non-destructive export | `export` (FCPXML) |

Music: this research did not verify free-music licence terms, especially for TV. Use tracks you have rights to and record the licence in `plan/audio.json`.

## Sources
- https://github.com/browser-use/video-use
- https://github.com/MakeMyClip/editor
- https://github.com/veedstudio/open-edit
- https://github.com/FireRedTeam/FireRed-OpenStoryline
- https://github.com/calesthio/OpenMontage
- https://github.com/heygen-com/hyperframes
- https://github.com/remotion-dev/remotion/blob/main/LICENSE.md
- https://github.com/samuelgursky/davinci-resolve-mcp
- https://github.com/kingjamesch/davinci-resolve-mcp
- https://explainx.ai/blog/davinci-resolve-21-1-mcp-server-ai-agents-2026
- https://github.com/ggml-org/whisper.cpp
- https://github.com/m-bain/whisperX
- https://fast.io/resources/best-free-ai-video-editor-2026/
- https://reap.video/blog/best-ai-video-editor
- https://www.powerfulai.tools/blog/is-descript-free
- https://max-productive.ai/blog/descript-vs-gling/
- https://www.opus.pro/blog/best-budget-ai-video-editing-software
- https://chatcut.io/blog/video-editing-prompts
- https://try.wideframe.com/blog/video-editors-guide-to-prompt-engineering/
