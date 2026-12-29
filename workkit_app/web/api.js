const expiredHint =
  "页面连接已失效。请先复制未保存的内容，关闭弹窗后重新载入工作台。";
function sessionExpired() {
  return !$("expired").hidden;
}
async function api(op, args = {}) {
  if (sessionExpired()) throw Error(expiredHint);

  const res = await fetch("/api", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-WorkKit": "__TOKEN__" },
    body: JSON.stringify({ ...args, op }),
  });
  if (res.status === 403) {
    $("expired").hidden = false;
    if (!$("modal").open) $("expired").scrollIntoView({ block: "nearest" });
    throw Error(expiredHint);
  }
  const x = await res.json();
  if (x.error && op != "state") throw Error(x.error);
  if (!res.ok) throw Error(x.error);
  return x;
}
function toast(s) {
  if ($("modal").open && $("feedback")) {
    const live = $("feedback");
    live.textContent = s;
    setTimeout(() => {
      if (live.textContent === s) live.textContent = "";
    }, 3500);
    return;
  }
  $("toast").hidden = false;
  $("toast").textContent = s;
  clearTimeout(timer);
  timer = setTimeout(() => ($("toast").hidden = true), 3500);
}
function err(e) {
  if (e instanceof TypeError && /fetch/i.test(e.message))
    e = new Error("无法连接工作台，请确认本机服务仍在运行后重试。");
  if ($("modal").open) $("error").textContent = e.message;
  else toast(e.message);
}
let refreshRequested = 0,
  refreshApplied = 0;
async function refresh() {
  const request = ++refreshRequested;
  let snapshot;
  try {
    snapshot = await api("state");
  } catch (error) {
    if (request < refreshApplied) return;
    throw error;
  }
  if (request < refreshApplied) return;
  refreshApplied = request;
  const initial = !data;
  data = snapshot;
  if (initial) syncRoute(true);
  else render();
  if (data.job.op && !data.job.done) watch();
}
async function run(op, args = {}) {
  // dialog() reuses the same <dialog> element but replaces its contents.
  const modal = $("modal"),
    owner = modal.open ? modal.firstElementChild : null;
  const r = await api(op, args);
  if (owner && modal.open && modal.firstElementChild === owner) modal.close();
  if (!modal.open) toast(r.queued ? "操作已提交，正在执行…" : "已保存");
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
