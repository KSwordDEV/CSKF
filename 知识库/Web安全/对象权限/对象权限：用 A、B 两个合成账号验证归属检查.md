# 对象权限：用 A、B 两个合成账号验证归属检查

这个 Python 3.11+ 示例把合成文档和 A、B 两个账号的数据全部留在字典中。`subject` 参数模拟服务端认证上下文；生产接口必须从认证上下文取当前主体，客户端只提交对象 ID。这里的规则仅允许所有者读取。

```python
# 一个文档属于 A，正文与账号均为合成测试数据。
objects = {7: {"owner": "A", "body": "A private draft"}}
def fetch_document(subject, object_id):
    row = objects.get(object_id)
    # 查无对象和无权访问共用响应，减少由错误差异暴露对象存在性。
    if row is None or row["owner"] != subject:
        return 404, None
    return 200, row["body"]
assert fetch_document("A", 7) == (200, "A private draft")
# B 使用同一个对象 ID，观察正文能否跨账号流出。
assert fetch_document("B", 7) == (404, None)
assert fetch_document("B", 999) == (404, None)
print("owner checks passed")
```

预期：A 读取成功，B 与不存在对象均得到 `(404, None)`。若只按 ID 取对象后直接返回正文，B 的断言会暴露缺口。共享文档、管理员和组织成员规则应写成独立授权策略并增加矩阵测试。

机制来源：[OWASP API1:2023 Broken Object Level Authorization](https://owasp.org/API-Security/editions/2023/en/0xa1-broken-object-level-authorization/)。库内原创示例 v1；示例未执行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

## 本地参考原文

- [OWASP对象级授权失效：全文](../../参考资料/引用原文/OWASP对象级授权失效/原文正文.md)
