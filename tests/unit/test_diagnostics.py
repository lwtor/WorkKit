from workkit_app.diagnostics import RevisionConflict, report


def test_metadata_only(caplog):
    report("worker", RevisionConflict("SECRET body /private/path"))
    assert "conflict" in caplog.text
    assert "SECRET" not in caplog.text and "/private" not in caplog.text
    assert caplog.records[-1].exc_info is None
