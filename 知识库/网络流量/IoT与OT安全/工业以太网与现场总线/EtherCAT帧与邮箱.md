# EtherCAT 帧结构、ESC 寄存器与 CoE/FoE 邮箱（R-DEEP-020）

范围：EtherCAT 帧与数据报结构、ESC 寄存器只读地址、Sync Manager 邮箱、CoE/FoE 邮箱格式与周期过程数据（PDO/逻辑读写）行为，面向离线抓包解析与授权实验台的只读寄存器核对。通用工控测绘与检测见 [测绘与分区](../工控协议命令卡/测绘与分区.md)、[OT检测](../工控协议命令卡/OT检测.md)、[安全边界](../工控协议命令卡/安全边界.md)；PROFINET 对照见 [PROFINET机制与识别.md](PROFINET机制与识别.md)。

安全边界：EtherCAT 主站对总线的扫描和状态切换会改变从站状态机与输出；仅在授权隔离实验台操作，生产环境优先使用镜像口离线抓包；不写 EEPROM、不改 FMMU/SM、不向真实从站发 FoE 写文件或 CoE 写 SDO。

## 机制与材料拆解

### 1. EtherCAT 帧与数据报（EtherType 0x88A4）

- [SOEM/include/soem/ec_type.h](上游原文/SOEM/include/soem/ec_type.h) 定义 `ETH_P_ECAT 0x88A4`（文件末尾第 458 行附近）；`ec_etherheadert` 为 6 字节目的 MAC、6 字节源 MAC 与 2 字节 `etype`（第 66–74 行）；`ec_comt` 数据报头依次为 `elength`（2）、`command`（1）、`index`（1）、`ADP`（2）、`ADO`（2）、`dlength`（2）、`irpt`（2）（第 82–98 行），`EC_HEADERSIZE` 为数据报头长，`EC_WKCSIZE` 为 2 字节工作计数器，`EC_DATAGRAMFOLLOWS (1 << 15)` 标志后续数据报（第 102–109 行）。
- 最大帧与缓冲：`EC_MAXECATFRAME 1518`，`EC_MAXLRWDATA (EC_MAXECATFRAME - 14 - 2 - 10 - 2 - 4)` 计算 MTU 扣除以太网头、长度、数据报头、WKC 与 FCS（第 50–60 行）。
- 命令类型（第 196–230 行 `ec_cmdtype`）：`EC_CMD_NOP 0x00`、APRD/APWR/APRW（自动增量地址读/写/读写）、FPRD/FPWR/FPRW（配置地址读/写/读写）、BRD/BWR/BRW（广播）、LRD/LWR/LRW（逻辑内存读写）、ARMW/FRMW（读多写）。主站配置阶段常见广播/自动增量读取，正常运行期以逻辑 LRW/LRD/LWR 为主。
- 从站状态机（第 130–146 行）：`EC_STATE_INIT 0x01`、`PRE_OP 0x02`、`BOOT 0x03`、`SAFE_OP 0x04`、`OPERATIONAL 0x08`、`ACK 0x10`、`ERROR 0x10`；状态变化通过 ESC 寄存器与邮箱交互完成。
- Wireshark [packet-ethercat-frame.c](上游原文/wireshark-ethercat/plugins/epan/ethercat/packet-ethercat-frame.c) 第 127–139 行注册 `ecatf` 解析器：按 `ethertype`（ETHERTYPE_ECATF）、UDP/TCP 偏好端口接入，并用 `ecatf.type` 分发表选择子协议；[packet-ethercat-datagram.c](上游原文/wireshark-ethercat/plugins/epan/ethercat/packet-ethercat-datagram.c) 注册 `ecat.cmd`、`ecat.idx`、`ecat.adp`、`ecat.ado`、`ecat.len`、`ecat.cnt`（Working Counter，第 1759–1760 行说明每个成功读写字节/位的从站递增计数）及 `ecat.dc.*`、`ecat.reg.*` 等字段。

### 2. ESC 寄存器（只读核对地址）

- [SOEM/include/soem/ec_type.h](上游原文/SOEM/include/soem/ec_type.h) 第 392–448 行寄存器枚举：`ECT_REG_TYPE 0x0000`（ESC 类型/能力）、`ECT_REG_PORTDES 0x0007`、`ECT_REG_ESCSUP 0x0008`、`ECT_REG_STADR 0x0010`（配置站地址）、`ECT_REG_ALIAS 0x0012`、`ECT_REG_DLCTL 0x0100`、`ECT_REG_DLSTAT 0x0110`（数据链路状态）、`ECT_REG_ALCTL 0x0120`、`ECT_REG_ALSTAT 0x0130`（应用层状态）、`ECT_REG_ALSTATCODE 0x0134`、`ECT_REG_RXERR 0x0300`、`ECT_REG_FRXERR 0x0308`、`ECT_REG_FMMU0 0x0600`（FMMU 每项 0x10）、`ECT_REG_SM0 0x0800`（Sync Manager 每项 0x08）、`ECT_REG_DCTIME0 0x0900` 至 `ECT_REG_DCCYCLE1 0x09A4` 的分布式时钟寄存器。
- 邮箱地址/长度来源：`ec_type.h` 第 280–285 行 EEPROM/SII 字段 `ECT_SII_BOOTRXMBX 0x0014`、`ECT_SII_BOOTTXMBX 0x0016`、`ECT_SII_RXMBXADR 0x0018`、`ECT_SII_MBXSIZE 0x0019`、`ECT_SII_TXMBXADR 0x001a`、`ECT_SII_MBXPROTO 0x001c`。SOEM 上游 `ec_config.c` 在读取 SII 后得到 `mbx_wo/mbx_l/mbx_ro/mbx_rl`，并在 mailbox 尺寸无效时禁用邮箱（`< EC_MBX_MINSIZE` 或 `> EC_MAXMBX`）；本目录未归档该文件，配置流程以上游源码为准。
- Wireshark 还注册 `ecat.reg.type`、`ecat.reg.revision`、`ecat.reg.build`、`ecat.reg.fmmucnt`、`ecat.reg.smcnt`、`ecat.reg.dpram`、`ecat.reg.ports`、`ecat.reg.features` 等字段（`packet-ethercat-datagram.c`），便于从邮箱读取 SII/寄存器内容的抓包中核对。

### 3. 邮箱头与 CoE / FoE

- 标准邮箱头：[SOEM/include/soem/ec_main.h](上游原文/SOEM/include/soem/ec_main.h) 第 437–443 行 `ec_mbxheadert` 为 `length`（2 字节）、`address`（2）、`priority`（1）、`mbxtype`（1）；第 447 行 `EC_MBX_MINSIZE (sizeof(ec_mbxheadert) + EC_MBX_MIN_COE)`。`ec_type.h` 第 288–305 行邮箱类型：`ECT_MBXT_ERR 0x00`、AOE 0x01、EOE 0x02、COE 0x03、FOE 0x04、SOE 0x05、VOE 0x0f；最小负载 `EC_MBX_MIN_COE 10`、`EC_MBX_MIN_FOE 6` 等（第 307–317 行）；`MBX_HDR_SET_CNT(cnt) ((uint8)((cnt) << 4))` 把计数写入 mbxtype 高半字节（第 513 行）。
- CoE SDO：[SOEM/src/ec_coe.c](上游原文/SOEM/src/ec_coe.c) 第 19–38 行 `ec_SDOt` 为 `MbxHeader`、`CANOpen`（2）、`Command`（1）、`Index`（2）、`SubIndex`（1）与 0x200 字节数据区；第 147–148 行构造 SDO 请求时置 `mbxtype = ECT_MBXT_COE + MBX_HDR_SET_CNT(cnt)`，`CANOpen = 0x000 + (ECT_COES_SDOREQ << 12)`。`ec_type.h` 第 334–343 行 CoE 服务枚举：`ECT_COES_EMERGENCY 0x01`、`SDOREQ 0x02`、`SDORES 0x03`、`TXPDO 0x04`、`RXPDO 0x05`、`TXPDO_RR 0x06`、`RXPDO_RR 0x07`、`SDOINFO 0x08`；PDO 分配对象标准索引为 `ECT_SDO_PDOASSIGN 0x1c10`、`ECT_SDO_RXPDOASSIGN 0x1c12`、`ECT_SDO_TXPDOASSIGN 0x1c13`、`ECT_SDO_SMCOMMTYPE 0x1c00`（第 453–460 行附近）。
- FoE：[SOEM/src/ec_foe.c](上游原文/SOEM/src/ec_foe.c) 第 19–54 行定义 `ec_FOEt`（`MbxHeader`、`Command`、`FileName`/`Data`/`ErrorText`）与最小 FoE 长度校验，`ecx_FOEread()`（第 78 行起）接收 slave、filename、password、大小与超时参数，发送 FoE 请求并轮询邮箱；FoE 可用于读写从站文件（含固件/配置），是否可写由从站与主站状态机决定，不能仅凭协议存在认定已发生写操作。
- 邮箱解析：Wireshark [packet-ecatmb.c](上游原文/wireshark-ethercat/plugins/epan/ethercat/packet-ecatmb.c) 注册 `ecat_mailbox.type`、`ecat_mailbox.length`、`ecat_mailbox.address`、`ecat_mailbox.priority`、`ecat_mailbox.counter`，以及 `ecat_mailbox.coe.*`、`ecat_mailbox.foe.*`、`ecat_mailbox.eoe.*`、`ecat_mailbox.soe.*`、`ecat_mailbox.voe` 字段。

### 4. 周期过程数据与分布式时钟

- [SOEM/src/ec_main.c](上游原文/SOEM/src/ec_main.c) 的 `ecx_send_processdata_group()`（第 2514 行起）按组组装数据报：注释与方法中出现 `EC_CMD_LRD`、`EC_CMD_FRMW`、`LWR` 等逻辑寻址命令，限制 LWR 阻塞与发送；`ecx_receive_processdata_group()`（第 2699 行起）接收并返回工作计数器；`ecx_send_processdata()`/`ecx_receive_processdata()`（第 2783–2798 行）为默认组 0 的包装。工作计数器（WKC）低于预期通常表示从站未正确响应或 PDO 映射/地址异常。
- 周期由主站定时器与分布式时钟（DC）共同决定：DC 寄存器基址 `ECT_REG_DCTIME0 0x0900`、系统时间 `ECT_REG_DCSYSTIME 0x0910`、偏移/延迟 `ECT_REG_DCSYSOFFSET 0x0920`、`ECT_REG_DCSYSDELAY 0x0928`、周期 `ECT_REG_DCCYCLE0 0x09A0`、`ECT_REG_DCCYCLE1 0x09A4`（`ec_type.h` 第 432–448 行）。过程数据周期与 PDO 映射由工程工具/主站配置，具体从站周期写卡时结合 ESI/设备手册核对。
- Wireshark 字段：`ecat.sub*`（数据报嵌套）、`ecat.cmd`、`ecat.idx`、`ecat.adp`、`ecat.ado`、`ecat.len`、`ecat.cnt`、`ecat.dc.*`、`ecat.reg.*`、`ecat_mailbox.*`（字段名以实际 TShark 版本为准）。

### 5. 离线抓包与只读寄存器命令卡

服务：EtherCAT（EtherType 0x88A4） ｜ 端口/链路：二层以太网；UDP/TCP 偏好端口由 Wireshark 解析器注册 ｜ 动作：离线解析帧/数据报、邮箱类型与 WKC；授权实验台只读查看 ESC 寄存器 ｜ 工具：`tshark`、IgH `ethercat` CLI（版本写卡时核对） ｜ 适用系统与版本：EtherCAT（ETG.1000 系列）；TShark 4.6.x ｜ 前提：授权实验台或镜像口；寄存器读取仅在隔离实验台，不写寄存器/EEPROM、不改从站状态 ｜ 占位符：`<PCAP_FILE>`、`<SLAVE_POS>` ｜ 证据状态：静态摘录

`tshark -r <PCAP_FILE> -Y 'eth.type == 0x88a4' -T fields -e frame.number -e ecat.cmd -e ecat.idx -e ecat.adp -e ecat.ado -e ecat.len -e ecat.cnt`
条件：已有 EtherCAT 抓包时核对命令类型、寻址方式、数据长度与工作计数器时使用。
作用：按 EtherType 过滤，逐字段输出数据报头；`-e ecat.cmd` 为 1 字节命令，`ecat.cnt` 为工作计数器。

`tshark -r <PCAP_FILE> -Y 'ecat_mailbox' -T fields -e frame.number -e ecat_mailbox.type -e ecat_mailbox.length -e ecat_mailbox.address -e ecat_mailbox.counter -e _ws.col.Info`
条件：需要从抓包中区分 CoE/FoE/SoE/EoE 邮箱与请求计数时使用。
作用：输出邮箱头字段与 Info 摘要；具体 SDO/FoE 内部字段再按 `ecat_mailbox.coe.*`/`ecat_mailbox.foe.*` 展开。

`ethercat reg_read -p <SLAVE_POS> 0x0130`
条件：仅在授权实验台、主站工具版本与语法已核对时，只读查看应用层状态寄存器（AL Status）使用；不用于生产总线。
作用：-p 指定从站位置，reg_read 读取 ESC 0x0130；读取 0x0000（TYPE）、0x0110（DLSTAT）、0x0134（ALSTATCODE）同理。

### 6. 邮箱与寄存器速查

| 对象 | 取值/地址 | 来源 |
| --- | --- | --- |
| EtherType | 0x88A4 | `ec_type.h` `ETH_P_ECAT` |
| 邮箱类型 | CoE 0x03、FoE 0x04、SoE 0x05、EoE 0x02、VoE 0x0f | `ec_type.h` 第 288–305 行 |
| 邮箱头 | length(2)/address(2)/priority(1)/mbxtype(1) | `ec_main.h` 第 437–443 行 |
| CoE SDO 请求 | mbxtype = CoE + MBX_HDR_SET_CNT(cnt)，CANOpen 高 4 位为服务码 | `ec_coe.c` 第 147–148 行 |
| ESC 状态寄存器 | ALSTAT 0x0130、ALSTATCODE 0x0134、DLSTAT 0x0110 | `ec_type.h` 第 392–448 行 |
| 标准 PDO 分配 | SM 0x1c00、PDOASSIGN 0x1c10、RxPDO 0x1c12、TxPDO 0x1c13 | `ec_type.h` 第 453–460 行附近 |

### 7. 记录字段与证据边界

- 实验台记录：`<SLAVE_POS>`、主站接口、镜像口、抓包时间窗、`<PCAP_FILE>`；不写生产主站 MAC 与真实从站拓扑。
- 离线解析记录：ecat.cmd/adp/ado/len/cnt、ecat_mailbox.type/length/address、CoE 索引与 FoE 文件名（仅记录元数据）。
- 证据边界：本页未编译 SOEM、未连接真实 EtherCAT 总线、未执行 IgH `ethercat reg_read`；寄存器语义与周期参数以 ETG 规范与设备 ESI/手册核对。

## 检测观测与核对清单

- 网络信号：IT/工程网段出现 EtherType 0x88A4 主站流量；未知主站执行广播读/写（BRD/BWR/BRW）或自动增量扫描（APRD/APWR）后集中配置；向 ESC 寄存器 `0x0120`（ALCTL）、`0x0130`（ALSTAT）、`0x0600`（FMMU）、`0x0800`（SM）写操作；从站状态在 INIT→PRE_OP→SAFE_OP→OP 间反复跳变；CoE SDO 写 PDO 分配对象 `0x1c12/0x1c13`；FoE 邮箱出现文件名与写命令/固件传输；WKC 异常或周期数据中断。
- 日志/事件字段：镜像口 PCAP 的 `ecat.cmd`、`ecat.idx`、`ecat.adp`、`ecat.ado`、`ecat.len`、`ecat.cnt`、`ecat_mailbox.type`/`length`/`address`、CoE SDO 索引/子索引与 FoE 文件名/命令；主站日志（若可采集）中的从站状态、WKC 错误、DC 同步偏差；交换机端口镜像与错误计数。
- 基线核对：维护正常主站 MAC/接口白名单与允许的从站拓扑；对比正常 PDO 映射、同步周期与 WKC 期望值；核对 FoE 固件更新窗口与工程变更单；检查从站 SII/EEPROM 与资产台账一致性（只读）。
- 误报边界：主站启动与从站上线时的广播/自动增量扫描、状态机正常切换；工程调试期间 SDO 读取/写入与 PDO 重映射；计划内固件升级的 FoE 传输；DC 时钟漂移补偿与线缆抖动导致的 WKC 短暂变化；冗余网络切换。
- ATT&CK ID：写卡时核对（OT 检测入口见 [OT检测](../工控协议命令卡/OT检测.md)）。

## 相关

- [工业以太网与现场总线 README](README.md)、[PROFINET机制与识别.md](PROFINET机制与识别.md)、[PROFIBUS与ModbusRTU.md](PROFIBUS与ModbusRTU.md)、[HART与工业无线.md](HART与工业无线.md)。
- [OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)、[测绘与分区.md](../工控协议命令卡/测绘与分区.md)。

## 来源与许可

- 来源：SOEM（https://github.com/OpenEtherCATsociety/SOEM），固定 tag `v2.0.1` / 提交 `49fc34923b973c17700592319159af22157350c9`，许可 GPL v3 / 商业双许可（[上游原文/SOEM/LICENSE.md](上游原文/SOEM/LICENSE.md)）。
- 来源：Wireshark（https://github.com/wireshark/wireshark），固定提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`，许可 GPL-2.0-or-later（[上游原文/wireshark-ethercat/COPYING](上游原文/wireshark-ethercat/COPYING)）。
- 取得时间：2026-12-24；非 MIT 上游独立归档，不并入自写 MIT 内容。IgH `ethercat` CLI 未随库归档，命令语法与从站周期参数写卡时按现场版本核对。
- 适用条件：仅用于授权实验台/隔离镜像口的被动抓包、离线解析与只读寄存器核对；不写 ESC/EEPROM、不发送 FoE 写文件、不对生产总线执行主站扫描。
- 证据状态：静态摘录。
