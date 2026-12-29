function render() {
  nav();
  const bodies = {
    home,
    manage,
    guide,
    projects: shelfPage,
    books: () =>
      bookScope()
        ? '<div id="projectBody" aria-live="polite">正在读取知识库…</div>'
        : shelfPage,
    tasks: taskView,
    learning: learningView,
    flows: flowPage,
    memory: () =>
      title(
        data.localOnly
          ? "本机偏好和任务历史"
          : "查看和维护 WorkKit 的本机记录与跨设备交接",
        (data.sessions.length ? btn("从会话提取偏好", "scan") : "") +
          btn("召回预览", "explain") +
          (data.localOnly ? "" : btn("新建共享记录", "newshare")) +
          btn("新增记忆", "newmem", "primary", "plus"),
      ) +
      '<details class="fold"><summary>记忆提炼与示例</summary>' +
      distillPanel(false) +
      "</details>" +
      panel(
        "记忆记录",
        '<div class="gap">' +
          (filter === "跨设备"
            ? ""
            : '<input class="search" id="scope" aria-label="筛选项目范围" list="scopes" placeholder="选择工作目录、全局或输入范围编号" maxlength="64" value="' +
              E(memScope) +
              '"><datalist id="scopes"><option value="全局"></option>' +
              data.projects
                .map(
                  (p) =>
                    `<option value="${E(p.name)}">${E(p.scope.slice(0, 8))}</option>`,
                )
                .join("") +
              "</datalist>") +
          filterBar([
            "全部",
            "偏好",
            "已暂停",
            "长期未注入",
            "任务",
            "进度",
            "下一步",
            "项目知识",
            "约束",
            "决策",
            "待办",
            ...(data.localOnly ? [] : ["跨设备"]),
          ]) +
          "</div>",
        btn("整理偏好", "reviews:candidates", "thin"),
      ),
    skills: () =>
      title(
        "选择技能，点「写提示语」描述目标，复制到 Codex。插件缓存不代表已启用。",
        btn("批量收藏", "bulkfav") + btn("技能包版本", "packages"),
      ) +
      panel(
        "已发现的技能",
        '<div class="gap">' +
          filterBar([
            "全部",
            "Codex",
            "Agents",
            "系统",
            "插件缓存",
            "同名",
            "收藏",
            "已记录使用",
          ]) +
          "</div>",
      ),
    assets: () =>
      data.localOnly
        ? localLibrary()
        : title(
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
    (sections.flatMap((x) => x[1]).includes(page()) &&
    !["tasks", "projects"].includes(page())
      ? '<a class="trail" href="#manage">← 管理</a>' + sectionLinks(page())
      : "") +
    bodies[page()]();
  if ($("liveShelf")) loadShelf();
  if (bookScope()) {
    if (!visibleProjects().some((p) => p.scope === bookScope()))
      $("projectBody").textContent = "项目不可用，请返回知识库选择项目。";
    else loadProject();
  }
  if ($("viewChoice"))
    $("viewChoice").onchange = (ev) => projectAction("pkTab", ev.target.value);
  if (page() === "tasks") {
    const view = { taskScope, projectTab };
    if (
      history.state?.taskScope !== taskScope ||
      history.state?.projectTab !== projectTab
    )
      history.replaceState(view, "");
    loadProject();
  }
  if ($("listFilter"))
    $("listFilter").onchange = (ev) =>
      dispatch("filter:" + ev.target.value).catch(err);
  results();
  if ($("q"))
    $("q").oninput = (e) => {
      taskPage = memPage = 1;
      q = e.target.value;
      results();
    };
  if ($("taskScope"))
    $("taskScope").onchange = (e) => {
      return projectAction("pkSelect", e.target.value);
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
    '<div class="between"><h2 id="dialogTitle">' +
    E(title) +
    "</h2>" +
    btn("关闭", "close", "link", "close") +
    '</div><div class="gap">' +
    body +
    '</div><div id="feedback" role="status"></div><div id="error" role="alert"></div><div class="row right wrap gap">' +
    buttons +
    "</div>";
  const modal = $("modal");
  if (!modal.open) modal.showModal();
  modal.scrollTop = 0;
  modal
    .querySelector(
      "textarea:not([readonly]),input:not([readonly]):not([type=checkbox])",
    )
    ?.focus({ preventScroll: true });
}
const save = (s = "保存") => btn(s, "ok", "primary");
function confirmAction(s, info, fn) {
  dialog(s, note(info), btn("取消", "close") + save("确认"), fn);
}

function syncRoute(restore = false) {
  closeOptions();
  if (!data) return;
  const book = bookScope();
  if (!book) pendingChapter = "";
  const deep = book || location.hash.match(/^#tasks\/([a-f0-9]{64})$/)?.[1];
  if (deep && !book) history.replaceState(null, "", "#tasks");
  if (!book && location.hash && !available(location.hash.slice(1)))
    history.replaceState(null, "", "#home");
  if ($("decision").open) $("decision").close("no");
  if ($("modal").open) $("modal").close();
  taskPage = memPage = 1;
  taskScope =
    book || (page() === "tasks" ? pendingTaskScope || deep || "" : "");
  projectTab = book
    ? "book"
    : pendingTaskScope === "*"
      ? "all"
      : pendingTaskScope
        ? "tasks"
        : "overview";
  // Only restore the current history entry on startup. Explicit links win.
  const saved = history.state;
  if (
    (restore === true || restore?.type === "hashchange") &&
    page() === "tasks" &&
    !deep &&
    !pendingTaskScope &&
    typeof saved?.taskScope === "string" &&
    [
      "overview",
      "book",
      "repo",
      "trace",
      "notes",
      "sessions",
      "tasks",
      "library",
      "pending",
      "all",
    ].includes(saved.projectTab)
  ) {
    taskScope = saved.taskScope;
    projectTab = saved.projectTab;
  }
  if (!book && projectTab === "book") {
    location.replace("#book/" + taskScope);
    return;
  }
  if (pendingTaskScope === "library") {
    taskScope = "";
    projectTab = "library";
  }
  if (projectTab === "all") taskScope = "";
  pendingTaskScope = "";
  memScope = filter = q = "";
  render();
  scrollTo(0, 0);
  $("content").focus({ preventScroll: true });
}

function askConfirmation(message) {
  const decision = $("decision");
  if (decision.open) return Promise.resolve(false);
  $("question").textContent = message;
  decision.returnValue = "no";
  return new Promise((resolve) => {
    // The native close event is queued. Remove the old handlers before
    // reopening so a fast second confirmation cannot consume the first event.
    const form = decision.querySelector("form");
    const finish = (accepted) => {
      form.removeEventListener("submit", submit);
      decision.removeEventListener("cancel", cancel);
      decision.removeEventListener("close", closed);
      if (decision.open) decision.close(accepted ? "yes" : "no");
      resolve(accepted);
    };
    const submit = (e) => {
      e.preventDefault();
      finish(e.submitter?.value === "yes");
    };
    const cancel = (e) => {
      e.preventDefault();
      finish(false);
    };
    const closed = () => {
      if (!decision.open) finish(false);
    };
    form.addEventListener("submit", submit);
    decision.addEventListener("cancel", cancel);
    decision.addEventListener("close", closed);
    decision.showModal();
  });
}

function discardWarning() {
  if (!$("modal").open) return "";
  if (unsavedSkill()) return "放弃未保存的技能资料修改？";
  const label = $("projectLabel");
  if (label && label.value !== label.defaultValue)
    return "放弃未保存的项目显示名？";
  if (unsavedTask()) return "放弃未保存的任务内容？";
  if ($("runNote")?.value.trim())
    return "离开后会丢失这一步尚未提交的结果。确认放弃？";
  if (
    $("messageSearch") &&
    [...$("modal").querySelectorAll("select")].some((el) => el.value)
  )
    return "放弃本次会话的导入选择？";
  return "";
}
$("modal").addEventListener("cancel", (e) => {
  if (discardWarning()) {
    e.preventDefault();
    dispatch("close").catch(err);
  }
});
