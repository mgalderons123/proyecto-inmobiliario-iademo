#!/usr/bin/env python3
"""Run pytest without reusing results from an incomplete environment fingerprint."""

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--force", action="store_true", help="Run verification (retained for compatibility; results are never reused)")
    parser.add_argument("pytest_args", nargs=argparse.REMAINDER)
    args = parser.parse_args()

    pytest_args = args.pytest_args
    if pytest_args[:1] == ["--"]:
        pytest_args = pytest_args[1:]
    pytest = ROOT / ".venv" / "bin" / "pytest"
    command = [str(pytest if pytest.exists() else Path(sys.executable)), *pytest_args]
    if not pytest.exists():
        command[1:1] = ["-m", "pytest"]

    # Settings and external services cannot be fingerprinted reliably without
    # persisting sensitive configuration. Always run the requested tests.
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
