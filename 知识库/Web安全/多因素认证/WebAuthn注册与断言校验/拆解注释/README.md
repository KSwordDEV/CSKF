# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、编译、导入或运行 Go 工具链、`go-webauthn/webauthn` 库、任何认证器、元数据提供者或检测工具，未执行任何注册、登录、证明或元数据校验步骤。代码块为上游原文行节选（构建脚本从归档原文按行抽取，归档与 Markdown 均为 LF 行尾），未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：

- `go-webauthn/webauthn`，标签 `v0.18.2`（附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e`），提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`（提交信息 `release: v0.18.2 (#803)`，提交日期 2026-09-19），许可 BSD-3-Clause（仓库根 `LICENSE`），取得日期 2026-12-22。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-注册起点与创建选项注释.md](01-注册起点与创建选项注释.md) | `webauthn/types.go`；`webauthn/registration.go`；`webauthn/registration_credential_parameters.go`；`webauthn/util.go`；`webauthn/types_session.go` | `types.go` L15-23、L200-253、L164-197、L267-293、L299-311；`registration.go` L24-26、L30-57、L58-83、L85-111、L113-140、L145-167、L177-184、L190-234、L249-282；`registration_credential_parameters.go` L10-53；`util.go` L65-84、L94-106、L129-139、L143-151；`types_session.go` L66-80、L89-106 | `Config` 结构与 `New`、`validated` 记忆化、`RPID`/来源/超时/不透明来源校验、策略零值归一化、过滤器互斥检查；`BeginRegistration`／`BeginMediatedRegistration` 的挑战、用户实体、默认算法列表、选项应用、RP 与用户句柄检查、超时与 `normalizeCreationOptions`、会话字段；`FinishRegistration` 会话核对与 `CreateCredential`；`ValidateFilteredCredential` 的备份资格与 AAGUID 白名单/黑名单；用户句柄校验、会话挑战校验、来源绑定、扩展会话快照、U2F 判定与 `CredentialParametersDefault`（21 处节选） |
| 02 | [02-注册响应解析与凭据构造注释.md](02-注册响应解析与凭据构造注释.md) | `protocol/credential.go`；`protocol/attestation.go`；`protocol/authenticator.go`；`protocol/client.go`；`webauthn/credential.go` | `credential.go` L83-94、L101-123、L129-175、L180-205、L266-280；`attestation.go` L126-144、L172-203、L165-167、L209-238、L245-266、L268-313；`authenticator.go` L302-351、L355-396、L420-465；`client.go` L142-186、L187-236；`webauthn/credential.go` L23-47、L51-91、L193-210、L269-303、L345-362 | `ParseCredentialCreationResponse` 入口与请求体处理、`CredentialCreationResponse.Parse` 的 `id`/`rawId`/`type` 检查与解析入口、`AuthenticatorAttestationResponse.Parse` 与 `CredentialCreationData.Verify`；`ParseAttestationObject`、`AttestationObject.UnmarshalCBOR` 两遍解码、`AttestationObject.Verify`、`VerifyAttestation` 的 `none` 特判与处理器注册表、元数据衔接；`AuthenticatorData.Unmarshal`、`unmarshalAttestedData`、`unmarshalCredentialPublicKey` 与 `AuthenticatorData.Verify`；`CollectedClientData` 结构与 `Verify` 的挑战/来源/跨源/顶层来源/`tokenBinding` 检查；`NewCredential`、`newCredentialExtensions`、`Credential.UnmarshalJSON` 历史迁移、`Credential.Verify` 与 `toAuthenticatorAttestationResponse`（21 处节选） |
| 03 | [03-登录断言与可发现凭据注释.md](03-登录断言与可发现凭据注释.md) | `webauthn/login.go`；`webauthn/util.go`；`protocol/options.go`；`protocol/assertion.go`；`webauthn/authenticator.go`；`webauthn/credential.go`；`webauthn/types_session.go` | `login.go` L38-55、L59-79、L81-133、L135-158、L171-179、L194-225、L235-249、L276-306、L311-340、L342-379、L381-425；`util.go` L141-151、L94-106、L12-47；`protocol/options.go` L57-77；`assertion.go` L57-68、L102-158、L164-227；`authenticator.go` L45-67；`credential.go` L384-392、L412-420、L422-434、L443-465；`types_session.go` L66-80 | 登录公开入口与 `Credential.Descriptor`、`beginLogin` 配置校验/选项/挑战/来源/超时、AppID 扩展清理与会话字段、`LoginParameters` 与 `WithLogin*` 选项结构；`CredentialAssertionResponse.Parse` 与 `ParsedCredentialAssertionData.Verify`；`validateLogin` 的会话过期/挑战、允许凭据与用户所有权、`userHandle` 一致性、凭据线性查找、元数据校验与 `GetAppID`、`ParsedCredentialAssertionData.Verify`、备份资格检查、计数器与标志更新；`ValidateLogin`／`ValidatePasskeyLogin`／`ValidateDiscoverableLogin` 会话绑定；`Authenticator.UpdateCounter` 克隆告警；`CredentialFlags.Update`／`UpdateWithUVInitialization` 与 `NewCredentialFlags`；`SessionData` 持久化字段（24 处节选） |
| 04 | [04-证明格式签名策略与证书链注释.md](04-证明格式签名策略与证书链注释.md) | `protocol/signature_policy.go`；`protocol/attestation_policy.go`；`protocol/signature.go`；`protocol/utils.go`；`protocol/attestation_packed.go`；`protocol/attestation_fido_u2f.go`；`protocol/attestation_androidkey.go`；`protocol/attestation_apple.go`；`protocol/attestation_safetynet.go`；`protocol/attestation_tpm.go`；`protocol/attestation_compound.go` | `signature_policy.go` L3-52；`attestation_policy.go` L3-54；`signature.go` L12-54；`utils.go` L118-171、L200-229；`attestation_packed.go` L42-79、L84-120、L121-192、L198-240；`attestation_fido_u2f.go` L38-84、L91-168、L170-203；`attestation_androidkey.go` L41-89、L109-154、L161-216、L297-365；`attestation_apple.go` L31-92；`attestation_safetynet.go` L49-99、L101-130、L146-217；`attestation_tpm.go` L54-84、L143-179、L190-210、L212-293、L295-321、L331-358；`attestation_compound.go` L37-84、L89-137 | `SignaturePolicy` 与 ECDSA 编码/签名归一、`AttestationPolicy` 与 Android Key 授权范围、`certCheckSignature`/`keyVerifySignature`；`attStatementCertChainVerify` 的根池/中间证书/KeyUsage/`mangleNotAfter` 与 `verifyAttestationPublicKeyMatch`；packed 基本证明/自证明与叶证书属性、fido-u2f 单证书与 U2F 消息/证明类型推断；android-key 双次验签、授权列表标签防护与 challenge、Apple 匿名证书链与扩展 nonce、SafetyNet JWS 链/主机名/nonce/时间窗；TPM 版本/密钥参数/certInfo/AIK 证书/对象名比对与 compound 子语句结构/All 与 Any 策略（28 处节选） |
| 05 | [05-公钥算法CBOR扩展与元数据信任注释.md](05-公钥算法CBOR扩展与元数据信任注释.md) | `protocol/webauthncose/webauthncose.go`；`protocol/webauthncbor/webauthncbor.go`；`protocol/extensions_session.go`；`protocol/extensions_authenticator.go`；`protocol/metadata.go`；`metadata/status.go`；`metadata/metadata.go`；`protocol/related_origins.go`；`metadata/providers/cached/provider.go` | `webauthncose.go` L190-246、L248-280、L393-418、L436-462、L464-524、L526-562；`webauthncbor.go` L12-27、L31-60；`extensions_session.go` L11-55、L76-89、L91-103、L123-159、L173-192；`extensions_authenticator.go` L85-129、L163-196、L200-222；`protocol/metadata.go` L36-99、L101-164、L167-226、L254-273、L277-332；`metadata/status.go` L16-26、L46-68、L96-151；`metadata/metadata.go` L441-463；`related_origins.go` L90-133、L444-489；`metadata/providers/cached/provider.go` L65-93 | `ParsePublicKey`/`ParseFIDOPublicKey`、算法与曲线绑定、EC2/RSA/OKP 公钥校验、`SigAlgFromCOSEAlg`/`HasherFromCOSEAlg` 与验签入口；`webauthncbor` 固定 CTAP2 解码选项、`Unmarshal`/`UnmarshalFirst`；`SessionExtensions` 生成与 `IsZero`、客户端扩展输出 `Verify` 的未请求拒绝与 largeBlob 规则、认证器扩展输出解析与 `Verify` 的 credProtect/credBlob 规则；`protocol/metadata.go` 元数据校验入口与 `ValidateMetadataWithAuthenticatorData`、扩展校验字段、`metadata/status.go` 的有效期/当前状态/期望与禁止状态；`Statement.Verifier` 信任锚选项、`RelatedOrigins` 构造/归一化/去重/标签上限与缓存提供者初始化顺序（28 处节选） |

说明：

- 五篇注释共 122 处代码块节选：21 + 21 + 24 + 28 + 28。每处代码块前的“原文件 `路径` L起-止”标注与节选范围一一对应；“覆盖行范围”列按讲解顺序（非严格升序）汇总同一篇内的全部范围，个别范围因讲解顺序或避开含遗留标记的行而分段。
- 部分原文件未纳入代码块或以文字说明引用：`webauthn/doc.go`、`webauthn/registration_opt.go`、`webauthn/login_opt.go`、`webauthn/extensions_opt.go`、`webauthn/related_origins.go`、`protocol/options.go` 的其余部分、`protocol/extensions_inputs.go`、`protocol/extensions_outputs.go`、`protocol/errors.go`、`protocol/decoder.go`、`metadata/decode.go`、`metadata/const.go`、`metadata/types.go`、`metadata/providers/memory/`、缓存提供者的 `get`／`outdated`／原子替换实现，以及 `webauthn/*_gen.go` 与 `protocol/options_msgp_gen.go` 等生成代码；它们已归档但未逐段注释，主文第 15 章与来源说明“已知缺口”列明范围。
- 未归档的上游文件包括 `testing/` 3 个、`.github/` 11 个、79 个 `*_test.go`、7 个根目录工具配置文件与 8 个非测试源文件（`protocol/iso3166.go`、`protocol/mldsa.go`、`protocol/mldsa_unsupported.go`、`protocol/webauthncose/akp.go`、`akp_unsupported.go`、`cose_algorithm_identifier_mldsa.go`、`mldsa.go`、`secp256k1.go`）；正文只按调用点或注释提及，不逐行核对，需要时查阅固定提交原文。
- 为使代码块由归档原文逐行抽取且不含上游遗留标记行注释，少量节选范围避开或分段（例如 `protocol/credential.go` 避开 L207～L243 的协议步骤注释块）；代码字符未改动，需要完整上下文时请直接查阅原文对应文件。经检查五篇节选的正文内均不含可截断代码块的反引号串，外层统一使用三反引号 `go` 围栏。
- 注释 01～05 中标注的“未覆盖范围与静态观察”均来自静态源码阅读，未安装、编译、运行或实测任何上游代码，未执行、未实测；其中涉及的默认值、错误文本、分支与边界以固定提交源码为准。

## 与 `机制与源码拆解.md` 的对应

- 第 1 章（背景、问题域与固定上游）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 2 章（总体架构、核心对象与错误模型）：对应注释 01 第 1.1 节（`Config`/`New`）、注释 02 第 1.1/2.1/4.1 节（解析入口、证明对象、`NewCredential`）、注释 03 第 1.1/2.1/3.1 节（登录入口、请求结构、凭据查找）、注释 05 第 3.1 节（元数据条目与 `Protocol` 结构）。
- 第 3 章（配置校验、默认值与策略归一化）：对应注释 01 第 1.1、1.2 节。
- 第 4 章（注册起点：创建选项、挑战、用户句柄与排除列表）：对应注释 01 第 2.1、2.2、3.3 节。
- 第 5 章（注册响应解析与客户端数据校验）：对应注释 02 第 1.1、2.2、3.1 节。
- 第 6 章（认证器数据、证明对象与证明校验分派）：对应注释 02 第 2.1、2.2、2.3 节。
- 第 7 章（证明格式处理器：证书链、信任锚与各格式差异）：对应注释 04 第 1～4 节与注释 02 第 2.3 节。
- 第 8 章（凭据记录构造、复验与筛选策略）：对应注释 02 第 4.1、4.2 节与注释 01 第 3.1、3.2 节。
- 第 9 章（登录起点：允许凭据、可发现登录与会话记录）：对应注释 03 第 1.1～1.3 节。
- 第 10 章（断言校验主流程与会话绑定）：对应注释 03 第 2.1、2.2、3.1～3.3 节。
- 第 11 章（断言响应验签、计数器与凭据标志更新）：对应注释 03 第 4.1～4.3 节与注释 04 第 1.1、1.3、1.4 节。
- 第 12 章（扩展结果记录、筛选与注册期断言）：对应注释 05 第 2.1、2.2 节与注释 02 第 4.1 节。
- 第 13 章（元数据信任：条目查询、状态报告与信任锚）：对应注释 05 第 3.1～3.3 节与注释 02 第 2.3 节。
- 第 14 章（公钥算法、CBOR 边界与持久化）：对应注释 05 第 1.1～1.3 节与注释 03 第 4.3 节。
- 第 15 章（Related Origins、缓存提供者与证据边界）：对应注释 05 第 4.1、4.2 节、各篇末尾“未覆盖范围与静态观察”、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 90 个内容文件，路径形如 `WebAuthn-v0.18.2/CHANGELOG.md`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身；其自身 9,816 字节、90 行，SHA-256 为 `f97a4db92c1f640e14e8e6c9a7073a75526267bd3237f88e5b840ff6a182f604`。
2. 需要与上游仓库比对时，使用标签 `v0.18.2`（附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e`）指向的提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec` 核对 `go-webauthn/webauthn`，按文中相对路径与行号定位；`上游原文/WebAuthn-v0.18.2/<路径>` 应与该提交同路径文件逐字节一致（本专题归档文件为 Git 工作树原始字节，实际为 LF 行尾）。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、配置校验结果、注册/登录仪式、证明与证书链校验、元数据网络请求、状态报告判定、扩展校验、计数器与标志更新、Related Origins 响应与检测查询均未在运行环境验证；各篇末尾的“未覆盖范围与静态观察”、主文第 15 章、检测映射第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-注册起点与创建选项注释.md](01-注册起点与创建选项注释.md)
- [02-注册响应解析与凭据构造注释.md](02-注册响应解析与凭据构造注释.md)
- [03-登录断言与可发现凭据注释.md](03-登录断言与可发现凭据注释.md)
- [04-证明格式签名策略与证书链注释.md](04-证明格式签名策略与证书链注释.md)
- [05-公钥算法CBOR扩展与元数据信任注释.md](05-公钥算法CBOR扩展与元数据信任注释.md)

<!-- kb-navigation:end -->
