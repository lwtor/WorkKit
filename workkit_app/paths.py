"""Stable base for both a checkout and an installed runtime."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "workkit_app" / "web"
DATA = ROOT / "workkit_app" / "data"


def workspace_home() -> Path:
    """Resolve on demand so isolated tools can override the workspace."""
    return Path(os.environ.get("WORKKIT_HOME", Path.home() / ".workkit"))


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))


def dashboard_port() -> int:
    port = int(os.environ.get("WORKKIT_PORT", "18321"))
    if not 0 <= port <= 65535:
        raise ValueError("WORKKIT_PORT must be between 0 and 65535")
    return port
