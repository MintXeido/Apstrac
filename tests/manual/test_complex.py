"""Tests for v2 .msh scheming and ComplexManual (.cma) interpretation."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import _loader  # noqa: F401 - configures sys.path
from manual import (
    ComplexManual,
    ManualCoreError,
    ManualDataError,
    ManualDataType,
    ManualPartitionError,
    ManualStype,
    ManualVariantType,
    interpret_cma,
    parse_msh,
)
from manual.parsing.complex_interpreter import get_created_host_class

SAMPLES_COMPLEX = _loader.REPO_ROOT / "samples" / "manuals" / "complex"

RGB_SCHEME = """
use: 'common.msh';

dat:
    rgb, {
        aliases, { 'COLOR_RGB' },
        host,    'dict',
        stypes,  { &auto, &tuple },
        fields,  {
            R, { type, int, bounds, 0|255 },
            G, { type, int, bounds, 0|255 },
            B, { type, int, bounds, 0|255 }
        },
        default, { R, 0, G, 0, B, 0 }
    },
    vec3, {
        host,    'list',
        stypes,  { &auto, &tuple },
        fields,  {
            x, { type, int },
            y, { type, int },
            z, { type, int }
        },
        default, { x, 0, y, 0, z, 0 }
    },
    mat3, {
        host,      'list',
        stypes,    { &auto, &scope },
        partition, { &vec3 }
    }
;
"""


class ComplexManualTests(unittest.TestCase):
    def test_v2_msh_rgb_both_forms_and_validation(self) -> None:
        registry = parse_msh(RGB_SCHEME)
        expected = {
            "Red": {"R": 227, "G": 59, "B": 70},
            "Green": {"R": 55, "G": 230, "B": 122},
            "Blue": {"R": 54, "G": 54, "B": 231},
        }

        colon_form = """
        rgb, Red: 227, 59, 70;
        rgb, Green: 55, 230, 122;
        rgb, Blue: 54, 54, 231;
        """
        self.assertEqual(interpret_cma(colon_form, registry=registry), expected)

        brace_form = """
        rgb, Red, {227, 59, 70};
        rgb, Green, {55, 230, 122};
        rgb, Blue, {54, 54, 231};
        """
        self.assertEqual(interpret_cma(brace_form, registry=registry), expected)

        auto_form = """
        rgb:
            Red, {227, 59, 70},
            Green, {55, 230, 122},
            Blue, {54, 54, 231};
        """
        self.assertEqual(interpret_cma(auto_form, registry=registry), expected)

        # Default value from .msh
        self.assertEqual(
            interpret_cma("rgb, Black;", registry=registry),
            {"Black": {"R": 0, "G": 0, "B": 0}},
        )

        # Out-of-bounds rejected
        with self.assertRaises(ManualDataError):
            interpret_cma("rgb, Bad: 300, 0, 0;", registry=registry)

        # Wrong arity rejected
        with self.assertRaises(ManualDataError):
            interpret_cma("rgb, Short: 10, 20;", registry=registry)

    def test_partition_opt_in_and_locked_enforcement(self) -> None:
        registry = parse_msh(RGB_SCHEME)
        # entry is not partitionable
        with self.assertRaises(ManualPartitionError):
            interpret_cma("int[int], x, 5;", registry=registry)
        # tuple/rgb is locked
        with self.assertRaises(ManualPartitionError):
            interpret_cma("rgb[str], Red: 1, 2, 3;", registry=registry)

    def test_matrix_and_palette_with_custom_types(self) -> None:
        registry = parse_msh(RGB_SCHEME)
        source = """
        arr[rgb], palette:
            {227, 59, 70},
            {55, 230, 122};
        mat3, identity:
            {1, 0, 0},
            {0, 1, 0},
            {0, 0, 1};
        """
        data = interpret_cma(source, registry=registry)
        self.assertEqual(
            data["palette"],
            [{"R": 227, "G": 59, "B": 70}, {"R": 55, "G": 230, "B": 122}],
        )
        self.assertEqual(
            data["identity"],
            [
                {"x": 1, "y": 0, "z": 0},
                {"x": 0, "y": 1, "z": 0},
                {"x": 0, "y": 0, "z": 1},
            ],
        )

    def test_inline_use_directive_in_cma_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            scheme_path = Path(tmp) / "colors.msh"
            scheme_path.write_text(RGB_SCHEME, encoding="utf-8")
            cma_path = Path(tmp) / "theme.cma"
            cma_path.write_text(
                "use: 'colors.msh';\nrgb, Accent: 10, 20, 30;\n",
                encoding="utf-8",
            )
            cm = ComplexManual(str(cma_path))
            self.assertEqual(cm.type, ManualVariantType.COMPLEX)
            self.assertEqual(cm["Accent"], {"R": 10, "G": 20, "B": 30})
            self.assertIn("use: 'colors.msh';", cm.encode())

    def test_ranges_sample_operators(self) -> None:
        source = """
        arr[4, >>0|2~int, <<0|1~any], myNumbersAndDatas:
            5,
            235,
            96,
            true,
            'Bonjour everyone!';

        arr[3, 0|1~int, 2~str, 3~boo], myRangedArray:
            3455,
            231,
            joined?,
            yes;

        arr[3, 0|1~int, 2~str[2], 3~boo], myCompoundRanged:
            3455,
            231,
            { Yes, No, Maybe? },
            yes;
        """
        data = interpret_cma(source)
        self.assertEqual(
            data["myNumbersAndDatas"], [5, 235, 96, True, "Bonjour everyone!"]
        )
        self.assertEqual(data["myRangedArray"], [3455, 231, "joined?", True])
        self.assertEqual(
            data["myCompoundRanged"], [3455, 231, ["Yes", "No", "Maybe?"], True]
        )

        # Illegal: fixing container size twice
        with self.assertRaises(ManualPartitionError):
            interpret_cma("rec[3, 8], bad: k1, 1;")

    def test_comments_sample_file(self) -> None:
        cm = ComplexManual(str(SAMPLES_COMPLEX / "comments.cma"))
        self.assertEqual(cm.content, {})

    def test_scheming_sample_file(self) -> None:
        cm = ComplexManual(str(SAMPLES_COMPLEX / "scheming.cma"))
        self.assertEqual(cm["Red"], {"R": 227, "G": 59, "B": 70})
        self.assertEqual(cm["Green"], {"R": 55, "G": 230, "B": 122})
        self.assertEqual(cm["Blue"], {"R": 54, "G": 54, "B": 231})
        self.assertEqual(cm["Coral"], {"R": 255, "G": 127, "B": 80})
        self.assertEqual(cm["Mint"], {"R": 152, "G": 255, "B": 152})
        self.assertEqual(cm["Sky"], {"R": 135, "G": 206, "B": 235})
        self.assertEqual(cm["Black"], {"R": 0, "G": 0, "B": 0})
        self.assertEqual(
            cm["palette"],
            [
                {"R": 227, "G": 59, "B": 70},
                {"R": 55, "G": 230, "B": 122},
                {"R": 54, "G": 54, "B": 231},
            ],
        )

    def test_programmatic_stype_and_datatype_registration(self) -> None:
        ManualStype.clear_custom()
        ManualDataType.clear_custom()
        try:
            ManualStype.include(
                "pair",
                head=("OB", "ID"),
                body=("constant", "..."),
                bind=("OB", "ID"),
                emit="struct",
                partition=("locked",),
            )
            ManualDataType.include(
                "POINT_2D",
                "point",
                dict,
                stypes=("auto", "pair"),
                fields=(("x", int), ("y", int)),
                default={"x": 0, "y": 0},
                has_default=True,
            )
            self.assertTrue(ManualStype.isStype("pair"))
            self.assertTrue(ManualDataType.isType("point"))

            cm = ComplexManual(
                """
                point, origin: 0, 0;
                point, target: 10, 25;
                point, fallback;
                """
            )
            self.assertEqual(cm["origin"], {"x": 0, "y": 0})
            self.assertEqual(cm["target"], {"x": 10, "y": 25})
            self.assertEqual(cm["fallback"], {"x": 0, "y": 0})

            # Locked custom stype still rejects caller partitioning
            with self.assertRaises(ManualPartitionError):
                ComplexManual("point[int], bad: 1, 2;")
        finally:
            ManualStype.clear_custom()
            ManualDataType.clear_custom()

    def test_missing_host_policies(self) -> None:
        scheme_src = """
        use: 'common.msh';
        dat:
            badge, {
                host,   'MissingBadgeHost',
                stypes, { &entry }
            },
            coord, {
                host,   'MissingCoordHost',
                stypes, { &auto, &tuple },
                fields, { x, { type, int }, y, { type, int } }
            }
        ;
        """
        registry = parse_msh(scheme_src)

        # 1. Default: strict -> raises ManualCoreError
        with self.assertRaises(ManualCoreError):
            ComplexManual("badge, rank, gold;", registry=registry)

        # 2. Permissive -> keeps raw value / dict
        perm = ComplexManual(
            "badge, rank, gold;\ncoord, origin: 3, 4;",
            registry=registry,
            missing_host="permissive",
        )
        self.assertEqual(perm["rank"], "gold")
        self.assertEqual(perm["origin"], {"x": 3, "y": 4})

        # 3. Create -> dynamically creates host class in Python
        created = ComplexManual(
            "badge, rank, gold;\ncoord, origin: 3, 4;",
            registry=registry,
            missing_host="create",
        )
        badge_cls = get_created_host_class("MissingBadgeHost")
        coord_cls = get_created_host_class("MissingCoordHost")
        self.assertIsNotNone(badge_cls)
        self.assertIsNotNone(coord_cls)
        self.assertIsInstance(created["rank"], badge_cls)
        self.assertEqual(created["rank"].value, "gold")
        self.assertIsInstance(created["origin"], coord_cls)
        self.assertEqual(created["origin"].x, 3)
        self.assertEqual(created["origin"].y, 4)

    def test_all_complex_sample_files_parse(self) -> None:
        for path in sorted(SAMPLES_COMPLEX.glob("*.cma")):
            with self.subTest(sample=path.name):
                cm = ComplexManual(str(path))
                self.assertEqual(cm.type, ManualVariantType.COMPLEX)
                self.assertIsInstance(cm.content, dict)

    def test_deep_partitioning_sample(self) -> None:
        source = """
        arr[str], myStrings1:
            helloworld,
            pizza;

        rec[str], myStrings3:
            k0, iLikeCats,
            k1, 'Did you know that Alice went to the wonderland?';

        arr[arr[int]], myMatrix:
            {3, 6, 1},
            {7, 1, 6},
            {1, 4, 8};

        rec[rec[any]], myRecords:
            randomkey1, {
                name, axel,
                order, pizza
            },
            randomkey2, {
                name, tessa,
                order, soup
            };
        """
        data = interpret_cma(source)
        self.assertEqual(data["myStrings1"], ["helloworld", "pizza"])
        self.assertEqual(data["myStrings3"]["k0"], "iLikeCats")
        self.assertEqual(data["myMatrix"], [[3, 6, 1], [7, 1, 6], [1, 4, 8]])
        self.assertEqual(
            data["myRecords"],
            {
                "randomkey1": {"name": "axel", "order": "pizza"},
                "randomkey2": {"name": "tessa", "order": "soup"},
            },
        )


if __name__ == "__main__":
    unittest.main()
