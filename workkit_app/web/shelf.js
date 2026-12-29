// Cache only within one dashboard snapshot; a refresh always reads fresh summaries.
const shelfCache = new WeakMap();
let pendingChapter = "";
function visibleProjects() {
  const recent = new Map();
  for (const s of data.sessions)
    if (s.assigned)
      recent.set(s.scope, Math.max(recent.get(s.scope) || 0, s.updated || 0));
  return data.projects
    .filter((p) => !p.kind || p.kind === "project")
    .map((p) => ({ ...p, time: recent.get(p.scope) || 0 }))
    .sort((a, b) => b.time - a.time);
}
function shelfPage() {
  const books = page() === "books",
    manageList = page() === "projects";
  const actions = manageList
    ? btn("管理列表", "manageProjects") + btn("全部任务", "allTasks")
    : books
      ? ""
      : btn("新建任务", "createtask", "primary", "plus");
  return `<div class="desk"><div class="deskHead"><h1>${books ? "知识库" : manageList ? "全部项目" : "我的项目"}</h1><div class="row wrap">${actions}</div></div>
 ${books || manageList ? '<input id="shelfQuery" type="search" aria-label="搜索项目和知识" placeholder="查找项目、章节或关键词">' : ""}
 <div id="liveShelf" aria-live="polite">正在读取项目…</div></div>`;
}
function chapterButton(p, c) {
  return `<button class="chapterLink" data-a="readPage:${E(p.scope)}:${E(encodeURIComponent(c.id))}"><b>${E(c.title)}</b><small>${c.old ? "旧版参考" : E(c.group)}</small><p>${E(c.summary)}</p></button>`;
}
function projectRow(p, index, books) {
  if (books) {
    const topics = new Map();
    for (const c of p.chapters) {
      const name = c.group || "其他";
      if (!topics.has(name)) topics.set(name, []);
      topics.get(name).push(c);
    }
    return `<section class="volume"><button class="entryBody" data-a="readPage:${E(p.scope)}"><strong>${E(p.name)}</strong><small>打开手册 →</small></button>
 <div class="topics">${[...topics].map(([name, list]) => `<details name="topic"><summary>${E(name)} <small>${list.length}</small></summary><div>${list.map((c) => chapterButton(p, c)).join("")}</div></details>`).join("")}</div></section>`;
  }
  return `<article class="entry"><button class="entryBody" data-a="projectHome:${E(p.scope)}"><span aria-hidden="true" class="glyph color${index % 4}">${ic("cube", 24)}</span>
 <span><strong>${E(p.name)}</strong><span class="excerpt">${E(p.purpose || "查看项目详情")}</span><small>${p.time ? "最近会话 · " + timeLabel(p.time * 1000) : "暂无关联会话"}</small></span></button>
 <button class="readLink" data-a="readPage:${E(p.scope)}">${p.chapters.length ? p.chapters.length + " 篇知识" : "查看知识库"} ${ic("arrow", 16)}</button></article>`;
}
function projectList(rows) {
  const books = page() === "books";
  const list = rows.map((p, i) => projectRow(p, i, books)).join("");
  if (!list)
    return (
      '<div class="blank">还没有可显示的项目。' +
      btn("管理项目", "manageProjects", "link") +
      "</div>"
    );
  return list;
}
function shelfSnapshot(snapshot) {
  if (!shelfCache.has(snapshot))
    shelfCache.set(
      snapshot,
      api("shelf").catch((error) => {
        shelfCache.delete(snapshot);
        throw error;
      }),
    );
  return shelfCache.get(snapshot);
}
async function loadShelf() {
  const node = $("liveShelf"),
    input = $("shelfQuery"),
    snapshot = data;
  try {
    const { shelves } = await shelfSnapshot(snapshot);
    if (node !== $("liveShelf")) return;
    const allRows = visibleProjects().map((p) => {
      const { chapters = [], commits = [] } = shelves[p.scope] || {};
      const purpose =
        (p.source === "手动填写" && p.summary) ||
        chapters.find((c) => c.group === "用途" && !c.old)?.summary ||
        p.ai_summary ||
        p.summary ||
        "";
      return { ...p, chapters, commits, purpose };
    });
    if (!input) {
      node.innerHTML =
        projectList(allRows.slice(0, 6)) +
        '<div class="deskEnd">' +
        btn("全部项目", "go:projects", "link") +
        btn("全部任务", "allTasks", "link") +
        "</div>" +
        (data.activeCount || data.runs.open.length
          ? '<details class="fold"><summary>继续任务与流程</summary>' +
            resumePanel() +
            "</details>"
          : "");
      return;
    }
    const spaces = (p) => (p.workspace || "本地项目").split(" · ");
    const options = [...new Set(allRows.flatMap(spaces))];
    const workspace = document.createElement("select");
    if (options.length > 1) {
      workspace.setAttribute("aria-label", "工作空间");
      workspace.add(new Option("全部工作空间", ""));
      options.forEach((x) => workspace.add(new Option(x, x)));
      if (options.includes(history.state?.workspace))
        workspace.value = history.state.workspace;
      workspace.onchange = () => {
        history.replaceState(
          { ...history.state, workspace: workspace.value },
          "",
        );
        show();
      };
      input.after(workspace);
    }
    function show() {
      const rows = allRows.filter(
        (p) => !workspace.value || spaces(p).includes(workspace.value),
      );
      const term = input.value.trim().toLowerCase();
      const match = (s) => s.toLowerCase().includes(term);
      const cards = rows.filter((p) => match(p.name + " " + p.purpose));
      let result = !term
        ? projectList(
            page() === "books" ? rows.filter((p) => p.chapters.length) : rows,
          )
        : page() === "projects" && cards.length
          ? projectList(cards)
          : "";
      if (term)
        for (const p of rows) {
          const hits = p.chapters.filter((c) =>
            match([p.name, c.group, c.title, c.summary].join(" ")),
          );
          if (!hits.length) continue;
          result += `<section class="panel"><div class="between wrap"><h2>${E(p.name)}</h2>${btn("全部 " + p.chapters.length + " 篇 →", "readPage:" + p.scope, "link")}</div>${hits.map((c) => chapterButton(p, c)).join("")}</section>`;
        }
      node.innerHTML =
        result ||
        note(
          term ? "没有匹配的项目或章节" : "暂无内容，可到管理列表查看项目。",
        );
    }
    input.value = history.state?.query || "";
    input.oninput = () => {
      history.replaceState({ ...history.state, query: input.value }, "");
      show();
    };
    show();
  } catch (error) {
    if (node === $("liveShelf")) node.textContent = error.message;
  }
}
