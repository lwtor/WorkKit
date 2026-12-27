# 会话如何归属项目
会话按工作目录解析 scope。显式关联优先，登记的 Git 根目录和主工作树可让子目录沿用同一范围。聊天中提到另一个仓库不会切换范围。遇到知识消失，先核对启动目录和 project link，再查检索排序。
入口：workkit_app/application/sessions.py#project_scope workkit_app/infrastructure/repository_identity.py#main_checkout
