const chapterGroup = (v, g) => v.sections.filter((x) => x.group === g);
const hasWork = (v) => v.tasks.length || v.pending.length;
const hasRecord = (v) =>
  v.commits.length ||
  v.history.length ||
  v.sections.some((p) => p.evolution.length);
function directoryFor(v, target) {
  const link = (slug, name, icon = "") =>
    `<a href="${projectLink(slug)}" ${target === slug ? 'aria-current="page"' : ""}>${icon ? ic(icon, 16) : ""}<span>${E(name)}</span></a>`;
  const architecture = chapterGroup(v, "架构");
  return (
    link("", "概览", "home") +
    link("library","知识库","rule") +
    link("preview","召回测试","search") +
    link("turns","会话记录","clock") +
    (target==="library" || target.startsWith("topic/") ?
      [...new Set(v.sections.map(x=>x.group))].map(group=>`<details ${chapterGroup(v,group).some(x=>target==="topic/"+x.key)?"open":""}><summary>${E(group)} · ${chapterGroup(v,group).length}</summary>${chapterGroup(v,group).map(x=>link("topic/"+x.key,x.title)).join("")}</details>`).join("") : "")+
    '<div class="railEnd">' +
    (architecture.length ? link("architecture", "技术架构", "cube") : "") +
    (hasRecord(v) ? link("history", "开发记录", "clock") : "") +
    (hasWork(v) ? link("work", "接续工作", "flow") : "") +
    link("settings", "项目设置", "pc") +
    "</div>"
  );
}
function chapterRow(x) {
  return `<a class="chapter" href="${chapterLink(x)}"><strong>${E(x.title)} ${ic("arrow", 15)}</strong><p>${E(x.summary)}</p></a>`;
}
function overviewBody(v, p) {
  const intro = chapterGroup(v, "用途")[0];
  const flows = chapterGroup(v, "业务流程");
  const modules = chapterGroup(v, "已实现");
  const arch = chapterGroup(v, "架构");
  const next = v.tasks.find((t) => t.next)?.next || v.pending[0]?.summary;
  const recent = recentText(v.commits[0]);
  const old = v.history.filter((x) => x.old);
  return `<h1>${E(p.name)}</h1>
 <p class="lead">${E(intro?.summary || p.summary || "尚未整理项目用途。")}</p>
 ${old.length ? `<a class="outdated" href="${projectLink("history")}">${old.length} 条说明的源码已变化，仅保留在开发记录中 →</a>` : ""}
 ${!v.sections.length && !old.length ? `<div class="intro">${v.status === "disabled" ? "此项目已停用知识整理。" : v.status === "empty" ? "尚未建立代码索引。在该项目中开始一次 Codex 开发会话即可。" : "已有代码索引。尚无业务说明，可在项目设置检查自动整理授权。"} <a href="${projectLink("settings")}">查看项目设置 →</a></div>` : ""}
 ${recent || next ? `<div class="checkpoint">${recent ? `<a href="${projectLink("history")}"><small>最近提交</small><span>${E(recent)}</span>${ic("arrow", 15)}</a>` : ""}${next ? `<a href="${projectLink("work")}"><small>下一步</small><span>${E(next)}</span>${ic("arrow", 15)}</a>` : ""}</div>` : ""}
 ${arch.length ? `<h2><a href="${projectLink("architecture")}">技术架构 →</a></h2><p>${E(arch.map((x) => x.title).join(" · "))}</p>` : v.sections.length ? "<p class=qualifier>架构说明尚未整理</p>" : ""}
 ${flows.length ? `<h2>业务流程</h2><ol class="journey">${flows.slice(0,3).map((x) => `<li>${chapterRow(x)}</li>`).join("")}</ol>` : ""}
 ${modules.length ? "<h2>已实现的功能</h2>" + modules.slice(0,4).map(chapterRow).join("") : ""}
 ${v.sections.length ? '<a class="continue" href="'+projectLink("library")+'">开始阅读 · '+v.sections.length+' 篇 →</a>':""}`;
}
function chapterCitations(v, p) {
  const seen = new Set();
  return p.entries
    .flatMap((e) => v.citations[e.path] || [])
    .filter((x) => !seen.has(x.text) && seen.add(x.text));
}
function focusedSource(v, p) {
  const ref = projectRoute()?.[3];
  if (!ref) return "";
  const x = chapterCitations(v, p).find((r) => r.key === ref);
  if (!x) return note("这条依据在当前版本已变化，请重新检索。");
  return `<div class="citation" tabindex="-1" id="ref-${ref}"><small>${x.test ? "测试用例 · 未确认运行结果" : "源码注释 · 供核对"}</small><p>${E(x.text)}</p><small>${E(x.path)} · L${x.line}</small></div>`;
}
function evidence(v, p) {
  const refs = chapterCitations(v, p);
  const block = (test, title) => {
    let entries = refs
      .map((x, i) =>
        x.test === test
          ? `<div class="citation"><p>${E(x.text)}</p><small>${E(x.path)} · L${x.line}</small></div>`
          : "",
      )
      .join("");
    return entries
      ? `<details><summary>${title}</summary>${entries}</details>`
      : "";
  };
  return (
    block(false, "源码注释 · 供核对") +
    block(true, "关联测试用例 · 未确认运行结果") +
    (p.entries.length
      ? `<details><summary>实现依据 · ${E(p.version)}</summary>${p.entries.map((e) => `<p><code>${E(e.path)}${e.name ? " · " + E(e.name) : ""}${e.line > 1 ? " · L" + e.line : ""}</code></p>`).join("")}<a href="${projectLink("repo")}">在项目中检索源码 →</a></details>`
      : "")
  );
}
function rulesMarkup(p) {
  return (p.rules || [])
    .map(
      (r) =>
        `<div class="rule"><strong>${E(r.when)}</strong><p>${E(r.outcome)}</p><details><summary>查看变更依据</summary><code>${E(r.path)} · ${E(r.quote)}</code></details></div>`,
    )
    .join("");
}
function compareVersion(old,current) {
  const split=x=>(x.summary||"").split(/(?<=[。！？；])/).map(t=>t.trim()).filter(Boolean);
  const a=split(old), b=split(current);
  const markup=(lines,other,tag)=>lines.map(t=>other.includes(t)?E(t):`<${tag}>${E(t)}</${tag}>`).join("");
  return `<details class="comparison"><summary>${E(old.commit.slice(0,10))} → ${E(current.version)}</summary>
  <h3>历史说明</h3><p>${markup(a,b,"del")}</p>${rulesMarkup(old)}
  <h3>当前说明</h3><p>${markup(b,a,"ins")}</p>${rulesMarkup(current)}
  <small>按句标记正文增删。未记录的修改原因和会话不作推断。</small></details>`;
}
function topicBody(v, p) {
  const others = p.related.map((r) => ({
    item: v.sections.find((x) => x.key === r.key),
    file: r.shared[0],
  }));
  const flow = chapterGroup(v, "业务流程");
  const n = flow.indexOf(p);
  const next = n >= 0 && flow[n + 1];
  const step =
    n >= 0 ? `<small>业务流程 · ${n + 1}　/　共 ${flow.length} 步</small>` : "";
  return `${step}<h1>${E(p.title)}</h1><p class="lead">${E(p.summary)}</p>
 ${rulesMarkup(p)} ${focusedSource(v, p)}
 <p class="qualifier">${E(p.detail)}</p>
 ${others.length ? "<h2>关联说明</h2>" + others.map(({ item, file }) => `<a href="${chapterLink(item)}" class="chapter"><small>${E(item.group)} · 同时涉及 ${E(file.split("/").at(-1))}</small><strong>${E(item.title)} →</strong><p>${E(item.summary)}</p></a>`).join("") : ""}
 ${p.guides?.length ? "<h2>相关技术文档</h2>" + p.guides.map((d) => `<section class="record"><h3>${E(d.title)}</h3><p>${E(d.summary)}</p><small>${E(d.path)}</small>${d.refs.map((r) => `<p><code>${E(r.path)}:${r.line} · ${E(r.name)}</code></p>`).join("")}</section>`).join("") : ""}
 <h2>来源与演进</h2>${evidence(v, p)}
 ${
   p.evolution.length
     ? `<h3>版本对比</h3>${p.evolution.slice().reverse().map(r=>compareVersion(r,p)).join("")}`
     : ""
 }
 ${next ? `<a class="continue" href="${chapterLink(next)}">继续阅读　${E(next.title)} →</a>` : ""}`;
}
function readChapter(v, p, target, active) {
  if (!target) return overviewBody(v, p);
  if(target==="preview") return `<h1>召回测试</h1><p>只读预览 · 使用当前项目索引和知识预算，不计任务、个人偏好及目录探测。不会写入会话。</p><form id="probe"><input id="question" required maxlength="300" aria-label="业务问题" placeholder="输入一个具体的业务问题"><button class="primary">测试召回</button></form><section aria-live="polite" id="answer"></section>`;
  if(target==="turns") return `<h1>会话记录</h1><p>最近 60 轮 · 仅含启用追踪后的本机记录。章节差异按本轮前后快照计算。</p><div id="auditRows">正在读取…</div>`;
  if(target==="library") return `<h1>知识库</h1><input type="search" id="bookQuery" aria-label="搜索本项目章节" placeholder="搜索标题、正文、源文件"><div id="bookResults"></div>`;
  if (active) return topicBody(v, active);
  if (target === "architecture")
    return (
      "<h1>技术架构</h1>" + chapterGroup(v, "架构").map(chapterRow).join("")
    );
  if (target === "history") {
    const list = (title, items) =>
      items.length ? "<h2>" + title + "</h2>" + items.join("") : "";
    const record = (x) =>
      `<div class="record"><small>${E(x.version)} · ${x.old ? "已过期" : E(x.group)}</small><h3>${E(x.title)}</h3><p>${E(x.summary)}</p>${x.old ? `<small>${E(x.detail)}</small>` : ""}</div>`;
    return (
      "<h1>开发记录</h1>" +
      list(
        "近期提交",
        v.commits.map(
          (c) =>
            `<p class="commit"><code>${E(c.split(" ")[0])}</code>${E(recentText(c))}</p>`,
        ),
      ) +
      list(
        "说明变更",
        v.sections.filter((x) => x.evolution.length).map(chapterRow),
      ) +
      list("待重新核对", v.history.filter((x) => x.old).map(record)) +
      list(
        "决定与需求",
        v.history.filter((x) => !x.old && x.group === "会话沉淀").map(record),
      ) +
      list(
        "已导入测试报告",
        v.history.filter((x) => x.group === "测试记录").map(record),
      )
    );
  }
  if (target === "work")
    return `<div id="planSummary"><h1>接续工作</h1><p>${E(p.name)} · 本机索引 ${E(v.revision || "尚无提交")}</p>
 ${v.tasks.map((t) => `<h2>${E(t.title)}</h2><p>${E(t.next || "下一步尚未记录")}</p>`).join("")}
 ${v.pending.map((t) => `<h2>${E(t.title)}</h2><p>${E(t.summary)}</p>`).join("")}
 <p class="qualifier">摘要不包含未提交代码和原始会话。换机后请核对仓库版本和共享范围。</p></div><div class="row wrap"><button id="copyPlan">复制接续摘要</button><a href="${projectLink("tasks")}">查看任务记录 →</a></div>`;
  return (
    note("这个章节暂时不可用。请确认当前版本和同步状态。") +
    `<a href="${projectLink()}">返回项目概览</a>`
  );
}
