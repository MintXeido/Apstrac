"""Tests for Phase III SimpleManual interpretation (manual.interpreter)."""

from __future__ import annotations

import unittest

import _loader  # noqa: F401 - configures sys.path
from manual import (
    ManualDataError,
    ManualFormatError,
    ManualSentenceError,
    SimpleManual,
    interpret_sma,
)

SAMPLES_SIMPLE = _loader.REPO_ROOT / "samples" / "manuals" / "simple"


class InterpreterUnitTests(unittest.TestCase):
    def test_basic_entries_and_dict_interface(self) -> None:
        manual = SimpleManual(
            """
            str, firstMessage, "Hello world!";
            int, favoriteNumber, 42;
            boo, isHappy, True;
            any, dynamicVal, 3.14;
            """
        )
        self.assertEqual(
            manual.content,
            {
                "firstMessage": "Hello world!",
                "favoriteNumber": 42,
                "isHappy": True,
                "dynamicVal": 3.14,
            },
        )
        self.assertEqual(manual["firstMessage"], "Hello world!")
        self.assertEqual(manual.get("missing", "fallback"), "fallback")
        self.assertIn("favoriteNumber", manual)
        self.assertEqual(len(manual), 4)
        self.assertEqual(set(manual), {"firstMessage", "favoriteNumber", "isHappy", "dynamicVal"})

    def test_partitioned_shelf_and_scope(self) -> None:
        source = """
        rec[int], ageGroups:
            children, 13,
            teen, 16,
            adult, 17
        ;
        arr[str], tags:
            'alpha',
            'beta',
            gamma
        ;
        """
        data = interpret_sma(source)
        self.assertEqual(data["ageGroups"], {"children": 13, "teen": 16, "adult": 17})
        self.assertEqual(data["tags"], ["alpha", "beta", "gamma"])

    def test_file_header_and_brace_values(self) -> None:
        source = """
        file:
            variant, { &sma, '1.x' },
            charset, 'UTF-8'
        ;
        any:
            message, "Hello world!",
            scores, {90, 85, 100}
        ;
        """
        data = interpret_sma(source)
        self.assertEqual(data["message"], "Hello world!")
        self.assertEqual(data["scores"], [90, 85, 100])

    def test_auto_scalar_and_container_blocks(self) -> None:
        source = """
        str:
            a, hello,
            b, 'world';
        arr:
            nums:
                int, 1,
                int, 2;
        ;
        """
        data = interpret_sma(source)
        self.assertEqual(data, {"a": "hello", "b": "world", "nums": [1, 2]})

    def test_comments_allowed_in_sma(self) -> None:
        source = """
        // Single-line comment in .sma
        str, ok, 'yes'; // Trailing comment
        """
        self.assertEqual(SimpleManual(source).content, {"ok": "yes"})
        with self.assertRaises(ManualSentenceError):
            interpret_sma(source, allow_comments=False)

    def test_error_cases(self) -> None:
        with self.assertRaises(ManualDataError):
            interpret_sma("boo, flag, maybe;")
        with self.assertRaises(ManualDataError):
            interpret_sma("int, num, not_a_number;")
        with self.assertRaises(ManualSentenceError):
            interpret_sma("unknown, x, 1;")
        with self.assertRaises(ManualFormatError):
            interpret_sma("str, x, 'unterminated;")
        with self.assertRaises(ManualFormatError):
            interpret_sma("rec, r: str, k, 'v'")


class SampleSimpleManualTests(unittest.TestCase):
    def test_entry_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "entryExample.sma"))
        self.assertEqual(m["myStringEntry1"], "helloWorld!")
        self.assertEqual(m["myNumberEntry1"], -12)
        self.assertEqual(m["myNumberEntry4"], 1.2222)
        self.assertIs(m["myBoolEntry1"], True)
        self.assertIs(m["myBoolEntry8"], False)
        self.assertIs(m["myBoolEntry9"], True)
        self.assertIs(m["myBoolEntry10"], False)
        self.assertEqual(m["myDynamicEntry1"], "bonjour")
        self.assertEqual(m["myDynamicEntry2"], 43)
        self.assertIs(m["myDynamicEntry3"], True)

    def test_item_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "itemExample.sma"))
        self.assertEqual(m["myArray"], ["a", "b", "c", "d", "e"])

    def test_scope_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "scopeExample.sma"))
        self.assertEqual(m["myArray1"], ["a", "b", "c", "d", "e"])
        self.assertEqual(m["myArray2"], [1, 2, 3, 4, 5])

    def test_shelf_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "shelfExample.sma"))
        self.assertEqual(m["myDict1"]["myFavFood1"], "cookies")
        self.assertEqual(m["myDict2"]["myFavFood4Ammount"], 12)

    def test_auto_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "autoExample.sma"))
        self.assertEqual(m["myStringEntry1"], "helloWorld!")
        self.assertEqual(m["myNumberEntry3"], 50004285)
        self.assertIs(m["myBoolEntry5"], True)
        self.assertEqual(m["myArray1"], ["a", "b", "c", "d", "e"])
        self.assertEqual(m["myArray2"], [1, 2, 3, 4, 5])
        self.assertEqual(m["myDict1"]["myFavFood5"], "chicken")
        self.assertEqual(m["myDict2"]["myFavFood3Ammount"], 2)

    def test_file_metadata_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "fileMetadataExample.sma"))
        self.assertEqual(m.content, {})

    def test_compound_entries_strict_validation(self) -> None:
        valid = interpret_sma(
            """
            str, myStrings, {a, b, c};
            int, myNumbers1, {1, 2, 3};
            int, myNumbers2: 4, 5, 6;
            boo, myBools, {true, false, 1, 0};
            """
        )
        self.assertEqual(valid["myStrings"], ["a", "b", "c"])
        self.assertEqual(valid["myNumbers1"], [1, 2, 3])
        self.assertEqual(valid["myNumbers2"], [4, 5, 6])
        self.assertEqual(valid["myBools"], [True, False, True, False])

        with self.assertRaises(ManualDataError):
            interpret_sma("int, badNums, {1, nope, 3};")
        with self.assertRaises(ManualDataError):
            interpret_sma("int, badNumsBlock: 1, nope;")
        with self.assertRaises(ManualDataError):
            interpret_sma("boo, badBools, {true, maybe};")

    def test_compound_entry_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "compoundEntryExample.sma"))
        self.assertEqual(
            m["myStringCompoundEntry1"],
            ["compoundEntry1", "compoundEntry2", "compoundEntry3"],
        )
        self.assertEqual(m["myNumberCompoundEntry1"], [-294, 0, 34])
        self.assertEqual(m["myNumberCompoundEntry2"], [-294, 0, 34])
        self.assertEqual(m["myBoolCompoundEntry1"], [True, False, False])

    def test_overflowing_example(self) -> None:
        m = SimpleManual(str(SAMPLES_SIMPLE / "overflowingExample.sma"))
        self.assertEqual(
            m["myOverflowingDataExample1"],
            ["overflowingEntry1", "overflowingEntry2", "overflowingEntry3", 3],
        )

    def test_overflowing_combinations(self) -> None:
        data = interpret_sma(
            """
            str, mixed, hello;
            int, mixed, 42;
            boo, mixed, true;
            arr[int], nums, {1, 2};
            arr[int], nums, {3, 4};
            rec, cfg: str, host, localhost;
            rec, cfg: int, port, 8080;
            """
        )
        self.assertEqual(data["mixed"], ["hello", 42, True])
        self.assertEqual(data["nums"], [1, 2, 3, 4])
        self.assertEqual(data["cfg"], {"host": "localhost", "port": 8080})

    def test_overflowing_disabled_via_file_metadata(self) -> None:
        source = """
        file:
            overflowing, false
        ;
        str, item, a;
        int, item, 1;
        """
        with self.assertRaises(ManualDataError):
            SimpleManual(source)

        source_alias = """
        file:
            overflow, false
        ;
        str, item, a;
        int, item, 1;
        """
        with self.assertRaises(ManualDataError):
            interpret_sma(source_alias)

    def test_brace_and_colon_containers_interchangeable(self) -> None:
        source = """
        rec, user, {
            str, name, 'Alex',
            int, age, 25
        };
        rec[int], scores, {
            math, 95,
            science, 90
        };
        arr, mixed, {
            str, 'hello',
            int, 42,
            boo, true
        };
        arr[int], nums, { 1, 2, 3 };
        rec:
            profile, {
                str, city, 'Paris'
            },
            stats:
                int, level, 7;
        ;
        arr:
            letters, { str, 'a', str, 'b' },
            digits:
                int, 1,
                int, 2;
        ;
        """
        data = interpret_sma(source)
        self.assertEqual(data["user"], {"name": "Alex", "age": 25})
        self.assertEqual(data["scores"], {"math": 95, "science": 90})
        self.assertEqual(data["mixed"], ["hello", 42, True])
        self.assertEqual(data["nums"], [1, 2, 3])
        self.assertEqual(data["profile"], {"city": "Paris"})
        self.assertEqual(data["stats"], {"level": 7})
        self.assertEqual(data["letters"], ["a", "b"])
        self.assertEqual(data["digits"], [1, 2])

    def test_datatype_defaults_when_value_omitted(self) -> None:
        data = interpret_sma(
            """
            str, s;
            int, i;
            boo, b;
            any, a;
            rec, r1;
            rec, r2;
            arr, l1;
            arr, l2;
            """
        )
        self.assertEqual(data["s"], "")
        self.assertEqual(data["i"], 0)
        self.assertIs(data["b"], False)
        self.assertIsNone(data["a"])
        self.assertEqual(data["r1"], {})
        self.assertEqual(data["l1"], [])
        # Ensure mutable defaults are independent instances
        self.assertIsNot(data["r1"], data["r2"])
        self.assertIsNot(data["l1"], data["l2"])


if __name__ == "__main__":
    unittest.main()
