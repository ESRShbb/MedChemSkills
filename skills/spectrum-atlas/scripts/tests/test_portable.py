"""End-to-end synthetic tests for the two presets and document round-trip."""

import argparse
import json
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build_atlas
import demo
import qc_atlas


class PortableTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        demo.demo(self.root / "sample")
        self.source = self.root / "sample" / "input.json"
        self.rows = json.loads(self.source.read_text())
        self.out = self.root / "output"
        self.args = argparse.Namespace(
            source=self.source,
            out=self.out,
            ids=None,
            start=None,
            template=None,
            plan=False,
            preset="si",
            trim=False,
        )

    def build(self):
        self.source.write_text(json.dumps(self.rows))
        build_atlas.build(self.args)
        return qc_atlas.analyze(str(self.out / "atlas.docx"), plan_path=str(self.out / "plan.json"))

    def test_round_trip_and_private_path(self):
        report = self.build()
        self.assertTrue(report["passed"], report["failures"])
        self.assertEqual(len(build_atlas.load_source(self.out / "atlas.docx")), 2)
        self.assertNotIn(self.root.name, (self.out / "plan.json").read_text() + json.dumps(report))
        with self.assertRaises(FileExistsError):
            self.build()

    def test_si_rejects_records(self):
        self.rows[0]["kind"] = "Record"
        with self.assertRaises(ValueError):
            self.build()
        self.args.preset = "archive"
        self.assertTrue(self.build()["passed"])

    def test_reorder_template(self):
        self.rows[0]["id"] = "Z"
        self.args.ids = ["Demo A", "Z"]
        self.args.template = self.root / "style.json"
        self.args.template.write_text(json.dumps(dict(width_cm=14, size=11, font="Arial")))
        report = self.build()
        self.assertTrue(report["passed"], report["failures"])
        self.assertEqual(report["capped"]["count"], 0)
        plan = json.loads((self.out / "plan.json").read_text())
        self.assertEqual(plan["rows"][0]["caption"], "Demo A 13C NMR")

    def test_trim_retains_isolated_header(self):
        import io
        from PIL import ImageDraw

        im = Image.new("RGB", (1000, 1000), "white")
        pen = ImageDraw.Draw(im)
        pen.line((100, 30, 900, 30), fill="black")
        pen.rectangle((200, 400, 800, 650), fill="black")
        data = io.BytesIO()
        im.save(data, "PNG")
        self.assertLess(build_atlas.detect_crop(data.getvalue())["t"], 30)

    def test_blank_page(self):
        Image.new("RGB", (2200, 1800), "white").save(self.source.parent / "trace-1.png")
        report = self.build()
        self.assertFalse(report["passed"])
        self.assertIn(1, report["placeholder_pages"])

    def test_paths_cannot_escape(self):
        self.rows[0]["image"] = "../outside.png"
        with self.assertRaises(ValueError):
            self.build()
