"""Apstrac Snake — Manual package."""

from __future__ import annotations

import os
from pathlib import Path

from .core import (
    ContentStringType,
    ManualCoreError,
    ManualDataError,
    ManualDataType,
    ManualDEA,
    ManualDEADecodeError,
    ManualDEAEncodeError,
    ManualFormatError,
    ManualLogs,
    ManualLogType,
    ManualObjectError,
    ManualPartitionError,
    ManualProcess,
    ManualScheme,
    ManualSentenceError,
    ManualStype,
    ManualSyntaxWarning,
    ManualUnknownError,
    ManualVariantType,
)
from .documents import ComplexManual, SimpleManual
from .parsing import (
    ContainerStyle,
    CSVTarget,
    DEFAULT_DEA_PATH,
    DEADefinition,
    DEASyntaxError,
    DataTypeDefinition,
    EncodingConfig,
    EncodingMode,
    FieldDirective,
    FieldSpec,
    ManualToken,
    MSHSyntaxError,
    SchemeRegistry,
    StypeDefinition,
    StypeReference,
    cma_to_csv,
    cma_to_sma,
    csv_to_cma,
    csv_to_sma,
    encode_data,
    interpret_cma,
    interpret_manual,
    interpret_sma,
    json_to_cma,
    json_to_sma,
    load_dea,
    load_msh,
    merge_registries,
    parse_dea,
    parse_msh,
    run_dea_decode,
    run_dea_encode,
    sma_to_cma,
    sma_to_csv,
    sma_to_json,
)

__version__ = "0.1.000026"

CONFIG: dict[str, object] = {
    "version": __version__,
    "initialized": True,
    "env": os.getenv("APP_ENV", "production"),
}

SCHEMES_DIR = Path(__file__).resolve().parent / "schemes"


def load_core_schemes() -> dict[str, SchemeRegistry]:
    """Load the bundled core .msh schemes relative to this package."""
    return {
        "common": load_msh(SCHEMES_DIR / "common.msh"),
        "uncommon": load_msh(SCHEMES_DIR / "uncommon.msh"),
        "custom": load_msh(SCHEMES_DIR / "custom.msh"),
    }


__all__ = [
    "CONFIG",
    "SCHEMES_DIR",
    "__version__",
    "load_core_schemes",
    "ComplexManual",
    "SimpleManual",
    "ContentStringType",
    "ManualLogType",
    "ManualVariantType",
    "ManualCoreError",
    "ManualDataError",
    "ManualDEADecodeError",
    "ManualDEAEncodeError",
    "ManualFormatError",
    "ManualObjectError",
    "ManualPartitionError",
    "ManualSentenceError",
    "ManualUnknownError",
    "ManualSyntaxWarning",
    "ManualDataType",
    "ManualDEA",
    "ManualLogs",
    "ManualProcess",
    "ManualScheme",
    "ManualStype",
    "DataTypeDefinition",
    "FieldDirective",
    "FieldSpec",
    "ManualToken",
    "MSHSyntaxError",
    "SchemeRegistry",
    "StypeDefinition",
    "StypeReference",
    "load_msh",
    "merge_registries",
    "parse_msh",
    "interpret_cma",
    "interpret_sma",
    "interpret_manual",
    "ContainerStyle",
    "EncodingConfig",
    "EncodingMode",
    "encode_data",
    "DEFAULT_DEA_PATH",
    "DEADefinition",
    "DEASyntaxError",
    "load_dea",
    "parse_dea",
    "run_dea_decode",
    "run_dea_encode",
    "json_to_cma",
    "json_to_sma",
    "sma_to_cma",
    "cma_to_sma",
    "sma_to_json",
    "CSVTarget",
    "cma_to_csv",
    "csv_to_cma",
    "csv_to_sma",
    "sma_to_csv",
]
