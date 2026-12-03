"""Check what search engines, link previews and agents read from the rendered site.

    python3 -I scripts/check_site.py _site

It fails on any of these, naming the page:

- a link to a page of this site by its `index.html`, or a sitemap address that is not the page's
  canonical address;
- a page without a canonical address, a description, a link-card image or the site's icon;
- a page without its structured data, or a note without its ScholarlyArticle and its Dataset, or a
  Dataset whose description is shorter than the 50 characters Google's Dataset Search asks for;
- a note whose Google Scholar tags name no PDF, or name one that is not beside it, is missing or is
  over the 5 MB Scholar reads, or is set in a font other than the site's own (scripts/print_fonts.py);
- a missing `llms.txt`, notes feed, `favicon.ico` or `library/references.json`.

Standard library only. The build runs it after rendering, before the accessibility scan.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from print_fonts import NAMES as PDF_FONTS  # noqa: E402
from site_addresses import LOC, clean_address  # noqa: E402

SITE = "https://research.haau3.com"
FILES = ("llms.txt", "notes/index.xml", "favicon.ico", "library/references.json", "sitemap.xml")
HREF = re.compile(r'<a\b[^>]*?\bhref="([^"]*)"')
JSONLD = re.compile(r'<script type="application/ld\+json" id="site-jsonld">\n(.*?)\n</script>', re.S)


def has_meta(page: str, name: str) -> bool:
    return re.search(rf'<meta (?:name|property)="{re.escape(name)}" content="[^"]+"', page) is not None


def canonical(page: str) -> str | None:
    found = re.search(r'<link rel="canonical" href="([^"]*)"', page)
    return found.group(1) if found else None


def graph(page: str) -> list[dict]:
    found = JSONLD.search(page)
    if not found:
        return []
    try:
        data = json.loads(found.group(1).replace("<\\/", "</"))
    except json.JSONDecodeError:
        return []
    return data.get("@graph", [])


def page_problems(relative: str, page: str) -> list[str]:
    found = []
    for href in HREF.findall(page):
        if clean_address(href) != href:
            found.append(f"{relative}: links {href}")
    if not canonical(page):
        found.append(f"{relative}: no canonical address")
    for name, what in (("description", "description"), ("og:image", "link-card image")):
        if not has_meta(page, name):
            found.append(f"{relative}: no {what}")
    if not re.search(r'<link href="[^"]*favicon\.png" rel="icon"', page):
        found.append(f"{relative}: no icon")
    nodes = graph(page)
    types = [node.get("@type") for node in nodes]
    if "WebSite" not in types:
        found.append(f"{relative}: no structured data")
    parts = relative.split("/")
    if len(parts) == 3 and parts[0] == "notes" and parts[2] == "index.html":
        for wanted in ("ScholarlyArticle", "Dataset"):
            if wanted not in types:
                found.append(f"{relative}: no {wanted}")
    if has_meta(page, "citation_title") and not has_meta(page, "citation_pdf_url"):
        found.append(f"{relative}: Google Scholar's tags name no PDF")
    for node in nodes:
        if node.get("@type") == "Dataset" and not 50 <= len(node.get("description", "")) <= 5000:
            found.append(f"{relative}: a Dataset description of {len(node.get('description', ''))} characters")
    return found


def sitemap_problems(site: Path, canonicals: dict[str, str]) -> list[str]:
    path = site / "sitemap.xml"
    if not path.exists():
        return []
    listed = LOC.findall(path.read_text(encoding="utf-8"))
    found = [f"sitemap.xml: {loc} is no page's canonical address" for loc in listed if loc not in canonicals.values()]
    found += [
        f"sitemap.xml: {page} ({address}) is not listed"
        for page, address in sorted(canonicals.items())
        if address not in listed
    ]
    return found


def problems(site: Path) -> list[str]:
    found = [f"{name}: missing" for name in FILES if not (site / name).exists()]
    canonicals = {}
    for path in sorted(site.rglob("*.html")):
        relative = path.relative_to(site).as_posix()
        if relative.startswith("site_libs/"):
            continue
        page = path.read_text(encoding="utf-8")
        found += page_problems(relative, page)
        if address := canonical(page):
            canonicals[relative] = address
        found += pdf_problems(site, relative, page)
    return found + sitemap_problems(site, canonicals)


def pdf_problems(site: Path, relative: str, page: str) -> list[str]:
    """The PDF a page names to Google Scholar is on the site, beside the page, under its 5 MB, and
    set in the site's own fonts: Typst falls back to a font of its own, with only a warning, when it
    cannot find one."""
    found = re.search(r'<meta name="citation_pdf_url" content="([^"]*)"', page)
    if not found:
        return []
    url = found.group(1)
    folder = relative.rsplit("/", 1)[0] + "/" if "/" in relative else ""
    if not url.startswith(f"{SITE}/{folder}") or "/" in url.removeprefix(f"{SITE}/{folder}"):
        return [f"{relative}: its PDF {url} is not beside it"]
    path = site / url.removeprefix(f"{SITE}/")
    if not path.exists():
        return [f"{relative}: its PDF {url} is missing"]
    if path.stat().st_size > 5_000_000:
        return [f"{relative}: its PDF is {path.stat().st_size:,} bytes, over Google Scholar's 5 MB"]
    if others := sorted(pdf_fonts(path.read_bytes()) - PDF_FONTS):
        return [f"{relative}: its PDF is set in fonts that are not the site's: {', '.join(others)}"]
    return []


def pdf_fonts(pdf: bytes) -> set[str]:
    """The fonts a PDF embeds, by name, without the six-letter tag a subset carries (ABCDEF+Geist-Bold)."""
    names = re.findall(rb"/BaseFont\s*/([^\s/<>\[\]()]+)", pdf)
    return {name.decode("latin-1").split("+", 1)[-1] for name in names}


def main() -> int:
    site = Path(sys.argv[1] if len(sys.argv) > 1 else "_site")
    found = problems(site)
    for line in found:
        print(line, file=sys.stderr)
    print(f"check_site: {len(found)} problems" if found else "check_site: every page is in order")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
