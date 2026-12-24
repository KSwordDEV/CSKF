# mbedTLS 上游原文说明（mbedtls-4.3.0）

本页说明 mbedTLS 上游仓库在固定标签 `mbedtls-4.3.0` 下的元数据、仓库规模、归档取舍、90 个归档文件完整清单、SHA-256 清单、禁用行登记与静态阅读边界。所有结论来自 Git 对象库与归档文本的静态阅读，未安装、未编译、未启动或执行 Mbed TLS、PSA 密码实现、CMake、Python、Perl、编译器、测试或任何脚本，未执行握手、证书校验、模糊测试或网络探测，全部结论未执行、未实测。

## 固定上游、标签与提交元数据

- 上游仓库：<https://github.com/Mbed-TLS/mbedtls>。
- 固定标签：`mbedtls-4.3.0`，类型为 annotated tag，标签对象 `6a62c61ac6fd6f5b700fdb6248d8e0cabd7e14fe`。
- 标签者：`Minos Galanakis <minos.galanakis@arm.com>`。
- 标签时间戳：`1794476907 +0000`，即 `2026-11-12T09:48:27Z`。
- 标签消息：`Mbed TLS 4.3.0`；标签对象没有签名块，签名未验证。
- 同一提交另有 annotated tag `v4.3.0`，标签对象 `7ad5d99db40801b48b4e2b713d567d40d34ff7c8`，标签者、标签时间与消息相同。
- 解引用提交：`eafb4a72592addfd5ba1326caad2f3e9adef49ad`。
- 提交树：`cae6d0d3656b5eaebdd771b13968ba7c9cd5817d`；父提交：`0f8fb39d830576d4df4c7edce311a4f05e02531f`。
- 作者：`Minos Galanakis <minos.galanakis@arm.com>`，作者时间 `1793810723 +0000`，即 `2026-11-04T16:45:23Z`。
- 提交者：`Minos Galanakis <minos.galanakis@arm.com>`，提交时间 `1794266728 +0000`，即 `2026-11-09T23:25:28Z`。
- 提交主题：`ChangeLog: Added CVEs and attributions`；正文：`Signed-off-by: Minos Galanakis <minos.galanakis@arm.com>`；提交对象没有签名块，提交签名未验证。
- 取得与归档日期：2026-12-23。

### 版本声明与许可文件

- `include/mbedtls/build_info.h` L29-31 定义 `MBEDTLS_VERSION_MAJOR` 为 4、`MBEDTLS_VERSION_MINOR` 为 3、`MBEDTLS_VERSION_PATCH` 为 0，L38 定义 `MBEDTLS_VERSION_NUMBER` 为 `0x04030000`；`CMakeLists.txt` L40-43 同样声明 4.3.0 与库 SOVERSION；`ChangeLog` L3 声明 `= Mbed TLS 4.3.0 branch released 2026-11-16`。
- `LICENSE` 为归档根目录许可文件，共 553 行、29,852 字节；第 1 行原文为 `Mbed TLS files are provided under a dual [Apache-2.0](https://spdx.org/licenses/Apache-2.0.html)`，L1-4 声明双许可 Apache-2.0 OR GPL-2.0-or-later，用户可自行选择其一，后续附两份许可全文；`README.md` L241-244 作相同声明。归档按原始字节保存该文件，未作改写，也不在此作法律解释。
- 仓库根 `.gitmodules` L1-6 声明两个子模块：`framework` 路径 `framework`，URL 为 `https://github.com/Mbed-TLS/mbedtls-framework`，gitlink 为 `ced31491c5ec907a6be533512f19dc1779230ac1`；`tf-psa-crypto` 路径 `tf-psa-crypto`，URL 为 `https://github.com/Mbed-TLS/TF-PSA-Crypto.git`，gitlink 为 `1161f3fc92b07e4d9f88a80ea735891de20308a7`。

## 仓库全树统计

固定提交树共有 333 个树条目：331 个 blob、2 个 gitlink（类型 `commit`）；mode 分布为 `100644` 294 个、`100755` 37 个、`160000` 2 个。331 个 blob 合计 8,510,307 字节，其中可解码为 UTF-8 的文本按 `splitlines()` 统计共 163,122 行。

| 统计项 | 数量 | 说明 |
| --- | --- | --- |
| 树条目总数 | 333 | 含 331 个 blob 与 2 个 gitlink |
| blob 总字节 | 8,510,307 | 全部 blob 原始字节 |
| UTF-8 文本行数 | 163,122 | 对可解码文本按 `splitlines()` 统计 |
| 含 CR 文件 | 8 | 4 个 fuzz 语料与 4 个模板/脚本，未选入归档 |
| 空文件 | 0 | 全树无空 blob |
| 非 UTF-8 文件 | 4 | `programs/fuzz/corpuses/{client,dtlsclient,dtlsserver,server}` |
| 无末尾换行文件 | 0 | 全树统计为 0 |
| 不小于 5 MB 文件 | 0 | 无超大文件 |
| 合规候选 | 323 | 331 个 blob 扣除 4 个非 UTF-8 与另 4 个含 CR 的文件 |
| 未选候选 | 233 | 合规候选 323 个减去归档 90 个 |

含 CR 的 8 个文件为 `programs/fuzz/corpuses/client`、`programs/fuzz/corpuses/dtlsclient`、`programs/fuzz/corpuses/dtlsserver`、`programs/fuzz/corpuses/server`、`scripts/data_files/vs2017-app-template.vcxproj`、`scripts/data_files/vs2017-main-template.vcxproj`、`scripts/data_files/vs2017-sln-template.sln`、`scripts/make_generated_files.bat`；其中前 4 个同时为非 UTF-8，均未进入归档。

### 全树目录分布

| 目录 | 条目数 | 字节数 | 行数 |
| --- | --- | --- | --- |
| (root) | 22 | 484,721 | 9,110 |
| `.github/` | 4 | 3,170 | 102 |
| `3rdparty/` | 1 | 10 | 1 |
| `ChangeLog.d/` | 1 | 3,428 | 91 |
| `cmake/` | 1 | 74 | 3 |
| `configs/` | 14 | 18,967 | 590 |
| `docs/` | 20 | 145,013 | 3,184 |
| `doxygen/` | 8 | 12,185 | 317 |
| `include/` | 22 | 510,542 | 11,572 |
| `library/` | 50 | 1,870,006 | 53,979 |
| `pkgconfig/` | 6 | 3,161 | 86 |
| `programs/` | 71 | 684,986 | 19,626 |
| `scripts/` | 33 | 139,265 | 3,837 |
| `tests/` | 80 | 4,634,779 | 60,624 |
| 合计 | 333 | 8,510,307 | 163,122 |

### 选取原则与排除范围

归档覆盖 TLS 状态机与记录层、TLS 1.2/1.3 客户端与服务端、密钥派生与密码套件、会话缓存/票据/DTLS Cookie、X.509 CRT/CRL/CSR 解析与链验证、X.509 写入与 PKCS#7、MPS 与网络适配、配置样例、示例程序/诊断/模糊入口、关键测试函数以及构建、许可、安全和架构文档，共 90 个文件。选取时排除所有含 CR、非 UTF-8、空文件、超大文件与路径字面不合规的树条目，并按目录控制体量：`tests/` 只保留 7 个代表性测试函数/脚本/辅助头，`scripts/` 与 `.github/` 未归档，`docs/` 只选 6 篇与 TLS/恢复/测试/PSA 限制直接相关的文档，`programs/` 只选 13 个核心示例、诊断与模糊入口。

| 目录 | 全树条目 | 已归档 | 未归档 | 未归档原因 |
| --- | --- | --- | --- | --- |
| (root) | 22 | 9 | 13 | 未选 `.gitignore`、`.gitattributes`、`CONTRIBUTING.md`、`dco.txt` 等元数据/贡献文件 |
| .github | 4 | 0 | 4 | CI 工作流与模板，不含 TLS/X.509 核心实现 |
| 3rdparty | 1 | 0 | 1 | 仅占位文件，无实质内容 |
| ChangeLog.d | 1 | 0 | 1 | 发布说明碎片，变更记录已由 `ChangeLog` 覆盖 |
| cmake | 1 | 0 | 1 | CMake 辅助模块，未纳入静态阅读范围 |
| configs | 14 | 5 | 9 | 其余 9 个配置样例与对应加密配置未选 |
| docs | 20 | 6 | 14 | 其余 14 篇文档（含测试文档与历史说明）未选 |
| doxygen | 8 | 0 | 8 | Doxygen 输入配置与示例，非运行时逻辑 |
| include | 22 | 16 | 6 | 其余 6 个公共头（PK、密码、平台、ASN.1、CTR-DRBG 等）未选 |
| library | 50 | 34 | 16 | 其余 16 个实现文件（PK/ASN.1/平台/PSA 对接/旧模块等）未选 |
| pkgconfig | 6 | 0 | 6 | pkg-config 模板，非运行时逻辑 |
| programs | 71 | 13 | 58 | 其余 58 个程序与辅助源码未选，仅保留核心入口 |
| scripts | 33 | 0 | 33 | 生成脚本、编码/格式工具与数据脚本，非协议核心 |
| tests | 80 | 7 | 73 | 其余 73 个测试套件、脚本与语料体量大且非核心，仅保留代表性函数与运行脚本 |
| 合计 | 333 | 90 | 243 | 含 2 个未检出 gitlink；合规候选未选 233 个 |

两个 gitlink 未检出、未归档：`tf-psa-crypto` 指向提交 `1161f3fc92b07e4d9f88a80ea735891de20308a7`，未读取其任何文件；`framework` 指向提交 `ced31491c5ec907a6be533512f19dc1779230ac1`，未读取其任何文件。未联网执行子模块初始化，也未修改或清理只读克隆。**PSA 底层密码原语未归档；TLS/X.509 核心在 `library/` 中。** 因此本专题只对 `library/` 中已归档的 TLS/X.509 逻辑及公共头、程序、测试文本作静态阅读，不对 PSA 底层算法实现、框架测试工具或子模块构建文件作结论。

## 归档体量与分组

归档 90 个文件，共 3,802,605 字节、99,436 行，单文件最大为 `ChangeLog`（370,240 字节、6,689 行）。90 个文件全部为合法 UTF-8、无 BOM、LF 换行、无 CR、非空、小于 5 MB、全部有末尾换行。分组体量如下：

| 分组 | 文件数 | 字节数 | 行数 | 主要内容 |
| --- | --- | --- | --- | --- |
| A. 根目录、许可与版本元数据 | 9 | 460,935 | 8,491 | 根目录许可、版本、安全政策、变更日志、构建入口与子模块声明 |
| B. 公共头与 TLS/X.509/PKCS7 接口 | 16 | 489,999 | 11,013 | SSL、X.509、PKCS#7、配置与错误/调试公共头 |
| C. 架构、迁移与测试文档 | 6 | 92,423 | 1,894 | TLS 1.3 架构、认证恢复、早期数据、迁移与测试/PSA 限制文档 |
| D. TLS 记录层、状态机与 1.2/1.3 核心 | 17 | 1,411,066 | 40,168 | TLS 记录层、握手状态机、TLS 1.2/1.3 双端、密钥调度、缓存、票据与 Cookie |
| E. MPS、网络与 X.509/PKCS7 实现 | 17 | 390,892 | 11,908 | MPS 缓冲/跟踪、网络适配、X.509 解析校验写入与 PKCS#7 实现 |
| F. 配置样例 | 5 | 8,189 | 248 | 配置样例与说明 |
| G. 程序入口、诊断工具与模糊入口 | 13 | 448,202 | 12,298 | 示例 TLS/X.509 程序、上下文诊断、pem2der 与模糊入口 |
| H. 测试套件与脚本 | 7 | 500,899 | 13,416 | 测试套件函数、测试运行脚本与 SSL 测试辅助头 |
| 合计 | 90 | 3,802,605 | 99,436 | 8 组共 90 个归档文件 |

## 完整归档文件清单

以下路径均相对于归档根目录 `mbedtls-4.3.0/`；字节数与行数来自归档原始字节及 `splitlines()`，与 `SHA256SUMS.txt` 中对应条目一致。

### A. 根目录、许可与版本元数据

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `LICENSE` | 29,852 | 553 |
| `README.md` | 14,703 | 256 |
| `ChangeLog` | 370,240 | 6,689 |
| `SECURITY.md` | 7,216 | 149 |
| `BRANCHES.md` | 4,978 | 96 |
| `BUGS.md` | 926 | 20 |
| `SUPPORT.md` | 680 | 16 |
| `CMakeLists.txt` | 32,142 | 706 |
| `.gitmodules` | 198 | 6 |

小计：9 个文件、460,935 字节、8,491 行。

### B. 公共头与 TLS/X.509/PKCS7 接口

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `include/mbedtls/build_info.h` | 2,714 | 93 |
| `include/mbedtls/version.h` | 1,878 | 69 |
| `include/mbedtls/mbedtls_config.h` | 38,015 | 1,189 |
| `include/mbedtls/ssl.h` | 280,462 | 5,837 |
| `include/mbedtls/ssl_ciphersuites.h` | 13,366 | 303 |
| `include/mbedtls/ssl_cache.h` | 6,112 | 187 |
| `include/mbedtls/ssl_ticket.h` | 7,054 | 186 |
| `include/mbedtls/ssl_cookie.h` | 2,558 | 90 |
| `include/mbedtls/x509.h` | 22,234 | 532 |
| `include/mbedtls/x509_crt.h` | 59,291 | 1,246 |
| `include/mbedtls/x509_crl.h` | 6,671 | 192 |
| `include/mbedtls/x509_csr.h` | 13,715 | 368 |
| `include/mbedtls/pkcs7.h` | 10,265 | 250 |
| `include/mbedtls/oid.h` | 20,704 | 312 |
| `include/mbedtls/debug.h` | 4,057 | 120 |
| `include/mbedtls/error.h` | 903 | 39 |

小计：16 个文件、489,999 字节、11,013 行。

### C. 架构、迁移与测试文档

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `docs/architecture/authentication-and-resumption.md` | 13,982 | 250 |
| `docs/architecture/tls13-support.md` | 18,831 | 428 |
| `docs/tls13-early-data.md` | 5,804 | 192 |
| `docs/4.0-migration-guide.md` | 35,463 | 622 |
| `docs/architecture/testing/test-framework.md` | 3,963 | 64 |
| `docs/architecture/psa-migration/psa-limitations.md` | 14,380 | 338 |

小计：6 个文件、92,423 字节、1,894 行。

### D. TLS 记录层、状态机与 1.2/1.3 核心

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `library/ssl_misc.h` | 115,106 | 2,925 |
| `library/ssl_msg.c` | 225,584 | 6,275 |
| `library/ssl_tls.c` | 304,467 | 9,176 |
| `library/ssl_tls12_client.c` | 110,545 | 3,064 |
| `library/ssl_tls12_server.c` | 130,479 | 3,665 |
| `library/ssl_tls13_client.c` | 109,826 | 3,223 |
| `library/ssl_tls13_server.c` | 138,582 | 3,908 |
| `library/ssl_tls13_generic.c` | 62,094 | 1,778 |
| `library/ssl_tls13_keys.c` | 67,592 | 1,956 |
| `library/ssl_tls13_keys.h` | 29,948 | 679 |
| `library/ssl_client.c` | 34,633 | 1,017 |
| `library/ssl_ciphersuites.c` | 39,227 | 996 |
| `library/ssl_ciphersuites_internal.h` | 3,355 | 108 |
| `library/ssl_cache.c` | 10,798 | 409 |
| `library/ssl_ticket.c` | 13,119 | 453 |
| `library/ssl_cookie.c` | 6,820 | 251 |
| `library/debug.c` | 8,891 | 285 |

小计：17 个文件、1,411,066 字节、40,168 行。

### E. MPS、网络与 X.509/PKCS7 实现

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `library/mps_reader.c` | 19,420 | 538 |
| `library/mps_reader.h` | 16,990 | 366 |
| `library/mps_common.h` | 7,273 | 181 |
| `library/mps_trace.c` | 2,272 | 112 |
| `library/net_sockets.c` | 17,631 | 684 |
| `library/x509.c` | 59,544 | 1,853 |
| `library/x509_crt.c` | 108,077 | 3,389 |
| `library/x509_crl.c` | 20,595 | 700 |
| `library/x509_csr.c` | 20,121 | 642 |
| `library/x509_internal.h` | 4,598 | 95 |
| `library/x509_oid.c` | 22,379 | 603 |
| `library/x509_create.c` | 25,014 | 747 |
| `library/x509write.c` | 6,907 | 171 |
| `library/x509write_crt.c` | 23,420 | 637 |
| `library/x509write_csr.c` | 10,210 | 317 |
| `library/pkcs7.c` | 23,282 | 784 |
| `library/mps_error.h` | 3,159 | 89 |

小计：17 个文件、390,892 字节、11,908 行。

### F. 配置样例

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `configs/README.txt` | 1,309 | 28 |
| `configs/config-ccm-psk-tls1_2.h` | 1,827 | 58 |
| `configs/config-ccm-psk-dtls1_2.h` | 2,207 | 66 |
| `configs/config-suite-b.h` | 1,675 | 53 |
| `configs/config-thread.h` | 1,171 | 43 |

小计：5 个文件、8,189 字节、248 行。

### G. 程序入口、诊断工具与模糊入口

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `programs/README.md` | 4,682 | 60 |
| `programs/ssl/ssl_client2.c` | 128,097 | 3,301 |
| `programs/ssl/ssl_server2.c` | 166,529 | 4,381 |
| `programs/ssl/ssl_context_info.c` | 31,320 | 994 |
| `programs/ssl/dtls_client.c` | 8,790 | 317 |
| `programs/ssl/dtls_server.c` | 10,903 | 387 |
| `programs/x509/cert_app.c` | 13,948 | 435 |
| `programs/x509/cert_write.c` | 42,255 | 1,085 |
| `programs/x509/cert_req.c` | 21,561 | 575 |
| `programs/x509/crl_app.c` | 3,018 | 128 |
| `programs/util/pem2der.c` | 5,925 | 274 |
| `programs/fuzz/fuzz_client.c` | 4,888 | 169 |
| `programs/fuzz/fuzz_server.c` | 6,286 | 192 |

小计：13 个文件、448,202 字节、12,298 行。

### H. 测试套件与脚本

| 路径 | 字节 | 行数 |
| --- | --- | --- |
| `tests/suites/test_suite_ssl.function` | 366,581 | 9,375 |
| `tests/suites/test_suite_x509parse.function` | 55,688 | 1,857 |
| `tests/suites/test_suite_x509write.function` | 24,869 | 691 |
| `tests/suites/test_suite_ssl_decrypt.function` | 11,483 | 314 |
| `tests/suites/test_suite_pkcs7.function` | 6,417 | 229 |
| `tests/scripts/run-test-suites.pl` | 5,033 | 165 |
| `tests/include/test/ssl_helpers.h` | 30,828 | 785 |

小计：7 个文件、500,899 字节、13,416 行。

总计：90 个文件、3,802,605 字节、99,436 行。

## SHA-256 清单说明

`上游原文/SHA256SUMS.txt` 共 90 行、9,456 字节，自身 SHA-256 为 `bc8120a60a7ae9661efb4138479209affaddb30ab685062c03d565806628e869`。每行格式为 64 位小写十六进制摘要、两个空格、相对 `上游原文/` 的路径，路径前缀统一为 `mbedtls-4.3.0/`；全部路径按码点排序，不包含 `上游原文/README.md` 与 `SHA256SUMS.txt` 自身。首行逐字为 `b380594c1a9ddedd2a43f1546a4c6c29d8ead40ca6d2fe81472feee9dd5a6014  mbedtls-4.3.0/.gitmodules`；末行逐字为 `79d37670e37b14297d0affc65fda67c53165717258d77cf8a9a8d03e6a245278  mbedtls-4.3.0/tests/suites/test_suite_x509write.function`。

清单文件本身为 UTF-8 无 BOM、LF 换行、无 CR、末尾有换行。在 `上游原文/` 目录下运行 `sha256sum -c SHA256SUMS.txt`（或等价工具）可逐行校验 90 个归档文件；每个摘要对应一个归档文件的原始字节。

## 禁用行登记

归档中有 7 个文件共 12 行含上游自带的禁用语汇（这些字面量同时也是本专题自写文档的禁用字面量，故不在本页复述）。归档保留这些文件的原始字节未删改；五篇注释的 100 处节选与全部自写文档均已避开对应行，讲解也未引用原词。逐文件登记如下（行号相对归档根目录 `mbedtls-4.3.0/`，1-based）：

- `library/mps_error.h`：L16（1 行）
- `library/pkcs7.c`：L709（1 行）
- `library/ssl_misc.h`：L1353（1 行）
- `library/ssl_tls.c`：L2884、L9139（2 行）
- `library/ssl_tls13_keys.c`：L1155、L1427、L1436、L1687、L1696（5 行）
- `library/ssl_tls13_server.c`：L3393（1 行）
- `tests/suites/test_suite_ssl.function`：L8715（1 行）

所有 90 个归档路径均已按 7 个禁用字面量逐字检索，未发现路径包含禁用字面量；含禁用内容的未选文件（例如测试数据、脚本、文档与变更说明）未进入归档，本页不逐一复述其内容。

## 无末尾换行与编码说明

- 归档 90 个文件的“无末尾换行”数量为 0：全部以 LF 结尾，逐文件字节与固定提交 blob 完全一致。
- 全树统计中“无末尾换行”数量同样为 0；4 个非 UTF-8 fuzz 语料与 8 个含 CR 文件均在归档前排除，归档中 CR 数量为 0、BOM 数量为 0、空文件数量为 0、非 UTF-8 数量为 0。
- 归档 90 个文件全部小于 5 MB，最大文件 `ChangeLog` 为 370,240 字节。

## 取得方式与校验

2026-12-23 从固定标签 `mbedtls-4.3.0` 对应的只读克隆对象库读取：先以 `git cat-file -t refs/tags/mbedtls-4.3.0` 确认为 annotated tag，再读取标签对象与解引用提交对象核对 tagger、时间、消息、tree、parent、作者、提交者与主题；以 `git ls-tree -r -z HEAD` 枚举全树 333 个条目。归档时只选取 90 个 blob，使用 `git cat-file blob HEAD:<路径>` 直接读取对象库原始字节并以二进制写入 `上游原文/mbedtls-4.3.0/<路径>`，不经过工作区换行转换。

逐文件校验包含两项：按 Git 规则计算 `sha1("blob " + 长度 + "\0" + 原始字节)` 并与树中 blob SHA-1 全部比对一致；按原始字节计算 SHA-256 并写入 `SHA256SUMS.txt`，90 行全部与实际文件一致。归档文件数、字节数与行数核对为 90 个、3,802,605 字节、99,436 行。过程中未修改 `sub_mbedtls` 的引用、索引或工作区，未检出或初始化任何子模块，未访问外部网站、公告或 CVE 页面，未验证标签或提交签名，未构建、运行、测试或探测任何代码。

## 静态边界声明

本专题全部结论来自固定提交的静态阅读、文本统计与哈希计算；未安装、未编译、未启动或执行 Mbed TLS、PSA 密码实现、示例程序、诊断工具、CMake、Python、Perl、编译器、测试或任何依赖；未执行任何握手、0-RTT、证书解析、链验证、记录解密、模糊测试、CLI 调用或网络探测；全部行为判断未执行、未实测。

<!-- kb-navigation:start -->

- [mbedtls-4.3.0/](mbedtls-4.3.0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
