"""Scheme-driven interpreter for Complex Manual (.cma) documents.

Extends the core Manual syntax with .msh v2 capabilities:
- Inline ``use: 'path.msh';`` scheme composition (and caller-provided schemes)
- Opt-in per-stype ``partition`` enforcement (``none``, ``locked``, ``OB``, ``range``, ``deep``)
- Deep recursive partitioning (``arr[arr[int]]``, ``rec[rec[any]]``, ``arr[rgb]``)
- Ranged partitioning (``arr[4, >>0|2~int, <<0|1~any]``, ``arr[3, 0|1~int, 2~str[2], 3~boo]``)
- Named positional ``struct`` / ``tuple`` datatypes (e.g., ``rgb`` with ``R, G, B`` and ``bounds``)
- ``file:`` metadata (including ``overflowing``), ``//`` comments, defaults, and overflowing merges
"""

from __future__ import annotations

import builtins
from collections import deque
from collections.abc import Iterator
from copy import deepcopy
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from ..core.enums import ManualLogType
from ..core.errors import (
    ManualCoreError,
    ManualDataError,
    ManualFormatError,
    ManualPartitionError,
    ManualSentenceError,
)
from .interpreter import _assign_value, _iter_tokens, _Token
from .scheme import (
    DataTypeDefinition,
    FieldSpec,
    SchemeRegistry,
    StypeDefinition,
    load_msh,
    merge_registries,
)

if TYPE_CHECKING:
    from ..documents.complex import ComplexManual

_BUNDLED_SCHEMES_DIR = Path(__file__).resolve().parents[1] / "schemes"
_COMMON_SCHEME_PATH = _BUNDLED_SCHEMES_DIR / "common.msh"

_DEFAULT_BOOL_TRUE = {"true", "t", "yes", "y", "1"}
_DEFAULT_BOOL_FALSE = {"false", "f", "no", "n", "0"}
_KNOWN_HOST_TARGETS = {"str", "int", "float", "bool", "dict", "list", "object", "NoneType"}
MissingHostPolicy = Literal["strict", "permissive", "create"]
_VALID_MISSING_HOST_POLICIES = {"strict", "permissive", "create"}
_CREATED_HOST_CLASSES: dict[str, type] = {}


def get_created_host_class(name: str) -> type | None:
    """Return a dynamically created host class by name, if one was created."""
    return _CREATED_HOST_CLASSES.get(name)


def _create_host_class(name: str) -> type:
    """Create and cache a lightweight host class for a missing `.msh` host target."""
    if name in _CREATED_HOST_CLASSES:
        return _CREATED_HOST_CLASSES[name]

    def __init__(self, value=None, **fields):
        if fields:
            for k, v in fields.items():
                setattr(self, k, v)
        else:
            self.value = value

    def __repr__(self) -> str:
        attrs = ", ".join(f"{k}={v!r}" for k, v in self.__dict__.items())
        return f"{name}({attrs})"

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, self.__class__):
            return NotImplemented
        return self.__dict__ == other.__dict__

    cls = type(name, (), {"__init__": __init__, "__repr__": __repr__, "__eq__": __eq__})
    _CREATED_HOST_CLASSES[name] = cls
    return cls


def _is_known_host_target(host_name: str) -> bool:
    if host_name in _KNOWN_HOST_TARGETS or host_name in _CREATED_HOST_CLASSES:
        return True
    obj = getattr(builtins, host_name, None)
    return isinstance(obj, type)


@dataclass(frozen=True)
class _TypeExpr:
    """Recursive parsed type expression such as ``arr[int]`` or ``rec[rec[any]]``."""

    name: str
    inner: _TypeExpr | None = None
    size: int | None = None


@dataclass(frozen=True)
class _RangeRule:
    direction: str  # "start" (>>) or "end" (<<)
    start: int
    end: int
    type_expr: _TypeExpr


@dataclass(frozen=True)
class _PartitionSpec:
    element_type: _TypeExpr | None = None
    max_index: int | None = None  # e.g., 4 means indices 0..4 (5 items)
    rules: tuple[_RangeRule, ...] = ()

    @property
    def has_range(self) -> bool:
        return self.max_index is not None or bool(self.rules)

    @property
    def is_deep(self) -> bool:
        return self.element_type is not None and self.element_type.inner is not None

    def type_for_index(self, index: int, total: int | None = None) -> _TypeExpr | None:
        if self.rules:
            for rule in self.rules:
                if rule.direction == "start" and rule.start <= index <= rule.end:
                    return rule.type_expr
                if rule.direction == "end" and total is not None:
                    start_idx = total - 1 - rule.end
                    end_idx = total - 1 - rule.start
                    if start_idx <= index <= end_idx:
                        return rule.type_expr
        return self.element_type


def _parse_type_expr_text(text: str, registry: SchemeRegistry, line: int) -> _TypeExpr:
    raw = text.strip()
    if "[" not in raw:
        resolved = _resolve_dtype_name(raw, registry)
        if resolved is None:
            raise ManualPartitionError(
                errorCode=1, atLine=line, message=f"Unknown datatype {raw!r} in partition"
            )
        return _TypeExpr(name=resolved)

    if not raw.endswith("]"):
        raise ManualPartitionError(
            errorCode=2, atLine=line, message=f"Malformed partition type {raw!r}"
        )
    bracket = raw.index("[")
    base = raw[:bracket].strip()
    inside = raw[bracket + 1 : -1].strip()
    resolved_base = _resolve_dtype_name(base, registry)
    if resolved_base is None:
        raise ManualPartitionError(
            errorCode=1, atLine=line, message=f"Unknown datatype {base!r} in partition"
        )
    try:
        size_val = int(inside)
    except ValueError:
        return _TypeExpr(
            name=resolved_base,
            inner=_parse_type_expr_text(inside, registry, line),
        )
    return _TypeExpr(name=resolved_base, size=size_val)


def _resolve_dtype_name(name: str, registry: SchemeRegistry) -> str | None:
    if name in registry.datatypes:
        return name
    return registry.enum_names.get(name.upper())


def _parse_partition_spec(raw_parts: list[str], registry: SchemeRegistry, line: int) -> _PartitionSpec:
    element_type: _TypeExpr | None = None
    max_index: int | None = None
    rules: list[_RangeRule] = []
    size_count = 0

    for part in raw_parts:
        item = part.strip()
        if not item:
            continue

        # Size-only number (e.g. '4') or range size (e.g. '0|4')
        if "~" not in item:
            if "|" in item:
                halves = item.split("|")
                if len(halves) != 2:
                    raise ManualPartitionError(
                        errorCode=3, atLine=line, message=f"Invalid range {item!r}"
                    )
                try:
                    _, hi = int(halves[0]), int(halves[1])
                except ValueError as exc:
                    raise ManualPartitionError(
                        errorCode=3, atLine=line, message=f"Invalid range {item!r}"
                    ) from exc
                size_count += 1
                if size_count > 1:
                    raise ManualPartitionError(
                        errorCode=4,
                        atLine=line,
                        message="Cannot fixate a container's size more than once",
                    )
                max_index = hi
                continue
            try:
                num = int(item)
            except ValueError:
                # Single element type hint (e.g. 'str', 'arr[int]', 'rgb')
                element_type = _parse_type_expr_text(item, registry, line)
                continue
            size_count += 1
            if size_count > 1:
                raise ManualPartitionError(
                    errorCode=4,
                    atLine=line,
                    message="Cannot fixate a container's size more than once",
                )
            max_index = num
            continue

        # Range rule: [>>|<<]start[|end]~type_expr
        direction = "start"
        body = item
        if body.startswith(">>"):
            direction = "start"
            body = body[2:].strip()
        elif body.startswith("<<"):
            direction = "end"
            body = body[2:].strip()

        range_part, type_part = body.split("~", 1)
        range_part = range_part.strip()
        type_expr = _parse_type_expr_text(type_part.strip(), registry, line)

        if "|" in range_part:
            lo_s, hi_s = range_part.split("|", 1)
            try:
                lo, hi = int(lo_s.strip()), int(hi_s.strip())
            except ValueError as exc:
                raise ManualPartitionError(
                    errorCode=5, atLine=line, message=f"Invalid range bounds {range_part!r}"
                ) from exc
        else:
            try:
                lo = hi = int(range_part)
            except ValueError as exc:
                raise ManualPartitionError(
                    errorCode=5, atLine=line, message=f"Invalid range index {range_part!r}"
                ) from exc

        rules.append(_RangeRule(direction=direction, start=lo, end=hi, type_expr=type_expr))

    return _PartitionSpec(element_type=element_type, max_index=max_index, rules=tuple(rules))


def _stype_for_emit(dtype_def: DataTypeDefinition, emit_name: str) -> StypeDefinition | None:
    for ref in dtype_def.stypes:
        if ref.definition.emit == emit_name:
            return ref.definition
    return None


def _default_for_dtype(dtype_def: DataTypeDefinition) -> object:
    if dtype_def.has_default:
        return deepcopy(dtype_def.default)
    match dtype_def.host_target:
        case "str":
            return ""
        case "int":
            return 0
        case "bool":
            return False
        case "dict":
            return {}
        case "list":
            return []
        case _:
            return None


def _resolve_missing_host(
    host_name: str,
    policy: MissingHostPolicy,
    line: int,
) -> type | None:
    """Handle an unknown host target according to ``policy``."""
    from ..core.registry import ManualLogs

    if policy == "strict":
        raise ManualCoreError(
            errorCode=2,
            atLine=line,
            message=f"Unknown host type {host_name!r} (missing_host='strict')",
        )
    if policy == "permissive":
        ManualLogs.include(
            output=f"Unknown host type {host_name!r}; falling back to raw value (permissive)",
            logType=ManualLogType.WARNING,
        )
        return None
    # policy == "create"
    created = _create_host_class(host_name)
    ManualLogs.include(
        output=f"Created dynamic host class {host_name!r} for missing host target",
        logType=ManualLogType.WARNING,
    )
    return created


def _coerce_scalar(
    value: str,
    dtype_def: DataTypeDefinition,
    line: int,
    *,
    quoted: bool = False,
    missing_host: MissingHostPolicy = "strict",
) -> object:
    host = dtype_def.host_target
    if not _is_known_host_target(host):
        created = _resolve_missing_host(host, missing_host, line)
        if created is not None:
            return created(value=value)
        return value
    if host in _CREATED_HOST_CLASSES:
        return _CREATED_HOST_CLASSES[host](value=value)
    if host == "NoneType" or dtype_def.identifier == "emp":
        return None
    if dtype_def.identifier == "hex":
        raw_hex = value.strip()
        if raw_hex.startswith("#"):
            raw_hex = "0x" + raw_hex[1:]
        try:
            return int(raw_hex, 16)
        except ValueError as exc:
            raise ManualDataError(
                errorCode=7, atLine=line, message=f"Invalid hexadecimal value: {value!r}"
            ) from exc
    if dtype_def.identifier == "uni":
        if quoted:
            raise ManualDataError(
                errorCode=8, atLine=line, message=f"Expected unsigned integer, got quoted string {value!r}"
            )
        try:
            num = int(value)
        except ValueError as exc:
            raise ManualDataError(
                errorCode=8, atLine=line, message=f"Invalid unsigned integer value: {value!r}"
            ) from exc
        if num < 0:
            raise ManualDataError(
                errorCode=9, atLine=line, message=f"Unsigned integer cannot be negative: {num}"
            )
        return num
    if dtype_def.identifier == "chr":
        if len(value) != 1:
            raise ManualDataError(
                errorCode=10,
                atLine=line,
                message=f"Character (chr) must be exactly 1 character, got {value!r}",
            )
        return value
    if host == "float" or dtype_def.identifier in ("flo", "dob"):
        if quoted:
            raise ManualDataError(
                errorCode=11, atLine=line, message=f"Expected float, got quoted string {value!r}"
            )
        try:
            return float(value)
        except ValueError as exc:
            raise ManualDataError(
                errorCode=11, atLine=line, message=f"Invalid float value: {value!r}"
            ) from exc
    if host == "str":
        return value
    if host == "int":
        if quoted:
            raise ManualDataError(
                errorCode=1, atLine=line, message=f"Expected integer, got quoted string {value!r}"
            )
        try:
            return int(value)
        except ValueError:
            try:
                return float(value)
            except ValueError as exc:
                raise ManualDataError(
                    errorCode=1, atLine=line, message=f"Invalid integer value: {value!r}"
                ) from exc
    if host == "bool":
        lower = value.strip().lower()
        true_set = {v.lower() for v in dtype_def.accept.get("true", ())} or _DEFAULT_BOOL_TRUE
        false_set = {v.lower() for v in dtype_def.accept.get("false", ())} or _DEFAULT_BOOL_FALSE
        if lower in true_set:
            return True
        if lower in false_set:
            return False
        raise ManualDataError(
            errorCode=2, atLine=line, message=f"Invalid boolean value: {value!r}"
        )
    if host == "object":
        if quoted:
            return value
        lower = value.strip().lower()
        if lower == "true":
            return True
        if lower == "false":
            return False
        try:
            return int(value)
        except ValueError:
            pass
        try:
            return float(value)
        except ValueError:
            pass
        return value
    return value


class _CMAParser:
    def __init__(
        self,
        source: str,
        registry: SchemeRegistry,
        *,
        base_dir: Path | None = None,
        allow_overflow: bool | None = None,
        visited_paths: set[Path] | None = None,
        missing_host: MissingHostPolicy = "strict",
    ):
        if missing_host not in _VALID_MISSING_HOST_POLICIES:
            raise ValueError(
                f"Invalid missing_host policy {missing_host!r}; "
                f"expected one of {sorted(_VALID_MISSING_HOST_POLICIES)}"
            )
        self._token_iter: Iterator[_Token] = _iter_tokens(source, allow_comments=True)
        self._buffer: deque[_Token] = deque()
        self.registry = registry
        self.base_dir = base_dir
        self._explicit_allow_overflow = allow_overflow
        self.allow_overflow: bool = True if allow_overflow is None else allow_overflow
        self.overflow_events: list[tuple[int, str]] = []
        self.metadata: dict[str, object] = {}
        self.visited_paths: set[Path] = set(visited_paths) if visited_paths else set()
        self.missing_host: MissingHostPolicy = missing_host

    def _peek(self, offset: int = 0) -> _Token | None:
        buf = self._buffer
        while len(buf) <= offset:
            tok = next(self._token_iter, None)
            if tok is None:
                return None
            buf.append(tok)
        return buf[offset]

    def _take(self) -> _Token:
        if self._buffer:
            return self._buffer.popleft()
        tok = next(self._token_iter, None)
        if tok is None:
            raise ManualFormatError(errorCode=3, message="Unexpected end of complex manual")
        return tok

    def _expect(self, value: str) -> _Token:
        tok = self._take()
        if tok.value != value:
            raise ManualSentenceError(
                errorCode=1,
                atLine=tok.line,
                message=f"Expected {value!r}, found {tok.value!r}",
            )
        return tok

    def _resolve_scheme_path(self, ref: str, token: _Token) -> Path:
        ref_path = Path(ref)
        candidates: list[Path] = []
        if ref_path.is_absolute():
            candidates.append(ref_path)
        else:
            if self.base_dir is not None:
                candidates.append(self.base_dir / ref_path)
            candidates.append(_BUNDLED_SCHEMES_DIR / ref_path)
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        raise ManualFormatError(
            errorCode=11,
            atLine=token.line,
            message=f"Cannot find scheme file {ref!r}",
        )

    def _resolve_link_path(self, ref: str, token: _Token) -> Path:
        ref_path = Path(ref)
        if ref_path.is_absolute():
            candidate = ref_path
        elif self.base_dir is not None:
            candidate = (self.base_dir / ref_path).resolve()
        else:
            candidate = ref_path.resolve()
        if not candidate.is_file():
            raise ManualFormatError(
                errorCode=13,
                atLine=token.line,
                message=f"Cannot find linked manual file {ref!r}",
            )
        return candidate

    def _load_linked_manual(self, ref_tok: _Token, target: dict[str, object]) -> None:
        from .interpreter import interpret_sma

        path = self._resolve_link_path(ref_tok.value, ref_tok)
        if path in self.visited_paths:
            return
        self.visited_paths.add(path)
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".sma":
            linked = interpret_sma(text, registry=self.registry, allow_overflow=self.allow_overflow)
        elif path.suffix == ".cma":
            linked_parser = _CMAParser(
                text,
                self.registry,
                base_dir=path.parent,
                allow_overflow=self.allow_overflow,
                visited_paths=self.visited_paths,
            )
            linked = linked_parser.parse()
        else:
            raise ManualFormatError(
                errorCode=14,
                atLine=ref_tok.line,
                message=f"Unsupported linked manual extension {path.suffix!r}",
            )
        for k, v in linked.items():
            _assign_value(
                target,
                k,
                v,
                ref_tok.line,
                allow_overflow=self.allow_overflow,
                logs=self.overflow_events,
            )

    def _parse_link_directive(self, target: dict[str, object]) -> None:
        sep = self._take()
        if sep.value == ",":
            ref_tok = self._take()
            self._expect(";")
            self._load_linked_manual(ref_tok, target)
            return
        if sep.value == ":":
            while (tok := self._peek()) is not None:
                if tok.value == ";":
                    self._take()
                    return
                if tok.value == ",":
                    self._take()
                    continue
                ref_tok = self._take()
                self._load_linked_manual(ref_tok, target)
            raise ManualFormatError(errorCode=15, message="Expected ';' to close 'link:' directive")
        raise ManualSentenceError(
            errorCode=6,
            atLine=sep.line,
            message=f"Expected ',' or ':' after 'link', found {sep.value!r}",
        )

    def _parse_use_directive(self) -> None:
        while (tok := self._peek()) is not None:
            if tok.value == ";":
                self._take()
                return
            if tok.value == ",":
                self._take()
                continue
            ref_tok = self._take()
            path = self._resolve_scheme_path(ref_tok.value, ref_tok)
            self.registry = merge_registries(self.registry, load_msh(path))
        raise ManualFormatError(errorCode=12, message="Expected ';' to close 'use:' directive")

    def _parse_file_header(self) -> None:
        depth = 0
        header_tokens: list[_Token] = []
        while (tok := self._peek()) is not None:
            self._take()
            if tok.value == ";" and depth == 0:
                break
            if tok.value in ("{", "["):
                depth += 1
            elif tok.value in ("}", "]") and depth > 0:
                depth -= 1
            header_tokens.append(tok)

        depth = 0
        i = 0
        while i < len(header_tokens):
            tok = header_tokens[i]
            if tok.value in ("{", "["):
                depth += 1
                i += 1
                continue
            if tok.value in ("}", "]"):
                depth = max(0, depth - 1)
                i += 1
                continue
            if (
                depth == 0
                and not tok.quoted
                and tok.value.lower() in ("overflowing", "overflow")
                and i + 2 < len(header_tokens)
                and header_tokens[i + 1].value == ","
            ):
                lower = header_tokens[i + 2].value.strip().lower()
                if lower in _DEFAULT_BOOL_TRUE:
                    self.metadata["overflowing"] = True
                    if self._explicit_allow_overflow is None:
                        self.allow_overflow = True
                elif lower in _DEFAULT_BOOL_FALSE:
                    self.metadata["overflowing"] = False
                    if self._explicit_allow_overflow is None:
                        self.allow_overflow = False
                i += 3
                continue
            i += 1

    def _read_partition_bracket(self) -> tuple[list[str], int] | None:
        tok = self._peek()
        if tok is None or tok.value != "[":
            return None
        start_tok = self._take()  # '['
        parts: list[str] = []
        current: list[str] = []
        depth = 0
        while (cur := self._peek()) is not None:
            self._take()
            if cur.value == "[":
                depth += 1
                current.append(cur.value)
            elif cur.value == "]":
                if depth == 0:
                    if current:
                        parts.append("".join(current).strip())
                    return parts, start_tok.line
                depth -= 1
                current.append(cur.value)
            elif cur.value == "," and depth == 0:
                parts.append("".join(current).strip())
                current = []
            else:
                current.append(cur.value)
        raise ManualPartitionError(
            errorCode=6, atLine=start_tok.line, message="Unterminated '[' partition"
        )

    def _check_partition_allowed(
        self,
        dtype_def: DataTypeDefinition,
        stype: StypeDefinition | None,
        part_spec: _PartitionSpec,
        line: int,
    ) -> None:
        if stype is None:
            raise ManualPartitionError(
                errorCode=7,
                atLine=line,
                message=f"Datatype {dtype_def.identifier!r} does not allow partitioning",
            )
        if stype.is_locked:
            raise ManualPartitionError(
                errorCode=8,
                atLine=line,
                message=f"Stype {stype.name!r} has locked fields and cannot be partitioned",
            )
        if not stype.is_partitionable:
            raise ManualPartitionError(
                errorCode=7,
                atLine=line,
                message=f"Stype {stype.name!r} is not partitionable",
            )
        if part_spec.has_range and not stype.allows_range:
            raise ManualPartitionError(
                errorCode=9,
                atLine=line,
                message=f"Stype {stype.name!r} does not allow range partitioning",
            )
        if part_spec.is_deep and not stype.allows_deep:
            raise ManualPartitionError(
                errorCode=10,
                atLine=line,
                message=f"Stype {stype.name!r} does not allow deep partitioning",
            )

    def _parse_struct_fields(
        self,
        dtype_def: DataTypeDefinition,
        terminator: str,
    ) -> dict[str, object]:
        values: list[object] = []
        idx = 0
        fields = dtype_def.fields
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                break
            if tok.value == ",":
                self._take()
                continue
            if idx >= len(fields):
                raise ManualDataError(
                    errorCode=4,
                    atLine=tok.line,
                    message=f"Too many values for {dtype_def.identifier!r} (expected {len(fields)})",
                )
            spec = fields[idx]
            val_tok = self._take()
            field_dtype = self._lookup_dtype(spec.type_name, val_tok.line)
            val = _coerce_scalar(val_tok.value, field_dtype, val_tok.line, quoted=val_tok.quoted)
            if spec.bounds is not None and isinstance(val, (int, float)) and not isinstance(val, bool):
                lo, hi = spec.bounds
                if not (lo <= val <= hi):
                    raise ManualDataError(
                        errorCode=5,
                        atLine=val_tok.line,
                        message=(
                            f"Value {val} for field '{spec.name}' of {dtype_def.identifier!r} "
                            f"is out of bounds [{lo}, {hi}]"
                        ),
                    )
            values.append(val)
            idx += 1
        else:
            raise ManualFormatError(
                errorCode=6,
                message=f"Expected {terminator!r} to close {dtype_def.identifier!r} tuple",
            )

        if len(values) != len(fields):
            raise ManualDataError(
                errorCode=6,
                message=(
                    f"Datatype {dtype_def.identifier!r} requires {len(fields)} values "
                    f"({', '.join(f.name for f in fields)}), got {len(values)}"
                ),
            )
        field_map = {spec.name: val for spec, val in zip(fields, values)}
        if not _is_known_host_target(dtype_def.host_target):
            created = _resolve_missing_host(dtype_def.host_target, self.missing_host, 0)
            if created is not None:
                return created(**field_map)
            return field_map
        if dtype_def.host_target in _CREATED_HOST_CLASSES:
            return _CREATED_HOST_CLASSES[dtype_def.host_target](**field_map)
        return field_map

    def _lookup_dtype(self, name: str, line: int) -> DataTypeDefinition:
        resolved = _resolve_dtype_name(name, self.registry)
        if resolved is None:
            raise ManualSentenceError(
                errorCode=3, atLine=line, message=f"Unknown datatype {name!r}"
            )
        return self.registry.datatypes[resolved]

    def _parse_value_for_type(self, type_expr: _TypeExpr) -> object:
        tok = self._peek()
        if tok is None:
            raise ManualFormatError(errorCode=5, message="Expected value before end of document")
        dtype_def = self.registry.datatypes[type_expr.name]

        if tok.value == "{":
            self._take()
            if dtype_def.fields:
                return self._parse_struct_fields(dtype_def, terminator="}")
            if dtype_def.host_target == "dict":
                inner_expr = type_expr.inner or (
                    _TypeExpr(name=dtype_def.partition) if dtype_def.partition else None
                )
                return self._parse_shelf(
                    _PartitionSpec(element_type=inner_expr), terminator="}"
                )
            if dtype_def.host_target == "list":
                inner_expr = type_expr.inner or (
                    _TypeExpr(name=dtype_def.partition) if dtype_def.partition else None
                )
                return self._parse_scope(
                    _PartitionSpec(element_type=inner_expr), terminator="}"
                )
            # Compound value inside a ranged slot (e.g. 2~str[2] -> { Yes, No, Maybe? })
            items: list[object] = []
            while (cur := self._peek()) is not None:
                if cur.value == "}":
                    self._take()
                    return items
                if cur.value == ",":
                    self._take()
                    continue
                elem_tok = self._take()
                items.append(
                    _coerce_scalar(elem_tok.value, dtype_def, elem_tok.line, quoted=elem_tok.quoted)
                )
            raise ManualFormatError(errorCode=4, message="Unterminated '{' value")

        self._take()
        return _coerce_scalar(
            tok.value, dtype_def, tok.line, quoted=tok.quoted, missing_host=self.missing_host
        )

    def _read_mold_row_types(self) -> list[_TypeExpr]:
        """Parse optional ``[str::int::boo]`` row-partitioning after a box identifier."""
        raw_bracket = self._read_partition_bracket()
        if raw_bracket is None:
            return []
        parts, p_line = raw_bracket
        joined = ",".join(parts)
        row_types: list[_TypeExpr] = []
        for segment in joined.split("::"):
            seg = segment.strip()
            if seg:
                row_types.append(_parse_type_expr_text(seg, self.registry, p_line))
        return row_types

    def _parse_mold_matrix(
        self,
        row_types: list[_TypeExpr],
        *,
        terminator: str = ";",
    ) -> list[list[object]]:
        """Parse a ``box``/``mold`` matrix with rows separated by ``::``."""
        rows: list[list[object]] = []
        current_row: list[object] = []
        row_idx = 0

        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                if current_row:
                    rows.append(current_row)
                return rows
            if tok.value == ",":
                self._take()
                continue
            # Row separator '::' (two consecutive ':' tokens)
            if tok.value == ":" and self._peek(1) is not None and self._peek(1).value == ":":  # type: ignore[union-attr]
                self._take()
                self._take()
                rows.append(current_row)
                current_row = []
                row_idx += 1
                continue

            # Explicit '<type>, <value>' cell vs row-partitioned cell
            if (
                not tok.quoted
                and _resolve_dtype_name(tok.value, self.registry) is not None
                and self._peek(1) is not None
                and self._peek(1).value == ","  # type: ignore[union-attr]
            ):
                cell_dtype = self._lookup_dtype(self._take().value, tok.line)
                self._expect(",")
                val_tok = self._take()
            else:
                cell_expr = row_types[row_idx] if row_idx < len(row_types) else _TypeExpr(name="any")
                cell_dtype = self.registry.datatypes[cell_expr.name]
                val_tok = self._take()

            current_row.append(
                _coerce_scalar(
                    val_tok.value,
                    cell_dtype,
                    val_tok.line,
                    quoted=val_tok.quoted,
                    missing_host=self.missing_host,
                )
            )

        raise ManualFormatError(
            errorCode=16, message=f"Expected {terminator!r} to close mold/box block"
        )

    def _parse_shelf(
        self, part_spec: _PartitionSpec | None, *, terminator: str = ";"
    ) -> dict[str, object]:
        result: dict[str, object] = {}
        idx = 0
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                break
            if tok.value == ",":
                self._take()
                continue

            inferred_expr = part_spec.element_type if part_spec else None
            # Check explicit '<datatype>, <key>, <value>' form
            if (
                self._peek(1) is not None
                and self._peek(1).value == ","  # type: ignore[union-attr]
                and self._peek(2) is not None
                and self._peek(3) is not None
                and self._peek(3).value in (",", ":")  # type: ignore[union-attr]
                and not tok.quoted
                and _resolve_dtype_name(tok.value, self.registry) is not None
            ):
                dtype_def = self._lookup_dtype(self._take().value, tok.line)
                self._expect(",")
                key_tok = self._take()
                sep = self._take()
                val = self._parse_member_rhs(dtype_def, sep, None)
            else:
                key_tok = self._take()
                sep = self._take()
                target_expr = inferred_expr or _TypeExpr(name="any")
                dtype_def = self.registry.datatypes[target_expr.name]
                val = self._parse_member_rhs(dtype_def, sep, target_expr)

            _assign_value(
                result,
                key_tok.value,
                val,
                key_tok.line,
                allow_overflow=self.allow_overflow,
                logs=self.overflow_events,
            )
            idx += 1
        else:
            raise ManualFormatError(
                errorCode=6, message=f"Expected {terminator!r} to close rec/shelf block"
            )

        return result

    def _parse_member_rhs(
        self,
        dtype_def: DataTypeDefinition,
        sep: _Token,
        type_expr: _TypeExpr | None,
    ) -> object:
        if sep.value == ":":
            if dtype_def.fields:
                return self._parse_struct_fields(dtype_def, terminator=";")
            if dtype_def.host_target == "dict":
                inner = type_expr.inner if type_expr else None
                return self._parse_shelf(
                    _PartitionSpec(element_type=inner) if inner else None, terminator=";"
                )
            if dtype_def.host_target == "list":
                inner = type_expr.inner if type_expr else None
                return self._parse_scope(
                    _PartitionSpec(element_type=inner) if inner else None, terminator=";"
                )
            return self._parse_compound_values(dtype_def, terminator=";")

        if sep.value == ",":
            effective = type_expr or _TypeExpr(name=dtype_def.identifier)
            return self._parse_value_for_type(effective)

        raise ManualSentenceError(
            errorCode=5,
            atLine=sep.line,
            message=f"Expected ',' or ':' after key, found {sep.value!r}",
        )

    def _parse_scope(
        self, part_spec: _PartitionSpec | None, *, terminator: str = ";"
    ) -> list[object]:
        raw_items: list[tuple[DataTypeDefinition | None, _Token | list[object], int]] = []
        # For ranged arrays with '<<' (end-relative rules), we collect raw tokens first
        # so we know the final element count when matching end-relative indices.
        if part_spec and any(r.direction == "end" for r in part_spec.rules):
            return self._parse_ranged_scope(part_spec, terminator=terminator)

        result: list[object] = []
        idx = 0
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                return result
            if tok.value == ",":
                self._take()
                continue

            if (
                not tok.quoted
                and _resolve_dtype_name(tok.value, self.registry) is not None
                and self._peek(1) is not None
                and self._peek(1).value == ","  # type: ignore[union-attr]
            ):
                dtype_def = self._lookup_dtype(self._take().value, tok.line)
                self._expect(",")
                item_expr = _TypeExpr(name=dtype_def.identifier)
            else:
                matched = part_spec.type_for_index(idx) if part_spec else None
                item_expr = matched or _TypeExpr(name="any")

            result.append(self._parse_value_for_type(item_expr))
            idx += 1

        raise ManualFormatError(
            errorCode=7, message=f"Expected {terminator!r} to close arr/scope block"
        )

    def _parse_ranged_scope(
        self, part_spec: _PartitionSpec, *, terminator: str
    ) -> list[object]:
        raw_nodes: list[tuple[_Token, bool]] = []
        brace_groups: dict[int, list[_Token]] = {}
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                break
            if tok.value == ",":
                self._take()
                continue
            if tok.value == "{":
                start_tok = self._take()
                group: list[_Token] = []
                while (cur := self._peek()) is not None:
                    if cur.value == "}":
                        self._take()
                        break
                    if cur.value == ",":
                        self._take()
                        continue
                    group.append(self._take())
                brace_groups[len(raw_nodes)] = group
                raw_nodes.append((start_tok, True))
            else:
                raw_nodes.append((self._take(), False))
        else:
            raise ManualFormatError(
                errorCode=7, message=f"Expected {terminator!r} to close arr/scope block"
            )

        total = len(raw_nodes)
        output: list[object] = []
        for idx, (tok, is_group) in enumerate(raw_nodes):
            item_expr = part_spec.type_for_index(idx, total=total) or _TypeExpr(name="any")
            dtype_def = self.registry.datatypes[item_expr.name]
            if is_group:
                group_tokens = brace_groups[idx]
                output.append(
                    [
                        _coerce_scalar(gt.value, dtype_def, gt.line, quoted=gt.quoted)
                        for gt in group_tokens
                    ]
                )
            else:
                output.append(_coerce_scalar(tok.value, dtype_def, tok.line, quoted=tok.quoted))
        return output

    def _parse_compound_values(
        self, dtype_def: DataTypeDefinition, *, terminator: str = ";"
    ) -> list[object]:
        items: list[object] = []
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                return items
            if tok.value == ",":
                self._take()
                continue
            val_tok = self._take()
            items.append(
                _coerce_scalar(val_tok.value, dtype_def, val_tok.line, quoted=val_tok.quoted)
            )
        raise ManualFormatError(
            errorCode=10,
            message=f"Expected {terminator!r} to close {dtype_def.identifier} compound block",
        )

    def _parse_auto_block(
        self, dtype_def: DataTypeDefinition, *, terminator: str = ";"
    ) -> dict[str, object]:
        """Parse an ``auto`` organizer block, hoisting entries into the caller's scope."""
        collected: dict[str, object] = {}
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                return collected
            if tok.value == ",":
                self._take()
                continue
            key_tok = self._take()
            sep = self._take()
            elem_expr = (
                _TypeExpr(name=dtype_def.partition)
                if dtype_def.partition
                else _TypeExpr(name=dtype_def.identifier)
            )
            if sep.value == ":":
                if dtype_def.fields:
                    val: object = self._parse_struct_fields(dtype_def, terminator=";")
                elif dtype_def.host_target == "dict":
                    val = self._parse_shelf(
                        _PartitionSpec(element_type=elem_expr if dtype_def.partition else None),
                        terminator=";",
                    )
                elif dtype_def.host_target == "list":
                    val = self._parse_scope(
                        _PartitionSpec(element_type=elem_expr if dtype_def.partition else None),
                        terminator=";",
                    )
                else:
                    val = self._parse_compound_values(dtype_def, terminator=";")
            elif sep.value == ",":
                val = self._parse_value_for_type(_TypeExpr(name=dtype_def.identifier))
            else:
                raise ManualSentenceError(
                    errorCode=5,
                    atLine=sep.line,
                    message=f"Expected ',' or ':' after identifier {key_tok.value!r}, found {sep.value!r}",
                )
            _assign_value(
                collected,
                key_tok.value,
                val,
                key_tok.line,
                allow_overflow=self.allow_overflow,
                logs=self.overflow_events,
            )
        raise ManualFormatError(
            errorCode=8,
            message=f"Expected {terminator!r} to close {dtype_def.identifier}: auto block",
        )

    def parse(self) -> dict[str, object]:
        data: dict[str, object] = {}
        while (tok := self._peek()) is not None:
            if tok.value == ";":
                self._take()
                continue

            if not tok.quoted and tok.value == "file":
                nxt = self._peek(1)
                if nxt is not None and nxt.value == ":":
                    self._take()
                    self._take()
                    self._parse_file_header()
                    continue

            if not tok.quoted and tok.value == "use":
                nxt = self._peek(1)
                if nxt is not None and nxt.value == ":":
                    self._take()
                    self._take()
                    self._parse_use_directive()
                    continue

            if not tok.quoted and tok.value == "link":
                nxt = self._peek(1)
                if nxt is not None and nxt.value in (":", ","):
                    self._take()
                    self._parse_link_directive(data)
                    continue

            dtype_tok = self._take()
            dtype_def = self._lookup_dtype(dtype_tok.value, dtype_tok.line)

            raw_partition = self._read_partition_bracket()
            part_spec: _PartitionSpec | None = None
            if raw_partition is not None:
                parts, p_line = raw_partition
                part_spec = _parse_partition_spec(parts, self.registry, p_line)

            sep = self._take()

            if sep.value == ":":
                # Auto organizer block
                auto_stype = _stype_for_emit(dtype_def, "hoist")
                if part_spec is not None:
                    self._check_partition_allowed(dtype_def, auto_stype, part_spec, dtype_tok.line)
                hoisted = self._parse_auto_block(dtype_def, terminator=";")
                for k, v in hoisted.items():
                    _assign_value(
                        data,
                        k,
                        v,
                        dtype_tok.line,
                        allow_overflow=self.allow_overflow,
                        logs=self.overflow_events,
                    )
                continue

            if sep.value == ",":
                name_tok = self._take()
                # Support optional mold row-partition right after identifier: box, myBox[str::int::boo]:
                mold_row_types: list[_TypeExpr] = []
                if _stype_for_emit(dtype_def, "matrix") is not None and self._peek() is not None and self._peek().value == "[":  # type: ignore[union-attr]
                    mold_row_types = self._read_mold_row_types()
                after_name = self._take()

                if after_name.value == ";":
                    if part_spec is not None:
                        entry_stype = _stype_for_emit(dtype_def, "member")
                        self._check_partition_allowed(dtype_def, entry_stype, part_spec, dtype_tok.line)
                    _assign_value(
                        data,
                        name_tok.value,
                        _default_for_dtype(dtype_def),
                        name_tok.line,
                        allow_overflow=self.allow_overflow,
                        logs=self.overflow_events,
                    )
                    continue

                if after_name.value == ":":
                    matrix_stype = _stype_for_emit(dtype_def, "matrix")
                    if matrix_stype is not None:
                        if part_spec is not None and not mold_row_types:
                            if part_spec.element_type is not None:
                                mold_row_types = [part_spec.element_type]
                        val: object = self._parse_mold_matrix(mold_row_types, terminator=";")
                    elif dtype_def.fields:
                        struct_stype = _stype_for_emit(dtype_def, "struct")
                        if part_spec is not None:
                            self._check_partition_allowed(
                                dtype_def, struct_stype, part_spec, dtype_tok.line
                            )
                        val = self._parse_struct_fields(dtype_def, terminator=";")
                    elif dtype_def.host_target == "dict":
                        map_stype = _stype_for_emit(dtype_def, "map")
                        if part_spec is not None:
                            self._check_partition_allowed(
                                dtype_def, map_stype, part_spec, dtype_tok.line
                            )
                        elif dtype_def.partition:
                            part_spec = _PartitionSpec(element_type=_TypeExpr(name=dtype_def.partition))
                        val = self._parse_shelf(part_spec, terminator=";")
                    elif dtype_def.host_target == "list":
                        list_stype = _stype_for_emit(dtype_def, "list")
                        if part_spec is not None:
                            self._check_partition_allowed(
                                dtype_def, list_stype, part_spec, dtype_tok.line
                            )
                        elif dtype_def.partition:
                            part_spec = _PartitionSpec(element_type=_TypeExpr(name=dtype_def.partition))
                        val = self._parse_scope(part_spec, terminator=";")
                    else:
                        group_stype = _stype_for_emit(dtype_def, "group")
                        if part_spec is not None:
                            self._check_partition_allowed(
                                dtype_def, group_stype, part_spec, dtype_tok.line
                            )
                        val = self._parse_compound_values(dtype_def, terminator=";")
                    _assign_value(
                        data,
                        name_tok.value,
                        val,
                        name_tok.line,
                        allow_overflow=self.allow_overflow,
                        logs=self.overflow_events,
                    )
                    continue

                if after_name.value == ",":
                    nxt = self._peek()
                    if nxt is not None and nxt.value == "{":
                        matrix_stype = _stype_for_emit(dtype_def, "matrix")
                        if matrix_stype is not None:
                            self._take()
                            val = self._parse_mold_matrix(mold_row_types, terminator="}")
                        elif dtype_def.fields:
                            struct_stype = _stype_for_emit(dtype_def, "struct")
                            if part_spec is not None:
                                self._check_partition_allowed(
                                    dtype_def, struct_stype, part_spec, dtype_tok.line
                                )
                            self._take()
                            val = self._parse_struct_fields(dtype_def, terminator="}")
                        elif dtype_def.host_target == "dict":
                            map_stype = _stype_for_emit(dtype_def, "map")
                            if part_spec is not None:
                                self._check_partition_allowed(
                                    dtype_def, map_stype, part_spec, dtype_tok.line
                                )
                            elif dtype_def.partition:
                                part_spec = _PartitionSpec(
                                    element_type=_TypeExpr(name=dtype_def.partition)
                                )
                            self._take()
                            val = self._parse_shelf(part_spec, terminator="}")
                        elif dtype_def.host_target == "list":
                            list_stype = _stype_for_emit(dtype_def, "list")
                            if part_spec is not None:
                                self._check_partition_allowed(
                                    dtype_def, list_stype, part_spec, dtype_tok.line
                                )
                            elif dtype_def.partition:
                                part_spec = _PartitionSpec(
                                    element_type=_TypeExpr(name=dtype_def.partition)
                                )
                            self._take()
                            val = self._parse_scope(part_spec, terminator="}")
                        else:
                            group_stype = _stype_for_emit(dtype_def, "group")
                            if part_spec is not None:
                                self._check_partition_allowed(
                                    dtype_def, group_stype, part_spec, dtype_tok.line
                                )
                            self._take()
                            val = self._parse_compound_values(dtype_def, terminator="}")
                    else:
                        if part_spec is not None:
                            entry_stype = _stype_for_emit(dtype_def, "member")
                            self._check_partition_allowed(
                                dtype_def, entry_stype, part_spec, dtype_tok.line
                            )
                        val_tok = self._take()
                        val = _coerce_scalar(
                            val_tok.value,
                            dtype_def,
                            val_tok.line,
                            quoted=val_tok.quoted,
                            missing_host=self.missing_host,
                        )
                    self._expect(";")
                    _assign_value(
                        data,
                        name_tok.value,
                        val,
                        name_tok.line,
                        allow_overflow=self.allow_overflow,
                        logs=self.overflow_events,
                    )
                    continue

                raise ManualSentenceError(
                    errorCode=5,
                    atLine=after_name.line,
                    message=(
                        f"Expected ',', ':', or ';' after identifier {name_tok.value!r}, "
                        f"found {after_name.value!r}"
                    ),
                )

            raise ManualSentenceError(
                errorCode=6,
                atLine=sep.line,
                message=f"Expected ',' or ':' after datatype {dtype_tok.value!r}, found {sep.value!r}",
            )

        return data


def interpret_cma(
    source: str,
    registry: SchemeRegistry | None = None,
    *,
    schemes: list[str | Path] | None = None,
    base_dir: Path | None = None,
    allow_overflow: bool | None = None,
    missing_host: MissingHostPolicy = "strict",
) -> dict[str, object]:
    """Parse and interpret Complex Manual (.cma) source text into a Python dict."""
    from ..core.registry import ManualScheme

    active_registry = registry if registry is not None else load_msh(_COMMON_SCHEME_PATH)
    active_registry = ManualScheme.build_registry(active_registry)
    if schemes:
        for scheme_path in schemes:
            active_registry = merge_registries(active_registry, load_msh(scheme_path))
    parser = _CMAParser(
        source,
        active_registry,
        base_dir=base_dir,
        allow_overflow=allow_overflow,
        missing_host=missing_host,
    )
    return parser.parse()
