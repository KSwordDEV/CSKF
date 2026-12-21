# Electron（electron/electron）与 SigmaHQ 检测规则（仅引用）

本说明对应专题 [Electron 与桌面 IPC](../../../桌面客户端/Electron进程边界/README.md)，记录该专题归档的上游来源、许可依据、未复制全文的来源及已知缺口。取得日期均为 2026-12-21。

## 一、已归档并复制选定文件的来源

| 上游 | 发布者 | 固定提交 | 许可 | 归档目录 | 选定范围 |
| --- | --- | --- | --- | --- | --- |
| <https://github.com/electron/electron>（标签 `v45.8.2`） | Electron 项目 / OpenJS Foundation 及贡献者 | `829b69e8cb3579771a0412e5ba35f46aabc55de8` | MIT，`LICENSE` 原文已保留（`Copyright (c) Electron contributors`、`Copyright (c) 2013-2020 GitHub Inc.`）；所选源文件头另有 Slack 2019、GitHub 2013/2016、Anthropic 2026 等版权行，均沿用 MIT | [上游原文/electron](../../../桌面客户端/Electron进程边界/上游原文/README.md)（文件位于 `上游原文/electron/`） | 共 21 个文件：`LICENSE`；教程文档 `docs/tutorial/{security,context-isolation,ipc,sandbox}.md`；API 文档 `docs/api/{ipc-main,ipc-renderer,context-bridge,web-frame-main}.md`；JS 层 `lib/browser/api/ipc-main.ts`、`lib/browser/ipc-main-impl.ts`、`lib/browser/api/web-frame-main.ts`、`lib/renderer/api/context-bridge.ts`、`lib/renderer/api/ipc-renderer.ts`；浏览器进程 C++ `shell/browser/api/{electron_api_ipc_dispatch,electron_api_ipc_event,electron_api_web_frame_main}.cc`；渲染进程 C++ `shell/renderer/api/{electron_api_context_bridge,electron_api_ipc_renderer}.cc`、`shell/renderer/{electron_sandboxed_renderer_client,preload_environment}.cc` |

说明：

- 选取原则：只取与进程边界、`contextBridge`、`ipcMain` 派发、`ipcRenderer` 绑定、`WebFrameMain` 事件字段、沙箱 preload 环境直接相关的文档、JS 与 C++ 文件；未保存 Electron 全仓、`testing/`、`spec/`、`patches/`、`third_party/`、构建配置、运行时二进制与示例 ASAR。
- 原文按仓库相对路径存放于 `上游原文/electron/`，文件头版权与 `LICENSE` 未改动；本库的中文注释与说明全部另页写在 `机制与源码拆解.md`、`拆解注释/*.md` 中，不改动上游文件。
- `v45.8.2` 的选择理由：该版本 IPC 派发已由 C++ `electron_api_ipc_dispatch.cc` 实现，preload 环境也已重构为 `preload_environment.cc`，与库内旧页面快照及常见旧版资料（以 JS `rpc-server.ts` 为中心的调用链）存在结构差异；固定此提交后，专题中所有行号与机制描述均以其为准。

## 二、仅登记来源、未复制全文的来源

| 上游 | 固定提交/版本 | 未复制原因 | 库内处理 |
| --- | --- | --- | --- |
| SigmaHQ `rules/windows/process_creation/proc_creation_win_susp_electron_execution_proxy.yml`（ID `378a05d8-963c-46c9-bcce-13c7657eac99`） | SigmaHQ/sigma `master`（2026-12-21 访问，未固定提交） | 该规则不属于 Electron 仓库；按任务约束，本专题上游原文只归档固定提交的 Electron 文件 | 在 [检测映射](../../../桌面客户端/Electron进程边界/检测映射.md) 第 4 节列出规则 ID、作者、日期、逻辑摘要与链接，并注明未归档 |
| SigmaHQ `proc_creation_win_susp_electron_app_children.yml`（ID `f26eb764-fd89-464b-85e2-dc4a8e6e77b8`） | 同上 | 同上 | 同上 |
| SigmaHQ `proc_creation_win_squirrel_download.yml`（ID `1e75c1cc-c5d4-42aa-ac3d-91b0b68b3b4c`） | 同上 | 同上 | 同上 |
| [Electron 安全指南](../../引用原文/Electron安全指南/原文正文.md) | 库内既存页面快照 | 库内已有，不重复复制 | 专题 README 与 `机制与源码拆解.md` 以相对链接引用 |
| [Electron 上下文隔离](../../引用原文/Electron上下文隔离/可读原文.md) | 库内既存页面快照 | 同上 | 同上 |
| `electron/electron` 的 `lib/browser/ipc-dispatch.ts`、`lib/common/ipc-utils.ts`、`shell/common/api/api.mojom`、`shell/browser/api/electron_api_ipc_handler_impl.cc` | `v45.8.2` 同提交 | 本次抓取时 GitHub 连接多次中断，未能取得这 4 个文件（未复制失败重试或改用其它版本替代） | 正文仅按已被选取文件中的引用关系描述其存在与作用，不提供行号与逐段注释；列为缺口 |
| 其它公开安全资料（`ms-officecmd` RCE、LOLBAS Teams/Msedge/msedgewebview2、MalFuzzer “one Electron to rule them all”、Quasar Electron、`chromium content_switches.cc`） | Sigma 规则 `references` 中列出，未逐一取得原文 | 仅作为线索，不作为本专题机制结论的直接依据 | 仅登记于本说明与检测映射的规则摘要中，未复制正文 |

## 三、取得方式与校验

- Electron 文件通过 GitHub 原始文件接口按固定提交下载（PowerShell `Invoke-WebRequest` 与 `web_fetch`），逐一核对与提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8` 对应；未克隆全仓、未检出历史。取得日期 2026-12-21。
- 归档目录 `上游原文/` 下 `SHA256SUMS.txt` 列出 21 个上游文件（不含 `上游原文/README.md` 与校验文件自身）的 SHA-256，路径相对 `上游原文/`；生成后用 Python 重新计算并逐项比较，21 个文件全部一致，0 个不匹配。
- 体量：21 个上游文件合计 279,693 字节，单文件最大 `electron/shell/renderer/api/electron_api_context_bridge.cc`（49,843 字节），均小于 5 MB。
- SigmaHQ 三条规则全文在 2026-12-21 通过 `raw.githubusercontent.com/SigmaHQ/sigma/master/rules/windows/process_creation/` 读取，仅用于核对规则 ID、作者、日期、检测选择项与误报说明，未转存为库内文件；SigmaHQ `master` 分支不固定，后续以该仓库当时版本为准。
- 临时文件（扁平下载副本）位于 `work/20261221-electron-ipc/electron-ipc/`，交付前仅保留 `handoff.md`，清单与结果见 `work/20261221-electron-ipc/electron-ipc/handoff.md`；该路径不在知识库正文中建立链接。

## 四、未执行声明

本专题全部内容为静态阅读、源码文本分析、公开文档核对与 SHA-256 校验。没有安装、编译或启动 Electron，没有构建或加载任何 preload 脚本、ASAR 包或 Electron 应用，没有运行 Sigma/YARA/Suricata 规则、没有在 Windows 主机配置 Sysmon/ETW 或测试端口与进程；`检测映射.md` 中的观测点、判据与验证步骤是依据固定源码与公开文档推理的设计，不是实测结果。所引用的 SigmaHQ 规则未在本库转换为具体后端查询，也未验证命中效果。

## 五、已知缺口

- 未取得 `lib/browser/ipc-dispatch.ts`、`lib/common/ipc-utils.ts`、`shell/common/api/api.mojom`、`shell/browser/api/electron_api_ipc_handler_impl.cc`：因此 `ipcMainInternal` 对 `BROWSER_PRELOAD_ERROR`/`BROWSER_GET_PROCESS_MEMORY_INFO` 的最终呈现文案、`handle` 注册表的 `mojom` 传输接口、`ipc-dispatch` 的初始化细节只能依据引用关系与已读源码推断，未逐行核对。
- `RendererClientBase::ShouldLoadPreload` 的实现不在已归档文件中，子帧 preload 加载条件仅按 `DidCreateScriptContext` 的调用点与注释描述。
- 所有行为判断未在运行中的 Electron 应用上验证：控制台文案、警告次数、`senderFrame` 在异步边界后的实际取值、微任务顺序、`postMessage` 对不同可转移对象的实际报错、`--unsafely-expose-electron-internals-for-testing` 的实际效果均未实测。
- Electron 历史版本与平台的逐版差异未系统核对：专题只在涉及默认值变化时引用官方文档中的版本说明（如 `contextIsolation` 自 Electron 12 默认开启、`sandbox` 自 20 默认启用等，依据所归档文档原文），未对旧版本源码逐版比较。
- 既有页面快照 `引用原文/Electron安全指南/` 与 `引用原文/Electron上下文隔离/` 的原始抓取日期与所对应的 Electron 文档版本未在本专题重新核对，仅按库内既存文件链接使用。
- 检测映射中的 Windows 事件字段（Sysmon 1/3/7/8/10/11/22、4688）、CDP 本地端口可见性与 tracing 输出格式未在目标环境核对；SigmaHQ 三条规则在 `master` 上的后续修改、YARA 与 Suricata 方向未形成可部署规则。
