"""Benchmark script for decoding and encoding tests/manual/1mtestSimple.sma.

Reports wall time, CPU time/utilization, Python heap allocations (tracemalloc),
and process peak RSS (resource.getrusage) using only the Python standard library.

Run directly (intentionally not named test_*.py so unittest discovery stays fast):
    python3 tests/manual/bench_1m.py
    python3 tests/manual/bench_1m.py --limit 100000
    python3 tests/manual/bench_1m.py --no-mem   # raw speed without tracemalloc overhead
"""

from __future__ import annotations

import argparse
import resource
import sys
import tempfile
import time
import tracemalloc
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

REPO_ROOT = Path(__file__).resolve().parents[2]
SNAKE_SRC = REPO_ROOT / "foundation" / "flavors" / "snake" / "src"
if str(SNAKE_SRC) not in sys.path:
    sys.path.insert(0, str(SNAKE_SRC))

from manual import ManualScheme, interpret_sma  # noqa: E402
from manual.parsing.interpreter import _lex_sma  # noqa: E402

DEFAULT_FILE = Path(__file__).resolve().parent / "1mtestSimple.sma"
T = TypeVar("T")


def _peak_rss_mb() -> float:
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    # macOS reports bytes; Linux reports kilobytes.
    if sys.platform == "darwin":
        return rss / (1024 * 1024)
    return rss / 1024


def _measure(
    label: str,
    fn: Callable[[], T],
    *,
    track_mem: bool,
    detail: Callable[[T, float], str] | None = None,
) -> tuple[T, float, float]:
    if track_mem:
        tracemalloc.reset_peak()
        mem_before, _ = tracemalloc.get_traced_memory()
    cpu0 = time.process_time()
    wall0 = time.perf_counter()

    result = fn()

    wall = time.perf_counter() - wall0
    cpu = time.process_time() - cpu0
    cpu_pct = (cpu / wall * 100.0) if wall > 0 else 0.0

    extra = f" | {detail(result, wall)}" if detail is not None else ""
    if track_mem:
        mem_after, mem_peak = tracemalloc.get_traced_memory()
        delta_mb = (mem_after - mem_before) / (1024 * 1024)
        peak_mb = mem_peak / (1024 * 1024)
        mem_str = f" | heap {delta_mb:+.1f} MB (peak {peak_mb:.1f} MB)"
    else:
        mem_str = ""

    print(
        f"{label:<20} {wall:>6.3f}s | cpu {cpu:>6.3f}s ({cpu_pct:>5.1f}%)"
        f"{mem_str}{extra}"
    )
    return result, wall, cpu


def _encode_sma(data: dict[str, object]) -> str:
    """Simple reference .sma encoder (ManualDEA.encode is not implemented yet)."""
    lines: list[str] = []
    for key, val in data.items():
        if isinstance(val, bool):
            lines.append(f"boo, {key}, {'true' if val else 'false'};")
        elif isinstance(val, int):
            lines.append(f"int, {key}, {val};")
        elif isinstance(val, float):
            lines.append(f"any, {key}, {val};")
        else:
            escaped = str(val).replace("\\", "\\\\").replace('"', '\\"')
            lines.append(f'str, {key}, "{escaped}";')
    return "\n".join(lines) + "\n"


def _load_source(path: Path, limit: int | None) -> tuple[str, int]:
    if limit is None:
        text = path.read_text(encoding="utf-8")
        return text, text.count("\n")
    lines: list[str] = []
    with path.open("r", encoding="utf-8") as fh:
        for idx, line in enumerate(fh):
            if idx >= limit:
                break
            lines.append(line)
    return "".join(lines), len(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description="Benchmark Manual decode/encode speed, CPU, and RAM.")
    parser.add_argument(
        "--file",
        type=Path,
        default=DEFAULT_FILE,
        help="Path to the .sma file to benchmark.",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Optional max number of lines to benchmark.",
    )
    parser.add_argument(
        "--skip-legacy-tokenize",
        action="store_true",
        help="Skip benchmarking ManualScheme.prepare/tokenize.",
    )
    parser.add_argument(
        "--no-mem",
        action="store_true",
        help="Disable tracemalloc heap tracking to measure raw wall-clock speed.",
    )
    args = parser.parse_args()

    if not args.file.is_file():
        raise SystemExit(f"Benchmark file not found: {args.file}")

    track_mem = not args.no_mem
    if track_mem:
        tracemalloc.start()

    print(f"File: {args.file}")
    if track_mem:
        print("Memory tracking: tracemalloc enabled (use --no-mem for raw timing)")

    (source, line_count), t_read, cpu_read = _measure(
        "Read file",
        lambda: _load_source(args.file, args.limit),
        track_mem=track_mem,
        detail=lambda res, _: f"{res[1]:,} lines ({len(res[0].encode('utf-8')) / (1024 * 1024):.2f} MB)",
    )
    size_mb = len(source.encode("utf-8")) / (1024 * 1024)

    tokens, _, _ = _measure(
        "Lex (_lex_sma)",
        lambda: _lex_sma(source),
        track_mem=track_mem,
        detail=lambda toks, w: f"{len(toks):,} tokens, {line_count / w:,.0f} lines/s",
    )
    del tokens

    data, t_decode, cpu_decode = _measure(
        "Decode (interpret)",
        lambda: interpret_sma(source),
        track_mem=track_mem,
        detail=lambda d, w: f"{len(d):,} entries, {line_count / w:,.0f} lines/s, {size_mb / w:.2f} MB/s",
    )

    if not args.skip_legacy_tokenize:
        dummy = type("BenchManual", (), {"__data__": source, "__state__": 1, "__mpid__": "BENCH"})()
        _measure(
            "Legacy prepare()",
            lambda: ManualScheme.prepare(dummy),
            track_mem=track_mem,
            detail=lambda _, w: f"{line_count / w:,.0f} lines/s",
        )
        _measure(
            "Legacy tokenize()",
            lambda: ManualScheme.tokenize(dummy),
            track_mem=track_mem,
            detail=lambda _, w: f"{line_count / w:,.0f} lines/s",
        )
        del dummy

    encoded, t_encode, cpu_encode = _measure(
        "Encode (reference)",
        lambda: _encode_sma(data),
        track_mem=track_mem,
        detail=lambda s, w: (
            f"{len(s.encode('utf-8')) / (1024 * 1024):.2f} MB, "
            f"{line_count / w:,.0f} lines/s"
        ),
    )

    def _write_temp() -> int:
        with tempfile.NamedTemporaryFile("w", suffix=".sma", encoding="utf-8", delete=True) as tmp:
            count = tmp.write(encoded)
            tmp.flush()
            return count

    _, t_write, cpu_write = _measure(
        "Write temp .sma",
        _write_temp,
        track_mem=track_mem,
    )

    if track_mem:
        current_mb, _ = tracemalloc.get_traced_memory()
        tracemalloc.stop()
    else:
        current_mb = 0.0

    total_wall = t_read + t_decode + t_encode + t_write
    total_cpu = cpu_read + cpu_decode + cpu_encode + cpu_write
    total_cpu_pct = (total_cpu / total_wall * 100.0) if total_wall > 0 else 0.0

    print("-" * 92)
    print(
        f"Total (R+D+E+W):     {total_wall:>6.3f}s | cpu {total_cpu:>6.3f}s ({total_cpu_pct:>5.1f}%)"
        f" | peak RSS {_peak_rss_mb():.1f} MB"
        + (f" | live heap {current_mb / (1024 * 1024):.1f} MB" if track_mem else "")
    )


if __name__ == "__main__":
    main()
