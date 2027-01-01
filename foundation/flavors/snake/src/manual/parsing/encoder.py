"""Configurable encoder for Simple Manual (.sma) and Complex Manual (.cma) documents.

Supports post-construction configuration via ``EncodingConfig``:
- ``mode``: ``"preserve"`` (default), ``"explicit"``, ``"partitioned"``, ``"auto"``
- ``container_style``: ``"preserve"`` (default), ``"colon"``, ``"brace"``
- ``preserve_metadata``: ``True`` (default)
- ``preserve_comments``: ``True`` (default)
- ``indent``: ``4`` (default)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

EncodingMode = Literal["preserve", "explicit", "partitioned", "auto"]
ContainerStyle = Literal["preserve", "colon", "brace"]

_VALID_MODES = {"preserve", "explicit", "partitioned", "auto"}
_VALID_CONTAINER_STYLES = {"preserve", "colon", "brace"}


@dataclass
class EncodingConfig:
    """Configuration controlling how a Manual object is encoded back to text."""

    mode: EncodingMode = "preserve"
    container_style: ContainerStyle = "preserve"
    preserve_metadata: bool = True
    preserve_comments: bool = True
    indent: int = 4

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        if self.mode not in _VALID_MODES:
            raise ValueError(
                f"Invalid encoding mode {self.mode!r}; expected one of {sorted(_VALID_MODES)}"
            )
        if self.container_style not in _VALID_CONTAINER_STYLES:
            raise ValueError(
                f"Invalid container_style {self.container_style!r}; "
                f"expected one of {sorted(_VALID_CONTAINER_STYLES)}"
            )
        if self.indent < 0:
            raise ValueError("indent must be >= 0")

    def update(self, **kwargs: object) -> EncodingConfig:
        """Update config fields in place and re-validate."""
        for key, value in kwargs.items():
            if not hasattr(self, key):
                raise AttributeError(f"Unknown EncodingConfig option: {key!r}")
            setattr(self, key, value)
        self.validate()
        return self


def _infer_type(value: object) -> str:
    if isinstance(value, bool):
        return "boo"
    if isinstance(value, int):
        return "int"
    if isinstance(value, float):
        return "any"
    if isinstance(value, dict):
        return "rec"
    if isinstance(value, list):
        return "arr"
    if value is None:
        return "any"
    return "str"


def _format_scalar(value: object, dtype: str) -> str:
    if value is None:
        return ""
    if dtype == "boo" or isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    text = str(value).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{text}"'


def _homogeneous_type(values: list[object]) -> str | None:
    if not values:
        return None
    types = {_infer_type(v) for v in values}
    if len(types) == 1:
        only = next(iter(types))
        if only in ("str", "int", "boo", "any"):
            return only
    return None


def _strip_comments(source: str) -> str:
    lines: list[str] = []
    for line in source.splitlines():
        in_quote: str | None = None
        i = 0
        cut = len(line)
        while i < len(line):
            ch = line[i]
            if in_quote is not None:
                if ch == "\\" and i + 1 < len(line):
                    i += 2
                    continue
                if ch == in_quote:
                    in_quote = None
            else:
                if ch in ("'", '"'):
                    in_quote = ch
                elif line.startswith("//", i):
                    cut = i
                    break
            i += 1
        trimmed = line[:cut].rstrip()
        if trimmed:
            lines.append(trimmed)
    return "\n".join(lines) + ("\n" if source.endswith("\n") else "")


def _format_container(
    key: str,
    value: dict[str, object] | list[object],
    mode: EncodingMode,
    style: ContainerStyle,
    indent_size: int,
    level: int = 0,
) -> str:
    pad = " " * (indent_size * level)
    inner_pad = " " * (indent_size * (level + 1))
    use_brace = style == "brace"

    if isinstance(value, dict):
        if not value:
            return f"{pad}rec, {key};"
        part_type = _homogeneous_type(list(value.values())) if mode in ("partitioned", "auto") else None
        header_type = f"rec[{part_type}]" if part_type else "rec"
        items: list[str] = []
        for sub_k, sub_v in value.items():
            sub_t = _infer_type(sub_v)
            if isinstance(sub_v, (dict, list)):
                items.append(
                    _format_container(sub_k, sub_v, mode, "brace", indent_size, level + 1)
                )
            elif part_type:
                items.append(f"{inner_pad}{sub_k}, {_format_scalar(sub_v, part_type)}")
            else:
                items.append(f"{inner_pad}{sub_t}, {sub_k}, {_format_scalar(sub_v, sub_t)}")
        body = ",\n".join(items)
        if use_brace:
            return f"{pad}{header_type}, {key}, {{\n{body}\n{pad}}};"
        return f"{pad}{header_type}, {key}:\n{body};"

    # list / arr
    if not value:
        return f"{pad}arr, {key};"
    part_type = _homogeneous_type(value) if mode in ("partitioned", "auto") else None
    header_type = f"arr[{part_type}]" if part_type else "arr"
    items = []
    for elem in value:
        elem_t = _infer_type(elem)
        if isinstance(elem, dict):
            nested = ", ".join(
                f"{_infer_type(v)}, {k}, {_format_scalar(v, _infer_type(v))}"
                for k, v in elem.items()
            )
            items.append(f"{inner_pad}{{{nested}}}")
        elif isinstance(elem, list):
            nested = ", ".join(_format_scalar(v, _infer_type(v)) for v in elem)
            items.append(f"{inner_pad}{{{nested}}}")
        elif part_type:
            items.append(f"{inner_pad}{_format_scalar(elem, part_type)}")
        else:
            items.append(f"{inner_pad}{elem_t}, {_format_scalar(elem, elem_t)}")
    body = ",\n".join(items)
    if use_brace:
        return f"{pad}{header_type}, {key}, {{\n{body}\n{pad}}};"
    return f"{pad}{header_type}, {key}:\n{body};"


def encode_data(
    data: dict[str, object],
    config: EncodingConfig | None = None,
    *,
    source: str | None = None,
) -> str:
    """Encode a Manual data dictionary according to ``config``.

    When ``config.mode == "preserve"`` (the default) and ``source`` is
    provided, the original source text and literalization level are preserved
    (optionally stripping ``//`` comments if ``preserve_comments=False``).
    """
    cfg = config if config is not None else EncodingConfig()
    cfg.validate()

    if (
        cfg.mode == "preserve"
        and cfg.container_style == "preserve"
        and cfg.preserve_metadata
        and source is not None
    ):
        return source if cfg.preserve_comments else _strip_comments(source)

    effective_mode: EncodingMode = "explicit" if cfg.mode == "preserve" else cfg.mode
    effective_style: ContainerStyle = "colon" if cfg.container_style == "preserve" else cfg.container_style
    pad = " " * cfg.indent

    lines: list[str] = []
    if effective_mode == "auto":
        scalar_groups: dict[str, list[tuple[str, object]]] = {}
        containers: list[tuple[str, dict[str, object] | list[object]]] = []
        for key, val in data.items():
            if isinstance(val, (dict, list)):
                containers.append((key, val))
            else:
                dtype = _infer_type(val)
                scalar_groups.setdefault(dtype, []).append((key, val))

        for dtype, entries in scalar_groups.items():
            body = ",\n".join(f"{pad}{k}, {_format_scalar(v, dtype)}" for k, v in entries)
            lines.append(f"{dtype}:\n{body};")
        for key, val in containers:
            lines.append(
                _format_container(key, val, effective_mode, effective_style, cfg.indent)
            )
    else:
        for key, val in data.items():
            if isinstance(val, (dict, list)):
                lines.append(
                    _format_container(key, val, effective_mode, effective_style, cfg.indent)
                )
            elif val is None:
                lines.append(f"any, {key};")
            else:
                dtype = _infer_type(val)
                lines.append(f"{dtype}, {key}, {_format_scalar(val, dtype)};")

    return "\n".join(lines) + ("\n" if lines else "")
