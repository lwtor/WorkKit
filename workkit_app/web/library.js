const typeName = { skill: "Skill", rule: "个人规则", workflow: "工作流程" };
function filterBar(labels) {
  return (
    '<div class="between wrap"><div class="tabs">' +
    labels
      .map((x, i) =>
        btn(x, "filter:" + x, filter === x || (!filter && !i) ? "on" : ""),
      )
      .join("") +
    '</div><input type="search" id="q" aria-label="筛选当前列表" class="search" placeholder="搜索名称或内容" value="' +
    E(q) +
    '"></div><div id="results" class="gap"></div>'
  );
}
function results() {
  if (!$("results")) return;
  let arr = [],
    match = (x) => x.toLowerCase().includes(q.toLowerCase()),
    keep = (f) => !filter || filter == "全部" || filter === f;
  if (page() == "tasks") return taskResults();
  if (page() == "memory") return memoryResults();
  if (page() === "skills") {
    const identity = (key) => key.split("/").at(-1).split("@")[0].toLowerCase();
    const counts = new Map();
    for (const s of data.skills)
      counts.set(identity(s.key), (counts.get(identity(s.key)) || 0) + 1);
    data.skills.forEach((x, i) => {
      const source = x.key.split("/")[0];
      const multiple = counts.get(identity(x.key)) > 1;
      if (
        (keep(source) || (filter === "同名" && multiple)) &&
        match(x.key + " " + x.intro)
      )
        arr.push(
          listrow(
            "skill",
            x.key,
            x.intro || "暂无简介",
            (multiple ? pill("同名", "warn") : "") +
              pill(
                source +
                  (["系统", "插件缓存"].includes(source) ? " · 只读" : ""),
                "neutral",
              ) +
              btn("详情", "skill:" + i, "thin"),
            "purple",
          ),
        );
    });
  }
  if (page() == "assets")
    data.assets.forEach((x, i) => {
      let kind = x.key.split("/")[0];
      if (keep(typeName[kind]) && match(x.key + x.intro))
        arr.push(
          listrow(
            kind === "workflow" ? "flow" : kind === "rule" ? "rule" : "skill",
            x.key,
            (x.follow ? "跟踪来源 · " : "") + x.intro,
            pill(x.state, x.state === "已同步" ? "" : "warn") +
              btn("管理", "asset:" + i, "thin"),
            "blue",
          ),
        );
    });
  $("results").innerHTML =
    "<small>共 " +
    arr.length +
    " 项</small>" +
    arr.join("") +
    (arr.length
      ? ""
      : q || filter
        ? blank("没有匹配的记录") + btn("清除筛选", "clear")
        : blank(
            page() === "skills"
              ? "未发现技能，请检查宿主的 skills 目录和 SKILL.md 文件。"
              : "暂无共享能力，可从本机技能导入。",
          ));
}
