"""What a note's own Zenodo record would say: a report under the note's own title, with its author's
ORCID iD among the creators, its licence, its page and the release that holds its code and logs.

    uv run python -m unittest discover -s tests -p test_zenodo_note.py
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import zenodo_note as zn  # noqa: E402

NOTE = ROOT / "notes" / "healthbench-expertise-tailored"


class TheRecord(unittest.TestCase):
    def setUp(self) -> None:
        self.meta = zn.metadata(NOTE)
        self.front = zn.note_front_matter(NOTE)

    def test_it_is_a_report_under_the_notes_own_title(self) -> None:
        self.assertEqual((self.meta["upload_type"], self.meta["publication_type"]), ("publication", "report"))
        self.assertEqual(self.meta["title"], self.front["title"])
        self.assertNotEqual(self.meta["title"], "haau3 Research")
        self.assertEqual(self.meta["publication_date"], "2026-11-25")
        self.assertIn(self.front["description"], self.meta["description"])

    def test_the_author_carries_his_orcid_as_a_creator(self) -> None:
        self.assertEqual(
            self.meta["creators"], [{"name": "Fung, Brian K.", "affiliation": "haau3", "orcid": "0000-0002-5951-3770"}]
        )

    def test_it_names_its_page_and_the_release_with_its_code_and_logs(self) -> None:
        related = {(r["relation"], r["identifier"]) for r in self.meta["related_identifiers"]}
        self.assertIn(("isIdenticalTo", "https://research.haau3.com/notes/healthbench-expertise-tailored/"), related)
        self.assertIn(("isSupplementedBy", self.front["doi"]), related)
        self.assertEqual(self.meta["license"], "cc-by-4.0")

    def test_the_notes_own_keywords_win_over_the_sites(self) -> None:
        self.assertEqual(self.meta["keywords"], self.front["keywords"])
        site = yaml.safe_load((ROOT / "CITATION.cff").read_text())["keywords"]
        self.assertNotEqual(self.meta["keywords"], site)

    def test_the_file_is_the_notes_pdf(self) -> None:
        self.assertEqual(zn.pdf(NOTE), "_site/notes/healthbench-expertise-tailored/healthbench-expertise-tailored.pdf")

    def test_an_author_without_an_orcid_is_named_without_one(self) -> None:
        # The control: no orcid key, so the creator carries none.
        self.assertEqual(
            zn.creators({"authors": [{"family-names": "Family", "given-names": "Given"}]}), [{"name": "Family, Given"}]
        )


if __name__ == "__main__":
    unittest.main()
