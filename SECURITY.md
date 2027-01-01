# Security Policy

## Supported Versions

Apstrac is currently in active early development. Security fixes are applied to the latest commit on `main` and the current minor versions below:

| Component | Version | Supported |
| --- | --- | --- |
| Apstrac Snake — Manual | `0.1.x` (`0.1.000026`) | :white_check_mark: |
| Apstrac Extension Pack (`apstrac-ext`) | `0.1.x` (`0.1.0`) | :white_check_mark: |
| Earlier handoff prototypes | `< 0.1` | :x: |

## Reporting a Vulnerability

Please **do not** report security vulnerabilities through public GitHub issues.

Instead, report them privately using GitHub Security Advisories:
- **Private report:** https://github.com/MintXeido/Apstrac/security/advisories/new

When reporting, please include:
1. A clear description of the vulnerability and potential impact.
2. The affected flavor, service (e.g., `manual`, `apstrac-ext`), and version/commit.
3. Steps or a minimal sample file (`.sma`, `.cma`, `.msh`, `.dea`) to reproduce the issue.

### Response Process

- **Acknowledgment:** Within 72 hours of receiving the report.
- **Triage & Update:** Within 7 days, confirming whether the issue is accepted or declined.
- **Resolution:** Fixes are developed on a private branch, verified with the test suite (`python3 -m unittest discover -s tests/manual -v`), and released with coordinated disclosure credit if desired.

## Security Considerations for Current Components

- **Local file access in `.cma`:** The `use:` and `link:` directives in `ComplexManual` read files from the local filesystem. Do not pass untrusted `.cma` payloads from external networks directly into `ComplexManual` without sandboxing or stripping file directives.
- **Dynamic host creation:** Keep `missing_host="strict"` (the default) when parsing untrusted `.msh` schemes; only enable `missing_host="create"` for trusted local schemes.
- **Zero third-party runtime dependencies:** Apstrac Snake's `manual` package currently uses only the Python standard library.

## Maintainers

- **DMI Clover Lab Group**
- **Danny (MintXeido)**
