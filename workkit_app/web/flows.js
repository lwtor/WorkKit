const {
  flowPage,
  findRuns,
  flowInsights,
  openRun,
  earlierEvents,
  flowHandoff,
  startDialog,
  prepareRun,
  submitRun,
  returnToDraft,
} = (() => {
  const flowStates = {
    active: "进行中",
    waiting: "等待",
    completed: "已完成",
    cancelled: "已取消",
  };
  const flowActions = {
    done: "完成这一步",
    wait: "等待",
    fail: "步骤失败",
    resume: "恢复",
    cancel: "取消流程",
  };
  let currentRun;
  function flowEntry(x) {
    const label = x.state === "waiting" ? "warn" : x.current ? "" : "neutral";
    return (
      '<article class="resumeEntry"><div class="resumeBody"><div class="row wrap"><b>' +
      E(x.name) +
      "</b>" +
      pill(flowStates[x.state], label) +
      "</div>" +
      (x.current
        ? '<p class="clamp">当前步骤 · ' + E(x.current) + "</p>"
        : "") +
      (x.last ? '<p class="clamp">最近记录 · ' + E(x.last) + "</p>" : "") +
      '<div class="routeMeter"><progress value="' +
      x.completed +
      '" max="' +
      x.total +
      '"></progress><small>' +
      x.completed +
      " / " +
      x.total +
      " 步</small></div>" +
      "<small>" +
      E(timeLabel(x.updated * 1000)) +
      "</small></div>" +
      btn(x.current ? "处理" : "查看", "flow:" + x.id, "thin", "arrow") +
      "</article>"
    );
  }
  function startDialog(text = "") {
    const choices = data.starters
      .map(
        (x) =>
          '<button class="templateChoice" data-a="builtin:' +
          E(x.key) +
          '"><span><b>' +
          E(x.name) +
          "</b><small>" +
          x.count +
          " 步</small></span>" +
          ic("arrow") +
          "</button>",
      )
      .join("");
    dialog(
      "新建流程",
      "<p>选择清单后先核对步骤和规则。启动只创建本机记录。</p>" +
        (data.skills.length ? btn("组合本机技能", "compose") : "") +
        '<div class="templateGrid">' +
        choices +
        '</div><details class="flowDetails" ' +
        (text ? "open" : "") +
        "><summary>粘贴自己的 JSON 清单</summary>" +
        '<label>清单内容<textarea id="definition" rows="8" placeholder="包含 name 和 steps 的 JSON 对象">' +
        E(text) +
        "</textarea></label>" +
        btn("预览清单", "paste", "thin") +
        "</details>",
      "",
      () => {},
    );
  }
  async function prepareRun(source, key = "") {
    const body = source === "paste" ? $("definition").value : "";
    const x = await api("flow-preview", { source, key, body });
    const steps = x.steps
      .map(
        (s, i) =>
          "<li><span>" +
          (i + 1) +
          "</span><div><p>" +
          E(s.text) +
          "</p>" +
          (s.needs.length
            ? "<small>输入 · " + E(s.needs.join("、")) + "</small>"
            : "") +
          "</div></li>",
      )
      .join("");
    const info =
      '<div class="flowDialog">' +
      pill("启动预览 · " + x.steps.length + " 步") +
      (x.rules
        ? '<div class="stepFocus"><small>必读规则</small><p>' +
          E(x.rules) +
          "</p></div>"
        : "") +
      '<div class="flowDetails"><ol>' +
      steps +
      "</ol></div><p>新运行从第一步开始，不继承任何历史结果。预览十分钟内有效。</p></div>";
    dialog(
      x.name,
      info,
      btn("返回", "backdraft") + btn("确认启动", "ok", "primary"),
      async () => {
        const row = await api("flow-start", { key: x.token });
        await refresh();
        await openRun(row.id);
      },
    );
    draftBack = () => (source === "repeat" ? openRun(key) : startDialog(body));
    $("modal").scrollTop = 0;
  }
  let draftBack;
  async function flowInsights(page = 1) {
    const report = await api("flow-insights", { page });
    const content = report.groups
      .map((x) => {
        const hotspots = x.hotspots
          .map(
            (h) =>
              "<p>步骤 <code>" +
              E(h.step) +
              "</code> · " +
              h.runs +
              " 个运行中等待 " +
              h.events +
              " 次</p>",
          )
          .join("");
        return (
          '<article class="reviewGroup"><div class="between wrap"><strong>' +
          E(x.name) +
          "</strong><small>清单 " +
          E(x.version) +
          "</small></div>" +
          '<div class="routeMeter"><progress value="' +
          x.completed +
          '" max="' +
          x.total +
          '"></progress><small>完成 ' +
          x.completed +
          " / " +
          x.total +
          "</small></div>" +
          "<p>进行中 " +
          x.active +
          " · 等待中 " +
          x.waiting +
          " · 已取消 " +
          x.cancelled +
          "</p>" +
          '<div class="flowNote"><small>累计等待 ' +
          x.waits +
          " 次</small>" +
          hotspots +
          (x.failures
            ? "<p>其中失败 " +
              x.failures +
              " 次，已重试 " +
              x.retries +
              " 次</p>" +
              x.failure_steps
                .map(
                  (f) =>
                    "<p><code>" +
                    E(f.step) +
                    "</code> · 失败 " +
                    f.failures +
                    " 次 · 重试 " +
                    f.retries +
                    " 次</p>",
                )
                .join("")
            : "") +
          "</div></article>"
        );
      })
      .join("");
    const nav =
      (page > 1 ? btn("上一页", "insights:" + (page - 1)) : "") +
      (report.more ? btn("下一页", "insights:" + (page + 1)) : "");
    dialog(
      "流程复盘",
      "<p>按清单内容分组。每次进入等待计一次，含步骤失败。失败后恢复计为重试，不代表最终成功。各列出前三个步骤。完成数的分母包含进行中和已取消的运行。</p>" +
        (content || blank("暂无运行记录")),
      nav,
      () => {},
    );
    $("modal").scrollTop = 0;
  }
  async function findRuns(query = "", state = "", page = 1) {
    const r = await api("flow-search", { query, state, page });
    const states = { "": "全部状态", ...flowStates, failed: "失败待重试" };
    const options = Object.entries(states)
      .map(
        ([k, v]) =>
          '<option value="' +
          k +
          '" ' +
          (k === state ? "selected" : "") +
          ">" +
          v +
          "</option>",
      )
      .join("");
    const rows = r.rows
      .map(
        (x) =>
          '<article class="resumeEntry"><div class="resumeBody"><b>' +
          E(x.name) +
          "</b> " +
          pill(x.failed ? "失败待重试" : flowStates[x.state]) +
          "<p>" +
          E(x.id.slice(0, 12)) +
          " · " +
          x.completed +
          "/" +
          x.total +
          " 步 · " +
          E(timeLabel(x.updated * 1000)) +
          "</p></div>" +
          btn("打开", "flow:" + x.id, "thin") +
          "</article>",
      )
      .join("");
    dialog(
      "查找全部运行",
      field("流程名称或编号前缀", "runSearch", query) +
        '<label>状态<select id="runState">' +
        options +
        "</select></label>" +
        btn("查询", "ok", "primary") +
        "<p>第 " +
        page +
        " 页</p>" +
        (rows || blank("没有匹配的运行")),
      (page > 1 ? btn("上一页", "runpage:" + (page - 1)) : "") +
        (r.more ? btn("下一页", "runpage:" + (page + 1)) : ""),
      (k, n) =>
        k === "runpage"
          ? findRuns(query, state, n)
          : findRuns($("runSearch").value, $("runState").value),
    );
  }
  function flowPage() {
    const group = (label, rows) =>
      panel(
        label + " · " + rows.length,
        rows.map(flowEntry).join("") || blank("暂无流程"),
      );
    const waiting = data.runs.open.filter((x) => x.state === "waiting");
    const active = data.runs.open.filter((x) => x.state === "active");
    const closed = data.runs.closed;
    const visible = (rows) =>
      rows.filter(
        (x) => !filter || filter === "全部" || filter === flowStates[x.state],
      );
    return (
      title(
        "等待中的流程优先显示。未结束和已结束各取最近 15 项。",
        btn("查找全部运行", "findruns") +
          btn("流程复盘", "insights:1") +
          btn("新建流程", "newrun", "primary", "plus"),
      ) +
      templatePanel() +
      '<div class="col"><div class="tabs">' +
      ["全部", ...Object.values(flowStates)]
        .map((v) =>
          btn(
            v,
            "filter:" + v,
            filter === v || (!filter && v === "全部") ? "on" : "",
          ),
        )
        .join("") +
      "</div>" +
      (!filter || filter === "全部"
        ? group("待接续", [...waiting, ...active]) + group("最近结束", closed)
        : group(filter, visible([...waiting, ...active, ...closed]))) +
      "</div>"
    );
  }
  function historyRows(events) {
    return events
      .map(
        (h) =>
          '<div class="flowNote"><small>第 ' +
          h.step +
          " 步 · " +
          flowActions[h.action] +
          " · " +
          E(timeLabel(h.time * 1000)) +
          "</small><p>" +
          E(h.note) +
          "</p></div>",
      )
      .join("");
  }
  async function flowHandoff(action) {
    if (action === "handoffcopy") {
      const field = $("flowCommand");
      try {
        await navigator.clipboard.writeText(field.value);
        toast("已复制，请在目标会话确认后发送");
      } catch {
        field.focus();
        field.select();
        toast("请手动复制已选内容");
      }
      return;
    }
    const target = $("handoffPreview");
    const row = await api("flow-handoff", {
      key: currentRun.id,
      revision: currentRun.revision,
    });
    target.innerHTML =
      note(
        "流程属于本机，不限定项目。请核对以下内容及目标会话。发送后只读取该版本，不推进步骤。",
      ) +
      "<pre>" +
      E(row.context) +
      "</pre>" +
      (row.command
        ? field("交接提示语", "flowCommand", row.command, "input", true) +
          btn("复制交接提示语", "handoffcopy")
        : "");
  }
  async function earlierEvents() {
    const run = currentRun,
      target = $("logRows"),
      button = $("olderEvents");
    const result = await api("flow-history", {
      key: run.id,
      before: run.before,
    });
    if (!target.isConnected || currentRun !== run) return;
    target.insertAdjacentHTML("beforeend", historyRows(result.history));
    run.before = result.before;
    if (!result.before) button.remove();
  }
  async function openRun(id) {
    const x = await api("flow-detail", { key: id });
    currentRun = x;
    const inputs = Object.entries(x.inputs)
      .map(
        ([id, value]) =>
          '<div class="flowNote"><small>来自 ' +
          E(id) +
          "</small><p>" +
          E(value) +
          "</p></div>",
      )
      .join("");
    const steps = x.steps
      .map(
        (s, i) =>
          '<li class="' +
          (i === x.completed && x.current ? "now" : "") +
          '"><span>' +
          (i < x.completed ? "✓" : i + 1) +
          "</span><p>" +
          E(s.text) +
          "</p></li>",
      )
      .join("");
    const history = historyRows(x.history);
    const body =
      '<div class="row wrap">' +
      pill(flowStates[x.state], x.state === "waiting" ? "warn" : "") +
      "<small>已完成 " +
      x.completed +
      " / " +
      x.total +
      " 步 · 版本 " +
      x.revision +
      "</small></div>" +
      (x.rules
        ? '<div class="flowNote"><b>必读规则</b><p>' + E(x.rules) + "</p></div>"
        : "") +
      (x.current
        ? '<div class="stepFocus"><small>第 ' +
          (x.completed + 1) +
          " 步</small><p>" +
          E(x.current) +
          "</p></div>"
        : "") +
      (x.state === "waiting" && x.history.length
        ? note(
            (x.history[0].action === "fail"
              ? "步骤失败，修复后可从本步继续 · "
              : "正在等待 · ") + x.history[0].note,
          )
        : "") +
      inputs +
      '<details class="flowDetails"><summary>流程步骤</summary><ol>' +
      steps +
      "</ol></details>" +
      (history
        ? '<details class="flowDetails"><summary>操作记录 · 共 ' +
          x.revision +
          " 条</summary>" +
          '<div id="logRows">' +
          history +
          "</div>" +
          (x.before
            ? '<div id="olderEvents">' +
              btn("加载更早记录", "earlier", "thin") +
              "</div>"
            : "") +
          "</details>"
        : "") +
      (x.current
        ? '<label>结果或原因<textarea id="runNote" maxlength="2000" rows="3" placeholder="填写这一步的结果，或说明为何需要等待"></textarea></label><small>仅保存在本机，请勿填写敏感信息。</small>'
        : "") +
      (x.current
        ? btn("预览会话交接", "handoffpreview", "thin") +
          '<div id="handoffPreview" role="status"></div>'
        : "") +
      '<details class="flowDetails"><summary>查看命令</summary><code>kit.py flow show ' +
      E(x.id) +
      "</code></details>";
    const actions = x.current
      ? btn("取消流程", "run:cancel", "danger") +
        (x.state === "waiting"
          ? btn(
              x.history[0]?.action === "fail" ? "从本步重试" : "恢复",
              "run:resume",
              "primary",
            )
          : btn("标记失败", "run:fail") +
            btn("等待", "run:wait") +
            btn("完成这一步", "run:done", "primary"))
      : "";
    dialog(
      x.name,
      '<div class="flowDialog">' + body + "</div>",
      btn("复用清单", "repeat:" + x.id, "link") + actions,
      () => {},
    );
    $("modal").scrollTop = 0;
    if ($("runNote")) {
      const meter = document.createElement("small");
      meter.id = "noteCount";
      $("runNote").after(meter);
      $("runNote").oninput = () =>
        (meter.textContent = $("runNote").value.length + " / 2000");
      $("runNote").oninput();
    }
  }
  async function submitRun(action) {
    const x = currentRun,
      body = $("runNote").value.trim();
    if (!body) throw Error("请先填写结果或原因");
    const confirmed =
      action === "cancel" &&
      (await askConfirmation(
        "确认取消整个流程？此运行无法恢复，历史记录将保留。",
      ));
    if (action === "cancel" && !confirmed) return;
    const result = await api("flow-action", {
      key: x.id,
      revision: x.revision,
      action,
      body,
      confirmed,
    });
    await refresh();
    await openRun(result.id);
    toast("流程已更新");
  }
  const returnToDraft = () => draftBack();

  return {
    flowPage,
    findRuns,
    flowInsights,
    openRun,
    earlierEvents,
    flowHandoff,
    startDialog,
    prepareRun,
    submitRun,
    returnToDraft,
  };
})();

function composeSkills() {
  const selected = [];
  const options = data.skills
    .map((s, i) => `<option value="${i}">${E(s.key)}</option>`)
    .join("");
  dialog(
    "组合本机技能",
    note(
      "按添加顺序创建手动步骤，每步接收前一步的结果。仅记录技能名称，不执行脚本。插件缓存不代表已启用。",
    ) +
      field("流程名称", "composeName", "技能组合") +
      '<label>技能<select id="skillSelect">' +
      options +
      "</select></label>" +
      btn("添加步骤", "addstep") +
      '<ol id="selectedSkills"></ol>',
    save("生成可编辑清单"),
    (k, n) => {
      if (k === "addstep") {
        if (selected.length >= 100) throw Error("最多 100 步");
        selected.push(data.skills[Number($("skillSelect").value)].key);
      } else if (k === "removestep") selected.splice(Number(n), 1);
      else {
        const name = $("composeName").value.trim();
        if (!name || name.length > 100 || !selected.length)
          throw Error("请填写 1 至 100 字的名称并添加步骤");
        const steps = selected.map((key, i) => ({
          id: "skill-" + (i + 1),
          text: "使用 " + key + " 完成本步并记录结果",
          needs: i ? ["skill-" + i] : [],
        }));
        return startDialog(JSON.stringify({ name, steps }, null, 2));
      }
      $("selectedSkills").innerHTML = selected
        .map(
          (key, i) =>
            "<li>" +
            E(key) +
            " " +
            btn("移除", "removestep:" + i, "thin") +
            "</li>",
        )
        .join("");
    },
  );
}
