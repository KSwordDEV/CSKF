# 上游原文归档说明：CAN 与 CAN FD

本目录保存 [CAN 与 CAN FD 机制与源码拆解](../机制与源码拆解.md) 引用与核对的上游源码、头文件、许可与说明原件，按原字节复制，未做翻译、注释或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：`can-utils` 为 GPL-2.0-only 或 BSD-3-Clause 双许可，SavvyCAN 为 MIT；上游原文**独立归档，不并入自写 MIT 内容**，保留原版权头与许可文本。
- 证据状态：`文档核对`（未编译 `can-utils`、未运行 SavvyCAN、未连接物理 CAN/CAN FD 总线）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag / 分支与提交 commit | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `can-utils/` | linux-can/can-utils，<https://github.com/linux-can/can-utils> | tag `v2023.03`，commit `cfe41963f3425e9adb01a70cfaddedf5e5982720` | GPL-2.0-only 或 BSD-3-Clause（SPDX；`LICENSES/GPL-2.0-only.txt`、`LICENSES/BSD-3-Clause`、`LICENSES/Linux-syscall-note.txt`） | 6 |
| `SavvyCAN/` | collin80/SavvyCAN，<https://github.com/collin80/SavvyCAN> | 分支 `QT6WIP`，commit `39045e315d5993e406ddfce0295182cb221c87f9`（2026-12-09） | MIT（`LICENSE`） | 2 |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键定义 | 对应主文档小节 |
| --- | --- | --- | --- |
| `can-utils/include/linux/can.h` | `include/linux/can.h` | `CAN_MAX_DLC/CANFD_MAX_DLC/CAN_MAX_DLEN/CANFD_MAX_DLEN`、`struct can_frame`（含 `len8_dlc`）、`struct canfd_frame`、`CANFD_BRS 0x01`/`CANFD_ESI 0x02`/`CANFD_FDF 0x04`、`CAN_MTU`/`CANFD_MTU`（L89–217） | 1.1、1.2 |
| `can-utils/include/linux/can/error.h` | `include/linux/can/error.h` | 错误类别掩码（`CAN_ERR_BUSOFF 0x40`、`CAN_ERR_BUSERROR 0x80`、`CAN_ERR_CNT 0x200` 等）、控制器 `RX_PASSIVE/TX_PASSIVE`（超过 127）、协议错误类型与位置（L47–110） | 1.4 |
| `can-utils/include/linux/can/netlink.h` | `include/linux/can/netlink.h` | `struct can_bittiming`（`bitrate`/`sample_point`/`tq`/`prop_seg`/`phase_seg1`/`phase_seg2`/`sjw`/`brp`）、`can_bittiming_const`、控制器模式 `CAN_CTRLMODE_FD 0x20`/`FD_NON_ISO 0x80`（L31–105） | 1.3 |
| `can-utils/lib.c` | `lib.c` | `parse_canframe()`（L156 起，经典/扩展/RTR/CAN FD `##<flags>` 解析）、`sprint_canframe()`（L271 起）、`snprintf_can_error_frame()`（L636 起，错误帧 data 字段解码） | 1.1、1.4、1.5 |
| `can-utils/candump.c` | `candump.c` | `CAN_RAW_FD_FRAMES` 开启（L590–591）、按 `CANFD_MTU` 取 `CANFD_MAX_DLEN`（L740–741）、`-x` 帮助的 rx/tx/brs/esi 说明（L144） | 1.1、1.5 |
| `can-utils/canframelen.c` | `canframelen.c` | `can_frame_dbitrate_length()`（L239 起，BRS 数据段长度）、`can_frame_length()`（L255 起，CAN FD 估算与经典帧 47/67/55/80 位基线、`CFL_EXACT` 对 CAN FD 返回 0） | 1.2 |
| `SavvyCAN/can_structs.h` | `can_structs.h` | `FrameType`（`CANFDDataFrame=0x1`，L43–52）、FD 长度校验（L439–440）、FD 与 BRS/ESI 关系说明（L128–132） | 1.1、1.5 |
| `SavvyCAN/framefileio.cpp` | `framefileio.cpp` | `CANFD` 记录解析与写出（L1931–2025 读取 `BRS`/`ESI`/`DataLength`；L2141–2150 写出 `Flags: EDL 0x1000 / BRS 0x2000 / ESI 0x4000`） | 1.5 |
| `can-utils/README.md` | `README.md` | SocketCAN 工具清单与用途说明 | 来源与许可 |
| `can-utils/LICENSES/*` | `LICENSES/` | GPL-2.0-only、BSD-3-Clause、Linux-syscall-note 许可全文 | 来源与许可 |
| `SavvyCAN/LICENSE` / `README.md` | `LICENSE`、`README.md` | MIT 许可全文；支持的日志格式（含 CANDump/Kayak 只读） | 来源与许可 |

## 排除范围与校验

- 排除了 `can-utils` 其余工具（`cansend.c`、`canfdtest.c`、`cangen.c`、`calc-bit-timing/` 等）、`include/linux/can/raw.h` 与系统头文件；排除了 SavvyCAN 的 UI、连接驱动与 Qt 资源文件。`framefileio.cpp` 约 202 KB，未超过单文件 5 MB 上限。
- ISO 11898-1:2015 与 ISO 11898-2:2016 标准原文未归档；主文档标注条款号写卡时核对。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
