"""Check that course offering statuses match their process checklists.

Each status requires all checkboxes of the preceding phases to be ticked.
Offerings without the ``{#prepare}`` section (legacy format) are skipped.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import yaml

COURSES = Path(__file__).resolve().parents[1] / "teaching" / "courses"
PHASES = {"upcoming": [], "in-progress": ["prepare"], "grading": ["prepare", "offer"], "completed": ["prepare", "offer", "grade"]}
SECTION = re.compile(r"^#+ .*\{#([\w-]+)\}\s*$", re.MULTILINE)


def validate(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8")
    status = yaml.safe_load(text.split("---", 2)[1]).get("status")
    if status not in PHASES:
        return [f"{path.name}: invalid status {status!r} (allowed: {', '.join(PHASES)})"]
    headings = list(SECTION.finditer(text))
    sections = {m[1]: text[m.end() : n.start() if n else len(text)] for m, n in zip(headings, headings[1:] + [None])}
    if "prepare" not in sections:
        return []
    return [
        f"{path.name}: status {status!r} but {open_items} open item(s) in #{phase}"
        for phase in PHASES[status]
        if (open_items := sections.get(phase, "").count("- [ ]"))
    ]


def main() -> int:
    errors = [e for p in sorted(COURSES.glob("*.*md")) for e in validate(p)]
    print("\n".join(errors) or "All course offerings are consistent.")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
