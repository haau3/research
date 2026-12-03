"""One address per page: every link and the sitemap use the address the page names as its own.

Quarto writes a page's canonical address as its folder (`/notes/x/`) but links to it, and lists it in
the sitemap, as `/notes/x/index.html`. GitHub Pages serves both and cannot redirect one to the other,
so search engines see three signals that disagree. Run after every render (`post-render` in
`_quarto.yml`), this script rewrites the site's own links and the sitemap to the canonical form, and
gives each sitemap entry the date its page says it last changed, or none: the build time Quarto
writes is the same for every page, and search engines ignore a date that is not accurate. It also
replaces the inline images Quarto writes into each page's Markdown copy for agents (`*.llms.md`) with
their words.

Standard library only. It changes `_site` in place and can run any number of times.
"""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

SITE = "https://research.haau3.com"
ROOT = Path(__file__).resolve().parent.parent

# Every link's href; clean_href decides which ones name a page of this site by its index.html.
HREF = re.compile(r'(<a\b[^>]*?\bhref=")([^"]*)"')
LOC = re.compile(r"<loc>([^<]*)</loc>")
URL = re.compile(r"\s*<url>.*?</url>", re.S)
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n", re.S)
SCALAR = re.compile(r'^([A-Za-z][A-Za-z0-9_-]*):\s*(.*?)\s*$')


def clean_address(href: str) -> str:
    """`x/index.html#y` as `x/#y` and a bare `index.html` as `./`, for links within this site.

    A link to another host, or to a file merely ending in "index.html", is returned unchanged.
    """
    path, tail = re.match(r"([^?#]*)(.*)", href, re.S).groups()
    if "://" in path and not path.startswith(SITE + "/"):
        return href
    if path != "index.html" and not path.endswith("/index.html"):
        return href
    folder = path[: -len("index.html")] or "./"
    return f"{folder}{tail}"


def clean_href(match: re.Match[str]) -> str:
    return f'{match.group(1)}{clean_address(match.group(2))}"'


def clean_links(text: str) -> str:
    return HREF.sub(clean_href, text)


def canonical(loc: str) -> str:
    """A sitemap address in the form the page's canonical link uses."""
    return loc[: -len("index.html")] if loc.endswith("/index.html") else loc


def front_matter(path: Path) -> dict[str, str]:
    """The top-level scalar fields of a page's YAML front matter, enough for its title and dates."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    found = FRONT_MATTER.match(text)
    if not found:
        return {}
    fields: dict[str, str] = {}
    for line in found.group(1).splitlines():
        scalar = SCALAR.match(line)
        if scalar and scalar.group(2):
            value = scalar.group(2)
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            fields[scalar.group(1)] = value
    return fields


def source_of(loc: str, root: Path = ROOT) -> Path:
    """The .qmd a sitemap address was rendered from."""
    path = loc.removeprefix(SITE).lstrip("/")
    if path == "" or path.endswith("/"):
        path += "index.html"
    return root / (path[: -len(".html")] + ".qmd")


def page_date(fields: dict[str, str]) -> str | None:
    """The day a page says it last changed: `date-modified`, else `date`, if either is a plain date."""
    for key in ("date-modified", "date"):
        value = fields.get(key, "")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            return value
    return None


def clean_sitemap(text: str, root: Path = ROOT) -> str:
    """Each entry's address in canonical form, with its page's own date or none, sorted by address."""
    entries = []
    for block in URL.findall(text):
        loc = LOC.search(block)
        if not loc:
            continue
        address = canonical(loc.group(1))
        when = page_date(front_matter(source_of(loc.group(1), root)))
        lastmod = f"\n    <lastmod>{when}</lastmod>" if when else ""
        entries.append((address, f"  <url>\n    <loc>{address}</loc>{lastmod}\n  </url>"))
    body = "\n".join(entry for _, entry in sorted(entries))
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        f"{body}\n</urlset>\n"
    )


# In a page's Markdown copy for agents (`*.llms.md`), Quarto writes the ORCID icon as an image held
# inside the link, as several kilobytes of base64. The link says the same in one word.
ORCID_ICON = re.compile(r"\[!\[[^\]]*\]\(data:[^)]*\)\]\((https://orcid\.org/[^)\s]+)\)")
DATA_IMAGE = re.compile(r"!\[([^\]]*)\]\(data:[^)]*\)")


def clean_markdown_copy(text: str) -> str:
    text = ORCID_ICON.sub(r"[ORCID](\1)", text)
    return DATA_IMAGE.sub(lambda m: m.group(1), text)


def run(site: Path, root: Path = ROOT) -> int:
    changed = 0
    for page in sorted(site.rglob("*.html")):
        text = page.read_text(encoding="utf-8")
        cleaned = clean_links(text)
        if cleaned != text:
            page.write_text(cleaned, encoding="utf-8")
            changed += 1
    for copy in sorted(site.rglob("*.llms.md")):
        text = copy.read_text(encoding="utf-8")
        cleaned = clean_markdown_copy(text)
        if cleaned != text:
            copy.write_text(cleaned, encoding="utf-8")
    sitemap = site / "sitemap.xml"
    if sitemap.exists():
        sitemap.write_text(clean_sitemap(sitemap.read_text(encoding="utf-8"), root), encoding="utf-8")
    return changed


def main() -> int:
    site = ROOT / os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "_site")
    changed = run(site)
    print(f"site_addresses: links made canonical in {changed} pages; sitemap rewritten")
    return 0


if __name__ == "__main__":
    sys.exit(main())
