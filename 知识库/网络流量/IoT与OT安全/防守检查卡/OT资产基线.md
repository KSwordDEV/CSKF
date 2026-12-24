# OT 资产清单与固件/配置基线检查

适用系统与版本：PLC、RTU、DCS 控制器、HMI/SCADA 工作站、工程站（EWS）、工业交换机、历史库服务器与网关的资产清单和固件/配置基线；核对主机 Linux（bash、`nmap` 7.x（可选低速只读）、`ip`、`awk`、`sort`、`comm`、`sha256sum`、Python 3.9+）或 Windows PowerShell 5.1/7.x（`Get-FileHash`、`Import-Csv`、`Compare-Object`） ｜ 权限与前提：仅对书面授权且已登记的资产清单 `<TARGET_LIST>` 做只读核对；禁止默认口令在线登录尝试、暴力破解、对 PLC 扫描高并发端口或写寄存器；`nmap -sS` 需 root/`CAP_NET_RAW` ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-038`，落实 B-HW-08 在 OT 场景的落点。B-HW-08 的固件与通用资产基线方法见 [资产基线](../../../固件检查卡/资产基线.md)；本卡补充 OT 专有字段（区域/Zone、Purdue 层级、安全关键等级、Modbus 单元 ID 范围、PLC 硬件/固件与程序哈希、默认口令台账状态与 SIS 独立性标签），并与 [商业平台字段核对](../被动监测/商业平台字段核对.md) 及 [纵深防御基线](纵深防御基线.md) 互链。

## 适用系统与版本

- 适用对象：OT 信息物理资产台账（CMDB/手工台账/被动平台导出）与现场可离线获取的固件版本、配置导出件、PLC 程序/组态归档。
- 资产清单必备字段（比通用 IT 资产多出的 OT 列）：

| 字段名（CSV 英文列名建议） | 含义与基线要求 | 示例（合成） |
| --- | --- | --- |
| `asset_id` | 全局唯一资产编号（不与 IP 绑定，IP 变更后编号不变） | `OT-PLC-0007` |
| `hostname` / `device_tag` | 主机名或现场设备位号（位号如 `<AREA>-PLC-<NN>`） | `<DEVICE_TAG_01>` |
| `ip` / `mac` | 主管理 IP（多网口单独建接口子表，不在一格塞逗号串）与 MAC | `192.0.2.31` / `02:00:5e:00:53:31` |
| `vendor` / `model` / `serial_number` | 制造商、型号与序列号（序列号按脱敏策略保存） | `<VENDOR_A>` / `SYNTH-S7-1500-LIKE` / `<SERIAL_PLACEHOLDER>` |
| `hardware_rev` / `firmware_version` | 硬件版本（订货号 MLFB/PN 或硬件修订版）与当前固件版本 | `HW_REV_PLACEHOLDER` / `2.9.4` |
| `asset_type` / `role` | PLC / RTU / HMI / EWS / Historian / Switch / Gateway / SIS | `PLC` |
| `zone_id` / `conduit_id` / `purdue_level` | 所属 IEC 62443 区域与管道 ID、Purdue 层级（见 [IEC62443条款表](../../../安全治理与合规/OT标准基线/IEC62443条款表.md)） | `ZONE_FLOOR_1` / `CONDUIT_L3_L2` / `L1` |
| `safety_domain` / `criticality` | 是否属于 SIS 安全仪表域（`SIS` 或 `BPCS`）及工艺关键等级（高/中/低） | `BPCS` / `HIGH` |
| `protocols` / `expected_ports` | 预期协议与监听端口白名单（格式如 `modbus:502,opcua:4840`） | `modbus:502,s7:102` |
| `modbus_unit_ids` | 串行桥接后允许被访问的 Unit ID 集合（未用桥接的直连 PLC 常为 0/1/255，按现场核对） | `1-4` |
| `program_or_config_sha256` | PLC 逻辑程序、HMI 画面工程、组态配置或固件包的 SHA-256（按发布版本记录的基线摘要） | `<SHA256_HEX_PLACEHOLDER>` |
| `default_cred_status` | 默认口令核查状态（**只取台账状态，不在线试口令**）：`CHANGED`（首登已改且周期轮换）/ `DISABLED`（默认账户已禁用）/ `NOT_APPLICABLE`（设备不支持认证）/ `OPEN_TICKET`（存在未闭环整改单）/ `UNKNOWN` | `CHANGED` |
| `credential_policy_ref` / `moc_ticket` | 凭据策略文件或密码保险柜（PAM）条目引用、批准该版本固件/配置的变更单号 | `PAM-ENTRY-<NN>` / `MOC-2026-0NNN` |
| `owner` / `last_verified_utc` / `evidence_source` | 资产责任人、最近一次核对时间（UTC）、证据来源（`passive`/`vendor_cli`/`manual_audit`/`imported`） | `<OWNER_ROLE>` / `2026-12-24T01:00:00Z` / `manual_audit` |

- 固件与配置基线分层：区分「固件版本基线」（经测试批准运行的固件版本白名单，允许同型号多版本并存但每个版本必须对应测试报告）、「配置基线」（端口、协议、访问控制与工程参数快照）和「程序逻辑基线」（PLC 源程序/下载块哈希或导出 XML 规范化后的摘要——PLC 编译二进制常含编译时间戳，两次编译相同源码哈希也不同，**逻辑比对优先用未编译导出源或厂商在线版本比较功能，不拿编译产物哈希差异直接判篡改**）。

## 权限与前提

- 被动与台账核对优先：先从交换机 ARP/MAC 表、DHCP 租约、工业防火墙日志或被动平台导出资产，再决定是否需要对授权清单内少量主机做低速 `nmap` 核对。
- `nmap` 主动探测安全边界：只针对 `<TARGET_LIST>` 中已确认型号与固件批准探测的设备；老旧 PLC/串口服务器禁用 `-sV` 侵入式探测或脚本（NSE）时改用端口状态扫描 `-sS`；严禁 `-sC`（默认脚本集含部分写/爆破脚本风险分类）或对生产 PLC 使用 `-T5` 高速扫描。本卡示例使用 `--version-light --max-rate 10 --max-retries 1 -T3` 低速配置，且必须事先获网络与工艺负责人批准。
- 默认口令核查边界：**不通过尝试用 `admin/admin` 等口令登录设备来验证**。正确核对材料为：设备投产验收记录中的首登改密签字、PAM/密码保险柜中的凭据代管记录、账户管理配置导出（如 Linux/HMI 的 `/etc/shadow` 状态或工程软件账户表离线导出）。禁止把真实密码哈希写入正式知识库或分享报告。
- 占位符：`<IFACE>`、`<TARGET_LIST>`（纯 IP 每行一个）、`<SCAN_XML>`、`<CURRENT_PORTS_CSV>`、`<BASELINE_PORTS_CSV>`、`<ASSET_CSV>`、`<EXPECTED_PORTS_CSV>`、`<LOG_PATH>`、`<EVENT_ID>`。

## 完整命令

```bash
# 1) 被动采集：查看指定授权接口的邻居缓存（IP、MAC、状态；只读本机内核邻居表，不主动发包）
ip neigh show dev '<IFACE>' | awk '$1 ~ /^[0-9.]+$/ && $3 != "" && $3 != "FAILED" {print $1, $3, $5}' | sort -u

# 2) 低速、仅授权清单内的端口与轻量版本核对（输出 XML 供离线解析；执行前确认已获批准）
#    -Pn 跳过 ping 主机发现（部分 OT 禁 ICMP 但对白名单端口响应），-sS TCP SYN 半开扫描（不完成应用握手），
#    --version-light 轻量服务版本匹配，--max-rate 10 限速每秒最多 10 个包，--max-retries 1 最多重传 1 次
sudo nmap -n -Pn -sS --version-light --max-rate 10 --max-retries 1 -T3 \
  -p 22,80,443,102,502,4840,44818,20000 \
  -iL '<TARGET_LIST>' -oX '<SCAN_XML>'

# 3) Python 解析 Nmap XML 生成端口基线行（列：ip,proto,port,service,product,version,extra_info）
python3 - <<'PY'
import csv, xml.etree.ElementTree as ET
root = ET.parse('<SCAN_XML>').getroot()
rows = []
for h in root.findall('host'):
    status = h.find('status')
    if status is not None and status.get('state') != 'up':
        continue  # 只保留扫描判为 up 的主机，避免把未响应主机写成开放端口
    ip = next((a.get('addr') for a in h.findall('address') if a.get('addrtype') == 'ipv4'), '')
    for p in h.findall('./ports/port'):
        if p.find('state') is None or p.find('state').get('state') != 'open':
            continue  # 只记录 open，不把 closed/filtered 混入基线
        s = p.find('service')
        rows.append([
            ip, p.get('protocol'), int(p.get('portid')),
            s.get('name', '') if s is not None else '',
            s.get('product', '') if s is not None else '',
            s.get('version', '') if s is not None else '',
            (s.get('extrainfo', '') if s is not None else '')
        ])
with open('<CURRENT_PORTS_CSV>', 'w', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    w.writerows(rows)
print('open_rows_written=', len(rows))
PY

# 4) 与已批准端口/协议基线比对（比较前三列 ip,proto,port，避免 banner 轻微措辞差异淹没端口差异）
python3 - <<'PY'
import csv
def load_ports(path):
    s = set()
    with open(path, newline='', encoding='utf-8-sig') as f:
        for r in csv.reader(f):
            if len(r) >= 3 and r[1] in ('tcp', 'udp'):
                s.add((r[0], r[1], r[2]))
    return s
cur = load_ports('<CURRENT_PORTS_CSV>')
base = load_ports('<BASELINE_PORTS_CSV>')
print('NEW_OPEN_PORTS (当前有、基线无):')
for item in sorted(cur - base):
    print('  ', ','.join(map(str, item)))
print('MISSING_EXPECTED_PORTS (基线有、当前未扫到):')
for item in sorted(base - cur):
    print('  ', ','.join(map(str, item)))
PY

# 5) 核对资产台账 CSV 中的基线必填项与默认口令状态（不做任何在线登录）
python3 - <<'PY'
import csv
required = ['asset_id', 'ip', 'vendor', 'model', 'firmware_version', 'zone_id', 'purdue_level', 'owner', 'default_cred_status']
allowed_status = {'CHANGED', 'DISABLED', 'NOT_APPLICABLE', 'OPEN_TICKET'}
seen_ids = {}
with open('<ASSET_CSV>', newline='', encoding='utf-8-sig') as f:
    for lineno, r in enumerate(csv.DictReader(f), start=2):
        problems = [k for k in required if not (r.get(k) or '').strip()]
        st = (r.get('default_cred_status') or '').strip().upper()
        if st not in allowed_status:
            # UNKNOWN 或空状态单独提示，不静默放行
            problems.append('default_cred_unverified(' + (st or 'EMPTY') + ')')
        elif st == 'OPEN_TICKET':
            problems.append('default_cred_open_ticket')
        aid = r.get('asset_id', '')
        if aid in seen_ids:
            problems.append(f'duplicate_asset_id_with_line_{seen_ids[aid]}')
        seen_ids[aid] = lineno
        if problems:
            print(f'line {lineno} asset={aid}: ' + ', '.join(problems))
PY
```

Windows PowerShell 对离线导出的固件/组态/配置文件副本做 SHA-256 基线比对（只读，不碰 PLC 在线内存）：

```powershell
# 对当前导出的配置副本目录生成哈希清单，并与批准基线清单比对（两 CSV 均含 RelativePath, Hash 两列）
$base = Import-Csv -Path '<BASELINE_HASH_CSV>'
$curr = Get-ChildItem -Path '<CURRENT_CONFIG_DIR>' -Recurse -File | ForEach-Object {
    [PSCustomObject]@{
        RelativePath = $_.FullName.Substring((Resolve-Path '<CURRENT_CONFIG_DIR>').Path.Length).TrimStart('\','/')
        Hash = (Get-FileHash -Path $_.FullName -Algorithm SHA256).Hash
    }
}
# Compare-Object 用 Hash 与相对路径联合做键（用 -Property 比较两属性差异）
Compare-Object -ReferenceObject $base -DifferenceObject $curr -Property RelativePath, Hash |
    Format-Table -AutoSize

# 台账中固件版本非批准白名单的资产筛出（$ApprovedVersions 按型号字典核对）
$ApprovedVersions = @('2.9.4', '3.1.0')
Import-Csv -Path '<ASSET_CSV>' |
    Where-Object { $_.model -eq 'SYNTH-PLC-A' -and $_.firmware_version -notin $ApprovedVersions } |
    Select-Object asset_id, ip, model, firmware_version, moc_ticket |
    Format-Table -AutoSize
```

参数就地说明：`nmap -n` 禁止反向 DNS 解析（避免扫描 OT 网段触发大量 PTR 查询或 DNS 超时），`-p` 显式列出要核对的端口而非默认 1000 端口（减少无关端口触碰 PLC 专有服务）；`Compare-Object -Property RelativePath,Hash` 同时比对路径与哈希——只比 `Hash` 会把同名不同路径的互换误判，只比 `RelativePath` 会漏掉内容改动；`.TrimStart('\','/')` 统一去掉相对路径开头的斜杠，保证两清单路径写法一致。

## 预期输出或字段样例

合成示例（文档网段 `192.0.2.0/24` 与占位固件值）：

```text
# ip neigh 样例
192.0.2.31 02:00:5e:00:53:31 REACHABLE

# nmap XML 解析结果提示
open_rows_written= 4

# 端口基线差异输出
NEW_OPEN_PORTS (当前有、基线无):
   192.0.2.31,tcp,80
MISSING_EXPECTED_PORTS (基线有、当前未扫到):
   192.0.2.32,tcp,502
```

```text
# 资产台账核对输出
line 4 asset=OT-PLC-0009: default_cred_unverified(UNKNOWN)
line 7 asset=OT-HMI-0012: default_cred_open_ticket
line 8 asset=OT-PLC-0007: duplicate_asset_id_with_line_3
```

```text
# PowerShell Compare-Object 哈希差异样例（SideIndicator <= 表示仅在基线，=> 表示仅在当前副本）
RelativePath                  Hash                                                             SideIndicator
------------                  ----                                                             -------------
logic\sif_main_export.xml     8C4A...（合成 64 位哈希前缀示意）                                  =>
logic\sif_main_export.xml     1B77...（合成 64 位哈希前缀示意）                                  <=

# 非白名单固件版本筛出样例
asset_id      ip           model         firmware_version moc_ticket
--------      --           -----         ---------------- ----------
OT-PLC-0015   192.0.2.45   SYNTH-PLC-A   2.7.0            <未关联变更单则此处为空>
```

判读要点：
- `NEW_OPEN_PORTS` 里的 `192.0.2.31,tcp,80` 说明 PLC 多了 HTTP 服务：查是否有未审批固件升级或误开启嵌入式 Web 管理页；若对应变更单号已批准且更新过基线，则属于台账滞后而非入侵。
- `MISSING_EXPECTED_PORTS` 出现 PLC 的 502/tcp 缺失时，**优先怀疑扫描被 ACL/源 IP 白名单阻断或限速丢包**（PLC 常配以太网访问白名单，分析主机不在白名单内），不要直接写成「PLC Modbus 服务已关闭」。
- `program_or_config_sha256` 变化与 `moc_ticket` 为空同时出现时风险最高：说明现场逻辑或配置偏离了已批准基线且无审批记录。

## 失败或空结果判据

- `nmap` 输出 `All 8 scanned ports on <TARGET_IP> are filtered` 或主机 `down`：可能因源 IP 不在设备访问控制列表（OT 常见）、VLAN ACL 限制、扫描主机未接对应网段或 PLC 已停机；下一步核对该接口的被动流量（Zeek `conn.log`、镜像抓包）与网管台账，不在未授权情况下换源 IP 或提高发包速率绕过。
- 权限报错 `Couldn't open a raw socket or eth handle ... Operation not permitted` / Windows 缺少 Npcap：当前用户无原始套接字权限或缺少抓包驱动；改用 TCP connect 扫描 `-sT`（更慢但仍只读）或纯被动数据，不用非正规提权手段绕过。
- `open_rows_written= 0` 但 `<SCAN_XML>` 文件大小正常：可能 `port` 的 `state` 全是 `filtered`/`closed` 或 XML 命名空间导致 `root.findall('host')` 找不到节点（标准 Nmap XML 无命名空间，若有人工加工加过命名空间需改 ElementTree 查找表达式）；先用 `grep -c '<port ' '<SCAN_XML>'` 确认 XML 里端口状态值。
- `ip neigh` 输出为空：Linux 分析机与目标网段隔着三层网关（不直连二层广播域），内核 ARP 表不会有目标 PLC 的 MAC；改从三层网关或核心交换机导出 ARP 表。
- 固件版本在被动或扫描结果里为空：Modbus/OPC UA 等服务横幅通常不含固件版本字符串（`product` 显示 `modbus` 或 `mbap?`），不是版本丢失；固件版本应从协议专用身份读取（ENIP ListIdentity 的 revision、BACnet ReadProperty `Firmware Revision` 属性、OPC UA `Read` 厂商版本节点或厂商官方工具）在授权条件下获取，本卡不执行这些主动读取命令（相关协议格式见 [EtherNetIP](../工控协议命令卡/EtherNetIP.md) 与 [BACnet](../工控协议命令卡/BACnet.md)）。
- 默认口令状态 `NOT_APPLICABLE` 被滥用：不少操作员把「懒得核查」的设备统一填 `NOT_APPLICABLE`；对带 Web/SSH/S7/OPC UA 工程管理面的设备不应填 `NOT_APPLICABLE`，必须核对是否有可用认证接口（管理面端口列表见 [PLC管理面](../工控协议命令卡/PLC管理面.md)）。

## 对应事件与日志字段

- 资产与固件基线审计台账（存为普通 CSV/Markdown 基线表，关联 SIEM 或工单系统）：`<EVENT_ID>` 在台账侧对应审计/基线核查批次 ID（如 `<BASELINE_BATCH_ID>`），核心字段 `asset_id`、`ip`、`mac`、`vendor`、`model`、`firmware_version`、`hardware_rev`、`zone_id`、`purdue_level`、`safety_domain`、`expected_ports`、`program_or_config_sha256`、`default_cred_status`、`owner`、`last_verified_utc`、`evidence_source`。核对时保存 `<ASSET_CSV>` 与 `<BASELINE_PORTS_CSV>` 的 SHA-256 摘要防篡改。
- 边界防火墙与工业协议会话日志（`<LOG_PATH>` 指向导出日志文件或 SIEM 索引；网络设备/Syslog 日志 `<EVENT_ID>` 无统一 Windows 数字 ID，可对应设备日志的 `event_id`/`rule_id`/`severity` 字段，写卡时核对设备字段名）：`src_ip`、`dst_ip`、`src_port`、`dst_port`、`protocol`、`app_proto`、`action`、`rule_id`、`session_start`、`bytes`；资产新开放端口可被「同 IP 不同 `dst_port` 的新会话」交叉验证（例如基线从未见过 `192.0.2.31` 在 80/tcp 有会话，突然有内网终端访问，可佐证新端口上线而非单纯基线漏登）。
- Windows HMI / 工程站事件（`<LOG_PATH>` 如 `Security.evtx` 或 SIEM 采集器路径，`<EVENT_ID>` 对应标准 Windows 事件 ID）：
  - `7045`（Service Control Manager：系统中安装/注册新服务，日志通道 `System`，字段 `ServiceName`、`ImagePath`、`ServiceType`、`StartType`、`AccountName`）：用于发现工程站或 HMI 被加装远控服务或异常驱动。
  - `4697`（Security：系统中安装了服务，需开启 Security System Extension 审核，字段 `ServiceName`、`ServiceFileName`、`ServiceAccount`；与 7045 功能重叠，按现场开启的一种查）。
  - `4688`（新进程创建，需开启进程创建审核；命令行字段 `CommandLine` 需另开启「审核进程创建命令行」策略）：字段 `NewProcessName`、`CommandLine`、`ParentProcessName`（部分 Windows 版本字段名为 `CreatorProcessName`/`ParentProcessName` 以 XML 实际键名为准）、`SubjectUserName`、`LogonId`。用于核对固件/组态更新窗口外是否出现工程软件、脚本或压缩包打包进程（如工程软件 `TwinCAT`/`Step7`/`WinCC` 进程名按现场实际核对）。
  - `4624`（账户登录成功）：`TargetUserName`、`LogonType`、`IpAddress`（核对是否从非白名单终端登录工程站；若为共享默认账户名，无法区分操作人，正说明默认/共享账户整改基线未落实）。
  - `4663` / `4657`（对象访问 / 注册表值修改，需专门配置 SACL/注册表审核，默认通常未开启）：字段 `ObjectName`、`AccessMask`（4663）或 `ObjectName`、`NewValue`（4657）。
- Zeek / Suricata 旁路发现（`<LOG_PATH>`）：Zeek `conn.log` 的 `id.orig_h`、`id.resp_h`、`id.resp_p`、`service`；Suricata `flow` 的 `app_proto` 与 `alert.signature_id`（字段细节见 [开源OT解析与规则字段](../被动监测/开源OT解析与规则字段.md)）。
- 误报与调优：工程师在批准窗口内做固件升级测试时，会产生大量新端口临时监听、进程启动与 PLC 重启断连（`conn_state` 如 `RSTO`/`RSTR`）；所有「新增端口/固件偏离」告警必须和时间窗内 `<MOC_TICKET_CSV>`（见 [变更与隔离基线](../SIS安全仪表/变更与隔离基线.md)）做自动抑制关联，但对抑制规则自身的创建和修改保留审计日志。

## 来源与许可

- NIST SP 800-82 Rev. 3《Guide to Operational Technology (OT) Security》，NIST，2023-09，<https://csrc.nist.gov/pubs/sp/800/82/r3/final>（OT 资产管理、配置管理与最小化暴露基线参考），公共领域出版物；取得时间 2026-12-24。
- NIST SP 800-53 Rev. 5 控制编号 `CM-8`（系统组件清单）、`CM-2`（基线配置）、`CM-3`（配置变更控制）、`IA-5`（鉴别凭据管理）、`SI-7`（软件/固件/信息完整性）参考 <https://csrc.nist.gov/pubs/sp/800/53/r5/upd1/final>，公共领域，取得时间 2026-12-24。
- IEC 62443-3-2:2016 与 IEC 62443-3-3:2013（资产分区、SR 1.5 鉴别凭据管理、SR 3.4 软件与信息完整性等对照），IEC Webstore <https://webstore.iec.ch/>，© IEC 付费标准（未复制正文，精确条款与 RE 写卡时核对）。
- Nmap 官方参考手册（`nmap` 7.x，参数 `-n`、`-Pn`、`-sS`、`-sT`、`--version-light`、`--max-rate`、`--max-retries`、`-T3`、`-iL`、`-oX`）：<https://nmap.org/book/man.html>，软件许可 NPSL/GPL-2.0+（手册版权归 Insecure.Com LLC，按引用规范标注来源）；Linux `ip-neigh(8)` 与 GNU coreutils 手册（GPL）；Microsoft `Get-FileHash`、`Compare-Object`、`Get-WinEvent` 文档（<https://learn.microsoft.com/powershell/>，CC BY 4.0）；Microsoft Windows 安全事件参考（`4624`/`4663`/`4688`/`4697`/`4657` 与 `7045` 说明页，<https://learn.microsoft.com/windows/security/threat-protection/auditing/> 及其事件参考子页，文档 CC BY 4.0）。均于 2026-12-24 核对。
- 适用条件：仅对已书面授权且登记在清单内的 OT 资产执行低速只读核查与离线文件比对；禁止默认口令在线测试、爆破、未授权 NSE 脚本或针对老旧 PLC 的高强度扫描。本文不含真实凭据哈希、真实主机序列号或真实厂站网络拓扑。
- 自写部分：项目补写，MIT 许可，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。命令参数、事件 ID 与 XML/CSV 字段按官方文档核对，脚本在语法与离线逻辑上按文档语义编写；未对真实 PLC、HMI 或 OT 网络执行 `nmap` 扫描、在线版本读取或凭据测试，未做靶场实测。
