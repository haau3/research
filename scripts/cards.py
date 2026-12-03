"""Draw the link cards a page shows when it is shared: one for the site and one for each note.

A card is an image 1200 by 630 pixels, the size LinkedIn, X and others show above a shared link. Each
is drawn from an HTML page in the site's palette and type and photographed by Chrome, on the computer
that writes a note, never in the build: the images are committed (`brand/card.png`, and `card.png`
in each note's folder), and the pages name them as `image` in their front matter.

    uv run python scripts/cards.py           # every card
    uv run python scripts/cards.py --check   # fail if a note has no card

Chrome is found where a Mac installs it; set CHROME to its path to use another copy.
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from site_addresses import front_matter  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
WIDTH, HEIGHT = 1200, 630
CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")

# _brand.yml's light palette, and the chart colours brand/light.scss gives the notes' diagrams.
CREAM, INK, BRICK, STONE, HAIRLINE = "#f8f7f2", "#201d1a", "#b15229", "#6e6962", "#e5e3de"
CHART = {"--chart-opus": "#b15229", "--chart-gemma": "#2f6aa3"}

FONTS = "\n".join(
    f'@font-face {{ font-family: "{name}"; src: url("{(ROOT / "brand" / "fonts" / file).as_uri()}") '
    f'format("woff2"); font-weight: 100 900; }}'
    for name, file in (("Fraunces", "Fraunces-latin.woff2"), ("Geist", "Geist-latin.woff2"))
)

STYLE = f"""
{FONTS}
* {{ box-sizing: border-box; margin: 0; }}
html, body {{ width: {WIDTH}px; height: {HEIGHT}px; overflow: hidden; }}
body {{ background: {CREAM}; color: {INK}; font-family: "Geist", sans-serif;
  {" ".join(f"{k}: {v};" for k, v in CHART.items())} }}
.card {{ position: relative; width: {WIDTH}px; height: {HEIGHT}px; padding: 64px 72px;
  display: flex; gap: 56px; border-top: 14px solid {BRICK}; }}
.words {{ flex: 1; display: flex; flex-direction: column; min-width: 0; }}
.brand {{ display: flex; align-items: center; gap: 16px; font-family: "Fraunces", serif;
  font-weight: 600; font-size: 34px; color: {INK}; }}
.brand img {{ width: 52px; height: 52px; }}
.eyebrow {{ margin-top: 44px; font-size: 24px; font-weight: 500; color: {BRICK};
  letter-spacing: 0.02em; }}
h1 {{ margin-top: 16px; font-family: "Fraunces", serif; font-weight: 600; line-height: 1.12;
  letter-spacing: -0.01em; }}
.foot {{ margin-top: auto; font-size: 24px; color: {STONE}; }}
.figure {{ width: 380px; flex: none; display: flex; align-items: center; justify-content: center;
  border-left: 2px solid {HAIRLINE}; padding-left: 40px; }}
.figure svg {{ width: 100%; height: auto; max-height: 470px; font-family: "Geist", sans-serif; }}
"""


def page(body: str) -> str:
    return f'<!doctype html><html lang="en"><head><meta charset="utf-8"><style>{STYLE}</style></head><body>{body}</body></html>'


def brand() -> str:
    mark = (ROOT / "brand" / "mark.png").as_uri()
    return f'<div class="brand"><img src="{mark}" alt="">haau3 Research</div>'


def site_card() -> str:
    return page(
        f'<div class="card"><div class="words">{brand()}'
        f'<h1 style="font-size: 76px; margin-top: 64px;">Open research on caregiving, with and without AI.</h1>'
        f'<p class="foot">research.haau3.com</p></div></div>'
    )


def title_size(title: str) -> int:
    """A title's type size, smaller as it grows, so a long one still fits in five lines."""
    for limit, size in ((60, 60), (90, 52), (120, 46), (150, 42)):
        if len(title) <= limit:
            return size
    return 38


def diagram(folder: Path) -> str:
    """The note's overview diagram, the SVG inside `_overview.md`, or nothing."""
    path = folder / "_overview.md"
    if not path.exists():
        return ""
    found = re.search(r"<svg\b.*?</svg>", path.read_text(encoding="utf-8"), re.S)
    return f'<div class="figure">{found.group(0)}</div>' if found else ""


def long_date(text: str) -> str:
    day = dt.date.fromisoformat(text)
    return f"{day:%B} {day.day}, {day.year}"


def note_card(folder: Path) -> str:
    fields = front_matter(folder / "index.qmd")
    # An apostrophe as the page shows it: Quarto turns a straight one inside a word into a curly one.
    title = re.sub(r"(?<=\w)'(?=\w)", "’", fields["title"])
    eyebrow = f"Note · {long_date(fields['date'])}" if fields.get("date") else "Note"
    return page(
        f'<div class="card"><div class="words">{brand()}'
        f'<p class="eyebrow">{html.escape(eyebrow)}</p>'
        f'<h1 style="font-size: {title_size(title)}px;">{html.escape(title)}</h1>'
        f'<p class="foot">Brian K. Fung · research.haau3.com</p></div>{diagram(folder)}</div>'
    )


def notes(root: Path = ROOT) -> list[Path]:
    return sorted(p.parent for p in (root / "notes").glob("*/index.qmd"))


def photograph(document: str, out: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "card.html"
        source.write_text(document, encoding="utf-8")
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                "--force-device-scale-factor=1",
                f"--window-size={WIDTH},{HEIGHT}",
                "--virtual-time-budget=3000",
                f"--screenshot={out}",
                source.as_uri(),
            ],
            check=True,
            capture_output=True,
        )


def png_size(path: Path) -> tuple[int, int]:
    """A PNG's width and height, read from its header."""
    data = path.read_bytes()[:24]
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError(f"{path} is not a PNG")
    return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")


def problems(root: Path = ROOT) -> list[str]:
    """Each card that is missing, the wrong size, or not named by its page."""
    found = []
    cards = [(root / "brand" / "card.png", None)] + [(f / "card.png", f / "index.qmd") for f in notes(root)]
    for card, source in cards:
        rel = card.relative_to(root)
        if not card.exists():
            found.append(f"{rel}: missing (run scripts/cards.py)")
            continue
        if png_size(card) != (WIDTH, HEIGHT):
            found.append(f"{rel}: {png_size(card)}, not {(WIDTH, HEIGHT)}")
        if source and front_matter(source).get("image") != "card.png":
            found.append(f"{source.relative_to(root)}: front matter does not name card.png as its image")
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="only check that every card exists")
    args = parser.parse_args()
    if not args.check:
        photograph(site_card(), ROOT / "brand" / "card.png")
        for folder in notes():
            photograph(note_card(folder), folder / "card.png")
    found = problems()
    for line in found:
        print(line, file=sys.stderr)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
