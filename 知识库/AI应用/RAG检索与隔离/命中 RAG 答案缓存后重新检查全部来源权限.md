# 命中 RAG 答案缓存后重新检查全部来源权限

适用于 Python 3.11+。应用 cache 按可信 tenant_id、actor_id 和请求摘要键分区，每项含 answer、source_ids。source_ids 须是生成答案时完整保存的非空来源列表；can_read_live 查询当前权威授权状态，查询失败时抛出异常。

```python
def cached_answer(cache, key, principal, can_read_live):
    # key 必须由服务端主体身份及查询摘要构造，不能直接采用客户端缓存键。
    entry = cache.get(key)
    if entry is None:
        return None
    sources = entry.get("source_ids")
    # 任一来源撤权就整项淘汰；缺来源清单同样走重新检索。
    if not sources or not all(can_read_live(principal, doc) for doc in sources):
        cache.pop(key, None)
        return None
    return entry["answer"]
```

返回 None 后，应重新授权并检索，不能退回旧答案。授权服务的错误继续向上传播，由调用方拒绝请求。平台需定义一致性边界，处理读取与返回之间发生撤权的竞态。原始答案可能混合多个来源，因此必须检查全部来源，不能只验证首条引用。

官方依据：[OWASP RAG Security — Access Control Inheritance、Caching Risks](https://cheatsheetseries.owasp.org/cheatsheets/RAG_Security_Cheat_Sheet.html)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：缓存命中后，若来源已撤权或来源清单缺失，就删除本地缓存项，按未命中处理；授权查询失败时不返回旧答案。本次未读取真实缓存或权限系统。

## 本地参考原文

- [OWASP检索增强生成安全：全文](../../参考资料/引用原文/OWASP检索增强生成安全/原文正文.md)
