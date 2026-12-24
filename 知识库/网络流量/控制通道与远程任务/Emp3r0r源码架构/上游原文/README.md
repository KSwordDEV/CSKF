# 上游原文：jm33-m0/emp3r0r（Emp3r0r 源码架构拆解）

本目录保存从 jm33-m0/emp3r0r 固定标签 `v5.16.3` 中选定的 Go/C 源码、文档片段与许可文件，未修改任何字节，用于支撑本专题的静态阅读与行号引用。`emp3r0r/SHA256SUMS.txt` 给出 41 个归档文件的 SHA-256（路径相对本目录，格式同 Sliver 专题）。

## 来源与版本

| 项目 | 内容 |
| --- | --- |
| 上游仓库 | https://github.com/jm33-m0/emp3r0r |
| 发布者 | jm33-m0（emp3r0r 项目） |
| 固定标签 | `v5.16.3`（`git clone --depth 1 --branch v5.16.3` 取得） |
| 固定提交 | `85101e15c8623e6f871ff80c74c9f3ce0a1a68aa`（2026-12-21，提交说明 `chore(v5): release 5.16.3 (#667)`） |
| 版本 | 5.16.3 |
| 许可 | GPL-3.0（许可全文见 `emp3r0r/LICENSE`；目录内 Go/C 文件保留各自版权头，`core/lib/memmod/` 含 MIT 来源文件头） |
| 取得日期 | 2026-12-24 |
| 取得方式 | `git clone --depth 1 --branch v5.16.3 https://github.com/jm33-m0/emp3r0r <临时目录>` 后按路径原样复制，未改动文件内容 |
| 父级专题说明 | `../Sliver源码架构/` 仅作结构参照，本目录不复制 Sliver 内容 |

`RED-C2X-HANDOFF.md` 登记的主分支最新提交为 `bc0636028cb9fe8f9a8dadeffc9af8845061b8cd`（2026-12-22），本专题按任务要求优先固定 tag `v5.16.3`，实际取到提交 `85101e15c8623e6f871ff80c74c9f3ce0a1a68aa`（与 HANDOFF 中“版本 5.16.3（提交 `85101e15…`）”一致）。

## 选取范围

共 41 个文件（不含本 README 与 `emp3r0r/SHA256SUMS.txt`），合计 406,518 字节，全部位于 `emp3r0r/` 下，保留上游相对路径：

| 领域 | 已归档文件 |
| --- | --- |
| 许可与文档 | `LICENSE`；`docs/CUSTOM_C2.md` |
| 协议与配置定义 | `core/internal/def/{config,modules,agent,opsec}.go` |
| Go 传输层 | `core/internal/transport/{c2channel_http,c2channel_quic,malleable,keyexchange,utls,ech,gossip,mesh_transport,smb_pipe_windows}.go` |
| CC 服务端 | `core/internal/cc/server/{server_main,dispatcher,handler_checkin,bridge}.go` |
| Go 植入体传输流程 | `core/internal/agent/base/c2transport/{poll,session_key,file_transfer}.go` |
| C 植入体 | `core/c_agent/src/core/{agent,secureconn,messages,crypto}.c`；`core/c_agent/src/transport/http_poll.c` |
| Linux stager / 睡眠掩码接口 | `core/modules/stager_linux/mask.h` |
| 内存加载器（小文件） | `core/lib/memmod/{README.md,export.go}`；`core/lib/memmod/memmod_elf_amd64.s`、`memmod_elf_arm64.s`；`core/lib/memmod/{memmod_elf_dynapi_linux,memmod_elf_linux_dlresolve,memmod_linux_cacheflush_arm64,memmod_linux_call,memmod_linux_call_asm,memmod_unsupported,memmod_windows_64,memmod_windows_32}.go`；`core/lib/memdeps/README.md` |

HANDOFF 第 567 行建议清单中的 28 个路径在 `v5.16.3` 全部存在，无缺失项；`core/lib/memmod` 按其“下小文件”说明择取 12 个代表文件（README、导出符号辅助、ELF/Windows 架构与调用辅助），未复制 56 KB 的 `memmod_elf_linux.go` 与 28 KB 的 `memmod_windows.go` 等大文件，正文只引用其函数签名与包说明。另归档 `core/lib/memdeps/README.md` 以闭合 `memmod/README.md` 的跨页说明。

## 排除范围与未归档项

- 未归档 `vendor/`、第三方 BOF/BOF 集合（如 `core/modules/C2-Tool-Collection/`、`CS-Situational-Awareness-BOF/`、`Kerbeus-BOF/`、`Remote-OPs/`、`RVVM` 相关第三方源码）、测试文件、构建脚本、`docs/` 其余文档与 `core/lib/syscall`、`core/internal/cc/server` 其余操作端/代理/会话实现。
- 未编译、未运行任何服务端、bridge、Go 或 C 植入体、stager 或 memmod 依赖，所有结论均为静态文本阅读。
- 未做运行验证，因此 QUIC 混淆、sleep mask、uTLS/ECH 与 bridge IPC 的实际封包和内存行为仅按源码描述。

## 校验

`emp3r0r/SHA256SUMS.txt` 每行为 `<64位小写hex><两个空格><相对本目录路径>`（路径以 `emp3r0r/` 开头），由 Python `hashlib.sha256` 生成；复验 41/41 一致、0 不一致、0 未登记文件（归档目录共 42 个文件 = 41 个上游文件 + `SHA256SUMS.txt`）。

## 许可与使用边界

归档为 GPL-3.0 许可的未修改原文，保留 `emp3r0r/LICENSE` 与各文件版权声明；`core/lib/memmod/` 中带 SPDX MIT 头的文件沿用上游双重/来源声明。二次分发或衍生作品须遵守原许可（提供对应源码、保留声明、标注修改）。材料仅用于授权的红队演练、检测工程与防御学习。

<!-- kb-navigation:start -->

- [emp3r0r/](emp3r0r/)
- [emp3r0r/SHA256SUMS.txt](emp3r0r/SHA256SUMS.txt)

<!-- kb-navigation:end -->
