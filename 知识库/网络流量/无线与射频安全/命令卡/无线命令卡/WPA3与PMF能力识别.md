# WPA3/PMF/OWE/SA Query 能力识别（R-DEEP-034）

- 服务：WPA3（SAE）、PMF（802.11w）、OWE 与 SA Query 无线能力识别与离线帧核对 ｜ 端口：无固定 IP 端口（无线管理/认证/动作帧；本卡 tshark 仅离线读取文件） ｜ 动作：用 `iw`/`nmcli` 查本机驱动与连接配置的 SAE/OWE/PMF 能力，用 `tshark` 离线过滤 SAE、PMF、OWE 与 SA Query 帧并核对字段 ｜ 工具：`iw` 6.17、`nmcli` 1.58.1、`tshark` 4.6.9、`xxd` ｜ 适用系统与版本：Linux + nl80211 无线驱动（本机 WSL2 已核对 `iw` 6.17、`nmcli` 1.58.1、`tshark` 4.6.9；无无线 PHY，NetworkManager 未运行） ｜ 前提：仅查本机能力/配置或对自有授权 AP 的离线抓包做被动分析；本卡命令不发送无线帧、不切换信道、不破解口令；抓包与配置须脱敏，不含真实 SSID/MAC 写入示例 ｜ 占位符：`<CAPTURE_FILE>`、`<PHY_NAME>`、`<MON_IFACE>`、`<CONN_NAME>`、`<BSSID>` ｜ 证据状态：文档核对

## 范围与相关入口

本卡把「本机/配置支持的 WPA3 能力」与「AP Beacon 宣告的能力」分开核对，补 [WPA离线测试](WPA离线测试.md)（R-RF-04）与 [WPS测试](WPS测试.md)（R-RF-05）中「`hashcat` mode 22000 为什么无哈希」的能力判据，离线抓包方式见 [airodump](airodump.md)（R-RF-02）与 [无线网卡与监听](无线网卡与监听.md)（R-RF-01）。OWE 与 PMF 状态机细节见 [OWE 与 PMF 802.11w](../../机制长文/OWE与PMF80211w.md)，SAE 机制见 [802.11ax/be 与 WPA3-SAE](../../机制长文/80211ax_be与WPA3_SAE.md)，上游文件与哈希见 [上游原文说明](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 机制与材料拆解

1. **驱动能力不等于 AP 能力（`iw`）**：上游 `iw` 源码 [info.c](上游原文/iw/info.c) L813–814 在解析 `NL80211_FEATURE_SAE` 时打印 `printf("\tDevice supports SAE with AUTHENTICATE command\n")`，L143/L157 另列 `SAE_OFFLOAD`（`SAE offload support`）与 `SAE_OFFLOAD_AP`（`AP mode SAE authentication offload support`）。这些条目说明本机 PHY/驱动能否用 nl80211 `AUTHENTICATE` 完成 SAE，不证明周边任何 AP 支持 SAE。L621–624 遍历 `NL80211_ATTR_CIPHER_SUITES` 打印支持的密码套件，同理属于本机 PHY 能力。
2. **扫描输出中的 AKM 编号（`iw/scan.c`）**：[scan.c](上游原文/iw/scan.c) L872–873 `case 8: printf("SAE");`、L900 `case 18` 输出 `"OWE"`、L909 输出 `"SAE-EXT-KEY"`（对应 tshark 值表 AKM type 24），L873 附近 `case 9` 为 `"FT/SAE"`。同文件 L1079–1081 打印 `Group mgmt cipher suite:`（组管理密码套件，PMF 保护管理帧所用的 BIP 套件），与 tshark 的 `wlan.rsn.gmcs.type` 对应（Wireshark 值表 `6` 为 `BIP (128)`，即 BIP-CMAC-128；`11/12/13` 为 GMAC/CMAC-256 等变体）。
3. **MFPR/MFPC 位掩码对照**：`iw` [scan.c](上游原文/iw/scan.c) L1047–1050 写为 `if (capa & 0x0040) printf(" MFP-required");` 与 `if (capa & 0x0080) printf(" MFP-capable");`；Wireshark [packet-ieee80211.c](上游原文/wireshark/packet-ieee80211.c) L51741–51750 注册字段时同样给出 `wlan.rsn.capabilities.mfpr` 掩码 `0x0040`（`Management Frame Protection Required`）与 `wlan.rsn.capabilities.mfpc` 掩码 `0x0080`（`Management Frame Protection Capable`）。因此在 `tshark -Y` 中直接写 `wlan.rsn.capabilities.mfpc == 1` 或 `== 0`，不要自行对 `wlan.rsn.capabilities` 原始数值猜位。
4. **SAE、OWE 与过渡模式字段（`packet-ieee80211.c`）**：[packet-ieee80211.c](上游原文/wireshark/packet-ieee80211.c) L51706 注册 `wlan.rsn.akms.type`（`Auth Key Management (AKM) type`），本机 `tshark -G values`（4.6.9）值表为 `2=PSK`、`6=PSK (SHA256)`、`8=SAE (SHA256)`、`9=FT using SAE (SHA256)`、`18=Opportunistic Wireless Encryption`、`24=SAE (GROUP-DEPEND)`。OWE 的 Diffie-Hellman 参数是扩展元素而非普通 tag：`packet-ieee80211.c` L705 `#define ETAG_OWE_DH_PARAMETER 32`（外层元素 `wlan.tag.number == 255`，扩展号字段 `wlan.ext_tag.number`，注册于 `wlan.ext_tag.number` `Ext Tag Number`），`dissect_owe_dh_parameter`（L37270–37291）先检查 `len < 2` 并报 `"OWE: Diffie-Hellman Parameter must be at least 2 octets long"`，随后以 `tvb_get_uint16(tvb, offset, ENC_LITTLE_ENDIAN)` 读取 2 字节 `group`，其余字节作为 `public_key`（字段 `wlan.ext_tag.owe_dh_parameter.group` / `wlan.ext_tag.owe_dh_parameter.public_key`）。OWE Transition Mode 走 WFA 厂商元素（OUI `50:6f:9a`，subtype `28`），`dissect_owe_transition_mode`（L21317–21349）按 6 字节 BSSID、1 字节 `ssid_len`、SSID 与可选 `band_info`/`channel_info` 顺序解析，产出 `wlan.wfa.ie.owe.bssid`、`wlan.wfa.ie.owe.ssid_length`、`wlan.wfa.ie.owe.ssid`、`wlan.wfa.ie.owe.band_info`；[RFC 8110](../../机制长文/上游原文/RFC/rfc8110.txt) 规定 AKM 18 与 OWE 元素语义。SAE 扩展元素字段 `wlan.ext_tag.sae.password_identifier`（口令标识符）与 `wlan.ext_tag.sae.anti_clogging_token`（防拥堵令牌）用于区分普通 SAE 认证帧与带负载保护/口令标识的帧。
5. **SA Query 帧**：`packet-ieee80211.c` L1326 `#define CAT_SA_QUERY 8`，L1528–1530 定义 `SA_QUERY_REQUEST 0`、`SA_QUERY_RESPONSE 1`（显示字符串见 L2763–2764 `"SA Query Request"` / `"SA Query Response"`），L2485 另有 `{0x80 | CAT_SA_QUERY, "SA Query (error)"}`（即 category `136`）。帧外层为 Action（`wlan.fc.type_subtype == 0x000d`），固定字段为 `wlan.fixed.category_code`、`wlan.fixed.action_code`、`wlan.fixed.transaction_id`（Transaction Id，L50248 注册）与 `wlan.fc.protected`（Protected flag）。hostap 侧状态机（复用本库已归档 `机制长文/上游原文/hostap_2_11/src/ap/sta_info.c`）`ap_check_sa_query_timeout`（L1348）在超时时记录 `"association SA Query timed out"`（L1359），`ap_sta_start_sa_query`（L1425）启动 SA Query 计数与重试：它用于在怀疑收到伪造/未保护管理帧后确认对端是否真实关联在线，本身不是认证凭据交换。
6. **`nmcli` 配置属性**：NetworkManager 官方 `nm-settings-nmcli` 文档（<https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html>，2026-12-24 核对，未全文归档）写明 `802-11-wireless-security.key-mgmt` 有效值为 `none, ieee8021x, wpa-psk, wpa-eap, wpa-eap-suite-b-192, sae, owe`，其中 `"wpa-psk"` 为 `WPA2 + WPA3 personal`（过渡模式），`"sae"` 为 `WPA3 personal only`，`"owe"` 为 `Opportunistic Wireless Encryption`；`802-11-wireless-security.pmf`（802.11w PMF）取值为 `default (0)`、`disable (1)`、`optional (2)`、`required (3)`，文档原文 `enable PMF if the supplicant and the access point support it`（`optional`）与 `enable PMF and fail if not supported`（`required`）。

## 本机驱动与配置核对（iw / nmcli）

`iw --version`
条件：开始核对前确认本机 `iw` 版本时使用。
作用：打印 `iw` 版本字符串后退出，不访问无线硬件，也不发帧。
`iw list`
条件：需要列出全部 PHY 的频段、信道、密码套件与 SAE/OWE 等特性标志时使用。
作用：通过 nl80211 读取内核无线能力并输出文本；支持解析 `Supported Ciphers`、`Supported AKM suites`（若驱动上报）与 `Device supports SAE with AUTHENTICATE command` 字样，无 PHY 时输出为空。
`iw phy <PHY_NAME> info`
条件：已知目标 PHY 名称（如来自 `iw list`），需要只核对该 PHY 的密码套件与 SAE/OWE 支持标志时使用。
作用：只查询指定 `<PHY_NAME>` 的详细能力，只读不写；名称不存在时按 `-19` 失败退出。
`iw dev`
条件：需要确认当前接口名及其类型（managed/monitor）时使用。
作用：列出无线接口及地址，只读；本卡后续 `iw dev <MON_IFACE> link` 依赖正确接口名。
`iw dev <MON_IFACE> link`
条件：接口处于关联状态，需要核对当前连接是否使用 SAE 及当前加密套件时使用。
作用：输出当前关联 BSSID、SSID、信道与加密类型（如 `tx bitrate` 上方的加密套件信息）；未关联时输出 `Not connected.`。
`nmcli -f 802-11-wireless.ssid,802-11-wireless-security.key-mgmt,802-11-wireless-security.pmf connection show <CONN_NAME>`
条件：NetworkManager 正在运行，且需要核对本机某个已存无线连接配置请求的认证方式与 PMF 策略时使用。
作用：只输出 SSID、`key-mgmt` 与 `pmf` 三个非密钥字段，不打印 PSK/口令；`key-mgmt` 为 `sae` 表示仅 SAE，`wpa-psk` 表示 WPA2/WPA3 过渡，`pmf=required` 对应客户端强制 PMF。

## 离线帧过滤（tshark）

`tshark -r <CAPTURE_FILE> -q -z io,phs`
条件：拿到任何离线抓包文件后，先确认是否确实包含 `wlan` 管理帧再跑能力过滤时使用。
作用：输出协议层次统计；若只有 `radiotap` 而没有 `wlan` 或全是数据帧，应先核对抓包信道与过滤条件，不要直接判为「无 WPA3 能力」。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x0008 && wlan.rsn.akms.type == 8" -T fields -e frame.number -e wlan.bssid -e wlan.ssid -e wlan.rsn.akms.type -e wlan.rsn.gmcs.type`
条件：需要在离线 pcap 中列出宣告 SAE（AKM 8）的 Beacon（子类型 `0x0008`）并核对组管理套件时使用。
作用：输出帧号、BSSID、SSID（十六进制字节）、AKM 值与组管理密码套件；AKM 9/24 需另加 `|| wlan.rsn.akms.type == 9` 等条件。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x0008 && wlan.rsn.capabilities.mfpc == 1 && wlan.rsn.capabilities.mfpr == 0" -T fields -e wlan.bssid -e wlan.rsn.akms.type -e wlan.rsn.capabilities.mfpc -e wlan.rsn.capabilities.mfpr`
条件：需要筛出 PMF「支持但未强制」的 Beacon（不限定 WPA3，可覆盖 WPA2-PSK 开 PMF）时使用。
作用：按 MFPC/MFPR 布尔字段过滤并输出 `True`/`False` 字段值；把 `mfpr == 0` 改为 `mfpr == 1` 即得 PMF 强制集合。
`tshark -r <CAPTURE_FILE> -Y "wlan.rsn.akms.type == 18 && wlan.ext_tag.number == 32" -T fields -e wlan.bssid -e wlan.rsn.akms.type -e wlan.rsn.capabilities.mfpc -e wlan.ext_tag.owe_dh_parameter.group`
条件：需要核对 OWE（AKM 18）Beacon 是否同时携带 OWE DH 参数扩展元素及其曲线组号时使用。
作用：筛选同时含 AKM 18 与 Ext Tag 32（OWE DH）的 Beacon，输出 DH group 数值；注意 OWE 也可能只在部分实现中单独按元素存在性拆查。
`tshark -r <CAPTURE_FILE> -Y "wlan.wfa.ie.owe.bssid || wlan.wfa.ie.owe.ssid" -T fields -e frame.number -e wlan.bssid -e wlan.wfa.ie.owe.bssid -e wlan.wfa.ie.owe.ssid_length -e wlan.wfa.ie.owe.band_info -e wlan.wfa.ie.owe.channel_info`
条件：需要查找 OWE Transition Mode IE（开放网络宣告其对应 OWE BSS，或反向过渡）时使用。
作用：输出过渡 IE 中携带的目标 BSSID、SSID 长度、频段与信道信息；字段为空说明本帧没有 OWE Transition IE。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x000b && wlan.fixed.auth.alg == 3" -T fields -e frame.time -e wlan.sa -e wlan.bssid -e wlan.fixed.sae_message_type -e wlan.ext_tag.sae.password_identifier -e wlan.ext_tag.sae.anti_clogging_token`
条件：需要离线核对 SAE 认证帧（认证算法 `3`，子类型 `0x000b`）的 Commit/Confirm 类型与扩展字段时使用。
作用：输出 SAE 帧的源地址、BSSID、`sae_message_type`（1=Commit，2=Confirm）以及口令标识/防拥堵令牌字段；`tshark` 只做协议字段解析，不执行 SAE 密钥推导。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x000d && wlan.fixed.category_code == 8" -T fields -e frame.time -e wlan.sa -e wlan.da -e wlan.fixed.action_code -e wlan.fixed.transaction_id -e wlan.fc.protected`
条件：需要离线核对 SA Query Request/Response（Action 帧、category 8）的动作码、事务号与保护位时使用。
作用：输出 SA Query 时间、源/目的 MAC、动作码（0=Request，1=Response）、事务号（十六进制）与 Protected flag；`category_code` 为 `136` 的 SA Query 错误帧不在此条件内，可另加 `|| wlan.fixed.category_code == 136`。
`tshark -r <CAPTURE_FILE> -Y "wlan.fc.type_subtype == 0x000c && wlan.fc.protected == 0" -c 20 -T fields -e frame.time -e wlan.sa -e wlan.da -e wlan.fixed.reason_code`
条件：在开启 PMF 的自有 AP 抓包中，需要离线核对是否存在未受保护的 Deauthentication 帧（子类型 `0x000c`）时使用。
作用：最多输出 20 条未保护 Deauth 的时间、源/目的与 reason code；未保护帧在 PMF 强制端应被忽略，但高频出现仍提示伪造流量或降级配置，离线核对本身不发包。

## 预期输出与失败分支

- 已在本机 WSL 用自造合成 802.11 帧（纯本地字节构造 pcap，未接无线硬件、未发任何射频帧；MAC 用本地管理位 `02:00:00:00:00:01`–`05`，SSID 为合成测试值）对上述 `tshark` 过滤条件与字段名逐一运行，全部退出码 `0` 并命中对应合成帧；同时用空 pcap 验证无匹配时 `tshark` 也返回 `rc=0`、stdout 为空。因此「无输出 + rc=0」只代表过滤未命中，不代表 AP 不安全或不支持 WPA3。
- `-T fields` 输出细节（4.6.9 实测）：`wlan.ssid` 输出 SSID 字节的十六进制串（如合成值对应 `4c6162536165`），需要可读文本时把该列单独经 `xxd -r -p` 转换；`wlan.rsn.capabilities.mfpc`/`mfpr` 列输出 `True`/`False` 字符串；没有 SSID 字段的 Authentication、Action 帧在 `wlan.ssid` 列为空（不是丢包）。截取显示文件末尾时若出现 `_ws.malformed`，先看 `frame.cap_len < frame.len`（抓包截断/ snaplen 过小）再判断字段是否可信。
- 本机已核对失败/空结果分支：`iw list` 与 `iw dev` 在无无线 PHY 的 WSL2 中 `rc=0` 且 stdout 为空；`iw dev wlan0 info` 返回 `rc=237`、stderr `command failed: No such device (-19)`；`nmcli -f ... connection show` 在 NetworkManager 未运行时返回 `rc=8`、stderr `Error: NetworkManager is not running.`。后两者说明无设备或服务未启动，不能解释为「设备不支持 WPA3」。
- `iw` 文本扫描（未在本机无 PHY 环境执行）中 `MFP-required`/`MFP-capable` 字样由 `iw/scan.c` L1047–1050 生成；若 Beacon RSN IE 长度不足以解析 capability 字段，`iw` 不会打印完整 capability 行，此时以 `tshark` 的 MFPC/MFPR 字段为准。
- 版本差异：若现场 `tshark` 版本较早，个别字段名（如 `wlan.ext_tag.number`、`wlan.fixed.sae_message_type`）可能不同，先用 `tshark -G fields` 按名称核对（本卡只列本卡用到的字段，字段全集查 `tshark -G fields` 或 Wireshark 文档）。
- `wpa_supplicant`/AP 日志辅助：客户端侧 `journalctl -u wpa_supplicant` 或 NetworkManager 日志中出现 `SAE`/`PMF`/`SA Query` 相关状态转换可与抓包时间窗对齐；日志文本随版本变化，不作为唯一判据。

## 对应检测观测

- 被动离线命令本身不产生射频与网络流量；对应检测观测是抓包内帧特征与 AP/客户端日志的交叉核对：SAE 认证帧突增（`wlan.fixed.auth.alg == 3`、`sae_message_type == 1` 大量 Commit）与 `wlan.ext_tag.sae.anti_clogging_token` 出现频率可反映 SAE DoS 压力（公开测试工具特征见 [WiFi 公开案例对照](../../案例与复现边界/WiFi公开案例对照.md) 的 Dragonblood 条目）。
- PMF 观测：Beacon `mfpc`/`mfpr` 基线（如长期 `mfpr == 1`）突然变为 `mfpr == 0` 是配置降级或 Evil Twin 信号；AP 日志中的 SA Query timeout（对应 hostap `association SA Query timed out`）与抓包内大量 `category_code == 8` 或 `136` 帧、未保护 Deauth/Disassoc（`wlan.fc.protected == 0`）应按同一时间窗对齐。
- OWE 观测：OWE Transition 网络宣告的目标 BSSID（`wlan.wfa.ie.owe.bssid`）若指向非授权资产台账外的 BSSID，或同一资产的 OWE AKM 18 宣告突然消失，需要结合台账与抓包信道覆盖核对是否为钓鱼过渡页。
- 误报边界：SA Query 在收到未保护 Deauth/Disassoc 的正常异常漫游或少量配置抖动中也会合法出现，不能仅凭几条 category 8 帧报攻击；过渡模式切换期合法 AP 的 Beacon AKM 列表会在运维窗口内变化；多信道环境中漏抓某个信道会导致 SAE/SA Query 计数偏低；`wlan.rsn.akms.type` 多值字段在 `-T fields` 下同一格内以逗号分隔，做脚本统计时按逗号拆分。
- ATT&CK 对应：若滥用伪造 Beacon/OWE 过渡/Evil Twin 诱导客户端接入实施中间人，方向对应 `T1557`（Adversary-in-the-Middle，写规则时核对具体子技术与上下文）；单纯本卡离线读取命令无 ATT&CK 映射。SAE 洪泛、伪造 deauth/SA Query 滥用的具体技术编号：**写卡时核对**，不在本卡硬套未核实编号。
- 核对清单：1）确认抓包点覆盖 AP 工作信道与频段（2.4/5/6 GHz），`io,phs` 中有 `wlan`；2）分别记录本机 `iw phy <PHY_NAME> info` 的 SAE 特性、`nmcli` 的 `key-mgmt`/`pmf`、以及离线 Beacon 的 `akms.type`/`mfpc`/`mfpr`/`gmcs.type`；3）确认 PMF 强制时组管理套件（如 BIP-CMAC-128 `gmcs.type == 6`）存在；4）核对 OWE 的 DH 扩展元素（Ext Tag 32）与 OWE Transition IE 是否成对合理；5）SA Query 的 `action_code`、`transaction_id`、`fc.protected` 是否配对且为受保护帧；6）所有输出文件只存授权数据，SSID/MAC 在报告中脱敏（可用哈希或占位符替代）。

## 来源与许可

- 证据状态：`文档核对`（本机核对 `iw` 6.17、`nmcli` 1.58.1、`tshark` 4.6.9 的版本与离线命令/字段/合成帧解析；无无线 PHY，未接入真实 AP、未抓取真实 SSID/MAC；整体非靶场实测）。
- 上游源码与许可（取得时间均为 2026-12-24，原样归档于本目录 `上游原文/`，GPL/ISC 文件独立归档，不并入自写 MIT 内容）：
  - Wireshark <https://github.com/wireshark/wireshark>，提交 `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`，GPL-2.0-or-later：[packet-ieee80211.c](上游原文/wireshark/packet-ieee80211.c)、[COPYING](上游原文/wireshark/COPYING)。
  - `iw` <https://git.kernel.org/pub/scm/linux/kernel/git/jberg/iw.git>，提交 `974751d4fd466b91892826908866050baa62dc3c`，ISC 许可：[scan.c](上游原文/iw/scan.c)、[info.c](上游原文/iw/info.c)、[COPYING](上游原文/iw/COPYING)。
- 参考标准与文档：NetworkManager `nm-settings-nmcli` 官方文档（<https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html>，2026-12-24 核对，按出处引用属性说明）；[RFC 8110](../../机制长文/上游原文/RFC/rfc8110.txt)（OWE，IETF Trust 许可）与 [RFC 7664](../../机制长文/上游原文/RFC/rfc7664.txt)（Dragonfly/SAE 基础，IETF Trust 许可）；hostap SA Query 定时器见 [sta_info.c](../../机制长文/上游原文/hostap_2_11/src/ap/sta_info.c)（BSD 许可，hostap 2.11 归档）。IEEE 802.11w/802.11 原文未订阅，协议常量由 Wireshark 4.6.9 字段表、hostap 源码与 RFC 交叉核对。适用条件：仅限自有设备、隔离靶场与书面授权无线环境的离线被动核对。
- 本卡补写文字与组织采用 MIT；上游原文各自适用上述原许可。
