"""Tests for the .msh scheme parser (manual.scheme)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _loader  # noqa: F401 - configures sys.path
from manual.parsing.scheme import (
    FieldDirective,
    MSHSyntaxError,
    StypeReference,
    load_msh,
    parse_msh,
)


class SchemeParserTests(unittest.TestCase):
    def test_load_common_msh(self) -> None:
        common_path = _loader.MANUALS_SRC / "schemes" / "common.msh"
        registry = load_msh(common_path)

        self.assertEqual(
            set(registry.stypes.keys()),
            {
                "constant",
                "sur",
                "item",
                "entry",
                "auto",
                "compound_entry",
                "tuple",
                "shelf",
                "scope",
            },
        )
        self.assertEqual(
            set(registry.datatypes.keys()),
            {"any", "str", "int", "boo", "rec", "arr"},
        )
        self.assertEqual(registry.enum_names["STRING"], "str")
        self.assertEqual(registry.enum_names["DICTIONARY"], "rec")
        self.assertEqual(registry.enum_names["LIST"], "arr")

        constant = registry.stypes["constant"]
        self.assertEqual(constant.structure, (FieldDirective(True, "VL"),))
        self.assertEqual(constant.emit, "value")
        self.assertFalse(constant.is_partitionable)

        auto_stype = registry.stypes["auto"]
        self.assertEqual(auto_stype.emit, "hoist")
        self.assertEqual(auto_stype.bind, ("OB",))

        tuple_stype = registry.stypes["tuple"]
        self.assertEqual(tuple_stype.emit, "struct")
        self.assertTrue(tuple_stype.is_locked)
        self.assertFalse(tuple_stype.is_partitionable)

        shelf = registry.stypes["shelf"]
        self.assertTrue(shelf.is_partitionable)
        self.assertTrue(shelf.allows_range)
        self.assertTrue(shelf.allows_deep)

        rec = registry.datatypes["rec"]
        self.assertEqual(rec.host_target, "dict")
        self.assertEqual(tuple(ref.name for ref in rec.stypes), ("auto", "shelf"))
        self.assertTrue(all(isinstance(ref, StypeReference) for ref in rec.stypes))
        self.assertEqual(rec.default, {})
        self.assertTrue(rec.has_default)

    def test_empty_schemes_parse_cleanly(self) -> None:
        scheme_path = _loader.MANUALS_SRC / "schemes" / "custom.msh"
        registry = load_msh(scheme_path)
        self.assertEqual(registry.stypes, {})
        self.assertEqual(registry.datatypes, {})
        self.assertEqual(registry.enum_names, {})

    def test_load_uncommon_msh(self) -> None:
        scheme_path = _loader.MANUALS_SRC / "schemes" / "uncommon.msh"
        registry = load_msh(scheme_path)
        self.assertIn("mold", registry.stypes)
        self.assertEqual(registry.stypes["mold"].emit, "matrix")
        for dt in ("box", "flo", "dob", "chr", "uni", "emp", "hex"):
            self.assertIn(dt, registry.datatypes)

    def test_forward_stype_reference_and_comments(self) -> None:
        source = """
        // Forward reference should resolve to the same canonical StypeDefinition
        set:
            outer, {&inner},
            inner, {!OB, &VL}
        ;
        dat:
            {'CUSTOM'}, cst, 'object', {&outer}
        ;
        """
        registry = parse_msh(source)
        outer_ref = registry.stypes["outer"].structure[0]
        self.assertIsInstance(outer_ref, StypeReference)
        self.assertIs(outer_ref.definition, registry.stypes["inner"])

    def test_skips_optional_file_metadata_section(self) -> None:
        source = """
        file:
            mat, &msh,
            core, True
        ;
        set:
            constant, {!OB, &VL}
        ;
        """
        registry = parse_msh(source)
        self.assertIn("constant", registry.stypes)

    def test_quoted_escapes_and_line_tracking(self) -> None:
        source = """
        set:
            constant, {!OB, &VL}
        ;
        dat:
            {'A\\'B'}, ab, 'str', {&constant}
        ;
        """
        registry = parse_msh(source)
        self.assertEqual(registry.datatypes["ab"].enum_names, ("A\\'B",))

    def test_unterminated_quote_raises(self) -> None:
        with self.assertRaises(MSHSyntaxError) as ctx:
            parse_msh("set: bad, {'unterminated;")
        self.assertIn("Unterminated quoted value", str(ctx.exception))

    def test_unsupported_section_raises(self) -> None:
        with self.assertRaises(MSHSyntaxError) as ctx:
            parse_msh("logic: x, {};")
        self.assertIn("Unsupported .msh section", str(ctx.exception))

    def test_duplicate_stype_raises(self) -> None:
        with self.assertRaises(MSHSyntaxError) as ctx:
            parse_msh("set: a, {&VL}, a, {&ID};")
        self.assertIn("Duplicate stype identifier", str(ctx.exception))

    def test_unknown_excluded_field_raises(self) -> None:
        with self.assertRaises(MSHSyntaxError) as ctx:
            parse_msh("set: bad, {!NOPE};")
        self.assertIn("Unknown excluded core field", str(ctx.exception))

    def test_unknown_stype_in_datatype_raises(self) -> None:
        with self.assertRaises(MSHSyntaxError) as ctx:
            parse_msh("dat: {'X'}, x, 'object', {&missing};")
        self.assertIn("unknown stype", str(ctx.exception))

    def test_duplicate_enum_alias_raises(self) -> None:
        source = """
        set:
            constant, {!OB, &VL}
        ;
        dat:
            {'SAME'}, a, 'int', {&constant},
            {'SAME'}, b, 'str', {&constant}
        ;
        """
        with self.assertRaises(MSHSyntaxError) as ctx:
            parse_msh(source)
        self.assertIn("Duplicate datatype enum reference", str(ctx.exception))

    def test_load_msh_rejects_wrong_extension(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "not_a_scheme.sma"
            bad.write_text("str, a, 'hi';", encoding="utf-8")
            with self.assertRaises(ValueError):
                load_msh(bad)


if __name__ == "__main__":
    unittest.main()
