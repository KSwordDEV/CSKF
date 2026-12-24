# 上游原文：sigstore/cosign v3.1.7

本目录保存本专题引用的 Cosign 上游原文、规范文档、命令文档与许可文件，供静态复核使用。所有文件取自 `sigstore/cosign` 标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`，提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`），许可为 Apache License 2.0（根目录 `LICENSE` 与 `COPYRIGHT.txt`，详见下文），取得日期 2026-12-21。未安装、编译或运行 Cosign、任何子命令、密钥服务、Fulcio/Rekor/CT/TSA/OIDC/TUF 服务或检测步骤；本目录仅作原文归档与校验。

## 固定版本与取得方式

- 仓库：<https://github.com/sigstore/cosign>，标签 `v3.1.7`（附注标签对象 `f45ba0e796bc66c5674e7195a099ec9cde2dae3a`，含 SSH 签名），提交 `b885999ed48e497e2d8992e9bb89a3b69eedf687`，提交信息 `Update sigstore-go to v1.4.2 for ECDSA P-384 support (#5323)`，作者 Zach Steindler，提交日期 `2026-12-17T09:05:43-05:00`，取得日期 2026-12-21。
- 取得方式：经本地代理浅克隆固定标签（`--depth 1 --branch v3.1.7`，仅检出固定提交工作树；`git ls-remote --tags --refs` 见 88 个标签，`v3.1.7` 为最后一个稳定标签），从工作树逐文件原样复制，未修改原始字节，未使用标签压缩包；未检出历史与其它分支。GitHub API 经当前代理返回 403，未采用 API 元数据；标签/提交信息取自本地 git 对象。
- 行尾说明：归档文件保留 Git 工作树原始字节。若检出环境启用 `core.autocrlf`，文本文件行尾为 CRLF（本归档实际为 CRLF）；本专题 Markdown 中展示的代码块在抽取时去掉行尾回车符以保持 LF，代码字符未改动。`SHA256SUMS.txt` 按归档文件原始字节计算。

## 许可提示

- 根目录 `LICENSE` 为 Apache License 2.0（11,558 字节、201 行），`COPYRIGHT.txt`（577 字节）与各源文件头部版权声明保留原样。Apache License 2.0 要求再分发时保留版权、许可与（如有）NOTICE 等声明，并说明修改。本专题只做原文归档与中文注释/机制分析，不重新分发修改后的 Cosign 源码；如需再分发本目录文件或注释中的派生内容，应先阅读 `LICENSE` 全文并按许可履行义务。本专题不提供法律意见。

## 选取与排除范围

- 选取：根目录 `LICENSE`、`README.md`、`go.mod`、`COPYRIGHT.txt`、`VERSIONING.md`；`specs/` 规范 6 篇（`SIGNATURE_SPEC.md`、`BUNDLE_SPEC.md`、`ATTESTATION_SPEC.md`、`COSIGN_PREDICATE_SPEC.md`、`COSIGN_VULN_ATTESTATION_SPEC.md`、`SBOM_SPEC.md`）；`doc/` 命令文档 6 篇（`cosign_sign.md`、`cosign_verify.md`、`cosign_verify-attestation.md`、`cosign_sign-blob.md`、`cosign_verify-blob.md`、`cosign_attest.md`）；`pkg/types/{payload,media,predicate}.go`、`pkg/signature/{annotations,keys}.go`、`pkg/cosign/attestation/attestation.go`；`cmd/cosign/cli/` 下签名、证明、验证、初始化、签名配置、attach、bundle 转换等 14 个源文件与 `options/` 7 个选项文件；`pkg/cosign/` 的 keys、verify、verify_bundle、verifiers、tlog、ctlog、verify_sct、fulcioverifier/ctutil、certextensions、fetch、tuf、tsa、env、bundle 4 个、kubernetes/secret、pivkey、pkcs11key、cue、rego 与 `pkg/policy/attestation.go`；`pkg/oci/` 的 remote 5 个、static 2 个、internal/signature 1 个、mutate 3 个、layout 1 个；`internal/auth/auth.go`、`internal/pkg/cosign/fulcio/fulcioroots/fulcioroots.go`、`internal/pkg/cosign/payload/size/size.go` 与 `pkg/providers/` 接口、汇总及 6 个内置 provider。
- 排除（未归档）：`internal/pkg/cosign/sign.go`、`internal/key/svkeypair.go` 等其余 internal 包；`cmd/cosign/cli/` 中未列出的命令与选项（如 clean、copy、download、manifest、save、tree、upload 等）；`pkg/oci/` 除 12 个已列文件外的实现；`pkg/cosign/` 未列出的文件与辅助包（含 `pkg/cosign/remote`、`obsolete` 等）；`pkg/blob`、`internal/ui`、测试与 `testdata/`、示例、构建/依赖/CI 配置、CHANGELOG、其余文档与第三方子模块；不保存任何密钥、证书、bundle、OCI 镜像、签名配置、TUF 缓存或二进制文件。
- 单个文件均小于 5 MB；最大文件为 `Cosign-v3.1.7/pkg/cosign/verify.go`（75,626 字节、2,185 行）。归档合计 90 个文件、699,681 字节、19,005 行。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录 | 5 | 73,552 | 1,517 |
| specs 规范 | 6 | 59,991 | 1,409 |
| doc 命令文档 | 6 | 43,874 | 593 |
| pkg/types、signature 与 attestation | 6 | 27,792 | 898 |
| cmd/cosign CLI | 21 | 197,255 | 5,422 |
| pkg/cosign 与策略 | 23 | 194,045 | 5,773 |
| pkg/oci | 12 | 75,264 | 2,484 |
| internal 与 OIDC providers | 11 | 27,908 | 909 |
| **合计** | 90 | 699,681 | 19,005 |

## 校验文件

- [`SHA256SUMS.txt`](SHA256SUMS.txt)：90 行，9,730 字节，SHA-256 为 `4f73072c3bb2d9062dbbb83846b37f277fb5beee6fe5d7532eaa25349b5c1ccd`。路径相对本目录（形如 `Cosign-v3.1.7/pkg/cosign/verify.go`），两空格分隔，UTF-8 无 BOM、LF，不含 `README.md` 与自身。
- 复验：在本目录（`上游原文/`）执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取每行 `hash  path` 并计算 `hashlib.sha256(open(path,'rb').read()).hexdigest()` 比对。生成后已逐项复算，90/90 一致。

## 文件清单

| 序号 | 路径（相对 `上游原文/`） | 字节数 | 行数 | SHA-256（前 16 位） |
| ---: | --- | ---: | ---: | --- |
| 1 | `Cosign-v3.1.7/LICENSE` | 11,558 | 201 | `1eb85fc97224598d` |
| 2 | `Cosign-v3.1.7/README.md` | 35,268 | 796 | `c1c81b2e8ddbad4a` |
| 3 | `Cosign-v3.1.7/go.mod` | 16,366 | 303 | `4c207ca19e2c2a40` |
| 4 | `Cosign-v3.1.7/COPYRIGHT.txt` | 577 | 14 | `a51d0614dcd86267` |
| 5 | `Cosign-v3.1.7/VERSIONING.md` | 9,783 | 203 | `a56cca4525f1de27` |
| 6 | `Cosign-v3.1.7/specs/SIGNATURE_SPEC.md` | 21,150 | 410 | `6ad9eb2dde55534d` |
| 7 | `Cosign-v3.1.7/specs/BUNDLE_SPEC.md` | 11,568 | 336 | `072764c0695cccc8` |
| 8 | `Cosign-v3.1.7/specs/ATTESTATION_SPEC.md` | 2,620 | 54 | `125a6d59f5553b5d` |
| 9 | `Cosign-v3.1.7/specs/COSIGN_PREDICATE_SPEC.md` | 1,060 | 31 | `3db3cb65579f6a6c` |
| 10 | `Cosign-v3.1.7/specs/COSIGN_VULN_ATTESTATION_SPEC.md` | 17,819 | 431 | `6f5f48bc4e4ab7a9` |
| 11 | `Cosign-v3.1.7/specs/SBOM_SPEC.md` | 5,774 | 147 | `fb03b850257a1df8` |
| 12 | `Cosign-v3.1.7/doc/cosign_sign.md` | 8,107 | 120 | `57eb25ffc4162190` |
| 13 | `Cosign-v3.1.7/doc/cosign_verify.md` | 8,063 | 108 | `cac9087cfaa7c7e1` |
| 14 | `Cosign-v3.1.7/doc/cosign_verify-attestation.md` | 8,489 | 106 | `0e050c6036c1ac57` |
| 15 | `Cosign-v3.1.7/doc/cosign_sign-blob.md` | 4,863 | 71 | `5e0099e984a4e01a` |
| 16 | `Cosign-v3.1.7/doc/cosign_verify-blob.md` | 6,571 | 89 | `061da6b71c73c6d8` |
| 17 | `Cosign-v3.1.7/doc/cosign_attest.md` | 7,781 | 99 | `13a235a7ffa5f026` |
| 18 | `Cosign-v3.1.7/pkg/types/payload.go` | 813 | 21 | `6725a70f69bc3946` |
| 19 | `Cosign-v3.1.7/pkg/types/media.go` | 1,228 | 33 | `d769679179b91ca4` |
| 20 | `Cosign-v3.1.7/pkg/types/predicate.go` | 764 | 20 | `8dcb0d1f5c935b77` |
| 21 | `Cosign-v3.1.7/pkg/signature/annotations.go` | 1,296 | 47 | `ac7aaa849af13327` |
| 22 | `Cosign-v3.1.7/pkg/signature/keys.go` | 7,650 | 241 | `480b729eb7edcd84` |
| 23 | `Cosign-v3.1.7/pkg/cosign/attestation/attestation.go` | 16,041 | 536 | `c4c52c76947666ad` |
| 24 | `Cosign-v3.1.7/cmd/cosign/cli/sign/sign.go` | 15,959 | 481 | `db9f8dbc3a595ac2` |
| 25 | `Cosign-v3.1.7/cmd/cosign/cli/sign/sign_blob.go` | 7,534 | 212 | `e2d32913806713a6` |
| 26 | `Cosign-v3.1.7/cmd/cosign/cli/sign/privacy/privacy.go` | 1,721 | 33 | `5788e74ce95341e1` |
| 27 | `Cosign-v3.1.7/cmd/cosign/cli/signcommon/common.go` | 26,492 | 753 | `2f70babf76f0721e` |
| 28 | `Cosign-v3.1.7/cmd/cosign/cli/attest/attest.go` | 8,102 | 255 | `57b08ad74e5ba1e4` |
| 29 | `Cosign-v3.1.7/cmd/cosign/cli/verify/verify.go` | 11,680 | 347 | `289215ee584a40d8` |
| 30 | `Cosign-v3.1.7/cmd/cosign/cli/verify/verify_attestation.go` | 10,336 | 287 | `6a8cdf4713e22bb5` |
| 31 | `Cosign-v3.1.7/cmd/cosign/cli/verify/verify_blob.go` | 11,269 | 347 | `f52774388a18f87e` |
| 32 | `Cosign-v3.1.7/cmd/cosign/cli/verify/verify_bundle.go` | 5,772 | 186 | `50d40b7a4f7d113a` |
| 33 | `Cosign-v3.1.7/cmd/cosign/cli/verify/common.go` | 17,715 | 478 | `244b3619f562aee2` |
| 34 | `Cosign-v3.1.7/cmd/cosign/cli/signingconfig/signingconfig.go` | 8,123 | 275 | `74fe962ca6aeec2c` |
| 35 | `Cosign-v3.1.7/cmd/cosign/cli/initialize/init.go` | 4,354 | 128 | `9226e3b919d308c0` |
| 36 | `Cosign-v3.1.7/cmd/cosign/cli/attach/sig.go` | 4,765 | 177 | `8c9d487ff5e4c151` |
| 37 | `Cosign-v3.1.7/cmd/cosign/cli/bundle/create_from_container.go` | 7,944 | 246 | `898c59eebd0f8a16` |
| 38 | `Cosign-v3.1.7/cmd/cosign/cli/options/sign.go` | 8,883 | 175 | `0fa0f594d489cd28` |
| 39 | `Cosign-v3.1.7/cmd/cosign/cli/options/verify.go` | 17,093 | 387 | `2e8fde51caa8474e` |
| 40 | `Cosign-v3.1.7/cmd/cosign/cli/options/fulcio.go` | 2,331 | 51 | `99db2003c1356018` |
| 41 | `Cosign-v3.1.7/cmd/cosign/cli/options/oidc.go` | 2,950 | 78 | `84a32acc27cf9bfb` |
| 42 | `Cosign-v3.1.7/cmd/cosign/cli/options/certificate.go` | 8,281 | 133 | `9ad84293ddb12e87` |
| 43 | `Cosign-v3.1.7/cmd/cosign/cli/options/registry.go` | 9,353 | 261 | `0f4ef494b66400b2` |
| 44 | `Cosign-v3.1.7/cmd/cosign/cli/options/trustedroot.go` | 6,598 | 132 | `73634a0dd680d799` |
| 45 | `Cosign-v3.1.7/pkg/cosign/keys.go` | 10,418 | 326 | `da41ae92388d959d` |
| 46 | `Cosign-v3.1.7/pkg/cosign/verify.go` | 75,626 | 2,185 | `d44933eea1430e1e` |
| 47 | `Cosign-v3.1.7/pkg/cosign/verify_bundle.go` | 3,428 | 81 | `86353453123852fe` |
| 48 | `Cosign-v3.1.7/pkg/cosign/verifiers.go` | 2,941 | 97 | `1e88a1fd02fb2b2c` |
| 49 | `Cosign-v3.1.7/pkg/cosign/tlog.go` | 14,066 | 419 | `4d502c2bf63d6c74` |
| 50 | `Cosign-v3.1.7/pkg/cosign/ctlog.go` | 2,304 | 68 | `3aa7e5ca5ef2e5bd` |
| 51 | `Cosign-v3.1.7/pkg/cosign/verify_sct.go` | 5,263 | 156 | `ee8661151ff1889d` |
| 52 | `Cosign-v3.1.7/pkg/cosign/fulcioverifier/ctutil/ctutil.go` | 9,526 | 214 | `7810cbefdc8d5f02` |
| 53 | `Cosign-v3.1.7/pkg/cosign/certextensions.go` | 3,289 | 86 | `c66a1b32c628d295` |
| 54 | `Cosign-v3.1.7/pkg/cosign/fetch.go` | 6,069 | 223 | `3b6a747cb9b4ed28` |
| 55 | `Cosign-v3.1.7/pkg/cosign/tuf.go` | 5,123 | 139 | `c277e0918f477af6` |
| 56 | `Cosign-v3.1.7/pkg/cosign/tsa.go` | 4,885 | 154 | `6c59f23737d8dd9c` |
| 57 | `Cosign-v3.1.7/pkg/cosign/env/env.go` | 10,799 | 282 | `32aebf0a80064fe9` |
| 58 | `Cosign-v3.1.7/pkg/cosign/bundle/rekor.go` | 1,055 | 29 | `b94d2160ab1ca6b0` |
| 59 | `Cosign-v3.1.7/pkg/cosign/bundle/sign.go` | 8,278 | 251 | `7e5f30b83a113079` |
| 60 | `Cosign-v3.1.7/pkg/cosign/bundle/tsa.go` | 1,316 | 34 | `c47bd720e01ad334` |
| 61 | `Cosign-v3.1.7/pkg/cosign/bundle/constants.go` | 707 | 17 | `a18b5ec1c8528a83` |
| 62 | `Cosign-v3.1.7/pkg/cosign/kubernetes/secret.go` | 4,082 | 138 | `b0f27a070eb9a3a0` |
| 63 | `Cosign-v3.1.7/pkg/cosign/pivkey/pivkey.go` | 6,209 | 283 | `011827130de5eb85` |
| 64 | `Cosign-v3.1.7/pkg/cosign/pkcs11key/pkcs11key.go` | 8,752 | 302 | `64a76bc5e5bc7f1e` |
| 65 | `Cosign-v3.1.7/pkg/cosign/rego/rego.go` | 2,202 | 78 | `198493d190a51c12` |
| 66 | `Cosign-v3.1.7/pkg/cosign/cue/cue.go` | 1,156 | 45 | `c57427c36d14cf92` |
| 67 | `Cosign-v3.1.7/pkg/policy/attestation.go` | 6,551 | 166 | `629c5d5ed1ebe7da` |
| 68 | `Cosign-v3.1.7/pkg/oci/remote/signatures.go` | 5,012 | 159 | `0e4d4e062e06f4db` |
| 69 | `Cosign-v3.1.7/pkg/oci/remote/write.go` | 15,452 | 485 | `c045cee053a1b4c3` |
| 70 | `Cosign-v3.1.7/pkg/oci/remote/remote.go` | 9,560 | 295 | `5cc44ca61c721bbc` |
| 71 | `Cosign-v3.1.7/pkg/oci/remote/options.go` | 5,786 | 180 | `196d5b9f0b1b1753` |
| 72 | `Cosign-v3.1.7/pkg/oci/remote/referrers.go` | 1,392 | 42 | `4653df2ae7aa4404` |
| 73 | `Cosign-v3.1.7/pkg/oci/static/signature.go` | 5,900 | 217 | `4de0b76dd0c17643` |
| 74 | `Cosign-v3.1.7/pkg/oci/static/options.go` | 3,367 | 122 | `2397c96457925b14` |
| 75 | `Cosign-v3.1.7/pkg/oci/internal/signature/layer.go` | 4,120 | 154 | `544d7d5dc0006794` |
| 76 | `Cosign-v3.1.7/pkg/oci/mutate/mutate.go` | 11,881 | 381 | `85e1a9ed1aae1efa` |
| 77 | `Cosign-v3.1.7/pkg/oci/mutate/signature.go` | 6,005 | 220 | `7412b09a62a00721` |
| 78 | `Cosign-v3.1.7/pkg/oci/mutate/signatures.go` | 3,028 | 116 | `25525d2027a77281` |
| 79 | `Cosign-v3.1.7/pkg/oci/layout/write.go` | 3,761 | 113 | `c2f6b026c38216ef` |
| 80 | `Cosign-v3.1.7/internal/auth/auth.go` | 5,273 | 156 | `88fb9160bf70ab9f` |
| 81 | `Cosign-v3.1.7/internal/pkg/cosign/fulcio/fulcioroots/fulcioroots.go` | 3,219 | 104 | `601c0d7df8c03d49` |
| 82 | `Cosign-v3.1.7/internal/pkg/cosign/payload/size/size.go` | 1,443 | 45 | `bd8942b412320355` |
| 83 | `Cosign-v3.1.7/pkg/providers/interface.go` | 2,900 | 113 | `ad451199da06b3e0` |
| 84 | `Cosign-v3.1.7/pkg/providers/all/all.go` | 1,518 | 40 | `79b2f104c7366e0d` |
| 85 | `Cosign-v3.1.7/pkg/providers/github/github.go` | 3,569 | 117 | `8d1c7e9c62fb1607` |
| 86 | `Cosign-v3.1.7/pkg/providers/google/google.go` | 2,636 | 88 | `0f5faa8e13457ef6` |
| 87 | `Cosign-v3.1.7/pkg/providers/spiffe/spiffe.go` | 2,283 | 79 | `f970d597a7485bd1` |
| 88 | `Cosign-v3.1.7/pkg/providers/buildkite/buildkite.go` | 2,298 | 71 | `11891af7c2a2ca4b` |
| 89 | `Cosign-v3.1.7/pkg/providers/envvar/env.go` | 1,226 | 42 | `003c683d3383f40e` |
| 90 | `Cosign-v3.1.7/pkg/providers/filesystem/filesystem.go` | 1,543 | 54 | `9dce75449d455f6e` |

说明：文件清单按归档选取顺序列出 90 个内容文件，不含本 `README.md` 与 `SHA256SUMS.txt`；字节数与行数按归档原始字节统计（行数按 LF 分行、与 CRLF 实际行数一致），SHA-256 仅列前 16 位，完整值见 [`SHA256SUMS.txt`](SHA256SUMS.txt)。需要复核许可原文时查阅 [`Cosign-v3.1.7/LICENSE`](Cosign-v3.1.7/LICENSE)；专题主文见 [`../机制与源码拆解.md`](../机制与源码拆解.md)。

<!-- kb-navigation:start -->

- [Cosign-v3.1.7/](Cosign-v3.1.7/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
