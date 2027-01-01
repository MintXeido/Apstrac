"""Complex Manual (.cma) module."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from ..core.enums import ContentStringType, ManualLogType, ManualVariantType
from ..core.registry import ManualLogs, ManualProcess, ManualScheme
from ..parsing.complex_interpreter import MissingHostPolicy, interpret_cma
from ..parsing.encoder import EncodingConfig, encode_data
from ..parsing.scheme import SchemeRegistry


class ComplexManual:
    """Represents a Complex Manual (.cma) document with scheme support."""

    def __init__(
        self,
        content: str = "",
        *,
        registry: SchemeRegistry | None = None,
        schemes: list[str | Path] | None = None,
        allow_overflow: bool | None = None,
        missing_host: MissingHostPolicy = "strict",
    ) -> None:
        self.__strtype__: ContentStringType = ManualScheme.isStringType(content)
        if self.__strtype__ == ContentStringType.FILE:
            path = Path(content).resolve()
            self.__path__ = str(path)
            self.__source__ = path.read_text(encoding="utf-8")
            base_dir: Path | None = path.parent
        else:
            self.__path__ = ""
            self.__source__ = content
            base_dir = None

        self.__type__: ManualVariantType = ManualVariantType.COMPLEX
        self.__state__: int = 1
        self.__mpid__: str = ManualProcess.new(self)
        self.encoding_config: EncodingConfig = EncodingConfig()

        if self.__source__.strip():
            self.__data__: dict[str, object] = interpret_cma(
                self.__source__,
                registry=registry,
                schemes=schemes,
                base_dir=base_dir,
                allow_overflow=allow_overflow,
                missing_host=missing_host,
            )
            self.__state__ = 4
            ManualLogs.include(
                output=f"Successfully interpreted complex manual process {self.__mpid__}",
                logType=ManualLogType.SUCCESS,
            )
        else:
            self.__data__ = {}

    @classmethod
    def isValidPath(cls, filePath: str) -> bool:
        """Check whether the file path exists and refers to a file."""
        try:
            return Path(filePath).is_file()
        except (OSError, ValueError):
            return False

    @property
    def content(self) -> dict[str, object]:
        return self.__data__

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
        """Encode this complex manual back to text using ``encoding_config``."""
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

    def __getitem__(self, key: str) -> object:
        return self.content[key]

    def __contains__(self, key: object) -> bool:
        return key in self.content

    def __len__(self) -> int:
        return len(self.content)

    def __iter__(self) -> Iterator[str]:
        return iter(self.content)
