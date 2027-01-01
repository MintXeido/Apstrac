# Manuals (v0.1.000026) Documentation

**Manual** is Apstrac's deterministic text-based data language inspired by CSV, JSON, and C++ syntax. It is designed for simple and complex data management, configuration, networking, and large-scale storage with optimization and partitioning support.

> See [manuals-audit.md](manuals-audit.md) for the current implementation status and known bugs in the Python handoff prototype.

---

## File Types & Variants

| Extension | Name | Role |
| --- | --- | --- |
| `.msh` | Manual Scheme | System-level declarations defining stypes (`set:`) and datatypes (`dat:`). Supports `file:` metadata and `//` comments. |
| `.sma` | Simple Manual | Data-only documents using declared stypes and datatypes. Supports `file:` metadata and `//` comments. |
| `.cma` | Complex Manual | Extended documents supporting `file:` metadata, `//` comments, advanced partitioning, uncommon/custom stypes & datatypes, and logic. |
| `.dea` | Decoding & Encoding Algorithm | Rules instructing how Manual encodes/decodes documents. |

---

## Manual Schemes (`.msh`)

Schemes declare the building blocks that `.sma` and `.cma` files rely on. The core scheme (`common.msh`) defines:

- **`file:`** — Optional metadata header (currently skipped by the prototype `scheme.py` reader).
- **`set:`** — Sentence type (*stype*) declarations mapping a name to a structural template.
- **`dat:`** — Datatype declarations mapping enum aliases, a short identifier, a host language target type, and accepted stypes.

### Comments & Delimiters

- Single-line comments start with `//` and run to the end of the line (supported in `.sma`, `.cma`, and `.msh`).
- Core delimiters: `,` (next), `:` (contains), `;` (ends), `{` / `}` (container start/end).
- Field directives inside `set:` declarations:
  - `&<FIELD>` — Explicitly include a core field (`&OB`, `&VL`, `&ID`) or reference an stype (e.g., `&entry`).
  - `!<FIELD>` — Explicitly exclude a core field (`!OB`, `!VL`, `!ID`).

### Core Stypes (`common.msh`)

| Stype | Definition | Example Form |
| --- | --- | --- |
| `constant` | `{!OB, &VL}` | `<value>;` |
| `sur` | `{!OB, &ID, &constant}` | `<identifier>, <value>;` |
| `item` | `{&constant}` | `<object>, <value>;` |
| `entry` | `{sur}` | `<object>, <identifier>, <value>;` |
| `auto` | `{{&entry, ...}}` | `<object>: <object>, <identifier>, <value>, ...;` |
| `shelf` | `{&ID, {&entry, ...}}` | `<object>, <identifier>: <object>, <identifier>, <value>, ...;` |
| `scope` | `{&ID, {&item, ...}}` | `<object>, <identifier>: <object>, <value>, ...;` |

### Core Datatypes (`common.msh`)

| Identifier | Enum Aliases | Python Target | Accepted Stypes |
| --- | --- | --- | --- |
| `any` | `ANY` | `object` | `auto`, `entry` |
| `str` | `STRING` | `str` | `auto`, `entry`, `item` |
| `int` | `INTEGER` | `int` | `auto`, `entry` |
| `boo` | `BOOLEAN` | `bool` | `auto`, `entry` |
| `rec` | `RECORD`, `DICTIONARY` | `dict` | `auto`, `shelf` |
| `arr` | `ARRAY`, `LIST` | `list` | `auto`, `scope` |

---

## Simple Manuals (`.sma`)

Examples are located in [samples/manuals/simple/](../samples/manuals/simple/).

### Basic Entries

```text
str, firstMessage, "Hello world!";
int, favoriteNumber, 42;
boo, isHappy, True;
```

### Containers (`shelf`, `scope`, `auto`)

```text
rec[int], ageGroups:
    children, 13,
    teen, 16,
    adult, 17
;

any:
    message, "Hello world!",
    age, 25,
    isHappy, true
;
```

---

## Concepts & Visual Diagrams

Conceptual diagrams and introductory pages are stored in:

- `docs/concepts/manuals/diagrams/` — Stype diagrams (`auto`, `constant`, `entry`, `item`, `mold`, `scope`, `shelf`, `sur`, `tree`)
- `docs/concepts/manuals/intro_to_simple_manuals_i/` — Intro to Simple Manuals I (Pages I & II)
