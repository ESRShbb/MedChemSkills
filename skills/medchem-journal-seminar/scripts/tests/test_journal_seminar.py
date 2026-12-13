from __future__ import annotations

import argparse
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "journal_seminar.py"
SPEC = importlib.util.spec_from_file_location("journal_seminar", SCRIPT)
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)


class JournalSeminarTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        args = argparse.Namespace(
            journal="Science",
            issn="",
            start="2025-01-01",
            end="2025-06-30",
            out=str(self.root),
            focus="sample",
        )
        self.assertEqual(MODULE.cmd_init(args), 0)
        self.project = next(self.root.iterdir())

    def tearDown(self):
        self.temp.cleanup()

    def discover_fixture(self):
        fixture = Path(__file__).resolve().parent / "fixtures" / "crossref_sample.json"
        args = argparse.Namespace(
            project=str(self.project),
            fixture_json=str(fixture),
            rows=100,
            mailto="",
        )
        self.assertEqual(MODULE.cmd_discover(args), 0)

    def test_inventory_row_loss_or_change_blocks_reports(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        rows = MODULE.read_csv(paths["screening"])
        for r in rows:
            r.update(decision="Exclude", priority="Green", reason="Outside scope")
        self.assertFalse(MODULE.phase1_errors(rows, paths["inventory"]))
        self.assertTrue(MODULE.phase1_errors(rows[:1], paths["inventory"]))
        rows[0]["DOI"] += "x"
        self.assertTrue(MODULE.phase1_errors(rows, paths["inventory"]))

    def test_inconsistent_priority(self):
        for decision in ["Include", "Insufficient", "Uncertain"]:
            row = dict(decision=decision, priority="Green", reason="test", pdf_status="Pending")
            self.assertTrue(MODULE.phase1_errors([row]))

    def test_doi_prefixes_and_duplicate_files(self):
        row = {"DOI": "10.1000/demo"}
        self.assertIsNone(MODULE.best_pdf_match(row, [Path("10.1000_demo2.pdf")])[0])
        files = [Path("a/10.1000_demo.pdf"), Path("b/10.1000_demo.pdf")]
        self.assertIsNone(MODULE.best_pdf_match(row, files)[0])

    def test_selection_keeps_scope(self):
        fixture = SCRIPT.parent / "tests" / "fixtures" / "crossref_sample.json"
        selected = self.root / "selected.json"
        MODULE.atomic_json(selected, {"items": MODULE.load_json(fixture)["items"][:1]})
        args = argparse.Namespace(project=self.project, fixture_json=selected, selection=True)
        self.assertEqual(MODULE.cmd_discover(args), 0)
        with self.assertRaises(ValueError):
            MODULE.cmd_confirm_coverage(
                argparse.Namespace(project=self.project, note="Test for scope protection")
            )

    def test_local_uri_cannot_be_downloaded(self):
        self.discover_fixture()
        p = MODULE.project_paths(self.project)
        rows = MODULE.read_csv(p["screening"])
        rows[0].update(priority="Red", pdf_url="file:///private.pdf")
        MODULE.write_csv(p["screening"], rows)
        with patch.object(MODULE.urllib.request, "urlopen") as opener:
            self.assertNotEqual(MODULE.cmd_download_direct(argparse.Namespace(project=self.project)), 0)
            opener.assert_not_called()

    def test_retry_closes_only_resolved_source_error(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        args = argparse.Namespace(project=self.project, max_records=1, delay=0)
        with patch.object(MODULE, "fetch_europe_pmc", side_effect=TimeoutError("source timeout")):
            MODULE.cmd_enrich_abstracts(args)
        self.assertTrue(MODULE.load_json(paths["state"])["source_errors"])
        row = MODULE.read_csv(paths["screening"])[0]
        with patch.object(MODULE, "fetch_europe_pmc", return_value={"doi": row["DOI"], "pmid": "123"}):
            MODULE.cmd_enrich_abstracts(args)
        state = MODULE.load_json(paths["state"])
        self.assertFalse(state["source_errors"])
        self.assertTrue(state["resolved_errors"])

    def test_doi_dedup_and_closed_date_window(self):
        self.discover_fixture()
        rows = MODULE.read_csv(MODULE.project_paths(self.project)["inventory"])
        self.assertEqual(len(rows), 2)
        self.assertEqual({row["DOI"] for row in rows}, {"10.1000/mg.001", "10.1000/syn.002"})
        self.assertTrue(all("2025-01-01" <= row["date"] <= "2025-06-30" for row in rows))

    def test_phase1_report_uses_priority_labels(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        rows = MODULE.read_csv(paths["screening"])
        for row in rows:
            if row["DOI"] == "10.1000/mg.001":
                row["decision"] = "Include"
                row["priority"] = "Red"
                row["reason"] = "The study matches the selected topic."
                row["pdf_status"] = "Paywall"
            else:
                row["decision"] = "Exclude"
                row["priority"] = "Green"
                row["reason"] = "Outside the selected scope."
                row["pdf_status"] = "Pending"
        MODULE.write_csv(paths["screening"], rows)
        self.assertEqual(MODULE.cmd_phase1_report(argparse.Namespace(project=str(self.project))), 0)
        text = paths["phase1"].read_text(encoding="utf-8")
        self.assertIn("🔴 Red - priority reading", text)
        self.assertIn("Include", text)
        self.assertNotIn("downloaded_open_access", text)
        manual = MODULE.read_csv(paths["manual"])
        self.assertEqual(len(manual), 1)

    def test_fulltext_claim_without_pdf_is_rejected(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        rows = MODULE.read_csv(paths["screening"])
        for row in rows:
            row["decision"] = "Include" if row["DOI"] == "10.1000/mg.001" else "Exclude"
            row["priority"] = "Red" if row["DOI"] == "10.1000/mg.001" else "Green"
            row["reason"] = "Screened for the selected topic"
            row["pdf_status"] = "Pending"
            row["review_status"] = "reviewed" if row["DOI"] == "10.1000/mg.001" else "abstract_only"
            row["review_file"] = "04_reviews/JS0001.md" if row["DOI"] == "10.1000/mg.001" else ""
        MODULE.write_csv(paths["screening"], rows)
        result = MODULE.cmd_validate(
            argparse.Namespace(project=str(self.project), phase="2", claim_complete=False)
        )
        self.assertEqual(result, 2)

    def test_invalid_decision_is_rejected(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        rows = MODULE.read_csv(paths["screening"])
        rows[0]["decision"] = "include"
        rows[0]["priority"] = "Red"
        rows[0]["reason"] = "测试"
        MODULE.write_csv(paths["screening"], rows)
        problems = MODULE.phase1_errors(rows)
        self.assertTrue(any("invalid" in problem for problem in problems))

    def test_open_pdf_status(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        source_pdf = self.root / "public.pdf"
        source_pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        rows = MODULE.read_csv(paths["screening"])
        rows[0]["decision"] = "Include"
        rows[0]["priority"] = "Red"
        rows[0]["reason"] = "公开直链测试"
        rows[0]["pdf_url"] = "https://example.org/demo.pdf"
        MODULE.write_csv(paths["screening"], rows)
        from unittest.mock import patch
        import io

        class Response(io.BytesIO):
            headers = {}

        with patch.object(
            MODULE.urllib.request, "urlopen", return_value=Response(source_pdf.read_bytes())
        ):
            result = MODULE.cmd_download_direct(
                argparse.Namespace(project=str(self.project), timeout=5, max_bytes=1024 * 1024)
            )
        self.assertEqual(result, 0)
        updated = MODULE.read_csv(paths["screening"])
        self.assertEqual(updated[0]["pdf_status"], "Open")
        self.assertTrue((self.project / updated[0]["pdf_file"]).is_file())

    def test_coverage_confirmation_requires_explanation(self):
        with self.assertRaises(ValueError):
            MODULE.cmd_confirm_coverage(argparse.Namespace(project=str(self.project), note="已核对"))
        self.assertEqual(
            MODULE.cmd_confirm_coverage(
                argparse.Namespace(
                    project=str(self.project), note="已核对出版社2025年1月至6月全部期号目录"
                )
            ),
            0,
        )
        task = MODULE.load_json(MODULE.project_paths(self.project)["task"])
        self.assertTrue(task["coverage_checked"])

    def test_partial_date_is_not_invented(self):
        row = MODULE.normalize_crossref(
            {
                "DOI": "10.1000/year.only",
                "title": ["Year-only record"],
                "published-online": {"date-parts": [[2025]]},
                "type": "journal-article",
            },
            "Science",
            "fixture",
        )
        self.assertEqual(row["date"], "2025")
        self.assertEqual(row["retrieval"], "Incomplete date")
        self.assertTrue(MODULE.within_window(row, "2025-01-01", "2025-06-30"))

    def test_europe_pmc_enrichment_is_identity_checked(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        with patch.object(
            MODULE,
            "fetch_europe_pmc",
            return_value={
                "doi": "10.1000/mg.001",
                "pmid": "12345678",
                "abstractText": "A verified abstract from Europe PMC.",
            },
        ):
            result = MODULE.cmd_enrich_abstracts(
                argparse.Namespace(project=str(self.project), max_records=1, delay=0)
            )
        self.assertEqual(result, 0)
        rows = MODULE.read_csv(paths["screening"])
        target = next(row for row in rows if row["DOI"] == "10.1000/mg.001")
        self.assertEqual(target["PMID"], "12345678")
        self.assertIn("Europe PMC", target["source"])

    def test_scan_uploaded_pdf_matches_doi_filename(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        pdf = paths["pdf_dir"] / "10.1000_mg.001.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        self.assertEqual(MODULE.cmd_scan_pdfs(argparse.Namespace(project=str(self.project))), 0)
        rows = MODULE.read_csv(paths["screening"])
        target = next(row for row in rows if row["DOI"] == "10.1000/mg.001")
        self.assertEqual(target["pdf_status"], "Local")

    def test_repeat_discover_preserves_human_work(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        rows = MODULE.read_csv(paths["screening"])
        target = next(row for row in rows if row["DOI"] == "10.1000/mg.001")
        target.update(
            {
                "decision": "Include",
                "priority": "Red",
                "reason": "Preserve decisions",
                "pdf_status": "Local",
                "pdf_file": "03_PDF/articles/10.1000_mg.001.pdf",
                "review_status": "in_progress",
                "review_file": "04_reviews/10.1000_mg.001.md",
            }
        )
        MODULE.write_csv(paths["screening"], rows)
        self.discover_fixture()
        updated = MODULE.read_csv(paths["screening"])
        target = next(row for row in updated if row["DOI"] == "10.1000/mg.001")
        self.assertEqual(target["reason"], "Preserve decisions")
        self.assertEqual(target["pdf_status"], "Local")
        self.assertEqual(target["review_status"], "in_progress")

    def test_phase1_report_does_not_regress_second_stage(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        rows = MODULE.read_csv(paths["screening"])
        for row in rows:
            if row["DOI"] == "10.1000/mg.001":
                row.update({"decision": "Include", "priority": "Red", "reason": "相关"})
            else:
                row.update({"decision": "Exclude", "priority": "Green", "reason": "纯合成"})
        MODULE.write_csv(paths["screening"], rows)
        state = MODULE.load_json(paths["state"])
        state.update({"phase": "reviewing", "status": "PDFs indexed"})
        MODULE.atomic_json(paths["state"], state)
        self.assertEqual(MODULE.cmd_phase1_report(argparse.Namespace(project=str(self.project))), 0)
        updated = MODULE.load_json(paths["state"])
        self.assertEqual(updated["phase"], "reviewing")
        self.assertEqual(updated["status"], "PDFs indexed")

    def test_tiny_pdf_and_empty_report_cannot_pass_fulltext_gate(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        pdf = paths["pdf_dir"] / "10.1000_mg.001.pdf"
        pdf.write_bytes(b"%PDF-1.4\n%%EOF\n")
        report = paths["reports"] / "10.1000_mg.001.md"
        report.write_text("# 空白占位\n", encoding="utf-8")
        rows = MODULE.read_csv(paths["screening"])
        target = next(row for row in rows if row["DOI"] == "10.1000/mg.001")
        target.update(
            {
                "decision": "Include",
                "priority": "Red",
                "reason": "相关",
                "pdf_status": "Local",
                "pdf_file": pdf.relative_to(self.project).as_posix(),
                "review_status": "reviewed",
                "review_file": report.relative_to(self.project).as_posix(),
            }
        )
        MODULE.write_csv(paths["screening"], rows)
        problems = MODULE.fulltext_errors(self.project, rows)
        self.assertTrue(any("PDF too small" in item for item in problems))
        self.assertTrue(any("too short" in item for item in problems))

    def test_prepare_reviews_creates_non_overwriting_skeleton(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        pdf = paths["pdf_dir"] / "10.1000_mg.001.pdf"
        pdf.write_bytes(b"%PDF-1.4\n" + b"0" * 2048 + b"\n%%EOF\n")
        rows = MODULE.read_csv(paths["screening"])
        target = next(row for row in rows if row["DOI"] == "10.1000/mg.001")
        target.update(
            {
                "decision": "Include",
                "priority": "Red",
                "reason": "相关",
                "pdf_status": "Local",
                "pdf_file": pdf.relative_to(self.project).as_posix(),
            }
        )
        for row in rows:
            if row is not target:
                row.update({"decision": "Exclude", "priority": "Green", "reason": "纯合成"})
        MODULE.write_csv(paths["screening"], rows)
        self.assertEqual(MODULE.cmd_prepare_reviews(argparse.Namespace(project=str(self.project))), 0)
        updated = MODULE.read_csv(paths["screening"])
        target = next(row for row in updated if row["DOI"] == "10.1000/mg.001")
        report = self.project / target["review_file"]
        self.assertTrue(report.is_file())
        self.assertEqual(target["review_status"], "in_progress")
        report.write_text("Human edits", encoding="utf-8")
        self.assertEqual(MODULE.cmd_prepare_reviews(argparse.Namespace(project=str(self.project))), 0)
        self.assertEqual(report.read_text(encoding="utf-8"), "Human edits")

    def test_substantive_fulltext_report_can_pass_content_gate(self):
        self.discover_fixture()
        paths = MODULE.project_paths(self.project)
        pdf = paths["pdf_dir"] / "10.1000_mg.001.pdf"
        pdf.write_bytes(b"%PDF-1.4\n" + b"0" * 2048 + b"\n%%EOF\n")
        report = paths["reports"] / "10.1000_mg.001.md"
        body = "Synthetic review content for a parser test." * 60
        report.write_text(
            f"""# Molecular glue example

## Scope
- Journal, year, DOI:Science；2025；10.1000/mg.001
- PDF:03_PDF/articles/10.1000_mg.001.pdf
- Checked: Introduction and Figures 1–5
- Missing: No missing files in this synthetic exercise

## Evidence labels
- Observation: 以下实验事实均给出图号定位。
- Authors claim: Claim from the example.
- Assessment: Hypothesis for discussion.

## Research question
{body}
## Evidence sequence
{body}
## Methods and controls
{body}
## Findings（简要）
{body}
## Discussion
{body}
## Evidence index
| 判断 | 证据类型 | PDF页码/章节/图号 |
|---|---|---|
| 立题依据 | Observation | PDF第2页，引言第3段 |
| 机制证据 | Authors claim | Figure 3及Results |
| 技术边界 | Assessment | Methods第8页与Figure 5 |
""",
            encoding="utf-8",
        )
        rows = MODULE.read_csv(paths["screening"])
        for row in rows:
            if row["DOI"] == "10.1000/mg.001":
                row.update(
                    {
                        "decision": "Include",
                        "priority": "Red",
                        "reason": "相关",
                        "pdf_status": "Local",
                        "pdf_file": pdf.relative_to(self.project).as_posix(),
                        "review_status": "reviewed",
                        "review_file": report.relative_to(self.project).as_posix(),
                    }
                )
            else:
                row.update({"decision": "Exclude", "priority": "Green", "reason": "纯合成"})
        self.assertEqual(MODULE.fulltext_errors(self.project, rows, claim_complete=True), [])


if __name__ == "__main__":
    unittest.main()
