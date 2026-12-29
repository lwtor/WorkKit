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
  root.innerHTML = /* HTML */ `<style>
      * {
        box-sizing: border-box;
      }
      .reader {
        --ink: #192433;
        --soft: #576577;
        --blue: #3154ca;
        --faint: #ebeffd;
        --line: #e3e7ec;
        --rail: #f7f9fc;
        --paper: #fff;
        --green: #137562;
        --mint: #e9f7f1;
        --amber: #a55416;
        --cream: #fdf3e6;
        --sz: 17px;
        margin: 0;
        font:
          15px/1.65 "Segoe UI",
          "Microsoft YaHei",
          sans-serif;
        color: var(--ink);
        background: var(--paper);
      }
      :host-context([data-theme="dark"]) .reader:not(.day),
      .reader.night {
        --ink: #e1e6f0;
        --soft: #a7b2c4;
        --blue: #a2b7ff;
        --faint: #263253;
        --line: #313c50;
        --rail: #161e2d;
        --paper: #101722;
        --green: #7edbbf;
        --mint: #1b3b36;
        --amber: #ffbc74;
        --cream: #342922;
        color-scheme: dark;
      }
      button,
      input,
      select {
        font: inherit;
        color: inherit;
      }
      button {
        cursor: pointer;
        background: none;
        border: 0;
        padding: 0;
        display: inline-flex;
        align-items: center;
        justify-content: center;
        gap: 9px;
        text-align: left;
        border-radius: 8px;
      }
      button:hover {
        color: var(--blue);
        background: var(--faint);
      }
      button:focus-visible,
      input:focus-visible {
        outline: 2px solid var(--blue);
      }
      a {
        color: var(--blue);
        text-decoration: none;
      }
      a:hover {
        text-decoration: underline;
      }
      svg.ic {
        width: 19px;
        height: 19px;
        flex: none;
        vertical-align: middle;
      }
      small,
      .muted {
        color: var(--soft);
        font-size: 13px;
      }
      h1,
      h2,
      h3,
      p {
        margin: 0;
      }
      h1 {
        font-size: 36px;
        letter-spacing: -1px;
        line-height: 1.3;
      }
      h2 {
        font-size: 21px;
        letter-spacing: -0.4px;
        line-height: 1.4;
      }
      h3 {
        font-size: 17px;
      }
      b,
      strong,
      h1,
      h2,
      h3 {
        font-weight: 650;
      }
      .flex,
      .between {
        display: flex;
        align-items: center;
        gap: 10px;
      }
      .between {
        justify-content: space-between;
      }
      .eyebrow {
        font:
          600 12px/1.5 "Segoe UI",
          sans-serif;
        letter-spacing: 1.5px;
        color: var(--blue);
        margin-bottom: 11px;
      }
      .pill {
        display: inline-flex;
        gap: 6px;
        align-items: center;
        white-space: nowrap;
        border-radius: 6px;
        color: var(--soft);
        background: var(--rail);
        font-size: 12px;
        padding: 3px 8px;
        line-height: 1.55;
      }
      .blue {
        background: var(--faint);
        color: var(--blue);
      }
      .green {
        background: var(--mint);
        color: var(--green);
      }
      .amber {
        background: var(--cream);
        color: var(--amber);
      }
      aside {
        width: 262px;
        position: sticky;
        float: left;
        top: 0;
        height: 100%;
        background: var(--rail);
        border-right: 1px solid var(--line);
        display: flex;
        flex-direction: column;
        z-index: 4;
      }
      .brand {
        height: 71px;
        padding: 0 24px;
        font-size: 21px;
        letter-spacing: -0.65px;
        flex: none;
      }
      .brand span {
        letter-spacing: 0;
        border-left: 1px solid var(--line);
        padding-left: 13px;
        font-size: 14px;
        color: var(--soft);
      }
      nav {
        padding: 15px 16px;
        overflow: auto;
        flex: 1;
      }
      nav button {
        width: 100%;
        justify-content: flex-start;
        padding: 10px 12px;
        gap: 12px;
        font-size: 14px;
        line-height: 1.5;
        margin-bottom: 3px;
      }
      nav .ic {
        color: var(--soft);
      }
      nav .active {
        color: var(--blue);
        background: var(--faint);
        font-weight: 600;
      }
      nav .active .ic {
        color: inherit;
      }
      nav .group {
        font-weight: 550;
      }
      nav label {
        display: block;
        margin: 24px 12px 12px;
        color: var(--soft);
        font-size: 12px;
        letter-spacing: 1.5px;
      }
      nav .num {
        font:
          12px Consolas,
          monospace;
        color: var(--soft);
      }
      .right {
        margin-left: auto;
      }
      .sub {
        margin: 0 0 10px 19px;
        border-left: 1px solid var(--line);
        padding-left: 8px;
      }
      .sub button {
        font-size: 13px;
        color: var(--soft);
        padding: 8px 9px;
      }
      .foot {
        padding: 17px 26px;
        border-top: 1px solid var(--line);
        font-size: 12px;
        color: var(--soft);
      }
      .shell {
        margin-left: 262px;
      }
      header {
        position: sticky;
        top: 0;
        z-index: 2;
        background: var(--paper);
        border-bottom: 1px solid var(--line);
        height: 66px;
        padding: 0 36px;
        font-size: 14px;
      }
      header button {
        padding: 7px 10px;
      }
      header .search {
        background: var(--rail);
        border: 1px solid var(--line);
        width: 235px;
        color: var(--soft);
        justify-content: flex-start;
        font-size: 13px;
      }
      kbd {
        font: 11px "Segoe UI";
        padding: 2px 6px;
        border-radius: 4px;
        border: 1px solid var(--line);
        background: var(--paper);
      }
      main {
        max-width: 900px;
        padding: 40px 42px 90px;
        margin: auto;
        overflow-wrap: anywhere;
      }
      .hero {
        display: flex;
        align-items: center;
        position: relative;
        justify-content: space-between;
        padding: 2px 0 29px;
        gap: 15px;
      }
      #book {
        width: 220px;
        max-width: 31%;
        height: auto;
        flex: none;
      }
      .hero h1 {
        font-size: 44px;
        letter-spacing: -1.6px;
      }
      .lead,
      article p {
        font-size: var(--sz);
        line-height: 1.95;
        color: var(--ink);
        max-width: 42em;
      }
      .lead {
        color: var(--soft);
        margin: 13px 0 15px;
      }
      .summary {
        border-radius: 12px;
        padding: 19px 22px;
        background: var(--rail);
        border: 1px solid var(--line);
        margin: 0 0 30px;
        display: flex;
        gap: 18px;
        align-items: center;
      }
      .summary p {
        color: var(--soft);
        font-size: 15px;
        line-height: 1.8;
        margin-top: 5px;
      }
      .summary button {
        color: var(--blue);
        white-space: nowrap;
        padding: 8px;
        font-size: 14px;
      }
      .unit {
        margin: 29px 0 14px;
      }
      .unit button,
      .link {
        font-size: 14px;
        color: var(--blue);
        padding: 4px 6px;
      }
      .row {
        display: flex;
        justify-content: flex-start;
        width: 100%;
        gap: 16px;
        padding: 17px 3px;
        border-radius: 0;
        border-bottom: 1px solid var(--line);
        line-height: 1.55;
      }
      .row:first-child {
        border-top: 1px solid var(--line);
      }
      .row .txt {
        flex: 1;
      }
      .row p {
        font-size: 14px;
        color: var(--soft);
        margin-top: 5px;
      }
      .row .ic {
        color: var(--soft);
      }
      .row strong {
        font-size: 16px;
      }
      .row:hover {
        background: var(--rail);
      }
      .tile {
        display: grid;
        place-items: center;
        width: 40px;
        height: 40px;
        flex: none;
        border-radius: 11px;
      }
      .tile .ic {
        color: inherit;
        width: 22px;
        height: 22px;
      }
      .topics {
        display: grid;
        grid-template-columns: 1fr 1fr;
        column-gap: 28px;
      }
      .topics .row:first-child {
        border-top: none;
      }
      .topics .row {
        padding: 15px 0;
      }
      .topics .txt {
        font-size: 14px;
      }
      .topics .num {
        color: var(--blue);
        font: 13px Consolas;
      }
      .topics .ic {
        width: 15px;
      }
      .read {
        max-width: 730px;
        margin: 0 auto;
      }
      .read .lead {
        margin-bottom: 22px;
      }
      .read h2 {
        margin: 30px 0 9px;
      }
      .read .call {
        padding: 16px 20px;
        background: var(--cream);
        margin: 24px 0 18px;
        border-radius: 10px;
      }
      .call b {
        color: var(--amber);
        font-size: 14px;
      }
      .call p {
        margin-top: 4px;
      }
      .primary,
      .outline {
        padding: 10px 16px;
        border: 1px solid var(--line);
        font-size: 14px;
      }
      .primary {
        background: var(--blue);
        color: var(--paper);
        border-color: transparent;
      }
      .primary:hover {
        opacity: 0.85;
        background: var(--blue);
        color: var(--paper);
      }
      .actions {
        margin: 22px 0;
        flex-wrap: wrap;
      }
      .pager {
        border-top: 1px solid var(--line);
        padding-top: 16px;
        margin-top: 32px;
        align-items: flex-start;
      }
      .pager button {
        font-size: 14px;
        color: var(--blue);
        max-width: 48%;
      }
      .timeline {
        margin: 20px 0 0 5px;
        padding-left: 22px;
        border-left: 1px solid var(--line);
      }
      .timeline p {
        font-size: calc(var(--sz) - 1px);
        margin: 5px 0 24px;
      }
      .timeline b {
        display: block;
        position: relative;
      }
      .timeline b:before {
        content: "";
        width: 8px;
        height: 8px;
        background: var(--blue);
        border-radius: 50%;
        position: absolute;
        left: -27px;
        top: 9px;
      }
      .hint {
        font-size: 13px;
        color: var(--soft);
        line-height: 1.8;
        margin-top: 18px;
      }
      .evidence {
        font-size: 14px;
        overflow-wrap: anywhere;
      }
      .evidence h3 {
        margin: 22px 0 10px;
      }
      .evidence p {
        margin-bottom: 7px;
      }
      .evidence code {
        font:
          13px/1.6 Consolas,
          monospace;
        color: var(--blue);
        word-break: break-word;
      }
      .item {
        padding: 10px 0;
        border-bottom: 1px solid var(--line);
      }
      .item small {
        display: block;
        margin: 4px 0;
      }
      dialog {
        background: var(--paper);
        color: var(--ink);
        border: 1px solid var(--line);
        border-radius: 16px;
        max-width: 93vw;
        width: 580px;
        max-height: 83vh;
        padding: 22px;
        box-shadow: 0 18px 80px #08153620;
      }
      dialog::backdrop,
      #shade {
        background: #0a163a44;
      }
      dialog.side {
        position: fixed;
        inset: 0 0 0 auto;
        height: 100%;
        max-height: 100%;
        margin: 0;
        width: 490px;
        border-radius: 0;
        padding: 25px 28px 60px;
      }
      .x {
        padding: 7px;
      }
      .filters {
        display: flex;
        gap: 6px;
        flex-wrap: wrap;
        margin: 18px 0;
      }
      .filters button {
        padding: 6px 12px;
        font-size: 14px;
        border: 1px solid var(--line);
      }
      .filters .active {
        background: var(--faint);
        color: var(--blue);
        border-color: var(--blue);
      }
      #q {
        width: 100%;
        padding: 10px 14px;
        border-radius: 8px;
        background: var(--paper);
        border: 1px solid var(--line);
        margin: 16px 0 9px;
      }
      #hits {
        max-height: 55vh;
        overflow: auto;
      }
      #hits .row {
        padding: 10px 0;
      }
      .mobile,
      #shade {
        display: none;
      }
      .gapline {
        border-bottom: 1px solid var(--line);
        padding-bottom: 18px;
        margin-bottom: 13px;
      }
      .group .ic {
        width: 15px;
      }
      .group[aria-expanded="true"] .ic {
        transform: rotate(90deg);
      }
      .crumb {
        overflow: hidden;
        white-space: nowrap;
      }
      .crumb b {
        overflow: hidden;
        text-overflow: ellipsis;
      }
      button:disabled {
        opacity: 0.5;
      }
      .toolbar {
        flex: none;
      }
      @media (max-width: 1060px) {
        main {
          padding: 30px 32px 72px;
        }
        .hero h1 {
          font-size: 38px;
        }
        header {
          padding: 0 24px;
        }
        header .search {
          width: auto;
        }
        header .search kbd {
          display: none;
        }
        .summary {
          flex-wrap: wrap;
          gap: 6px;
        }
        .summary button {
          padding: 0;
        }
        .topics {
          grid-template-columns: 1fr;
        }
      }
      @media (max-width: 850px) {
        aside {
          display: none;
        }
        .shell {
          margin: 0;
        }
        .mobile {
          display: inline-flex;
        }
        .reader.nav aside {
          display: flex;
          width: min(300px, 87vw);
        }
        .reader.nav #shade {
          display: block;
          position: fixed;
          inset: 0;
          z-index: 3;
        }
        header {
          padding: 0 14px;
        }
        header .search span {
          display: none;
        }
        header .search {
          border: none;
          background: none;
        }
        .toolbar {
          gap: 2px;
        }
      }
      @media (max-width: 580px) {
        .crumb .muted,
        .crumb .sep {
          display: none;
        }
        .crumb {
          gap: 3px;
        }
        main {
          padding: 25px 19px 65px;
        }
        #book {
          position: absolute;
          width: 92px;
          top: -12px;
          right: 0;
        }
        .hero .lead {
          margin-top: 20px;
        }
        .hero h1 {
          font-size: 32px;
        }
        .hero {
          padding-bottom: 20px;
        }
        .summary {
          padding: 14px;
        }
        .row {
          gap: 10px;
          padding: 15px 0;
        }
        .row .tile {
          width: 31px;
          height: 31px;
        }
        .row .pill {
          display: none;
        }
        .row .txt strong {
          font-size: 15px;
        }
        dialog.side {
          padding: 18px 19px;
        }
        .read h1,
        h1 {
          font-size: 28px;
        }
        h2 {
          font-size: 19px;
        }
        .actions {
          gap: 7px;
        }
        .primary,
        .outline {
          padding: 9px 10px;
        }
        .toolbar button {
          padding: 6px;
        }
        .flex {
          gap: 7px;
        }
      }

      .reader {
        position: relative;
        border: 1px solid var(--line);
        padding: 0;
        margin: 0;
        max-height: none;
        max-width: none;
        width: 100%;
        height: calc(100dvh - 123px);
        border-radius: 14px;
        overflow: auto;
        overscroll-behavior: contain;
        overflow-wrap: anywhere;
      }
      nav {
        overflow: auto;
      }
      .item code {
        overflow-wrap: anywhere;
        white-space: normal;
      }
      .reader button {
        min-width: 0;
      }
      .reader .summary {
        flex-wrap: wrap;
      }
      @media (max-width: 650px) {
        .toolbar .search span,
        .crumb .sep,
        .crumb b {
          display: none;
        }
        .actions,
        .pager {
          flex-wrap: wrap;
        }
        .hero > div {
          min-width: 0;
        }
        .hero h1 {
          padding-right: 75px;
        }
      }
      nav details {
        padding-left: 8px;
        border-left: 1px solid var(--line);
      }
      nav summary {
        cursor: pointer;
        padding: 6px;
      }
      .branch,
      .source {
        display: block;
        width: 100%;
        padding: 15px 0;
        border-bottom: 1px solid var(--line);
        overflow-wrap: anywhere;
      }
      .branch strong,
      .branch span {
        display: block;
        margin-top: 6px;
      }
      .branch span,
      .source p,
      .journey p {
        font-size: 15px;
        line-height: 1.8;
        color: var(--soft);
      }
      .journey li {
        padding: 6px 0;
      }
      .reader main {
        padding: 26px clamp(16px, 3vw, 40px) 60px;
      }
      .reader h1 {
        font-size: 28px;
      }
      .reader header {
        padding: 0 14px;
      }
      .reader .crumb b {
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
        max-width: 12vw;
      }
      @media (max-width: 1200px) {
        .reader header .search span,
        .reader .crumb b,
        .reader .sep {
          display: none;
        }
        .reader header .search {
          width: auto;
        }
      }
      @media (max-width: 850px) {
        .reader.nav aside {
          position: absolute;
          top: 0;
          left: 0;
        }
        .reader.nav #shade {
          position: absolute;
        }
        .reader.nav {
          overflow: hidden;
        }
      }
      @media (max-width: 600px) {
        .reader header {
          gap: 2px;
          padding: 0 8px;
        }
        .toolbar {
          gap: 3px;
        }
        .reader header button {
          padding: 5px;
        }
        .reader .crumb .muted {
          display: none;
        }
      }
    </style>
    <section class="reader" id="reader" aria-label="项目手册">
      <aside>
        <div class="brand flex"><b>阅读目录</b></div>
        <nav id="nav"></nav>
        <div class="foot">
          <button data-cmd="repo">检索源码</button>　<button data-cmd="trace">
            需求追踪
          </button>
        </div>
      </aside>
      <div id="shade" data-cmd="toggleNav"></div>
      <div class="shell">
        <header class="between">
          <div class="flex crumb">
            <button
              class="mobile"
              id="menu"
              aria-label="打开目录"
              data-cmd="toggleNav"
            ></button
            ><button class="muted" data-cmd="home">项目手册</button
            ><span class="muted sep">/</span><b id="crumb"></b>
          </div>
          <div class="flex toolbar">
            <button
              class="search"
              id="search"
              data-cmd="searchBox"
              aria-label="搜索本书"
            ></button
            ><button data-cmd="prefs" aria-label="阅读设置" title="阅读设置">
              <b style="font:600 18px Georgia">Aa</b></button
            ><button data-cmd="exit" class="outline">项目详情</button>
          </div>
        </header>
        <main id="page"></main>
      </div>
      <dialog id="dlg"></dialog>
    </section>`;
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
  const art = `<svg id="book" viewBox="0 0 230 158" aria-hidden="true"><defs><pattern id="dots" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="4" cy="4" r=".9" fill="#7485b3" opacity=".32"/></pattern><linearGradient id="cover" x2="1" y2="1"><stop stop-color="#779bf6"/><stop offset="1" stop-color="#264ac3"/></linearGradient></defs><rect width="230" height="158" fill="url(#dots)"/><path d="M26 106l95 48 90-45-94-44z" fill="#6583e0" opacity=".14"/><g stroke="#3357bb" stroke-width="1.5" stroke-linejoin="round"><path d="M33 86l87 42 82-42v14l-82 42-87-42z" fill="#e0e8fd"/><path d="M33 86l81-41 88 41-82 42z" fill="#b0c4fa"/><path d="M33 86v14l87 42v-14z" fill="#6587dc"/><path d="M33 64l87 42 82-42v15l-82 42-87-43z" fill="#f8faff"/><path d="M33 64l81-41 88 41-82 42z" fill="#d2dffd"/><path d="M33 64v14l87 43v-15z" fill="#91acf2"/><path d="M33 45l87 42 82-42v14l-82 42-87-42z" fill="#f5f8ff"/><path d="M33 45l80-40 89 40-82 42z" fill="url(#cover)"/><path d="M33 45v14l87 42V87z" fill="#294bb6"/><path d="M47 38l86 42" stroke="#acc4ff"/><path d="M155 76v23l7-8 7 1V69" fill="#f4bb67" stroke="#e4a54e"/></g><g fill="none" stroke="#fff" stroke-linecap="round"><path d="M99 28l44 21m-54-16 31 15" stroke-width="3.6"/><path d="M46 58l24 11m-24 9 24 11m-24 11 24 11" stroke-width="2.2"/></g></svg>`;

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
    if (trace.wiki?.length) {
      const last = items.findIndex((a) => a.id === read("last"));
      return `<div class="hero"><div><div class="eyebrow">知识库　/　${trace.wiki.length} 篇知识 · ${repo.guides.length} 篇导读 · 索引 ${e(rev)}</div><h1>${e(project.name)}</h1><p class="lead">${e(items.find((x) => x.wiki?.group === "用途" && !x.wiki.historical)?.goal || project.summary || project.ai_summary || "按模块查看功能和实现")}</p></div>${art}</div>
      ${items.some((a) => a.wiki?.historical) ? `<div class="call"><b>已对照当前提交</b><p>旧版章节中，${items.filter((a) => a.wiki?.historical && !a.wiki.stale).length} 篇直接来源未变，${items.filter((a) => a.wiki?.historical && a.wiki.stale).length} 篇需要复核。展开章节可查看变化。</p></div>` : ""}
      <div class="between"><h2>按主题阅读</h2>${last >= 0 ? btnBook("read:" + last, "继续阅读 · " + e(items[last].title), "link") : btnBook("searchBox", "查找功能或函数 →", "link")}</div>
      <div class="topics">${buckets
        .map((b, g) =>
          b.length
            ? btnBook(
                "read:" + b[0],
                `<div class="txt"><strong>${groups[g][0]} · ${b.length}</strong><p>${e(
                  b
                    .slice(0, 3)
                    .map((i) => items[i].title)
                    .join("、"),
                )}</p></div>`,
                "row",
              )
            : "",
        )
        .join("")}</div>`;
    }
    const last = items.findIndex((a) => a.id === read("last"));
    const ranked = order
      .slice()
      .sort((i, j) => score(items[j]) - score(items[i]));
    function score(a) {
      return (
        (a.status === "相关测试失败"
          ? 8
          : a.status === "相关测试通过"
            ? 0
            : 4) +
        (a.past.length ? 2 : 0) +
        (a.gap ? 1 : 0)
      );
    }
    const focus = ranked.shift(),
      a = items[focus];
    const picks = [
      ...new Set(
        [
          ranked.find((i) => items[i].past.length),
          ranked.find((i) => items[i].status === "相关测试通过"),
          ...ranked,
        ].filter((i) => i != null),
      ),
    ].slice(0, 3);
    return (
      `<div class="hero"><div><div class="eyebrow">项目手册　 /　 索引 ${e(rev)}</div><h1>${e(project.name)}</h1><p class="lead">${e(items.find((x) => x.wiki?.group === "用途" && !x.wiki.historical)?.goal || project.summary || project.ai_summary || "暂无项目简介")}</p></div>${art}</div>` +
      (!a
        ? empty
        : `<div class="summary"><div style="flex:1"><h3>${e(a.title)} · ${e(a.status)}</h3><p>${e(a.gap || a.assessment || a.goal)}</p></div>${btnBook("read:" + focus, "查看详情 →")}</div>` +
          (last >= 0
            ? btnBook(
                "read:" + last,
                "继续阅读　" + e(items[last].title) + " →",
                "link",
              )
            : "") +
          (picks.length
            ? '<div class="unit between"><h2>推荐阅读</h2>' +
              btnBook("gap", "还缺什么 →") +
              "</div>" +
              picks.map((i) => row(i)).join("")
            : "") +
          '<h2 class="unit">按主题浏览</h2><div class="topics">' +
          buckets
            .map((b, g) =>
              b.length
                ? btnBook(
                    "topic:" + g,
                    `<span class="tile blue">${ic("book")}</span><div class="txt"><strong>${groups[g][0]}</strong><p>${b.length} 篇 · ${e(items[b[0]].title)}</p></div>`,
                    "row",
                  )
                : "",
            )
            .join("") +
          "</div>") +
      `<p class="hint">${stamp}。记录仅反映已索引版本。</p>`
    );
  }
  const context = chapterContext(items, repo, groupName);
  function article(i) {
    const a = items[i],
      j = order.indexOf(i);
    return `<article class="read">${btnBook("back", "← 返回列表", "link")}<div class="eyebrow">${e(project.name)}　 /　 ${groups[expanded][1]}　 /　 ${groups[expanded][0]}</div><h1>${e(a.title)}</h1><p class="lead">${e(a.wiki ? (a.wiki.stale ? "历史说明 · " : a.wiki.historical ? "旧版参考 · " : "") + a.goal : a.assessment || "暂无实现结论")}</p><div class="hint">${e(a.status)} · ${stamp}</div>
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
  function renderBook(next) {
    dlg.close();
    reader.classList.remove("nav");
    if (typeof next === "number") {
      if (typeof current === "string") {
        back = current;
        previousTop = reader.scrollTop;
      }
      expanded = buckets.findIndex((b) => b.includes(next));
      save("last", items[next].id);
    }
    current = next;
    if (bookScope())
      history.replaceState(
        { ...history.state, chapter: items[next]?.id || "" },
        "",
      );
    nav();
    $("crumb").textContent =
      items[next]?.title ||
      { home: "项目概览", gap: "还缺什么", history: "版本演进" }[next];
    $("page").innerHTML =
      next === "home"
        ? home()
        : next === "gap"
          ? gaps()
          : next === "history"
            ? timeline()
            : article(next);
    reader.scrollTop = 0;
    const active = $("nav").querySelector(".sub .active");
    if (active)
      $("nav").scrollTop = Math.max(
        0,
        active.offsetTop - $("nav").clientHeight / 2,
      );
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
        reader.scrollTop = previousTop;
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
        reader.classList.toggle("nav");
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
  $("menu").innerHTML = ic("menu");
  $("search").innerHTML = ic("search") + "<span>搜索知识库　Ctrl K</span>";
  style();
  const requested = pendingChapter || history.state?.chapter;
  const target = items.findIndex((item) => item.id === requested);
  pendingChapter = "";
  renderBook(target >= 0 ? target : "home");
}
