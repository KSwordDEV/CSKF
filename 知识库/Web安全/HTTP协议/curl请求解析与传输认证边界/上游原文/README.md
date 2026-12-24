# 上游原文说明：curl 8.24.0

本目录保存从 `curl` 上游固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 curl、libcurl、OpenSSL、GnuTLS、Schannel、任何依赖、构建工具、测试或网络探测，未运行任何传输、代理、认证、TLS 握手或模糊测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：<https://github.com/curl/curl>
- 固定标签：`curl-8_24_0`（annotated tag，`git cat-file -t curl-8_24_0` 返回 `tag`）
- 标签对象：`c380a273054602bca11c99541e31e14b8570a5e4`
- 标签者：`Daniel Stenberg <daniel@haxx.se>`
- 标签时间：时间戳 `1796798762 +0100`（2026-12-09T05:46:02Z）
- 标签消息：`8.24.0`，附 `-----BEGIN PGP SIGNATURE-----` 签名文本；本专题未验证签名
- 解引用提交：`e84766b621302deca6061aa5687a24e73bfaabbe`
- 提交树：`8a1a8265e925d904e0e81dff2e9810d783568820`；父提交：`8f513607da44702d3eda16d2ba4f237b711f2caf`
- 提交作者与作者时间：`Daniel Stenberg <daniel@haxx.se>`，`1796798715 +0100`（2026-12-09T05:45:15Z）
- 提交者与提交时间：`Daniel Stenberg <daniel@haxx.se>`，`1796798715 +0100`（2026-12-09T05:45:15Z）
- 提交消息：`RELEASE-NOTES: synced`、`curl 8.24.0 release`（两行，附 PGP 签名文本；本专题未验证签名）
- 取得与归档日期：2026-12-23
- 版本声明：`include/curl/curlver.h` L35 定义 `LIBCURL_VERSION "8.24.0-DEV"`，L39-41 定义 `LIBCURL_VERSION_MAJOR 8`、`LIBCURL_VERSION_MINOR 24`、`LIBCURL_VERSION_PATCH 0`，L60 定义 `LIBCURL_VERSION_NUM 0x081800`，L71 定义 `LIBCURL_TIMESTAMP "[unreleased]"`；固定提交的标签与提交主题声明 8.24.0 发布，而版本头仍保留开发版文本，本专题如实记录两者并存，不推断原因
- 许可：`README.md` L27-28 声明 curl 使用 MIT 风格许可，L9-12 列出支持的协议，L55-58 给出安全问题私有报告渠道；`COPYING`（22 行、1,088 字节）为 curl 的 MIT 风格许可全文，版权行为 `Copyright (c) 1996 - 2026, Daniel Stenberg, <daniel@haxx.se>, et al.`；`LICENSES/curl.txt`（22 行、1,075 字节）、`LICENSES/BSD-4-Clause-UC.txt`（33 行、1,792 字节）与 `LICENSES/ISC.txt`（12 行、730 字节）按原始字节归档；`CHANGES.md`（12 行、437 字节）说明发布包查看 `RELEASE-NOTES`、Git 检出参考在线变更日志，本专题未访问在线页面

## 选取与排除

固定提交下仓库对象树共 4,641 个条目，全部是 blob 文件、0 个 gitlink。按“无 CR、非空、小于 5 MB”筛选后的合规候选为 4,641 个，本目录归档其中 90 个文件，按主题分为五组：根目录、许可、文档与公共头（21 个）；URL、HTTP、Cookie 与认证（28 个）；TLS、证书与主机名校验（11 个）；连接、代理、超时、限流、错误与清理（22 个）；CLI 工具与配置（8 个）。选取原则是覆盖从 URL 输入到请求构造、认证、TLS、代理、连接复用、资源限制、清理与命令行工具的完整文本链路，并保留 `COPYING` 与 `LICENSES/` 三份文本；未归档整仓、未检出 Git 历史与其它分支。未选中的 4,551 个路径按顶层分布为：`tests/` 2,804 个，`docs/` 1,072 个，`lib/` 332 个，`src/` 88 个，`projects/` 74 个，`.github/` 55 个，`scripts/` 41 个，`CMake/` 31 个，根目录 21 个，`m4/` 21 个，`include/` 12 个。未复制的测试语料、其他文档、其他协议与后端实现、构建系统与平台工程文件不参与本专题的行号核对，因此涉及它们的结论仅按已归档文件中的引用说明，不外推为全仓实现细节。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 根目录、许可、文档与公共头 | 21 | 298863 | 8425 |
| URL、HTTP、Cookie 与认证 | 28 | 851714 | 27417 |
| TLS、证书与主机名校验 | 11 | 563234 | 17599 |
| 连接、代理、超时、限流、错误与清理 | 22 | 731940 | 24475 |
| CLI 工具与配置 | 8 | 271984 | 8781 |
| 合计 | 90 | 2717735 | 86697 |

五组合计 90 个文件、2,717,735 字节、86,697 行。单文件最大为 `lib/vtls/openssl.c`（173,499 字节、5,578 行）。

## 全树扫描与归档统计

全树 4,641 个 blob 的扫描结果：含 CR 0 个、空文件 0 个、不小于 5 MB 0 个、不是合法 UTF-8 0 个、无末尾换行 0 个、合规 4,641 个；禁用字面量按 K1～K7 类别码统计，全树命中 145 个文件、203 处。归档选中的 90 个文件中仅 10 个文件各命中 1 行、共 10 处，全部为 K5 类别：

| 文件 | 类别码与行号 |
| --- | --- |
| `CHANGES.md` | K5：L1 |
| `README.md` | K5：L1 |
| `docs/HTTP-COOKIES.md` | K5：L1 |
| `docs/KNOWN_RISKS.md` | K5：L1 |
| `docs/SSLCERTS.md` | K5：L1 |
| `docs/URL-SYNTAX.md` | K5：L1 |
| `docs/internals/CONNECTION-FILTERS.md` | K5：L1 |
| `docs/internals/CREDENTIALS.md` | K5：L1 |
| `docs/internals/RATELIMITS.md` | K5：L1 |
| `docs/libcurl/libcurl-security.md` | K5：L13 |

其余 80 个归档文件在 K1～K7 类别下均为 0 处。五篇逐段注释的节选行已避开上述 10 行。自写 Markdown 与中文讲解不写禁用原词，仅使用类别码表述。

## 无末尾换行清单

无末尾换行：0 个文件。

90 个归档文件均无 CR，且均以换行字节结束，行尾为 LF。

## 校验文件说明

`SHA256SUMS.txt` 恰好 90 行、8636 字节，UTF-8 无 BOM、LF、末尾有换行；每行格式为“64 位小写 SHA-256 + 两个空格 + `curl-8_24_0/<路径>`”，按路径 Unicode 码点排序，不包含 `README.md` 与 `SHA256SUMS.txt` 本身。`SHA256SUMS.txt` 自身 SHA-256 为 `4fe83456c0b10fb890671e7ed853d0bd84b672abac07b4b115a6f761ae0ad593`。首行为：

`b0fd1059ca1d08410de9dfc4fbcf9e3c86353cdd39eddb745a9c61b21f932e0e  curl-8_24_0/CHANGES.md`

末行为：

`081fe65ca87122d1bf87a9cc2ac8f9a133655d1b18775d87a7bf6d347cec6697  curl-8_24_0/src/tool_urlglob.c`

## 标记词与禁用语汇说明

本专题以类别码 K1～K7 指代七类禁用字面量：K1 为待办标记类，K2 为修复标记类，K3 为待定占位类，K4 为中文占位补写类，K5 为 HTML 注释起始标记类，K6 为双重 at 符号类，K7 为节选标记前缀类。自写 Markdown 中只出现类别码，不出现原词；逐段注释节选按归档原文逐行抽取，抽取前已检查所选区间不含 K1～K7 任一原词。归档原文中的 10 处命中均为 K5 且位于文档头部注释起始行，不影响源码节选，详见上表。

## 取得方式与静态边界

90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节并写入专题 `上游原文/curl-8_24_0/<路径>`，不复制工作区文件、不做换行或编码转换；逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核一致，并计算 SHA-256 写入 `SHA256SUMS.txt`。归档文件全部为合法 UTF-8、无 CR、无空文件、全部小于 5 MB；无末尾换行为 0 个文件，90 个归档文件均以换行字节结束，行尾为 LF。全部工作仅为静态阅读、原始字节归档、文本哈希与行号核对，未安装、未编译、未启动或执行 curl、libcurl、任何依赖、构建工具、测试、模糊器或网络探测，未执行、未实测任何传输、认证、TLS 或代理行为。

## 复验方法

复验时，先用只读方式从 `git cat-file -p curl-8_24_0` 核对标签对象 `c380a273054602bca11c99541e31e14b8570a5e4` 与解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，用 `git cat-file -p e84766b621302deca6061aa5687a24e73bfaabbe^{tree}` 或等价的对象树读取核对条目总数 4,641 与 0 个 gitlink；再对 `上游原文/curl-8_24_0/` 下每个文件计算 SHA-256，并与 `上游原文/SHA256SUMS.txt` 的 90 行逐行比较，同时核对行数 90、格式“哈希+两个空格+curl-8_24_0/路径”、按路径码点排序以及 `SHA256SUMS.txt` 自身哈希 `4fe83456c0b10fb890671e7ed853d0bd84b672abac07b4b115a6f761ae0ad593`。对单个文件可用 `git cat-file blob e84766b621302deca6061aa5687a24e73bfaabbe:<路径>` 与归档字节比较，并核对 `sha1("blob " + 长度 + "\0" + 字节)` 等于 `git ls-tree` 中的 blob SHA-1；最后用只读文本统计核对无 CR、合法 UTF-8、非空、小于 5 MB、无末尾换行 0 个文件，以及 K5 的 10 个文件行号。全部复验仅使用只读 Git 与本地哈希工具，不执行任何 curl 功能。

## 完整文件清单

### 根目录、许可、文档与公共头（21 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `CHANGES.md` | 437 | 12 |
| `COPYING` | 1088 | 22 |
| `LICENSES/BSD-4-Clause-UC.txt` | 1792 | 33 |
| `LICENSES/ISC.txt` | 730 | 12 |
| `LICENSES/curl.txt` | 1075 | 22 |
| `README.md` | 2068 | 66 |
| `docs/HTTP-COOKIES.md` | 6856 | 171 |
| `docs/KNOWN_RISKS.md` | 5766 | 149 |
| `docs/SSLCERTS.md` | 6021 | 159 |
| `docs/URL-SYNTAX.md` | 15292 | 411 |
| `docs/internals/CONNECTION-FILTERS.md` | 17936 | 440 |
| `docs/internals/CREDENTIALS.md` | 2996 | 75 |
| `docs/internals/RATELIMITS.md` | 4026 | 100 |
| `docs/libcurl/curl_easy_setopt.md` | 31689 | 1408 |
| `docs/libcurl/curl_url_set.md` | 9627 | 288 |
| `docs/libcurl/libcurl-errors.md` | 17838 | 767 |
| `docs/libcurl/libcurl-security.md` | 23571 | 520 |
| `docs/libcurl/libcurl-url.md` | 4420 | 163 |
| `include/curl/curl.h` | 136707 | 3374 |
| `include/curl/curlver.h` | 3058 | 77 |
| `include/curl/urlapi.h` | 5870 | 156 |

### URL、HTTP、Cookie 与认证（28 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/content_encoding.c` | 28379 | 943 |
| `lib/cookie.c` | 55356 | 1885 |
| `lib/cookie.h` | 6289 | 151 |
| `lib/creds.c` | 6218 | 196 |
| `lib/curl_sasl.c` | 26366 | 845 |
| `lib/escape.c` | 12134 | 377 |
| `lib/headers.c` | 14718 | 513 |
| `lib/hsts.c` | 19236 | 683 |
| `lib/http.c` | 154895 | 4988 |
| `lib/http.h` | 10622 | 275 |
| `lib/http1.c` | 9852 | 350 |
| `lib/http2.c` | 97508 | 3021 |
| `lib/http_aws_sigv4.c` | 40248 | 1287 |
| `lib/http_chunks.c` | 21199 | 693 |
| `lib/http_digest.c` | 5527 | 179 |
| `lib/http_httpsig.c` | 19999 | 687 |
| `lib/http_negotiate.c` | 8696 | 295 |
| `lib/idn.c` | 10555 | 388 |
| `lib/netrc.c` | 17991 | 701 |
| `lib/request.c` | 14380 | 502 |
| `lib/url.c` | 82108 | 2590 |
| `lib/urlapi-int.h` | 2535 | 72 |
| `lib/urlapi.c` | 70013 | 2494 |
| `lib/urldata.h` | 51948 | 1223 |
| `lib/vauth/digest.c` | 34941 | 1155 |
| `lib/vauth/krb5_gssapi.c` | 10918 | 326 |
| `lib/vauth/spnego_gssapi.c` | 12581 | 376 |
| `lib/vauth/vauth.c` | 6502 | 222 |

### TLS、证书与主机名校验（11 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/vtls/cipher_suite.c` | 28800 | 705 |
| `lib/vtls/gtls.c` | 73597 | 2292 |
| `lib/vtls/hostcheck.c` | 4623 | 132 |
| `lib/vtls/openssl.c` | 173499 | 5578 |
| `lib/vtls/schannel.c` | 100468 | 2914 |
| `lib/vtls/schannel_verify.c` | 28675 | 830 |
| `lib/vtls/vtls.c` | 50621 | 1792 |
| `lib/vtls/vtls_config.c` | 17204 | 479 |
| `lib/vtls/vtls_int.h` | 8219 | 218 |
| `lib/vtls/vtls_scache.c` | 41736 | 1376 |
| `lib/vtls/x509asn1.c` | 35792 | 1283 |

### 连接、代理、超时、限流、错误与清理（22 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `lib/cf-h1-proxy.c` | 30226 | 988 |
| `lib/cf-socket.c` | 77174 | 2521 |
| `lib/cfilters.c` | 29834 | 1073 |
| `lib/conncache.c` | 34949 | 1096 |
| `lib/connect.c` | 15835 | 509 |
| `lib/connect.h` | 5204 | 127 |
| `lib/curlx/dynbuf.c` | 7009 | 300 |
| `lib/cw-out.c` | 15299 | 505 |
| `lib/cw-out.h` | 1528 | 42 |
| `lib/easy.c` | 42402 | 1534 |
| `lib/getinfo.c` | 19992 | 715 |
| `lib/http_proxy.c` | 21464 | 685 |
| `lib/multi.c` | 136732 | 4381 |
| `lib/progress.c` | 24399 | 773 |
| `lib/proxy.c` | 20462 | 692 |
| `lib/ratelimit.c` | 9283 | 307 |
| `lib/select.c` | 20800 | 726 |
| `lib/sendf.c` | 41354 | 1510 |
| `lib/setopt.c` | 87273 | 2974 |
| `lib/socks.c` | 44039 | 1448 |
| `lib/strerror.c` | 17982 | 680 |
| `lib/transfer.c` | 28700 | 889 |

### CLI 工具与配置（8 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `src/tool_cb_hdr.c` | 16059 | 536 |
| `src/tool_cb_wrt.c` | 12524 | 405 |
| `src/tool_cfgable.c` | 11098 | 389 |
| `src/tool_cfgable.h` | 14091 | 366 |
| `src/tool_getparam.c` | 103208 | 3205 |
| `src/tool_operate.c` | 78985 | 2651 |
| `src/tool_parsecfg.c` | 12221 | 410 |
| `src/tool_urlglob.c` | 23798 | 819 |

<!-- kb-navigation:start -->

- [curl-8_24_0/](curl-8_24_0/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
