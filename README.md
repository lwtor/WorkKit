# WorkKit

在本机管理 AI 助手的技能、项目记忆和任务。换一个会话也能找回上次的决定，接着完成清单。支持 Codex Hook、命令行和可选的 MCP 接口。

## 一句话安装

需要跨设备同步时，把下面这句话复制给能执行终端命令的 Codex。仅在本机使用可直接看[本机安装](#在本机使用)。

> 请按 https://github.com/lwtor/WorkKit/blob/main/BOOTSTRAP.md 在这台电脑安装 WorkKit，接入 Codex 和我自己的 GitHub 私库，只同步我明确标记的内容。

**同步密钥以明文保存在个人私库的 `keys/vault.key`。任何能读取该仓库的人或应用都能解密共享内容。公开仓库、共享访问或泄露访问令牌可能暴露数据，删除文件也无法清除 Git 历史和已有副本。**

首次 GitHub 登录和 Hook 信任需本人完成。新设备自动读取私库密钥。详见[安装与配对](BOOTSTRAP.md)。

## 第一次使用

有本机 Codex 会话时，在工作台点「新建任务」，选工作目录，填写任务名和下一步。保存后复制工作摘要，粘贴到新会话。钩子已接通时，也可以在同一目录发送恢复指令。

## 用提示语操作

安装并重启 Codex 后，每次单独发送一条消息。也可在工作台首页点「提示语示例」复制，或按 `⌘ K` / `Ctrl K` 搜索。共享和取消共享需要配置同步。

| 单独发送的消息 | 作用 |
|---|---|
| 继续昨天的工作 | 按最后更新时间查找本项目的活跃任务，多条时列出供选择 |
| 为了简化部署，我们决定采用 SQLite。 | 自动提炼当前项目的数据库选型和原因 |
| 这个项目用的是什么数据库？ | 按当前工作范围查找已有记录 |
| 项目概览 | 根据当前 Git 提交的源码索引归纳项目，已有 AI 导读时优先复用 |
| 更新项目导读 | 仅重写引用文件或直接导入模块发生变化的 AI 章节 |
| 生成项目概览 | 从已提交源码整理用途、已实现功能、业务流程和架构，附文件依据 |
| 生成项目导读 | 重新按模块和调用关系生成带源码依据的导读 |
| 整合项目知识 | 从多个来源归纳实施原则、验收方法，保留原始依据 |
| 共享项目共识 | 向已配对私库发布当前综合快照，不传原话 |
| 接收项目共识 | 在另一台设备上订阅相同别名的项目 |
| 撤销项目共识 | 发布撤销，接收端下次同步生效 |
| 关闭自动知识提炼 | 暂停当前项目的自动提炼，已有记录保留 |
| 月报默认先写业务成果 | 当前项目本机偏好 |
| 全局记住：日报先写风险 | 本机跨目录偏好 |
| 共享偏好 月报：月报先写成果和风险 | 以“月报”为名跨设备共享 |
| 共享交接 需求评审：已确认范围，下一步核实时间 | 可通过“继续需求评审”恢复交接 |
| 取消共享 需求评审 | 新增撤销记录，其他设备下次同步后不再召回 |
| 流程交接 <运行编号> v<修订号> | 从工作台[复制提示语](docs/GUIDE.md#查找运行和会话交接)，只读接续本机流程 |
| 只用本次提供的内容 | 此条消息跳过 WorkKit 记忆 |

记录任务时，可以分别发送 `约束：必须支持离线`、`待办：验证断网恢复`、`进度：已完成第一阶段`。下次在同一工作目录发送 `继续上次任务`。

共享指令请写在一行内。取消共享不会删除其他设备已下载的内容或 Git 历史。[查看共享规则](docs/OPERATIONS.md#会话示例)

## 先试一次

使用 Python 3.11 或更新版本，在仓库根目录运行。Windows 可将 `python3` 换成 `python`。演示使用临时数据，无需登录或安装依赖。

```sh
python3 -I -B kit.py demo
python3 -I -B kit.py flow preview examples/release.json
python3 -I -B kit.py --help
```

将 `preview` 换成 `start` 保存流程。用返回的编号执行 `python3 -I -B kit.py flow context ID` 查看下一步。

## 打开 WorkKit

完整安装后，Windows 按 Win，macOS 按 Command + 空格，搜索 WorkKit。登录电脑会静默启动本机网页服务，点击入口才会打开默认浏览器。无需开启 Codex 或记住端口。Spotlight 尚未收录时可从用户目录的 Applications 打开 WorkKit.app。

仅安装本地版时可在源码目录执行一次 `python install.py dashboard-on` 注册入口和自启。需要时把 python 换成 python3。关闭自启保留图标请用 `python install.py dashboard-off`。移除后台和入口请用 `python install.py dashboard-remove`。这些命令不修改同步配置。详见[启动与恢复](docs/OPERATIONS.md#打开工作台)。

## 在本机使用

先运行 `python3 install.py plan-local` 查看改动。确认后运行 `python3 install.py local`，重启 Codex 并在 `/hooks` 检查接入状态。数据默认保存在 `~/.workkit`。

| 使用场景 | 入口 |
| --- | --- |
| 查看任务、编辑记忆、继续清单 | macOS 用 `python3 -I -B ~/.workkit/runtime/dashboard.py --open` |
| 在 Windows 启动同一工作台 | PowerShell 用 `python -I -B "$HOME\.workkit\runtime\dashboard.py" --open` |
| 检查技能、使用模板或接入 MCP | [技能包管理](docs/PACKAGES.md) · [使用手册](docs/GUIDE.md) · [示例](examples/) |
| 在多台设备间同步指定内容 | [完整安装与配对](BOOTSTRAP.md) · [同步与运维](docs/OPERATIONS.md) |

[工作台预览](docs/PHASE2.md) · 工作台仅供本机访问。已有安装请先看[升级说明](docs/MAINTENANCE.md)。

[架构与开发](docs/ARCHITECTURE.md) · [版本规范](docs/VERSIONING.md) · [路线图与参考项目](docs/ROADMAP.md)

开发接续见[当前进度与下一步](docs/HANDOFF.md)，项目导读见[知识库](docs/knowledge)。
