"""Keep fixtures out of the user's installed workspace."""

from contextlib import closing

import pytest

from workkit_app.infrastructure.database import connect


@pytest.fixture(autouse=True)
def workspace(tmp_path, monkeypatch):
    monkeypatch.setenv("WORKKIT_HOME", str(tmp_path))
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "codex"))
    from workkit_app.application import sessions

    monkeypatch.setattr(sessions, "HOME", tmp_path)
    return tmp_path


@pytest.fixture
def db(workspace):
    with closing(connect(workspace)) as connection:
        yield connection
