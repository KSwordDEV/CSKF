# 802.11ax / 802.11be 机制与 WPA3-SAE 认证拆解（R-DEEP-030）

本页面向无线协议分析、检测工程与授权靶场测试，整理 IEEE 802.11ax-2021（Wi-Fi 6）的 OFDMA、TWT、6 GHz 机制，IEEE 802.11be-2024（Wi-Fi 7）的 MLO、320 MHz 与打孔等能力，以及 WPA3-Personal 的 SAE 认证与 RFC 7664 Dragonfly 交换，给出可核对的帧字段、日志线索与误报边界。

证据状态：**静态摘录**。RFC 7664 原文与 hostap 2.11 源码为 2026-12-24 取得并静态阅读；IEEE 802.11ax-2021、802.11be-2024、802.11-2020 标准原文需 IEEE 订阅，未归档，标准层面的字段与条款编号按公开摘要与 hostap 配置项核对，不冒充标准原文摘录。

## 1. 范围与占位符

- 覆盖：802.11ax 的 OFDMA（DL/UL 与 RU/Trigger）、TWT（个体/广播）、6 GHz 运行；802.11be 的 MLO、320 MHz 与打孔、4096-QAM/multi-RU 与 TWT 增强；WPA3-SAE 的 AKM、Dragonfly Commit/Confirm、H2E 与 PMF 关系。
- 不在范围：具体芯片组漏洞利用、针对第三方网络的 SAE 抓包/破解步骤、真实密钥或口令。
- 占位符：`<SSID>`、`<BSSID>`、`<STA_MAC>`、`<AP_MAC>`、`<CHANNEL>`、`<RU_SIZE>`、`<TWT_WAKE_MS>`；示例只用 `02:00:5e:00:53:xx`（文档 MAC）、`lab.test`、`192.0.2.0/24`。
- 上层导航：[机制长文目录](README.md)；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. IEEE 802.11ax-2021（HE）机制

### 2.1 OFDMA 与 Trigger 帧

802.11ax 在下行与上行引入 OFDMA：AP 以 Trigger 帧（Basic Trigger、MU-RTS、BSRP 等，携带用户信息字段中的 RU Allocation、MCS、空间流等参数）调度多个 STA 在 20/40/80/160 MHz 信道上按资源单元（RU）并发传输。常见 RU 大小为 26、52、106、242、484、996 子载波（80+80/160/320 场景可组合更大 RU）；上行 OFDMA 随机接入由 UORA（OFDMA Backoff / Contention Window）控制。hostap 2.11 的 AP 配置通过 HE 选项控制能力通告与调度，[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 835–879 行定义 `ieee80211ax`、`he_su_beamformer`、`he_mu_beamformer`、`he_bss_color`、`he_default_pe_duration`、`he_twt_required` 与 `he_twt_responder`：

> "# he_bss_color: BSS color (1-63)"（第 861 行）
> "# he_twt_responder: Whether TWT (HE) responder is enabled"（第 876 行）

BSS Color 位于 HE-SIG-A，用于 OBSS 空间复用/同频干扰识别；检测上 BSS Color 突然变化或相同 Color 的多 BSS 可能来自正常重配或重叠基本服务集。

### 2.2 TWT（Target Wake Time）

TWT 允许 AP 与 STA 协商唤醒时间表以降低功耗与信道竞争：个体 TWT 由 STA 发起 TWT Setup（Request/Response/Accept 等 Action 帧交换，携带 TWT 参数、名义最小唤醒时长、唤醒间隔与信道），广播 TWT 由 AP 调度，后续 STA 可在 TWT SP 内发送 PS-Poll 或触发上行。hostap 的配置把 TWT 响应能力开放给 HT/VHT 兼容场景（`ht_vht_twt_responder`，第 668–672 行）以及 HE 场景（`he_twt_required`、`he_twt_responder`）。检测 TWT 帧字段时应记录 TWT Flow ID、TWT 类型（个体/广播）、Wake Interval、Nominal Minimum TWT Wake Duration 与 Requestor/Responder 角色。

### 2.3 6 GHz 运行

6 GHz 频段（Wi-Fi 6E）通过 `hw_mode=a` 与 `op_class` 标识运行信道；[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 149–171 行说明：

> "# needs to be set to hw_mode=a. For IEEE 802.11ax (HE) on 6 GHz this needs ..."
> "# channel and op_class together can uniquely identify channels across different bands, including the 6 GHz band."

6 GHz 的 HE 能力元素包含 `he_6ghz_capa`（如 `he_6ghz_max_mpdu`，第 970 行起），并依赖 Reduced Neighbor Report、6 GHz 信道宽度与 PSC（Preferred Scanning Channel）规则。开放式（Open）6 GHz BSS 要求强制使用 WPA3 与 PMF（规范层面由 WPA3 认证与 802.11ax 6 GHz 约束共同决定；hostap 的 `op_class`/6 GHz 配置项与之对应），分析时不要把 6 GHz 上的开放认证当作无加密。

## 3. IEEE 802.11be-2024（EHT）机制

- **MLO（Multi-Link Operation）**：EHT 引入 MLD（Multi-Link Device）与多个 affiliated STA/AP，在 2.4/5/6 GHz 不同链路间建立多链路关联与重配，使用 Multi-Link 元素（Multi-Link Control、MLD Capabilities、Per-STA Profile 等）协商链路集合；同一 MLD 可在多条链路上并行收发或动态切换。检测上要识别同一个 MLD MAC 地址与多个链路 BSSID 的映射，以及 Multi-Link Setup/Reconfiguration 帧。
- **320 MHz 与打孔**：6 GHz 支持 320 MHz 信道；当部分子信道被占用时可用前导码打孔（preamble puncturing）跳过被占用的 20 MHz 子信道。[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1035–1091 行给出 `ieee80211be`、`eht_su_beamformer`、`eht_su_beamformee`、`eht_mu_beamformer`、`eht_oper_chwidth`、`eht_bw320_offset` 与打孔阈值等配置项：

> "#ieee80211be: Whether IEEE 802.11be (EHT) is enabled"（第 1035 行）
> "# In the 6 GHz band, eht_oper_chwidth is ignored and the channel width is ..."（第 1061 行）

- **调制与多 RU**：EHT 将最高调制扩展到 4096-QAM，支持多 RU（multi-RU）分配并增强 MU-MIMO；TWT 在 EHT 中扩展了灵活唤醒与多链路协同。
- **与 HE 的关系**：EHT 以 HE 的 OFDMA/TWT/BSS Color 等为基础扩展；分析抓包时先确认 Beacon/Probe Response 中 HE Capabilities/HE Operation 与 EHT Capabilities/EHT Operation 元素是否同时出现，再判断是 802.11ax 还是 802.11be 网络。

## 4. WPA3-SAE 与 RFC 7664 Dragonfly

### 4.1 AKM、SAE 与 PMF 的关系

IEEE 802.11-2020 定义 AKM 00-0F-AC:8（SAE）与 00-0F-AC:9（FT-SAE）用于 WPA3-Personal；SAE 使用 Dragonfly 口令认证交换派生 PMK，替代了 WPA2-Personal 中由 PSK 直接派生 PMK 的方式。hostap 2.11 的 [hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1806–1809 行说明：

> "# Note that WPA3 is also configured with bit1 since it uses RSN just like WPA2. In other words, for WPA3, wpa=2 is used the configuration (and wpa_key_mgmt=SAE for WPA3-Personal instead of wpa_key_mgmt=WPA-PSK)."

第 2004 行给出 WPA3-Personal-only 的组合：`ieee80211w=2` 与 `wpa_key_mgmt=SAE`。对 R-RF-02/04 中「SAE 无传统握手」的说法应精确表述为：**SAE 用 Dragonfly Commit/Confirm 认证替代 PSK 猜谜，PMK 由 SAE 交换产生；认证完成后仍执行 4-way handshake（EAPOL-Key）派生 PTK/GTK**。hostap 侧由 `wpa_supplicant/sme.c` 的 `sme_sae_auth`（第 1660 行起）处理后设置 PMK（`sme_sae_set_pmk`，第 1909 行；调用点第 2028–2050 行）。

### 4.2 Dragonfly Commit/Confirm（RFC 7664 §3）

[RFC 7664](上游原文/RFC/rfc7664.txt) 第 347–351 行定义两次交换：

> "The Dragonfly exchange consists of two message exchanges, a \"Commit Exchange\" in which both sides commit to a single guess of the password, and a \"Confirm Exchange\" in which both sides confirm knowledge of the password."

第 3.2 节用 hunting-and-pecking（ECC/MODP）把口令与双方 MAC/身份纳入 KDF 派生出 Password Element（PE）；第 3.3 节（第 701 行起）生成 `scalar = (private + mask) mod q` 与 `Element`，并规定若对端 scalar 与 Element 与自身完全相同则视为反射攻击并中止；共享秘密 `ss = F(scalar-op(private, element-op(peer-Element, scalar-op(peer-scalar, PE))))` 再经 `KDF-n(ss, "Dragonfly Key Derivation")` 拆分为 `kck | mk`（第 3.3 节末）。第 3.4 节（第 773 行起）的 Confirm 为 `H(kck | scalar | peer-scalar | Element | Peer-Element | <sender-id>)`，验证失败必须销毁临时状态。

hostap 2.11 的 [src/common/sae.c](上游原文/hostap_2_11/src/common/sae.c) 实现上述流程：`sae_prepare_commit`（第 1347 行）调用 `sae_derive_pwe_ecc`/`sae_derive_pwe_ffc` 派生 PE 后生成 Commit；`sae_parse_commit`（第 2167 行）依次检查有限循环群、可选 Anti-Clogging Token、commit-scalar、commit-element、可选 Password Identifier、Rejected Groups 与 AKM selector：

> "/* Check Finite Cyclic Group */"（第 2174 行）
> "/* Optional Anti-Clogging Token */"（第 2182 行）
> "/* commit-scalar */"（第 2185 行）

`sae_write_confirm`（第 2353 行）携带 Send-Confirm 计数器与基于 kck 的 Confirm 校验值，`sae_check_confirm`（第 2394 行）校验对端 Confirm。H2E（Hash-to-Element）在 hostap 中由 `sae->h2e` 区分（`sae_prepare_commit_pt` 第 1364–1419 行附近）；[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 2152–2160 行给出 `sae_pwe=0/1/2`（hunting-and-pecking / hash-to-element / 两者）的说明。

### 4.3 配置侧要点与常见失败现象

- `sae_groups` 默认仅开启 group 19（NIST P-256，ECC），[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 2126–2135 行说明并提醒 group 1/2/5/22/23/24 不应在生产使用；对端不支持同一 group 时表现为认证失败/拒绝组（Rejected Groups）与重试。
- `sae_require_mfp=1`（第 2139–2143 行）要求 SAE 关联必须协商 MFP；`sae_confirm_immediate=1`（第 2145–2150 行）让 AP 不等 STA Confirm 就同时回 Commit 与 Confirm。抓包时序与正常两段式不同时，先核对该配置。
- `sae_pwe` 不一致会导致 Commit 解析/认证失败；带 Password Identifier 时常强制 H2E（第 2157–2160 行）。
- 公开分析前提：SAE 的离线口令猜测需要同时取得一次完整 Commit+Confirm 交换并知道 SSID、双方 MAC 等上下文；每条猜测需执行 hunting-and-pecking 与群运算，成本高于 WPA2-PSK 单次 PBKDF2。Anti-Clogging Token 用于缓解无状态资源耗尽，但不应据此宣称 SAE 免疫侧信道或降级攻击；具体攻击可行性写卡或做实验前按当前公开研究核对版本与前提。

## 5. 检测观测与核对清单

### 5.1 信号、字段与日志

| 观测面 | 关键字段 | 判读用途 |
| --- | --- | --- |
| 认证帧（Authentication） | Auth Algorithm=3（SAE）、Auth Transaction（1=Commit，2=Confirm）、Status Code、Group ID、Anti-Clogging Token、Send-Confirm | 区分 SAE 两段式交换；频繁 transaction 1 重试/状态码异常提示 group 或口令不匹配或 DoS 探测 |
| 关联与 RSN 元素 | AKM suite（00-0F-AC:8/9）、RSN Capabilities 的 MFPC/MFPR、PMKID、Management Frame Protected 位 | 确认 SAE 与 PMF 是否启用/要求；发现未启用 PMF 的 SAE 或降级到 WPA2-PSK |
| 信标/探测响应 | HE Capabilities/Operation、EHT Capabilities/Operation、BSS Color、TWT 元素、6 GHz Operation/`he_6ghz_capa`、Multi-Link 元素 | 区分 802.11ax/be、识别 6 GHz 与 MLO 链路 |
| 控制/管理帧 | Trigger 帧 RU Allocation/User Info、TWT Setup Action、SA Query（Action 类别）、Add/Reconfig Multi-Link | 分析 OFDMA 调度、TWT 协商与 MLO 建立；SA Query 频繁失败可关联 PMF 客户端被踢 |
| AP/控制器日志 | 认证失败原因、SAE group/rejected groups、PMF 强制状态、STA 关联与多链路映射 | 与帧字段对照，区分正常重连、配置不匹配与恶意干扰 |

### 5.2 误报边界与核对清单

- [ ] 先核对 Beacon 中 AKM 与 MFPC/MFPR 位，不要把普通 WPA2-PSK 4-way handshake 当作 SAE。
- [ ] SAE 认证失败可能来自 group 不支持、`sae_pwe`/H2E 配置不一致、口令错误或信号问题；不要仅凭单次失败判为攻击。
- [ ] `sae_confirm_immediate=1` 与 `sae_require_mfp` 会改变抓包时序与 PMF 要求，测试前记录 AP 配置。
- [ ] OFDMA Trigger 帧高频率、TWT 频繁建立/拆除、MLO 链路切换都可能来自正常终端节能与漫游；结合 STA 基线判断。
- [ ] 6 GHz 开放认证若未使用 WPA3/PMF 应视为部署异常而非正常开放 Wi-Fi。
- [ ] 所有抓包仅在自有 AP/STA 或书面授权的隔离靶场进行；离线分析记录 MAC 时按 `02:00:5e:00:53:xx` 一类文档 MAC 脱敏。
- [ ] ATT&CK 映射：本页描述协议机制，不填 Technique ID；写检测卡时按具体行为核对。

## 6. 来源与许可

- 上游原文：RFC 7664 *Dragonfly Key Exchange*（IETF，2015-11，<https://www.rfc-editor.org/rfc/rfc7664.txt>），库内 [RFC/rfc7664.txt](上游原文/RFC/rfc7664.txt)；hostap `hostap_2_11`（标签对象 `e313f6c0a8e8a95ece631644e8356c6b4c7ca3c5`，提交 `d945ddd368085f255e68328f2d3b020ceea359af`，<https://w1.fi/hostap.git>，BSD 许可，[COPYING](上游原文/hostap_2_11/COPYING)）。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：IEEE Std 802.11ax-2021、802.11be-2024、802.11-2020 原文（IEEE 订阅），本页标准机制仅按公开摘要与 hostap 2.11 配置项/源码核对，引用标准编号不替代标准原文。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**静态摘录**。适用条件：仅用于授权隔离靶场的无线协议分析与检测开发，不构成对第三方无线网络的抓包或测试授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
