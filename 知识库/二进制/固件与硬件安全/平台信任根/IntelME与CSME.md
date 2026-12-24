# Intel ME/CSME 架构、TXE 与 me_cleaner 1.2 支持矩阵

## 标题与范围

本文依据 `me_cleaner 1.2` 源码与项目 Wiki 拆解 Intel ME/CSME 的启动角色、BUP 等最小模块、HAP/AltMeDisable 软禁用位、FPT/FTPR/CPD 分区结构与 TXE 差异，并给出授权环境下的支持矩阵与风险边界。上游原件见 [上游原文](上游原文/README.md) 与 [SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；平台 Boot Guard 对照见 [BootGuard与SMM](../UEFI安全启动/BootGuard与SMM.md)。

- 证据状态：`静态摘录`（源码与 Wiki 原文核对；未在真实硬件上刷写或修改 ME 固件）。
- 安全边界：本文不提供针对非自有设备的固件改写步骤；修改 ME 区需外部 SPI 编程器且存在变砖风险，仅用于自有隔离测试平台的风险评估。

## 机制与材料拆解

### 1. ME/CSME 的启动角色与不可完全关闭性

[me_cleaner-1.2/README.md](上游原文/me_cleaner-1.2/README.md) 第 8–16 行：

> "Intel ME is a co-processor integrated in all post-2006 Intel boards, which is the base hardware for many Intel features like Intel AMT, Intel Boot Guard, Intel PAVP and many others. To provide such features, it requires full access to the system, including memory (through DMA) and network access (transparent to the user)."

> "Unlike many other firmware components, the Intel ME firmware can't be neither disabled nor reimplemented, as it is tightly integrated in the boot process and it is signed."

同文件第 25–36 行给出时间线：ME 6（2008/2009，Nehalem）之前可通过 Flash Descriptor 位完全移除 ME 固件；从 Nehalem 起没有有效 ME 固件会在 30 分钟后强制关机（"the PC shuts off forcefully after 30 minutes"）。[me_cleaner-wiki/How-does-it-work.md](上游原文/me_cleaner-wiki/How-does-it-work.md) 第 99 行指出 30 分钟看门狗在 BUP 模块中被禁用，这解释了为何保留 BUP 可使系统继续启动。

### 2. BUP、分区结构与签名链

[me_cleaner-wiki/How-does-it-work.md](上游原文/me_cleaner-wiki/How-does-it-work.md) 第 22–26、31–40 行：

> "At the beginning of the image there is the [FPT] (Firmware Partition Table), a region where all the partitions are indexed. The FPT region is **NOT** signed and can be freely modified (but it has a checksum, offset 0x1b)."

> "Each partition is individually signed, therefore all the non-fundamental partitions can be removed without breaking anything (as we are removing the partitions, but also the signatures)."

> "It seems that the only fundamental partition is the FTPR (Factory Partition), as every other partition (with the respective entry in the FPT) can be removed."

模块职责（同文件第 32–40 行）：`ROMP`（不一定存在）、`BUP - Bringup (hardware initialization/configuration)`、`KERNEL - Scheduler, low-level APIs for other modules`、`POLICY`、`FTCS`；pre-Skylake 最小集合收敛到 `ROMP` + `BUP`。

[me_cleaner-1.2/me_cleaner.py](上游原文/me_cleaner-1.2/me_cleaner.py) 第 30–32 行给出代码级常量：

```python
unremovable_modules = ("ROMP", "BUP")
unremovable_modules_me11 = ("rbe", "kernel", "syslib", "bup")
unremovable_partitions = ("FTPR",)
```

ME 11（Skylake）起分区内部改为 CPD（Code Partition Directory）："Starting from ME version 11 the internal structure of the partitions has changed substantially. The modules are now indexed in the CPD, the Code Partition Directory..."（Wiki 第 81 行）；且 `rbe`、`bup`、`kernel`、`syslib` 四个模块的哈希被一起检查（Wiki 第 115 行）。[me_cleaner-1.2/README.md](上游原文/me_cleaner-1.2/README.md) 对应给出压缩代码规模：pre-Skylake 从 1.5 MB（非 AMT）/5 MB（AMT）降至约 90 kB；Skylake 及之后最小约 300 kB（原 2 MB/7 MB）。

关于需求中的「CCA」：本批已归档的 `me_cleaner 1.2` 源码、Wiki 与 coreboot `intelmetool` 中均未检索到该缩写的明确定义，故**写卡时核对**，不臆测其全称或字段位置；已可核实的分区/模块术语为 FPT、FTPR、CPD、NFTP、MFS、`ROMP`、`BUP`、`rbe`、`kernel`、`syslib`。

### 3. HAP / AltMeDisable 与 Boot Guard 交互

[me_cleaner-1.2/me_cleaner.py](上游原文/me_cleaner-1.2/me_cleaner.py) 第 482–492 行说明 `-S`（清理 + 软禁用）与 `-s`（仅设置禁用位）；第 674–683 行读取当前状态，第 819–828 行写入禁用位：

- ME >= 11：读取/设置 `PCHSTRP0` 的 `HAP` 位（`pchstrp0 |= (1 << 16)`，位于 `fpsba`）。
- ME < 11：读取/设置 `PCHSTRP10` 的 `AltMeDisable` 位（`pchstrp10 |= (1 << 7)`，位于 `fpsba + 0x28`）。

Wiki [HAP-AltMeDisable-bit.md](上游原文/me_cleaner-wiki/HAP-AltMeDisable-bit.md) 记录该位来自 Intel 面向美国政府 High Assurance Platform（HAP）计划的 kill-switch，设置后 Intel ME 在硬件初始化后挂起，并向 BIOS 报告 `Alt Disable Mode`；`-S`/`-s` 仍保留 ME 在启动早期参与硬件初始化的能力。

[me_cleaner-wiki/Intel-Boot-Guard.md](上游原文/me_cleaner-wiki/Intel-Boot-Guard.md) 第 3–7 行：

> "This is accomplished by flashing the public key of the BIOS signature into the field programmable fuses (FPFs), a one-time programmable memory inside Intel ME, during the manufacturing process ... once enabled by the manufacturer, Intel Boot Guard can't be disabled anymore."

该文第 5 行关于早期“与 me_cleaner 不兼容”的结论已加删除线，更新为第 7 行："me_cleaner should work with Intel Boot Guard when run with the `-s` flag and might work without flags or with the `-S` option. The interaction between Intel Boot Guard and me_cleaner is not yet fully understood"。支持矩阵页 [me_cleaner-status.md](上游原文/me_cleaner-wiki/me_cleaner-status.md) 末行亦明确："Currently me_cleaner works partially on platforms with Intel Boot Guard set in Verified (+ Measured) Boot."

### 4. TXE 与 me_cleaner 1.2 支持矩阵

[me_cleaner-wiki/me_cleaner-status.md](上游原文/me_cleaner-wiki/me_cleaner-status.md) 按芯片组/CPU/ME 版本列出状态（摘要）：

| 平台族 | ME/TXE 版本 | 状态 |
| --- | --- | --- |
| Ibex Peak / Nehalem–Westmere | ME 6.0 Ignition、6.x 1.5/5 MB | WORKS（6.0 Ignition 可整体擦除，见 `me_cleaner.py` 第 685–697 行） |
| Cougar Point / Panther Point / Lynx–Wildcat Point | ME 7.x / 8.x / 9.x / 10.0 | WORKS |
| Sunrise Point / Union Point（Skylake/Kabylake） | ME 11.x CON/COR | WORKS |
| 300-series / Coffee Lake | ME 11.x CON/COR | UNTESTED |
| Bay Trail SoC | TXE 1.x（1.25/1.375/3 MB） | UNTESTED |
| Braswell / Cherry Trail SoC | TXE 2.x（1.375 MB） | WORKS |

TXE 与 ME 固件结构相近（Wiki "Since the TXE firmware is very similar to the ME one, I adapted me_cleaner to work on it."），但 TXE 状态矩阵更窄，且 `-d`（去除 ME/TXE 对其他 Flash 区域的读写权限）与 `-S` 均依赖完整 Flash Descriptor 转储。

### 5. 失败分支与风险边界

- 上游 README 提示："On some boards the OEM firmware fails to boot without a valid Intel ME firmware"；ME 相关功能（AMT、PAVP 等）在修改后不可用。
- 修改通常需外部 SPI 编程器读写 ME 区（"requiring the use of an external SPI programmer"），误操作会破坏 Flash Descriptor 或 Boot Guard 所需模块导致无法开机。
- `check_partition_signature()` 失败时 `me_cleaner.py` 直接报错 "The FTPR partition signature is not valid. Is the input ..."；找不到 FTPR manifest 时退出，不继续改写。
- 启用 Verified Boot 的平台中，HAP/AltMeDisable 与 ACM 的交互尚无公开确定性结论，写卡时必须以目标机型的实测与厂商文档为准。

## 检测观测与核对清单

- 观测信号：对完整 SPI Flash 转储的只读解析（`FPT` 签名 `$FPT`、`FTPR` 分区表项、Flash Descriptor 中 `PCHSTRP0`/`PCHSTRP10` 位）；授权主机上 `intelmetool -b` 的 `ME_HFS` 状态机（`Reset`/`Init`/`Recovery`/`Disabled`/`Normal`/`Platform Disable Wait` 等）与 `Image Failure`/`Alt Disable Mode` 输出。
- 核对字段：记录平台 PCH/CPU、ME 或 TXE 版本与 SKU、Boot Guard `Verified`/`Measured` 状态、`HAP`/`AltMeDisable` 位、Flash Descriptor 读写权限位与固件哈希。
- 误报边界：`Alt Disable Mode` 与 `Image Failure` 可能是主动软禁用后的预期状态，不能直接判为固件损坏或攻击；`UNTESTED` 支持项不是“不支持”；ME PCI 设备隐藏不等于 ME 已禁用。
- ATT&CK ID：写卡时核对（固件/硬件信任根相关 technique ID 待按实际观测回填）。

## 来源与许可

- 来源项目与版本：
  - `corna/me_cleaner`，https://github.com/corna/me_cleaner，tag `v1.2` / `d5b0806cdfa28be0c10066d0728135c2ea968365`，GPL-3.0-or-later（[COPYING](上游原文/me_cleaner-1.2/COPYING)）；取得 2026-12-24；独立归档，不并入自写 MIT 内容。
  - `corna/me_cleaner.wiki`，https://github.com/corna/me_cleaner.wiki，提交 `4676e2e8c930411e7b96fabd3cc7fff5c470a0e0`，Wiki 仓库未附独立 LICENSE，按来源页面条款独立归档，不并入自写 MIT 内容；取得 2026-12-24。
- 适用条件：仅用于自有/书面授权平台的只读结构核对与风险评估；不提供刷写 ME 分区、绕过 Boot Guard 或关闭第三方设备安全功能的操作方法；具体寄存器与位定义以目标芯片组 Flash Descriptor 与平台数据表为准。
- 证据状态：`静态摘录`。本文件自写部分采用 MIT 许可。
