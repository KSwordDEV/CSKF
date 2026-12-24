# IaC 漂移与状态文件保护

适用系统与版本：Terraform / OpenTofu 1.5+（`terraform`/`tofu` CLI、`.tfstate` v4、`.terraform.lock.hcl`）、Git 2.x、`jq` 1.6+；云侧状态后端只读核对命令覆盖 AWS S3/DynamoDB、GCS、Azure Storage Blob ｜ 权限与前提：对 IaC 仓库与工作目录有只读权限；对云账户有只读 `s3:GetBucket*`/`s3:GetObjectVersion`（状态桶配置核对，不下载敏感状态内容）、GCS `storage.buckets.get`/IAM get、Azure Storage 只读；执行 `plan` 需目标环境只读凭据并建议 `-lock=false` 避免写锁；只读检查与本地计划生成，不执行 `apply`/`destroy`/`import`/`state rm/mv` ｜ 完整命令：见下节，覆盖版本与工作区、本地状态文件权限与 Git 跟踪、状态中敏感字段位置扫描、后端桶/加密/锁/版本策略、`plan -detailed-exitcode` 漂移判定与计划 JSON 对比 ｜ 预期输出或字段样例：`terraform version`、`plan` 退出码 `0/2/1`、`resource_changes[].actions`、状态文件权限 `600`/`icacls` ACL、`paths(scalars)` 敏感键路径 ｜ 失败或空结果判据：`init` 失败/网络不可达会阻断 `plan`，`lock=false` 仅为只读审计取舍；`plan` 退出码 `2` 表示存在变更/漂移而非命令失败；`1` 为错误（语法/认证/后端）；空 `resource_changes` 不代表云端无漂移若刷新被禁用或 provider 未覆盖 ｜ 对应事件与日志字段：CloudTrail `GetObject`/`PutObject` 对状态桶（`requestParameters.bucketName`/`key`）、`AssumeRole`、`UpdateAssumeRolePolicy`、`PutBucketVersioning`/`PutBucketEncryption`/`PutPublicAccessBlock`；GCP Cloud Audit `storage.objects.get`/`setIamPolicy`；Terraform 计划/CI 日志 `<LOG_PATH>`、`<EVENT_ID>`、`<STATE_PATH>` ｜ 来源与许可：Terraform/OpenTofu 官方文档（State、Backends、CLI、Sensitive Data）、AWS/GCP/Azure 后端与存储文档、Git 文档；版本写卡时核对；取得 2026-12-24；库内自写 MIT；仅用于授权仓库/环境只读检查 ｜ 证据状态：文档核对

## 适用系统与版本

- Terraform 1.5+ 与 OpenTofu 1.6+ 的 `plan -detailed-exitcode`、`show -json`、`state list`、工作区与状态锁定语义基本一致；本卡命令以 `terraform` 书写，`tofu` 可替换。旧版 Terraform 0.14 及以下状态/计划字段有差异，不作假设。
- 状态文件（`.tfstate`）默认包含资源属性明文，包括数据库密码、API Token、私钥、连接字符串等敏感值；即使 schema 标记 `sensitive=true`，状态中仍保存实际值（仅输出被隐藏），因此状态文件与备份、计划文件都属于高敏感数据。
- 计划文件（`<PLAN_FILE>`）与 `terraform show -json` 输出可能包含敏感值，只保存在受控临时目录/授权工作区，检查完成后按清理规则删除，不提交仓库、不写入正式文档。
- 状态后端常见：本地状态（`.terraform/terraform.tfstate`、`terraform.tfstate`、`terraform.tfstate.backup`）、AWS S3 + DynamoDB 锁、GCS、Azure Blob、Terraform Cloud/Enterprise 等；远程后端需核对其版本化、加密、公共访问与访问控制。

## 权限与前提

- 仓库只读与本地执行 `terraform plan` 需目标 provider 的只读凭据（按最小权限）；`plan` 默认会刷新远端资源（调用云 API），远程后端可能短暂加锁；审计场景可用 `-lock=false`，但并发写入时需避开他人 apply 时间窗并记录该取舍。不要执行 `terraform apply`、`destroy`、`import`、`state rm/mv/push/taint/untaint`、`workspace new/delete`。
- 禁止直接打印/导出完整状态、计划 JSON 的敏感值或 `terraform output -json` 到终端日志/工单；需要扫描时只输出字段名/路径或做脱敏摘要。
- 云侧只读权限：S3 状态桶 `s3:GetBucketLocation`/`GetBucketVersioning`/`GetBucketEncryption`/`GetBucketPolicy`/`GetPublicAccessBlock`/`ListBucket`（可选 `GetBucketLifecycleConfiguration`、`GetBucketPolicyStatus`）；DynamoDB `dynamodb:DescribeTable`/`DescribeContinuousBackups`/`DescribeTimeToLive`；GCS `storage.buckets.get` 与 `getIamPolicy`；Azure `Microsoft.Storage/storageAccounts/read`、Blob service 属性只读、容器元数据只读。
- 占位符：`<TF_DIR>`、`<STATE_PATH>`、`<PLAN_FILE>`、`<PLAN_JSON>`、`<BACKEND_BUCKET>`、`<KEY>`、`<LOCK_TABLE>`、`<PROJECT_ID>`、`<STORAGE_ACCOUNT>`、`<CONTAINER>`、`<LOG_PATH>`、`<EVENT_ID>`、`<REPO_DIR>`。
- 状态中的值、后端桶名、键路径与账号/项目 ID 按授权范围保护；卡内示例仅用占位符与合成值。

## 完整命令

```bash
# 0) 工具、工作目录与后端线索（只读）
terraform version
git -C <REPO_DIR> rev-parse --short HEAD
terraform -chdir=<TF_DIR> workspace show 2>/dev/null
grep -RnE '^[[:space:]]*(backend|region|bucket|key|workspace_key_prefix|resource_group_name|storage_account_name|container_name)[[:space:]]*=' <TF_DIR> --include='*.tf' 2>/dev/null | head -40
ls -la <TF_DIR>/.terraform/terraform.tfstate <TF_DIR>/terraform.tfstate <TF_DIR>/terraform.tfstate.backup 2>/dev/null

# 1) 状态文件权限、备份与 Git 暴露面
find <TF_DIR> -maxdepth 3 \( -name '*.tfstate' -o -name '*.tfstate.*' -o -name '*.tfplan' -o -name '*.plan' \) -exec stat -c '%a %U:%G %s %n' {} \; 2>/dev/null
# Windows（PowerShell）: Get-ChildItem <TF_DIR> -Recurse -Include *.tfstate,*.tfstate.*,*.tfplan | ForEach-Object { icacls $_.FullName }
git -C <REPO_DIR> ls-files '*.tfstate' '*.tfstate.*' '*.tfplan' '*.tfvars' '*.auto.tfvars' 2>/dev/null | head -40
git -C <REPO_DIR> check-ignore -v terraform.tfstate terraform.tfstate.backup .terraform/terraform.tfstate 2>/dev/null
# 本地状态中敏感字段的路径/键名扫描（不输出值）
jq -r 'paths(scalars) as $p | select(($p[-1] | tostring) | test("password|passwd|secret|token|private_key|api_key|access_key|credential|connection_string|client_secret|kubeconfig";"i")) | ($p | map(tostring) | join("."))' <STATE_PATH> 2>/dev/null | sort -u | head -80
# 结构统计：资源类型与数量、是否有未加密/无锁后端提示（仅输出路径与计数）
jq -r '[.resources[]? | .type] | group_by(.) | map("\(.[0])\t\(length)") | .[]' <STATE_PATH> 2>/dev/null | head -40
# 权限加固参考（仅在获准维护窗口执行；默认不运行）：chmod 600 <STATE_PATH>；Windows: icacls <STATE_PATH> /inheritance:r /grant:r "<USER>:(R,W)"

# 2) 远程状态后端配置只读核对：AWS S3（版本化/加密/PAB/策略/锁表）
aws s3api get-bucket-versioning --bucket <BACKEND_BUCKET> --profile <PROFILE> --output json
aws s3api get-bucket-encryption --bucket <BACKEND_BUCKET> --profile <PROFILE> --output json
aws s3api get-public-access-block --bucket <BACKEND_BUCKET> --profile <PROFILE> --output json
aws s3api get-bucket-policy-status --bucket <BACKEND_BUCKET> --profile <PROFILE> --output json
aws s3api get-bucket-policy --bucket <BACKEND_BUCKET> --profile <PROFILE> --output json 2>/dev/null | head -60
aws s3api get-bucket-lifecycle-configuration --bucket <BACKEND_BUCKET> --profile <PROFILE> --output json 2>/dev/null | head -60
aws dynamodb describe-table --table-name <LOCK_TABLE> --profile <PROFILE> --query 'Table.{Name:TableName,Status:TableStatus,SSE:SSEDescription,DeletionProtection:DeletionProtectionEnabled}' --output json 2>/dev/null
aws dynamodb describe-continuous-backups --table-name <LOCK_TABLE> --profile <PROFILE> --output json 2>/dev/null | head -40
# GCS：版本化/统一访问/保留/加密/IAM
gcloud storage buckets describe gs://<BACKEND_BUCKET> --project <PROJECT_ID> --format=json 2>/dev/null | jq '{name,versioning,iam_configuration,encryption,retentionPolicy,lifecycle}'
gcloud storage buckets get-iam-policy gs://<BACKEND_BUCKET> --project <PROJECT_ID> --format=json 2>/dev/null | head -60
# Azure Blob：容器/账户版本化、软删除、公共访问、网络规则
az storage account show --name <STORAGE_ACCOUNT> --resource-group <RESOURCE_GROUP> \
  --query '{allowBlobPublicAccess,allowSharedKeyAccess,minimumTlsVersion,publicNetworkAccess,networkRuleSet.defaultAction,encryption,blobServiceProperties}' -o json 2>/dev/null
az storage container show --account-name <STORAGE_ACCOUNT> --name <CONTAINER> --auth-mode login --query '{name,publicAccess}' -o json 2>/dev/null

# 3) 漂移检测：只读计划（不 apply，建议避开并发 apply）
# 退出码：0=无变更，2=有变更/漂移，1=错误；-lock=false 避免在远程后端创建锁（审计取舍）
set +e
terraform -chdir=<TF_DIR> plan -input=false -lock=false -detailed-exitcode -out=<PLAN_FILE> > <PLAN_TEXT_LOG> 2>&1
rc=$?
set -e
echo "plan_exit=$rc"
terraform -chdir=<TF_DIR> show -json <PLAN_FILE> > <PLAN_JSON> 2>/dev/null
# 计划变更摘要（不打印 before/after 的敏感值）
jq -r '.resource_changes[]? | [.address, (.change.actions|join("+")), (.change.after_unknown|tostring), (.module_address // "-")] | @tsv' <PLAN_JSON> 2>/dev/null | head -100
jq -r '.resource_changes[]? | select((.change.actions | join("+")) != "no-op") | .address' <PLAN_JSON> 2>/dev/null | wc -l
jq -r '.resource_drift[]? | [.address, (.change.actions|join("+"))] | @tsv' <PLAN_JSON> 2>/dev/null | head -100
# 仅查看与敏感键相关的变更字段名（不输出值）
jq -r '.resource_changes[]? | select((.change.actions|join("+")) != "no-op") | [.address, ((.change.after // {}) | keys_unsorted | map(select(test("password|secret|token|key|connection";"i"))) | join(","))] | @tsv' <PLAN_JSON> 2>/dev/null | head -40

# 4) 仅刷新视角的状态漂移（只输出计划，不写状态；需目标版本支持 -refresh-only）
set +e
terraform -chdir=<TF_DIR> plan -input=false -lock=false -refresh-only -detailed-exitcode > <REFRESH_PLAN_LOG> 2>&1
echo "refresh_plan_exit=$?"
set -e
```

参数简述：`-chdir` 指定工作目录且无需 `cd`；`-detailed-exitcode` 让 `plan` 在存在 diff 时返回 2，便于 CI/脚本判断；`-input=false` 禁止交互；`-lock=false` 只读审计时避免写锁（正式变更仍应加锁）；`-refresh-only` 与 `-out` 只生成本地文件，不修改远端状态；`stat -c` 在 GNU Linux 上查看权限，macOS 使用 `stat -f '%Lp %Su:%Sg %z %N'`，Windows 用 `icacls`。

## 预期输出或字段样例

- `terraform version` 输出 `Terraform v1.x.y` 与 provider 版本；`workspace show` 输出 `default` 或 `<WORKSPACE>`。
- `plan -detailed-exitcode`：退出码 `0` 表示配置与远端当前一致（计划无变更）；`2` 表示存在创建/更新/删除（可能是配置改动、云端带外漂移或 provider 刷新差异）；`1` 表示错误（语法、认证、后端锁/网络等）。`<PLAN_TEXT_LOG>` 末尾行形如 `Plan: 1 to add, 2 to change, 0 to destroy.`。
- `<PLAN_JSON>` 中 `resource_changes[]` 元素形如：`{"address":"aws_s3_bucket.logs","module_address":"module.audit","change":{"actions":["update"],"before":{...},"after":{...},"after_unknown":{...}}}`；`resource_drift[]`（`terraform show -json` 在支持版本中包含，写卡时核对）表示刷新阶段发现的带外变化。
- 状态敏感路径扫描输出（合成，仅路径）：`resources.0.instances.0.attributes.password`、`resources.3.instances.0.attributes.connection_string`、`resources.5.instances.0.attributes.token`；说明状态含明文凭据，需访问控制、加密后端与历史版本清理。
- 本地状态权限异常样例：`664 root:root`（组/其他可读）或 `icacls` 显示 `BUILTIN\Users:(I)(R)`；期望为仅运行用户与受控服务账号可读写（如 `600` 或 Windows 等价 ACL）。
- Git 泄露样例：`terraform.tfstate` 出现在 `git ls-files` 输出；`check-ignore` 无输出；`.gitignore` 应忽略 `*.tfstate`、`*.tfstate.*`、`.terraform/`、`*.tfplan`、含敏感变量的 `*.tfvars`。
- 远程后端期望：S3 `Versioning.Status=Enabled`、`PublicAccessBlockConfiguration` 四项 `true`、`ServerSideEncryptionConfiguration` 为 `AES256`/`aws:kms`；DynamoDB 锁表 `SSEDescription` 启用与保护/备份策略符合基线；GCS `versioning.enabled=true`、`iam_configuration.uniformBucketLevelAccess.enabled=true` 且 IAM 仅限最小服务账号；Azure 容器 `publicAccess=None`、账户 `allowBlobPublicAccess=false`、版本化/软删除开启。
- 漂移判断要点：`plan` 为 `2` 时先在 `<PLAN_TEXT_LOG>`/`<PLAN_JSON>` 区分 `resource_drift`（带外变更）与配置改动（对应当前 Git 期望）；若 `actions` 含 `delete`/`replace`（`["delete","create"]`），核对是否由漂移导致资源被重建；无法区分时用云只读 `describe`/`get` 对照计划 `before` 字段，不在本卡内 apply。

## 失败或空结果判据

- `terraform init` 报 `Failed to query available provider packages`/`Error: Failed to get existing workspaces`：离线或网络/凭据/后端不可达；不要把它当作无漂移；使用已初始化的只读副本或获授权后重试。
- `plan` 退出码 `1` 且报 `Error: No valid credential sources found`/`AccessDenied`/`Unsupported argument`：provider 认证失败、权限不足或版本不兼容；核对 `terraform version`、`AWS_PROFILE`/`GOOGLE_APPLICATION_CREDENTIALS` 等只读凭据与 provider 约束。
- `plan` 报 `Error acquiring the state lock`：他人正在 apply 或锁未释放；本卡不执行 `force-unlock`（会破坏并发保护），改在窗口外检查或经授权处理。
- `plan` 退出码 `2` 不是错误：表示计划有变更/漂移；需按资源地址与敏感字段名分类，确认是否预期。`0` 也不绝对等于无漂移：若使用了 `-refresh=false` 或 provider 未读取某资源字段，可能掩盖带外变更。
- `show -json` 报 `The plan file could not be read`/为空：`<PLAN_FILE>` 不存在、来自不同工作目录/版本或写入失败；重新在目标工作目录生成，勿用旧计划跨版本解释。
- `jq` 扫描无输出：状态可能已加密（如 Terraform Cloud/加密后端）、为空状态或键名不含匹配词；需区分“无敏感字段”与“未扫描到内容”，结合资源类型、provider 与后端加密情况判断。
- 状态文件不存在：可能使用远程后端（本地无 `.tfstate`）或工作目录错误；用 `backend` 配置与 `terraform workspace show` 核对，不能假设无状态。
- 权限命令无输出：Linux `stat`/Windows `icacls` 对路径无权限或文件不存在；先核对路径与运行用户，勿直接改 ACL（加固命令仅作授权维护参考）。
- 云侧后端检查报 `AccessDenied`/`PERMISSION_DENIED`：缺少只读权限；记录命令并申请授权，不下载状态对象、不修改桶配置。
- `-refresh-only` 在不支持版本报错：少量旧版 CLI 不支持该参数；改用 `plan -detailed-exitcode` 并结合云侧只读对照，不升级工具或改状态。

## 对应事件与日志字段

- 状态后端访问审计：S3 服务器访问日志/CloudTrail 数据事件记录对 `<STATE_PATH>` 的 `GetObject`/`PutObject`/`DeleteObject`（`requestParameters.bucketName`、`requestParameters.key=<KEY>`、`userIdentity.arn`、`sourceIPAddress`、`eventTime`、`eventID`）；GCS Cloud Audit `storage.objects.get`/`create`/`delete`（`protoPayload.resourceName`、`authenticationInfo.principalEmail`、`requestMetadata.callerIp`）；Azure Storage 诊断日志/Activity Log 对 Blob 与容器属性读取、写入记录。
- 后端配置变更事件：CloudTrail `PutBucketVersioning`、`PutBucketEncryption`、`PutBucketPolicy`、`PutBucketAcl`、`PutPublicAccessBlock`、`DeleteBucketPolicy`、`DeleteBucketEncryption`、`DeleteBucketLifecycle`；GCP `storage.buckets.patch`/`storage.buckets.setIamPolicy`；Azure `Microsoft.Storage/storageAccounts/write`、`.../blobServices/containers/write`。字段含 `eventName`、`requestParameters`、`responseElements`、`userIdentity.arn`、`sourceIPAddress`、`errorCode`。
- 变更执行审计：CI/Agent 日志 `<LOG_PATH>` 包含 `terraform plan`/`apply` 命令、退出码、`<PLAN_FILE>` 哈希、Git 提交；若 Terraform Cloud/Enterprise 启用审计日志，记录 `actor`、`workspace`、`run` 状态与计划/应用时间。
- 关联判读：状态桶的未预期 `GetObject`（尤其非 CI 角色/外部 IP）可能意味着凭据或状态泄露；后端桶/锁表被删除或权限放开需与 `PutBucketPolicy`/IAM 变更事件关联；计划/应用日志的 `resource_changes[].actions` 与云 API 变更事件时间线对齐可复核是否经 IaC 执行。事件唯一键使用 `eventID`/`insertId`（数值 `<EVENT_ID>` 不适用）。
- 边界：本卡未执行 `terraform plan`；实际 `resource_drift` 字段与 `after_unknown`/sensitive 标记随 Terraform/OpenTofu 版本变化，写卡时核对。

## 来源与许可

- 来源：Terraform 官方文档——State（https://developer.hashicorp.com/terraform/language/state）、Backends（https://developer.hashicorp.com/terraform/language/backend）、CLI `plan`/`show`/`state`（https://developer.hashicorp.com/terraform/cli/commands）、Sensitive Data 与 State 安全建议；OpenTofu 文档（https://opentofu.org/docs/）；AWS S3/DynamoDB 后端文档（https://developer.hashicorp.com/terraform/language/backend/s3）；GCS 后端文档；Azure Blob 后端文档；Git `ls-files`/`check-ignore` 文档。
- 版本：对照 Terraform 1.5+ 与 OpenTofu 1.6+ 文档；`plan`/`show` 字段与 `resource_drift` 支持随版本变化，取得时间 2026-12-24，上线前在目标 CLI 版本与后端类型复核。
- 许可：本卡为库内自写，采用 MIT；HashiCorp/OpenTofu/AWS/Google/Microsoft 文档版权归各自发布者，仅作事实核对，未复制原文；第三方材料遵守原许可。
- 适用条件：仅用于本人管理或已取得书面授权的 IaC 仓库与云环境只读审计；状态文件、计划文件、后端名称与日志属高敏感数据，按授权范围保存并限制访问；不执行 `apply`/`destroy`/状态写操作，不修改后端配置、权限或锁。

## 证据状态

文档核对。本卡未在真实 Terraform/OpenTofu 工作区或云后端执行命令，未生成或采集真实状态/计划文件；命令、退出码与字段判据依据官方文档与 CLI 参考整理，上线前需在目标版本、后端类型与只读权限下复核输出差异。
