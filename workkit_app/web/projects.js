let selectedWorkspace = "",
  projectTab = "overview",
  projectNotes = [];
function attributionRow(s) {
  const i = data.sessions.indexOf(s);
  return `<article class="pkCard"><div class="between wrap"><strong>${E(s.project)} · ${E(s.key.slice(0, 6))}</strong>${pill(s.reason, "neutral")}</div><div class="between wrap"><small>${E(timeLabel(s.updated * 1000))}</small><div class="row wrap">${btn("预览", "past:" + i, "link")}${btn("调整归属", "pkMove:" + i, "thin")}</div></div></article>`;
}
function attributionDialog(s) {
  const options = data.projects
    .map(
      (p) =>
        `<option value="${E(p.scope)}" ${s.assigned && s.scope === p.scope ? "selected" : ""}>${E(p.name)}</option>`,
    )
    .join("");
  dialog(
    "调整会话归属",
    note(s.project + " · " + s.reason) +
      `<label>目标项目<select id="pkTarget"><option value="auto">恢复自动识别</option><option value="" ${s.manual && !s.assigned ? "selected" : ""}>保持未归属</option>${options}</select></label>` +
      note(
        "仅修改本机会话关联和后续记忆范围。已有任务、笔记和原始对话保留在原处。",
      ),
    btn("保存归属", "pkSave", "primary"),
    async () => {
      const scope = $("pkTarget").value;
      await api("session-project", { key: s.key, scope });
      $("modal").close();
      if (scope && scope !== "auto") {
        taskScope = scope;
        projectTab = "sessions";
      }
      await refresh();
    },
  );
}
function cardSummary(p) {
  return `<p class="projectPurpose" id="projectPurpose">${E(p.summary || "尚未找到项目用途说明")}</p><details class="projectMeta"><summary>项目资料与设置</summary><small>${E([p.workspace, p.folder, p.source, p.release].filter(Boolean).join(" · "))}</small><div class="row wrap">${btn("编辑简介", "pkIntro:" + p.scope, "link")}${btn("移出列表", "pkHide:" + p.scope, "link")}</div>${p.ai_summary || p.ai_category || p.ai_related ? note("会话摘要 · " + [p.ai_category, p.ai_summary, p.ai_related].filter(Boolean).join(" · ")) : ""}</details>`;
}
function projectOverview(result) {
  const p = data.projects.find((x) => x.scope === taskScope);
  const file = result.files.find((x) => x.kind === "项目概览");
  const auto = file ? null : result.portrait;
  const doc = file ? JSON.parse(file.summary) : auto?.sections || {};
  function citation(key, index) {
    const paths = auto?.links?.[key]?.[index];
    return paths?.length
      ? `<details class="sourceRefs"><summary>源码依据 · ${paths.length}</summary>${paths.map((path) => `<p><code>${E(path)}</code></p>`).join("")}</details>`
      : "";
  }
  const readme = result.files
    .find((x) => x.path === "README.md")
    ?.summary.split(" · ")[0];
  if (p.source !== "手动填写") {
    const purpose = doc["用途"]?.[0] || p.summary || readme;
    if (purpose) $("projectPurpose").textContent = purpose;
  }
  const section = (name, rows, css = "", key = name) =>
    !rows?.length
      ? ""
      : `<section class="pkCard pcBlock"><h3>${E(name)}</h3><div class="pcRows ${css}">${rows
          .map((row, i) => {
            const [title, ...body] = row.split("｜");
            return `<div>${css === "steps" ? "<b>" + (i + 1) + "</b>" : ""}<strong>${E(title)}</strong><p>${E(body.join("｜"))}</p>${citation(key, i)}</div>`;
          })
          .join("")}</div></section>`;
  const guides = result.guides.filter((g) => !g.path.startsWith("AI "));
  const facts = guides.length ? guides : result.guides;
  const flow = facts
    .filter((g) => !/(架构|概览|入口与分层)/.test(g.title))
    .slice(0, 5)
    .map((g) => g.title + "｜" + g.body);
  const arch = facts
    .filter((g) => /(架构|概览|入口与分层)/.test(g.title))
    .map((g) => g.title + "｜" + g.body);
  const areas = new Map();
  for (const f of result.files.filter((f) => f.kind === "源码")) {
    const dir =
      f.path.split("/").slice(0, -1).slice(0, 2).join("/") || "根目录";
    areas.set(dir, (areas.get(dir) || 0) + 1);
  }
  const dirs = [...areas]
    .sort((a, b) => b[1] - a[1])
    .slice(0, 6)
    .map(([d, n]) => d + "｜" + n + " 个源码文件");
  const head = result.heads
    .map(
      (h) =>
        `<div class="between wrap"><small>${E(h.name)} · ${E(h.revision)} · ${file ? "docs/PROJECT.md" : auto?.sections ? "AI 概览 · 依据已提交源码" : "仓库索引"}</small>${btn("检索源码", "pkTab:repo", "link")}</div>`,
    )
    .join("");
  const history = result.heads
    .map(
      (h) =>
        `<section class="pkCard pcBlock"><h3>近期提交 · ${E(h.name)}</h3>${h.commits.map((c) => `<p><code>${E(c.split(" ")[0])}</code>　${E(c.slice(c.indexOf(" ") + 1))}</p>`).join("")}</section>`,
    )
    .join("");
  const hint = file ? "" : result.overview_status;
  const changes = result.heads
    .filter((h) => h.delta)
    .map((h) => {
      const d = h.delta;
      const affected =
        !file && !auto?.sections && d.affected.length
          ? "旧概览直接引用的文件有变化，涉及" + d.affected.join("、")
          : "";
      return `<details class="pkCard sourceRefs"><summary>${E(h.name)} · 上次索引到本次 ${E(d.before)} → ${E(d.after)} · ${E(d.groups.map((g) => g.label + " " + g.count).join(" / ") || "索引文件无变化")}</summary>${affected ? note(E(affected)) : ""}${d.groups.map((g) => `<h4>${E(g.label)} · ${g.count}</h4>${g.paths.map((f) => `<p><code>${E(f)}</code></p>`).join("")}${g.count > g.paths.length ? "仅显示前 12 项" : ""}`).join("")}</details>`;
    })
    .join("");
  return (
    head +
    (p.source === "手动填写" ? "" : citation("用途", 0)) +
    (hint ? note(hint) : "") +
    '<details class="fold"><summary>功能、流程与架构</summary>' +
    section("已实现的功能", doc["已实现"], "features", "已实现") +
    section(
      doc["业务流程"]
        ? "业务流程"
        : guides.length
          ? "功能导读"
          : "AI 导读 · 静态推断",
      doc["业务流程"] || flow,
      doc["业务流程"] ? "steps" : "",
    ) +
    section(
      doc["架构"] || arch.length ? "系统架构" : "源码分布",
      doc["架构"] || (arch.length ? arch : dirs),
      "features",
      "架构",
    ) +
    section("尚未完成", doc["尚未完成"]) +
    "</details>" +
    (changes || history
      ? '<details class="fold"><summary>代码变更与提交</summary>' +
        changes +
        history +
        "</details>"
      : "")
  );
}
function projectLibrary() {
  const sections = [
    ["candidate", "候选目录"],
    ["release", "发布仓库"],
    ["hidden", "已移出"],
    ["project", "当前项目"],
  ];
  return (
    btn("返回项目", "pkTab:overview") +
    note(
      "这里的调整只影响本机项目列表。移出或恢复不会删除文件，也不会合并会话和记忆。",
    ) +
    sections
      .map(([kind, label]) => {
        const rows = data.projects.filter(
          (p) => (p.kind || "project") === kind,
        );
        if (!rows.length) return "";
        return (
          "<h2>" +
          label +
          " · " +
          rows.length +
          "</h2>" +
          rows
            .map(
              (p) =>
                `<article class="pkCard"><div class="between wrap"><strong>${E(p.name)}</strong><small>${E(p.why || "已登记")}</small></div><p>${E(p.summary || "没有找到可靠的项目简介")}</p><div class="row wrap">${kind !== "project" ? btn("加入项目", "pkShow:" + p.scope, "thin") : btn("打开项目", "pkSelect:" + p.scope, "thin")}${kind !== "hidden" ? btn("移出列表", "pkHide:" + p.scope, "link") : ""}${p.why === "手动设置" ? btn("恢复自动分类", "pkReset:" + p.scope, "link") : ""}</div></article>`,
            )
            .join("")
        );
      })
      .join("")
  );
}
async function cardAction(key, scope) {
  const p = data.projects.find((p) => p.scope === scope);
  if (!p) return;
  if (key === "pkIntro")
    return dialog(
      "编辑项目简介",
      note(p.name + " · 仅保存在本机。清空后恢复从文档提取的简介。") +
        `<input id="pkIntroValue" aria-label="项目简介" maxlength="180" value="${E(p.summary || "")}">`,
      btn("保存简介", "pkSave", "primary"),
      async () => {
        await api("project-card", {
          scope,
          field: "summary",
          value: $("pkIntroValue").value,
        });
        $("modal").close();
        await refresh();
      },
    );
  await api("project-card", {
    scope,
    field: "mode",
    value: key === "pkShow" ? "project" : key === "pkHide" ? "hidden" : "",
  });
  if (key === "pkShow") {
    taskScope = scope;
    projectTab = "overview";
    selectedWorkspace = "";
  }
  if (key === "pkHide" && taskScope === scope) {
    taskScope = "";
    projectTab = "library";
  }
  await refresh();
}
function projectView() {
  const stats = (s) => data.projectInfo?.[s] || {};
  const pending = data.sessions.filter((s) => !s.assigned);
  const count = (s) =>
    data.sessions.filter((r) => r.assigned && r.scope === s).length;
  const projects = data.projects
    .filter((p) => !p.kind || p.kind === "project")
    .sort(
      (a, b) =>
        Number(!!stats(b.scope).files) - Number(!!stats(a.scope).files) ||
        count(b.scope) - count(a.scope) ||
        (stats(b.scope).notes || 0) - (stats(a.scope).notes || 0),
    );
  const selected = projects.find((p) => p.scope === taskScope) || projects[0];
  const header = title(
    `${projects.length} 个项目 · 已关联 ${data.sessions.length - pending.length} 份会话`,
    btn("全部项目", "go:projects", "link") +
      btn("管理列表", "pkTab:library", "link") +
      btn("未归属 " + pending.length, "pkTab:pending", "link") +
      btn("流程记录", "go:flows", "link") +
      btn("全部任务", "pkTab:all"),
  );
  if (projectTab === "library") return header + projectLibrary();
  if (projectTab === "pending")
    return (
      header +
      btn("返回项目", "pkTab:overview") +
      note("没有可靠依据的会话保留在此，选择项目后可随时恢复自动识别。") +
      (pending.map(attributionRow).join("") || blank("全部会话均已关联"))
    );
  if (projectTab === "all") {
    taskScope = "";
    return (
      header +
      btn("返回项目", "pkTab:overview") +
      filterBar(["活跃", "归档", "全部"])
    );
  }
  if (!selected)
    return (
      header +
      panel(
        "从一次工作开始",
        note(
          "目录和仓库只作为候选。到 AI 整理导入历史，或在管理列表中添加项目。",
        ) +
          btn("整理会话", "go:learning", "primary") +
          btn("查看创建方法", "prompts"),
      )
    );
  if (projectTab === "book" && taskScope !== selected.scope)
    projectTab = "overview";
  taskScope = selected.scope;
  const sessions = data.sessions.filter(
    (s) => s.assigned && s.scope === taskScope,
  );
  const info = stats(taskScope);
  const list = projects
    .map(
      (p) =>
        `<button title="${E(p.summary || p.name)}" data-workspace="${E(p.workspace || "本地项目")}" data-a="pkSelect:${E(p.scope)}" aria-pressed="${p === selected}"><b>${E(Array.from(p.name)[0]?.toUpperCase() || "·")}</b><span>${E(p.name)}</span><small style="margin-left:auto">${count(p.scope)}</small></button>`,
    )
    .join("");
  const tabs = [
    ["overview", "概览", null],
    ["book", "知识库", null],
    ["repo", "检索源码", info.files],
    ["trace", "需求追踪", null],
    ["notes", "需求与决策", info.notes],
    ["sessions", "会话", sessions.length],
    ["tasks", "任务", info.tasks],
  ]
    .map(
      ([key, label, count]) =>
        `<button aria-pressed="${projectTab === key}" data-a="pkTab:${key}">${label} ${count === null ? "" : "<small>" + (count || 0) + "</small>"}</button>`,
    )
    .join("");
  const group = sessions[0]?.group;
  const repo = sessions[0]?.repository;
  const related =
    repo &&
    sessions.every((s) => s.repository === repo) &&
    data.sessions.some((s) => s.repository === repo && s.group !== group);
  let body = '<div id="projectBody" aria-live="polite">正在读取项目…</div>';
  if (projectTab === "tasks") body = filterBar(["活跃", "归档", "全部"]);
  if (projectTab === "sessions")
    body =
      (group ? btn("整理历史会话", "scan:" + group) : "") +
      (related ? btn("同仓库会话", "repoScan:" + repo, "link") : "") +
      (sessions.map(attributionRow).join("") || "暂无关联会话");
  return (
    header +
    `<div class="pk"><div class="pkList"><select id="pkWorkspace" aria-label="工作空间" style="width:100%;margin-bottom:8px"><option value="">全部工作空间</option>${[...new Set(projects.flatMap((p) => (p.workspace || "本地项目").split(" · ")))].map((n) => `<option>${E(n)}</option>`).join("")}</select><input id="pkFind" aria-label="筛选项目" placeholder="搜索 ${projects.length} 个项目">${list}</div><select id="taskScope" aria-label="选择项目">${projects.map((p) => `<option value="${E(p.scope)}" ${selected === p ? "selected" : ""}>${E(p.name)}</option>`).join("")}</select>
<div class="pkMain"><div class="pkHero"><div class="between"><h2>${E(selected.name)}</h2><div class="row wrap">${btn("修改显示名", "projectLabel", "link")}${btn("新建任务", "createtask:project-" + taskScope, "primary")}</div></div>${cardSummary(selected)}<div class="pkTabs">${tabs}</div></div>${body}</div></div>`
  );
}
function noteCard(item, index) {
  const [topic, ...parts] = item.body.split("：");
  const [category, ...name] = topic.split("·");
  const heading = parts.length && name.length;
  const tags = [
    item.evidence_label,
    item.origin,
    "#" + item.id,
    "v" + item.version,
    timeLabel(item.at * 1000),
    item.stale ? "超过 90 天，建议复核" : "",
    item.similar.length ? "相近条目 #" + item.similar.join("、#") : "",
  ].filter(Boolean);
  return `<article class="pkCard"><h3><small>${E(heading ? category : "项目知识")}</small>${E(heading ? name.join("·") : "条目 #" + item.id)}</h3><p>${E(heading ? parts.join("：") : item.body)}</p><div class="between"><small>${E(tags.join(" · "))}</small><div class="row wrap">${item.similar.length ? btn("对照原文", "pkCompare:" + index, "link") : ""}${btn("依据与版本", "pkDetail:" + index, "link")}</div></div></article>`;
}
async function loadProject() {
  const search = $("pkFind");
  if (search)
    search.oninput = () =>
      search.parentNode
        .querySelectorAll("button")
        .forEach(
          (b) =>
            (b.hidden =
              ($("pkWorkspace").value &&
                !b.dataset.workspace
                  .split(" · ")
                  .includes($("pkWorkspace").value)) ||
              !b
                .querySelector("span")
                .textContent.toLowerCase()
                .includes(search.value.trim().toLowerCase())),
        );
  if (search) {
    const select = $("pkWorkspace");
    if (Array.from(select.options).some((o) => o.value === selectedWorkspace))
      select.value = selectedWorkspace;
    select.onchange = () => {
      selectedWorkspace = select.value;
      search.oninput();
    };
    search.oninput();
  }
  const box = $("projectBody");
  if (!box) return;
  try {
    if (projectTab === "book") {
      const scope = taskScope;
      const project = data.projects.find((p) => p.scope === scope);
      const [trace, repo] = await Promise.all(
        ["trace-list", "repo-list"].map((op) => api(op, { scope })),
      );
      if (box !== $("projectBody") || !project) return;
      box.textContent = "";
      openHandbook(box, project, trace, repo);
      return;
    }
    if (projectTab === "trace") {
      const result = await api("trace-list", { scope: taskScope });
      if (box !== $("projectBody")) return;
      box.innerHTML = traceView(result);
      if (!$("traceQuery")) return;
      const filter = () => {
        let visible = 0;
        for (const el of box.querySelectorAll("[data-trace]")) {
          const item = result.items[Number(el.dataset.trace)];
          const status = $("traceStatus").value;
          const show =
            (!status || item.status === status) &&
            el.textContent
              .toLowerCase()
              .includes($("traceQuery").value.trim().toLowerCase());
          el.style.display = show ? "" : "none";
          if (show) visible++;
        }
        $("traceEmpty").hidden = !!visible;
      };
      $("traceQuery").oninput = filter;
      $("traceStatus").onchange = filter;
      return;
    }
    const repo = projectTab === "repo" || projectTab === "overview";
    const result = await api(repo ? "repo-list" : "knowledge-list", {
      scope: taskScope,
    });
    if (box !== $("projectBody")) return;
    if (projectTab === "overview") {
      box.innerHTML = projectOverview(result);
      return;
    }
    if (repo) {
      if (!result.heads.length) {
        box.textContent =
          "尚未建立索引。在已登记的 Git 仓库开启 Codex 会话后，WorkKit 会读取已提交的文件。";
        return;
      }
      box.innerHTML =
        result.heads
          .map(
            (h) =>
              `<details class="pkCard"><summary>近期提交 · ${E(h.name)} @ ${E(h.revision)}</summary>${h.commits.map((c) => `<p>${E(c)}</p>`).join("")}</details>`,
          )
          .join("") +
        '<input id="pkFiles" aria-label="搜索仓库" placeholder="搜索功能、模块、路径或函数名"><small>在项目会话发送「生成项目导读」可根据当前提交重新归纳。</small><div id="pkEdges"></div><div id="pkGuides"></div><div id="pkPaths"></div>';
      if (result.outdated.length) {
        const status = document.createElement("p");
        status.className = "pkCard";
        status.textContent =
          "源码已变化，已隐藏：" +
          result.outdated.join("、") +
          "。在项目会话发送「更新项目导读」只重写受影响章节。";
        $("pkFiles").before(status);
      }
      const files = $("pkFiles");
      files.oninput = () => {
        const words = files.value.trim().toLowerCase().split(/\s+/);
        const matches = (text) =>
          words.every((word) => text.toLowerCase().includes(word));
        const edges = result.relations.filter(matches);
        $("pkEdges").innerHTML = edges.length
          ? `<details class="pkCard" ${files.value.trim() ? "open" : ""}><summary>模块依赖与静态调用 · ${edges.length}</summary><small>左侧引用右侧 · 最多展示 40 条，未验证运行时路径</small>${edges
              .slice(0, 40)
              .map((e) => `<p><code>${E(e)}</code></p>`)
              .join("")}</details>`
          : "";
        const guides = result.guides
          .filter((g) => matches([g.title, g.body, ...g.links].join(" ")))
          .sort((a, b) => Number(matches(b.title)) - Number(matches(a.title)));
        $("pkGuides").innerHTML = guides
          .map(
            (g) =>
              `<article class="pkCard"><h3>${g.path.startsWith("AI ") ? "<small>AI 导读</small>" : ""}${E(g.title)}</h3><p>${E(g.body)}</p><details><summary>源码入口 · ${g.links.length}</summary>${g.links.map((x) => `<p><code>${E(x)}</code></p>`).join("")}<small>${E(g.path)}</small></details></article>`,
          )
          .join("");
        const hits = result.files.filter(
          (f) =>
            f.kind !== "项目概览" &&
            f.kind !== "知识" &&
            matches(f.path + " " + f.summary),
        );
        $("pkPaths").innerHTML =
          `<small>匹配 ${hits.length} 个文件 · 最多显示 50 个</small>` +
          hits
            .slice(0, 50)
            .map(
              (f) =>
                `<details class="pkCard"><summary>${E(f.path)}</summary><p>${E(f.summary || f.kind)}</p></details>`,
            )
            .join("");
      };
      files.oninput();
      return;
    }
    projectNotes = result.items;
    const category = (r) =>
      r.evidence_label?.startsWith("需求记录")
        ? "需求"
        : r.evidence_label?.startsWith("决策依据")
          ? "决策"
          : r.body.startsWith("开发经验·")
            ? "经验"
            : "其他";
    const cards = (active, accept = () => true) =>
      projectNotes
        .map((r, i) => (r.active === active && accept(r) ? noteCard(r, i) : ""))
        .join("");

    const brief = result.brief
      .map(
        (x) =>
          `<article class="pkCard"><h3>${x.remote ? "跨端 · " : ""}${E(x.title)}</h3><p>${E(x.body)}</p><p><strong>如何验证　</strong>${E(x.check)}</p>${x.refs
            .map((id) => {
              const j = projectNotes.findIndex((r) => String(r.id) === id);
              return j < 0 ? "" : btn("依据 #" + id, "pkDetail:" + j, "link");
            })
            .join("")}</article>`,
      )
      .join("");

    box.innerHTML = `<div class="between"><strong>项目共识 · ${E(result.status)}</strong>${btn("如何积累知识？", "pkHelp", "link")}</div>${brief || "<p>累积两条以上知识后，在项目会话发送「整合项目知识」。</p>"}<div class="row wrap gap"><select id="pkCategory" aria-label="按笔记分类筛选">${["全部", "需求", "决策", "经验", "其他", "相近", "已停用"].map((x) => `<option>${x}</option>`).join("")}</select><input id="pkNoteSearch" type="search" aria-label="搜索项目笔记" placeholder="搜索主题、正文或编号"><small id="pkCount"></small></div><div id="pkResults"></div>`;
    function filterNotes() {
      const kind = $("pkCategory").value,
        term = $("pkNoteSearch").value.trim().toLowerCase();
      const accept = (r) =>
        (kind === "全部" ||
          kind === "已停用" ||
          category(r) === kind ||
          (kind === "相近" && r.similar.length)) &&
        (r.body + " #" + r.id).toLowerCase().includes(term);
      const html = cards(kind !== "已停用", accept);
      $("pkResults").innerHTML = html || "<p>没有匹配的笔记。</p>";
      $("pkCount").textContent =
        $("pkResults").querySelectorAll("article").length + " 条";
    }
    $("pkCategory").onchange = filterNotes;
    $("pkNoteSearch").oninput = filterNotes;
    filterNotes();
  } catch (e) {
    box.textContent = e.message;
  }
}
async function projectAction(key, n) {
  if (["pkShow", "pkHide", "pkIntro", "pkReset"].includes(key))
    return cardAction(key, n);
  if (key === "pkMove") return attributionDialog(data.sessions[Number(n)]);
  if (key === "pkSave") return dialogFn();
  if (key === "pkTab" && n === "book") return dispatch("readPage:" + taskScope);
  if (key === "pkSelect" || key === "pkTab") {
    if (key === "pkSelect") {
      taskScope = n;
      projectTab = "overview";
    } else projectTab = n;
    taskPage = 1;
    filter = q = "";
    return render();
  }
  if (key === "pkHelp")
    return dialog(
      "如何积累知识？",
      "在两端登记相同项目别名并配对私库。在来源会话发送「共享项目共识」，另一端发送「接收项目共识」。只共享当前快照，可发送「撤销项目共识」。启用 WorkKit 钩子后，在项目中正常开发即可。发送「整合项目知识」可重新归纳实施原则与验收方式。要补充过去的决策，在对应 Codex 会话发送「复盘项目历史」。可在「依据与版本」核对复盘原话，停用后不再召回。",
      "",
    );
  const [index, version] = n.split("-");
  const item = projectNotes[index],
    scope = taskScope;
  if (key === "pkCompare") {
    const rows = [
      item,
      ...projectNotes.filter((x) => item.similar.includes(x.id)),
    ];
    return dialog(
      "相近笔记对照",
      "<p>相似内容可能表达不同约束，原文均已保留。</p>" +
        rows
          .map(
            (x) =>
              `<article class="pkCard"><small>#${x.id} · ${E(x.origin)} · v${x.version}</small><p>${E(x.body)}</p></article>`,
          )
          .join(""),
      "",
    );
  }
  if (key === "pkDetail") {
    const evidence = item.sources
      .map(
        (s, j) =>
          `<p>${
            s.origin === "会话复盘"
              ? btn("查看原话 " + (j + 1), "pkSource:" + index + "-" + j)
              : E(s.origin)
          } <small>${E([s.period, timeLabel(s.at * 1000)].filter(Boolean).join(" · "))}</small></p>`,
      )
      .join(" ");
    dialog(
      "知识 #" + item.id + " · v" + item.version,
      `<small>${E(item.evidence_label || "")}</small><p>${E(item.body)}</p><div class="gap">${evidence || "没有可回溯的会话原文"}</div><div id="pkQuote"></div>` +
        item.history
          .map(
            (h) =>
              `<p class="gap">v${h.version} · ${E(h.body)}${btn("恢复此版本", "pkRestore:" + index + "-" + h.version, "link")}</p>`,
          )
          .join(""),
      btn(item.active ? "停用" : "重新启用", "pkToggle:" + index),
    );
    return;
  }
  if (key === "pkSource") {
    const el = $("pkQuote");
    el.textContent = "正在核对来源…";
    const res = await api("knowledge-evidence", {
      scope,
      key: item.sources[version].source,
    });
    el.textContent = res.text || "当前未找到对应的原话";
    return;
  }
  if (!["pkRestore", "pkToggle"].includes(key)) return;
  const action =
    key === "pkRestore" ? "restore" : item.active ? "retire" : "resume";
  if (
    !(await askConfirmation(
      {
        restore: "恢复该版本并保留当前版本记录？",
        retire: "停用后该知识不再被召回，确认停用？",
        resume: "重新启用此条知识？",
      }[action],
    ))
  )
    return;
  await api("knowledge-change", {
    id: item.id,
    scope,
    action,
    version: Number(version),
    rev: item.rev,
  });
  $("modal").close();
  await refresh();
}

function traceView(result) {
  const items = result.items || [];
  if (!items.length)
    return blank(
      "暂无需求证据。需有已归属主会话和唯一代码仓库。可在 AI 整理中启用需求追踪。",
    );
  const usage = result.usage || {};
  const statuses = [...new Set(items.map((x) => x.status))];
  const summary = items.filter((x) => x.status === "相关测试通过").length;
  return (
    panel(
      "需求追踪 · " + items.length + " 项",
      note(
        "索引 " +
          result.revision +
          " · 归纳 " +
          result.source +
          " · 验证 " +
          (result.tested || "暂无") +
          " " +
          result.platform,
      ) +
        note(
          "本次采样 " +
            result.sampled +
            " / " +
            result.total +
            " 条用户片段 · " +
            (result.agent
              ? "当前 Agent 归纳，无独立调用"
              : N((usage.input_tokens || 0) + (usage.output_tokens || 0)) +
                " Token") +
            " · " +
            summary +
            " 项有相关测试通过。代码和用例由 AI 关联，仍需核对验收条件。",
        ) +
        '<div class="row wrap"><input class="search" id="traceQuery" placeholder="搜索需求、文件或用例" aria-label="搜索需求"><select id="traceStatus" aria-label="验证状态"><option value="">全部状态</option>' +
        statuses.map((s) => "<option>" + E(s) + "</option>").join("") +
        "</select></div>",
    ) +
    '<div class="gap" id="traceItems">' +
    items
      .map(
        (r, i) =>
          `<article class="pkCard" data-trace="${i}" style="overflow-wrap:anywhere"><div class="between wrap"><h3>${E(r.title)}</h3>${pill(r.status)}</div><p>${E(r.goal)}</p>
       ${r.evolution && !["无", "空", "-"].includes(r.evolution) ? note("演进 · " + r.evolution) : ""}
       ${r.assessment ? note((r.status === "关联文件变化" || r.historical ? "历史判断 · " : "实现判断 · ") + r.assessment) : ""}
       ${r.past.map((x) => note("旧要求 · " + x.rev + " · " + x.goal)).join("")}
       <p><strong>待核实</strong>　${E(r.gap)}</p>
       <details><summary>依据 · ${r.sources.length} 条原话 · ${r.paths.length} 个代码入口 · ${r.outcomes.length} 个用例</summary>
       ${r.sources.map((x) => `<p><small>${E(x.at.replace("T", " "))} · ${E(x.key.slice(0, 7))}</small><br>${E(x.text)}</p>`).join("")}
       ${r.paths.map((p, j) => `<p><code>${E(p)}</code><br><small>${E(r.summaries[j])}</small></p>`).join("")}
       ${r.outcomes.map((o) => `<p>${pill(o.status)} <code>${E(o.case)}</code></p>`).join("")}</details></article>`,
      )
      .join("") +
    '</div><div id="traceEmpty" hidden>没有匹配的需求</div>'
  );
}
