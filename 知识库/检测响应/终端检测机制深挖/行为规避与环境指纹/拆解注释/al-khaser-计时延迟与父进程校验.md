# al-khaser：计时延迟、输入、固件与父进程校验逐段注释

对应上游：LordNoteworthy/al-khaser，提交 `a14ba9f014ecba3659e5f939109259ca8c3a04fa`，GPL-2.0。只注释与时间/输入/环境/父进程相关的函数；未编译运行。布尔返回值按各函数实际语义标注。

## 1. `TimingAttacks/timing.cpp`

源码：[上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp)。文件头 [:1-5](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L1-L5) 写明这类“在超时机制里运行的惩罚/沙箱”会被延时拖过观察窗口。函数都以 `BOOL` 返回，整体约定是 TRUE 表示 API 失败或缺组件、FALSE 表示成功等待；但函数内部的计时比较很少实现，见下文。

### 1.1 原生延迟（[:7-22](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L7-L22)）

`timing_NtDelayexecution(UINT delayInMillis)` 把毫秒乘 `10000LL` 得 100 ns 单位，取负写入 `LARGE_INTEGER.QuadPart`（相对时间），动态取 `NtDelayExecution` 地址并以 `(FALSE, &DelayInterval)` 调用。API 不可用返回 TRUE，否则调用后固定返回 FALSE。**注释**：调用链认识为 `Sleep -> SleepEx -> NtDelayExecution`；本函数不检查 NTSTATUS，也不核对实际耗时。负值约定是 Windows 相对时间；若符号写正会变成绝对时间语义，这不是本函数的写法。

### 1.2 定时器与等待函数（[:24-171](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L24-L171)）

| 函数 | 行号 | 执行流程 | 返回值是否构成判据 | 静态观察 |
| --- | --- | --- | --- | --- |
| `timing_SetTimer(UINT delayInMillis)` | [:24-56](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L24-L56) | 全局 `bProcessed`；`SetTimer(NULL,0,delay,TimerProc)`；在 `GetMessage`/`TranslateMessage`/`DispatchMessage` 循环里等消息，`TimerProc` 置 `bProcessed=TRUE`，随后 `KillTimer` | 创建失败 TRUE，否则 FALSE | `GetMessage(...) & !bProcessed` 使用按位与；`GetMessage` 出错返回 -1，位与结果仍非零，循环可能继续。`bProcessed` 是全局变量，重复调用前是否复位取决于外部调用者。`SetTimer` 到期前线程阻塞在消息队列上，需要 GUI 消息泵语义。 |
| `timing_timeSetEvent(UINT delayInMillis)` | [:59-97](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L59-L97) | `timeGetDevCaps` 取最小周期，`timeSetEvent(delay,uResolution,TimerFunction,0,TIME_ONESHOT)`；`while(!bProcessed){}`；`timeKillEvent`、`timeEndPeriod` | 创建失败 TRUE，否则 FALSE | 回调 `TimerFunction` 在独立定时器线程置全局 `bProcessed`；主线程忙等占用 CPU，变量无 `volatile`/原子标志，优化/可见性需注意。`uResolution = min(max(tc.wPeriodMin,0),tc.wPeriodMax)`，上限裁剪为 0 的逻辑需看 `<windows.h>` 的 `min/max` 类型，不能仅从字面判断。 |
| `timing_WaitForSingleObject(UINT delayInMillis)` | [:100-118](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L100-L118) | 创建手动重置未触发事件；`WaitForSingleObject(hEvent, delayInMillis)`；返回值存 `x` 未使用 | 创建失败 TRUE；否则固定 FALSE | 事件未触发，因此正常情况等满超时；不计算前后时间，也不看 `x`。句柄未关闭（无 `CloseHandle`）。 |
| `timing_WaitForMultipleObjects(UINT delayInMillis)` | [:120-148](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L120-L148) | 两个自动重置未触发事件；`WaitForMultipleObjects(2, ghEvents, FALSE, delayInMillis)`；`dwEvent` 未使用 | 任一创建失败 TRUE；否则固定 FALSE | 等任一事件但两者都不触发，因此走超时；句柄未统一关闭。没有 `bWaitAll=TRUE` 的等待全部语义。 |
| `timing_sleep_loop(UINT delayInMillis)` | [:150-171](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L150-L171) | `int delayInMillis_divided = delayInMillis / 1000;` 再 `for(i<1000) Sleep(delayInMillis_divided);` | 固定 FALSE | **单位问题**：输入是毫秒，除 1000 后是秒的整数部分但继续按毫秒睡。注释例“0.3 秒 ×1000 = 300 秒”与代码不符；300 ms 得到 1000 次 `Sleep(0)`，300000 ms 得到 1000×300 ms。 |

**共同语义**：前几项 API 是“把执行停留到一段时间后”的构件；若沙箱在超时时终止样本，控制流就永远到不了真实载荷。阅读返回值时不要把 FALSE 当作“未检测到虚拟机”——它们只报告 API 是否成功。

### 1.3 RDTSC 两种算法（[:180-239](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L180-L239)）

- `rdtsc_diff_locky()`（[:180-210](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L180-L210)）：循环 10 次，读取 `tsc1`；调用 `GetProcessHeap()`；读 `tsc2`；调用 `CloseHandle(0)`；读 `tsc3`。计算 32 位差 `(LODWORD(tsc3)-LODWORD(tsc2)) / (LODWORD(tsc2)-LODWORD(tsc1))`，比值 `>=10` 立即返回 FALSE；10 次都 `<10` 返回 TRUE。**含义**：此函数 TRUE 表示“像虚拟机”。分母可能为 0，32 位截断与一次调用（非均值）带来抖动；`GetProcessHeap` 本身是轻量用户态调用，用作两次 TSC 之间的探针。
- `rdtsc_diff_vmexit()`（[:213-239](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L213-L239)）：10 次，在两次 `__rdtsc()` 之间调用 `__cpuid(cpuInfo, 0)`，累加后求平均；`(avg < 1000 && avg > 0) ? FALSE : TRUE`。**含义**：这里 TRUE 表示“差值不落在小范围”，按作者解释视为 VM 特征；与 pafish 的返回方向相反。`avg` 应为整数变量时 `avg<1000` 截断小数，且 0 被特判。

### 1.4 其他超时原语（[:242-374](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L242-L374)）

- `timing_IcmpSendEcho`（[:242-280](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L242-L280)）：`IcmpCreateFile()`，局部 `ipaddr="224.0.0.0"`，调用 `IcmpSendEcho(..., DestinationAddress=INADDR_NONE, ..., delayInMillis)`；分配回复缓冲并用 `INADDR_NONE` 作目标。**注释**：无论请求是否超时、是否发出，释放后固定返回 FALSE；返回值与耗时未接入。要求 ICMP 能力，可能触发主机防火墙或网络访问痕迹。
- `timing_CreateWaitableTimer`（[:285-315](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L285-L315)）：`CreateWaitableTimer(NULL,FALSE,NULL)`；`LARGE_INTEGER dueTime; dueTime.QuadPart = -(delay*10000)`；`SetWaitableTimer(hTimer,&dueTime,0,NULL,NULL,FALSE)`；`WaitForSingleObject(hTimer,INFINITE)`。若 Create/Set/Wait 中的失败或等待不是 `WAIT_OBJECT_0`，`bResult=TRUE`；成功则 FALSE。**注释**：正常定时器到期后等待返回 `WAIT_OBJECT_0`；若沙箱缩短/提前触发定时器，反而更容易得到 FALSE 放过；“等待不返回对象”才报 TRUE。`SetWaitableTimer` 的周期为 0 表示不重复，`INFINITE` 等待无上界。
- `timing_CreateTimerQueueTimer`（[:317-374](../上游原文/al-khaser/al-khaser/TimingAttacks/timing.cpp#L317-L374)）：全局事件 `g_hEventCTQT`；`CreateTimerQueue`、`CreateTimerQueueTimer(&hQueueTimer, hQueue, CallbackCTQT, (PVOID)0xDEADBEEF, delay, 0, WT_EXECUTEDEFAULT)`；等待事件 `delay * 10`。回调校验 `TimerOrWaitFired == TRUE` 且参数等于 `0xDEADBEEF` 才 `SetEvent`。创建失败返回 TRUE；等待分支中 `if (WaitForSingleObject(g_hEventCTQT, delay*10) != WAIT_OBJECT_0) bResult=FALSE;`，而 `bResult` 初始也是 FALSE，因此成功与失败都 FALSE；之后 `DeleteTimerQueueEx(hQueue, NULL)` 等清理。**注释**：这是该实现最明显的判据缺失之一，不能据其返回值推断超时行为。

## 2. `AntiDebug/ParentProcess.cpp`：父进程是否 Explorer

源码：[上游原文/al-khaser/al-khaser/AntiDebug/ParentProcess.cpp](../上游原文/al-khaser/al-khaser/AntiDebug/ParentProcess.cpp)。

### 2.1 辅助函数（[:7-37](../上游原文/al-khaser/al-khaser/AntiDebug/ParentProcess.cpp#L7-L37)）

- `GetExplorerPIDbyShellWindow()`：`GetWindowThreadProcessId(GetShellWindow(), &dwProcessId)`，返回运行默认 shell 窗口的进程 PID；无外壳窗口时 PID 可能为 0。它不等于“当前进程的父进程”。
- `GetParentProcessId()`：动态取 `NtQueryInformationProcess`，以 `ProcessBasicInformation`（常量 0）查询 `GetCurrentProcess()` 的 `ALK_PROCESS_BASIC_INFORMATION`，只清零该局部结构；`Status != 0` 返回 0，否则返回 `pbi.ParentProcessId`。**前提**：自定义结构与系统 `PROCESS_BASIC_INFORMATION` 布局一致（含退出状态、PEB 地址、亲和掩码、父 PID 等）；类号写数字 0 而非符号。父进程已退出时字段是启动时记录者，可能被后续 PID 复用。

### 2.2 主检查（[:39-85](../上游原文/al-khaser/al-khaser/AntiDebug/ParentProcess.cpp#L39-L85)）

流程：`parentPid = GetParentProcessId()`，若 `>0`：

1. `OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, parentPid)`。**来源缺陷**：失败返回 NULL，但下一行判断 `hParent != INVALID_HANDLE_VALUE`（即 -1），NULL 会被当作成功继续用。
2. `GetModuleFileNameExW(hParent, NULL, parentProcessPath, MAX_PATH)` 与 `GetWindowsDirectory(winDir, MAX_PATH)` 都成功时，先 `CloseHandle(hParent)`，构造 `<Windows>\explorer.exe` 与父路径，用 `experimental::filesystem::equivalent` 比较：等价返回 FALSE（非可疑），不等价 TRUE（可疑）。`equivalent` 依赖文件系统对象存在且可访问。
3. 若路径获取失败，关闭句柄后回退：`GetExplorerPIDbyShellWindow()`，若得到 PID 且 `parentPid != explorerPid` 返回 TRUE；否则返回 FALSE。

**误报/漏报（源码注释与预期推理）**：

- 注释明确 alternative shell 会误报（例如用其他程序代替 explorer 作为 shell）；Explorer 进程隔离（每个窗口一个进程）会让 shell 窗口 PID 不等于父 PID。
- **预期推理**：`OpenProcess` 判空错误使无效句柄进入 `GetModuleFileNameExW`，一般失败后走回退；若父进程是提权进程、受保护进程或已退出，查询被拒也可能误判。父进程名可以伪造，所以该检查只说明“在这台机器上父进程看起来像 Explorer”，不证明行为合法。

## 3. `AntiVM/Generic.cpp` 相关函数

源码：[上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp)。以下按行段说明，未逐行转录名单。

### 3.1 黑名单、处理器特征与 WMI（[:8-276](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L8-L276)、[:363-527](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L363-L527)）

- `:8-276` 包含 loaded DLL、已知文件名、用户名、主机名与其他已知沙箱环境检查。**前提**：常量名单与实际部署一致；名称匹配容易改名绕过，也可能命中正常测试软件。
- `:363` 起为 Hybrid Analysis 的 MAC/环境相关函数；`:372-463` 涉及处理器计数、IDT/LDT/GDT/STR 等描述符表特征；`:464-527` 走 WMI 查核数、磁盘、驱动与设备。**注释**：描述符表基址/限制在虚拟机中可能不同，但受 CPU 虚拟化特性、内核与安全启动影响；WMI 查询依赖 WMI 服务与权限，会产生服务活动。

### 3.2 鼠标与最近输入（[:859-912](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L859-L912)）

- `mouse_movement`：记录 `GetCursorPos` 的 A 点，`Sleep(5000)`，再取 B 点；两点相同返回 TRUE。**误报**：空闲桌面、无头会话；**漏报**：光标抖动或锁屏/屏保移动，甚至测试程序自己的窗口动画改变坐标（只要坐标值变）。
- `lack_user_input`：`LASTINPUTINFO.cbSize` 后循环最多 128 次、每次 `Sleep(0xb)`。先 `GetLastInputInfo`，失败返回 TRUE；`current=GetTickCount()`；`current < dwTime` 返回 TRUE；`current - dwTime < 100` 时计数，达到 10 次返回 FALSE（说明最近有输入，不判可疑）；循环结束没凑够 10 次返回 TRUE。**注释**：每次采样间隔约 11 ms，10 次“输入发生在 100 ms 内”在约 110 ms 内可以完成，若开始时刚有输入，很快退出；若整段无输入则一直累不满，最终命中。`current < dwTime` 对 tick 回绕/伪造敏感，但短循环下通常不触发。

### 3.3 资源、加速睡眠与 CPUID（[:919-1047](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L919-L1047)）

- `memory_space`：`GlobalMemoryStatusEx`，总物理内存低于 1 GB 返回 TRUE；`disk_size_getdiskfreespace`：`GetDiskFreeSpaceEx(NULL)`，总容量低于 `80ULL*1024^3` 返回 TRUE。阈值与 pafish 的 60 GB 不同，且此处是 80 GiB；`GetDiskFreeSpaceEx(NULL)` 的当前盘选择取决于进程当前目录。
- `accelerated_sleep`：`GetTickCount` 前后夹 `Sleep(60000)`，`dwDiff > 59000` 返回 FALSE，否则 TRUE。**注释**：正常 60 秒睡眠会计时略大于 60000；<=59000 表示少了至少 1 秒。系统挂起不一定让 `GetTickCount` 停走，取决于电源状态与版本；被拦截提前返回才命中。
- `cpuid_is_hypervisor`：`__cpuid(CPUInfo,1)`，`(CPUInfo[2] >> 31) & 1` 为真返回 TRUE（表示 CPUID 报告存在 hypervisor），否则 FALSE。`cpuid_hypervisor_vendor`：leaf `0x40000000` 取 12 字节，转宽字符后与六项黑名单比较（KVMKVMKVM、Microsoft Hv、VMwareVMware、XenVMMXenVMM、prl hyperv、VBoxVBoxVBox）；命中返回 TRUE。**前提与误报**：与 pafish 相同，VBS/虚拟桌面可置 HV 位；黑名单不含自定义/新版本厂商串。

### 3.4 固件、在线主机检查（[:1965-2256](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L1965-L2256)）

- SMBIOS 表数量（[:1965-2030](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L1965-L2030)）：`GetSystemFirmwareTable('RSMB', ...)` 后从 `RawSMBIOSData` 的 `tableData` 开始，按 structure type 遍历到 127；每张表先取 header 长度，再用双零字节结束串。表数 `<=40` 返回 TRUE（可疑）。**注释**：这里计数阈值是“结构表少于等于 40 张”，不是 SMBIOS 总字节数；固件不同会在合法实体机上产生差异，双零结尾解析若出错会影响计数。
- ACPI（[:2052-2148](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L2052-L2148)）：用枚举/表读取接口取 ACPI，检查 `tableCount==0` 或 `tableSize<4`、WAET、电池与若干必需设备（PNP0000/PNP0C0C/PNP0C0E/PNP0C14/PNP0D80），并查 WSMT 表；返回 `result || !foundWSMT`。**注释**：服务器/无电池设备天生没有电池，精简固件可能没有 WAET；这些命名判据是虚拟机启发式，不是一致性校验。
- `hosting_check`（[:2155-2224](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L2155-L2224)）：连接 `ip-api.com:80` 请求 `GET /json/?fields=hosting`，响应含 `"hosting":true` 返回 TRUE。**注释**：存在真实外联，等待响应有阻塞；离线、代理、DNS 失败时可能得到异常结果；它是一个远端数据库判断，不是本机 API。归档不执行此项。
- `looking_glass_vdd_processes`（[:2237-2256](../上游原文/al-khaser/al-khaser/AntiVM/Generic.cpp#L2237-L2256)）：查找 `looking-glass-host.exe`、`VDDSysTray.exe` 等进程名。**注释**：这两个是显卡直通/虚拟显示相关工具，测试主机可正常安装，属于名称碰撞型误报。

## 4. 小结与许可

al-khaser 的覆盖面比 pafish 宽，但多处函数把“等待 API 成功”与“判定环境异常”混在同一返回值里，且 `timing_sleep_loop`、`IcmpSendEcho`、`timing_CreateTimerQueueTimer` 存在单位或判据缺陷。这些都是静态源码事实；任何修正或复现都必须另建实验版本，不能修改上游原文。

来源 LordNoteworthy/al-khaser，GPL-2.0，提交 `a14ba9f014ecba3659e5f939109259ca8c3a04fa`，取得日期 2026-12-20。文件与校验见 [上游原文/README.md](../上游原文/README.md)、[上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
