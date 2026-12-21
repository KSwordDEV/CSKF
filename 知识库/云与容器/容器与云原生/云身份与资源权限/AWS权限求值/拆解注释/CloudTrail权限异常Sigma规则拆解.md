# AWS CloudTrail 权限异常 Sigma 规则逐段拆解

对应归档原文（`SigmaHQ/sigma`，提交 `5ba74f214919cf937f1f1c37ea0044940913eca0`，DRL-1.1 许可）：
- [`../上游原文/sigma/aws_sts_assumerole_misuse.yml`](../上游原文/sigma/aws_sts_assumerole_misuse.yml)
- [`../上游原文/sigma/aws_iam_backdoor_users_keys.yml`](../上游原文/sigma/aws_iam_backdoor_users_keys.yml)
- [`../上游原文/sigma/aws_passed_role_to_glue_development_endpoint.yml`](../上游原文/sigma/aws_passed_role_to_glue_development_endpoint.yml)
- [`../上游原文/sigma/aws_delete_identity.yml`](../上游原文/sigma/aws_delete_identity.yml)
- [`../上游原文/sigma/aws_delete_saml_provider.yml`](../上游原文/sigma/aws_delete_saml_provider.yml)

## 1. `aws_sts_assumerole_misuse.yml`（L20–L24）
- 匹配 `userIdentity.type: AssumedRole` 且 `userIdentity.sessionContext.sessionIssuer.type: Role`，用于监控异常的角色链式扮演与临时会话滥用。生产环境需结合预期自动化角色白名单与 `sourceIPAddress` 地理/VPC 基线过滤误报。

## 2. `aws_iam_backdoor_users_keys.yml`（L21–L27）
- 匹配 `eventSource: iam.amazonaws.com`、`eventName: CreateAccessKey`，并利用字段对比识别**调用者 `userIdentity.arn` 不包含新创建密钥所属 `responseElements.accessKey.userName`** 的跨用户建 Key 行为，直击 IAM 权限持久化与后门凭据注入。

## 3. `aws_passed_role_to_glue_development_endpoint.yml`（L16–L23）
- 匹配 Glue `CreateDevEndpoint`、`UpdateDevEndpoint` 与 `DeleteDevEndpoint` 操作。AWS Glue 开发端点支持传入 IAM Role（依赖 `iam:PassRole`）并开放 SSH 访问，是典型的“经由托管服务传递高权角色”提权观测点。

## 4. `aws_delete_identity.yml` 与 `aws_delete_saml_provider.yml`
- 分别监测云端身份对象删除与 SAML 身份提供方删除操作，用于捕获权限体系破坏、审计干扰或联合认证中断事件。
