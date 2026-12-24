# 上游原文：NIST SP 800-115 选段与 PTES 自动化框架

本目录保存专题 [物理安全评估标准与方法](../机制与源码拆解-评估标准.md) 引用的上游材料。两份材料来源不同，分别说明。

## NIST SP 800-115

- 来源：NIST Computer Security Division，*Technical Guide to Information Security Testing and Assessment*，NIST Special Publication 800-115，2008 年 9 月。
- 原始地址：<https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-115.pdf>
- 版本：2008-09 正式版（PDF 共 80 页，544,047 字节）；未取 Git 提交，使用官方 PDF 固定版本。
- 取得时间：2026-12-24；取得方式：`Invoke-WebRequest` 下载官方 PDF 到临时目录，用 `pypdf` 提取选定页面文本。
- 许可：NIST 出版物为美国政府作品，在美国属公有领域（17 U.S.C. §105）；本目录仅保存选段文本提取稿，不从属于任何商业标准。
- 文件：`NIST-SP800-115/nist800-115-选段.txt`（75,063 字节），选段为 PDF 第 10–13、36–39、42–45、55–57、62–63、67–71 页，对应 NIST SP 800-115 第 1–2 章概述、5.2 渗透测试四阶段、第 6 章评估规划、第 7 章执行、第 8 章后测活动与附录 B ROE 模板；页标题以 `===== PDF 第 N 页 =====` 保留，正文未人为改动，仅做固定页面提取。

## PTES Automation Framework

- 来源：`penetration-testing-execution-standard/ptes`（PTES Automation Framework by Rick Flores，仓库名与内容均为旧版自动化参考工具，不是 PTES 标准正文）。
- 原始地址：<https://github.com/penetration-testing-execution-standard/ptes>
- 固定提交：`c8143df37d6fd4c32348d0757a6aeb3d72dcf65d`（分支 `master`，浅克隆取得）。
- 取得时间：2026-12-24。
- 许可：仓库 README `## License` 声明为 new BSD License；仓库根目录未包含独立 `LICENSE` 文件，本目录保留其原始 README 声明。**独立归档，不并入自写 MIT 内容。**
- 文件：
  - `PTES-Automation/README.md`：阶段列表（Pre-engagement Interactions、Intelligence Gathering、Threat Modeling、Vulnerability Analysis、Exploitation、Post Exploitation、Reporting）与许可声明。
  - `PTES-Automation/lib/phases.rb`：`Phases.build_using_questions` 录入 `name`、`type`、`contact`/`email`/`phone`、`length`、`ips`（范围内 IP 数）、`price` 等基础字段；本库仅引用其字段结构，不执行 Ruby 代码。

## 未取得的材料与限制

- PTES 标准正文（`pentest-standard.org`）：当前环境 TLS 握手失败，Web Archive 返回 503，未取得；正式评估须参考 PTES 官方发布版。
- ISO/IEC 27001:2022 附录 A 7.1–7.4：付费版权标准，正文未复制；仅按公开控制标题与目标做文档核对。
- 本目录只包含上述选段与旧版自动化框架子集，不代表 NIST、PTES 或 ISO 官网的完整镜像。

## 校验

`SHA256SUMS.txt` 列出本目录 3 个内容文件的 SHA-256，路径相对 `上游原文/`；在 `上游原文/` 目录按清单逐行核对（`sha256sum -c SHA256SUMS.txt`）。
