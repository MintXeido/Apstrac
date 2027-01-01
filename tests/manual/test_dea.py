"""Tests for the .dea v2 parser, runner, and ManualDEA integration."""

from __future__ import annotations

import unittest

import _loader  # noqa: F401 - configures sys.path
from manual import (
    DEFAULT_DEA_PATH,
    ComplexManual,
    DEASyntaxError,
    ManualDEA,
    ManualDEADecodeError,
    ManualVariantType,
    SimpleManual,
    load_dea,
    parse_dea,
)


class DEATests(unittest.TestCase):
    def setUp(self) -> None:
        ManualDEA.clear_custom()

    def tearDown(self) -> None:
        ManualDEA.clear_custom()

    def test_load_default_dea(self) -> None:
        dea = load_dea(DEFAULT_DEA_PATH)
        self.assertEqual(dea.ini["accept"], ["sma", "cma"])
        self.assertTrue(dea.dec["pre"]["normalize_newlines"])
        self.assertTrue(dea.dec["mid"]["parse"])
        self.assertEqual(dea.enc["mid"]["mode"], "preserve")
        self.assertEqual(dea.enc["mid"]["container_style"], "preserve")

    def test_default_dea_decode_and_encode_preserve(self) -> None:
        source = 'str, b, "second";\nstr, a, "first";\n'
        decoded = ManualDEA.decode(source, "default.dea")
        self.assertEqual(decoded, {"b": "second", "a": "first"})

        m = SimpleManual(source)
        self.assertEqual(ManualDEA.encode(m, "default.dea"), source)

    def test_custom_dea_extending_default_auto_minified_sorted(self) -> None:
        ManualDEA.include(
            """
            use: 'default.dea';
            dec:
                pos, { sort_keys, True }
            ;
            enc:
                pre, { sort_keys, True },
                mid, { mode, auto, container_style, brace },
                pos, { minify, True, trailing_newline, True }
            ;
            """,
            name="compact",
        )
        source = 'str, z, "last";\nstr, a, "first";\n'
        decoded = ManualDEA.decode(source, "compact")
        self.assertEqual(list(decoded.keys()), ["a", "z"])

        encoded = ManualDEA.encode(decoded, "compact")
        self.assertIn("str:", encoded)
        self.assertNotIn("\n    ", encoded)
        self.assertTrue(encoded.endswith("\n"))

    def test_dea_hooks_run_in_pipeline(self) -> None:
        ManualDEA.register_hook("strip_prefix", lambda s: s.removeprefix("CUSTOM:"))
        ManualDEA.register_hook("add_prefix", lambda s: "CUSTOM:" + s)
        ManualDEA.include(
            """
            use: 'default.dea';
            dec:
                pre, { hook, 'strip_prefix' }
            ;
            enc:
                pos, { hook, 'add_prefix', trailing_newline, False }
            ;
            """,
            name="prefixed",
        )
        decoded = ManualDEA.decode('CUSTOM:int, n, 7;', "prefixed")
        self.assertEqual(decoded, {"n": 7})
        encoded = ManualDEA.encode(decoded, "prefixed")
        self.assertTrue(encoded.startswith("CUSTOM:"))

    def test_dea_rejects_unaccepted_variant(self) -> None:
        ManualDEA.include(
            """
            ini: accept, { &cma };
            dec: mid, { parse, True };
            """,
            name="cma_only",
        )
        with self.assertRaises(ManualDEADecodeError):
            ManualDEA.decode("str, x, 'hi';", "cma_only", variant=ManualVariantType.SIMPLE)

        cm = ComplexManual("str, x, 'hi';")
        self.assertEqual(ManualDEA.decode(cm, "cma_only"), {"x": "hi"})

    def test_invalid_dea_section_raises(self) -> None:
        with self.assertRaises(DEASyntaxError):
            parse_dea("bogus: x, 1;")


if __name__ == "__main__":
    unittest.main()
