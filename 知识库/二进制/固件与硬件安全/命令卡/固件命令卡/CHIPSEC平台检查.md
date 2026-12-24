# CHIPSEC 平台安全配置检查（R-DEEP-055）

- 服务：授权于本地平台的固件/硬件安全配置只读核对 ｜ 端口：不适用 ｜ 动作：逐模块检查 SMRAM 锁、TSEG/SMRR DMA 保护、SPI 锁、BIOS 写保护与 Secure Boot 变量属性 ｜ 工具：`chipsec_main`、`chipsec_util`、`intelmetool` ｜ 适用系统与版本：CHIPSEC 1.13.16（Python 3，Linux/Windows 受支持平台）；coreboot `intelmetool`（Linux x86-64） ｜ 前提：仅在获授权的测试机或维护窗口执行；硬件模块需平台配置 XML 与内核驱动权限，离线容器仅能验证命令与跳过分支；不刷写固件、不写入 UEFI 变量 ｜ 占位符：`<MODULE>`、`<ROM_COPY>`、`<OUT_DIR>` ｜ 证据状态：文档核对

## 机制与材料拆解

模块判据与失败分支详见 [BootGuard与SMM](../../UEFI安全启动/BootGuard与SMM.md)。本卡用到的上游原文位于 [UEFI安全启动/上游原文](../../UEFI安全启动/上游原文/README.md)：

| 模块路径 | 上游文件与函数名 | 关键判据 |
| --- | --- | --- |
| `common.smm` | [smm.py](../../UEFI安全启动/上游原文/chipsec/chipsec/modules/common/smm.py) `check_SMRAMC()` | `PCI0.0.0_SMRAMC` 的 `G_SMRAME=1`、`D_LCK=1`、`D_OPEN=0` |
| `common.smm_dma` | [smm_dma.py](../../UEFI安全启动/上游原文/chipsec/chipsec/modules/common/smm_dma.py) `check_tseg_config()`、`check_tseg_locks()` | TSEG 覆盖 SMRR 范围且 `TSEGBaseLock`/`TSEGLimitLock` 或 `MSR_BIOS_DONE.IA_UNTRUSTED` 生效 |
| `common.smm_lock` | [smm_lock.py](../../UEFI安全启动/上游原文/chipsec/chipsec/modules/common/smm_lock.py) `check_HWCR()` | AMD 平台 `HWCR.SmmLock=1` |
| `common.spi_lock` | [spi_lock.py](../../UEFI安全启动/上游原文/chipsec/chipsec/modules/common/spi_lock.py) `check_spi_lock()` | `FlashLockDown`（`HSFS[FLOCKDN]`）与 `SpiWriteStatusDis` |
| `common.bios_wp` | [bios_wp.py](../../UEFI安全启动/上游原文/chipsec/chipsec/modules/common/bios_wp.py) | BIOS 写保护配置寄存器 |
| `common.secureboot.variables` | [variables.py](../../UEFI安全启动/上游原文/chipsec/chipsec/modules/common/secureboot/variables.py) `check_secureboot_variable_attributes()` | PK/KEK/db/dbx 的 `BS+RT+AT` 属性，`-a modify` 为可选写入测试 |

## 模块枚举与离线解码

`chipsec_main -n -lm`
条件：先确认 CHIPSEC 1.13.16 在当前平台的模块路径与跳过规则时使用；`-n` 不加载内核驱动。
作用：列出可加载模块及标签，避免把模块路径与文件名混淆；`-m` 参数格式为 `common.<模块名>`，多个模块不能逗号拼接。

`chipsec_util -n -nb uefi decode <ROM_COPY>`
条件：需离线解码授权固件副本的 EFI 卷与 NVRAM 时使用；先把原始镜像复制到隔离的 `<ROM_COPY>`，工具会在输入文件同目录生成报告。
作用：在 `<ROM_COPY>` 旁生成 `.UEFI.lst`、`.UEFI.json` 与 `.dir/nvram_.nvram.lst`，不写回原始固件；如需目录隔离，先 `mkdir -p <OUT_DIR> && cp <ROM_FILE> <OUT_DIR>/<ROM_COPY>`。

## 逐模块平台检查

`chipsec_main -n -m common.smm`
条件：检查兼容 SMRAM 锁，仅适用于定义了 `PCI0.0.0_SMRAMC` 的客户端（Core）平台。
作用：读取 `G_SMRAME`/`D_OPEN`/`D_LCK`；`D_LCK=1, D_OPEN=0` 为 `PASSED`，`G_SMRAME=0` 为 `NOTAPPLICABLE`。

`chipsec_main -n -m common.smm_dma`
条件：检查 SMRAM 的 DMA 防护，适用于非 Atom/非 Server 且定义了 `TSEGBaseLock`/`TSEGLimitLock` 的平台；上游 docstring 中的 `smm_dma` 写法与 `chipsec_main.py` 的 `common.<模块名>` 约定不一致，以 `common.smm_dma` 为准。
作用：打印 TSEG 与 SMRR 范围并校验覆盖关系与锁状态；无法取得 SMRR 时输出 `WARNING`，覆盖不足时输出 `FAILED`。

`chipsec_main -n -m common.smm_lock`
条件：仅在 AMD 平台且定义了 `HWCR` 寄存器时运行。
作用：检查 `HWCR.SmmLock`，`0` 时输出 `Smm Code is Not Locked` 并置 `LOCKS` 位。

`chipsec_main -n -m common.spi_lock`
条件：检查 SPI Flash 控制器配置锁，需平台定义 `FlashLockDown` 控制项。
作用：检查 `FlashLockDown` 与 `SpiWriteStatusDis`；未置位时输出 `SPI Flash Controller configuration is not locked`；读寄存器抛 `CSReadError` 时返回 `WARNING`。

`chipsec_main -n -m common.bios_wp`
条件：检查 BIOS 写保护配置，需平台定义对应寄存器与 BIOS 区域。
作用：按平台配置核对其写保护位；未识别平台会跳过，不能据此判定已加固。

`chipsec_main -n -m common.secureboot.variables`
条件：在支持 UEFI Runtime API 的授权环境读取 Secure Boot 变量属性；默认只读，不加 `-a modify`。
作用：核对 PK/KEK/db/dbx 的认证写属性；无平台 Helper 时会报 `NoneHelper is not implemented` 或 `OS does not support UEFI Runtime API`。

`chipsec_main -n -m common.secureboot.variables -a modify`
条件：仅可在隔离测试机上使用，用于验证变量写保护是否拒绝修改；上游实现会在改动成功时尝试恢复原内容，但不保证异常中断后的恢复。
作用：尝试向变量写入翻转首字节的数据；输出 `Could not modify UEFI variable ...` 为预期加固表现，`EFI variable ... has been modified` 表示写保护失败，需按厂商恢复流程处理。

## Boot Guard 状态只读核对

`./intelmetool -b`
条件：在获授权的 Linux x86-64 平台上以 root 读取 `BOOTGUARD_SACM_INFO` MSR；需加载 `msr` 内核模块。
作用：[intelmetool.c](../../UEFI安全启动/上游原文/coreboot/util/intelmetool/src/intelmetool.c) `dump_bootguard_info()` 输出 `Boot Guard MSR Output` 原始值及 `Measured boot`、`Verified boot`、`FACB in FPFs`、`Module revoked`、`NEM enabled` 开关；`btg_capability=0` 时提示非 Boot Guard 就绪。

## 预期输出与失败分支

- `chipsec_main` 单模块返回 `PASSED`/`FAILED`/`WARNING`/`NOTAPPLICABLE`；多个模块逐一运行，不能用逗号把模块名拼接成一个 `-m` 参数。
- `NOTAPPLICABLE`、`Skipping module`、`Required Controls are not defined for platform`、`NoneHelper is not implemented` 均表示当前平台/环境缺少配置或 Helper，不可解释为“已加固”或“存在漏洞”。
- `WARNING` 常见于寄存器读取异常或无法验证 TSEG 是否覆盖全部 SMRAM，需对照平台配置 XML 与芯片组手册人工复核。
- `FAILED` 需记录具体寄存器与位名（如 `D_LCK`、`TSEGBaseLock`、`FlashLockDown`、`HWCR.SmmLock`），在维护窗口由平台固件负责人核实，不直接给出刷写或绕过步骤。
- `chipsec_util uefi decode` 会在输入同目录写文件；未复制到 `<OUT_DIR>` 会污染原始样本目录。部分环境可能出现可忽略的 `tpm_cmd` 导入警告，但若未产出 `.UEFI.lst`/`.UEFI.json`，应检查 Python 依赖与权限。

## 对应检测观测与核对清单

- 观测信号：CHIPSEC/内核驱动加载、PCI 配置空间与 MSR 读取、管理员权限执行记录；`uefi decode` 生成 `.UEFI.lst`/`.UEFI.json`/`.dir` 文件；`intelmetool` 读取 MSR。
- 核对字段：记录主机型号、固件版本、CHIPSEC 1.13.16、`-m` 模块路径、返回码、关键寄存器值及 `System`/`TPM-WMI` 中与安全启动变量更新相关的事件（见 [BlackLotus与dbx撤销](../../UEFI安全启动/案例/BlackLotus与dbx撤销.md)）。
- 误报边界：容器/虚拟机中的 `NOT APPLICABLE` 是环境限制；`verified_boot=1` 且 `nem_enabled=0` 仅是工具启发式提示，不能作为允许改写固件的依据。
- ATT&CK ID：写卡时核对。

## 来源与许可

- 来源：`chipsec/chipsec`，https://github.com/chipsec/chipsec，tag `1.13.16` / `c5e396716caf3749f728e43d0895317b593f5b95`，GPL-2.0-only；`coreboot/coreboot`，https://github.com/coreboot/coreboot，提交 `d038f30b7fa32d5852786f1ee810433ed343bd28`，GPL-2.0-only。原文见 [UEFI安全启动/上游原文](../../UEFI安全启动/上游原文/README.md)，独立归档，不并入自写 MIT 内容；取得 2026-12-24。
- 本卡为项目自行补写，MIT 许可；适用条件为授权测试机只读核对，不包含真实固件镜像、真实设备标识或凭据。
- 证据状态：`文档核对`（本批未在真实硬件上执行 CHIPSEC 与 `intelmetool`）。
