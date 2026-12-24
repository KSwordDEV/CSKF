# ADCS 与 PKI 攻击

本专题从证书模板的 LDAP 字段、CA 注册表配置、证书注册协议和权限描述符出发，解释 ESC1–ESC8 的成立条件与相互依赖，逐段拆解 Certipy、GhostPack Certify 与 PSPKIAudit 的检测实现，并把每个判断映射到可采集的 LDAP、Windows 审计、IIS/HTTP 与 PKI 事件。内容只做公开文档阅读、源码静态分析与校验和核对，没有编译或运行 Certipy、Certify、PSPKIAudit，没有在 CA 上提交请求、修改模板、中继认证或实测事件。

## 目录

| 路径 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：AD CS 对象模型、模板字段与 CA 配置、注册决策链、ESC1–ESC8 原理、版本差异、检测盲区、审计与修复 |
| [拆解注释/Certipy-find漏洞判定逐段注释.md](拆解注释/Certipy-find漏洞判定逐段注释.md) | `find.py` 模板能力归一化、注册权、ESC1–ESC4、CA 注册权与 ESC6/7/8、EPA 探测的源码行号对照 |
| [拆解注释/Certipy-请求中继与通道绑定注释.md](拆解注释/Certipy-请求中继与通道绑定注释.md) | `req.py` 的 HTTP/RPC/DCOM 统一请求模型、`relay.py` 的 HTTP 模板枚举与 CSR 流程、`channel_binding.py` 的 RFC 5929 绑定数据构造 |
| [拆解注释/Certify与PSPKIAudit-双实现对照.md](拆解注释/Certify与PSPKIAudit-双实现对照.md) | Certify 的模板/CA 判定与 Web Enrollment 表单解析；PSPKIAudit 的审计条件及 `Get-CertRequest` 取证接口；三者差异与误报条件 |
| [检测映射.md](检测映射.md) | LDAP、Windows 安全审计、CA 事件、Sysmon、HTTP/IIS 与流量侧观测点，Sigma/YARA/Suricata 规则方向、盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 四个归档来源的仓库、固定提交、许可、选取范围与校验方法 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 31 个上游文件的 SHA-256 清单，已用 `sha256sum -c` 核对 |
| [来源说明：ADCS与PKI攻击](../../../参考资料/来源说明/红队与对抗/ADCS与PKI攻击.md) | 发布者、URL、提交、取得日期、许可依据、纳入/排除与未归档研究文章 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1–3 节，分清“模板自身的属性”“模板在 CA 上发布”“CA 的全局策略”“执行注册的主体权限”这四个层次。ESC1 不是单个字段，而是四层同时满足的结果。
2. 读第 4–5 节，用统一判定链解释 ESC1–ESC8：谁能注册、模板要求什么、CA 是否放行、请求以什么协议到达、最终证书能证明谁。注意 ESC2/ESC3 与 ESC7 是前置或链式条件，不是独立的“任意用户提权”开关。
3. 对照 [Certipy-find漏洞判定逐段注释.md](拆解注释/Certipy-find漏洞判定逐段注释.md) 与 [Certify与PSPKIAudit-双实现对照.md](拆解注释/Certify与PSPKIAudit-双实现对照.md)，看同一漏洞在不同工具中的字段来源、默认值与判定粗细。
4. 需要理解请求侧时读 [Certipy-请求中继与通道绑定注释.md](拆解注释/Certipy-请求中继与通道绑定注释.md)，关注证书请求如何从 Web Enrollment 或 MS-ICPR 到达 CA，以及 EPA 检查只回答了什么。
5. 最后读 [检测映射.md](检测映射.md) 与审计修复清单，先建立只读审计，再在隔离森林中逐项验证。

## 证据状态

- **来源报告**：微软 Learn 的 AD CS 文档、Certipy/Certify/PSPKIAudit 的 README 与源码。所有归档文件来源和固定提交见 [上游原文/README.md](上游原文/README.md)。
- **预期推理**：`机制与源码拆解.md` 的成立条件、`检测映射.md` 的规则方向与隔离验证设计。这些来自代码路径和文档语义，不是事件样本验证。
- **本机实测**：无。未安装 Certipy、Certify 或 PSPKIAudit，未生成证书或提交请求，未采集 Windows 事件、Sysmon、ETW、IIS 日志或网络流量；文中没有实测截图、事件计数或复现成功记录。
- 取得日期统一记作 **2026-12-20**。四个归档来源都带有明确 LICENSE/License.md；许可不明的研究文章只登记 URL，不复制正文。

## 来源与许可摘要

| 来源 | 提交 | 许可 | 归档内容 |
| --- | --- | --- | --- |
| ly4k/Certipy | `3ae34426c58d266a1979ff9607514c3d7fe1aa21` | MIT | LICENSE、README、`find.py`、`ca.py`、`relay.py`、`req.py`、`channel_binding.py`、`constants.py` |
| MicrosoftDocs/windowsserverdocs | `2bba87e96cb3fca7eecb177c4a75686160c4742d` | CC BY 4.0 | LICENSE 与 7 篇 `identity/ad-cs` 文档 |
| GhostPack/Certify | `ce9a4d27d2f18d391c141ebdc8cb82fa5f6b88e3` | BSD-3-Clause | LICENSE、README、模板与 CA 检测、Web Enrollment 与请求枚举源码 |
| GhostPack/PSPKIAudit | `ab1c606daf46df2e4bf413ce55d32733ad872c66` | MS-PL | License.md、README、`Invoke-PKIAudit.ps1`、`Get-CertRequest.ps1` |

库内另有 [开源红队工具手册/Certipy](../../../参考资料/引用原文/开源红队工具手册/Certipy/README.md)，与本专题归档的 Certipy 使用同一固定提交；本专题补充的是面向漏洞判定与注册协议的选段拆解，没有改写上游代码。

## 相邻目录

- 上级：[凭据获取与身份攻击](../README.md)
- 工具复用：[开源红队工具手册/Certipy](../../../参考资料/引用原文/开源红队工具手册/Certipy/README.md)
- 检测侧：[Windows 审计证据](../../../检测响应/Windows审计证据/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)
- 同批交接记录：`work/红队深水区-批次1/ADCS与PKI攻击/handoff.md`（仅在工作区，不在知识库正文内）。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
