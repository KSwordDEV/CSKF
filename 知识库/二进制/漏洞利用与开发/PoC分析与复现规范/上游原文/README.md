# 上游原文：PoC分析与复现规范

本目录保存与 CVE-2021-44228（Log4j2 JNDI 查找注入，"Log4Shell"）的补丁对比、公开 PoC 模板阅读与检测映射直接相关的三个公开来源的选定文件。上游原文未改写、未翻译；许可证原样保留。取得日期 2026-12-20。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

本专题只做静态阅读与归档：未编译、未启动容器、未运行任何 PoC、未向任何目标发送请求。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件与上游路径 |
| --- | --- | --- | --- | --- |
| `logging-log4j2/` | <https://github.com/apache/logging-log4j2> | 四个标签提交：`rel/2.14.1` -> `be881e503e14b267fb8a8f94b6d15eddba7ed8c4`；`rel/2.15.0` -> `c30a1398a6697fb832c650870c44284d0052103e`；`rel/2.16.0` -> `cffe58f6a433ea1ab60ceb129d4c9b3377acda1d`；`rel/2.17.1` -> `11dafda0c43eb31cca67f3b0ed0ca9b81780db76` | Apache-2.0（`LICENSE.txt`；已核对在 `rel/2.14.1` 与 `rel/2.17.1` 提交上内容一致） | 2.14.1：`JndiManager.java`、`JndiLookup.java`、`Interpolator.java`、`MessagePatternConverter.java`、`StrSubstitutor.java`；2.15.0：`JndiManager.java`、`MessagePatternConverter.java`；2.16.0：`JndiManager.java`；2.17.1：`JndiManager.java`、`JndiLookup.java`、`JndiManagerTest.java`；另有 `LICENSE.txt` |
| `nuclei-templates/` | <https://github.com/projectdiscovery/nuclei-templates> | `b482b29b9d61db8d518dd7e1748b17308081b35c` | MIT（`LICENSE.md`，Copyright (c) 2025 ProjectDiscovery, Inc.） | `http/cves/2021/CVE-2021-44228.yaml`（保存在 `nuclei-templates/http/cves/2021/`）；`LICENSE.md` |
| `metasploit-framework/` | <https://github.com/rapid7/metasploit-framework> | `14b09eff8c28340b3652e107c20dbe06a23601c6` | 仓库 `LICENSE` 为 Debian copyright 格式：`Files: *` 声明 BSD-3-clause（Copyright 2006-2026, Rapid7, Inc.），文件中同时列出其他第三方组件的不同许可；所选两个模块在 `initialize` 中声明 `License` 为 `MSF_LICENSE` 且文件内无额外版权头 | `log4shell_scanner.rb`（上游 `modules/auxiliary/scanner/http/log4shell_scanner.rb`）；`log4shell_header_injection.rb`（上游 `modules/exploits/multi/http/log4shell_header_injection.rb`）；`LICENSE` |

## Log4j 文件的归档名与上游路径

为便于按版本对照，`logging-log4j2/<版本>/<文件名>` 采用扁平命名；上游路径固定为：

| 归档名 | 上游路径 |
| --- | --- |
| `JndiManager.java` | `log4j-core/src/main/java/org/apache/logging/log4j/core/net/JndiManager.java` |
| `JndiLookup.java` | `log4j-core/src/main/java/org/apache/logging/log4j/core/lookup/JndiLookup.java` |
| `Interpolator.java` | `log4j-core/src/main/java/org/apache/logging/log4j/core/lookup/Interpolator.java` |
| `StrSubstitutor.java` | `log4j-core/src/main/java/org/apache/logging/log4j/core/lookup/StrSubstitutor.java` |
| `MessagePatternConverter.java` | `log4j-core/src/main/java/org/apache/logging/log4j/core/pattern/MessagePatternConverter.java` |
| `JndiManagerTest.java` | `log4j-core/src/test/java/org/apache/logging/log4j/core/net/JndiManagerTest.java` |
| `LICENSE.txt` | `LICENSE.txt`（仓库根目录；归档文本在 `rel/2.14.1`、`rel/2.17.1` 提交上逐字节一致） |

对照结论：`JndiLookup.java` 在 2.14.1、2.15.0、2.16.0 三个标签上逐字节相同（因此 2.15.0 与 2.16.0 只归档 `JndiManager.java` 与消息转换器变更）；`Interpolator.java` 与 `StrSubstitutor.java` 在 2.14.1、2.15.0 两个标签上逐字节相同（只归档 2.14.1 版本）；`MessagePatternConverter.java` 在 2.14.1 与 2.15.0 不同，两个版本都归档。

## 已存相关来源（不重复复制）

- **Vulhub**：仓库 `https://github.com/vulhub/vulhub` 固定提交 `45b1db10b7d45f20013686aa8e5cdf03893eb72d`，MIT。库内已归档于 [初始访问与多阶段利用/上游原文/vulhub](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/vulhub/)；其中 `log4j/CVE-2021-44228/` 的 `README.md`、`README.zh-cn.md` 与 `docker-compose.yml`（Apache Solr 8.11.0，依赖 Log4j 2.14.1）可直接引用。本专题不重复复制 Vulhub 文件。
- **已有长文**：库内 [04-Vulhub多阶段环境前提利用链与修复](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/04-Vulhub多阶段环境前提利用链与修复.md) 已逐行注释 Vulhub 的 Log4j 环境与利用步骤，本专题只在补丁对比与 PoC 规范处引用。
- **CVE 记录**：`CVEProject/cvelistV5` 中 `cves/2021/44xxx/CVE-2021-44228.json` 可公开访问，但仓库没有明确的开源许可文件，README 指向 CVE Program Terms of Use；按本专题规则只登记 URL，不复制正文。记录地址：<https://github.com/CVEProject/cvelistV5/blob/b5994f188b6b34ca85e7ae59cf19e5d618df9d7c/cves/2021/44xxx/CVE-2021-44228.json>（核对日期 2026-12-20）。

## 选取与排除

- **logging-log4j2** 选的是从日志消息到 JNDI 调用的最小调用链文件，以及 2.14.1、2.15.0、2.16.0、2.17.1 四个版本中随修复变化的类与一个测试文件。未选其余源码（包括 `JndiManager` 的调用方、JNDI 其他查找器）、构建脚本、示例、文档与图形资源。
- **nuclei-templates** 只选与 CVE-2021-44228 对应的一个模板及其许可证。未选仓库整体 README、其他 CVE 模板、NSFW/其他分类模板与任何工作流。
- **metasploit-framework** 只选两个 Log4Shell 相关模块与仓库许可证。未选 `Msf::Exploit::Remote::Log4Shell` mixin、数据文件（例如 `http_headers.txt`）、载荷、文档及其余模块；因此这两个文件的引用符号在离线归档中并不完整。
- **不归档**：二进制、`.git`、构建产物、单个超过 5 MB 的文件。`metasploit-framework/LICENSE` 约 68 KB，`StrSubstitutor.java` 约 61 KB，均在限额内。
- 上述提交在 2026-12-20/21 通过 `git ls-remote` 与 `raw.githubusercontent.com` 原始文件内容核对；`nuclei-templates` 与 `metasploit-framework` 使用的是当时 `HEAD`，因此以表中固定提交而非后续 `HEAD` 为准。

## 校验

在 `上游原文/` 目录执行：

```bash
cd 知识库/二进制/漏洞利用与开发/PoC分析与复现规范/上游原文
sha256sum -c SHA256SUMS.txt
```

清单包含 17 个文件（不含 `README.md` 与 `SHA256SUMS.txt` 自身），全部 `OK`。其中最大文件为 `logging-log4j2/2.14.1/StrSubstitutor.java`（61,330 字节），远低于 5 MB 正式单文件上限。

## 出处与许可

上游文件的版权与许可归各自上游作者所有；本目录完整保留其许可证文本。摘要与用途说明见 [来源说明](../../../../参考资料/来源说明/红队与对抗/PoC分析与复现规范.md)。

<!-- kb-navigation:start -->

- [logging-log4j2/](logging-log4j2/)
- [metasploit-framework/](metasploit-framework/)
- [nuclei-templates/](nuclei-templates/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
