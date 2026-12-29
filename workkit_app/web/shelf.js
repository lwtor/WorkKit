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
function welcome(d) {
  const actions = d.localOnly
    ? localWelcomeActions(d)
    : [
        d.sessions.length ? btn("新建任务", "createtask", "", "plus") : "",
        btn("新建流程", "newrun", "", "plus"),
        btn("新增记忆", "newmem", "", "brain"),
        btn("提示语示例", "prompts", "", "rule"),
      ].join("");
  return (
    title(d.localOnly ? "仅本机工作台" : "") +
    '<div id="liveShelf" aria-live="polite">正在读取项目…</div><div class="row wrap quickActions">' +
    actions +
    "</div>"
  );
}
function shelfPage() {
  const books = page() === "books";
  return (
    title(
      books
        ? "搜索项目名称、章节标题和业务说明"
        : "按最近会话排列，候选目录可在管理列表中查看",
      btn("管理列表", "manageProjects", "link") + btn("全部任务", "allTasks"),
    ) +
    '<input class="shelfSearch" id="shelfQuery" type="search" aria-label="搜索项目和知识" placeholder="搜索项目、知识…"><div id="liveShelf" aria-live="polite">正在读取项目…</div>'
  );
}
function shelfCard(p) {
  return `<article class="panel shelfCard"><button class="projectName" data-a="projectHome:${E(p.scope)}"><span class="ico">${E(Array.from(p.name)[0] || "·")}</span>${E(p.name)}</button><p>${E(p.purpose || "暂无项目简介")}</p><div class="between wrap"><small>${p.time ? "最近会话 " + timeLabel(p.time * 1000) : "暂无关联会话"}</small>${btn(p.chapters.length + " 篇知识 →", "readPage:" + p.scope, "link")}</div></article>`;
}
function shelfHome(rows) {
  const p = rows[0];
  if (!p)
    return panel(
      "开始使用",
      note("在项目中进行开发对话，或从管理列表添加项目。") +
        btn("管理列表", "manageProjects", "primary"),
    );
  const ready = rows.filter((x) => x.chapters.length);
  const cards = (ready.length ? ready : rows).slice(0, 4);
  return `<header class="welcome"><small>${p.time ? "继续上次工作　 /　最近会话 " + timeLabel(p.time * 1000) : "我的项目"}</small><h2>${E(p.name)}</h2><p>${E(p.purpose)}</p><div class="row wrap">${btn("阅读知识库　→", "readPage:" + p.scope)}${btn("项目概览", "projectHome:" + p.scope)}</div></header>
 <div class="between shelfHeading"><h2>${ready.length ? "已建库项目" : "我的项目"}</h2>${btn("全部项目 →", "go:projects", "link")}</div><div class="shelfGrid">${cards.map(shelfCard).join("")}</div>
 ${p.commits.length ? panel("近期提交 · " + p.name, p.commits.map((c) => '<p class="shelfLine">' + E(c) + "</p>").join("")) : ""}
 ${
   ready.length
     ? panel(
         "知识状态",
         ready
           .slice(0, 5)
           .map((x) => {
             const old = x.chapters.filter((c) => c.old).length;
             return `<div class="between wrap shelfLine"><b>${E(x.name)}</b>${btn(x.chapters.length + " 篇　" + (old ? old + " 篇旧版参考" : "查看目录") + " →", "readPage:" + x.scope, "link")}</div>`;
           })
           .join(""),
       )
     : ""
 }`;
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
    const rows = visibleProjects().map((p) => {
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
      node.innerHTML = shelfHome(rows);
      return;
    }
    function show() {
      const term = input.value.trim().toLowerCase();
      const match = (s) => s.toLowerCase().includes(term);
      const cards = rows.filter((p) => match(p.name + " " + p.purpose));
      let result =
        page() === "projects" && cards.length
          ? '<div class="shelfGrid">' + cards.map(shelfCard).join("") + "</div>"
          : "";
      if (term || page() === "books")
        for (const p of rows) {
          const hits = p.chapters.filter((c) =>
            match([p.name, c.group, c.title, c.summary].join(" ")),
          );
          if (!hits.length) continue;
          result += `<section class="panel"><div class="between wrap"><h2>${E(p.name)}</h2>${btn("全部 " + p.chapters.length + " 篇 →", "readPage:" + p.scope, "link")}</div>${hits
            .slice(0, term ? hits.length : 4)
            .map(
              (c) =>
                `<button class="chapterLink" data-a="readPage:${E(p.scope)}:${E(encodeURIComponent(c.id))}"><b>${E(c.title)}</b><small class="${c.old ? "warn" : ""}">${c.old ? "旧版参考" : E(c.group)}</small><p>${E(c.summary)}</p></button>`,
            )
            .join("")}</section>`;
        }
      node.innerHTML =
        result ||
        note(
          term ? "没有匹配的项目或章节" : "暂无内容，可到管理列表查看项目。",
        );
    }
    input.oninput = show;
    show();
  } catch (error) {
    if (node === $("liveShelf")) node.textContent = error.message;
  }
}
