"""Core types, runtime registries, and diagnostics for Manual."""

from .enums import ContentStringType, ManualLogType, ManualVariantType
from .errors import (
    ManualCoreError,
    ManualDataError,
    ManualDEADecodeError,
    ManualDEAEncodeError,
    ManualFormatError,
    ManualObjectError,
    ManualPartitionError,
    ManualSentenceError,
    ManualUnknownError,
)
from .registry import (
    ManualDataType,
    ManualDEA,
    ManualLogs,
    ManualProcess,
    ManualScheme,
    ManualStype,
)
from .warnings import ManualSyntaxWarning

__all__ = [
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
]
