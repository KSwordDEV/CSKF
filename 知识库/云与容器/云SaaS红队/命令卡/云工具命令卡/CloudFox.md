# CloudFox 多云枚举与分析（R-CLD2-02）

- 服务：AWS IAM/S3/EC2/EKS/Lambda 等、Microsoft Entra ID 与 Azure ARM ｜ 端口：443/tcp（或本地模拟端点 `<TARGET_IP>:<PORT>`） ｜ 动作：列出模块、按 profile/租户运行 AWS 与 Azure 枚举模块并导出表格/文件 ｜ 工具：`cloudfox` ｜ 适用系统与版本：Linux/macOS/Windows；CloudFox 2.0.5（核对 `cloudfox --help`） ｜ 前提：目标账号/租户已授权；AWS 使用已配置的只读 profile，Azure 使用 `az login` 或等价凭据；模块会调用大量只读 API ｜ 占位符：`<AWS_PROFILE>`、`<TENANT_ID>`、`<OUTPUT_DIR>`、`<ACCOUNT_ID>`、`<USER_NAME>` ｜ 证据状态：文档核对

## 版本与模块确认

`cloudfox --help`
条件：首次运行或需要确认本机版本与顶层子命令时使用。
作用：打印 AWS 与 Azure 子命令、通用参数及版本信息入口。
`cloudfox aws --help`
条件：需要查看 AWS 模块名（如 `inventory`、`permissions`、`principals`、`iam-simulator`、`all-checks`）及 `-p/-a/-o/-y` 参数时使用。
作用：输出所有 AWS 可用模块与参数说明，不调用云端 API。
`cloudfox azure --help`
条件：需要确认 Azure 模块（`inventory`、`rbac`、`storage`、`vms`、`whoami`）与 `-m/-t/-s/--outdir` 参数时使用。
作用：输出 Azure 可用模块与租户、订阅、输出目录参数说明。

## AWS 枚举

`cloudfox aws -p <AWS_PROFILE> -y --outdir <OUTPUT_DIR> inventory`
条件：需要先了解账号规模、常用区域与资源基线时使用；profile 应来自 AWS CLI 配置文件。
作用：`-p` 选择 profile，`-y` 非交互运行，`--outdir` 指定输出目录；`inventory` 汇总账号区域与资源分布。
`cloudfox aws -p <AWS_PROFILE> -y --outdir <OUTPUT_DIR> principals`
条件：需要枚举 IAM 用户与角色清单，作为权限分析输入时使用。
作用：运行 `principals` 模块输出用户/角色信息，并写入输出目录供后续模块使用。
`cloudfox aws -p <AWS_PROFILE> -y --outdir <OUTPUT_DIR> permissions`
条件：需要按主体列出 IAM 权限时使用；API 调用量较大。
作用：`permissions` 枚举各 IAM 主体的权限信息并生成模块输出。
`cloudfox aws -p <AWS_PROFILE> -y --outdir <OUTPUT_DIR> iam-simulator`
条件：需要对 IAM 策略做模拟求值、筛选可能提权或横向路径时使用；需要 `iam:SimulatePrincipalPolicy`。
作用：包装 AWS IAM `SimulatePrincipalPolicy`，把求值结果写入输出目录。
`cloudfox aws -p <AWS_PROFILE> -y --outdir <OUTPUT_DIR> all-checks`
条件：需要对单账号执行除 `outbound-assumed-roles` 外的全部检查时使用；运行时间长、API 调用多。
作用：依次执行多个 AWS 检查模块并在 `<OUTPUT_DIR>` 留存结果。
`cloudfox aws -a -y --outdir <OUTPUT_DIR> permissions`
条件：AWS CLI 配置了多个 profile，需要逐个 profile 枚举权限时使用。
作用：`-a/--all-profiles` 遍历所有 profile；`-p` 与 `-a` 按工具要求二选一或配合使用。

## Azure 枚举

`cloudfox azure -m --outdir <OUTPUT_DIR> whoami`
条件：已通过 Azure CLI 登录，需要确认当前可用会话与租户身份时使用。
作用：`whoami` 列出可用 Azure CLI 会话；`-m/--merged-table` 合并所有订阅表格。
`cloudfox azure -m -t <TENANT_ID> --outdir <OUTPUT_DIR> rbac`
条件：需要按租户/订阅查看角色分配与主体权限时使用。
作用：`-t` 指定租户，`rbac` 输出 Azure RBAC 角色分配表并写入输出目录。
`cloudfox azure -m -t <TENANT_ID> --outdir <OUTPUT_DIR> inventory`
条件：需要枚举 Azure 资源组、资源及位置分布时使用。
作用：`inventory` 汇总租户内资源位置与类型，便于发现高价值资源。

## 预期输出与失败分支

- `cloudfox --help`/`cloudfox aws --help`/`cloudfox azure --help`：显示子命令、模块名与参数；`-y` 表示非交互模式；`--outdir` 默认 `~/.cloudfox`。
- AWS 模块启动时会打印 `AWS Caller Identity: arn:aws:iam::<ACCOUNT_ID>:user/<USER_NAME>`；正常完成后在 `<OUTPUT_DIR>` 生成该模块的表格/文件，具体文件名随模块变化。
- 本地模拟端点验证中，`cloudfox aws -p <AWS_PROFILE> -y --outdir <OUTPUT_DIR> inventory` 与 `principals` 完成了调用者身份查询，但未生成输出文件；因此该卡按文档核对记录，使用前需在真实授权账号或完整模拟端点复核模块输出。
- 常见失败：profile 不存在报找不到配置；凭据缺失或过期报 `NoCredentialProviders`/`NoCredentials`；权限不足时模块报 `AccessDenied`；Azure 未登录报会话/凭据错误。
- 大量模块并发调用可能被云审计或防护规则观测；输出目录可能包含敏感资源与权限数据，需存放在受控位置。

## 对应检测观测

- AWS CloudTrail 中同一调用者连续执行多个只读 API（IAM、S3、EC2、EKS、Lambda 等），特别是 `List*`/`Get*` 与 `SimulatePrincipalPolicy` 的组合，见 [AWS 权限求值检测映射](../../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- Entra ID 与 Azure ARM 的目录读取、角色分配与资源枚举，见 [云身份与 OAuth 滥用检测映射](../../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- 目标侧以云审计、Entra ID 登录日志、Azure Activity Log 与 GuardDuty/Defender 为主；CloudFox 本地输出文件是攻击侧痕迹。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 CloudFox 2.0.5 `--help`、`aws --help`、`azure --help` 输出整理；AWS 模块在隔离模拟端点的调用者身份查询已核对，完整输出与 Azure 模块按工具文档核对；CloudFox 上游许可以 NCC Group 仓库为准。
