# 上游原文说明：认可与人才体系对照

本目录为 [能力体系/README.md](../README.md) 的上游原文归档，取得时间 2026-12-24。逐字节保存 NIST 官方 PDF/HTML、公开 GitHub 二次核对文件与 CREST/SANS/ISC2 官方页面；校验见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)（13 个文件，按 `<sha256>  <相对路径>` 两空格分隔）。

## 固定来源、版本与许可

| 项目/文档 | 来源 URL | 版本/标识 | 许可与归档边界 |
| --- | --- | --- | --- |
| NIST NICE Framework | <https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-181.pdf>；资源中心 <https://www.nist.gov/itl/applied-cybersecurity/nice/nice-framework-resource-center> | SP 800-181（2017-08）；当前组件 2.2.0（2025-04-28） | 美国政府作品，公共领域 |
| CSEC2017（二次核对） | <https://github.com/ryanstraight/cybedtools> | commit `8e1e5066af2155ee443ec4ee0680386b4ecc523f` | cybedtools 许可见 `CSEC2017/cybedtools-LICENSE`（MIT）；独立归档，不并入自写 MIT 内容；CSEC2017 原版权归 ACM/IEEE/AIS/IFIP，许可限教育材料开发 |
| ISC2 CISSP | <https://www.isc2.org/Certifications/CISSP> | 2026-12-24 页面（注明 2027-04-15 新考纲） | 版权归 ISC2，未声明开放内容许可；独立归档，不并入自写 MIT 内容 |
| CREST | <https://www.crest-approved.org/skills-certifications-careers/crest-certified-red-team-specialist/>、<https://www.crest-approved.org/skills-certifications-careers/penetration-testing-examinations/>、<https://www.crest-approved.org/cyber-service-categories/red-teaming/> | 2026-12-24 抓取动态页面 | `© Copyright 2026 CREST (International)`，未声明开放内容许可；独立归档，不并入自写 MIT 内容 |
| SANS | <https://www.sans.org/cyber-security-courses/red-team-operations-adversary-emulation>、<https://www.sans.org/cyber-security-courses/advanced-red-team-operations> | 2026-12-24 抓取动态页面 | 版权归 SANS Institute，robots.txt 声明 `ai-train=no`；独立归档，不并入自写 MIT 内容 |

**未取得的上游原文**：CSEC2017 官方 PDF 未取得（`acm.org` 返回 403、`ieee.org` 返回 202、<https://cybered.acm.org/> 机器人校验；<https://csec2017.org/> 与 <https://github.com/csec2017/csec2017.github.io> 均非原项目内容）。8 个 Knowledge Areas 词表按 cybedtools 中「Confirmed against PDF」的封闭词表核对，不谎称已取得官方 PDF。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `NICE-SP800-181/NIST.SP.800-181.pdf` | §2.1.1 七类定义（PDF p15）、§2.1.2 32 个 Specialty Areas、§2.2 组件关系、附录 B 七类目录（p9）。 |
| `NICE-SP800-181/nice-getting-started.html` | 当前 5 类 42 个 Work Roles 表（OG 17 / DD 9 / IO 7 / PD 7 / IN 2）、SP 800-181r1 说明。 |
| `NICE-SP800-181/nice-current-versions.html` | 当前组件版本 2.2.0（2025-04-28）与 XLSX/JSON 下载入口。 |
| `NICE-SP800-181/nice-history.html` | 2017→2024 版本演变与类别合并说明。 |
| `CSEC2017/010-ingest-csec2017.R` | `:59-70` 8 个 Knowledge Areas 封闭词表与章节编号，`:47-57` 发布者/许可说明。 |
| `CSEC2017/csec2017.qmd` | `:16-21` 联合工作组、规范页、版本与版权许可；`:70` KA 为课程组织单元而非岗位。 |
| `CSEC2017/cybedtools-LICENSE` | 二次上游仓库许可证原文。 |
| `ISC2-CISSP/cissp.html` | CISSP 考试 Domain 1–8 清单与 2027-04-15 新考纲提示。 |
| `CREST/ccrts.html` | CCRTS 定位、CBEST 认可要求、Syllabus 七大组与考试时长。 |
| `CREST/penetration-testing-examinations.html` | CPSA/CRT/CCT INF/CCT APP/CCRTS/CCRTM 认证阶梯。 |
| `CREST/red-teaming.html` | CREST STAR 定义与红队服务说明。 |
| `SANS/SEC565-red-team-operations-adversary-emulation.html` | SEC565 六节课程大纲与实验主题。 |
| `SANS/SEC665-advanced-red-team-operations.html` | SEC665 进阶红队课程定位与目标岗位。 |

## 校验与限制

- 复验：在本目录执行 `sha256sum -c SHA256SUMS.txt` 或 PowerShell `Get-FileHash -Algorithm SHA256` 逐项比对。
- HTML 中的脚本、样式与外部资源未执行，仅作离线文字核对；PDF 按页码引用，正文只摘录分类、大纲与许可条款，不收录题库或实操步骤。
