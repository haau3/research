"""Concepts keeps up with the notes: every note is on a concept page, every link on a concept page goes
to a note that exists, each page's date is no older than the newest note it lists, the published
addresses stay, and every diagram is described for a screen reader. Each check has a planted case that
it must name.

    uv run python -m unittest discover -s tests -p test_concepts.py
"""

from __future__ import annotations

import datetime
import re
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
CONCEPTS = ROOT / "concepts"
NOTES = ROOT / "notes"

# A concept's address never changes once it is published, because pages and people link to it.
PUBLISHED = (
    "inspect",
    "benchmarks-and-rubrics",
    "judges",
    "error-bars",
    "batch-and-cost",
    "open-weight-models",
)

NOTE_LINK = re.compile(r"\]\((?:\.\./)+notes/([a-z0-9-]+)/(?:index\.qmd)?\)")
INCLUDE = "{{< include _diagram.md >}}"


def front_matter(text: str) -> dict:
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    return (yaml.safe_load(match.group(1)) or {}) if match else {}


def linked_notes(text: str) -> set[str]:
    return set(NOTE_LINK.findall(text))


def as_date(value) -> datetime.date | None:
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    try:
        return datetime.date.fromisoformat(str(value))
    except ValueError:
        return None


def diagram_problems(name: str, svg: str | None) -> list[str]:
    if svg is None:
        return [f"{name}: no _diagram.md"]
    return [
        f"{name}: the diagram has no {what}"
        for what, present in (
            ('role="img"', 'role="img"' in svg),
            ("<title>", re.search(r"<title[ >]", svg) is not None),
            ("<desc>", re.search(r"<desc[ >]", svg) is not None),
        )
        if not present
    ]


def concept_problems(pages: dict[str, str], diagrams: dict[str, str | None], notes: dict[str, datetime.date]) -> list[str]:
    """Each way the concept pages fall behind the notes, by page or note name."""
    problems: list[str] = []
    orders: dict[object, str] = {}
    listed: set[str] = set()
    for name, text in sorted(pages.items()):
        meta = front_matter(text)
        for field in ("title", "description"):
            if not str(meta.get(field) or "").strip():
                problems.append(f"{name}: no {field}")
        order = meta.get("order")
        if not isinstance(order, int) or isinstance(order, bool):
            problems.append(f"{name}: no whole-number order")
        elif order in orders:
            problems.append(f"{name}: order {order} is also {orders[order]}'s")
        else:
            orders[order] = name
        if INCLUDE not in text:
            problems.append(f"{name}: the page does not include its diagram")
        problems += diagram_problems(name, diagrams.get(name))
        links = linked_notes(text)
        listed |= links
        if not links:
            problems.append(f"{name}: lists no note")
        for slug in sorted(links - notes.keys()):
            problems.append(f"{name}: links notes/{slug}/, which does not exist")
        modified = as_date(meta.get("date-modified"))
        known = [notes[slug] for slug in links if slug in notes]
        if modified is None:
            problems.append(f"{name}: no date-modified")
        elif known and modified < max(known):
            problems.append(f"{name}: date-modified {modified} is older than the newest note it lists, {max(known)}")
    for slug in sorted(notes.keys() - listed):
        problems.append(f"notes/{slug}/ is on no concept page")
    return problems


def repository() -> tuple[dict[str, str], dict[str, str | None], dict[str, datetime.date]]:
    pages, diagrams, notes = {}, {}, {}
    for page in sorted(CONCEPTS.glob("*/index.qmd")):
        name = page.parent.name
        pages[name] = page.read_text(encoding="utf-8")
        svg = page.parent / "_diagram.md"
        diagrams[name] = svg.read_text(encoding="utf-8") if svg.is_file() else None
    for page in sorted(NOTES.glob("*/index.qmd")):
        notes[page.parent.name] = as_date(front_matter(page.read_text(encoding="utf-8")).get("date"))
    return pages, diagrams, notes


NOTE_DAY = datetime.date(2026, 11, 25)
SVG = '<svg class="diagram" role="img"><title id="t">A</title><desc id="d">B</desc></svg>'


def page(order: object = 1, modified: str = "2026-12-02", notes: tuple[str, ...] = ("first-note",), include: bool = True) -> str:
    links = "\n".join(f"[A note](../../notes/{slug}/index.qmd)" for slug in notes)
    return (
        f"---\ntitle: A concept\ndescription: What it is.\norder: {order}\ndate-modified: {modified}\n---\n\n"
        f"Words.\n\n{INCLUDE if include else ''}\n\n## Where I learned it\n\n{links}\n"
    )


class TheRepository(unittest.TestCase):
    def test_the_concept_pages_keep_up_with_the_notes(self) -> None:
        self.assertEqual(concept_problems(*repository()), [])

    def test_every_published_address_is_still_there(self) -> None:
        pages, _, _ = repository()
        for name in PUBLISHED:
            self.assertIn(name, pages, f"concepts/{name}/ was published and must stay")

    def test_the_hub_lists_every_concept_folder_by_its_order(self) -> None:
        listing = front_matter((CONCEPTS / "index.qmd").read_text(encoding="utf-8"))["listing"]
        self.assertEqual(listing["contents"], "*/index.qmd")
        self.assertEqual(listing["sort"], "order")

    def test_the_link_pattern_reads_a_real_page(self) -> None:
        # Without this, a pattern that matched nothing would let every note look unlisted, or none.
        pages, _, notes = repository()
        self.assertTrue(notes)
        self.assertTrue(all(linked_notes(text) for text in pages.values()))


class TheChecks(unittest.TestCase):
    def setUp(self) -> None:
        self.notes = {"first-note": NOTE_DAY}

    def test_a_good_page_passes(self) -> None:
        self.assertEqual(concept_problems({"a": page()}, {"a": SVG}, self.notes), [])

    def test_a_note_on_no_concept_page_is_named(self) -> None:
        notes = self.notes | {"second-note": NOTE_DAY}
        self.assertEqual(
            concept_problems({"a": page()}, {"a": SVG}, notes),
            ["notes/second-note/ is on no concept page"],
        )

    def test_a_link_to_a_note_that_does_not_exist_is_named(self) -> None:
        problems = concept_problems({"a": page(notes=("first-note", "renamed-note"))}, {"a": SVG}, self.notes)
        self.assertEqual(problems, ["a: links notes/renamed-note/, which does not exist"])

    def test_a_page_listing_no_note_is_named(self) -> None:
        problems = concept_problems({"a": page(notes=()), "b": page(order=2)}, {"a": SVG, "b": SVG}, self.notes)
        self.assertEqual(problems, ["a: lists no note"])

    def test_a_page_older_than_its_newest_note_is_named(self) -> None:
        problems = concept_problems({"a": page(modified="2026-11-24")}, {"a": SVG}, self.notes)
        self.assertEqual(problems, ["a: date-modified 2026-11-24 is older than the newest note it lists, 2026-11-25"])

    def test_a_page_with_no_date_is_named(self) -> None:
        text = page().replace("date-modified: 2026-12-02\n", "")
        self.assertEqual(concept_problems({"a": text}, {"a": SVG}, self.notes), ["a: no date-modified"])

    def test_two_pages_with_one_order_and_a_page_with_none_are_named(self) -> None:
        pages = {"a": page(order=1), "b": page(order=1), "c": page(order="first")}
        problems = concept_problems(pages, {"a": SVG, "b": SVG, "c": SVG}, self.notes)
        self.assertEqual(problems, ["b: order 1 is also a's", "c: no whole-number order"])

    def test_a_page_with_no_title_or_description_is_named(self) -> None:
        text = page().replace("title: A concept\n", "").replace("description: What it is.\n", "")
        self.assertEqual(concept_problems({"a": text}, {"a": SVG}, self.notes), ["a: no title", "a: no description"])

    def test_a_missing_or_undescribed_diagram_is_named(self) -> None:
        bare = '<svg class="diagram"><g/></svg>'
        pages = {"a": page(order=1), "b": page(order=2), "c": page(order=3, include=False)}
        problems = concept_problems(pages, {"a": None, "b": bare, "c": SVG}, self.notes)
        self.assertEqual(
            problems,
            [
                "a: no _diagram.md",
                'b: the diagram has no role="img"',
                "b: the diagram has no <title>",
                "b: the diagram has no <desc>",
                "c: the page does not include its diagram",
            ],
        )


if __name__ == "__main__":
    unittest.main()
