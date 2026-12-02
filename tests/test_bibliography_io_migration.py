import csv
import sys
from pathlib import Path

import pytest
from bibliography_io import (
    DuplicateRecordIDError,
    load_primary,
    update,
)


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import update_papers
import update_talks
from update_papers import build_clean_references
from update_talks import load_talks_from_bib


def test_bibliography_io_loads_talk_records() -> None:
    talks = load_talks_from_bib(ROOT / "data/talks.bib")
    talk_record = next(
        talk for talk in talks if talk["id"] == "wagner_automation_ai_data_2025"
    )

    assert talks
    assert talk_record["title"] == (
        "Automation, AI and Data in the Conduct of Literature Reviews"
    )


def test_talk_place_export_uses_raw_bibtex_records(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "talks.bib"
    output = tmp_path / "talk_places.csv"
    source.write_text(
        "@misc{sample_talk,\n"
        "  title = {Sample Talk},\n"
        "  venue = {Research Seminar},\n"
        "  location = {Bamberg},\n"
        "  date = {2026-11-23},\n"
        "  latitude = {49.8917},\n"
        "  longitude = {10.8864},\n"
        "}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(update_talks, "BIB_PATH", source)
    monkeypatch.setattr(update_talks, "CSV_PATH", output)

    update_talks.create_places_csv()

    with output.open(newline="", encoding="utf-8") as csv_file:
        rows = list(csv.DictReader(csv_file))
    assert rows == [
        {
            "id": "sample_talk",
            "title": "Sample Talk",
            "venue": "Research Seminar",
            "location": "Bamberg",
            "date": "2026-11-23",
            "latitude": "49.8917",
            "longitude": "10.8864",
        }
    ]


def test_talk_generator_smoke_uses_bibliography_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "talks.bib"
    output = tmp_path / "talk-pages"
    source.write_text(
        "@misc{sample_talk,\n"
        "  title = {Sample Talk},\n"
        "  venue = {Research Seminar},\n"
        "  date = {2026-11-23},\n"
        "  url = {sample_talk/slides.html},\n"
        "}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(update_talks, "BIB_PATH", source)
    monkeypatch.setattr(update_talks, "OUTPUT_DIR", output)

    update_talks.main()

    page = output / "sample_talk.qmd"
    assert page.is_file()
    assert "Sample Talk" in page.read_text(encoding="utf-8")


def test_bibliography_io_preserves_annotated_orcid_field() -> None:
    records = load_primary(ROOT / "data/references.bib", format="bib")
    record = records["CastonguayWagnerMotulskyEtAl2023"]

    assert record["ID"] == "CastonguayWagnerMotulskyEtAl2023"
    assert "author+an:orcid" in record
    assert "0000-0002-7102-9893" in record["author+an:orcid"]


def test_paper_loaders_preserve_and_clean_records_as_expected() -> None:
    records = load_primary(ROOT / "data/references.bib", format="bib")
    clean = build_clean_references(ROOT / "data/references.bib")
    record = records["CastonguayWagnerMotulskyEtAl2023"]

    assert record["ID"] == "CastonguayWagnerMotulskyEtAl2023"
    assert "author+an:orcid" in record
    assert "CastonguayWagnerMotulskyEtAl2023" in clean
    assert "author+an:orcid" not in clean["CastonguayWagnerMotulskyEtAl2023"]


def test_paper_generator_smoke_uses_bibliography_io(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "references.bib"
    research_output = tmp_path / "research-papers"
    teaching_output = tmp_path / "teaching-papers"
    source.write_text(
        "@article{example2026,\n"
        "  author = {Example, Ada},\n"
        "  title = {A Testable Example},\n"
        "  journal = {Journal of Tests},\n"
        "  year = {2026},\n"
        "  abstract = {A short abstract.},\n"
        "}\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(update_papers, "ASSETS_REFERENCES", source)
    monkeypatch.setattr(update_papers, "OUTPUT_DIR_RESEARCH", research_output)
    monkeypatch.setattr(update_papers, "OUTPUT_DIR_TEACHING", teaching_output)

    update_papers.main()

    page = research_output / "example2026.qmd"
    assert page.is_file()
    assert "A Testable Example" in page.read_text(encoding="utf-8")


def test_load_primary_returns_empty_mapping_for_missing_file(tmp_path: Path) -> None:
    assert load_primary(tmp_path / "missing.bib", format="bib") == {}


def test_load_primary_rejects_duplicate_ids(tmp_path: Path) -> None:
    duplicate_path = tmp_path / "duplicate.bib"
    duplicate_path.write_text(
        "@article{duplicate, title = {One}}\n"
        "@article{duplicate, title = {Two}}\n",
        encoding="utf-8",
    )
    with pytest.raises(DuplicateRecordIDError, match="Duplicate record ID"):
        load_primary(duplicate_path, format="bib")


def test_update_roundtrip_preserves_annotated_orcid_and_other_records(
    tmp_path: Path,
) -> None:
    bib_path = tmp_path / "records.bib"
    untouched = "@misc{untouched,\n  title = {Leave unchanged},\n}\n"
    bib_path.write_text(
        "@article{changed,\n"
        "  title = {A title},\n"
        "  author+an:orcid = {0000-0002-1234-5678},\n"
        "  note = {Keep this field},\n"
        "}\n\n"
        + untouched,
        encoding="utf-8",
    )

    records = load_primary(bib_path, format="bib")
    records["changed"]["year"] = "2026"
    update(bib_path, {"changed": records["changed"]})

    result = bib_path.read_text(encoding="utf-8")
    reloaded = load_primary(bib_path, format="bib")
    assert "author+an:orcid" in result
    assert untouched in result
    assert reloaded["changed"]["author+an:orcid"] == "0000-0002-1234-5678"
    assert reloaded["changed"]["year"] == "2026"
