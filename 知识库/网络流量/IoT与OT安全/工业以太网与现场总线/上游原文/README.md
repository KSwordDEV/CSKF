# 上游原文清单（工业以太网与现场总线：PROFINET / EtherCAT / PROFIBUS / Modbus RTU / HART 与工业无线）

取得时间：2026-12-24。所有文件均按固定 commit（或 tag）浅克隆后原样复制，未改写、未编译、未运行；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

各上游均为非 MIT 许可，独立归档，不并入自写 MIT 内容；分布与商用须遵守各自许可，库内仅作机制核对与检测字段核对。

## p-net（PROFINET 设备协议栈）

- 来源 URL：https://github.com/rtlabs-com/p-net
- 固定 tag / 提交：`public/v2.0.0` / `67301c5fc7cf2fb78aaf73ebd95ec2a89a3e7766`（`git clone --depth 1`）
- 许可：GPL v3 / 商业双许可（见 `p-net/LICENSE.md`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 DCP 服务、块选项、RT 帧偏移与设备身份配置；不编译、不上传到设备，现场行为以设备 GSDML 与实测为准

| 文件（相对本目录） | 用途 |
| --- | --- |
| `p-net/LICENSE.md` | 双许可说明（GPL v3 与商业许可） |
| `p-net/src/common/pf_dcp.c` | DCP GET/SET/IDENTIFY/HELLO 服务码、帧 ID、报文头与 Identify 延迟说明 |
| `p-net/src/common/pf_dcp.h` | DCP option/sub-option 枚举（IP、设备属性、DHCP、控制块） |
| `p-net/src/common/pf_ppm.c` | RT 周期发送帧布局：VLAN 标签、FrameID、数据长度、周期计数器、数据/传输状态偏移 |
| `p-net/src/device/pf_cmina.c` | 默认配置与 ResetToFactory 流程、站点名/设备 ID 来源 |
| `p-net/src/device/pf_cmdev.c` | 模块/子模块配置与 GSDML 限制注释（“Not supported in GSDML/Application”） |
| `p-net/include/pnet_api.h` | 站点名最大长度（241）、设备身份字段、DCP 复位错误码 |

## Wireshark（PROFINET 解析器，GPL-2.0-or-later）

- 来源 URL：https://github.com/wireshark/wireshark
- 固定提交：`770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（`master` 浅克隆，未附 tag）；取得时间 2026-12-24
- 许可：GPL-2.0-or-later（见 `wireshark-profinet/COPYING`）；独立归档，不并入自写 MIT 内容
- 说明：同一 Wireshark 上游按主题分目录保存，避免单个 `<项目名>/` 目录内文件过多；本目录仅含 PROFINET 解析相关文件

| 文件 | 用途 |
| --- | --- |
| `wireshark-profinet/COPYING` | GPL-2.0-or-later 许可全文 |
| `wireshark-profinet/plugins/epan/profinet/packet-pn-dcp.c` | DCP 字段、block/qualifier 与 option/sub-option 解析 |
| `wireshark-profinet/plugins/epan/profinet/packet-pn-rt.c` | RT/DFP 帧、FrameID 范围、周期计数器与数据状态字段 |
| `wireshark-profinet/plugins/epan/profinet/packet-pn.h` | DCP FrameID 常量（0xfefc–0xfeff）与解析接口声明 |

## SOEM（EtherCAT 主站协议栈）

- 来源 URL：https://github.com/OpenEtherCATsociety/SOEM
- 固定 tag / 提交：`v2.0.1` / `49fc34923b973c17700592319159af22157350c9`（`git clone --depth 1`）
- 许可：GPL v3 / 商业双许可（见 `SOEM/LICENSE.md`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 EtherCAT 帧头、ESC 寄存器地址、Sync Manager 邮箱与 CoE/FoE 邮箱结构；不连接真实总线，不写 ESC/EEPROM

| 文件 | 用途 |
| --- | --- |
| `SOEM/LICENSE.md` | 双许可说明 |
| `SOEM/include/soem/ec_type.h` | 以太网头与 EtherCAT 数据报头、命令类型、ESC 寄存器枚举、邮箱类型、EtherType 0x88A4 |
| `SOEM/include/soem/ec_main.h` | 标准 EtherCAT 邮箱头 `ec_mbxheadert` 与最小邮箱尺寸宏 |
| `SOEM/src/ec_coe.c` | CoE SDO/紧急报文结构、mbxtype 与 SDO 服务编码 |
| `SOEM/src/ec_foe.c` | FoE 邮箱结构、文件名/数据区与最小 FoE 长度 |
| `SOEM/src/ec_main.c` | 周期过程数据 `ecx_send_processdata` / `ecx_receive_processdata` 与工作计数器（WKC）判读 |

## Wireshark（EtherCAT 解析器，GPL-2.0-or-later）

- 来源 URL：https://github.com/wireshark/wireshark
- 固定提交：`770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`；取得时间 2026-12-24
- 许可：GPL-2.0-or-later（见 `wireshark-ethercat/COPYING`）；独立归档，不并入自写 MIT 内容

| 文件 | 用途 |
| --- | --- |
| `wireshark-ethercat/COPYING` | GPL 许可全文 |
| `wireshark-ethercat/plugins/epan/ethercat/packet-ethercat-frame.c` | EtherCAT 帧头与 `ecatf.type` 子协议分发表 |
| `wireshark-ethercat/plugins/epan/ethercat/packet-ethercat-datagram.c` | 数据报头字段（命令、索引、ADP/ADO、长度、WKC、DC 位） |
| `wireshark-ethercat/plugins/epan/ethercat/packet-ecatmb.c` | 邮箱类型与 CoE/FoE/SoE/EoE/VoE 字段解析 |

## pyprofibus（PROFIBUS DP/FDL 实现）

- 来源 URL：https://github.com/mbuesch/pyprofibus
- 固定提交：`7b6fa3cea6edb162f5cc56c8afe6eae6e0ccda32`（`master` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：GPL v2（见 `pyprofibus/COPYING`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 FDL 帧定界符/长度/FCS 校验、DP SAP 编号与 GSD 解析流程；不驱动串口，不向 PROFIBUS 现场总线发送报文

| 文件 | 用途 |
| --- | --- |
| `pyprofibus/COPYING` | GPL v2 许可全文 |
| `pyprofibus/pyprofibus/fdl.py` | SD1/SD2/SD3/SD4/SC 定界符、FC 位定义、长度表与 FDL 报文解析 |
| `pyprofibus/pyprofibus/dp.py` | DP 电报类、DSAP/SSAP 编号、FDL 电报与 DP 电报转换 |
| `pyprofibus/pyprofibus/dp_master.py` | 主站启动状态机、GSD 识别号、Set_Prm/Chk_Cfg 报文组装 |
| `pyprofibus/pyprofibus/gsd/parser.py` | GSD 文件解析入口与字段/模块导出 |

## libmodbus（Modbus RTU/TCP 库）

- 来源 URL：https://github.com/stephane/libmodbus
- 固定 tag / 提交：`v3.2.0` / `a9b025d12289855490b10d77461c99e001abfc0f`（`git clone --depth 1`）
- 许可：LGPL-2.1-or-later（见 `libmodbus/COPYING.LESSER`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 Modbus RTU CRC 计算、功能码定义、帧长上限与广播抑制逻辑；不连接串口/网关

| 文件 | 用途 |
| --- | --- |
| `libmodbus/COPYING.LESSER` | LGPL-2.1 许可全文 |
| `libmodbus/src/modbus-rtu.c` | CRC16 查表实现、低字节在前写入、RTU 收发与超时判断 |
| `libmodbus/src/modbus.h` | 功能码 0x01–0x06/0x0F/0x10 等常量、广播地址 0、最大 PDU/ADU 长度 |
| `libmodbus/src/modbus.c` | 广播地址 0 不期待响应、请求/响应校验与异常码处理 |

## Wireshark（HART-IP 与 IEEE 802.15.4 解析器，GPL-2.0-or-later）

- 来源 URL：https://github.com/wireshark/wireshark
- 固定提交：`770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`；取得时间 2026-12-24
- 许可：GPL-2.0-or-later（见 `wireshark-hartip/COPYING`）；独立归档，不并入自写 MIT 内容

| 文件 | 用途 |
| --- | --- |
| `wireshark-hartip/COPYING` | GPL 许可全文 |
| `wireshark-hartip/epan/dissectors/packet-hartip.c` | HART-IP 头字段、消息 ID/类型、Pass Through 的 HART 帧字段与命令响应解析 |
| `wireshark-hartip/epan/dissectors/packet-ieee802154.c` | IEEE 802.15.4 MAC 帧字段（WirelessHART/ISA100.11a 无线承载） |

## WirelessHart-Gateway（WirelessHART/ISA100 网关基础代码）

- 来源 URL：https://github.com/ddidiy/WirelessHart-Gateway
- 固定提交：`892c7b836095a41388571c31c6779e51f0aa26a2`（`master` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：GPL v3（见 `WirelessHart-Gateway/LICENSE.md`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 16 字节密钥结构、会话密钥操作与 TDMA 超帧/时隙/信道字段；不编译、不部署网关、不操作现场仪表

| 文件 | 用途 |
| --- | --- |
| `WirelessHart-Gateway/LICENSE.md` | GPL v3 许可全文 |
| `WirelessHart-Gateway/NetworkEngine/src/Model/SecurityKey.h` | `SecurityKey` 固定 16 字节（AES-128 密钥长度）与 KeyID 类型 |
| `WirelessHart-Gateway/NetworkEngine/src/Model/Operations/Join/WriteSessionOperation.cpp` | 写会话操作：peerNonceCounter、peerNickname、UniqueID、key、SessionKeyCode |
| `WirelessHart-Gateway/NetworkEngine/src/Model/Operations/Join/WriteSessionOperation.h` | 会话密钥操作类字段声明 |
| `WirelessHart-Gateway/NetworkEngine/src/Model/Operations/Tdma/LinkAddedOperation.cpp` | 链路操作：superframeId、timeslotIndex、channel、shared、linkType 与响应码 |
| `WirelessHart-Gateway/NetworkEngine/src/Model/Tdma/TdmaTypes.h` | 发布周期 250 ms–64 s、超帧 ID、超帧时隙数（250 ms 对应 25 时隙）与链路类型 |

## ISA100.11a-Gateway（ISA100.11a 网关基础代码）

- 来源 URL：https://github.com/engalex/ISA100.11a-Gateway
- 固定提交：`b7cec42bffb4b0e9177323ebd10615bcdb7c6db5`（`master` 浅克隆，无 tag）；取得时间 2026-12-24
- 许可：GPL v3（见 `ISA100.11a-Gateway/LICENSE.md`）；独立归档，不并入自写 MIT 内容
- 适用条件：仅静态摘录 CCM（RFC 3610）实现、Join Key 长度、KeyID 字段与骨干网 IPv6/UDP 配置；不编译、不部署，现场安全策略以 ISA100.11a 标准与设备配置为准

| 文件 | 用途 |
| --- | --- |
| `ISA100.11a-Gateway/LICENSE.md` | GPL v3 许可全文 |
| `ISA100.11a-Gateway/AccessNode/IsaGw/ISA100/Ccm.h` | `Ccm` 类：AuthEncrypt/CheckAuthDecrypt、认证字段 4–16 字节、16 字节 AES 块 |
| `ISA100.11a-Gateway/AccessNode/IsaGw/ISA100/Ccm.cpp` | RFC 3610 CCM 标志位、Nonce/L 字段与 AES 常量说明 |
| `ISA100.11a-Gateway/AccessNode/IsaGw/BackBone/BackBoneCfg.h` | `m_u8AppJoinKey[16]` 等 16 字节密钥与安全管理者地址字段 |
| `ISA100.11a-Gateway/AccessNode/IsaGw/BackBone/BbrTypes.h` | 骨干路由器配置结构中的 `m_aAppJoinKey[16]` |
| `ISA100.11a-Gateway/AccessNode/IsaGw/BackBone/LowPANTunnel.cpp` | 6LoWPAN/骨干隧道、KeyID 字段解析与 SLME 密钥管理调用 |
