# JTAG/SWD 协议、调试认证与 OpenOCD 0.12.0 目标配置逐段注释（R-DEEP-069）

## 1. 标题与范围

本文对应 RED-HANDOFF 的 R-DEEP-069，补 [JTAG调试.md](../命令卡/固件命令卡/JTAG调试.md)（R-HW-05）只给命令、不讲机理的空白。范围包括 IEEE 1149.1 TAP 状态机与 IDCODE、ARM Debug Interface（ADI v5/v6）DP/AP 与 SWD 传输、Secure Debug 解锁的认证边界，以及对 OpenOCD v0.12.0 `tcl/target/stm32f1x.cfg` 的逐段注释。

- 上游原文：全部引用文件均在 [上游原文/OpenOCD/](上游原文/OpenOCD/)，来源、提交、许可与文件说明见 [上游原文/README.md](上游原文/README.md)，校验值见 [上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。下文行号均指该目录内原仓库路径。
- 证据状态：**静态摘录**。逐条对照固定提交 v0.12.0 源码与 Tcl 脚本读取，未连接真实调试探针或芯片，未实测任何解锁流程；Secure Debug 的厂商专有解锁寄存器与命令为文档级机制说明，标注「写卡时核对」。
- 安全边界：仅用于自有或已书面授权的隔离板卡与一次性测试板；不提供绕过第三方芯片读保护、克隆原厂认证凭据或擦除生产安全调试熔丝的步骤。

## 2. 机制与材料拆解

### 2.1 IEEE 1149.1 TAP：状态机、IDCODE 与指令/数据寄存器

JTAG 的核心是 TAP（Test Access Port）控制器：TCK 每个上升沿按 TMS 电平在 16 个状态间迁移；TMS 连续 5 个时钟为高必进 `Test-Logic-Reset`，这是复位扫描链、恢复未知状态的标准手段。OpenOCD 将其封装为 `jtag_add_tlr()`（见 [上游原文/OpenOCD/tcl/target/stm32f1x.cfg](上游原文/OpenOCD/tcl/target/stm32f1x.cfg) 所依赖的 JTAG 传输；本目录归档的 [swd.h](上游原文/OpenOCD/src/jtag/swd.h):192-211 同样用「至少 5 个 TMS=1 周期」把 TAP 置回 Test-Logic-Reset）。

扫描链识别依赖 IDCODE 寄存器：`stm32f1x.cfg` 对 JTAG 与 SWD 采用不同期望值，正是因为在 JTAG 模式下读到的是 CPU TAP 的 IDCODE，而在 SWD 模式下读到的是 SW-DP 的 IDCODE：

> `tcl/target/stm32f1x.cfg:36-46`：`# See STM Document RM0008 Section 26.6.3` → `set _CPUTAPID 0x3ba00477`（JTAG），`# this is the SW-DP tap id not the jtag tap id` → `set _CPUTAPID 0x1ba01477`（SWD）。

裁决要点：`TAP ... does not have valid IDCODE (idcode=0x0)` 只能说明未收到有效 IDCODE 响应（供电、共地、引脚、频率或传输模式错误均会导致），不能据此判定芯片损坏。TAP 的 `IR` 长度在配置里用 `-irlen 4 -ircapture 0x1 -irmask 0xf` 声明，边界扫描链另可挂 `-irlen 5` 的 `bs` TAP（L48–53）。

### 2.2 ARM ADI v5/v6：DP/AP 分层与 JTAG/SWD 双传输

[adi_v5_jtag.c](上游原文/OpenOCD/src/target/adi_v5_jtag.c):37-60 给出 JTAG-DP 的寄存器地址与读写方向划分：`#define JTAG_DP_ABORT 0xF8`，并有 `case DP_ABORT:` / `case DP_CTRL_STAT:` 的选通分支；传输因 `SSTICKYORUN` 等粘滞状态需要 `jtagdp_transaction_endcheck()`（L632-669）读回 `DP_CTRL_STAT` 并写 `SSTICKYERR | SSTICKYORUN` 清除。

[adi_v5_swd.c](上游原文/OpenOCD/src/target/adi_v5_swd.c):10-23 的文件头直接点明规范对应关系：

> `for details, see "ARM IHI 0031A" ARM Debug Interface v5 Architecture Specification especially section 5.3 for SWD protocol and "ARM IHI 0074C" ARM Debug Interface Architecture Specification ADIv6.0`

SWD 用 2 线（SWCLK/SWDIO）替代 JTAG 的多线 TAP 扫描，命令字节位域见 [swd.h](上游原文/OpenOCD/src/jtag/swd.h):13-23：`START` 恒为 1、`APnDP` 区分 AP/DP 访问、`RnW` 区分读写、`A[3:2]` 编码寄存器地址、`PARITY` 为 `APnDP|RnW|A32` 的奇校验；随后是 TRN、3 位 ACK、TRN。ACK 映射见 L72-84：`SWD_ACK_OK` → `ERROR_OK`，`SWD_ACK_WAIT` → `ERROR_WAIT`，`SWD_ACK_FAULT` → `ERROR_SWD_FAULT`，其余 → `ERROR_SWD_FAIL`（协议或校验错误）。

线复位与模式切换序列在 [swd.h](上游原文/OpenOCD/src/jtag/swd.h):91-144 给出精确位模式（LSB 先发）：

- `swd_seq_line_reset`：至少 50 个 SWCLK 周期 SWDIO 拉高，再至少 2 个空闲低周期（L98-104）。
- `swd_seq_jtag_to_swd`：≥50 个高周期 + 16 位切换序列 `0x9e, 0xe7` + 线复位（L115-125）。
- `swd_seq_swd_to_jtag`：≥50 个高周期 + `0x3c, 0xe7` + ≥5 个高周期使 TAP 回到 Test-Logic-Reset（L136-144）。
- 休眠唤醒见 L161-190：128 位 selection alert 序列 + 4 个低周期 + 8 位激活码 `0x1a`（SWD）。

ADI v6 相对 v5 的关键差异是 AP 地址空间与多 DP 选择：[arm_adi_v5.c](上游原文/OpenOCD/src/target/arm_adi_v5.c):1057-1087 的 `_dap_get_ap` 在 `is_adiv6(dap)` 为真时遍历 `DP_APSEL_MAX` 槽位按 64 位 `ap_num` 匹配/分配，注释 `/* ADIv5 */` 分支则直接以 `ap[ap_num]` 索引；L1179 通过 `dap_dp_read_atomic(dap, DP_BASEPTR0, &baseptr_lower)` 读取 APv2 基址指针。[adi_v5_swd.c](上游原文/OpenOCD/src/target/adi_v5_swd.c):179-207 在 `LINE_RESET` 后写 `DP_TARGETSEL`（`dap->multidrop_targetsel`），对应 ADIv6 多降顺序（multidrop）选择；L62-63 的 `swd_cmd_returns_ack()` 还注明 `/* DPv2 does not reply to DP_TARGETSEL write cmd */`，因此该命令的 ACK 不参与校验。

### 2.3 Secure Debug 解锁：认证发生在 DP 之前

Secure Debug（ARM Debug Authentication / 厂商 Secure Debug 或 RDP Level 2 等）要求在 DP/AP 寄存器访问之前完成外部调试器与芯片的认证：芯片持有不可读的私钥或预置公钥哈希，调试器需用授权令牌/证书链完成质询-响应，认证成功后才临时开放 Debug Access Port；生命周期状态与单次/限时解锁策略决定能否再次锁定。未授权连接只会被拒绝或保持锁定，不应通过反复施加复位、毛刺或擦除选项字节来强行开放（那属于 [故障注入与防护.md](../芯片级攻击/故障注入与防护.md) 的独立靶场主题）。

本文归档的 OpenOCD 源码未实现厂商专有解锁令牌交换；具体寄存器、证书格式、解锁命令与熔丝副作用**写卡时核对**对应芯片参考手册与调试认证规范（ARM IHI 0074C 及厂商文档，专有规范原文未取得，不在本库归档）。

## 3. OpenOCD 0.12.0 目标配置逐段注释：`tcl/target/stm32f1x.cfg`

以下按 [stm32f1x.cfg](上游原文/OpenOCD/tcl/target/stm32f1x.cfg) 原始行号分段注释，所有 `<...>` 为按板卡替换的占位符。

| 行号 | 原文要点 | 注释与核对点 |
| --- | --- | --- |
| L1–9 | `SPDX-License-Identifier: GPL-2.0-or-later`；`source [find target/swj-dp.tcl]`、`source [find mem_helper.tcl]` | 引入双模 DP 构造函数；[swj-dp.tcl](上游原文/OpenOCD/tcl/target/swj-dp.tcl):23-37 先检查 `transport select`，`swj_newdap` 按 `using_jtag`/`using_swd` 分别 `jtag newtap` 或 `swd newdap`，且注释明确 SWD 下 `irlen` 等参数被忽略。 |
| L11–17 | `_CHIPNAME` 可由外部 `CHIPNAME` 覆盖，默认 `stm32f1x`；`_ENDIAN little` | 一板多芯片时通过 `-c "set CHIPNAME <CHIPNAME>"` 隔离命名，避免 TAP/目标/flash 名称冲突。 |
| L19–25 | `_WORKAREASIZE` 默认 `0x1000`（4 kB，部分 STM32F100 容量） | work-area 是烧写时放在 RAM 中的缓存区，不是普通内存读写窗口；容量不足需按芯片 SRAM 映射与烧写算法核对。 |
| L27–33 | `_FLASH_SIZE` 可由 `FLASH_SIZE` 覆盖，默认 `0` 表示自动探测 | 自动探测依赖 flash 识别；读保护芯片可能返回错误容量，此时应按参考手册显式指定，不把探测值当可信事实。 |
| L35–46 | `CPUTAPID` 可覆盖；JTAG `0x3ba00477`、SWD `0x1ba01477` | 两个 ID 分别对应 CPU TAP 与 SW-DP，不能混用；错误 ID 会在 `init` 阶段报 IDCODE 不匹配。 |
| L48–49 | `swj_newdap $_CHIPNAME cpu -irlen 4 -ircapture 0x1 -irmask 0xf -expected-id $_CPUTAPID`；`dap create $_CHIPNAME.dap -chain-position $_CHIPNAME.cpu` | 先建立 DP/TAP，再在同一 chain-position 上创建 DAP 对象；`-irlen 4` 只作用于 JTAG，SWD 时忽略。 |
| L51–53 | `if {[using_jtag]} { jtag newtap $_CHIPNAME bs -irlen 5 }` | 仅 JTAG 模式挂 5 位边界扫描 TAP；SWD 模式下不存在该 TAP，按 JTAG 链长度 assumptions 写脚本会失败。 |
| L55–58 | `target create $_TARGETNAME cortex_m -endian $_ENDIAN -dap $_CHIPNAME.dap`；`configure -work-area-phys 0x20000000 ... -work-area-backup 0` | 目标类型 `cortex_m` 决定寄存器与调试模式；`-work-area-backup 0` 表示不备份 RAM 内容，烧写会覆盖该区域，仅用于可牺牲的测试 RAM。 |
| L60–62 | `flash bank $_FLASHNAME stm32f1x 0x08000000 $_FLASH_SIZE 0 0 $_TARGETNAME` | 声明 flash 基址 `0x08000000` 与驱动 `stm32f1x`；地址与驱动必须匹配芯片，错误的 bank 声明会导致 `dump_image` 读到无效区域。 |
| L64–70 | `adapter speed 1000`；`adapter srst delay 100`；JTAG 下 `jtag_ntrst_delay 100` | 注释给出时钟约束 `# JTAG speed should be <= F_CPU/6. F_CPU after reset is 8MHz, so use F_JTAG = 1MHz`；不稳定时先降频再查接线。 |
| L72–78 | `reset_config srst_nogate`；非 HLA 时 `cortex_m reset_config sysresetreq` | `srst_nogate` 表示 nSRST 不门控 JTAG 信号；若未接硬件 SRST，退到 `SYSRESETREQ` 软复位，低电平/复位保持状态会影响 IDCODE 探测。 |
| L80–84 | `examine-end` 事件执行 `mmw 0xE0042004 0x00000307 0` | 置位 DBGMCU_CR 的 `DBG_WWDG_STOP | DBG_IWDG_STOP | DBG_STANDBY | DBG_STOP | DBG_SLEEP`，使暂停调试时看门狗与低功耗不打断会话；这是**对目标寄存器的写操作**，只读转储前应评估是否允许。 |
| L86–98 | `tpiu create ... -ap-num 0 -baseaddr 0xE0040000`；`pre-enable` 事件 `mmw 0xE0042004 0x00000020 0` | 配置 TPIU 跟踪端口并置 `TRACE_IOEN` 为异步模式；同样会写 DBGMCU_CR，不需要 SWO 跟踪时可裁剪该段。 |

逐段注释的实践含义：目标配置不是纯声明文件，`examine-end` 与 `pre-enable` 会在 `init`/跟踪使能时改写目标寄存器。授权只读取证应先审阅事件钩子，再决定是否使用原样目标脚本或裁剪版。

## 4. 检测观测与核对清单

| 观测面 | 信号 / 字段 | 判读与误报边界 |
| --- | --- | --- |
| 物理与 USB | 探针接入、`lsusb` 新设备、udev 规则命中、`openocd`/`pyocd`/`st-flash` 进程启动、USB 端点读写 | 开发板日常烧录与授权调试同样产生这些信号；须结合任务窗口、探针序列号、板卡资产归属核对，不能单独定性为攻击。 |
| 调试链路状态 | IDCODE 值、TAP/DP 期望 ID 不符、`Error: open failed`、`SWD_ACK_WAIT`/`SWD_ACK_FAULT`、`SSTICKYORUN` | IDCODE 不匹配多为接线/供电/频率/传输模式问题；`WAIT` 表示目标忙，`FAULT` 表示访问被拒或权限不足，两者都可能是 Secure Debug 锁定，需查芯片安全状态再判断。 |
| 目标设备侧 | 复位/暂停事件、DBGMCU_CR 写入、调试认证请求与拒绝计数、安全生命周期状态变更 | 认证拒绝计数突增、连续多次线复位可能对应探测行为；但产线测试与固件升级也会复位并写 DBGMCU_CR，需与维护窗口对齐。 |
| 主机侧文件 | 转储文件写入、OpenOCD 日志、telnet/GDB 会话连接记录 | 转储文件应落在隔离目录并记录 SHA-256；不能把生成的空文件当有效备份。 |

核对清单：

1. 先核对目标电压与探针输入耐压、共地、SWDIO/SWCLK/JTAG 引脚定义，再执行 `init`。
2. 记录 `openocd --version`、适配器脚本、目标脚本与 `adapter speed`，复核 IDCODE 与传输模式（JTAG/SWD）一致。
3. 审阅目标脚本 `examine-end`、`pre-enable` 等事件是否改写目标寄存器；只读场景明确允许或裁剪。
4. 若启用 Secure Debug，核对认证方式、令牌有效期与解锁后重新锁定策略；不要以擦除/熔断方式解除读保护。
5. ATT&CK ID：**写卡时核对**（物理调试接口接入与解锁在 ATT&CK 企业版中无稳定一一对应条目，按具体场景映射需现场复核）。

## 5. 来源与许可

- 上游项目：OpenOCD v0.12.0，`https://github.com/openocd-org/openocd`，tag `v0.12.0`，固定提交 `9ea7f3d647c8ecf6b0f1424002dfc3f4504a162c`；取得时间 2026-12-24；许可 `GPL-2.0-or-later`（`COPYING`、`LICENSES/preferred/GPL-2.0`）。上游原文独立归档于 [上游原文/OpenOCD/](上游原文/OpenOCD/)，不并入自写 MIT 内容。
- 规范引用：ARM IHI 0031（ADI v5）、ARM IHI 0074C（ADI v6.0）与 STM32 RM0008 第 26.6.3 节由上游代码注释直接提及；本文未归档厂商专有规范原文，相关寄存器与解锁命令标注「写卡时核对」。
- 适用条件：仅用于隔离授权靶场与自有板卡的机理核对；证据状态 **静态摘录**，未做真实硬件连接与解锁实测。本文补写部分采用 MIT 许可。
