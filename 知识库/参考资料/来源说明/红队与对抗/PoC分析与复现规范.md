# 来源说明：PoC分析与复现规范（E5）

- 专题路径：`知识库/二进制/漏洞利用与开发/PoC分析与复现规范/`
- 取得日期：2026-12-20（UTC）；整理与校验日期：2026-12-21。
- 证据状态：静态阅读与固定提交归档；未编译 Log4j2、未启动 Vulhub/Solr 容器、未运行 nuclei/Metasploit/PoC、未向任何目标发送请求，也未部署或验证检测规则。

## 已归档来源

| 来源 | 固定版本 | 许可 | 归档内容 |
|---|---|---|---|
| apache/logging-log4j2 | 四个标签解引用提交：`rel/2.14.1`=`be881e503e14b267fb8a8f94b6d15eddba7ed8c4`；`rel/2.15.0`=`c30a1398a6697fb832c650870c44284d0052103e`；`rel/2.16.0`=`cffe58f6a433ea1ab60ceb129d4c9b3377acda1d`；`rel/2.17.1`=`11dafda0c43eb31cca67f3b0ed0ca9b81780db76` | Apache-2.0（`LICENSE.txt`） | 12 个文件：2.14.1 的 `JndiManager`、`JndiLookup`、`Interpolator`、`MessagePatternConverter`、`StrSubstitutor`；2.15.0 的 `JndiManager`、`MessagePatternConverter`；2.16.0 的 `JndiManager`；2.17.1 的 `JndiManager`、`JndiLookup`、`JndiManagerTest`；加仓库 `LICENSE.txt`。 |
| projectdiscovery/nuclei-templates | `b482b29b9d61db8d518dd7e1748b17308081b35c`（归档时 HEAD） | MIT（`LICENSE.md`，Copyright (c) 2025 ProjectDiscovery, Inc.） | 2 个文件：`http/cves/2021/CVE-2021-44228.yaml` 与 `LICENSE.md`。 |
| rapid7/metasploit-framework | `14b09eff8c28340b3652e107c20dbe06a23601c6`（归档时 HEAD） | 仓库 `LICENSE` 为 Debian copyright 格式，`Files: *` 声明 BSD-3-clause（Copyright 2006-2026, Rapid7, Inc.）；所选模块在 `initialize` 中声明 `MSF_LICENSE`，文件内无额外版权头 | 3 个文件：`modules/auxiliary/scanner/http/log4shell_scanner.rb`、`modules/exploits/multi/http/log4shell_header_injection.rb`、仓库 `LICENSE`。 |

以上共 17 个 SHA256 清单文件；最大归档文件为 `logging-log4j2/2.14.1/StrSubstitutor.java`（61,330 字节），整个 `上游原文/` 目录 `du -sb` 为 255,127 字节（含目录项），均远低于单文件 5 MB 上限。SHA256 清单为专题 [上游原文/SHA256SUMS.txt](../../../二进制/漏洞利用与开发/PoC分析与复现规范/上游原文/SHA256SUMS.txt)，在 `上游原文/` 下执行 `sha256sum -c SHA256SUMS.txt` 全部 OK；清单不含生成的顶层 `README.md` 与 `SHA256SUMS.txt` 自身，嵌套 LICENSE/README 仍按原字节计入。

## 选取、派生与排除

- Log4j2 只归档从日志消息到 JNDI 调用的最小链路文件，以及 2.14.1→2.15.0→2.16.0→2.17.1 修复中变化的类和一个作者测试文件；未选构建脚本、示例、文档、图形资源、其余查找器与完整仓库历史。`JndiLookup.java` 在 2.14.1/2.15.0/2.16.0 标签上逐字节相同，`Interpolator.java`、`StrSubstitutor.java` 在 2.14.1/2.15.0 相同，因此只保存必要版本以避免重复。
- nuclei-templates 只选 CVE-2021-44228 对应模板与许可证；未复制全量模板库、工作流、其他 CVE 或分类模板。模板末尾的 `# digest:` 注释为上游模板完整性摘要，按原字节保留，不是本库生成的校验。
- metasploit-framework 只选两个 Log4Shell 模块与仓库 LICENSE；未复制 `Msf::Exploit::Remote::Log4Shell` mixin、`http_headers.txt` 等数据文件、载荷、文档和其余模块。因此归档模块中的引用符号在离线目录内并不完整；本专题只静态阅读已归档行段，未运行模块，也未完整阅读 LDAP 回调/token 比对代码。
- CVE 记录 `CVEProject/cvelistV5` 的 `cves/2021/44xxx/CVE-2021-44228.json` 可公开访问，但仓库没有明确开源许可，README 指向 CVE Program Terms of Use；按本库规则只登记 URL 与固定提交 `b5994f188b6b34ca85e7ae59cf19e5d618df9d7c`，未复制正文：<https://github.com/CVEProject/cvelistV5/blob/b5994f188b6b34ca85e7ae59cf19e5d618df9d7c/cves/2021/44xxx/CVE-2021-44228.json>。
- Sigma、YARA、Suricata 与 nuclei/Metasploit 规则只给检测方向和字段映射，未复制具体上游规则文件；规则许可以各自上游仓库为准。

## 库内互证（不计入本专题目录 SHA）

- Vulhub 固定版本环境只引用不复制：`vulhub/vulhub` 提交 `45b1db10b7d45f20013686aa8e5cdf03893eb72d`（MIT），库内路径 [初始访问与多阶段利用/上游原文/vulhub/log4j/CVE-2021-44228/](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/vulhub/log4j/CVE-2021-44228/)，含 Solr 8.11.0、Log4j 2.14.1 的 `docker-compose.yml` 与说明。
- 利用链与多阶段环境长文：[04-Vulhub多阶段环境前提利用链与修复.md](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/04-Vulhub多阶段环境前提利用链与修复.md)。
- 检测响应库内专题：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[网络入侵检测](../../../检测响应/网络入侵检测/README.md)。
- 相邻基础专题：[漏洞利用基础](../../../二进制/漏洞利用与开发/漏洞利用基础/README.md)；本专题不重复内存破坏、ROP、堆利用等基础内容。

## 已知缺口

- 未做隔离实测；所有“预期观察”“检测方向”“验证矩阵”均为静态整理或实验设计，不是本机观测结果。
- 未构建/运行 Log4j2，未验证 `JndiManagerTest`，未核对不同 JDK 版本下 JNDI/LDAP 提供者、`trustURLCodebase` 与序列化行为。
- 2.16.0 的 `MessagePatternConverter` 与 `JndiLookup` 未归档；相关结论只来自已归档的 `JndiManager.java`，不从相邻版本相似性外推。
- CVE-2021-45046 等后续编号只在 Metasploit 参考区出现，未收集公告原文，不作影响范围或修复结论。
- 上游提交在 2026-12-20/21 通过 `git ls-remote` 与原始文件内容核对；后续上游移动不改变本目录固定提交与 SHA256。