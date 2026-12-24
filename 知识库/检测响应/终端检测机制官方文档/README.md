# 终端检测机制官方文档

这里保存微软 Windows 官方文档中与脚本扫描和事件追踪相关的原文，用于对照免杀、EDR 对抗测试里的“绕过了什么”和“留下了什么遥测”。原文来自 `MicrosoftDocs/win32` 的 `desktop-src/AMSI` 与 `desktop-src/ETW` 目录，按原路径保存 Markdown 与 AMSI 配图，未翻译、未改写。

## 入口

- [AMSI 门户](MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-portal.md)：Antimalware Scan Interface 的入口与各 API 文档索引。
- [How AMSI helps you defend against malware](MicrosoftDocs-win32/desktop-src/AMSI/how-amsi-helps.md)：脚本宿主在执行前把明文内容提交 AMSI 的流程，以及 PowerShell、Office VBA 宏的集成示例。
- [AMSI 接口](MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-interfaces.md) 与 [函数](MicrosoftDocs-win32/desktop-src/AMSI/antimalware-scan-interface-functions.md)：`IAntimalwareProvider`、`AmsiScanBuffer`、`AmsiScanString`、`AmsiInitialize` 等接口。
- [ETW 概览](MicrosoftDocs-win32/desktop-src/ETW/about-event-tracing.md)、[会话](MicrosoftDocs-win32/desktop-src/ETW/event-tracing-sessions.md)、[配置并启动会话](MicrosoftDocs-win32/desktop-src/ETW/configuring-and-starting-an-event-tracing-session.md)、[消费事件](MicrosoftDocs-win32/desktop-src/ETW/consuming-events.md)、[工具](MicrosoftDocs-win32/desktop-src/ETW/event-tracing-tools.md)、[示例](MicrosoftDocs-win32/desktop-src/ETW/event-tracing-samples.md)、[枚举提供程序](MicrosoftDocs-win32/desktop-src/ETW/enumerating-providers.md)：ETW 记录什么、如何开启会话与实时消费，以及 `logman`/`tracelog`/`traceview` 等工具定位。

## 阅读要点

- AMSI 在脚本或宏交给执行引擎前检查明文，示例中的编码脚本也先被解码再提交；这解释了“编码/混淆”本身不等于绕过 AMSI，测试样本要分开记录编码层与扫描调用层。
- ETW 是内核与用户态提供程序写入事件的机制；检测规则能否看到事件，先取决于提供程序、会话和消费端是否配置，再谈规避或检测覆盖。
- 这些文档是防护机制说明；具体绕过测试与检测查询分别见 [免杀与终端规避](../免杀与终端规避/README.md)、[EDR 对抗与终端监控](../EDR对抗与终端监控/README.md)、[内存驻留与进程执行](../内存驻留与进程执行/README.md) 和 [Sigma 规则](../../检测响应/Sigma规则/README.md)。

## 来源与许可

- 上游：<https://github.com/MicrosoftDocs/win32>，固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（2026-11-11 上游提交时间），取得日期 2026-12-20。
- 许可：Creative Commons Attribution 4.0 International（CC BY 4.0），上游 `LICENSE` 原样保存在 [MicrosoftDocs-win32/LICENSE](MicrosoftDocs-win32/LICENSE)；再分发须保留署名与许可链接。
- 范围：`desktop-src/AMSI` 全部 Markdown、`toc.yml` 与 `images` 配图，以及 `desktop-src/ETW` 中上列入门与工具文档；不含整个 `desktop-src` 与构建文件。
- 校验：`MicrosoftDocs-win32/SHA256SUMS.txt` 记录 26 个文件的 SHA-256。
- 状态：原文仅作为文档文本归档，未在 Windows 上调用 AMSI 或开启 ETW 会话实测。

<!-- kb-navigation:start -->

- [MicrosoftDocs-win32/](MicrosoftDocs-win32/README.md)

<!-- kb-navigation:end -->
