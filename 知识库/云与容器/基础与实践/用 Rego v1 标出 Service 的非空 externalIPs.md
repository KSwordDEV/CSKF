# 用 Rego v1 标出 Service 的非空 externalIPs

```rego
package kubernetes.admission
import rego.v1

# 输入约定：input 是 AdmissionReview.request，不是包含 request 字段的整个信封。
# deny 是字符串集合；此规则只负责给出原因，HTTP 适配器负责转成 allowed=false。
deny contains msg if {
    input.kind.group == "" # 仅 core Service；不匹配同名的第三方自定义资源。
    input.kind.version == "v1"
    input.kind.kind == "Service"
    input.operation in {"CREATE", "UPDATE"}
    spec := object.get(input.object, "spec", {})
    ips := object.get(spec, "externalIPs", []) # 缺字段按空数组处理；结构由 API 校验。
    count(ips) > 0
    msg := "Service.spec.externalIPs must be empty"
}
```

本地静态核对样例：输入 `{"kind":{"group":"","version":"v1","kind":"Service"},"operation":"CREATE","object":{"spec":{"externalIPs":["192.0.2.10"]}}}`，查询 `data.kubernetes.admission.deny` 预期为包含上述消息的数组；将 `externalIPs` 改为空数组后预期为空集合的 JSON 表示 `[]`。`192.0.2.10` 是文档地址，不发起连接。

该规则不会自动部署 webhook，也不会直接阻断 API 请求。需要接入层把 deny 非空映射为拒绝，并配置正确的 webhook 资源规则和失败策略。LoadBalancer、NodePort、Ingress 及云负载均衡权限由其它规则处理；已有 Service 不会被此规则自动删除。规则使用原生 OPA 输入契约，不可直接粘贴进 Gatekeeper 模板。

依据：Open Policy Agent contributors，[Policy Primer via Examples](https://www.openpolicyagent.org/docs/kubernetes/primer)，Kubernetes admission control policy 示例；[Policy Language](https://www.openpolicyagent.org/docs/policy-language)，Rego v1 / contains / if。2026-12-20 核对；官网及仓库 Apache 2.0。本卡规则与输入为原创，未运行。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

策略使用 OPA 1.x / Rego v1，依赖既有适配器把 AdmissionReview.request 传给 OPA。输入为 core/v1 Service 的 CREATE/UPDATE AdmissionRequest，JSON 样例仅是本地数据。这里保存策略与静态输入草稿，未注册 webhook、连接集群或执行 OPA。

预期非空 externalIPs 产生 deny 原因，缺失字段或列表为空时通过。以上结果尚未实测。

## 本地参考原文

- [OpenPolicyAgent策略语言：全文](../../参考资料/引用原文/OpenPolicyAgent策略语言/原文.html)
- OPA与Kubernetes入门：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/OPA与Kubernetes入门/原文.html`；许可未核实，未公开分发。
