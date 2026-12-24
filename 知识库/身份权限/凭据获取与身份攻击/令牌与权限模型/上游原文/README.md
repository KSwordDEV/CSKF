# 上游原文归档说明

本目录保存“Windows 令牌与权限模型”专题引用的公开上游原文，与中文拆解和检测分析分开存放。取得日期均为 **2026-12-20**。所有文件均按上游原样保留（未改写、未本地化注释）；中文注释与推论写在 [../拆解注释/](../拆解注释/) 与 [../机制与源码拆解.md](../机制与源码拆解.md)。

## 1. MicrosoftDocs/win32

- 地址：<https://github.com/MicrosoftDocs/win32>
- 固定提交：`bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`
- 许可：Creative Commons Attribution 4.0 International（CC BY 4.0），[win32/LICENSE](win32/LICENSE) 为许可全文。使用或再分发这些文档正文时应保留署名与许可说明。
- 归档目录：[win32/](win32/)
- 选取范围（17 篇 Markdown）：
  - `desktop-src/SecAuthZ/` 14 篇：`access-tokens.md`、`privileges.md`、`privilege-constants.md`、`access-rights-for-access-token-objects.md`、`restricted-tokens.md`、`sid-attributes-in-an-access-token.md`、`impersonation-levels.md`、`impersonation-tokens.md`、`mandatory-integrity-control.md`、`user-account-control.md`、`client-impersonation.md`、`processes-in-the-client-security-context.md`、`client-logon-sessions.md`、`the-client-security-context.md`；
  - `desktop-src/ipc/` 2 篇：`impersonating-a-named-pipe-client.md`、`named-pipe-security-and-access-rights.md`；
  - `desktop-src/Services/` 1 篇：`service-security-and-access-rights.md`。
- 排除范围：仓库其余文档、目录索引、图片、`.git`、示例代码与构建元数据；保留上游相对路径以便复核引用。文档头部 `ms.date` 多为 `05/31/2018`，内容是 Microsoft Learn 对应源文件的历史快照，不等同于当前在线页面的最新版本。

## 2. microsoft/Windows-classic-samples

- 地址：<https://github.com/microsoft/Windows-classic-samples>
- 固定提交：`434f6002bdf9cf9829406c3ff2b33387982d6168`
- 许可：MIT，[Windows-classic-samples/LICENSE](Windows-classic-samples/LICENSE) 为许可全文，版权行为 `Copyright (c) Microsoft Corporation`；该文件另说明仓库部分样本使用 SIL Open Font License。本专题选取的是 C/C++ 与 C# 源码及说明，未选取字体文件。
- 归档目录：[Windows-classic-samples/](Windows-classic-samples/)
- 选取范围（4 个样本文件 + `LICENSE`）：
  - `Samples/Win7Samples/security/authorization/mytoken/MyToken.cpp`（624 行）与同目录 `Readme.txt`；
  - `Samples/Security/EffectiveAccessRights/README.md` 与该示例的 `cs/Utility/TokenPrivilege.cs`（833 行）。
- 排除范围：`.sln`/`.vcxproj`/`.csproj` 等工程文件、`EffectiveAccessRights` 的其余源代码与资源、测试数据、二进制和 `.git`。`MyToken.cpp` 头部注明需 `advapi32.lib` 与 `user32.lib`；`TokenPrivilege.cs` 是 EffectiveAccessRights 示例的工具类，源码注释说明其改编自 MSDN Magazine 样本（`cc163823`）。两者均未在本次任务中编译或运行。

## 3. SigmaHQ/sigma

- 地址：<https://github.com/SigmaHQ/sigma>
- 固定提交：`5ba74f214919cf937f1f1c37ea0044940913eca0`
- 许可：[sigma/LICENSE](sigma/LICENSE) 说明 Sigma 规范与标志为公有领域，规则采用 Detection Rule License (DRL) 1.1（<https://github.com/SigmaHQ/Detection-Rule-License>）。规则原文未修改，YAML 头部 `author`、`id`、`status` 等字段保留。
- 归档目录：[sigma/](sigma/)
- 选取 6 条 Windows 规则：
  - `rules/windows/builtin/security/account_management/win_security_access_token_abuse.yml`（4624 + LogonType 9 + Advapi/Negotiate + `ImpersonationLevel: %%1833`）；
  - `rules/windows/process_creation/proc_creation_win_hktl_impersonate.yml`（impersonate.exe 与哈希）；
  - `rules/windows/process_creation/proc_creation_win_uac_bypass_fodhelper.yml`（父进程 fodhelper.exe）；
  - `rules/windows/process_creation/proc_creation_win_susp_abusing_debug_privilege.yml`（系统父进程 + 提权相关子进程）；
  - `rules/windows/pipe_created/pipe_created_susp_malicious_namedpipes.yml`（已知恶意命名管道名，依赖 Sysmon 17/18）；
  - `rules/windows/process_creation/proc_creation_win_susp_priv_escalation_via_named_pipe.yml`（cmd/PowerShell 中以 `echo`、`>` 写 `\\.\pipe\` 的命令行模式）。
- 排除范围：其余规则、测试样本、转换器、流水线配置、对象映射与 `.git`。部分规则 `status: test`、`falsepositives` 与描述存在上游原有表述或笔误，归档不改写，详见中文拆解与来源说明。

## 4. MITRE ATT&CK（在线技术页）

- 地址：
  - T1134 Access Token Manipulation：<https://attack.mitre.org/techniques/T1134/> → [mitre-attack-cti/T1134.html](mitre-attack-cti/T1134.html)，页面版本 `3.0`，创建 2017-12-14，最后修改 2026-11-03；
  - T1134.001 Token Impersonation/Theft：<https://attack.mitre.org/techniques/T1134/001/> → [mitre-attack-cti/T1134-001.html](mitre-attack-cti/T1134-001.html)，版本 `2.0`，创建 2020-02-18，最后修改 2026-05-12；
  - T1548.002 Bypass User Account Control：<https://attack.mitre.org/techniques/T1548/002/> → [mitre-attack-cti/T1548-002.html](mitre-attack-cti/T1548-002.html)，版本 `3.0`，创建 2020-01-30，最后修改 2026-11-04。
- 固定版本说明：技术页来自 attack.mitre.org 在线页面，不是 Git 仓库导出，因此没有仓库提交号；以上“页面版本 + 最后修改日期”即归档时的版本锚点。
- 使用条款：<https://attack.mitre.org/resources/terms-of-use/> 保存为 [terms-of-use.html](mitre-attack-cti/terms-of-use.html)。许可与署名要求（用于研究、开发与商业用途的非独占、免版税许可；复制作品时须保留指定版权声明与许可文本）转写为 [MITRE-LICENSE.txt](mitre-attack-cti/MITRE-LICENSE.txt)。页面底部商标声明“© 2015 - 2026, The MITRE Corporation. MITRE ATT&CK and ATT&CK are registered trademarks...”在归档页面中保留。
- 排除范围：ATT&CK STIX/STIX 2 数据仓库（其固定提交 `a8db2f52eb933c9c99060c123e088b3326d3a607` 未附 `LICENSE`，未复制任何数据文件）、其他技术页、软件/组织/检测数据文件。

## 5. 未归档的延伸资料

- Windows Internals（Microsoft Press / Microsoft Learn 公开资源页 <https://learn.microsoft.com/en-us/sysinternals/resources/windows-internals>）：书籍正文不复制、不归档；仅作为理解内核对象、令牌与安全描述符实现的延伸阅读入口，书中的实现细节不冒充本目录原文。
- MITRE ATT&CK STIX 数据仓库：因无明确许可，仅登记地址与提交号，不保存正文。

## 6. 校验与体量

- 上游文件共 **35 个**（含随附的 3 份仓库 LICENSE、`terms-of-use.html` 原文与 `MITRE-LICENSE.txt` 的转写说明文件），合计 **539,131 字节**；单文件最大 `mitre-attack-cti/T1548-002.html`（155,068 字节），均小于 5 MB；未保存二进制、构建产物、`.git` 或真实凭据/个人数据。
- [SHA256SUMS.txt](SHA256SUMS.txt) 列出 35 个上游文件相对本目录的路径与 SHA-256，不包含本 `README.md` 与清单自身。
- 校验方式：在本目录执行 `sha256sum -c SHA256SUMS.txt`，35 行均应输出 `OK`。本次交付前已执行，结果为 35/35 `OK`。

## 7. 使用限制

- 本目录内容用于静态阅读、机制对照与检测研究；未编译或运行任何示例，未执行任何令牌、UAC、命名管道或服务操作。
- 各来源许可不同，再分发时分别遵守 CC BY 4.0 署名、MIT 版权与许可声明、DRL 1.1 以及 MITRE ATT&CK 使用条款。

<!-- kb-navigation:start -->

- [Windows-classic-samples/](Windows-classic-samples/)
- [mitre-attack-cti/](mitre-attack-cti/)
- [sigma/](sigma/)
- [win32/](win32/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
