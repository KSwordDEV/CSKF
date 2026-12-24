# 横向移动机制

本专题围绕内网横向移动的远程执行与凭据复用面，逐项拆解其协议、前提条件、失败条件与日志痕迹：PSExec、SMBExec、WMI、WinRM、DCOM、SMB 管理共享、RDP、远程服务创建、任务计划（SchTasks）以及凭据注入（Pass-the-Hash / Overpass-the-Hash / Pass-the-Ticket）。素材来自固定提交的上游源码（impacket、MicrosoftDocs/win32、MicrosoftDocs/sysinternals）与库内已有的同提交副本，正文中的每一处源码/文档引用都标注相对路径与行号。全部工作为**静态阅读**：未编译、未运行、未连接任何目标；上游文件清单与校验见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)，来源登记见 [来源说明](../../../参考资料/来源说明/红队与对抗/横向移动机制.md)。

## 目录表

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文。一句话概括、组件与调用关系、RPC/DCOM/WSMan 接口、十类触发点（含 RDP、服务创建、SchTasks、凭据注入）的协议机制、前提条件、失败条件与日志特征、版本差异、常见误解、检测视角、补充分析与阅读顺序 |
| [拆解注释/README.md](拆解注释/README.md) | 拆解注释的对应表与说明 |
| [拆解注释/psexec与smbexec服务执行链注释.md](拆解注释/psexec与smbexec服务执行链注释.md) | psexec.py / smbexec.py 逐段注释（RemCom 结构体、`svcctl` 绑定、管道、`lpBinaryPathName` 拼装、输出回读） |
| [拆解注释/DCOM-Exec三大对象激活链注释.md](拆解注释/DCOM-Exec三大对象激活链注释.md) | dcomexec.py 与 dcomrt.py 逐段注释（三个 CLSID、`OBJREF`、`RemoteCreateInstance` 等） |
| [拆解注释/SCMR与TSCH-RPC接口注释.md](拆解注释/SCMR与TSCH-RPC接口注释.md) | scmr.py / tsch.py / atsvc.py / epm.py 的 RPC 接口封装注释 |
| [拆解注释/winrmattack-WSMan协议交互注释.md](拆解注释/winrmattack-WSMan协议交互注释.md) | winrmattack.py 的四个 SOAP 动作与 `WINRS_*` 参数注释 |
| [拆解注释/WinRM与WMI安全配置文档注释.md](拆解注释/WinRM与WMI安全配置文档注释.md) | WinRM 认证/配额、WMI 远程权限与 ETW、DCOM 三开关、SCM 访问位、`TASK_LOGON_*` 的官方文档注释 |
| [检测映射.md](检测映射.md) | 观测层次总表、关键观测点与判据（4624 type 3/10、4688、5140/5145、7045、WMI-Activity、TaskScheduler 106/200/201、WinRM、Sysmon 1/3/11/17/18）、YARA/Sigma/Suricata 方向、盲区、静态验证与库内检测目录链接 |
| [场景入口/README.md](场景入口/README.md) | 横向渗透入口页（R-ENT-01..20）：按“输入 → 判断 → 分支 → 下一步链接”组织，链接到信息收集、判据、工具差异与 Web 入口 |
| [上游原文/README.md](上游原文/README.md) | 上游来源表、commit、许可、选取范围、未复制仓库的库内处理、取得与校验 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 上游文件 SHA-256 清单（59 条，已复验 0 不一致） |

## 阅读顺序

1. 先看 [机制与源码拆解.md](机制与源码拆解.md) §1–§2，了解横向移动的组件与调用关系。
2. 读 §3 接口与 §4 触发点，对照 [拆解注释/README.md](拆解注释/README.md) 找到对应的逐段注释。
3. 按需读 §6 机理与 §7 版本差异/失败条件。
4. 读 [检测映射.md](检测映射.md) 的 §1–§2，再按工具看 §3 规则方向与 §4 盲区。
5. 需要核对原始文本时看 [上游原文/README.md](上游原文/README.md) 的选取范围与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
6. 需要回看上游版本时按 commit 重新克隆（见上游原文 README 的取得方式）。

## 证据状态

- 上游原文：从固定 commit 取得并归档，SHA-256 清单已复验通过（59 条，0 不一致）；psexec.py / smbexec.py / wmiexec.py / atexec.py 因库内已有同提交一致副本而不复制。
- 正文与注释：仅静态阅读源码与官方文档，**未编译、未运行、未连接任何目标**。
- 检测判据：事件号与字段的出处、未逐一附微软文档原文之处与静态验证方法，均在 [检测映射.md](检测映射.md) §5 与 §7 标明。
- 未做任何实测或动态验证（不含靶场）。

## 来源与许可

| 上游 | commit | 许可 | 选取范围 |
| --- | --- | --- | --- |
| [fortra/impacket](https://github.com/fortra/impacket) | `0b1d15555abfcc71c9990b84e7a50d5008488107` | Apache 2.0 改写版（Fortra） | LICENSE；examples/{dcomexec, wmiquery, services}.py；dcerpc/v5/{scmr, atsvc, tsch, dcomrt, epm, dcom/oaut, dcom/wmi}.py；ntlmrelayx/attacks/winrmattack.py 与 clients/winrmrelayclient.py；smbconnection.py |
| [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32) | `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | 文档 CC BY 4.0（LICENSE）＋代码 MIT（LICENSE-CODE） | desktop-src 下 WinRM 9 篇、WmiSdk 8 篇、com 6 篇、Services 7 篇、TaskSchd 7 篇；LICENSE、LICENSE-CODE |
| [MicrosoftDocs/sysinternals](https://github.com/MicrosoftDocs/sysinternals) | `94dbc69d328beed450333f59312f2be6739fe1c9` | CC BY 4.0（LICENSE）＋代码 MIT（LICENSE-CODE） | sysinternals/downloads/{psexec, psservice, psloggedon}.md；LICENSE、LICENSE-CODE、ThirdPartyNotices |

仅登记未复制：impacket 的 examples/{psexec, smbexec, wmiexec, atexec}.py 在库内 [开源红队工具手册/impacket/examples/](../../../参考资料/引用原文/开源红队工具手册/impacket/examples/) 下已有同一提交的副本（SHA-256 一致），正文直接相对链接；atomic-red-team 的 T1021.001–.006、T1570、T1550.002、T1550.003 已在库内多处同提交归档，不重复；`WinRM/images/winrm-architecture.png` 未复制（`windows-remote-management-architecture.md:19` 引用它）。

## 使用边界

- 本专题只做机制说明与日志映射；代码片段均为带中文注释的静态引用，不构成可直接运行的工具或操作手册。
- 所有行号以 `上游原文/SHA256SUMS.txt` 校验过的文件为准；引用库内 impacket 例子时以 `开源红队工具手册/impacket/examples/` 的相对路径为准。
- 检测判据须结合本机审计策略、事件通道是否开启与资产基线；照搬会导致误报。
- 未改动 `RED-HANDOFF.md`、`项目文档/` 与其他父级 README；未做任何 git 操作。

## 相邻目录

- 上级：[网络与内网移动](../README.md)
- 同批/相关专题：[初始访问与多阶段利用](../../../安全开发/公开漏洞分析/初始访问与多阶段利用/README.md)、[控制通道与远程任务](../../控制通道与远程任务/README.md)、[凭据获取与身份攻击](../../../身份权限/凭据获取与身份攻击/README.md)、[终端检测机制深挖](../../../检测响应/终端检测机制深挖/README.md)、[开源红队工具手册](../../../参考资料/引用原文/开源红队工具手册/README.md)、[持久化与启动链](../../../检测响应/持久化与启动链/README.md)
- 检测方向：[Sigma规则](../../../检测响应/Sigma规则/README.md)、[YARA文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata流量检测](../../../检测响应/Suricata流量检测/README.md)、[Sysmon日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析](../../../检测响应/Windows日志分析/README.md)、[Windows审计证据](../../../检测响应/Windows审计证据/README.md)、[Windows事件转发](../../../检测响应/Windows事件转发/README.md)、[威胁狩猎](../../../检测响应/威胁狩猎/README.md)、[osquery主机查询](../../../检测响应/osquery主机查询/README.md)、[主机观测](../../../检测响应/主机观测/README.md)、[事件响应](../../../检测响应/事件响应/README.md)
- 来源登记：[来源说明](../../../参考资料/来源说明/红队与对抗/横向移动机制.md)

## 出处

- 上游取得日期：2026-12-20；来源说明登记日期：2026-12-21。
- 上游版本：impacket `0b1d1555`、win32 `bc82a65f`、sysinternals `94dbc69d`（完整哈希见上表与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)）。
- 许可：Apache 2.0 改写版（impacket）；CC BY 4.0 + MIT（MicrosoftDocs 两仓）。
- 适用条件：上述上游客体（Windows 10/11/Server 2016+ 的通用行为）与 impacket 该提交版本的实现细节；不同版本的事件号/通道可用性需按 [检测映射.md](检测映射.md) §5 核对。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [命令卡/](命令卡/README.md)
- [场景入口/](场景入口/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
