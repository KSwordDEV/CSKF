# 上游原文：electron/electron（v45.8.2）

本目录保存本专题所依据的 Electron 官方仓库原文副本，仅用于固定版本核对行号与机制，不含任何修改。所有文件按原仓库相对路径存放在 `electron/` 下，与 GitHub 上 `electron/electron` 提交 `829b69e8cb3579771a0412e5ba35f46aabc55de8` 中的同名文件逐字节一致。

## 来源与固定信息

| 项目 | 值 |
| --- | --- |
| 仓库 URL | https://github.com/electron/electron |
| 标签 | `v45.8.2` |
| 提交 | `829b69e8cb3579771a0412e5ba35f46aabc55de8` |
| 许可（SPDX） | `MIT`（原文见 [LICENSE](electron/LICENSE)） |
| 取得日期 | 2026-12-21 |
| 文件数 | 21（含 `LICENSE`） |
| 总字节 | 279,693 字节 |
| 单文件大小 | 均小于 5 MB（最大 49,843 字节，为 `shell/renderer/api/electron_api_context_bridge.cc`） |

原仓库 `LICENSE` 为 MIT 许可，版权行包含 `Copyright (c) Electron contributors` 与 `Copyright (c) 2013-2020 GitHub Inc.`（详见原文）；选取的源文件中另有 `Copyright (c) 2019 Slack Technologies, Inc.`（`electron_api_context_bridge.cc`）、`Copyright (c) 2013 GitHub, Inc.`（`electron_api_ipc_renderer.cc`）、`Copyright (c) 2016 GitHub, Inc.`（`electron_sandboxed_renderer_client.cc`）、`Copyright (c) 2026 Anthropic, PBC.`（`electron_api_ipc_dispatch.cc`、`electron_api_ipc_event.cc`、`preload_environment.cc`）等文件头，均沿用同一 MIT 许可，复制时未改动文件头。

## 选取范围

共选取 21 个文件，覆盖文档、JS 绑定层与 C++ 实现层：

| 类别 | 上游路径（相对 `electron/`） | 用途 |
| --- | --- | --- |
| 许可 | `LICENSE` | MIT 许可全文 |
| 教程文档 | `docs/tutorial/security.md`、`docs/tutorial/context-isolation.md`、`docs/tutorial/ipc.md`、`docs/tutorial/sandbox.md` | 官方安全基线、隔离默认值、IPC 教程与沙箱说明 |
| API 文档 | `docs/api/ipc-main.md`、`docs/api/ipc-renderer.md`、`docs/api/context-bridge.md`、`docs/api/web-frame-main.md` | `ipcMain`/`ipcRenderer`/`contextBridge`/`WebFrameMain` 的公开契约与投递顺序 |
| JS 层 | `lib/browser/api/ipc-main.ts`、`lib/browser/ipc-main-impl.ts`、`lib/browser/api/web-frame-main.ts`、`lib/renderer/api/context-bridge.ts`、`lib/renderer/api/ipc-renderer.ts` | 主进程 `ipcMain` 单例与实现、`WebFrameMain` 包装、渲染端 `contextBridge` 与 `ipcRenderer` 入口 |
| 浏览器进程 C++ | `shell/browser/api/electron_api_ipc_dispatch.cc`、`shell/browser/api/electron_api_ipc_event.cc`、`shell/browser/api/electron_api_web_frame_main.cc` | IPC 派发核心、事件对象字段、`WebFrameMain` 实现 |
| 渲染进程 C++ | `shell/renderer/api/electron_api_context_bridge.cc`、`shell/renderer/api/electron_api_ipc_renderer.cc`、`shell/renderer/electron_sandboxed_renderer_client.cc`、`shell/renderer/preload_environment.cc` | `contextBridge` 暴露与代理、`ipcRenderer` 绑定与序列化、沙箱 preload 环境 |

未选取的范围及原因：

- Electron 全仓源码、构建配置、`testing/`、`spec/`、`patches/`、`third_party/`：超出专题所需，且体积与数量不适合逐文件归档；
- `lib/browser/ipc-dispatch.ts`、`lib/common/ipc-utils.ts`、`shell/common/api/api.mojom`、`shell/browser/api/electron_api_ipc_handler_impl.cc` 等 IPC 周边文件：本次抓取时未成功取得（网络中断），因此 `机制与源码拆解.md` 与注释中对这些文件的描述只到“从引用关系可确认存在/作用”，不给出其行号与逐段注释；缺口记录于 `知识库/参考资料/来源说明/红队与对抗/Electron与桌面IPC.md` 与 `work/20261221-electron-ipc/electron-ipc/handoff.md`；
- Electron 运行时二进制、安装包、ASAR 打包示例：本库不归档二进制与运行时；
- 原有页面快照 `知识库/参考资料/引用原文/Electron安全指南/` 与 `知识库/参考资料/引用原文/Electron上下文隔离/` 已在库中，不在此重复复制，专题 README 以链接引用。

## 校验

`SHA256SUMS.txt` 为本目录全部 21 个文件（不含本 README 与 `SHA256SUMS.txt` 自身）的 SHA-256，路径相对本目录，每行格式为 `<sha256>  <相对路径>`（两空格分隔）。

复验方式（在 `上游原文/` 目录下）：

```text
# 有 sha256sum 的环境（Linux/macOS/Git Bash）
sha256sum -c SHA256SUMS.txt

# 仅 Python 的 Windows 环境
python -c "import hashlib,pathlib; root=pathlib.Path('.'); lines=[l.split('  ',1) for l in pathlib.Path('SHA256SUMS.txt').read_text(encoding='utf-8').splitlines()]; bad=[p for h,p in lines if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]; print(len(lines),'files; mismatches:',len(bad))"
```

本次生成后已用上述 Python 逻辑复验：21 个文件全部一致，0 个不匹配。上述校验为静态文件哈希比对，未执行任何仓库代码或 Electron 程序。

## 许可声明

`electron/` 下文件按 MIT 许可原样复制，许可与版权声明保留在各文件头及 `electron/LICENSE` 中；本库补写的注释与说明位于专题其他文件中，不在本目录内。若需再次分发，请同时保留 [LICENSE](electron/LICENSE) 与文件头版权声明。
