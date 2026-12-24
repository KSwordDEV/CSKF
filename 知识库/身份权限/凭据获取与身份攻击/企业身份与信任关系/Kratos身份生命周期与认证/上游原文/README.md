# 上游原文：Ory Kratos v26.2.0（固定提交）

本目录保存专题 [企业身份全生命周期](../README.md) 所依据的上游原文节选。固定上游为 [ory/kratos](https://github.com/ory/kratos) 标签 `v26.2.0`（标签对象 `11979ed02d86a3a540fb5fbf2e59c9af44b98ac1`），解引用提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`，许可 Apache-2.0（根目录 `LICENSE` 原文随附），取得日期 2026-12-21。全部内容为静态阅读所需文件，未安装、编译或运行 Kratos、数据库、SMTP、Ory CLI、Go、Docker，未执行任何脚本、测试、迁移或登录/注册/恢复/注销操作。

## 目录与体量

- 内容文件：90 个；总字节：953,464 字节；总行数：27,492 行；单文件最大：`driver/config/config.go`（67,223 字节，1,606 行）；全部文件小于 5 MB（最大 67,223 字节）。
- 校验清单：[SHA256SUMS.txt](SHA256SUMS.txt)（10,011 字节，SHA-256 `c58a9b511efaede7f7591fdd67c1908c526f9fb491289c57bae0d52403c2544c`）。清单路径相对本目录（`上游原文/`），形如 `Kratos-v26.2.0/driver/config/config.go`，两空格分隔、UTF-8 无 BOM、LF；不含本 README 与清单自身，但包含上游自身的 `Kratos-v26.2.0/README.md`。
- 原文按仓库相对路径存放于 `Kratos-v26.2.0/`；文件字节与固定提交一致，未做任何修改。根目录文件 3 个：`LICENSE`、`README.md`、`anonymous_sessions.md`。

### 分组体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | --- | --- | --- |
| (根目录) | 3 | 55,244 | 1,002 |
| cmd/identities/ | 2 | 4,477 | 170 |
| continuity/ | 3 | 9,396 | 329 |
| courier/ | 3 | 13,659 | 474 |
| driver/ | 2 | 70,583 | 1,722 |
| hash/ | 4 | 28,193 | 975 |
| identity/ | 13 | 118,093 | 3,759 |
| persistence/sql/ | 4 | 79,985 | 2,469 |
| request/ | 2 | 3,324 | 127 |
| schema/ | 4 | 11,005 | 453 |
| selfservice/flow/ | 3 | 6,838 | 245 |
| selfservice/flow/login/ | 4 | 60,978 | 1,744 |
| selfservice/flow/logout/ | 1 | 11,814 | 377 |
| selfservice/flow/registration/ | 1 | 12,855 | 365 |
| selfservice/flow/settings/ | 3 | 45,560 | 1,252 |
| selfservice/hook/ | 5 | 32,781 | 960 |
| selfservice/strategy/code/ | 3 | 76,933 | 2,104 |
| selfservice/strategy/link/ | 2 | 32,554 | 880 |
| selfservice/strategy/lookup/ | 2 | 18,846 | 548 |
| selfservice/strategy/oidc/ | 4 | 80,297 | 2,143 |
| selfservice/strategy/passkey/ | 2 | 19,317 | 589 |
| selfservice/strategy/password/ | 4 | 33,782 | 952 |
| selfservice/strategy/totp/ | 3 | 17,085 | 518 |
| selfservice/strategy/webauthn/ | 2 | 20,177 | 571 |
| session/ | 8 | 80,395 | 2,465 |
| x/ | 3 | 9,293 | 299 |
| 合计 | 90 | 953,464 | 27,492 |

## 选取原则与排除范围

以 50～90 个核心文件为上限，选取与企业身份全生命周期主线直接相关的 Go 源文件与根目录许可/说明文件：

- 根目录：`LICENSE`（许可原文）、`README.md`（上游项目说明）、`anonymous_sessions.md`（匿名会话设计说明，涉及会话与身份绑定、`ActivateSession`、whoami 与 tokenizer 主体声明）。
- 身份与 schema：`identity/` 13 个文件（身份实体、凭证类型与 6 种凭证配置、管理器、管理 API handler、导入 handler、凭证与验证扩展）；`schema/` 4 个文件（schema 读取、校验器、扩展接口与加载器）。
- 会话与连续性：`session/` 8 个文件（会话模型、错误、扩展、handler、manager、HTTP 管理、持久化接口、tokenizer）；`continuity/` 3 个文件（连续性管理器、cookie 实现、容器）。
- 哈希与密码：`hash/` 4 个文件（hasher 接口、Argon2、bcrypt、hash 比较器）。
- 自服务流程：`selfservice/flow/` 3 个文件（流程接口、状态、重复凭证上下文）；`login/` 4 个、`registration/` 1 个、`settings/` 3 个、`logout/` 1 个。
- 策略：`password/` 4 个、`totp/` 3 个、`webauthn/` 2 个、`passkey/` 2 个、`lookup/` 2 个、`code/` 3 个、`link/` 2 个、`oidc/` 4 个。
- Hook 与请求：`selfservice/hook/` 5 个（hook 常量、webhook、会话签发、会话销毁、要求已验证地址）；`request/` 2 个（请求配置、认证策略）。
- 驱动与配置：`driver/config/config.go`（默认配置与默认值）、`driver/registry_default_hooks.go`（默认 hook 装配）。
- 投递与持久化：`courier/` 3 个（分发器、SMTP、HTTP 通道）；`persistence/sql/` 4 个（persister 基础、会话持久层、恢复持久层、身份持久层）。
- 命令行与辅助：`cmd/identities/` 2 个（导入、删除）；`x/` 3 个（cookie 键、token 前缀、安全重定向）。

未复制整仓，未检出 Git 历史（浅克隆仅取固定标签 commit）。排除范围包括：测试文件与测试快照、数据库迁移 SQL 与 `persistence/sql/migrations/`、OpenAPI/JSON schema 与配置 schema（`embedx/`、`.schema/`）、`ui/` 前端、`driver/registry_default.go` 等大型装配文件、`driver/config` 之外的驱动与日志/指标实现、OIDC 各 provider 具体实现（`provider_oauth2.go` 等）、`selfservice/strategy/*` 下其余文件（如 `profile`、`saml`、`webauthn`/`passkey` 的 settings 文件、`code`/`link` 的 sender 与其它方法文件）、`selfservice/strategy/oidc/strategy_settings.go` 与 `provider.go` 之外的设置关联、`courier/` 其余文件（模板加载、模板类型、消息持久层接口实现等）、`persistence/sql/` 中的 flows/identity 之外的 persister、`ci/`、`cmd/` 其余子命令（serve、migrate、courier、identity 之外的 seed/format 等）、`internal/`、`pkg/`、第三方依赖。未归档部分在机制主文第 14 章与来源说明的已知缺口逐条列出。

## 文件清单

下表列出 90 个内容文件的相对路径（相对 `Kratos-v26.2.0/`）、字节数与行数；SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `LICENSE` | 11,558 | 201 |
| `README.md` | 30,088 | 517 |
| `anonymous_sessions.md` | 13,598 | 284 |
| `cmd/identities/delete.go` | 2,030 | 72 |
| `cmd/identities/import.go` | 2,447 | 98 |
| `continuity/container.go` | 1,991 | 67 |
| `continuity/manager.go` | 1,911 | 84 |
| `continuity/manager_cookie.go` | 5,494 | 178 |
| `courier/courier_dispatcher.go` | 5,369 | 170 |
| `courier/http_channel.go` | 4,313 | 156 |
| `courier/smtp.go` | 3,977 | 148 |
| `driver/config/config.go` | 67,223 | 1,606 |
| `driver/registry_default_hooks.go` | 3,360 | 116 |
| `hash/hash_comparator.go` | 23,231 | 784 |
| `hash/hasher.go` | 623 | 23 |
| `hash/hasher_argon2.go` | 2,449 | 91 |
| `hash/hasher_bcrypt.go` | 1,890 | 77 |
| `identity/credentials.go` | 9,371 | 293 |
| `identity/credentials_code.go` | 2,230 | 89 |
| `identity/credentials_lookup.go` | 1,335 | 44 |
| `identity/credentials_oidc.go` | 3,542 | 123 |
| `identity/credentials_password.go` | 848 | 21 |
| `identity/credentials_totp.go` | 388 | 12 |
| `identity/credentials_webauthn.go` | 6,166 | 171 |
| `identity/extension_credentials.go` | 3,451 | 130 |
| `identity/extension_verification.go` | 3,111 | 124 |
| `identity/handler.go` | 40,701 | 1,266 |
| `identity/handler_import.go` | 5,289 | 162 |
| `identity/identity.go` | 23,538 | 735 |
| `identity/manager.go` | 18,123 | 589 |
| `persistence/sql/identity/persister_identity.go` | 53,362 | 1,588 |
| `persistence/sql/persister.go` | 6,175 | 235 |
| `persistence/sql/persister_recovery.go` | 4,544 | 135 |
| `persistence/sql/persister_session.go` | 15,904 | 511 |
| `request/auth.go` | 2,201 | 94 |
| `request/config.go` | 1,123 | 33 |
| `schema/extension.go` | 4,484 | 180 |
| `schema/loader.go` | 244 | 10 |
| `schema/schema.go` | 4,167 | 178 |
| `schema/validator.go` | 2,110 | 85 |
| `selfservice/flow/duplicate_credentials.go` | 1,485 | 55 |
| `selfservice/flow/flow.go` | 1,481 | 62 |
| `selfservice/flow/login/aal.go` | 403 | 18 |
| `selfservice/flow/login/flow.go` | 11,316 | 296 |
| `selfservice/flow/login/handler.go` | 34,375 | 966 |
| `selfservice/flow/login/hook.go` | 14,884 | 464 |
| `selfservice/flow/logout/handler.go` | 11,814 | 377 |
| `selfservice/flow/registration/hook.go` | 12,855 | 365 |
| `selfservice/flow/settings/flow.go` | 8,584 | 245 |
| `selfservice/flow/settings/handler.go` | 25,165 | 654 |
| `selfservice/flow/settings/hook.go` | 11,811 | 353 |
| `selfservice/flow/state.go` | 3,872 | 128 |
| `selfservice/hook/hooks.go` | 392 | 13 |
| `selfservice/hook/require_verified_address.go` | 4,572 | 151 |
| `selfservice/hook/session_destroyer.go` | 2,200 | 62 |
| `selfservice/hook/session_issuer.go` | 5,508 | 156 |
| `selfservice/hook/web_hook.go` | 20,109 | 578 |
| `selfservice/strategy/code/strategy.go` | 16,221 | 523 |
| `selfservice/strategy/code/strategy_login.go` | 25,656 | 688 |
| `selfservice/strategy/code/strategy_recovery.go` | 35,056 | 893 |
| `selfservice/strategy/link/strategy_recovery.go` | 19,971 | 560 |
| `selfservice/strategy/link/strategy_verification.go` | 12,583 | 320 |
| `selfservice/strategy/lookup/login.go` | 6,210 | 169 |
| `selfservice/strategy/lookup/settings.go` | 12,636 | 379 |
| `selfservice/strategy/oidc/provider.go` | 5,827 | 151 |
| `selfservice/strategy/oidc/strategy.go` | 35,055 | 972 |
| `selfservice/strategy/oidc/strategy_login.go` | 20,147 | 503 |
| `selfservice/strategy/oidc/strategy_registration.go` | 19,268 | 517 |
| `selfservice/strategy/passkey/passkey_login.go` | 16,190 | 475 |
| `selfservice/strategy/passkey/passkey_strategy.go` | 3,127 | 114 |
| `selfservice/strategy/password/login.go` | 9,136 | 240 |
| `selfservice/strategy/password/registration.go` | 8,521 | 250 |
| `selfservice/strategy/password/settings.go` | 8,578 | 241 |
| `selfservice/strategy/password/validator.go` | 7,547 | 221 |
| `selfservice/strategy/totp/generator.go` | 1,425 | 59 |
| `selfservice/strategy/totp/login.go` | 4,898 | 143 |
| `selfservice/strategy/totp/settings.go` | 10,762 | 316 |
| `selfservice/strategy/webauthn/login.go` | 16,285 | 437 |
| `selfservice/strategy/webauthn/strategy.go` | 3,892 | 134 |
| `session/error.go` | 446 | 18 |
| `session/expand.go` | 1,365 | 50 |
| `session/handler.go` | 36,118 | 1,107 |
| `session/manager.go` | 6,470 | 171 |
| `session/manager_http.go` | 15,429 | 490 |
| `session/persistence.go` | 2,983 | 77 |
| `session/session.go` | 11,766 | 371 |
| `session/tokenizer.go` | 5,818 | 181 |
| `x/cookie.go` | 3,013 | 95 |
| `x/redir/secure_redirect.go` | 6,125 | 197 |
| `x/token_prefixes.go` | 155 | 7 |

## 校验方式

1. 切换到本目录（`上游原文/`），执行 `sha256sum -c SHA256SUMS.txt`（Windows 可用 Git Bash 或其它带 sha256sum 的环境），或在任意目录用 Python `hashlib.sha256` 按清单逐行读取 `Kratos-v26.2.0/<路径>` 计算比对。
2. 归档时已用 Python 逐项复算：90/90 一致，0 不匹配；复制前后逐字节一致。
3. 需要与上游仓库核对时，使用固定提交 `9d7085948039ffb8960160d4979f71527b5cf4d5`（标签 `v26.2.0`）核对 `ory/kratos` 同路径文件；本目录不应被修改，专题修订应更新本说明与校验清单。

## 限制

- 本目录只含选定文件，不能代表 Kratos 全仓；未归档的迁移 SQL、schema 定义、UI、其余策略/驱动/命令/模板等不在其中。
- 仅静态阅读；未安装、编译、启动或执行任何组件、脚本、CLI、数据库、SMTP、迁移、身份操作或检测验证。
- 许可与版权头保持原样；本目录不包含本库补写的机制文、注释、检测映射或来源说明，那些文件位于专题目录与参考资料目录。

<!-- kb-navigation:start -->

- [Kratos-v26.2.0/](Kratos-v26.2.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
