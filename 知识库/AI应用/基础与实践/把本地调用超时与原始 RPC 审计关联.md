# 把本地调用超时与原始 RPC 审计关联

示例使用 Python 3.11+ 的 asyncio。operation 是适配器创建的可取消协程对象，ctx 含可信的 request_id、session_id、rpc_id，audit 是同步、快速的结构化事件接收器。协程不得吞掉取消信号，也不能在事件循环中执行阻塞 I/O。

```python
import asyncio

async def await_tool(operation, ctx, audit):
    # 三个 ID 分别关联业务请求、连接和单次 RPC；不记录工具参数。
    base = {key: ctx[key] for key in ("request_id", "session_id", "rpc_id")}
    timer = asyncio.timeout(3)
    try:
        # 3 秒为本例本地等待预算；取消传播可能使实际返回稍晚。
        async with timer:
            return await operation
    except TimeoutError:
        # 区分本地截止时间与工具自身提前抛出的 TimeoutError。
        if timer.expired():
            audit({**base, "event": "local_timeout", "remote_state": "unknown"})
        raise
```

MCP 适配器须另按连接状态决定是否发送取消通知；本地协程取消不代表远端副作用已经终止。其他异常仍按原调用的审计流程处理，这里只补充本地超时的关联事件，不判断远端是否完成。

官方依据：[MCP Cancellation — Timing Considerations、Implementation Notes](https://modelcontextprotocol.io/specification/2025-06-18/basic/utilities/cancellation)。asyncio.timeout 是 Python 3.11+ 标准库接口，本例事件字段为应用约定。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：达到本地截止时间时，生成带三个关联 ID 的事件，远端状态记为 unknown，然后继续抛出 TimeoutError。本次未调用协程或接收器。

## 本地参考原文

- [MCP20250618取消请求：全文](../../参考资料/引用原文/MCP20250618取消请求/原文.html)
