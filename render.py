#!/usr/bin/env python3
"""Render entry.png for news-image-20261204 (Friday 4 December 2026).

v6: actual-Friday rebuild after the v5 Top-5 duel loss (W0 L3 on
craft and legibility: cluttered, harder to scan). v5 was composed
around 01:00 UTC, so three of its Friday stories were still
forecasts and two leads were Thursday events. v6 cuts 33 stories
to 24, leads with three pure-Friday results (Kyiv mourning then
struck again, India's half-point rate hike, Duterte on the stand),
demotes the Thursday WMO El Nino report to ALSO #14, adds a FRIDAY
IN NUMBERS strip of six actual Friday results, raises type at
every tier (32px lead headlines over 102px scenes with giant
in-scene numerals, 19px mediums, 13.5px ALSO lines, 11px absolute
floor), and prints full ALSO lines with sources in the footer.
Local-only build script: Pillow, fully deterministic (no clock,
no unseeded randomness). The grader never runs this; main.ts
copies the resulting entry.png. Every story carries a source, a
status chip (CONFIRMED / REPORTED / CLAIM / OFFICIAL) and a peg
(TODAY = happened or first reported Fri 4 Dec; UPDATE = earlier
event with its origin day shown).
"""
from PIL import Image, ImageDraw, ImageFont

W = H = 1024
FONT_DIR = "/usr/share/fonts/truetype/noto"

NAVY = (10, 24, 54)
PAPER = (244, 244, 242)
INK = (16, 16, 20)
MUTED = (105, 110, 120)
GOLD = (212, 172, 40)
RED = (190, 30, 30)
TEAL = (10, 104, 110)
GREEN = (26, 112, 54)
AMBER = (168, 104, 6)
CARD = (255, 255, 255)
BORDER = (185, 193, 205)
HAIRLINE = (210, 215, 224)
DATE_BORDER = (210, 190, 130)
BADGE_OUTLINE = (170, 140, 60)
STRIP_BG = (255, 243, 205)
DATE_BG = (255, 243, 205)
MAP_BG = (228, 238, 248)
LAND = (196, 214, 190)

# v6 tier type sizes, honest: every value is the size actually
# drawn. The absolute floor is 11px (v5: 9.5px); headlines that
# do not fit are shortened in words, never shrunk.
FS = {
    "date": 50, "masthead_title": 12, "masthead_side": 11.5,
    "strip_num": 44, "strip_label": 11.5, "strip_ref": 11,
    "timeline": 12,
    "lead_head": 32, "med_head": 19,
    "lead_facts": 15.5, "med_facts": 13, "why": 13,
    "label_lead": 12, "label_med": 11.5,
    "badge_lead": 15, "badge_med": 11.5,
    "src": 11, "chip": 11,
    "also_head": 13.5, "also_meta": 11,
    "date_check": 11, "footer": 11, "min": 11,
}

# v6 ink-measured tier layout (PLAN-v6 Session B patch). Tiers:
# masthead 0-90, strip 94-156, timeline 160-182, leads 186-486,
# mediums 492-650 / 656-814, bottom 820-962, date 966-992,
# footer 996-1022. Heights sum 984 + gaps 38 = 1022, gaps >= 4.
LAYOUT = {
    "margin": 12,
    "gutter_lead": 12, "gutter_med": 8, "gutter_bottom": 10,
    "pad_text": 4, "scene_inset": 4,
    "lead_w": (1000 - 2 * 12) / 3, "med_w": (1000 - 4 * 8) / 5,
    "lead_text_w": (1000 - 2 * 12) / 3 - 8,
    "med_text_w": (1000 - 4 * 8) / 5 - 8,
    "lead_wrap_w": (1000 - 2 * 12) / 3 - 8,
    "med_wrap_w": (1000 - 4 * 8) / 5 - 8,
    "border_w": 1, "border_color": BORDER,
    "masthead_h": 90,
    "strip_y": 94, "strip_h": 62, "strip_gutter": 5.6,
    "timeline_y": 160, "timeline_h": 22, "timeline_x0": 104,
    "timeline_pad": 14, "timeline_gap": 10,
    "leads_y": 186, "lead_h": 300,
    "med_y1": 492, "med_y2": 656, "med_h": 158,
    "lead_label_y": 110, "med_label_y": 45,
    "lead_head_y": 125, "lead_head_pitch": 36,
    "med_head_y": 54, "med_head_pitch": 23,
    "lead_facts_y": 202, "lead_facts_pitch": 18,
    "med_facts_y": 102, "med_facts_pitch": 15,
    "divider_from_bottom_lead": 22, "divider_from_bottom_med": 22,
    "chip_h": 16,
    "bottom_y": 820, "bottom_h": 142, "map_w": 300,
    "map_box_x": 10, "map_box_y": 22, "map_box_w": 280, "map_box_h": 112,
    "also_line_y": 20, "also_pitch": 20,
    "date_y": 966, "date_h": 26, "date_text_w": 988,
    "date_line1_y": 2, "date_pitch": 11,
    "footer_y1": 996, "footer_y2": 1009,
}

SCENE_H_LEAD = 102
SCENE_H_MED = 42

CHIP_COLORS = {
    "CONFIRMED": GREEN,
    "REPORTED": (70, 90, 160),
    "CLAIM": AMBER,
    "OFFICIAL": TEAL,
}
PEG_COLORS = {"TODAY": RED, "UPDATE": (110, 110, 120)}


def font(name, size):
    return ImageFont.truetype(f"{FONT_DIR}/{name}", size)


SERIF = "NotoSerif-Bold.ttf"
SANS = "NotoSans-Regular.ttf"
SANSB = "NotoSans-Bold.ttf"
SANSS = "NotoSans-SemiBold.ttf"

# Facts SemiBold INK on white (contrast >= 15:1, tested); sources
# Regular INK at a fixed 11px (no shrink below the floor). MUTED
# is kept for ALSO meta and footer only.
FACTS_COLOR = INK
FACTS_FONT_NAME = SANSS
SRC_COLOR = INK
SRC_FONT_NAME = SANS

# --- story data ------------------------------------------------------
# Panel: n, region, peg, chip, badge, headline(2 lines), facts, why, src, scene
PANELS = [
    dict(n=1, region="EUROPE · UKRAINE", peg="TODAY", chip="CONFIRMED",
         badge="14 DEAD",
         head=["Kyiv mourns, then", "struck again Friday"],
         facts="Thu strikes: 5 dead, 31 hurt. Mourned as 13 Fri; prosecutors Fri: toll 14, 88 hurt. Fri evening hit: 2 dead, 12 hurt.",
         why="Why: even a day of mourning was not safe.",
         src="Reuters · Kyiv Independent", scene="kyiv"),
    dict(n=2, region="S ASIA · INDIA", peg="TODAY", chip="OFFICIAL",
         badge="6.00%",
         head=["India shocks with", "half-point rate hike"],
         facts="Fri 10:00 IST (04:30 UTC): repo 5.50% to 6.00%, +50bp vs +25bp expected. MPC 5–1; biggest hike since Sep 2022.",
         why="Why: borrowing costs rise for 1.4bn people.",
         src="RBI · Reuters", scene="rbi"),
    dict(n=3, region="SE ASIA · PHILIPPINES", peg="TODAY", chip="CONFIRMED",
         badge="DAY 49",
         head=["Duterte on stand,", "denies wealth"],
         facts="Day 49, Fri 02:00 UTC. Volunteered, ~11h sitting; denies ₱817.87M unexplained wealth. Defence rested; vote ~17 Dec.",
         why="Why: 2028 frontrunner's future on the stand.",
         src="Reuters · Xinhua", scene="duterte"),
    dict(n=4, region="N AMERICA · USA", peg="TODAY", chip="OFFICIAL",
         badge="-6K",
         head=["US jobs shrink", "by 6,000 in Nov"],
         facts="Payrolls -6K Fri 13:30 UTC vs +90K seen; jobless 4.0%.",
         why="", src="BLS · Reuters", scene="jobs"),
    dict(n=5, region="M EAST · HORMUZ", peg="TODAY", chip="CLAIM",
         badge="3 TANKERS?",
         head=["Iran says mines", "hit 3 tankers"],
         facts="IRGC Fri: 3 mined, unverified. No ship named.",
         why="", src="Reuters", scene="hormuz"),
    dict(n=6, region="EUROPE · FRANCE", peg="TODAY", chip="OFFICIAL",
         badge="~670 SHIPS",
         head=["40 nations squeeze", "shadow fleet"],
         facts="Fri 09:00 GMT: ~670 ships (1 Dec). 37 delegations.",
         why="", src="AP · MFA France", scene="tanker"),
    dict(n=7, region="E ASIA · N KOREA", peg="TODAY", chip="REPORTED",
         badge="BY TRAIN",
         head=["Kim home by train", "after China visit"],
         facts="Early Fri (Pyongyang time), home. 'New higher stage'.",
         why="", src="KCNA · Reuters", scene="train"),
    dict(n=8, region="S AMERICA · VENEZUELA", peg="TODAY", chip="CONFIRMED",
         badge="27 MONTHS",
         head=["González home", "after 27 months"],
         facts="Thu 21:16 local = Fri 01:16 UTC; 2024 warrant stands.",
         why="", src="AP", scene="planehome"),
    dict(n=9, region="GLOBAL · SPORT", peg="TODAY", chip="CONFIRMED",
         badge="5½–3½",
         head=["Game 9 drawn;", "Sindarov 5½–3½"],
         facts="Fri 14:00 UTC, drawn in 41 moves; Game 10 Sun.",
         why="", src="FIDE · Chess.com", scene="chess"),
    dict(n=10, region="GLOBAL · MARKETS", peg="TODAY", chip="CONFIRMED",
         badge="-12.3% 24H",
         head=["Bitcoin slides", "again Friday"],
         facts="Thu low $50,926; Fri 03:00 UTC -12.3%/24h. Gold $3,698.",
         why="", src="Reuters · TokenPost", scene="markets"),
    dict(n=11, region="S AMERICA · GUIANA", peg="TODAY", chip="CONFIRMED",
         badge="134 YEARS",
         head=["Six ancestors", "home, 134 years on"],
         facts="Paris handover Thu; Cayenne Fri. 33 taken 1892, 8 died.",
         why="", src="AFP · AP", scene="ancestors"),
    dict(n=12, region="OCEANIA · AUSTRALIA", peg="TODAY", chip="OFFICIAL",
         badge="41.7°C",
         head=["Sydney swelters", "at 41.7°C Friday"],
         facts="Airport 41.7°C Fri; Hill 40.3°C. December records fell.",
         why="", src="BoM · ABC", scene="sydney"),
    dict(n=13, region="S ASIA · INDIA", peg="UPDATE", chip="CONFIRMED",
         badge="850 CAP",
         head=["India's new map", "goes to the states"],
         facts="Thu 177–65; cap 850 from 543. Needs 14/28 states.",
         why="", src="PTI", scene="india"),
]

# ALSO: n, headline, region-day, peg, chip, source (footer form)
ALSO = [
    (14, "El Niño +3.6C forecast", "GLOBAL·Thu", "UPDATE", "OFFICIAL", "WMO 3 Dec"),
    (15, "Syria 4 dead: accident?", "M EAST·Thu", "UPDATE", "CLAIM", "Reuters/AP 3 Dec"),
    (16, "Eisenkot 48–46; Sun due", "M EAST·Thu", "UPDATE", "CONFIRMED", "Reuters 3 Dec"),
    (17, "Gambia 1.14M vote Sat", "AFRICA·Fri", "TODAY", "CONFIRMED", "Xinhua 4 Dec"),
    (18, "Nepal toll 5,366 dead", "S ASIA·Thu", "UPDATE", "CONFIRMED", "NDRRMA 3 Dec"),
    (19, "Rubio: Russia not serious", "EUROPE·Thu", "UPDATE", "REPORTED", "WSJ 3 Dec"),
    (20, "Gaza floods: 80 MPs act", "M EAST·Thu", "UPDATE", "CONFIRMED", "Al Jazeera 3 Dec"),
    (21, "3,302 billionaires $19.7T", "GLOBAL·Thu", "UPDATE", "OFFICIAL", "UBS 3 Dec"),
    (22, "S Sudan rolls close 5 Dec", "AFRICA·Fri", "UPDATE", "CONFIRMED", "NEC"),
    (23, "S Korea EV goal 2M 2030", "E ASIA·Wed", "UPDATE", "OFFICIAL", "Yonhap 2 Dec"),
    (24, "Nvidia: records to 2023", "N AMERICA·Thu", "UPDATE", "REPORTED", "Senate 3 Dec"),
]

# FRIDAY IN NUMBERS: value, two-line label, card it points to.
# All six are actual Friday results (minus is ASCII hyphen:
# U+2212 is tofu in Noto, see the glyph test).
STRIP = [
    ("14", "Kyiv dead 2–3 Dec,\nrevised Fri", 1),
    ("6.00%", "India repo rate,\n+50bp Fri", 2),
    ("-6K", "US jobs in Nov,\nvs +90K seen", 4),
    ("41.7°C", "Sydney Airport,\nFri peak", 12),
    ("5½–3½", "Chess: Sindarov\nafter Game 9", 9),
    ("134", "years: six ancestors\nhome", 11),
]

# Timeline chips: time, label, card whose facts carry the time.
TIMELINE = [
    ("01:16", "González", 8),
    ("02:00", "Duterte", 3),
    ("04:30", "RBI +50bp", 2),
    ("09:00", "Paris", 6),
    ("13:30", "Jobs -6K", 4),
    ("14:00", "Chess G9", 9),
    ("Fri eve", "Kyiv hit", 1),
]

DATE_CHECK = ("DATED IN CARD, NOT FRIDAY EVENTS: Kyiv toll covers 2–3 Dec strikes, revised Fri · "
              "Bitcoin crash Thu, slid Fri. UPDATE, DAY SHOWN: El Niño Thu · Syria officers Thu · "
              "India map Thu · Nepal Thu · Rubio Thu · Gaza MPs Thu · UBS Thu · Korea EV Wed · "
              "Nvidia Thu. AHEAD: Gambia vote Sat · S Sudan rolls close Sat · Eisenkot Sun · "
              "Chess G10 Sun · Duterte vote ~17 Dec.")

FOOTER1 = ("SOURCES: 14 WMO 3 Dec· 15 Reuters/AP 3 Dec· 16 Reuters 3 Dec· 17 Xinhua 4 Dec· "
           "18 NDRRMA 3 Dec· 19 WSJ 3 Dec· 20 Al Jazeera 3 Dec· 21 UBS 3 Dec· 22 NEC· "
           "23 Yonhap 2 Dec· 24 Senate 3 Dec")
FOOTER2 = ("CHIPS: CONFIRMED verified · REPORTED credible · CLAIM disputed · OFFICIAL authority · "
           "TODAY Fri 4 Dec 2026 · UPDATE earlier, day shown · UTC unless marked · "
           "Compiled after Friday (UTC).")

MASTHEAD_COUNT = "24 STORIES · 10 REGIONS · TIMES UTC · DATE-CHECKED · EVERY STORY SOURCED"
MASTHEAD_LEAD = ("Kyiv mourns, struck again · India shocks with half-point hike · "
                 "Duterte takes the stand · US jobs shrink 6,000")

ALSO_TITLE = "ALSO – 14–24 · red = TODAY, grey = UPDATE"


# --- pictogram scenes ------------------------------------------------
# Lead scenes carry a giant in-scene numeral (ink >= 56px) plus at
# most three large motifs; medium scenes carry one or two motifs
# filling the frame. Banned: arcs, thin diagonal streaks, rows of
# tiny motifs, wave zigzags (they read as artefacts at 300px).
def scene_kyiv(d, x, y, w, h):
    # Mourning then struck again: numeral 14 (revised toll), one
    # large lit candle, skyline, flag at half-mast.
    d.rectangle([x, y, x + w, y + h], fill=(96, 116, 160))
    base = y + h * 0.82
    for fx, fh, fw in [(0.3, 0.4, 0.12), (0.44, 0.58, 0.11), (0.57, 0.36, 0.13),
                       (0.72, 0.52, 0.11)]:
        bx = x + w * fx
        d.rectangle([bx, base - h * fh, bx + w * fw, base], fill=(20, 28, 52))
    d.rectangle([x, base, x + w, y + h], fill=(88, 108, 150))
    d.text((x + 8, y + 2), "14", font=font(SANSB, 80), fill=(255, 228, 140))
    fx = x + w * 0.92
    d.line([fx, y + h * 0.1, fx, base], fill=(230, 234, 244), width=3)
    d.rectangle([fx, y + h * 0.38, fx + w * 0.07, y + h * 0.5], fill=(70, 130, 200))
    d.rectangle([fx, y + h * 0.5, fx + w * 0.07, y + h * 0.62], fill=(242, 202, 70))
    cx = x + w * 0.5
    d.ellipse([cx - w * 0.06, y + h * 0.36, cx + w * 0.06, y + h * 0.7], fill=(255, 214, 110))
    d.polygon([(cx - w * 0.03, y + h * 0.54), (cx + w * 0.03, y + h * 0.54),
               (cx, y + h * 0.26)], fill=(255, 166, 52))
    d.ellipse([cx - w * 0.025, y + h * 0.46, cx + w * 0.025, y + h * 0.64], fill=(255, 196, 84))
    d.rectangle([cx - w * 0.05, y + h * 0.68, cx + w * 0.05, y + h * 0.96], fill=(250, 246, 232))
    d.rectangle([cx - w * 0.08, y + h * 0.93, cx + w * 0.08, y + h * 0.98], fill=(150, 120, 70))


def scene_rbi(d, x, y, w, h):
    # Half-point hike: numeral 6.00% over two rate bars (5.50 to
    # 6.00) with a thick rising arrow.
    d.rectangle([x, y, x + w, y + h], fill=(240, 246, 238))
    d.text((x + 8, y + 2), "6.00%", font=font(SANSB, 80), fill=(85, 105, 172))
    base = y + h * 0.96
    ax0, bx0 = x + w * 0.72, x + w * 0.86
    bw = w * 0.1
    ah, bh = h * 0.34, h * 0.5
    d.rectangle([ax0, base - ah, ax0 + bw, base], fill=(120, 140, 170))
    d.rectangle([bx0, base - bh, bx0 + bw, base], fill=RED)
    d.line([x + w * 0.7, base, x + w * 0.98, base], fill=INK, width=3)
    d.line([ax0 + bw / 2, base - ah - h * 0.05, bx0 + bw / 2, base - bh - h * 0.05],
           fill=RED, width=6)
    d.polygon([(bx0 + bw / 2 + w * 0.03, base - bh - h * 0.11),
               (bx0 + bw / 2 - w * 0.015, base - bh - h * 0.02),
               (bx0 + bw / 2 + w * 0.015, base - bh + h * 0.02)], fill=RED)
    lf = font(SANSB, 11)
    d.text((ax0 + bw / 2 - d.textlength("5.50", font=lf) / 2, base - ah + 3),
           "5.50", font=lf, fill=(255, 255, 255))
    d.text((bx0 + bw / 2 - d.textlength("6.00", font=lf) / 2, base - bh + 3),
           "6.00", font=lf, fill=(255, 255, 255))


def scene_duterte(d, x, y, w, h):
    # On the stand: a witness stand and a large microphone at the
    # left, clear of the denied-wealth numeral.
    d.rectangle([x, y, x + w, y + h], fill=(240, 232, 210))
    d.text((x + w * 0.215, y + 4), "₱817M", font=font(SANSB, 76), fill=(85, 105, 172))
    # witness stand: back panel, seat slab, legs
    d.rectangle([x + w * 0.02, y + h * 0.42, x + w * 0.055, y + h * 0.72], fill=(70, 92, 140))
    d.rectangle([x + w * 0.02, y + h * 0.7, x + w * 0.16, y + h * 0.8], fill=(50, 68, 108))
    d.rectangle([x + w * 0.035, y + h * 0.8, x + w * 0.06, y + h * 0.97], fill=(50, 68, 108))
    d.rectangle([x + w * 0.125, y + h * 0.8, x + w * 0.15, y + h * 0.97], fill=(50, 68, 108))
    # large microphone in front of the stand
    mx = x + w * 0.125
    d.ellipse([mx - w * 0.04, y + h * 0.26, mx + w * 0.04, y + h * 0.5],
              fill=(30, 30, 38), outline=(150, 150, 160), width=2)
    d.line([mx, y + h * 0.5, mx, y + h * 0.92], fill=(30, 30, 38), width=5)
    d.line([mx - w * 0.035, y + h * 0.92, mx + w * 0.035, y + h * 0.92], fill=(30, 30, 38), width=5)


def scene_jobs(d, x, y, w, h):
    # Payrolls shrink: one tall negative bar under the zero line.
    d.rectangle([x, y, x + w, y + h], fill=(240, 242, 246))
    zero = y + h * 0.36
    d.line([x + w * 0.05, zero, x + w * 0.95, zero], fill=INK, width=3)
    d.rectangle([x + w * 0.34, zero, x + w * 0.56, y + h * 0.94], fill=RED)
    d.rectangle([x + w * 0.66, zero - h * 0.2, x + w * 0.82, zero], fill=(140, 150, 165))
    jf = font(SANSB, 16)
    d.text((x + w * 0.45 - d.textlength("-6K", font=jf) / 2, zero + h * 0.14),
           "-6K", font=jf, fill=(255, 255, 255))


def scene_hormuz(d, x, y, w, h):
    # Claim scene: a small tanker, a spiked naval mine, and a
    # large question mark (the claim is unverified).
    d.rectangle([x, y, x + w, y + h * 0.6], fill=(182, 214, 236))
    d.rectangle([x, y + h * 0.6, x + w, y + h], fill=(52, 114, 164))
    d.polygon([(x + w * 0.05, y + h * 0.62), (x + w * 0.48, y + h * 0.62),
               (x + w * 0.42, y + h * 0.82), (x + w * 0.12, y + h * 0.82)], fill=(95, 105, 122))
    d.rectangle([x + w * 0.36, y + h * 0.42, x + w * 0.46, y + h * 0.62], fill=(226, 230, 238))
    mx, my, mr = x + w * 0.66, y + h * 0.62, h * 0.17
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-0.7, -0.7), (0.7, -0.7),
                   (-0.7, 0.7), (0.7, 0.7)]:
        d.line([mx + dx * mr * 0.8, my + dy * mr * 0.8, mx + dx * mr * 1.5, my + dy * mr * 1.5],
               fill=(30, 34, 44), width=3)
    d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(30, 34, 44))
    d.text((x + w * 0.83, y + h * 0.02), "?", font=font(SERIF, 30), fill=RED)


def scene_tanker(d, x, y, w, h):
    # Shadow-fleet squeeze: one large tanker inside an inspection
    # ring (distinct from the small Hormuz tanker and mine).
    d.rectangle([x, y, x + w, y + h * 0.6], fill=(198, 222, 240))
    d.rectangle([x, y + h * 0.6, x + w, y + h], fill=(64, 124, 168))
    d.polygon([(x + w * 0.08, y + h * 0.66), (x + w * 0.92, y + h * 0.66),
               (x + w * 0.86, y + h * 0.86), (x + w * 0.16, y + h * 0.86)], fill=(100, 110, 128))
    for i in range(3):
        d.rectangle([x + w * (0.2 + i * 0.16), y + h * 0.52, x + w * (0.34 + i * 0.16),
                     y + h * 0.66], fill=(168, 96, 58))
    d.rectangle([x + w * 0.76, y + h * 0.36, x + w * 0.88, y + h * 0.66], fill=(226, 230, 238))
    fx = x + w * 0.79
    d.rectangle([fx, y + h * 0.2, fx + w * 0.02, y + h * 0.32], fill=(40, 80, 170))
    d.rectangle([fx + w * 0.02, y + h * 0.2, fx + w * 0.04, y + h * 0.32], fill=(255, 255, 255))
    d.rectangle([fx + w * 0.04, y + h * 0.2, fx + w * 0.06, y + h * 0.32], fill=RED)
    d.ellipse([x + w * 0.04, y + h * 0.14, x + w * 0.96, y + h * 0.94], outline=TEAL, width=3)


def scene_train(d, x, y, w, h):
    # Home by train: a long train with a flag on the locomotive.
    d.rectangle([x, y, x + w, y + h], fill=(204, 226, 244))
    d.rectangle([x, y + h * 0.82, x + w, y + h], fill=(120, 130, 140))
    ty0, ty1 = y + h * 0.38, y + h * 0.78
    # two carriages then the locomotive at the right
    for cx0 in (0.04, 0.36):
        d.rectangle([x + w * cx0, ty0, x + w * (cx0 + 0.28), ty1], fill=(90, 130, 180),
                    outline=(30, 50, 84), width=2)
        for i in range(3):
            wx = x + w * (cx0 + 0.04 + i * 0.08)
            d.rectangle([wx, ty0 + h * 0.08, wx + w * 0.05, ty0 + h * 0.24], fill=(220, 236, 250))
    d.polygon([(x + w * 0.68, ty0), (x + w * 0.92, ty0), (x + w * 0.97, ty1),
               (x + w * 0.68, ty1)], fill=(70, 110, 165), outline=(30, 50, 84), width=2)
    d.rectangle([x + w * 0.72, ty0 + h * 0.06, x + w * 0.82, ty0 + h * 0.22], fill=(220, 236, 250))
    for wx in (0.1, 0.26, 0.42, 0.58, 0.74, 0.9):
        d.ellipse([x + w * wx, y + h * 0.76, x + w * wx + w * 0.05, y + h * 0.9], fill=(30, 30, 38))
    fx = x + w * 0.7
    d.line([fx, ty0, fx, y + h * 0.12], fill=(30, 30, 38), width=3)
    d.rectangle([fx, y + h * 0.12, fx + w * 0.11, y + h * 0.2], fill=(40, 80, 170))
    d.rectangle([fx, y + h * 0.2, fx + w * 0.11, y + h * 0.28], fill=RED)
    d.rectangle([fx, y + h * 0.28, fx + w * 0.11, y + h * 0.36], fill=(40, 80, 170))
    d.ellipse([fx + w * 0.04, y + h * 0.21, fx + w * 0.07, y + h * 0.27], fill=(255, 255, 255))


def draw_plane(d, x, y, w, h, wing):
    # Shared chunky side-view plane: fuselage, wing, tail fin.
    d.polygon([(x, y + h * 0.42), (x + w * 0.78, y + h * 0.3), (x + w * 0.96, y + h * 0.42),
               (x + w * 0.78, y + h * 0.54), (x, y + h * 0.54)], fill=(244, 247, 250),
              outline=(70, 80, 95), width=2)
    d.polygon([(x + w * 0.36, y + h * 0.5), (x + w * 0.54, y + h * 0.86),
               (x + w * 0.64, y + h * 0.5)], fill=wing)
    d.polygon([(x + w * 0.02, y + h * 0.42), (x - w * 0.02, y + h * 0.12),
               (x + w * 0.12, y + h * 0.44)], fill=wing)
    for i in range(3):
        wx = x + w * (0.56 + i * 0.11)
        d.ellipse([wx, y + h * 0.38, wx + w * 0.055, y + h * 0.47], fill=(70, 110, 160))


def scene_planehome(d, x, y, w, h):
    # Back home after 27 months: a large plane over a large house.
    d.rectangle([x, y, x + w, y + h], fill=(198, 226, 244))
    draw_plane(d, x + w * 0.06, y + h * 0.04, w * 0.62, h * 0.52, (200, 60, 60))
    hx, hy = x + w * 0.62, y + h * 0.52
    d.polygon([(hx - w * 0.04, hy + h * 0.14), (hx + w * 0.15, hy - h * 0.08),
               (hx + w * 0.34, hy + h * 0.14)], fill=(150, 62, 48))
    d.rectangle([hx, hy + h * 0.14, hx + w * 0.3, hy + h * 0.44], fill=(252, 248, 238),
                outline=(120, 96, 70), width=2)
    d.rectangle([hx + w * 0.12, hy + h * 0.26, hx + w * 0.19, hy + h * 0.44], fill=(110, 74, 44))
    d.rectangle([x, y + h * 0.94, x + w, y + h], fill=(104, 142, 96))


def scene_chess(d, x, y, w, h):
    # Game 9 drawn: one large knight and the updated score.
    d.rectangle([x, y, x + w, y + h], fill=(246, 240, 226))
    pts = [(0.08, 0.88), (0.4, 0.88), (0.34, 0.5), (0.44, 0.38), (0.46, 0.28),
           (0.36, 0.16), (0.28, 0.04), (0.22, 0.14), (0.12, 0.32), (0.1, 0.6)]
    d.polygon([(x + w * fx, y + h * fy) for fx, fy in pts], fill=(30, 30, 38))
    d.ellipse([x + w * 0.28, y + h * 0.22, x + w * 0.325, y + h * 0.3], fill=(246, 240, 226))
    for i in range(4):
        col = (238, 224, 194) if i % 2 == 0 else (150, 110, 70)
        d.rectangle([x + w * (0.05 + i * 0.1), y + h * 0.9, x + w * (0.15 + i * 0.1),
                     y + h * 0.99], fill=col)
    d.text((x + w * 0.52, y + h * 0.2), "5½–3½", font=font(SERIF, 24), fill=(30, 30, 38))


def scene_markets(d, x, y, w, h):
    # Bitcoin slides again: B coin, thick down arrow with its 24h
    # label, gold bars (gold fell on Friday too, no up arrow).
    d.rectangle([x, y, x + w, y + h], fill=(240, 242, 246))
    r = h * 0.34
    cx, cy = x + w * 0.27, y + h * 0.42
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(242, 162, 42),
              outline=(166, 98, 14), width=3)
    bf = font(SANSB, 18)
    d.text((cx - d.textlength("B", font=bf) / 2, cy - h * 0.24), "B", font=bf,
           fill=(255, 255, 255))
    d.line([x + w * 0.44, y + h * 0.18, x + w * 0.52, y + h * 0.58], fill=RED, width=6)
    d.polygon([(x + w * 0.53, y + h * 0.74), (x + w * 0.6, y + h * 0.52),
               (x + w * 0.46, y + h * 0.54)], fill=RED)
    d.text((x + w * 0.42, y + h * 0.64), "-12%", font=font(SANSB, 14), fill=RED)
    gx, gy = x + w * 0.62, y + h * 0.68
    d.polygon([(gx, gy + h * 0.24), (gx + w * 0.3, gy + h * 0.24),
               (gx + w * 0.25, gy), (gx + w * 0.05, gy)], fill=(232, 186, 60),
              outline=(150, 110, 20), width=2)
    d.polygon([(gx + w * 0.06, gy - h * 0.02), (gx + w * 0.26, gy - h * 0.02),
               (gx + w * 0.21, gy - h * 0.24), (gx + w * 0.11, gy - h * 0.24)],
              fill=(246, 206, 84), outline=(150, 110, 20), width=2)


def scene_ancestors(d, x, y, w, h):
    # Six ancestors flown home: a plane above three coffins.
    d.rectangle([x, y, x + w, y + h], fill=(242, 236, 218))
    draw_plane(d, x + w * 0.34, y + h * 0.02, w * 0.58, h * 0.4, (40, 80, 170))
    for fx, col in [(0.08, (145, 108, 64)), (0.36, (165, 125, 75)), (0.64, (145, 108, 64))]:
        cx0, cy0 = x + w * fx, y + h * 0.48
        cw, ch = w * 0.2, h * 0.46
        d.polygon([(cx0 + cw * 0.3, cy0), (cx0 + cw * 0.7, cy0), (cx0 + cw, cy0 + ch * 0.3),
                   (cx0 + cw * 0.78, cy0 + ch), (cx0 + cw * 0.22, cy0 + ch),
                   (cx0, cy0 + ch * 0.3)], fill=col, outline=(96, 66, 36), width=2)
        d.line([cx0 + cw * 0.5, cy0 + ch * 0.12, cx0 + cw * 0.5, cy0 + ch * 0.5],
               fill=(240, 230, 200), width=3)
        d.line([cx0 + cw * 0.34, cy0 + ch * 0.28, cx0 + cw * 0.66, cy0 + ch * 0.28],
               fill=(240, 230, 200), width=3)
    d.rectangle([x, y + h * 0.94, x + w, y + h], fill=(150, 125, 90))


def scene_sydney(d, x, y, w, h):
    # Record heat: one large sun, one large thermometer, the peak.
    d.rectangle([x, y, x + w, y + h], fill=(176, 216, 240))
    scx, scy, sr = x + w * 0.24, y + h * 0.5, h * 0.3
    for dx, dy in [(-1, 0), (1, 0), (0, -1), (0, 1), (-0.7, -0.7), (0.7, -0.7)]:
        d.line([scx + dx * sr * 1.25, scy + dy * sr * 1.25,
                scx + dx * sr * 1.5, scy + dy * sr * 1.5], fill=(240, 130, 40), width=4)
    d.ellipse([scx - sr, scy - sr, scx + sr, scy + sr], fill=(238, 106, 44))
    d.ellipse([scx - sr * 0.62, scy - sr * 0.62, scx + sr * 0.62, scy + sr * 0.62],
              fill=(250, 186, 70))
    tx = x + w * 0.52
    d.rounded_rectangle([tx, y + h * 0.06, tx + w * 0.07, y + h * 0.74], 5,
                        fill=(250, 250, 250), outline=INK, width=2)
    d.rectangle([tx + 2, y + h * 0.24, tx + w * 0.07 - 2, y + h * 0.74], fill=RED)
    d.ellipse([tx - w * 0.02, y + h * 0.68, tx + w * 0.09, y + h * 0.97], fill=RED,
              outline=INK, width=2)
    d.text((x + w * 0.66, y + h * 0.3), "41.7", font=font(SANSB, 18), fill=RED)


def scene_india(d, x, y, w, h):
    # The new map goes to the states: India's outline, one pin.
    d.rectangle([x, y, x + w, y + h], fill=(248, 240, 218))
    pts = [(0.42, 0.06), (0.62, 0.12), (0.82, 0.18), (0.78, 0.3), (0.66, 0.34),
           (0.6, 0.48), (0.54, 0.64), (0.44, 0.92), (0.36, 0.66), (0.3, 0.5),
           (0.26, 0.4), (0.14, 0.34), (0.18, 0.24), (0.28, 0.14)]
    d.polygon([(x + w * fx, y + h * fy) for fx, fy in pts],
              fill=(242, 162, 62), outline=(150, 88, 24), width=3)
    px, py = x + w * 0.42, y + h * 0.24
    d.ellipse([px - w * 0.05, py - h * 0.16, px + w * 0.05, py + h * 0.05], fill=RED,
              outline=(255, 255, 255), width=2)
    d.polygon([(px - w * 0.035, py + h * 0.02), (px + w * 0.035, py + h * 0.02),
               (px, py + h * 0.22)], fill=RED)
    d.ellipse([px - w * 0.018, py - h * 0.09, px + w * 0.018, py - h * 0.01],
              fill=(255, 255, 255))


SCENES = {
    "kyiv": scene_kyiv, "rbi": scene_rbi, "duterte": scene_duterte,
    "jobs": scene_jobs, "hormuz": scene_hormuz, "tanker": scene_tanker,
    "train": scene_train, "planehome": scene_planehome,
    "chess": scene_chess, "markets": scene_markets,
    "ancestors": scene_ancestors, "sydney": scene_sydney,
    "india": scene_india,
}

# Map pin geo anchors (x, y as fractions of the 280x112 map box),
# panels 1..13: Kyiv, Mumbai, Manila, Washington, Hormuz, Paris,
# Pyongyang, Caracas, Geneva, New York, Cayenne, Sydney, Delhi.
PINS = {
    1: (0.585, 0.182), 2: (0.703, 0.414), 3: (0.836, 0.448),
    4: (0.286, 0.267), 5: (0.657, 0.359), 6: (0.507, 0.193),
    7: (0.849, 0.267), 8: (0.314, 0.478), 9: (0.517, 0.213),
    10: (0.294, 0.254), 11: (0.355, 0.519), 12: (0.920, 0.807),
    13: (0.714, 0.344),
}

# Pins shifted at most 22px from their anchor so centres stay
# >= 18px apart; a leader dot marks the true geo point.
PIN_OFFSETS = {
    2: (6, 10), 4: (-10, -7), 5: (-10, 6), 8: (-8, 10),
    9: (-4, 16), 10: (9, 8), 11: (10, -4), 13: (8, -9),
}


# --- layout helpers --------------------------------------------------
def wrap(d, text, fnt, max_w):
    words, lines, cur = text.split(), [], ""
    for word in words:
        trial = f"{cur} {word}".strip()
        if d.textlength(trial, font=fnt) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def ink_width(d, text, fnt):
    box = d.textbbox((0, 0), text, font=fnt)
    return box[2] - box[0]


def chip(d, x, y, text, color, fnt, pad=4):
    tw = d.textlength(text, font=fnt)
    d.rounded_rectangle([x, y, x + tw + pad * 2, y + LAYOUT["chip_h"]], 8, fill=color)
    d.text((x + pad, y + 2), text, font=fnt, fill=(255, 255, 255))
    return x + tw + pad * 2


def num_circle(d, cx, cy, r, n, fnt, fill=(90, 110, 175)):
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=fill, outline=(255, 255, 255), width=1)
    t = str(n)
    tw = d.textlength(t, font=fnt)
    d.text((cx - tw / 2, cy - r * 0.62), t, font=fnt, fill=(255, 255, 255))


def draw_panel(d, p, x, y, w, h, lead=False):
    # Six elements: number circle, number badge, one-line
    # region+peg text label, headline, facts (+ why on leads),
    # source row with status chip. Tier sizes come from FS/LAYOUT.
    L = LAYOUT
    d.rounded_rectangle([x, y, x + w, y + h], 10, fill=CARD,
                        outline=L["border_color"], width=L["border_w"])
    sh = SCENE_H_LEAD if lead else SCENE_H_MED
    SCENES[p["scene"]](d, x + L["scene_inset"], y + L["scene_inset"],
                       w - 2 * L["scene_inset"], sh)
    num_circle(d, x + 20, y + 20, 15, p["n"], font(SANSB, 14))
    bf = font(SANSB, FS["badge_lead"] if lead else FS["badge_med"])
    btw = d.textlength(p["badge"], font=bf)
    bh = 20 if lead else 17
    d.rounded_rectangle([x + w - 11 - btw - 14, y + 8, x + w - 11, y + 8 + bh], 9,
                        fill=GOLD, outline=BADGE_OUTLINE, width=1)
    d.text((x + w - 18 - btw, y + (11 if lead else 10)), p["badge"], font=bf,
           fill=(30, 22, 0))
    # Region+peg label: plain bold text; the first separator
    # renders as an en dash; the peg keeps its colour code.
    label_font = font(SANSB, FS["label_lead"] if lead else FS["label_med"])
    label_y = y + (L["lead_label_y"] if lead else L["med_label_y"])
    label_first = p["region"].replace(" · ", "–", 1) + " · "
    d.text((x + L["pad_text"], label_y), label_first, font=label_font, fill=NAVY)
    d.text((x + L["pad_text"] + d.textlength(label_first, font=label_font), label_y),
           p["peg"], font=label_font, fill=PEG_COLORS[p["peg"]])
    hf = font(SERIF, FS["lead_head"] if lead else FS["med_head"])
    hy = y + (L["lead_head_y"] if lead else L["med_head_y"])
    hpitch = L["lead_head_pitch"] if lead else L["med_head_pitch"]
    for line in p["head"]:
        d.text((x + L["pad_text"], hy), line, font=hf, fill=INK)
        hy += hpitch
    ff = font(FACTS_FONT_NAME, FS["lead_facts"] if lead else FS["med_facts"])
    fy = y + (L["lead_facts_y"] if lead else L["med_facts_y"])
    fpitch = L["lead_facts_pitch"] if lead else L["med_facts_pitch"]
    fwrap = L["lead_wrap_w"] if lead else L["med_wrap_w"]
    for line in wrap(d, p["facts"], ff, fwrap)[:(3 if lead else 2)]:
        d.text((x + L["pad_text"], fy), line, font=ff, fill=FACTS_COLOR)
        fy += fpitch
    divider_y = y + h - (L["divider_from_bottom_lead"] if lead
                         else L["divider_from_bottom_med"])
    if p["why"]:
        d.text((x + L["pad_text"], divider_y - 20), p["why"],
               font=font(SANSB, FS["why"]), fill=TEAL)
    d.line([x + L["pad_text"], divider_y, x + w - L["pad_text"], divider_y],
           fill=HAIRLINE, width=1)
    cf = font(SANSB, FS["chip"])
    chip_total = d.textlength(p["chip"], font=cf) + 8
    chip_x = x + w - L["pad_text"] - chip_total
    chip_y = divider_y + 3
    d.text((x + L["pad_text"], chip_y + 2), p["src"],
           font=font(SRC_FONT_NAME, FS["src"]), fill=SRC_COLOR)
    chip(d, chip_x, chip_y, p["chip"], CHIP_COLORS[p["chip"]], cf, pad=4)


def draw_strip(d):
    # FRIDAY IN NUMBERS: six cells, giant numeral over a two-line
    # label, card reference (triangle + number) bottom-right.
    L = LAYOUT
    cell_w = (1000 - 5 * L["strip_gutter"]) / 6
    nf = font(SANSB, FS["strip_num"])
    lf = font(SANSS, FS["strip_label"])
    rf = font(SANSB, FS["strip_ref"])
    for i, (value, label, card_n) in enumerate(STRIP):
        cx = 12 + i * (cell_w + L["strip_gutter"])
        cy = L["strip_y"]
        d.rounded_rectangle([cx, cy, cx + cell_w, cy + L["strip_h"]], 8,
                            fill=STRIP_BG, outline=L["border_color"],
                            width=L["border_w"])
        nb = d.textbbox((0, 0), value, font=nf)
        nx = cx + (cell_w - (nb[2] - nb[0])) / 2 - nb[0]
        d.text((nx, cy + 4 - nb[1]), value, font=nf, fill=NAVY)
        for j, ln in enumerate(label.split("\n")):
            lb = d.textbbox((0, 0), ln, font=lf)
            lx = cx + (cell_w - (lb[2] - lb[0])) / 2 - lb[0]
            d.text((lx, cy + 38 + j * 11 - lb[1]), ln, font=lf, fill=INK)
        tx = cx + cell_w - 26
        d.polygon([(tx, cy + 50), (tx, cy + 58), (tx + 8, cy + 54)], fill=RED)
        d.text((tx + 11, cy + 48), str(card_n), font=rf, fill=NAVY)


def draw_map(d, x, y, w, h):
    L = LAYOUT
    d.rounded_rectangle([x, y, x + w, y + h], 10, fill=MAP_BG,
                        outline=L["border_color"], width=L["border_w"])
    d.text((x + 10, y + 3), "WHERE IT HAPPENED – PINS 1–13",
           font=font(SANSB, 13), fill=NAVY)
    mx, my, mw, mh = x + L["map_box_x"], y + L["map_box_y"], L["map_box_w"], L["map_box_h"]
    d.polygon([(mx + mw * .04, my + mh * .18), (mx + mw * .2, my + mh * .06),
               (mx + mw * .3, my + mh * .16), (mx + mw * .26, my + mh * .34),
               (mx + mw * .16, my + mh * .4), (mx + mw * .07, my + mh * .3)], fill=LAND)
    d.polygon([(mx + mw * .24, my + mh * .46), (mx + mw * .34, my + mh * .48),
               (mx + mw * .33, my + mh * .7), (mx + mw * .27, my + mh * .9),
               (mx + mw * .24, my + mh * .64)], fill=LAND)
    d.polygon([(mx + mw * .46, my + mh * .14), (mx + mw * .58, my + mh * .08),
               (mx + mw * .6, my + mh * .26), (mx + mw * .52, my + mh * .33),
               (mx + mw * .47, my + mh * .27)], fill=LAND)
    d.polygon([(mx + mw * .48, my + mh * .4), (mx + mw * .6, my + mh * .4),
               (mx + mw * .58, my + mh * .66), (mx + mw * .52, my + mh * .82),
               (mx + mw * .48, my + mh * .58)], fill=LAND)
    d.polygon([(mx + mw * .6, my + mh * .1), (mx + mw * .88, my + mh * .08),
               (mx + mw * .9, my + mh * .3), (mx + mw * .78, my + mh * .44),
               (mx + mw * .66, my + mh * .42), (mx + mw * .6, my + mh * .26)], fill=LAND)
    d.polygon([(mx + mw * .8, my + mh * .64), (mx + mw * .93, my + mh * .64),
               (mx + mw * .9, my + mh * .82), (mx + mw * .82, my + mh * .82)], fill=LAND)
    pf = font(SANSB, 11)
    for n, (fx, fy) in PINS.items():
        axp, ayp = mx + fx * mw, my + fy * mh
        dx, dy = PIN_OFFSETS.get(n, (0, 0))
        cx, cy = axp + dx, ayp + dy
        if (dx, dy) != (0, 0):
            d.line([cx, cy, axp, ayp], fill=(120, 120, 130), width=1)
            d.ellipse([axp - 2.5, ayp - 2.5, axp + 2.5, ayp + 2.5], fill=NAVY)
        d.ellipse([cx - 8.5, cy - 8.5, cx + 8.5, cy + 8.5], fill=RED,
                  outline=(255, 255, 255), width=2)
        t = str(n)
        d.text((cx - d.textlength(t, font=pf) / 2, cy - 6), t, font=pf,
               fill=(255, 255, 255))


def render():
    # v6 stack: masthead 0-90, strip 94-156, timeline 160-182,
    # leads 186-486, mediums 492-650 / 656-814, bottom 820-962,
    # date-check 966-992, footer 996-1022.
    L = LAYOUT
    img = Image.new("RGB", (W, H), PAPER)
    d = ImageDraw.Draw(img)
    M = L["margin"]
    # masthead: navy date block left (title + giant date); count
    # and lead lines wrapped in the light right block, split by a
    # gold divider. The 50px date ink is 602px wide.
    d.rectangle([0, 0, 630, L["masthead_h"]], fill=NAVY)
    d.rectangle([630, 0, W, L["masthead_h"]], fill=(238, 242, 248))
    d.rectangle([628, 0, 630, 87], fill=GOLD)
    d.rectangle([0, 87, W, 90], fill=GOLD)
    d.text((M, 5), "THE WORLD IN ONE DAY", font=font(SANSB, FS["masthead_title"]),
           fill=(255, 255, 255))
    d.text((M, 20), "Friday 4 December 2026", font=font(SERIF, FS["date"]),
           fill=(255, 228, 140))
    side_f = font(SANSB, FS["masthead_side"])
    sy = 8
    for ln in wrap(d, MASTHEAD_COUNT, side_f, 370):
        d.text((642, sy), ln, font=side_f, fill=NAVY)
        sy += 14
    sy += 4
    for ln in wrap(d, MASTHEAD_LEAD, side_f, 370):
        d.text((642, sy), ln, font=side_f, fill=INK)
        sy += 14
    # FRIDAY IN NUMBERS strip
    draw_strip(d)
    # timeline: light chips with verified Friday times
    ty = L["timeline_y"]
    d.text((M, ty + 5), "FRIDAY UTC", font=font(SANSB, 11.5), fill=NAVY)
    tx = L["timeline_x0"]
    for when, label, _card_n in TIMELINE:
        seg = f"{when} {label}"
        tw = d.textlength(seg, font=font(SANSS, FS["timeline"]))
        d.rounded_rectangle([tx, ty, tx + tw + L["timeline_pad"], ty + L["timeline_h"]], 9,
                            fill=(255, 255, 255), outline=L["border_color"],
                            width=L["border_w"])
        d.text((tx + 7, ty + 5), seg, font=font(SANSS, FS["timeline"]), fill=INK)
        tx += tw + L["timeline_pad"] + L["timeline_gap"]
    # leads: three pure-Friday results
    for i, p in enumerate(PANELS[:3]):
        draw_panel(d, p, M + i * (L["lead_w"] + L["gutter_lead"]), L["leads_y"],
                   L["lead_w"], L["lead_h"], lead=True)
    # mediums: two rows of five
    for r in range(2):
        for c in range(5):
            p = PANELS[3 + r * 5 + c]
            draw_panel(d, p, M + c * (L["med_w"] + L["gutter_med"]),
                       L["med_y1"] if r == 0 else L["med_y2"],
                       L["med_w"], L["med_h"], lead=False)
    # bottom: pin map + ALSO full lines (sources in the footer)
    by = L["bottom_y"]
    draw_map(d, M, by, L["map_w"], L["bottom_h"])
    ax = M + L["map_w"] + L["gutter_bottom"]
    aw = W - M - ax
    d.rounded_rectangle([ax, by, ax + aw, by + L["bottom_h"]], 10, fill=CARD,
                        outline=L["border_color"], width=L["border_w"])
    d.text((ax + 10, by + 3), ALSO_TITLE, font=font(SANSB, 13), fill=NAVY)
    colw = (aw - 28) / 2
    for i, (n, head, region_day, peg, ch, _src) in enumerate(ALSO):
        col, row = divmod(i, 6)
        rx = ax + 10 + col * (colw + 8)
        ry = by + L["also_line_y"] + row * L["also_pitch"]
        num_circle(d, rx + 8, ry + 8, 8, n, font(SANSB, 11), fill=PEG_COLORS[peg])
        tx = rx + 20
        d.text((tx, ry), region_day, font=font(SANSB, FS["also_meta"]),
               fill=PEG_COLORS[peg])
        tx += d.textlength(region_day, font=font(SANSB, FS["also_meta"])) + 8
        d.text((tx, ry), head, font=font(SANSS, FS["also_head"]), fill=INK)
        tx += d.textlength(head, font=font(SANSS, FS["also_head"])) + 8
        d.text((tx, ry), ch, font=font(SANSB, FS["also_meta"]), fill=CHIP_COLORS[ch])
    # date check: two ink-measured lines
    dy = L["date_y"]
    d.rounded_rectangle([M, dy, W - M, dy + L["date_h"]], 7, fill=DATE_BG,
                        outline=DATE_BORDER, width=1)
    lines = wrap(d, DATE_CHECK, font(SANS, FS["date_check"]), L["date_text_w"])
    for i, ln in enumerate(lines[:2]):
        d.text((M + 6, dy + L["date_line1_y"] + i * L["date_pitch"]), ln,
               font=font(SANS, FS["date_check"]), fill=(84, 64, 16))
    # footer: ALSO sources, then chip/peg legend
    d.text((M, L["footer_y1"]), FOOTER1, font=font(SANS, FS["footer"]), fill=MUTED)
    d.text((M, L["footer_y2"]), FOOTER2, font=font(SANS, FS["footer"]), fill=MUTED)
    return img


def encode_png(img):
    # Palette encode (256 colours, no dither): the flat-colour
    # front page compresses far below the 230000-byte tie-break
    # target while ink geometry stays exact. Deterministic.
    import io
    q = img.quantize(colors=256, method=Image.MEDIANCUT, dither=Image.Dither.NONE)
    buf = io.BytesIO()
    q.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


if __name__ == "__main__":
    data = encode_png(render())
    with open("entry.png", "wb") as fh:
        fh.write(data)
    print("entry.png written", len(data), "bytes")
