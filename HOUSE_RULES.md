# House rules: every video, every member

Set by the user. The brief may add to these; only the user relaxes them.

## Sound is smooth
- No cut jumps from loud to soft or soft to loud. Spoken segments sit within about 5 dB of each other.
- Every audio edge eases in and out: crossfades on dialogue cuts, fades on music, effects and nat sound. No hard starts or stops.
- Mix chain on the voice: rumble filter, light noise reduction, gentle expander, compressor, limiter. A final limiter on the master. `render` does this by default; settings live in `plan/audio.json` under `voice`.
- Use these gently. Pumping, chopped word endings and watery noise reduction are faults too.
- Music ducks under speech with a slow release, and changes on a story turn.
- Voice pocket in the music: while someone talks, the music also takes an EQ dip where speech is understood (centred about 3.2 kHz, covering about 2-5 kHz, -5 dB). It stays in through short gaps (up to 2.5 s) and opens only in long ones. `render` does this; check `analysis/music_eq.json`; settings in `plan/audio.json` under `music_eq`.
- Measure, never assume: `crew smooth` after every render. A person still has to listen.

## The opening holds people
- Someone is talking, or something clearly happens, within 1.5s. No logo, greeting or slow build first.
- Fast: about 8-12s of hook, no shot longer than 3s, then the logo for about 2s at most.
- Take the strongest, best-sounding lines from anywhere in the shoot and lay them over the most gripping picture of the action itself (for cooking: the knife, the cut, the pour). A short beat on the speaker's face is fine.
- End the hook on an open question. Do not show the payoff (for a cooking video, the finished inside).
- Hook lines keep their meaning: no splicing words into new sentences, and the video must deliver what they promise. Respect the brief's language rules.
- Energetic music from the first frame, ducked under the lines.

## Whole sentences

- Do not trust transcript end times: wait until the voice is silent, then leave at least 0.3 s (0.5 s at the end of a video or reel).
- No cut starts or ends mid-word or mid-sentence. Speech-to-text times are not proof (they stretch words over pauses): check the sound level at both ends, extend to the pause, and listen to every item `crew qc` lists under "no sentence cut off".
- After moving a cut point, re-anchor the angles, zooms and graphics on that segment.

## Cuts look smooth
- A punch-in keeps the food, hands and surroundings readable. To hide a jump cut use a small one (about 1.15-1.2); never go so tight the shot loses its context.
- Cover or punch in on every jump cut on the same camera.
- Switch shots on a pause or an action, not mid-word where it can be avoided.

## People
- Name and role of each person come from the brief. Name tag at the first clear look at that person.
- When the brief says who is making or doing the thing, titles, description and story treat that person as the lead.

## Flow
- Tighten sentences: dead pauses, fillers and restarts go, so the speaker sounds confident. A pause stays only for effect, usually with a pop zoom. Pace and flow beat length.

## Steady picture
- When choosing any clip (A-roll alternate, angle or B-roll), keep context and continuity first, then prefer the steadier footage (`crew shake "<job>" --clip <id> --start s --end s`). Jumpy movement is allowed only when it is the one shot that tells the moment, or the moment is meant to be chaotic.
- Handheld jitter gets a stabiliser (not the same thing as a camera-angle change). After the main clips are laid out, ec-stabilizer checks every shot on screen.
- Stabilised picture must look natural: no warped or swimming edges, no heavy punch-in. If it does not, find another fitting clip; if there is none, choose on the frames whether it looks better with or without, and write down why.

- Before stabilising, look for a steadier moment in the same clip; if the stabilised result looks worse than the original, turn it off.

## Endings
- A closing shot with no talking is short (about 5-6 s) and eases into the end screen. No long silent holds.

## Continuity
- Cuts and cutaways follow real order: place, hands, tools and state of the food match across every change. Out-of-time B-roll only as plain illustration of the words over it.

## Emphasis
- Pop zooms on moments of importance, comedy, awkwardness, surprise and "I messed up".

## Colour
- Secondary cameras match the primary. Exposure and highlights consistent from clip to clip; nothing blown out.

## Graphics and captions
- Reels: name lower thirds stay offset; graphics that explain something are centered, and now and then take the whole screen when the explanation calls for it (not every time).
- Lower thirds and cards slide or fade in, hold 3-5s by length, and leave the way they came.
- Captions are sentence-shaped and easy to read. Burned in over the hook only; the full set goes in the .srt.
- Any text that quotes or names something appears when it is actually said or seen, never over silence before it.

## Mix
- Separate voice, mic, natural, intro/outro, music and effects control, each with the right leveling and limiting. Nothing is louder than the person talking. Loudness by delivery (project.json): YouTube and social -14 LUFS, broadcast -24 LKFS. Always delivered in mono (left = right), reels too.

## Last pass
- A fresh checker reviews every member's work and the places where their work overlaps.

## Shorts and finishing (every brand)
- ALWAYS fix flash cuts: no shot shorter than about half a second, long form or reels. Check every finished render with `crew flashes <file>` and fix without being asked.
- Reels are cut from a clean render with no graphics (`crew cleanjob`), start and end every excerpt on a real cut, and keep shots about 1 s or longer.
- Thumbnail head shots: at the end of every shoot take a few posed stills of whoever is on camera; do not rely on video frames for a face cutout.
- Never stack cuts, punch-ins and a moving camera inside a few seconds; carry that stretch with one steady cutaway.

## Brands
- Brand and series are chosen per job. Their notes are in `brands/` and are copied into `brief.md`. A brand's look never goes into another brand's video.

## Colour and stabiliser checks
- No colour change when a graphic appears or disappears: all pieces limited-range yuv420p, ASS header TV.709.
- Saturation and brightness must match across every cut (neighbours within about 3 points); no shot may pop after a punch-in or contrast boost.
- If the stabiliser warps a shot, remove it (keep the original) rather than keep a warped shot.
- Before a final render, audit the whole video for these, show the owner a small render of any fix first.

- 3_Finals holds ONLY the most recent final render (video + captions, plus the upload sheet), kept separate from earlier versions. When a new final is made, move the previous final(s) into 2_Exports (versioned names), then put the new one in 3_Finals. Never overwrite a version.
