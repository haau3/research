"""What a note's own Zenodo record would say, built from the note, and printed. Nothing is sent.

Today a note's DOI is the release of this whole repository, which Zenodo describes as software called
"haau3 Research", so the indexes that read Zenodo (DataCite, OpenAlex, ORCID, Google Scholar) never
see the note's own title, and its author has no ORCID iD there. A record of its own, typed as a
report, carries the note's title, abstract and date, its author with his ORCID iD (DataCite reads
ORCID iDs from creators only, so an iD there reaches his ORCID record once he allows DataCite to add
works), its licence, its page, its PDF, and the release that holds its code and run logs.

    uv run python scripts/zenodo_note.py healthbench-expertise-tailored

prints the metadata in the shape of Zenodo's deposit API, and the file the record would hold. How and
when a record is made is decided on its own; this script only shows what it would say.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
SITE = "https://research.haau3.com"
REPOSITORY = "https://github.com/haau3/research"


def note_front_matter(folder: Path) -> dict[str, Any]:
    text = (folder / "index.qmd").read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        raise ValueError(f"{folder.name}: no front matter")
    return yaml.safe_load(text[4 : text.index("\n---", 4)])


def creators(citation: dict[str, Any]) -> list[dict[str, str]]:
    """The citation file's authors as Zenodo's creators: "Family, Given", affiliation, bare ORCID iD."""
    out = []
    for author in citation["authors"]:
        creator = {"name": f"{author['family-names']}, {author['given-names']}"}
        if author.get("affiliation"):
            creator["affiliation"] = author["affiliation"]
        if author.get("orcid"):
            creator["orcid"] = author["orcid"].removeprefix("https://orcid.org/")
        out.append(creator)
    return out


def metadata(folder: Path, root: Path = ROOT) -> dict[str, Any]:
    note = note_front_matter(folder)
    citation = yaml.safe_load((root / "CITATION.cff").read_text(encoding="utf-8"))
    slug = folder.name
    page = f"{SITE}/notes/{slug}/"
    date = note["date"]
    related = [
        {"identifier": page, "relation": "isIdenticalTo", "resource_type": "publication-report", "scheme": "url"},
        {"identifier": f"{REPOSITORY}/tree/main/notes/{slug}", "relation": "isSupplementedBy", "scheme": "url"},
    ]
    if note.get("doi"):
        related.append(
            {"identifier": note["doi"], "relation": "isSupplementedBy", "resource_type": "software", "scheme": "doi"}
        )
    return {
        "upload_type": "publication",
        "publication_type": "report",
        "title": note["title"],
        "publication_date": date.isoformat() if hasattr(date, "isoformat") else str(date),
        "description": f"<p>{note['description']}</p><p>Published at <a href=\"{page}\">{page}</a>, with its code and run logs.</p>",
        "creators": creators(citation),
        "access_right": "open",
        "license": "cc-by-4.0",
        "language": "eng",
        # The note's own keywords, or the site's when it gives none.
        "keywords": list(note.get("keywords") or citation.get("keywords", [])),
        "related_identifiers": related,
    }


def pdf(folder: Path) -> str:
    return f"_site/notes/{folder.name}/{folder.name}.pdf"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("note", help="the note's folder name under notes/")
    args = parser.parse_args()
    folder = ROOT / "notes" / args.note
    if not (folder / "index.qmd").exists():
        print(f"no note called {args.note}", file=sys.stderr)
        return 1
    print(json.dumps({"metadata": metadata(folder), "file": pdf(folder)}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
