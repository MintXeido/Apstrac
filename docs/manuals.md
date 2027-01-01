# Manuals (v0.1.010127) Documentation

**Manual** is Apstrac's deterministic text-based data language inspired by CSV, JSON, and C++ syntax. It supports simple and complex data documents, declarative schemas, encoding/decoding pipelines, partitioning, defaults, overflowing merges, and configurable literalization levels.

> See [manuals-audit.md](manuals-audit.md) for the historical audit and migration log from the Python handoff prototype.

---

## File Types & Variants

| Extension | Name | Role |
| --- | --- | --- |
| `.msh` | Manual Scheme | System-level declarations defining stypes (`set:`), datatypes (`dat:`), and scheme composition (`use:`). Supports `file:` metadata and `//` comments. |
| `.sma` | Simple Manual | Data documents using `common.msh` stypes/datatypes, `file:` metadata (`overflowing`), `//` comments, defaults, and interchangeable `: ;` / `, { }` containers. |
| `.cma` | Complex Manual | Extended documents supporting `use:` schemes, `link:` file linking, custom/uncommon stypes & datatypes, deep partitioning, and range partitioning. |
| `.dea` | Decoding & Encoding Algorithm | Declarative `ini` / `dec` / `enc` pipelines (`pre`, `mid`, `pos`) controlling decode/encode transforms and host hooks. |

---

## Simple Manuals (`.sma` — `SimpleManual`)

- **Core datatypes (`common.msh`):** `any` (`None`), `str` (`""`), `int` (`0`), `boo` (`False`), `rec` (`{}`), `arr` (`[]`).
- **Valueless defaults:** Omitting a value assigns the datatype's fresh default (e.g., `str, s;` → `""`, `rec, r;` → `{}`).
- **Containers:** Both `: ... ;` and `, { ... };` are interchangeable across `rec`, `arr`, `auto`, and compound entries.
- **Compound entries:** Strictly validated against their declared datatype (non-integers under `int` and non-booleans under `boo` raise `ManualDataError`).
- **Overflowing merges:** Duplicate keys merge by default (`dict+dict`, `list+list`, `list+scalar`, `scalar+scalar`). Disable via `file: overflowing, false;`.
- **Comments:** Single-line `//` comments are supported in `.sma`, `.cma`, and `.msh`.
- **Streaming parser:** Uses a lazy regex token generator (`_iter_tokens`) keeping peak heap low on large files (~100 MB on a 1M-line varied `.sma`).

```text
file:
    overflowing, true
;

str, firstMessage, "Hello world!";
int, favoriteNumber, 42;
boo, isHappy, True;

rec[int], ageGroups:
    children, 13,
    teen, 16,
    adult, 17;

arr[str], tags, { 'alpha', 'beta', 'gamma' };
```

---

## Manual Schemes (`.msh` v2)

Schemes compose with `use: 'common.msh';` and separate **syntax** (`slots`, `head`, `body`) from **behavior** (`bind`, `emit`, `partition`).

### Stype Behavior (`emit`)

| `emit` | Meaning | Example |
| --- | --- | --- |
| `value` | Single scalar | `constant` |
| `member` | Key → value entry in parent | `entry`, `sur` |
| `item` | Element appended to parent list | `item` |
| `hoist` | Organizer (no container; binds `OB` into parent scope) | `auto` |
| `group` | Shares `OB` + `ID` across multiple values | `compound_entry` |
| `struct` | Maps positional values to datatype `fields` | `tuple` (e.g., `rgb`) |
| `map` / `list` | Nested dictionary or list container | `shelf`, `scope` |

### Opt-in Partitioning (`partition`)

Partitioning is **opt-in per stype** (default: not partitionable):

- `locked` — scheme owns the exact slots; callers cannot write `[...]` (e.g., `tuple` / `rgb`).
- `{ &OB }` — single-slot type hint (`rec[str]`, `arr[int]`).
- `{ &OB, range }` — inline sizing & positional ranges (`arr[3, 0|1~int, 2~str, 3~boo]`).
- `{ &OB, deep }` — recursive nested partitions (`arr[arr[int]]`, `rec[rec[any]]`, `arr[rgb]`).

### Custom Datatype Example (`samples/manuals/scheme/rgb.msh`)

```text
use: 'common.msh';

dat:
    rgb, {
        aliases, { 'COLOR_RGB' },
        host,    'dict',
        stypes,  { &auto, &tuple },
        fields,  {
            R, { type, int, bounds, 0|255 },
            G, { type, int, bounds, 0|255 },
            B, { type, int, bounds, 0|255 }
        },
        default, { R, 0, G, 0, B, 0 }
    }
;
```

---

## Complex Manuals (`.cma` — `ComplexManual`)

Samples live in [samples/manuals/complex/](../samples/manuals/complex/):

- `comments.cma` — `//` comments
- `deep_partitioning.cma` — `arr[str]`, `rec[str]`, `arr[arr[int]]`, `rec[rec[any]]`
- `ranges.cma` — `>>` (from start), `<<` (from end), `start|end~type`, `type[size]`
- `linking.cma` — `link:` / `link, <path>;` for linking `.sma`/`.cma` documents (with cycle protection)
- `scheming.cma` — `use: '../scheme/rgb.msh';` with `rgb, Red: 227, 59, 70;`, `rgb:` auto form, `rgb, Black;` default, and `arr[rgb], palette:`

### Programmatic Registration (Python)

Custom stypes and datatypes can also be registered directly in Python without writing `.msh`:

```python
from manual import ComplexManual, ManualDataType, ManualStype

ManualStype.include(
    "pair",
    head=("OB", "ID"),
    body=("constant", "..."),
    bind=("OB", "ID"),
    emit="struct",
    partition=("locked",),
)
ManualDataType.include(
    "POINT_2D",
    "point",
    dict,
    stypes=("auto", "pair"),
    fields=(("x", int), ("y", int)),
    default={"x": 0, "y": 0},
    has_default=True,
)
```

---

## Configurable Encoding & `.dea` v2 Pipelines

### Post-Construction Encoding Config

Both `SimpleManual` and `ComplexManual` preserve their original source and literalization level by default:

```python
from manual import SimpleManual

m = SimpleManual("samples/manuals/simple/shelfExample.sma")
m.encode()                                        # preserves original source
m.configure_encoding(mode="auto", container_style="brace")
m.encode()                                        # re-emits auto + brace style
m.encode(mode="explicit", container_style="colon")  # one-off override
```

### `.dea` v2 (`ManualDEA`)

```text
ini:
    accept, { &sma, &cma },
    allow_comments, True,
    allow_overflow, True
;
dec:
    pre, { normalize_newlines, True, strip_bom, True },
    mid, { parse, True, apply_defaults, True, enforce_partitions, True, enforce_bounds, True },
    pos, { sort_keys, False }
;
enc:
    pre, { validate, True, sort_keys, False },
    mid, { mode, preserve, container_style, preserve, indent, 4 },
    pos, { preserve_metadata, True, preserve_comments, True, minify, False, trailing_newline, True }
;
```

Custom `.dea` files can extend `default.dea` via `use: 'default.dea';` and invoke registered Python callbacks via `ManualDEA.register_hook(name, fn)`.

---

## Uncommon Stypes & Datatypes (`uncommon.msh`)

| Name | Kind | Default | Notes |
| --- | --- | --- | --- |
| `mold` | stype | — | Row-separated matrix (`::`), `emit, matrix`, `partition, { &OB, range, deep }` |
| `box` | datatype | `[]` | 2D matrix using `mold`; supports unpartitioned and `[str::int::boo]` row-partitioned forms |
| `flo` / `dob` | datatype | `0.0` | Strict float / double |
| `chr` | datatype | `""` | Strict single character (length 1) |
| `uni` | datatype | `0` | Strict unsigned integer (`>= 0`) |
| `emp` | datatype | `None` | Empty / null value (`NoneType`) |
| `hex` | datatype | `0` | Hexadecimal (`0xFF`, `#1A`, or bare hex → `int`) |

## Missing Host Policy (`ComplexManual`)

`ComplexManual(..., missing_host="strict")` controls unknown `.msh` `host` targets:
- `"strict"` (default) — raises `ManualCoreError`
- `"permissive"` — logs a warning and falls back to the raw value / field `dict`
- `"create"` — dynamically creates and caches a host class (`get_created_host_class(name)`)

## Conversions (`manual.parsing.convert`)

- **JSON ↔ `.sma`:** `sma_to_json()`, `json_to_sma()`, `SimpleManual.to_json()`, `SimpleManual.from_json()`
- **JSON → `.cma`:** `json_to_cma(..., use_box=False)` (when `use_box=True`, 2D scalar matrices become `box`)
- **CSV ↔ `.cma`/`.sma`:** `csv_to_cma(..., target="arr")`, `csv_to_sma()`, `cma_to_csv()`, `sma_to_csv()` (auto-detects `box`, 2D `arr`, or `arr` of `rec`)
- **`.sma` ↔ `.cma`:** `sma_to_cma()` (lossless), `cma_to_sma(..., flatten_unsupported=False)`

## Editor Support

See [Apstrac Extension Pack](../extensions/apstrac-ext/README.md) (`apstrac-ext`) — by **DMI Clover Lab Group** and **Danny (MintXeido)**.

---

## Concepts & Visual Diagrams

- `docs/early_concepts/manuals/diagrams/` — Early stype diagrams
- `docs/early_concepts/manuals/intro_to_simple_manuals_i/` — Intro to Simple Manuals I (Pages I & II)
- Note: `tree` (`roo`) remains deferred pending logic revisions.
