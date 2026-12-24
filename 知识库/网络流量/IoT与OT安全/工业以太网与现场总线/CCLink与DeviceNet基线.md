# CC-Link IE/CC-Link 与 DeviceNet 资产识别与异常基线

适用系统与版本：CC-Link IE（基于以太网的 Control/Field 网络）、CC-Link（RS-485 现场总线，最高 10 Mbps）、DeviceNet（CAN 2.0A，11 位标识符，125/250/500 kbps，最多 64 节点）；抓包工具 TShark 4.4+、Linux `candump`/SocketCAN 工具、CAN 分析仪 ｜ 权限与前提：仅限授权实验台/隔离镜像口与自有设备；被动抓包与只读统计，不发送 CAN 帧、不改波特率、不改站号/MAC ID、不接入生产总线 ｜ 完整命令：见「完整命令」，覆盖 CC-Link IE/以太网抓包统计、CAN 帧统计与总线错误计数 ｜ 预期输出或字段样例：以太网源 MAC/EtherType/帧率分布、VLAN、CAN ID 分布、DLC/数据、节点 MAC ID、总线错误计数、主从站轮询周期 ｜ 失败或空结果判据：镜像口未透传非 IP 帧、CAN 接口权限/位率不匹配、总线终端电阻/无流量、`candump` 格式差异会造成空输出或解析错误 ｜ 对应事件与日志字段：抓包 `frame.time_epoch`、`eth.src`、`eth.dst`、`eth.type`、`vlan.id`、`frame.len`；CAN 字段 `can.id`/CAN ID、DLC、data、interface；交换/PLC 诊断日志 `<LOG_PATH>`；占位符 `<PCAP_FILE>`、`<IFACE>`、`<CAN_IF>`、`<CAN_LOG>` ｜ 来源与许可：CLPA CC-Link IE/CC-Link 公开技术文档与规范摘要、ODVA DeviceNet/CIP 公开规范摘要、Linux SocketCAN/candump、Wireshark 文档、[工业以太网与现场总线/README.md](README.md)；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 适用范围与事实边界

- 适用对象：汽车/装备制造产线与过程现场常见的 CC-Link IE、CC-Link（RS-485）与 DeviceNet（CAN/CIP）网络，用于资产识别、帧频基线与异常观测。
- 规范文档为 CLPA/ODVA 版权文档，本页依据公开技术摘要、常见帧格式与抓包工具能力整理；帧格式位定义、厂商私有扩展、EtherType 具体取值、DeviceNet 组 ID 位划分与 CIP 对象属性表写卡时按持有规范与设备 EDS/手册核对，本页不虚构规范条款编号。
- CC-Link IE 与 CC-Link 是不同物理层与协议族：CC-Link IE 运行于以太网（周期/瞬态传输），CC-Link 运行于 RS-485 三线总线；DeviceNet 基于 CAN，应用层使用 CIP 对象模型。三者不能互相套用识别字段。
- 安全边界：仅用于授权实验台、隔离镜像口与离线抓包；只读分析，不向总线注入帧、不修改节点地址/波特率/主从站配置、不连接生产 PLC/驱动总线。

## 资产识别字段

| 网络/协议 | 物理层与标识 | 资产识别线索 | 异常观测方向 |
| --- | --- | --- | --- |
| CC-Link IE | 以太网（100 Mbps/1 Gbps，具体按系列核对）；周期通信与瞬态通信 | 站点/网络号、主站/本地站/远程站角色、MAC/IP 地址、EtherType、VLAN、周期数据区（RX/RY/RWr/RWw 等）工程映射 | 新增未登记主站/从站 MAC、EtherType；广播/多播/未知单播突增；周期帧间隔抖动或扫描周期变化；站点离线/重复站号；工程站接入异常 |
| CC-Link（RS-485） | 三线差分 RS-485；最高 10 Mbps（实际按线长/配置核对）；站号 1–64 | 主站、本地站、远程 I/O 站、远程设备站、智能设备站；站号、波特率、版本、站类型/点数（由 GX Works/工程配置与 CCD 文件核对） | 新站号出现/站号冲突、重复站号；轮询周期变化；CRC/帧错误、重试增加；总线负载或轮询停顿；工程站/编程口异常接入 |
| DeviceNet | CAN 2.0A 11 位标识符；125/250/500 kbps；节点 MAC ID 0–63；最多 64 节点 | 源/目的 MAC ID（由 11 位 CAN ID 分组解码，组 1/2/3/4 语义按规范核对）；重复 MAC ID 检查（claim）帧；CIP Identity Object（类 0x01）属性：Vendor ID、Device Type、Product Code、Revision、Serial Number、Status、Device Status | 新 MAC ID/未在 EDS/资产表登记的节点；重复 MAC ID claim；显式报文（explicit messaging）频率突增或非工程站对配置类对象访问；I/O 帧周期/生产消费连接异常；总线错误帧、错误计数增长、位率不匹配 |

- 常用 CIP 对象（DeviceNet 上常见，类号以规范/EDS 核对）：Identity `0x01`、Message Router `0x02`、DeviceNet `0x03`、Assembly `0x04`、Connection `0x05`、Connection Manager `0x06`、Parameter `0x0F`、Acknowledge Handler `0x2B`。
- DeviceNet 显式报文使用 CIP：注意常见的 `GetAttributeSingle`/`SetAttributeSingle` 等服务与配置对象访问；检测只记录访问方向与字段，不提供写属性调用步骤。
- CC-Link IE 的以太网帧可能是非 IP 的厂商协议帧；仅按 `ip.src`/`ip.dst` 盘点会漏掉纯二层通信，必须同时记录 `eth.src`、`eth.dst`、`eth.type` 与站号/工程配置。

## 网段与帧频基线

- 资产白名单：为每个网段建立基线清单——CC-Link IE 主/从站 MAC、VLAN、EtherType、站点角色；CC-Link 站号与站类型；DeviceNet 节点 MAC ID、Vendor/Product、速率；并记录工程站/编程口与允许接入的交换机端口。
- 帧频与周期：CC-Link IE 周期通信与 CC-Link 轮询具有稳定的扫描周期；DeviceNet 的 I/O 连接具有稳定生产/消费周期。以 1 秒/10 秒分桶统计每源帧率、每 CAN ID 帧率与 DLC 分布，偏离基线（如 ±50% 持续窗口）进入核查，阈值按现场实测确定。
- 总线健康：DeviceNet/CC-Link 错误帧、重试、离线重连、CRC/帧错误、BUS OFF/错误被动计数、bus load；异常增长可能来自终端电阻、线缆干扰、地址冲突或异常设备接入，需先排除物理层。
- 拓扑与时间：记录抓包点（镜像口/串口/CAN 接口）、时间同步方式与抓包时间；跨多个采集点需统一时间基准再对比。

## 完整命令

```bash
# 1) 以太网镜像口抓包（仅授权实验台/隔离网段，短时离线保存）
tshark -i <IFACE> -f "not arp and not (udp port 53)" -a duration:60 -w <PCAP_FILE>
# 若抓包未含目标非 IP 帧，可先看接口全部帧的 EtherType 分布（离线或已有 pcap）
tshark -r <PCAP_FILE> -T fields -e eth.src -e eth.dst -e eth.type | sort | uniq -c | sort -nr | head -30

# 2) CC-Link IE/以太网侧资产与帧率统计（不依赖 IP，先看二层分布）
tshark -r <PCAP_FILE> -q -z io,phs
tshark -r <PCAP_FILE> -T fields -e eth.src -e eth.type | sort | uniq -c | sort -nr | head -40
tshark -r <PCAP_FILE> -T fields -e vlan.id -e eth.src -e eth.dst -e eth.type | sort | uniq -c | sort -nr | head -40

# 3) 按源 MAC 统计每秒帧数（1 秒分桶；示例先筛出候选 EtherType 后再统计）
tshark -r <PCAP_FILE> -Y 'eth.src == <MAC>' -q -z io,stat,1
# 按源的总体帧数排序，找出突发来源
tshark -r <PCAP_FILE> -T fields -e eth.src | sort | uniq -c | sort -nr | head -20

# 4) 帧长度与广播/多播观察
tshark -r <PCAP_FILE> -Y 'eth.dst[0] & 1' -T fields -e frame.time_epoch -e eth.src -e eth.dst -e frame.len | head -30
tshark -r <PCAP_FILE> -T fields -e frame.len | sort -n | uniq -c | tail -20

# 5) DeviceNet/CAN 只读采集（Linux SocketCAN，先核对接口状态与位率；不发送帧、不改配置）
ip -details link show <CAN_IF>
ip -details -statistics link show <CAN_IF>
candump -L <CAN_IF> > <CAN_LOG> &  # 或定时采集：timeout 60 candump -L <CAN_IF> > <CAN_LOG>
sleep 60; kill %1 2>/dev/null || true

# 6) CAN 帧 ID 分布与速率统计（candump -L 行格式：(timestamp) can0 ID#DATA；按现场格式调整字段）
head -5 <CAN_LOG>
awk '{print $3}' <CAN_LOG> | sed 's/#.*//' | sort | uniq -c | sort -nr | head -30
# 每秒帧数（按时间戳整数秒分桶）
awk '{t=$1; gsub(/[()]/,"",t); sec=int(t); print sec}' <CAN_LOG> | sort | uniq -c | sort -nr | head -20
# 若使用 candump -td 或 SocketCAN 文本格式，先核对输出列再统计
```

```powershell
# 可选：Windows 工程站侧核对 CAN/USB 适配器与驱动/事件日志（只读）
Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=(Get-Date).AddHours(-24)} -MaxEvents 200 |
  Where-Object { $_.Message -match 'CAN|DeviceNet|CC-Link|USB' } | Select-Object TimeCreated, Id, ProviderName, Message
```

参数就地说明：`tshark -f` 为 BPF 抓包过滤（按现场保留非 IP 帧，不要把过滤设成仅 IP）；`-a duration:60` 定时停止；`-T fields` 输出二层字段，`sort | uniq -c` 统计分布；`ip -details -statistics link show` 读取 CAN 接口位率与错误计数（只读）；`candump -L` 输出可读日志格式；`awk '{print $3}'` 假设日志列为 `(ts) iface ID#DATA`，实际格式以 `head -5` 为准。

CAN 分析仪/Windows 侧导出 CSV 时，按工具文档核对时间列、通道、CAN ID、DLC 与数据列；若需 Wireshark 解析，先用工具导出 pcap 或 CAN 日志格式转换，再按 `tshark -G fields` 核对字段名（Wireshark 对 DeviceNet 的 CAN 应用层解析依赖捕获格式与解析器，写卡时核对）。

## 预期输出或字段样例

- 二层分布样例（合成）：

```text
2140  00:11:22:33:44:55  0x88b5
1820  00:11:22:33:44:66  0x88b5
90    00:11:22:33:44:77  0x0800
```

（`0x88b5`/`0x0800` 仅为示例值，实际 CC-Link IE 的 EtherType/MAC 以现场抓包与工程配置登记，不要照抄。）

- CAN 节点样例：`can0 201#0102...`（ID 与数据按 DeviceNet 11 位分组与 CIP 解析，示例值非真实设备）、节点 MAC ID 0–63 分布、`Vendor=<VENDOR_ID>`、`Product=<PRODUCT_CODE>`、`Revision=<REVISION>`。
- 帧率样例：I/O 周期约 `10 ms`（100 帧/秒）出现稳定周期；偏离到 `50 ms` 或每秒帧数突然减半/翻倍进入核查；错误计数样例：`rx_errors 0`、`tx_errors 0`、`bus_error 0`、`error_warning 0`（持续非零或 `error_passive`/`bus_off` 为异常）。
- 异常样例：已登记 24 个 DeviceNet 节点中出现新 MAC ID 或重复 MAC ID claim；CC-Link IE 出现新主站 MAC/EtherType；某源帧率在 10 秒内升至基线 5 倍并伴随广播帧增长。

## 失败或空结果判据

- `tshark -D` 无接口或抓包为空：镜像口/网卡选错、过滤器排除了非 IP 帧、交换机过滤未知 EtherType、目标不在授权网段；先核对镜像配置与接口状态，空抓包不证明无设备。
- `eth.type` 只有 `0x0800`（IPv4）而无其他：可能只抓到 IP 流量或镜像口未透传非 IP/组播帧；检查交换机镜像/端口 VLAN 配置与抓包过滤，不把 IP 结果当成 CC-Link IE 全貌。
- `candump: error: failed to open <CAN_IF>`：接口未创建、SocketCAN 模块未加载、权限不足或适配器未连接；只读检查 `ip link`/`dmesg`/`lsmod`，不随意启用或改写位率。
- `ip -details link show` 显示位率与总线不一致或错误计数很高：位率配置错误、终端电阻/线缆/接地问题；先物理层排查，不把错误帧归为攻击。
- `candump` 无帧：总线空闲、终端电阻/接线或通道选错、过滤器不匹配；空日志不等于无通信。
- `candump` 解析列错位/无 CAN ID 输出：不同参数输出格式不同（`-L`、`-td`、`-ta`）；用 `head -5 <CAN_LOG>` 确认列与实际格式后再统计。
- 帧率告警波动大：抓包点丢包、时钟抖动、工程站下载/启动阶段负载变化；用更长窗口与多次采集取基线。

## 对应事件与日志字段

- 以太网抓包：`frame.time_epoch`、`frame.len`、`eth.src`、`eth.dst`、`eth.type`、`vlan.id`、`ip.src`、`ip.dst`、`tcp.srcport`/`udp.srcport`（若有 IP 封装）；日志路径 `<PCAP_FILE>`、`<LOG_PATH>`。
- CAN/SocketCAN：接口名 `<CAN_IF>`、CAN ID（11 位）、DLC、数据字节、时间戳、错误计数（`rx_errors`、`tx_errors`、`bus_error`、`error_warning`、`error_passive`、`bus_off`）；日志文件 `<CAN_LOG>`。
- 设备/交换机/工程站日志：PLC 与远程站诊断（站号、离线/重连、CRC/超时）、交换机端口/镜像与 MAC 表、工程软件（GX Works/Sysmac Studio/DeviceNet 配置工具）操作与下载记录；日志路径 `<LOG_PATH>`。
- 规则方向：新 MAC/EtherType/站号/CAN MAC ID 不在资产白名单；帧率或广播/多播比例偏离基线；重复站号/MAC ID claim；错误帧或总线错误计数短时增长；显式报文访问配置对象频率异常或来自非工程站 IP/MAC。SIEM 规则可按交换机/PLC 日志建 Sigma/KQL 字段，网络侧先以离线脚本基线验证再考虑部署。
- ATT&CK ID：写卡时核对（本页聚焦资产识别与帧频基线，不强行映射）。

## 误报与调优

- 设备上电/下线、工程站连接下载、参数修改、远程 I/O 重连会带来新站号/帧率变化；纳入维护窗口、变更单与工程配置版本记录。
- CC-Link IE 冗余网络、镜像口同时抓主备链路、多个 VLAN 镜像会产生重复帧与双份帧率；按流/源去重并明确抓包点。
- DeviceNet 总线错误也可能由终端电阻、接地、线缆长度、电源压降等物理问题引起；不要把错误帧直接判为攻击，先按物理层排查记录。
- 不同厂商对 CC-Link IE 帧格式/站点参数的表达不同；基线须绑定设备型号、固件与工程配置（CCD/EDS/项目文件）版本。
- 生产总线不允许随意接入抓包设备；如无法镜像/采集，应记录证据缺口并采用工程站诊断记录与交换机计数作为补偿，不冒险带电接入。

## 来源与许可

- 来源 1：CC-Link Partner Association（CLPA）公开的 CC-Link IE 与 CC-Link 技术概述/选型资料（https://www.cc-link.org/）；具体帧格式与站点参数以 CLPA 规范与厂商手册核对；取得 2026-12-24；许可 CLPA 文档版权，仅作公开技术摘录与自写观测映射。
- 来源 2：ODVA DeviceNet 与 Common Industrial Protocol（CIP）公开规范摘要与 EDS 说明（https://www.odva.org/）；对象类号与服务按公开规范摘要列出，具体属性/服务代码写卡时按规范核对；取得 2026-12-24；许可 ODVA 规范版权，未复制正文。
- 来源 3：Linux SocketCAN 文档与 `candump` 手册（https://www.kernel.org/doc/html/latest/networking/can.html）、Wireshark/TShark 用户指南与字段清单（`tshark -G fields`）；版本以现场发行版为准；取得 2026-12-24；许可分别为 GPL/内核文档许可与 GPL-2.0-or-later。
- 来源 4：库内 [工业以太网与现场总线/README.md](README.md) 与同目录 PROFINET/EtherCAT/PROFIBUS/Modbus RTU/HART 对照文档；通用工控边界见 [OT检测.md](../工控协议命令卡/OT检测.md)、[安全边界.md](../工控协议命令卡/安全边界.md)。
- 自写正文：项目补写，MIT 许可；适用条件：仅用于授权实验台/隔离镜像口与离线抓包的资产识别和帧频基线核对；不向总线发送帧、不修改站号/波特率/MAC ID、不接入生产网络；字段与规范条款写卡时按持有文档复核。
- 证据状态：文档核对（命令与字段对照工具文档与公开规范摘要，未在真实总线或靶场执行）。
