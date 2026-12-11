#!/usr/bin/env python3
"""Brand kit interview: asks about your brand section by section and builds the kit Rocko works from.

  python3 brand_setup.py                 start (or resume) the interview            (Windows: py brand_setup.py)
  python3 brand_setup.py --brand my-brand --section voice     redo one section
  python3 brand_setup.py --answers file.json                  no questions: build from a filled-in answers file
  python3 brand_setup.py --questions     write brand_kit/QUESTIONS.md (every question, to fill in by hand or in chat)
Press Enter to skip any question (it stays marked (open) so Rocko asks later). Type ? for an example. Answers are saved after every
section in brand_kit/<brand>/answers.json, so you can stop and come back.

It writes: brands/<brand>/BRAND.md and series/*.md, styles/<brand>.json, brand_kit/<brand>/ (NAMING, VOICE, SPONSORS, ASSETS lists),
and the empty assets/<brand>/ folders to drop your files into. Nothing leaves this computer."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LIST, HEX, ONE = "list", "hex", "one"

# (key, question, example, kind). kind: one = text, list = comma or ; separated, hex = colour like #1F6FEB
SECTIONS = {
 "identity": ("Who the brand is", [
  ("name", "Brand name, exactly as it should be written on screen?", "Trail & Table", ONE),
  ("tagline", "Tagline or one-line promise?", "Real food, real places, no fuss", ONE),
  ("what", "In one or two sentences, what do you make and for whom?", "Camp cooking videos for families who want simple meals outdoors", ONE),
  ("audience", "Describe your ideal viewer (age, interests, why they watch)?", "Parents 28-45 who camp a few times a year", ONE),
  ("feel", "Three to five words for how it should feel?", "warm, funny, unhurried, honest", LIST),
  ("charm", "What makes it unmistakably yours? (running jokes, habits, catchphrases)", "We always taste-test on camera and rate it out of 10", LIST),
  ("never", "Things that must NEVER appear (topics, words, looks, music, jokes)?", "swearing, pranks on kids, loud stock music", LIST),
  ("inspirations", "Channels or brands you admire, and what you take from each?", "Channel A: pacing. Channel B: thumbnails", LIST),
  ("avoid_like", "Channels or looks you do NOT want to resemble?", "over-produced, clickbait faces", LIST),
  ("handles", "Handles and links (platform: @name or url)?", "YouTube: @mybrand; Instagram: @mybrand", LIST)]),
 "people": ("People on camera and names that appear on screen", [
  ("people", "Everyone who appears on camera, one per entry, as  Full Name | role | handle or sub line  (used for name lower thirds)", "Sam Rivera | host | @mybrand | Dad & Cook", LIST),
  ("pronounce", "Any name that is easy to get wrong in captions? (spelling and sound)", "Siobhan = shiv-AWN", LIST),
  ("name_style", "How should names show on screen? (first name only, full name, with role, with handle)", "Full name plus a short sub line", ONE),
  ("never_name", "Anyone or anything never named on screen (children's surnames, locations, addresses)?", "kids' last name, home town", LIST)]),
 "visual": ("Look: colours, fonts, logo, cards", [
  ("primary", "Primary colour (hex)?", "#1F6FEB", HEX), ("accent", "Accent colour (hex)?", "#F5A623", HEX),
  ("dark", "Dark / background colour (hex)?", "#101418", HEX), ("light", "Light / text colour (hex)?", "#FFFFFF", HEX),
  ("gradient", "A gradient for cards? Two to four hex colours in order (or skip)", "#1F6FEB, #7B2FF7", HEX),
  ("title_font", "Title font name (must be a font you may use; Google Fonts are free)?", "Bebas Neue", ONE),
  ("body_font", "Body / caption font?", "Inter", ONE),
  ("shapes", "Card and graphic shape language? (rounded bubbles, sharp boxes, outlines, shadows)", "rounded dark cards with a thin accent border", ONE),
  ("motion", "How do graphics move? (slide, fade, pop, bounce; fast or calm)", "slide in from left, hold 4 s, slide out the same way", ONE),
  ("logo_files", "Logo files you have (names), and which is for dark and for light backgrounds?", "logo-white.png (dark bg), logo-black.png (light bg)", LIST),
  ("logo_rules", "Logo rules: where it sits, how big, when it shows?", "bottom right, 8% wide, only in the first 10 s and the outro", ONE)]),
 "series": ("Series and recurring shows", [
  ("series", "Name every series or recurring show, one per entry (add 'General' for one-offs)", "Camp Kitchen; Gear Talk; General", LIST),
  ("series_detail", "For EACH series, answer in one entry:  name | what an episode is | story shape | recurring bits | title pattern | thumbnail pattern | usual length", "Camp Kitchen | cook one meal outdoors | hook, ingredients, cook, taste test | rating out of 10 | 'I cooked X in Y' | big food close-up | 12 min", LIST)]),
 "longform": ("Long-form videos", [
  ("opening", "How does a video open? (cold open, hook line, logo sting, none)", "Hook line in the first 5 seconds, then title card", ONE),
  ("hook_len", "How long may the hook be, and what makes a good one?", "8 seconds max; the funniest or most surprising line", ONE),
  ("length", "Usual and maximum length?", "10-14 min, never over 18", ONE),
  ("graphics", "Which graphics appear and when? (name cards, subscribe card, chapter titles, callouts)", "name card at first appearance; one subscribe card mid-video", ONE),
  ("music_mood", "Music mood and how loud under speech?", "light acoustic, low under talking, up between sections", ONE),
  ("ending", "How does it end? (call to action, outro file, end screen, sign-off line)", "'See you next time' plus 15 s end screen", ONE),
  ("outro_file", "Outro or intro video file name, if any?", "outro-2026.mov", ONE),
  ("pacing", "Pacing: how tight? (remove every pause, keep breathing room, keep funny pauses)", "tight, but keep comedic pauses", ONE)]),
 "reels": ("Reels / shorts / TikTok", [
  ("r_len", "Target length and maximum?", "20-40 s, max 60", ONE),
  ("r_caps", "Caption style? (burned-in words, position, font size, highlight colour, how many words at once)", "bold white, centred lower third, 3-4 words, accent highlight", ONE),
  ("r_hook", "How must a reel open?", "the payoff line first, then context", ONE),
  ("r_logo", "Logo or watermark on reels?", "small corner logo", ONE),
  ("r_moments", "What makes a good moment to clip?", "reactions, taste tests, mistakes, a clear tip", LIST),
  ("r_platforms", "Platforms you post reels to?", "YouTube Shorts, Instagram, TikTok, Facebook", LIST)]),
 "titles": ("Titles, thumbnails, descriptions", [
  ("t_formula", "Title formulas you like, with a real example of each?", "'I Cooked X Using Only Y' - 'The Easiest Z You Will Ever Make'", LIST),
  ("t_len", "Title length limit and capitalisation style (Title Case or sentence case)?", "under 60 characters, Title Case", ONE),
  ("t_words_use", "Power words you like?", "easy, real, finally, tested", LIST),
  ("t_words_avoid", "Words or tricks to avoid in titles (clickbait, ALL CAPS, emojis)?", "no ALL CAPS, no 'you won't believe'", LIST),
  ("th_rules", "Thumbnail rules: faces or not, text size and words, colours, layout, what never goes on one?", "one face, 3 words max, bright background, no arrows", ONE),
  ("th_headshots", "Do you have posed head shots for thumbnails? Who, and what expressions?", "Sam: surprised, laughing, thinking", ONE),
  ("d_shape", "Description shape? (first two lines, links, chapters, hashtags, disclosure)", "2-line hook, chapters, links, 3 hashtags", ONE),
  ("tags", "Standing hashtags and tags?", "#campcooking #familycamping", LIST)]),
 "voice": ("Voice for captions and posts", [
  ("v_tone", "Tone of voice in captions and descriptions?", "friendly, short, a bit of humour", ONE),
  ("v_always", "Words and phrases you always use?", "'let's go', 'taste test'", LIST),
  ("v_never", "Words, phrases or punctuation you never use?", "no em dashes, no 'game-changer'", LIST),
  ("v_emoji", "Emoji: which, how many, where?", "max 2, end of line, food only", ONE),
  ("v_person", "First person singular, 'we', or the brand name?", "we", ONE),
  ("v_sample", "Paste one caption you love and think sounds like you", "(paste)", ONE)]),
 "audio": ("Audio and music", [
  ("a_loud", "Delivery loudness target? (YouTube and social: -14 LUFS; broadcast: -24 LKFS)", "-14 LUFS", ONE),
  ("a_mics", "Mics and cameras you shoot with, and which one is the main audio?", "Camera A + wireless lav (main); Camera B + shotgun (backup)", LIST),
  ("a_music_src", "Where does music come from, and what licence covers it? (subscription, free library, own tracks)", "Artist subscription, personal and commercial", ONE),
  ("a_music_dir", "Folder where your licensed music lives (Rocko only reads it)?", "D:/Assets/Music", ONE),
  ("a_sfx_dir", "Folder for sound effects?", "D:/Assets/SFX", ONE),
  ("a_duck", "Music under speech: how low? Any music-free moments?", "about -22 dB under voice; none during tips", ONE)]),
 "colour": ("Colour grading and cameras", [
  ("c_cams", "Cameras you use and their log or colour profile, one per entry: camera | profile | LUT file", "Sony A7C | S-Log3 | Sony-to-Rec709.cube", LIST),
  ("c_lut_dir", "Folder with your LUTs?", "D:/Assets/LUTs", ONE),
  ("c_look", "Look you want? (natural, warm, punchy, muted) and skin-tone priority?", "natural and warm, skin first", ONE)]),
 "sponsors": ("Sponsors (never mixed between brands)", [
  ("sponsors", "Sponsors and partners for THIS brand, one per entry: name | product | what may be said | what must NOT be said", "Acme Stoves | camp stove | 'works in wind' | no price claims", LIST),
  ("disclose", "Exact disclosure wording and where it goes (video, description, pinned comment)?", "'Paid partnership with Acme' on screen for 5 s and in the first line", ONE),
  ("s_never", "Product or topics you will never sponsor or show?", "alcohol, gambling", LIST)]),
 "assets": ("Assets and naming", [
  ("assets_root", "Main folder where your assets live (logos, music, LUTs, fonts)?", "D:/Assets", ONE),
  ("file_names", "File naming habit? (dates, camera letters, versions)", "2026-03-05_A_0001.mp4", ONE),
  ("have", "Tick off what you already have (logos, fonts, music, LUTs, outro, headshots, brand guide PDF)", "logos, fonts, outro", LIST),
  ("need", "What is missing that Rocko should help you make?", "outro, name lower thirds, thumbnail template", LIST),
  ("extra", "Anything else Rocko must know?", "we film in bright sun, wind is our enemy", ONE)]),
}

ASSET_DIRS = ("logos", "fonts", "music", "sfx", "luts", "outros", "intros", "headshots", "thumbnails", "lower_thirds", "reference")


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "my-brand"


def ask(key, q, ex, kind, saved):
    cur = saved.get(key)
    while True:
        tail = f" [{cur}]" if cur else ""
        a = input(f"\n{q}\n  e.g. {ex}\n> " if not cur else f"\n{q}{tail}\n> ").strip()
        if a == "?":
            print(f"  example: {ex}")
            continue
        if not a:
            return cur or None
        if kind == HEX:
            parts = [x.strip() for x in re.split(r"[,; ]+", a) if x.strip()]
            if all(re.fullmatch(r"#?[0-9a-fA-F]{6}", x) for x in parts):
                parts = ["#" + x.lstrip("#").upper() for x in parts]
                return parts if len(parts) > 1 else parts[0]
            print("  Use six-digit hex colours such as #1F6FEB (separate several with commas).")
            continue
        if kind == LIST:
            return [x.strip() for x in re.split(r"[;\n]+", a) if x.strip()] if ";" in a or "\n" in a else [a] if "|" in a else [x.strip() for x in a.split(",") if x.strip()]
        return a


def interview(brand, only=None):
    f = ROOT / "brand_kit" / brand / "answers.json"
    f.parent.mkdir(parents=True, exist_ok=True)
    ans = json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}
    for sec, (title, qs) in SECTIONS.items():
        if only and sec != only:
            continue
        print(f"\n===== {title} ({sec}) =====  Enter = skip, ? = example")
        for key, q, ex, kind in qs:
            v = ask(key, q, ex, kind, ans)
            if v:
                ans[key] = v
        f.write_text(json.dumps(ans, indent=1, ensure_ascii=False), encoding="utf-8")
    return ans


def L(v):
    return v if isinstance(v, list) else ([v] if v else [])


def bullets(v):
    return "\n".join(f"- {x}" for x in L(v)) or "- (open)"


def build(ans, brand):
    name = ans.get("name") or brand
    bdir = ROOT / "brands" / brand
    (bdir / "series").mkdir(parents=True, exist_ok=True)
    o = lambda k: ans.get(k) or "(open)"
    (bdir / "BRAND.md").write_text(f"""## Brand: {name}
Who it is for and how it feels: {o('what')} Audience: {o('audience')} Feel: {', '.join(L(ans.get('feel'))) or '(open)'}.
Tagline: {o('tagline')}. Handles: {', '.join(L(ans.get('handles'))) or '(open)'}.

### Charm (what makes it theirs)
{bullets(ans.get('charm'))}

### Never
{bullets(ans.get('never'))}
- Look to avoid: {', '.join(L(ans.get('avoid_like'))) or '(open)'}
- Never name on screen: {', '.join(L(ans.get('never_name'))) or '(open)'}

### Long form
- Opening: {o('opening')}. Hook: {o('hook_len')}.
- Length: {o('length')}. Pacing: {o('pacing')}.
- Graphics: {o('graphics')}. Music: {o('music_mood')}.
- Ending: {o('ending')}. Outro file: {o('outro_file')}.

### Reels / shorts
- Length: {o('r_len')}. Captions: {o('r_caps')}. Opening: {o('r_hook')}. Logo: {o('r_logo')}.
- Good moments: {', '.join(L(ans.get('r_moments'))) or '(open)'}. Platforms: {', '.join(L(ans.get('r_platforms'))) or '(open)'}.

### Thumbnail and titles
- Title formulas: {'; '.join(L(ans.get('t_formula'))) or '(open)'}. Length and case: {o('t_len')}.
- Use: {', '.join(L(ans.get('t_words_use'))) or '(open)'}. Avoid: {', '.join(L(ans.get('t_words_avoid'))) or '(open)'}.
- Thumbnails: {o('th_rules')}. Head shots: {o('th_headshots')}.
- Description: {o('d_shape')}. Standing tags: {', '.join(L(ans.get('tags'))) or '(open)'}.

### Voice for captions and descriptions
- Tone: {o('v_tone')}. Person: {o('v_person')}. Emoji: {o('v_emoji')}.
- Always: {', '.join(L(ans.get('v_always'))) or '(open)'}. Never: {', '.join(L(ans.get('v_never'))) or '(open)'}.
- A caption that sounds right: {o('v_sample')}

### Sponsors (this brand only; the list changes only when the owner says so)
{bullets(ans.get('sponsors'))}
- Disclosure: {o('disclose')}. Never sponsor or show: {', '.join(L(ans.get('s_never'))) or '(open)'}.

### Learned from the user's notes (newest last, with date)
""", encoding="utf-8")
    for item in L(ans.get("series_detail")) or [f"{s} | (open)" for s in L(ans.get("series"))]:
        p = [x.strip() for x in item.split("|")] + ["(open)"] * 7
        (bdir / "series" / f"{slug(p[0])}.md").write_text(f"""### Series: {p[0]}
- What an episode is: {p[1]}
- Story shape: {p[2]}
- Recurring bits, graphics, music mood: {p[3]}
- Title and thumbnail pattern: {p[4]}; thumbnail: {p[5]}
- Usual length: {p[6]}
- Episodes done: (title, date, job folder)
- Learned from the user's notes (newest last, with date):
""", encoding="utf-8")
    people = {}
    for item in L(ans.get("people")):
        p = [x.strip() for x in item.split("|")] + [""] * 4
        people[slug(p[0].split()[0] if p[0] else "person")] = {"title": p[0], "role": p[1], "handle": p[2], "sub": p[3] or p[2],
                                                           "initial": "".join(w[0] for w in p[0].split()[:2]).upper()}
    cols = {k: ans[k] for k in ("primary", "accent", "dark", "light") if ans.get(k)}
    style = {"name": name, "colors": cols, "cards": {"gradient": L(ans.get("gradient")) or [cols.get("primary", "#1F6FEB")], "fill": cols.get("dark", "#101418")},
             "fonts": {"title": ans.get("title_font"), "body": ans.get("body_font")}, "people": people,
             "logos": {"files": L(ans.get("logo_files")), "rules": ans.get("logo_rules")},
             "assets_root": str((ROOT / "assets" / brand).as_posix()), "your_assets_root": ans.get("assets_root"),
             "music_dir": ans.get("a_music_dir"), "sfx_dir": ans.get("a_sfx_dir"), "lut_library": ans.get("c_lut_dir"),
             "cameras": L(ans.get("c_cams")), "loudness": ans.get("a_loud") or "-14 LUFS", "shapes": ans.get("shapes"), "motion": ans.get("motion"),
             "reels": {"captions": ans.get("r_caps"), "length": ans.get("r_len")}, "rules": L(ans.get("never"))}
    (ROOT / "styles").mkdir(exist_ok=True)
    (ROOT / "styles" / f"{brand}.json").write_text(json.dumps(style, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for d in ASSET_DIRS:
        (ROOT / "assets" / brand / d).mkdir(parents=True, exist_ok=True)
    kit = ROOT / "brand_kit" / brand
    (kit / "NAMING.md").write_text(f"""# Names, titles and thumbnails: {name}
## On-screen names
Style: {o('name_style')}
{bullets(ans.get('people'))}
Tricky spellings: {', '.join(L(ans.get('pronounce'))) or '(open)'}. Never named: {', '.join(L(ans.get('never_name'))) or '(open)'}.
## Titles
Formulas:
{bullets(ans.get('t_formula'))}
Length and case: {o('t_len')}. Use: {', '.join(L(ans.get('t_words_use'))) or '(open)'}. Avoid: {', '.join(L(ans.get('t_words_avoid'))) or '(open)'}.
## Thumbnails
{o('th_rules')} Head shots: {o('th_headshots')}
## Files
Naming habit: {o('file_names')}
""", encoding="utf-8")
    (kit / "VOICE.md").write_text(f"""# Voice: {name}
Tone: {o('v_tone')}. Person: {o('v_person')}. Emoji: {o('v_emoji')}.
Always: {', '.join(L(ans.get('v_always'))) or '(open)'}
Never: {', '.join(L(ans.get('v_never'))) or '(open)'}
Sample: {o('v_sample')}
Inspirations: {', '.join(L(ans.get('inspirations'))) or '(open)'}
""", encoding="utf-8")
    (kit / "ASSETS.md").write_text(f"""# Assets: {name}
Drop files into `assets/{brand}/`: {', '.join(ASSET_DIRS)}.
Have: {', '.join(L(ans.get('have'))) or '(open)'}
Missing (ask Rocko to help make these): {', '.join(L(ans.get('need'))) or '(open)'}
Your own folders: assets {o('assets_root')}; music {o('a_music_dir')}; sfx {o('a_sfx_dir')}; LUTs {o('c_lut_dir')}.
Music licence: {o('a_music_src')}. Ducking: {o('a_duck')}.
Cameras: {', '.join(L(ans.get('c_cams'))) or '(open)'}. Look: {o('c_look')}.
Extra: {o('extra')}
""", encoding="utf-8")
    open_n = sum(1 for _, (_, qs) in SECTIONS.items() for k, *_ in qs if not ans.get(k))
    print(f"\nBuilt brand '{brand}': brands/{brand}/, styles/{brand}.json, brand_kit/{brand}/, assets/{brand}/. {open_n} question(s) left open.")
    try:
        import subprocess
        subprocess.run([sys.executable, str(ROOT / "library.py")], check=False)
    except Exception:
        pass


def write_questions():
    out = ["# Brand kit questions", "Answer in chat with Rocko, or fill in a JSON file and run `brand_setup.py --answers file.json`.", ""]
    for sec, (title, qs) in SECTIONS.items():
        out.append(f"## {title}  (`{sec}`)")
        out += [f"- **{k}**: {q}  _e.g. {ex}_" for k, q, ex, _ in qs]
        out.append("")
    p = ROOT / "brand_kit" / "QUESTIONS.md"
    p.parent.mkdir(exist_ok=True)
    p.write_text("\n".join(out), encoding="utf-8")
    print(p)


def main(argv):
    arg = lambda n: argv[argv.index(n) + 1] if n in argv and argv.index(n) + 1 < len(argv) else None
    if "--questions" in argv:
        return write_questions()
    if "--answers" in argv:
        ans = json.loads(Path(arg("--answers")).read_text(encoding="utf-8"))
        brand = arg("--brand") or slug(ans.get("name", "my-brand"))
        (ROOT / "brand_kit" / brand).mkdir(parents=True, exist_ok=True)
        (ROOT / "brand_kit" / brand / "answers.json").write_text(json.dumps(ans, indent=1, ensure_ascii=False), encoding="utf-8")
        return build(ans, brand)
    brand = arg("--brand")
    if not brand:
        name = input("What is the brand called? ").strip()
        brand = slug(name)
        first = {"name": name}
        (ROOT / "brand_kit" / brand).mkdir(parents=True, exist_ok=True)
        f = ROOT / "brand_kit" / brand / "answers.json"
        if not f.exists():
            f.write_text(json.dumps(first), encoding="utf-8")
    ans = interview(brand, arg("--section"))
    build(ans, brand)


if __name__ == "__main__":
    main(sys.argv[1:])
