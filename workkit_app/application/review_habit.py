"""One narrowly defined, reversible planning preference. No transcript storage."""

import re
import time
from sqlite3 import Connection

from workkit_app.domain.identity import digest
from workkit_app.infrastructure.repository_identity import repository_key

PREFIX = "local.review.v1."
RULE = "先出方案，确认后再实施"
YES = re.compile(
    r"(?:这个项目|本项目)?(?:以后|默认|每次(?:需求)?都?)?(?:需要|请|要)?先(?:出|给出|提供|写)(?:技术)?方案[，,、 ]*(?:等(?:待)?我?)?确认后再(?:实施|开发|编码|落地代码|写代码)[。！!]?"
)
NO = re.compile(
    r"(?:这个项目|本项目)?(?:以后|默认)?(?:不用|不需要|无需)(?:等我确认|先出方案|先给方案|先评审)(?:[，,]?直接(?:做|开发|实施))?[。！!]?"
)
REQUEST = re.compile(
    r"^(?:请|帮我|请帮我|给我|我们|现在|想要|我想|需要|在本项目中){0,3}(?:开发|实现|重构|新增|增加|改造|添加|设计并实现).{2,100}$"
)
SPECIFIC = re.compile(
    r"方案|确认|评审|直接|先|无需|不用|不要|自己|自行|自主|继续|只[做看需]|[?？]|例如|假设|如果|说明|解释|示例|测试用例|偏好|记忆|错别字|文案|拼写|注释|颜色|小改|按钮文字"
)
HINT = "流程建议：若需求涉及实质性改动且用户没有指定流程，可顺口问「这次需要先出方案，等你确认后再实施吗？」小改动跳过。不要询问是否保存偏好。"
DEFAULT = "以往多个项目倾向先出方案，确认后再实施。仅作为较大改动的可覆盖默认做法，当前要求优先。"


def put(db: Connection, key: str, value: str) -> None:
    db.execute("insert or replace into sync_config values(?,?)", (PREFIX + key, value))


def setting(db: Connection, key: str) -> str:
    row = db.execute("select value from sync_config where key=?", (PREFIX + key,)).fetchone()
    return str(row[0]) if row else ""


def control(db: Connection, prompt: str) -> bool:
    choice = prompt.rstrip("。！!")
    if choice in ("别再问我是否先出方案", "关闭跨项目方案建议", "开启跨项目方案建议"):
        put(db, "off", "" if choice.startswith("开启") else "1")
        return True
    return False


def observe(db: Connection, scope: str, cwd: str, body: str) -> None:
    if scope == "global" or not (YES.fullmatch(body) or NO.fullmatch(body)):
        return
    repo = repository_key(cwd)
    if repo:
        put(db, "vote." + digest(scope + "|" + body), repo)


def suggest(db: Connection, scope: str, cwd: str, prompt: str) -> str:
    if not REQUEST.fullmatch(prompt) or SPECIFIC.search(prompt) or setting(db, "off"):
        return ""
    votes: set[str] = set()
    exceptions: set[str] = set()
    rows = db.execute("""select scope,body from events where kind='pref' and sid='policy'
        and id not in (select hidden from inactive_prefs)
        and (body like '%方案%' or body like '%评审%' or body like '%直接%' or body like '%确认%')""")
    for origin, body in rows:
        if origin in (scope, "global"):
            return ""
        if YES.fullmatch(body) or NO.fullmatch(body):
            vote = setting(db, "vote." + digest(origin + "|" + body))
            if vote:
                (votes if YES.fullmatch(body) else exceptions).add(vote)
    votes -= exceptions
    if len(votes) < 2:
        return ""
    repo = repository_key(cwd)
    if not repo or repo in votes or repo in exceptions:
        return ""
    if len(votes) >= 3 and not exceptions:
        return DEFAULT
    now = int(time.time())
    key = "asked." + repo
    last = setting(db, key)
    if last.isdecimal() and now - int(last) < 30 * 86400:
        return ""
    put(db, key, str(now))
    return HINT


# A short answer is meaningful only after an actual, unambiguous assistant question.
QUESTION = re.compile(
    r"[^？?\n]{0,48}先(?:出|给出|提供|写)(?:技术)?方案[，,、 ]*(?:等(?:待)?你?)?确认后再(?:实施|开发|编码|落地代码|写代码)吗[？?]"
)
ANSWER = {
    "以后都这样": RULE,
    "以后都按这个流程": RULE,
    "这个项目以后都这样": RULE,
    "本项目以后都这样": RULE,
    "这个项目不用": "本项目不用先出方案",
    "这个项目以后不用": "本项目不用先出方案",
}


def pending(db: Connection, session: str, state: str) -> None:
    now = int(time.time())
    db.execute(
        "delete from sync_config where key glob ? and cast(value as integer) < ?",
        (PREFIX + "dialog.*", now - 1800),
    )
    put(db, "dialog." + session, f"{now}:{state}")


def consume(db: Connection, session: str) -> str:
    key = "dialog." + session
    value = setting(db, key)
    if value:
        db.execute("delete from sync_config where key=?", (PREFIX + key,))
    stamp, _, state = value.partition(":")
    return (
        state
        if stamp.isdecimal() and len(stamp) < 13 and 0 <= int(time.time()) - int(stamp) <= 1800
        else ""
    )


def assistant_reply(db: Connection, session: str, message: str) -> None:
    if (
        setting(db, "dialog." + session).endswith(":suggested")
        and consume(db, session) == "suggested"
    ):
        if QUESTION.fullmatch(message) and not re.search(
            "不用|不需要|不要|是否不|还是|或|例如|假设", message
        ):
            pending(db, session, "asked")


def reply(db: Connection, session: str, prompt: str) -> str:
    if consume(db, session) != "asked" or setting(db, "off"):
        return ""
    answer = prompt.rstrip("。！!")
    if answer in ("别再问了", "别再问我了", "以后别问了"):
        put(db, "off", "1")
    return ANSWER.get(answer, "")
