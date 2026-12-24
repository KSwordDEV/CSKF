# Siemens TIA Portal / S7-1500 / WinCC 认证会话与审计字段核对（R-DEEP-023）

范围：Siemens S7 经典 S7comm 与 S7-1500/S7-1200 的 S7comm-plus（含 InitSSL/TLS 与口令合法化）协议结构、TIA Portal/STEP 7 项目保护基线、WinCC 审计日志字段核对与离线检测观测。通用 S7comm 只读设备识别卡见 [S7comm.md](../工控协议命令卡/S7comm.md)，管理面核对见 [PLC管理面.md](../工控协议命令卡/PLC管理面.md)，通用检测与边界见 [OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)。

安全边界：仅做源码静态摘录、授权实验台镜像口离线抓包与配置基线核对；不连接生产 S7-1500、不尝试口令/合法化认证、不执行 PLC Stop、下载/上传或工程下载操作，不提取或破解第三方项目密码。

## 机制与材料拆解

### 1. 经典 S7comm（ISO-on-TCP，协议 ID 0x32）

- [snap7/src/core/s7_isotcp.cpp](上游原文/snap7/src/core/s7_isotcp.cpp) 第 84–142 行构造 TPKT/COTP Connection Request：COTP 参数含 PDU 大小协商 `FControlPDU.COTP.Params.PduSizeCode = 0xC0`、长度 `0x01`，默认 `PduSizeVal = 0x0B`（第 110 行注释 “Our Default”）；TSAP 参数源码 `TSAP[0] = 0xC1`、目的 `TSAP[4] = 0xC2`，各占 2 字节大端（第 112–121 行）；TPKT 长度字段为 `LO_Lenght = IsoLen`，COTP 类型 `PDUType = pdu_type_CR`（第 134–141 行）。
- [wireshark/epan/dissectors/packet-s7comm.c](上游原文/wireshark/epan/dissectors/packet-s7comm.c) 第 34 行 `S7COMM_PROT_ID 0x32`，第 47–50 行 ROSCTR：`JOB 0x01`、`ACK 0x02`、`ACK_DATA 0x03`、`USERDATA 0x07`；第 62–68 行错误类：`NONE 0x00`、`APPREL 0x81`、`OBJDEF 0x82`、`RESOURCE 0x83`、`SERVICE 0x84`、`SUPPLIES 0x85`、`ACCESS 0x87`；第 299–303 行服务：`CPU 0x00`、`MODETRANS 0x01`、`SETUPCOMM 0xF0`、`READVAR 0x04`、`WRITEVAR 0x05`。
- Userdata 功能（第 305–330 行）：`FUNCREQUESTDOWNLOAD 0x1A`、`FUNCDOWNLOADBLOCK 0x1B`、`FUNCDOWNLOADENDED 0x1C`、`FUNCSTARTUPLOAD 0x1D`、`FUNCUPLOAD 0x1E`、`FUNCENDUPLOAD 0x1F`、`FUNCPISERVICE 0x28`、`FUNC_PLC_STOP 0x29`、`FUNC_INVALID 0xFF`；对应 Info 名称 “PI Service”“PLC Stop” 等（第 325–330 行附近）。
- 存储区与字长：[packet-s7comm.c](上游原文/wireshark/epan/dissectors/packet-s7comm.c) 第 336–347 行区域常量 `AREA_DATARECORD 0x01`、`AREA_SYSINFO 0x03`、`AREA_SYSFLAGS 0x05`、`AREA_P 0x80`、`AREA_INPUTS 0x81`、`AREA_OUTPUTS 0x82`、`AREA_FLAGS 0x83`、`AREA_DB 0x84`、`AREA_DI 0x85`、`AREA_LOCAL 0x86`；[snap7/src/core/s7_types.h](上游原文/snap7/src/core/s7_types.h) 第 43–48 行给出 `S7AreaPE 0x81`、`PA 0x82`、`MK 0x83`、`DB 0x84`、`CT 0x1C`、`TM 0x1D`，第 52–59 行字长 `S7WLBit 0x01`、`S7WLByte 0x02`、`S7WLWord 0x04`、`S7WLDWord 0x06`、`S7WLReal 0x08` 等。
- 认证属性：经典 S7comm 协议本身不携带口令/会话认证（依赖 PLC 保护级别、PG/网络访问配置与网络隔离）；读/写/上下载/停机功能在同一 TCP 102 会话内仅由功能码区分，离线观测时应重点盯 Userdata 的下载/上传与 `PLC Stop`。

### 2. S7comm-plus（S7-1500/S7-1200：InitSSL → TLS → 会话 → 口令）

- [S7CommPlusDriver/src/S7CommPlusDriver/S7CommPlusConnection.cs](上游原文/S7CommPlusDriver/src/S7CommPlusDriver/S7CommPlusConnection.cs) 的 `Connect()`（第 392 行起）按注释步骤执行：
  - 第 409 行 “Step 1: Unencrypted InitSSL Request / Response”：构造 `new InitSslRequest(ProtocolVersion.V1, 0, 0)` 发送；
  - 第 436 行 “Step 2: Activate TLS. Everything from here onwards is TLS encrypted.”：调用 `m_client.SslActivate()`；
  - 第 447 行 “Step 3: CreateObjectRequest / Response (with TLS)”：在 TLS 内创建会话；
  - 第 521–522 行 “Step 6: Password”：调用 `legitimate(serverSession, password, username)` 进行口令合法化。
- 帧封装（`S7CommPlusConnection.cs` 第 183–236 行）：注释列出 “4 Byte TPKT Header + 3 Byte ISO-Header + 5 Byte TLS Header + 17 Bytes addition from TLS + 4 Byte S7CommPlus Header + 4 Byte S7CommPlus Trailer”；发送时 `packet[0] = 0x72`、`packet[1] = protoVersion`、随后 2 字节大端长度，最后一片追加 4 字节 trailer（`0x72, protoVersion, 0, 0`）；接收端检查首字节 `0x72` 并处理分片重组与 SystemEvent 协议版本 `0xfe`。
- [Core/InitSslRequest.cs](上游原文/S7CommPlusDriver/src/S7CommPlusDriver/Core/InitSslRequest.cs) 定义 `TransportFlags = 0x30`、`ProtocolVersion`、`FunctionCode`（`Functioncode.InitSsl`）、`SequenceNumber`、`SessionId`、`IntegrityId`、`WithIntegrityId`（构造时置 false），序列化顺序为 `Opcode.Request`、保留 2 字节、FunctionCode、保留 2 字节、SequenceNumber、SessionId、TransportFlags、保留 4 字节。
- [Core/Functioncode.cs](上游原文/S7CommPlusDriver/src/S7CommPlusDriver/Core/Functioncode.cs)：`Explore 0x04bb`、`CreateObject 0x04ca`、`DeleteObject 0x04d4`、`SetVariable 0x04f2`、`GetVariable 0x04fc`、`AddLink 0x0506`、`RemoveLink 0x051a`、`GetLink 0x0524`、`SetMultiVariables 0x0542`、`GetMultiVariables 0x054c`、`BeginSequence 0x0556`、`EndSequence 0x0560`、`Invoke 0x056b`、`SetVarSubStreamed 0x057c`、`GetVarSubStreamed 0x0586`、`GetVariablesAddress 0x0590`、`Abort 0x059a`、`Error2 0x05a9`、`InitSsl 0x05b3`。
- [Core/Opcode.cs](上游原文/S7CommPlusDriver/src/S7CommPlusDriver/Core/Opcode.cs)：`Request 0x31`、`Response 0x32`、`Notification 0x33`、`Response2 0x02`；[Core/ProtocolVersion.cs](上游原文/S7CommPlusDriver/src/S7CommPlusDriver/Core/ProtocolVersion.cs)：`V1 0x01`、`V2 0x02`、`V3 0x03`、`SystemEvent 0xfe`。
- 会话与完整性：发送功能对象前设置 `funcObj.IntegrityId = GetNextIntegrityId(funcObj.FunctionCode)`（`S7CommPlusConnection.cs` 第 150 行附近），与 `SessionId`、`SequenceNumber` 一起构成功能级会话状态；`S7p` 工具类（[Core/S7p.cs](上游原文/S7CommPlusDriver/src/S7CommPlusDriver/Core/S7p.cs) 第 22 行起）统一大端编码字节/16/32/64 位字段。
- 判读要点：Step 1 InitSSL 在 TLS 建立前明文发送是协议设计，不应仅凭“102 端口出现明文 0x72 帧”判定未加密；Step 2 之后才是 TLS。口令合法化在 TLS 内完成，离线抓包通常看不到明文口令，但可通过连接序列与 PLC 侧认证失败/锁定日志观测。

### 3. TIA Portal / STEP 7 项目与配置基线

- TIA Portal/STEP 7 工程为闭源商业格式（项目文件 `.ap*`、归档 `.zap*` 等为私有容器，内部包含设备/网络组态、PLC 程序块、HMI/WinCC 配置与变量），本次未取得可再分发的格式规范或官方手册，内部文件结构与字段名写卡时以授权环境中的 TIA 版本与备份文件核对。
- 配置基线核对项（文档核对，具体菜单/版本写卡时核对）：启用 TIA Portal 项目保护密码与块 know-how 保护；S7-1500 启用保护级别/读写保护与 PG 通信安全（TLS）并管理证书；按需关闭允许远程 PUT/GET 等传统访问方式；限制工程站与 PLC 所在网段，工程站启用磁盘/账户审计与补丁基线；对项目归档做离线备份与变更记录。
- WinCC 审计日志（Audit Trail）字段核对（文档核对，实际列名/表名随 WinCC 版本与组态变化，写卡时核对）：常见审计内容包含时间戳、计算机/服务器、用户/账户、操作/事件类型（登录/注销、变量写入、报警确认、组态/运行切换等）、对象/变量名、旧值/新值、原因/注释与结果；审计库/归档应启用访问控制、时间同步与集中留存，并监控审计功能被关闭、审计表被清空或管理员账户异常变更。

### 4. 经典 S7comm 与 S7comm-plus 对照及记录字段

| 维度 | 经典 S7comm | S7comm-plus |
| --- | --- | --- |
| 传输 | TPKT + COTP（TSAP 0xC1/0xC2） | TCP 102 上叠加 TLS 与 0x72 封装 |
| 协议标识 | 0x32，ROSCTR Job/Ack/Ack_Data/Userdata | 0x72 头 + Opcode 0x31/0x32/0x33 |
| 认证/加密 | 协议无内建认证 | InitSSL（0x05b3）→ TLS → 会话 → 口令合法化 |
| 典型功能 | Setup/Read/Write、Userdata 下载/上传、PLC Stop | Explore/CreateObject/SetVariables/AddLink/InitSsl |
| 关键观测 | 非工程站写 DB、下载/上传、PLC Stop | InitSSL 后异常 Explore/SetMultiVariables、证书/认证失败 |

- 实验台记录：`<PCAP_FILE>`、工程站/HMI 测试占位地址、TIA/WinCC 版本、抓包时间窗；不写生产 PLC IP、真实用户名口令与证书私钥。
- 日志核对记录：WinCC 审计事件的时间戳/用户/计算机/动作/对象/旧值/新值/结果；PLC 诊断与安全事件；工程站 Windows 登录与 TIA 进程事件。
- 证据边界：本页未连接 PLC、未执行 TIA 下载/上传或 WinCC 登录，未解密 TLS 会话；S7comm-plus 的 TLS 证书细节、口令合法化算法与 WinCC 审计表列名以授权环境与官方手册核对。

### 5. 离线核对命令卡（被动抓包）

服务：S7comm/S7comm-plus ｜ 端口：102/tcp（ISO-on-TCP，S7comm-plus 叠加 TLS） ｜ 动作：离线统计 TCP 102 会话、经典 S7comm 的 ROSCTR/功能码与区域；核对 S7comm-plus 的 InitSSL/TLS 序列线索 ｜ 工具：`tshark` ｜ 适用系统与版本：S7-300/400 经典 S7comm，S7-1200/1500 S7comm-plus；TShark 4.6.x（S7comm-plus 无主树解析器，字段/插件写卡时核对） ｜ 前提：授权实验台或镜像口被动抓包，不连接 PLC、不发送作业 ｜ 占位符：`<PCAP_FILE>` ｜ 证据状态：静态摘录

`tshark -r <PCAP_FILE> -Y 'tcp.port == 102' -T fields -e frame.number -e ip.src -e ip.dst -e tcp.flags -e _ws.col.Info`
条件：已有抓包时先梳理 TCP 102 会话建立、方向与持续时间时使用。
作用：按端口过滤并输出 TCP 标志与 Info，区分 COTP 连接、S7 作业与异常长连接/多次重连。

`tshark -r <PCAP_FILE> -Y 's7comm' -T fields -e frame.number -e s7comm.header.rosctr -e s7comm.param.func -e _ws.col.Info`
条件：经典 S7comm 抓包中核对 Job/Ack_Data/Userdata、Setup/Read/Write 等功能码时使用。
作用：输出 ROSCTR、参数功能码与 Info；Userdata 子功能（下载/上传/PI Service/PLC Stop）结合 Info 与原始字段展开核对。

`tshark -r <PCAP_FILE> -Y 's7comm.param.item.db' -T fields -e frame.number -e s7comm.param.item.db -e _ws.col.Info`
条件：需要定位读写请求操作的 DB 块与条目时使用。
作用：过滤含 DB 号参数的报文并输出 DB 号，用于非 HMI 主机异常读写观测；具体字段随版本核对。

## 检测观测与核对清单

- 网络信号：非工程站/非 HMI 主机访问 TCP 102；经典 S7comm 出现 `Userdata` 下载/上传（0x1A–0x1F）、`PI Service`（0x28）或 `PLC Stop`（0x29）来自非工程站；对 DB/输出区（0x82/0x84）的写请求来源异常；S7comm-plus 出现外部主机 InitSSL（FunctionCode 0x05b3）后直接进入 Explore/CreateObject/SetMultiVariables/AddLink，或非预期 TLS 会话、证书变更、频繁重连与认证失败；同一 PLC 同时出现 S7comm-plus 与经典 S7comm 明文作业。
- 日志/事件字段：WinCC 审计日志（时间戳、用户、计算机、事件/动作、变量、旧值/新值、结果）；PLC 诊断缓冲区与安全事件（若启用）；TIA Portal 工程站 Windows 事件日志（账户登录、TIA 进程、工程归档访问）；PCAP 的源/目的 IP、TCP 102 会话、S7comm ROSCTR/功能码/DB 号，以及 S7comm-plus `0x72` 协议版本/功能码/TLS 握手记录。
- 基线核对：维护允许连接 PLC 的工程站与 HMI 白名单（IP/MAC/账户）；比对 TIA 项目保护、PLC 保护级别、TLS/PG 安全配置与备份；确认 WinCC 审计已启用、审计库权限与归档周期符合要求；定期复核工程变更单与下载/上传窗口。
- 误报边界：检修窗口内 TIA 工程下载/在线监控与诊断；WinCC/HMI 正常轮询读写；冗余 WinCC 服务器切换、报警归档与时间同步；证书正常轮换与 TLS 重连；PLC 固件升级后的重新组态。
- ATT&CK ID：写卡时核对（OT 检测入口见 [OT检测](../工控协议命令卡/OT检测.md)）。

## 相关

- [PLC 与 SCADA 平台 README](README.md)、[S7comm.md](../工控协议命令卡/S7comm.md)、[PLC管理面.md](../工控协议命令卡/PLC管理面.md)、[OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)。

## 来源与许可

- 来源：snap7（https://github.com/SCADACS/snap7），固定提交 `f6ff90317ca5d54250f4dcd29209689a74e26d82`，许可 LGPL v3（[上游原文/snap7/lgpl-3.0.txt](上游原文/snap7/lgpl-3.0.txt)）。
- 来源：Wireshark（https://github.com/wireshark/wireshark），固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`，许可 GPL-2.0-or-later（[上游原文/wireshark/COPYING](上游原文/wireshark/COPYING)）。
- 来源：S7CommPlusDriver（https://github.com/thomas-v2/S7CommPlusDriver），固定提交 `dbd61e447c7aaf4486cf1f1fe0201212a6bd93c8`，许可 LGPL v3（[上游原文/S7CommPlusDriver/LICENSE](上游原文/S7CommPlusDriver/LICENSE)）。
- 取得时间：2026-12-24；非 MIT 上游独立归档，不并入自写 MIT 内容。西门子 TIA Portal/WinCC 为闭源商业软件，官方手册与项目格式未随库归档；TIA 项目结构与 WinCC 审计日志列名以授权环境实际版本为准，写卡时核对。
- 适用条件：仅用于授权实验台/镜像口的被动抓包、离线解析、配置基线核对与检测观测设计；不连接生产 PLC、不尝试口令或合法化认证、不执行下载/停机/写变量。
- 证据状态：静态摘录。
