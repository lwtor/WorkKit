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
  if (page() == "skills")
    data.skills.forEach((x, i) => {
      if (keep(x.key.split("/")[0]) && match(x.key + x.intro))
        arr.push(
          listrow(
            "skill",
            x.key,
            x.intro,
            pill("本机", "neutral") + btn("详情", "skill:" + i, "thin"),
            "purple",
          ),
        );
    });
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
      : blank(q || filter ? "没有匹配的记录" : "暂无内容，可从右上角添加"));
}
