"""Tests for the migrated Apstrac Snake manual package."""

from __future__ import annotations

import unittest

import _loader  # noqa: F401 - configures sys.path
from manual import (
    ComplexManual,
    ContentStringType,
    ManualCoreError,
    ManualDataType,
    ManualFormatError,
    ManualLogType,
    ManualLogs,
    ManualObjectError,
    ManualPartitionError,
    ManualProcess,
    ManualScheme,
    ManualSyntaxWarning,
    ManualUnknownError,
    ManualVariantType,
    SimpleManual,
    load_core_schemes,
)
from manual.dea import idea


class SupportingModuleTests(unittest.TestCase):
    def test_enums_members(self) -> None:
        self.assertEqual(
            {m.name for m in ContentStringType}, {"LITERAL", "FILE", "SCRIPT"}
        )
        self.assertEqual(
            {m.name for m in ManualVariantType}, {"SCHEME", "SIMPLE", "COMPLEX"}
        )
        self.assertEqual(
            {m.name for m in ManualLogType},
            {"GENERAL", "PROCESS", "SUCCESS", "FAILURE", "WARNING"},
        )

    def test_error_and_warning_formatting(self) -> None:
        err = ManualFormatError(errorCode=7, message="bad format")
        self.assertTrue(err.errorCode.endswith("7"))
        self.assertIn("bad format", str(err))

        core_err = ManualCoreError()
        self.assertIn("core library", str(core_err))

        obj_err = ManualObjectError()
        self.assertIn("object", str(obj_err))

        self.assertTrue(issubclass(ManualPartitionError, Exception))
        self.assertTrue(issubclass(ManualUnknownError, Exception))

        warn = ManualSyntaxWarning(warnCode=3, message="check syntax")
        self.assertEqual(warn.warnCode, "A3")
        self.assertIn("check syntax", str(warn))

    def test_load_core_schemes_independent_of_cwd(self) -> None:
        schemes = load_core_schemes()
        self.assertEqual(set(schemes.keys()), {"common", "uncommon", "custom"})
        self.assertIn("rec", schemes["common"].datatypes)

    def test_dea_idea_imports_cleanly(self) -> None:
        self.assertEqual(idea.CONFIG._INFO["name"], "IDEA")


class ManualCoreTests(unittest.TestCase):
    def setUp(self) -> None:
        ManualDataType.__TYPES__["CUSTOM"].clear()

    def test_prepare_literal_content(self) -> None:
        dummy = type("DummyManual", (), {})()
        dummy.__data__ = "str, a, 'hi';\n\nint, b, 1;\n"
        dummy.__state__ = 1
        dummy.__mpid__ = "T001"

        ManualScheme.prepare(dummy)
        self.assertEqual(dummy.__state__, 2)
        self.assertEqual(dummy.__data__, [[1, "str, a, 'hi';"], [3, "int, b, 1;"]])

    def test_is_string_type_literal_and_multiline(self) -> None:
        self.assertEqual(
            ManualScheme.isStringType("definitely_not_a_real_file_12345.sma"),
            ContentStringType.LITERAL,
        )
        self.assertEqual(
            ManualScheme.isStringType("str, a, 'hi';\nint, b, 1;"),
            ContentStringType.LITERAL,
        )
        self.assertEqual(
            ManualScheme.isStringType("has\x00null"),
            ContentStringType.LITERAL,
        )

    def test_simple_manual_literal_initialization_and_tokens(self) -> None:
        manual = SimpleManual('str, firstMessage, "Hello world!";')
        self.assertEqual(manual.type, ManualVariantType.SIMPLE)
        self.assertTrue(ManualProcess.isRegistered(manual))
        self.assertEqual(ManualProcess.getMPID(manual), manual.mpid)
        self.assertEqual(
            manual.tokens,
            [[1, ["str", ",", "firstMessage", ",", '"', "Hello world!", '"', ";"]]],
        )
        self.assertEqual(manual.content, {"firstMessage": "Hello world!"})

    def test_tokenize_mixed_quotes_escapes_and_trailing_token(self) -> None:
        manual = SimpleManual("str, greeting, \"it's \\\"ok\\\"\";")
        self.assertEqual(
            manual.tokens,
            [[1, ["str", ",", "greeting", ",", '"', "it's \\\"ok\\\"", '"', ";"]]],
        )
        self.assertEqual(manual.content, {"greeting": 'it\'s "ok"'})

    def test_tokenize_unterminated_quote_raises(self) -> None:
        with self.assertRaises(ManualFormatError):
            SimpleManual('str, broken, "unterminated')

    def test_manual_logs_latest_log_returns_string(self) -> None:
        ManualLogs.include("test message", ManualLogType.GENERAL)
        latest = ManualLogs.latestLog
        self.assertIsInstance(latest, str)
        self.assertIn("test message", latest)

    def test_manual_scheme_delimiters_returns_string(self) -> None:
        self.assertIsInstance(ManualScheme.delimiters, str)
        self.assertIn(",", ManualScheme.delimiters)

    def test_manual_datatype_include_and_lookup(self) -> None:
        ManualDataType.include("STRING_TEST", "str_test", str)
        self.assertEqual(ManualDataType.customs()[0][0], ("STRING_TEST",))
        self.assertTrue(ManualDataType.identifierExists("STRING_TEST"))
        self.assertTrue(ManualDataType.identifierExists("str_test"))
        self.assertFalse(ManualDataType.identifierExists("str"))
        with self.assertRaises(ValueError):
            ManualDataType.include("STRING_TEST", "other_key", str)

    def test_complex_manual_per_instance_state(self) -> None:
        a = ComplexManual("str, k, a;")
        b = ComplexManual("str, k, b;")
        self.assertEqual(a.content, {"k": "a"})
        self.assertEqual(b.content, {"k": "b"})
        self.assertEqual(a.type, ManualVariantType.COMPLEX)


if __name__ == "__main__":
    unittest.main()
