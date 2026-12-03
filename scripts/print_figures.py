"""Make a print copy of each note's diagram and chart, for the note's PDF.

A note's page draws its overview diagram (`_overview.md`) and its chart (`_chart.md`, from its
figures.py) as inline SVG that takes its colours from the page's stylesheet, so it follows light and
dark mode. A PDF has no stylesheet, and Typst leaves inline HTML out, so the PDF shows a copy of each
as an SVG file (`_overview.svg`, `_chart.svg` beside the note, never committed) with the light mode's
colours written in: the chart colours from brand/light.scss, the text in the palette's ink, and the
type in Geist, as on the page (scripts/print_fonts.py makes the copy of it the PDF reads).

The build runs it after every note's numbers (scripts/note_numbers.py) and before rendering.
Standard library only.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INK = "#201d1a"
FONT = "Geist, sans-serif"
SOURCES = ("_overview.md", "_chart.md")


def light_colours(root: Path = ROOT) -> dict[str, str]:
    """The chart colours light mode sets: `--chart-<key>: #hex;` in brand/light.scss."""
    text = (root / "brand" / "light.scss").read_text(encoding="utf-8")
    return dict(re.findall(r"(--chart-[\w-]+):\s*(#[0-9a-fA-F]{3,8})\s*;", text))


def printable(svg: str, colours: dict[str, str]) -> str:
    """The SVG with every colour and font it took from the page written in."""
    def colour(match: re.Match[str]) -> str:
        name = match.group(1)
        if name not in colours:
            raise ValueError(f"no light-mode colour for {name}")
        return colours[name]

    svg = re.sub(r"var\((--[\w-]+)\)", colour, svg)
    svg = svg.replace("currentColor", INK)
    svg = svg.replace('font-family="inherit"', f'font-family="{FONT}"')
    if 'xmlns="http://www.w3.org/2000/svg"' not in svg:
        svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    return svg


def inline_svg(markdown: str) -> str | None:
    found = re.search(r"<svg\b.*?</svg>", markdown, re.S)
    return found.group(0) if found else None


def run(root: Path = ROOT) -> list[Path]:
    colours = light_colours(root)
    written = []
    for folder in sorted(p.parent for p in (root / "notes").glob("*/index.qmd")):
        for name in SOURCES:
            source = folder / name
            if not source.exists():
                continue
            svg = inline_svg(source.read_text(encoding="utf-8"))
            if svg is None:
                continue
            out = folder / name.replace(".md", ".svg")
            out.write_text(printable(svg, colours) + "\n", encoding="utf-8")
            written.append(out)
    return written


def main() -> int:
    for path in run():
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
