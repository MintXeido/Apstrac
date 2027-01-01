"""Prototype reader for the Manuals system-level .msh syntax.

This is intentionally separate from .sma/.cma parsing. It reads the `set` and
`dat` sections and builds an immutable-ish registry of their declarations.
"""

from dataclasses import dataclass
from pathlib import Path


class MSHSyntaxError(ValueError):
    """An .msh syntax or validation error with a source location."""

    def __init__(self, message: str, line: int = 1, column: int = 1):
        self.line = line
        self.column = column
        super().__init__(f"{message} at line {line}, column {column}")

@dataclass(frozen=True)
class ManualToken: # <- Could be reused for .sma /.cma parsing
    value: str
    line: int
    column: int
    quoted: bool = False

@dataclass
class StypeDefinition: # <- Could be reused for .sma /.cma parsing
    name: str
    structure: tuple[object, ...]


@dataclass(frozen=True)
class StypeReference: # <- Could be reused for .sma /.cma parsing
    """A use of a canonical stype definition inside another composite."""

    name: str
    definition: StypeDefinition


@dataclass(frozen=True)
class FieldDirective: # <- Exclusive to .msh parsing, though requires a different approach for .sma/.cma parsing
    include: bool
    field: str


@dataclass(frozen=True)
class DataTypeDefinition: # <- Could be reused for .sma /.cma parsing
    enum_names: tuple[str, ...]
    identifier: str
    host_target: str
    stypes: tuple[StypeReference, ...]


@dataclass(frozen=True) # <- Could be reused for .sma /.cma parsing and for registering to ManualStype and ManualDatatype classes
class SchemeRegistry:
    stypes: dict[str, StypeDefinition]
    datatypes: dict[str, DataTypeDefinition]
    enum_names: dict[str, str]

 
def _unquote(value: str) -> str: # <- Very essential for handling strings, especially for .msh parsing, but also for .sma/.cma parsing
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def _lex(source: str) -> list[ManualToken]: # <- Could be reused for .sma /.cma parsing besides for .msh parsing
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


class _Parser:
    def __init__(self, source: str):
        self.tokens = _lex(source)
        self.index = 0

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
            raise MSHSyntaxError(f"Expected {value!r}, found {token.value!r}", token.line, token.column)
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
                raise MSHSyntaxError(f"Unexpected delimiter {token.value!r}", token.line, token.column)
            else:
                self._take()
                values.append(token)

    def parse(self) -> SchemeRegistry:
        raw_stypes: dict[str, tuple[list[object], ManualToken]] = {}
        raw_datatypes: list[tuple[list[object], ManualToken]] = []
        while self._peek() is not None:
            section = self._take()
            if section.value == "file":
                # File metadata is deferred; skip its optional section so a
                # scheme containing it can still supply set/dat declarations.
                self._expect(":")
                self._sequence(";")
                continue
            if section.value not in ("set", "dat"):
                raise MSHSyntaxError(f"Unsupported .msh section {section.value!r}; expected 'set' or 'dat'", section.line, section.column)
            self._expect(":")
            declarations = self._sequence(";")
            if section.value == "set":
                self._collect_stypes(declarations, raw_stypes, section)
            else:
                raw_datatypes.append((declarations, section))

        stypes = self._resolve_stypes(raw_stypes)
        datatypes, enum_names = self._resolve_datatypes(raw_datatypes, stypes)
        return SchemeRegistry(stypes, datatypes, enum_names)

    @staticmethod
    def _collect_stypes(values: list[object], output: dict[str, tuple[list[object], ManualToken]], section: ManualToken) -> None:
        if len(values) % 2:
            raise MSHSyntaxError("Each set declaration needs a name and a structure", section.line, section.column)
        for i in range(0, len(values), 2):
            name_token, structure = values[i], values[i + 1]
            if not isinstance(name_token, ManualToken) or not isinstance(structure, list):
                raise MSHSyntaxError("A set declaration must have the form name, { structure }")
            name = _unquote(name_token.value)
            if name in output:
                raise MSHSyntaxError(f"Duplicate stype identifier {name!r}", name_token.line, name_token.column)
            output[name] = (structure, name_token)

    def _resolve_stypes(self, raw: dict[str, tuple[list[object], ManualToken]]) -> dict[str, StypeDefinition]:
        # Create all definitions first so forward references point to the same
        # canonical object regardless of declaration order.
        definitions = {name: StypeDefinition(name, ()) for name in raw}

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
                    raise MSHSyntaxError(f"Unknown excluded core field {raw_name!r}", value.line, value.column)
                return FieldDirective(False, name)
            if marker == "&" and name in {"OB", "VL", "ID"}:
                return FieldDirective(True, name)
            if name in definitions:
                return StypeReference(name, definitions[name])
            if marker == "&":
                raise MSHSyntaxError(f"Unknown included field or stype {raw_name!r}", value.line, value.column)
            return raw_name

        for name, (structure, _) in raw.items():
            definitions[name].structure = tuple(resolve(item) for item in structure)
        return definitions

    @staticmethod
    def _resolve_datatypes(
        raw_sections: list[tuple[list[object], ManualToken]], stypes: dict[str, StypeDefinition]
    ) -> tuple[dict[str, DataTypeDefinition], dict[str, str]]:
        output: dict[str, DataTypeDefinition] = {}
        aliases: dict[str, str] = {}
        for values, section in raw_sections:
            if len(values) % 4:
                raise MSHSyntaxError("Each dat declaration needs references, identifier, host target, and accepted stypes", section.line, section.column)
            for i in range(0, len(values), 4):
                refs, identifier_token, host_token, accepted = values[i:i + 4]
                if not isinstance(refs, list) or not isinstance(accepted, list) or not isinstance(identifier_token, ManualToken) or not isinstance(host_token, ManualToken):
                    raise MSHSyntaxError("Malformed dat declaration", section.line, section.column)
                identifier = _unquote(identifier_token.value)
                host_target = _unquote(host_token.value)
                enum_values = tuple(_unquote(value.value) for value in refs if isinstance(value, ManualToken))
                stype_names = tuple(_unquote(value.value.removeprefix("&")) for value in accepted if isinstance(value, ManualToken))
                if not enum_values:
                    raise MSHSyntaxError(f"Datatype {identifier!r} must have at least one enum reference", identifier_token.line, identifier_token.column)
                if identifier in output:
                    raise MSHSyntaxError(f"Duplicate datatype identifier {identifier!r}", identifier_token.line, identifier_token.column)
                for alias in enum_values:
                    if alias in aliases:
                        raise MSHSyntaxError(f"Duplicate datatype enum reference {alias!r}", identifier_token.line, identifier_token.column)
                unknown = [name for name in stype_names if name not in stypes]
                if unknown:
                    raise MSHSyntaxError(f"Datatype {identifier!r} references unknown stype(s): {', '.join(unknown)}", identifier_token.line, identifier_token.column)
                references = tuple(StypeReference(name, stypes[name]) for name in stype_names)
                output[identifier] = DataTypeDefinition(enum_values, identifier, host_target, references)
                for alias in enum_values:
                    aliases[alias] = identifier
        return output, aliases


def parse_msh(source: str) -> SchemeRegistry:
    """Parse .msh source text into stype and datatype registries."""
    return _Parser(source).parse()


def load_msh(path: str | Path) -> SchemeRegistry:
    """Read a .msh file and parse its system-level declarations."""
    file_path = Path(path)
    if file_path.suffix != ".msh":
        raise ValueError("Expected a .msh file")
    return parse_msh(file_path.read_text(encoding="utf-8"))