# 上游原文归档说明：AUTOSAR 与 SecOC

本目录保存 [机制与源码拆解.md](../机制与源码拆解.md) 与 [检测映射.md](../检测映射.md) 引用的 AUTOSAR CP SecOC 开源参考实现源码与许可文本，按原始字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**。

- 许可边界：`classic-platform`（Arctic Core）源码头声明商业 ArcCore 许可或 GPLv2 二选一（见 `SecOC.c` 第 5–12 行），本库按 GPLv2 使用；附 `LICENSE` 为仓库 `LICENSE.md`（GPLv2 全文）原样改名，内容未改。**GPL 上游独立归档，不并入自写 MIT 内容**，保留文件头版权与许可声明。
- 版本差异提示：该仓库 HEAD 提交日期为 2020-04-02，SecOC 文件标注 `@reqSettings DEFAULT_SPECIFICATION_REVISION=4.1.2`（`SecOC.c` 第 15 行）。它是 AUTOSAR 4.1.2 时期的参考实现，**不是 AUTOSAR CP R25-11 实现**；本库用它做可核验的代码级对照与缺口审计，R25-11 规范差异在主文档单独标明。
- 证据状态：`静态摘录`（仅静态阅读与逐行核对，未编译、未连接真实 ECU 或运行 SecOC 模块）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定分支与提交 commit | 许可与许可文件 | 源文件数（不含许可） |
| --- | --- | --- | --- | --- |
| `classic-platform/` | openAUTOSAR/classic-platform（Arctic Core），<https://github.com/openAUTOSAR/classic-platform> | 分支 `master`，commit `09433770bebb8f27a7b480d7c96d814c68ffed3e`（提交日期 2020-04-02） | 源码头：商业许可或 GPL-2.0 双选；本库按 GPL-2.0。源仓库 `LICENSE.md` 原样改名 `LICENSE` | 5 |

## 文件说明与对应主文档

| 归档相对路径 | 原仓库路径 | 选取内容与关键函数/类型 | 对应主文档 |
| --- | --- | --- | --- |
| `classic-platform/communication/SecOC/src/SecOC.c` | `communication/SecOC/src/SecOC.c` | SecOC 主逻辑：`authLoop()`（L157–203）、`verifyLoop()`（L211–297）、`verifyIPDU()`/`authenticateIPDU()`（L87–148）、`SecOC_RxIndication()`（L433–450）、`SecOC_MainFunction()`（L551–570）、`#if 0` 禁用的 FreshnessValue 接口（L403–428） | 机制与源码拆解 §2、§4 |
| `classic-platform/communication/SecOC/inc/SecOC.h` | `communication/SecOC/inc/SecOC.h` | SecOC 对外 API 原型与 `SecOC_Init`/`SecOC_Transmit` 等声明 | 机制与源码拆解 §2 |
| `classic-platform/communication/SecOC/inc/SecOC_Types.h` | `communication/SecOC/inc/SecOC_Types.h` | 配置结构体 `SecOCTxPduProcessingType`（L70–88）、`SecOCRxPduProcessingType`（L47–68）、`SecOC_ConfigType`（L92–96）、验证结果枚举 `SecOC_VerificationResultType`（L105–109）与缓冲区结构（L122–134） | 机制与源码拆解 §3（配置拆解） |
| `classic-platform/communication/PduR/src/PduR_SecOC.c` | `communication/PduR/src/PduR_SecOC.c` | SecOC 与 PduR 的桥接：`PduR_SecOCRxIndication`→`PduR_LoIfRxIndication`（L23–27）、`PduR_SecOCTransmit`→`PduR_UpTransmit`（L33–35） | 机制与源码拆解 §4、§5（信任域与路由允许列表） |
| `classic-platform/communication/CanIf/inc/CanIf.h` | `communication/CanIf/inc/CanIf.h` | CAN 接口层 PDU 模式与收发控制 API：`CanIf_SetPduMode`（L161）、`CanIf_Transmit`（L145）、`CanIf_SetDynamicTxId`（L165）与服务 ID（L103–124） | 机制与源码拆解 §5（网关隔离观测） |

## 排除范围与校验

- 未归档 AUTOSAR R25-11 官方 SWS PDF（AUTOSAR 规范文本非开源许可，禁止随本库再分发；仅在主文档给出官方规范名称、标准号与 <https://www.autosar.org/standards/classic-platform/> 出处）。
- 排除了 `classic-platform` 其余 BSW 模块、构建脚本与示例配置；`SecOC.c` 内硬编码测试密钥仅为上游演示占位，不是真实凭据。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件（含本 `README.md` 与 `LICENSE`）的 SHA-256，每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
