import asyncio
import sys
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from workkit_app.application import sessions as wk


async def test(tmp):
    wk.HOME = tmp
    project = tmp / "project"
    project.mkdir()
    db = wk.open_db()
    for path, text in ((project, "visible"), (tmp, "private_other")):
        wk.handle(
            db,
            dict(
                cwd=str(path),
                session_id="a",
                hook_event_name="UserPromptSubmit",
                prompt=f"新建任务：{text}\n进度：{text}",
            ),
        )
    task = db.execute("select task from tasks where scope=?", (wk.directory_id(tmp),)).fetchone()[
        0
    ][:12]
    params = StdioServerParameters(
        command=sys.executable,
        args=["-I", "-B", "mcp_bridge.py", str(project)],
        env={"WORKKIT_HOME": str(tmp)},
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as client:
        await client.initialize()
        assert len((await client.list_tools()).tools) == 3
        rows = await client.call_tool("workkit_tasks", {})
        assert not rows.isError and "visible" in str(rows) and "private_other" not in str(rows)
        bad = await client.call_tool("workkit_checkpoint", {"task_id": task})
        assert bad.isError and "private_other" not in str(bad)
        with db:
            db.execute(
                "insert into project_links values(?,?)",
                (wk.directory_id(project), wk.directory_id(tmp)),
            )
        assert (await client.call_tool("workkit_tasks", {})).isError
    db.close()


with tempfile.TemporaryDirectory() as root:
    asyncio.run(test(Path(root)))
print("PASS MCP stdio")
