"""Make the fonts a note's PDF is set in: fixed-weight TrueType copies of the site's own fonts.

The site sets its text in Geist, its headings in Fraunces and its code in Geist Mono, from the
variable WOFF2 files in brand/fonts. Typst, which makes each note's PDF, reads neither WOFF2 nor a
variable font's weights, so without these copies it falls back to its own serif. This writes, beside
those files and under the same licences (brand/fonts/OFL-*.txt, no reserved font names):

- Fraunces at weight 600, the headings' weight on the site, at optical size 24, a heading's size;
- Geist at 400 and 700, and each slanted 14 degrees for emphasis, which is what a browser draws
  for Geist's italic, since Geist has none;
- Geist Mono at 400.

Each copy keeps its family's name, so Typst finds it under the name the site's brand gives it. The
copies are committed and the build only reads them; run this again when a WOFF2 file changes:

    uv run --no-project --with 'fonttools[woff]==4.69.1' python -I scripts/print_fonts.py

Typst finds them because Quarto gives it brand/fonts, where the site's brand keeps its fonts. Only
making them needs fontTools, so the list of copies can be read without it.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fontTools.ttLib import TTFont

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "brand" / "fonts"
SLANT = 14  # degrees, CSS's angle for a synthesized oblique

# (source, family, weight, axes, slanted, the file's style name)
COPIES = [
    ("Fraunces-latin.woff2", "Fraunces", 600, {"wght": 600, "opsz": 24, "SOFT": 0}, False, "SemiBold"),
    ("Geist-latin.woff2", "Geist", 400, {"wght": 400}, False, "Regular"),
    ("Geist-latin.woff2", "Geist", 700, {"wght": 700}, False, "Bold"),
    ("Geist-latin.woff2", "Geist", 400, {"wght": 400}, True, "Italic"),
    ("Geist-latin.woff2", "Geist", 700, {"wght": 700}, True, "BoldItalic"),
    ("GeistMono-latin.woff2", "Geist Mono", 400, {"wght": 400}, False, "Regular"),
]


def postscript_name(family: str, style: str) -> str:
    """A copy's PostScript name, which is also its file's name and the name a PDF embeds it under."""
    return f"{family.replace(' ', '')}-{style}"


# Every font a note's PDF may be set in; scripts/check_site.py refuses any other.
NAMES = frozenset(postscript_name(family, style) for _, family, _, _, _, style in COPIES)


def slant(font: TTFont, degrees: float) -> None:
    """Lean every glyph's outline by `degrees` about the baseline, as a browser's oblique does."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    from fontTools.pens.transformPen import TransformPen
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    glyphs = font.getGlyphSet()
    glyf, hmtx = font["glyf"], font["hmtx"]
    skew = (1, 0, math.tan(math.radians(degrees)), 1, 0, 0)
    for name in font.getGlyphOrder():
        recording = DecomposingRecordingPen(glyphs)
        glyphs[name].draw(recording)
        pen = TTGlyphPen(None)
        recording.replay(TransformPen(pen, skew))
        glyph = pen.glyph()
        glyph.recalcBounds(glyf)
        glyf[name] = glyph
        advance, _ = hmtx[name]
        hmtx[name] = (advance, getattr(glyph, "xMin", 0))
    font["post"].italicAngle = -degrees


def name_it(font: TTFont, family: str, weight: int, slanted: bool, style: str) -> None:
    """One family name, the weight and the italic flags Typst picks a face by, and unique names."""
    bold, italic = weight >= 700, slanted
    subfamily = {(False, False): "Regular", (True, False): "Bold", (False, True): "Italic", (True, True): "Bold Italic"}[
        (bold, italic)
    ]
    postscript = postscript_name(family, style)
    table = font["name"]
    table.names = [n for n in table.names if n.nameID not in (1, 2, 3, 4, 6, 16, 17, 25)]
    for name_id, value in {1: family, 2: subfamily, 3: f"{postscript};print", 4: f"{family} {style}", 6: postscript}.items():
        table.setName(value, name_id, 3, 1, 0x409)
        table.setName(value, name_id, 1, 0, 0)
    os2 = font["OS/2"]
    os2.usWeightClass = weight
    os2.fsSelection = (os2.fsSelection & ~0b1100001) | (1 if italic else 0) | (0b100000 if bold else 0)
    if not bold and not italic:
        os2.fsSelection |= 0b1000000
    font["head"].macStyle = (1 if bold else 0) | (2 if italic else 0)


def copy(source: str, family: str, weight: int, axes: dict[str, float], slanted: bool, style: str) -> Path:
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer

    # The source's own timestamp, so making a copy again gives the same file.
    font = TTFont(FONTS / source, recalcTimestamp=False)
    font = instancer.instantiateVariableFont(font, axes)
    font.flavor = None
    if slanted:
        slant(font, SLANT)
    name_it(font, family, weight, slanted, style)
    out = FONTS / f"{postscript_name(family, style)}.ttf"
    font.save(out)
    return out


def main() -> int:
    for spec in COPIES:
        print(f"wrote {copy(*spec).relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
