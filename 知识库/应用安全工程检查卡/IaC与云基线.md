# IaC 与云基线检查

适用系统与版本：Terraform/OpenTofu 1.5+、Checkov 3.x、AWS CLI v2（示例以 AWS 资源为主） ｜ 权限与前提：对代码仓库有只读权限，对云账号有 `Describe*`/`Get*`/`List*` 只读权限；`<TF_DIR>` 为 IaC 目录，`<PLAN_JSON>` 为计划 JSON 文件 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-ENG-06`；机制解释见 [IaC 与配置生命周期](../云与容器/IaC与配置生命周期/README.md)、[AWS 安全架构](../云与容器/AWS安全架构/README.md)、[Infrastructure as Code 安全速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Infrastructure_as_Code_Security_Cheat_Sheet.md) 与 [安全云架构速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Secure_Cloud_Architecture_Cheat_Sheet.md)。

## 适用系统与版本

- Terraform / OpenTofu：`plan -out` 与 `show -json` 的计划格式在 1.5+ 稳定；本卡只读地生成计划文件，不执行 `apply`。
- Checkov：3.x 支持 `--framework terraform_plan` 读取 `terraform show -json` 的输出；规则 ID 随版本变化，发现偏离时按实际版本核对规则名。
- AWS CLI v2：`--query` 使用 JMESPath；`<REGION>`、`<BUCKET>`、`<USER>`、`<PRINCIPAL_ARN>`、`<RESOURCE_ARN>` 均为占位符。

## 权限与前提

- 本地已安装 `terraform`（或 `tofu`）、`checkov`、`jq`、`aws`，且 `aws configure` 或环境变量指向授权账号；禁止在未知账号执行。
- 云侧只读权限至少包含 `s3:GetPublicAccessBlock`、`s3:GetBucketEncryption`、`iam:ListAttachedUserPolicies`、`iam:SimulatePrincipalPolicy`、`ec2:DescribeVolumes`、`rds:DescribeDBInstances`、`cloudtrail:DescribeTrails`。
- 计划文件 `<PLAN_JSON>` 可能包含资源配置细节，按内部资料保管，不提交到公开仓库。

## 完整命令

生成计划并做 IaC 静态基线检查：

```bash
# 仅初始化模块与后端校验，不连接远端状态做写操作
terraform -chdir=<TF_DIR> init -backend=false
terraform -chdir=<TF_DIR> plan -out=<PLAN_FILE>
terraform -chdir=<TF_DIR> show -json <PLAN_FILE> > <PLAN_JSON>

# 对计划 JSON 执行 IaC 安全规则检查（--compact 仅输出摘要）
checkov -f <PLAN_JSON> --framework terraform_plan --compact

# 从计划中提取公开暴露相关字段（按资源类型局部筛选）
jq -r '.planned_values.root_module.resources[]
  | select(.type=="aws_s3_bucket" or .type=="aws_s3_bucket_public_access_block"
           or .type=="aws_security_group" or .type=="aws_instance" or .type=="aws_db_instance")
  | [.type, .address, (.values.publicly_accessible // .values.associate_public_ip_address // "n/a"),
     (.values.block_public_acls // "n/a")] | @tsv' <PLAN_JSON>
```

`-chdir` 指定 IaC 目录；`init -backend=false` 避免改动远端状态；`plan -out` 保存计划供复算；`show -json` 导出结构化计划；`//` 是 JMESPath 式的空值回退写法，此处用于 `jq` 的 `//` 运算符。

云上实际配置检查（只读）：

```bash
# S3 公开访问阻断与服务端加密
aws s3api get-public-access-block --bucket <BUCKET> --region <REGION>
aws s3api get-bucket-encryption --bucket <BUCKET> --region <REGION>

# IAM 最小权限证据：列出附加策略，并对关键动作做权限模拟
aws iam list-attached-user-policies --user-name <USER> --query 'AttachedPolicies[].PolicyName' --output text
aws iam simulate-principal-policy --policy-source-arn <PRINCIPAL_ARN> \
  --action-names s3:GetObject s3:PutObject --resource-arns <RESOURCE_ARN>

# 存储与数据库静态加密，以及审计通道状态
aws ec2 describe-volumes --region <REGION> --query 'Volumes[].[VolumeId,Encrypted]' --output text
aws rds describe-db-instances --region <REGION> --query 'DBInstances[].[DBInstanceIdentifier,StorageEncrypted]' --output text
aws cloudtrail describe-trails --region <REGION> --query 'trailList[].[Name,IsMultiRegionTrail,LogFileValidationEnabled,KmsKeyId]' --output text
```

`--query` 仅筛选所需字段，`--output text` 输出制表符分隔文本；`simulate-principal-policy` 的 `EvalDecision` 反映当前策略求值结果，不产生 IAM 变更。Azure/GCP 同类检查分别使用 `az storage account show` 与 `gcloud storage buckets describe`，字段映射写卡时核对。

## 预期输出或字段样例

```text
# checkov --compact（合成摘要）
FAILED CKV_AWS_18: Ensure the S3 bucket has access logging enabled
PASSED CKV_AWS_19: Ensure the S3 bucket has server-side encryption enabled
Checked: 42, Passed: 39, Failed: 3

# jq 计划提取
aws_s3_bucket  module.app.aws_s3_bucket.data  n/a  n/a
aws_instance   module.app.aws_instance.app     false  n/a

# aws s3api get-public-access-block
{"PublicAccessBlockConfiguration":{"BlockPublicAcls":true,"IgnorePublicAcls":true,"BlockPublicPolicy":true,"RestrictPublicBuckets":true}}

# aws iam simulate-principal-policy
"EvalDecision": "implicitDeny"
```

判读基线：四个 `Block*` 均为 `true`；`Encrypted` 为 `true`；`StorageEncrypted` 为 `true`；`IsMultiRegionTrail` 与 `LogFileValidationEnabled` 为 `true` 且 `KmsKeyId` 非空；`EvalDecision` 对未授权动作应为 `implicitDeny` 或 `explicitDeny`。计划中的 `publicly_accessible=false` 只说明计划状态，需与云上实际配置交叉核对。

## 失败或空结果判据

- `terraform init` 报后端或 provider 下载失败：离线环境需使用本地镜像或缓存；不要把初始化失败记成基线通过。
- `checkov` 输出 `Checked: 0`：计划文件不是 `terraform show -json` 格式或框架参数不匹配，核对 `<PLAN_JSON>` 顶层是否含 `planned_values`。
- `get-public-access-block` 报 `NoSuchPublicAccessBlockConfiguration`：该桶未配置公开访问阻断，属于缺口而非命令错误。
- `describe-volumes` 返回空列表：`<REGION>` 无 EBS 卷或权限不足，结合 `aws ec2 describe-regions` 与 IAM 拒绝信息区分。
- `simulate-principal-policy` 报 `AccessDenied`：调用者缺少 `iam:SimulatePrincipalPolicy` 权限，改由有只读审计权限的角色执行。
- 计划与云上结果不一致：可能存在带外手工变更（配置漂移），记录差异并核对变更审计，不在本卡内执行修复。

## 对应事件与日志字段

- AWS CloudTrail 日志 `<LOG_PATH>`（如 S3 桶 `<LOG_PATH>` 下的 JSON .gz 对象）：`eventTime`、`eventID`（UUID，非数值 `<EVENT_ID>`）、`eventSource`、`eventName`（如 `PutBucketPublicAccessBlock`、`CreateVolume`、`PutBucketPolicy`、`SimulatePrincipalPolicy`）、`userIdentity.arn`、`sourceIPAddress`、`requestParameters`、`responseElements`、`errorCode`。数值 `<EVENT_ID>` 不适用，写卡时核对账户审计配置。
- Terraform 执行日志 `<LOG_PATH>`（如 CI 任务的计划输出）：`terraform plan` 的 `resource_changes[].actions`、`planned_values.root_module.resources[].values`。
- 数值 `<EVENT_ID>` 写卡时核对；云审计事件的唯一键以 `eventID` 为准。

## 来源与许可

来源：项目补写，对照库内 [Infrastructure as Code 安全速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Infrastructure_as_Code_Security_Cheat_Sheet.md)、[安全云架构速查](../安全开发/应用安全工程/OWASP安全速查手册/cheatsheets/Secure_Cloud_Architecture_Cheat_Sheet.md)（OWASP Cheat Sheet Series，CC BY-SA 4.0）、[IaC 与配置生命周期](../云与容器/IaC与配置生命周期/README.md) 及 Terraform/OpenTofu、Checkov、AWS CLI 官方文档；工具与规则集版本写卡时核对；取得时间 2026-12-24；许可：原创补写部分 MIT，引用 OWASP 内容按 CC BY-SA 4.0，工具文档按原许可；适用条件：仅在授权账号与自有 IaC 仓库执行只读计划和权限模拟，不执行 `apply` 或策略变更。

证据状态：文档核对
