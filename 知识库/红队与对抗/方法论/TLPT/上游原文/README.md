# 上游原文说明：TLPT 监管框架

本目录为 [TLPT/README.md](../README.md) 的上游原文归档，取得时间 2026-12-24。逐字节保存 ECB、Bank of England 与 CREST 的官方公开 PDF/HTML；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（11 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定来源、版本与许可

| 项目/文档 | 来源 URL | 版本/标识 | 许可与归档边界 |
| --- | --- | --- | --- |
| ECB TIBER-EU | <https://www.ecb.europa.eu/paym/cyber-resilience/tiber-eu/html/index.en.html>；框架 PDF <https://www.ecb.europa.eu/press/intro/publications/pdf/ecb.tiber_eu_framework_2025~b32eff9a10.en.pdf?0309990e5e167a47ca4748370a949064> | TIBER-EU Framework, January 2025（65 页）与 4 份 2025 年指南；无 commit/tag | 文档标 `ECB-RESTRICTED`（公开下载版），未声明开放内容许可；独立归档，不并入自写 MIT 内容 |
| ECB DORA 论文 | <https://www.ecb.europa.eu/press/intro/publications/pdf/ecb.miptopical240926.en.pdf> | September 2024（4 页） | ECB 发布材料，未声明开放内容许可；独立归档，不并入自写 MIT 内容 |
| Bank of England CBEST | <https://www.bankofengland.co.uk/financial-stability/operational-resilience-of-the-financial-sector/cbest-threat-intelligence-led-assessments-implementation-guide>；PDF <https://www.bankofengland.co.uk/-/media/boe/files/financial-stability/financial-sector-continuity/cbest-implementation-guide.pdf> | Implementation Guide for CBEST participants: 2024 update（59 页） | CC BY 4.0，`© 2024 Bank of England` |
| CREST | <https://www.crest-approved.org/cyber-service-categories/red-teaming/>、<https://www.crest-approved.org/membership/cbest/> | 2026-12-24 抓取动态页面 | `© Copyright 2026 CREST (International)`，未声明开放内容许可；独立归档，不并入自写 MIT 内容 |

**未取得的上游原文**：STAR-FS 规范页 <https://www.sharedassessments.org/starfs> 跳转 Microsoft Entra 登录（不可匿名获取）；EUR-Lex 上 Regulation (EU) 2022/2554 与 TLPT RTS 全文返回 HTTP 202 空响应。未伪造条款、版本或许可。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `ECB-TIBER-EU/TIBER-EU_Framework_2025.pdf` | §1 定义与 DORA 关系、§3 干系人、§5 三强制阶段、§6–9 准备/测试/收尾各步骤与时限、§10 RACI 矩阵。 |
| `ECB-TIBER-EU/TIBER-EU_TTIR_Guidance_2025.pdf` | 定向威胁情报报告必需内容、GTL 与场景起草要求、起草格式。 |
| `ECB-TIBER-EU/TIBER-EU_RTTP_Guidance_2025.pdf` | 红队测试计划指南。 |
| `ECB-TIBER-EU/TIBER-EU_Purple_Teaming_Guidance_2025.pdf` | 紫队要求、测试阶段有限紫队、收尾阶段紫队与类型。 |
| `ECB-TIBER-EU/TIBER-EU_Test_Summary_Report_Guidance_2025.pdf` | 测试总结报告必需内容与格式。 |
| `ECB-TIBER-EU/tiber-eu-index.html` | ECB TIBER-EU 官方发布页，列框架与 12 份 2025 年附件指南原文链接。 |
| `ECB-DORA/Adopting_TIBER-EU_DORA_2024.pdf` | DORA 适用范围、TIBER-EU 与 DORA TLPT 核心要求一致性与紫队强制化说明。 |
| `BoE-CBEST/CBEST_Implementation_Guide_2024.pdf` | §3 角色与保密义务、§4 四阶段流程、§5 风险管理、§6–9 各阶段输出、§10 主题分析；p5 许可声明。 |
| `BoE-CBEST/cbest-implementation-guide.html` | Bank of England CBEST 实施指南发布页与 PDF 链接。 |
| `CREST/red-teaming.html` | CREST STAR 定义与 CCRTS/红队服务说明。 |
| `CREST/cbest.html` | CREST CBEST 成员与认证相关页面。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash -Algorithm SHA256` 逐项比对。
- HTML 中的脚本、样式与外部资源未执行，仅作离线文字核对；PDF 按页码引用，正文只摘录流程、角色与交付要求，不写入真实实体、情报源或攻击步骤。
