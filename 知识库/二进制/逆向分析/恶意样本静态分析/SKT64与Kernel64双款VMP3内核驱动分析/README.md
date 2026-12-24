# SKT64与Kernel64双款VMP3内核驱动分析

- 风险定性：极高危（泄露证书绕过 DSE / Ring -2 UEFI Bootkit / Ring -1 VT-x & AMD-V SVM 虚拟化 / BYOVD）
- 分析要点：Unicorn x64 离线 Ring-0 VMProtect 3.x 脱壳、`BOOTKIT.efi`（劫持 `bootmgfw.efi` -> `BlImgLoadPEImageEx`）、Intel VT-x `0x1145141919810` Hypercall 与 `IA32_LSTAR` 挂钩、内核直注 `TrustedInstaller` 启动器、AMD-V SVM `MySvmSvm`/`MSVM` 与 IOCTL `0xC8FFC448` 256 字节鉴权门控
- 安全说明：本目录仅收录纯静态分析报告、逆向方法论与离线分析脚本，不包含任何恶意软件原始二进制或加密样本包。

## 文档与脚本

- [深入静态分析报告](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南](纯静态逆向分析方法论与实操指南.md)

### 离线分析脚本与静态产物

- [01_triage_pe.py](scripts/01_triage_pe.py)
- [02_deep_audit.py](scripts/02_deep_audit.py)
- [03_inspect_drivers_and_comms.py](scripts/03_inspect_drivers_and_comms.py)
- [04_feature_and_ioctl_map.py](scripts/04_feature_and_ioctl_map.py)
- [05_extract_features_and_opcodes.py](scripts/05_extract_features_and_opcodes.py)
- [06_unpack_vmp_drivers.py](scripts/06_unpack_vmp_drivers.py)
- [07_analyze_unpacked_drivers.py](scripts/07_analyze_unpacked_drivers.py)
- [08_dissect_unpacked_internals.py](scripts/08_dissect_unpacked_internals.py)
- [09_deep_bootkit_and_hv_audit.py](scripts/09_deep_bootkit_and_hv_audit.py)
- [10_disasm_bootkit_and_hv.py](scripts/10_disasm_bootkit_and_hv.py)
- [11_check_bootkit_xrefs.py](scripts/11_check_bootkit_xrefs.py)
- [12_extract_disasm_evidence.py](scripts/12_extract_disasm_evidence.py)
- [13_build_textbook.py](scripts/13_build_textbook.py)
- [triage_summary.json](scripts/triage_summary.json)

<!-- kb-navigation:start -->

- [scripts/](scripts/README.md)
- [深入静态分析报告.md](深入静态分析报告.md)
- [纯静态逆向分析方法论与实操指南.md](纯静态逆向分析方法论与实操指南.md)

<!-- kb-navigation:end -->

## 来源与许可

- 类型：本库原创纯静态恶意样本分析报告与离线复现脚本
- 整理日期：2026-12-21
- 许可：MIT（见仓库根目录 [LICENSE](../../../../../LICENSE)）
