# OpenVPN 认证隧道与证书校验边界 上游原文说明（v2.7.9，固定提交归档）

本页记录 OpenVPN 认证隧道与证书校验边界 专题归档上游原文的固定版本、元数据、许可、选取范围、分组体量、90 个归档文件清单、SHA-256 校验方式、禁用字面量行登记与静态边界。全部内容来自公开仓库固定提交的源码、文档与构建文本的静态阅读与本地哈希校验；未安装、未编译、未启动或执行任何被分析组件、依赖、构建工具或测试，全部结论未执行、未实测。行号均为相对归档根目录 `openvpn-v2.7.9` 的 1-based 行号。

## 一、固定版本与提交元数据

- 上游仓库：<https://github.com/OpenVPN/openvpn>
- 固定标签：`v2.7.9`（该标签是 annotated tag，标签对象 `67dbeb2b3dfc359f2bcb05ca06d82f840cb201ef`，tagger 为 `Gert Doering <gert@greenie.muc.de>`，标签消息首行为 `2026.11.05 -- Version 2.7.9`，含 PGP 签名块（仅登记存在，签名未验证）。）
- 解引用提交：`7b60c2aa34992639691e3a2d651fe27301e2e9d5`
- 提交树：`30026b3351a604b34e48aa33bd2bb9ba06e995e8`；父提交：`9f23b92373bee5fe8fb9caa6375a2ec8d6449ad6`
- 作者与提交者：作者 `Gert Doering <gert@greenie.muc.de>`（2026-11-05T13:23:20+01:00，UTC 2026-11-05T12:23:20Z）；提交者 `Gert Doering <gert@greenie.muc.de>`（2026-11-05T14:07:25+01:00，UTC 2026-11-05T13:07:25Z）
- 提交主题：`OpenVPN Release 2.7.9`；正文：`version.m4, ChangeLog, Changes.md /  / Signed-off-by: Gert Doering <gert@greenie.muc.de>`；commit 对象含 `gpgsig` 签名块（未验证）
- 取得与归档日期：2026-12-30；取得方式为在会话工作目录浅克隆固定标签并用只读 Git 命令核对标签类型与提交对象，只读取固定提交文件，未检出历史与其它分支
- 版本声明位置：版本号在根目录 version.m4 第 4-6 行以 PRODUCT_VERSION_MAJOR、PRODUCT_VERSION_MINOR、PRODUCT_VERSION_PATCH 定义为 2、7、.9，第 11 行给出 Windows 资源版本 2,7,9,0；configure.ac 第 27-28 行通过 m4_include(version.m4) 与 AC_INIT 派生版本字符串，CMakeLists.txt 第 134-142 行用 contrib/cmake/parse-version.m4.py 解析同一文件。
- 归档体量：90 个文件、2,651,137 字节、84,908 行；单文件最大 `src/openvpn/options.c`（316,346 字节、9,369 行）

## 二、许可与项目声明

- `COPYING`（3,820 字节、88 行）
- `COPYRIGHT.GPL`（17,984 字节、338 行）
- 根许可文件 COPYING 声明 OpenVPN 以 GPL 第 2 版分发并含 OpenSSL 链接例外与商标条款；COPYRIGHT.GPL 为 GNU GPL 第 2 版全文；各源码文件头部另有 GPLv2 版权与许可声明。
- 本专题只引用许可文本与项目声明，未对许可作法律解释；归档文件与逐行节选的再分发应自行核实相应许可的保留与署名义务。

## 三、全树统计与选取范围

- 固定提交对象树共 **524** 个条目（blob 524 个，gitlink 0 个，符号链接 0 个）；blob 总字节 **5,874,991**，合法 UTF-8 文本按 `splitlines()` 计 **188,288** 行
- 全树属性：空文件 3 个；含 CR 1 个；非合法 UTF-8 1 个；非空且无末尾换行 2 个（含非 UTF-8 原始字节）；含 BOM 0 个；大小不低于 5,000,000 字节 0 个；路径含禁用字面量 0 个
- 合规候选（非空、无 CR、无 BOM、合法 UTF-8、小于 5 MB 且路径不含禁用字面量）共 **520** 个；本专题归档 **90** 个，未选合规候选 **430** 个；未选条目合计 **434** 个（含 4 个非合规条目）
- 归档体量：90 个文件、2,651,137 字节、84,908 行；归档中无末尾换行文件 0 个；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB
- 全树含禁用字面量的文件 32 个、89 行；归档内含禁用字面量的文件 11 个、20 行，逐行登记见第七节
- 选取原则：以版本与许可元数据、构建与配置文本、核心机制源码、协议/格式解析、策略与运行时边界为主线精选 90 个文件；测试夹具、CI、未涉及的平台分支与生成脚本未归档，未逐项核对其行为

## 四、归档分组与体量

| 分组 | 文件数 | 字节 | 行数 |
| --- | ---: | ---: | ---: |
| 1. 版本、许可与构建元数据 | 9 | 115,768 | 3,517 |
| 2. 控制通道 TLS 握手与证书校验核心 | 13 | 429,221 | 13,997 |
| 3. 认证插件、令牌与外部密钥接口 | 14 | 232,449 | 7,843 |
| 4. 选项解析、初始化与运行状态 | 6 | 529,141 | 16,723 |
| 5. 数据通道加密、包处理与控制通道封装 | 14 | 292,103 | 9,605 |
| 6. 多实例会话、推送与管理接口 | 10 | 434,405 | 14,585 |
| 7. 虚拟网卡与路由边界 | 4 | 333,860 | 11,460 |
| 8. 手册与设计文档 | 18 | 270,018 | 6,751 |
| 9. 样例配置 | 2 | 14,172 | 427 |
| 合计 | 90 | 2,651,137 | 84,908 |

## 五、90 个归档文件清单

### 5.1 版本、许可与构建元数据

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `README` | 2,202 | 76 |
| `COPYING` | 3,820 | 88 |
| `COPYRIGHT.GPL` | 17,984 | 338 |
| `version.m4` | 661 | 15 |
| `configure.ac` | 41,963 | 1,416 |
| `CMakeLists.txt` | 33,405 | 988 |
| `src/openvpn/Makefile.am` | 4,288 | 172 |
| `include/Makefile.am` | 545 | 18 |
| `config.h.cmake.in` | 10,900 | 406 |

### 5.2 控制通道 TLS 握手与证书校验核心

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/openvpn/ssl.c` | 133,318 | 4,410 |
| `src/openvpn/ssl.h` | 19,197 | 572 |
| `src/openvpn/ssl_common.h` | 27,756 | 760 |
| `src/openvpn/ssl_backend.h` | 19,303 | 556 |
| `src/openvpn/ssl_openssl.c` | 76,265 | 2,803 |
| `src/openvpn/ssl_pkt.c` | 19,539 | 602 |
| `src/openvpn/ssl_pkt.h` | 12,213 | 322 |
| `src/openvpn/ssl_ncp.c` | 19,246 | 633 |
| `src/openvpn/ssl_verify.c` | 55,461 | 1,873 |
| `src/openvpn/ssl_verify.h` | 9,152 | 286 |
| `src/openvpn/ssl_verify_backend.h` | 9,833 | 268 |
| `src/openvpn/ssl_verify_openssl.c` | 24,996 | 837 |
| `src/openvpn/ssl_verify_openssl.h` | 2,942 | 75 |

### 5.3 认证插件、令牌与外部密钥接口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/openvpn/auth_token.c` | 15,557 | 494 |
| `src/openvpn/auth_token.h` | 4,913 | 135 |
| `src/openvpn/plugin.c` | 28,290 | 1,024 |
| `src/openvpn/plugin.h` | 5,061 | 203 |
| `include/openvpn-plugin.h.in` | 27,800 | 809 |
| `include/openvpn-msg.h` | 4,117 | 195 |
| `src/openvpn/pkcs11.c` | 23,574 | 824 |
| `src/openvpn/pkcs11_openssl.c` | 12,809 | 472 |
| `src/openvpn/cryptoapi.c` | 18,723 | 627 |
| `src/openvpn/xkey_provider.c` | 38,481 | 1,274 |
| `src/openvpn/xkey_common.h` | 7,434 | 187 |
| `src/plugins/auth-pam/auth-pam.c` | 29,455 | 1,064 |
| `src/plugins/auth-pam/README.auth-pam` | 4,061 | 114 |
| `sample/sample-plugins/defer/multi-auth.c` | 12,174 | 421 |

### 5.4 选项解析、初始化与运行状态

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/openvpn/options.c` | 316,346 | 9,369 |
| `src/openvpn/options.h` | 31,124 | 1,001 |
| `src/openvpn/options_parse.c` | 17,827 | 596 |
| `src/openvpn/options_util.c` | 8,084 | 297 |
| `src/openvpn/init.c` | 144,683 | 5,059 |
| `src/openvpn/openvpn.c` | 11,077 | 401 |

### 5.5 数据通道加密、包处理与控制通道封装

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/openvpn/crypto.c` | 57,808 | 1,931 |
| `src/openvpn/crypto.h` | 29,554 | 773 |
| `src/openvpn/crypto_backend.h` | 21,145 | 729 |
| `src/openvpn/crypto_openssl.c` | 36,829 | 1,490 |
| `src/openvpn/crypto_epoch.c` | 17,110 | 459 |
| `src/openvpn/crypto_epoch.h` | 5,871 | 146 |
| `src/openvpn/packet_id.c` | 18,401 | 694 |
| `src/openvpn/packet_id.h` | 10,723 | 361 |
| `src/openvpn/proto.c` | 5,826 | 215 |
| `src/openvpn/proto.h` | 9,652 | 319 |
| `src/openvpn/reliable.c` | 23,891 | 888 |
| `src/openvpn/reliable.h` | 18,293 | 564 |
| `src/openvpn/tls_crypt.c` | 27,536 | 805 |
| `src/openvpn/tls_crypt.h` | 9,464 | 231 |

### 5.6 多实例会话、推送与管理接口

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/openvpn/multi.c` | 140,165 | 4,457 |
| `src/openvpn/multi.h` | 22,028 | 717 |
| `src/openvpn/multi_io.c` | 18,686 | 676 |
| `src/openvpn/session_id.c` | 1,743 | 57 |
| `src/openvpn/session_id.h` | 2,279 | 80 |
| `src/openvpn/manage.c` | 121,543 | 4,389 |
| `src/openvpn/manage.h` | 16,147 | 510 |
| `src/openvpn/push.c` | 37,831 | 1,231 |
| `src/openvpn/push.h` | 5,592 | 149 |
| `src/openvpn/forward.c` | 68,391 | 2,319 |

### 5.7 虚拟网卡与路由边界

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `src/openvpn/tun.c` | 182,686 | 6,322 |
| `src/openvpn/tun.h` | 16,332 | 640 |
| `src/openvpn/route.c` | 120,917 | 4,054 |
| `src/openvpn/route.h` | 13,925 | 444 |

### 5.8 手册与设计文档

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `doc/man-sections/tls-options.rst` | 32,954 | 791 |
| `doc/man-sections/server-options.rst` | 35,092 | 820 |
| `doc/man-sections/client-options.rst` | 25,594 | 617 |
| `doc/man-sections/plugin-options.rst` | 2,855 | 66 |
| `doc/man-sections/script-options.rst` | 42,545 | 1,008 |
| `doc/man-sections/management-options.rst` | 5,216 | 136 |
| `doc/man-sections/encryption-options.rst` | 4,244 | 136 |
| `doc/man-sections/cipher-negotiation.rst` | 5,255 | 101 |
| `doc/man-sections/renegotiation.rst` | 2,768 | 60 |
| `doc/man-sections/example-fingerprint.rst` | 6,440 | 186 |
| `doc/man-sections/generic-options.rst` | 19,375 | 477 |
| `doc/man-sections/protocol-options.rst` | 10,731 | 232 |
| `doc/man-sections/pkcs11-options.rst` | 2,894 | 85 |
| `doc/man-sections/log-options.rst` | 2,767 | 73 |
| `doc/man-sections/inline-files.rst` | 834 | 25 |
| `doc/management-notes.txt` | 56,061 | 1,551 |
| `doc/tls-crypt-v2.txt` | 10,620 | 236 |
| `doc/tests/authentication-plugins.md` | 3,773 | 151 |

### 5.9 样例配置

| 路径 | 字节 | 行 |
| --- | ---: | ---: |
| `sample/sample-config-files/server.conf` | 10,659 | 306 |
| `sample/sample-config-files/client.conf` | 3,513 | 121 |

## 六、SHA-256 清单与校验

- 清单路径：`上游原文/SHA256SUMS.txt`；共 90 行、9,606 字节；自身 SHA-256 为 `a810dadabc75a37173465c321b77941c41333f907df09b526f5095982420df56`
- 首行：`21556b8603fb1ae94299f38df3ed72db1f26c43d03f9774f72711b6042f579d0  openvpn-v2.7.9/CMakeLists.txt`
- 末行：`5a5e9594c6820656c7338ea14e12e6bac36e072ee7d369df0dd61c5d4bbdea18  openvpn-v2.7.9/version.m4`
- 格式与排序：每行以两个空格分隔 64 位小写十六进制 SHA-256 与 `tagdir/相对路径`，按路径码点排序；不包含 `上游原文/README.md` 与清单自身
- 校验结果：90 个归档文件 SHA-256 逐项一致；归档字节与固定提交 blob 逐字节一致；以 `sha1("blob " + 长度 + "\0" + 原始字节)` 复核对象 SHA-1 全部一致；归档全部为合法 UTF-8、无 BOM、无 CR、非空、小于 5 MB、有末尾换行；归档中无末尾换行列 0 个
- 复验方法：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`，或用 Python 读取清单逐行计算比较；清单自身哈希单独对 `SHA256SUMS.txt` 计算并对照上文数值

## 七、归档禁用字面量行登记

归档原文保留上游自带的标记词与注释起始符；自写文档与五篇注释节选均避开这些行。以下按归档相对路径登记行号（原词不在本页写出）：

- `CMakeLists.txt`：第 404 行
- `config.h.cmake.in`：第 366、369 行
- `include/openvpn-msg.h`：第 147 行
- `src/openvpn/init.c`：第 546 行
- `src/openvpn/multi.c`：第 2370、2425、3427 行
- `src/openvpn/options.h`：第 741、744、745 行
- `src/openvpn/route.c`：第 1653、1672、1718、2659、3823 行
- `src/openvpn/ssl_pkt.c`：第 250 行
- `src/openvpn/ssl_verify.c`：第 94 行
- `src/openvpn/ssl_verify.h`：第 260 行
- `src/openvpn/tun.c`：第 773 行

以上 11 个文件共 20 行；五篇注释的节选区间已避开全部登记行，自写文档未引用原词。

## 八、文档关系与静态边界

- 专题入口：[专题 README](../README.md)；机制主线：[机制与源码拆解](../机制与源码拆解.md)；观测设计：[检测映射](../检测映射.md)；节选索引：[拆解注释/README.md](../拆解注释/README.md)；来源说明：[OpenVPN认证隧道与证书校验边界](../../../../参考资料/来源说明/红队与对抗/OpenVPN认证隧道与证书校验边界.md)
- 归档原文只作为静态阅读与逐行节选的证据，全部结论未执行、未实测；未安装、未编译、未运行任何被分析组件、构建工具、测试或隔离环境，未访问任何外部公告或签名验证服务。

<!-- kb-navigation:start -->

- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
