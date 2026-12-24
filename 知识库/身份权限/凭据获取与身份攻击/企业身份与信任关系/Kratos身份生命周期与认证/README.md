# 企业身份全生命周期：Ory Kratos v26.2.0 的身份模型、凭证、自服务流程、会话与联邦边界

本专题以开源身份服务 Ory Kratos 的固定版本 **v26.2.0** 为样本，拆解一套面向企业应用的身份全生命周期系统如何把“一个身份由什么构成（identity schema、状态、traits、可验证/恢复地址、元数据）、有哪些凭证类型与凭证标识符、密码如何哈希与做泄露检查、第二因素（TOTP/WebAuthn/Passkey/一次性查找码）与恢复/验证链接如何生成和消费、自服务流程（登录/注册/设置/注销）的状态机与 hook 如何编排、Webhook 如何同步/异步执行并回写身份字段、会话如何由 AMR 推导 AAL 并通过 Cookie/Token 签发、校验、刷新、续期与撤销、OIDC 联邦回调如何处理 state/连续性/冲突身份策略、恢复令牌如何以 HMAC 落库并一次性消费、Courier 如何把消息投递到 SMTP/HTTP 通道、管理 API 与 CLI 如何创建/补丁/导入/删除身份”落到具体源码路径、结构体、默认值与分支里。全部内容固定到 `ory/kratos` 标签 `v26.2.0`（提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，标签对象 `11979ed02d86a3a540fb5fbf2e59c9af44b98ac1`，许可 Apache-2.0），代码、根目录许可与说明文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。未安装、启动或执行 Ory Kratos、数据库、SMTP 服务器、Ory CLI、Go、Docker 或任何脚本，未执行身份导入/删除、注册、登录、恢复、验证、会话撤销或任何检测规则。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档范围、身份模型与 schema、凭证存储与管理 API、密码哈希与策略、第二因素与 AAL、恢复与验证、自服务流程状态机、Hook 与 Webhook、会话与 Cookie、OIDC 联邦、Courier 与投递、CLI/令牌持久化/配置默认值、失败模式与检测盲区、证据边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-身份模型Schema与凭证存储注释.md](拆解注释/01-身份模型Schema与凭证存储注释.md) | `identity/identity.go`、`identity/credentials*.go`、`identity/manager.go`、`identity/handler*.go`、`identity/extension_*.go`、`schema/*.go`、`persistence/sql/identity/persister_identity.go`：身份实体与状态、凭证类型与 AAL、凭证结构与标识符、schema 校验与扩展、冲突发现与受保护字段、管理 API 创建/Patch/删除/删除凭证、导入 handler、SQL 持久层 |
| [拆解注释/02-密码哈希MFA与恢复验证策略注释.md](拆解注释/02-密码哈希MFA与恢复验证策略注释.md) | `hash/*.go`、`selfservice/strategy/password/*.go`、`totp/*.go`、`webauthn/*.go`、`passkey/*.go`、`lookup/*.go`、`code/*.go`、`link/*.go`：Argon2id/bcrypt、密码策略与 HIBP、迁移钩子、TOTP/WebAuthn/Passkey/查找码、一次性验证码与恢复/验证链接、管理端恢复链接 |
| [拆解注释/03-自服务流程Hook与Webhook注释.md](拆解注释/03-自服务流程Hook与Webhook注释.md) | `selfservice/flow/*.go`、`login/hook.go`、`registration/hook.go`、`settings/handler.go`、`selfservice/hook/*.go`、`request/*.go`：流程接口与状态、登录/注册/设置执行器、会话签发/销毁 hook、Webhook 同步异步与回写、地址验证 hook、请求认证配置 |
| [拆解注释/04-会话Cookie连续性与注销注释.md](拆解注释/04-会话Cookie连续性与注销注释.md) | `session/*.go`、`continuity/*.go`、`persistence/sql/persister_session.go`、`x/cookie.go`、`x/redir/secure_redirect.go`、`selfservice/flow/logout/handler.go`、`x/token_prefixes.go`、`driver/config/config.go`：会话与设备模型、AMR/AAL 推导、Cookie 签发与提取、AAL 满足与记录创建、会话激活、whoami/撤销/删除/延长、SQL 持久层、连续性 cookie、安全重定向、配置默认值、注销流程 |
| [拆解注释/05-OIDC联邦Courier投递CLI与Hook装配注释.md](拆解注释/05-OIDC联邦Courier投递CLI与Hook装配注释.md) | `selfservice/strategy/oidc/*.go`、`persistence/sql/persister_recovery.go`、`courier/*.go`、`cmd/identities/*.go`、`driver/registry_default_hooks.go`：OIDC Claims 与回调校验、换 token 与分流、冲突身份策略与凭证匹配、注册映射、恢复令牌 HMAC 与一次性消费、Courier 重试、SMTP/HTTP 通道、CLI 导入/删除、默认 hook 装配顺序 |
| [检测映射.md](检测映射.md) | Kratos 运营观测面（管理 API、自服务 API、数据库表、日志、事件/trace、邮件/HTTP 出口）、关键字段判据、9 条行为链 C1～C9、查询方向草稿与盲区（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../../../参考资料/来源说明/红队与对抗/Ory%20Kratos身份生命周期.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、90 个文件的归档边界（身份与 schema、会话与连续性、哈希与密码、自服务流程与 8 类策略、hook、courier、SQL 持久层、CLI 与 x 辅助）与核心对象关系：`Identity`、`Credentials`（`password`/`code`/`webauthn`/`totp`/`lookup_secret`/`oidc` 等）、`Session`、`Flow`（登录/注册/设置/恢复/验证/注销）、`Hook`、`ContinuityContainer`、`RecoveryToken`、`Courier Message`。
2. 读第 2、3 章并对照 [拆解注释/01-身份模型Schema与凭证存储注释.md](拆解注释/01-身份模型Schema与凭证存储注释.md)，核对 `Identity.State` 与 `StateChangedAt`、`Traits`/`MetadataPublic`/`MetadataAdmin`、`VerifiableAddresses`/`RecoveryAddresses`、AAL 常量与凭证标识符生成（`credentials.{password,webauthn,code}.identifier`）、schema 校验与 `verification.via` 扩展、`ConflictingIdentity` 查找顺序、`requiresPrivilegedAccess` 与 `ErrProtectedFieldModified`、管理 API 创建/Patch/删除/删除凭证、`batchPatch` 限制、CLI 导入与 SQL `CreateIdentities`/`DeleteIdentity`。
3. 读第 4、5、6 章并对照 [拆解注释/02-密码哈希MFA与恢复验证策略注释.md](拆解注释/02-密码哈希MFA与恢复验证策略注释.md)，核对 Argon2id PHC 格式与 bcrypt 72 字节上限、`hash.Compare`/`IsValidHashFormat`、HIBP 前缀查询与 `IgnoreNetworkErrors`、密码登录的随机延迟、哈希迁移钩子、TOTP（160 bit 密钥、30 秒、6 位、issuer 默认主机）、WebAuthn 与 Passkey 登录不更新签名计数器、lookup secret（12 个 8 位码、明文比较、非事务读改写）、6 位数字验证码、恢复/验证链接的一次性与 `link` 两策略、管理端恢复链接（默认 1 小时、事务内建 flow+token）与恢复会话（`passed_challenge`、AAL1、`PostRecoveryHook`、新建 settings flow）。
4. 读第 7、8 章并对照 [拆解注释/03-自服务流程Hook与Webhook注释.md](拆解注释/03-自服务流程Hook与Webhook注释.md)，核对通用状态机（`choose_method`/`sent_email`/`passed_challenge`/`show_form`/`success` 与恢复 v2 四状态）、`RequestedAAL` 只允许 `aal1`/`aal2`、无会话请求 AAL2 报 `ErrSessionRequiredForHigherAAL`、已登录且 AAL 足够报 `ErrAlreadyLoggedIn`、`PostLoginHook` 的激活/重定向/hook 中止/API 与浏览器响应、Hydra `AcceptLoginRequest`、注册重复凭证上下文与 `LinkableStrategy`、设置流程特权会话窗口（默认 1 小时）、`ErrProtectedFieldModified` 触发重认证、hook 常量与会话签发排最后、Webhook 同步/异步与 5 MB 响应限制、`can_interrupt`/`parse_response`/`ignore_response` 互斥、204 与 200 回写字段、≥400 的 `messages[].detailed_messages[]` 解析、地址验证 hook 的 403/303 分流。
5. 读第 9 章并对照 [拆解注释/04-会话Cookie连续性与注销注释.md](拆解注释/04-会话Cookie连续性与注销注释.md)，核对会话字段与设备信息、`SetAuthenticatorAssuranceLevel` 的 AMR→AAL 推导（`aal0`/`aal1`/`aal2` 与 legacy `recovery_link` 分支）、`NewInactiveSession` 的 `ory_st_`/`ory_lo_` 前缀与 32 位随机串、Cookie `ory_kratos_session` 的 Path/Domain/SameSite/Secure/MaxAge、`X-Session-Token`/Cookie/`Bearer` 提取优先级、`DoesSessionSatisfy`（`aal1`/`aal2`/`highest_available` 与 `available_aal` 写回）、`ActivateSession` 拒绝禁用身份、whoami 的 `X-Kratos-Authenticated-Identity-Id` 与可选缓存头、`RevokeSessionsIdentityExcept`、`ExtendSession` 与 `CanBeRefreshed`、`ory_kratos_continuity`、`SecureRedirectTo` 白名单、配置默认值（会话 24 小时、链接/验证码 1 小时、特权窗口 1 小时、HIBP 开启等）与注销流程的 `logout_token` 与 CSRF。
6. 读第 10、11 章并对照 [拆解注释/05-OIDC联邦Courier投递CLI与Hook装配注释.md](拆解注释/05-OIDC联邦Courier投递CLI与Hook装配注释.md)，核对 OIDC `state` 加密/解密与 provider 比对、浏览器连续性 cookie 与 API 会话令牌交换码两条回调校验路径、OAuth2 PKCE 与 OAuth1 换 token、`claims.Validate` 仅查 `sub`/`iss`、冲突身份默认拒绝并转注册、合并时只追加凭证不改 traits、Jsonnet 映射与已验证地址提取、Debug 日志中的敏感 claims、恢复令牌 HMAC 落库与 `NOT used` 一次消费、Courier 的 `send_count` 重试/abandoned 与失败重排、SMTP `MandatoryStartTLS`/`smtps`/`skip_ssl_verify`/`disable_starttls`、HTTP 通道 0 重试与 10 秒连接超时、CLI 的分批部分成功与 `FailSilently`、`getHooks` 把 `session` 强制排到最后。
7. 读第 12、13、14 章与 [检测映射.md](检测映射.md)，把 9 条行为链 C1～C9（凭证写入与 MFA 变更、密码策略与迁移、恢复/验证与管理员重置、会话签发与 AAL 升级、会话续期与撤销、设置流程特权窗口与受保护字段、Webhook 外发与回写、OIDC 联邦与冲突合并、身份管理 API/CLI 批量操作）对应到数据库表、API 请求、日志字段、事件与邮件/HTTP 出口；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码与根目录说明/许可文件按固定版本取得并保留原始字节，90 个文件、953,464 字节、27,492 行，`SHA256SUMS.txt`（10,011 字节）已逐项复算 90/90 一致。所有对象、分支、字段、默认值与行号描述来自静态阅读；五篇注释共 100 处代码块为原文逐行节选，未改动代码字符。
- **未执行**：未安装、编译或启动 Ory Kratos、Go 工具链、PostgreSQL/MySQL/CockroachDB/SQLite、SMTP 服务器、Hydra、Ory CLI、Docker 或任何测试/迁移/部署脚本；未注册身份、登录、启用 MFA、发起恢复/验证、签发或撤销会话、触发 Webhook 或 Courier 投递；未运行检测规则、查询或隔离验证步骤。
- **未实测**：密码策略与 HIBP 网络错误分支、哈希迁移钩子、TOTP 时间窗口与重放窗口、WebAuthn/Passkey 签名计数器未更新导致的克隆检测缺口、lookup secret 并发重放窗口、`code`/`link` 策略的令牌匹配与一次性消费竞态、`DeleteIdentity` 的级联依赖（迁移未归档）、`MoveToNewFlow` 的交换码失效语义、OIDC provider 具体验签/nonce 处理、冲突合并策略实现、`web_hook` 异步 goroutine 的行为与超时、`require_verified_address` 的 403/303 响应、`ExtendSession` 的 Cockroach 行锁路径、`IssueCookie` 的 alias 条件与 SameSite/MaxAge 回退、`ActivateSession` 的 span 属性、`Valid`/`GetSession`/`DoesSessionSatisfy` 的并发一致性、Courier worker 定时与并发、SMTP 模板渲染与 HTML 主体、`DeleteRecoveryToken` 与 HMAC 的一致性均未在运行环境验证。文中标注“方向”“示意”“静态”“草稿”的规则、查询与验证设计不是已发布规则或已验证结论。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [ory/kratos](https://github.com/ory/kratos) | 标签 `v26.2.0`（标签对象 `11979ed02d86a3a540fb5fbf2e59c9af44b98ac1`），提交 `9d7085948039ffb8960160d4979f71527b5cf4d5` | Apache-2.0（根目录 `LICENSE` 随附） | [上游原文（90 个文件）](上游原文/Kratos-v26.2.0/LICENSE) |
| 本库补写的机制文、五篇注释、索引、检测映射与来源说明 | 本项目 | MIT | 本目录各 Markdown 文件及 [来源说明](../../../../参考资料/来源说明/红队与对抗/Ory%20Kratos身份生命周期.md) |

上游版权头与 `LICENSE` 保留原样。取得日期为 2026-12-21。

## 相邻目录

- 上级：[企业身份与信任关系](../README.md)
- 同板块：[目录信任与身份同步](../目录信任与身份同步/README.md)
- 上两级总览：[凭据获取与身份攻击](../../README.md)、[身份权限](../../../README.md)
- 相关专题：[令牌与权限模型](../../令牌与权限模型/README.md)、[NTLM与认证中继](../../NTLM与认证中继/README.md)、[Kerberos攻击族](../../Kerberos攻击族/README.md)、[ActiveDirectory目录](../../../ActiveDirectory目录/README.md)、[授权策略](../../../授权策略/README.md)
- 来源登记：[Ory Kratos 身份生命周期](../../../../参考资料/来源说明/红队与对抗/Ory%20Kratos身份生命周期.md)

## 出处

- 上游仓库：<https://github.com/ory/kratos>，标签 `v26.2.0`，提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，取得日期 2026-12-21，许可 Apache-2.0。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
