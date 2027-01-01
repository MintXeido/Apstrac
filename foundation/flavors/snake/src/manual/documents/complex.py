"""Complex Manual (.cma) module."""

from __future__ import annotations

from pathlib import Path

from ..core.enums import ManualVariantType


class ComplexManual:
    """Represents a Complex Manual (.cma) document."""

    def __init__(self, content: str = "") -> None:
        self.__data__: object = content
        self.__state__: int = 0
        self.__strtype__ = None
        self.__mpid__: str = "0"
        self.__path__: str = ""
        self.__type__: ManualVariantType = ManualVariantType.COMPLEX

    @classmethod
    def isValidPath(cls, filePath: str) -> bool:
        """Check whether the file path exists and refers to a file."""
        try:
            return Path(filePath).is_file()
        except (OSError, ValueError):
            return False

    @property
    def content(self) -> object:
        return self.__data__

    @property
    def type(self) -> ManualVariantType:
        return self.__type__

    @property
    def mpid(self) -> str:
        return self.__mpid__
