# PROFIBUS DP 与 Modbus RTU 串行链路机制及网关边界（R-DEEP-021）

范围：PROFIBUS DP 的 RS-485 FDL 帧、站地址/SAP、GSD 设备描述与主站启动报文；Modbus RTU 的帧结构、CRC16、功能码 0x01–0x06/0x0F/0x10、广播行为与串口/网关边界。Modbus/TCP 的设备识别命令卡见 [Modbus.md](../工控协议命令卡/Modbus.md)，通用工控检测与安全边界见 [OT检测](../工控协议命令卡/OT检测.md)、[安全边界](../工控协议命令卡/安全边界.md)。

安全边界：RS-485 串行总线无内建认证，总线上的任意站可监听与注入；仅在授权隔离实验台或总线仿真器上抓包/只读核对，不向生产总线发送 PROFIBUS 令牌、DP 报文或 Modbus 写功能码；不扫描、不猜解网关管理口令。

## 机制与材料拆解

### 1. PROFIBUS DP 的 FDL 帧（RS-485）

- [pyprofibus/pyprofibus/fdl.py](上游原文/pyprofibus/pyprofibus/fdl.py) 第 146–150 行定义起始定界符：`SD1 = 0x10`（无 DU）、`SD2 = 0x68`（可变长度 DU）、`SD3 = 0xA2`（固定 8 字节 DU）、`SD4 = 0xDC`（令牌电报）、`SC = 0xE5`（短 ACK）；第 156–159 行 `ADDRESS_MASK = 0x7F`、`ADDRESS_EXT = 0x80`（DAE/SAE 存在）、`ADDRESS_MCAST = 127`（多播/广播地址），即站地址取低 7 位，127 用于广播/多播。
- Frame Control 位（第 167–206 行）：`FC_REQ 0x40`（请求）、`FC_REQFUNC_MASK 0x0F`；请求功能含 `FC_TIME_EV 0x00`、`SDA_LO 0x03`、`SDN_LO 0x04`、`SDA_HI 0x05`、`SDN_HI 0x06`、`DDB 0x07`、`FDL_STAT 0x09`、`TE 0x0A`、`CE 0x0B`、`SRD_LO 0x0C`、`SRD_HI 0x0D`、`IDENT 0x0E`、`LSAP 0x0F`；`FC_FCV 0x10`、`FC_FCB 0x20` 为帧计数位有效/帧计数位；响应功能 `FC_OK 0x00`、`FC_UE 0x01`、`FC_RR 0x02`、`FC_RS 0x03`、`FC_DL 0x08`、`FC_NR 0x09`、`FC_DH 0x0A`、`FC_RDL 0x0C`、`FC_RDH 0x0D`；站类型掩码 `FC_STYPE_MASK 0x30`（从站 0x00、主站未就绪 0x10、主站就绪 0x20、主站在令牌环 0x30）。
- 长度与校验：`delim2size` 表（第 209–214 行）给出 `SD1:6`、`SD3:14`、`SD4:3`、`SC:1`；`getSizeFromRaw()`（第 227 行起）对 `SD2` 要求重复长度字节一致、`le` 取值 3–249，总长度为 `le + 6`，否则返回 -1。`fromRawData()`（第 345 行）解析时检查重复长度、重复 SD、结束定界符 `ED`，并以 `FdlTelegram.calcFCS()` 对地址/控制/DU 校验 FCS；FCS/定界符任一不符均抛错。
- DP 层 SAP 与电报映射：[pyprofibus/pyprofibus/dp.py](上游原文/pyprofibus/pyprofibus/dp.py) 第 69–86 行定义 `SSAP_MS2 50`、`SSAP_MS1 51`、`SSAP_MM 54`、`SSAP_MS0 62`，以及 `DSAP_RESOURCE_MAN 49`、`DSAP_ALARM 50`、`DSAP_SERVER 51`、`DSAP_EXT_USER_PRM 53`、`DSAP_SET_SLAVE_ADR 55`、`DSAP_RD_INP 56`、`DSAP_RD_OUTP 57`、`DSAP_GLOBAL_CONTROL 58`、`DSAP_GET_CFG 59`、`DSAP_SLAVE_DIAG 60`、`DSAP_SET_PRM 61`、`DSAP_CHK_CFG 62`。`DpTelegram.toFdlTelegram()`（第 114 行起）把 DSAP/SSAP 放入 DAE/SAE 首字节，`extractSAP()` 按 `0x40` 位为 0 取低 6 位、`extractSegmentAddr()` 在该位为 1 时取段地址（第 141–158 行）。
- 主站启动与 GSD：[pyprofibus/pyprofibus/dp_master.py](上游原文/pyprofibus/pyprofibus/dp_master.py) 中从站对象从 `slaveConf.gsd` 取 `identNumber = self.gsd.getIdentNumber()`（第 183–185 行），并准备 `DpTelegram_SetPrm_Req` 与 `DpTelegram_ChkCfg_Req`（第 194–212 行），支持 User_Prm_Data、Sync/Freeze、Group_Ident、看门狗等参数；状态常量 `STATE_WPRM = 2`（等 Prm 电报）、`STATE_WCFG = 3`（等 Cfg 电报）。[pyprofibus/pyprofibus/gsd/parser.py](上游原文/pyprofibus/pyprofibus/gsd/parser.py) 的 `GsdParser` 解析 GSD 文本（查找 GSD 段、读取字段/模块定义），GSD 中的 `Ident_Number`、模块配置与参数决定主站下发的 Set_Prm/Chk_Cfg 内容；具体 GSD 字段名与设备模块定义写卡时按设备 GSD 核对。
- 链路边界：PROFIBUS DP 使用 RS-485 两线总线与主从轮询（多主站时令牌传递），物理层依赖终端电阻、屏蔽与中继器；站地址 0–126、127 为广播/多播，实际最大站数、波特率（9.6 kbit/s 至 12 Mbit/s）与段长受中继器/电缆限制（按公开标准，现场以设计与设备手册核对）。FDL 帧本身无认证与加密，能接入总线或串口即可伪造主站/从站报文。

### 2. Modbus RTU 帧、CRC 与功能码

- 功能码与长度：[libmodbus/src/modbus.h](上游原文/libmodbus/src/modbus.h) 第 63–76 行定义 `READ_COILS 0x01`、`READ_DISCRETE_INPUTS 0x02`、`READ_HOLDING_REGISTERS 0x03`、`READ_INPUT_REGISTERS 0x04`、`WRITE_SINGLE_COIL 0x05`、`WRITE_SINGLE_REGISTER 0x06`、`READ_EXCEPTION_STATUS 0x07`、`WRITE_MULTIPLE_COILS 0x0F`、`WRITE_MULTIPLE_REGISTERS 0x10`、`REPORT_SLAVE_ID 0x11`、`MASK_WRITE_REGISTER 0x16`、`WRITE_AND_READ_REGISTERS 0x17`，以及 `MODBUS_BROADCAST_ADDRESS 0`；第 99–113 行注释说明最大 PDU 253 字节、RTU ADU = 253 + 服务器地址 1 + CRC 2 = 256 字节，库缓冲按 260 字节。
- CRC16：[libmodbus/src/modbus-rtu.c](上游原文/libmodbus/src/modbus-rtu.c) 第 119–135 行 `crc16()` 初值 `crc_hi = 0xFF`、`crc_lo = 0xFF`，以 `table_crc_hi`/`table_crc_lo` 查表更新；第 147–154 行 `_modbus_rtu_send_msg_pre()` 计算 CRC 后注释 “According to the MODBUS specs (p. 14), the low order byte of the CRC comes first in the RTU message”，先写低字节 `crc & 0x00FF` 再写高字节 `crc >> 8`。CRC 仅做差错检测，不提供认证或抗篡改。
- 广播：[libmodbus/src/modbus.c](上游原文/libmodbus/src/modbus.c) 第 870–873 行与第 1257–1261 行在 RTU 模式下对 `slave == MODBUS_BROADCAST_ADDRESS` 抑制响应（除非设置 `MODBUS_QUIRK_REPLY_TO_BROADCAST`）；也就是说主站向地址 0 发送写线圈/写寄存器时从站执行但不回包，抓包中无响应不等于报文未生效。
- 串口帧边界：RTU 以总线静默间隔分帧（通常 3.5 字符时间，具体与波特率/实现相关，libmodbus 通过超时参数处理，现场写卡时核对）；校验位、数据位、停止位与波特率必须两端一致，错误配置会表现为持续 CRC/超时错误。异常响应为功能码最高位置 1（`func | 0x80`）并带异常码，属于正常协议行为，但重复异常可能来自地址越界或未授权探测。

### 3. 网关与边界

- 典型桥接：Modbus RTU 经串口服务器/协议网关转为 Modbus/TCP 或其它工业以太网；PROFIBUS DP 经 DP/PN、DP/EtherNet-IP 耦合器或网关接入以太网。转换会改变寻址与超时：串行侧站号/单元号与 IP 侧 `unit_id`、连接端口、事务 ID 由网关映射，网关可能缓存、合并、重试或广播转发请求。
- 观测盲区：镜像以太网侧只能看到网关之后的协议视图；串行侧丢帧、令牌丢失、终端电阻/接地问题在 IP 抓包中可能只表现为网关重试或超时。需要时在授权实验台使用串行总线分析仪或隔离 RS-485 监听器，并且在网关两侧分别记录时间与站号映射。
- 风险核对：串行侧可被物理接入且无认证；网关 Web/配置面若可读可写可篡改映射与转发规则；广播写（Modbus 地址 0、PROFIBUS SAP `GLOBAL_CONTROL`/多播）可能影响多个从站；应核对网关是否允许广播转发、是否限制可写功能码与来源主站、是否关闭未用的管理口与远程维护。

### 4. 离线核对命令与串行抓包边界

服务：Modbus RTU/TCP 网关与 PROFIBUS DP 串行链路 ｜ 端口/链路：Modbus/TCP 502/tcp，RTU 为 RS-485 串口；PROFIBUS DP 为 RS-485 二层总线 ｜ 动作：离线统计 Modbus 读写功能码与来源，人工核对 RTU/PROFIBUS 帧与网关两侧映射 ｜ 工具：`tshark`（Modbus/TCP 侧）、串行/PROFIBUS 分析仪（授权实验台） ｜ 适用系统与版本：Modbus over Serial Line；PROFIBUS DP（IEC 61158/61784）；TShark 4.6.x ｜ 前提：仅授权实验台/镜像口与隔离串口测试台；不发送写报文 ｜ 占位符：`<PCAP_FILE>`、`<GW_IP>` ｜ 证据状态：静态摘录

`tshark -r <PCAP_FILE> -Y 'modbus' -T fields -e frame.number -e ip.src -e ip.dst -e modbus.func_code -e _ws.col.Info`
条件：已从网关镜像口抓到 Modbus/TCP 流量时，统计功能码与来源主机时使用。
作用：-Y 过滤 Modbus 解析器，提取功能码与 Info；只读功能码 1–4 与写功能码 5/6/15/16 可直接区分。

`tshark -r <PCAP_FILE> -Y 'modbus.func_code == 0x05 || modbus.func_code == 0x06 || modbus.func_code == 0x0f || modbus.func_code == 0x10' -T fields -e frame.number -e ip.src -e ip.dst -e modbus.func_code -e _ws.col.Info`
条件：核对网关或主站是否出现写线圈/写寄存器功能码时使用；无输出表示本次抓包仅只读。
作用：按写功能码过滤并输出源/目的与功能码，避免对生产站执行写操作来验证。

`tshark -r <PCAP_FILE> -Y 'modbus.func_code >= 0x80' -T fields -e frame.number -e ip.src -e ip.dst -e modbus.func_code -e _ws.col.Info`
条件：需要识别异常响应（功能码最高位置 1）与异常码时使用。
作用：过滤异常响应用于判断地址越界、功能不支持或权限限制；结合 Info 列读异常码。

- 串行侧说明：Wireshark 主树未提供内置 PROFIBUS DP 解析器（本次检索上游树未见对应 dissector），Modbus RTU 也无标准串口抓包入口；离线核对按 FDL 定界符/长度/FCS（见 `fdl.py`）与 Modbus RTU 功能码/长度/CRC 低字节在前（见 `modbus-rtu.c`）人工或脚本检查，写卡时再选具体分析仪。

### 5. 定界符与功能码速查

| 对象 | 取值 | 说明 |
| --- | --- | --- |
| FDL SD1 | 0x10 | 固定 6 字节，无数据单元 |
| FDL SD2 | 0x68 | 可变长度，长度字节 3–249，重复出现 |
| FDL SD3 | 0xA2 | 固定 14 字节，8 字节 DU |
| FDL SD4 / SC | 0xDC / 0xE5 | 令牌电报 / 短 ACK |
| Modbus 只读 FC | 0x01 线圈、0x02 离散输入、0x03 保持寄存器、0x04 输入寄存器 | 串行/网关均常见 |
| Modbus 写 FC | 0x05 单线圈、0x06 单寄存器、0x0F 多线圈、0x10 多寄存器 | 需重点核对来源与变更单 |
| Modbus 广播 | 地址 0 | RTU 从站执行但不响应，除 quirk 配置 |

### 6. 记录字段与证据边界

- 实验台记录：`<PCAP_FILE>`、网关两侧接口、串口参数（波特率/校验/停止位）、串行监听点与时间同步方式；不写生产站号与点位真实值。
- 离线核对记录：Modbus 源/目的、功能码、异常码、广播写数量；PROFIBUS 源/目的站地址、FC/FCB/FCV、DSAP/SSAP、FCS 错误计数与令牌轮转。
- 证据边界：本页未驱动串口、未连接 PROFIBUS 总线、未对网关发包；GSD 与串行时序标准细节以设备 GSD、网关手册与公开标准核对。

## 检测观测与核对清单

- 网络信号：Modbus 写功能码 0x05/0x06/0x0F/0x10 出现在非检修时段或来自非主站；地址 0 广播写；短时间大量异常响应（`func_code >= 0x80`）或地址递增探测；PROFIBUS 出现未授权主站/重复 `Set_Prm`/`Chk_Cfg`/`Global_Control`/`Set_Slave_Address`、令牌丢失/重复、CRC/FCS 错误激增、站号冲突；网关两侧站号/单元号映射突变、网关配置被修改。
- 日志/事件字段：网关 syslog/管理日志（源 IP、目的 IP/端口、unit_id/站号、功能码、寄存器地址与值、异常码）；串行分析仪的源/目的站地址、FC/FCB/FCV、DSAP/SSAP、FCS 错误计数、令牌轮转时间；交换机端口镜像与错误统计。
- 基线核对：记录正常主站 IP/MAC 与串口主站地址；对照工艺点表确认允许的读/写功能码与地址范围；核对网关 unit_id 与串口站号映射、超时与重试参数；确认广播转发与写功能码是否被网关策略限制。
- 误报边界：检修窗口内的组态/参数下载（PROFIBUS Set_Prm/Chk_Cfg、Modbus 写寄存器）；现场仪表校准与主站切换；电缆噪声导致的 CRC/FCS 重试；网关重启后的站号重新发现与短时超时；冗余主站接管。
- ATT&CK ID：写卡时核对（OT 检测入口见 [OT检测](../工控协议命令卡/OT检测.md)）。

## 相关

- [工业以太网与现场总线 README](README.md)、[Modbus.md](../工控协议命令卡/Modbus.md)、[EtherCAT帧与邮箱.md](EtherCAT帧与邮箱.md)、[PROFINET机制与识别.md](PROFINET机制与识别.md)。
- [OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)、[测绘与分区.md](../工控协议命令卡/测绘与分区.md)。

## 来源与许可

- 来源：pyprofibus（https://github.com/mbuesch/pyprofibus），固定提交 `7b6fa3cea6edb162f5cc56c8afe6eae6e0ccda32`，许可 GPL v2（[上游原文/pyprofibus/COPYING](上游原文/pyprofibus/COPYING)）。
- 来源：libmodbus（https://github.com/stephane/libmodbus），固定 tag `v3.2.0` / 提交 `a9b025d12289855490b10d77461c99e001abfc0f`，许可 LGPL-2.1-or-later（[上游原文/libmodbus/COPYING.LESSER](上游原文/libmodbus/COPYING.LESSER)）。
- 取得时间：2026-12-24；非 MIT 上游独立归档，不并入自写 MIT 内容。PROFIBUS DP 物理层参数、GSD 完整字段与 Modbus 串口时序标准未随库归档，按公开标准与设备手册写卡时核对。
- 适用条件：仅用于授权实验台/隔离总线的被动观测、离线解析与网关边界核对；不发送写请求、不接入生产 RS-485 总线、不修改网关配置。
- 证据状态：静态摘录。
