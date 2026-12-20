# 用 Access Analyzer 检查一份 IAM 身份策略

```bash
# Bash；policy.json 是待审查的 IAM JSON 身份策略，内容可包含内部 ARN。
# file:// 从本机读取文档并发送给 AWS Access Analyzer 的区域端点。
# 需 access-analyzer:ValidatePolicy；该 API 不附加、保存或启用这份策略。
aws accessanalyzer validate-policy \
  --region us-east-1 \
  --policy-document file://policy.json \
  --policy-type IDENTITY_POLICY \
  --query 'findings[].{type:findingType,code:issueCode,detail:findingDetails,where:locations}' \
  --output json
```

`us-east-1` 是示例区域；按本组织允许发送策略内容的区域替换。`IDENTITY_POLICY` 适用于用户、角色或组的身份策略；资源策略需改为 `RESOURCE_POLICY`，并按需指定资源类型。保留 CLI 自动分页，避免遗漏发现。

预期返回 JSON 数组，`type` 可为 `ERROR`、`SECURITY_WARNING`、`WARNING`、`SUGGESTION`。`where` 用于定位语句与路径。空数组仅说明这些检查未给出发现；最终有效权限还受资源策略、权限边界、会话策略、SCP 等影响。此处不调用策略模拟器，也不假设业务资源存在。

依据：Amazon Web Services，[Validate policies with IAM Access Analyzer](https://docs.aws.amazon.com/IAM/latest/UserGuide/access-analyzer-policy-validation.html)，章节 Validating policies with IAM Access Analyzer；[CLI validate-policy](https://docs.aws.amazon.com/cli/latest/reference/accessanalyzer/validate-policy.html)，Options / Output。2026-12-20 在线核对；本卡为库内原创注释，未保留网页。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Bash 中使用 AWS CLI v2，准备本机 IAM 身份策略 JSON、具有 ValidatePolicy 权限的受控身份和可用区域。在线服务持续更新。运行时会读取本地文件并把策略发往 AWS，不更改云策略；本次未执行。

预期返回发现数组；无发现不证明权限恰好满足业务需求。

## 本地参考原文

- AWS访问分析器策略验证：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/AWS访问分析器策略验证/原文.html`；许可未核实，未公开分发。
- AWS命令行策略验证：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/AWS命令行策略验证/原文.html`；许可未核实，未公开分发。
