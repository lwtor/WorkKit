from workkit_app.application.tasks import resolve, task_choices


def test_binding_rollback_and_paging(db):
    with db:
        for i in range(6):
            task, _ = resolve(db, "project", str(i), f"新建任务：任务{i}", True)
    assert task
    assert "任务" in task_choices(db, "project", page=2)
    assert resolve(db, "other", "x", "恢复任务 " + task, False)[0] is None
    resolve(db, "project", "5", "归档任务 " + task[:12], False)
    db.rollback()
    assert resolve(db, "project", "5", "继续上次任务", False) == (task, None)
