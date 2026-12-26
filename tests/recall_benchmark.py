"""Small deterministic top-one relevance checks. Synthetic fixtures only."""

from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from workkit_app.application import sessions
from workkit_app.infrastructure.database import connect

CASES = [
    ("生成月度工作总结", "月报突出成果", ["周报突出成果"]),
    ("项目周报", "周报放结论", ["周报全局格式"]),
    ("整理日报", "日报项目风险", [f"日报模板{i}" for i in range(12)]),
    ("Python", "Python 使用类型标注", ["Java 使用类型标注"]),
    ("周报", "周报列出风险", ["周报先写成果"]),
    ("整理 预算", "年度预算保留两位", ["预算保留四位"]),
    ("准备发布说明", "发布说明先列功能", ["发布版本说明"]),
    ("季度工作总结", "季报按业务分类", ["周报先写风险"]),
    ("API", "API 文档附示例", ["README 要简洁"]),
    ("周度工作总结", "周报先写业务成果", ["日报写明风险"]),
]


def measure():
    hits = []
    for query, expected, others in CASES:
        with TemporaryDirectory() as tmp, closing(connect(Path(tmp))) as db:
            with db:
                sessions.save(db, "project", "policy", "pref", expected)
                for text in others:
                    sessions.save(db, "global", "policy", "pref", text)
                sessions.save(db, "foreign", "policy", "pref", query + "外部内容")
            results = sessions.preferences(db, "project", query)
            assert all("外部内容" not in s for s in results)
            hits.append(bool(results and results[0].endswith(expected)))
    return hits


if __name__ == "__main__":
    scores = measure()
    print(
        sum(scores),
        "/",
        len(scores),
        "misses",
        [case[0] for case, hit in zip(CASES, scores) if not hit],
    )
