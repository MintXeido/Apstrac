"""JSON <-> Simple Manual (.sma) conversion helpers.

Intentionally scoped to Simple Manuals (.sma) only; ComplexManual (.cma)
objects are rejected with ``TypeError``.
"""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import TYPE_CHECKING, Literal

from ..core.enums import ManualVariantType
from .encoder import ContainerStyle, EncodingConfig, EncodingMode, encode_data
from .interpreter import interpret_sma

CSVTarget = Literal["arr", "box"]

if TYPE_CHECKING:
    from ..documents.simple import SimpleManual


def sma_to_json(
    manual_or_source: SimpleManual | str | Path,
    *,
    indent: int | None = 2,
    sort_keys: bool = False,
) -> str:
    """Convert a SimpleManual (.sma) object, file path, or source string to JSON."""
    if hasattr(manual_or_source, "type"):
        if manual_or_source.type != ManualVariantType.SIMPLE:  # type: ignore[union-attr]
            raise TypeError(
                "JSON conversion is only supported for Simple Manuals (.sma), "
                f"not {manual_or_source.type.name}."  # type: ignore[union-attr]
            )
        data = manual_or_source.content  # type: ignore[union-attr]
    elif isinstance(manual_or_source, Path):
        if manual_or_source.suffix != ".sma":
            raise TypeError(
                f"JSON conversion is only supported for .sma files, got {manual_or_source.suffix!r}."
            )
        data = interpret_sma(manual_or_source.read_text(encoding="utf-8"))
    elif isinstance(manual_or_source, str):
        candidate = Path(manual_or_source)
        if "\n" not in manual_or_source and candidate.is_file():
            if candidate.suffix != ".sma":
                raise TypeError(
                    f"JSON conversion is only supported for .sma files, got {candidate.suffix!r}."
                )
            data = interpret_sma(candidate.read_text(encoding="utf-8"))
        else:
            data = interpret_sma(manual_or_source)
    else:
        raise TypeError(f"Expected SimpleManual, str, or Path, got {type(manual_or_source).__name__}.")

    return json.dumps(data, indent=indent, sort_keys=sort_keys)


def json_to_sma(
    json_input: str | Path | dict[str, object],
    *,
    config: EncodingConfig | None = None,
    mode: EncodingMode = "auto",
    container_style: ContainerStyle = "brace",
    indent: int = 4,
) -> str:
    """Convert a JSON object, JSON string, or .json file path into .sma text."""
    if isinstance(json_input, dict):
        data: object = json_input
    elif isinstance(json_input, Path):
        data = json.loads(json_input.read_text(encoding="utf-8"))
    elif isinstance(json_input, str):
        candidate = Path(json_input)
        if "\n" not in json_input and candidate.is_file():
            data = json.loads(candidate.read_text(encoding="utf-8"))
        else:
            data = json.loads(json_input)
    else:
        raise TypeError(f"Expected dict, str, or Path, got {type(json_input).__name__}.")

    if not isinstance(data, dict):
        raise ValueError("Top-level JSON value must be an object (dict) to convert to .sma.")

    cfg = config if config is not None else EncodingConfig(
        mode=mode,
        container_style=container_style,
        indent=indent,
    )
    return encode_data(data, cfg, source=None)


def _infer_csv_cell(raw: str) -> tuple[str, object]:
    """Infer Manual datatype name and Python value for a CSV cell."""
    text = raw.strip()
    lower = text.lower()
    if lower in ("true", "false"):
        return "boo", lower == "true"
    try:
        return "int", int(text)
    except ValueError:
        pass
    try:
        return "flo", float(text)
    except ValueError:
        pass
    return "str", raw


def _format_csv_cell(dtype: str, val: object) -> str:
    if dtype == "boo":
        return "true" if val else "false"
    if dtype in ("int", "flo"):
        return str(val)
    escaped = str(val).replace("\\", "\\\\").replace('"', '\\"')
    return f'"{escaped}"'


def _read_csv_rows(csv_input: str | Path | list[list[object]]) -> list[list[object]]:
    if isinstance(csv_input, list):
        return [list(row) for row in csv_input]
    if isinstance(csv_input, Path):
        text = csv_input.read_text(encoding="utf-8")
    elif isinstance(csv_input, str):
        candidate = Path(csv_input)
        text = candidate.read_text(encoding="utf-8") if ("\n" not in csv_input and candidate.is_file()) else csv_input
    else:
        raise TypeError(f"Expected list, str, or Path, got {type(csv_input).__name__}.")
    return [list(row) for row in csv.reader(io.StringIO(text))]


def _rows_to_box_text(rows: list[list[object]], name: str) -> str:
    if not rows:
        return f"box, {name};\n"

    typed_rows: list[list[tuple[str, object]]] = []
    for row in rows:
        typed_row: list[tuple[str, object]] = []
        for cell in row:
            if isinstance(cell, bool):
                typed_row.append(("boo", cell))
            elif isinstance(cell, int):
                typed_row.append(("int", cell))
            elif isinstance(cell, float):
                typed_row.append(("flo", cell))
            else:
                typed_row.append(_infer_csv_cell(str(cell)))
        typed_rows.append(typed_row)

    # Auto-partition row types if every row is homogeneous
    row_type_names: list[str] = []
    all_homogeneous = True
    for tr in typed_rows:
        types = {dt for dt, _ in tr}
        if len(types) == 1:
            row_type_names.append(next(iter(types)))
        else:
            all_homogeneous = False
            break

    if all_homogeneous and row_type_names:
        part = "::".join(row_type_names)
        lines = [f"box, {name}[{part}]:"]
        for r_idx, tr in enumerate(typed_rows):
            sep = " ::" if r_idx < len(typed_rows) - 1 else ";"
            cells = ", ".join(_format_csv_cell(dt, val) for dt, val in tr)
            lines.append(f"    {cells}{sep}")
        return "\n".join(lines) + "\n"

    lines = [f"box, {name}:"]
    for r_idx, tr in enumerate(typed_rows):
        sep = " ::" if r_idx < len(typed_rows) - 1 else ";"
        cells = ", ".join(f"{dt}, {_format_csv_cell(dt, val)}" for dt, val in tr)
        lines.append(f"    {cells}{sep}")
    return "\n".join(lines) + "\n"


def _rows_to_arr_text(rows: list[list[object]], name: str) -> str:
    if not rows:
        return f"arr, {name};\n"
    converted: list[list[object]] = []
    for row in rows:
        out_row: list[object] = []
        for cell in row:
            if isinstance(cell, (bool, int, float)):
                out_row.append(cell)
            else:
                _, val = _infer_csv_cell(str(cell))
                out_row.append(val)
        converted.append(out_row)
    return encode_data({name: converted}, EncodingConfig(mode="auto", container_style="brace"))


def csv_to_cma(
    csv_input: str | Path | list[list[object]],
    *,
    name: str = "table",
    target: CSVTarget = "arr",
) -> str:
    """Convert CSV data to a Complex Manual (.cma) string.

    ``target`` defaults to ``"arr"`` (compatible with both .sma and .cma).
    Use ``target="box"`` to emit an uncommon ``box``/``mold`` matrix (.cma only).
    """
    rows = _read_csv_rows(csv_input)
    if target == "box":
        return "use: 'uncommon.msh';\n\n" + _rows_to_box_text(rows, name)
    if target == "arr":
        return _rows_to_arr_text(rows, name)
    raise ValueError(f"Invalid CSV target {target!r}; expected 'arr' or 'box'.")


def csv_to_sma(
    csv_input: str | Path | list[list[object]],
    *,
    name: str = "table",
) -> str:
    """Convert CSV data to a Simple Manual (.sma) string using a 2D ``arr``."""
    rows = _read_csv_rows(csv_input)
    return _rows_to_arr_text(rows, name)


def _extract_tabular_rows(
    data: dict[str, object],
    *,
    key: str | None = None,
) -> list[list[object]]:
    """Auto-detect suitable 2D list (box/arr) or list-of-dicts data for CSV export."""
    candidates: list[tuple[str, object]]
    if key is not None:
        if key not in data:
            raise KeyError(f"Key {key!r} not found in Manual document.")
        candidates = [(key, data[key])]
    else:
        candidates = list(data.items())

    for _, val in candidates:
        if isinstance(val, list) and val:
            if all(isinstance(row, list) for row in val):
                return val  # 2D list (box or nested arr)
            if all(isinstance(row, dict) for row in val):
                headers: list[str] = []
                for row in val:
                    for k in row.keys():
                        if k not in headers:
                            headers.append(str(k))
                return [headers, *[[row.get(h, "") for h in headers] for row in val]]

    raise ValueError("No suitable tabular data (box, 2D arr, or arr of rec) found to export as CSV.")


def _rows_to_csv_text(rows: list[list[object]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerows(rows)
    return buf.getvalue()


def cma_to_csv(
    manual_or_source: object,
    *,
    key: str | None = None,
    schemes: list[str | Path] | None = None,
) -> str:
    """Convert tabular data (``box`` / 2D ``arr`` / ``arr`` of ``rec``) in a .cma to CSV."""
    from .complex_interpreter import interpret_cma

    if hasattr(manual_or_source, "type"):
        if manual_or_source.type != ManualVariantType.COMPLEX:  # type: ignore[union-attr]
            raise TypeError(
                f"cma_to_csv only accepts ComplexManual (.cma), not {manual_or_source.type.name}."  # type: ignore[union-attr]
            )
        data = manual_or_source.content  # type: ignore[union-attr]
    elif isinstance(manual_or_source, (str, Path)):
        path = Path(manual_or_source)
        if isinstance(manual_or_source, Path) or ("\n" not in manual_or_source and path.is_file()):
            if path.suffix != ".cma":
                raise TypeError(f"cma_to_csv expects a .cma file, got {path.suffix!r}.")
            data = interpret_cma(
                path.read_text(encoding="utf-8"),
                schemes=schemes,
                base_dir=path.resolve().parent,
            )
        else:
            data = interpret_cma(str(manual_or_source), schemes=schemes)
    else:
        raise TypeError(f"Expected ComplexManual, str, or Path, got {type(manual_or_source).__name__}.")

    return _rows_to_csv_text(_extract_tabular_rows(data, key=key))


def sma_to_csv(
    manual_or_source: object,
    *,
    key: str | None = None,
) -> str:
    """Convert tabular ``arr`` data in a Simple Manual (.sma) to CSV."""
    if hasattr(manual_or_source, "type"):
        if manual_or_source.type != ManualVariantType.SIMPLE:  # type: ignore[union-attr]
            raise TypeError(
                f"sma_to_csv only accepts SimpleManual (.sma), not {manual_or_source.type.name}."  # type: ignore[union-attr]
            )
        data = manual_or_source.content  # type: ignore[union-attr]
    elif isinstance(manual_or_source, (str, Path)):
        path = Path(manual_or_source)
        if isinstance(manual_or_source, Path) or ("\n" not in manual_or_source and path.is_file()):
            if path.suffix != ".sma":
                raise TypeError(f"sma_to_csv expects a .sma file, got {path.suffix!r}.")
            data = interpret_sma(path.read_text(encoding="utf-8"))
        else:
            data = interpret_sma(str(manual_or_source))
    else:
        raise TypeError(f"Expected SimpleManual, str, or Path, got {type(manual_or_source).__name__}.")

    return _rows_to_csv_text(_extract_tabular_rows(data, key=key))


def _is_2d_scalar_matrix(value: object) -> bool:
    if not isinstance(value, list) or not value:
        return False
    return all(
        isinstance(row, list)
        and bool(row)
        and all(isinstance(cell, (str, int, float, bool)) for cell in row)
        for row in value
    )


def json_to_cma(
    json_input: str | Path | dict[str, object],
    *,
    config: EncodingConfig | None = None,
    mode: EncodingMode = "auto",
    container_style: ContainerStyle = "brace",
    indent: int = 4,
    use_box: bool = False,
) -> str:
    """Convert a JSON object, JSON string, or .json file path into .cma text.

    When ``use_box=True``, 2D scalar matrices are emitted as uncommon
    ``box``/``mold`` blocks with ``use: 'uncommon.msh';``.
    """
    if isinstance(json_input, dict):
        data: object = json_input
    elif isinstance(json_input, Path):
        data = json.loads(json_input.read_text(encoding="utf-8"))
    elif isinstance(json_input, str):
        candidate = Path(json_input)
        data = (
            json.loads(candidate.read_text(encoding="utf-8"))
            if ("\n" not in json_input and candidate.is_file())
            else json.loads(json_input)
        )
    else:
        raise TypeError(f"Expected dict, str, or Path, got {type(json_input).__name__}.")

    if not isinstance(data, dict):
        raise ValueError("Top-level JSON value must be an object (dict) to convert to .cma.")

    cfg = config if config is not None else EncodingConfig(
        mode=mode,
        container_style=container_style,
        indent=indent,
    )

    if not use_box:
        return encode_data(data, cfg, source=None)

    box_blocks: list[str] = []
    regular: dict[str, object] = {}
    for key, val in data.items():
        if _is_2d_scalar_matrix(val):
            box_blocks.append(_rows_to_box_text(val, key))  # type: ignore[arg-type]
        else:
            regular[key] = val

    parts: list[str] = []
    if box_blocks:
        parts.append("use: 'uncommon.msh';\n")
    if regular:
        parts.append(encode_data(regular, cfg, source=None))
    parts.extend(box_blocks)
    return "\n".join(p.rstrip("\n") for p in parts if p) + "\n"


def _flatten_for_sma(value: object, *, allow_flatten: bool) -> object:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, list):
        return [_flatten_for_sma(item, allow_flatten=allow_flatten) for item in value]
    if isinstance(value, dict):
        return {str(k): _flatten_for_sma(v, allow_flatten=allow_flatten) for k, v in value.items()}
    if not allow_flatten:
        raise TypeError(
            f"Cannot convert custom host object {type(value).__name__!r} to .sma "
            "(pass flatten_unsupported=True to convert it to a record/string)."
        )
    if hasattr(value, "__dict__") and value.__dict__:
        attrs = value.__dict__
        if list(attrs.keys()) == ["value"]:
            return _flatten_for_sma(attrs["value"], allow_flatten=True)
        return {str(k): _flatten_for_sma(v, allow_flatten=True) for k, v in attrs.items()}
    return str(value)


def sma_to_cma(
    manual_or_source: SimpleManual | str | Path,
    *,
    mode: EncodingMode = "preserve",
    container_style: ContainerStyle = "preserve",
    indent: int = 4,
) -> str:
    """Convert a Simple Manual (.sma) to Complex Manual (.cma) text (lossless)."""
    if hasattr(manual_or_source, "type"):
        if manual_or_source.type != ManualVariantType.SIMPLE:  # type: ignore[union-attr]
            raise TypeError(
                f"sma_to_cma only accepts SimpleManual (.sma), not {manual_or_source.type.name}."  # type: ignore[union-attr]
            )
        source: str | None = getattr(manual_or_source, "source", None)
        data = manual_or_source.content  # type: ignore[union-attr]
    elif isinstance(manual_or_source, (str, Path)):
        path = Path(manual_or_source)
        if isinstance(manual_or_source, Path) or ("\n" not in manual_or_source and path.is_file()):
            if path.suffix != ".sma":
                raise TypeError(f"sma_to_cma expects a .sma file, got {path.suffix!r}.")
            source = path.read_text(encoding="utf-8")
        else:
            source = str(manual_or_source)
        data = interpret_sma(source)
    else:
        raise TypeError(f"Expected SimpleManual, str, or Path, got {type(manual_or_source).__name__}.")

    cfg = EncodingConfig(mode=mode, container_style=container_style, indent=indent)
    return encode_data(data, cfg, source=source)


def cma_to_sma(
    manual_or_source: object,
    *,
    mode: EncodingMode = "auto",
    container_style: ContainerStyle = "brace",
    indent: int = 4,
    schemes: list[str | Path] | None = None,
    flatten_unsupported: bool = False,
) -> str:
    """Convert a Complex Manual (.cma) to valid Simple Manual (.sma) text.

    Strips ``.cma``-only headers (``use:``, ``link:``) and re-emits using only
    ``common.msh`` types (``box`` matrices become 2D ``arr``; struct dicts
    like ``rgb`` become ``rec``). Custom host class instances raise
    ``TypeError`` unless ``flatten_unsupported=True``.
    """
    from .complex_interpreter import interpret_cma

    if hasattr(manual_or_source, "type"):
        if manual_or_source.type != ManualVariantType.COMPLEX:  # type: ignore[union-attr]
            raise TypeError(
                f"cma_to_sma only accepts ComplexManual (.cma), not {manual_or_source.type.name}."  # type: ignore[union-attr]
            )
        data = manual_or_source.content  # type: ignore[union-attr]
    elif isinstance(manual_or_source, (str, Path)):
        path = Path(manual_or_source)
        if isinstance(manual_or_source, Path) or ("\n" not in manual_or_source and path.is_file()):
            if path.suffix != ".cma":
                raise TypeError(f"cma_to_sma expects a .cma file, got {path.suffix!r}.")
            data = interpret_cma(
                path.read_text(encoding="utf-8"),
                schemes=schemes,
                base_dir=path.resolve().parent,
            )
        else:
            data = interpret_cma(str(manual_or_source), schemes=schemes)
    else:
        raise TypeError(f"Expected ComplexManual, str, or Path, got {type(manual_or_source).__name__}.")

    normalized = _flatten_for_sma(data, allow_flatten=flatten_unsupported)
    cfg = EncodingConfig(mode=mode, container_style=container_style, indent=indent)
    return encode_data(normalized, cfg, source=None)  # type: ignore[arg-type]
