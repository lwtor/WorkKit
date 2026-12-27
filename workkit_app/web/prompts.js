function promptGuide() {
  const examples = [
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
    async () => {
      const field = $("promptText");
      try {
        await navigator.clipboard.writeText(field.value);
        toast("已复制，请在 Codex 中确认后发送");
      } catch {
        field.focus();
        field.select();
        toast("已选中提示语，请手动复制");
      }
    },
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
