from contextlib import closing

import pytest

from workkit_app.application import flows
from workkit_app.infrastructure.database import connect


def test_two_readers_cannot_advance_same_step(db, workspace):
    flows.setup(db)
    run = flows.start(db, {"name": "demo", "steps": ["one", "two"]})
    key = run["id"]
    with closing(connect(workspace)) as other:
        stale = flows.show(other, key)["revision"]
        flows.advance(db, key, stale, "done", "result")
        with pytest.raises(ValueError, match="Stale"):
            flows.advance(other, key, stale, "done", "duplicate")
        saved = flows.show(other, key)
        assert saved["revision"] == 1
        assert [e["note"] for e in saved["history"]] == ["result"]
