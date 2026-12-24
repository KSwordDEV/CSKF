# 上游原文：Empire、Havoc、Mythic 选定源码

本目录保存从 BC-SECURITY/Empire、HavocFramework/Havoc、its-a-feature/Mythic 三个固定提交中选定的源码、配置与许可文件，按上游仓库分目录（`Empire/`、`Havoc/`、`Mythic/`）保存相对路径，未修改任何字节，用于支撑本专题的静态阅读与行号引用。目录内同时给出 `SHA256SUMS.txt`（68 个文件的 SHA-256）。

## 来源与版本

| 项目 | Empire | Havoc | Mythic |
| --- | --- | --- | --- |
| 上游仓库 | https://github.com/BC-SECURITY/Empire | https://github.com/HavocFramework/Havoc | https://github.com/its-a-feature/Mythic |
| 发布者 | BC Security（Empire 项目） | HavocFramework（Havoc 项目） | its-a-feature（Mythic 项目） |
| 固定提交 | `51d6a6a59c6b596b11acf8d305887c58c89b9a2e` | `c84f7755a8b1c0f737576bdd3a0e982a296012f1` | `94fc3df4dbfe78c7e8208099d157f48c9723b5d8` |
| 提交日期 | 2026-11-18 | 2025-12-18 | 2026-11-20 |
| 标签/版本 | 未取标签；`empire/server/common/empire.py` 内 `VERSION = "7.1.0 BC Security Fork"` | 未取标签；取得时上游 `HEAD` 与该提交一致 | 未取标签；`VERSION` 内容为 `3.4.36` |
| 许可 | BSD-3-Clause（`Empire/LICENSE`，版权 “Copyright (c) 2017, Will Schroeder … / Copyright (c) 2021, BC Security”） | GPL-3.0（`Havoc/LICENSE` 全文 35,149 字节） | BSD-3-Clause（`Mythic/LICENSE`，版权 “Copyright (c) 2018, Cody Thomas”，另含第三方组件声明段） |
| 取得日期 | 2026-12-20 | 2026-12-20 | 2026-12-20 |
| 取得方式 | `git clone` 后 `git checkout <提交>`，按路径复制原始字节 | 同左 | 同左 |
| 版权 | 各文件头保留上游版权与许可声明 | 同左 | 同左 |

同一提交的其余上游文件未归档，正文只引用本目录内文件，不引用未归档路径的行号。

## 选取范围

共 68 个文件、1,201,478 字节（不含本 README 与 `SHA256SUMS.txt`）：Empire 21 个文件 430,582 字节，Havoc 23 个文件 434,569 字节，Mythic 24 个文件 336,327 字节。

### Empire（21 个文件，430,582 字节）

| 领域 | 已归档文件 |
| --- | --- |
| 许可与元数据 | `LICENSE`；`empire/server/common/empire.py` |
| 协议与加密 | `empire/server/common/packets.py`、`encryption.py`；`malleable/{implementation,profile,transaction}.py` |
| 服务端核心 | `empire/server/core/{agent_communication_service,agent_task_service,listener_service,module_models,module_service,stager_service}.py` |
| HTTP 监听器与代理 | `empire/server/listeners/http/listener.py`；`empire/server/data/agent/agent.ps1` |
| 模块模板与示例 | `empire/server/modules/powershell_template.{py,yaml}`；`modules/powershell/management/invoke_bypass.{py,yaml}` |
| 暂存器 | `empire/server/stagers/multi/launcher.py`；`stagers/windows/launcher_vbs.py` |

### Havoc（23 个文件，434,569 字节）

| 领域 | 已归档文件 |
| --- | --- |
| 许可与配置 | `LICENSE`；`profiles/{havoc,http_smb}.yaotl` |
| Demon 植入体 | `payloads/Demon/include/Demon.h`、`include/core/Dotnet.h`；`src/Demon.c`、`src/main/MainExe.c`；`src/core/{Command,Dotnet,Package,Parser}.c` |
| Teamserver 报文与代理 | `teamserver/pkg/handlers/{handlers,http,types}.go`；`teamserver/pkg/agent/{agent,commands,types}.go` |
| Teamserver 分发与打包 | `teamserver/cmd/server/{dispatch,teamserver}.go`；`teamserver/pkg/packager/types.go`；`teamserver/pkg/profile/{config,profile}.go` |
| 构建器 | `teamserver/pkg/common/builder/builder.go` |

### Mythic（24 个文件，336,327 字节）

| 领域 | 已归档文件 |
| --- | --- |
| 许可与版本 | `LICENSE`；`VERSION` |
| 数据模型 | `mythic-docker/src/database/structs/{C2profile,Callback,Command,Payload,Payloadtype,Task}.go` |
| gRPC 接口 | `mythic-docker/src/grpc/services/{pushC2GRPC,translationContainerGRPC}.proto` |
| RabbitMQ 键与收发 | `mythic-docker/src/rabbitmq/{constants,send_pt_task_create,send_pt_payload_build,recv_pt_task_create_response,recv_pt_payload_build_response,recv_pt_on_new_callback_response}.go` |
| Agent 消息处理 | `mythic-docker/src/rabbitmq/{util_agent_message,util_agent_message_actions_checkin,util_agent_message_actions_get_tasking,util_agent_message_actions_post_response,util_create_task}.go` |
| 控制面 Webhook | `mythic-docker/src/webserver/controllers/{callback_create_webhook,payload_create_webhook,payload_rebuild_webhook}.go` |

## 排除范围与未归档项

- Empire 仅归档服务端协议、任务、模块、监听器与暂存器代码，未归档 agent 的 PowerShell/Python/C# 完整实现（只取 `data/agent/agent.ps1`）、C2 profile 测试样例、客户端 UI、插件与文档。
- Havoc 仅归档 Demon 核心源码（`Command.c` 与 `Dotnet.c` 体量较大，只作阅读依据）、Teamserver 的报文、构建与配置关键文件，未归档 GUI、编译脚本、安装器、Nasm 源码与第三方依赖。
- Mythic 仅归档数据库结构、RabbitMQ 消息处理、gRPC 接口与三个 Webhook 控制器，未归档 React 前端、Docker Compose、各 C2 profile 容器、翻译容器与 agent 实现。
- 未选测试、CI、依赖锁文件、文档站与二进制产物。
- 未编译、未运行任何组件，未在实机部署 teamserver 或植入体；所有结论来自静态阅读。

## 校验

`SHA256SUMS.txt` 每行为 `<64位小写hex><两个空格><相对本目录路径>`（路径以 `Empire/`、`Havoc/`、`Mythic/` 开头），共 68 条，用 Python `hashlib.sha256` 复验结果 68/68 一致、0 不一致、0 未登记文件。

## 许可与使用边界

归档为各上游许可的未修改原文：`Empire/LICENSE` 与 `Mythic/LICENSE` 为 BSD-3-Clause，`Havoc/LICENSE` 为 GPL-3.0 全文；保留各文件版权与许可声明。Havoc 源码的二次分发或衍生作品须遵守 GPL-3.0（提供对应源码、保留声明、标注修改）。材料仅用于授权的红队演练、检测工程与防御学习。

<!-- kb-navigation:start -->

- [Empire/](Empire/)
- [Havoc/](Havoc/)
- [Mythic/](Mythic/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
