import json
import os
import sys
import tempfile
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".browser-test"))
from playwright.sync_api import sync_playwright


def check(port, smoke=False):
    base = f"http://127.0.0.1:{port}"
    with sync_playwright() as p:
        browser = p.chromium.launch(channel=os.getenv("WORKKIT_BROWSER", "msedge"), headless=True)
        page = browser.new_page(viewport={"width": 1400, "height": 930})
        page.set_default_timeout(8000)
        errors = []
        page.on("pageerror", lambda err: errors.append(str(err)))
        page.goto(base)
        page.wait_for_selector("#content h1")

        def click(action):
            if action in ("go:home", "go:projects"):
                page.locator(".wordmark").click()
                page.locator(".picker").wait_for()
                return
            if action == "newmem":
                click("go:memory")
            if action.startswith("go:") or action == "prompts":
                if not page.locator("#options").is_visible():
                    page.click("#menu")
                page.click('#options [data-a="go:manage"]')
                page.wait_for_selector(".directory")
                if action == "go:manage":
                    return
            if action.startswith("filter:") and page.locator("#listFilter").count():
                page.select_option("#listFilter", label=action.split(":")[1])
                return
            target = page.locator('[data-a="' + action + '"]').first
            section = target.locator("xpath=ancestor::details[not(@open)]")
            if section.count():
                section.locator("summary").first.click()
            target.click()

        def ok():
            page.locator("#modal [data-a=ok]").click()
            page.wait_for_selector("#modal", state="hidden")

        if not smoke:
            page.wait_for_timeout(1500)
            page.screenshot(path=".pw/home.png")
        for route in (
            "projects",
            "manage",
            "tasks",
            "flows",
            "memory",
            "assets",
            "skills",
            "devices",
            "sync",
            "updates",
            "tokens",
            "projects",
        ):
            click("go:" + route)
            page.wait_for_function("r=>location.hash=='#'+r", arg=route)
            page.wait_for_timeout(130)
            assert page.evaluate("document.body.scrollWidth<=innerWidth"), route
        if smoke:
            # Let the second refresh finish before the first response reaches the UI.
            assert page.evaluate("""async () => {
              const send = window.fetch.bind(window);
              let release, ready;
              const pending = new Promise(resolve => ready=resolve);
              window.fetch = async (url, options) => {
                if (JSON.parse(options.body).op !== 'project-index') return send(url, options);
                window.fetch = send;
                const previous=await (await send(url,options)).json();
                previous.alias='obsolete-state-fixture';
                ready();
                await new Promise(resolve => release=resolve);
                return new Response(JSON.stringify(previous));
              };
              const first=refresh();
              await pending;
              await refresh();
              release();
              await first;
              return data.alias !== 'obsolete-state-fixture';
            }""")
            page.emulate_media(color_scheme="dark")
            page.wait_for_selector('html[data-theme="dark"]')
            page.click("#menu")
            page.select_option("#theme", "light")
            page.reload()
            page.wait_for_selector("#content h1")
            assert page.locator("html").get_attribute("data-theme") == "light"
            page.click("#menu")
            page.select_option("#theme", "system")
            page.emulate_media(color_scheme="light")
            page.wait_for_selector('html[data-theme="light"]')
            click("go:manage")
            page.keyboard.press("Control+k")
            page.fill("#findText", "演示任务")
            page.locator("#matches .match").first.wait_for()
            page.keyboard.press("Escape")
            page.wait_for_selector("#modal", state="hidden")
            page.click("#find")
            page.fill("#findText", "演示任务")
            page.locator("#matches .match", has_text="演示任务").first.wait_for()
            page.keyboard.press("Enter")
            page.wait_for_selector("#taskCommand")
            page.keyboard.press("Escape")
            click("prompts")
            page.select_option("#promptKind", label="项目偏好")
            assert page.input_value("#promptText") == "月报默认先写业务成果"
            page.keyboard.press("Escape")
            click("go:skills")
            click("packages")
            page.get_by_text("暂未导入完整技能包").wait_for()
            page.keyboard.press("Escape")
            click("skillprompt:0")
            page.fill("#skillGoal", "核对版本说明")
            prompt = page.input_value("#skillPreview")
            assert "example" in prompt and "核对版本说明" in prompt and "fixture" not in prompt
            page.keyboard.press("Escape")
            click("skillcheck:0")
            page.locator("#modal").get_by_text("缺少元数据区", exact=False).wait_for()
            page.keyboard.press("Escape")
            click("organize:0")
            page.locator("#skillGroup").fill("文档")
            page.locator("#skillTags").fill("报告、排版、演示")
            page.locator("#favorite").check()
            ok()
            page.get_by_text("已收藏", exact=True).first.wait_for()
            click("organize:0")
            page.locator("#skillGroup").fill("changed")
            click("loguse")
            page.locator("#decision button[value=no]").click()
            assert page.input_value("#skillGroup") == "changed"
            page.locator("#skillGroup").fill("文档")
            page.keyboard.press("Escape")
            click("bulkfav")
            page.locator("#bulkList input").last.check()
            ok()
            click("filter:收藏")
            page.locator("#q").fill("排版")
            page.locator("#results .item").first.wait_for()
            assert page.locator("#results .item").count() == 1
            click("organize:0")
            click("loguse")
            page.wait_for_selector("#modal", state="hidden")
            page.locator("#q").fill("")
            click("filter:同名")
            assert page.locator("#results .item").count() == 2
            page.click("#find")
            page.fill("#findText", "排版")
            page.locator("#matches .match", has_text="example").first.wait_for()
            page.fill("#findText", "标题 左对齐")
            page.locator("#matches .match", has_text="标题 左对齐").first.click()
            page.locator("#snapshot").wait_for()
            page.keyboard.press("Escape")
            page.click("#find")
            page.fill("#findText", "历史分页")
            page.locator("#matches .match", has_text="历史分页").first.wait_for()
            page.keyboard.press("Escape")
            click("go:projects")
            page.locator(".projectLine", has_text="demo").first.click()
            page.locator(".prose").wait_for()
            assert page.url.split("#")[-1].startswith("p/")
            assert not page.locator(".pkHero,dialog#reader,#nav button").count()
            scope = page.evaluate("taskScope")
            page.reload()
            page.locator(".prose").wait_for()
            assert page.evaluate("taskScope") == scope
            page.click("#find")
            page.fill("#findText", "no-such-entry")
            assert "本项目中未找到匹配内容" in page.locator("#matches").inner_text()
            page.keyboard.press("Escape")
            page.locator('#toc a[href$="/settings"]').click()
            page.locator('.prefGroup a[href$="/repo"]').click()
            page.locator("#projectBody").wait_for()
            page.goto(base + "#book/" + scope)
            page.locator(".prose h1", has_text="demo").wait_for()
            assert page.url.endswith("#p/" + scope)
            click("go:tasks")
            page.get_by_text("演示任务", exact=False).first.wait_for()
            click("task:0")
            assert page.locator("#taskCommand").inner_text().startswith("恢复任务 ")
            page.locator("#suggestions summary").click()
            assert "匹配 演示" in page.locator("#suggestions").inner_text()
            page.locator("#modal [data-a=close]").click()
            click("filter:归档")
            page.get_by_text("没有匹配的任务").first.wait_for()
            click("clear")
            page.locator('[data-a="task:0"]').wait_for()
            click("go:flows")
            click("findruns")
            page.locator("#runSearch").fill("历史分页")
            page.locator("#modal [data-a=ok]").click()
            page.locator("#modal [data-a^='flow:']", has_text="打开").first.wait_for()
            page.locator("#modal .resumeEntry", has_text="历史分页").locator("button").click()
            page.locator("#runNote").fill("暂存的输入")
            click("handoffpreview")
            page.locator("#flowCommand").wait_for()
            assert page.locator("#flowCommand").input_value().endswith(" v22")
            assert "历史事件" not in page.locator("#handoffPreview").inner_text()
            page.locator("#modal summary", has_text="操作记录").click()
            click("earlier")
            page.locator("#logRows").get_by_text("历史事件 0", exact=True).wait_for()
            assert page.locator("#runNote").input_value() == "暂存的输入"
            assert page.locator("#logRows .flowNote").count() == 22
            assert "流程交接" in page.locator("#flowSummary").inner_text()
            assert "暂存的输入" not in page.locator("#flowSummary").inner_text()
            page.keyboard.press("Escape")
            page.locator("#decision button[value=no]").click()
            assert page.input_value("#runNote") == "暂存的输入"
            page.keyboard.press("Escape")
            page.click("#accept")
            click("filter:进行中")
            page.get_by_text("<b>待处理</b>", exact=False).first.wait_for()
            page.locator('#content [data-a^="flow:"]').first.click()
            page.locator("#runNote").fill("等待测试报告")
            click("run:cancel")
            page.locator("#decision button[value=no]").click()
            assert page.input_value("#runNote") == "等待测试报告"
            click("run:wait")
            page.locator('[data-a="run:resume"]').wait_for()
            page.locator("#runNote").fill("报告已收到")
            click("run:resume")
            page.locator('[data-a="run:done"]').wait_for()
            page.locator("#runNote").fill("已通过")
            click("run:done")
            page.locator("#modal").get_by_text("已完成", exact=True).wait_for()
            page.locator("#modal [data-a=close]").click()
            click("insights:1")
            page.get_by_text("累计等待 1 次", exact=True).first.wait_for()
            page.locator("#modal [data-a=close]").click()
            click("newrun")
            click("compose")
            click("addstep")
            page.select_option("#skillSelect", index=1)
            click("addstep")
            click("removestep:0")
            page.select_option("#skillSelect", index=0)
            click("addstep")
            page.locator("#modal [data-a=ok]").click()
            click("paste")
            page.locator("#modal").get_by_text("输入 · skill-1").wait_for()
            page.locator("#modal [data-a=ok]").click()
            page.locator("#runNote").fill("缺少资源")
            click("run:fail")
            page.locator("#modal").get_by_text("从本步重试").wait_for()
            page.locator("#runNote").fill("已补齐")
            click("run:resume")
            page.locator('[data-a="run:done"]').wait_for()
            page.locator("#modal [data-a=close]").click()
            click("newrun")
            page.click('#modal [data-a="builtin:weekly"]')
            page.locator("#modal").get_by_text("确认启动").wait_for()
            click("backdraft")
            page.click('#modal [data-a="builtin:handoff"]')
            page.locator("#modal [data-a=ok]").click()
            page.locator("#runNote").wait_for()
            assert "项目交接" in page.locator("#modal h2").inner_text()
            page.locator('#modal [data-a^="repeat:"]').click()
            page.locator("#modal").get_by_text("确认启动").wait_for()
            page.locator("#modal [data-a=close]").click()
            click("go:home")
            click("newmem")
            page.locator("#body").fill("临时单元测试：月报优先展示成果")
            ok()
            click("go:memory")
            click("explain")
            page.locator("#recallQuery").fill("月报")
            page.locator("#modal [data-a=ok]").click()
            page.locator("#previewResult").get_by_text("月报", exact=False).first.wait_for()
            page.locator("#modal [data-a=close]").click()
            click("filter:已暂停")
            page.get_by_text("没有匹配的记录").first.wait_for()
            click("clear")
            click("reviews:candidates")
            click("reviewitem:0")
            page.locator("#accept").click()
            page.get_by_text("没有待整理的重复偏好").first.wait_for()
            click("reviews:folded")
            click("reviewitem:0")
            page.locator("#accept").click()
            page.get_by_text("暂无已折叠的偏好").first.wait_for()
            click("lessonpage:1")
            page.get_by_text("每周核对数据", exact=True).first.wait_for()
            click("promote:0")
            page.locator("#accept").click()
            page.get_by_text("目前没有符合条件的经验").first.wait_for()
            page.locator("#modal [data-a=close]").click()
            page.locator("#q").fill("分页样本")
            click("mp:2")
            click("mem:0")
            assert page.locator("#body").input_value() == "分页样本0"
            page.locator("#modal [data-a=close]").click()
            page.locator("#q").fill("月报")
            page.get_by_text("月报优先展示成果", exact=False).first.wait_for()
            page.locator("#q").fill("")
            click("mem:0")
            page.locator("#snapshot").wait_for()
            original = page.locator("#body").input_value()
            page.locator("#snapshot").check()
            page.locator("#body").fill("临时单元测试：周报按主题分类")
            ok()
            page.get_by_text("周报按主题分类", exact=False).first.wait_for()
            click("mem:0")
            click("restorepref:0")
            assert page.locator("#body").input_value() == original
            ok()
            page.get_by_text(original, exact=False).first.wait_for()
            click("mem:0")
            page.locator("#snapshot").wait_for()
            assert page.locator("#body").input_value() == original
            click("del")
            ok()
            click("go:assets")
            click("newasset")
            page.locator("#key").fill("sample")
            page.locator("#body").fill("工作流测试 <script>alert(1)</script>")
            ok()
            click("asset:0")
            click("del")
            ok()
            click("go:devices")
            click("backupplan")
            page.locator("#modal").get_by_text("state.sqlite", exact=False).first.wait_for()
            page.keyboard.press("Escape")
            click("rename")
            page.locator("#alias").fill("Lab")
            ok()
            click("register")
            ok()
            click("mode:light")
            click("go:sync")
            click("toggle")
            page.get_by_text("恢复自动同步").wait_for()
            # Deliver the actual setting response after the next dialog opens.
            page.evaluate("""() => {
                const send = window.fetch.bind(window);
                window.fetch = async (url, opts) => {
                    const response = await send(url, opts);
                    if (JSON.parse(opts.body).key === 'sync_pause') {
                        window.fetch = send;
                        await new Promise(resolve => window.finishToggle = resolve);
                    }
                    return response;
                };
            }""")
            click("toggle")
            click("go:memory")
            click("newshare")
            page.locator("#key").fill("handoff")
            page.locator("#body").fill("回归测试")
            page.wait_for_function("typeof window.finishToggle === 'function'")
            with page.expect_response(
                lambda response: response.url.endswith("/api")
                and response.request.post_data_json.get("op") == "state"
            ):
                page.evaluate("window.finishToggle()")
            assert page.locator("#modal").is_visible()
            assert page.locator("#body").input_value() == "回归测试"
            assert not page.locator("#feedback").inner_text()
            ok()
            click("share:0")
            click("del")
            ok()
            click("go:home")
        page.set_viewport_size({"width": 390, "height": 844})
        for route in (
            "tasks",
            "flows",
            "projects",
            "memory",
            "skills",
            "sync",
            "devices",
            "assets",
            "updates",
            "tokens",
        ):
            page.evaluate("x=>location.hash=x", route)
            page.wait_for_timeout(125)
            assert page.evaluate("document.body.scrollWidth<=innerWidth"), (
                route,
                page.evaluate("document.body.scrollWidth"),
            )
        print("desktop + mobile", port, "errors", errors, flush=True)
        browser.close()
        assert not errors


def check_local(dash):
    from unittest.mock import patch

    from workkit_app.application.packages import import_folder
    from workkit_app.infrastructure.catalog import catalog

    folder = dash.wk.HOME / "demo"
    folder.mkdir(parents=True)
    (folder / "SKILL.md").write_text("---\nname: demo\ndescription: test\n---\nTest")
    with patch.dict(os.environ, WORKKIT_HOME=str(dash.wk.HOME)), catalog() as db:
        import_folder(db, folder)
        (folder / "notes.txt").write_text("<b>change</b>")
        import_folder(db, folder)
    log = dash.CODEX / "sessions/2026/12/27/demo.jsonl"
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(
        json.dumps(dict(type="session_meta", payload=dict(cwd=str(folder))))
        + "\n"
        + json.dumps(
            dict(type="event_msg", payload=dict(type="user_message", message="新建任务：检查首页"))
        )
    )
    from datetime import datetime, timedelta

    with log.open("a") as stream:
        stream.write("\n")
        for age, value in ((0, 15), (10, 30)):
            stream.write(
                json.dumps(
                    dict(
                        timestamp=(datetime.now().astimezone() - timedelta(days=age)).isoformat(),
                        type="event_msg",
                        payload=dict(
                            type="token_count",
                            info=dict(
                                total_token_usage=dict(total_tokens=value),
                                last_token_usage=dict(input_tokens=value, output_tokens=2),
                            ),
                        ),
                    )
                )
                + "\n"
            )
    dash.METER = dash.Meter(dash.CODEX)
    dash.LOCAL_ONLY = True
    dash.roots = lambda: {}
    dash.METER.started = True
    server = dash.server(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                channel=os.getenv("WORKKIT_BROWSER", "msedge"), headless=True
            )
            page = browser.new_page(viewport={"width": 390, "height": 844})
            page.set_default_timeout(6000)
            errors = []
            page.on("pageerror", lambda err: errors.append(str(err)))
            page.goto("http://" + server.authority + "/#sync")
            page.wait_for_selector("#content h1")
            assert page.url.endswith("#projects")
            page.click("#menu")
            page.click('[data-a="go:manage"]')
            page.click('[data-a="go:guide"]')
            page.get_by_text("仅本机工作台", exact=False).wait_for()
            page.get_by_text("初次使用", exact=True).wait_for()
            page.click('[data-a="distillDemo"]')
            trial = page.locator("#distillResult")
            trial.get_by_text("提炼出的知识 · 3 条").wait_for()
            trial.get_by_text("下次会提供给 AI 的资料 · 1 条").wait_for()
            page.click('[data-a="distillExample:1"]')
            trial.get_by_text("提炼出的知识 · 0 条").wait_for()
            page.click('[data-a="distillExample:2"]')
            trial.get_by_text("数据库：PostgreSQL").first.wait_for()
            assert "SQLite" not in trial.inner_text()
            page.fill("#distillText", "本项目使用 MySQL。")
            assert "已修改" in trial.inner_text()
            page.click('[data-a="distillRun"]')
            trial.get_by_text("数据库：MySQL").first.wait_for()
            assert page.evaluate(
                "document.querySelector('#modal').scrollWidth<=document.querySelector('#modal').clientWidth"
            )
            page.keyboard.press("Escape")
            assert page.locator("#nav button").count() == 0
            page.get_by_role("button", name="找技能帮忙", exact=False).click()
            page.locator(".workspaceTabs [data-a='go:assets']").click()
            page.get_by_role("button", name="浏览全部技能").wait_for()
            page.evaluate("location.hash='guide'")
            page.click('[data-a="past:0"]')
            page.get_by_text("任务 · 检查首页", exact=False).wait_for()
            assert page.locator("#modal select").input_value() == ""
            assert page.locator("#modal [data-a=ok]").is_disabled()
            page.fill("#messageSearch", "不匹配")
            assert not page.locator("#modal select").is_visible()
            page.fill("#messageSearch", "首页")
            page.locator("#modal select").select_option(label="偏好")
            page.fill("#messageSearch", "不匹配")
            assert page.locator("#modal select").is_visible()
            page.click('[data-a="uncheckpast"]')
            assert page.locator("#modal [data-a=ok]").is_disabled()
            page.click('#modal [data-a="close"]')
            page.locator('#content [data-a="prompts"]').first.click()
            assert "共享" not in page.locator("#promptKind").inner_text()
            page.keyboard.press("Escape")
            page.click("#menu")
            page.locator("#options:popover-open").wait_for()
            page.keyboard.press("Escape")
            assert not page.locator("#options").is_visible()
            page.set_viewport_size({"width": 320, "height": 720})
            assert page.evaluate("document.body.scrollWidth<=innerWidth")
            assert not page.locator(
                '[data-a="go:sync"],[data-a="sync"],[data-a="newasset"]'
            ).count()
            page.get_by_role("button", name="从历史会话创建任务").click()
            page.get_by_role("button", name="选择消息").click()
            page.locator("#modal select").select_option(label="任务")
            page.get_by_role("button", name="确认导入所选").click()
            page.locator("#taskSummary").wait_for()
            assert "检查首页" in page.locator("#taskSummary").inner_text()
            page.keyboard.press("Escape")
            page.locator('[data-a="recent:0"]').click()
            page.locator("#modal[open] #taskCommand").wait_for()
            assert page.locator("#taskCommand").inner_text().startswith("恢复任务 ")
            page.keyboard.press("Escape")
            page.get_by_role("button", name="新建任务", exact=True).click()
            page.locator("#taskProject").select_option(label="demo")
            page.locator("#taskTitle").fill("我的周报")
            page.locator("#taskStep").fill("核对项目清单")
            page.get_by_role("button", name="保存并查看摘要").click()
            page.locator("#modal").get_by_text("核对项目清单", exact=False).first.wait_for()
            assert page.locator("#taskCommand").inner_text().startswith("恢复任务 ")
            page.click('[data-a="editTask:note"]')
            page.fill("#taskNote", "跟进下一项")
            page.keyboard.press("Escape")
            page.locator("#decision button[value=no]").click()
            assert page.locator("#taskNote").input_value() == "跟进下一项"
            page.click("#modal [data-a=ok]")
            page.locator("#modal").get_by_text("跟进下一项", exact=False).first.wait_for()
            assert page.locator("#taskSummary").is_visible()
            assert "跟进下一项" in page.locator("#taskSummary").inner_text()
            assert "核对项目清单" not in page.locator("#taskSummary").inner_text()
            assert page.locator("#modal").evaluate("el=>el.scrollWidth<=el.clientWidth")
            for operation, next_action in (("archive", "reopen"), ("reopen", "archive")):
                page.click(f'[data-a="editTask:{operation}"]')
                page.click("#accept")
                page.wait_for_selector(f'[data-a="editTask:{next_action}"]')
            page.keyboard.press("Escape")
            for route in ("memory", "tasks", "flows", "skills", "assets", "devices", "tokens"):
                page.evaluate("r=>location.hash=r", route)
                page.wait_for_timeout(200)
                assert page.evaluate("document.body.scrollWidth<=innerWidth"), route
                assert not page.locator('[data-a="newshare"],[data-a="register"]').count()
            page.locator(".usageItem").get_by_text("17 Token", exact=False).wait_for()
            page.select_option("#range", "30")
            page.locator(".usageItem").get_by_text("49 Token", exact=False).wait_for()
            page.locator(".usageItem").get_by_role("button", name="查看会话").click()
            page.locator("#modal").get_by_text("历史会话", exact=True).wait_for()
            page.keyboard.press("Escape")
            page.evaluate("location.hash='guide'")
            page.get_by_role("button", name="查看任务", exact=True).click()
            page.wait_for_selector('[data-a="task:0"]')
            assert "demo" in page.locator("#nav a").inner_text()
            page.get_by_role("button", name="新建任务", exact=True).click()
            assert page.locator("#taskProject option:checked").inner_text() == "demo"
            page.keyboard.press("Escape")
            page.locator("#tocToggle").click()
            page.locator('#toc a[href$="/settings"]').click()
            page.click('[data-a="projectLabel"]')
            page.fill("#projectLabel", "工作台示例")
            page.click("#modal [data-a=ok]")
            page.locator("#nav a", has_text="工作台示例").wait_for(state="attached")
            page.click('[data-a="projectLabel"]')
            page.fill("#projectLabel", "")
            page.click("#modal [data-a=ok]")
            page.locator("#nav a", has_text="demo").wait_for(state="attached")
            page.evaluate("location.hash='memory'")
            page.locator('[data-a="newmem"]').first.click()
            page.locator("#prefScope").select_option(label="demo")
            page.fill("#body", "周报先列可验证成果")
            page.click("#modal [data-a=ok]")
            page.fill("#scope", "demo")
            page.locator("#results").get_by_text("周报先列可验证成果", exact=False).first.wait_for()
            page.click('[data-a="explain"]')
            page.locator("#recallScope").select_option(label="demo + 全局")
            page.fill("#recallQuery", "周报")
            page.click("#modal [data-a=ok]")
            page.locator("#previewResult").get_by_text("项目 · 纳入", exact=False).first.wait_for()
            page.keyboard.press("Escape")
            page.evaluate("location.hash='skills'")
            page.click('[data-a="packages"]')
            page.click('[data-a="pkgdiff:0"]')
            page.locator("#modal pre", has_text="+<b>change</b>").wait_for()
            assert "+<b>change</b>" in page.locator("#modal pre").inner_text()
            assert not page.locator("#modal pre b").count()
            page.keyboard.press("Escape")
            page.evaluate("location.hash='guide'")
            page.get_by_role("button", name="新建任务", exact=True).click()
            page.locator("#taskProject").select_option(label="demo")
            page.fill("#taskTitle", "不要自动重试")
            page.fill("#taskStep", "保留输入内容")
            page.route("**/api", lambda route: route.fulfill(status=403, json={"error": "expired"}))
            page.click("#modal [data-a=ok]")
            page.locator("#error").get_by_text("页面连接已失效", exact=False).wait_for()
            assert page.input_value("#taskStep") == "保留输入内容"
            page.keyboard.press("Escape")
            page.click("#accept")
            page.unroute("**/api")
            page.click("#reloadPage")
            page.locator('[data-a="recent:0"]').wait_for()
            assert not page.locator("#expired").is_visible()
            assert not page.get_by_text("不要自动重试", exact=True).count()
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
    print("PASS local dashboard mobile")


if __name__ == "__main__":
    if sys.argv[1] == "live":
        check(18321)
    else:
        from workkit_app.interfaces import dashboard as dash

        with tempfile.TemporaryDirectory() as td:
            dash.wk.HOME = Path(td)
            dash.CODEX = Path(td) / ".codex"
            dash.METER = dash.Meter(dash.CODEX)
            dash.METER.started = True
            sources = {name: Path(td) / name for name in ("Codex", "Agents")}
            dash.roots = lambda: sources
            for root in sources.values():
                skill = root / "example" / "SKILL.md"
                skill.parent.mkdir(parents=True)
                skill.write_text("description: fixture", encoding="utf8")
            db = dash.wk.open_db()
            dash.wk.save(db, "global", "policy", "pref", "标题 左对齐")
            dash.wk.save(db, "global", "policy", "pref", "标题  左对齐")
            for i in range(26):
                dash.wk.save(db, "fixture", "sample", "待办", "分页样本" + str(i))
            for project_task in ("demo-1", "demo-2"):
                db.execute("insert into tasks values(?,?)", ("lessons", project_task))
                dash.wk.save(db, "lessons", project_task, "约束", "每周核对数据")
            dash.wk.handle(
                db,
                dict(
                    cwd=td,
                    session_id="test",
                    hook_event_name="UserPromptSubmit",
                    prompt="新建任务：演示任务",
                ),
            )
            scope = dash.wk.directory_id(td)
            db.execute("insert or replace into projects values('demo',?)", (scope,))
            dash.z.setcfg(db, "local.card.mode." + scope, "project")
            dash.flows.setup(db)
            archive = dash.flows.start(db, dict(name="历史分页", steps=["核对"]))["id"]
            for rev in range(22):
                dash.flows.advance(
                    db, archive, rev, "resume" if rev % 2 else "wait", f"历史事件 {rev}"
                )
            dash.flows.start(db, dict(name="测试流程", steps=["<b>待处理</b>"]))
            dash.z.setcfg(db, "vault", "fixture")
            dash.z.heartbeat(db)
            db.commit()
            db.close()
            server = dash.server(0)
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                check(server.server_port, True)
            finally:
                server.shutdown()
                server.server_close()
            dash.wk.HOME = Path(td) / "fresh"
            check_local(dash)
