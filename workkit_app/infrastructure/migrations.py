"""Ordered, append-only SQLite schema versions. Version zero includes legacy installs."""

from sqlite3 import Connection, complete_statement

BASELINE = """

    create table if not exists events(id integer primary key, scope text, sid text, kind text, body text, unique(scope,sid,kind,body));
    create table if not exists task_activity(seq integer primary key autoincrement,ref integer unique not null);
    create trigger if not exists drop_activity after delete on events begin
        delete from task_activity where ref=old.id;
    end;
    create view if not exists ordered_notes as
        select e.*,coalesce(a.seq,0) as activity from events e left join task_activity a on a.ref=e.id;
    create table if not exists pref_sources(pref integer,source integer,primary key(pref,source));
    create index if not exists by_source on pref_sources(source);
    create trigger if not exists unlink_source_delete after delete on events begin
        delete from pref_sources where pref=old.id or source=old.id;
    end;
    create trigger if not exists unlink_source_edit after update of body on events when old.body!=new.body begin
        delete from pref_sources where pref=old.id or source=old.id;
    end;
    create table if not exists folds(hidden integer primary key, kept integer not null, token text not null);
    create table if not exists muted_prefs(ref integer primary key);
    create trigger if not exists forget_muted after delete on events begin
        delete from muted_prefs where ref=old.id;
    end;
    create view if not exists inactive_prefs as
        select hidden from folds union all select ref from muted_prefs;
    create index if not exists fold_parent on folds(kept);
    create trigger if not exists unfold_delete after delete on events begin
        delete from folds where hidden=old.id or kept=old.id;
    end;
    create trigger if not exists unfold_edit after update of body on events begin
        delete from folds where hidden=old.id or kept=old.id;
    end;
    create table if not exists terms(scope text, word text, ref integer, primary key(scope,word,ref));
    create table if not exists turns(sid text, tid text, used integer, primary key(sid,tid));
    create table if not exists sessions(sid text primary key, last_event text, active integer default 0);
    create table if not exists reductions(sid text,tid text,amount integer,primary key(sid,tid));
    create table if not exists sync_events(eid text primary key,name text,doc text,sent integer);
    create index if not exists by_name on sync_events(name);
    create table if not exists sync_config(key text primary key,value text);
    create table if not exists bindings(sid text primary key, task text not null);
    create table if not exists tasks(scope text, task text, primary key(scope,task));
    create table if not exists projects(alias text primary key,scope text unique not null);
    create table if not exists project_links(directory text primary key,scope text not null);
    create table if not exists task_info(scope text,task text,title text,primary key(scope,task));
    create table if not exists task_state(scope text,task text,archived integer,updated integer,primary key(scope,task));
    create view if not exists task_index as
        select t.scope,t.task,m.title,coalesce(a.archived,0) archived,coalesce(a.updated,0) updated
        from tasks t left join task_info m using(scope,task) left join task_state a using(scope,task);
    create index if not exists by_title on task_info(scope,title);
    create index if not exists task_events on events(scope,sid,kind,id);
    """
USAGE = """
    create table preference_usage(ref integer primary key, since integer not null,
        hits integer not null default 0, last_used integer);
    insert into preference_usage(ref,since) select id,cast(strftime('%s','now') as integer) from events where kind='pref';
    create trigger start_usage after insert on events when new.kind='pref' begin
        insert into preference_usage(ref,since) values(new.id,cast(strftime('%s','now') as integer));
    end;
    create trigger reset_usage after update of body on events when old.body!=new.body begin
        update preference_usage set hits=0,last_used=null,since=cast(strftime('%s','now') as integer) where ref=old.id;
    end;
    create trigger forget_usage after delete on events begin
        delete from preference_usage where ref=old.id;
    end;
    """
HISTORY = """
    create table preference_history(seq integer primary key, ref integer not null,
        body text not null,saved integer not null);
    create index history_by_pref on preference_history(ref,seq);
    create trigger forget_history after delete on events begin
        delete from preference_history where ref=old.id;
    end;
    """
SKILL_PROFILES = """
    create table skill_profiles(key text primary key,category text not null default '',
        tags text not null default '[]',favorite integer not null default 0,
        uses integer not null default 0,last_used integer, revision integer not null default 0);
    """
EVIDENCE = """
create table note_sources(
 ref integer not null, scope text not null, source text not null,
 origin text not null, observed integer not null, primary key(ref,source)
);
create index by_evidence on note_sources(scope,source);
create trigger forget_sources after delete on events begin
 delete from note_sources where ref=old.id;
end;
"""
REPO = """
create table repo_heads(scope text,repo text,revision text,observed integer,name text,commits text,primary key(scope,repo));
create table repo_files(scope text,repo text,path text,blob text,kind text,summary text,primary key(scope,repo,path));
"""
LIFECYCLE = """
create table knowledge_status(ref integer primary key,active integer not null default 1,modified integer not null,seq integer not null default 1);
create table knowledge_history(ref integer,version integer,body text,replaced integer,primary key(ref,version));
insert into knowledge_status(ref,modified) select id,coalesce((select max(observed) from note_sources where ref=e.id),0) from events e where kind='项目知识';
create trigger knowledge_new after insert on events when new.kind='项目知识' begin
 insert into knowledge_status(ref,modified) values(new.id,cast(strftime('%s','now') as integer));
end;
create trigger knowledge_change after update of body on events when old.kind='项目知识' and old.body!=new.body begin
 insert into knowledge_history select old.id,seq,old.body,cast(strftime('%s','now') as integer) from knowledge_status where ref=old.id;
 update knowledge_status set modified=cast(strftime('%s','now') as integer),seq=seq+1 where ref=old.id;
end;
create trigger knowledge_remove after delete on events when old.kind='项目知识' begin
 delete from knowledge_history where ref=old.id;
 delete from knowledge_status where ref=old.id;
end;
create table repo_history(scope text,repo text,revision text,observed integer,name text,commits text,primary key(scope,repo,revision));
create trigger record_repo after insert on repo_heads begin
 insert or ignore into repo_history values(new.scope,new.repo,new.revision,new.observed,new.name,new.commits);
end;
insert into repo_history select * from repo_heads;
"""
MIGRATIONS = (BASELINE, USAGE, HISTORY, SKILL_PROFILES, EVIDENCE, REPO, LIFECYCLE)


def version(db: Connection) -> int:
    return int(db.execute("pragma user_version").fetchone()[0])


def migrate(db: Connection, migrations: tuple[str, ...] = MIGRATIONS) -> None:
    if db.in_transaction:
        raise RuntimeError("Schema migration requires a fresh connection")
    if version(db) == len(migrations):
        return
    with db:
        db.execute("begin immediate")
        current = version(db)
        if not 0 <= current <= len(migrations):
            raise RuntimeError("Unsupported workspace schema")
        for number, script in enumerate(migrations[current:], current + 1):
            # executescript would commit the caller's transaction before running DDL.
            pending = ""
            for char in script:
                pending += char
                if char == ";" and complete_statement(pending):
                    db.execute(pending)
                    pending = ""
            if pending.strip():
                raise ValueError("Incomplete migration")
            db.execute(f"pragma user_version={number}")
