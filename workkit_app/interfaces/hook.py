"""Read a single Codex hook event from stdin."""

import json
import sys
from contextlib import closing

from workkit_app.application import sessions
from workkit_app.diagnostics import report


def main():
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")
    try:
        with closing(sessions.open_db()) as db:
            from workkit_app.application import chapter_refresh

            if len(sys.argv) == 5 and sys.argv[1] == "--chapters":
                chapter_refresh.run(db, sys.argv[2], sys.argv[3], json.loads(sys.argv[4]))
                return
            event = json.load(sys.stdin)
            event.pop("_audit_key", None)
            event.pop("_reader_updated", None)
            event.pop("_changed_sources", None)
            response = sessions.handle(db, event)
            if (
                event.get("hook_event_name") == "Stop"
                and event.get("_reader_updated")
                and event.get("cwd")
                and event.get("session_id")
            ):
                scope = sessions.project_scope(db, event["cwd"])
                if scope == sessions.session_scope(db, event["cwd"], event["session_id"]):
                    chapter_refresh.launch(
                        db,
                        scope,
                        event["cwd"],
                        event.get("last_assistant_message") or "",
                        event.get("_changed_sources", []),
                        audit_key=event.get("_audit_key", ""),
                    )
            print(json.dumps(response))
    except Exception as exc:
        report("hook", exc)
        print("{}")
