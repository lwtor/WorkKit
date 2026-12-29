# WorkKit 一句话初始化

> 请按 https://github.com/lwtor/WorkKit/blob/main/BOOTSTRAP.md 在这台电脑安装 WorkKit，接入 Codex 和我自己的 GitHub 私库，只同步我明确标记的内容。

给执行安装的 Agent：先向用户说明将安装用户级 Codex 钩子、Windows 计划任务或 macOS LaunchAgent，以及加密私库的用途。不要索要或打印令牌、恢复码、真实笔记或公司资料。执行系统授权和访问外部服务须遵循当前设备政策。无法执行终端命令的客户端只能提供引导。

1. 检查 Windows 或 macOS、Python 3.11–3.13、Git、GitHub CLI、Codex。Windows 下使用 python，macOS 下用 python3。检查 gh auth status 和 gh api user --jq .login。需要登录时请用户通过 gh auth login 在本人浏览器完成。不要将登录令牌复制到会话。
2. 用 git clone https://github.com/lwtor/WorkKit.git 下载到独立目录，已有工作区先核对来源、分支和未提交改动，禁止强制覆盖。进入仓库，检查安装脚本和依赖。安装使用 pip --target，macOS 若系统 Python 受管理请先创建并使用持久虚拟环境。保持 Python 可执行文件所在位置有效。
3. 使用已登录账号的 WorkKit-Data 私有仓库（下文以 OWNER 表示此账号）。运行 gh repo view OWNER/WorkKit-Data --json visibility,defaultBranchRef。仅允许 PRIVATE。若不存在，确认账号、网络、权限和用户创建意图后，用 gh repo create OWNER/WorkKit-Data --private --add-readme 初始化。若同名仓库公开、不是本人或用途不明，立即停止，不要降级为明文存储。
4. 先执行 python sync.py status 需有依赖；新安装可直接检查 gh api repos/OWNER/WorkKit-Data/contents/workkit-v1.enc --jq .sha，只取 SHA。存在密文时用 join。仅在已确认首次初始化且没有密文时才用 create。已经安装并绑定时更新选 refresh。
在实际完整安装前，先运行 python install.py plan-full join（按上一步判断选择 join、create 或 refresh），核对 blockers 和现有解释器。详细说明见 [维护手册](docs/MAINTENANCE.md)。

5. 向用户说明以下风险，再执行对应命令。OWNER 替换为真实账号。create 生成密钥，join 从私库自动读取并验证。已有私库缺少密钥时停止，在仍能正常同步的设备上使用最新源码运行 `python -I -B sync.py publish-key`，仅在验证已有密文成功后写入缺失的密钥。不要打印密钥。

**同步密钥以明文保存在个人私库的 `keys/vault.key`。任何能读取该仓库的人或应用都能解密共享内容。公开仓库、共享访问或泄露访问令牌可能暴露数据，删除文件也无法清除 Git 历史和已有副本。**

~~~sh
# 以下三行只执行对应的一行
python install.py create OWNER/WorkKit-Data
python install.py join OWNER/WorkKit-Data
python install.py refresh
~~~

6. 安装器将钩子、同步程序及依赖放在用户级位置，保留已有配置，注册每 120 秒一次的用户任务。首次接入由用户在 Codex 的 /hooks 审阅信任。重开客户端，运行用户目录下 .workkit/runtime/sync.py status 确认仓库、最近成功时间、队列和冲突。macOS 还要通过 launchctl print gui/$(id -u)/io.workkit.usersync 检查，Windows 用 Get-ScheduledTaskInfo -TaskName WorkKit-UserSync。无法注册时报告失败，不宣称同步已启用。
7. 从独立消息开始使用“共享偏好 周报：周报先写结论”或“共享交接 项目A：下一步验证安装”。这些内容对所有已配对设备的相关会话可见。禁止分享未获准外传的公司信息。普通记忆、旧记录、代码、登录凭据和文件不自动上传。

8. P1.1 后台还会每日校验同一小版本的签名补丁。仅对用户点名的条目执行 share，绝不扫描上传整个技能目录。命令为 python -I -B ~/.workkit/runtime/sync.py share <skill|rule|workflow>/<名称> <Markdown 路径>。只在用户希望持续跟踪原文件时加 --follow。新设备通过 sync 拉取已共享的内容，用 library 确认；说明源文件不会被改写，脚本和依赖不会跟随。

9. 完整安装会注册用户级静默服务和系统入口（prepare-only 除外）。告知用户在 Windows 开始菜单或 macOS Spotlight 搜索 WorkKit。检查 dashboard-off 等已有偏好。已登录时可直接访问，无需在普通会话中反复拉起浏览器。备用方式：Windows 运行 python -I -B "$HOME\.workkit\runtime\dashboard.py" --open，macOS 运行 python3 -I -B ~/.workkit/runtime/dashboard.py --open。默认绑定 127.0.0.1:18321，不向局域网公开。不要主动开启设备登记或上传用户文件。

## 维护者换机

使用 GitHub CLI 登录本人账号后，已有个人库的新设备使用 join，本机已有配对使用 refresh。仅在可信设备和已审查的官方源码目录中安装。完整安装激活后会检查维护者身份。普通用户跳过，维护者自动复用已匹配的系统签名凭据，缺失时读取专用私库同一提交中的备份与恢复材料，验证内置公钥后写入 Windows 凭据管理器或 macOS 钥匙串。系统可能要求解锁。local、安装预检与 --prepare-only 不触发发布恢复。

ready 表示已有匹配身份，restored 表示已恢复。恢复失败不影响日常使用。签名前会重试。若本机已有冲突身份，保留原值并阻止签名。请检查 GitHub CLI 当前账号、私库读取权限及系统凭据服务，不要手动复制密钥。拥有备份库读取权限的人可以恢复发布身份，请严格控制访问范围。
