"""Simple Manual (.sma) module."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..core.enums import ContentStringType, ManualVariantType
from ..core.registry import ManualProcess, ManualScheme


class SimpleManual:
    """Represents a Simple Manual (.sma) document."""

    def __init__(self, content: str) -> None:
        self.__strtype__: ContentStringType = ManualScheme.isStringType(content)
        if self.__strtype__ == ContentStringType.FILE:
            self.__path__ = content
            self.__source__ = Path(content).read_text(encoding="utf-8")
        else:
            self.__path__ = ""
            self.__source__ = content

        self.__data__: object = content
        self.__tokens__: list[list[object]] = []
        self.__state__: int = 1
        self.__type__: ManualVariantType = ManualVariantType.SIMPLE
        self.__mpid__: str = ManualProcess.new(self)

        ManualScheme.prepare(self)
        ManualScheme.tokenize(self)
        self.__tokens__ = self.__data__  # type: ignore[assignment]
        ManualScheme.interpret(self)

    @property
    def content(self) -> dict[str, object]:
        return self.__data__  # type: ignore[return-value]

    @property
    def tokens(self) -> list[list[object]]:
        return self.__tokens__

    @property
    def source(self) -> str:
        return self.__source__

    @property
    def path(self) -> str:
        return self.__path__

    @property
    def type(self) -> ManualVariantType:
        return self.__type__

    @property
    def mpid(self) -> str:
        return self.__mpid__

    def get(self, key: str, default: object = None) -> object:
        return self.content.get(key, default)

    def __getitem__(self, key: str) -> object:
        return self.content[key]

    def __contains__(self, key: object) -> bool:
        return key in self.content

    def __len__(self) -> int:
        return len(self.content)

    def __iter__(self) -> Iterator[str]:
        return iter(self.content)
