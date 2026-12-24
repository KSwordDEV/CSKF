# Windows 审计与 Sysmon 上游原文说明

本目录按固定提交保存 4 个公开开源项目的选定配置、基线脚本、检测规则与许可文件，用于支撑 [机制与源码拆解](../机制与源码拆解.md) 与 [拆解注释](../拆解注释/README.md) 的静态核对。所有文件保持上游原样，单文件均小于 5 MB。

## 来源清单

| 目录 | 仓库 | 固定提交 | 许可 | 文件数 |
| --- | --- | --- | --- | --- |
| `sysmon-modular/` | <https://github.com/olafhartong/sysmon-modular> | `a45dedb13a43c0d8ea1fc6b580a0ac396fa74457` | MIT（`sysmon-modular/license.md`） | 4 |
| `palantir-wef/` | <https://github.com/palantir/windows-event-forwarding> | `c2b76fc16488afada5573cadf30de6376be51c2c` | MIT（`palantir-wef/LICENSE.md`） | 5 |
| `EnableWindowsLogSettings/` | <https://github.com/Yamato-Security/EnableWindowsLogSettings> | `6d2c0a15351650309d9bb325d63c5ef051a2157d` | GPL-3.0（`EnableWindowsLogSettings/LICENSE`） | 2 |
| `sigma/` | <https://github.com/SigmaHQ/sigma> | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1（`sigma/LICENSE`） | 2 |

合计 13 个文件，取得日期均为 **2026-12-21**。完整校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

<!-- kb-navigation:start -->

- [EnableWindowsLogSettings/](EnableWindowsLogSettings/)
- [palantir-wef/](palantir-wef/)
- [sigma/](sigma/)
- [sysmon-modular/](sysmon-modular/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
