"""Tests for uncommon.msh datatypes (flo, dob, chr, uni, emp, hex, box) and mold stype."""

from __future__ import annotations

import unittest

import _loader  # noqa: F401 - configures sys.path
from manual import (
    ComplexManual,
    ManualDataError,
    interpret_cma,
    load_msh,
)

UNCOMMON_MSH = _loader.MANUALS_SRC / "schemes" / "uncommon.msh"
MOLD_EXAMPLE = _loader.REPO_ROOT / "samples" / "manuals" / "simple" / "moldExample.sma"


class UncommonTypesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.registry = load_msh(UNCOMMON_MSH)

    def test_uncommon_scalar_datatypes(self) -> None:
        source = """
        flo, pi, 3.14;
        dob, precise, 2.718281828459;
        chr, letter, 'A';
        uni, count, 42;
        emp, nothing, ignored;
        hex, mask1, 0xFF;
        hex, mask2, #1A;
        hex, mask3, 0f;
        """
        data = interpret_cma(source, registry=self.registry)
        self.assertAlmostEqual(data["pi"], 3.14)
        self.assertAlmostEqual(data["precise"], 2.718281828459)
        self.assertEqual(data["letter"], "A")
        self.assertEqual(data["count"], 42)
        self.assertIsNone(data["nothing"])
        self.assertEqual(data["mask1"], 255)
        self.assertEqual(data["mask2"], 26)
        self.assertEqual(data["mask3"], 15)

    def test_uncommon_defaults(self) -> None:
        source = """
        flo, f;
        dob, d;
        chr, c;
        uni, u;
        emp, e;
        hex, h;
        box, b;
        """
        data = interpret_cma(source, registry=self.registry)
        self.assertEqual(data["f"], 0.0)
        self.assertEqual(data["d"], 0.0)
        self.assertEqual(data["c"], "")
        self.assertEqual(data["u"], 0)
        self.assertIsNone(data["e"])
        self.assertEqual(data["h"], 0)
        self.assertEqual(data["b"], [])

    def test_uncommon_strict_validation(self) -> None:
        with self.assertRaises(ManualDataError):
            interpret_cma("chr, bad, 'AB';", registry=self.registry)
        with self.assertRaises(ManualDataError):
            interpret_cma("uni, bad, -1;", registry=self.registry)
        with self.assertRaises(ManualDataError):
            interpret_cma("hex, bad, 'ZZZ';", registry=self.registry)
        with self.assertRaises(ManualDataError):
            interpret_cma("flo, bad, nope;", registry=self.registry)

    def test_mold_example_file(self) -> None:
        cm = ComplexManual(str(MOLD_EXAMPLE), schemes=[UNCOMMON_MSH])
        expected = [
            ["A", "B", "C"],
            [4, 8, 2],
            [True, False, False],
        ]
        self.assertEqual(cm["myBox1"], expected)
        self.assertEqual(cm["myBox1Partitioned"], expected)


if __name__ == "__main__":
    unittest.main()
