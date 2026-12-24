# 上游原文：open62541/open62541 v1.5.11

本目录保存本专题引用的 open62541 上游源码、随仓库安全文档与许可文件，供静态复核使用。所有文件取自 `open62541/open62541` 标签 `v1.5.11`（提交 `0efcedd79fde32de822acac48d1fc38007cea9ea`），许可为 MPL-2.0（根目录 `LICENSE`；部分插件文件头声明 CC0-1.0，详见下文），取得日期 2026-12-21。未安装、编译、链接、启动或运行 open62541 或任何 OPC UA 工具；本目录仅作原文归档与校验。

## 固定版本与取得方式

- 仓库：<https://github.com/open62541/open62541>，标签 `v1.5.11`，提交 `0efcedd79fde32de822acac48d1fc38007cea9ea`（提交信息 `refactor(build): Bump version to v1.5.11`，提交时间 2026-12-11T21:08:16+01:00），取得日期 2026-12-21。该标签是指向该提交的轻量标签。
- 取得方式：经本地代理克隆并作稀疏检出（`--depth 1 --branch v1.5.11`，检出路径覆盖 `include`、`src`、`plugins`、`arch`、`doc` 并包含根目录文件）；逐文件通过 `git cat-file blob HEAD:<path>` 从固定提交的 Git 对象库取出 blob 原始字节，直接写入 `open62541-v1.5.11/` 对应路径，未从工作树复制，未使用标签压缩包，也未检出历史与其它分支。
- 行尾与字节：归档文件保留上游 Git blob 原始字节；本次归档的 90 个文件均为 LF 行尾、无回车字节，提取与写入过程中未修改任何代码字符。`SHA256SUMS.txt` 按归档文件原始字节计算；专题 Markdown 中的代码节选由构建脚本从这些归档文件按行抽取并逐字符校验。

## 许可提示

- 根目录 `LICENSE` 为 Mozilla Public License Version 2.0（MPL-2.0）文本；归档的 90 个文件包含该 `LICENSE`。
- 归档范围内部分插件源文件的文件头声明采用 Creative Commons CC0 1.0 Universal（CC0-1.0）许可，例如 `plugins/ua_accesscontrol_default.c` 与 `plugins/crypto/ua_certificategroup_none.c` 的文件头。上游根目录另有 `LICENSE-CC0`，但该文件不在本次 90 个归档文件之内，本目录不提供其本地链接。
- 引用或再分发本目录文件、注释中的代码节选或基于其的派生内容前，应先阅读 `LICENSE` 全文与相关源文件的文件头声明并履行相应条款；本专题不提供法律意见。

## 选取与排除范围

- 选取（共 90 个文件）：根目录 5 个（`LICENSE`、`README.md`、`SECURITY.md`、`CHANGES.md`、`FEATURES.md`）；`doc/security/` 6 个（`index.rst`、`policies.rst`、`backends.rst`、`authentication.rst`、`certificates.rst`、`ecc.rst`）；`include/open62541/` 11 个（`common.h`、`config.h.in`、`types.h`、`util.h`、`server.h`、`client.h`、`plugin/securitypolicy.h`、`plugin/certificategroup.h`、`plugin/accesscontrol.h`、`plugin/eventloop.h`、`plugin/log.h`）；`src/` 7 个（`ua_securechannel.h`、`ua_securechannel.c`、`ua_securechannel_crypto.c`、`ua_types_encoding_binary.h`、`ua_types_encoding_binary.c`、`ua_types.c`、`ua_types_definition.c`）；`src/server/` 14 个（`ua_server_binary.c`、`ua_services_securechannel.c`、`ua_services_session.c`、`ua_session.c`、`ua_session.h`、`ua_server_utils.c`、`ua_server.c`、`ua_server_config.c`、`ua_server_internal.h`、`ua_services.c`、`ua_services.h`、`ua_services_attribute.c`、`ua_services_discovery.c`、`ua_services_nodemanagement.c`）；`src/client/` 4 个（`ua_client_connect.c`、`ua_client.c`、`ua_client_internal.h`、`ua_client_util.c`）；`plugins/` 3 个（`ua_config_default.c`、`ua_config_json.c`、`ua_accesscontrol_default.c`）；`plugins/crypto/` 6 个（`ua_securitypolicy_none.c`、`ua_certificategroup_none.c`、`ua_certificategroup_filestore.c`、`ua_securitypolicy_filestore.c`、`ua_filestore_common.c`、`ua_filestore_common.h`）；`plugins/crypto/mbedtls/` 15 个（`securitypolicy_common.h`、`securitypolicy_common.c`、`securitypolicy_basic256sha256.c`、`securitypolicy_basic256.c`、`securitypolicy_basic128rsa15.c`、`securitypolicy_aes128sha256rsaoaep.c`、`securitypolicy_aes256sha256rsapss.c`、`securitypolicy_eccnistp256.c`、`securitypolicy_eccnistp384.c`、`securitypolicy_eccbrainpoolp256r1.c`、`securitypolicy_eccbrainpoolp384r1.c`、`certificategroup.c`、`create_certificate.c`、`securitypolicy_pubsub_aes128ctr.c`、`securitypolicy_pubsub_aes256ctr.c`）；`plugins/crypto/openssl/` 16 个（`securitypolicy_common.h`、`securitypolicy_common.c`、`securitypolicy_basic256sha256.c`、`securitypolicy_basic256.c`、`securitypolicy_basic128rsa15.c`、`securitypolicy_aes128sha256rsaoaep.c`、`securitypolicy_aes256sha256rsapss.c`、`securitypolicy_eccnistp256.c`、`securitypolicy_eccnistp384.c`、`securitypolicy_eccnistp256_aesgcm.c`、`securitypolicy_eccnistp256_chachapoly.c`、`securitypolicy_ecccurve25519.c`、`securitypolicy_ecccurve448.c`、`securitypolicy_eccbrainpoolp256r1.c`、`securitypolicy_eccbrainpoolp384r1.c`、`certificategroup.c`）；`arch/` 3 个（`README.md`、`posix/eventloop_posix_tcp.c`、`posix/eventloop_posix.h`）。
- 排除（未归档）：`tests/` 与测试资源、`examples/`、`tools/`、`deps/`（mbedTLS/OpenSSL 等第三方源码）、构建系统与配置（`CMakeLists.txt`、工具链、代码生成脚本、节点集定义等）、CI 与仓库配置（`.github/`、`.gitmodules`、`.clang-format`、`.clang-tidy`、`.cquery`、`.dockerignore`、`.gitignore`、`codecov.yml`、`CODE_OF_CONDUCT.md`、`CONTRIBUTING.md`）、附加许可文件 `LICENSE-CC0`、`doc/` 下除 `doc/security/` 六个文件之外的文档、`include/` 与 `plugins/include` 下未列出的头文件、`src/` 下未列出的实现、`plugins/` 下未列出的其它插件（事件循环、网络连接管理、PubSub、日志等）、`arch/` 下未列出的平台文件，以及任何检测规则、样本或构建产物。
- 归档存在少量“被引用但未纳入”的文件与实现（例如 `plugins/include/open62541/plugin/create_certificate.h`、`deps/` 中的第三方库、未列入 90 个文件的其它安全策略与配置解析实现等）；它们不在本目录清单内，主文第 14 章与来源说明统一列为缺口。
- 单个文件均小于 5 MB；最大文件为 `open62541-v1.5.11/src/server/ua_services_nodemanagement.c`（133,748 字节）。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| `src/server/` | 14 | 593,042 | 14,385 |
| `plugins/crypto/openssl/` | 16 | 528,265 | 13,287 |
| `plugins/crypto/mbedtls/` | 15 | 464,011 | 11,460 |
| `include/open62541/` | 11 | 354,166 | 8,572 |
| `src/` | 7 | 330,049 | 8,691 |
| `src/client/` | 4 | 211,281 | 5,210 |
| `plugins/` | 3 | 174,848 | 4,127 |
| `plugins/crypto/` | 6 | 72,939 | 1,969 |
| `arch/` | 3 | 69,516 | 1,856 |
| 根目录 | 5 | 47,000 | 937 |
| `doc/security/` | 6 | 17,946 | 500 |
| 合计 | 90 | 2,863,063 | 70,994 |

行数按 LF 分行统计（本批归档文件均为 LF 行尾）。

## 校验文件

- [SHA256SUMS.txt](SHA256SUMS.txt)：90 行，10,914 字节，SHA-256 为 `013709ac78fda084afb60412c485279600999dc6bafe2e7716267e0681e5f72b`。路径相对本目录（形如 `open62541-v1.5.11/src/server/ua_services_session.c`），两空格分隔，UTF-8 无 BOM、LF，不含本目录自行补写的 `README.md` 与校验文件自身。
- 首行：`82c8a54e40f6ac53a59e3d30f786a8570ea041d9d4045e5a4cbe07b41ce0d37e  open62541-v1.5.11/CHANGES.md`。
- 复验：在本目录（`上游原文/`）执行 `sha256sum -c SHA256SUMS.txt`（按相对本目录解析路径），或用 Python 读取每行 `hash  path` 并计算 `hashlib.sha256(open(path,'rb').read()).hexdigest()` 比对。本目录生成与后续自检均逐项复算，90/90 一致，0 个不匹配。

## 文件清单

| 序号 | 路径（相对 `上游原文/`） | 字节 | 行数 | SHA-256（前 16 位） |
| ---: | --- | ---: | ---: | --- |
| 1 | `open62541-v1.5.11/CHANGES.md` | 8,367 | 195 | `82c8a54e40f6ac53` |
| 2 | `open62541-v1.5.11/FEATURES.md` | 7,354 | 115 | `6d5bb418fc8aa7ac` |
| 3 | `open62541-v1.5.11/LICENSE` | 16,726 | 373 | `fab3dd6bdab226f1` |
| 4 | `open62541-v1.5.11/README.md` | 11,130 | 179 | `e3d1912e58567a02` |
| 5 | `open62541-v1.5.11/SECURITY.md` | 3,423 | 75 | `0e3bb0c981e29ddb` |
| 6 | `open62541-v1.5.11/arch/README.md` | 4,061 | 84 | `d80c1c6d0c0f80a0` |
| 7 | `open62541-v1.5.11/arch/posix/eventloop_posix.h` | 14,827 | 505 | `b17f5f6f962722c2` |
| 8 | `open62541-v1.5.11/arch/posix/eventloop_posix_tcp.c` | 50,628 | 1,267 | `67fd2d17c1cc9c99` |
| 9 | `open62541-v1.5.11/doc/security/authentication.rst` | 2,281 | 62 | `da2d51bea61f2b39` |
| 10 | `open62541-v1.5.11/doc/security/backends.rst` | 2,923 | 76 | `13107b7d438772c8` |
| 11 | `open62541-v1.5.11/doc/security/certificates.rst` | 3,231 | 94 | `8c3bf7893ea6c3da` |
| 12 | `open62541-v1.5.11/doc/security/ecc.rst` | 5,584 | 158 | `6c889fc27c226b3c` |
| 13 | `open62541-v1.5.11/doc/security/index.rst` | 1,423 | 39 | `5401f75739fc8151` |
| 14 | `open62541-v1.5.11/doc/security/policies.rst` | 2,504 | 71 | `2fe53e0093825a30` |
| 15 | `open62541-v1.5.11/include/open62541/client.h` | 38,751 | 861 | `7347f318529c6a9a` |
| 16 | `open62541-v1.5.11/include/open62541/common.h` | 18,515 | 453 | `37490b73a396b0d9` |
| 17 | `open62541-v1.5.11/include/open62541/config.h.in` | 23,166 | 740 | `0f57cfd5c8ad94d3` |
| 18 | `open62541-v1.5.11/include/open62541/plugin/accesscontrol.h` | 7,353 | 150 | `d5ce3d7118dc8130` |
| 19 | `open62541-v1.5.11/include/open62541/plugin/certificategroup.h` | 6,320 | 147 | `153a0dc28c4919d1` |
| 20 | `open62541-v1.5.11/include/open62541/plugin/eventloop.h` | 40,639 | 997 | `e53781f1c7f43e7e` |
| 21 | `open62541-v1.5.11/include/open62541/plugin/log.h` | 4,657 | 166 | `9d3411a180675e53` |
| 22 | `open62541-v1.5.11/include/open62541/plugin/securitypolicy.h` | 26,494 | 534 | `81f8dadc7ea6b93e` |
| 23 | `open62541-v1.5.11/include/open62541/server.h` | 112,753 | 2,473 | `a282aef1b96e8306` |
| 24 | `open62541-v1.5.11/include/open62541/types.h` | 54,867 | 1,496 | `457c295a733451e8` |
| 25 | `open62541-v1.5.11/include/open62541/util.h` | 20,651 | 555 | `3ad7f29b98d0704c` |
| 26 | `open62541-v1.5.11/plugins/crypto/mbedtls/certificategroup.c` | 44,149 | 1,192 | `43a3e5eb704fedbc` |
| 27 | `open62541-v1.5.11/plugins/crypto/mbedtls/create_certificate.c` | 24,881 | 666 | `d0f524fb3e9f782f` |
| 28 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_aes128sha256rsaoaep.c` | 37,644 | 885 | `b537788c1033c335` |
| 29 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_aes256sha256rsapss.c` | 42,434 | 999 | `300bbb4f0c15f4de` |
| 30 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_basic128rsa15.c` | 36,858 | 901 | `73ae698bfa38b570` |
| 31 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_basic256.c` | 33,251 | 813 | `ee844ec1876576b8` |
| 32 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_basic256sha256.c` | 36,638 | 887 | `18994214adf60643` |
| 33 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_common.c` | 51,377 | 1,378 | `652ffb5a223d5c02` |
| 34 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_common.h` | 8,658 | 219 | `4ea0d1e48121d4dd` |
| 35 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_eccbrainpoolp256r1.c` | 31,052 | 711 | `23afec9dda6b12ee` |
| 36 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_eccbrainpoolp384r1.c` | 30,258 | 692 | `1f1ec902df2c016a` |
| 37 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_eccnistp256.c` | 29,962 | 711 | `334bb0c87a13c3df` |
| 38 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_eccnistp384.c` | 29,168 | 692 | `33215de85b72c713` |
| 39 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_pubsub_aes128ctr.c` | 13,846 | 358 | `4ce070b40ed262ba` |
| 40 | `open62541-v1.5.11/plugins/crypto/mbedtls/securitypolicy_pubsub_aes256ctr.c` | 13,835 | 356 | `3367f03f6dac2196` |
| 41 | `open62541-v1.5.11/plugins/crypto/openssl/certificategroup.c` | 42,121 | 1,182 | `71ef32fd0b4ea194` |
| 42 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_aes128sha256rsaoaep.c` | 28,909 | 660 | `cd218453dfd8c75a` |
| 43 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_aes256sha256rsapss.c` | 30,883 | 706 | `2aefe00efd5325cf` |
| 44 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_basic128rsa15.c` | 27,094 | 638 | `b489746ebc0f01dd` |
| 45 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_basic256.c` | 25,914 | 627 | `f8acbcda264e94bc` |
| 46 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_basic256sha256.c` | 27,165 | 653 | `a45c3b0e7a336014` |
| 47 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_common.c` | 101,547 | 3,030 | `0849498ff1eda970` |
| 48 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_common.h` | 13,805 | 364 | `ac4485ec0fe6c570` |
| 49 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_eccbrainpoolp256r1.c` | 25,666 | 579 | `b59126d22d9a2c98` |
| 50 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_eccbrainpoolp384r1.c` | 25,666 | 579 | `a3c690de490bd941` |
| 51 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_ecccurve25519.c` | 29,890 | 743 | `9aa450a876baef13` |
| 52 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_ecccurve448.c` | 28,494 | 733 | `cced4d7d0db1d728` |
| 53 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_eccnistp256.c` | 25,861 | 601 | `fcd13784aabc954f` |
| 54 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_eccnistp256_aesgcm.c` | 35,218 | 815 | `1c6703446d41daa0` |
| 55 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_eccnistp256_chachapoly.c` | 36,000 | 815 | `716718b32026fc49` |
| 56 | `open62541-v1.5.11/plugins/crypto/openssl/securitypolicy_eccnistp384.c` | 24,032 | 562 | `cedf92f5b45fc31d` |
| 57 | `open62541-v1.5.11/plugins/crypto/ua_certificategroup_filestore.c` | 29,042 | 801 | `f734b2aa03451f62` |
| 58 | `open62541-v1.5.11/plugins/crypto/ua_certificategroup_none.c` | 3,169 | 94 | `924640e394b6ff0f` |
| 59 | `open62541-v1.5.11/plugins/crypto/ua_filestore_common.c` | 2,439 | 81 | `f80937503a5469fa` |
| 60 | `open62541-v1.5.11/plugins/crypto/ua_filestore_common.h` | 917 | 31 | `191e17b8059fb100` |
| 61 | `open62541-v1.5.11/plugins/crypto/ua_securitypolicy_filestore.c` | 29,107 | 724 | `a68fa6ba2e2407c6` |
| 62 | `open62541-v1.5.11/plugins/crypto/ua_securitypolicy_none.c` | 8,265 | 238 | `8c9c34c8c3208dfb` |
| 63 | `open62541-v1.5.11/plugins/ua_accesscontrol_default.c` | 23,799 | 547 | `6cb43d2a3bf705f4` |
| 64 | `open62541-v1.5.11/plugins/ua_config_default.c` | 97,565 | 2,384 | `611f803ae44805d3` |
| 65 | `open62541-v1.5.11/plugins/ua_config_json.c` | 53,484 | 1,196 | `e16eecca1673f68b` |
| 66 | `open62541-v1.5.11/src/client/ua_client.c` | 62,816 | 1,621 | `f55b0e6d712888ea` |
| 67 | `open62541-v1.5.11/src/client/ua_client_connect.c` | 128,198 | 3,036 | `bb3d77b67e6caca0` |
| 68 | `open62541-v1.5.11/src/client/ua_client_internal.h` | 10,125 | 276 | `dc5e01513f452080` |
| 69 | `open62541-v1.5.11/src/client/ua_client_util.c` | 10,142 | 277 | `9e92b6df64b796a9` |
| 70 | `open62541-v1.5.11/src/server/ua_server.c` | 56,620 | 1,517 | `c71eb7e909ba8b46` |
| 71 | `open62541-v1.5.11/src/server/ua_server_binary.c` | 63,460 | 1,557 | `9b736022e7db368f` |
| 72 | `open62541-v1.5.11/src/server/ua_server_config.c` | 3,552 | 110 | `9da0dea5f4323981` |
| 73 | `open62541-v1.5.11/src/server/ua_server_internal.h` | 37,524 | 970 | `2847701a1db3554e` |
| 74 | `open62541-v1.5.11/src/server/ua_server_utils.c` | 25,585 | 652 | `12e7052316cfe927` |
| 75 | `open62541-v1.5.11/src/server/ua_services.c` | 20,511 | 378 | `fd5efadd707239e2` |
| 76 | `open62541-v1.5.11/src/server/ua_services.h` | 9,776 | 271 | `f0e927486bf741b4` |
| 77 | `open62541-v1.5.11/src/server/ua_services_attribute.c` | 101,170 | 2,456 | `41f3fee132f3127b` |
| 78 | `open62541-v1.5.11/src/server/ua_services_discovery.c` | 36,431 | 853 | `ef2c2a034a7a95bf` |
| 79 | `open62541-v1.5.11/src/server/ua_services_nodemanagement.c` | 133,748 | 3,198 | `856c2b7b5c67578b` |
| 80 | `open62541-v1.5.11/src/server/ua_services_securechannel.c` | 13,927 | 290 | `2b67ee86efc9e34b` |
| 81 | `open62541-v1.5.11/src/server/ua_services_session.c` | 68,237 | 1,503 | `36622b09c242d718` |
| 82 | `open62541-v1.5.11/src/server/ua_session.c` | 14,852 | 431 | `d885429342709c74` |
| 83 | `open62541-v1.5.11/src/server/ua_session.h` | 7,649 | 199 | `0aee1d70ed5baaff` |
| 84 | `open62541-v1.5.11/src/ua_securechannel.c` | 45,458 | 1,118 | `69e54a745b83c168` |
| 85 | `open62541-v1.5.11/src/ua_securechannel.h` | 21,600 | 505 | `824376932dc5935a` |
| 86 | `open62541-v1.5.11/src/ua_securechannel_crypto.c` | 54,158 | 1,159 | `4fc1893d22002c5b` |
| 87 | `open62541-v1.5.11/src/ua_types.c` | 103,590 | 3,090 | `0f825f38435efe82` |
| 88 | `open62541-v1.5.11/src/ua_types_definition.c` | 24,816 | 641 | `024d369bda647c95` |
| 89 | `open62541-v1.5.11/src/ua_types_encoding_binary.c` | 75,406 | 2,066 | `fc5315403cb68845` |
| 90 | `open62541-v1.5.11/src/ua_types_encoding_binary.h` | 5,021 | 112 | `7a910a34bfd71ab4` |

说明：

- 行数按 LF 分行统计；本批归档文件无回车字节。完整 SHA-256 以 `SHA256SUMS.txt` 为准，表中只列前 16 位便于快速核对。
- 原文版权头与 `LICENSE` 保留原样；部分插件源文件头声明 CC0-1.0。引用或再分发请遵守适用许可与文件头声明。
- 本目录 `README.md` 由项目自行补写（许可 MIT），不在 `SHA256SUMS.txt` 中。

<!-- kb-navigation:start -->

- [open62541-v1.5.11/](open62541-v1.5.11/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
