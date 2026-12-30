# 换机接续

先 fetch，读取远端 [PLAN 当前迭代](PLAN.md#当前迭代) 和 AGENTS.md，再核对本机工作树、工作分支及最近提交。只认 PLAN 的当前项、修订与执行权。若待确认，只处理新想法和方案差异，不能自行开工。

当前源码 2.69.0，P-029 已确认 WK-KB-01.3 r2 四项知识库验收。先查 chapter_refresh.launch 和 packet 对缺失章节的处理，再用真实连续会话评估。尚无端到端 Token 节省结论。P-028 r6 保留待验收。运行 python3 tools/check_plan.py 后按 WK-UX-03.md 复验。两个真实项目已在隔离副本通过两种屏宽的项目切换、章节定位、刷新和搜索检查。未重新调用独立模型，正式安装未变。

上轮记录为 2.68.0。WK-UX-03 r5 验收未通过。P-026 r6 已记录项目与知识库一对一约束及完整方案，P-027 已登记 orbit6 开发，先检查身份与内容。旧版测试只证明原有功能可运行。206 项单元及集成测试通过。已在隔离真实仓库验证空库首次建库、同一会话后续一轮修改提交后自动更新、历史保留及召回。按项目授权，独立调用默认关闭。仍需独立第三项目、自然开发长周期、复杂间接依赖与跨设备验收。个人知识留在本机。

## 历史交接（以下旧指令不再生效）

P0-R1.7 已发布 v2.59.1，正式发布步骤见 VERSIONING.md，验收证据见 PLAN.md 末尾。优先阅读 PLAN.md 最新决策。接续 R1.4 的需求拆分、证据与状态演进，同时推进 R2/R3 双设备接续和按需召回。个人偏好不写入项目功能清单。历史记录与当前计划冲突时采用当前计划。

当前源码 v2.62.0 开发版。WK-UX-01 r1 已交付，启动入口与控制方式见 docs/OPERATIONS.md。[WK-UX-02 r1](WK-UX-02.md) 已按确认的原型接入项目知识库，使用现有追踪与仓库快照，Windows 本机验收通过。维护者换机恢复见 BOOTSTRAP.md 和 VERSIONING.md。需求证据的使用与限制见 [TRACEABILITY.md](TRACEABILITY.md)。接续时优先检查独立整理输出质量及同义需求演进。自动项目概览见 GUIDE.md，按已索引提交缓存，后台调用需单独开启，换机可重新生成。Mac 接续时先查看「AI 整理」的来源、归属和预算，再看「我的项目」。若私库已归档并重建，旧快照暂停同步，确认当前项目归属后按需重新接收或发布。下文 WK 编号属于历史计划。

# WorkKit 开发接续 · v2.51.0

新电脑先克隆 lwtor/WorkKit 的 main，运行 git status -sb 和 git log -3 --oneline。若已有本地改动，先核对差异。本文对应 WK-109，后续提交优先。未提交文件和旧聊天不会跟随 Git。

## 已落地
- WK-104 支持多来源共识和私库快照。会话意见属于需求与决策，不能据此判断代码现状。
- WK-105 将知识库改为项目导读和代码检索。docs/knowledge 下每篇 Markdown 包含标题、说明、入口三行。入口按仓库相对路径加 #函数名 编写，扫描器按已提交的 Python 定义生成行号。
- 查看 workkit_app/infrastructure/repository_scan.py 的 describe、application 下 repo_knowledge.py 的 catalog 和 lookup，以及 web/projects.js 的 loadProject。索引读取 HEAD，更新解析格式时要让旧缓存失效。

## 换机验收
按 BOOTSTRAP.md 安装；仅查看项目知识不需要私库。使用 python3 -I -B kit.py project create workkit . 登记本地副本，再用 python3 -I -B kit.py project index . 建索引。已登记的机器跳过 create。打开「我的项目」，搜索“同步”，核对 sync_briefs 的行号与实际定义。
如要接收个人共识，另行配对同一私库，发送「接收项目共识」。新设备通过私库读取密钥，访问风险见 BOOTSTRAP.md。第二台独立设备的实际配对和召回仍需验证。

## WK-106 和 WK-107
已实现源码静态关系索引、AI 导读与版本失效。入口为 infrastructure/source_graph.py、application/code_guides.py 及 application/sessions.py 的 UserPromptSubmit 和 Stop。以上目录均在 workkit_app 下。用「谁调用了 sync_briefs？」核对调用方。用「生成项目导读」刷新当前提交的导读。只读静态证据，AI 仍可能误解语义。

验证使用 WorkKit 历史提交 c8c58c1（没有 docs/knowledge）与空数据库，另用当前代码验证检索。第二台真实设备和复杂 TS 工程仍待验收。

## WK-108 增量导读
索引事务在更新 HEAD 前绑定旧引用所属仓库，再根据变动文件、删除文件与新旧直接导入关系，保留无关章节，隐藏待更新章节。查看 code_guides.invalidate、request、finish。使用「更新项目导读」只重写受影响标题；所有依据均已移除时需要「生成项目导读」重新组织主题。实测只改 README 和 GUIDE 保留全部五篇，切换至 c17bad1 保留工作流一篇，继续切换至 4c56a6f 后旧章节全部失效。

## WK-109 移动端索引
入口为 workkit_app/infrastructure/mobile_graph.py。Kotlin、Java 和 Dart 静态引用已接入导读、源码搜索及增量刷新。在三个真实仓库核对了目标符号行号和重复扫描。缺少运行时类型推断，不应把静态关系表述为真实执行轨迹。

## 下一项 WK-110
实现个人知识导读和进行中任务的跨设备接续。复用私库加密传输，明确发布范围、版本冲突、撤销与远端项目识别规则。跨端接收时核对提交号与源文件身份，不复用旧机器的绝对路径。目前私库项目快照仅传共识，未提交代码和本机任务不会随 Git 传输。

## WK-105 验证记录
在本机以全新 Git 副本和空数据库重建索引，核对 7 篇说明中的 19 个函数定义，重复扫描无变更。浏览器已检查跨端同步与需求页。检索标题优先于正文。未在另一台实体设备操作。

## 项目中心 v2.55.0
默认打开概览。docs/PROJECT.md 的用途、已实现、业务流程、架构、尚未完成五节随 Git 更新，修改后重新索引。
