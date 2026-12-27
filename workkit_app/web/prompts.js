function promptGuide() {
  const examples = [
    ["项目概览", "介绍一下这个项目", "查看本地技术线索、已有知识和任务决策。"],
    [
      "记录项目知识",
      "记下项目知识：本地数据库使用 SQLite",
      "仅作为示例，请换成实际项目事实。",
    ],
    ["检索项目知识", "查询项目知识库：SQLite", "在当前项目中查找相关记录。"],
    ["创建任务", "新建任务：周报", "在项目目录的 Codex 会话里发送。"],
    ["记录下一步", "下一步：核对数据", "单独发送，关联当前任务。"],
    ["记下约束", "约束：必须支持离线", "在当前任务中记录工作边界。"],
    ["继续任务", "继续上次任务", "如有多个任务，按提示选择编号。"],
    [
      "按日期继续",
      "继续昨天的工作",
      "查找本项目最后更新于昨天的活跃任务。多条匹配时需选择编号。",
    ],
    ["项目偏好", "月报默认先写业务成果", "仅在本机当前项目生效。"],
    ["全局偏好", "全局记住：日报先写风险", "本机不同项目可召回。"],
    ["跳过记忆", "只用本次提供的内容", "本条消息跳过 WorkKit 记忆。"],
  ];
  if (!data.localOnly && data.repo)
    examples.push(
      [
        "共享交接",
        "共享交接 需求评审：已确认范围，下一步核实时间",
        "发送后加入同步队列。不要填写敏感内容。",
      ],
      [
        "共享偏好",
        "共享偏好 月报：月报先写成果和风险",
        "发送后将共享到已配对设备。",
      ],
      [
        "撤销共享",
        "取消共享 需求评审",
        "撤销不会删除其他设备已下载的历史内容。",
      ],
    );
  dialog(
    "提示语示例",
    note("选择一个例子，复制到 Codex 会话中单独发送。复制不会执行操作。") +
      '<label>使用场景<select id="promptKind">' +
      examples
        .map(([name], i) => `<option value="${i}">${E(name)}</option>`)
        .join("") +
      '</select></label><label>消息预览<textarea id="promptText" rows="3" readonly></textarea></label><p id="promptHint"></p>',
    save("复制提示语"),
    () => copyVisible($("promptText"), "已复制，请在 Codex 中确认后发送"),
  );
  const select = $("promptKind");
  select.onchange = () => {
    const [, text, hint] = examples[select.selectedIndex];
    $("promptText").value = text;
    $("promptHint").textContent = hint;
    $("feedback").textContent = "";
  };
  select.onchange();
  select.focus();
}

async function copyVisible(node, message) {
  const value = node.value ?? node.textContent;
  try {
    await navigator.clipboard.writeText(value);
    if (node.isConnected) toast(message);
  } catch {
    if (!node.isConnected) return;
    if (typeof node.select === "function") {
      node.focus();
      node.select();
    } else {
      const range = document.createRange();
      range.selectNodeContents(node);
      const selection = getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
    }
    toast("已选中内容，请手动复制");
  }
}

function skillPrompt(skill) {
  const source = skill.key.split("/")[0];
  const name = skill.key.split("/").at(-1).split("@")[0];
  const valid = /^[a-zA-Z0-9._-]{1,100}$/.test(name);
  const label = valid ? name : "我选择的技能";
  dialog(
    "写提示语 · " + name,
    note(
      (source === "插件缓存"
        ? "这是插件缓存，当前会话可能无法调用。"
        : "请先确认技能来源可信。") +
        "只生成文字，不会执行技能或记录使用次数。",
    ) +
      '<p class="gap">' +
      E(skill.intro || "可先查看详情了解用途。") +
      "</p>" +
      '<label>想完成什么？<textarea id="skillGoal" maxlength="600" rows="3" placeholder="例如：把本周提交记录整理成一页周报"></textarea></label>' +
      '<label>发送前预览<textarea readonly id="skillPreview" rows="5"></textarea></label>',
    save("复制提示语"),
    () => copyVisible($("skillPreview"), "已复制，请在目标会话确认后发送"),
  );
  const goal = $("skillGoal");
  goal.oninput = () => {
    const task = goal.value.trim();
    $("skillPreview").value = task
      ? "请先确认当前会话能否使用「" +
        label +
        "」。如果可用，请用它完成以下任务。如果不可用，请说明缺少什么。\n" +
        task
      : "请检查当前会话能否使用「" +
        label +
        "」，说明它适合解决的问题，并给我一个使用示例。";
    $("feedback").textContent = "";
  };
  goal.oninput();
}
