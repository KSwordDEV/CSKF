# 上游原文：BishopFox/sliver（Sliver 源码架构拆解修订）

本目录保存从 BishopFox/sliver 固定提交中选定的 Go 源码、protobuf 定义与许可文件，未修改任何字节，用于支撑本专题的静态阅读与行号引用。目录内同时给出 `SHA256SUMS.txt`（63 个文件的 SHA-256）。

## 来源与版本

| 项目 | 内容 |
| --- | --- |
| 上游仓库 | https://github.com/BishopFox/sliver |
| 发布者 | BishopFox（Sliver 项目） |
| 固定提交 | `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` |
| 标签/版本 | 未取标签；取得时上游 `HEAD` 与该提交一致（与父级专题 `../Sliver/` 归档为同一提交） |
| 许可 | GPL-3.0（SPDX：`GPL-3.0-or-later`；源码文件头为 “GNU General Public License … version 3 … or (at your option) any later version”，README 徽章与第 33–35 行写 “License - GPLv3”）。许可全文见 `sliver/LICENSE` |
| 取得日期 | 2026-12-20 |
| 取得方式 | `git fetch --depth 1 --filter=blob:none origin 42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` + `git sparse-checkout`，再按路径 `git show <提交>:<路径>` 取原始字节 |
| 版权 | 各文件头保留 `Copyright (C) 2019 Bishop Fox` 及 GPLv3 声明 |

## 选取范围

共 63 个文件、1,469,645 字节（不含本 README 与 `SHA256SUMS.txt`），全部位于 `sliver/` 下，保留上游相对路径。

| 领域 | 已归档文件 |
| --- | --- |
| 许可与元数据 | `LICENSE`、`README.md`、`go.mod` |
| 服务端入口与核心 | `server/main.go`；`server/core/{core,connnection,sessions,jobs,events}.go` |
| 服务端处理器（implant 报文入口） | `server/handlers/{handlers,sessions,beacons}.go` |
| 服务端 gRPC/RPC | `server/rpc/{rpc,rpc-sessions,rpc-beacons,rpc-tasks,rpc-generate,rpc-c2profile,rpc-extensions,rpc-stager,rpc-wasm}.go` |
| 服务端生成器与构建 | `server/generate/{binaries,implants,profiles,srdi}.go`；`server/encoders/shellcode/shellcode.go` |
| 服务端日志与审计 | `server/log/{audit,log}.go` |
| 客户端入口与命令 | `client/main.go`；`client/command/generate/{generate,profiles}.go`；`client/command/sessions/{interactive,sessions}.go`；`client/command/extensions/extensions.go` |
| 客户端控制台与传输 | `client/console/{console,connection}.go`；`client/transport/mtls.go` |
| 植入体入口与运行器 | `implant/sliver/main.go`；`implant/sliver/runner/runner.go`；`implant/sliver/taskrunner/task.go` |
| 植入体处理器 | `implant/sliver/handlers/{handlers,handlers_generic,rpc-handlers,rpc-handlers-generic,handlers_extensions,extensions-wasm}.go` |
| 植入体传输（session/beacon/连接） | `implant/sliver/transports/{transports,session,beacon,connection}.go` |
| 植入体传输（具体协议） | `implant/sliver/transports/mtls/mtls.go`；`implant/sliver/transports/httpclient/{httpclient,gohttp}.go`；`implant/sliver/transports/dnsclient/dnsclient.go`；`implant/sliver/transports/wireguard/wireguard.go`；`implant/sliver/transports/pivotclients/namedpipe.go` |
| 植入体扩展机制 | `implant/sliver/extension/{extension,wasm,wasm_generic}.go` |
| 工具与资源 | `util/assets/garble.go` |
| protobuf | `protobuf/sliverpb/sliver.pb.go`；`protobuf/rpcpb/services.proto`；`protobuf/rpcpb/services_grpc.pb.go` |

## 排除范围与未归档项

- `server/c2/`（HTTP、DNS、mTLS、WireGuard、TCP stager 监听与 C2 profile 加载）、`server/configs/`、`server/transport/`、`server/encoders/encoders.go`、`client/assets/c2profiles.go`、`client/constants/constants.go`、`client/command/c2profiles/`、`protobuf/sliverpb/sliver.proto`、`protobuf/commonpb/common.proto`、`protobuf/dnspb/dns.proto`、`docs/sliver-docs/` 全部文档与 `SECURITY.md` 已归档在上级目录的 `../Sliver/`（同一提交），本专题不重复复制，正文以 `../Sliver/...` 相对链接引用。
- 未选 `vendor/`、`implant/sliver/assets/` 嵌入资源、`server/assets/`、`client/` 其余命令、测试文件、CI 与构建脚本。
- 仓库中**没有 QUIC 传输实现**（`quic` 仅出现在 `vendor/` 下）；Sliver 的传输只有 mTLS、WireGuard、HTTP(S)、DNS，以及 TCP stager 与 pivot 类通道，正文按此说明。
- 未编译、未运行任何二进制，未验证运行时行为。

## 校验

`SHA256SUMS.txt` 每行为 `<64位小写hex><两个空格><相对本目录路径>`（路径以 `sliver/` 开头），由 Python `hashlib.sha256` 生成，复验结果 63/63 一致、0 不一致、0 未登记文件。

## 许可与使用边界

归档为 GPLv3 许可的未修改原文，保留 `sliver/LICENSE` 与各文件版权声明；二次分发衍生作品须遵守 GPLv3（提供对应源码、保留声明、标注修改）。材料仅用于授权的红队演练、检测工程与防御学习。

<!-- kb-navigation:start -->

- [sliver/](sliver/README.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
