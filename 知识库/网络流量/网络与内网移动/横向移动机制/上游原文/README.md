# 横向移动机制：上游原文归档清单

本目录保存本专题引用的上游源码与微软官方文档的固定提交副本，**内容未改写**，各仓库原有 `LICENSE` 逐字保留。取得日期：2026-12-20。所有文件均为静态阅读材料，**未在本库环境编译或运行**。库内其他目录已有同一提交的相关文件时不重复复制（见“未复制的相关仓库”与“排除范围”），正文以相对链接引用。

## 来源

| 子目录 | 上游 | 固定提交 | 许可 | 选取文件 |
| --- | --- | --- | --- | --- |
| `impacket/` | <https://github.com/fortra/impacket>（Fortra） | `0b1d15555abfcc71c9990b84e7a50d5008488107` | Apache 2.0 改写版（`impacket/LICENSE`，8,376 字节，含 Fortra 追加条款） | `LICENSE`；`examples/dcomexec.py`、`examples/wmiquery.py`、`examples/services.py`；`impacket/dcerpc/v5/scmr.py`、`atsvc.py`、`tsch.py`、`dcomrt.py`、`epm.py`、`dcom/wmi.py`、`dcom/oaut.py`；`impacket/examples/ntlmrelayx/attacks/winrmattack.py`、`impacket/examples/ntlmrelayx/clients/winrmrelayclient.py`；`impacket/smbconnection.py` |
| `win32/` | <https://github.com/MicrosoftDocs/win32>（MicrosoftDocs） | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档正文 CC BY 4.0（`win32/LICENSE`），代码样本 MIT（`win32/LICENSE-CODE`） | `LICENSE`、`LICENSE-CODE`；`desktop-src/WinRM/` 9 篇（about-windows-remote-management、windows-remote-management-architecture、ws-management-protocol、authentication-for-remote-connections、events、remote-shell-infrastructure-improvements、quotas、installation-and-configuration-for-windows-remote-management、winrm-best-practices）；`desktop-src/WmiSdk/` 8 篇（logging-wmi-activity、tracing-wmi-activity、wmi-tasks--event-logs、wmi-log-files、troubleshooting-a-remote-wmi-connection、creating-processes-remotely、securing-a-remote-wmi-connection、wmi-service-event-troubleshooting-classes）；`desktop-src/com/` 6 篇（enabledcom、launchpermission、defaultlaunchpermission、activation-security、registry-values-for-machine-wide-security、security-in-com）；`desktop-src/Services/` 7 篇（installing-a-service、configuring-a-service-using-sc、controlling-a-service-using-sc、service-security-and-access-rights、service-startup、scm-handles、service-control-manager）；`desktop-src/TaskSchd/` 7 篇（about-the-task-scheduler、schtasks、registrationinfo-xmltext、taskfolder-registertask、security-contexts-for-running-tasks、task-security-hardening、starting-an-executable-when-a-task-is-registered） |
| `sysinternals/` | <https://github.com/MicrosoftDocs/sysinternals>（MicrosoftDocs） | `94dbc69d328beed450333f59312f2be6739fe1c9` | 文档正文 CC BY 4.0（`sysinternals/LICENSE`），代码样本 MIT（`sysinternals/LICENSE-CODE`），`ThirdPartyNotices` | `LICENSE`、`LICENSE-CODE`、`ThirdPartyNotices`；`sysinternals/downloads/psexec.md`（PsExec v2.44，页面标注 Published: November 5, 2026）、`psservice.md`、`psloggedon.md` |

子目录内保留了上游仓库的相对路径，便于对照上游 URL 与行号：`impacket/` 下按仓库根目录展开；`win32/` 下为 `desktop-src/...`；`sysinternals/` 下为 `sysinternals/downloads/...`。

## 许可说明

- **impacket**（Apache 2.0 改写版）：允许再分发与修改，需保留 `LICENSE` 与版权声明。本库未修改任何文件，只做引用与逐段注释；引用片段以中文注释转述其机理，不构成再授权。
- **MicrosoftDocs/win32、MicrosoftDocs/sysinternals**：仓库为文档与少量示例代码的双许可结构——`LICENSE` 为 CC BY 4.0（Creative Commons Attribution 4.0 International，要求署名并附许可链接、标明是否修改），`LICENSE-CODE` 为 MIT（仅适用于仓库中的代码样本）。本库原样保留两份许可文本，引用的 md 页面均为文档正文（CC BY 4.0），未改动原文，只在专题正文中以行号引用。
- 三份仓库均无 GPL 类“传染性”许可；`win32/LICENSE` 与 `sysinternals/LICENSE` 为同一份 CC BY 4.0 全文（18,650 字节）。

## 未复制的相关仓库

| 仓库 | 固定提交 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| fortra/impacket（`examples/psexec.py`、`smbexec.py`、`wmiexec.py`、`atexec.py`） | `0b1d15555abfcc71c9990b84e7a50d5008488107` | 库内 [开源红队工具手册/impacket/examples/](../../../../参考资料/引用原文/开源红队工具手册/impacket/examples/) 已归档同一提交且逐文件 SHA-256 与克隆副本完全一致（29,899 / 16,620 / 19,624 / 14,141 字节） | 不重复复制；正文以相对链接引用该目录，如 [psexec.py](../../../../参考资料/引用原文/开源红队工具手册/impacket/examples/psexec.py)、[smbexec.py](../../../../参考资料/引用原文/开源红队工具手册/impacket/examples/smbexec.py)、[wmiexec.py](../../../../参考资料/引用原文/开源红队工具手册/impacket/examples/wmiexec.py)、[atexec.py](../../../../参考资料/引用原文/开源红队工具手册/impacket/examples/atexec.py) |
| redcanaryco/atomic-red-team | `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` | 库内多处已归档同一提交：T1021.001–T1021.006、T1570 在 [初始访问与多阶段利用/上游原文/atomic-red-team/atomics/](../../../../安全开发/公开漏洞分析/初始访问与多阶段利用/上游原文/atomic-red-team/atomics/)；T1550.002 在 [凭据获取与身份攻击/AtomicRedTeam/atomics/T1550.002/](../../../../身份权限/凭据获取与身份攻击/AtomicRedTeam/atomics/T1550.002/)；T1550.003 在 [Kerberos攻击族/上游原文/atomic-red-team/atomics/T1550.003/](../../../../身份权限/凭据获取与身份攻击/Kerberos攻击族/上游原文/atomic-red-team/atomics/T1550.003/) | 不重复复制；作为检测用例背景在正文与检测映射中链接 |
| MicrosoftDocs/win32（`desktop-src/AMSI`、`desktop-src/ETW`） | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 库内 [终端检测机制官方文档](../../../../检测响应/终端检测机制官方文档/README.md) 的 `MicrosoftDocs-win32` 目录已归档同一提交，但范围仅 AMSI 与 ETW，与本题无重叠 | 不重复复制；本题只新增 WinRM/WmiSdk/com/Services/TaskSchd 相关页面 |
| fortra/impacket（`ntlmrelayx/servers/winrmsrelayserver.py`） | `0b1d15555abfcc71c9990b84e7a50d5008488107` | 未选入本次归档范围（30,523 字节，仅登记） | 只在正文提及，不引用行号 |

## 排除范围

- `win32/desktop-src/WinRM/windows-remote-management-architecture.md` 第 19 行引用的 `images/winrm-architecture.png` 为二进制示意图，未复制，原文中以相对路径保留（阅读时该图片链接在本地不可达，不影响正文文字）。
- `impacket` 其余 `examples/`（如 `ntlmrelayx.py` 主程序）、`impacket/smb.py` 底层库、`impacket/examples/ntlmrelayx/servers/` 未归档，正文不针对它们引用行号。
- `sysinternals` 只取下载页文字说明（PsExec/PsService/PsLoggedOn 的官方介绍），不含任何 Sysinternals 可执行文件或压缩包。
- `atomic-red-team` 的检测用例（yaml 内的 command 片段）只在引用库内已有目录时提及，未复制新文件。

## 取得与校验

- 取得方式：GitHub 仓库以 `git clone --depth 1 --filter=blob:none --sparse https://github.com/<owner>/<repo>` 克隆到 `work/redteam/f4-lateral/tmp`（代理 `http://127.0.0.1:17897`），提交号用 `git rev-parse HEAD` 记录；随后按选定路径复制到本目录并保持上游相对路径。临时克隆目录在交付前删除（见 `work/redteam/f4-lateral/handoff.md`）。
- 校验清单：[SHA256SUMS.txt](SHA256SUMS.txt) 列出 59 个上游文件的 SHA-256（路径相对 `上游原文/`，POSIX 斜杠），可用 `sha256sum -c SHA256SUMS.txt`（Git Bash）或 Python `hashlib` 在 `上游原文/` 目录下复验；本库交付前复验结果 `checked=59 bad=0`。
- 体量：含清单共 60 个文件、835,522 字节；单文件最大 `impacket/impacket/dcerpc/v5/dcom/wmi.py`（136,912 字节），其次 `impacket/impacket/dcerpc/v5/epm.py`（94,376 字节）、`impacket/impacket/dcerpc/v5/dcomrt.py`（70,081 字节），均小于 1 MB。
- 未在本库环境安装任何 Python 包、未导入 impacket 模块、未执行任何 `.py`。

## 与注释的对应

| 上游文件（相对 `上游原文/` 或库内已有路径） | 库内注释 |
| --- | --- |
| `impacket/examples/dcomexec.py` | [拆解注释/DCOM-Exec三大对象激活链注释.md](../拆解注释/DCOM-Exec三大对象激活链注释.md) |
| `impacket/impacket/dcerpc/v5/scmr.py`、`tsch.py`、`dcomrt.py`、`dcom/wmi.py`、`epm.py` | [拆解注释/SCMR与TSCH-RPC接口注释.md](../拆解注释/SCMR与TSCH-RPC接口注释.md) |
| `impacket/impacket/examples/ntlmrelayx/attacks/winrmattack.py` | [拆解注释/winrmattack-WSMan协议交互注释.md](../拆解注释/winrmattack-WSMan协议交互注释.md) |
| `win32/desktop-src/WinRM/*.md`、`win32/desktop-src/WmiSdk/*.md`、`win32/desktop-src/com/*.md`、`win32/desktop-src/Services/*.md`、`win32/desktop-src/TaskSchd/*.md` | [拆解注释/WinRM与WMI安全配置文档注释.md](../拆解注释/WinRM与WMI安全配置文档注释.md) |
| 库内 `开源红队工具手册/impacket/examples/psexec.py`、`smbexec.py` | [拆解注释/psexec与smbexec服务执行链注释.md](../拆解注释/psexec与smbexec服务执行链注释.md) |
| 库内 `开源红队工具手册/impacket/examples/wmiexec.py`、`atexec.py` | 见 [机制与源码拆解.md](../机制与源码拆解.md) 第 4、6 节；[SCMR与TSCH-RPC接口注释.md](../拆解注释/SCMR与TSCH-RPC接口注释.md) 对照接口侧 |

<!-- kb-navigation:start -->

- [impacket/](impacket/)
- [sysinternals/](sysinternals/)
- [win32/](win32/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
