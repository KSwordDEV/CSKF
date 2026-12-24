# LSASS 保护与凭据读取

LSASS 把登录会话的凭据留在进程内存里，Windows 用 LSA 保护（RunAsPPL）、PPL 签名模型和 Credential Guard/VBS 三层机制拦住对它动手的人；本专题对照 Microsoft 官方文档与 mimikatz `sekurlsa`、`lsadump` 源码，拆解这些凭据在内存里长什么样、保护是怎么落地的、读取路径为什么成立或失败，以及各层保护在检测上留下什么痕迹。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主题长文：LSASS 里的凭据存储形态（`LogonSessionList`、MSV1_0、各 SSP、LSA 内存加密、LSA 机密）、读取路径与所需权限、微软的保护机制（RunAsPPL、PPL 模型、Credential Guard 与 VBS）、公开研究机理、版本与平台差异、失败条件与常见误解、检测要点 |
| [拆解注释/README.md](拆解注释/README.md) | 4 篇源码逐段注释的索引，列出每篇对应的上游文件与行范围 |
| [拆解注释/msv1_0-主凭据结构与版本偏移.md](拆解注释/msv1_0-主凭据结构与版本偏移.md) | `kuhl_m_sekurlsa_msv1_0.c/.h`：MSV1_0 主凭据结构五个版本、偏移 helper、PTH 回调 |
| [拆解注释/nt6-LSA内存加密与密钥获取.md](拆解注释/nt6-LSA内存加密与密钥获取.md) | `kuhl_m_sekurlsa_nt6.c/.h`：`LsaInitializeProtectedMemory` 特征码、3DES/AES 选择、BCrypt 密钥句柄解析 |
| [拆解注释/utils-LogonSessionList特征定位.md](拆解注释/utils-LogonSessionList特征定位.md) | `kuhl_m_sekurlsa_utils.c`：`LogonSessionList` 特征码与偏移、RIP 位移换算、LUID 链表与 AVL 查找 |
| [拆解注释/wdigest-包回调与明文口令去向.md](拆解注释/wdigest-包回调与明文口令去向.md) | `kuhl_m_sekurlsa_wdigest.c/.h`：包回调最小骨架与 `UseLogonCredential` 开关 |
| [检测映射.md](检测映射.md) | 观测点（Sysmon、安全日志、CodeIntegrity、ETW 等）、判据、Sigma/YARA/Suricata 方向、盲区与验证方法 |
| [上游原文/README.md](上游原文/README.md) | 三组上游文件的选取范围、固定提交、许可与取得日期 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 上游原文逐文件 SHA-256 |

## 阅读顺序

1. [机制与源码拆解.md](机制与源码拆解.md) 第 1–4 节：建立 LSASS 凭据存储、读取权限与三层保护的整体图景。
2. [拆解注释/utils-LogonSessionList特征定位.md](拆解注释/utils-LogonSessionList特征定位.md) → [拆解注释/nt6-LSA内存加密与密钥获取.md](拆解注释/nt6-LSA内存加密与密钥获取.md)：先定位会话链表，再看 LSA 内存如何解密。
3. [拆解注释/msv1_0-主凭据结构与版本偏移.md](拆解注释/msv1_0-主凭据结构与版本偏移.md)、[拆解注释/wdigest-包回调与明文口令去向.md](拆解注释/wdigest-包回调与明文口令去向.md)：各 SSP 包如何按 LUID 取出凭据。
4. [机制与源码拆解.md](机制与源码拆解.md) 第 5–9 节：版本差异、失败条件、检测要点。
5. [检测映射.md](检测映射.md)：把机制映射到日志与规则。
6. 需要核对原文时看 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

相邻的实操手法注释见 [LSASS内存转储-T1003.001.md](../LSASS内存转储-T1003.001.md)，LSA 机密的读取见 [SAM与LSA机密-T1003.002-004.md](../SAM与LSA机密-T1003.002-004.md)。

## 证据状态

- **静态阅读与哈希核对完成**：上游三组文件均已按固定提交归档，逐文件 SHA-256 已复验；中文叙述与前文均对照上游代码和文档。
- **未执行**：没有编译或运行 mimikatz，没有在 Windows 上开启 LSA 保护、PPL 或 Credential Guard 做实测，没有生成任何内存转储、没有读取任何凭据。
- **版本标注**：mimikatz 代码中的 build 号、结构偏移按各函数内的 `BuildNumber` 分支如实转述，未在实机验证。
- **登记未归档**：Credential Guard 的 Microsoft Learn 三页（概览、工作原理、配置）编辑链接指向的仓库不可公开固定提交，只登记链接，见 [上游原文/README.md](上游原文/README.md) 第 69–75 行。

## 来源与许可

| 来源 | 固定提交 | 许可 | 归档范围 |
| --- | --- | --- | --- |
| [gentilkiwi/mimikatz](https://github.com/gentilkiwi/mimikatz) | `7663c7cad24c964beb4e6601b7559388ac65edd4`（2026-12-12） | CC BY 4.0（上游 README「Licence」段；无 `LICENSE` 文件，见 [开源红队工具手册/mimikatz/README.md](../../../参考资料/引用原文/开源红队工具手册/mimikatz/README.md) 第 126–127 行） | `sekurlsa` 与 `lsadump` 相关 20 个源文件，见 [上游原文/README.md](上游原文/README.md) |
| [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（2026-11-11） | CC BY 4.0，LICENSE 见 [终端检测机制官方文档/MicrosoftDocs-win32/LICENSE](../../../检测响应/终端检测机制官方文档/MicrosoftDocs-win32/LICENSE) | LSA 认证模型、隔离用户模式（IUM/LSAISO）、minidump 等 24 个文件 |
| [MicrosoftDocs/windowsserverdocs](https://github.com/MicrosoftDocs/windowsserverdocs) | `2bba87e96cb3fca7eecb177c4a75686160c4742d`（2026-12-18） | CC BY 4.0（文档）；MIT（`LICENSE-CODE`，代码样例） | LSA 保护（RunAsPPL）、Protected Users、Credential Guard 与计算机账户等 6 个文件 |

取得日期 2026-12-20（来源登记日期 2026-12-21，见 [来源说明](../../../参考资料/来源说明/红队与对抗/LSASS保护与凭据读取.md)）。逐文件校验见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，详细说明见 [上游原文/README.md](上游原文/README.md)。

## 相邻目录

- 父目录：[凭据获取与身份攻击](../README.md)
- 手法注释：[LSASS内存转储-T1003.001.md](../LSASS内存转储-T1003.001.md)、[SAM与LSA机密-T1003.002-004.md](../SAM与LSA机密-T1003.002-004.md)
- 机制对照：[终端检测机制深挖/用户态钩子与解除](../../../检测响应/终端检测机制深挖/用户态钩子与解除/README.md)、[终端检测机制深挖/直接与间接系统调用](../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)
- 检测：[检测响应](../../../检测响应/README.md)、[Sigma 规则](../../../检测响应/Sigma规则/README.md)、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md)
- 上游原文的另一份归档：[开源红队工具手册/mimikatz](../../../参考资料/引用原文/开源红队工具手册/mimikatz/README.md)、[终端检测机制官方文档](../../../检测响应/终端检测机制官方文档/README.md)
- 来源登记：[来源说明/红队与对抗/LSASS保护与凭据读取.md](../../../参考资料/来源说明/红队与对抗/LSASS保护与凭据读取.md)

## 使用边界

本专题只做静态学习与检测映射：不提供绕过 LSA 保护或 Credential Guard 的步骤，也不含可直接在目标主机上执行的凭据提取命令；代码引用仅用于理解结构与识别特征。检测与验证应在隔离实验环境中进行。

## 出处

本页为库内自写，许可同仓库约定。上游出处与版本见上表与 [上游原文/README.md](上游原文/README.md)；库内来源登记见 [来源说明/红队与对抗/LSASS保护与凭据读取.md](../../../参考资料/来源说明/红队与对抗/LSASS保护与凭据读取.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
