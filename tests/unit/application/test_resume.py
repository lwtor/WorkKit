from workkit_app.application import flows, sessions


def test_resume(db, workspace):
    def ask(text, i):
        return (
            sessions.handle(
                db,
                dict(
                    session_id="demo",
                    cwd=str(workspace),
                    hook_event_name="UserPromptSubmit",
                    turn_id=str(i),
                    prompt=text,
                ),
            )
            .get("hookSpecificOutput", {})
            .get("additionalContext", "")
        )

    ask("新建任务：周报", 1)
    ask("进度：已经整理", 2)
    ask("新建任务：日报", 3)
    assert "已经整理" in ask("继续周报任务", 4)
    assert "日报" in ask("帮我列出最近还没有完成的工作", 5)
    flows.setup(db)
    key = flows.start(db, dict(name="发布检查", steps=["隐藏步骤"]))["id"]
    flows.advance(db, key, 0, "fail", "隐藏原因")
    result = ask("恢复上次失败的发布检查流程", 6)
    assert key in result and "隐藏" not in result
    assert flows.show(db, key)["revision"] == 1
    yesterday = flows.start(db, dict(name="发布检查", steps=["old"]))["id"]
    db.execute(
        "update runs set updated=cast(strftime('%s','now','localtime','start of day','-12 hours','utc') as integer) where id=?",
        (yesterday,),
    )
    db.commit()
    result = ask("继续昨天的发布检查流程", 7)
    assert yesterday in result and key not in result
    result = ask("继续今天的发布检查流程", 8)
    assert yesterday not in result and key in result


def test_dated_resume_respects_directory_and_binding(db, workspace):
    from datetime import date, datetime, time, timedelta

    def ask(text):
        return str(
            sessions.handle(
                db,
                dict(
                    session_id="demo",
                    cwd=str(workspace),
                    hook_event_name="UserPromptSubmit",
                    prompt=text,
                ),
            )
        )

    stamp = int(datetime.combine(date.today() - timedelta(days=1), time(12)).timestamp()) * 10**9
    for name in ("周报", "核账"):
        ask("新建任务：" + name)
        ask("下一步：处理" + name)
    db.execute("update task_state set updated=?", (stamp,))
    db.commit()
    ask("新建任务：本日事项")
    result = ask("继续昨天的工作")
    assert (
        "周报" in result and "核账" in result and "本日事项" not in result and "处理" not in result
    )
    assert "本日事项" in ask("继续上次任务")
    db.execute(
        "update task_state set archived=1 where task in (select task from task_info where title='核账')"
    )
    db.commit()
    assert "处理周报" in ask("帮我继续昨天的任务")
    assert "没有最后更新" in ask("继续前天的工作")
