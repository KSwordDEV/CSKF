# SSRF 约束：客户端只选择固定本地资源键

这个 Python 3.11+ 标准库示例只演示一次调用，不提供监听服务。需先准备实验者控制的 `127.0.0.1:9001` HTTP 服务，让 `/health` 返回短健康文本；客户端只提交固定资源键 `health`。生产中可沿用资源键映射受管目的地的设计，再按服务拓扑配置出站边界。

```python
from http.client import HTTPConnection
PATHS = {"health": "/health"}  # 键和路径由服务端维护，用户输入无法组成 URL。
def fetch_resource(resource):
    if resource not in PATHS:
        raise ValueError("unknown resource")
    # 使用字面 IP、固定端口，无 DNS 解析变化；此 toy 明确允许该 loopback 服务。
    conn = HTTPConnection("127.0.0.1", 9001, timeout=2)
    try:
        conn.request("GET", PATHS[resource], headers={"Accept": "text/plain"})
        response = conn.getresponse()  # http.client 不自动跟随 3xx Location。
        if response.status != 200:
            raise ValueError(f"unexpected upstream status: {response.status}")
        body = response.read(1025)  # 多读一个字节以识别超出 1024 字节的响应。
        if len(body) > 1024:
            raise ValueError("response too large")
        return body
    finally:
        conn.close()  # 包括状态错误和读超时在内，都释放套接字。
print(fetch_resource("health"))
```

预期 `health` 发出一次 GET，连接固定 loopback 服务后关闭；未知键在连接前失败，非 200 状态（包括 3xx）和超长响应报错。2 秒限制的是套接字阻塞操作，整体截止时间需要更高层预算。此写法适合固定上游资源；业务必须接收任意 URL 时，还要处理重定向、代理、DNS 与出站网段策略。

机制来源：[Python HTTPConnection](https://docs.python.org/3.11/library/http.client.html#http.client.HTTPConnection)、[OWASP SSRF：应用侧 allowlist](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html#application-layer)。库内原创示例 v1；示例未执行。

OWASP 材料的固定快照见本地[SSRF 防护原文](SSRF防护速查/原文.md)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

## 本地参考原文

- [OWASP服务端请求伪造防护：全文](../../参考资料/引用原文/OWASP服务端请求伪造防护/原文正文.md)
- [Python的HTTP客户端：全文](../../参考资料/引用原文/Python的HTTP客户端/原文正文.md)
