import tempfile
import unittest
from pathlib import Path

from src.repository_conformance import discover_repositories, handbook_root, render_qmd


class RenderQmdTest(unittest.TestCase):
    def test_summary_repository_links_open_in_new_tab(self) -> None:
        report = {
            "generated_at": "2026-07-24T00:00:00Z",
            "repositories": [
                {
                    "repository": "fs-ise/example",
                    "repository_url": "https://github.com/fs-ise/example",
                    "repository_type": "materials",
                    "overall_status": "pass",
                    "counts": {
                        "pass": 1,
                        "warning": 0,
                        "fail": 0,
                        "not_checked": 0,
                        "error": 0,
                    },
                    "course_id": "example",
                    "course": "Example course",
                    "source_path": "teaching/courses/example.qmd",
                    "commit": None,
                    "errors": [],
                    "checks": [],
                }
            ],
        }

        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "report.qmd"
            render_qmd(report, output)
            rendered = output.read_text(encoding="utf-8")

        self.assertIn(
            "| [fs-ise/example](https://github.com/fs-ise/example) | materials |",
            rendered,
        )


class DiscoverRepositoriesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.repositories = discover_repositories(handbook_root() / "teaching" / "courses")
        self.by_name = {repo.repository: repo for repo in self.repositories}

    def test_adds_repositories_linked_only_in_registry(self) -> None:
        for name, course_id in (
            ("fs-ise/open-source-project", "OSP"),
            ("fs-ise/literature-review-seminar", "LRS"),
            ("fs-ise/digital-work-lecture", "IDW"),
        ):
            with self.subTest(repository=name):
                self.assertEqual(course_id, self.by_name[name].course_id)
                self.assertEqual("materials", self.by_name[name].repository_type)

        with tempfile.TemporaryDirectory() as temp_dir:
            registry_only = discover_repositories(Path(temp_dir))
        self.assertIn("fs-ise/open-source-project", {repo.repository for repo in registry_only})
        self.assertEqual({"data/courses.yml"}, {repo.source_path for repo in registry_only})

    def test_lists_each_repository_once(self) -> None:
        self.assertEqual(len(self.by_name), len(self.repositories))

    def test_offerings_take_precedence_over_registry(self) -> None:
        repo = self.by_name["fs-ise/data-analysis-and-programming"]
        self.assertEqual("DAP", repo.course_id)
        self.assertEqual("teaching/courses/2027-WiSe-DAP.qmd", repo.source_path)


if __name__ == "__main__":
    unittest.main()
