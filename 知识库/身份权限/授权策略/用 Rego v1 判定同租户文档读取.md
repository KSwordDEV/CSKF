# 用 Rego v1 判定同租户文档读取

在 OPA 1.x 中，主体字段由已完成认证的服务端上下文构造，resource.tenant 来自数据库记录，action 来自路由。应用读取 data.kb.authz.allow，只有结果严格等于 true 才放行；错误、缺结果或拒绝都终止读取。

```rego
package kb.authz
import rego.v1

# 缺少匹配分支时返回 false，方便调用方处理统一布尔结果。
default allow := false
allow if {
    input.action == "document.read"
    # 类型和空串校验保证缺失/空租户不会形成有效租户匹配。
    is_string(input.subject.tenant)
    input.subject.tenant != ""
    input.subject.tenant == input.resource.tenant
}
```

配套输入为一个 JSON 对象；以下租户相同，预期 allow=true。把 resource.tenant 改为 tenant-b，预期 false。

```json
{
  "action": "document.read",
  "subject": {"tenant": "tenant-a"},
  "resource": {"tenant": "tenant-a"}
}
```

此策略只完成租户与动作校验，文档级 ACL 可在独立规则中补充。import rego.v1 显式声明语法；采用 if 的规则体写法适配 OPA 1.x。

官方依据：[OPA Policy Language — Default Keyword](https://www.openpolicyagent.org/docs/policy-language)、[Upgrading to v1.0 — rego.v1 与 if](https://www.openpolicyagent.org/docs/v0-upgrade)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

策略使用 OPA 1.x / Rego v1。传入 JSON 必须来自可信认证上下文、资源查询及路由，调用方须严格检查授权结果。这里保存策略和样例输入，尚未求值。

预期同租户的 document.read 输入得到 true；不同租户、缺字段或主体租户为空时得到 false。本次未运行 OPA。

## 本地参考原文

- [OpenPolicyAgent策略语言：全文](../../参考资料/引用原文/OpenPolicyAgent策略语言/原文.html)
- OPA第一版升级说明：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/OPA第一版升级说明/原文.html`；许可未核实，未公开分发。
