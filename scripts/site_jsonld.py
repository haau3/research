"""Structured data (schema.org JSON-LD) for every page, written after each render.

Every page gets one block, `<script type="application/ld+json" id="site-jsonld">`, holding the site
(WebSite), haau3 Research and haau3 (Organization), and its author (Person), each under a fixed `@id`,
then the page's own node:

- a note: a ScholarlyArticle, and a Dataset for its run logs and results, which makes the data
  eligible for Google's Dataset Search;
- a concept page: an Article;
- About: an AboutPage;
- the Library's front page: a Dataset for `library/references.json`, which the site serves.

The person is Brian K. Fung, under the `@id` of his own site, www.briankfung.com, which keeps the
node: every site he owns emits it in full and links back there. `brand/person.json` is a copy of it,
made by copying the node from that site's JSON-LD; copy it again when it changes there.

What a page says about itself is read from the page Quarto wrote (its title, description, canonical
address, dates, DOI and link-card image), so it cannot drift from what the page shows. Standard
library only; it can run any number of times.
"""

from __future__ import annotations

import html
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_addresses import front_matter, page_date  # noqa: E402

SITE = "https://research.haau3.com"
REPOSITORY = "https://github.com/haau3/research"
ROOT = Path(__file__).resolve().parent.parent
LICENSE = "https://creativecommons.org/licenses/by/4.0/"

WEBSITE_ID = f"{SITE}/#website"
RESEARCH_ID = f"{SITE}/#organization"
HAAU3_ID = "https://haau3.com/#organization"
PERSON_ID = "https://www.briankfung.com/#person"

BLOCK = re.compile(r'\n?<script type="application/ld\+json" id="site-jsonld">.*?</script>', re.S)


def person() -> dict[str, Any]:
    return json.loads((ROOT / "brand" / "person.json").read_text(encoding="utf-8"))


def site_nodes() -> list[dict[str, Any]]:
    return [
        {
            "@type": "WebSite",
            "@id": WEBSITE_ID,
            "url": f"{SITE}/",
            "name": "haau3 Research",
            "description": "Open research on caregiving, with and without AI.",
            "inLanguage": "en",
            "publisher": {"@id": RESEARCH_ID},
        },
        {
            "@type": "Organization",
            "@id": RESEARCH_ID,
            "name": "haau3 Research",
            "url": f"{SITE}/",
            "description": "Open research on caregiving, with and without AI.",
            "parentOrganization": {"@id": HAAU3_ID},
            "founder": {"@id": PERSON_ID},
            "sameAs": [REPOSITORY],
        },
        {"@type": "Organization", "@id": HAAU3_ID, "name": "haau3", "url": "https://haau3.com/"},
        person(),
    ]


def meta(page: str, name: str) -> str | None:
    """A `<meta name=...>` or `<meta property=...>` value from a rendered page."""
    found = re.search(rf'<meta (?:name|property)="{re.escape(name)}" content="([^"]*)"', page)
    return html.unescape(found.group(1)) if found else None


def canonical(page: str) -> str | None:
    found = re.search(r'<link rel="canonical" href="([^"]*)"', page)
    return found.group(1) if found else None


def heading(page: str) -> str | None:
    """The page's visible title, its h1."""
    found = re.search(r'<h1 class="title"[^>]*>(.*?)</h1>', page, re.S)
    if not found:
        return None
    return html.unescape(re.sub(r"<[^>]+>", "", found.group(1))).strip()


def doi(page: str) -> dict[str, Any]:
    value = meta(page, "citation_doi")
    if not value:
        return {}
    return {
        "identifier": {"@type": "PropertyValue", "propertyID": "DOI", "value": value, "url": f"https://doi.org/{value}"},
        "sameAs": f"https://doi.org/{value}",
    }


def common(page: str, url: str) -> dict[str, Any]:
    node: dict[str, Any] = {
        "url": url,
        "inLanguage": "en",
        "isPartOf": {"@id": WEBSITE_ID},
        "publisher": {"@id": RESEARCH_ID},
    }
    if description := meta(page, "description") or meta(page, "og:description"):
        node["description"] = description
    if image := meta(page, "og:image"):
        node["image"] = image
    return node


def note_nodes(page: str, url: str, folder: Path) -> list[dict[str, Any]]:
    title = meta(page, "citation_title") or heading(page) or ""
    published = meta(page, "citation_publication_date") or meta(page, "dcterms.date")
    modified = page_date(front_matter(folder / "index.qmd"))
    article: dict[str, Any] = {
        "@type": "ScholarlyArticle",
        "@id": f"{url}#article",
        "headline": title,
        "name": title,
        **common(page, url),
        "mainEntityOfPage": url,
        "author": {"@id": PERSON_ID},
        "license": LICENSE,
        "isAccessibleForFree": True,
        **doi(page),
    }
    if published:
        article["datePublished"] = published
    if keywords := meta(page, "keywords"):
        article["keywords"] = keywords
    if modified and modified != published:
        article["dateModified"] = modified
    logs = sorted((folder / "logs").glob("*.eval")) if (folder / "logs").is_dir() else []
    about_note = common(page, url).get("description", "")
    dataset: dict[str, Any] = {
        "@type": "Dataset",
        "@id": f"{url}#data",
        "name": f"Run logs and results: {title}",
        "description": (
            f"The run logs and the results computed from them behind the haau3 Research note "
            f"“{title}”, published with the note under CC BY 4.0. {about_note}"
        ).strip(),
        "url": url,
        "creator": {"@id": PERSON_ID},
        "publisher": {"@id": RESEARCH_ID},
        "license": LICENSE,
        "isAccessibleForFree": True,
        "subjectOf": {"@id": f"{url}#article"},
        "isPartOf": {"@id": WEBSITE_ID},
        **doi(page),
    }
    if published:
        dataset["datePublished"] = published
    relative = f"notes/{folder.name}"
    if logs:
        dataset["distribution"] = [
            {
                "@type": "DataDownload",
                "name": log.name,
                "contentUrl": f"{REPOSITORY}/raw/main/{relative}/logs/{log.name}",
                "encodingFormat": "application/zip",
            }
            for log in logs
        ]
    return [article, dataset]


def concept_nodes(page: str, url: str, source: Path) -> list[dict[str, Any]]:
    title = heading(page) or ""
    node: dict[str, Any] = {
        "@type": "Article",
        "@id": f"{url}#article",
        "headline": title,
        "name": title,
        **common(page, url),
        "mainEntityOfPage": url,
        "author": {"@id": PERSON_ID},
        "license": LICENSE,
        "isAccessibleForFree": True,
    }
    if modified := page_date(front_matter(source)):
        node["dateModified"] = modified
    return [node]


def about_nodes(page: str, url: str) -> list[dict[str, Any]]:
    return [{"@type": "AboutPage", "@id": url, "name": heading(page) or "", **common(page, url), "about": {"@id": RESEARCH_ID}}]


def library_nodes(page: str, url: str) -> list[dict[str, Any]]:
    return [
        {
            "@type": "Dataset",
            "@id": f"{url}#data",
            "name": "haau3 Research Library: research on caregiving",
            "description": (
                "Every entry in the haau3 Research Library: published research on caregiving, each "
                "with a summary in our own words, its themes, the kind of evidence, who was studied "
                "and whether it was peer reviewed, in CSL-JSON, the format reference managers such as "
                "Zotero import. The summaries and fields are ours, under CC BY 4.0; no abstract is copied."
            ),
            "url": url,
            "creator": {"@id": RESEARCH_ID},
            "publisher": {"@id": RESEARCH_ID},
            "license": LICENSE,
            "isAccessibleForFree": True,
            "isPartOf": {"@id": WEBSITE_ID},
            "distribution": [
                {
                    "@type": "DataDownload",
                    "contentUrl": f"{SITE}/library/references.json",
                    "encodingFormat": "application/vnd.citationstyles.csl+json",
                }
            ],
        }
    ]


def page_nodes(relative: str, page: str, root: Path = ROOT) -> list[dict[str, Any]]:
    """The page's own nodes, from where it sits in the site."""
    url = canonical(page)
    if not url:
        return []
    parts = relative.split("/")
    if len(parts) == 3 and parts[0] == "notes" and parts[2] == "index.html":
        return note_nodes(page, url, root / "notes" / parts[1])
    if len(parts) == 3 and parts[0] == "concepts" and parts[2] == "index.html":
        return concept_nodes(page, url, root / "concepts" / parts[1] / "index.qmd")
    if relative == "about.html":
        return about_nodes(page, url)
    if relative == "library/index.html":
        return library_nodes(page, url)
    return []


def block(nodes: list[dict[str, Any]]) -> str:
    graph = {"@context": "https://schema.org", "@graph": nodes}
    text = json.dumps(graph, indent=2, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json" id="site-jsonld">\n{text}\n</script>'


def with_jsonld(relative: str, page: str, root: Path = ROOT) -> str:
    """The page with its site-jsonld block, replacing any earlier one, at the end of its head."""
    page = BLOCK.sub("", page)
    script = block(site_nodes() + page_nodes(relative, page, root))
    return page.replace("</head>", f"{script}\n</head>", 1)


def run(site: Path, root: Path = ROOT) -> int:
    written = 0
    for path in sorted(site.rglob("*.html")):
        relative = path.relative_to(site).as_posix()
        page = path.read_text(encoding="utf-8")
        if "</head>" not in page:
            continue
        updated = with_jsonld(relative, page, root)
        if updated != page:
            path.write_text(updated, encoding="utf-8")
            written += 1
    return written


def main() -> int:
    site = ROOT / os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "_site")
    print(f"site_jsonld: structured data written to {run(site)} pages")
    return 0


if __name__ == "__main__":
    sys.exit(main())
