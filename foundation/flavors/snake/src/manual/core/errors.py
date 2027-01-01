"""Manual error types."""

from __future__ import annotations

_ecc_counter = 0


def eccAuto() -> str:
    """Return a sequential alphabetical error code prefix (A..Z, AA..AZ, ...)."""
    global _ecc_counter
    index = _ecc_counter
    _ecc_counter += 1

    letters: list[str] = []
    while True:
        index, rem = divmod(index, 26)
        letters.append(chr(65 + rem))
        if index == 0:
            break
        index -= 1
    return "".join(reversed(letters))


class _ManualBaseError(Exception):
    default_message = "A Manual error occurred."

    def __init__(
        self,
        errorCode: int = 1,
        filePath: str = "",
        atLine: int = 0,
        message: str | None = None,
    ):
        resolved = self.default_message if message is None else message
        self.errorCode = f"{eccAuto()}{errorCode}"
        self.filePath = filePath
        self.atLine = atLine
        super().__init__(f"CODE {self.errorCode}, {resolved}")


class ManualFormatError(_ManualBaseError):
    """Raised when a Manual file or format is invalid."""

    default_message = "A format error occurred."


class ManualCoreError(_ManualBaseError):
    """Raised when there is a system-level error in Manual's core library."""

    default_message = "A core library error occurred."


class ManualSentenceError(_ManualBaseError):
    """Raised when there is a bad stype expression or misuse."""

    default_message = "A sentence error occurred."


class ManualPartitionError(_ManualBaseError):
    """Raised when there is a bad partition expression."""

    default_message = "A partition error occurred."


class ManualDataError(_ManualBaseError):
    """Raised when there is bad or misused data."""

    default_message = "A data error occurred."


class ManualDEAEncodeError(_ManualBaseError):
    """Raised when a DEA fails during encoding."""

    default_message = "An encoding error occurred."


class ManualDEADecodeError(_ManualBaseError):
    """Raised when a DEA fails during decoding."""

    default_message = "A decoding error occurred."


class ManualUnknownError(_ManualBaseError):
    """Raised when the underlying problem is ambiguous."""

    default_message = "An unknown error occurred."


class ManualObjectError(_ManualBaseError):
    """Raised when a Manual object is initialized or used improperly."""

    default_message = "A Manual object error occurred."


# Legacy typo aliases kept for compatibility with earlier prototype code.
ManualParitionError = ManualPartitionError
ManualUknownError = ManualUnknownError
