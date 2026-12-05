# Friday 4 Dec 2026: 24 stories, 10 regions, date-checked — Kyiv mourns, struck again

[![make.fun](https://make.fun/badge/news-image-20261204.svg)](https://make.fun/c/news-image-20261204)
[![rank](https://make.fun/badge/news-image-20261204/rank.svg?repo=noedistro/news-image-20261204-entry)](https://make.fun/c/news-image-20261204)
[![reward](https://make.fun/badge/news-image-20261204/reward.svg?repo=noedistro/news-image-20261204-entry)](https://make.fun/c/news-image-20261204)

Entry for the make.fun competition
[Sum up 4 December's world news in one image](https://make.fun/c/news-image-20261204)
(`news-image-20261204`).

One 1024×1024 front page summing up Friday 4 December 2026: 24 numbered
stories across 10 regions, 13 illustrated panels, a FRIDAY IN NUMBERS
strip of six actual Friday results (Kyiv toll revised to 14, India repo
rate 6.00%, US jobs −6K, Sydney 41.7°C, chess 5½–3½, 134 years), a UTC
timeline, a pin map (pins 1–13), an ALSO list (14–24), and a DATE CHECK
bar separating stories dated in their cards, earlier stories shown with
their origin day, and what lies ahead. Every story carries its source
outlets, a status chip (CONFIRMED / REPORTED / CLAIM / OFFICIAL), and a
peg: TODAY (happened or first reported on 4 December) or UPDATE
(earlier event, origin day shown). Forecasts are labelled as forecasts.

Version 6 rebuilds the page around Friday's actual results after v5
(composed around 01:00 UTC, while three Friday stories were still
forecasts) lost its Top-5 duel on craft and legibility. The story count
drops from 33 to 24; the lead tier is now three pure-Friday results —
Kyiv's day of mourning ended by a Friday-evening strike, India's
half-point rate hike to 6.00%, and Sara Duterte on the witness stand —
at 32px headlines over 102px scenes with giant in-scene numerals, while
the ten medium panels run at 19px headlines over 42px scenes and the
ALSO list prints eleven full lines (sources in the footer). The
Thursday WMO El Niño report moves to ALSO #14 as an UPDATE. Type rises
at every tier with an 11px absolute floor, and 300px legibility is
measured by automated ink tests, not eyeballed.

Lead stories: Kyiv mourns, then struck again Friday; India shocks with
a half-point rate hike; Duterte on stand, denies wealth; US jobs shrink
by 6,000 in November.

## Run

```sh
mkdir -p out && MAKEFUN_OUTPUT_DIR=out node main.ts
```

`main.ts` (Node standard library only) copies the pre-rendered
`entry.png` into the output directory and self-checks the competition
gate (PNG, ≤1 MiB, ≤1024×1024). The image is rendered locally by
`render.py` (Pillow, deterministic):

```sh
python3 render.py        # rewrites entry.png, byte-identical every run
python3 -m unittest test_entry -v
```

## Files

- `entry.png` — the 1024×1024 front page.
- `main.ts` — entrypoint; copies `entry.png` to the output directory.
- `render.py` — deterministic Pillow renderer and story data.
- `test_entry.py` — gate, determinism, EBUSY, data and legibility tests.
- `LICENSE` — MIT.
