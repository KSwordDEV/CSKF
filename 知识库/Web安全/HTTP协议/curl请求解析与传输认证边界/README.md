# curl 请求解析与传输认证边界

本专题以 curl 上游仓库（标签 `curl-8_24_0`，annotated tag 对象 `c380a273054602bca11c99541e31e14b8570a5e4`，解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交日期 2026-12-09）为唯一文本样本，拆解“不可信 URL、请求头、响应头、认证质询、代理响应与 CLI 参数进入 curl/libcurl”之后，在 URL/URI 解析与规范化、请求行与头部、重定向、Cookie 与 HSTS、HTTP 认证（Basic/Bearer/Digest/Negotiate/AWS SigV4/HTTP Message Signatures）、TLS 证书与主机名校验、代理 CONNECT 与 SOCKS、连接超时与连接池、限速与暂停缓冲、响应分块与内容编码、错误码与清理、命令行配置与输出文件名等环节的检查点与边界。专题重点不在“怎样调用 curl”，而在“原始字节如何被解释为请求目标与认证材料、跨主机边界在哪一行被判断、异常输入落到哪个错误码、日志与返回结果能证明什么、哪些结论只是静态推演”。

全部内容来自固定提交的源码、文档、公共头与许可文本的静态阅读、字节归档、哈希核对与行号分析。未安装、未编译、未启动或执行 curl、libcurl、任何依赖、构建工具、测试、模糊器或网络探测；没有运行任何传输、认证、TLS 握手、代理或 SOCKS 交互；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、归档取舍与证据口径、URL 解析与重定向基址、请求构造与头部边界、响应/分块/内容编码、Cookie 与 HSTS、HTTP 认证、AWS SigV4 与 HTTP 签名、代理/CONNECT/SOCKS、TLS 与证书主机名校验、连接超时与复用、限速与资源上限、选项/错误码/清理、CLI 配置与输出文件名、版本与许可、检测衔接与缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法及证据状态 |
| [拆解注释/01-URL解析与规范化注释.md](拆解注释/01-URL解析与规范化注释.md) | `docs/URL-SYNTAX.md` 的解析器差异、空格与非 ASCII、主机名与数字 IPv4、IPv6 zone id、IDNA 与路径点段，`lib/urlapi.c` 的编码、坏字节、权威段、点段、主解析、重定向与同源，`lib/urlapi-int.h`、`lib/escape.c`、`lib/idn.c` 与 `include/curl/urlapi.h` 的错误码与标志（20 处节选） |
| [拆解注释/02-请求构造与认证注释.md](拆解注释/02-请求构造与认证注释.md) | `lib/http.c` 的认证头输出、跨主机边界、质询解析、重定向与 Location、状态行，`lib/http1.c` 的请求行解析与写出，`lib/headers.c` 的响应头收集上限，Digest、Negotiate、AWS SigV4、HTTP Message Signatures、SASL、凭据掩码与 netrc 上限（23 处节选） |
| [拆解注释/03-TLS校验与证书注释.md](拆解注释/03-TLS校验与证书注释.md) | `lib/vtls/vtls_config.c` 默认校验与复用比较，`vtls.c` 版本检查/公钥 pin/SNI 与会话键，`hostcheck.c` 通配规则，OpenSSL 的 SAN 主机名校验、验证顺序、公钥 pin 与 OCSP，Schannel 的撤销与手工主机名检查，ASN.1 上限、GnuTLS 与套件映射（22 处节选） |
| [拆解注释/04-Cookie会话与连接限流注释.md](拆解注释/04-Cookie会话与连接限流注释.md) | `lib/cookie.c` 的 400 天上限、前缀、PSL、覆盖保护、安全上下文与 Netscape 格式，`lib/hsts.c` 的 max-age 与 includeSubDomains，`lib/connect.c`/`connect.h` 超时，`lib/ratelimit.c` 令牌与阻塞，`lib/progress.c`/`cw-out.c`/`sendf.c` 低速、大小与暂停缓冲，`dynbuf.c`、`multi.c` 与 `conncache.c` 清理和池上限（22 处节选） |
| [拆解注释/05-响应解析代理与CLI边界注释.md](拆解注释/05-响应解析代理与CLI边界注释.md) | `lib/http_chunks.c` 块长度与 trailer，`lib/content_encoding.c` 解压栈与多成员 gzip，`lib/http2.c` 推送同源与 GOAWAY，`lib/proxy.c`/`http_proxy.c`/`cf-h1-proxy.c`/`socks.c` 的绕过、敏感头过滤、CONNECT 响应边界与 SOCKS5 协商，CLI 的协议白名单、配置解析、通配上限、文件名清理、输出防覆盖与重试判定（26 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定标签元数据、版本声明并存说明、许可文本、全树扫描统计、五组体量、90 个归档文件完整清单（路径/字节/行数）、K5 逐文件行号、无末尾换行 0 个文件说明与复验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`，格式为 `curl-8_24_0/<路径>`，按路径码点排序 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/curl请求解析与传输认证边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：固定标签 `curl-8_24_0` 解引用提交、90 个归档文件的选取口径、4,641 个 blob 的全树扫描结果、`SHA256SUMS.txt` 校验方式与静态阅读边界。
2. 再读主文第 3～6 章，掌握 URL 规范化与重定向基址、请求行与头部、响应/分块/内容编码、Cookie 与 HSTS 的边界；可配合 [01 注释](拆解注释/01-URL解析与规范化注释.md) 与 [05 注释](拆解注释/05-响应解析代理与CLI边界注释.md) 前半逐段核对原文。
3. 接着读主文第 7～10 章，理解 Basic/Bearer/Digest/Negotiate/SigV4/HTTPSIG、代理与隧道、TLS 与证书主机名校验；可配合 [02 注释](拆解注释/02-请求构造与认证注释.md) 与 [03 注释](拆解注释/03-TLS校验与证书注释.md)。
4. 然后读主文第 11～15 章，掌握超时与连接池、限速与写入上限、选项/错误码/清理、CLI 与版本许可；可配合 [04 注释](拆解注释/04-Cookie会话与连接限流注释.md) 与 [05 注释](拆解注释/05-响应解析代理与CLI边界注释.md) 后半。
5. 最后读主文第 16 章与 [检测映射.md](检测映射.md)，把观测点、C1～C9 行为链、盲区与隔离验证设计对应起来；所有查询与验证方向均未执行、未实测，不得直接当作可部署规则使用。
6. 需要核对单个节选时，从 [拆解注释/README.md](拆解注释/README.md) 查覆盖文件与行号范围，再从 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) 复核字节与哈希。

## 证据状态

- 证据来源：固定提交 `e84766b621302deca6061aa5687a24e73bfaabbe` 的 90 个归档文件，均为合法 UTF-8、无 CR、非空、小于 5 MB；无末尾换行为 0 个文件，90 个归档文件均以换行字节结束，行尾为 LF。
- 归档统计：90 个文件、2,717,735 字节、86,697 行；单文件最大 `lib/vtls/openssl.c`（173,499 字节、5,578 行）；五组体量见 `上游原文/README.md`。
- 校验状态：`SHA256SUMS.txt` 90 行、8,636 字节，自身 SHA-256 `4fe83456c0b10fb890671e7ed853d0bd84b672abac07b4b115a6f761ae0ad593`；首行与末行登记于 `上游原文/README.md`。
- 禁用语汇：归档中仅 10 个文件各 1 行、共 10 处 K5 类别命中，行号登记于 `上游原文/README.md`；五篇注释节选已避开，自写 Markdown 仅用 K1～K7 类别码。
- 证据性质：全部为静态阅读、文本哈希与行号核对；未安装、未编译、未启动或执行 curl、libcurl、任何依赖或测试，未执行、未实测任何行为链、查询或规则；PGP 签名未验证，未访问外部网页、公告或缺陷库。

## 来源与许可摘要

- 上游：`<https://github.com/curl/curl>`，标签 `curl-8_24_0`（annotated tag 对象 `c380a273054602bca11c99541e31e14b8570a5e4`，解引用提交 `e84766b621302deca6061aa5687a24e73bfaabbe`，提交日期 2026-12-09），取得与归档日期 2026-12-23。
- 许可：`README.md` L27-28 声明 curl 使用 MIT 风格许可；`COPYING`（22 行、1,088 字节）为许可全文；`LICENSES/curl.txt`（22 行、1,075 字节）、`LICENSES/BSD-4-Clause-UC.txt`（33 行、1,792 字节）与 `LICENSES/ISC.txt`（12 行、730 字节）随归档保留。归档原文、逐行节选与中文注释的再分发应保留版权与许可声明；本专题不对许可文本作法律解释。
- 版本说明：固定提交的标签消息为 `8.24.0`、提交消息含 `curl 8.24.0 release`，但归档 `include/curl/curlver.h` L35 仍为 `LIBCURL_VERSION "8.24.0-DEV"`、L71 为 `LIBCURL_TIMESTAMP "[unreleased]"`；本专题如实保留该差异，不以外部信息推断。
- 更多细节见 [来源说明](../../../参考资料/来源说明/红队与对抗/curl请求解析与传输认证边界.md)、[上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 相邻目录

- 上级分类：[HTTP 协议](../README.md)
- 同层相关专题：[HyperHTTP 连接与请求边界](../HyperHTTP连接与请求边界/README.md)、[nghttp2 帧解析与 HPACK 边界](../nghttp2帧解析与HPACK边界/README.md)、[QUIC 传输与流控边界](../QUIC传输与流控边界/README.md)
- 方法参考专题：[Zstandard 帧解析与解压边界](../../编码与解析/Zstandard帧解析与解压边界/README.md)
- 上级领域：[Web 安全](../../README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
