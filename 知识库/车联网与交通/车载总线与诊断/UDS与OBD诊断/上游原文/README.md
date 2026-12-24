# 上游原文归档说明：UDS、ISO-TP 与 OBD-II

本目录保存 [机制与源码拆解.md](../机制与源码拆解.md)、[代码卡/UDS只读诊断脚本.md](../代码卡/UDS只读诊断脚本.md) 与 [检测映射.md](../检测映射.md) 引用的 UDS（ISO 14229-1）、ISO-TP（ISO 15765-2）与 OBD-II（ISO 15031-5 / SAE J1979）开源实现源码与许可文本，按原始字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**。

- 许可边界：`udsoncan` 与 `python-can-isotp` 为 MIT（源仓库文件名均为 `LICENSE.txt`，原样改名为 `LICENSE`，内容未改），可与本库自写 MIT 内容分开使用；`python-OBD` 源码头声明 GPL-2.0 或更新版本（`LICENSE` 为 GPLv2 全文），**GPL 上游独立归档，不并入自写 MIT 内容**。
- 证据状态：`文档核对`（静态核对源码与文档，未在隔离台架实跑诊断会话；代码卡的纯函数自测另在代码卡注明）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag / 分支与提交 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `udsoncan/` | pylessard/python-udsoncan，<https://github.com/pylessard/python-udsoncan> | tag `v1.26.1`，commit `ece75a4c92d37f8f861710cd67a2faac565cb9bb`（2026-06-25） | MIT；源仓库 `LICENSE.txt` 原样改名为 `LICENSE` | 6 |
| `python-can-isotp/` | pylessard/python-can-isotp，<https://github.com/pylessard/python-can-isotp> | tag `v2.0.7`，commit `4a672cecb8b5b448ebe7174447efb295550ebb90`（2025-05-13） | MIT；源仓库 `LICENSE.txt` 原样改名为 `LICENSE` | 3 |
| `python-OBD/` | brendan-w/python-OBD，<https://github.com/brendan-w/python-OBD> | 分支 `master`，commit `a378bdd81d58c67d08050e4244173a9a7dbda73d`（2025-04-06） | GPL-2.0-or-later（源码头声明）；附 `LICENSE`（GPLv2 全文） | 3 |

## 文件说明与对应主文档

### udsoncan（1.26.1，MIT）

| 归档相对路径 | 原仓库路径 | 选取内容与关键类/方法 | 对应主文档 |
| --- | --- | --- | --- |
| `udsoncan/udsoncan/client.py` | `udsoncan/client.py` | 客户端封装与状态管理：`Client.__init__`（L112）、`change_session`（L226）、`read_data_by_identifier`（L457）、`routine_control`（L683）、`request_download`/`request_upload`/`request_upload_download`/`transfer_data`/`request_transfer_exit`（L884–1014）、`read_dtc_information`（L1797）、`send_request`（L2216，含 P2/P2* 与 NRC 0x78 处理） | 机制 §2、代码卡 |
| `udsoncan/udsoncan/ResponseCode.py` | `udsoncan/ResponseCode.py` | UDS 否定响应码常量：`0x13`、`0x22`、`0x31`、`0x33`、`0x35`、`0x36`、`0x37`、`0x70`–`0x73`、`0x78` 等 | 机制 §2.2、检测映射 |
| `udsoncan/udsoncan/services/DiagnosticSessionControl.py` | `udsoncan/services/DiagnosticSessionControl.py` | 0x10 服务：`_sid=0x10`、Session 常量 `1/2/3/4`（L26–29）、`make_request`（L69）、`interpret_response` 中 P2/P2* 解码 `a/1000` 与 `b*10/1000`（L108–114） | 机制 §2.1、检测映射 |
| `udsoncan/udsoncan/services/SecurityAccess.py` | `udsoncan/services/SecurityAccess.py` | 0x27 服务：支持 NRC 列表（含 `InvalidKey`/`ExceedNumberOfAttempts`/`RequiredTimeDelayNotExpired`）、`Mode.RequestSeed=0`/`SendKey=1`、`normalize_level` 奇偶子功能号约束（L50–61） | 机制 §2.2、检测映射（仅静态拆解，不进只读代码卡） |
| `udsoncan/udsoncan/services/RequestDownload.py` | `udsoncan/services/RequestDownload.py` | 0x34 服务：`_sid=0x34`、`_use_subfunction=False`、支持 NRC（含 `SecurityAccessDenied`/`UploadDownloadNotAccepted`）、`make_request` 组装 DFI 与内存位置（L61–75） | 机制 §2.3（0x34–0x37） |
| `udsoncan/udsoncan/common/dtc.py` | `udsoncan/common/dtc.py` | DTC 格式枚举 `Format`（L17–27，`ISO15031_6`/`SAE_J2012_DA_DTCFormat_00=0`、`ISO14229_1=1` 等）、`Status` 状态字节 8 个位掩码 `0x01`–`0x80`（`get_byte_as_int` L106–120） | 机制 §2.4、检测映射 DTC 字段 |

### python-can-isotp（2.0.7，MIT）

| 归档相对路径 | 原仓库路径 | 选取内容与关键点 | 对应主文档 |
| --- | --- | --- | --- |
| `python-can-isotp/isotp/protocol.py` | `isotp/protocol.py` | ISO 15765-2 传输层：`PDU` 帧类型 `SINGLE_FRAME=0`/`FIRST_FRAME=1`/`CONSECUTIVE_FRAME=2`/`FLOW_CONTROL=3`（L56–59），SF 转义长度（L112–124）、FF 12 位/32 位转义长度（L129–141）、FC `BS` 与 `STmin`（`0x00–0x7F` ms，`0xF1–0xF9` 100 µs 档，L147–166），默认参数 `blocksize=8`、`stmin=0`、`max_frame_size=4095`（L349–373），`TransportLayer`（L1451）与 `CanStack`（L1719） | 机制 §3（ISO-TP） |
| `python-can-isotp/isotp/address.py` | `isotp/address.py` | `AddressingMode`（Normal_11bits/Normal_29bits/NormalFixed_29bits/Extended/Mixed，L10–17）、`TargetAddressType` Physical/Functional（L24–26）、`Address`（L84、构造参数 L140–151） | 机制 §3.2、代码卡 |
| `python-can-isotp/isotp/can_message.py` | `isotp/can_message.py` | 内部 CAN 帧抽象 `CanMessage` 字段定义 | 代码卡底层收发 |

### python-OBD（commit `a378bdd…`，GPL-2.0-or-later，独立归档）

| 归档相对路径 | 原仓库路径 | 选取内容与关键点 | 对应主文档 |
| --- | --- | --- | --- |
| `python-OBD/obd/commands.py` | `obd/commands.py` | Mode 01 PID 命令表（`RPM`=`b"010C"` `uas(0x07)`、`SPEED`=`b"010D"` `uas(0x09)`、`ENGINE_LOAD`=`b"0104"` `percent` 等）、`__mode3__` `GET_DTC` `b"03"`、`__mode4__` `CLEAR_DTC`（仅对照，不在代码卡执行）、`__mode9__` `VIN` `b"0902"` `encoded_string(17)` | 机制 §4（OBD-II） |
| `python-OBD/obd/decoders.py` | `obd/decoders.py` | `percent`（`d[0]*100/255`，L103–108）、`temp`（`v-40`，L119–123）、`uas`/`decode_uas`（L82–89）、`parse_dtc`（L391 起，2 字节 OBD DTC 高两位映射 P/C/B/U 与后续十六进制位拼装）、`dtc`（L418 起，按 2 字节成对解析 Mode 03） | 机制 §4、检测映射 |
| `python-OBD/obd/UnitsAndScaling.py` | `obd/UnitsAndScaling.py` | `UAS` 换算类（`value*scale+offset`，有符号时 `twos_comp`，L45–64）与 `UAS_IDS` 表（`0x07` 比例 `0.25` rpm、`0x09` 比例 `1` km/h，L78–80） | 机制 §4.1 |

## 排除范围与校验

- 未归档 ISO 14229-1:2020、ISO 15765-2、ISO 15031-5、SAE J2012 标准全文（版权标准，不再分发）；具体条款号仅在主文档作标准引用，命令与解析字段以归档开源源码核对。
- 排除了各仓库测试目录、示例脚本、`python-OBD` 的串口协议解析器其余文件与 `udsoncan` 其余服务文件（如 `RequestUpload.py`、`TransferData.py`、`RoutineControl.py`，仅在主文档引用 `client.py` 中的对应方法）。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md` 与各 `LICENSE`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
