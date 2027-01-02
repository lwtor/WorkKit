function nav() {
  const name = currentProject()?.name;
  const routes = [["home","首页"],["projects","我的项目"],["assets","能力库"],["flows","工作流"],["memory","个人记忆"],["manage","系统设置"]];
  const selected = page()==="reader" ? "projects" : page();
  $("nav").innerHTML = routes.map(([id,label]) =>
    `<a href="#${id}" ${id===selected?'aria-current="page"':""}>${ic(pages[id][1],17)}${label}</a>`).join("");
  document.body.classList.toggle("inProject",!!name);
  $("version").textContent = "WorkKit  " + data.ver;
  const label = name
    ? "在项目中搜索"
    : lightPage()
      ? "查找项目"
      : "查找设置与工具";
  $("find").setAttribute("aria-label", label);
  $("find").innerHTML =
    ic("search", 16) +
    '<span class="hide">' +
    label +
    '</span><kbd class="hide">' +
    (/Mac/.test(navigator.platform) ? "⌘ K" : "Ctrl K") +
    "</kbd>";
  document.title = (name || pages[page()][0]) + " · WorkKit";
  document.body.dataset.page = page();
}
function runtimeStatus(){
  const runs=data.learning.runs, latest=runs[0];
  return `<section class="record"><div class="between wrap"><h2>运行状态</h2><strong>WorkKit ${E(data.ver)}</strong></div>
  <p>Codex Hook　${Object.entries(data.hooks).map(([k,n])=>E(k)+" × "+N(n)).join(" · ")||"未检测到配置"}</p>
  ${hookReceipt()}
  <p><a href="#learning">自动整理 →</a>　${data.learning.busy?"处理中":"当前空闲"} · 今日记录 ${N(data.learning.spent)} Token</p>
  <p>最近处理　${latest?date(latest.created)+" · "+E(latest.status):"没有模型用量记录"}</p>
  <p>跨端同步　${data.localOnly?"本机模式":data.paused?"已暂停":E(data.last||"未记录成功时间")+" · 待同步 "+N(data.pending)}</p>
  ${data.error||data.updateError?note(String(data.error||data.updateError)):""}</section>`;
}
function manage() {
  return (
    '<div class="personal"><h1>系统设置</h1>'+runtimeStatus()+'<div class="directory">' +
    sections
      .map(
        ([label, keys]) =>
          "<section><h2>" +
          label +
          "</h2>" +
          keys
            .filter(available)
            .map(
              (key) =>
                `<button data-a="go:${key}">${ic(pages[key][1])}<span>${pages[key][0]}</span>${ic("arrow", 15)}</button>`,
            )
            .join("") +
          "</section>",
      )
      .join("") +
    '</div><div class="shortcuts">' +
    btn("管理项目列表", "manageProjects") +
    btn("历史会话", "archive") +
    btn("提示语示例", "prompts") +
    "</div></div>"
  );
}
function title(desc, actions = "") {
  return (
    '<div class="between heading"><div><h1>' +
    pages[page()][0] +
    "</h1><p>" +
    E(desc) +
    '</p></div><div class="row wrap">' +
    actions +
    "</div></div>"
  );
}
function card(icon, label, val, desc, col = "") {
  return (
    '<div class="card"><div class="between"><span class="sub">' +
    E(label) +
    "</span>" +
    ico(icon, col) +
    "</div><b>" +
    E(val) +
    "</b><small>" +
    E(desc) +
    "</small></div>"
  );
}
function range() {
  return (
    '<select class="thin" id="range" aria-label="统计周期">' +
    [7, 14, 30]
      .map(
        (x) =>
          "<option " +
          (x === days ? "selected" : "") +
          ' value="' +
          x +
          '">近 ' +
          x +
          " 天</option>",
      )
      .join("") +
    "</select>"
  );
}
function totals() {
  let a = (data.stats.days || []).slice(-days),
    sum = (k) => a.reduce((acc, r) => acc + (r[k] || 0), 0);
  return {
    a,
    sum,
    total: sum("input") + sum("output"),
    ratio: sum("input")
      ? ((sum("cached") * 100) / sum("input")).toFixed(1) + "%"
      : "—",
  };
}
function chart() {
  const { a, total } = totals();
  let max = Math.max(1, ...a.map((x) => (x.input || 0) + (x.output || 0)));
  let body =
    '<div class="legend"><span><i style="background:#128778"></i>输入</span><span><i style="background:#8d98ef"></i>输出</span><span style="margin-left:auto">' +
    N(total) +
    ' Token</span></div><div class="bars">';
  for (let i = 0; i < 5; i++)
    body +=
      '<div class="gridline" style="bottom:' +
      i * 25 +
      '%"><span>' +
      short(Math.round((max * i) / 4)) +
      "</span></div>";
  body +=
    a
      .map(
        (x, i) =>
          '<div class="bar" title="' +
          x.day +
          " · 输入 " +
          N(x.input) +
          " · 输出 " +
          N(x.output) +
          '"><i style="height:' +
          ((x.output || 0) * 100) / max +
          '%;background:#8d98ef;border-radius:5px 5px 0 0"></i><i style="height:' +
          ((x.input || 0) * 100) / max +
          '%;background:#128778"></i>' +
          (i % Math.ceil(days / 7) == 0 || i == a.length - 1
            ? "<span>" + x.day.slice(5).replace("-", "/") + "</span>"
            : "") +
          "</div>",
      )
      .join("") + "</div>";
  return panel(
    "Token 使用趋势",
    data.stats.ready
      ? body
      : blank(data.stats.error ? "日志读取失败" : "正在本机统计 Codex 日志…"),
    range(),
  );
}

function syncState() {
  return data.error
    ? "上次失败"
    : !data.repo
      ? "尚未绑定"
      : data.paused
        ? "自动同步已暂停"
        : data.pending
          ? "等待上传"
          : !data.last
            ? "尚未同步"
            : Date.now() / 1000 - data.last > 600
              ? "等待刷新"
              : "同步正常";
}
function syncPanel() {
  let status = syncState(),
    conflicts =
      data.assets.filter((x) => x.state == "冲突").length +
      data.shares.filter((x) => x.versions.length > 1).length;
  return panel(
    "同步状态",
    '<div class="gap row">' +
      ico("sync") +
      '<div class="grow line"><h3>' +
      E(data.repo || "尚未绑定") +
      "</h3><small>GitHub 私库 · 加密传输</small></div></div>" +
      kv("上次成功", date(data.last)) +
      kv("待上传记录", data.pending + " 条") +
      kv(
        "能力副本待处理",
        data.assets.filter((x) => x.state != "已同步").length + " 项",
      ) +
      kv("冲突", conflicts + " 项") +
      btn("立即同步", "sync", "full gap", "sync"),
    pill(status, status == "同步正常" ? "" : "warn"),
  );
}

function guide() {
  return data.localOnly
    ? localHome()
    : title("常用操作", btn("提示语示例", "prompts")) +
        archivePanel() +
        templatePanel();
}
function templateHint(key) {
  return (
    {
      handoff: "让接手的人知道目标、现状和下一步",
      release: "发布前核对版本、测试结果和风险",
      review: "检查改动并记录问题和验证结果",
      weekly: "把本周成果、问题和计划整理成周报",
    }[key] || "预览步骤后决定是否启动"
  );
}
function templatePanel() {
  return panel(
    "内置模板",
    '<div class="workspaceOptions">' +
      data.starters
        .map((x) =>
          workspaceOption(
            "flow",
            x.name + " · " + x.count + " 步",
            templateHint(x.key),
            "builtin:" + x.key,
          ),
        )
        .join("") +
      "</div>",
  );
}
function skillShortcuts() {
  const recent = data.skills
    .map((s, i) => ({ s, i }))
    .filter(({ s }) => s.favorite || s.uses)
    .sort((a, b) => (b.s.uses || 0) - (a.s.uses || 0));
  return panel(
    "收藏与常用技能",
    '<div class="row wrap gap">' +
      (recent
        .slice(0, 6)
        .map(({ s, i }) => btn(s.key.split("/").pop(), "skill:" + i, "thin"))
        .join("") || note("收藏技能或记录使用后，可从这里快速打开。")) +
      "</div>",
    btn("浏览技能 · " + data.skills.length, "go:skills", "link"),
  );
}
function localLibrary() {
  return (
    title(
      "技能帮你写出给 Codex 的请求，流程模板帮你逐步记录工作。",
      btn("浏览全部技能", "go:skills", "primary"),
    ) +
    skillShortcuts() +
    templatePanel() +
    panel(
      "个人偏好",
      btn("查看记忆 · " + data.memoryTotal, "go:memory") +
        btn("新增本机偏好", "newmem"),
    )
  );
}
