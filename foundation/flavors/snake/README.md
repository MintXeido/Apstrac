# Apstrac Snake (Python)

The active **Python** flavor of [Apstrac](../../../README.md).

- **Status:** Active development (focused on **Manual**)
- **Runtime:** Python 3 (standard library only, tested on Python 3.14)

---

## Services

| Service | Directory | Status |
| --- | --- | --- |
| Manual | `src/manual/` | **Active** — `.msh` v2, `.dea` v2, `SimpleManual`, `ComplexManual` working |
| AIO | `src/aio/` | Planned |
| Conclude | `src/conclude/` | Planned |
| Dads | `src/dads/` | Planned |
| Dlogger | `src/dlogger/` | Planned |
| Postage | `src/postage/` | Planned |
| Proreg | `src/proreg/` | Planned |
| Sortso | `src/sortso/` | Planned |
| Stads | `src/stads/` | Planned |
| Stance | `src/stance/` | Planned |
| Texaddi | `src/texaddi/` | Planned |

---

## Manual Package Layout (`src/manual/`)

```text
src/manual/
├── __init__.py      # Public API re-exports, CONFIG, SCHEMES_DIR, load_core_schemes()
├── core/            # enums.py, errors.py, warnings.py, registry.py
├── documents/       # simple.py (SimpleManual), complex.py (ComplexManual)
├── parsing/         # scheme.py, interpreter.py, complex_interpreter.py, encoder.py, dea.py, convert.py
├── schemes/         # common.msh (v2), uncommon.msh, custom.msh
└── dea/             # default.dea (v2), idea.py
```

### Key Capabilities
- **`.msh` v2:** `use:` composition, explicit `slots`/`head`/`body`/`bind`/`emit`, opt-in `partition` (`locked`, `OB`, `range`, `deep`), named-field `dat:` (`fields` with `bounds`, `default`, `accept`).
- **`uncommon.msh`:** `mold` stype (`::` row separator) and uncommon datatypes: `box` (`[]`), `flo` (`0.0`), `dob` (`0.0`), `chr` (`""`, length 1), `uni` (`0`, `>= 0`), `emp` (`None`), and `hex` (`0`, `0x`/`#`/bare hex).
- **`SimpleManual` (`.sma`):** Streaming lexer (`_iter_tokens`), `common.msh` stypes/datatypes, valueless defaults, strict compound entries, interchangeable `: ;` and `, { }`, overflowing merges (configurable via `file: overflowing, false;`), `//` comments.
- **`ComplexManual` (`.cma`):** Inline `use:` schemes, `link:` file linking, custom `struct`/`tuple` datatypes (e.g., `rgb`, `vec3`, `mat3`), ranged partitioning (`>>`, `<<`, `0|1~int`, `2~str[2]`), deep partitioning (`arr[arr[int]]`, `rec[rec[any]]`), `missing_host` policies (`"strict"`, `"permissive"`, `"create"`), and programmatic registration (`ManualStype.include()`, `ManualDataType.include()`).
- **Conversions (`convert.py`):** JSON ↔ `.sma`, JSON → `.cma` (`use_box`), CSV ↔ `.cma`/`.sma` (auto-detects `box`, 2D `arr`, or `arr` of `rec`), and `.sma` ↔ `.cma`.
- **Encoding & `.dea` v2:** Post-construction `configure_encoding()` / `encode()` defaulting to `preserve`, plus declarative `ini` / `dec` / `enc` pipelines and Python hook registration (`ManualDEA`).
- **VS Code Support:** [Apstrac Extension Pack](../../../extensions/apstrac-ext/README.md) (`apstrac-ext`).

---

## Quick Start

From the repository root:

```bash
# Simple Manual (.sma)
PYTHONPATH=foundation/flavors/snake/src python3 -c \
  "from manual import SimpleManual; print(SimpleManual('samples/manuals/simple/shelfExample.sma').content)"

# Complex Manual (.cma) with custom RGB scheme
PYTHONPATH=foundation/flavors/snake/src python3 -c \
  "from manual import ComplexManual; print(ComplexManual('samples/manuals/complex/scheming.cma').content)"
```

Run tests:

```bash
python3 -m unittest discover -s tests/manual -v
```

Run the 1M-line benchmark (optional):

```bash
python3 tests/manual/bench_1m.py
```

See the [Manuals Reference](../../../docs/manuals.md) for syntax and schema details.
