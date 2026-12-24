# Schneider EcoStruxure/Unity Pro（UMAS）与 Mitsubishi MELSEC（MC 协议）工程协议拆解（R-DEEP-025）

## 1. 标题与范围

本页拆解两类厂商工程协议的公开可核对部分：施耐德 Modicon PLC 的 UMAS（Unified Messaging Application Services，承载于 Modbus/TCP 功能码 90）与三菱电机 MELSEC 的 MC 协议 3E 帧（工程站与 Q/L/iQ-R 系列 PLC 的标签/软元件访问）。分析锚点为 TU Eindhoven 的 Zeek 解析器 `znpa-umas` 与 Go 客户端库 `go-mcprotocol` 的固定提交，逐点引用函数、常量表与日志基线；EcoStruxure Control Expert（原 Unity Pro）与 GX Works 的默认口令、工程文件与工程站配置属闭源商业软件，只写核对边界，不写未经核实的默认凭据或端口。

- 上游原文与许可见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指 `上游原文/znpa-umas/` 与 `上游原文/go-mcprotocol/` 内对应原仓库路径的行号。
- 证据状态：**静态摘录**（只读固定提交源码/日志基线；未编译 Zeek 包或 Go 库，未连接 PLC，未抓包或发送 UMAS/MC 写请求；厂商默认配置部分为文档核对口径）。
- 安全边界：仅用于授权隔离实验台与离线 pcap/日志判读；不连接生产 Modicon 或 MELSEC 控制器，不执行策略下载、写软元件、启停任务或口令尝试；先评估停机与工艺影响。

## 2. 机制与材料拆解

### 2.1 UMAS 承载方式与 Zeek 日志字段

[README.md](上游原文/znpa-umas/README.md) 第 5–11 行明确 UMAS 的位置：「Zeek's built-in Modbus analyzer recognizes function code 90 as `PROGRAM_UNITY` but does not parse its payload. This package writes every UMAS request and response, with its UMAS function code and session key, to a new log, `modbus_umas.log`.」即工程协议不是独立端口，而是复用 Modbus/TCP 502/tcp 的功能码 `90 (0x5A)`；[README.md](上游原文/znpa-umas/README.md) 第 63–83 行给出 `modbus_umas.log` 逐字段定义：`ts`、`uid`、`id`（连接四元组）、`is_orig`、`tid`、`unit`、`func`（恒为 `PROGRAM_UNITY`）、`request_response`（`REQUEST`/`RESPONSE`）、`umas_func`、`session_key`。其中 `session_key` 的说明为「It is non-zero in messages that need a PLC reservation, obtained with `TAKE_PLC_RESERVATION`, and `0` otherwise.」——它是判断工程站是否已取得 PLC 预留（ownership）的关键状态字段。

[main.zeek](上游原文/znpa-umas/scripts/main.zeek) 第 18–35 行定义 `Umas_Record` 与 `const max_pending = 100 &redef`，第 37–42 行把 `502/tcp` 加入 `tcp_content_delivery_ports_orig` / `tcp_content_delivery_ports_resp`。第 60–80 行 `parse_stream()` 的注释说明实现路径：按 MBAP 长度字段切分 Modbus/TCP ADU，仅取每个 ADU 前 10 字节中的 UMAS 会话键与功能码，按 `tid` 暂存；当 Zeek 分析器对同一 `tid` 抛出 `modbus_message` 时才写日志，因此时间戳与 `modbus.log` 对齐。[README.md](上游原文/znpa-umas/README.md) 第 134–144 行列出重要限制：不解析功能特定载荷、只监控 502/tcp、Modbus 异常响应 `0xDA` 不进 `modbus_umas.log`（仍在 `modbus.log`）、TCP 流缺口后丢弃该方向解析状态、`tcp_contents` 增加高流量链路开销。

[modbus_umas.log](上游原文/znpa-umas/tests/baseline/analyzer.modbus_umas/modbus_umas.log) 与 [README.md](上游原文/znpa-umas/README.md) 第 85–93 行的脱敏测试基线展示了典型顺序：`TAKE_PLC_RESERVATION`（`REQUEST`）→ `RES_OK`（`RESPONSE`）→ `GET_PLC_STATUS`（`REQUEST`，`session_key` 为非零值）。这说明 UMAS 会话先申请预留、再携带会话键执行状态查询或工程操作，日志侧可按「预留申请 → 成功响应 → 带会话键操作 → 释放」的顺序核对。

### 2.2 UMAS 功能码语义（consts.zeek）

[consts.zeek](上游原文/znpa-umas/scripts/consts.zeek) 第 6–38 行 `umas_func_codes` 常量表逐项定义了工程站视角的功能码；按用途分组摘录关键项：

| 类别 | 功能码与名称（摘自 `consts.zeek`） | 核对含义 |
| --- | --- | --- |
| 初始化与识别 | `0x01 QUERY_GET_COM_INFO`、`0x02 GET_PLC_INFO`、`0x03 READ_PROJECT_INFO`、`0x04 GET_PLC_STATUS`、`0x06 GET_MEMORY_CARD_INFO`、`0x58 CHECK_PLC` | 通信初始化、PLC ID、项目信息、内部状态与连接状态查询 |
| 会话预留 | `0x10 TAKE_PLC_RESERVATION`、`0x11 RELEASE_PLC_RESERVATION`、`0x12 KEEP_PLC_RESERVATION_ALIVE` | 分配/释放「PLC owner」并保活，决定 `session_key` 是否为非零 |
| 读写与变量 | `0x20 READ_MEMORY_BLOCK`、`0x21 WRITE_MEMORY_BLOCK`、`0x22 READ_VARIABLES`、`0x23 WRITE_VARIABLES`、`0x24 READ_COILS_REGISTERS`、`0x25 WRITE_COILS_REGISTERS`、`0x70 READ_IO_OBJECT`、`0x71 WRITE_IO_OBJECT` | 内存块、系统位/字/策略变量、线圈/保持寄存器与 I/O 对象读写 |
| 策略传输 | `0x30 INITIALIZE_DOWNLOAD`、`0x31 DOWNLOAD_BLOCK`、`0x32 END_STRATEGY_DOWNLOAD`、`0x33 INITIALIZE_UPLOAD`、`0x34 UPLOAD_BLOCK`、`0x35 END_STRATEGY_UPLOAD` | 注释明确 download 为「工程 PC → PLC」、upload 为「PLC → 工程 PC」，方向易混 |
| 任务与状态响应 | `0x40 START_TASK`、`0x41 STOP_TASK`、`0x50 CSA_REQUESTS`、`0xFD RES_ERR`、`0xFE RES_OK` | 任务启停、内存操作与响应状态；未知码记为 `unknown-<十进制>` |

[README.md](上游原文/znpa-umas/README.md) 第 97–108 行补充说明：响应中 `umas_func` 记录的是 `RES_OK` 或 `RES_ERR` 而非请求码；未知码以十进制输出（如 `0x99` → `unknown-153`），避免与十六进制混淆。功能名沿用公开「The Unity (UMAS) protocol」系列，非厂商官方命名，写检测规则时应按现场固件复核。

### 2.3 MELSEC MC 协议 3E 帧结构（go-mcprotocol）

[station.go](上游原文/go-mcprotocol/mcp/station.go) 第 8–27 行给出 3E 帧二进制模式常量（源码以十六进制字符串表示小端字节序列）：`SUB_HEADER = "5000"`（注释「3Eフレームでは固定」）、`HEALTH_CHECK_COMMAND = "1906"`（注释「binary mode expression. if ascii mode then 0619」）、`READ_COMMAND = "0104"`（ASCII 模式为 `0401`）、`WRITE_COMMAND = "0114"`（ASCII 模式为 `1401`）、`MONITORING_TIMER = "1000"`（注释 3 秒）。即按小端字节解释时，读命令为 `0x0401`、写命令为 `0x1401`、回送测试为 `0x0619`。第 29–40 行 `deviceCodes` 定义软元件代码：`X:9C`、`Y:9D`、`M:90`、`L:92`、`F:93`、`V:94`、`B:A0`、`W:B4`、`D:A8`。第 52–59 行 `NewLocalStation()` 给出本地站默认字段：`networkNum "00"`、`pcNum "FF"`、`unitIONum "FF03"`、`unitStationNum "00"`（注释分别说明自局固定值）。

[station.go](上游原文/go-mcprotocol/mcp/station.go) 第 61–82 行 `BuildHealthCheckRequest()` 构造回送测试帧：`HEALTH_CHECK_COMMAND + HEALTH_CHECK_SUBCOMMAND + returnDataNum("0500") + returnData("4142434445", 即 "ABCDE")`，加上子头、站号字段、按小端写入的 2 字节数据长度与 `MONITORING_TIMER`。第 84–110 行 `BuildReadRequest()` 注明偏移地址按 Q 系列取 3 字节小端、iQ-R 取 4 字节小端（引用「MELSECコミュニケーションプロトコル リファレンス(p67)」），点数固定 2 字节。[client.go](上游原文/go-mcprotocol/mcp/client.go) 第 28–70 行 `HealthCheck()` 引用「MELSECコミュニケーションプロトコル p180 / 11.4 折返しテスト」，要求响应长度恰为 18 字节、`resp[11:13] == "0500"`、`resp[13:18] == "4142434445"`；第 73–108 行 `Read()` 按 `22+2*numPoints` 分配响应缓冲，注释解释 22 字节为「sub header + network num + unit i/o num + unit station num + response length + response code」；第 140–170 行 `Write()` 则给出 22 字节响应头。[code.go](上游原文/go-mcprotocol/mcp/code.go) 第 10–20 行说明 Binary 模式通信量约为 ASCII 模式一半且按低字节到高字节存放，ASCII 模式从高字节到低字节存放。

### 2.4 厂商工程站与默认配置核对边界

EcoStruxure Control Expert（原 Unity Pro）、GX Works2/GX Works3 的工程文件格式、工程口令、CPU 密码/远程口令设置、默认监听端口与工程站服务账户均为闭源或受限厂商资料，本批未取得可再分发文本；写卡时核对项包括：Modicon 侧 502/tcp 上除标准 Modbus 功能码外是否启用 FC90/UMAS、工程站与 PLC 的预留/解锁策略；MELSEC 侧 MC 协议监听端口、二进制/ASCII 模式、口令锁定与 IP 过滤白名单；GX Works 工程文件的版本与 ACL。以上端口、默认值与事件字段均标「写卡时核对」，不从开源客户端的本地站默认值推断现场配置。

### 2.5 UMAS 会话状态机与日志判读步骤

按 [consts.zeek](上游原文/znpa-umas/scripts/consts.zeek) 与 [README.md](上游原文/znpa-umas/README.md) 的会话键语义，可把一次典型 UMAS 工程交互拆成四段核对：

1. 初始化与识别：`QUERY_GET_COM_INFO`（0x01）→ `GET_PLC_INFO`（0x02）/`READ_PROJECT_INFO`（0x03）/`GET_PLC_STATUS`（0x04），此时 `session_key` 通常为 0；`ECHO`（0x0A）用于同步。
2. 预留：`TAKE_PLC_RESERVATION`（0x10）请求 PLC 所有权，响应 `RES_OK`（0xFE）后，后续需要预留的消息携带非零 `session_key`；`KEEP_PLC_RESERVATION_ALIVE`（0x12）保活。
3. 工程操作：内存块/变量/线圈寄存器读写（0x20–0x25、0x70/0x71）与策略传输（0x30→0x31→0x32 下载，0x33→0x34→0x35 上传）；任务启停为 `0x40`/`0x41`，`CSA_REQUESTS`（0x50）直接操作内存。
4. 释放与异常：`RELEASE_PLC_RESERVATION`（0x11）释放所有权；`RES_ERR`（0xFD）或 Modbus 异常 `0xDA` 表示错误（后者不写入 `modbus_umas.log`）。

判读时以 `uid` 与 `id` 定位连接，用 `tid` 对齐 `modbus.log` 与 `modbus_umas.log`，观察 `session_key` 的出现/消失时点与 `umas_func` 的顺序，而不是只看单条 `WRITE_*` 记录。[main.zeek](上游原文/znpa-umas/scripts/main.zeek) 的 `max_pending = 100` 与 TCP 流缺口丢弃状态的限制也需纳入日志完整性判断。

### 2.6 MC 协议 3E 帧字段逐段对照

按 [station.go](上游原文/go-mcprotocol/mcp/station.go) 与 [client.go](上游原文/go-mcprotocol/mcp/client.go) 的构造与响应检查，3E 帧二进制模式可核对字段如下（源码以十六进制字符串表示小端字节，端口与现场模式另核对）：

| 字段位置 | 来源常量/函数 | 可核对取值与含义 |
| --- | --- | --- |
| 子头 | `SUB_HEADER = "5000"` | 3E 帧固定值，二进制小端 `50 00` |
| 站号四字段 | `NewLocalStation()` | 本地站 `networkNum 00`、`pcNum FF`、`unitIONum FF03`、`unitStationNum 00` |
| 请求数据长度 | `BuildHealthCheckRequest()` | 按小端 `binary.Write` 取 2 字节，覆盖监视定时器与命令载荷 |
| 监视定时器 | `MONITORING_TIMER = "1000"` | 源码注释 3 秒 |
| 命令与子命令 | `READ_COMMAND`/`WRITE_COMMAND`/`HEALTH_CHECK_COMMAND` | 二进制表示 `0104`/`0114`/`1906`（对应 0x0401/0x1401/0x0619）；ASCII 表示为 `0401`/`1401`/`0619` |
| 软元件与偏移 | `deviceCodes`、`BuildReadRequest()` | `D:A8`、`M:90`、`X:9C`、`Y:9D` 等；Q 系列偏移 3 字节、iQ-R 4 字节小端，点数 2 字节 |
| 回送测试数据 | `BuildHealthCheckRequest()` / `HealthCheck()` | 请求 `0500`（5 个数据）+ `4142434445`（"ABCDE"）；响应要求 18 字节且 `[11:13]==0500`、`[13:18]==4142434445` |
| 响应头长度 | `client.go` `Read()`/`Write()` 注释 | 22 字节：子头、网络号、单元 I/O 号、单元站号、响应长度、响应码 |

## 3. 检测观测与核对清单

- UMAS 网络信号：502/tcp 上 Modbus 功能码 `90 (0x5A)`（`PROGRAM_UNITY`）；`umas_func` 出现 `TAKE_PLC_RESERVATION`、`KEEP_PLC_RESERVATION_ALIVE`、`INITIALIZE_DOWNLOAD`/`DOWNLOAD_BLOCK`/`END_STRATEGY_DOWNLOAD`、`UPLOAD_BLOCK`、`START_TASK`/`STOP_TASK`、`WRITE_MEMORY_BLOCK`/`WRITE_VARIABLES`/`WRITE_COILS_REGISTERS`/`WRITE_IO_OBJECT`；`session_key` 由 0 变为非零后持续保活；`RES_ERR` 密集出现；`unknown-<十进制>` 增长。
- UMAS 日志字段与口径：`modbus_umas.log` 的 `ts`、`uid`、`id.orig_h`/`id.orig_p`/`id.resp_h`/`id.resp_p`、`is_orig`、`tid`、`unit`、`func`、`request_response`、`umas_func`、`session_key`，与 `modbus.log` 按 `ts` 与 `tid` 对齐；字段说明与限制见 [README.md](上游原文/znpa-umas/README.md) 与 [main.zeek](上游原文/znpa-umas/scripts/main.zeek)。`modbus_umas.log` 属 Zeek 自定义日志，需先部署 `znpa-umas` 包并确认 `tcp_contents` 开销可接受，不能假定现成生产探针已有该字段。
- MELSEC 网络信号：3E 帧子头 `50 00`（小端 `0x5000`）、命令 `0x0401` 读 / `0x1401` 写 / `0x0619` 回送测试、响应码字节与 `22` 字节响应头；软元件代码 `D:A8`、`M:90`、`X:9C`、`Y:9D` 等；非工程站来源的写命令、跨站号/网络号访问或高频回送测试。端口与帧模式按现场配置核对（写卡时核对）。
- 误报边界：计划内工程下载的 `0x30→0x31→0x32` 三段式顺序、`TAKE_PLC_RESERVATION`/`RELEASE_PLC_RESERVATION` 成对出现、检修窗口内的任务启停与变量写入属正常；UMAS 未知功能码可能来自新版固件或工程站而非恶意；Zeek TCP 流缺口后的解析中断会造成日志空档；MC 协议回送测试常用于健康巡检，单次非零响应不等于写入。
| 观测面 | 优先信号 | 字段/日志口径 | 主要误报边界 |
| --- | --- | --- | --- |
| UMAS 会话 | `TAKE_PLC_RESERVATION` → `RES_OK` → 非零 `session_key` → `RELEASE_PLC_RESERVATION` | `modbus_umas.log`：`uid`、`id`、`tid`、`request_response`、`umas_func`、`session_key` | 工单内工程连接、预留保活 |
| UMAS 写与传输 | `WRITE_MEMORY_BLOCK`/`WRITE_VARIABLES`/`WRITE_COILS_REGISTERS`/`WRITE_IO_OBJECT`、`DOWNLOAD_BLOCK`、`STOP_TASK` | 与 `modbus.log` 按 `ts`/`tid` 对齐；`RES_ERR` 与 `unknown-<十进制>` 辅助判断 | 计划内下载、新版固件未知功能码 |
| UMAS 日志完整性 | 502/tcp 流缺口后 `modbus_umas.log` 空档 | `main.zeek` `max_pending=100` 与流重组限制 | 高流量链路的 `tcp_contents` 开销或丢包 |
| MELSEC 3E 帧 | 子头 `50 00`、命令 `0x0401`/`0x1401`/`0x0619`、软元件代码 | 现场解析器字段写卡时核对，端口与模式按设备配置核对 | 健康巡检的回送测试、计划内软元件写入 |
| 工程站侧 | 工程软件进程、工程文件变更与登录 | Windows 审计/EDR 字段写卡时核对 | 版本发布与备份窗口 |

- 核对顺序：先按 `id.orig_h`/`id.resp_h` 与现场工程站清单比对来源，再看 `umas_func`/MC 命令码是否属于写或策略传输类，最后与工单、PLC 运行状态及预留会话的起止时间对齐；`znpa-umas` 不解析载荷，不能仅凭日志判断下载的具体逻辑内容。
- ATT&CK ID：写卡时核对（本页只提供协议字段与会话语义，不强行绑定 technique ID）。

## 4. 来源与许可

- 来源 1：Security-Cluster-TU-Eindhoven/znpa-umas（<https://github.com/Security-Cluster-TU-Eindhoven/znpa-umas>），库内 [上游原文/znpa-umas/](上游原文/znpa-umas/)；固定提交 `0fa690e2786223ef7da2c10772ee30f184fd77cc`（`main` 浅克隆，无 tag）；取得 2026-12-24；许可 BSD 3-Clause（见 [LICENSE.txt](上游原文/znpa-umas/LICENSE.txt)）。**独立归档，不并入自写 MIT 内容**。
- 来源 2：future-architect/go-mcprotocol（<https://github.com/future-architect/go-mcprotocol>），库内 [上游原文/go-mcprotocol/](上游原文/go-mcprotocol/)；固定提交 `abfb4ef2fb9bf81127e72565d8b3e0acbd4d6b4d`（`master` 浅克隆，无 tag）；取得 2026-12-24；许可 Apache 2.0（见 [LICENSE](上游原文/go-mcprotocol/LICENSE)）。**独立归档，不并入自写 MIT 内容**。
- 未取得的上游原文：Schneider EcoStruxure Control Expert / Unity Pro 与 Mitsubishi GX Works 官方手册、默认口令与工程文件规范，闭源商业软件与受限分发，未抓取、未复制；相关数值与配置均标「写卡时核对」，不伪造默认值或协议扩展。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态摘录开源解析器与客户端的常量、帧字段和日志说明，用于离线学习与检测字段设计，不编译、不运行、不连接真实 PLC；现场部署前须以厂商手册与实测流量复核。
- 证据状态：静态摘录。
