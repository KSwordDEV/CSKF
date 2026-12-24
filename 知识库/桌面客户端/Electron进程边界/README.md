# Electron 与桌面 IPC

本专题拆解 Electron 的进程与上下文边界：主进程（Browser Process）、渲染进程（Renderer）、隔离世界中的 preload、沙箱预加载环境，以及 `contextBridge`、`ipcMain`、`ipcRenderer` 和 `WebFrameMain` 之间的消息与对象传递。内容固定到 `electron/electron` 标签 `v45.8.2`（提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`），所有行号均指该提交原文。文档、源码摘录与中文注释分开保存；未在本机启动 Electron、加载 preload、发送 IPC 消息或运行检测规则。

## 目录

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：进程模型、IPC 调用链、contextBridge 代理规则、senderFrame 与 origin 校验、沙箱预加载、版本差异、失败条件与常见误解 |
| [拆解注释/README.md](拆解注释/README.md) | 五篇逐段中文注释的索引、原文对应表与行号范围 |
| [拆解注释/01-contextBridge暴露与参数代理注释.md](拆解注释/01-contextBridge暴露与参数代理注释.md) | `electron_api_context_bridge.cc`：DeepFreeze、函数代理、Promise/对象/数组转换与 `exposeInMainWorld` |
| [拆解注释/02-ipcMain与IPC派发注释.md](拆解注释/02-ipcMain与IPC派发注释.md) | `ipc-main-impl.ts` 与 `electron_api_ipc_dispatch.cc`：处理器注册、消息投递顺序、invoke 回复与 Microtask 队列 |
| [拆解注释/03-ipcRenderer与结构化克隆注释.md](拆解注释/03-ipcRenderer与结构化克隆注释.md) | `ipc-renderer.ts` 与 `electron_api_ipc_renderer.cc`：send/invoke/sendSync/postMessage、序列化、Promise 解包与错误前缀 |
| [拆解注释/04-senderFrame与origin注释.md](拆解注释/04-senderFrame与origin注释.md) | `electron_api_ipc_event.cc`、`electron_api_web_frame_main.cc` 与安全指南：senderFrame/sender、FrameTreeNode 生命周期、origin 与 URL 差异 |
| [拆解注释/05-沙箱预加载与模块白名单注释.md](拆解注释/05-沙箱预加载与模块白名单注释.md) | `electron_sandboxed_renderer_client.cc` 与 `preload_environment.cc`：预加载注入时机、受限 `require`、进程对象与错误上报 |
| [检测映射.md](检测映射.md) | 进程、模块、网络与应用内观测点，判据，Sigma/YARA/Suricata 方向，盲区与验证方法 |
| [上游原文/README.md](上游原文/README.md) | 固定提交、许可、选取与排除范围、校验方式 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 上游文件 SHA-256 清单 |
| [Electron：preload 只暴露一个固定 IPC 能力.md](Electron：preload%20只暴露一个固定%20IPC%20能力.md) | 既有短卡：`contextBridge` 只暴露单一固定通道 |
| [Electron：主进程同时校验 IPC 窗口、主框架与来源.md](Electron：主进程同时校验%20IPC%20窗口、主框架与来源.md) | 既有短卡：窗口、顶层框架与 origin 三项校验 |
| [Electron：IPC 订阅只把校验后的数值交给页面回调.md](Electron：IPC%20订阅只把校验后的数值交给页面回调.md) | 既有短卡：订阅回调不向页面传 `event` 对象 |
| [来源说明](../../参考资料/来源说明/红队与对抗/Electron与桌面IPC.md) | 已归档来源、许可依据、未执行声明与已知缺口 |

## 阅读顺序

1. 先读 [机制与源码拆解.md](机制与源码拆解.md) 第 1～2 节，建立主进程、渲染进程、preload 与主世界的关系，以及一次 `send`/`invoke` 的完整调用链。
2. 按 [拆解注释/README.md](拆解注释/README.md) 的对应表读第 01、02、03 篇，对照 `contextBridge` 拷贝/代理规则与 `ipcMain` 处理器匹配顺序。
3. 读第 04 篇和主文第 5 节，区分 `event.sender`、`event.senderFrame`、`frame.origin` 与 `frame.url`，并核对跨源导航和 frame 销毁时的行为。
4. 读第 05 篇和主文第 4 节，确认沙箱渲染进程没有 Node.js 环境时，preload 的受限 `require`、进程对象与 IPC 边界。
5. 读 [检测映射.md](检测映射.md)，把进程命令行、ASAR/资源目录、调试端口和应用内可观测点对应到日志字段；需要复核原文时查 [上游原文/README.md](上游原文/README.md)。

## 证据状态

- **静态阅读与源码分析**：上游文档、C++ 与 TypeScript 源码均按固定提交取得并保留原始字节，SHA-256 清单已核对。所有函数、分支和行号描述来自静态阅读。
- **未执行**：未安装或启动 Electron，未加载 preload、创建 BrowserWindow、发送 IPC 消息或开启远程调试端口；未运行 Sigma、YARA、Suricata 规则或 `sigma check`。
- **未实测**：检测映射中的日志字段、默认端口和规则命中效果需在隔离环境核对；文中标注“方向”的规则片段不是已发布规则。

## 来源与许可

| 来源 | 固定版本 | 许可 | 库内位置 |
| --- | --- | --- | --- |
| [electron/electron](https://github.com/electron/electron) | 标签 `v45.8.2`，提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8` | MIT（`LICENSE` 随附） | [上游原文/electron](上游原文/electron/LICENSE) 下 28 个文档与源码文件 |
| [electron/electron 文档页面快照](https://www.electronjs.org/docs/latest/tutorial/security) | 2026-12-20 页面快照，无固定提交 | MIT | [Electron 安全指南](../../参考资料/引用原文/Electron安全指南/原文正文.md)、[Electron 上下文隔离](../../参考资料/引用原文/Electron上下文隔离/可读原文.md) |
| 本库补写的机制文、注释与检测映射 | 本项目 | MIT | 本目录各 Markdown 文件 |

上游版权头保留原样，包括 `Copyright (c) 2019 Slack Technologies, Inc.`、`Copyright (c) 2013/2016 GitHub, Inc.`、`Copyright (c) 2026 Anthropic, PBC.` 与 Electron 贡献者声明。取得日期均为 2026-12-21（固定提交原文）。

## 相邻目录

- 上级：[桌面客户端](../README.md)
- 既有页面快照：[Electron 安全指南](../../参考资料/引用原文/Electron安全指南/README.md)、[Electron 上下文隔离](../../参考资料/引用原文/Electron上下文隔离/README.md)
- 来源登记：[Electron：IPC sender、contextBridge 与回调事件隔离](../../参考资料/来源说明/Electron：IPC%20sender、contextBridge%20与回调事件隔离.md)
- 检测规则与日志：[Sigma 规则](../../检测响应/Sigma规则/README.md)、[YARA 文件规则](../../检测响应/YARA文件规则/README.md)、[Sysmon 日志采集](../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../检测响应/Windows日志分析/README.md)

## 出处

- 上游仓库：<https://github.com/electron/electron>，标签 `v45.8.2`，提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`，取得日期 2026-12-21，许可 MIT。
- 选取文件与原文对应：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 本页为项目自行补写，许可 MIT。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [Electron：IPC 订阅只把校验后的数值交给页面回调.md](Electron：IPC%20订阅只把校验后的数值交给页面回调.md)
- [Electron：preload 只暴露一个固定 IPC 能力.md](Electron：preload%20只暴露一个固定%20IPC%20能力.md)
- [Electron：主进程同时校验 IPC 窗口、主框架与来源.md](Electron：主进程同时校验%20IPC%20窗口、主框架与来源.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
