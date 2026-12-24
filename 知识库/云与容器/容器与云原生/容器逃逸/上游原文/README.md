# 容器逃逸上游原文说明

本目录按固定提交保存 4 个公开开源项目的选定源码、配置、规则与许可文件，用于支撑 [机制与源码拆解](../机制与源码拆解.md) 与 [拆解注释](../拆解注释/README.md) 的静态核对。所有文件保持上游原样，未修改，单文件均小于 5 MB。

## 来源清单

| 目录 | 仓库 | 固定提交 | 许可 | 文件数 |
| --- | --- | --- | --- | --- |
| `runc/` | <https://github.com/opencontainers/runc> | `02120488a4c0fc487d1ed2867e901eeed7ce8ecf` | Apache-2.0（`runc/LICENSE`） | 5 |
| `linux/` | <https://github.com/torvalds/linux> | `24f6008564183aa120d07c03d9289519c2fe02af` | GPL-2.0（`linux/COPYING`、`linux/LICENSES/preferred/GPL-2.0`） | 5 |
| `moby/` | <https://github.com/moby/moby> | `49e76d1c56579ef68d44b95a832671783061cae3` | Apache-2.0（`moby/LICENSE`） | 2 |
| `falco-rules/` | <https://github.com/falcosecurity/rules> | `e7b066bfbc8d81226ca5fa3e95ffd4dee38a2428` | Apache-2.0（`falco-rules/LICENSE`） | 2 |

合计 14 个文件，取得日期均为 **2026-12-21**。完整校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)，可在当前目录运行 `sha256sum -c SHA256SUMS.txt` 复核。

<!-- kb-navigation:start -->

- [falco-rules/](falco-rules/)
- [linux/](linux/)
- [moby/](moby/)
- [runc/](runc/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
