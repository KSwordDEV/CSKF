# 拆解注释：AWS SDK 凭证链与 IMDSv2 令牌校验

本文为逐函数/逐段中文注释与行号对照，不改写原文。归档源码位于 `../上游原文/aws-sdk-go-v2/`（提交 `1f2d1c43ff57449db87a022447f4e9adc5859158`，Apache-2.0，`LICENSE.txt` 与 `NOTICE.txt` 保留）和 `../上游原文/amazon-ec2-metadata-mock/`（提交 `bdf3096a6413e4e5ba90ea5890224f847f676faa`，Apache-2.0）。取得日期 2026-12-20。行号均对归档文件；未编译、未运行示例。

主文见 [机制与源码拆解](../机制与源码拆解.md)，检测侧见 [检测映射](../检测映射.md)。本页的 SDK 代码是**客户端如何选择凭据来源**，不等于 EC2/EKS 服务端强制策略；IMDS mock 代码只展示一套教学实现，不是 AWS 生产 IMDS。

## 1. `resolve_credentials.go`：SDK 如何形成候选链

### 1.1 常量与显式提供者（26–95 行）

```go
credSourceEc2Metadata      = "Ec2InstanceMetadata"
credSourceEnvironment      = "Environment"
credSourceECSContainer     = "EcsContainer"
httpProviderAuthFileEnvVar = "AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE"
```

- 26–32：候选来源字符串及 ECS 授权令牌文件环境变量名；检测“实际走了哪个来源”时可用这些 `CredentialSource` 值。
- 34–57：ECS IPv4 `169.254.170.2`、EKS IPv4 `169.254.170.23`、EKS IPv6 `fd00:ec2::23`，以及可替换的默认 container endpoint。地址是**允许列表**不是强制所有流量经该地址。
- 59–95：`resolveCredentials` 先尝试开发者显式传入的 `CredentialsProvider`；找到即用并包缓存（`resolveCredentialProvider`），找不到才走默认链。这是最高优先级分支，不涉及环境变量/IMDS。

### 1.2 `resolveCredentialChain`（97–137 行）

```text
sharedProfileSet = getSharedConfigProfile(other)         // 109
if sharedProfileSet: profile [...]                       // 115-116
else if env static keys: StaticCredentialsProvider      // 117-119
else if env WebIdentityTokenFilePath non-empty: assumeWebIdentity // 120-122
else: resolveCredsFromProfile [env, shared]              // 123-124
wrapWithCredentialsCache                                 // 130-131
```

- 第 109 行只检查程序化配置 `other` 是否显式设置了 profile名；为真时 profile 分支先于环境变量静态密钥分支。这是此提交实现顺序，不能只按一般文档描述推断。
- 118–119：`envConfig.Credentials.HasKeys()` 即 `AWS_ACCESS_KEY_ID` 与 `AWS_SECRET_ACCESS_KEY` 均存在（`env_config.go` 注释 120–134，`AWS_SECRET_KEY` 仅作后备），该分支直接创建 `StaticCredentialsProvider`。没有 EC2 回退优先级高于显式环境变量的逻辑。
- 120–122：存在 `AWS_WEB_IDENTITY_TOKEN_FILE` 时，将其中文件内容（后续 `assumeWebIdentity` 读取，此处仅传路径）连同 `AWS_ROLE_ARN`/`AWS_ROLE_SESSION_NAME` 用于 `AssumeRoleWithWebIdentity`；不会落回 IMDS，除非该调用失败后由上层业务重试/自行切换（本函数直接返回 err，见 126–128）。这是“显式来源失败不透传”的关键。
- 123–124：进入 profile 链，即使 profile 名字未给出也使用默认 profile；在该函数内部才可能走到 ECS 或 EC2 IMDS。
- 130–131：最终 `cfg.Credentials` 被包进并发安全缓存，凭据刷新时机由缓存层和各 provider 的 `Expires` 决定；环境静态密钥无过期时间。

### 1.3 `resolveCredsFromProfile`（139–207 行）

switch 顺序（140–197）：
1. `sharedConfig.Source != nil`（140–144）：递归解析 `source_profile`，把外层 profile 的角色假设建立在来源 profile 的凭据上；递归可能多层，源码未见显式环检测（不在此页推断运行时行为）。
2. profile 内 `aws_access_key_id`/`aws_secret_access_key`（146–152）：`StaticCredentialsProvider`，来源标记 profile。
3. `credential_source` 字段（154–156）→ `resolveCredsFromSource`（383–408）：可取值 `Ec2InstanceMetadata`、`Environment`、`EcsContainer`；`EcsContainer` 在 395–400 先试指向前缀的 relative path，再试 `AWS_CONTAINER_CREDENTIALS_FULL_URI`，两者都没有则报 `EcsContainer was specified as the credential_source...`。该命名来源切换不检查 `credential_source` 与 profile 内是否另有密钥（switch 先命中静态密钥分支，不会到这里）。
4. `web_identity_token_file`（158–163）：需要 RoleARN 才能假设；调用同样 `assumeWebIdentity`。
5. `sso_session`/legacy SSO（165–175）与 `login_session`（176–179）：依赖 SSO/登录令牌缓存，不在此页展开。
6. `credential_process`（180–184）：调用外部命令取凭据；执行任意命令的配置位置，属于凭据来源完整性边界，源码只调用 provider，不做命令白名单。
7. 环境变量 `AWS_CONTAINER_CREDENTIALS_RELATIVE_URI`（186–188）：拼成 `ecsContainerEndpoint + path` 并走 `resolveHTTPCredProvider`。
8. 环境变量 `AWS_CONTAINER_CREDENTIALS_FULL_URI`（190–192）：走带主机校验的 `resolveLocalHTTPCredProvider`。
9. default（194–196）：`resolveEC2RoleCredentials`，使用 `imds.NewFromConfig` 再向 EC2 角色凭据 provider 取临时密钥；通常是 profile 未含其他来源时的落点。

随后 202–204：若 profile 有 `RoleARN`，对上面得到的基础凭据调用 `credsFromAssumeRole`（STS AssumeRole）；否则 206 返回。即“先来源、再 AssumeRole 链”，与 `source_profile` 分支不同：`Source` 在末尾 202 也会再检查一次（如果该 profile 本身同时有 Source 和 RoleARN，可能先取 Source 凭据再假设 RoleARN，具体由调用栈决定）。

### 1.4 ECS/EKS 本地 HTTP 的边界（258–336 行）

`ecsContainerURI`（258–260）：`fmt.Sprintf("%s%s", ecsContainerEndpoint, path)`；它使用固定基础地址 `http://169.254.170.2`，所以 relative path 不能通过普通 URL 注入换host。

`isAllowedHost`/`isIPAllowed`（282–310）：
- host 若是 IP，直接判定；否则解析全部 DNS 地址，**所有**地址都必须允许（296–300）：
- 允许 IPv4/IPv6 loopback、ECS IPv4、EKS IPv4、EKS IPv6（305–309）。

`resolveLocalHTTPCredProvider`（312–336）：
- `url.Parse` 失败或 host 为空→错误；
- 仅当 `Scheme == "http"` 才做 `isAllowedHost` 校验（322–328）；非 http（如 https）不进入该分支，直接传给 `resolveHTTPCredProvider`，即 https 目标没有这几个 IP 限制。
- 不满足 loopback/EKS/ECS 的 http 主机返回 `invalid endpoint host, %q, only loopback/ecs/eks hosts are allowed`。
- 注意 DNS 解析结果与后续 HTTP 客户端可能再次解析之间存在 TOCTOU 潜在窗口，本页仅指出代码只做一次解析校验，不断言实际可利用性；源报告/推理区分见检测映射。

`resolveHTTPCredProvider`（338–381）：
- 若环境变量 `AWS_CONTAINER_AUTHORIZATION_TOKEN`（经 `authToken` 参数传入）非空，设置 `AuthorizationToken`（341–343）。
- 若 `AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE` 非空，设置 `AuthorizationTokenProvider`，每次调用重新 `os.ReadFile` 文件并返回一个字符串，读失败返回 `failed to read authorization token from %v: %v`（344–353）。**文件内容直接作为令牌**，没有在 SDK 这层做大小/空白/换行清理。
- 最终 `endpointcreds.New(url, ...)` 并包缓存（370–375）；刷新由 provider 返回的 `Expiration` 控制。
- relative path 分支（188/396）不调用 host 校验，因为基础地址固定；full URI 分支必须过 312 的校验。

### 1.5 EC2 角色凭据（410–约 457 行）

`resolveEC2RoleCredentials` 构造 `ec2rolecreds.Options`；若未显式提供客户端，则以传入 `aws.Config` 新建 `imds.NewFromConfig`（421–426）；随后 `ec2rolecreds.New`。IMDS 客户端配置中的 endpoint/重试、IMDSv2 的 token TTL/是否回退 v1 由 `feature/ec2/imds` 包决定，本页归档文件未包含该包源码，因此只把本处可核对的调用关系当来源事实；具体请求路径、超时与失败回退见检测映射里标注为来源/推理的拆分。

## 2. `env_config.go` 与 `shared_config.go`：环境与文件默认值

### 2.1 环境字段（120–178、203–217 行）

- 120–134：`AWS_ACCESS_KEY_ID`（`AWS_ACCESS_KEY` 仅主变量未设时读）与 `AWS_SECRET_ACCESS_KEY`（`AWS_SECRET_KEY` 同理）；`AWS_SESSION_TOKEN` 可选。两键都设置才形成静态环境凭据。
- 136–146：`AWS_CONTAINER_CREDENTIALS_FULL_URI`、`AWS_CONTAINER_CREDENTIALS_RELATIVE_URI`、容器取凭据时放入 `Authorization` 头的令牌字段。
- 148–162：`AWS_REGION`/`AWS_DEFAULT_REGION`；`AWS_PROFILE`/`AWS_DEFAULT_PROFILE`，未指定为 `default`。
- 164–178：`AWS_SHARED_CREDENTIALS_FILE`、`AWS_CONFIG_FILE`；默认分别位于 Linux/Unix 用户目录的 `.aws` 下 `credentials` 与 `config`，Windows 为 `%USERPROFILE%` 下对应文件。
- 203–217：`AWS_WEB_IDENTITY_TOKEN_FILE`、`AWS_ROLE_ARN`、`AWS_ROLE_SESSION_NAME`；分别提供代 role 的 token 文件与角色/会话名。

### 2.2 共享配置加载（646–750 行）

- 646–659 注释：传入文件列表的**后一个文件覆盖前一个同名值**；未设置时用默认 config 与 credentials 文件；显式传空 slice 则不读任何默认文件（656）。
- 660–711 执行顺序：未提供 `ConfigFiles`→默认；未提供 `CredentialsFiles`→默认；`loadIniFiles` 读 config 文件 → `processConfigSections`；读 credentials 文件 → `processCredentialsSections`；`mergeSections(&configSections, credentialsSections)` 合并（credentials 的段后合并）；最后 `setFromIniSections` 只取指定 profile 名。
- 713–750 `processConfigSections`：把带 `profile ` 前缀的段改名为与 credentials 文件一致的 profile 名；保留 `sso-session `、`services ` 前缀段及大小写不敏感的 `default`；其余配置段被删除并记录 debug。**不以 `profile ` 开头的普通自定义段会被忽略**，但 credentials 文件按另一套规则处理（在 `processCredentialsSections`，本页未展开）。

## 3. `credentials/static_provider.go`：永不过期对象

- 9–12：`StaticCredentialsName = "StaticCredentials"`。
- 14–19：`StaticCredentialsEmptyError`，`Error()` 返回 `static credentials are empty`；在 AccessKeyID 或 SecretAccessKey 任一为空时由 `Retrieve` 返回（49–56）。
- 21–27 注释：`StaticCredentialsProvider` 的凭据**never expire**；`Source []aws.CredentialSource` 仅用于报告。
- 29–35：若 `Source == nil`，`ProviderSources` 返回 `aws.CredentialSourceCode`，注释说明这表示用到硬编码凭据；显式环境/文件/profile 路径会在上层设置来源标记。
- 37–47：`NewStaticCredentialsProvider` 直接填 `AccessKeyID`/`SecretAccessKey`/`SessionToken`，不检验内容；`Retrieve` 以 `value` 空与否则返回错误或原样返回。没有刷新、到期时间或 token 检查；传空 `SessionToken` 也是允许的长期 IAM 用户 AK/SK。

## 4. `amazon-ec2-metadata-mock`：IMDSv2 教学实现

### 4.1 配置与启动（server.go、root.go）

- `pkg/config/server.go:20–26` 默认 `server.hostname=0.0.0.0`、`server.port=1338`。实际端口非 EC2 的 169.254.169.254:80，也不是 EKS 地址；它是被测应用的 endpoint 配置目标。
- `pkg/mock/root/root.go:25–33` 按默认配置启动服务。README 说明支持 v1/v2，`--imdsv2` 将示例/运行切为强制要求 token 的模式；具体参数解释与命令原文在 `../上游原文/amazon-ec2-metadata-mock/README.md` 与 `docs/usage.md`，本页不重复整段。

### 4.2 令牌生成（`pkg/mock/imdsv2/tokengenerator.go:28–94`）

- 28–31：请求 TTL 的头名称常量（行 29 是公开 IMDS 头名）与 `maxTTL = 21600`（6 小时，行 30）。
- 33–41：全局 `generatedTokens` map；`v2Token{Value, TTL int, CreatedAt time.Time}`。
- 44–49：`GenerateToken` 只接受 `PUT`；非 PUT 直接 `return`（**未写状态码，handler 由 HTTP 框架决定结果**）。
- 51–57：读 `TTL` 请求头并调用 `extractValidTTL`；错误记日志并返回 400。
- 59–74：用 `math/rand.Read` 取 32 字节并 `StdEncoding` base64 作为 token；按 `Value` 存入全局 map；响应写入同名 TTL 头，再返回 token 文本。
- 77–94：TTL 必须非空（`TTL is nil`）、可转整数、且 `>0` 且 `<=21600`；边界错误文本 `TTL needs to be between 0-21600 seconds`（行 90，字面量说 `0-21600`，实际条件行 89 排除了 0）。
- README 叙述“1–2600”与代码常量/校验上限 21600 不一致（版本间文档漂移）；以归档 commit 的代码为准核验 21600，不能把 README 摘要当成运行行为。

### 4.3 令牌校验（`pkg/mock/imdsv2/tokenvalidator.go:24–56`）

- 24–26：token 请求头名。
- 29：`ValidateToken(pathHandler)` 返回包装后的 handler；先校验后转交 `pathHandler`。
- 32–37：取不到请求头 token → 401 `ReturnUnauthorizedResponse`。
- 39–55：在 `generatedTokens` 查找；未命中→记 `Invalid token provided` 返回 401；命中则 `duration = now - CreatedAt`，整数秒 `>= TTL` 视为过期，删除该 token（含 TTL=1 边界）并 401；未过期则 `Token validated!` 后调用原 handler。
- 无后台清理：过期 token 只在被访问时删除，持久运行内存可能累积未访问 token。map 无锁，并发请求读写/删除存在数据竞争（`handlers.go` 在 HTTP 并发模型下直接读取该 map）；仅指出设计事实，未跑 race 检测。
- **教学语义**：TTL 从生成起算，每次校验不续期；与 EC2 实例元数据服务“每次生成一个 token，TTL 在准许范围内，服务端决定内部过期”的公开行为同类但不等价；mock 的 `time.Now` 不可注入、无签名绑实例/角色、无审计事件。

### 4.4 路由与元数据响应（`handlers.go:28–45、47–115`）

- 28–45 注册 `/latest/meta-data`、`/latest/dynamic`、`/latest/user-data`、`/latest/api/token` 等前缀；`/latest/api/token` 绑定 `GenerateToken`。
- 47–115 的 `CatchAllHandler` 把请求路径映射到 `routeLookupTable`；`/latest/meta-data/iam/security-credentials/` 等目录可列出配置的 mock 路径，角色名/凭据字段从本地 mock 配置读取。仅当无 `--imdsv2` 或有效 token 时经路由返回。
- README/usage 提供了 curl 示例，但未在本页执行；示例中 TTL 与请求头是公开协议值。

## 5. 客户端链对照表

| 优先级位置 | 来源 | 由代码可直接验证的事实 |
| --- | --- | --- |
| 显式 `CredentialsProvider` | 配置参数 | 找到即用；不经环境/文件/IMDS |
| 程序化显式 profile | `resolveCredentialChain:109-116` | 优先于环境静态密钥 |
| 环境静态密钥 | `117-119` | 两键都在即用，无到期时间（Static provider） |
| 环境 WebIdentity | `120-122` | token 文件+RoleARN 假设；失败不在此函数回退 |
| profile `Source` | `141-144` | 递归从别的 profile 取基础凭据 |
| profile 静态 keys | `146-152` | 永不过期静态凭据 |
| profile `credential_source` | `154-156,383-408` | 可强制指向 EC2/Ecs/Environment |
| profile WebIdentity/SSO/Login/CredentialProcess | `158-184` | 多种外部/本地 token 来源 |
| ECS 环境 URI | `186-192` | relative 固定 169.254.170.2；full 受 loopback/ECS/EKS 限制 |
| 默认 EC2 IMDS | `194-196` | 调用 `ec2rolecreds` + `imds.NewFromConfig` |
| profile `RoleARN` | `202-204` | 在上述基础凭据上再 STS AssumeRole |

本页所有行号与错误文本来自归档文件；未运行任何 SDK 请求或 mock 实例。
