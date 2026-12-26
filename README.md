# WorkKit

在本机管理 AI 助手的技能、项目记忆和任务。换一个会话也能找回上次的决定，接着完成清单。支持 Codex Hook、命令行和可选的 MCP 接口。

## 先试一次

使用 Python 3.11 或更新版本，在仓库根目录运行。Windows 可将 `python3` 换成 `python`。演示使用临时数据，无需登录或安装依赖。

```sh
python3 -I -B kit.py demo
python3 -I -B kit.py flow preview examples/release.json
python3 -I -B kit.py --help
```

将 `preview` 换成 `start` 保存流程。用返回的编号执行 `python3 -I -B kit.py flow context ID` 查看下一步。

## 在本机使用

先运行 `python3 install.py plan-local` 查看改动。确认后运行 `python3 install.py local`，重启 Codex 并在 `/hooks` 检查接入状态。数据默认保存在 `~/.workkit`。

| 使用场景 | 入口 |
| --- | --- |
| 查看任务、编辑记忆、继续清单 | macOS 用 `python3 -I -B ~/.workkit/runtime/dashboard.py --open` |
| 在 Windows 启动同一工作台 | PowerShell 用 `python -I -B "$HOME\.workkit\runtime\dashboard.py" --open` |
| 检查技能、使用模板或接入 MCP | [使用手册](docs/GUIDE.md) · [示例](examples/) |
| 在多台设备间同步指定内容 | [完整安装与配对](BOOTSTRAP.md) · [同步与运维](docs/OPERATIONS.md) |

工作台仅供本机访问。已有安装请先看[升级说明](docs/MAINTENANCE.md)。

[架构与开发](docs/ARCHITECTURE.md) · [版本规范](docs/VERSIONING.md) · [路线图与参考项目](docs/ROADMAP.md)
