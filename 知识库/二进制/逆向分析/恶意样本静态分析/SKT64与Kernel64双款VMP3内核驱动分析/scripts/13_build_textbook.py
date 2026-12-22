# -*- coding: utf-8 -*-
"""
13_build_textbook.py
Build the self-contained practical reverse-engineering methodology textbook
`T:\\病毒分析\\sample4\\纯静态逆向分析方法论与实操指南.md`, modeled directly on
sample1's textbook structure: real thinking chains, debugging dead-ends &
breakthroughs, and collapsible `<details>` blocks embedding complete source
code and real captured outputs of scripts 01..12.
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE = Path(r"T:\病毒分析\sample4")
SCRIPTS = BASE / "scripts"
WORK = BASE / "_work"
OUT_MD = BASE / "纯静态逆向分析方法论与实操指南.md"


def format_output(text: str, max_lines: int = 160) -> str:
    lines = text.splitlines()
    if len(lines) <= max_lines:
        return "\n".join(lines).strip()
    head = lines[:100]
    tail = lines[-45:]
    omitted = len(lines) - len(head) - len(tail)
    return "\n".join(head + [f"... (中间省略 {omitted} 行完整输出，总计 {len(lines)} 行) ..."] + tail)


def make_details_block(script_name: str, title: str, cmd: str, cache: dict) -> str:
    src = (SCRIPTS / script_name).read_text(encoding="utf-8", errors="replace").strip()
    out = format_output(cache.get(script_name, "(无输出)"))
    return (
        f"<details>\n"
        f"<summary>展开查看完整源码与真实运行输出：{title}（scripts/{script_name}）</summary>\n\n"
        f"**复现命令**\n\n"
        f"```powershell\n{cmd}\n```\n\n"
        f"**完整源码（`scripts/{script_name}`）**\n\n"
        f"```python\n{src}\n```\n\n"
        f"**真实运行输出**\n\n"
        f"```text\n{out}\n```\n\n"
        f"</details>\n"
    )


def main():
    cache = json.loads((WORK / "outputs_cache.json").read_text(encoding="utf-8"))

    parts = []

    parts.append("""# VMProtect 3.x 内核驱动与 Bootkit / Hypervisor 纯静态逆向实战思维与方法论教材

大多数内核逆向记录只贴最终结论，或者遇到 VMProtect 3.x 加壳的 `.sys` 驱动就直接劝退、只分析外层未加壳的 Ring-3 控制端。本教材以 `T:\\病毒分析\\sample4`（`SKT64-Release.exe` / `SKT64.sys` 与 `Kernel64_Fast_1.0.2.4_Release.exe` / `Kernel64Drv.vmp.sys`）的完整静态逆向过程为载体，重点还原**分析过程中每一步的真实思考链路、初版漏判的教训、构建离线 Ring-0 Unicorn 脱壳器时的踩坑排错，以及脱壳后如何在几十 MB 镜像里秒级锁定 UEFI Bootkit、Intel VT-x 与 AMD-V SVM Hypervisor 的狩猎直觉**。

正文保留核心推理过程、关键反汇编证据与设计权衡；全部 12 个分析脚本的完整源码与真实运行输出均以可折叠块自包含在对应章节末尾，脱离任何外部文件即可独立复现。

## 第 1 章 复盘与破局：为什么只看 Ring-3 控制端会彻底漏掉“重头戏”

拿到 `T:\\病毒分析\\sample4` 时，顶层只有一个 14.4 MB 的 `SKT64-Release.exe` 和一个压缩包 `Kernel64_Fast_1.0.2.4_Release.zip`（内含 8.1 MB 的 `Kernel64_Fast_1.0.2.4_Release.exe` 与 7.56 MB 的 `Kernel64Drv.vmp.sys`）。初版分析只做了 Ring-3 控制端静态审计和驱动外层 PE 头检查，结果犯了一个在实战中最致命的盲区错误：

1. **Ring-3 零网络导入制造的“无害假象”**：`SKT64-Release.exe` 导入表里没有任何 `wininet`/`winhttp`/`ws2_32`，光看控制端会以为它完全离线运行；但把资源 `COREDRV/101` 里的 `SKT64.sys` 脱壳后才发现，它把网络通信直接下沉到了内核态——通过 `NETIO.SYS!WskRegister` 在 `.text` 里 17 处直连 `http://msdl.blackint3.com/download/symbols/`，彻底绕开所有用户态 API 监控。
2. **驱动外层 0 字节原节掩盖了真正的底层武器**：两款驱动都被 VMProtect 3.x 将 `.text`/`.rdata`/`.data`/`.pdata`/`INIT` 的磁盘 `RawSize` 清零，压缩加密塞进了 `.t)k`（熵值 `7.790`）和 `.j(?`（熵值 `7.657`）。不脱壳，永远看不到 `SKT64.sys` 内部藏着的 **24 KB Ring -2 UEFI Bootkit（`BOOTKIT.efi`）、512 B MBR、完整 Intel VT-x Hypervisor（`VMCALL` 魔数 `0x1145141919810`）与内核直注 `TrustedInstaller` 启动器**，也看不到 `Kernel64Drv.vmp.sys` 内部藏着的 **AMD-V SVM Hypervisor（`MySvmSvm` / `"MSVM"`）、内核态 Zydis 反汇编引擎与 `0xC8FFC448` 的 256 字节调用方鉴权网关**。

不过，前期的 Ring-3 勘测（`01`–`05`）并非无用功，它为我们建立了至关重要的**攻击面索引**：
- 从 `SKT64-Release.exe` 资源 `COREDRV/101`（偏移 `0x7B14B0`）静态剥离出 6,182,888 字节的 `SKT64.sys`，并提取出全部 88 个 `FILE_ANY_ACCESS` IOCTL（`0x00220400`–`0x002225XX`）与设备名 `\\\\.\\ArkDrv64`；
- 核验出两款独立开发的驱动竟然复用了同一家企业 `CN=福建六壬网安股份有限公司` 于 2016–2018 年签发/过期的两张泄露 Thawte 代码签名证书；
- 从 `Kernel64_Fast_1.0.2.4_Release.exe` 锁定了单复用 IOCTL `0xC8FFC448` 与 `0x2750` 字节请求包结构，为后续在脱壳驱动 `.text` 中一秒定位 `IRP_MJ_DEVICE_CONTROL` 分发器埋下锚点。
""")

    parts.append(make_details_block("01_triage_pe.py", "样本包全量 PE 基础画像与节表初筛", "python .\\scripts\\01_triage_pe.py", cache))
    parts.append(make_details_block("02_deep_audit.py", "资源 COREDRV/101 提取与 88 个 IOCTL 自动还原", "python .\\scripts\\02_deep_audit.py", cache))
    parts.append(make_details_block("03_inspect_drivers_and_comms.py", "驱动外层导入、Authenticode 签名与网络上下文审计", "python .\\scripts\\03_inspect_drivers_and_comms.py", cache))
    parts.append(make_details_block("04_feature_and_ioctl_map.py", "驱动加载器与功能模块映射提取", "python .\\scripts\\04_feature_and_ioctl_map.py", cache))
    parts.append(make_details_block("05_extract_features_and_opcodes.py", "控制端操作码与子系统分类提取", "python .\\scripts\\05_extract_features_and_opcodes.py", cache))

    parts.append("""
## 第 2 章 从零构建 Unicorn x64 Ring-0 VMProtect 3.x 离线脱壳引擎：五次踩坑与破局实录

严禁在宿主机加载任何未知内核驱动，又不想耗费时间搭双机 WinDbg 调试环境（而且 VMP 3.x 内核壳自带内核调试器检测），最干净、最快的路线是直接用 **Unicorn x64** 在纯用户态 Python 进程的内存里搭一个极简的“虚拟 Ring-0 沙箱”，让 VMP 3.x 自己把压缩节解压出来。

### 2.1 先看外层导入表：Ring-0 VMP 3.x 其实只需要 12 个内核 API

打开 `03_inspect_drivers_and_comms.py` 的输出，两款 VMP 3.x 驱动在外层 IAT 中暴露的内核导入高度一致，核心就四类：
1. `NtQuerySystemInformation`：用于查询 `SystemModuleInformation`（Class `11`），枚举当前系统已加载内核模块基址。
2. `ExAllocatePool` / `ExFreePoolWithTag`：用于申请模块枚举缓冲（`0x1040` 字节）和压缩字典缓冲（`0x3E6C` 字节）。
3. `IoAllocateMdl` / `MmProbeAndLockPages` / `MmMapLockedPagesSpecifyCache` / `MmUnlockPages` / `IoFreeMdl`：内核态没有 `VirtualProtect`，VMP 3.x 必须通过 MDL 把自己只读的 `.text`/`.rdata`/`.data`/`INIT` 重新映射为可写虚拟地址，再往里写解压字节。
4. `KeQueryActiveProcessors` / `KeSetSystemAffinityThread` / `KeRevertToUserAffinityThread` / `KeQueryPerformanceCounter` / `DbgPrint`：核数绑定与计时。

### 2.2 离线 Ring-0 仿真中的五次关键踩坑与破局

1. **第一道墙：不加载驱动怎么让 VMP 找到 `ntoskrnl.exe` 等模块的导出表？**
   VMP 3.x 拿到 `NtQuerySystemInformation(11)` 返回的模块列表后，会亲自顺着每个内核模块的 `ImageBase` 去解析它的 PE 导出表（`IMAGE_DIRECTORY_ENTRY_EXPORT`），寻找未列在 IAT 里的隐藏内核函数。
   **破局**：直接用只读 `open(..., 'rb')` 读取宿主机 `C:\\Windows\\System32\\` 下的 `ntoskrnl.exe`、`hal.dll`、`drivers\\fltmgr.sys`、`drivers\\fwpkclnt.sys`、`drivers\\netio.sys`、`drivers\\WdfLdr.sys`（绝不执行），用 `pefile` 展开内存镜像并映射到 Unicorn 高地址 `0xFFFFF80010000000` 起，同时按标准 **296 字节 `RTL_PROCESS_MODULE_INFORMATION`** 结构填入 `NtQuerySystemInformation(11)` 的返回缓冲区。两款驱动实测均精确调用 8 次 `NtQuerySystemInformation(11)` 并完整解析通过。
2. **第二道墙：MDL 重映射写回原节的巧妙直通**
   实测 `SKT64.sys` 调用 `IoAllocateMdl(0x140000000, 0x293A4D2, ...)`，`Kernel64Drv.vmp.sys` 调用 `IoAllocateMdl(0x140000000, 0x57E964, ...)`，紧接着调用 `MmProbeAndLockPages` 和 `MmMapLockedPagesSpecifyCache`。
   **破局**：在 Unicorn 里整个驱动镜像本来就是 `UC_PROT_ALL` 可读可写可执行的。我们只需在 `IoAllocateMdl` 时记录 `mdl_ptr -> orig_va`，在 `MmMapLockedPagesSpecifyCache(mdl_ptr, ...)` 时**直接把 `orig_va` 原样返回给 VMP**！这样 VMP 往 MDL 映射视图里写的每一个解压字节，都会分毫不差地落回原始 `.text`、`.rdata`、`.data`、`INIT` 与 `.jdA`/`.0i2` 节中。
3. **第三道墙：`UC_X86_INS_RDTSC` 挂钩报错与 `CPUID` 反虚拟化**
   初版脚本尝试用 `UC_HOOK_INSN` 同时拦截 `CPUID` 和 `RDTSC`，结果 Unicorn 直接抛出无效指令错误——因为 Unicorn x64 原生仿真 `RDTSC`，不支持将其作为 `UC_HOOK_INSN` 回调；而 `CPUID` 必须拦截，且在 `EAX == 1` 时清零 `ECX` 第 31 位（Hypervisor Present Bit），否则 VMP 3.x 会判定处于虚拟机中而拒绝解压。
4. **第四道墙：`GS_BASE` 与伪造 `KPCR` / `KTHREAD`**
   x64 Windows 内核代码随时可能执行 `mov rax, gs:[0x188]` 读取当前 `KTHREAD`。因此在启动仿真前，必须将 `UC_X86_REG_GS_BASE` 指向一片合法映射页 `0xFFFFF80000020000`，在 `+0x18` 写入自指针、在 `+0x188` 写入伪造 `KTHREAD` 地址。
5. **第五道墙：落盘重建 PE 节表**
   仿真器跑完 49.29 秒（`SKT64.sys`）和 58.50 秒（`Kernel64Drv.vmp.sys`）命中栈底哨兵返回地址 `0xFFFFF8000100F000` 后，直接从 `0x140000000` 读出完整内存镜像，将每个节的 `PointerToRawData` 改为 `VirtualAddress`、`SizeOfRawData` 改为页对齐后的 `VirtualSize`。最终还原率达到：`SKT64.sys` `.text` **87.4%**、`INIT` **96.6%**；`Kernel64Drv.vmp.sys` `.text` **84.5%**、`.rdata` **57.9%**、`INIT` **97.1%**、`.0i2` **89.8%**。
""")

    parts.append(make_details_block("06_unpack_vmp_drivers.py", "Unicorn x64 离线 Ring-0 VMProtect 3.x 通用脱壳引擎", "python .\\scripts\\06_unpack_vmp_drivers.py all", cache))

    parts.append("""
## 第 3 章 脱壳后的高信噪比狩猎：如何在 50 MB 镜像里秒级锁定 Bootkit 与内核注入载荷

`SKT64_unpacked.sys` 脱壳后体积高达 49.4 MB（其中 `.data` 占 39.5 MB）。如果把 49 MB 直接拖进 IDA 靠肉眼翻函数，效率极低。实战中最高效的打法是做两轮**自动化特征狩猎**：

### 3.1 第一轮：全镜像二次扫描内嵌 `MZ`/`PE` 与 MBR 特征

许多高危驱动会把二级载荷（Bootkit、释放器、提权小工具）以全局字节数组的形式直接编进 `.data` 或 `.rdata`。我们在 `07_analyze_unpacked_drivers.py` 和 `08_dissect_unpacked_internals.py` 中遍历脱壳镜像所有非零区间，搜索 `MZ` + `e_lfanew` 合法指向 `PE\\x00\\x00` 的结构，立刻在 `SKT64_unpacked.sys` 的 `.data` 中抓出 3 个重磅载荷：

1. `.data @ 0x48000`（512 B）：标准 x86 MBR 引导扇区（含 `Invalid partition table`、`Error loading operating system`）。
2. `.data @ 0x48240`（24,576 B）：`Subsystem == 10`（`IMAGE_SUBSYSTEM_EFI_APPLICATION`）的完整 64 位 UEFI Bootkit，调试目录直接暴露 PDB 路径 `BOOTKIT.pdb`！
3. `.data @ 0x4F690`（11,776 B = `0x2E00`）：完整的 64 位 Windows 可执行文件，反汇编其主函数 `0x180001000` 证实它只做一件事：`OpenSCManagerW(0xF003F)` -> `OpenServiceW(L"TrustedInstaller", 0xF01FF)` -> `StartServiceW`。

### 3.2 第二轮：用 RIP 相对寻址反查 `.text` 精确调用点

光在 `.data` 里找到载荷还不够，必须证明驱动代码确实引用了它们，而不是编译器残留死数据。在 x86-64 下，驱动代码引用全局变量几乎全部采用 RIP 相对寻址（`lea reg, [rip + disp32]`，机器码 `48/4C 8D 05/0D/15/1D/25/2D/35/3D <disp32>`）。`11_check_bootkit_xrefs.py` 仅用 30 行 Python 遍历 `.text` 计算 `next_rip + disp32`，不到 1 秒就精准锁死了三处调用点：
- `0x140001F12` -> 引用 `0x140048240`（`BOOTKIT.efi`）
- `0x140006F2B` -> 引用 `0x140048000`（512 B MBR）
- `0x14000E9E5` -> `lea r8, [rip + 0x40ca4]`（即 `0x14004F690`）配合 `mov edx, 0x2e00` 直接调用 `0x14000EC90`（内核态跨态注入函数），证据链 100% 闭环。
""")

    parts.append(make_details_block("07_analyze_unpacked_drivers.py", "脱壳驱动字符串、WSK/Zydis/无文件特征与特权指令初扫", "python .\\scripts\\07_analyze_unpacked_drivers.py", cache))
    parts.append(make_details_block("08_dissect_unpacked_internals.py", "脱壳驱动内嵌 PE/MBR 剥离与内部结构剖析", "python .\\scripts\\08_dissect_unpacked_internals.py", cache))
    parts.append(make_details_block("11_check_bootkit_xrefs.py", "RIP 相对寻址交叉引用扫描锁定 Bootkit/MBR/注入器调用点", "python .\\scripts\\11_check_bootkit_xrefs.py", cache))

    parts.append("""
## 第 4 章 特权指令指纹狩猎：静态定位 Intel VT-x 与 AMD-V SVM Hypervisor

普通 ARK 驱动只用常规内核 API，而真正具备 Ring -1 硬件虚拟化能力的驱动，无论怎么混淆业务字符串，其底层的 CPU 虚拟化指令机器码在脱壳后的 `.text` 中是无法隐藏的。

### 4.1 Intel VT-x 指令指纹锁定 `SKT64.sys` 的 `0x1145141919810` 后门

在 `09_deep_bootkit_and_hv_audit.py` 与 `10_disasm_bootkit_and_hv.py` 中，我们对脱壳 `.text` 直接搜索 Intel VMX 特权操作码：
- `vmxon`（`F3 0F C7`）、`vmxoff`（`0F 01 C4`）、`vmwrite`（`0F 79`）、`vmlaunch`（`0F 01 C2`）、`vmresume`（`0F 01 C3`）、`vmcall`（`0F 01 C1`）、`invept`（`66 0F 38 80`）。

在 `SKT64_unpacked.sys` 中一次性扫出 **81 处 `vmwrite`** 与完整 VMX 生命周期函数。顺着 `vmcall` 交叉引用回溯到 VMEXIT 分发器 `0x14001DFEE`，立刻看到极具特征的 64 位立即数 `movabs rcx, 0x1145141919810` 以及 `cpuid(0x40000001)` 对 `"Hv#1"`（`0x48762331`）的 Hyper-V 共存检测，随后顺藤摸瓜拆解出 `RSI = 0..7` 全部 8 路 Hypercall（包括 EPT Split-Page 无痕挂钩安装/卸载 `0x14001E0FB` 与 `vmxoff` 卸载 `0x14001E0BC`）。同时通过搜索 `wrmsr`（`0F 30`）还在 `0x140003E83` 抓到了直接改写 `IA32_LSTAR`（`0xC0000082`）的系统调用劫持点。

### 4.2 AMD-V（SVM）指令指纹锁定 `Kernel64Drv.vmp.sys` 的 `MySvmSvm` 循环

对 `Kernel64Drv_unpacked.sys` 执行同一套特权指令扫描，VMX 指令为 0，但 AMD-V SVM 指令 `vmload`（`0F 01 DA`）、`vmrun`（`0F 01 D8`）、`vmsave`（`0F 01 DB`）精准命中 `0x140001357`–`0x14000135D`！反汇编该 190 字节汇编桩，完整呈现了标准 AMD SVM 虚拟化主循环（保存 16 GPR + `xmm0..xmm5` -> 调用 `0x14002E310` 处理 VMEXIT -> 卸载分支置 `mov ecx, 0x4d56534d` 即 `"MSVM"` 后 `jmp rbx` 返回 Guest），同时由 `wrmsr` 扫描锁定 `0x14001C40F` 对 Hyper-V 合成 MSR `0x40000021` 的写入。
""")

    parts.append(make_details_block("09_deep_bootkit_and_hv_audit.py", "Intel VT-x / AMD-V SVM / MSR / CR0 特权指令全景审计", "python .\\scripts\\09_deep_bootkit_and_hv_audit.py", cache))
    parts.append(make_details_block("10_disasm_bootkit_and_hv.py", "Bootkit、VT-x VMCALL、AMD SVM 与 IOCTL 分发器深度反汇编", "python .\\scripts\\10_disasm_bootkit_and_hv.py", cache))

    parts.append("""
## 第 5 章 IOCTL 协议面逆向与汇编级证据闭环

判断一款带泄露签名的内核驱动是否容易被黑产武器化为 BYOVD（自带易受攻击驱动），最关键的审计点不是它“能做什么”，而是**“谁能调用它”**。

我们在第 1 章从 Ring-3 提取了两个关键锚点：`SKT64` 的 `0x00220400..0x002225XX` 与 `Kernel64Drv` 的 `0xC8FFC448`。在脱壳驱动的 `.text` 中直接搜索这两个 32 位立即数，瞬间落到各自的 `IRP_MJ_DEVICE_CONTROL` 入口：
- **`SKT64.sys`**：88 个 `FILE_ANY_ACCESS` IOCTL 无任何调用方令牌或签名校验，甚至在 `0x140003E88` 直接暴露 `IA32_LSTAR` 改写原语，任意具备管理员权限的第三方恶意程序只要打开 `\\\\.\\ArkDrv64` 即可直接接管内核。
- **`Kernel64Drv.vmp.sys`**：`0x14000E204` 先校验单复用 IOCTL `0xC8FFC448`，再经 `0x14000F0AC` 验证包结构，随后强制调用 `0x14000F3A8`——用两轮 8 × `movups` 从 `[req + 0x13E4]` 提取 **256 字节调用方鉴权块**交由 `0x14000CBFC` 校验，未通过直接返回 `STATUS_ACCESS_DENIED`（`0xC0000022`），通过后才遍历 `0x14008C751` 的 11 个子系统处理器表。

最后，编写 `12_extract_disasm_evidence.py` 将全套原始 PE、脱壳镜像、内嵌载荷的完整 MD5/SHA1/SHA256、节表熵值与每一处核心汇编证据一次性汇总固化，确保报告中引用的每一个地址、每一条指令、每一个字节都有机器可复验的原始输出支撑。
""")

    parts.append(make_details_block("12_extract_disasm_evidence.py", "全量哈希、脱壳前后节表与核心汇编证据统一提取脚本", "python .\\scripts\\12_extract_disasm_evidence.py", cache))

    parts.append("""
## 第 6 章 综合定性思维：如何区分高阶 ARK 工具、BYOVD 武器化面与恶意 Rootkit

面对同时具备“泄露签名证书 + VMP3 强加壳 + UEFI Bootkit + Ring -1 Hypervisor”的样本，切忌陷入两种极端：要么看到 ARK 界面就轻信“只是安全工具”，要么看到 Bootkit/Hypervisor 就武断扣上“远控木马”帽子。客观的工程定性应基于三条硬证据链交叉验证：

1. **外连与持久化意图验证**：两款工具的所有外连经汇编级审计均指向 PDB 符号服务器（`SKT64.sys` 内核态 WSK 访问 `msdl.blackint3.com`；`Kernel64` 用户态访问 `msdl.saileaxh.com`），无 C2 回连、无数据窃取、无静默自启传播链，因此定性为**高阶内核研究/攻防对抗 ARK 套件**而非远控木马。
2. **能力上限与实际风险分离**：即便工具作者的初衷是 ARK 调试与对抗研究，`SKT64.sys` 同时集成了泄露签名（绕过 DSE）、可落地 `BOOTKIT.efi`（劫持 `bootmgfw.efi` -> `BlImgLoadPEImageEx`）、VT-x 后门魔数（`0x1145141919810`）与 88 个无鉴权 `FILE_ANY_ACCESS` IOCTL，一旦出现在真实宿主机上，其**可被恶意软件直接复用的 BYOVD 武器化风险与系统稳定性风险（PatchGuard / ESP 污染）与顶级商业 Rootkit 等同**。
3. **零执行安全闭环收尾**：所有静态分析与离线脱壳完成后，必须彻底删除临时解压与脱壳目录（`_work/`），全盘复检确认零裸 `.exe`/`.sys`/`.efi` 残留，仅以加密归档 `samples_encrypted.7z`（密码 `virus`，`-mhe=on`）与纯文本报告/脚本留存。
""")

    final_md = "\n".join(parts)
    OUT_MD.write_text(final_md, encoding="utf-8")
    print(f"[+] Built {OUT_MD} ({len(final_md.encode('utf-8')):,} bytes, {len(final_md.splitlines()):,} lines)")


if __name__ == "__main__":
    main()
