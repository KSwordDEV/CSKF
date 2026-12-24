# LonWorks（LonTalk/FTT-10、Neuron ID、LNS）与 DALI/DALI-2 照明总线机制拆解（R-DEEP-151）

## 1. 标题与范围

本文对应 `RED-HANDOFF.md` 的 R-DEEP-151，拆解两类楼宇/照明现场总线的寻址与命令帧：一是 LonWorks 的 LonTalk 链路/网络层 PDU、UMIP 串口封装、Neuron ID 与网络管理码（含 LNS 与 MIP/U61 接口的角色差异）；二是 DALI/DALI-2 的地址字节、命令/调光帧（DAPC）与 DALI-2 多主控应用控制器（ECD）语义，以及 daliserver 的本机 4 字节协议和 zencontrol TPI 的地址编码。LonTalk 对应 ISO/IEC 14908-1、DALI 对应 IEC 62386 系列，两项标准正文均为收费文本，本文**未取得规范原文**；机制依据固定提交的开源实现（lon2mqtt/lonutil/lonsim、daliserver、zencontrol-python）与各项目 README 核对，行号均指本地归档文件。适用范围：仅限**仿真器或自有/书面授权设备**的离线文档核对与隔离台架学习；不提供针对第三方楼宇/照明总线的扫描、写入或重放步骤。证据状态：**来源报告**。

## 2. LonWorks：LonTalk、FTT-10 与接口形态

### 2.1 规范与接口背景

- LonTalk 协议栈由 ISO/IEC 14908-1 定义；`lonutil.py` 文件头（[lonutil.py L34-L35](上游原文/lon2mqtt/lonutil.py#L34-L35)）写明其消息格式遵循 ISO/IEC 14908-1，并以 EnOcean 开源 `lon-stack-dx`（`lcs_netmgmt.c`、`lon_types.h`）为实现参照。仓库同时归档 `lon2mqtt/README.md` 与 `LICENSE`。
- 物理层 FTT-10（自由拓扑双绞线）本身在开源仓库中无 PHY 实现；`lon2mqtt.py` 文件头（[lon2mqtt.py L4-L17](上游原文/lon2mqtt/lon2mqtt.py#L4-L17)）说明其通过 EnOcean/Echelon USB 网络接口（如 U10 FT rev B，运行 MIP/U61 固件）以 **460800 8N1** 串口、**UMIP 帧**、**layer-2 模式**访问总线，无需内核驱动、`lonifd` 或 LON 网络接口守护进程。这条路径绕开了传统 **LNS**（LonWorks Network Services）服务器；`lon2mqtt/README.md` 说明该工具面向 MIP/U61 接口、不依赖 LNS 许可，提供 `scan`、`read`、`write`、`sniff`、`bind` 子命令。
- **Neuron ID**：`lon2mqtt.py` 的用法注释（[lon2mqtt.py L24-L29](上游原文/lon2mqtt/lon2mqtt.py#L24-L29)）说明节点可用配置名或 **12 位十六进制（6 字节）Neuron ID** 指定；`lonsim.py` 中模拟节点的 `nid` 即 `bytes.fromhex(neuron_id)`（[lonsim.py L35-L44](上游原文/lon2mqtt/lonsim.py#L35-L44)）。Neuron ID 出厂固化、可被邻居查询与诊断命令读取，是现场资产识别与“未配置/已配置”判断的主键，不是认证凭据。
- **仿真差异**：`lonsim.py` 文件头（[lonsim.py L1-L11](上游原文/lon2mqtt/lonsim.py#L1-L11)）明确它只模拟行为，不含冲突检测、CSMA 与重试；因此仿真结果不能代表真实 FTT-10 总线的时序与冲突特性。

### 2.2 UMIP 串口帧与 LPDU 解析

UMIP 帧在 [lon2mqtt.py L62-L91](上游原文/lon2mqtt/lon2mqtt.py#L62-L91) 给出常量：帧以 `0x7E 0x00` 同步，随后是长度（`len == 0xFF` 时后跟 16 位大端扩展长度）、1 字节网络接口命令与数据；数据与扩展长度中的 `0x7E` 双写转义。关键 NI 命令：`NI_L2_SEND = 0x12`（下行 `[LPDU header][NPDU]`，接口追加 CRC）、`NI_L2_INCOMING = 0x1A`（上行带 CRC16）、`NI_LAYER_MODE = 0xE5`（1 为 layer 2、0 为 layer 5）、`NI_RESET = 0x50`、`NI_CRC_ERROR = 0x31`。

```python
def umip_encode(ni_cmd, data):
    out = bytearray([UMIP_SYNC, 0x00])
    n = len(data) + 1
    if n < UMIP_EXT_LENGTH:
        out.append(n)
    else:
        out.append(UMIP_EXT_LENGTH)
        for b in (n >> 8, n & 0xFF):
            out += bytes([b, b]) if b == UMIP_SYNC else bytes([b])
    out.append(ni_cmd)
    for b in data:
        out += bytes([b, b]) if b == UMIP_SYNC else bytes([b])
    return bytes(out)
```

（摘自 [lon2mqtt.py L218-L230](上游原文/lon2mqtt/lon2mqtt.py#L218-L230)。）上行解析由 `UmipDecoder` 状态机 `feed`（L258-L288）逐字节识别 `0x7E 0x00` 同步与双写转义，`_check`（L242-L256）校验长度后拆出 `cmd`/`data`。

`parse_lpdu`（[lon2mqtt.py L337-L367](上游原文/lon2mqtt/lon2mqtt.py#L337-L367)）解析上行 LPDU：末两字节为 CRC16，首字节高 2 位 `pdufmt`、次 2 位 `addrfmt`、低 2 位域长度码（`DOMAIN_LEN_CODE = {0: 0, 1: 1, 3: 2, 6: 3}`）；源地址为 2 字节（第二字节最高位为 `selfield`），目的地址按 `addrfmt` 分为广播（0）、组（1）、子网/节点（2，`selfield` 区分节点与组确认）和 Neuron ID（3，6 字节）；域后即 PDU。CRC 采用 CRC-16 多项式 `0x1021`、初值 `0xFFFF`、末尾取反（`crc16_lontalk`，[lon2mqtt.py L323-L330](上游原文/lon2mqtt/lon2mqtt.py#L323-L330)）。

图 1：LonTalk 地址格式（`addrfmt`）与典型用途（据 `parse_lpdu` 与 `lonutil.py` 表）：

| `addrfmt` | 目的地址编码 | 用途/注意 |
| --- | --- | --- |
| 0 | 1 字节子网 | 域内广播，目的为子网号（`broadcast`） |
| 1 | 1 字节组 | 组寻址，目的为组号（`group`） |
| 2 | 2 字节（子网/节点） | 子网/节点寻址；`selfield=1` 时是普通节点，`0` 时为组确认路径 |
| 3 | 6 字节 Neuron ID | 未配置节点/直接寻址；需与域长度码结合定位域字段 |

### 2.3 网络管理码、NV 选择子与 SNVT

`lonutil.py` 的网络管理/诊断消息码表（[lonutil.py L48-L62](上游原文/lon2mqtt/lonutil.py#L48-L62)）包含：`ND_QUERY_STATUS=0x51`、`ND_CLEAR_STATUS=0x53`、`NM_QUERY_ID=0x61`、`NM_RESPOND_TO_QUERY=0x62`、`NM_UPDATE_ADDR=0x66`、`NM_QUERY_ADDR=0x67`、`NM_QUERY_NV_CONFIG=0x68`、`NM_QUERY_DOMAIN=0x6A`、`NM_UPDATE_NV_CONFIG=0x6B`、`NM_SET_NODE_MODE=0x6C`、`NM_READ_MEMORY=0x6D`、`NM_WINK=0x70`、`NM_QUERY_SNVT=0x72`、`NM_SERVICE_PIN=0x7F`；`lon2mqtt.py` 另用 `NM_NV_FETCH=0x73`（[lon2mqtt.py L82-L86](上游原文/lon2mqtt/lon2mqtt.py#L82-L86)），成功/失败通过低 5 位加 `0x20` 区分。节点状态值（`NODE_STATES`，L69-L76）含未配置（2 有应用/3 无应用）、已配置在线（4）与硬/软/旁路离线（6、`0x0C`、`0x8C`）；错误日志码（L78-L93）含 `160 authentication mismatch`，说明网络管理写操作还存在节点级认证位（`nm_auth` 亦出现在 `lonsim.py` 的 `SimNode` 构造参数，L38-L39）。

**NV（网络变量）** 是 LonWorks 设备间数据交换对象，由索引与选择子标识。`nv_index_bytes`（[lon2mqtt.py L333-L334](上游原文/lon2mqtt/lon2mqtt.py#L333-L334)）对索引 ≥255 使用 `0xFF hi lo` 三字节编码；`NvInfo`（L396-L403 起）从 NV 配置响应解析选择子（`((cfg[0]&0x3F)<<8)|cfg[1]`）、输出方向（`cfg[0]&0x40`）与优先级标志（`0x80`）。APDU 中出现 `(apdu[0]&0xC0)==0x80` 时，按 `((apdu[0]&0x3F)<<8)|apdu[1]` 取选择子、其后为值（`nv_update_from_packet`，[lon2mqtt.py L376-L389](上游原文/lon2mqtt/lon2mqtt.py#L376-L389)）；选择子 `0x0000-0x2FFF` 为绑定连接范围（`BOUND_SELECTOR_LIMIT`，L91）。`lonutil.py` 的 `SNVT_NAMES` 列表（[lonutil.py L102-L107](上游原文/lon2mqtt/lonutil.py#L102-L107)）依据 LonMark SNVT 主表按索引映射类型名，未识别索引以数字显示；该主表本身未归档，类型宽度/缩放以设备自文档或 LonMark 文本为准。

### 2.4 读/写/绑定路径与边界

- **只读发现**：`scan` 通过 `Query NV Config (0x68)` 列举 NV，`read` 走 `NV Fetch (0x73)` 按 Neuron ID 读取（[lon2mqtt.py L10-L17](上游原文/lon2mqtt/lon2mqtt.py#L10-L17) 注释与用法 L24-L27）；`sniff` 依赖接口在 layer-2 模式下工作的附注（L14-L17）仅解码线上 NV 更新而不发送。`lonutil.py` 还提供 `status`/`info`/`domains`/`addresses`/`nvs`/`mem` 等诊断子命令（L28-L32），其中 `mem` 支持 `abs/ro/cfg/stat` 四类存储区且受节点 `max_read` 限制（`lonsim.py` 的 `max_read=48`，L38-L39）。
- **写/绑定**：`write` 是显式确认的 NV 更新，需使用 `Query NV Config` 返回的选择子（L11-L13）；`bind`/`unbind` 修改地址表并使用 `--replace`/`--yes` 显式开关（`lonutil.py` L29-L32）。在生产环境这属于配置变更，本文仅说明机制，演练只对仿真器或自有测试节点执行，并在测试前备份地址表/NV 配置（`lonutil.py` 的 `unbind <backup.json>` 暗示备份语义）。
- **LNS 与 MIP 对比**：LNS 是对网络数据库、地址/绑定/凭据的集中管理服务（常伴随 SQL Server 与许可），网络管理消息可经 LNS 或直连接口下发；MIP/U61 直连路径把每个节点暴露为可查询/可修改的对象。两者的共同风险点是“网络管理通道默认可读写且常无强认证”——检测重点应放在工程主机到接口/网关的访问控制、节点 `nm_auth` 配置与地址表基线。

## 3. DALI/DALI-2：照明总线寻址、帧与控制面

### 3.1 规范边界与拆解来源

DALI 物理层与命令集由 IEC 62386 系列（含 IEC 62386-101/102/103… 与 DALI-2 认证测试）规定，正文未归档。本文从两个开源实现还原可观测编码：daliserver（后端 `usbdali` 与调光/命令编码，BSD-2-Clause）与 zencontrol-python（Zencontrol TPI Advanced 协议与地址模型，MIT）。注意 daliserver 自述 `eDALI commands aren't supported for now`（[daliserver/README L231](上游原文/daliserver/README#L231)），且其 USB 适配器针对 Tridonic USB DALI 接口（`lib/usb.c` 中的 Tridonic VID/PID 与 `USBDALI_TYPE_*`），不代表全部 DALI-2 控制器。

### 3.2 DALI 地址字节与调光/命令帧

`usbdali.pm` 的 `make_dim`/`make_cmd`（[usbdali.pm L162-L196](上游原文/daliserver/perl/usbdali.pm#L162-L196)）给出 1 字节地址的位布局：

```perl
sub make_cmd {
	my ($self, $type, $dest, $cmd, $arg) = @_;
	my $address;
	given ($type) {
		when (/lamp/) { $address = 0x1 | (($dest & 0x3f) << 1); }
		when (/group/) { $address = 0x81 | (($dest & 0xf) << 1); }
		when (/broadcast/) { $address = 0xff; $arg = $cmd; $cmd = $dest; }
```

- 短地址：命令帧地址为 `0x01 | (短地址 << 1)`（短地址 0–63，最高位 0）；组地址为 `0x81 | (组号 << 1)`（组 0–15）；广播为 `0xFF`。调光帧 `make_dim` 使用 `0xFE` 作为直接调光（DAPC）地址标记，数据字节为调光水平（0–254 为水平，255 在 DALI 标准中通常表示停止淡入，以 IEC 62386-102 正本为准）。
- 命令码示例在 `usbdali.pm` 的 `make_cmd` 分派（L277-L348）中：`off`=0x00、`dim up`=0x01、`dim down`=0x02、`inc`=0x03、`dec`=0x04、`set max`=0x05、`set min`=0x06、`down`=0x07（重复命令）、`up`=0x08、`set scene`=`0x10 | 场景号`、`reset`=0x20、`store dtr`=0x21、`store max/min/fail/power`=0x2a–0x2d、`store scene`=`0x40 | 场景号`、`remove scene`=`0x50 | 场景号`、`add group`=`0x60 | 组号`、`remove group`=`0x70 | 组号`、`store address`=0x80、`status`=0x90、`check lamp`=0x92、`version`=0x97 等（各命令的位或掩码见源码实际写法）；`special` 分支把端子/上电/初始化/随机地址等特殊帧编码为 `0xA1/A3/A5/A7` 首字节与命令字节（L197-L264）。
- 控制器侧封装：`struct DaliFrame { uint8_t ecommand; uint8_t address; uint8_t command; }`（[daliserver/lib/frame.h L31-L35](上游原文/daliserver/lib/frame.h#L31-L35)），`ecommand` 非 0 表示扩展帧（如 DALI-2 多字节扩展命令），普通帧只含地址+命令；daliserver README 声明暂不支持 eDALI，说明扩展帧能力取决于适配器与后端版本。

### 3.3 daliserver 本机 IPC 协议

daliserver 默认监听 **TCP 127.0.0.1:55825**，帧长固定 **4 字节**、协议版本 **2**（[daliserver.c L41-L77](上游原文/daliserver/src/daliserver.c#L41-L77)、[daliserver/README L186-L231](上游原文/daliserver/README#L186-L231)）：

```json
// 请求（type 必须为 0 = Send DALI command）
{ "version": 2, "type": 0, "address": "<address>", "command": "<command>" }
// 响应
{ "version": 2, "status": "<status>", "response": "<value>", "padding": 0 }
// 带外消息（总线上监听到的帧）
{ "version": 2, "status": "<status>", "address": "<address>", "command": "<command>" }
```

状态码 `0` 成功无响应、`1` 成功并收到响应、`2` 广播消息、`255` 传输错误（`NetStatus` 枚举 `NET_STATUS_SUCCESS=0/REQUEST=1/BROADCAST=2/ERROR=255`）。**风险与边界**：协议无认证且明文回环，仅靠默认绑定 `127.0.0.1` 限制来源；本机任意进程可向总线发 `OFF`/`SET_SHORT_ADDRESS`/场景等写命令，因此检测应关注 `daliserver` 进程非预期启动、55825 端口被非本机访问（若改配置暴露）与总线地址/场景变更。仿真测试可在隔离主机启动 daliserver 或直接使用本机脚本，不对真实照明回路执行写操作。

### 3.4 DALI-2 与 zencontrol TPI 地址模型

zencontrol TPI 使用 UDP/TCP 与多播事件（`zencontrol-python/README.md`），请求帧为 `[0x04, seq, command, address, data(3|7), checksum]`，其中 checksum 为前序字节 XOR、`seq` 单字节自增复用（[command.py L79-L86](上游原文/zencontrol-python/zencontrol/io/command.py#L79-L86)）。地址类型在 [types.py L32-L36](上游原文/zencontrol-python/zencontrol/api/types.py#L32-L36) 定义：`BROADCAST=0`、`ECG=1`（Control Gear，灯具控制齿轮）、`ECD=2`（Control Device，如传感器/按钮，DALI-2 引入）、`GROUP=3`。`ZenAddress`（[models.py L164-L245](上游原文/zencontrol-python/zencontrol/api/models.py#L164-L245)）对地址进行范围校验（ECG/ECD 0–63、GROUP 0–15、BROADCAST 255）并提供编码转换：`ecg_or_group()` 把组号加 64，`ecg_or_ecd()` 把 ECD 加 64，`ecg_or_group_or_broadcast()` 广播映射为 255，`ecd()` 直接返回 `number+64`。这体现了 TPI 将 DALI-2 的“控制设备（实例/传感器）”与“控制齿轮（灯具）”分平面寻址，ECD 事件目标 64–127（`ecd_address_from_target`，L247-L249）。

只读命令码（`CMD`，[commands.py L83-L138](上游原文/zencontrol-python/zencontrol/api/commands.py#L83-L138)）包括 `QUERY_CONTROLLER_VERSION_NUMBER=0x1C`、`QUERY_IS_DALI_READY=0x26`、`QUERY_CONTROL_GEAR_DALI_ADDRESSES=0x1D`、`DALI_QUERY_LEVEL=0xAA`、`QUERY_DALI_SERIAL=0xB9`、`QUERY_DALI_EAN=0xB8`、`QUERY_GROUP_MEMBERSHIP_BY_ADDRESS=0x15`、`QUERY_GROUP_NUMBERS=0x09`、`QUERY_INSTANCES_BY_ADDRESS=0x0D`、`QUERY_INSTANCE_GROUPS=0x21`、`QUERY_DALI_COLOUR=0x34`、`QUERY_DALI_COLOUR_FEATURES=0x35` 等；写/执行类包括 `DALI_ARC_LEVEL=0xA2`、`DALI_OFF=0xA9`、`DALI_ON_STEP_UP=0xA3`、`DALI_COLOUR=0x0E`、`DALI_ENABLE_DAPC_SEQ=0xB2`、`CHANGE_PROFILE_NUMBER=0xC0` 等。控制器侧限制（ECG/ECD 各 64、实例 32、组 16、场景 12 个）与校验逻辑散见 `ZenAddress` 与 `api/types.py`，未单独归档常量文件；固件与 Python 版本要求见 `zencontrol-python/README.md`。DALI-2 的实例（instance）把多传感器/按钮抽象为可查询对象，因此清单核对应以“控制器→ECG/ECD→实例/组/场景”分层，而不是只看短地址 0–63。

## 4. 只读核对命令单元（仅仿真/自有设备）

`lon2mqtt.py -c <LAB_CONFIG> status`（或 `lonutil.py -c <LAB_CONFIG> status <node>`）
条件：仅连接自有 U61/MIP 接口或 `lonsim` 伪终端仿真器；配置文件中的接口路径与节点表已替换为台架值。
作用：读取接口/节点状态，核对在线/离线与未配置节点，不发送 NV 更新或地址表修改。

`lon2mqtt.py -c <LAB_CONFIG> scan <node>` 与 `read <node> <nv> [--type SNVT_x]`
条件：`<node>` 为自有仿真节点 Neuron ID 或台架节点；只读 `Query NV Config`/`NV Fetch`。
作用：枚举 NV 索引、SNVT 类型、方向与选择子，读取当前值；不执行 `write`/`bind`/`mem` 写入。

`lon2mqtt.py -c <LAB_CONFIG> sniff`
条件：接口处于 layer-2 被动监听；仅在隔离总线或仿真器上观察。
作用：解码线上 LPDU（pdufmt/地址/域/NV 选择子）与 CRC 结果，验证 CRC 与地址格式理解。

`daliserver` 本机只读探测（仅在隔离主机运行，不接真实灯具）：
`printf '\x02\x00\x00\xaa' | nc 127.0.0.1 55825 | xxd`
条件：target 为 `127.0.0.1:55825` 的仿真/测试 daliserver；最后一个字节为所选命令，`0xAA` 仅作示例（实际查询命令需按控制器支持与总线状态选择只读码，如查询水平类）；先确认设备处于仿真或自有低压台架。
作用：验证 4 字节请求/响应格式、版本号与 status 字节，不发送 `OFF`/`SET_SHORT_ADDRESS` 等写命令。

`python -c 'from zencontrol.api.models import ZenAddress; ...'` 或 zencontrol 客户端只读查询（`QUERY_CONTROL_GEAR_DALI_ADDRESSES`）
条件：仅指向实验室/仿真控制器地址，不向生产楼控网络发发现或事件使能命令。
作用：核对地址类型与范围校验（ECG/ECD/组/广播）、只读查询命令码与 TPI 帧校验实现。

## 5. 预期输出与失败分支

- LonWorks `status`/`scan` 无响应或超时：检查串口速率（460800 8N1）、是否已设为 layer-2（`NI_LAYER_MODE`）、接口固件与 `flock` 占用（[lon2mqtt.py L291-L299](上游原文/lon2mqtt/lon2mqtt.py#L291-L299) 说明每接口仅允许一个进程）；不要通过改写节点模式或写内存来“修复”生产节点。
- `parse_lpdu` 返回 `crc_ok=false`：检查接线、终端/偏置、抓包是否截断帧尾；仿真器不模拟冲突，真实总线冲突与中继会放大 CRC 错误。
- `NV Fetch` 失败或返回未配置节点：节点可能离线/未配置（`NODE_STATES` 2/3/6/0x0C/0x8C）或配置域不匹配；部分节点启用 `nm_auth` 时网络管理写会被拒（错误日志 160 authentication mismatch），只读查询也可能受节点访问保护影响。
- DALI 查询无响应/status=255：总线电源/短路、地址不存在、帧格式或 eDALI 不支持；`status=1` 且 `response` 为 0 可能是 0 级调光而非协议错误；不要用广播查询干扰生产照明。
- TPI 返回 `ZenErrorCode`（`CHECKSUM=0x01`、`SHORT_CIRCUIT=0x02`、`RECEIVE_ERROR=0x03`、`UNKNOWN_CMD=0x04`、`INVALID_ARGS=0xB1` 等）：先核对 XOR 校验、`seq` 与地址编码（ECG/ECD 加 64 的区别），再判断是否固件不支持该命令。

## 6. 检测观测与核对清单

| 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID |
| --- | --- | --- | --- |
| 工程主机向 LonWorks 接口下发网络管理/写命令 | 主机串口/进程审计：`lon2mqtt`、`lonutil`、`lonweb` 启动与参数；`Query NV Config (0x68)`、`Update NV Config (0x6B)`、`Update Addr (0x66)`、`Set Node Mode (0x6C)`、`Read Memory (0x6D)` 的帧计数（需接口/网关支持抓帧） | 调试、投运、地址改造与备份恢复都会出现管理帧；需结合变更单、操作账号与节点白名单 | 写卡时核对 |
| 节点状态/认证异常 | 节点状态（`NODE_STATES`）、`ERROR_LOG` 中 `160 authentication mismatch`、`139`/`140` 读写越界、`143 NV update on output NV` | 固件升级、NV 配置错误、节点掉线/复位会触发；单条错误不等于攻击 | 写卡时核对 |
| 未见授权的 `sniff`/发现流量 | 接口层访问日志、USB 串口占用（同一接口仅一个进程）、交换机/网关镜像中对 `0x7E 0x00` 帧的异常采集 | 运维监控与楼控集成可能持续轮询；无法仅凭总线上被动流量区分运维与擅自监听 | 写卡时核对 |
| DALI 本机服务异常启用或跨机访问 | `daliserver` 进程/服务安装记录、`127.0.0.1:55825` 非本机连接、配置修改（`-b`/端口）日志 | 本机照明控制软件正常会使用该服务；需核对软件来源与变更记录 | 写卡时核对 |
| 照明场景/短地址/调光水平异常变化 | 网关/控制器事件日志、场景与组离线备份对比、TPI `DALI_OFF`/`DALI_ARC_LEVEL`/`SET_SHORT_ADDRESS` 类命令审计（若网关记录） | 时间表、传感器联动、场景开关与调光策略会正常改变水平；需按地址与时间窗比对 | 写卡时核对 |
| 控制器版本/固件差异 | TPI `QUERY_CONTROLLER_VERSION_NUMBER (0x1C)`、`QUERY_IS_DALI_READY (0x26)` 响应，控制器 Web/管理界面固件版本 | 固件升级和不同批次控制器版本不一是常态；版本本身不是攻击证据 | 写卡时核对 |

核对清单：确认测试只在 `lonsim`/仿真 DALI 控制器或自有隔离设备上进行；记录节点 Neuron ID（脱敏或台架值）、域/子网/节点与 NV 选择子基线、接口固件/PID；核对 LonWorks 节点 `nm_auth` 与 LNS/直连接口的访问控制；核对 DALI 控制器是否启用总线电源保护、短地址/组/场景备份与网关命令审计；不采集真实建筑住户数据，不把 `sniff` 结果外传。标准条款（ISO/IEC 14908-1、IEC 62386-101/102/103/351/352）与认证要求写卡时核对。

## 7. 来源与许可

- 来源项目：lon2mqtt（含 `lonutil.py`/`lonsim.py`），<https://github.com/AndresL71/lon2mqtt>；固定提交 `dfef93b2d6172cd8048cfd175de3fe0d816970b2`；取得时间 2026-12-24；许可 MIT（[lon2mqtt/LICENSE](上游原文/lon2mqtt/LICENSE)）。引用文件：`lon2mqtt.py`、`lonutil.py`、`lonsim.py`、`README.md`。
- 来源项目：daliserver，<https://github.com/onitake/daliserver>；固定提交 `6dce5c28e3480a7dd5f7594e5a3b4042ceaac937`；取得时间 2026-12-24；许可 BSD-2-Clause（[daliserver/LICENSE](上游原文/daliserver/LICENSE)）；`m4/` 宏另有许可，不在归档范围。引用文件：`README`、`lib/frame.h`、`lib/frame.c`、`perl/usbdali.pm`、`src/daliserver.c`。
- 来源项目：zencontrol-python，<https://github.com/sjwright/zencontrol-python>（取得时的远端仓库）；固定提交 `3eae37d88da92fc7e6a3631055ad8405e478112f`；取得时间 2026-12-24；许可 MIT（[zencontrol-python/LICENSE](上游原文/zencontrol-python/LICENSE)）。引用文件：`README.md`、`zencontrol/api/models.py`、`api/commands.py`、`api/types.py`、`io/command.py`。
- 上游原文说明与校验：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。未取得材料：ISO/IEC 14908-1（LonTalk）与 IEC 62386 系列（DALI/DALI-2）规范正文、LonMark SNVT 主表均未取得（收费/需会员，未抓取或伪造）；FTT-10 物理层、LNS 服务器与 DALI 物理层未在本文归档实现；未执行真实总线嗅探、未接真实灯具或 LonWorks 节点，未实测 TPI/daliserver 协议。第三方材料独立归档，不并入自写 MIT 内容；本文自写部分采用 MIT 许可。证据状态：**来源报告**（基于固定提交源码与项目文档的静态核对，不是线上实测报告）；相关工控协议既有说明见 [BACnet 命令卡](../../网络流量/IoT与OT安全/工控协议命令卡/BACnet.md)。
