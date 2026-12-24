# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读固定提交源码所得；未安装、编译或运行 Cosign、任何子命令、密钥服务、Fulcio/Rekor/CT/TSA/OIDC/TUF 服务或检测步骤。代码块为上游原文行节选（构建脚本从归档原文按行抽取，仅去掉行尾回车符），未改动代码字符；中文说明写在代码块后的条目里。行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。五篇合计 139 处节选。

固定上游：

- `sigstore/cosign`，标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`，含 SSH 签名），提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，许可 Apache License 2.0（根目录 `LICENSE` 与 `COPYRIGHT.txt`），取得日期 2026-12-21。

原文位于 [`../上游原文/`](../上游原文/README.md)，文件清单、分组体量与 SHA-256 见 [`../上游原文/README.md`](../上游原文/README.md) 与 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)；机制主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)，检测映射见 [`../检测映射.md`](../检测映射.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围（代码块节选） | 主题 |
| ---: | --- | --- | --- | --- |
| 1 | [01-签名规范载荷注记与Bundle结构注释.md](01-签名规范载荷注记与Bundle结构注释.md) | `specs/SIGNATURE_SPEC.md`<br>`specs/BUNDLE_SPEC.md`<br>`pkg/types/media.go`<br>`pkg/types/predicate.go`<br>`pkg/signature/annotations.go`<br>`pkg/cosign/attestation/attestation.go`<br>`pkg/oci/static/signature.go`<br>`pkg/oci/static/options.go`<br>`pkg/oci/internal/signature/layer.go`<br>`pkg/cosign/bundle/rekor.go`<br>`pkg/cosign/bundle/constants.go` | L18-32、L153-169、L173-186、L215-252、L260-269、L296-303、L320-328<br>L52-78、L81-93、L95-103、L133-145、L243-256<br>L24-33<br>L18-20<br>L24-39<br>L37-68、L70-98、L164-196<br>L31-37、L127-135、L187-197<br>L40-72<br>L33-39、L60-81、L92-99<br>L17-29<br>L17-17 | 签名规范、Simple Signing/DSSE 载荷、类型与注记、Bundle 规范、OCI 静态签名层与 Rekor/TSA 结构 |
| 2 | [02-签名与证明主流程CLI注释.md](02-签名与证明主流程CLI注释.md) | `cmd/cosign/cli/sign/sign.go`<br>`cmd/cosign/cli/sign/sign_blob.go`<br>`cmd/cosign/cli/sign/privacy/privacy.go`<br>`cmd/cosign/cli/signcommon/common.go`<br>`cmd/cosign/cli/attest/attest.go`<br>`cmd/cosign/cli/options/sign.go` | L68-100、L111-127、L158-180、L191-232、L235-258、L260-311、L316-352、L415-456<br>L65-108、L118-159、L161-206<br>L19-33<br>L80-117、L120-148、L152-178、L227-245、L281-321、L323-358、L360-391、L430-459、L497-533、L580-621、L683-739<br>L61-78、L90-135、L137-169、L197-254<br>L161-174 | sign/sign-blob/attest 主流程、密钥与证书加载、signing config、隐私与选项、CLI 入口与选项 |
| 3 | [03-密钥管理Keyless-OIDC与信任根注释.md](03-密钥管理Keyless-OIDC与信任根注释.md) | `pkg/cosign/keys.go`<br>`pkg/signature/keys.go`<br>`internal/auth/auth.go`<br>`pkg/cosign/bundle/sign.go`<br>`pkg/cosign/certextensions.go`<br>`internal/pkg/cosign/fulcio/fulcioroots/fulcioroots.go`<br>`pkg/cosign/tuf.go`<br>`cmd/cosign/cli/initialize/init.go`<br>`pkg/providers/interface.go`<br>`pkg/providers/github/github.go`<br>`pkg/cosign/kubernetes/secret.go`<br>`pkg/cosign/pivkey/pivkey.go`<br>`pkg/cosign/pkcs11key/pkcs11key.go`<br>`cmd/cosign/cli/signingconfig/signingconfig.go`<br>`cmd/cosign/cli/options/oidc.go`<br>`cmd/cosign/cli/options/fulcio.go`<br>`pkg/cosign/env/env.go`<br>`cmd/cosign/cli/options/trustedroot.go` | L42-64、L95-129、L199-240、L280-312<br>L43-76、L109-175、L181-233<br>L56-77、L80-102、L105-143、L147-155<br>L41-94、L96-152、L175-202<br>L26-56<br>L66-103<br>L75-138<br>L47-115<br>L45-106<br>L52-116<br>L99-129<br>L234-260<br>L69-79<br>L126-186<br>L27-53<br>L22-30<br>L45-82<br>L22-48 | 密钥文件与 KMS 引用、OIDC token 与 flow、SignData、证书扩展与 Fulcio 根、TUF、providers、Kubernetes/PIV/PKCS#11、选项与环境变量 |
| 4 | [04-Rekor透明日志证书链CT与验证核心注释.md](04-Rekor透明日志证书链CT与验证核心注释.md) | `pkg/cosign/tlog.go`<br>`pkg/cosign/ctlog.go`<br>`pkg/cosign/verify_sct.go`<br>`pkg/cosign/fulcioverifier/ctutil/ctutil.go`<br>`pkg/cosign/verify_bundle.go`<br>`pkg/cosign/verifiers.go`<br>`cmd/cosign/cli/options/verify.go`<br>`cmd/cosign/cli/options/certificate.go`<br>`pkg/cosign/verify.go` | L83-102、L137-170、L204-248、L250-282、L284-317、L321-400<br>L30-68<br>L36-55、L73-140、L143-156<br>L161-195、L199-214<br>L58-80<br>L33-56、L59-97<br>L28-48、L113-147<br>L25-41、L125-133<br>L251-335、L415-506、L510-575、L640-678、L872-975、L977-1028、L1292-1323、L1337-1423、L1726-1742 | Rekor 日志/UUID/叶子哈希/SET/包含证明、CT 与 SCT、证书链与 TrustedCert、legacy 验证核心、RFC3161 与 bundle 验证 |
| 5 | [05-OCI附着策略与验证流程注释.md](05-OCI附着策略与验证流程注释.md) | `pkg/oci/remote/signatures.go`<br>`pkg/oci/remote/remote.go`<br>`pkg/oci/remote/write.go`<br>`pkg/oci/remote/referrers.go`<br>`pkg/oci/mutate/signature.go`<br>`cmd/cosign/cli/attach/sig.go`<br>`cmd/cosign/cli/bundle/create_from_container.go`<br>`pkg/cosign/fetch.go`<br>`pkg/policy/attestation.go`<br>`pkg/cosign/cue/cue.go`<br>`pkg/cosign/rego/rego.go`<br>`internal/pkg/cosign/payload/size/size.go`<br>`cmd/cosign/cli/verify/verify.go`<br>`cmd/cosign/cli/verify/verify_attestation.go`<br>`cmd/cosign/cli/verify/verify_blob.go`<br>`cmd/cosign/cli/verify/verify_bundle.go`<br>`cmd/cosign/cli/verify/common.go`<br>`pkg/cosign/verify.go` | L37-56、L58-73、L75-126<br>L117-138、L191-217<br>L100-166、L217-272、L295-310、L314-390、L404-421<br>L24-41<br>L143-219<br>L37-77、L149-177<br>L126-178<br>L84-138<br>L58-101<br>L24-45<br>L28-78<br>L22-45<br>L250-282、L291-347<br>L230-278<br>L122-169<br>L54-129<br>L46-70<br>L1811-1846、L2029-2070 | OCI tag/referrers 读写、layout 与 mutate、attach、bundle 转换、fetch、CUE/Rego 策略、verify CLI 分发与新 bundle 分支 |

说明：

- 每篇注释的“覆盖行范围”列出该篇实际用代码块节选并解释的原文行段，可能不连续；正文中以文字引用的其它行号（例如 `pkg/cosign/verify.go` 的 `VerifyImageSignatures` L693-746、`VerifyImageAttestations` L1137-1167、`VerifyNewBundle` L25-43、`verifyImageSignaturesExperimentalOCI` L1755-1809、`GetLocalBundles` L1883-1944、`pkg/cosign/fetch.go` 的 `FetchAttestations` L148-210、`pkg/oci/layout/write.go` L59-80、`pkg/oci/remote/options.go` L142-164、`cmd/cosign/cli/options/registry.go` L103-116 与 `pkg/cosign/verify_bundle.go` L25-43 等）未单独形成代码块，均在主文或注释中以范围说明标注；未逐行核对或未归档的部分在来源说明“已知缺口”列出。
- 上游源码中含遗留标记注释的行未被节选或分段避开（如 `cmd/cosign/cli/options/sign.go` L28-29、`cmd/cosign/cli/options/fulcio.go` L36、`cmd/cosign/cli/sign/sign.go` L391、`cmd/cosign/cli/signcommon/common.go` L496、`cmd/cosign/cli/verify/verify.go` L219、`cmd/cosign/cli/verify/verify_attestation.go` L192/L280、`pkg/cosign/verify_bundle.go` L28、`pkg/cosign/verify.go` L855/L1536/L1785/L1788/L1847/L2071、`pkg/oci/remote/options.go` L55、`pkg/oci/remote/write.go` L43-44/L276、`pkg/oci/remote/remote.go` L273-274/L277、`pkg/oci/layout/write.go` L81、`pkg/providers/google/google.go` L42、根 `README.md` L745 等）。代码字符未改动，需要完整上下文时请直接查阅原文并以固定提交为准。
- 注释 01～05 中标注的“未覆盖范围”与静态观察（例如规范文本与示例在证书/链注解键上的不一致、bundle 空 config 的媒体类型差异、`verify` 新格式走 attestation 路径并 `transformOutput` 转回、`GetBundles` 对无效 referrer 静默跳过、`TrustedCert` 使用 `NotBefore` 不检查时间、`attached.Payload` 未用 `readCapped`、`initialize` 的破坏性缓存重置、`sign_blob` 旧 Ed25519 兼容、`attach` 的 `RawSignature` 分支不可达、`create_from_container` 只取首签等）均来自静态源码阅读，未运行验证。

## 与 `机制与源码拆解.md` 的对应

- 第 1、2 章（研究对象、归档边界、v3 双轨架构与数据流）：对应各篇开头的固定上游声明、[`../上游原文/README.md`](../上游原文/README.md) 的文件清单与来源说明的已知缺口。
- 第 3 章（签名载荷、Simple Signing 规范、类型与注记）：对应注释 01 第 1～3 节。
- 第 4 章（普通签名与 blob 签名）：对应注释 02 第 1～4 节与注释 01 第 3、4 节。
- 第 5 章（容器镜像签名、attestation 与 OCI 附着）：对应注释 01 第 2、4 节与注释 05 第 1～3 节。
- 第 6 章（密钥管理：文件、KMS、Kubernetes Secret、PIV/PKCS#11）：对应注释 03 第 1、6 节与注释 02 第 3 节。
- 第 7 章（Keyless 与 OIDC 身份、providers、签名配置）：对应注释 03 第 2、5、6、7 节与注释 02 第 3 节。
- 第 8 章（Fulcio 证书、X.509 扩展、证书链）：对应注释 03 第 3、4、7 节与注释 01 第 1、3 节。
- 第 9 章（Rekor 透明日志、条目、SET、包含证明、v1/v2）：对应注释 04 第 1、4、5 节与注释 03 第 3 节。
- 第 10 章（CT 日志、SCT、证书链、`TrustedCert`、RFC3161）：对应注释 04 第 2、5 节。
- 第 11 章（legacy 验证核心与 claim 校验）：对应注释 04 第 3～5 节与注释 05 第 4 节。
- 第 12 章（sigstore-go 新 bundle 路径与 CLI 分发）：对应注释 04 第 3 节、注释 05 第 1、4 节与注释 02 第 4 节。
- 第 13 章（策略评估、TUF/trusted root、工程接口与检测运营）：对应注释 03 第 4、7 节、注释 05 第 3 节与 [`../检测映射.md`](../检测映射.md)。
- 第 14 章（证据边界、未验证与归档缺口）：对应各篇末尾“未覆盖范围”、[`../检测映射.md`](../检测映射.md) 第 7 节与来源说明的已知缺口。

## 复验方法

1. 在 `上游原文/` 目录核对 [`../上游原文/SHA256SUMS.txt`](../上游原文/SHA256SUMS.txt)：清单列出 90 个内容文件，路径形如 `Cosign-v3.1.7/pkg/cosign/verify.go`，两空格分隔、UTF-8 无 BOM、LF；可用 `sha256sum -c SHA256SUMS.txt`（按 `上游原文/` 目录解析）或 Python `hashlib.sha256` 逐项比对。`SHA256SUMS.txt` 不含 `上游原文/README.md` 与自身；其自身 9,730 字节，SHA-256 为 `4f73072c3bb2d9062dbbb83846b37f277fb5beee6fe5d7532eaa25349b5c1ccd`。
2. 需要与上游仓库比对时，使用固定提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`（标签 `v3.1.7`）核对 `sigstore/cosign`，按文中相对路径与行号定位；`上游原文/Cosign-v3.1.7/<路径>` 应与该提交同路径文件逐字节一致（本专题归档文件为 Git 工作树原始字节，实际为 CRLF 行尾；代码块展示时由构建脚本去掉行尾回车符，代码字符未变）。
3. 抽查各篇代码块：每个代码块前的“原文件 + L起止”应与节选首尾行一致；若发现行号或字符不符，以固定提交原文为准并在专题修订中更正。
4. 所有运行时行为、签名/验证/密钥/OIDC/Fulcio/Rekor/CT/TSA/TUF/OCI/策略流程与检测查询均未在运行环境验证；各篇末尾的“未覆盖范围与静态观察”、主文第 13、14 章、检测映射第 7 节及来源说明的已知缺口共同构成当前证据边界。

<!-- kb-navigation:start -->

- [01-签名规范载荷注记与Bundle结构注释.md](01-签名规范载荷注记与Bundle结构注释.md)
- [02-签名与证明主流程CLI注释.md](02-签名与证明主流程CLI注释.md)
- [03-密钥管理Keyless-OIDC与信任根注释.md](03-密钥管理Keyless-OIDC与信任根注释.md)
- [04-Rekor透明日志证书链CT与验证核心注释.md](04-Rekor透明日志证书链CT与验证核心注释.md)
- [05-OCI附着策略与验证流程注释.md](05-OCI附着策略与验证流程注释.md)

<!-- kb-navigation:end -->
