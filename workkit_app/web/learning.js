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
    review: "待复核",
    failed: "未完成",
    accepted: "已采纳",
    dismissed: "已忽略",
  };
  const runs = x.runs
    .map(
      (r) =>
        `<article class="pkCard"><div class="between wrap"><b>${E(r.model)} · ${r.batch} 份</b>${pill(r.status)}</div><p>${E(timeLabel(r.created * 1000))}　输入 ${N(r.inputs)}（含缓存 ${N(r.cached)}）　输出 ${N(r.outputs)}　合计 ${N(r.inputs + r.outputs)}</p></article>`,
    )
    .join("");
  const jobs = x.jobs
    .map(
      (j) =>
        `<article class="pkCard"><div class="between wrap"><strong>${E(j.result.project || j.name || "待识别")} · ${E(j.result.category || j.key.slice(0, 7))}</strong>${pill(state[j.state])}</div><p>${E(j.result.summary || "等待整理")}</p><small>${E(timeLabel(j.at * 1000))} · 主会话 ${E(j.key.slice(0, 7))} · ${j.children} 个子会话 · Hindsight ${j.peer}</small><div class="row wrap">${btn(j.state === "review" ? "查看并复核" : "查看依据", "learnDetail:" + j.id, "thin")}${j.state === "failed" ? btn("重新排队", "learnRetry:" + j.id, "link") : ""}${["pending", "review", "failed"].includes(j.state) ? btn("忽略", "learnDismiss:" + j.id, "link") : ""}</div></article>`,
    )
    .join("");
  return (
    title(
      "从工作会话提炼项目、知识和偏好。复核后才写入。",
      btn("设置模型与预算", "learnConfig", "link") +
        btn("刷新", "learnRefresh"),
    ) +
    panel(
      "今日整理 · " + N(x.spent) + " / " + N(c.budget) + " Token",
      note(
        (c.model || "Codex 默认") +
          " · " +
          (c.enabled ? "自动整理已开启" : "仅手动") +
          " · " +
          (x.busy ? "处理中，请稍后刷新" : x.last || "就绪"),
      ) +
        note(
          "先在本地筛选，再提交最多 10 份摘要片段。独立 Codex 调用含启动开销，预检不保证实际用量不超预算。",
        ) +
        btn("本地筛选历史", "learnScan") +
        btn("整理待处理项", "learnRun", "primary"),
    ) +
    panel("整理记录 · " + x.jobs.length, jobs || blank("暂无记录")) +
    panel("调用用量", runs || blank("没有模型调用"))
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
        `<label>总结模型<select id="learnModel">${options}</select></label><label>每日 Token 预检预算<input id="learnBudget" type="number" min="0" max="300000" value="${c.budget}"></label><label><input id="learnEnabled" type="checkbox" ${c.enabled ? "checked" : ""}> 空闲 30 分钟或累计 15 轮后自动整理</label>` +
        note(
          "自动模式需要后台任务。只允许下列项目向 Codex 发送筛选片段，首次启用可包含历史。默认全部关闭。",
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
    items = await send("evidence", { id }),
    can = j.state === "review";
  const evidence = items
    .map(
      ([ref, kind, body]) =>
        `<p>${ref === r.source ? "✓ " : ""}${E(kind)} · ${E(body)}</p>`,
    )
    .join("");
  const target = can
    ? `<label>归入项目<select id="learnScope"><option value="">请选择</option>${data.projects.map((p) => `<option value="${E(p.scope)}" ${p.scope === j.scope && j.name ? "selected" : ""}>${E(p.name)}</option>`).join("")}<option value="new">新建独立项目</option></select></label>` +
      field("仅新建时使用的项目名称", "learnLabel", r.project || "")
    : "";
  const form = Object.entries(learnFields)
    .filter(([key]) => r[key])
    .map(([key, label]) =>
      can
        ? `<label><input type="checkbox" class="learnPick" value="${key}"> 采纳${label}<input id="lf${key}" maxlength="150" value="${E(r[key])}"></label>`
        : note(label + " · " + r[key]),
    )
    .join("");
  return dialog(
    "复核会话 · " + j.key.slice(0, 7),
    note(
      "AI 归纳可能有误。选择项目会保存本地关联，仅勾选的字段会写入。已有手动简介不被覆盖。",
    ) +
      target +
      form +
      "<details><summary>筛选依据 · ✓ 标记主要来源</summary>" +
      evidence +
      "</details>",
    can ? btn("确认归属和所选内容", "learnSave", "primary") : "",
    async () => {
      const fields = {};
      for (const el of document.querySelectorAll(".learnPick:checked"))
        fields[el.value] = $("lf" + el.value).value;
      await send("review", {
        id,
        choice: "accept",
        fields,
        scope: $("learnScope").value,
        label: $("learnLabel").value,
      });
      $("modal").close();
      await refresh();
    },
  );
}
