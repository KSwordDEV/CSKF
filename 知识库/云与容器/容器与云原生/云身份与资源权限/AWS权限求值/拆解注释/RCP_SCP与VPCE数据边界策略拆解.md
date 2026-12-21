# RCP、SCP 与 VPCE 数据边界策略逐段拆解

对应归档原文：
- [`../上游原文/data-perimeter-policy-examples/identity_perimeter_rcp.json`](../上游原文/data-perimeter-policy-examples/identity_perimeter_rcp.json)（提交 `398e6d19f6961dc151cb90aa7f9eb0d1101377ec`，MIT-0）
- [`../上游原文/data-perimeter-policy-examples/resource_perimeter_scp.json`](../上游原文/data-perimeter-policy-examples/resource_perimeter_scp.json)（同提交）
- [`../上游原文/data-perimeter-policy-examples/default_endpoint_policy.json`](../上游原文/data-perimeter-policy-examples/default_endpoint_policy.json)（同提交）
- [`../上游原文/service-control-policy-examples/Deny-modifications-to-specific-IAM-roles.json`](../上游原文/service-control-policy-examples/Deny-modifications-to-specific-IAM-roles.json)（提交 `fa87634990e6c4f8af744e7041520a8ee582011d`，MIT-0）
- [`../上游原文/service-control-policy-examples/Deny-the-root-user-from-performing-actions-except-S3-bucketpolicy-changes.json`](../上游原文/service-control-policy-examples/Deny-the-root-user-from-performing-actions-except-S3-bucketpolicy-changes.json)（同提交）

## 1. `identity_perimeter_rcp.json`：组织级入向身份防线
- **L5–L52 `EnforceOrgIdentities`**：核心范式是 `Effect: Deny` + `Principal: "*"` + `StringNotEqualsIfExists: {"aws:PrincipalOrgID": "<org-id>"}` + `BoolIfExists: {"aws:PrincipalIsAWSService": "false"}`。使用 `*IfExists` 防止匿名/缺失组织 ID 的请求逃逸 `Deny`，同时豁免合法 AWS 服务主体。
- **L54–L81 OIDC 联邦身份校验**：针对外部 OIDC 联邦登录，显式增加 `Null: {"<OIDC_provider_name>:sub": "true"}` 条件，阻断缺少 `sub` 声明的异常令牌绕过条件检查。
- **L83–L126 `EnforceConfusedDeputyProtection`**：当 `aws:PrincipalIsAWSService` 为 `true` 时，强制要求 `aws:SourceOrgID` 属于本组织且 `Null: {"aws:SourceAccount": "false"}`，封堵跨账户迷惑副手路径。

## 2. `resource_perimeter_scp.json` 与 `default_endpoint_policy.json`
- **`resource_perimeter_scp.json` L5–L63**：通过 `NotResource` 豁免 AWS 托管资源 ARN，并结合 `aws:ResourceOrgID` 与 `ec2:Owner` 禁止成员账户身份向组织外 S3/资源外传数据；**L65–L84** 演示了 `ForAllValues:StringNotEquals` 与 `aws:CalledVia` 配合处理多跳服务代调用。
- **`default_endpoint_policy.json` L5–L41**：VPCE 策略采用双边组织约束（L5–L16 同时检查 `aws:PrincipalOrgID` 与 `aws:ResourceOrgID`），L18–L28 豁免 AWS 服务主体，L30–L41 预留按资源标签排除的例外口。

## 3. 特权角色与 Root 用户保护 SCP
- **`Deny-modifications-to-specific-IAM-roles.json` L6–L30**：一次性封锁对关键管理角色的 `iam:UpdateAssumeRolePolicy`、`iam:PutRolePermissionsBoundary`、`sts:AssumeRole` 等变更与冒用动作，并在 **L26–L30** 使用 `ArnNotLike` 校验 `aws:PrincipalARN` 仅放行指定的运维自动化角色。
- **`Deny-the-root-user-from-performing-actions-except-S3-bucketpolicy-changes.json` L5–L16**：展示 `Effect: Deny` + `NotAction`（L5–L10）白名单模式，配合 **L12–L16** `ArnLike: {"aws:PrincipalArn": "arn:aws:iam::*:root"}` 将账户 Root 用户锁定在极窄的应急操作集合内。
