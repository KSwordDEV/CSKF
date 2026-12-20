# 只为同向未完成 MCP 请求构造取消通知

适用于 MCP 2025-06-18、Python 3.11+。pending 记录当前连接中本端发起的请求，键保留原 JSON-RPC 字符串或整数 ID，值含 method、state。入参 rid 须是已验证的合法请求 ID，并保留原类型。调用方在连接内串行维护该表。

```python
def cancellation_notice(pending, rid):
    request = pending.get(rid)
    # 完成、未知、反向请求都不应由此入口取消；initialize 禁止取消。
    if request is None or request["state"] != "inflight":
        return None
    if request["method"] == "initialize":
        return None
    return {
        "jsonrpc": "2.0", "method": "notifications/cancelled",
        "params": {"requestId": rid, "reason": "local deadline exceeded"},
    }
```

返回 None 表示无需通知；返回的通知对象交给同一连接的发送器。取消通知没有响应 ID；发送后，按规范忽略该请求的迟到响应。远端可能已完成或无法取消，业务状态仍需通过幂等键或状态查询核对。

官方依据：[MCP Cancellation — Flow、Behavior Requirements、Timing Considerations](https://modelcontextprotocol.io/specification/2025-06-18/basic/utilities/cancellation)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：只为符合条件的未完成请求生成 notifications/cancelled 对象。本次未发送通知。

## 本地参考原文

- [MCP20250618取消请求：全文](../../参考资料/引用原文/MCP20250618取消请求/原文.html)
