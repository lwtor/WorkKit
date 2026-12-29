// A thematic suggestion is not evidence of a runtime dependency.
function chapterContext(items, repo, groupName) {
  const files = new Map(
    repo.files.filter((f) => f.kind === "源码").map((f) => [f.path, f.summary]),
  );
  const words = (text) => {
    const result = new Set();
    for (const word of text
      .toLowerCase()
      .match(/[a-z][a-z0-9_]+|[\u3400-\u9fff]+/g) || []) {
      if (/^[a-z]/.test(word)) result.add(word);
      else
        for (let j = 1; j < word.length; j++)
          result.add(word.slice(j - 1, j + 1));
    }
    for (const w of [
      "项目",
      "用户",
      "当前",
      "功能",
      "实现",
      "记录",
      "根据",
      "支持",
      "可以",
      "使用",
      "本地",
      "相关",
      "管理",
      "通过",
      "代码",
      "文件",
    ])
      result.delete(w);
    return result;
  };
  const metadata = items.map((a) => ({
    paths: new Set(
      (a.wiki?.entries || []).map((x) => x.path).filter((x) => files.has(x)),
    ),
    terms: words(a.title + " " + a.goal),
    title: words(a.title),
  }));
  const overlap = (a, b) => [...a].filter((x) => b.has(x));
  return function context(i) {
    const a = items[i],
      m = metadata[i],
      group = groupName(a);
    function jump(j, label) {
      const b = items[j];
      return `<button class="branch" data-cmd="read:${j}"><small>${E(label)}　·　${E(groupName(b))}</small><strong>${E(b.title)} →</strong><span>${E(b.goal)}</span></button>`;
    }
    const related = items
      .map((b, j) => {
        if (
          j === i ||
          b.wiki?.stale ||
          b.wiki?.historical ||
          groupName(b) === "源码目录"
        )
          return null;
        const n = metadata[j],
          paths = overlap(m.paths, n.paths);
        const terms = overlap(m.terms, n.terms);
        const hits = terms.filter((t) => m.title.has(t) || n.title.has(t));
        if (
          !paths.length &&
          terms.length < 3 &&
          !(hits.length && terms.length >= 2)
        )
          return null;
        return {
          j,
          paths,
          terms: hits.length ? hits : terms,
          score: paths.length * 10 + hits.length * 2 + terms.length,
        };
      })
      .filter(Boolean)
      .sort((a, b) => b.score - a.score);
    let html = "";
    const flow = new Set(
      related
        .filter((r) => groupName(items[r.j]) === "业务流程")
        .map((r) => r.j),
    );
    if (["用途", "已实现", "业务流程"].includes(group)) {
      const steps = items.flatMap((b, j) =>
        groupName(b) === "业务流程" &&
        (group !== "已实现" || flow.has(j)) &&
        !b.wiki?.stale &&
        !b.wiki?.historical
          ? [j]
          : [],
      );
      if (steps.length)
        html +=
          '<h2>业务流程</h2><ol class="journey">' +
          steps
            .map(
              (j) =>
                `<li>${j === i ? "<b>" + E(a.title) + " · 当前步骤</b>" : `<button class="link" data-cmd="read:${j}">${E(items[j].title)}</button><p>${E(items[j].goal)}</p>`}</li>`,
            )
            .join("") +
          "</ol>";
    }
    const selected = [];
    for (const kind of [
      "源码导读",
      "架构",
      "已实现",
      "会话沉淀",
      "业务流程",
      "测试记录",
    ]) {
      const hit = related.find((r) => groupName(items[r.j]) === kind);
      if (hit) selected.push(hit);
    }
    const links = [...new Set([...selected, ...related])]
      .filter((x) => !html || !flow.has(x.j))
      .slice(0, 4);
    const guides = links.filter((x) => groupName(items[x.j]) === "源码导读");
    if (guides.length)
      html +=
        "<h2>实现导读</h2>" +
        guides
          .map((x) =>
            jump(
              x.j,
              x.paths.length
                ? "共同来源 · " + x.paths[0]
                : "主题匹配 · " + x.terms.slice(0, 3).join("、"),
            ),
          )
          .join("");
    const paths = [...m.paths];
    if (paths.length && !a.wiki?.stale && group !== "源码目录") {
      const calls = repo.relations
        .filter((line) => paths.some((path) => line.includes(path + ":")))
        .slice(0, 6);
      html +=
        "<h2>实现位置</h2>" +
        paths
          .slice(0, 6)
          .map((path) => {
            const j = metadata.findIndex(
              (n, k) =>
                k !== i &&
                groupName(items[k]) === "源码目录" &&
                n.paths.has(path),
            );
            return `<div class="source"><code>${E(path)}</code><p>${E(files.get(path).split(" · ").slice(0, 6).join(" · "))}</p>${j < 0 ? "" : `<button class="link" data-cmd="read:${j}">进入目录 ${E(items[j].title)} →</button>`}</div>`;
          })
          .join("");
      if (calls.length)
        html +=
          "<details><summary>静态调用关系</summary>" +
          calls.map((c) => "<p><code>" + E(c) + "</code></p>").join("") +
          "</details>";
    }
    const rest = links.filter((x) => !guides.includes(x));
    if (rest.length)
      html +=
        "<h2>关联阅读</h2>" +
        rest
          .map((x) =>
            jump(
              x.j,
              x.paths.length
                ? "共同来源 · " + x.paths[0]
                : "相近主题 · " + x.terms.slice(0, 2).join("、"),
            ),
          )
          .join("");
    return html;
  };
}
function openHandbook(box, project, trace, repo) {
  const root = box.attachShadow({ mode: "open" }),
    $ = (id) => root.getElementById(id),
    e = E;
  root.innerHTML = `<style>
*{box-sizing:border-box}
.reader{--sz:17px;--paper:var(--canvas);--text:var(--ink);--sub:var(--muted);--key:var(--green);color:var(--text);background:var(--paper);overflow-wrap:anywhere;padding-bottom:80px}
.night{--paper:#191c1a;--text:#edeee9;--sub:#bfc6bf;--key:#9ad9b8;--line:#454942;--surface:#202421;color-scheme:dark}
.day{--paper:#fafaf7;--text:#272824;--sub:#686a63;--line:#e5e5df;--key:#285d50;--surface:white;color-scheme:light}
button,input{font:inherit;color:inherit}
button{cursor:pointer;display:inline-flex;align-items:center;gap:9px;border:none;background:none;color:var(--key);padding:7px 0;text-align:left;overflow-wrap:anywhere}
button:hover{text-decoration:underline;text-underline-offset:4px}
.ic{width:17px;height:17px;flex:none}
header,.between,.flex,.pager{display:flex;align-items:center;gap:16px;flex-wrap:wrap}
header,.between,.pager{justify-content:space-between}
header{font-size:14px;border-bottom:1px solid var(--line);padding:0 0 14px}
header button{color:var(--sub)}
header button:hover{color:var(--key)}
#page{max-width:700px;margin:48px auto 0;font:var(--sz)/1.9 system-ui,sans-serif}
h1,h2,h3,p{margin:0}
h1{font-size:clamp(28px,4vw,40px);line-height:1.35;letter-spacing:-1px;margin:10px 0 22px}
h2{font-size:1.23em;line-height:1.5;margin:38px 0 12px}
h3{font-size:1em;margin:18px 0 5px}
p{margin-bottom:14px}
small,.hint,.eyebrow,.muted,.pill{color:var(--sub);font-size:13px;line-height:1.75}
.lead{font-size:1.08em;line-height:1.9}
details{border-top:1px solid var(--line);padding:14px 0}
summary{cursor:pointer;font-size:15px;color:var(--key)}
.journey{padding-left:1.5em}.journey li{padding:5px 0 7px}.journey li::marker{color:var(--key)}
.journey p,.source p,.branch span,.row p{font-size:.93em;line-height:1.85;color:var(--sub);margin:4px 0}
.branch,.source,.row,.indexRow,.item{display:block;width:100%;padding:16px 0;border-bottom:1px solid var(--line)}
.branch span,.branch strong,.branch small,.item small,.indexRow span{display:block}
.branch:hover,.row:hover{text-decoration:none}.branch:hover strong,.row:hover strong{text-decoration:underline}
.indexRow{display:flex;justify-content:space-between;align-items:center;font-size:16px;color:var(--text)}
.indexRow span{flex:1}.indexRow small{margin-left:auto}
code{font:14px/1.7 ui-monospace,monospace;white-space:pre-wrap}
.call,.summary{margin:20px 0;padding:20px;border-left:3px solid var(--key);background:var(--surface)}
.pager{margin-top:46px;border-top:1px solid var(--line);padding-top:18px;font-size:14px}
dialog{width:min(600px,94vw);max-height:78dvh;overflow:auto;border:1px solid var(--line);border-radius:15px;color:var(--text);background:var(--surface);padding:24px}
dialog::backdrop{background:#161c1a55}
dialog h2{margin:0;font-size:19px}
dialog input{padding:12px;width:100%;border:1px solid var(--line);border-radius:8px;background:var(--paper);margin:20px 0}
#nav button{width:100%;padding:10px 0}
#nav .group{color:var(--text)}.right{margin-left:auto}.sub{padding-left:17px}.sub .active{font-weight:bold}
#nav details{padding:6px 0 6px 12px}
#hits .ic,.row .ic{display:none}
@media(max-width:620px){header{gap:6px}header button{font-size:13px}header .flex{gap:12px}#page{margin-top:30px}dialog{padding:16px}}
</style>
<section id="reader" class="reader" aria-label="项目手册">
<header><div class="flex"><button data-cmd="exit">← 项目</button><button data-cmd="home">概览</button></div><div class="flex"><button data-cmd="toggleNav">目录</button><button data-cmd="searchBox" id="search" aria-label="搜索本书"></button><button data-cmd="prefs" aria-label="阅读设置">Aa</button></div></header>
<main id="page"></main><dialog id="dlg"></dialog></section>`;
  const icons = {
    menu: "M3 6h18M3 12h18M3 18h18",
    book: "M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14",
    history: "M3 5v5h5M3 10a9 9 0 1 1 2 8M12 7v6l4 2",
    gap: "M4 6h2m4 0h10M4 12h2m4 0h10M4 18h2m4 0h6",
    right: "M9 5l7 7-7 7",
    arrow: "M4 12h16m-6-6 6 6-6 6",
    search: "M10 18a7.7 7.7 0 1 1 0-15.4 7.7 7.7 0 1 1 0 15.4zM16 16l5 5",
    x: "M5 5l14 14M19 5 5 19",
    sync: "M3 11a9 9 0 0 1 16-5l2 3M21 4v5h-5M21 13a9 9 0 0 1-16 5l-2-3M3 20v-5h5",
    box: "M3 4h18v13H3zM8 21h8M12 17v4M7 8h5M7 12h8",
    link: "M10 13a5 5 0 0 0 7 0l3-3a5 5 0 0 0-7-7l-2 2M14 11a5 5 0 0 0-7 0l-3 3a5 5 0 0 0 7 7l2-2",
    check: "M3 12l6 6 12-12",
    clock: "M12 3a9 9 0 1 0 .01 0M12 7v5l4 2",
    back: "M15 5l-7 7 7 7",
  };
  const ic = (k) =>
    '<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="' +
    icons[k] +
    '"/></svg>';
  const reader = $("reader"),
    dlg = $("dlg"),
    items = trace.wiki?.length
      ? trace.wiki
          .map((w) => {
            const a = trace.items.find((r) => r.id === w.id);
            return {
              ...a,
              id: w.id,
              title: w.title,
              wiki: w,
              goal: w.summary,
              assessment: w.detail,
              evolution: a?.evolution || "",
              past: a?.past || [],
              gap: a?.gap || "",
              status: w.stale
                ? "关联文件变化"
                : w.historical
                  ? "旧版参考"
                  : w.group === "测试记录"
                    ? w.summary
                    : w.group || a?.status || "待验证",
              paths: w.entries.map(
                (r) => r.path + (r.name ? "::" + r.name : "") + ":" + r.line,
              ),
              summaries: w.entries.map((r) => r.symbols.join(" · ")),
              outcomes: a?.outcomes || [],
              tests: a?.tests || [],
            };
          })
          .concat(
            trace.items.filter((a) => !trace.wiki.some((w) => w.id === a.id)),
          )
      : trace.items,
    heads = repo.heads,
    rev = trace.revision || heads[0]?.revision || "未索引";
  for (const guide of repo.guides) {
    const entries = guide.links.map((x) => ({
      path: x.split(" · ")[0].replace(/^[a-f0-9]{7,40} /, ""),
      line: 1,
      symbols: [],
    }));
    items.push({
      id: "guide:" + guide.path + ":" + guide.title,
      title: guide.title,
      goal: guide.body,
      assessment: guide.links.join("\n"),
      wiki: { group: "源码导读", entries, version: rev },
      paths: guide.links,
      summaries: [],
      past: [],
      tests: [],
      outcomes: [],
      status: "源码导读",
    });
  }
  const groupName = (a) => a.wiki?.group || (a.wiki ? "功能说明" : "需求追踪");
  const sections = [
    ["业务全貌", ["用途", "已实现", "业务流程", "功能说明"]],
    ["技术实现", ["架构", "源码导读", "源码目录"]],
    [
      "决策与验证",
      ["会话沉淀", "需求追踪", "测试记录", "尚未完成", "其他主题"],
    ],
  ];
  const groups = sections.flatMap(([part, names]) =>
    names.map((name) => [name, part]),
  );
  const buckets = groups.map(() => []);
  items.forEach((a, i) => {
    const g = groups.findIndex(([name]) => name === groupName(a));
    buckets[g < 0 ? groups.length - 1 : g].push(i);
  });
  const order = buckets.flat(),
    key = "wk.book." + project.scope + ".";
  function read(k) {
    try {
      return localStorage.getItem(key + k);
    } catch {
      return null;
    }
  }
  function save(k, v) {
    try {
      localStorage.setItem(key + k, v);
    } catch {}
  }
  let expanded = -1,
    current = "home",
    back = "home",
    previousTop = 0;
  function style() {
    reader.classList.toggle("night", read("dark") === "1");
    reader.classList.toggle("day", read("dark") === "0");
    reader.style.setProperty(
      "--sz",
      ([15, 17, 20].includes(+read("size")) ? +read("size") : 17) + "px",
    );
  }
  function btnBook(cmd, label, cls = "") {
    return `<button data-cmd="${cmd}" class="${cls}">${label}</button>`;
  }
  function contents(b) {
    const leaf = (i) =>
      btnBook("read:" + i, e(items[i].title), current === i ? "active" : "");
    if (groupName(items[b[0]]) !== "源码目录") return b.map(leaf).join("");
    const tree = () => ({ children: new Map(), pages: [] });
    const base = tree();
    for (const i of b) {
      let node = base;
      for (const part of items[i].title.split("/").slice(0, -1)) {
        if (!node.children.has(part)) node.children.set(part, tree());
        node = node.children.get(part);
      }
      node.pages.push(i);
    }
    const branch = (node) =>
      node.pages.map(leaf).join("") +
      [...node.children]
        .map(([name, child]) => {
          const inner = branch(child);
          return `<details ${inner.includes('class="active"') ? "open" : ""}><summary>${e(name)}</summary>${inner}</details>`;
        })
        .join("");
    return branch(base);
  }
  function nav() {
    let lastSection = "";
    function sectionLabel(g) {
      const section = groups[g][1];
      if (lastSection === section) return "";
      lastSection = section;
      return (
        '<div class="eyebrow" style="margin:20px 12px 6px">' +
        section +
        "</div>"
      );
    }
    $("nav").innerHTML =
      [
        ["home", "book", "项目概览"],
        ["gap", "gap", "还缺什么"],
        ["history", "history", "版本演进"],
      ]
        .map(([id, k, t]) =>
          btnBook(id, ic(k) + t, current === id ? "active" : ""),
        )
        .join("") +
      buckets
        .map((b, g) =>
          !b.length
            ? ""
            : sectionLabel(g) +
              `<button class="group" data-cmd="group:${g}" aria-expanded="${expanded === g}">${groups[g][0]}<span class="num right">${b.length}</span>${ic("right")}</button>` +
              (expanded === g
                ? '<div class="sub">' + contents(b) + "</div>"
                : ""),
        )
        .join("");
  }
  function row(i, desc) {
    const a = items[i],
      c = a.status === "相关测试通过" ? "green" : "amber";
    return btnBook(
      "read:" + i,
      `<span class="tile ${c}">${ic(c === "green" ? "book" : "clock")}</span><div class="txt"><strong>${e(a.title)}</strong><p>${e(desc || a.goal)}</p></div><span class="pill ${c}">${e(a.status)}</span>${ic("right")}`,
      "row",
    );
  }
  const stamp = `索引 ${e(rev)} · 需求快照 ${e(trace.source || "无")} · 测试 ${e(trace.tested || "未运行")}`;
  const empty =
    '<p class="lead">暂无可核对的记录。可先查看已收录的项目资料。</p>' +
    btnBook("notes", "需求与决策", "outline") +
    " " +
    btnBook("repo", "检索源码", "outline");
  function home() {
    const last = items.findIndex((a) => a.id === read("last"));
    const intro = items.find(
      (a) => groupName(a) === "用途" && !a.wiki?.stale && !a.wiki?.historical,
    );
    const chapters = sections
      .map(([name, kinds]) => {
        const lines = kinds
          .map((kind) => {
            const g = groups.findIndex(([label]) => label === kind),
              ids = buckets[g];
            if (!ids.length || (kind === "用途" && intro && ids.length === 1))
              return "";
            return btnBook(
              "topic:" + g,
              `<span>${e(kind)}</span><small>${ids.length} 篇</small>${ic("right")}`,
              "indexRow",
            );
          })
          .join("");
        return lines ? "<h2>" + name + "</h2>" + lines : "";
      })
      .join("");
    return `<div class="eyebrow">项目手册　 /　 ${e(rev)}</div><h1>${e(project.name)}</h1><p class="lead">${e(intro?.goal || project.summary || "尚无项目简介")}</p>
    ${last >= 0 ? btnBook("read:" + last, "继续阅读 · " + e(items[last].title) + " →") : ""}
    ${chapters || empty}
    <div class="pager">${btnBook("history", "版本演进")}${btnBook("gap", "待核对")}${btnBook("repo", "检索源码")}${btnBook("trace", "需求追踪")}</div>`;
  }
  const context = chapterContext(items, repo, groupName);
  function article(i) {
    const a = items[i],
      j = order.indexOf(i);
    return `<article class="read"><div class="eyebrow">${e(project.name)}　 /　 ${groups[expanded][1]}　 /　 ${groups[expanded][0]}</div><h1>${e(a.title)}</h1><p class="lead">${e(a.wiki ? (a.wiki.stale ? "历史说明 · " : a.wiki.historical ? "旧版参考 · " : "") + a.goal : a.assessment || "暂无实现结论")}</p><div class="hint">${e(a.status)} · ${stamp}</div>
${context(i)}
${a.wiki ? `<h2>${a.wiki.group === "源码目录" ? "文件与符号" : a.wiki.group ? "依据与范围" : "如何实现"}</h2><p class="hint">${a.wiki.stale ? "关联源码已变，以下为历史说明" : a.wiki.automatic && !a.wiki.historical ? "AI 依据提交差异更新" : a.wiki.historical ? "旧版参考，直接来源未变" : a.wiki.group ? "本地索引" : a.wiki.reviewed ? "已核对入口" : "索引草稿，需核对"} · ${e(a.wiki.version)}</p><p style="white-space:pre-line;overflow-wrap:anywhere">${e(a.assessment)}</p>${a.paths.length ? `<details><summary>展开来源 · ${a.paths.length}</summary><div class="evidence">${a.paths.map((path) => '<div class="item"><code>' + e(path) + "</code></div>").join("")}</div></details>` : ""}` : `<h2>想解决什么</h2><p>${e(a.goal)}</p>`}
${a.wiki?.evolution?.length ? `<details><summary>业务说明演进 · ${a.wiki.evolution.length} 个旧版本</summary>${a.wiki.evolution.map((r) => `<p><code>${e(r.commit)}</code>　${e(r.summary)}</p>`).join("")}</details>` : ""}
${a.evolution ? `<h2>历史需求与演变</h2><p>${e(a.evolution)}</p>` : ""}
${a.past.map((x) => `<p class="hint">${e(x.rev)} · ${e(x.goal)}</p>`).join("")}
${
  a.wiki?.group
    ? ""
    : `<div class="call"><b>还需要验证</b><p>${e(a.gap || "未记录具体缺口，不能据此认定已完成。")}</p></div>
<div class="actions flex">${btnBook("proof:" + i, "查看依据 · " + a.paths.length + " 个文件 / " + a.outcomes.length + " 项测试", "primary")}${btnBook("gap", "其他缺口", "outline")}</div>`
}<div class="pager between">${j ? btnBook("read:" + order[j - 1], "← " + e(items[order[j - 1]].title)) : "<span></span>"}${j + 1 < order.length ? btnBook("read:" + order[j + 1], e(items[order[j + 1]].title) + " →") : btnBook("home", "回到概览")}</div></article>`;
  }
  function gaps() {
    const sections = [
      ["测试失败或依据缺失", /失败|缺少/],
      ["历史记录待核对", /历史|变化/],
      ["还需验证", /.*/],
    ];
    return (
      '<h1>还缺什么</h1><p class="hint">关联测试通过仍可能有未覆盖的场景。</p>' +
      sections
        .map(([t], n) => {
          let rows = order.filter((i) => {
            let a = items[i];
            return (
              (!a.wiki?.group || a.wiki.stale || a.status === "失败") &&
              (a.gap || a.status !== "相关测试通过") &&
              sections.findIndex(([, r]) => r.test(a.status)) === n
            );
          });
          return rows.length
            ? '<h2 class="unit">' +
                t +
                "</h2>" +
                rows
                  .map((i) => row(i, items[i].gap || items[i].status))
                  .join("")
            : "";
        })
        .join("") +
      (!items.length ? empty : "")
    );
  }
  function timeline() {
    const commits = heads
      .map(
        (h) =>
          `<h2 class="unit">${e(h.name)} · ${e(h.revision)}</h2><div class="timeline">${h.commits.map((c) => "<div><p>" + e(c) + "</p></div>").join("")}</div>`,
      )
      .join("");
    return (
      "<h1>版本演进</h1>" +
      commits +
      '<h2 class="unit">需求演变</h2>' +
      (order.map((i) => row(i, items[i].evolution)).join("") || empty)
    );
  }
  function pop(t, h, side = false) {
    dlg.className = side ? "side" : "";
    dlg.innerHTML =
      '<div class="between"><h2>' +
      e(t) +
      "</h2>" +
      btnBook("close", "关闭", "x") +
      "</div>" +
      h;
    dlg.showModal();
    dlg.scrollTop = 0;
  }
  function proof(a) {
    pop(
      a.title,
      `<p class="hint">${stamp} · ${e(trace.platform || "平台未记录")}。关联测试只证明覆盖到的行为。</p><div class="evidence"><h3>相关代码</h3>${a.paths.map((p, i) => '<div class="item"><code>' + e(p) + "</code><small>" + e(a.summaries[i] || "") + "</small></div>").join("") || "暂无代码依据"}<h3>关联测试</h3>${a.outcomes.map((o) => '<div class="item"><small>' + e(o.status) + "</small><code>" + e(o.case) + "</code></div>").join("") || "暂无关联测试"}</div>`,
      true,
    );
  }
  function search() {
    pop(
      "搜索知识库",
      '<input id="q" aria-label="搜索知识库" placeholder="主题、正文、文件名或测试名"><div id="hits"></div>',
    );
    const input = $("q");
    input.oninput = () => {
      $("hits").innerHTML =
        order
          .filter((i) => {
            const a = items[i];
            return [
              a.title,
              a.wiki?.aliases,
              a.goal,
              a.assessment,
              a.gap,
              a.evolution,
              ...a.past.map((x) => x.goal),
              ...a.paths,
              ...a.tests,
              ...a.summaries,
            ]
              .join(" ")
              .toLowerCase()
              .includes(input.value.trim().toLowerCase());
          })
          .map((i) => row(i))
          .join("") || "没有匹配结果";
    };
    input.oninput();
    input.focus();
  }
  let initial = true;
  function renderBook(next) {
    dlg.close();
    reader.classList.remove("nav");
    if (typeof next === "number") {
      if (typeof current === "string") {
        back = current;
        previousTop = window.scrollY;
      }
      expanded = buckets.findIndex((b) => b.includes(next));
      save("last", items[next].id);
    }
    current = next;
    if (bookScope()) {
      const state = {
        chapter: items[next]?.id || "",
        view: typeof next === "string" ? next : "",
      };
      if (initial) history.replaceState(state, "");
      else history.pushState(state, "");
      initial = false;
    }
    $("page").innerHTML =
      next === "home"
        ? home()
        : next === "gap"
          ? gaps()
          : next === "history"
            ? timeline()
            : article(next);
    window.scrollTo(0, 0);
  }
  function exit(tab) {
    history.pushState(
      { taskScope: project.scope, projectTab: tab },
      "",
      "#tasks",
    );
    syncRoute(true);
  }
  root.addEventListener("keydown", (ev) => {
    if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === "k") {
      ev.preventDefault();
      ev.stopPropagation();
      search();
    }
  });
  root.addEventListener("click", (ev) => {
    const b = ev.target.closest("[data-cmd]");
    if (!b) return;
    const [cmd, id] = b.dataset.cmd.split(":"),
      i = Number(id);
    switch (cmd) {
      case "home":
      case "gap":
      case "history":
        renderBook(cmd);
        break;
      case "back":
        renderBook(back);
        window.scrollTo(0, previousTop);
        break;
      case "read":
        renderBook(i);
        break;
      case "exit":
        exit("overview");
        break;
      case "repo":
      case "trace":
      case "notes":
        exit(cmd);
        break;
      case "group":
        expanded = expanded === i ? -1 : i;
        nav();
        break;
      case "topic":
        pop(groups[i][0], buckets[i].map((j) => row(j)).join(""));
        break;
      case "proof":
        proof(items[i]);
        break;
      case "searchBox":
        search();
        break;
      case "toggleNav":
        pop("阅读目录", '<div id="nav"></div>');
        nav();
        break;
      case "close":
        dlg.close();
        break;
      case "prefs":
        pop(
          "阅读设置",
          '<p>正文字号</p><div class="filters">' +
            [15, 17, 20].map((n) => btnBook("size:" + n, n + " px")).join("") +
            "</div>" +
            btnBook("dark", "切换明暗模式", "outline"),
        );
        break;
      case "size":
        save("size", i);
        style();
        dlg.close();
        break;
      case "dark":
        save("dark", read("dark") === "1" ? 0 : 1);
        style();
        dlg.close();
        break;
    }
  });

  $("search").innerHTML = ic("search");
  style();
  const requested = pendingChapter || history.state?.chapter;
  const target = items.findIndex((item) => item.id === requested);
  pendingChapter = "";
  renderBook(
    target >= 0
      ? target
      : ["gap", "history"].includes(history.state?.view)
        ? history.state.view
        : "home",
  );
}
