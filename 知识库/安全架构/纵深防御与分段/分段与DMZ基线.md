# 纵深防御与分段：DMZ、微隔离与东西向 ACL 基线检查卡

适用系统与版本：NIST SP 800-125B（虚拟化/云环境的虚拟网络安全架构，版本与状态以 NIST 现行发布核对）、NIST SP 800-41 Rev.1（防火墙策略）、CIS Controls v8 控制 12/13；命令覆盖 Linux nftables/iptables、`ss`、Windows PowerShell `Get-NetFirewallRule` 与 `netsh` ｜ 权限与前提：只读查看防火墙规则与监听套接字（Linux 规则列出通常需 `root` 或 `CAP_NET_ADMIN` 读取权限；Windows 需本地管理员读取全部规则）；旁路观测需已在授权网段的 TAP/SPAN 或主机探针 ｜ 完整命令：见 `## 完整命令`（规则导出、监听检查、旁路日志核对） ｜ 预期输出或字段样例：分区允许矩阵条目、nftables/Windows 防火墙规则字段、`eve.json` 的 `event_type`/`src_ip`/`dest_ip`/`dest_port` ｜ 失败或空结果判据：规则集为空、`policy drop` 缺失、默认允许任意东西向流量、旁路无日志或权限不足时按“基线未达标”处理，不推断为“无横向移动” ｜ 对应事件与日志字段：Linux 内核/`<LOG_PATH>` 的 `[NFT]`/`[IPT]` 拒绝记录，Windows 防火墙 5152/5157、Sysmon 3、Suricata `eve.json`、NetFlow 字段；`<EVENT_ID>` 写卡时核对 ｜ 来源与许可：NIST SP 800-125B/800-41 Rev.1、CIS Controls v8 与库内防守检查命令卡（原文许可各从原出处；本卡项目补写，MIT）；取得 2026-12-24 ｜ 证据状态：静态摘录

本卡对应 `B-DEEP-165`，给出分层分区与东西向访问控制的可核对基线，并给出规则与旁路流量的静态检查命令。与 `B-AUDIT-25`（分段绕过检测）和 `R-AUDIT-36` 互补：本卡核对“策略应当是什么与当前配置是否相符”，绕过检测负责发现策略被绕过的异常路径。

## 适用系统与版本

- **分段层级**：按区域（Internet 边界 → DMZ → 应用区 → 数据区 → 管理区）与工作负载身份（主机/容器/服务账户）两级控制。DMZ 只放置对外必需服务，不存放内网凭据，不直接发起对数据区的管理连接。
- **NIST SP 800-125B 关注点**：虚拟/云网络中同一宿主机或同一 VPC 内的东西向流量不经过传统边界防火墙，需靠虚拟交换机、主机防火墙、微隔离策略与东西向遥测补齐；策略生命周期（准入、变更评审、过期回收）与策略验证同等重要。
- **基线原则**：默认拒绝（default deny）+ 白名单声明；管理口与业务口分离；禁止工作站到工作站直连；禁止 DMZ 到数据区直连；允许流须记录业务理由、端口、源/目的标签与负责人。
- **版本差异**：`nftables` 与 `iptables` 规则语法不通用；Windows `Get-NetFirewallRule` 在 Windows Server 2012 R2 之后可用，`netsh advfirewall` 用于交叉核对；云安全组/NACL/网络策略字段名以各云 CLI 输出为准。

## 权限与前提

- Linux 读取完整规则集需 `root` 或相应能力；只读执行，不加载、不刷新任何规则。
- Windows 在提升的 PowerShell 中执行只读 `Get-NetFirewallRule` / `netsh` 查询。
- 旁路观测前提是已在授权网段部署 TAP/SPAN 或主机探针，且 `<LOG_PATH>` 指向本地只读副本；不主动扫描或探测未授权网段。
- 占位符：`<HOSTNAME>`、`<DMZ_SUBNET>`、`<APP_SUBNET>`、`<DATA_SUBNET>`、`<MGMT_SUBNET>`、`<TARGET_IP>`、`<LOG_PATH>`、`<RULE_PATH>`、`<EVENT_ID>`。示例地址仅用 `192.0.2.0/24`、`198.51.100.0/24`、`203.0.113.0/24`。

## 分区与东西向 ACL 基线

下表为静态基线模板（CIDR 与端口按实际资产清单替换）：

| 源区 | 目的区 | 默认动作 | 允许示例 | 禁止项与观测重点 |
| --- | --- | --- | --- | --- |
| Internet | DMZ | deny | TCP 443 至反向代理 `<DMZ_SUBNET>`；TCP 80 仅作跳转 | 禁止直连应用区/数据区；观测 SYN 洪泛与非常规端口 |
| DMZ | 应用区 | deny | TCP 443/8080 至指定服务标签，记录业务单号 | 禁止 DMZ 访问管理口与数据库端口（如 3389/22/5432） |
| 应用区 | 数据区 | deny | 仅应用服务身份 + 指定数据库端口（如 5432/3306） | 禁止任意主机段到数据区；观测连接源与进程身份 |
| 工作站区 | 工作站区 | deny | 无（管理下发走管理区） | 阻断横向 SMB/RDP/WinRM；记录被拒连接用于横向移动检测 |
| 管理区 | 全部区 | deny | 仅堡垒机/PAM 到指定管理端口（22/3389/5985） | 禁止业务区反向发起管理区连接；与管理审计卡联动 |
| 任意区 | Internet | deny（按需） | 代理出网白名单，DNS 走解析服务器 | 观测 DMZ/数据区直连外部地址，防止隧道与外传 |

策略核对字段：每条允许规则应含 `rule_id`、`source_zone`、`dest_zone`、`protocol`、`dest_port`、`business_owner`、`review_date`、`evidence_ref`（变更单或工单号）。缺少 `business_owner` 或超过复核日期的允许规则标记为“待复核”。

## 完整命令

1. Linux 导出当前 nftables 规则集与监听端口（只读；`-a` 输出规则句柄便于与基线单比对）：

```bash
sudo nft -a list ruleset | tee <RULE_PATH>
ss -tulpen | head -n 40
```

若主机使用 iptables（`-S` 以可重载格式输出规则）：

```bash
sudo iptables -S | tee <RULE_PATH>
sudo ip6tables -S | tee <RULE_PATH>
```

2. Windows 查看已启用的入站规则摘要与默认入站动作（`Get-NetFirewallRule` 按方向和启用状态过滤；`netsh` 交叉核对默认策略）：

```powershell
Get-NetFirewallRule -Enabled True -Direction Inbound |
  Select-Object DisplayName, Action, Profile, RemoteAddress, RemotePort |
  Format-Table -AutoSize
netsh advfirewall show allprofiles state
```

3. 核对旁路观测日志中是否出现跨区连接字段（`jq` 从 `eve.json` 抽取流记录前若干条，仅作字段存在性核对）：

```bash
jq -c 'select(.event_type=="flow" or .event_type=="alert") | {ts,.src_ip,.dest_ip,.dest_port,.proto,.event_type}' <LOG_PATH> | head -n 20
```

4. 在规则文件中检查默认拒绝与东西向阻断是否存在（`grep -E` 只读匹配；命中为空表示基线未落地）：

```bash
grep -nE 'policy drop|counter drop|reject with' <RULE_PATH> | head -n 20
```

## 预期输出或字段样例

nftables 规则样例（合成值，不含真实资产）：

```text
table inet filter {
  chain forward {
    type filter hook forward priority 0; policy drop;
    ip saddr 198.51.100.0/24 ip daddr 203.0.113.10 tcp dport 443 accept # rule_id=DW-APP-001
    ip saddr 192.0.2.0/24 ip daddr 198.51.100.0/24 tcp dport 445 drop   # rule_id=EW-BLK-001
  }
}
```

旁路 `eve.json` 字段样例：

```json
{"event_type":"flow","src_ip":"198.51.100.20","dest_ip":"203.0.113.10","dest_port":443,"proto":"TCP"}
```

Windows 防火墙默认策略样例：`Domain Profile Settings: Firewall state: On`、`Inbound connections: Block`。

## 失败或空结果判据

| 现象 | 含义与下一步 |
| --- | --- |
| `nft -a list ruleset` 或 `iptables -S` 报权限拒绝 | 需提升权限或读取策略管理平台的只读导出；不得据此判定“无规则”。 |
| `chain forward` 的 `policy` 为 `accept` 且无末尾 `drop`/`reject` | 默认放行，基线未达标；补齐默认拒绝并先确认管理通道不会被自锁。 |
| 规则导出中无东西向阻断条目 | 工作站区/服务器区之间未限制；按分区矩阵补齐并走变更审批。 |
| Windows 默认入站为 `Allow` | 与基线冲突；先核对域/GPO 下发状态再调整。 |
| `jq` 无输出或 `<LOG_PATH>` 不存在 | 旁路探针未采集或日志路径/轮转不符；空结果表示“无观测证据”，不等于“无跨区流量”。 |
| 规则存在但与变更单不一致（规则漂移） | 按 `rule_id` 与责任人核对，纳入配置审计与定期复核。 |

## 对应事件与日志字段

| 来源 | 路径/通道占位符 | 字段 / `<EVENT_ID>` | 用途 |
| --- | --- | --- | --- |
| Linux 防火墙拒绝日志 | `/var/log/kern.log` 或 `<LOG_PATH>`，`[NFT]`/`[IPT]` 前缀 | `IN`、`OUT`、`SRC`、`DST`、`DPORT`、`PROTO` | 核对东西向被拒连接与基线命中 |
| Windows 防火墙 | `Security` 或 `<LOG_NAME>`，事件 5152（丢弃）、5157（阻止）；`<EVENT_ID>` 写卡时核对 | `SourceAddress`、`DestAddress`、`SourcePort`、`DestPort`、`Protocol`、`Direction` | 核对主机层阻断与策略漂移 |
| Sysmon | `Microsoft-Windows-Sysmon/Operational`，事件 3 | `SourceIp`、`DestinationIp`、`DestinationPort`、`Image`、`User` | 将跨区连接关联到进程与账户 |
| Suricata 旁路 | `<LOG_PATH>`（`eve.json`） | `event_type`、`src_ip`、`dest_ip`、`dest_port`、`proto`、`alert.signature_id` | 观测实际分区流量与策略外路径 |
| NetFlow/IPFIX 采集 | `<LOG_PATH>` | `src_ip`、`dst_ip`、`src_port`、`dst_port`、`protocol`、`bytes`、`packets` | 长期基线与异常东西向连接统计 |

## 来源与许可

- NIST SP 800-125B *Secure Virtual Network Architecture for Virtualized/Cloud Environments*（版本与发布状态以 `https://csrc.nist.gov/` 核对）；NIST SP 800-41 Rev.1 *Guidelines on Firewalls and Firewall Policy*（2009）。许可：美国政府作品，引用注明来源。
- CIS Controls v8（CIS，2021，控制 12 Network Infrastructure Management、控制 13 Network Monitoring and Defense），许可与使用条款以 `https://www.cisecurity.org/` 发布页为准。
- 库内关联：[Windows 防守检查命令卡](../../Windows/防守检查命令卡/README.md)、[Linux 防守检查命令卡](../../Linux/防守检查命令卡/README.md)、[字段与事件目录](../../检测响应/检测工程与证据/字段与事件/README.md)。
- 本卡基线模板、命令组合与判据为项目补写，MIT；取得 2026-12-24；仅用于已授权环境的只读核对，改动规则需单独变更审批与回滚方案。
