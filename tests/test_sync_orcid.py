from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from sync_orcid import (
    ISSUE_TITLE,
    OrcidFeedError,
    compare,
    load_bib_records,
    parse_orcid_works,
    render_report,
    sync_issue,
)


def summary(put_code: int, title: str, work_type: str, year: str = "2024", dois=()) -> dict:
    return {
        "put-code": put_code,
        "title": {"title": {"value": title}},
        "type": work_type,
        "publication-date": {"year": {"value": year}},
        "external-ids": {
            "external-id": [
                {"external-id-type": "doi", "external-id-value": doi} for doi in dois
            ]
        },
        "url": None,
    }


def feed(*groups: list[dict]) -> dict:
    return {"group": [{"work-summary": list(group)} for group in groups]}


def record(record_id: str, title: str, entrytype: str = "article", doi: str = "") -> dict:
    result = {"ID": record_id, "ENTRYTYPE": entrytype, "title": title, "year": "2024"}
    if doi:
        result["doi"] = doi
    return result


@pytest.mark.parametrize("data", [{}, {"group": []}, None])
def test_empty_orcid_feed_is_rejected(data) -> None:
    with pytest.raises(OrcidFeedError):
        parse_orcid_works(data)


def test_doi_match_ignores_case_and_resolver_prefix() -> None:
    works = parse_orcid_works(feed([
        summary(1, "Completely different title on ORCID", "journal-article",
                dois=["https://doi.org/10.1016/j.example.2024.1"]),
    ]))
    records = [record("A2024", "Bib title", doi="10.1016/J.EXAMPLE.2024.1")]

    assert compare(records, works, {}) == ([], [])


def test_title_fallback_handles_braces_ligatures_and_any_source_title() -> None:
    works = parse_orcid_works(feed(
        [
            summary(1, "Some other source title", "conference-paper"),
            summary(2, "Which factors aﬀect the scientiﬁc impact : a study", "conference-paper"),
        ],
    ))
    records = [record("B2024", "Which factors affect the {Scientific} impact: A study",
                      "inproceedings")]

    assert compare(records, works, {}) == ([], [])


def test_reports_unmatched_works_in_both_directions() -> None:
    works = parse_orcid_works(feed(
        [summary(1, "Only on ORCID", "journal-article", "2025", dois=["10.1/orcid"])],
    ))
    records = [record("OnlyBib2024", "Only in the bibliography", doi="10.1/bib")]

    missing_in_bib, missing_on_orcid = compare(records, works, {})
    report = render_report(missing_in_bib, missing_on_orcid)

    assert [work["title"] for work in missing_in_bib] == ["Only on ORCID"]
    assert [rec["ID"] for rec in missing_on_orcid] == ["OnlyBib2024"]
    assert "## On ORCID, missing in references.bib (1)" in report
    assert "[Only on ORCID](https://doi.org/10.1/orcid)" in report
    assert "put-code `1`" in report
    assert "## In references.bib, missing on ORCID (1)" in report
    assert "`OnlyBib2024`" in report


def test_scope_is_limited_to_articles_and_conference_papers() -> None:
    works = parse_orcid_works(feed(
        [summary(1, "A preprint", "preprint")],
        [summary(2, "Teaching material", "other")],
    ))
    records = [
        record("Thesis2019", "A dissertation", "phdthesis"),
        record("Dataset2025", "A dataset", "misc"),
    ]

    assert compare(records, works, {}) == ([], [])


def test_in_scope_items_match_out_of_scope_items_on_the_other_side() -> None:
    works = parse_orcid_works(feed(
        [summary(1, "Article listed as other on ORCID", "other")],
        [summary(2, "Paper kept as misc in the bibliography", "journal-article")],
    ))
    records = [
        record("Article2024", "Article listed as other on ORCID"),
        record("Misc2024", "Paper kept as misc in the bibliography", "misc"),
    ]

    assert compare(records, works, {}) == ([], [])


def test_ignore_lists_accept_bib_ids_put_codes_and_dois() -> None:
    works = parse_orcid_works(feed(
        [summary(11, "Ignored by put-code", "journal-article")],
        [summary(12, "Ignored by DOI", "conference-paper", dois=["10.1/ignored"])],
    ))
    records = [record("Ignored2024", "Ignored bib record")]
    config = {
        "ignore_bib": [{"id": "Ignored2024", "reason": "test"}],
        "ignore_orcid": [{"id": "11"}, {"id": "https://doi.org/10.1/IGNORED"}],
    }

    assert compare(records, works, config) == ([], [])


def test_bib_records_are_loaded_with_bibliography_io(tmp_path: Path) -> None:
    bib = tmp_path / "references.bib"
    bib.write_text(
        "@article{Loaded2024,\n"
        "  title = {A loaded article},\n"
        "  year = {2024},\n"
        "  doi = {10.1/loaded},\n"
        "}\n",
        encoding="utf-8",
    )
    works = parse_orcid_works(feed([summary(1, "Unrelated", "other")]))

    _, missing_on_orcid = compare(load_bib_records(bib), works, {})

    assert [rec["ID"] for rec in missing_on_orcid] == ["Loaded2024"]


class FakeIssue:
    def __init__(self, state: str, body: str, title: str = ISSUE_TITLE) -> None:
        self.title = title
        self.state = state
        self.body = body
        self.pull_request = None
        self.edits: list[dict] = []
        self.comments: list[str] = []

    def edit(self, **kwargs) -> None:
        self.edits.append(kwargs)

    def create_comment(self, body: str) -> None:
        self.comments.append(body)


class FakeRepo:
    def __init__(self, *issues: FakeIssue) -> None:
        self.issues = list(issues)
        self.created: list[dict] = []

    def get_issues(self, state: str):
        return [issue for issue in self.issues if issue.state == state]

    def create_issue(self, **kwargs) -> None:
        self.created.append(kwargs)


def test_issue_is_created_when_mismatches_appear() -> None:
    repo = FakeRepo(FakeIssue("open", "x", title="Unrelated issue"))

    assert sync_issue(repo, "report\n") == "created"
    assert repo.created[0]["title"] == ISSUE_TITLE
    assert repo.created[0]["body"] == "report\n"


def test_issue_is_not_edited_when_report_is_unchanged() -> None:
    issue = FakeIssue("open", "report")

    assert sync_issue(FakeRepo(issue), "report\n") == "unchanged"
    assert issue.edits == []


def test_issue_is_updated_or_reopened_when_report_changes() -> None:
    open_issue = FakeIssue("open", "old report")
    closed_issue = FakeIssue("closed", "report")

    assert sync_issue(FakeRepo(open_issue), "new report\n") == "updated"
    assert open_issue.edits == [{"body": "new report\n", "state": "open"}]
    assert sync_issue(FakeRepo(closed_issue), "report\n") == "updated"
    assert closed_issue.edits == [{"body": "report\n", "state": "open"}]


def test_issue_is_closed_when_no_mismatches_remain() -> None:
    issue = FakeIssue("open", "report")

    assert sync_issue(FakeRepo(issue), None) == "closed"
    assert issue.comments
    assert issue.edits == [{"state": "closed"}]
    assert sync_issue(FakeRepo(), None) == "unchanged"
