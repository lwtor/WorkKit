# 自动提炼与知识写入
用户发消息时，dialogue.request 判断多轮上下文是否适合归纳，记录本轮标识和关键词。Stop 事件读取助手最终回答，由 finish 校验轮次、格式、关键词和敏感内容，通过后才写入项目知识。收到回答不代表已经产生知识。
入口：workkit_app/application/dialogue.py#request workkit_app/application/dialogue.py#finish workkit_app/infrastructure/persistence/memory_repository.py#upsert_fact
