"""One address per page: the site's links and its sitemap use the address each page names as its own,
a sitemap entry carries its page's own date or none, and a page's Markdown copy for agents holds no
inline images.

    uv run python -m unittest discover -s tests -p test_site_addresses.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import site_addresses as sa  # noqa: E402

SITE = "https://research.haau3.com"


class Links(unittest.TestCase):
    def test_a_page_named_by_its_index_html_is_named_by_its_folder(self) -> None:
        for href, wanted in (
            ("index.html", "./"),
            ("./index.html", "./"),
            ("../index.html", "../"),
            ("./notes/index.html", "./notes/"),
            ("../../concepts/judges/index.html#who", "../../concepts/judges/#who"),
            (f"{SITE}/notes/a-note/index.html", f"{SITE}/notes/a-note/"),
        ):
            with self.subTest(href=href):
                self.assertEqual(sa.clean_address(href), wanted)

    def test_other_links_are_left_alone(self) -> None:
        # The controls: another host's index.html, a file whose name merely ends in it, a page that
        # is not an index, a fragment, and an address already in canonical form.
        for href in (
            "https://github.com/haau3/research/blob/main/index.html",
            "notes/myindex.html",
            "about.html",
            "#latest-notes",
            "./notes/",
            "mailto:hello@haau3.com",
        ):
            with self.subTest(href=href):
                self.assertEqual(sa.clean_address(href), href)

    def test_only_links_are_rewritten(self) -> None:
        page = '<link href="./index.html" rel="next"><a class="nav-link" href="./notes/index.html">Notes</a>'
        self.assertEqual(
            sa.clean_links(page), '<link href="./index.html" rel="next"><a class="nav-link" href="./notes/">Notes</a>'
        )


class Sitemap(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "notes" / "a-note").mkdir(parents=True)
        (self.root / "concepts" / "a-concept").mkdir(parents=True)
        (self.root / "notes" / "a-note" / "index.qmd").write_text('---\ntitle: "A note"\ndate: 2026-11-25\n---\n')
        (self.root / "concepts" / "a-concept" / "index.qmd").write_text(
            "---\ntitle: A concept\ndate-modified: 2026-12-02\n---\n"
        )
        (self.root / "index.qmd").write_text("---\ntitle: Home\n---\n")
        self.sitemap = (
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"  <url>\n    <loc>{SITE}/notes/a-note/index.html</loc>\n    <lastmod>2026-12-03T01:00:00.000Z</lastmod>\n  </url>\n"
            f"  <url>\n    <loc>{SITE}/index.html</loc>\n    <lastmod>2026-12-03T01:00:00.000Z</lastmod>\n  </url>\n"
            f"  <url>\n    <loc>{SITE}/concepts/a-concept/index.html</loc>\n    <lastmod>2026-12-03T01:00:00.000Z</lastmod>\n  </url>\n"
            "</urlset>\n"
        )

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_addresses_are_canonical_and_dates_are_the_pages_own(self) -> None:
        cleaned = sa.clean_sitemap(self.sitemap, self.root)
        self.assertIn(f"<loc>{SITE}/</loc>\n  </url>", cleaned)
        self.assertIn(f"<loc>{SITE}/notes/a-note/</loc>\n    <lastmod>2026-11-25</lastmod>", cleaned)
        self.assertIn(f"<loc>{SITE}/concepts/a-concept/</loc>\n    <lastmod>2026-12-02</lastmod>", cleaned)
        self.assertNotIn("index.html", cleaned)
        self.assertNotIn("T01:00", cleaned)

    def test_rewriting_twice_changes_nothing(self) -> None:
        once = sa.clean_sitemap(self.sitemap, self.root)
        self.assertEqual(sa.clean_sitemap(once, self.root), once)

    def test_a_page_without_a_plain_date_gets_none(self) -> None:
        self.assertIsNone(sa.page_date({"date": "last"}))
        self.assertEqual(sa.page_date({"date": "2026-11-25", "date-modified": "2026-12-02"}), "2026-12-02")


class FrontMatter(unittest.TestCase):
    def test_reads_top_level_scalars_and_strips_quotes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            page = Path(tmp) / "index.qmd"
            page.write_text(
                "---\ntitle: \"A frontier model, compared on HealthBench's theme\"\ndate: 2026-11-25\n"
                "author:\n  - name: Someone\n---\n\nBody: not front matter\n"
            )
            fields = sa.front_matter(page)
        self.assertEqual(fields["title"], "A frontier model, compared on HealthBench's theme")
        self.assertEqual(fields["date"], "2026-11-25")
        self.assertNotIn("name", fields)
        self.assertNotIn("Body", fields)

    def test_a_missing_page_has_none(self) -> None:
        self.assertEqual(sa.front_matter(Path("/nonexistent/index.qmd")), {})

    def test_the_source_of_an_address(self) -> None:
        root = Path("/r")
        self.assertEqual(sa.source_of(f"{SITE}/index.html", root), root / "index.qmd")
        self.assertEqual(sa.source_of(f"{SITE}/notes/", root), root / "notes" / "index.qmd")
        self.assertEqual(sa.source_of(f"{SITE}/about.html", root), root / "about.qmd")


class MarkdownCopy(unittest.TestCase):
    def test_the_orcid_icon_becomes_a_word(self) -> None:
        text = "[Brian K. Fung](https://www.briankfung.com/) [![](data:image/png;base64,iVBORw0KGgo=)](https://orcid.org/0000-0002-5951-3770)"
        self.assertEqual(
            sa.clean_markdown_copy(text),
            "[Brian K. Fung](https://www.briankfung.com/) [ORCID](https://orcid.org/0000-0002-5951-3770)",
        )

    def test_another_inline_image_keeps_its_words(self) -> None:
        self.assertEqual(sa.clean_markdown_copy("See ![a chart](data:image/svg+xml;base64,PHN2Zz4=)."), "See a chart.")

    def test_an_image_from_a_file_is_kept(self) -> None:
        # The control: an image the copy links to by address costs nothing, and stays.
        text = "![The card](card.png)"
        self.assertEqual(sa.clean_markdown_copy(text), text)


class Run(unittest.TestCase):
    def test_a_site_is_rewritten_in_place_and_a_second_run_changes_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp) / "_site"
            (site / "notes").mkdir(parents=True)
            (site / "index.html").write_text('<a href="./notes/index.html">Notes</a>')
            (site / "notes" / "index.llms.md").write_text("![x](data:image/png;base64,AA==)")
            self.assertEqual(sa.run(site, Path(tmp)), 1)
            self.assertEqual((site / "index.html").read_text(), '<a href="./notes/">Notes</a>')
            self.assertEqual((site / "notes" / "index.llms.md").read_text(), "x")
            self.assertEqual(sa.run(site, Path(tmp)), 0)


class TheConfig(unittest.TestCase):
    def test_both_steps_run_after_every_render(self) -> None:
        config = (ROOT / "_quarto.yml").read_text().splitlines()
        self.assertIn("  post-render:", config)
        start = config.index("  post-render:")
        self.assertEqual(config[start + 1 : start + 3], ["    - scripts/site_addresses.py", "    - scripts/site_jsonld.py"])


if __name__ == "__main__":
    unittest.main()
