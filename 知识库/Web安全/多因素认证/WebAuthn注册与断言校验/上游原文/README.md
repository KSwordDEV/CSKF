# 上游原文：go-webauthn/webauthn v0.18.2

本目录保存本专题引用的 WebAuthn 上游原文、随仓库文档、工程元数据与许可文件，供静态复核使用。全部文件取自 `go-webauthn/webauthn` 标签 `v0.18.2`（附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e`，指向提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`），许可 BSD-3-Clause（仓库根 `LICENSE` 为 BSD-3-Clause 全文），取得日期 2026-12-22。未安装 Go 工具链，未编译、导入或运行本库、任何认证器、元数据提供者或检测工具；本目录仅作原文归档与校验，全部内容为静态阅读，未执行任何构建、运行或检测，未实测。

## 固定版本与取得方式

- 仓库：<https://github.com/go-webauthn/webauthn>，标签 `v0.18.2`，附注签名标签对象 `9372e4a01d7b196d5682e00df046344e3e51d47e`（tagger 为 James Elliott，含 PGP 签名），指向提交 `a4c6fc6a4399bcd1ba982c116189f1598d9d5eec`（提交信息 `release: v0.18.2 (#803)`，提交日期 2026-09-19 22:32:05 +1000，作者 James Elliott），取得日期 2026-12-22。该标签对象指向该提交。
- 取得方式：经浅克隆（`--depth 1 --branch v0.18.2`）后从固定提交工作树逐文件原样复制，未修改原始字节，未使用标签或源码压缩包；未检出历史与其它分支。归档脚本按预先确定的路径清单复制 90 个文件并计算 SHA-256。
- 行尾说明：归档文件保留 Git 工作树原始字节，本库中 90 个文件均为 LF 行尾、无 CR；专题 Markdown 中的代码块在抽取时保持 LF 原文，代码字符未改动；`SHA256SUMS.txt` 按归档文件原始字节计算。

## 许可提示

- 根目录 `LICENSE` 为 BSD-3-Clause 全文（25 行、1,501 字节；首行为版权声明 `Copyright (c) 2025 github.com/go-webauthn/webauthn authors.`，随后为三条再分发条款与免责声明）。
- `README.md` 顶部的许可证徽标指向该仓库的 BSD-3-Clause 许可页；`CITATION.cff` 的 `license` 字段为 `BSD-3-Clause`（其 `version` 字段为 `0.15.0`、`commit` 字段为 `80f6c83285fd577867f1ba20ce772412164f3be1`、`date-released` 字段为 `2025-11-09`，与 `v0.18.2` 标签不一致，按随仓库文件原样归档）。
- BSD-3-Clause 允许源码与二进制形式的再分发，但要求保留版权声明、条件列表与免责声明，且不得以版权方或其贡献者名义为衍生产品背书；引用或再分发本目录文件以及注释中的派生节选前，请先阅读 `LICENSE` 全文。本专题不提供法律意见。

## 选取与排除范围

- 选取（共 90 个文件）：根目录 11 个（`CHANGELOG.md`、`CITATION.cff`、`CODE_OF_CONDUCT.md`、`CONTRIBUTING.md`、`LICENSE`、`MIGRATION.md`、`Makefile`、`README.md`、`SECURITY.md`、`go.mod`、`go.sum`）；`webauthn/` 18 个（`webauthn/authenticator.go`、`webauthn/authenticator_gen.go`、`webauthn/const.go`、`webauthn/credential.go`、`webauthn/credential_gen.go`、`webauthn/doc.go`、`webauthn/extensions_opt.go`、`webauthn/login.go`、`webauthn/login_opt.go`、`webauthn/registration.go`、`webauthn/registration_credential_parameters.go`、`webauthn/registration_credential_parameters_mldsa.go`、`webauthn/registration_opt.go`、`webauthn/related_origins.go`、`webauthn/types.go`、`webauthn/types_session.go`、`webauthn/types_session_gen.go`、`webauthn/util.go`）；`protocol/` 顶层 38 个（`protocol/assertion.go`、`protocol/attestation.go`、`protocol/attestation_androidkey.go`、`protocol/attestation_androidkey_types.go`、`protocol/attestation_apple.go`、`protocol/attestation_compound.go`、`protocol/attestation_fido_u2f.go`、`protocol/attestation_packed.go`、`protocol/attestation_policy.go`、`protocol/attestation_safetynet.go`、`protocol/attestation_tpm.go`、`protocol/attestation_tpm_manufacturers.go`、`protocol/authenticator.go`、`protocol/base64.go`、`protocol/challenge.go`、`protocol/client.go`、`protocol/client_capabilities.go`、`protocol/const.go`、`protocol/credential.go`、`protocol/decoder.go`、`protocol/doc.go`、`protocol/entities.go`、`protocol/errors.go`、`protocol/extensions.go`、`protocol/extensions_authenticator.go`、`protocol/extensions_inputs.go`、`protocol/extensions_outputs.go`、`protocol/extensions_session.go`、`protocol/init.go`、`protocol/metadata.go`、`protocol/options.go`、`protocol/options_msgp.go`、`protocol/options_msgp_gen.go`、`protocol/related_origins.go`、`protocol/signals.go`、`protocol/signature.go`、`protocol/signature_policy.go`、`protocol/utils.go`）；`protocol/webauthncose/` 7 个（`protocol/webauthncose/const.go`、`protocol/webauthncose/cose_algorithm_identifier.go`、`protocol/webauthncose/cose_elliptic_curve.go`、`protocol/webauthncose/cose_key_type.go`、`protocol/webauthncose/ed25519.go`、`protocol/webauthncose/types.go`、`protocol/webauthncose/webauthncose.go`）；`protocol/webauthncbor/` 1 个（`protocol/webauthncbor/webauthncbor.go`）；`metadata/` 7 个（`metadata/const.go`、`metadata/decode.go`、`metadata/doc.go`、`metadata/metadata.go`、`metadata/passkey_authenticator.go`、`metadata/status.go`、`metadata/types.go`）；`metadata/providers/cached/` 5 个（`metadata/providers/cached/doc.go`、`metadata/providers/cached/extended.go`、`metadata/providers/cached/options.go`、`metadata/providers/cached/provider.go`、`metadata/providers/cached/util.go`）；`metadata/providers/memory/` 3 个（`metadata/providers/memory/doc.go`、`metadata/providers/memory/options.go`、`metadata/providers/memory/provider.go`）。
- 排除（未归档，共 108 个文件）：`.github/` 11 个（CI、代码扫描、依赖审查、issue 模板与资金配置）；`testing/` 3 个 mock 生成文件；根目录工具配置 7 个（`.codecov.yml`、`.commitlintrc.yml`、`.gitignore`、`.golangci.yml`、`.pre-commit-config.yaml`、`.renovaterc`、`badge.svg`）；79 个 `*_test.go` 测试文件；8 个非测试源文件（`protocol/iso3166.go`、`protocol/mldsa.go`、`protocol/mldsa_unsupported.go`、`protocol/webauthncose/akp.go`、`protocol/webauthncose/akp_unsupported.go`、`protocol/webauthncose/cose_algorithm_identifier_mldsa.go`、`protocol/webauthncose/mldsa.go`、`protocol/webauthncose/secp256k1.go`）。上游固定提交共有 198 个非 `.git` 跟踪文件，归档 90 个，排除 108 个。
- 归档存在若干“被调用或提及但未逐行核对”的模块与路径：上述 8 个非测试源文件中的 ISO 3166 国家码校验、ML-DSA、AKP 与 secp256k1 支持只按归档源码中的调用点、接口或注释提及；测试文件、mock 与 CI 配置不用于结论。主文第 15 章与来源说明统一列为缺口。
- 单个文件均小于 5 MB；最大文件为 `WebAuthn-v0.18.2/metadata/metadata.go`（63,487 字节、1,426 行）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| `根目录` | 11 | 143,521 | 2,189 |
| `webauthn/` | 18 | 227,893 | 6,302 |
| `protocol/`（顶层） | 38 | 345,128 | 8,188 |
| `protocol/webauthncose/` | 7 | 31,468 | 949 |
| `protocol/webauthncbor/` | 1 | 3,052 | 60 |
| `metadata/` | 7 | 111,922 | 2,452 |
| `metadata/providers/cached/` | 5 | 10,929 | 408 |
| `metadata/providers/memory/` | 3 | 10,734 | 343 |
| 合计 | 90 | 884,647 | 20,891 |

## 校验文件

- [SHA256SUMS.txt](SHA256SUMS.txt)：90 行，9,816 字节，SHA-256 为 `f97a4db92c1f640e14e8e6c9a7073a75526267bd3237f88e5b840ff6a182f604`。路径相对本目录（形如 `WebAuthn-v0.18.2/protocol/credential.go`），两空格分隔，UTF-8 无 BOM、LF，不含 `README.md` 与自身。
- 首行示例：`1ba6f8f06ceabc1454d2fdc43783d6ddc3dd899b0fcb20c58d281bb5196777a6  WebAuthn-v0.18.2/CHANGELOG.md`。
- 复验：在本目录（`上游原文/`）执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取每行 `hash  path` 并计算 `hashlib.sha256(open(path,'rb').read()).hexdigest()` 比对。生成后已逐项复算，90/90 一致，0 个不匹配。

## 文件清单

| 序号 | 路径（相对 `上游原文/`） | 字节 | 行数 | SHA-256（前 16 位） |
| ---: | --- | ---: | ---: | --- |
| 1 | `WebAuthn-v0.18.2/CHANGELOG.md` | 50,482 | 620 | `1ba6f8f06ceabc14` |
| 2 | `WebAuthn-v0.18.2/CITATION.cff` | 906 | 30 | `c33bf9ef56944851` |
| 3 | `WebAuthn-v0.18.2/CODE_OF_CONDUCT.md` | 5,199 | 128 | `cb6f069c27a88483` |
| 4 | `WebAuthn-v0.18.2/CONTRIBUTING.md` | 7,907 | 197 | `b84e9aee04219da7` |
| 5 | `WebAuthn-v0.18.2/LICENSE` | 1,501 | 25 | `5e0435d30b066b2e` |
| 6 | `WebAuthn-v0.18.2/MIGRATION.md` | 44,792 | 816 | `519496c5954e2544` |
| 7 | `WebAuthn-v0.18.2/Makefile` | 1,910 | 47 | `19e12664d84c2721` |
| 8 | `WebAuthn-v0.18.2/README.md` | 26,032 | 244 | `e201ce93c10c1917` |
| 9 | `WebAuthn-v0.18.2/SECURITY.md` | 1,613 | 27 | `f07cf00cd1688d4d` |
| 10 | `WebAuthn-v0.18.2/go.mod` | 612 | 25 | `6c05772c810d30ce` |
| 11 | `WebAuthn-v0.18.2/go.sum` | 2,567 | 30 | `1f3b4b458b734cbe` |
| 12 | `WebAuthn-v0.18.2/metadata/const.go` | 6,247 | 51 | `6a920bbd0ed4125b` |
| 13 | `WebAuthn-v0.18.2/metadata/decode.go` | 8,200 | 302 | `2b69cf0cc256fa23` |
| 14 | `WebAuthn-v0.18.2/metadata/doc.go` | 82 | 2 | `5994826c3d1986c5` |
| 15 | `WebAuthn-v0.18.2/metadata/metadata.go` | 63,487 | 1426 | `f790964f5d36f02c` |
| 16 | `WebAuthn-v0.18.2/metadata/passkey_authenticator.go` | 675 | 16 | `83e6c485fade2706` |
| 17 | `WebAuthn-v0.18.2/metadata/providers/cached/doc.go` | 596 | 8 | `5f2594fa06ba7eda` |
| 18 | `WebAuthn-v0.18.2/metadata/providers/cached/extended.go` | 3,015 | 69 | `8ef623559469a155` |
| 19 | `WebAuthn-v0.18.2/metadata/providers/cached/options.go` | 2,420 | 92 | `ff479d9c07bb81d0` |
| 20 | `WebAuthn-v0.18.2/metadata/providers/cached/provider.go` | 3,491 | 181 | `2f31fba7bce3bf8f` |
| 21 | `WebAuthn-v0.18.2/metadata/providers/cached/util.go` | 1,407 | 58 | `d72cac999d266d38` |
| 22 | `WebAuthn-v0.18.2/metadata/providers/memory/doc.go` | 319 | 4 | `e70c028989246e2b` |
| 23 | `WebAuthn-v0.18.2/metadata/providers/memory/options.go` | 6,693 | 189 | `3082f3029ceecc3f` |
| 24 | `WebAuthn-v0.18.2/metadata/providers/memory/provider.go` | 3,722 | 150 | `3f6cf10f5a8ebe96` |
| 25 | `WebAuthn-v0.18.2/metadata/status.go` | 6,784 | 177 | `34446d3f4cf3eb9c` |
| 26 | `WebAuthn-v0.18.2/metadata/types.go` | 26,447 | 478 | `68f445968b5a49fb` |
| 27 | `WebAuthn-v0.18.2/protocol/assertion.go` | 9,399 | 227 | `909fe6971591dfcf` |
| 28 | `WebAuthn-v0.18.2/protocol/attestation.go` | 14,789 | 313 | `1339d0d2caf819c7` |
| 29 | `WebAuthn-v0.18.2/protocol/attestation_androidkey.go` | 14,966 | 373 | `393900517633747e` |
| 30 | `WebAuthn-v0.18.2/protocol/attestation_androidkey_types.go` | 7,442 | 143 | `0e21af86e7b19762` |
| 31 | `WebAuthn-v0.18.2/protocol/attestation_apple.go` | 3,467 | 106 | `3aa323fb44a51de8` |
| 32 | `WebAuthn-v0.18.2/protocol/attestation_compound.go` | 8,048 | 186 | `447cb1157f883915` |
| 33 | `WebAuthn-v0.18.2/protocol/attestation_fido_u2f.go` | 9,533 | 207 | `5b1ee79550156253` |
| 34 | `WebAuthn-v0.18.2/protocol/attestation_packed.go` | 10,414 | 248 | `b3865f590e5ea584` |
| 35 | `WebAuthn-v0.18.2/protocol/attestation_policy.go` | 5,692 | 101 | `0155c7899921bab8` |
| 36 | `WebAuthn-v0.18.2/protocol/attestation_safetynet.go` | 9,808 | 239 | `65ca25096aef51ab` |
| 37 | `WebAuthn-v0.18.2/protocol/attestation_tpm.go` | 19,589 | 575 | `9db270e61e5c9f8e` |
| 38 | `WebAuthn-v0.18.2/protocol/attestation_tpm_manufacturers.go` | 2,507 | 65 | `7490691441fcef80` |
| 39 | `WebAuthn-v0.18.2/protocol/authenticator.go` | 21,971 | 465 | `71c7f5b0285122cd` |
| 40 | `WebAuthn-v0.18.2/protocol/base64.go` | 1,901 | 64 | `c0436cbc766a6a96` |
| 41 | `WebAuthn-v0.18.2/protocol/challenge.go` | 553 | 20 | `8354de52372141e3` |
| 42 | `WebAuthn-v0.18.2/protocol/client.go` | 16,155 | 376 | `36322b544f15126e` |
| 43 | `WebAuthn-v0.18.2/protocol/client_capabilities.go` | 7,573 | 134 | `3a03c100dd41d3c2` |
| 44 | `WebAuthn-v0.18.2/protocol/const.go` | 13,101 | 258 | `72965b3654d31441` |
| 45 | `WebAuthn-v0.18.2/protocol/credential.go` | 13,824 | 280 | `30a4c85ccbe64660` |
| 46 | `WebAuthn-v0.18.2/protocol/decoder.go` | 634 | 40 | `26d6fefb4ae27ec3` |
| 47 | `WebAuthn-v0.18.2/protocol/doc.go` | 547 | 8 | `450603edbb2e947b` |
| 48 | `WebAuthn-v0.18.2/protocol/entities.go` | 2,475 | 46 | `02f5feda43c0be8a` |
| 49 | `WebAuthn-v0.18.2/protocol/errors.go` | 4,713 | 172 | `878d08246b7016be` |
| 50 | `WebAuthn-v0.18.2/protocol/extensions.go` | 13,863 | 263 | `f44cc389a726f764` |
| 51 | `WebAuthn-v0.18.2/protocol/extensions_authenticator.go` | 11,777 | 322 | `6763fbca10b65fa5` |
| 52 | `WebAuthn-v0.18.2/protocol/extensions_inputs.go` | 14,447 | 329 | `2575f9152a5092c5` |
| 53 | `WebAuthn-v0.18.2/protocol/extensions_outputs.go` | 11,177 | 260 | `728e0a2ef6832e18` |
| 54 | `WebAuthn-v0.18.2/protocol/extensions_session.go` | 10,648 | 192 | `25d86ea64ca395ff` |
| 55 | `WebAuthn-v0.18.2/protocol/init.go` | 1,047 | 30 | `3f3c227f37b3a812` |
| 56 | `WebAuthn-v0.18.2/protocol/metadata.go` | 16,500 | 441 | `4e3fb02531bb9acb` |
| 57 | `WebAuthn-v0.18.2/protocol/options.go` | 19,796 | 355 | `11bfac890551fbc4` |
| 58 | `WebAuthn-v0.18.2/protocol/options_msgp.go` | 546 | 16 | `d2ac5c30e971c364` |
| 59 | `WebAuthn-v0.18.2/protocol/options_msgp_gen.go` | 4,747 | 223 | `617979e6da49e791` |
| 60 | `WebAuthn-v0.18.2/protocol/related_origins.go` | 19,373 | 489 | `65839d54656c1ec6` |
| 61 | `WebAuthn-v0.18.2/protocol/signals.go` | 3,412 | 100 | `86d06514a9fb2537` |
| 62 | `WebAuthn-v0.18.2/protocol/signature.go` | 2,996 | 66 | `e452154003342968` |
| 63 | `WebAuthn-v0.18.2/protocol/signature_policy.go` | 3,334 | 52 | `55bb4f468a7819d1` |
| 64 | `WebAuthn-v0.18.2/protocol/utils.go` | 12,364 | 404 | `9258492fa00c41d2` |
| 65 | `WebAuthn-v0.18.2/protocol/webauthncbor/webauthncbor.go` | 3,052 | 60 | `eb8773bf3e911124` |
| 66 | `WebAuthn-v0.18.2/protocol/webauthncose/const.go` | 906 | 44 | `71ea9f07b44a7272` |
| 67 | `WebAuthn-v0.18.2/protocol/webauthncose/cose_algorithm_identifier.go` | 10,823 | 229 | `8705c27e2949cf7e` |
| 68 | `WebAuthn-v0.18.2/protocol/webauthncose/cose_elliptic_curve.go` | 1,590 | 64 | `4d695d3103e93e63` |
| 69 | `WebAuthn-v0.18.2/protocol/webauthncose/cose_key_type.go` | 866 | 33 | `87a4f44a5e0d5a19` |
| 70 | `WebAuthn-v0.18.2/protocol/webauthncose/ed25519.go` | 178 | 10 | `0c4f9c894c3e880c` |
| 71 | `WebAuthn-v0.18.2/protocol/webauthncose/types.go` | 87 | 7 | `32be6d84d851d11f` |
| 72 | `WebAuthn-v0.18.2/protocol/webauthncose/webauthncose.go` | 17,018 | 562 | `9d8f95fb95c3ef13` |
| 73 | `WebAuthn-v0.18.2/webauthn/authenticator.go` | 3,303 | 67 | `bf6c338b89355e89` |
| 74 | `WebAuthn-v0.18.2/webauthn/authenticator_gen.go` | 6,655 | 305 | `29be11b8572f62ae` |
| 75 | `WebAuthn-v0.18.2/webauthn/const.go` | 1,306 | 23 | `6c9d96a13a1c0179` |
| 76 | `WebAuthn-v0.18.2/webauthn/credential.go` | 25,712 | 510 | `146c47c2fcade74f` |
| 77 | `WebAuthn-v0.18.2/webauthn/credential_gen.go` | 35,782 | 1622 | `5ae79c1a232afa8b` |
| 78 | `WebAuthn-v0.18.2/webauthn/doc.go` | 19,258 | 243 | `5092eec77f79edbe` |
| 79 | `WebAuthn-v0.18.2/webauthn/extensions_opt.go` | 15,901 | 335 | `2a81fb772dd37284` |
| 80 | `WebAuthn-v0.18.2/webauthn/login.go` | 22,172 | 425 | `53e6a95481b841da` |
| 81 | `WebAuthn-v0.18.2/webauthn/login_opt.go` | 7,198 | 138 | `e47ab087269eca0e` |
| 82 | `WebAuthn-v0.18.2/webauthn/registration.go` | 12,770 | 282 | `e454e5fad4a832f6` |
| 83 | `WebAuthn-v0.18.2/webauthn/registration_credential_parameters.go` | 3,637 | 125 | `861068c4b0dece11` |
| 84 | `WebAuthn-v0.18.2/webauthn/registration_credential_parameters_mldsa.go` | 1,871 | 50 | `405633c4de7d3181` |
| 85 | `WebAuthn-v0.18.2/webauthn/registration_opt.go` | 6,892 | 152 | `03320476ded3b2a8` |
| 86 | `WebAuthn-v0.18.2/webauthn/related_origins.go` | 1,746 | 30 | `c75c59180ccc80d8` |
| 87 | `WebAuthn-v0.18.2/webauthn/types.go` | 19,166 | 397 | `461729702e694d19` |
| 88 | `WebAuthn-v0.18.2/webauthn/types_session.go` | 6,567 | 106 | `9c16442fd3984cdf` |
| 89 | `WebAuthn-v0.18.2/webauthn/types_session_gen.go` | 32,661 | 1341 | `071ef8939ad0b01a` |
| 90 | `WebAuthn-v0.18.2/webauthn/util.go` | 5,296 | 151 | `5f963f660e38bbb9` |

<!-- kb-navigation:start -->

- [WebAuthn-v0.18.2/](WebAuthn-v0.18.2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
