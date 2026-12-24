# WIDS/WIPS 与 Rogue AP 机制（R-DEEP-035）

## 范围与证据说明

本文解释无线入侵检测/防御系统（WIDS/WIPS）围绕 Rogue AP、Evil Twin、Karma/Mana 的识别依据，传感器布点与时钟同步要求，WIPS 主动遏制的副作用与授权边界，以及 RSSI 与 TDoA 两种射频定位原理的误差来源。证据状态为 `来源报告`：依据 NIST 官方出版页摘要（NIST SP 800-94、SP 800-153）与开源 Kismet 的 WIDS 检测源码静态核对整理，未部署商业 WIPS 做主动遏制、未在靶场实测 RSSI 测距或 TDoA 定位误差。日常离线核对命令见 [检测观测（R-RF-16）](../命令卡/无线命令卡/检测观测.md)，被动指纹字段见 [Wi-Fi 指纹与信道观测](../命令卡/无线命令卡/WiFi指纹与信道观测.md)，PMF/SA Query 字段见 [WPA3 与 PMF 能力识别](../命令卡/无线命令卡/WPA3与PMF能力识别.md)。

## 一、Rogue AP、Evil Twin 与 Karma/Mana 的区别

- **Rogue AP（未授权接入点）**：判定轴是「资产与接入授权」——未经过无线控制器/授权台账登记的 AP，例如私接到办公交换机或路由器下的家用路由器、随身 Wi-Fi 或被遗忘的老 AP。Rogue AP 不一定模仿任何现有 SSID，因此单靠 SSID 白名单抓不到所有 Rogue AP，必须叠加有线侧上联端口与 BSSID/MAC 台账。
- **Evil Twin（邪恶双胞胎）**：判定轴是「欺骗与诱连」——故意使用与合法 WLAN 相同（或视觉近似）的 SSID、相同/伪造的 BSSID 或相近加密配置，诱导客户端或用户接入以实施中间人、钓鱼门户或凭据收集。Evil Twin 可以是 Rogue AP 的一种，也可以在射频范围外借信号放大/近场放置实现；其后续目的是中间人，典型攻击框架方向见 MITRE ATT&CK `T1557`（Adversary-in-the-Middle）。
- **Karma 与 Mana/SSID 池**：Karma 类设备的核心行为是回应客户端 Probe Request 中它从未在 Beacon 中广播过的网络名，诱使开启了自动连接（已知网络列表匹配）的客户端主动接入；Mana/Wi-Fi PineAP 类实现进一步广播一整池 SSID 或对大量 Probe 定向应答。开源检测实现把这个定义直接写进了告警文本与数据结构：
  - Kismet `phy_80211.cc`（[phy_80211.cc](上游原文/kismet/phy_80211.cc)）L467–471 注册 `DOT11KARMA` 告警，原文描述为 `"An access point answered probe requests for several networks it never advertises in its beacons, often the networks nearby clients probed for"`，并说明触发形态包含 `"one BSSID broadcast-beaconing many different networks (a pool of SSIDs)"` 与 `"many BSSIDs beaconing with one shared sequence number counter"`。
  - 同文件 `kis_80211_phy::handle_seq_stream` 相关分支（L6306–6310）在告警文本中给出判据本质：`"beacon with one shared sequence number counter, so one radio is posing as at least"` 多个接入点——多个 BSSID 的 Beacon 帧共用同一个无线发送序列号计数器，说明底层是一副射频在轮流冒充多个 AP。源码同时写明误报排除条件：开放 `dot11.karma.ignore_bssids` 可忽略特例，普通多 BSSID 集与 Wi-Fi Direct 在判定前先做排除。

## 二、上游 WIDS 检测实现拆解：Kismet 告警体系

### 2.1 静态告警规则与源码依据

Kismet 是被动式 802.11 监测与 WIDS 告警实现，本身以监听抓包为主，不依赖主动向网络注入包就能完成下列识别（各告警注册于 `kis_80211_phy` 初始化段，链接到本库原样归档文件）：

| 告警注册名与行号 | 上游源码原文摘录（短语） | 识别机制与典型用途 | 主要误报来源 |
| --- | --- | --- | --- |
| `CHANCHANGE`（L330–334） | `"An access point has changed channel... may also indicate a spoofed or 'evil twin' network"` | 同一 BSSID/SSID 的工作信道突然变化；捕捉把客户端往监听者信道引的信道切换或伪造 AP | 企业 AP 自动信道规划、DFS 雷达检测强制换信道、运维改信道 |
| `BCASTDISCON`（L338–342） | `"A broadcast disconnect packet forces all clients on a network to disconnect... typically a broadcast disconnect indicates a denial of service attack or an attempt to attack the network encryption by forcing clients to reconnect"` | 广播地址作为目的地址的解除连接帧（配合 `disassoc`/`deauth` 统计），常用于解除认证洪泛或诱导重连抓握手 | AP 重启/维护广播断连、部分环境偶发广播管理帧；需看速率与持续时长 |
| `CRYPTODROP`（L354–358，内部变量名 `alert_wepflap_ref`） | `"A previously encrypted SSID has stopped advertising encryption... more likely indicates some form of network spoofing or 'evil twin' attack"` | 原本加密宣告的 SSID 突然不再带加密 IE/隐私位；检测降级开放或加密剥离型 Evil Twin | 运维计划内把网络改开放（如开放 OWE 改造过渡期）、配置同步错误 |
| `ADVCRYPTCHANGE`（L421）与 `BEACONRATE`（L413） | `"A SSID has changed the advertised supported encryption standards"`；`"The advertised beacon rate of a SSID has changed"` | 追踪 SSID 宣告的加密标准或 Beacon 间隔变化 | 固件升级、WPA2/WPA3 过渡配置调整、负载优化 |
| `APSPOOF`（L396–400） | `"Kismet may be given a list of authorized MAC addresses for a SSID. If a beacon or probe response is seen from a MAC address not listed in the authorized list, this alert will be raised"` | 按 SSID 绑定授权 BSSID/MAC 白名单；对 Evil Twin 最直接，不依赖流量异常阈值 | AP 换新维修、RMA 更换设备、mesh/多射频扩展新增 BSSID、BSSID 随机化未登记 |
| `DOT11KARMA`（L467） | 见第一节引用；判定参数在 `phy_80211_karma.h` | 识别回应未广播 SSID、广播 SSID 池或共享序列号计数器的 Karma/Mana 设备 | 见 2.2 的源码级排除规则 |

### 2.2 Karma 判定的阈值与误报抑制细节（`phy_80211_karma.h`）

把告警规则读到数据结构层，才能解释为什么有些环境乱报、有些漏报。[phy_80211_karma.h](上游原文/kismet/phy_80211_karma.h) 给出了完整判据：

- **触发原因位**（L123–131）：`enum class reason : uint8_t { none = 0, answers = 1, pool = 2, both = 3, seq_stream = 4 };` 分别对应「回应了未广播的 Probe 网络」「广播 SSID 池」「两者兼有」与「共享序列号计数器流」。
- **计数器维度**（L139–151，`struct counts`）：`unbeaconed`、`matched`、`directed`、`pool`（不同广播 SSID 数）、`answered_pool`、`flood`（时间窗内新增广播 SSID 洪泛数）。
- **核心判据**（L225–239，`fire_reason` 与 `should_fire`）：源码注释写明 `"Answers for SSIDs the BSSID beacons too never fire: an AP beacons and answers for each of its own networks. A pool fires on its own."`——即 AP 对自己 Beacon 里广播过的 SSID 做应答**不计入**可疑 `answers` 分支；只有满足 `less_allowance(c.matched, hidden_allowance) >= p.min_matched` 或 `unbeaconed` 阈值、`pool` 池大小阈值（`min_pool`）或洪泛窗口（`flood`）才置位 `reason`。误报边界由此可推：企业 AP 广播多个自身 SSID 属于正常；只有当抓包端因为信道跳频/截断**漏看了它的 Beacon**、却看到了它对另一 SSID 的 Probe Response 时，才可能把正常 AP 误判为「回应未广播 SSID」——这是多信道跳频 WIDS 最常见的假阳性根因。
- **隐藏 SSID 与 Wi-Fi Direct 排除**（L195–202，`ignored_ssid`）：`ssid_len == 0 || blank || ssid.empty()` 以及 `ssid.substr(0, 7) == "DIRECT-"` 的 SSID 直接不计入池计数；隐藏 SSID 宽限上限 `max_hidden_allowance = 1`（L219），池宽限 `min_pool_beaconer = 2`、`pool_evident_twice = 3`（L155–159），洪泛窗口 `flood_span_s = 5` 秒（L162）。这说明单一隐藏 SSID 或多 SSID 少量改名不应直接报 Karma，但多个不同隐藏/非隐藏 SSID 池组合仍可能命中池分支。
- **时间戳处理缺陷**（L172–175）：源码注释明确写 `Clocks of different sources aren't compensated`——不同时间来源的时钟差不做补偿，窗口判断依赖本地单调处理。多传感器合并日志时，若采集器时钟漂移或时区不一致，「Probe 在前、Response 在后」的时间窗关联会错位（与 R-RF-16 强调的统一 UTC/时区要求一致）。

## 三、传感器布点与多源关联

1. **体系定位的官方依据**：NIST SP 800-94《Guide to Intrusion Detection and Prevention Systems (IDPS)》（Scarfone & Mell，2007-02-20，<https://csrc.nist.gov/pubs/sp/800/94/final>）官方摘要明确把 IDPS 分为四类：`"four classes of IDPS: network-based, wireless, network behavior analysis software, and host-based"`——wireless（无线 IDPS）是与网络层 NIDS 并列的独立类别，其观测面（无线管理帧、BSSID/SSID、射频信道）是有线 NIDS 看不到的。NIST SP 800-153《Guidelines for Securing Wireless Local Area Networks (WLANs)》（Souppaya & Scarfone，2012-02-21，<https://csrc.nist.gov/pubs/sp/800/153/final>）官方摘要强调 WLAN 安全依赖组件在整个生命周期（`"from initial WLAN design and deployment through ongoing maintenance and monitoring"`）的安全，并给出 `"recommendations for WLAN security configuration and monitoring"`。
2. **传感器布点原则**：
   - **覆盖优先于跳频速度**：固定信道常驻传感器不漏 Beacon/帧，但单点只看到一个信道；多传感器按授权信道表分工（2.4 GHz 注意 1/6/11 重叠、5 GHz 区分 DFS 与非 DFS 段、6 GHz 覆盖 WPA3/OWE 强制段）。只做快速跳频轮询的传感器会在切换间隙漏掉 SAE Commit 或 SA Query 配对帧（相关帧字段见 [WPA3与PMF能力识别](../命令卡/无线命令卡/WPA3与PMF能力识别.md)），制造「看到了 Probe Response 没看到 Beacon」的 Karma 假阳性。
   - **空间几何覆盖**：出入口、楼层边界、地下/电梯井、弱电间与机房周边、停车场及建筑外立面可接近面单独布点。把传感器只放在办公室正中央会让外围停车场/走廊私接设备 RSSI 极低、漏报严重；同理把传感器贴金属机柜或厚墙内侧会改变其 RSSI 基线。
   - **时钟同步与元数据**：采集器开启统一时区并做时间同步（关联分析用 NTP 可接受秒级/百毫秒级误差；TDoA 需要专门的纳秒级同步，不能用普通 NTP 代替，见第五节）；旁挂监听接口与自身管理接口隔离，记录采集器编号、天线位置、信道、增益与固件版本。
   - **有线侧联动定位上联口**：无线侧告警（未知 BSSID 宣告企业 SSID）到有线侧收敛的路径是：在企业接入交换机查 BSSID/MAC 或 OUI 出现的端口 -> 核对端口描述/VLAN/LLDP 邻居 -> 若是接入交换机下联口则核对所接终端/小路由器 -> 与 DHCP/802.1X 日志交叉（企业认证字段与信任边界见 [8021X/EAP/EAPOL 与 RADIUS](8021X_EAP_EAPOL与RADIUS.md)，具体离线日志过滤见 [R-RF-16](../命令卡/无线命令卡/检测观测.md)）。

## 四、WIPS 主动遏制的机制、副作用与授权边界

### 4.1 两类遏制路径

- **有线侧遏制（优先）**：由 NAC/无线控制器/网管向交换机下发端口关闭、VLAN 隔离或 MAC 过滤，阻断 Rogue AP 上联。优点是不占用射频、不影响合法无线客户端；风险在于若把上联口误判为合法 AP 或汇聚链路，会造成业务中断。执行前必须做端口反查（LLDP/端口 MAC 表/端口描述）与双人确认。
- **无线侧主动遏制**：WIPS 通过发送伪造的解除认证/解除关联（deauth/disassoc）帧或持续占用信道的射频帧，试图让客户端放弃 Rogue/Evil Twin 并阻止其重连。它本质上是在射频空间主动发射管理帧，已经超出「被动监控」范围。NIST SP 800-94（2007 年）与 SP 800-153（2012 年）所描述的无线 IDPS/监测背景早于或刚起步于 802.11w 管理帧保护（PMF，2009 年后普及），不能把早期资料里的射频反制效果直接套到现代 WPA3 网络。

### 4.2 PMF 时代的效果边界与副作用

- **PMF 对射频遏制的限制**：PMF 启用且强制（Beacon `mfpr == 1`）后，客户端会验证 Deauth/Disassoc 的完整性保护，**未受保护的伪造 Deauth 被客户端忽略**（帧 Protected flag 核对方法见 [WPA3与PMF能力识别](../命令卡/无线命令卡/WPA3与PMF能力识别.md) 中 `wlan.fc.protected == 0` 过滤；状态机细节见 [OWE 与 PMF 802.11w](OWE与PMF80211w.md)）。结果：
  - 对 WPA3-Only/PMF 强制客户端，WIPS 伪造 deauth 基本打不断连接，却可能在网络上制造大量未保护管理帧告警与垃圾帧。
  - 若 Evil Twin 本身就是伪装的开放/OWE 过渡网络（OWE 客户端未关联前的管理帧或未开 PMF 的设备），射频压制可能「按下葫芦浮起瓢」，把客户端从 Evil Twin 赶回合法网络的过程中反而增加其重连到信号更强伪造 SSID 的窗口。
  - 客户端在收到未保护 Deauth 时会按机制发起 SA Query 验证对端是否在线（hostap 超时记录见 R-DEEP-034 引用的 `sta_info.c` `ap_check_sa_query_timeout`）；WIPS 大量伪造 deauth 会人为触发 SA Query 与重认证流量，推高 802.1X/RADIUS 与 SAE 计算负载。
- **副作用清单**：误伤同 SSID/邻近信道合法网络与邻区第三方 WLAN；VoIP/会议/工业无线终端短时掉话或重连；AP 信道利用率飙升、重认证与 DHCP 风暴；刺激攻击者改用隐藏 SSID、跳频或更高功率躲避；对现场合法网络造成可用性损失与证据污染（抓包里混入 WIPS 自己发出的帧，难与攻击帧区分）。
- **授权与生产边界**：
  1. 默认只做被动 WIDS 告警 + 有线端口处置 + 物理查找；主动射频 WIPS 在生产网络默认关闭，除非完成书面专项授权与法规/无线电管理审查。
  2. 授权文件须写明楼层/区域、信道频段、目标 SSID/BSSID 白名单与黑名单边界（明确保护邻区 SSID 与合法 BSSID）、允许帧类型与最大速率、起止时间窗、值守人与立即停止方式。严禁对办公楼外可覆盖的邻区第三方 AP/客户端做 deauth 或射频压制。
  3. 验证主动遏制功能只在屏蔽箱/法拉第笼或物理隔离的靶场 SSID 上进行，目标写占位符 `<TARGET_BSSID>` 前先在配置里核对只匹配自有测试 SSID；配置 BSSID 黑名单/忽略白名单后先空跑核对命中列表再开启。
  4. 审计与回滚：每次主动动作记录操作者、时间窗、源接口 MAC、目标 BSSID/信道、发送计数与 WIDS 告警 ID；预置一键停用脚本、超时自动关闭（例如最长运行 `<TIMEOUT_MIN>` 分钟）与接口托管模式恢复步骤，测试后清理虚拟接口（与 [R-RF-16](../命令卡/无线命令卡/检测观测.md) 的 `iw dev` 收尾核对一致）。

## 五、RSSI 与 TDoA 定位原理与误差

### 5.1 RSSI 定位：模型、阈值与局限

- **基本原理**：接收信号强度指示 RSSI（单位 dBm，无线链路中以负值表示，如 `-50` 强于 `-80`）随距离增加而衰减。工程近似常用对数距离路径损耗模型：`d = d0 × 10^((P0 − RSSI)/(10n))`，其中 `d0` 为参考距离，`P0` 为在 `d0` 处标定的接收功率，`n` 为路径损耗指数（自由空间约 `n ≈ 2`，有墙体/家具/人员的室内环境常见 `n` 在 `2.5–4` 以上）。按该模型变形 `d/d0 = 10^(ΔP/(10n))` 估算：当接收功率相对参考值下降 10 dB（`ΔP = 10`）时，`n=2` 对应距离变为参考距离的 `10^0.5 ≈ 3.16` 倍，`n=4` 对应 `10^0.25 ≈ 1.78` 倍——核心结论是：**同样 10 dB 的 RSSI 差在不同遮挡环境下对应的距离比不同，单点 RSSI 不能脱离环境标定直接换算米数**。
- **为什么单点 RSSI 不能当精确坐标**：
  - 多径与阴影衰落：人在 AP 与传感器之间走过、金属货架反射，可让 RSSI 瞬时波动数 dB 到十余 dB。
  - 发射功率与天线差异：RSSI 取决于发射端功率与天线方向图，不能只靠 RSSI 判断发射源距离——一个近距离低功率 AP 的 RSSI 可能低于远处高功率 AP。
  - 功放放大信号：Kismet 的 `OVERPOWERED` 告警（`phy_80211.cc` L493，`"Signal levels are abnormally high, when using an external amplifier this could indicate that the gain is too high"`）直接提醒外部功放既会虚增 RSSI 又可能让接收机过载丢帧。
  - 采集卡差异：不同传感器网卡的接收灵敏度与天线增益不同，未经统一增益校准不能直接拿两台传感器的 RSSI 数值做三角定位。
- **可用姿势**：RSSI 适合粗排序（「越来越近」的行走逼近趋势、多个固定点间信号梯度方向）与异常提示（某授权固定 AP 的 Beacon RSSI 在同一传感器同一位置长期基线外突然增强/衰减，提示位置变化或假冒源靠近）。现场逼近定位应结合定向天线扫向 + 信号强度梯度 + 有线端口位置收敛。

### 5.2 TDoA 定位：几何、时钟与同步门槛

- **几何原理**：TDoA（Time Difference of Arrival，到达时间差定位）不要求知道发射端何时发包，而要求多个位置已知的接收站在**同一时刻基准**下记录**同一帧**的到达时间戳 `t_i`。两个站 `i, j` 的时差 `Δt_ij = t_i − t_j` 对应距离差 `Δd_ij = c × Δt_ij`（`c` 为光速，约 `3×10^8 m/s`），几何上是一条以两站为焦点的双曲线；平面定位（2D）至少需要 **3 个非共线**接收站形成两条独立双曲线求交点，三维（3D）或提高鲁棒性通常需要 4 个及以上站点。
- **时钟精度门槛**：光速对应关系约为 **1 μs 时差 ≈ 300 m 距离差**。因此：
  - 普通 NTP 同步（毫秒级到几十毫秒级抖动）对应数百公里级距离误差，完全不能用于室内 TDoA。
  - 室内米级乃至十米级定位通常要求传感器间时间同步误差在**几十到几百纳秒级**（对应数米到百米级单程误差上限），需要 PTP（IEEE 1588）硬件时间戳、专用有线同步分配、GPS/GNSS 驯服时钟或共视同步，并且同步链路本身的非对称延迟要校准。
- **射频与信号侧误差**：非视距（NLOS）传播——电波经墙体/天花板反射后才到传感器，到达时间系统性偏晚，产生正的伪距误差；多径效应使帧相关峰展宽或畸变；各传感器射频前端、电缆长度与滤波器群延迟不同，必须做通道间固定延迟标定；时间戳打点位置（PHY 硬件时间戳 vs 驱动/mac80211 软件时间戳）精度差异很大；传感器若不在同一信道或未同时捕获同一帧（跳频错开、丢帧、FCS 错误帧未记录时间戳）就无法组成 TDoA 方程组。 Beacon 周期发送（常见 Beacon interval 约 100 TU，但可能有微小抖动或节流）虽便于周期定位，也限制更新率。
- **综合结论**：RSSI 给趋势和粗筛，TDoA 在严格同步与标定的覆盖网内给相对准确坐标，但两者都容易受 NLOS、增益与信道切换影响。工程上最可靠的处置闭环仍是「无线告警 -> 有线端口定位上联 -> RSSI/信道缩小区域 -> 现场天线逼近与目视核对标签」，任何单一射频数值都不足以作为直接断网/报物业的依据。

## 六、检测观测与核对清单

### 6.1 信号与日志字段对照

| 观测面 | 关键信号/字段 | 关联位置与工具 |
| --- | --- | --- |
| Beacon/Probe 能力异常 | `wlan.ssid`、`wlan.bssid`、`wlan.rsn.akms.type`、`wlan.rsn.capabilities.mfpc/mfpr`、`wlan.tag.number`/`wlan.tag.oui`/`wlan.tag.vendor.oui.type`、`wlan.fixed.beacon` | 字段提取命令见 [WiFi指纹与信道观测](../命令卡/无线命令卡/WiFi指纹与信道观测.md) |
| 信道与功率元数据 | `wlan_radio.channel`、`wlan_radio.signal_dbm`、`wlan.ds.current_channel`、`wlan.ht.info.primarychannel` | radiotap 字段来源见 `packet-ieee80211-radio.c`（R-DEEP-036 上游归档） |
| 解连与动作帧洪泛 | `wlan.fc.type_subtype`（`0x000c` deauth、`0x000a` disassoc、`0x000d` action）、`wlan.fc.protected`、`wlan.fixed.reason_code`、`wlan.fixed.category_code`（8 SA Query、136 SA Query error）、`wlan.fixed.action_code` | 离线过滤模板见 [R-RF-16](../命令卡/无线命令卡/检测观测.md) 与 [R-DEEP-034](../命令卡/无线命令卡/WPA3与PMF能力识别.md) |
| 设备/固件行为指纹 | Karma 的 `answers`/`pool`/`seq_stream` 计数、`ignored_ssid` 排除命中、Beacon 定向单播（`wlan.da` 非广播） | Kismet `phy_80211_karma.h` L125–240 与 `phy_80211.cc` L481 |
| AP/控制器与企业认证日志 | 非法 BSSID 接入事件、客户端认证失败/重关联、RADIUS Access-Request/Reject、NAS-IP-Address/Calling-Station-Id（字段核对以现场设备文档为准）、AP 射频信道变更日志 | 有线侧对照 [8021X_EAP_EAPOL与RADIUS](8021X_EAP_EAPOL与RADIUS.md) |
| 有线交换侧 | 端口 MAC 表变化、新 BSSID OUI 出现在接入端口、交换机端口 up/down 与 PoE 功率异常、LLDP 邻居变化 | 用端口台账核对是否私接 Rogue AP |

### 6.2 误报边界汇总

- **合法运维窗口**：AP 固件升级、信道自动优化/DFS 切换、WPA2/WPA3 过渡配置变更、设备 RMA 换机都会触发 `CHANCHANGE`、`ADVCRYPTCHANGE`、`APSPOOF`、`BEACONRATE` 等；要求变更单时间窗联动抑制，但抑制单本身要审计。
- **多 SSID 与隐藏网络**：按 `phy_80211_karma.h` 源码逻辑，正常 AP 对自己 Beacon 过的 SSID 的 Probe Response 不应触发 Karma `answers`；触发往往说明抓包端漏了该 AP 的部分 Beacon（跳频/信号弱/信道宽度未设对），因此**先排除观测盲区再定 Rogue**。隐藏 SSID（空或全 0）与 `DIRECT-` 前缀按源码排除。
- **PMF 下的 deauth 指标**：开启 PMF 后，旁路抓包仍可能抓到空中伪造的未保护 deauth（攻击者照发），但客户端与 AP 日志里没有对应断开——区分「空中有伪造帧但未生效」与「真实断连」要看 `wlan.fc.protected` 与控制器客户端会话事件是否成对出现，避免把未生效的攻击噪声报成业务中断。
- **RSSI 异常增强**：相邻办公室新装合法大功率 AP 或客人把手机热点放在传感器附近都会增强 RSSI，结合 BSSID/白名单与信道一致性再定性。
- **时间偏差**：跨传感器合并告警先检查 NTP 偏移与帧时间戳来源（`karma.h` L172–175 提示多源时钟不做补偿）。

### 6.3 ATT&CK 对应与核对清单

- ATT&CK 对应：Evil Twin 诱导接入并实施中间人滥用方向对应 `T1557`（Adversary-in-the-Middle，具体子技术在写规则时按采集证据核对，如网络嗅探/凭据类子技术不默认绑定）；私接物理 Rogue AP 硬件接入网络可关联 `T1200`（Hardware Additions）。针对 deauth 拒绝服务、WIPS 规避、无线信道干扰的具体 ATT&CK 技术/子技术编号：**写卡时核对**（不同 ATT&CK 版本与 Enterprise/ICS 矩阵归属不同，不在本文硬套）。被动传感器与本文分析流程本身不产生攻击行为映射。
- 核对清单：
  1. 资产台账：已登记自有 SSID、授权 BSSID/OUI 范围、AP 型号/固件、上联交换机与端口对应表。
  2. 传感器覆盖：核对部署图是否覆盖出入口、边界、弱电间与外围走廊；确认传感器当前锁定信道列表没有长期漏掉重点信道。
  3. 时钟核对：检查各传感器与日志服务器时钟偏移在毫秒级以内（仅用于关联）；若做 TDoA，另核 PTP/GNSS 锁定状态与通道延迟标定记录。
  4. 白名单基线：确认 `APSPOOF` 类规则使用最新授权 BSSID 列表，BSSID 随机化策略与 AP 重启后的派生规则已考虑。
  5. PMF 基线：从 Beacon 基线确认各 SSID 的 `mfpc`/`mfpr` 预期值，标记开启 PMF 后预期效果变化（射频 deauth 遏制降级）。
  6. 主动遏制审批：生产环境确认 WIPS active containment 默认关闭；若开启，核对授权文件、SSID/BSSID 精确匹配、白名单忽略项、速率上限、超时自动停止与审计日志落盘。
  7. 处置回滚与证据留存：有线隔离端口前确认无合法级联；保留告警触发原始 pcap 片段（脱敏副本用于分享，原始件限制权限留存），并记录处置后 Beacon/客户端关联恢复情况。
  8. 复核入口：离线帧字段核对链接 [R-RF-16](../命令卡/无线命令卡/检测观测.md) 与 [R-DEEP-034](../命令卡/无线命令卡/WPA3与PMF能力识别.md)；公开 WPA2/WPA3/WPS 测试案例的授权边界见 [WiFi 公开案例对照](../案例与复现边界/WiFi公开案例对照.md)。

## 来源与许可

- 证据状态：`来源报告`（公开 NIST 官方出版页摘要与开源 Kismet 源码交叉核对；未本机部署 WIPS 做主动遏制，未实测 RSSI/TDoA 误差数据）。
- 公开报告与标准资料（取得时间均为 2026-12-24）：
  - NIST SP 800-94《Guide to Intrusion Detection and Prevention Systems (IDPS)》，Scarfone, K. & Mell, P.，发布日期 2007-02-20，官方出版页 <https://csrc.nist.gov/pubs/sp/800/94/final>，PDF DOI <https://doi.org/10.6028/NIST.SP.800-94>；引用官方公开摘要中无线 IDPS 分类表述，说明其 2007 年出版背景（早于 PMF 普及）。版权归 NIST，按引用规范注明出处，未全文复制 PDF。
  - NIST SP 800-153《Guidelines for Securing Wireless Local Area Networks (WLANs)》，Souppaya, M. & Scarfone, K.，发布日期 2012-02-21，官方出版页 <https://csrc.nist.gov/pubs/sp/800/153/final>，PDF DOI <https://doi.org/10.6028/NIST.SP.800-153>；引用官方公开摘要中生命周期配置与监测表述，未全文复制 PDF。
- 上游源码（2026-12-24 浅克隆并原样复制，独立归档，不并入自写 MIT 内容）：Kismet <https://github.com/kismetwireless/kismet>，提交 `302919346a63f051bfb147bdc4a6f4256d911817`，GPL-2.0-or-later（文件头声明 version 2 or later），库内文件 [phy_80211.cc](上游原文/kismet/phy_80211.cc)、[phy_80211_karma.h](上游原文/kismet/phy_80211_karma.h) 与 [LICENSE](上游原文/kismet/LICENSE)，说明与 SHA-256 清单见 [上游原文 README](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。hostap SA Query 状态机引用同库 hostap 2.11 归档（BSD 许可，见 [R-DEEP-034](../命令卡/无线命令卡/WPA3与PMF能力识别.md)）。
- 适用条件：本文与 Kismet 源码引用仅用于授权企业/自有无线网络的防御建设、WIDS 规则理解与隔离靶场测试；任何主动射频遏制或定位设备布设均须符合当地无线电管理法规并取得网络所有者书面授权。本文补写文字与组织采用 MIT。
