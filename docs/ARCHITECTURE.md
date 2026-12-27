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

## 本机会话与任务

- infrastructure/transcripts.py 校验日志路径和文件头，按行读取用户文本。进程只缓存最近一次目录扫描的文件路径，预览和导入都会重新校验目标。
- application/history.py 筛选可整理消息，按当前项目范围校验选择，确认后才写入。domain/identity.py 提供稳定标识，改动前需验证旧数据库可以继续接续。
- application/task_editor.py 处理任务新建、记录、归档和重新打开。新建使用请求编号去重，更新使用修订号防止旧页面覆盖新状态。web/tasks.js 负责展示和复制摘要。

## 追踪一次流程操作

`kit.py flow done` 经 interfaces/cli.py 和 flow_cli.py 解析，调用 application/flows.py 的 advance。工作台通过 interfaces/dashboard.py 和 application/records.py 调用同一个 advance。领域层给出允许的状态变化，应用层校验修订号并在事务里保存进度和历史。改动状态规则时同时验证这两个入口。

## 事务与存储

- infrastructure/database.py 负责连接初始化。migrations.py 通过 SQLite user_version 识别旧版本，在同一事务内升级。新版本只能在 MIGRATIONS 末尾追加。版本号与产品版本独立。
- infrastructure/persistence 下的 task_repository、memory_repository、procedure_repository 负责参数化查询。应用用例持有连接，决定事务范围。流程写入先取得写锁，再检查修订号，最后一起保存历史与状态。
- 任务绑定、记录编辑、流程读写已使用仓储。会话事件、复盘、项目工作区及同步队列仍有直接 SQL。数据库初始化器和各独立扩展的建表职责保持分开。

## 接口边界

- interfaces/http_routes.py 检查来源、会话令牌和请求格式，dashboard.py 装配并分发。诊断日志只记录组件和错误类别，不写入对话文本。
- 工作台通过 manifest.WEB_SCRIPTS 按顺序加载资源。任务、记忆和流程脚本各自封装临时状态。界面仍共享导航、筛选和请求函数，最终由服务端在一个带 nonce 的脚本中提供，无前端构建步骤。
- application/sync.py 面向 BlobStore 的 read 和 put 合并事件。infrastructure/github.py 负责 gh 调用及私库身份校验。设备配对仍使用 GitHub 及系统密钥存储。

## 提交前

- 新规则先写正常、边界和失败用例，公开接口标注参数和返回类型。不要在导入时启动服务或写用户配置。
- 新增运行文件时更新清单。纯本机模式必须能在没有同步依赖的环境中启动。安装路径保持相对目录，备份和恢复使用相同路径。
- 阅读[贡献指南](../CONTRIBUTING.md)、[本机运行与事务决策](adr/001-local.md)、[维护手册](MAINTENANCE.md)和[版本规范](VERSIONING.md)。
