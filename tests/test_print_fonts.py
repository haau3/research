"""A note's PDF is set in the site's own fonts: a committed TrueType copy of each, at a fixed weight,
under the name the site's brand gives its family, with its licence beside it.

    uv run python -m unittest discover -s tests -p test_print_fonts.py
"""

from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import print_fonts as pf  # noqa: E402

FONTS = ROOT / "brand" / "fonts"


def tables(data: bytes) -> dict[str, bytes]:
    """A TrueType file's tables by tag, read from its table directory."""
    if data[:4] != b"\x00\x01\x00\x00":
        raise ValueError("not a TrueType file")
    (count,) = struct.unpack(">H", data[4:6])
    out = {}
    for i in range(count):
        tag, _, offset, length = struct.unpack(">4sIII", data[12 + 16 * i : 28 + 16 * i])
        out[tag.decode("latin-1")] = data[offset : offset + length]
    return out


def family(name_table: bytes) -> str:
    """The Windows family name (name ID 1) from a `name` table."""
    _, count, strings = struct.unpack(">HHH", name_table[:6])
    for i in range(count):
        platform, _, _, name_id, length, offset = struct.unpack(">6H", name_table[6 + 12 * i : 18 + 12 * i])
        if platform == 3 and name_id == 1:
            return name_table[strings + offset : strings + offset + length].decode("utf-16-be")
    raise ValueError("no family name")


class TheCopies(unittest.TestCase):
    def test_each_copy_is_a_fixed_weight_truetype_font_under_its_familys_name(self) -> None:
        for source, family_name, weight, _, slanted, style in pf.COPIES:
            path = FONTS / f"{pf.postscript_name(family_name, style)}.ttf"
            with self.subTest(font=path.name):
                found = tables(path.read_bytes())
                self.assertNotIn("fvar", found, "a variable font, whose weights Typst does not read")
                self.assertEqual(family(found["name"]), family_name)
                (weight_class,) = struct.unpack(">H", found["OS/2"][4:6])
                self.assertEqual(weight_class, weight)
                (angle,) = struct.unpack(">i", found["post"][4:8])
                self.assertEqual(angle != 0, slanted)
                self.assertTrue((FONTS / source).exists(), f"its source {source}")

    def test_each_family_has_its_licence_beside_it(self) -> None:
        for family_name in {family_name for _, family_name, *_ in pf.COPIES}:
            with self.subTest(family=family_name):
                self.assertTrue((FONTS / f"OFL-{family_name.replace(' ', '')}.txt").exists())

    def test_the_families_are_the_ones_the_sites_brand_names(self) -> None:
        brand = (ROOT / "_brand.yml").read_text()
        for family_name in {family_name for _, family_name, *_ in pf.COPIES}:
            with self.subTest(family=family_name):
                self.assertIn(f"- family: {family_name}\n", brand)

    def test_the_names_a_pdf_may_embed_are_the_copies(self) -> None:
        self.assertEqual(
            pf.NAMES,
            {"Fraunces-SemiBold", "Geist-Regular", "Geist-Bold", "Geist-Italic", "Geist-BoldItalic", "GeistMono-Regular"},
        )

    def test_a_variable_or_web_font_is_told_apart(self) -> None:
        # The controls: the site's own WOFF2 file is no TrueType file, and a directory listing `fvar`
        # is read as variable.
        with self.assertRaises(ValueError):
            tables((FONTS / "Geist-latin.woff2").read_bytes())
        directory = b"\x00\x01\x00\x00" + struct.pack(">HHHH", 1, 16, 0, 0) + struct.pack(">4sIII", b"fvar", 0, 28, 0)
        self.assertIn("fvar", tables(directory))


class TheNotesPdf(unittest.TestCase):
    def test_every_note_includes_the_pdfs_text_rules(self) -> None:
        for page in sorted(ROOT.glob("notes/*/index.qmd")):
            with self.subTest(note=page.parent.name):
                self.assertIn("      file: ../../brand/print.typ\n", page.read_text())

    def test_the_text_rules_set_paragraphs_lists_and_table_cells_ragged(self) -> None:
        rules = (ROOT / "brand" / "print.typ").read_text()
        for element in ("par", "list", "enum", "table.cell"):
            with self.subTest(element=element):
                self.assertIn(f"#show {element}: set par(justify: false)\n", rules)


if __name__ == "__main__":
    unittest.main()
