"""The rendered site's check names each page that would mislead a search engine, a link preview or an
agent, and passes a site in order.

    uv run python -m unittest discover -s tests -p test_check_site.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import check_site  # noqa: E402

SITE = "https://research.haau3.com"


def page(canonical: str, types: list[str], body: str = "", description: bool = True) -> str:
    graph = json.dumps({"@context": "https://schema.org", "@graph": [{"@type": t, "description": "x" * 60} for t in types]})
    meta = '<meta name="description" content="A page.">\n' if description else ""
    return (
        f'<html><head>\n{meta}<link href="./brand/favicon.png" rel="icon" type="image/png">\n'
        f'<meta property="og:image" content="{SITE}/brand/card.png">\n'
        f'<link rel="canonical" href="{canonical}">\n'
        f'<script type="application/ld+json" id="site-jsonld">\n{graph}\n</script>\n</head><body>{body}</body></html>'
    )


class ASite(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.site = Path(self.tmp.name)
        for name in check_site.FILES:
            (self.site / name).parent.mkdir(parents=True, exist_ok=True)
            (self.site / name).write_text("x")
        (self.site / "notes" / "a-note").mkdir(parents=True)
        (self.site / "index.html").write_text(page(f"{SITE}/", ["WebSite"], '<a href="./notes/a-note/">A note</a>'))
        (self.site / "notes" / "a-note" / "index.html").write_text(
            page(f"{SITE}/notes/a-note/", ["WebSite", "ScholarlyArticle", "Dataset"])
        )
        self.write_sitemap([f"{SITE}/", f"{SITE}/notes/a-note/"])

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_sitemap(self, locs: list[str]) -> None:
        body = "".join(f"<url><loc>{loc}</loc></url>" for loc in locs)
        (self.site / "sitemap.xml").write_text(f"<urlset>{body}</urlset>")

    def test_a_site_in_order_passes(self) -> None:
        self.assertEqual(check_site.problems(self.site), [])

    def test_a_link_by_index_html_is_named(self) -> None:
        (self.site / "index.html").write_text(page(f"{SITE}/", ["WebSite"], '<a href="./notes/a-note/index.html">A note</a>'))
        self.assertEqual(check_site.problems(self.site), ["index.html: links ./notes/a-note/index.html"])

    def test_a_page_without_a_description_is_named(self) -> None:
        (self.site / "index.html").write_text(page(f"{SITE}/", ["WebSite"], description=False))
        self.assertEqual(check_site.problems(self.site), ["index.html: no description"])

    def test_a_note_without_its_dataset_is_named(self) -> None:
        (self.site / "notes" / "a-note" / "index.html").write_text(page(f"{SITE}/notes/a-note/", ["WebSite", "ScholarlyArticle"]))
        self.assertEqual(check_site.problems(self.site), ["notes/a-note/index.html: no Dataset"])

    def test_a_sitemap_address_that_is_not_canonical_is_named(self) -> None:
        self.write_sitemap([f"{SITE}/", f"{SITE}/notes/a-note/index.html"])
        self.assertEqual(
            check_site.problems(self.site),
            [
                f"sitemap.xml: {SITE}/notes/a-note/index.html is no page's canonical address",
                f"sitemap.xml: notes/a-note/index.html ({SITE}/notes/a-note/) is not listed",
            ],
        )

    def test_a_missing_file_for_agents_is_named(self) -> None:
        (self.site / "llms.txt").unlink()
        self.assertEqual(check_site.problems(self.site), ["llms.txt: missing"])

    def test_a_paper_must_name_its_pdf_and_the_pdf_must_be_there(self) -> None:
        note = self.site / "notes" / "a-note" / "index.html"
        scholar = '<meta name="citation_title" content="A note">\n'
        pdf = f'<meta name="citation_pdf_url" content="{SITE}/notes/a-note/a-note.pdf">\n'
        base = page(f"{SITE}/notes/a-note/", ["WebSite", "ScholarlyArticle", "Dataset"])
        note.write_text(base.replace("</head>", scholar + "</head>"))
        self.assertEqual(check_site.problems(self.site), ["notes/a-note/index.html: Google Scholar's tags name no PDF"])
        note.write_text(base.replace("</head>", scholar + pdf + "</head>"))
        self.assertEqual(
            check_site.problems(self.site), [f"notes/a-note/index.html: its PDF {SITE}/notes/a-note/a-note.pdf is missing"]
        )
        (self.site / "notes" / "a-note" / "a-note.pdf").write_bytes(b"the PDF")
        self.assertEqual(check_site.problems(self.site), [])
        elsewhere = pdf.replace("/notes/a-note/a-note.pdf", "/a-note.pdf")
        note.write_text(base.replace("</head>", scholar + elsewhere + "</head>"))
        self.assertEqual(
            check_site.problems(self.site), [f"notes/a-note/index.html: its PDF {SITE}/a-note.pdf is not beside it"]
        )

    def test_a_pdf_set_in_a_font_that_is_not_the_sites_is_named(self) -> None:
        # The control: Typst's own serif, which it falls back to when it cannot find the site's fonts.
        note = self.site / "notes" / "a-note" / "index.html"
        tags = f'<meta name="citation_title" content="A note">\n<meta name="citation_pdf_url" content="{SITE}/notes/a-note/a-note.pdf">\n'
        note.write_text(page(f"{SITE}/notes/a-note/", ["WebSite", "ScholarlyArticle", "Dataset"]).replace("</head>", tags + "</head>"))
        pdf = self.site / "notes" / "a-note" / "a-note.pdf"
        pdf.write_bytes(b"<< /BaseFont /ABCDEF+Geist-Regular >> << /BaseFont /GHIJKL+Fraunces-SemiBold >>")
        self.assertEqual(check_site.problems(self.site), [])
        pdf.write_bytes(b"<< /BaseFont /ABCDEF+Geist-Regular >> << /BaseFont /MNOPQR+LibertinusSerif-Regular >>")
        self.assertEqual(
            check_site.problems(self.site),
            ["notes/a-note/index.html: its PDF is set in fonts that are not the site's: LibertinusSerif-Regular"],
        )

    def test_a_short_dataset_description_is_named(self) -> None:
        graph = json.dumps({"@graph": [{"@type": "WebSite"}, {"@type": "ScholarlyArticle"}, {"@type": "Dataset", "description": "Logs."}]})
        text = page(f"{SITE}/notes/a-note/", []).replace('{"@context": "https://schema.org", "@graph": []}', graph)
        (self.site / "notes" / "a-note" / "index.html").write_text(text)
        self.assertEqual(
            check_site.problems(self.site), ["notes/a-note/index.html: a Dataset description of 5 characters"]
        )


if __name__ == "__main__":
    unittest.main()
