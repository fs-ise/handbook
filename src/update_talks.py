import csv
import re
import textwrap
from collections import Counter
from html import escape as html_escape
from pathlib import Path, PurePosixPath
from urllib.parse import unquote, urlsplit

# ---------------------------------------------------------
# Input: your talks as BibTeX records
# ---------------------------------------------------------
BIB_PATH = Path("data/talks.bib")
OUTPUT_DIR = Path("research/talks")
CSV_PATH = Path("talk_places.csv")


def create_places_csv() -> None:
    from bibliography_io import load_primary

    records = load_primary(BIB_PATH, format="bib")

    # Define the CSV columns you want
    fieldnames = [
        "id",
        "title",
        "venue",
        "location",
        "date",
        "latitude",
        "longitude",
    ]

    with CSV_PATH.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for rec in records.values():
            # only export records that have coordinates
            if "latitude" not in rec or "longitude" not in rec:
                continue

            row = {
                "id": rec["ID"],
                "title": rec.get("title", ""),
                "venue": rec.get("venue", ""),
                "location": rec.get("location", ""),
                "date": rec.get("date", ""),
                "latitude": rec.get("latitude", ""),
                "longitude": rec.get("longitude", ""),
            }
            writer.writerow(row)

    print(f"Wrote {CSV_PATH}")


def load_talks_from_bib(filename: Path):
    """Load talk-like records from a BibTeX file."""
    from bibliography_io import load_primary

    records = load_primary(filename, format="bib")

    talks: list[dict] = []
    for rec in records.values():
        rec_id = rec["ID"]
        title = (rec.get("title") or "").strip("{}")
        eventtitle = rec.get("eventtitle")
        venue = rec.get("venue") or eventtitle
        location = rec.get("location")
        date = rec.get("date")  # e.g., 2015-12-15
        url = rec.get("url")
        page_slug = rec.get("page_slug")
        howpublished = rec.get("howpublished") or rec.get("note")
        paper_key = rec.get("paper_key")

        talk = {
            "id": rec_id,
            "title": title,
            "venue": venue,
            "location": location,
            "date": date,
            "slides_url": url,
            "page_slug": page_slug,
            "howpublished": howpublished,
            "paper_key": paper_key,
        }
        talks.append(talk)

    return talks


def slug_from_title(title: str, date: str | None = None) -> str:
    """Fallback slug from title and (optional) date."""
    slug = title.lower()
    slug = re.sub(r"[^a-z0-9]+", "_", slug)
    slug = re.sub(r"_+", "_", slug).strip("_")
    if date:
        date_prefix = date.replace("-", "_")
        slug = f"{date_prefix}_{slug}" if slug else date_prefix
    return slug or "talk"


def choose_slug(talk: dict) -> str:
    """
    Prefer using information from the slides link, so filenames get a date prefix:

    - If slides url is like '2024_10_22_inaugural_lecture/slides.html',
      use '2024_10_22_inaugural_lecture'.
    - If slides url is like '2024_10_22_inaugural_lecture_digital_knowledge_work.pdf',
      use the filename stem '2024_10_22_inaugural_lecture_digital_knowledge_work'.
    - For web URLs, derive the slug from the URL path, ignoring the host,
      query string, and fragment.

    Otherwise fall back to a slug derived from date + title.
    """
    page_slug = talk.get("page_slug")
    if page_slug:
        return slug_from_title(str(page_slug))

    url = talk.get("slides_url")
    if url:
        parsed_url = urlsplit(url)

        # Absolute and protocol-relative URLs must use their path, not the
        # scheme/host (which would make every URL start with the same "https:").
        if parsed_url.scheme.lower() in {"http", "https"} or parsed_url.netloc:
            path = unquote(parsed_url.path)
            components = [component for component in path.split("/") if component]
            if components:
                last_component = components[-1]
                file_suffixes = {".html", ".htm", ".pdf", ".ppt", ".pptx", ".odp"}
                if (
                    not path.endswith("/")
                    and PurePosixPath(last_component).suffix.lower() in file_suffixes
                ):
                    candidate = (
                        components[-2]
                        if len(components) > 1
                        else PurePosixPath(last_component).stem
                    )
                else:
                    candidate = last_component
                if candidate:
                    return slug_from_title(candidate)
        else:
            # Keep existing behavior for relative URLs: a directory-based path
            # uses its first component, while a flat file uses its stem.
            path = unquote(parsed_url.path)
            if "/" in path:
                first = path.split("/", 1)[0]
                if first:
                    return first
            stem = PurePosixPath(path).stem
            if stem:
                return stem

    return slug_from_title(talk["title"], talk.get("date"))


def unique_slugs(talks: list[dict]) -> list[str]:
    """Choose unique output slugs, suffixing colliding names with talk IDs."""
    slugs = [choose_slug(talk) for talk in talks]
    counts = Counter(slugs)
    used: set[str] = set()
    result: list[str] = []

    for talk, slug in zip(talks, slugs):
        identifier = str(talk.get("id") or talk.get("title") or "talk")
        identifier_slug = slug_from_title(identifier)
        candidate = f"{slug}_{identifier_slug}" if counts[slug] > 1 else slug

        # Also handle collisions between a suffixed slug and another talk's
        # natural slug, or duplicate/missing BibTeX IDs, instead of overwriting.
        if candidate in used:
            base = candidate
            candidate = f"{base}_{identifier_slug}"
            suffix = 2
            while candidate in used:
                candidate = f"{base}_{identifier_slug}_{suffix}"
                suffix += 1

        used.add(candidate)
        result.append(candidate)

    return result


def build_qmd(talk: dict) -> str:
    venue = talk.get("venue")
    location = talk.get("location")
    date = talk.get("date")
    howpublished = talk.get("howpublished", "NA")
    slides_url = talk.get("slides_url")
    bibtex_id = talk.get("id")
    paper_key = talk.get("paper_key")

    # Materials list (for now, only slides)
    materials = []
    if slides_url:
        materials.append(f"- [Slides]({slides_url}){{target=_blank}}")

    # If there is a related paper, link to ../papers/{paper_key}.html
    if paper_key:
        materials.append(f"- [Paper](../papers/{paper_key}.html)")

    # Simple helper to escape double quotes for YAML
    def _esc(val: str | None) -> str | None:
        if val is None:
            return None
        return val.replace('"', '\\"')

    meta_lines = [
        "---",
        f'title: "{_esc(talk["title"])}"',
    ]
    if date:
        meta_lines.append(f'date: "{_esc(date)}"')
    if location:
        meta_lines.append(f'location: "{_esc(location)}"')
    if venue:
        meta_lines.append(f'venue: "{_esc(venue)}"')
    if bibtex_id:
        meta_lines.append(f'bibtex_id: "{_esc(bibtex_id)}"')
    if howpublished:
        meta_lines.append(f'howpublished: "{_esc(howpublished)}"')
    if paper_key:
        meta_lines.append(f'paper_key: "{_esc(paper_key)}"')
    meta_lines.append("format: html")
    meta_lines.append("---")

    header = "\n".join(meta_lines)

    info_lines = []
    if venue:
        # show meta-field venue so you can change it in YAML and keep it in sync
        info_lines.append(f"- **Venue:** {{{{< meta venue >}}}}")
    if location:
        info_lines.append(f"- **Location:** {{{{< meta location >}}}}")
    if date:
        info_lines.append(f"- **Date:** {{{{< meta date >}}}}")
    if howpublished:
        info_lines.append(f"- **Type:** {{{{< meta howpublished >}}}}")

    info_block = "\n".join(info_lines) if info_lines else "_Details not available._"

    # Optional related paper block (visible text, not commented out)
    related_block = ""
    if paper_key:
        related_block = f"\n\n**Related paper:** [Link](../papers/{paper_key}.html)\n"

    # Embed linked slides (PDFs and presentation pages) in the talk page.
    if slides_url:
        slides_embed = textwrap.dedent(
            f"""\
            ## Slides

            ```{{=html}}
            <div class="talk-presentation-embed">
            <iframe src="{html_escape(slides_url, quote=True)}"
                    title="Slides for {html_escape(talk["title"], quote=True)}"
                    width="100%"
                    height="800px"
                    style="border: 1px solid #ccc;"
                    allowfullscreen>
              This browser does not support embedded presentations.
              <a href="{html_escape(slides_url, quote=True)}">Open the slides</a>.
            </iframe>
            <a class="btn btn-primary talk-presentation-embed__open"
               href="{html_escape(slides_url, quote=True)}"
               target="_blank"
               rel="noopener">Open presentation</a>
            </div>
            ```
            """
        )
    else:
        slides_embed = ""

    sections = [f"## Talk information\n\n{info_block}{related_block}".strip()]
    if slides_embed:
        sections.append(slides_embed.strip())
    if materials:
        sections.append("## Materials\n\n" + "\n".join(materials))

    body = "\n\n".join(sections)

    return header + "\n\n" + body + "\n"


def main():
    talks = load_talks_from_bib(BIB_PATH)
    OUTPUT_DIR.mkdir(exist_ok=True)

    for talk, slug in zip(talks, unique_slugs(talks)):
        qmd_path = OUTPUT_DIR / f"{slug}.qmd"
        content = build_qmd(talk)
        qmd_path.write_text(content, encoding="utf-8")
        print(f"Written: {qmd_path}")


if __name__ == "__main__":
    main()
    create_places_csv()
