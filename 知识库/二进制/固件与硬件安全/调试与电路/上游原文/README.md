# 上游原文：OpenOCD v0.12.0 调试链路与目标配置

- 来源项目：Open On-Chip Debugger（OpenOCD）
- 来源 URL：`https://github.com/openocd-org/openocd`（tag `v0.12.0`）
- 固定提交：`9ea7f3d647c8ecf6b0f1424002dfc3f4504a162c`
- 取得时间：2026-12-24（`git clone --depth 1 --branch v0.12.0`）
- 许可：`SPDX-License-Identifier: GPL-2.0-or-later`，全文见 `OpenOCD/COPYING` 与 `OpenOCD/LICENSES/preferred/GPL-2.0`
- 适用条件：仅作协议、状态机与配置脚本的静态核对与教学摘录；**独立归档，不并入自写 MIT 内容**。使用或再分发须遵守 GPL-2.0-or-later，原文不做修改。

## 文件说明

| 相对路径 | 用途 |
| --- | --- |
| `OpenOCD/tcl/target/stm32f1x.cfg` | STM32F1 目标配置：SWJ-DP、TAP ID、cortex_m 目标、flash bank、work-area、复位与 `examine-end` 事件 |
| `OpenOCD/tcl/target/swj-dp.tcl` | `swj_newdap` 实现，声明 JTAG/SWD 双模 DP 与 `dap create` 依赖 |
| `OpenOCD/src/jtag/swd.h` | SWD 命令字节位域、奇偶校验、ACK 映射与 line reset / JTAG-to-SWD / dormant 切换序列 |
| `OpenOCD/src/target/adi_v5_swd.c` | SWD 传输层：LINE_RESET、`DP_TARGETSEL`、sticky 错误清除、JTAG/SWD 模式切换 |
| `OpenOCD/src/target/adi_v5_jtag.c` | JTAG-DP 传输层：IR/DR 扫描、DP/AP 访问、`SSTICKYORUN` 检查 |
| `OpenOCD/src/target/arm_adi_v5.c` | ADI v5/v6 共享 DP/AP 语义：`_dap_get_ap` 的 ADIv6 分支、`DP_BASEPTR0` 读取 |
| `OpenOCD/COPYING`、`OpenOCD/LICENSES/preferred/GPL-2.0` | 许可证与许可声明 |

SHA-256 清单见同目录 [SHA256SUMS.txt](SHA256SUMS.txt)。
