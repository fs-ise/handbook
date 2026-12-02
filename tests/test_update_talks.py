import sys
from pathlib import Path

import pytest


sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from update_talks import choose_slug, unique_slugs


def talk(slides_url: str | None, *, talk_id: str = "sample_talk") -> dict:
    return {
        "id": talk_id,
        "title": "Sample Talk",
        "date": "2025-11-29",
        "slides_url": slides_url,
    }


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
