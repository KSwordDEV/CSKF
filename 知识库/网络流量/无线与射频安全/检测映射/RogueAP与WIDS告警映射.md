# Rogue AP 与 WIDS/WIPS 告警字段及规则映射

适用系统与版本：企业 WIDS/WIPS（旁路被动无线 IDS/控制器 WIDS 模块）、开源 Kismet 被动告警与 Wireshark/tshark 离线 802.11 抓包核对；分析主机 Linux（bash、`tshark` 4.x、`awk`、`sort`、`jq`）或 PowerShell（对导出的告警 CSV/JSON 离线处理） ｜ 权限与前提：仅被动接收授权频段的无线帧或读取已有 pcap/告警导出文件；不开启 monitor 接口发包、不发送 Deauth/Disassoc、不执行射频 WIPS 主动遏制；捕获的邻近第三方 MAC/SSID 落盘与共享前须最小化或脱敏 ｜ 完整命令：见下文「完整命令」 ｜ 预期输出或字段样例：见下文「预期输出或字段样例」 ｜ 失败或空结果判据：见下文「失败或空结果判据」 ｜ 对应事件与日志字段：见下文「对应事件与日志字段」 ｜ 来源与许可：见文末「来源与许可」 ｜ 证据状态：文档核对

对应 BLUE-HANDOFF 条目 `B-DEEP-043`，合并落地 B-RF-01（airodump 扫描面）、B-RF-02（监听与信道观测面）与 B-RF-04（RADIUS/EAP 认证侧对照，字段详见 [8021X与RADIUS日志基线](../检测验证卡/8021X与RADIUS日志基线.md)）。机制、Kismet 源码级阈值与误报排除原理见 [WIDS_WIPS与RogueAP机制](../机制长文/WIDS_WIPS与RogueAP机制.md)，帧字段与指纹 IE 拆解见 [WiFi指纹与信道观测](../命令卡/无线命令卡/WiFi指纹与信道观测.md)，离线管理帧过滤模板见 [检测观测](../命令卡/无线命令卡/检测观测.md)。

## 适用系统与版本

- 概念区分（直接决定规则字段与误报，避免把几类不同问题混报成一个「Rogue AP」）：
  1. **未授权私接 AP（Rogue AP 狭义）**：未在企业无线控制器/台账登记、私自接在企业有线网或附近空口的 AP；判定主轴是「**资产授权状态 + 有线侧上联归属**」，与 SSID 是否像企业名无关。
  2. **Evil Twin（同名/仿冒接入点）**：SSID 与企业 SSID 相同或视觉近似（含同形异字符/尾随空格），BSSID 可能伪造为合法 BSSID 也可能用陌生 BSSID；判定主轴是「**SSID + BSSID 白名单偏离 + 加密能力/信道/RSSI/IE 指纹偏离 + 有线侧不在授权上联端口**」。
  3. **Karma / Mana（回应未广播 SSID、SSID 池、共享序列号计数器）**：多态诱连探测应答行为，判定主轴是协议行为计数与排除规则（库内 Kismet `phy_80211_karma.h` 静态核对结果见 [机制长文](../机制长文/WIDS_WIPS与RogueAP机制.md)）。
  4. **邻近合法第三方 WLAN（Neighbor AP）**：隔壁办公室、咖啡馆、运营商热点或邻座员工手机热点。它们的 SSID 可能恰好与企业 SSID 同名（如链锁品牌访客网）或信号较强，是**最大量的误报来源**——不能用「SSID 同名 + 有信号」直接判 Evil Twin。

## 权限与前提

- 纯被动与离线：`tshark` 命令全部使用 `-r <PCAP_FILE>` 读取已有抓包文件，不运行 `airmon-ng start`、不用 `-i` 实时抓包或改接口信道；射频采集的合规与接口准备见 [WiFi指纹与信道观测](../命令卡/无线命令卡/WiFi指纹与信道观测.md)（仅被动监听，无射频发射）。
- 输入文件与基线占位符：`<PCAP_FILE>`（授权离线 pcapng/pcap）、`<AUTH_BSSID_LIST>`（已授权 BSSID 白名单，每行一个小写冒号分隔 MAC 或前缀）、`<AUTH_SSID_LIST>`（已授权企业 SSID 文本列表）、`<WIDS_EXPORT_JSONL>`（WIDS/控制器导出的 JSONL 告警）、`<WIDS_CSV>`（导出的告警 CSV）、`<RULE_PATH>`（Sigma 规则文件路径占位符）、`<LOG_PATH>`、`<EVENT_ID>`。
- 小注意：BSSID 白名单若按 OUI 前缀放行，必须确认企业 AP 厂商是否与其它产品线共用芯片 OUI，且注意 AP 多 SSID 虚拟 BSSID 的派生规律（常见相邻最后一个十六进制位递增、或由控制器统一生成 `xx:xx:xx:xx:xx:00/01/02`），不宜只按 24 位厂商 OUI 粗放放行而不核对后端地址或型号位。

## 完整命令

### 1. 字段映射总表（规则字段 ↔ tshark 802.11 字段 ↔ WIDS/SIEM 常见逻辑字段）

tshark 字段名均已在本库上游 Wireshark 源码或已核对卡片（[WiFi指纹与信道观测](../命令卡/无线命令卡/WiFi指纹与信道观测.md)、[WIDS_WIPS与RogueAP机制](../机制长文/WIDS_WIPS与RogueAP机制.md)、[检测观测](../命令卡/无线命令卡/检测观测.md)）中验证：

| 逻辑字段（本卡 Sigma 使用） | 含义与数据来源 | tshark 显示过滤/提取字段（已核对） | WIDS / SIEM 常见导出字段名（写卡时核对具体厂商映射） | 判读注意 |
| --- | --- | --- | --- | --- |
| `bssid` | 接入点 48 位 MAC（Beacon 源地址/BSSID 字段） | `wlan.bssid`（另可提取厂商解析名 `wlan.oui_resolved` 与 OUI 整数 `wlan.bssid.oui`） | `bssid`、`ap_mac`、`source_bssid`、`wlan.bssid` | 显示过滤器比较时写小写冒号格式如 `wlan.bssid == 02:00:5e:00:53:01`（不加引号或加引号均可，MAC 解析按冒号格式）；JSON/CSV 导出保留大小写需归一 |
| `ssid` | 网络名称（注意 tshark 默认 `-T fields` 输出十六进制字节串而非明文） | `wlan.ssid`（十六进制字符串输出，例 `4c6162` 对应 `Lab`；过滤比较可直接写字符串如 `wlan.ssid == "Lab"`） | `ssid`、`essid`、`network_name` | 隐藏 SSID 时 Beacon 的 SSID IE 可能长度为 0 或全空格（Kismet 忽略逻辑：`ssid_len == 0` 或全空格直接跳过池统计），不能当攻击特征 |
| `channel` | 信道号：区分「射频物理捕获信道」与「Beacon DS 参数声明信道」 | `wlan_radio.channel`（radiotap 上报接收信道，抓包格式无 radiotap 头时为空）、`wlan.ds.current_channel`（Beacon DS IE 声明）、`wlan.ht.info.primarychannel`（HT 主信道） | `channel`、`chan`、`radio_channel`、`ds_channel` | 两个信道字段不一致常因跳频/邻道泄漏或抓包卡错信道造成，不一定是伪造，先看传感器当时锁定信道 |
| `rssi_dbm` | 接收信号强度（单位 dBm，负值越大越接近 0 表示信号越强，如 `-45` 强于 `-78`） | `wlan_radio.signal_dbm`（`FT_INT8`，radiotap 字段，来自抓包网卡驱动，非帧内字段） | `rssi`、`signal_strength`、`snr`（注意 SNR 信噪比单位也是 dB 但定义不同，不可与 RSSI 混算） | 单点 RSSI 不能换算精确距离；不同传感器天线/增益未校准前不要跨传感器比 RSSI 绝对值（原理见 [机制长文](../机制长文/WIDS_WIPS与RogueAP机制.md) 第五节） |
| `frame_type` / `frame_subtype` | 802.11 帧类型/子类型 | `wlan.fc.type_subtype`（`0x0008`=Beacon、`0x0005`=Probe Response、`0x0004`=Probe Request、`0x000b`=Authentication、`0x0000`=Association Request、`0x0001`=Association Response、`0x000a`=Disassociation、`0x000c`=Deauthentication） | `frame_subtype`、`frame_type`、`sub_type`（厂商常直接写字符串 `Deauthentication` 或 `beacon`） | 各厂商对子类型命名不统一：规则条件里同时兼容数值和名称或统一在采集端归一 |
| `reason_code` | Deauth/Disassoc 或响应中的 Reason Code（16 位整数） | `wlan.fixed.reason_code`（例如 `7` 常为 Class 3 frame received from nonassociated STA，`2` 常为 previous authentication no longer valid；具体枚举值用 `tshark -G values` 核对，规则尽量只把 reason_code 作展示字段而不硬写阈值） | `reason_code`、`reason`、`deauth_reason` | Reason Code 数值解释来自标准枚举，正常漫游/省电模式切换（如 `ps`/`bss_transition` 特定 reason）也会出现非 0 reason，不要单凭某 reason_code 判攻击 |
| `assoc_status_code` | 关联请求/响应中的 Status Code（关联失败判据） | 关联响应子类型 `0x0001` 的状态码字段在 Wireshark 为 `wlan.fixed.status_code`（写卡时用 `tshark -G fields | grep status_code` 核对本机字段名，常见 `0` 为成功，`15`/`12`/`1` 等为常见拒绝码，具体含义以 IEEE 802.11 标准核对） | `status_code`、`assoc_status`、`auth_result`、`association_status` | 关联失败也可能是 PMF 配置不匹配（如 AP 强制 PMF `mfpr=1` 而旧客户端不支持）、信号弱导致超时或带宽/密码套件不匹配，必须结合失败客户端分布看是否集中在一批旧设备 |
| `oui` / `oui_resolved` | BSSID 前 24 位组织唯一标识符或解析厂商名 | `wlan.bssid.oui`（整数）、`wlan.oui_resolved`（内置 manuf 表解析字符串）、Vendor IE 的 `wlan.tag.oui` 与 `wlan.tag.vendor.oui.type`（厂商自定义 IE OUI 与设备 MAC OUI 是两回事） | `oui`、`vendor`、`mac_vendor`、`manufacturer` | 本地管理位 MAC（首字节第 2 低位为 1，如 `02:xx`、`06:xx`、虚拟 AP/随机化 BSSID）解析为空的或映射为随机厂商；同芯片方案多品牌共用 OUI 不能单独当指纹铁证 |
| `mfpc` / `mfpr` / `akm` / `privacy` | PMF 能力/强制位、AKM 列表与 Privacy 加密位（加密降级识别） | `wlan.rsn.capabilities.mfpc`、`wlan.rsn.capabilities.mfpr`、`wlan.rsn.akms.type`、`wlan.fixed.capabilities.privacy` | `pmf_capable`、`pmf_required`、`encryption`/`akm`、`auth_mode` | 对应 Kismet `CRYPTODROP`/`ADVCRYPTCHANGE`：原本加密 SSID 突然宣告开放（`privacy=0` 且无 RSN）或 PMF 位从强制变可选，配合非授权 BSSID 是 Evil Twin 降级强信号 |
| `beacon_interval` / `ie_tags` | Beacon 周期（单位 TU，常见约 100 TU 但允许抖动）与标签序列 | `wlan.fixed.beacon`（Beacon Interval）、`wlan.tag.number`（多值逗号分隔） | `beacon_interval`、`ie_tags`/`beacon_ies`（若 WIDS 导出） | 同 SSID 下 BSSID 不同且 IE 顺序/厂商私有 IE 组成差异明显，可作为硬件指纹不同的辅助佐证 |

### 2. 离线 pcap 字段提取与 Rogue/Evil Twin 基线核对命令

```bash
# 1) 提取 Beacon(0x0008) 与 Probe Response(0x0005) 的关键基线字段（按 BSSID+SSID 去重看首次与末次帧号及观测帧数）
tshark -r '<PCAP_FILE>' -Y 'wlan.fc.type_subtype == 0x0008 || wlan.fc.type_subtype == 0x0005' \
  -T fields -e wlan.bssid -e wlan.bssid.oui -e wlan.oui_resolved -e wlan.ssid -e wlan.ds.current_channel \
  -e wlan_radio.channel -e wlan_radio.signal_dbm -e wlan.fixed.beacon -e wlan.fixed.capabilities.privacy \
  -e wlan.rsn.akms.type -e wlan.rsn.capabilities.mfpc -e wlan.rsn.capabilities.mfpr \
  > beacon_probe_fields.tsv

# 用 awk 按 BSSID+SSID 汇总：每个组合出现帧数、RSSI 最大值与最小值（tshark 输出 $1 是冒号 MAC）
awk -F'\t' 'NF>=12 {
  key=$1" "$4
  cnt[key]++
  r=$7+0
  if (!(key in maxr) || r>maxr[key]) maxr[key]=r
  if (!(key in minr) || r<minr[key]) minr[key]=r
  mfpr[key]=$12
}
END { for (k in cnt) printf "%s frames=%d rssi_max=%d rssi_min=%d mfpr=%s\n", k, cnt[k], maxr[k], minr[k], mfpr[k] }
' beacon_probe_fields.tsv | sort -k2 | head -n 40
# 注：上面 awk 假定 wlan.ssid 列（第 4 列）本身无内嵌制表符（十六进制串不会含 \t），输出只含 MAC、SSID hex 与统计值，
# 比直接打印明文 SSID 更适合脱敏汇总。

# 2) 提取 Deauthentication(0x000c) 与 Disassociation(0x000a)，看来源 MAC 是否伪造合法 AP、Protected 位与 reason_code
tshark -r '<PCAP_FILE>' -Y 'wlan.fc.type_subtype == 0x000c || wlan.fc.type_subtype == 0x000a' \
  -T fields -e frame.number -e wlan.sa -e wlan.bssid -e wlan.da -e wlan.fc.type_subtype -e wlan.fc.protected -e wlan.fixed.reason_code \
  | awk -F'\t' '{c[$2" -> "$4" subtype="$5" protected="$6" reason="$7]++} END {for (k in c) print c[k], k}' | sort -nr | head -n 30

# 3) 查找「同 SSID（hex）对应多个 BSSID」的组合（可能是企业多 AP 正常部署，也可能是 Evil Twin，需叠加白名单核对）
awk -F'\t' 'NF>=4 && $4!="" {map[$4]=map[$4] " " $1; b[$4" "$1]=1} END {
  for (s in map) {
    # 用子数组统计不同 BSSID 数
    n=0; for (pair in b) { split(pair, a, " "); if (a[1]==s) n++ }
    if (n > 3) print "SSID_HEX=" s, "distinct_bssids=" n, "bssid_list=" map[s]
  }
}' beacon_probe_fields.tsv | head -n 20

# 4) 关联响应（子类型 0x0001）结果核对：提取 wlan.fixed.status_code（先确认本机字段存在，不存在时用 -V 看 Status code）
tshark -r '<PCAP_FILE>' -Y 'wlan.fc.type_subtype == 0x0001' -T fields -e frame.time -e wlan.bssid -e wlan.da -e wlan.fixed.status_code 2>/dev/null | head -n 40

# 5) 与授权 BSSID 清单对比：找出抓包里所有出现过的 Beacon BSSID 中不在授权文件里的（区分大小写先统一小写）
tr 'A-Z' 'a-z' < '<AUTH_BSSID_LIST>' | sort -u > auth_bssids_lower.txt
awk -F'\t' 'NR==FNR {ok[$1]=1; next} ($1 ~ /^[0-9a-f:]{17}$/ && !($1 in ok)) {print $1}' auth_bssids_lower.txt beacon_probe_fields.tsv \
  | sort | uniq -c | sort -nr | head -n 30
# 说明：awk 第一个文件是授权清单，第二个文件每行第 1 列为 BSSID；把未出现在授权集合的 BSSID 及出现帧数打印出来。
# 注意这也会包含邻近第三方 AP 的 BSSID，所以只用于与「企业 SSID 交集」过滤后进一步研判，不可直接全量告警！
```

对「企业同名 SSID 但未授权 BSSID」做精确交集过滤（Python 比 awk 二维字符串关联更清晰、兼容多 SSID 字节转义）：

```python
#!/usr/bin/env python3
# 用途：从 beacon_probe_fields.tsv 中筛出 SSID 属于企业授权 SSID 列表、但 BSSID 不在授权 BSSID 列表的观测组合。
# 用法：替换下方三个占位文件路径后运行；只读，不联网。
auth_bssid = set()
with open('<AUTH_BSSID_LIST>', encoding='utf-8-sig') as f:
    for line in f:
        s = line.strip().lower()
        if s:
            auth_bssid.add(s)

# 将授权 SSID 明文按 UTF-8 编码成 hex 与 tshark 输出的 wlan.ssid 十六进制列对齐（隐藏 SSID 空字节串单独跳过）
auth_ssid_hex = set()
with open('<AUTH_SSID_LIST>', encoding='utf-8-sig') as f:
    for line in f:
        s = line.rstrip('\r\n')
        if s:
            auth_ssid_hex.add(s.encode('utf-8').hex().lower())

hits = {}
with open('beacon_probe_fields.tsv', encoding='utf-8-sig') as f:
    for line in f:
        cols = line.rstrip('\n').split('\t')
        if len(cols) < 12:
            continue
        bssid = cols[0].lower()
        ssid_hex = cols[3].lower()
        # tshark 输出可能带冒号分隔（如 6c:61:62）或无冒号连续 hex，统一去掉冒号再比对
        ssid_hex_norm = ssid_hex.replace(':', '')
        if ssid_hex_norm in auth_ssid_hex and bssid not in auth_bssid and ssid_hex_norm:
            mfpr, mfpc, privacy, akm = cols[11], cols[10], cols[8], cols[9]
            rec = hits.setdefault((bssid, ssid_hex_norm), [0, mfpr, mfpc, privacy, akm, cols[6]])
            rec[0] += 1

for (bssid, ssid_hex), (cnt, mfpr, mfpc, privacy, akm, rssi) in sorted(hits.items()):
    print(f"UNAUTHORIZED_BSSID_FOR_CORP_SSID bssid={bssid} ssid_hex={ssid_hex} beacons_or_probes={cnt} "
          f"mfpr={mfpr} mfpc={mfpc} privacy={privacy} akm={akm} sample_rssi={rssi}")
print('corp_ssids_hex_count=', len(auth_ssid_hex), 'unauthorized_bssid_count=', len(hits))
```

参数就地说明：`tshark` 对 `wlan.ssid` 在 `-T fields` 下输出十六进制字符串（部分版本按字节冒号分隔如 `6c:61:62`），Python 里先 `replace(':', '')` 归一并用授权明文 `s.encode('utf-8').hex()` 转十六进制比对，避开非 ASCII（如中文 SSID）编码不一致问题；若 SSID 含非 UTF-8 编码（极个别老设备）再改用 GBK 或原始字节匹配核对；`tr 'A-Z' 'a-z'` 统一 MAC 大小写，因为 Linux `awk` 字符串比较默认区分大小写（`AA:` 与 `aa:` 会被当成两个键）。

### 3. Sigma 规则（告警映射模板，离线字段映射用）

下面给出 3 条符合 Sigma 规范基本结构的自写规则（仅使用标准 `logsource` / `detection` / `condition` 语法，聚合统计规则用后面的 KQL 给出，避免依赖非标准的 `frequency` 顶层键）。规则映射的逻辑字段为：`bssid`、`ssid`、`channel`、`rssi_dbm`、`frame_subtype`、`reason_code`、`assoc_status_code`、`client_mac`、`wlan_protected` 等。

> 部署说明：
> 1. 三条规则以 `---` 分隔展示，落盘时拆成三个独立 `.yml` 文件放在 `<RULE_PATH>` 目录下。
> 2. 无线 WIDS 日志没有全球统一的 Sigma 标准 `logsource.product` 枚举值，`product: '<WIDS_LOG_PRODUCT>'` 必须替换为现场后端 Sigma 管道支持的产品名（如自定义管道映射的 `wids`）。
> 3. 所有形如 `'<...>'` 的尖括号占位（如 `'<CORP_SSID_1>'`）替换为真实值后用 `sigma check` / `sigma convert` 校验；字段名与现场 SIEM 解析字段不同时用管道 `field_name` 重命名映射，不改规则语义。
> 4. ATT&CK `tags` 仅作行为方向标签参考，具体技术号归属按现场使用的 ATT&CK 版本核对；本卡三份规则为完全自写文本，采用 MIT。

```yaml
title: Corporate SSID Advertised by Unauthorized BSSID
id: <SIGMA_RULE_UUID_01>
status: experimental
description: 在自有授权 SSID 上检测到未在授权 BSSID 白名单中的 Beacon 或 Probe Response；需结合有线侧上联端口与邻近 AP 归属二次确认，不直接断定攻击。
author: CyberSecurityKnowledgeFramework
date: 2026-12-24
logsource:
  product: '<WIDS_LOG_PRODUCT>'
detection:
  selection:
    frame_subtype:
      - Beacon
      - Probe Response
    ssid:
      - '<CORP_SSID_1>'
      - '<CORP_SSID_2>'
  filter_authorized_bssid:
    bssid:
      - '<AUTHORIZED_BSSID_1>'
      - '<AUTHORIZED_BSSID_2>'
  condition: selection and not filter_authorized_bssid
falsepositives:
  - 新采购或 RMA 更换的合法 AP 尚未同步进授权 BSSID 台账（维护窗口高发）
  - Mesh 回程节点、AP 多射频或多 SSID 虚拟 BSSID 派生地址未全部录入白名单
  - 企业多分支同 SSID 广播域跨区重叠被远处传感器收到
level: medium
tags:
  - attack.t1557
  - attack.t1200
---
title: Unprotected Deauthentication or Disassociation Frame Observed (Aggregation Candidate)
id: <SIGMA_RULE_UUID_02>
status: experimental
description: 捕获到未受 PMF 保护的 Deauth/Disassoc 管理帧事件；配合下方 KQL 按时间窗与受影响客户端数聚合以识别解除认证洪泛。
author: CyberSecurityKnowledgeFramework
date: 2026-12-24
logsource:
  product: '<WIDS_LOG_PRODUCT>'
detection:
  selection:
    frame_subtype:
      - Deauthentication
      - Disassociation
    wlan_protected: false
  condition: selection
falsepositives:
  - AP 重启或计划内固件维护广播断开全部客户端（与变更单时间窗核对）
  - 空中伪造的未保护帧被 PMF 客户端忽略（须与 AP 侧真实断连日志成对核对）
  - WIPS 主动射频遏制自身发出的 deauth 帧（生产建议关闭主动遏制并核对源接口）
level: high
tags:
  - wireless
---
title: Association Rejected with Non-zero Status Code
id: <SIGMA_RULE_UUID_03>
status: experimental
description: 关联响应状态码大于 0 的拒绝事件（需排除 WIDS 探针自身测试 MAC）；频率突增统计见下方 KQL。
author: CyberSecurityKnowledgeFramework
date: 2026-12-24
logsource:
  product: '<WIDS_LOG_PRODUCT>'
detection:
  selection:
    assoc_status_code|gt: 0
  filter_probe_mac:
    client_mac|startswith:
      - '<WIDS_SENSOR_PROBE_MAC_PREFIX>'
  condition: selection and not filter_probe_mac
falsepositives:
  - 企业强制 PMF 后不支持 MFP 的旧客户端持续尝试关联被拒（属配置兼容问题而非 Rogue）
  - 信道拥塞或弱覆盖区域终端反复重试关联（基站授权状态正常时属射频质量问题）
level: medium
tags:
  - wireless
```

聚合统计 KQL（承接上面的规则 2 和规则 3，在 SIEM 内按时间窗统计阈值；字段名以 SIEM 归一后的表 `WirelessWidsEvents` 示意，生产替换表名与列名）：

```kusto
// KQL 1：5 分钟内同一 BSSID/信道出现 >=30 帧未保护 Deauth/Disassoc，且波及 >=3 个不同客户端 MAC
WirelessWidsEvents
| where FrameSubtype in ('Deauthentication', 'Disassociation')
| where FrameProtected == false
| summarize FrameCount = count(), ClientCount = dcount(ClientMac) by bin(TimeGenerated, 5m), Bssid, Channel
| where FrameCount >= 30 and ClientCount >= 3
| project TimeGenerated, Bssid, Channel, FrameCount, ClientCount

// KQL 2：5 分钟内同一 BSSID 关联拒绝次数 >=20 且来源终端数 >=4（滤掉单台终端故障重试）
WirelessWidsEvents
| where EventKind == 'AssociationRejected' and AssocStatusCode > 0
| summarize RejectCount = count(), StaCount = dcount(ClientMac) by bin(TimeGenerated, 5m), Bssid
| where RejectCount >= 20 and StaCount >= 4
| project TimeGenerated, Bssid, RejectCount, StaCount
```

参数就地说明：KQL 的 `bin(TimeGenerated, 5m)` 把时间戳对齐到 5 分钟桶；`dcount(ClientMac)` 统计去重客户端数——加上 `ClientCount >= 3` 或 `StaCount >= 4` 能把「单台终端故障反复重连」与「多终端同时被踢/被拒」区分开。规则 2 中 `wlan_protected: false` 对应布尔值，若采集端存为整数 `0`/`1` 或字符串 `"0"`，在后端 Sigma 管道的类型转换中处理，不要盲改字符串。`bssid|startswith` 修饰符在规则 3 中匹配探针 MAC 前缀以排除自测探针流量；若现场授权 AP 的 BSSID 无共同前缀，规则 1 的 `filter_authorized_bssid` 用精确 `bssid` 列表（可由 Python 从 CMDB 自动生成）。

## 预期输出或字段样例

合成示例（MAC 全部使用 `02:` 本地管理位合成地址与文档 OUI 占位，不指向真实厂商 AP）：

```text
# awk 汇总输出样例（ssid 以 hex 展示，保护明文 SSID）
02:00:5e:00:53:01 6c61625f656170 frames=420 rssi_max=-48 rssi_min=-71 mfpr=1
02:00:5e:00:53:99 6c61625f656170 frames=95 rssi_max=-39 rssi_min=-52 mfpr=0
# 解读：同一个 SSID（hex `6c61625f656170`）出现了两个 BSSID，且第二个 BSSID 的 mfpr 从 1 掉到 0（未强制 PMF）、
# 观测 RSSI 反而更高（-39 强于授权 AP 的 -48）：这是「同名 Evil Twin + 加密降级 + 近场信号强」的典型组合特征。
```

```text
# Python 企业同名未授权 BSSID 筛查输出样例
UNAUTHORIZED_BSSID_FOR_CORP_SSID bssid=02:00:5e:00:53:99 ssid_hex=6c61625f656170 beacons_or_probes=95 mfpr=0 mfpc=0 privacy=1 akm=2 sample_rssi=-39
corp_ssids_hex_count= 2 unauthorized_bssid_count= 1
```

```text
# Deauth/Disassoc 聚合 awk 样例
  840 02:00:5e:00:53:99 -> ff:ff:ff:ff:ff:ff subtype=0x000c protected=0 reason=7
   36 02:00:5e:00:53:01 -> 02:00:5e:00:53:12 subtype=0x000a protected=1 reason=4
# 解读：第一行源 MAC 为未授权 BSSID、目的为广播地址 ff:ff:ff:ff:ff:ff、protected=0（未受保护）、reason=7、
# 数量 840 帧，高度符合未授权射频解除认证洪泛特征；第二行 protected=1 是受 PMF 保护的合法管理断连，属正常保护流量。
```

```text
# 多 BSSID 交叉有线侧关联的最终判定矩阵（文字判据，非脚本输出）
1) 同名 SSID + 非授权 BSSID + 同网段交换机端口 MAC 表出现该 BSSID -> 高可信私接 Rogue AP 上联到企业有线网（优先有线端口处置，核对端口描述/LLDP，防误关汇聚上联口）。
2) 同名 SSID + 非授权 BSSID + 有线网查不到该 MAC（不在 ARP/端口 MAC 表/网关邻居表）-> 更可能是外来 Evil Twin 放在楼外/车内/邻室独立上联（如自带 4G 热点转发），优先射频逼近定位与现场排查，不要乱关本楼交换机端口。
```

## 失败或空结果判据

- `tshark` 过滤结果为空或 `-T fields` 列大量错位：
  - 抓包文件不是无线链路类型（例如用服务器有线网卡抓的以太网 pcap，`linktype` 是 `EN10MB` 而非 `IEEE802_11_RADIO`/`IEEE802_11`）：执行 `capinfos <PCAP_FILE>` 或 `tshark -r '<PCAP_FILE>' -c 1 -T fields -e frame.interface_name` / 看 `io,phs` 是否有 `radiotap`/`wlan`，没有 802.11 头则 `wlan.*` 全空；
  - 抓包网卡未锁定目标 AP 信道（跳频监听在信道间隙漏掉 Beacon）或信道宽度不一致（80/160 MHz 宽信道设置错）；
  - 文件路径含中文/空格未加引号，或 pcapng 多接口合并时接口 1 是 radiotap、接口 2 不是 radiotap，导致 `wlan_radio.signal_dbm` 部分行为空。
- `wlan_radio.signal_dbm` / `wlan_radio.channel` 列全部为空：`WiFi指纹与信道观测.md` 已实测指出，当 pcap 链路类型不是 radiotap（例如直接保存裸 802.11 MAC 的 `LINKTYPE_IEEE802_11`）时 radiotap 字段必然为空——这不是抓包文件损坏，是链路层格式不含射频元数据；此时改用 `wlan.ds.current_channel` 做信道核对，RSSI 只能去查采集器在抓包软件中另行保存的元数据（或重抓时开 radiotap，重抓需重新授权被动采集）。
- `awk` 脚本输出 `rssi_max=0` 或异常 `0` 值：原始第 7 列 `wlan_radio.signal_dbm` 是空字符串（如非 radiotap 文件），awk `$7+0` 把空串转成了数字 `0`——dBm 正常范围为负数（典型 `-30` 到 `-95`），出现 `rssi_max=0` 正是「缺 RSSI 列」的信号而非「信号满格 0 dBm」！写正式规则前务必先判断 `$7 != ""` 再转数值。
- `tshark` 报 `wlan.fixed.status_code` 字段不存在：用 `tshark -G fields | grep -i status_code | grep wlan` 查本机版本真实字段名；若为空再用 `tshark -r '<PCAP_FILE>' -Y 'wlan.fc.type_subtype == 0x0001' -c 2 -V` 直接读展开文本中的 `Status code: ...` 字段标签，确认后再写过滤表达式。
- Kismet / 商业 WIDS 告警与离线 tshark 结果不一致：
  - Kismet `DOT11KARMA` 在多信道跳频下把「某 BSSID 回应了未在本传感器看到的 SSID」判为可疑，而真相是抓包端漏了它的 Beacon（源码级误报机制见 [机制长文](../机制长文/WIDS_WIPS与RogueAP机制.md) 2.2 节）——先用固定信道多源抓包核实该 BSSID 是否真的从未 Beacon 过该 SSID，再定性；
  - 时钟漂移：多台采集器合并 PCAP/JSONL 时未校时（Kismet 源码注释明确 `Clocks of different sources aren't compensated`），导致跨传感器的 Probe 与 Response 时间顺序颠倒；先查 NTP 同步状态并只把单采集器内帧序列用于时序判断。

## 对应事件与日志字段

| 数据源（`<LOG_PATH>` 为日志路径/SIEM 索引占位符） | `<EVENT_ID>` 对应值 | 必采字段与映射关系 | 误报与调优边界 |
| --- | --- | --- | --- |
| WIDS / 无线控制器 Rogue 与 WIPS 告警（`<LOG_PATH>`） | `<EVENT_ID>` = 厂商告警类型码或 Kismet 告警注册名（如 `APSPOOF`、`CRYPTODROP`、`ADVCRYPTCHANGE`、`CHANCHANGE`、`BEACONRATE`、`DOT11KARMA`、`BCASTDISCON` 等——Kismet 名称在本库源码已核对；商业厂商事件码写卡时核对） | 统一逻辑字段：`bssid`、`ssid`（或 `ssid_hex`）、`channel`/`wlan_radio.channel`/`wlan.ds.current_channel`、`rssi_dbm`/`wlan_radio.signal_dbm`、`frame_subtype`/`wlan.fc.type_subtype`、`reason_code`/`wlan.fixed.reason_code`、`assoc_status_code`/`wlan.fixed.status_code`、`oui`/`wlan.bssid.oui`、`mfpc`/`wlan.rsn.capabilities.mfpc`、`mfpr`/`wlan.rsn.capabilities.mfpr`、`privacy`/`wlan.fixed.capabilities.privacy`、`first_seen_utc`/`last_seen_utc`、`sensor_id`/`sensor_location`、`pcap_ref`（触发证据包引用）；关联字段：`is_authorized_bssid`（与台账 join 结果）、`wired_uplink_switch`/`wired_uplink_port`（有线侧交换机端口反查结果，决定处置优先级） | 白名单（授权 BSSID/SSID）必须支持「变更窗口临时加白 + 到期自动恢复」，否则 RMA 换机 AP 会永久漏报；`APSPOOF` 只匹配已声明 SSID 对应的 BSSID 白名单，对仿冒 BSSID（攻击者把 BSSID 伪造成白名单内 MAC）无效——这时要靠 IE 指纹/序列号/Beacon 时序抖动与有线侧 MAC 表交叉验证 |
| 离线 pcap 帧字段导出（`<LOG_PATH>` 如脚本产出的 `.tsv`/`.jsonl`） | `<EVENT_ID>` = 本卡脚本自定义事件类别（如 `UNAUTHORIZED_BSSID_FOR_CORP_SSID`、`DEAUTH_UNPROTECTED_BURST`、`CORP_SSID_SECURITY_DOWNGRADE`），属于检测脚本标签而非协议字段 | `frame.number`、`frame.time_epoch`、`wlan.sa`、`wlan.bssid`、`wlan.da`、`wlan.fc.type_subtype`、`wlan.fc.protected`、`wlan.fixed.reason_code`、`wlan.ssid`（hex）、`wlan.bssid.oui`、`wlan_radio.signal_dbm`、`wlan.rsn.akms.type`、`wlan.rsn.capabilities.mfpr` | `wlan.sa`（帧源 MAC）与 `wlan.bssid` 在一般管理帧中通常相同，但 WDS 四地址帧或桥接帧可能不同；去重统计 BSSID 用 `wlan.bssid`，查伪造发射源 MAC 时两个都看 |
| Windows 无线客户端本机 WLAN 事件（作为被诱连/断连的旁证，非 AP 检测源） | `<EVENT_ID>` = Windows WLAN-AutoConfig 事件 ID（常见 Microsoft-Windows-WLAN-AutoConfig `8001` 连接成功、`8002` 连接失败、`8003` 断开连接——**不同 Windows 构建字段与 ID 细节写卡时核对**；不确定时按日志通道与 `ProviderName` 过滤并读取 `Message` 文本核对） | 通道 `Microsoft-Windows-WLAN-AutoConfig/Operational`（日志文件路径占位 `<LOG_PATH>` 如导出的 `.evtx`）；读取 `.evtx` 副本时 `-Path` 与 `-LogName` 互斥，用 `Get-WinEvent -Path '<EVTX_FILE>' -MaxEvents 500` 读取后按 `ProviderName` 筛选，再从 `Message` 提取 SSID、BSSID 与原因码 | 客户端事件日志是「某台电脑真的断连/连到了陌生 BSSID」的实证，可弥补 PMF 下空中有伪造 deauth 但未生效的假阳性：若空中有大量未保护 deauth 但客户端断连事件为 0，说明攻击未生效或帧被忽略 |
| 有线交换侧与 DHCP/802.1X 关联日志（`<LOG_PATH>`） | 交换机 Syslog 端口/MAC 学习事件码（设备相关，记 `<EVENT_ID>` 写卡时核对）或 DHCP 事件 | 交换机 MAC 地址表字段（`mac_address`、`vlan_id`、`interface_name`、`port_description`、`learned_at`）、LLDP 邻居字段（`lldp_sysname`、`lldp_port_id`、`lldp_chassis_id`）、DHCP 租约（`mac`/`chaddr`、`ip`、`hostname`、`lease_start`）、RADIUS 计费（见 [8021X与RADIUS日志基线](../检测验证卡/8021X与RADIUS日志基线.md)） | 有线端口反查前先看交换机 `port_description` 与 LLDP 邻居：若端口是级联上行口、下联还有一台合法接入交换机或 IP 电话/AP，直接把上联口 shutdown 会造成大范围业务中断；必须经过人工复核端口拓扑 |

ATT&CK 对应（仅方向参考，精确子技术与矩阵归属写卡时核对）：伪造 AP 中间人诱连方向参考 `T1557`（Adversary-in-the-Middle）；私接硬件物理接入方向参考 `T1200`（Hardware Additions）；空口射频干扰/拒绝服务具体技术编号因 Enterprise 与 ICS 矩阵差异较大，本卡不硬写未经库内原文核对的具体 DoS 技术号（留待按现场 ATT&CK 版本核对）。被动 WIDS 检测与离线分析流程本身不产生攻击映射。

## 来源与许可

- 开源上游源码（Kismet，<https://github.com/kismetwireless/kismet>，固定提交 `302919346a63f051bfb147bdc4a6f4256d911817`，GPL-2.0-or-later）：本卡关于 Kismet 告警注册名（`CHANCHANGE`、`BCASTDISCON`、`CRYPTODROP`、`ADVCRYPTCHANGE`、`BEACONRATE`、`APSPOOF`、`DOT11KARMA`）与 Karma 误报排除规则（隐藏 SSID/`DIRECT-` 排除、时钟补偿边界）的描述全部引自库内已静态核对文档 [WIDS_WIPS与RogueAP机制](../机制长文/WIDS_WIPS与RogueAP机制.md)（其中链接了 `phy_80211.cc`、`phy_80211_karma.h` 原归档行号）；本卡不直接复制 GPL 源码代码块，仅引用告警名称与机制事实并注明许可。
- NIST SP 800-94《Guide to Intrusion Detection and Prevention Systems (IDPS)》（2007-02，<https://csrc.nist.gov/pubs/sp/800/94/final>，公共领域 NIST 出版物）与 NIST SP 800-153《Guidelines for Securing Wireless Local Area Networks (WLANs)》（2012-02，<https://csrc.nist.gov/pubs/sp/800/153/final>，公共领域）：无线 IDPS 类别与 WLAN 安全监控生命周期参考；注意两份文档出版背景早于 PMF（802.11w）普及，不能把早期文档对伪造 Deauth 遏制的描述直接套用到现代 PMF 网络。
- Wireshark / TShark 802.11 与 radiotap 解析源码与显示过滤字段（Wireshark Foundation，GPL-2.0；上游 `packet-ieee80211.c`、`packet-ieee80211-radio.c` 库内归档提交版本见 [WiFi指纹与信道观测](../命令卡/无线命令卡/WiFi指纹与信道观测.md) 文末）：`wlan.bssid`、`wlan.ssid`、`wlan.rsn.akms.type`、`wlan.rsn.capabilities.mfpc/mfpr`、`wlan.fixed.reason_code`、`wlan_radio.signal_dbm` 等字段均已在库内卡片核对（`wlan.fixed.status_code` 提示本机 `-G fields` 核对）；在线文档 <https://www.wireshark.org/docs/dfref/>，取得/核对时间 2026-12-24。
- Sigma 规则规范（SigmaHQ，规范与 `sigma-cli` 开源文档，规则文本惯例 CC BY-SA/DRL 1.1 或各规则自带许可——**本卡三条 Sigma 为完全自写草稿、未改写上游规则库条目，作为本库自写部分采用 MIT**）：Sigma 规范仓库 <https://github.com/SigmaHQ/sigma-specification>（规范文档按其仓库许可引用，本卡仅使用 YAML 通用字段 `title`/`id`/`logsource`/`detection`/`condition`/`falsepositives`/`level` 与常见频率扩展并注明版本核对要求），取得/核对时间 2026-12-24。
- KQL 语言参考（Microsoft Learn Kusto 文档，CC BY 4.0，<https://learn.microsoft.com/kusto/query/>，核对 `bin()`/`dcount()`/`summarize` 语法，取得时间 2026-12-24）；`jq`（MIT）、GNU `awk`/`sort`/`tr`（GPL-3.0+）。
- 适用条件：仅用于已获书面授权的企业无线网络监测、被动抓包分析、SIEM 告警映射与隔离靶场验证；严禁在未授权频谱/网络执行主动射频压制、Deauth 洪泛或伪造 AP 诱连第三方用户。落盘 MAC/SSID 按最小化原则保护，示例输出均为 `02:` 本地管理位合成 MAC 与合成 hex 串。
- 自写正文、脚本与 Sigma 草稿：项目补写，MIT 许可，见 [来源及许可说明](../../../参考资料/来源说明/本项目自写片段.md)。

## 证据状态

证据状态：文档核对。tshark 802.11/radiotap 字段、Kismet 告警名称与排除边界均对照库内已核对文档与源码静态引用核对；Sigma 字段/条件与 KQL 语法按公开规范文档核对，但未在本机运行 `sigma-cli convert` 或后端 SIEM 实测（`logsource.product` 与 `<...>` 占位符须替换后才能转换），未在真实射频环境采集验证。
