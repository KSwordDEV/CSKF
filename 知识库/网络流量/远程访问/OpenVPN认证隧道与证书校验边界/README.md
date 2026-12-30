# OpenVPN 认证隧道与证书校验边界

本专题以 OpenVPN 仓库（标签 `v2.7.9`，annotated tag 对象 `67dbeb2b3dfc359f2bcb05ca06d82f840cb201ef`，解引用提交 `7b60c2aa34992639691e3a2d651fe27301e2e9d5`，提交日期 2026-11-05）为样本，拆解“版本与构建开关决定可用后端，进程初始化与选项解析构造认证配置，控制通道以包序号与可靠层承载 TLS 握手，证书链按深度回调逐级校验，名称约束、指纹与 CRL 决定对端身份，用户名口令与延迟认证驱动插件与外部认证，认证令牌维持续期窗口与会话状态，多实例循环负责推送与连接后置处理，数据通道按协商出的密钥与重协商周期保护虚拟网卡流量并落入路由表”这条链路上，能力开关与默认值、TLS 状态机与密钥协商、证书字段判定、认证与令牌、插件和管理接口、虚拟网卡路由分别在哪些位置被约束。重点不在于“怎样搭一条 VPN”，而在于：哪些校验只覆盖握手阶段、哪些边界依赖配置与文件权限、哪些默认值由文档声明而与源码分支存在差异、哪些错误只记录不断连、哪些分支在缺少后端或插件时静默降级，以及检测方能在进程参数、管理接口日志、认证结果、虚拟网卡与路由表中看到什么，哪些结论只是静态推演。

内容全部来自公开仓库固定提交的源码、手册文档、样例配置、构建与版本文本及许可声明的静态阅读和文本分析。没有安装、编译、启动或执行 OpenVPN、OpenSSL、PKCS#11 模块、Windows 加密 API、PAM、认证插件、脚本、Autotools、CMake、Make、测试套件或任何依赖；没有建立任何 TLS 会话或 VPN 隧道、未生成或读取密钥/证书/CRL、未创建虚拟网卡、未修改路由或防火墙、未启动任何管理端口或服务；没有访问任何外部服务、GitHub issue/PR/release、CVE/GHSA/NVD 或公告。核对的是上游文件字节、SHA-256 与 Git blob SHA-1，不是运行结果；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、仓库取舍/归档分组/总体数据流、版本/许可/构建元数据能力开关、进程启动/初始化顺序/权限边界、选项解析/认证配置模型、传输封装/控制通道包格式/首包判定、可靠层/包序号/重放窗口、控制通道 TLS 状态机/密钥协商、证书链校验/X.509 字段判定/深度上限、名称约束/指纹/CRL/环境变量导出、用户名口令认证/延迟认证状态机、认证令牌/续期窗口/会话状态、插件接口/管理接口/脚本边界、多实例会话/推送/连接后置处理、数据通道加密/重协商/虚拟网卡路由边界、检测衔接/已知缺口/静态边界 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法与 `SHA256SUMS.txt` 自身 SHA-256 |
| [拆解注释/01-版本构建选项与TLS初始化注释.md](拆解注释/01-版本构建选项与TLS初始化注释.md) | `README`、`COPYING`、`COPYRIGHT.GPL`、`version.m4`、`configure.ac`、`CMakeLists.txt`、`src/openvpn/Makefile.am`、`include/Makefile.am`、`config.h.cmake.in` 的版本、许可与构建能力；`src/openvpn/options.c`、`options.h`、`options_parse.c`、`options_util.c`、`init.c`、`openvpn.c`、`ssl.c` 的选项默认值、认证与证书配置解析、配置导入、推送过滤与 TLS 初始化 |
| [拆解注释/02-控制通道可靠层与TLS状态机注释.md](拆解注释/02-控制通道可靠层与TLS状态机注释.md) | `src/openvpn/ssl_pkt.c`、`ssl_pkt.h`、`ssl.c`、`ssl.h`、`ssl_common.h`、`ssl_ncp.c`、`proto.c`、`reliable.c`、`reliable.h`、`packet_id.c`、`packet_id.h`、`crypto.c`、`crypto_epoch.c`、`tls_crypt.c`、`tls_crypt.h` 的控制通道包格式、包级鉴别、入站分流、可靠层与重放窗口、握手状态与密钥方法载荷 |
| [拆解注释/03-证书链校验名称指纹与CRL注释.md](拆解注释/03-证书链校验名称指纹与CRL注释.md) | `src/openvpn/ssl_verify.c`、`ssl_verify.h`、`ssl_verify_backend.h`、`ssl_verify_openssl.c`、`ssl_verify_openssl.h`、`ssl_openssl.c`、`ssl_backend.h` 的逐深度证书回调、主校验流程、X.509 字段校验、指纹锁定、CRL 路径与环境变量导出 |
| [拆解注释/04-用户口令延迟认证令牌与插件管理注释.md](拆解注释/04-用户口令延迟认证令牌与插件管理注释.md) | `src/openvpn/auth_token.c`、`auth_token.h`、`plugin.c`、`plugin.h`、`include/openvpn-plugin.h.in`、`include/openvpn-msg.h`、`src/plugins/auth-pam/auth-pam.c`、`src/plugins/auth-pam/README.auth-pam`、`sample/sample-plugins/defer/multi-auth.c` 的用户名口令认证、延迟认证控制文件、令牌生成与校验、插件与认证推送；`doc/man-sections/server-options.rst`、`tls-options.rst` 的相关手册说明 |
| [拆解注释/05-多实例会话插件管理与网卡路由注释.md](拆解注释/05-多实例会话插件管理与网卡路由注释.md) | `src/openvpn/multi.c`、`multi.h`、`multi_io.c`、`session_id.c`、`session_id.h`、`push.c`、`push.h`、`manage.c`、`manage.h`、`forward.c`、`tun.c`、`route.c`、`route.h`、`doc/man-sections/plugin-options.rst` 与 `management-options.rst` 的多实例会话、认证推送、插件接口、管理接口与虚拟网卡/路由边界 |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定版本 `openvpn-v2.7.9`、标签对象与提交元数据、GPLv2 与 OpenSSL 链接例外及商标条款、全树统计与选取排除、九组体量、90 个归档文件的完整清单（路径/字节/行数）、SHA-256 清单信息、11 个文件 20 处禁用行登记、文档关系与静态边界 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`（形如 `openvpn-v2.7.9/COPYING`） |
| [来源说明](../../../参考资料/来源说明/红队与对抗/OpenVPN认证隧道与证书校验边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 章，建立共同前提：上游固定为标签 `v2.7.9` 解引用的提交 `7b60c2aa34992639691e3a2d651fe27301e2e9d5`（annotated tag 对象 `67dbeb2b3dfc359f2bcb05ca06d82f840cb201ef`，tagger `Gert Doering <gert@greenie.muc.de>`，标签消息首行为 `2026.11.05 -- Version 2.7.9`，含 PGP 签名块仅登记未验证；提交树 `30026b3351a604b34e48aa33bd2bb9ba06e995e8`，父提交 `9f23b92373bee5fe8fb9caa6375a2ec8d6449ad6`；作者 `Gert Doering <gert@greenie.muc.de>` 2026-11-05T13:23:20+01:00（UTC 12:23:20Z），提交者时间 14:07:25+01:00（UTC 13:07:25Z）；主题 `OpenVPN Release 2.7.9`，正文为 `version.m4, ChangeLog, Changes.md` 与 `Signed-off-by: Gert Doering <gert@greenie.muc.de>`，commit 含 `gpgsig` 签名块未验证；取得与归档日期 2026-12-30）；版本声明见 `version.m4` 第 4-6 行的 2、7、.9 与第 11 行 Windows 资源版本，`configure.ac` 与 `CMakeLists.txt` 从同一文件派生版本字符串；`COPYING`（3,820 字节、88 行）声明 GPL 第 2 版并含 OpenSSL 链接例外与商标条款，`COPYRIGHT.GPL`（17,984 字节、338 行）为 GNU GPL 第 2 版全文；全树 524 个条目、5,874,991 字节、188,288 行，空 3、含 CR 1、非 UTF-8 1、无末尾换行 2、含 BOM 0、不小于 5 MB 0、路径禁用 0，合规候选 520 个，归档 90 个、未选合规 430 个、非合规 4 个；归档 2,651,137 字节、84,908 行，单文件最大 `src/openvpn/options.c`（316,346 字节、9,369 行），九组为版本许可构建 9（115,768 字节、3,517 行）、控制通道 TLS 与证书校验 13（429,221 字节、13,997 行）、认证插件令牌与外部密钥 14（232,449 字节、7,843 行）、选项解析初始化与运行状态 6（529,141 字节、16,723 行）、数据通道加密与控制通道封装 14（292,103 字节、9,605 行）、多实例会话推送与管理 10（434,405 字节、14,585 行）、虚拟网卡与路由 4（333,860 字节、11,460 行）、手册与设计文档 18（270,018 字节、6,751 行）、样例配置 2（14,172 字节、427 行）。
2. 读第 4～6 章，对照 [01 注释](拆解注释/01-版本构建选项与TLS初始化注释.md)：`version.m4` 与 `configure.ac` 的版本派生、`CMakeLists.txt` 的后端与特性开关、`config.h.cmake.in` 的宏配置；`src/openvpn/openvpn.c` 的主入口与初始化顺序、`init.c` 的阶段划分与降权、`options.c`/`options_parse.c`/`options_util.c` 的选项表、默认值与校验；`ssl_pkt.c` 的控制通道包格式与首包判定、`proto.c` 的传输封装、`crypto.c` 与 `tls_crypt.c` 的包裹鉴别。
3. 读第 7～10 章，对照 [02 注释](拆解注释/02-控制通道可靠层与TLS状态机注释.md) 与 [03 注释](拆解注释/03-证书链校验名称指纹与CRL注释.md)：`reliable.c` 的包序号、重传队列与 ACK、`packet_id.c` 的重放窗口与时间戳、`ssl.c` 的握手状态机、`ssl_ncp.c` 的密钥方法协商、`ssl_openssl.c` 与 `ssl_backend.h` 的后端接口；`ssl_verify.c` 的逐深度回调、`verify_cert_chain_platform_specific` 与字段判定、`ssl_verify_openssl.c` 的 X.509 实现、`ssl_verify_backend.h` 的接口约定、指纹锁定与 CRL 检查。
4. 读第 11～14 章，对照 [04 注释](拆解注释/04-用户口令延迟认证令牌与插件管理注释.md) 与 [05 注释](拆解注释/05-多实例会话插件管理与网卡路由注释.md)：`auth_token.c` 的令牌格式、签名与续期窗口、`plugin.c` 的插件加载与调用、`include/openvpn-plugin.h.in` 的插件入口常量、`auth-pam.c` 的外部认证、`multi-auth.c` 的延迟认证样例；`multi.c` 的连接建立与推送、`push.c` 的选项推送与过滤、`manage.c` 的管理接口命令、`session_id.c` 的会话标识。
5. 读第 15～16 章与 [检测映射.md](检测映射.md)，核对 `crypto.c`/`crypto_epoch.c`/`crypto_openssl.c` 的数据通道封装与重协商、`tun.c` 的虚拟网卡打开与配置、`route.c` 的路由计算与写入、`forward.c` 的转发路径，以及 C1～C9 行为链、观测层次、日志与指标、盲区与未执行的隔离验证设计；逐行原文与导读见 [拆解注释索引](拆解注释/README.md)，版本与文件清单见 [上游原文说明](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，来源与缺口见 [来源说明](../../../参考资料/来源说明/红队与对抗/OpenVPN认证隧道与证书校验边界.md)。

## 证据状态

- 静态来源：GitHub 仓库 `OpenVPN/openvpn` 标签 `v2.7.9`（tag tag 对象 `67dbeb2b3dfc359f2bcb05ca06d82f840cb201ef`，解引用提交 `7b60c2aa34992639691e3a2d651fe27301e2e9d5`，提交日期 2026-11-05）的 90 个选定文件（版本、许可与构建元数据 9 个（115,768 字节、3,517 行）；控制通道 TLS 握手与证书校验核心 13 个（429,221 字节、13,997 行）；认证插件、令牌与外部密钥接口 14 个（232,449 字节、7,843 行）；选项解析、初始化与运行状态 6 个（529,141 字节、16,723 行）；数据通道加密、包处理与控制通道封装 14 个（292,103 字节、9,605 行）；多实例会话、推送与管理接口 10 个（434,405 字节、14,585 行）；虚拟网卡与路由边界 4 个（333,860 字节、11,460 行）；手册与设计文档 18 个（270,018 字节、6,751 行）；样例配置 2 个（14,172 字节、427 行）），共 2,651,137 字节、84,908 行，单文件最大 `src/openvpn/options.c`（316,346 字节、9,369 行），逐文件 SHA-256 见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)（清单自身 90 行、9,606 字节，SHA-256 为 `a810dadabc75a37173465c321b77941c41333f907df09b526f5095982420df56`，首行为 `21556b8603fb1ae94299f38df3ed72db1f26c43d03f9774f72711b6042f579d0  openvpn-v2.7.9/CMakeLists.txt`，末行为 `5a5e9594c6820656c7338ea14e12e6bac36e072ee7d369df0dd61c5d4bbdea18  openvpn-v2.7.9/version.m4`）。行号均相对 `上游原文/openvpn-v2.7.9/` 中的固定提交文件；90 个文件全部为合法 UTF-8、LF 换行、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；11 个归档文件共 20 行含上游自带的禁用字面量，逐行登记在 [上游原文/README.md](上游原文/README.md)，五篇注释节选与所有自写文档均未引用原词。全树 524 个条目中未选的 430 个合规候选与 4 个非合规条目未归档、未逐文件核对，其余 57 个归档文件未被五篇注释节选。
- 源码分析：机制主文（16 个二级章节，去代码块汉字 8,532，高于规范 6,000 硬门槛）、五篇逐段注释（节选数依次 21、22、18、22、20，均在 15～28 处范围内，合计 103 处、去重覆盖 33 个归档文件，代码字符未改动）与检测映射中的版本与构建能力开关、初始化顺序与降权、选项默认值与配置导入、控制通道包格式与首包判定、可靠层重放窗口、TLS 状态机与密钥方法协商、证书链深度回调与字段校验、名称约束/指纹/CRL、用户名口令与延迟认证、认证令牌格式、插件与管理接口、多实例推送、数据通道加密与虚拟网卡路由等调用链、常量、默认值、分支、错误文本与文档差异均来自上述固定提交文件；所有握手、证书校验、认证、推送与路由行为都属于静态推演，**未执行验证**。
- 本机实测：无。未安装、未编译、未启动或执行 OpenVPN、OpenSSL 与提供程序、PKCS#11 模块、Windows 加密 API 实现、PAM 与认证插件、脚本、Autotools、CMake、Make、测试套件或任何依赖；未创建 tun/tap 设备、未改写路由或防火墙、未生成或读取任何密钥/证书/CRL、未建立任何 TLS 会话或隧道、未启动任何监听端口或管理接口；未访问 GitHub 页面、发布说明、CVE/GHSA/NVD、签名验证或任何外部服务；除只读 Git 对象访问与本地文件哈希/文本校验外，未运行任何命令、测试或隔离验证。
- 已知缺口：未选的 430 个合规候选（其余平台实现、测试、CI、生成脚本与外围文档）与 4 个非合规条目未归档，其中测试、平台分支（部分 Windows/macOS/Android 实现）与外围文档只按已归档引用与文档推断；五篇注释覆盖 33 个归档文件，其余 57 个归档文件只在主文与检测映射中引用；未对 v2.7.9 与更早版本做 diff，标签对象与 commit 含 PGP 签名块但未验证；`doc/` 与 `src/openvpn/` 的默认值和分支差异只登记不裁定；未在真实 TLS 握手、证书链、插件、虚拟网卡、路由表或管理接口环境下运行任何组件。详见[机制与源码拆解.md](机制与源码拆解.md) 第 16 章、[检测映射.md](检测映射.md) 第 7 节与[来源说明](../../../参考资料/来源说明/红队与对抗/OpenVPN认证隧道与证书校验边界.md)。

## 来源与许可摘要

- 上游：<https://github.com/OpenVPN/openvpn>，标签 `v2.7.9`；固定标签：`v2.7.9`（该标签是 annotated tag，标签对象 `67dbeb2b3dfc359f2bcb05ca06d82f840cb201ef`，tagger 为 `Gert Doering <gert@greenie.muc.de>`，标签消息首行为 `2026.11.05 -- Version 2.7.9`，含 PGP 签名块（仅登记存在，签名未验证）。）；解引用提交：`7b60c2aa34992639691e3a2d651fe27301e2e9d5`；提交树：`30026b3351a604b34e48aa33bd2bb9ba06e995e8`；父提交：`9f23b92373bee5fe8fb9caa6375a2ec8d6449ad6`；作者与提交者：作者 `Gert Doering <gert@greenie.muc.de>`（2026-11-05T13:23:20+01:00，UTC 2026-11-05T12:23:20Z）；提交者 `Gert Doering <gert@greenie.muc.de>`（2026-11-05T14:07:25+01:00，UTC 2026-11-05T13:07:25Z）；提交主题：`OpenVPN Release 2.7.9`；正文：`version.m4, ChangeLog, Changes.md /  / Signed-off-by: Gert Doering <gert@greenie.muc.de>`；commit 对象含 `gpgsig` 签名块（未验证）；取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支。`COPYING`（3,820 字节、88 行）声明 OpenVPN 以 GPL 第 2 版分发并含 OpenSSL 链接例外与商标条款；`COPYRIGHT.GPL`（17,984 字节、338 行）为 GNU GPL 第 2 版全文；各源码文件头部另有 GPLv2 版权与许可声明；归档内未包含其它独立许可文件。 所选文件保持原样，未改动任何字符。
- 归档：`上游原文/openvpn-v2.7.9/` 共 90 个文件、2,651,137 字节、84,908 行，单文件最大 `src/openvpn/options.c`（316,346 字节、9,369 行），全部小于 5 MB；全部通过 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节并逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核；全部为合法 UTF-8、LF 换行、无 BOM、无 CR、非空、有末尾换行；11 个归档文件 20 行含上游自带禁用字面量，节选与自写文档均已避开。`SHA256SUMS.txt` 90 行、9,606 字节，自身 SHA-256 为 `a810dadabc75a37173465c321b77941c41333f907df09b526f5095982420df56`。
- 仅登记未复制：430 个未选合规候选与 4 个非合规条目（覆盖其余平台分支、测试、CI、脚本与外围文档）、构建与测试工具链、第三方系统组件、检测规则语法与外部公告；理由与替代说明见[来源说明](../../../参考资料/来源说明/红队与对抗/OpenVPN认证隧道与证书校验边界.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
