# Apstrac Snake (Python)

The active **Python** flavor of [Apstrac](../../../README.md).

- **Status:** Active development (focused on **Manual**)
- **Runtime:** Python 3 (standard library only, tested on Python 3.14)

---

## Services

| Service | Directory | Status |
| --- | --- | --- |
| Manual | `src/manual/` | **Active** — `.msh` parser and `SimpleManual` (`.sma`) interpreter working |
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
├── parsing/         # scheme.py (.msh parser), interpreter.py (.sma/.cma interpreter)
├── schemes/         # common.msh, uncommon.msh, custom.msh
└── dea/             # default.dea, idea.py
```

### Currently Supported in `SimpleManual`
- `common.msh` stypes (`entry`, `auto`, `shelf`/`rec`, `scope`/`arr`) and datatypes (`any`, `str`, `int`, `boo`, `rec`, `arr`)
- Partitioned type hints (`rec[T]`, `arr[T]`)
- Interchangeable `: ... ;` and `, { ... }` container syntax
- Strict type checking for scalar and compound entries
- Overflowing merges for duplicate keys (configurable off via `file: overflowing, false;`)
- `file:` metadata headers and `//` comments

---

## Quick Start

From the repository root:

```bash
PYTHONPATH=foundation/flavors/snake/src python3 -c \
  "from manual import SimpleManual; m = SimpleManual('samples/manuals/simple/shelfExample.sma'); print(m.content)"
```

Run tests:

```bash
python3 -m unittest discover -s tests/manual -v
```

See the [Manuals Reference](../../../docs/manuals.md) for syntax and schema details.
