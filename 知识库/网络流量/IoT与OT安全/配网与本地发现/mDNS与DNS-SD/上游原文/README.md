# 上游原文说明：mDNS 与 DNS-SD

本目录归档「配网与本地发现 / mDNS 与 DNS-SD」专题引用的 RFC 与 Avahi 源码，取得与归档日期均为 **2026-12-24**。所有文件按上游原样保存，未改动字符；校验和见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 1：RFC 6762 与 RFC 6763

- 文档：RFC 6762 *Multicast DNS*（2013-02）、RFC 6763 *DNS-Based Service Discovery*（2013-02），IETF
- 原始地址：<https://www.rfc-editor.org/rfc/rfc6762.txt>、<https://www.rfc-editor.org/rfc/rfc6763.txt>
- 取得方式：PowerShell `Invoke-WebRequest` 抓取官方纯文本后原样保存
- 许可与使用：版权归 IETF Trust 与文档作者，按 RFC 发布条款引用；**独立归档，不并入自写 MIT 内容**

| 文件 | 内容 |
| --- | --- |
| [RFC/rfc6762.txt](RFC/rfc6762.txt) | §6 Responding、§9 Conflict Resolution、§10.2 cache-flush bit 等 mDNS 核心条款 |
| [RFC/rfc6763.txt](RFC/rfc6763.txt) | §4 Service Instance Enumeration、§7.1 Subtypes、§9 Service Type Enumeration 等 DNS-SD 条款 |

## 来源 2：Avahi 0.8

- 仓库：<https://github.com/avahi/avahi>
- 固定标签：`v0.8`，标签对象 `f060abee2807c943821d88839c013ce15db17b58`（`git clone --depth 1 --branch v0.8`）
- 取得方式：GitHub 浅克隆后按原路径复制；排除 vendor、二进制与 >5 MB 文件
- 许可：GNU Lesser General Public License v2.1 及后续版本（LGPL-2.1-or-later），原文见 [avahi-v0.8/LICENSE](avahi-v0.8/LICENSE)
- 说明：**独立归档，不并入自写 MIT 内容**；引用函数与行号须保留 LGPL 许可与版权声明。

| 文件 | 内容 |
| --- | --- |
| [avahi-v0.8/avahi-core/announce.c](avahi-v0.8/avahi-core/announce.c) | `next_state`/`go_to_initial_state` 的探测、通告与 250 ms jitter 状态机 |
| [avahi-v0.8/avahi-core/cache.c](avahi-v0.8/avahi-core/cache.c) | `avahi_cache_update` 的 TTL=0 goodbye、cache-flush 1 秒内旧记录淘汰与半 TTL 判据 |
| [avahi-v0.8/avahi-core/browse-service.c](avahi-v0.8/avahi-core/browse-service.c) | 服务实例浏览与 `browse_service_callback` 处理 |
| [avahi-v0.8/avahi-client/browser.c](avahi-v0.8/avahi-client/browser.c) | 客户端服务浏览/解析接口与浏览回调 |
| [avahi-v0.8/LICENSE](avahi-v0.8/LICENSE) | LGPL 许可原文 |

## 校验

在 `上游原文/` 目录内核对：

```powershell
Get-Content SHA256SUMS.txt | ForEach-Object {
  $hash, $path = $_ -split '  ', 2
  (Get-FileHash -Algorithm SHA256 -Path $path).Hash.ToLower() -eq $hash
}
```

全部返回 `True` 表示归档文件与清单一致；`SHA256SUMS.txt` 自身未列入清单。
