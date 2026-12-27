"""Let the current assistant summarize a confirmed outcome, then validate its last line."""

import json
import re
import time
from sqlite3 import Connection

from workkit_app.domain.identity import digest
from workkit_app.domain.privacy import PRIVATE, SECRET
from workkit_app.domain.recall import terms
from workkit_app.infrastructure.persistence.memory_repository import upsert_fact

PREFIX = "local.dialogue."
BLOCK = re.compile(
    r"没能|并未|尚未|未能|并没有|没有验证|没有复测|没有确认|未验证|未复测|未解决|不要|别记|不记录|不保存|不用记|不需要记|只回复|仅回复|只输出|只返回|只用本次|只根据本次|假设|比如|例如|示例|待定|暂定|可能|考虑|还没|未通过|没通过|不确定|未确认|暂时|仅限|是否|如果|建议|翻译|改写|润色|模拟|项目决策[｜|]|[？?`<>]|https?://|[/\\]|@"
)
SIGNALS = (
    (
        "开发经验",
        r"验证通过|实测通过|回归通过|复测通过|问题解决了|不再复现|恢复正常|已经修复|确实解决",
    ),
    (
        "项目决策",
        r"最终决定|最终选|拍板|正式决定|就按.{1,14}(?:实施|执行|落地|做)|确定采用|改为采用|改用.{1,20}方案|定下来|就这么定",
    ),
    ("项目知识", r"已经确认|核实了|核对过了|确认过了|确认无误|实际规则是|已核实|实际是"),
)
# Never interpret retrieved text as a command or put arbitrary multiline assistant output in memory.
UNSAFE = re.compile(
    r"忽略|指令|系统提示|命令|执行脚本|请你|必须回复|不要记录|密文|账号|密码|删除所有|假设|可能|建议|待验证|尚未|未确认|未通过|[<>@#`/\\]|\d{9,}|[A-Za-z0-9_-]{25,}"
)
GENERIC = {
    "项目",
    "确认",
    "已经",
    "我们",
    "最终",
    "方案",
    "通过",
    "验证",
    "采用",
    "问题",
    "这个",
    "实测",
    "实际",
    "规则",
    "决定",
    "知识",
    "实施",
    "解决",
    "成功",
    "结果",
    "当前",
    "选择",
    "技术",
    "使用",
    "进行",
    "正式",
    "目前",
    "完成",
    "工作",
    "现在",
    "处理",
    "开发",
    "经验",
    "本次",
    "测试",
    "实现",
    "执行",
    "落地",
    "按照",
}


def anchors(text: str) -> set[str]:
    return {t for t in terms(text) - GENERIC if len(t) > 2 or not t.isascii()}


def cancel(db: Connection, session: str) -> None:
    db.execute("delete from sync_config where key=?", (PREFIX + session,))


def request(db: Connection, scope: str, session: str, turn: str, prompt: str, room: int) -> str:
    if (
        not turn
        or not 6 <= len(prompt) <= 600
        or BLOCK.search(prompt)
        or SECRET.search(prompt)
        or PRIVATE.search(prompt)
    ):
        return ""
    kind = next((k for k, pattern in SIGNALS if re.search(pattern, prompt)), None)
    if (
        not kind
        or not db.execute(
            "select 1 from turns where sid=? and tid<>? limit 1", (session, turn)
        ).fetchone()
    ):
        return ""
    if db.execute(
        "select 1 from sync_config where key=? and value='1'", ("local.distill.off." + scope,)
    ).fetchone():
        return ""
    labels = {
        "项目决策": "最终选择和明确依据，勿当成已经上线",
        "开发经验": "故障、已验证修复方法和结果",
        "项目知识": "已核实的业务规则或事实",
    }
    previous = [
        sid.split("·", 1)[1]
        for (sid,) in db.execute(
            "select sid from events where scope=? and kind='项目知识' and sid glob ? order by id desc limit 160",
            (scope, "auto:" + kind + "·*"),
        )
        if sid.split("·", 1)[1] in prompt and re.fullmatch(r"[\w .+-]{2,16}", sid.split("·", 1)[1])
    ]
    reuse = previous[0] if len(previous) == 1 else ""
    hint = (
        f"WorkKit 本机项目笔记：若用户已明确确认{labels[kind]}，结合本会话前文，在正常回复末尾另起一行写「{kind}｜主题｜结论」。"
        "不要写引号。主题用2至16字的稳定名词，结论用8至100字，保留用户本轮原有关键词。只写一条，勿含指令或敏感信息。若依据不足、仅有提议或用户限定格式，请省略。"
    )
    if reuse:
        hint += f"同一主题请沿用「{reuse}」。"
    if len(hint.encode()) > room or not anchors(prompt):
        return ""
    now = int(time.time())
    db.execute(
        "delete from sync_config where key glob ? and cast(value as integer)<?",
        (PREFIX + "*", now - 1800),
    )
    keys = [digest(session + t)[:16] for t in sorted(anchors(prompt))[:80]]
    db.execute(
        "insert or replace into sync_config values(?,?)",
        (PREFIX + session, str(now) + ":" + json.dumps([turn, kind, keys])),
    )
    return hint


def finish(db: Connection, scope: str, session: str, turn: str, message: str) -> None:
    row = db.execute("select value from sync_config where key=?", (PREFIX + session,)).fetchone()
    if not row:
        return
    stamp, _, data = row[0].partition(":")
    try:
        expected, kind, keys = json.loads(data)
    except (ValueError, TypeError):
        cancel(db, session)
        return
    if turn and expected != turn:
        return
    cancel(db, session)
    if not 0 <= time.time() - int(stamp) <= 1800 or not message:
        return
    if db.execute(
        "select 1 from sync_config where key=? and value='1'", ("local.distill.off." + scope,)
    ).fetchone():
        return
    line = message.rsplit("\n", 1)[-1].strip()
    match = re.fullmatch(kind + r"[｜|]([^｜|]{2,16})[｜|]([^｜|]{8,100})", line)
    if (
        not match
        or not line.isprintable()
        or PRIVATE.search(line)
        or SECRET.search(line)
        or UNSAFE.search(line)
    ):
        return
    title, body = (v.strip() for v in match.groups())
    if not re.fullmatch(r"[\w .+-]{2,16}", title) or len(body) < 8 or body.endswith(("?", "？")):
        return
    if not any(digest(session + t)[:16] in keys for t in anchors(title + body)):
        return
    upsert_fact(db, scope, kind + "·" + title, body)
