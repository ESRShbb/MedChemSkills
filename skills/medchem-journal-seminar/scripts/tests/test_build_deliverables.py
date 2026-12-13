from __future__ import annotations

import importlib.util
import tempfile
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "build_deliverables.py"
SPEC = importlib.util.spec_from_file_location("build_deliverables", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class BuildDeliverablesTests(unittest.TestCase):
    def test_chunk_text_keeps_all_content(self):
        source = "第一句用于note立题。第二句用于note结构；第三句用于note技术创新。"
        chunks = MODULE.chunk_text(source, limit=12)
        self.assertGreater(len(chunks), 1)
        self.assertEqual("".join(chunks), source)

    def test_safe_sheet_name_is_valid_and_unique(self):
        used: set[str] = set()
        first = MODULE.safe_sheet_name("筛选/决定:2025?[上半年]", used)
        second = MODULE.safe_sheet_name("筛选/决定:2025?[上半年]", used)
        self.assertLessEqual(len(first), 31)
        self.assertNotRegex(first, r"[\\/*?:\[\]]")
        self.assertNotEqual(first, second)

    def test_collect_markdown_prefers_existing_final_report(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            deliverable = project / "05_export" / "seminar.md"
            deliverable.parent.mkdir(parents=True)
            deliverable.write_text("# Reviewed synthesis\n", encoding="utf-8")
            markdown, reports = MODULE.collect_markdown(project)
            self.assertEqual(markdown, "# Reviewed synthesis\n")
            self.assertEqual(reports, [])

    def test_collect_markdown_builds_from_phase1_and_article_reports(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            phase1 = project / "02_screen" / "screening.md"
            article = project / "04_reviews" / "JS0001.md"
            phase1.parent.mkdir(parents=True)
            article.parent.mkdir(parents=True)
            phase1.write_text("# 第一阶段\n", encoding="utf-8")
            article.write_text("# reviews\n", encoding="utf-8")
            markdown, reports = MODULE.collect_markdown(project)
            self.assertIn("第一阶段", markdown)
            self.assertIn("reviews", markdown)
            self.assertEqual(reports, [article])
            self.assertTrue((project / "05_export" / "seminar.md").is_file())

    def test_phase2_gate_refuses_phase1_only_project(self):
        workflow = MODULE.load_workflow_module()
        with tempfile.TemporaryDirectory() as directory:
            out = Path(directory)
            args = type(
                "Args",
                (),
                {
                    "journal": "Science",
                    "issn": "",
                    "start": "2025-01-01",
                    "end": "2025-06-30",
                    "out": str(out),
                    "focus": "sample",
                },
            )()
            self.assertEqual(workflow.cmd_init(args), 0)
            project = next(out.iterdir())
            fixture = Path(__file__).resolve().parent / "fixtures" / "crossref_sample.json"
            discover = type(
                "Args",
                (),
                {"project": str(project), "fixture_json": str(fixture), "rows": 100, "mailto": ""},
            )()
            self.assertEqual(workflow.cmd_discover(discover), 0)
            rows = workflow.read_csv(workflow.project_paths(project)["screening"])
            for row in rows:
                if row["DOI"] == "10.1000/mg.001":
                    row.update({"decision": "Include", "priority": "Red", "reason": "相关"})
                else:
                    row.update({"decision": "Exclude", "priority": "Green", "reason": "纯合成"})
            workflow.write_csv(workflow.project_paths(project)["screening"], rows)
            _, problems = MODULE.phase2_gate(project)
            self.assertTrue(any("incomplete review" in item for item in problems))


if __name__ == "__main__":
    unittest.main()
