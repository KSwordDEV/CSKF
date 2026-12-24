# 上游原文说明：hostapd / wpa_supplicant 2.11 与 FreeRADIUS 3.2 企业认证配置

本目录归档「代码卡 / hostapd FreeRADIUS 企业认证配置」引用的 hostap 2.11 与 FreeRADIUS 3.2.9 原生配置样本及许可，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：hostap（hostapd + wpa_supplicant）2.11

- 仓库：`https://w1.fi/hostap.git`（官方 Git 仓库）
- 固定标签：`hostap_2_11`，标签对象 `e313f6c0a8e8a95ece631644e8356c6b4c7ca3c5`，提交 `d945ddd368085f255e68328f2d3b020ceea359af`（`git clone --depth 1 --branch hostap_2_11`）
- 取得方式：浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：BSD 许可（Copyright (c) 2002-2022, Jouni Malinen 等），原文见 [hostap_2_11/COPYING](hostap_2_11/COPYING)
- 说明：**独立归档，不并入自写 MIT 内容**

| 文件 | 内容 |
| --- | --- |
| [hostap_2_11/hostapd/hostapd.conf](hostap_2_11/hostapd/hostapd.conf) | AP 侧配置项注释样本（`wpa_key_mgmt`、`ieee80211w`、`auth_server_*` 等） |
| [hostap_2_11/hostapd/hostapd.eap_user](hostap_2_11/hostapd/hostapd.eap_user) | 集成 EAP 服务器身份/方法/密码格式说明 |
| [hostap_2_11/wpa_supplicant/wpa_supplicant.conf](hostap_2_11/wpa_supplicant/wpa_supplicant.conf) | supplicant 配置样本（`key_mgmt=WPA-EAP`、`eap=TLS`、`key_mgmt=SAE`） |
| [hostap_2_11/COPYING](hostap_2_11/COPYING) | BSD 许可原文 |

## 来源 2：FreeRADIUS Server 3.2.9

- 仓库：`https://github.com/freeradius/freeradius-server.git`
- 固定标签：`release_3_2_9`，提交 `23811c830f1230ad466b3fc597e5676c045f8e0c`（`git clone --depth 1 --branch release_3_2_9`）
- 取得方式：GitHub 浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：GNU General Public License v2（GPL-2.0），原文见 [freeradius_3_2_9/LICENSE](freeradius_3_2_9/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；GPL 原文保留，引用与再分发须遵守 GPL-2.0

| 文件 | 内容 |
| --- | --- |
| [freeradius_3_2_9/raddb/mods-available/eap](freeradius_3_2_9/raddb/mods-available/eap) | EAP 模块配置（`default_eap_type`、`tls-config`、`tls`/`ttls`/`peap` 子段） |
| [freeradius_3_2_9/raddb/clients.conf](freeradius_3_2_9/raddb/clients.conf) | RADIUS 客户端、共享密钥与 `require_message_authenticator` 说明 |
| [freeradius_3_2_9/LICENSE](freeradius_3_2_9/LICENSE) | GPL-2.0 许可原文 |

## 说明

- FreeRADIUS 3.2 的 `eap.conf` 在源码树内位于 `raddb/mods-available/eap`，安装时由 `mods-enabled/eap` 软链引用；部署环境中常以 `eap.conf` 名称出现在旧文档中，本卡按实际文件 `mods-available/eap` 归档。
- 两份上游配置样本中的默认口令（如 `testing123`、`whatever`、`password`）仅用于上游示例，不得用于任何部署；卡片中以占位符替代。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
