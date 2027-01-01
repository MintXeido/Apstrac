# Apstrac Extension Pack (`apstrac-ext`)

**Authors:** DMI Clover Lab Group, Danny (MintXeido)

Bundled language support, diagnostics, semantic highlighting, autocomplete, snippets, icons, and conversion commands for Apstrac services. Currently supports **Manual**:

- `.sma` — Simple Manual (`manual-sma`)
- `.cma` — Complex Manual (`manual-cma`)
- `.msh` — Manual Scheme (`manual-msh`)
- `.dea` — Manual DEA (`manual-dea`)

## Features

- **Theme-friendly coloring:** `configurationDefaults` scopes all `*.manual` colors so you can keep your preferred VS Code theme for Python, JS, Markdown, etc. (Optional **Apstrac Dark** theme is also included.)
- **Semantic tokens (`extension.js`):** Context-aware coloring for ranged arrays (`2~str[2]` vs `3~boo`), `box`/`mold` row-partitioned matrices (`[str::int::boo]`), typed containers (`arr[str]`, `rec[str]`, `str:`), and discovered custom datatypes.
- **Workspace `.msh` scanning:** Automatically watches `**/*.msh` (and follows `use:` directives) to validate custom datatype fields, bounds (e.g., `rgb` `[0, 255]`), arity, and opt-in / `locked` partitions.
- **Live syntax & logic diagnostics:** Quotes, brackets, `;` terminators, unknown datatypes/sections, missing identifiers, strict `int`/`boo`/`flo`/`dob`/`chr`/`uni`/`hex` checks, duplicate keys when `overflowing, false;`, duplicate container sizes, missing `use:`/`link:` files, and optimization hints.
- **Autocomplete & snippets:** Core + uncommon (`flo`, `dob`, `chr`, `uni`, `emp`, `hex`, `box`) + custom workspace datatypes, range operators, booleans (`true`, `false`, `yes`, `no`, `y`, `n`, `t`, `f`, `1`, `0`), `.msh` v2 properties, and `.dea` v2 options.
- **Conversion commands** (Command Palette):
  - `Apstrac: Convert .sma to JSON`
  - `Apstrac: Convert .sma/.cma to CSV`
  - `Apstrac: Convert .sma to .cma`
  - `Apstrac: Convert .cma to .sma`
- **File icons:** Applies `icons/manual.png` to `.sma`, `.cma`, `.msh`, and `.dea`.

## Configuration (`settings.json`)

- `apstrac.manual.diagnostics` (default: `true`)
- `apstrac.manual.optimizationLevel`: `"preserve"` | `"balanced"` (default) | `"aggressive"`
- `apstrac.manual.literalizationLevel`: `"explicit"` | `"partitioned"` | `"auto"` (default)

## Try It Locally

```bash
ln -s "$(pwd)/extensions/apstrac-ext" ~/.vscode/extensions/apstrac-ext
```
Then reload VS Code (`Developer: Reload Window`).
