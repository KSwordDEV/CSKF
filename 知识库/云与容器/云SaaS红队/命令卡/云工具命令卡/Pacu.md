# Pacu 基础会话与 IAM 枚举（R-CLD2-01）

- 服务：AWS IAM/STS、S3、EC2 等（Pacu 模块） ｜ 端口：443/tcp（或本地模拟端点 `<TARGET_IP>:<PORT>`） ｜ 动作：创建会话、导入或设置凭据、列出模块并执行枚举、读取会话结果 ｜ 工具：`pacu` ｜ 适用系统与版本：Python 3.x；Pacu 1.7.0（`pacu --version`） ｜ 前提：在已授权的 AWS 账号或隔离靶场中运行；当前身份需具备模块所需的 List/Get 权限 ｜ 占位符：`<SESSION_NAME>`、`<KEY_ALIAS>`、`<ACCESS_KEY_ID>`、`<SECRET_ACCESS_KEY>`、`<REGION>`、`<MODULE_NAME>`、`<PROFILE>` ｜ 证据状态：靶场实测

## 会话与凭据

`pacu --new-session <SESSION_NAME> --set-keys '<KEY_ALIAS>,<ACCESS_KEY_ID>,<SECRET_ACCESS_KEY>'`
条件：首次创建独立会话并写入一组测试凭据时使用；`--set-keys` 只接受一个逗号分隔的参数，不要拆成多个参数。
作用：`--new-session` 创建会话，`--set-keys` 按“别名,访问密钥 ID,秘密访问密钥”顺序保存凭据，可选第四段为会话令牌。
`pacu --new-session <SESSION_NAME> --import-keys <PROFILE>`
条件：已有 AWS CLI profile，希望直接导入其凭据时使用；仅在授权账号或测试 profile 上使用。
作用：`--import-keys` 读取指定 profile 并写入 Pacu 会话。
`pacu -q --session <SESSION_NAME> --whoami`
条件：确认会话中已保存的密钥别名与访问密钥 ID 时使用；不用于验证实时 AWS 权限。
作用：`-q` 静默启动横幅，`--whoami` 显示 Pacu 会话内保存的凭据信息与权限记录状态。
`pacu -q --session <SESSION_NAME> --set-regions <REGION>`
条件：需要把后续模块限制在单一区域（如 `us-east-1`）时使用。
作用：`--set-regions` 设置会话默认区域列表；多个区域用空格或逗号按工具要求传入。

## 模块搜索与执行

`pacu -q --session <SESSION_NAME> --list-modules`
条件：不知道模块名或需要确认已安装模块集合时使用。
作用：列出内置模块及简短说明，便于选择 IAM、STS、S3 或提权扫描模块。
`pacu -q --session <SESSION_NAME> --module-name <MODULE_NAME> --module-info`
条件：首次使用某模块，需要查看参数与副作用说明时使用。
作用：`--module-name` 指定模块，`--module-info` 打印该模块的用法、参数与作者信息。
`pacu -q --session <SESSION_NAME> --module-name iam__enum_users_roles_policies_groups --exec`
条件：身份具备 IAM List 权限，目标为枚举用户、角色、客户托管策略与组时使用；仅只读枚举。
作用：`--exec` 立即执行模块，默认枚举四类 IAM 对象并写入 Pacu 会话数据库。
`pacu -q --session <SESSION_NAME> --module-name iam__enum_users_roles_policies_groups --module-args '--users --roles' --exec`
条件：只想枚举用户和角色、减少无关 API 调用时使用。
作用：`--module-args` 把模块自己的参数传给 `iam__enum_users_roles_policies_groups`，`--users` 与 `--roles` 限定对象类型。
`pacu -q --session <SESSION_NAME> --module-name iam__enum_permissions --module-args '--regions <REGION>' --exec`
条件：需要收集当前身份对各服务的权限并尝试补全权限画像时使用；会调用多种 API。
作用：执行权限枚举模块并把结果保存到会话数据库，区域由 `--regions` 限制。

## 结果保存与导出

`pacu -q --session <SESSION_NAME> --data iam`
条件：枚举完成后需要读取已保存的 IAM 对象与模块结果时使用。
作用：`--data` 按服务或 `all` 导出/查看 Pacu 会话中保存的数据；输出为 JSON，不重新调用 AWS。
`pacu -q --session <SESSION_NAME> --data all`
条件：需要一次性导出该会话内全部已收集数据用于离线复核时使用。
作用：读取会话数据库中所有服务的枚举结果；导出文件应存放在受控位置，不能提交真实账号数据。

## 预期输出与失败分支

- 创建会话：输出包含 `Session <SESSION_NAME> created.`；`--whoami` 显示 JSON 字段 `AccessKeyId`、`SecretAccessKey`（掩码或已存值）、`KeyAlias`、`PermissionsConfirmed`。
- 模块信息：显示模块作者、usage 与参数说明；`--exec` 成功时显示 `Found 1 users`、`Found 2 roles`、`Found 1 policies`、`Found 1 groups` 等计数及 `IAM resources saved in Pacu database.`（数量随目标变化）。
- 会话不存在：输出 `Choose from the following sessions:` 或 `Session could not be found. Exiting...`，需先执行 `--new-session`。
- 凭据或权限失败：模块输出 `NoCredentials`、`AccessDenied`、`InvalidClientTokenId` 或端点连接失败；`--set-keys` 参数拆分错误时会提示缺少参数。
- 区域未配置：部分模块跳过或报区域错误，需先用 `--set-regions` 设置或通过 `--module-args` 传入区域。

## 对应检测观测

- CloudTrail 中 `GetCallerIdentity`、`ListUsers`、`ListRoles`、`ListPolicies`、`ListGroups` 的集中调用，以及同一身份短时间跨多个 IAM API 枚举的模式，见 [AWS 权限求值检测映射](../../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 权限枚举模块触发的 `SimulatePrincipalPolicy`、`GetAccountAuthorizationDetails` 等调用，见 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- Pacu 的本地数据库与会话日志是攻击侧痕迹，不应作为目标侧检测依据；目标侧以 CloudTrail、GuardDuty 与端点进程/命令行日志为准。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Pacu 1.7.0 `pacu --help`、`--list-modules`、`--module-info` 与隔离模拟端点实测整理；Pacu 上游许可以 Rhino Security Labs 仓库为准。
