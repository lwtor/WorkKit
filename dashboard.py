"""WorkKit dashboard. Loopback only. Local actions are allowlisted."""
import sys,os,json,sqlite3,secrets,threading,subprocess,time,re,platform,uuid,webbrowser
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from contextlib import closing
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
sys.path.insert(0,str(ROOT/".webdeps"))
LOCAL_ONLY=not (ROOT/"sync.py").is_file() or (__name__=="__main__" and "--local" in sys.argv)
import workkit as wk
if not LOCAL_ONLY:
    import sync as z
    from sync import capabilities as cap,upgrade as up
import workspace_data
import flows
from meter import Meter

CODEX=Path(os.getenv("CODEX_HOME",Path.home()/".codex"))
METER=Meter(CODEX)
if LOCAL_ONLY:
    METER.started=True  # Do not initialize an optional encoder that may fetch a vocabulary.
TOKEN=secrets.token_urlsafe(32)
LOCK=threading.Lock()
JOB={}
def roots():
    return {"Codex":CODEX/"skills","Agents":Path.home()/".agents/skills","系统":CODEX/"skills/.system"}

def skills():
    result={}
    for group,root in roots().items():
        for p in sorted(root.glob("*/SKILL.md")):
            if p.is_symlink() or p.parent.is_symlink() or not p.resolve().is_relative_to(root.resolve()): continue
            key=group+"/"+p.parent.name
            result[key]=p
    cache=CODEX/"plugins"/"cache"
    for p in sorted(cache.glob("*/*/*/skills/*/SKILL.md")):
        if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(cache.resolve()):
            parts=p.relative_to(cache).parts
            result["插件缓存/"+parts[1]+"/"+parts[4]+"@"+parts[2]]=p
    return result

def head(p):
    try:
        with p.open(encoding="utf-8-sig") as f: text=f.read(2500)
        m=re.search(r"(?m)^description:\s*[|>]?\s*([^\n]+)",text)
        return m[1].strip(' "\'')[:180] if m else ""
    except (OSError,UnicodeError):return ""

def hooks():
    try:
        cfg=json.loads((CODEX/"hooks.json").read_bytes())["hooks"]
        return {n:sum("workkit.py" in h.get("command","").lower() for g in cfg.get(n,[]) for h in g["hooks"]) for n in ("SessionStart","UserPromptSubmit","Stop")}
    except Exception:return {}

def asset(db,key):
    row=db.execute("select rev,body,conflict,remove_local from library where name=?",(key,)).fetchone()
    if not row:return None
    rev,base,conflict,removed=row
    p=cap.location(wk.HOME,key)
    try: text=cap.read(p)
    except (ValueError,OSError): text=None
    if rev and not base and not text and not conflict and not removed:return None
    status="冲突" if conflict else "待撤销" if removed else "检查文件" if text is None else "待同步" if text!=base or not rev else "已同步"
    return dict(key=key,body=text or "",rev=wk.digest(str((rev,text,conflict,removed))),state=status,
                follow=bool(db.execute("select 1 from sources where name=?",(key,)).fetchone()),
                remote=json.loads(conflict)["body"] if conflict else None)

def task_page(db,d):
    term=d.get("query","")
    page=d.get("page",1)
    mode=d.get("mode","活跃")
    check(isinstance(term,str) and len(term)<=120,"搜索最多 120 字")
    check(type(page) is int and 1<=page<=100000 and mode in ("活跃","归档","全部"),"无效的筛选条件")
    sql="""select t.scope,t.task,coalesce(t.title,'未命名'),t.archived,t.updated,
           coalesce(p.alias,substr(t.scope,1,8)),
           (select substr(body,1,300) from ordered_notes where scope=t.scope and sid=t.task
            and kind='下一步' order by activity desc,id desc limit 1)
           from task_index t left join projects p on p.scope=t.scope
           where (?='全部' or t.archived=?) and
           (instr(lower(coalesce(t.title,'未命名')),lower(?))
            or instr(coalesce(p.alias,''),lower(?)) or instr(substr(t.scope,1,8),lower(?))
            or instr(substr(t.task,1,12),lower(?)))
           order by t.updated desc,t.scope,t.task limit 16 offset ?"""
    rows=[dict(scope=w,task=k,id=k[:12],title=t,archived=bool(a),updated=u//1000000,project=p,next=n)
          for w,k,t,a,u,p,n in db.execute(sql,(mode,mode=="归档",term,term,term,term,(page-1)*15))]
    return dict(rows=rows[:15],page=page,more=len(rows)>15)


class Drafts:
    """Short-lived previews, serialized with other dashboard writes by LOCK."""
    def __init__(self):
        self.items={}

    def prepare(self,db,d):
        source=d.get("source")
        if source=="paste":
            body=d.get("body")
            check(isinstance(body,str) and len(body.encode("utf8"))<=65536,"清单最多 64 KiB")
            try:
                spec=flows.parse_spec(body.encode("utf8"))
            except json.JSONDecodeError as exc:
                raise ValueError(f"JSON 第 {exc.lineno} 行，第 {exc.colno} 列格式错误") from exc
        elif source=="builtin":
            catalog=builtin_flows()
            key=d.get("key")
            check(isinstance(key,str) and key in catalog,"请选择内置清单")
            spec=catalog[key]
        elif source=="repeat":
            key=d.get("key")
            check(isinstance(key,str),"缺少运行编号")
            row=db.execute("select spec from runs where id=?",(key,)).fetchone()
            check(row,"原运行不存在")
            spec=json.loads(row[0])
        else:
            raise ValueError("未知清单来源")
        steps=flows.validate(spec)
        if source=="paste":
            for line in [spec["name"],spec.get("rules","")]+[x["text"] for x in steps]:
                check(not wk.PRIVATE.search(line) and not wk.SECRET.search(line),"请移除清单中的敏感信息")
        now=time.monotonic()
        self.items={k:v for k,v in self.items.items() if v[0]>now}
        while len(self.items)>=16:
            self.items.pop(next(iter(self.items)))
        token=secrets.token_hex(24)
        self.items[token]=(now+600,spec)
        return dict(token=token,name=spec["name"],rules=spec.get("rules",""),steps=steps)

    def launch(self,db,token):
        check(isinstance(token,str),"需要先预览")
        value=self.items.pop(token,None)
        check(value and value[0]>time.monotonic(),"预览已使用或过期，请重新预览")
        flows.setup(db)
        return dict(id=flows.start(db,value[1])["id"])


DRAFTS=Drafts()


def builtin_flows():
    return json.loads((ROOT/"starter_flows.json").read_bytes())


def flow_detail(db,key):
    check(isinstance(key,str) and re.fullmatch("[0-9a-f]{32}",key),"无效的流程编号")
    flows.setup(db)
    with db:
        db.execute("begin")
        item=flows.show(db,key,False)
        spec=json.loads(db.execute("select spec from runs where id=?",(key,)).fetchone()[0])
        item["steps"]=flows.validate(spec)
        item["rules"]=spec.get("rules","")
        item["inputs"]=flows.context(db,key)["inputs"] if item["current"] else {}
        rows=db.execute("""select position,action,note,stamp,revision from run_log
                 where run=? order by revision desc limit 20""",(key,))
        item["history"]=[dict(step=p+1,action=a,note=n,time=t,revision=r) for p,a,n,t,r in rows]
        return item


def flow_action(db,d):
    key=d.get("key")
    rev=d.get("revision")
    action=d.get("action")
    note=d.get("body")
    check(isinstance(key,str) and re.fullmatch("[0-9a-f]{32}",key),"无效的流程编号")
    check(type(rev) is int and rev>=0,"无效版本")
    check(action in ("wait","resume","done","cancel"),"无效的流程操作")
    check(isinstance(note,str) and 1<=len(note.strip())<=2000,"请填写 1 至 2000 字说明")
    check(not wk.SECRET.search(note) and not wk.PRIVATE.search(note),"说明可能包含私人信息，请先移除")
    if action=="cancel":
        check(d.get("confirmed") is True,"请确认结束流程")
    flows.setup(db)
    try:
        result=flows.advance(db,key,rev,action,note.strip())
    except ValueError as exc:
        if "Stale revision" in str(exc):
            raise ValueError("其他窗口已更新流程。请保留说明并重新查看。") from exc
        raise
    return dict(id=key,revision=result["revision"],state=result["state"])


def task_detail(db, d):
    scope=d.get("scope")
    task=d.get("task")
    page=d.get("page",1)
    check(isinstance(scope,str) and isinstance(task,str) and type(page) is int and
          1<=page<=100000, "无效的任务请求")
    row=db.execute("""select coalesce(title,'未命名'),archived,coalesce(p.alias,substr(t.scope,1,8))
                      from task_index t left join projects p on p.scope=t.scope
                      where t.scope=? and t.task=?""",(scope,task)).fetchone()
    check(row,"任务已不存在，请刷新列表")
    notes=[dict(id=i,kind=k,body=b,clipped=n>2000) for i,k,b,n in db.execute("""
        select id,kind,substr(body,1,2000),length(body) from ordered_notes
        where scope=? and sid=? and kind in ('下一步','进度','约束','决策','待办')
        order by activity desc,id desc limit 11 offset ?""",(scope,task,(page-1)*10))]
    return dict(id=task[:12],title=row[0],archived=bool(row[1]),project=row[2],
                notes=notes[:10],more=len(notes)>10,page=page)


def memory_rev(db,i):
    row=db.execute("""select scope,sid,kind,body,exists(select 1 from muted_prefs where ref=events.id)
                      from events where id=?""",(i,)).fetchone()
    return wk.digest(json.dumps(row)) if row else None


def change_memory(db,d):
    op=d["op"]
    body=d.get("body","").strip()
    if op=="memory":
        check(0<len(body)<=4000 and not wk.SECRET.search(body) and not wk.PRIVATE.search(body),
              "内容为空、过长或可能含敏感信息")
    db.execute("begin immediate")
    i=d.get("id")
    if i is None:
        check(op=="memory","缺少记忆编号")
        scope=d.get("scope","global")
        check(scope=="global" or (isinstance(scope,str) and db.execute(
            "select 1 from projects where scope=?",(scope,)).fetchone()),"请先登记项目别名")
        check(not db.execute("select 1 from events where scope=? and sid='policy' and kind='pref' and body=?",
                             (scope,body)).fetchone(),"该偏好已存在，请直接编辑已有记录")
        wk.save(db,scope,"policy","pref",body)
        return
    check(type(i) is int and d.get("rev") and memory_rev(db,i)==d["rev"])
    scope,kind,old=db.execute("select scope,kind,body from events where id=?",(i,)).fetchone()
    if op=="forget":
        db.execute("delete from terms where ref=?",(i,))
        db.execute("delete from events where id=?",(i,))
        return
    if old!=body:
        db.execute("update events set body=? where id=?",(body,i))
        if kind=="pref":
            db.execute("delete from terms where ref=?",(i,))
            db.executemany("insert into terms values(?,?,?)",[(scope,k,i) for k in wk.keys(body)])
    if "muted" in d:
        check(kind=="pref" and type(d["muted"]) is bool,"仅偏好支持暂停")
        if d["muted"]:
            db.execute("insert or ignore into muted_prefs values(?)",(i,))
        else:
            db.execute("delete from muted_prefs where ref=?",(i,))


def search_memories(db, options, limit=25):
    query = options.get("query", "")
    scope = options.get("scope", "")
    category = options.get("category", "")
    page = options.get("page", 1)
    check(isinstance(query,str) and len(query)<=250, "搜索最多 250 字")
    check(isinstance(scope,str) and len(scope)<=64, "范围过长")
    check(type(page) is int and 1<=page<=1000000, "页码错误")
    check(category in ("","全部","偏好","任务"),"分类错误")
    conditions, values = [], []
    if category in ("偏好","任务"):
        conditions.append("kind='pref'" if category=="偏好" else "kind!='pref'")
    if scope:
        conditions.append("instr(scope,?)=1")
        values.append("global" if scope=="全局" else scope.lower())
    if query:
        conditions.append("(instr(lower(body),lower(?)) or instr(kind,?))")
        values.extend([query,query])
    where = " where "+" and ".join(conditions) if conditions else ""
    total = db.execute("select count(*) from events"+where,values).fetchone()[0]
    page = min(page,max(1,(total+limit-1)//limit))
    sql = "select id,kind,scope,body from events"+where+" order by id desc limit ? offset ?"
    rows = [dict(id=i,kind=k,scope="全局" if w=="global" else w[:8],body=b,rev=memory_rev(db,i))
            for i,k,w,b in db.execute(sql,values+[limit,(page-1)*limit])]
    for row in rows:
        if row["kind"]=="pref":
            row["muted"]=bool(db.execute("select 1 from muted_prefs where ref=?",(row["id"],)).fetchone())
            row["sources"]=[i for i, in db.execute(
                "select source from pref_sources where pref=? order by source desc limit 20",(row["id"],))]
    return dict(rows=rows,total=total,page=page,more=page*limit<total)


def state(db):
    cfg=dict(db.execute("select key,value from sync_config"))
    assets=[] if LOCAL_ONLY else [a for k, in db.execute("select name from library order by name") if (a:=asset(db,k))]
    for item in assets:
        item["intro"]=item.pop("body")[:130]
        item.pop("remote")
    recent=search_memories(db,{},3)
    shares=[]
    for name, in ([] if LOCAL_ONLY else db.execute("select distinct name from sync_events order by name")):
        vs=wk.heads(db,name)
        if len(vs)==1 and vs[0]["kind"]=="取消共享":continue
        shares.append(dict(name=name,versions=vs))
    path=ROOT/"updater.json"
    meta=json.loads(path.read_bytes()) if not LOCAL_ONLY and path.exists() else {}
    count,used=db.execute("select count(*),coalesce(sum(used),0) from turns").fetchone()
    starters=[dict(key=k,name=v["name"],count=len(v["steps"])) for k,v in builtin_flows().items()]
    active=db.execute("select count(*) from task_index where archived=0").fetchone()[0]
    if LOCAL_ONLY:
        cfg={"mode":cfg.get("mode","balanced")}
    projects=[dict(name=n,scope=w) for n,w in db.execute("select alias,scope from projects order by alias")]
    return dict(projects=projects,localOnly=LOCAL_ONLY,activeCount=active,starters=starters,recentTasks=task_page(db,{})["rows"][:3],health=None if LOCAL_ONLY else z.latest_health(db),runs=flows.overview(db),assets=assets,memories=recent["rows"],memoryTotal=recent["total"],shares=shares,stats=METER.refresh(),job=JOB,hooks=hooks(),
       skills=[dict(key=k,intro=head(p)) for k,p in skills().items()],
       ver=wk.VERSION,installed=bool(meta),updates=bool(meta and not meta.get("paused")),checked=meta.get("checked"),
       rollback=bool(meta.get("backup")),repo=cfg.get("vault"),last=cfg.get("success"),error=cfg.get("error"),updateError=cfg.get("update_error"),
       pending=0 if LOCAL_ONLY else db.execute("select count(*) from sync_events where sent=0").fetchone()[0],paused=cfg.get("sync_pause")=="1",
       turns=count,used=used,skipped=db.execute("select coalesce(sum(amount),0) from reductions").fetchone()[0],
       alias=cfg.get("device_alias",platform.system()),system=platform.system(),register=cfg.get("device_share")=="1",
       devices=json.loads(cfg.get("peer_list","[]")),mode=cfg.get("mode","balanced"))

def job_worker(op):
    global JOB
    try:
        result=subprocess.run([sys.executable,"-I","-B",str(ROOT/"sync.py"),op],capture_output=True,timeout=240,
                              creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        ok=result.returncode==0
        result_text=result.stdout.decode(errors="ignore").strip() if op=="update" and ok else ""
        JOB=dict(op=op,ok=ok,done=True,when=int(time.time()),result=result_text[:60])
    except Exception:
        JOB=dict(op=op,ok=False,done=True,when=int(time.time()))

def check(condition,msg="内容已变化，请刷新后重试"):
    if not condition: raise ValueError(msg)

LOCAL_ACTIONS={"flow-insights","lessons","promote","task-detail","tasks","search","state","meter","recount","review-page",
               "review-change","flow-detail","flow-preview","flow-start","flow-action",
               "memory","forget"}


def action(db,d):
    op=d["op"]
    key=d.get("key","")
    if LOCAL_ONLY:
        if op=="setting" and key=="mode":
            mode=d.get("body")
            check(isinstance(mode,str) and mode in wk.LIMITS,"未知预算")
            with db:
                db.execute("insert or replace into sync_config values('mode',?)",(mode,))
            return {"ok":True}
        check(op in LOCAL_ACTIONS or (op=="detail" and d.get("local") is True),
              "本机模式未启用此操作")
    body=d.get("body","").strip()
    if op=="flow-insights":
        with db:
            db.execute("begin")
            return flows.insights(db,d.get("page",1))
    if op=="flow-detail":return flow_detail(db,key)
    if op=="lessons":
        with db:
            db.execute("begin")
            return workspace_data.lessons(db,wk,d.get("page",1))
    if op=="review-page":
        with db:
            db.execute("begin")
            return workspace_data.review_page(db,d.get("mode"),d.get("page"))
    if op=="task-detail":return task_detail(db,d)
    if op=="tasks":return task_page(db,d)
    if op=="search":return search_memories(db,d)
    if op=="state":return state(db)
    if op=="detail":
        if d.get("local"):
            path=skills().get(key)
            check(path and path.stat().st_size<=262144,"文件不存在或超出预览限制")
            return {"body":path.read_text(encoding="utf-8-sig"),"rev":wk.digest(path.read_bytes().hex())}
        item=asset(db,key)
        check(item)
        return item
    if op=="meter":return METER.refresh()
    if op=="recount":
        METER.last=-100
        METER.refresh()
        return {"ok":True}
    global JOB
    with LOCK:
        check(not JOB or JOB.get("done"),"后台操作执行中，请稍后重试")
        if op=="promote":
            return workspace_data.promote(db,wk,d.get("page"),key)
        if op=="review-change":
            check(d.get("operation") in ("fold","undo") and isinstance(key,str)
                  and re.fullmatch("[a-f0-9]{64}",key) and type(d.get("page")) is int,"无效的审阅操作")
            return workspace_data.review(db,d["operation"],key,d["page"])
        if op=="flow-preview":return DRAFTS.prepare(db,d)
        if op=="flow-start":return DRAFTS.launch(db,key)
        if op=="flow-action":return flow_action(db,d)
        if op in ("sync","update","rollback","pause","resume"):
            check((ROOT/"updater.json").exists(),"请从安装目录启动")
            JOB=dict(op=op,done=False)
            threading.Thread(target=job_worker,args=(op,),daemon=True).start()
            return {"queued":True}
        with db:
            if op in ("memory","forget"):
                change_memory(db,d)
            elif op=="handoff":
                check(d["kind"] in ("共享偏好","共享交接","取消共享"))
                check(re.fullmatch(r"[\w.-]{1,40}",key))
                check(sorted(v["id"] for v in wk.heads(db,key))==sorted(d.get("ids",[])))
                val=wk.share_action(db,d["kind"]+" "+key+("："+body if body else ""))
                check("已登记" in val,val)
            elif op=="save":
                cap.valid(body)
                path=cap.location(wk.HOME,key)
                old=asset(db,key)
                check((old["rev"] if old else None)==d.get("rev"))
                check(old or not path.exists(),"同名文件已存在")
                check(not old or (old["state"] not in ("冲突","检查文件","待撤销") and not old["follow"]),"请先处理冲突或解除来源跟踪")
                if old: cap.backup(wk.HOME,key,old["body"])
                cap.write(path,body)
                db.execute("insert or ignore into library(name) values(?)",(key,))
            elif op=="edit_skill":
                path=skills().get(key)
                check(path and key.startswith("Codex/"),"仅允许编辑用户自建 Codex 技能")
                check(wk.digest(path.read_bytes().hex())==d["rev"])
                check(body.startswith("---") and re.search(r"(?m)^name:",body) and re.search(r"(?m)^description:",body),"请保留合法的 SKILL.md 头部")
                check(len(body.encode())<=262144,"文件过大")
                original=path.read_bytes()
                folder=wk.HOME/"backups"/"skills"
                folder.mkdir(parents=True,exist_ok=True)
                (folder/(path.parent.name+"-"+uuid.uuid4().hex+".md")).write_bytes(original)
                up.atomic(path,(body+"\n").encode())
            elif op=="import":
                path=skills().get(d["source"])
                check(path and d["source"].startswith(("Codex/","Agents/")) and key.startswith("skill/"))
                check(wk.digest(path.read_bytes().hex())==d["rev"])
                check(not asset(db,key),"能力名已占用")
                cap.command(db,["share",key,str(path)]+(["--follow"] if d.get("follow") else []),wk.HOME)
            elif op in ("unshare","detach","resolve"):
                old=asset(db,key)
                check(old and old["rev"]==d["rev"])
                side=d.get("side","local")
                check(side in ("local","remote"))
                cap.command(db,[op,key,side],wk.HOME)
            elif op=="setting":
                if key=="device_alias": check(re.fullmatch(r"[\w .-]{1,32}",body),"名称仅允许 1–32 个文字、数字、空格、点、横线")
                elif key=="mode":check(body in wk.LIMITS)
                elif key in ("device_share","sync_pause"):check(body in ("0","1"))
                else:raise ValueError("不支持此配置")
                if key=="device_share" and not z.cfg(db,"device_id"):z.setcfg(db,"device_id",uuid.uuid4().hex)
                z.setcfg(db,key,body)
            else: raise ValueError("未知操作")
    return {"ok":True}

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def allowed(self):
        return self.headers.get("Host")==self.server.authority
    def respond(self,status,data,mime="application/json"):
        data=data if isinstance(data,bytes) else json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("X-WorkKit-Mode","local" if LOCAL_ONLY else "full")
        for k,v in {"Content-Type":mime+"; charset=utf-8","Cache-Control":"no-store","X-Content-Type-Options":"nosniff","Referrer-Policy":"no-referrer","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-"+TOKEN+"'; connect-src 'self'; img-src data:; form-action 'none'; base-uri 'none'; frame-ancestors 'none'"}.items():self.send_header(k,v)
        self.send_header("Content-Length",str(len(data)))
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if not self.allowed() or self.path!="/" or self.headers.get("Sec-Fetch-Site")=="cross-site": return self.respond(404,{})
        self.respond(200,(ROOT/"dashboard.html").read_bytes().replace(b"__TOKEN__",TOKEN.encode()),"text/html")
    def do_POST(self):
        if not self.allowed() or self.path!="/api" or self.headers.get("Origin")!="http://"+self.server.authority or not secrets.compare_digest(self.headers.get("X-WorkKit",""),TOKEN):
            return self.respond(403,{"error":"刷新页面后重试"})
        try:
            n=int(self.headers.get("Content-Length",0))
            check(0<n<300000,"请求长度超限")
            d=json.loads(self.rfile.read(n))
            with closing(wk.open_db()) as db:
                result=action(db,d)
            self.respond(200,result)
        except (ValueError,KeyError,sqlite3.IntegrityError) as exc:
            self.respond(400,{"error":str(exc)[:140]})
        except Exception:
            self.respond(500,{"error":"操作未完成，请检查本机配置或刷新重试"})

def server(port):
    with closing(wk.open_db()) as db:
        if not LOCAL_ONLY:
            cap.setup(db)
        flows.setup(db)
    http=ThreadingHTTPServer(("127.0.0.1",port),Handler)
    http.authority="127.0.0.1:"+str(http.server_port)
    return http

if __name__=="__main__":
    port=int(os.getenv("WORKKIT_PORT","18321"))
    try: app=server(port)
    except OSError:
        if "--open" not in sys.argv: raise
        import urllib.request
        url="http://127.0.0.1:"+str(port)+"/"
        with urllib.request.urlopen(url,timeout=2) as r:
            if r.headers.get("X-WorkKit-Mode")!=("local" if LOCAL_ONLY else "full"):
                raise SystemExit("A different WorkKit mode or version is already running")
            if b"<title>WorkKit" not in r.read(1024): raise
        webbrowser.open(url)
        sys.exit(0)
    METER.refresh()
    if "--open" in sys.argv:webbrowser.open("http://"+app.authority+"/")
    app.serve_forever()
