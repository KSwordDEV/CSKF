# AWS IAM 用户、角色与策略枚举（R-CLD-01）

- 服务：AWS IAM
- 端口：443/tcp
- 动作：枚举账号内 IAM 用户、角色、附加策略与访问密钥元数据
- 工具：`aws`（AWS CLI v2）
- 适用系统与版本：AWS CLI 2.x；靶场实测 aws-cli 2.36.17
- 前提：当前身份具备 `iam:List*` 类只读权限（或至少部分 List 权限）
- 占位符：`<USER_NAME>`、`<REGION>`
- 证据状态：靶场实测

## 用户与角色

```bash
aws iam list-users --output table
```
条件：需要快速概览账号内 IAM 用户、创建时间与 ARN 时使用。
作用：--output table 以表格输出 Arn、CreateDate、Path、UserId、UserName。

```bash
aws iam list-roles --query 'Roles[].[RoleName,Arn]' --output table
```
条件：枚举角色名与 ARN、寻找可假设或可关联实例配置的角色时使用。
作用：--query 用 JMESPath 从 Roles 中投影 RoleName 与 Arn，--output table 表格显示。

## 策略与访问密钥元数据

```bash
aws iam list-attached-user-policies --user-name <USER_NAME> --query 'AttachedPolicies[].PolicyArn' --output json
```
条件：确认指定用户附加了哪些托管策略（可继续追查策略 JSON）时使用。
作用：--user-name 指定用户，--query 过滤只输出 PolicyArn 列表。

```bash
aws iam list-access-keys --user-name <USER_NAME> --query 'AccessKeyMetadata[].AccessKeyId' --output json
```
条件：确认用户是否有长期访问密钥、密钥状态与轮换情况时使用。
作用：list-access-keys 列出密钥元数据（不返回 Secret），--query 只取 AccessKeyId。

## 预期输出与失败分支

- 用户表：`UserName` 列包含账号名，`Arn` 为 `arn:aws:iam::<账号>:user/<用户名>`。
- 角色投影：JSON/表格中出现 `[<RoleName>, arn:aws:iam::<账号>:role/<RoleName>]`。
- 附加策略：输出 `["arn:aws:iam::<账号>:policy/<策略名>"]`；无附加策略时为 `[]`。
- 访问密钥：输出 `["AKIA..."]`；无密钥时为 `[]`（不包含 secret key）。
- 权限不足：`An error occurred (AccessDenied) when calling the ListUsers operation: ...`，`rc=254`。
- 区域缺失：`NoRegion`；凭据缺失：`NoCredentials`。

## 对应检测观测

- CloudTrail 中 `ListUsers`、`ListRoles`、`ListAttachedUserPolicies`、`ListAccessKeys` 的调用频率与调用者。
- 低权限身份短时间内遍历 IAM 枚举 API，见 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 对访问密钥元数据的批量查询，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 aws-cli 2.36.17 靶场实测及 `aws iam help`。
