# Rockwell Studio 5000 / Logix 5000 与 FactoryTalk 平台层拆解（R-DEEP-024）

## 1. 标题与范围

本页把 [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md) 的 CIP 发现与只读总召深化到罗克韦尔平台层：ControlLogix/CompactLogix 的 Logix 5000 控制器、Studio 5000 Logix Designer 工程站、FactoryTalk Services Platform（FactoryTalk Directory、FactoryTalk Security、FactoryTalk Audit）与 FactoryTalk View 运行/监控层。机制拆解以开源 CIP 实现 cpppo 固定提交为可核对锚点，覆盖 CIP 封装会话、Identity Object 字段与工程站路径写法；FactoryTalk 目录服务、审计日志与 `.ACD` 工程文件权限属闭源商业软件，按文档核对口径写明边界，不虚构事件 ID、注册表路径或权限项。

- 上游原文与许可见 [上游原文/README.md](上游原文/README.md)，逐文件 SHA-256 见 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指 `上游原文/cpppo/` 内对应原仓库路径的行号。
- 证据状态：**文档核对**（CIP 会话与身份字段另经 cpppo 静态摘录交叉核对；FactoryTalk 平台层无公开源码或可再分发手册，只做机制边界核对）。
- 安全边界：仅用于授权隔离实验台或自有工程站的配置核对与离线日志判读；不连接生产控制器，不发送 CIP 写服务、下载/上传 `.ACD`、解锁或绕过 FactoryTalk 认证；先评估停机与工艺影响。

## 2. 机制与材料拆解

### 2.1 EtherNet/IP 封装命令与会话生命周期

[parser.py](上游原文/cpppo/server/enip/parser.py) 第 1905–1942 行给出 24 字节封装头之上的命令清单与解析分派（原文摘录，行号按 `parser.py`）：

> `ListIdentity 0x0063` / `ListInterfaces 0x0064` / `RegisterSession 0x0065` / `UnregisterSession 0x0066` / `ListServices 0x0004` / `SendRRData 0x006f` / `SendUnitData 0x0070`

第 1914–1916 行注明 `RegisterSession` 的载荷只有两个 UINT：`protocol_version` 与 `options`；第 1933–1941 行 `COMMAND_PARSERS` 将 `0x0063` 分派给 `list_identity`、`0x0065` 分派给 `register`、`0x0066` 分派给 `unregister`，并明确注释 `# Valid for TCP/IP only` 对应 `0x0065/0x0066/0x006f/0x0070`，`0x0063` 为「Usually only seen via UDP/IP, but valid for TCP/IP」。这与 [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md) 中 44818/tcp、44818/udp 的 ListIdentity 只读识别口径一致。

[client.py](上游原文/cpppo/server/enip/client.py) 第 1320–1360 行 `connector` 类说明会话注册的完整顺序：先建立 TCP 连接，再调用 `self.register()`，等待响应后断言 `data.enip.status == 0` 与 `'enip.CIP.register' in data`，最后把返回的 `session_handle` 存入 `self.session`。第 1326–1331 行注释指出 UDP 连接不执行 Register（`self.session` 保持 `None`），但仍可发出 List Identity 等合法请求。第 791–795 行 `list_identity()` 构造 `cip.list_identity = {}` 并调用 `cip_send()`；第 555–590 行给出客户端主动关闭会话的语义。由此，Logix 控制器侧的「会话句柄分配 → 后续显式消息（SendRRData）或隐式 I/O 连接（Forward Open）」是分层顺序，而非每条请求重新认证。

[client.py](上游原文/cpppo/server/enip/client.py) 第 1933–1957 行 `forward_open` 说明 Forward Open 必须在已注册的 TCP 会话之上发起，且同一 EtherNet/IP 会话不能并发多个 Forward Open；[client.py](上游原文/cpppo/server/enip/client.py) 第 1380–1392 行解释 `sender_context` 在同一会话内唯一，用于区分在途请求与迟到响应。工程站与控制器之间的标签读写、CIP 文件上传/下载均发生在会话建立之后，审计观察点因此不能只看 44818 端口是否开放。

### 2.2 Identity Object 字段与工程站可核对参数

[parser.py](上游原文/cpppo/server/enip/parser.py) 第 1400–1427 行 `identity_object` 类注释写明 ListIdentity 响应的 CPF Item 类型为 `0x000C`，其载荷「follows the format of a Get Attributes All of the Identity Object, instance 1」，并逐字段列出：

| 字段 | 类型 | 说明（摘自 `parser.py` 第 1409–1426 行） |
| --- | --- | --- |
| `Item Type Code` / `Item Length` | UINT / UINT | `0x000C` / 后续字节数 |
| `Encap. Proto. Version` | UINT | 与 Register Session 支持的版本一致 |
| `Socket Address` | STRUCT OF | 大端 `sin_family`、`sin_port`、`sin_addr`、`sin_zero[8]` |
| `Vendor ID` / `Device Type` / `Product Code` / `Revision` | UINT | 厂商号、设备类型、产品代码、设备版本 |
| `Status` / `Serial Number` | WORD / UDINT | 当前状态字、设备序列号 |
| `Product Name` / `State` | SSTRING / USINT | 可读产品名、当前运行状态 |

[list_identity_simple.py](上游原文/cpppo/server/enip/list_identity_simple.py) 第 1–30 行给出 UDP 广播 `255.255.255.255`、默认 1.0 秒超时的 `client.client(host=host, udp=True, broadcast=True)` 与 `conn.list_identity()` 调用入口，说明无认证发现可以只依赖 UDP 路径；本页不提供针对真实子网的广播扫描命令。[ab.py](上游原文/cpppo/server/enip/ab.py) 第 30–50 行以 AB PowerFlex 750 系列为例展示 CIP 参数路径写法（如 `@0x93/  1/10`、类 `0x93`/实例 `1`/属性 `10`），说明工程侧对象寻址是「类/实例/属性」三元组而非裸寄存器号；ControlLogix 标签与具体对象映射须按对应 EDS 与控制器固件核对。

### 2.3 Studio 5000 工程面与 FactoryTalk 目录/审计（文档核对）

Studio 5000 Logix Designer 的 `.ACD` 工程文件保存在 Windows 工程站文件系统，上传/下载与在线改动通过 EtherNet/IP CIP 会话进行；FactoryTalk Services Platform 在 Windows 域/工作组之上提供 FactoryTalk Directory（本地与网络目录）、FactoryTalk Security（产品策略、用户/组、计算机与网络账户）与 FactoryTalk Audit（策略与账户变更审计）。三者在平台层的分工是：目录决定「谁在哪个 FactoryTalk 产品内被授权」，审计记录「策略与账户类变更」，控制器会话承载「实际 CIP 读写与程序传输」。

文档核对下需要逐现场确认、本页不写死具体值的项：

- FactoryTalk Directory 的 Local/Network 目录部署形态、复制与目录服务账户权限，以及 FactoryTalk Security 策略中 `Download`/`Upload`/`Online Edit` 等权限项名称与 SID；写卡时核对厂商当前版本手册与现场导出的策略清单。
- FactoryTalk Audit 日志文件路径、事件 ID、字段列名与滚动/转发配置；写卡时核对本版本审计查看器与导出 CSV 表头，不引用未经核实的事件编号。
- Studio 5000 工程站上的 `.ACD` 文件 ACL、共享目录、备份与版本库权限，以及 FactoryTalk View / View SE 的工程与运行时账户分离情况。
- 控制器侧是否启用 CIP 安全/消息保护、固件版本与 EDS 文件校验结果；写卡时对照 [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md) 的只读识别输出与设备铭牌。

上述 API/权限/日志口径之所以标为「写卡时核对」，是因为 Rockwell Studio 5000、FactoryTalk 与 `.ACD` 均为闭源商业组件，本批未取得可再分发的官方手册或配置导出样本，不伪造文件头、事件 ID 或注册表键值。

### 2.4 典型会话时序与分层授权关系

把 [client.py](上游原文/cpppo/server/enip/client.py) 与 [parser.py](上游原文/cpppo/server/enip/parser.py) 的调用链按发生顺序排开，可得到 Logix 控制器侧可核对的会话时序（只描述顺序，不给出针对真实设备的连接命令）：

1. 发现阶段：`ListIdentity`（0x0063）可通过 UDP 广播或 TCP 发出，无需会话句柄；响应中的 CPF Item `0x000C` 携带 `Vendor ID`、`Product Name`、`Revision`、`Serial Number` 与 `State`。
2. 会话建立：客户端在 44818/tcp 发 `RegisterSession`（0x0065），载荷为 `protocol_version` 与 `options`；服务端返回 `session_handle` 与 `enip.status`，[client.py](上游原文/cpppo/server/enip/client.py) 第 1353–1360 行以 `status == 0` 且存在 `enip.CIP.register` 作为成功判据。
3. 显式消息：已注册会话承载 `SendRRData`（0x006f），用于 CIP Get/Set Attribute、Symbol 服务与工程上传/下载等服务；[client.py](上游原文/cpppo/server/enip/client.py) 第 1370–1392 行说明 `sender_context` 在同一会话内唯一，用于把迟到响应与在途请求分离。
4. 隐式 I/O 连接：需要周期性标签交换时，在已注册 TCP 会话上发 `Forward Open`，[client.py](上游原文/cpppo/server/enip/client.py) 第 1949–1957 行记录同一会话不能并发多个 Forward Open，且需跟踪 `O_T.connection_ID` 避免不同会话冲突。
5. 会话终止：客户端发 `UnregisterSession`（0x0066）或关闭连接；[client.py](上游原文/cpppo/server/enip/client.py) 第 555–590 行定义客户端主动结束会话的处理分支。

由此，Identity 发现（无认证）、CIP 会话句柄（传输层关联）与 FactoryTalk 授权（目录/产品策略层）是三个独立层面：拿到 `session_handle` 只说明封装会话建立，不代表具备下载 `.ACD` 或在线编辑的权限；反过来，FactoryTalk 策略变更若不落到控制器与网络侧观测，也无法从 44818 端口的会话数直接看出。

### 2.5 平台层材料核对表

| 层次 | 可核对对象 | 可核对依据 | 本页口径 |
| --- | --- | --- | --- |
| 协议层 | ENIP 命令码、CPF Identity Item、会话句柄与在途响应匹配 | cpppo `parser.py`/`client.py` 固定提交静态摘录 | 字段与流程逐点引上游文件 |
| 控制器层 | `Vendor ID`/`Product Name`/`Revision`/`State`、EDS 与固件差异 | [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md) 只读识别思路 + 设备铭牌 | 现场逐台核对，不从默认值推断 |
| 工程站层 | Studio 5000 进程、`.ACD` 文件 ACL/备份、CIP 项目传输源地址 | Windows 文件与进程审计（写卡时核对字段名） | 与工单及维护窗口对齐 |
| 目录与审计层 | FactoryTalk Directory 账户/策略、FactoryTalk Audit 变更记录 | 厂商当前版本导出的策略与审计 CSV（写卡时核对事件 ID） | 仅机制分工，不写死事件编号 |

## 3. 检测观测与核对清单

- 网络信号：44818/tcp 的 `RegisterSession`（0x0065）、`UnregisterSession`（0x0066）、`SendRRData`（0x006f）与 `Forward Open`；44818/udp 或 tcp 的 `ListIdentity`（0x0063）；`enip.status` 非 0 的失败响应；`enip.session_handle` 与 `sender_context` 在同一会话内的单调性；非工程站网段/非工程站主机发起的 CIP 程序下载或文件上传类服务。
- 可核对字段：`enip.command`、`enip.status`、`enip.session_handle`、`enip.CIP.register.protocol_version`、`enip.CIP.list_identity.CPF.item[0].identity_object.{vendor_id,device_type,product_code,revision,status,serial_number,product_name,state}`；抓包过滤与字段路径见 [EtherNetIP.md](../工控协议命令卡/EtherNetIP.md) 与 [tshark读取](../../协议命令卡/tshark读取.md)，Suricata 侧字段见 [ENIP与CIP字段](../../../检测响应/网络入侵检测/Suricata官方手册/本地阅读/章节/规则语法/ENIP与CIP字段.md)。
- 主机与目录信号（写卡时核对具体字段名）：FactoryTalk Audit 中策略/账户/权限变更记录；FactoryTalk Directory 的计算机账户与网络账户新增；Windows 安全日志中工程站登录与 `.ACD` 所在目录的写/删除审计；Studio 5000 进程启停与工程文件哈希变化。
- 误报边界：计划内检修窗口的工程站下载、在线编辑、固件升级与 `ListIdentity` 资产清点会产生同类 CIP 流量；FactoryTalk 目录复制、策略下发与管理员账户变更在变更窗口内属正常；`ListIdentity` 无认证但本身只返回身份信息，不等同于写入或停机；会话异常结束也可能由网络抖动而非攻击造成。
| 观测面 | 优先信号 | 日志/事件字段口径 | 主要误报边界 |
| --- | --- | --- | --- |
| 网络发现 | 44818/udp 或 tcp `ListIdentity`（0x0063） | `enip.command`、`enip.CIP.list_identity.CPF.item[0].identity_object.*` | 资产盘点、网管扫描，只读不写 |
| 会话与显式消息 | `RegisterSession`（0x0065）后 `SendRRData`（0x006f）非工程站来源 | `enip.status`、`enip.session_handle`、`sender_context` | 正常 HMI/SCADA 轮询、维修笔记本接入 |
| 隐式 I/O | `Forward Open` 来源与 `O_T.connection_ID` 变化 | 抓包字段按现场解析器核对（写卡时核对） | 控制器重启、网络切换重建连接 |
| 目录与审计 | 策略/账户/计算机账户变更 | FactoryTalk Audit 事件 ID 与列名写卡时核对 | 变更窗口内的管理员操作 |
| 工程文件 | `.ACD` 新建/覆盖/版本库提交 | Windows 文件审计与 EDR 事件写卡时核对 | 常规备份、版本归档与工程发布 |

- 核对顺序：先以 `vendor_id`/`product_name`/`revision` 确认设备型号与固件，再核对会话源地址是否属于已登记工程站，最后与工单及 FactoryTalk Audit 时间线对齐；无现场策略导出时不下「未授权下载」结论。
- ATT&CK ID：写卡时核对（本页只提供机制层字段与日志口径，不强行绑定 technique ID）。

## 4. 来源与许可

- 来源：cpppo（Hard Consulting Corporation / Dominion Research & Development Corp.，<https://github.com/pjkundert/cpppo>），库内 [上游原文/cpppo/](上游原文/cpppo/)；固定提交 `88b20c22c9fed40cc19ef8e8d88534906348f06a`（`master` 浅克隆，无 tag）；取得 2026-12-24；许可 GPL-3.0-or-later OR LicenseRef-Cpppo-Commercial（见 [LICENSE](上游原文/cpppo/LICENSE)）。**独立归档，不并入自写 MIT 内容**。
- 未取得的上游原文：Rockwell Studio 5000 / Logix 5000 / FactoryTalk 官方手册、`.ACD` 文件格式与 FactoryTalk Audit 事件定义，闭源商业软件与受限分发，未抓取、未复制；相关字段均标「写卡时核对」，不伪造条款号、事件 ID 或权限名。
- 自写正文：项目补写，MIT 许可；适用条件：仅静态摘录 cpppo 的 CIP 封装与 Identity 字段用于离线学习与检测字段设计，不编译、不运行 cpppo 客户端、不连接真实罗克韦尔设备或 FactoryTalk 目录服务；平台层权限与审计结论以现场版本手册及导出的策略/审计文件为准。
- 证据状态：文档核对。
