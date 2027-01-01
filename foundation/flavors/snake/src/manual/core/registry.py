"""Manual core utility classes."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

from .enums import ContentStringType, ManualLogType
from .errors import (
    ManualCoreError,
    ManualFormatError,
    ManualObjectError,
)

if TYPE_CHECKING:
    from ..documents.complex import ComplexManual
    from ..documents.simple import SimpleManual


class _ManualLogsMeta(type):
    @property
    def latestLog(cls) -> str | None:
        """Return the latest formatted log string, or None if no logs exist."""
        if not cls.__data__:
            return None
        (date_str, time_str), message = cls.__data__[-1]
        return f"{date_str} {time_str}, {message}"


class ManualLogs(metaclass=_ManualLogsMeta):
    __data__: list[tuple[tuple[str, str], str]] = []

    @classmethod
    def include(cls, output: object, logType: ManualLogType = ManualLogType.GENERAL) -> None:
        now = datetime.now()
        cls.__data__.append(
            (
                (now.strftime(r"%y/%m/%d"), now.strftime(r"%H:%M:%S")),
                f"[{logType.name}] {output}",
            )
        )

    @classmethod
    def all(cls) -> list[str] | None:
        """Return all formatted logs, or None if no logs exist."""
        if not cls.__data__:
            return None
        return [
            f"{content[0][0]} {content[0][1]}, {content[1]}"
            for content in cls.__data__
        ]


class ManualDataType:
    """A Manual value type registry holding common, uncommon, or custom types."""

    __TYPES__: dict[str, list[list[object]]] = {
        "COMMON": [],
        "UNCOMMON": [],
        "CUSTOM": [],
    }

    def __new__(cls, value: str | int | type) -> list | None:
        for aliases, meta in cls.types():
            if value in aliases or value in meta:
                return [aliases, *meta]
        return None

    @classmethod
    def isType(cls, value: tuple[str, int, type] | str) -> bool:
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def include(
        cls,
        identifyAs: str | tuple[str, ...],
        ManualValueTypeKey: str,
        ExistingValueType: type,
    ) -> None:
        """Register a custom Manual value type."""
        if isinstance(identifyAs, str):
            identifyAs = (identifyAs,)

        num = (
            len(cls.__TYPES__["COMMON"])
            + len(cls.__TYPES__["UNCOMMON"])
            + len(cls.__TYPES__["CUSTOM"])
            + 1
        )

        for identity in identifyAs:
            if cls.identifierExists(identity):
                raise ValueError(
                    f"A Value Type with the identifier '{identity}' already exists. "
                    "Cannot include a duplicate."
                )

        if cls.identifierExists(ManualValueTypeKey):
            raise ValueError(
                f"A Value Type with the identifier '{ManualValueTypeKey}' already exists. "
                "Cannot include a duplicate."
            )

        cls.__TYPES__["CUSTOM"].append([identifyAs, [num, ManualValueTypeKey, ExistingValueType]])

    @classmethod
    def commons(cls) -> list[list[object]]:
        return list(cls.__TYPES__["COMMON"])

    @classmethod
    def uncommons(cls) -> list[list[object]]:
        return list(cls.__TYPES__["UNCOMMON"])

    @classmethod
    def customs(cls) -> list[list[object]]:
        return list(cls.__TYPES__["CUSTOM"])

    @classmethod
    def types(cls) -> list[list[object]]:
        combined: list[list[object]] = []
        combined.extend(cls.commons())
        combined.extend(cls.uncommons())
        combined.extend(cls.customs())
        return combined

    @classmethod
    def identifierExists(cls, identifier: str) -> bool:
        for aliases, meta in cls.types():
            if identifier in aliases or identifier == meta[1]:
                return True
        return False


class ManualStype:
    """A Manual sentence type registry holding common, uncommon, or custom stypes."""

    __TYPES__: dict[str, list[list[object]]] = {
        "COMMON": [],
        "UNCOMMON": [],
        "CUSTOM": [],
    }

    @classmethod
    def commons(cls) -> list[list[object]]:
        return list(cls.__TYPES__["COMMON"])

    @classmethod
    def uncommons(cls) -> list[list[object]]:
        return list(cls.__TYPES__["UNCOMMON"])

    @classmethod
    def customs(cls) -> list[list[object]]:
        return list(cls.__TYPES__["CUSTOM"])

    @classmethod
    def stypes(cls) -> list[list[object]]:
        combined: list[list[object]] = []
        combined.extend(cls.commons())
        combined.extend(cls.uncommons())
        combined.extend(cls.customs())
        return combined

    def __new__(cls, value: str | int | type) -> list | None:
        for aliases, meta in cls.stypes():
            if value in aliases or value in meta:
                return [aliases, *meta]
        return None

    @classmethod
    def isStype(cls, value: str | int | type) -> bool:
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def include(cls):
        raise NotImplementedError("This function is not yet implemented.")


class ManualProcess:
    __reg__: list[list[object]] = []

    @classmethod
    def new(cls, ManualObject: SimpleManual | ComplexManual) -> str:
        """Create a new manual process and return a unique MPID."""
        from random import randint

        now = datetime.now()
        if randint(0, 1) == 0:
            start, end = 65, 90
        else:
            start, end = 97, 122
        mpid = f"{chr(randint(start, end))}{randint(100, 999)}{now.strftime(r'%H%M%S')}"
        cls.__reg__.append(
            [
                (now.strftime(r"%y/%m/%d"), now.strftime(r"%H:%M:%S")),
                mpid,
                ManualObject,
                {},
            ]
        )

        ManualLogs.include(
            output=f"Manual Process {mpid} registered",
            logType=ManualLogType.SUCCESS,
        )
        return mpid

    @classmethod
    def terminate(cls) -> None:
        pass

    @classmethod
    def isRegistered(cls, ManualObject: SimpleManual | ComplexManual) -> bool:
        """Check whether a Manual object is registered."""
        return any(ManualObject is record[2] for record in cls.__reg__)

    @classmethod
    def getMPID(cls, ManualObject: SimpleManual | ComplexManual) -> str | None:
        """Return the process ID of a registered Manual object."""
        for record in cls.__reg__:
            if ManualObject is record[2]:
                return record[1]  # type: ignore[return-value]
        return None


class _ManualSchemeMeta(type):
    @property
    def delimiters(cls) -> str:
        """Return all core Manual delimiters as a single string."""
        return "".join(cls.DELIMITER.values())


class ManualScheme(metaclass=_ManualSchemeMeta):
    """Utility for Manual's syntax, semantics, and scheme processing."""

    DELIMITER: dict[str, str] = {
        "NEXT": ",",
        "CONTAINS": ":",
        "ENDS": ";",
        "CONTAINERSTART": "{",
        "CONTAINEREND": "}",
    }
    PARTITION: dict[str, str] = {
        "START": "[",
        "AMBIGUOUS": "?",
        "ATBEGINNING": "<<",
        "ATEND": ">>",
        "END": "]",
        "IS": "~",
        "ASSIGN": "=",
    }
    RANGE: dict[str, str] = {
        "EXTENDS": "|",
    }
    KEYWORD: dict[str, str] = {
        "SCHEME": "scheme",
        "LINK": "link",
        "VERSION": "version",
    }
    VALUE: dict[str, dict] = {
        "STRING": {
            "SINGLE": {"START": "'", "END": "'"},
            "DOUBLE": {"START": '"', "END": '"'},
        },
        "INTEGER": {},
        "BOOLEAN": {
            "TRUE": ["True", "Yes", 1],
            "FALSE": ["False", "No", 0],
        },
    }
    FIELDVAR: dict[str, str] = {
        "DATATYPE": "dt",
        "IDENTIFIER": "i",
        "STYPE": "st",
        "VALUE": "v",
        "CONTAINER": "con",
        "KEYWORD": "k",
    }
    SUPPORTED_EXTENSIONS = ["sma", "cma", "msh"]

    @classmethod
    def isDelimiter(cls, char: str) -> bool:
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def isPartition(cls, chars: str) -> bool:
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def isRange(cls, chars: str) -> bool:
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def isStringType(cls, content: str) -> ContentStringType:
        if not content or "\n" in content or "\r" in content or "\x00" in content:
            return ContentStringType.LITERAL
        try:
            path = Path(content)
            return ContentStringType.FILE if path.is_file() else ContentStringType.LITERAL
        except (OSError, ValueError):
            return ContentStringType.LITERAL

    @classmethod
    def prepare(cls, ManualObject: SimpleManual | ComplexManual) -> None:
        """Phase I: Read content from a file or literal string into numbered non-empty lines."""
        content = ManualObject.__data__

        if not isinstance(content, str):
            raise ManualObjectError(
                errorCode=1,
                message="bad initialization, internal data must begin as <str>",
            )

        string_type = cls.isStringType(content)

        match string_type:
            case ContentStringType.FILE:
                if not any(content.endswith(f".{ext}") for ext in cls.SUPPORTED_EXTENSIONS):
                    raise ManualFormatError(errorCode=1, message="invalid file extension.")
                with open(content, "r", encoding="utf-8") as file:
                    output = [
                        [i + 1, line.rstrip("\r\n")]
                        for i, line in enumerate(file)
                        if line.strip()
                    ]
            case ContentStringType.LITERAL:
                output = [
                    [i + 1, line]
                    for i, line in enumerate(content.splitlines())
                    if line.strip()
                ]
            case _:
                raise ManualCoreError(errorCode=1, message="unrecognized content string form")

        mpid = getattr(ManualObject, "mpid", getattr(ManualObject, "__mpid__", "0"))
        ManualLogs.include(
            output=f"Successfully prepared process {mpid}",
            logType=ManualLogType.SUCCESS,
        )

        ManualObject.__state__ += 1
        ManualObject.__data__ = output  # type: ignore[assignment]

    @classmethod
    def tokenize(cls, ManualObject: SimpleManual | ComplexManual) -> None:
        """Phase II: Tokenize each prepared line into field and delimiter tokens."""
        if ManualObject.__state__ < 2:
            cls.prepare(ManualObject)

        mpid = getattr(ManualObject, "mpid", getattr(ManualObject, "__mpid__", "0"))
        ManualLogs.include(
            output=f"Tokenizing process {mpid}...",
            logType=ManualLogType.PROCESS,
        )

        content = ManualObject.__data__
        if isinstance(content, str):
            content = [[i + 1, line] for i, line in enumerate(content.splitlines()) if line.strip()]

        delimiters = set(cls.DELIMITER.values())
        partition_brackets = {cls.PARTITION["START"], cls.PARTITION["END"]}
        quotes = {
            cls.VALUE["STRING"]["SINGLE"]["START"],
            cls.VALUE["STRING"]["DOUBLE"]["START"],
        }

        result: list[list[object]] = []
        for line_num, raw_line in content:
            fields: list[str] = []
            field = ""
            active_quote: str | None = None
            i = 0
            text = str(raw_line)

            while i < len(text):
                char = text[i]
                if active_quote is not None:
                    if char == "\\" and i + 1 < len(text):
                        field += char + text[i + 1]
                        i += 2
                        continue
                    if char == active_quote:
                        fields.append(field)
                        fields.append(char)
                        field = ""
                        active_quote = None
                    else:
                        field += char
                    i += 1
                    continue

                if char in quotes:
                    stripped = field.strip()
                    if stripped:
                        fields.append(stripped)
                    field = ""
                    fields.append(char)
                    active_quote = char
                elif char in delimiters or char in partition_brackets:
                    stripped = field.strip()
                    if stripped:
                        fields.append(stripped)
                    field = ""
                    fields.append(char)
                else:
                    field += char
                i += 1

            if active_quote is not None:
                raise ManualFormatError(
                    errorCode=2,
                    atLine=line_num,
                    message="unterminated quoted string",
                )

            trailing = field.strip()
            if trailing:
                fields.append(trailing)

            result.append([line_num, fields])

        ManualLogs.include(
            output=f"Successfully tokenized {len(result)} lines from process {mpid}",
            logType=ManualLogType.SUCCESS,
        )

        ManualObject.__state__ += 1
        ManualObject.__data__ = result  # type: ignore[assignment]

    @classmethod
    def interpret(cls, ManualObject: SimpleManual | ComplexManual):
        """Phase III: Data & logic interpretation."""
        from ..parsing.interpreter import interpret_manual

        return interpret_manual(ManualObject)  # type: ignore[arg-type]

    @classmethod
    def include(cls, content: str):
        """Load a .msh file or scheme string into the manual environment."""
        raise NotImplementedError("This function is not yet implemented.")


class ManualDEA:
    """Decoding and Encoding Algorithms for Manuals."""

    @classmethod
    def decode(
        cls, manual: SimpleManual, algorithmFile: str = "idea.py", *args
    ) -> dict | list | None:
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def configure(cls, *args):
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def encode(
        cls, manual: SimpleManual, algorithmFile: str = "idea.py", *args
    ) -> dict | list | None:
        raise NotImplementedError("This function is not yet implemented.")

    @classmethod
    def include(cls, content: str):
        raise NotImplementedError("This function is not yet implemented.")
