# WorkKit

让 Codex 在同一台电脑的多个会话之间共享偏好、恢复任务，并通过自己的 GitHub 私库把指定内容带到另一台电脑。支持 Windows 与 macOS。无需自建服务器。

## 一句话安装

> 请按 https://github.com/lwtor/WorkKit/blob/main/BOOTSTRAP.md 在这台电脑安装 WorkKit，接入 Codex 和我自己的 GitHub 私库，只同步我明确标记的内容。

[完整安装步骤](BOOTSTRAP.md) · Python 3.11 至 3.13、Git、GitHub CLI、Codex。首次 GitHub 登录、钩子信任及新设备配对由用户本人完成。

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
