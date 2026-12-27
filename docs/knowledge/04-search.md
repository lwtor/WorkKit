# 代码检索与记忆召回
SessionStart 尝试更新已登记仓库的 Git 索引。扫描器读取 HEAD 中的文件对象，按对象编号跳过未变文件。提问时 lookup 在当前 scope 查项目文档、符号和历史结论，结果受上下文预算限制。未提交的修改不会出现在索引中。
入口：workkit_app/infrastructure/repository_scan.py#scan workkit_app/application/repo_knowledge.py#lookup workkit_app/application/knowledge.py#lookup
