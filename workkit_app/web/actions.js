async function dispatch(a) {
  let [k, n] = a.split(":");
  if (k === "manageProjects") {
    pendingTaskScope = "library";
    return dispatch("go:tasks");
  }
  if (k === "readPage" || k === "projectHome") {
    const [, scope, chapter] = a.split(":");
    if (!visibleProjects().some((p) => p.scope === scope)) return;
    pendingChapter = chapter ? decodeURIComponent(chapter) : "";
    if (k === "readPage" && scope === bookScope()) return syncRoute();
    location.hash = (k === "readPage" ? "book/" : "tasks/") + scope;
    return;
  }
  if (k.startsWith("learn")) return learningAction(k, n);
  if (/^pk[A-Z]/.test(k)) return projectAction(k, n);
  if (k === "distillDemo") return openDistillDemo();
  if (k === "distillRun") return runDistillDemo();
  if (k === "distillExample") return chooseDistillExample(n);
  if (k === "distillRefresh") return refresh();
  if (k === "createtask") return createTaskDialog(n);
  if (k === "editTask") return dialogFn(n);
  if (["close", "loguse", "repeat", "archive", "backscan"].includes(k)) {
    const warning = discardWarning();
    if (warning && !(await askConfirmation(warning))) return;
  }
  if (k === "flowSummary")
    return copyVisible($("flowSummary"), "已复制当前步骤摘要");
  if (k === "projectLabel") return editProjectLabel();
  if (k === "allTasks") {
    pendingTaskScope = "*";
    return dispatch("go:tasks");
  }
  if (k === "projectTasks") {
    const project =
      data.projects.find((p) => "project-" + p.scope === n) ||
      data.sessions.find((s) => s.group === n);
    if (!project) throw Error("请刷新后重新选择项目");
    pendingTaskScope = project.scope;
    return dispatch("go:tasks");
  }
  if (k === "repoScan") return scanSessions("", n);
  if (k === "scan") return scanSessions(n);
  if (k === "pickpast") return previewPast({ key: n }, true);
  if (k === "backscan") return renderScan();
  if (k === "uncheckpast") {
    $("modal")
      .querySelectorAll("select")
      .forEach((x) => (x.value = ""));
    $("messageSearch").dispatchEvent(new Event("input"));
    return;
  }
  if (k === "past") return previewPast(data.sessions[n]);
  if (k === "archive") return showArchive(n);
  if (k === "explain") return recallDialog();
  if (k === "prompts") return promptGuide();
  if (k === "clear") {
    if (page() === "tasks") return projectAction("pkTab", projectTab);
    return syncRoute();
  }
  if (k === "bulkfav") return bulkFavorites();
  if (k == "close") return $("modal").close();
  if (k === "restorepref") return dialogFn(k, n);
  if (k == "ok" || k == "del" || k == "detach" || k == "local" || k == "remote")
    return dialogFn(k);
  if (k == "go") {
    setDrawer(false);
    if (!available(n)) return;
    if (location.hash === "#" + n) syncRoute();
    else location.hash = n;
    return;
  }
  if (k === "handoffpreview" || k === "handoffcopy") return flowHandoff(k);
  if (k === "earlier") return earlierEvents();
  if (k === "findruns") return findRuns();
  if (k === "runpage") return dialogFn(k, +n);
  if (k == "insights") return flowInsights(+n);
  if (k === "compose") return composeSkills();
  if (k === "addstep" || k === "removestep") return dialogFn(k, n);
  if (k == "newrun") return startDialog();
  if (k == "backdraft") return returnToDraft();
  if (k == "builtin" || k == "paste" || k == "repeat") return prepareRun(k, n);
  if (k == "lessonpage") return lessonDialog(+n);
  if (k == "promote") return promoteLesson(+n);
  if (k == "reviews") return reviewDialog(n);
  if (k == "reviewpage") return reviewPage(+n);
  if (k == "reviewitem") return applyReview(+n);
  if (k == "flow") return openRun(n);
  if (k == "run") return submitRun(n);
  if (k === "quickTask" || k === "quickRecent")
    return quickTask(+n, k === "quickRecent");
  if (k == "recent") return taskDialog(data.recentTasks[n]);
  if (k == "task") return openTask(n);
  if (k == "notes") return taskNotes(+n);
  if (k === "copySummary") return copyTask(true);
  if (k == "copytask") return copyTask();
  if (k == "tp") {
    taskPage = +n;
    results();
    return;
  }
  if (k == "mp") {
    memPage = +n;
    results();
    return;
  }
  if (k == "filter") {
    taskPage = memPage = 1;
    if (n === "跨设备") memScope = "";
    filter = n;
    render();
    return;
  }
  if (k == "newmem" || k == "mem") {
    const m = (page() === "memory" ? memoryAt(n) : data.memories[n]) || {};
    return editMemory(m);
  }
  if (k == "share" || k == "newshare") {
    const s = data.shares[n],
      v = s?.versions || [],
      first = v.find((x) => x.body);
    return dialog(
      "跨设备记录",
      note("确认后加入私库同步队列。请勿填写敏感信息。") +
        (v.length > 1
          ? v.map((x) => "<pre>" + E(x.kind + " " + x.body) + "</pre>").join("")
          : "") +
        field("名称", "key", s?.name, "input", !!s) +
        '<label>类型<select id="kind"><option>共享偏好</option><option ' +
        (first?.kind == "共享交接" ? "selected" : "") +
        ">共享交接</option></select></label>" +
        field("最终内容（最多 300 字）", "body", first?.body, "area"),
      (s ? btn("取消共享", "del", "danger") : "") + save("确认共享"),
      (b) => {
        const d = {
          key: $("key").value,
          ids: v.map((x) => x.id),
          kind: $("kind").value,
          body: $("body").value,
        };
        return b == "del"
          ? confirmAction(
              "取消共享？",
              "其他设备下次同步后不再召回，历史密文保留。",
              () => run("handoff", { ...d, kind: "取消共享", body: "" }),
            )
          : run("handoff", d);
      },
    );
  }
  if (k === "skillcheck") return checkSkill(data.skills[n]);
  if (k === "organize") return organizeSkill(data.skills[n]);
  if (k === "loguse") return dialogFn(k);
  if (k === "pkgdiff") return dialogFn(k, Number(n));
  if (k === "backupplan") return backupPlan();
  if (k === "packages") return packageHistory();
  if (k === "skillprompt") return skillPrompt(data.skills[n]);
  if (k == "skill") {
    const s = data.skills[n],
      x = await api("detail", { local: true, key: s.key }),
      allowed = !data.localOnly && /^(Codex|Agents)\//.test(s.key);
    return dialog(
      s.key,
      note(
        allowed
          ? "可检查 Markdown 内容后再决定是否加入共享。"
          : "只读预览 · 不执行附带脚本。",
      ) +
        "<pre>" +
        E(x.body) +
        "</pre>" +
        (allowed
          ? note(
              "仅分享上述 Markdown，不含脚本和其他文件。请先检查公司资料、凭据和本机路径。",
            ) +
            field(
              "共享名 · 小写字母、中文、数字、横线或下划线",
              "key",
              s.key.split("/")[1].toLowerCase(),
            ) +
            '<label><input type="checkbox" id="follow"> 持续跟踪源文件（未来改动也会共享）</label>'
          : ""),
      (!data.localOnly && s.key.startsWith("Codex/")
        ? btn("编辑本机文件", "local")
        : "") + (allowed ? save("确认加入共享能力库") : btn("关闭", "close")),
      (b) => {
        if (b == "local")
          return dialog(
            "编辑 " + s.key,
            note(
              "直接更新本机 SKILL.md，修改前自动备份。已跟踪的文件还会同步到私库。",
            ) + field("正文", "body", x.body, "area"),
            save("保存到本机"),
            () =>
              run("edit_skill", {
                key: s.key,
                rev: x.rev,
                body: $("body").value,
              }),
          );
        return run("import", {
          source: s.key,
          rev: x.rev,
          key: "skill/" + $("key").value,
          follow: $("follow").checked,
        });
      },
    );
  }
  if (k == "asset" || k == "newasset") {
    let x =
        k == "asset" ? await api("detail", { key: data.assets[n].key }) : {},
      conflict = x.state === "冲突";
    let pair = { key: x.key, rev: x.rev };
    return dialog(
      x.key || "添加共享能力",
      note(
        "共享内容会写入加密私库。请使用不依赖脚本的 Markdown，最多 64 KiB。",
      ) +
        (!x.key
          ? '<label>类型<select id="kind"><option value="skill">Skill</option><option value="rule">个人规则</option><option value="workflow">工作流程</option></select></label>' +
            field("名称 · 例如 monthly，通用规则使用 global", "key")
          : "") +
        (conflict
          ? "<p>本机内容</p><pre>" +
            E(x.body) +
            "</pre><p>远程内容</p><pre>" +
            E(x.remote ?? "已撤销") +
            "</pre>"
          : x.follow || x.state == "待撤销" || x.state == "检查文件"
            ? "<pre>" + E(x.body) + "</pre>"
            : field("Markdown 正文", "body", x.body, "area")),
      conflict
        ? btn("采用本机", "local") + btn("采用远端", "remote", "primary")
        : (x.key ? btn("撤销共享", "del", "danger") : "") +
            (x.follow
              ? btn("解除来源跟踪", "detach")
              : x.state == "待撤销" || x.state == "检查文件"
                ? ""
                : save("保存并共享")),
      (b) => {
        if (b == "del")
          return confirmAction(
            "撤销共享？",
            "将移除各设备的共享副本并保留备份，不修改原始 Skill。",
            () => run("unshare", pair),
          );
        if (b == "detach") return run("detach", pair);
        if (["local", "remote"].includes(b))
          return confirmAction(
            "确认解决冲突？",
            "所选版本将成为最终共享内容。",
            () => run("resolve", { ...pair, side: b }),
          );
        return run("save", {
          key: x.key || $("kind").value + "/" + $("key").value,
          rev: x.rev,
          body: $("body").value,
        });
      },
    );
  }
  if (k == "rename")
    return dialog(
      "设备别名",
      field("仅使用非敏感的设备名称", "alias", data.alias),
      save(),
      () => run("setting", { key: "device_alias", body: $("alias").value }),
    );
  if (k == "register")
    return confirmAction(
      "更改设备登记",
      data.register
        ? "下次同步撤销设备登记。不撤销已配对的解密密钥。"
        : "将设备别名、系统及粗略时间加入加密私库。",
      () =>
        run("setting", {
          key: "device_share",
          body: data.register ? "0" : "1",
        }),
    );
  if (k == "mode") return run("setting", { key: "mode", body: n });
  if (k == "toggle")
    return run("setting", { key: "sync_pause", body: data.paused ? "0" : "1" });
  if (k == "update" && !data.updates) {
    toast("请先恢复自动升级，再检查更新");
    return;
  }
  if (k == "update" || k == "rollback")
    return confirmAction(
      k == "update" ? "检查并安装兼容补丁？" : "回滚上一个版本？",
      k == "update"
        ? "验证签名后才会替换安装副本。"
        : "将恢复本机运行文件并暂停自动升级。",
      () => run(k),
    );
  if (k == "recount") {
    await api("recount");
    toast("正在更新统计");
    return refresh();
  }
  if (["pause", "resume", "sync"].includes(k)) return run(k);
}

async function editMemory(m) {
  if (m.kind === "pref")
    m = { ...m, ...(await api("pref-details", { id: m.id, rev: m.rev })) };
  const choices = (data.projects || [])
    .map((p) => '<option value="' + E(p.scope) + '">' + E(p.name) + "</option>")
    .join("");
  const scope = m.id
    ? '<p class="gap">范围 · ' + E(m.scope) + "</p>"
    : '<label>适用范围<select id="prefScope"><option value="global">本机全局</option>' +
      choices +
      "</select></label>";
  const origin = m.sources?.length
    ? '<p class="gap">来源记录（最近 20 条） · #' +
      m.sources.join("、#") +
      "</p>"
    : "";
  const mute =
    m.kind === "pref"
      ? '<label><input type="checkbox" id="muted" ' +
        (m.muted ? "checked" : "") +
        "> 暂停这条偏好的召回</label>"
      : "";
  const details =
    note(
      m.id
        ? "保存到本机 WorkKit，不会同步到私库。"
        : "只对某个项目有效？请先选择工作目录。本机全局偏好可能在所有项目中召回。",
    ) +
    scope +
    origin +
    (m.since
      ? note(
          "自 " +
            new Date(m.since * 1000).toLocaleDateString() +
            " 起注入 " +
            m.hits +
            " 次" +
            (m.last_used
              ? "，最近一次 " + new Date(m.last_used * 1000).toLocaleString()
              : "") +
            "。仅统计本机 Hook 返回的上下文。",
        )
      : "") +
    field("内容", "body", m.body, "area") +
    mute +
    (m.conflicts?.length
      ? note(
          "原内容可能与偏好 #" +
            m.conflicts.join("、#") +
            " 冲突，请核对适用范围。",
        )
      : "") +
    (m.history
      ? '<label><input type="checkbox" id="snapshot"> 本次修改前保留旧正文（本机最近 5 份）</label>'
      : "") +
    (m.history?.length
      ? m.history
          .map(
            (v, i) =>
              "<p>" +
              E(new Date(v.saved * 1000).toLocaleString()) +
              " · " +
              E(v.body) +
              "</p>" +
              btn("填入旧正文", "restorepref:" + i, "thin"),
          )
          .join("") +
        '<label><input type="checkbox" id="clearHistory"> 保存时清空历史（优先于保留）</label>'
      : "");
  const buttons = (m.id ? btn("删除", "del", "danger") : "") + save();
  return dialog(
    m.id ? "编辑本地记忆" : "新增本机偏好",
    details,
    buttons,
    (b, n) => {
      if (b === "restorepref") {
        $("body").value = m.history[n].body;
        return;
      }
      if (b === "del")
        return confirmAction(
          "删除这条记忆？",
          "本机记录与关联检索索引将被删除，无法在此页面撤销。",
          () => run("forget", { id: m.id, rev: m.rev }),
        );
      return run("memory", {
        id: m.id,
        rev: m.rev,
        body: $("body").value,
        scope: $("prefScope")?.value,
        muted: $("muted")?.checked,
        snapshot: $("snapshot")?.checked,
        clearHistory: $("clearHistory")?.checked,
      });
    },
  );
}
