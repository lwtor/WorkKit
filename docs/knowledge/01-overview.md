# 项目架构与入口
WorkKit 把 Codex 的会话事件转成可检索的本地知识。命令行、浏览器和 Hook 共享 SQLite，后台同步进程另行访问私库。理解一次回答，先追踪会话入口，再看提供证据的应用模块，最后看持久化层。
入口：workkit_app/application/sessions.py#handle workkit_app/interfaces/dashboard.py#action workkit_app/infrastructure/database.py#connect
