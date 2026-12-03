"""Every page's structured data: the site, its publishers and its author under fixed @ids, a note's
ScholarlyArticle and the Dataset of its run logs, a concept's Article, and the same ORCID iD wherever
the author is named.

    uv run python -m unittest discover -s tests -p test_site_jsonld.py
"""

from __future__ import annotations

import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import site_jsonld as sj  # noqa: E402

SITE = "https://research.haau3.com"
ORCID = "0000-0002-5951-3770"
NOTE_URL = f"{SITE}/notes/a-note/"


def note_page(doi: bool = True) -> str:
    doi_tag = '<meta name="citation_doi" content="10.5281/zenodo.1">\n' if doi else ""
    return (
        "<html><head>\n"
        '<meta name="description" content="Two models on health questions, each score with its standard error.">\n'
        '<meta property="og:image" content="https://research.haau3.com/notes/a-note/card.png">\n'
        '<link rel="canonical" href="https://research.haau3.com/notes/a-note/">\n'
        '<meta name="citation_title" content="A note &amp; its title">\n'
        '<meta name="citation_publication_date" content="2026-11-25">\n'
        f"{doi_tag}</head><body><h1 class=\"title\">A note &amp; its title</h1></body></html>"
    )


def nodes(page: str) -> list[dict]:
    found = re.search(r'<script type="application/ld\+json" id="site-jsonld">\n(.*?)\n</script>', page, re.S)
    return json.loads(found.group(1).replace("<\\/", "</"))["@graph"]


def by_type(graph: list[dict], kind: str) -> dict:
    return next(n for n in graph if n.get("@type") == kind)


class ANote(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        folder = self.root / "notes" / "a-note"
        (folder / "logs").mkdir(parents=True)
        (folder / "index.qmd").write_text("---\ntitle: A note\ndate: 2026-11-25\n---\n")
        (folder / "logs" / "run.eval").write_bytes(b"PK")
        self.graph = nodes(sj.with_jsonld("notes/a-note/index.html", note_page(), self.root))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_the_article_says_what_the_page_says(self) -> None:
        article = by_type(self.graph, "ScholarlyArticle")
        self.assertEqual(article["headline"], "A note & its title")
        self.assertEqual(article["url"], NOTE_URL)
        self.assertEqual(article["datePublished"], "2026-11-25")
        self.assertNotIn("dateModified", article)
        self.assertEqual(article["image"], f"{NOTE_URL}card.png")
        self.assertEqual(article["author"], {"@id": sj.PERSON_ID})
        self.assertEqual(article["publisher"], {"@id": sj.RESEARCH_ID})
        self.assertEqual(article["identifier"]["value"], "10.5281/zenodo.1")
        self.assertEqual(article["sameAs"], "https://doi.org/10.5281/zenodo.1")
        self.assertEqual(article["license"], "https://creativecommons.org/licenses/by/4.0/")

    def test_the_dataset_names_each_log_and_meets_googles_length(self) -> None:
        dataset = by_type(self.graph, "Dataset")
        self.assertTrue(50 <= len(dataset["description"]) <= 5000)
        self.assertEqual(
            [d["contentUrl"] for d in dataset["distribution"]],
            ["https://github.com/haau3/research/raw/main/notes/a-note/logs/run.eval"],
        )
        self.assertEqual(dataset["creator"], {"@id": sj.PERSON_ID})
        self.assertEqual(dataset["subjectOf"], {"@id": f"{NOTE_URL}#article"})

    def test_every_reference_resolves_on_the_page(self) -> None:
        defined = {n["@id"] for n in self.graph if "@id" in n}
        refs = set(re.findall(r'"@id": "([^"]+)"', json.dumps([{k: v for k, v in n.items() if k != "@id"} for n in self.graph], indent=1)))
        self.assertEqual(refs - defined, set())

    def test_a_note_before_its_doi_has_no_identifier(self) -> None:
        # The control: no citation_doi tag, so neither node claims one.
        graph = nodes(sj.with_jsonld("notes/a-note/index.html", note_page(doi=False), self.root))
        self.assertNotIn("identifier", by_type(graph, "ScholarlyArticle"))
        self.assertNotIn("identifier", by_type(graph, "Dataset"))

    def test_running_twice_leaves_one_block(self) -> None:
        once = sj.with_jsonld("notes/a-note/index.html", note_page(), self.root)
        twice = sj.with_jsonld("notes/a-note/index.html", once, self.root)
        self.assertEqual(twice.count('id="site-jsonld"'), 1)
        self.assertEqual(twice, once)


class OtherPages(unittest.TestCase):
    def test_a_concept_is_an_article_by_him_with_its_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "concepts" / "judges").mkdir(parents=True)
            (root / "concepts" / "judges" / "index.qmd").write_text("---\ntitle: Judges\ndate-modified: 2026-12-02\n---\n")
            page = (
                '<head><link rel="canonical" href="https://research.haau3.com/concepts/judges/">'
                '<meta name="description" content="Why a model grades."></head>'
                '<h1 class="title">A model as the judge</h1>'
            )
            article = by_type(nodes(sj.with_jsonld("concepts/judges/index.html", page, root)), "Article")
        self.assertEqual(article["headline"], "A model as the judge")
        self.assertEqual(article["dateModified"], "2026-12-02")
        self.assertEqual(article["author"], {"@id": sj.PERSON_ID})

    def test_a_page_of_its_own_kind_gets_the_site_alone(self) -> None:
        # The control: the Notes page is none of the kinds with a node of their own.
        page = '<head><link rel="canonical" href="https://research.haau3.com/notes/"></head>'
        types = [n["@type"] for n in nodes(sj.with_jsonld("notes/index.html", page))]
        self.assertEqual(types, ["WebSite", "Organization", "Organization", "Person"])

    def test_the_library_offers_its_entries_as_a_download(self) -> None:
        page = '<head><link rel="canonical" href="https://research.haau3.com/library/"></head>'
        dataset = by_type(nodes(sj.with_jsonld("library/index.html", page)), "Dataset")
        self.assertEqual(dataset["distribution"][0]["contentUrl"], f"{SITE}/library/references.json")
        self.assertIn("library/references.json", (ROOT / "_quarto.yml").read_text())

    def test_a_closing_tag_in_text_cannot_end_the_script(self) -> None:
        self.assertNotIn("</script", sj.block([{"@type": "Thing", "name": "</script><b>"}]).split("\n", 1)[1][:-10])


class TheAuthor(unittest.TestCase):
    def test_the_person_is_his_sites_node(self) -> None:
        person = sj.person()
        self.assertEqual(person["@id"], "https://www.briankfung.com/#person")
        self.assertEqual(person["url"], "https://www.briankfung.com/")
        self.assertEqual(person["identifier"], {"@type": "PropertyValue", "propertyID": "ORCID", "value": ORCID})
        self.assertIn(f"https://orcid.org/{ORCID}", person["sameAs"])

    def test_every_byline_gives_the_same_orcid(self) -> None:
        cff = yaml.safe_load((ROOT / "CITATION.cff").read_text())
        self.assertEqual([a.get("orcid") for a in cff["authors"]], [f"https://orcid.org/{ORCID}"])
        bylines = [ROOT / "concepts" / "_metadata.yml"] + sorted(ROOT.glob("notes/*/index.qmd"))
        for path in bylines:
            with self.subTest(page=str(path.relative_to(ROOT))):
                text = path.read_text()
                self.assertIn(f"orcid: {ORCID}", text)
                self.assertIn("url: https://www.briankfung.com/", text)


if __name__ == "__main__":
    unittest.main()
