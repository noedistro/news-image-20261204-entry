#!/usr/bin/env python3
"""Tests for the news-image-20261204 entry.

Covers the competition gate (whole PNG, CRCs, <=1 MiB, <=1024x1024),
deterministic rendering, main.ts behaviour (two identical runs,
mounted output dir must not hit EBUSY), stdlib-only imports, and the
story data invariants (33 stories, 13 panels, sources/chips/pegs,
>=10 regions, map pins matching panels).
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


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        h.update(fh.read())
    return h.hexdigest()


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
        self.assertEqual(len(raw), height * (1 + width * 3),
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
        with tempfile.TemporaryDirectory() as td:
            outs = []
            for i in range(2):
                p = os.path.join(td, f"r{i}.png")
                R.render().save(p, format="PNG", optimize=True)
                outs.append(sha256(p))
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
    def test_counts(self):
        self.assertEqual(len(R.PANELS), 13)
        self.assertEqual(len(R.ALSO), 20)
        self.assertEqual(len(R.PANELS) + len(R.ALSO), 33)
        nums = [p["n"] for p in R.PANELS] + [a[0] for a in R.ALSO]
        self.assertEqual(sorted(nums), list(range(1, 34)))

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
        for n, head, region, peg, chip, src in R.ALSO:
            self.assertTrue(head.strip(), f"ALSO {n} missing headline")
            self.assertTrue(src.strip(), f"ALSO {n} missing source")
            self.assertIn(chip, chips)
            self.assertIn(peg, pegs)
            self.assertTrue(region.strip())

    def test_regions_at_least_ten(self):
        regions = set()
        for p in R.PANELS:
            regions.add(p["region"].split("·")[0].strip())
        for _, _, region, _, _, _ in R.ALSO:
            regions.add(region.strip())
        self.assertGreaterEqual(len(regions), 10, regions)

    def test_pins_match_panels(self):
        self.assertEqual(sorted(R.PINS), [p["n"] for p in R.PANELS])

    def test_today_majority_in_panels(self):
        today = sum(1 for p in R.PANELS if p["peg"] == "TODAY")
        self.assertGreaterEqual(today, 7, "panels should lean TODAY")

    def test_readability_font_floor(self):
        # v5 tier floors (PLAN-v5 Bagian 6): lead type rose,
        # medium type fell; the absolute floor stays 9.5px
        # (ALSO row A27 sits exactly on it, pinned in v5 tests).
        self.assertGreaterEqual(R.FS["lead_head"], 26)
        self.assertGreaterEqual(R.FS["med_head"], 15)
        self.assertGreaterEqual(R.FS["lead_facts"], 14)
        self.assertGreaterEqual(R.FS["med_facts"], 11)
        self.assertGreaterEqual(R.FS["src"], 10.5)
        self.assertGreaterEqual(R.FS["also_head"], 10)
        self.assertGreaterEqual(R.FS["min"], 9.5)
        for key, size in R.FS.items():
            self.assertGreaterEqual(size, 9.5, f"font {key} below floor")

    def test_facts_fit_panels(self):
        # v5: lead facts SemiBold 14 on wrap 313.8 (<=3 lines),
        # medium facts SemiBold 11 on wrap 182.1 (<=2 lines).
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        med_w = 182.1
        lead_w = 313.8
        for p in R.PANELS[:3]:
            lines = R.wrap(d, p["facts"], R.font(R.SANSS, R.FS["lead_facts"]), lead_w)
            self.assertLessEqual(len(lines), 3, f"lead {p['n']} facts overflow")
        for p in R.PANELS[3:]:
            lines = R.wrap(d, p["facts"], R.font(R.SANSS, R.FS["med_facts"]), med_w)
            self.assertLessEqual(len(lines), 2, f"panel {p['n']} facts overflow: {lines}")

    def test_scheduled_items_marked_due(self):
        # v5 numbering: Duterte is panel 4 (PANELS[3]), chess 13.
        panel4 = R.PANELS[3]["facts"]
        self.assertIn("due", panel4)
        panel13 = R.PANELS[12]["facts"]
        self.assertIn("due", panel13)
        also14 = R.ALSO[0][1]
        self.assertIn("due 13:30 UTC", also14)
        also15 = R.ALSO[1][1]
        self.assertIn("due 04:30 UTC", also15)


class TestV3Scenes(unittest.TestCase):
    """v3: recognisable pictograms, no artefacts, frozen facts.

    Written after the v2 duel loss (W0 D0 L5): rivals won on
    distinct story-specific illustrations and clean hierarchy;
    our red loop above card 5 read as an annotation artefact.
    """

    def render_src(self):
        with open(os.path.join(HERE, "render.py")) as fh:
            return fh.read()

    def test_no_arc_anywhere(self):
        # Arcs read as annotation loops at thumbnail size.
        self.assertNotIn(".arc(", self.render_src())

    def test_nato_scene_no_red_loop(self):
        import inspect
        src = inspect.getsource(R.scene_nato)
        self.assertNotIn(".arc(", src)
        self.assertNotIn("RED", src)

    def test_scene_heights_big_enough(self):
        # v5 tiers: leads >=100px, mediums exactly 44px.
        self.assertGreaterEqual(R.SCENE_H_LEAD, 100)
        self.assertEqual(R.SCENE_H_MED, 44)

    def test_light_scene_grounds(self):
        from PIL import Image, ImageDraw
        for p in R.PANELS:
            img = Image.new("RGB", (220, 90), (255, 255, 255))
            d = ImageDraw.Draw(img)
            R.SCENES[p["scene"]](d, 0, 0, 220, 90)
            px = list(img.getdata())
            mean = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px) / len(px)
            if p["scene"] == "kyiv":
                # Night mourning stays dark, but the candle must
                # be a large bright shape, not a speck.
                bright = sum(1 for r, g, b in px if r > 200 and g > 150 and b < 140)
                self.assertGreater(bright, 120, "Kyiv candle too small")
                self.assertGreater(mean, 45, "Kyiv scene near-black murk")
            else:
                self.assertGreater(mean, 120,
                                   f"scene {p['scene']} ground too dark: {mean:.0f}")

    def test_score_numbers_drawn_in_scenes(self):
        import inspect
        self.assertIn("48", inspect.getsource(R.scene_knesset))
        self.assertIn("46", inspect.getsource(R.scene_knesset))
        self.assertIn("5", inspect.getsource(R.scene_chess))
        self.assertIn("3", inspect.getsource(R.scene_chess))

    def test_frozen_numbers_and_sources(self):
        # v5 numbering: 3=Saudi, 4=Duterte, 5=Markets, 6=NATO.
        expected = {
            1: (["13", "31"], "Al Jazeera · Kyiv Independent"),
            2: (["1950", "3.6", "2027", "49M"], "WMO · Reuters"),
            3: (["4"], "Reuters · AP"),
            4: (["49", "10:00", "02:00", "817M"], "ABS-CBN · The Chronicle"),
            5: (["53K", "50.9K", "3,737"], "Finnhub · Kitco"),
            6: ([], "Reuters · Arab News"),
            7: (["177-65", "543", "815", "14/28"], "Hindu BusinessLine · TOI"),
            8: (["2023"], "BBC · AP"),
            9: (["48", "46"], "Reuters · Al Jazeera"),
            10: (["670+"], "Reuters · EU/Kallas"),
            11: (["27", "01:10", "2024"], "AP · EFE"),
            12: (["134", "33", "1892"], "AFP · AP"),
            13: (["14:00"], "FIDE · Chess.com"),
        }
        for p in R.PANELS:
            nums, src = expected[p["n"]]
            blob = " ".join(p["head"]) + " " + p["facts"] + " " + p["badge"]
            for tok in nums:
                self.assertIn(tok, blob, f"panel {p['n']} lost number {tok}")
            self.assertEqual(p["src"], src, f"panel {p['n']} source changed")
        also_src = [a[5] for a in R.ALSO]
        self.assertEqual(also_src, [
            "BLS · Reuters", "RBI · Bloomberg", "Al Jazeera", "Reuters · Yonhap",
            "Xinhua · FT", "AP · AFP", "AP · IEC", "AP", "UBS · AP",
            "ANI · White House", "Reuters", "AP · Reuters", "Reuters",
            "PANA · UN", "Euronews · ANSA", "Samso · Yahoo", "NBC", "NBC",
            "Korea News", "Météo-France",
        ])

    def test_no_font_below_task_floor(self):
        sizes = [float(s) for s in re.findall(r"font\(\w+,\s*([0-9.]+)\)", self.render_src())]
        self.assertTrue(sizes)
        for s in sizes:
            self.assertGreaterEqual(s, 9.5, f"font size {s} below 9.5px floor")


class TestV4LightCards(unittest.TestCase):
    """v4: light framing, 6 elements per card, ink-budget layout.

    Written first (TDD) against PLAN-v4: every test here must fail
    on the v3 renderer except the guards (scene heights, ALSO
    truncation, Kyiv luminance), then pass on v4. Layout numbers
    come from R.LAYOUT, the same constants draw_panel draws with.
    """

    def _draw_src(self):
        import inspect
        return inspect.getsource(R.draw_panel)

    def _render_src(self):
        with open(os.path.join(HERE, "render.py")) as fh:
            return fh.read()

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

    def test_no_region_strip(self):
        src = self._draw_src()
        # PLAN-v4 bans a rectangle filled NAVY (the strip); the
        # label text itself is NAVY on white, which is required.
        self.assertNotIn("d.rectangle(", src, "region strip rectangle still drawn")
        for line in src.splitlines():
            if "fill=NAVY" in line:
                self.assertIn("d.text(", line, f"NAVY fill outside label text: {line.strip()}")
        from PIL import Image, ImageDraw
        img = R.render()
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS[3:]:
            x, y, w, h, _ = self._panel_xy(p)
            lab_y = y + L["med_label_y"]
            b = self._box(d, self._label(p), R.font(R.SANSB, R.FS["label_med"]))
            top, bot = int(lab_y + b[1]), int(lab_y + b[3])
            self.assertEqual(img.getpixel((int(x + 5), int(lab_y))), (255, 255, 255),
                             f"panel {p['n']} label band corner not white")
            self.assertEqual(img.getpixel((int(x + w - 6), int(lab_y))), (255, 255, 255),
                             f"panel {p['n']} label band corner not white")
            navy = total = 0
            for yy in range(top, bot):
                row_navy = 0
                for xx in range(int(x + 5), int(x + w - 5)):
                    total += 1
                    if img.getpixel((xx, yy)) == (10, 24, 54):
                        navy += 1
                        row_navy += 1
                self.assertLessEqual(row_navy / max(1, int(w - 10)), 0.6,
                                     f"panel {p['n']} label row looks like a strip")
            frac = navy / total
            self.assertGreater(frac, 0.01, f"panel {p['n']} label text missing")
            self.assertLess(frac, 0.20, f"panel {p['n']} label band is a strip: {frac:.2f}")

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

    def test_no_scene_outline(self):
        src = self._draw_src()
        self.assertEqual(src.count("rounded_rectangle"), 2,
                         "draw_panel must draw only panel border + badge")
        from PIL import Image, ImageDraw
        img = R.render()
        for p in R.PANELS:
            x, y, w, h, lead = self._panel_xy(p)
            sh = R.SCENE_H_LEAD if lead else R.SCENE_H_MED
            solo = Image.new("RGB", (200, sh), (255, 255, 255))
            R.SCENES[p["scene"]](ImageDraw.Draw(solo), 0, 0, 200, sh)
            for px, solo_px in ((int(x + 5), (0, 0)), (int(x + w - 6), (199, 0))):
                got = img.getpixel((px, int(y + 5)))
                self.assertNotEqual(got, (10, 24, 54),
                                    f"panel {p['n']} scene corner is NAVY outline")
                self.assertEqual(got, solo.getpixel(solo_px),
                                 f"panel {p['n']} scene corner != scene ground")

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
        # v5: leads true 26px (27px overflows panel 1), mediums
        # true 15px, no shrink loop anywhere.
        self.assertEqual(R.FS["lead_head"], 26)
        self.assertEqual(R.FS["med_head"], 15)
        self.assertNotIn("hsize", self._draw_src(), "headline shrink loop must be gone")
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS[:3]:
            for ln in p["head"]:
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SERIF, 26)), L["lead_text_w"],
                                     f"lead {p['n']} headline ink overflow at 26px")
        self.assertGreater(self._ink_w(d, R.PANELS[0]["head"][1], R.font(R.SERIF, 27)),
                           L["lead_text_w"], "26px must be the largest legal lead size")
        for p in R.PANELS[3:]:
            for ln in p["head"]:
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SERIF, 15)), L["med_text_w"],
                                     f"panel {p['n']} headline ink overflow at 15px")

    def test_facts_tiers_fit(self):
        # v5: lead facts SemiBold 14 (<=3 lines), medium facts
        # SemiBold 11 (<=2 lines), why-lines <=1 line at 11px.
        self.assertEqual(R.FS["lead_facts"], 14)
        self.assertEqual(R.FS["med_facts"], 11)
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS[:3]:
            f = R.font(R.SANSS, 14)
            lines = R.wrap(d, p["facts"], f, L["lead_wrap_w"])
            self.assertLessEqual(len(lines), 3, f"lead {p['n']} facts overflow")
            for ln in lines:
                self.assertLessEqual(self._ink_w(d, ln, f), L["lead_text_w"])
            self.assertLessEqual(len(R.wrap(d, p["why"], R.font(R.SANSB, 11), L["lead_wrap_w"])), 1,
                                 f"lead {p['n']} why wraps")
        for p in R.PANELS[3:]:
            f = R.font(R.SANSS, 11)
            lines = R.wrap(d, p["facts"], f, L["med_wrap_w"])
            self.assertLessEqual(len(lines), 2, f"panel {p['n']} facts overflow: {lines}")
            for ln in lines:
                self.assertLessEqual(self._ink_w(d, ln, f), L["med_text_w"],
                                     f"panel {p['n']} facts ink overflow")

    def test_label_one_line_fit(self):
        self.assertEqual(R.FS["label_med"], 10.5)
        self.assertEqual(R.FS["label_lead"], 11.5)
        self.assertIn("–", self._draw_src(), "first label separator must render as –")
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS:
            lead = p["n"] <= 3
            f = R.font(R.SANSB, 11.5 if lead else 10.5)
            self.assertLessEqual(self._ink_w(d, self._label(p), f),
                                 L["lead_text_w"] if lead else L["med_text_w"],
                                 f"panel {p['n']} label overflow")

    def test_source_row_fit_v5(self):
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
            size = R.FS["src"]
            while size > 9.5 and self._ink_w(d, p["src"], R.font(R.SANS, size)) + 4 + chip_total > tw - 1:
                size -= 0.5
            total = self._ink_w(d, p["src"], R.font(R.SANS, size)) + 4 + chip_total
            self.assertLessEqual(total, tw - 1,
                                 f"panel {p['n']} source+chip margin <1px: {total:.1f} vs {tw}")
            if p["n"] in (4, 7):
                # v5: Duterte (4) joins India (7) at the 9.5 floor.
                self.assertEqual(size, 9.5, f"panel {p['n']} source must shrink to the floor")
            else:
                self.assertEqual(size, 10.5, f"panel {p['n']} source shrank unexpectedly")

    def test_ink_gaps_v5(self):
        # v5 tier geometry: gaps measured from LAYOUT offsets and
        # the actual strings' textbbox ink, panels 2/3 (leads),
        # 4/7/9/12 (mediums). Floors pinned from Session B
        # measurements: every block gap >=2.0px.
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for n in (2, 3, 4, 7, 9, 12):
            p = [q for q in R.PANELS if q["n"] == n][0]
            lead = n <= 3
            if lead:
                scene_b = L["scene_inset"] + R.SCENE_H_LEAD
                lab_y, lf = L["lead_label_y"], R.font(R.SANSB, 11.5)
                hy = [L["lead_head_y"], L["lead_head_y"] + L["lead_head_pitch"]]
                hf, fy0, fp, ff, ww, h = R.font(R.SERIF, 26), L["lead_facts_y"], L["lead_facts_pitch"], R.font(R.SANSS, 14), L["lead_wrap_w"], L["lead_h"]
                head_floor = 3.5
            else:
                scene_b = L["scene_inset"] + R.SCENE_H_MED
                lab_y, lf = L["med_label_y"], R.font(R.SANSB, 10.5)
                hy = [L["med_head_y"], L["med_head_y"] + L["med_head_pitch"]]
                hf, fy0, fp, ff, ww, h = R.font(R.SERIF, 15), L["med_facts_y"], L["med_facts_pitch"], R.font(R.SANSS, 11), L["med_wrap_w"], L["med_h"]
                head_floor = 2.5
            lb = self._box(d, self._label(p), lf)
            lab_t, lab_b = lab_y + lb[1], lab_y + lb[3]
            hb = [self._box(d, t, hf) for t in p["head"]]
            h_t, h_b = hy[0] + hb[0][1], hy[1] + hb[1][3]
            head_gap = (hy[1] + hb[1][1]) - (hy[0] + hb[0][3])
            self.assertGreaterEqual(head_gap, head_floor,
                                    f"panel {n} headline ink gap {head_gap:.1f}px")
            fl = R.wrap(d, p["facts"], ff, ww)
            fb = [self._box(d, t, ff) for t in fl]
            f_t = fy0 + fb[0][1]
            f_b = fy0 + (len(fl) - 1) * fp + fb[-1][3]
            facts_gaps = [(fy0 + (i + 1) * fp + fb[i + 1][1]) - (fy0 + i * fp + fb[i][3])
                          for i in range(len(fl) - 1)]
            for g in facts_gaps:
                self.assertGreaterEqual(g, 2.0, f"panel {n} facts ink gap {g:.1f}px < 2px")
            div = h - L["divider_from_bottom"]
            chip_t = div + 3
            gaps = [lab_t - scene_b, h_t - lab_b, f_t - h_b, chip_t - div]
            if p["why"]:
                wb = self._box(d, p["why"], R.font(R.SANSB, 11))
                wy = div - 18
                gaps += [wy + wb[1] - f_b, div - (wy + wb[3])]
                self.assertGreaterEqual(div - (wy + wb[3]), 3.0,
                                        f"panel {n} why->divider gap < 3px")
            else:
                gaps += [div - f_b]
            for g in gaps:
                self.assertGreaterEqual(g, 2.0, f"panel {n} ink gap {g:.1f}px < 2px")
            self.assertLessEqual(chip_t + L["chip_h"], h - 6, f"panel {n} chip ink past panel pad")

    def test_ink_inside_frame_v5(self):
        import math
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        fb = self._box(d, R.FOOTER2, R.font(R.SANS, R.FS["footer"]))
        self.assertLessEqual(L["footer_y2"] + fb[3], 1024, "footer ink leaves the frame")
        lines = R.wrap(d, R.DATE_CHECK, R.font(R.SANS, 10.5), L["date_text_w"])
        self.assertEqual(len(lines), 2, "date-check must wrap to exactly 2 lines")
        db = self._box(d, lines[1], R.font(R.SANS, 10.5))
        self.assertLessEqual(L["date_line1_y"] + L["date_pitch"] + db[3], L["date_h"] - 2,
                             "date-check ink touches its border")
        # v5 ALSO: one line per story; the lowest row's ink (the
        # taller of headline/suffix bbox) stays inside the panel.
        also_bot = 0
        for i, (n, head, region, peg, ch, src) in enumerate(R.ALSO):
            row = i % 10
            htxt, hsize, _off, segs = R.also_line(n)
            hb = self._box(d, htxt, R.font(R.SANSS, hsize))[3]
            sb = self._box(d, "".join(t for t, _c in segs), R.font(R.SANS, 9.5))[3]
            also_bot = max(also_bot, L["also_line_y"] + row * L["also_pitch"] + max(hb, sb))
        self.assertLessEqual(also_bot, L["bottom_h"] - 3, "ALSO ink leaves its panel")
        tx = L["timeline_x0"]
        for t, label in R.TIMELINE:
            tw = d.textlength(f"{t} {label}", font=R.font(R.SANSS, R.FS["timeline"]))
            right = tx + tw + L["timeline_pad"]
            tx += tw + L["timeline_pad"] + L["timeline_gap"]
        self.assertLessEqual(right, 1012, "timeline chip leaves the frame")
        pts = {n: (fx * L["map_box_w"], fy * L["map_box_h"]) for n, (fx, fy) in R.PINS.items()}
        mind = min(math.hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1])
                   for a in pts for b in pts if a < b)
        self.assertGreaterEqual(mind, 16, f"map pins too close: {mind:.1f}px")

    def test_frozen_v5(self):
        # v5: stories frozen byte-identical to v4 except the two
        # pinned display changes (panel 4 facts condensed, panel 3
        # why added, panel 4 why dropped as a medium). Numbering
        # rotates 3-6: 3=Saudi, 4=Duterte, 5=Markets, 6=NATO.
        heads = {
            1: ["Kyiv mourns 13 dead;", "Friday day of mourning"],
            2: ["Strongest El Niño on", "record nears peak"],
            3: ["4 Syrian dead:", "accident or strike?"],
            4: ["Duterte to testify in", "Manila Friday"],
            5: ["Bitcoin slides,", "gold climbs Friday"],
            6: ["Rubio: Russia 'not", "serious' on peace"],
            7: ["India's new map", "goes to the states"],
            8: ["After the hearing:", "Nvidia fallout grows"],
            9: ["Eisenkot: 'ready to", "present government'"],
            10: ["Shadow-fleet talks", "in Paris Friday"],
            11: ["González back home", "after 27 months"],
            12: ["Six ancestors flown", "home after 134 years"],
            13: ["Game 9 Friday:", "Sindarov leads 5–3"],
        }
        frozen = {
            1: ("EUROPE · UKRAINE", "TODAY", "CONFIRMED", "13 DEAD · 2 DAYS",
                "Thu strikes kill 5 (Obolon mall 4 + 1), 31 hurt. 13 Kyiv dead in 2 days. Flags half-mast Fri.",
                "Why it matters: daylight strikes now hit daily life.", "Al Jazeera · Kyiv Independent", "kyiv"),
            2: ("GLOBAL · CLIMATE", "UPDATE", "OFFICIAL", "+3.6C",
                "WMO Thu: strongest since 1950; Pacific +3.6C Dec–Feb forecast, near-100% to Mar 2027; WFP 49M more food-insecure.",
                "Why it matters: heat, floods, food prices worldwide.", "WMO · Reuters", "elnino"),
            3: ("M EAST · SAUDI", "UPDATE", "CLAIM", "4 OFFICERS",
                "Chief +3 killed Thu. Riyadh: accident; officials: strike.",
                "Why it matters: accident claim vs strike claim.", "Reuters · AP", "naval"),
            4: ("SE ASIA · PHILIPPINES", "TODAY", "CONFIRMED", "DAY 49",
                "VP due 10:00 (02:00 UTC). P817M unexplained charge. Volunteered.",
                "", "ABS-CBN · The Chronicle", "duterte"),
            5: ("GLOBAL · MARKETS", "TODAY", "CONFIRMED", "BTC ~$53K",
                "BTC ~$53K Fri (Thu low $50.9K). Gold $3,737.", "", "Finnhub · Kitco", "markets"),
            6: ("EUROPE · NATO", "UPDATE", "REPORTED", "NO CONSENSUS",
                "Rubio Thu: Russia not serious. Rutte: no consensus.", "", "Reuters · Arab News", "nato"),
            7: ("S ASIA · INDIA", "UPDATE", "CONFIRMED", "14 OF 28",
                "Rajya Sabha 177-65 Thu. Seats 543 to 815; 14/28 ratify.", "", "Hindu BusinessLine · TOI", "india"),
            8: ("N AMERICA · USA", "UPDATE", "REPORTED", "RECORDS KEPT",
                "Huang Thu: smuggled yes, diversion no. Records to 2023.", "", "BBC · AP", "chip"),
            9: ("M EAST · ISRAEL", "UPDATE", "CONFIRMED", "48 vs 46",
                "6 MPs defected Thu; bloc 48, Netanyahu 46; deadline Sun.", "", "Reuters · Al Jazeera", "knesset"),
            10: ("EUROPE · FRANCE", "TODAY", "OFFICIAL", "670+ SHIPS",
                 "France+UK chair Fri. 670+ ships barred.", "", "Reuters · EU/Kallas", "tanker"),
            11: ("LAT AMERICA · VENEZUELA", "TODAY", "CONFIRMED", "27 MONTHS",
                 "Landed Caracas 01:10 UTC Fri. 2024 warrant stands.", "", "AP · EFE", "planehome"),
            12: ("EUROPE · FRANCE", "TODAY", "CONFIRMED", "134 YEARS",
                 "Handover Thu; to Guiana Fri. 33 taken 1892, 8 died.", "", "AFP · AP", "ancestors"),
            13: ("GLOBAL · SPORT", "TODAY", "CONFIRMED", "5–3",
                 "Game 8 drawn Thu. Game 9 due 14:00 UTC Fri.", "", "FIDE · Chess.com", "chess"),
        }
        for p in R.PANELS:
            self.assertEqual(p["head"], heads[p["n"]], f"panel {p['n']} headline drifted")
            got = (p["region"], p["peg"], p["chip"], p["badge"], p["facts"], p["why"], p["src"], p["scene"])
            self.assertEqual(got, frozen[p["n"]], f"panel {p['n']} frozen fields drifted")
        self.assertEqual([a[1] for a in R.ALSO], [
            "US jobs report due 13:30 UTC; forecast 92K",
            "RBI decision due 04:30 UTC; hike expected",
            "80 UK MPs demand Gaza aid; floods deepen",
            "Seoul: Beijing silence is not nuclear acceptance",
            "China robot-love rules: comment to 9 Dec",
            "Nepal toll 5,366; death certificates begin",
            "Gambia eve: 1.15M voters, marbles Saturday",
            "Hasan awaits Supreme Court; firing squad Sat",
            "Billionaires pass 3,000; wealth $19.7T (UBS Thu)",
            "Trump $1.5T defence push; $4T claim vs $277B",
            "Maya royal tombs unveiled; isotope tests next",
            "Nobel chair row deepens; ceremony 10 Dec",
            "US scholar Min Zin moved to criminal detention",
            "South Sudan voter registration ends Sat",
            "Italy probes unsalted road after 50-car pileup",
            "ASX futures +0.1% Fri; gold up, oil down",
            "Aikman won't return to ESPN after season",
            "Oscars head to YouTube in pay-cut move",
            "South Korea EV plan: 2M units by 2030",
            "France logs hottest year on record, 2026",
        ])
        self.assertEqual(R.DATE_CHECK,
                         "NOT 4 DECEMBER, LEFT OUT: Kyiv first struck 2 Dec · Hong Kong hottest Dec day 3 Dec · "
                         "Italy pileup 3 Dec · UAE quit Sudan Quad 2 Dec · Ebola 6,025 (29 Nov) · Rubik record 26 Nov · "
                         "Nvidia subpoenas 1 Dec. AHEAD: Gambia vote Sat · Hasan Sat · Eisenkot deadline Sun · Nobel 10 Dec.")
        self.assertEqual(R.FOOTER1,
                         "SOURCES: Al Jazeera · AP · AFP · BBC · Reuters · WMO · FIDE · BLS · RBI · UBS + outlets per story. "
                         "CHIPS: CONFIRMED verified · REPORTED credible · CLAIM disputed, both sides · OFFICIAL authority.")
        self.assertEqual(R.FOOTER2,
                         "TODAY = happened / first reported Fri 4 Dec 2026 · UPDATE = earlier event, Friday development · DUE = later Friday (UTC). "
                         "Forecasts labelled. Compiled Fri ~01:00 UTC.")
        self.assertEqual(R.PINS, {
            1: (0.59, 0.24), 2: (0.13, 0.56), 3: (0.64, 0.47), 4: (0.81, 0.5),
            5: (0.41, 0.56), 6: (0.5, 0.2), 7: (0.69, 0.42), 8: (0.19, 0.3),
            9: (0.57, 0.37), 10: (0.47, 0.31), 11: (0.27, 0.53), 12: (0.35, 0.48),
            13: (0.44, 0.43),
        })
        self.assertEqual(R.TIMELINE, [
            ("02:00", "Duterte stand"),
            ("04:30", "RBI decision"),
            ("FRI", "Paris shadow talks"),
            ("13:30", "US jobs"),
            ("14:00", "Chess Game 9"),
            ("FRI", "Remains to Guiana"),
        ])

    def test_gutters_widened(self):
        L = R.LAYOUT
        self.assertEqual(L["gutter_lead"], 12)
        self.assertEqual(L["gutter_med"], 8)
        self.assertEqual(L["gutter_bottom"], 10)
        self.assertEqual(L["pad_text"], 5)
        self.assertEqual(L["scene_inset"], 5)

    def test_scene_heights_kept(self):
        # v5 tiers: lead scenes 104px, medium scenes 44px.
        self.assertEqual(R.SCENE_H_LEAD, 104)
        self.assertEqual(R.SCENE_H_MED, 44)

    def test_contrast_facts_ink(self):
        self.assertEqual(R.FACTS_COLOR, R.INK)
        self.assertEqual(R.FACTS_FONT_NAME, R.SANSS)
        self.assertEqual(R.CARD, (255, 255, 255))
        self.assertNotIn("MUTED", self._draw_src(), "MUTED is meta-only in v4")

        def lum(rgb):
            def ch(v):
                v = v / 255
                return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
            r, g, b = rgb
            return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)

        contrast = (lum((255, 255, 255)) + 0.05) / (lum(R.INK) + 0.05)
        self.assertGreaterEqual(contrast, 15, f"facts contrast {contrast:.2f}:1 too low")

    def test_font_floor(self):
        # v5 honest sizes; A27's 9.5px ALSO headline is the one
        # pinned exception, still on the 9.5px floor.
        self.assertEqual(R.FS["lead_head"], 26)
        self.assertEqual(R.FS["med_head"], 15)
        self.assertEqual(R.FS["lead_facts"], 14)
        self.assertEqual(R.FS["med_facts"], 11)
        self.assertEqual(R.FS["src"], 10.5)
        self.assertEqual(R.FS["label_med"], 10.5)
        self.assertEqual(R.FS["chip"], 9.5)
        self.assertEqual(R.FS["also_head"], 10)
        self.assertEqual(R.FS["also_meta"], 9.5)
        self.assertEqual(R.FS["min"], 9.5)
        self.assertEqual(R.ALSO_HEAD_EXCEPTIONS, {27: 9.5})
        sizes = [float(s) for s in re.findall(r"font\(\w+,\s*([0-9.]+)\)", self._render_src())]
        self.assertTrue(sizes)
        for s in sizes:
            self.assertGreaterEqual(s, 9.5, f"font size {s} below 9.5px floor")

    def test_kyiv_dusk_luminance(self):
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (220, 90), (255, 255, 255))
        R.scene_kyiv(ImageDraw.Draw(img), 0, 0, 220, 90)
        px = list(img.crop((0, 0, 220, 45)).getdata())
        mean = sum(0.299 * r + 0.587 * g + 0.114 * b for r, g, b in px) / len(px)
        self.assertGreaterEqual(mean, 60, f"Kyiv dusk washed out: {mean:.0f}")
        self.assertLessEqual(mean, 110, f"Kyiv dusk too bright: {mean:.0f}")


class TestV5TierHierarchy(unittest.TestCase):
    """v5: editorial tier restructure (PLAN-v5, Session B patched).

    Lead tier Kyiv / El Niño / Saudi at 26px headlines over 104px
    scenes; Duterte demoted to medium panel 4; mediums 15px/44px;
    ALSO one line per story with ink-rule truncation. Written
    first (TDD): these tests must fail on the v4 renderer.
    """

    def _box(self, d, text, fnt):
        return d.textbbox((0, 0), text, font=fnt)

    def _bbox2(self, d, text, fnt):
        return self._box(d, text, fnt)[2]

    def test_lead_tier_stories(self):
        self.assertEqual([p["scene"] for p in R.PANELS[:3]],
                         ["kyiv", "elnino", "naval"], "lead tier must be Kyiv/El Niño/Saudi")
        self.assertEqual([p["n"] for p in R.PANELS], list(range(1, 14)))
        self.assertEqual(R.PANELS[3]["scene"], "duterte", "Duterte demoted to medium panel 4")
        self.assertEqual(R.PANELS[3]["n"], 4)

    def test_tier_sizes(self):
        self.assertEqual(R.FS["lead_head"], 26)
        self.assertEqual(R.FS["med_head"], 15)
        self.assertEqual(R.FS["lead_facts"], 14)
        self.assertEqual(R.FS["med_facts"], 11)
        self.assertEqual(R.FS["also_head"], 10)
        self.assertEqual(R.ALSO_HEAD_EXCEPTIONS, {27: 9.5})
        self.assertEqual(R.SCENE_H_LEAD, 104)
        self.assertGreaterEqual(R.SCENE_H_LEAD, 100)
        self.assertEqual(R.SCENE_H_MED, 44)
        L = R.LAYOUT
        self.assertEqual(L["lead_h"], 292)
        self.assertEqual(L["med_h"], 162)
        self.assertEqual(L["bottom_h"], 200)
        self.assertEqual(L["map_w"], 300)
        self.assertEqual((L["map_box_w"], L["map_box_h"]), (280, 170))
        self.assertEqual(L["also_text_w"], 305)
        for key, size in R.FS.items():
            self.assertGreaterEqual(size, 9.5, f"font {key} below floor")

    def test_duterte_condensed(self):
        p = R.PANELS[3]
        self.assertEqual(p["facts"],
                         "VP due 10:00 (02:00 UTC). P817M unexplained charge. Volunteered.")
        for tok in ("10:00", "02:00", "P817M", "unexplained", "charge", "Volunteered"):
            self.assertIn(tok, p["facts"], f"Duterte facts lost {tok}")
        self.assertIn("49", p["badge"])
        self.assertIn("Manila", " ".join(p["head"]))
        self.assertIn("Friday", " ".join(p["head"]))
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        f = R.font(R.SANSS, 11)
        lines = R.wrap(d, p["facts"], f, 182.1)
        self.assertEqual(len(lines), 2, f"Duterte facts must fit 2 medium lines: {lines}")
        inks = [self._box(d, ln, f)[2] - self._box(d, ln, f)[0] for ln in lines]
        self.assertEqual(inks, [172, 181], "Duterte ink widths drifted from PLAN-v5")

    def test_why_lines(self):
        self.assertEqual(R.PANELS[0]["why"],
                         "Why it matters: daylight strikes now hit daily life.")
        self.assertEqual(R.PANELS[1]["why"],
                         "Why it matters: heat, floods, food prices worldwide.")
        self.assertEqual(R.PANELS[2]["why"],
                         "Why it matters: accident claim vs strike claim.")
        for p in R.PANELS[3:]:
            self.assertEqual(p["why"], "", f"medium panel {p['n']} must not carry a why-line")
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        for p in R.PANELS[:3]:
            ink = self._bbox2(d, p["why"], R.font(R.SANSB, 11)) - self._box(d, p["why"], R.font(R.SANSB, 11))[0]
            self.assertLessEqual(ink, R.LAYOUT["lead_text_w"], f"lead {p['n']} why overflow")

    def test_masthead_lead_line(self):
        self.assertEqual(
            R.MASTHEAD_LEAD,
            "Kyiv mourns 13 · record El Niño nears peak · Saudi ship: accident or strike? · "
            "Bitcoin slides, gold climbs · Paris shadow-fleet talks")
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        ink = self._bbox2(d, R.MASTHEAD_LEAD, R.font(R.SANSB, 11.5))
        self.assertLessEqual(ink, 1000, "masthead lead line overflow")

    def _also_snapshot(self):
        return {
            14: "US jobs report due 13:30…",
            15: "RBI decision due 04:30 UTC…",
            16: "80 UK MPs demand Gaza aid…",
            17: "Seoul: Beijing silence…",
            18: "China robot-love rules…",
            19: "Nepal toll 5,366…",
            20: "Gambia eve: 1.15M voters…",
            21: "Hasan awaits Supreme Court…",
            22: "Billionaires pass 3,000; wealth…",
            23: "Trump $1.5T, $4T claim…",
            24: "Maya tombs unveiled…",
            25: "Nobel chair row deepens…",
            26: "US scholar Min Zin detention…",
            27: "S. Sudan registration ends Sat…",
            28: "Italy probes pileup…",
            29: "ASX futures +0.1% Fri…",
            30: "Aikman won't return to ESPN…",
            31: "Oscars head to YouTube…",
            32: "South Korea EV plan: 2M…",
            33: "France logs hottest year…",
        }

    def test_also_one_line(self):
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        snap = self._also_snapshot()
        for n, head, region, peg, ch, src in R.ALSO:
            htxt, hsize, off, segs = R.also_line(n)
            self.assertEqual(htxt, snap[n], f"ALSO {n} render headline drifted")
            self.assertTrue(htxt.endswith("…"), f"ALSO {n} must end with ellipsis")
            suffix = "".join(t for t, _c in segs)
            self.assertEqual(suffix, f" · {region} · {ch} · {src}",
                             f"ALSO {n} suffix must carry region/chip/source whole")
            hb = self._bbox2(d, htxt, R.font(R.SANSS, hsize))
            sb = self._bbox2(d, suffix, R.font(R.SANS, 9.5))
            self.assertEqual(off, hb + 2, f"ALSO {n} suffix offset must be headline ink + 2")
            self.assertLessEqual(hb + 2 + sb, 305, f"ALSO {n} line ink overflow: {hb + 2 + sb}")
            self.assertGreaterEqual(hsize, 9.5, f"ALSO {n} headline below font floor")

    def test_also_word_rules(self):
        stop = {"is", "to", "in", "on", "of", "the", "a", "an", "at", "by", "for", "vs"}
        compressions = {19, 23, 24, 26, 27, 28}
        self.assertEqual(set(R.ALSO_COMPRESSIONS), compressions)
        snap = self._also_snapshot()
        for n, head, region, peg, ch, src in R.ALSO:
            htxt, hsize, _off, _segs = R.also_line(n)
            self.assertEqual(hsize, 9.5 if n == 27 else 10,
                             f"ALSO {n} headline size drifted")
            words = htxt[:-1].rstrip(" ·,;:").split()
            frozen = head.split()
            if n in compressions:
                self.assertEqual(htxt, R.ALSO_COMPRESSIONS[n], f"ALSO {n} compression drifted")
                # Subsequence of frozen words (punctuation-insensitive;
                # A27 "S." is the one pinned abbreviation of "South").
                def norm(w):
                    return w.strip(" ·,;:")
                sub = [norm(w) for w in words]
                full = [norm(w) for w in frozen]
                pos = 0
                for w in sub:
                    if w == "S.":
                        w = "South"
                    while pos < len(full) and full[pos] != w:
                        pos += 1
                    self.assertLess(pos, len(full),
                                    f"ALSO {n} word {w!r} not a frozen subsequence")
                    pos += 1
            else:
                norm_words = [w.strip(" ·,;:") for w in words]
                norm_frozen = [w.strip(" ·,;:") for w in frozen]
                self.assertEqual(norm_words, norm_frozen[:len(norm_words)],
                                 f"ALSO {n} render words must be a frozen word prefix")
                self.assertNotIn(words[-1].strip(" ·,;:").lower(), stop,
                                 f"ALSO {n} ends with a dangling function word")
                self.assertEqual(htxt, snap[n])

    def test_also_peg_color_legend(self):
        self.assertIn("red region = TODAY, grey = UPDATE", R.ALSO_TITLE)
        for n, head, region, peg, ch, src in R.ALSO:
            _htxt, _hsize, _off, segs = R.also_line(n)
            colors = {t.strip(): c for t, c in segs if t.strip()}
            self.assertEqual(colors[region], R.PEG_COLORS[peg],
                             f"ALSO {n} region colour must encode its peg")
            self.assertEqual(colors[ch], R.CHIP_COLORS[ch],
                             f"ALSO {n} chip colour drifted")

    def test_pins_new_numbering(self):
        import math
        self.assertEqual(R.PINS, {
            1: (0.59, 0.24), 2: (0.13, 0.56), 3: (0.64, 0.47), 4: (0.81, 0.5),
            5: (0.41, 0.56), 6: (0.5, 0.2), 7: (0.69, 0.42), 8: (0.19, 0.3),
            9: (0.57, 0.37), 10: (0.47, 0.31), 11: (0.27, 0.53), 12: (0.35, 0.48),
            13: (0.44, 0.43),
        })
        # Pins follow stories: pin 3 sits at Saudi's v4 pin-6 spot.
        self.assertEqual(R.PINS[3], (0.64, 0.47))
        self.assertEqual(R.PINS[4], (0.81, 0.5))
        L = R.LAYOUT
        pts = {n: (fx * L["map_box_w"], fy * L["map_box_h"]) for n, (fx, fy) in R.PINS.items()}
        mind = min(math.hypot(pts[a][0] - pts[b][0], pts[a][1] - pts[b][1])
                   for a in pts for b in pts if a < b)
        self.assertGreaterEqual(mind, 16, f"map pins too close: {mind:.1f}px")
        self.assertEqual(sorted(R.PINS), [p["n"] for p in R.PANELS])

    def test_lead_scenes_simplified(self):
        import inspect
        for fn in (R.scene_elnino, R.scene_naval):
            src = inspect.getsource(fn)
            self.assertNotIn("pts", src, f"{fn.__name__} still draws wave lines")
        for fn in (R.scene_kyiv, R.scene_elnino, R.scene_naval):
            self.assertNotIn(".arc(", inspect.getsource(fn), f"{fn.__name__} must not use arcs")
        from PIL import Image, ImageDraw
        img = Image.new("RGB", (315, 104), (255, 255, 255))
        R.scene_naval(ImageDraw.Draw(img), 0, 0, 315, 104)
        reds = sum(1 for yy in range(30, 100) for xx in range(40, 90)
                   if img.getpixel((xx, yy)) == (190, 30, 30))
        self.assertGreater(reds, 200, "Saudi '?' ink too small in its measured rect")
        hull = sum(1 for yy in range(66, 104) for xx in range(315)
                   if img.getpixel((xx, yy)) == (66, 76, 92))
        self.assertGreater(hull, 500, "Saudi hull missing from the sea band")
        img2 = Image.new("RGB", (315, 104), (255, 255, 255))
        R.scene_elnino(ImageDraw.Draw(img2), 0, 0, 315, 104)
        bulb = sum(1 for yy in range(74, 104) for xx in range(220, 315)
                   if img2.getpixel((xx, yy)) == (190, 30, 30))
        self.assertGreater(bulb, 200, "El Niño thermometer bulb missing")
        img3 = Image.new("RGB", (220, 90), (255, 255, 255))
        R.scene_kyiv(ImageDraw.Draw(img3), 0, 0, 220, 90)
        bright = sum(1 for r, g, b in img3.getdata() if r > 200 and g > 150 and b < 140)
        self.assertGreater(bright, 120, "Kyiv candle too small")

    def test_scene_containment(self):
        # No scene may paint outside its own rect (v4's El Niño
        # sun rays crossed the scene roof; v5 geometry fixes it).
        from PIL import Image, ImageDraw
        cases = [(p["scene"], 315, 104) if p["n"] <= 3 else (p["scene"], 184, 44)
                 for p in R.PANELS]
        for name, w, h in cases:
            img = Image.new("RGB", (w + 80, h + 60), (255, 255, 255))
            R.SCENES[name](ImageDraw.Draw(img), 40, 30, w, h)
            for yy in range(h + 60):
                for xx in range(w + 80):
                    # PIL rectangles paint both endpoints, so the
                    # scene rect includes its x+w / y+h edge pixels.
                    if 40 <= xx <= 40 + w and 30 <= yy <= 30 + h:
                        continue
                    self.assertEqual(img.getpixel((xx, yy)), (255, 255, 255),
                                     f"scene {name} paints outside its rect at ({xx},{yy})")


if __name__ == "__main__":
    unittest.main()
