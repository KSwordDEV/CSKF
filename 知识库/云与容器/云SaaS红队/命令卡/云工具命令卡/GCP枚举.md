# GCP 项目、角色与服务账号枚举（R-CLD2-08）

- 服务：Google Cloud Resource Manager、IAM、Cloud Logging ｜ 端口：443/tcp（或本地模拟端点 `<TARGET_IP>:<PORT>`） ｜ 动作：列出项目、服务账号、项目级角色、IAM 策略与审计日志 ｜ 工具：`gcloud` ｜ 适用系统与版本：Google Cloud SDK 596.0.1（核对 `gcloud version`） ｜ 前提：持有 GCP 访问令牌或已登录配置；`--access-token-file` 只携带令牌，不生成持续账号；目标项目已授权只读枚举 ｜ 占位符：`<CONFIG_NAME>`、`<TOKEN_FILE>`、`<PROJECT_ID>`、`<LOG_FILTER>`、`<SERVICE_ACCOUNT_EMAIL>` ｜ 证据状态：靶场实测

## 身份与项目

`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> projects list --format=json`
条件：已有令牌文件并希望在不修改本机全局配置的情况下列出可见项目时使用；测试时通过配置为 `cloudresourcemanager`、`iam`、`logging` 设置 API 端点覆盖。
作用：`projects list` 返回当前身份可见的 GCP 项目及父资源信息；`--format=json` 便于后续筛选 `projectId`。
`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> projects describe <PROJECT_ID> --format=json`
条件：需要查看指定项目的项目编号、父组织/文件夹与状态时使用。
作用：`projects describe` 输出单项目元数据；权限不足返回 `PERMISSION_DENIED`。

## IAM 服务账号与角色

`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> iam service-accounts list --project <PROJECT_ID> --format=json`
条件：需要枚举项目内服务账号邮箱、显示名与状态时使用；本地模拟端点已验证可返回 `<SERVICE_ACCOUNT_EMAIL>`。
作用：`iam service-accounts list` 列出项目服务账号；`--project` 指定目标项目。
`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> iam roles list --project <PROJECT_ID> --format=json`
条件：需要查看项目内自定义角色及其包含权限时使用；不会列出全部预定义角色，除非使用 `--show-deleted` 或组织级参数。
作用：`iam roles list --project` 返回项目级角色列表与权限名称，如 `iam.serviceAccounts.actAs`、`storage.objects.get`。
`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> iam service-accounts get-iam-policy <SERVICE_ACCOUNT_EMAIL> --format=json`
条件：需要检查单个服务账号的 IAM 策略，确认哪些主体可以 `actAs` 或管理密钥时使用。
作用：`get-iam-policy` 返回服务账号的绑定、角色与成员；本地模拟端点未提供该对象级别的完整响应，使用前应在目标环境核对。

## 项目策略与祖先

`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> projects get-iam-policy <PROJECT_ID> --format=json`
条件：需要查看项目级 IAM 绑定与角色成员时使用；本地模拟端点返回格式未通过 gcloud 解码，实际命令按标准 API 文档核对。
作用：`projects get-iam-policy` 返回项目 `bindings` 与 `etag`；需关注 `roles/owner`、`roles/editor`、`roles/iam.serviceAccountTokenCreator` 与 `roles/iam.serviceAccountUser`。
`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> projects get-ancestors <PROJECT_ID> --format=json`
条件：需要确认项目的组织/文件夹层级，判断策略继承来源时使用；本地模拟端点未在 gcloud 使用的 POST 路径上响应，命令按标准 API 文档核对。
作用：`projects get-ancestors` 返回项目祖先链及资源 ID，用于沿继承链检查 IAM 与组织策略。

## 审计日志查询

`gcloud --configuration=<CONFIG_NAME> --access-token-file=<TOKEN_FILE> logging read '<LOG_FILTER>' --project <PROJECT_ID> --limit 5 --format=json`
条件：需要检索 Cloud Audit Logs 中 IAM、资源管理或认证相关事件时使用；`<LOG_FILTER>` 例如 `protoPayload.serviceName="iam.googleapis.com"`。
作用：`logging read` 按过滤条件读取日志条目，`--limit` 控制返回条数；本地模拟端点已验证可返回 `SetIamPolicy` 相关条目。

## 预期输出与失败分支

- `projects list`：返回 JSON 数组，含 `projectId`、`projectNumber`、`parent`、`lifecycleState`；本地模拟端点返回可见项目 `<PROJECT_ID>`。
- `iam service-accounts list`：返回 `email`、`displayName`、`disabled`、`uniqueId` 等字段；本地模拟端点验证返回 `<SERVICE_ACCOUNT_EMAIL>`。
- `iam roles list`：返回 `name`、`title`、`includedPermissions` 等；本地模拟端点验证返回项目自定义角色。
- `logging read`：返回日志条目数组，含 `protoPayload`、`resource`、`timestamp`；本地模拟端点验证返回 IAM 日志条目。
- `get-iam-policy` 本地模拟端点触发 `gcloud crashed (InvalidDataFromServerError): Error decoding response`；`get-ancestors` 本地模拟端点返回 404，原因是模拟服务只把该路径注册在 GET 而 gcloud 使用 POST/不同路径；真实环境应以标准 API 响应为准。
- 通用失败：令牌文件不存在或过期报认证错误；缺少项目或权限返回 `PERMISSION_DENIED`/`403`；未设置配置时报配置错误；端点覆盖只用于本地靶场，真实环境不要保留模拟覆盖。

## 对应检测观测

- Cloud Audit Logs 的 Admin Activity：`google.iam.admin.v1.ListServiceAccounts`、`google.iam.admin.v1.ListRoles`、`GetIamPolicy`、`SetIamPolicy`、`google.cloud.resourcemanager.v3.Projects.List` 等。
- 单身份短时间枚举多个项目、服务账号与角色，并紧接 `setIamPolicy` 或 `serviceAccountKeys.create` 的行为，见 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md) 与 [云审计日志.md](../云审计日志.md)。
- 日志导出桶、日志接收器或审计配置被改动，见 [云持久化.md](../云持久化.md) 与 [云清理撤收.md](../云清理撤收.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 Google Cloud SDK 596.0.1 `gcloud help` 与隔离模拟端点实测整理；`projects get-iam-policy` 与 `projects get-ancestors` 因本地模拟响应/路由限制未跑通，按 Google Cloud API 文档核对。
