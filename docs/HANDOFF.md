# WorkKit 开发接续 · v2.48.0

新电脑先克隆 lwtor/WorkKit 的 main，运行 git status -sb 和 git log -3 --oneline。若已有本地改动，先核对差异。本文对应 WK-105，后续提交优先。未提交文件和旧聊天不会跟随 Git。

## 已落地
- WK-104 支持多来源共识和私库快照。会话意见属于需求与决策，不能据此判断代码现状。
- WK-105 将知识库改为项目导读和代码检索。docs/knowledge 下每篇 Markdown 包含标题、说明、入口三行。入口按仓库相对路径加 #函数名 编写，扫描器按已提交的 Python 定义生成行号。
- 查看 workkit_app/infrastructure/repository_scan.py 的 describe、application 下 repo_knowledge.py 的 catalog 和 lookup，以及 web/projects.js 的 loadProject。索引读取 HEAD，更新解析格式时要让旧缓存失效。

## 换机验收
按 BOOTSTRAP.md 安装；仅查看项目知识不需要私库。使用 python3 -I -B kit.py project create workkit . 登记本地副本，再用 python3 -I -B kit.py project index . 建索引。已登记的机器跳过 create。打开「我的项目」，搜索“同步”，核对 sync_briefs 的行号与实际定义。
如要接收个人共识，另行配对同一私库，发送「接收项目共识」。恢复码只在本机交互终端输入，不能提交到仓库。第二台独立设备的实际配对和召回仍需验证。

## 下一项 WK-106
先针对没有手写导读的仓库补上基于真实导入关系的模块导航。区分静态引用和运行时调用，支持从符号反查调用方，再增加 JS 与 TS 的行号索引。用真实项目验证未命中、改名、失效链接和跨项目隔离。完成后更新本文，注明已验证内容和剩余问题。

## WK-105 验证记录
在本机以全新 Git 副本和空数据库重建索引，核对 7 篇说明中的 19 个函数定义，重复扫描无变更。浏览器已检查跨端同步与需求页。检索标题优先于正文。未在另一台实体设备操作。
