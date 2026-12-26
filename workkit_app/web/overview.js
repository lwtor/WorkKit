function nav() {
  if (data.localOnly) pages.devices[0] = "本机设置";
  let counts = {
    memory: data.memoryTotal,
    assets: data.assets.length,
    skills: data.skills.length,
  };
  counts.tasks = data.activeCount;
  $("nav").innerHTML = sections
    .map(([group, keys]) => {
      const links = keys
        .filter(available)
        .map((key) => {
          const [label, icon] = pages[key];
          const active = key === page() ? 'class="on" aria-current="page"' : "";
          return `<button data-a="go:${key}" ${active}>${ic(icon)}${label}${key in counts ? "<em>" + counts[key] + "</em>" : ""}</button>`;
        })
        .join("");
      return links && group
        ? '<div class="label">' + group + "</div>" + links
        : links;
    })
    .join("");
  $("foot").innerHTML =
    '<button data-a="go:devices">' +
    ic("pc") +
    '<div class="grow line" style="text-align:left">' +
    E(data.alias) +
    "<br><small>本机 · v" +
    E(data.ver) +
    "</small></div></button>";
  $("crumb").textContent = pages[page()][0];
  document.title = pages[page()][0] + " · WorkKit";
  $("refresh").innerHTML = ic("sync", 14) + "刷新";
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
function home() {
  let { sum, ratio, total } = totals(),
    d = data,
    rec = d.memories.slice(0, 3),
    installed = Object.values(d.hooks).filter((x) => x === 1).length;
  return (
    welcome(d) +
    '<div class="col">' +
    firstSteps() +
    resumePanel() +
    '<div class="cards">' +
    card(
      "brain",
      "本地记忆",
      N(d.memoryTotal),
      d.localOnly ? "偏好与任务历史" : d.shares.length + " 条跨设备记录",
    ) +
    (d.localOnly
      ? card(
          "cube",
          "本机 Skills",
          N(d.skills.length),
          "含系统和插件缓存",
          "blue",
        )
      : card(
          "cube",
          "共享能力",
          N(d.assets.length),
          d.skills.length + " 个本机 Skills",
          "blue",
        )) +
    card(
      "chart",
      "近 " + days + " 天 Token",
      d.stats.ready ? short(total) : "…",
      N(sum("calls")) + " 次模型调用",
      "purple",
    ) +
    card(
      "clock",
      "输入缓存命中率",
      ratio,
      short(sum("cached")) + " 已缓存输入",
      "sand",
    ) +
    '</div><div class="split">' +
    chart() +
    (d.localOnly ? localSummary() : syncPanel()) +
    '</div><div class="split">' +
    panel(
      "最近记忆",
      rec.map((x, i) => memRow(x, i)).join("") || blank("还没有本地记忆"),
      btn("查看全部", "go:memory", "link", "arrow"),
    ) +
    panel(
      "本机环境",
      listrow("pc", d.alias, d.system + " · 本机", pill("当前设备")) +
        listrow(
          "skill",
          "Codex 接入",
          installed + " / 3 个钩子已配置",
          btn("详情", "go:devices", "link"),
          "blue",
        ) +
        (d.localOnly
          ? ""
          : listrow(
              "up",
              "WorkKit v" + d.ver,
              d.updates ? "自动升级已开启" : "自动升级未开启",
              btn("管理", "go:updates", "link"),
              "purple",
            )),
    ) +
    "</div></div>"
  );
}

function welcome(d) {
  const date = new Intl.DateTimeFormat("zh-CN", {
    month: "long",
    day: "numeric",
    weekday: "long",
  }).format(new Date());
  return `<header class="welcome">
    <svg viewBox="0 0 480 176" aria-hidden="true" preserveAspectRatio="xMaxYMid slice">
      <defs><pattern id="grid" width="24" height="24" patternUnits="userSpaceOnUse"><circle cx="1" cy="1" r="1" fill="#c5eee0" opacity=".4"/></pattern></defs>
      <rect width="480" height="176" fill="url(#grid)"/>
      <circle cx="354" cy="73" r="42" fill="#ffda96"/>
      <path d="M0 175Q65 140 138 144T288 94T480 67V176H0" fill="#499b8e"/>
      <path d="M0 168Q137 177 202 119T352 114T480 82V176H0" fill="#246c64"/>
      <path d="M0 176Q76 99 229 145T480 103V176H0" fill="#124b49"/>
      ${Array.from({ length: 10 }, (_, i) => `<path d="M80 180Q180 ${65 + i * 6} 294 ${124 + i * 6}T490 ${92 + i * 6}" fill="none" stroke="#a5e7ca" opacity=".34"/>`).join("")}
    </svg>
    <div><small>${E(date)}　 /　${d.localOnly ? "仅本机工作台" : "个人工作空间"}</small>
    <h1>${d.activeCount || d.runs.open.length ? "继续上次的工作" : "开始今天的工作"}</h1>
    <div class="row wrap">${btn("新建流程", "newrun", "", "plus")}${btn("新增记忆", "newmem", "", "brain")}${btn("查看任务", "go:tasks", "", "arrow")}</div></div>
  </header>`;
}

function firstSteps() {
  if (
    data.activeCount ||
    data.runs.open.length ||
    data.runs.closed.length ||
    data.memoryTotal
  )
    return "";
  return panel(
    "初次使用",
    '<div class="starter">在项目的 Codex 会话发送 <b>新建任务：周报</b>，再单独发送 <b>下一步：核对数据</b>。回到这里刷新，即可看到接续指令。</div><div class="row wrap">' +
      btn("核对接入", "go:devices") +
      btn("试用流程模板", "newrun") +
      btn("新增本机偏好", "newmem") +
      "</div>",
  );
}
