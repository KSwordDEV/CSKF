# Pipedream / Incontroller 公开分析与 ATT&CK ICS 映射（R-DEEP-029）

本页面向 OT 防御、检测规则开发与桌面推演，整理公开通报中的 Pipedream（Dragos 命名）/ Incontroller（Mandiant 命名）ICS 恶意工具集模块能力、CISA 联合公告 AA22-103A 的 TTP 映射，以及可用于检测字段的边界条件。内容只依据公开报告与 ATT&CK ICS 页面，不提供载荷、不包含可执行攻击步骤。

证据状态：**来源报告**。内容来自 CISA 等机构 2022-04-13 联合公告与 MITRE ATT&CK for ICS 技术页面，均于 2026-12-24 抓取归档；未取得恶意样本，未运行或复现任何载荷。

## 1. 范围与复现边界

- 覆盖：工具集命名与公开来源、模块化能力拆解（Schneider Electric PLC、OMRON PLC、OPC UA 服务器）、Windows 工程站侧驱动利用的公告描述、ATT&CK for ICS 技术映射、检测观测与误报边界。
- 复现边界：仅允许**隔离靶场桌面推演**（纸面/表格推演流程与日志字段）与**离线样本元数据核对**（哈希、文件名、公开报告中的字符串）；不执行载荷、不向真实 PLC 下发帧、不部署公告提及的易受攻击驱动。
- 占位符：`<PLC_IP>`、`<OPCUA_HOST>`、`<ENG_WORKSTATION>`、`<OT_VLAN>`；示例地址只用 `192.0.2.0/24`、`198.51.100.0/24` 文档网段。
- 上层导航：[OT 恶意软件与案例](README.md)；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. 公开来源与命名

[CISA AA22-103A](上游原文/cisa-aa22-103a.html)（DOE、CISA、NSA、FBI 联合公告）正文未直接以产品名指称工具集，而是在参考资料中列出 Mandiant *INCONTROLLER* 与 Dragos *PIPEDREAM* 两篇分析，并给出对应的三类工具模块。公告摘要写明：

> "The APT actors have developed custom-made tools for targeting ICS/SCADA devices. The tools enable them to scan for, compromise, and control affected devices once they have established initial access to the operational technology (OT) network."

同一公告指出攻击者还可利用已知存在漏洞的 `AsrDrv103.sys`（ASRock 签名主板驱动，CVE-2020-15368）在 Windows 内核执行代码，并借此在 IT/OT 环境横向移动：

> "the actors can compromise Windows-based engineering workstations ... using an exploit that compromises an ASRock motherboard driver with known vulnerabilities."

因此本页将「Pipedream/Incontroller」统一视为公开报告中同一套模块化 ICS 工具集的两种命名，不把名称差异当作不同家族；引用具体模块行为时以 CISA 公告表格与正文为准。

## 3. 机制与材料拆解

### 3.1 工具架构与受影响对象

[CISA AA22-103A Technical Details](上游原文/cisa-aa22-103a.html) 说明工具采用模块化架构，并带有一个命令行虚拟控制台：

> "The APT actors' tools have a modular architecture and enable cyber actors to conduct highly automated exploits against targeted devices. The tools have a virtual console with a command interface that mirrors the interface of the targeted ICS/SCADA device. Modules interact with targeted devices, enabling operations by lower-skilled cyber actors to emulate higher-skilled actor capabilities."

公告列出受影响设备类别：Schneider Electric MODICON 与 MODICON Nano PLC（含 TM251、TM241、M258、M238、LMC058、LMC078）、OMRON Sysmac NJ/NX PLC（含 NX1P2、NX-SL3300、NX-ECC203、NJ501-1300、S8VK、R88D-1SN10F-ECT）以及 OPC UA 服务器。模块能力概括为扫描目标设备、侦察设备详情、上传恶意配置/代码、备份或恢复设备内容、修改设备参数。

### 3.2 Schneider Electric 模块（Modbus 与 CODESYS 侧）

[CISA AA22-103A APT Tool for Schneider Electric Devices](上游原文/cisa-aa22-103a.html) 描述模块通过常规管理协议与 Modbus（TCP 502）交互，公告列出的行为包括：

- 通过 UDP 组播目的端口 27127 快速发现本地网络内的 Schneider PLC；公告特别注明 "UDP 27127 is a standard discovery scan used by engineering workstations to discover PLCs and may not be indicative of malicious activity"。
- 通过 UDP 1740 的 CODESYS 等设备协议对默认口令或字典口令进行暴力破解；公告注明该能力可能同样适用于其他基于 CODESYS 设计的设备。
- 发送自定义 Modbus 命令；公告注明对其他 Modbus 设备同样可能有效。
- 造成拒绝服务、切断连接迫使用户重新认证以利于凭据截获，以及通过 "packet of death" 使 PLC 崩溃直至断电重启并恢复配置。

对应 ATT&CK 映射见 [CISA 表 1](上游原文/cisa-aa22-103a.html)：Execution 的 T0807（Command-Line Interface）、T0853（Scripting）；Discovery 的 T0846（Remote System Discovery）、T0888（Remote System Information Discovery）；Lateral Movement 的 T0812（Default Credentials）、T0843（Program Download）、T0859（Valid Accounts）；Impair Process Control 的 T0836（Modify Parameter）、T0855（Unauthorized Command Message）；Impact 的 T0831（Manipulation of Control）等。

### 3.3 OMRON 模块（FINS 与 HTTP 侧）

[CISA AA22-103A APT Tool for OMRON](上游原文/cisa-aa22-103a.html) 列出模块可执行的行为：使用 FINS（Factory Interface Network Service）扫描 OMRON 设备、解析设备 HTTP 响应、读取设备 MAC 地址、轮询 PLC 上连接的特定设备、备份与恢复设备内容等。对应公告表 2 将发现与横向移动映射到 T0846、T0888、T0842（Network Sniffing）、T0812、T0867（Lateral Tool Transfer）、T0843、T0859；将 Impair Process Control 映射到 T0836、T0855，Impact 映射到 T0879（Damage to Property）、T0837（Loss of Safety）、T0831（Manipulation of Control）、T0882（Theft of Operational Information）。

公告正文还提到 FINS/HTTP 之外的工具行为可能随分析更新；实际检测时应把「同一工程站短时间对多台 OMRON PLC 发起 FINS 请求并伴随 HTTP 抓取」作为组合信号，而不是单看某一协议端口。

### 3.4 OPC UA 模块

[CISA AA22-103A APT Tool for OPC UA](上游原文/cisa-aa22-103a.html) 描述模块具备识别 OPC UA 服务器、使用默认或已泄露凭据连接、读取 OPC UA 地址空间结构并可能写入可访问 Tag 值的能力：

> "The client can read the OPC UA structure from the server and potentially write tag values available via OPC UA. The threat from this tool can be significantly reduced by properly configuring OPC UA security."

对应公告表 3：T0807、T0853、T0859、T0846、T0888、T0801（Monitor Process State）、T0861（Point & Tag Identification）、T0885（Commonly Used Port）、T0869（Standard Application Layer Protocol）、T0832（Manipulation of View）、T0882（Theft of Operational Information）。

### 3.5 ATT&CK for ICS 技术摘录（随附页面）

本目录另存 5 个 ATT&CK for ICS 技术页面，用于核对名称与技术意图：

| 技术页 | 名称 | 公告中的关联场景 |
| --- | --- | --- |
| [T0831](上游原文/attack-T0831.html) | Manipulation of Control | 三类工具表均列为 Impact |
| [T0832](上游原文/attack-T0832.html) | Manipulation of View | OPC UA 工具表列为 Impact |
| [T0836](上游原文/attack-T0836.html) | Modify Parameter | Schneider 与 OMRON 工具表列为 Impair Process Control |
| [T0840](上游原文/attack-T0840.html) | Network Connection Enumeration | 扫描/枚举模块的通用映射（非公告逐字列出） |
| [T0845](上游原文/attack-T0845.html) | Program Upload | 公告表 1、表 2 的 Collection 列 |

T0840 与公告中的 T0842（Network Sniffing）、T0846（Remote System Discovery）区分：前者指枚举网络连接/可达端点，后者分别指被动嗅探与主机发现；公告表格未逐字列出 T0840，本页只在检测规则需要描述「连接枚举」行为时引用，写卡时按具体规则再核对编号。

## 4. 检测观测与核对清单

### 4.1 可观测信号与日志字段

| 观测面 | 关键字段 | 判读用途 |
| --- | --- | --- |
| OT 流量（Modbus TCP 502） | 源/目的 IP、功能码、寄存器地址、写入频率、单连接连续请求数 | 识别非工程站发起的自定义 Modbus 写操作；对照公告中 "custom Modbus commands" |
| OT 流量（UDP 27127、UDP 1740） | 源 IP、目的端口、载荷长度、请求间隔、目标 PLC 数量 | UDP 27127 多为工程站正常发现，需结合源资产与时间窗；UDP 1740 短时间多口令尝试更像暴力破解 |
| OMRON FINS / HTTP | FINS 命令码、目标节点地址、HTTP User-Agent 与路径、响应码 | 工程站批量 FINS 轮询、非浏览器/工具化 HTTP 解析 |
| OPC UA（默认 4840/tcp，写卡时核对） | Endpoint URL、SecurityPolicy、会话建立、读取/写入 NodeId、匿名或默认凭据 | 明文/无签名策略下的地址空间遍历与 Tag 写入 |
| 工程站 Windows 主机 | 驱动加载（`AsrDrv103.sys`）、内核事件、可疑控制台进程与模块文件元数据 | 公告指出攻击者利用 CVE-2020-15368 的 ASRock 驱动；只有环境本不使用该驱动时才有高判别力 |
| 网络边界与资产 | 新增横向连接、跨 VLAN 访问 PLC/OPC UA、非授权工程站 | 发现初始访问后的 OT 内侦察与横向移动 |

Windows 侧可结合 Sysmon 事件 6（Driver loaded）、1（Process creation）、3（Network connection）、11（FileCreate）与设备/EDR 内核遥测；Linux/工程站侧结合审计与网络会话日志。日志需保留资产基线（哪些主机是工程站、是否使用 ASRock 驱动）才能降低误报。

### 4.2 误报边界

| 可疑信号 | 常见误报 | 区分要点 |
| --- | --- | --- |
| UDP 27127 发现扫描 | 工程站正常启动与 PLC 发现 | 公告明确其可能非恶意；看源主机是否授权工程站、是否伴随后续 Modbus 写操作 |
| CODESYS UDP 1740 请求 | 合法编程工具下载/诊断 | 统计失败尝试与字典式高频尝试，核对时间窗与工单 |
| Modbus 写入 / PLC 参数修改 | 正常运维、工艺调整、SCADA 配方下发 | 基线化合法写入源、寄存器范围与审批记录 |
| OPC UA 读取/写入 | 正常 SCADA/HMI 订阅与历史采集 | 结合 SecurityPolicy、客户端证书、NodeId 范围与来源主机 |
| ASRock 驱动加载 | 本机确实使用 ASRock 主板管理工具 | 资产属性核对；无使用场景的 OT/工程站出现该驱动才值得告警 |
| PLC 断连/重启/崩溃 | 电源故障、网络抖动、生产切换 | 结合公告中的 DoS/连接切断行为与其他模块信号关联 |

### 4.3 靶场桌面推演与离线核对清单

- [ ] 仅使用文档网段（`192.0.2.0/24`）与隔离环境拓扑图做桌面推演，不执行公告中的模块、驱动或 "packet of death" 步骤。
- [ ] 离线样本与 IoC 只登记公开报告的哈希、文件名与字符串描述，不保存可执行载荷、驱动或配置文件。
- [ ] 记录推演时间窗、工程站清单、允许的 PLC/OPC UA 目标清单，并与上表字段逐项对照。
- [ ] 检视 UDP 27127 等公告明确标注可能为正常行为的指标，先确认资产白名单再评估告警等级。
- [ ] 核对公告缓解建议：修改默认口令、启用 OPC UA 应用认证与显式信任列表、限制工程站访问、保护管理站并部署 EDR、持续 OT 监测与日志留存。
- [ ] 发现异常时只做隔离、取证与上报；不向目标 PLC 发送响应帧或试探性写操作。
- [ ] ATT&CK ID：本页表格只采用公告表格与随附 ATT&CK 页面可见编号；自定义检测规则若涉及 T0840 等未在公告表格逐字出现的编号，写卡时再核对。

## 5. 来源与许可

- 上游公开文档：CISA 等 *APT Cyber Tools Targeting ICS/SCADA Devices*（AA22-103A，2022-04-13，<https://www.cisa.gov/news-events/cybersecurity-advisories/aa22-103a>），库内 [上游原文/cisa-aa22-103a.html](上游原文/cisa-aa22-103a.html)；MITRE ATT&CK for ICS 技术页 T0831、T0832、T0836、T0840、T0845（<https://attack.mitre.org/techniques/>），库内 [上游原文/](上游原文/README.md)。均于 2026-12-24 用 `Invoke-WebRequest` 原样抓取；版权归各发布方，**独立归档，不并入自写 MIT 内容**。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**来源报告**。适用条件：仅用于授权隔离靶场的桌面推演、检测规则开发与防御核对；不构成对任何真实 ICS/SCADA 设备或第三方网络的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
