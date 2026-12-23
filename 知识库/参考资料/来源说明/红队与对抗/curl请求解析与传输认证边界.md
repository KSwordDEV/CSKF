# curl 请求解析与传输认证边界（curl 8.24.0，固定提交归档）

本说明对应专题 [curl 请求解析与传输认证边界](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源、取得与校验方式、未执行声明与已知缺口。取得日期为 2026-12-23。全部记录依据静态阅读与本地文件哈希校验，未安装、未编译、未执行、未实测 curl、libcurl、OpenSSL、GnuTLS、Schannel、任何依赖库、构建工具、测试、模糊器或网络探测。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交/版本 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/curl/curl>（标签 `curl-8_24_0`） | curl 项目与贡献者（标签者与提交者均为 `Daniel Stenberg <daniel@haxx.se>`） | annotated 标签对象 `c380a273054602bca11c99541e31e14b8570a5e4`，标签者 `Daniel Stenberg <daniel@haxx.se>`，标签时间戳 `1796798762 +0100`（2026-12-09T05:46:02Z），标签消息 `8.24.0` 并附 PGP 签名文本（未验证）；解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交树 `8a1a8265e925d904e0e81dff2e9810d783568820`，父提交 `8f513607da44702d3eda16d2ba4f237b711f2caf`，作者与提交者均为 `Daniel Stenberg <daniel@haxx.se>`，作者与提交时间 `1796798715 +0100`（2026-12-09T05:45:15Z），提交消息 `RELEASE-NOTES: synced` 与 `curl 8.24.0 release` 并附 PGP 签名文本（未验证） | `README.md` L27-28 声明 MIT 风格许可；`COPYING`（22 行、1,088 字节）为 curl MIT 风格许可全文，版权行为 `Copyright (c) 1996 - 2026, Daniel Stenberg, <daniel@haxx.se>, et al.`；`LICENSES/curl.txt`（22 行、1,075 字节）、`LICENSES/BSD-4-Clause-UC.txt`（33 行、1,792 字节）与 `LICENSES/ISC.txt`（12 行、730 字节）按原始字节归档；所选源码、文档与公共头未改动任何字符 | [上游原文/README.md](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/README.md)（说明页；文件位于专题 `上游原文/curl-8_24_0/`） | 共 90 个内容文件、2,717,735 字节、86,697 行：根目录、许可、文档与公共头 21 个（298,863 字节、8,425 行）；URL、HTTP、Cookie 与认证 28 个（851,714 字节、27,417 行）；TLS、证书与主机名校验 11 个（563,234 字节、17,599 行）；连接、代理、超时、限流、错误与清理 22 个（731,940 字节、24,475 行）；CLI 工具与配置 8 个（271,984 字节、8,781 行）。逐文件路径、字节、行数与 SHA-256 见 [上游原文/README.md](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/SHA256SUMS.txt) |

说明：

- 选取原则：围绕“URL 输入 → 请求构造 → 响应解析 → Cookie/HSTS → 认证 → TLS 校验 → 代理与隧道 → 连接与资源限制 → 清理与错误码 → CLI 与配置”的文本链路选取 90 个文件。根目录、许可与文档组包含 `COPYING`、`LICENSES/` 三份文本、`README.md`、`CHANGES.md`、`docs/URL-SYNTAX.md`、`docs/HTTP-COOKIES.md`、`docs/libcurl/` 五篇文档、`docs/internals/` 四篇文档、`docs/KNOWN_RISKS.md`、`docs/SSLCERTS.md`、`include/curl/curlver.h`、`include/curl/urlapi.h` 与 `include/curl/curl.h`；URL、HTTP、Cookie 与认证组包含 `lib/urlapi.c`、`lib/urlapi-int.h`、`lib/url.c`、`lib/urldata.h`、`lib/escape.c`、`lib/idn.c`、`lib/http.c`、`lib/http.h`、`lib/http1.c`、`lib/http2.c`、`lib/http_chunks.c`、`lib/headers.c`、`lib/request.c`、`lib/cookie.c`、`lib/cookie.h`、`lib/hsts.c`、`lib/content_encoding.c`、`lib/http_digest.c`、`lib/http_negotiate.c`、`lib/http_aws_sigv4.c`、`lib/http_httpsig.c`、`lib/vauth/` 四文件、`lib/curl_sasl.c`、`lib/creds.c` 与 `lib/netrc.c`；TLS 组包含 `lib/vtls/` 下 `vtls.c`、`vtls_int.h`、`vtls_config.c`、`hostcheck.c`、`openssl.c`、`schannel.c`、`schannel_verify.c`、`x509asn1.c`、`gtls.c`、`cipher_suite.c` 与 `vtls_scache.c`；连接与资源组包含 `lib/connect.c`、`lib/connect.h`、`cf-socket.c`、`cfilters.c`、`cf-h1-proxy.c`、`http_proxy.c`、`socks.c`、`proxy.c`、`conncache.c`、`multi.c`、`transfer.c`、`sendf.c`、`cw-out.c`、`cw-out.h`、`ratelimit.c`、`progress.c`、`curlx/dynbuf.c`、`select.c`、`strerror.c`、`easy.c`、`setopt.c` 与 `getinfo.c`；CLI 组包含 `src/tool_getparam.c`、`tool_operate.c`、`tool_cfgable.h`、`tool_cfgable.c`、`tool_cb_hdr.c`、`tool_cb_wrt.c`、`tool_urlglob.c` 与 `tool_parsecfg.c`。未复制整仓、未检出其它分支与历史、未归档测试与外部平台工程。
- 原文按仓库相对路径原样存放于专题 `上游原文/curl-8_24_0/`，字节未做任何修改；所有文件通过固定提交的 `git cat-file blob HEAD:<路径>` 直接从对象库读取写入，避免工作区换行转换，并逐文件以 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 比对一致。90 个文件均为合法 UTF-8、无 CR、非空、全部小于 5 MB；无末尾换行为 0 个文件，90 个归档文件均以换行字节结束，行尾为 LF。本库补写的机制主文、五篇逐段注释、拆解注释索引、检测映射、专题 README、上游原文 README 与本来源说明全部另页写在知识库专题目录与来源说明目录中，不改动上游文件。
- 版本选择理由与差异记录：`curl-8_24_0` 是 annotated tag，标签对象 `c380a273054602bca11c99541e31e14b8570a5e4` 解引用到提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交主题明确为 `curl 8.24.0 release`；但固定提交中 `include/curl/curlver.h` L35 仍定义 `LIBCURL_VERSION "8.24.0-DEV"`、L39-41 定义 `8/24/0`、L60 定义 `LIBCURL_VERSION_NUM 0x081800`、L71 定义 `LIBCURL_TIMESTAMP "[unreleased]"`。专题如实保留发布提交声明与开发版版本头并存的静态事实，不推断上游发布流程原因，也不以外部网页补充。`CHANGES.md` 只有 12 行且首行为 K5 类别标记，正文指出版本变更需查看 `RELEASE-NOTES` 或在线变更日志；`RELEASE-NOTES` 未归档、在线页面未访问。
- 仓库规模说明：固定提交下仓库对象树共 4,641 个条目，全部是 blob 文件、0 个 gitlink；4,641 个文件中含 CR 0 个、空文件 0 个、不小于 5 MB 0 个、不是合法 UTF-8 0 个、无末尾换行 0 个，按“无 CR、非空、小于 5 MB”筛选后的合规候选为 4,641 个；本专题归档 90 个文件，其余 4,551 个路径仅登记未复制。归档中单文件最大为 `lib/vtls/openssl.c`（173,499 字节、5,578 行）。
- 禁用语汇处理：全树按 K1～K7 类别码统计命中 145 个文件、203 处；归档的 90 个文件中仅 10 个文件各命中 1 行、共 10 处，全部为 K5 类别：`CHANGES.md` L1、`README.md` L1、`docs/HTTP-COOKIES.md` L1、`docs/KNOWN_RISKS.md` L1、`docs/SSLCERTS.md` L1、`docs/URL-SYNTAX.md` L1、`docs/internals/CONNECTION-FILTERS.md` L1、`docs/internals/CREDENTIALS.md` L1、`docs/internals/RATELIMITS.md` L1 与 `docs/libcurl/libcurl-security.md` L13；其余 80 个归档文件 0 处。自写 Markdown 只使用类别码，五篇注释节选已避开上述 10 行。
- 许可注意：`README.md` L27-28 声明 curl 使用 MIT 风格许可；`COPYING` 与 `LICENSES/` 三份文本按原始字节归档，保留全部版权与许可声明。本专题只引用许可文本与发布声明，未对许可文本作法律解释；归档文件、逐行节选与中文注释的再分发应自行核验 MIT 风格许可及各附加许可文本的保留义务。
- 引用入口：[专题 README](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/README.md)、[机制与源码拆解](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/机制与源码拆解.md)、[检测映射](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/检测映射.md)、[拆解注释索引](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/拆解注释/README.md)、[上游原文 README](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/README.md) 与 [SHA256SUMS.txt](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/SHA256SUMS.txt)。

## 二、仅登记来源、未复制全文的来源

| 上游/内容 | 固定版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| 上游仓库未选的 4,551 个路径：`tests/` 2,804 个（测试驱动、测试数据与模糊器语料）；`docs/` 1,072 个（其它手册、示例、命令行帮助与内部文档）；`lib/` 332 个（其它协议实现、其它 TLS 后端、DNS 实现、构建辅助与内部头）；`src/` 88 个（其它 CLI 文件与平台工程文件）；`projects/` 74 个（各平台工程配置）；`.github/` 55 个（工作流与模板）；`scripts/` 41 个（检查与生成脚本）；`CMake/` 31 个（CMake 模块）；根目录 21 个（其它构建与说明文件）；`m4/` 21 个（Autotools 宏）；`include/` 12 个（其它公共头） | 由标签 `curl-8_24_0` 解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe` 固定 | 超出本专题“请求解析与传输认证边界”的文本清单，且测试语料、平台工程与其它协议/后端实现体量较大；未复制以控制专题体量并保持 90 个归档文件 | 仅在本说明与 [上游原文/README.md](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/README.md) 中登记顶层分布；不把未复制文件的内容作为行号证据 |
| 上游官网页面、在线变更日志与版本发布说明（`RELEASE-NOTES`、在线 changelog 等） | 未固定（未访问） | 本专题限定只做本地固定提交对象的静态阅读，禁止上线抓取、网络探测与执行 | 未复制全文、未读取外部页面；`CHANGES.md` 中提及在线变更日志与 `RELEASE-NOTES` 的文本已随归档保留，但不据此补写 8.24.0 具体修复条目 |
| 上游缺陷跟踪、安全公告与外部讨论 | 未固定（未访问） | 同上，避免引入未固定版本与未核实的外部说法 | 仅作为后续人工核查方向，不在本专题中引用具体公告、编号或结论 |
| 依赖库与平台工具链（OpenSSL、GnuTLS、Schannel、libidn2、libpsl、zlib、Brotli、Zstandard、nghttp2、编译器等） | 未固定（未安装、未执行） | 专题只分析 curl 源码对依赖接口的调用与文档声明，不安装依赖也不执行构建或握手 | 未归档依赖源码、未安装依赖、未运行任何依赖工具；涉及依赖行为的结论均以 curl 内可见调用为限 |

## 三、取得方式与校验

- 上游定位：只读克隆 `sub_curl` 中执行 `git -C sub_curl cat-file -t curl-8_24_0` 得到 `tag`；`git -C sub_curl cat-file -p curl-8_24_0` 给出标签对象 `c380a273054602bca11c99541e31e14b8570a5e4`、标签者 `Daniel Stenberg <daniel@haxx.se>`、标签时间 `1796798762 +0100`、标签消息 `8.24.0` 与 PGP 签名文本；解引用提交为 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交树为 `8a1a8265e925d904e0e81dff2e9810d783568820`，父提交为 `8f513607da44702d3eda16d2ba4f237b711f2caf`；`git -C sub_curl status --porcelain=v1` 初始为空且全程未写入、未切换分支、未执行任何 git 写操作。
- 全树扫描：以固定提交对象树为清单，对全部 4,641 个 blob 逐项读取字节，统计含 CR 0 个、空文件 0 个、不小于 5 MB 0 个、不是合法 UTF-8 0 个、无末尾换行 0 个、合规 4,641 个；按 K1～K7 类别码检测命中 145 个文件、203 处。扫描结果与逐项统计保存在工作区临时统计文件中，专题正文只登记汇总结论与归档相关行号。
- 归档写入：按选定 90 个路径，以 `git cat-file blob HEAD:<路径>` 直接读取对象库原始字节并写入专题 `上游原文/curl-8_24_0/<路径>`；逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核一致，再计算 SHA-256。归档目录含 90 个上游文件与 [上游原文/README.md](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/README.md)，专题 `上游原文/` 另含 [SHA256SUMS.txt](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/SHA256SUMS.txt)。
- 归档字节统计：90 个文件、2,717,735 字节、86,697 行；无末尾换行 0 个文件，90 个归档文件均无 CR，且均以换行字节结束，行尾为 LF；单文件最大 `lib/vtls/openssl.c`（173,499 字节、5,578 行）。五组体量与 90 个文件完整清单见 [上游原文/README.md](../../../Web安全/HTTP协议/curl请求解析与传输认证边界/上游原文/README.md)。
- `SHA256SUMS.txt`：恰好 90 行、8,636 字节，UTF-8 无 BOM、LF、末尾换行；每行格式为“64 位小写 SHA-256 + 两个空格 + `curl-8_24_0/<路径>`”，按路径 Unicode 码点排序，不包含 `README.md` 与自身；自身 SHA-256 为 `4fe83456c0b10fb890671e7ed853d0bd84b672abac07b4b115a6f761ae0ad593`；首行为 `b0fd1059ca1d08410de9dfc4fbcf9e3c86353cdd39eddb745a9c61b21f932e0e  curl-8_24_0/CHANGES.md`，末行为 `081fe65ca87122d1bf87a9cc2ac8f9a133655d1b18775d87a7bf6d347cec6697  curl-8_24_0/src/tool_urlglob.c`。
- 专题文件结构：专题目录共 101 个文件，包含 90 个上游原创文件、`上游原文/SHA256SUMS.txt`、专题 `README.md`、`机制与源码拆解.md`、`检测映射.md`、`上游原文/README.md`、`拆解注释/README.md` 与五篇逐段注释；所有自写 Markdown 采用 UTF-8 无 BOM、LF、末尾换行，不含零宽字符与 K1～K7 禁用原词，并含“静态阅读”“未安装”“未执行”“未实测”声明。来源说明另存于本文件所在目录。全部相对链接均指向仓库内真实存在、非目录的 Markdown 或文本文件。

## 四、未执行声明

本专题未安装、未编译、未启动、未执行 curl、libcurl、OpenSSL、GnuTLS、Schannel、nghttp2、zlib、Brotli、Zstandard、libidn2、libpsl、CMake、Make、编译器、测试驱动、模糊器、载荷、脚本或任何依赖；未运行任何传输、重定向、Cookie、认证、TLS 握手、代理 CONNECT、SOCKS 协商、限速、下载、上传、文件写入或命令行调用；未运行任何 URL、HTTP、HTTP/2、分块、解压、证书解析或 fuzz 测试；未启动任何本地服务、代理、SOCKS 服务、隔离验证环境、容器或网络探测；未访问外部网页、缺陷库、安全公告或发行说明；未验证 PGP 签名或提交签名。所有结论均来自固定提交源码与文档的静态阅读、字节哈希与行号核对，全部未执行、未实测，不构成可部署的 Sigma、YARA、Suricata 或 SIEM 规则，也不构成漏洞验证或可利用性判断。

## 五、已知缺口

- 签名与外部来源：标签与提交中的 PGP 签名文本未做密码学验证；未访问 GitHub 网页、curl 官网、CVE/公告、缺陷跟踪、邮件列表或发行说明，因此未核对 8.24.0 的官方发布说明、修复条目或已知问题列表。
- 版本声明差异：固定提交主题声明 `curl 8.24.0 release`，而 `include/curl/curlver.h` 仍为 `8.24.0-DEV` 与 `[unreleased]`；专题只记录并存事实，不能据此判断具体构建行为或发布产物差异。
- 归档范围：仅归档 90 个文件，`tests/`、其余 `docs/`、`lib/` 下其它协议与 TLS 后端（如 rustls、wolfssl、mbedtls 的完整实现）、`src/` 其余文件、构建系统、平台工程与依赖库源码均未复制；涉及这些部分的结论只在已归档文件可见调用与注释范围内成立，不能外推为全后端等价。
- 宏与未归档定义：`DYN_PAUSE_BUFFER` 的宏定义位于未归档的 `lib/curlx/dynbuf.h`，专题只引用 `lib/cw-out.c` 中的使用点与 `CURLE_TOO_LARGE` 行为，不给出其定义值；其它受构建宏（如 `USE_SPNEGO`、`USE_LIBPSL`、`CURL_DISABLE_PROXY`、`CURL_DISABLE_HTTPSIG`、`USE_APPLE_SECTRUST` 等）控制的路径只按源码条件块描述，未验证具体编译组合。
- 运行时与平台差异：未执行任何 TLS 握手、证书校验、OCSP、CRL、公钥 pin、Schannel、Apple SecTrust、GnuTLS 或代理/SOCKS 交互，平台原生信任库、错误文本、日志级别与系统差异均未实测；HTTP/3、QUIC 与部分代理扩展仅有文档或注释片段，未覆盖完整实现；`docs/libcurl/libcurl-security.md` 等文档中的风险说明属于上游自述，未在本专题中复现。
- 检测规则化缺口：本专题只给出观测层次、静态行为链与方向性查询/验证设计，未运行任何查询、规则、回放、流量分析或隔离验证，没有误报率、性能影响、字段可用性或日志格式稳定性数据；任何规则化或生产使用前必须重新确认目标 curl 版本、构建开关、部署形态、日志采集能力与合法授权范围，并在隔离环境中验证。
