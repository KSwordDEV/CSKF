# 由服务端为 Qdrant RAG 查询注入租户过滤

示例使用 Python 3.11+，为 Qdrant 1.10+ 的 POST /collections/{collection_name}/points/query 构造请求体。集合使用单个未命名稠密向量，文档 payload.group_id 须已正确保存租户。auth 是可信中间件填入的服务端字典，vector 由服务端嵌入模型生成，维度须与集合一致。

```python
def build_query(auth, vector):
    # 租户来自认证上下文；函数签名不接受请求体中的 tenant/filter。
    tenant = auth["tenant_id"]
    if not isinstance(tenant, str) or not tenant:
        raise PermissionError("missing tenant")
    # 创建全新请求体，避免调用方字典展开覆盖强制过滤。
    return {
        "query": vector,
        "filter": {
            "must": [{"key": "group_id", "match": {"value": tenant}}]
        },
        "limit": 5,
        "with_payload": ["group_id", "text", "doc_id"],
        "with_vector": False,
    }
```

函数只构造请求体，不发网络请求。group_id 是应用定义的 payload 键，对应认证上下文中的 tenant_id；建议按官方多租户做法，为该字段建立 keyword 索引以支持检索。相同的隔离条件还须覆盖 scroll、按 ID 读取、重排、缓存和写入路径。

官方依据：[Qdrant Multitenancy — Payload-based partitioning](https://qdrant.tech/documentation/guides/multitenancy/)、[Query points API](https://api.qdrant.tech/api-reference/search/query-points)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：请求体强制按 group_id 精确匹配租户，最多取 top-5 结果；缺失租户时抛错。本次未连接或查询向量库。

## 本地参考原文

- Qdrant查询点接口：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Qdrant查询点接口/原文.html`；许可未核实，未公开分发。
- Qdrant多租户：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Qdrant多租户/原文.html`；许可未核实，未公开分发。
