# Windows 审计与 Sysmon：来源说明

本说明对应专题 [Windows 审计与 Sysmon 事件拆解](../../../检测响应/检测工程与证据/Windows审计与Sysmon/README.md)。归档与整理日期为 **2026-12-21**。保存内容全部为公开配置、脚本、检测规则与许可文件，以及本库补写的中文说明；未保存真实主机日志、凭据或恶意样本，未在本机执行任何配置修改或测试。

## 1. 已归档来源清单

| 发布者 | 仓库 / URL | 固定提交 | 许可依据 | 归档文件数 |
| --- | --- | --- | --- | --- |
| Olaf Hartong (`sysmon-modular`) | <https://github.com/olafhartong/sysmon-modular> | `a45dedb13a43c0d8ea1fc6b580a0ac396fa74457` | MIT（随附 `license.md`） | 4 |
| Palantir (`windows-event-forwarding`) | <https://github.com/palantir/windows-event-forwarding> | `c2b76fc16488afada5573cadf30de6376be51c2c` | MIT（随附 `LICENSE.md`，核验实际文本为 MIT） | 5 |
| Yamato Security (`EnableWindowsLogSettings`) | <https://github.com/Yamato-Security/EnableWindowsLogSettings> | `6d2c0a15351650309d9bb325d63c5ef051a2157d` | GPL-3.0（随附 `LICENSE`） | 2 |
| SigmaHQ (`sigma`) | <https://github.com/SigmaHQ/sigma> | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1（随附 `LICENSE`） | 2 |

合计 13 个文件，均经 `raw.githubusercontent.com` 按固定提交直接拉取并写入 [SHA256SUMS.txt](../../../检测响应/检测工程与证据/Windows审计与Sysmon/上游原文/SHA256SUMS.txt)，全部文件均小于 5 MB。

## 2. 仅登记、未复制的公开资料

- Microsoft Learn — Sysmon v15.31 官方文档：<https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>（2026-12-15 更新）。
- Microsoft Learn — Windows Server 2025 安全基线：<https://learn.microsoft.com/en-us/azure/governance/policy/samples/guest-configuration-baseline-windows-server-2025>。
- `SwiftOnSecurity/sysmon-config`：<https://github.com/SwiftOnSecurity/sysmon-config>（提交 `1836897f12fbd6a0a473665ef6abc34a6b497e31`）。经核验该仓库根目录无 `LICENSE` 文件且 README 未声明开源再分发许可，按本库许可边界规定**仅登记参考，未复制归档全文**。

## 3. 未执行声明与已知缺口

- **未执行声明**：未在本机运行 `YamatoSecurityConfigureWinEventLogs.bat`，未安装或卸载 Sysmon，未修改 Windows 审计策略或采集真实 EVTX 日志。
- **已知缺口**：未对 `SysmonDrv` 闭源内核驱动做二进制逆向，内核回调机制仅依据 Microsoft Learn 官方文档与公开架构资料整理；未归档全量 `SigmaHQ/sigma` Windows 规则集（库内既有 Sigma 规则见 `知识库/检测响应/Sigma规则/`）。
