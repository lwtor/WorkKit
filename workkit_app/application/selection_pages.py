"""Join unique source declarations with their UI consumers in the same revision."""

from pathlib import Path
from typing import Any, Iterator

from workkit_app.domain.identity import digest

ACTIONS = {
    "SEARCH": "搜索",
    "EXPLORE": "探索",
    "DOWNLOAD": "下载",
    "EXPORT": "导出",
    "IMPORT": "导入",
}


def pages(
    repo: str, rev: str, bindings: dict[str, Any], files: dict[str, Any]
) -> Iterator[dict[str, Any]]:
    declarations: dict[str, list[Any]] = {}
    for path, data in bindings.items():
        if path in files:
            for name, option, source, line, gate in data.get("filters", []):
                declarations.setdefault(name, []).append((path, option, source, line, gate))
    seen = set()
    for caller, data in bindings.items():
        if caller not in files:
            continue
        for name, subject, n in data.get("consumers", []):
            matches = declarations.get(name, [])
            if len(matches) != 1:
                continue
            path, option, source, line, gate = matches[0]
            action = ACTIONS.get(option, option)
            uid = "reader:" + repo + ":selection:" + digest(caller + "|" + name + "|" + subject)
            if uid in seen or caller == path:
                continue
            seen.add(uid)
            yield dict(
                id=uid,
                binding=True,
                selection=action,
                group="业务流程",
                title=subject + "的" + action + "筛选条件",
                aliases=subject,
                summary=f"从已安装列表中筛选{subject}。仅保留已启用、能力读取成功且支持{action}的条目。读取已安装列表抛出异常时按空列表处理。",
                detail=f"{Path(caller).name}:{n} 调用 {name}，同名实现位于 {Path(path).name}:{line}。{source}() 提供候选，第 {gate} 行起检查启用状态和 {option} 能力。静态线索，未验证运行时绑定或请求结果。",
                entries=[
                    dict(path=p, blob=files[p][0], name=name, line=i, symbols=[])
                    for p, i in [(caller, n), (path, line), (path, gate)]
                ],
                version=rev[:10],
                reviewed=False,
                stale=False,
            )
