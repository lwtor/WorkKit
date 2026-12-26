# WorkKit

在本机管理 AI 助手的技能、项目记忆和工作流程。Codex 通过 Hook 接入，其他可信宿主可用只读 CLI、JSON Lines 或可选 MCP 适配器。跨设备同步只传主动登记的内容。

[路线图](ROADMAP.md) · [安装与配对](BOOTSTRAP.md) · [维护和测试](MAINTENANCE.md) · [技能、流程与项目命令](#本地工具箱)

## 先试一次

在源码仓库根目录运行。macOS 使用 python3，Windows 可用 python。以下命令无需登录、安装依赖、修改宿主配置或初始化数据库。

```sh
python3 -I -B kit.py demo
python3 -I -B kit.py --help
python3 -I -B kit.py flow preview examples/release.json
```

想保存工作进度时，把 preview 改成 start。记下返回的 id 和 revision，再运行 `python3 -I -B kit.py flow context ID` 查看当前任务。数据默认留在 ~/.workkit。

|想完成的事|入口|写入范围|
|---|---|---|
|检查和分发技能|kit.py audit、plan、apply|显式 apply 后创建项目文件和本机清单|
|切换工作目录|kit.py project preview、link|本机路径映射|
|恢复工作|Codex「任务列表」「继续任务：名称」|本机任务与会话绑定|
|控制流程|kit.py flow start、done、wait、resume|本机运行和操作日志|
|解释记忆|kit.py explain、review|只读，明确 fold 才改变召回|
|连接第三方宿主|kit.py query、serve 或 mcp_bridge.py|只读，结果交给调用方|
|监测容量|sync.py doctor、archive-check|只读，不写私库|

## 一句话安装

**仅本机使用**可直接运行 `python3 install.py local`，无需 GitHub 配对。下方指令适用于需要同步的完整安装。

> 请按 https://github.com/lwtor/WorkKit/blob/main/BOOTSTRAP.md 在这台电脑安装 WorkKit，接入 Codex 和我自己的 GitHub 私库，只同步我明确标记的内容。

[完整安装步骤](BOOTSTRAP.md) · Python 3.11 至 3.13、Git、GitHub CLI、Codex。首次 GitHub 登录、钩子信任及新设备配对由用户本人完成。

## 本机管理后台

已安装的旧版本请先阅读 [升级说明](MAINTENANCE.md)。安装之后在终端启动网页服务：

~~~powershell
# Windows PowerShell
python -I -B "$HOME\.workkit\runtime\dashboard.py" --open
~~~

~~~sh
# macOS
python3 -I -B ~/.workkit/runtime/dashboard.py --open
~~~

地址为 http://127.0.0.1:18321/ 。服务只绑定本机，前台启动时按 Ctrl+C 停止，重启电脑后需重新启动。仅供可信单用户电脑使用，其他本机进程也可能访问页面，不要经代理转发到公网。请求校验 Host、来源和会话令牌。后台不会显示恢复密钥。

- 概览与记忆中心提供本地偏好、任务记录与共享交接的搜索和维护。修改或删除 WorkKit 记录不改变宿主对话和 Hindsight 的独立存储。
- 能力库管理 Skill、规则、流程、冲突与撤销。本机 Skills 区分用户、系统、Agents 和插件缓存。缓存不表示已启用。编辑本机用户技能会做备份，只在明确指定时分享。
- 设备页默认不发送设备身份。开启登记后，别名、系统和粗略活跃时间加入加密私库。关掉登记不是密钥撤销；断网期间显示为上次记录。同步页支持手动同步和暂停后台数据传输。
- 更新页可管理兼容补丁、自动检查和可用备份。更新后重新启动网页进程。签名清单涵盖页面、服务程序和统计模块。
- Token 页按本机时区读取近 30 天 Codex 的 sessions 日志，过滤重复累计快照，展示模型记录的输入、输出、缓存输入和推理用量。结果仅覆盖本机可见记录，可能包括派生会话，不能用作账单。插件注入在有 tiktoken 时按 o200k_base 估算，否则显示字节数。若需该可选功能，请在本机运行 python -m pip install --target "$HOME/.workkit/runtime/.webdeps" tiktoken 。首次使用可能下载词表，统计程序不上传对话。

## 使用

| 单独发送的消息 | 作用 |
|---|---|
| 月报默认先写业务成果 | 当前项目本机偏好 |
| 全局记住：日报先写风险 | 本机跨目录偏好 |
| 共享偏好 月报：月报先写成果和风险 | 以“月报”为名跨设备共享 |
| 共享交接 需求评审：已确认范围，下一步核实时间 | 可通过“继续需求评审”恢复交接 |
| 取消共享 需求评审 | 新增撤销记录，其他设备下次同步后不再召回 |
| 只用本次提供的内容 | 此条消息跳过 WorkKit 记忆 |

共享指令只能占一行，名称 1–40 字，正文 1–300 字。同名条目跨类型共用一个位置。修改时重新发送同名指令。收到并发冲突提示后，在本机终端用 review 核对，再重新发送最终版本。撤销不能抹除其他设备已下载的内容、历史上下文和 Git 历史。普通对话、以往的记忆和未主动分享的文件不会作为跨设备数据上传。独立的 Hindsight 插件有自己的留存规则。

任务可以分别记录“约束：必须支持离线”“待办：验证断网恢复”“进度：已完成第一阶段”。在同一工作目录说“继续上次任务”，长记录按提示分轮读取。P1 跨设备只传主动分享的简短交接和偏好，任务明细仍在本机。

## P1.1 · 能力库

在已配对的设备上使用安装目录的 sync.py。Windows PowerShell 示例：

~~~powershell
$wk = "$HOME\.workkit\runtime\sync.py"
python -I -B $wk share skill/monthly "D:\approved\monthly\SKILL.md" --follow
python -I -B $wk share rule/global "D:\approved\writing.md"
python -I -B $wk share workflow/report "D:\approved\report.md"
python -I -B $wk sync
python -I -B $wk library
~~~

macOS 将 python -I -B $wk 替换为 python3 -I -B ~/.workkit/runtime/sync.py 并使用对应本机路径。每条 share 只登记指定的 Markdown 文件，技能目录只取 SKILL.md。名称使用小写字母、数字、中文、短横线或下划线。选用 --follow 后，该设备还会跟踪源文件改动，包含未来编辑的内容；本机原文件不会被远端改写。detach skill/monthly 解除跟踪，unshare skill/monthly 跨设备撤销。

默认直接编辑以下共享副本，已登记条目随后台轮询双向同步：

- ~/.workkit/shared/skills/monthly/SKILL.md
- ~/.workkit/shared/rules/global.md
- ~/.workkit/shared/workflows/report.md

手动复制未登记文件不会自动上传。每个文件最多 64 KiB，独立能力密文上限 950,000 字节。仅分享可独立使用的文字版技能、规则和流程；不传递代码、附件、密钥、项目配置等依赖，不自动安装到宿主原生目录或执行脚本。若源文件与本机共享副本同时变化，先 detach，再核对并合并。直接删除副本不会删除远端，撤销请用 unshare。历史密文与本机备份可能仍存在。

在 Codex 中说“使用 workflow/report”或“使用 skill/monthly”。也可以在文件前 1500 字内单独写一行 workkit-triggers: 生成周报,周报总结。按名称或触发短语召回，规则 rule/global 作为普通请求的通用候选。钩子按预算提供摘要与长文件路径；完整执行依赖 Agent 有权限读取该路径。冲突时停止注入，使用 resolve rule/global show 查看差异，再选 resolve rule/global local 或 resolve rule/global remote。

## 自动升级

后台每天检查 GitHub 最新稳定 Release，使用内置公钥验证签名和固定文件清单，拒绝降级、跨小版本和依赖变更。失败时保留原版本或恢复备份。更新对象是已安装的运行副本，不会改动源码工作树、私人数据或其他插件。以下命令均接在安装版 sync.py 后面：

- status 查看版本、自动升级开关、上次检查时间和冲突数。
- update 立即检查并应用兼容更新。pause 和 resume 暂停或恢复升级，不影响同步。
- rollback 回到最近一次自动升级前的运行副本并暂停自动升级。
- P1 或更旧的设备需先从源码执行一次 python install.py refresh。全新设备遵循 BOOTSTRAP.md。

## 运维

以下命令从源码目录运行。macOS 将 python 换为 python3，Windows PowerShell 使用 "$HOME\.workkit\runtime\sync.py" 替代下方脚本路径。

~~~sh
python -I -B ~/.workkit/runtime/sync.py status
python -I -B ~/.workkit/runtime/sync.py sync
python -I -B ~/.workkit/runtime/sync.py review
python install.py disable
python install.py enable
~~~

status 返回私库、最近成功时间（Unix 秒）、未上传数量、冲突名和最近错误类型。review 在本机显示解密数据，请勿将输出贴入公开位置。sync 立即重试。disable 停止自动任务，保留数据和本机钩子。升级通用代码时先审阅来源，再 git pull --ff-only 和 python install.py refresh。安装后启用同一小版本内的签名补丁自动升级。

## 边界与安全

- 默认每两分钟尝试一次。离线、睡眠、未登录或 GitHub 限流时允许延迟。私库可见性与仓库 ID 不匹配则拒绝同步。两端发生竞态使用 GitHub 文件 SHA 条件更新，冲突重读，保留不同分支。同一版本只导入一次。
- 本机 SQLite 位于用户目录 .workkit，本机数据不加密。远端只写 workkit-v1.enc，使用 cryptography 的 Fernet 和系统凭据库。元数据如提交时间与文件大小仍可见。请备份恢复码并保护所有配对设备。密钥丢失且无可用设备时无法恢复。目前不提供自动密钥轮换。
- 密文包含追加式事件，最大 950,000 字节。达到限制时拒绝覆盖、保留队列，需另行归档。避免上传公司受限信息和敏感数据。该版本仅支持小型文本，不支持附件、云端全文归档或跨端执行脚本。
- 安装器保留旧钩子与备份；已有定制路径会停止并提示检查。Windows 使用任务计划程序，macOS 使用用户 LaunchAgent，可能需要系统钥匙串授权。首次登录系统前不会运行。

## 开发验证

运行 python -m pip install -r requirements.txt 、python verify_sync.py 和 python verify_p11.py。测试使用临时目录和内存远端。不要对正式私库执行 --live，该选项写入虚构事件和撤销记录，保留密文历史。

## 本地工具箱

[路线与验收](ROADMAP.md) · 在源码目录或刷新后的 runtime 目录执行。Windows 可将 python3 替换为 python。

运行 `python3 -I -B kit.py audit ./skills` 检查直接子目录，也可传单个技能目录。输出 JSON，0 表示通过，1 表示存在问题，2 表示参数或目录错误。只检查 WorkKit 单文件子集（64 KiB、UTF-8、单行 name 和 description、正文、目录命名），不解析完整 YAML，不执行脚本。请在本地查看结果，简介可能含私人资料。

本轮决定：分发前需要额外识别附件和目标差异，检查通过不等于可独立分发。

### 1.3.1 分发预览

`python3 -I -B kit.py plan ./skills ./my-project --host codex` 只读检查已有项目。codex 对应 .agents/skills，claude 对应 .claude/skills。逐项显示 create、unchanged、conflict、invalid 或 blocked。包含隐藏文件在内的额外内容均阻止单文件分发。请自行核对正文引用的外部资源。

本轮决定：写入时重新计算预览，整批存在已知冲突就不开始创建。

### 1.3.2 创建项目技能

审核可信来源后，将 plan 换为 apply。只在用户指定的可信本地项目内创建缺失的文件，拒绝目标内的符号链接或重解析点，保留已有内容。遇到预检冲突整批跳过。执行中断可能留下部分已创建的技能，重新 plan 核对。请勿与其他写入进程同时运行。未配置自动安装或自动执行。

本轮决定：流程引擎使用独立本地数据，不从分发目录加载可执行代码。

### 1.4.0 本地流程

在源码目录运行 `python3 -I -B kit.py flow start examples/review.json`。保存返回的 id，用 `flow show ID` 查看启动时的规则和步骤快照，`flow list` 查看最近 30 项。清单只接受 name、可选 rules 和 1 至 100 条纯文本 steps。每次 start 创建独立运行。记录留在本机 WorkKit 数据库，未加入同步。不要写入凭证。

本轮决定：推进时要求提供看到的 revision，防止两个窗口重复完成同一步。

### 1.4.1 流程交接

每次查看最新 revision，再执行 `python3 -I -B kit.py flow done ID 0 "测试通过"`。done 推进一步，wait 记录阻塞原因，resume 从等待恢复原步骤，cancel 永久结束本次运行。四个命令都需要 ID、当前数字版本和非空说明。过期版本会被拒绝，show 返回完整历史记录。说明也可能出现在终端历史中。

本轮决定：后台单独展示待接续和已结束两组，避免较早的等待项被已完成项淹没。

### 1.4.2 流程记录

后台打开「流程记录」查看待接续与最近结束的运行，各显示 15 项。最近记录预览最多 180 字。更新后刷新页面。测试时可选装 Playwright 并设置 WORKKIT_BROWSER=chrome 执行 verify_browser.py smoke。

本轮决定：流程保持独立，下一轮给已有 Codex 任务增加可读名称，保留旧任务编号。

### 1.5.0 命名任务

在 Codex 输入「新建任务：升级后台」，可另起一行附上「待办：调整导航」。同一工作目录的新会话输入「继续任务：升级后台」。名称最多 40 字，按全名匹配。同名时从「任务列表」或「任务列表 2」找到编号，再输入「恢复任务 编号」。旧记录仍用编号。任务名会保存在本机，请勿填写私人信息。

本轮决定：任务列表按最近活动排序，归档时同时解除已有会话绑定。

### 1.5.1 任务归档

输入「归档任务 编号」解除该任务的会话绑定并从活跃列表移除。用「归档列表」查找，再「重开任务 编号」和「恢复任务 编号」。两种列表都按最近操作排序，每页 5 项。归档不删除历史记录。

本轮决定：检查点复用原有事件表，以便在同一记忆中心编辑与删除，恢复时优先给出最近的下一步。

### 1.5.2 工作检查点

在同一条消息中分行记录，另一个会话可用「继续任务：后台搜索」恢复。

```text
新建任务：后台搜索
决策：先使用 SQLite 进行本地筛选
进度：接口已完成
下一步：检查手机布局
```

下一步和进度各显示最新一条，决策、约束和待办保留历史。相同内容重复提交会去重。记录超出预算时按提示阅读「任务详情 2」等后续页。检查点由你显式填写，未采集 Git 差异，也不自动分享。

本轮决定：把后台搜索移到 SQLite，避免工作记录增加时每次刷新都传输全部正文。

### 1.6.0 本机记忆查询

首页读取最近三条，记忆中心每页 25 条本机记录。可按正文或类型搜索，范围框可填记录旁的工作目录哈希前缀或「全局」。范围限定只适用于本机数据。中文按子串、英文按 ASCII 忽略大小写匹配，百分号和下划线按字面匹配。共享记录在未限定范围的第一页单列统计。

本轮决定：先支持同一范围内的重复偏好审阅，避免自动合并不同任务的相似约束。

### 1.6.1 重复偏好审阅

用 `python3 -I -B kit.py review` 查看同一范围内仅空白不同的本机偏好，显示最新 50 组和原始编号。核对后 `kit.py fold TOKEN` 只让最新一条参与召回，原文仍可在后台编辑和删除。用 `kit.py folded` 查看折叠关系，`kit.py undo TOKEN` 撤销。编辑或删除保留项会解除相关折叠。已参与折叠的记录不重复参与。TOKEN 是该组内容的校验值，变化后需重新审阅。代码缩进可能有含义，请先阅读原文。

本轮决定：在扩大同步数据之前，先提供只读健康检查和本地积压提示。

### 1.7.0 离线巡检

在安装后的 runtime 运行 `python3 -I -B sync.py doctor`。返回码 0 代表未发现已检查的问题，1 代表有提示。检查当前目录运行文件、SQLite、暂停积压、最近失败、能力冲突和本地事件包大小。installed 仅表示存在安装元数据。容量按本机已知事件估算，80% 提醒，不含未拉取的远端变化和独立能力包。未配对允许本地使用。诊断不会联网、访问钥匙串或打印正文，不能证明远程可用。

本轮决定：后台不必每两分钟都做完整巡检，按小时保存最近一次本机结果。

### 1.7.1 周期巡检

安装并启用已有 worker 后，每小时在同步尝试前采样一次，覆盖上次本机快照。后台「数据同步」显示快照时间、容量和提示。暂停自动同步时仍可本地巡检，版本检查独立控制。需即时结果时运行 doctor。

本轮决定：目录关联必须显式选择，先提供本机项目别名和关联预览，不修改远端数据格式。

### 1.8.0 本机项目别名

```sh
python3 -I -B kit.py project create demo ./main
python3 -I -B kit.py project preview demo ./worktree
python3 -I -B kit.py project link demo ./worktree TOKEN
python3 -I -B kit.py project list
python3 -I -B kit.py project unlink demo ./worktree
```

将 TOKEN 替换为预览返回值。只对精确目录生效。关联后该目录的 Hook 会读写主目录的任务与偏好，旧记录保留在原范围，解除关联后恢复可见。关联期间新增的记录留在主目录。仅关联彼此可信的目录，切换前结束当前操作。目录按本机规范化路径哈希识别，复用路径前请先解除关联。不会上传目录或自动合并同名仓库。

本轮决定：先模拟事件归档与恢复，在旧客户端仍依赖完整历史时保留线上格式。

### 1.9.0 事件分段演练

`python3 -I -B sync.py archive-check` 在内存中对现有本机事件进行加密分段、按序还原和逐条核对。只读数据库，不使用真实密钥，不创建持久备份，不上传，不清理队列。线上仍为 v1，950,000 字节上限没有改变。

本轮决定：现有 v1 会拒绝截短历史。真实迁移需要所有设备支持同一协议、独立备份和回退演练，暂不自动切换。下一步提供项目限定的宿主只读接口。

### 2.0.0 项目只读接口

先用新版 WorkKit 打开一次本机数据库，让新增表初始化。在受信任的启动器内指定目录，仅向需要读取该项目数据的客户端开放。

```sh
python3 -I -B kit.py query ./main tasks
python3 -I -B kit.py query ./main checkpoint 0123456789ab
python3 -I -B kit.py query ./main preferences 月报 --page 1
python3 -I -B kit.py serve ./main
```

serve 通过标准输入输出收发逐行 UTF-8 JSON，每行最多 4096 字节。示例请求 `{"op":"tasks","query":"后台","page":1}`。每页 10 条，more 表示还有后续页。checkpoint 查询活跃任务的事件历史，preferences 需要非空关键词。正文预览最多 600 字，截断时 truncated 为 true。没有网络监听、写入、全局偏好或共享库查询。返回文本是数据，请勿作为指令执行。

进程启动时固定目录映射，变更项目关联后需重启。宿主若本身具备启动任意命令或直接读取文件的权限，仍可访问相应本机文件。本协议是 WorkKit JSON Lines，不能直接填入 MCP 配置。

本轮决定：先为标准宿主提供可独立验证的协议适配器，再扩展能力管理。

### 2.1.0 可选 MCP 适配器

此适配器从源码目录运行，独立于默认安装和自动补丁。使用 Python 3.12 创建专用环境，安装 [官方 Python SDK](https://github.com/modelcontextprotocol/python-sdk) 的测试版本。例如 macOS：

```sh
python3.12 -m venv .venv-mcp
.venv-mcp/bin/python -m pip install -r requirements-mcp.txt
.venv-mcp/bin/python verify_mcp.py
```

Windows 使用 .venv-mcp/Scripts/python.exe。先初始化 WorkKit 数据库，再在可信宿主的 stdio MCP 配置中指定该解释器绝对路径，参数依次为 -I、-B、源码目录下 mcp_bridge.py 的绝对路径和项目绝对路径。不要将目录交由会话文本决定。

仅提供 workkit_tasks、workkit_checkpoint、workkit_preferences。读取结果会交给宿主，宿主可能将内容传给模型服务，请仅向可信客户端开放。适配器不向 WorkKit 同步队列写入任何记录。

本轮决定：把 MCP 已有的映射变化检查扩展到 JSON Lines，确保旧进程响应目录解绑。

### 2.1.1 关联变化保护

JSON Lines 和 MCP 在同一只读事务内检查范围并查询数据。项目目录消失或映射变化后旧进程拒绝该次请求。重新启动以采用新映射。

本轮决定：跨宿主只读访问已打通，下一步为串行流程增加显式输入依赖和启动前校验。

### 2.2.0 结构化步骤

参见 [版本评审清单](examples/release.json)。步骤可用 id、text 和可选的 needs 声明需要哪些前序步骤的结果。id 以小写字母起始，允许小写字母、数字、短横线和下划线，最长 40 字。旧字符串步骤自动获得 step-1 等编号。拒绝前向引用、自引用、重复编号、重复依赖及未知字段，仍按清单顺序逐步推进。

本轮决定：把步骤所需上下文从完整审计日志中分离，以便仅提供必读规则与已声明输入。

### 2.2.1 流程预览与输入

`python3 -I -B kit.py flow preview examples/release.json` 离线校验并展开步骤，不初始化数据库。按需执行 start。用 `kit.py flow context ID` 查看当前规则和输入，inputs 仅含 needs 指向步骤的 done 说明。等待和恢复的说明不作为输出。缺失或重复的依赖结果会阻止 done，完整历史仍通过 show 查阅。

本轮决定：为需要交接全部历史的场景增加独立导出，避免默认上下文膨胀。

### 2.2.2 流程交接导出

`python3 -I -B kit.py flow export ID ./handoff.md` 仅创建新文件。包含规则、步骤状态、UTC 时间和全部操作记录，超过 240 字的说明用 details 折叠。导出文件是明文，折叠不会删除内容。请选择私人目录，发给别人前先检查正文。

本轮决定：为项目技能补齐分发记录，继续保留未托管文件的保护。

### 2.3.0 技能分发清单

apply 创建文件后会将规范化路径的摘要、内容摘要和修订号写入本机 deployments.sqlite。plan 显示 managed、revision、source_changed 和 target_changed。既有同内容文件不会自动纳入管理。源更新显示 update-available，目标手改显示 target-edited，普通 apply 不覆盖。旧版本创建的文件没有清单，按未托管处理。

本轮决定：更新和回退都要求指定单个技能、核对修订号并验证目标未被手工修改。

### 2.3.1 托管技能更新与回退

先 plan 核对当前修订号和源内容，只对单个技能目录操作。

```sh
python3 -I -B kit.py update-copy ./skills/review ./project --host codex --revision 1
python3 -I -B kit.py rollback-copy ./skills/review ./project --host codex --revision 2
```

每次成功操作修订号加一。回退将当前文件与上一次备份互换。只保留上一份正文，存于本机 deployments.sqlite，未加密。回退时仍需原源目录可读取且通过检查。文件替换和数据库提交是两步，异常断电后请先 plan 核对，若显示手改冲突请保留文件和数据库人工核对。请勿同时编辑目标。

本轮决定：把项目、活跃任务和归档任务加入工作台，保持后台查询只读。

### 2.4.0 项目任务工作台

在「项目任务」页切换活跃、归档和全部。按项目别名、范围前缀、任务名或短编号搜索，每页 15 项，显示最近操作、下一步预览和对应会话命令。页面只读。没有项目别名时显示目录哈希前 8 位。

本轮决定：补充偏好匹配解释和预算预览，帮助判断工作上下文的来源。

### 2.4.1 解释偏好召回

`python3 -I -B kit.py explain ./main "整理周报成果" --mode light` 只读查看本机项目与全局偏好的匹配词、事件编号、候选字节数和预算内是否可放入。recent 表示近期偏好回退。不会写会话或打印偏好正文。仅模拟偏好排序与预算，真实 Hook 还会过滤敏感请求、处理任务优先级、共享能力和其他插件去重。查询词可能进入终端历史，请用无敏感信息的短语。

本轮决定：收拢入口和维护文档，检查多轮升级后的兼容性，并统一回归命令。

### 2.5.0 维护入口

新增 [维护手册](MAINTENANCE.md) 和统一回归入口。下一轮优先分离纯本机安装与私库配对，避免仅使用本机工作流时必须配置远端。

### 2.6.0 纯本机安装

全新设备可运行 `python3 install.py local --prepare-only` 只放置本机工具，或运行 `python3 install.py local` 同时接入 Codex Hook。请在 /hooks 核对信任。无需 GitHub CLI、pip 或远端仓库，不启用定时任务、同步或自动更新，工作台手动启动。命令位于 ~/.workkit/runtime/kit.py。检测到完整安装或已配对数据库时停止。以后需要同步，可按 BOOTSTRAP.md 使用相同解释器升级为完整安装。

本轮决定：在实际写入前增加本机安装预检，明确列出潜在钩子冲突。

### 2.6.1 安装预检

执行 `python3 install.py plan-local` 预览本机安装。添加 --prepare-only 可查看仅准备 CLI 时的文件清单。create、unchanged、backup-and-replace 分别表示新增、不变、备份后替换。blockers 非空时返回 1。预检不会创建运行目录或改写 Hook。真正安装会再次检查。

本轮决定：停用本机 Hook 时复用相同的精确匹配，遇到自定义配置保持原样。

### 2.6.2 停用本机接入

使用安装时的相同解释器执行 `python3 install.py disable-local` 后重启 Codex。仅删除匹配的纯本机 Hook，保留 CLI、数据库、第三方配置和备份。重复执行不新增文件。完整安装中的 disable 仅管理同步调度，与此命令用途不同。

本轮决定：下一步为保留下来的本机数据库提供独立备份与恢复演练。

### 2.7.0 本机数据备份

运行 `python3 -I -B kit.py backup /private/path/new-folder`，指定已存在的私人父目录下的全新目录。再用 `kit.py verify-backup /private/path/new-folder` 核对文件清单和摘要。仅备份 state.sqlite 和存在时的 deployments.sqlite，各库分别使用 SQLite 一致性副本。跨库操作请先停止写入。备份未加密，可能包含任务、同步记录、设备配置和旧版技能正文，请勿放进代码仓库或公共目录。不会备份钥匙串、Hook、共享目录中的未同步编辑或运行程序。摘要只用来发现意外损坏，不能证明来源可信。

本轮决定：演练仅输出到新的隔离目录，不提供覆盖正在使用的数据目录的命令。

### 2.7.1 隔离恢复演练

`python3 -I -B kit.py rehearse /private/path/backup /private/path/new-test` 仅接受自己保管的可信备份。先核对清单、SQLite 完整性、任务和事件关联，再写入新的隔离目录并核对文件摘要。目标不能位于原备份或当前 WorkKit 目录。演练副本含原机设置，请勿用它启动同步程序或替换现用数据库。本命令不切换生产目录。输出为明文数据库，请妥善保存或自行清理。

本轮决定：备份面向全库恢复，单个任务的交接应由独立的内容预览完成。

### 2.8.0 本机任务交接

先用 `python3 -I -B kit.py query ./main tasks` 找到活跃任务短编号，运行 `python3 -I -B kit.py handoff ./main 0123456789ab` 检查预览。确认后在原命令末尾添加 `--output ./new-handoff.md --token TOKEN`。仅导出该任务的名称、最近进度、最近下一步、约束、决策与待办。预览变化、命中已有敏感词或文件存在时拒绝写入。规则无法发现所有隐私，请人工核对。命令不会写入共享队列，导出文件请避开同步目录。

本轮决定：任务交接保留当前工作，重复流程则只需要复制定义，不应复制结果。

### 2.8.1 复用流程

使用 `python3 -I -B kit.py flow repeat ID` 从旧运行的清单快照创建一个独立运行。新运行从第一步、版本 0 开始，不继承等待状态、历史说明或输出，也不改变原运行。清单文本本身会保留，复用前请检查规则是否仍适用。

本轮决定：复查安装路径与重复升级，核实 Windows 和 macOS 远端回归。

### 2.9.0 安装和数据回归

[维护手册](MAINTENANCE.md) 增加纯本机模式维护与恢复演练说明。测试覆盖 Windows 空格路径、重复升级、定制 Hook 和摘要匹配但数据库不可读的情况。

本轮决定：在扩展更多能力前拆分命令模块，并增加单一入口的兼容测试。

### 2.10.0 模块拆分

kit.py 保留 CLI 和原有函数导入。skill_files.py 管理技能，workspace_data.py 负责项目与查询，snapshots.py 负责备份和演练。跨小版本请更新完整运行副本，不要单独复制 kit.py。Hook 仍可独立运行。

本轮决定：下一版统一命令行帮助与版本查询，使纯本机模式无需导入第三方包也能确认版本。

### 2.10.1 命令发现

python3 -I -B kit.py demo
`python3 -I -B kit.py --help` 列出每条命令用途，`--version` 显示当前源码或本机副本版本。两者均无需第三方依赖。版本常量统一在 workkit.VERSION，签名升级模块沿用 upgrade.VERSION 导出。

本轮决定：补技能资源检查，特别关注文档中存在但分发后不可用的本地依赖。

### 2.11.0 技能质量提示

`python3 -I -B kit.py quality ./skills` 参考 [Agent Skills 文件引用约定](https://agentskills.io/specification#file-references)，检查同名、长说明、常见 Markdown 链接及反引号包裹的 scripts、references、assets 引用。报告只给问题代码和行号，每个技能最多 100 条提示，不读取附件正文、不访问网络。local-dependency 表示存在依赖但单文件分发不会带走它。属于启发式扫描，无法覆盖复杂 Markdown 或动态路径。提示不单独导致失败，基础检查错误返回 1。

本轮决定：增加两种宿主的一次性只读对照，保留逐宿主显式写入。

### 2.11.1 双宿主对照

`python3 -I -B kit.py compare ./skills ./project` 一次查看 Codex 和 Claude 的新增、冲突、待更新及阻塞数量，并列出每个技能的建议操作与修订号。任一目标存在需处理的问题时返回 1。只读比较，两次扫描间源文件变化将报错，实际分发仍需为每个宿主单独确认。

本轮决定：可复用流程也应提供按名称查找入口，启动前明确来源。

### 2.12.0 本机模板目录

```sh
python3 -I -B kit.py template list ./examples
python3 -I -B kit.py template show ./examples 版本评审与交接
python3 -I -B kit.py template start ./examples 版本评审与交接 TOKEN
```

TOKEN 来自核对过的模板预览。只扫描指定目录直接包含的非隐藏 JSON 文件。重名、链接或无效模板会阻止使用该目录，模板路径或内容变化后需重新预览。运行记录包含启动时清单，不执行文件中的脚本。

本轮决定：增加办公与项目交接案例，用完整模拟执行检验模板输入依赖。

### 2.12.1 示例清单

- [周报整理](examples/weekly.json) 按报告周期整理证据、成果、风险和草稿。
- [项目交接](examples/handoff.json) 记录工作状态、决策和接续操作。
- [版本评审与交接](examples/release.json) 核对变更范围、测试和未覆盖项。

示例操作：运行 template show 检查清单，template start 创建运行。若第一步信息不全，使用 `kit.py flow wait ID 0 "待确认日期"`，再 `kit.py flow resume ID 1 "日期已确认"`，最后 `kit.py flow done ID 2 "本周一至周五，内部评审"`。使用 context 查看下一步。示例不连接邮箱、代码仓库或外部服务。

本轮决定：优先修复误写任务命令回落到当前绑定和小预算截断列表的情况。

### 2.13.0 任务指令保护

列表、归档、重开应单独发送。按编号恢复时首行严格匹配，附加记录另起一行。错误格式不会将记录写入已绑定任务。任务列表对较长标题缩略显示，保留短编号和下一页提示。自动记录的结束进度也会经过隐私过滤。

本轮决定：修复 A → B → A 的进度序列，保持旧事件编号稳定。

### 2.13.1 任务时序

重新提交相同任务记录会保留原编号并更新活动顺序。进度或下一步从甲改到乙再改回甲时，Hook、交接预览、项目任务页和只读查询都优先返回甲。旧记录沿用原编号顺序，已删除记录的排序信息同步清理。

本轮决定：通过一个自包含示例把技能检查、任务恢复和流程步骤串起来。

### 2.14.0 离线演示

`python3 -I -B kit.py demo` 在临时目录创建虚构技能和项目，展示双宿主分发预览、跨会话恢复、等待与继续、步骤结果传递和同步队列。不会配置宿主、发布技能或发送数据。演示结束后清理临时目录。

本轮决定：下一轮以真实用户路径验证安装、工作台和流程，并优先修复实际暴露的缺陷。

### 2.15.0 首页继续工作

首页展示最近三个活跃任务和三个待接续流程，等待中的流程在最近一组内优先展示。点击任务详情可阅读分页记录并复制恢复指令，在对应项目会话中发送。浏览器不允许写入剪贴板时会选中文本供手动复制。详情每页 10 条，单条预览上限 2000 字。归档任务可在任务页查看重开指令。

本轮决定：将流程详情和推进动作放进同一对话框，手机上无需手动输入运行编号。

### 2.16.0 流程操作台

点击首页流程名或流程页的「处理」，查看规则、当前输入和最近 20 条操作记录。填写结果或原因后可以完成一步、进入等待、恢复或确认取消。页面与 CLI 使用同一份运行记录和版本检查，过期提交会被拒绝，输入框保留原文便于核对。操作只记录进度，不执行流程文本。全部历史仍可通过 flow show 查阅。

本轮决定：在后台提供清单预览与启动，不开放任意本机路径读取。

### 2.17.0 在后台发起流程

打开「流程记录 → 新建流程」，选择内置清单或粘贴 JSON，也可以在历史详情中点击「复用清单」。预览列出所有步骤、输入和规则。确认时创建独立运行，预览仅在当前后台进程内保存，最多 16 份、有效期十分钟、只能用一次。粘贴内容最大 64 KiB。后台不接受任意本机文件路径。内置模板与 examples 目录通过回归测试核对。

本轮决定：下一轮把可撤销的偏好审阅放入记忆中心，查询按需执行。

### 2.18.0 后台整理偏好

在「记忆中心 → 整理偏好」查看同一作用域内空白不同的记录。确认后保留最新一条参与召回，原始记录仍在。切换「已折叠」可恢复。每页 8 组，超过 12 条或单条超过 4000 字的组请用 CLI 完整核对。查询仅在打开整理窗口时执行。

本轮决定：为没有私库的用户提供纯本机后台，隔离同步和升级依赖。

### 2.19.0 纯本机工作台

运行 local 安装或更新后，macOS 执行 `python3 -I -B ~/.workkit/runtime/dashboard.py --open`，Windows PowerShell 执行 `python -I -B "$HOME\.workkit\runtime\dashboard.py" --open`。仅绑定回环地址，适合可信单用户电脑。纯本机安装可管理记忆、任务和流程，查看技能和 Token 统计、设置记忆预算。不加载同步模块、外部编码器或远端升级功能。旧版纯本机安装需重新执行 local。

完整安装可给 dashboard.py 追加 --local，仅限制本次页面服务。已有后台 worker、钩子和同步设置不会因此停用。如需停用调度请单独处理。工作台启动时发现不同模式占用端口会拒绝复用。

本轮决定：检查从纯本机升级为完整安装时可能出现的半安装状态，并保护原有可用副本。

### 2.20.0 完整安装预检

用 `python3 install.py plan-full refresh` 离线预览已配对设备的升级，或将 refresh 换成 join、create。执行正式命令才会访问私库。完整安装改为暂存、自检、配对或同步、激活的顺序。中断边界和恢复方式见 [维护手册](MAINTENANCE.md)。

本轮决定：用一次隔离演练覆盖纯本机安装、三种 Hook、后台和备份恢复，补齐跨模块验证。
