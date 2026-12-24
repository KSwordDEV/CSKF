# 拆解注释：对应表

本目录是 [机制与源码拆解.md](../机制与源码拆解.md) 的单点深入，共 4 篇。所有行号相对 `上游原文/<repo>/`，上游为 Empire `51d6a6a59c6b596b11acf8d305887c58c89b9a2e`（BSD-3-Clause）、Havoc `c84f7755a8b1c0f737576bdd3a0e982a296012f1`（GPL-3.0）、Mythic `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（BSD-3-Clause），取得日期 2026-12-20。每篇中的“中文注”均为自行补写，引用代码为原文节选；全部为静态阅读，未编译、未运行。

## 对应表

| 注释 | 对应主文小节 | 主要源码文件 | 一句话内容 |
| --- | --- | --- | --- |
| [任务模型与报文往返.md](任务模型与报文往返.md) | 第二、三节 | `Empire/empire/server/common/packets.py`、`Empire/empire/server/core/agent_communication_service.py`、`Havoc/teamserver/pkg/handlers/handlers.go`、`Havoc/teamserver/pkg/agent/agent.go`、`Mythic/mythic-docker/src/rabbitmq/util_agent_message_actions_get_tasking.go` | 三种任务模型与报文格式、取任务/回结果的代码走读 |
| [加密与密钥体系.md](加密与密钥体系.md) | 第 3.1–3.3 节 | `Empire/empire/server/common/encryption.py`、`Havoc/payloads/Demon/src/core/Parser.c`、`Mythic/mythic-docker/src/rabbitmq/util_agent_message.go` | staging key/session key、AES-CTR、按 UUID 查加密配置 |
| [Payload生成与构建.md](Payload生成与构建.md) | 第四节 | `Empire/empire/server/core/stager_service.py`、`Empire/empire/server/stagers/multi/launcher.py`、`Havoc/teamserver/pkg/common/builder/builder.go`、`Mythic/mythic-docker/src/rabbitmq/send_pt_payload_build.go` | 模板渲染、编译期配置注入、容器化构建流水线 |
| [Profile与模块机制.md](Profile与模块机制.md) | 第五、六节 | `Empire/empire/server/common/malleable/profile.py`、`Havoc/teamserver/pkg/handlers/http.go`、`Empire/empire/server/core/module_service.py`、`Mythic/mythic-docker/src/rabbitmq/util_create_task.go` | Malleable CS profile 与 yaotl 对照、模块/命令扩展模型 |

## 阅读顺序

1. [任务模型与报文往返.md](任务模型与报文往返.md)（先建立三框架任务往返的心智模型）
2. [加密与密钥体系.md](加密与密钥体系.md)（看每条链路的加密在哪一层）
3. [Payload生成与构建.md](Payload生成与构建.md)（看植入体怎么生成）
4. [Profile与模块机制.md](Profile与模块机制.md)（看流量伪装与命令扩展）

## 出处

上游源码：BC-SECURITY/Empire `51d6a6a59c6b596b11acf8d305887c58c89b9a2e`（BSD-3-Clause）、HavocFramework/Havoc `c84f7755a8b1c0f737576bdd3a0e982a296012f1`（GPL-3.0）、its-a-feature/Mythic `94fc3df4dbfe78c7e8208099d157f48c9723b5d8`（BSD-3-Clause）。本文为自行整理的注释，与主文互为索引。取得日期 2026-12-20，编写日期 2026-12-21。静态阅读，未编译未运行。

<!-- kb-navigation:start -->

- [Payload生成与构建.md](Payload生成与构建.md)
- [Profile与模块机制.md](Profile与模块机制.md)
- [任务模型与报文往返.md](任务模型与报文往返.md)
- [加密与密钥体系.md](加密与密钥体系.md)

<!-- kb-navigation:end -->
