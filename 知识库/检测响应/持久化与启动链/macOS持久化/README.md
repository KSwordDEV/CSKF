# macOS 持久化：launchd、登录项、配置描述文件与 OpenDirectory

本专题把 macOS 上几类容易被混称为“开机自启动”的机制分开：系统级与用户级 `launchd` 服务、登录项与后台任务管理（BTM）、配置描述文件的持久化与审批规则，以及本地 OpenDirectory 目录记录。重点不在列出 plist 字段表，而是沿公开开源源码追踪“配置从哪里进入、由谁解析、最终以什么身份执行、执行后留下什么可观测痕迹”。内容以静态阅读源码、man 手册和公开文档为主，没有在 macOS 上编译源码、加载 plist 或运行任何 Atomic Red Team 用例。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：launchd 域与 plist 导入校验、KeepAlive 条件、spawn 与进程代理；登录项/BTM/SMAppService；配置描述文件；OpenDirectory 节点与记录写入；版本差异和失败现象 |
| [拆解注释/launchd-core-plist导入与启动链.md](拆解注释/launchd-core-plist导入与启动链.md) | `core.c` 的 `job_import`、`jobmgr_import2`、按类型分发的导入器、`semaphoreitem_setup`、`job_start`、`job_start_child` 逐段注释 |
| [拆解注释/launchd-主进程与运行时.md](拆解注释/launchd-主进程与运行时.md) | `launchd.c` 的 PID 1/每用户实例分叉、主循环接收 XPC/MIG 请求的位置，以及 `runtime.c` 的 fork 入口 |
| [拆解注释/OpenDirectory-本地节点与记录写入.md](拆解注释/OpenDirectory-本地节点与记录写入.md) | `CFODNode.c`、`CFODRecord.c` 中创建记录、复制记录、属性写入与本地缓存更新的行号对照 |
| [拆解注释/AtomicRedTeam-macOS用例对照.md](拆解注释/AtomicRedTeam-macOS用例对照.md) | 归档的 7 个 macOS 相关 Atomic 用例逐条对照：文件、参数、前提、清理动作及与正文的对应关系 |
| [检测映射.md](检测映射.md) | 文件、launchd/统一日志、BTM、配置描述文件、OpenDirectory 与网络关联观测；Sigma/YARA/Suricata 方向；盲区与隔离验证设计 |
| [上游原文/README.md](上游原文/README.md) | 三个归档仓库的地址、固定提交、许可依据、选取与排除范围 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 已保存上游文件的 SHA-256 清单，可在 `上游原文/` 下用 `sha256sum -c` 核对 |

## 建议阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～4 节，建立 launchd 域、`jobmgr`、`job` 与 plist 字段进入后各落在哪个状态位的关系；
2. 对照 [core.c 注释](拆解注释/launchd-core-plist导入与启动链.md) 与 [主进程/运行时注释](拆解注释/launchd-主进程与运行时.md)，核对导入失败条件、`RunAtLoad`/`KeepAlive` 的差别和 `launchproxy`/`spawn` 调用链；
3. 读主文第 5～7 节，把登录项、后台任务管理、配置描述文件和本地目录记录分别归到“谁登记、谁批准、谁执行”的位置；OpenDirectory 源码部分配合 [记录写入注释](拆解注释/OpenDirectory-本地节点与记录写入.md) 阅读；
4. 用 [Atomic 用例对照](拆解注释/AtomicRedTeam-macOS用例对照.md) 把前述机制对应到归档样本的文件与参数，只看静态定义，不执行；
5. 最后读 [检测映射.md](检测映射.md)，按“来源报告 / 预期推理 / 本机实测”三列判断每条线索的证据强度；需要复核原文时查 [上游原文](上游原文/README.md)，许可与未归档来源查 [来源说明](../../../参考资料/来源说明/红队与对抗/macOS持久化.md)。

## 证据状态

- **静态阅读与源码分析**：launchd、OpenDirectory 与 Atomic Red Team 相关文件均已保存到库内并生成 SHA-256；`launchd` 和 `OpenDirectory` 的结论以固定提交的源码行号为依据，`Atomic` 用例只作为“公开测试模板”对照。
- **未编译、未运行、未实测**：没有在 macOS 上编译 launchd/OpenDirectory，没有加载归档 plist、执行 `osascript`、`launchctl`、`defaults`、`dscl` 或任何 Atomic 命令，也没有采集本机统一日志、BTM 状态或共享文件列表。
- **来源报告与预期推理分离**：Apple、MITRE ATT&CK 等官方/机构页面的结论标为“来源报告”；对日志字段组合、规则阈值、父进程关系等的建议标为“预期推理”，落地前需在目标 macOS 版本复测。
- **版本边界**：launchd 归档快照为 2021 年的 `launchd-842.1.4`，OpenDirectory 归档快照为 2021 年的 `OpenDirectory-146`，其客户端源码还保留 DirectoryService 时代的同步事务写法；Apple 部署指南所述 `SMAppService`、后台任务声明式状态、Mac 上管理登录项是 macOS 13 以后的内容，不能拿旧源码直接推断新版本的全部行为。

## 来源与许可摘要

- 归档并复制：Apple [launchd](上游原文/launchd/src/core.c)（文件头声明 Apache License 2.0；仓库根部无 LICENSE，已另存标准 Apache-2.0 文本）、Apple [OpenDirectory](上游原文/opendirectory/APPLE_LICENSE)（Apple Public Source License 2.0）、Red Canary [Atomic Red Team](上游原文/atomic-red-team/LICENSE.txt)（MIT）。
- 仅登记来源、不复制正文：Apple Support 部署指南与平台安全文档（页面标注版权保留）、MITRE ATT&CK 技术页及 attack-stix-data（站点条款/仓库未见明确开放许可）。这些来源的 URL、页面版本与摘要在 [来源说明](../../../参考资料/来源说明/红队与对抗/macOS持久化.md) 中列出；本库用自己的话转述，不复制大段原文。
- 取得日期均为 2026-12-20；固定提交、许可依据、选取与排除范围见 [上游原文/README.md](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 上游原文与中文拆解分开：`上游原文/` 只保存原件（含 LICENSE），中文说明、算法对照与注释均为本库补写，不放进上游目录。

## 相邻目录

- 上级：[持久化与启动链](../README.md)
- 同层：[Windows 启动链全景目录](../Windows启动链全景/)、[Linux 持久化全景目录](../Linux持久化全景/)、[Windows 计划任务与系统服务](../Windows计划任务与系统服务-T1053.005-T1543.003.md)、[Linux cron 与 systemd 服务](../Linux-cron与systemd服务-T1053.003-T1543.002.md)
- 本库相关：[终端检测机制深挖](../../终端检测机制深挖/README.md)、[检测响应/Sigma 规则](../../../检测响应/Sigma规则/README.md)、[检测响应/YARA 文件规则](../../../检测响应/YARA文件规则/README.md)、[检测响应/Suricata 流量检测](../../../检测响应/Suricata流量检测/README.md)
- 来源说明：[macOS持久化](../../../参考资料/来源说明/红队与对抗/macOS持久化.md)

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
