# AdaptixC2 源码架构拆解

本专题围绕 AdaptixC2（v1.2，上游固定提交 `e99535c9ef4642190f7ea125c2983d1611f1a3f3`）做静态源码架构拆解，归档主仓库 58 个选定文本文件（源码、头文件、配置、AxScript 与许可证，共 539,145 字节，`GPL-3.0`），覆盖 Teamserver（Go/Gin/SQLite/Go `plugin` 扩展与 AxScript goja 引擎）、管理端连接器（REST/WebSocket/JWT）、操作端 Qt GUI 的同步模型、Beacon Agent（C++ WinINet 载荷与 Go 配置/任务插件）以及 Gopher Agent（AES-GCM + MessagePack + mTLS TCP）对照。

重点回答的问题是：配置如何从 GUI 表单变成加密内嵌 Profile 和 HTTP 请求；上行大端 `Pack32`/`PackBytes` 与下行小端 `PackArray` 如何严格配对；心跳头为什么每次请求值不变、任务回包与页面偏移切片怎么切；监听器启动失败为什么 REST 仍可能报 `ok:true`、Pause/Stop/Resume 各自改什么状态；任务下发、主循环跳睡与 PR #379 单向向下抖动的确切公式；以及服务端插件、404 中间件、持久化与 AxScript 钩子链中容易被忽略的失败分支。

上游来源登记见 [来源说明：AdaptixC2 源码架构](../../../参考资料/来源说明/红队与对抗/AdaptixC2源码架构.md)，归档清单与校验说明见 [上游原文/README.md](上游原文/README.md)。

## 目录表

| 文件 / 目录 | 内容说明 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文档（约 1.48 万汉字）：12 大节覆盖总体架构与调用链、两套序列化配对、内嵌 profile 外层与 MinGW 现场编译链、双层 RC4 与 19 字段心跳、`parseBeatAndData` 边界缺陷、监听器校验与生命周期、任务打包/回包与 `decompressZlibData`、主循环与抖动/工作窗口、SMB/TCP/DNS 与 Gopher 对照、服务端插件/管理端 404/SQLite/AxScript、前提与失败条件汇总、15 条常见误解 |
| [检测映射.md](检测映射.md) | 观测层次与数据源总表、默认配置指纹（默认 443 明文 HTTP、`X-Beacon-Id`、默认 UA/URI、响应模板与 404 HTML）与行为判据、Sigma/YARA/Suricata 规则方向草稿、盲区与规避面、静态复核与隔离靶场验证方法；明确标注全部未实测 |
| [拆解注释/README.md](拆解注释/README.md) | 5 篇逐段注释的对应表、行范围、两条交叉阅读顺序与未归档文件引用约定 |
| [拆解注释/BeaconHTTP监听器-pl_transport注释.md](拆解注释/BeaconHTTP监听器-pl_transport注释.md) | 第 1 篇：`pl_transport.go` 与 `ax_config.axs` 的表单默认值、配置校验、路由注册、自签证书与 TLS、请求匹配、`processRequest` 与 `parseBeatAndData`、`pageError` |
| [拆解注释/Beacon配置与心跳-AgentConfig-Agent-GoProfile注释.md](拆解注释/Beacon配置与心跳-AgentConfig-Agent-GoProfile注释.md) | 第 2 篇：`AgentConfig.cpp` 与 `Agent.cpp` 的内嵌 profile 解密、偏移切片、心跳 19 字段与 flag 位域，配合 Go `GenerateProfiles`/`CreateAgent` 与 `PackArray`/`Parse*` 序列化对照 |
| [拆解注释/Beacon任务收发与主循环-Packer-ConnectorHTTP-MainAgent注释.md](拆解注释/Beacon任务收发与主循环-Packer-ConnectorHTTP-MainAgent注释.md) | 第 3 篇：`Packer.cpp`、`ConnectorHTTP.cpp`、`MainAgent.cpp`、`Connector.h`、`WaitMask.cpp` 与 Go `PackTasks`/`ProcessData`/`decompressZlibData` 的收发与主循环细节 |
| [拆解注释/服务端插件加载与监听器生命周期-extender-ts_listeners注释.md](拆解注释/服务端插件加载与监听器生命周期-extender-ts_listeners注释.md) | 第 4 篇：`extender.go`/`ex_listener.go`/`ex_agent.go` 的 Go `plugin` 加载、`ts_plugins.go`/`ts_listeners.go` 生命周期、REST `tc_listeners.go`、`connector.go` 路由与 404 中间件、`server.go` 启动恢复顺序与 SQLite 表更新 |
| [拆解注释/AxScript引擎与命令钩子-engine-parser-hooks-manager注释.md](拆解注释/AxScript引擎与命令钩子-engine-parser-hooks-manager注释.md) | 第 5 篇：`engine.go`/`manager.go`/`parser.go`/`hooks.go`/`registry.go` 与 `ts_axscript.go`/`ts_agent.go` 的命令解析、文件参数预解析、preHook/postHook/handler 生命周期、别名改写与 `upload`/`shell`/`interact` 示例 |
| [上游原文/README.md](上游原文/README.md) | 上游仓库、固定提交、版本标识、`GPL-3.0` 许可依据、58 个文件的分组选取范围与排除范围说明 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 58 条上游文件 SHA-256 清单（格式 `<sha256>  AdaptixC2/<rel>`，LF 换行，路径相对 `上游原文/`） |
| [上游原文/AdaptixC2/LICENSE](上游原文/AdaptixC2/LICENSE) | 上游 GNU General Public License v3.0 全文（674 行 / 35,149 字节） |

## 阅读顺序

1. **先确认边界与许可**：读 [上游原文/README.md](上游原文/README.md) 与 [来源说明](../../../参考资料/来源说明/红队与对抗/AdaptixC2源码架构.md)，明确固定提交、`GPL-3.0` 许可与 58 个文件的选取/排除范围；再读 [机制与源码拆解.md](机制与源码拆解.md) 的第 0–2 节（证据状态、总体架构与调用链、两套序列化方向配对）。
2. **沿一次心跳与上线流程走读**：读主文档第 3–4 节（内嵌 profile、双层 RC4、心跳与 `processRequest`），配合 [第 2 篇配置与心跳注释](拆解注释/Beacon配置与心跳-AgentConfig-Agent-GoProfile注释.md) 与 [第 1 篇 HTTP 监听器注释](拆解注释/BeaconHTTP监听器-pl_transport注释.md)。
3. **沿任务下发与回传走读**：读主文档第 5–6 节（监听器生命周期、任务 `PackTasks`/`ProcessData`、WinINet 收发、主循环与抖动），配合 [第 3 篇任务收发与主循环注释](拆解注释/Beacon任务收发与主循环-Packer-ConnectorHTTP-MainAgent注释.md) 与 [第 4 篇插件与监听器生命周期注释](拆解注释/服务端插件加载与监听器生命周期-extender-ts_listeners注释.md)。
4. **补齐管理面与脚本面，并对照 Gopher**：读主文档第 7–8 节（版本/平台分支、Gopher 对照、服务端 AxScript 与持久化），配合 [第 5 篇 AxScript 注释](拆解注释/AxScript引擎与命令钩子-engine-parser-hooks-manager注释.md)；第 4 篇若对监听器 REST 细节已熟可提前到第 3 步之前读。
5. **做检测映射与核对常见误解**：读主文档第 9–12 节（前提与失败条件、15 条常见误解）与 [检测映射.md](检测映射.md)，按 [检测映射](检测映射.md) 中的隔离靶场验证设计评估规则方向，切勿直接上线未测试草稿。

## 证据状态

- **未执行 / 静态阅读（NOT RUN）**：本专题没有编译 Teamserver（未运行 `go build` 或 `GOEXPERIMENT=jsonv2,greenteagc` 构建），没有编译任何 `agent_beacon.so` 等 Go `.so` 插件，没有用 MinGW 编译或生成任何 Beacon/Gopher 载荷，没有加载或执行任何二进制、插件或驱动，没有启动监听器或管理端，也没有对任何网络目标（含公网与本机端口）发送探测流量。
- **静态行号依据**：所有正文与注释中的行号均对上游固定提交 `e99535c9ef4642190f7ea125c2983d1611f1a3f3` 成立；已归档文件可在 `上游原文/AdaptixC2/` 下直接核对行号，未归档文件只以反引号行内代码标注路径与行号（不生成死链）。上游后续提交会移动行号（例如 PR #379 修改了 `WaitMask.cpp` 抖动单位与注释，后续提交仍可能继续变更）。
- **类型边界说明**：`adaptix.AgentData`、`TaskData`、`PluginListener` 等接口与结构体类型定义在外部独立 Go 模块 `github.com/Adaptix-Framework/axc2 v1.2.0`（见 `go.mod`），不在主仓库内；本专题涉及这些类型的字段名以主仓库中的使用处为准，未归档 `axc2` 模块源码。
- **检测规则状态**：[检测映射.md](检测映射.md) 中的规则与查询均为静态推导草稿，未经引擎语法测试、流量回放或误报率统计。
- **完整性校验**：`上游原文/SHA256SUMS.txt` 共 58 条记录，已用 GNU `sha256sum -c SHA256SUMS.txt` 复验 **58/58 OK**，并确认 58 个文件均未被 `.gitignore` 忽略。

## 来源与许可

| 材料 | 来源与固定位置 | 许可 | 说明 |
| --- | --- | --- | --- |
| AdaptixC2 主仓库 58 个归档文件（`上游原文/AdaptixC2/`） | <https://github.com/Adaptix-Framework/AdaptixC2>，commit `e99535c9ef4642190f7ea125c2983d1611f1a3f3`，归档包 `https://github.com/Adaptix-Framework/AdaptixC2/archive/e99535c9ef4642190f7ea125c2983d1611f1a3f3.tar.gz` | `GPL-3.0`（根 `LICENSE` 全文归档，674 行 / 35,149 字节；GitHub 元数据 `license.spdx_id` 为 `GPL-3.0`） | 逐字节复制、未修改、保留原 LF 换行；选取范围与排除项见 [上游原文/README.md](上游原文/README.md) |
| 本专题主文档、检测映射、拆解注释与导读（不含其中标注为上游原文的代码块） | 本库编写（专题任务 `R-DEEP3-271`） | `MIT`（库内原创文字约定，见 `AGENTS.md`） | 中文补写与上游 `GPL-3.0` 原文分开排布、分开说明；正文中引用的上游代码片段版权仍归上游权利人并适用 `GPL-3.0` |
| 外部 Go 接口模块 `github.com/Adaptix-Framework/axc2`（`go.mod` 要求 `v1.2.0`） | <https://github.com/Adaptix-Framework/axc2>（独立模块，不在主仓库树内） | 未在本专题单独核验许可证全文，**不复制源码** | 仅登记模块依赖边界与接口字段使用位置 |
| 官方 GitBook 在线文档与独立 Extension-Kit 仓库 | 入口链接见上游根 [README.md](上游原文/AdaptixC2/README.md)（AdaptixC2 GitBook 文档、Extension-Kit 仓库） | 在线文档非主仓库代码原文，Extension-Kit 许可未在本专题逐文件核验 | **仅登记链接与用途线索，不复制全文** |
| 规则格式规范参考（Sigma、Suricata 语法文档） | <https://sigmahq.io/>、<https://docs.suricata.io/> | 仅参考语法格式，未复制第三方规则正文 | 规则草稿均为本库自写，MIT |

## 相邻目录

- 上级索引：[控制通道与远程任务](../README.md)（父级 `README.md` 仅作导航索引，本专题目录不在其正文之下另建副本）；更上层网络流量入口：[网络流量](../../README.md)
- 同父级相邻专题：
  - [开源C2框架架构](../开源C2框架架构/README.md)（通用 C2 组件模型与框架横向对比）
  - [C2流量与协议特征](../C2流量与协议特征/README.md) 与其 [检测映射](../C2流量与协议特征/检测映射.md)（跨家族流量特征）
  - [Sliver源码架构](../Sliver源码架构/README.md)（Go 语言 C2 服务端/gRPC/植入体对照）
  - [Merlin源码架构](../Merlin源码架构/README.md)、[Emp3r0r源码架构](../Emp3r0r源码架构/README.md)（其它开源 C2 框架源码对照）
- 来源说明：[参考资料/来源说明/红队与对抗/AdaptixC2源码架构.md](../../../参考资料/来源说明/红队与对抗/AdaptixC2源码架构.md)
- 库内检测资料：[检测响应/检测工程与证据/规则工程](../../../检测响应/检测工程与证据/规则工程/README.md)、[Sigma规则](../../../检测响应/Sigma规则/README.md)、[YARA文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata流量检测](../../../检测响应/Suricata流量检测/README.md)、[Sysmon日志采集](../../../检测响应/Sysmon日志采集/README.md)

## 出处

本专题源码唯一上游为 `Adaptix-Framework/AdaptixC2`（<https://github.com/Adaptix-Framework/AdaptixC2>），固定提交 `e99535c9ef4642190f7ea125c2983d1611f1a3f3`（提交者时间 `2026-09-24T22:01:37Z`，合并 PR #379 `fix-beacon-jitter-units`），版本标识 `v1.2`（根 `README.md:1`、`ts_clients.go:10`、`Headers/main.h:72`），上游许可证 `GPL-3.0`；源码取得日期 `2026-12-25`，文档编写日期 `2026-12-25`。库内来源登记见 [来源说明](../../../参考资料/来源说明/红队与对抗/AdaptixC2源码架构.md)。

按任务边界与 `AGENTS.md` 约定：本分支只改本专题目录、`RED-HANDOFF.md` 中本专题自己的认领行（完成后删除该行）以及 `知识库/参考资料/来源说明/红队与对抗/` 下本专题来源说明文件，不修改父级 `README.md` 索引、`RED-HANDOFF.md` 其它行或其它专题目录（上游已删除 `项目文档/建设进度.md`，不重建）。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
