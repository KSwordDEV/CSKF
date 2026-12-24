# Emp3r0r 源码架构拆解

本专题归档 jm33-m0/emp3r0r 固定标签 `v5.16.3`（提交 `85101e15c8623e6f871ff80c74c9f3ce0a1a68aa`，2026-12-21，GPL-3.0，取得日期 2026-12-24）的 41 个 Go/C 源码、协议定义与文档文件，按“配置与协议 → 传输通道 → CC 服务端 → Go/C 植入体 → 持久化边界 → 规避与 OPSEC”的顺序做静态阅读，并给出对应的检测观测点。全部内容为静态阅读与源码文本分析，未编译、未运行任何 Emp3r0r 组件。

本专题为**独立归档**：上游源码保留 GPL-3.0 与各文件版权声明，不并入仓库 MIT 自写的代码卡、脚本或工具；行号引用只用于解释机制。归档清单与校验见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/emp3r0r/SHA256SUMS.txt](上游原文/emp3r0r/SHA256SUMS.txt)。

## 目录表

| 文件 | 内容 |
| --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | 主文：配置与协议结构、HTTP/QUIC/uTLS/ECH/mesh/SMB 传输、CC 服务端鉴权与检查点、Go 与 C 植入体流程、sleep mask 与 memmod、持久化边界与 OPSEC 规避面；逐段标注相对路径与行号 |
| [检测映射.md](检测映射.md) | 观测层次总表、网络/主机/服务端观测点与判据、规则方向、盲区与规避面、静态验证方法与库内关联目录 |
| [上游原文/README.md](上游原文/README.md) | 上游仓库、固定标签与提交、许可、取得日期、41 个选定文件的范围与排除说明、SHA256 校验结果 |
| [上游原文/emp3r0r/SHA256SUMS.txt](上游原文/emp3r0r/SHA256SUMS.txt) | 41 个上游文件的 SHA-256 清单（路径相对 `上游原文/`，格式同 Sliver 专题） |

## 阅读顺序

1. 先读 [上游原文/README.md](上游原文/README.md) 确认固定标签、提交、许可与选取范围。
2. 读 [机制与源码拆解.md](机制与源码拆解.md) 第一、二节（总体结构、配置与 CBOR 协议结构），对照 `core/internal/def/` 四个文件。
3. 读第三节传输层，对照 `core/internal/transport/` 与 `core/internal/agent/base/c2transport/` 的行号。
4. 读第四节 CC 服务端与第五节植入体，对照 `core/internal/cc/server/` 与 `core/c_agent/src/`。
5. 读第六、七节持久化边界与规避面，核对 [检测映射.md](检测映射.md) 的网络/主机观测点及缺口。
6. 需要横向对照时回到 [Sliver 源码架构](../Sliver源码架构/README.md)、[开源 C2 框架架构](../开源C2框架架构/README.md) 与 [控制通道与远程任务](../README.md)。

## 证据状态

- **静态摘录 / 文档核对**：本专题所有源码结论来自归档文件的逐行阅读与上游 `docs/CUSTOM_C2.md` 的文本核对，未编译、未运行任何服务端、bridge、stager 或植入体；未采集任何网络流量或主机事件。
- **行号**：正文与注释中的行号均相对 `上游原文/emp3r0r/`，对固定提交 `85101e15c8623e6f871ff80c74c9f3ce0a1a68aa` 成立；上游后续提交可能移动行号。
- **检测映射**：[检测映射.md](检测映射.md) 的观测点、判据与规则方向是依据源码字段、库内 D15/D16 检测映射与公开协议语义推导的设计，未在实机或隔离靶场验证。
- **校验**：`上游原文/emp3r0r/SHA256SUMS.txt` 的 41 条记录已用 PowerShell `Get-FileHash -Algorithm SHA256` 复验一致（41/41，0 不一致）。

## 来源与许可

| 上游 | tag / commit | 许可 | 选取范围 |
| --- | --- | --- | --- |
| <https://github.com/jm33-m0/emp3r0r> | 标签 `v5.16.3` / 提交 `85101e15c8623e6f871ff80c74c9f3ce0a1a68aa` | GPL-3.0（`LICENSE` 全文归档；`core/lib/memmod/` 内部分文件为 MIT 来源头，见 `core/lib/memmod/README.md`） | 41 个文件、406,518 字节：`core/internal/def/`、`core/internal/transport/`、`core/internal/cc/server/`、`core/internal/agent/base/c2transport/` 关键 Go 文件，`core/c_agent/src/` 核心 C 文件，`core/modules/stager_linux/mask.h`，`core/lib/memmod/` 12 个小文件、`core/lib/memdeps/README.md`，`docs/CUSTOM_C2.md`、`LICENSE` |

**GPL 独立归档声明**：上游源码为 GPL-3.0 原文，单独保存于 `上游原文/emp3r0r/`，二次分发或衍生作品须遵守 GPL-3.0 与各文件版权声明；本专题自写的拆解与映射文档不改变也不吞并上游许可，不复制上游代码进入自写 MIT 文件。许可全文见 `上游原文/emp3r0r/LICENSE`。

## 使用边界

归档源码与拆解仅用于授权的红队演练、检测工程与防御学习；不提供可执行文件、不指导未授权入侵，也不给出“检测规则实测有效”的保证。文中只做静态摘录与文档核对，不包含真实 C2 地址、真实凭据或针对第三方目标的投递/分发步骤。

## 相邻目录

- 上级：[控制通道与远程任务](../README.md)
- 同域专题：[Sliver 源码架构](../Sliver源码架构/README.md)、[开源 C2 框架架构](../开源C2框架架构/README.md)、[C2 流量与协议特征](../C2流量与协议特征/README.md)、[Sliver](../Sliver/README.md)、[Caldera](../Caldera/)、[Stockpile](../Stockpile/)
- 上游原文：[上游原文/README.md](上游原文/README.md)
- 库内检测资料：[Sigma规则](../../../检测响应/Sigma规则/README.md)、[YARA文件规则](../../../检测响应/YARA文件规则/README.md)、[Suricata流量检测](../../../检测响应/Suricata流量检测/README.md)、[Sysmon日志采集](../../../检测响应/Sysmon日志采集/README.md)、[Windows日志分析](../../../检测响应/Windows日志分析/README.md)、[网络入侵检测](../../../检测响应/网络入侵检测/README.md)、[威胁狩猎](../../../检测响应/威胁狩猎/README.md)、[Wazuh检测工程](../../../检测响应/Wazuh检测工程/README.md)、[审计日志](../../../检测响应/审计日志/README.md)
- 相邻红队子域：[终端检测机制深挖](../../../检测响应/终端检测机制深挖/)、[免杀与终端规避](../../../检测响应/免杀与终端规避/)

## 出处

上游 jm33-m0/emp3r0r 标签 `v5.16.3`、提交 `85101e15c8623e6f871ff80c74c9f3ce0a1a68aa`（2026-12-21 发布），GPL-3.0；源码取得日期 2026-12-24，本文档编写日期 2026-12-24。结论仅对归档提交成立；未编译未运行。机制与行号出处见 [机制与源码拆解.md](机制与源码拆解.md) 各节与 [上游原文/README.md](上游原文/README.md)。

<!-- kb-navigation:start -->

- [上游原文/](上游原文/README.md)
- [机制与源码拆解.md](机制与源码拆解.md)
- [检测映射.md](检测映射.md)

<!-- kb-navigation:end -->
