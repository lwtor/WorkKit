function sessionProject(s) {
  const scope =
    s.scope || data.sessions.find((entry) => entry.key === s.key)?.scope;
  return displayProject(scope, s.project);
}

function pastRows(group, limit) {
  return data.sessions
    .map((s, i) => ({ s, i }))
    .filter(
      ({ s }) =>
        (!group || group === s.group) &&
        (!limit || data.projects.some((p) => p.scope === s.scope)),
    )
    .slice(0, limit)
    .map(
      ({ s, i }) =>
        '<div class="between kv"><span style="overflow-wrap:anywhere">' +
        E(sessionProject(s)) +
        "<br><small>" +
        E(timeLabel(s.updated * 1000)) +
        "</small></span>" +
        btn("预览", "past:" + i, "thin") +
        "</div>",
    )
    .join("");
}
function archivePanel() {
  const groups = new Map(
    data.projects.map((p) => [p.scope, { ...p, project: p.name, count: 0 }]),
  );
  for (const s of data.sessions) {
    const row = groups.get(s.scope);
    if (row) {
      row.group = s.group;
      row.count++;
    }
  }
  const hooks = ["SessionStart", "UserPromptSubmit", "Stop"].filter(
    (k) => data.hooks[k] > 0,
  ).length;
  return (
    '<div class="split resumeGrid">' +
    panel(
      "我的项目 · " + groups.size,
      Array.from(groups.values())
        .slice(0, 6)
        .map(
          (s) =>
            '<div class="between kv"><span style="overflow-wrap:anywhere">' +
            E(sessionProject(s)) +
            "</span>" +
            '<div class="row wrap">' +
            (s.count
              ? btn(s.count + " 条会话", "archive:" + s.group, "thin")
              : "") +
            btn("查看任务", "projectTasks:project-" + s.scope, "link") +
            "</div>" +
            "</div>",
        )
        .join("") || blank("尚未登记本机项目"),
      btn("钩子配置 " + hooks + "/3", "go:devices", "link"),
    ) +
    panel(
      "最近会话",
      pastRows(null, 4) ||
        note("暂无项目会话。其他目录的会话可从「全部」查看。"),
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
    "会话预览 · " + sessionProject(s),
    note(
      (r.archived
        ? "原任务已归档，只能导入偏好。"
        : r.existing
          ? "进度等记录将补充到「" + r.existing + "」。"
          : "选一条作为任务标题（前 40 字），再选进度或下一步。") +
        "分类仅供参考，默认不导入。偏好只对该项目生效，请核对敏感内容。",
    ) +
      (r.items.length
        ? '<label>搜索消息<input id="messageSearch" type="search" placeholder="输入关键词或建议类型"></label><p id="selectionStatus" role="status"></p>'
        : "") +
      (r.items
        .map(
          (x) =>
            '<label class="item" style="display:block;overflow-wrap:anywhere">' +
            E(
              (x.kind === "消息" ? "普通消息" : "建议" + x.kind) +
                " · " +
                x.body,
            ) +
            '<select aria-label="导入为"><option value="">不导入</option>' +
            Object.entries(x.choices)
              .filter(([kind]) =>
                r.archived ? kind === "偏好" : !r.existing || kind !== "任务",
              )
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
    async () => {
      const owner = $("messageSearch");
      const result = await api("history-import", {
        key: s.key,
        selected: Array.from(
          $("modal").querySelectorAll("select"),
          (x) => x.value,
        ).filter(Boolean),
      });
      if (!owner.isConnected || !$("modal").open) return refresh();
      $("modal").close();
      await refresh();
      if (result.target && !$("modal").open) await taskDialog(result.target);
      toast("新增 " + result.added + " 条，跳过重复 " + result.skipped + " 条");
    },
  );
  const search = $("messageSearch");
  if (!search) return;
  const selectors = [...$("modal").querySelectorAll("select")];
  const updateSelection = () => {
    let picked = 0,
      visible = 0;
    const query = search.value.trim().toLowerCase();
    selectors.forEach((el, i) => {
      const item = r.items[i];
      const show =
        !!el.value ||
        (item.kind + " " + item.body).toLowerCase().includes(query);
      el.parentElement.style.display = show ? "block" : "none";
      if (show) visible++;
      if (el.value) picked++;
    });
    $("selectionStatus").textContent =
      "显示 " +
      visible +
      " / " +
      selectors.length +
      " 条 · 已选 " +
      picked +
      " 条（已选项始终显示）";
    $("modal").querySelector('[data-a="ok"]').disabled = !picked;
  };
  search.oninput = updateSelection;
  selectors.forEach((el) => (el.onchange = updateSelection));
  updateSelection();
}

let scanResult;
async function scanSessions(group, repository) {
  const keys = data.sessions
    .filter((s) =>
      repository ? s.repository === repository : !group || s.group === group,
    )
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
            E(sessionProject(s)) +
            " · " +
            E(timeLabel(s.updated * 1000)) +
            " · " +
            s.count +
            " 条" +
            (s.kinds.length ? " · 建议 " + E(s.kinds.join("、")) : "") +
            "</small></div>" +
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
