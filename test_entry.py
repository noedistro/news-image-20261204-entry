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
        # v4 floors (PLAN-v4 Bagian 6): facts and ALSO type rose,
        # the absolute floor is the task floor of 9.5px.
        self.assertGreaterEqual(R.FS["lead_head"], 20)
        self.assertGreaterEqual(R.FS["med_head"], 17)
        self.assertGreaterEqual(R.FS["lead_facts"], 13.5)
        self.assertGreaterEqual(R.FS["med_facts"], 12.5)
        self.assertGreaterEqual(R.FS["src"], 10.5)
        self.assertGreaterEqual(R.FS["also_head"], 10.5)
        self.assertGreaterEqual(R.FS["min"], 9.5)
        for key, size in R.FS.items():
            self.assertGreaterEqual(size, 9.5, f"font {key} below floor")

    def test_facts_fit_panels(self):
        # v4: wrap on the safe widths (text width minus 1.5px) in
        # SemiBold 12.5/13.5; mediums at most 2 lines, leads 3.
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
        panel3 = R.PANELS[2]["facts"]
        self.assertIn("due", panel3)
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
        self.assertGreaterEqual(R.SCENE_H_LEAD, 80)
        self.assertGreaterEqual(R.SCENE_H_MED, 54)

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
        expected = {
            1: (["13", "31"], "Al Jazeera · Kyiv Independent"),
            2: (["1950", "3.6", "2027", "49M"], "WMO · Reuters"),
            3: (["49", "10:00", "02:00", "817M"], "ABS-CBN · The Chronicle"),
            4: (["53K", "50.9K", "3,737"], "Finnhub · Kitco"),
            5: ([], "Reuters · Arab News"),
            6: (["4"], "Reuters · AP"),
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

    def test_headline_medium_17_no_shrink(self):
        self.assertEqual(R.FS["med_head"], 17)
        self.assertNotIn("hsize", self._draw_src(), "headline shrink loop must be gone")
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS[:3]:
            for ln in p["head"]:
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SERIF, 23)), L["lead_text_w"],
                                     f"lead {p['n']} headline ink overflow")
        for p in R.PANELS[3:]:
            for ln in p["head"]:
                self.assertLessEqual(self._ink_w(d, ln, R.font(R.SERIF, 17)), L["med_text_w"],
                                     f"panel {p['n']} headline ink overflow at 17px")

    def test_facts_semibold_two_lines(self):
        self.assertEqual(R.FS["med_facts"], 12.5)
        self.assertEqual(R.FS["lead_facts"], 13.5)
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for p in R.PANELS[:3]:
            f = R.font(R.SANSS, 13.5)
            lines = R.wrap(d, p["facts"], f, L["lead_wrap_w"])
            self.assertLessEqual(len(lines), 3, f"lead {p['n']} facts overflow")
            for ln in lines:
                self.assertLessEqual(self._ink_w(d, ln, f), L["lead_text_w"])
            self.assertLessEqual(len(R.wrap(d, p["why"], R.font(R.SANSB, 11), L["lead_wrap_w"])), 1,
                                 f"lead {p['n']} why wraps")
        for p in R.PANELS[3:]:
            f = R.font(R.SANSS, 12.5)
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

    def test_source_row_fit_all_panels(self):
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
            if p["n"] == 7:
                self.assertEqual(size, 9.5, "P7 source must shrink to the floor")
            else:
                self.assertEqual(size, 10.5, f"panel {p['n']} source shrank unexpectedly")

    def test_ink_gaps_panels(self):
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        L = R.LAYOUT
        for n in (2, 7, 9, 12):
            p = [q for q in R.PANELS if q["n"] == n][0]
            lead = n <= 3
            if lead:
                scene_b = L["scene_inset"] + R.SCENE_H_LEAD
                lab_y, lf = L["lead_label_y"], R.font(R.SANSB, 11.5)
                hy = [L["lead_head_y"], L["lead_head_y"] + L["lead_head_pitch"]]
                hf, fy0, fp, ff, ww, h = R.font(R.SERIF, 23), L["lead_facts_y"], L["lead_facts_pitch"], R.font(R.SANSS, 13.5), L["lead_wrap_w"], L["lead_h"]
            else:
                scene_b = L["scene_inset"] + R.SCENE_H_MED
                lab_y, lf = L["med_label_y"], R.font(R.SANSB, 10.5)
                hy = [L["med_head_y"], L["med_head_y"] + L["med_head_pitch"]]
                hf, fy0, fp, ff, ww, h = R.font(R.SERIF, 17), L["med_facts_y"], L["med_facts_pitch"], R.font(R.SANSS, 12.5), L["med_wrap_w"], L["med_h"]
            lb = self._box(d, self._label(p), lf)
            lab_t, lab_b = lab_y + lb[1], lab_y + lb[3]
            hb = [self._box(d, t, hf) for t in p["head"]]
            h_t, h_b = hy[0] + hb[0][1], hy[1] + hb[1][3]
            fl = R.wrap(d, p["facts"], ff, ww)
            fb = [self._box(d, t, ff) for t in fl]
            f_t = fy0 + fb[0][1]
            f_b = fy0 + (len(fl) - 1) * fp + fb[-1][3]
            div = h - L["divider_from_bottom"]
            chip_t = div + 3
            gaps = [lab_t - scene_b, h_t - lab_b, f_t - h_b, chip_t - div]
            if p["why"]:
                wb = self._box(d, p["why"], R.font(R.SANSB, 11))
                wy = div - 18
                gaps += [wy + wb[1] - f_b, div - (wy + wb[3])]
            else:
                gaps += [div - f_b]
            for g in gaps:
                self.assertGreaterEqual(g, 2, f"panel {n} ink gap {g:.1f}px < 2px")
            self.assertLessEqual(chip_t + L["chip_h"], h - 6, f"panel {n} chip ink past panel pad")

    def test_ink_inside_frame(self):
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
        meta_bot = 0
        for n, head, region, peg, ch, src in R.ALSO:
            meta_bot = max(meta_bot, self._box(d, f"{region} · {peg} · {ch} · {src}", R.font(R.SANS, 9.5))[3])
        also_bot = L["also_head_y"] + 9 * L["also_pitch"] + L["also_meta_dy"] + meta_bot
        self.assertLessEqual(also_bot, L["bottom_h"] - 3, "ALSO meta ink leaves its panel")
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

    def test_frozen_v4(self):
        heads = {
            1: ["Kyiv mourns 13 dead;", "Friday day of mourning"],
            2: ["Strongest El Niño on", "record nears peak"],
            3: ["Duterte to testify in", "Manila Friday"],
            4: ["Bitcoin slides,", "gold climbs Friday"],
            5: ["Rubio: Russia 'not", "serious' on peace"],
            6: ["4 Syrian dead:", "accident or strike?"],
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
            3: ("SE ASIA · PHILIPPINES", "TODAY", "CONFIRMED", "DAY 49",
                "VP due on stand Fri 10:00 Manila (02:00 UTC), Day 49. P817M unexplained-wealth charge. Volunteered.",
                "Why it matters: rare VP defence in person.", "ABS-CBN · The Chronicle", "duterte"),
            4: ("GLOBAL · MARKETS", "TODAY", "CONFIRMED", "BTC ~$53K",
                "BTC ~$53K Fri (Thu low $50.9K). Gold $3,737.", "", "Finnhub · Kitco", "markets"),
            5: ("EUROPE · NATO", "UPDATE", "REPORTED", "NO CONSENSUS",
                "Rubio Thu: Russia not serious. Rutte: no consensus.", "", "Reuters · Arab News", "nato"),
            6: ("M EAST · SAUDI", "UPDATE", "CLAIM", "4 OFFICERS",
                "Chief +3 killed Thu. Riyadh: accident; officials: strike.", "", "Reuters · AP", "naval"),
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
            1: (0.59, 0.24), 2: (0.13, 0.56), 3: (0.81, 0.5), 4: (0.41, 0.56),
            5: (0.5, 0.2), 6: (0.64, 0.47), 7: (0.69, 0.42), 8: (0.19, 0.3),
            9: (0.57, 0.37), 10: (0.47, 0.31), 11: (0.27, 0.53), 12: (0.35, 0.48),
            13: (0.44, 0.43),
        })

    def test_gutters_widened(self):
        L = R.LAYOUT
        self.assertEqual(L["gutter_lead"], 12)
        self.assertEqual(L["gutter_med"], 8)
        self.assertEqual(L["gutter_bottom"], 10)
        self.assertEqual(L["pad_text"], 5)
        self.assertEqual(L["scene_inset"], 5)

    def test_scene_heights_kept(self):
        self.assertEqual(R.SCENE_H_LEAD, 82)
        self.assertEqual(R.SCENE_H_MED, 54)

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

    def test_no_also_truncation(self):
        # Guard: at the v4 ALSO sizes (10.5/9.5) no ALSO line may
        # reach the 297px text width, so the truncation safeguard
        # in render() never triggers.
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        for n, head, region, peg, ch, src in R.ALSO:
            self.assertLessEqual(self._ink_w(d, head, R.font(R.SANSS, 10.5)), 297,
                                 f"ALSO {n} headline would truncate")
            meta = f"{region} · {peg} · {ch} · {src}"
            self.assertLessEqual(self._ink_w(d, meta, R.font(R.SANS, 9.5)), 297,
                                 f"ALSO {n} meta would truncate")

    def test_font_floor(self):
        self.assertEqual(R.FS["med_head"], 17)
        self.assertEqual(R.FS["med_facts"], 12.5)
        self.assertEqual(R.FS["lead_facts"], 13.5)
        self.assertEqual(R.FS["src"], 10.5)
        self.assertEqual(R.FS["label_med"], 10.5)
        self.assertEqual(R.FS["chip"], 9.5)
        self.assertEqual(R.FS["also_head"], 10.5)
        self.assertEqual(R.FS["also_meta"], 9.5)
        self.assertEqual(R.FS["min"], 9.5)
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


if __name__ == "__main__":
    unittest.main()
