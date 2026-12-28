# 上游原文：AdaptixC2（v1.2，固定提交 e99535c9）

本目录保存 Adaptix-Framework/AdaptixC2 单一仓库在固定提交上的 58 个选定文本文件（源码、头文件、配置、AxScript 脚本、文档与许可证），全部逐字节复制、未改写、未翻译，保留上游根 `LICENSE`。取得日期 2026-12-25。逐文件 SHA-256 见 [SHA256SUMS.txt](SHA256SUMS.txt)。

## 来源与许可

| 项目 | 值 |
| --- | --- |
| 上游仓库 | <https://github.com/Adaptix-Framework/AdaptixC2> |
| 固定提交 | `e99535c9ef4642190f7ea125c2983d1611f1a3f3`（提交者时间 `2026-09-24T22:01:37Z`，`Merge pull request #379 from Xre0uS/fix-beacon-jitter-units`） |
| 版本标识 | `README.md:1` 为 `# AdaptixC2 v1.2`；`AdaptixServer/core/server/ts_clients.go:10` 与 `AdaptixClient/Headers/main.h:72` 均为 `v1.2` |
| 许可 SPDX | `GPL-3.0`（根 `LICENSE` 为 GNU General Public License Version 3 全文，674 行 / 35,149 字节，LF 换行；GitHub 仓库元数据 `license.spdx_id` 同为 `GPL-3.0`） |
| 取得方式 | 下载固定提交源码归档 `https://github.com/Adaptix-Framework/AdaptixC2/archive/e99535c9ef4642190f7ea125c2983d1611f1a3f3.tar.gz` 并解压后按原相对路径复制，不携带 `.git` 历史 |
| 取得日期 | 2026-12-25 |

## 目录组织约定

所有上游文件放在 `AdaptixC2/` 子目录下，目录结构与原仓库完全一致。因此：

- 正文与注释中的上游相对路径 `AdaptixServer/core/...`、`AdaptixClient/...` 对应本目录下的 `AdaptixC2/AdaptixServer/core/...`、`AdaptixC2/AdaptixClient/...`；
- 引用的行号直接对应库内归档文件行号（UTF-8 / ASCII 文本，上游换行为 LF，原样保留）；
- 上游 `LICENSE` 位于 [AdaptixC2/LICENSE](AdaptixC2/LICENSE)，适用于本目录下所有上游文件；本专题自写 Markdown 不在该许可覆盖范围内（自写部分采用 MIT）。

## 选取范围（58 个上游文件）

| 分组 | 文件（均相对 `AdaptixC2/`） | 选取理由 |
| --- | --- | --- |
| 根与构建 | `LICENSE`、`README.md`、`Makefile` | 许可、v1.2 版本声明、法律警告、构建入口与 `-ldflags`/`GOEXPERIMENT` 参数 |
| 服务端配置与入口 | `AdaptixServer/profile.yaml`、`AdaptixServer/main.go`、`AdaptixServer/go.mod`、`AdaptixServer/404page.html`、`AdaptixServer/core/profile/profile.go`、`AdaptixServer/core/profile/utils.go` | 默认端口/口令/错误头/超时/TLS 配置，YAML tag 映射，启动参数与 Profile 校验，Go 1.25.4 与依赖版本 |
| 连接器与管理 API | `AdaptixServer/core/connector/connector.go`、`tc_listeners.go`、`tc_client.go` | 路由分组、JWT 与 OTP 中间件、`default404Middleware`、TLS 启动、登录 SHA-256 比对、监听器 REST 包装 |
| 插件加载与监听器生命周期 | `AdaptixServer/core/extender/extender.go`、`ex_listener.go`、`ex_agent.go`、`core/server/ts_plugins.go`、`core/server/ts_listeners.go` | `plugin.Open` 与三类 `InitPlugin` 签名、插件接口方法分发（`ExListener*`/`ExAgent*`）、`wm_agent_types` 水印映射、PRE/POST 事件钩子、监听器启动失败仍入库的逻辑 |
| Agent 任务、同步与持久化 | `core/server/ts_agent.go`、`utils.go`、`ts_clients.go`、`ts_axscript.go`、`server.go`、`core/database/database.go`、`db_agents.go` | `TsAgentCreate`/`ProcessData`/`PackData`/`GetHostedAll`、批量同步版本门槛、AxScript 执行链、启动顺序与 `stopped` 通道、SQLite 表结构与增量更新列 |
| AxScript | `core/axscript/engine.go`、`hooks.go`、`manager.go`、`parser.go`、`registry.go` | goja 引擎与沙箱路径校验、空 `console`、宽参数合并、`preHook`/`postHook`/`handler` 生命周期、命令三注册表 |
| Beacon HTTP 监听器 | `extenders/beacon_listener_http/config.yaml`、`ax_config.axs`、`pl_main.go`、`pl_transport.go` | 默认 UI 值（443、`X-Beacon-Id`、URI/UA 列表、随机密钥）、URI/密钥校验、路由与 TLS1.0 下限、请求匹配、心跳解析、模板替换 |
| Beacon Agent（Go 插件） | `extenders/beacon_agent/config.yaml`、`ax_config.axs`、`Makefile`、`pl_main.go`、`pl_packer.go`、`pl_utils.go` | 水印 `be4c0149`、`multi_listeners: false`、构建参数、`GenerateProfiles` 配置加密与外层打包、`CreateCommand`/`CreateAgent`/`PackTasks`/`ProcessData`、`PackArray` 小端与 `Parse*` 大端差异、`RC4Crypt` 与 `decompressZlibData` 5 字节帧头条件解压、时长与工作窗口解析、内置命令注册与 `shell`/`powershell`/`interact` 的 `setPreHook` 示例 |
| Beacon Agent（C++ 载荷） | `src_beacon/beacon/` 下 `Packer.cpp`、`AgentConfig.cpp`、`Agent.cpp`、`AgentInfo.cpp`、`ConnectorHTTP.cpp`、`MainAgent.cpp`、`Crypt.cpp`、`WaitMask.cpp`、`Connector.h` | 大端打包/小端解包、RC4 双层密钥、`SessionKey` 生成、flag 位域、工作窗口、wininet 请求与证书忽略标志、页面偏移切片、主循环与 `hasOutput` 跳睡、PR #379 后的抖动单位 |
| Gopher 对照 | `extenders/gopher_agent/config.yaml`、`pl_main.go`、`src_gopher/main.go`、`src_gopher/utils/crypt.go`、`extenders/gopher_listener_tcp/config.yaml`、`pl_transport.go` | 水印 `904e5493`、mTLS 配置、4 字节大端帧、AES-GCM nonce 前置、MessagePack 编码、同步推送主循环对照 |
| 操作端 GUI | `AdaptixClient/CMakeLists.txt`、`Headers/main.h`、`Source/Agent/Agent.cpp`、`Source/Client/Requestor.cpp` | Qt6/C++23 构建、`SMALL_VERSION "v1.2"`、登录请求字段、`a_*` 同步字段映射与 `Mark` 状态显示 |

## 排除范围

- **二进制与构建产物**：`src_beacon/files/stub.x64.bin`、`stub.x86.bin` 等编译桩，`.so`、`.o`、`.exe`、图片与图标，以及编译后才生成的 `agent_beacon.so` 等 Go 插件均未复制。本库不提交可执行载荷或编译产物。
- **大体量第三方与生成依赖**：Beacon C++ 侧内嵌的 `miniz.cpp`（zlib 压缩第三方实现）、`ntdll.h` 等大型头文件，以及 Qt 第三方子模块（`Libs/kddockwidgets`、`Libs/qlementine`、`Libs/Konsole`）未复制；`ProcessData` 的解压调用在正文说明其行为边界。
- **其余未逐行引用的模块源码**：`beacon_listener_{tcp,smb,dns}` 的 `pl_*.go`、`Commander.cpp`、`Downloader.cpp`、隧道/Pivot/BOF 实现细节未归档；`go.mod` 引入的外部接口包 `github.com/Adaptix-Framework/axc2 v1.2.0` 属于另一独立模块，不在本仓库内，仅在正文中说明接口边界。
- **证书、私钥、运行时数据库**：`server.rsa.crt`、`server.rsa.key` 与运行时生成的 `data/` 目录均不属于源码，未复制；`.git` 与 CI 工作流未复制。

## 校验与体量

- 在 `上游原文/` 目录下执行 `sha256sum -c SHA256SUMS.txt`（Git for Windows 自带 GNU coreutils 或 Linux/macOS `sha256sum` 均可）。
- `SHA256SUMS.txt` 使用 LF 换行与两个空格分隔符，路径形如 `AdaptixC2/AdaptixServer/...`（正斜杠，相对 `上游原文/`），共 58 条；已用 GNU `sha256sum -c` 复验 **58/58 OK**，并用 `git check-ignore` 确认 58 个上游文件均未被 `.gitignore` 忽略。
- 58 个上游文件合计 539,145 字节；单文件最大为 `AdaptixC2/AdaptixServer/extenders/beacon_agent/pl_main.go`（70,795 字节），远低于 5 MB 上限。
- 全部文件仅作静态保存与阅读，未编译、未加载 `.so` 插件、未启动服务端/监听器/载荷。

<!-- kb-navigation:start -->

- [AdaptixC2/](AdaptixC2/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
