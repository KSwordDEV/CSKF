# 上游原文说明：应用安全标准目录

本目录为 [应用标准/README.md](../README.md) 的上游原文归档，取得时间 2026-12-24。按项目分目录保存 OWASP 原文 Markdown 与 LICENSE 文件，逐字节未改动；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（25 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定来源、版本与许可

| 项目 | 来源 URL | 固定 commit/tag | 许可与归档边界 |
| --- | --- | --- | --- |
| OWASP WSTG | <https://github.com/OWASP/wstg> | tag `v4.2` / `dd33419e10edb22b78d89325a6c2aad9f184e3a2` | CC BY-SA 4.0；独立归档，不并入自写 MIT 内容 |
| OWASP ASVS | <https://github.com/OWASP/ASVS> | tag `v5.0.0_release` / `5cf9b032440be53ce345ab3c130fda46ba1ce7a2` | CC BY-SA 4.0；独立归档，不并入自写 MIT 内容 |
| OWASP API-Security | <https://github.com/OWASP/API-Security> | commit `33cea37b2ffde3e2e62f6b5d79a029a22a846633`（无 tag） | CC BY-SA 4.0；独立归档，不并入自写 MIT 内容 |
| OWASP LLM Top 10（历史归档） | <https://github.com/OWASP/www-project-top-10-for-large-language-model-applications> | commit `99f4395589bdbd120ae961f9cd179e79d7f9b27f`（无 tag） | CC BY-SA 4.0；独立归档，不并入自写 MIT 内容；活跃开发已迁至 OWASP GenAI Security Project 的 2026 版 |
| OWASP MASVS | <https://github.com/OWASP/masvs> | tag `v2.1.0` / `8e133d09f4140518ed04cc254b18be9ff4990ffc` | CC BY-SA 4.0；独立归档，不并入自写 MIT 内容 |

各项目归档 5 个文件（LICENSE + 关键章节/清单/条目），排除图片、PDF、翻译与构建产物；完整原文按上表固定提交/标签获取。

## 文件说明

| 相对目录 | 归档文件 | 用途 |
| --- | --- | --- |
| `WSTG/` | `LICENSE`、`document/README.md`、`document/4-Web_Application_Security_Testing/README.md`、`01-Information_Gathering/README.md`、`12-API_Testing/README.md` | 目录层级与第 4 章 12 类结构、CC BY-SA 4.0 许可。 |
| `ASVS/` | `LICENSE.md`、`5.0/en/0x01-Frontispiece.md`、`0x03-What-is-the-ASVS.md`、`0x10-V1-Encoding-and-Sanitization.md`、`0x26-V17-WebRTC.md` | 5.0.0 版本、适用范围声明、V1–V17 章节命名与许可。 |
| `API-Security/` | `LICENSE`、`editions/2023/en/0x10-api-security-risks.md`、`0x11-t10.md`、`0xa1-broken-object-level-authorization.md`、`0xaa-unsafe-consumption-of-apis.md` | API1:2023–API10:2023 清单、评分方法与许可。 |
| `LLM-Top10/` | `LICENSE.md`、`index.md`、`2_0_vulns/LLM01_PromptInjection.md`、`LLM06_ExcessiveAgency.md`、`LLM10_UnboundedConsumption.md` | 2025 版条目命名与归档状态说明、许可。 |
| `MASVS/` | `License.md`、`Document/05-MASVS-STORAGE.md`、`07-MASVS-AUTH.md`、`12-MASVS-PRIVACY.md`、`controls/MASVS-AUTH-1.md` | 8 组目录命名、控制条目格式与许可。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash -Algorithm SHA256` 逐项比对。
- 仅复制原文文本与许可，不执行上游脚本，不改写原文件；正文索引与命令卡映射为本项目补写。
