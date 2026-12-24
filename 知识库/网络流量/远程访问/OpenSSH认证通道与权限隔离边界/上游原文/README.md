# 上游原文说明：OpenSSH 10.6p2

本目录保存从 `OpenSSH` 上游固定版本选取的 90 个上游文件，供 [机制与源码拆解](../机制与源码拆解.md)、[检测映射](../检测映射.md) 与 [拆解注释](../拆解注释/README.md) 做行号核对。所有内容为静态阅读与本地文件哈希校验，未安装、未编译、未启动或执行 OpenSSH、任何依赖、构建工具、测试、模糊器或网络探测，未运行任何连接、密钥交换、认证、特权分离、转发或模糊测试，结论未执行、未实测。

## 固定版本与许可

- 上游仓库：`<https://github.com/openssh/openssh-portable>`（只读克隆 `sub_openssh`，未访问外部网页）
- 固定标签：`V_10_6_P2`（annotated tag，`git cat-file -t V_10_6_P2` 返回 `tag`）
- 标签对象：`e9c0339ed598bd96aa814be2c776b6c3c2357ab4`
- 标签者：`Damien Miller <djm@mindrot.org>`
- 标签时间：时间戳 `1793836660 +1100`（2026-11-04T23:57:40Z）
- 标签消息：`openssh-10.6p2`，附 `-----BEGIN SSH SIGNATURE-----` 签名文本；本专题未验证签名
- 解引用提交：`d449e662b6b8b8cb20e852d8084c269af1c5e8f1`
- 提交树：`925a7b2899addf770e8d044d3ef918fcf1d81403`；父提交：`3e616e0e8d1e109077bfd34e00bf7f19c2ab1f98`
- 提交作者与作者时间：`Damien Miller <djm@mindrot.org>`，`1793836635 +1100`（2026-11-04T23:57:15Z）
- 提交者与提交时间：`Damien Miller <djm@mindrot.org>`，`1793836646 +1100`（2026-11-04T23:57:26Z）
- 提交消息：`version`，附 `-----BEGIN SSH SIGNATURE-----` 签名文本；本专题未验证签名
- 取得与归档日期：2026-12-23
- 版本声明：`version.h` L3 定义 `SSH_VERSION "OpenSSH_10.6"`，L5 定义 `SSH_PORTABLE "p2"`，L6 定义 `SSH_RELEASE SSH_VERSION SSH_PORTABLE`；标签 `V_10_6_P2`、标签消息 `openssh-10.6p2` 与版本头一致，但两处 SSH 签名文本均未做密码学验证
- 许可：`LICENCE` L1-7 总声明所有组件为 BSD 或更宽松许可且不含 GPL 代码；L9-77 为 Tatu Ylonen 条款，L78-87 为 `ssh-keyscan` 的 BSD 风格条款，L88-114 为公开领域组件声明，L115-210 为若干 2 条款与 3 条款 BSD 文本，L211-410 为 Portable OpenSSH 附加许可（含 NetBSD 条款与 IBM 专利免疫段），L412 为文件尾行；`README.md` L35-43 列出 OpenSSL、LibreSSL、AWS-LC、BoringSSL 依赖及可选 zlib 与 libfido2，L76-81 为构建选项表，L85-89 给出安全问题报告邮箱 `openssh@openssh.com`；`README.privsep` L1-13 说明特权分离目的，L107-135 说明沙箱方式、特权分离用户与空目录默认值

## 选取与排除

固定提交下仓库对象树共 893 个条目，全部是 blob 文件、0 个 gitlink；其中 865 个条目模式为 `100644`、28 个为 `100755`。按“无 CR、非空、小于 5 MB 且为合法 UTF-8”筛选后的合规候选为 893 个，本目录归档其中 90 个文件，按主题分为六组，每组 15 个：协议与许可规范、版本和缓冲基础 15 个；传输层、密钥交换、密码与 MAC 15 个；用户认证、密钥材料、授权约束与撤销 15 个；客户端连接、主机密钥确认与 agent/mux 15 个；服务端配置、会话、特权分离 monitor 与沙箱 15 个；通道转发、SFTP/SCP 与运维工具 15 个。选取原则是覆盖从连接监听、传输层包与密钥交换、用户认证、公钥与证书授权、特权分离 monitor 与沙箱、会话与通道转发、客户端主机密钥与 agent 约束、SFTP/SCP 与运维工具的完整文本链路，并保留许可、版本头与协议说明文本；全部 90 个文件均位于固定提交树根目录。未归档整仓、未检出 Git 历史与其它分支。未选中的 803 个路径按顶层分布为：`regress/` 402 个（回归测试、单元测试与测试语料），根目录 226 个（其余源码、平台兼容层之外的构建文件与说明），`openbsd-compat/` 125 个（OpenBSD 兼容实现），`contrib/` 35 个（贡献脚本与辅助材料），`.github/` 14 个（工作流与模板），`m4/` 1 个（Autotools 宏）。未复制的测试语料、兼容实现、贡献材料与构建辅助文件不参与本专题的行号核对，因此涉及它们的结论仅按已归档文件中的引用说明，不外推为全仓实现细节。

## 分组体量

| 分组 | 文件数 | 字节数 | 行数 |
| --- | ---: | ---: | ---: |
| 协议与许可规范、版本和缓冲基础 | 15 | 135057 | 3759 |
| 传输层、密钥交换、密码与 MAC | 15 | 222241 | 8144 |
| 用户认证、密钥材料、授权约束与撤销 | 15 | 317874 | 11781 |
| 客户端连接、主机密钥确认与 agent/mux | 15 | 634731 | 22364 |
| 服务端配置、会话、特权分离 monitor 与沙箱 | 15 | 489841 | 17338 |
| 通道转发、SFTP/SCP 与运维工具 | 15 | 631989 | 23829 |
| 合计 | 90 | 2431733 | 87215 |

六组合计 90 个文件、2,431,733 字节、87,215 行。单文件最大为 `channels.c`（154,940 字节、5,506 行）。

## 全树扫描与归档统计

全树 893 个 blob 的扫描结果：含 CR 0 个、空文件 0 个、不小于 5 MB 0 个、不是合法 UTF-8 0 个、无末尾换行 3 个、按基本字节口径的合规候选 893 个；无末尾换行的 3 个文件均未选中，分别是 `regress/unittests/crypto/testdata/nistkats-44.json`、`regress/unittests/sshsig/testdata/namespace` 与 `regress/unittests/sshsig/testdata/signed-data`。禁用字面量按 K1～K7 类别码统计，全树命中 26 个文件、44 行；归档选中的 90 个文件中仅 4 个文件、共 10 行命中，分别为 K1 与 K6 类别：

| 文件 | 类别码与行号 |
| --- | --- |
| `PROTOCOL.mux` | K1：L282 |
| `authfile.c` | K6：L97、L99 |
| `sshconnect.c` | K6：L1288、L1290、L1329、L1331、L1725、L1727 |
| `servconf.c` | K1：L1014 |

其余 86 个归档文件在 K1～K7 类别下均为 0 处。五篇逐段注释的节选行已避开上述 10 行，其中 `PROTOCOL.mux` 选段止于 L21，`authfile.c` 与 `sshconnect.c` 选段均绕开对应禁用行，`servconf.c` 未纳入节选。自写 Markdown 与中文讲解不写禁用原词，仅使用类别码表述。

## 无末尾换行清单

无末尾换行：0 个文件。

90 个归档文件均无 CR，且均以换行字节结束，行尾为 LF。

## 校验文件说明

`SHA256SUMS.txt` 恰好 90 行、8617 字节，UTF-8 无 BOM、LF、末尾有换行；每行格式为“64 位小写 SHA-256 + 两个空格 + `openssh-V_10_6_P2/<路径>`”，按路径 Unicode 码点排序，不包含本说明页与 `SHA256SUMS.txt` 自身（归档的上游文件 `openssh-V_10_6_P2/README.md` 已列入清单）。`SHA256SUMS.txt` 自身 SHA-256 为 `15bc436f38a979e2a438a79e622f51621aa5aa81e749cc7945c70a3dad072702`。首行为：

`5bb5b160726ef5756e4f32fe95b35249c294962419650f48d05134b486d27ccb  openssh-V_10_6_P2/LICENCE`

末行为：

`77a00bea909eab0190e68baaae661beb25f40f148c6b079834b79a0b7693f7fc  openssh-V_10_6_P2/version.h`

## 标记词与禁用语汇说明

本专题以类别码 K1～K7 指代七类禁用字面量：K1 为待办标记类，K2 为修复标记类，K3 为待定占位类，K4 为中文占位补写类，K5 为 HTML 注释起始标记类，K6 为双重 at 符号类，K7 为节选标记前缀类。自写 Markdown 中只出现类别码，不出现原词；逐段注释节选按归档原文逐行抽取，抽取前已检查所选区间不含 K1～K7 任一原词。归档原文中的 10 处命中均为 K1 或 K6，集中在四个核心文件中，已在上表逐文件逐行登记。

## 取得方式与静态边界

90 个归档文件全部由 `git cat-file blob HEAD:<路径>` 从固定提交对象库读取原始字节并写入专题 `上游原文/openssh-V_10_6_P2/<路径>`，不复制工作区文件、不做换行或编码转换；逐文件用 `sha1("blob " + 长度 + "\0" + 原始字节)` 与对象树 blob SHA-1 复核一致，并计算 SHA-256 写入 `SHA256SUMS.txt`。归档文件全部为合法 UTF-8、无 CR、无空文件、全部小于 5 MB；无末尾换行为 0 个文件，90 个归档文件均以换行字节结束，行尾为 LF。全部工作仅为静态阅读、原始字节归档、文本哈希与行号核对，未安装、未编译、未启动或执行 OpenSSH、任何依赖、构建工具、测试、模糊器或网络探测，未执行、未实测任何连接、密钥交换、认证、特权分离或转发行为。

## 复验方法

复验时，先用只读方式从 `git cat-file -p V_10_6_P2` 核对标签对象 `e9c0339ed598bd96aa814be2c776b6c3c2357ab4` 与解引用提交 `d449e662b6b8b8cb20e852d8084c269af1c5e8f1`，用 `git cat-file -p d449e662b6b8b8cb20e852d8084c269af1c5e8f1^{tree}` 或等价的对象树读取核对条目总数 893、全部为 blob 且 0 个 gitlink；再对 `上游原文/openssh-V_10_6_P2/` 下每个文件计算 SHA-256，并与 `上游原文/SHA256SUMS.txt` 的 90 行逐行比较，同时核对行数 90、格式“哈希+两个空格+openssh-V_10_6_P2/路径”、按路径码点排序以及 `SHA256SUMS.txt` 自身哈希 `15bc436f38a979e2a438a79e622f51621aa5aa81e749cc7945c70a3dad072702`。对单个文件可用 `git cat-file blob d449e662b6b8b8cb20e852d8084c269af1c5e8f1:<路径>` 与归档字节比较，并核对 `sha1("blob " + 长度 + "\0" + 字节)` 等于 `git ls-tree` 中的 blob SHA-1；最后用只读文本统计核对无 CR、合法 UTF-8、非空、小于 5 MB、无末尾换行 0 个文件，以及 4 个文件 10 行的禁用字面量行号。全部复验仅使用只读 Git 与本地哈希工具，不执行任何 OpenSSH 功能。

## 完整文件清单

### 协议与许可规范、版本和缓冲基础（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `LICENCE` | 21140 | 412 |
| `README.md` | 5666 | 89 |
| `README.privsep` | 8181 | 173 |
| `PROTOCOL` | 25246 | 721 |
| `PROTOCOL.agent` | 4061 | 107 |
| `PROTOCOL.key` | 1618 | 71 |
| `PROTOCOL.krl` | 7037 | 222 |
| `PROTOCOL.mux` | 8997 | 296 |
| `PROTOCOL.sshsig` | 3425 | 100 |
| `PROTOCOL.u2f` | 11080 | 309 |
| `ssh2.h` | 5984 | 180 |
| `version.h` | 172 | 6 |
| `pathnames.h` | 6558 | 194 |
| `sshbuf.h` | 15217 | 432 |
| `sshbuf.c` | 10675 | 447 |

### 传输层、密钥交换、密码与 MAC（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `packet.h` | 7475 | 211 |
| `packet.c` | 85461 | 3138 |
| `kex.h` | 10328 | 299 |
| `kex.c` | 40217 | 1481 |
| `kex-names.c` | 8671 | 334 |
| `kexgen.c` | 11487 | 396 |
| `kexc25519.c` | 5891 | 199 |
| `cipher.h` | 3216 | 77 |
| `cipher.c` | 12373 | 473 |
| `chacha.c` | 5405 | 218 |
| `poly1305.c` | 4623 | 157 |
| `mac.h` | 2007 | 53 |
| `mac.c` | 7219 | 255 |
| `sshbuf-getput-basic.c` | 13280 | 669 |
| `sshbuf-getput-crypto.c` | 4588 | 184 |

### 用户认证、密钥材料、授权约束与撤销（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `auth2.c` | 22753 | 817 |
| `auth.h` | 8371 | 249 |
| `auth.c` | 22032 | 787 |
| `auth2-passwd.c` | 2501 | 79 |
| `auth2-kbdint.c` | 2298 | 71 |
| `auth2-chall.c` | 9698 | 368 |
| `auth2-pubkey.c` | 27299 | 916 |
| `auth2-pubkeyfile.c` | 14568 | 513 |
| `auth-options.c` | 24064 | 911 |
| `auth-options.h` | 3155 | 106 |
| `sshkey.c` | 93387 | 3732 |
| `sshkey.h` | 12399 | 341 |
| `authfile.c` | 12616 | 521 |
| `hostfile.c` | 26290 | 982 |
| `krl.c` | 36443 | 1388 |

### 客户端连接、主机密钥确认与 agent/mux（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `ssh.c` | 75618 | 2510 |
| `sshconnect.c` | 52730 | 1809 |
| `sshconnect.h` | 3658 | 108 |
| `sshconnect2.c` | 70476 | 2508 |
| `readconf.c` | 114549 | 3968 |
| `readconf.h` | 9563 | 268 |
| `readpass.c` | 8538 | 330 |
| `ssh-keysign.c` | 8248 | 308 |
| `ssh-agent.c` | 72327 | 2669 |
| `ssh-add.c` | 28011 | 1071 |
| `misc-agent.c` | 12095 | 483 |
| `authfd.c` | 21332 | 826 |
| `authfd.h` | 4262 | 124 |
| `mux.c` | 67680 | 2489 |
| `clientloop.c` | 85644 | 2893 |

### 服务端配置、会话、特权分离 monitor 与沙箱（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `sshd.c` | 54307 | 1946 |
| `sshd-session.c` | 38111 | 1359 |
| `sshd-auth.c` | 21703 | 842 |
| `servconf.c` | 127261 | 4525 |
| `servconf.h` | 22723 | 461 |
| `monitor.c` | 56957 | 2095 |
| `monitor.h` | 4283 | 106 |
| `monitor_wrap.c` | 30825 | 1205 |
| `monitor_wrap.h` | 4390 | 114 |
| `monitor_fdpass.c` | 4564 | 176 |
| `session.c` | 68162 | 2692 |
| `session.h` | 2661 | 84 |
| `serverloop.c` | 29065 | 923 |
| `sandbox-seccomp-filter.c` | 17446 | 573 |
| `uidswap.c` | 7383 | 237 |

### 通道转发、SFTP/SCP 与运维工具（15 个）

| 路径 | 字节 | 行数 |
| --- | ---: | ---: |
| `channels.c` | 154940 | 5506 |
| `channels.h` | 16000 | 411 |
| `nchan.c` | 12155 | 443 |
| `sftp-server.c` | 53791 | 2127 |
| `sftp-server-main.c` | 1462 | 52 |
| `sftp-client.c` | 81397 | 3047 |
| `sftp-realpath.c` | 6096 | 225 |
| `sftp.c` | 67225 | 2772 |
| `scp.c` | 55242 | 2281 |
| `ssh-keygen.c` | 110593 | 4000 |
| `ssh-keyscan.c` | 19904 | 847 |
| `ssh-sk-client.c` | 12068 | 500 |
| `ssh-sk.c` | 23059 | 883 |
| `ssh-pkcs11-client.c` | 12404 | 493 |
| `sftp-usergroup.c` | 5653 | 242 |

<!-- kb-navigation:start -->

- [openssh-V_10_6_P2/](openssh-V_10_6_P2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
