"""Run offline regressions in isolated processes. No live sync."""

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TESTS = [
    "architecture",
    "upgrade",
    "sync",
    "p11",
    "dashboard",
    "kit",
    "flows",
    "tasks",
    "review",
    "health",
    "projects",
    "archive",
    "reader",
    "backup",
    "journey",
    "core",
]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mcp", action="store_true")
    parser.add_argument(
        "--coverage",
        action="store_true",
        help="Append isolated test coverage to the local coverage report",
    )
    parser.add_argument("--browser", choices=["chrome", "msedge"])
    args = parser.parse_args()
    tests = TESTS + (["mcp"] if args.mcp else []) + (["browser"] if args.browser else [])
    failed = []
    for test in tests:
        script = "verify.py" if test == "core" else f"verify_{test}.py"
        print(f"\n--- {script} ---", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(
                os.environ,
                WORKKIT_HOME=tmp,
                CODEX_HOME=str(Path(tmp) / "codex"),
                NO_PROXY="localhost,127.0.0.1",
                no_proxy="localhost,127.0.0.1",
                PYTHONUTF8="1",
                WORKKIT_BROWSER=args.browser or "msedge",
            )
            cmd = [sys.executable, "-B", "-m", "tests." + script.removesuffix(".py")] + (
                ["smoke"] if test == "browser" else []
            )
            if args.coverage:
                env["COVERAGE_FILE"] = str(ROOT / ".coverage")
                cmd[2:2] = ["-m", "coverage", "run", "--append"]
            try:
                if subprocess.run(cmd, cwd=ROOT, env=env, timeout=180).returncode:
                    failed.append(test)
            except subprocess.TimeoutExpired:
                failed.append(test)
    print(f"{len(tests) - len(failed)}/{len(tests)} passed", failed)
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
