#!/usr/bin/env python3
"""Export reviewed Markdown and CSV to Office formats."""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import re
import sys
from pathlib import Path


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig") if path.is_file() else ""


def load_workflow_module():
    path = Path(__file__).resolve().parent / "journal_seminar.py"
    spec = importlib.util.spec_from_file_location("journal_seminar_workflow", path)
    if not spec or not spec.loader:
        raise RuntimeError("Could not load validator")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def phase2_gate(project: Path):
    workflow = load_workflow_module()
    task, paths = workflow.require_project(project)
    if not paths["screening"].is_file():
        return workflow, ["Missing decisions.csv"]
    rows = workflow.read_csv(paths["screening"])
    problems = workflow.phase1_errors(rows, paths["inventory"])
    problems.extend(workflow.fulltext_errors(project, rows, claim_complete=True))
    if not any(row.get("decision") == "Include" for row in rows):
        problems.append("No included studies")
    state = workflow.load_json(paths["state"]) if paths["state"].is_file() else {}
    if not task.get("coverage_checked") and task.get("mode") != "selection":
        problems.append("Check publisher coverage before export")
    for error in state.get("source_errors") or []:
        problems.append(f"Unresolved source error: {error}")
    return workflow, problems


def collect_markdown(project: Path) -> tuple[str, list[Path]]:
    deliverable = project / "05_export" / "seminar.md"
    reports = sorted((project / "04_reviews").glob("*.md"))
    if deliverable.is_file():
        return read_text(deliverable), reports
    phase1 = project / "02_screen" / "screening.md"
    chunks = [read_text(phase1)] if phase1.is_file() else []
    chunks.extend(read_text(path) for path in reports)
    combined = "\n\n---\n\n".join(x for x in chunks if x.strip())
    if not combined:
        raise FileNotFoundError("Missing Markdown sources")
    deliverable.parent.mkdir(parents=True, exist_ok=True)
    deliverable.write_text(combined.rstrip() + "\n", encoding="utf-8")
    return combined, reports


def iter_blocks(markdown: str):
    paragraph: list[str] = []

    def flush():
        nonlocal paragraph
        if paragraph:
            text = " ".join(x.strip() for x in paragraph if x.strip())
            paragraph = []
            if text:
                return ("paragraph", 0, text)
        return None

    for raw in markdown.splitlines():
        line = raw.rstrip()
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        bullet = re.match(r"^\s*[-*+]\s+(.+)$", line)
        if heading:
            item = flush()
            if item:
                yield item
            yield ("heading", len(heading.group(1)), heading.group(2).strip())
        elif bullet:
            item = flush()
            if item:
                yield item
            yield ("bullet", 0, bullet.group(1).strip())
        elif not line.strip() or line.startswith("|") or line.startswith("---"):
            item = flush()
            if item:
                yield item
        else:
            paragraph.append(line)
    item = flush()
    if item:
        yield item


def build_docx(markdown: str, out: Path) -> None:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Pt

    document = Document()
    styles = document.styles
    styles["Normal"].font.name = "Arial"
    styles["Normal"]._element.rPr.rFonts.set(qn("w:eastAsia"), "等线")
    styles["Normal"].font.size = Pt(10.5)
    first = True
    for kind, level, text in iter_blocks(markdown):
        if kind == "heading":
            if first and level == 1:
                paragraph = document.add_heading(text, level=0)
                paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
                first = False
            else:
                document.add_heading(text, level=min(level, 4))
        elif kind == "bullet":
            document.add_paragraph(text, style="List Bullet")
        else:
            document.add_paragraph(text)
    out.parent.mkdir(parents=True, exist_ok=True)
    document.save(out)


def chunk_text(value: str, limit: int = 180) -> list[str]:
    value = re.sub(r"\s+", " ", value).strip()
    if not value:
        return []
    chunks = []
    while len(value) > limit:
        cut = max(
            value.rfind(" ", 0, limit),
            value.rfind("。", 0, limit),
            value.rfind("；", 0, limit),
            value.rfind("，", 0, limit),
        )
        if cut < limit // 3:
            cut = limit
        chunks.append(value[: cut + 1].strip())
        value = value[cut + 1 :].strip()
    if value:
        chunks.append(value)
    return chunks


def build_pptx(markdown: str, out: Path) -> None:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    from pptx.dml.color import RGBColor

    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    title = "Medicinal chemistry Seminar"
    scope = "Selected articles only. Journal coverage was not assessed."
    subtitle = scope if scope in markdown else "Research question, evidence and methods"
    markdown = markdown.replace(scope, "")
    sections: list[tuple[str, list[str]]] = []
    current_title = "Overview"
    current_bullets: list[str] = []
    for kind, level, text in iter_blocks(markdown):
        if kind == "heading" and level <= 2:
            if not sections and not current_bullets and level == 1:
                title = text
                continue
            if current_bullets:
                sections.append((current_title, current_bullets))
            current_title, current_bullets = text, []
        elif kind in {"bullet", "paragraph"}:
            current_bullets.extend(chunk_text(text))
    if current_bullets:
        sections.append((current_title, current_bullets))

    slide = prs.slides.add_slide(prs.slide_layouts[0])
    slide.shapes.title.text = title
    slide.placeholders[1].text = subtitle

    for section_title, bullets in sections:
        for offset in range(0, max(len(bullets), 1), 3):
            slide = prs.slides.add_slide(prs.slide_layouts[1])
            slide.shapes.title.text = section_title if offset == 0 else f"{section_title} (continued)"
            frame = slide.placeholders[1].text_frame
            frame.clear()
            for index, bullet in enumerate(bullets[offset : offset + 3] or ["No content"]):
                paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
                paragraph.text = bullet
                paragraph.level = 0
                paragraph.font.size = Pt(20)
    out.parent.mkdir(parents=True, exist_ok=True)
    for i, slide in enumerate(prs.slides):
        for shape in slide.shapes:
            if not shape.has_text_frame:
                continue
            title_shape = shape == slide.shapes.title
            if i == 0:
                shape.top = Inches(1.8 if title_shape else 4.1)
                shape.height = Inches(2.1 if title_shape else 1.8)
            else:
                shape.top = Inches(0.45 if title_shape else 2.05)
                shape.height = Inches(1.35 if title_shape else 5.0)
            shape.width = Inches(11.3)
            shape.left = Inches(1)
            for paragraph in shape.text_frame.paragraphs:
                paragraph.space_after = Pt(16)
                paragraph.font.name = "Calibri"
                if title_shape:
                    paragraph.font.bold = True
                    paragraph.font.size = Pt(34 if len(shape.text) < 64 else 26)
                    paragraph.font.color.rgb = RGBColor.from_string("143A55")
                else:
                    paragraph.font.size = Pt(22)
                    paragraph.font.color.rgb = RGBColor.from_string("134F56")
    prs.save(out)


def safe_sheet_name(name: str, used: set[str]) -> str:
    name = re.sub(r"[\\/*?:\[\]]", "_", name)[:31] or "Sheet"
    candidate = name
    index = 2
    while candidate in used:
        suffix = f"_{index}"
        candidate = name[: 31 - len(suffix)] + suffix
        index += 1
    used.add(candidate)
    return candidate


def build_xlsx(project: Path, out: Path) -> None:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    csv_paths = [
        project / "01_inventory" / "records.csv",
        project / "02_screen" / "decisions.csv",
        project / "02_screen" / "queue.csv",
        project / "03_PDF" / "files.csv",
    ]
    workbook = Workbook()
    workbook.remove(workbook.active)
    used: set[str] = set()
    for path in csv_paths:
        if not path.is_file():
            continue
        sheet = workbook.create_sheet(safe_sheet_name(path.stem, used))
        with path.open("r", encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        for row in rows:
            sheet.append(row)
            for cell in sheet[sheet.max_row]:
                cell.data_type = "s"
        if rows:
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="305496")
                cell.alignment = Alignment(horizontal="center", vertical="center")
            sheet.freeze_panes = "A2"
            sheet.auto_filter.ref = sheet.dimensions
            for column in range(1, min(sheet.max_column, 24) + 1):
                values = [
                    str(sheet.cell(row=row, column=column).value or "")
                    for row in range(1, min(sheet.max_row, 100) + 1)
                ]
                width = min(max([len(x) for x in values] or [8]) + 2, 45)
                sheet.column_dimensions[get_column_letter(column)].width = max(width, 10)
    if not workbook.sheetnames:
        sheet = workbook.create_sheet("note")
        sheet["A1"] = "No CSV sources"
    out.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(out)


def main() -> int:
    parser = argparse.ArgumentParser(description="Export seminar documents")
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    project = Path(args.project).resolve()
    out_dir = project / "05_export"
    try:
        workflow, gate_problems = phase2_gate(project)
        if gate_problems:
            workflow.write_final_status(project, "blocked", gate_problems)
            print(
                json.dumps(
                    {"status": "blocked", "reason": "Review checks failed", "issues": gate_problems},
                    ensure_ascii=False,
                    indent=2,
                ),
                file=sys.stderr,
            )
            return 2
        markdown, reports = collect_markdown(project)
        if workflow.load_json(project / "task.json").get("mode") == "selection":
            markdown = markdown.replace(
                "\n", "\n\nSelected articles only. Journal coverage was not assessed.\n", 1
            )
        missing = []
        for module, package in [
            ("docx", "python-docx"),
            ("pptx", "python-pptx"),
            ("openpyxl", "openpyxl"),
        ]:
            try:
                __import__(module)
            except ImportError:
                missing.append(package)
        if missing:
            print(
                json.dumps(
                    {
                        "status": "Markdown and CSV only",
                        "missing_packages": missing,
                        "source": str(out_dir / "seminar.md"),
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
            return 2
        docx_path = out_dir / "seminar.docx"
        pptx_path = out_dir / "seminar.pptx"
        xlsx_path = out_dir / "records.xlsx"
        if any(p.exists() for p in (docx_path, pptx_path, xlsx_path)):
            raise FileExistsError("Move previous Office exports before rebuilding")
        build_docx(markdown, docx_path)
        build_pptx(markdown, pptx_path)
        build_xlsx(project, xlsx_path)
        outputs = [docx_path, pptx_path, xlsx_path]
        if any(not path.is_file() or path.stat().st_size == 0 for path in outputs):
            raise RuntimeError("Missing or empty output")
        from docx import Document
        from openpyxl import load_workbook
        from pptx import Presentation

        if not Document(docx_path).paragraphs:
            raise RuntimeError("DOCX missing paragraphs")
        if not Presentation(pptx_path).slides:
            raise RuntimeError("PPTX missing slides")
        if not load_workbook(xlsx_path, read_only=True).sheetnames:
            raise RuntimeError("XLSX missing sheets")
        _, paths = workflow.require_project(project)
        state = workflow.load_json(paths["state"])
        state.update({"phase": "complete", "status": "Exports reopened", "updated": workflow.now_iso()})
        workflow.atomic_json(paths["state"], state)
        workflow.write_final_status(project, "complete")
        print(
            json.dumps(
                {
                    "status": "exported",
                    "reviews": len(reports),
                    "output": [str(path) for path in outputs],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {"status": "blocked", "error": f"{type(exc).__name__}: {exc}"},
                ensure_ascii=False,
                indent=2,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
