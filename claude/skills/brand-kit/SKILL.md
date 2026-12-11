---
name: brand-kit
description: Interview the user about a new brand and build its kit (BRAND.md, series notes, style file, naming and voice sheets, asset folders). Use when the user wants to set up a brand, build a brand kit, name things, pick titles and look, or says /brand-kit.
---

# Brand kit interview

Builds everything Rocko needs to work in one brand's style. Two ways, pick what the user prefers:

1. **In the terminal:** the user runs `py brand_setup.py` (Mac: `python3 brand_setup.py`). It asks about 90 questions in 13 sections,
   saves after every section (resume any time with `--brand <slug>`; redo one with `--section voice`).
2. **In chat (you run it):** ask the questions yourself, one section at a time, 4 to 6 questions per message, using
   `brand_kit/QUESTIONS.md` (create it with `brand_setup.py --questions`). Offer an example for each, accept "skip", and never invent answers.
   Write the answers to a JSON file with the question keys, then run `brand_setup.py --answers file.json`.

Sections, in order: identity, people, visual, series, longform, reels, titles, voice, audio, colour, sponsors, assets.

## After it builds
- Read `brands/<brand>/BRAND.md` back to the user and point out every `(open)`; ask for those next time they come up.
- Check the files they said they have are in `assets/<brand>/` (logos, fonts, music, LUTs, outros, headshots, thumbnails).
- Offer to make what they listed as missing: name lower thirds (crew tools), a thumbnail template, an outro, caption style tests.
- Run a short test job with `--style <brand>` before trusting it, and show the result.

## Rules
- One brand per kit. Never copy another brand's sponsors, names or look into it.
- Sponsor and contract details stay in that brand's BRAND.md only; never share them elsewhere.
- Fonts, music and LUTs must be ones the user may use; ask about the licence, never download for them without their yes.
