# 按撤权文档 ID 清除依赖它的本地缓存项

适用于 Python 3.11+。event 是可信权限变更通道发送的自定义事件，含 tenant_id、doc_id；cache 键的首项为 tenant_id，值须保存完整的 source_ids。调用方执行函数时须持有单进程写入锁。

```python
def evict_document(cache, event):
    tenant, doc = event["tenant_id"], event["doc_id"]
    removed = 0
    # 快照键值对，避免遍历中删除字典导致迭代错误。
    for key, entry in list(cache.items()):
        if key[0] == tenant and doc in entry["source_ids"]:
            del cache[key]
            removed += 1
    return removed
```

该遍历方式适合小型内存缓存；大缓存应维护 doc_id→缓存键的反向索引。使用多个副本时，要传播权限变更，并处理事件丢失或延迟。主动清除可以减少旧缓存项，命中缓存时仍须单独核对当前权限。

官方依据：[OWASP RAG Security — Caching Risks、Data Deletion and Retention](https://cheatsheetseries.owasp.org/cheatsheets/RAG_Security_Cheat_Sheet.html)。事件和缓存结构为应用约定。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：只删除指定租户内依赖该文档的缓存项，并返回删除数。本次未改变真实缓存。

## 本地参考原文

- [OWASP检索增强生成安全：全文](../../参考资料/引用原文/OWASP检索增强生成安全/原文正文.md)
