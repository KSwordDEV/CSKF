# PoC分析与复现规范

本专题面向“拿到一个公开漏洞说明或 PoC 模板，怎样在固定版本环境里读懂它、最小化复现、对照补丁并映射到检测与修复”的问题。专题以 CVE-2021-44228（Log4j2 JNDI 查找注入，Log4Shell）为贯穿案例：归档 Apache Log4j2 2.14.1 至 2.17.1 的修复相关源码、ProjectDiscovery 的 nuclei 检测模板与 Rapid7 Metasploit 的扫描/利用模块，再补写中文调用链拆解、逐行注释与检测映射。

范围只含公开源码、公开 PoC 模板与许可明确的公开材料。专题只做静态归档与阅读：没有启动容器、编译 Log4j2、运行任何 PoC 或扫描模块、向任何地址发送请求，也没有采集真实目标数据。所有“预期观察/检测方向”均标明为来源报告或静态推导，不等同于本机实测结果。

## 目录

| 路径 | 内容 |
| --- | --- |
| [README.md](README.md) | 范围、阅读顺序、证据状态、来源与许可 |
| [机制与源码拆解.md](机制与源码拆解.md) | 固定版本环境与补丁对比方法；Log4j2 从 `%m` 到 `InitialContext.lookup` 的完整调用链；nuclei 与 Metasploit 模板的结构；版本差异、前提、失败现象与检测盲区 |
| [拆解注释/JndiManager-2.14.1与2.15.0注释.md](拆解注释/JndiManager-2.14.1与2.15.0注释.md) | 逐函数对照 2.14.1 的无检查 `lookup` 与 2.15.0 的协议/主机/类/属性白名单 |
| [拆解注释/MessagePatternConverter-2.14.1与2.15.0注释.md](拆解注释/MessagePatternConverter-2.14.1与2.15.0注释.md) | 逐段对照 `%m` 的查找开关：2.14.1 默认替换，2.15.0 默认不替换且需显式 `lookups` |
| [拆解注释/CVE-2021-44228-nuclei模板注释.md](拆解注释/CVE-2021-44228-nuclei模板注释.md) | nuclei 模板 85 行的逐段注释：变量、两条 raw 请求、interactsh 匹配与提取 |
| [检测映射.md](检测映射.md) | 系统观测点、Sigma/YARA/Suricata 方向、覆盖条件与盲区、隔离验证设计；明确未实测边界 |
| [上游原文/README.md](上游原文/README.md) | 三个来源的固定提交、许可、归档路径与排除范围 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 17 个上游文件的 SHA-256 清单（相对 `上游原文/`） |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 的“固定版本与补丁对比方法”“调用链”两节，确认漏洞成立依赖哪个版本、哪个默认配置和哪条调用路径。
2. 对照 [JndiManager 注释](拆解注释/JndiManager-2.14.1与2.15.0注释.md) 与 [MessagePatternConverter 注释](拆解注释/MessagePatternConverter-2.14.1与2.15.0注释.md)，把 2.14.1 → 2.15.0 → 2.16.0 → 2.17.1 的修复拆成“消息查找开关 / JNDI 白名单 / JNDI 默认禁用 / 开关细拆”四步。
3. 读 [nuclei 模板注释](拆解注释/CVE-2021-44228-nuclei模板注释.md)，对比 [机制与源码拆解.md](机制与源码拆解.md) 中对 Metasploit 两个模块的分析，总结“PoC 模板实际观测的是什么、哪些结论它支撑不了”。
4. 最后读 [检测映射.md](检测映射.md)，按观测点、规则方向、盲区与隔离验证设计整理自己的实验记录。
5. 需要固定版本环境时，使用已归档的 [Vulhub Log4j 环境](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/vulhub/log4j/CVE-2021-44228/docker-compose.yml) 与 [多阶段环境长文](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/04-Vulhub多阶段环境前提利用链与修复.md)；本专题不重复归档，也未启动该环境。

## 证据状态

- **来源原文**：可直接在归档文件中读到的代码、模板字段或注释，均给出文件与行号；归档文件经 `sha256sum -c` 校验。
- **来源报告**：nuclei 模板的 `description`/`remediation`、Metasploit 模块的 `Description` 与 Vulhub 说明等上游作者表述，按原文引用并标注。
- **静态推导/预期**：本库作者依据调用链、配置和模板语义补充的解释、预期现象与检测方向，文中单独标注。
- **本机实测**：无。本库没有运行 PoC、没有启动 Solr/Log4j2 环境、没有运行 nuclei 或 Metasploit、没有验证任何 Sigma/YARA/Suricata 规则。
- **校验**：在 `上游原文/` 执行 `sha256sum -c SHA256SUMS.txt`，17 个文件全部 `OK`（2026-12-21）。不含 `README.md` 与 `SHA256SUMS.txt` 自身；最大文件 `logging-log4j2/2.14.1/StrSubstitutor.java` 为 61,330 字节，全部小于 5 MB。

## 来源与许可摘要

| 来源 | 固定版本 | 许可 | 归档内容 |
| --- | --- | --- | --- |
| [apache/logging-log4j2](https://github.com/apache/logging-log4j2) | `rel/2.14.1` = `be881e503e14b267fb8a8f94b6d15eddba7ed8c4`；`rel/2.15.0` = `c30a1398a6697fb832c650870c44284d0052103e`；`rel/2.16.0` = `cffe58f6a433ea1ab60ceb129d4c9b3377acda1d`；`rel/2.17.1` = `11dafda0c43eb31cca67f3b0ed0ca9b81780db76` | Apache-2.0（`LICENSE.txt`） | 12 个 Java 文件 + `LICENSE.txt`：2.14.1 的 `JndiManager`、`JndiLookup`、`Interpolator`、`MessagePatternConverter`、`StrSubstitutor`；2.15.0 的 `JndiManager`、`MessagePatternConverter`；2.16.0 的 `JndiManager`；2.17.1 的 `JndiManager`、`JndiLookup`、`JndiManagerTest` |
| [projectdiscovery/nuclei-templates](https://github.com/projectdiscovery/nuclei-templates) | `b482b29b9d61db8d518dd7e1748b17308081b35c` | MIT（`LICENSE.md`，Copyright (c) 2025 ProjectDiscovery, Inc.） | `http/cves/2021/CVE-2021-44228.yaml`、`LICENSE.md` |
| [rapid7/metasploit-framework](https://github.com/rapid7/metasploit-framework) | `14b09eff8c28340b3652e107c20dbe06a23601c6` | `Files: *` 为 BSD-3-clause（`LICENSE`，Copyright 2006-2026, Rapid7, Inc.）；仓库 `LICENSE` 同时列出未选第三方组件的不同许可 | `log4shell_scanner.rb`、`log4shell_header_injection.rb`、`LICENSE` |
| [vulhub/vulhub](https://github.com/vulhub/vulhub)（只引用，库内已存） | `45b1db10b7d45f20013686aa8e5cdf03893eb72d` | MIT | 位于 [初始访问与多阶段利用/上游原文/vulhub](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/vulhub) |

取得日期均为 2026-12-20。逐文件路径、许可原文与排除范围见 [上游原文/README.md](上游原文/README.md)；完整来源说明见 [PoC分析与复现规范来源说明](../../../参考资料/来源说明/红队与对抗/PoC分析与复现规范.md)。

## 相邻目录

- [漏洞利用基础](../漏洞利用基础/README.md)：内存破坏、ROP、堆利用等基础；本专题不重复这些内容。
- [初始访问与多阶段利用](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/README.md)：Vulhub 的 Log4j/Solr 固定版本环境与利用链注释已在该专题归档。
- [检测响应：Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[网络入侵检测](../../../检测响应/网络入侵检测/README.md)：本专题只给出检测方向与盲区，不在这里改名或复制规则。
- [红队与对抗](../../README.md)：上级方向入口。

## 出处与许可

原创正文与拆解注释采用项目 MIT 许可；上游原文、引用片段与许可文件按各自原许可归属，保留版权与许可文本。上游固定提交与校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。本专题未核实 CVE 记录库的再分发许可，因此只登记其 URL，见 [来源说明](../../../参考资料/来源说明/红队与对抗/PoC分析与复现规范.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
