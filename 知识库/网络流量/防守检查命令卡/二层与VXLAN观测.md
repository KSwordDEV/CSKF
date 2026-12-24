# 二层与 VXLAN 观测（B-DEEP-085）

面向 BPDU 异常、CAM/MAC 漂移（MAC flapping）、LLDP/CDP 邻接突变、VTEP/VNI 变更与端口安全基线的只读观测与检测映射。细化 [路由协议与分段绕过检测](路由协议与分段绕过检测.md)（B-AUDIT-25）中二层分段绕过与横向越界部分；STP 保护配置与基线原理见 [VLAN 与 STP 保护机制](../网络基础设施攻击面/二层与叠加/VLAN与STP保护机制.md)。本卡命令只读，不学习/清除 MAC 表、不重启端口、不发送 LLDP/BPDU/VXLAN 探测包。

适用系统与版本：Cisco IOS / IOS-XE / NX-OS（Catalyst、Nexus 系列）、Juniper Junos、Linux 5.x/6.x 内核 bridge/vlan/vxlan 模块与 iproute2（`bridge`、`ip link`）、mstpd、lldpd（`lldpcli`） ｜ 权限与前提：网络设备只读查看账号（Cisco 只读 privilege/TACACS 角色、Junos `read-only` 登录类）；Linux 执行 `bridge fdb`、`ip -d link` 与查看端口计数通常无需 root（部分字段需 `CAP_NET_ADMIN`），`ss`/`journalctl` 完整读取需 root 或对应组权限；本卡只读核对假设交换机已启用 MAC 漂移日志、LLDP/CDP 邻居协议（及日志）与 NVE/EVPN 状态日志，或已有集中 Syslog 归档在 `<SYSLOG_PATH>` ｜ 完整命令：见 `## 完整命令`（Linux bridge/FDB/VXLAN/lldpd 只读命令、离线 pcap 过滤、Python 跨快照 MAC 漂移比对、Cisco/Junos 设备只读 CLI） ｜ 预期输出或字段样例：`bridge fdb show` 的 `<MAC> dev <IFACE> vlan <VID> master <BR> ...`、VXLAN 远端 FDB 条目含 `dst <VTEP_IP>`、`lldpcli show neighbors` 的 `ChassisID`/`PortID`/`SysName`/`TTL`/`MgmtIP`、Cisco `%SW_MATM-4-MACFLAP_NOTIF` 文本含 MAC、VLAN 与两个交替端口、端口安全 `Maximum MAC Addresses`/`Current MAC Addresses`/`Security Violation Count`、`show nve vni`/`show nve peers` 的 VNI 与 Peer VTEP IP ｜ 失败或空结果判据：无权限报 `Authorization failed`/`Operation not permitted`；Linux 桥未开 `vlan_filtering` 时 `bridge vlan show` 输出不能代表硬件 VLAN 隔离配置（需结合物理交换机配置）；`show mac address-table` 某时刻只看到单端口属瞬时快照，不能排除已发生的短时漂移（必须结合 Syslog MACFLAP 或多次快照对比）；`show lldp neighbors` 为空可能是端口禁用 LLDP 或 TTL 超时未收到帧，不等于物理链路无邻居；VXLAN 网络若无 EVPN 控制面则依赖泛洪学习，FDB 的 `dst` 分布与预期隧道清单需人工核对 ｜ 对应事件与日志字段：见 `## 对应事件与日志字段`（`%SW_MATM-4-MACFLAP_NOTIF`、BPDU Guard/Root Guard 日志、端口安全违例、NVE/EVPN 日志、LLDP TLV 字段、FDB/VTEP 字段、`<SYSLOG_PATH>`、`<EVENT_ID>`） ｜ 来源与许可：IEEE 802.1Q/802.1AB、RFC 7348（本地 HTML）、lldpd `lldp-tlv.h`（ISC）、iproute2 `bridge.8`/`ip-link.8.in`（GPLv2）、mstpd（GPLv2）、Cisco/Juniper 官方文档；自写 MIT；取得 2026-12-24 ｜ 证据状态：文档核对

## 适用系统与版本

- **MAC/CAM 表与漂移日志**：二层交换机通过帧的源 MAC 学习 FDB（CAM 表）条目。MAC 漂移指同一个 MAC 在同一个 VLAN/VNI 内短时间内在不同物理端口之间反复切换学习位置。Cisco IOS/IOS-XE 常见 Syslog mnemonic 为 `%SW_MATM-4-MACFLAP_NOTIF`；NX-OS 常见模块 `L2FM`（如 `%L2FM-...` MAC move/flap 类消息，具体 mnemonic 与严重级别随 NX-OS 版本核对）；Junos 在 Ethernet Switching / EVPN 中通过 MAC move 日志与告警（常见 `MAC` move 或 `Esw`/`l2ald` 消息，标签按版本核对）。ARP 漂移不等于 MAC 漂移：ARP 是三层 IP→MAC 映射变化（链路网关切换会改变网关 IP 对应 ARP，但二层 FDB 只关心 MAC→端口），两者交叉比对才能判断是网关切换还是二层欺骗。
- **LLDP 与 CDP 差异**：LLDP（IEEE 802.1AB）EtherType `0x88cc`，目的组播 MAC 在 lldpd 定义了三种邻接域（[lldp-tlv.h](../网络基础设施攻击面/二层与叠加/上游原文/lldpd/src/daemon/lldp-tlv.h)：`LLDP_ADDR_NEAREST_BRIDGE` = `01:80:c2:00:00:0e`、`LLDP_ADDR_NEAREST_NONTPMR_BRIDGE` = `01:80:c2:00:00:03`、`LLDP_ADDR_NEAREST_CUSTOMER_BRIDGE` = `01:80:c2:00:00:00`）。CDP 为 Cisco 私有协议（目的 MAC `01:00:0c:cc:cc:cc`，LLC/SNAP 封装，l2.py 与 `cdp.c` 有对应解析结构）。邻接基线应按 `(本端设备, 本端接口)` 存允许的 `(对端 Chassis ID, 对端 Port ID, 对端 System Name)` 白名单。
- **VXLAN 封装端口与隧道表项**：RFC 7348（本地 [RFC7348.html](../网络基础设施攻击面/二层与叠加/上游原文/文档/RFC7348.html)）指定 VXLAN UDP 目的端口 `4789`；Linux 内核早期 VXLAN 实现默认 `8472`，因此 Linux 自建隧道若未显式写 `dstport 4789` 抓包过滤会落空（同时核对本端 `ip -d link show type vxlan` 的 `dstport` 实际值）。Linux VXLAN FDB 中 `00:00:00:00:00:00 dev <VXLAN_IF> dst <VTEP_IP>` 表示发往该远端 VTEP 的泛洪/未知单播/BUM（Broadcast, Unknown unicast, Multicast）出口表项（配合 `bridge fdb show` 的 `dst` 字段核对）；具体内层 MAC 指向的远端 FDB 条目同样带 `dst <VTEP_IP>`。EVPN 控制面场景下 VNI、VTEP 和 MAC 移动以 BGP EVPN（UDP/TCP 179 上 BGP 会话承载 EVPN NLRI）通告为准，见 [VXLAN 与 EVPN 控制面机制](../网络基础设施攻击面/二层与叠加/VXLAN与EVPN控制面机制.md)。

## 权限与前提

- 只读边界：禁止执行 `clear mac address-table dynamic`、`clear vlan`、`clear lldp neighbors`、`shutdown`/`no shutdown`（接口）、`debug l2` 或修改 NVE/EVPN/VLAN 配置的命令。`clear mac` 会瞬时清空 CAM 表引发广播泛洪（短暂全网泛洪未知单播流量），属于具有网络扰动的操作，不在检查卡中提供。
- 基线资产数据：合法交换机 Chassis ID / 管理 IP 清单、接口级预期 LLDP/CDP 邻居映射表、VTEP 环回/源 IP 白名单、合法 VNI 与 VLAN 映射表、网关 MAC（含 VRRP/HSRP 虚拟 MAC 前缀，如 `00:00:0c:07:ac:*` HSRP、`00:00:5e:00:01:*` VRRP——虚拟 MAC 在主备切换时本身会合法换端口，必须单列白名单）。
- 占位符：`<IFACE>`、`<BR_NAME>`、`<VXLAN_IF>`、`<VLAN_ID>`、`<VNI>`、`<MAC>`、`<VTEP_IP>`、`<DEVICE_IP>`、`<TARGET_IP>`、`<PCAP_PATH>`、`<SNAP_DIR>`、`<SYSLOG_PATH>`、`<LOG_SSH_HOST>`。示例 MAC 用本地管理地址段或合成地址（如 `02:00:00:00:00:xx`），示例 IP 用文档网段。

## 完整命令

### 1. Linux 网桥、FDB、VLAN 与 VXLAN 只读检查

```bash
# 1.1 桥与端口标志（guard、root_block、state、learning、locked、mab 等）
bridge -d link show 2>&1
bridge vlan show 2>&1 | head -80

# 1.2 FDB/CAM 表（含 VXLAN 远端 dst 映射；过滤自学习 dynamic 与特定 VNI 网桥端口）
bridge fdb show 2>&1 | head -120
bridge fdb show brport <IFACE> 2>&1 | head -60
# 只看指向远端 VTEP 的条目（VXLAN 内层 MAC 对应的远端隧道 IP）
bridge fdb show dev <VXLAN_IF> 2>&1 | awk '$1 != "00:00:00:00:00:00" && /dst/ {print $1, $3, $NF}' | head -60

# 1.3 VXLAN 接口定义参数（确认 VNI `id`、目的端口 `dstport`、源地址 `local`/`srcport`、multicast group `group`、学习开关 `learning`）
ip -d link show type vxlan 2>&1
ip -s -d link show dev <VXLAN_IF> 2>&1 | head -50

# 1.4 本机 lldpd 邻居快照（lldpd 部署时；读取守护进程已缓存的邻居表，不主动发包）
lldpcli show neighbors summary 2>&1 || lldpctl 2>&1 | head -80
lldpcli show neighbors 2>&1 | head -100
```

参数就地说明：`bridge fdb show` 默认打印所有网桥端口的转发表项，带 `master` 字段的是桥管理面学到的端口关系，`dev <IFACE>` 过滤查看某物理口或 VXLAN 口；`ip -d link show type vxlan` 中 `-d`（`--details`）展开 `vxlan` 专有参数（`id` 即 VNI、`dstport` 为隧道目的 UDP 端口）。

### 2. 离线 pcap 观测（授权抓包文件，只读回放）

```bash
# 2.1 BPDU（标准组地址 01:80:c2:00:00:00 与 Cisco PVST+ 常用组播 MAC 01:00:0c:cc:cc:cc）及 VLAN 标签统计
tshark -r '<PCAP_PATH>' -Y "eth.dst == 01:80:c2:00:00:00 || eth.dst == 01:00:0c:cc:cc:cc" -c 30 2>&1
# LLDP 帧（EtherType 0x88cc）
tshark -r '<PCAP_PATH>' -Y "eth.type == 0x88cc" -T fields -e frame.time_utc -e eth.src -e lldp.chassis.id -e lldp.port.id -e lldp.system.name 2>&1 | head -40
# VXLAN 隧道（默认 UDP 4789，现场同时核对自定义 dstport）
tshark -r '<PCAP_PATH>' -Y "udp.dstport == 4789 || udp.srcport == 4789" -c 20 2>&1
```

参数说明：若 `-e lldp.chassis.id` 等字段名因 Wireshark 版本差异报错 `Some fields aren't valid`，去掉 `-T fields -e ...` 直接输出详情或运行 `tshark -G fields | grep lldp` 查本机字段注册名；VXLAN 抓包需抓在 VTEP 隧道外层链路（underlay）而非仅服务器网桥的虚拟接口内侧，否则只能看到解封装后的内层帧。

### 3. Python 跨快照 MAC 漂移比对（离线分析两份只读导出快照）

先在不同时刻（例如间隔 60–300 秒采集两次，或从历史监控快照导出）生成文本行 `<时间> <VLAN> <MAC> <端口>`，再运行下面脚本比对同一 `(vlan, mac)` 出现的不同端口。脚本不访问网络。

```bash
# 快照格式示例（合成数据）：
# 2026-12-24T03:00:00Z 10 0200000000a1 Gi0/1
# 2026-12-24T03:05:00Z 10 0200000000a1 Gi0/9
python3 - <<'EOF'
import collections
history = collections.defaultdict(list)
with open('<SNAP_DIR>/mac_snapshots.txt', encoding='utf-8') as f:
    for line in f:
        parts = line.split()
        if len(parts) < 4 or parts[0].startswith('#'):
            continue
        ts, vlan, mac, port = parts[:4]
        key = (vlan.lower(), mac.lower().replace(':', '').replace('.', ''))
        if not history[key] or history[key][-1][1] != port:
            history[key].append((ts, port))   # 仅记录端口发生变化的时间点，避免同一端口重复采样刷屏

for (vlan, mac), moves in sorted(history.items()):
    if len(moves) > 1:
        # 首跳是基线建立位置，后续每次端口变化计一次漂移
        print(f"vlan={vlan} mac={mac} changes={len(moves)-1} timeline={' -> '.join(f'{p}@{t}' for t,p in moves)}")
EOF
```

### 4. 网络设备只读 CLI

```cisco
! ===== Cisco IOS / IOS-XE =====
show mac address-table
show mac address-table vlan <VLAN_ID>
show mac address-table address <MAC>              ! 查某具体 MAC 当前落在哪个端口、条目类型（dynamic/static）
show mac address-table count                      ! CAM/FDB 表项总数，观察是否接近硬件表容量上限
show logging | include MACFLAP|SW_MATM|SPANTREE|PM-4-ERR_DISABLE|PORT_SECURITY|CDP|LLDP
show spanning-tree vlan <VLAN_ID>                 ! 结合根桥 ID 与端口角色排除环路/根漂移引起的 MAC 漂移
show spanning-tree interface <IFACE> detail
show lldp neighbors detail                        ! Chassis id、Port id、System Name、Management Addresses、Native VLAN 等 TLV
show cdp neighbors detail                         ! CDP Device ID、IP address、Platform、Port ID、Native VLAN
show port-security                                ! 端口安全 Maximum/Current MAC、Violation Count、Security Action
show port-security interface <IFACE>
show vlan id <VLAN_ID>                            ! 核对该 VLAN 下包含哪些端口，辅助定位跨 VLAN 泛洪来源
```

```cisco
! ===== Cisco NX-OS：VTEP / VNI / EVPN 观测（Nexus 9000 等平台，按版本命令可用性核对） =====
show nve peers                                    ! NVE peer（远端 VTEP IP）、Peer State、Up Time、Learned Mac/Host 计数
show nve vni                                      ! VNI、VLAN/BD 映射、VNI State（Up/Down）、类型与组播组
show nve vni <VNI>                                ! 指定 VNI 详细参数（peer 列表、multicast group 或 ingress replication 列表）
show mac address-table vlan <VLAN_ID>             ! 查看 MAC 是 dynamic 本地学到还是从 NVE 学到（NX-OS 表项会带 NVE/peer 标识或对应接口）
show l2route evpn mac all                         ! EVPN 学得的 MAC 路由及下一跳 VTEP（NX-OS 支持 l2route 的平台核对）
show bgp l2vpn evpn <VNI>                         ! EVPN RT-2 MAC 路由与 RT-5 前缀路由，核对下一跳与 route-target
show ip mroute                                    ! 若 VXLAN BUM 采用组播 underlay，核对组播组与 RPF 接口状态
show logging | include NVE|L2FM|EVPN|BGP|VXLAN
```

```text
# ===== Junos（按平台族核对具体 show 命令树） =====
show ethernet-switching table
show ethernet-switching mac-learning-log         # 部分 Junos 版本支持/命令名按平台核对；不可用则改用日志检索
show interfaces mac-database ...                 # 部分平台；通用替代：show ethernet-switching table extensive
show ethernet-switching vxlan-tunnel-end-point source   # VTEP 隧道端点与 VNI 列表（Junos 平台命令名按手册核对）
show bgp summary l2vpn evpn                      # EVPN BGP 会话（不支持该参数的 Junos 版本用 show bgp summary）
show lldp neighbors extensive
show log messages | match "L2ALD|l2ald|MAC|VTEP|EVPN|LLDP" | last 150
```

## 预期输出或字段样例

以下样例全部为合成数据：

1. **Cisco MACFLAP Syslog（合成）**：`%SW_MATM-4-MACFLAP_NOTIF: Host 0200.0000.00a1 in vlan 10 is flapping between port Gi1/0/5 and port Gi1/0/9`。关键字段：`mac=0200.0000.00a1`（统一解析为无分隔小写或标准冒号分隔，避免格式导致基线失配）、`vlan=10`、`port_a=Gi1/0/5`、`port_b=Gi1/0/9`。
2. **`bridge fdb show`（合成）**：
   ```text
   02:00:00:00:00:a1 dev eth2 vlan 10 master br10
   02:00:00:00:00:b2 dev vxlan100 master br10
   00:00:00:00:00:00 dev vxlan100 dst 192.0.2.22 via 192.0.2.10 self permanent
   02:00:00:00:00:b2 dev vxlan100 dst 192.0.2.22 master br10
   ```
   判读：`00:00:00:00:00:00 ... dst 192.0.2.22` 是到 VTEP `192.0.2.22` 的泛洪出口项（常见 flag 为 `self permanent`，属预期隧道端点清单核对对象）；内层 MAC `02:00:00:00:00:b2` 的远端学习项指向 `dst 192.0.2.22`，若同一内层 MAC 在不同时间指向不同 `dst` IP，即为 VTEP 级 MAC 位置漂移。
3. **LLDP 邻居字段样例（合成）**：`ChassisID: 00:11:22:33:44:55`、`PortID: TenGigabitEthernet1/0/24`、`SysName: sw-dist-a.example`、`TTL: 120`、`MgmtIP: 192.0.2.11`、`VLAN (dot1) PVID: 10`（`LLDP_TLV_DOT1_PVID` 对应的 PVID 通告值，若本端为 Access VLAN 20 而对端 PVID 报 10，说明端口 VLAN/Trunk 协商参数不一致）。lldp-tlv.h 对应 TLV 编号：`LLDP_TLV_CHASSIS_ID=1`、`LLDP_TLV_PORT_ID=2`、`LLDP_TLV_TTL=3`、`LLDP_TLV_SYSTEM_NAME=5`、`LLDP_TLV_SYSTEM_CAP=7`、`LLDP_TLV_MGMT_ADDR=8`、`LLDP_TLV_DOT1_PVID=1`（注意 Dot1 PVID 属于 OUI `00:80:c2` 组织私有 TLV 子类型 1，不是顶级 TLV Type=1，解析器必须先看 OUI 再读子类型）。
4. **`show port-security`（合成）**：`Port MaxSecureAddr CurrentAddr SecurityViolation Security Action` 表格行：`Gi1/0/5 2 2 3 Restrict`（`CurrentAddr=2` 正常，`SecurityViolation` 累计增长说明仍有超额 MAC 帧在打端口；`Security Action=Shutdown` 则对应端口已被关闭）。

## 失败或空结果判据

| 现象 | 原因排查 | 判读边界与下一步 |
| --- | --- | --- |
| Linux `bridge fdb show dev <VXLAN_IF>` 为空 | VXLAN 未配置 `learning`（使用静态/EVPN 下发 FDB 时 `learning` 关闭）；未收到内层流量触发学习；或接口处于 down | 检查 `ip -d link` 中 `learning` 标志与 `NOARP`/`UP` 状态；EVPN 场景查 EVPN MAC 表而不是只看内核学习 FDB |
| `tshark` 看不到 VLAN 标签或 VXLAN 头 | Linux 网卡 `tx-vlan-offload` / `rx-vlan-offload` 导致抓包点剥离标签（`ip-link.8.in` 对 `reorder_hdr` 的抓包提示）；或抓包位置在 VTEP 解封装之后 | 用 `ethtool -k <IFACE> | grep vlan` 核对硬件卸载，或改到物理上联镜像口抓包；不要把“没看到标签”当成“没有跨 VLAN” |
| `lldpcli` 报 socket 不存在或返回空 | 本机运行的是 `lldpd` 以外的实现、未启用、或 lldpd 的 `-c`/`-r` 配置禁用了某些 TLV 收发；交换机端口未开 LLDP | 用 `ps aux | grep lldpd` 和 `systemctl status lldpd`（只读）确认守护进程；设备侧用 `show lldp interface` 确认接口 LLDP 收发开关 |
| 有 MACFLAP 告警但查 `show mac address-table` 只有一个端口 | MAC 漂移是瞬时切换，命令执行那一刻 FDB 恰好已收敛到其中一个端口 | 用 Syslog 时间序列还原交替时间线，不要以瞬时快照否定历史漂移日志 |
| 某端口 Port Security 违例计数为 0，但怀疑越界接入 | `violation` 配置为 `protect` 时静默丢弃超额帧且部分版本不发 Syslog（但 `Violation Count` 计数器本身会增长）；若连计数器都不涨，说明来源 MAC 在允许列表内（如攻击者冒用已授权 MAC） | Port Security 只校验 MAC 地址字符串，**MAC 可被伪造**；MAC 白名单不能替代 802.1X 证书认证或 NAC（见 [NAC 与 802.1X 机制](../网络基础设施攻击面/企业架构与AAA/NAC与8021X机制.md)） |

## 对应事件与日志字段

### 1. 事件、字段与基线规则方向

日志路径与占位符：`<SYSLOG_PATH>`（集中 Syslog 文件或索引路径）、`<EVENT_ID>`（网络设备场景映射到厂商 Syslog mnemonic/事件标签，如 `SW_MATM-4-MACFLAP_NOTIF`）、`<NVE_INDEX>`（流/NVE 指标索引）。

| 观测主题 | `<EVENT_ID>` 与数据源 | 关键字段（统一解析命名建议） | 判据 / 基线规则方向 | 常见误报与调优 |
| --- | --- | --- | --- | --- |
| MAC/CAM 漂移 | Cisco `%SW_MATM-4-MACFLAP_NOTIF`（Syslog `<SYSLOG_PATH>`）、NX-OS `L2FM` MAC move 消息（mnemonic 按版本核对）、周期 FDB 快照 diff | `mac`（归一化后）、`vlan_id`（或 `vni`）、`old_port`、`new_port`（或交替两端口 `port_a`/`port_b`）、`device_ip`、`first_seen`/`last_seen` | ① 单 VLAN 非白名单 MAC 在 5 分钟内在 ≥2 个端口之间移动 `≥3` 次；② 移动涉及**跨接入口与上联 Trunk 口**（往往指向环路或上游二层桥接错误）；③ 网关 MAC/HSRP/VRRP 虚拟 MAC 出现在非预期端口（非已批准网关端口清单）——强信号 | 虚拟机 vMotion/实时迁移：合法迁移是单次或极低频切换后在新端口稳定，不会每几秒在固定两端口之间往复；无线终端漫游同理通常跨 AP 低频移动；将网关虚拟 MAC、无线控制器/漫游组 MAC、VM 迁移网段列入白名单或单独设阈值 |
| 单端口学习 MAC 数突增 | FDB 快照聚合或接口计数（按 `dev <IFACE>` 统计 FDB 行数） | `port`、`learned_mac_count`、`vlan_id`、`baseline_mean` | 接入端口学到的唯一 MAC 数在 10 分钟内从基线（如 2）激增至 `>20`（非授权小交换机/集线器下挂、MAC 泛洪流量或虚拟化桥接出口） | 办公室多口扩展坞、无线桥接 CPE、打印服务器 NAT/桥接、测试实验室下挂终端较多；按端口业务画像设不同 `max_expected_macs` |
| BPDU 异常 | BPDU Guard/Root Guard Syslog（见 [VLAN 与 STP 保护机制](../网络基础设施攻击面/二层与叠加/VLAN与STP保护机制.md)）、镜像口 `stp`/`eth.dst == 01:80:c2:00:00:00` 观测 | `interface`、`eth_src_mac`、`root_bridge_id`、`bridge_id`、`bpdu_type`、`tc_flag` | ① 非边缘设计端口收到源 MAC 不在交换机资产清单中的 BPDU；② 根桥 Bridge ID 非白名单；③ 非边缘口 TC 置位 BPDU 频率突增（TC 风暴，常与 MAC 漂移同时发生——**MAC 漂移 + Root 变更 + TC 突增三信号共现是二层环路的强组合判据**） | 新接入交换机未纳入 CMDB 白名单；根桥主备计划内切换（备根在白名单内） |
| LLDP/CDP 邻接突变 | `show lldp neighbors detail`/`show cdp neighbors detail` 周期快照 diff、`lldpd` 状态日志或 SNMP/NetFlow 拓扑资产清单 | `local_port`、`chassis_id`（`LLDP_TLV_CHASSIS_ID`）、`port_id`（`LLDP_TLV_PORT_ID`）、`system_name`（`LLDP_TLV_SYSTEM_NAME`）、`mgmt_addr`（`LLDP_TLV_MGMT_ADDR`）、`pvid_tlv`（`LLDP_TLV_DOT1_PVID`）、`ttl` | ① 某下联 Trunk 口对端 `ChassisID` 或 `System Name` 变为未登记设备（替换设备、私接交换机串到链路上，或伪造 LLDP 通告冒充上游设备）；② 本端 Access 口 `PVID` TLV 与对端通告或本端 VLAN 不一致；③ 同端口的邻接在短时间内反复出现/消失（TTL 超时抖动、链路不稳或 LLDP 被干扰） | 机房跳线调整、设备固件升级后 `System Name`/`Chassis ID`（若按 MAC 派生且改配了桥 MAC）改变、堆叠（Stack）成员变更导致堆叠 ID MAC 改变——维护工单窗口内核对；CDP 在非 Cisco 邻接上不会出现属正常 |
| VTEP / VNI 变更 | `show nve peers`/`show nve vni`、Linux `ip -d link show type vxlan` 与 `bridge fdb`、EVPN BGP 路由表、NVE syslog（mnemonic 按厂商核对） | `nve_interface`、`vni`、`vtep_local_ip`、`vtep_peer_ip`、`peer_state`（`Up`/`Down`）、`group_mcast`（BUM 组播组）或 ingress replication 列表、`mac_route_next_hop_vtep`、`vlan_bd_mapping` | ① 新出现的 `vtep_peer_ip` 不在授权 VTEP 白名单（未授权 VXLAN 隧道终结点接入 underlay 网络）；② 某 VNI 的远端 VTEP 集合数量突增/突减，或某 VTEP 承载的内层 MAC 数短时间异常膨胀；③ 内层同一 MAC/IP 的远端归属 VTEP 在多个 VTEP 间高频切换（EVPN MAC Mobility 序列号快速增长） | 扩容新增 VTEP 节点（CMDB/编排系统下发工单关联后排除）、EVPN 多归属（ESI）主备 DF 选举切换导致下一跳短暂变化、虚拟机迁移引起的合法 MAC Mobility；VXLAN 外层 UDP 无加密时被动伪造风险需结合 underlay ACL（仅允许 VTEP 网段互访 UDP `<VXLAN_PORT>`）缓解 |
| 端口安全基线 | 配置审计（B-DEEP-081）与 `show port-security` 快照 | `port_security_enabled`、`maximum_mac`、`violation_mode`（protect/restrict/shutdown）、`violation_count`、`sticky_mac_count`、`aging_time` | ① 非豁免 Trunk 口被配成 `port-security maximum 1`（上联口会立即撞限或不断 restrict 丢下游合法流量）；② 接入边缘口未启用端口安全且属于高风险区域（自助区/访客区/VPN 汇聚交换机）；③ 违例计数在固定周期内匀速增长但端口一直 `restrict`（保护动作生效但源头问题未处置） | 专用打印机/工业终端多 MAC、语音+数据 VLAN 组合；`restrict` 与 `shutdown` 告警分级（`shutdown` 导致中断应高优告警） |

### 2. Sigma 规则模板与 KQL 查询

规则 1：Cisco MAC 漂移 Syslog（原文匹配模式，兼容字段未拆分的管道）

```yaml
title: Layer 2 MAC Address Flapping on VLAN
id: 6a3c9d21-5f7e-4c8b-a291-3e4b5f6a7c82
status: experimental
description: Detects MAC address flapping notifications between switch ports, indicating possible L2 loops or MAC impersonation.
logsource:
    product: cisco
detection:
    selection:
        message|contains:
            - '%SW_MATM-4-MACFLAP_NOTIF'
            - 'MACFLAP'
    condition: selection
falsepositives:
    - 服务器虚拟机热迁移瞬间产生的一次性 MAC 切换（短暂触发 1 条，不会在固定两端口间高频往复）
    - 网络运维正常拔插跳线或链路切换冗余测试窗口
level: medium
tags:
    - attack.network
```

注：部署时建议在日志接入管道先用正则把 `MAC` 与两端端口拆出为字段，再用下方 KQL 做“高频往复”过滤以压掉单次迁移误报。

KQL（10 分钟内同一 MAC+VLAN 出现 ≥4 条 MACFLAP 日志才报警；表名 `Syslog`、正文字段 `Message` 按现场替换）：

```kusto
Syslog
| where TimeGenerated > ago(10m)
| where Message contains "MACFLAP"
| extend mac = tolower(extract(@'Host\s+([0-9a-fA-F\.:\-]+)\s+', 1, Message))
| extend vlan = extract(@'vlan\s+(\d+)', 1, Message)
| summarize flap_events = count(), first_t = min(TimeGenerated), last_t = max(TimeGenerated) by mac, vlan, Computer
| where flap_events >= 4 and mac != ""
| extend duration_sec = datetime_diff('second', last_t, first_t)
| where duration_sec <= 600
| project Computer, mac, vlan, flap_events, first_t, last_t
```

KQL 排除项调优建议：上联链路聚合（EtherChannel/LACP）物理口在未正确绑定成 bundle 前各自学习到同一 MAC 是典型根因——发现告警同时伴随端口物理 UP/DOWN 或 LACP 协商失败日志时，先合并排查 LACP 配置错误，再下“MAC 欺骗”结论。

## 来源与许可

- 来源：lldpd 项目固定归档文件，库内 [lldp-tlv.h](../网络基础设施攻击面/二层与叠加/上游原文/lldpd/src/daemon/lldp-tlv.h)、[lldp.c](../网络基础设施攻击面/二层与叠加/上游原文/lldpd/src/daemon/protocols/lldp.c)、[cdp.c](../网络基础设施攻击面/二层与叠加/上游原文/lldpd/src/daemon/protocols/cdp.c)、[LICENSE](../网络基础设施攻击面/二层与叠加/上游原文/lldpd/LICENSE)；许可 ISC（与库内 [上游原文 README](../网络基础设施攻击面/二层与叠加/上游原文/README.md) 登记一致）；TLV 编号、组播 MAC 常量均静态对照该文件。取得时间：2026-12-24。
- 来源：IETF RFC 7348（Virtual eXtensible Local Area Network (VXLAN): A Framework for Overlaying Virtualized Layer 2 Networks over Layer 3 Networks，https://www.rfc-editor.org/rfc/rfc7348.html ），库内副本 [RFC7348.html](../网络基础设施攻击面/二层与叠加/上游原文/文档/RFC7348.html)；版本 RFC 7348；许可 IETF 文档版权条款；取得时间 2026-12-24。VXLAN 与 EVPN 路由类型机制参阅库内 [VXLAN 与 EVPN 控制面机制](../网络基础设施攻击面/二层与叠加/VXLAN与EVPN控制面机制.md)（R-DEEP-111）。
- 来源：iproute2 固定 tag `v7.4.0`（提交 `dd6815bf8b7754c2199c7fd40186f7daa7ebbd2c`），库内 [bridge.8](../网络基础设施攻击面/二层与叠加/上游原文/iproute2/man/man8/bridge.8) 与 [ip-link.8.in](../网络基础设施攻击面/二层与叠加/上游原文/iproute2/man/man8/ip-link.8.in)；许可 GPLv2（[COPYING](../网络基础设施攻击面/二层与叠加/上游原文/iproute2/COPYING)），独立归档不并入自写 MIT 内容。取得时间：2026-12-24。
- 来源：Cisco IOS/IOS-XE LAN Switching Configuration Guide（MAC Address Table / MAC Move Notification）、NX-OS Interfaces Configuration Guide（NVE / VXLAN / VXLAN EVPN，https://www.cisco.com/ ）；Juniper Junos Ethernet Switching and EVPN-VXLAN User Guides（https://www.juniper.net/documentation/ ）；Linux kernel bridge 文档与 lldpd 手册（https://lldpd.github.io/ ）。厂商文档版权归原厂商；命令与 syslog mnemonic 因平台/版本不同需按 `show logging` 实际样本核对。取得时间：2026-12-24。
- 适用条件：仅用于已授权交换机、Linux 网桥/VXLAN 主机与既有日志/离线抓包文件的只读检查；不在生产设备执行清 MAC、端口重启、发送 BPDU/LLDP 或触发 EVPN 路由变更。相邻机制参考 [MPLS、SRv6 与链路发现协议](../网络基础设施攻击面/二层与叠加/MPLS_SRv6与链路发现协议.md)（R-DEEP-112，LLDP/CDP 字段拆解）。
- 本卡正文、脚本与规则模板为项目原创补写，许可 MIT。示例 MAC、VLAN、VNI、IP 均为合成值或文档网段。

## 证据状态

证据状态：文档核对
