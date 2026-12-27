# 数据库存储与知识失效
工作台和 Hook 连接同一个 state.sqlite。events 保存项目知识，knowledge_status 控制生效状态，note_sources 保存来源。综合结论保存在 sync_config，读取时对照有效来源的摘要。修改或停用依据后，旧的本机综合会失效。
入口：workkit_app/infrastructure/database.py#connect workkit_app/application/lifecycle.py#change workkit_app/application/synthesis.py#local
