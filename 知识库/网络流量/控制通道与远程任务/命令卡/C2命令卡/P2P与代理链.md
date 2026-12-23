# P2P 与内部代理链对照（R-C2-20）

- 服务：C2 框架 P2P 链路、内部代理与端口转发对照 ｜ 端口：`<SMB_PIPE_PORT>`、`<TCP_PIVOT_PORT>`、`<SOCKS_PORT>`、`<LISTENER_PORT>` ｜ 动作：对照 Mythic、Cobalt Strike、Brute Ratel、Covenant、Merlin、Pupy、Havoc 的 egress/P2P 与代理方式，结合本地实测的 ligolo-ng listener 转发给出检测与证据要点 ｜ 工具：公开文档与源码、`ss`、`tshark`、`suricata`；ligolo-ng 本地实测见 R-C2-06 ｜ 适用系统与版本：各框架公开版本；ligolo-ng v0.9.3 本地靶场实测，其他框架按公开资料核对 ｜ 前提：仅用于授权演练规划、检测建模与命令检索；P2P 和代理链会扩大内网可达范围，必须限定授权网段、记录节点与链路、结束时清理 listener/隧道/管道；禁止把示例配置用于未授权网络 ｜ 占位符：`<C2_HOST>`、`<C2_PROXY_PORT>`、`<AGENT_HOST>`、`<SMB_PIPE_NAME>`、`<TCP_PIVOT_PORT>`、`<SOCKS_PORT>`、`<LISTEN_PORT>`、`<FORWARD_PORT>`、`<TARGET_HOST>`、`<TARGET_PORT>`、`<TUN_NAME>`、`<RELAY_HOST>`、`<LHOST>`、`<LPORT>`、`<COVENANT_DIR>`、`<MERLIN_DIR>`、`<PUPY_DIR>`、`<HAVOC_DIR>`、`<LIGOLO_HELP_LOG>`、`<PROXY_BIN>` ｜ 证据状态：文档核对

## 跨框架 P2P/代理能力对照

| 框架 | egress 回连 | P2P / 链式 | 代理与转发 | 公开配置或命令线索 |
| --- | --- | --- | --- | --- |
| Mythic | HTTP/HTTPS/WebSocket 等 egress profile | SMB/TCP P2P profile，标记 `is_p2p` | 通过 profile 与 payload 扩展代理能力 | P2P 连接图、`edges`、`delegate` 消息；C2 profile 安装管理 |
| Cobalt Strike | HTTP/HTTPS/DNS | SMB/TCP Beacon 链式连接 | Beacon 内置 `socks`、`rportfwd`、`rportfwd_local` | `link`/`unlink` 链式、Malleable C2 profile、Beacon 日志 |
| Brute Ratel | HTTPS、DOH | Badger SMB/TCP、External C2 | External C2 中继与协议扩展 | 商业许可；公开 External C2 规范与命名管道描述 |
| Covenant | GruntHTTP HTTP listener | GruntSMB 通过父 Grunt 连接命名管道 | 可通过 bridge 与任务模板扩展 | 默认管道字段 `SMBPipeName`（示例默认值 `gruntsvc`） |
| Merlin | `-proto https/http/h2/h2c/http3` | `tcp-bind/reverse`、`udp-bind/reverse`、`smb-bind` | 链式 listener 与多协议传输 | `-listener` UUID 指定 P2P listener；`-sleep`、`-skew`、`-padding` |
| Pupy | 可堆叠 transport（ssl/http/websocket 等） | 通过 launcher 与 transport 组合 | 内置代理与模块化转发能力 | `listen -a <transport> <port>`、`sessions`、`connect`/`bind`/`auto_proxy` |
| Havoc | HTTP/HTTPS、External C2 | SMB listener 与命名管道 | `pivot`、`socks` | `PipeName` 示例配置、`pivot connect`、`socks add` |
| ligolo-ng（本地实测） | 控制连接至 proxy | 单级 listener 转发；级联能力按文档 | agent 侧 TCP listener、TUN 路由 | `listener_add`、`tunnel_start`、`autoroute`、`interface_create` |

## Mythic 与 Cobalt Strike 链路核对

`sudo ./mythic-cli --help`
条件：需要核对当前版本支持的 C2 profile 与 agent 管理命令时使用；本卡未本地部署 Mythic，按官方 4.x 文档与本机帮助核对。
作用：查看 Mythic 管理子命令；P2P 能力需先安装对应 SMB/TCP P2P profile，再在界面中通过 `link`/`unlink` 管理代理链路。
`link <TARGET_HOST>`
条件：在 Mythic 或 Cobalt Strike 的已授权会话中按当前版本帮助核对链式连接语法时使用；不同框架参数不同，不能把示例直接套用到生产环境。
作用：示意向目标主机建立 P2P 子链路；Mythic 侧重 P2P profile 与 `edges` 关系记录，Cobalt Strike 使用 Beacon 的 `link`/`unlink` 管理 SMB/TCP 链式连接。
`link --help`
条件：在操作界面或控制台核对当前框架实际帮助入口时使用；若命令不支持 `--help`，改查该框架官方文档与 Beacons/Sessions 帮助页。
作用：用于确认链式连接参数、管线名或目标 ID；实际执行前记录父会话、目标主机、管道/端口与授权范围。

## Covenant、Merlin 与 Pupy 配置线索

`grep -RIn 'SMBPipeName\\|GruntSMB\\|GruntHTTP' <COVENANT_DIR>/Covenant 2>/dev/null | head -n 20`
条件：静态核对 Covenant 的 HTTP/SMB 模板与管道字段时使用；只读搜索源码，不启动 Grunt，也不在真实主机创建命名管道。
作用：查看 `GruntHTTP` 与 `GruntSMB` 的差异；`GruntSMB` 不直接回连 C2，而是通过父 Grunt 连接 `\\<TARGET_HOST>\\pipe\\<SMB_PIPE_NAME>` 形式的命名管道，默认字段值以源码为准。
`grep -RIn 'proto\\|listener\\|sleep\\|skew\\|padding' <MERLIN_DIR>/docs 2>/dev/null | head -n 30`
条件：核对 Merlin agent 的 egress/P2P 参数与心跳配置时使用；仅翻阅文档，不运行 agent 或 listener。
作用：查看 `-proto`、`-listener`、`-sleep`、`-skew`、`-padding` 等参数说明；SMB/TCP/UDP bind/reverse 与 HTTP/2/HTTP/3 可作为 P2P 和 egress 设计对照。
`grep -RIn 'auto_proxy\\|dnscnc\\|pupyd.listen' <PUPY_DIR>/pupy 2>/dev/null | head -n 20`
条件：静态核对 Pupy 的 launcher、DNS 控制与代理配置时使用；不要用示例域名或配置连接外部网络。
作用：查看 Pupy 的模块化通信与代理相关配置；公开资料说明其 transport 可组合，launcher 包含 `connect`、`bind`、`auto_proxy`、`dnscnc` 等。

## Havoc 与 ligolo-ng 代理链核对

`grep -RIn 'PipeName\\|pivot\\|socks' <HAVOC_DIR>/docs <HAVOC_DIR>/Profiles 2>/dev/null | head -n 25`
条件：核对 Havoc SMB listener、pivot 与 SOCKS5 文档时使用；本卡未安装 Havoc，路径或关键字随仓库版本可能变化。
作用：定位 Havoc 的命名管道与代理配置；公开文档展示 `pivot connect`、`pivot list`、`pivot disconnect` 及 `socks add` 等操作，示例 `PipeName` 仅作结构参考。
`<PROXY_BIN> -h`
条件：需要在本地复核 ligolo-ng 代理链参数时使用；本地单级 listener 转发与 TUN 创建已在 [ligolo-ng](ligolo-ng.md) 中实测，本卡只核对参数。
作用：查看 `-laddr`、`-selfcert`、`-config` 等 proxy 参数；实际代理链应在隔离环境创建，记录 TUN、listener 与转发目标，结束后清理。
`grep -n 'listener_add\\|tunnel_start\\|autoroute\\|interface_create' <LIGOLO_HELP_LOG>`
条件：已保存 ligolo-ng 帮助或会话日志后核对代理链命令时使用；日志应已完成脱敏，不包含真实目标网段或凭据。
作用：从本地帮助记录中提取 listener 转发、TUN 创建、自动路由与接口创建命令线索；多级级联和多网段 autoroute 未在本地实测，按官方资料核对。

## 预期输出与失败分支

- 上表与命令均为公开文档/源码核对，除 ligolo-ng 在 R-C2-06 的本地单级 listener 转发外，未在本地部署 Mythic、Cobalt Strike、Brute Ratel、Covenant、Merlin、Pupy 或 Havoc 的 P2P 链路。
- P2P 配置失败常见原因是 profile 未安装或 `is_p2p` 不匹配、父会话不可达、命名管道名写错、目标端口被防火墙拦截或权限不足；应逐段核对父/子会话、目标主机、管道名和监听状态。
- 代理链看似连通但目标不可达时，检查路由是否只在 agent 侧存在、TUN 是否 UP、listener 是否绑定正确网卡、SOCKS/pivot 端口是否仅限授权源访问；不要扩大扫描或转发范围。
- 清理不彻底会留下子会话、命名管道、TUN 设备或监听端口；应按 [收尾与销毁](收尾与销毁.md) 逐项停止并核对，禁止直接批量删除未知设备或进程。

## 对应检测观测

- P2P 检测重点在父/子会话关系、命名管道创建、SMB/TCP 内网横向连接、代理端口和短时多目标访问；结合父会话网络流量、主机进程树与管道/服务端日志，避免只看单一端口或单一 JA3。
- 代理链会表现为链路前置节点的稳定长连接与后续节点突发访问的组合；应记录入口、落点、转发目标和时间窗，与授权范围比对，方法见 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。
- SMB 命名管道与 P2P 的检测字段可对照 [SMB命名管道远程通道](../../代码卡/transport/SMB命名管道远程通道.md)、[命名管道P2P](../../代码卡/channel/命名管道P2P.md)；Sliver、Mythic、Havoc 的配置拆解见 [Sliver架构与C2配置拆解](../../Sliver架构与C2配置拆解.md)、[Mythic容器与profile](../../代码卡/framework/Mythic容器与profile.md)、[Havoc配置与监听](../../代码卡/framework/Havoc配置与监听.md)。

## 来源与许可

- Mythic：`https://docs.mythic-c2.net/`（egress vs P2P、linking agents）与 `https://github.com/its-a-feature/Mythic`（BSD-3-Clause）。
- Cobalt Strike：HelpSystems/Fortra 官方手册与公开博客（商业许可）；Brute Ratel：`https://bruteratel.com/`、`https://attack.mitre.org/software/S1063` 与公开 External C2 规范（商业许可）。
- Covenant：`https://github.com/cobbr/Covenant`；Merlin：`https://github.com/Ne0nd0g/merlin`（GPL-3.0）与 `https://merlin-c2.readthedocs.io/`；Pupy：`https://github.com/n1nj4sec/pupy`；Havoc：`https://github.com/HavocFramework/Havoc`（GPL-3.0）与 `https://havocframework.com/docs`。
- ligolo-ng：`https://github.com/nicocha30/ligolo-ng`（GPL-3.0），单级 listener 与 TUN 本地实测记录见 [ligolo-ng](ligolo-ng.md)。
- 本文为原创整理，采用 MIT 许可；其他框架信息均为公开资料静态核对，不含真实主机、凭据或运行日志。
