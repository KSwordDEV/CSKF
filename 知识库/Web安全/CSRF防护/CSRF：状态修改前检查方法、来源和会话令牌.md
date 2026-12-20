# CSRF：状态修改前检查方法、来源和会话令牌

使用 Python 3.11+，配套文件为 [toy_csrf.py](toy_csrf.py)。`req` 模拟框架解析的请求，`session` 模拟可信服务端会话，`profile` 必须是调用者已获授权的资料。调用层负责身份认证、会话生命周期和资料归属；函数只演示改名前的校验。

实验唯一可信 Origin 为 `http://127.0.0.1:5000`。固定令牌用于可重复的单元测试；真实同步令牌由成熟框架生成、存入会话，再经同源页面交给客户端。

```python
from secrets import compare_digest
def change_name(req, session, profile):
    # 只接受 POST；避免通过页面导航或资源加载触发 GET 写入。
    if req.get("method") != "POST":
        return 405
    # 本接口采用严格同源策略：缺失 Origin 也拒绝，代理前的外部源配置需固定。
    if req.get("origin") != "http://127.0.0.1:5000":
        return 403
    expected, supplied = session.get("csrf"), req.get("csrf")
    # 先限制 ASCII token 类型，避免 compare_digest 接收错误类型或非 ASCII 文本。
    if not all(isinstance(v, str) and v and v.isascii() for v in (expected, supplied)):
        return 403
    if not compare_digest(expected, supplied):
        return 403
    name = req.get("name")
    if not isinstance(name, str) or not 1 <= len(name) <= 40:
        return 400
    # 所有门槛通过后才修改状态；身份和 profile 归属在调用前验证。
    profile["name"] = name
    return 204
```

令牌、方法或 Origin 任一不满足时，预期函数在写入前返回，资料保持原值；合法请求改名后返回 204。无 Origin 的脚本客户端也会被拒绝，需要兼容时应明确规定处理方式。配套断言见[拒绝响应还要断言状态未改变](CSRF%20回归：拒绝响应还要断言状态未改变.md)。

机制来源：[OWASP CSRF：同步令牌与 Origin 校验](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html#synchronizer-token-pattern)、[Python compare_digest 输入限制](https://docs.python.org/3.11/library/secrets.html#secrets.compare_digest)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

代码只处理本地实验字典，不提供 HTTP 服务。

## 本地参考原文

- [OWASP跨站请求伪造防护：全文](../../参考资料/引用原文/OWASP跨站请求伪造防护/原文正文.md)
- [Python311安全随机与常量时间比较接口：全文](../../参考资料/引用原文/Python311安全随机与常量时间比较接口/原文.html)
