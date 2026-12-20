# CSRF 回归：拒绝响应还要断言状态未改变

使用 Python 3.11+，配套函数保存在同目录 [toy_csrf.py](toy_csrf.py)，机制见[状态修改前的校验函数](CSRF：状态修改前检查方法、来源和会话令牌.md)。测试在进程内构造四个拒绝请求和一个合法请求，只修改测试字典；固定令牌仅供夹具使用。

```python
from toy_csrf import change_name
session = {"csrf": "fixture-token-A"}
valid = {"method": "POST", "origin": "http://127.0.0.1:5000",
         "csrf": "fixture-token-A", "name": "new"}
# 每个分支重新建立状态，防止上个用例的写入掩盖当前行为。
for patch, status in [({"csrf": ""}, 403), ({"origin": "http://localhost:5000"}, 403),
                      ({"method": "GET"}, 405), ({"csrf": "other"}, 403)]:
    profile = {"name": "old"}
    assert change_name(valid | patch, session, profile) == status
    assert profile == {"name": "old"}  # 拒绝后的业务状态也必须保持原值。
profile = {"name": "old"}
assert change_name(valid, session, profile) == 204
assert profile == {"name": "new"}
print("CSRF state checks passed")
```

预期：四个拒绝分支保持 `old`，合法请求写成 `new`。`localhost` 与 `127.0.0.1` 的主机字符串不同，严格 Origin 策略将其区分；此处用于验证来源边界。浏览器 Cookie 发送条件和框架请求映射另做集成测试。

机制来源：[OWASP CSRF：来源验证](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html#using-standard-headers-to-verify-origin)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

配套模块与正文代码相同，未执行本页测试。

## 本地参考原文

- [OWASP跨站请求伪造防护：全文](../../参考资料/引用原文/OWASP跨站请求伪造防护/原文正文.md)
