# Brands and series

One crew, many brands. Say which brand and series an edit is for, for example:

## Where knowledge lives
| What was learned | Goes in |
|---|---|
| True for every video of every brand | `HOUSE_RULES.md` |
| Look, voice, charm, do's and don'ts of one brand | `brands/<brand>/BRAND.md` |
| True only for one series | `brands/<brand>/series/<series>.md` |
| Machine settings (colors, fonts, logos, LUTs, music paths, reel look) | `styles/<brand>.json` |

Never carry one brand's look, logo, music, sponsor or joke into another brand's file or video.
If it is unclear which brand or series a note belongs to, ask.

**Sponsors.** Each sponsor belongs to one brand. It is recorded in that brand's `BRAND.md` ("Sponsors") and never used on
another brand. A brand page's sponsor list changes only when the owner says so; contract details stay in the private partners file.

## Set up (2026-12-08; `crew brands` shows the live list)
| Brand | Id | Series | Style file |
|---|---|---|---|

A brand without a style file still works: `crew init ... --style <brand-id>` copies its brand and series notes into the brief;
the job just has no house cards, logo, LUT or music paths (plain titles, only assets the user names).

## Add a brand
1. Copy `_template/` to `brands/<brand-id>/` and fill in what is known; leave the rest "(open)".
3. Add the row above, check that `crew brands` lists it, and run `python3 library.py`.

## Add a series
Copy `_template/series/series-name.md` to `brands/<brand>/series/<series-id>.md`, then start jobs with
`crew init <job> <footage> --style <brand-id> --series <series-id>`.
