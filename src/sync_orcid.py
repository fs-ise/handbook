#!/usr/bin/env python3
"""
Compare the works on ORCID with data/references.bib and report mismatches.

- Fetches the public works of ORCID_ID (read-only public API)
- Compares journal articles and conference papers in both directions
  (normalized DOI first, then fuzzy title match against all works on the other side)
- Accepted differences are listed in data/orcid_sync.yaml
- Maintains one rolling GitHub issue (created/reopened, updated only when the
  mismatch list changes, closed when nothing is left); never edits references.bib
- With --dry-run, or without GITHUB_TOKEN and GITHUB_REPOSITORY, only prints the report

Requirements:
    python -m pip install -e ".[bibliography]" PyGithub
"""

from __future__ import annotations

import argparse
import json
import os
import re
import unicodedata
import urllib.request
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import yaml

ORCID_ID = "0000-0003-3926-7717"
ORCID_WORKS_URL = f"https://pub.orcid.org/v3.0/{ORCID_ID}/works"
USER_AGENT = "fs-ise-handbook-orcid-sync/1.0"
REFERENCES_PATH = Path("data/references.bib")
CONFIG_PATH = Path("data/orcid_sync.yaml")

BIB_TYPES = {"article", "inproceedings"}
ORCID_TYPES = {"journal-article", "conference-paper"}
TITLE_THRESHOLD = 0.9

ISSUE_TITLE = "ORCID sync: works missing in references.bib or on ORCID"
ASSIGNEE = "geritwagner"


class OrcidFeedError(RuntimeError):
    """Raised when the ORCID response cannot be trusted; the issue stays unchanged."""


def fetch_orcid_works() -> dict[str, Any]:
    request = urllib.request.Request(
        ORCID_WORKS_URL,
        headers={"Accept": "application/json", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def normalize_doi(value: Any) -> str:
    doi = str(value or "").strip().lower()
    return re.sub(r"^(https?://(dx\.)?doi\.org/|doi:\s*)", "", doi)


def normalize_title(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).casefold()
    return " ".join(re.findall(r"[a-z0-9]+", text))


def titles_match(left: Any, right: Any) -> bool:
    a, b = normalize_title(left), normalize_title(right)
    return bool(a and b) and SequenceMatcher(None, a, b).ratio() >= TITLE_THRESHOLD


def parse_orcid_works(data: Any) -> list[dict[str, Any]]:
    """Return one work per ORCID group (ORCID groups duplicates from several sources)."""
    groups = data.get("group") if isinstance(data, dict) else None
    if not groups:
        raise OrcidFeedError("ORCID returned no works")
    works = []
    for group in groups:
        summaries = group.get("work-summary") or []
        if not summaries:
            continue
        external_ids = [
            ext
            for summary in summaries
            for ext in (summary.get("external-ids") or {}).get("external-id") or []
        ]
        preferred = summaries[0]
        works.append({
            "put_codes": [str(summary.get("put-code")) for summary in summaries],
            "title": ((preferred.get("title") or {}).get("title") or {}).get("value", ""),
            "titles": [
                ((summary.get("title") or {}).get("title") or {}).get("value", "")
                for summary in summaries
            ],
            "types": {summary.get("type", "") for summary in summaries},
            "year": ((preferred.get("publication-date") or {}).get("year") or {}).get("value", ""),
            "dois": sorted({
                normalize_doi(ext.get("external-id-value"))
                for ext in external_ids
                if ext.get("external-id-type") == "doi" and ext.get("external-id-value")
            }),
            "url": (preferred.get("url") or {}).get("value", ""),
        })
    return works


def load_bib_records(path: Path = REFERENCES_PATH) -> list[dict[str, Any]]:
    from bibliography_io import load_primary

    return list(load_primary(path, format="bib").values())


def load_config(path: Path = CONFIG_PATH) -> dict[str, Any]:
    if not path.exists():
        return {}
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def matches(record: dict[str, Any], work: dict[str, Any]) -> bool:
    doi = normalize_doi(record.get("doi"))
    if doi and doi in work["dois"]:
        return True
    return any(titles_match(record.get("title"), title) for title in work["titles"])


def compare(
    records: list[dict[str, Any]], works: list[dict[str, Any]], config: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Return (ORCID works missing in references.bib, records missing on ORCID)."""
    ignore_bib = {str(entry["id"]) for entry in config.get("ignore_bib") or []}
    ignore_orcid = {normalize_doi(entry["id"]) for entry in config.get("ignore_orcid") or []}

    missing_in_bib = [
        work for work in works
        if work["types"] & ORCID_TYPES
        and not ignore_orcid & set(work["put_codes"] + work["dois"])
        and not any(matches(record, work) for record in records)
    ]
    missing_on_orcid = [
        record for record in records
        if str(record.get("ENTRYTYPE", "")).lower() in BIB_TYPES
        and str(record.get("ID")) not in ignore_bib
        and not any(matches(record, work) for work in works)
    ]
    missing_in_bib.sort(key=lambda work: (-int(work["year"] or 0), normalize_title(work["title"])))
    missing_on_orcid.sort(key=lambda record: (-int(record.get("year") or 0), str(record.get("ID"))))
    return missing_in_bib, missing_on_orcid


def _link(title: str, url: str) -> str:
    return f"[{title}]({url})" if url else title


def render_report(
    missing_in_bib: list[dict[str, Any]], missing_on_orcid: list[dict[str, Any]],
) -> str:
    lines = [
        f"This issue is maintained by `src/sync_orcid.py` (weekly workflow `sync_orcid.yml`). "
        f"It compares journal articles and conference papers on "
        f"[ORCID](https://orcid.org/{ORCID_ID}) with `data/references.bib`.",
        "",
        "Resolve an entry by adding the work on ORCID or to `data/references.bib` "
        "(then run `python src/update_papers.py`), or record it as an accepted difference "
        "in `data/orcid_sync.yaml`. This issue is closed automatically once no mismatches remain.",
        "",
        f"## On ORCID, missing in references.bib ({len(missing_in_bib)})",
        "",
    ]
    for work in missing_in_bib:
        url = f"https://doi.org/{work['dois'][0]}" if work["dois"] else work["url"]
        work_type = ", ".join(sorted(work["types"]))
        lines.append(
            f"- {work['year'] or 'n.d.'} · {_link(work['title'], url)} "
            f"({work_type}; put-code `{work['put_codes'][0]}`)"
        )
    if not missing_in_bib:
        lines.append("_None._")
    lines += ["", f"## In references.bib, missing on ORCID ({len(missing_on_orcid)})", ""]
    for record in missing_on_orcid:
        title = re.sub(r"[{}]", "", str(record.get("title", "")))
        doi = normalize_doi(record.get("doi"))
        url = f"https://doi.org/{doi}" if doi else str(record.get("url") or "")
        lines.append(
            f"- {record.get('year') or 'n.d.'} · {_link(title, url)} "
            f"(`{record.get('ID')}`, {record.get('ENTRYTYPE')})"
        )
    if not missing_on_orcid:
        lines.append("_None._")
    return "\n".join(lines) + "\n"


def find_issue(repo: Any) -> Any:
    for state in ("open", "closed"):
        for issue in repo.get_issues(state=state):
            if issue.pull_request is None and issue.title.strip() == ISSUE_TITLE:
                return issue
    return None


def sync_issue(repo: Any, body: str | None) -> str:
    """Create, update, reopen or close the rolling issue; body None means no mismatches."""
    issue = find_issue(repo)
    if body is None:
        if issue is not None and issue.state == "open":
            issue.create_comment("ORCID and `data/references.bib` match again. Closing.")
            issue.edit(state="closed")
            return "closed"
        return "unchanged"
    if issue is None:
        repo.create_issue(title=ISSUE_TITLE, body=body, assignees=[ASSIGNEE])
        return "created"
    if issue.state != "open" or (issue.body or "").strip() != body.strip():
        issue.edit(body=body, state="open")
        return "updated"
    return "unchanged"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Compare ORCID works with data/references.bib.")
    parser.add_argument(
        "--dry-run", action="store_true", help="print the report without updating the GitHub issue",
    )
    args = parser.parse_args(argv)

    works = parse_orcid_works(fetch_orcid_works())
    missing_in_bib, missing_on_orcid = compare(load_bib_records(), works, load_config())
    body = render_report(missing_in_bib, missing_on_orcid) if missing_in_bib or missing_on_orcid else None
    print(body or "No mismatches between ORCID and data/references.bib.")

    token = os.environ.get("GITHUB_TOKEN")
    repo_full = os.environ.get("GITHUB_REPOSITORY")
    if args.dry_run or not (token and repo_full):
        print("GitHub issue not updated (dry run or missing GITHUB_TOKEN/GITHUB_REPOSITORY).")
        return

    from github import Github

    print(f"Issue {sync_issue(Github(token).get_repo(repo_full), body)}.")


if __name__ == "__main__":
    main()
