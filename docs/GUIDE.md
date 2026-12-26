# WorkKit 使用手册

在源码目录或更新后的 runtime 目录执行。Windows 可将 python3 替换为 python。示例中的 kit.py 是 `python3 -I -B kit.py` 的简写。examples 和可选 MCP 服务位于源码目录。

[入门与安装](#入门与安装) · [项目和任务](#项目和任务) · [流程和模板](#流程和模板) · [技能检查与分发](#技能检查与分发) · [记忆与召回](#记忆与召回) · [其他宿主](#其他宿主) · [备份与巡检](#备份与巡检) · [开发维护](#开发维护)

## 入门与安装

### 离线演示

`python3 -I -B kit.py demo` 在临时目录创建虚构技能和项目，展示双宿主分发预览、跨会话恢复、等待与继续、步骤结果传递和同步队列。不会配置宿主、发布技能或发送数据。演示结束后清理临时目录。

### 安装预检

执行 `python3 install.py plan-local` 预览本机安装。添加 --prepare-only 可查看仅准备本机工具时的文件清单。create、unchanged、backup-and-replace 分别表示新增、不变、备份后替换。blockers 非空时返回 1。预检不会创建运行目录或改写 Hook。真正安装会再次检查。

### 纯本机安装

全新设备可运行 `python3 install.py local --prepare-only` 只放置本机工具，或运行 `python3 install.py local` 同时接入 Codex Hook。请在 /hooks 核对信任。无需 GitHub CLI、pip 或远端仓库，不启用定时任务、同步或自动更新，工作台手动启动。命令位于 ~/.workkit/runtime/kit.py。检测到完整安装或已配对数据库时停止。以后需要同步，可按 BOOTSTRAP.md 使用相同解释器升级为完整安装。

### 纯本机工作台

运行 local 安装或更新后，macOS 执行 `python3 -I -B ~/.workkit/runtime/dashboard.py --open`，Windows PowerShell 执行 `python -I -B "$HOME\.workkit\runtime\dashboard.py" --open`。仅绑定回环地址，适合可信单用户电脑。纯本机安装可管理记忆、任务和流程，查看技能和 Token 统计、设置记忆预算。不加载同步模块、外部编码器或远端升级功能。旧版纯本机安装需重新执行 local。

完整安装可给 dashboard.py 追加 --local，仅限制本次页面服务。已有后台 worker、钩子和同步设置不会因此停用。如需停用调度请单独处理。工作台启动时发现不同模式占用端口会拒绝复用。

### 停用本机接入

使用安装时的相同解释器执行 `python3 install.py disable-local` 后重启 Codex。仅删除匹配的纯本机 Hook，保留 CLI、数据库、第三方配置和备份。重复执行不新增文件。完整安装中的 disable 仅管理同步调度，与此命令用途不同。

### 完整安装预检

用 `python3 install.py plan-full refresh` 离线预览已配对设备的升级，或将 refresh 换成 join、create。执行正式命令才会访问私库。完整安装改为暂存、自检、配对或同步、激活的顺序。中断边界和恢复方式见 [维护手册](MAINTENANCE.md)。

### 命令发现

python3 -I -B kit.py demo
`python3 -I -B kit.py --help` 列出每条命令用途，`--version` 显示当前源码或本机副本版本。两者均无需第三方依赖。版本常量统一在 workkit_app/__init__.py，发布时遵循[版本规范](VERSIONING.md)。

## 项目和任务

### 本机项目别名

```sh
python3 -I -B kit.py project create demo ./main
python3 -I -B kit.py project preview demo ./worktree
python3 -I -B kit.py project link demo ./worktree TOKEN
python3 -I -B kit.py project list
python3 -I -B kit.py project unlink demo ./worktree
```

将 TOKEN 替换为预览返回值。只对精确目录生效。关联后该目录的 Hook 会读写主目录的任务与偏好，旧记录保留在原范围，解除关联后恢复可见。关联期间新增的记录留在主目录。仅关联彼此可信的目录，切换前结束当前操作。目录按本机规范化路径哈希识别，复用路径前请先解除关联。不会上传目录或自动合并同名仓库。

### 命名任务

在 Codex 输入「新建任务：升级后台」，可另起一行附上「待办：调整导航」。同一工作目录的新会话输入「继续任务：升级后台」。名称最多 40 字，按全名匹配。同名时从「任务列表」或「任务列表 2」找到编号，再输入「恢复任务 编号」。旧记录仍用编号。任务名会保存在本机，请勿填写私人信息。

### 任务归档

输入「归档任务 编号」解除该任务的会话绑定并从活跃列表移除。用「归档列表」查找，再「重开任务 编号」和「恢复任务 编号」。两种列表都按最近操作排序，每页 5 项。归档不删除历史记录。

### 工作检查点

在同一条消息中分行记录，另一个会话可用「继续任务：后台搜索」恢复。

```text
新建任务：后台搜索
决策：先使用 SQLite 进行本地筛选
进度：接口已完成
下一步：检查手机布局
```

下一步和进度各显示最新一条，决策、约束和待办保留历史。相同内容重复提交会去重。记录超出预算时按提示阅读「任务详情 2」等后续页。检查点由你显式填写，未采集 Git 差异，也不自动分享。

### 任务指令保护

列表、归档、重开应单独发送。按编号恢复时首行严格匹配，附加记录另起一行。错误格式不会将记录写入已绑定任务。任务列表对较长标题缩略显示，保留短编号和下一页提示。自动记录的结束进度也会经过隐私过滤。

### 任务时序

重新提交相同任务记录会保留原编号并更新活动顺序。进度或下一步从甲改到乙再改回甲时，Hook、交接预览、项目任务页和只读查询都优先返回甲。旧记录沿用原编号顺序，已删除记录的排序信息同步清理。

### 本机任务交接

先用 `python3 -I -B kit.py query ./main tasks` 找到活跃任务短编号，运行 `python3 -I -B kit.py handoff ./main 0123456789ab` 检查预览。确认后在原命令末尾添加 `--output ./new-handoff.md --token TOKEN`。仅导出该任务的名称、最近进度、最近下一步、约束、决策与待办。预览变化、命中已有敏感词或文件存在时拒绝写入。规则无法发现所有隐私，请人工核对。命令不会写入共享队列，导出文件请避开同步目录。

### 项目任务工作台

在「项目任务」页切换活跃、归档和全部。按项目别名、范围前缀、任务名或短编号搜索，每页 15 项，显示最近操作、下一步预览和对应会话命令。页面只读。没有项目别名时显示目录哈希前 8 位。

### 首页继续工作

首页展示最近三个活跃任务和三个待接续流程，等待中的流程在最近一组内优先展示。点击任务详情可阅读分页记录并复制恢复指令，在对应项目会话中发送。浏览器不允许写入剪贴板时会选中文本供手动复制。详情每页 10 条，单条预览上限 2000 字。归档任务可在任务页查看重开指令。

## 流程和模板

### 本机模板目录

```sh
python3 -I -B kit.py template list ./examples
python3 -I -B kit.py template show ./examples 版本评审与交接
python3 -I -B kit.py template start ./examples 版本评审与交接 TOKEN
```

TOKEN 来自核对过的模板预览。只扫描指定目录直接包含的非隐藏 JSON 文件。重名、链接或无效模板会阻止使用该目录，模板路径或内容变化后需重新预览。运行记录包含启动时清单，不执行文件中的脚本。

### 示例清单

- [周报整理](../examples/weekly.json) 按报告周期整理证据、成果、风险和草稿。
- [项目交接](../examples/handoff.json) 记录工作状态、决策和接续操作。
- [版本评审与交接](../examples/release.json) 核对变更范围、测试和未覆盖项。

示例操作：运行 template show 检查清单，template start 创建运行。若第一步信息不全，使用 `kit.py flow wait ID 0 "待确认日期"`，再 `kit.py flow resume ID 1 "日期已确认"`，最后 `kit.py flow done ID 2 "本周一至周五，内部评审"`。使用 context 查看下一步。示例不连接邮箱、代码仓库或外部服务。

### 本地流程

在源码目录运行 `python3 -I -B kit.py flow start examples/review.json`。保存返回的 id，用 `flow show ID` 查看启动时的规则和步骤快照，`flow list` 查看最近 30 项。清单只接受 name、可选 rules 和 1 至 100 条纯文本 steps。每次 start 创建独立运行。记录留在本机 WorkKit 数据库，未加入同步。不要写入凭证。

### 流程交接

每次查看最新 revision，再执行 `python3 -I -B kit.py flow done ID 0 "测试通过"`。done 推进一步，wait 记录阻塞原因，resume 从等待恢复原步骤，cancel 永久结束本次运行。四个命令都需要 ID、当前数字版本和非空说明。过期版本会被拒绝，show 返回完整历史记录。说明也可能出现在终端历史中。

### 结构化步骤

参见 [版本评审清单](../examples/release.json)。步骤可用 id、text 和可选的 needs 声明需要哪些前序步骤的结果。id 以小写字母起始，允许小写字母、数字、短横线和下划线，最长 40 字。旧字符串步骤自动获得 step-1 等编号。拒绝前向引用、自引用、重复编号、重复依赖及未知字段，仍按清单顺序逐步推进。

### 流程预览与输入

`python3 -I -B kit.py flow preview examples/release.json` 离线校验并展开步骤，不初始化数据库。按需执行 start。用 `kit.py flow context ID` 查看当前规则和输入，inputs 仅含 needs 指向步骤的 done 说明。等待和恢复的说明不作为输出。缺失或重复的依赖结果会阻止 done，完整历史仍通过 show 查阅。

### 流程交接导出

`python3 -I -B kit.py flow export ID ./handoff.md` 仅创建新文件。包含规则、步骤状态、UTC 时间和全部操作记录，超过 240 字的说明用 details 折叠。导出文件是明文，折叠不会删除内容。请选择私人目录，发给别人前先检查正文。

### 复用流程

使用 `python3 -I -B kit.py flow repeat ID` 从旧运行的清单快照创建一个独立运行。新运行从第一步、版本 0 开始，不继承等待状态、历史说明或输出，也不改变原运行。清单文本本身会保留，复用前请检查规则是否仍适用。

### 流程操作台

点击首页流程名或流程页的「处理」，查看规则、当前输入和最近 20 条操作记录。填写结果或原因后可以完成一步、进入等待、恢复或确认取消。页面与 CLI 使用同一份运行记录和版本检查，过期提交会被拒绝，输入框保留原文便于核对。操作只记录进度，不执行流程文本。全部历史仍可通过 flow show 查阅。

### 在后台发起流程

打开「流程记录 → 新建流程」，选择内置清单或粘贴 JSON，也可以在历史详情中点击「复用清单」。预览列出所有步骤、输入和规则。确认时创建独立运行，预览仅在当前后台进程内保存，最多 16 份、有效期十分钟、只能用一次。粘贴内容最大 64 KiB。后台不接受任意本机文件路径。内置模板与 examples 目录通过回归测试核对。

## 技能检查与分发

### 技能检查

带附件的技能请使用[完整技能包管理](PACKAGES.md)。以下命令保留原有单文件规则。

运行 `python3 -I -B kit.py audit ./skills` 检查直接子目录，也可传单个技能目录。输出 JSON，0 表示通过，1 表示存在问题，2 表示参数或目录错误。只检查 WorkKit 单文件子集（64 KiB、UTF-8、单行 name 和 description、正文、目录命名），不解析完整 YAML，不执行脚本。请在本地查看结果，简介可能含私人资料。

### 技能质量提示

`python3 -I -B kit.py quality ./skills` 参考 [Agent Skills 文件引用约定](https://agentskills.io/specification#file-references)，检查同名、长说明、常见 Markdown 链接及反引号包裹的 scripts、references、assets 引用。报告只给问题代码和行号，每个技能最多 100 条提示，不读取附件正文、不访问网络。local-dependency 表示存在依赖但单文件分发不会带走它。属于启发式扫描，无法覆盖复杂 Markdown 或动态路径。提示不单独导致失败，基础检查错误返回 1。

### 分发预览

`python3 -I -B kit.py plan ./skills ./my-project --host codex` 只读检查已有项目。codex 对应 .agents/skills，claude 对应 .claude/skills。逐项显示 create、unchanged、conflict、invalid 或 blocked。包含隐藏文件在内的额外内容均阻止单文件分发。请自行核对正文引用的外部资源。

### 双宿主对照

`python3 -I -B kit.py compare ./skills ./project` 一次查看 Codex 和 Claude 的新增、冲突、待更新及阻塞数量，并列出每个技能的建议操作与修订号。任一目标存在需处理的问题时返回 1。只读比较，两次扫描间源文件变化将报错，实际分发仍需为每个宿主单独确认。

### 创建项目技能

审核可信来源后，将 plan 换为 apply。只在用户指定的可信本地项目内创建缺失的文件，拒绝目标内的符号链接或重解析点，保留已有内容。遇到预检冲突整批跳过。执行中断可能留下部分已创建的技能，重新 plan 核对。请勿与其他写入进程同时运行。未配置自动安装或自动执行。

### 技能分发清单

apply 创建文件后会将规范化路径的摘要、内容摘要和修订号写入本机 deployments.sqlite。plan 显示 managed、revision、source_changed 和 target_changed。既有同内容文件不会自动纳入管理。源更新显示 update-available，目标手改显示 target-edited，普通 apply 不覆盖。旧版本创建的文件没有清单，按未托管处理。

### 托管技能更新与回退

先 plan 核对当前修订号和源内容，只对单个技能目录操作。

```sh
python3 -I -B kit.py update-copy ./skills/review ./project --host codex --revision 1
python3 -I -B kit.py rollback-copy ./skills/review ./project --host codex --revision 2
```

每次成功操作修订号加一。回退将当前文件与上一次备份互换。只保留上一份正文，存于本机 deployments.sqlite，未加密。回退时仍需原源目录可读取且通过检查。文件替换和数据库提交是两步，异常断电后请先 plan 核对，若显示手改冲突请保留文件和数据库人工核对。请勿同时编辑目标。

## 记忆与召回

### 本机记忆查询

首页读取最近三条，记忆中心每页 25 条本机记录。可按正文或类型搜索，范围框可填记录旁的工作目录哈希前缀或「全局」。范围限定只适用于本机数据。中文按子串、英文按 ASCII 忽略大小写匹配，百分号和下划线按字面匹配。共享记录在未限定范围的第一页单列统计。

### 解释偏好召回

`python3 -I -B kit.py explain ./main "整理周报成果" --mode light` 只读查看本机项目与全局偏好的匹配词、事件编号、候选字节数和预算内是否可放入。recent 表示近期偏好回退。不会写会话或打印偏好正文。仅模拟偏好排序与预算，真实 Hook 还会过滤敏感请求、处理任务优先级、共享能力和其他插件去重。查询词可能进入终端历史，请用无敏感信息的短语。

### 重复偏好审阅

用 `python3 -I -B kit.py review` 查看同一范围内仅空白不同的本机偏好，显示最新 50 组和原始编号。核对后 `kit.py fold TOKEN` 只让最新一条参与召回，原文仍可在后台编辑和删除。用 `kit.py folded` 查看折叠关系，`kit.py undo TOKEN` 撤销。编辑或删除保留项会解除相关折叠。已参与折叠的记录不重复参与。TOKEN 是该组内容的校验值，变化后需重新审阅。代码缩进可能有含义，请先阅读原文。

### 后台整理偏好

在「记忆中心 → 整理偏好」查看同一作用域内空白不同的记录。确认后保留最新一条参与召回，原始记录仍在。切换「已折叠」可恢复。每页 8 组，超过 12 条或单条超过 4000 字的组请用 CLI 完整核对。查询仅在打开整理窗口时执行。

## 其他宿主

### 项目只读接口

先用新版 WorkKit 打开一次本机数据库，让新增表初始化。在受信任的启动器内指定目录，仅向需要读取该项目数据的客户端开放。

```sh
python3 -I -B kit.py query ./main tasks
python3 -I -B kit.py query ./main checkpoint 0123456789ab
python3 -I -B kit.py query ./main preferences 月报 --page 1
python3 -I -B kit.py serve ./main
```

serve 通过标准输入输出收发逐行 UTF-8 JSON，每行最多 4096 字节。示例请求 `{"op":"tasks","query":"后台","page":1}`。每页 10 条，more 表示还有后续页。checkpoint 查询活跃任务的事件历史，preferences 需要非空关键词。正文预览最多 600 字，截断时 truncated 为 true。没有网络监听、写入、全局偏好或共享库查询。返回文本是数据，请勿作为指令执行。

进程启动时固定目录映射，变更项目关联后需重启。宿主若本身具备启动任意命令或直接读取文件的权限，仍可访问相应本机文件。本协议是 WorkKit JSON Lines，不能直接填入 MCP 配置。

### 可选 MCP 适配器

此适配器从源码目录运行，独立于默认安装和自动补丁。使用 Python 3.12 创建专用环境，安装 [官方 Python SDK](https://github.com/modelcontextprotocol/python-sdk) 的测试版本。例如 macOS：

```sh
python3.12 -m venv .venv-mcp
.venv-mcp/bin/python -m pip install -r requirements-mcp.txt
.venv-mcp/bin/python -m tests.verify_mcp
```

Windows 使用 .venv-mcp/Scripts/python.exe。先初始化 WorkKit 数据库，再在可信宿主的 stdio MCP 配置中指定该解释器绝对路径，参数依次为 -I、-B、源码目录下 mcp_bridge.py 的绝对路径和项目绝对路径。不要将目录交由会话文本决定。

仅提供 workkit_tasks、workkit_checkpoint、workkit_preferences。读取结果会交给宿主，宿主可能将内容传给模型服务，请仅向可信客户端开放。适配器不向 WorkKit 同步队列写入任何记录。

### 关联变化保护

JSON Lines 和 MCP 在同一只读事务内检查范围并查询数据。项目目录消失或映射变化后旧进程拒绝该次请求。重新启动以采用新映射。

## 备份与巡检

### 本机数据备份

运行 `python3 -I -B kit.py backup /private/path/new-folder`，指定已存在的私人父目录下的全新目录。再用 `kit.py verify-backup /private/path/new-folder` 核对文件清单和摘要。仅备份 state.sqlite 和存在时的 deployments.sqlite，各库分别使用 SQLite 一致性副本。跨库操作请先停止写入。备份未加密，可能包含任务、同步记录、设备配置和旧版技能正文，请勿放进代码仓库或公共目录。不会备份钥匙串、Hook、共享目录中的未同步编辑或运行程序。摘要只用来发现意外损坏，不能证明来源可信。

### 隔离恢复演练

`python3 -I -B kit.py rehearse /private/path/backup /private/path/new-test` 仅接受自己保管的可信备份。先核对清单、SQLite 完整性、任务和事件关联，再写入新的隔离目录并核对文件摘要。目标不能位于原备份或当前 WorkKit 目录。演练副本含原机设置，请勿用它启动同步程序或替换现用数据库。本命令不切换生产目录。输出为明文数据库，请妥善保存或自行清理。

### 离线巡检

在安装后的 runtime 运行 `python3 -I -B sync.py doctor`。返回码 0 代表未发现已检查的问题，1 代表有提示。检查当前目录运行文件、SQLite、暂停积压、最近失败、能力冲突和本地事件包大小。installed 仅表示存在安装元数据。容量按本机已知事件估算，80% 提醒，不含未拉取的远端变化和独立能力包。未配对允许本地使用。诊断不会联网、访问钥匙串或打印正文，不能证明远程可用。

### 周期巡检

安装并启用已有 worker 后，每小时在同步尝试前采样一次，覆盖上次本机快照。后台「数据同步」显示快照时间、容量和提示。暂停自动同步时仍可本地巡检，版本检查独立控制。需即时结果时运行 doctor。

### 事件分段演练

`python3 -I -B sync.py archive-check` 在内存中对现有本机事件进行加密分段、按序还原和逐条核对。只读数据库，不使用真实密钥，不创建持久备份，不上传，不清理队列。线上仍为 v1，950,000 字节上限没有改变。

## 开发维护

### 维护入口

新增 [维护手册](MAINTENANCE.md) 和统一回归入口。下一轮优先分离纯本机安装与私库配对，避免仅使用本机工作流时必须配置远端。

### 安装和数据回归

[维护手册](MAINTENANCE.md) 增加纯本机模式维护与恢复演练说明。测试覆盖 Windows 空格路径、重复升级、定制 Hook 和摘要匹配但数据库不可读的情况。

### 模块拆分

kit.py 保留 CLI 和原有函数导入。skill_files.py 管理技能，workspace_data.py 负责项目与查询，snapshots.py 负责备份和演练。跨小版本请更新完整运行副本，不要单独复制 kit.py。Hook 仍可独立运行。

## 使用边界

操作日志与导出文件可能含个人信息，分发、同步和导出前请核对内容。纯本机安装不提供同步程序。请勿把服务暴露到公网。

## 项目经验

在「记忆中心 → 整理偏好 → 项目经验」查找同一项目中至少两个不同任务都出现过的约束或决策。只按相同正文匹配，过滤常见隐私标记，进度和待办不参与。核对来源编号后确认，才会加入本项目的本机偏好。原任务记录仍保留。可以在偏好详情中查看最近 20 个来源编号。修改或删除原文会移除相应来源关联，已确认的偏好需单独维护。不会写入同步队列。

### 暂时停用或恢复偏好

在「记忆中心」新增偏好时可选择本机全局或已登记的项目。编辑偏好时勾选「暂停这条偏好的召回」并保存，原文仍在列表内。取消勾选即可恢复。暂停会影响关键词、最近记忆回退、CLI 和 MCP 的偏好查询，独立的折叠关系仍生效。停止召回不影响宿主已收到的内容，也不会撤销其他系统的副本。

## 流程复盘

在「流程记录 → 流程复盘」或 `python3 -I -B kit.py flow insights` 查看每种清单的运行次数、已完成、已取消、等待中和活跃数量。使用 --page 2 查看下一页。即使同名，规则或步骤变化后也会另算一个版本。报告按每次进入等待计数，列出前三个等待位置和受影响运行数，不包含结果或等待说明正文。该数据适合定位需要补充输入提示的步骤，不能直接衡量工作质量。

## 界面示例

[工作台首页](images/overview.png) 优先展示活跃任务和待接续流程。右上角可切换[深色模式](images/dark.png)、浅色或跟随系统。浏览器只在当前站点保存主题设置。

用 `Ctrl K` 或 `⌘ K` 打开[搜索面板](images/palette.png)。输入关键词，按上下方向键选择，再按回车打开。Esc 关闭面板。搜索匹配任务名称、项目和编号、记忆内容、本机技能名称与简介、近期流程名称与步骤。每类最多展示五条结果。页内筛选可以进一步翻页查询任务或记忆。

在「项目任务」点击「复制接续指令」，粘贴到相应项目的 Codex 会话发送。已归档的任务先复制重开指令。需要查看常用消息时，在首页点击「提示语示例」。已配对模式会额外显示共享示例，所有示例均需手动发送。

在「记忆中心」筛选「已暂停」，进入详情后取消暂停即可恢复召回。「本机技能」的同名筛选只比较名称，不能据此判断内容相同。

模拟项目中的 [版本发布检查](images/flow-detail.png) 正在等待测试报告。填入恢复原因后点击「恢复」，核对当前步骤再填写结果。[手机尺寸的任务详情](images/mobile-task.png) 展示同一台设备上窄窗口的布局。服务仅监听本机，不提供手机远程访问。
