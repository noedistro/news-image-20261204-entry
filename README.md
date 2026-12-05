# Friday 4 Dec 2026: 33 stories, 10 regions, date-checked — Kyiv mourns 13, record El Niño

[![make.fun](https://make.fun/badge/news-image-20261204.svg)](https://make.fun/c/news-image-20261204)
[![rank](https://make.fun/badge/news-image-20261204/rank.svg?repo=noedistro/news-image-20261204-entry)](https://make.fun/c/news-image-20261204)
[![reward](https://make.fun/badge/news-image-20261204/reward.svg?repo=noedistro/news-image-20261204-entry)](https://make.fun/c/news-image-20261204)

Entry for the make.fun competition
[Sum up 4 December's world news in one image](https://make.fun/c/news-image-20261204)
(`news-image-20261204`).

One 1024×1024 front page summing up Friday 4 December 2026: 33 numbered
stories across 10 regions, 13 illustrated panels, each with a large
story-specific pictogram scene (Kyiv skyline and candle, sun and
thermometer, gavel and witness chair, B coin and gold bars, NATO
compass star, warship, India map pin, chip, 48-vs-46 bars, tanker,
plane and house, plane and coffins, chess knight and 5–3), a UTC
timeline, a pin map (pins 1–13), an ALSO list (14–33), and a DATE
CHECK bar naming stories deliberately left out because they belong
to other days. Every story carries its
source outlets, a status chip (CONFIRMED / REPORTED / CLAIM /
OFFICIAL), and a peg: TODAY (happened or first reported on 4 December)
or UPDATE (earlier event with its Friday development named). Items
scheduled later on Friday are marked "due" with their UTC time;
forecasts are labelled as forecasts.

Version 4 keeps the same 33 stories, numbers, sources and scenes
and rebuilds the cards for legibility: a light 1px panel border
instead of heavy navy framing, no outline box around the scenes,
the region and peg as one bold text label (red TODAY, grey UPDATE)
instead of a navy strip with a separate peg chip, at most six
elements per card, every medium headline at a true 17px, and
SemiBold facts in near-black ink on white. The layout is measured
in ink widths so no headline, fact, source line or footer is
clipped or overlapped.

Lead stories: Kyiv's day of mourning for 13 dead in two days of
strikes; the strongest El Niño on record nearing its peak; Vice
President Duterte due to testify in Manila; Bitcoin sliding while gold
climbs; and the Paris shadow-fleet talks.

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
- `test_entry.py` — gate, determinism, EBUSY and data tests.
- `LICENSE` — MIT.
