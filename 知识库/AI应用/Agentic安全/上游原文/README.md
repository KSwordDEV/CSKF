# 上游原文说明：OWASP Agentic ASI 2026 官方公开文档

本目录归档 [Agentic安全](../README.md) 引用的 OWASP Gen AI Security Project 官方公开页面 HTML，逐字节保留 `Invoke-WebRequest` 取得的原始响应内容。取得时间 2026-12-24；逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源 URL、抓取日期与许可

- 发布者：OWASP Gen AI Security Project（<https://genai.owasp.org/>）。
- 许可：站点页脚声明「Unless otherwise specified, all content on the site is Creative Commons Attribution-ShareAlike v4.0」，即 CC BY-SA 4.0；OWASP 与 OWASP 徽标为 OWASP Foundation, Inc. 商标。归档 HTML 独立归档，不并入自写 MIT 内容；引用时须保留署名与相同方式共享条件，不含任何保证。
- 抓取日期：2026-12-24；抓取方式：PowerShell `Invoke-WebRequest -UseBasicParsing`，保存原始 HTML（未做文本重写）。
- 版本标识：页面标题与路径对应 `OWASP Top 10 For Agentic Applications 2026`（ASI01–ASI10）与 `OWASP Top 10 For LLM Applications 2026`（LLM01–LLM10）；页面未给出固定 git commit 或静态 tag，页面版权标注 `© 2025 OWASP Foundation, Inc.`。

| 归档文件 | 原始 URL | 抓取日期 |
| --- | --- | --- |
| `OWASP-ASI-Top10-2026.html` | <https://genai.owasp.org/top-10-for-agentic-applications-2026/> | 2026-12-24 |
| `OWASP-ASI02-2026.html` | <https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/> | 2026-12-24 |
| `OWASP-ASI03-2026.html` | <https://genai.owasp.org/agentic-applications-2026/asi03-identity-and-privilege-abuse/> | 2026-12-24 |
| `OWASP-ASI06-2026.html` | <https://genai.owasp.org/agentic-applications-2026/asi06-memory-context-poisoning/> | 2026-12-24 |
| `OWASP-LLM-Top10-2026.html` | <https://genai.owasp.org/top-10-for-llm-applications-2026/> | 2026-12-24 |

## 文件说明与适用条件

- `OWASP-ASI-Top10-2026.html`：ASI01–ASI10 风险项名称与摘要（Top 10 For Agentic Applications 2026），作为清单核对依据。
- `OWASP-ASI02-2026.html`：ASI02 Tool Misuse and Exploitation 全文页面，含与 LLM06:2025、ASI03、ASI04、ASI05 的边界说明。
- `OWASP-ASI03-2026.html`：ASI03 Identity and Privilege Abuse 全文页面，含身份/委托/凭证继承与 Excessive Agency (LLM06:2025) 的演进关系。
- `OWASP-ASI06-2026.html`：ASI06 Memory & Context Poisoning 全文页面，含与 ASI01、ASI08、LLM01/04/08:2025 的边界说明。
- `OWASP-LLM-Top10-2026.html`：LLM01–LLM10（2026 版）清单，用于与 ASI 2026 对照。

适用条件：OWASP 清单为风险框架与指南而非可执行检测规则；页面内容为在线版本，可能随项目更新变更，离线引用以本目录存档与 SHA-256 为准。未归档 ASI01、ASI04、ASI05、ASI07–ASI10 的单条详情页、白皮书 PDF 与视频资源；相关条目在主文只按总览页摘要记录。

复验方式：对本目录运行 `sha256sum -c SHA256SUMS.txt`，或逐文件对照 [SHA256SUMS.txt](SHA256SUMS.txt)。
