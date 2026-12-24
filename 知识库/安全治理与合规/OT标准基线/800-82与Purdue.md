# NIST SP 800-82 Rev.3 控制项与 Purdue 层级对照基线

适用系统与版本：NIST SP 800-82 Rev.3（2023-09）OT 安全控制框架与 PERA/Purdue 分层（L0–L5 及工业 DMZ 3.5）合规核对；核对主机 PowerShell 5.1/7.x 或 Linux Python 3.9+ ｜ 权限与前提：只读分析已导出的网络拓扑、VLAN/VRF 表、工业防火墙 ACL CSV 与系统配置核查结果；不连接生产 PLC/RTU，不改网络配置 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-034`。与 [IEC62443条款表](IEC62443条款表.md)（区域/管道与 SL/FR）互链互补；现场生产纵深防御基线见 [纵深防御基线](../../网络流量/IoT与OT安全/防守检查卡/纵深防御基线.md)，SIS 独立网络对照见 [变更与隔离基线](../../网络流量/IoT与OT安全/SIS安全仪表/变更与隔离基线.md)。

## 适用系统与版本

- 标准版本：NIST SP 800-82 Rev. 3《Guide to Operational Technology (OT) Security》，2023 年 9 月发布（Rev.3 相比 Rev.2 将标题与范围从传统 ICS 扩展为更广义 OT，并与 NIST Cybersecurity Framework 2.0 的六大职能 Govern / Identify / Protect / Detect / Respond / Recover 对齐；具体章节号与附录对照以官方 PDF 核对）。
- 控制项引用口径：SP 800-82 Rev.3 的安全控制引用关联 NIST SP 800-53 Rev.5（Security and Privacy Controls for Information Systems and Organizations）的控制族与编号，并结合 OT 可用性/实时性/工艺安全约束说明调整（例如 OT 补丁测试验证、白名单替代传统防病毒扫描、设备认证在老旧 PLC 上的兼容边界）。下表列出的 `AC-4`、`SC-7`、`AU-2` 等为 SP 800-53 Rev.5 标准控制编号，括号内注明其在 800-82 OT 语境下的落地差异，不伪造 800-82 独有的「章节内条款号」。
- Purdue 参考模型（PERA）层级：本卡采用工业界常见的 L0–L5 + L3.5 工业 DMZ 表述（不同资料对 L4/L5 合并方式不同，映射时以现场架构定义为准）：
  - L0（物理过程层）：现场传感器、执行器、调节阀、变送器、马达/泵的物理过程接口。
  - L1（基本控制层）：PLC、RTU、DCS 控制器、SIS 逻辑求解器、CNC、智能 I/O（典型协议 Modbus TCP、EtherNet/IP、S7comm、PROFINET）。
  - L2（区域监督控制层）：HMI/SCADA 监控工作站、DCS 操作员站、Supervisory PLC/Controller（监控与操作指令下发）。
  - L3（厂级生产运营层）：Historian/实时数据库、MES/MOM（制造执行/生产运营管理）、批处理调度、厂内报警与工程组态管理服务器。
  - L3.5（工业 DMZ，IDMZ）：跨 IT/OT 边界的缓冲与代理区，放置 OT DMZ 历史库镜像/数据代理、Jump Host/远程接入网关、补丁中转/杀毒中继、文件摆渡/安全传输网关、工业防火墙策略集中点。注意：**L3.5 不是原始 PERA 模型正式层级编号，而是工业纵深防御参考架构中的工程惯例写法**，本卡明确标出以免误引标准。
  - L4/L5（企业业务与决策层）：ERP（SAP 等）、供应链/物流计划、企业办公邮件与 Web、企业管理网与外部协作云。部分 PERA 图示将业务计划与物流分为 L4、企业层归为 L5，也有资料统称 L4，本卡合记为 L4/L5。

## 权限与前提

- 只读核对，禁止对控制层设备发探测包；所有命令处理离线导出的防火墙策略 CSV、VLAN 表与拓扑节点 CSV。
- 占位符：`<FW_RULES_CSV>`（列：`rule_id,src_ip,dst_ip,src_zone,dst_zone,port,proto,service,action`）、`<ASSET_LAYER_CSV>`（列：`asset_id,ip,purdue_level,zone_id,asset_type`）、`<LOG_PATH>`、`<EVENT_ID>`。
- 示例地址仅使用 RFC 5737 文档网段（`192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`）作为占位示例（生产中 OT 常见私网段不在这里写真实厂站地址）。

## 完整命令

### 1. Purdue 层级 ↔ NIST SP 800-82 / 800-53 控制项与合规核对点对照

| Purdue 层级 | 典型资产与通信 | 推荐边界/管道位置 | 对应 NIST SP 800-53 Rev.5 代表控制项（800-82 OT 语境） | 800-82 核心关注与合规核对判据 |
| --- | --- | --- | --- | --- |
| L0（现场仪表/执行器） | 4–20 mA、HART、Foundation Fieldbus、传感器/阀门 | 现场机柜与物理环境，通常不直接上 IP 控制网 | `PE-3` 物理访问控制、`PE-6` 物理监控（OT 物理防篡改）；`IA-3` 设备认证（适用于带 IP 的智能仪表） | 物理接线/端子箱防未授权改动、HART 回路过压与旁路铅封；智能仪表若上以太网，核对未鉴权写参数面 |
| L1（PLC/RTU/DCS/SIS 控制器） | Modbus TCP(502)、EtherNet/IP(44818)、S7comm(102)、DNP3(20000) | 按工艺单元划入独立 Zone，仅接受授权 L2 HMI / 维护 Jump Host 的 Conduit 访问 | `AC-4` 信息流强制（默认拒绝、按端口与方向白名单）、`SC-7` 边界保护、`IA-3` 设备鉴别（支持时启用，老旧 PLC 用网络层替代补偿） | PLC 仅对指定 HMI/工程站 IP 开放必要端口；禁止来自 L3 服务器或企业网直连读写；核对是否存在默认口令或出厂无鉴权串口/网口 |
| L2（HMI / 操作员站） | HMI 客户端、SCADA 监控软件、操作站本地账户与组态 | 控制区内部受控网段；对 L3 仅开放受控代理接口 | `AC-2`/`AC-3` 账户与访问执行、`AC-6` 最小权限（操作员/工程师角色分离）、`CM-3` 配置变更控制、`CM-6` 配置设置 | 操作员账户与工程组态账户分离；USB 外设白名单；HMI 画面写点（控制点）需审计与权限约束；禁用不必要通用 Windows 服务但先做兼容测试 |
| L3（Historian / MES / 运营服务器） | Historian 实时库、MES、OPC UA 服务器/网关、批次系统 | 厂级运营区，与 L2 控制器经边界防火墙收敛，向 L3.5 DMZ 单向/受控上行 | `AC-4` 信息流强制、`SC-7` 边界保护、`SI-4` 系统监控（OT 被动 IDS 覆盖 L2/L3 边界）、`AU-2`/`AU-6` 日志记录与审查、`SA-11`/`RA-5` 在 OT 中受控的漏洞评估（被动优先） | Historian 向上只读镜像到 DMZ，不把生产实时库直接暴露给办公网查询；OPC UA 禁用匿名与 None 安全策略（按客户端兼容性核对证书策略） |
| L3.5（工业 DMZ） | Jump Host、远程接入网关、DMZ Historian/数据代理、补丁中转与文件摆渡、OT 防火墙 | 位于企业 IT 与 OT 之间的独立边界区，双向分别终结会话，不做透明二层桥接 | `AC-17` 远程访问、`IA-2` 组织用户标识与鉴别（MFA）、`SC-7` 边界保护、`SC-8` 传输机密性与完整性（VPN/TLS）、`AU-12` 审计记录生成 | 企业侧只能访问 DMZ 代理/跳板机；任何从企业网直接穿透到 L1/L2 的路由/ACL 都属违规；远程会话按需临时开启并全程审计 |
| L4/L5（企业 ERP / 办公 / 云） | ERP、办公终端、邮件、外部供应商门户与 SaaS | 企业网区，与 OT 之间必须有工业 DMZ 隔离 | `AC-3` 访问执行、`SC-7` 边界保护、`SI-3` 恶意代码防护（IT 侧）、`IR-4` 事件处置（IT/OT 联动流程） | 严禁 ERP 服务器或办公终端直接连接 PLC 502/44818/102；企业 IT 主动漏洞扫描策略与 OT 隔离（不在未经评估下扫 L1 设备） |

跨层通用 OT 控制族（NIST SP 800-53 Rev.5 编号）：
- `CM`（配置管理）：`CM-3` 配置变更控制（MOC）、`CM-4` 变更影响分析（核对工艺停机与联锁影响）、`CM-8` 系统组件清单（OT 资产台账）。
- `CP`（应急计划/连续性）：`CP-9` 系统备份（离线/不可变备份、组态与固件包备份）、`CP-10` 系统恢复与重构（定期恢复演练与 RTO 对齐工艺要求）。
- `IR`（事件响应）：`IR-4` 事件处理（OT 安全事件与工艺异常联动分级，处置前确认「先保人身与联锁安全还是隔离网络」）。
- `SR`（供应链风险管理）与 `SA`（系统与服务获取）：第三方远程维护、固件更新包签名与供应链验证。

### 2. 离线核对脚本：检测绕过工业 DMZ 的跨层直达 ACL

```python
#!/usr/bin/env python3
# 用途：读取导出的防火墙策略 CSV 与资产层级 CSV，找出绕过 L3.5 DMZ 直达 L1/L2 的允许规则。
# 输入：环境变量或直接替换下方两个路径占位符；只读，不写原文件。
import csv

assets = {}  # ip -> (purdue_level, zone_id)
with open('<ASSET_LAYER_CSV>', newline='', encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        # 按完整 IPv4 地址精确匹配；若 CSV 用网段表示，则在此扩展 ipaddress 子网归属判断
        assets[r['ip'].strip()] = (r['purdue_level'].strip(), r['zone_id'].strip())

# 把 Purdue 标签归一为数字层级，兼容 "L1"、"1" 两种写法
def level_num(s):
    s = s.upper().lstrip('L')
    try:
        return float(s)
    except ValueError:
        return None

with open('<FW_RULES_CSV>', newline='', encoding='utf-8-sig') as f:
    for r in csv.DictReader(f):
        if r['action'].strip().lower() != 'allow':
            continue
        src = assets.get(r['src_ip'].strip())
        dst = assets.get(r['dst_ip'].strip())
        if not src or not dst:
            continue  # 未登记在资产表中的地址先归入未知资产核查，不在此猜测层级
        sl, _ = level_num(src[0]), None
        dl = level_num(dst[0])
        # 企业侧（>=4）直连控制层（<=2）且源/目的都不在 DMZ(3.5)：典型的跨层绕过
        if sl is not None and dl is not None and sl >= 4 and dl <= 2:
            print('DIRECT_ENTERPRISE_TO_CONTROL', r['rule_id'],
                  f"L{src[0]}({r['src_ip']}) -> L{dst[0]}({r['dst_ip']})",
                  r['port'], r['proto'])
```

Windows PowerShell 等价只读命令（直接从导出防火墙 CSV 中筛 `src_zone` 含 `IT` 且 `dst_zone` 为控制区或目的端口为工控常见端口的放行规则）：

```powershell
$industrialPorts = @(102, 502, 2404, 4840, 20000, 44818, 47808)
Import-Csv -Path '<FW_RULES_CSV>' |
    Where-Object {
        $_.action -eq 'allow' -and
        $_.src_zone -match '^(IT|CORP|L4|L5)' -and
        ($_.dst_zone -match '^(OT_L1|OT_L2|CONTROL)' -or [int]$_.port -in $industrialPorts)
    } |
    Select-Object rule_id, src_ip, dst_ip, src_zone, dst_zone, port, proto |
    Format-Table -AutoSize
```

参数就地说明：`Import-Csv` 按首行表头生成对象；`-in $industrialPorts` 判断目标端口是否属于常见工控端口（写精确端口命中，避免误把非工控服务同名端口一律报警）；`[int]$_.port` 要求 `port` 列是单个整数，若 CSV 含 `"80,443"` 多端口字符串需先 `-split ','` 展开再比较（已在失败分支说明）；Python 版用 `csv.DictReader` 处理带引号字段并用 `level_num` 归一层级标签。

## 预期输出或字段样例

合成示例：

```text
# Python 命中（表示存在企业层 L4/L5 直连控制层 L1/L2 的 ACL）
DIRECT_ENTERPRISE_TO_CONTROL ACL-2031 L4(198.51.100.30) -> L1(192.0.2.11) 502 tcp
DIRECT_ENTERPRISE_TO_CONTROL ACL-2098 L5(198.51.100.45) -> L2(192.0.2.22) 44818 tcp
```

```text
# PowerShell 输出表样例
rule_id  src_ip        dst_ip       src_zone dst_zone port  proto
-------  ------        ------       -------- -------- ----  -----
ACL-2031 198.51.100.30 192.0.2.11   L4       OT_L1    502   tcp
ACL-2098 198.51.100.45 192.0.2.22   L5       OT_L2    44818 tcp
```

判读要点：命中项说明 ACL 层面存在「企业区 -> 控制层」直达许可，需检查实际接口/VRF 路由是否同时可达（有时 ACL 允许但路由不通，属于「潜在暴露而非即时可达」，仍需清理冗余规则）；反之未命中也不能证明隔离有效——若源地址被 `any` 或 NAT 地址掩盖，需补充对 `any`/`0.0.0.0/0` 及 NAT 后源地址的检查（见 [IEC62443条款表](IEC62443条款表.md) 的宽规则核对）。

## 失败或空结果判据

- `Import-Csv` 后 `port` 为 `"502,44818"` 导致 `[int]` 转换报错（`Input string was not in a correct format`）：先把端口列 `-split ','` 后逐个 `Trim()` 转整数，或用 Python `csv` 按集合交集判断。
- 资产表用 CIDR 网段登记（如 `192.0.2.0/28`）而非单 IP：精确字典 `assets.get()` 会漏配所有规则，改用 Python `ipaddress.ip_address(ip) in ipaddress.ip_network(cidr)` 做网段归属判断（注意遍历重叠子网时取最长前缀匹配）。
- PowerShell 报 `[int] 无法转换 "any"`：规则端口为 `any` 本身就是高危放行信号，应单列为宽规则输出，不要用 `-ErrorAction SilentlyContinue` 静默吞掉后当作合规。
- 输出为空但现场确认存在跨层通信：可能是规则写在未导出的其他防火墙/路由器 VRF 实例上、二层 VLAN 未隔离（同一广播域内无需过三层 ACL）或资产 IP 台账过期；结合交换机 ARP/MAC 表与 [测绘与分区](../../网络流量/IoT与OT安全/工控协议命令卡/测绘与分区.md) 的被动会话统计核查。
- 版本差异：误把 Rev.2（2015）章节或控制映射套到 Rev.3（2023），或引用 NIST CSF 1.1 旧分类（缺 `Govern`）；核对文档封面版次与官方 PDF 页脚编号。

## 对应事件与日志字段

本卡为层级与控制项对照基线，现场持续验证依赖以下观测字段（`<LOG_PATH>` 为日志路径或 SIEM 数据源占位符，`<EVENT_ID>` 为 Windows 事件 ID 或 SIEM 自定义规则号）：

- 工业防火墙/边界 ACL 日志（`<LOG_PATH>`）：`timestamp`、`rule_id`、`src_zone`、`dst_zone`、`src_ip`、`dst_ip`、`src_port`、`dst_port`、`protocol`、`action`（permit/deny）、`bytes_sent`、`bytes_received`；与 `<ASSET_LAYER_CSV>` 的 `purdue_level`、`zone_id` 关联即可按层级统计异常跨层会话。
- Windows 网络与认证事件（`<EVENT_ID>`，仅在现场开启对应审核策略时存在）：
  - `5156`（WFP 允许连接）：`SourceAddress`、`DestAddress`、`DestPort`、`Protocol`（6=TCP、17=UDP）、`ProcessName`（关联是否由 HMI 软件或陌生进程发起）。
  - `5157`（WFP 阻止连接）：`SourceAddress`、`DestAddress`、`DestPort`、`FilterRTID`（被本机 Windows 防火墙拒绝的跨层访问尝试）。
  - `4624`（登录成功）：`TargetUserName`、`LogonType`（10=RDP 远程交互，3=网络登录）、`IpAddress`（用于核对远程接入是否来自 DMZ Jump Host，若 `IpAddress` 直接是 L4 办公 IP 即异常）。
  - `4625`（登录失败）：`TargetUserName`、`Status`/`SubStatus`（错误码含义以 Microsoft 官方文档核对）、`IpAddress`。
- OT 被动监测（Zeek/Suricata）观测字段：Zeek `conn.log`（`<LOG_PATH>` 指向 `conn.log` 或 JSONL）的 `id.orig_h`、`id.orig_p`、`id.resp_h`、`id.resp_p`、`service`、`conn_state`；Suricata `eve.json` 的 `event_type`、`alert.signature_id`、`app_proto`（详见 [开源OT解析与规则字段](../../网络流量/IoT与OT安全/被动监测/开源OT解析与规则字段.md)）。把会话端点映射到 Purdue 层级后，可观察「非 HMI 源对 L1 PLC 发起写功能」或「L4 终端与 L1 PLC 直接建联」。
- 误报与调优：组态备份服务器从 L3 拉取 PLC 配置备份属已设计的运维通道，需核对源是否为指定备份代理与端口（如厂商工程协议），不可因「非 HMI 访问 PLC」一刀切报警；Purdue 层级资产标签误标（如把 L3 Historian 标为 L1）会造成层级规则全部失真，变更资产网段或设备角色时必须同步更新 `<ASSET_LAYER_CSV>`。

## 来源与许可

- NIST SP 800-82 Rev. 3《Guide to Operational Technology (OT) Security》，Keith Stouffer, Michael Pease, CheeYee Tang 等（NIST），2023-09，官方出版页 <https://csrc.nist.gov/pubs/sp/800/82/r3/final>，PDF DOI <https://doi.org/10.6028/NIST.SP.800-82r3>。版本：Rev. 3（final）。许可：美国联邦政府出版物，依 17 U.S.C. § 105 通常属公共领域（使用 NIST 标识或署名须遵守 NIST 非背书与商标声明）。适用条件：作为 OT 安全风险管理与控制选型参考，非强制认证清单；具体控制裁剪须结合组织风险评估。取得时间：2026-12-24。
- NIST SP 800-53 Rev. 5《Security and Privacy Controls for Information Systems and Organizations》，<https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final>（控制编号如 `AC-4`、`SC-7`、`IA-2` 等按 SP 800-53r5 公开编号核对；具体控制增强项版本以 NIST CSRC 正式文本核对），NIST 公共领域，取得时间：2026-12-24。
- PERA / Purdue 参考模型层级概念：源于 Purdue Enterprise Reference Architecture（PERA）的工业分层实践，此处为通用层级归纳（L3.5 工业 DMZ 已注明为后续纵深防御工程惯例而非原始 PERA 正式层级号）；IEC 62443-3-2 Zone/Conduit 交叉参照见 [IEC62443条款表](IEC62443条款表.md)。
- 工具来源：Python 3 `csv`/`ipaddress` 文档（PSF License）、Microsoft PowerShell `Import-Csv` 文档（CC BY 4.0），取得时间：2026-12-24。
- 自写正文：项目补写，MIT 许可，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)；适用条件：仅用于离线 OT 架构与访问控制基线核对，不对生产网络执行主动扫描。

## 证据状态

证据状态：文档核对。SP 800-82 Rev.3 版本、标题、CSF 2.0 职能与 800-53r5 控制编号按 NIST 公开标准核对；核对脚本未在真实网络设备或生产防火墙上运行，未取得现场 ACL 实测结果。
