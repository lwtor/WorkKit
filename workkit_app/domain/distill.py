"""Conservative offline extraction. Output is built exclusively from known labels."""

import re

from workkit_app.domain.privacy import PRIVATE, SECRET

TECH = {
    "数据库": "SQLite PostgreSQL MySQL MariaDB MongoDB DuckDB",
    "缓存": "Redis Memcached",
    "前端": "Vue React Svelte Angular Nuxt Next.js",
    "后端": "FastAPI Flask Django SpringBoot NestJS",
    "测试框架": "pytest Jest Vitest JUnit",
    "包管理器": "pnpm npm yarn uv Poetry",
    "开发语言": "Python Kotlin Swift TypeScript Java Go Rust Dart",
    "消息队列": "Kafka RabbitMQ",
}
VALUES = {
    value.lower(): (field, value) for field, values in TECH.items() for value in values.split()
}
VALUES.update(
    {
        "postgres": ("数据库", "PostgreSQL"),
        "vue.js": ("前端", "Vue"),
        "sqlite3": ("数据库", "SQLite"),
    }
)
ROLES = {
    "数据库": "数据库",
    "本地数据库": "数据库",
    "主数据库": "数据库",
    "数据存储": "数据库",
    "存储层": "数据库",
    "缓存层": "缓存",
    "后端框架": "后端",
    "前端框架": "前端",
    "单元测试": "测试框架",
    "测试": "测试框架",
    **{field: field for field in TECH},
}
ROLE = "|".join(ROLES)
PROJECT = r"(?:我们(?:的)?(?:这个项目|项目)?|本项目|这个项目|当前项目|项目)"
VERB = r"(?:选择了?|用的是|采用了?|使用了?|改用了?|改为了?|选用|定为|换成了?|改成了?|切换到|迁移到|用|是)"
VALUE = r"[a-zA-Z][a-zA-Z0-9.]{0,25}"
CHOICE = re.compile(
    rf"(?P<project>{PROJECT})?(?P<when>现在|目前|已经|已|最终)?(?:的|把)?(?P<role>{ROLE})?"
    rf"(?:现在|目前|已经|已|最终|统一|这边|还是)?(?P<decision>决定|确定|确认)?(?:统一|就)?"
    rf"(?:从(?P<old>{VALUE}))?(?P<verb>{VERB})(?P<value>{VALUE})"
    rf"(?:(?:来?作为|做|用于)(?:本项目的?|项目的?)?(?P<target>{ROLE}))?(?:开发|编写)?了?"
)
SKIP = re.compile(
    r"不保存|不要写入|不要学习|别记录|不要存储|不需要记|不需要保存|不需要记录|请勿|仅限|本次|这次|暂且|临时|可不可以|能不能|不再|取消|暂用|暂不|但|尚未|将要|是否|文案|模拟|其他项目|另一个项目|别的项目|不对|不是真的|不要提炼|不要记录|忽略|举例|例如|比如|示例|测试用例|假设|假如|如果|考虑|试试|或许|暂[时定]|计划|可能|建议|准备|打算|倾向|希望|以后|将来|待定|讨论|不确定|是否|不要保存|别记|不记录|不保存|别保存|不要存|不必记|不用记|只用本次|只根据本次|翻译|改写|润色|引用|以下|原文|之前|原来|曾经|过去|并非|不是|反悔|说错|撤回|[‘’“”「」`<>\x22]"
)
REASONS = {
    "为了支持离线使用": "支持离线使用",
    "为了离线使用": "支持离线使用",
    "为了减少依赖": "减少依赖",
    "为了降低部署成本": "降低部署成本",
    "因为不想引入额外服务": "避免额外服务",
    "为了简化部署": "简化部署",
    "为了支持并发写入": "支持并发写入",
}
REMEDIES = {
    "开启WAL模式": "开启 WAL 模式",
    "启用WAL": "开启 WAL 模式",
    "增加索引": "增加索引",
    "加了索引": "增加索引",
    "升级依赖": "升级依赖",
    "清理缓存": "清理缓存",
    "升级Gradle": "升级 Gradle",
    "调整超时时间": "调整超时时间",
}
ISSUES = "数据库锁定|数据库锁|慢查询|构建失败|编译失败|请求超时|登录失败|缓存失效"
FIX = re.compile(
    rf"(?:我们)?(?P<action>{'|'.join(REMEDIES)})(?:之?后|解决了|修复了)(?P<issue>{ISSUES})(?:的?问题)?(?:已经|已)?(?:解决了?|修复了?|消失了)?"
)


CONSTRAINTS = {
    "本项目必须支持离线使用": ("约束·网络", "必须支持离线使用"),
    "项目必须支持离线运行": ("约束·网络", "必须支持离线运行"),
    "这个项目必须支持离线使用": ("约束·网络", "必须支持离线使用"),
    "本项目不允许引入第三方依赖": ("约束·依赖", "不允许引入第三方依赖"),
    "本项目禁止引入第三方依赖": ("约束·依赖", "不允许引入第三方依赖"),
    "本项目不允许上传用户数据": ("约束·隐私", "不允许上传用户数据"),
}
MIN_VERSION = re.compile(
    r"(?:这个项目|本项目|项目)?(?:最低支持|至少需要|最低要求)(Python|Android|iOS|Java)([0-9]{1,2}(?:\.[0-9]{1,2}){0,2})"
)


def parse(clause: str) -> tuple[str, str] | None:
    choice = re.fullmatch(
        rf"(?:那就|那我们就|就决定|最终决定)(?:使用|用|采用|选)({VALUE})吧?", clause
    )
    if choice:
        return VALUES.get(choice[1].lower())
    if clause in CONSTRAINTS:
        return CONSTRAINTS[clause]
    version = MIN_VERSION.fullmatch(clause)
    if version:
        return "约束·" + version[1], "最低版本 " + version[2]
    fix = FIX.fullmatch(clause)
    if fix and ("解决" in clause or "修复" in clause or "消失了" in clause):
        return "经验·" + fix["issue"], REMEDIES[fix["action"]] + "后已解决"
    m = CHOICE.fullmatch(clause)
    if not m:
        return None
    if clause.startswith(("把", "的")) or (
        m["role"]
        and m["verb"].startswith(("换成", "改成", "改用", "切换到", "迁移到"))
        and not re.search(r"已|现在|目前|最终", clause)
        and "了" not in clause
        and not m["decision"]
    ):
        return None
    if not (m["project"] or m["role"] or m["decision"]):
        return None
    item = VALUES.get(m["value"].lower())
    if not item:
        return None
    field, value = item
    if any(k and ROLES[k] != field for k in (m["role"], m["target"])):
        if field == "开发语言" and (m["role"] or m["target"]) in ("前端", "后端"):
            field = (m["role"] or m["target"]) + "语言"
        else:
            return None
    if m["old"] and VALUES.get(m["old"].lower(), ("", ""))[0] != field:
        return None
    return field, value


def distill(text: str) -> dict[str, str]:
    if (
        not 4 <= len(text) <= 800
        or SECRET.search(text)
        or PRIVATE.search(text)
        or SKIP.search(text)
    ):
        return {}
    compact = re.sub(r"[ \t]+", "", text)
    result: dict[str, str] = {}
    for sentence in re.split(r"[。！!；;\n]", compact):
        if not sentence or re.search(r"[？?]|吗$|呢$", sentence):
            continue
        clauses = re.split("[，,]", sentence)
        reason = next((REASONS[c] for c in clauses if c in REASONS), "")
        parsed = [(c, parse(c)) for c in clauses]
        matches = [item for _, item in parsed if item]
        if any(
            not item
            and c not in REASONS
            and not c.startswith(("请帮我", "帮我", "接下来请", "麻烦你"))
            for c, item in parsed
        ):
            continue
        for field, value in matches:
            previous = result.get(field, "")
            if previous and previous.split("（")[0] != value:
                return {}
            if previous and not reason:
                continue
            result[field] = value + ("（" + reason + "）" if reason and len(matches) == 1 else "")
    return result


REQUIREMENT_LABEL = "需求记录，交付状态待核对"


def evidence_label(body: str) -> str:
    """Describe what a note supports without inferring release or test status."""
    field, sep, conclusion = body.partition("：")
    if not sep:
        return ""
    category = field.partition("·")[0]
    if category not in {"项目决策", "项目知识", "开发经验", "需求与决策", "约束", "决策"}:
        return ""
    if re.match(
        r"^(?:用户|本项目|项目)?(?:要求|希望|期望|计划|拟将|需要|应当|必须)", conclusion.strip()
    ):
        return REQUIREMENT_LABEL
    if category in {"项目决策", "决策", "约束"}:
        return "决策依据，不代表已实现"
    if category == "需求与决策":
        return "会话整理，交付状态待核对"
    if category == "开发经验":
        return "历史经验，非本轮复测"
    return ""
