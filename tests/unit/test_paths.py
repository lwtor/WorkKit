import pytest

from workkit_app.paths import codex_home, dashboard_port, workspace_home


def test_paths(workspace, monkeypatch):
    assert workspace_home() == workspace
    assert codex_home() == workspace / "codex"
    monkeypatch.setenv("WORKKIT_PORT", "0")
    assert dashboard_port() == 0
    monkeypatch.setenv("WORKKIT_PORT", "65536")
    with pytest.raises(ValueError):
        dashboard_port()
