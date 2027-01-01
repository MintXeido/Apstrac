<div align="center">
  <img src="assets/logos/apstrac.png" width="200" /><br><br>
  <i><b>Apstrac</b> — APproximate STRAtegies Collection</i>
</div>

---

**Apstrac** is a multi-library collection of developer utilities organized by host-language **flavors** and engine/API-specific **subflavors**. It brings together deterministic text-based data formats, identity obfuscation, lightweight logging, debugging, networking/event stances, data structures, statistics, sorting, and automatic project updates.

> **Current Focus:** **Apstrac Snake** (Python) — specifically the **Manual** service.

---

## Promised Services

| Service | Package | Description |
| --- | --- | --- |
| **Manual** | `manual` | Deterministic text-based data language (`.sma`, `.cma`, `.msh`, `.dea`) with schemes, stypes, datatypes, partitioning, and DEAs. |
| **AIO** | `aio` | Associative Identity Obfuscation (`uAIO`, `bAIO`, `mAIO`) for compact object identity serialization. |
| **Conclude** | `conclude` | Auto-solving error and control-flow helper (`conclude()`). |
| **Dads** | `dads` | Data Additions — roots, graphs, dynamic matrices, and `EqualAB` memory-tamper resistance. |
| **Dlogger** | `dlogger` | Lightweight, smart debug logging library. |
| **Postage** | `postage` | Automatic project/application updates via GitHub or other sources. |
| **Proreg** | `proreg` | Process/object registry for tracking and safe elimination. |
| **Sortso** | `sortso` | Well-known sorting algorithms plus Apstrac-developed approaches. |
| **Stads** | `stads` | Statistics additions, formatting, and percentage utilities. |
| **Stance** | `stance` | Configurable networking and event handling through communal, 1-to-1, global, and private stances. |
| **Texaddi** | `texaddi` | Text additions (`randomchar`, `randomstring`, tables, `randomCharSwap`, etc.). |

---

## Flavors & Subflavors

| Flavor | Language / Target | Parent Flavor | Status |
| --- | --- | --- | --- |
| [Snake](foundation/flavors/snake/README.md) | Python | — | **Active** (`manual` in development) |
| [Cappuccino](foundation/flavors/cappuccino/README.md) | Kotlin | — | Planned |
| [Clamshell](foundation/flavors/clamshell/README.md) | Rust | — | Planned |
| [Expresso](foundation/flavors/expresso/README.md) | Java | — | Planned |
| [Marshmallow](foundation/flavors/marshmallow/README.md) | Java (Minecraft Fabric) | Expresso | Planned |
| [Sugarcube](foundation/flavors/sugarcube/README.md) | Java (Minecraft Forge) | Expresso | Planned |
| [Extra](foundation/flavors/extra/README.md) | C / C++ | — | Planned |
| [Kite](foundation/flavors/kite/README.md) | C / C++ (Minecraft C++ / Falcon) | Extra | Planned |
| [Latte](foundation/flavors/latte/README.md) | JavaScript | — | Planned |
| [Moon](foundation/flavors/moon/README.md) | Lua (Base) | — | Planned |
| [Moonstack](foundation/flavors/moonstack/README.md) | Roblox Luau | Moon | Planned |

---

## Quick Start (Apstrac Snake — Manual)

```bash
PYTHONPATH=foundation/flavors/snake/src python3 -c \
  "from manual import SimpleManual; print(SimpleManual('samples/manuals/simple/entryExample.sma').content)"
```

Run the unit test suite (Python standard library `unittest`, zero external dependencies):

```bash
python3 -m unittest discover -s tests/manual -v
```

---

## Documentation

- [Manuals Reference](docs/manuals.md) — File variants (`.sma`, `.cma`, `.msh`, `.dea`), core stypes, and datatypes
- [Manuals Prototype Audit](docs/manuals-audit.md) — Audit log and migration status for the Python handoff
- [Agent Guide](AGENTS.md) — Repository layout, conventions, and testing workflow

---

## Roadmap

- Finish `SimpleManual` metadata/uncommon stypes (`mold` and `tree` pending logic revisions)
- Implement `ComplexManual` (`.cma`) with advanced partitioning and uncommon/custom schemes
- Implement `ManualDEA` encoding/decoding algorithms
- Expand **Apstrac Snake** to the remaining promised services (`aio`, `dlogger`, `texaddi`, etc.)
- Build the cross-platform **Apstrac CLI** (with future Homebrew distribution) and **VS Code extensions**

---

## License

See [LICENSE](LICENSE) for details.
