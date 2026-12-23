# 云 CLI 凭据缓存（R-POST-09）

服务：AWS/GCP/Azure CLI 与 kubectl/docker 配置 ｜ 端口：— ｜ 动作：核对各云 CLI 是否安装及其本地凭据缓存文件位置与查询命令 ｜ 工具：`Get-Command`、`Test-Path`、`aws`、`az`、`gcloud`、`kubectl`、`docker` ｜ 适用系统与版本：Windows 10/11；各 CLI 需单独安装；Linux 路径为 `~/.aws` 等 ｜ 前提：授权主机；只查看本地配置与当前登录状态，不调用云端接口 ｜ 占位符：`<PROFILE>` ｜ 证据状态：靶场实测

## 安装与缓存位置

`foreach ($c in "aws","az","gcloud","kubectl","docker") { $x = Get-Command $c -ErrorAction SilentlyContinue; if ($x) { "$c -> $($x.Source)" } else { "$c -> not installed" } }`
条件：先确认目标机安装了哪些云 CLI 时使用。
作用：逐个输出来源路径或 `not installed`；本批靶场五个均未安装，因此后续只核对文件存在性。
`foreach ($p in ".aws\credentials",".azure\accessTokens.json",".kube\config",".docker\config.json","AppData\Roaming\gcloud\credentials.db") { "$p : $(Test-Path (Join-Path $env:USERPROFILE $p))" }`
条件：核对各云 CLI 的默认本地凭据文件是否存在时使用。
作用：AWS 静态密钥在 `~/.aws/credentials`；Azure CLI 令牌在 `~/.azure/accessTokens.json`（新版为 MSAL 缓存）；GCP 在 `gcloud\credentials.db`；kubectl 在 `~/.kube/config`；Docker 在 `~/.docker/config.json`。
`aws sts get-caller-identity --profile <PROFILE>`
条件：确认某个 AWS profile 对应哪条身份时使用（需 CLI 与网络）。
作用：返回 Account、UserId 与 Arn；凭据失效时返回 `InvalidClientTokenId` / `ExpiredToken`。
`az account show`
条件：查看当前 Azure CLI 登录上下文时使用。
作用：输出订阅 id、tenantId 与 user；未登录时要求交互登录，应避免在无交互会话中调用。
`gcloud auth list --filter=status:ACTIVE --format="value(account)"`
条件：确认 GCP 当前激活的账户时使用。
作用：输出激活账户；无配置时提示 `No credentialed accounts`。
`kubectl config get-contexts`
条件：查看 kubeconfig 中可用的集群上下文与当前上下文时使用。
作用：输出 CURRENT、NAME、CLUSTER、AUTHINFO；只有名称没有密钥内容，密钥在 `users` 段的 token 或客户端证书。

## 预期输出与失败分支

- 本批靶场 CLI 均未安装、五个默认凭据文件均不存在，输出对应 `not installed` 与 `False`。
- 云 CLI 命令在未安装时返回 `CommandNotFoundException`；无网络时 `aws sts` 等会超时，应在离线环境只用本地文件判断。
- Azure CLI 新版凭据位置为 `~/.azure/msal_token_cache.json`，旧版为 `accessTokens.json`，两处都要查。
- Docker 的 `config.json` 中 `auths` 可能只是 Base64 用户名口令；没有文件不代表系统无容器镜像凭据（Windows 另有 Credential Manager）。

## 判读要点

- 云 CLI 缓存是明文/弱保护凭据，价值高；获取后应先在本地查看身份与权限范围，不在卡内记录真实账户。
- Windows 用户目录与 WSL 的 `~/.aws` 可能各有一份，需分别检查；容器的 `~/.kube/config` 见 [数据定位](数据定位.md)。
- S3/Blob/GCS 枚举方法见云与容器专题 [云SaaS红队命令卡](../../../云与容器/云SaaS红队/命令卡/README.md)。

## 对应检测观测

- 读取 CLI 配置文件属普通文件访问，检测噪声低；后续 CLI 调用会在云审计日志留下 `GetCallerIdentity`、`ListBuckets` 等记录。
- 云侧检测见 [云SaaS红队命令卡](../../../云与容器/云SaaS红队/命令卡/README.md) 与身份权限专题。

## 相关

- 上级索引：[后渗透命令卡 README](README.md)；同批：[凭据文件](凭据文件.md)、[凭据分类](凭据分类.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场中对应系统工具实测与官方文档核对整理。
