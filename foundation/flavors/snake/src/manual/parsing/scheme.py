"""Reader for the Manuals system-level .msh scheme syntax.

Supports both:
- v2 declarative syntax: ``use:``, explicit ``set:`` properties
  (``slots``, ``head``, ``body``, ``bind``, ``emit``, ``partition``), and
  named-field ``dat:`` properties (``aliases``, ``host``, ``stypes``,
  ``fields``, ``default``, ``accept``, ``partition``).
- Legacy v1 positional ``set:``/``dat:`` declarations for backward compatibility.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

_BUNDLED_SCHEMES_DIR = Path(__file__).resolve().parents[1] / "schemes"
_V2_STYPE_KEYS = {"slots", "head", "body", "bind", "emit", "partition"}
_V2_DATATYPE_KEYS = {"aliases", "host", "stypes", "fields", "default", "accept", "partition"}


class MSHSyntaxError(ValueError):
    """An .msh syntax or validation error with a source location."""

    def __init__(self, message: str, line: int = 1, column: int = 1):
        self.line = line
        self.column = column
        super().__init__(f"{message} at line {line}, column {column}")


@dataclass(frozen=True)
class ManualToken:
    value: str
    line: int
    column: int
    quoted: bool = False


@dataclass(frozen=True)
class FieldSpec:
    """Named positional field definition on a struct/tuple datatype (e.g. rgb)."""

    name: str
    type_name: str
    bounds: tuple[int, int] | None = None


@dataclass
class StypeDefinition:
    name: str
    structure: tuple[object, ...]
    head: tuple[object, ...] = ()
    body: tuple[object, ...] = ()
    bind: tuple[str, ...] = ()
    emit: str | None = None
    partition: tuple[str, ...] = ()

    @property
    def is_locked(self) -> bool:
        return "locked" in self.partition

    @property
    def is_partitionable(self) -> bool:
        return bool(self.partition) and not self.is_locked and "none" not in self.partition

    @property
    def allows_range(self) -> bool:
        return self.is_partitionable and "range" in self.partition

    @property
    def allows_deep(self) -> bool:
        return self.is_partitionable and "deep" in self.partition


@dataclass(frozen=True)
class StypeReference:
    """A use of a canonical stype definition inside another composite."""

    name: str
    definition: StypeDefinition


@dataclass(frozen=True)
class FieldDirective:
    include: bool
    field: str


@dataclass(frozen=True)
class DataTypeDefinition:
    enum_names: tuple[str, ...]
    identifier: str
    host_target: str
    stypes: tuple[StypeReference, ...]
    fields: tuple[FieldSpec, ...] = ()
    default: object = None
    has_default: bool = False
    accept: dict[str, tuple[str, ...]] = field(default_factory=dict)
    partition: str | None = None


@dataclass(frozen=True)
class SchemeRegistry:
    stypes: dict[str, StypeDefinition]
    datatypes: dict[str, DataTypeDefinition]
    enum_names: dict[str, str]
    uses: tuple[str, ...] = ()


def merge_registries(base: SchemeRegistry, overlay: SchemeRegistry) -> SchemeRegistry:
    """Merge two SchemeRegistry objects with ``overlay`` extending/overriding ``base``."""
    stypes = dict(base.stypes)
    stypes.update(overlay.stypes)
    datatypes = dict(base.datatypes)
    datatypes.update(overlay.datatypes)
    enum_names = dict(base.enum_names)
    enum_names.update(overlay.enum_names)
    uses = tuple(dict.fromkeys((*base.uses, *overlay.uses)))
    return SchemeRegistry(stypes=stypes, datatypes=datatypes, enum_names=enum_names, uses=uses)


def _unquote(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _parse_bounds(raw: str, token: ManualToken) -> tuple[int, int]:
    parts = raw.split("|")
    if len(parts) != 2:
        raise MSHSyntaxError(f"Invalid bounds {raw!r}; expected 'min|max'", token.line, token.column)
    try:
        low, high = int(parts[0]), int(parts[1])
    except ValueError as exc:
        raise MSHSyntaxError(
            f"Bounds {raw!r} must use integers", token.line, token.column
        ) from exc
    if low > high:
        raise MSHSyntaxError(
            f"Bounds minimum ({low}) cannot exceed maximum ({high})", token.line, token.column
        )
    return (low, high)


def _parse_literal(node: object) -> object:
    if isinstance(node, list):
        # Empty list -> []
        if not node:
            return []
        # Check for key, value pairs dict-like literal (e.g. { R, 0, G, 0, B, 0 })
        if len(node) % 2 == 0 and all(
            isinstance(node[i], ManualToken) and not node[i].quoted for i in range(0, len(node), 2)
        ):
            keys = [node[i].value for i in range(0, len(node), 2)]
            if all(k.isidentifier() for k in keys):
                # Treat single-pair or multi-pair identifier/value blocks as dict
                return {node[i].value: _parse_literal(node[i + 1]) for i in range(0, len(node), 2)}
        return [_parse_literal(item) for item in node]
    if not isinstance(node, ManualToken):
        return node
    if node.quoted:
        return _unquote(node.value)
    raw = node.value
    lower = raw.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if lower in ("none", "null"):
        return None
    try:
        return int(raw)
    except ValueError:
        pass
    try:
        return float(raw)
    except ValueError:
        pass
    return raw


def _lex(source: str) -> list[ManualToken]:
    tokens: list[ManualToken] = []
    i, line, column = 0, 1, 1
    punctuation = set("{}:,;")

    def advance(char: str) -> None:
        nonlocal line, column
        if char == "\n":
            line, column = line + 1, 1
        else:
            column += 1

    while i < len(source):
        char = source[i]
        if char.isspace():
            advance(char)
            i += 1
            continue
        if source.startswith("//", i):
            while i < len(source) and source[i] != "\n":
                advance(source[i])
                i += 1
            continue

        start_line, start_column = line, column
        if char in "\"'":
            quote = char
            start = i
            advance(char)
            i += 1
            while i < len(source):
                current = source[i]
                if current == "\\" and i + 1 < len(source):
                    advance(current)
                    i += 1
                    advance(source[i])
                    i += 1
                    continue
                advance(current)
                i += 1
                if current == quote:
                    break
            else:
                raise MSHSyntaxError("Unterminated quoted value", start_line, start_column)
            tokens.append(ManualToken(source[start:i], start_line, start_column, True))
            continue

        if char in punctuation:
            tokens.append(ManualToken(char, start_line, start_column))
            advance(char)
            i += 1
            continue

        start = i
        while i < len(source) and not source[i].isspace() and source[i] not in punctuation:
            if source.startswith("//", i):
                break
            advance(source[i])
            i += 1
        if start == i:
            raise MSHSyntaxError(f"Unexpected character {char!r}", line, column)
        tokens.append(ManualToken(source[start:i], start_line, start_column))
    return tokens


def _pairs(values: list[object], section_name: str, token: ManualToken) -> dict[str, object]:
    if len(values) % 2:
        raise MSHSyntaxError(
            f"Malformed key/value block in {section_name}", token.line, token.column
        )
    mapping: dict[str, object] = {}
    for i in range(0, len(values), 2):
        key_tok, val = values[i], values[i + 1]
        if not isinstance(key_tok, ManualToken):
            raise MSHSyntaxError(
                f"Expected property name in {section_name}", token.line, token.column
            )
        mapping[_unquote(key_tok.value)] = val
    return mapping


class _Parser:
    def __init__(self, source: str, *, base_dir: Path | None = None):
        self.tokens = _lex(source)
        self.index = 0
        self.base_dir = base_dir

    def _peek(self) -> ManualToken | None:
        return self.tokens[self.index] if self.index < len(self.tokens) else None

    def _take(self) -> ManualToken:
        token = self._peek()
        if token is None:
            raise MSHSyntaxError("Unexpected end of file")
        self.index += 1
        return token

    def _expect(self, value: str) -> ManualToken:
        token = self._take()
        if token.value != value:
            raise MSHSyntaxError(
                f"Expected {value!r}, found {token.value!r}", token.line, token.column
            )
        return token

    def _sequence(self, terminator: str | None = None) -> list[object]:
        values: list[object] = []
        while True:
            token = self._peek()
            if token is None:
                if terminator:
                    raise MSHSyntaxError(f"Expected {terminator!r} before end of file")
                return values
            if terminator and token.value == terminator:
                self._take()
                return values
            if token.value == "{":
                self._take()
                values.append(self._sequence("}"))
            elif token.value in (",", "}", ";"):
                self._take()
                if token.value == ",":
                    continue
                if token.value == "}" and terminator == "}":
                    return values
                raise MSHSyntaxError(
                    f"Unexpected delimiter {token.value!r}", token.line, token.column
                )
            else:
                self._take()
                values.append(token)

    def _resolve_use_path(self, ref: str, token: ManualToken) -> Path:
        candidates: list[Path] = []
        ref_path = Path(ref)
        if ref_path.is_absolute():
            candidates.append(ref_path)
        else:
            if self.base_dir is not None:
                candidates.append(self.base_dir / ref_path)
            candidates.append(_BUNDLED_SCHEMES_DIR / ref_path)
        for candidate in candidates:
            if candidate.is_file():
                return candidate
        raise MSHSyntaxError(
            f"Cannot find referenced scheme {ref!r}", token.line, token.column
        )

    def parse(self) -> SchemeRegistry:
        imported = SchemeRegistry(stypes={}, datatypes={}, enum_names={}, uses=())
        use_refs: list[str] = []
        raw_stypes: dict[str, tuple[list[object], ManualToken]] = {}
        raw_datatypes: list[tuple[list[object], ManualToken]] = []

        while self._peek() is not None:
            section = self._take()
            if section.value == "file":
                self._expect(":")
                self._sequence(";")
                continue
            if section.value == "use":
                self._expect(":")
                items = self._sequence(";")
                for item in items:
                    if not isinstance(item, ManualToken):
                        raise MSHSyntaxError(
                            "Expected scheme path string in 'use:'", section.line, section.column
                        )
                    ref = _unquote(item.value)
                    use_refs.append(ref)
                    ref_path = self._resolve_use_path(ref, item)
                    imported = merge_registries(imported, load_msh(ref_path))
                continue
            if section.value not in ("set", "dat"):
                raise MSHSyntaxError(
                    f"Unsupported .msh section {section.value!r}; expected 'set' or 'dat'",
                    section.line,
                    section.column,
                )
            self._expect(":")
            declarations = self._sequence(";")
            if section.value == "set":
                self._collect_stypes(declarations, raw_stypes, section)
            else:
                raw_datatypes.append((declarations, section))

        stypes = self._resolve_stypes(raw_stypes, imported.stypes)
        merged_stypes = dict(imported.stypes)
        merged_stypes.update(stypes)
        datatypes, enum_names = self._resolve_datatypes(
            raw_datatypes, merged_stypes, imported.datatypes, imported.enum_names
        )
        local_registry = SchemeRegistry(
            stypes=stypes,
            datatypes=datatypes,
            enum_names=enum_names,
            uses=tuple(use_refs),
        )
        return merge_registries(imported, local_registry)

    @staticmethod
    def _collect_stypes(
        values: list[object],
        output: dict[str, tuple[list[object], ManualToken]],
        section: ManualToken,
    ) -> None:
        if len(values) % 2:
            raise MSHSyntaxError(
                "Each set declaration needs a name and a structure", section.line, section.column
            )
        for i in range(0, len(values), 2):
            name_token, structure = values[i], values[i + 1]
            if not isinstance(name_token, ManualToken) or not isinstance(structure, list):
                raise MSHSyntaxError("A set declaration must have the form name, { structure }")
            name = _unquote(name_token.value)
            if name in output:
                raise MSHSyntaxError(
                    f"Duplicate stype identifier {name!r}", name_token.line, name_token.column
                )
            output[name] = (structure, name_token)

    def _resolve_stypes(
        self,
        raw: dict[str, tuple[list[object], ManualToken]],
        base_stypes: dict[str, StypeDefinition],
    ) -> dict[str, StypeDefinition]:
        definitions = {name: StypeDefinition(name, ()) for name in raw}
        all_defs: dict[str, StypeDefinition] = {**base_stypes, **definitions}

        def resolve(value: object) -> object:
            if isinstance(value, list):
                return tuple(resolve(item) for item in value)
            if not isinstance(value, ManualToken):
                return value
            raw_name = _unquote(value.value)
            marker = raw_name[:1] if raw_name[:1] in ("&", "!") else ""
            name = raw_name[1:] if marker else raw_name
            if marker == "!":
                if name not in {"OB", "VL", "ID"}:
                    raise MSHSyntaxError(
                        f"Unknown excluded core field {raw_name!r}", value.line, value.column
                    )
                return FieldDirective(False, name)
            if marker == "&" and name in {"OB", "VL", "ID"}:
                return FieldDirective(True, name)
            if name in all_defs:
                return StypeReference(name, all_defs[name])
            if marker == "&":
                raise MSHSyntaxError(
                    f"Unknown included field or stype {raw_name!r}", value.line, value.column
                )
            return raw_name

        def is_v2_stype(structure: list[object]) -> bool:
            return (
                len(structure) >= 2
                and len(structure) % 2 == 0
                and isinstance(structure[0], ManualToken)
                and not structure[0].quoted
                and _unquote(structure[0].value) in _V2_STYPE_KEYS
            )

        for name, (structure, token) in raw.items():
            defn = definitions[name]
            if is_v2_stype(structure):
                props = _pairs(structure, f"set '{name}'", token)
                slots_raw = props.get("slots", [])
                head_raw = props.get("head", [])
                body_raw = props.get("body", [])
                bind_raw = props.get("bind", [])
                emit_raw = props.get("emit")
                part_raw = props.get("partition")

                slots = tuple(resolve(x) for x in slots_raw) if isinstance(slots_raw, list) else (resolve(slots_raw),)
                head = tuple(resolve(x) for x in head_raw) if isinstance(head_raw, list) else (resolve(head_raw),)
                body = tuple(resolve(x) for x in body_raw) if isinstance(body_raw, list) else (resolve(body_raw),)

                bind_list: list[str] = []
                for item in (bind_raw if isinstance(bind_raw, list) else [bind_raw]):
                    if isinstance(item, ManualToken):
                        bind_list.append(_unquote(item.value).lstrip("&"))

                emit_val = _unquote(emit_raw.value) if isinstance(emit_raw, ManualToken) else None

                part_list: list[str] = []
                if part_raw is not None:
                    items = part_raw if isinstance(part_raw, list) else [part_raw]
                    for item in items:
                        if isinstance(item, ManualToken):
                            part_list.append(_unquote(item.value).lstrip("&"))

                defn.structure = slots if slots else (*head, *body)
                defn.head = head
                defn.body = body
                defn.bind = tuple(bind_list)
                defn.emit = emit_val
                defn.partition = tuple(part_list)
            else:
                defn.structure = tuple(resolve(item) for item in structure)
        return definitions

    @staticmethod
    def _is_v2_dat_section(values: list[object]) -> bool:
        return (
            len(values) >= 2
            and len(values) % 2 == 0
            and isinstance(values[0], ManualToken)
            and isinstance(values[1], list)
        )

    @staticmethod
    def _resolve_datatypes(
        raw_sections: list[tuple[list[object], ManualToken]],
        stypes: dict[str, StypeDefinition],
        base_datatypes: dict[str, DataTypeDefinition],
        base_aliases: dict[str, str],
    ) -> tuple[dict[str, DataTypeDefinition], dict[str, str]]:
        output: dict[str, DataTypeDefinition] = {}
        aliases: dict[str, str] = {}

        def check_alias(alias: str, identifier: str, token: ManualToken) -> None:
            if alias in aliases or alias in base_aliases:
                raise MSHSyntaxError(
                    f"Duplicate datatype enum reference {alias!r}", token.line, token.column
                )
            aliases[alias] = identifier

        for values, section in raw_sections:
            if _Parser._is_v2_dat_section(values):
                for i in range(0, len(values), 2):
                    id_token, body = values[i], values[i + 1]
                    if not isinstance(id_token, ManualToken) or not isinstance(body, list):
                        raise MSHSyntaxError("Malformed dat declaration", section.line, section.column)
                    identifier = _unquote(id_token.value)
                    if identifier in output:
                        raise MSHSyntaxError(
                            f"Duplicate datatype identifier {identifier!r}",
                            id_token.line,
                            id_token.column,
                        )
                    props = _pairs(body, f"dat '{identifier}'", id_token)
                    unknown_keys = [k for k in props if k not in _V2_DATATYPE_KEYS]
                    if unknown_keys:
                        raise MSHSyntaxError(
                            f"Unknown dat property(s) for {identifier!r}: {', '.join(unknown_keys)}",
                            id_token.line,
                            id_token.column,
                        )

                    # aliases
                    aliases_raw = props.get("aliases", [])
                    enum_values = tuple(
                        _unquote(tok.value)
                        for tok in (aliases_raw if isinstance(aliases_raw, list) else [aliases_raw])
                        if isinstance(tok, ManualToken)
                    )
                    for alias in enum_values:
                        check_alias(alias, identifier, id_token)

                    # host
                    host_raw = props.get("host")
                    if not isinstance(host_raw, ManualToken):
                        raise MSHSyntaxError(
                            f"Datatype {identifier!r} must declare 'host'",
                            id_token.line,
                            id_token.column,
                        )
                    host_target = _unquote(host_raw.value)

                    # stypes
                    stypes_raw = props.get("stypes", [])
                    stype_names = tuple(
                        _unquote(tok.value).removeprefix("&")
                        for tok in (stypes_raw if isinstance(stypes_raw, list) else [stypes_raw])
                        if isinstance(tok, ManualToken)
                    )
                    unknown_stypes = [name for name in stype_names if name not in stypes]
                    if unknown_stypes:
                        raise MSHSyntaxError(
                            f"Datatype {identifier!r} references unknown stype(s): "
                            f"{', '.join(unknown_stypes)}",
                            id_token.line,
                            id_token.column,
                        )
                    references = tuple(StypeReference(name, stypes[name]) for name in stype_names)

                    # fields (optional named positional struct fields, e.g. rgb R/G/B)
                    fields_list: list[FieldSpec] = []
                    if "fields" in props:
                        fields_raw = props["fields"]
                        if not isinstance(fields_raw, list) or len(fields_raw) % 2:
                            raise MSHSyntaxError(
                                f"Malformed 'fields' in datatype {identifier!r}",
                                id_token.line,
                                id_token.column,
                            )
                        for j in range(0, len(fields_raw), 2):
                            f_tok, f_spec = fields_raw[j], fields_raw[j + 1]
                            if not isinstance(f_tok, ManualToken) or not isinstance(f_spec, list):
                                raise MSHSyntaxError(
                                    f"Malformed field definition in datatype {identifier!r}",
                                    id_token.line,
                                    id_token.column,
                                )
                            f_props = _pairs(f_spec, f"field '{f_tok.value}'", f_tok)
                            t_tok = f_props.get("type")
                            if not isinstance(t_tok, ManualToken):
                                raise MSHSyntaxError(
                                    f"Field '{f_tok.value}' in {identifier!r} must declare 'type'",
                                    f_tok.line,
                                    f_tok.column,
                                )
                            bounds_val: tuple[int, int] | None = None
                            if "bounds" in f_props:
                                b_tok = f_props["bounds"]
                                if not isinstance(b_tok, ManualToken):
                                    raise MSHSyntaxError(
                                        f"Invalid bounds for field '{f_tok.value}'",
                                        f_tok.line,
                                        f_tok.column,
                                    )
                                bounds_val = _parse_bounds(_unquote(b_tok.value), b_tok)
                            fields_list.append(
                                FieldSpec(
                                    name=_unquote(f_tok.value),
                                    type_name=_unquote(t_tok.value),
                                    bounds=bounds_val,
                                )
                            )

                    # default
                    has_default = "default" in props
                    default_val = _parse_literal(props["default"]) if has_default else None
                    if has_default and host_target == "dict" and default_val == []:
                        default_val = {}
                    if has_default and host_target == "list" and default_val == "[]":
                        default_val = []

                    # accept (e.g. boolean literal aliases)
                    accept_map: dict[str, tuple[str, ...]] = {}
                    if "accept" in props and isinstance(props["accept"], list):
                        a_props = _pairs(props["accept"], f"accept in '{identifier}'", id_token)
                        for bucket, raw_vals in a_props.items():
                            if isinstance(raw_vals, list):
                                accept_map[bucket] = tuple(
                                    _unquote(v.value) for v in raw_vals if isinstance(v, ManualToken)
                                )

                    # partition (optional element type reference, e.g. mat3 -> &vec3)
                    part_type: str | None = None
                    if "partition" in props:
                        p_raw = props["partition"]
                        if isinstance(p_raw, list) and p_raw and isinstance(p_raw[0], ManualToken):
                            part_type = _unquote(p_raw[0].value).removeprefix("&")
                        elif isinstance(p_raw, ManualToken):
                            part_type = _unquote(p_raw.value).removeprefix("&")

                    output[identifier] = DataTypeDefinition(
                        enum_names=enum_values,
                        identifier=identifier,
                        host_target=host_target,
                        stypes=references,
                        fields=tuple(fields_list),
                        default=default_val,
                        has_default=has_default,
                        accept=accept_map,
                        partition=part_type,
                    )
                continue

            # Legacy v1 positional 4-tuple dat declaration
            if len(values) % 4:
                raise MSHSyntaxError(
                    "Each dat declaration needs references, identifier, host target, and accepted stypes",
                    section.line,
                    section.column,
                )
            for i in range(0, len(values), 4):
                refs, identifier_token, host_token, accepted = values[i : i + 4]
                if (
                    not isinstance(refs, list)
                    or not isinstance(accepted, list)
                    or not isinstance(identifier_token, ManualToken)
                    or not isinstance(host_token, ManualToken)
                ):
                    raise MSHSyntaxError("Malformed dat declaration", section.line, section.column)
                identifier = _unquote(identifier_token.value)
                host_target = _unquote(host_token.value)
                enum_values = tuple(
                    _unquote(value.value) for value in refs if isinstance(value, ManualToken)
                )
                stype_names = tuple(
                    _unquote(value.value.removeprefix("&"))
                    for value in accepted
                    if isinstance(value, ManualToken)
                )
                if not enum_values:
                    raise MSHSyntaxError(
                        f"Datatype {identifier!r} must have at least one enum reference",
                        identifier_token.line,
                        identifier_token.column,
                    )
                if identifier in output:
                    raise MSHSyntaxError(
                        f"Duplicate datatype identifier {identifier!r}",
                        identifier_token.line,
                        identifier_token.column,
                    )
                for alias in enum_values:
                    check_alias(alias, identifier, identifier_token)
                unknown = [name for name in stype_names if name not in stypes]
                if unknown:
                    raise MSHSyntaxError(
                        f"Datatype {identifier!r} references unknown stype(s): {', '.join(unknown)}",
                        identifier_token.line,
                        identifier_token.column,
                    )
                references = tuple(StypeReference(name, stypes[name]) for name in stype_names)
                output[identifier] = DataTypeDefinition(
                    enum_values, identifier, host_target, references
                )
        return output, aliases


def parse_msh(source: str, *, base_dir: Path | None = None) -> SchemeRegistry:
    """Parse .msh source text into stype and datatype registries."""
    return _Parser(source, base_dir=base_dir).parse()


def load_msh(path: str | Path) -> SchemeRegistry:
    """Read a .msh file and parse its system-level declarations."""
    file_path = Path(path)
    if file_path.suffix != ".msh":
        raise ValueError("Expected a .msh file")
    return parse_msh(file_path.read_text(encoding="utf-8"), base_dir=file_path.resolve().parent)
