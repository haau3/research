"""Every note has its link card, the site has its own, each is 1200 by 630 pixels, and each note's
front matter names its card as its image.

    uv run python -m unittest discover -s tests -p test_cards.py
"""

from __future__ import annotations

import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cards  # noqa: E402


def png(width: int, height: int) -> bytes:
    """The smallest PNG header that says its size, which is all png_size reads."""
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    chunk = struct.pack(">I", len(ihdr)) + b"IHDR" + ihdr + struct.pack(">I", zlib.crc32(b"IHDR" + ihdr))
    return b"\x89PNG\r\n\x1a\n" + chunk


class TheCards(unittest.TestCase):
    def test_every_card_is_there_and_named(self) -> None:
        self.assertEqual(cards.problems(), [])

    def test_a_missing_wrong_or_unnamed_card_is_named(self) -> None:
        # The controls: a note with no card, a site card of the wrong size, and a card no page names.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "brand").mkdir()
            (root / "brand" / "card.png").write_bytes(png(1200, 600))
            for name, image in (("first", "image: card.png\n"), ("second", "")):
                (root / "notes" / name).mkdir(parents=True)
                (root / "notes" / name / "index.qmd").write_text(f"---\ntitle: {name}\n{image}---\n")
            (root / "notes" / "second" / "card.png").write_bytes(png(1200, 630))
            self.assertEqual(
                cards.problems(root),
                [
                    "brand/card.png: (1200, 600), not (1200, 630)",
                    "notes/first/card.png: missing (run scripts/cards.py)",
                    "notes/second/index.qmd: front matter does not name card.png as its image",
                ],
            )

    def test_a_longer_title_is_set_smaller(self) -> None:
        sizes = [cards.title_size("x" * n) for n in (40, 80, 110, 140, 200)]
        self.assertEqual(sizes, sorted(sizes, reverse=True))
        self.assertEqual(len(set(sizes)), 5)

    def test_a_note_card_holds_its_title_and_diagram(self) -> None:
        folder = ROOT / "notes" / "healthbench-expertise-tailored"
        document = cards.note_card(folder)
        self.assertIn("HealthBench’s expertise-tailored communication", document)
        self.assertIn("<svg", document)
        self.assertIn("Note · November 25, 2026", document)


if __name__ == "__main__":
    unittest.main()
