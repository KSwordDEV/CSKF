# 投递格式与恶意附件（E2）

## 范围

本专题整理初始访问阶段常见的恶意容器与投递格式：HTML/SVG smuggling、LNK 与 HTA、ISO/IMG 等镜像、OneNote 嵌入文件、MSDT 与诊断工具/URL 协议滥用、ClickFix 诱饵，以及邮件网关分层检测。材料来自固定提交的上游文档、STIX 派生对象与库内互证；全部为静态阅读与归档，未运行样本、未挂载镜像、未触发漏洞或真实攻击链。

## 正文与注释

- [机制与源码拆解](机制与源码拆解.md)：投递链与对象边界、各格式机理、前提/失败现象/版本差异、检测盲区与相邻材料互证。
- [检测映射](检测映射.md)：ETW、Sysmon、Windows 审计/AMSI、Linux/macOS 与网络观测点；Sigma/YARA/Suricata/邮件网关规则方向；覆盖条件、隔离验证设计与本机实测状态。
- 拆解注释：
  - [01 ShellLink 接口字段与解析流程](拆解注释/01-ShellLink接口字段与解析流程注释.md)
  - [02 msdt 命令行选项与诊断包机制](拆解注释/02-msdt命令行选项注释.md)
  - [03 ATT&CK 投递与诱饵相关技术对象](拆解注释/03-ATTACK投递相关技术对象注释.md)

## 上游与来源

- [上游原文 README](上游原文/README.md)：四组固定来源、选取文件、许可、排除范围与校验说明。
- [来源说明](../../../../参考资料/来源说明/红队与对抗/投递格式与恶意附件.md)：已归档来源、仅登记 URL 的在线资料、证据状态与已知缺口。
- 归档清单：`上游原文/SHA256SUMS.txt` 覆盖 34 个文件、319,464 字节；在 `上游原文/` 下执行 `sha256sum -c SHA256SUMS.txt` 应全部 OK。

## 证据状态

- 静态阅读：Microsoft Win32/Shell Link、IShellLinkW、msdt 命令行文档，MITRE ATT&CK STIX 派生对象与许可。
- 来源报告：ATT&CK 技术描述、NVD/MSRC 公告、公开研究与 Sigma 规则方向；在线页未复制全文，只在来源说明登记 URL 或文档标识。
- 隔离实测：无。检测映射中的验证矩阵是隔离环境设计，不是已执行结果；`[预期推理]` 与 `[来源报告]` 标注不能替代本机实测。

## 已知缺口

- 未复制超过 5 MB 的 ATT&CK 全量 `enterprise-attack.json`，只保存按技术 ID 派生的 22 个对象与抽取说明。
- Microsoft Learn 在线页、NVD、MSRC、Sigma 规则与公开研究未取得明确再分发许可，仅登记稳定链接、文档 ID 或根地址。
- Atomic Red Team 的 T1204/T1566 原子测试未复制到本目录；库内测试片段以[初始访问与多阶段利用专题 README](../README.md) 的注释为准。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
