# 开源 C2 框架架构对照

本专题对照 Empire、Havoc、Mythic 三个开源 C2 框架在**任务模型、报文格式、payload 生成、profile 与监听器、模块与扩展机制**上的设计。归档 BC-SECURITY/Empire 固定提交 `51d6a6a59c6b596b11acf8d305887c58c89b9a2e`（BSD-3-Clause，2026-11-18）、HavocFramework/Havoc `c84f7755a8b1c0f737576bdd3a0e982a296012f1`（GPL-3.0，2025-12-18）、its-a-feature/Mythic `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（BSD-3-Clause，2026-11-20，`VERSION` 3.4.36）的 68 个源码、配置与许可文件（取得日期 2026-12-20），按“任务模型 → 报文与加密 → payload 生成 → profile 与模块”的顺序做静态阅读，并给出检测观测点。全部内容为静态阅读与源码文本分析，未编译、未运行任何组件。上游来源与许可见 [来源说明](../../../参考资料/来源说明/红队与对抗/开源C2框架架构.md)，归档清单见 [上游原文/README.md](上游原文/README.md)。

## 目录表

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：三框架定位与文件布局、任务模型对照、报文格式与加密、payload 生成与构建、profile 与监听器、模块与扩展机制、横向对照小结；逐段引用源码并注相对路径与行号 |
| [拆解注释/README.md](拆解注释/README.md) | 4 篇单点拆解注释的对应表与阅读顺序 |
| [拆解注释/任务模型与报文往返.md](拆解注释/任务模型与报文往返.md) | Empire routing packet + 文本任务包、Havoc 二进制 header + 小端 job、Mythic `get_tasking` 的数据库驱动往返 |
| [拆解注释/加密与密钥体系.md](拆解注释/加密与密钥体系.md) | Empire HKDF 子密钥与 stage1 标签、Havoc AES-CTR 与明文 header、Mythic 按 UUID 查加密配置 |
| [拆解注释/Payload生成与构建.md](拆解注释/Payload生成与构建.md) | Empire 模板渲染、Havoc `Build()` 编译期配置注入、Mythic 容器化构建流水线 |
| [拆解注释/Profile与模块机制.md](拆解注释/Profile与模块机制.md) | Malleable C2 profile 与 yaotl 对照、Mythic 容器化 C2 profile、三类模块/命令扩展模型 |
| [检测映射.md](检测映射.md) | 观测层次总表、关键观测点与判据、YARA/Sigma/Suricata 规则方向、盲区与规避面、静态验证方法、库内检测目录链接 |
| [上游原文/README.md](上游原文/README.md) | 三仓库固定提交、许可、取得日期、68 个选定文件的范围与排除说明、SHA256 校验结果 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 68 个上游文件的 SHA-256 清单（路径相对 `上游原文/`） |

## 阅读顺序

1. 先读 [上游原文/README.md](上游原文/README.md) 确认固定提交、许可与选取范围，再读 [机制与源码拆解.md](机制与源码拆解.md) 第一、二节（框架定位、任务模型对照）。
2. 读 [拆解注释/任务模型与报文往返.md](拆解注释/任务模型与报文往返.md)，对照 `Empire/empire/server/common/packets.py`、`Havoc/teamserver/pkg/handlers/handlers.go`、`Mythic/mythic-docker/src/rabbitmq/util_agent_message_actions_get_tasking.go` 的行号。
3. 读主文第三节与 [拆解注释/加密与密钥体系.md](拆解注释/加密与密钥体系.md)。
4. 读主文第四节与 [拆解注释/Payload生成与构建.md](拆解注释/Payload生成与构建.md)。
5. 读主文第五、六节与 [拆解注释/Profile与模块机制.md](拆解注释/Profile与模块机制.md)。
6. 读 [检测映射.md](检测映射.md) 的观测点与判据，最后回到 [上游原文/README.md](上游原文/README.md) 核对引用行号。

## 证据状态

- **未执行 / 静态阅读**：本专题所有源码结论来自归档文件的逐行阅读，未编译、未运行 Empire/Havoc/Mythic 的服务端、监听器、构建器或任何植入体。
- **行号**：正文与注释中的行号均相对 `上游原文/<repo>/`（文件名前缀 `Empire/`、`Havoc/`、`Mythic/` 已省略），对上述固定提交成立；上游后续提交可能移动行号。
- **检测映射**：[检测映射.md](检测映射.md) 中的观测点、判据与规则方向是依据源码字段与公开协议语义推理的设计，未在实机或实验室验证。
- **校验**：`上游原文/SHA256SUMS.txt` 的 68 条记录已用 Python `hashlib.sha256` 全部复验一致（68/68，0 不一致）。

## 来源与许可

本专题归档 68 个文件、1,201,478 字节（不含本专题自写文件与 `SHA256SUMS.txt`）：

| 上游 | commit | 许可 | 选取范围 |
| --- | --- | --- | --- |
| <https://github.com/BC-SECURITY/Empire> | `51d6a6a59c6b596b11acf8d305887c58c89b9a2e` | BSD-3-Clause | `LICENSE`；`empire/server/common/`（`empire.py`、`encryption.py`、`packets.py`、`malleable/{implementation,profile,transaction}.py`）、`empire/server/core/` 六个服务类与 `module_models.py`、`listeners/http/listener.py`、`data/agent/agent.ps1`、模块模板与示例、暂存器示例 |
| <https://github.com/HavocFramework/Havoc> | `c84f7755a8b1c0f737576bdd3a0e982a296012f1` | GPL-3.0 | `LICENSE`；`teamserver/pkg/handlers/`、`pkg/agent/`、`pkg/common/builder/`、`pkg/packager/`、`pkg/profile/`、`cmd/server/` 关键文件；`payloads/Demon/` 的 `Demon.h`、`Package.c`、`Parser.c`、`Command.c`、`Dotnet.c`、`Demon.c`、`MainExe.c`；`profiles/*.yaotl` |
| <https://github.com/its-a-feature/Mythic> | `94fc3df4dbfe78c7e8208099d157f48c9723b5d8` | BSD-3-Clause | `LICENSE`、`VERSION`；`mythic-docker/src/database/structs/` 六个结构体、`grpc/services/` 两个 proto、`rabbitmq/` 十个文件、`webserver/controllers/` 三个 webhook |

三个上游仓库均保留原许可文件与版权声明；Havoc 的 GPL-3.0 源码二次分发须遵守该许可。许可全文见 `上游原文/Empire/LICENSE`、`上游原文/Havoc/LICENSE`、`上游原文/Mythic/LICENSE`。

## 使用边界

本专题内容仅用于授权的红队演练、检测工程与防御学习；不提供可执行文件、不指导未授权入侵，也不对任何检测规则给出“实测有效”的保证。所有结论均为静态阅读。

## 相邻目录

- 上级：[控制通道与远程任务](../README.md)
- 同域专题：[Sliver 源码架构](../Sliver源码架构/README.md)、[C2 流量与协议特征](../C2流量与协议特征/README.md)、[Sliver](../Sliver/README.md)、[Caldera](../Caldera/)、[Stockpile](../Stockpile/)
- 上游原文：[上游原文/README.md](上游原文/README.md)
- 来源登记：[开源C2框架架构.md](../../../参考资料/来源说明/红队与对抗/开源C2框架架构.md)
- 库内检测资料：[Sigma规则](../../../检测响应/Sigma规则/README.md)、[YARA文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata流量检测](../../../检测响应/Suricata流量检测/README.md)、[Sysmon日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析](../../../检测响应/Windows日志分析/README.md)、[网络入侵检测](../../../检测响应/网络入侵检测/README.md)、[威胁狩猎](../../../检测响应/威胁狩猎/README.md)
- 相邻红队子域：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/)、[免杀与终端规避](../../../检测响应/免杀与终端规避/)

## 出处

上游 BC-SECURITY/Empire `51d6a6a59c6b596b11acf8d305887c58c89b9a2e`（BSD-3-Clause）、HavocFramework/Havoc `c84f7755a8b1c0f737576bdd3a0e982a296012f1`（GPL-3.0）、its-a-feature/Mythic `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（BSD-3-Clause），源码取得日期 2026-12-20，本文档编写日期 2026-12-21。结论仅对归档提交的源码成立；未编译未运行。本文档为自行整理，引用源码时逐处标注相对路径与行号，机制出处见各节与 [来源说明](../../../参考资料/来源说明/红队与对抗/开源C2框架架构.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
