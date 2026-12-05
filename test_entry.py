#!/usr/bin/env python3
"""Tests for the news-image-20261204 entry (v6).

Covers the competition gate (whole PNG, CRCs, <=1 MiB, <=1024x1024),
deterministic rendering, main.ts behaviour (two identical runs,
mounted output dir must not hit EBUSY), stdlib-only imports, and the
v6 story/geometry invariants from PLAN-v6 (Session B patched):
24 stories (3 pure-Friday leads, 10 mediums, 11 ALSO), the FRIDAY
IN NUMBERS strip of actual Friday results, tier font floors with an
11px absolute floor, measured 300px legibility, full ALSO lines,
verified timeline, map pins with leader dots, glyph fallbacks for
tofu codepoints, and the <=230000-byte tie-break target.
"""
import hashlib
import os
import re
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import render as R  # noqa: E402

PNG_PATH = os.path.join(HERE, "entry.png")
MAX_BYTES = 1048576
# Measured on the v5 entry.png (sha256 32fbadd4...) before the v6
# build: fraction of pixels with luminance < 100.
V5_DARK_DENSITY = 0.2049


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


def panel(n):
    return [p for p in R.PANELS if p["n"] == n][0]


def panel_blob(p):
    return " ".join(p["head"]) + " " + p["facts"] + " " + p["badge"] + " " + p["src"]


def all_story_text():
    parts = [panel_blob(p) + " " + p["why"] for p in R.PANELS]
    parts += [" ".join(str(x) for x in a) for a in R.ALSO]
    parts += [R.DATE_CHECK, R.FOOTER1, R.FOOTER2, R.MASTHEAD_COUNT,
              R.MASTHEAD_LEAD, R.ALSO_TITLE]
    parts += [" ".join(str(x) for x in s) for s in R.STRIP]
    parts += [" ".join(str(x) for x in t) for t in R.TIMELINE]
    return " | ".join(parts)


class TestPngGate(unittest.TestCase):
    def test_png_whole_and_crcs(self):
        with open(PNG_PATH, "rb") as fh:
            data = fh.read()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        pos, seen_iend, idat = 8, False, b""
        width = height = None
        while pos < len(data):
            self.assertGreaterEqual(len(data) - pos, 12, "truncated chunk")
            (length,) = struct.unpack(">I", data[pos:pos + 4])
            ctype = data[pos + 4:pos + 8]
            body = data[pos + 8:pos + 8 + length]
            self.assertEqual(len(body), length, f"short chunk {ctype}")
            (crc_stored,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
            self.assertEqual(zlib.crc32(ctype + body) & 0xFFFFFFFF, crc_stored,
                             f"bad CRC in {ctype}")
            if ctype == b"IHDR":
                width, height = struct.unpack(">II", body[:8])
            elif ctype == b"IDAT":
                idat += body
            elif ctype == b"IEND":
                seen_iend = True
            pos += 12 + length
        self.assertTrue(seen_iend, "missing IEND")
        self.assertEqual(pos, len(data), "trailing bytes after IEND")
        raw = zlib.decompress(idat)
        with open(PNG_PATH, "rb") as fh:
            ihdr = fh.read(33)
        color_type = ihdr[25]
        bpp = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[color_type]
        self.assertEqual(len(raw), height * (1 + width * bpp),
                         "image data does not match IHDR dimensions")

    def test_size_and_dimensions(self):
        size = os.path.getsize(PNG_PATH)
        self.assertLessEqual(size, MAX_BYTES)
        with open(PNG_PATH, "rb") as fh:
            head = fh.read(24)
        width, height = struct.unpack(">II", head[16:24])
        self.assertEqual((width, height), (1024, 1024))
        self.assertLessEqual(width, 1024)
        self.assertLessEqual(height, 1024)

    def test_render_deterministic(self):
        outs = [hashlib.sha256(R.encode_png(R.render())).hexdigest()
                for _ in range(2)]
        self.assertEqual(outs[0], outs[1], "two renders differ")
        self.assertEqual(outs[0], sha256(PNG_PATH),
                         "committed entry.png differs from fresh render")


class TestMainTs(unittest.TestCase):
    def run_main(self, outdir):
        env = dict(os.environ, MAKEFUN_OUTPUT_DIR=outdir)
        return subprocess.run(["node", "main.ts"], cwd=HERE, env=env,
                              capture_output=True, text=True, timeout=60)

    def test_two_runs_identical(self):
        with tempfile.TemporaryDirectory() as td:
            shas = []
            for i in range(2):
                out = os.path.join(td, f"out{i}")
                res = self.run_main(out)
                self.assertEqual(res.returncode, 0, res.stderr)
                shas.append(sha256(os.path.join(out, "entry.png")))
            self.assertEqual(shas[0], shas[1])
            self.assertEqual(shas[0], sha256(PNG_PATH))

    def test_mounted_output_dir_no_ebusy(self):
        # Grader mounts /output as a volume: removing the dir would
        # throw EBUSY. Simulate with a tmpfs mount in a user+mount ns.
        with tempfile.TemporaryDirectory() as td:
            out = os.path.join(td, "out")
            os.makedirs(out)
            script = (
                f"mount -t tmpfs tmpfs {out} && "
                f"MAKEFUN_OUTPUT_DIR={out} node main.ts && "
                f"test -f {out}/entry.png"
            )
            res = subprocess.run(["unshare", "-rm", "bash", "-c", script],
                                 cwd=HERE, capture_output=True, text=True, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)

    def test_no_rm_of_output_dir(self):
        with open(os.path.join(HERE, "main.ts")) as fh:
            src = fh.read()
        for bad in ("rmSync", "rmdirSync", "rmdir(", "fs.rm"):
            self.assertNotIn(bad, src, f"main.ts must not use {bad}")

    def test_stdlib_only_imports(self):
        with open(os.path.join(HERE, "main.ts")) as fh:
            src = fh.read()
        imports = re.findall(r'from\s+"([^"]+)"', src)
        self.assertTrue(imports)
        for mod in imports:
            self.assertTrue(mod.startswith("node:"),
                            f"non-stdlib import in main.ts: {mod}")
        with open(os.path.join(HERE, "render.py")) as fh:
            render_src = fh.read()
        self.assertNotIn("import random", render_src)
        self.assertNotIn("time.time", render_src)
        self.assertNotIn("datetime.now", render_src)


class TestStoryData(unittest.TestCase):
    def test_counts_v6(self):
        # PLAN-v6 test 1: 13 panels (3 lead + 10 medium), 11 ALSO.
        self.assertEqual(len(R.PANELS), 13)
        self.assertEqual(len(R.ALSO), 11)
        self.assertEqual(len(R.PANELS) + len(R.ALSO), 24)
        nums = [p["n"] for p in R.PANELS] + [a[0] for a in R.ALSO]
        self.assertEqual(sorted(nums), list(range(1, 25)))
        self.assertEqual([p["n"] for p in R.PANELS], list(range(1, 14)))
        self.assertEqual([a[0] for a in R.ALSO], list(range(14, 25)))

    def test_every_story_sourced_chipped_pegged(self):
        chips = {"CONFIRMED", "REPORTED", "CLAIM", "OFFICIAL"}
        pegs = {"TODAY", "UPDATE"}
        for p in R.PANELS:
            self.assertTrue(p["src"].strip(), f"panel {p['n']} missing source")
            self.assertIn(p["chip"], chips)
            self.assertIn(p["peg"], pegs)
            self.assertTrue(p["badge"].strip())
            self.assertEqual(len(p["head"]), 2)
            self.assertTrue(p["facts"].strip())
            self.assertIn(p["scene"], R.SCENES)
        for n, head, region_day, peg, chip, src in R.ALSO:
            self.assertTrue(head.strip(), f"ALSO {n} missing headline")
            self.assertTrue(src.strip(), f"ALSO {n} missing source")
            self.assertIn(chip, chips)
            self.assertIn(peg, pegs)
            self.assertTrue(region_day.strip())

    def test_regions_at_least_ten(self):
        regions = set()
        for p in R.PANELS:
            regions.add(p["region"].split("·")[0].strip())
        for _, _, region_day, _, _, _ in R.ALSO:
            regions.add(region_day.split("·")[0].strip())
        self.assertGreaterEqual(len(regions), 10, regions)

    def test_pins_match_panels(self):
        self.assertEqual(sorted(R.PINS), [p["n"] for p in R.PANELS])

    def test_today_majority_v6(self):
        # PLAN-v6: leads 3/3 TODAY; panels TODAY >= 9/13 (v6: 12/13).
        leads_today = sum(1 for p in R.PANELS[:3] if p["peg"] == "TODAY")
        self.assertEqual(leads_today, 3)
        today = sum(1 for p in R.PANELS if p["peg"] == "TODAY")
        self.assertGreaterEqual(today, 9, "panels should lean TODAY")


class TestV6Selection(unittest.TestCase):
    """PLAN-v6 tests 2-5, 12, 16: pure-Friday leads, actuals."""

    def test_leads_pure_friday(self):
        # PLAN-v6 test 2.
        self.assertEqual([p["scene"] for p in R.PANELS[:3]],
                         ["kyiv", "rbi", "duterte"])
        for p in R.PANELS[:3]:
            self.assertEqual(p["peg"], "TODAY", f"lead {p['n']} must be TODAY")

    def test_elnino_not_lead(self):
        # PLAN-v6 test 3: WMO Thu report demoted to ALSO #14.
        self.assertNotIn("elnino", [p["scene"] for p in R.PANELS])
        row = [a for a in R.ALSO if a[0] == 14][0]
        _n, head, region_day, peg, chip, _src = row
        self.assertIn("El Niño", head)
        self.assertEqual(peg, "UPDATE")
        self.assertIn("Thu", region_day)
        self.assertIn("forecast", head)

    def test_numbers_strip(self):
        # PLAN-v6 test 4: six actual Friday results, each printed
        # in its card and carrying its card number in the strip.
        # Minus is ASCII hyphen: U+2212 is tofu in Noto (test 15).
        self.assertTrue(hasattr(R, "STRIP"), "FRIDAY IN NUMBERS strip missing")
        self.assertEqual([s[0] for s in R.STRIP],
                         ["14", "6.00%", "-6K", "41.7°C", "5½–3½", "134"])
        self.assertEqual([s[2] for s in R.STRIP], [1, 2, 4, 12, 9, 11])
        for value, _label, card_n in R.STRIP:
            self.assertIn(value, panel_blob(panel(card_n)),
                          f"strip value {value} missing from card {card_n}")

    def test_actuals_not_forecasts(self):
        # PLAN-v6 test 5: Friday results replaced v5 forecasts.
        self.assertIn("6.00%", panel_blob(panel(2)))
        self.assertIn("50", panel_blob(panel(2)))
        self.assertTrue("-6" in panel_blob(panel(4)))
        self.assertIn("90", panel_blob(panel(4)))
        self.assertTrue("5½" in panel_blob(panel(9)) or "5.5" in panel_blob(panel(9)))
        self.assertIn("draw", panel_blob(panel(9)).lower())
        for n in (2, 4, 9):
            self.assertNotIn("due", panel_blob(panel(n)).lower(),
                             f"card {n} still reads as a forecast")

    def test_update_day_labels(self):
        # PLAN-v6 test 12: UPDATE stories name their origin day;
        # TODAY stories carry Friday evidence in their data.
        day_tokens = ("Thu", "Wed", "3 Dec", "2 Dec")
        for p in R.PANELS:
            blob = panel_blob(p)
            if p["peg"] == "UPDATE":
                self.assertTrue(any(t in blob for t in day_tokens),
                                f"panel {p['n']} UPDATE without day label")
            else:
                self.assertTrue("Fri" in blob or "4 Dec" in blob,
                                f"panel {p['n']} TODAY without Friday evidence")
        for n, head, region_day, peg, chip, src in R.ALSO:
            if peg == "UPDATE":
                # Origin day shown (Thu/Wed); #22 is the Friday-eve
                # status story (rolls close Sat), labelled Fri with
                # the grey UPDATE peg and named in DATE CHECK AHEAD.
                self.assertTrue(any(t in region_day for t in ("Thu", "Wed", "Fri")),
                                f"ALSO {n} UPDATE without day label")
            else:
                self.assertIn("Fri", region_day, f"ALSO {n} TODAY without Fri label")
        row22 = [a for a in R.ALSO if a[0] == 22][0]
        self.assertEqual(row22[3], "UPDATE")
        self.assertIn("Fri", row22[2])
        self.assertIn("S Sudan rolls close Sat", R.DATE_CHECK)

    def test_no_unverified_claims(self):
        # PLAN-v6 test 16: Session B struck these strings.
        text = all_story_text()
        for banned in ("mine-free", "gold holds", "fallout grows", "19:22",
                       "$52.124", "unanimous", "CENTCOM", "deepen"):
            self.assertNotIn(banned, text, f"unverified claim present: {banned}")
        self.assertIn("03:00 UTC", panel(10)["facts"],
                      "markets card must carry its stamped basis")

    def test_claim_stories_two_sided(self):
        # Criterion 4: CLAIM stories show both sides in their text.
        hormuz = panel_blob(panel(5)).lower()
        self.assertIn("unverified", hormuz)
        self.assertIn("no ship named", hormuz)
        syria = [a for a in R.ALSO if a[0] == 15][0]
        self.assertEqual(syria[4], "CLAIM")
        self.assertIn("accident?", syria[1])

    def test_frozen_numbers_v6(self):
        # Actual Friday numbers locked per card (Session B sources).
        expected = {
            1: ["13", "14", "88", "Fri evening", "2 dead"],
            2: ["6.00%", "5.50%", "+50bp", "04:30", "5–1"],
            3: ["02:00", "817.87M", "Day 49", "17 Dec"],
            4: ["-6K", "+90K", "4.0%", "13:30"],
            5: ["3 mined", "No ship named"],
            6: ["09:00", "670", "37"],
            7: ["Pyongyang time", "train"],
            8: ["01:16", "21:16", "27"],
            9: ["5½–3½", "14:00", "41"],
            10: ["03:00 UTC", "$50,926", "-12.3%"],
            11: ["134", "1892", "33"],
            12: ["41.7°C", "40.3°C"],
            13: ["850", "543", "177–65", "14/28"],
        }
        for n, toks in expected.items():
            blob = panel_blob(panel(n))
            for tok in toks:
                self.assertIn(tok, blob, f"panel {n} lost number {tok}")


class TestV6Craft(unittest.TestCase):
    """PLAN-v6 tests 6, 7, 10, 13, 14, 15."""

    def _box(self, d, text, fnt):
        return d.textbbox((0, 0), text, font=fnt)

    def _ink_w(self, d, text, fnt):
        b = self._box(d, text, fnt)
        return b[2] - b[0]

    def test_font_floors_v6(self):
        # PLAN-v6 test 6: tier floors, absolute floor 11px.
        self.assertGreaterEqual(R.FS["lead_head"], 32)
        self.assertGreaterEqual(R.FS["med_head"], 19)
        self.assertGreaterEqual(R.FS["lead_facts"], 15.5)
        self.assertGreaterEqual(R.FS["med_facts"], 13)
        self.assertGreaterEqual(R.FS["also_head"], 13.5)
        self.assertGreaterEqual(R.FS["strip_num"], 40)
        self.assertGreaterEqual(R.FS["date"], 50)
        self.assertEqual(R.FS["min"], 11)
        for key, size in R.FS.items():
            self.assertGreaterEqual(size, 11, f"font {key} below 11px floor")
        with open(os.path.join(HERE, "render.py")) as fh:
            src = fh.read()
        sizes = [float(s) for s in re.findall(r"font\(\w+,\s*([0-9.]+)\)", src)]
        self.assertTrue(sizes)
        for s in sizes:
            self.assertGreaterEqual(s, 11, f"literal font size {s} below floor")

    def _ink_span(self, img, x0, y0, x1, y1, dark=True, thresh=190):
        rows = []
        for yy in range(y0, y1):
            for xx in range(x0, x1):
                r, g, b = img.getpixel((xx, yy))
                lum = 0.299 * r + 0.587 * g + 0.114 * b
                if (lum < thresh) if dark else (lum > 150):
                    rows.append(yy)
                    break
        return (max(rows) - min(rows) + 1) if rows else 0

    def test_300px_legibility(self):
        # PLAN-v6 test 7: measured ink at 300px, no OCR.
        from PIL import Image
        img = R.render()
        small = img.resize((300, 300), Image.LANCZOS)
        s = 300 / 1024
        L = R.LAYOUT
        # (a) strip numerals >= 8px tall at 300px.
        cell_w = (1000 - 5 * L["strip_gutter"]) / 6
        for i in range(6):
            cx0 = int((12 + i * (cell_w + L["strip_gutter"])) * s)
            cx1 = int((12 + i * (cell_w + L["strip_gutter"]) + cell_w) * s)
            y0 = int((L["strip_y"] + 6) * s)
            y1 = int((L["strip_y"] + 48) * s)
            span = self._ink_span(small, cx0, y0, cx1, y1)
            self.assertGreaterEqual(span, 8, f"strip cell {i} numeral ink {span}px at 300px")
        # (b) lead headlines >= 6px at 300px (both lines, lead 1).
        for line in range(2):
            y0 = int((L["leads_y"] + L["lead_head_y"] + line * L["lead_head_pitch"]) * s)
            y1 = int((L["leads_y"] + L["lead_head_y"] + (line + 1) * L["lead_head_pitch"]) * s)
            span = self._ink_span(small, 4, y0, int(330 * s), y1)
            self.assertGreaterEqual(span, 6, f"lead headline line {line} ink {span}px at 300px")
        # (c) medium headlines >= 3.5px at 300px (panel 4, both lines).
        for line in range(2):
            y0 = int((L["med_y1"] + L["med_head_y"] + line * L["med_head_pitch"]) * s)
            y1 = int((L["med_y1"] + L["med_head_y"] + (line + 1) * L["med_head_pitch"]) * s)
            span = self._ink_span(small, 4, y0, int(200 * s), y1, thresh=200)
            self.assertGreaterEqual(span, 3.5, f"medium headline line {line} ink {span}px at 300px")
        # (d) masthead date >= 10px at 300px (light ink on navy).
        span = self._ink_span(small, 4, int(16 * s), int(620 * s), int(80 * s), dark=False)
        self.assertGreaterEqual(span, 10, f"date ink {span}px at 300px")
        # (e) strip contrast >= 4.5:1 on the downscale.
        crop = small.crop((int(12 * s), int(L["strip_y"] * s),
                           int(1012 * s), int((L["strip_y"] + L["strip_h"]) * s)))
        lums = sorted(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in crop.getdata())
        k = max(1, len(lums) // 50)
        dark_m = sum(lums[:k]) / k
        light_m = sum(lums[-k:]) / k

        def rel(lum255):
            v = lum255 / 255
            return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

        contrast = (rel(light_m) + 0.05) / (rel(dark_m) + 0.05)
        self.assertGreaterEqual(contrast, 4.5, f"strip contrast {contrast:.2f}:1 at 300px")
        # (f) dark-ink density: v6 < v5 and inside 8-16%.
        px = list(img.getdata())
        density = sum(1 for r, g, b in px if 0.299 * r + 0.587 * g + 0.114 * b < 100) / len(px)
        self.assertLess(density, V5_DARK_DENSITY, f"v6 density {density:.3f} not below v5")
        self.assertGreaterEqual(density, 0.08, f"v6 density {density:.3f} below band")
        self.assertLessEqual(density, 0.16, f"v6 density {density:.3f} above band")

    def test_file_size_target(self):
        # PLAN-v6 test 10: tie-break target, not the 1 MiB gate.
        self.assertLessEqual(os.path.getsize(PNG_PATH), 230000)

    def test_geometry_budgets(self):
        # PLAN-v6 test 13: tier arithmetic from the patched plan.
        L = R.LAYOUT
        tiers = [(0, L["masthead_h"]), (L["strip_y"], L["strip_h"]),
                 (L["timeline_y"], L["timeline_h"]), (L["leads_y"], L["lead_h"]),
                 (L["med_y1"], L["med_h"]), (L["med_y2"], L["med_h"]),
                 (L["bottom_y"], L["bottom_h"]), (L["date_y"], L["date_h"]),
                 (L["footer_y1"], 1022 - L["footer_y1"])]
        self.assertEqual(tiers, [(0, 90), (94, 62), (160, 22), (186, 300),
                                 (492, 158), (656, 158), (820, 142), (966, 26),
                                 (996, 26)])
        total = sum(h for _y, h in tiers)
        gaps = [tiers[i + 1][0] - (tiers[i][0] + tiers[i][1]) for i in range(len(tiers) - 1)]
        self.assertEqual(total + sum(gaps), 1022)
        for g in gaps:
            self.assertGreaterEqual(g, 4, f"tier gap {g}px below 4px")

    def test_map_pins(self):
        # PLAN-v6 test 14: 13 pins, centres >= 18px apart, shifts
        # <= 22px with the leader dot on the geo anchor.
        import math
        L = R.LAYOUT
        bw, bh = L["map_box_w"], L["map_box_h"]
        self.assertEqual((bw, bh), (280, 112))
        self.assertEqual(set(R.PIN_OFFSETS), {2, 4, 5, 8, 9, 10, 11, 13})
        centres = {}
        for n, (fx, fy) in R.PINS.items():
            dx, dy = R.PIN_OFFSETS.get(n, (0, 0))
            self.assertLessEqual(math.hypot(dx, dy), 22, f"pin {n} shifted too far")
            cx, cy = fx * bw + dx, fy * bh + dy
            centres[n] = (cx, cy)
            self.assertGreaterEqual(cx, 8.5, f"pin {n} leaves map box")
            self.assertLessEqual(cx, bw - 8.5, f"pin {n} leaves map box")
            self.assertGreaterEqual(cy, 8.5, f"pin {n} leaves map box")
            self.assertLessEqual(cy, bh - 8.5, f"pin {n} leaves map box")
        mind = min(math.hypot(centres[a][0] - centres[b][0], centres[a][1] - centres[b][1])
                   for a in centres for b in centres if a < b)
        self.assertGreaterEqual(mind, 18, f"map pins too close: {mind:.1f}px")

    def test_glyphs(self):
        # PLAN-v6 test 15: required glyphs render; tofu codepoints
        # (U+2212 minus, U+2248 approx, U+2192 arrow) are banned
        # and replaced by ASCII fallbacks (-, ~, drawn triangle).
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        for fname in (R.SANSB, R.SERIF, R.SANSS):
            f = R.font(fname, 40)
            notdef = self._box(d, chr(0x10FFFF), f)
            for ch in ("₱", "½", "°", "á", "ñ", "–", "·"):
                b = self._box(d, ch, f)
                self.assertNotEqual(b, notdef, f"{ch!r} is tofu in {fname}")
                self.assertGreater(b[2] - b[0], 0, f"{ch!r} zero width in {fname}")
        text = all_story_text()
        for bad in ("−", "≈", "→"):
            self.assertNotIn(bad, text, f"tofu codepoint {bad!r} in story text")
        self.assertIn("-6K", text)
        self.assertIn("₱817", text)


class TestV6AlsoTimeline(unittest.TestCase):
    """PLAN-v6 tests 8, 9, 11, 17."""

    def _box(self, d, text, fnt):
        return d.textbbox((0, 0), text, font=fnt)

    def _ink_w(self, d, text, fnt):
        b = self._box(d, text, fnt)
        return b[2] - b[0]

    def test_also_full_lines(self):
        # PLAN-v6 test 8: 11 full lines, no ellipsis, footer sources.
        self.assertEqual(len(R.ALSO), 11)
        for n, head, region_day, peg, chip, src in R.ALSO:
            self.assertFalse(head.endswith("…"), f"ALSO {n} truncated")
            self.assertNotIn("…", head, f"ALSO {n} carries an ellipsis")
            self.assertIn("·", region_day, f"ALSO {n} missing region-day")
            self.assertIn(f"{n} {src}", R.FOOTER1,
                          f"ALSO {n} source missing from footer")
        self.assertIn("SOURCES", R.FOOTER1)

    def test_also_ink_fit(self):
        # PLAN-v6 test 11: each ALSO row's text ink <= 310px.
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        for n, head, region_day, peg, chip, src in R.ALSO:
            total = (self._ink_w(d, region_day, R.font(R.SANSB, 11)) + 8 +
                     self._ink_w(d, head, R.font(R.SANSS, 13.5)) + 8 +
                     self._ink_w(d, chip, R.font(R.SANSB, 11)))
            self.assertLessEqual(total, 310, f"ALSO {n} row ink {total}px overflows")

    def test_timeline_verified(self):
        # PLAN-v6 tests 9 + 17: patched chips, each matching its card.
        self.assertEqual(R.TIMELINE, [
            ("01:16", "González", 8),
            ("02:00", "Duterte", 3),
            ("04:30", "RBI +50bp", 2),
            ("09:00", "Paris", 6),
            ("13:30", "Jobs -6K", 4),
            ("14:00", "Chess G9", 9),
            ("Fri eve", "Kyiv hit", 1),
        ])
        for when, _label, card_n in R.TIMELINE:
            facts = panel(card_n)["facts"]
            if when == "Fri eve":
                self.assertIn("Fri evening", facts)
            else:
                self.assertIn(when, facts, f"timeline {when} missing from card {card_n}")
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        tx = L["timeline_x0"]
        right = tx
        for when, label, _n in R.TIMELINE:
            tw = d.textlength(f"{when} {label}", font=R.font(R.SANSS, R.FS["timeline"]))
            right = tx + tw + L["timeline_pad"]
            tx += tw + L["timeline_pad"] + L["timeline_gap"]
        self.assertLessEqual(right, 1012, "timeline chip leaves the frame")


class TestScenesV6(unittest.TestCase):
    """Retained scene guards, retargeted to the v6 scene set."""

    def render_src(self):
        with open(os.path.join(HERE, "render.py")) as fh:
            return fh.read()

    def test_no_arc_anywhere(self):
        self.assertNotIn(".arc(", self.render_src())

    def test_scene_heights_v6(self):
        self.assertEqual(R.SCENE_H_LEAD, 102)
        self.assertEqual(R.SCENE_H_MED, 42)

    def test_scene_set_v6(self):
        self.assertEqual(set(R.SCENES), {
            "kyiv", "rbi", "duterte", "jobs", "hormuz", "tanker",
            "train", "planehome", "chess", "markets", "ancestors",
            "sydney", "india",
        })

    def test_lead_scene_numerals(self):
        # Giant in-scene numerals, ink height >= 56px at 1024.
        import inspect
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        cases = [("kyiv", "14"), ("rbi", "6.00%"), ("duterte", "₱817M")]
        for scene, numeral in cases:
            self.assertIn(numeral, inspect.getsource(R.SCENES[scene]),
                          f"scene {scene} missing numeral {numeral}")
            b = d.textbbox((0, 0), numeral, font=R.font(R.SANSB, 80))
            self.assertGreaterEqual(b[3] - b[1], 56,
                                    f"numeral {numeral} ink height below 56px")

    def test_score_numbers_drawn_in_scenes(self):
        import inspect
        self.assertIn("5½", inspect.getsource(R.scene_chess))
        self.assertIn("41.7", inspect.getsource(R.scene_sydney))
        self.assertIn("-12%", inspect.getsource(R.scene_markets))
        self.assertIn("-6K", inspect.getsource(R.scene_jobs))

    def test_light_scene_grounds(self):
        from PIL import Image, ImageDraw
        for p in R.PANELS:
            img = Image.new("RGB", (220, 90), (255, 255, 255))
            d = ImageDraw.Draw(img)
            R.SCENES[p["scene"]](d, 0, 0, 220, 90)
            px = list(img.getdata())
            mean = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px) / len(px)
            if p["scene"] == "kyiv":
                bright = sum(1 for r, g, b in px if r > 200 and g > 150 and b < 140)
                self.assertGreater(bright, 120, "Kyiv candle too small")
                self.assertGreater(mean, 45, "Kyiv scene near-black murk")
            else:
                self.assertGreater(mean, 120,
                                   f"scene {p['scene']} ground too dark: {mean:.0f}")

    def test_scene_containment(self):
        from PIL import Image, ImageDraw
        L = R.LAYOUT
        lead_w = int(L["lead_w"] - 2 * L["scene_inset"])
        med_w = int(L["med_w"] - 2 * L["scene_inset"])
        cases = [(p["scene"], lead_w, R.SCENE_H_LEAD) if p["n"] <= 3
                 else (p["scene"], med_w, R.SCENE_H_MED) for p in R.PANELS]
        for name, w, h in cases:
            img = Image.new("RGB", (w + 80, h + 60), (255, 255, 255))
            R.SCENES[name](ImageDraw.Draw(img), 40, 30, w, h)
            for yy in range(h + 60):
                for xx in range(w + 80):
                    if 40 <= xx <= 40 + w and 30 <= yy <= 30 + h:
                        continue
                    self.assertEqual(img.getpixel((xx, yy)), (255, 255, 255),
                                     f"scene {name} paints outside its rect at ({xx},{yy})")


class TestCardsV6(unittest.TestCase):
    """Retained card guards (light framing, ink budgets) at v6 sizes."""

    def _draw_src(self):
        import inspect
        return inspect.getsource(R.draw_panel)

    def _box(self, d, text, fnt):
        return d.textbbox((0, 0), text, font=fnt)

    def _ink_w(self, d, text, fnt):
        b = self._box(d, text, fnt)
        return b[2] - b[0]

    def _label(self, p):
        return p["region"].replace(" · ", "–", 1) + " · " + p["peg"]

    def _panel_xy(self, p):
        L = R.LAYOUT
        if p["n"] <= 3:
            i = p["n"] - 1
            return 12 + i * (L["lead_w"] + L["gutter_lead"]), L["leads_y"], L["lead_w"], L["lead_h"], True
        j = p["n"] - 4
        r, c = divmod(j, 5)
        y = L["med_y1"] if r == 0 else L["med_y2"]
        return 12 + c * (L["med_w"] + L["gutter_med"]), y, L["med_w"], L["med_h"], False

    def test_panel_border_1px_light(self):
        L = R.LAYOUT
        self.assertEqual(L["border_w"], 1)
        self.assertEqual(L["border_color"], (185, 193, 205))
        img = R.render()
        for p in (R.PANELS[0], R.PANELS[3]):
            x, y, w, h, _ = self._panel_xy(p)
            cx = int(x + w / 2)
            self.assertEqual(img.getpixel((cx, int(y))), (185, 193, 205),
                             f"panel {p['n']} top edge is not the light border")
            self.assertEqual(img.getpixel((cx, int(y) + 1)), (255, 255, 255),
                             f"panel {p['n']} border thicker than 1px")

    def test_card_elements_le6(self):
        src = self._draw_src()
        self.assertEqual(src.count("num_circle(d,"), 1, "number circle marker")
        self.assertEqual(src.count("chip(d,"), 1, "only the status chip may remain")
        self.assertEqual(src.count("rounded_rectangle"), 2, "border + badge only")
        self.assertNotIn("d.rectangle(", src, "no strip rectangle may remain")
        self.assertNotIn("outline=NAVY", src)
        self.assertEqual(src.count('for line in p["head"]'), 1, "headline block marker")
        self.assertEqual(src.count('for line in wrap(d, p["facts"]'), 1, "facts block marker")
        self.assertIn("label_first", src, "region+peg label marker missing")
        i1 = src.index("label_first")
        seg = src[i1:src.index('for line in p["head"]')]
        self.assertEqual(seg.count("d.text("), 2, "label must be two text calls, one element")
        self.assertNotIn("rectangle", seg, "no background behind the label")
        self.assertNotIn("chip(", seg, "no peg chip inside the label")

    def test_headline_tiers_fit(self):
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS[:3]:
            for ln in p["head"]:
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SERIF, R.FS["lead_head"])),
                                     L["lead_text_w"],
                                     f"lead {p['n']} headline ink overflow")
        for p in R.PANELS[3:]:
            for ln in p["head"]:
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SERIF, R.FS["med_head"])),
                                     L["med_text_w"],
                                     f"panel {p['n']} headline ink overflow")

    def test_facts_tiers_fit(self):
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS[:3]:
            f = R.font(R.SANSS, R.FS["lead_facts"])
            lines = R.wrap(d, p["facts"], f, L["lead_wrap_w"])
            self.assertLessEqual(len(lines), 3, f"lead {p['n']} facts overflow: {lines}")
            for ln in lines:
                self.assertLessEqual(self._ink_w(d, ln, f), L["lead_text_w"])
            self.assertLessEqual(len(R.wrap(d, p["why"], R.font(R.SANSB, R.FS["why"]),
                                            L["lead_wrap_w"])), 1,
                                 f"lead {p['n']} why wraps")
            self.assertTrue(p["why"].strip(), f"lead {p['n']} missing why-line")
        for p in R.PANELS[3:]:
            f = R.font(R.SANSS, R.FS["med_facts"])
            lines = R.wrap(d, p["facts"], f, L["med_wrap_w"])
            self.assertLessEqual(len(lines), 2, f"panel {p['n']} facts overflow: {lines}")
            for ln in lines:
                self.assertLessEqual(self._ink_w(d, ln, f), L["med_text_w"],
                                     f"panel {p['n']} facts ink overflow")
            self.assertEqual(p["why"], "", f"medium panel {p['n']} must not carry a why-line")

    def test_label_one_line_fit(self):
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS:
            lead = p["n"] <= 3
            f = R.font(R.SANSB, R.FS["label_lead"] if lead else R.FS["label_med"])
            self.assertLessEqual(self._ink_w(d, self._label(p), f),
                                 L["lead_text_w"] if lead else L["med_text_w"],
                                 f"panel {p['n']} label overflow")

    def test_source_row_fit_v6(self):
        # Fixed 11px sources: no shrink below the floor.
        self.assertEqual(R.SRC_COLOR, R.INK)
        self.assertEqual(R.SRC_FONT_NAME, R.SANS)
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        cf = R.font(R.SANSB, R.FS["chip"])
        for p in R.PANELS:
            lead = p["n"] <= 3
            tw = L["lead_text_w"] if lead else L["med_text_w"]
            chip_total = d.textlength(p["chip"], font=cf) + 8
            total = self._ink_w(d, p["src"], R.font(R.SANS, R.FS["src"])) + 4 + chip_total
            self.assertLessEqual(total, tw - 1,
                                 f"panel {p['n']} source+chip margin <1px: {total:.1f} vs {tw}")

    def test_ink_gaps_v6(self):
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for n in (1, 2, 3, 4, 6, 9, 12, 13):
            p = panel(n)
            lead = n <= 3
            if lead:
                scene_b = L["scene_inset"] + R.SCENE_H_LEAD
                lab_y, lf = L["lead_label_y"], R.font(R.SANSB, R.FS["label_lead"])
                hy = [L["lead_head_y"], L["lead_head_y"] + L["lead_head_pitch"]]
                hf = R.font(R.SERIF, R.FS["lead_head"])
                fy0, fp, ff, ww, h = (L["lead_facts_y"], L["lead_facts_pitch"],
                                      R.font(R.SANSS, R.FS["lead_facts"]),
                                      L["lead_wrap_w"], L["lead_h"])
                div = h - L["divider_from_bottom_lead"]
            else:
                scene_b = L["scene_inset"] + R.SCENE_H_MED
                lab_y, lf = L["med_label_y"], R.font(R.SANSB, R.FS["label_med"])
                hy = [L["med_head_y"], L["med_head_y"] + L["med_head_pitch"]]
                hf = R.font(R.SERIF, R.FS["med_head"])
                fy0, fp, ff, ww, h = (L["med_facts_y"], L["med_facts_pitch"],
                                      R.font(R.SANSS, R.FS["med_facts"]),
                                      L["med_wrap_w"], L["med_h"])
                div = h - L["divider_from_bottom_med"]
            lb = self._box(d, self._label(p), lf)
            lab_t, lab_b = lab_y + lb[1], lab_y + lb[3]
            hb = [self._box(d, t, hf) for t in p["head"]]
            h_t, h_b = hy[0] + hb[0][1], hy[1] + hb[1][3]
            head_gap = (hy[1] + hb[1][1]) - (hy[0] + hb[0][3])
            self.assertGreaterEqual(head_gap, 2.0,
                                    f"panel {n} headline ink gap {head_gap:.1f}px")
            fl = R.wrap(d, p["facts"], ff, ww)
            fb = [self._box(d, t, ff) for t in fl]
            f_t = fy0 + fb[0][1]
            f_b = fy0 + (len(fl) - 1) * fp + fb[-1][3]
            for i in range(len(fl) - 1):
                g = (fy0 + (i + 1) * fp + fb[i + 1][1]) - (fy0 + i * fp + fb[i][3])
                self.assertGreaterEqual(g, 2.0, f"panel {n} facts ink gap {g:.1f}px < 2px")
            chip_t = div + 3
            gaps = [lab_t - scene_b, h_t - lab_b, f_t - h_b, chip_t - div]
            if p["why"]:
                wb = self._box(d, p["why"], R.font(R.SANSB, R.FS["why"]))
                wy = div - 20
                gaps += [wy + wb[1] - f_b, div - (wy + wb[3])]
                self.assertGreaterEqual(div - (wy + wb[3]), 3.0,
                                        f"panel {n} why->divider gap < 3px")
            else:
                gaps += [div - f_b]
            for g in gaps:
                self.assertGreaterEqual(g, 2.0, f"panel {n} ink gap {g:.1f}px < 2px")
            self.assertLessEqual(chip_t + L["chip_h"], h - 3, f"panel {n} chip ink past panel pad")

    def test_ink_inside_frame_v6(self):
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for foot, fy in ((R.FOOTER1, L["footer_y1"]), (R.FOOTER2, L["footer_y2"])):
            fb = self._box(d, foot, R.font(R.SANS, R.FS["footer"]))
            self.assertLessEqual(fb[2] - fb[0], 1000, "footer line overflows frame")
            self.assertLessEqual(fy + fb[3], 1024, "footer ink leaves the frame")
        lines = R.wrap(d, R.DATE_CHECK, R.font(R.SANS, R.FS["date_check"]), L["date_text_w"])
        self.assertEqual(len(lines), 2, "date-check must wrap to exactly 2 lines")
        db = self._box(d, lines[1], R.font(R.SANS, R.FS["date_check"]))
        self.assertLessEqual(L["date_line1_y"] + L["date_pitch"] + db[3], L["date_h"] - 1,
                             "date-check ink touches its border")
        also_bot = L["also_line_y"] + 5 * L["also_pitch"] + 15
        self.assertLessEqual(also_bot, L["bottom_h"] - 4, "ALSO ink leaves its panel")
        cell_w = (1000 - 5 * L["strip_gutter"]) / 6
        for value, label, _n in R.STRIP:
            self.assertLessEqual(self._ink_w(d, value, R.font(R.SANSB, R.FS["strip_num"])),
                                 cell_w - 10, f"strip numeral {value} overflows its cell")
            for ln in label.split("\n"):
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SANSS, R.FS["strip_label"])),
                                     cell_w - 10, f"strip label {ln!r} overflows its cell")
        self.assertLessEqual(self._ink_w(d, "Friday 4 December 2026",
                                         R.font(R.SERIF, R.FS["date"])), 610,
                             "masthead date overflows its block")
        for txt in (R.MASTHEAD_COUNT, R.MASTHEAD_LEAD):
            wrapped = R.wrap(d, txt, R.font(R.SANSB, 11.5), 370)
            self.assertLessEqual(len(wrapped), 2, "masthead side block overflows")
            for ln in wrapped:
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SANSB, 11.5)), 370)

    def test_contrast_facts_ink(self):
        self.assertEqual(R.FACTS_COLOR, R.INK)
        self.assertEqual(R.FACTS_FONT_NAME, R.SANSS)
        self.assertEqual(R.CARD, (255, 255, 255))
        self.assertNotIn("MUTED", self._draw_src(), "MUTED is meta-only")

        def lum(rgb):
            def ch(v):
                v = v / 255
                return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
            r, g, b = rgb
            return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)

        contrast = (lum((255, 255, 255)) + 0.05) / (lum(R.INK) + 0.05)
        self.assertGreaterEqual(contrast, 15, f"facts contrast {contrast:.2f}:1 too low")

    def test_gutters_v6(self):
        L = R.LAYOUT
        self.assertEqual(L["gutter_lead"], 12)
        self.assertEqual(L["gutter_med"], 8)
        self.assertEqual(L["gutter_bottom"], 10)
        self.assertEqual(L["pad_text"], 4)
        self.assertEqual(L["scene_inset"], 4)

    def test_masthead_and_bars_text(self):
        self.assertEqual(R.MASTHEAD_COUNT,
                         "24 STORIES · 10 REGIONS · TIMES UTC · DATE-CHECKED · EVERY STORY SOURCED")
        self.assertEqual(R.MASTHEAD_LEAD,
                         "Kyiv mourns, struck again · India shocks with half-point hike · "
                         "Duterte takes the stand · US jobs shrink 6,000")
        self.assertEqual(R.DATE_CHECK,
                         "DATED IN CARD, NOT FRIDAY EVENTS: Kyiv toll covers 2–3 Dec strikes, revised Fri · "
                         "Bitcoin crash Thu, slid Fri. UPDATE, DAY SHOWN: El Niño Thu · Syria officers Thu · "
                         "India map Thu · Nepal Thu · Rubio Thu · Gaza MPs Thu · UBS Thu · Korea EV Wed · "
                         "Nvidia Thu. AHEAD: Gambia vote Sat · S Sudan rolls close Sat · Eisenkot Sun · "
                         "Chess G10 Sun · Duterte vote ~17 Dec.")
        self.assertIn("Compiled after Friday", R.FOOTER2)
        self.assertIn("CONFIRMED verified", R.FOOTER2)
        self.assertIn("TODAY", R.FOOTER2)
        self.assertIn("UPDATE", R.FOOTER2)


if __name__ == "__main__":
    unittest.main()
