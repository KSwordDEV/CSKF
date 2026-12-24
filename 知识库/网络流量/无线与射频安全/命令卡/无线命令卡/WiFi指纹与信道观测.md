# Wi-Fi 指纹与信道观测（R-DEEP-036）

- 服务：自有 AP 的 Beacon/Probe 能力字段、厂商标签与信道占用被动观测 ｜ 端口：无固定 IP 端口（无线管理帧与 radiotap 元数据；离线统计不产生任何射频） ｜ 动作：仅被动采集或离线读取 pcap，提取 Beacon/Probe Response 能力位、信息元素（IE）与厂商 OUI/标签，统计信道占用、同 SSID 多 BSSID 与信道声明一致性并脱敏 ｜ 工具：`tshark` 4.6.9、`iw` 6.17、`awk`、`sort`、`uniq` ｜ 适用系统与版本：Linux + 支持 monitor 的无线接口（被动采集前提）或任意离线 pcap/pcapng（本机 WSL2 核对 `tshark` 4.6.9、`iw` 6.17；本机无无线 PHY） ｜ 前提：仅被动接收，不发送 Probe Request、不主动扫描、不改接口信道；采集窗口与信道须属授权范围；捕获的第三方 MAC/SSID 只用于临时内存或本地统计，落盘与报告必须脱敏 ｜ 占位符：`<CAPTURE_FILE>`、`<MON_IFACE>`、`<SECONDS>`、`<PHY_NAME>` ｜ 证据状态：文档核对

## 范围与相关入口

本卡扩展 [airodump](airodump.md)（R-RF-02）的 BSSID/信道/ESSID 主从表维度，补上游能力字段（RSN/AKM/PMF/HT/VHT）、厂商信息元素与信道统计，并把「同 SSID 下能力/厂商标签/RSSI 不一致」交给 [WIDS/WIPS 与 Rogue AP 机制](../../机制长文/WIDS_WIPS与RogueAP机制.md)（R-DEEP-035）与 [检测观测](检测观测.md)（R-RF-16）做告警研判。WPA3/PMF/OWE 专项字段过滤见 [WPA3 与 PMF 能力识别](WPA3与PMF能力识别.md)。上游文件与哈希见 [上游原文说明](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 机制与材料拆解

1. **管理帧子类型与 IE 号**：本机 `tshark -G values`（4.6.9）中 `wlan.fc.type_subtype` 值表给出 `4=Probe Request`、`5=Probe Response`、`8=Beacon frame`、`11=Authentication`、`12=Deauthentication`、`13=Action`。`wlan.tag.number` 值表给出 `0=SSID parameter set`、`3=DS Parameter set`、`5=Traffic Indication Map (TIM)`、`48=RSN Information`、`191=VHT Capabilities`、`221=Vendor Specific`、`255=Element ID Extension`（扩展 IE 内层号看 `wlan.ext_tag.number`，如 `32` 为 OWE DH Parameter）。上游解析入口为 [packet-ieee80211.c](上游原文/wireshark/packet-ieee80211.c) 的标签分派与 `dissect_rsn_ie`（L20765/L23464，解析版本、Group/Pairwise cipher、AKM、capabilities、PMKID、Group mgmt cipher）。
2. **能力字段口径**：固定参数字段（在 `tshark -G fields` 4.6.9 注册）有 `wlan.fixed.beacon`（Beacon Interval，单位 TU，典型 100 TU 而非固定常数）、`wlan.fixed.capabilities.ess`、`wlan.fixed.capabilities.privacy`（Privacy 位，置位只代表声明加密，具体套件仍须看 RSN/WPA IE）、`wlan.fixed.capabilities.spec_man`、`wlan.fixed.capabilities.qos`、`wlan.fixed.capabilities.radio_measurement`；DS/HT/VHT 信道与带宽字段为 `wlan.ds.current_channel`、`wlan.ht.info.primarychannel`（HT 主信道）、`wlan.vht.op.channelwidth`（VHT Channel Width）。只看 `privacy` 不能区分 WPA2、WPA3 或 OWE，必须与 [WPA3与PMF能力识别](WPA3与PMF能力识别.md) 的 `wlan.rsn.akms.type` 联合判读。
3. **厂商标签与 OUI 字段**：Vendor Specific IE（tag `221`）拆为 `wlan.tag.oui`（24 位 OUI 整数，显示过滤器可写十六进制如 `wlan.tag.oui == 0x506f9a` 或十进制 `5271450`，而 `-T fields -e wlan.tag.oui` 实际输出十进制整数，已在本机合成 OWE Transition IE 上实测输出 `5271450`）、`wlan.tag.vendor.oui.type`（Vendor Specific OUI Type，例如 WFA OUI `0x506f9a` 下 `28` 为 OWE Transition Mode，解析函数 `dissect_owe_transition_mode` 在 `packet-ieee80211.c` L21317）与 `wlan.tag.vendor.data`（原始载荷字节）。设备 MAC 侧另有 `wlan.bssid.oui` 与解析名称字段 `wlan.oui_resolved`（`Hardware OUI (resolved)`，查 tshark 内置 manuf 表）。注意厂商私有 IE 可能含自定义版本号、计数器或序列特征，指纹比对优先用「IE 集合/顺序 + OUI type 列表 + Beacon interval + 能力字段」的组合，单一 OUI 很容易被同芯片方案的不同品牌共用，且本地管理位 MAC（首字节第二低位为 1，如合成测试地址 `02:00:00:...`）没有可归属的真实厂商。
4. **radiotap 信道与 RSSI 来自捕获硬件而非 Beacon 声明**：[packet-ieee80211-radio.c](上游原文/wireshark/packet-ieee80211-radio.c) 在 L1290 以 `proto_tree_add_int(radio_tree, hf_wlan_radio_signal_dbm, tvb, 0, 0, phdr->signal_dbm)` 写入信号强度字段（`wlan_radio.signal_dbm`，`FT_INT8`），并注册 `wlan_radio.channel`（`Channel`）与 `wlan_radio.frequency`。`wlan_radio.channel`/`wlan_radio.signal_dbm` 是抓包网卡驱动经 radiotap 上报的接收侧元数据；`wlan.ds.current_channel` 是帧内 DS Parameter IE 声明。两者不一致（或在非 DS 信道收到 Beacon）可能来自频段重叠/邻道泄漏、抓包卡信道未锁定，也可能是伪造帧的字段矛盾；而「RSSI 高就一定是近处 Rogue AP」不成立，须考虑发射功率与多径。
5. **离线统计原语**：`tshark -q -z` 在 4.6.9 支持 `io,phs`、`io,stat`（含自定义计数表达式）、`conv,wlan`（802.11 会话对统计）与 `endpoints,wlan`（802.11 端点收发计数）——本机已在合成 pcap 上逐项执行返回 `rc=0`。所有 `-z` 统计加 `-q` 可只输出统计表、不刷逐帧摘要。

字段取值与指纹判读速查（过滤语法经 `tshark` 4.6.9 合成帧验证）：

| 维度 | 代表字段（`-e` 输出形式） | 判读与脱敏要点 |
| --- | --- | --- |
| 帧类别 | `wlan.fc.type_subtype`（十六进制如 `0x0008`） | `0x0008` Beacon、`0x0005` Probe Response；同 SSID 下应分开统计 Beacon 与 Probe Response，后者由主动探测触发，Probe 密集本身不等于 Rogue |
| SSID | `wlan.ssid`（hex 字节串，如 `4c6162536165`） | 非 UTF-8 解码显示；特殊字节或中文 SSID 以 hex 比对最稳妥；落盘统计默认不导出该列 |
| 加密声明 | `wlan.fixed.capabilities.privacy`（`0`/`1`）、`wlan.rsn.akms.type`（数值列表，多 AKM 以逗号分隔） | `privacy=1` 也可能只是 WEP/私有加密或 WPA3 SAE；AKM `2` 为 PSK、`8` 为 SAE、`18` 为 OWE（OWE 的 Privacy 位表现以实际帧为准，配合 AKM 判读） |
| PMF 能力 | `wlan.rsn.capabilities.mfpc`（MFPC，位 `0x0080`）、`wlan.rsn.capabilities.mfpr`（MFPR，位 `0x0040`） | 位掩码与 `iw` 打印对照见 [WPA3与PMF能力识别](WPA3与PMF能力识别.md)；`-e` 输出 `True`/`False`，过滤器判断用 `== 1` 或 `== 0` |
| 信道与带宽 | `wlan.ds.current_channel`、`wlan.ht.info.primarychannel`、`wlan.vht.op.channelwidth`、`wlan_radio.channel` | 帧内 DS/HT 信道来自发送方声明，`wlan_radio.channel` 来自抓包网卡；6 GHz/部分信道配置下 DS Parameter 可能省略，按可用字段判空 |
| 厂商标签 | `wlan.tag.oui`（十进制整数，如 `5271450`）、`wlan.tag.vendor.oui.type`（整数） | 同一帧可含多个 Vendor IE，`-T fields` 在一行内以逗号拼接多个值；做 OUI 频次聚合时若一行多值需先拆行再 `sort \| uniq -c` |
| 射频元数据 | `wlan_radio.signal_dbm`（整数 dBm）、`wlan_radio.frequency`（整数 MHz） | 取决于抓包硬件与驱动 radiotap 字段位图；天线位置移动或驱动 AGC 变化会改变 RSSI，跨设备横比前先归一化观测条件 |

## 被动采集与离线字段核对

`iw dev`
条件：被动采集前确认 `<MON_IFACE>` 已是 monitor 类型并处于授权信道时使用。
作用：列出当前接口与类型；本卡不负责开启 monitor 或锁信道（接口准备与恢复见 [无线网卡与监听](无线网卡与监听.md)）。
`iw phy <PHY_NAME> info`
条件：需要核对抓包无线网卡驱动声明的频段、密码套件与特性支持范围时使用（仅本机只读查询，不触网发包）。
作用：列出指定 PHY 的能力与 cipher suites；本机 WSL2 无无线 PHY，执行 `iw phy phy0 info` 实测返回 `rc=254`（退出码为内核 `-ENOENT` 即 `-2` 的 8 位截断）、stdout 为空、stderr 为 `command failed: No such file or directory (-2)`，不能把该失败当成工具缺失。
`tshark -i <MON_IFACE> -w <CAPTURE_FILE> -a duration:<SECONDS>`
条件：接口已处于 monitor 模式并固定在授权信道，且明确限定采集时长 `<SECONDS>` 时使用。
作用：纯被动接收当前信道上的 802.11 帧并写入 pcapng，`-a duration:<SECONDS>` 到期自动停止，不发送任何管理帧；不加 BPF 预过滤可避免驱动 BPF 兼容性差异，事后再用 `-Y` 过滤。
`tshark -r <CAPTURE_FILE> -q -z io,phs`
条件：开始离线指纹/信道统计前核对协议层次与是否存在截断/畸形帧时执行。
作用：输出协议层次计数（含 `radiotap`、`wlan`、`_ws.malformed` 等节点）；确认抓包里确实有 `wlan` 管理帧再做后续统计。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x0008 || wlan.fc.type_subtype == 0x0005" -T fields -e wlan.bssid -e wlan.ssid -e wlan.fixed.beacon -e wlan.ds.current_channel -e wlan.fixed.capabilities.privacy -e wlan.rsn.akms.type -e wlan.tag.number`
条件：需要从自有 AP 的 Beacon（8）与 Probe Response（5）提取能力字段与完整 IE 号列表做基线指纹时使用。
作用：按帧输出 BSSID、SSID 字节十六进制、Beacon interval、DS 信道、Privacy 位、AKM 列表与逗号分隔的 IE 号序列；IE 顺序与私有 IE 组成可作为设备/固件指纹的一个维度，但多帧样本中 IE 顺序可能因探针类型或缓存策略变化，应多帧比对。
`tshark -r <CAPTURE_FILE> -Y "wlan.tag.number == 221" -T fields -e wlan.tag.oui -e wlan.tag.vendor.oui.type | sort | uniq -c | sort -nr`
条件：需要统计 Vendor Specific IE 的 OUI 与子类型分布、同时避免把 SSID/MAC 写入统计结果时使用。
作用：只抽取 OUI 整数与子类型号并做频次聚合（`sort` 排序、`uniq -c` 计数、再按次数倒序）；输出不含地址或 SSID，天然完成一层脱敏，但小样本下罕见 OUI 组合仍可能定位特定设备，报告按授权最小化保存。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x0008" -T fields -e wlan_radio.channel -e wlan.ds.current_channel -e wlan.bssid | awk -F'\t' '$1 != "" {total[$1]++; if ($1 != $2 && $2 != "") mismatch[$1]++} END {for (c in total) print c, "beacons=" total[c], "ds_mismatch=" (mismatch[c]+0)}' | sort -k1,1n`
条件：需要离线按实际捕获信道汇总 Beacon 数并统计「radiotap 信道 ≠ DS 声明信道」的次数，且不输出 BSSID/SSID 时使用。
作用：`tshark` 抽取三个信道相关列与 BSSID，`awk` 只按 radiotap 信道聚合计数和信道号不一致次数（不打印 BSSID），最后按信道号数值排序；若抓包无 radiotap 头或 radiotap 未含 Channel 位图字段，第 1 列为空会被 `$1 != ""` 跳过（本批用无 Channel 位的合成 radiotap 头验证过第 1 列确实为空）；此时去掉 `-e wlan_radio.channel` 直接按第 1 列 `wlan.ds.current_channel` 做 DS 信道统计。
`tshark -r <CAPTURE_FILE> -q -z "io,stat,1,COUNT(wlan.bssid)wlan.bssid" -z "conv,wlan" -z "endpoints,wlan"`
条件：需要按 1 秒时间窗统计含 BSSID 字段帧的数量，并查看会话对/端点收发分布判断信道占用与集中突发时使用。
作用：一条离线只读命令输出三张表：每秒帧数时间序列、802.11 会话对流量矩阵、端点包/字节计数；`-z` 参数整体加双引号防止 shell 解析括号。

## 预期输出与失败分支

- 信道聚合 `awk` 输出形如 `<信道号> beacons=<帧数> ds_mismatch=<不一致次数>`（首列为纯信道号数字，按 `sort -k1,1n` 升序，数值随输入变化）；`ds_mismatch` 非零时应先排除邻道监听混收与多 SSID 分信道部署，再怀疑伪造字段。
- OUI 统计输出形如 `<次数> <oui整数> <type号>`（如 WFA OUI `0x506f9a` 在 `-e` 输出中对应十进制 `5271450`，本机合成 OWE Transition IE 实测为 `5271450\t28`）。`-T fields` 中 `wlan.ssid` 输出十六进制字节串，直接打印 SSID 的管道落盘会暴露原 SSID 字节，分享前先做哈希/脱敏。
- 多值行拆行注意：一帧含多个 Vendor IE 时，`wlan.tag.oui` 与 `wlan.tag.vendor.oui.type` 两列各自以逗号拼接（如 `517,517`），上面 `sort | uniq -c` 命令把整行当成组合键统计；若要按单个 OUI 或单个 `(oui,type)` 对精确计数，可在 `awk -F','` 拆行展开后再聚合（只用于本地内存统计，不落原始 MAC）。
- 已在本机合成帧（含 radiotap 头长度 8、Beacon/Probe/Auth/Action 合成帧）与空 pcap 上核对上述 `tshark` 过滤与统计语法：字段全部有效，`-z io,phs`/`io,stat`/`conv,wlan`/`endpoints,wlan` 均 `rc=0`；合成抓包不含真实 SSID/MAC。`io,stat` 输出为带 `Interval | COUNT` 表头的表格，空输入时计数为 `0` 而非命令失败。
- 括号引号失败分支：若把 `-z` 统计表达式不加引号写成裸命令行（如 `-z io,stat,0,COUNT(...)wlan.bssid`），bash 会直接报 `syntax error near unexpected token '('`（本批探测时实际遇到并修正），必须把 `-z` 后整个表达式用双引号包住。
- 被动采集失败分支：接口名不存在或不是 monitor 模式时，`tshark -i <MON_IFACE>` 在启动阶段报捕获会话无法建立或驱动不支持（非零退出码，未产生有效抓包）；磁盘空间不足或 `<CAPTURE_FILE>` 权限不可写时抓包中断并返回非零。抓包文件已存在时 `tshark -w` 默认覆盖，采集前先确认路径。
- 字段缺失：pcap 使用非 radiotap 链路类型（如直接保存裸 802.11 MAC，`LINKTYPE_IEEE802_11`）时 `wlan_radio.channel` 与 `wlan_radio.signal_dbm` 为空；部分 Beacon 带非标准 tag 截断会出现 `_ws.malformed`，统计时先剔除 `_ws.malformed` 或用完整重抓核对，避免把畸形计数当成异常设备指纹。
- OUI 解析误差：随机化/本地管理位 BSSID（如虚拟 AP、某些 mesh 回传）使 `wlan.oui_resolved` 显示为空或误导性厂商名；固件升级会改变 Beacon interval、RSNX/HE 能力位或厂商私有 IE 内容，指纹基线要绑定固件版本。

## 对应检测观测与核对清单

- 可观测信号与字段：同 SSID 下出现 `wlan.rsn.akms.type` 组合不同（例如原本仅 AKM 8 突然出现 AKM 2 或开放网络无 AKM 字段）、`mfpr` 从 `True` 变 `False`、Beacon interval 漂移、`wlan.tag.number`/`wlan.tag.oui`/`wlan.tag.vendor.oui.type` 序列与基线偏离、`wlan_radio.channel` 与 `wlan.ds.current_channel` 冲突、同一 SSID 短时间内出现大量 BSSID 且共享 RSSI/序列号特征（RSSI/序列号配合分析见 R-DEEP-035 的 `DOT11KARMA`/`DOT11DIRECTEDBEACON` 机制）。
- 日志/记录侧：被动抓包本身在 AP 与客户端上**不留连接日志**，也不会触发无线侧 WIDS 注入告警（纯接收不发射），只有本机命令审计（如 shell/auditd 记录 `tshark` 命令行、文件创建与磁盘占用）或网卡 monitor 接口配置状态可查；因此检测侧更应核对「被动观测采集器自身完整性」（抓包时长是否连续、信道是否锁定、时钟是否同步）。
- 误报边界：企业多 SSID/多射频 AP 会在同一物理机广播多个 SSID 并共享相近 OUI 或信道参数，不能把「同 OUI 多 SSID」直接报为 Rogue；WPA2/WPA3 过渡网络本身同时含 PSK 与 SAE 的 AKM 列表，需以授权基线配置为准；邻居合法 AP 的 SSID 重名在密集办公区常见，必须叠加信道、能力字段、位置/RSSI 趋势与接入后台核对；信道占用率高可能来自微波炉、蓝牙或其他非 Wi-Fi 能量，纯 Beacon 帧计数只反映 Wi-Fi 管理帧密度而非射频全能量（频谱层判断见 R-RF-14 SDR 与 R-RF-16）。
- ATT&CK：伪造同 SSID Beacon/响应实施 Rogue AP/Evil Twin 并诱使客户端接入时，滥用方向可关联 `T1557`（Adversary-in-the-Middle，写规则时核对子技术）与私接硬件场景下的 `T1200`（Hardware Additions）；被动抓包与离线 `tshark` 统计命令本身无攻击映射，具体信道欺骗/WIPS 规避规则编号写卡时核对。
- 脱敏与核对清单：1）采集前确认 `<MON_IFACE>` 已固定在授权信道、时长 `<SECONDS>` 有限；2）统计优先输出信道计数、OUI/type 频次等聚合值，不导出原始 SSID/MAC 列；3）必须保留样本时把 pcap 视为敏感数据限制权限并在核对后清理，不在仓库提交真实抓包；4）核对 `io,phs` 无大量 `_ws.malformed`、抓包时间窗连续；5）记录观测点位置/天线朝向（便于 R-DEEP-035 的 RSSI/TDoA 研判），确认多 AP 射频差异与负载均衡解释后，再把偏离项交 [检测观测](检测观测.md)（R-RF-16）与 [WIDS/WIPS 与 Rogue AP 机制](../../机制长文/WIDS_WIPS与RogueAP机制.md) 复核。

## 来源与许可

- 证据状态：`文档核对`（本机核对 `tshark` 4.6.9 字段表、枚举值表与离线 `-Y`/`-T fields`/`-z` 统计语法及合成帧输出；`iw` 6.17 仅核对版本与无 PHY 输出；未在真实无线接口被动采集，整体非靶场实测）。
- 上游源码与许可（取得时间均为 2026-12-24，原样归档于本目录 `上游原文/`，独立归档，不并入自写 MIT 内容）：
  - Wireshark <https://github.com/wireshark/wireshark>，提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`，GPL-2.0-or-later：[packet-ieee80211.c](上游原文/wireshark/packet-ieee80211.c)、[packet-ieee80211-radio.c](上游原文/wireshark/packet-ieee80211-radio.c)、[COPYING](上游原文/wireshark/COPYING)。
  - `iw` <https://git.kernel.org/pub/scm/linux/kernel/git/jberg/iw.git>，提交 `974751d4fd466b91892826908866050baa62dc3c`，ISC 许可（本卡仅用其接口/驱动只读查询工具）：[COPYING](上游原文/iw/COPYING)。
- 适用条件：仅对自有设备、隔离靶场或书面授权的频段做被动接收与离线分析；被动捕获仍会收到邻近非目标设备的帧，必须遵守最小化留存与脱敏要求。本卡补写文字与组织采用 MIT；上游源码按各自 GPL/ISC 许可独立保存。
