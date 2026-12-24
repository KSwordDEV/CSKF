# 上游原文说明：SSDP 与 UPnP

本目录归档「配网与本地发现 / SSDP 与 UPnP」专题引用的 MiniUPnPd 源码与 UPnP Device Architecture 2.0 规范，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：MiniUPnPd 2.3.7

- 仓库：<https://github.com/miniupnp/miniupnp>
- 固定标签：`miniupnpd_2_3_7`，标签对象 `b9f21a9cfe9d90afbd87dcff290a8dc8c078409b`（`git clone --depth 1 --branch miniupnpd_2_3_7`）
- 取得方式：GitHub 浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：BSD 3-Clause License，原文见 [miniupnpd-2.3.7/LICENSE](miniupnpd-2.3.7/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；保留版权声明与免责条款。

| 文件 | 内容 |
| --- | --- |
| [miniupnpd-2.3.7/miniupnpd/minissdp.c](miniupnpd-2.3.7/miniupnpd/minissdp.c) | `ProcessSSDPRequest`/`ProcessSSDPData` 的 M-SEARCH/ST/MX 解析、`SendSSDPNotify` 的 ssdp:alive 构造与随机响应延迟 |
| [miniupnpd-2.3.7/miniupnpd/upnpdescgen.c](miniupnpd-2.3.7/miniupnpd/upnpdescgen.c) | 设备描述 XML（`<root>`/`<device>`/`<serviceList>`/`<URLBase>`）生成 |
| [miniupnpd-2.3.7/miniupnpd/upnpsoap.c](miniupnpd-2.3.7/miniupnpd/upnpsoap.c) | `ExecuteSoapAction`、`AddPortMapping`/`DeletePortMapping`/`GetSpecificPortMappingEntry` 动作分发 |
| [miniupnpd-2.3.7/miniupnpd/upnppermissions.c](miniupnpd-2.3.7/miniupnpd/upnppermissions.c) | `read_permission_line`/`check_upnp_rule_against_permissions` 的 allow/deny 端口与正则规则 |
| [miniupnpd-2.3.7/LICENSE](miniupnpd-2.3.7/LICENSE) | BSD 3-Clause 许可原文 |

## 来源 2：UPnP Device Architecture 2.0

- 文档：UPnP Device Architecture Version 2.0（2020-04-17 文件版），Open Connectivity Foundation
- 原始地址：<https://openconnectivity.org/upnp-specs/UPnP-arch-DeviceArchitecture-v2.0-20200417.pdf>（由 <https://openconnectivity.org/developer/specifications/upnp-resources/upnp/> 链接）
- 取得方式：PowerShell `Invoke-WebRequest` 抓取官方 PDF 原样保存（1,983,495 字节，低于 5 MB 上限）
- 许可与使用：© 2015 Open Connectivity Foundation, Inc.，按 OCF 规范分发条款引用；**独立归档，不并入自写 MIT 内容**

| 文件 | 内容 |
| --- | --- |
| [UPnP-DA-2.0/UPnP-arch-DeviceArchitecture-v2.0-20200417.pdf](UPnP-DA-2.0/UPnP-arch-DeviceArchitecture-v2.0-20200417.pdf) | §1 Discovery、§2 Description（设备与服务描述 XML、`<UDN>`/`<SCPDURL>`/`<controlURL>`）、§3 Control（SOAP 1.1 UPnP Profile、动作调用） |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
