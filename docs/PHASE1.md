# 第一阶段工程验收

基线为 4c56a6f，源码版本仍为 2.25.0。以下工作不产生新标签或签名补丁。

| 任务 | 交付内容 | 复核入口 |
| --- | --- | --- |
| WK-001 | 贡献规范、缺陷和 PR 模板、事务决策 | [贡献指南](../CONTRIBUTING.md)、[ADR 001](adr/001-local.md) |
| WK-002 至 WK-004 | 隔离 pytest 环境、分支覆盖率、严格类型检查 | [测试配置](../pyproject.toml)、[开发依赖](../requirements-dev.txt) |
| WK-005 至 WK-006 | 工作空间与宿主路径、版本化迁移与失败回滚 | [迁移测试](../tests/integration/database/test_migrations.py) |
| WK-007 至 WK-009 | 任务、记忆与流程仓储 | [持久化模块](../workkit_app/infrastructure/persistence)、[集成测试](../tests/integration/database) |
| WK-010 至 WK-012 | 错误分类、传输解耦、HTTP 请求校验 | [同步重试测试](../tests/integration/sync/test_remote.py)、[请求测试](../tests/unit/test_http.py) |
| WK-013 | 工作台脚本按功能拆分，保留离线启动方式 | [前端资源](../workkit_app/web) |
| WK-014 | 本地提交检查、双平台 CI、XML 覆盖率报告 | [工作流定义](../.github/workflows/platforms.yml) |
| WK-015 | 旧库接续、完整回归、用户入口和兼容性验收 | [维护手册](MAINTENANCE.md) |

## 验收口径

- 本机执行 32 个 pytest 用例及 18 组隔离回归，含 MCP 和 Chrome 的桌面、移动布局。CI 运行其中 17 组隔离回归，浏览器交互在本机验证。
- 85% 门槛覆盖领域规则、三个仓储、任务、流程、会话和记录服务。合并统计语句和分支。全项目 Python 另报，未统计 JavaScript 及独立启动的 CLI 子进程。
- 旧库样本由 4c56a6f 生成，仅含模拟数据。验证版本迁移、任务绑定、偏好、待发送队列、流程续办和重开后的完整性。
- 实际私库、系统钥匙串与签名发布未在此次验收中操作。新清单需按维护手册从源码刷新。运行时未增加强制依赖。

## 后续边界

工作台仍有共享筛选状态。配对依赖 GitHub。会话事件和项目工作区仍有直接 SQL。严格类型检查覆盖核心文件，不覆盖每个接口和外部依赖。进入第二阶段前优先用实际使用反馈核对导航、任务接续和错误提示。
