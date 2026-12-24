# 上游原文归档说明：外设接口与 DMA 信任边界

本目录保存 [BadUSB与Facedancer.md](../BadUSB与Facedancer.md) 与 [PCIe-DMA与Thunderbolt.md](../PCIe-DMA与Thunderbolt.md) 引用的源码、内核文档与许可原件，按原字节复制，未做翻译或改写。取得时间统一为 **2026-12-24**，仅作静态阅读与离线文档核对。

- 版权与分发边界：Facedancer 为 BSD-3-Clause，Linux 内核为 GPL-2.0-only；上游原文**独立归档，不并入自写 MIT 内容**，保留原版权/许可文本与源文件头。
- 证据状态：`静态摘录`（未运行 Facedancer、未连接 USB 硬件；未在启用 IOMMU/Thunderbolt 的机器运行命令或插拔设备）。

## 来源 URL、固定版本与许可

| 子目录 | 上游项目与 URL | 固定 tag / 分支与提交 commit | 许可与许可文件 | 源文件数（不含许可/说明） |
| --- | --- | --- | --- | --- |
| `facedancer/` | greatscottgadgets/facedancer，<https://github.com/greatscottgadgets/facedancer> | `master`，commit `98790aa1b70785b235bfb2a39344c128a7c24ba9`（2026-11-05） | BSD-3-Clause（`LICENSE`） | 6 |
| `linux/` | torvalds/linux，<https://github.com/torvalds/linux> | `master`，commit `19ccdec18fd37b0d8444f1eccf231f2e344450a2`（2026-12-23，`git clone --depth 1 --filter=blob:none --sparse` 后按路径检出） | GPL-2.0-only（`COPYING`；文档/源文件 SPDX 以各文件头为准） | 6（2 份文档 + 4 个驱动源文件） |

## 各文件说明与对应主文档小节

| 归档相对路径 | 原仓库路径 | 选取内容与关键函数/字段 | 对应主文档小节 |
| --- | --- | --- | --- |
| `facedancer/LICENSE` | `LICENSE` | BSD-3-Clause 全文（三条款） | 来源与许可 |
| `facedancer/facedancer/descriptor.py` | `facedancer/descriptor.py` | `USBDescriptor` 基类与描述符类型号定义（L49–81） | —（设备描述符基础） |
| `facedancer/facedancer/device.py` | `facedancer/device.py` | `USBDevice` 默认 `vendor_id=0x610b`、`product_id=0x4653`（L61–73） | 1.2 |
| `facedancer/facedancer/classes/hid/descriptor.py` | `facedancer/classes/hid/descriptor.py` | `_hid_item_generator`（L19–44）、`_io_item_generator`（L46–70）、`HIDReportDescriptor.__call__`（L136–160） | 1.1 |
| `facedancer/facedancer/classes/hid/keyboard.py` | `facedancer/classes/hid/keyboard.py` | `KeyboardModifiers`（L149）、`KeyboardKeys`（L160）、`get_scancode_for_ascii`（L336–346） | 1.3 |
| `facedancer/facedancer/devices/keyboard.py` | `facedancer/devices/keyboard.py` | `USBKeyboardDevice`（L23）、`KEY_ROLLOVER=8`、HID 接口/端点（L35–43）、`HIDDescriptor` 原始串（L53–56）、`ReportDescriptor`（L60–119）、`_generate_hid_report`（L125–133）、`handle_data_requested`（L136–138）、`type_scancode`/`type_string`（L169–237） | 1.2、1.3 |
| `facedancer/examples/rubber-ducky.py` | `examples/rubber-ducky.py` | 上游键盘输入演示（L10–23） | 1.3、1.5 |
| `facedancer/README.md` | `README.md` | Facedancer 3.0 项目说明与文档入口 | 来源与许可 |
| `linux/COPYING` | `COPYING` | GPL-2.0-only 全文 | 来源与许可 |
| `linux/Documentation/arch/x86/iommu.rst` | `Documentation/arch/x86/iommu.rst` | ACPI DMAR/DRHD/RMRR/IVRS（L11–27）、Intel RMRR 保留区（L29–42）、IOVA `dma_map_*`（L55–73）、中断与 P2P 例外（L75–77）、故障报告与示例（L89–132） | 1.1、2.1 |
| `linux/Documentation/admin-guide/thunderbolt.rst` | `Documentation/admin-guide/thunderbolt.rst` | 安全级别 `none/user/secure/dponly/usbonly/nopcie`（L43–86）、`domainX/security`（L87–95）、`authorized` 与 `key` 流程（L101–168）、IOMMU DMA 防护与 `iommu_dma_protection`/udev 示例（L180–197） | 1.4、2.2 |
| `linux/drivers/iommu/intel/iommu.c` | `drivers/iommu/intel/iommu.c` | `__iommu_flush_iotlb()`（L803 起）、`iommu_enable_translation()`（L977–991）、`domain_context_mapping_one()`（L1178 起）、`dmar_domain_attach_device()`（L1345–1389）、`intel_iommu_init_qi()`（L1442 起）、`intel_iommu_init()`（L2716 起） | 1.2 |
| `linux/drivers/iommu/intel/irq_remapping.c` | `drivers/iommu/intel/irq_remapping.c` | `qi_submit_sync()` 调用（L153）、`parse_ioapics_under_ir()`（L959 起）、`intel_irq_remapping_prepare_irte()`（L1346 起、调用点 L1469） | 1.3 |
| `linux/drivers/thunderbolt/switch.c` | `drivers/thunderbolt/switch.c` | `authorized_show()`（L1805）、`tb_switch_set_authorized()`（L1839–1889，0/1/2 分支与 `AUTHORIZED=` uevent）、`authorized_store()`（L1893–1911）、`switch_attr_is_visible()`（L2240–2269）、根交换机默认授权（L2555–2557） | 1.4 |
| `linux/drivers/thunderbolt/domain.c` | `drivers/thunderbolt/domain.c` | `tb_security_names[]`（L110–116）、`iommu_dma_protection_show()`（L251–259）、`security_show()`（L261–272） | 1.4 |

## 排除范围与校验

- 排除了 Facedancer 的后端/测试/文档源码与第三方依赖；排除了 Linux 内核其余树、Intel VT-d/AMD-Vi 规范原文、`Documentation/ABI/testing/sysfs-bus-thunderbolt` 等未在正文直接引用的文件。
- `SHA256SUMS.txt` 记录本目录除自身外全部文件的 SHA-256（含本 `README.md` 与许可文件），每行 `<hash>  <相对路径>`（相对本目录，正斜杠分隔）。
