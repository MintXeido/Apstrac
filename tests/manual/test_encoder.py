"""Tests for configurable Manual encoding and literalization preservation."""

from __future__ import annotations

import unittest

import _loader  # noqa: F401 - configures sys.path
from manual import ComplexManual, EncodingConfig, SimpleManual, interpret_sma


class ManualEncodingTests(unittest.TestCase):
    def test_default_preserves_original_source_and_literalization(self) -> None:
        source = (
            "file:\n"
            "    overflowing, true;\n"
            "// Keep this comment\n"
            "int:\n"
            "    a, 1,\n"
            "    b, 2;\n"
            "arr[int], nums, { 1, 2, 3 };\n"
        )
        m = SimpleManual(source)
        self.assertEqual(m.encoding_config.mode, "preserve")
        self.assertEqual(m.encoding_config.container_style, "preserve")
        self.assertEqual(m.encode(), source)

    def test_preserve_can_strip_comments_after_construction(self) -> None:
        source = "// header\nstr, name, \"Apstrac\"; // trailing\n"
        m = SimpleManual(source)
        m.configure_encoding(preserve_comments=False)
        self.assertEqual(m.encode(), 'str, name, "Apstrac";\n')

    def test_explicit_mode_and_round_trip(self) -> None:
        m = SimpleManual(
            """
            int:
                a, 1,
                b, 2;
            arr[int], nums, { 3, 4 };
            rec[str], info, { key, "val" };
            """
        )
        m.configure_encoding(mode="explicit", container_style="colon")
        encoded = m.encode()
        self.assertIn("int, a, 1;", encoded)
        self.assertIn("arr, nums:", encoded)
        self.assertIn("rec, info:", encoded)
        self.assertEqual(interpret_sma(encoded), m.content)

    def test_partitioned_and_auto_modes_with_brace_style(self) -> None:
        m = SimpleManual(
            """
            str, first, "hello";
            str, second, "world";
            int, count, 7;
            arr, nums: int, 1, int, 2;
            rec, scores: int, math, 95, int, art, 88;
            """
        )
        m.configure_encoding(mode="auto", container_style="brace")
        encoded = m.encode()
        self.assertIn("str:\n", encoded)
        self.assertIn("arr[int], nums, {", encoded)
        self.assertIn("rec[int], scores, {", encoded)
        self.assertEqual(interpret_sma(encoded), m.content)

    def test_one_off_encode_override_does_not_mutate_config(self) -> None:
        source = 'str, x, "hi";\n'
        m = SimpleManual(source)
        out = m.encode(mode="auto")
        self.assertIn("str:\n", out)
        self.assertEqual(m.encoding_config.mode, "preserve")
        self.assertEqual(m.encode(), source)

    def test_complex_manual_supports_encoding_config(self) -> None:
        source = '// cma comment\nstr, title, "Demo";\n'
        cm = ComplexManual(source)
        self.assertEqual(cm.encoding_config.mode, "preserve")
        self.assertEqual(cm.encode(), source)
        cm.configure_encoding(preserve_comments=False)
        self.assertEqual(cm.encode(), 'str, title, "Demo";\n')

    def test_invalid_encoding_config_raises(self) -> None:
        with self.assertRaises(ValueError):
            EncodingConfig(mode="invalid")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            EncodingConfig(container_style="invalid")  # type: ignore[arg-type]
        with self.assertRaises(ValueError):
            EncodingConfig(indent=-1)


if __name__ == "__main__":
    unittest.main()
