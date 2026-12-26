"""Stable base for both a checkout and an installed runtime."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "workkit_app" / "web"
DATA = ROOT / "workkit_app" / "data"
