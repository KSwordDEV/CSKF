# Industroyer / Industroyer2 公开报告复盘（R-DEEP-027）

## 1. 标题与范围

本页按 ESET Research 公开分析、MITRE ATT&CK for ICS 软件条目与 Cado Security 开源 YARA 规则，离线复盘 2016 年 Win32/Industroyer（别名 CRASHOVERRIDE，ATT&CK S0604）与 2022 年 Industroyer2（ATT&CK S1072）的模块构成、目标版本前提、影响与检测线索。协议字段对照见 [IEC104.md](../工控协议命令卡/IEC104.md)；[DNP3.md](../工控协议命令卡/DNP3.md) 与 [Modbus.md](../工控协议命令卡/Modbus.md) 仅作其他工控协议对照，**不是 Industroyer 的载荷模块**。

- 上游原文与许可见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文引文均指该目录下已保存的 HTML 与 YARA 原文。
- 证据状态：**来源报告**（只核对第三方公开报告与开源规则，未获取样本二进制、未编译或执行 YARA、未运行任何载荷、未做靶场复现）。
- 范围纠偏：ESET 2017 报告列出的四个载荷协议为 IEC 60870-5-101、IEC 60870-5-104、IEC 61850 与 OPC DA；ESET 2022 报告明确 Industroyer2「only implements the IEC-104 (aka IEC 60870-5-104) protocol」。公开报告中**未见 DNP3 或 Modbus 载荷模块**，本页不补写不存在的模块。
- 安全边界：仅用于离线静态分析与检测设计；不针对真实第三方变电站或电力企业执行任何探测、注入或擦除操作；示例地址只用回环/私网/文档网段，不记录真实受害者地址或 C2。

## 2. 机制与材料拆解

### 2.1 2016 Industroyer：模块化平台与四类协议载荷

[ESET-Industroyer-2017.html](上游原文/文档/ESET-Industroyer-2017.html) 指出 2016 年 12 月 17 日基辅停电与 Win32/Industroyer 能力相符（样本含同日激活时间戳，但 ESET 说明是否直接导致停电仍需现场响应确认）。其结构原文概括为：「Its core component is a backdoor used by attackers to manage the attack: it installs and controls the other components and connects to a remote server to receive commands and to report to the attackers.」四个载荷分别针对 `IEC 60870-5-101`、`IEC 60870-5-104`、`IEC 61850`、`OPC DA`，「generally work in stages whose goals are mapping the network, and then figuring out and issuing commands that will work with the specific industrial control devices」。报告强调攻击者「didn't need to be looking for protocol vulnerabilities; all they needed was to teach the malware 'to speak' those protocols」——风险根源是协议按设计使用且缺少认证与分区。

同一报告列出配套组件：Tor 隐藏 C2 且可限制在非工作时间通信；伪装为 Notepad 的备用后门；清除系统关键注册表键并覆盖文件的擦除模块；自研端口扫描器；利用 `CVE-2015-5374` 使 Siemens SIPROTEC 装置无响应的 DoS 模块。硬件前提方面，ESET 写明「some of the components in analyzed samples were designed to target particular hardware」，擦除组件针对 ABB PCM600 配置文件，DoS 针对 Siemens SIPROTEC；因此该样本并非即插即用的通用攻击工具，需按目标环境适配配置。

[MITRE-ATT&CK-S0604-Industroyer.html](上游原文/文档/MITRE-ATT&CK-S0604-Industroyer.html) 给出可核对的技术细节：ICS `T0806`（Brute Force I/O）描述 IEC 104 模块有 `range`、`shift`、`sequence` 三种模式，range 第一阶段收集 IOA 并发送 select/execute 切换状态，第二阶段循环切换已发现的 IOA；ICS `T1695.001` 与 `T1691.001/.002` 描述 IEC 101 载荷占用配置中的第一个 COM 口通信、另两个 COM 口仅打开以阻止其他进程访问，从而同时造成 `T0813`（Denial of Control）与 `T0815`（Denial of View）；ICS `T0802`（Automated Collection）与 `T0800`（Activate Firmware Update Mode）对应载荷自动收集协议对象数据及 SIPROTEC 进入固件更新模式；ICS `T0809`（Data Destruction）指向清除 ABB PCM600 配置文件的擦除器；ICS `T0814`/`T0837` 对应 `CVE-2015-5374` 对保护继电器的拒绝服务与保护丧失。Enterprise 侧还记录 `T1543.003`（Windows 服务 ImagePath 替换）、`T1554`（木马化 Notepad）、`T1090.003`（Tor 多跳代理）与 `T1046`（自研端口扫描）。

### 2.2 2022 Industroyer2：仅 IEC 104 与硬编码配置

[ESET-Industroyer2-2022.html](上游原文/文档/ESET-Industroyer2-2022.html) 记录针对乌克兰某能源企业的攻击时间线：2022-04-08 14:58 UTC 部署 CaddyWiper，15:02:22 UTC 创建启动 Industroyer2 的计划任务，16:10 UTC 执行 Industroyer2 试图断电，16:20 UTC 在同一机器执行 CaddyWiper 清除痕迹。样本为单个 Windows 可执行文件、PE 编译时间 2022-03-23，与 2016 年 `104.dll` 高度同源；与旧版把配置放在独立 `.INI` 不同，新版「contains a detailed configuration hardcoded in its body」，包含 8 个设备 IP、ASDU 地址、信息对象地址（IOA）与超时值，因此针对每个新目标需重新编译。

该报告还记录了连接前的宿主侧动作：终止一个用于日常运行的合法进程，并给文件名追加 `.MZ` 以防止自动重启；输出不写可读文本而写错误码以干扰分析。这些是工程站/操作员站侧可观测的宿主线索，而非 IEC 104 协议本身的特征。

[MITRE-ATT&CK-S1072-Industroyer2.html](上游原文/文档/MITRE-ATT&CK-S1072-Industroyer2.html) 补充可核对的技术映射：ICS `T0801`（Monitor Process State）用总召唤监视 IOA 状态；`T0802`（Automated Collection）按硬编码远方站 IP 列表迭代并跨多个 IEC 104 优先级采集；`T0806`（Brute Force I/O）遍历 IOA 修改 ON/OFF 值；`T0836`（Modify Parameter）按指定 ASDU/IOA 改写状态；`T0888`（Remote System Information Discovery）轮询连接状态、数据传输状态、公共地址 CA 与 IO 状态；`T0881`（Service Stop）终止配置中指定的进程（如 `PServiceControl.exe`、`PService_PDD.exe`）并重命名以防重启；`T1692.001`（Unauthorized Message: Command Message）通过 Select Before Operate、Select/Execute 与 Invert Default State 发送命令消息。技术归属为 Sandworm Team（G0034）。

### 2.3 伴随擦除器与开源 YARA 线索

[README.md](上游原文/DFIR_Resources_Industroyer2/README.md) 说明 Cado Security 基于 CERT-UA 与 ESET 公开信息发布 YARA 规则覆盖本次攻击的部分组件。四份规则按静态字符串与条件组合，可用于离线样本研判与 detections 设计：

| 规则文件 | 规则名 | 关键静态线索（摘自对应 `.yara`） |
| --- | --- | --- |
| [AWFULSHRED.yara](上游原文/DFIR_Resources_Industroyer2/YARA/AWFULSHRED.yara) | `Linux_Wiper_AWFULSHRED` | Bash 脚本特征 `/bin/bash`、`declare -r`、`bs=1k if=/dev/urandom of=`、`shred`、随机变量名与服务字符串 |
| [ORCSHRED.yara](上游原文/DFIR_Resources_Industroyer2/YARA/ORCSHRED.yara) | `Linux_Worm_ORCSHRED` | `is_owner`、`Start most security mode!`、`check_solaris`、`wsol.sh`、`wobf.sh`、`/var/log/tasks` 等 4/7 命中 |
| [SOLOSHRED.yara](上游原文/DFIR_Resources_Industroyer2/YARA/SOLOSHRED.yara) | `Linux_Wiper_SOLOSHRED` | `printenv | grep -i "ora"`、`shred`、`--no-preserve-root`、`/dev/dsk`、`$(ls /)` 全部命中 |
| [POWERGAP.yara](上游原文/DFIR_Resources_Industroyer2/YARA/POWERGAP.yara) | `Powershell_Downloader_POWERGAP` | `Start-work`、`$GpoGuid`、`$SourceFile`、`$DestinationFile`、`LDAP://ROOTDSE`、`GPT.INI`、`Get-WmiObject` 中 5 项命中 |

[ESET-Industroyer2-2022.html](上游原文/文档/ESET-Industroyer2-2022.html) 同时说明 CaddyWiper 擦除用户数据与分区信息，新加载链 ARGUEPATCH 是 IDA Pro 远程调试服务 `win32_remote.exe` 的补丁版，用命令行给定密钥经单字节 XOR 解密 shellcode 后加载。规则与模式仅作离线判读，不对真实资产运行扫描，也不收录恶意样本二进制。

### 2.4 目标版本前提与影响边界

两代样本都要求攻击者已具备进入 ICS 网络并接触工程站/操作员站 Windows 主机的前提（ESET 2022 明确说明尚未确认初始入侵与从 IT 到 ICS 的横向路径）；IEC 101/104、IEC 61850 与 OPC DA 按设计缺乏内建认证，因此无需协议漏洞即可操作开关与断路器。影响层面：2016 年事件造成基辅部分地区约一小时停电；2022 年 Industroyer2 意图切断高压变电站供电，ESET 与 CERT-UA 的响应阻止了计划中的断电，但伴随擦除器破坏了恢复能力。ESET 对 2016 年还指出 IEC 61850 载荷枚举网卡与 IP、DoS 模块以硬编码 IP 为目标，特定漏洞利用不等同于所有厂商继电器均受影响。

### 2.5 两代样本对照

| 维度 | Industroyer（2016，S0604） | Industroyer2（2022，S1072） |
| --- | --- | --- |
| 形态 | 模块化平台：主后门 + 4 类协议载荷 + 端口扫描器 + 擦除器 + DoS | 单个 Windows 可执行文件，与旧版 `104.dll` 同源 |
| 协议载荷 | IEC 60870-5-101、IEC 60870-5-104、IEC 61850、OPC DA | 仅 IEC 60870-5-104 |
| 配置位置 | 独立 `.INI` 文件，便于按环境调整 | 硬编码在可执行文件体内，针对每个目标需重编译 |
| 目标信息 | 8 类协议对象、硬编码 DoS 目标 IP、部分组件定制 ABB/Siemens 设备 | 分析样本含 8 个设备 IP 与 ASDU/IOA/超时参数 |
| 宿主侧动作 | 木马化 Notepad、服务 ImagePath 替换、Tor C2、擦除注册表与文件 | 终止合法进程并追加 `.MZ` 防重启，计划任务定时执行 |
| 伴随破坏 | 擦除模块与 SIPROTEC DoS（`CVE-2015-5374`） | CaddyWiper、ORCSHRED、SOLOSHRED、AWFULSHRED、POWERGAP、ARGUEPATCH |
| 归因与时间线 | ESET 指出样本含 2016-12-17 激活时间戳；MITRE 关联 Sandworm Team（G0034） | 2022-04-08 计划执行；ESET 高置信归因 Sandworm |

### 2.6 ICS 技术与协议模块映射速查

| 技术 ID | 对应模块/行为 | 可核对来源 |
| --- | --- | --- |
| ICS `T0806` | IEC 104 载荷 `range`/`shift`/`sequence` 模式遍历 IOA 并发出 select/execute；Industroyer2 遍历 IOA 改 ON/OFF | [S0604](上游原文/文档/MITRE-ATT&CK-S0604-Industroyer.html)、[S1072](上游原文/文档/MITRE-ATT&CK-S1072-Industroyer2.html) |
| ICS `T1695.001` / `T1691.001/.002` | IEC 101 载荷占用串口 COM 口，阻断控制与上报通道 | [S0604](上游原文/文档/MITRE-ATT&CK-S0604-Industroyer.html) |
| ICS `T0801` / `T0888` | Industroyer2 总召唤与跨优先级连接/IO 状态轮询 | [S1072](上游原文/文档/MITRE-ATT&CK-S1072-Industroyer2.html) |
| ICS `T0836` / `T1692.001` | 按 ASDU/IOA 改写 ON/OFF 与 SBO/Select-Execute/Invert Default State 命令 | [S1072](上游原文/文档/MITRE-ATT&CK-S1072-Industroyer2.html) |
| ICS `T0881` | 终止指定进程并重命名以防自动重启 | [S1072](上游原文/文档/MITRE-ATT&CK-S1072-Industroyer2.html) |
| ICS `T0809` / `T0800` / `T0814` / `T0837` | ABB PCM600 配置擦除、SIPROTEC 固件更新模式与 `CVE-2015-5374` DoS | [S0604](上游原文/文档/MITRE-ATT&CK-S0604-Industroyer.html) |

## 3. 检测观测与核对清单

- IEC 104 网络信号：非授权主站 IP 发起的 `STARTDT`/总召唤（`C_IC_NA_1`）；针对同一 ASDU 公共地址的大范围 IOA 遍历与 `range`/`shift` 式顺序操作；select/execute 或翻转默认状态类命令密集出现；跨多个远方站 IP 的轮询与写入节奏突变。字段口径见 [IEC104.md](../工控协议命令卡/IEC104.md) 的 `iec60870_104.type`、`iec60870_asdu.typeid`、`addr`、`causetx`、`ioa`、`numix`。
- 其他协议对照信号：IEC 101 串口 COM 口被异常占用/争用（对应 `T1695.001`/`T1691.001`）、IEC 61850 客户端浏览与非预期控制/write 服务、OPC DA 非授权连接；上述不是 Industroyer2 的模块，仅用于 2016 版或同类 ICS 威胁的横向覆盖。
- 宿主与擦除信号：计划任务在非维护时段创建并紧接着执行工业控制程序；合法进程被终止且文件名追加 `.MZ`；Windows 服务 `ImagePath` 变更与伪装 Notepad 的后门；`LDAP://ROOTDSE`/`GPT.INI` 与 GPO 下发组合、`/dev/urandom`、`shred --no-preserve-root`、`/dev/dsk` 等擦除器字符串；YARA 规则名与关键字符串见上表与对应上游文件。
- 日志与事件字段：变电站/配网主站通信日志（源 IP、ASDU 地址、IOA、传送原因、命令类型与时间戳）、Windows 安全/系统日志中计划任务与服务变更事件（事件 ID 写卡时核对）、EDR 进程树与文件重命名记录、Linux/Solaris 认证与 shell 历史（仅自有授权主机采集）；SIS/SCADA 侧告警与 SOE 时间对齐。
- 误报边界：调度计划内的总召唤、遥控选择与执行、保护定值/状态切换会产生相同协议字段；检修窗口内的进程重启、服务变更与批量脚本可能命中擦除器字符串的个别项（因此规则采用多串组合而非单串）；IEC 104 无内建认证，`STARTDT` 成功不等于恶意；YARA 命中需结合文件上下文与隔离沙箱静态复核，不能直接在生产主机执行扫描或删除。

| 观测面 | 优先信号 | 字段/日志口径 | 主要误报边界 |
| --- | --- | --- | --- |
| IEC 104 主站行为 | 非授权源 IP 总召唤、IOA 顺序遍历、SBO/Select-Execute 与翻转状态密集出现 | `iec60870_104.type`、`iec60870_asdu.{typeid,addr,causetx,ioa,numix}` | 计划内总召、遥控与检修切换 |
| IEC 101 / 61850 / OPC DA | 串口 COM 口争用、61850 非预期浏览/写、OPC DA 非授权连接 | 见 [IEC104.md](../工控协议命令卡/IEC104.md) 与 [OT检测.md](../工控协议命令卡/OT检测.md) | 仅对应 2016 版或多协议同类威胁，非 Industroyer2 载荷 |
| Windows 宿主 | 计划任务创建执行工业程序、进程终止加 `.MZ`、服务 ImagePath 变更、伪装 Notepad | Windows 事件 ID 与 EDR 字段写卡时核对 | 维护窗口内合法服务重启 |
| 擦除与下载器 | GPO/POWERGAP 组合、`/dev/urandom`、`shred --no-preserve-root`、`/dev/dsk` | 四份 YARA 规则名与多串组合条件 | 单串命中运维脚本，需离线多串复核 |

- 核对顺序：先确认来源是否为授权主站/工程站，再看命令类型与 IOA 分布是否偏离正常轮询，随后与计划任务、服务变更和擦除器字符串命中对齐；YARA 命中需离线复核，不在生产主机运行扫描。
- ATT&CK ID（已由 [MITRE-ATT&CK-S0604-Industroyer.html](上游原文/文档/MITRE-ATT&CK-S0604-Industroyer.html) 与 [MITRE-ATT&CK-S1072-Industroyer2.html](上游原文/文档/MITRE-ATT&CK-S1072-Industroyer2.html) 核对）：ICS `T0801`、`T0802`、`T0806`、`T0809`、`T0813`、`T0814`、`T0815`、`T0827`、`T0836`、`T0837`、`T0881`、`T0888`、`T1692.001`、`T1691.001/.002`、`T1695.001`、`T0800`；Enterprise `T1543.003`、`T1554`、`T1090.003`、`T1046`。未列出的具体子技术 ID 写卡时核对。

## 4. 来源与许可

- 来源 1：ESET Research，*Industroyer: Biggest threat to industrial control systems since Stuxnet*（2017-06-12），原始地址 <https://www.welivesecurity.com/2017/06/12/industroyer-biggest-threat-industrial-control-systems-since-stuxnet/>，库内 [ESET-Industroyer-2017.html](上游原文/文档/ESET-Industroyer-2017.html)；*Industroyer2: Industroyer reloaded*（2022-04-12），原始地址 <https://www.welivesecurity.com/2022/04/12/industroyer2-industroyer-reloaded/>，库内 [ESET-Industroyer2-2022.html](上游原文/文档/ESET-Industroyer2-2022.html)；取得 2026-12-24；版权归 ESET，仅作离线引用，**独立归档，不并入自写 MIT 内容**。
- 来源 2：MITRE ATT&CK for ICS，Software S0604（<https://attack.mitre.org/software/S0604/>，库内 [MITRE-ATT&CK-S0604-Industroyer.html](上游原文/文档/MITRE-ATT&CK-S0604-Industroyer.html)）与 S1072（<https://attack.mitre.org/software/S1072/>，库内 [MITRE-ATT&CK-S1072-Industroyer2.html](上游原文/文档/MITRE-ATT&CK-S1072-Industroyer2.html)）；取得 2026-12-24；© The MITRE Corporation，ATT&CK® 为注册商标，按发布方条款引用，**独立归档，不并入自写 MIT 内容**。
- 来源 3：cado-security/DFIR_Resources_Industroyer2（<https://github.com/cado-security/DFIR_Resources_Industroyer2>），库内 [上游原文/DFIR_Resources_Industroyer2/](上游原文/DFIR_Resources_Industroyer2/)；固定提交 `7133b61f23954990d22c6bd85de0e26871427425`（`main` 浅克隆，无 tag）；取得 2026-12-24；许可 Apache 2.0（见 [LICENSE](上游原文/DFIR_Resources_Industroyer2/LICENSE)）；独立归档，不并入自写 MIT 内容。
- 未取得的上游原文：ESET 白皮书 `Win32/Industroyer: A new threat for industrial control systems` 完整 PDF 与样本二进制；未复制、未分析，协议字段以已保存 HTML 与 ATT&CK 条目为准，其余标「写卡时核对」。
- 自写正文：项目补写，MIT 许可；适用条件：仅离线复盘公开报告与静态规则用于检测设计，不执行载荷、YARA 或针对真实第三方电力设施的探测；影响结论按报告发布时点与目标环境限定。
- 证据状态：来源报告。
