# Kubernetes 攻击面上游原文说明

本目录按固定提交保存 4 个公开开源项目的选定源码、测试清单、审计规则与许可文件，用于支撑 [机制与源码拆解](../机制与源码拆解.md) 与 [拆解注释](../拆解注释/README.md) 的静态核对。所有文件保持上游原样，单文件均小于 5 MB。

## 来源清单

| 目录 | 仓库 | 固定提交 | 许可 | 文件数 |
| --- | --- | --- | --- | --- |
| `kubernetes/` | <https://github.com/kubernetes/kubernetes> | `5a0d3e2fd9a437f38c0243f8f8c0dc8c726d3086` | Apache-2.0（`kubernetes/LICENSE`） | 6 |
| `badPods/` | <https://github.com/BishopFox/badPods> | `107e5d8c23375edb27d723c112a36c93547afef8` | MIT（`badPods/LICENSE`） | 5 |
| `falco-k8saudit/` | <https://github.com/falcosecurity/plugins> | `c5f2217646abcf004d0faff6545e5f1c16141ee8` | Apache-2.0（`falco-k8saudit/LICENSE`） | 2 |
| `sigma/` | <https://github.com/SigmaHQ/sigma> | `5ba74f214919cf937f1f1c37ea0044940913eca0` | DRL-1.1（`sigma/LICENSE`） | 4 |

合计 17 个文件，取得日期均为 **2026-12-21**。完整校验值见 [SHA256SUMS.txt](SHA256SUMS.txt)。

<!-- kb-navigation:start -->

- [badPods/](badPods/)
- [falco-k8saudit/](falco-k8saudit/)
- [kubernetes/](kubernetes/)
- [sigma/](sigma/)
- [SHA256SUMS.txt](SHA256SUMS.txt)

<!-- kb-navigation:end -->
