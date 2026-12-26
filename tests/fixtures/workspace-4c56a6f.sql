BEGIN TRANSACTION;
CREATE TABLE bindings(sid text primary key, task text not null);
INSERT INTO "bindings" VALUES('session','b2d65bec522e46aa8a24706305453475');
CREATE TABLE events(id integer primary key, scope text, sid text, kind text, body text, unique(scope,sid,kind,body));
INSERT INTO "events" VALUES(1,'project','b2d65bec522e46aa8a24706305453475','约束','必须兼容');
INSERT INTO "events" VALUES(2,'global','policy','pref','周报只用中文');
CREATE TABLE folds(hidden integer primary key, kept integer not null, token text not null);
CREATE TABLE muted_prefs(ref integer primary key);
CREATE TABLE pref_sources(pref integer,source integer,primary key(pref,source));
CREATE TABLE project_links(directory text primary key,scope text not null);
CREATE TABLE projects(alias text primary key,scope text unique not null);
CREATE TABLE reductions(sid text,tid text,amount integer,primary key(sid,tid));
CREATE TABLE run_log(
        run text, revision integer, position integer, action text, note text,
        stamp integer, primary key(run,revision));
INSERT INTO "run_log" VALUES('f4e3912418e346c38e23e7589122d396',1,0,'done','tested',1798292319);
CREATE TABLE runs(
        id text primary key, spec text not null, state text not null,
        position integer not null, revision integer not null, updated integer not null);
INSERT INTO "runs" VALUES('f4e3912418e346c38e23e7589122d396','{"name": "release", "steps": ["test", "ship"]}','active',1,1,1798292319);
CREATE TABLE sessions(sid text primary key, last_event text, active integer default 0);
CREATE TABLE sync_config(key text primary key,value text);
CREATE TABLE sync_events(eid text primary key,name text,doc text,sent integer);
INSERT INTO "sync_events" VALUES('9763107dc7f84de381a41e07221cccd5','demo','{"v": 1, "id": "9763107dc7f84de381a41e07221cccd5", "name": "demo", "kind": "共享交接", "body": "待同步", "parents": []}',0);
CREATE TABLE task_activity(seq integer primary key autoincrement,ref integer unique not null);
INSERT INTO "task_activity" VALUES(1,1);
CREATE TABLE task_info(scope text,task text,title text,primary key(scope,task));
INSERT INTO "task_info" VALUES('project','b2d65bec522e46aa8a24706305453475','跨版本测试');
CREATE TABLE task_state(scope text,task text,archived integer,updated integer,primary key(scope,task));
CREATE TABLE tasks(scope text, task text, primary key(scope,task));
INSERT INTO "tasks" VALUES('project','b2d65bec522e46aa8a24706305453475');
CREATE TABLE terms(scope text, word text, ref integer, primary key(scope,word,ref));
INSERT INTO "terms" VALUES('global','用中',2);
INSERT INTO "terms" VALUES('global','只用',2);
INSERT INTO "terms" VALUES('global','报只',2);
INSERT INTO "terms" VALUES('global','周报',2);
INSERT INTO "terms" VALUES('global','中文',2);
CREATE TABLE turns(sid text, tid text, used integer, primary key(sid,tid));
CREATE TRIGGER drop_activity after delete on events begin
        delete from task_activity where ref=old.id;
    end;
CREATE VIEW ordered_notes as
        select e.*,coalesce(a.seq,0) as activity from events e left join task_activity a on a.ref=e.id;
CREATE INDEX by_source on pref_sources(source);
CREATE TRIGGER unlink_source_delete after delete on events begin
        delete from pref_sources where pref=old.id or source=old.id;
    end;
CREATE TRIGGER unlink_source_edit after update of body on events when old.body!=new.body begin
        delete from pref_sources where pref=old.id or source=old.id;
    end;
CREATE TRIGGER forget_muted after delete on events begin
        delete from muted_prefs where ref=old.id;
    end;
CREATE VIEW inactive_prefs as
        select hidden from folds union all select ref from muted_prefs;
CREATE INDEX fold_parent on folds(kept);
CREATE TRIGGER unfold_delete after delete on events begin
        delete from folds where hidden=old.id or kept=old.id;
    end;
CREATE TRIGGER unfold_edit after update of body on events begin
        delete from folds where hidden=old.id or kept=old.id;
    end;
CREATE INDEX by_name on sync_events(name);
CREATE VIEW task_index as
        select t.scope,t.task,m.title,coalesce(a.archived,0) archived,coalesce(a.updated,0) updated
        from tasks t left join task_info m using(scope,task) left join task_state a using(scope,task);
CREATE INDEX by_title on task_info(scope,title);
CREATE INDEX task_events on events(scope,sid,kind,id);
CREATE INDEX by_updated on runs(updated desc);
DELETE FROM "sqlite_sequence";
INSERT INTO "sqlite_sequence" VALUES('task_activity',1);
COMMIT;
