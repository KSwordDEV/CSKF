# 拆解注释目录说明

本目录是“OIDC 代理登录与会话”专题的逐段中文注释，共 5 篇。每篇都绑定 `上游原文/` 下固定提交文件的实际行号：每个小节先给出 `原文件 \`路径\` L起-止：` 标注，紧跟代码围栏中的对应固定提交原文（由构建脚本按节选标记从归档原文逐行抽取），随后以中文段落解释该段源码的行为、默认值、分支、调用关系与可见边界。所有代码块由构建脚本从归档原文按 1-based 闭区间逐行抽取，未改动任何字符（仅去除行尾回车符）；上游原文与中文补写分文件保存。全部内容为静态阅读，未安装、未编译、未启动或执行 oauth2-proxy，未运行任何登录、回调、刷新、加解密或转发测试，结论未执行、未实测。

## 篇目与对应上游

固定上游：<https://github.com/oauth2-proxy/oauth2-proxy>，标签 `v7.15.6`（标签对象 `18bba0ae72d6efa626c4a96f123a32dd752605a3`），提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，提交日期 2026-11-05，根目录许可 MIT。下表“覆盖文件与行号范围”均相对 `上游原文/oauth2-proxy-v7.15.6/`，行号为该固定提交文件的行号。

| 篇目 | 节选数 | 覆盖文件数 | 覆盖文件与行号范围（相对 `上游原文/oauth2-proxy-v7.15.6/`） |
| --- | ---: | ---: | --- |
| [01-登录起点与回调校验注释.md](01-登录起点与回调校验注释.md) | 24 | 7 | oauthproxy.go:45-60<br>oauthproxy.go:833-896<br>oauthproxy.go:898-947<br>oauthproxy.go:949-1005<br>oauthproxy.go:1007-1037<br>oauthproxy.go:1317-1356<br>oauthproxy.go:1399-1421<br>pkg/cookies/csrf.go:32-74<br>pkg/cookies/csrf.go:76-105<br>pkg/cookies/csrf.go:111-135<br>pkg/cookies/csrf.go:146-168<br>pkg/cookies/csrf.go:170-210<br>pkg/cookies/csrf.go:228-267<br>pkg/cookies/csrf.go:281-305<br>pkg/cookies/csrf.go:307-329<br>pkg/encryption/utils.go:44-72<br>pkg/encryption/utils.go:74-84<br>pkg/encryption/utils.go:86-105<br>pkg/encryption/utils.go:107-137<br>pkg/app/redirect/validator.go:40-66<br>pkg/app/redirect/director.go:43-75<br>pkg/app/redirect/getters.go:32-54<br>pkg/cookies/cookies.go:25-57<br>pkg/cookies/cookies.go:59-77 |
| [02-OIDC发现与令牌验证注释.md](02-OIDC发现与令牌验证注释.md) | 28 | 9 | providers/providers.go:21-33<br>providers/providers.go:35-78<br>providers/providers.go:80-95<br>providers/providers.go:97-122<br>providers/providers.go:124-163<br>pkg/providers/oidc/provider.go:12-75<br>pkg/providers/oidc/provider_verifier.go:60-100<br>pkg/providers/oidc/provider_verifier.go:102-125<br>pkg/providers/oidc/provider_verifier.go:127-167<br>pkg/providers/oidc/provider_verifier.go:169-197<br>pkg/providers/oidc/provider_verifier.go:199-247<br>pkg/providers/oidc/verifier.go:16-47<br>pkg/providers/oidc/verifier.go:49-66<br>pkg/providers/oidc/verifier.go:68-114<br>providers/oidc.go:26-56<br>providers/oidc.go:60-72<br>providers/oidc.go:74-102<br>providers/oidc.go:104-144<br>providers/oidc.go:146-209<br>providers/oidc.go:239-270<br>providers/provider_data.go:244-258<br>providers/provider_data.go:260-281<br>providers/provider_data.go:290-311<br>providers/provider_data.go:343-358<br>pkg/providers/util/claim_extractor.go:58-84<br>pkg/providers/util/claim_extractor.go:86-121<br>providers/keycloak_oidc.go:16-47<br>providers/util.go:37-52 |
| [03-会话存储与加密注释.md](03-会话存储与加密注释.md) | 27 | 9 | pkg/apis/sessions/session_state.go:16-39<br>pkg/apis/sessions/session_state.go:76-103<br>pkg/apis/sessions/session_state.go:105-137<br>pkg/apis/sessions/session_state.go:139-177<br>pkg/apis/sessions/session_state.go:179-224<br>pkg/apis/sessions/session_state.go:226-275<br>pkg/encryption/cipher.go:48-86<br>pkg/encryption/cipher.go:88-135<br>pkg/encryption/utils.go:23-39<br>pkg/sessions/session_store.go:12-22<br>pkg/sessions/cookie/session_store.go:18-23<br>pkg/sessions/cookie/session_store.go:36-69<br>pkg/sessions/cookie/session_store.go:71-96<br>pkg/sessions/cookie/session_store.go:104-116<br>pkg/sessions/cookie/session_store.go:130-160<br>pkg/sessions/cookie/session_store.go:181-223<br>pkg/sessions/cookie/session_store.go:225-265<br>pkg/sessions/persistence/manager.go:29-53<br>pkg/sessions/persistence/manager.go:55-93<br>pkg/sessions/persistence/ticket.go:37-66<br>pkg/sessions/persistence/ticket.go:68-92<br>pkg/sessions/persistence/ticket.go:139-160<br>pkg/sessions/persistence/ticket.go:162-197<br>pkg/sessions/persistence/ticket.go:237-272<br>pkg/sessions/redis/redis_store.go:24-60<br>pkg/sessions/redis/redis_store.go:82-96<br>pkg/sessions/redis/lock.go:33-44 |
| [04-会话加载刷新与授权注释.md](04-会话加载刷新与授权注释.md) | 27 | 7 | pkg/middleware/stored_session.go:35-60<br>pkg/middleware/stored_session.go:104-133<br>pkg/middleware/stored_session.go:135-150<br>pkg/middleware/stored_session.go:152-180<br>pkg/middleware/stored_session.go:182-214<br>pkg/middleware/stored_session.go:216-241<br>pkg/middleware/stored_session.go:243-246<br>pkg/middleware/stored_session.go:248-283<br>pkg/middleware/stored_session.go:285-298<br>pkg/middleware/jwt_session.go:15-32<br>pkg/middleware/jwt_session.go:40-64<br>pkg/middleware/jwt_session.go:66-92<br>pkg/middleware/jwt_session.go:94-112<br>pkg/apis/middleware/session.go:14-36<br>pkg/apis/middleware/session.go:38-90<br>pkg/apis/middleware/session.go:92-114<br>oauthproxy.go:589-625<br>oauthproxy.go:627-660<br>oauthproxy.go:1174-1213<br>oauthproxy.go:1215-1236<br>oauthproxy.go:1238-1278<br>oauthproxy.go:1280-1315<br>pkg/util/util.go:20-38<br>pkg/util/util.go:141-183<br>pkg/validation/allowlist.go:13-30<br>pkg/validation/allowlist.go:43-60<br>pkg/apis/middleware/scope.go:69-86 |
| [05-请求头注入与上游转发注释.md](05-请求头注入与上游转发注释.md) | 28 | 7 | oauthproxy.go:1358-1368<br>oauthproxy.go:412-441<br>oauthproxy.go:443-455<br>oauthproxy.go:482-529<br>oauthproxy.go:402-410<br>oauthproxy.go:1076-1123<br>oauthproxy.go:1053-1074<br>pkg/apis/options/legacy_options.go:231-263<br>pkg/apis/options/legacy_options.go:286-307<br>pkg/apis/options/legacy_options.go:309-364<br>pkg/apis/options/legacy_options.go:366-393<br>pkg/apis/options/legacy_options.go:395-407<br>pkg/apis/options/legacy_options.go:409-458<br>pkg/header/injector.go:21-40<br>pkg/header/injector.go:46-55<br>pkg/header/injector.go:80-117<br>pkg/middleware/headers.go:15-52<br>pkg/middleware/headers.go:54-66<br>pkg/middleware/headers.go:79-89<br>pkg/middleware/headers.go:123-149<br>pkg/upstream/proxy.go:24-65<br>pkg/upstream/proxy.go:96-131<br>pkg/upstream/proxy.go:160-188<br>pkg/upstream/http.go:17-41<br>pkg/upstream/http.go:182-213<br>pkg/upstream/http.go:219-242<br>pkg/upstream/rewrite.go:26-56<br>pkg/upstream/rewrite.go:58-81 |
| 合计 | 134 | 36 | — |

上表由构建脚本根据五篇注释的节选标记自动生成，节选数与每处 `路径:起-止` 行号范围均与正文一致；各篇开头声明的节选数与表中数字相同。

## 与主文的对应关系

| 注释篇目 | 主题 | 对应主文章节 |
| --- | --- | --- |
| [01-登录起点与回调校验注释.md](01-登录起点与回调校验注释.md) | 端点常量与 `{id_token}` 占位符、`OAuthStart`/`doOAuthStart`、回调入口与 `error` 分支、换取/清理 CSRF/state/nonce/授权判定、`callbackErrorStatus` 与 `redeemCode`、state 编解码、回调 CSRF 诊断日志、`csrf` 结构与编解码、`SetCookie`/`ClearExtraCsrfCookies`、cookie 签名与 PKCE 工具、重定向白名单与来源优先级、cookie 域匹配 | [机制与源码拆解.md](../机制与源码拆解.md) 第 4、7、8、9 章 |
| [02-OIDC发现与令牌验证注释.md](02-OIDC发现与令牌验证注释.md) | `Provider` 接口与 17 类分派、`ProviderData` 初始化与 verifier 触发、discovery 端点覆盖、五个 URL 与登录参数编译、`providerJSON` 与自定义 discovery、`ProviderVerifierOptions` 校验与 `oidc.Config` 映射、verifier builder 与签名算法交集、静态公钥与 RemoteKeySet、自定义 audience 校验、`OIDCProvider` 登录/换取/校验/刷新、`createSession`、claim 提取与 userinfo 回退、`email_verified` 与 `checkNonce`、Keycloak OIDC 角色映射、`makeLoginURL` | [机制与源码拆解.md](../机制与源码拆解.md) 第 5、6、7、8 章 |
| [03-会话存储与加密注释.md](03-会话存储与加密注释.md) | `SessionState` 字段与时间语义、`String` 脱敏、`GetClaim` 与附加 claims、`CheckNonce`/编解码/LZ4 参数、AES-CFB/AES-GCM/`SecretBytes`、`NewSessionStore` 分派、Cookie 存储上限/Save/Load/Clear/Minimal/签名/分片/拼接、`persistence.Manager` Save/Load/Clear、ticket 生成/编码/解码/加密/签名、Redis 存储与客户端分派、Redis 锁 `Obtain` | [机制与源码拆解.md](../机制与源码拆解.md) 第 9、10、11 章 |
| [04-会话加载刷新与授权注释.md](04-会话加载刷新与授权注释.md) | `isFatalRefreshError`、存储会话 `loadSession`/`getValidatedSession`/抢锁/重载与覆盖/刷新/校验、`needsRefresh`、伪刷新与保存、`validateSession`、JWT 会话结构与加载、`findTokenFromHeader`、`SessionClaimMapping` 与令牌转会话、`extractGroups`、`IsAllowedRequest`/`isAPIPath`/`isTrustedIP`、`getAuthenticatedSession`、`authOnlyAuthorize`、`allowed_*` 查询参数、`GetCertPool`、`IsEndpointAllowed`/`isHostnameAllowed`、`validateAllowlists`/`validateAuthRoutes`、`CanTrustForwardedHeaders` | [机制与源码拆解.md](../机制与源码拆解.md) 第 12、13 章 |
| [05-请求头注入与上游转发注释.md](05-请求头注入与上游转发注释.md) | `addHeadersForProxying`、`buildSessionChain`/`buildHeadersChain`、`buildRoutesAllowlist`、`buildTrustedProxyNetSet` 默认信任警告、`Proxy`/`AuthOnly`、旧版请求/响应头映射（Basic、用户、令牌、首选用户名、`X-Auth-Request-*`）、通用头注入器与 Secret/Claim 注入、剥离头与归一化、`flattenHeaders`、`NewProxy`、路由注册、最长路径排序、签名头列表、反向代理 Host/RawPath、`setProxyForwardingHeaders`、`rewritePath`/`splitPathAndQuery` | [机制与源码拆解.md](../机制与源码拆解.md) 第 4、14 章 |

## 使用说明

- 先读 [机制与源码拆解.md](../机制与源码拆解.md) 了解整体架构，再按主题选读本目录篇目；观测面、字段与检测方向见 [检测映射.md](../检测映射.md)，上游清单与校验见 [上游原文/README.md](../上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 行号对应固定提交 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`，不复用上游默认分支；需要核对原文时打开 `上游原文/oauth2-proxy-v7.15.6/<路径>` 按行号对照；原文与中文补写分文件保存，补写未改动上游字符。
- 每处的格式统一为：`原文件 \`路径\` L起-止：` 一行后紧跟代码围栏，围栏内为归档原文对应闭区间的逐行内容，围栏之后是该处中文注释。节选均避开了归档文件中可能含禁用标记的行。
- 每篇末尾都有“静态观察与未执行声明”，总结该篇读到的语义边界；注释中凡标明“静态观察”“静态推断”“未执行”“未实测”的结论均未在运行环境复现。
- 本目录全部篇目的“未安装、未编译、未运行”声明一致：其中的登录、回调、令牌校验、加解密、存储、刷新、授权、头注入与上游转发行为均来自固定提交源码的文本阅读，不作实测结论。

## 复验方法

1. 校验原文完整性：进入 `上游原文/` 目录，使用 `sha256sum -c SHA256SUMS.txt`，或用 Python `hashlib.sha256` 逐行读取 `SHA256SUMS.txt` 并对其余列路径计算比对；应得到 90 个文件全部一致、无缺失或多余。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与其自身；其自身为 UTF-8 无 BOM、LF 换行，共 90 行、10,268 字节，SHA-256 为 `b8a9ff112187cfdfb3780ab2db941f4d8e60ea5668669bd351e50e6d28ceb908`。
2. 校验提交一致：在取得克隆目录执行 `git -C <克隆目录> rev-parse HEAD`，应为 `ea755ac07aa200acc22e02f95d25b91de6c9fe20`；`git -C <克隆目录> rev-parse "v7.15.6^{}"` 应为同一提交。归档文件来自该提交的 Git blob，而非工作区副本。
3. 校验节选与行号：按每篇每处的 `原文件 \`路径\` L起-止：` 标记打开 `上游原文/oauth2-proxy-v7.15.6/<路径>`，核对代码块与原文第起行至止行逐行一致；代码块由构建脚本抽取生成，不手工改写；若行号或内容不符，以归档原文与 `SHA256SUMS.txt` 为准并记录差异。
4. 校验篇目与节选数：五篇注释的节选数应为 24、28、27、27、28，合计 134 处（各篇均在 15～28 处范围）；覆盖文件数 7、9、9、7、7，去重后共 36 个文件；主文二级章节应为 15 章（见 [机制与源码拆解.md](../机制与源码拆解.md)）。
5. 链接与格式复验：剥离代码块后检查本目录与专题其它文档的相对链接是否指向仓库内实际存在且未被忽略的文件；本目录 README 的相邻链接（`../机制与源码拆解.md`、`../检测映射.md`、`../上游原文/README.md`、`../上游原文/SHA256SUMS.txt` 等）均应可解析。检查文件为 UTF-8 无 BOM、LF 换行，且禁用标记为 0。
6. 本复验只涉及文本比对与哈希计算，不需要也不应安装或运行 oauth2-proxy 及其依赖；未复制来源、许可与静态缺口见[来源说明](../../../../参考资料/来源说明/红队与对抗/OIDC代理登录与会话.md)。

<!-- kb-navigation:start -->

- [01-登录起点与回调校验注释.md](01-登录起点与回调校验注释.md)
- [02-OIDC发现与令牌验证注释.md](02-OIDC发现与令牌验证注释.md)
- [03-会话存储与加密注释.md](03-会话存储与加密注释.md)
- [04-会话加载刷新与授权注释.md](04-会话加载刷新与授权注释.md)
- [05-请求头注入与上游转发注释.md](05-请求头注入与上游转发注释.md)

<!-- kb-navigation:end -->
