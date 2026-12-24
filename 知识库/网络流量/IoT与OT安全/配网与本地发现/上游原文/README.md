# 上游原文说明：BLE 与 Wi-Fi 配网

本目录归档「配网与本地发现 / BLE 与 Wi-Fi 配网」引用的 BlueZ 源码及官方规范公开页面，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：BlueZ 5.79

- 仓库：<https://github.com/bluez/bluez>
- 固定标签：`5.79`，标签对象 `0845b8f6ef2ac004b1c953cf4fe4ca3458cd8e36`（`git clone --depth 1 --branch 5.79`）
- 取得方式：GitHub 浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：GNU General Public License v2（GPL-2.0-or-later），原文见 [BlueZ-5.79/COPYING](BlueZ-5.79/COPYING)
- 说明：**独立归档，不并入自写 MIT 内容**；引用函数与常量须保留 GPL 许可与版权声明。

| 文件 | 内容 |
| --- | --- |
| [BlueZ-5.79/src/agent.c](BlueZ-5.79/src/agent.c) | `REQUEST_TIMEOUT`（60 s）、`AGENT_INTERFACE`、配对/确认/授权回调（含 `AuthorizeService`） |
| [BlueZ-5.79/src/gatt-database.c](BlueZ-5.79/src/gatt-database.c) | `chrc_read_cb`/`chrc_write_cb`、`btd_device_is_trusted` 与 `req_prep_authorization` 写入授权分支、`database_add_app` |
| [BlueZ-5.79/src/advertising.c](BlueZ-5.79/src/advertising.c) | 广播实例注册与广播数据管理 |
| [BlueZ-5.79/COPYING](BlueZ-5.79/COPYING) | GPL-2.0 许可原文 |

## 来源 2：官方规范公开页面（HTML 原样保存）

规范全文 PDF 体积较大或需会员下载，本目录仅保存官方公开页面 HTML，并在主文档标注规范章节出处，不伪造条款原文。

| 文件 | 原始 URL | 内容 |
| --- | --- | --- |
| [Bluetooth-Core-Spec-5.4.html](Bluetooth-Core-Spec-5.4.html) | <https://www.bluetooth.com/specifications/specs/core-specification-5-4/> | Bluetooth Core Specification 5.4 官方发布页（取得日期 2026-12-24） |
| [Wi-Fi-Easy-Connect.html](Wi-Fi-Easy-Connect.html) | <https://www.wi-fi.org/discover-wi-fi/wi-fi-easy-connect> | Wi-Fi Easy Connect / DPP 官方介绍页（取得日期 2026-12-24） |

许可与使用：页面版权归 Bluetooth SIG, Inc. 与 Wi-Fi Alliance；**独立归档，不并入自写 MIT 内容**，仅作章节索引与版本核对。

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
