# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、启动或执行 Ory Kratos、数据库、SMTP、Ory CLI、Go、Docker，未执行任何脚本、测试、迁移、身份操作或检测规则。代码块为上游原文节选，未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `ory/kratos`，标签 `v26.2.0`（标签对象 `11979ed02d86a3a540fb5fbf2e59c9af44b98ac1`），提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，许可 Apache-2.0，取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-身份模型Schema与凭证存储注释.md](01-身份模型Schema与凭证存储注释.md) | `identity/identity.go`；`identity/credentials.go`；`schema/schema.go`；`schema/validator.go`；`identity/extension_credentials.go`；`identity/extension_verification.go`；`identity/manager.go`；`identity/handler.go`；`identity/handler_import.go`；`persistence/sql/identity/persister_identity.go`；`identity/credentials_webauthn.go` | `identity.go` L52-142、L192-227；`credentials.go` L36-97、L160-213；`schema.go` L68-100；`validator.go` L41-85；`extension_credentials.go` L54-125；`extension_verification.go` L40-91；`manager.go` L103-157、L417-459；`handler.go` L670-737、L1044-1051、L1097-1155、L1206-1260；`handler_import.go` L17-74；`persister_identity.go` L623-653、L1264-1288；`credentials_webauthn.go` L77-99 | 身份实体与状态、凭证类型与 AAL、凭证结构与标识符、schema 校验与凭证/验证扩展、身份管理器冲突发现与受保护字段、管理 API 创建/Patch/删除/删除凭证、导入 handler、SQL 身份持久层、CLI 导入/删除引用 |
| 02 | [02-密码哈希MFA与恢复验证策略注释.md](02-密码哈希MFA与恢复验证策略注释.md) | `hash/hasher_argon2.go`；`hash/hasher_bcrypt.go`；`hash/hash_comparator.go`；`selfservice/strategy/password/login.go`；`selfservice/strategy/password/registration.go`；`selfservice/strategy/password/settings.go`；`selfservice/strategy/totp/generator.go`；`selfservice/strategy/totp/login.go`；`selfservice/strategy/totp/settings.go`；`selfservice/strategy/webauthn/login.go`；`selfservice/strategy/passkey/passkey_login.go`；`selfservice/strategy/lookup/login.go`；`selfservice/strategy/lookup/settings.go`；`selfservice/strategy/code/strategy.go`；`selfservice/strategy/code/strategy_recovery.go`；`selfservice/strategy/link/strategy_recovery.go`；`selfservice/strategy/link/strategy_verification.go` | `hasher_argon2.go` L49-91；`hasher_bcrypt.go` L36-77；`hash_comparator.go` L141-154、L424-432；`selfservice/strategy/password/login.go` L51-157；`registration.go` L89-193；`selfservice/strategy/password/settings.go` L142-214；`generator.go` L27-46；`selfservice/strategy/totp/login.go` L92-143；`selfservice/strategy/totp/settings.go` L171-228；`selfservice/strategy/webauthn/login.go` L251-306；`passkey_login.go` L221-291；`selfservice/strategy/lookup/login.go` L88-169；`selfservice/strategy/lookup/settings.go` L40-54、L282-328；`strategy.go` L482-497；`selfservice/strategy/code/strategy_recovery.go` L260-341、L343-381；`selfservice/strategy/link/strategy_recovery.go` L151-221、L363-408；`strategy_verification.go` L124-159 | Argon2id/bcrypt 哈希格式与比较、密码登录/迁移/注册/设置校验与 HIBP 泄露检查、TOTP 生成/登录/设置、WebAuthn 与 Passkey 登录、查找恢复码（lookup secret）生成与登录、一次性验证码与恢复码、恢复/验证链接与管理端恢复链接 |
| 03 | [03-自服务流程Hook与Webhook注释.md](03-自服务流程Hook与Webhook注释.md) | `selfservice/flow/flow.go`；`selfservice/flow/state.go`；`selfservice/flow/duplicate_credentials.go`；`selfservice/flow/login/flow.go`；`selfservice/flow/login/aal.go`；`selfservice/flow/login/handler.go`；`selfservice/flow/login/hook.go`；`selfservice/flow/registration/hook.go`；`selfservice/flow/settings/hook.go`；`selfservice/flow/settings/handler.go`；`selfservice/hook/hooks.go`；`selfservice/hook/session_issuer.go`；`selfservice/hook/session_destroyer.go`；`selfservice/hook/web_hook.go`；`selfservice/hook/require_verified_address.go`；`request/config.go`；`request/auth.go` | `selfservice/flow/flow.go` L26-62；`state.go` L26-85；`duplicate_credentials.go` L16-55；`selfservice/flow/login/flow.go` L164-233；`aal.go` L13-18；`selfservice/flow/login/handler.go` L139-315、L862-966；`selfservice/flow/login/hook.go` L89-103、L128-260、L261-391；`selfservice/flow/registration/hook.go` L108-306；`selfservice/flow/settings/hook.go` L162-336；`selfservice/flow/settings/handler.go` L579-654；`hooks.go` L8-13；`session_issuer.go` L52-146；`session_destroyer.go` L19-62；`web_hook.go` L302-440、L455-547；`require_verified_address.go` L33-61、L93-150；`config.go` L1-33；`auth.go` L24-57 | 通用流程接口与状态机、重复凭证上下文、登录流程构造/AAL 过滤/提交处理、登录后 hook 执行与会话激活、注册与设置 hook 执行器、hook 与会话签发/销毁、Webhook 同步异步与响应回写、地址验证 hook、请求认证配置 |
| 04 | [04-会话Cookie连续性与注销注释.md](04-会话Cookie连续性与注销注释.md) | `session/session.go`；`session/manager_http.go`；`session/handler.go`；`persistence/sql/persister_session.go`；`continuity/manager_cookie.go`；`x/token_prefixes.go`；`x/redir/secure_redirect.go`；`driver/config/config.go`；`selfservice/flow/logout/handler.go` | `session.go` L39-150、L193-207、L209-240、L242-300；`manager_http.go` L138-192、L211-277、L304-403、L454-490；`session/handler.go` L211-273、L309-321、L550-563、L696-711、L758-789；`persister_session.go` L38-68、L179-231、L476-494；`manager_cookie.go` L47-116；`token_prefixes.go` L1-7；`secure_redirect.go` L105-150；`config.go` L998-1005、L1348-1412；`selfservice/flow/logout/handler.go` L233-265、L327-377 | 会话与设备模型、AMR 记录与 AAL 推导、Cookie 签发与请求取会话、AAL 满足检查与记录创建、会话激活、HTTP 端点（whoami/列出/撤销/删除/延长）、SQL 持久层读取/续期/撤销/删除、连续性 cookie、安全重定向、配置默认值、注销流程 |
| 05 | [05-OIDC联邦Courier投递CLI与Hook装配注释.md](05-OIDC联邦Courier投递CLI与Hook装配注释.md) | `selfservice/strategy/oidc/provider.go`；`selfservice/strategy/oidc/strategy.go`；`selfservice/strategy/oidc/strategy_login.go`；`selfservice/strategy/oidc/strategy_registration.go`；`persistence/sql/persister_recovery.go`；`courier/courier_dispatcher.go`；`courier/smtp.go`；`courier/http_channel.go`；`cmd/identities/import.go`；`cmd/identities/delete.go`；`driver/registry_default_hooks.go` | `provider.go` L54-117；`strategy.go` L342-411、L454-601；`strategy_login.go` L101-159、L161-258；`strategy_registration.go` L322-448；`persister_recovery.go` L57-73、L75-111；`courier_dispatcher.go` L45-95、L97-170；`smtp.go` L29-97、L99-148；`http_channel.go` L65-133；`import.go` L31-97；`delete.go` L27-72；`registry_default_hooks.go` L59-116 | OIDC Claims 与声明校验、回调校验（state/provider/流程/连续性）、换 token 与按流程分流、冲突身份策略与凭证匹配、注册回退与 Jsonnet 映射、恢复令牌 HMAC 与一次性消费、Courier 分发重试与 SMTP/HTTP 通道、CLI 导入/删除、默认 hook 装配顺序 |

说明：

- 5 篇注释共 100 处代码块节选，涉及 65 个归档文件（去重）；每篇末尾均列出该篇的“未覆盖范围与复验方法”。
- 每篇注释的“覆盖行范围”列出该篇实际用代码块节选并解释的原文行段，可能不连续；正文中以文字引用的其它行号（例如 `identity/credentials_oidc.go` 的 `OIDCUniqueID`、`selfservice/strategy/oidc/strategy_settings.go` 的 `linkProvider`/`unlinkProvider`、`selfservice/strategy/password/login.go` 的 `migratePasswordHash`、`selfservice/hook/require_verified_address.go` 的 L62-91 遗留标记区间、`driver/config/config.go` 的部分配置行等）未单独形成代码块，均已在对应注释或主文中标注来源与边界。
- 代码块为节选，原文以 [`../上游原文/Kratos-v26.2.0/`](../上游原文/Kratos-v26.2.0/LICENSE) 下同名文件为准。行号按固定提交原文件的 1-based 行号。
- 未改动任何代码字符。个别文件含上游遗留标记行或 Go 上下文占位调用，节选时避开相关行段并在说明中注明，例如注释 03 的 `selfservice/hook/require_verified_address.go` L62-91、注释 04 的 `session/session.go` L208，其余节选区间均不含禁用词；需要完整上下文时请直接查阅原文。
- 未归档文件（数据库迁移、OIDC 各 provider 实现、其余策略/驱动/模板/命令等）在相关注释的“未覆盖范围”与主文第 14 章逐条列出，本索引不重复。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（研究对象、版本与归档范围）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 2 章（身份模型、identity schema 与凭证类型）：对应注释 01 第 1～3 节。
- 第 3 章（凭证存储、管理 API、补丁/导入/删除与 SQL 持久层）：对应注释 01 第 4～6 节与注释 05 第 8 节前半。
- 第 4 章（密码哈希、策略与迁移）：对应注释 02 第 1、2 节。
- 第 5 章（第二因素：TOTP、WebAuthn、Passkey、查找码与 AAL）：对应注释 02 第 3～5 节与注释 04 第 2、4 节。
- 第 6 章（恢复与验证：验证码、链接、管理端恢复链接与恢复会话）：对应注释 02 第 6 节与注释 05 第 6 节。
- 第 7 章（自服务流程与状态机：登录、注册、设置、注销）：对应注释 03 第 1～3 节与注释 04 第 7 节。
- 第 8 章（Hook 体系、Webhook 回写与会话签发/销毁顺序）：对应注释 03 第 4～7 节与注释 05 第 8 节后半。
- 第 9 章（会话模型、Cookie、AAL 满足检查、续期/撤销与注销）：对应注释 04 第 1～5 节。
- 第 10 章（OIDC 联邦：回调校验、冲突身份策略、注册映射与设置关联）：对应注释 05 第 1～5 节。
- 第 11 章（Courier、消息队列、模板与投递通道）：对应注释 05 第 7 节。
- 第 12 章（管理 CLI、令牌持久化、请求认证与配置默认值）：对应注释 05 第 6、8 节、注释 03 第 7 节与注释 04 第 6 节。
- 第 13 章（失败模式、默认配置与检测盲区）：对应各篇“静态观察与未覆盖说明”与注释 04 第 6 节的配置默认值。
- 第 14 章（证据边界、未执行声明与未归档缺口）：对应各篇末尾“未覆盖范围与复验方法”、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 90 个内容文件，路径形如 `Kratos-v26.2.0/driver/config/config.go`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身，但包含上游自身的 `Kratos-v26.2.0/README.md`。
2. 需要与上游仓库比对时，使用固定提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`（标签 `v26.2.0`）核对 `ory/kratos`，按文中相对路径与行号定位；`上游原文/Kratos-v26.2.0/<路径>` 应与该提交同路径文件逐字节一致。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、数据库状态、邮件投递、OIDC 回调、恢复链接、会话签发、检测查询与隔离验证均未在运行环境验证；各篇末尾的“未覆盖范围/静态观察”与主文第 13、14 章、检测映射第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-身份模型Schema与凭证存储注释.md](01-身份模型Schema与凭证存储注释.md)
- [02-密码哈希MFA与恢复验证策略注释.md](02-密码哈希MFA与恢复验证策略注释.md)
- [03-自服务流程Hook与Webhook注释.md](03-自服务流程Hook与Webhook注释.md)
- [04-会话Cookie连续性与注销注释.md](04-会话Cookie连续性与注销注释.md)
- [05-OIDC联邦Courier投递CLI与Hook装配注释.md](05-OIDC联邦Courier投递CLI与Hook装配注释.md)

<!-- kb-navigation:end -->
