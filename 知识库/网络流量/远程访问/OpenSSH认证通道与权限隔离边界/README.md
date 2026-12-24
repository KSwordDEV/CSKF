# OpenSSH 认证通道与权限隔离边界

本专题以 OpenSSH Portable 上游仓库标签 `V_10_6_P2`（annotated tag 对象 `e9c0339ed598bd96aa814be2c776b6c3c2357ab4`，解引用提交 `d449e662b6b8b8cb20e852d8084c269af1c5e8f1`，提交日期 2026-11-04）为唯一文本样本，拆解 SSH 传输包与算法协商、用户认证状态机、公钥/证书与授权选项、KRL 撤销、sshd 连接准入与来源惩罚、三进程特权分离与 monitor RPC 白名单、keystate 导入与降权沙箱、会话与通道转发、agent 目标约束、ControlMaster 与 SFTP/SCP 及运维工具等环节的检查点与边界。专题重点不在“怎样登录或配置 sshd”，而在“不可信网络字节如何被解析为认证材料与转发请求、跨权限的边界在哪一行被判断、哪些请求必须回到特权 monitor、异常输入落到哪个错误或断开路径、日志与文件证据能证明什么、哪些结论只是静态推演”。

全部内容来自固定提交的源码、协议文本、许可与说明文档的静态阅读、字节归档、哈希核对与行号分析。未安装、未编译、未启动或执行 OpenSSH、任何依赖库、构建工具、测试、模糊器或网络探测；没有运行任何 SSH 连接、密钥交换、认证、特权分离、端口转发、SFTP 或 SCP 交互；本专题全部机制结论未执行、未实测。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文（16 章）：专题定位/固定版本/静态边界、归档取舍与证据口径、包协议与认证加密、版本交换/KEXINIT/strict KEX、用户认证状态机、公钥证书与授权选项/KRL、配置解析与 Match/Include、sshd 准入与三进程结构、monitor RPC、keystate 与降权、chroot/uid/seccomp/ pledge 沙箱、会话通道与环境/PTY/子系统/X11、转发与 SOCKS/通道窗口、客户端主机密钥与 agent/mux、SFTP/SCP 与运维工具/版本许可、检测衔接与缺口 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的篇目索引、节选数与覆盖文件/行号范围、与主文章节对应、复验方法及证据状态 |
| [拆解注释/01-协议规范缓冲与传输协商注释.md](拆解注释/01-协议规范缓冲与传输协商注释.md) | `LICENCE`、`version.h`、`PROTOCOL` 系列、`ssh2.h` 的消息号与消息分区、`sshbuf` 上限与分配检查、`packet.c` 重协商与包封装、`kex.c` strict KEX 与算法协商、`cipher.c`/`mac.c` 认证与标签比较、缓冲取用与曲线点校验（21 处节选） |
| [拆解注释/02-用户认证授权约束与密钥材料注释.md](拆解注释/02-用户认证授权约束与密钥材料注释.md) | `auth2.c` 认证请求与完成路径、`auth2-pubkey.c`/`auth2-pubkeyfile.c` 公钥与 authorized_keys 匹配、`auth-options.c` 授权选项解析合并、`auth.c` 日志与 root/吊销策略、口令与键盘交互、`sshkey.c` 证书时间窗、`authfile.c` 私钥权限、`hostfile.c` 主机名哈希与匹配、`krl.c` 解析与撤销判定（20 处节选） |
| [拆解注释/03-特权分离monitor会话与沙箱注释.md](拆解注释/03-特权分离monitor会话与沙箱注释.md) | `README.privsep` 三进程职责、`sshd.c` 子进程退出与来源惩罚、`sshd-session.c` 预认证/后认证分叉、`sshd-auth.c` 降权 chroot、`monitor.h` 请求表、`monitor.c` 分派/白名单/keyallowed/keyverify/keystate、`monitor_wrap.c` 消息长度、`sandbox-seccomp-filter.c` rlimit 与 no_new_privs、`session.c` 权限初始化与环境、`serverloop.c` direct-tcpip 入口（20 处节选） |
| [拆解注释/04-客户端主机密钥agent与mux注释.md](拆解注释/04-客户端主机密钥agent与mux注释.md) | `sshconnect.c` 主机密钥确认、严格模式、变更警告与不安全继续降级、`sshconnect2.c` 公钥签名算法与签名数据、`readconf.c` Match 条件与 Include/深度/权限、`ssh-agent.c` 跳点与目的约束及 session-bind、`ssh-keysign.c` 请求校验、`readpass.c`、`authfd.c` 约束编码、`ssh-add.c` 约束解析、`mux.c` hello 与新会话（24 处节选） |
| [拆解注释/05-通道转发SFTP与运维工具注释.md](拆解注释/05-通道转发SFTP与运维工具注释.md) | `channels.c` 双向转发许可、SOCKS4/4A、SOCKS5、远程匹配与本地连接、`nchan.c` 通道回收、`serverloop.c` 全局请求、`sftp-server.c` 只读/拒绝/允许列表、读写、rename 竞态、copy-data、消息帧、`sftp-client.c` 初始化与下载、`sftp-realpath.c` 循环上限、`scp.c` 通配与用户名检查、`ssh-keygen.c` KRL、`ssh-keyscan.c`、`sftp.c` 分词、`ssh-sk.c`、`ssh-pkcs11-client.c`（23 处节选） |
| [检测映射.md](检测映射.md) | 观测层次与数据源、关键配置/字段/输出判据、核心日志/结果/文件/网络证据、C1～C9 行为链、日志指标与审计观测点、查询与验证方向草稿（未执行，不是可部署规则）、盲区与隔离验证设计（未执行） |
| [上游原文/README.md](上游原文/README.md) | 固定标签元数据、版本与许可、全树扫描统计、六组体量、90 个归档文件完整清单（路径/字节/行数）、K1～K7 禁用字面量逐文件行号、无末尾换行说明、SHA 清单信息与复验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 90 个归档上游文件的 SHA-256，路径相对 `上游原文/`，格式为 `openssh-V_10_6_P2/<路径>`，按路径码点排序 |
| [来源说明](../../../参考资料/来源说明/红队与对抗/OpenSSH认证通道与权限隔离边界.md) | 已归档来源、仅登记未复制的来源、取得方式与校验、未执行声明、已知缺口 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 章，建立共同前提：固定标签 `V_10_6_P2` 的标签对象与解引用提交、90 个归档文件的六组选取口径、893 个 blob 的全树扫描结果、`SHA256SUMS.txt` 校验方式与静态阅读边界。
2. 再读主文第 3～4 章，掌握包长/填充/EtM/认证加密、重协商限制、KEXINIT 与 strict KEX 顺序约束；配合 [01 注释](拆解注释/01-协议规范缓冲与传输协商注释.md) 逐段核对原文。
3. 接着读主文第 5～7 章，理解认证尝试上限、无效用户处理、公钥/证书/KRL、authorized_keys 选项以及配置 Match/Include 边界；配合 [02 注释](拆解注释/02-用户认证授权约束与密钥材料注释.md)。
4. 然后读主文第 8～12 章，掌握 sshd listener 与来源惩罚、三进程结构、monitor 请求白名单、keystate 导入、降权与 seccomp/pledge 沙箱、会话通道与转发入口；配合 [03 注释](拆解注释/03-特权分离monitor会话与沙箱注释.md)。
5. 再读主文第 13～15 章，理解通道转发与 SOCKS、客户端主机密钥确认、agent 目的约束与 mux、SFTP/SCP 路径边界、运维工具与许可；配合 [04 注释](拆解注释/04-客户端主机密钥agent与mux注释.md) 与 [05 注释](拆解注释/05-通道转发SFTP与运维工具注释.md)。
6. 最后读主文第 16 章与 [检测映射.md](检测映射.md)，把观测点、C1～C9 行为链、盲区与隔离验证设计对应起来；所有查询与验证方向均未执行、未实测，不得直接当作可部署规则使用。

## 证据状态

- 证据来源：固定提交 `d449e662b6b8b8cb20e852d8084c269af1c5e8f1` 的 90 个归档文件，均为合法 UTF-8、无 CR、非空、小于 5 MB；无末尾换行为 0 个文件，90 个归档文件均以换行字节结束，行尾为 LF。
- 归档统计：90 个文件、2,431,733 字节、87,215 行；六组各 15 个文件；单文件最大 `channels.c`（154,940 字节、5,506 行）；六组体量见 `上游原文/README.md`。
- 全树扫描：固定提交对象树共 893 个条目，全部为 blob、0 个 gitlink（865 个 `100644`、28 个 `100755`）；含 CR 0 个、空文件 0 个、不小于 5 MB 0 个、非合法 UTF-8 0 个；无末尾换行 3 个，全部为未选中的 `regress/` 测试数据。
- 校验状态：`SHA256SUMS.txt` 90 行、8,617 字节，自身 SHA-256 `15bc436f38a979e2a438a79e622f51621aa5aa81e749cc7945c70a3dad072702`；首行为 `5bb5b160726ef5756e4f32fe95b35249c294962419650f48d05134b486d27ccb  openssh-V_10_6_P2/LICENCE`，末行为 `77a00bea909eab0190e68baaae661beb25f40f148c6b079834b79a0b7693f7fc  openssh-V_10_6_P2/version.h`。
- 禁用语汇：全树按 K1～K7 类别码命中 26 个文件、44 行；归档中仅 4 个文件、共 10 行命中：`PROTOCOL.mux`（K1：L282）、`authfile.c`（K6：L97、L99）、`sshconnect.c`（K6：L1288、L1290、L1329、L1331、L1725、L1727）、`servconf.c`（K1：L1014）。五篇注释节选全部避开这些行，自写 Markdown 仅用 K1～K7 类别码。
- 证据性质：全部为静态阅读、文本哈希与行号核对；未安装、未编译、未启动或执行 OpenSSH、任何依赖或测试，未执行、未实测任何行为链、查询或规则；标签与提交中的 SSH 签名文本均未验证，未访问外部网页、公告或缺陷库。

## 来源与许可摘要

- 上游：`<https://github.com/openssh/openssh-portable>`，固定标签 `V_10_6_P2`（annotated tag 对象 `e9c0339ed598bd96aa814be2c776b6c3c2357ab4`，标签者 `Damien Miller <djm@mindrot.org>`，标签时间 `1793836660 +1100`，即 2026-11-04T23:57:40Z，标签消息 `openssh-10.6p2`，附 SSH 签名文本未验证）；解引用提交 `d449e662b6b8b8cb20e852d8084c269af1c5e8f1`，提交树 `925a7b2899addf770e8d044d3ef918fcf1d81403`，父提交 `3e616e0e8d1e109077bfd34e00bf7f19c2ab1f98`，作者与提交者均为 `Damien Miller <djm@mindrot.org>`，作者时间 `1793836635 +1100`（2026-11-04T23:57:15Z），提交者时间 `1793836646 +1100`（2026-11-04T23:57:26Z），提交消息 `version`，附 SSH 签名文本未验证；取得与归档日期 2026-12-23。
- 许可：`LICENCE` L1-7 总声明所有组件为 BSD 或更宽松许可且不含 GPL 代码；L9-77 为 Tatu Ylonen 条款，L78-87 为 `ssh-keyscan` 的 BSD 风格条款，L88-114 为公开领域声明，L115-210 为若干 2 条款与 3 条款 BSD 文本，L211-410 为 Portable OpenSSH 附加许可（含 NetBSD 条款与 IBM 专利免疫段）；`LICENCE` 全文随归档保留，归档原文、逐行节选与中文注释的再分发应保留版权与许可声明，本专题不对许可文本作法律解释。
- 版本与依赖说明：`version.h` L3 定义 `SSH_VERSION "OpenSSH_10.6"`，L5 定义 `SSH_PORTABLE "p2"`，L6 拼接为完整发行串；`README.md` L35-43 列出 OpenSSL、LibreSSL、AWS-LC、BoringSSL 依赖及可选 zlib 与 libfido2，L76-81 为构建选项表，L85-89 为安全联系邮箱；`README.privsep` 说明特权分离职责、三进程与沙箱默认值。两处 SSH 签名文本均未做密码学验证，未访问外部网页补证。
- 更多细节见 [来源说明](../../../参考资料/来源说明/红队与对抗/OpenSSH认证通道与权限隔离边界.md)、[上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 相邻目录

- 上级分类：[网络流量](../../README.md)
- 同层相关专题：[rsync协议解析与路径边界](../../文件传输/rsync协议解析与路径边界/README.md)、[横向移动机制](../../网络与内网移动/横向移动机制/README.md)、[Sliver源码架构](../../控制通道与远程任务/Sliver源码架构/README.md)
- 相关命令卡：[OpenVPN配置与连通性检查](../../网络基础设施攻击面/命令卡/OpenVPN配置与连通性检查.md)、[WireGuard配置与接口检查](../../网络基础设施攻击面/命令卡/WireGuard配置与接口检查.md)
- 上级领域：[知识库](../../../README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
