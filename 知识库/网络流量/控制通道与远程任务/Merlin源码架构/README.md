# Merlin 源码架构拆解

本专题归档 Ne0nd0g/merlin 固定标签 `v2.2.2`（提交 `93d6898783014a1ef301466cafe8cc4cc340b969`，GPL-3.0，取得日期 2026-12-24）的 30 个代表文件，按“服务端入口 → 监听器/服务器 → 认证与变换 → 消息与任务 → 操作端 RPC → 协议与规避”的顺序做静态阅读，并给出与 [检测映射-C2网络.md](../../../检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md) 对齐的检测观测点。全部内容为静态阅读与源码文本分析，未编译、未运行任何 Merlin 组件。上游来源与许可见 [上游原文/README.md](上游原文/README.md)，归档清单见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。

与同级的 [Sliver源码架构](../Sliver源码架构/README.md) 并列：两者均为独立上游原文归档，各自保留 `LICENSE`、固定提交与 `SHA256SUMS.txt`，不并入本库自写 MIT 文件；[Sliver](../Sliver/README.md) 归档 BishopFox/sliver 的文档与服务端源码，本专题归档 Ne0nd0g/merlin 服务端源码，二者均只做静态阅读，未编译运行。[开源C2框架架构](../开源C2框架架构/README.md) 对照 Empire、Havoc、Mythic，可与本专题交叉阅读。

## 目录表

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：仓库边界与跨仓依赖、服务端入口与 gRPC 管理面、HTTP/1.1、HTTPS、H2C、HTTP/2、HTTP/3/QUIC 传输、tcp/udp/smb 监听、JWT 与 OPAQUE、变换链、任务状态机、JA3/证书/padding 规避面；逐项给相对路径 + 关键函数/行号 + 机制一句话 + 检测观测点 |
| [检测映射.md](检测映射.md) | 对齐 `检测映射-C2网络.md` 的观测点、默认 UA 原文行号核对、现有卡与缺口、盲区与静态验证方法 |
| [上游原文/README.md](上游原文/README.md) | 上游仓库、固定标签与提交、许可、取得日期、30 个选定文件的范围与排除说明、SHA256 校验结果 |
| [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt) | 30 个上游文件的 SHA-256 清单（路径相对 `上游原文/`） |

## 阅读顺序

1. 先读 [上游原文/README.md](上游原文/README.md) 确认 `v2.2.2` / `93d68987…`、GPL-3.0 与跨仓边界，特别是 `cmd/merlin-server`、`cmd/merlin-agent`、WebSocket、WinRM 与 agent 侧源码不在本仓库内。
2. 读 [机制与源码拆解.md](机制与源码拆解.md) 第一、二节（仓库边界、服务端入口与管理面）。
3. 读第三节 HTTP 系列传输与第四节非 HTTP 监听，注意 [上游原文/merlin/pkg/servers/http/http.go](上游原文/merlin/pkg/servers/http/http.go) 与 [上游原文/merlin/pkg/servers/http/handler.go](上游原文/merlin/pkg/servers/http/handler.go) 的行号。
4. 读第五至七节（认证、变换、任务与规避），再对照 [检测映射.md](检测映射.md) 的观测点与缺口。

## 证据状态

- **未执行 / 静态阅读**：全部源码结论来自归档文件的逐行阅读，未编译 `merlinServer`、未运行监听器或 agent，未执行 `test/smoke/run.sh` 与 `test/e2e/run.sh`。
- **行号**：正文与映射中的行号相对 `上游原文/merlin/`，对 tag `v2.2.2`（提交 `93d6898783014a1ef301466cafe8cc4cc340b969`）成立；上游后续提交可能移动行号。
- **检测映射**：观测点与判据为依据源码字段与公开协议语义推理的设计，未在实机或靶场验证。
- **校验**：`上游原文/SHA256SUMS.txt` 的 30 条记录已用 PowerShell `Get-FileHash -Algorithm SHA256` 生成并复验一致（30/30，0 不一致）。

## 来源与许可

| 上游 | tag / commit | 许可 | 选取范围 |
| --- | --- | --- | --- |
| <https://github.com/Ne0nd0g/merlin.git> | `v2.2.2` / `93d6898783014a1ef301466cafe8cc4cc340b969`（带注释标签对象 `2deeb96c304503ef63e96a6c2a84eccac51425e6`） | GPL-3.0 | `LICENSE`、`README.MD`、`AGENTS.md`、`go.mod`、`main.go`、`pkg/{core,servers,listeners,jobs,services,authenticators,transformer,rpc}/` 选定 21 个文件、`docs/CHANGELOG.MD`、`test/smoke/README.md`、`test/e2e/main.go` |

共 30 个文件、351,943 字节，单文件最大 38,794 字节（< 5 MB）。归档源码为 GPLv3 原文，保留 `merlin/LICENSE` 与各文件版权声明；二次分发或衍生作品须遵守 GPLv3。本专题自写文档为项目原创内容，采用 MIT 许可。

## 使用边界

本专题内容仅用于授权的红队演练、检测工程与防御学习；不提供可执行文件、不指导未授权入侵，也不对任何检测规则给出“实测有效”的保证。文中出现的默认 PSK `merlin`、默认管理口令 `merlin` 与测试 UA 均为上游源码中的默认值，仅用于识别与核对，不是本库提供的可用凭据。

## 相邻目录

- 上级：[控制通道与远程任务](../README.md)
- 同域并列：[Sliver源码架构](../Sliver源码架构/README.md)、[Sliver](../Sliver/README.md)、[开源C2框架架构](../开源C2框架架构/README.md)、[C2流量与协议特征](../C2流量与协议特征/)、[Caldera](../Caldera/)、[Stockpile](../Stockpile/)
- 上游原文：[上游原文/README.md](上游原文/README.md)
- 库内检测资料：[检测映射-C2网络.md](../../../检测响应/免杀与终端规避/代码卡/检测映射-C2网络.md)、[Sigma规则](../../../检测响应/Sigma规则/README.md)、[YARA文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata流量检测](../../../检测响应/Suricata流量检测/README.md)

## 出处

上游 Ne0nd0g/merlin 标签 `v2.2.2`、提交 `93d6898783014a1ef301466cafe8cc4cc340b969`，GPL-3.0，源码取得日期 2026-12-24，本文档编写日期 2026-12-24。结论仅对归档提交的源码成立；未编译未运行。本文档为自行整理，引用源码时逐处标注相对路径与行号，出处见 [上游原文/README.md](上游原文/README.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
