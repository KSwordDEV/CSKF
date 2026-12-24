# 上游原文清单（PLC 与 SCADA 平台：Siemens TIA Portal / S7-1500 / WinCC）

取得时间：2026-12-24。所有文件均按固定 commit 浅克隆后原样复制，未改写、未编译、未运行；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

各上游均为非 MIT 许可，独立归档，不并入自写 MIT 内容。西门子 TIA Portal / WinCC 为闭源商业软件，官方手册与许可协议未随库归档，见文末说明。

## snap7（S7comm 客户端/服务端库）

- 来源 URL：https://github.com/SCADACS/snap7
- 固定提交：`f6ff90317ca5d54250f4dcd29209689a74e26d82`（`master` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：LGPL v3（见 `snap7/lgpl-3.0.txt`，源码头注释同）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 ISO-on-TCP/COTP 连接参数、TSAP 编码、S7 区域/字长常量；不连接 PLC，不发送读写请求

| 文件 | 用途 |
| --- | --- |
| `snap7/lgpl-3.0.txt` | LGPL v3 许可全文 |
| `snap7/src/core/s7_isotcp.cpp` | TPKT/COTP Connection Request、TPDU 大小协商、源/目的 TSAP（0xC1/0xC2）构造 |
| `snap7/src/core/s7_client.cpp` | S7 客户端作业队列与区域读写调用入口 |
| `snap7/src/core/s7_types.h` | S7 区域编码（PE/PA/MK/DB/CT/TM）、字长类型、PDU 类型与错误码 |

## Wireshark（S7comm 经典协议解析器，GPL-2.0-or-later）

- 来源 URL：https://github.com/wireshark/wireshark
- 固定提交：`770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（`master` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：GPL-2.0-or-later（见 `wireshark/COPYING`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录经典 S7comm（协议 ID 0x32）ROSCTR、功能码、区域与字段名；S7comm-plus 不在该解析器范围内

| 文件 | 用途 |
| --- | --- |
| `wireshark/COPYING` | GPL 许可全文 |
| `wireshark/epan/dissectors/packet-s7comm.c` | S7comm 协议 ID、ROSCTR 类型、错误类/码、Userdata 功能（下载/上传/PI 服务/PLC Stop）与存储区常量 |
| `wireshark/epan/dissectors/packet-s7comm.h` | S7comm 解析接口与字段声明 |

## S7CommPlusDriver（S7comm-plus 客户端实现）

- 来源 URL：https://github.com/thomas-v2/S7CommPlusDriver
- 固定提交：`dbd61e447c7aaf4486cf1f1fe0201212a6bd93c8`（`master` 浅克隆，无 tag；提交日期 2026-03-24）；取得时间 2026-12-24
- 许可：LGPL v3（见 `S7CommPlusDriver/LICENSE`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 S7comm-plus 帧头 0x72、协议版本、功能码、TLS 握手顺序与初始化请求结构；不连接 S7-1500，不尝试口令认证

| 文件 | 用途 |
| --- | --- |
| `S7CommPlusDriver/LICENSE` | LGPL v3 许可全文 |
| `S7CommPlusDriver/src/S7CommPlusDriver/Core/InitSslRequest.cs` | InitSsl 请求：功能码 0x05b3、TransportFlags 0x30、SessionId/SequenceNumber 字段与序列化 |
| `S7CommPlusDriver/src/S7CommPlusDriver/Core/ProtocolVersion.cs` | 协议版本 V1/V2/V3 与 SystemEvent 0xfe |
| `S7CommPlusDriver/src/S7CommPlusDriver/Core/Functioncode.cs` | Explore/Read/Write/MultiVariables/InitSsl 等功能码常量 |
| `S7CommPlusDriver/src/S7CommPlusDriver/Core/Opcode.cs` | 请求 0x31、响应 0x32、通知 0x33、Response2 0x02 |
| `S7CommPlusDriver/src/S7CommPlusDriver/Core/S7p.cs` | 大端字节/16/32/64 位字段编解码辅助类 |
| `S7CommPlusDriver/src/S7CommPlusDriver/S7CommPlusConnection.cs` | 连接步骤（InitSSL → 激活 TLS → 会话创建 → 口令认证）、TPKT/ISO/TLS/S7comm-plus 帧封装与 0x72 头 |

## cpppo（EtherNet/IP CIP 会话与 Identity Object 开源实现）

- 来源 URL：https://github.com/pjkundert/cpppo
- 固定提交：`88b20c22c9fed40cc19ef8e8d88534906348f06a`（`master` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：GPL-3.0-or-later OR LicenseRef-Cpppo-Commercial（见 `cpppo/LICENSE`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 CIP 封装命令码、RegisterSession 流程与 Identity Object 字段表；不连接罗克韦尔控制器，不发送写服务；对应正文 [Studio5000与FactoryTalk.md](../Studio5000与FactoryTalk.md)

| 文件 | 用途 |
| --- | --- |
| `cpppo/LICENSE` | 双许可声明（GPL-3.0-or-later / 商业许可） |
| `cpppo/server/enip/parser.py` | ENIP 封装命令表（0x0063/0x0065/0x0066/0x006f/0x0070）、CPF `identity_object` 字段表 |
| `cpppo/server/enip/client.py` | `connector` 注册会话、`list_identity()` 与 `await_response()` 流程 |
| `cpppo/server/enip/list_identity_simple.py` | UDP 广播 ListIdentity 示例入口 |
| `cpppo/server/enip/ab.py` | AB PowerFlex 750 系列 CIP 参数映射示例（类/实例/属性路径写法） |
| `cpppo/server/enip/get_attribute.py` | `proxy_simple` 与 Identity 对象属性查询封装 |

## znpa-umas（Schneider UMAS 的 Zeek 日志解析器）

- 来源 URL：https://github.com/Security-Cluster-TU-Eindhoven/znpa-umas
- 固定提交：`0fa690e2786223ef7da2c10772ee30f184fd77cc`（`main` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：BSD 3-Clause（见 `znpa-umas/LICENSE.txt`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 Modbus/TCP 功能码 90（UMAS）的函数码表、会话键与日志字段；不含工程站口令或下载载荷；对应正文 [Schneider与MELSEC.md](../Schneider与MELSEC.md)

| 文件 | 用途 |
| --- | --- |
| `znpa-umas/LICENSE.txt` | BSD 3-Clause 许可全文 |
| `znpa-umas/README.md` | `modbus_umas.log` 字段表、UMAS 函数码表与限制说明 |
| `znpa-umas/scripts/consts.zeek` | `umas_func_codes` 常量表（0x01–0xFD） |
| `znpa-umas/scripts/main.zeek` | `Umas_Record` 字段定义与 MBAP 分帧、`tcp_contents` 处理逻辑 |
| `znpa-umas/tests/baseline/analyzer.modbus_umas/modbus_umas.log` | 脱敏示例日志基线，含 `umas_func` 与 `session_key` 实际取值形态 |

## go-mcprotocol（MELSEC MC 协议 3E 帧客户端）

- 来源 URL：https://github.com/future-architect/go-mcprotocol
- 固定提交：`abfb4ef2fb9bf81127e72565d8b3e0acbd4d6b4d`（`master` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：Apache 2.0（见 `go-mcprotocol/LICENSE`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 3E 帧子头、站号默认值、软元件编码与读/写/回送测试命令码；不连接三菱 PLC，不执行写请求；对应正文 [Schneider与MELSEC.md](../Schneider与MELSEC.md)

| 文件 | 用途 |
| --- | --- |
| `go-mcprotocol/LICENSE` | Apache 2.0 许可全文 |
| `go-mcprotocol/README.md` | 库用途与命令示例 |
| `go-mcprotocol/mcp/station.go` | `SUB_HEADER`、`READ_COMMAND`、`WRITE_COMMAND`、`HEALTH_CHECK_COMMAND`、`deviceCodes` 与本地站默认值 |
| `go-mcprotocol/mcp/client.go` | `New3EClient`、`HealthCheck()`、`Read()`/`BitRead()`/`Write()` 帧构造与响应长度检查 |
| `go-mcprotocol/mcp/code.go` | ASCII / Binary 编码差异说明 |
| `go-mcprotocol/mcp/response_parser.go` | 响应载荷解析 |

## 未取得的上游原文

- 西门子 TIA Portal 项目文件（`.ap*`/`.zap*`）与 WinCC 审计配置/日志字段：闭源商业软件与受限官方手册，无公开可再分发源码；本次未抓取、未复制官方文档 PDF，相关字段在正文中标为“写卡时核对/文档核对”，不伪造条款号或文件内容。
- Rockwell Studio 5000 / Logix 5000 项目文件（`.ACD`）、FactoryTalk Directory 与 FactoryTalk Audit 事件 ID/ACL 明细：闭源商业软件与受限官方手册，无公开可再分发源码或授权文本；本次未抓取、未复制，正文中仅写可核对的机制边界，具体事件 ID、注册表路径与权限项标为“写卡时核对”。
- Schneider EcoStruxure Control Expert（原 Unity Pro）与 Mitsubishi GX Works 工程文件格式、默认口令与工程站配置界面：闭源商业软件与受限官方手册，本页仅以开源协议实现与日志字段交叉核对，厂商默认配置条款标为“写卡时核对”。
