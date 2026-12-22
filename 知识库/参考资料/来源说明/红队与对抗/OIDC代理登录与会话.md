# OIDC 代理登录与会话（oauth2-proxy v7.15.6，固定提交归档）

本说明对应专题 [OIDC 代理登录与会话](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-22。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 oauth2-proxy、Go 工具链、任何依赖库、测试套件、检测查询或本地服务。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/oauth2-proxy/oauth2-proxy>（标签 `v7.15.6`） | oauth2-proxy 项目及贡献者 | 标签 `v7.15.6`（标签对象 `18bba0ae72d6efa626c4a96f123a32dd752605a3`）解引用到提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，提交日期 2026-11-05 | MIT；根目录 `LICENSE`（MIT 许可正文，1,023 字节、17 行，文件未含独立版权行）原文保留；仓库 `README.md` 许可徽章标注 MIT；所选源文件、配置选项与文档未改动任何字符 | [上游原文/oauth2-proxy-v7.15.6](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/上游原文/README.md)（说明页；文件位于专题 `上游原文/oauth2-proxy-v7.15.6/`，说明见上游原文 README） | 共 90 个内容文件、713,346 字节、16,700 行：根目录与文档 12 个；入口与校验 3 个；`providers/` 9 个；`pkg/providers/` 4 个；配置与选项 12 个；会话接口与加密基础 12 个；会话存储 8 个；会话加载中间件 7 个；配置校验 9 个；上游转发与辅助组件 14 个。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：只取与配置加载/默认值/启动校验、运行时装配与中间件链、OIDC Discovery 与 `ProviderVerifier` 令牌校验、Provider 分派、登录起点与回调、会话模型/加密/Cookie/Redis/ticket、会话加载/刷新/授权、请求头注入与上游转发直接相关的源文件、配置选项、配置校验、文档、许可与元数据。未复制整仓，未检出 Git 历史与其它分支，未归档测试、夹具、生成物与未选目录。
- 原文按仓库相对路径原样存放于专题 `上游原文/oauth2-proxy-v7.15.6/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接读取对象库写入，避免工作区换行转换；归档前后逐文件哈希与源克隆对象库一致，全部 90 个文件为 LF、无 CRLF 且以 LF 结尾，全部小于 5 MB。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由：`v7.15.6` 是固定归档的发布标签；取得克隆时 `git -C <克隆目录> rev-parse HEAD` 为 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，`git -C <克隆目录> rev-parse "v7.15.6^{}"` 返回同一提交。该版本包含 OIDC 与 Keycloak OIDC 提供方实现、`pkg/providers/oidc` 发现与验证器、Cookie/Redis 会话存储与 ticket/锁、存储会话加载刷新中间件、请求头注入与上游转发、配置加载/选项/校验以及 `docs/docs/` 下的行为、配置、会话与端点文档，并含 `CHANGELOG.md` 的 7.15.5/7.15.6 条目。固定该提交后，专题中所有行号与机制描述均以其为准。
- 许可注意：根目录 `LICENSE` 为 MIT 许可正文，已随 90 文件归档；本专题仅引用许可文本、源码头部声明与 `README.md` 徽章，未对许可文本作法律解释。本库自写 Markdown 按项目约定采用 MIT；归档文件、逐行节选与中文注释的再分发应自行核实 MIT 许可义务（保留版权与许可声明）。
- 引用入口：[专题 README](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/README.md)、[机制与源码拆解](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/机制与源码拆解.md)、[检测映射](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/检测映射.md)、[拆解注释索引](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/拆解注释/README.md)、[上游原文 README](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 仓库其余源码与文件：`providers/` 下已选 9 个文件之外的其余 IdP 专属实现文件；`pkg/` 其余包与文件（`pkg/apis/`、`pkg/sessions/`、`pkg/middleware/`、`pkg/validation/`、`pkg/upstream/`、`pkg/requests/`、`pkg/ip/`、`pkg/app/`、`pkg/cookies/`、`pkg/encryption/`、`pkg/header/`、`pkg/util/` 中未选文件）；`docs/docs/` 其余文档与 `docs/` 其它资源；`contrib/` 等部署示例；构建、打包与 CI 配置 | 标签 `v7.15.6` 中未选部分 | 本次为静态机制拆解，90 文件为归档上限；主线聚焦 OIDC 登录起点/回调、发现与令牌校验、会话存储与加载刷新、授权、请求头注入与上游转发 | 主文与注释只在已归档调用点或仓库文档处描述静态可见行为；未归档模块的内部实现、行号与行为未核对 |
| 测试、夹具与 mock 相关代码：各包测试文件与测试夹具（未逐一统计文件数与字节） | 标签 `v7.15.6` 中未选目录 | 本次为静态阅读，不执行测试；按归档约定排除测试与夹具，且超出 90 文件上限 | 语义判断均直接来自归档源码；`go.mod` 声明的 `mockoidc`、`miniredis`、`testify`、`ginkgo`/`gomega` 等测试依赖未读取、未运行，测试期望值未引用 |
| 第三方 Go 模块依赖：`github.com/coreos/go-oidc/v3`、`github.com/go-jose/go-jose/v4`、`golang.org/x/oauth2`、`github.com/redis/go-redis/v9`、`github.com/pierrec/lz4/v4`、`github.com/gorilla/mux`、`github.com/justinas/alice`、`github.com/golang-jwt/jwt/v5`、`github.com/vmihailenco/msgpack/v5`、`github.com/bsm/redislock`、`github.com/spf13/viper`、`gopkg.in/natefinch/lumberjack.v2` 等（版本约束见归档的 `go.mod`） | 未归档；版本约束见 `go.mod`（Go 1.26.0，未安装 Go 工具链） | 属第三方模块，不在上游仓库固定提交的对象树内；本专题不下载依赖、不编译 | 主文与注释只按调用点、参数与返回类型描述交互；依赖内部实现、默认验签算法、密钥缓存刷新、Redis 客户端重试、LZ4 细节、hmacauth 签名算法与版本差异未逐行核对；未取得模块许可文本 |
| 真实 IdP、Redis 与上游服务：外部 OIDC 提供方的 Discovery 文档/JWKS/token/userinfo 端点、Redis 实例、上游 HTTP 服务、TLS 终止层与浏览器 | 未取得、未固定 | 不属于固定源码提交；本专题不发起网络请求、不连接 Redis、不启动服务、不运行浏览器 | 只在 discovery/JWKS 请求构造、Redis 键与 TTL、上游转发与头注入等调用点与检测映射中描述；远端响应与运行态未核对 |
| Sigma/YARA/Suricata 检测规则与查询语言（日志平台/EDR/SIEM 查询） | 无（未取得、未固定） | 检测规则不属于本专题固定归档的源码仓库；任务约束下只归档选定上游原文，不保存规则文件 | 仅在 [检测映射](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/检测映射.md) 第 6 节以“查询与验证方向草稿”列出思路，明确不是可部署规则、未执行验证 |

## 三、取得方式与校验

- 来源固定为 GitHub 仓库 `oauth2-proxy/oauth2-proxy` 标签 `v7.15.6` 的提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`。取得方式为在仓库外工作目录执行 `git clone --branch v7.15.6 --depth 1` 浅克隆并核对标签对象与提交，仅取固定提交文件，未检出历史与其它分支；取得日期 2026-12-22。`git rev-parse HEAD` 与 `git rev-parse "v7.15.6^{}"` 已核对为该提交，标签对象 `18bba0ae72d6efa626c4a96f123a32dd752605a3` 解引用为同一提交。未使用标签压缩包归档，因为需要按路径精选 90 个文件并逐文件核对哈希；选定文件全部经 `git cat-file blob HEAD:<路径>` 从对象库读取原始字节，不经工作区换行转换。
- 归档目录 `上游原文/` 下的 `SHA256SUMS.txt` 列出 90 个内容文件的 SHA-256，路径相对 `上游原文/`（形如 `oauth2-proxy-v7.15.6/oauthproxy.go`），每行以两空格分隔 hash 与路径、64 位小写十六进制、按路径排序，UTF-8 无 BOM、LF 换行；不包含 `上游原文/README.md` 与校验文件自身。`SHA256SUMS.txt` 共 90 行（10,268 字节），其自身 SHA-256 为 `b8a9ff112187cfdfb3780ab2db941f4d8e60ea5668669bd351e50e6d28ceb908`。
- 生成后用 Python `hashlib.sha256` 重新计算并逐项比较，90 个文件全部一致，0 个不匹配；归档文件与源克隆固定提交对象逐字节一致；全部 90 个文件为 LF、无 CRLF 且以 LF 结尾。复验方法：在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（按相对 `上游原文/` 解析路径），或使用 Python 读取 `SHA256SUMS.txt` 逐行计算比对；校验清单自身时单独计算 `SHA256SUMS.txt` 的 SHA-256 并对照上文数值。
- 体量：共 90 个内容文件、713,346 字节、16,700 行；单文件最大 `CHANGELOG.md`（129,160 字节、1,819 行），全部小于 5 MB。分组为根目录与文档 12 个 / 288,278 字节 / 3,788 行；入口与校验 3 个 / 56,803 字节 / 1,738 行；providers 9 个 / 59,508 字节 / 2,031 行；pkg/providers 4 个 / 21,247 字节 / 655 行；配置与选项 12 个 / 102,146 字节 / 2,344 行；会话接口与加密基础 12 个 / 46,204 字节 / 1,678 行；会话存储 8 个 / 32,227 字节 / 1,107 行；会话加载中间件 7 个 / 29,807 字节 / 876 行；配置校验 9 个 / 28,841 字节 / 913 行；上游转发与辅助组件 14 个 / 48,285 字节 / 1,570 行。逐文件明细见 [上游原文/README.md](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/上游原文/README.md)。
- 本专题共有 11 个自写 Markdown 文件（专题 README、机制与源码拆解、五篇逐段注释、拆解注释索引、检测映射、上游原文 README、本来源说明）。发布前自检脚本检查了 UTF-8 无 BOM、LF、禁用标记为 0、代码围栏配对、机制主文汉字数与二级章节数、五篇注释节选数（各篇 15～28 处）、检测映射二级章节数（7）与 C1～C9 行为链、剥离代码块后的本地相对链接解析与存在性、以及 `SHA256SUMS.txt` 与归档文件集合逐项复算，结果全部通过。临时克隆、草稿与构建/自检脚本保存在仓库外的会话工作目录 `sub_oidc/`，不在知识库正文中建立链接。

## 四、未执行声明

- 未安装、未编译、未启动、未执行 Go 工具链、oauth2-proxy、`coreos/go-oidc`、`go-jose`、`golang.org/x/oauth2`、`go-redis`、`lz4`、`gorilla/mux`、`alice`、`golang-jwt` 或任何依赖、测试套件、诊断脚本、检测查询、IdP/Redis/上游服务与本地 HTTP/TLS 服务。
- 未实际构造或发送 OIDC 授权请求、回调请求、令牌换取/刷新请求、userinfo 请求、会话读写/加解密/分片 cookie、Redis 锁竞争、头注入或上游转发请求。
- 未执行 [检测映射](../../../Web安全/OAuth与OIDC/OIDC代理登录与会话/检测映射.md) 中的任何查询方向、隔离验证设计或时间窗测试；这些内容仅为静态设计草稿。
- 所有“默认值”“拒绝路径”“调用顺序”结论均来自固定提交源码文本、仓库配置文档与 `CHANGELOG.md` 的静态阅读；运行时行为、依赖内部实现与部署环境影响未实测。

## 五、已知缺口

- **未归档代码造成的缺口**：`providers/` 其余 IdP 专属实现、`pkg/` 其余包与文件、`oauthproxy.go` 中未节选的函数（如 `SignInPage`/`UserInfo`/`SignOut`、`getResponseHeaders` 的 Basic 与 Authorization 响应头部分、`buildPreAuthChain` 的部分中间件）、`docs/docs/` 其余文档与 `docs/` 其它资源、`contrib/` 部署示例、测试与夹具、构建/打包/CI 配置文件均未归档或未逐文件核对。主文与注释只在已归档调用点与文档明确处描述行为，不给出未归档文件的内部实现与行号；未归档 provider 的 claim 细节、hmacauth 签名算法、默认错误页实现、Redis 客户端与锁库内部行为均未核对。
- **依赖源码缺口**：`go.mod` 声明的第三方模块未下载、未编译、未读取源码；`go-oidc` 的 `IDTokenVerifier`/`RemoteKeySet` 内部验签与缓存刷新、`go-jose` 的算法实现与默认算法列表、`golang.org/x/oauth2` 的令牌换取细节、`go-redis` 的连接与重试、`lz4` 压缩格式、`go-simplejson`/`mapstructure`/`viper` 的解码行为等均只能标注调用边界，不能作逐行断言；第三方模块许可文本未复制。
- **源码层面的静态差异（专题保留差异并以源码为准）**：
  - `pkg/providers/oidc/verifier.go:68-90` 的 `verifyAudience` 对 `[]interface{}` 之外的非字符串值走 `case interface{}` 并直接 `audienceClaimValue.(string)`，未做类型检查；`default` 分支因 `interface{}` 覆盖所有类型而不可达；`interfaceSliceToString`（`verifier.go:104-114`）对元素断言 `.(string)` 同样无保护。`aud` 为非字符串时是否 panic 取决于 claim 解码类型，未运行验证。
  - `pkg/apis/sessions/session_state.go:139-177` 的 `GetClaim` 对 `CreatedAt`/`ExpiresOn` 等时间字段直接调用 `.String()`，未判空指针；`String()`（`session_state.go:114-137`）用于脱敏摘要，不打印令牌明文但仍含用户与邮箱。
  - `oauthproxy.go:1333-1356` 的 `decodeState` 在 `--encode-state` 模式下忽略 base64 解码错误；`pkg/cookies/csrf.go:170-210` 的 `ClearExtraCsrfCookies` 只清理可解码的旧 cookie；`pkg/sessions/persistence/ticket.go:141-160` 的 `decodeTicketFromRequest` 在签名校验失败分支用值为 nil 的 `err` 拼错误文本，结果为 `<nil>`；`pkg/sessions/persistence/manager.go:73-93` 的 `Clear` 在 ticket 无法解码时只清浏览器 cookie、不删除服务端键。
  - `pkg/middleware/stored_session.go:152-241` 的刷新链中 `validateSession` 仅在需要刷新时被调用（`stored_session.go:144`、`216-241`、`285-298`）；`refreshSession`（`stored_session.go:250-283`）在 provider 返回 `ErrNotImplemented` 时置 `refreshed=true` 并重置 `CreatedAt` 后保存（伪刷新）。
  - `oauthproxy.go:482-529` 的 `buildRoutesAllowlist` 用 `strings.Contains(methodPath, "!=")` 判断取反（`oauthproxy.go:504`），未按分隔符解析；`pkg/upstream/http.go:27-41` 的 `SignatureHeaders` 列 `X-Forwarded-Preferred-User`，而 `pkg/apis/options/legacy_options.go:395-407` 注入的头名是 `X-Forwarded-Preferred-Username`；`pkg/upstream/rewrite.go:63-81` 的 `splitPathAndQuery` 在 `url.ParseQuery` 失败时返回空路径、空查询与 nil 错误；`pkg/util/util.go:20-38` 的 `GetCertPool` 第 29 行错误文案含未展开的 `#{err}`。
  - `pkg/apis/options/providers.go:16-18,352` 中 `DefaultInsecureSkipNonce` 为 true；`providers/provider_data.go` 将缺失的 `email_verified` 视为已验证（源码分支静态可见，详见 02 注释）；`oauthproxy.go:402-410` 的 `buildTrustedProxyNetSet` 在启用反向代理但未配置 `--trusted-proxy-ip` 时仅打印警告并信任所有来源。
  - `providers/providers.go` L96 含上游自述标记，注释 02 的节选拆为 L80-95 与 L97-122 避开该行，未在中文注释中复述该行内容。
- **版本差异缺口**：未检出 `v7.15.6` 之前的 Git 历史，无法通过源码 diff 比较版本差异；主文第 15 章对 7.15.5/7.15.6 变化的说明仅依据归档的 `CHANGELOG.md` 条目，未比较旧版本实现。
- **许可与来源边界**：未复制第三方 Go 模块的许可文本；MIT 许可正文与源码头部声明仅按归档原文引用，未作法律解释。自写文档按项目约定采用 MIT，与上游源码混排引用时的许可合规解释需以实际发布方式复核。
