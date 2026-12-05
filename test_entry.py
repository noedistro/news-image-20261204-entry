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
        # v2: type sized for legibility at ~300px across (judge
        # criterion 5); no text below the 10.5px floor constants.
        self.assertGreaterEqual(R.FS["lead_head"], 20)
        self.assertGreaterEqual(R.FS["med_head"], 16)
        self.assertGreaterEqual(R.FS["lead_facts"], 13)
        self.assertGreaterEqual(R.FS["med_facts"], 12)
        self.assertGreaterEqual(R.FS["src"], 11)
        self.assertGreaterEqual(R.FS["also_head"], 12)
        self.assertGreaterEqual(R.FS["min"], 10.5)
        for key, size in R.FS.items():
            self.assertGreaterEqual(size, 10.5, f"font {key} below floor")

    def test_facts_fit_panels(self):
        # Medium facts must wrap to at most 2 lines, leads to 3,
        # so text never strikes the source divider.
        from PIL import Image, ImageDraw
        d = ImageDraw.Draw(Image.new("RGB", (8, 8)))
        med_w = (1024 - 24 - 24) / 5 - 20
        lead_w = (1024 - 24 - 16) / 3 - 20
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


if __name__ == "__main__":
    unittest.main()
