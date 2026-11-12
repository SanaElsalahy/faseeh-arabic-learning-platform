"""CLI entry point for the benchmark suite (see :mod:`app.evaluation.runner`)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.config import PROJECT_ROOT
from app.evaluation.runner import run, save, to_markdown


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Faseeh evaluation and benchmark suite.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--offline", action="store_true", help="deterministic checks only (default)")
    mode.add_argument("--live", action="store_true", help="also run Gemini and Whisper checks")
    parser.add_argument("--per-level", type=int, default=4, help="keyed activities per skill and level")
    parser.add_argument("--json", type=Path, default=None, help="write the JSON report here")
    parser.add_argument("--markdown", type=Path, default=None, help="write the Markdown report here")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    report = run("live" if args.live else "offline", per_level=args.per_level)
    default_dir = PROJECT_ROOT / "docs" / "reports"
    save(report, args.json or default_dir / f"benchmark_{report.mode}.json",
         args.markdown or default_dir / f"benchmark_{report.mode}.md")
    if not args.quiet:
        print(to_markdown(report))
    return 1 if report.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
