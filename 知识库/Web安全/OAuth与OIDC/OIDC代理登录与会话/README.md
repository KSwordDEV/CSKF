# OIDC 代理登录与会话

本专题以 oauth2-proxy 开源仓库（标签 `v7.15.6`，标签对象 `18bba0ae72d6efa626c4a96f123a32dd752605a3`，提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，提交日期 2026-11-05）为样本，拆解 OIDC 反向代理认证网关的登录与会话机制：配置加载与默认值、启动校验、运行时装配与三条中间件链、OIDC Discovery 与 `ProviderVerifier` 令牌校验、Provider 分派与 OIDC 差异、登录起点（state/nonce/PKCE/登录参数）、回调（CSRF、换取令牌、邮箱验证、重定向白名单）、会话模型与加解密、Cookie 会话与分片/Minimal 模式、Redis 会话/ticket/分布式锁、会话加载/刷新/校验链、请求放行与受限查询参数、请求头注入与上游转发、版本差异与观测盲区。重点不在“如何部署 oauth2-proxy 或配置某个 IdP”，而在“一次请求从进入代理到被放行或转发上游之间，经过哪些状态、密钥、默认值、失败分支与信任边界”。

内容全部来自公开仓库固定提交的源码、文档与元数据的静态阅读和文本分析。没有安装、编译、启动或执行 oauth2-proxy、Go 工具链、`coreos/go-oidc`、`go-jose`、`golang.org/x/oauth2`、`go-redis`、`lz4` 等任何依赖、测试或命令；没有运行任何登录、回调、令牌校验、会话读写、加解密、Redis 锁、刷新、授权、转发、探测或查询；没有访问任何 IdP、Redis、上游服务或隔离验证环境。核对的是上游文件字节与 SHA-256，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章）：专题定位/固定版本/静态边界、仓库取舍与总体架构、配置加载/默认值/启动校验、运行时装配与中间件链、OIDC Discovery/ProviderVerifier/令牌校验、Provider 分派与 OIDC 差异、登录起点 state/nonce/PKCE/登录参数、回调 CSRF/换取/邮箱验证/重定向、会话模型/编码/加密、Cookie 会话/分片/Minimal、Redis/ticket/分布式锁、会话加载/刷新/校验链、请求放行/授权/受限查询参数、请求头注入/可信边界/上游转发、版本差异/失败路径/观测点/盲区 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-登录起点与回调校验注释.md](拆解注释/01-登录起点与回调校验注释.md) | 端点常量与 `{id_token}` 占位符、`OAuthStart`/`doOAuthStart`、回调入口与 `error` 分支、换取令牌与清理 CSRF/state/nonce、`callbackErrorStatus` 与 `redeemCode`、state 编解码、回调 CSRF 诊断日志、`csrf` 结构与编解码、`SetCookie`/`ClearExtraCsrfCookies`、cookie 签名与 PKCE 工具、重定向白名单与来源优先级、cookie 域匹配（24 处节选） |
| [拆解注释/02-OIDC发现与令牌验证注释.md](拆解注释/02-OIDC发现与令牌验证注释.md) | `Provider` 接口与 17 类分派、`ProviderData` 初始化与 verifier 触发、discovery 端点覆盖、五个 URL 与登录参数编译、`providerJSON` 与自定义 discovery、`ProviderVerifierOptions` 校验与 `oidc.Config` 映射、verifier builder 与签名算法交集、静态公钥与 RemoteKeySet、自定义 audience 校验、`OIDCProvider` 登录/换取/校验/刷新、`createSession`、claim 提取与 userinfo 回退、`email_verified` 与 `checkNonce`、Keycloak OIDC 角色映射、`makeLoginURL`（28 处节选） |
| [拆解注释/03-会话存储与加密注释.md](拆解注释/03-会话存储与加密注释.md) | `SessionState` 字段与时间语义、`String` 脱敏、`GetClaim` 与附加 claims、`CheckNonce`/编解码/LZ4 参数、AES-CFB/AES-GCM/`SecretBytes`、`NewSessionStore` 分派、Cookie 存储上限/Save/Load/Clear/Minimal/签名/分片/拼接、`persistence.Manager` Save/Load/Clear、ticket 生成/编码/解码/加密/签名、Redis 存储与客户端分派、Redis 锁 `Obtain`（27 处节选） |
| [拆解注释/04-会话加载刷新与授权注释.md](拆解注释/04-会话加载刷新与授权注释.md) | `isFatalRefreshError`、存储会话 `loadSession`/`getValidatedSession`/抢锁/重载与覆盖/刷新/校验、`needsRefresh`、伪刷新与保存、`validateSession`、JWT 会话结构与加载、`findTokenFromHeader`、`SessionClaimMapping` 与令牌转会话、`extractGroups`、`IsAllowedRequest`/`isAPIPath`/`isTrustedIP`、`getAuthenticatedSession`、`authOnlyAuthorize`、`allowed_*` 查询参数、`GetCertPool`、`IsEndpointAllowed`/`isHostnameAllowed`、`validateAllowlists`/`validateAuthRoutes`、`CanTrustForwardedHeaders`（27 处节选） |
| [拆解注释/05-请求头注入与上游转发注释.md](拆解注释/05-请求头注入与上游转发注释.md) | `addHeadersForProxying`、`buildSessionChain`/`buildHeadersChain`、`buildRoutesAllowlist`、`buildTrustedProxyNetSet` 默认信任警告、`Proxy`/`AuthOnly`、旧版请求/响应头映射（Basic、用户、令牌、首选用户名、`X-Auth-Request-*`）、通用头注入器与 Secret/Claim 注入、剥离头与归一化、`flattenHeaders`、`NewProxy`、路由注册、最长路径排序、签名头列表、反向代理 Host/RawPath、`setProxyForwardingHeaders`、`rewritePath`/`splitPathAndQuery`（28 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心与 CLI 日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `v7.15.6`、提交与许可、选取与排除范围、10 个分组体量、90 个归档文件的完整清单（路径/字节/行数）、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `oauth2-proxy-v7.15.6/oauthproxy.go`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，建立共同前提：上游固定为 `v7.15.6`（`ea755ac07aa200acc22e02f95d25b91de6c9fe20`），根目录 `LICENSE` 为 MIT（1,023 字节、17 行）；Go 模块路径为 `github.com/oauth2-proxy/oauth2-proxy/v7`（`go 1.26.0`）；配置由旧版 flag/TOML/环境变量与 alpha YAML 合并加载，`--config-test` 只做加载与校验并以退出码 1 报告失败；Cookie 默认 `Name=_oauth2_proxy`、`Expire=168h`、`Refresh=0`，OIDC 默认 `InsecureSkipNonce=true`、`SkipDiscovery=false`、`EmailClaim=email`；启动校验覆盖 cookie secret 长度、`Refresh<Expire`、Redis 启动探测、请求/响应头配置、Provider 与签名算法、`extra-jwt-issuers`、上游、邮箱校验要求与 allowlists。
2. 读第 4～8 章，对照 [01 注释](拆解注释/01-登录起点与回调校验注释.md) 与 [02 注释](拆解注释/02-OIDC发现与令牌验证注释.md)：`NewOAuthProxy` 依次构造会话存储、Provider、上游代理、可信网段与 `preAuthChain`/`sessionChain`/`headersChain`；`/oauth2/auth` 单独注册且不加 no-cache 头；`sessionChain` 按 JWT Bearer → Basic htpasswd → 存储会话顺序尝试且先成功者优先；`/oauth2/start` 生成 state（可选 nonce 与 PKCE）并写入加密签名的 CSRF cookie；`/oauth2/callback` 校验 CSRF/state、换取令牌、校验签名/issuer/audience/nonce/`email_verified` 与重定向白名单；OIDC 发现要求 issuer 一致，签名算法取发现列表与配置列表的交集。
3. 读第 9～11 章与 [03 注释](拆解注释/03-会话存储与加密注释.md)：`SessionState` 字段与时间语义、LZ4 与 AES-CFB/AES-GCM 加密封装；Cookie 会话按 4,000 字节阈值分片并带签名，Minimal 模式仅保留最小字段且禁止刷新；Redis 会话实际存服务端、浏览器只持 ticket cookie，并配分布式锁。
4. 读第 12～13 章与 [04 注释](拆解注释/04-会话加载刷新与授权注释.md)：存储会话按 `Cookie.Refresh` 决定是否刷新，刷新前抢锁（5 秒超时）、重载并调用 provider 刷新，再按 fatal/非 fatal 处理，最后执行 `IsExpired` 与 `provider.ValidateSession`；无刷新实现的 provider 返回 `ErrNotImplemented` 时做伪刷新（重置 `CreatedAt` 并保存）；授权侧覆盖 `IsAllowedRequest`（豁免路径/方法/可信 IP）、`authOnlyAuthorize` 与 `allowed_groups`/`allowed_email_domains`/`allowed_emails` 受限查询参数。
5. 读第 14 章与 [05 注释](拆解注释/05-请求头注入与上游转发注释.md)：旧版头开关与 alpha 头配置映射为请求/响应头注入器，注入前按配置剥离客户端同名头并做归一化；`Proxy` 与 `AuthOnly` 在认证后写入 `GAP-Auth`，自定义转发头可含 `GAP-Signature`；上游按最长路径排序注册，处理 Host、RawPath、`X-Forwarded-*` 与 `Forwarded`，并按重写规则拆分路径与查询。
6. 读 [检测映射.md](检测映射.md)。先看“源码可见/静态依据/未执行”的标注，再用 C1～C9 行为链检查观测点覆盖；第 6 节只是查询与验证方向的文字草稿，不是可部署的 Sigma/YARA/Suricata 规则；第 7 节的隔离验证未执行。
7. 需要核对原文或追溯缺口时，从 [上游原文/README.md](上游原文/README.md) 进入，按 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 校验；仅登记未复制的内容与已知缺口见[来源说明](../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md)。[拆解注释/README.md](拆解注释/README.md) 提供五篇注释的覆盖行号对照与复验方法。

## 证据状态

- 静态来源：GitHub 仓库 `oauth2-proxy/oauth2-proxy` 标签 `v7.15.6`（标签对象 `18bba0ae72d6efa626c4a96f123a32dd752605a3`，提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，提交日期 2026-11-05）的 90 个选定文件（根目录与文档 12 个；入口与校验 3 个；`providers/` 9 个；`pkg/providers/` 4 个；配置与选项 12 个；会话接口与加密基础 12 个；会话存储 8 个；会话加载中间件 7 个；配置校验 9 个；上游转发与辅助组件 14 个），共 713,346 字节、16,700 行，单文件最大 `CHANGELOG.md`（129,160 字节、1,819 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、10,268 字节，SHA-256 为 `b8a9ff112187cfdfb3780ab2db941f4d8e60ea5668669bd351e50e6d28ceb908`）。行号均相对 `上游原文/oauth2-proxy-v7.15.6/` 中的固定提交文件。
- 源码分析：机制主文（15 个二级章节）、五篇逐段注释（共 134 处上游原文精确节选，代码字符未改动）与检测映射中的调用链、字段、默认值、分支与差异均来自上述文件；所有登录/回调/令牌校验、会话加解密与存储、刷新与锁、授权、头注入与上游转发语义属于静态推演，**未执行验证**。
- 本机实测：无。未安装或运行 oauth2-proxy 及其依赖（Go 工具链、`coreos/go-oidc`、`go-jose`、`golang.org/x/oauth2`、`go-redis`、`lz4`、`gorilla/mux`、`alice`、`golang-jwt` 等），未执行任何 oauth2-proxy 命令、测试、Redis、IdP 或上游交互、查询或隔离验证，未访问任何外部 IdP、Redis 或上游 URL（仅从 GitHub 浅克隆固定标签并读取 Git 对象）。
- 已知缺口：仓库其余 provider 实现、`pkg/` 其余包与文件、`docs/docs/` 其余文档与资源、`contrib/` 部署示例、测试与夹具、构建/打包/CI 配置及第三方 Go 模块未归档或未逐文件核对；静态边界包括 `verifyAudience` 对非字符串 `aud` 的类型断言无保护且 `default` 分支不可达、`SessionState.GetClaim` 对 nil 时间指针直接调用 `String()`、`decodeState` 在 `--encode-state` 下忽略 base64 解码错误、`ClearExtraCsrfCookies` 不清理无法解码的旧 cookie、`decodeTicketFromRequest` 验签失败错误文本为 `<nil>`、`Manager.Clear` 在 ticket 无法解码时不删服务端键、`refreshSession` 在 `ErrNotImplemented` 时伪刷新并保存、`validateSession` 仅在需要刷新时调用、`buildRoutesAllowlist` 用整串 `Contains("!=")` 判断取反、`SignatureHeaders` 中 `X-Forwarded-Preferred-User` 与注入头名 `X-Forwarded-Preferred-Username` 不一致、`splitPathAndQuery` 吞掉查询解析错误返回空路径空查询、`GetCertPool` 错误文案含未展开的 `#{err}`、`InsecureSkipNonce` 默认 true、`email_verified` 缺失视为已验证、`buildTrustedProxyNetSet` 无 `trusted-proxy-ip` 时默认信任所有来源；均未复现运行后果。详见[机制与源码拆解.md](机制与源码拆解.md) 第 15 章、[拆解注释/05-请求头注入与上游转发注释.md](拆解注释/05-请求头注入与上游转发注释.md) 与[来源说明](../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md)。

## 来源与许可摘要

- 上游：<https://github.com/oauth2-proxy/oauth2-proxy>，标签 `v7.15.6`，提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，提交日期 2026-11-05，取得日期 2026-12-22。根目录 `LICENSE` 为 MIT 许可正文（1,023 字节，17 行；文件未含独立版权行，仓库 `README.md` 许可徽章标注 MIT）；仓库另含 `README.md`（7,617 字节、105 行）、`SECURITY.md`（2,014 字节、45 行）、`CHANGELOG.md`（129,160 字节、1,819 行）与 `go.mod`（3,394 字节、82 行），均已归档保留。所选文件保持原样，未改动任何字符。
- 归档：`上游原文/oauth2-proxy-v7.15.6/` 共 90 个文件、713,346 字节、16,700 行，单文件最大 `CHANGELOG.md`（129,160 字节），全部小于 5 MB。全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节，未复制工作区副本，未检出 Git 历史；全部为 LF 换行、无 CRLF、以 LF 结尾。
- 仅登记未复制：`providers/` 其余 IdP 专属实现、`pkg/` 其余包与文件、`docs/docs/` 其余文档与资源、`contrib/` 部署示例、测试与夹具、构建/打包/CI 配置、第三方 Go 模块依赖以及真实 IdP/Redis/上游服务；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md)。
- 本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，未改动，其 MIT 条款与自写文档许可分别适用。
- 更完整的发布者、选定/排除范围、校验记录与引用入口见[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 与[来源说明](../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md)。

## 相邻目录

- 上级导航：[OAuth与OIDC](../README.md)、[Web安全](../../README.md)
- 相邻专题：[Cookie与会话](../../Cookie与会话/README.md)（Cookie 属性、签名与存储语义，可与会话 Cookie/CSRF cookie 对照）
- 相邻专题：[CSRF防护](../../CSRF防护/README.md)（同步器令牌与 Double Submit 思路，可与回调 CSRF cookie 与 state 校验对照）
- 相邻专题：[Host与重定向](../../Host与重定向/README.md)（Host 判定与重定向白名单，可与回跳地址校验对照）
- 相邻专题：[JWT安全集成](../../JWT安全集成/README.md)（JWT 验签与 claims 校验，可与 ID Token 的 `ProviderVerifier` 对照）
- 相邻专题：[代理与请求解析](../../代理与请求解析/README.md)（转发头、路径归一化与请求头语义，可与请求头注入和上游转发对照）
- 相邻专题：[SAML集成](../../SAML集成/README.md)（断言式 SSO 代理的登录与会话机制，可与 OIDC 代理对照）

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
