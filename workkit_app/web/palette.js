$("find").innerHTML =
  ic("search", 16) +
  '<span class="hide">搜索工作台</span><kbd class="hide">' +
  (/Mac/.test(navigator.platform) ? "⌘ K" : "Ctrl K") +
  "</kbd>";
$("find").onclick = openPalette;
document.addEventListener("keydown", (event) => {
  if (
    (event.ctrlKey || event.metaKey) &&
    event.key.toLowerCase() === "k" &&
    !event.isComposing
  ) {
    event.preventDefault();
    if (!$("modal").open) openPalette();
  }
});
function openPalette() {
  if (!data) return;
  setDrawer(false);
  dialog(
    "搜索与快捷命令",
    '<input type="search" id="findText" maxlength="120" placeholder="查找项目、知识、任务、记忆、技能或流程" aria-label="搜索工作台"><div id="matches" class="gap"></div>',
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
        .filter(available)
        .map((k) => ["页面", pages[k][0], () => dispatch("go:" + k)]),
    ].filter((x) => hit(x[1]));
    if (!term) return show(items);
    for (const p of visibleProjects()) {
      if (hit(p.name))
        items.push([
          "项目中心",
          p.name,
          () => dispatch("projectHome:" + p.scope),
        ]);
    }
    try {
      const [tasks, mem, archive, { shelves }] = await Promise.all([
        api("tasks", { query: term, mode: "全部" }),
        api("search", { query: term }),
        term.length <= 100 ? api("flow-search", { query: term }) : { rows: [] },
        shelfSnapshot(data).catch(() => ({ shelves: {} })),
      ]);
      if (version !== id || !box.isConnected) return;
      for (const p of visibleProjects()) {
        for (const c of (shelves[p.scope]?.chapters || [])
          .filter((c) => hit(c.title + " " + c.summary))
          .slice(0, 3)) {
          items.push([
            c.old ? "旧版参考" : "知识库",
            p.name + " · " + c.title,
            () =>
              dispatch("readPage:" + p.scope + ":" + encodeURIComponent(c.id)),
          ]);
        }
      }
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
