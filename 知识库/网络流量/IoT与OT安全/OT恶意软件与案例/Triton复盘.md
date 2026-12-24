# Triton / TRISIS 公开报告复盘（R-DEEP-028）

## 1. 标题与范围

本页按 FireEye/Mandiant 公开静态分析与 MITRE ATT&CK for ICS 活动条目，离线复盘 Triton（别名 TRISIS、HATMAN，ATT&CK 软件 S1009）针对 Triconex 安全仪表系统（SIS）控制器的框架结构、TriStation 协议线索、工程站前提、恶意逻辑后果与检测线索。SIS/SIL 机理见 [SIL与SIS架构机制.md](../SIS安全仪表/SIL与SIS架构机制.md)，通用 OT 检测口径见 [OT检测.md](../工控协议命令卡/OT检测.md) 与 [PLC管理面.md](../工控协议命令卡/PLC管理面.md)。本页与 R-DEEP-026 及 B-DEEP-031 关联，只做来源报告与文档核对，**不作复现执行**。

- 上游原文与许可见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文引文均指该目录下已保存的 HTML 原文。
- 证据状态：**来源报告**（第三方报告与 ATT&CK 条目核对；未取得样本二进制、未连接 Triconex 控制器、未解析或生成 TriStation 报文、未做靶场复现；SIS 架构机理部分为文档核对口径）。
- 安全边界：仅用于离线静态分析与检测字段设计；不针对真实第三方 SIS、安全控制器或工程站执行探测、登录、程序下载或逻辑改写；示例地址只用回环/私网/文档网段，不记录真实受害者 IP 或凭据。

## 2. 机制与材料拆解

### 2.1 Triconex 安全控制器与工程站前提

[MITRE-ATT&CK-C0030-Triton.html](上游原文/文档/MITRE-ATT&CK-C0030-Triton.html) 对活动 C0030 的描述为：「Triton Safety Instrumented System Attack was a campaign employed by TEMP.Veles which leveraged the Triton malware framework against a petrochemical organization. The malware and techniques used within this campaign targeted specific Triconex Safety Controllers within the environment. The incident was eventually discovered due to a safety trip that occurred as a result of an issue in the malware.」活动首次发现时间为 2017 年 6 月、末次 2017 年 8 月，关联组织为 TEMP.Veles（G0088，亦被 Dragos 称为 XENOTIME）。

[FireEye-TRITON-TriStation-2018.html](上游原文/文档/FireEye-TRITON-TriStation-2018.html) 说明前提与边界：「TriStation remains closed source and there is no official public information detailing the structure of the protocol」；「TriStation operates by UDP over port 1502 and allows for communications between designated masters (PCs with the software that is 'engineering workstations') and slaves (Triconex controllers with special communications modules) over a network」。报告将 TRITON 定义为「Malware framework designed to operate Triconex SIS controllers via the TriStation protocol」。进入 OT 的方式与其他 ICS 入侵一致：从 IT 网络经双宿主系统进入 OT，使用常规后门、凭据与远程桌面；但对 SIS 协议与控制器投入了大量专项逆向工作。报告还指出攻击者很可能未持有与现场完全一致的固件版本，因而在真实控制器上遇到兼容性问题；具体工程站软件版本与固件型号前提须写卡时核对厂商资料，不从报告推断。

### 2.2 TriStation 协议结构线索（来自 TRITON 自身 Python 脚本）

[FireEye-TRITON-TriStation-2018.html](上游原文/文档/FireEye-TRITON-TriStation-2018.html) 从四个编译脚本 `TS_cnames.pyc`、`TsBase.pyc`、`TsHi.pyc`、`TsLow.pyc`（编译日期 2017-08-03/04）反推报文字段，摘录关键段落与结论：

- `TsLow.pyc` 的 `print_last_error()` 对「TCM Error」用 `TS_cst` 数组解释报文偏移 0 的取值；`tcm_result` 声明 `type, size = struct.unpack('<HH', data_received[0:4])`，即前 2 字节为消息类型、后 2 字节为消息长度；报告称「there are only 11 defined message types」，且偏移 0 的第二字节恒为 `0x00`；消息类型 `5` 用于所有 Execution Command 请求与响应（TRITON 开发者称其为「Command Reply」）。
- `ts_result` 从 `ts_packet[0:10]` 解出 `dir, cid, cmd, cnt, unk, cks, siz`（网页正文中的格式串呈现为 `struct.unpack('<, ts_packet[0:10])`，按原样引用，不补全未公开的格式符）；报告推测偏移 4、5、6 分别为 `direction`、`controller ID`、`command`，其中 `unk` 为未识别常量。`tcm_result` 返回 `packet bytes 4:-2`，即最后 2 字节为 CRC-16 校验。
- `cmd` 为偏移 6 的单字节，对应 `TS_cnames.pyc` 的 `TS_names` 数组；报告中提到「any integer value over 100 is a likely 'command reply'」。示例报文中偏移 0 为 `0x05`（Execution Command）并含「Allocate Program」子命令，但公开报告未给出完整协议规范，本页不展开子命令表或构造报文。
- 字符串溯源：合法 Triconex 通信库 `tr1com40.dll`（`TricCom.DLL`，2006 年编译）与 `TS_cnames.pyc` 的 `TS_names` 在 220 条合并字符串中有 202 条重合，包括 `Set lable`、`Alocate network accepted`、`Non-existant data item`、`An MP has re-educated`、`Invalid Tristation I command` 等拼写；报告据此判断 TRITON 的部分字符串表源自合法 Triconex 通信库并叠加了逆向注释，`Unk75`/`Unk76`/`Unk83` 等未知值反映实现缺口。

### 2.3 恶意逻辑、影响与公开报告中的检测思路

[MITRE-ATT&CK-C0030-Triton.html](上游原文/文档/MITRE-ATT&CK-C0030-Triton.html) 记录可核对的行为与技术：

- ICS `T1701`（Command and Scripting Interpreter）：工具只从命令行接收一个选项，即目标 Triconex 设备的单一 IP 地址。
- ICS `T0843.003`（Program Download: Program Append）：向 SIS 控制器多次下载控制逻辑，使用程序追加操作。
- ICS `T1692.001`（Unauthorized Message: Command Message）：利用 Triton 向 Triconex 安全控制器发送未授权命令消息。
- ICS `T0872`（Indicator Removal on Host）：若 Triton 失败，程序化把控制器恢复到正常运行态；若无法在规定时间窗内恢复，则用无效数据覆盖恶意程序。
- ICS `T0828`（Loss of Productivity and Revenue）：使控制器进入失效安全（failed safe）状态，触发自动停机，工厂运营中断超过一周。
- ICS `T0886`（Remote Services）与 `T0859`（Valid Accounts）：经 RDP 跳板机、配置不当的 OT 防火墙及有效凭据横向进入 ICS 环境；Enterprise 侧还记录 `T1003.001`（Mimikatz）、`T1059.001`（WMImplant）、`T1573`（cryptcat 加密通道）、`T1036.005`（伪装为 Windows 更新或 Schneider Electric 应用文件）、`T1587.001`（开发需专用硬件与软件的能力）。

### 2.4 TriStation 报文字段线索表（公开报告口径）

按 [FireEye-TRITON-TriStation-2018.html](上游原文/文档/FireEye-TRITON-TriStation-2018.html) 对 `TsLow.pyc` 与 `TS_cnames.pyc` 的静态分析，可核对字段如下；这些是报告从样本反推的结论，不是厂商协议规范，写检测规则前须在授权环境核对字节序与固件差异：

| 偏移/位置 | 名称 | 报告依据与说明 |
| --- | --- | --- |
| TCM 头偏移 0–1 | `type` | `tcm_result` 中 `struct.unpack('<HH', data_received[0:4])` 的第一项；已定义消息类型共 11 种，第二字节恒为 `0x00` |
| TCM 头偏移 2–3 | `size` | 同上解包的第二项，消息长度 |
| TCM 载荷偏移 4 起 | 报文体 | `tcm_result` 返回 `packet bytes 4:-2`；末尾 2 字节为 CRC-16 |
| 报文偏移 4 | `dir`（推测） | `ts_result` 解包的 `direction` 字段，按命名约定推测 |
| 报文偏移 5 | `cid`（推测） | `controller ID` |
| 报文偏移 6 | `cmd` | 单字节命令码，对应 `TS_names` 数组；大于 100 的取值很可能是「command reply」 |
| 消息类型 5 | Execution Command | 所有执行类请求与响应；报告示例为「Allocate Program」命令 |

### 2.5 字符串溯源与实现缺口

| 观察项 | 报告原文要点 | 对检测/判读的意义 |
| --- | --- | --- |
| 合法 DLL 重合 | `TS_cnames.pyc` 的 `TS_names` 与 `tr1com40.dll`（`TricCom.DLL`，2006 年编译）在 220 条合并字符串中重合 202 条 | 合法 Triconex 通信库字符串可同时出现在恶意脚本中，不能仅凭字符串判定恶意 |
| 特有拼写 | `Set lable`、`Alocate network accepted`、`Non-existant data item`、`An MP has re-educated`、`Invalid Tristation I command` | 报告用于溯源与关联分析；不宜当作通用检测特征单独使用 |
| 未知值 | `Unk75`、`Unk76`、`Unk83` 等存在于 TRITON 而不在 `tr1com40.dll` | 反映攻击者对协议的理解有缺口，现场可能出现非标准报文与错误响应 |
| 固件匹配 | 报告推测攻击者未持有与目标完全一致的固件版本 | 版本前提直接影响恶意逻辑能否生效，须按现场控制器型号/固件核对 |

[FireEye-TRITON-TriStation-2018.html](上游原文/文档/FireEye-TRITON-TriStation-2018.html) 在「Afterthoughts」中给出检测方向而非现成规则：建议提升 IT 与 OT 双侧可见性，关注基线偏离（「baseline deviation can provide insight into abnormal activity」），并具体发问「how many TriStation UDP pings were sent and how many Connection Requests? How did these statistics compare to the baseline for TriStation traffic?」，同时强调监控桥梁 IT/OT 的 PC 与工程工作站。这些是报告提出的观测思路，不是已验证的检测规则或阈值。

## 3. 检测观测与核对清单

- 协议与网络信号：UDP 1502 上 TriStation 请求/响应方向与消息类型（偏移 0 的 11 类已知类型、类型 5 Execution Command）、`controller ID`（偏移 5）、`cmd`（偏移 6）与大于 100 的应答码、CRC-16 校验；非工程站来源的 TriStation UDP ping、Connection Request 与「Allocate Program」类命令；会话中非标准报文或错误响应密集出现。字段含义来自 FireEye 公开静态分析，写规则前须用授权实验台报文核对字节偏移与字节序。
- 宿主与工程站信号：Triconex 工程站的软件安装与工程文件变更、命令行仅带单一 IP 参数的异常工具执行、RDP 跳板登录与 Mimikatz/WMImplant 类凭据获取痕迹、伪装为 Windows 更新或 Schneider Electric 应用名/路径的文件、`cryptcat` 加密通道；程序追加下载与失败后覆盖/恢复控制器状态的操作序列。
- 日志与事件字段：TriStation 通信抓取（源/目的 IP、UDP 1502、消息类型与大小、方向）、SIS 控制器与工程站审计日志（程序下载/追加、模式与状态切换、控制器安全停机与复位）、OT 防火墙与 RDP 跳板机日志、Windows 安全与进程日志；具体事件 ID、日志路径与字段名写卡时核对，不预设厂商格式。
- 误报边界：计划内 TriStation 1131 工程连接、程序上传/下载、校验测试与控制器恢复会触发同类 UDP 1502 流量；控制器失效安全跳闸也可能由仪表或工艺故障引起，不能仅凭停机判定恶意；FireEye 指出 TriStation 实现缺口本身就会造成非标准报文与错误响应，因此「错误码多」需与基线、工单及工程站进程上下文共同判断；校验 CRC-16 失败也可能是抓包截断或设备重启造成。
| 观测面 | 优先信号 | 字段/日志口径 | 主要误报边界 |
| --- | --- | --- | --- |
| TriStation 通信 | 非工程站 UDP 1502 ping、Connection Request 频次突增、消息类型 5 执行类命令 | 源/目的 IP、UDP 1502、报告所列偏移字段（写卡时核对） | 计划内 TriStation 1131 工程连接与校验 |
| 逻辑变更 | 程序追加下载、失败后无效数据覆盖/控制器恢复 | 控制器审计、工程站文件与 SOE 时间线（写卡时核对） | 已审批 MOC 变更与测试回滚 |
| 工程站与横向 | 单一 IP 参数的异常工具、RDP 跳板、Mimikatz/WMImplant、伪装文件名 | Windows 安全/进程日志、OT 防火墙与跳板日志 | 运维远程接入与合法管理员工具 |
| 安全态影响 | 控制器进入 failed safe 状态、自动停机与恢复延迟 | SIS 控制器状态、SOE 与 DCS 报警 | 仪表或工艺故障触发的真实联锁 |

- 核对顺序：先核对来源是否为已登记 TriStation 工程站，再与基线比较 UDP 1502 请求类型/频率与程序追加操作，随后对照工程站进程与 RDP/凭据日志，最后与 SRS/变更工单及 [SIL与SIS架构机制.md](../SIS安全仪表/SIL与SIS架构机制.md) 的安全态定义对齐；无现场审计导出时不下「未授权逻辑下载」结论。
- ATT&CK ID（已由 [MITRE-ATT&CK-C0030-Triton.html](上游原文/文档/MITRE-ATT&CK-C0030-Triton.html) 核对）：ICS `T1701`、`T0843.003`、`T1692.001`、`T0872`、`T0828`、`T0886`、`T0859`、`T0830`；Enterprise `T1003.001`、`T1059.001`、`T1573`、`T1036.005`、`T1587.001`、`T1588.002`。其余未核对的子技术 ID 写卡时核对。

## 4. 来源与许可

- 来源 1：FireEye / Mandiant，*A Totally Tubular Treatise on TRITON and TriStation*（2018-06-07，作者 Steve Miller、Evan Reese），原始地址 <https://www.fireeye.com/blog/threat-research/2018/06/totally-tubular-treatise-on-triton-and-tristation.html>，经 Wayback Machine 存档页 <https://web.archive.org/web/20200618231942/https://www.fireeye.com/blog/threat-research/2018/06/totally-tubular-treatise-on-triton-and-tristation.html> 抓取，库内 [FireEye-TRITON-TriStation-2018.html](上游原文/文档/FireEye-TRITON-TriStation-2018.html)；取得 2026-12-24；版权归 FireEye/Mandiant，仅作离线引用，**独立归档，不并入自写 MIT 内容**。
- 来源 2：MITRE ATT&CK for ICS，Campaign C0030「Triton Safety Instrumented System Attack」与 Group G0088「TEMP.Veles」（<https://attack.mitre.org/campaigns/C0030/>），库内 [MITRE-ATT&CK-C0030-Triton.html](上游原文/文档/MITRE-ATT&CK-C0030-Triton.html)；取得 2026-12-24；© The MITRE Corporation，ATT&CK® 为注册商标，按发布方条款引用，**独立归档，不并入自写 MIT 内容**。
- 未取得的上游原文：Mandiant 2017 年初始事件响应报告 PDF、CISA MAR-17-352-01 HatMan 报告 PDF、TriStation 协议官方规范与 Triconex 控制器手册；本次未复制 PDF 全文，也未取得闭源协议文档，未核对的报文子命令与固件前提标「写卡时核对」。
- 自写正文：项目补写，MIT 许可；适用条件：仅离线复盘公开报告与 ATT&CK 技术映射用于检测设计，不连接或操作 SIS 控制器、不构造 TriStation 报文、不针对真实第三方部署执行步骤；影响结论按报告发布时点与目标环境限定。
- 证据状态：来源报告。
