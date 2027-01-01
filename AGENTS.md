# AGENTS.md

## Project Overview

**Apstrac** (*APproximate STRAtegies Collection*) is a multi-library collection of developer utilities organized by host-language **flavors** and engine/API-specific **subflavors**.

- **Repository:** `https://github.com/MintXeido/Apstrac`
- **Current primary flavor:** **Apstrac Snake** (Python) at `foundation/flavors/snake/`
- **Current primary service:** **Manual** at `foundation/flavors/snake/src/manual/`
- **Reference handoff (external, do not assume migrated yet):** `/Users/mintxeido/Downloads/manuals-py-handoff`

## Promised Services (Snake Directory Names)

Directory names under `foundation/flavors/snake/src/` are canonical:

| Service | Directory | Purpose |
| --- | --- | --- |
| Manual | `manual` | Deterministic text-based data language (`.sma`, `.cma`, `.msh`, `.dea`) |
| AIO | `aio` | Associative Identity Obfuscation (`uAIO`, `bAIO`, `mAIO`) |
| Conclude | `conclude` | Auto-solving error/flow helper (`conclude()`) |
| Dads | `dads` | Data Additions (Roots, graphs, `EqualAB`, dynamic matrices) |
| Dlogger | `dlogger` | Lightweight smart debug logger |
| Postage | `postage` | Automatic updates via GitHub or other sources |
| Proreg | `proreg` | Process/object registry for tracking and elimination |
| Sortso | `sortso` | Sorting algorithms (well-known and Apstrac-developed) |
| Stads | `stads` | Statistics additions and formatting |
| Stance | `stance` | Configurable networking and event stances |
| Texaddi | `texaddi` | Text additions (`randomchar`, `randomstring`, tables, `randomCharSwap`, etc.) |

> Note: The service is spelled **`texaddi`** (one `t`), not `textaddi`.

## Repository Layout

```text
foundation/
  flavors/
    snake/        # Active Python flavor (src/<service>/)
    ...           # Other planned flavors (cappuccino, clamshell, expresso, extra, kite, latte, marshmallow, moon, moonstack, sugarcube)
  homebrew/       # Future Homebrew packaging
  setup/          # Future CLI/setup tooling
docs/
  concepts/manuals/   # Diagrams and Intro to Simple Manuals pages
  manuals.md          # Manuals reference documentation
  manuals-audit.md    # Audit of the manuals-py-handoff prototype
samples/
  manuals/
    simple/       # Sample .sma files
    complex/      # Planned .cma samples
    scheme/       # Planned .msh samples
tests/
  manual/         # unittest suite for Manuals
  aio/            # Planned AIO tests
extensions/       # Future VS Code extensions
assets/logos/     # Branding assets
```

## Manuals Conventions & Architecture

- **File extensions:**
  - `.sma` — Simple Manual (data documents)
  - `.cma` — Complex Manual (data + logic)
  - `.msh` — Manual Scheme (system-level `set:` stype and `dat:` datatype declarations)
  - `.dea` — Decoding and Encoding Algorithm definitions
- **Package layout (`foundation/flavors/snake/src/manual/`):**
  - `core/` — `enums.py`, `errors.py`, `warnings.py`, `registry.py` (`ManualLogs`, `ManualDataType`, `ManualStype`, `ManualProcess`, `ManualScheme`, `ManualDEA`)
  - `documents/` — `simple.py` (`SimpleManual`), `complex.py` (`ComplexManual`)
  - `parsing/` — `scheme.py` (`.msh` parser), `interpreter.py` (`.sma`/`.cma` Phase III interpreter)
  - `schemes/` — bundled `.msh` scheme files (`common.msh`, `uncommon.msh`, `custom.msh`)
  - `dea/` — `default.dea`, `idea.py`
  - Top-level `__init__.py` re-exports the public API (`from manual import ...`).
- **Core system (`parsing/scheme.py`):**
  - Uses zero-dependency Python standard library (`dataclasses`, `pathlib`).
  - Keep `.msh` parsing cleanly separated from `.sma`/`.cma` parsing while reusing token/definition dataclasses (`ManualToken`, `StypeDefinition`, `StypeReference`, `DataTypeDefinition`, `SchemeRegistry`).
- **Package imports & side effects:**
  - When migrating code into `foundation/flavors/snake/src/manual/`, use relative imports (e.g., `from .enums import ...`) rather than bare imports.
  - Do not run filesystem reads or `print()` calls at module import time.
  - Avoid hardcoded working-directory-relative paths like `'src/schemes/common.msh'`; resolve bundled schemes relative to `Path(__file__).resolve().parent`.
- **Typing & Python version:**
  - Target modern Python 3 (current dev environment is Python 3.14.7) with type annotations (`X | Y`, `list[...]`, `dict[...]`).

## Testing

Tests use the Python standard library `unittest` (no external test runner required):

```bash
python3 -m unittest discover -s tests/manual -v
```

By default, `tests/manual/` looks for the Manuals source package at `foundation/flavors/snake/src/manual/` and falls back to `/Users/mintxeido/Downloads/manuals-py-handoff/src` via the `MANUALS_SRC` environment variable override.

```bash
MANUALS_SRC=/path/to/manual/src python3 -m unittest discover -s tests/manual -v
```

## Current Status & Guidelines

- `manuals-py-handoff/src/` has been migrated into `foundation/flavors/snake/src/manual/` with relative imports and the audited bugs fixed (items 1–6 in [manuals-audit.md](docs/manuals-audit.md)).
- `SimpleManual` is now functional for all `common.msh` stypes/datatypes (`entry`, `auto`, `shelf`/`rec`, `scope`/`arr`, partitioned `rec[T]`/`arr[T]`, quoted escapes, and `file:` header skipping).
- Format rules: `file:` metadata and `//` comments are accepted in `.sma`, `.cma`, and `.msh`.
- Do **not** fully implement `mold` (`box`) or `tree` (`roo`) yet — they still need logic revisions.
- Keep `tests/manual/` green when making changes: `python3 -m unittest discover -s tests/manual -v`.
