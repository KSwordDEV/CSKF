# PCIe DMA、IOMMU/VT-d 与 Thunderbolt 设备授权（R-DEEP-075）

范围：PCIe 设备作为总线主设备直接 DMA 访问主机内存的攻击面，Linux `x86 IOMMU` 的 DMA 重映射（DMAR/DRHD/RMRR、IOVA、IOTLB 失效、翻译使能）、中断重映射（IRTE 与 queued invalidation）、以及 Thunderbolt/USB4 的 `security` 等级、`authorized` 用户授权与 `iommu_dma_protection` 联动。本文深化 [IO虚拟化.md](../../../云与容器/虚拟化安全/CTF-Wiki/基础机制/IO虚拟化.md) 中的 IOMMU 理论段，并与 R-DEEP-055 的 SMM/SMRR 隔离（目标文档 `../UEFI安全启动/BootGuard与SMM.md`，由该条目交付）对照阅读。

- 上游原文与许可：Linux 内核文档/驱动与许可见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)；本文行号指 `上游原文/linux/` 内对应原仓库路径的行号。
- 证据状态：**静态摘录**。内容来自固定提交内核文档、驱动源码与 ABI 文档的静态读取；本文未在启用 IOMMU/Thunderbolt 的机器上运行任何命令、未插拔 Thunderbolt 设备、未读取现场 sysfs 日志，也未验证具体平台固件行为。示例命令均为只读核对设计。
- 安全边界：仅用于自有或书面授权的设备与隔离实验机；不提供绕过 IOMMU/安全级别、刷写 Thunderbolt NVM、关闭内核 DMA 防护或对第三方设备植入固件的步骤。修改安全级别/自动授权策略可能扩大 DMA 风险，必须由设备所有者评估并记录回滚方式。

## 1. 机制与材料拆解

### 1.1 DMA 重映射与 IOVA 基础

内核文档 [Documentation/arch/x86/iommu.rst](上游原文/linux/Documentation/arch/x86/iommu.rst) 给出平台枚举与 DMA 翻译的基线：

- ACPI 用 `DMAR`（Intel DMA Remapping table）描述 IOMMU，`DRHD` 为 DMA Remapping Hardware Unit Definition，`RMRR` 为 Reserved Memory Region Reporting Structure；AMD 对应 `IVRS`/`IVHD`（第 11–27 行）。
- `RMRR` 的必要性（第 29–42 行）：BIOS 控制的设备（例如 USB 设备 PS/2 模拟）使用保留内存区，“When we turn on DMA translation, DMA to those regions will fail. Hence BIOS uses RMRR to specify these regions along with devices that need to access these regions. OS is expected to setup unity mappings for these regions for these devices to access these regions.” 即 RMRR 会为该设备保留一段恒等映射（unity mapping），是 DMA 隔离的明确例外，核对时要单独列出。
- IOVA 生成流程（第 55–73 行）：“Well behaved drivers call dma_map_*() calls before sending command to device that needs to perform DMA. Once DMA is completed and mapping is no longer required, driver performs dma_unmap_*() calls to unmap the region.” IOMMU 只允许设备访问已建立映射的 IOVA；未映射的物理页应在设备的 DMA 请求上触发翻译失败。
- 中断地址例外（第 75–77 行）：“Interrupt ranges are not address translated, (0xfee00000 - 0xfeefffff). The same is true for peer to peer transactions. Hence we reserve the address from PCI MMIO ranges so they are not allocated for IOVA addresses.” 因此中断注入与 P2P 事务的隔离不能只靠 DMA 重映射，需要配合中断重映射与 PCIe ACS/拓扑策略。
- 故障报告（第 89–110 行）：IOMMU 出错时通过中断通知，控制台打印设备与原因；文档给出的示例是 `DMAR:[DMA Write] Request device [00:02.0] fault addr 6df084000` 与 `DMAR:[fault reason 05] PTE Write access is not set`，启动阶段可见 `PCI-DMA: Using DMAR IOMMU` 和 `ACPI DMAR:...` 行。

### 1.2 Linux Intel IOMMU 驱动的关键路径

[drivers/iommu/intel/iommu.c](上游原文/linux/drivers/iommu/intel/iommu.c) 中的关键函数与边界：

- `intel_iommu_init()`（第 2716 行起）是早期初始化入口；`intel_iommu_init_qi()`（第 1442 行起）初始化 queued invalidation，`__iommu_flush_iotlb()`（第 803 行起）按 `DMA_TLB_GLOBAL_FLUSH`、`DMA_TLB_DSI_FLUSH`（按 domain 失效）、`DMA_TLB_PSI_FLUSH`（按页失效）写 invalidation 寄存器并等待 `DMA_TLB_IVT` 清除；注释强调只使用第一个 TLB 寄存器，失效粒度不符时打印 `Flush IOTLB failed` 或调试信息。
- `iommu_enable_translation()`（第 977–991 行）把 `DMA_GCMD_TE` 写入 `DMAR_GCMD_REG`，并轮询 `DMAR_GSTS_REG` 的 `DMA_GSTS_TES` 确认硬件已开启翻译；`iommu_disable_translation()` 做反向操作。需要回退时驱动会检查是否还有 domain 在使用。
- `dmar_domain_attach_device()`（第 1345–1389 行）把设备加入 `domain->devices` 后，根据是否支持 scalable mode 选择 `domain_context_mapping()`、第一级页表（`domain_setup_first_level`）或第二级页表（`domain_setup_second_level`）；失败分支调用 `device_block_translation(dev)`，避免设备在未映射状态下继续 DMA。
- `domain_context_mapping_one()`（第 1178 行起）把设备所属的上下文项绑定到目标 domain；`domain_lookup_dev_info()` 按 `iommu`、`bus`、`devfn` 查找 `device_domain_info`。核对设备归属时应同时看 `bus/devfn` 与 `domain_id`（DID），不能只看设备名。

### 1.3 中断重映射（IRTE 与 queued invalidation）

[drivers/iommu/intel/irq_remapping.c](上游原文/linux/drivers/iommu/intel/irq_remapping.c)：

- `parse_ioapics_under_ir()`（第 959 行起）在没有中断重映射硬件的平台返回失败；入口处声明见第 82 行。
- `intel_irq_remapping_prepare_irte()`（第 1346 行起，调用点第 1469 行）为中断构造中断重映射表项（IRTE）；`qi_submit_sync()`（第 153 行）提交 queued invalidation 描述符并同步等待。它的作用是让设备产生的中断请求先经过中断重映射表，而不是让设备任意写中断地址；与 1.1 节“中断范围不经 DMA 地址翻译”配套理解。

### 1.4 Thunderbolt 安全级别与设备授权

文档 [Documentation/admin-guide/thunderbolt.rst](上游原文/linux/Documentation/admin-guide/thunderbolt.rst) 说明 Thunderbolt/USB4 设备为何需要授权：

- 第 43–49 行：“用户可把连接设备作为 DMA master，读取主机内存而 CPU 与 OS 不知情”；设置 IOMMU 可防护，但并非所有平台都可用；Titan Ridge 增设 `usbonly`，部分 USB4 系统用 `nopcie` 禁止 PCIe 隧道。
- 第 53–86 行安全级别：`none`（固件自动连接，BIOS 常称 Legacy mode）、`user`（用户按设备标识授权，常称 Unique ID）、`secure`（除 UUID 外还向支持 secure connect 的设备发送基于 `key` 的 challenge，常称 One time saved key）、`dponly`（只建 DisplayPort/USB 隧道，不做 PCIe 隧道）、`usbonly`（只建 USB/DP 隧道，移除下游 PCIe 链路）、`nopcie`（BIOS 禁止 PCIe 隧道）。第 87–95 行：当前级别可从 `/sys/bus/thunderbolt/devices/domainX/security` 读取；`user`/`secure` 下设备必须先授权才会建立 PCIe 隧道。
- 第 101–168 行授权流程：设备出现在 `/sys/bus/thunderbolt/devices/<domain>-<port>/`，`authorized` 初始为 `0`（不建 PCIe 隧道），写入 `1` 授权；`secure` 设备多出 `key` 属性，支持 `0`（ disapprove）、`1`（approve）、`2`（challenge）；`key` 为 32 字节随机值，首次写入后存入设备 NVM，再次接入时写 `key` 再写 `2` 做挑战。文档提醒 de-authorize 等价于 PCIe 热移除，若下游有 NVMe 等存储可能丢数据。
- 第 180–197 行 `DMA protection utilizing IOMMU`：2018 年后的许多系统原生支持 IOMMU，由 IOMMU 承担 Thunderbolt DMA 防护，此时安全级别是冗余的；可通过 `/sys/bus/thunderbolt/devices/domainX/iommu_dma_protection` 读 `1` 识别。文档示例给出一个 `udev` 规则在 `iommu_dma_protection=1` 时自动写 `authorized=1`；该规则在威胁模型下会跳过人工确认，只应在确实启用 IOMMU DMA 防护且符合组织策略时评估，不要盲目照抄。

驱动实现与文档对应：

- [drivers/thunderbolt/switch.c](上游原文/linux/drivers/thunderbolt/switch.c) 的 `authorized_show()`（第 1805 行）读取 `sw->authorized`；`authorized_store()`（第 1893–1911 行）只接受 `0`/`1`/`2`，再调用 `tb_switch_set_authorized()`（第 1839–1889 行）：`0` 走 `disapprove_switch()`，`1` 有 `sw->key` 时走 `tb_domain_approve_switch_key()` 否则 `tb_domain_approve_switch()`，`2` 在存在 key 时走 `tb_domain_challenge_switch_key()`；成功后写 `AUTHORIZED=<n>` uevent。
- `switch_attr_is_visible()`（第 2240–2269 行）在 `TB_SECURITY_NOPCIE`/`TB_SECURITY_DPONLY` 下隐藏 `authorized` 属性；`key` 属性仅在父设备与子设备安全级别都为 `TB_SECURITY_SECURE` 时可见；根交换机始终视为已授权（第 2555–2557 行）。
- [drivers/thunderbolt/domain.c](上游原文/linux/drivers/thunderbolt/domain.c) 的 `tb_security_names[]`（第 110–116 行）列出 `none`/`user`/`secure`/`dponly`/`usbonly`/`nopcie`；`security_show()`（第 261 行）输出当前级别；`iommu_dma_protection_show()`（第 251 行）输出 `tb->nhi->iommu_dma_protection`。

### 1.5 只读核对步骤（静态设计，未执行）

以下命令只读 sysfs、内核日志与 PCI 设备表，不修改安全级别、不写 `authorized`、不刷写 NVM：

```bash
# 查看内核启动与运行时日志中的 DMAR/IOMMU/Thunderbolt 线索
dmesg | grep -iE 'DMAR|iommu|thunderbolt|usb4'

# 查看平台 IOMMU 与设备映射相关 sysfs/内核参数（参数内容只读）
cat /proc/cmdline
ls -l /sys/bus/thunderbolt/devices/ 2>/dev/null

# 对每个 domain 读取当前安全级别与 IOMMU DMA 防护标志（只读）
for d in /sys/bus/thunderbolt/devices/domain*; do
  [ -d "$d" ] || continue
  printf '%s security=%s iommu_dma_protection=%s\n' \
    "$d" "$(cat "$d/security" 2>/dev/null)" "$(cat "$d/iommu_dma_protection" 2>/dev/null)"
done

# 列出 PCI 设备与当前驱动，核对热插拔设备是否出现在预期总线
lspci -nn -D
```

条件：仅在自有或书面授权的测试机上读取；`dmesg` 与 sysfs 读取可能需要 root，容器或受限环境可能看不到宿主 Thunderbolt/IOMMU 信息；无 Thunderbolt 控制器时 `domain*` 不存在属正常。
检测/噪声：这些命令本身不产生告警；只读输出用于确认 `iommu_dma_protection` 是否为 1、是否存在 `authorized=0` 的新设备、日志中是否有 DMA 翻译故障。

## 2. 检测观测与核对清单

### 2.1 内核与固件信号

- 启动日志：`ACPI DMAR:Host address width ...`、`ACPI DMAR:DRHD ...`、`ACPI DMAR:RMRR base/end ...`、`PCI-DMA: Using DMAR IOMMU`（来源：`Documentation/arch/x86/iommu.rst` 第 112–131 行示例）。
- 运行期 DMA 故障：`DMAR:[DMA Write] Request device [00:02.0] fault addr ...`、`DMAR:[fault reason 05] PTE Write access is not set` 等；设备地址与原因随平台命名不同，字段核对以本机内核日志为准。DMA 故障可能是驱动 bug 或未映射访问，需结合设备驱动与授权变更判断，不能单条即判定恶意。
- 中断侧：中断重映射初始化失败或 queued invalidation 超时会落在内核日志（具体字符串随内核版本核对）；`irq_remapping.c` 的失败分支可用于核对平台是否真正启用了中断重映射。

### 2.2 sysfs、事件与物理状态

- `/sys/bus/thunderbolt/devices/domainX/security`：`none`/`user`/`secure`/`dponly`/`usbonly`/`nopcie`；`/sys/bus/thunderbolt/devices/domainX/iommu_dma_protection`：`0`/`1`。
- `/sys/bus/thunderbolt/devices/<domain>-<port>/authorized`：`0` 未授权、`1` 已授权、`2` 挑战；`key` 属性存在且被写入说明启用了 secure connect；`unique_id`、`vendor`、`device`、`device_name` 用于设备身份核对。授权写入会触发 `AUTHORIZED=<n>` uevent，可结合 udev/systemd 日志或审计记录观察谁在何时授权。
- `udev`/策略侧：是否存在针对 `ATTRS{iommu_dma_protection}=="1"` 自动写 `authorized=1` 的规则；这是扩大可用性同时降低人工确认的行为，应在资产基线上明确记录。
- 物理侧：端口热插拔事件、扩展坞/外接 GPU/存储接入记录、BIOS/UEFI 中 Thunderbolt 安全级别与 `nopcie`/PCIe tunneling 设置、是否关闭 IOMMU（如 `intel_iommu=off`、`iommu=pt`）——这些会直接改变隔离强度。
- 其他隔离面：RMRR 保留映射（设备例外）、P2P 事务与 PCIe ACS 配置、SMM/SMRR 对 SMRAM 的保护（对应 R-DEEP-055；SMRAM 的 CPU 侧与 DMA 侧都需核对，不能仅凭 `iommu_dma_protection=1` 推断 SMM 防护完整）。
- 检测映射与遥测覆盖参考：[遥测覆盖与盲区/检测映射.md](../../../检测响应/检测工程与证据/遥测覆盖与盲区/检测映射.md)、[网络检测与协议日志/检测映射.md](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)；主机侧事件与审计采集条件按测试环境确认。

### 2.3 误报与覆盖边界

- 正常热插拔的扩展坞、外接显卡、雷电存储、调试器均会触发授权或设备接入；`none` 级别下固件自动连接、无需用户确认，不能把“新 PCI 设备出现”直接当成攻击。
- 部分系统依赖 IOMMU 做 DMA 防护并把安全级别设为 `none` 或 `user`，此时 `iommu_dma_protection=1` 才代表核心防线；若同时存在 RMRR、设备直通或 VFIO 映射，隔离边界要按设备和 domain 核对。
- 只读日志常无法看到 Thunderbolt 设备内部固件行为或 DMA 访问内容；需要结合内核 DMAR 故障、I/O 映射变更与物理接入记录综合判断。
- ATT&CK 映射：设备接入面可对照 `T1200`（Hardware Additions，写卡时核对）；DMA 重映射绕过、固件/管理面技术按本地 ATT&CK 版本核对，本文不硬写不确定的技术 ID。

## 3. 来源与许可

- 上游项目：Linux 内核（torvalds/linux），<https://github.com/torvalds/linux>；固定提交 `19ccdec18fd37b0d8444f1eccf231f2e344450a2`（2026-12-23，`git clone --depth 1 --filter=blob:none --sparse` 后按路径检出）；取得时间 2026-12-24；许可 GPL-2.0-only（内核 `COPYING`；文档与源文件 SPDX 标注以各文件头为准）。
- 归档范围：`COPYING`、`Documentation/arch/x86/iommu.rst`、`Documentation/admin-guide/thunderbolt.rst`、`drivers/iommu/intel/iommu.c`、`drivers/iommu/intel/irq_remapping.c`、`drivers/thunderbolt/switch.c`、`drivers/thunderbolt/domain.c`。未复制完整内核树、未归档 Intel VT-d/AMD-Vi 规范原文（规范需向厂商获取），也未归档 `Documentation/ABI/testing/sysfs-bus-thunderbolt`（文中字段以文档和驱动源码为准）。
- 许可边界：Linux 内核原文为 GPL-2.0-only，独立归档，不并入自写 MIT 内容；保留 `COPYING` 与源文件版权/许可头。本文中文拆解、核对清单与示例为本库补写（MIT）。
- 适用条件：仅用于隔离授权测试机与机制学习；具体平台的 `security`/`iommu_dma_protection`/日志字符串与固件实现随内核与硬件版本变化，写卡与现场核对时以实际输出为准。
- 证据状态：`静态摘录`（未运行 IOMMU/Thunderbolt 实验、未读取现场 sysfs、未插拔任何设备）。
