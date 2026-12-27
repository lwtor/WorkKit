const {
  taskView,
  resumePanel,
  taskDialog,
  copyTask,
  taskResults,
  quickTask,
  openTask,
  taskNotes,
} = (() => {
  let taskRows = [],
    currentTask;
  function taskEntry(r, index, home = false) {
    const body =
      '<div class="resumeBody"><div class="row wrap"><b>' +
      E(r.title) +
      "</b>" +
      pill(displayProject(r.scope, r.project), "neutral") +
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
      '<div class="taskButtons">' +
      btn(
        !hooksReady()
          ? "查看工作摘要"
          : r.archived
            ? "复制重开指令"
            : "复制接续指令",
        (home ? "quickRecent:" : "quickTask:") + index,
        "link",
      ) +
      btn("详情", (home ? "recent:" : "task:") + index, "thin", "arrow") +
      "</div>" +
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
    const command = taskCommandFor(x);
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
        pill(displayProject(row.scope, x.project)) +
        "<small>" +
        (x.archived ? "已归档" : "活跃") +
        " · 第 " +
        page +
        " 页</small></div>" +
        '<details class="gap" id="summaryBox" ' +
        (!hooksReady() ? "open" : "") +
        '><summary>工作摘要 · 无需钩子</summary><p>核对后复制到新会话。摘要只用于提供背景，不会绑定任务。</p><pre id="taskSummary">' +
        E(x.summary) +
        "</pre>" +
        btn("复制工作摘要", "copySummary", "primary") +
        "</details>" +
        '<div class="commandBox"><code id="taskCommand">' +
        E(command) +
        "</code>" +
        btn("复制指令", "copytask", "primary") +
        "</div>" +
        "<p>短指令需启用 WorkKit 钩子，在原项目的 Codex 会话中发送。" +
        (x.archived ? "重开后再按编号恢复。" : "") +
        "</p>" +
        taskSkillSuggestions(x) +
        (notes || blank("暂无任务记录")),
      paging +
        (x.archived
          ? btn("重新打开任务", "editTask:reopen")
          : btn("归档任务", "editTask:archive") +
            btn("记录进度或下一步", "editTask:note", "primary")),
      (action) => editTask(row, x, action),
    );
  }
  async function copyTask(summary = false) {
    const node = $(summary ? "taskSummary" : "taskCommand");
    return copyVisible(node, summary ? "工作摘要已复制" : "已复制任务指令");
  }
  let taskTimer,
    taskRequest = 0;
  function taskResults() {
    const id = ++taskRequest,
      box = $("results");
    clearTimeout(taskTimer);
    box.textContent = "正在查找…";
    taskTimer = setTimeout(async () => {
      try {
        const x = await api("tasks", {
          scope: taskScope,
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
          (rows.join("") ||
            (q || filter
              ? blank("没有匹配的任务") + btn("清除筛选", "clear")
              : data.sessions.length
                ? blank(
                    "还没有活跃任务。点上方「新建任务」，写下要做的事和下一步。",
                  )
                : blank("在 Codex 中发送「新建任务：周报」，再刷新这里。") +
                  btn("查看接入设置", "go:devices")));
      } catch (e) {
        if (id === taskRequest) box.textContent = e.message;
      }
    }, 120);
  }
  function taskView() {
    const group = data.sessions.find((s) => s.scope === taskScope)?.group;
    const repositories = new Set(
      data.sessions
        .filter((s) => s.scope === taskScope && s.repository)
        .map((s) => s.repository),
    );
    const repo = repositories.size === 1 ? [...repositories][0] : null;
    const related = repo
      ? data.sessions.filter((s) => s.repository === repo)
      : [];
    const across = related.some((s) => s.group !== group)
      ? btn("同仓库会话（" + related.length + "）", "repoScan:" + repo, "link")
      : "";
    const suffix = group ? ":" + group : "";
    const target = taskScope ? ":project-" + taskScope : "";
    const chooser = data.projects.length
      ? '<label>项目<select id="taskScope"><option value="">全部项目</option>' +
        data.projects
          .map(
            (p) =>
              '<option value="' +
              E(p.scope) +
              '" ' +
              (taskScope === p.scope ? "selected" : "") +
              ">" +
              E(p.name) +
              "</option>",
          )
          .join("") +
        "</select></label>"
      : "";

    return (
      title(
        "按项目主目录查看任务。其他工作目录可在历史会话中查看。",
        data.projects.length
          ? (data.sessions.length && (!taskScope || group)
              ? btn("整理历史会话", "scan" + suffix)
              : "") + btn("新建任务", "createtask" + target, "primary")
          : btn("查看创建方法", "prompts"),
      ) +
      panel(
        "我的任务",
        chooser + across + filterBar(["活跃", "归档", "全部"]),
        taskScope ? btn("修改显示名", "projectLabel", "link") : "",
      )
    );
  }

  const taskCommandFor = (row) =>
    (row.archived ? "重开任务 " : "恢复任务 ") + row.id;
  async function quickTask(index, home) {
    const row = (home ? data.recentTasks : taskRows)[index];
    if (!hooksReady()) return taskDialog(row);
    try {
      await navigator.clipboard.writeText(taskCommandFor(row));
      toast("指令已复制，请在对应项目的 Codex 会话发送");
    } catch {
      await taskDialog(row);
      await copyTask();
    }
  }
  const openTask = (index) => taskDialog(taskRows[index]);
  const taskNotes = (page) => taskDialog(currentTask, page);

  return {
    taskView,
    resumePanel,
    taskDialog,
    copyTask,
    taskResults,
    quickTask,
    openTask,
    taskNotes,
  };
})();

function displayProject(scope, fallback) {
  return (
    data.projects.find((p) => p.scope === scope)?.name ||
    data.sessions.find((s) => s.scope === scope)?.project ||
    fallback
  );
}

function createTaskDialog(group) {
  const projects = data.projects.map((p) => ({
    ...p,
    group: "project-" + p.scope,
  }));
  const chosen = data.sessions.find((s) => s.group === group);
  if (chosen) group = "project-" + chosen.scope;
  const nonce = crypto.randomUUID().replaceAll("-", "");
  const options = projects
    .map(
      (s) =>
        '<option value="' +
        E(s.group) +
        '" ' +
        (s.group === group ? "selected" : "") +
        ">" +
        E(s.name) +
        "</option>",
    )
    .join("");
  dialog(
    "新建任务",
    note(
      "保存到本机后，可把恢复指令复制到这个工作目录的 Codex 会话。请勿填写密码或密钥。",
    ) +
      '<label>项目<select id="taskProject"><option value="">选择一个项目</option>' +
      options +
      "</select></label>" +
      '<label>任务名称<input id="taskTitle" maxlength="40" placeholder="例如：整理周报"></label>' +
      '<label>下一步<input id="taskStep" maxlength="300" placeholder="例如：核对本周已合并的改动"></label>',
    save("保存并查看摘要"),
    async () => {
      const project = projects.find((s) => s.group === $("taskProject").value);
      if (!project) throw Error("请选择工作目录");
      const owner = $("taskTitle");
      const row = await api("task-create", {
        nonce,
        scope: project.scope,
        group: project.group,
        title: owner.value,
        step: $("taskStep").value,
      });
      await refresh();
      if ($("modal").open && owner === $("taskTitle")) await taskDialog(row);
    },
  );
}

function unsavedTask() {
  return (
    $("modal").open &&
    ["taskTitle", "taskStep", "taskNote"].some((id) => $(id)?.value.trim())
  );
}

async function editTask(row, detail, action) {
  const submit = async (fields = {}) => {
    const owner = $("dialogTitle");
    await api("task-change", {
      scope: row.scope,
      task: row.task,
      revision: detail.revision,
      action,
      ...fields,
    });
    await refresh();
    if ($("modal").open && owner === $("dialogTitle")) await taskDialog(row);
  };
  if (action === "note") {
    dialog(
      "记录工作 · " + detail.title,
      note(
        "保存后会保留历史记录。下次恢复任务时，优先提供最新的下一步和进度。",
      ) +
        '<label>记录类型<select id="taskKind">' +
        ["下一步", "进度", "约束", "决策", "待办"]
          .map((k) => "<option>" + k + "</option>")
          .join("") +
        "</select></label>" +
        '<label>内容<input id="taskNote" maxlength="300" placeholder="例如：核对最后一组测试结果"></label>',
      save("保存记录"),
      () => submit({ kind: $("taskKind").value, note: $("taskNote").value }),
    );
    return;
  }
  if (
    await askConfirmation(
      action === "archive"
        ? "归档此任务并解除当前会话关联？所有记录都会保留，可从归档列表重新打开。"
        : "将此任务重新放回活跃列表？",
    )
  )
    await submit();
}
