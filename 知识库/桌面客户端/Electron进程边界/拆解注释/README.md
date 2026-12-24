# 拆解注释索引

本目录收 5 篇逐段注释，均为静态阅读 `electron/electron` 固定源码所得，未编译、未运行 Electron、未执行任何载荷。代码块保留上游原文（节选），`//` 后中文为本库补写注释；行号均指下列固定提交中的原文件行号，不是本目录文件的页内行号。

固定上游：`https://github.com/electron/electron`，标签 `v45.8.2`，提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8`，许可 MIT。对应原文位于 [`../上游原文/electron/`](../上游原文/README.md)。

## 注释篇目与原文件对照

| 序号 | 注释文件 | 原文件（上游路径） | 覆盖行范围 | 主题 |
| --- | --- | --- | --- | --- |
| 01 | [01-contextBridge暴露与参数代理注释.md](01-contextBridge暴露与参数代理注释.md) | `shell/renderer/api/electron_api_context_bridge.cc` | L36-98、L161-240、L243-353、L378-471、L497-630、L632-737、L741-774、L1145-1186（节选） | 特性开关与递归上限、`DeepFreeze`、入口剪枝与类型分派、Promise 桥接、数组/DOM/可克隆对象、`ProxyFunctionWrapper`、`CreateProxyForAPI`、`ExposeAPI` 写入流程与前提 |
| 02 | [02-ipcMain与IPC派发注释.md](02-ipcMain与IPC派发注释.md) | `lib/browser/api/ipc-main.ts`、`lib/browser/ipc-main-impl.ts`、`lib/browser/ipc-dispatch.ts`、`lib/browser/ipc-main-internal.ts`、`lib/common/ipc-messages.ts`、`lib/browser/rpc-server.ts`、`shell/common/api/api.mojom`、`shell/browser/api/electron_api_ipc_dispatch.cc` | TS L1-5、L1-35、L1-7、L1-3、L1-14、L1-14；mojom L100-128；C++ L34-45、L121-142、L144-220、L224-380、L382-469、L471-566、L577-658、L660-755、L759-874、L880-909 | `ipcMain` 注册表、`handle` 校验、引导脚本与 `ipcMainInternal`、内部通道常量、`ipcMainInternal` 上两条内部通道处理器（`BROWSER_GET_PROCESS_MEMORY_INFO`/`BROWSER_PRELOAD_ERROR`）、`ElectronApiIPC` 接口、参数展开、`returnValue`/`reply`、invoke 应答与错误字符串化、投递顺序、`postMessage`、Service Worker 派发 |
| 03 | [03-ipcRenderer与结构化克隆注释.md](03-ipcRenderer与结构化克隆注释.md) | `lib/renderer/api/ipc-renderer.ts`、`shell/renderer/api/electron_api_ipc_renderer.cc`、`shell/common/api/api.mojom` | TS L1-3；C++ L66-212、L214-263、L265-309、L311-354、L356-429、L431-458、L461-519、L521-529；mojom L35-40、L100-128 | `IPCRenderFrame`/`IPCServiceWorker` 传输、Mojo 消息与 `SerializedValue`、序列化失败位置、`sendSync` 阻塞、`postMessage` 的 transfer、方法解包、`UnwrapInvokeResult` 错误前缀、原型方法不可枚举 |
| 04 | [04-senderFrame与origin注释.md](04-senderFrame与origin注释.md) | `shell/browser/api/electron_api_ipc_event.cc`、`shell/browser/api/electron_api_web_frame_main.cc`、`docs/tutorial/security.md`、`docs/api/web-frame-main.md` | 事件 L88-105、L132-205、L222-352、L369-378；帧 L75-94、L122-160、L178-266、L268-277、L653-663、L800-848；文档 L730-765、L248-285 | 事件字段创建时取值、`senderFrame` 每次读取重新解析与空帧警告、`WebFrameMain` 两套弱索引、`origin` 与 `url` 差异、官方 `senderFrame` 校验示例 |
| 05 | [05-沙箱预加载与模块白名单注释.md](05-沙箱预加载与模块白名单注释.md) | `shell/renderer/electron_sandboxed_renderer_client.cc`、`shell/renderer/preload_environment.cc`、`shell/renderer/renderer_client_base.cc`、`shell/renderer/renderer_client_base.h`、`docs/tutorial/sandbox.md`、`shell/common/api/api.mojom`、`lib/common/ipc-messages.ts`、`lib/browser/rpc-server.ts` | 客户端 L46-78、L98-161、L163-179、L181-223；环境 L29-51、L57-88、L93-115、L120-150、L173-187、L191-207、L209-244、L246-308；基类 L157-172、L241-253、L422-442、L675-693 与头文件 L104-110；文档 L45-70；mojom L10-33；常量 L1-14；内部通道处理器 L1-14 | 沙箱 preload 装配、`<webview>` 注入、`ShouldLoadPreload`/`IsWebViewFrame` 判定与 `DidClearWindowObject`、7 个模块白名单与懒加载、受限 `require`、内部通道 `BROWSER_PRELOAD_ERROR`/`BROWSER_GET_PROCESS_MEMORY_INFO` 及其 `ipcMainInternal` 处理器、`RendererStartupData`/`PreloadScriptData`、`process` 构造与测试开关、脚本执行与错误上报、Service Worker preload |

## 与 `机制与源码拆解.md` 的对应

- 第 2 章（进程模型与边界）、第 3 章（`contextBridge`）：对应 01、05。
- 第 4 章（主进程派发与 `ipcMain`）：对应 02。
- 第 5 章（渲染端 `ipcRenderer` 与数据克隆）：对应 03。
- 第 6 章（发送方身份与 `senderFrame`）：对应 04。
- 第 7 章（沙箱与 preload）：对应 05。

## 复验方法

1. 在仓库根执行 `git -C <repo> show 829b69e8cb3579771a0412e5ba35f46aabc55de8:<上游路径>` 与 `上游原文/electron/<上游路径>` 比对，或使用 `上游原文/SHA256SUMS.txt` 校验文件未被改动。
2. 本目录代码块是节选，含省略号与排版调整（02 中 `ReplyWhenSettled` 等处以 `...` 代替完整实现，03 中一处链式调用按同义排版并已注明），逐行核对以 `上游原文` 为准。
3. 注释中的行为判断仅来自代码阅读；涉及运行时表现（控制台文案、警告次数、微任务顺序）未实测，已在各处标注为“按代码”“实现上”或“未验证”。

<!-- kb-navigation:start -->

- [01-contextBridge暴露与参数代理注释.md](01-contextBridge暴露与参数代理注释.md)
- [02-ipcMain与IPC派发注释.md](02-ipcMain与IPC派发注释.md)
- [03-ipcRenderer与结构化克隆注释.md](03-ipcRenderer与结构化克隆注释.md)
- [04-senderFrame与origin注释.md](04-senderFrame与origin注释.md)
- [05-沙箱预加载与模块白名单注释.md](05-沙箱预加载与模块白名单注释.md)

<!-- kb-navigation:end -->
