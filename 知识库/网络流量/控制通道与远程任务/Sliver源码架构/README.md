# Sliver 源码架构拆解

本专题在父级 `../Sliver/` 已归档的上游文档与 `server/c2/` 等源码基础上，补充归档 BishopFox/sliver 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` 的服务端入口、gRPC/RPC、处理器、生成器、客户端传输、植入体传输与扩展机制等 63 个源码文件（GPL-3.0，取得日期 2026-12-20），按“服务端 → 任务模型 → 传输 → 生成 → 扩展 → 审计”的顺序做静态阅读，并给出对应的检测观测点。全部内容为静态阅读与源码文本分析，未编译、未运行任何 Sliver 组件。上游来源与许可见 [来源说明](../../../参考资料/来源说明/红队与对抗/Sliver源码架构.md)，归档清单见 [上游原文/README.md](上游原文/README.md)。

## 目录表

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：server/client/implant 三层架构、gRPC/RPC 与 Envelope 任务模型、protobuf 消息、mTLS/HTTP(S)/DNS/WireGuard/session 与 beacon 循环、C2 profile、payload 生成与 stager、扩展机制（原生与 Wasm）、审计日志；逐段引用源码并注相对路径与行号 |
| [拆解注释/README.md](拆解注释/README.md) | 4 篇单点拆解注释的对应表与阅读顺序 |
| [拆解注释/任务模型与Envelope.md](拆解注释/任务模型与Envelope.md) | 从客户端 gRPC 调用到 Envelope 往返、beacon 任务队列的代码走读 |
| [拆解注释/传输层与信封编码.md](拆解注释/传输层与信封编码.md) | mTLS 信封签名与长度前缀、HTTP(S) 会话密钥交换、nonce 与编码器选择、DNS/WireGuard 入口 |
| [拆解注释/生成器与Stage构建.md](拆解注释/生成器与Stage构建.md) | `Generate`/`GenerateStage` 的配置推导、模板渲染、shellcode/shared-lib 构建与 RC4/AES/压缩/长度前缀变换 |
| [拆解注释/扩展机制与Wasm运行时.md](拆解注释/扩展机制与Wasm运行时.md) | 原生扩展单次加载锁、BOF 输出回传、Wazero Wasm 扩展的注册/执行与 WASI 管道 |
| [检测映射.md](检测映射.md) | 观测层次总表、关键观测点与判据、Sigma/YARA/Suricata 规则方向、盲区与规避面、静态验证方法、库内检测目录链接 |
| [上游原文/README.md](上游原文/README.md) | 上游仓库、固定提交、许可、取得日期、63 个选定文件的范围与排除说明、SHA256 校验结果 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 63 个上游文件的 SHA-256 清单（路径相对 `上游原文/`） |

## 阅读顺序

1. 先读 [上游原文/README.md](上游原文/README.md) 确认固定提交、许可与选取范围，再读 [机制与源码拆解.md](机制与源码拆解.md) 的前三节（三层架构、任务模型、protobuf）。
2. 读 [拆解注释/任务模型与Envelope.md](拆解注释/任务模型与Envelope.md)，对照 `server/rpc/rpc.go`、`server/core/sessions.go` 与 `implant/sliver/runner/runner.go` 的行号。
3. 读 [机制与源码拆解.md](机制与源码拆解.md) 的传输层与 C2 profile 部分，再读 [拆解注释/传输层与信封编码.md](拆解注释/传输层与信封编码.md)。
4. 读生成与 stager、扩展机制两节，配合 [拆解注释/生成器与Stage构建.md](拆解注释/生成器与Stage构建.md) 与 [拆解注释/扩展机制与Wasm运行时.md](拆解注释/扩展机制与Wasm运行时.md)。
5. 读 [机制与源码拆解.md](机制与源码拆解.md) 的审计日志一节，核对 [检测映射.md](检测映射.md) 的观测点与判据。
6. 需要查阅既有文档时再回到上级的 [Sliver 专题](../Sliver/README.md) 与 [控制通道与远程任务](../README.md)。

## 证据状态

- **未执行 / 静态阅读**：本专题所有源码结论来自归档文件的逐行阅读，未编译 sliver-server、sliver-client 或任何植入体，未运行 listener、stager、扩展或任何二进制。
- **行号**：正文与注释中的行号均相对 `上游原文/sliver/`，对固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` 成立；上游后续提交可能移动行号。
- **检测映射**：[检测映射.md](检测映射.md) 中的观测点、判据与规则方向是依据源码字段与公开协议语义推理的设计，未在实机或实验室验证。
- **校验**：`上游原文/SHA256SUMS.txt` 的 63 条记录已用 Python `hashlib.sha256` 全部复验一致（63/63，0 不一致）。

## 来源与许可

库内已有（同一提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，本专题不重复复制）：

- 上级目录 `../Sliver/`：`LICENSE`（GPLv3 全文）、`README.md`、`SECURITY.md`、`docs/sliver-docs/pages/docs/md/` 45 篇官方文档（含 `Architecture.md`、`Audit Log.md`、`Stagers.md`、`Traffic Encoders.md`、`HTTPS C2.md`、`DNS C2.md`、`mTLS C2.md`、`Wireguard C2.md`、`Aliases and Extensions.md`、`BOF and COFF Support.md` 等）、`tutorials/md/` 7 篇、`protobuf/sliverpb/sliver.proto`、`protobuf/commonpb/common.proto`、`protobuf/dnspb/dns.proto`，以及 `server/c2/*.go`、`server/configs/*.go`、`server/transport/mtls.go`、`server/encoders/encoders.go`、`client/assets/c2profiles.go`、`client/constants/constants.go` 等。

本专题新增归档（`上游原文/sliver/`，63 个文件、1,469,645 字节）：

| 上游 | commit | 许可 | 选取范围 |
| --- | --- | --- | --- |
| <https://github.com/BishopFox/sliver> | `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819` | GPL-3.0（SPDX：`GPL-3.0-or-later`） | `LICENSE`、`README.md`、`go.mod`；`server/main.go`、`server/core/`、`server/handlers/`、`server/rpc/`、`server/generate/`、`server/log/` 关键文件；`client/main.go`、`client/console/`、`client/transport/mtls.go`、`client/command/` 生成/会话/扩展命令；`implant/sliver/` 的入口、runner、taskrunner、handlers、transports（mTLS、HTTP、DNS、WireGuard、named pipe）、extension；`protobuf/sliverpb/sliver.pb.go`、`protobuf/rpcpb/services.proto`、`services_grpc.pb.go` |

仓库中**没有 QUIC 传输实现**（`quic` 仅出现在 `vendor/` 依赖内），Sliver 实际传输为 mTLS、WireGuard、HTTP(S)、DNS 与 TCP stager/pivot 通道。

## 使用边界

归档源码为 GPLv3 原文，保留 `sliver/LICENSE` 与各文件版权声明；二次分发或衍生作品须遵守 GPLv3。本专题内容仅用于授权的红队演练、检测工程与防御学习；不提供可执行文件、不指导未授权入侵，也不对任何检测规则给出“实测有效”的保证。

## 相邻目录

- 上级：[控制通道与远程任务](../README.md)
- 同域上游原文与导读：[Sliver](../Sliver/README.md)、[Caldera](../Caldera/)、[Stockpile](../Stockpile/)、[开源C2框架架构](../开源C2框架架构/)、[C2流量与协议特征](../C2流量与协议特征/)
- 父级导读：[Sliver架构与C2配置拆解](../Sliver架构与C2配置拆解.md)、[控制通道审计隔离与停止条件](../控制通道审计隔离与停止条件.md)
- 上游原文：[上游原文/README.md](上游原文/README.md)
- 来源登记：[Sliver源码架构.md](../../../参考资料/来源说明/红队与对抗/Sliver源码架构.md)
- 库内检测资料：[Sigma规则](../../../检测响应/Sigma规则/README.md)、[YARA文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata流量检测](../../../检测响应/Suricata流量检测/README.md)、[Sysmon日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析](../../../检测响应/Windows日志分析/README.md)、[网络入侵检测](../../../检测响应/网络入侵检测/README.md)、[威胁狩猎](../../../检测响应/威胁狩猎/README.md)、[Wazuh检测工程](../../../检测响应/Wazuh检测工程/README.md)、[审计日志](../../../检测响应/审计日志/README.md)
- 相邻红队子域：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/)、[免杀与终端规避](../../../检测响应/免杀与终端规避/)

## 出处

上游 BishopFox/sliver 固定提交 `42770b9b4fd47f2ad988cbcab95b3d3b4eb2b819`，GPL-3.0（`GPL-3.0-or-later`），源码取得日期 2026-12-20，本文档编写日期 2026-12-21。结论仅对归档提交的源码成立；未编译未运行。本文档为自行整理，引用源码时逐处标注相对路径与行号，机制出处见各节脚注与 [来源说明](../../../参考资料/来源说明/红队与对抗/Sliver源码架构.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [拆解注释/](拆解注释/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
