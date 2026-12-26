const $ = (id) => document.getElementById(id),
  E = (x) =>
    String(x ?? "").replace(
      /[&<>"']/g,
      (z) =>
        ({
          "&": "&amp;",
          "<": "&lt;",
          ">": "&gt;",
          '"': "&quot;",
          "'": "&#39;",
        })[z],
    ),
  N = (n) => Number(n || 0).toLocaleString("en-US"),
  short = (n) =>
    n >= 1e9
      ? (n / 1e9).toFixed(2) + "B"
      : n >= 1e6
        ? (n / 1e6).toFixed(2) + "M"
        : n >= 1e3
          ? (n / 1e3).toFixed(1) + "K"
          : N(n),
  date = (t) =>
    +t
      ? new Date(t * 1000).toLocaleString("zh-CN", {
          month: "numeric",
          day: "numeric",
          hour: "2-digit",
          minute: "2-digit",
        })
      : "暂无记录";
const paths = {
  home: "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  brain:
    "M12 6a4 4 0 0 0-8 1 5 5 0 0 0 0 9 4 4 0 0 0 8 2V6a4 4 0 0 1 8 1 5 5 0 0 1 0 9 4 4 0 0 1-8 2M7 9l2 2m-3 5 3-2m8-5-2 2m3 5-3-2",
  cube: "M12 2 3 7v10l9 5 9-5V7z M3 7l9 5 9-5m-9 5v10M7 5l9 5",
  flow: "M3 3h7v6H3z M14 15h7v6h-7z M7 9v6q0 3 3 3h4 M14 6h4v5",
  pc: "M3 4h18v13H3z M12 17v4m-5 0h10",
  sync: "M3 11a9 9 0 0 1 15-6l3 3m0-6v6h-6M21 13A9 9 0 0 1 6 19l-3-3m0 6v-6h6",
  up: "M12 16V3m-6 6 6-6 6 6M4 16v5h16v-5",
  chart: "M4 21V10m6 11V3m6 18V7m5 14v-5",
  rule: "M4 4h16v16H4zM8 9h8M8 13h8M8 17h4",
  clock: "M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0M12 6v6l4 2",
  skill: "M12 2l3 7 7 3-7 3-3 7-3-7-7-3 7-3z",
  plus: "M12 4v16M4 12h16",
  arrow: "M5 12h14m-6-6 6 6-6 6",
  close: "M6 6l12 12M18 6 6 18",
};
function ic(k, n = 18) {
  return (
    '<svg width="' +
    n +
    '" height="' +
    n +
    '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    paths[k] +
    '"/></svg>'
  );
}
const ico = (k, c = "") => '<span class="ico ' + c + '">' + ic(k) + "</span>",
  pill = (s, c = "") => '<span class="pill ' + c + '">' + E(s) + "</span>",
  btn = (s, a, c = "", k = "") =>
    '<button data-a="' +
    E(a) +
    '" class="' +
    c +
    '">' +
    (k ? ic(k, 15) : "") +
    E(s) +
    "</button>",
  kv = (n, v) =>
    '<div class="between kv"><span>' +
    E(n) +
    "</span><strong>" +
    E(v) +
    "</strong></div>",
  note = (s) => '<div class="notice">' + E(s) + "</div>",
  blank = (s) => '<div class="empty">' + E(s) + "</div>",
  panel = (title, body, side = "") =>
    '<section class="panel"><div class="between"><h2>' +
    E(title) +
    "</h2>" +
    side +
    "</div>" +
    body +
    "</section>",
  listrow = (icon, name, sub, side = "", col = "") =>
    '<div class="row item">' +
    ico(icon, col) +
    '<div class="grow"><b>' +
    E(name) +
    "</b><p>" +
    E(sub) +
    "</p></div>" +
    side +
    "</div>";
let data,
  days = 7,
  q = "",
  filter = "",
  timer,
  jobTimer,
  dialogFn;
const pages = {
  home: ["概览", "home"],
  memory: ["记忆中心", "brain"],
  tasks: ["项目任务", "flow"],
  flows: ["流程记录", "chart"],
  assets: ["能力库", "cube"],
  skills: ["本机 Skills", "skill"],
  devices: ["设备管理", "pc"],
  sync: ["数据同步", "sync"],
  updates: ["版本更新", "up"],
  tokens: ["Token 用量", "chart"],
};
const available = (key) =>
  Object.hasOwn(pages, key) &&
  (!data?.localOnly || !["sync", "updates", "assets"].includes(key));
const page = () =>
  available(location.hash.slice(1)) ? location.hash.slice(1) : "home";
async function api(op, args = {}) {
  const res = await fetch("/api", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-WorkKit": "__TOKEN__" },
    body: JSON.stringify({ ...args, op }),
  });
  const x = await res.json();
  if (x.error && op != "state") throw Error(x.error);
  if (!res.ok) throw Error(x.error);
  return x;
}
function toast(s) {
  $("toast").hidden = false;
  $("toast").textContent = s;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 3500);
}
function err(e) {
  if ($("modal").open) $("error").textContent = e.message;
  else toast(e.message);
}
async function refresh() {
  data = await api("state");
  render();
  if (data.job.op && !data.job.done) watch();
}
async function run(op, args = {}) {
  const r = await api(op, args);
  $("modal").close();
  toast(r.queued ? "操作已提交，正在执行…" : "已保存");
  await refresh();
}
function watch() {
  clearTimeout(jobTimer);
  jobTimer = setTimeout(async () => {
    try {
      await refresh();
      let j = data.job;
      if (j.done)
        toast(
          j.ok
            ? j.result === "up-to-date"
              ? "已是最新版本"
              : "操作完成"
            : "未完成，请检查网络、权限或运行状态",
        );
    } catch (e) {
      err(e);
    }
  }, 1800);
}
function nav() {
  if (data.localOnly) pages.devices[0] = "本机设置";
  let counts = {
    memory: data.memoryTotal,
    assets: data.assets.length,
    skills: data.skills.length,
  };
  $("nav").innerHTML = Object.entries(pages)
    .filter(([k]) => available(k))
    .map(
      ([key, [label, icon]]) =>
        (key == "memory"
          ? '<div class="label">工作空间</div>'
          : key == "devices"
            ? '<div class="label">系统管理</div>'
            : "") +
        '<button data-a="go:' +
        key +
        '" class="' +
        (key == page() ? "on" : "") +
        '">' +
        ic(icon) +
        label +
        (key in counts ? "<em>" + counts[key] + "</em>" : "") +
        "</button>",
    )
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
let taskRows = [],
  currentTask;
const timeLabel = (ms) =>
  ms
    ? new Date(ms).toLocaleString("zh-CN", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "旧记录";
function taskEntry(r, index, home = false) {
  const body =
    '<div class="resumeBody"><div class="row wrap"><b>' +
    E(r.title) +
    "</b>" +
    pill(r.project, "neutral") +
    "</div>" +
    '<p class="taskNext">' +
    E(r.next || "还没有下一步记录") +
    "</p><small>" +
    E(timeLabel(r.updated)) +
    (r.archived ? " · 已归档" : "") +
    "</small></div>";
  return (
    '<article class="resumeEntry">' +
    ico("flow", r.archived ? "purple" : "") +
    body +
    btn("详情", (home ? "recent:" : "task:") + index, "thin", "arrow") +
    "</article>"
  );
}
function resumePanel() {
  const work = data.recentTasks.map((r, i) => taskEntry(r, i, true)).join("");
  const waiting = data.runs.open.filter((x) => x.state === "waiting");
  const runs = [
    ...waiting,
    ...data.runs.open.filter((x) => x.state !== "waiting"),
  ].slice(0, 3);
  const workEmpty =
    '<div class="starter"><b>从一条任务开始</b><p>在项目会话中输入「新建任务：周报」并另起一行记录「下一步：核对数据」。</p></div>';
  const runEmpty =
    '<div class="starter"><b>没有未结束的流程</b><p>使用本机流程清单保存每个步骤的结果。</p></div>';
  return (
    '<div class="split resumeGrid">' +
    panel(
      "继续工作",
      work || workEmpty,
      btn("任务列表", "go:tasks", "link", "arrow"),
    ) +
    panel(
      "待接续流程",
      runs
        .map(
          (x) =>
            '<article class="resumeEntry"><div class="resumeBody"><div class="between wrap">' +
            btn(x.name, "flow:" + x.id, "runLink") +
            pill(
              x.state === "waiting" ? "等待" : "进行中",
              x.state === "waiting" ? "warn" : "",
            ) +
            '</div><p class="taskNext">' +
            E(x.state === "waiting" ? x.last : x.current) +
            '</p><div class="routeMeter"><progress value="' +
            x.completed +
            '" max="' +
            x.total +
            '"></progress><small>' +
            x.completed +
            " / " +
            x.total +
            "</small></div></div></article>",
        )
        .join("") || runEmpty,
      btn("流程记录", "go:flows", "link", "arrow"),
    ) +
    "</div>"
  );
}
async function taskDialog(row, page = 1) {
  const x = await api("task-detail", {
    scope: row.scope,
    task: row.task,
    page,
  });
  currentTask = row;
  const command = (x.archived ? "重开任务 " : "恢复任务 ") + x.id;
  const notes = x.notes
    .map(
      (y) =>
        '<div class="noteEntry">' +
        pill(y.kind, "neutral") +
        " <small>#" +
        y.id +
        "</small><p>" +
        E(y.body) +
        (y.clipped ? "…（已截断）" : "") +
        "</p></div>",
    )
    .join("");
  const paging =
    (page > 1 ? btn("上一页", "notes:" + (page - 1)) : "") +
    (x.more ? btn("下一页", "notes:" + (page + 1)) : "");
  dialog(
    x.title,
    '<div class="between">' +
      pill(x.project) +
      "<small>" +
      (x.archived ? "已归档" : "活跃") +
      " · 第 " +
      page +
      " 页</small></div>" +
      '<div class="commandBox"><code id="taskCommand">' +
      E(command) +
      "</code>" +
      btn("复制指令", "copytask", "primary") +
      "</div>" +
      "<p>复制后在对应项目的 Codex 会话里发送。" +
      (x.archived ? "重开后再按编号恢复。" : "") +
      "</p>" +
      (notes || blank("暂无任务记录")),
    paging,
    () => {},
  );
}
async function copyTask() {
  const node = $("taskCommand");
  try {
    await navigator.clipboard.writeText(node.textContent);
    toast("已复制任务指令");
  } catch {
    const range = document.createRange();
    range.selectNodeContents(node);
    const selection = getSelection();
    selection.removeAllRanges();
    selection.addRange(range);
    $("error").textContent = "已选中指令，请手动复制";
  }
}
function home() {
  let { sum, ratio, total } = totals(),
    d = data,
    rec = d.memories.slice(0, 3),
    installed = Object.values(d.hooks).filter((x) => x === 1).length;
  return (
    title(
      d.localOnly
        ? "仅本机工作台 · 数据保存在本机"
        : "查看本机的工作数据、能力与运行状态",
      btn("新增记忆", "newmem", "", "plus") +
        (d.localOnly
          ? btn("新建流程", "newrun", "primary", "plus")
          : btn("添加能力", "newasset", "primary", "plus")),
    ) +
    '<div class="col">' +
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
function memRow(m, i) {
  return listrow(
    "brain",
    m.kind === "pref" ? (m.muted ? "偏好 · 已暂停" : "偏好") : m.kind,
    "#" + m.id + " · " + m.scope + "　" + m.body,
    btn("查看", "mem:" + i, "thin"),
  );
}
const typeName = { skill: "Skill", rule: "个人规则", workflow: "工作流程" };
function filterBar(labels) {
  return (
    '<div class="between wrap"><div class="tabs">' +
    labels
      .map((x, i) =>
        btn(x, "filter:" + x, filter === x || (!filter && !i) ? "on" : ""),
      )
      .join("") +
    '</div><input type="search" id="q" class="search" placeholder="搜索名称或内容" value="' +
    E(q) +
    '"></div><div id="results" class="gap"></div>'
  );
}
let memPage = 1,
  memScope = "",
  memRows = [],
  searchId = 0,
  searchTimer;
let reviewData;
async function lessonDialog(page = 1) {
  const result = await api("lessons", { page });
  reviewData = result;
  const list = result.groups
    .map((row, i) => {
      const sources = row.sources
        .map(
          (r) =>
            "<li>任务 " + E(r.task) + " · " + E(r.kind) + " #" + r.id + "</li>",
        )
        .join("");
      return (
        '<article class="reviewGroup"><div class="between wrap">' +
        pill(row.project) +
        "<small>" +
        row.count +
        " 个任务</small></div>" +
        '<div class="flowNote"><p>' +
        E(row.body) +
        "</p></div>" +
        '<details class="flowDetails"><summary>核对来源 · ' +
        row.sources.length +
        " 条</summary><ul>" +
        sources +
        "</ul></details>" +
        btn("设为项目偏好", "promote:" + i, "thin gap") +
        "</article>"
      );
    })
    .join("");
  const nav =
    (page > 1 ? btn("上一页", "lessonpage:" + (page - 1)) : "") +
    (result.more ? btn("下一页", "lessonpage:" + (page + 1)) : "");
  dialog(
    "项目经验",
    "<p>同一项目至少两个任务中重复的约束或决策。确认后在本机作为项目偏好召回，原记录保留。</p>" +
      list +
      (list ? "" : blank("目前没有符合条件的经验")),
    btn("返回整理", "reviews:candidates") + nav,
    () => {},
  );
  $("modal").scrollTop = 0;
}
async function promoteLesson(index) {
  const item = reviewData.groups[index];
  if (!confirm("将这条经验设为「" + item.project + "」项目的本机偏好？"))
    return;
  const saved = await api("promote", {
    page: reviewData.page,
    key: item.token,
  });
  await refresh();
  await lessonDialog(reviewData.page);
  toast("已保存为项目偏好 #" + saved.id);
}
async function reviewDialog(mode = "candidates", page = 1) {
  const result = await api("review-page", { mode, page });
  reviewData = result;
  const isFold = mode === "folded";
  const rows = result.groups
    .map((x, i) => {
      const heading =
        '<div class="between wrap">' +
        pill(x.scope, "neutral") +
        "<small>" +
        (isFold ? "折叠 " + x.hidden + " 条" : "相似 " + x.count + " 条") +
        "</small></div>";
      const notes = x.records
        .map(
          (r) =>
            '<div class="flowNote"><small>#' +
            r.id +
            (r.id === x.keep ? " · 保留" : "") +
            "</small><p>" +
            E(r.body) +
            "</p></div>",
        )
        .join("");
      return (
        '<article class="reviewGroup">' +
        heading +
        (x.token
          ? notes +
            btn(isFold ? "恢复召回" : "保留最新一条", "reviewitem:" + i, "thin")
          : note("此组内容较多，请通过 CLI 完整审阅。")) +
        "</article>"
      );
    })
    .join("");
  const tabs =
    btn("待审阅", "reviews:candidates", !isFold ? "on" : "") +
    btn("已折叠", "reviews:folded", isFold ? "on" : "");
  const nav =
    btn("项目经验", "lessonpage:1", "link") +
    (page > 1 ? btn("上一页", "reviewpage:" + (page - 1)) : "") +
    (result.more ? btn("下一页", "reviewpage:" + (page + 1)) : "");
  dialog(
    "整理偏好",
    '<div class="between"><div class="tabs">' +
      tabs +
      "</div><small>第 " +
      page +
      " 页</small></div>" +
      '<p class="gap">仅比较同一范围内空白不同的偏好。折叠影响召回，原始记录可在记忆中心查看。</p>' +
      (rows || blank(isFold ? "暂无已折叠的偏好" : "没有待整理的重复偏好")),
    nav,
    () => {},
  );
  $("modal").scrollTop = 0;
}
async function applyReview(i) {
  const result = reviewData,
    group = result.groups[i],
    undo = result.mode === "folded";
  if (
    !confirm(
      undo
        ? "恢复这一组偏好的召回？"
        : "仅保留 #" + group.keep + " 参与召回？原文不会删除。",
    )
  )
    return;
  await api("review-change", {
    operation: undo ? "undo" : "fold",
    key: group.token,
    page: result.page,
  });
  await refresh();
  await reviewDialog(result.mode, result.page);
  toast(undo ? "已恢复召回" : "已折叠重复偏好");
}
function memoryResults() {
  const id = ++searchId,
    box = $("results");
  clearTimeout(searchTimer);
  box.textContent = "正在查找…";
  searchTimer = setTimeout(async () => {
    try {
      const result =
        filter === "跨设备"
          ? { rows: [], total: 0, page: 1 }
          : await api("search", {
              query: q,
              category: filter,
              page: memPage,
              scope: memScope,
            });
      if (id !== searchId || box !== $("results")) return;
      memRows = result.rows;
      memPage = result.page;
      const rows = memRows.map(memRow);
      if (
        !memScope &&
        (!filter || filter === "全部" || filter === "跨设备") &&
        memPage === 1
      ) {
        data.shares.forEach((x, i) => {
          if (
            (x.name + JSON.stringify(x.versions))
              .toLowerCase()
              .includes(q.toLowerCase())
          )
            rows.push(
              listrow(
                "sync",
                x.name,
                x.versions.map((v) => v.body || "撤销").join(" / "),
                pill(
                  x.versions.length > 1 ? "冲突" : "跨设备",
                  x.versions.length > 1 ? "warn" : "",
                ) + btn("查看", "share:" + i, "thin"),
                "blue",
              ),
            );
        });
      }
      const nav =
        (memPage > 1 ? btn("上一页", "mp:" + (memPage - 1)) : "") +
        (result.more ? btn("下一页", "mp:" + (memPage + 1)) : "");
      box.innerHTML =
        '<div class="between wrap"><small>本机 ' +
        result.total +
        " 条 · 第 " +
        memPage +
        " 页 · 本页共享 " +
        (rows.length - memRows.length) +
        " 条</small><div>" +
        nav +
        "</div></div>" +
        rows.join("") +
        (rows.length ? "" : blank("没有匹配的记录"));
    } catch (e) {
      if (id === searchId) box.textContent = e.message;
    }
  }, 120);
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
function tokens() {
  const { a, sum, total, ratio } = totals(),
    s = data.stats;
  return (
    title(
      "按本机时间汇总最近 " + days + " 天的 Codex 会话日志，含今天",
      btn("重新统计", "recount", "", "sync"),
    ) +
    '<div class="col"><div class="cards">' +
    card("chart", "输入与输出合计", short(total), N(total) + " Token") +
    card(
      "up",
      "总输入",
      short(sum("input")),
      N(sum("input") - sum("cached")) + " 未缓存",
      "blue",
    ) +
    card(
      "flow",
      "总输出",
      short(sum("output")),
      N(sum("reason")) + " 推理 Token",
      "purple",
    ) +
    card(
      "clock",
      "缓存命中率",
      ratio,
      N(sum("calls")) + " 次模型调用",
      "sand",
    ) +
    '</div><div class="split">' +
    chart() +
    panel(
      "记忆注入开销",
      kv(
        "WorkKit",
        s.exactEncoder ? N(sum("wk")) + " Token" : N(sum("wkBytes")) + " 字节",
      ) +
        kv(
          "Hindsight",
          s.exactEncoder
            ? N(sum("hs")) + " Token"
            : N(sum("hsBytes")) + " 字节",
        ) +
        kv("已读日志文件", s.files || 0) +
        kv("读取失败", s.errors || 0) +
        kv("统计时间", date(s.updated)) +
        '<p class="gap">' +
        (s.exactEncoder
          ? "按 o200k_base 估算可识别的注入正文。"
          : "未安装分词器，仅显示插件正文字节。") +
        "不含后端模型用量。</p>",
    ) +
    "</div>" +
    note(
      "输入已包含缓存，输出已包含推理。插件正文是请求的一部分，不要重复相加。按会话累计量变化过滤重复快照，不等于账单。",
    ) +
    panel(
      "每日明细",
      '<div style="overflow:auto"><table style="width:100%;text-align:right;white-space:nowrap;border-spacing:12px"><thead><tr><th>日期</th><th>模型调用</th><th>输入</th><th>缓存输入</th><th>输出</th><th>合计</th></tr></thead><tbody>' +
        a
          .reverse()
          .map(
            (x) =>
              "<tr><td>" +
              x.day +
              "</td><td>" +
              N(x.calls) +
              "</td><td>" +
              N(x.input) +
              "</td><td>" +
              N(x.cached) +
              "</td><td>" +
              N(x.output) +
              "</td><td>" +
              N((x.input || 0) + (x.output || 0)) +
              "</td></tr>",
          )
          .join("") +
        "</tbody></table></div>",
    ) +
    "</div>"
  );
}
function localSettings() {
  const d = data;
  const hooks = Object.entries(d.hooks)
    .map(([k, v]) => kv(k, v === 1 ? "已配置" : v + " 条"))
    .join("");
  const budgets = ["light", "balanced", "deep"]
    .map((mode, i) =>
      btn(
        ["轻量 · 1,000", "均衡 · 3,000", "深度 · 8,000"][i] + " 字节",
        "mode:" + mode,
        d.mode === mode ? "primary" : "",
      ),
    )
    .join("");
  return (
    title("当前工作台仅使用本机数据。") +
    '<div class="col">' +
    panel(
      "Codex 接入",
      hooks + '<p class="gap">请在 Codex 的 /hooks 核对信任状态。</p>',
    ) +
    panel(
      "记忆策略",
      kv("累计请求", N(d.turns)) +
        kv("注入正文", N(d.used) + " 字节") +
        '<div class="row wrap gap">' +
        budgets +
        '</div><p class="gap">从下一轮请求开始生效。</p>',
    ) +
    panel(
      "本机工具",
      kv("当前版本", "v" + d.ver) +
        kv("第三方编码器", "未加载") +
        '<p class="gap">当前工作台不会发起同步、设备登记或远程更新。需要配对时请参考仓库内的 BOOTSTRAP.md。</p>',
    ) +
    "</div>"
  );
}
function localSummary() {
  return panel(
    "本机模式",
    kv("活跃任务", N(data.activeCount)) +
      kv("可用流程清单", data.starters.length + " 项") +
      kv("本机技能及缓存", data.skills.length + " 项") +
      '<p class="gap">当前工作台未接入私库。定期使用 kit.py backup 保存工作记录。</p>' +
      btn("本机设置", "go:devices", "full gap"),
  );
}
function devices() {
  if (data.localOnly) return localSettings();
  let d = data;
  return (
    title("管理本机接入和自愿登记的设备") +
    '<div class="col"><div class="split halves">' +
    panel(
      "当前设备",
      listrow(
        "pc",
        d.alias,
        d.system + " · WorkKit " + d.ver,
        btn("改名", "rename", "thin"),
      ) +
        kv("设备登记", d.register ? "开启" : "未开启") +
        '<p class="gap">开启后，别名、操作系统和约 6 小时精度的活跃时间随私库同步。关闭后下次同步撤销登记。</p>' +
        btn(d.register ? "关闭登记" : "开启登记", "register", "gap"),
    ) +
    panel(
      "Codex 钩子",
      Object.entries(d.hooks)
        .map(([k, v]) => kv(k, v == 1 ? "已配置" : v + " 条"))
        .join("") +
        '<p class="gap">仅统计 WorkKit 配置，信任状态请在 Codex 的 /hooks 核对。</p>',
    ) +
    "</div>" +
    panel(
      "其他已登记设备",
      d.devices
        .map((x) =>
          listrow("pc", x.alias, x.os + " · 记录时间 " + date(x.time)),
        )
        .join("") || blank("尚无其他设备登记。未登记的电脑也可以正常同步。"),
    ) +
    panel(
      "记忆策略",
      kv("累计钩子请求", N(d.turns)) +
        kv("累计注入正文", N(d.used) + " 字节") +
        kv("抑制重复内容", N(d.skipped) + " 条") +
        '<div class="row wrap gap">' +
        ["light", "balanced", "deep"]
          .map((x, i) =>
            btn(
              ["轻量 · 1,000", "均衡 · 3,000", "深度 · 8,000"][i] + " 字节",
              "mode:" + x,
              d.mode === x ? "primary" : "",
            ),
          )
          .join("") +
        '</div><p class="gap">限制 WorkKit 每轮注入的正文。修改后从下一轮开始生效。</p>',
    ) +
    "</div>"
  );
}
function healthPanel(h) {
  if (!h) return panel("本机巡检", blank("后台任务运行后显示最近一次巡检结果"));
  const labels = {
    runtime_files_missing: "运行文件缺失",
    database_integrity: "数据库异常",
    database_unreadable: "无法读取数据",
    last_sync_failed: "最近同步失败",
    last_update_failed: "版本检查失败",
    paused_with_pending: "暂停期间有积压",
    archive_above_80_percent: "事件包达到容量的 80%",
    archive_over_limit: "事件包超限",
    library_conflicts: "能力副本存在冲突",
  };
  return panel(
    "本机巡检",
    kv("快照时间", new Date(h.checked * 1000).toLocaleString()) +
      kv(
        "本地事件包",
        h.local_archive_bytes == null
          ? "未测得"
          : N(h.local_archive_bytes) + " / 950,000 字节",
      ) +
      kv(
        "巡检结果",
        h.issues.map((x) => labels[x] || "未知提示").join("、") || "未发现异常",
      ) +
      "<p>后台每小时检查一次，快照不代表实时连接状态。</p>",
  );
}
function syncPage() {
  let d = data;
  return (
    title(
      "仅同步主动共享的条目和能力副本",
      btn(d.paused ? "恢复自动同步" : "暂停自动同步", "toggle"),
    ) +
    '<div class="col"><div class="split halves">' +
    syncPanel() +
    panel(
      "同步范围",
      kv("自动同步策略", d.paused ? "已暂停" : "每 2 分钟尝试") +
        kv("上次错误类型", d.error || "无") +
        kv("共享记录", d.shares.length + " 项") +
        kv("共享能力", d.assets.length + " 项") +
        kv("已登记的其他设备", d.devices.length) +
        '<p class="gap">任务依赖本机登录及网络。仅本机记忆不会上传。暂停不影响手动同步和版本检查。</p>',
    ) +
    "</div>" +
    healthPanel(d.health) +
    panel(
      "待处理与冲突",
      d.assets
        .map((x, i) =>
          x.state != "已同步"
            ? listrow("cube", x.key, x.state, btn("处理", "asset:" + i))
            : "",
        )
        .join("") +
        d.shares
          .map((x, i) =>
            x.versions.length > 1
              ? listrow("sync", x.name, "多个版本", btn("解决", "share:" + i))
              : "",
          )
          .join("") || blank("没有待处理的能力或共享冲突"),
    ) +
    "</div>"
  );
}
function updates() {
  let d = data;
  return (
    title("只自动安装同一小版本内、签名验证通过的兼容补丁") +
    '<div class="col"><div class="split halves">' +
    panel(
      "安装版本",
      '<div class="big">WorkKit v' +
        E(d.ver) +
        "</div>" +
        kv("最近检查", date(d.checked)) +
        kv("更新错误", d.updateError || "无") +
        btn("检查并安装兼容更新", "update", "primary gap", "sync"),
    ) +
    panel(
      "自动升级",
      kv("当前策略", d.updates ? "每天检查" : "未启用") +
        kv("可回滚备份", d.rollback ? "有" : "暂无") +
        '<div class="row wrap gap">' +
        btn(
          d.updates ? "暂停自动升级" : "恢复自动升级",
          d.updates ? "pause" : "resume",
        ) +
        (d.rollback ? btn("回滚并暂停", "rollback", "danger") : "") +
        "</div>",
    ) +
    "</div>" +
    note(
      "更新只针对安装副本。升级或回滚后需重启管理页面服务，才能加载新版本。大版本和依赖变化需手动执行 install.py refresh。",
    ) +
    "</div>"
  );
}
let taskPage = 1,
  taskTimer,
  taskRequest = 0;
function taskResults() {
  const id = ++taskRequest,
    box = $("results");
  clearTimeout(taskTimer);
  box.textContent = "正在查找…";
  taskTimer = setTimeout(async () => {
    try {
      const x = await api("tasks", {
        query: q,
        mode: filter || "活跃",
        page: taskPage,
      });
      if (id !== taskRequest || box !== $("results")) return;
      taskRows = x.rows;
      const rows = x.rows.map((r, i) => taskEntry(r, i));
      box.innerHTML =
        '<div class="between"><small>第 ' +
        x.page +
        " 页</small><div>" +
        (taskPage > 1 ? btn("上一页", "tp:" + (taskPage - 1)) : "") +
        (x.more ? btn("下一页", "tp:" + (taskPage + 1)) : "") +
        "</div></div>" +
        (rows.join("") || blank("没有匹配的任务"));
    } catch (e) {
      if (id === taskRequest) box.textContent = e.message;
    }
  }, 120);
}
function taskView() {
  return (
    title(
      "按项目别名、范围前缀、任务名或编号查找。请在对应项目的会话中使用恢复命令。",
    ) + panel("我的任务", filterBar(["活跃", "归档", "全部"]))
  );
}
const flowStates = {
  active: "进行中",
  waiting: "等待",
  completed: "已完成",
  cancelled: "已取消",
};
const flowActions = {
  done: "完成这一步",
  wait: "等待",
  resume: "恢复",
  cancel: "取消流程",
};
let currentRun;
function flowEntry(x) {
  const label = x.state === "waiting" ? "warn" : x.current ? "" : "neutral";
  return (
    '<article class="resumeEntry"><div class="resumeBody"><div class="row wrap"><b>' +
    E(x.name) +
    "</b>" +
    pill(flowStates[x.state], label) +
    "</div>" +
    (x.current ? '<p class="clamp">当前步骤 · ' + E(x.current) + "</p>" : "") +
    (x.last ? '<p class="clamp">最近记录 · ' + E(x.last) + "</p>" : "") +
    '<div class="routeMeter"><progress value="' +
    x.completed +
    '" max="' +
    x.total +
    '"></progress><small>' +
    x.completed +
    " / " +
    x.total +
    " 步</small></div>" +
    "<small>" +
    E(timeLabel(x.updated * 1000)) +
    "</small></div>" +
    btn(x.current ? "处理" : "查看", "flow:" + x.id, "thin", "arrow") +
    "</article>"
  );
}
function startDialog(text = "") {
  const choices = data.starters
    .map(
      (x) =>
        '<button class="templateChoice" data-a="builtin:' +
        E(x.key) +
        '"><span><b>' +
        E(x.name) +
        "</b><small>" +
        x.count +
        " 步</small></span>" +
        ic("arrow") +
        "</button>",
    )
    .join("");
  dialog(
    "新建流程",
    '<p>选择清单后先核对步骤和规则。启动只创建本机记录。</p><div class="templateGrid">' +
      choices +
      '</div><details class="flowDetails" ' +
      (text ? "open" : "") +
      "><summary>粘贴自己的 JSON 清单</summary>" +
      '<label>清单内容<textarea id="definition" rows="8" placeholder="包含 name 和 steps 的 JSON 对象">' +
      E(text) +
      "</textarea></label>" +
      btn("预览清单", "paste", "thin") +
      "</details>",
    "",
    () => {},
  );
}
async function prepareRun(source, key = "") {
  const body = source === "paste" ? $("definition").value : "";
  const x = await api("flow-preview", { source, key, body });
  const steps = x.steps
    .map(
      (s, i) =>
        "<li><span>" +
        (i + 1) +
        "</span><div><p>" +
        E(s.text) +
        "</p>" +
        (s.needs.length
          ? "<small>输入 · " + E(s.needs.join("、")) + "</small>"
          : "") +
        "</div></li>",
    )
    .join("");
  const info =
    '<div class="flowDialog">' +
    pill("启动预览 · " + x.steps.length + " 步") +
    (x.rules
      ? '<div class="stepFocus"><small>必读规则</small><p>' +
        E(x.rules) +
        "</p></div>"
      : "") +
    '<div class="flowDetails"><ol>' +
    steps +
    "</ol></div><p>新运行从第一步开始，不继承任何历史结果。预览十分钟内有效。</p></div>";
  dialog(
    x.name,
    info,
    btn("返回", "backdraft") + btn("确认启动", "ok", "primary"),
    async () => {
      const row = await api("flow-start", { key: x.token });
      await refresh();
      await openRun(row.id);
    },
  );
  draftBack = () => (source === "repeat" ? openRun(key) : startDialog(body));
  $("modal").scrollTop = 0;
}
let draftBack;
async function flowInsights(page = 1) {
  const report = await api("flow-insights", { page });
  const content = report.groups
    .map((x) => {
      const hotspots = x.hotspots
        .map(
          (h) =>
            "<p>步骤 <code>" +
            E(h.step) +
            "</code> · " +
            h.runs +
            " 个运行中等待 " +
            h.events +
            " 次</p>",
        )
        .join("");
      return (
        '<article class="reviewGroup"><div class="between wrap"><strong>' +
        E(x.name) +
        "</strong><small>清单 " +
        E(x.version) +
        "</small></div>" +
        '<div class="routeMeter"><progress value="' +
        x.completed +
        '" max="' +
        x.total +
        '"></progress><small>完成 ' +
        x.completed +
        " / " +
        x.total +
        "</small></div>" +
        "<p>进行中 " +
        x.active +
        " · 等待中 " +
        x.waiting +
        " · 已取消 " +
        x.cancelled +
        "</p>" +
        '<div class="flowNote"><small>累计等待 ' +
        x.waits +
        " 次</small>" +
        hotspots +
        "</div></article>"
      );
    })
    .join("");
  const nav =
    (page > 1 ? btn("上一页", "insights:" + (page - 1)) : "") +
    (report.more ? btn("下一页", "insights:" + (page + 1)) : "");
  dialog(
    "流程复盘",
    "<p>按清单内容分组。每次进入等待计一次，列出次数最多的三个步骤。完成数的分母包含进行中和已取消的运行。</p>" +
      (content || blank("暂无运行记录")),
    nav,
    () => {},
  );
  $("modal").scrollTop = 0;
}
function flowPage() {
  const group = (label, rows) =>
    panel(label, rows.map(flowEntry).join("") || blank("暂无流程"));
  return (
    title(
      "查看步骤与记录，手动确认推进。每组显示最近 15 项。",
      btn("流程复盘", "insights:1") +
        btn("新建流程", "newrun", "primary", "plus"),
    ) +
    '<div class="col">' +
    group("待接续", data.runs.open) +
    group("最近结束", data.runs.closed) +
    "</div>"
  );
}
async function openRun(id) {
  const x = await api("flow-detail", { key: id });
  currentRun = x;
  const inputs = Object.entries(x.inputs)
    .map(
      ([id, value]) =>
        '<div class="flowNote"><small>来自 ' +
        E(id) +
        "</small><p>" +
        E(value) +
        "</p></div>",
    )
    .join("");
  const steps = x.steps
    .map(
      (s, i) =>
        '<li class="' +
        (i === x.completed && x.current ? "now" : "") +
        '"><span>' +
        (i < x.completed ? "✓" : i + 1) +
        "</span><p>" +
        E(s.text) +
        "</p></li>",
    )
    .join("");
  const history = x.history
    .map(
      (h) =>
        '<div class="flowNote"><small>第 ' +
        h.step +
        " 步 · " +
        flowActions[h.action] +
        " · " +
        E(timeLabel(h.time * 1000)) +
        "</small><p>" +
        E(h.note) +
        "</p></div>",
    )
    .join("");
  const body =
    '<div class="row wrap">' +
    pill(flowStates[x.state], x.state === "waiting" ? "warn" : "") +
    "<small>已完成 " +
    x.completed +
    " / " +
    x.total +
    " 步 · 版本 " +
    x.revision +
    "</small></div>" +
    (x.rules
      ? '<div class="flowNote"><b>必读规则</b><p>' + E(x.rules) + "</p></div>"
      : "") +
    (x.current
      ? '<div class="stepFocus"><small>第 ' +
        (x.completed + 1) +
        " 步</small><p>" +
        E(x.current) +
        "</p></div>"
      : "") +
    (x.state === "waiting" && x.history.length
      ? note("正在等待 · " + x.history[0].note)
      : "") +
    inputs +
    '<details class="flowDetails"><summary>流程步骤</summary><ol>' +
    steps +
    "</ol></details>" +
    (history
      ? '<details class="flowDetails"><summary>操作记录 · 最近 ' +
        x.history.length +
        " 条</summary>" +
        history +
        "</details>"
      : "") +
    (x.current
      ? '<label>结果或原因<textarea id="runNote" maxlength="2000" rows="3" placeholder="填写这一步的结果，或说明为何需要等待"></textarea></label><small>仅保存在本机，请勿填写敏感信息。</small>'
      : "") +
    '<details class="flowDetails"><summary>查看命令</summary><code>kit.py flow show ' +
    E(x.id) +
    "</code></details>";
  const actions = x.current
    ? btn("取消流程", "run:cancel", "danger") +
      (x.state === "waiting"
        ? btn("恢复", "run:resume", "primary")
        : btn("等待", "run:wait") + btn("完成这一步", "run:done", "primary"))
    : "";
  dialog(
    x.name,
    '<div class="flowDialog">' + body + "</div>",
    btn("复用清单", "repeat:" + x.id, "link") + actions,
    () => {},
  );
  $("modal").scrollTop = 0;
}
async function submitRun(action) {
  const x = currentRun,
    body = $("runNote").value.trim();
  if (!body) throw Error("请先填写结果或原因");
  const confirmed =
    action === "cancel" &&
    confirm("确认取消整个流程？此运行无法恢复，历史记录将保留。");
  if (action === "cancel" && !confirmed) return;
  const result = await api("flow-action", {
    key: x.id,
    revision: x.revision,
    action,
    body,
    confirmed,
  });
  await refresh();
  await openRun(result.id);
  toast("流程已更新");
}
function render() {
  nav();
  const bodies = {
    home,
    tasks: taskView,
    flows: flowPage,
    memory: () =>
      title(
        data.localOnly
          ? "本机偏好和任务历史"
          : "查看和维护 WorkKit 的本机记录与跨设备交接",
        (data.localOnly ? "" : btn("新建共享记录", "newshare")) +
          btn("新增记忆", "newmem", "primary", "plus"),
      ) +
      panel(
        "记忆记录",
        '<div class="gap">' +
          (filter === "跨设备"
            ? ""
            : '<input class="search" id="scope" placeholder="范围编号前缀或全局" maxlength="64" value="' +
              E(memScope) +
              '">') +
          filterBar(
            data.localOnly
              ? ["全部", "偏好", "任务"]
              : ["全部", "偏好", "任务", "跨设备"],
          ) +
          "</div>",
        btn("整理偏好", "reviews:candidates", "thin"),
      ),
    skills: () =>
      title("发现 本机技能及插件缓存。缓存不代表已启用，系统与插件文件只读。") +
      panel(
        "已发现的技能",
        '<div class="gap">' +
          filterBar(["全部", "Codex", "Agents", "系统", "插件缓存"]) +
          "</div>",
      ),
    assets: () =>
      title(
        "已登记的 Markdown 能力随私库同步，不执行附带脚本。",
        btn("从 Skills 导入", "go:skills") +
          btn("添加能力", "newasset", "primary", "plus"),
      ) +
      panel(
        "共享能力",
        '<div class="gap">' +
          filterBar(["全部", "Skill", "个人规则", "工作流程"]) +
          "</div>",
      ),
    tokens,
    devices,
    sync: syncPage,
    updates,
  };
  $("content").innerHTML =
    (data.job.op && !data.job.done ? note("后台操作进行中，请稍候…") : "") +
    bodies[page()]();
  results();
  if ($("q"))
    $("q").oninput = (e) => {
      taskPage = memPage = 1;
      q = e.target.value;
      results();
    };
  if ($("scope"))
    $("scope").oninput = (e) => {
      memScope = e.target.value.trim();
      memPage = 1;
      results();
    };
  if ($("range"))
    $("range").onchange = (e) => {
      days = +e.target.value;
      render();
    };
}

const field = (name, id, value = "", type = "input", lock = false) =>
  "<label>" +
  E(name) +
  (type == "area"
    ? '<textarea rows="7" id="' + id + '">' + E(value) + "</textarea>"
    : '<input autocomplete="off" id="' +
      id +
      '" ' +
      (lock ? "readonly" : "") +
      ' value="' +
      E(value) +
      '">') +
  "</label>";
function dialog(title, body, buttons, fn) {
  dialogFn = fn;
  $("modal").innerHTML =
    '<div class="between"><h2>' +
    E(title) +
    "</h2>" +
    btn("关闭", "close", "link", "close") +
    '</div><div class="gap">' +
    body +
    '</div><div id="error" role="alert"></div><div class="row right wrap gap">' +
    buttons +
    "</div>";
  if (!$("modal").open) $("modal").showModal();
}
const save = (s = "保存") => btn(s, "ok", "primary");
function confirmAction(s, info, fn) {
  dialog(s, note(info), btn("取消", "close") + save("确认"), fn);
}
async function dispatch(a) {
  let [k, n] = a.split(":");
  if (k == "close") return $("modal").close();
  if (k == "ok" || k == "del" || k == "detach" || k == "local" || k == "remote")
    return dialogFn(k);
  if (k == "go") {
    $("rail").classList.remove("open");
    location.hash = n;
    return;
  }
  if (k == "insights") return flowInsights(+n);
  if (k == "newrun") return startDialog();
  if (k == "backdraft") return draftBack();
  if (k == "builtin" || k == "paste" || k == "repeat") return prepareRun(k, n);
  if (k == "lessonpage") return lessonDialog(+n);
  if (k == "promote") return promoteLesson(+n);
  if (k == "reviews") return reviewDialog(n);
  if (k == "reviewpage") return reviewDialog(reviewData.mode, +n);
  if (k == "reviewitem") return applyReview(+n);
  if (k == "flow") return openRun(n);
  if (k == "run") return submitRun(n);
  if (k == "recent") return taskDialog(data.recentTasks[n]);
  if (k == "task") return taskDialog(taskRows[n]);
  if (k == "notes") return taskDialog(currentTask, +n);
  if (k == "copytask") return copyTask();
  if (k == "tp") {
    taskPage = +n;
    results();
    return;
  }
  if (k == "mp") {
    memPage = +n;
    results();
    return;
  }
  if (k == "filter") {
    taskPage = memPage = 1;
    if (n === "跨设备") memScope = "";
    filter = n;
    render();
    return;
  }
  if (k == "newmem" || k == "mem") {
    const m = (page() === "memory" ? memRows : data.memories)[n] || {};
    const choices = (data.projects || [])
      .map(
        (p) => '<option value="' + E(p.scope) + '">' + E(p.name) + "</option>",
      )
      .join("");
    const scope = m.id
      ? '<p class="gap">范围 · ' + E(m.scope) + "</p>"
      : '<label>适用范围<select id="prefScope"><option value="global">本机全局</option>' +
        choices +
        "</select></label>";
    const origin = m.sources?.length
      ? '<p class="gap">来源记录（最近 20 条） · #' +
        m.sources.join("、#") +
        "</p>"
      : "";
    const mute =
      m.kind === "pref"
        ? '<label><input type="checkbox" id="muted" ' +
          (m.muted ? "checked" : "") +
          "> 暂停这条偏好的召回</label>"
        : "";
    const details =
      note("保存到本机 WorkKit，不会同步到私库。") +
      scope +
      origin +
      field("内容", "body", m.body, "area") +
      mute;
    const buttons = (m.id ? btn("删除", "del", "danger") : "") + save();
    return dialog(
      m.id ? "编辑本地记忆" : "新增本机偏好",
      details,
      buttons,
      (b) => {
        if (b === "del")
          return confirmAction(
            "删除这条记忆？",
            "本机记录与关联检索索引将被删除，无法在此页面撤销。",
            () => run("forget", { id: m.id, rev: m.rev }),
          );
        return run("memory", {
          id: m.id,
          rev: m.rev,
          body: $("body").value,
          scope: $("prefScope")?.value,
          muted: $("muted")?.checked,
        });
      },
    );
  }
  if (k == "share" || k == "newshare") {
    const s = data.shares[n],
      v = s?.versions || [],
      first = v.find((x) => x.body);
    return dialog(
      "跨设备记录",
      note("确认后加入私库同步队列。请勿填写敏感信息。") +
        (v.length > 1
          ? v.map((x) => "<pre>" + E(x.kind + " " + x.body) + "</pre>").join("")
          : "") +
        field("名称", "key", s?.name, "input", !!s) +
        '<label>类型<select id="kind"><option>共享偏好</option><option ' +
        (first?.kind == "共享交接" ? "selected" : "") +
        ">共享交接</option></select></label>" +
        field("最终内容（最多 300 字）", "body", first?.body, "area"),
      (s ? btn("取消共享", "del", "danger") : "") + save("确认共享"),
      (b) => {
        const d = {
          key: $("key").value,
          ids: v.map((x) => x.id),
          kind: $("kind").value,
          body: $("body").value,
        };
        return b == "del"
          ? confirmAction(
              "取消共享？",
              "其他设备下次同步后不再召回，历史密文保留。",
              () => run("handoff", { ...d, kind: "取消共享", body: "" }),
            )
          : run("handoff", d);
      },
    );
  }
  if (k == "skill") {
    const s = data.skills[n],
      x = await api("detail", { local: true, key: s.key }),
      allowed = !data.localOnly && /^(Codex|Agents)\//.test(s.key);
    return dialog(
      s.key,
      "<pre>" +
        E(x.body) +
        "</pre>" +
        (allowed
          ? note(
              "仅分享上述 Markdown，不含脚本和其他文件。请先检查公司资料、凭据和本机路径。",
            ) +
            field(
              "共享名 · 小写字母、中文、数字、横线或下划线",
              "key",
              s.key.split("/")[1].toLowerCase(),
            ) +
            '<label><input type="checkbox" id="follow"> 持续跟踪源文件（未来改动也会共享）</label>'
          : ""),
      (!data.localOnly && s.key.startsWith("Codex/")
        ? btn("编辑本机文件", "local")
        : "") + (allowed ? save("确认加入共享能力库") : btn("关闭", "close")),
      (b) => {
        if (b == "local")
          return dialog(
            "编辑 " + s.key,
            note(
              "直接更新本机 SKILL.md，修改前自动备份。已跟踪的文件还会同步到私库。",
            ) + field("正文", "body", x.body, "area"),
            save("保存到本机"),
            () =>
              run("edit_skill", {
                key: s.key,
                rev: x.rev,
                body: $("body").value,
              }),
          );
        return run("import", {
          source: s.key,
          rev: x.rev,
          key: "skill/" + $("key").value,
          follow: $("follow").checked,
        });
      },
    );
  }
  if (k == "asset" || k == "newasset") {
    let x =
        k == "asset" ? await api("detail", { key: data.assets[n].key }) : {},
      conflict = x.state === "冲突";
    let pair = { key: x.key, rev: x.rev };
    return dialog(
      x.key || "添加共享能力",
      note(
        "共享内容会写入加密私库。请使用不依赖脚本的 Markdown，最多 64 KiB。",
      ) +
        (!x.key
          ? '<label>类型<select id="kind"><option value="skill">Skill</option><option value="rule">个人规则</option><option value="workflow">工作流程</option></select></label>' +
            field("名称 · 例如 monthly，通用规则使用 global", "key")
          : "") +
        (conflict
          ? "<p>本机内容</p><pre>" +
            E(x.body) +
            "</pre><p>远程内容</p><pre>" +
            E(x.remote ?? "已撤销") +
            "</pre>"
          : x.follow || x.state == "待撤销" || x.state == "检查文件"
            ? "<pre>" + E(x.body) + "</pre>"
            : field("Markdown 正文", "body", x.body, "area")),
      conflict
        ? btn("采用本机", "local") + btn("采用远端", "remote", "primary")
        : (x.key ? btn("撤销共享", "del", "danger") : "") +
            (x.follow
              ? btn("解除来源跟踪", "detach")
              : x.state == "待撤销" || x.state == "检查文件"
                ? ""
                : save("保存并共享")),
      (b) => {
        if (b == "del")
          return confirmAction(
            "撤销共享？",
            "将移除各设备的共享副本并保留备份，不修改原始 Skill。",
            () => run("unshare", pair),
          );
        if (b == "detach") return run("detach", pair);
        if (["local", "remote"].includes(b))
          return confirmAction(
            "确认解决冲突？",
            "所选版本将成为最终共享内容。",
            () => run("resolve", { ...pair, side: b }),
          );
        return run("save", {
          key: x.key || $("kind").value + "/" + $("key").value,
          rev: x.rev,
          body: $("body").value,
        });
      },
    );
  }
  if (k == "rename")
    return dialog(
      "设备别名",
      field("仅使用非敏感的设备名称", "alias", data.alias),
      save(),
      () => run("setting", { key: "device_alias", body: $("alias").value }),
    );
  if (k == "register")
    return confirmAction(
      "更改设备登记",
      data.register
        ? "下次同步撤销设备登记。不撤销已配对的解密密钥。"
        : "将设备别名、系统及粗略时间加入加密私库。",
      () =>
        run("setting", {
          key: "device_share",
          body: data.register ? "0" : "1",
        }),
    );
  if (k == "mode") return run("setting", { key: "mode", body: n });
  if (k == "toggle")
    return run("setting", { key: "sync_pause", body: data.paused ? "0" : "1" });
  if (k == "update" && !data.updates) {
    toast("请先恢复自动升级，再检查更新");
    return;
  }
  if (k == "update" || k == "rollback")
    return confirmAction(
      k == "update" ? "检查并安装兼容补丁？" : "回滚上一个版本？",
      k == "update"
        ? "验证签名后才会替换安装副本。"
        : "将恢复本机运行文件并暂停自动升级。",
      () => run(k),
    );
  if (k == "recount") {
    await api("recount");
    toast("正在更新统计");
    return refresh();
  }
  if (["pause", "resume", "sync"].includes(k)) return run(k);
}
document.addEventListener("click", async (e) => {
  const b = e.target.closest("[data-a]");
  if (!b) {
    if (!e.target.closest("aside,#menu")) $("rail").classList.remove("open");
    return;
  }
  b.disabled = true;
  try {
    await dispatch(b.dataset.a);
  } catch (ex) {
    err(ex);
  } finally {
    b.disabled = false;
  }
});
$("menu").onclick = () => $("rail").classList.toggle("open");
$("refresh").onclick = () => refresh().catch(err);
window.onhashchange = () => {
  taskPage = memPage = 1;
  memScope = filter = q = "";
  scrollTo(0, 0);
  render();
};
refresh().catch(err);
setInterval(async () => {
  if (
    !$("modal").open &&
    !document.hidden &&
    data &&
    (!data.stats.ready || ["home", "tokens"].includes(page()))
  ) {
    try {
      let x = await api("meter");
      if (x.updated != data.stats.updated || x.error != data.stats.error) {
        data.stats = x;
        render();
      }
    } catch {}
  }
}, 3500);
setInterval(() => {
  if (
    document.visibilityState == "visible" &&
    !$("modal").open &&
    !$("q") &&
    (!data?.job?.op || data.job.done)
  )
    refresh().catch(err);
}, 60000);
