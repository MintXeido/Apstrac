"""Simple Manual (.sma) module."""

from __future__ import annotations

from pathlib import Path
from typing import Iterator

from ..core.enums import ContentStringType, ManualVariantType
from ..core.registry import ManualProcess, ManualScheme
from ..parsing.convert import json_to_sma, sma_to_json
from ..parsing.encoder import ContainerStyle, EncodingConfig, EncodingMode, encode_data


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
        self.encoding_config: EncodingConfig = EncodingConfig()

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

    def configure_encoding(self, **kwargs: object) -> EncodingConfig:
        """Configure literalization and encoding settings after construction."""
        return self.encoding_config.update(**kwargs)

    def encode(self, **overrides: object) -> str:
        """Encode this manual back to text using ``encoding_config`` (default: preserve)."""
        cfg = EncodingConfig(
            mode=self.encoding_config.mode,
            container_style=self.encoding_config.container_style,
            preserve_metadata=self.encoding_config.preserve_metadata,
            preserve_comments=self.encoding_config.preserve_comments,
            indent=self.encoding_config.indent,
        )
        if overrides:
            cfg.update(**overrides)
        return encode_data(self.content, cfg, source=self.__source__)

    def to_json(self, *, indent: int | None = 2, sort_keys: bool = False) -> str:
        """Convert this SimpleManual (.sma) to a JSON string."""
        return sma_to_json(self, indent=indent, sort_keys=sort_keys)

    @classmethod
    def from_json(
        cls,
        json_input: str | Path | dict[str, object],
        *,
        mode: EncodingMode = "auto",
        container_style: ContainerStyle = "brace",
        indent: int = 4,
    ) -> SimpleManual:
        """Construct a SimpleManual from a JSON object, string, or file path."""
        sma_text = json_to_sma(
            json_input,
            mode=mode,
            container_style=container_style,
            indent=indent,
        )
        return cls(sma_text)

    def __getitem__(self, key: str) -> object:
        return self.content[key]

    def __contains__(self, key: object) -> bool:
        return key in self.content

    def __len__(self) -> int:
        return len(self.content)

    def __iter__(self) -> Iterator[str]:
        return iter(self.content)
