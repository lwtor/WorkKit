const typeName = { skill: "Skill", rule: "个人规则", workflow: "工作流程" };
function skillSearchText(x) {
  return [x.key, x.intro, x.category, ...(x.tags || [])].join(" ");
}
function filterBar(labels) {
  return (
    '<div class="between wrap"><div class="tabs">' +
    labels
      .map((x, i) =>
        btn(x, "filter:" + x, filter === x || (!filter && !i) ? "on" : ""),
      )
      .join("") +
    '</div><input type="search" id="q" aria-label="筛选当前列表" class="search" placeholder="搜索名称或内容" value="' +
    E(q) +
    '"></div><div id="results" class="gap"></div>'
  );
}
function results() {
  if (!$("results")) return;
  let arr = [],
    match = (x) => x.toLowerCase().includes(q.toLowerCase()),
    keep = (f) => !filter || filter == "全部" || filter === f;
  if (page() == "tasks") return taskResults();
  if (page() == "memory") return memoryResults();
  if (page() === "skills") {
    const identity = (key) => key.split("/").at(-1).split("@")[0].toLowerCase();
    const counts = new Map();
    for (const s of data.skills)
      counts.set(identity(s.key), (counts.get(identity(s.key)) || 0) + 1);
    data.skills.forEach((x, i) => {
      const source = x.key.split("/")[0];
      const multiple = counts.get(identity(x.key)) > 1;
      if (
        (keep(source) ||
          (filter === "收藏" && x.favorite) ||
          (filter === "已记录使用" && x.uses > 0) ||
          (filter === "同名" && multiple)) &&
        match(skillSearchText(x))
      )
        arr.push(
          listrow(
            "skill",
            x.key,
            x.intro || "暂无简介",
            (x.favorite ? pill("已收藏") : "") +
              (x.category ? pill(x.category, "neutral") : "") +
              (x.tags || []).map((t) => pill("#" + t, "neutral")).join("") +
              btn("写提示语", "skillprompt:" + i, "primary") +
              btn("检查", "skillcheck:" + i, "thin") +
              btn("整理", "organize:" + i, "thin") +
              (multiple ? pill("同名", "warn") : "") +
              pill(
                source +
                  (["系统", "插件缓存"].includes(source) ? " · 只读" : ""),
                "neutral",
              ) +
              btn("详情", "skill:" + i, "thin"),
            "purple",
          ),
        );
    });
  }
  if (page() == "assets")
    data.assets.forEach((x, i) => {
      let kind = x.key.split("/")[0];
      if (keep(typeName[kind]) && match(x.key + x.intro))
        arr.push(
          listrow(
            kind === "workflow" ? "flow" : kind === "rule" ? "rule" : "skill",
            x.key,
            (x.follow ? "跟踪来源 · " : "") + x.intro,
            pill(x.state, x.state === "已同步" ? "" : "warn") +
              btn("管理", "asset:" + i, "thin"),
            "blue",
          ),
        );
    });
  $("results").innerHTML =
    "<small>共 " +
    arr.length +
    " 项</small>" +
    arr.join("") +
    (arr.length
      ? ""
      : q || filter
        ? blank("没有匹配的记录") + btn("清除筛选", "clear")
        : blank(
            page() === "skills"
              ? "未发现技能，请检查宿主的 skills 目录和 SKILL.md 文件。"
              : "暂无共享能力，可从本机技能导入。",
          ));
}

async function packageHistory() {
  const entries = await api("packages");
  const previous = entries.map((v, i) =>
    entries.slice(i + 1).find((p) => p.name === v.name),
  );
  const content = entries
    .map(
      (v, i) =>
        `<article class="noteEntry"><div class="between wrap"><b>${E(v.name)}</b>${pill(v.installs + " 个安装记录", v.installs ? "" : "neutral")}</div><small>${E(v.created)} UTC · ${v.files} 个文件</small><p><code>${E(v.revision)}</code></p>${previous[i] ? btn("与上一版比较", "pkgdiff:" + i, "thin") : ""}</article>`,
    )
    .join("");
  dialog(
    "本机技能包版本",
    note(
      "最近 100 次新增版本，按导入时间排列。安装记录未检查磁盘上的后续改动。",
    ) +
      (content || blank("暂未导入完整技能包")) +
      "<pre>python3 kit.py package import 技能目录</pre>",
    "",
    async (_, i) => {
      const v = entries[i],
        old = previous[i];
      const rows = await api("package-diff", {
        key: v.name,
        old: old.revision,
        new: v.revision,
      });
      dialog(
        "版本差异 · " + v.name,
        note(
          old.revision.slice(0, 12) +
            " → " +
            v.revision.slice(0, 12) +
            " · " +
            rows.length +
            " 个文件",
        ) +
          rows
            .map(
              (c) =>
                '<article class="noteEntry">' +
                pill(!c.old ? "新增" : !c.new ? "删除" : "修改") +
                " <b>" +
                E(c.path) +
                "</b>" +
                (c.old && c.new && c.old[0] !== c.new[0]
                  ? note(c.new[0] === "x" ? "增加执行权限" : "移除执行权限")
                  : "") +
                (c.diff
                  ? "<pre>" + E(c.diff) + "</pre>"
                  : c.preview
                    ? note(
                        c.preview === "limit"
                          ? "超出预览总长度"
                          : "二进制或大文件，省略正文",
                      )
                    : "") +
                "</article>",
            )
            .join(""),
        btn("返回版本列表", "packages"),
      );
    },
  );
}

function organizeSkill(s) {
  const base = { key: s.key, revision: s.revision || 0 };
  return dialog(
    "整理 · " + s.key,
    note("仅保存在本机，不改动技能文件。可在技能页搜索分类和标签。") +
      field("分类（最多 24 字）", "skillGroup", s.category || "") +
      field(
        "标签（逗号分隔，最多 10 个）",
        "skillTags",
        (s.tags || []).join("，"),
      ) +
      '<label><input type="checkbox" id="favorite" ' +
      (s.favorite ? "checked" : "") +
      "> 收藏</label>" +
      note(
        "手动记录 " +
          (s.uses || 0) +
          " 次" +
          (s.lastUsed
            ? "，最近 " + new Date(s.lastUsed * 1000).toLocaleString()
            : "") +
          "。记录使用不会运行技能或保存表单。",
      ),
    btn("记录一次使用", "loguse") + save(),
    (b) =>
      b === "loguse"
        ? run("skill-use", base)
        : run("skill-profile", {
            ...base,
            category: $("skillGroup").value,
            tags: $("skillTags").value,
            favorite: $("favorite").checked,
          }),
  );
}

async function checkSkill(skill) {
  const r = await api("skill-check", { key: skill.key });
  const labels = {
    frontmatter: "缺少元数据区",
    name: "名称缺失或格式错误",
    description: "请检查描述",
    unreadable: "文件不可读",
    "too-large": "超过检查大小上限",
    "empty-body": "正文为空",
    "directory-mismatch": "目录与名称不一致",
    "local-dependency": "本地资源存在",
    "missing-resource": "本地资源缺失",
    "machine-specific": "包含本机路径",
    "outside-skill": "引用超出技能目录",
    "linked-resource": "链接资源未跟随",
    "nonportable-path": "路径无法跨设备使用",
    "long-instructions": "说明较长",
  };
  return dialog(
    "技能检查 · " + skill.key,
    note(
      "静态检查常见命令及文件引用。工具可见性取决于工作台的 PATH，未执行脚本或验证版本。",
    ) +
      "<h3>格式</h3>" +
      (r.issues.map((k) => pill(labels[k] || k, "warn")).join(" ") ||
        "未发现格式问题") +
      "<h3>命令线索</h3>" +
      (r.tools
        .map((t) =>
          pill(
            t.name + (t.available ? " · 可用" : " · 未找到"),
            t.available ? "neutral" : "warn",
          ),
        )
        .join(" ") || "未识别到常见命令") +
      "<h3>资源与可移植性 · " +
      r.count +
      "</h3>" +
      (r.warnings
        .map(
          (w) =>
            "<p>" +
            (w.line ? "第 " + w.line + " 行 · " : "") +
            E(labels[w.code] || w.code) +
            "</p>",
        )
        .join("") || "无提示") +
      (r.count > 100 ? note("仅显示前 100 项") : ""),
    btn("关闭", "close"),
  );
}

function taskSkillSuggestions(task) {
  const input = [task.title, ...task.notes.map((n) => n.body)]
    .join(" ")
    .toLowerCase();
  const words = new Set(input.match(/[a-z0-9]{2,}/g) || []);
  const matches = data.skills
    .flatMap((s, index) => {
      if (s.key.startsWith("插件缓存/")) return [];
      const names = s.key.split("/").at(-1).split(/[-_]/);
      const labels = [...(s.tags || []), s.category, ...names].filter(
        (x) => x && x.length >= 2,
      );
      const terms = [
        ...new Set(
          labels.filter((t) =>
            /^[a-z0-9]+$/i.test(t)
              ? words.has(t.toLowerCase())
              : input.includes(t.toLowerCase()),
          ),
        ),
      ];
      return terms.length ? [{ s, index, terms }] : [];
    })
    .sort(
      (a, b) =>
        b.terms.length - a.terms.length ||
        Number(!!b.s.favorite) - Number(!!a.s.favorite),
    )
    .slice(0, 3);
  if (!matches.length) return "";
  return (
    '<details class="flowDetails" id="suggestions"><summary>相关技能 · ' +
    matches.length +
    "</summary>" +
    matches
      .map(
        ({ s, index, terms }) =>
          "<p>" +
          E(s.key) +
          " · 匹配 " +
          E(terms.join("、")) +
          " " +
          btn("检查", "skillcheck:" + index, "thin") +
          " " +
          btn("查看", "skill:" + index, "thin") +
          "</p>",
      )
      .join("") +
    "</details>"
  );
}

function unsavedSkill() {
  return (
    $("modal").open &&
    $("skillGroup") &&
    ["skillGroup", "skillTags", "favorite"].some((id) => {
      const node = $(id);
      return node.type === "checkbox"
        ? node.checked !== node.defaultChecked
        : node.value !== node.defaultValue;
    })
  );
}
$("modal").addEventListener("cancel", (e) => {
  if (unsavedSkill() || unsavedTask()) {
    e.preventDefault();
    dispatch("close").catch(err);
  }
});

function bulkFavorites() {
  const rows = [
    ...document.querySelectorAll('#results [data-a^="organize:"]'),
  ].map((el) => data.skills[+el.dataset.a.split(":")[1]]);
  if (!rows.length) throw Error("没有可选技能");
  dialog(
    "批量收藏",
    note("选择当前筛选结果中的技能，最多 100 个。保留原分类与标签。") +
      '<label>操作<select id="bulkMode"><option value="add">收藏</option><option value="remove">取消收藏</option></select></label><div id="bulkList">' +
      rows
        .map(
          (s, i) =>
            '<label><input type="checkbox" value="' +
            i +
            '"> ' +
            E(s.key) +
            (s.favorite ? " · 已收藏" : "") +
            "</label>",
        )
        .join("") +
      "</div>",
    save("应用到所选技能"),
    () => {
      const selected = Object.fromEntries(
        [...document.querySelectorAll("#bulkList input:checked")].map((n) => [
          rows[n.value].key,
          rows[n.value].revision || 0,
        ]),
      );
      return run("bulk-favorite", {
        selected,
        favorite: $("bulkMode").value === "add",
      });
    },
  );
}
