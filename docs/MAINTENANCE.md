# 维护、测试与升级

## 从旧的平铺目录升级

先备份数据并停止工作台。同为 2.25.0 的源码可用 Git 提交号区分，新布局包含 workkit_app 目录。不要只复制根目录脚本。旧的独立模块可能仍保留在运行目录，安装器不会主动删除它们。

- 纯本机安装先执行 `python install.py plan-local`，无阻塞项后执行 `python install.py local`，重启 Codex 和工作台。
- 已配对安装使用下文的完整刷新流程。新目录清单不能走旧版自动补丁。


|组件|依赖|兼容范围|
|---|---|---|
|kit.py、workkit.py 与本机流程模块|Python 3.11 至 3.13 标准库|Windows、macOS。CI 主线使用 3.12|
|同步、后台、安装|requirements.txt、Git、gh|运行时使用 .deps，主数据包仍为 v1|
|MCP|独立环境和 requirements-mcp.txt|从源码目录启动，不随运行副本自动升级|
|浏览器回归|可选 Playwright、本机 Chrome 或 Edge|仅访问临时本机服务|

## 安装预检和失败回退

运行 `python install.py plan-local` 或已有配对环境的 `python install.py plan-full refresh`。检查 installed、target 和 blockers。schema 是工作区的架构编号，target_schema 是源码支持的编号。migration_pending 为真时，先停止写入并完成[备份和隔离演练](GUIDE.md#本机数据备份)。预检不会迁移数据库。缺少原安装或数据库时，相应字段为空。

本机安装在复制、自检或 Hook 安装抛出异常时尝试恢复本次更换的运行文件。检测到文件已被其他进程修改时保留该文件，并提示人工检查。请保留同目录的 .bak-* 备份，核对相关文件和 Hook 配置后再重试。断电或强制终止时无法保证执行回退。此机制不恢复用户数据库。

## 数据库兼容

旧版数据库第一次打开时会迁移至内部架构版本 4。版本 4 新增本机技能资料表。版本 2 添加本机偏好注入统计，版本 3 添加可选的正文历史。2.27.0 和更早的客户端不能打开升级后的数据库，回退时请同时还原升级前快照。迁移只涉及工作空间数据库，不会上传待同步数据。遇到未知的更高版本时请使用匹配的客户端，勿手动重置 user_version。升级前保留可恢复的快照并停止写入，失败时先保留现场，再用旧运行副本与配套快照在独立目录恢复验证。

## 工作台资源更新

本次增加 theme.js、palette.js 和 prompts.js。只复制 dashboard.py 或单个脚本会导致页面资源不完整。更新仓库后根据安装模式整体刷新，随后重启本机服务。也可直接从源码根目录用 `python3 -I -B dashboard.py --local --open` 体验纯本机模式。默认使用现有工作空间，若只想试用请将 WORKKIT_HOME 指向单独的临时目录。

## 回归测试

[贡献指南](../CONTRIBUTING.md) 提供 pytest、类型检查和合并覆盖率命令。以下独立回归仍可单独运行。

在源码根目录的独立虚拟环境运行。测试仅使用临时数据库、模拟仓库和临时回环服务。不要为回归添加 --live。

```sh
python -m pip install -r requirements.txt
python verify_all.py
python -m pip install -r requirements-mcp.txt playwright
python verify_all.py --mcp --browser chrome
```

默认运行 16 组，附加 MCP 和浏览器后 18 组。Edge 用 --browser msedge。统一入口分进程执行，列出所有失败组。单独复现使用模块名，例如 `python -m tests.verify_upgrade` 或 `python -m tests.verify_browser smoke`。

## 已配对设备升级

1. 检查工作树干净，记录当前提交和运行版本。停止后台页面并暂停正在进行的任务，妥善保存本机数据和运行副本的私有备份。包含 SQLite 的备份应在停止写入后进行，并保留 WAL 文件。不要把备份放进项目仓库。
2. 在原有源码目录使用 git pull --ff-only，检查变更。运行上述回归测试。verify_upgrade.py 校验安装文件清单和签名清单一致、临时运行副本可启动、旧任务表重复打开后仍保留记录。
3. 使用原安装解释器运行 python install.py refresh。当前 refresh 会执行一次真实同步并重新配置调度，只适用于已配对且允许联网的安装。若设备未配对，先阅读 BOOTSTRAP.md。不要为已有私库重复 create。
4. 重启客户端和后台，检查运行副本的 sync.py doctor、sync.py status，验证旧任务恢复和手动同步。已有恢复密钥仍由用户保管。
5. 自动升级只接受同一大、小版本的签名补丁。源码提交不会自动产生签名 Release。跨版本回退需要兼容的源码、运行副本和数据备份。旧程序不会理解新增的目录映射、归档和折叠标记，不能仅依赖旧程序继续写入。

## 数据边界

任务、流程、偏好和分发备份默认是本机明文。共享事件和共享能力使用独立加密包。演练命令不会减少线上历史。MCP、CLI 的输出和导出的 Markdown 均可能含私人信息，限定项目范围后再使用。

## 纯本机安装维护

- plan-local 只检查。local --prepare-only 放置 CLI 文件，local 增加用户级 Hook。后续在原解释器中重复 local 更新。相同内容不重复备份，变更文件先留备份。
- 本机模式包含纯本机工作台，不安装同步程序或第三方包。若只想停止记忆接入，使用 disable-local。修改过的 Hook 会阻止自动停用。
- 本机备份先用 kit.py backup，再用 verify-backup。最后以 rehearse 验证文件可读和历史任务关联。仅凭文件摘要相符不能保证 SQLite 数据有效。三条命令都不迁移密钥和调度。
- verify_upgrade.py 覆盖旧表、工作目录含空格、Windows 引号、重复升级和自定义 Hook。verify_backup.py 覆盖 WAL 快照、清单损坏、数据库损坏和既有目标保护。

## 完整安装预检与中断恢复

在原安装解释器中运行 `python install.py plan-full refresh`。全新设备将 refresh 换为 join 或 create。该命令离线检查版本、gh 是否存在、运行文件、依赖复用条件、钩子及配对标记，不检查登录、私库权限和远端内容。出现 blockers 时不执行安装。已有 Hook 的解释器和路径必须匹配，遇到自定义配置不会自动替换。

实际安装时会在 ~/.workkit 下的新暂存目录准备依赖与文件，先执行自检，再执行真实配对或同步，最后替换运行文件。请关闭网页服务，避免其他写入进程和调度并发替换文件。旧运行文件保存在 ~/.workkit/install-backups 的独立子目录，备份仅包含发生变化的文件。捕获到替换失败时尝试恢复原副本。

这不是跨系统事务。已执行的钥匙串写入、私库变更、数据库更新或调度注册不随程序文件回退。中断后先确认本机和私库配对状态，再决定使用 refresh 还是 join，不要重复 create。强制结束、断电或备份文件被占用时需要核对安装目录。已有自定义钩子请先人工核对，不能直接覆盖。

## 已安装副本的端到端回归

verify_journey.py 使用临时用户目录、临时 Codex 目录和关闭第三方依赖的独立 Python 进程。它实际执行 plan-local、local、三个 Hook、CLI 查询、随机回环端口 HTTP 请求、备份、隔离恢复和停用，检查禁用后记录仍在。此测试不登录 Codex，也不替代真实宿主的 Hook 信任确认。若操作系统不允许绑定回环端口，请在允许本机端口的测试环境运行。
