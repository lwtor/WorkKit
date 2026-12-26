# WorkKit 架构与开发

根目录保留已有命令，便于脚本、安装器和 Codex 配置继续调用。实现位于 workkit_app。使用绝对导入，模块按职责放置。

| 目录 | 职责 | 可以依赖 |
| --- | --- | --- |
| interfaces | CLI 参数、Hook、HTTP 请求、MCP 消息和结果展示 | 应用、领域及必要的基础设施 |
| application | 会话接续、任务绑定、记录编辑、流程编排、同步 | 领域、基础设施 |
| domain | 流程校验和状态规则、上下文字节预算 | 标准库和领域内部 |
| infrastructure | SQLite 初始化、文件、快照、安装和升级 | 领域、内部基础设施 |
| web 和 data | 工作台 HTML、CSS、JavaScript 及内置模板 | 由服务端加载 |

paths.py 定位资源，manifest.py 定义本地和完整安装清单。源代码专用安装器与可选 MCP 适配器不进入运行副本。

## 追踪一次流程操作

`kit.py flow done` 经 interfaces/cli.py 和 flow_cli.py 解析，调用 application/flows.py 的 advance。工作台通过 interfaces/dashboard.py 和 application/records.py 调用同一个 advance。领域层给出允许的状态变化，应用层校验修订号并在事务里保存进度和历史。改动状态规则时同时验证这两个入口。

## 提交前

- 新规则先写正常、边界和失败用例。接口只处理输入输出，业务规则放到相应模块。新函数使用有意义的名称，公开接口标注参数和返回类型。避免在导入时启动服务或写入用户配置。
- 新增运行文件时更新清单。纯本机模式必须能够在没有同步依赖的环境中启动。安装路径保持相对目录，备份和恢复也使用相同路径。
- 在仓库根目录执行 `python -m pip install ruff==0.9.5`，然后执行 `ruff format .`、`ruff check .` 和 `python verify_all.py`。规则见 pyproject.toml。前端改动可用 `npx prettier@3.5.3 --check workkit_app/web` 检查。
- [维护手册](MAINTENANCE.md) 说明依赖、浏览器和 MCP 测试。[代码评审](REVIEW.md) 记录剩余问题。[版本规范](VERSIONING.md) 说明发布条件。
