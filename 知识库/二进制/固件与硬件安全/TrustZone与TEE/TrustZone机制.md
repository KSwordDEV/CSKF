# ARM TrustZone 与 TEE：安全/非安全世界、SCR_EL3、TZASC/TZPC、SMC 与安全启动链

## 1. 标题与范围

本文对应红队补缺条目 R-DEEP-060，整理 ARM TrustZone 的架构边界与在 TF-A v2.13 中的落地方式：AArch64 安全/非安全状态与 EL3 Monitor、`SCR_EL3` 关键控制位、TZASC 与 TZPC 两类内存/外设隔离控制器、SMCCC/SMC 调用约定、EL3 运行时服务与 SPD（以 OP-TEE 为例）切换流程，以及 Trusted Board Boot 安全启动链。与 R-DEEP-055（SMM 隔离）按“受保护执行环境的边界与配置核对”对照。

- 上游原件位置与许可：[上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。文内 TF-A 行号均指 `上游原文/TF-A/` 内副本对应原仓库路径的行号。
- 证据状态：**静态摘录**。TF-A 源码与设计文档按固定 tag 静态读取；未编译 TF-A、未启动 QEMU 或开发板，未烧写任何熔丝/OTP，未采集真实启动日志。
- 安全边界：仅在隔离 QEMU（`-machine virt,secure=on`）或一次性授权开发板上操作；不读取生产设备熔丝、不尝试绕过第三方设备的 TrustZone/TEE。仿真与 QEMU 基础用法见 [固件仿真.md](../命令卡/固件命令卡/固件仿真.md) 与 [qemu-user.md](../命令卡/固件命令卡/qemu-user.md)。
- ARM 官方架构规范（Arm Architecture Reference Manual DDI 0487、SMC Calling Convention DEN 0028）为非再分发文档且本次访问 developer.arm.com 时 TLS 连接失败，未归档原文；本文以 Arm 官方开源参考实现 TF-A v2.13 的源码与设计文档作为可核对摘录，并标注规范编号。

## 2. 机制与材料拆解

### 2.1 AArch64 启动阶段与安全/非安全状态

AArch64 中 EL3 位于最高异常级且始终属于安全状态，负责在安全 EL1/EL0 与非安全 EL1/EL2/EL0 之间切换；低异常级的 `ELR_EL3`/`SPSR_EL3`、安全配置寄存器和异常向量由 EL3 Monitor 控制（架构语义见 Arm DDI 0487，具体位定义以架构手册为准）。TF-A 设计文档 [firmware-design.rst](上游原文/TF-A/docs/design/firmware-design.rst) 给出 AArch64 冷启动五阶段（L49–56）：

```text
- Boot Loader stage 1 (BL1) *AP Trusted ROM*
- Boot Loader stage 2 (BL2) *Trusted Boot Firmware*
- Boot Loader stage 3-1 (BL31) *EL3 Runtime Software*
- Boot Loader stage 3-2 (BL32) *Secure-EL1 Payload* (optional)
- Boot Loader stage 3-3 (BL33) *Non-trusted Firmware*
```

文档 L65–75 说明平台内存分区：非安全与安全均可访问的 SRAM/ROM/DRAM、仅安全可访问的 trusted SRAM/ROM；Arm 参考平台用 TrustZone Controller（TZC）在 DRAM 中划出仅安全可访问的区域。`BL31` 在 EL3 执行并实现运行时服务（PSCI、SMC 处理、SPD），`BL32` 是可选的安全 EL1 负载（如 OP-TEE），`BL33` 是非安全世界引导程序（U-Boot/EDK2）。

### 2.2 SCR_EL3：EL3 对低异常级安全状态的路由

[arch.h](上游原文/TF-A/include/arch/aarch64/arch.h) L622–668 定义 `SCR_EL3` 位域（节选）：

```c
#define SCR_NS_BIT      (UL(1) << 0)   /* 低异常级下一状态为非安全 */
#define SCR_IRQ_BIT     (UL(1) << 1)   /* IRQ 路由到 EL3 */
#define SCR_FIQ_BIT     (UL(1) << 2)   /* FIQ 路由到 EL3 */
#define SCR_EA_BIT      (UL(1) << 3)   /* 外部中止路由到 EL3 */
#define SCR_SMD_BIT     (UL(1) << 7)   /* 禁用 SMC */
#define SCR_HCE_BIT     (UL(1) << 8)   /* 使能 HVC */
#define SCR_SIF_BIT     (UL(1) << 9)   /* 安全指令取指限制 */
#define SCR_RW_BIT      (UL(1) << 10)  /* 低异常级为 AArch64 */
#define SCR_ST_BIT      (UL(1) << 11)
#define SCR_TWI_BIT     (UL(1) << 12)  /* WFI 陷入 */
#define SCR_TWE_BIT     (UL(1) << 13)  /* WFE 陷入 */
#define SCR_TERR_BIT    (UL(1) << 15)  /* 触发外部中止到 EL3 */
#define SCR_APK_BIT     (UL(1) << 16)  /* 物理地址访问限制（FEAT_RME） */
#define SCR_API_BIT     (UL(1) << 17)
#define SCR_EEL2_BIT    (UL(1) << 18)  /* 启用 EL2 */
#define SCR_FIEN_BIT    (UL(1) << 21)
```

另有 `SCR_EnSCXT_BIT`（L650）、`SCR_FGTEN_BIT`（L648）、`SCR_ATA_BIT`（L649）等较新扩展位。核对要点：`NS=0` 时低异常级为安全状态，`NS=1` 为非安全状态；`IRQ/FIQ/EA` 位决定异常是否由 EL3 接管，若安全世界负载（如 OP-TEE）依赖 S-EL1 FIQ 通知，需靠 SPD 注册的 S-EL1 中断处理接管（见 2.4）；`SMD=1` 会禁用 SMC，使普通世界无法通过 SMC 进入 EL3 服务，误配置会直接导致 PSCI/OP-TEE 调用失败。非安全世界无法直接读取 `SCR_EL3`，只能通过固件源码、构建配置或经授权的调试器核对。

### 2.3 TZASC 与 TZPC：内存与外设隔离不是核心指令集自动完成

TrustZone 的“安全世界隔离”依赖平台控制器落实地址与外设权限，ARM 核心只提供安全状态与访问属性：

1. **TZASC（TrustZone Address Space Controller，如 TZC-380/TZC-400）**：对 DRAM 地址区间编程安全/非安全读写权限。TF-A [tzc380.c](上游原文/TF-A/drivers/arm/tzc/tzc380.c) 中 `tzc380_init`（L50–63）从 `BUILD_CONFIG` 解析地址宽度与区域数；`tzc380_configure_region`（L83–92）依次写 `REGION_SETUP_LOW`、`REGION_SETUP_HIGH` 和 `REGION_ATTRIBUTES`：

```c
void tzc380_configure_region(uint8_t region, uintptr_t region_base, unsigned int attr)
{
    assert(tzc380.base != 0U);
    assert(region < tzc380.num_regions);
    tzc380_write_region_base_low(tzc380.base, region, addr_low(region_base));
    tzc380_write_region_base_high(tzc380.base, region, addr_high(region_base));
    tzc380_write_region_attributes(tzc380.base, region, attr);
}
```

   `tzc380_set_action`（L94–104）设置越权访问动作，源码注释明确说明当前未提供中断/异常陷阱处理、interrupt action 未测试：

```c
    /*
     * - Currently no handler is provided to trap an error via interrupt
     *   or exception.
     * - The interrupt action has not been tested.
     */
    tzc380_write_action(tzc380.base, action);
```

2. **TZPC（TrustZone Protection Controller）**：为外设/总线主设备分配安全或非安全属性（ARMv7 常见为 TZPC；Armv8 平台通常使用 SoC 自定义 TZPC/防火墙或扩展 TZPC）。TF-A v2.13 主线没有通用 TZPC 驱动，归档副本中只有 STM32 ETZPC 实现 [etzpc.c](上游原文/TF-A/drivers/st/etzpc/etzpc.c)：按外设 ID 计算 `DECPROT` 寄存器偏移并配置属性（`etzpc_configure_decprot` L93–105）、读取属性（L112–125），另有锁定位防止运行期改写（L23、L32、L127 起的 `etzpc_lock_decprot`）。数据手册中的外设 ID 映射需查具体 SoC TRM。

核对边界：TZASC/TZPC 属于平台实现而非 ARM 架构固定寄存器；QEMU virt 的 TZC/安全内存布局与真实 SoC 不同，不能把某一驱动的区域数量、基址或锁定行为外推到其他芯片。若 TZASC 未正确覆盖安全 DRAM，或外设未被 TZPC 标记为安全，安全世界内存/外设可能暴露给非安全世界。

### 2.4 SMC 约定与 EL3 运行时服务

非安全/安全低异常级通过 `SMC` 指令请求 EL3 服务，调用约定由 SMCCC 定义函数 ID 布局、Owning Entity Number、Fast/Yielding 调用类型、SMC32/SMC64 与 x0–x7 传参。TF-A [firmware-design.rst](上游原文/TF-A/docs/design/firmware-design.rst) L817–866 说明了 EL3 运行时服务框架与 SPD 的角色：

> Software executing in the non-secure state and in the secure state at exception levels lower than EL3 will request runtime services using the Secure Monitor Call (SMC) instruction. These requests will follow the convention described in the SMC Calling Convention PDD (SMCCC).

- 标准服务（Standard Service）中首先是 PSCI。归档的 [std_svc_setup.c](上游原文/TF-A/services/std_svc/std_svc_setup.c) 中 `std_svc_setup`（L39–53）调用 `psci_setup` 完成 PSCI 与 EL3 架构初始化；`std_svc_smc_handler`（L96 起，PSCI 分发见 L110–148）在 SMC 入口按 `SMC_32` 截断参数高位后，用 `is_psci_fid` 分发到 `psci_smc_handler`。
- 安全 EL1 负载（Trusted OS/TA）需要 Secure-EL1 Payload Dispatcher（SPD）配合。对 OP-TEE，TF-A 归档的 [opteed_main.c](上游原文/TF-A/services/spd/opteed/opteed_main.c) 顶部注释（L8–16）说明：SPD 注册为 EL3 运行时服务，负责初始化/维护与安全负载通信，并把发往 Trusted OS/TA 范围的 SMC 交给 SP 处理。
- `opteed_smc_handler`（L601–718）在 `is_caller_non_secure(flags)` 分支中（L618 起）：先保存非安全 EL1 系统寄存器上下文（L657–659），检查 `optee_vector_table`（L667–669），根据 `GET_SMC_TYPE(smc_fid)` 选择安全负载入口——Fast 调用进 `fast_smc_entry`，Yielding 调用进 `yield_smc_entry`（L689–695）：

```c
if (GET_SMC_TYPE(smc_fid) == SMC_TYPE_FAST) {
    cm_set_elr_el3(SECURE, (uint64_t)&optee_vector_table->fast_smc_entry);
} else {
    cm_set_elr_el3(SECURE, (uint64_t)&optee_vector_table->yield_smc_entry);
}
cm_el1_sysregs_context_restore(SECURE);
cm_set_next_eret_context(SECURE);
```

  随后把 x4–x7 从非安全上下文复制到安全上下文（L700–716），以 `SMC_RET4` 返回安全 EL1 执行（L718）；OP-TEE 完成后再次通过 SMC 返回 EL3，由 SPD 恢复非安全上下文。安全 EL1 中断路径由 `opteed_sel1_interrupt_handler`（L82–123）接管：断言中断来源为 `NON_SECURE`，保存 NS 上下文，将 `elr_el3` 指向 `fiq_entry` 并切回安全上下文。
- 对 `OP-TEE_ALLOW_SMC_LOAD`（ChromeOS 场景）的运行时加载，TF-A 文档 [optee-dispatcher.rst](上游原文/TF-A/docs/components/spd/optee-dispatcher.rst)（L9–24）明确风险提示：默认推荐的加载方式是启动时把 OP-TEE 作为 BL32 载荷；SMC 后加载依赖平台启动流程已在签名验证后先封闭攻击面，否则可能不安全。

### 2.5 Trusted Board Boot（TBB）安全启动链

[trusted-board-boot.rst](上游原文/TF-A/docs/design/trusted-board-boot.rst) L1–60 说明：TBB 通过 PKCS 公钥体系认证所有固件镜像直到非安全世界引导程序，建立 Chain of Trust（CoT）；信任锚是 Root of Trust Public Key（ROTPK）或其哈希（存于 trusted root-key storage registers；开发用途可把 ROTPK 哈希嵌入 BL1/BL2，仅限开发），以及假设位于 ROM 不可篡改的 BL1；其余组件为 X.509v3 证书（Key/Content 证书）和引导镜像。`auth-framework.rst` 描述认证框架按父镜像递归验证子镜像。

对应到启动链：BL1（ROM，信任根）加载并认证 BL2；BL2 依据证书/镜像描述符认证 BL31、BL32、BL33（及平台固件），BL31 在 EL3 建立运行时服务后按 SPD 进入 BL32/返回 BL33；BL33（非安全引导程序，如 U-Boot）之后的 OS 启动链需另做 verified boot（Android 设备见 [AVB与dm-verity.md](../Android启动链/AVB与dm-verity.md)）。核对点：必须确认生产配置启用 `TRUSTED_BOARD_BOOT`/`GENERATE_COT` 与对应 mbedTLS/密钥，且没有使用开发 ROTPK、没有保留可回退的未签名旧格式加载路径；TBB 的防回滚依赖 NV counter 认证方法（详见工程配置与防回滚条目）。

## 3. 检测观测与核对清单

| 核对项 | 观测信号/位置 | 通过标准 | 误报/边界 |
| --- | --- | --- | --- |
| 启动阶段与 SPD | TF-A 调试构建串口日志（`qemu_v8.mk` L150–169 设置 `LOG_LEVEL=40`）；FIP 内容（`fiptool info`） | BL1/BL2/BL31 日志连续；FIP 含期望的 BL31、BL32（如 `tee-header_v2`/pager/pageable）与 BL33；SPD 为 `opteed` | 不同平台日志前缀/级别不同；OP-TEE 未启用时无 BL32 属正常配置 |
| SMC 入口与安全负载 | QEMU 调试 `-d int` 观测异常向量；或授权板 EL3 调试器在 `opteed_smc_handler` 断点 | NS 发起的 OP-TEE SMC 由 EL3 进入 `fast_smc_entry`/`yield_smc_entry`，返回后 NS 上下文恢复 | 非 OP-TEE SMC（PSCI 等）不会进入 SPD；未带调试符号时地址需按 ELF 解析 |
| 安全内存划分 | 平台 TZASC 寄存器（经 EL3/授权调试器读取）；设备树/平台定义中的安全 DRAM 区间 | 仅安全区域对非安全访问拒绝（数据中止/总线错误）；安全负载地址落在安全区 | TZC 寄存器布局随 IP（380/400/DMC）变化；`tzc380_set_action` 注释提示部分动作未验证，不能假定所有平台都会中断告警 |
| 外设安全属性 | ETZPC/TZPC `DECPROT` 配置、锁定位；对应外设的 NS 访问结果 | 受保护外设 NS 访问被拒；锁定位已置位防止后续改写 | 仅适用于使用 ETZPC 的 STM32 平台；其他 SoC 的 TZPC/防火墙需查 TRM，不能套用 ETZPC 寄存器偏移 |
| TBB 配置 | TF-A 构建参数、`.fip`/证书（`trusted_key.crt`、`tos_fw_content.crt` 等）、启动日志认证阶段 | `TRUSTED_BOARD_BOOT=1`、`GENERATE_COT=1`、非开发 ROTPK/密钥；BL1→BL2→BL31/BL32/BL33 均验签成功 | QEMU 默认 `TF_A_TRUSTED_BOARD_BOOT ?= n`（`optee_build/qemu_v8.mk` L13）属开发默认；开发 ROTPK 仅限实验，不能当生产证据 |
| OP-TEE 是否运行 | 安全 UART 的 OP-TEE 启动横幅、Linux `dmesg` 中 OP-TEE 驱动探测、guest 内 `xtest` | `xtest` 返回成功，报告无 TA panic；`/dev/tee*` 出现 | 未构建/未启动 OP-TEE 时自然无输出；`xtest` 失败需区分构建、QEMU 终端与 TA 自身错误（见 [OP-TEE边界拆解.md](代码卡/OP-TEE边界拆解.md)） |

ATT&CK：写卡时核对（预启动/固件组件、信任根相关的 technique ID 需按目标 ATT&CK 版本逐项核对）。

## 4. 来源与许可

- 来源：ARM-software/arm-trusted-firmware，<https://github.com/ARM-software/arm-trusted-firmware>，tag `v2.13`（同提交 `v2.13.0`），commit `c17351450c8a513ca3f30f936e26a71db693a145`；取得 2026-12-24；许可 BSD-3-Clause；许可全文与归档清单见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。归档文件：`include/arch/aarch64/arch.h`、`services/spd/opteed/opteed_main.c`、`services/std_svc/std_svc_setup.c`、`drivers/arm/tzc/tzc380.c`、`drivers/st/etzpc/etzpc.c`、`docs/design/firmware-design.rst`、`docs/design/trusted-board-boot.rst`、`docs/components/spd/optee-dispatcher.rst`（另含 `license.rst`、`docs/license.rst`）；`docs/design/auth-framework.rst` 未单独归档，仅按 commit 引用。
- 来源（未归档）：Arm Architecture Reference Manual for A-profile architecture（DDI 0487）、SMC Calling Convention（DEN 0028）。取得失败原因：arm developer 站点 TLS 连接失败；且为 Arm 版权规范，不再分发。
- 许可说明：TF-A 为 BSD-3-Clause，**独立归档，不并入自写 MIT 内容**；主文档中文拆解、表格与核对清单为本库原创补写（MIT）。文内涉及的 OP-TEE 片段与代码卡另见 [OP-TEE边界拆解.md](代码卡/OP-TEE边界拆解.md) 及其上游归档，OP-TEE 为 BSD-2-Clause。
- 适用条件：仅限隔离 QEMU/自有授权硬件；不提供针对第三方设备的熔丝、调试端口或 TEE 绕过步骤。证据状态：静态摘录。
