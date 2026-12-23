# AWS 持久化与权限提升条件检查（R-CLD2-04）

- 服务：AWS IAM/STS/Lambda ｜ 端口：443/tcp（或本地模拟端点 `<TARGET_IP>:<PORT>`） ｜ 动作：检查角色信任、用户内联/托管策略、Lambda 资源策略与模拟求值结果，列出提权前置条件 ｜ 工具：`aws` ｜ 适用系统与版本：AWS CLI 2.x（核对 2.36.17） ｜ 前提：只读检查需要 `iam:Get*`、`iam:List*`、`iam:SimulatePrincipalPolicy`、`lambda:GetPolicy` 等权限；本卡只做检查，不执行创建/修改类操作 ｜ 占位符：`<ACCOUNT_ID>`、`<ROLE_NAME>`、`<USER_NAME>`、`<POLICY_ARN>`、`<FUNCTION_NAME>`、`<PRINCIPAL_ARN>`、`<RESOURCE_ARN>`、`<REGION>` ｜ 证据状态：靶场实测

## 角色信任与附加策略

`aws sts get-caller-identity --output json`
条件：确认当前身份是否为待检查主体，并记录调用者 ARN 时使用。
作用：返回当前账号 ID、用户/角色 ARN，后续模拟求值以此为主体。
`aws iam get-role --role-name <ROLE_NAME> --query 'Role.AssumeRolePolicyDocument' --output json`
条件：检查角色是否允许外部账号、通配主体或缺少 `Condition` 的 `sts:AssumeRole` 时使用。
作用：只输出 `AssumeRolePolicyDocument`，可观察 `Principal`、`Action`、`Condition`（如 `sts:ExternalId`、`aws:PrincipalArn`、OIDC `aud`/`sub`）。
`aws iam list-attached-role-policies --role-name <ROLE_NAME> --query 'AttachedPolicies[].PolicyArn' --output json`
条件：确认角色附加了哪些托管策略以及是否包含高权限策略时使用。
作用：返回附加托管策略 ARN 列表。
`aws iam list-role-policies --role-name <ROLE_NAME> --output json`
条件：需要确认角色是否存在内联策略时使用。
作用：返回内联策略名称列表；与附加策略分别检查，避免遗漏内联权限。

## 用户策略、访问密钥与内联文档

`aws iam get-user --user-name <USER_NAME> --query 'User.[UserName,Arn,PermissionsBoundary]' --output json`
条件：确认用户是否存在权限边界以及用户 ARN 时使用。
作用：`get-user` 返回用户元数据；`--query` 只保留名称、ARN 与权限边界字段。
`aws iam list-attached-user-policies --user-name <USER_NAME> --query 'AttachedPolicies[].PolicyArn' --output json`
条件：检查用户附加的托管策略时使用。
作用：输出用户附加策略 ARN 列表。
`aws iam list-user-policies --user-name <USER_NAME> --output json`
条件：检查用户是否有内联策略时使用。
作用：返回内联策略名称列表；内联策略常绕过集中式策略审查。
`aws iam list-access-keys --user-name <USER_NAME> --query 'AccessKeyMetadata[].[AccessKeyId,Status,CreateDate]' --output json`
条件：检查用户是否存在 Active 状态长期访问密钥时使用。
作用：`list-access-keys` 只返回密钥元数据，不返回 Secret；输出密钥 ID、状态与创建时间。
`aws iam get-policy-version --policy-arn <POLICY_ARN> --version-id v1 --query 'PolicyVersion.Document' --output json`
条件：需要确认托管策略中的 `iam:PassRole`、`sts:AssumeRole`、`*:*` 等高风险动作时使用。
作用：读取指定版本策略文档；`v1` 应替换为实际默认版本。

## Lambda 资源策略与模拟求值

`aws lambda get-policy --function-name <FUNCTION_NAME> --output json`
条件：检查 Lambda 是否允许其他账号或通配主体调用、以及 `RevisionId` 是否可被更新时使用。
作用：返回函数资源策略 JSON，关注 `Principal`、`Action` 与 `Condition`。
`aws lambda get-function-configuration --function-name <FUNCTION_NAME> --query '{Role:Role,Handler:Handler,Runtime:Runtime,Environment:Environment}' --output json`
条件：需要确认函数执行角色、运行时和环境变量是否存放敏感配置时使用。
作用：`get-function-configuration` 输出函数配置投影；执行角色与 `iam:PassRole` 条件相关。
`aws iam simulate-principal-policy --policy-source-arn <PRINCIPAL_ARN> --action-names iam:PassRole sts:AssumeRole --resource-arns <RESOURCE_ARN> --query 'EvaluationResults[].[EvalActionName,EvalDecision,EvalDecisionDetails]' --output json`
条件：需要判断主体能否把角色传给服务或切换角色时使用，只做策略层求值。
作用：同时求值多个动作，`EvalDecisionDetails` 可指示哪些策略造成允许或拒绝。
`aws iam simulate-principal-policy --policy-source-arn <PRINCIPAL_ARN> --action-names lambda:UpdateFunctionCode lambda:CreateFunction --resource-arns <RESOURCE_ARN> --query 'EvaluationResults[].[EvalActionName,EvalDecision]' --output json`
条件：检查主体是否具备通过 Lambda 代码更新或创建来滥用执行角色的前置条件时使用。
作用：判断 Lambda 修改/创建动作的 IAM 求值结果；需结合 `iam:PassRole` 与函数资源策略一起看。

## 预期输出与失败分支

- `get-role`：输出 JSON 含 `Statement`、`Principal`、`Action`、`Condition`；角色不存在时返回 `An error occurred (NoSuchEntity) when calling the GetRole operation`。
- 策略列表：附加策略 ARN 列表为空时输出 `[]`；内联策略为空时也输出 `[]`，不能据此认为角色无权限。
- `list-access-keys`：输出 Active/Inactive 密钥元数据；没有创建时间字段或权限不足时返回 `AccessDenied`。
- Lambda 资源策略：`Policy` 字段为转义 JSON；`Principal` 为 `"*"` 或缺少 `Condition` 是高风险信号，但调用权限仍受其他条件约束。
- 模拟求值：`allowed` 只说明 IAM 策略显式允许；`implicitDeny` 需结合资源策略与 SCP 判断；缺少 `iam:SimulatePrincipalPolicy` 权限时返回 `AccessDenied`。

## 对应检测观测

- CloudTrail 中 `GetRole`、`ListRolePolicies`、`ListAttachedRolePolicies`、`GetUser`、`ListUserPolicies`、`ListAccessKeys`、`GetPolicyVersion`、`SimulatePrincipalPolicy` 的调用。
- 对 `GetFunction`、`GetPolicy`、`GetFunctionConfiguration` 的查询与随后 `UpdateFunctionCode`、`PassRole` 相关动作，应与 [AWS 权限求值检测映射](../../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md) 对照。
- 角色信任被修改、Lambda 资源策略被替换或 IAM 用户/密钥被创建的行为，见 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md) 与 [云持久化.md](../云持久化.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 AWS CLI 2.36.17 `iam`、`sts`、`lambda` 帮助与隔离模拟端点实测整理；未在靶场执行的写操作不在本卡验证范围。
