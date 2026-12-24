# 上游原文说明：WPA3/PMF 能力识别与 Wi-Fi 指纹信道观测

本目录归档 `WPA3与PMF能力识别.md`（R-DEEP-034）与 `WiFi指纹与信道观测.md`（R-DEEP-036）引用的 Wireshark 与 `iw` 上游源码，取得与归档日期均为 **2026-12-24**。所有上游文件按原样复制，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：Wireshark（802.11 与 radiotap 解析器）

- 仓库：<https://github.com/wireshark/wireshark>
- 固定提交：`770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（`master`，`git clone --depth 1 --filter=blob:none --sparse`）
- 取得方式：浅克隆后从 `epan/dissectors/` 原样复制对应文件；排除 vendor、二进制与 >5 MB 文件
- 许可：GPL-2.0-or-later（许可正文见 [wireshark/COPYING](wireshark/COPYING)，本机 `tshark --version` 输出 `Licensed under the terms of the GNU General Public License (version 2 or later)`）
- 说明：**独立归档，不并入自写 MIT 内容**；GPL 代码与许可正文不得并入 MIT 项目分发。

| 文件 | 上游原路径与内容 |
| --- | --- |
| [wireshark/packet-ieee80211.c](wireshark/packet-ieee80211.c) | `epan/dissectors/packet-ieee80211.c`；`dissect_rsn_ie`（L20765/L23464）、`dissect_owe_transition_mode`（L21317）、`dissect_owe_dh_parameter`（L37270）、`ETAG_OWE_DH_PARAMETER = 32`（L705）、MFPR `0x0040` 与 MFPC `0x0080` 字段掩码（L51741–51750）、SA Query 常量 `CAT_SA_QUERY = 8` 与 `SA_QUERY_REQUEST/RESPONSE`（L1326、L1528–1530） |
| [wireshark/packet-ieee80211-radio.c](wireshark/packet-ieee80211-radio.c) | `epan/dissectors/packet-ieee80211-radio.c`；`wlan_radio.channel`、`wlan_radio.signal_dbm` 等 `wlan_radio` 无线电层派生字段的生成与注册（`hf_wlan_radio_channel`、`hf_wlan_radio_signal_dbm`，信号字段在 L1290 由 `phdr->signal_dbm` 写入） |
| [wireshark/COPYING](wireshark/COPYING) | GPL-2.0 许可正文（Wireshark 声明按 version 2 or later 许可） |

## 来源 2：iw（Linux nl80211 配置与扫描工具）

- 仓库：<https://git.kernel.org/pub/scm/linux/kernel/git/jberg/iw.git>
- 固定提交：`974751d4fd466b91892826908866050baa62dc3c`（`git clone --depth 1`；本机 WSL `iw --version` 同为 `6.17`）
- 取得方式：浅克隆后原样复制 `scan.c`、`info.c` 与 `COPYING`
- 许可：ISC（原文见 [iw/COPYING](iw/COPYING)，允许任意用途使用、复制、修改与分发，须保留版权与许可声明）
- 说明：**独立归档，不并入自写 MIT 内容**；引用函数与行号须保留版权与许可声明。

| 文件 | 上游原路径与内容 |
| --- | --- |
| [iw/scan.c](iw/scan.c) | `scan.c`；AKM 套件打印分支 `case 8` SAE（L872–873）、`case 18` OWE（L900）、`case 24` SAE-EXT-KEY（L909），RSN 能力位 `0x0040` 打印 `MFP-required`（L1047–1048）、`0x0080` 打印 `MFP-capable`（L1049–1050），Group mgmt cipher 打印（L1079–1081） |
| [iw/info.c](iw/info.c) | `info.c`；`NL80211_ATTR_CIPHER_SUITES` 密码套件枚举（L621–624）、`NL80211_FEATURE_SAE` 特性打印 `Device supports SAE with AUTHENTICATE command`（L813–814）、`SAE_OFFLOAD` 与 `SAE_OFFLOAD_AP` 扩展特性（L143、L157） |
| [iw/COPYING](iw/COPYING) | ISC 许可原文 |

## 已核对但未全文归档的公开资料

- NetworkManager `nm-settings-nmcli` 官方文档（<https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html>）与 `nmcli` 手册页（<https://networkmanager.dev/docs/api/latest/nmcli.html>）：2026-12-24 通过 `Invoke-WebRequest` 核对 `802-11-wireless-security.key-mgmt`（`owe`、`sae`、`wpa-psk`、`wpa-eap`、`wpa-eap-suite-b-192` 等）与 `802-11-wireless-security.pmf`（`default (0)`、`disable (1)`、`optional (2)`、`required (3)`）原文；因站点页面未单独标注再分发许可，按库内建设目标只登记来源与属性摘要，在两张主文档中短句引用并给出处。
- IEEE 802.11w-2009、IEEE 802.11-2020 标准原文需订阅，未归档；SAE/SA Query/PMF 协议常量由 Wireshark 4.6.9 字段表与本机合成帧解析交叉核对，本机 SA Query 定时器另参见同库 `机制长文/上游原文/hostap_2_11/src/ap/sta_info.c`。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`README.md` 与 `SHA256SUMS.txt` 自身未列入清单。
