# pafish：通用沙箱、CPU 与 RTT 逐段注释

对应上游：a0rtega/pafish，提交 `b497899ff355ea7b9ecc1f5cd34a9fd1def02aec`，GPL-3.0。以下引用的源码行号为该提交；短代码片段用于定位，不是整篇复制。注释按“输入—分支—返回值—前提/误报”展开。布尔约定以函数自身为准，不假设所有函数同向。

## 1. `gensandbox.c`：命名、路径、磁盘、时间与硬件阈值

源码：[上游原文/pafish/pafish/gensandbox.c](../上游原文/pafish/pafish/gensandbox.c)；头文件 [gensandbox.h](../上游原文/pafish/pafish/gensandbox.h)。

### 1.1 用户名、映像路径、盘根文件（[:21-85](../上游原文/pafish/pafish/gensandbox.c#L21-L85)）

- `gensandbox_username`（[:21-39](../上游原文/pafish/pafish/gensandbox.c#L21-L39)）：调用 `GetUserName`，把结果转大写，再查是否含 `SANDBOX`、`VIRUS`、`MALWARE` 等子串。命中返回 TRUE。**输入**仅为用户名；**前提**缓冲区足够大；**误报**：普通用户名含这些词；**漏报**：换用户/用 SYSTEM 服务运行。
- `gensandbox_path`（[:41-59](../上游原文/pafish/pafish/gensandbox.c#L41-L59)）：用 `GetModuleFileName` 取当前进程映像路径，转大写，查 `\SAMPLE`、`\VIRUS`、`SANDBOX` 等目录片段。命中 TRUE。**前提**路径长度不超过缓冲区；**盲区**：仅在内存中加载、改路径或从证据目录运行时无命中。
- `gensandbox_common_names`（[:61-85](../上游原文/pafish/pafish/gensandbox.c#L61-L85)）：遍历 `GetLogicalDriveStrings` 返回的盘符，排除 `DRIVE_REMOVABLE`，在各根目录试打开 `sample.exe`、`malware.exe` 一类文件名（源码按列表循环）。文件存在则 TRUE（具体打开方式与错误处理以源码为准）。**前提**可枚举盘符并访问根目录；**误报**：取证镜像保留了这些占位文件；**漏报**：样本名不在列表或放在子目录。

这三个函数观察的是“命名空间像不像分析/测试环境”，成本低，但依赖攻击者的命名习惯和普通用户难以控制的环境。

### 1.2 磁盘容量（[:87-118](../上游原文/pafish/pafish/gensandbox.c#L87-L118)）

- `gensandbox_drive_size`（[:87-107](../上游原文/pafish/pafish/gensandbox.c#L87-L107)）：`CreateFile("\\\\.\\PhysicalDrive0", ...)` 打开物理盘，`DeviceIoControl` 发 `IOCTL_DISK_GET_LENGTH_INFO`，把返回的磁盘长度（字节）除以 1073741824（GiB）后 `<=60` 判可疑，返回 TRUE。若打开失败直接 FALSE，源码注释指出需要权限；因此普通低权限进程很容易“未命中”，而不是“确认物理机”。
- `gensandbox_drive_size2`（[:109-118](../上游原文/pafish/pafish/gensandbox.c#L109-L118)）：`GetDiskFreeSpaceExA("C:\\")` 取总容量（不是剩余空间，需看所用输出参数名），同样 GiB 数和 60 比较。不需要打开物理盘，但 C: 盘大小不等于整机磁盘容量，分区/配额会改变它。

**预期推理**：现代磁盘普遍大于 60 GB，这条更可能命中精简虚拟机；小型办公盘、U 盘启动与受限卷会误报。比较使用整数除法，60 GiB 附近边界被截断。

### 1.3 睡眠、CPU、内存、运行时间、VHD（[:120-162](../上游原文/pafish/pafish/gensandbox.c#L120-L162)）

- `gensandbox_sleep_patched`（[:120-127](../上游原文/pafish/pafish/gensandbox.c#L120-L127)）：`GetTickCount` 前后夹 `Sleep(500)`；`diff > 450` 返回 FALSE，否则 TRUE。**输入**是两次 tick 的差；**前提**计时精度与睡眠语义正常；**误报**：宿主机暂停/抢占导致测得大于实际，或 API 钩子; **漏报**：沙箱只缩短较长睡眠、不改 500 ms，或差值恰落在 450–500 间被当作正常。单点测量没有基线。
- 处理器数检查（[:129-139](../上游原文/pafish/pafish/gensandbox.c#L129-L139)）：一处读 `PEB` 的 `NumberOfProcessors`（源码中的 `_PEB_wine` 结构字段），另一处用 `GetSystemInfo().dwNumberOfProcessors`；为 0/1 即命中。**前提**：PE 与 `GetSystemInfo` 的结果一致；WOW64 下需注意 32 位视图（参见 [getsysteminfo](../上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/sysinfoapi/nf-sysinfoapi-getsysteminfo.md)）。**现象**：单位 vCPU 虚拟机、CPU 亲和性受限的进程可能误报；注入/手工改 PEB 可造成两处不一致，这是可利用的旁路线索。
- 内存检查（[:141-147](../上游原文/pafish/pafish/gensandbox.c#L141-L147)）：`GlobalMemoryStatusEx` 后把 `ullTotalPhys` 从字节除 1024，与 `1048576` 比较；等价于总物理内存小于 1024 MiB，命中 TRUE。**边界**：1024 MiB 整不命中，1023 MiB 命中。
- 运行时间（[:149-152](../上游原文/pafish/pafish/gensandbox.c#L149-L152)）：`GetTickCount() < 0xAFE74` 返回 TRUE。0xAFE74 约 720 秒。这里假设“新启动的机器是分析机”，与是否虚拟化无关；正常运行几天的机器不会命中，刚重启的物理机反而命中。
- VHD 检查（[:154-162](../上游原文/pafish/pafish/gensandbox.c#L154-L162)）：`GetProcAddress(kernel32, "IsNativeVhdBoot")` 找函数并调用，若当前系统原生 VHD 启动则返回 TRUE。**前提**函数导出与调用成功；旧系统可能没有该导出；企业原生 VHD 启动会误报。

## 2. `cpu.c`：RDTSC、hypervisor 位与厂商串

源码：[上游原文/pafish/pafish/cpu.c](../上游原文/pafish/pafish/cpu.c)；头文件 [cpu.h](../上游原文/pafish/pafish/cpu.h)。

### 2.1 测量原语（[:10-31](../上游原文/pafish/pafish/cpu.c#L10-L31)）

- `rdtsc_diff` 连续两次读 TSC，返回差值。没有序列化，乱序执行可影响读取次序；差值在调度/迁移下会抖动。
- `rdtsc_diff_vmexit` 在两次 TSC 中间插入 `__cpuid(0)`（源码取 EAX=0），让虚拟化环境可能发生 VM exit，差值包含退出开销。**前提** CPUID 被拦截/陷入；若 hypervisor 直接用硬件虚拟化优化，或物理机不退出，差值不具备区分性。异常没有在此处捕获，调用需确保 CPUID 可用（x86）。

### 2.2 判定函数（[:33-108](../上游原文/pafish/pafish/cpu.c#L33-L108)）

- 十次采样、`Sleep(500)` 后再测 `avg < 750 && avg > 0` 返回 FALSE（像真机），否则 TRUE。**分支解释**：平均值处于极小区间被视为真机；过大可能是 VM exit，0 值单独排除。阈值是作者设备/VM 经验值，随 CPU 频率与虚拟化实现变化。
- 中间带 `cpuid(0)` 的版本以 `<1000 && >0` 返回 FALSE，否则 TRUE。每次 `Sleep(500)` 也给了调度器重新安排线程的机会，因此均值还混有睡眠唤醒抖动。

### 2.3 CPUID 与 hypervisor 厂商（[:56-82](../上游原文/pafish/pafish/cpu.c#L76-L82)、[:106-155](../上游原文/pafish/pafish/cpu.c#L106-L155)）

源码先取 leaf 0 的 CPU 厂商串，再取 leaf 1 ECX 的 bit31（`cpu_hv`），以及 leaf `0x40000000` 的 12 字节厂商。厂商比较前把结果放入 12 字节缓冲再与六项黑名单匹配：`KVMKVMKVM\0\0`、`Microsoft Hv`、`VMwareVMware`、`XenVMMXenVMM`、`prl hyperv  `、`VBoxVBoxVBox`。**输入前提**：CPUID 指令可用、未被用户态钩子改写；**误报**：在物理机开启 VBS/Hyper-V 时位被置位；**漏报**：厂商串被配置成未知或伪造值。整串比较区分大小写/空格，恰好 12 字节。

## 3. `rtt.c`：七项交互检查

源码：[上游原文/pafish/pafish/rtt.c](../上游原文/pafish/pafish/rtt.c)；头文件 [rtt.h](../上游原文/pafish/pafish/rtt.h)。主程序调用序列见 [main.c:138-158](../上游原文/pafish/pafish/main.c#L136-L160)。

### 3.1 共享状态与常量（[:16-26](../上游原文/pafish/pafish/rtt.c#L16-L26)）

`MAX_DURATION=3000`；文件级 `HHOOK rtt_hook`、`BOOL rtt_is_success/rtt_is_timeout/rtt_is_within_rect`、`u_int64 rtt_last`、`u_int rtt_double_click_time=500`。**来源代码**：这些变量声明时初始化，但各检查函数只是在特定分支置 TRUE，未见每项开始前统一清零；主程序在一个进程内按固定顺序调用全部项目，因此上一项的状态可能成为下一项的初始状态。**注释结论**：这是静态可读出的状态耦合风险点，具体哪些项互相污染需按消息循环逐条推演并在隔离环境验证，不能直接当作已实测缺陷。

### 3.2 鼠标存在、移动、速度（[:34-117](../上游原文/pafish/pafish/rtt.c#L34-L117)）

- **存在**（[:34-38](../上游原文/pafish/pafish/rtt.c#L34-L38)）：`GetSystemMetrics(SM_MOUSEPRESENT)` 返回 0 即 TRUE。SM_MOUSEPRESENT 表示是否装了鼠标设备，不等于当前会话有人操作；RDP/虚拟机可能未装 PS/2 鼠标但支持绝对坐标输入。
- **移动**（[:46-69](../上游原文/pafish/pafish/rtt.c#L46-L69)）：`GetCursorPos` 每 100 ms 采样，持续 3 秒；只有 `prev.x && prev.y` 为真才计算 `movement = abs(dx) + (abs(dy)<<16)`，非 0 即返回 FALSE（检测到移动），循环完返回 TRUE。**条件**：首轮 `cur` 赋值到 `prev` 的流程、坐标为零时的短路、整数位移的打包写法（低位可能进位）都影响结果；正常用户可能 3 秒不动，headless 必然命中。
- **速度**（[:77-117](../上游原文/pafish/pafish/rtt.c#L77-L117)）：每 10 ms 采样，阈值 `mx = SM_CXFULLSCREEN/5`、`my = SM_CYFULLSCREEN/5`；有位移时 `cursor_updates++`。`abs(dx)>mx && abs(dy)>my` 同时成立才返回 TRUE（过快）；有移动但未同时超限返回 FALSE；循环结束未动返回 TRUE。**注意**：这是“每 10 ms 位移在两个轴上同时超过屏幕 1/5”的特定模式，不是通用最大速度；只沿 X 轴快速移动不会命中；用户快速甩鼠标未必同时超过两个轴。

### 3.3 单击、双击与钩子安装（[:123-237](../上游原文/pafish/pafish/rtt.c#L123-L237)）

- `timer_proc`（[:123-125](../上游原文/pafish/pafish/rtt.c#L123-L125)）向线程队列投 `WM_USER+1`。`install_hook`（[:187-210](../上游原文/pafish/pafish/rtt.c#L187-L210)）在 3 秒定时器后解除阻塞；`SetWindowsHookEx(WH_MOUSE_LL, callback, NULL, 0)` 的回调收到鼠标消息，只有在 `nCode>=0` 时处理。清理次序与返回：超时返回 TRUE（未观察到动作），回调成功置位并提前退出则 FALSE。
- **单击**（[:130-138](../上游原文/pafish/pafish/rtt.c#L130-L138)）：`WM_LBUTTONUP` 即成功；不校验点击是否落在本程序窗口。**预期推理**：用户随便点一下别的窗口也会被算作交互，降低漏报/提高误报（放过沙箱）。
- **双击**（[:146-182](../上游原文/pafish/pafish/rtt.c#L146-L182)）：取 Unix 毫秒时间；`rtt_mouse_double_click` 先把 `rtt_double_click_time` 更新为 `GetDoubleClickTime()`（[:232-237](../上游原文/pafish/pafish/rtt.c#L232-L237)），避免用固定 500 ms。两次 `WM_LBUTTONDOWN` 间隔小于阈值置成功。第一次点击初始化 `rtt_last` 的路径取决于回调是否只在同一分支更新；若全局 `rtt_last` 残留上次或 0，首击间隔的判定需按代码核对。

### 3.4 对话框与合理性（[:239-373](../上游原文/pafish/pafish/rtt.c#L239-L373)）

- `timed_dialog_proc`（[:239-304](../上游原文/pafish/pafish/rtt.c#L239-L304)）：创建 `RTT window`，按钮 OK/Quit；`WM_CREATE` 前调用 `GetClientRect` 算半宽高放按钮，`SetTimer(hwnd,1,MAX_DURATION,NULL)`。`WM_COMMAND` 先用 `GetCursorPos` 与 `GetWindowRect` 判光标是否在窗口内，再销毁窗口。因此“键盘回车”或把光标移出窗口再点按钮可能不满足 `within_rect`。
- `confirm_dialog`（[:309-353](../上游原文/pafish/pafish/rtt.c#L309-L353)）：窗口坐标由 `srand(GetTickCount())` 随机选，尺寸取 `SM_CXMIN*3`（需注意 `SM_CXMIN` 是屏幕最小窗口宽度，不是字符度量），位置相对屏幕可用范围计算；消息循环里判断是否超时。`rtt_confirm_dialog` 超时返回 TRUE。`rtt_plausible_confirm_dialog` 在未超时时把 `!rtt_is_within_rect` 作为“不合理”返回，即点击时鼠标在窗口外会判可疑。
- **前提与失败现象**：模态对话框需要有可见桌面和消息泵；会话锁定、服务进程、无窗口站会超时；全屏或高 DPI 缩放会影响坐标；多显示器/负坐标下 `GetCursorPos` 与 `GetWindowRect` 同属虚拟屏幕坐标，窗口随机位置若未覆盖负坐标区域会造成误判。源码用固定 Timer 和同步消息循环，若按钮事件早于定时器则提前返回；如果全局 `rtt_is_timeout` 残留 TRUE，可能跳过合理性判定。

## 4. 与其它模块的接口

- [vmware.c](../上游原文/pafish/pafish/vmware.c) 的注册表、驱动文件、MAC、适配器名、设备句柄、WMI `Win32_Bios.SerialNumber` 检查均为独立返回布尔，主程序汇总；没有统一评分。
- [vbox.c](../上游原文/pafish/pafish/vbox.c) 通过注册表、SystemBiosVersion/Date、ACPI 表名、服务、文件、设备与窗口类检查 VirtualBox；字符串精确匹配，版本重命名会漏。
- [sandboxie.c](../上游原文/pafish/pafish/sandboxie.c) 只看 `sbiedll.dll` 是否在当前进程模块列表；DLL 改名/未注入则漏报，普通模块名碰撞会误报。
- [debuggers.c](../上游原文/pafish/pafish/debuggers.c) 的 `IsDebuggerPresent`、`OutputDebugString` 回读 LastError、PEB `BeingDebugged` 属于调试器检测，可与环境检测共享“异常路径”观测，但与沙箱/VM 判据不同。

## 校验与许可

- 源码来自 a0rtega/pafish（GPL-3.0），提交与文件校验见 [上游原文/README.md](../上游原文/README.md) 与 [上游原文/SHA256SUMS.txt](../上游原文/SHA256SUMS.txt)。
- 本篇是中文注释，不含可执行构建步骤；未在本机编译运行。
