"""A note's PDF shows print copies of its diagram and chart, with every colour and font the page's
stylesheet gave them written in.

    uv run python -m unittest discover -s tests -p test_print_figures.py
"""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import print_figures as pf  # noqa: E402

COLOURS = {"--chart-opus": "#b15229", "--chart-gemma": "#2f6aa3"}


class Printable(unittest.TestCase):
    def test_every_colour_and_font_from_the_page_is_written_in(self) -> None:
        svg = (
            '<svg viewBox="0 0 10 10" font-family="inherit"><rect style="stroke:var(--chart-opus)"/>'
            '<g fill="currentColor"><text>Opus</text></g><circle style="fill:var(--chart-gemma)"/></svg>'
        )
        out = pf.printable(svg, COLOURS)
        self.assertNotIn("var(", out)
        self.assertNotIn("currentColor", out)
        self.assertNotIn("inherit", out)
        self.assertIn("stroke:#b15229", out)
        self.assertIn("fill:#2f6aa3", out)
        self.assertIn(f'fill="{pf.INK}"', out)
        self.assertIn('xmlns="http://www.w3.org/2000/svg"', out)

    def test_a_colour_light_mode_does_not_set_stops_it(self) -> None:
        # The control: a chart asking for a colour brand/light.scss does not define.
        with self.assertRaises(ValueError):
            pf.printable('<svg><rect style="fill:var(--chart-other)"/></svg>', COLOURS)

    def test_the_light_colours_are_read_from_the_stylesheet(self) -> None:
        self.assertEqual(pf.light_colours(), COLOURS)


class Run(unittest.TestCase):
    def test_each_note_gets_a_copy_of_each_figure_it_has(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "brand").mkdir()
            (root / "brand" / "light.scss").write_text(":root {\n  --chart-opus: #b15229;\n}\n")
            for name in ("with-both", "with-none"):
                (root / "notes" / name).mkdir(parents=True)
                (root / "notes" / name / "index.qmd").write_text("---\ntitle: x\n---\n")
            fence = '```{=html}\n<svg font-family="inherit"><rect style="fill:var(--chart-opus)"/></svg>\n```\n'
            (root / "notes" / "with-both" / "_overview.md").write_text(fence)
            (root / "notes" / "with-both" / "_chart.md").write_text(fence)
            written = pf.run(root)
            self.assertEqual(
                [p.relative_to(root).as_posix() for p in written],
                ["notes/with-both/_overview.svg", "notes/with-both/_chart.svg"],
            )
            self.assertIn("#b15229", (root / "notes" / "with-both" / "_chart.svg").read_text())

    def test_every_note_shows_its_print_copies_in_its_pdf(self) -> None:
        for page in sorted(ROOT.glob("notes/*/index.qmd")):
            text = page.read_text()
            for name in ("_overview", "_chart"):
                if (page.parent / f"{name}.md").exists() or name == "_chart" and (page.parent / "figures.py").exists():
                    with self.subTest(note=page.parent.name, figure=name):
                        self.assertIn(f"]({name}.svg)", text)
                        self.assertIn(f"{{{{< include {name}.md >}}}}", text)


if __name__ == "__main__":
    unittest.main()
