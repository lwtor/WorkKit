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
  search: "M19 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0M16 16l6 6",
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
  home: ["项目", "home"],
  manage: ["个人设置", "pc"],
  guide: ["使用指南", "rule"],
  memory: ["记忆中心", "brain"],
  projects: ["项目中心", "flow"],
  reader: ["项目概览", "rule"],
  tasks: ["任务记录", "flow"],
  learning: ["AI 整理", "brain"],
  flows: ["流程记录", "chart"],
  assets: ["能力库", "cube"],
  skills: ["本机技能", "skill"],
  devices: ["设备管理", "pc"],
  sync: ["数据同步", "sync"],
  updates: ["版本更新", "up"],
  tokens: ["Token 用量", "chart"],
};
const sections = [
  ["个人偏好", ["memory", "learning", "tokens"]],
  ["设备和数据", ["devices", "sync", "updates"]],
  ["工具", ["skills", "assets", "flows", "tasks", "guide"]],
];
const available = (key) =>
  Object.hasOwn(pages, key) &&
  (!data?.localOnly || !["sync", "updates"].includes(key));
const projectRoute = () =>
  location.hash.match(
    /^#p\/([a-f0-9]{64})(?:\/(topic\/[a-f0-9]{24}|preview|turns|library|architecture|history|settings|tasks|repo|sessions|notes|trace|work))?(?:\/ref\/([a-f0-9]{20}))?$/,
  );
const page = () =>
  /^#memory\/[a-f0-9]{64}$/.test(location.hash)
    ? "memory"
    : projectRoute()
      ? "reader"
      : available(location.hash.slice(1)) && location.hash !== "#reader"
        ? location.hash.slice(1)
        : "home";
const lightPage = () =>
  ["home", "projects"].includes(page()) ||
  (page() === "reader" &&
    !["settings", "sessions", "tasks", "notes", "repo", "trace"].includes(
      projectRoute()[2],
    ));
const timeLabel = (ms) =>
  ms
    ? new Date(ms).toLocaleString("zh-CN", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      })
    : "旧记录";
let taskScope = "",
  pendingTaskScope = "",
  taskPage = 1,
  memPage = 1,
  memScope = "";
