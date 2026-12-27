import pytest

from workkit_app.application import projects
from workkit_app.diagnostics import ValidationError


def test_labels_do_not_change_scope(db, workspace):
    db.executemany("insert into projects values(?,?)", [("root", "one"), ("other", "two")])
    db.commit()
    req = dict(scope="one", label="工作台", previous="")
    projects.set_label(db, workspace, req)
    assert (
        dict(scope="one", name="工作台", custom="工作台")
        in projects.workspace_index(db, workspace)[1]
    )
    assert db.execute("select alias from projects where scope='one'").fetchone() == ("root",)
    with pytest.raises(ValidationError):
        projects.set_label(db, workspace, req)
    for bad in ("other", "全局", "a\nb", "密码", "a" * 41):
        with pytest.raises(ValidationError):
            projects.set_label(db, workspace, req | dict(label=bad, previous="工作台"))
    projects.set_label(db, workspace, req | dict(label="", previous="工作台"))
    assert dict(scope="one", name="root") in projects.workspace_index(db, workspace)[1]
