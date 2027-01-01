"""Parser and runner for Manual .dea (Decoding and Encoding Algorithm) v2 files.

A ``.dea`` file declares a declarative lifecycle matching Manual's phases:
- ``ini:`` compatibility and defaults (``accept``, ``allow_comments``, ``allow_overflow``)
- ``dec:`` ``pre``, ``mid``, ``pos`` decoding pipeline
- ``enc:`` ``pre``, ``mid``, ``pos`` encoding pipeline
- Optional ``use: 'default.dea';`` composition to override only selected steps
- Optional Python hook registration via ``ManualDEA.register_hook(name, fn)``
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING

from ..core.enums import ManualVariantType
from ..core.errors import ManualDEADecodeError, ManualDEAEncodeError
from .complex_interpreter import interpret_cma
from .encoder import EncodingConfig, encode_data
from .interpreter import interpret_sma
from .scheme import ManualToken, MSHSyntaxError, SchemeRegistry, _lex, _parse_literal, _unquote

if TYPE_CHECKING:
    from ..documents.complex import ComplexManual
    from ..documents.simple import SimpleManual

_BUNDLED_DEA_DIR = Path(__file__).resolve().parents[1] / "dea"
DEFAULT_DEA_PATH = _BUNDLED_DEA_DIR / "default.dea"

DEAHook = Callable[[object], object]


class DEASyntaxError(ValueError):
    """Raised when a .dea document cannot be parsed."""

    def __init__(self, message: str, line: int = 1, column: int = 1):
        self.line = line
        self.column = column
        super().__init__(f"{message} at line {line}, column {column}")


@dataclass(frozen=True)
class DEADefinition:
    """Parsed declarative .dea definition."""

    name: str = "default"
    ini: dict[str, object] = field(default_factory=dict)
    dec: dict[str, dict[str, object]] = field(default_factory=lambda: {"pre": {}, "mid": {}, "pos": {}})
    enc: dict[str, dict[str, object]] = field(default_factory=lambda: {"pre": {}, "mid": {}, "pos": {}})
    uses: tuple[str, ...] = ()


def _merge_dea(base: DEADefinition, overlay: DEADefinition) -> DEADefinition:
    ini = {**base.ini, **overlay.ini}
    dec = {
        phase: {**base.dec.get(phase, {}), **overlay.dec.get(phase, {})}
        for phase in ("pre", "mid", "pos")
    }
    enc = {
        phase: {**base.enc.get(phase, {}), **overlay.enc.get(phase, {})}
        for phase in ("pre", "mid", "pos")
    }
    return DEADefinition(
        name=overlay.name or base.name,
        ini=ini,
        dec=dec,
        enc=enc,
        uses=tuple(dict.fromkeys((*base.uses, *overlay.uses))),
    )


def _pairs_to_dict(values: list[object], section: str, token: ManualToken) -> dict[str, object]:
    if len(values) % 2:
        raise DEASyntaxError(
            f"Malformed key/value block in '{section}'", token.line, token.column
        )
    out: dict[str, object] = {}
    for i in range(0, len(values), 2):
        key_tok, raw_val = values[i], values[i + 1]
        if not isinstance(key_tok, ManualToken):
            raise DEASyntaxError(
                f"Expected key name in '{section}'", token.line, token.column
            )
        key = _unquote(key_tok.value)
        if isinstance(raw_val, list):
            parsed = _parse_literal(raw_val)
            if isinstance(parsed, list):
                parsed = [
                    x.lstrip("&") if isinstance(x, str) and x.startswith("&") else x
                    for x in parsed
                ]
            out[key] = parsed
        elif isinstance(raw_val, ManualToken):
            raw_text = _unquote(raw_val.value)
            if not raw_val.quoted and raw_text.startswith("&"):
                out[key] = raw_text.lstrip("&")
            else:
                out[key] = _parse_literal(raw_val)
        else:
            out[key] = raw_val
    return out


class _DEAParser:
    def __init__(self, source: str, *, base_dir: Path | None = None, name: str = "custom"):
        try:
            self.tokens = _lex(source)
        except MSHSyntaxError as exc:
            raise DEASyntaxError(str(exc), exc.line, exc.column) from exc
        self.index = 0
        self.base_dir = base_dir
        self.name = name

    def _peek(self) -> ManualToken | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def _take(self) -> ManualToken:
        tok = self._peek()
        if tok is None:
            raise DEASyntaxError("Unexpected end of .dea file")
        self.index += 1
        return tok

    def _expect(self, value: str) -> ManualToken:
        tok = self._take()
        if tok.value != value:
            raise DEASyntaxError(
                f"Expected {value!r}, found {tok.value!r}", tok.line, tok.column
            )
        return tok

    def _sequence(self, terminator: str) -> list[object]:
        values: list[object] = []
        while True:
            tok = self._peek()
            if tok is None:
                raise DEASyntaxError(f"Expected {terminator!r} before end of file")
            if tok.value == terminator:
                self._take()
                return values
            if tok.value == "{":
                self._take()
                values.append(self._sequence("}"))
            elif tok.value == ",":
                self._take()
            elif tok.value in ("}", ";"):
                raise DEASyntaxError(
                    f"Unexpected delimiter {tok.value!r}", tok.line, tok.column
                )
            else:
                values.append(self._take())

    def _resolve_use_path(self, ref: str, token: ManualToken) -> Path:
        ref_path = Path(ref)
        candidates: list[Path] = []
        if ref_path.is_absolute():
            candidates.append(ref_path)
        else:
            if self.base_dir is not None:
                candidates.append(self.base_dir / ref_path)
            candidates.append(_BUNDLED_DEA_DIR / ref_path)
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        raise DEASyntaxError(
            f"Cannot find referenced DEA file {ref!r}", token.line, token.column
        )

    def parse(self) -> DEADefinition:
        base = DEADefinition(name=self.name)
        uses: list[str] = []
        ini: dict[str, object] = {}
        dec: dict[str, dict[str, object]] = {"pre": {}, "mid": {}, "pos": {}}
        enc: dict[str, dict[str, object]] = {"pre": {}, "mid": {}, "pos": {}}

        while self._peek() is not None:
            section = self._take()
            if section.value == "file":
                self._expect(":")
                self._sequence(";")
                continue
            if section.value == "use":
                self._expect(":")
                for item in self._sequence(";"):
                    if not isinstance(item, ManualToken):
                        raise DEASyntaxError(
                            "Expected path string in 'use:'", section.line, section.column
                        )
                    ref = _unquote(item.value)
                    uses.append(ref)
                    ref_path = self._resolve_use_path(ref, item)
                    base = _merge_dea(base, load_dea(ref_path))
                continue
            if section.value not in ("ini", "dec", "enc"):
                raise DEASyntaxError(
                    f"Unsupported .dea section {section.value!r}; expected 'ini', 'dec', or 'enc'",
                    section.line,
                    section.column,
                )
            self._expect(":")
            items = self._sequence(";")
            if section.value == "ini":
                ini.update(_pairs_to_dict(items, "ini", section))
            else:
                target = dec if section.value == "dec" else enc
                if len(items) % 2:
                    raise DEASyntaxError(
                        f"Malformed phase block in '{section.value}'",
                        section.line,
                        section.column,
                    )
                for i in range(0, len(items), 2):
                    phase_tok, phase_body = items[i], items[i + 1]
                    if not isinstance(phase_tok, ManualToken) or not isinstance(phase_body, list):
                        raise DEASyntaxError(
                            f"Phase declaration in '{section.value}' must be '<phase>, {{ ... }}'",
                            section.line,
                            section.column,
                        )
                    phase_name = _unquote(phase_tok.value)
                    if phase_name not in ("pre", "mid", "pos"):
                        raise DEASyntaxError(
                            f"Unknown phase {phase_name!r} in '{section.value}'; "
                            "expected 'pre', 'mid', or 'pos'",
                            phase_tok.line,
                            phase_tok.column,
                        )
                    target[phase_name].update(
                        _pairs_to_dict(phase_body, f"{section.value}.{phase_name}", phase_tok)
                    )

        local = DEADefinition(name=self.name, ini=ini, dec=dec, enc=enc, uses=tuple(uses))
        return _merge_dea(base, local)


def parse_dea(source: str, *, base_dir: Path | None = None, name: str = "custom") -> DEADefinition:
    """Parse .dea source text into a DEADefinition."""
    return _DEAParser(source, base_dir=base_dir, name=name).parse()


def load_dea(path: str | Path) -> DEADefinition:
    """Load and parse a .dea file from disk."""
    file_path = Path(path)
    if file_path.suffix != ".dea":
        raise ValueError("Expected a .dea file")
    return parse_dea(
        file_path.read_text(encoding="utf-8"),
        base_dir=file_path.resolve().parent,
        name=file_path.stem,
    )


def _minify_text(text: str) -> str:
    """Collapse indentation and redundant newlines while preserving quoted strings."""
    lines: list[str] = []
    for raw in text.splitlines():
        stripped = raw.strip()
        if stripped:
            lines.append(stripped)
    return " ".join(lines)


def _apply_hook(
    hook_name: object,
    value: object,
    hooks: dict[str, DEAHook],
    error_cls: type[Exception],
) -> object:
    if not hook_name:
        return value
    name = str(hook_name)
    fn = hooks.get(name)
    if fn is None:
        raise error_cls(errorCode=1, message=f"Unregistered DEA hook {name!r}")
    return fn(value)


def run_dea_decode(
    source: str,
    dea: DEADefinition,
    *,
    variant: ManualVariantType = ManualVariantType.SIMPLE,
    registry: SchemeRegistry | None = None,
    base_dir: Path | None = None,
    hooks: dict[str, DEAHook] | None = None,
) -> dict[str, object]:
    """Execute a DEADefinition's ``dec`` pipeline against source text."""
    hook_map = hooks or {}

    # ini checks
    accept_raw = dea.ini.get("accept")
    if isinstance(accept_raw, list) and accept_raw:
        allowed = {str(x).lstrip("&").lower() for x in accept_raw}
        tag = "sma" if variant == ManualVariantType.SIMPLE else "cma"
        if tag not in allowed:
            raise ManualDEADecodeError(
                errorCode=2,
                message=f"DEA {dea.name!r} does not accept '.{tag}' manuals",
            )

    text: object = source
    pre = dea.dec.get("pre", {})
    if pre.get("strip_bom") and isinstance(text, str):
        text = text.lstrip("\ufeff")
    if pre.get("normalize_newlines") and isinstance(text, str):
        text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = _apply_hook(pre.get("hook"), text, hook_map, ManualDEADecodeError)

    if not isinstance(text, str):
        raise ManualDEADecodeError(
            errorCode=3,
            message="DEA decode 'pre' hook must return str before parsing",
        )

    allow_comments = bool(dea.ini.get("allow_comments", True))
    allow_overflow = dea.ini.get("allow_overflow")
    overflow_opt = None if allow_overflow is None else bool(allow_overflow)

    mid = dea.dec.get("mid", {})
    if mid.get("parse", True):
        if variant == ManualVariantType.COMPLEX:
            data: object = interpret_cma(
                text,
                registry=registry,
                base_dir=base_dir,
                allow_overflow=overflow_opt,
            )
        else:
            data = interpret_sma(
                text,
                registry=registry,
                allow_comments=allow_comments,
                allow_overflow=overflow_opt,
            )
    else:
        data = {}

    data = _apply_hook(mid.get("hook"), data, hook_map, ManualDEADecodeError)

    pos = dea.dec.get("pos", {})
    if pos.get("sort_keys") and isinstance(data, dict):
        data = {k: data[k] for k in sorted(data)}
    data = _apply_hook(pos.get("hook"), data, hook_map, ManualDEADecodeError)

    if not isinstance(data, dict):
        raise ManualDEADecodeError(
            errorCode=4,
            message="DEA decode pipeline must produce a dict",
        )
    return data


def run_dea_encode(
    manual_or_data: SimpleManual | ComplexManual | dict[str, object],
    dea: DEADefinition,
    *,
    source: str | None = None,
    hooks: dict[str, DEAHook] | None = None,
) -> str:
    """Execute a DEADefinition's ``enc`` pipeline against a Manual or dict."""
    hook_map = hooks or {}
    if isinstance(manual_or_data, dict):
        data: object = dict(manual_or_data)
        raw_source = source
    else:
        data = dict(manual_or_data.content)
        raw_source = source if source is not None else getattr(manual_or_data, "source", None)

    pre = dea.enc.get("pre", {})
    if pre.get("sort_keys") and isinstance(data, dict):
        data = {k: data[k] for k in sorted(data)}
    data = _apply_hook(pre.get("hook"), data, hook_map, ManualDEAEncodeError)

    if not isinstance(data, dict):
        raise ManualDEAEncodeError(
            errorCode=2,
            message="DEA encode 'pre' hook must produce a dict",
        )

    mid = dea.enc.get("mid", {})
    pos = dea.enc.get("pos", {})

    cfg = EncodingConfig(
        mode=str(mid.get("mode", "preserve")),  # type: ignore[arg-type]
        container_style=str(mid.get("container_style", "preserve")),  # type: ignore[arg-type]
        indent=int(mid.get("indent", 4)),
        preserve_metadata=bool(pos.get("preserve_metadata", True)),
        preserve_comments=bool(pos.get("preserve_comments", True)),
    )

    text: object = encode_data(data, cfg, source=raw_source)
    text = _apply_hook(mid.get("hook"), text, hook_map, ManualDEAEncodeError)

    if isinstance(text, str):
        if pos.get("minify"):
            text = _minify_text(text)
        if pos.get("trailing_newline") and text and not text.endswith("\n"):
            text += "\n"
    text = _apply_hook(pos.get("hook"), text, hook_map, ManualDEAEncodeError)

    if not isinstance(text, str):
        raise ManualDEAEncodeError(
            errorCode=3,
            message="DEA encode pipeline must produce a str",
        )
    return text
