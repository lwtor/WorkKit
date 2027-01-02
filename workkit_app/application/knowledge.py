"""Project brief from current files and scoped, active task evidence."""

import re
from contextlib import closing
from pathlib import Path
from sqlite3 import Connection, connect
from typing import Any

from workkit_app.application import repo_knowledge, synthesis
from workkit_app.diagnostics import ValidationError
from workkit_app.domain.distill import REQUIREMENT_LABEL, distill, evidence_label
from workkit_app.domain.identity import digest
from workkit_app.domain.privacy import PRIVATE, SECRET
from workkit_app.domain.recall import query_terms
from workkit_app.infrastructure.migrations import migrate
from workkit_app.infrastructure.persistence import memory_repository as mem_store
from workkit_app.infrastructure.repository_identity import root_for

BRIEF = re.compile(
    r"(?:项目概览|项目知识库|项目知识|项目架构|项目技术栈|项目用的什么技术|(?:介绍|了解|熟悉|梳理|总结|分析|看看)(?:一下|下)?(?:当前这个|这个|当前|本)?项目|这个项目.{0,8}技术栈)"
)
LOOKUP = re.compile(
    r"(?:查找|搜索|查询|查看|回顾)?(?:项目知识库?|项目需求|项目决策|项目约束|技术决策|项目经验)[：:\s]*(.*)"
)
DEVELOP = re.compile(
    r"发布|查一下|查清楚|找不到|搜不到|查不到|筛选条件|加载失败|有问题|看下|重构|开发|实现|修复|改造|优化|设计|迁移|调整|排查|升级|为什么|为何|用的什么|用的是什么|用什么|用了什么|是什么|怎么解决|如何解决|最低支持|选了什么|怎么选的|用的是哪"
)
MARKERS = {
    "pyproject.toml": "Python",
    "requirements.txt": "Python",
    "package.json": "Node.js 生态",
    "Cargo.toml": "Rust",
    "go.mod": "Go",
    "pom.xml": "Maven",
    "build.gradle": "Gradle",
    "build.gradle.kts": "Gradle Kotlin DSL",
    "pubspec.yaml": "Dart",
    "Package.swift": "Swift",
    "CMakeLists.txt": "CMake",
    "Gemfile": "Ruby",
    "composer.json": "PHP",
    "Dockerfile": "Docker",
}
GUIDES = (
    "README.md",
    "AGENTS.md",
    "CONTRIBUTING.md",
    "docs/GUIDE.md",
    "docs/ARCHITECTURE.md",
    "docs/VERSIONING.md",
    "verify_all.py",
    "Makefile",
    "gradlew",
)


def present(root: Path, name: str) -> bool:
    try:
        path = root / name
        return not path.parent.is_symlink() and not path.is_symlink() and path.is_file()
    except OSError:
        return False


def brief(cwd: str) -> list[str]:
    root = root_for(cwd) or Path(cwd)
    files = [f"{label}（{file}）" for file, label in MARKERS.items() if present(root, file)]
    guides = [file for file in GUIDES if present(root, file)]
    lines = []
    if files:
        lines.append("当前目录或仓库根目录发现的构建线索：" + "、".join(files))
    if guides:
        lines.append("可核对的文档及工具入口：" + "、".join(guides))
    return lines


FACT = re.compile(r"记下项目知识[：:]\s*(.{4,240})")
CORRECT = re.compile(r"更正项目知识[ #]*(\d{1,18})[-－]([a-f0-9]{8})[：:]\s*(.{4,240})")


def record(db: Connection, scope: str, prompt: str) -> str:
    correction = CORRECT.fullmatch(prompt)
    new = FACT.fullmatch(prompt)
    if correction:
        body = correction[3].strip()
    elif new:
        body = new[1].strip()
    else:
        return ""
    if (
        len(body) < 4
        or PRIVATE.search(body)
        or SECRET.search(body)
        or not body.isprintable()
        or body.endswith(("?", "？"))
    ):
        return "未写入项目知识。请使用明确、简短且不含敏感信息的陈述。"
    if correction:
        row = db.execute(
            "select body from events where id=? and scope=? and kind='项目知识'",
            (correction[1], scope),
        ).fetchone()
        if not row or digest(row[0])[:8] != correction[2]:
            return "未更改：记录已变化或不属于当前项目，请先查询项目知识库。"
        if db.execute(
            "select 1 from events where scope=? and kind='项目知识' and body=? and id!=?",
            (scope, body, correction[1]),
        ).fetchone():
            return "未更改：当前项目已有相同知识。"
        db.execute("update events set body=? where id=?", (body, correction[1]))
        mem_store.pin_knowledge(db, int(correction[1]))
        return f"已保存更正后的项目知识 #{correction[1]}-{digest(body)[:8]}。"
    prior = db.execute(
        "select id from events where scope=? and kind='项目知识' and body=?", (scope, body)
    ).fetchone()
    if prior:
        mem_store.pin_knowledge(db, int(prior[0]))
        return f"已保存到当前项目知识库 #{prior[0]}-{digest(body)[:8]}。"
    db.execute(
        "insert or ignore into events(scope,sid,kind,body) values(?,'knowledge','项目知识',?)",
        (scope, body),
    )
    ref = db.execute(
        "select id from events where scope=? and kind='项目知识' and body=?", (scope, body)
    ).fetchone()[0]
    return f"已保存到当前项目知识库 #{ref}-{digest(body)[:8]}。"


def lookup(
    db: Connection, scope: str, cwd: str, prompt: str, *, include_files: bool = True
) -> list[str]:
    prompt = prompt.strip()
    if len(prompt) > 300 or "\n" in prompt or PRIVATE.search(prompt) or SECRET.search(prompt):
        return []
    if include_files:
        from workkit_app.application import wiki

        overview_request = bool(
            re.search("项目有哪些功能|有什么功能|功能列表|功能概览|功能地图", prompt)
        )
        if (
            overview_request
            or DEVELOP.search(prompt)
            or re.search(r"如何|怎么|哪里|哪个|哪些|入口|函数|查询|知识库|修改|[?？]", prompt)
        ):
            lines = wiki.context(wiki.pages_for(db, scope), prompt, overview_request)
            if lines and not re.search("决策|约束|经验|需求", prompt):
                return lines
    query = LOOKUP.fullmatch(prompt)
    overview = bool(BRIEF.search(prompt)) and not query
    question = bool(
        re.search(
            "怎么|如何|哪个|哪里|会不会|能否|是否|调用|引用|导入|依赖|多久|几天|哪天|多少|[?？]",
            prompt,
        )
    )
    if not query and not overview and not question and not DEVELOP.search(prompt):
        return []
    topic = query[1].strip("。！？? ") if query else prompt
    include_all = overview or bool(query and not topic)
    result = brief(cwd) if cwd and include_files and include_all and BRIEF.search(prompt) else []
    terms = set(query_terms(topic)) - {
        "项目",
        "开发",
        "实现",
        "优化",
        "重构",
        "设计",
        "技术",
        "修改",
        "修复",
        "改造",
        "调整",
        "升级",
        "迁移",
    }
    if not terms and not include_all:
        return result
    prefix = prompt[: query.start(1)] if query else ""
    requested = next((k for k in ("需求", "决策", "约束", "经验") if k in prefix), "")
    summaries = [] if requested else synthesis.recall(db, scope, topic, include_all)
    result[:0] = summaries
    covered = (
        {
            ref
            for item in synthesis.local(db, scope)
            if any(line.startswith("项目综合 · " + item["title"] + "：") for line in summaries)
            for ref in item["refs"]
        }
        if summaries and not query
        else set()
    )
    facts = db.execute(
        "select id,body,sid from events where scope=? and kind='项目知识' and id in (select ref from knowledge_status where active=1) order by id desc limit 160",
        (scope,),
    )
    ranked = []
    for ref, body, source in facts:
        if str(ref) in covered:
            continue
        if requested:
            if evidence_label(body) == REQUIREMENT_LABEL:
                category = "需求"
            elif source.startswith(("auto:", "manual:")) and ":项目知识·" not in source:
                category = "约束" if ":约束·" in source else "经验" if "经验·" in source else "决策"
            else:
                continue
            if category != requested:
                continue
        if PRIVATE.search(body) or SECRET.search(body) or not body.isprintable():
            continue
        score = len(terms.intersection(query_terms(body)))
        if include_all or score:
            ranked.append((score, ref, body, source))
    limit = 5 if include_all or query or question else 2
    seen_requirements: set[str] = set()
    for _, ref, body, source in sorted(ranked, reverse=True):
        if not limit:
            break
        if not query and evidence_label(body) == REQUIREMENT_LABEL:
            conclusion = body.strip().rstrip("。")
            if conclusion in seen_requirements:
                continue
            seen_requirements.add(conclusion)
        limit -= 1
        origin = "从用户对话提炼的" if source.startswith("auto:") else "用户记录的"
        if source.startswith(("auto:项目知识·", "auto:项目决策·", "auto:开发经验·")):
            origin = "AI 多轮归纳的"
        if body.startswith("需求与决策·会话整理："):
            origin = "AI 后台整理的"
        label = evidence_label(body)
        suffix = f"（{label}）" if label else ""
        result.append(f"{origin}项目知识 #{ref}-{digest(body)[:8]}：{body}{suffix}")
    if requested in ("经验", "需求"):
        return result
    rows = db.execute(
        """select e.id,e.sid,e.kind,e.body from events e
        join task_index t on e.scope=t.scope and e.sid=t.task
        where e.scope=? and t.archived=0 and e.kind in ('决策','约束')
        and length(e.body) between 4 and 240 order by e.id desc limit 160""",
        (scope,),
    )
    candidates = []
    for ref, sid, kind, body in rows:
        if PRIVATE.search(body) or SECRET.search(body) or not body.isprintable():
            continue
        if requested and requested != kind:
            continue
        matched = terms.intersection(query_terms(body))
        if include_all or (
            matched
            and (query or len(matched) >= 2 or any(x.isascii() and len(x) > 2 for x in matched))
        ):
            candidates.append((len(matched), ref, sid, kind, body))
    seen = set()
    for _, ref, sid, kind, body in sorted(candidates, reverse=True):
        if body in seen:
            continue
        seen.add(body)
        result.append(f"已有任务 {sid[:12]} 的{kind}记录 #{ref}（需核实现状）：{body}")
        if len(seen) >= (5 if query or overview else 2):
            break
    if include_files and (not query or "决策" not in prompt and "约束" not in prompt):
        result[:0] = repo_knowledge.lookup(db, scope, topic, include_all)
    return result


def accumulate(db: Connection, scope: str, prompt: str) -> bool:
    """Return whether the message belongs to project knowledge rather than preferences."""
    control = prompt.rstrip("。！!")
    key = "local.distill.off." + scope
    if control in ("关闭自动知识提炼", "开启自动知识提炼"):
        db.execute(
            "insert or replace into sync_config values(?,?)",
            (key, "1" if control.startswith("关闭") else "0"),
        )
        return True
    facts = distill(prompt)
    if not facts:
        return False
    if db.execute("select 1 from sync_config where key=? and value='1'", (key,)).fetchone():
        return True
    for field, value in facts.items():
        mem_store.upsert_fact(db, scope, field, value)
    return True


def summary(db: Connection) -> dict[str, Any]:
    visible = """id in (select ref from knowledge_status where active=1) and kind='项目知识' and sid like 'auto:%' and not exists (select 1 from sync_config where key in ('local.exclude.'||scope,'local.archived.'||scope))"""
    total, projects = db.execute(
        "select count(*),count(distinct scope) from events where " + visible
    ).fetchone()
    rows = db.execute(
        "select id,scope,body,sid from events where " + visible + " order by id desc limit 3"
    )
    return dict(
        total=total,
        projects=projects,
        rows=[
            dict(
                id=ref,
                scope=scope,
                body=body,
                ai=sid.startswith(("auto:项目决策·", "auto:开发经验·", "auto:项目知识·")),
            )
            for ref, scope, body, sid in rows
        ],
    )


def preview(sample: object, question: object) -> dict[str, Any]:
    """Run the production extraction and retrieval rules in a disposable database."""
    if not isinstance(sample, str) or not 1 <= len(sample.strip()) <= 800 or len(sample) > 800:
        raise ValidationError("请输入 1 到 800 字的对话")
    if (
        not isinstance(question, str)
        or not 1 <= len(question.strip()) <= 160
        or len(question) > 160
    ):
        raise ValidationError("请输入 1 到 160 字的问题")
    with closing(connect(":memory:")) as db:
        migrate(db)
        for line in sample.splitlines():
            accumulate(db, "demo", line.strip())
        facts = [body for (body,) in db.execute("select body from events order by id")]
        lines = lookup(db, "demo", "", question.strip(), include_files=False)
        return dict(facts=facts, recall=[line.split("：", 1)[1] for line in lines])
