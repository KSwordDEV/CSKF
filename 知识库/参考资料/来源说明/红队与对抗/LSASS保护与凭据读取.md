# 来源说明：LSASS 保护与凭据读取

对应专题：[知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取](../../../../知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取/README.md)。取得日期：2026-12-21（上游文件下载并计算哈希为 2026-12-20，本登记晚一天完成）。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/gentilkiwi/mimikatz> | Benjamin Delpy（gentilkiwi） | `7663c7cad24c964beb4e6601b7559388ac65edd4`（2026-12-12T16:50:40+01:00） | CC BY 4.0（上游 README「Licence」段；上游无 `LICENSE` 文件，许可原文见 [开源红队工具手册/mimikatz/README.md](../../../../知识库/红队与对抗/开源红队工具手册/mimikatz/README.md) 第 126–127 行） | [上游原文/mimikatz](../../../../知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取/上游原文/README.md) | `sekurlsa` 的 `utils.c`、`sk.c`、`crypto/nt5.c`、`crypto/nt6.c/.h`、`packages/` 下 msv1_0、wdigest、dpapi、tspkg、ssp、livessp、cloudap、credman、kerberos，以及 `kuhl_m_lsadump.c`、`kull_m_memory.c`、`kull_m_process.c`、`kull_m_minidump.c`，共 20 个文件 |
| <https://github.com/MicrosoftDocs/win32> | Microsoft | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`（2026-11-11T13:59:14-08:00） | CC BY 4.0（许可原文见 [终端检测机制官方文档/MicrosoftDocs-win32/LICENSE](../../../../知识库/红队与对抗/终端检测机制官方文档/MicrosoftDocs-win32/LICENSE)，库内同源不重复复制） | [上游原文/MicrosoftDocs-win32](../../../../知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取/上游原文/README.md) | LSA 认证模型与登录会话、LSA 模式初始化、交互式/非交互式认证、认证包、CredSSP、隔离用户模式（IUM/LSAISO）、进程访问权限、minidump 等 24 个文件（含配图） |
| <https://github.com/MicrosoftDocs/windowsserverdocs> | Microsoft | `2bba87e96cb3fca7eecb177c4a75686160c4742d`（2026-12-18T18:33:52+00:00） | CC BY 4.0（文档）；MIT（`LICENSE-CODE`，代码样例）；两文件均已归档 | [上游原文/MicrosoftDocs-windowsserverdocs](../../../../知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取/上游原文/README.md) | `LICENSE`、`LICENSE-CODE`、LSA 保护（RunAsPPL）、凭据保护与管理、Protected Users 组、Credential Guard 与计算机账户，共 6 个文件 |

选取范围、文件用途与未归档清单见专题内 [上游原文/README.md](../../../../知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取/上游原文/README.md)。

## 二、仅登记来源或库内引用

| 来源 | 说明 |
| --- | --- |
| Microsoft Learn：Credential Guard 概览 / 工作原理 / 配置（<https://learn.microsoft.com/en-us/windows/security/identity-protection/credential-guard/> 等三页） | 2026-12-20 访问时其「编辑」链接指向的 `MicrosoftDocs/windows-docs-pr` 不公开、`MicrosoftDocs/windows-itpro-docs` 返回 404，无法固定提交并原样归档；只登记链接，相关事实由已归档的 win32 与 windowsserverdocs 文档支撑 |
| 库内同源已归档：mimikatz `README.md`、`kiwi_passwords.yar`、`kuhl_m_privilege.c/.h`、`sekurlsa/kuhl_m_sekurlsa.c/.h` | 已在 [开源红队工具手册/mimikatz](../../../../知识库/红队与对抗/开源红队工具手册/mimikatz/README.md) 归档，本专题用相对链接引用，不重复复制 |
| 库内同源已归档：`MicrosoftDocs-win32/LICENSE` | 已在 [终端检测机制官方文档/MicrosoftDocs-win32/LICENSE](../../../../知识库/红队与对抗/终端检测机制官方文档/MicrosoftDocs-win32/LICENSE) 归档，本专题用相对链接引用 |
| 库内检测规则与采集配置 | Sysmon 配置 `include_lsass_access.xml`、`exclude_lsass_noise.xml` 与 Sigma 规则 `win_security_lsass_access_non_system_account.yml`、`win_security_susp_lsass_dump.yml` 已在检测目录归档，专题内 [检测映射.md](../../../../知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取/检测映射.md) 以相对链接引用，未复制 |

## 三、取得方式与校验

- 三组上游均以固定提交下载到 `work/redteam/d1-lsass/tmp/` 后按上游相对路径复制进专题 `上游原文/`，未翻译、未改写。
- 逐文件 SHA-256 记录在专题 [上游原文/SHA256SUMS.txt](../../../../知识库/红队与对抗/凭据获取与身份攻击/LSASS保护与凭据读取/上游原文/SHA256SUMS.txt)，共 51 条（50 个上游文件加本目录自写的 `README.md`，`SHA256SUMS.txt` 本身不入清单）；用 Python `hashlib` 逐条复验 51 条全部一致。
- 链接与文件存在性用脚本检查，专题内相对链接 0 失效。

## 四、未执行声明

只做静态阅读、哈希核对与文本比对；未编译或运行 mimikatz，未在 Windows 上开启 LSA 保护、PPL 或 Credential Guard 做实测，未生成内存转储，未读取任何凭据，未执行任何攻击命令。

## 五、已知缺口

- Credential Guard 三页未归档（原因见第二节），机制长文中相关事实依赖已归档的 win32 与 windowsserverdocs 文档。
- mimikatz 的 `kuhl_m_sekurlsa.h`、`kuhl_m_patch.c`、`kull_m_crypto_system.h`、`kull_m_memory.h` 未归档，拆解注释中对这些文件只做功能层面的说明，不展开具体实现。
- 版本差异（各 build 的结构偏移与特征码）按源码中的 `BuildNumber` 分支转述，未在实机按 build 验证。
- 检测映射中的观测点来自文档与规则库，未在带 EDR/ETW 的环境实测字段是否齐全。
