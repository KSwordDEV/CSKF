# Windows 令牌与权限模型

本专题围绕 Windows 访问令牌（access token）及其权限判定展开：令牌对象里保存了什么、主令牌与模拟令牌如何区分、访问检查如何使用组 SID／特权／限制 SID／完整性级别、UAC 对管理员令牌的影响、命名管道与客户端模拟的衔接点，以及服务控制管理器（SCM）与服务对象自身的访问权限。材料服务于“凭据获取与身份攻击”方向的机制理解与检测设计。

内容以公开官方文档、两份 Microsoft 示例源码、公开检测规则与 MITRE ATT&CK 页面为依据，全部为静态阅读与源码分析，未在 Windows 上编译、运行、测试或发起任何操作。

## 目录

| 路径 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：令牌对象与数据结构、访问检查顺序、特权语义、UAC 行为差异、四级模拟、受限令牌、MIC、命名管道模拟调用链、SCM/服务对象权限、失败现象与检测盲区 |
| [拆解注释/MyToken.cpp逐函数注释与行号对照.md](拆解注释/MyToken.cpp逐函数注释与行号对照.md) | 逐函数注释 `MyToken.cpp`（624 行）：两阶段缓冲区查询、SID/LUID 名称转换、令牌信息展示、线程令牌与进程令牌回退 |
| [拆解注释/TokenPrivilege.cs状态机与逐段注释.md](拆解注释/TokenPrivilege.cs状态机与逐段注释.md) | 逐段注释 `TokenPrivilege.cs`（833 行）：LUID 缓存、TlsContents 构造与回退模拟、特权开关、回滚状态机、错误映射与 P/Invoke 声明 |
| [拆解注释/Win32原文对照-访问检查与对象权限.md](拆解注释/Win32原文对照-访问检查与对象权限.md) | 对照 Win32 文档关键段落：组属性、受限令牌两次检查、MIC 顺序与继承、模拟级别、命名管道访问掩码、SCM 与服务对象权利表 |
| [检测映射.md](检测映射.md) | Sysmon、Windows 安全日志、ETW/AMSI/网络日志观测点；Sigma/YARA/Suricata 规则方向；覆盖条件、盲区与隔离验证设计；区分来源报告、预期推理与本机实测（无） |
| [上游原文/README.md](上游原文/README.md) | 四个来源的地址、固定提交或页面版本、许可、选取与排除范围 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 35 个上游文件的 SHA-256 清单（相对 `上游原文/`），可用 `sha256sum -c` 复核 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～3 节：令牌内容、主令牌与模拟令牌、访问检查中组属性与特权的不同作用。
2. 读第 4～7 节：UAC 的文档口径与版本差异、四级模拟、受限令牌、MIC、命名管道模拟和 SCM/服务对象权限；这是本专题的重点。
3. 对照 [拆解注释/](拆解注释/)：先看 `MyToken.cpp` 怎样只读查询并显示当前线程／进程令牌，再看 `TokenPrivilege.cs` 怎样在“启用特权—执行回调—回滚”之间维护线程令牌状态；最后用 Win32 原文对照核对权利表与判定顺序。
4. 读 [检测映射.md](检测映射.md)，把每条 API／对象权限对应到可观测事件，并先看“覆盖条件与盲区”再设计规则。
5. 需要核对原文、版本或行号时查 [上游原文/](上游原文/README.md)；许可与未归档来源查 [来源说明](../../../参考资料/来源说明/红队与对抗/令牌与权限模型.md)。

## 证据状态

- **来源报告**：Win32 文档正文、两份示例源码、Sigma 规则、MITRE ATT&CK 页面均为公开上游材料；行号、提交号、页面版本与许可照归档文件记录。
- **预期推理**：主文中关于“某项特权为何危险”“某个字段如何影响检测”“隔离环境中预期看到什么事件”的段落属于机制推理，正文与 [检测映射.md](检测映射.md) 已标注。
- **本机实测：无**。未在 Windows 上编译 `MyToken.cpp` 或 `TokenPrivilege.cs`，未运行任何示例、脚本、载荷、UAC/令牌/命名管道/服务操作，未开启 Sysmon、ETW、审核策略或运行 Sigma/YARA/Suricata 规则。`检测映射.md` 的事件 ID、字段名与验证步骤是隔离环境设计，落地前需在目标系统版本上核对。

归档原文本身存在的版本边界：Win32 文档头多为 `ms.date: 05/31/2018`；UAC 页只描述到 Windows 8 一代的 “Never notify” 行为差异；SCM 远程默认权限表区分 Windows XP/Server 2003 与 Server 2003 SP1 以后；两份 C/C# 示例分别面向较早 Win7 示例集与 Windows 8.1/Server 2012 R2 + Visual Studio 2013。页面未展开的实现细节不作为原文结论引用。

## 来源与许可摘要

| 来源 | 发布者 | 固定版本 | 许可 | 归档范围 |
| --- | --- | --- | --- | --- |
| [MicrosoftDocs/win32](上游原文/win32/LICENSE) | Microsoft（Microsoft Learn 文档源仓库） | 提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0，`LICENSE` 随附 | 17 篇 Markdown：令牌、特权、访问权利、限制令牌、SID 属性、MIC、UAC、模拟、服务安全 |
| [microsoft/Windows-classic-samples](上游原文/Windows-classic-samples/LICENSE) | Microsoft Corporation | 提交 `434f6002bdf9cf9829406c3ff2b33387982d6168` | MIT，`LICENSE` 随附（仓库许可说明另提及部分样本使用 SIL Open Font License） | `MyToken.cpp`、其 `Readme.txt`、`TokenPrivilege.cs`、其示例 `README.md` |
| [SigmaHQ/sigma](上游原文/sigma/LICENSE) | SigmaHQ 项目贡献者 | 提交 `5ba74f214919cf937f1f1c37ea0044940913eca0` | Detection Rule License (DRL) 1.1；规范与标志公有领域 | 6 条 Windows 规则（令牌滥用、impersonate 工具、fodhelper UAC、SeDebugPrivilege 滥用、恶意命名管道、命名管道提权） |
| [MITRE ATT&CK](上游原文/mitre-attack-cti/terms-of-use.html) | The MITRE Corporation | 非 Git 页面：T1134 v3.0、T1134.001 v2.0、T1548.002 v3.0（修改日期见上游 README） | MITRE ATT&CK Terms of Use；版权与许可文字见 [MITRE-LICENSE.txt](上游原文/mitre-attack-cti/MITRE-LICENSE.txt) | 技术页 HTML 3 篇、使用条款 1 篇 |

Windows Internals 书籍不在库内复制，仅在来源说明中保留公开资源入口作为延伸阅读。取得日期统一记为 **2026-12-20**。

## 相邻目录

- 上级：[凭据获取与身份攻击](../README.md)、[红队与对抗](../../README.md)
- 同级：[LSASS 保护与凭据读取](../LSASS保护与凭据读取/)、[Kerberos 攻击族](../Kerberos攻击族/)、[DPAPI 与浏览器凭据](../DPAPI与浏览器凭据/README.md)、[Kerberoasting 与哈希传递](../Kerberoasting与哈希传递-T1558.003-T1550.002.md)
- 相关系列：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)
- 检测规则与日志：[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
