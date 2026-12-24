# 上游原文清单（边界 SSL-VPN / 防火墙设备 CVE 矩阵）

取得时间：2026-12-24。所有文件均为按固定提交或官方页面复制的原文，未改写；校验值见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。

## CISA Known Exploited Vulnerabilities（kev-data）

- 来源 URL：https://github.com/cisagov/kev-data
- 固定提交：`2907ab2297f5f3350e92cc0e1359bcc703371a57`（`git clone --depth 1`）
- 许可：CC0 1.0（见 `CISA-KEV/LICENSE`）；原文署名保留，可公开使用，但不得使用 CISA 徽标表示背书
- 适用条件：仅作已公开利用漏洞的目录核对与厂商公告回溯入口；`knownRansomwareCampaignUse` 表示勒索活动关联，不代表特定资产已被利用

| 文件（相对本目录） | 用途 |
| --- | --- |
| `CISA-KEV/LICENSE` | CC0 1.0 许可全文 |
| `CISA-KEV/README.md` | 目录来源、同步节奏与许可说明 |
| `CISA-KEV/known_exploited_vulnerabilities_schema.json` | 字段定义（`cveID`、`vendorProject`、`product`、`cwes`、`notes` 等） |
| `CISA-KEV/known_exploited_vulnerabilities.csv` | 固定提交时的 1867 条 KEV 记录，用于八厂商 CVE 节选 |

## 厂商官方公告 HTML 快照

均于 2026-12-24 用 `Invoke-WebRequest` 抓取原始 HTML 保存，版权归发布者，独立归档，不并入自写 MIT 内容；第三方链接受其自身政策与许可约束。

| 文件（相对本目录） | 原始 URL | 对应 CVE / 公告 |
| --- | --- | --- |
| `文档/PaloAlto-CVE-2024-3400.html` | https://security.paloaltonetworks.com/CVE-2024-3400 | CVE-2024-3400，PAN-OS GlobalProtect 版本矩阵、前提与 EFR |
| `文档/Fortinet-FG-IR-24-015.html` | https://fortiguard.fortinet.com/psirt/FG-IR-24-015 | CVE-2024-21762，FortiOS/FortiProxy 版本矩阵、规避与虚拟补丁 |
| `文档/Broadcom-VMSA-2024-38812-38813.html` | https://support.broadcom.com/web/ecx/support-content-notification/-/external/content/SecurityAdvisories/0/24968 | VMSA-2024-0019.3，vCenter 响应矩阵与已知利用结论 |

> 未取得正文的公告：Citrix CTX579459、Ivanti KB-CVE-2023-46805、F5 K23605346 页面返回 JS 加载壳；SonicWall PSIRT 与 Cisco Security Center 页面 TLS 握手失败。上述页面未保存无内容壳，也未据此编造版本/补丁；主文档对应栏标「写卡时核对」，仅引用 KEV 中可核对的描述与 `notes` 链接。
