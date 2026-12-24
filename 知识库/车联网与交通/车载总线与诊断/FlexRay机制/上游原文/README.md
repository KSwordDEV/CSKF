# 上游原文归档说明：FlexRay

本目录保存 [FlexRay 机制与源码拆解](../机制与源码拆解.md) 与 [案例与复现边界](../案例与复现边界.md) 引用的 Wireshark/SavvyCAN 源码、说明与许可原件，按原字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：Wireshark 为 GPL-2.0-or-later，SavvyCAN 为 MIT；上游原文**独立归档，不并入自写 MIT 内容**，保留原版权头与许可文本。
- 证据状态：`静态摘录`（未运行解析器、未连接 FlexRay 总线）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag / 分支与提交 commit | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `wireshark/` | wireshark/wireshark，<https://github.com/wireshark/wireshark> | 分支 `master`，commit `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（2026-12-23） | GPL-2.0-or-later（源文件 SPDX；`COPYING` 为 GPLv2 全文） | 2 |
| `SavvyCAN/` | collin80/SavvyCAN，<https://github.com/collin80/SavvyCAN> | 分支 `QT6WIP`，commit `39045e315d5993e406ddfce0295182cb221c87f9`（2026-12-09） | MIT（`LICENSE`） | 3（另 2 份说明） |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键字段/函数 | 对应主文档小节 |
| --- | --- | --- | --- |
| `wireshark/epan/dissectors/packet-flexray.c` | `epan/dissectors/packet-flexray.c` | `dissect_flexray()`（L398 起，测量头/错误标志/Frame 与 Symbol 分流）、`dissect_flexray_frame()`（L303 起，5 字节帧头、PPI/NFI/SFI/STFI、payload length ×2、头 CRC、cycle、3 字节帧 CRC）、`flexray_calc_flexrayid()`（L247–253） | 1.2–1.4 |
| `wireshark/epan/dissectors/packet-flexray.h` | `epan/dissectors/packet-flexray.h` | 掩码与常量：`FLEXRAY_CHANNEL_MASK 0x80`、`FLEXRAY_TYPE_MASK 0x7f`、错误位 `FCRC/HCRC/FES/COD/TSS`、`FLEXRAY_HEADER_LENGTH 5`、`RES/PPI/NFI/SFI/STFI` 位、`ID 0x07ff`、`LENGTH 0xfe`、`HEADER_CRC 0x01ffc0`、`CC 0x3f` | 1.2–1.4 |
| `SavvyCAN/connections/picoflexrayparser.cpp` | `connections/picoflexrayparser.cpp` | pico-flexray 记录解析：版本前缀与长度校验（L52–94）、头字段位提取（L92–155：`payloadLen`、`slotId`、`headerCrc`、`cycle`、帧 CRC）、`mNullFrames`/`mCrcErrorFrames`（L158–159） | 1.2–1.5 |
| `SavvyCAN/re/flexrayscheduleanalysis.cpp` | `re/flexrayscheduleanalysis.cpp` | 调度分析：`aggregate()`/`mergeFrame()`（L8–44，按 channel/slot/cycle 聚合）、`classifyCell()`（L46–53，Error/Changing/Static）、`inferRepetition()`（L55 起，周期 gcd 推断）、`summarizeSlot()`（L86 起） | 1.3、1.5 |
| `SavvyCAN/can_structs.h` | `can_structs.h` | `FrameType`（L43–52）、`FLEXRAY_MAX_PAYLOAD = 254`（L193）、`flexRayCycle()` 6 位掩码（L253）、`flexRayDecodePayload()`（L256 起） | 1.2–1.5 |
| `SavvyCAN/docs/flexray-phase2-summary.md` | `docs/flexray-phase2-summary.md` | Phase 2 变更说明：周期独立为 6 位字段、载荷不再混入周期字节、parser/injector 更新 | 1.4、1.5 |
| `SavvyCAN/docs/flexray-re-roadmap.md` | `docs/flexray-re-roadmap.md` | 捕获/模型局限 C1–C5（空帧、周期塞载荷、头元数据丢弃、主机时间戳 1 ms 抖动、双通道位图压平）与 P1–P2 注入局限 | 1.3、1.5、复现边界 |
| `wireshark/COPYING` / `SavvyCAN/LICENSE` | 许可文件 | GPLv2 全文 / MIT 全文 | 来源与许可 |

## 排除范围与校验

- 排除了 Wireshark 其余解析器、SavvyCAN UI/连接驱动/固件仓库与图片；FlexRay 协议规范 3.1.1 / ISO 17458 原文未归档。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
