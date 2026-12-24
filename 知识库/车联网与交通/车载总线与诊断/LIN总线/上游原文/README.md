# 上游原文归档说明：LIN 总线

本目录保存 [LIN 总线机制与源码拆解](../机制与源码拆解.md) 引用的上游源码、配置样例、Wireshark 解析器与许可原件，按原字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：`linux-lin` 为 GPL-2.0-or-later（及其 `lin_config` 部分 GPL-2.0-or-later OR BSD-3-Clause），Wireshark 为 GPL-2.0-or-later；两者均**独立归档，不并入自写 MIT 内容**，保留源文件版权/SPDX 头与许可文本。
- 证据状态：`文档核对`（未编译 `sllin`/`lin_config`、未加载内核模块、未运行 Wireshark 抓包）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag / 分支与提交 commit | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `linux-lin/` | lin-bus/linux-lin，<https://github.com/lin-bus/linux-lin> | 分支 `master`，commit `98d86acb69e2030e9ad8c1537df07a70ad4173c9`（2026-03-23） | 源码头 GPL-2.0-or-later（`sllin.c` 第 8–25 行、`MODULE_LICENSE("GPL")`；`lin_config` 头为 GPL-2.0-or-later OR BSD-3-Clause）。仓库无顶层 LICENSE 文件；附 `GPL-2.0-or-later.txt` 为标准许可文本，取得自 SPDX license-list-data `text/GPL-2.0-or-later.txt` | 6 |
| `wireshark/` | wireshark/wireshark，<https://github.com/wireshark/wireshark> | 分支 `master`，commit `770e4131e6513d1b5f956fb2ec7a39f417e7fc0c`（2026-12-23） | GPL-2.0-or-later（源文件 SPDX；`COPYING` 为 GPLv2 全文） | 2 |

说明：`linux-lin` 仓库没有提供许可文件，也未虚构其 LICENSE；`GPL-2.0-or-later.txt` 是文件头所引用许可的标准文本补充归档，不代表上游仓库原文件。

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键函数/宏 | 对应主文档小节 |
| --- | --- | --- | --- |
| `linux-lin/sllin/sllin.c` | `sllin/sllin.c` | TTY 线路规程实现：`sllin_id_parity_table[]`（L242）、`sllin_checksum()`（L804–823，Classic/Enhanced 起点差异与进位卷回）、`sllin_setup_msg()`（L827–856，Sync `0x55` 与 PID 组装）、`sllin_rx_validate()`（L874–906，校验回退与错误上报）、`sllin_send_break_by_baud()`/`by_usleep()`/`sllin_send_break()`（L1132–1210） | 1.1、1.2 |
| `linux-lin/sllin/linux/lin_bus.h` | `sllin/linux/lin_bus.h` | `LIN_ID_MASK 0x3f`、`LIN_DEFAULT_BAUDRATE 19200`、`LIN_CANFR_FLAGS_OFFS 6`、`LIN_CHECKSUM_EXTENDED`、错误标志 `LIN_ERR_RX_TIMEOUT/CHECKSUM/FRAMING`（L4–21） | 1.1、1.2 |
| `linux-lin/lin_config/src/lin_config.c` | `lin_config/src/lin_config.c` | `lin_config` 主流程：`linc_parse_configuration()`（L147）、`pcl_config()`（L163）、`sllin_config()`（L165/168）、`LIN_EXIT_OK` 不 daemonize（L173） | 1.3 |
| `linux-lin/lin_config/src/pcl_config.h` | `lin_config/src/pcl_config.h` | PCAN-LIN 串口配置帧 `pcl_packet_t`、STX `0x2`、异或校验说明（L1–50） | 1.3 |
| `linux-lin/lin_config/examples/master_slave.pclin` | `lin_config/src/../examples/master_slave.pclin` | PCLIN 配置样例：LIN `Baudrate=19200`、`Master_Status=1`、`Scheduler_Entries`（L25–31：5 个 `Entry Time="500"`，ID 1/2/4/8/16）、`SlaveId_Data` 与 `Frame_Configuration`（L32–49） | 1.3 |
| `linux-lin/misc/lin-parity/lin-id-parity.c` | `misc/lin-parity/lin-id-parity.c` | 6 位 LIN ID 的 P0/P1 奇偶生成公式（L5–10） | 1.1 |
| `wireshark/epan/dissectors/packet-lin.c` | `epan/dissectors/packet-lin.c` | `dissect_lin()`（L416）读取封装头、`lin.checksum_type`/`lin.frame_id`/`lin.frame_parity`/`lin.checksum`（L449–456）、错误字段（L541–546）、事件与休眠常量（L83–99） | 1.1–1.4 |
| `wireshark/epan/dissectors/packet-lin.h` | `epan/dissectors/packet-lin.h` | `LIN_FRAME_ID_MASK 0x3f`、诊断帧 `LIN_DIAG_MASTER_REQUEST_FRAME 0x3c`/`LIN_DIAG_SLAVE_RESPONSE_FRAME 0x3d`、错误位与事件常量（L16–46） | 1.1、1.4 |
| `linux-lin/README.md` | `README.md` | sllin 能力与构建前提说明 | 1.1 |
| `linux-lin/GPL-2.0-or-later.txt` | 非上游文件 | SPDX 标准 GPL-2.0-or-later 文本（源文件头引用，补充归档） | 来源与许可 |
| `wireshark/COPYING` | `COPYING` | GPLv2 许可全文 | 来源与许可 |

## 排除范围与校验

- 排除了 `linux-lin` 的 rest of `lin_config/src`（如 `linc_parse_xml.c`、`pcl_config.c` 仅在主文档中按原仓库路径引用，未复制以控制归档文件数）、其他 `misc/` 示例与图片；排除了 Wireshark 其余源码与构建文件。
- 未归档 LIN 2.2A / ISO 17987 标准文本与 LDF 样例；标准条款与 LDF 元素写卡时核对。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
