const learnFields = {
  category: "分类",
  summary: "项目进展",
  knowledge: "知识",
  preference: "项目偏好",
  next: "待办",
  related: "关联仓库",
};
function learningView() {
  const x = data.learning,
    c = x.config;
  const state = {
    pending: "待处理",
    running: "整理中",
    review: "自动归档中",
    failed: "未完成",
    accepted: "已归入项目",
    local: "仅保存会话摘要",
    dismissed: "已忽略",
  };
  const runs = x.runs
    .map(
      (r) =>
        `<article class="pkCard"><div class="between wrap"><b>${E(r.model)} · ${r.batch} 份</b>${pill(r.status)}</div><p>${E(timeLabel(r.created * 1000))}　输入 ${N(r.inputs)}（含缓存 ${N(r.cached)}）　输出 ${N(r.outputs)}　合计 ${N(r.inputs + r.outputs)}</p></article>`,
    )
    .join("");
  function disposition(j) {
    if (j.state !== "local") return "";
    if (!j.name) return "当前会话尚未绑定正式项目。";
    if (!j.result.project) return "模型未确认项目名称，未写入长期知识。";
    if (j.result.project.toLowerCase() !== j.name.toLowerCase())
      return "模型识别的项目与当前归属不一致。";
    return "未通过自动合入校验，摘要仅保留在本机。";
  }
  const jobs = x.jobs
    .map(
      (j) =>
        `<article class="pkCard"><div class="between wrap"><strong>${E(j.name || j.result.project || "待识别")} · ${E(j.result.category || j.key.slice(0, 7))}</strong>${pill(state[j.state])}</div><p>${E(j.result.summary || "等待整理")}</p>${j.state === "local" ? "<p><small>" + E(disposition(j)) + "</small></p>" : ""}${j.retry && j.state === "failed" ? "<small>" + (j.retry[1] ? "授权且预算充足时重试 · " + E(timeLabel(j.retry[1] * 1000)) : "自动重试已达上限") + "</small>" : ""}<small>${E(timeLabel(j.at * 1000))} · 主会话 ${E(j.key.slice(0, 7))} · ${j.children} 个子会话 · Hindsight ${j.peer}</small><div class="row wrap">${btn("查看依据", "learnDetail:" + j.id, "thin")}${j.state === "failed" ? btn("重新排队", "learnRetry:" + j.id, "link") : ""}${["pending", "failed"].includes(j.state) ? btn("忽略", "learnDismiss:" + j.id, "link") : ""}</div></article>`,
    )
    .join("");
  return (
    title(
      "从工作会话提炼项目、知识和偏好。归属明确时自动合入，未确认归属时仅保留本地摘要。",
      btn("设置模型与预算", "learnConfig", "link") +
        btn("刷新", "learnRefresh"),
    ) +
    panel(
      "今日整理 · " + N(x.spent) + " / " + N(c.budget) + " Token",
      note(
        (c.model || "Codex 默认") +
          " · " +
          (c.enabled ? "后台模型已开启" : "独立模型调用关闭") +
          " · " +
          (x.busy ? "处理中，请稍后刷新" : x.last || "就绪"),
      ) +
        note(
          "先在本地筛选，再提交最多 10 份摘要片段。独立 Codex 调用含启动开销，预检不保证实际用量不超预算。",
        ) +
        btn("本地筛选历史", "learnScan") +
        btn("整理待处理项", "learnRun", "primary"),
    ) +
    '<details class="fold"><summary>整理记录 · ' +
    x.jobs.length +
    "</summary>" +
    (jobs || blank("暂无记录")) +
    "</details>" +
    '<details class="fold"><summary>调用用量</summary>' +
    (runs || blank("没有模型调用")) +
    "</details>"
  );
}
async function learningAction(k, id) {
  const x = data.learning,
    c = x.config;
  const send = (command, opts = {}) => api("learning", { command, ...opts });
  if (k === "learnSave") return dialogFn();
  if (k === "learnRefresh") return refresh();
  if (k === "learnConfig") {
    const options = [
      "",
      ...new Set([...x.models, ...(c.model ? [c.model] : [])]),
    ]
      .map(
        (m) =>
          `<option value="${E(m)}" ${m === c.model ? "selected" : ""}>${E(m || "Codex CLI 默认")}</option>`,
      )
      .join("");
    return dialog(
      "整理设置",
      note(
        "仅使用本机 Codex 授权。这里只影响整理，不修改日常对话。列表来自本机缓存，不保证账号权限或价格。失败不自动切换。",
      ) +
        `<label>总结模型<select id="learnModel">${options}</select></label><label>每日 Token 预检预算<input id="learnBudget" type="number" min="0" max="300000" value="${c.budget}"></label><label><input id="learnEnabled" type="checkbox" ${c.enabled ? "checked" : ""}> 空闲 30 分钟或累计 15 轮后自动整理</label><label><input type="checkbox" id="learnPortraits" ${c.portraits ? "checked" : ""}> 后台自动生成项目概览（向 Codex 提供所选项目的文件名、符号、部分注释及界面文字，每项目每天最多一次，共用预算）</label><label><input id="learnBootstrap" type="checkbox" ${c.bootstrap ? "checked" : ""}> 同时允许首次建库（需勾选下方自动更新，从本轮涉及的已提交源码片段逐步生成主题）</label><label><input id="learnChapters" type="checkbox" ${c.chapters ? "checked" : ""}> 对话结束后独立调用 Codex 更新受影响的业务说明（所选项目的旧说明、索引、已提交代码片段与差异，按版本及待生成主题去重，共用每日预算）</label><label><input id="learnTrace" type="checkbox" ${c.trace ? "checked" : ""}> 需求追踪 · 有新增归档时向 Codex 提交所选项目的历史用户片段、源码索引摘要与用例名。每项目至少间隔一小时，共用预算。</label>` +
        note(
          "会话内提炼无需独立调用。后台批量总结需要后台任务。只允许下列项目向 Codex 发送筛选片段，首次启用可包含历史。默认全部关闭。",
        ) +
        data.projects
          .map(
            (p) =>
              `<label><input class="learnAllow" type="checkbox" value="${E(p.scope)}" ${c.allow.includes(p.scope) ? "checked" : ""}>${E(p.name)}</label>`,
          )
          .join(""),
      btn("保存设置", "learnSave", "primary"),
      async () => {
        await send("config", {
          model: $("learnModel").value,
          budget: Number($("learnBudget").value),
          enabled: $("learnEnabled").checked,
          bootstrap: $("learnBootstrap").checked,
          chapters: $("learnChapters").checked,
          portraits: $("learnPortraits").checked,
          trace: $("learnTrace").checked,
          allow: Array.from(
            document.querySelectorAll(".learnAllow:checked"),
            (e) => e.value,
          ),
        });
        $("modal").close();
        await refresh();
      },
    );
  }
  if (k === "learnRun" || k === "learnScan") {
    if (
      !(await askConfirmation(
        k === "learnRun"
          ? "将待处理记录中最多 10 份筛选片段交给当前 Codex 模型，可能包含多个项目。确认你有权提交这些内容？"
          : "将最近 100 个主会话的新增内容筛选到本地队列。此操作不调用模型。",
      ))
    )
      return;
    await send(k === "learnRun" ? "run" : "scan");
    setTimeout(() => refresh().catch(err), 800);
    return;
  }
  if (k === "learnDismiss" || k === "learnRetry") {
    await send("review", {
      id,
      choice: k === "learnRetry" ? "retry" : "dismiss",
    });
    return refresh();
  }
  const j = x.jobs.find((v) => v.id === id);
  if (!j) return;
  const r = j.result,
    items = await send("evidence", { id });
  const evidence = items
    .map(
      ([ref, kind, body]) =>
        `<p>${ref === r.source ? "✓ " : ""}${E(kind)} · ${E(body)}</p>`,
    )
    .join("");
  const form = Object.entries(learnFields)
    .filter(([key]) => r[key])
    .map(([key, label]) => note(label + " · " + r[key]))
    .join("");
  return dialog(
    "整理详情 · " + j.key.slice(0, 7),
    note("以下为模型输出。推测的偏好和下一步不会自动写入。") +
      form +
      "<details><summary>筛选依据 · ✓ 标记主要来源</summary>" +
      evidence +
      "</details>",
    "",
    () => {},
  );
}
