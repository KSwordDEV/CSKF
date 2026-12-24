# Intel Boot Guard、SMM/SMRR/DMA 隔离与 CHIPSEC 模块判读

## 标题与范围

本文拆解 Intel Boot Guard 的 FIT/BPM/ACM/KeyManifest 启动验证链、Verified/Measured Boot 的 OS 可见状态，以及 SMM/SMRR/TSEG 对 CPU 与 DMA 访问的隔离条件；逐点对照 CHIPSEC 1.13.16 与 coreboot 上游源码中的寄存器/字段判定，并给出失败分支。上游原件见 [上游原文](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；配套只读场景卡见 [CHIPSEC平台检查](../命令卡/固件命令卡/CHIPSEC平台检查.md)。

- 承接 R-HW-08 `common.bios_wp`、`common.spi_lock`、`secureboot.variables`；与 R-DEEP-053 的 UEFI 安全启动 Authenticated Variables（PK/KEK/db/dbx）形成启动链前后段。
- 证据状态：`静态摘录`。

## 机制与材料拆解

### 1. FIT 与 ACM：CPU 复位向量之前的验证入口

[coreboot/Documentation/soc/intel/fit.md](上游原文/coreboot/Documentation/soc/intel/fit.md) 第 3–9 行：

> "The FIT allows to run code before the actual IA32 reset vector is executed by the CPU. The FIT resides in the BIOS region (usually near the reset vector) and is pointed to by the FIT pointer residing at `0xFFFFFFC0`."

> "The table consists of blocks each 16 bytes in size. The first is called *FIT header* the other are called *FIT entry*."

同文件 "Fit types" 表给出与 Boot Guard 直接相关的表项：`0x2 STARTUP_ACM`（启动期认证代码模块）、`0x7 BIOS_STARTUP_MODULE`、`0xb KEY_MANIFEST`、`0xc BOOT_POLICY_MANIFEST`（BPM）、`0x10 CSE_SECURE_BOOT`。[coreboot/src/cpu/intel/fit/fit_table.c](上游原文/coreboot/src/cpu/intel/fit/fit_table.c) 的 `struct fit_entry` 给出 16 字节布局（`address[8]`、`size_reserved`、`version`、`type_checksum_valid`、`checksum`），头项 `_FIT_ ` 的 `version = 0x100`。

[coreboot/Documentation/security/intel/acm.md](上游原文/coreboot/Documentation/security/intel/acm.md) 第 3–14 行与第 26–53 行：

> "The Authenticated Code Modules (ACMs) are Intel digitally signed modules that contain code to be run before the traditional x86 CPU reset vector."

> "A platform that wants to use Intel TXT must use two ACMs: 1. BIOS ACM ... The BIOS ACM must be referenced by the [FIT]. 2. SINIT ACM ... The SINIT ACM isn't referenced by the [FIT]."

`struct acm_header_v0` 中的 `module_type`、`module_sub_type`、`module_vendor`、`date`、`size`、`txt_svn`、`se_svn`、`entry_point` 等字段按 Intel TXT Software Development Guide（315168-015）A.1 定义，可按签名与 SVN 静态核对 ACM 版本边界。

Boot Guard 密钥来源见 [me_cleaner-wiki/Intel-Boot-Guard.md](../平台信任根/上游原文/me_cleaner-wiki/Intel-Boot-Guard.md)："flashing the public key of the BIOS signature into the field programmable fuses (FPFs), a one-time programmable memory inside Intel ME ... once enabled by the manufacturer, Intel Boot Guard can't be disabled anymore." 该文同时说明 Haswell（第 4 代 Core）引入，且需制造阶段连接 CPU 与芯片组熔丝。FIT 中 `KEY_MANIFEST` 与 `BOOT_POLICY_MANIFEST` 分别承载 OEM 公钥哈希与启动策略/签名验证规则；具体字段编码与 ACM 内部校验流程依赖 Intel 非公开规范，写卡时核对。

### 2. Verified Boot 与 Measured Boot 的 OS 可见状态

[coreboot/util/intelmetool/src/intelmetool.c](上游原文/coreboot/util/intelmetool/src/intelmetool.c) 的 `dump_bootguard_info()`（第 322–418 行）给出 MSR 位定义与判读分支：

```c
u8  nem_enabled    :  1; /* [ 0.. 0] */
u8  tpm_type       :  2; /* [ 2.. 1] */
u8  tpm_success    :  1; /* [ 3.. 3] */
u8  facb_fpf       :  1; /* [ 4.. 4] */
u8  measured_boot  :  1; /* [ 5.. 5] */
u8  verified_boot  :  1; /* [ 6.. 6] */
u8  module_revoked :  1; /* [ 7.. 7] */
u8  btg_capability :  1; /* [32..32] */
```

- `btg_capability == 0` → 输出 "Your system isn't Boot Guard ready."；`ME_major_ver < 9` 或 `== 9 && minor < 5` 也判为不支持 Boot Guard（第 346–353 行）。
- `measured_boot == 1` 时输出 `tpm_type`（None / TPM 1.2 / TPM 2.0 / PTT）与 `tpm_success`；Measure Boot 将启动组件度量记录到 TPM PCR（见 [TPM2机制与命令卡](../TPM与度量启动/TPM2机制与命令卡.md)）。
- `verified_boot == 1` 时检查 `nem_enabled`：原注释 "Verified boot is enabled and ACM has enabled Cache-As-RAM. You can't flash other firmware!"；`nem_enabled == 0` 时提示 "It might be possible to flash other firmware."。该提示为工具对 NEM 状态的启发式判断，不等于授权刷写许可。
- `pci_read_long(dev, 0x40) & 0x10` 非零时提示 "Boot Guard keys can be overwritten or wiped, or you are in developer mode."，属明文密钥/开发者模式风险信号。

### 3. SMM/SMRR/TSEG 与 DMA 隔离

[coreboot/Documentation/security/smm.md](上游原文/coreboot/Documentation/security/smm.md) 定义 SMM 高于 ring0、代码位于 ring0 不可访问的 SMRAM，通过 SMI 进入；ring0 提供的指针、偏移与大小在使用前须由 `smm_region_overlaps_handler()` 或 `smm_points_to_smram()` 校验，否则会出现 SMM 与 ring0 之间的数据泄露或覆盖。

| 层次 | 上游判据 | 对应原文与失败分支 |
| --- | --- | --- |
| 兼容 SMRAM 锁 | `PCI0.0.0_SMRAMC`：`G_SMRAME`、`D_LCK`、`D_OPEN` | [chipsec/.../smm.py](上游原文/chipsec/chipsec/modules/common/smm.py) `check_SMRAMC()`：`G_SMRAME=1` 且 `D_LCK=1, D_OPEN=0` 为 `PASSED`；否则 `FAILED`；`G_SMRAME=0` 为 `NOTAPPLICABLE` |
| TSEG 覆盖与锁（DMA 防护） | `PCI0.0.0_TSEGMB`、`PCI0.0.0_BGSM`、`IA32_SMRR_PHYSBASE/PHYSMASK`、`TSEGBaseLock`、`TSEGLimitLock`、`MSR_BIOS_DONE.IA_UNTRUSTED` | [chipsec/.../smm_dma.py](上游原文/chipsec/chipsec/modules/common/smm_dma.py) `check_tseg_config()`：要求 `tseg_base <= smram_base` 且 `smram_limit <= tseg_limit` 且锁定位或 `IA_UNTRUSTED` 生效才 `PASSED`；无法取得 SMRR 时给 `WARNING`（"TSEG is properly configured but can't determine if it covers entire SMRAM"） |
| AMD SMM 锁 | `HWCR.SmmLock` | [chipsec/.../smm_lock.py](上游原文/chipsec/chipsec/modules/common/smm_lock.py) `check_HWCR()`：仅在 AMD 且 `HWCR` 有定义时运行，`SmmLock=1` 为 `PASSED`，否则 `FAILED` 并置 `LOCKS`；不满足平台条件时 `Skipping module` |
| SPI 与 BIOS 写保护 | `FlashLockDown`（`HSFS[FLOCKDN]`）、`SpiWriteStatusDis` | [chipsec/.../spi_lock.py](上游原文/chipsec/chipsec/modules/common/spi_lock.py) `check_spi_lock()`：任一控制位未置位即 `FAILED`；`CSReadError` 时返回 `WARNING` 而非 `PASSED`；[bios_wp.py](上游原文/chipsec/chipsec/modules/common/bios_wp.py) |
| Secure Boot 变量属性 | PK/KEK/db/dbx 的 `BS+RT+AT` 属性 | [chipsec/.../secureboot/variables.py](上游原文/chipsec/chipsec/modules/common/secureboot/variables.py) `is_supported()` 依赖 `EFI_supported()`；`-a modify` 会尝试写坏变量并恢复，仅可在隔离测试机使用 |

### 4. CHIPSEC 模块判读的共同失败分支

三个典型非通过结果需要区分：

1. `NOT APPLICABLE` / `Skipping module`：平台未定义对应寄存器或控制项（如 `FlashLockDown control not define for platform`），或功能未启用（如 `Compatible SMRAM is not enabled`），**不能解释为平台已加固**。
2. `WARNING` / `VERIFY`：寄存器读取异常（`CSReadError`）、无法枚举 UEFI 变量或无法验证 TSEG 是否覆盖全部 SMRAM，需人工核对平台配置 XML。
3. `FAILED`：具体锁定位或覆盖关系不满足，如 `Compatible SMRAM is not properly locked. Expected ( D_LCK = 1, D_OPEN = 0 )`、`TSEG range doesn't cover entire SMRAM`。

## 检测观测与核对清单

- 观测信号：CHIPSEC 加载内核驱动/访问 PCI 配置空间与 MSR 产生的驱动加载与管理员审计记录；`intelmetool -b` 读取 `BOOTGUARD_SACM_INFO` MSR；Secure Boot 变量读取与 `TPM-WMI` 事件。
- 核对字段：记录平台型号、固件版本、CHIPSEC 版本（1.13.16）、逐模块 `PASSED`/`FAILED`/`WARNING`/`NOTAPPLICABLE` 与读取的寄存器值；核对 CPU/芯片组是否在 `chipsec/cfg` 有对应配置。
- 误报边界：容器/虚拟机缺少平台 Helper 时返回 `NOT APPLICABLE` 或 `NoneHelper is not implemented`，不代表真实硬件状态；`verified_boot=1` 但 `nem_enabled=0` 不是禁用验证的授权；`intelmetool` 对 "You can flash other firmware" 的提示仅反映 NEM 状态。
- ATT&CK ID：写卡时核对（固件/启动链防御规避与持久化 technique ID 待按实际观测回填）。

## 来源与许可

- 来源项目与版本：
  - `chipsec/chipsec`，https://github.com/chipsec/chipsec，tag `1.13.16` / `c5e396716caf3749f728e43d0895317b593f5b95`，GPL-2.0-only（`上游原文/chipsec/LICENSE`）；独立归档，不并入自写 MIT 内容。
  - `coreboot/coreboot`，https://github.com/coreboot/coreboot，提交 `d038f30b7fa32d5852786f1ee810433ed343bd28`，GPL-2.0-only（`上游原文/coreboot/COPYING`）；独立归档，不并入自写 MIT 内容。
  - `corna/me_cleaner.wiki`《Intel Boot Guard》，提交 `4676e2e8c930411e7b96fabd3cc7fff5c470a0e0`，许可见 `平台信任根/上游原文/README.md`；独立归档。
- 取得时间：2026-12-24。
- 适用条件：仅用于授权测试机的只读平台安全核对；不提供绕过 Boot Guard、写入 SMRAM 或刷写固件的方法；具体寄存器位以目标平台芯片组数据表与固件版本为准。
- 证据状态：`静态摘录`。本文件自写部分采用 MIT 许可。
