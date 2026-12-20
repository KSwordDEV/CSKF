# 在 MCP tools/call 处理边界再次检查读取权限

这是面向 MCP 2025-06-18 HTTP 传输的应用入口示例，使用 Python 3.11+，依赖现有框架，不是独立 MCP 服务器。principal 由成熟认证中间件提供；中间件须已完成访问令牌有效性和服务端 audience 校验。scopes 为集合，tenant_id 为认证后的租户。kb:read 是本应用自定义的 scope，MCP 规范未规定这个名称。

```python
def read_doc_call(principal, name, args, repo):
    # tools/list 的隐藏策略无法代替每次 tools/call 的授权检查。
    if name != "kb.read_doc" or "kb:read" not in principal["scopes"]:
        raise PermissionError("tool access denied")
    tenant = principal["tenant_id"]
    if not isinstance(tenant, str) or not tenant:
        raise PermissionError("missing tenant")
    if not isinstance(args, dict) or set(args) != {"doc_id"}:
        raise ValueError("invalid arguments")
    doc_id = args["doc_id"]
    if not isinstance(doc_id, str) or not 1 <= len(doc_id) <= 128:
        raise ValueError("invalid doc_id")
    # repo 是应用接口：以 tenant+doc_id 组合参数查询，不先做全库按 ID 读取。
    text = repo.read_text(tenant_id=tenant, doc_id=doc_id)
    return {"content": [{"type": "text", "text": text}]}
```

repo.read_text 是应用提供的接口，须按 tenant_id+doc_id 组合条件查询，查不到记录就拒绝返回。MCP 框架负责将异常映射为对应的协议或工具错误；HTTP 认证与 scope 错误分别按规范处理 401/403。本片段不实现令牌解析。

官方依据：[MCP Authorization — Access token handling、Error handling](https://modelcontextprotocol.io/specification/2025-06-18/basic/authorization)、[MCP Tools — Calling Tools、Security Considerations](https://modelcontextprotocol.io/specification/2025-06-18/server/tools)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：tools/call 的 name/arguments 通过权限和参数检查后，才以认证租户调用文档仓库；其余输入被拒绝。本次未调用 repo，也未连接 MCP 服务或数据库。

## 本地参考原文

- [MCP20250618工具接口：全文](../../参考资料/引用原文/MCP20250618工具接口/原文.html)
- [MCP授权规范：全文](../../参考资料/引用原文/MCP授权规范/原文.mdx)
