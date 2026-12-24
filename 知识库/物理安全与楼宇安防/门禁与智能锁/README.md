# 门禁与智能锁

本目录整理门禁卡片、读卡器与智能锁的机制、源码拆解与只读命令卡，对应 RED-HANDOFF 的 R-DEEP-140 至 R-DEEP-143；所有内容为授权学习、自有卡片/锁具测试与防御评估服务，不提供克隆、写入、未授权开锁或第三方门禁攻击步骤。

## 目录

| 文件/目录 | 内容 | 证据状态 |
| --- | --- | --- |
| [机制与源码拆解.md](机制与源码拆解.md) | HID Prox 125 kHz、HID 26-bit H10301 与 37-bit 多格式、AWID/EM410x 编码与 Facility Code 字段，Proxmark3 Iceman 低频源码拆解（R-DEEP-140） | `文档核对` |
| [拆解注释/01-iClass与Seos.md](拆解注释/01-iClass与Seos.md) | iClass 密钥派生 `hash0(DES(id,K))`、iClass Cipher 状态机、hashcat 36900/36901 模式与 Proxmark3 `hf iclass`/Seos 路径（R-DEEP-141） | `静态摘录` |
| [机制与源码拆解-MIFARE与DESFire.md](机制与源码拆解-MIFARE与DESFire.md) | MIFARE Classic Crypto1 nested/hardnested 前提，DESFire EV1/EV2/EV3 AES 认证与安全等级对照（R-DEEP-142） | `来源报告` |
| [命令卡/iClass只读识别.md](命令卡/iClass只读识别.md) | Proxmark3 `hf iclass`/`hf seos` 只读识别与读卡器恢复（R-DEEP-141） | `文档核对` |
| [命令卡/BLE锁与密码锁.md](命令卡/BLE锁与密码锁.md) | BLE 智能锁配对/GATT 枚举、键盘时序记录、ANSI/BHMA A156 锁芯等级、恢复原凭据与机械复位（R-DEEP-143） | `文档核对` |
| [上游原文/README.md](上游原文/README.md) | Proxmark3 Iceman 与 hashcat 固定提交归档、来源、许可、文件清单与校验（R-DEEP-140/141/142） | 文档核对 |
| [检测映射/门禁控制器检测映射.md](检测映射/门禁控制器检测映射.md) | 门禁控制器异常开门、门磁常开、非工作时段与异地刷卡检测映射（B-DEEP-098） | `文档核对` |

## 边界与恢复要点

- **授权边界**：仅对自有或书面授权的卡片、读卡器与锁具测试；不得克隆门禁卡、写入标签/扇区 trailer、模拟读卡器或对真实第三方门禁部署攻击。
- **只读优先**：iClass/Seos/Classic/低频率先使用 `info`/`reader`/`view`/`list` 等只读入口；`wrbl`、`restore`、`sim`、`loclass`、`eload`、`hf mf nested`/`hardnested`、DESFire 写密钥/应用等操作不在只读范围。
- **读卡器恢复**：保留原始配置备份（读卡格式、密钥集、站点 FC/CSN 配置），异常时断电重启、恢复备份并用授权原卡复核；不执行主密钥重置或配置卡写操作。
- **锁具恢复**：BLE/密码锁测试前备份原管理员码、用户凭据绑定与 GATT 原值；测试后删除测试绑定、恢复原凭据，必要时按手册机械复位或换回原锁芯，并验证门内外启闭与消防联动未受影响。
- **凭据保护**：CSN、CC、MAC、扇区内容、门禁密钥、PACS/UID/FC/CN、配对密钥与 HCI 抓包按敏感凭据加密保存与脱敏报告。

## 来源与许可

- 上游归档：Proxmark3 Iceman 提交 `26c8edf8c1c01c7f48eafe80cbe9165ecfea8a23`（2026-12-24 取得，GPL-3.0）、hashcat 提交 `8d168facaf89fee10992e32f561de8943aedee2b`（2026-12-23 取得，MIT），均**独立归档，不并入自写 MIT 内容**；详见 [上游原文/README.md](上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- 标准与公开资料：ANSI/BHMA A156 系列标准、NXP DESFire 公开资料、Crypto1/MIFARE Classic 公开分析报告；标准与数据手册全文未取得，相关条款待核对。
- 本目录自写文档采用 MIT；取得时间 2026-12-24；证据状态见各文档标注（`文档核对`/`静态摘录`/`来源报告`），均未在本机复数硬件上实测。
