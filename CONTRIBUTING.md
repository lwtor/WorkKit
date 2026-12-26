# 参与 WorkKit

从 main 建分支，在独立 Python 3.12 环境中安装开发依赖。先阅读[分层约定](docs/ARCHITECTURE.md)和[架构决策](docs/adr/001-local.md)。

1. 先用临时目录和脱敏样例复现问题。禁止在测试中使用真实私库、凭据或日常使用的工作空间。
2. 每次提交只处理一个问题。新规则写单元测试，持久化变更写旧库与失败恢复测试，入口改动补端到端场景。
3. 新增运行文件同步更新 manifest.py，验证纯本机环境。改变持久化或协议前记录兼容和回退策略。
4. 提交前运行 Ruff 和回归，PR 说明用户影响与未覆盖的场景。遵守[集中发布规范](docs/VERSIONING.md)，普通提交不改版本号。

## 本地检查

在仓库根目录激活开发虚拟环境后执行以下命令。pre-commit install 只在希望启用本地提交钩子时执行，钩子使用当前环境中的 Python。

```sh
python -m pip install -r requirements.txt -r requirements-dev.txt -r requirements-mcp.txt
python -m pre_commit install
python -m pre_commit run --all-files
python -m coverage run -m pytest -q
python verify_all.py --mcp --coverage
python -m coverage report
python -m coverage report --include="*/domain/*,*/persistence/*,*/application/tasks.py,*/application/flows.py,*/application/records.py,*/application/sessions.py" --precision=2 --fail-under=85
```

先运行 pytest 生成新的覆盖率数据，再用 --coverage 依次追加隔离回归进程的数据。各回归内部启动的独立 CLI 和浏览器进程不纳入 Python 统计。CI 在 Windows 和 macOS 上传各自的 XML 报告。前端变更还需运行 `npx prettier@3.5.3 --check workkit_app/web` 和[浏览器回归](docs/MAINTENANCE.md)。
