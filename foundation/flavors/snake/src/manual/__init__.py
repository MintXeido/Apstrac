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
    DataTypeDefinition,
    FieldDirective,
    ManualToken,
    MSHSyntaxError,
    SchemeRegistry,
    StypeDefinition,
    StypeReference,
    interpret_manual,
    interpret_sma,
    load_msh,
    parse_msh,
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
    "ManualToken",
    "MSHSyntaxError",
    "SchemeRegistry",
    "StypeDefinition",
    "StypeReference",
    "load_msh",
    "parse_msh",
    "interpret_sma",
    "interpret_manual",
]
