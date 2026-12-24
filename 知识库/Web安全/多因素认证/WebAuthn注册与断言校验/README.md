# WebAuthn v0.18.2 注册与断言校验机制：配置、仪式流程、证明格式、扩展与元数据信任

本专题以开源 Go WebAuthn 依赖方（Relying Party，RP）后端库 `go-webauthn/webauthn` 的固定版本 **v0.18.2** 为样本，拆解“配置校验与策略归一化 → 注册创建选项与会话 → 注册响应解析与客户端数据校验 → 认证器数据与证明对象分派 → 各证明格式的证书链与信任锚 → 凭据记录构造、复验与筛选 → 登录起点与可发现凭据 → 断言校验、验签、计数器与标志更新 → 扩展输出记录与注册期断言 → 元数据信任与状态报告 → Related Origins 与缓存提供者”的完整机制，并记录各阶段的设计取舍与证据边界。全部内容固定到 `go-webauthn/webauthn` 标签 `v0.18.2`（附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e` 指向提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`，提交信息 `release: v0.18.2 (#803)`，提交日期 2026-09-19，许可 BSD-3-Clause，仓库根 `LICENSE` 为 BSD-3-Clause 全文），代码、随仓库文档、工程元数据与许可文件均取自同一提交。所有行号均指上述固定提交的原文件；上游原文、中文逐段注释与本库补写正文分开保存。未安装 Go 工具链，未编译、导入或运行该库、任何认证器、元数据提供者或检测工具；未构造任何注册或断言响应、CBOR 数据、证书、JWS 或元数据 BLOB，未访问任何 MDS 端点，未执行任何注册、登录、证明或元数据校验步骤，未实测。全部内容为静态阅读与文本核对。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（15 章，另含“目录”共 16 个二级标题）：背景、问题域与固定上游；总体架构、核心对象与错误模型；配置校验、默认值与策略归一化；注册起点：创建选项、挑战、用户句柄与排除列表；注册响应解析与客户端数据校验；认证器数据、证明对象与证明校验分派；证明格式处理器：证书链、信任锚与各格式差异；凭据记录构造、复验与筛选策略；登录起点：允许凭据、可发现登录与会话记录；断言校验主流程与会话绑定；断言响应验签、计数器与凭据标志更新；扩展结果记录、筛选与注册期断言；元数据信任：条目查询、状态报告与信任锚；公钥算法、CBOR 边界与持久化；Related Origins、缓存提供者与证据边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-注册起点与创建选项注释.md](拆解注释/01-注册起点与创建选项注释.md) | `webauthn/types.go`、`webauthn/registration.go`、`webauthn/registration_credential_parameters.go`、`webauthn/util.go`、`webauthn/types_session.go`：`Config` 校验与 `validated` 记忆化、来源/超时/不透明来源、策略零值归一化、过滤器互斥、`BeginRegistration` 挑战/用户实体/默认算法/选项/归一化/会话、`FinishRegistration`、`CreateCredential` 会话核对、`ValidateFilteredCredential` 的备份资格与 AAGUID 规则、用户句柄/会话挑战/绑定来源与 U2F 判定（21 处节选） |
| [拆解注释/02-注册响应解析与凭据构造注释.md](拆解注释/02-注册响应解析与凭据构造注释.md) | `protocol/credential.go`、`protocol/attestation.go`、`protocol/authenticator.go`、`protocol/client.go`、`webauthn/credential.go`：注册响应入口与 `id`/`rawId`/`type` 检查、证明对象两遍 CBOR 解码、`AuthenticatorData` 37 字节边界与凭据公钥重编码/消耗量、`CollectedClientData.Verify` 的挑战/来源/跨源/顶层来源/`tokenBinding`、`AttestationObject.Verify` 与证明分派及 `none` 特判、`NewCredential` 与历史 JSON 迁移、`Credential.Verify`（21 处节选） |
| [拆解注释/03-登录断言与可发现凭据注释.md](拆解注释/03-登录断言与可发现凭据注释.md) | `webauthn/login.go`、`webauthn/util.go`、`protocol/options.go`、`protocol/assertion.go`、`webauthn/authenticator.go`、`webauthn/credential.go`、`webauthn/types_session.go`：登录公开入口与凭据描述符、`beginLogin` 选项/挑战/来源/超时/AppID 清理、请求结构与响应解析、`validateLogin` 会话/用户所有权/`userHandle`/凭据查找/元数据/`GetAppID`、断言验签、计数器克隆告警、`CredentialFlags` 更新锁存语义、会话持久化字段（24 处节选） |
| [拆解注释/04-证明格式签名策略与证书链注释.md](拆解注释/04-证明格式签名策略与证书链注释.md) | `protocol/signature_policy.go`、`protocol/attestation_policy.go`、`protocol/signature.go`、`protocol/utils.go`、`protocol/attestation_packed.go`、`protocol/attestation_fido_u2f.go`、`protocol/attestation_androidkey.go`、`protocol/attestation_apple.go`、`protocol/attestation_safetynet.go`、`protocol/attestation_tpm.go`、`protocol/attestation_compound.go`：ECDSA 签名策略与归一、证书链工具与 `mangleNotAfter`、packed 基本/自证明、fido-u2f 单证书与 U2F 消息、android-key 双次验签与授权列表标签防护、Apple 匿名证明 nonce、SafetyNet JWS 链/主机名/时间窗、TPM 密钥参数/certInfo/AIK、compound 的 All/Any 策略（28 处节选） |
| [拆解注释/05-公钥算法CBOR扩展与元数据信任注释.md](拆解注释/05-公钥算法CBOR扩展与元数据信任注释.md) | `protocol/webauthncose/webauthncose.go`、`protocol/webauthncbor/webauthncbor.go`、`protocol/extensions_session.go`、`protocol/extensions_authenticator.go`、`protocol/metadata.go`、`metadata/status.go`、`metadata/metadata.go`、`protocol/related_origins.go`、`metadata/providers/cached/provider.go`：COSE 公钥解析/曲线绑定/算法查询、CBOR 固定选项与 `UnmarshalFirst`、客户端扩展输出未请求拒绝与 largeBlob、认证器扩展输出 `credProtect`/`credBlob`、元数据条目/状态报告生效与当前状态、`Statement.Verifier` 信任锚、Related Origins 归一化/5 标签上限、缓存提供者初始化（28 处节选） |
| [检测映射.md](检测映射.md) | WebAuthn 配置、会话、注册/登录请求、证明与元数据链路的观测层次与数据源、关键字段与判据、C1～C9 行为链、盲区与证据局限、查询方向与隔离验证设计草稿（未执行）、检测工程使用建议、未验证范围 |
| [上游原文/README.md](上游原文/README.md) | 固定版本与附注标签、BSD-3-Clause 许可、选取与排除范围（归档 90 个、排除 108 个）、分组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径相对 `上游原文/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/WebAuthn注册与断言校验.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、BSD-3-Clause 许可与 90 个文件的归档边界（根目录 11、`webauthn/` 18、`protocol/` 顶层 38、`protocol/webauthncose/` 7、`protocol/webauthncbor/` 1、`metadata/` 7、`metadata/providers/cached/` 5、`metadata/providers/memory/` 3），并把握主线：`Config.validate → Begin*（挑战/选项/会话） → Parse（JSON/CBOR/认证器数据） → Verify（客户端数据/认证器数据/证明格式/元数据） → NewCredential/ValidateFilteredCredential → validateLogin（会话/凭据/验签/计数器/标志） → 依赖方持久化`。
2. 读第 3 章并对照 [01 注释](拆解注释/01-注册起点与创建选项注释.md) 第 1 节，核对 `validated` 记忆化、`RPID` 域名字符串约束、`300000`／`120000` 毫秒默认超时、不透明来源与 Related Origins 构造约束、`RPTopOriginVerificationMode` 零值改写与三类策略零值归一化。
3. 读第 4 章并对照 [01 注释](拆解注释/01-注册起点与创建选项注释.md) 第 2、3.3 节，核对 `CreateChallenge` 的 32 字节随机挑战、`MinimumChallengeLength = 16`、用户句柄 1～64 字节检查、默认算法列表十项、选项应用顺序、`normalizeCreationOptions` 对 AppIDExclude 与 Hints 的处理以及会话字段来源。
4. 读第 5、6 章并对照 [02 注释](拆解注释/02-注册响应解析与凭据构造注释.md) 第 1～2 节，核对 `id`/`rawId` 一致性与空 id 拒绝、认证器数据最小 37 字节、`AT` 分支与 `idLength` 超过 1023 拒绝、凭据公钥 `UnmarshalFirst` 消耗量、证明对象两遍 CBOR 解码、`none` 特判与处理器注册表。
5. 读第 7 章并对照 [04 注释](拆解注释/04-证明格式签名策略与证书链注释.md)，核对 ECDSA DER/BER 策略、证书链工具与过期时间改写、packed 基本证明/自证明与叶证书属性、fido-u2f 单证书、android-key 授权列表标签防护与 challenge、Apple 扩展 nonce、SafetyNet 的 RS256 与系统信任库、TPM 版本/密钥匹配/certInfo、compound 子语句约束。
6. 读第 8～11 章并对照 [02 注释](拆解注释/02-注册响应解析与凭据构造注释.md) 第 4 节与 [03 注释](拆解注释/03-登录断言与可发现凭据注释.md)，核对 `NewCredential` 与扩展字段筛选、`Credential.Verify` 要求 MDS 非 nil、`ValidateFilteredCredential` 的 AAGUID 解析与过滤、登录起点与可发现登录、`validateLogin` 返回循环变量副本指针、`UpdateCounter` 克隆告警、`CredentialFlags.Update`／`UpdateWithUVInitialization` 的 UV 锁存差异。
7. 读第 12～15 章并对照 [05 注释](拆解注释/05-公钥算法CBOR扩展与元数据信任注释.md) 与 [检测映射.md](检测映射.md)，核对客户端/认证器扩展输出校验、元数据条目回退与状态报告生效规则、COSE 算法/曲线绑定与 CBOR 选项、Related Origins 归一化与标签上限、缓存提供者初始化，以及 C1～C9 行为链与证据边界；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态来源**：GitHub 仓库 `go-webauthn/webauthn` 标签 `v0.18.2`（附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e` 指向提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`）的 90 个选定文件，共 884,647 字节、20,891 行（按 LF 分行统计），全部为 LF 行尾、无 CR，单文件最大 `metadata/metadata.go`（63,487 字节）；分组为根目录 11 个、`webauthn/` 18 个、`protocol/` 顶层 38 个、`protocol/webauthncose/` 7 个、`protocol/webauthncbor/` 1 个、`metadata/` 7 个、`metadata/providers/cached/` 5 个、`metadata/providers/memory/` 3 个。逐文件 SHA-256 见 `上游原文/SHA256SUMS.txt`（90 行、9,816 字节，自身 SHA-256 为 `f97a4db92c1f640e14e8e6c9a7073a75526267bd3237f88e5b840ff6a182f604`）。
- **源码分析**：机制主文（15 章、16 个二级标题含目录、12,472 个汉字不含代码块）、五篇逐段注释（共 122 处上游原文精确节选：21 + 21 + 24 + 28 + 28，代码字符未改动）与检测映射中的调用链、字段、默认值、错误文本与差异均来自上述文件；所有配置校验、注册/登录仪式、证明与证书链校验、扩展校验、元数据提供者网络行为、状态报告判定、计数器与标志更新、Related Origins 响应与观测点均属于静态推演，**未执行验证**。
- **本机实测**：无。未安装 Go 工具链或任何依赖，未运行 `go test`、本库、认证器或元数据提供者，未构造或解析任何注册/断言响应、CBOR 数据、证书、JWS 或元数据 BLOB，未访问任何 MDS 端点，未生成或部署 Sigma/YARA/Suricata 规则或执行任何检测查询。
- **已知缺口**：未归档的 `testing/`（3 个）、`.github/`（11 个）、79 个 `*_test.go`、7 个根目录工具配置文件与 8 个非测试源文件（`protocol/iso3166.go`、`protocol/mldsa.go`、`protocol/mldsa_unsupported.go`、`protocol/webauthncose/akp.go`、`akp_unsupported.go`、`cose_algorithm_identifier_mldsa.go`、`mldsa.go`、`secp256k1.go`）未逐行核对；已归档但未逐段注释的 `webauthn/doc.go`、`webauthn/registration_opt.go`、`webauthn/login_opt.go`、`webauthn/extensions_opt.go`、`webauthn/related_origins.go`、`protocol/options.go` 其余部分、`protocol/extensions_inputs.go`、`protocol/extensions_outputs.go`、`protocol/errors.go`、`protocol/decoder.go`、`metadata/decode.go`、`metadata/const.go`、`metadata/types.go`、`metadata/providers/memory/`、`metadata/providers/cached/` 的 `get`/`outdated`/原子替换实现以及 `*_gen.go` 生成代码未逐行核对；源码观察到的若干差异（`Config.validate` 记忆化后直接改配置不重新校验、`Filtering` 非 nil 时零长度 AAGUID 会被判非法 UUID、`validateLogin` 返回循环变量副本指针、`UpdateCounter` 非递增时持续保留克隆告警、`CredentialFlags.Update` 与 `UpdateWithUVInitialization` 对 UV 的锁存差异、`SessionData` 的 MessagePack 解码不重置省略的 `Extensions`、packed 基本证明忽略元数据参数且不校信任链、Android Key/Apple 使用 `mangleNotAfter` 接受过期证书、缓存提供者过期且下载失败不回退过期缓存等）均为静态结论，未复现运行后果；详见 [机制与源码拆解.md](机制与源码拆解.md) 第 15 章与 [来源说明](../../../参考资料/来源说明/红队与对抗/WebAuthn注册与断言校验.md)。

## 来源与许可摘要

- **上游**：<https://github.com/go-webauthn/webauthn>，标签 `v0.18.2`，附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e`，指向提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`（提交日期 2026-09-19），取得日期 2026-12-22。许可 BSD-3-Clause（根目录 `LICENSE` 为 BSD-3-Clause 全文 25 行、1,501 字节，`README.md` 顶部许可证徽标指向 BSD-3-Clause 许可页）。归档的 `README.md`、`LICENSE`、`go.mod`、`go.sum`、`Makefile`、`CITATION.cff`、`CHANGELOG.md`、`MIGRATION.md` 等文件与源码保持原样，未改动任何字符。
- **归档**：`上游原文/WebAuthn-v0.18.2/` 共 90 个文件、884,647 字节、20,891 行，单文件最大 `metadata/metadata.go`（63,487 字节），全部小于 5 MB；经浅克隆（`--depth 1 --branch v0.18.2`）后从固定提交工作树逐文件原样复制，归档文件为 LF 行尾、无 CR，`SHA256SUMS.txt` 按原始字节计算。
- **仅登记未复制**：`.github/`（11 个）、`testing/`（3 个 mock）、79 个 `*_test.go`、7 个根目录工具配置文件与 8 个非测试源文件（ISO 3166、ML-DSA、AKP 与 secp256k1 相关路径）、检测规则与查询、真实认证器/证书/MDS 响应样本；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/WebAuthn注册与断言校验.md)。
- **许可分层**：本专题补写的 11 个 Markdown 文档（专题 README、机制与源码拆解、检测映射、拆解注释索引与 5 篇注释、上游原文 README、来源说明）按项目约定采用 MIT；上游原文保持原样，其 BSD-3-Clause 条款与自写文档许可分别适用，引用或再分发上游原文或派生节选前请阅读 `LICENSE` 全文。
- **更完整的校验记录与引用入口**：见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)、[上游原文/WebAuthn-v0.18.2/LICENSE](上游原文/WebAuthn-v0.18.2/LICENSE) 与[来源说明](../../../参考资料/来源说明/红队与对抗/WebAuthn注册与断言校验.md)。

## 相邻目录

- 上级导航：[Web安全](../../README.md)、[知识库](../../../README.md)
- 相邻专题：[OIDC 代理登录与会话](../../OAuth与OIDC/OIDC代理登录与会话/README.md)、[SAML 断言处理与元数据信任](../../SAML集成/SAML断言处理与元数据信任/README.md)、[JWT 签发校验与密钥轮换](../../JWT安全集成/JWT签发校验与密钥轮换/README.md)、[OPA 策略求值与决策](../../../身份权限/授权策略/OPA策略求值与决策/README.md)（同为身份认证、令牌签发或授权决策链路，可与本专题的会话状态、来源校验、签名与策略求值对照）

## 出处

- 上游仓库：<https://github.com/go-webauthn/webauthn>，标签 `v0.18.2`，附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e`，提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`，取得日期 2026-12-22，许可 BSD-3-Clause。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
