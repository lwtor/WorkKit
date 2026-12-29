function tokens() {
  const { a, sum, total, ratio } = totals(),
    s = data.stats;
  return (
    title(
      "按本机时间汇总最近 " + days + " 天的 Codex 会话日志，含今天",
      btn("重新统计", "recount", "", "sync"),
    ) +
    '<div class="col"><div class="cards">' +
    card("chart", "输入与输出合计", short(total), N(total) + " Token") +
    card(
      "up",
      "总输入",
      short(sum("input")),
      N(sum("input") - sum("cached")) + " 未缓存",
      "blue",
    ) +
    card(
      "flow",
      "总输出",
      short(sum("output")),
      N(sum("reason")) + " 推理 Token",
      "purple",
    ) +
    card(
      "clock",
      "缓存命中率",
      ratio,
      N(sum("calls")) + " 次模型调用",
      "sand",
    ) +
    "</div>" +
    chart() +
    '<details class="fold"><summary>统计口径与注入开销</summary>' +
    panel(
      "记忆注入开销",
      kv(
        "WorkKit",
        s.exactEncoder ? N(sum("wk")) + " Token" : N(sum("wkBytes")) + " 字节",
      ) +
        kv(
          "Hindsight",
          s.exactEncoder
            ? N(sum("hs")) + " Token"
            : N(sum("hsBytes")) + " 字节",
        ) +
        kv("已读日志文件", s.files || 0) +
        kv("读取失败", s.errors || 0) +
        kv("跳过的异常记录", s.invalid || 0) +
        kv("统计时间", date(s.updated)) +
        '<p class="gap">' +
        (s.exactEncoder
          ? "按 o200k_base 估算可识别的注入正文。"
          : "未安装分词器，仅显示插件正文字节。") +
        "不含后端模型用量。</p>",
    ) +
    note(
      "输入已包含缓存，输出已包含推理。插件正文是请求的一部分，不要重复相加。按会话累计量变化过滤重复快照，不等于账单。",
    ) +
    "</details>" +
    projectUsage(a, total) +
    '<details class="fold"><summary>每日明细</summary>' +
    panel(
      "每日明细",
      '<div style="overflow:auto"><table style="width:100%;text-align:right;white-space:nowrap;border-spacing:12px"><thead><tr><th>日期</th><th>模型调用</th><th>输入</th><th>缓存输入</th><th>输出</th><th>合计</th></tr></thead><tbody>' +
        a
          .reverse()
          .map(
            (x) =>
              "<tr><td>" +
              x.day +
              "</td><td>" +
              N(x.calls) +
              "</td><td>" +
              N(x.input) +
              "</td><td>" +
              N(x.cached) +
              "</td><td>" +
              N(x.output) +
              "</td><td>" +
              N((x.input || 0) + (x.output || 0)) +
              "</td></tr>",
          )
          .join("") +
        "</tbody></table></div>",
    ) +
    "</details></div>"
  );
}
function hooksReady() {
  return (
    ["SessionStart", "UserPromptSubmit", "Stop"].every(
      (k) => data.hooks[k] === 1,
    ) && data.turns > 0
  );
}
function hookReceipt() {
  return note(
    data.turns
      ? "本机曾收到 " +
          N(data.turns) +
          " 次提示请求。历史记录不能证明当前仍已接通。"
      : "还未收到提示请求。请在 Codex 的 /hooks 中核对信任，再开启新会话发送普通消息，回到这里刷新。未接通时，可在任务详情复制工作摘要。",
  );
}
function localSettings() {
  const d = data;
  const hooks = Object.entries(d.hooks)
    .map(([k, v]) => kv(k, v === 1 ? "已配置" : v + " 条"))
    .join("");
  const budgets = ["light", "balanced", "deep"]
    .map((mode, i) =>
      btn(
        ["轻量 · 1,000", "均衡 · 3,000", "深度 · 8,000"][i] + " 字节",
        "mode:" + mode,
        d.mode === mode ? "primary" : "",
      ),
    )
    .join("");
  return (
    title("当前工作台仅使用本机数据。", btn("备份预检", "backupplan")) +
    '<div class="col">' +
    panel("Codex 接入", hooks + hookReceipt()) +
    panel(
      "记忆策略",
      kv("累计请求", N(d.turns)) +
        kv("注入正文", N(d.used) + " 字节") +
        '<div class="row wrap gap">' +
        budgets +
        '</div><p class="gap">从下一轮请求开始生效。</p>',
    ) +
    panel(
      "本机工具",
      kv("当前版本", "v" + d.ver) +
        kv("第三方编码器", "未加载") +
        '<p class="gap">当前工作台不会发起同步、设备登记或远程更新。需要配对时请参考仓库内的 BOOTSTRAP.md。</p>',
    ) +
    "</div>"
  );
}
function devices() {
  if (data.localOnly) return localSettings();
  let d = data;
  return (
    title("管理本机接入和自愿登记的设备", btn("备份预检", "backupplan")) +
    '<div class="col"><div class="split halves">' +
    panel(
      "当前设备",
      listrow(
        "pc",
        d.alias,
        d.system + " · WorkKit " + d.ver,
        btn("改名", "rename", "thin"),
      ) +
        kv("设备登记", d.register ? "开启" : "未开启") +
        '<p class="gap">开启后，别名、操作系统和约 6 小时精度的活跃时间随私库同步。关闭后下次同步撤销登记。</p>' +
        btn(d.register ? "关闭登记" : "开启登记", "register", "gap"),
    ) +
    panel(
      "Codex 钩子",
      Object.entries(d.hooks)
        .map(([k, v]) => kv(k, v == 1 ? "已配置" : v + " 条"))
        .join("") + hookReceipt(),
    ) +
    "</div>" +
    panel(
      "其他已登记设备",
      d.devices
        .map((x) =>
          listrow("pc", x.alias, x.os + " · 记录时间 " + date(x.time)),
        )
        .join("") || blank("尚无其他设备登记。未登记的电脑也可以正常同步。"),
    ) +
    panel(
      "记忆策略",
      kv("累计钩子请求", N(d.turns)) +
        kv("累计注入正文", N(d.used) + " 字节") +
        kv("抑制重复内容", N(d.skipped) + " 条") +
        '<div class="row wrap gap">' +
        ["light", "balanced", "deep"]
          .map((x, i) =>
            btn(
              ["轻量 · 1,000", "均衡 · 3,000", "深度 · 8,000"][i] + " 字节",
              "mode:" + x,
              d.mode === x ? "primary" : "",
            ),
          )
          .join("") +
        '</div><p class="gap">限制 WorkKit 每轮注入的正文。修改后从下一轮开始生效。</p>',
    ) +
    "</div>"
  );
}
function healthPanel(h) {
  if (!h) return panel("本机巡检", blank("后台任务运行后显示最近一次巡检结果"));
  const labels = {
    runtime_files_missing: "运行文件缺失",
    database_integrity: "数据库异常",
    database_unreadable: "无法读取数据",
    last_sync_failed: "最近同步失败",
    last_update_failed: "版本检查失败",
    paused_with_pending: "暂停期间有积压",
    archive_above_80_percent: "事件包达到容量的 80%",
    archive_over_limit: "事件包超限",
    library_conflicts: "能力副本存在冲突",
  };
  return panel(
    "本机巡检",
    kv("快照时间", new Date(h.checked * 1000).toLocaleString()) +
      kv(
        "本地事件包",
        h.local_archive_bytes == null
          ? "未测得"
          : N(h.local_archive_bytes) + " / 950,000 字节",
      ) +
      kv(
        "巡检结果",
        h.issues.map((x) => labels[x] || "未知提示").join("、") || "未发现异常",
      ) +
      "<p>后台每小时检查一次，快照不代表实时连接状态。</p>",
  );
}
function syncPage() {
  let d = data;
  return (
    title(
      "仅同步主动共享的条目和能力副本",
      btn(d.paused ? "恢复自动同步" : "暂停自动同步", "toggle"),
    ) +
    '<div class="col"><div class="split halves">' +
    syncPanel() +
    panel(
      "同步范围",
      kv("自动同步策略", d.paused ? "已暂停" : "每 2 分钟尝试") +
        kv("上次错误类型", d.error || "无") +
        kv("共享记录", d.shares.length + " 项") +
        kv("共享能力", d.assets.length + " 项") +
        kv("已登记的其他设备", d.devices.length) +
        '<p class="gap">任务依赖本机登录及网络。仅本机记忆不会上传。暂停不影响手动同步和版本检查。</p>',
    ) +
    "</div>" +
    '<details class="fold"><summary>本机巡检</summary>' +
    healthPanel(d.health) +
    "</details>" +
    panel(
      "待处理与冲突",
      d.assets
        .map((x, i) =>
          x.state != "已同步"
            ? listrow("cube", x.key, x.state, btn("处理", "asset:" + i))
            : "",
        )
        .join("") +
        d.shares
          .map((x, i) =>
            x.versions.length > 1
              ? listrow("sync", x.name, "多个版本", btn("解决", "share:" + i))
              : "",
          )
          .join("") || blank("没有待处理的能力或共享冲突"),
    ) +
    "</div>"
  );
}
function updates() {
  let d = data;
  return (
    title("只自动安装同一小版本内、签名验证通过的兼容补丁") +
    '<div class="col"><div class="split halves">' +
    panel(
      "安装版本",
      '<div class="big">WorkKit v' +
        E(d.ver) +
        "</div>" +
        kv("最近检查", date(d.checked)) +
        kv("更新错误", d.updateError || "无") +
        btn("检查并安装兼容更新", "update", "primary gap", "sync"),
    ) +
    panel(
      "自动升级",
      kv("当前策略", d.updates ? "每天检查" : "未启用") +
        kv("可回滚备份", d.rollback ? "有" : "暂无") +
        '<div class="row wrap gap">' +
        btn(
          d.updates ? "暂停自动升级" : "恢复自动升级",
          d.updates ? "pause" : "resume",
        ) +
        (d.rollback ? btn("回滚并暂停", "rollback", "danger") : "") +
        "</div>",
    ) +
    "</div>" +
    note(
      "更新只针对安装副本。升级或回滚后需重启管理页面服务，才能加载新版本。大版本和依赖变化需手动执行 install.py refresh。",
    ) +
    "</div>"
  );
}

async function backupPlan() {
  const plan = await api("backup-plan");
  const names = {
    "state.sqlite": "记忆、流程和工作区设置",
    "deployments.sqlite": "单文件技能部署",
    "packages.sqlite": "完整技能包、版本与部署",
  };
  dialog(
    "备份预检",
    note(
      "仅读取文件大小，尚未创建备份。备份为明文，可能含旧正文、技能文件和设备配置。",
    ) +
      plan.files
        .map(
          (f) =>
            '<article class="noteEntry"><b>' +
            E(f.name) +
            "</b><p>" +
            E(names[f.name]) +
            " · " +
            N(f.bytes + f.wal) +
            " 字节</p></article>",
        )
        .join("") +
      "<p>主库和预写日志合计 " +
      N(plan.estimated_bytes) +
      " 字节，最终大小可能不同。未包含钥匙串、Hook、运行程序及未同步的目录编辑。</p>" +
      (plan.blockers.length
        ? note("请先处理以下问题 " + plan.blockers.join("，"))
        : note(
            "停止其他写入后，在终端指定工作区外的全新私有目录。将占位路径替换为实际路径。",
          ) +
          "<pre>python3 kit.py backup-plan 新目录\npython3 kit.py backup 新目录\npython3 kit.py verify-backup 新目录\npython3 kit.py rehearse 新目录 --check-only</pre>"),
    btn("关闭", "close"),
  );
}

function projectUsage(rows, total) {
  const included = new Set(rows.map((d) => d.day));
  const dirs = new Map(data.sessions.map((s) => [s.group, s]));
  const groups = (data.stats.projects || [])
    .map(({ group, days }) => {
      const period = days.filter((d) => included.has(d.day));
      const sum = (k) => period.reduce((n, d) => n + (d[k] || 0), 0);
      const session = dirs.get(group);
      return {
        group,
        name: session
          ? displayProject(session.scope, session.project)
          : "未识别目录",
        tokens: sum("input") + sum("output"),
        cached: sum("cached"),
        calls: sum("calls"),
      };
    })
    .filter((p) => p.calls)
    .sort((a, b) => b.tokens - a.tokens);
  if (!groups.length) return "";
  return panel(
    "按项目归属查看用量",
    "<p>近 " +
      days +
      " 天 · 输入与输出合计，包含缓存。</p>" +
      groups
        .map((p) => {
          const percent = total ? (100 * p.tokens) / total : 0;
          const name = groups.some((g) => g !== p && g.name === p.name)
            ? p.name + " · " + p.group.slice(0, 6)
            : p.name;
          return (
            '<div class="usageItem"><div class="between wrap"><b>' +
            E(name) +
            "</b><strong>" +
            N(p.tokens) +
            " Token · " +
            percent.toFixed(1) +
            '%</strong></div><progress aria-label="' +
            E(name) +
            ' 用量占比" value="' +
            percent +
            '" max="100"></progress><div class="between wrap"><small>' +
            N(p.calls) +
            " 次调用 · 缓存输入 " +
            N(p.cached) +
            "</small>" +
            (dirs.has(p.group)
              ? btn("查看会话", "archive:" + p.group, "link")
              : "") +
            "</div></div>"
          );
        })
        .join(""),
  );
}
