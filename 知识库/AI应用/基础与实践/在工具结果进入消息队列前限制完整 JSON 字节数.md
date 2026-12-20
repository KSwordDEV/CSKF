# 在工具结果进入消息队列前限制完整 JSON 字节数

示例使用 Python 3.11+。result 是已通过访问控制检查、兼容 JSON 的小型工具结果；limit_bytes 是服务端设置的正整数，例如 65536。函数在发送前限制出站 UTF-8 消息载荷，模型 token 预算需另行计算。

```python
import json

def encode_result(result, limit_bytes):
    # 禁止 NaN/Infinity；JSON 兼容性错误在发送前暴露。
    wire = json.dumps(result, ensure_ascii=False, allow_nan=False).encode("utf-8")
    if len(wire) > limit_bytes:
        # 应用错误码由框架映射；不返回被切断的 JSON 或半段正文。
        raise ValueError("tool_result_too_large")
    return wire
```

生产者也要限制行数和读取字节数：本函数在序列化后才检查大小，无法限制上游已占用的内存。超限时，调用方应改为分页请求，或返回已授权的完整资源引用，不应原样重试同一个超大结果。

官方依据：[OWASP RAG Security — Context Window Attacks、Tool Invocation and Agent Safety](https://cheatsheetseries.owasp.org/cheatsheets/RAG_Security_Cheat_Sheet.html)。字节门槛与错误码为本例应用约定。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

预期结果：完整 JSON 在字节预算内才返回，超限则拒绝，不截断正文。本次仅静态检查，未发送工具结果。

## 本地参考原文

- [OWASP检索增强生成安全：全文](../../参考资料/引用原文/OWASP检索增强生成安全/原文正文.md)
