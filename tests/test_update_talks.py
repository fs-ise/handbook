import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from update_talks import build_qmd, choose_slug, unique_slugs


def talk(
    slides_url: str | None,
    *,
    talk_id: str = "sample_talk",
    page_slug: str | None = None,
) -> dict:
    result = {
        "id": talk_id,
        "title": "Sample Talk",
        "date": "2025-11-29",
        "slides_url": slides_url,
    }
    if page_slug:
        result["page_slug"] = page_slug
    return result


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://example.org/talk-slug/slides.html", "talk_slug"),
        ("http://example.org/another-talk/slides.html", "another_talk"),
        (
            "https://example.org/talks/talk-slug/slides.html?download=1#slide=2",
            "talk_slug",
        ),
        ("https://example.org/talk-slug/", "talk_slug"),
        ("https://example.org/slides.pdf?download=1", "slides"),
        ("https://example.org/", "2025_11_29_sample_talk"),
    ],
)
def test_choose_slug_uses_absolute_url_path(url: str, expected: str) -> None:
    assert choose_slug(talk(url)) == expected


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("2024_10_22_inaugural_lecture/slides.html", "2024_10_22_inaugural_lecture"),
        (
            "2024_10_22_inaugural_lecture_digital_knowledge_work.pdf",
            "2024_10_22_inaugural_lecture_digital_knowledge_work",
        ),
        (
            "2024_10_22_inaugural_lecture/slides.html?download=1#slide=2",
            "2024_10_22_inaugural_lecture",
        ),
    ],
)
def test_choose_slug_preserves_relative_url_behavior(url: str, expected: str) -> None:
    assert choose_slug(talk(url)) == expected


def test_choose_slug_falls_back_to_title_and_date_without_url() -> None:
    assert choose_slug(talk(None)) == "2025_11_29_sample_talk"


def test_talk_without_slides_url_has_no_slides_or_empty_materials_section() -> None:
    page = build_qmd(talk(None))

    assert "## Talk information" in page
    assert "## Slides" not in page
    assert "<iframe" not in page
    assert "Open presentation" not in page
    assert "Slides coming soon" not in page
    assert "## Materials" not in page
    assert "No materials linked" not in page


def test_presentation_url_does_not_change_explicit_talk_page_slug() -> None:
    existing_slug = (
        "2026_12_14_advancing_literature_review_automation_through_api_based_searches"
        "_design_of_an_independent_emulator"
    )
    presentation_url = (
        "https://fs-ise.github.io/talks/talks/2026_ICIS2026_QuEALS"
    )
    queals_talk = talk(
        presentation_url,
        talk_id="gessler_queals_icis_2026",
        page_slug=existing_slug,
    )

    assert choose_slug(queals_talk) == existing_slug

    page = build_qmd(queals_talk)
    assert f'<iframe src="{presentation_url}"' in page
    assert '<div class="talk-presentation-embed">' in page
    assert f'href="{presentation_url}"' in page
    assert 'class="btn btn-primary talk-presentation-embed__open"' in page
    assert "target=\"_blank\"" in page
    assert "rel=\"noopener\"" in page
    assert ">Open presentation</a>" in page
    assert f"- [Slides]({presentation_url}){{target=_blank}}" in page
    assert "## Slides" in page
    assert "Slides coming soon" not in page


def test_unique_slugs_disambiguates_collisions_and_natural_slug_conflicts() -> None:
    talks = [
        talk("https://example.org/slides.html", talk_id="first_talk"),
        talk("https://example.org/slides.html", talk_id="second_talk"),
        talk("slides_first_talk", talk_id="third_talk"),
    ]

    slugs = unique_slugs(talks)

    assert slugs == [
        "slides_first_talk",
        "slides_second_talk",
        "slides_first_talk_third_talk",
    ]
    assert len(slugs) == len(set(slugs))


def test_unique_slugs_preserves_distinct_talk_paths_from_same_host() -> None:
    talks = [
        talk("https://slides.example.org/first-talk/slides.html", talk_id="first"),
        talk("https://slides.example.org/second-talk/slides.html", talk_id="second"),
    ]

    assert unique_slugs(talks) == ["first_talk", "second_talk"]
