"""Read a single Codex hook event from stdin."""

import json
import sys
from contextlib import closing

from workkit_app.application import sessions


def main():
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")
    try:
        with closing(sessions.open_db()) as db:
            print(json.dumps(sessions.handle(db, json.load(sys.stdin))))
    except Exception as exc:
        print("WorkKit: " + type(exc).__name__, file=sys.stderr)
        print("{}")
