# 上游原文说明：无线机制长文（802.11ax/be、WPA3-SAE、OWE、PMF、802.1X/EAP/RADIUS）

本目录归档 `机制长文/` 三篇文档引用的 IETF RFC 纯文本与 hostap 2.11 源码文件，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：IETF RFC 纯文本

- 原始地址：`https://www.rfc-editor.org/rfc/rfc<编号>.txt`
- 取得方式：PowerShell `Invoke-WebRequest` 抓取官方纯文本后原样保存
- 许可与使用：版权归 IETF Trust 与各 RFC 作者，按 RFC 发布条款引用；**独立归档，不并入自写 MIT 内容**

| 文件 | 标题与时点 | 本专题用途 |
| --- | --- | --- |
| [RFC/rfc7664.txt](RFC/rfc7664.txt) | *Dragonfly Key Exchange*，Informational，2015-11 | SAE 的 Commit/Confirm 交换与 hunting-and-pecking 基础 |
| [RFC/rfc8110.txt](RFC/rfc8110.txt) | *Opportunistic Wireless Encryption*，Informational，2017-03 | OWE 的 AKM 00-0F-AC:18、DH Parameter 元素与 4-way handshake 衔接 |
| [RFC/rfc9190.txt](RFC/rfc9190.txt) | *EAP-TLS 1.3: Using the Extensible Authentication Protocol with TLS 1.3*，Standards Track，2022-02 | EAP-TLS 1.3 的新握手流程、密钥导出与限制 |
| [RFC/rfc7170.txt](RFC/rfc7170.txt) | *Tunnel Extensible Authentication Protocol (TEAP) Version 1*，Standards Track，2014-05 | TEAP 隧道建立、Phase 2 与 TLV 结构 |
| [RFC/rfc2865.txt](RFC/rfc2865.txt) | *Remote Authentication Dial In User Service (RADIUS)*，Standards Track，2000-06 | RADIUS 报文格式、认证器与共享密钥 |
| [RFC/rfc3579.txt](RFC/rfc3579.txt) | *RADIUS (Remote Authentication Dial In User Service) Support For Extensible Authentication Protocol (EAP)*，Informational，2003-09 | EAP-Message 与 Message-Authenticator 属性 |
| [RFC/rfc6614.txt](RFC/rfc6614.txt) | *Transport Layer Security (TLS) Encryption for RADIUS*，Experimental，2012-05 | RadSec（RADIUS/TLS）传输与证书认证 |

## 来源 2：hostap（hostapd + wpa_supplicant）2.11

- 仓库：`https://w1.fi/hostap.git`（官方 Git 仓库）
- 固定标签：`hostap_2_11`，标签对象 `e313f6c0a8e8a95ece631644e8356c6b4c7ca3c5`，提交 `d945ddd368085f255e68328f2d3b020ceea359af`（`git clone --depth 1 --branch hostap_2_11`）
- 取得方式：浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：BSD 许可（见 [COPYING](hostap_2_11/COPYING)，Copyright (c) 2002-2022, Jouni Malinen 等）
- 说明：**独立归档，不并入自写 MIT 内容**；引用函数与行号须保留 BSD 许可与版权声明。

| 文件 | 内容 |
| --- | --- |
| [hostap_2_11/src/common/sae.c](hostap_2_11/src/common/sae.c) | SAE 密码元素派生、`sae_parse_commit`/`sae_write_confirm`/`sae_check_confirm` 等 |
| [hostap_2_11/wpa_supplicant/sme.c](hostap_2_11/wpa_supplicant/sme.c) | supplicant SME 的 `sme_sae_auth`、SAE 状态与 PMK 设置 |
| [hostap_2_11/src/ap/ieee802_11.c](hostap_2_11/src/ap/ieee802_11.c) | AP 侧 OWE `owe_process_assoc_req`、SAE 认证与 MFP/SA Query 入口 |
| [hostap_2_11/src/ap/sta_info.c](hostap_2_11/src/ap/sta_info.c) | `ap_check_sa_query_timeout`、`ap_sta_start_sa_query` 与 SA Query 重试定时器 |
| [hostap_2_11/hostapd/hostapd.conf](hostap_2_11/hostapd/hostapd.conf) | `wpa_key_mgmt`、`ieee80211w`、`sae_*`、HE/EHT、RADIUS 等配置项说明 |
| [hostap_2_11/wpa_supplicant/wpa_supplicant.conf](hostap_2_11/wpa_supplicant/wpa_supplicant.conf) | `key_mgmt=SAE`、`key_mgmt=WPA-EAP`、`eap=TLS` 示例 |
| [hostap_2_11/COPYING](hostap_2_11/COPYING) | BSD 许可原文 |

## 来源 3：Kismet（WIDS 告警与 Karma AP 识别，供 `WIDS_WIPS与RogueAP机制.md` / R-DEEP-035 引用）

- 仓库：<https://github.com/kismetwireless/kismet>
- 固定提交：`302919346a63f051bfb147bdc4a6f4256d911817`（`master`，`git clone --depth 1 --filter=blob:none`）
- 取得方式：浅克隆后原样复制下列文件；排除 vendor、二进制与 >5 MB 文件
- 许可：GPL-2.0-or-later（`phy_80211.cc` 与 `phy_80211_karma.h` 文件头声明 `either version 2 of the License, or (at your option) any later version`；仓库根 `LICENSE` 为 GPL-2.0 正文并附子组件许可说明）
- 说明：**独立归档，不并入自写 MIT 内容**；引用函数与行号须保留 GPL 许可与版权声明。

| 文件 | 上游原路径与内容 |
| --- | --- |
| [kismet/phy_80211.cc](kismet/phy_80211.cc) | `phy_80211.cc`；WIDS 告警注册与说明文本：`CHANCHANGE`（L330）、`BCASTDISCON`（L338）、`CRYPTODROP`（L354）、`BEACONRATE`（L413）、`ADVCRYPTCHANGE`（L421）、`APSPOOF`（L396）、`DOT11KARMA`（L467）、`DOT11DIRECTEDBEACON`（L481）、`OVERPOWERED`（L493），以及 `kis_80211_phy::raise_karma_alert`（L6162）与多 BSSID 共享序列号流告警逻辑（L6306–6324） |
| [kismet/phy_80211_karma.h](kismet/phy_80211_karma.h) | `phy_80211_karma.h`；`dot11_karma` 命名空间（L40）、`reason` 位枚举（L125–131）、`counts` 结构（L139–151）、阈值常量（`min_pool_beaconer`、`flood_span_s = 5`、`max_hidden_allowance = 1` 等）、`ignored_ssid` 过滤隐藏 SSID 与 `DIRECT-`（L197–202）、`fire_reason`/`should_fire` 判据（L227–240） |
| [kismet/LICENSE](kismet/LICENSE) | GPL-2.0 许可正文及子组件许可说明 |

### R-DEEP-035 另核对但未全文归档的公开报告与标准资料

- NIST SP 800-153《Guidelines for Securing Wireless Local Area Networks (WLANs)》官方出版页（<https://csrc.nist.gov/pubs/sp/800/153/final>，DOI <https://doi.org/10.6028/NIST.SP.800-153>）与 NIST SP 800-94《Guide to Intrusion Detection and Prevention Systems (IDPS)》官方出版页（<https://csrc.nist.gov/pubs/sp/800/94/final>，DOI <https://doi.org/10.6028/NIST.SP.800-94>）：2026-12-24 通过 `Invoke-WebRequest` 核对官方标题、版本与摘要；仅引用公开摘要与机制结论，PDF 正文需按官方链接单独阅读。
- Rogue AP / Evil Twin 主动遏制（WIPS deauth）属于可能影响合法客户端射频状态的主动动作，具体厂商实现与副作用边界在主文档按 `来源报告` 口径归纳，不附真实第三方攻击步骤。

## 未取得项

- IEEE Std 802.11ax-2021、802.11be-2024、802.11-2020、802.11w-2009、802.1X-2020 原文需 IEEE 订阅，未归档；主文档中的标准机制以公开摘要与 hostap 2.11 实现字段核对，引用时标明标准编号。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
