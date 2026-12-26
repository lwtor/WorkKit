"""Cross-platform installer. Run from a reviewed WorkKit checkout."""
from pathlib import Path
import sqlite3
from contextlib import closing
import os,sys,subprocess,shutil,json,plistlib,datetime,argparse,tempfile

RUNTIME_FILES=("dashboard.py","dashboard.html","starter_flows.json","meter.py","kit.py","skill_files.py","workspace_data.py","snapshots.py","flows.py","upgrade.py","capabilities.py","workkit.py","sync.py","setup_hooks.py","requirements.txt")
BASE=Path(__file__).resolve().parent
ROOT=Path.home()/".workkit"
RUN=ROOT/"runtime"
LABEL="io.workkit.usersync"

def schedule(enable):
    if sys.platform=="win32":
        env=dict(os.environ,WK_EXE=str(Path(sys.executable).with_name("pythonw.exe")),WK_SYNC=str(RUN/"sync.py"))
        add="""
$a=New-ScheduledTaskAction -Execute $env:WK_EXE -Argument ('-I -B "'+$env:WK_SYNC+'" worker')
$t=New-ScheduledTaskTrigger -Once -At (Get-Date).AddSeconds(15) -RepetitionInterval (New-TimeSpan -Minutes 2)
$l=New-ScheduledTaskTrigger -AtLogOn -User ([System.Security.Principal.WindowsIdentity]::GetCurrent().Name)
$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName 'WorkKit-UserSync' -Action $a -Trigger @($t,$l) -Settings $s -Description 'WorkKit encrypted user sync' -Force | Out-Null
"""
        remove="Unregister-ScheduledTask -TaskName 'WorkKit-UserSync' -Confirm:$false"
        subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-Command","$ErrorActionPreference='Stop';"+(add if enable else remove)],env=env,check=True)
    elif sys.platform=="darwin":
        path=Path.home()/"Library"/"LaunchAgents"/(LABEL+".plist")
        domain=f"gui/{os.getuid()}"
        if path.exists():
            subprocess.run(["launchctl","bootout",domain,str(path)],check=False)
        if enable:
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(plistlib.dumps(agent()))
            subprocess.run(["launchctl","bootstrap",domain,str(path)],check=True)
        else:
            path.unlink(missing_ok=True)
    else: raise RuntimeError("Requires Windows or macOS")

def agent():
    return dict(Label=LABEL,ProgramArguments=[sys.executable,"-I","-B",str(RUN/"sync.py"),"worker"],
                RunAtLoad=True,StartInterval=120,EnvironmentVariables={"PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"})

def copy(src,dest):
    if dest.exists() and src.read_bytes()==dest.read_bytes(): return
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.exists():
        shutil.copy2(dest,dest.with_suffix(".bak-"+datetime.datetime.now().strftime("%Y%m%d-%H%M%S-%f")))
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
        f.write(src.read_bytes())
    os.replace(f.name,dest)

LOCAL_FILES=("dashboard.py","dashboard.html","meter.py","starter_flows.json","kit.py","skill_files.py","workspace_data.py","snapshots.py","workkit.py","flows.py","setup_hooks.py")


def local_guard(status=None):
    if os.getenv("WORKKIT_HOME"):
        raise SystemExit("Unset WORKKIT_HOME before installing")
    if (RUN/"updater.json").exists() or (RUN/"sync.py").exists():
        raise SystemExit("Full runtime present. Use its existing installation method.")
    path=ROOT/"state.sqlite"
    if path.exists():
        with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True)) as db:
            if db.execute("select 1 from sqlite_master where type='table' and name='sync_config'").fetchone():
                if db.execute("select 1 from sync_config where key in ('vault','rid')").fetchone():
                    raise SystemExit("Paired database present")
    hooks=Path(os.environ.get("CODEX_HOME",Path.home()/".codex"))/"hooks.json"
    config=json.loads(hooks.read_text(encoding="utf-8-sig")) if hooks.exists() else {}
    expected=subprocess.list2cmdline([os.path.abspath(sys.executable),"-I",str((RUN/"workkit.py").resolve())])
    for event in ("SessionStart","UserPromptSubmit","Stop"):
        groups=config.get("hooks",{}).get(event,[])
        matches=[g for g in groups if any("workkit.py" in h.get("command","").lower()
                                           for h in g.get("hooks",[]))]
        standard={"hooks":[{"type":"command","command":expected,"timeout":5}]}
        if matches and matches!=[standard]:
            raise SystemExit("Custom WorkKit hook in "+event+". No changes made.")
        if status is not None:
            status[event]="unchanged" if matches else "add"
    return hooks


def local_plan(prepare=False):
    files={}
    events={}
    blockers=[]
    if sys.version_info<(3,11):
        blockers.append("Python 3.11+ required")
    for name in LOCAL_FILES:
        src=BASE/name
        target=RUN/name
        if not src.is_file():
            blockers.append("Missing source "+name)
        elif target.is_symlink() or (target.exists() and not target.is_file()):
            blockers.append("Unexpected target "+name)
        elif not target.exists():
            files[name]="create"
        else:
            files[name]="unchanged" if src.read_bytes()==target.read_bytes() else "backup-and-replace"
    try:
        local_guard(events)
    except SystemExit as error:
        blockers.append(str(error))
    except (ValueError,OSError,sqlite3.Error,TypeError,AttributeError):
        blockers.append("Cannot verify existing local configuration")
    return dict(files=files,hooks={} if prepare else events,blockers=blockers,
                python="3.11+",packages=[],network=False,schedule=False)


def disable_local():
    events={}
    local_guard(events)
    if "unchanged" not in events.values():
        print("Local hooks already disabled.")
        return
    helper=RUN/"setup_hooks.py"
    if not helper.is_file() or helper.is_symlink():
        raise SystemExit("Local hook helper missing or linked")
    subprocess.run([sys.executable,"-I","-B",str(helper),"remove"],check=True)
    print("Local hooks disabled. Restart Codex. Local records retained.")


def install_local(prepare):
    report=local_plan(prepare)
    if report["blockers"]:
        raise SystemExit(", ".join(report["blockers"]))
    hooks=local_guard()
    for name in LOCAL_FILES:
        copy(BASE/name,RUN/name)
    subprocess.run([sys.executable,"-I","-B",str(RUN/"kit.py"),"--help"],
                   stdout=subprocess.DEVNULL,check=True)
    if not prepare:
        hooks.parent.mkdir(parents=True,exist_ok=True)
        subprocess.run([sys.executable,"-I","-B",str(RUN/"setup_hooks.py"),"install"],check=True)
    print("Local tools ready." if prepare else "Local hooks ready. Review in Codex /hooks.")


def run():
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["disable-local","plan-local","local","join","create","refresh","enable","disable"])
    parser.add_argument("repo",nargs="?")
    parser.add_argument("--prepare-only",action="store_true")
    args=parser.parse_args()
    if args.action=="disable-local":
        if args.repo or args.prepare_only:
            parser.error("disable-local takes no additional arguments")
        return disable_local()
    if args.action=="plan-local":
        if args.repo:
            parser.error("plan-local takes no repository")
        report=local_plan(args.prepare_only)
        print(json.dumps(report,indent=2))
        raise SystemExit(int(bool(report["blockers"])))
    if args.action=="local":
        if args.repo or sys.version_info<(3,11):
            parser.error("local needs Python 3.11+ and no repository argument")
        return install_local(args.prepare_only)
    if args.action in ("enable","disable"): return schedule(args.action=="enable")
    if sys.version_info<(3,11) or not shutil.which("gh"): raise SystemExit("Install Python 3.11+ and GitHub CLI first")
    if args.action!="refresh" and not args.repo: parser.error("private owner/repo required")
    if os.getenv("WORKKIT_HOME"): raise SystemExit("Unset WORKKIT_HOME before installing the default runtime")
    RUN.mkdir(mode=0o700,parents=True,exist_ok=True)
    deps=RUN/".deps"
    if not deps.is_dir() or not (RUN/"requirements.txt").exists() or (RUN/"requirements.txt").read_bytes()!=(BASE/"requirements.txt").read_bytes():
        with tempfile.TemporaryDirectory(dir=RUN) as td:
            stage=Path(td)/"libs"
            subprocess.run([sys.executable,"-m","pip","install","--disable-pip-version-check","--only-binary=:all:","--target",str(stage),"-r",str(BASE/"requirements.txt")],check=True)
            if deps.exists(): deps.rename(RUN/(".deps-old-"+os.urandom(4).hex()))
            stage.rename(deps)
    for name in RUNTIME_FILES:
        copy(BASE/name,RUN/name)
    (RUN/"gh-path.txt").write_text(shutil.which("gh"),encoding="utf8")
    cmd=[sys.executable,"-I","-B",str(RUN/"sync.py")]
    if args.action!="refresh":
        subprocess.run(cmd+[args.action,args.repo],check=True)
    else:
        subprocess.run(cmd+["sync"],check=True)
    hooks=Path(os.environ.get("CODEX_HOME",Path.home()/".codex"))/"hooks.json"
    hooks.parent.mkdir(parents=True,exist_ok=True)
    groups=json.loads(hooks.read_bytes()).get("hooks",{}) if hooks.exists() else {}
    existing=[]
    for event in ("SessionStart","UserPromptSubmit","Stop"):
        for g in groups.get(event,[]):
            for h in g.get("hooks",[]):
                c=h.get("command","")
                if " -I " in c and c.rstrip('"').endswith("workkit.py"):
                    existing.append(Path(c.split(" -I ")[1].strip('"')))
    if existing:
        allowed=[RUN/"workkit.py"]
        if os.name=="nt":
            allowed.append(Path.home()/"AppData/Local/Packages/OpenAI.Codex_2p2nqsd0c76g0/LocalCache/Local/WorkKit/p0.1/workkit.py")
        if len(existing)!=3 or len(set(existing))!=1 or existing[0] not in allowed:
            raise RuntimeError("Existing custom hook path: review manually, no hook overwritten")
        copy(BASE/"workkit.py",existing[0])
    else:
        subprocess.run([sys.executable,"-I",str(RUN/"setup_hooks.py"),"install"],check=True)
    meta=RUN/"updater.json"
    previous=json.loads(meta.read_text(encoding="utf8")) if meta.exists() else {}
    meta.write_text(json.dumps(dict(hook=str(existing[0] if existing else RUN/"workkit.py"),paused=previous.get("paused",False))),encoding="utf8")
    if not args.prepare_only: schedule(True)
    print("WorkKit installed. Review new hooks via /hooks, if requested.")

if __name__=="__main__": run()
