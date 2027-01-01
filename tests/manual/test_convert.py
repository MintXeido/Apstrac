"""Tests for JSON <-> Simple Manual (.sma) conversion."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import _loader  # noqa: F401 - configures sys.path
from manual import (
    ComplexManual,
    SimpleManual,
    cma_to_csv,
    cma_to_sma,
    csv_to_cma,
    csv_to_sma,
    json_to_cma,
    json_to_sma,
    parse_msh,
    sma_to_cma,
    sma_to_csv,
    sma_to_json,
)

SAMPLES_SIMPLE = _loader.REPO_ROOT / "samples" / "manuals" / "simple"


class JSONConversionTests(unittest.TestCase):
    def test_sma_to_json_from_object_string_and_file(self) -> None:
        source = 'str, name, "Apstrac";\nint, count, 3;\nboo, active, true;\n'
        m = SimpleManual(source)

        as_json = m.to_json(indent=None)
        self.assertEqual(
            json.loads(as_json),
            {"name": "Apstrac", "count": 3, "active": True},
        )
        self.assertEqual(json.loads(sma_to_json(source)), json.loads(as_json))

        sample_path = SAMPLES_SIMPLE / "shelfExample.sma"
        sample_json = json.loads(sma_to_json(sample_path))
        self.assertEqual(sample_json["myDict1"]["myFavFood1"], "cookies")

    def test_json_to_sma_and_round_trip(self) -> None:
        payload = {
            "name": "Apstrac",
            "version": 1,
            "enabled": True,
            "ratio": 0.5,
            "tags": ["data", "python"],
            "meta": {"author": "MintXeido", "stars": 10},
        }
        sma_text = json_to_sma(payload, mode="auto", container_style="brace")
        m = SimpleManual(sma_text)
        self.assertEqual(m.content, payload)

        # Round-trip back to JSON matches exactly
        self.assertEqual(json.loads(m.to_json()), payload)

        # From JSON string and .json file via SimpleManual.from_json
        from_str = SimpleManual.from_json(json.dumps(payload))
        self.assertEqual(from_str.content, payload)

        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "data.json"
            jpath.write_text(json.dumps(payload), encoding="utf-8")
            from_file = SimpleManual.from_json(jpath)
            self.assertEqual(from_file.content, payload)

    def test_rejects_complex_manual_and_cma_file(self) -> None:
        cm = ComplexManual('str, x, "hi";')
        with self.assertRaises(TypeError):
            sma_to_json(cm)

        cma_path = _loader.REPO_ROOT / "samples" / "manuals" / "complex" / "comments.cma"
        with self.assertRaises(TypeError):
            sma_to_json(cma_path)

    def test_rejects_non_object_json(self) -> None:
        with self.assertRaises(ValueError):
            json_to_sma("[1, 2, 3]")


class CSVConversionTests(unittest.TestCase):
    def test_csv_to_cma_box_and_back(self) -> None:
        csv_text = "A,B,C\n4,8,2\ntrue,false,false\n"
        cma_text = csv_to_cma(csv_text, name="myBox", target="box")
        self.assertIn("use: 'uncommon.msh';", cma_text)
        self.assertIn("box, myBox[str::int::boo]:", cma_text)

        cm = ComplexManual(cma_text)
        self.assertEqual(
            cm["myBox"],
            [["A", "B", "C"], [4, 8, 2], [True, False, False]],
        )
        exported = cma_to_csv(cm)
        self.assertEqual(exported, "A,B,C\n4,8,2\nTrue,False,False\n")

    def test_csv_to_cma_defaults_to_arr(self) -> None:
        csv_text = "1,2,3\n4,5,6\n"
        cma_text = csv_to_cma(csv_text, name="grid")
        self.assertNotIn("box", cma_text)
        self.assertIn("arr", cma_text)
        cm = ComplexManual(cma_text)
        self.assertEqual(cm["grid"], [[1, 2, 3], [4, 5, 6]])

    def test_csv_to_sma_and_back(self) -> None:
        csv_text = "alpha,beta\n1,2\n"
        sma_text = csv_to_sma(csv_text, name="rows")
        m = SimpleManual(sma_text)
        self.assertEqual(m["rows"], [["alpha", "beta"], [1, 2]])
        self.assertEqual(sma_to_csv(m), "alpha,beta\n1,2\n")

    def test_csv_rejects_mismatched_manual_types(self) -> None:
        cm = ComplexManual("use: 'uncommon.msh';\nbox, b: int, 1 :: int, 2;")
        m = SimpleManual("arr, a: int, 1, int, 2;")
        with self.assertRaises(TypeError):
            sma_to_csv(cm)
        with self.assertRaises(TypeError):
            cma_to_csv(m)
        with self.assertRaises(ValueError):
            sma_to_csv(m)  # 1D array is not tabular

    def test_auto_detect_non_tabular_and_arr_of_rec(self) -> None:
        m = SimpleManual(
            """
            str, title, "Ignored";
            arr, users:
                rec, { str, name, "Alice", int, age, 30 },
                rec, { str, name, "Bob", int, age, 25 };
            """
        )
        # Auto-detects `users` (skipping scalar `title`)
        self.assertEqual(sma_to_csv(m), "name,age\nAlice,30\nBob,25\n")


class CrossVariantConversionTests(unittest.TestCase):
    def test_json_to_cma_with_and_without_box(self) -> None:
        payload = {
            "name": "GridDemo",
            "matrix": [["A", "B"], [1, 2], [True, False]],
        }
        cma_arr = json_to_cma(payload)
        self.assertNotIn("box", cma_arr)
        self.assertEqual(ComplexManual(cma_arr).content, payload)

        cma_box = json_to_cma(payload, use_box=True)
        self.assertIn("use: 'uncommon.msh';", cma_box)
        self.assertIn("box, matrix[str::int::boo]:", cma_box)
        self.assertEqual(ComplexManual(cma_box).content, payload)

    def test_sma_to_cma_lossless(self) -> None:
        source = 'str, title, "Apstrac";\nint, count, 5;\n'
        m = SimpleManual(source)
        cma_text = sma_to_cma(m)
        self.assertEqual(cma_text, source)
        self.assertEqual(ComplexManual(cma_text).content, m.content)

    def test_cma_to_sma_drops_cma_headers_and_converts_box_to_arr(self) -> None:
        cma_path = _loader.REPO_ROOT / "samples" / "manuals" / "complex" / "scheming.cma"
        sma_text = cma_to_sma(cma_path)
        self.assertNotIn("use:", sma_text)
        m = SimpleManual(sma_text)
        self.assertEqual(m["Red"], {"R": 227, "G": 59, "B": 70})

    def test_cma_to_sma_rejects_or_flattens_custom_host_objects(self) -> None:
        reg = parse_msh(
            """
            use: 'common.msh';
            dat:
                tag, {
                    host,   'CustomTagHost',
                    stypes, { &entry }
                }
            ;
            """
        )
        cm = ComplexManual("tag, badge, gold;", registry=reg, missing_host="create")
        with self.assertRaises(TypeError):
            cma_to_sma(cm)
        flattened = SimpleManual(cma_to_sma(cm, flatten_unsupported=True))
        self.assertEqual(flattened["badge"], "gold")


if __name__ == "__main__":
    unittest.main()
