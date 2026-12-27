function pastRows(group, limit) {
  return data.sessions
    .map((s, i) => ({ s, i }))
    .filter(({ s }) => !group || group === s.group)
    .slice(0, limit)
    .map(
      ({ s, i }) =>
        '<div class="between kv"><span style="overflow-wrap:anywhere">' +
        E(s.project) +
        "<br><small>" +
        E(timeLabel(s.updated * 1000)) +
        "</small></span>" +
        btn("预览", "past:" + i, "thin") +
        "</div>",
    )
    .join("");
}
function archivePanel() {
  const groups = new Map();
  for (const s of data.sessions) {
    if (!groups.has(s.group)) groups.set(s.group, { ...s, count: 0 });
    groups.get(s.group).count++;
  }
  const hooks = ["SessionStart", "UserPromptSubmit", "Stop"].filter(
    (k) => data.hooks[k] > 0,
  ).length;
  return (
    '<div class="split resumeGrid">' +
    panel(
      "最近项目 · " + groups.size,
      Array.from(groups.values())
        .slice(0, 6)
        .map(
          (s) =>
            '<div class="between kv"><span style="overflow-wrap:anywhere">' +
            E(s.project) +
            "</span>" +
            '<div class="row wrap">' +
            btn(s.count + " 条会话", "archive:" + s.group, "thin") +
            btn("查看任务", "projectTasks:" + s.group, "link") +
            "</div>" +
            "</div>",
        )
        .join("") || blank("未发现本机 Codex 会话"),
      btn("钩子配置 " + hooks + "/3", "go:devices", "link"),
    ) +
    panel(
      "最近会话",
      pastRows(null, 4) ||
        note("在 Codex 开始会话后刷新。历史内容需手动选择导入。"),
      btn("全部 " + data.sessions.length, "archive", "link"),
    ) +
    "</div>" +
    (data.skills.some((s) => s.favorite || s.uses) ? skillShortcuts() : "")
  );
}
function showArchive(group) {
  dialog(
    "历史会话",
    btn("仅看有内容的会话", "scan:" + (group || ""), "primary") +
      note("按文件更新时间排列。预览不会写入任务或偏好。") +
      pastRows(group),
    "",
  );
}
async function previewPast(s, fromScan = false) {
  const r = await api("history-preview", { key: s.key });
  dialog(
    "会话预览 · " + r.project,
    note(
      "仅显示部分短消息。可手动分类，任务标题取前 40 字。首次导入进度需选一个标题。偏好只对该项目生效，可能用于后续会话，请核对敏感内容。",
    ) +
      (r.items
        .map(
          (x) =>
            '<label class="item" style="display:block;overflow-wrap:anywhere">' +
            E(x.kind + " · " + x.body) +
            '<select aria-label="导入为"><option value="">不导入</option>' +
            Object.entries(x.choices)
              .map(
                ([kind, value]) =>
                  '<option value="' + E(value) + '">' + E(kind) + "</option>",
              )
              .join("") +
            "</select></label>",
        )
        .join("") || blank("没有符合条件的用户短消息")),
    btn("返回列表", fromScan ? "backscan" : "archive") +
      (r.items.length
        ? btn("清空选择", "uncheckpast") + save("确认导入所选")
        : ""),
    () =>
      run("history-import", {
        key: s.key,
        selected: Array.from(
          $("modal").querySelectorAll("select"),
          (x) => x.value,
        ).filter(Boolean),
      }),
  );
}

function firstSteps() {
  if (data.activeCount || data.runs.open.length) return "";
  const count = data.sessions.length;
  return panel(
    "初次使用",
    '<div class="starter">' +
      (count
        ? "找到 <b>" +
          count +
          " 个 Codex 会话</b>。点上方「新建任务」，选择工作目录，写下要做的事和下一步。也可以从旧对话中选择消息。保存后复制工作摘要，粘贴到新会话。"
        : "在 Codex 中发送「新建任务：整理周报」，然后发送「下一步：核对本周数据」。回到这里刷新，即可复制接续指令。") +
      '</div><div class="row wrap gap">' +
      (count ? btn("从历史会话创建任务", "scan", "primary") : "") +
      btn("查看用法", "prompts") +
      btn("检查接入", "go:devices") +
      (!data.turns
        ? note("尚未收到 Codex 提示请求。可直接使用工作摘要，无需配置。")
        : "") +
      "</div>",
  );
}

let scanResult;
async function scanSessions(group) {
  const keys = data.sessions
    .filter((s) => !group || s.group === group)
    .map((s) => s.key);
  dialog(
    "整理历史会话",
    note("正在本机筛选用户短消息，关闭即可停止后续扫描。") +
      '<p id="scanStatus"></p>',
    "",
  );
  const status = $("scanStatus");
  const result = { rows: [], skipped: 0, total: keys.length };
  for (let i = 0; i < keys.length; i += 8) {
    status.textContent = "已检查 " + i + " / " + keys.length;
    const batch = await api("history-scan", { keys: keys.slice(i, i + 8) });
    if (!$("modal").open || status !== $("scanStatus")) return;
    result.rows.push(...batch.rows);
    result.skipped += batch.skipped;
  }
  scanResult = result;
  renderScan();
}
function renderScan() {
  const { rows, total, skipped } = scanResult;
  dialog(
    "整理历史会话",
    note(
      "共 " +
        total +
        " 个会话，" +
        rows.length +
        " 个有可选消息。" +
        (skipped ? skipped + " 个无法读取。" : "") +
        "选择一条会话，核对内容后再保存。",
    ) +
      (rows
        .map(
          (s) =>
            '<div class="between kv"><div style="min-width:0;overflow-wrap:anywhere"><b>' +
            E(s.headline) +
            "</b><br><small>" +
            E(s.project) +
            " · " +
            E(timeLabel(s.updated * 1000)) +
            " · " +
            s.count +
            " 条</small></div>" +
            btn("选择消息", "pickpast:" + s.key, "thin") +
            "</div>",
        )
        .join("") ||
        blank(
          "没有符合条件的单行短消息。可在 Codex 发送「新建任务：整理周报」后刷新。",
        )),
    "",
  );
}
