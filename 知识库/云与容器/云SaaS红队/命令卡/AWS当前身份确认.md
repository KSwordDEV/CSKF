# AWS 当前身份确认（R-CLD-01）

- 服务：AWS STS / IAM 身份服务与 EKS 集群接入 ｜ 端口：443/tcp ｜ 动作：确认 AWS CLI 当前使用的凭据来源、区域与调用者身份，列出/切换 profile，读取 EKS 集群并生成隔离 kubeconfig ｜ 工具：`aws`（AWS CLI v2） ｜ 适用系统与版本：AWS CLI 2.38.1（原卡核对 2.36.17）；EKS API 与 kubeconfig 格式按目标集群 ｜ 前提：已配置环境变量、SSO/共享凭据文件或实例角色之一；profile 可能含长期密钥，优先 SSO/角色；`update-kubeconfig` 会写入或合并 kubeconfig，只在测试账号/测试集群使用并清理 ｜ 占位符：`<ACCESS_KEY>`、`<SECRET_KEY>`、`<REGION>`、`<TARGET_IP>`、`<PORT>`、`<PROFILE>`、`<CLUSTER_NAME>`、`<KUBECONFIG_FILE>`、`<CLUSTER_ALIAS>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-204 补写）

## 凭据来源

`aws configure list`
条件：确认当前 shell 的 access key/secret key/region 来自环境变量、配置文件还是未设置时使用。
作用：`configure list` 以 NAME/VALUE/TYPE/LOCATION 表格显示凭据来源，并对 key 值做掩码。
`AWS_ACCESS_KEY_ID=<ACCESS_KEY> AWS_SECRET_ACCESS_KEY=<SECRET_KEY> AWS_DEFAULT_REGION=<REGION> aws sts get-caller-identity --output json`
条件：临时凭据或环境变量优先于共享凭据文件时使用；不要在历史记录留下真实值。
作用：三个环境变量分别提供 access key、secret 与默认区域，`get-caller-identity` 返回身份，`--output json` 输出 JSON。
`env -u AWS_ACCESS_KEY_ID -u AWS_SECRET_ACCESS_KEY -u AWS_SESSION_TOKEN -u AWS_PROFILE AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_CONFIG_FILE=/dev/null aws sts get-caller-identity --region <REGION>`
条件：验证「无凭据」分支和错误回显时使用；只读空配置文件即可触发。
作用：`env -u` 清除环境变量，两个 `AWS_*FILE` 指向空文件屏蔽共享配置，`--region` 显式给区域避免先触发 `NoRegion`。

## 身份查询

`aws sts get-caller-identity --output json`
条件：拿到凭据后第一件事确认当前身份、账号与 ARN 时使用。
作用：`--output json` 输出 `UserId`、`Account`、`Arn` 三个字段。
`aws --endpoint-url http://<TARGET_IP>:<PORT> sts get-caller-identity --output json`
条件：测试模拟端点或自定义 STS 端点时使用；公有 AWS 不需要 `--endpoint-url`。
作用：`--endpoint-url` 覆盖默认 STS 地址，其余参数同上。

## Profile 与 EKS 接入（R-KALI-204 补写）

`aws configure list-profiles`
条件：需要枚举本机可用 profile、确认当前账号候选时使用；只读，不显示密钥值。
作用：列出 `~/.aws/config`/credentials 中的 profile 名称；profile 可能是 SSO、角色或静态密钥，名称本身不代表权限。

`aws sts get-caller-identity --profile <PROFILE> --region <REGION> --output json`
条件：已选定测试 profile 与区域，需要确认实际调用者身份时使用；只读。
作用：返回账号、用户/角色 ARN；与 `aws configure list` 的来源交叉核对，确认没有误用生产或长期密钥 profile。

`aws configure --profile <PROFILE>`
条件：仅在授权测试账号、确实需要新建/更新 profile 时交互使用；优先 SSO/角色，不要把长期 access key 写入共享配置。
作用：交互输入 access key/secret/region/output，写入 `~/.aws/credentials`/config，可能覆盖同名 profile；设置文件权限并避免提交仓库，测试后删除或轮换。

`aws eks describe-cluster --name <CLUSTER_NAME> --region <REGION> --profile <PROFILE> --query 'cluster.{name:name,endpoint:endpoint,status:status,version:version}' --output json`
条件：已确认测试集群、区域与 `eks:DescribeCluster` 权限，需要只读核对集群端点/状态/版本时使用。
作用：返回集群名称、API endpoint、状态与版本；集群需为 ACTIVE 才有可用 endpoint，CA 数据与鉴权仍由 kubeconfig/集群决定。

`aws eks update-kubeconfig --name <CLUSTER_NAME> --region <REGION> --profile <PROFILE> --dry-run`
条件：需要先预览生成的 kubeconfig、避免写入默认文件时使用；只读输出。
作用：把构造的 kubeconfig 打印到 stdout 而不写文件；检查 context、cluster server 与证书数据，再决定是否落盘。

`aws eks update-kubeconfig --name <CLUSTER_NAME> --region <REGION> --profile <PROFILE> --kubeconfig <KUBECONFIG_FILE> --alias <CLUSTER_ALIAS>`
条件：已确认测试集群和隔离 kubeconfig 路径，且允许写入/合并本地文件时使用；不要覆盖生产默认 `~/.kube/config`。
作用：把 EKS 集群写入 `<KUBECONFIG_FILE>` 并设置 `<CLUSTER_ALIAS>` 上下文；同名集群配置会被覆盖，`--kubeconfig` 可隔离；随后用 `kubectl --kubeconfig <KUBECONFIG_FILE> get nodes` 验证，实际权限仍受集群 RBAC/access entry 限制。

## 预期输出与失败分支

- `aws configure list`：`access_key : ****************XXXX : env` 或 `shared-credentials-file`；`region : <REGION> : config-file / env`；未配置时为 `<not set>`。
- 成功：JSON 含 `"UserId": "AIDA.../AROA..."`、`"Account": "<12位账号>"`、`"Arn": "arn:aws:iam::<账号>:user/<用户名>"`。
- 缺少区域：`An error occurred (NoRegion): You must specify a region...`，`rc=253`。
- 缺少凭据：`An error occurred (NoCredentials): Unable to locate credentials...`，`rc=253`。
- 端点不可达：`Could not connect to the endpoint URL: "http://<TARGET_IP>:<PORT>/"`，`rc=255`。
- `The config profile (<PROFILE>) could not be found`：profile 名拼写/文件路径错误；用 `aws configure list-profiles` 核对，SSO profile 还需先 `aws sso login --profile <PROFILE>`。
- `aws configure --profile` 覆盖已有凭据：交互写入会更新同名 profile；先备份/确认 profile 归属，优先 SSO/角色，测试后删除或轮换长期密钥。
- EKS `ResourceNotFoundException`/`AccessDeniedException`：核对集群名、区域、profile 与 `eks:DescribeCluster`；不要用更高权限账号绕过授权。
- `update-kubeconfig` 写错文件/合并冲突：同名集群会覆盖，`--kubeconfig` 应指向隔离文件；先用 `--dry-run` 检查，避免污染默认 `~/.kube/config`。
- `kubectl` 返回 `Unauthorized`/`Forbidden`：kubeconfig 已生成但集群 RBAC/access entry 未授权；这是集群鉴权结果，不代表 kubeconfig 损坏。
- kubeconfig/证书数据泄露：文件含 cluster endpoint、CA 与用户凭据引用；限制权限、不要提交仓库，测试后删除隔离 kubeconfig 并清理 profile。

## 对应检测观测

- CloudTrail 中的 `GetCallerIdentity` 调用、调用者 ARN 与 User-Agent。
- 异常来源 IP/时间对 `sts` 与 `iam` API 的访问，见 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 身份枚举与跨账号探测，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。
- EKS/本地文件：CloudTrail `DescribeCluster` 与调用者 ARN、EKS 控制面审计日志中的 kubectl 请求、kubeconfig 文件写入/读取和 `aws configure` 对 `~/.aws` 的修改；关注测试账号外的集群名、异常 region 与非维护窗口。
- ATT&CK：凭据/profile 读取对应 T1552（Unsecured Credentials），EKS 集群与工作负载发现对应 T1613（Container and Resource Discovery）；本卡只做身份/集群只读核对与隔离 kubeconfig 生成。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 aws-cli 2.36.17 靶场实测及 `aws help`、`aws sts get-caller-identity help`。
- R-KALI-204 补写（`文档核对`）：AWS CLI 2.38.1（Kali awscli 包）的 `configure list-profiles`/`configure --profile`、`sts get-caller-identity --profile`、`eks describe-cluster`、`eks update-kubeconfig` 的 `--name`/`--region`/`--profile`/`--kubeconfig`/`--alias`/`--dry-run` 语义与 kubeconfig 写入/合并规则；未连接真实 AWS/EKS。取得 2027-01-01 UTC。
