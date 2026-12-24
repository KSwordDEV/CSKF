# 上游原文说明：进攻链（TA0001/TA0002/TA0003/TA0004 与相关技术页）

本目录为 `方法论/进攻链/` 下 [初始访问.md](../初始访问.md)、[社会工程.md](../社会工程.md)、[执行与持久化索引.md](../执行与持久化索引.md)、[提权-Windows.md](../提权-Windows.md)、[提权-Linux云.md](../提权-Linux云.md) 的共用上游原文归档，取得日期 **2026-12-24**。文件由 `Invoke-WebRequest` 从 MITRE ATT&CK 官网抓取后原样保存，未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（`<sha256>  <相对路径>` 两空格分隔，覆盖 31 个上游文件，不含本说明与校验清单本身）。

## 来源、版本与许可

- 来源：MITRE ATT&CK 官方公开文档 <https://attack.mitre.org/>，抓取日期 2026-12-24，使用 `Invoke-WebRequest -UseBasicParsing` 保存返回的 HTML 文本。页面底部提示为 `ATT&CK content v20.2`、`Website v5.2.2`（如 `文档/TA0001.html` 页面源码中的 `ATT&CK content v20.2`）。
- 页面 URL 规则：战术 `/tactics/<TA####>/`，技术 `/techniques/<T####>/`，子技术 `/techniques/<T####>/<###>/`；本地文件名为 `文档/<ID>.html`（子技术保留点号，如 `T1548.002.html`）。
- 许可：MITRE ATT&CK 许可（许可全文见 [ATTACK-LICENSE.txt](ATTACK-LICENSE.txt)，逐字节复制自库内 `方法论/ATT&CK/上游原文/attack-stix-data-v20.2/LICENSE.txt`，对应 `mitre-attack/attack-stix-data` 标签 `v20.2`、提交 `1a83e72713353005cd271abcf6a7ff18dae2e80f`）。许可要求再分发时复现 MITRE 版权声明与许可声明：`© 2026 The MITRE Corporation. This work is reproduced and distributed with the permission of The MITRE Corporation.` **独立归档，不并入自写 MIT 内容。**

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `ATTACK-LICENSE.txt` | MITRE ATT&CK 许可原文与版权声明。 |
| `文档/TA0001.html` | Initial Access 战术页：22 条技术（含 4 个 T1566 子技术、3 个 T1195 子技术、4 个 T1078 子技术）及描述。 |
| `文档/TA0002.html` | Execution 战术页：22 条父技术及子技术清单。 |
| `文档/TA0003.html` | Persistence 战术页：21 条父技术及子技术清单。 |
| `文档/TA0004.html` | Privilege Escalation 战术页：11 条父技术及子技术清单。 |
| `文档/T1566.html`、`T1598.html`、`T1684.html` | Phishing、Phishing for Information、Social Engineering 技术页，含 Detection Strategy 与 Analytic 编号。 |
| `文档/T1078.html`、`T1078.004.html` | Valid Accounts 及 Cloud Accounts 子技术页。 |
| `文档/T1190.html`、`T1133.html`、`T1195.html`、`T1199.html`、`T1200.html`、`T1091.html` | 初始访问其余入口：面向公众应用利用、外部远程服务、供应链、信任关系、硬件添加、可移动介质复制。 |
| `文档/T1059.html`、`T1204.html`、`T1053.html`、`T1547.html` | 执行与持久化索引引用的 Command and Scripting Interpreter、User Execution、Scheduled Task/Job、Boot or Logon Autostart Execution 技术页。 |
| `文档/T1548.html`、`T1548.001.html`、`T1548.002.html`、`T1548.003.html` | Abuse Elevation Control Mechanism 及其 Setuid/Setgid、Bypass UAC、Sudo and Sudo Caching 子技术页。 |
| `文档/T1134.html`、`T1543.003.html`、`T1574.html`、`T1068.html` | Access Token Manipulation、Windows Service、Hijack Execution Flow、Exploitation for Privilege Escalation 技术页。 |
| `文档/T1556.html`、`T1611.html`、`T1098.html` | Modify Authentication Process、Escape to Host、Account Manipulation 技术页。 |

## 未在本目录重复归档的上游

- Social-Engineer Toolkit 源码与 `T1566.*`、`T1598.004`、`T1684.*` 页面已在 [知识库/红队与对抗/方法论/社会工程/上游原文/README.md](../../../知识库/红队与对抗/方法论/社会工程/上游原文/README.md) 归档；Defense Impairment 页面与 `attack-stix-data` STIX 仓库说明见 [方法论/ATT&CK/上游原文/README.md](../../ATT&CK/上游原文/README.md)；Atomic Red Team 的持久化与初始访问测试定义见 [持久化与启动链/README.md](../../../知识库/检测响应/持久化与启动链/README.md) 与 [初始访问与多阶段利用/README.md](../../../知识库/安全开发/公开漏洞分析/初始访问与多阶段利用/README.md)。同一正文只存一份，本目录以相对链接引用。
- 未抓取页面内嵌的 JavaScript、CSS、图片与外部参考文献全文；页面中的 `Detection Strategy`、`Analytic`、`Mitigation` 编号均来自已保存 HTML 的静态文本。

## 校验与限制

- 在本目录执行 `sha256sum -c SHA256SUMS.txt`，或用 PowerShell 对 `SHA256SUMS.txt` 每行逐文件比对 `Get-FileHash -Algorithm SHA256`。共 30 个 HTML 页面 + 1 个许可文本，合计 3,010,419 字节，最大单文件 `文档/T1543.003.html` 为 289,899 字节，均低于 5 MB。
- 页面为动态站点抓取快照，包含导航栏与页脚；技术描述、子技术清单与检测策略编号来自页面静态文本，与 `mitre-attack/attack-stix-data` `v20.2` 对齐时仍须按固定提交复核。本库未执行任何页面中的检测或攻击步骤。
