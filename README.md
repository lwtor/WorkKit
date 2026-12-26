# WorkKit

在本机管理 AI 助手的技能、项目记忆和工作流程。Codex 通过 Hook 接入，其他可信宿主可用只读 CLI、JSON Lines 或可选 MCP 适配器。跨设备同步只传主动登记的内容。

[路线图](ROADMAP.md) · [安装与配对](BOOTSTRAP.md) · [维护和测试](MAINTENANCE.md) · [完整使用手册](GUIDE.md)

![WorkKit 本机工作台，展示最近任务和待接续流程](docs/images/overview.png)

截图使用模拟工作记录。[流程详情](docs/images/flow-detail.png) · [手机端任务接续](docs/images/mobile-task.png) · [版本对应表](VERSIONS.md)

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

## 选择安装方式

|需求|起点|后续步骤|
|---|---|---|
|只想尝试|kit.py demo|演示结束后自动清理|
|同一台电脑持续使用|install.py plan-local|核对后运行 install.py local，重启 Codex 并在 /hooks 检查|
|不同设备间同步指定内容|[完整初始化](BOOTSTRAP.md)|私人仓库、配对、系统凭据库和用户级调度|
|其他 AI 客户端查询项目|[只读适配器](GUIDE.md#其他宿主)|启动适配器时指定项目，结果会交给宿主|

用 [项目和任务](GUIDE.md#项目和任务) 恢复工作，用 [流程和模板](GUIDE.md#流程和模板) 保存步骤结果。更新前建议先阅读 [备份与巡检](GUIDE.md#备份与巡检)。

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

## 会话示例

| 单独发送的消息 | 作用 |
|---|---|
| 月报默认先写业务成果 | 当前项目本机偏好 |
| 全局记住：日报先写风险 | 本机跨目录偏好 |
| 共享偏好 月报：月报先写成果和风险 | 以“月报”为名跨设备共享 |
| 共享交接 需求评审：已确认范围，下一步核实时间 | 可通过“继续需求评审”恢复交接 |
| 取消共享 需求评审 | 新增撤销记录，其他设备下次同步后不再召回 |
| 只用本次提供的内容 | 此条消息跳过 WorkKit 记忆 |

共享指令只能占一行，名称 1–40 字，正文 1–300 字。同名条目跨类型共用一个位置。修改时重新发送同名指令。收到并发冲突提示后，在本机终端用 review 核对，再重新发送最终版本。撤销不能抹除其他设备已下载的内容、历史上下文和 Git 历史。普通对话、以往的记忆和未主动分享的文件不会作为跨设备数据上传。独立的 Hindsight 插件有自己的留存规则。

任务可以分别记录“约束：必须支持离线”“待办：验证断网恢复”“进度：已完成第一阶段”。在同一工作目录说“继续上次任务”，长记录按提示分轮读取。跨设备只传主动分享的简短交接和偏好，任务明细仍在本机。

## 已配对设备的能力库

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

- 已配对的完整安装默认每两分钟尝试一次。离线、睡眠、未登录或 GitHub 限流时允许延迟。私库可见性与仓库 ID 不匹配则拒绝同步。两端发生竞态使用 GitHub 文件 SHA 条件更新，冲突重读，保留不同分支。同一版本只导入一次。
- 本机 SQLite 位于用户目录 .workkit，本机数据不加密。共享事件写入 workkit-v1.enc，能力库写入独立的 workkit-capabilities-v1.enc，使用 cryptography 的 Fernet 和系统凭据库。元数据如提交时间与文件大小仍可见。请备份恢复码并保护所有配对设备。密钥丢失且无可用设备时无法恢复。目前不提供自动密钥轮换。
- 密文包含追加式事件，最大 950,000 字节。达到限制时拒绝覆盖、保留队列，需另行归档。避免上传公司受限信息和敏感数据。该版本仅支持小型文本，不支持附件、云端全文归档或跨端执行脚本。
- 安装器保留旧钩子与备份；已有定制路径会停止并提示检查。Windows 使用任务计划程序，macOS 使用用户 LaunchAgent，可能需要系统钥匙串授权。首次登录系统前不会运行。

## 开发验证

见 [维护和测试](MAINTENANCE.md)，安装依赖后运行 `python verify_all.py`。测试使用临时目录和内存远端。不要对正式私库执行 --live，该选项写入虚构事件和撤销记录，保留密文历史。
