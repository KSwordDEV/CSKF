# -*- coding: utf-8 -*-
"""
19_build_textbook.py - Build a deep, reasoning-first, self-contained reverse-engineering
textbook at T:\\病毒分析\\sample1\\纯静态逆向分析方法论与实操指南.md.
Embeds all 24 real scripts + verified outputs inside collapsible <details> blocks so the
main text stays focused on pure analytical methodology, decision trees, dead-end debugging,
end-to-end VMP3 emulation breakthrough, and cryptanalysis reasoning.
"""
import json
import os
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = r"T:\病毒分析\sample1"
SCRIPTS_DIR = os.path.join(BASE_DIR, "scripts")
OUT_MD = os.path.join(BASE_DIR, "纯静态逆向分析方法论与实操指南.md")
CACHE_JSON = os.path.join(BASE_DIR, "unpacked", "script_outputs_cache.json")


def read_text(path: str) -> str:
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().replace("\r\n", "\n")


def load_outputs() -> dict:
    return json.load(open(CACHE_JSON, "r", encoding="utf-8"))


def collapsible_script(label: str, script_name: str, cmd: str, outputs: dict) -> str:
    src = read_text(os.path.join(SCRIPTS_DIR, script_name)).rstrip("\n")
    out = outputs.get(script_name, "[无输出]").strip()
    return (
        f"<details>\n"
        f"<summary>展开查看完整源码与真实运行输出：{label}（scripts/{script_name}）</summary>\n\n"
        f"**复现命令**\n\n"
        f"```powershell\n{cmd}\n```\n\n"
        f"**完整源码（`scripts/{script_name}`）**\n\n"
        f"```python\n{src}\n```\n\n"
        f"**真实运行输出**\n\n"
        f"```text\n{out}\n```\n\n"
        f"</details>\n\n"
    )


def main():
    outputs = load_outputs()
    assert len(outputs) == 24, f"Expected 24 cached outputs, got {len(outputs)}"

    parts = []

    parts.append("""# 加壳与 VMProtect 3.x 样本纯静态逆向实战思维与方法论教材

大多数逆向文章只贴最终脚本和运行结果，读者看完只知道“用了什么工具”，一旦换一个陌生样本仍然无从下手。本教材以 `T:\\病毒分析\\sample1`（42.7 MB VMP 3.x 主程序 + 6.6 MB VMP 3.x DLL + 839 KB 自定义花指令壳工具）的完整静态分析为载体，重点还原**分析过程中每一步的真实思考链路、决策权衡、踩坑排错与破局直觉**——包括我们最初误判为 `RDTSC` 失败、随后反向深挖定位真正的 `sbiedll.dll` 与 `LdrFindResource_U` 热补丁并最终 100% 跑通 VMP3 保护函数 `scs(input)` 的完整纠偏过程。

正文只保留推理过程、关键反汇编/字节证据与核心结论；全部 24 个实战脚本的完整源码及实测输出均以可折叠块自包含在对应章节末尾，既不打断阅读节奏，又能脱离任何外部文件独立复现。

## 第 1 章 拿到陌生样本包时的全局策略：不要一上来就硬刚 42 MB 主程序

面对 `T:\\病毒分析\\sample1` 里的 4 个文件（`健侠全粉丝专用.exe` 42.7 MB、`scs.dll` 6.6 MB、`解锁和锁定磁盘和文件夹.exe` 839 KB、`重要提示必看.txt`），新手最容易犯的错误是直接把 42.7 MB 的主程序拖进 IDA，结果等半小时分析完发现 `.text` 全是加密垃圾或 38 MB 的 `.vmp0` 字节码，瞬间丧失方向。

### 1.1 先做“低成本情报收割”与“由软到硬”的攻击顺序

在写任何脱壳代码之前，我们先执行静态初筛（`01_triage.py`、`02_inspect_eps.py`），并阅读 `重要提示必看.txt`。此时大脑里应该立刻形成一张作战地图：

1. **熵值与节表暴露壳型分界**：
   - `解锁和锁定磁盘和文件夹.exe`：没有 `.vmp0`/`.vmp1`，入口 `0x00498188` 位于 RWX 属性的 `.text` 节末尾，原始文件只有 839 KB。这是一个典型的自定义压缩/花指令壳，难度最低，最适合作为突破口验证样本作者的编译工具链（确认是不是易语言静态编译）。
   - `scs.dll`：存在 `.vmp0`（熵 `7.891`）和 `.vmp1`（熵 `7.968`），体积仅 6.6 MB，且只有一个导出函数 `scs`（`RVA 0x13EE`），`重要提示必看.txt` 又特意强调“scs.dll 不可以删除”。这意味着它是**同版本 VMProtect 3.x 的最小试验田**：在 6.6 MB 的 DLL 上调通离线 VMP 脱壳器只需要 30-56 秒一轮，而在 42.7 MB 的主程序上跑一轮要 5 分钟。**先拿小样本调通通用引擎，再一键套大样本，这是逆向工程里最关键的效率杠杆。**
   - `健侠全粉丝专用.exe`：42.7 MB，`.vmp1` 熵值高达 `7.999`（几乎等于纯随机密文），且 VersionInfo 显示与 `scs.dll` 同属 `CompanyName: 健侠全`。因此它可以排在最后，直接复用在 `scs.dll` 上打磨成熟的 VMP 3.x 脱壳器。

2. **确立零执行边界**：
   因为样本来源不明且被标注为真实病毒，宿主机上**绝不能执行任何样本字节**（包括 `LoadLibrary` 读导出、双击运行或用宿主机调试器跑起来）。纯静态解析能拿元数据，但拿不到加密压缩后的 `.text` 和 `.rdata`。唯一的破局工具是 **Unicorn Engine**——它在纯 Python 分配的虚拟内存里解释执行 x86 机器码，完全隔离于 Windows 内核，既能跑完壳的解压循环乃至直接调用受 VMP 保护的导出函数，又没有任何感染宿主机的物理可能。

""")
    parts.append(collapsible_script("样本包全量静态初筛", "01_triage.py", r"python .\scripts\01_triage.py", outputs))
    parts.append(collapsible_script("三款 PE 入口点反汇编画像", "02_inspect_eps.py", r"python .\scripts\02_inspect_eps.py", outputs))

    parts.append("""## 第 2 章 突破口实战：如何从零拿下自定义花指令壳

先攻克 `解锁和锁定磁盘和文件夹.exe` 有双重收益：第一，验证该工具箱到底有没有藏木马后门；第二，提前摸清作者使用的编译器特征（易语言静态编译的入口、支持库与外部 DLL 调用习惯）。

### 2.1 怎么在 Unicorn 里精准抓到 OEP，而不是漫无目的地跑死循环

静态看入口 `0x00498188` 时，我们发现它位于 `.text` 节的最末端（`.text` 从 `0x00401000` 到 `0x00499000`）。解压壳的工作模式几乎是固定的：壳代码在高地址（`>= 0x00497000`）循环解密低地址的代码区，修完 IAT 后一个远跳（或 `push OEP; ret`）落回低地址的原始代码区。

因此设计 `03_unpack_locker.py` 时，不需要去逆向壳的解密算法本身——**让壳自己替我们解密**，我们只需要在 Unicorn 里设好两个守卫：

1. **极简 API 桩守卫**：壳在解压阶段一般只会调用 `VirtualAlloc`、`VirtualProtect`、`LoadLibraryA`、`GetProcAddress` 这几个内存与加载 API。我们在 `0x70000000` 放一堆 `nop; ret` 假桩填进 IAT，用 `UC_HOOK_CODE` 拦截，按 `stdcall` 规则平衡栈（`ESP += 4 + nargs * 4`）并返回假地址。只要遇到壳之外的陌生 API，立刻停机，因为那说明已经进入真实 CRT 启动代码了。
2. **跨区间执行守卫（OEP 陷阱）**：只要 `EIP` 首次落入 `0x00401000 <= address < 0x00497000`，立刻停机并把 `0x00400000` 起的整个内存镜像 dump 出来。

结果非常干净：Unicorn 执行了 `1,606,476` 条指令后，精准停在 `0x00478301`——标准的 VC6 `WinMainCRTStartup`，同时 `.rdata` 里露出了 `系统核心支持库` 和 4 个外部 API（`PostMessageA`、`FindWindowExA`、`CloseHandle`、`CreateFileA`），一举证实整个样本包都是**易语言静态编译**。

### 2.2 脱壳后代码还是乱码？识别并消灭花指令的思路

把 `locker_unpacked.exe` 的易语言用户代码区（`0x00401000..0x00401820`）反汇编出来，你会发现指令流被大量莫名其妙的 `jb`、`jae`、`in`/`out` 非法指令打断。新手看到这里常以为“脱壳没脱干净”，其实这只是**反线性扫描花指令**——故意在恒成立跳转后面塞 1 字节垃圾（比如 `0xE8` 伪造一个 `call` 的开头），骗反汇编器把后面的真指令吃掉。

破解花指令的正确思路不是手动逐行改，而是**盯住前 50 字节找重复出现的机器码模板**：

- 看到 `F9 72 01 XX`：`F9` 是 `stc`（强行置 `CF=1`），`72 01` 是 `jb +1`（`CF=1` 时必跳），跳过 1 字节垃圾 `XX`。这 4 个字节对程序状态零影响，直接整体覆盖为 4 个 `0x90`（`NOP`）。
- 看到 `F8 73 01 XX`：`F8` 是 `clc`（强行清 `CF=0`），`73 01` 是 `jae +1`（`CF=0` 时必跳），跳过 1 字节垃圾 `XX`。直接覆盖为 4 个 `NOP`。
- 看到 `EB 01 XX`：无条件短跳跳过 1 字节垃圾，覆盖为 3 个 `NOP`。
- 看到 `E8 00 00 00 00 83 04 24 NN C3`：`call $+5` 把下条地址压栈，`add dword ptr [esp], NN` 把返回地址往后挪 `NN` 字节再 `ret`，本质就是跳过 `NN - 5` 字节垃圾。整段 `5 + NN` 字节直接铺平为 `NOP`。

为什么用等长 `NOP` 替换而不是删除字节？因为**绝对不能破坏原有指令的相对偏移（`rel32`）和函数入口地址**。`07_deobf_locker.py` 跑一遍，一次性抹平 126 处花指令，反汇编时顺手跳过 `nop` 并把落在 `.rdata` 的指针自动按 GBK 解码注释出来，不到 2 秒就看穿了全部逻辑：

- 锁定原理（`0x004014C6`）：调 `CreateFileA(path, dwDesiredAccess=1, dwShareMode=0, NULL, OPEN_EXISTING=3, FILE_FLAG_BACKUP_SEMANTICS=0x02000000, NULL)`。利用 `dwShareMode=0`（完全独占）强行占住文件夹句柄，别人就打不开也删不掉。
- 解锁原理（`0x0040134A`）：`CloseHandle` 释放句柄。
- 隐藏弹窗（`0x0040111F`）：100ms 定时器不断 `FindWindowExA("#32770", "位置不可用")` 并发 `WM_CLOSE`，掩盖独占锁引发的系统报错；`F6`（`0x75`）切换窗口隐藏。

至此，组件 1 彻底结案：纯正的目录独占锁工具，零恶意后门。

""")
    parts.append(collapsible_script("离线 Unicorn 脱壳器（捕获 OEP 0x00478301）", "03_unpack_locker.py", r"python .\scripts\03_unpack_locker.py", outputs))
    parts.append(collapsible_script("126 处花指令清除与带注释反汇编", "07_deobf_locker.py", r"python .\scripts\07_deobf_locker.py", outputs))

    parts.append("""## 第 3 章 攻克 VMProtect 3.x：离线仿真中的七次“踩坑—定位—破局”实录

把同样的极简 Unicorn 思路直接套在 `scs.dll` 上会立刻报错崩溃。因为 VMProtect 3.x 的壳引导器（`.vmp1`）是商用级保护器，它根本不相信外部环境。下面完整复盘我们在 `04_unpack_vmp.py` -> `04b_unpack_vmp_full_iat.py` -> `16_trace_scs_e2e.py` -> `20_emulate_scs_export.py` -> `22_crack_scs_algo.py` 的迭代过程中，如何**每撞一次墙就反推一层机制，最终 100% 打穿 VMP 3.x 全套防御并实测运行受保护导出函数**。

### 3.1 第一道墙：`fs:[0x30]` 与 `fs:[0xC0]` 非法内存读取

刚启动仿真，壳在几百条指令内就访问 `fs:[0x30]` 崩了。原因很明确：VMP 3.x 不通过 IAT 调 `GetModuleHandle`，而是自己读 `TEB->PEB->Ldr` 链表找 `ntdll.dll` 和 `kernel32.dll` 的基址，再通过 `fs:[0xC0]`（WoW64 系统调用门）直接发系统调用，从而彻底绕过应用层 API Hook。

**破局思路**：在 Unicorn 里手工造一套最小 x86 保护模式运行环境。写 4 条 GDT 描述符把 `FS` 选择子 `0x18` 的基址钉在 `0x00020000`（TEB），在 `TEB+0x30` 指向 `PEB (0x00022000)`，在 `TEB+0xC0` 指向我们控制的 `wow64_stub (0x00030000)`，再把主模块、`ntdll.dll`、`kernel32.dll`、`user32.dll` 严格按双向循环链表挂进 `PEB_LDR_DATA` 的三条链表（`InLoadOrder`、`InMemoryOrder`、`InInitializationOrder`）。

### 3.2 第二道墙：WoW64 原生反调试系统调用让壳静默退出

环境搭好后，壳开始高频调用 `wow64_stub`，打印出 `EAX`（即 Windows 10 x86 WoW64 的系统调用号 SSN），立刻暴露了 VMP 的反调试手法：

- 拦截到 `SSN 0x19`（`NtQueryInformationProcess`），第二参数 `ProcessInformationClass` 依次传入 `0x07`、`0x1E`、`0x1F`：
  - `0x07`（`ProcessDebugPort`）：必须往输出缓冲写 `0` 并返回 `0`。
  - `0x1E`（`ProcessDebugObjectHandle`）：这里是个经典坑点——**如果返回 `0`（成功），VMP 反而认为调试对象存在！** 正常无调试器时 Windows 内核必须返回 `STATUS_PORT_NOT_SET (0xC0000353)`。
  - `0x1F`（`ProcessDebugFlags`）：另一个反转坑点——必须写回 `1`（`NoDebugInherit` 标志为 1 表示未被调试），写 `0` 会被当成正在被调试。
- 拦截到 `SSN 0x36`（`NtQuerySystemInformation`），第一参数 `0x23`（`SystemKernelDebuggerInformation`）：需写回 2 字节 `0x00, 0x01`（内核调试器未启用且不存在）。

### 3.3 第三道墙：`NtOpenFile -> NtCreateSection -> NtMapViewOfSection` 文件完整性校验

过了反调试后，日志里突然连续出现三个文件映射系统调用：`SSN 0x33`（`NtOpenFile`）-> `SSN 0x4A`（`NtCreateSection`）-> `SSN 0x28`（`NtMapViewOfSection`）。

**思考定位**：脱壳器为什么要映射磁盘文件？这是 VMP 3.x 的**磁盘映像完整性校验**——它把磁盘上原始的 `scs.dll` 映射到内存，和内存里正在运行的节区做哈希比对，防止有人打磁盘补丁。如果我们图省事让 `NtMapViewOfSection` 返回失败或返回一块全零内存，VMP 会直接弹窗报文件损坏并中止解压。

**破局思路**：极其优雅——既然 `raw = open(sample_path, "rb").read()` 已经在 Python 内存里了，当 `NtMapViewOfSection` 被调用时，我们在 Unicorn 堆里分配一块等大空间，把 `raw` 原封不动写进去，把基址和真实文件大小写回出参。VMP 算出来的哈希和磁盘 100% 吻合，瞬间放行！

靠这三招，`04_unpack_vmp.py` 已经能把 `scs.dll`（38.3 秒）和 42.7 MB 的 `健侠全粉丝专用.exe`（334.3 秒，解压出 84.6 MB 完整镜像）的全部 `.text`、`.rdata`、`.data`、`.vmp0` 节区 100% 还原出来。

### 3.4 第四道墙：为什么 VMP 修 IAT 修到一半就停了？——“零执行 SysWOW64 导出表收割术”

如果想进一步在 Unicorn 里跑通 `scs.dll` 的完整 IAT 修复乃至执行导出函数 `scs()`，我们很快遇到新问题：VMP 遍历 PEB 找到 `kernel32.dll`、`user32.dll`、`ole32.dll` 等 14 个系统 DLL 后，会直接解析它们的 PE 导出表（EAT）做**名称二分查找**。手工伪造二三十个 API 根本不够，只要有一个 `krnln` 或 MFC 用到的导出名找不到，IAT 修复就会卡死。

**破局思路（`04b_unpack_vmp_full_iat.py`）**：宿主机 `C:\\Windows\\SysWOW64` 下就有全套真实的 32 位系统 DLL，但绝对不能加载它们。我们可以用 `pefile.PE(path, fast_load=True)` **只读磁盘上的导出表元数据**，抽出全部 9,203 个真实导出函数名，按 ASCII 字典序排好（满足 EAT 二分查找前提），在 Unicorn 内存 `0x60000000+` 动态合成 14 个结构完全合法的伪 DLL 镜像。这样既保持 100% 零宿主机执行，又让 VMP 看到了一个完美的 Windows 导出符号宇宙。

### 3.5 第五道墙：`CloseHandle` 陷阱与 `popfd(TF=1)` 单步 SEH 异常

修完 14 个 DLL 的 IAT 后，仿真在 `[CALL #25] CloseHandle` 和 `0x1056F8E2` 接连遇到两个极其隐蔽的暗桩：

1. **无效句柄陷阱**：`CloseHandle` 收到一个 VMP 故意伪造的非法句柄。之前我们把 `CloseHandle` 写成统一返回 `1`，结果触发了反调试逻辑。改为维护合法句柄集合 `{0x1001, 0x2001}`，非法句柄返回 `0` 并置 `LastError = 6`（`ERROR_INVALID_HANDLE`），立刻通过。
2. **Trap Flag 单步陷阱**：紧接着仿真在 `0x1056F8E2` 抛出 `UC_ERR_EXCEPTION`，而且后面连切去执行 `0x100013EE` 都在第一条指令就炸了！反汇编 `0x1056F8DF` 一看豁然开朗：
   ```asm
   0x1056F8DF: popfd    ; 把 EFLAGS 第 8 位 TF (Trap Flag) 置 1！
   0x1056F8E0: rdtsc    ; x86 规定 popfd 置 TF 后延迟 1 条指令生效
   0x1056F8E2: nop      ; 在这里准时触发 INT 1 (EXCEPTION_SINGLE_STEP)！
   ```
   在 `16_trace_scs_e2e.py` 中挂接 `UC_HOOK_INTR`：一进中断立刻清零 `TF`（`eflags & ~0x100`），读 `fs:[0]` 拿到 SEH 处理函数 `0x100CE580`，在栈上拼出标准 `EXCEPTION_RECORD`（`0x80000004`）和 `CONTEXT` 分发过去，再补上 4 参数 `RtlUnwind`，一口气连过 3 处 `INT 1` 陷阱（`0x1056F8E2`、`0x10519541`、`0x1092556D`）！

### 3.6 第六道墙：纠偏实录——真正触发 Anti-VM 弹窗的不是 `RDTSC`，而是 `GetModuleHandleA('sbiedll.dll')`！

过完 3 处 `INT 1` 后，VMP 突然弹出 `MessageBoxW: 'Sorry, this application cannot run under a Virtual Machine.'` 并返回 `0`。

**一次极具教学价值的误判与纠偏**：一开始我们凭经验猜测是 Unicorn 的 `RDTSC` 时间差太大触发了 Anti-VM，差点就止步于“已脱出节区就算完”。但逆向分析如果留下黑盒就不叫彻底拆解——我们在 `MessageBoxW` 之前打印出所有 `GetModuleHandleA` 调用记录，结果一眼抓住了真凶：

```text
[Anti-VM bypass] GetModuleHandleA('sbiedll.dll') -> 0
```

原来 VMP 3.x 在固件表扫描之后紧接着调用 `GetModuleHandleA('sbiedll.dll')` 检测 **Sandboxie 沙箱**！而我们早先写的 `ensure_dll(name)` 只要收到任意 DLL 名就会“热情地”分配一个非零假基址返回，等于亲手告诉 VMP“我正运行在 Sandboxie 里”！把 `sbiedll.dll`（以及 `vbox`/`vm`/`dbg` 等特征名）改为返回 `0` 后，Anti-VM 弹窗立刻彻底消失！

### 3.7 第七道墙：`LdrFindResource_U` 热补丁挂钩与 `E_NotifySys` 内存回调——100% 跑通 `scs(input)`！

穿透 Anti-VM 后，VMP 壳尾还会做最后一件事：**资源保护内联挂钩**。日志显示它依次调用 `CreateToolhelp32Snapshot` -> `Thread32First` -> `WriteProcessMemory`，试图往 `ntdll.dll!LdrFindResource_U` 入口写 5 字节 `E9` 跳转补丁，并把覆盖掉的原前 5 字节搬进跳板。之前我们把所有伪 DLL 桩写成 2 字节 `90 C3`，被 `E9` 覆盖后跳板直接踩坏了下一个函数的代码。

在 `22_crack_scs_algo.py` 中做三处精准修复：
1. 把所有伪 DLL 导出桩升级为标准的 7 字节 Windows 热补丁序言 `8B FF 55 8B EC 5D C3`（`mov edi, edi; push ebp; mov ebp, esp; pop ebp; ret`），并为 `LdrFindResource_U` 构造 14 字节合规桩 `8B FF 55 8B EC B8 89 00 00 C0 5D C2 10 00`，同时在 `hook_api` 里放行首字节已被改为 `0xE9` 的内联钩子。
2. 补齐 `GetProcessAffinityMask`（写回 `0x0F`）与 `SetThreadAffinityMask`。
3. 根据 `20_emulate_scs_export.py` 诊断出的易语言内存回调地址 `0x1000F360`（`E_NotifySys`），挂接 `cmd=0x7E8`（`NES_ALLOC_MEM`）、`0x7E9`（`NES_FREE_MEM`）与 `0x7EA`（`NES_REALLOC_MEM`）。

56.00 秒后，VMP 零报错落入 `.text OEP @ 0x1005BA72`，紧接着我们对导出函数 `scs(const char* input) @ 0x100013EE` 连续喂入 6 组测试输入，每个用例仅耗时 **0.02-0.03 秒**，彻底揭开了 `scs.dll` 的最后一层神秘面纱：

- 输入 `b'p6sYF3QcKXHe6pA'` -> 校验通过，返回 45 字节令牌 `b'aj7OFTk4bxTB7Q0O1DfEXwR99BLDHnYOMhPFNThj1Q8=\r'`（Base64 解码为 32 字节密钥 `6a3ece1539386f14c1ed0d0ed437c45f047df412c31e760e3213c5353863d50f`）！
- 输入 `b'test'`、`b'123456'`、`b'eaK6uZK6'`、`b'0FrW?mho^ii6B=G$eDFj'`、`b''` -> 读取 `0x1007C2EC` 发现不匹配，立刻调用 `kernel32.dll!ExitProcess(0)`（`ret=0x100119AB`）杀死调用进程！

这用铁证证明：`scs.dll` 不是动态加密算法，而是一个**被 VMP3 强保护的静态挑战-应答令牌保险库 + 反篡改自毁开关**。

""")
    parts.append(collapsible_script("VMProtect 3.x 通用离线脱壳器（含 42.7 MB 主程序 334s 真实日志）", "04_unpack_vmp.py", r"python .\scripts\04_unpack_vmp.py .\健侠全粉丝专用.exe .\unpacked\jianxiaquan_unpacked.exe", outputs))
    parts.append(collapsible_script("基于 SysWOW64 导出表的全量 IAT 修复脱壳器", "04b_unpack_vmp_full_iat.py", r"python .\scripts\04b_unpack_vmp_full_iat.py .\scs.dll .\unpacked\scs_full_oep.dll", outputs))
    parts.append(collapsible_script("scs.dll 初版 SEH/RtlUnwind 追踪脚本（触发 sbiedll.dll 排查起点）", "16_trace_scs_e2e.py", r"python .\scripts\16_trace_scs_e2e.py", outputs))
    parts.append(collapsible_script("scs_full_oep.dll 导出函数 CRT 与 E_NotifySys 诊断脚本", "20_emulate_scs_export.py", r"python .\scripts\20_emulate_scs_export.py", outputs))
    parts.append(collapsible_script("100% 穿透 VMP3 反虚拟机与热补丁、端到端实测 scs(input) 脚本", "22_crack_scs_algo.py", r"python .\scripts\22_crack_scs_algo.py", outputs))

    parts.append("""## 第 4 章 面对 37.9 MB `.vmp0` 的全量审计思维：划清虚拟化边界、逐个拆光 13 个子系统

脱完壳看到 `jianxiaquan_unpacked.exe` 里有 37.9 MB 的 `.vmp0` 和 7,042 处 VM 跳转桩时，新手常误以为“核心全被 VMP 虚拟化了，只能猜”。真正严谨的静态审计必须回答一个量化问题：**到底哪些 API 被虚拟化了，哪些还在 `.text` 里裸奔？**

### 4.1 量化测绘：185 / 205 个外部 API 完全未虚拟化，仅 20 个下沉至 `.vmp0`

易语言静态编译有一个极利于全量审计的结构红利：所有用户声明的外部 DLL 命令都按平行指针数组码在 `.rdata`（`DllNameArray @ 0x005E6874`、`FuncNameArray @ 0x005E6BA8`，共 205 个），且未虚拟化 `.text` 里的每次调用都是固定机器码：

```asm
mov eax, <idx>       ; B8 <idx:4字节>
call 0x004F940D      ; E8 <rel32> 统一调 E_CallDllCmd
```

在 `21_audit_jxq_complete.py` 中，我们对整个 `.text` 做了无死角扫描，精确命中 **388 处**明文调用点，覆盖 **185 / 205** 个外部 API；真正完全下沉到 `.vmp0` 里的外部 API **只有 20 个**，且高度聚焦于 4 个模块：

1. 鉴权令牌与解码：`[84] scs.dll!scs`、`[109] Crypt32.dll!CryptStringToBinaryA`
2. 弹窗拦截强力模式钩子：`[48] DeregisterShellHookWindow`、`[134..138] RegisterWindowMessageA / RegisterShellHookWindow / SetWindowLongA / GetWindowThreadProcessId / CallWindowProcA`、`[80..82] FindWindowExA / GetClassNameA / GetWindowTextA`
3. 界面图标列表：`[50..57] ImageList_* / SHGetFileInfo / DestroyIcon / CoInitialize / CoUninitialize`
4. 外部程序启动：`[25] WinExec`

### 4.2 逐个拆解 13 个未虚拟化核心子系统与 492 个 UI 控件

既然 185 个外部 API 都在 `.text` 里明文可见，我们就不能停留在“猜它干嘛”，而要用 `23_dissect_jxq_modules.py` 与 `24_jxq_callgraph_and_ui.py` 把每一个高危封装函数的入口、调用方、引用的 `.rdata` 字符串和 UI 控件全部钉死：

1. **进程清理（`0x004035AE` + `0x0048BED5`）**：调用 `NtQuerySystemInformation` + `WinStationGetProcessSid` + `LookupAccountSidA` 识别每个进程的账户 SID，区分 SYSTEM 与用户进程，再配合白名单（显式放行 360、火绒 `Sysdiag`、腾讯电脑管家 `QQPCTray`、金山 `kxesc`、`e.exe`、`SunloginClient`）调用 `TerminateProcess` 实现“结束所有非系统进程”。
2. **文件 MD5 校验器（`0x0049F5CA`，调用方 `0x0049F4B1`）**：看到 `CryptAcquireContextA` / `CryptCreateHash` / `CryptHashData` / `CryptGetHashParam` 时必须核实是不是勒索加密——反汇编后发现它把哈希结果转成 `'0123456789ABCDEF'` 十六进制字符串，直接对应 UI 控件 `当前文件的md5值_标签`，100% 排除文件加密嫌疑。
3. **WMI 物理网卡 MAC 指纹（`0x004C3ED2`）与 ARP 探测（`0x004C3281`）**：连接 `root\\CIMV2`，执行 `.rdata @ 0x005F3514` 的精确 SQL：`Select MACAddress From Win32_NetworkAdapter WHERE PNPDeviceID LIKE "%PCI%" AND NetConnectionStatus =2`（以及 `0x005F357B` 的备用查询），配合 `inet_addr` + `SendARP` 采集物理网卡 MAC。
4. **SMBIOS 应用层反虚拟机（`0x0049ED42`）**：两次调用 `GetSystemFirmwareTable('RSMB')`，在 `0x0049F0C8` 处引用 `"VMware"`（`0x005F0C47`）逐字节扫描固件表。
5. **64 位注册表写入（`0x0041E243`）与一键解毒重命名（`0x004EB860`）**：`RegDisableReflectionKey` + `Wow64DisableWow64FsRedirection` + `RegSetValueExA` 负责 `DisallowRun` 与启动项；`RtlInitUnicodeString` + `NtRenameKey` 配合相邻常量 `exefile`、`.ppp\\`、`"解毒完毕，是否重启电脑？"` 对应 UI 按钮 `一键超级解毒`。
6. **管道命令执行（`0x004EADB9`、`0x00447149`）与鼠标连点（`0x004C7425`）**：`CreatePipe` + `CreateProcessW` + `PeekNamedPipe` + `ReadFile` 与 `ShellExecuteW` 执行 `dism` 启用家庭版组策略、PowerShell 修复/卸载 UWP 内置应用及 `Shutdown -s -f -t 00`；`0x004C7425` 内含 24 处 `mouse_event` + `GetDoubleClickTime` 用于鼠标连点辅助。
7. **492 个易语言中文 UI 控件全量提取（`0x005FE000..0x00618000`）**：完整映射出 `一键超级解毒`、`结束所有非系统进程`、`弹窗拦截强力模式`、`弹窗拦截配置管理`、`一键优化启动项`、`程序卸载`、`卸载系统内置应用`、`当前文件的md5值`、`强制关机/重启/注销`、`上帝模式` 等界面按钮——其中 `弹窗拦截强力模式` 直接解释了全部 20 个 VMP0 API 中的 `RegisterShellHookWindow` / `FindWindowExA` 窗口钩子群。

### 4.3 无死角排查 `.data` 与 `.rsrc` 排除“夹带私货”

很多灰产工具箱表面正常，暗地里在 `.rsrc` 或 `.data` 里藏一个释放型木马。`18_deep_code_audit.py` 对 `.data` 和 `.rsrc` 做了全量 `MZ\\x90\\x00`、脚本关键字和 URL 扫描，结果全部为 0；`.rdata` 里仅有的两段明文脚本经核对分别是标准的 Windows 家庭版 `dism` 启用 `gpedit.msc` 批处理（`0x005ECB57`）和 UWP 内置应用修复/卸载 PowerShell 命令（`0x005ED88C`）。

""")
    parts.append(collapsible_script("scs.dll 密钥常量与 VMP0 入口分析", "08_analyze_scs_dll.py", r"python .\scripts\08_analyze_scs_dll.py", outputs))
    parts.append(collapsible_script("205 个外部 DLL 命令表与 SMBIOS VMware 检测定位", "17_analyze_jxq_danger.py", r"python .\scripts\17_analyze_jxq_danger.py", outputs))
    parts.append(collapsible_script("高危 API 上下文、隐蔽载荷排查与 VMP0 VM Entry 反汇编", "18_deep_code_audit.py", r"python .\scripts\18_deep_code_audit.py", outputs))
    parts.append(collapsible_script("388 处未虚拟化调用点穷举审计（185 明文 vs 20 VMP0 边界）", "21_audit_jxq_complete.py", r"python .\scripts\21_audit_jxq_complete.py", outputs))
    parts.append(collapsible_script("13 个未虚拟化核心子系统入口、调用方与常量拆解", "23_dissect_jxq_modules.py", r"python .\scripts\23_dissect_jxq_modules.py", outputs))
    parts.append(collapsible_script("WMI SQL、CryptCreateHash MD5 反汇编与 492 个 UI 控件提取", "24_jxq_callgraph_and_ui.py", r"python .\scripts\24_jxq_callgraph_and_ui.py", outputs))

    parts.append("""## 第 5 章 不看一行解密代码，3 分钟纯手工推演破解双层自研密文

在转储主程序 9,625 条 `.rdata` 字符串时，两类异常密文格外扎眼：一类是以生僻汉字 `瀪` 开头的长串（如 `0x005EF830`、`0x005F1BE4`），另一类是 `0x005F130A` 处长达 468 位的纯数字串。由于解密函数被 VMP0 保护，我们直接走**密码学统计分析**路线，完全绕开 VMP0：

### 5.1 第一层破局：从“长度 3 的倍数 + 16 字符集”锁定十六进制半字节替换

1. **观察结构规律**：所有生僻字密文的长度都是 3 的倍数，且索引 `0, 3, 6, 9...` 永远是同一个字 `瀪`。这说明 `瀪` 是字节分隔符，每 2 个生僻字代表 1 个原始字节。
2. **统计字母表大小**：把所有密文里出现在位置 `1` 和 `2` 的汉字去重，**恰好只有 16 个字**（`靐 龖 齉 齾 爩 龗 厵 麤 彠 蠿 龘 羃 瀪 麣 鼶 矲`）。2 个 16 进制字符 = 1 个字节（高 4 位 + 低 4 位），编码体制瞬间暴露！
3. **已知明文推映射表**：密文紧挨着微云相关常量，猜测 `0x005F1BE4` 是 `https://share.weiyun.com/...`。对照 ASCII 码：
   - `h=0x68, t=0x74, t=0x74, p=0x70, s=0x73, :=0x3A, /=0x2F, /=0x2F`
   - 位置 1 和 2 连续两个相同字节（`t=0x74`），位置 6 和 7 连续两个相同字节（`/=0x2F`），且 `t/p/s` 高 4 位全相同（都是 `7`）！
   - 核对密文，特征 100% 吻合，顺手就推出 `7=麤, 4=爩, 0=靐, 3=齾, 2=齉, F=矲, 6=厵, 8=彠, A=龘`……再结合 `0x005EF830` 里高频出现的 `data['rsp_body']['RspMsg_body']['note_list'][0]['html_content']` 补齐剩余字符，16 个半字节全部解开。

### 5.2 第二层破局：从“每 6 字节重复 `[189, 93]`”秒杀嵌套 XOR `0x23`

接着看 `0x005F130A` 的 468 位纯数字。468 刚好能被 3 整除（156 组），每 3 位转成整数全部落在 `0..255` 之间——显然这是把 156 个字节按 `%03d` 拼成了十进制字符串。

把这 156 个数字按 6 个一组排开，一眼就看到惊人规律：

```text
组 0: [189, 93, 187, 179, 179, 128]
组 1: [189, 93, 187, 179, 184, 159]
组 2: [189, 93, 187, 154, 184, 181]
```

**破局直觉**：为什么每 6 个字节的前 2 个字节永远是 `[189, 93]`（`0xBD, 0x5D`）？易语言中文默认 GBK 编码，1 个汉字占 2 字节，**3 个汉字正好 6 字节**——这 156 字节加密前八成还是第一层的 `瀪 + Hi + Lo`！

立刻验证这个猜想：
- `"瀪".encode("gbk")` = `[0x9E, 0x7E]`
- 高字节异或：`0xBD ^ 0x9E = 0x23`
- 低字节异或：`0x5D ^ 0x7E = 0x23`

高低字节的异或差值一模一样，都是 `0x23`！把 156 个字节全部异或 `0x23`，按 GBK 解码，再喂给第一层解码器，微云分享三元组明文 `eaK6uZK6|1250344800|1mN7xo`（`share_key | qq | share_pwd`）瞬间浮出水面。

""")
    parts.append(collapsible_script("双层自研字符串混淆自动破解脚本", "13_decode_cjk_cipher.py", r"python .\scripts\13_decode_cjk_cipher.py", outputs))

    parts.append("""## 第 6 章 综合定性思维：如何在“强对抗表象”下给出客观结论

做完无死角拆解后，最后一步也是最考验分析师功力的一步——**下定性结论**。

在这个样本上，如果只看表象，它几乎集齐了所有“像病毒”的特征：42.7 MB VMProtect 3.x 强壳、7 重壳层反调试/反虚拟机、`scs.dll` 校验失败直接 `ExitProcess(0)`、SMBIOS 查 VMware、调试器/火绒剑黑名单、双层加密 URL、`DisallowRun`、`NtRenameKey`、`SHELLHOOK`、批量 `TerminateProcess`、WMI MAC 采集和强制关机命令。

但把全部静态与端到端仿真证据拼成完整拼图后，真实面貌 100% 透明：

1. **看网络流向**：唯一外连目标是腾讯微云公开分享页 `https://share.weiyun.com/eaK6uZK6`，协议是单向拉取笔记里的 `>使用码标识|`、`>版本标识|`、`>标识是对的|` 标签做付费鉴权与远程开关，没有任何数据上传或命令回传通道。
2. **看 `scs.dll` 实测行为**：端到端离线运行证明其内部只是 `strcmp(input, "p6sYF3QcKXHe6pA") == 0 ? return_token : ExitProcess(0)`，零网络/文件/注册表能力。
3. **看载荷干净度与加密 API 真相**：3 个 PE 的 `.data`/`.rsrc` 均无隐藏 PE、无释放器、无 Shellcode；`CryptCreateHash` 经反汇编证实仅是 UI 上的本地文件 MD5 校验器。
4. **看高危 API 与 UI 映射**：全部 185 个未虚拟化外部 API 与 20 个 VMP0 专属 API（含 `DisallowRun`、`NtRenameKey`、`TerminateProcess`、`RegisterShellHookWindow`）均与 492 个 UI 控件中的用户主动维护按钮一一对应，且进程清理和启动项优化白名单显式放行了 360、火绒、电脑管家、金山等主流杀软。
5. **看强对抗的真实动机**：所有 VMP 3.x、反调试、黑名单（含 `吾爱破解[LCG]`、`小咪兔内存补丁生成器`）与 `scs.dll` 自毁校验，本质是为了**防破解、保公众号付费文章变现**，而非躲避安全运营中心溯源。

因此，最准确的专业定性不是“木马/勒索病毒”，而是**具备商业级强对抗保护与高权限系统修改能力的灰产/付费风险工具（Riskware / PUA）**——不建议在生产环境随意运行，但若作为安全事件研判，不会触发“失陷主机 C2 外联/数据泄露”的最高级应急响应。

## 附录 其余 8 个辅助勘测脚本与实测输出

以下折叠收录分析流程中用于验证节区、易语言元数据、全量字符串转储、UI 控件与白名单审计的 8 个辅助脚本完整源码与真实运行输出，确保整份教材 24/24 脚本完全自包含。

""")

    appendix_items = [
        ("脱壳镜像节区与代码完整性核验", "05_inspect_unpacked.py", r"python .\scripts\05_inspect_unpacked.py"),
        ("易语言静态编译元数据与支持库解析", "06_analyze_elang.py", r"python .\scripts\06_analyze_elang.py"),
        ("scs.dll VMP0 入口追踪初探（未初始化 CRT 时的故障定位）", "09_trace_scs_vmp.py", r"python .\scripts\09_trace_scs_vmp.py"),
        ("主程序脱壳镜像节区与 VMP0 跳转桩统计", "10_inspect_jianxiaquan.py", r"python .\scripts\10_inspect_jianxiaquan.py"),
        ("主程序 9,625 条 .rdata 字符串全量转储", "11_deep_dump_jianxiaquan.py", r"python .\scripts\11_deep_dump_jianxiaquan.py"),
        ("主程序核心功能区字符串分类提取", "12_dump_core_strings.py", r"python .\scripts\12_dump_core_strings.py"),
        ("进程白名单、注册表与系统命令机制审计", "14_audit_mechanisms.py", r"python .\scripts\14_audit_mechanisms.py"),
        ("易语言窗口控件名称与隐藏配置提取", "15_dump_ui_and_hidden.py", r"python .\scripts\15_dump_ui_and_hidden.py"),
    ]
    for label, sname, cmd_s in appendix_items:
        parts.append(collapsible_script(label, sname, cmd_s, outputs))

    full_md = "".join(parts)
    with open(OUT_MD, "w", encoding="utf-8", newline="\n") as f:
        f.write(full_md)

    lines = full_md.splitlines()
    fences = sum(1 for l in lines if l.strip().startswith("```"))
    details_open = full_md.count("<details>")
    details_close = full_md.count("</details>")
    hr = sum(1 for l in lines if l.strip() == "---")
    print(f"[+] Rebuilt complete reasoning-first textbook: {OUT_MD}")
    print(f"    Size={len(full_md.encode('utf-8')):,}B | Lines={len(lines):,} | CodeFences={fences} (even={fences%2==0}) | Details={details_open}/{details_close} | HR={hr}")


if __name__ == "__main__":
    main()
