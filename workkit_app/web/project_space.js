let currentVolume = null;
const currentProject = () =>
  data?.projects.find(
    (p) => p.scope === projectRoute()?.[1] && (!p.kind || p.kind === "project"),
  );
const projectLink = (slug = "", scope = taskScope) =>
  "#p/" + scope + (slug ? "/" + slug : "");
const chapterLink = (p) => projectLink("topic/" + p.key);
const recentText = (s) =>
  (s || "")
    .replace(/^[a-f0-9]{7,64}\s+/, "")
    .replace(/^(fix|feat|docs|chore|refactor)(\([^)]+\))?:\s*/i, "");

function renderProjects() {
  $("content").innerHTML =
    `<div class="picker"><div class="between wrap"><h1>我的项目</h1>${btn("管理列表", "manageProjects", "link")}</div>
 ${
   data.projects.length
     ? '<label class="projectQuery">' +
       ic("search") +
       '<input id="projectQuery" type="search" placeholder="查找项目" aria-label="项目名称或用途"></label><div id="projectList"></div>'
     : '<div class="intro"><h2>从一个开发项目开始</h2><p>在 Git 仓库中使用 Codex 开发，WorkKit 会识别工作目录。也可以从已发现的目录中选择。</p>' +
       btn("选择项目目录", "manageProjects", "primary") +
       "</div>"
 }</div>`;
  const input = $("projectQuery");
  if (!input) return;
  function list() {
    const term = input.value.trim().toLowerCase();
    const rows = data.projects.filter((p) => (!p.kind || p.kind === "project") &&
      [p.name, p.summary, p.workspace].join(" ").toLowerCase().includes(term),
    );
    $("projectList").innerHTML =
      rows
        .map(
          (
            p,
          ) => `<a class="projectLine" href="${projectLink("", p.scope)}"><span class="projectMark">${ic("cube", 21)}</span>
 <span><strong>${E(p.name)}</strong>${p.summary ? `<p>${E(p.summary)}</p>` : ""}${p.recent ? `<small>最近更新　${E(recentText(p.recent))}</small>` : ""}</span>${ic("arrow")}</a>`,
        )
        .join("") || blank("未找到匹配项目");
  }
  input.value = history.state?.query || "";
  input.oninput = () => {
    history.replaceState({ ...history.state, query: input.value }, "");
    list();
  };
  input.onkeydown = (e) => {
    if (e.key === "Enter" && !e.isComposing)
      $("projectList").querySelector("a")?.click();
  };
  list();
  if (history.state?.offset) window.scrollTo(0, history.state.offset);
  $("projectList").onclick = () =>
    history.replaceState({ ...history.state, offset: scrollY }, "");
}
const toolsByRoute = {
  settings: "项目设置",
  tasks: "任务记录",
  repo: "源码索引",
  trace: "需求追踪",
  notes: "决策与依据",
  sessions: "来源会话",
};
function projectOptions(p) {
  const cfg = data.learning.config,
    allowed = cfg.allow.includes(p.scope);
  return `<section class="prefGroup"><h2>项目资料</h2><p>${E(p.name)}　${btn("修改显示名", "projectLabel", "link")}</p>
 <p>${E(p.summary || "还没有自定义简介")}　${btn("编辑简介", "pkIntro:" + p.scope, "link")}</p></section>
 <section class="prefGroup"><h2>自动整理</h2><p>${allowed && cfg.chapters ? "已授权按提交更新业务说明" : "独立模型更新未启用"}。本机索引和项目授权分别管理。</p>
 <a href="#learning">查看授权与预算 →</a></section>
 <section class="prefGroup"><h2>来源与记录</h2>${Object.entries(toolsByRoute)
   .slice(1)
   .map(([slug, label]) => `<a href="${projectLink(slug)}">${label} →</a>`)
   .join("")}</section>
 <section class="prefGroup"><h2>偏好与同步</h2>${btn("项目记忆与偏好", "scopePreferences", "link")}${data.localOnly ? "" : btn("跨设备共享说明", "pkHelp", "link")}</section>`;
}
async function renderSpace() {
  const scope = taskScope,
    p = currentProject();
  if (!p) {
    $("content").innerHTML =
      note("本机没有可用的对应项目。请检查项目列表和同步范围。") +
      '<a href="#projects">返回我的项目</a>';
    return;
  }
  const target = projectRoute()[2] || "";
  const container = $("content");
  const generation = ++loadNumber;
  if (!currentVolume || currentVolume.scope !== scope) {
    container.innerHTML = '<p role="status">正在读取 ' + E(p.name) + "…</p>";
    try {
      const result = await api("project-read", { scope });
      if (generation !== loadNumber || result.scope !== taskScope) return;
      currentVolume = {
        sections: [],
        history: [],
        pending: [],
        tasks: [],
        citations: {},
        commits: [],
        ...result,
      };
    } catch (e) {
      if (generation !== loadNumber) return;
      container.innerHTML =
        note(e.message) +
        btn("重试", "reloadIndex") +
        ' <a href="#projects">切换项目</a>';
      return;
    }
  }
  const v = currentVolume;
  const active = v.sections.find((x) => target === "topic/" + x.key);
  const label =
    active?.title ||
    toolsByRoute[target] ||
    { preview:"召回测试", turns:"会话记录", library:"知识库", architecture: "技术架构", history: "开发记录", work: "接续工作" }[
      target
    ] ||
    "概览";
  document.title = label + " · " + p.name;
  const body =
    target === "settings"
      ? projectOptions(p)
      : toolsByRoute[target]
        ? projectView()
        : readChapter(v, p, target, active);
  container.innerHTML = `<div class="space"><div class="rail"><button id="tocToggle" aria-controls="toc" aria-expanded="false">目录　${E(label)}　⌄</button><nav id="toc" aria-label="项目目录">${directoryFor(v, target)}</nav></div>
 <article class="prose"><div class="overline"><a href="#projects">我的项目</a> / <a href="${projectLink()}">${E(p.name)}</a> / ${target ? `<a href="${projectLink()}">项目概览</a>　/　${E(label)}` : "项目概览"}${v.revision ? `<span title="索引版本">${E(v.revision)}</span>` : ""}</div>
 ${toolsByRoute[target] ? `<h1>${E(label)}</h1>` : ""}${body}</article></div>`;
  $("tocToggle").onclick = () => {
    const toggle = $("tocToggle");
    toggle.setAttribute(
      "aria-expanded",
      String(toggle.getAttribute("aria-expanded") !== "true"),
    );
  };
  if ($("probe")) $("probe").onsubmit=async e=>{
    e.preventDefault();
    const out=$("answer"), button=e.currentTarget.querySelector("button");
    button.disabled=true;
    out.textContent="检索中…";
    try{
      const r=await api("project-preview",{scope,body:$("question").value});
      out.innerHTML=`<h2>预览结果</h2><p>${r.blocked?"索引异常，源码召回已暂停。":""}候选 ${N(r.count)} 条 · ${new TextEncoder().encode(r.context).length} 字节</p><pre>${E(r.context||(r.count?"候选超出预算":"没有匹配的有效依据"))}</pre>`;
    }catch(err){out.textContent=err.message}finally{button.disabled=false}
  };
  if ($("auditRows")) loadAudit($("auditRows"),v,scope);
  if ($("bookQuery")) {
    const query=$("bookQuery");
    query.oninput=()=>{
      const term=query.value.trim().toLowerCase();
      $("bookResults").innerHTML=[...new Set(v.sections.map(x=>x.group))].map(group=>{
        const matches=chapterGroup(v,group).filter(x=>[x.title,x.summary,x.detail,...x.entries.map(e=>e.path)].join(" ").toLowerCase().includes(term));
        return matches.length?`<h2>${E(group)}</h2>${matches.map(chapterRow).join("")}`:"";
      }).join("") || blank(v.sections.length?"未找到匹配章节":"尚无当前有效章节");
    };
    query.oninput();
  }
  if ($("projectBody")) loadProject();
  if ($("listFilter"))
    $("listFilter").onchange = (e) =>
      dispatch("filter:" + e.target.value).catch(err);
  if ($("q"))
    $("q").oninput = (e) => {
      q = e.target.value;
      taskPage = 1;
      results();
    };
  results();
  if ($("copyPlan"))
    $("copyPlan").onclick = () =>
      copyVisible($("planSummary"), "已复制接续摘要").catch(err);
  if ($("expandSearch")) $("expandSearch").onclick = openPalette;
  if (projectRoute()?.[3]) focusCitation(projectRoute()[3]);
}
function focusCitation(key) {
  const node = $("ref-" + key);
  if (!node || !node.closest(".prose")) return;
  const parent = node.closest("details");
  if (parent) parent.open = true;
  node.scrollIntoView({ block: "center" });
  node.focus({ preventScroll: true });
}

function renderStart() {
  if (!data.projects.length) return renderProjects();
  const rows = data.projects.slice(0, 5);
  $("content").innerHTML = `<div class="picker"><div class="between wrap"><h1>继续工作</h1><a href="#projects">全部项目 · ${data.projects.length} →</a></div>
  <p class="qualifier">按最近会话排列 · 点击项目查看知识和开发记录</p>
  ${rows.map(p=>`<a class="projectLine" href="${projectLink("",p.scope)}"><span class="projectMark">${ic("cube")}</span><span><strong>${E(p.name)}</strong><p>${E(recentText(p.recent) || p.summary || "尚无提交摘要")}</p></span>${ic("arrow")}</a>`).join("")}
  <p><a href="#manage">检查运行状态与设置 →</a></p></div>`;
}
async function loadAudit(node,v,scope){
  try{
    const {rows}=await api("project-turns",{scope});
    if(!node.isConnected)return;
    const topics=[...v.sections,...v.history];
    node.innerHTML=rows.map(r=>{
      const changes=Object.entries(r.changes||{}).map(([key,op])=>{
        const item=topics.find(x=>x.key===key);
        return `<p>${E(op)} · ${item&&!item.old?`<a href="${chapterLink(item)}">${E(item.title)}</a>`:E(item?.title||key)}</p>`;
      }).join("");
      return `<details class="record"><summary>${date(r.at)} · 会话 ${E(r.sid)} · ${E(r.status||"尚无结束记录")}</summary>
      <small>轮次 ${E(r.turn)} · 提交 ${E(r.revision||"未知")} · 上下文 ${N(r.size)} 字节</small>
      <h3>章节变化</h3>${changes||(r.status?"未检测到正文变化":"等待结束记录")}
      <p>后台模型用量　${r.inputs==null?"未采集":N(r.inputs)+" 输入 / "+N(r.outputs)+" 输出"}</p>
      <h3>知识召回</h3>${r.lines.map(x=>`<p><strong>${x.sent?"Hook 已返回":"未进入最终上下文"}</strong>　${E(x.text)}</p>`).join("")||(r.searched?"无匹配记录":"未进入知识检索")}
      <small>最多展示 12 条，每条 480 字。返回给宿主不代表模型采纳。</small></details>`;
    }).join("")||blank("暂无可追踪轮次。请在此项目中进行一次正常开发对话。");
  }catch(e){node.textContent=e.message}
}
