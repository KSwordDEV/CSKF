# 上游原文归档说明（Burp / Nessus / AWVS 场景卡与证据规范）

Burp Suite、Nessus 与 Acunetix Web Vulnerability Scanner（AWVS，现品牌为 Invicti Web + API / Invicti Standard）均为商业闭源工具，无开源源码上游。本目录保存从各厂商官方文档站点抓取的 9 个 HTML 页面原件，仅用于离线核对与引用；未改写页面内容，未抓取登录后的付费文档或工具二进制。取得日期统一为 **2026-12-24**。

| 文件名 | 原始 URL | 来源 / 版本线索 |
| --- | --- | --- |
| [Burp-Setting-Target-Scope.html](Burp-Setting-Target-Scope.html) | https://portswigger.net/burp/documentation/desktop/getting-started/setting-target-scope | PortSwigger，Burp Suite 文档「Setting the target scope」 |
| [Burp-Running-Your-First-Scan.html](Burp-Running-Your-First-Scan.html) | https://portswigger.net/burp/documentation/desktop/getting-started/running-your-first-scan | PortSwigger，「Running your first scan」 |
| [Burp-Generate-Reports.html](Burp-Generate-Reports.html) | https://portswigger.net/burp/documentation/desktop/getting-started/generate-reports | PortSwigger，「Generating a report」 |
| [Nessus-GettingStarted.html](Nessus-GettingStarted.html) | https://docs.tenable.com/nessus/Content/GettingStarted.htm | Tenable，Nessus 10.12.x User Guide，页内 `Last updated: December 15, 2026` |
| [Nessus-Scans.html](Nessus-Scans.html) | https://docs.tenable.com/nessus/Content/Scans.htm | Tenable，Nessus 10.12「Scans」 |
| [Nessus-ScanResults.html](Nessus-ScanResults.html) | https://docs.tenable.com/nessus/Content/ScanResults.htm | Tenable，Nessus 10.12「Scan Results」 |
| [Nessus-ScanReportFormats.html](Nessus-ScanReportFormats.html) | https://docs.tenable.com/nessus/Content/ScanReportFormats.htm | Tenable，Nessus 10.12「Scan Exports and Reports」 |
| [Invicti-Standard-ReleaseNotes.html](Invicti-Standard-ReleaseNotes.html) | https://docs.invicti.com/ie-is/invicti-standard | Invicti，Invicti Standard release notes（页内 `Release v26.12.0`，2026-12-10） |
| [Acunetix-Website-Security-Scanner.html](Acunetix-Website-Security-Scanner.html) | https://www.acunetix.com/vulnerability-scanner/website-security-scanner/ | Acunetix / Invicti，Website Security Scanner 产品文档页 |

`docs.portswigger.net` 与 `docs.acunetix.com` 在当前网络下 TLS 握手失败，`https://www.invicti.com/blog/web-security/false-positives-web-application-security` 返回 403，因此改用上表可核验的同厂商官方页面；未取得 AWVS 13.x 离线手册全文，相关界面字段标「写卡时核对」。

## 许可与使用边界

以上页面为厂商公开文档，版权归 PortSwigger、Tenable、Invicti 所有，**独立归档，不并入自写 MIT 内容**；仅保存原始 HTML 供离线核对，不复制其图表、商标或付费内容，不对其许可作法律解释。扫描配置与证据规范中的自写模板、表格与核对清单按本库 MIT 约定。

## 校验

9 个 HTML 文件的 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)，路径相对本目录。所有页面均小于 5 MB，未执行工具安装、扫描或对任何目标发起请求。

<!-- kb-navigation:start -->

- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
