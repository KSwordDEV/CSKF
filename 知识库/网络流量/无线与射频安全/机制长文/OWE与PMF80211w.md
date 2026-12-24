# OWE、PMF（802.11w/SA Query）与 WPA3-Enterprise 192-bit 机制对照（R-DEEP-031）

本页面向无线抓包分析、企业网接入审计与检测规则开发，对照开放式机会加密 OWE（RFC 8110）、受保护管理帧 PMF（IEEE 802.11w-2009，SA Query 机制）与 WPA3-Enterprise 192-bit 套件的握手字段、兼容条件与失败现象。

证据状态：**文档核对**。RFC 8110 原文与 hostap 2.11 源码为 2026-12-24 取得并静态核对；IEEE 802.11w-2009、802.11-2020 与 WPA3 规范原文未归档（IEEE/联盟分发），相关条款按标准编号与公开资料对照 hostap 配置项与代码，不冒充标准原文摘录。

## 1. 范围与占位符

- 覆盖：OWE 的 AKM/关联元素/PMK 派生与 PMK 缓存；PMF 的 RSN 能力位、SA Query 触发与超时；WPA3-Enterprise 192-bit 的 AKM、套件要求与兼容失败分支；三者在同一 BSS 中的配置组合与互斥关系。
- 不在范围：针对第三方 AP 的强制断连/降级步骤、伪造管理帧的实操命令、真实证书与私钥。
- 占位符：`<SSID>`、`<BSSID>`、`<STA_MAC>`、`<AP_MAC>`、`<RADIUS_HOST>`、`<GROUP_ID>`；示例只用 `02:00:5e:00:53:xx`、`192.0.2.0/24`、`lab.test`。
- 上层导航：[机制长文目录](README.md)；上游原文：[上游原文/README.md](上游原文/README.md)、[SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

## 2. OWE（RFC 8110，Enhanced Open）

### 2.1 原理与关联元素

[RFC 8110](上游原文/RFC/rfc8110.txt) 第 196–200 行说明 OWE 用 Diffie-Hellman 交换替代公共 PSK，再衔接既有 4-way handshake：

> "With OWE, the client and AP perform a Diffie-Hellman key exchange during the access procedure and use the resulting pairwise secret with the 4-way handshake instead of using a shared and public PSK in the 4-way handshake."

第 3 节与表 1（第 299–314 行）定义 OWE AKM 套件选择器 `00-0F-AC` 值 18（Opportunistic），哈希/ KDF 参考 RFC 5869。第 4.3 节（第 343–417 行）规定关联请求与响应携带 Diffie-Hellman Parameter 元素（Element ID 255、Element ID Extension 32，含两字节小端 group 与公钥）：

> "A client wishing to do OWE MUST indicate the OWE AKM in the RSN element portion of the 802.11 association request and MUST include a Diffie-Hellman Parameter element to its 802.11 association request."

实现必须支持 group 19（NIST P-256）；AP 不支持客户端所提 group 时返回关联响应状态码 77（unsupported finite cyclic group），客户端可换组重试并记录失败。收到的 DH 参数须做有效性检查，无效公钥必须导致关联失败并复位 802.11 状态机。

hostap 2.11 的 AP 侧处理在 [src/ap/ieee802_11.c](上游原文/hostap_2_11/src/ap/ieee802_11.c)：`owe_process_assoc_req`（第 3609 行）解析并检查组（第 3627–3629 行 "OWE: Unsupported DH group"），用 `"OWE Key Generation"` 作为 HKDF 上下文派生 PMK（第 3731–3754 行，注释 `/* PMK = HKDF-expand(prk, "OWE Key Generation", n) */`），再以 `WPA_KEY_MGMT_OWE` 注册 PMKSA（第 3758–3759 行）；关联处理调用点在 3843 行。配置侧 [hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 2177–2197 行给出 `owe_groups` 与 `owe_ptk_workaround` 说明。

### 2.2 安全属性与兼容边界

RFC 8110 第 7 节（第 573–591 行）：

> "Opportunistic encryption does not provide authentication. The client will have no authenticated identity for the access point, and vice versa."
> "OWE is susceptible to an active attack in which an adversary impersonates an access point and induces a client to connect to it via OWE while it makes a connection to the legitimate access point."

因此 OWE 只防被动嗅探，不替代企业认证；主动中间人（伪造开放 AP 并反连同态 OWE AP）可读改流量。兼容方面：OWE transition mode 在同一区域配对广播开放 BSS 与 OWE BSS（[hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 2199–2206 行 `owe_transition_bssid`/`owe_transition_ssid`），旧客户端连开放 BSS，新客户端连 OWE BSS；OWE PMK 缓存（RFC 8110 §4.5）可省略新一轮 DH，故障时先排查缓存与 group 支持。

## 3. PMF（IEEE 802.11w-2009 / 802.11-2020）与 SA Query

### 3.1 核心机制与配置

PMF 为 RSN 下的鲁棒管理帧（Robust Management Frame）提供完整性/防重放/部分防伪造保护：通过 RSN Capabilities 的 MFPC（capable）与 MFPR（required）位协商；AP 与 STA 在 4-way handshake 中派生 IGTK，用于 BIP/CMAC 类管理帧 MIC（BIP、BIP-GMAC-128/256、BIP-CMAC-256）。收发未受保护的鲁棒管理帧时可被丢弃/忽略，使传统伪造 Deauth/Disassoc 断连失效。

hostap 的配置项 [hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1994–2004 行定义 `ieee80211w`（0=disabled，1=optional，2=required）：

> `ieee80211w`（0=disabled，1=optional，2=required）同时说明：`PMF enabled: ieee80211w=1 and wpa_key_mgmt=WPA-EAP WPA-EAP-SHA256`、`PMF required: ieee80211w=2 and wpa_key_mgmt=WPA-EAP-SHA256`、`WPA3-Personal-only mode: ieee80211w=2 and wpa_key_mgmt=SAE`。

`group_mgmt_cipher` 默认 `AES-128-CMAC`（第 2010–2015 行），并可选 BIP-GMAC-128/BIP-GMAC-256/BIP-CMAC-256；Beacon Protection（`beacon_prot=1`，第 2018–2024 行）在 PMF 开启后可选。OCV（第 2039–2042 行起）可进一步验证信道信息，且启用 OCV 会自动启用 `ieee80211w`。

### 3.2 SA Query 与超时参数

在 PMF 关联下，若 AP 收到 STA 的未受保护断连指示或状态不一致，会先启动 SA Query 而非直接删除关联。hostap 的 [src/ap/sta_info.c](上游原文/hostap_2_11/src/ap/sta_info.c) 中 `ap_sa_query_timer`（第 1372 行起）、`ap_sta_start_sa_query`（第 1425 行）与 `ap_sta_stop_sa_query`（第 1431 行）实现随机事务 ID（`WLAN_SA_QUERY_TR_ID_LEN`）、按重试间隔发送 SA Query 请求并在超时后标记 `sa_query_timed_out`：

> `tu = (passed.sec * 1000000 + passed.usec) / 1024;` `if (hapd->conf->assoc_sa_query_max_timeout < tu) { ... "association SA Query timed out" ... }`（`ap_check_sa_query_timeout`，第 1348–1364 行）

配合 [hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 2026–2036 行：`assoc_sa_query_max_timeout` 默认 1000 TU（1 TU = 1.024 ms），`assoc_sa_query_retry_timeout` 默认 201 TU；`ieee802_11.c` 第 3895–3910 行与第 5644–5646 行在 MFP STA 协商/重关联失败时启动或检查 SA Query。

### 3.3 失败现象

- AP 要求 PMF（`ieee80211w=2`）而客户端不支持 MFPC/MFPR：关联被拒（具体状态码以抓包与标准原文核对），日志中可见 RSN 能力不匹配。
- 客户端要求 PMF 而 AP 未开启：关联/密钥协商失败或回退到无 PMF；hostap supplicant 侧 [sme.c](上游原文/hostap_2_11/wpa_supplicant/sme.c) 第 837–846 行在 MFPR 位存在时记录 "MFP: require MFP" 并把 `wpa_s->sme.mfp` 置为 REQUIRED，随后由 SA Query 状态机（第 3313 行 `sme_check_sa_query_timeout` 起）处理超时。
- SA Query 期间客户端不应答/丢包：超过最大超时后 AP 终止关联；表现为短时断连后重认证，可能是无线丢包、驱动问题或 PMF 配置不一致，不应直接判为攻击。
- 多客户端混合环境启用 `ieee80211w=2` 会使旧设备无法接入；常见部署是 `ieee80211w=1` 兼容模式或按 SSID 分离。

## 4. WPA3-Enterprise 192-bit

WPA3-Enterprise 192-bit 是面向高安全场景的 RSN 套件：使用 AKM `00-0F-AC`:12（hostapd 中 `WPA-EAP-SUITE-B-192`），要求强密码套件（如 GCMP-256/CCMP-256 成对与管理帧密码 BIP-GMAC-256/BIP-CMAC-256）、更高强度证书与哈希（如 RSA ≥ 3072 或 ECC P-384、SHA-384 系列），并强制 PMF。hostapd 配置说明见 [hostapd.conf](上游原文/hostap_2_11/hostapd/hostapd.conf) 第 1861 行：

> "# WPA-EAP-SUITE-B-192 = WPA3-Enterprise with 192-bit security/CNSA suite"

主机与证书要求、允许的 TLS/EAP 套件细节以 IEEE 802.11-2020 与 Wi-Fi Alliance WPA3 规范为准（本目录未归档标准原文）；部署时常见组合是 `wpa_key_mgmt=WPA-EAP-SUITE-B-192`、`ieee80211w=2`、`rsn_pairwise=GCMP-256`（或 CCMP-256）、`group_mgmt_cipher=BIP-GMAC-256`，并由 RADIUS 侧提供对应 EAP-TLS 证书链。核对时注意：

- 192-bit 模式与普通 WPA2/WPA3-Enterprise AKM 不同，客户端需显式支持该 AKM；仅配置 EAP-TLS 但客户端未启用 SUITE-B-192 会落在普通 WPA-EAP 分支，不能视为已满足 192-bit。
- RADIUS/EAP 服务器证书必须满足强度要求，否则 TLS 握手失败；hostap 只负责 RSN 侧协商，证书链失败通常体现在 supplicant 的 TLS 告警与关联前认证阶段。

## 5. 检测观测与核对清单

### 5.1 信号、字段与日志

| 观测面 | 关键字段 | 判读用途 |
| --- | --- | --- |
| RSN 元素（Beacon/Probe/Assoc） | AKM 列表（18=OWE、8/9=SAE、12=SUITE-B-192、1=802.1X）、MFPC/MFPR 位、pairwise/group 密码套件 | 识别 OWE/PMF/192-bit 配置；发现声称 OWE 但缺 DH 参数或 PMF 位缺失的异常 |
| 关联请求/响应 | Diffie-Hellman Parameter 元素（ID 255/Ext 32）、group ID、状态码（如 77） | 核对 OWE 组协商与失败分支；非工程时段的异常 group 探测 |
| SA Query 帧 | Action 类别与字段、Transaction ID、发送间隔、STA 响应 | 观察 PMF 关联异常与 SA Query 超时；识别重复注入的未保护 Deauth 是否被忽略 |
| 4-way handshake | EAPOL-Key 消息序号、Key MIC、Key Data 中 RSN IE 与 IGTK KDE | 区分 OWE/SAE 派生 PMK 后的正常握手与重放/降级尝试 |
| RADIUS/控制器日志 | EAP 方法、TLS 版本与套件、证书主题、失败原因、Assoc/Auth 拒绝 | 区分证书/套件不匹配、客户端能力不足与恶意探测 |

### 5.2 误报边界与核对清单

- [ ] OWE 的 DH 参数缺失/状态 77 可能来自客户端与 AP 支持的 group 不一致；结合 AP `owe_groups` 与客户端配置判断。
- [ ] OWE 本身不提供 AP 认证，开放 SSID 上出现 OWE 不等于已防中间人；检测规则不要以「OWE 已启用」推断身份可信。
- [ ] PMF 开启后合法 STA 的 SA Query 重试与短暂断连可能由漫游/丢包引起；记录 `assoc_sa_query_*_timeout` 参数后再设阈值。
- [ ] `ieee80211w=1` 允许非 PMF 客户端接入，看到同一 BSS 下部分客户端无 PMF 属配置预期；只有 `ieee80211w=2` 下仍出现未保护鲁棒帧才值得追查。
- [ ] 192-bit 相关失败先核对客户端是否支持 `WPA-EAP-SUITE-B-192`、证书强度与 RADIUS 套件，再判断是否为恶意降级。
- [ ] 所有抓包在自有 AP/STA 或书面授权的隔离靶场进行，MAC 等标识按文档值脱敏。
- [ ] ATT&CK 映射：本页为协议机制对照，不猜填 Technique ID，写检测卡时按具体行为核对。

## 6. 来源与许可

- 上游原文：RFC 8110 *Opportunistic Wireless Encryption*（IETF，2017-03，<https://www.rfc-editor.org/rfc/rfc8110.txt>），库内 [RFC/rfc8110.txt](上游原文/RFC/rfc8110.txt)；hostap `hostap_2_11`（标签对象 `e313f6c0a8e8a95ece631644e8356c6b4c7ca3c5`，提交 `d945ddd368085f255e68328f2d3b020ceea359af`，<https://w1.fi/hostap.git>，BSD 许可，[COPYING](上游原文/hostap_2_11/COPYING)）。均于 2026-12-24 取得并原样保存；**独立归档，不并入自写 MIT 内容**。
- 未取得：IEEE Std 802.11w-2009、802.11-2020 与 Wi-Fi Alliance WPA3 规范原文，相关条款按标准/规范编号与 hostap 2.11 配置及代码核对。
- 自写部分：本库原创，采用 MIT 许可；证据状态为**文档核对**。适用条件：仅用于授权隔离靶场的无线协议分析与检测开发，不构成对第三方无线网络的测试授权。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)

<!-- kb-navigation:end -->
