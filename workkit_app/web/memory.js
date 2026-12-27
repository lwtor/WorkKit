const {
  memRow,
  memoryResults,
  lessonDialog,
  promoteLesson,
  reviewDialog,
  applyReview,
  reviewPage,
  memoryAt,
} = (() => {
  function memRow(m, i) {
    const alias = data.projects.filter((p) => p.scope.startsWith(m.scope));
    const scope = alias.length === 1 ? alias[0].name : m.scope;
    return listrow(
      "brain",
      m.kind === "pref" ? (m.muted ? "偏好 · 已暂停" : "偏好") : m.kind,
      "#" + m.id + " · " + scope + "　" + m.body,
      (m.sources?.length
        ? pill("来自 " + m.sources.length + " 条记录", "neutral")
        : "") + btn("查看", "mem:" + i, "thin"),
    );
  }
  let memRows = [],
    searchId = 0,
    searchTimer;
  let reviewData;
  async function lessonDialog(page = 1) {
    const result = await api("lessons", { page });
    reviewData = result;
    const list = result.groups
      .map((row, i) => {
        const sources = row.sources
          .map(
            (r) =>
              "<li>任务 " +
              E(r.task) +
              " · " +
              E(r.kind) +
              " #" +
              r.id +
              "</li>",
          )
          .join("");
        return (
          '<article class="reviewGroup"><div class="between wrap">' +
          pill(row.project) +
          "<small>" +
          row.count +
          " 个任务</small></div>" +
          '<div class="flowNote"><p>' +
          E(row.body) +
          "</p></div>" +
          '<details class="flowDetails"><summary>核对来源 · ' +
          row.sources.length +
          " 条</summary><ul>" +
          sources +
          "</ul></details>" +
          btn("设为项目偏好", "promote:" + i, "thin gap") +
          "</article>"
        );
      })
      .join("");
    const nav =
      (page > 1 ? btn("上一页", "lessonpage:" + (page - 1)) : "") +
      (result.more ? btn("下一页", "lessonpage:" + (page + 1)) : "");
    dialog(
      "项目经验",
      "<p>同一项目至少两个任务中重复的约束或决策。确认后在本机作为项目偏好召回，原记录保留。</p>" +
        list +
        (list ? "" : blank("目前没有符合条件的经验")),
      btn("返回整理", "reviews:candidates") + nav,
      () => {},
    );
    $("modal").scrollTop = 0;
  }
  async function promoteLesson(index) {
    const item = reviewData.groups[index];
    if (
      !(await askConfirmation(
        "将这条经验设为「" + item.project + "」项目的本机偏好？",
      ))
    )
      return;
    const saved = await api("promote", {
      page: reviewData.page,
      key: item.token,
    });
    await refresh();
    await lessonDialog(reviewData.page);
    toast("已保存为项目偏好 #" + saved.id);
  }
  async function reviewDialog(mode = "candidates", page = 1) {
    const result = await api("review-page", { mode, page });
    reviewData = result;
    const isFold = mode === "folded";
    const rows = result.groups
      .map((x, i) => {
        const heading =
          '<div class="between wrap">' +
          pill(x.scope, "neutral") +
          "<small>" +
          (isFold ? "折叠 " + x.hidden + " 条" : "相似 " + x.count + " 条") +
          "</small></div>";
        const notes = x.records
          .map(
            (r) =>
              '<div class="flowNote"><small>#' +
              r.id +
              (r.id === x.keep ? " · 保留" : "") +
              "</small><p>" +
              E(r.body) +
              "</p></div>",
          )
          .join("");
        return (
          '<article class="reviewGroup">' +
          heading +
          (x.token
            ? notes +
              btn(
                isFold ? "恢复召回" : "保留最新一条",
                "reviewitem:" + i,
                "thin",
              )
            : note("此组内容较多，请通过 CLI 完整审阅。")) +
          "</article>"
        );
      })
      .join("");
    const tabs =
      btn("待审阅", "reviews:candidates", !isFold ? "on" : "") +
      btn("已折叠", "reviews:folded", isFold ? "on" : "");
    const nav =
      btn("项目经验", "lessonpage:1", "link") +
      (page > 1 ? btn("上一页", "reviewpage:" + (page - 1)) : "") +
      (result.more ? btn("下一页", "reviewpage:" + (page + 1)) : "");
    dialog(
      "整理偏好",
      '<div class="between"><div class="tabs">' +
        tabs +
        "</div><small>第 " +
        page +
        " 页</small></div>" +
        '<p class="gap">仅比较同一范围内空白不同的偏好。折叠影响召回，原始记录可在记忆中心查看。</p>' +
        (rows || blank(isFold ? "暂无已折叠的偏好" : "没有待整理的重复偏好")),
      nav,
      () => {},
    );
    $("modal").scrollTop = 0;
  }
  async function applyReview(i) {
    const result = reviewData,
      group = result.groups[i],
      undo = result.mode === "folded";
    if (
      !(await askConfirmation(
        undo
          ? "恢复这一组偏好的召回？"
          : "仅保留 #" + group.keep + " 参与召回？原文不会删除。",
      ))
    )
      return;
    await api("review-change", {
      operation: undo ? "undo" : "fold",
      key: group.token,
      page: result.page,
    });
    await refresh();
    await reviewDialog(result.mode, result.page);
    toast(undo ? "已恢复召回" : "已折叠重复偏好");
  }
  function memoryResults() {
    const id = ++searchId,
      box = $("results");
    clearTimeout(searchTimer);
    box.textContent = "正在查找…";
    searchTimer = setTimeout(async () => {
      try {
        const result =
          filter === "跨设备"
            ? { rows: [], total: 0, page: 1 }
            : await api("search", {
                query: q,
                category: filter,
                page: memPage,
                scope:
                  data.projects.find((p) => p.name === memScope)?.scope ||
                  memScope,
              });
        if (id !== searchId || box !== $("results")) return;
        memRows = result.rows;
        memPage = result.page;
        const rows = memRows.map(memRow);
        if (
          !memScope &&
          (!filter || filter === "全部" || filter === "跨设备") &&
          memPage === 1
        ) {
          data.shares.forEach((x, i) => {
            if (
              (x.name + JSON.stringify(x.versions))
                .toLowerCase()
                .includes(q.toLowerCase())
            )
              rows.push(
                listrow(
                  "sync",
                  x.name,
                  x.versions.map((v) => v.body || "撤销").join(" / "),
                  pill(
                    x.versions.length > 1 ? "冲突" : "跨设备",
                    x.versions.length > 1 ? "warn" : "",
                  ) + btn("查看", "share:" + i, "thin"),
                  "blue",
                ),
              );
          });
        }
        const nav =
          (memPage > 1 ? btn("上一页", "mp:" + (memPage - 1)) : "") +
          (result.more ? btn("下一页", "mp:" + (memPage + 1)) : "");
        box.innerHTML =
          '<div class="between wrap"><small>本机 ' +
          result.total +
          " 条 · 第 " +
          memPage +
          " 页 · 本页共享 " +
          (rows.length - memRows.length) +
          " 条</small><div>" +
          nav +
          "</div></div>" +
          rows.join("") +
          (rows.length
            ? ""
            : q || memScope || filter
              ? blank("没有匹配的记录") + btn("清除筛选", "clear")
              : blank("添加一条常用偏好，以便下次会话召回。") +
                btn("新增记忆", "newmem"));
      } catch (e) {
        if (id === searchId) box.textContent = e.message;
      }
    }, 120);
  }

  const reviewPage = (page) => reviewDialog(reviewData.mode, page);
  const memoryAt = (index) => memRows[index];

  return {
    memRow,
    memoryResults,
    lessonDialog,
    promoteLesson,
    reviewDialog,
    applyReview,
    reviewPage,
    memoryAt,
  };
})();

function recallDialog() {
  return dialog(
    "召回预览",
    "<p>仅估算本机偏好，不保存查询。实际会话还会考虑任务和已有上下文。</p>" +
      field("输入非敏感关键词", "recallQuery", "") +
      '<label>范围<select id="recallScope"><option value="global">全局</option>' +
      data.projects
        .map(
          (p) => `<option value="${E(p.scope)}">${E(p.name)} + 全局</option>`,
        )
        .join("") +
      '</select></label><label>预算<select id="recallMode"><option value="light">精简</option><option selected value="balanced">均衡</option><option value="deep">深入</option></select></label><div id="previewResult" role="status"></div>',
    save("预览"),
    async () => {
      const out = $("previewResult");
      out.textContent = "";
      const r = await api("explain", {
        query: $("recallQuery").value,
        scope: $("recallScope").value,
        mode: $("recallMode").value,
      });
      out.innerText = [
        `预计使用 ${r.used_bytes} / ${r.budget_bytes} 字节`,
        ...(r.candidates.length
          ? r.candidates.map((c) =>
              [
                "#" + c.id,
                c.scope === "global" ? "全局" : "项目",
                c.included
                  ? "纳入"
                  : c.duplicate_of
                    ? "重复于 #" + c.duplicate_of
                    : "超出预算",
                c.matched.join("、") || "近期偏好",
                c.sources.length ? "来源 #" + c.sources.join("、#") : "",
              ]
                .filter(Boolean)
                .join(" · "),
            )
          : ["没有匹配的偏好"]),
      ].join("\n");
    },
  );
}
