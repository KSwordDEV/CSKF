# 模型对照

本目录把 Cyber Kill Chain、Unified Kill Chain、MITRE ATT&CK 与 PTES 放在同一张对照表中，说明阶段、战术和测试流程的对应关系与不可对应之处，供演练规划、报告叙事和检测覆盖评估使用。

## 目录

| 文件 | 内容 |
| --- | --- |
| [模型映射.md](模型映射.md) | 四个模型速览、UKC 18 阶段主映射、CKC/PTES 反向映射、三个场景示例与常见误用 |

## 阅读顺序

1. 先读“四个模型回答不同问题”，确认每个模型的单位与限制。
2. 再看“主映射：UKC 18 → CKC / ATT&CK / PTES”，把具体动作放到正确的阶段/战术。
3. 最后看“常见误用”，检查报告里是否把 Delivery 写成 Initial Access、把 UKC 当成固定 18 步，或把 PTES 当成攻击者生命周期。

## 证据状态

- `文档核对`：基于 CKC、UKC、ATT&CK Enterprise 与 PTES 的官方页面/规范整理；未在真实目标上执行。
- 版本与访问日期见 [模型映射.md](模型映射.md) 的“版本与来源”节；ATT&CK 当前页面为 15 战术，旧版 Defense Evasion/T1562 需单独映射。

## 相邻目录

- 上级：[红队方法论](../README.md)。
- OPSEC：[基础设施/OPSEC检查表](../基础设施/OPSEC检查表.md)。
- 检测覆盖：按 ATT&CK 技术 ID 回到 [检测响应](../../../检测响应/README.md) 下的检测映射。
