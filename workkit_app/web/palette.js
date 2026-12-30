$("find").onclick = openPalette;
document.addEventListener("keydown", (e) => {
  if (
    (e.ctrlKey || e.metaKey) &&
    e.key.toLowerCase() === "k" &&
    !e.isComposing
  ) {
    e.preventDefault();
    if (!$("modal").open) openPalette();
  }
});
function queryParts(q) {
  const words = q.toLowerCase().match(/[a-z0-9_]+|[\u3400-\u9fff]+/g) || [];
  return [
    ...new Set(
      words.flatMap((w) =>
        /^[a-z0-9_]+$/.test(w) || w.length < 3
          ? [w]
          : Array.from({ length: w.length - 1 }, (_, i) => w.slice(i, i + 2)),
      ),
    ),
  ].filter(
    (t) =>
      ![
        "怎么",
        "如何",
        "什么",
        "这个",
        "为什么",
        "为什",
        "是否",
        "一个",
        "的是",
      ].includes(t),
  );
}
function projectHits(v, query) {
  const bits = queryParts(query);
  const score = (s) => {
    const lower = s.toLowerCase();
    return (
      (lower.includes(query.toLowerCase()) ? 8 : 0) +
      bits.reduce((n, t) => n + Number(lower.includes(t)), 0)
    );
  };
  const rows = [];
  for (const p of v.sections) {
    const add = (text, kind, citation = "", bonus = 0) => {
      const weight = score(text) + bonus;
      if (weight > 0)
        rows.push({
          title: p.title,
          label: kind,
          text,
          weight,
          link: chapterLink(p),
          citation,
        });
    };
    const intro = [
      p.summary,
      ...p.rules.map((r) => r.when + "，" + r.outcome),
    ].join(" ");
    add(intro, p.group, "", score(p.title) * 3);
    for (const guide of p.guides || [])
      add(guide.title + " · " + guide.summary, "相关技术文档");
    chapterCitations(v, p).forEach((x) => {
      const weight = score(x.text);
      if (weight > 0)
        add(
          x.text,
          x.test ? "测试用例 · 未实测" : "源码注释",
          x.key,
          Math.min(3, score(p.title)),
        );
    });
  }
  const unique = new Set();
  return rows
    .sort((a, b) => b.weight - a.weight)
    .filter((x) => !unique.has(x.text) && unique.add(x.text))
    .slice(0, 12);
}
function openPalette() {
  if (!data) return;
  closeOptions();
  if ($("projectQuery")) {
    $("projectQuery").focus();
    return;
  }
  const p = currentProject(),
    v = currentVolume;
  if (!p) return data.light ? toast("请选择项目") : toolSearch();
  if (p && (!v || v.scope !== p.scope))
    return toast("请等项目读取完成后再搜索");
  dialog(
    p ? "在 " + p.name + " 中搜索" : "查找设置与工具",
    '<input id="findText" type="search" maxlength="120" aria-label="搜索" placeholder="' +
      (p ? "输入业务问题或功能名称" : "输入设置名称") +
      '"><div id="matches"></div>',
    "",
  );
  const input = $("findText"),
    box = $("matches");
  let index = 0,
    rows = [];
  const highlight = () => {
    [...box.querySelectorAll("button")].forEach((node, i) =>
      node.classList.toggle("selected", i === index),
    );
    box.querySelectorAll("button")[index]?.scrollIntoView({ block: "nearest" });
  };
  const choose = (i) => {
    const item = rows[i];
    if (!item) return;
    $("modal").close();
    const href = item.link + (item.citation ? "/ref/" + item.citation : "");
    if (location.hash !== href) location.hash = href;
    else if (item.citation) focusCitation(item.citation);
    else scrollTo(0, 0);
  };
  function list() {
    const term = input.value.trim().toLowerCase();
    rows = term
      ? projectHits(v, term)
      : v.sections
          .filter((x) => x.group === "已实现")
          .map((x) => ({
            title: x.title,
            label: x.group,
            link: chapterLink(x),
          }));
    index = 0;
    box.innerHTML =
      rows
        .map(
          (r) =>
            `<button class="match"><small>${E(r.label)}</small><span><b>${E(r.title)}</b>${r.text ? `<p>${E(r.text)}</p>` : ""}</span></button>`,
        )
        .join("") || blank(p ? "本项目中未找到匹配内容" : "未找到匹配设置");
    if (p)
      box.insertAdjacentHTML(
        "beforeend",
        `<a href="${projectLink("repo")}">查看本项目源码索引 →</a>`,
      );
    box
      .querySelectorAll("button")
      .forEach((b, i) => (b.onclick = () => choose(i)));
    highlight();
  }
  input.oninput = list;
  input.onkeydown = (e) => {
    if (e.key === "Escape" && !e.isComposing) {
      e.preventDefault();
      $("modal").close();
      return;
    }
    if (e.isComposing || !rows.length) return;
    if (e.key === "Enter") {
      e.preventDefault();
      choose(index);
    }
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      index =
        (index + (e.key === "ArrowDown" ? 1 : -1) + rows.length) % rows.length;
      highlight();
    }
  };
  list();
}
function toolSearch() {
  if (!data) return;
  closeOptions();
  dialog(
    "搜索与快捷命令",
    '<input type="search" id="findText" maxlength="120" placeholder="查找设置、任务、记忆、技能或流程" aria-label="搜索工作台"><div id="matches" class="gap"></div>',
    "",
  );
  const input = $("findText"),
    box = $("matches");
  let index = 0,
    list = [],
    version = 0,
    timeout;
  function highlight() {
    [...box.children].forEach((node, i) =>
      node.classList.toggle("selected", i === index),
    );
    box.children[index]?.scrollIntoView({ block: "nearest" });
  }
  function show(rows) {
    list = rows;
    index = 0;
    box.innerHTML =
      rows
        .map(
          ([kind, label]) =>
            `<button class="match"><small>${E(kind)}</small><span>${E(label)}</span></button>`,
        )
        .join("") || blank("没有找到匹配项，请换个关键词");
    rows.forEach((row, i) => {
      box.children[i].onclick = () => choose(i);
    });
    highlight();
  }
  async function choose(i) {
    if (!list[i]) return;
    const open = list[i][2];
    version++;
    $("modal").close();
    try {
      await open();
    } catch (e) {
      err(e);
    }
  }
  async function lookup(term, id) {
    const hit = (value) => String(value).toLowerCase().includes(term);
    const items = [
      ...(data.projects.length
        ? [
            ["快捷操作", "新建任务", () => dispatch("createtask")],
            ["快捷操作", "整理历史会话", () => dispatch("scan")],
          ]
        : []),
      ["快捷操作", "新增本机偏好", () => dispatch("newmem")],
      ["快捷操作", "提示语示例", () => dispatch("prompts")],
      ["快捷操作", "新建流程", () => dispatch("newrun")],
      ...Object.keys(pages)
        .filter((k) => k !== "reader" && available(k))
        .map((k) => ["页面", pages[k][0], () => dispatch("go:" + k)]),
    ].filter((x) => hit(x[1]));
    if (!term) return show(items);
    try {
      const [tasks, mem, archive] = await Promise.all([
        api("tasks", { query: term, mode: "全部" }),
        api("search", { query: term }),
        term.length <= 100 ? api("flow-search", { query: term }) : { rows: [] },
      ]);
      if (version !== id || !box.isConnected) return;
      for (const row of tasks.rows.slice(0, 5))
        items.push([
          "任务",
          row.title + " · " + row.project,
          () => taskDialog(row),
        ]);
      for (const row of mem.rows.slice(0, 5))
        items.push(["记忆", row.body.slice(0, 100), () => editMemory(row)]);
      const matches = new Map(archive.rows.map((r) => [r.id, r]));
      for (const r of [...data.runs.open, ...data.runs.closed]) {
        if (hit(r.current || "")) matches.set(r.id, r);
      }
      for (const row of [...matches.values()].slice(0, 5))
        items.push([
          "流程",
          row.name + " · " + row.id.slice(0, 8),
          () => openRun(row.id),
        ]);
      data.skills
        .map((row, i) => [row, i])
        .filter(([s]) => hit(skillSearchText(s)))
        .slice(0, 5)
        .forEach(([s, i]) =>
          items.push(["技能", s.key, () => dispatch("skill:" + i)]),
        );
      show(items);
    } catch (e) {
      if (version === id && box.isConnected)
        box.textContent = "搜索失败，请调整关键词后重试";
    }
  }
  input.oninput = () => {
    clearTimeout(timeout);
    const id = ++version;
    list = [];
    box.textContent = "正在搜索…";
    timeout = setTimeout(
      () => lookup(input.value.trim().toLowerCase(), id),
      160,
    );
  };
  input.onkeydown = (e) => {
    if (e.isComposing) return;
    if (e.key === "Escape") {
      e.preventDefault();
      $("modal").close();
      return;
    }
    if (!list.length) return;
    if (e.key === "Enter") {
      e.preventDefault();
      choose(index);
    }
    if (["ArrowDown", "ArrowUp"].includes(e.key)) {
      e.preventDefault();
      index =
        (index + (e.key === "ArrowDown" ? 1 : -1) + list.length) % list.length;
      highlight();
    }
  };
  $("modal").addEventListener(
    "close",
    () => {
      clearTimeout(timeout);
      version++;
    },
    { once: true },
  );
  input.focus();
  lookup("", version);
}
