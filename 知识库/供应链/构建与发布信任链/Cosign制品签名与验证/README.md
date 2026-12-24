# Cosign 制品签名与验证：v3.1.7 的签名载荷、密钥与 Keyless 身份、Fulcio 证书、Rekor/CT/TSA 透明性与 sigstore bundle 验证链路

本专题以开源制品签名工具 Cosign 的固定版本 **v3.1.7** 为样本，拆解“制品摘要 → 签名载荷 → 密钥或 Fulcio 短期证书 → Rekor 透明日志 / RFC3161 时间戳 / CT 日志 → OCI 注记或 sigstore bundle → 验证策略”的完整机制：Simple Signing 与 DSSE/in-toto attestation 载荷如何构造，`cosign sign`、`sign-blob`、`attest` 如何把签名写入传统 tag 附着的 OCI 镜像或 OCI 1.1 referrers，签名配置（signing config）与 TUF 信任根如何被加载，keyless 流程如何经本地 OIDC provider 获取 ID token 并向 Fulcio 申请证书，证书扩展如何约束 GitHub Actions 身份，Rekor 透明日志条目如何计算 UUID/叶子哈希并离线验证 SET 与包含证明，CT log/SCT、证书链、`TrustedCert` 与 RFC3161 时间戳如何参与验证，legacy 验证路径与 sigstore-go 新 bundle 路径如何并存，CUE/Rego 策略如何检查 attestation 谓词，以及 fetch、OCI 读写、本地 layout、bundle 转换中的大小上限、并发与错误处理。全部内容固定到 `sigstore/cosign` 标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`，提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，许可 Apache License 2.0），代码、随仓库规范文档与许可文件均取自同一提交。所有行号均指上述固定提交原文件的行号；上游原文、中文逐段注释与本库补写正文分开保存。未安装、编译或运行 Cosign、任何子命令、签名/验证流程、密钥服务、TUF/Fulcio/Rekor/CT/TSA 服务、检测规则或隔离验证。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（14 章）：研究对象与归档边界、v3 双轨架构与数据流、签名载荷与注记、普通签名与 blob 签名、镜像签名与 OCI 附着、密钥管理、Keyless/OIDC 与签名配置、Fulcio 证书与扩展、Rekor 透明日志、CT/SCT/证书链/RFC3161、legacy 验证核心、sigstore-go 新 bundle 路径、策略与信任根/工程接口、静态观察差异与证据边界 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文件与覆盖行范围对照、与主文章节对应、复验方法 |
| [拆解注释/01-签名规范载荷注记与Bundle结构注释.md](拆解注释/01-签名规范载荷注记与Bundle结构注释.md) | `specs/SIGNATURE_SPEC.md`、`BUNDLE_SPEC.md`、`ATTESTATION_SPEC.md`、`pkg/types/*`、`pkg/signature/annotations.go`、`pkg/cosign/attestation/attestation.go`、`pkg/oci/static/*`、`pkg/oci/internal/signature/layer.go`、`pkg/cosign/bundle/{rekor,constants}.go`：签名规范、注解键、bundle 布局、DSSE 与 in-toto 语句、OCI layer 注记读取 |
| [拆解注释/02-签名与证明主流程CLI注释.md](拆解注释/02-签名与证明主流程CLI注释.md) | `cmd/cosign/cli/sign/sign.go`、`sign_blob.go`、`privacy/privacy.go`、`cmd/cosign/cli/signcommon/common.go`、`cmd/cosign/cli/attest/attest.go`、`cmd/cosign/cli/options/sign.go`：签名/attest 主流程、bundle 输出、隐私确认、密钥与签名配置装载、Tlog 开关、新格式与旧格式分支 |
| [拆解注释/03-密钥管理Keyless-OIDC与信任根注释.md](拆解注释/03-密钥管理Keyless-OIDC与信任根注释.md) | `pkg/cosign/keys.go`、`pkg/signature/keys.go`、`internal/auth/auth.go`、`pkg/cosign/bundle/sign.go`、`certextensions.go`、`fulcioroots.go`、`tuf.go`、`cmd/cosign/cli/initialize/init.go`、`pkg/providers/*`、`env/env.go`、`options/{fulcio,oidc,trustedroot}.go`、`signingconfig.go`、`kubernetes/secret.go`、`pivkey.go`、`pkcs11key.go`：密钥加载、OIDC token、Fulcio 证书请求、TUF 信任根、第三方 provider、密钥引用与硬件密钥 |
| [拆解注释/04-Rekor透明日志证书链CT与验证核心注释.md](拆解注释/04-Rekor透明日志证书链CT与验证核心注释.md) | `pkg/cosign/{tlog,ctlog,verify_sct,verify,verify_bundle,verifiers}.go`、`fulcioverifier/ctutil/ctutil.go`、`cmd/cosign/cli/options/{verify,certificate}.go`：Rekor 条目与离线 SET/包含证明、CT 日志与 SCT、证书链与身份匹配、阈值解析、legacy 验证核心 |
| [拆解注释/05-OCI附着策略与验证流程注释.md](拆解注释/05-OCI附着策略与验证流程注释.md) | `pkg/oci/remote/{signatures,write,remote,referrers}.go`、`pkg/oci/mutate/signature.go`、`cmd/cosign/cli/attach/sig.go`、`bundle/create_from_container.go`、`verify/*`、`pkg/policy/attestation.go`、`pkg/cosign/{cue,rego,fetch}.go`、`pkg/cosign/verify.go`、`internal/pkg/cosign/payload/size/size.go`：OCI 层读取与写入、referrers、attach、bundle 转换、fetch 限制、attestation 谓词与 CUE/Rego 策略、CLI 验证流程与新 bundle 读取 |
| [检测映射.md](检测映射.md) | Cosign 签名/验证运行的观测面（CLI 与文件、OCI 制品与 registry、Fulcio/Rekor/CT/TSA 服务、OIDC 身份、本地信任根与密钥、CI 环境）、字段判据、9 条行为链 C1～C9、查询与验证方向草稿、盲区与证据边界（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本、许可、选取与排除范围、分组体量、90 个文件清单、校验方式与限制 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个上游内容文件的 SHA-256 清单（路径前缀 `Cosign-v3.1.7/`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/Cosign制品签名与验证.md) | 已归档来源与选取原则、仅登记未复制来源、取得方式与校验、未执行声明、已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1、2 章，确认固定版本、许可（Apache License 2.0，根目录 `LICENSE` 与 `COPYRIGHT.txt` 已归档）、90 个文件的分组边界与主线：`CLI(sign/sign-blob/attest/attach) → 载荷构造 → SignData（密钥或 Fulcio）→ Rekor/TSA/bundle → OCI 写入或本地输出`，以及 v3 的“legacy 注记/tag 路径”和“sigstore bundle / OCI 1.1 路径”双轨模型。
2. 读第 3 章并对照 [拆解注释/01-签名规范载荷注记与Bundle结构注释.md](拆解注释/01-签名规范载荷注记与Bundle结构注释.md)，核对 `specs/SIGNATURE_SPEC.md` 的 payload/注解/两跳签名、`BUNDLE_SPEC.md` 的 referrers 与 fallback index、`ATTESTATION_SPEC.md` 的 DSSE 与 subject 校验、`pkg/types/*` 常量、`attestation.go` 的 legacy/protojson 双分支、`static` 与 `internal/signature` 的 layer 注记读取，以及规范文本与示例在证书/链注解键上的静态差异。
3. 读第 4、5 章并对照 [拆解注释/02-签名与证明主流程CLI注释.md](拆解注释/02-签名与证明主流程CLI注释.md) 与注释 05 的 OCI 部分，核对 `signDigestBundle` 的 in-toto 签名语句、`signDigest` 的密钥/token/TSA/Fulcio 分支与 0600 文件输出、`sign_blob` 的 tlog 绕过与旧 Ed25519 兼容、`attest` 的 DSSE 语句与 replace 选项、`signcommon` 的 `ShouldUploadToTlog`/隐私确认/阈值/签名配置加载、OCI 写入和 referrers 布局、`COSIGN_REPOSITORY` 覆盖与本地 layout。
4. 读第 6～8 章并对照 [拆解注释/03-密钥管理Keyless-OIDC与信任根注释.md](拆解注释/03-密钥管理Keyless-OIDC与信任根注释.md) 与注释 04 的前半部分，核对 `keys.go` 的 PEM/PKCS#8 与默认 Ed25519ph 选项、`signature/keys.go` 的 `kms://`/`pkcs11://`/`k8s://`/`gitlab://` 引用、`internal/auth` 的 token/device/normal/client_credentials 流程、providers 优先级与 GitHub/Google/SPIFFE/Buildkite/filesystem/envvar 探测、`bundle/sign.go` 的 `SignData` 证书与公钥分支、`certextensions.go` 的 GitHub OIDC 扩展、`fulcioroots.go` 的 root/intermediate 划分、TUF 缓存与 `initialize` 的缓存重建、PKCS#11/PIV/Kubernetes Secret 与签名配置字段。
5. 读第 9～10 章并对照 [拆解注释/04-Rekor透明日志证书链CT与验证核心注释.md](拆解注释/04-Rekor透明日志证书链CT与验证核心注释.md)，核对 Rekor 公钥来源与 `tlog.pub`、条目类型与 proposed entry、UUID/叶子哈希计算、`VerifyTLogEntryOffline` 的包含证明/SET/过期密钥路径、CT 公钥与 SCT 嵌入/分离验证、`ValidateAndUnpackCertWithIntermediates` 的证书与扩展策略、`CheckCertificatePolicy` 的身份匹配、`TrustedCert` 的 `NotBefore` 时间处理，以及 `options/verify.go` 的 `--rekor-threshold`/`--timestamp-threshold` 解析。
6. 读第 11～13 章并对照 [拆解注释/04-Rekor透明日志证书链CT与验证核心注释.md](拆解注释/04-Rekor透明日志证书链CT与验证核心注释.md) 与 [拆解注释/05-OCI附着策略与验证流程注释.md](拆解注释/05-OCI附着策略与验证流程注释.md)，核对 `CheckOpts` 与 `verificationOptions` 的互斥/阈值/时间戳选择、`verifyInternal` 的执行顺序与错误语义、`VerifyBundle` 的 SET 校验、`VerifyNewBundle` 与 `rekorV2Bundle` 的 Rekor v2 判定、`GetBundles`/`GetLocalBundles`/`verifyImageAttestationsSigstoreBundle` 的 bundle 发现与校验、`verify`/`verify-attestation`/`verify-blob` 的 CLI 分派、`transformOutput` 对签名型 in-toto 语句的转回、`policy/attestation.go` 与 CUE/Rego 校验、`fetch` 的 100 条上限与 payload 128MiB 默认上限。
7. 读第 14 章与 [检测映射.md](检测映射.md)，把 CLI/文件痕迹、OCI 读写与 registry 请求、Fulcio/Rekor/CT/TSA 网络交互、OIDC token 来源与本地信任根、策略评估与 bundle 转换对应到 9 条行为链；需要复核原文时查 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 证据状态

- **静态阅读与源码分析**：上游源码、随仓库规范/命令文档与许可文件按固定版本取得并保留原始字节，90 个文件、699,681 字节、19,005 行，SHA-256 清单已逐项复算（90/90 一致）。所有对象、分支、默认值、阈值与行号描述来自静态阅读；五篇注释的代码块由构建脚本从归档原文按行抽取（共 139 处节选），未改动代码字符（仅去掉行尾回车符以保持 Markdown 为 LF；归档原文为 CRLF）。`上游原文/SHA256SUMS.txt` 共 9,730 字节，SHA-256 为 `4f73072c3bb2d9062dbbb83846b37f277fb5beee6fe5d7532eaa25349b5c1ccd`。
- **未执行**：未安装、编译或启动 Cosign、任何子命令、Go 模块、测试或扫描器；未运行 `cosign sign`/`sign-blob`/`attest`/`attach`/`verify`/`verify-attestation`/`verify-blob`/`initialize`/`signingconfig`/`bundle` 等任何 CLI 选项；未生成或使用任何密钥、Fulcio 证书、OIDC token、签名配置、TUF 缓存、Rekor 条目、SCT、RFC3161 时间戳或 sigstore bundle；未访问任何 registry、Fulcio、Rekor、CT log、TSA、OIDC 或 TUF 服务；未部署或执行检测映射中的任何 Sigma/YARA/Suricata 规则、查询或隔离验证步骤。
- **未实测**：真实密钥/KMS/PKCS#11/PIV 硬件签名、keyless OIDC 在 GitHub Actions/Google/SPIFFE/Buildkite 等环境的 token 获取、Fulcio 证书签发与 GitHub 扩展匹配、Rekor v1/v2 搜索与包含证明、CT 日志 SCT 校验、RFC3161 时间戳验证、`verify` 新格式自动探测与 `GetBundles` 的 registry 行为、本地 OCI layout 扫描、CUE/Rego 策略求值、bundle 转换与文件权限（0600）等均未在运行环境验证。文中标注“方向”“草稿”“示意”的查询与验证设计不是已发布规则或已验证结论。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [sigstore/cosign](https://github.com/sigstore/cosign) | 标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`），提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687` | Apache License 2.0（根目录 `LICENSE` 与 `COPYRIGHT.txt` 随附） | [上游原文（90 个文件）](上游原文/Cosign-v3.1.7/LICENSE) |
| 本库补写的机制文、五篇注释、索引、检测映射与说明 | 本项目 | MIT | 本目录各 Markdown 文件与来源说明 |

上游版权头与 `LICENSE`、`COPYRIGHT.txt` 保留原样。取得日期为 2026-12-21。引用或再分发本专题原文/派生内容前请阅读根目录 `LICENSE`；本专题不构成法律意见。

## 相邻目录

- 上级：[供应链](../../README.md)、[构建与发布信任链](../README.md)
- 同板块：[仓库事件与工作流身份](../仓库事件与工作流身份/README.md)
- 来源登记：[Cosign 制品签名与验证](../../../参考资料/来源说明/红队与对抗/Cosign制品签名与验证.md)

## 出处

- 上游仓库：<https://github.com/sigstore/cosign>，标签 `v3.1.7`，提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，取得日期 2026-12-21，许可 Apache License 2.0。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
