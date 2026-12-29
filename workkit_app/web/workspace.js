function sectionLinks(key) {
  if (!data.localOnly) return "";
  const groups = [
    [
      ["tasks", "项目中心"],
      ["flows", "流程记录"],
    ],
    [
      ["assets", "能力概览"],
      ["skills", "全部技能"],
    ],
  ];
  const group = groups.find((options) =>
    options.some(([name]) => key === name),
  );
  return group
    ? '<nav class="tabs workspaceTabs" aria-label="切换视图">' +
        group
          .map(([name, label]) =>
            btn(label, "go:" + name, key === name ? "on" : ""),
          )
          .join("") +
        "</nav>"
    : "";
}

function localWelcomeActions(d) {
  return (
    '<p class="welcomeHelp">' +
    (d.activeCount
      ? "打开任务，更新下一步，或把工作摘要带到新会话。"
      : d.projects.length
        ? "选一个项目，写下要做的事。下次开新会话，复制摘要就能接着做。"
        : "从 Codex 开始一次对话，再回到这里刷新。") +
    '</p><div class="row wrap">' +
    (d.projects.length
      ? btn("新建任务", "createtask", "", "plus") +
        (d.sessions.length ? btn("从历史会话创建任务", "scan") : "")
      : "") +
    btn("提示语示例", "prompts", "", "rule") +
    "</div>"
  );
}

function workspaceOption(icon, title, description, action) {
  return (
    '<button class="workspaceOption" data-a="' +
    E(action) +
    '">' +
    ico(icon) +
    "<span><b>" +
    E(title) +
    "</b><small>" +
    E(description) +
    "</small></span>" +
    ic("arrow", 16) +
    "</button>"
  );
}
function localHome() {
  const d = data;
  const started = d.activeCount || d.runs.open.length;
  return (
    title("仅本机工作台", localWelcomeActions(d)) +
    '<div class="col">' +
    distillPanel(true) +
    (started
      ? resumePanel()
      : panel(
          "初次使用",
          '<div class="workspaceOptions">' +
            workspaceOption(
              "brain",
              "记住我的要求",
              "例如，周报先写结论。可限定项目。",
              "newmem",
            ) +
            workspaceOption(
              "skill",
              "找技能帮忙",
              "挑选技能，写一条能发给 Codex 的提示语。",
              "go:skills",
            ) +
            workspaceOption(
              "flow",
              "按清单做事",
              "从周报或交接模板开始，逐步记录结果。",
              "newrun",
            ) +
            "</div>",
        )) +
    archivePanel() +
    (d.memories.length
      ? panel(
          "最近记忆",
          d.memories
            .slice(0, 3)
            .map((m, i) => memRow(m, i))
            .join(""),
          btn("查看全部", "go:memory", "link"),
        )
      : "") +
    '<div class="row wrap">' +
    btn("使用统计", "go:tokens", "link", "chart") +
    btn("检查接入", "go:devices", "link", "pc") +
    "<small>" +
    (!d.turns
      ? "暂未收到 Codex 请求，工作摘要可直接使用。"
      : "本机累计收到 " + N(d.turns) + " 次提示请求。") +
    "</small></div></div>"
  );
}

function editProjectLabel() {
  const project = data.projects.find((p) => p.scope === taskScope);
  if (!project) throw Error("请选择工作目录");
  dialog(
    "修改项目显示名",
    note(
      "只影响本机工作台。目录、命令行别名和项目记忆范围都不会改变。清空后保存可恢复原名。",
    ) +
      '<label>显示名<input maxlength="40" id="projectLabel" placeholder="' +
      E(project.name) +
      '" value="' +
      E(project.custom || "") +
      '"></label>',
    save(),
    () =>
      run("project-label", {
        scope: project.scope,
        previous: project.custom || "",
        label: $("projectLabel").value,
      }),
  );
}
