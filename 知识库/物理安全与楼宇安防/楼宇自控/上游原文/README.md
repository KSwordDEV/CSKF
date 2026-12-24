# 楼宇自控上游原文说明

本目录归档 [机制与源码拆解-KNX.md](../机制与源码拆解-KNX.md)、[机制与源码拆解-LonWorks与DALI.md](../机制与源码拆解-LonWorks与DALI.md)、[机制与源码拆解-BACnet.md](../机制与源码拆解-BACnet.md) 与只读命令卡所依据的开源上游原文，逐字节未改动；取得时间 2026-12-24，逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源、固定提交与许可

| 目录 | 来源与 URL | 固定提交/标签 | 许可 | 适用条件 |
| --- | --- | --- | --- | --- |
| `wireshark/` | `wireshark/wireshark`，<https://github.com/wireshark/wireshark> | `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c` | GPL-2.0-or-later（`wireshark/COPYING`） | 独立归档，不并入自写 MIT 内容；仅作 KNXnet/IP 与 BACnet/Modbus 解析器行为核对 |
| `calimero-core/` | `calimero-project/calimero-core`，<https://github.com/calimero-project/calimero-core> | `56f73fd78bd1aa30bd52dab5cc4705cce57f5d66` | GPL-2.0 with Classpath Exception（`calimero-core/LICENSE.txt`） | 独立归档，不并入自写 MIT 内容；仅作 KNX IP Secure 会话/密钥派生静态摘录 |
| `hashcat/` | `hashcat/hashcat`，<https://github.com/hashcat/hashcat> | `8d168facaf89fee10992e32f561de8943aedee2b` | MIT（`hashcat/docs/license.txt`） | 独立归档，不并入自写 MIT 内容；仅作 25900 模式哈希格式与内核核对 |
| `bacnet-stack/` | `bacnet-stack/bacnet-stack`，<https://github.com/bacnet-stack/bacnet-stack> | 标签 `bacnet-stack-1.8.0`，提交 `2b3179bee7699482a88a0638dd4bf514213d5acc` | GPL-2.0-or-later WITH GCC-exception-2.0（`bacnet-stack/README.md` L55-L73，部分文件 MIT） | 独立归档，不并入自写 MIT 内容；仅作 BACnet BVLC/NPDU/APDU、COV 与 WriteProperty 静态摘录 |
| `daliserver/` | `onitake/daliserver`，<https://github.com/onitake/daliserver> | `6dce5c28e3480a7dd5f7594e5a3b4042ceaac937` | BSD-2-Clause（`daliserver/LICENSE`；`m4/` 另有许可未复制） | 独立归档，不并入自写 MIT 内容；仅作 DALI 地址/命令编码与本机协议核对 |
| `zencontrol-python/` | `sjwright/zencontrol-python`，<https://github.com/sjwright/zencontrol-python> | `3eae37d88da92fc7e6a3631055ad8405e478112f` | MIT（`zencontrol-python/LICENSE`） | 独立归档，不并入自写 MIT 内容；仅作 TPI 地址模型/命令码静态摘录 |
| `lon2mqtt/` | `AndresL71/lon2mqtt`，<https://github.com/AndresL71/lon2mqtt> | `dfef93b2d6172cd8048cfd175de3fe0d816970b2` | MIT（`lon2mqtt/LICENSE`） | 独立归档，不并入自写 MIT 内容；仅作 UMIP/LonTalk PDU 与仿真器静态摘录 |

> 规范正文未取得：ISO/IEC 22510:2019（KNXnet/IP）、ISO/IEC 14908-1（LonTalk）、IEC 62386 系列（DALI/DALI-2）、ASHRAE 135 / ISO 16484-5（BACnet）与 LonMark SNVT 主表均为收费/需授权文本，本目录未抓取、未伪造，机制说明以固定提交源码与项目文档为据，条款号写卡时核对。

## 文件说明

- `wireshark/epan/dissectors/packet-knxip.c`：3671 端口、6 字节 KNXnet/IP 头、服务码表（Core/Tunneling/Routing/Security）与字段。
- `wireshark/epan/dissectors/packet-knxip_decrypt.c`：KNX IP Secure Secure Wrapper 的 AES-128-CTR 解密与 CBC-MAC 校验、keyring 结构。
- `wireshark/epan/dissectors/packet-bvlc.c`：BVLC 端口 `0xBAC0`、功能码表、BVLC-SC 消息类型/控制位/头部选项与显示字段。
- `wireshark/epan/dissectors/packet-bacnet.c`：NPDU 控制字节、DNET/SNET 等字段。
- `wireshark/epan/dissectors/packet-bacapp.c`：确认/非确认服务 choice 表、对象类型与属性号表。
- `wireshark/epan/dissectors/packet-mbtcp.c`：Modbus/TCP MBAP 解析（用于网关对照）。
- `calimero-core/src/io/calimero/knxnetip/SecureConnection.java`：Secure Wrapper 布局、AES-CTR/CBC-MAC、PBKDF2 口令/设备认证码派生。
- `calimero-core/src/io/calimero/knxnetip/SecureSessionUdp.java`：Session Request/Response/Authenticate 会话握手与认证 MAC 比较。
- `calimero-core/src/io/calimero/secure/Keyring.java`：ETS keyring 解析、口令派生与条目解密。
- `calimero-core/src/io/calimero/secure/Security.java`：安全扩展/密钥类型辅助定义。
- `hashcat/src/modules/module_25900.c`、`hashcat/OpenCL/m25900-pure.cl`：`KNX IP Secure - Device Authentication Code` 哈希行解析与 PBKDF2/CBC-MAC 内核。
- `bacnet-stack/src/bacnet/datalink/bvlc.h`：BVLL `0x81`、功能码 0–12、结果码与 BACnet/IP 地址结构。
- `bacnet-stack/src/bacnet/npdu.c`：NPDU 版本/控制字节/DNET/SNET/优先级编码。
- `bacnet-stack/src/bacnet/whois.c`：Who-Is 非确认服务 APDU 编码/解码与范围限定。
- `bacnet-stack/src/bacnet/cov.c`：COV 订阅结构编码/解码。
- `bacnet-stack/src/bacnet/basic/service/h_wp.c`：WriteProperty 处理器的 ACK/Abort/Reject/Error 分支。
- `bacnet-stack/src/bacnet/datalink/bsc/bvlc-sc.h`：BACnet/SC 消息类型、VMAC/UUID/NPDU 上限、控制位与头部选项。
- `daliserver/README`：USB DALI 适配器、本机 TCP 协议（127.0.0.1:55825、4 字节帧、状态码、eDALI 暂不支持）。
- `daliserver/lib/frame.h`、`lib/frame.c`：`struct DaliFrame` 与帧分配。
- `daliserver/src/daliserver.c`：默认端口/地址、`NetStatus` 状态码与本机请求处理。
- `daliserver/perl/usbdali.pm`：DALI 地址字节（短/组/广播/DAPC）、命令码与特殊帧编码。
- `zencontrol-python/zencontrol/api/models.py`：`ZenAddress` 范围校验与 ECG/ECD/GROUP/BROADCAST 编码。
- `zencontrol-python/zencontrol/api/types.py`：`ZenAddressType`/`ZenInstanceType` 等枚举。
- `zencontrol-python/zencontrol/api/commands.py`：TPI 命令码（只读查询与调光/场景命令）。
- `zencontrol-python/zencontrol/io/command.py`：ZenRequest/ZenResponse 帧格式与 XOR 校验。
- `lon2mqtt/lon2mqtt.py`：UMIP 帧编码/解码、LonTalk LPDU 解析、NV 选择子与 NV Fetch/Query NV Config。
- `lon2mqtt/lonutil.py`：网络管理/诊断消息码表、节点状态、错误日志、SNVT 索引列表。
- `lon2mqtt/lonsim.py`：模拟 U61 接口与虚拟节点（仅模拟行为，不含 CSMA/冲突/时序）。

## 排除范围与校验

未复制二进制、固件、文档图片、测试数据集、构建产物与厂商点表；单文件均小于 5 MB。`wireshark`、`calimero-core`、`bacnet-stack` 为 GPL 系许可并保留许可文本，独立归档，不并入自写 MIT 内容。

复验方式：在本目录运行 `Get-FileHash -Algorithm SHA256` 逐文件比对 [SHA256SUMS.txt](SHA256SUMS.txt)，或在克隆目录执行 `git -C <克隆目录> rev-parse HEAD` 核对提交号。
