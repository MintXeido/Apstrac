# Manuals (`manuals-py-handoff`) Code Audit

Audit of `/Users/mintxeido/Downloads/manuals-py-handoff/src/` against Python 3.14.7 and the `.msh` / `.sma` sample files.

## Summary

- **`scheme.py`** is in good shape: clean, zero-dependency, well-structured, and parses `common.msh` accurately (7 stypes, 6 datatypes, 8 enum aliases).
- **`enums.py` is clean** and minimal; **`warnings.py`** is minimal but **shadows Python's standard-library `warnings` module** when `src/` is imported directly on `sys.path` (discovered during test execution).
- **`manual.py`, `simple.py`, `__init__.py`, `errors.py`, and `dea/idea.py`** contain concrete bugs that block tokenization, package importing, registry lookups, and logging.
- **`interpreter.py`, `schemes/uncommon.msh`, and `schemes/custom.msh`** are empty placeholders.

---

## Findings by File

### `manual.py` — High Severity

1. **`ManualScheme.tokenize()` crashes on every call (`IndexError`)**
   - `result` is initialized to `[]`, but lines 397–398 execute `result[index].pop(1)` and `result[index].append(fields)` without ever populating `result`.
   - Trailing tokens without a terminating delimiter are never flushed to `fields` after the inner loop.
   - `if '' in fields: fields.remove('')` removes only the *first* empty string.
   - Quote tracking toggles `expressionBegan` on *any* single or double quote regardless of which quote opened the string, lacks `\` escape handling, and does not error on unterminated quotes.
   - Line 365 accesses `ManualObject.mpid` while `prepare()` and the end of `tokenize()` access `ManualObject.__mpid__`.
   - If `content` is passed as a `str`, `content = content.splitlines()` produces strings, so `str(line[1])` reads only the second character of each line.

2. **`ManualDataType` / `ManualStype` registry methods drop enum aliases**
   - `commons()`, `uncommons()`, and `customs()` return `TYPEDATA[1]` instead of `TYPEDATA`, stripping the alias tuple (`TYPEDATA[0]`).
   - `ManualDataType.include()` has `if isinstance(identifyAs, str): identifyAs = ( identifyAs )` — missing trailing comma, so it iterates character-by-character over a string.
   - `ManualDataType.identifierExists()` checks `if identifier in TYPE[1]:` where `TYPE[1]` is the `ManualValueTypeKey` string (substring match causes false positives) and leaves a debug `print(TYPE)` call inside the loop.

3. **`ManualLogs.latestLog` is broken**
   - Uses `@property` on the class rather than a `@classmethod` (or metaclass property), so `ManualLogs.latestLog` evaluates to a `property` descriptor object.
   - Indexes `cls.__data__[...][2]`, but each entry is a 2-tuple `((date, time), message)`.

4. **`ManualScheme.delimiters` uses `@property` on the class**
   - Accessing `ManualScheme.delimiters` returns a `property` object instead of the delimiter string.

5. **`ManualScheme.isStringType()` only catches `FileNotFoundError`**
   - Multi-line literal strings, paths with null bytes, directories, or strings exceeding OS max path length can raise `OSError` / `ValueError` / `IsADirectoryError`.

6. **Circular imports at class-definition time**
   - `ManualProcess`, `ManualScheme`, and `ManualDEA` run `from simple import SimpleManual` and `from complex import ComplexManual` inside the class body.
   - When `manual` is imported as a package or before `simple`, Python hits circular-import or `ModuleNotFoundError` failures.

### `__init__.py` — High Severity

- Uses bare imports (`from simple import SimpleManual`, `from manual import *`, `from scheme import *`) instead of package-relative imports.
- Hardcodes `'src/schemes/common.msh'` (and uncommon/custom) relative to the current working directory instead of `Path(__file__).resolve().parent`.
- Prints `coreSchemes['common'].datatypes['rec'].stypes` during module import.

### `dea/idea.py` — Medium Severity

- Line 13 imports `ManualSyntax` from `manual`, which does not exist (`ManualScheme` is the class name in `manual.py`).

### `errors.py` — Medium Severity

- `eccAuto()` increments `'A'`–`'Z'` and after 26 total exceptions across the entire process prints `"ecAuto limit reached!"` and reuses `'Z'`.
- Class name typos: `ManualParitionError` (should be `ManualPartitionError`) and `ManualUknownError` (should be `ManualUnknownError`).
- `ManualCoreError` and `ManualObjectError` copy-paste the default message `'A sentence error occurred.'`.

### `simple.py` & `complex.py` — Low/Medium Severity

- `SimpleManual` and `ComplexManual` define mutable class attributes (`__data__ = {}`), which should be initialized per instance in `__init__`.
- `SimpleManual.__init__` leaves `ManualScheme.interpret(self)` commented out (expected until `interpreter.py` is implemented).
- `SimpleManual.__init__` imports `random.Random` without using it.

### `scheme.py` — Low Severity / Notes

- Already parses `common.msh`, handles `//` comments, quoted strings with backslash escapes, forward references in `set:`, `&`/`!` field directives (`OB`, `VL`, `ID`), and `dat:` alias/stype validation.
- Skips `file:` metadata sections via `self._sequence(";")` (documented as deferred).
- Empty files (`uncommon.msh`, `custom.msh`) parse to an empty `SchemeRegistry`.
- `ManualToken` in `scheme.py` is clean and directly reusable for `.sma`/`.cma` tokenization.

---

## Unimplemented Stubs

- `interpreter.py` (empty)
- `schemes/uncommon.msh` (empty)
- `schemes/custom.msh` (empty)
- `ManualDataType.isType()`
- `ManualStype.isStype()`, `ManualStype.include()`
- `ManualProcess.terminate()`
- `ManualScheme.isDelimiter()`, `ManualScheme.isPartition()`, `ManualScheme.isRange()`, `ManualScheme.interpret()`, `ManualScheme.include()`
- `ManualDEA.decode()`, `ManualDEA.encode()`, `ManualDEA.configure()`, `ManualDEA.include()`

---

## Recommended Fix Order & Status

1. [x] Migrate `manuals-py-handoff/src/` into `foundation/flavors/snake/src/manual/` with relative imports and `Path(__file__).parent` scheme loading (no import-time prints).
2. [x] Fix `ManualScheme.tokenize()` (populates `result`, matches quote pairs, handles escapes, flushes trailing tokens, errors on unterminated quotes).
3. [x] Fix `ManualScheme.isStringType()` to handle `OSError`, `ValueError`, null bytes, and multiline literals safely.
4. [x] Fix `ManualDataType` / `ManualStype` storage & exact alias lookup (still ready to wire `scheme.SchemeRegistry` into them as `interpreter.py` is built).
5. [x] Fix `ManualLogs.latestLog`, `ManualScheme.delimiters`, `errors.py` typos/messages/`eccAuto()`, and `dea/idea.py` import.
6. [x] Implement `interpreter.py` against the `common.msh` stypes (`constant`, `sur`, `item`, `entry`, `auto`, `shelf`, `scope`).
   - Next: `file:` metadata parsing, `uncommon.msh` types (`box`/`mold`, `roo`/`tree`), `ComplexManual`, and `ManualDEA`.
