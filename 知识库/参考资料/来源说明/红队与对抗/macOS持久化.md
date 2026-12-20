# 来源说明：macOS 持久化（launchd、登录项、配置描述文件、OpenDirectory）

本页登记专题 [macOS持久化](../../../红队与对抗/持久化与启动链/macOS持久化/README.md) 使用的公开来源、许可依据、选取和排除范围以及校验方式。归档取得日期统一为 **2026-12-20**。专题全程只做静态阅读与源码对照，没有编译、加载 plist、运行 Atomic 用例或采集本机日志。

## 1. 已归档来源

| 发布者/项目 | 仓库与固定提交 | 许可 | 选取范围 |
| --- | --- | --- | --- |
| Apple `launchd` | <https://github.com/apple-oss-distributions/launchd>，提交 `d448a1c8f70a61202f8705f94337f686b87c30c4`（标签 `launchd-842.1.4`，2021-10-06） | 源文件头声明 Apache License 2.0；仓库根部未检得 LICENSE，随附的 `LICENSE-APACHE-2.0.txt` 取自 <https://www.apache.org/licenses/LICENSE-2.0.txt> | `core.c/core.h`、`launchd.c`、`runtime.c`、`ipc.c`、`liblaunch`、`launchd.plist.5`、`launchctl.1` 等 10 个文件 |
| Apple `OpenDirectory` | <https://github.com/apple-oss-distributions/OpenDirectory>，提交 `ced844f36c8a1c5b548cf4047f5620c34fa507da`（标签 `OpenDirectory-146`，2021-10-06） | Apple Public Source License 2.0（`APPLE_LICENSE`） | 客户端 `CFODNode.c`、`CFODRecord.c`、`CFODSession.c`、`transaction.c/h`、`ODNode.m`、`ODRecord.m` 及许可，共 8 个文件 |
| Red Canary `Atomic Red Team` | <https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` | MIT License，`Copyright (c) 2018 Red Canary` | T1543.001、T1543.004、T1547.015、T1037.002、T1647 的 md/yaml 及 4 个 macOS 引用文件、LICENSE，共 15 个文件 |

归档位置：`知识库/红队与对抗/持久化与启动链/macOS持久化/上游原文/`，逐来源的选取和排除说明见 [上游原文/README.md](../../../红队与对抗/持久化与启动链/macOS持久化/上游原文/README.md)。

### 选取与排除

- **选取原则**：只保留支撑机制/调用链核对的最小文件集合，优先明确开源许可的来源；保留原文件内容，不改写上游正文。
- **launchd**：保留 plist 导入/启动/运行时/控制 IPC 的关键实现和两份手册；排除其余源码、测试、构建配置、二进制与 `.git`。文件头为 Apache-2.0；随附许可文本来自 Apache 官方站点，不声称它属于该仓库提交。
- **OpenDirectory**：只保留旧客户端中本地会话、节点、记录与事务相关源码；排除服务端 `opendirectoryd`、插件、私有头与构建文件。所选代码带 DirectoryService 时代痕迹，不代表现代 macOS 全部 OpenDirectory 实现。
- **Atomic Red Team**：保留五个 macOS 相关技术的定义与四个被引用配置/脚本；排除其余 atomics、资源与二进制的 Windows Terminal `settings.json`。`T1547.015.yaml` 为保证单文件完整保留了同文件内的 Windows 用例，但专题未把它当作 macOS 证据，也未保存其 Windows 配置。
- **许可不明/版权保留的来源**：只在本页登记 URL、版本信息与转述摘要，不复制正文或大段翻译。

## 2. 仅登记、未复制正文的来源

| 发布者 | URL | 页面/版本信息（取得时所见） | 未归档理由 |
| --- | --- | --- | --- |
| Apple Support《在 Mac 上管理登录项和后台任务》（部署指南） | <https://support.apple.com/guide/deployment/depdca572563/web> | 页面日期 2025-12-17 | Apple 页面标注版权保留，未找到开放复制许可；只转述要点 |
| Apple Platform Security：Configuration enforcement | <https://support.apple.com/en-au/guide/security/secf6fb9f053/1/web/1> | 以取得日在线页面为准 | 同上 |
| Apple Open Directory 概念 | <https://developer.apple.com/library/archive/documentation/Networking/Conceptual/Open_Directory/openDirectoryConcepts/openDirectoryConcepts.html> | 归档开发者文档 | Apple 文档版权保留；只登记与转述 |
| Apple Open Directory 发布说明 | <https://developer.apple.com/library/archive/releasenotes/NetworkingInternetWeb/RN_OpenDirectory/chapters/chapter-1.xhtml.html> | 归档发布说明 | 同上 |
| MITRE ATT&CK T1543.001 | <https://attack.mitre.org/techniques/T1543/001/> | v1.5；2020-01-17 创建，2026-11-04 修改 | 页面版权归 The MITRE Corporation；`attack-stix-data` 仓库未检得明确 LICENSE，只登记与转述 |
| MITRE ATT&CK T1543.004 | <https://attack.mitre.org/techniques/T1543/004/> | v1.3；2020-01-17 创建，2025-10-24 修改 | 同上 |
| MITRE ATT&CK T1547.015 | <https://attack.mitre.org/techniques/T1547/015/> | v1.1；2021-10-05 创建，2026-11-03 修改 | 同上 |
| MITRE ATT&CK T1037.002 | <https://attack.mitre.org/techniques/T1037/002/> | v2.0；2020-01-10 创建，2026-11-03 修改 | 同上 |
| MITRE ATT&CK T1647 | <https://attack.mitre.org/techniques/T1647/> | v2.0；2022-04-09 创建，2026-05-12 修改 | 同上 |
| MITRE ATT&CK 更新说明（2022-04） | <https://attack.mitre.org/resources/updates/updates-april-2022/> | 记录 T1547.011 Plist Modification 被撤销并改为 T1647 | 同上 |
| MITRE ATT&CK STIX 数据仓库 | <https://github.com/mitre-attack/attack-stix-data> | 未固定提交（未归档） | 未检得明确开放许可文件，未复制数据；不使用其内容作为归档依据 |

以上页面的要点仅作中文转述，来源报告中涉及的事实已在 [机制与源码拆解.md](../../../红队与对抗/持久化与启动链/macOS持久化/机制与源码拆解.md) 与 [检测映射.md](../../../红队与对抗/持久化与启动链/macOS持久化/检测映射.md) 中标注“来源报告”。

### 未归档来源的主要事实摘要

- **Apple 部署指南**：macOS 13 起可用 `SMAppService` 管理应用主 bundle 的帮助程序并登记登录项/LaunchAgent/LaunchDaemon；Managed Login Items 描述文件用规则匹配后台项，规则字段包括 `BundleIdentifier`、`BundleIdentifierPrefix`、`TeamIdentifier`、服务 `Label`、`LabelPrefix`；macOS 14 起提供声明式后台任务状态报告；`sfltool dumpbtm` 打印 BTM 状态，`sfltool resetbtm` 重置测试数据；统一日志 predicate `subsystem = 'com.apple.backgroundtaskmanagement' and category = 'mcx'`；Mac Evaluation Utility、服务归属表路径和自动批准/首次通知抑制等细节。
- **Apple Platform Security**：配置描述文件由 XML/JSON 结构组成，可签名以验证来源、可加密保护内容；不能据此证明本机某份 `.mobileconfig` 已签名或解密可见。
- **Apple Open Directory 文档**：`opendirectoryd` 取代旧 `DirectoryService`，macOS 10.9 起原生模块通过 XPC 通信；与归档旧客户端代码的差异已写入机制文。
- **MITRE ATT&CK**：T1543.001 区分三处 LaunchAgents，并给出 Detection Strategy DET0434/AN1208；T1543.004 说明 LaunchDaemon 由系统级运行、要求管理员权限、登录前可用；T1547.015 区分通过 LaunchServices 的 shared file list 与通过 `SMLoginItemSetEnabled`、经 launchd 的登录项；T1037.002 说明 LoginHook/LogoutHook 在 10.11 起弃用并给出检测策略；T1647 强调 plist 键值修改作为持久化/隐藏的执行前提，且本库未归档相应可验证样本。

## 3. 校验清单与核验

- 校验清单：[上游原文/SHA256SUMS.txt](../../../红队与对抗/持久化与启动链/macOS持久化/上游原文/SHA256SUMS.txt)，共 **33** 条，格式为 `sha256sum` 默认的“哈希 + 两空格 + 相对路径”。
- 核验命令：在 `上游原文/` 目录执行 `sha256sum -c SHA256SUMS.txt`。2026-12-20 已实际执行，33 条均返回 `OK`。
- 清单覆盖保存的全部上游文件，包括 3 份许可文本；不包含 `上游原文/README.md`、`SHA256SUMS.txt` 自身。
- 归档文件合计 645145 字节（不含 README 与清单），最大单文件 `launchd/src/core.c` 为 329002 字节；没有二进制、构建产物、`.git` 或超过 5 MB 的单文件。
- 固定提交均通过对应 GitHub 仓库的标签指向核对；launchd 与 OpenDirectory 提交时间均为 2021-10-06，Atomic 提交以记录的长哈希为准。

## 4. 使用边界

- 本库保存的源码用于静态解释 2021 年快照；不代表当前 macOS 版本完整实现。Apple 部署指南中的 `SMAppService`、BTM 声明式状态是较新系统特性，需与旧源码分开引用。
- Atomic Red Team 文件是测试模板，不是行为发生或检测命中的证明；模板中的文件路径、键名和“应看到”的注释只作为线索。`T1547.015` 的 BTM 文件路径、`T1543.001` 的 `emond` 规则匹配性、`T1037.002` 的偏好文件路径差异均在专题中列为待验证问题。
- 所有检测规则方向均为预期推理，本机没有 macOS 实测；隔离验证设计见 [检测映射.md](../../../红队与对抗/持久化与启动链/macOS持久化/检测映射.md) 第 6 节。

取得日期：2026-12-20。