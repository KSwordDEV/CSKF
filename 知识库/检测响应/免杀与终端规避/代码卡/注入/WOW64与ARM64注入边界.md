# WOW64 与 ARM64/ARM64EC 注入边界（架构差异矩阵）

> 证据状态：**文档核对**。本页是架构边界矩阵与方法说明，不提供新的可运行注入代码，未在 ARM64 或 ARM64EC 主机上编译、运行或采集事件。WOW64 部分的既有实测口径见 [WOW64跨架构注入.md](../../../../网络流量/控制通道与远程任务/代码卡/WOW64跨架构注入.md)（该卡自身证据状态为 `文档核对`）；ARM64/ARM64EC 的具体常量、系统目录映射与仿真行为标「以目标版本文档核对」，不得直接照搬 x64 结论。

## 1. 用途、安全边界与分工

同一套 x64 注入代码不能跨架构照搬：寻址范围、指针宽度、寄存器与调用约定、系统调用入口、上下文结构、模块与系统目录视图都会随目标架构改变。本页把这些差异整理为矩阵，用于写卡前的架构判定与检测建模，不新增注入实现。

- **与 [WOW64跨架构注入.md](../../../../网络流量/控制通道与远程任务/代码卡/WOW64跨架构注入.md)（R-C2X-163）的分工**：该卡给出 x64 注入器 → WOW64 自建 32 位目标进程的完整实现（32 位 PEB、`WOW64_CONTEXT`、4 GB 校验、文件/注册表重定向与失败分支）；本页只做跨架构边界对照，并补齐 ARM64/ARM64EC 与检测侧口径，不重复其代码。
- **与 [系统版本偏移与结构核对方法.md](系统版本偏移与结构核对方法.md) 的分工**：偏移核对解决「同架构不同构建号」的问题；本页解决「不同机器类型/执行环境」的问题，两者需同时满足才能进入写入路径。
- **安全边界**：仅隔离授权靶场与自备程序（自建 x86/x64/ARM64 测试程序），不针对系统进程、PPL/受保护进程、第三方软件与生产主机；不提供绕过操作系统仿真、代码完整性或 EDR 的步骤。

## 2. 架构差异矩阵

| 维度 | 原生 x64（AMD64） | WOW64（x86 运行于 x64） | ARM64（原生） | ARM64EC |
| --- | --- | --- | --- | --- |
| 进程机器类型判据 | `IsWow64Process2` 返回 `processMachine = IMAGE_FILE_MACHINE_UNKNOWN(0)`、`nativeMachine = IMAGE_FILE_MACHINE_AMD64(0x8664)` | `processMachine = IMAGE_FILE_MACHINE_I386(0x014C)`、`nativeMachine = IMAGE_FILE_MACHINE_AMD64`；`NtQueryInformationProcess(ProcessWow64Information=26)` 返回 32 位 PEB 地址 | `nativeMachine = IMAGE_FILE_MACHINE_ARM64(0xAA64)`；不能仅按「非 WOW64」就当作 AMD64 处理 | 同一进程可混用 ARM64 原生代码与按 x64 ABI 可见的入口；PE 机器类型与兼容元数据按目标版本 SDK/文档核对（**待核实**），不得凭「看起来像 x64」直接套用 AMD64 布局 |
| 用户态寻址 | 64 位规范地址；`kUserVaLimit = 0x0000800000000000` 常用于 x64 校验（5 级分页系统范围更大，按目标版本核对） | `< 0x100000000`（默认 2 GB，大地址感知 3 GB）；32 位 `Eip` 无法寻址 4 GB 以上 | 64 位虚拟地址；页大小、地址位宽与顶层页表依 Windows 版本/CPU 核对 | 64 位虚拟地址；具体上限按目标版本核对 |
| 指针与结构宽度 | 8 字节指针；`PROCESS_BASIC_INFORMATION` 48 字节，`PEB+0x10` 为 `ImageBaseAddress`（版本相关，须以符号核对） | 4 字节指针；`PEB32+0x08` 为 4 字节 `ImageBaseAddress`，`PEB32+0x0C` 为 `Ldr` | 8 字节指针；PEB/TEB 布局与 x64 不同，须以同构建 PDB 核对 | 依赖 ABI 边界，混用 x64 与 ARM64 视图时须以目标版本符号核对 |
| 寄存器与调用约定 | Microsoft x64 ABI：`RCX/RDX/R8/R9`、`XMM0–XMM3`、32 字节影子空间、栈 16 字节对齐 | x86 `stdcall`/`cdecl`：栈传参、`EAX` 返回；`ret 4` 等约定需与桩一致 | AAPCS64：`X0–X7` 传参、`X8` 间接结果、`X29/X30` 帧指针与链接寄存器、SP 16 字节对齐 | 按 x64 ABI 声明的入口与内部 ARM64 实现之间的转换有专门规则，写码前以目标工具链核对 |
| 系统调用入口 | `syscall`（`0F 05`）经 `ntdll` 桩 | 32 位 `SysWOW64\ntdll.dll` → `wow64cpu.dll` 转换 → 内核；`int 2Eh` 等旧路径依版本 | `svc #0`（ARM64）经对应 `ntdll` 桩；指令集与 x64 不兼容 | 存在 x64 仿真与 ARM64EC 转换路径，禁止假设裸 x64 `syscall` 桩在原生 ARM64 上等价执行 |
| 上下文与线程 API | `CONTEXT`、`Get/SetThreadContext` | `WOW64_CONTEXT`、`Wow64Get/SetThreadContext`；`ContextFlags = WOW64_CONTEXT_CONTROL(0x00010001)` 覆盖 `Eip/Esp`，整数寄存器需 `WOW64_CONTEXT_INTEGER`；挂起/恢复严格配对 | ARM64 `CONTEXT` 结构，字段与标志不同于 x64；按目标 SDK 头文件核对 | 具体上下文视图依调用路径（x64 兼容入口或 ARM64 原生）核对 |
| 文件系统与注册表视图 | `System32`、`HKLM\Software` | `System32 → SysWOW64`、`HKLM\Software → WOW6432Node`；`Sysnative` 仅 WOW64 进程可见；`Wow64DisableWow64FsRedirection` 只对调用线程自身生效 | 不同模拟架构各有系统目录/注册表视图；具体路径映射以目标版本文档核对，不照搬 `SysWOW64` 规则 | 视图随进程执行环境与目标版本变化，标「待核实」 |
| 注入方向可行性 | x64 → x64：常规路径；x64 → WOW64：内核原生支持 32 位线程创建（见既有卡） | WOW64 → 原生 x64：**不可行**，需 64 位 helper/代理或 `Sysnative` 启动 64 位系统工具 | 原生 ARM64 进程不直接执行 x64 机器码；Windows 11 的 x64 仿真是操作系统能力，不能当作「任意 x64 代码可直接注入 ARM64 进程」的前提 | 混用边界依目标 Windows 版本、二进制标记与进程策略，先只读核对再判定；无符号/无来源结论一律拒绝执行 |
| 内联钩子与指令长度 | 变长指令，常见 5 字节相对跳转 `E9` | 变长指令；x86 相对跳转与 x64 不同 | 定长 4 字节指令；分支与长跳转需按 ARM64 编码核对，不能套用 x64 5 字节补丁 | 按入口 ABI 分支核对，不跨 ABI 复用补丁字节 |
| 硬件断点与 VEH | `DR0–DR7` 每线程独立；`EXCEPTION_SINGLE_STEP`/`EXCEPTION_ACCESS_VIOLATION` | WOW64 上下文读写调试寄存器需经 `Wow64*` 接口，字段宽度不同 | 调试寄存器与异常处理语义依 ARM64 实现与 Windows 版本核对 | 同上；不跨 ABI 假设 |

## 3. 判定流程与只读核对要点

1. **先判架构再选路径**：用 `IsWow64Process2` 同时取 `processMachine` 与 `nativeMachine`，不要用 `IsWow64Process` 的单个布尔值替代；结合 `NtQueryInformationProcess(ProcessBasicInformation)` 确认目标非保护进程，再按上表选择上下文、PEB 与模块视图。
2. **核对位数一致性**：注入端与目标端的机器类型组合必须落在明确支持的格子内；任何「待核实」格子先只读核对，不进入写入分支。
3. **核对 PEB 与模块路径**：x86 目标读 `peb32+0x08` 的 4 字节 `ImageBaseAddress`，不要把 x64 的 `+0x10` 套用过去；枚举模块时按目标视角核对 `SysWOW64`/`SysArm32` 等路径，避免把宿主视图当作目标视图。
4. **核对偏移来源**：同构建号不同架构的私有结构偏移不能复用；按 [系统版本偏移与结构核对方法.md](系统版本偏移与结构核对方法.md) 逐架构记录 PDB 与 UBR。
5. **拒绝跨界猜测**：32 位注入器对原生 64 位目标不可行，走 64 位 helper；原生 ARM64 与 ARM64EC 路径在缺少目标版本符号与官方文档时，只做只读判定与检测建模，不提供注入实现。

## 4. 检测观测对照

| 观测点 | WOW64 特征 | ARM64/ARM64EC 特征 | 误报与盲区 |
| --- | --- | --- | --- |
| Sysmon 7 `ImageLoad` | 目标加载 `SysWOW64\ntdll.dll`、`SysWOW64\kernel32.dll` 等 32 位模块；`ImageLoaded` 路径与宿主视图不同 | 目标加载 ARM64 原生模块或按目标版本出现的仿真/兼容模块路径 | 合法 32 位应用与兼容层本身会产生相同加载；签名异步可能为 `Unavailable` |
| Sysmon 8/10 | x64 → WOW64 的 `CreateRemoteThread` 可产生 8；`OpenProcess(0x143A)` / `0x1410` 可产生 10，`CallTrace` 可能含 WOW64 转换帧 | 跨进程路径的事件号仍为 8/10，但 `CallTrace` 与 `StartAddress` 的架构解释不同 | `NtCreateThreadEx`/APC/线程池路径不一定产生 8；同进程自改不产生 8/10 |
| Sysmon 25 / 私有可执行页 | 低 4 GB 的 `MEM_PRIVATE` RX 页、无对应 7；32 位线程栈与 64 位栈视图不同 | 私有 RX/RWX 页与栈解释按目标架构建模 | JIT、.NET、浏览器与防护产品自身缓冲也会产生私有可执行页 |
| ETW-TI `Microsoft-Windows-Threat-Intelligence` | `ALLOCVM`/`WRITEVM`/`PROTECTVM`/`SETTHREADCONTEXT`/`QUEUEUSERAPC` 等事件（Task/Keyword 见 [EtwTiViewer 拆解注释](../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md) 第 3 节，标「上游代码所述」） | 同类内核事件存在，但调用栈解符号与返回地址解释需 ARM64 工具链 | 需 PPL Anti-Malware 消费方；无 TI 时记为覆盖缺口，不判「无行为」 |
| 进程与模块清单 | `tasklist /m`、模块快照需同时关注 `TH32CS_SNAPMODULE32` | 按目标架构选择枚举接口，避免仅用 64 位视图漏判 | 仅反映当前时刻，短命线程与已释放页可能错过 |

ATT&CK 回填沿用 [检测映射-主机与内存.md](../检测映射-主机与内存.md) 的 `T1055` 家族与 `T1620` 口径；跨架构本身不是独立 technique ID，编号版本与新增子技术写卡时核对 MITRE 归档。

## 5. 清理、回滚与失败分支

- 只读判定阶段不改动目标；任何写入阶段均需先建隔离虚拟机快照，结束时结束自建靶进程、释放远程页、核对无残留线程与文件。
- 把 64 位代码写入 WOW64 目标或把高于 4 GB 的地址装入 32 位 `Eip`，会出现地址截断与指令边界错位，常见 `STATUS_ACCESS_VIOLATION`（`0xC0000005`）、`STATUS_ILLEGAL_INSTRUCTION`（`0xC000001D`）及 WER 记录；按既有卡的失败分支处理，不重试、不降级。
- 架构不符、符号/布局未核对、目标为受保护进程时一律在分配内存前退出（常见退出码 3 `E_VERIFY`/`E_VERSION` 或 4 `E_PERM`），并保留只读判定日志与快照用于复盘。

## 6. 来源与许可

- 项目自行补写，MIT 许可；未复制上游代码，未给出 ARM64/ARM64EC 注入实现。
- 库内依据：[WOW64跨架构注入.md](../../../../网络流量/控制通道与远程任务/代码卡/WOW64跨架构注入.md)（R-C2X-163，调用链与失败分支）、[系统版本偏移与结构核对方法.md](系统版本偏移与结构核对方法.md)、[检测映射-主机与内存.md](../检测映射-主机与内存.md)、[EtwTiViewer 拆解注释](../../../终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)、[睡眠混淆与内存加密检测映射](../../../终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)（第 5 节 32 位盲区）。
- 外部参考：Microsoft Windows SDK 10.0.22621（`winnt.h` 中 `IMAGE_FILE_MACHINE_*`、`WOW64_CONTEXT` 等定义）、Microsoft WOW64 实现细节与 ARM64/ARM64EC 文档；ARM64 与 ARM64EC 的具体常量、目录映射与仿真边界以目标版本官方文档核对，标「待核实」。
- 取得时间：2026-12-24（静态整理）；适用条件：仅隔离授权靶场与自备程序，不针对第三方或生产主机。
