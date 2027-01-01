"""Shared path resolution for Apstrac Snake Manuals tests."""

from __future__ import annotations

import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAKE_SRC = REPO_ROOT / "foundation" / "flavors" / "snake" / "src"
SNAKE_MANUAL_SRC = SNAKE_SRC / "manual"
HANDOFF_MANUAL_SRC = Path("/Users/mintxeido/Downloads/manuals-py-handoff/src")


def resolve_manuals_src() -> Path:
    """Return the Manuals source directory to test.

    Priority:
    1. MANUALS_SRC environment variable
    2. foundation/flavors/snake/src/manual (migrated package)
    3. /Users/mintxeido/Downloads/manuals-py-handoff/src
    """
    override = os.environ.get("MANUALS_SRC")
    if override:
        return Path(override).expanduser().resolve()
    if SNAKE_MANUAL_SRC.is_dir() and any(SNAKE_MANUAL_SRC.glob("*.py")):
        return SNAKE_MANUAL_SRC
    return HANDOFF_MANUAL_SRC


MANUALS_SRC = resolve_manuals_src()
IS_PACKAGE = MANUALS_SRC.name == "manual" and (MANUALS_SRC / "__init__.py").is_file()

import_root = MANUALS_SRC.parent if IS_PACKAGE else MANUALS_SRC
if str(import_root) not in sys.path:
    sys.path.insert(0, str(import_root))
