"""Phase III interpreter for Simple Manual (.sma) documents.

Supports the core stypes and datatypes declared in ``schemes/common.msh``:
- Stypes: ``entry``, ``auto``, ``shelf`` (``rec``), ``scope`` (``arr``)
- Datatypes: ``any``, ``str``, ``int``, ``boo``, ``rec``, ``arr``
- Partitioned type hints: ``rec[int], name: ...;`` and ``arr[str], name: ...;``
- Optional ``file: ... ;`` metadata header (skipped cleanly)
- Single-line ``//`` comments and single/double quoted strings with escapes
"""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator
from pathlib import Path
import re
from typing import TYPE_CHECKING, NamedTuple

from ..core.enums import ContentStringType, ManualLogType
from ..core.errors import ManualDataError, ManualFormatError, ManualSentenceError
from .scheme import SchemeRegistry, load_msh

if TYPE_CHECKING:
    from ..documents.simple import SimpleManual

_COMMON_SCHEME_PATH = Path(__file__).resolve().parents[1] / "schemes" / "common.msh"

_BOOL_TRUE = {"true", "t", "yes", "y", "1"}
_BOOL_FALSE = {"false", "f", "no", "n", "0"}
_PUNCTUATION = set(",:;{}[]")


class _Token(NamedTuple):
    value: str
    line: int
    column: int
    quoted: bool = False


def _unescape(raw: str) -> str:
    """Unescape common backslash sequences inside a quoted string body."""
    out: list[str] = []
    i = 0
    mapping = {"n": "\n", "t": "\t", "r": "\r", "\\": "\\", "'": "'", '"': '"'}
    while i < len(raw):
        ch = raw[i]
        if ch == "\\" and i + 1 < len(raw):
            nxt = raw[i + 1]
            out.append(mapping.get(nxt, "\\" + nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


_LEX_WITH_COMMENTS = re.compile(
    r'(\s+)'
    r'|(//[^\n]*)'
    r'|("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')'
    r'|([,:;{}\[\]])'
    r'|(["\'])'
    r'|((?:[^,:;{}\[\]"\'/]+|/(?!\/))+)'
)
_LEX_NO_COMMENTS = re.compile(
    r'(\s+)'
    r'|("(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\')'
    r'|([,:;{}\[\]])'
    r'|(["\'])'
    r'|([^,:;{}\[\]"\']+)'
)


def _iter_tokens(source: str, *, allow_comments: bool = True) -> Iterator[_Token]:
    """Lazily yield tokens from manual source text with line/column positions."""
    line = 1
    line_start = 0

    if allow_comments:
        for match in _LEX_WITH_COMMENTS.finditer(source):
            kind = match.lastindex
            start = match.start()
            if kind == 1:  # whitespace
                ws = match.group(1)
                if "\n" in ws:
                    line += ws.count("\n")
                    line_start = start + ws.rfind("\n") + 1
            elif kind == 2:  # comment
                continue
            elif kind == 3:  # quoted string
                raw = match.group(3)
                body = raw[1:-1]
                if "\\" in body:
                    body = _unescape(body)
                yield _Token(body, line, start - line_start + 1, True)
                if "\n" in raw:
                    line += raw.count("\n")
                    line_start = start + raw.rfind("\n") + 1
            elif kind == 4:  # punctuation
                yield _Token(match.group(4), line, start - line_start + 1)
            elif kind == 6:  # unquoted text
                raw = match.group(6)
                stripped = raw.rstrip()
                if stripped:
                    yield _Token(stripped, line, start - line_start + 1, False)
                if "\n" in raw:
                    line += raw.count("\n")
                    line_start = start + raw.rfind("\n") + 1
            else:  # kind == 5: unterminated quote
                raise ManualFormatError(
                    errorCode=2,
                    atLine=line,
                    message="unterminated quoted string",
                )
    else:
        for match in _LEX_NO_COMMENTS.finditer(source):
            kind = match.lastindex
            start = match.start()
            if kind == 1:  # whitespace
                ws = match.group(1)
                if "\n" in ws:
                    line += ws.count("\n")
                    line_start = start + ws.rfind("\n") + 1
            elif kind == 2:  # quoted string
                raw = match.group(2)
                body = raw[1:-1]
                if "\\" in body:
                    body = _unescape(body)
                yield _Token(body, line, start - line_start + 1, True)
                if "\n" in raw:
                    line += raw.count("\n")
                    line_start = start + raw.rfind("\n") + 1
            elif kind == 3:  # punctuation
                yield _Token(match.group(3), line, start - line_start + 1)
            elif kind == 5:  # unquoted text
                raw = match.group(5)
                stripped = raw.rstrip()
                if stripped:
                    yield _Token(stripped, line, start - line_start + 1, False)
                if "\n" in raw:
                    line += raw.count("\n")
                    line_start = start + raw.rfind("\n") + 1
            else:  # kind == 4: unterminated quote
                raise ManualFormatError(
                    errorCode=2,
                    atLine=line,
                    message="unterminated quoted string",
                )


def _lex_sma(source: str, *, allow_comments: bool = True) -> list[_Token]:
    """Lex manual source text into a list of flat tokens with line/column positions."""
    return list(_iter_tokens(source, allow_comments=allow_comments))


def _default_value(datatype: str) -> object:
    """Return a fresh default value when an entry omits its value."""
    match datatype:
        case "str":
            return ""
        case "int":
            return 0
        case "boo":
            return False
        case "any":
            return None
        case "rec":
            return {}
        case "arr":
            return []
        case _:
            return None


def _coerce_value(token_value: str, datatype: str, line: int, quoted: bool = False) -> object:
    """Convert a scalar token string into a Python value for ``datatype``."""
    match datatype:
        case "str":
            return token_value
        case "int":
            if quoted:
                raise ManualDataError(
                    errorCode=1,
                    atLine=line,
                    message=f"Expected integer, got quoted string {token_value!r}",
                )
            try:
                return int(token_value)
            except ValueError:
                try:
                    return float(token_value)
                except ValueError as exc:
                    raise ManualDataError(
                        errorCode=1,
                        atLine=line,
                        message=f"Invalid integer value: {token_value!r}",
                    ) from exc
        case "boo":
            lower = token_value.strip().lower()
            if lower in _BOOL_TRUE:
                return True
            if lower in _BOOL_FALSE:
                return False
            raise ManualDataError(
                errorCode=2,
                atLine=line,
                message=f"Invalid boolean value: {token_value!r}",
            )
        case "any":
            if quoted:
                return token_value
            lower = token_value.strip().lower()
            if lower == "true":
                return True
            if lower == "false":
                return False
            try:
                return int(token_value)
            except ValueError:
                pass
            try:
                return float(token_value)
            except ValueError:
                pass
            return token_value
        case _:
            return token_value


def _merge_values(existing: object, incoming: object) -> object:
    """Merge an overflowing value into an existing entry with the same key."""
    if isinstance(existing, dict) and isinstance(incoming, dict):
        merged = dict(existing)
        for sub_key, sub_val in incoming.items():
            if sub_key in merged:
                merged[sub_key] = _merge_values(merged[sub_key], sub_val)
            else:
                merged[sub_key] = sub_val
        return merged
    if isinstance(existing, list) and isinstance(incoming, list):
        return [*existing, *incoming]
    if isinstance(existing, list):
        return [*existing, incoming]
    if isinstance(incoming, list):
        return [existing, *incoming]
    return [existing, incoming]


def _assign_value(
    target: dict[str, object],
    key: str,
    value: object,
    line: int,
    *,
    allow_overflow: bool = True,
    logs: list[tuple[int, str]] | None = None,
) -> None:
    """Assign ``value`` to ``target[key]``, merging or raising on duplicates."""
    if key in target:
        if not allow_overflow:
            raise ManualDataError(
                errorCode=3,
                atLine=line,
                message=f"Duplicate key {key!r} is not allowed when overflowing is disabled",
            )
        target[key] = _merge_values(target[key], value)
        if logs is not None:
            logs.append((line, key))
    else:
        target[key] = value


class _SMAParser:
    def __init__(
        self,
        source: str,
        registry: SchemeRegistry,
        *,
        allow_comments: bool = True,
        allow_overflow: bool | None = None,
    ):
        self._token_iter: Iterator[_Token] = _iter_tokens(source, allow_comments=allow_comments)
        self._buffer: deque[_Token] = deque()
        self.registry = registry
        self.overflow_events: list[tuple[int, str]] = []
        self._explicit_allow_overflow = allow_overflow
        self.allow_overflow: bool = True if allow_overflow is None else allow_overflow
        self.metadata: dict[str, object] = {}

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
            raise ManualFormatError(
                errorCode=3,
                message="Unexpected end of manual document",
            )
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

    def _resolve_datatype(self, name: str) -> str | None:
        if name in self.registry.datatypes:
            return name
        return self.registry.enum_names.get(name.upper())

    def _skip_semicolons(self) -> None:
        while (tok := self._peek()) is not None and tok.value == ";":
            self._take()

    def _parse_file_header(self) -> None:
        """Scan a ``file: ... ;`` metadata header and apply supported flags.

        Currently extracts ``overflowing`` / ``overflow`` boolean settings.
        """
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

        # Look for top-level key, value pairs such as: overflowing, false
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
                val_tok = header_tokens[i + 2]
                lower = val_tok.value.strip().lower()
                if lower in _BOOL_TRUE:
                    self.metadata["overflowing"] = True
                    if self._explicit_allow_overflow is None:
                        self.allow_overflow = True
                elif lower in _BOOL_FALSE:
                    self.metadata["overflowing"] = False
                    if self._explicit_allow_overflow is None:
                        self.allow_overflow = False
                i += 3
                continue
            i += 1

    def _parse_type_hint(self) -> str | None:
        """Parse optional ``[type]`` partition hint following a datatype."""
        tok = self._peek()
        if tok is None or tok.value != "[":
            return None
        self._take()  # '['
        hint_tok = self._take()
        self._expect("]")
        resolved = self._resolve_datatype(hint_tok.value)
        if resolved is None:
            raise ManualSentenceError(
                errorCode=2,
                atLine=hint_tok.line,
                message=f"Unknown partition datatype {hint_tok.value!r}",
            )
        return resolved

    def _parse_brace_value(self, hint: str = "any") -> list[object]:
        self._expect("{")
        items: list[object] = []
        while (tok := self._peek()) is not None:
            if tok.value == "}":
                self._take()
                return items
            if tok.value == ",":
                self._take()
                continue
            items.append(self._parse_compound_item(hint))
        raise ManualFormatError(errorCode=4, message="Unterminated '{' container")

    def _parse_compound_item(self, datatype: str) -> object:
        """Parse an item inside a compound entry (brace list or scalar ':' block).

        Strictly validates each item against ``datatype`` (e.g. non-integers
        under ``int`` and non-booleans under ``boo`` raise ``ManualDataError``).
        """
        tok = self._peek()
        if tok is None:
            raise ManualFormatError(errorCode=5, message="Expected value before end of document")
        if tok.value == "{":
            return self._parse_brace_value("any" if datatype in ("rec", "arr") else datatype)
        self._take()
        return _coerce_value(tok.value, datatype, tok.line, quoted=tok.quoted)

    def _parse_compound_block(self, datatype: str) -> list[object]:
        """Parse ``<scalar_dtype>, <identifier>: <item>, <item>, ...;``."""
        items: list[object] = []
        while (tok := self._peek()) is not None:
            if tok.value == ";":
                self._take()
                return items
            if tok.value == ",":
                self._take()
                continue
            items.append(self._parse_compound_item(datatype))
        raise ManualFormatError(
            errorCode=10,
            message=f"Expected ';' to close {datatype} compound entry block",
        )

    def _parse_value(self, datatype: str) -> object:
        tok = self._peek()
        if tok is None:
            raise ManualFormatError(errorCode=5, message="Expected value before end of document")
        if tok.value == "{":
            return self._parse_brace_value("any" if datatype in ("rec", "arr") else datatype)
        self._take()
        return _coerce_value(tok.value, datatype, tok.line, quoted=tok.quoted)

    def _parse_shelf(
        self, default_type: str | None, *, terminator: str = ";"
    ) -> dict[str, object]:
        """Parse a ``rec`` container body until ``terminator`` (``';'`` or ``'}'``)."""
        result: dict[str, object] = {}
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                return result
            if tok.value == ",":
                self._take()
                continue

            entry_type = default_type or "any"
            # Check for explicit '<datatype>, <key>, <value>' vs '<key>, <value>'
            if (
                self._peek(1) is not None
                and self._peek(1).value == ","  # type: ignore[union-attr]
                and self._peek(2) is not None
                and self._peek(3) is not None
                and self._peek(3).value in (",", ":")  # type: ignore[union-attr]
                and not tok.quoted
                and self._resolve_datatype(tok.value) is not None
            ):
                entry_type = self._resolve_datatype(self._take().value) or "any"
                self._expect(",")
                key_tok = self._take()
                key = key_tok.value
                sep = self._take()
                if sep.value == ":":
                    if entry_type == "rec":
                        val: object = self._parse_shelf(None, terminator=";")
                    elif entry_type == "arr":
                        val = self._parse_scope(None, terminator=";")
                    else:
                        val = self._parse_compound_block(entry_type)
                elif sep.value == ",":
                    val = self._parse_container_or_value(entry_type)
                else:
                    raise ManualSentenceError(
                        errorCode=5,
                        atLine=sep.line,
                        message=f"Expected ',' or ':' after identifier {key!r}, found {sep.value!r}",
                    )
            else:
                key_tok = self._take()
                key = key_tok.value
                sep = self._take()
                if sep.value == ":":
                    if entry_type == "rec":
                        val = self._parse_shelf(None, terminator=";")
                    elif entry_type == "arr":
                        val = self._parse_scope(None, terminator=";")
                    else:
                        val = self._parse_compound_block(entry_type)
                elif sep.value == ",":
                    val = self._parse_container_or_value(entry_type)
                else:
                    raise ManualSentenceError(
                        errorCode=5,
                        atLine=sep.line,
                        message=f"Expected ',' or ':' after identifier {key!r}, found {sep.value!r}",
                    )

            _assign_value(
                result,
                key,
                val,
                key_tok.line,
                allow_overflow=self.allow_overflow,
                logs=self.overflow_events,
            )
        raise ManualFormatError(
            errorCode=6,
            message=f"Expected {terminator!r} to close rec/shelf block",
        )

    def _parse_container_or_value(self, datatype: str) -> object:
        """Parse a value, treating ``{ ... }`` as a shelf/scope for ``rec``/``arr``."""
        tok = self._peek()
        if tok is not None and tok.value == "{":
            if datatype == "rec":
                self._take()
                return self._parse_shelf(None, terminator="}")
            if datatype == "arr":
                self._take()
                return self._parse_scope(None, terminator="}")
        return self._parse_value(datatype)

    def _parse_scope(
        self, default_type: str | None, *, terminator: str = ";"
    ) -> list[object]:
        """Parse an ``arr`` container body until ``terminator`` (``';'`` or ``'}'``)."""
        result: list[object] = []
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                return result
            if tok.value == ",":
                self._take()
                continue

            item_type = default_type or "any"
            if (
                not tok.quoted
                and self._resolve_datatype(tok.value) is not None
                and self._peek(1) is not None
                and self._peek(1).value == ","  # type: ignore[union-attr]
            ):
                item_type = self._resolve_datatype(self._take().value) or "any"
                self._expect(",")

            result.append(self._parse_container_or_value(item_type))
        raise ManualFormatError(
            errorCode=7,
            message=f"Expected {terminator!r} to close arr/scope block",
        )

    def _parse_auto_scalar(
        self, datatype: str, target: dict[str, object], *, terminator: str = ";"
    ) -> None:
        """Parse ``<type>: <id>, <val>, ...;`` into ``target``."""
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                return
            if tok.value == ",":
                self._take()
                continue
            key_tok = self._take()
            self._expect(",")
            val = self._parse_value(datatype)
            _assign_value(
                target,
                key_tok.value,
                val,
                key_tok.line,
                allow_overflow=self.allow_overflow,
                logs=self.overflow_events,
            )
        raise ManualFormatError(
            errorCode=8,
            message=f"Expected {terminator!r} to close {datatype}: auto block",
        )

    def _parse_auto_container(
        self,
        container_type: str,
        hint: str | None,
        target: dict[str, object],
        *,
        terminator: str = ";",
    ) -> None:
        """Parse ``rec``/``arr`` auto blocks accepting ``name: ...;`` or ``name, { ... }``."""
        while (tok := self._peek()) is not None:
            if tok.value == terminator:
                self._take()
                return
            if tok.value == ",":
                self._take()
                continue
            name_tok = self._take()
            sep = self._take()
            if sep.value == ":":
                body_terminator = ";"
            elif sep.value == ",":
                self._expect("{")
                body_terminator = "}"
            else:
                raise ManualSentenceError(
                    errorCode=5,
                    atLine=sep.line,
                    message=f"Expected ':' or ',' after identifier {name_tok.value!r}, found {sep.value!r}",
                )

            if container_type == "rec":
                value: object = self._parse_shelf(hint, terminator=body_terminator)
            else:
                value = self._parse_scope(hint, terminator=body_terminator)

            _assign_value(
                target,
                name_tok.value,
                value,
                name_tok.line,
                allow_overflow=self.allow_overflow,
                logs=self.overflow_events,
            )
        raise ManualFormatError(
            errorCode=9,
            message=f"Expected {terminator!r} to close {container_type}: auto block",
        )

    def parse(self) -> dict[str, object]:
        data: dict[str, object] = {}
        while (tok := self._peek()) is not None:
            if tok.value == ";":
                self._skip_semicolons()
                continue

            if tok.value == "file" and not tok.quoted:
                nxt = self._peek(1)
                if nxt is not None and nxt.value == ":":
                    self._take()  # 'file'
                    self._take()  # ':'
                    self._parse_file_header()
                    continue

            dtype_tok = self._take()
            dtype = self._resolve_datatype(dtype_tok.value)
            if dtype is None:
                raise ManualSentenceError(
                    errorCode=3,
                    atLine=dtype_tok.line,
                    message=f"Unknown datatype or statement {dtype_tok.value!r}",
                )

            hint = self._parse_type_hint()
            sep = self._take()

            if sep.value == ":":
                # Auto block
                if dtype in ("rec", "arr"):
                    # Distinguish 'rec: name: ...;' (auto container) from
                    # 'rec[int]: key, val;' (anonymous shelf/scope not supported at root)
                    self._parse_auto_container(dtype, hint, data)
                else:
                    self._parse_auto_scalar(dtype, data)
                continue

            if sep.value == ",":
                name_tok = self._take()
                after_name = self._take()
                if after_name.value == ";":
                    _assign_value(
                        data,
                        name_tok.value,
                        _default_value(dtype),
                        name_tok.line,
                        allow_overflow=self.allow_overflow,
                        logs=self.overflow_events,
                    )
                    continue
                if after_name.value == ":":
                    if dtype == "rec":
                        _assign_value(
                            data,
                            name_tok.value,
                            self._parse_shelf(hint),
                            name_tok.line,
                            allow_overflow=self.allow_overflow,
                            logs=self.overflow_events,
                        )
                    elif dtype == "arr":
                        _assign_value(
                            data,
                            name_tok.value,
                            self._parse_scope(hint),
                            name_tok.line,
                            allow_overflow=self.allow_overflow,
                            logs=self.overflow_events,
                        )
                    else:
                        _assign_value(
                            data,
                            name_tok.value,
                            self._parse_compound_block(dtype),
                            name_tok.line,
                            allow_overflow=self.allow_overflow,
                            logs=self.overflow_events,
                        )
                    continue
                if after_name.value == ",":
                    nxt = self._peek()
                    if nxt is not None and nxt.value == "{" and dtype == "rec":
                        self._take()  # '{'
                        val = self._parse_shelf(hint, terminator="}")
                    elif nxt is not None and nxt.value == "{" and dtype == "arr":
                        self._take()  # '{'
                        val = self._parse_scope(hint, terminator="}")
                    else:
                        val = self._parse_value(dtype)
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
                    message=f"Expected ',' or ':' after identifier {name_tok.value!r}, found {after_name.value!r}",
                )

            raise ManualSentenceError(
                errorCode=6,
                atLine=sep.line,
                message=f"Expected ',' or ':' after datatype {dtype_tok.value!r}, found {sep.value!r}",
            )

        return data


def _default_registry() -> SchemeRegistry:
    return load_msh(_COMMON_SCHEME_PATH)


def interpret_sma(
    source: str,
    registry: SchemeRegistry | None = None,
    *,
    allow_comments: bool = True,
    allow_overflow: bool | None = None,
) -> dict[str, object]:
    """Parse and interpret Simple Manual (.sma) source text into a Python dict."""
    active_registry = registry if registry is not None else _default_registry()
    return _SMAParser(
        source,
        active_registry,
        allow_comments=allow_comments,
        allow_overflow=allow_overflow,
    ).parse()


def interpret_manual(
    manual_obj: SimpleManual,
    registry: SchemeRegistry | None = None,
    *,
    allow_comments: bool = True,
    allow_overflow: bool | None = None,
) -> dict[str, object]:
    """Run Phase III interpretation on a SimpleManual instance."""
    from ..core.registry import ManualLogs, ManualScheme

    source = getattr(manual_obj, "__source__", None)
    if not isinstance(source, str):
        if ManualScheme.isStringType(str(manual_obj.__data__)) == ContentStringType.FILE:
            source = Path(str(manual_obj.__data__)).read_text(encoding="utf-8")
        else:
            source = str(manual_obj.__data__)

    active_registry = registry if registry is not None else _default_registry()
    parser = _SMAParser(
        source,
        active_registry,
        allow_comments=allow_comments,
        allow_overflow=allow_overflow,
    )
    parsed = parser.parse()
    manual_obj.__data__ = parsed
    manual_obj.__state__ = max(manual_obj.__state__, 4)

    mpid = getattr(manual_obj, "mpid", getattr(manual_obj, "__mpid__", "0"))
    for line, key in parser.overflow_events:
        ManualLogs.include(
            output=f"Overflowing merge on '{key}' at line {line} in process {mpid}",
            logType=ManualLogType.WARNING,
        )
    ManualLogs.include(
        output=f"Successfully interpreted process {mpid}",
        logType=ManualLogType.SUCCESS,
    )
    return parsed
