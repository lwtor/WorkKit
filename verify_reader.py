import os,sys,subprocess,json,tempfile
from pathlib import Path
import workkit as wk

with tempfile.TemporaryDirectory() as tmp:
    wk.HOME=Path(tmp)
    db=wk.open_db()
    a,b=wk.HOME/"a",wk.HOME/"b"
    a.mkdir()
    b.mkdir()
    def ask(path,p):
        wk.handle(db,dict(cwd=str(path),prompt=p,session_id="x",hook_event_name="UserPromptSubmit"))
    ask(a,"新建任务：本机\n下一步：运行测试")
    ask(b,"新建任务：不可见\n进度：不可见")
    ask(a,"全局记住：月报不可见")
    ask(a,"以后月报列出结论")
    key=db.execute("select task from tasks where scope=?",(wk.directory_id(a),)).fetchone()[0][:12]
    before=db.execute("pragma data_version").fetchone()
    cmd=[sys.executable,"-I","-B","kit.py"]
    def run(args,data=b""):
        return subprocess.check_output(cmd+args,input=data,env=dict(os.environ,WORKKIT_HOME=tmp))
    queries=[dict(op="tasks"),dict(op="checkpoint",query=key),dict(op="preferences",query="月报"),
             dict(op="tasks",scope=str(b)),dict(op="forget")]
    raw=b"x"*5000+b"\n"+b"\n".join(json.dumps(x).encode() for x in queries)+b"\n"
    rows=[json.loads(x) for x in run(["serve",str(a)],raw).splitlines()]
    assert "不可见" not in str(rows)
    assert "error" in rows[0] and "error" in rows[-1] and "error" in rows[-2]
    assert rows[1]==json.loads(run(["query",str(a),"tasks"]))
    assert rows[2]["items"][0]["text"]=="运行测试"
    assert "结论" in rows[3]["items"][0]["text"]
    assert before==db.execute("pragma data_version").fetchone()
    db.close()
    db=wk.open_db()
    with db:
        db.execute("insert into project_links values(?,?)",(wk.directory_id(b),wk.directory_id(a)))
    with subprocess.Popen(cmd+["serve",str(b)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                          env=dict(os.environ,WORKKIT_HOME=tmp)) as server:
        def tasks():
            server.stdin.write(b'{"op":"tasks"}\n')
            server.stdin.flush()
            return json.loads(server.stdout.readline())
        assert "本机" in str(tasks())
        with db:
            db.execute("delete from project_links")
        assert tasks().get("error")=="invalid_request"
        server.stdin.close()
        server.wait(timeout=5)
    db.close()
print("PASS CLI + live unlink")
