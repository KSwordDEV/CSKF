# IAM 角色、策略与求值分析（R-CLD2-03）

- 服务：AWS IAM/STS ｜ 端口：443/tcp（或本地模拟端点 `<TARGET_IP>:<PORT>`） ｜ 动作：枚举角色、用户、托管/内联策略与信任策略，使用模拟求值判断动作是否允许 ｜ 工具：`aws`、`aws-enumerator` ｜ 适用系统与版本：AWS CLI 2.x（核对 2.36.17）；`aws-enumerator` 以本机安装版本为准 ｜ 前提：当前身份具备 `iam:List*`、`iam:Get*`、`iam:SimulatePrincipalPolicy` 等只读权限；模拟求值不会执行实际变更 ｜ 占位符：`<ACCOUNT_ID>`、`<PRINCIPAL_ARN>`、`<ROLE_NAME>`、`<USER_NAME>`、`<POLICY_ARN>`、`<INLINE_POLICY_NAME>`、`<ACTION>`、`<RESOURCE_ARN>`、`<REGION>`、`<SERVICE>` ｜ 证据状态：靶场实测

## IAM 对象枚举

`aws sts get-caller-identity --output json`
条件：开始枚举前确认当前调用者 ARN、账号 ID 与凭据是否为目标身份时使用。
作用：调用 STS `GetCallerIdentity`，返回 `UserId`、`Account`、`Arn`。
`aws iam list-users --query 'Users[].[UserName,Arn]' --output table`
条件：枚举账号内 IAM 用户及其 ARN 时使用。
作用：`list-users` 返回用户元数据；JMESPath 只投影用户名与 ARN，`--output table` 便于查看。
`aws iam list-roles --query 'Roles[].[RoleName,Arn]' --output table`
条件：枚举角色名与 ARN，寻找可假设角色或实例配置文件角色时使用。
作用：`list-roles` 返回角色列表；`--query` 只保留 `RoleName` 与 `Arn`。
`aws iam list-policies --scope Local --query 'Policies[].[PolicyName,Arn]' --output table`
条件：只查看客户托管策略、排除 AWS 托管策略时使用。
作用：`--scope Local` 限制为客户托管策略；输出策略名与 ARN。
`aws iam list-attached-user-policies --user-name <USER_NAME> --query 'AttachedPolicies[].PolicyArn' --output json`
条件：确认指定用户附加了哪些托管策略时使用。
作用：`--user-name` 指定用户，`--query` 投影 `AttachedPolicies[].PolicyArn`。
`aws iam list-attached-role-policies --role-name <ROLE_NAME> --query 'AttachedPolicies[].PolicyArn' --output json`
条件：确认指定角色附加了哪些托管策略时使用。
作用：`--role-name` 指定角色，输出其附加托管策略 ARN 列表。
`aws iam get-role --role-name <ROLE_NAME> --query 'Role.AssumeRolePolicyDocument' --output json`
条件：需要检查角色信任策略的 `Principal`、`Action` 与 `Condition` 时使用。
作用：`get-role` 返回角色详情；`--query` 只提取信任策略文档。
`aws iam get-policy-version --policy-arn <POLICY_ARN> --version-id v1 --query 'PolicyVersion.Document' --output json`
条件：需要读取客户托管策略的实际权限文档时使用；`v1` 应替换为实际 `DefaultVersionId`。
作用：`get-policy-version` 获取指定版本的策略 JSON，`--query` 只输出策略文档。
`aws iam list-role-policies --role-name <ROLE_NAME> --output json`
条件：需要查看角色内联策略名称时使用。
作用：返回角色内联策略名列表；随后可用 `get-role-policy` 读取文档。

## 内联策略与 aws-enumerator

`aws iam get-role-policy --role-name <ROLE_NAME> --policy-name <INLINE_POLICY_NAME> --query 'PolicyDocument' --output json`
条件：已知角色内联策略名，需要查看其 `Allow`/`Deny` 动作与资源范围时使用。
作用：读取指定内联策略文档并投影 `PolicyDocument`。
`aws iam list-user-policies --user-name <USER_NAME> --output json`
条件：枚举指定用户的内联策略名时使用。
作用：返回内联策略名称列表，不包含策略内容。
`aws-enumerator <SERVICE>`
条件：已安装 `aws-enumerator` 且需要按服务批量枚举资源时使用；先执行 `aws-enumerator --help` 确认服务名与参数。
作用：按服务调用只读枚举接口并输出资源清单；不同版本的子命令与输出格式可能不同，须以本机 `--help` 为准。

## 模拟权限求值

`aws iam simulate-principal-policy --policy-source-arn <PRINCIPAL_ARN> --action-names <ACTION> --resource-arns <RESOURCE_ARN> --query 'EvaluationResults[].[EvalActionName,EvalDecision]' --output table`
条件：已知主体、动作和资源，需要判断 IAM 策略是否给出显式允许时使用。
作用：`--policy-source-arn` 指定用户/角色 ARN，`--action-names` 指定动作，`--resource-arns` 指定资源；返回 `allowed`、`implicitDeny` 或 `explicitDeny`。
`aws iam simulate-principal-policy --policy-source-arn <PRINCIPAL_ARN> --action-names s3:GetObject iam:DeleteUser --resource-arns <RESOURCE_ARN> --query 'EvaluationResults[].[EvalActionName,EvalDecision]' --output json`
条件：需要一次比较多个动作在 IAM 策略下的求值结果时使用。
作用：多个动作作为 `--action-names` 参数传入；输出 JSON 便于和角色信任、资源策略进一步对照。

## 预期输出与失败分支

- `get-caller-identity`：返回 `{"UserId": "...", "Account": "<ACCOUNT_ID>", "Arn": "arn:aws:iam::<ACCOUNT_ID>:user/<USER_NAME>"}`。
- 用户/角色/策略列表：输出 `<USER_NAME>`、`<ROLE_NAME>`、`<POLICY_ARN>` 等；权限不足时出现 `An error occurred (AccessDenied) when calling the ListUsers operation: ...`，退出码非 0。
- 信任策略：JSON 中出现 `AssumeRolePolicyDocument.Statement[]`、`Principal` 与 `Condition`；角色不存在时返回 `NoSuchEntity`。
- 模拟求值：`s3:GetObject` 返回 `allowed` 表示策略集合中存在显式允许；`implicitDeny` 表示没有显式允许，不能只凭该结果断定资源可访问（还需看资源策略、SCP、Permissions Boundary 和会话策略）。
- 区域/凭据缺失：分别可能报 `NoRegion`、`NoCredentials`；`aws-enumerator` 未安装时 shell 返回 `command not found`，需先按其安装说明部署。

## 对应检测观测

- CloudTrail 中 `GetCallerIdentity`、`ListUsers`、`ListRoles`、`ListPolicies`、`ListAttachedUserPolicies`、`ListAttachedRolePolicies`、`GetRolePolicy`、`GetPolicyVersion` 的调用序列。
- `SimulatePrincipalPolicy` 集中出现或短时间内对大量动作逐一求值，通常对应权限枚举或提权路径筛选，见 [AWS 权限求值检测映射](../../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 身份访问密钥元数据枚举与后续 IAM 修改的关联，见 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；`aws iam` 与 `aws sts` 命令依据 AWS CLI 2.36.17 `help` 及隔离模拟端点实测；`aws-enumerator` 命令按其公开帮助说明整理，使用前以本机版本 `--help` 核对。
