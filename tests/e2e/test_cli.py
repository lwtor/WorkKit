import subprocess
import sys

from workkit_app import VERSION
from workkit_app.paths import ROOT


def test_cli_without_site_packages(workspace):
    result = subprocess.run(
        [sys.executable, "-I", "-S", "-B", str(ROOT / "kit.py"), "--version"],
        cwd=workspace,
        capture_output=True,
        check=True,
    )
    assert result.stdout.strip() == f"WorkKit {VERSION}".encode()
    assert not (workspace / "state.sqlite").exists()
