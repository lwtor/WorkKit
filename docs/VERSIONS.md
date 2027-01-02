# WorkKit 源码迭代记录

## 2.71.0 · 项目阅读与知识验证

统一管理页面导航，按项目查看概览、知识目录和章节差异。新增本机会话追踪、只读召回测试和运行状态。追踪从升级后的新轮次开始，每个项目保留最近 60 轮，预览不代表历史实际召回。未调整模型或知识生成策略。

## 2.70.6 · 关联调用入口和筛选条件

对部分 Kotlin 列表读取和能力筛选写法，关联调用位置、唯一匹配的实现与过滤条件。仅提供静态线索。区分统计与筛选类问题，匹配到业务证据后减少泛文档干扰。

## 2.70.5 · 移动端界面业务证据

本地索引从部分 Kotlin 和 Dart 界面提取多组数量绑定。阅读页展示统计字段与同目录 Kotlin ViewModel 的简单赋值线索。旧绑定退出当前章节后保留历史。检索可定位部分中文异常消息对应的源码分支，实际故障原因仍需运行证据。无需新增模型请求。

## 2.70.4 · 统一会话与离线检索

统一清理提问首尾空白，保留多行和隐私过滤。识别项目介绍、发布和版本更新意图，匹配对应英文仓库线索。减少通用词造成的无关章节召回。

## 2.70.3 · 检索和迁移证据

补充自然问句和源码文件名分词。降低自动章节中通用词造成的误匹配。根据已有规则在同目录同类型源码中寻找唯一迁移候选，交给模型重新核实。新增主题每批最多 12 个，材料限制 14000 字节。批内复用源码读取结果，单个候选读取超时不阻断其他候选。对最近一次返回空对象的相同模型请求做 24 小时去重。

## 2.70.2 · 自动发现章节的证据与标题修复

自动定位到文件开头时，优先读取索引对应提交区间的有效新增行，跳过导入及敏感行。保留片段长度限制与原有回退路径。新增主题明确要求返回标题，避免可用正文因缺字段丢失。未改变授权或安装配置。

## 2.70.1 · 历史索引与更新候选修复

减少无关注释扫描，调整扫描时限。索引失败后下次提示重试，失败期间暂停会话中的源码召回。自动新增业务主题前过滤测试目录及构建工具，保留原始变更清单。未更改授权、数据库结构或同步协议。

## 2.70.0 · 按对话逐步生成业务主题

授权项目按回答中的源码位置和本轮索引差异发现主题。仅发送过滤后的局部代码及必要差异，按当前提交与待生成主题去重。保留已有主题的版本。空库需允许首次建库，未授权不启动独立模型。当前按文件聚合，尚不自动识别同一文件内所有独立功能。

## 2.69.0 · 项目阅读与检索

选一次项目直接阅读业务、架构、演进及接续。按项目搜索，来源和章节可直接定位。增量整理按提交去重，新增业务规则需匹配变更依据。源码注释及测试名仅作本机线索。运行文件清单变化，需整体刷新。未改变模型授权及同步协议，第二台设备尚未验证。

## 2.68.0 · 重建管理前端

顶部固定三个入口。项目按最近会话排列，点名称查看项目，点篇数直达手册。知识库支持按项目和主题浏览，单栏正文使用浏览器滚动，目录按需打开，后退可回到前一章。管理按用途集中工具，右上角菜单保留外观、刷新、历史会话及提示语。技能和记忆改为下拉筛选，详细用量与模板按需展开。已有链接和本机数据继续可用，更新后重新载入已打开的页面。

## 2.67.0 · 工作台精简与知识库内嵌阅读

首页移除重复统计和项目列表，次要导航、任务、提交及整理日志按需展开。知识库在管理页内直接打开，保留搜索、版本记录和来源。按业务全貌、技术实现、决策与验证组织目录，整合已有流程、源码导读和共同来源。主题相似仅作阅读建议，缺少证据时不补写事实。兼容旧知识库链接，不迁移数据。

## 2.66.1 · 索引与知识目录一致性

显式更新源码索引后同步刷新本机阅读目录，修复工作台及搜索暂时缺少已建库项目的问题。提交未变化时也能恢复滞后的目录。

## 2.66.0 · 管理工作台与跨项目阅读

工作台展示最近会话、已建库项目、索引中的近期提交及知识状态。项目中心仅展示正式项目，候选目录仍在管理列表。知识库和快捷搜索按标题及摘要查找章节，打开后刷新可回到当前章节。全站统一导航、卡片、表单和明暗主题。新增 shelf.js，已有安装需整体刷新。无数据库迁移、模型调用或同步协议变化。

## 2.65.1 · 项目中心刷新恢复

刷新当前页面时保留选中的项目和知识库等标签，显式项目链接优先。

## 2.65.0 · 首次建库与增量预算

支持按项目另行允许首次 Stop 自动生成概览。优先选取与本轮相关的源码摘要，增量更新省略重复证据，按输入大小预检预算。详见 GUIDE.md。

## 2.64.0 · 会话结束后更新业务说明

新增按项目授权的 Stop 处理流程。只更新源码证据变化的 AI 章节，保留历史版本和独立决策。支持在知识库查看新旧说明及按当前索引检索。详见 GUIDE.md。

## 2.63.1 · 按来源保留历史章节

源码索引更新后，阅读目录保留原有 AI 章节和来源版本。引用文件有变化时显示对应路径和最新索引片段。直接来源未变化仍标为旧版参考，均不作为当前事实召回。

## 2.63.0 · 项目知识事件与阅读目录

本机保留 Wiki 版本事件。会话开始、结束与打开知识库时，按已有依据更新阅读目录，区分项目说明、历史笔记、测试报告和源码入口。不会为此单独调用模型。

## 2.59.0 · 笔记对照与索引变更

支持笔记筛选、搜索、相近原文对照和依据时间提示。项目概览展示最近两次索引间的变更及直接影响的栏目。整理批次按项目隔离，后台生成前复核预算与授权。

## 2.58.0 · 会话证据与需求检索

同一仓库的会话笔记可附带本轮版本变化。项目中心与召回区分需求、决策和历史经验，支持按项目需求检索，修正后台整理来源显示。

## 2.57.0 · 开发对话自动建立本地索引

普通请求可初始化具有唯一可识别 origin 的 Git 根目录，回答结束后检查已提交变更。授权、每日预算和后台开关不变。

## 2.56.0 · 自动项目概览

从 Git 源码索引归纳用途、已实现功能、业务流程和技术架构，按条目展示文件来源。支持授权后的后台生成。

## 2.55.0 · 项目概览

默认展示用途、已实现能力、业务流程、架构和待办。支持从 docs/PROJECT.md 读取结构化项目说明。

## 2.54.1 · Mac学习与同步恢复

修复后台 CLI 定位、故障退避及未归档摘要的项目归属更新。远端快照缺失时暂停单个项目，不自动重发。

## 2.54.0 · AI 整理

增加本地队列、Codex 模型设置和候选审阅。新增运行文件，使用源码刷新。

## 2.53.0 · 项目简介与列表管理

项目中心区分项目、候选目录和配套发布仓库。简介取自本地文档或工程配置，可手动修改。移出列表不会删除数据。

## 2.52.0 · 项目中心与会话归属

支持多目录工作空间、Git 指纹、操作证据、子会话关联和手动纠正。Hook 使用本机归属索引。新增运行文件，已有安装使用源码刷新。

## 2.51.0 · 移动端源码索引

增加 Kotlin、Java、Dart 的定义行号、导入和静态调用关系，支持按类名与方法名反查。

## 2.50.1 · 增量刷新项目导读

根据源码变更及直接依赖保留未受影响的 AI 章节，支持定向补写。

## 2.50.0 · AI源码导读

项目概览可触发基于当前提交的源码导读，展示引用并按索引版本失效。

## 2.49.0 · 静态源码关系

索引 Python 导入与调用位置，识别常见 JS、TS 顶层定义及相对导入，支持反查引用。

## 2.48.0 · 项目导读与代码检索

区分实现和需求，提供项目导读、Python 符号行号和跨电脑接续说明。

## 2.47.0 · 项目共识与跨端接续

合并多条知识，按主题展示实施原则、验收方式及依据。配对后可发布、接收与撤销项目共识快照。

## 2.46.0 · 我的项目工作台

按项目查看知识、仓库索引、会话与任务。支持核对复盘原话、停用和恢复历史版本。

## 2.45.0 · 知识版本与证据

自动保留被替代的知识版本，支持停用、恢复、回滚和来源核对。规范化相同主题，提示相似和长期未更新条目。

## 2.44.0 · 仓库知识索引

按 Git 对象标识增量读取受支持的源码、文档、依赖和测试入口，查询可返回提交号和相对文件路径。

## 2.43.0 · 多条会话归纳和历史复盘

自动归纳支持一次提取多条结论。按需复盘当前项目历史，校验来源标识和关键词，保留来源供核对。

## 2.42.0 · 项目归属

多个受信任目录沿用同一项目标识，识别已登记 Git 仓库子目录和 Worktree，支持归档和排除验证目录。

## 2.41.1 · 项目列表来源修正

优先使用 Codex 项目目录、名称和排序，保留 WorkKit 明确登记的项目。任务、偏好及快捷搜索不再把临时会话目录混入正式项目。

## 2.41.0 · 多轮会话归纳

复用当前助手总结已确认的业务事实、技术决策和已验证的排障经验，结束时校验并写入项目知识。支持按项目关闭。

## 2.40.0 · 自动知识提炼试验与接入状态

首页和我的记忆展示实际提示次数、自动记录及所属项目范围。可在独立临时数据库试验提炼和下次检索，不影响真实记忆。

## 2.39.0 · 自动提炼项目知识

从日常中文开发对话中识别已确定的技术选型、部分原因、版本要求及问题处理经验。同类自动记录去重更新，支持自然语言查询、项目级开关和手动更正保护。

## 2.38.0 · 会话中的项目知识库

从当前仓库文件、活跃任务决策及明确记录的知识生成项目概览，支持在会话中查询和更正。历史会话可按仓库查看；仅在实际询问后的短时间内解读明确的长期回复。

## 2.37.0 · 会话内方案偏好建议

对多个 Git 项目中明确表达的先出方案偏好提供会话内建议。仅动态推断，不自动写入全局偏好，不需要打开管理页面。

## 2.36.0 · 项目显示名与用量分析

支持自定义本机项目显示名、按工作目录查看用量。历史会话可搜索并逐条选择导入，重复导入会提示跳过。流程步骤可复制摘要，离开时提醒未保存的修改。

## 2.35.0 · 本机工作台导航

本机导航收拢到首页、我的项目、我的记忆、我的能力、使用统计、设置。项目与流程、能力概览与全部技能可在页内切换，旧链接仍有效。

## 2.34.1 · 工作台连接恢复与易用性

服务重启后旧页面提示重新载入，保留表单供复制，不重试写入。复用会话路径索引，增加项目快捷检索和技能提示语预览。

## 2.34.0 · 按项目管理工作

首页进入项目后，任务列表按范围筛选，新建任务预选工作目录。任务可补充进度、归档与重新打开。偏好可按已有工作目录保存、筛选和预览召回。没有提示请求记录时，任务详情默认展开可复制的工作摘要。

## 2.33.0 · 首次使用与历史整理

可直接在首页创建项目任务，按今天、昨天或前天接续工作。首页、项目任务和记忆中心提供历史整理入口。按需分批筛选有内容的会话，确认后保存，首页可直接复制接续指令。

## 2.32.0 · 本机会话发现与导入

首页按工作目录展示 Codex 会话，可预览并选择导入任务、进度与项目偏好。本机能力库和流程模板可直接访问。

## 2.31.0 · 工作接续与本机整理

支持按名称接续任务、按日期查找流程、从任务匹配技能、批量收藏和未保存提醒。新增 backup-daily 与 flow gate。数据库架构不变。使用方法见[指南](GUIDE.md#按名称继续工作)。

## 2.30.2 · 偏好召回修复

已识别的反向选项优先使用项目偏好。重复记录不占用五个有效候选名额。明确询问偏好时补充全局记录，支持 Go 等双字母词。保留旧索引兼容性，不变更数据库架构。

## 2.30.1 · 工作台和安装可靠性

[兼容修复](https://github.com/lwtor/WorkKit/compare/f997cea...f03d1e1) 解决迟到的设置响应误关新弹窗、旧刷新结果覆盖新状态的问题。两种安装预检均检查降级与数据库兼容性。本机安装失败时尝试还原本次改动。运行文件清单、依赖、数据库架构和同步格式均未改变，本次只升修订号。请按[维护手册](MAINTENANCE.md)使用新版安装脚本，源码记录不代表已发布签名补丁。

## 2.30.0 · 工作区备份和恢复演练

[第八阶段变更](https://github.com/lwtor/WorkKit/compare/005e561...8dca86f) 增加备份预检、完整技能包快照和一次性迁移演练，改进锁竞争和写入失败处理。数据库仍使用架构版本 4。[刷新完整运行副本](MAINTENANCE.md)后可读取旧备份。含 packages.sqlite 的新备份需用 2.30.0 或更高兼容版本校验。备份为明文，按[备份说明](GUIDE.md#本机数据备份)选择私有目录。

## 2.29.0 · 跨会话流程接续

[第七阶段变更](https://github.com/lwtor/WorkKit/compare/509120b...58cea4a) 提供运行归档检索、历史翻页、失败重试统计、统一快捷搜索和[会话交接](GUIDE.md#查找运行和会话交接)。数据库版本仍为 4。增加运行模块，已有安装请[备份并刷新完整源码](MAINTENANCE.md)。流程交接需本机 Hook，预览中的内容会进入发送提示语的目标会话。

## 2.28.0 · 本机技能管理与流程恢复

[第六阶段变更](https://github.com/lwtor/WorkKit/compare/6f7f048...a8cdadc) 包含本机技能整理、环境检查、技能包差异预览、多技能流程组合和步骤失败恢复。首次运行会创建本机技能资料表，旧安装需[备份并刷新源码](MAINTENANCE.md)。使用统计仅计手动登记，流程仍由用户推进。[使用指南](GUIDE.md#整理和组合本机技能)。

## 2.27.0 · 本机偏好维护

[第五阶段变更](https://github.com/lwtor/WorkKit/compare/84cdff7...8ad8910) 新增注入统计、长期未注入筛选、冲突提示和可选正文恢复，合并升一次次版本。[使用说明](GUIDE.md#整理本机偏好)涵盖统计口径与限制。首次启动自动从架构 1 迁移到 3，保留原数据。升级前按[维护手册](MAINTENANCE.md)备份，旧客户端回退必须使用旧快照。此条为源码记录。

## 2.26.0 · 本机工作台、技能包和记忆检索

[四阶段功能变更](https://github.com/lwtor/WorkKit/compare/4c56a6f...e8f79c6) 合并升一次次版本。工作台支持接续任务和流程，技能包支持本地版本管理与回滚，记忆页新增召回预览和分类筛选。召回预览只估算偏好占用，实际上下文还受任务和其他资料影响。

目录分层改变了安装清单，旧安装需按[维护手册](MAINTENANCE.md)备份并刷新完整源码。此记录仅标识源码版本，签名补丁和 GitHub Release 按[版本规范](VERSIONING.md)另行管理。

## 历史版本

|版本|提交|变更|
|---|---|---|
|1.3.0|[fe7dd7f](https://github.com/lwtor/WorkKit/commit/fe7dd7fc15196b19038482e88cf0c3d8249bc041)|Plan iterations and audit standalone skills offline|
|1.3.1|[b96f8e1](https://github.com/lwtor/WorkKit/commit/b96f8e12ccf304574469e25313de500f14c291ec)|Preview project skill distribution and report conflicts|
|1.3.2|[926b7ef](https://github.com/lwtor/WorkKit/commit/926b7efddb6add519fa6d44e08d742057cd24371)|Create missing project skills with exclusive writes and revalidation|
|1.4.0|[2b9760a](https://github.com/lwtor/WorkKit/commit/2b9760a45a7b442f89bfad5f9221c911bee9ea4d)|Persist local procedure snapshots and expose start, list and show|
|1.4.1|[fabc7e8](https://github.com/lwtor/WorkKit/commit/fabc7e81393da6a61f4110148d3db10e39d06bfb)|Record step results and guard waits, resumes and cancellation against stale revisions|
|1.4.2|[eebc36a](https://github.com/lwtor/WorkKit/commit/eebc36af6d7c20f44bcde60d5bed7b306adb7c47)|Show bounded procedure histories in the desktop and mobile dashboard|
|1.5.0|[10598af](https://github.com/lwtor/WorkKit/commit/10598af4d20c4575a2b0db927df87ea3589eac64)|Name and list workspace tasks with explicit duplicate resolution|
|1.5.1|[b9a7f34](https://github.com/lwtor/WorkKit/commit/b9a7f34004f40b62ec6afabbe6d4c575762de59e)|Archive and reopen tasks with recent-first scoped listings|
|1.5.2|[e2886e0](https://github.com/lwtor/WorkKit/commit/e2886e0f2939a4d65b792c1a133af23f251223a4)|Recall decisions and next steps across sessions within context budgets|
|1.6.0|[0ebc7c6](https://github.com/lwtor/WorkKit/commit/0ebc7c6d175fa9b0980758c7b83ca57a5fa362cb)|Page and filter local memories in SQLite and verify mobile navigation|
|1.6.1|[e633b29](https://github.com/lwtor/WorkKit/commit/e633b298635c00381734c3ff509a617fb1cfac15)|Review duplicate preferences and reversibly fold recall by scope|
|1.7.0|[ded9175](https://github.com/lwtor/WorkKit/commit/ded9175dd1705097d03027c4830592f412145239)|Add privacy-preserving offline runtime and sync diagnostics|
|1.7.1|[5641457](https://github.com/lwtor/WorkKit/commit/564145797a79c36ab55fb9a60dcf7da1314386fc)|Schedule local health snapshots and show their age and warnings in sync|
|1.8.0|[5d1a340](https://github.com/lwtor/WorkKit/commit/5d1a340b365dab0c46ce6e2ec9db88d670da6580)|Preview and link trusted project directories without moving local history|
|1.9.0|[a3542cd](https://github.com/lwtor/WorkKit/commit/a3542cd86ece986f9524c8b5956ec9d40c498b1b)|Exercise segmented event recovery offline and preserve v1 sync|
|2.0.0|[2eacf18](https://github.com/lwtor/WorkKit/commit/2eacf1889b16ff0b62c264c8b2eff54dc142e42a)|Expose project-scoped read-only queries over CLI and JSON Lines|
|2.1.0|[714ee34](https://github.com/lwtor/WorkKit/commit/714ee34c7f5686fcf7c837e43fec5b59ff3cbc81)|Add optional MCP stdio bridge with official SDK client tests|
|2.1.1|[783e030](https://github.com/lwtor/WorkKit/commit/783e0304e27f1c288f8b87b55bf9f19d5838f093)|Recheck project scope on every long-lived reader request|
|2.2.0|[a321764](https://github.com/lwtor/WorkKit/commit/a3217641316dbe827a74a5ad2019e701fc67c0f5)|Validate structured procedure dependencies and preserve legacy steps|
|2.2.1|[96b871d](https://github.com/lwtor/WorkKit/commit/96b871df4174d007826a06d713dadaced91d7204)|Preview procedures without a database and limit context to requested outputs|
|2.2.2|[911c00e](https://github.com/lwtor/WorkKit/commit/911c00e8ea5e5081fb6d206d43b38c65c35bf62e)|Export procedure histories to exclusive Markdown files with escaped output|
|2.3.0|[fccd627](https://github.com/lwtor/WorkKit/commit/fccd6278797f4bb4f7ebe080e60a4e97de12d686)|Track WorkKit-created skill copies and diagnose source and target changes|
|2.3.1|[ccf8c8e](https://github.com/lwtor/WorkKit/commit/ccf8c8e85b5309ccbc0b84e1eb7ab8b09bb90af4)|Back up and atomically replace managed skills with revision checks|
|2.4.0|[87e58d1](https://github.com/lwtor/WorkKit/commit/87e58d1a87b3bc86208c12141bda362133afbe98)|Add searchable active and archived tasks to the project dashboard|
|2.4.1|[f5e07f2](https://github.com/lwtor/WorkKit/commit/f5e07f217026109b0021854c3ccfbcc706676313)|Explain project preference matches and byte budgets without hook side effects|
|2.5.0|[e2fb4a7](https://github.com/lwtor/WorkKit/commit/e2fb4a7b2f70dd267422b2c8e359ab72eeda9538)|Unify offline regressions and verify legacy database and runtime compatibility|
|2.6.0|[f1153d6](https://github.com/lwtor/WorkKit/commit/f1153d6ef876ae10fb7c611e8319736ad8dae536)|Install local hooks and CLI without network, package installs or scheduling|
|2.6.1|[7f0ded3](https://github.com/lwtor/WorkKit/commit/7f0ded3fe4588565d48461650df47a683c02d558)|Preview local installation changes and detect custom hook conflicts|
|2.6.2|[97785cb](https://github.com/lwtor/WorkKit/commit/97785cbebf905b48a3ae747e18446c2f2dc9f5a9)|Disable exact local hooks without deleting records or unrelated configuration|
|2.7.0|[80e1957](https://github.com/lwtor/WorkKit/commit/80e1957a85fab4b09390f5d4205c44dcf21d5dae)|Back up local SQLite databases into new folders with verified inventories|
|2.7.1|[77dcd22](https://github.com/lwtor/WorkKit/commit/77dcd2271fd1b1c2b97f391da5e3d0e3764608cf)|Rehearse SQLite restores in separate directories and check task associations|
|2.8.0|[2a77def](https://github.com/lwtor/WorkKit/commit/2a77defeedc8917bd2e044b6ccc91e17e11580e1)|Preview active task handoffs and require unchanged content for file export|
|2.8.1|[71c23c7](https://github.com/lwtor/WorkKit/commit/71c23c73fc9197ef464fa5b8c3f45a974ee4217c)|Repeat saved procedures without inheriting prior outputs or waits|
|2.9.0|[2347195](https://github.com/lwtor/WorkKit/commit/2347195dc39df3372885335efa851e288423cac3)|Cover Windows paths, repeated upgrades and damaged recovery inputs|
|2.10.0|[eaf6acb](https://github.com/lwtor/WorkKit/commit/eaf6acb781f22f34c6e7fd246d936e98ca04b2e9)|Separate skill, workspace and backup modules while preserving CLI imports|
|2.10.1|[3b985a5](https://github.com/lwtor/WorkKit/commit/3b985a5d93323910afdd945ea7e08bd85ddb47a3)|Share a single version across CLI and upgrades and document all commands|
|2.11.0|[ed723ef](https://github.com/lwtor/WorkKit/commit/ed723efc42e551d66a101b25caa4a0486279c09b)|Report skill portability and missing resource references offline|
|2.11.1|[612781a](https://github.com/lwtor/WorkKit/commit/612781ab87c1ecb706602b76c1f2c02accfd28b0)|Compare host-specific distribution plans and recommend explicit actions|
|2.12.0|[aaf1166](https://github.com/lwtor/WorkKit/commit/aaf1166038f06ec25f61246f17eb439638643f26)|Browse and launch reviewed local procedure templates by name|
|2.12.1|[28ff11f](https://github.com/lwtor/WorkKit/commit/28ff11f8557b9b1b3a09988097e1ff9401a0673c)|Add weekly report and project handoff templates with end-to-end walkthroughs|
|2.13.0|[d7d69f2](https://github.com/lwtor/WorkKit/commit/d7d69f23ace57b1b04ec95c129ff77fbb5156958)|Reject malformed task selectors and preserve paging in light mode|
|2.13.1|[b8a0963](https://github.com/lwtor/WorkKit/commit/b8a09637f57792450fea2b8e853a5b302f6549ca)|Restore repeated task notes in activity order without changing event ids|
|2.14.0|[c6ba08e](https://github.com/lwtor/WorkKit/commit/c6ba08e822adfc10a4b09782d4a25ba385094ef2)|Demonstrate cross-session work and procedure recovery in disposable storage|
|2.15.0|[a243dfc](https://github.com/lwtor/WorkKit/commit/a243dfcca0658cc77be6c9d40d0573d74b0edb92)|Put recent work first and add paged task details and recovery commands|
|2.16.0|[0be78f1](https://github.com/lwtor/WorkKit/commit/0be78f114fef6e3a8f020c472a892b096437940a)|Review procedure inputs and safely advance local runs from the dashboard|
|2.17.0|[e706385](https://github.com/lwtor/WorkKit/commit/e706385fa6638da158855d0169b4c4c6eafc8dba)|Preview and launch local workflows in the dashboard with one-use confirmation|
|2.18.0|[d07fd94](https://github.com/lwtor/WorkKit/commit/d07fd949defd85abd909faf28399b0ee67435ef5)|Review and undo preference folds in the dashboard with indexed record lookups|
|2.19.0|[286ec3c](https://github.com/lwtor/WorkKit/commit/286ec3c105f7e66d2d350068ddd7bd84b0e767c0)|Ship a dependency-free local dashboard with explicit server-side operation boundaries|
|2.20.0|[80295c5](https://github.com/lwtor/WorkKit/commit/80295c5248a6b6e1d2491988ee5ef39bf64a865d)|Preflight paired installs and stage runtime activation with rollback|
|2.21.0|[ff9d954](https://github.com/lwtor/WorkKit/commit/ff9d9549931dcd94d5ff40ff2fd90f16b556a596)|Exercise installed hooks, HTTP, backup and recovery and reorganize the user guide|
|2.22.0|[091d106](https://github.com/lwtor/WorkKit/commit/091d106e7913d91df862e69e76e21f9c723bfb0a)|Promote reviewed recurring project decisions to preferences with evidence links|
|2.23.0|[fe0f0d3](https://github.com/lwtor/WorkKit/commit/fe0f0d3720adc1673f8428b54e0fe60bf0beef9c)|Select project memory scope and pause preferences across retrieval paths|
|2.24.0|[b20ab1c](https://github.com/lwtor/WorkKit/commit/b20ab1cf88996e70a71d442ec9942465b4f3638d)|Analyze workflow completion and waiting hotspots per definition|
|2.25.0|[变更历史](https://github.com/lwtor/WorkKit/commits/main/)|核对版本、离线演示和真实界面截图，补充交付核对记录|
