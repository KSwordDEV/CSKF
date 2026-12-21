# Gargoyle x64 源码逐段注释：两个 PIC、`reentry_x64` 与定时器 APC 重入

本文对照库内原文 `上游原文/Gargoyle/GargoyleX64/`（上游 `jlospinoso/gargoyle` 提交 `a773c2ff20758b7fa480a3708e154a3999c40e13`，AGPL-3.0），拆 `main_x64.cpp`（258 行）、`setup_x64.nasm`（61 行）、`reentry_x64.nasm`（84 行）与同目录 `README.md`。代码块为原文，行号为各自文件行号。机制背景见 [机制与源码拆解.md](../机制与源码拆解.md) 第 6 节；Win32 版见 [Gargoyle-Win32定时器APC与栈切换逐段注释.md](Gargoyle-Win32定时器APC与栈切换逐段注释.md)。

与 Win32 版的差别：32 位版用 `pop esp` gadget 把 `esp` 拨到 `StackTrampoline` 完成“切栈→`VirtualProtectEx`→回到 `setup.pic`”；x64 版**不用 gadget、不做栈切换**，改成两个 PIC：`setup_x64.pic` 只负责建定时器、显示示例载荷、进入等待；`reentry_x64.pic` 单独存在并保持可执行，它有两个 16 字节对齐的入口——等待入口 `wait_entry` 与 APC 回调入口 `callback_entry`。`setup_x64.pic` 在等待期间被改成 `PAGE_READONLY`；APC 落在 `reentry_x64.pic` 的 `callback_entry` 里，把它改回 `PAGE_EXECUTE_READ`，`SleepEx` 返回后 `setup_x64.pic` 继续跑下一轮。这是“把可执行页和回调页分开”的形态，与 Ekko 的“ROP 链在定时器线程里跑”不同。

## 1. `main_x64.cpp` 第 16–19 行与第 25–40 行：配置块的指针宽度布局

原文：`上游原文/Gargoyle/GargoyleX64/main_x64.cpp:16-19`、`:25-40`。

```cpp
  using PicEntry = void (*)(void*);
  using IsWow64Process2Fn = BOOL(WINAPI*)(HANDLE, USHORT*, USHORT*);
  constexpr DWORD invocation_interval_ms = 15 * 1000;
  constexpr size_t reentry_callback_offset = 16;
```

```cpp
  struct X64Configuration {
    uint64_t initialized;
    void* setup_address;
    uint64_t setup_length;
    void* reentry_wait;
    void* reentry_callback;
    void* VirtualProtectEx;
    void* SleepEx;
    void* CreateWaitableTimerW;
    void* SetWaitableTimer;
    void* MessageBoxA;
    void* timer_handle;
    int64_t due_time;
    uint32_t interval;
    uint32_t old_protection;
  };
```

注释：

- `PicEntry = void(*)(void*)`：第 240 行 `reinterpret_cast<PicEntry>(setup_memory)(&config)` 调用 `setup_x64.pic` 入口；`main_x64.cpp` 以默认 `__cdecl` 语义只传指针，汇编侧按 Win64 ABI 从 `rcx` 取参（`setup_x64.nasm:25`）。
- `reentry_callback_offset = 16`：`reentry_x64.pic` 里的 `callback_entry` 恰好位于文件偏移 16 字节，等于第 209–210 行 `reentry_memory + 16` 算出的回调地址。源码里这个 16 与 `reentry_x64.nasm:23` / `:27` 的 `times 16 - ($ - wait_entry) db 0x90` 是同一个数：两个入口各占一个 16 字节槽，第一槽 `wait_entry`（`jmp wait_body` 5 字节 + 11 个 `nop`），第二槽 `callback_entry`（`jmp callback_body` 5 字节 + 11 个 `nop`）。**改 `.nasm` 时忘了改这个常量，APC 就会落在 `jmp` 指令中间**——这是该设计里最脆的一处。
- 字段按 8 字节排：`initialized@0x00`、`setup_address@0x08`、`setup_length@0x10`、`reentry_wait@0x18`、`reentry_callback@0x20`、`VirtualProtectEx@0x28`、`SleepEx@0x30`、`CreateWaitableTimerW@0x38`、`SetWaitableTimer@0x40`、`MessageBoxA@0x48`、`timer_handle@0x50`、`due_time@0x58`、`interval@0x60`、`old_protection@0x64`，总大小 0x68（104 字节）。第 42–56 行的 14 条 `static_assert(offsetof(...) == 0x..)` 把每个偏移钉死，与 `setup_x64.nasm:5-18`、`reentry_x64.nasm:5-18` 的 `STRUC X64Configuration` 顺序一致——比 Win32 版靠“顺序对得上”多了编译期保护。
- `interval` 与 `old_protection` 都是 `uint32_t`，挤在最后一个 8 字节槽（0x60 与 0x64）；`VirtualProtectEx` 的 `lpflOldProtect` 写 4 字节到 `&old_protection`（`reentry_x64.nasm:41-42` 的 `lea rax, [rbx + X64Configuration.old_protection]`），不越过结构体尾。

## 2. `main_x64.cpp` 第 179–196 行：`allocate_pic`

原文：`上游原文/Gargoyle/GargoyleX64/main_x64.cpp:179-196`。

```cpp
  void* allocate_pic(const string& filename, size_t& pic_size) {
    const auto bytes = read_binary(filename);
    pic_size = bytes.size();

    const auto memory = VirtualAlloc(nullptr, pic_size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    ...
    memcpy(memory, bytes.data(), bytes.size());

    DWORD old_protection;
    const auto protected_memory = VirtualProtect(memory, pic_size, PAGE_EXECUTE_READ, &old_protection);
    ...
    return memory;
  }
```

注释：

- 先 `PAGE_READWRITE` 分配（写字节需要写权限），再 `VirtualProtect` 成 `PAGE_EXECUTE_READ`；两块 PIC（`setup_x64.pic`、`reentry_x64.pic`）都是 `MEM_PRIVATE` 的可执行页（无模块映射），在内存扫描里就是“非映像、非堆的私有 RX 页”。
- 这里没有 `PAGE_EXECUTE_READWRITE` 窗口——只有“写字节时 RW、之后 RX”的短暂过渡；后面的 `PAGE_READONLY` 也不出现在这里，而是由 `reentry_x64.nasm:41` 在每次等待前写。
- 两次 `VirtualAlloc` 互相独立、页区间不相邻也不保证；`reentry_x64.pic` 必须一直可执行（它是 APC 的落点），`setup_x64.pic` 才被降为 `PAGE_READONLY`——两个 PIC 用两个独立分配，正是为了“一个停、一个跑”。

## 3. `main_x64.cpp` 第 199–243 行：`launch` 填配置

原文：`上游原文/Gargoyle/GargoyleX64/main_x64.cpp:199-243`（节选关键行）。

```cpp
void launch(const string& setup_pic_path) {
  ...
  const auto setup_memory = allocate_pic(setup_pic_path, setup_size);
  ...
  const auto reentry_pic_path = "reentry_x64.pic";
  ...
  const auto reentry_memory = allocate_pic(reentry_pic_path, reentry_size);
  const auto reentry_callback =
    static_cast<void*>(static_cast<uint8_t*>(reentry_memory) + reentry_callback_offset);
  ...
  auto config = X64Configuration{};
  config.setup_address = setup_memory;
  config.setup_length = setup_size;
  config.reentry_wait = reentry_memory;
  config.reentry_callback = reentry_callback;
  config.VirtualProtectEx = resolve_export(L"kernel32.dll", "VirtualProtectEx");
  config.SleepEx = resolve_export(L"kernel32.dll", "SleepEx");
  config.CreateWaitableTimerW = resolve_export(L"kernel32.dll", "CreateWaitableTimerW");
  config.SetWaitableTimer = resolve_export(L"kernel32.dll", "SetWaitableTimer");
  config.MessageBoxA = resolve_export(L"user32.dll", "MessageBoxA");
  config.due_time = -static_cast<int64_t>(invocation_interval_ms) * 10000;
  config.interval = invocation_interval_ms;
  ...
  reinterpret_cast<PicEntry>(setup_memory)(&config);
  ...
}
```

注释：

- `config.reentry_wait = reentry_memory` 指向 `reentry_x64.pic` **开头**，即 `wait_entry`；`config.reentry_callback = reentry_memory + 16` 指向第二槽 `callback_entry`。`config` 本身是 `main_x64.cpp` 栈上的局部变量（第 213 行），生命周期到 `launch` 返回为止——**`setup_x64.pic` 永不返回**（`setup_x64.nasm:58` 是 `jmp payload`，`payload` 末尾 `call reentry_wait`），所以栈上 `config` 一直有效；这是“假设调用永不返回”的隐含契约，若 `setup_x64.pic` 真返回了，第 242 行打印“returned unexpectedly”后 `launch` 返回、`config` 失效，之后 APC 仍挂在定时器上读已失效内存。
- 五个 API 都是 `resolve_export(kernel32/user32)`：`GetModuleHandleW` 命中已加载模块，`GetProcAddress` 取地址。**API 地址在 `kernel32.dll` / `user32.dll`（映像内）**，APC 回调在私有 RX 页——调用方与被调方分属两个区域，栈回溯时“私有页调用 kernel32 导出”直接可读。
- `config.due_time = -15000 * 10000`（负值 = 相对时间 15 秒，单位 100ns；`-150000000`）；`config.interval = 15000`（15 秒周期）。与 Win32 版“`dueTime` 用 8 字节零、`interval` 周期 15 秒”不同：这里首轮也要等 15 秒才触发。这一项观测价值高：`NtCreateWaitableTimer`/`SetWaitableTimer` 的 `dueTime` 为负且 `lPeriod` 为 15000 ms。
- 第 240 行调用 `setup_x64.pic` 入口后，第 242 行才打印“returned unexpectedly”——正常路径走不到这一行（`setup_x64.nasm` 在第 58 行 `jmp payload` 死循环，只有 `SleepEx` 返回经 `wait_entry` 的 `ret` 回到 `setup_x64` 内部）。
- 第 248–251 行 `--architecture-report` 走 `print_architecture_report()`（第 104–135 行），只输出架构信息，不加载 PIC。

## 4. `setup_x64.nasm` 第 21–29 行：入口与 `initialized` 判定

原文：`上游原文/Gargoyle/GargoyleX64/setup_x64.nasm:21-29`。

```nasm
; Call me like void (*entry)(void* configuration).
; RCX holds the configuration pointer on Win64.

	push rbx
	mov rbx, rcx
	sub rsp, 64 ; 32-byte shadow space, two stack arguments, 16-byte alignment.

	cmp qword [rbx + X64Configuration.initialized], 0
	jne payload
```

注释：

- `push rbx`（callee-saved）保存后在函数体里 `rbx = rcx` 兼作配置基址；`sub rsp, 64` 给 32 字节 shadow space（Win64 调用约定：调用 `call [rbx+...]` 前 `rsp` 必须为 16 的倍数、且 `[rsp..rsp+31]` 是被调方可用写的 shadow space；这里 `push rbx` 使 `rsp ≡ 8 (mod 16)`，再 `sub 64` 后 `rsp ≡ 8`——严格说 Win64 要求在 `call` 前 `rsp % 16 == 0`；这个函数的入口 `rsp ≡ 8`（被 `call` 压了返回地址），`push rbx` 后 `rsp ≡ 0`，`sub 64` 后仍 `≡ 0`，正确）。`[rsp+32]`、`[rsp+40]` 用作第 5、6 个参数的位置（见第 5 节）。**注意：没有 `ret`/尾部清理，`setup_x64.pic` 是不返回的循环**。
- `cmp qword [rbx+initialized], 0 / jne payload`：首次调用（`config{}` 零初始化）走建定时器；从 `wait_entry` 返回后再次进入时 `initialized==1`，直接到 `payload`（第 49 行）——**跳过 `SetWaitableTimer` 与 `CreateWaitableTimerW`**，定时器只建一次。x86 版是 `reset_trampoline` 里重写 trampoline 首槽，x64 版没有 trampoline，重入靠文档化的 `reentry_wait` 调用，所以重入路径只有 `payload`。

## 5. `setup_x64.nasm` 第 31–47 行：定时器与 APC 注册

原文：`上游原文/Gargoyle/GargoyleX64/setup_x64.nasm:31-47`。

```nasm
	; CreateWaitableTimerW(NULL, FALSE, NULL)
	xor ecx, ecx
	xor edx, edx
	xor r8d, r8d
	call [rbx + X64Configuration.CreateWaitableTimerW]
	mov [rbx + X64Configuration.timer_handle], rax

	; SetWaitableTimer(timer, &due_time, interval, reentry_callback, config, FALSE)
	mov rcx, rax
	lea rdx, [rbx + X64Configuration.due_time]
	mov r8d, [rbx + X64Configuration.interval]
	mov r9, [rbx + X64Configuration.reentry_callback]
	mov [rsp + 32], rbx
	mov qword [rsp + 40], 0
	call [rbx + X64Configuration.SetWaitableTimer]

	mov qword [rbx + X64Configuration.initialized], 1
```

注释：

- `CreateWaitableTimerW(NULL, FALSE, NULL)`：三参数全 0——匿名（不可按名字 `OpenWaitableTimer`）、自动重置（`FALSE`）、默认安全属性。句柄存 `timer_handle`。没有判空：返回 0 时后面 `SetWaitableTimer(0, ...)` 失败，`initialized` 仍被置 1（第 47 行）——“静默失败”的同一处，与 Win32 版一致。
- `SetWaitableTimer(hTimer, lpDueTime, lPeriod, pfnCompletionRoutine, lpArg, fResume)` 的 Win64 传参：
  - `rcx = hTimer`（`rax` 就是刚返回的句柄）；
  - `rdx = &due_time`（相对时间 `-150000000` = 15 秒，第 223 行）；
  - `r8d = interval`（15 000 ms）；
  - `r9 = reentry_callback`（`reentry_x64.pic` + 16，第二槽）；
  - `[rsp+32] = rbx` = `lpArg`（`config` 指针）——APC 以 `TimerAPCProc(lpArg, timer_low, timer_high)` 调用时，`rcx` 收到 `config`；这就是 `reentry_x64.nasm:68-69` 里 `rbx = rcx` 后能 `[rbx+...]` 取到配置的原因；
  - `[rsp+40] = 0` = `fResume = FALSE`。
  - 每轮 `SetWaitableTimer` 都会把完成例程 “挂” 在定时器上；`initialized` 置 1 后不重入，所以整个进程只这一个定时器、只这一个 APC 回调。
- `mov qword [rbx+initialized], 1`：done。

## 6. `setup_x64.nasm` 第 49–61 行：示例载荷与 `reentry_wait` 调用

原文：`上游原文/Gargoyle/GargoyleX64/setup_x64.nasm:49-61`。

```nasm
payload:
	xor ecx, ecx
	lea rdx, [gargoyle_text]
	lea r8, [gargoyle_text]
	mov r9d, 0x40
	call [rbx + X64Configuration.MessageBoxA]

	mov rcx, rbx
	call [rbx + X64Configuration.reentry_wait]
	jmp payload

gargoyle_text:
	db 'gargoyle x64', 0
```

注释：

- `MessageBoxA(hwnd=NULL, lpText=gargoyle_text, lpCaption=gargoyle_text, uType=0x40)`，`0x40` 是 `MB_ICONINFORMATION`。字符串在 `setup_x64.pic` 的 same 页里（`gargoyle_text` 在第 60–61 行，就在可执行页内）——**当 `wait_entry` 把 `setup_x64.pic` 改成 `PAGE_READONLY` 时，这块字符串也是只读的但可读**，不受影响。`MessageBoxA` 会阻塞直到用户点掉窗口，这期间线程不在可警告等待里——**APC 不会在这期间派发**（除非线程内另有其他 alertable 等待）；窗口了结后才进入 `wait_entry` 的 `SleepEx`。
- `call reentry_wait` 的返回地址压入的是 `setup_x64.pic` 里的下一条指令 `jmp payload`（第 58 行）。`wait_entry` 内 `SleepEx(INFINITE, TRUE)` 因 APC 返回后（`reentry_x64.nasm:61-63` 的 `add rsp,48; pop rbx; ret`），`ret` 弹回这里，执行 `jmp payload` 再次 `MessageBoxA`——**下一轮**。APC 期间 `callback_entry` 已把 `setup_x64.pic` 改回 `PAGE_EXECUTE_READ`，所以 `ret` 落到 `jmp payload` 是安全的；`wait_body` 里 `SleepEx` 返回后还会再调一次 `VirtualProtectEx(..., 0x20, ...)`（`reentry_x64.nasm:53-59`，注释说“idempotent when the APC callback already restored PAGE_EXECUTE_READ”），保证即使 APC 回调没跑成（例如 `SleepEx` 因其他原因返回），页也可执行。
- `jmp payload` 而不是 `call payload`：`payload` 是被 `call` 进来的，未有返回地址可用，`jmp` 不回栈；唯一的“返回”通道是 `reentry_wait` 的 `ret`。所以 `setup_x64.pic` 从入口 `call reentry_wait` 起，栈上的返回地址就是第 58 行的 `jmp payload`——**这是整个循环的锚点**。

## 7. `reentry_x64.nasm` 第 21–27 行：两个 16 字节对齐入口

原文：`上游原文/Gargoyle/GargoyleX64/reentry_x64.nasm:21-27`。

```nasm
wait_entry:
	jmp wait_body
	times 16 - ($ - wait_entry) db 0x90

callback_entry:
	jmp callback_body
	times 16 - ($ - callback_entry) db 0x90
```

注释：

- `wait_entry` 偏移 0、`callback_entry` 偏移 16：`times 16 - ($ - wait_entry)` 把从入口到 16 字节边界之间填 `nop`（`jmp rel8` 5 字节 + 11 字节 `0x90`）。`main_x64.cpp:19` 的 `reentry_callback_offset = 16` 依赖此偏移。
- `jmp wait_body` / `jmp callback_body` 的相对位移在汇编时由 NASM 计算；因为 `reentry_x64.pic` 是位置无关代码（`DEFAULT REL`，无绝对地址引用），`allocate_pic` 随便放哪都能跑。注意 `wait_body`/`callback_body` 里用的是 `[rbx + X64Configuration.xxx]` 与 `call [rbx + ...]` 的寄存器间接调用——没有 IP 相对的全局数据访问，这也是 PIC 可被放在任意地址的原因。
- 入口外的 `times` 填充若改了就与 `main_x64.cpp:19` 的 16 脱节（见第 1 节注释）。

## 8. `reentry_x64.nasm` 第 29–63 行：`wait_body`

原文：`上游原文/Gargoyle/GargoyleX64/reentry_x64.nasm:29-63`。

```nasm
; Called from setup_x64 as void (*wait_entry)(X64Configuration*).
; This code remains executable while setup_x64.pic is parked PAGE_READONLY.
wait_body:
	push rbx
	mov rbx, rcx
	sub rsp, 48

	; VirtualProtectEx(GetCurrentProcess(), setup_addr, setup_length,
	;                  PAGE_READONLY, &old_protection)
	mov rcx, -1
	mov rdx, [rbx + X64Configuration.setup_addr]
	mov r8, [rbx + X64Configuration.setup_length]
	mov r9d, 0x02
	lea rax, [rbx + X64Configuration.old_protection]
	mov [rsp + 32], rax
	call [rbx + X64Configuration.VirtualProtectEx]

	; SleepEx(INFINITE, TRUE)
	mov ecx, 0xFFFFFFFF
	mov edx, 1
	call [rbx + X64Configuration.SleepEx]

	; Returning to setup_x64.pic is only safe after its page is executable again.
	; This is idempotent when the APC callback already restored PAGE_EXECUTE_READ.
	mov rcx, -1
	mov rdx, [rbx + X64Configuration.setup_addr]
	mov r8, [rbx + X64Configuration.setup_length]
	mov r9d, 0x20
	lea rax, [rbx + X64Configuration.old_protection]
	mov [rsp + 32], rax
	call [rbx + X64Configuration.VirtualProtectEx]

	add rsp, 48
	pop rbx
	ret
```

注释：

- 进入时 `rcx` = `config`（`setup_x64.nasm:56-57` 的 `mov rcx, rbx; call [rbx+reentry_wait]`）；`push rbx` 保住 callee-saved 的 `rbx`，`rbx = rcx` 当基址；`sub rsp, 48` 给出 32 字节 shadow space 加上 16 字节的第五参数区（`[rsp+32]` 起）。Win64 约定：`call` 前 `rsp % 16 == 0`（进入 `wait_entry` 时 `rsp ≡ 8`，`push rbx` 后 `≡ 0`，`sub 48` 后 `≡ 0`——`48` 是 16 的倍数，正确）。
- 第 38–44 行 `VirtualProtectEx(GetCurrentProcess(), setup_addr, setup_length, PAGE_READONLY=0x02, &old_protection)`：`rcx=-1`（`GetCurrentProcess` 伪句柄），`rdx=setup_addr`，`r8=setup_length`，`r9d=0x02`，第 5 参数 `&old_protection` 放 `[rsp+32]`。**这一步把 `setup_x64.pic` 整页降为只读**——此后 `setup_x64.pic` 不可执行，唯一能跑的是 `reentry_x64.pic` 与系统 DLL。这是“睡眠混淆”的核心状态切换：`setup_x64.pic` 处于只读（不可执行、可读），而 `reentry_x64.pic` 仍 RX；两者都是 `MEM_PRIVATE`。
- 第 47–49 行 `SleepEx(0xFFFFFFFF, TRUE)`：`dwMilliseconds=INFINITE`、`bAlertable=TRUE`——线程进入可警告等待，定时器 APC 可在此派发。`SleepEx` 是 kernel32 导出，它内部调用 ntdll 的 `NtDelayExecution(TRUE, ...)`（alertable 的 `SleepEx` 走 `NtDelayExecution`+ APC），`SleepEx` 返回 `WAIT_IO_COMPLETION`（0xC0）表示被 APC 打断——本代码**不检查返回值**，APC 跑完就继续往下。
- 第 51–59 行 `VirtualProtectEx(..., PAGE_EXECUTE_READ=0x20, ...)`：`SleepEx` 返回后再把 `setup_x64.pic` 改回可执行（注释说这步在 APC 回调已恢复 RX 时是幂等的）。**两层保护**：APC 回调 `callback_body` 已经改过 RX，这里再改一次，防止 `SleepEx` 返回并非因该 APC（例如被其他 alertable 事件唤醒）时页还停在只读。
- 第 61–63 行 `add rsp, 48; pop rbx; ret`：`ret` 回到 `setup_x64.nasm:58` 的 `jmp payload`——下一轮 `MessageBoxA`。栈平衡：此处 `rsp` 应回到进入 `wait_body` 时（`push rbx` 之后）的值，`add rsp,48; pop rbx` 正好清掉局部 + 恢复 `rbx`。

## 9. `reentry_x64.nasm` 第 65–84 行：`callback_body` 与 APC 上下文

原文：`上游原文/Gargoyle/GargoyleX64/reentry_x64.nasm:65-84`。

```nasm
; Called by the waitable timer APC as:
; void CALLBACK TimerAPCProc(config, timer_low, timer_high).
callback_body:
	push rbx
	mov rbx, rcx
	sub rsp, 48

	; VirtualProtectEx(GetCurrentProcess(), setup_addr, setup_length,
	;                  PAGE_EXECUTE_READ, &old_protection)
	mov rcx, -1
	mov rdx, [rbx + X64Configuration.setup_addr]
	mov r8, [rbx + X64Configuration.setup_length]
	mov r9d, 0x20
	lea rax, [rbx + X64Configuration.old_protection]
	mov [rsp + 32], rax
	call [rbx + X64Configuration.VirtualProtectEx]

	add rsp, 48
	pop rbx
	ret
```

注释：

- 被调用约定：定时器 APC 以 `TimerAPCProc(lpArg, timer_low, timer_high)` 调 `callback_entry`（Win64 下 `rcx=lpArg=config`、`rdx=timer_low`、`r8=timer_high`；`lpArg` 就是 `setup_x64.nasm:43` 存的 `rbx`=config）。`callback_body` 只用了 `rcx` 当 `config`，`rdx/r8` 忽略。`push rbx; mov rbx, rcx; sub rsp, 48` 的栈与影子空间处理同 `wait_body`：进入时 `rsp ≡ 8`（APC 调用压了返回地址），`push rbx` 后 `≡ 0`，`sub 48` 后仍 `≡ 0`。
- 第 74–80 行 `VirtualProtectEx(..., 0x20, &old_protection)`：把 `setup_x64.pic` 改回 `PAGE_EXECUTE_READ`，**只这一步**，然后 `ret` 回 APC 派发器。APC 派发器随后让被中断的 `SleepEx` 返回——回到 `wait_body` 第 49 行之后。
- 一个关键时序：APC 在**同一个线程**上执行（`SleepEx` 的 alertable 等待期间由内核把 APC 投递到该线程的用户态），所以这里 `callback_body` 用的 `rbx`/`rax` 等是当前线程寄存器的上下文，APC 派发器负责保存/恢复线程的 `CONTEXT`（用户态部分在 `KiUserApcDispatcher` 的帧里）；`callback_body` 改 `rbx` 后 `pop rbx` 恢复，不污染 `wait_body` 的状态。`VirtualProtectEx` 里的 `call` 会进内核改页表（PTE 的 R/W 位），这是内核态动作，APC 期间仍允许。
- 对比 Ekko：Ekko 把 `VirtualProtectEx`/`SystemFunction032` 都塞进 `CreateTimerQueueTimer` 线程池线程的 ROP 上下文里执行；Gargoyle x64 不构 ROP 链，而是靠**两个 PIC + 一个正常的 CALLBACK 函数**，`callback_body` 本身就是合法函数（正常 `push rbx`/`sub rsp`/`ret`，合规的 Win64 序言），因此它的 `ret` 地址来自 APC 派发器的正常 `call`——**栈回溯看起来比 Ekko 干净得多**，代价是它只“降权/升权页保护”，没有加密。

## 10. `GargoyleX64/README.md` 的要点对照

同目录 `README.md`（`上游原文/Gargoyle/GargoyleX64/README.md`）原文的 “Design Notes” 段说明了这些设计选择：“The x64 path is a sibling design rather than a direct port of `setup.nasm`. The Win32 PIC depends on stack arguments and an `esp`-based stack pivot. The x64 example instead uses two PIC blobs...” 并列出 Win64 ABI 要求（配置块指针宽度、`rcx` 传参、`rcx/rdx/r8/r9` 前四参、32 字节 shadow space、16 字节栈对齐、第五/六参在栈上、保留非易失寄存器）。上述注释逐条可在汇编中找到对应位置：

- `rcx` 传参 → `setup_x64.nasm:25` `mov rbx, rcx`；
- shadow space → `sub rsp, 64`（`setup_x64.nasm:26`）/ `sub rsp, 48`（`reentry_x64.nasm:34,70`）；
- 第五参在栈上 → `mov [rsp+32], ...`；
- 保留非易失寄存器 → `push rbx` / `pop rbx`（`setup_x64.nasm` 用 `rbx` 但**没有 `pop rbx`**——因为该函数永不返回，第 21–26 行；`wait_body`/`callback_body` 有 `pop rbx`）。

“Validation” 段描述验收方法：两次 `MessageBox` 轮次——第一次证明 PIC 初次进入 `setup_x64`，第二次（15 秒后定时器触发后）证明“定时器/APC 重入”生效。**这是本地可观测的验证，但库里没有执行它**（静态归档）。

## 11. 失败条件与可观察点

- **`reentry_callback_offset` 与 `reentry_x64.nasm` 的 16 字节对齐不一致**：`main_x64.cpp:19` 写死 16，改汇编的 `times 16 - ...` 或增删指令会让 APC 落错位置（`jmp` 中间），线程在 `SleepEx` 返回时崩。这是该设计最脆的硬编码。
- **`config` 在 `main_x64.cpp` 栈上**（第 213 行）：`setup_x64.pic` 若返回，`launch` 返回后 `config` 失效，定时器仍挂着（`timer_handle` 没关），下一轮 APC 读到栈上已被覆写的字段。正常循环永不返回所以没事；手动 `ret`/异常处理动一下栈就是 UAF。
- **`SleepEx` 返回值不检查**：若 `SleepEx` 提前返回（非 APC，比如 `bAlertable` 之外的其他），`wait_body` 第 53–59 行仍把页改成 RX 然后 `ret` 回 `jmp payload`，看起来正常；只是定时器还在、下一轮又进 `SleepEx`——循环照样转。
- **`CreateWaitableTimerW`/`SetWaitableTimer` 都不检查失败**：`initialized` 仍置 1（`setup_x64.nasm:47`），`MessageBoxA` 之后 `SleepEx(INFINITE, TRUE)` 永远等不到 APC，进程卡在等待里（`debugger` 看是 `NtDelayExecution` 阻塞）。这是“静默失效”。
- **`setup_x64.pic` 在 `PAGE_READONLY` 时执行**会 AV（取指无执行权）；理论上任何“跳到 `setup_x64.pic` 内某地址”的路径在等待期间都不可用——这是设计意图（让 `setup_x64.pic` 的反汇编/执行被拒），但也意味着 `sleep` 期间在 `setup_x64.pic` 内放的数据（如 `gargoyle_text`）只可读。
- 可观察点：两个相邻/不相邻的 `MEM_PRIVATE` RX 页（`setup_x64.pic`、`reentry_x64.pic`）——其中一个每 15 秒在 `PAGE_READONLY`(0x02) 与 `PAGE_EXECUTE_READ`(0x20) 之间翻转；`SetWaitableTimer` 周期 15 000 ms 且 `lpDueTime` 负值、`pfnCompletionRoutine` 指向私有 RX 页；APC 派发时线程栈在 `SleepEx`→`NtDelayExecution`(可警告等待) 之上出现 `callback_body` 帧，`callback_body` 里 `call VirtualProtectEx`；`VirtualProtectEx` 调用方地址不在任何模块中（在私有页）。全部是 Gargoyle 的特征组合。
- 未展开的 `main_x64.cpp` 片段（第 58–178 行、第 245–258 行）：架构报告、参数判断、读文件、`resolve_export`；它们不改变 APC/计时机制。
