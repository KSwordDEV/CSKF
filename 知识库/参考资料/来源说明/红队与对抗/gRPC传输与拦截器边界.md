# gRPC 传输与拦截器边界（grpc-go v1.86.0，固定提交归档）

本说明对应专题 [gRPC 传输与拦截器边界](../../../Web安全/gRPC/gRPC传输与拦截器边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-22。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 grpc-go、Go 工具链、protoc、任何依赖库、测试套件、连接、握手、帧构造、凭证、CRL、反射、健康检查、鉴权、代理、检测查询或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/grpc/grpc-go>（标签 `v1.86.0`） | gRPC 项目及贡献者 | 标签 `v1.86.0`（轻量标签，直接指向提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`），作者日期 `2026-12-11T01:00:37-08:00`，提交日期 `2026-12-11T14:30:37+05:30`，作者 `Pranjali-2501 <87357388+Pranjali-2501@users.noreply.github.com>`，提交者 `GitHub <noreply@github.com>`，提交主题 `Change version to 1.86.0 (#9646)` | Apache License 2.0；根目录 `LICENSE`（11,358 字节、202 行）原文保留；`NOTICE.txt`（554 字节、13 行）、`AUTHORS`（12 字节、1 行）、`README.md`（3,989 字节、108 行）、`go.mod`（1,803 字节、47 行）随附；所选源文件、文档、测试与元数据未改动任何字符 | [上游原文/grpc-go-v1.86.0](../../../Web安全/gRPC/gRPC传输与拦截器边界/上游原文/README.md)（说明页；文件位于专题 `上游原文/grpc-go-v1.86.0/`，说明见 [上游原文 README](../../../Web安全/gRPC/gRPC传输与拦截器边界/上游原文/README.md)） | 共 90 个内容文件、1,192,033 字节、35,852 行：根目录与元数据 16 个（321,859 字节、9,358 行）；文档（Documentation）7 个（25,093 字节、728 行）；内部传输层（internal/transport）13 个（245,063 字节、7,784 行）；消息元数据、状态与工具 10 个（47,951 字节、1,480 行）；凭证与安全（credentials/security）21 个（201,817 字节、5,529 行）；健康检查、反射与可观测服务 14 个（66,259 字节、1,900 行）；测试（选定）9 个（283,991 字节、9,073 行）。逐文件路径、字节、行数与 SHA-256 见 [上游原文 README](../../../Web安全/gRPC/gRPC传输与拦截器边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/gRPC/gRPC传输与拦截器边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：围绕“传输层与拦截器边界”主线，选取直接参与 HTTP/2 帧与头编解码、流控与写配额、控制缓冲区节流、metadata 与超时编码、消息压缩与大小限制、状态错误映射、客户端/服务端拦截器链装配、服务端方法分派、流式 RPC 与 cardinality 检查、传输凭证与每 RPC 凭证、TLS 与 advancedtls/CRL、健康检查/反射/鉴权/xDS 服务端/二进制日志/HTTP 代理/标准库 HTTP 处理器/gzip，以及直接相关测试文件的源文件、文档、测试、许可与元数据，共 90 个文件（本专题归档规模上限）。未复制整仓、未检出 Git 历史与其它分支、未归档生成代码、示例、CI 配置、二进制夹具与安全公告全文。
- 原文按仓库相对路径原样存放于专题 `上游原文/grpc-go-v1.86.0/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a:<路径>` 直接读取对象库写入，避免工作区换行转换；归档前后逐文件哈希与源克隆对象库一致，全部 90 个文件为 LF、无 CR 且以 LF 结尾，全部小于 5 MB。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`v1.86.0` 是本次任务指定的固定发布标签，包含当前版本的 HTTP/2 传输、拦截器、metadata、消息限额、凭证、advancedtls/CRL 与服务辅助代码，便于建立可复验的静态切片；取得克隆时 `git -C <克隆目录> rev-parse HEAD` 与 `git -C <克隆目录> rev-parse "v1.86.0^{}"` 均返回 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`，`git -C <克隆目录> cat-file -t v1.86.0` 返回 `commit`，确认该标签为轻量标签。固定该提交后，专题中所有行号与机制描述均以其为准。
- 许可注意：根目录 `LICENSE` 为 Apache License 2.0 正文，已随 90 文件归档；本专题仅引用许可文本、`NOTICE.txt`、`AUTHORS` 与 `go.mod` 元数据，未对许可文本作法律解释。本库自写 Markdown 按项目约定采用 MIT；归档文件、逐行节选与中文注释的再分发应自行核实 Apache-2.0 的版权、许可与声明保留义务。上游第三方依赖（`golang.org/x/net`、`golang.org/x/oauth2`、`google.golang.org/protobuf`、`github.com/cncf/xds/go`、`github.com/envoyproxy/go-control-plane`、`github.com/spiffe/go-spiffe/v2`、OpenTelemetry 等）的许可文本未归档、未核对。
- 引用入口：[专题 README](../../../Web安全/gRPC/gRPC传输与拦截器边界/README.md)、[机制与源码拆解](../../../Web安全/gRPC/gRPC传输与拦截器边界/机制与源码拆解.md)、[检测映射](../../../Web安全/gRPC/gRPC传输与拦截器边界/检测映射.md)、[拆解注释索引](../../../Web安全/gRPC/gRPC传输与拦截器边界/拆解注释/README.md)、[上游原文 README](../../../Web安全/gRPC/gRPC传输与拦截器边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/gRPC/gRPC传输与拦截器边界/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库中未选的 1,337 个路径：顶层以 `internal/` 453、`examples/` 153、`testdata/` 97、`balancer/` 92、`test/` 82、`security/` 81、`credentials/` 52、`interop/` 47、根目录 36、`stats/` 31、`benchmark/` 22、`experimental/` 20、`xds/` 16、`.github/` 14、`reflection/` 14、`channelz/` 13、`orca/` 11、`profiling/` 10、`encoding/` 9、`gcp/` 9、`grpclog/` 9、`resolver/` 9、`authz/` 8、`cmd/` 7、`scripts/` 7、`Documentation/` 6、`mem/` 6、`health/` 5、`admin/` 4 等为主；含完整 xDS 客户端/HTTP filter 实现、resolver/balancer 家族、`internal/binarylog` 写入器、ALTS 协议完整依赖、大量生成代码/测试夹具/CI 配置/示例 | 固定提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦传输、拦截器、消息、凭证与服务边界的直接相关入口；CI、示例、生成代码、完整控制面与大部分测试对静态主链路非必需 | 主文与注释只在已归档调用点或仓库文档处描述静态可见行为；未归档实现（如 xDS HTTP filter 如何计算结果、balancer 如何建立子连接、`internal/binarylog` 序列化字段、ALTS 记录加密细节）未读取、未核对 |
| Go 工具链与第三方模块：`golang.org/x/net v0.60.0`、`golang.org/x/oauth2 v0.37.0`、`google.golang.org/protobuf v1.36.12`、`github.com/cncf/xds/go`、`github.com/envoyproxy/go-control-plane`、`github.com/spiffe/go-spiffe/v2`、`go.opentelemetry.io/otel` 系列等（版本见归档的 `go.mod`） | 未归档、未安装 | 属于上游仓库固定提交之外的第三方模块与工具链；本专题不下载、不编译、不运行 | 只按 grpc-go 调用点、参数与返回类型描述交互；x/oauth2 的令牌端点行为、protobuf 解析细节、xDS 协议栈、SPIFFE 与 OpenTelemetry 实现、Go 标准库 `crypto/tls` 与 `net/http` 内部行为未逐行核对，第三方许可文本未归档 |
| 标准库与运行时：Go 1.26 语言工具链、`crypto/tls`、`golang.org/x/net/http2`、`net/http`、操作系统 `unix`/`pipe` 语义与 CRL 文件/Provider 数据源 | 未固定、未安装 | 运行时、宿主机与标准库实现不属于固定源码提交；本专题不安装 Go、不运行程序 | 只在源码调用点层面描述（如 TLS 配置应用、ALPN 检查、`x509.Verify`、`CheckSignatureFrom`、`os.ReadFile`、`os.CreateTemp("/tmp", ...)`）；底层库在特定版本下的实际行为与平台差异未验证 |
| Sigma/YARA/Suricata 检测规则与 SIEM 查询语言 | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在[检测映射](../../../Web安全/gRPC/gRPC传输与拦截器边界/检测映射.md) 第 6 节以“查询与验证方向草稿”列出思路，明确不是可部署规则、未执行验证 |
| 真实运行环境、证书/令牌/策略/CRL 数据、网络抓包与隔离测试载荷 | 未取得、未固定 | 不属于固定源码提交；本专题不启动服务、不建立连接、不生成或使用真实凭证、不抓包、不执行载荷 | 只在配置默认值、错误文本、观测点与检测映射中描述；运行态行为、时钟/并发时序、TLS 栈与操作系统差异、真实数据流未核对 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `grpc/grpc-go` 标签 `v1.86.0` 的提交 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`。取得日期 2026-12-22。取得方式为在仓库外工作目录执行浅克隆，仅取固定标签与单分支，不检出其他历史与分支；因本机直连 GitHub 不稳定，克隆时使用了 Git 的地址解析覆盖参数固定 GitHub IP：`git -c http.curloptResolve=github.com:443:140.82.112.4 clone --branch v1.86.0 --depth 1 --single-branch https://github.com/grpc/grpc-go sub_grpc`。这是取得方式的例外说明：未使用镜像站、未使用 GitHub API 或发布资产（tarball/zip）核对，仅通过 Git 协议浅克隆获取固定标签；固定 IP 仅影响克隆时的连接，不进入归档内容。克隆后 `git -C sub_grpc rev-parse HEAD` 与 `git -C sub_grpc rev-parse "v1.86.0^{}"` 均为 `a25e0fe9530f67e361a17bf95fcdbb62c5af1d9a`，`git -C sub_grpc cat-file -t v1.86.0` 与 `git -C sub_grpc cat-file -t "v1.86.0^{}"` 均为 `commit`，确认标签为轻量标签；未对标签或提交做 GPG 签名验证。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `grpc-go-v1.86.0/AUTHORS`），每行以两个空格分隔 hash 与路径、64 位小写十六进制、按路径排序，UTF-8 无 BOM、LF 换行、末尾换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行（9,751 字节），其自身 SHA-256 为 `1dd8598734c4cbcf44ac1164fd0f9de11ee7d3bf866d1fb2e52b3a76296b1681`，首行为 `627c695f80fdac6412d66e6ad4160a4acb41923ca7ee3fd7e112e105f0ff46b9  grpc-go-v1.86.0/AUTHORS`，末行为 `ed40e3262be0d8a1bc1d5b0975e396aab98621e3585f3a91a9271037003ac1b8  grpc-go-v1.86.0/xds/server.go`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致（`git cat-file blob` 输出与写入字节比对无差异）；全部 90 个文件为 LF、无 CR 且以 LF 结尾，全部小于 5 MB。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：固定提交共 1,427 个路径，归档 90 个内容文件、1,192,033 字节、35,852 行；单文件最大 `internal/transport/transport_test.go`（141,776 字节、4,584 行），全部小于 5 MB。分组为根目录与元数据 16 个 / 321,859 字节 / 9,358 行；文档（Documentation）7 个 / 25,093 字节 / 728 行；内部传输层（internal/transport）13 个 / 245,063 字节 / 7,784 行；消息元数据、状态与工具 10 个 / 47,951 字节 / 1,480 行；凭证与安全（credentials/security）21 个 / 201,817 字节 / 5,529 行；健康检查、反射与可观测服务 14 个 / 66,259 字节 / 1,900 行；测试（选定）9 个 / 283,991 字节 / 9,073 行。逐文件明细见 [上游原文 README](../../../Web安全/gRPC/gRPC传输与拦截器边界/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、检测映射、五篇逐段注释、拆解注释索引、上游原文 README、本来源说明）。发布前自检脚本检查了 11 份 MD 的 UTF-8 无 BOM、LF、末尾换行、无 U+200B/U+200C/U+200D/U+FEFF、禁用标记为 0、每份含 `静态阅读`/`未安装`/`未执行`/`未实测` 四关键词；机制主文汉字数（不含代码围栏，要求不少于 6000）与二级章节数（要求不少于 10，实际 14 章）；五篇注释节选数（各篇 28 处，在 15～28 处范围，合计 140 处）、标记行紧邻代码围栏、围栏内容与归档原文闭区间逐行一致、围栏内无禁用字面量；检测映射二级章节数（恰好 7）、C1～C9、禁用字段 `logsource:`/`detection:`/`condition:` 为 0；来源说明二级章节数（恰好 5）与标题精确匹配；`SHA256SUMS.txt` 与归档文件集合逐项复算（90/90 一致）；剥离代码块后的本地相对链接解析与存在性、非目录且不被 git 忽略。自检脚本最终运行结果为 0 错误（详见最终交付报告）。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录（`sub_grpc/` 与工作区 `gg_` 临时脚本），不在知识库正文中建立链接，也不随专题交付。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 grpc-go、Go 工具链、protoc、任何依赖、测试套件、诊断脚本、检测查询与本地服务；未导入 `google.golang.org/grpc` 或任何子包。
- 未建立或运行任何 gRPC 连接、HTTP/2 帧构造、流控、拦截器链、流式 RPC、服务器反射、健康检查、鉴权策略热更新、xDS 服务端、HTTP CONNECT 代理、标准库 HTTP 处理器传输或 gzip 压缩/解压测试；未运行任何 TLS 握手、证书生成、CRL 解析、JWT 解析、OAuth2 令牌获取或 STS 令牌交换；未复现任何源码分支的运行后果。
- 未执行[检测映射](../../../Web安全/gRPC/gRPC传输与拦截器边界/检测映射.md)中的任何查询方向、行为链观测或隔离验证设计；这些内容仅为静态设计草稿，不构成可部署规则。
- 所有“默认值”“拒绝路径”“优先级”“调用顺序”“静默放行”结论均来自固定提交源码文本、仓库文档与节选测试的静态阅读；运行时行为、第三方模块与标准库内部实现、部署环境与并发时序影响未实测。

## 五、已知缺口

- **未归档文件造成的缺口**：未选的 1,337 个路径未复制、未逐文件核对，特别是完整 xDS 客户端与 HTTP filter 实现、resolver/balancer 家族、`internal/binarylog` 写入器、ALTS 协议记录层完整依赖、`credentials/google` 依赖的 x/oauth2 内部行为、examples/interop/benchmark/stats/channelz/profiling/admin 等目录。因此本专题对“xDS 资源如何计算过滤结果”“balancer 如何选择子连接”“binarylog 具体序列化字段”“ALTS 记录加密细节”等只到已归档接口和调用点为止，不能替代对这些模块的独立审计。
- **依赖源码缺口**：Go 标准库 `crypto/tls`、`net/http`、`golang.org/x/net/http2`、`golang.org/x/oauth2`、`google.golang.org/protobuf`、`github.com/spiffe/go-spiffe/v2`、OpenTelemetry 与 xDS 协议栈未归档、未下载、未阅读源码；本专题只在 grpc-go 调用点层面描述其参数与返回，例如 TLS 默认版本/套件应用、ALPN 检查、HPACK 解码、`x509.Verify` 与 `CheckSignatureFrom` 的链验证、OAuth2 TokenSource 的网络刷新、`os.ReadFile`/`os.CreateTemp` 的平台行为均依赖标准库或第三方实现，静态阅读 grpc-go 不能证明底层库在所有输入上的性质。第三方许可文本未归档、未核对。
- **源码层面的静态边界与差异（专题保留差异并以源码为准）**：
  - `credentials/jwt/file_reader.go` 只校验令牌恰好三段、解 claims 的 `exp` 并判断是否过期，不验证签名、不校验 `iss`/`aud`；能写 token 文件的主体可影响认证结果，静态上不能把该凭证当作已验证令牌来源。
  - `credentials/credentials.go` 的 `CheckSecurityLevel` 对 `AuthInfo == nil` 报错，但对未实现 `GetCommonAuthInfo` 的 `AuthInfo` 或 `SecurityLevel == InvalidSecurityLevel` 直接放行；`insecure` 与 `local` 的 `ValidateAuthority` 恒返回 nil，`local` 对本地回环 TCP 与 Windows pipe 返回 `NoSecurity`，对 `unix` 返回 `PrivacyAndIntegrity`；自定义凭证实现质量直接决定实际安全级别。
  - `security/advancedtls/crl.go` 的 `checkChainRevocation` 在任一证书链 `RevocationUnrevoked` 时放行，对 `RevocationUndetermined` 默认（`DenyUndetermined=false`）放行；`verifyCRL` 只在连接已验证链内匹配 CRL 签发者并要求 AKID 存在，`parseCRLExtensions` 拒绝 delta CRL、indirect CRL、仅部分证书类型、reason 分区与未知关键扩展；该实现不等价于完整 RFC 5280 吊销生态（不支持 OCSP、间接 CRL、delta CRL）。
  - `credentials/sts/sts.go` 的 `validateOptions` 允许 `http` scheme 的 `TokenExchangeServiceURI`，未校验 `ActorTokenPath` 与 `ActorTokenType` 的配对；`constructRequest` 注释称 actor token 读取失败可忽略，但代码在 `readActorTokenFrom` 失败时直接返回错误，属于注释与代码文本差异。`makeHTTPClient` 拒绝重定向以防请求体（subject token/actor token）重放。
  - `internal/transport/proxy.go` 的 HTTP CONNECT 为明文握手，`Proxy-Authorization: Basic` 只是 Base64 编码而非加密；非 200 响应通过 `httputil.DumpResponse(resp, true)` 把完整响应（含头与体）带入错误文本，应用记录错误时可能泄露代理响应内容。
  - `binarylog/sink.go` 的 `SetSink` 非线程安全且要求只在初始化期调用；`NewTempFileSink` 硬编码 `/tmp` 路径，在无该目录的系统会失败；`GrpcLogEntry` 可包含 RPC 头、尾与消息，属于高敏感观测面。
  - `authz/grpc_authz_server_interceptors.go` 的 `FileWatcherInterceptor` 在策略读取或解析失败时保留旧策略（不是全部拒绝），成功加载时以 Info 级别记录完整策略字符串并同步调用 `OnPolicyUpdate`；`StaticInterceptor` 只对 `PermissionDenied` 清洗为固定文本，其他错误原样返回。需核对拦截器是否实际加入链以及 V(2) 日志与 Info 日志的访问权限。
  - `health/server.go` 与 `health/client.go`：`List` 超过 100 个键整体返回 `ResourceExhausted`；`SetServingStatus` 在 `shutdown` 后静默忽略；`Watch` 通道容量 1 只保留最新状态；客户端把 `Unimplemented` 视为 `Ready` 并返回该错误。`ServeHTTP` 路径在 `r.TLS == nil` 时 `AuthInfo` 为 nil，与原生 `http2_server.go` 的 keepalive/流控/头部校验行为不完全相同。
  - `reflection/serverreflection.go` 与 `reflection/internal/internal.go`：默认使用 `protoregistry.GlobalFiles`/`GlobalTypes`，可查询进程全局 protobuf 注册表；`ServerReflectionInfo` 不校验 Host，只回显 `ValidHost`；查找错误以 `NotFound` 内嵌 `ErrorResponse` 返回；注册反射会暴露服务与描述符枚举面，默认无鉴权。
  - `internal/transport/` 中实验开关与默认值：`Enable8KBDefaultHeaderListSize` 会把默认头部列表上限由 16 MB 改为 8 KB，未开启时仅对超过 8 KB 的头部打印未来限制警告；`EnableUnaryRequestCardinalityCheck` 关闭时一元 RPC 不等待客户端半关闭也不在该路径检查多请求消息；`EnforceALPNEnabled` 为真时 ALPN 为空的 TLS 握手被关闭，否则仅警告。上述行为依赖环境配置，未运行核对。
  - `internal/transport/handler_server.go` 的 `handlerStreamWindowSize=32KB` 与 `handlerStreamWindowRefill=8KB` 实现标准库 HTTP/2 读取请求体时的流级背压；`grpc-timeout` 解析失败或 `-bin` 解码失败会同时写 HTTP 400 并返回 `Internal`，与原生传输的错误路径不同。
- **节选覆盖与静态推演缺口**：五篇注释各 28 处、合计 140 处，各篇覆盖文件数合计 49、去重后覆盖 47 个文件，只对选定区间逐行核对；`http2_server.go`、`http2_client.go`、`server.go`、`clientconn.go`、`stream.go` 等大文件的完整函数体仅部分进入节选，其余为同文件静态延伸阅读；所有运行后果（如特定帧组合在真实 Go HTTP/2 栈上的表现、不同 Go 版本 TLS 默认值差异、并发时序与时钟偏差）均未实测。
- **版本历史与来源校验缺口**：浅克隆仅取 `v1.86.0` 单标签，未检出之前版本或 `master`，无法比较版本差异或确认后续修复；未验证标签/提交的 GPG 签名、GitHub 发布资产或镜像一致性；克隆时使用固定 IP 覆盖 DNS 解析属于取得方式例外，若未来该 IP 变化需重新核对来源再用同一提交哈希校验归档。
