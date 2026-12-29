# WK-KB-01 · r1 · 项目功能 Wiki

## 新设备接续

1. 在干净的工作树运行 git fetch origin main、git status -sb、git log -3 --oneline。只在可以快进时 git pull --ff-only。已有本机改动或分叉时先核对差异，不覆盖另一台电脑的工作。以 main 的 PLAN 当前迭代为准。变更前记录修订、范围和取代关系，提交前再 fetch，远端已前进则重新核对。
2. 代码已实现。阅读 application/wiki.py、interfaces/wiki_cli.py、application/knowledge.py、web/handbook.js（均位于 workkit_app 内）。运行时须包含这些模块，老安装按安装文档完整刷新。本期没有发布新版本。
3. 公开库只提供工具与接续说明。个人功能页、项目标识、原始会话与评测材料留在设备本机。不能假设远端有本地数据。使用已在 WorkKit 关联、具有单个 Git 索引的仓库根目录。先查看 overview，有现成功能页先复用。不要对空结果编造历史。
4. 用户要求构建时，Agent 运行 packet，结合已有功能、已关联历史需求和 Git 源码，按功能组织能力、实现逻辑和关键入口。阅读目标函数、对应测试及必要的调用方。当前行为和历史期望须分开。没有历史时从当前实现生成，明确缺少的历史依据。
5. Agent 在仓库外的本机私有目录生成 UTF-8 JSON 数组，每个对象使用稳定 id（可用时复用 packet 的需求 id）、title、summary、detail、aliases、refs、reviewed。refs 是最多八个仓库相对路径，可加双冒号及 Python 顶层符号或 JS 顶层函数名。只有核实逻辑和入口后才标记 reviewed 为 true。不要让用户逐条复核。运行 build 加该文件路径。构建检查已提交 Git blob 和指定符号，按 id 合并，失败不替换旧页。仅在获准处理这些内容时才启用 --expand，该选项会调用 Codex 生成同义词，最多 32 页一批。无参数 build 从历史生成未核对草稿，没有历史和旧页时最多提取 100 个源码模块。草稿只供定位。
6. 在项目中验证 Codex UserPromptSubmit，检查日常问候、功能概览、具体问题、无依据问题。正式页面从项目任务进入知识库。改动已提交后触发刷新或重新运行 packet。查看过期指示并仅重建已核实的条目。工作树未提交变动和间接依赖变更不在指纹保障范围内。

## 本机命令

```sh
python -m workkit_app.interfaces.wiki_cli overview
python -m workkit_app.interfaces.wiki_cli packet
python -m workkit_app.interfaces.wiki_cli build /path/outside/repo/pages.json
python -m workkit_app.interfaces.wiki_cli search "后台重启"
python -m workkit_app.interfaces.wiki_cli read "watch"
python -m workkit_app.interfaces.wiki_cli context "后台服务如何恢复"
```

macOS 可用 python3。packet 会刷新本机索引并输出本项目的需求摘要，避免将输出写到仓库或共享日志。检索使用本地 FTS5 BM25 与符号命中，缺少 FTS5 时退回词项交集。网页搜索按子串过滤。Hook 仅在当前项目匹配且符合现有上下文规则时召回，最多两段，每段最多 480 字符，仍受总预算限制。索引使用代码符号定位，模型回答前仍要检查关键源码。

## 验证和剩余问题

Windows 本地 pytest 201 项通过。桌面、移动布局、单项目 22 页与代码入口检查通过。用真实项目数据副本回放 Hook，在空闲聊天检查零额外上下文。首轮用 24 个直接问题和 10 个口语问题校准后，应另选未用于生成词表的口语问题，事先记录目标文件、符号和必要行为。分别统计首位、前五文件命中与独立答案正确率。按相同题目和模型、相同工具设置，对照源码与检索上下文，分别记录材料、输入、缓存和输出。不能把文件命中率当作完整答案正确率。

已知局限包括间接表述漏召回、单文件包含多个职责时误命中、部分历史记录缺失、跨设备仅同步计划与工具。后续排期只查 [当前迭代](PLAN.md#当前迭代)。

### 本地版本记录
构建后用 `python -m workkit_app.interfaces.wiki_cli history 条目ID` 查询本项目的事件。事件使用项目内稳定标识、基础版本和来源，按本地事务追加。重复忽略，缺少前序时由调用方重投，冲突拒绝覆盖。通过 merge、split 和关系目标表达条目演变，不自动删除原文。跨端传输尚未启用。

### 2.63.0 自动阅读目录
单仓库索引可用并允许提炼时，在会话开始、结束或打开知识库时刷新。优先读项目说明，否则采用当前有效的 AI 概览。已接受笔记、同提交的已导入测试报告、源码目录分别展示。无资料的栏目隐藏。源码目录最多 80 个，每目录展示前 24 个文件，笔记和测试各最多 100 条。它们仅用于本地阅读，不自动成为核实过的功能页，不注入整篇内容。未提交改动、未导入的终端输出不会自动生成验证结论。已有功能页过期后仍需重新核对。
