#!/usr/bin/env python3
"""Screen journal records and validate evidence-linked reviews."""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Iterable


if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


HEADERS = [
    "id",
    "journal",
    "title",
    "authors",
    "DOI",
    "PMID",
    "online_date",
    "issue_date",
    "date",
    "type",
    "abstract",
    "url",
    "pdf_url",
    "source",
    "retrieval",
    "decision",
    "priority",
    "reason",
    "pdf_status",
    "pdf_file",
    "review_status",
    "review_file",
]

DECISIONS = {"Include", "Exclude", "Uncertain", "Insufficient"}
PRIORITIES = {"Red", "Yellow", "Green"}
PDF_STATUSES = {
    "Pending",
    "Open",
    "Licensed",
    "Local",
    "Zotero",
    "Paywall",
    "Login",
    "Challenge",
    "Missing SI",
    "Unavailable",
}
FULLTEXT_STATUSES = {"not_started", "abstract_only", "in_progress", "reviewed"}
PRESERVED_FIELDS = {
    "id",
    "PMID",
    "abstract",
    "decision",
    "priority",
    "reason",
    "pdf_status",
    "pdf_file",
    "review_status",
    "review_file",
}
FINAL_STATUSES = {"screened", "waiting_for_pdf", "partial_review", "complete", "partial", "blocked"}


def now_iso() -> str:
    return dt.datetime.now().astimezone().replace(microsecond=0).isoformat()


def parse_date(value: str) -> dt.date:
    try:
        return dt.date.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"Expected YYYY-MM-DD: {value}") from exc


def atomic_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_csv(path: Path, rows: Iterable[dict[str, Any]], headers: list[str] = HEADERS) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=headers, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key, "") for key in headers})


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return [dict(row) for row in csv.DictReader(stream)]


def safe_name(value: str, limit: int = 100) -> str:
    value = unicodedata.normalize("NFKC", value).strip()
    value = re.sub(r"[<>:\"/\\|?*\x00-\x1f]", "_", value)
    value = re.sub(r"\s+", "_", value).strip("._")
    return (value or "journal-seminar")[:limit]


def normalize_doi(value: str) -> str:
    value = html.unescape(value or "").strip().lower()
    value = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", value)
    value = re.sub(r"^doi:\s*", "", value)
    value = value.strip().rstrip(".,;")
    if value.endswith(")") and value.count(")") > value.count("("):
        value = value[:-1]
    return value


def normalize_title(value: str) -> str:
    value = unicodedata.normalize("NFKC", html.unescape(value or "")).casefold()
    return re.sub(r"[^\w]+", "", value, flags=re.UNICODE)


def strip_markup(value: str) -> str:
    value = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def crossref_date(block: Any) -> str:
    try:
        parts = block["date-parts"][0]
        if not parts:
            return ""
        year = int(parts[0])
        if len(parts) == 1:
            return f"{year:04d}"
        month = int(parts[1])
        if len(parts) == 2:
            return f"{year:04d}-{month:02d}"
        day = int(parts[2])
        return dt.date(year, month, day).isoformat()
    except (KeyError, TypeError, ValueError, IndexError):
        return ""


def first_text(value: Any) -> str:
    if isinstance(value, list):
        return str(value[0]) if value else ""
    return str(value or "")


def load_registry() -> dict[str, Any]:
    path = Path(__file__).resolve().parent.parent / "assets" / "journal_registry.json"
    return load_json(path)


def resolve_journal(name: str, explicit_issn: str = "") -> tuple[str, list[str]]:
    if explicit_issn:
        if not re.fullmatch(r"[0-9]{4}-[0-9]{3}[0-9Xx]", explicit_issn):
            raise ValueError("Use ISSN format NNNN-NNNX")
        return name, [explicit_issn.upper()]
    needle = unicodedata.normalize("NFKC", name).casefold().strip()
    for item in load_registry().get("journals", []):
        aliases = {
            str(item.get("name", "")).casefold(),
            *[str(x).casefold() for x in item.get("aliases", [])],
        }
        if needle in aliases:
            return str(item["name"]), [str(x).upper() for x in item.get("issn", [])]
    raise ValueError(f"Unknown journal {name}. Supply its verified ISSN using --issn.")


def project_paths(project: Path) -> dict[str, Path]:
    return {
        "task": project / "task.json",
        "state": project / "state.json",
        "inventory": project / "01_inventory" / "records.csv",
        "raw": project / "01_inventory" / "crossref_raw.json",
        "coverage": project / "01_inventory" / "coverage.md",
        "screening": project / "02_screen" / "decisions.csv",
        "phase1": project / "02_screen" / "screening.md",
        "manual": project / "02_screen" / "queue.csv",
        "pdf_manifest": project / "03_PDF" / "files.csv",
        "pdf_dir": project / "03_PDF" / "articles",
        "supp_dir": project / "03_PDF" / "supplements",
        "reports": project / "04_reviews",
        "deliverables": project / "05_export",
        "final": project / "status.md",
    }


def require_project(project: Path) -> tuple[dict[str, Any], dict[str, Path]]:
    paths = project_paths(project)
    if not paths["task"].is_file():
        raise FileNotFoundError(f"Missing task.json: {paths['task']}")
    return load_json(paths["task"]), paths


def cmd_init(args: argparse.Namespace) -> int:
    start = parse_date(args.start)
    end = parse_date(args.end)
    if end < start:
        raise ValueError("Start date must precede or equal end date")
    journal_name, issns = resolve_journal(args.journal, args.issn)
    root = Path(args.out).resolve() / safe_name(f"{journal_name}_{start}_{end}")
    paths = project_paths(root)
    if paths["task"].is_file():
        existing = load_json(paths["task"])
        same_task = (
            existing.get("journal") == journal_name
            and existing.get("ISSN") == issns
            and existing.get("focus", "") == getattr(args, "focus", "")
            and existing.get("start") == start.isoformat()
            and existing.get("end") == end.isoformat()
        )
        if not same_task:
            raise FileExistsError(f"Project parameters differ: {root}")
        print(json.dumps({"status": "Resumed", "project": str(root)}, ensure_ascii=False, indent=2))
        return 0
    for key in ("pdf_dir", "supp_dir", "reports", "deliverables"):
        paths[key].mkdir(parents=True, exist_ok=True)
    task = {
        "name": f"{journal_name} {start} to {end} Medicinal chemistry seminar",
        "journal": journal_name,
        "ISSN": issns,
        "start": start.isoformat(),
        "end": end.isoformat(),
        "date_basis": "online_date",
        "focus": getattr(args, "focus", ""),
        "coverage_checked": False,
        "created": now_iso(),
    }
    atomic_json(paths["task"], task)
    atomic_json(
        paths["state"],
        {
            "phase": "screening",
            "status": "Initialized",
            "updated": now_iso(),
            "source_errors": [],
            "counts": {},
        },
    )
    print(
        json.dumps(
            {"project": str(root), "journal": journal_name, "ISSN": issns}, ensure_ascii=False, indent=2
        )
    )
    return 0


def fetch_crossref(
    issn: str, start: str, end: str, rows: int, mailto: str = ""
) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    cursor = "*"
    seen_cursors: set[str] = set()
    items: list[dict[str, Any]] = []
    pages: list[dict[str, str]] = []
    for page_number in range(1, 101):
        params = {
            "filter": f"from-pub-date:{start},until-pub-date:{end},type:journal-article",
            "rows": str(rows),
            "cursor": cursor,
        }
        if mailto:
            params["mailto"] = mailto
        url = f"https://api.crossref.org/journals/{urllib.parse.quote(issn)}/works?{urllib.parse.urlencode(params)}"
        request = urllib.request.Request(
            url,
            headers={"User-Agent": f"medchem-journal-seminar/0.2 (+mailto:{mailto or 'not-provided'})"},
        )
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
        message = payload.get("message") or {}
        batch = message.get("items") or []
        items.extend(batch)
        next_cursor = str(message.get("next-cursor") or "")
        pages.append({"ISSN": issn, "page": str(page_number), "items": str(len(batch)), "status": "ok"})
        if not batch or len(batch) < rows:
            break
        if not next_cursor or next_cursor in seen_cursors or cursor == next_cursor:
            raise ValueError("Incomplete pagination")
        seen_cursors.add(cursor)
        cursor = next_cursor
        time.sleep(0.05)
    else:
        raise ValueError("Pagination limit reached. Split the date window.")
    return items, pages


def normalize_crossref(item: dict[str, Any], journal: str, source: str) -> dict[str, str]:
    online = crossref_date(item.get("published-online") or {})
    issue = crossref_date(item.get("published-print") or item.get("published") or {})
    chosen = online or issue
    authors = []
    for author in item.get("author") or []:
        name = " ".join(
            x
            for x in [str(author.get("given") or "").strip(), str(author.get("family") or "").strip()]
            if x
        )
        if name:
            authors.append(name)
    pdf_url = ""
    for link in item.get("link") or []:
        content_type = str(link.get("content-type") or "").lower()
        if "pdf" in content_type:
            pdf_url = str(link.get("URL") or "")
            break
    doi = normalize_doi(str(item.get("DOI") or ""))
    return {
        "id": "",
        "journal": journal,
        "title": strip_markup(first_text(item.get("title"))),
        "authors": "; ".join(authors),
        "DOI": doi,
        "PMID": "",
        "online_date": online,
        "issue_date": issue,
        "date": chosen,
        "type": str(item.get("subtype") or item.get("type") or ""),
        "abstract": strip_markup(str(item.get("abstract") or "")),
        "url": str(item.get("URL") or (f"https://doi.org/{doi}" if doi else "")),
        "pdf_url": pdf_url,
        "source": source,
        "retrieval": "Records" if len(chosen) == 10 else "Incomplete date",
        "decision": "",
        "priority": "",
        "reason": "",
        "pdf_status": "Pending",
        "pdf_file": "",
        "review_status": "abstract_only",
        "review_file": "",
    }


def deduplicate(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {}
    for row in rows:
        doi = normalize_doi(row.get("DOI", ""))
        title = normalize_title(row.get("title", ""))
        key = record_key(row)
        if not title and not doi:
            key = f"unknown:{len(merged)}"
        if key not in merged:
            merged[key] = row
            continue
        old = merged[key]
        for field in HEADERS:
            if not old.get(field) and row.get(field):
                old[field] = row[field]
        sources = {
            x.strip()
            for x in (old.get("source", "") + ";" + row.get("source", "")).split(";")
            if x.strip()
        }
        old["source"] = "; ".join(sorted(sources))
    result = sorted(merged.values(), key=lambda r: (r.get("date", ""), r.get("title", "")))
    for index, row in enumerate(result, 1):
        row["id"] = f"JS{index:04d}"
    return result


def record_key(row: dict[str, str]) -> str:
    doi = normalize_doi(row.get("DOI", ""))
    title = normalize_title(row.get("title", ""))
    if doi:
        return f"doi:{doi}"
    return f"title:{title}:{row.get('authors', '').casefold()}:{row.get('date', '')[:4]}"


def merge_discovery_records(
    new_rows: list[dict[str, str]], old_rows: list[dict[str, str]]
) -> list[dict[str, str]]:
    """Preserve decisions and existing PDF associations on refresh."""
    old_by_key = {record_key(row): row for row in old_rows if record_key(row) not in {"title:"}}
    merged: list[dict[str, str]] = []
    seen: set[str] = set()
    used_ids = {row.get("id", "") for row in old_rows if row.get("id")}
    next_id = max([int(x[2:]) for x in used_ids if re.fullmatch(r"JS\d+", x)] or [0]) + 1
    for row in new_rows:
        key = record_key(row)
        old = old_by_key.get(key)
        if old:
            for field in PRESERVED_FIELDS:
                if old.get(field):
                    row[field] = old[field]
            sources = {
                x.strip()
                for x in (row.get("source", "") + ";" + old.get("source", "")).split(";")
                if x.strip()
            }
            row["source"] = "; ".join(sorted(sources))
        else:
            while f"JS{next_id:04d}" in used_ids:
                next_id += 1
            row["id"] = f"JS{next_id:04d}"
            used_ids.add(row["id"])
            next_id += 1
        merged.append(row)
        seen.add(key)
    for old in old_rows:
        key = record_key(old)
        if key in seen:
            continue
        retained = dict(old)
        marker = "Missing on refresh, check manually"
        if marker not in retained.get("retrieval", ""):
            retained["retrieval"] = (
                marker if not retained.get("retrieval") else f"{retained['retrieval']}；{marker}"
            )
        merged.append(retained)
    return sorted(merged, key=lambda r: (r.get("date", ""), r.get("title", ""), r.get("id", "")))


def within_window(row: dict[str, str], start: str, end: str) -> bool:
    value = row.get("date", "")
    if len(value) != 10:
        return True
    try:
        date = parse_date(value)
    except ValueError:
        return True
    return parse_date(start) <= date <= parse_date(end)


def cmd_discover(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    task, paths = require_project(project)
    state = load_json(paths["state"])
    all_items: list[dict[str, Any]] = []
    pages: list[dict[str, str]] = []
    errors: list[str] = []
    if args.fixture_json:
        fixture = load_json(Path(args.fixture_json))
        all_items = list(fixture.get("items") or fixture.get("message", {}).get("items") or [])
        pages.append(
            {"ISSN": "fixture", "page": "1", "items": str(len(all_items)), "status": "Offline data"}
        )
    else:
        for issn in task.get("ISSN") or []:
            try:
                batch, source_pages = fetch_crossref(
                    str(issn), task["start"], task["end"], args.rows, args.mailto or ""
                )
                all_items.extend(batch)
                pages.extend(source_pages)
            except Exception as exc:  # network failures must remain visible
                errors.append(f"Crossref {issn}: {type(exc).__name__}")
    normalized = [
        normalize_crossref(item, task["journal"], f"Crossref:{first_text(item.get('ISSN')) or 'unknown'}")
        for item in all_items
    ]
    records = [r for r in deduplicate(normalized) if within_window(r, task["start"], task["end"])]

    if getattr(args, "selection", False):
        if not args.fixture_json or not records:
            raise ValueError("Supply selected Crossref records with --fixture-json")
        if any(not within_window(r, task["start"], task["end"]) for r in normalized):
            raise ValueError("Selected record outside the date range")
        for item in all_items:
            if not set(item.get("ISSN", [])) & set(task["ISSN"]):
                raise ValueError("Selected record does not match journal ISSN")
    mode = (
        "selection"
        if getattr(args, "selection", False)
        else ("fixture" if args.fixture_json else "window")
    )
    if task.get("mode", mode) != mode:
        raise ValueError("Use a separate project for a different scope")
    task["mode"] = mode
    old_rows = read_csv(paths["screening"]) if paths["screening"].is_file() else []
    if {record_key(r) for r in records} != {record_key(r) for r in old_rows}:
        task["coverage_checked"] = False
    atomic_json(paths["task"], task)
    records = merge_discovery_records(records, old_rows)
    write_csv(paths["inventory"], records)
    write_csv(paths["screening"], records)
    atomic_json(paths["raw"], {"items": all_items, "pages": pages, "errors": errors})
    coverage_status = "partial" if errors or not task.get("coverage_checked") else "checked"
    coverage = [
        "# coverage",
        "",
        f"- journal: {task['journal']}",
        f"- Dates: {task['start']} to {task['end']}",
        f"- ISSN: {', '.join(task.get('ISSN') or [])}",
        f"- Crossref records: {len(all_items)}",
        f"- DOI/title after filtering: {len(records)}",
        f"- coverage_checked: {'yes' if task.get('coverage_checked') else 'no'}",
        f"- Coverage: {coverage_status}",
        "",
        "## Source pages",
        "",
    ]
    coverage.extend(f"- {p['ISSN']} page {p['page']}, {p['items']} records, {p['status']}" for p in pages)
    coverage.extend(["", "## source_errors", ""])
    coverage.extend([f"- {x}" for x in errors] or ["- None"])
    coverage.extend(
        [
            "",
            "## Manual checks",
            "",
            "- Compare article types and omissions with the publisher archive.",
            "- Check missing abstracts with PubMed, Europe PMC or the publisher.",
            "- Record the scope and result using confirm-coverage.",
        ]
    )
    paths["coverage"].write_text("\n".join(coverage) + "\n", encoding="utf-8")
    if state.get("phase") not in {"waiting_for_pdf", "reviewing", "complete"}:
        state["phase"] = "screening"
        state["status"] = "Ready for screening"
    state.update(
        {
            "updated": now_iso(),
            "source_errors": errors
            + [e for e in state.get("source_errors", []) if e.startswith("Europe PMC:")],
            "counts": {
                **state.get("counts", {}),
                "Crossref records": len(all_items),
                "unique": len(records),
            },
        }
    )
    atomic_json(paths["state"], state)
    print(
        json.dumps(
            {"records": len(records), "source_errors": errors, "decisions": str(paths["screening"])},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if records or not errors else 2


def fetch_europe_pmc(doi: str) -> dict[str, Any] | None:
    params = {
        "query": f"DOI:{normalize_doi(doi)}",
        "format": "json",
        "resultType": "core",
        "pageSize": "1",
    }
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(params)
    request = urllib.request.Request(url, headers={"User-Agent": "medchem-journal-seminar/0.2"})
    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise
    results = (payload.get("resultList") or {}).get("result") or []
    if not results:
        return None
    result = results[0]
    if normalize_doi(str(result.get("doi") or "")) != normalize_doi(doi):
        return None
    return result


def cmd_enrich_abstracts(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    _, paths = require_project(project)
    rows = read_csv(paths["screening"])
    enriched = 0
    not_found = 0
    errors: list[str] = []
    attempted = 0
    refreshed = set()
    for row in rows:
        if row.get("abstract") and row.get("PMID"):
            continue
        doi = row.get("DOI", "")
        if not doi:
            continue
        if args.max_records and attempted >= args.max_records:
            break
        attempted += 1
        try:
            result = fetch_europe_pmc(doi)
            if not result:
                not_found += 1
                continue
            if normalize_doi(result.get("doi", "")) != normalize_doi(doi):
                raise ValueError("DOI mismatch")
            refreshed.add(f"Europe PMC: {row['id']} {doi}:")
            changed = False
            abstract = strip_markup(str(result.get("abstractText") or ""))
            pmid = str(result.get("pmid") or "")
            if abstract and not row.get("abstract"):
                row["abstract"] = abstract
                changed = True
            if pmid and not row.get("PMID"):
                row["PMID"] = pmid
                changed = True
            if changed:
                sources = {
                    x.strip() for x in (row.get("source", "") + ";Europe PMC").split(";") if x.strip()
                }
                row["source"] = "; ".join(sorted(sources))
                enriched += 1
        except Exception as exc:
            errors.append(f"{row.get('id')} {doi}: {type(exc).__name__}: {exc}")
        time.sleep(args.delay)
    write_csv(paths["screening"], rows)
    state = load_json(paths["state"])
    previous = state.get("source_errors", [])
    resolved = [x for x in previous if x.startswith(tuple(refreshed))]
    state["resolved_errors"] = state.get("resolved_errors", []) + resolved
    all_errors = list(
        dict.fromkeys([x for x in previous if x not in resolved] + [f"Europe PMC: {x}" for x in errors])
    )
    state.update(
        {
            "updated": now_iso(),
            "source_errors": all_errors,
            "counts": {
                **state.get("counts", {}),
                "Europe PMC attempts": attempted,
                "enriched": enriched,
                "Europe PMC unmatched": not_found,
            },
        }
    )
    atomic_json(paths["state"], state)
    print(
        json.dumps(
            {
                "attempted": attempted,
                "enriched": enriched,
                "unmatched": not_found,
                "source_errors": errors,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0 if not errors else 1


def cmd_confirm_coverage(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    task, paths = require_project(project)
    note = (args.note or "").strip()
    if task.get("mode") in {"fixture", "selection"}:
        raise ValueError("Only a journal window can be checked for coverage")
    if len(note) < 10:
        raise ValueError("Specify publisher pages, issues and results")
    task["coverage_checked"] = True
    task["coverage_note"] = note
    task["coverage_time"] = now_iso()
    atomic_json(paths["task"], task)
    state = load_json(paths["state"])
    state.update({"updated": now_iso(), "status": "Coverage checked"})
    atomic_json(paths["state"], state)
    print(json.dumps({"status": "Coverage noted", "note": note}, ensure_ascii=False, indent=2))
    return 0


def cmd_download_direct(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    _, paths = require_project(project)
    rows = read_csv(paths["screening"])
    downloaded = 0
    errors: list[str] = []
    targets = {"Red", "Yellow"}
    for row in rows:
        if row.get("priority") not in targets:
            continue
        if row.get("pdf_status") in {"Open", "Licensed", "Local", "Zotero"}:
            continue
        url = (row.get("pdf_url") or "").strip()
        if not url:
            continue
        record = row.get("id") or "unknown record"
        try:
            parts = urllib.parse.urlsplit(url)
            if parts.scheme != "https" or parts.username or parts.password:
                raise ValueError("Only verified public HTTPS links are supported")
            request = urllib.request.Request(url, headers={"User-Agent": "medchem-journal-seminar/0.2"})
            with urllib.request.urlopen(request, timeout=args.timeout) as response:
                content_type = str(response.headers.get("Content-Type") or "").lower()
                data = response.read(args.max_bytes + 1)
            if len(data) > args.max_bytes:
                errors.append(f"{record}: PDF too large")
                continue
            if not data.startswith(b"%PDF-"):
                errors.append(f"{record}: No PDF (Content-Type={content_type or 'unknown'})")
                continue
            stem = safe_name(row.get("DOI") or row.get("title") or record)
            out = paths["pdf_dir"] / f"{stem}.pdf"
            with out.open("xb") as stream:
                stream.write(data)
            row["pdf_status"] = "Open"
            row["pdf_file"] = out.relative_to(project).as_posix()
            row["review_status"] = "not_started"
            downloaded += 1
        except urllib.error.HTTPError as exc:
            if exc.code == 401:
                row["pdf_status"] = "Login"
            elif exc.code in {402, 403}:
                row["pdf_status"] = "Paywall"
            elif exc.code == 404:
                row["pdf_status"] = "Unavailable"
            else:
                errors.append(f"{record}: HTTP {exc.code}")
        except Exception as exc:
            errors.append(f"{record}: {type(exc).__name__}: {exc}")
    write_csv(paths["screening"], rows)
    state = load_json(paths["state"])
    state.update(
        {
            "updated": now_iso(),
            "counts": {**state.get("counts", {}), "downloads": downloaded},
            "download_errors": errors,
        }
    )
    atomic_json(paths["state"], state)
    print(json.dumps({"downloads": downloaded, "error": errors}, ensure_ascii=False, indent=2))
    return 0 if not errors else 1


def md_cell(value: str, limit: int = 220) -> str:
    value = re.sub(r"\s+", " ", value or "").replace("|", "\\|").strip()
    return value if len(value) <= limit else value[: limit - 1] + "…"


def phase1_errors(rows: list[dict[str, str]], inventory=None) -> list[str]:
    errors = []
    if inventory is not None:

        def identities(data):
            return sorted((r.get("id"), r.get("DOI"), r.get("title")) for r in data)

        if not inventory.is_file() or identities(read_csv(inventory)) != identities(rows):
            errors.append("Inventory and screening records differ. Check row count, id, DOI and title.")
    if not rows:
        errors.append("Empty screening table. Check discovery and scope.")
    for row in rows:
        record = row.get("id") or "unknown record"
        decision = row.get("decision", "").strip()
        priority = row.get("priority", "").strip()
        reason = row.get("reason", "").strip()
        pdf_status = row.get("pdf_status", "").strip()
        if decision not in DECISIONS:
            errors.append(f"{record} invalid decision: {decision or 'empty'}")
        if priority not in PRIORITIES:
            errors.append(f"{record} invalid priority: {priority or 'empty'}")
        if not reason:
            errors.append(f"{record} missing reason")
        if pdf_status not in PDF_STATUSES:
            errors.append(f"{record} invalid pdf_status: {pdf_status or 'empty'}")
        allowed = {
            "Include": {"Red", "Yellow"},
            "Uncertain": {"Yellow"},
            "Insufficient": {"Yellow"},
            "Exclude": {"Green"},
        }
        if priority not in allowed.get(decision, set()):
            errors.append(f"{record} invalid priority for {decision}")
        if decision != row.get("decision") or priority != row.get("priority"):
            errors.append(f"{record} remove surrounding whitespace")
    return errors


def valid_pdf_file(path: Path) -> tuple[bool, str]:
    if not path.is_file():
        return False, "Missing file"
    size = path.stat().st_size
    if size < 1024:
        return False, f"PDF too small ({size} bytes)"
    with path.open("rb") as stream:
        head = stream.read(5)
        stream.seek(max(size - 2048, 0))
        tail = stream.read()
    if head != b"%PDF-":
        return False, "Invalid PDF signature"
    if b"%%EOF" not in tail:
        return False, "No PDF end marker"
    return True, ""


def article_report_errors(row: dict[str, str], report: Path) -> list[str]:
    record = row.get("id") or "unknown record"
    if not report.is_file():
        return [f"{record} missing review"]
    text = report.read_text(encoding="utf-8-sig", errors="replace")
    errors: list[str] = []
    if len(re.sub(r"\s+", "", text)) < 800:
        errors.append(f"{record} review too short")
    required_headings = [
        "Scope",
        "Research question",
        "Evidence sequence",
        "Methods and controls",
        "Findings",
        "Discussion",
        "Evidence index",
    ]
    for heading in required_headings:
        if not re.search(r"^##\s+" + re.escape(heading), text, re.MULTILINE):
            errors.append(f"{record} missing section: {heading}")
    for layer in ("Observation", "Authors claim", "Assessment"):
        if layer not in text:
            errors.append(f"{record} missing evidence type: {layer}")
    checked = re.search(r"Checked:[ \t]*([^\n]+)", text)
    missing = re.search(r"Missing:[ \t]*([^\n]+)", text)
    placeholders = {"", "—", "-", "无", "TODO", "unresolved"}
    if not checked or checked.group(1).strip() in placeholders:
        errors.append(f"{record} describe what was read")
    if not missing or missing.group(1).strip() in placeholders:
        errors.append(f"{record} describe missing material or state none")
    doi = normalize_doi(row.get("DOI", ""))
    if doi and doi not in text.casefold():
        errors.append(f"{record} missing article DOI")
    locator_count = 0
    for line in text.splitlines():
        if not line.lstrip().startswith("|"):
            continue
        parts = [part.strip() for part in line.strip().strip("|").split("|")]
        if len(parts) < 3 or parts[0] in {"Claim", "---", ""} or set(parts[0]) == {"-"}:
            continue
        locator = parts[-1]
        if re.search(
            r"\d|图|表|页|章节|方法|Fig(?:ure)?|Table|Results|Discussion|Methods", locator, re.IGNORECASE
        ):
            locator_count += 1
    if locator_count < 3:
        errors.append(f"{record} Include at least three evidence locations")
    return errors


def fulltext_errors(project: Path, rows: list[dict[str, str]], claim_complete: bool = False) -> list[str]:
    problems: list[str] = []
    for row in rows:
        record = row.get("id") or "unknown record"
        status = row.get("review_status", "")
        if status not in FULLTEXT_STATUSES:
            problems.append(f"{record} invalid review_status: {status or 'empty'}")
            continue
        pdf_value = row.get("pdf_file", "")
        report_value = row.get("review_file", "")
        pdf_path = project / pdf_value if pdf_value else Path()
        report_path = project / report_value if report_value else Path()
        if any(
            value and (Path(value).is_absolute() or not path.resolve().is_relative_to(project.resolve()))
            for value, path in [(pdf_value, pdf_path), (report_value, report_path)]
        ):
            problems.append(f"{record} paths must be local to the project")
            continue
        pdf_exists = bool(pdf_value) and pdf_path.is_file()
        report_exists = bool(report_value) and report_path.is_file()
        if status == "reviewed":
            if not pdf_exists:
                problems.append(f"{record} reviewed without PDF")
            else:
                valid, reason = valid_pdf_file(pdf_path)
                if not valid:
                    problems.append(f"{record} invalid PDF: {reason}")
                matched, score = best_pdf_match(row, [pdf_path])
                if matched is None or score < 0.72:
                    problems.append(f"{record} Verify PDF identity and use DOI filename")
            if not report_exists:
                problems.append(f"{record} missing review")
            else:
                problems.extend(article_report_errors(row, report_path))
        if report_exists and not pdf_exists:
            problems.append(f"{record} report without PDF")
    if claim_complete:
        if any(r.get("decision") in {"Uncertain", "Insufficient"} for r in rows):
            problems.append("Resolve pending screening decisions before claiming completion")
        for row in rows:
            if row.get("decision") == "Include" and row.get("review_status") != "reviewed":
                problems.append(f"{row.get('id')} Included with incomplete review")
    return problems


def write_final_status(project: Path, status: str, problems: list[str] | None = None) -> None:
    if status not in FINAL_STATUSES:
        raise ValueError(f"invalidstatus: {status}")
    task, paths = require_project(project)
    rows = read_csv(paths["screening"]) if paths["screening"].is_file() else []
    included = [row for row in rows if row.get("decision") == "Include"]
    missing_pdf = [
        row.get("id", "")
        for row in included
        if not row.get("pdf_file") or not (project / row["pdf_file"]).is_file()
    ]
    incomplete = [row.get("id", "") for row in included if row.get("review_status") != "reviewed"]
    state = load_json(paths["state"]) if paths["state"].is_file() else {}
    binaries = ["seminar.docx", "seminar.pptx", "records.xlsx"]
    lines = [
        "# status",
        "",
        f"- status: {status}",
        f"- Scope: {task.get('mode', 'window')}",
        f"- journal: {task.get('journal', '')}",
        f"- Dates: {task.get('start', '')} to {task.get('end', '')}",
        f"- Records: {len(rows)}",
        f"- Include: {len(included)}",
        f"- Missing PDF: {', '.join(missing_pdf) if missing_pdf else 'none'}",
        f"- incomplete review: {', '.join(incomplete) if incomplete else 'none'}",
        f"- source_errors: {'; '.join(state.get('source_errors') or []) if state.get('source_errors') else 'none'}",
        "",
        "## Outputs",
        "",
        f"- Screening report: {'ready' if paths['phase1'].is_file() else 'pending'}",
        f"- Reviews: {len(list(paths['reports'].glob('*.md')))}",
    ]
    lines.extend(
        f"- {name}: {'ready' if (paths['deliverables'] / name).is_file() else 'pending'}"
        for name in binaries
    )
    lines.extend(["", "## Issues", ""])
    lines.extend([f"- {item}" for item in (problems or [])] or ["- None recorded"])
    paths["final"].write_text("\n".join(lines) + "\n", encoding="utf-8")


def report_table(rows: list[dict[str, str]]) -> list[str]:
    lines = [
        "| ID | title | DOI | decision | reason | pdf_status | link |",
        "|---|---|---|---|---|---|---|",
    ]
    for row in rows:
        lines.append(
            "| "
            + " | ".join(
                [
                    md_cell(row.get("id", ""), 30),
                    md_cell(row.get("title", "")),
                    md_cell(row.get("DOI", ""), 80),
                    md_cell(row.get("decision", ""), 30),
                    md_cell(row.get("reason", "")),
                    md_cell(row.get("pdf_status", ""), 40),
                    md_cell(row.get("url", ""), 160),
                ]
            )
            + " |"
        )
    if not rows:
        lines.append("| — | none | — | — | — | — | — |")
    return lines


def cmd_phase1_report(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    task, paths = require_project(project)
    if not paths["screening"].is_file():
        raise FileNotFoundError(f"Missingdecisions: {paths['screening']}")
    rows = read_csv(paths["screening"])
    errors = phase1_errors(rows, paths["inventory"])
    if errors:
        print(json.dumps({"status": "blocked", "issues": errors}, ensure_ascii=False, indent=2))
        return 2
    groups = {priority: [r for r in rows if r.get("priority") == priority] for priority in PRIORITIES}
    source_errors = list((load_json(paths["state"]).get("source_errors") or []))
    coverage_ok = (
        task.get("mode") == "window" and bool(task.get("coverage_checked")) and not source_errors
    )
    current = "screened" if coverage_ok else "partial"
    counts = {
        decision: sum(1 for r in rows if r.get("decision") == decision) for decision in sorted(DECISIONS)
    }
    manual = [
        r
        for r in rows
        if r.get("priority") in {"Red", "Yellow"}
        and r.get("pdf_status") not in {"Open", "Licensed", "Local", "Zotero"}
    ]
    manual_headers = ["id", "title", "DOI", "priority", "reason", "pdf_status", "url", "filename"]
    manual_rows = []
    for r in manual:
        manual_rows.append(
            {
                **r,
                "filename": safe_name((r.get("DOI") or r.get("title") or r.get("id", ""))) + ".pdf",
            }
        )
    write_csv(paths["manual"], manual_rows, manual_headers)
    lines = [
        "# Journal screening",
        "",
        "## Scope",
        "",
        f"- journal: {task['journal']}",
        f"- Dates: {task['start']} to {task['end']}",
        f"- date_basis: {task.get('date_basis', 'online_date')}",
        f"- Scope: {task.get('mode', 'window')}",
        f"- focus: {task.get('focus') or 'unspecified'}",
        f"- Records: {len(rows)}",
        f"- status: {current}",
        "",
        "## Decisions",
        "",
    ]
    lines.extend(f"- {key}: {value}" for key, value in counts.items())
    for heading, priority in [
        ("## 🔴 Red - priority reading", "Red"),
        ("## 🟡 Yellow - inspect", "Yellow"),
        ("## 🟢 Green - exclude", "Green"),
    ]:
        lines.extend(["", heading, "", *report_table(groups[priority])])
    downloaded = [r for r in rows if r.get("pdf_status") in {"Open", "Licensed", "Local", "Zotero"}]
    lines.extend(["", "## Available PDFs", "", *report_table(downloaded)])
    lines.extend(["", "## Manual queue", "", *report_table(manual)])
    lines.extend(["", "## Coverage and gaps", ""])
    lines.extend([f"- {x}" for x in source_errors] or ["- No source failures recorded."])
    if task.get("mode") == "fixture":
        lines.append("- Offline exercise. No claim of journal coverage.")
    elif task.get("mode") == "selection":
        lines.append("- Selected articles only. No claim of journal coverage.")
    elif not task.get("coverage_checked"):
        lines.append("- Publisher coverage remains unverified.")
    lines.extend(
        [
            "",
            "## Review full text",
            "",
            "Place the legally obtained PDFs under 03_PDF/articles/ with DOI-based filenames.",
            "",
            "Match files and verify their identity before reviewing them.",
        ]
    )
    paths["phase1"].write_text("\n".join(lines) + "\n", encoding="utf-8")
    state = load_json(paths["state"])
    if state.get("phase") not in {"reviewing", "complete"}:
        state["phase"] = "waiting_for_pdf"
        state["status"] = current
    state.update(
        {
            "updated": now_iso(),
            "counts": {**state.get("counts", {}), **counts, "Manual queue": len(manual)},
        }
    )
    atomic_json(paths["state"], state)
    final_status = "waiting_for_pdf" if manual else current
    if state.get("phase") == "reviewing":
        final_status = "partial_review"
    write_final_status(project, final_status)
    print(
        json.dumps(
            {"status": current, "report": str(paths["phase1"]), "Manual queue": len(manual)},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def doi_filename_tokens(doi: str) -> set[str]:
    if not doi:
        return set()
    core = normalize_doi(doi)
    return {
        normalize_title(core),
        normalize_title(core.replace("/", "_")),
        normalize_title(core.replace("/", "-")),
    }


def best_pdf_match(row: dict[str, str], files: list[Path]) -> tuple[Path | None, float]:
    candidates: list[tuple[float, Path]] = []
    doi_tokens = doi_filename_tokens(row.get("DOI", ""))
    title = normalize_title(row.get("title", ""))
    for file in files:
        stem = normalize_title(file.stem)
        if stem and stem in doi_tokens:
            candidates.append((1.0, file))
            continue
        if re.match(r"^10[.]\d{4,9}[_-]", file.stem):
            continue
        score = SequenceMatcher(None, title, stem).ratio() if title and stem else 0.0
        if score >= 0.72:
            candidates.append((score, file))
    candidates.sort(reverse=True, key=lambda x: x[0])
    if not candidates:
        return None, 0.0
    if len(candidates) > 1 and candidates[0][0] - candidates[1][0] < 0.08:
        return None, candidates[0][0]
    return candidates[0][1], candidates[0][0]


def cmd_scan_pdfs(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    _, paths = require_project(project)
    rows = read_csv(paths["screening"])
    pdfs = sorted(paths["pdf_dir"].rglob("*.pdf"))
    manifest: list[dict[str, str]] = []
    matched = 0
    matches = [best_pdf_match(row, pdfs) for row in rows]
    from collections import Counter

    counts = Counter(f for f, _ in matches)
    for row, (file, score) in zip(rows, matches):
        if file and counts[file] == 1 and file.resolve().is_relative_to(project):
            relative = file.relative_to(project).as_posix()
            row["pdf_file"] = relative
            if row.get("pdf_status") not in {"Open", "Licensed", "Zotero"}:
                row["pdf_status"] = "Local"
            if row.get("review_status") in {"", "abstract_only"}:
                row["review_status"] = "not_started"
            matched += 1
            manifest.append(
                {
                    "id": row.get("id", ""),
                    "title": row.get("title", ""),
                    "pdf_file": relative,
                    "score": f"{score:.3f}",
                }
            )
    write_csv(paths["screening"], rows)
    write_csv(paths["pdf_manifest"], manifest, ["id", "title", "pdf_file", "score"])
    state = load_json(paths["state"])
    state.update({"phase": "reviewing", "status": "PDFs indexed", "updated": now_iso()})
    atomic_json(paths["state"], state)
    write_final_status(project, "partial_review")
    print(
        json.dumps(
            {"files": len(pdfs), "matched": matched, "unmatched": len(pdfs) - matched},
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


def cmd_prepare_reviews(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    _, paths = require_project(project)
    rows = read_csv(paths["screening"])
    template_path = Path(__file__).resolve().parent.parent / "assets" / "review.md"
    template = template_path.read_text(encoding="utf-8-sig")
    created = 0
    skipped: list[str] = []
    for row in rows:
        if row.get("decision") != "Include":
            continue
        record = row.get("id") or "unknown record"
        pdf_value = row.get("pdf_file", "")
        pdf_path = project / pdf_value if pdf_value else Path()
        if (
            not pdf_value
            or not pdf_path.resolve().is_relative_to(project)
            or Path(pdf_value).is_absolute()
            or not pdf_path.is_file()
        ):
            skipped.append(f"{record}: no PDF")
            continue
        valid, reason = valid_pdf_file(pdf_path)
        if not valid:
            skipped.append(f"{record}: Invalid PDF ({reason})")
            continue
        report_path = paths["reports"] / f"{safe_name(row.get('DOI') or row.get('title') or record)}.md"
        if not report_path.is_file():
            identity = f"{row.get('journal', '')} / {row.get('date', '')[:4]} / {row.get('DOI', '')}"
            content = template.replace("# <title>", f"# {row.get('title') or record}", 1)
            content = content.replace("- Journal, year, DOI:", f"- Journal, year, DOI:{identity}", 1)
            content = content.replace("- PDF:", f"- PDF:{pdf_value}", 1)
            content = content.replace("- Checked:", "- Checked:TODO", 1)
            content = content.replace("- Missing:", "- Missing:TODO", 1)
            report_path.write_text(content, encoding="utf-8")
            created += 1
        row["review_file"] = report_path.relative_to(project).as_posix()
        if row.get("review_status") != "reviewed":
            row["review_status"] = "in_progress"
    write_csv(paths["screening"], rows)
    state = load_json(paths["state"])
    state.update({"phase": "reviewing", "status": "Review drafts prepared", "updated": now_iso()})
    atomic_json(paths["state"], state)
    write_final_status(project, "partial_review", skipped)
    print(json.dumps({"created": created, "skipped": skipped}, ensure_ascii=False, indent=2))
    return 0 if created or not skipped else 2


def cmd_validate(args: argparse.Namespace) -> int:
    project = Path(args.project).resolve()
    _, paths = require_project(project)
    problems: list[str] = []
    if not paths["screening"].is_file():
        problems.append("Missing decisions.csv")
        rows: list[dict[str, str]] = []
    else:
        rows = read_csv(paths["screening"])
        problems.extend(phase1_errors(rows, paths["inventory"]))
    if args.claim_complete:
        task = load_json(paths["task"])
        if task.get("mode") != "selection" and not task.get("coverage_checked"):
            problems.append("Publisher coverage pending")
        problems.extend(load_json(paths["state"]).get("source_errors") or [])
    if args.phase == "2":
        problems.extend(fulltext_errors(project, rows, args.claim_complete))
    result = {
        "result": "passed" if not problems else "failed",
        "issue_count": len(problems),
        "issues": problems,
    }
    if args.phase == "1":
        task = load_json(paths["task"])
        status = "screened" if not problems and task.get("coverage_checked") else "partial"
    else:
        status = "partial_review" if not problems else "blocked"
    write_final_status(project, status, problems)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not problems else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Medicinal chemistry Seminar workflow")
    sub = parser.add_subparsers(dest="command", required=True)

    init = sub.add_parser("init", help="Create or resume a project")
    init.add_argument("--journal", required=True, help="Journal name or alias")
    init.add_argument("--issn", help="Override journal lookup")
    init.add_argument("--start", required=True, help="YYYY-MM-DD")
    init.add_argument("--end", required=True, help="YYYY-MM-DD")
    init.add_argument("--out", required=True, help="Output parent directory")
    init.add_argument("--focus", help="Optional research interests")
    init.set_defaults(func=cmd_init)

    discover = sub.add_parser("discover", help="Retrieve Crossref pages")
    discover.add_argument("--project", required=True, help="Project directory")
    discover.add_argument("--rows", type=int, default=100, choices=range(20, 1001), metavar="20-1000")
    discover.add_argument("--mailto", help="Optional contact sent to Crossref")
    discover.add_argument("--fixture-json", help="Offline Crossref JSON")
    discover.add_argument(
        "--selection", action="store_true", help="Only the supplied records, never a whole issue"
    )
    discover.set_defaults(func=cmd_discover)

    enrich = sub.add_parser("enrich-abstracts", help="Enrich from Europe PMC")
    enrich.add_argument("--project", required=True)
    enrich.add_argument(
        "--max-records", type=int, default=0, help="0 processes all missing abstracts or PMIDs"
    )
    enrich.add_argument("--delay", type=float, default=0.08, help="Delay in seconds")
    enrich.set_defaults(func=cmd_enrich_abstracts)

    coverage = sub.add_parser("confirm-coverage", help="Record publisher cross-check")
    coverage.add_argument("--project", required=True)
    coverage.add_argument("--note", required=True, help="Pages, issues and result")
    coverage.set_defaults(func=cmd_confirm_coverage)

    download = sub.add_parser("download-direct", help="Fetch verified open PDF links")
    download.add_argument("--project", required=True)
    download.add_argument("--timeout", type=int, default=45)
    download.add_argument("--max-bytes", type=int, default=100 * 1024 * 1024)
    download.set_defaults(func=cmd_download_direct)

    report = sub.add_parser("phase1-report", help="Create a priority report")
    report.add_argument("--project", required=True)
    report.set_defaults(func=cmd_phase1_report)

    scan = sub.add_parser("scan-pdfs", help="Match local PDF names")
    scan.add_argument("--project", required=True)
    scan.set_defaults(func=cmd_scan_pdfs)

    prepare = sub.add_parser("prepare-reviews", help="Draft review files")
    prepare.add_argument("--project", required=True)
    prepare.set_defaults(func=cmd_prepare_reviews)

    validate = sub.add_parser("validate", help="Validate workflow")
    validate.add_argument("--project", required=True)
    validate.add_argument("--phase", choices=["1", "2"], default="1")
    validate.add_argument("--claim-complete", action="store_true", help="Require all included reviews")
    validate.set_defaults(func=cmd_validate)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args))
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
