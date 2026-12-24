# RecycledGate：复用 ntdll 网关/gadget 的系统调用（R-C2X-210）

语言/运行时：C++17（MSVC 19.3x x64）+ MASM x64（ml64，独立翻译单元 `rgtrampoline.asm`） ｜ 平台与架构：Windows 10/11 x64（原生 AMD64，不含 WOW64/ARM64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集，含 ml64）；对照 thefLink/RecycledGate 提交 `66a180460c8edf64d83626f6214530a2a3c51949`（仓库无 LICENSE，仅按伪代码对照，不复制源码） ｜ 前提与权限：仅已授权隔离靶场、自有测试虚拟机或自有进程；只读 `ntdll.dll`，不改写导出表或桩字节，不跨进程、不需要管理员权限；`ntdll.dll` 位于 `System32`、为 `MEM_IMAGE` 且 x64 桩保持 `0x20` 等距；ntdll 版本在单次实验内固定 ｜ 动作：只读校验 `ntdll` → 解析导出表并按 djb2+异或哈希匹配 `<NT_FUNCTION_NAME>` → 目标桩无 hook 时读 `4C 8B D1 B8` 立即数取 `<SSN>`（Hell's Gate），被 `E9`/`FF 25` 覆盖时按 `±0x20×1..500` 找干净邻居桩推算（Halo's Gate，含 Tartarus Gate 的 `mov eax` 位置 `E9` 分支）→ 在选定桩前 32 字节内定位 `0F 05 C3` 得到 `<RECYCLED_GATE>` → `PrepareSyscall(<SSN>, <RECYCLED_GATE>)` 紧接 `DoSyscall(...)` 由 `ret` 跳入 ntdll 的 `syscall; ret` → 检查 NTSTATUS 与 5 参数影子空间 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<NT_FUNCTION_NAME>`、`<SSN>`、`<RECYCLED_GATE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-210 的完整可编译 C++17 + MASM x64 实现，源文件为 `rgcard.cpp` 与 `rgtrampoline.asm`（UTF-8 无 BOM，MASM 文件由 `ml64` 独立汇编后与 C++ 链接）。它对照 thefLink/RecycledGate 的公开实现思路，在**自有隔离靶场进程**内只读解析已加载的 `ntdll.dll`：用 djb2 加异或密钥 `0x41424344` 的哈希在导出表中匹配目标 `Nt*`，按 Hell's Gate 从目标桩入口的 `4C 8B D1 B8 <imm16> 00 00` 读取 SSN；入口被 `E9`/`FF 25` 覆盖时按 Halo's Gate（并包含 Tartarus Gate 检查 `mov eax` 位置 `E9` 的分支）以 `±0x20×1..500` 扫描干净邻居桩推算 SSN；然后在最终选定的（目标或邻居）桩前 32 字节内找 `0F 05 C3`（`syscall; ret`）作为 `<RECYCLED_GATE>`。调用侧由 `PrepareSyscall(<SSN>, <RECYCLED_GATE>)` 把 SSN 放进 `r11`、gate 地址放进 `r10`，紧接 `DoSyscall(...)` 把 gate 压栈、把第 1 个参数从 `rcx` 移到 `r10`、把 SSN 放进 `eax`，再以 `ret` 弹出 gate 跳进 ntdll 的 `syscall; ret`。这样 `syscall` 指令始终在 ntdll 映射内执行，内核返回 RIP 也落在 ntdll，与直接 syscall（`syscall` 位于自有 `.text`）形成对照；代价是借用的 `syscall; ret` 所属桩的 `mov eax, imm` 可能与当前 `eax` 不一致。

程序只做两件无害演示：`--function NtClose`（默认）创建自建事件句柄后经 RecycledGate 的 `NtClose` 关闭；`--function NtQueryInformationProcess` 以 5 个参数查询当前进程的 `ProcessBasicInformation`，验证第 5 个参数经 `[rsp+0x28]` 传入时影子空间与栈对齐是否正确。`--selftest` 只读完成配置合并、ntdll 解析、SSN 解析与 gate 定位，不创建事件、不发起任何 `syscall`。程序不写 `ntdll`、不改页保护、不访问其他进程、不加载第三方模块，不写真实地址、凭据、密钥与二进制产物；目标函数白名单限制在以上两个非破坏性 API，避免原型不匹配误触发其他服务。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>` 按「命令行参数 > `CSKF_*` 环境变量 > JSON 配置文件字段 > 编译期默认宏」合并；`<NT_FUNCTION_NAME>`、`<SSN>`、`<RECYCLED_GATE>` 是清单为 R-C2X-210 指定的本卡占位符，按同一优先级映射为 `nt_function_name`、`ssn`、`recycled_gate`，其中 `<SSN>` 与 `<RECYCLED_GATE>` 默认 `0`/空串表示「运行时解析」，非默认值作为期望值核对解析结果（写卡时待登记 D02 第 2 节与 D18）。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。证据状态为 `文档核对`：仅静态撰写、文档与库内机制材料核对，未在 Windows 上编译、运行或采集实机事件，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **x64 `syscall` 约定与 `ret` 跳 gate 的栈效果**。`syscall` 是用户态指令，CPU 把下一条指令地址写入 `rcx`、`rflags` 写入 `r11`，并从 `IA32_LSTAR` 进入内核；内核返回时按 `rcx` 回到用户态，`NTSTATUS` 放在 `rax`（低 32 位即 `eax`）。因此用户态必须把第 1 个参数从 `rcx` 挪到 `r10`（`syscall` 会破坏 `rcx`），把 SSN 放进 `eax`；前 4 个参数走 `rcx`/`rdx`/`r8`/`r9`，调用方预留 32 字节影子空间，第 5 个及以后参数位于 `[rsp+0x28]`、`[rsp+0x30]`……（以进入被调函数瞬间的 `rsp` 为准）。`DoSyscall` 先 `push r10` 把 gate 地址压栈，再 `xor rax,rax; mov r10,rcx; mov eax,r11d; ret`：`ret` 弹出 gate 作为 RIP，`rsp` 回到 `call DoSyscall` 之后的原始位置，因此 `syscall` 执行瞬间 `[rsp]` 是调用方 `call DoSyscall` 的返回地址、`[rsp+0x28]` 仍是第 5 个参数，与正常 `call ntdll!Nt*` 一致。**易错点**：若把 `push`/`ret` 改成 `call` 或额外 `sub rsp`，`[rsp+0x28]` 会整体错位，5 参数调用会返回 `STATUS_INVALID_PARAMETER`（`0xC000000D`）或触发读非法栈参数。

2. **`PrepareSyscall` 与 `DoSyscall` 必须紧邻，且只能单线程**。`PrepareSyscall(ssn, gate)` 把 `r11=ssn`、`r10=gate` 写入易失寄存器后 `ret`；任何函数调用、日志输出、局部对象析构或编译器为参数装配插入的指令都可能改写 `r10`/`r11`，导致跳到错误地址或带上错误 SSN。本卡把 `g_call_ssn`/`g_call_gate` 在进入包装函数前赋值，包装函数体内只有 `PrepareSyscall(...)` 与紧随其后的 `return DoSyscall(...)`（或 `DoSyscall5`），日志全放在调用前后；即便如此仍须用 `dumpbin /disasm rgcard.exe` 检查两处 `call` 之间没有被编译器写入 `r10`/`r11`，若出现应调整代码或把包装移入 MASM。全局槽 `g_call_ssn`/`g_call_gate` 不是线程安全的，两线程交错会跳到对方的 gate，与上游 `PrepareSyscall`/`DoSyscall` 的全局约定同源。

3. **SSN 读取与邻居推算的边界**。Hell's Gate 识别 `4C 8B D1 B8 <lo> <hi> 00 00`：`4C 8B D1` 是 `mov r10, rcx`，`B8` 是 `mov eax, imm32`，高 2 字节必须为 `00 00`，低 2 字节取 1..`0xFFFF`，0 不作为有效 SSN。RecycledGate/Tartarus Gate 在桩前 32 字节内扫描，遇到 `E9`（近相对 `jmp`，入口 inline hook）即判为被挂钩；本卡另把入口 `FF 25`（`jmp qword ptr [rip+...]`）判为挂钩；先遇到 `C3` 视为越过桩头；Tartarus Gate 额外覆盖的「`mov eax` 位置被 `E9` 覆盖」在本卡扫描中会在偏移 3 遇到 `E9` 并直接转入邻居分支。Halo's Gate 假设 x64 桩按 SSN 升序、`0x20` 字节等距排列：向高地址第 `idx` 个候选的 SSN 为「邻居 SSN + idx」，向低地址为「邻居 SSN − idx」，`idx` 上限 500（约 16 KB）。上游示例未检查边界，本卡限定候选 RVA 必须属于已导出的 `Nt*`/`Zw*`（`stub_set`）、落在最小与最大桩 RVA 之间、且 `[rva, rva+8)` 位于可执行节内；推算用有符号 64 位加减，规避 `(high << 8) | low - idx` 因运算符优先级与借位造成的污染。全部候选被 hook、间距不等于 `0x20`、或在 `±500` 步内找不到干净邻居时记 `E_VERIFY` 并退出 3，绝不把 0 或未初始化值当 SSN。

4. **gate 定位与「RIP 所在桩与 SSN 不匹配」破绽**。选定桩（目标干净桩，或被迫借用的干净邻居桩）后用前 32 字节扫描 `0F 05 C3`：Windows 10 TH2 以后桩内 `syscall` 通常在 `+0x12`（前有 `test byte ptr [7FFE0308h],1; jne` 分支），早期在 `+0x8`；找不到（更长的 hook 或 hotpatch 覆盖了 `syscall` 字节、新布局）即记 `gate.reject` 并退出 3，不回退到自有 `.text` 直接 syscall。目标桩被 hook 时借用的是邻居桩的 `syscall; ret`，该邻居桩 `mov eax, imm16` 是邻居自己的 SSN，与当前 `eax` 中的目标 SSN 必然不同，这是检测侧最直接的判据；目标桩干净时 RIP 桩与 `eax` 一致，但 `syscall` 前的进入路径仍是本模块 `PrepareSyscall` + `DoSyscall` 的 `ret` 跳转，调用点前的指令不是 `call ntdll!Nt*`。两种情况下 `syscall` 的 RIP 与内核返回 RIP 都在 ntdll，能通过「RIP 不在 ntdll 即直接 syscall」的粗过滤，但不能绕过内核回调、ETW-TI 与调用点反汇编。

5. **导出表解析与哈希匹配**。`AddressOfNames[i]` 指向名称字符串，`AddressOfNameOrdinals[i]` 是 `AddressOfFunctions` 的**数组下标**（不是导出序号 Ordinal）；取 `rva = AddressOfFunctions[ord]`，跳过 `rva == 0` 的空槽与落在 `[ExportRva, ExportRva + ExportSize)` 内的转发导出。`Nt*` 与 `Zw*` 同名同址，反向名称表优先保留 `Nt*`，桩候选按 RVA 去重排序并过滤 `Ntdll*` 与 `NtGetTickCount` 这类非系统调用导出。哈希采用 Hell's Gate/RecycledGate 的 djb2 初值 `0x7734773477347734`，最终 `djb2(name) ^ 0x41424344` 比对，命中后再做一次精确名称比较以排除 64 位哈希碰撞；哈希只是隐藏字符串的轻量手段，不是安全边界。模块侧必须确认 `ntdll` 路径以 `\system32\ntdll.dll` 结尾且内存类型为 `MEM_IMAGE`、`AllocationBase` 等于模块基址，拒绝被搜索顺序劫持或私有映射的伪 ntdll；所有读取按 `SizeOfImage` 与 `IMAGE_SCN_MEM_EXECUTE` 节范围校验。排序基线（按地址排序的桩下标）只作 `WARN` 级交叉核对，因为 EAT hook、非微软 ntdll 或额外非系统调用 `Nt*` 导出都会让它漂移。

6. **占位符语义与 `--selftest` 只读模式**。`<NT_FUNCTION_NAME>` 只接受 `NtClose` 或 `NtQueryInformationProcess`，前者验证 1 参数调用，后者验证 5 参数调用与 `[rsp+0x28]` 影子空间；其他 `Nt*` 名称即使能被哈希匹配也会因原型未知被 `E_ARG` 拒绝。`<SSN>` 为 0（默认）时以运行时解析结果为准，非 0 时若与解析结果不符退出 3（`E_VERIFY`）；`<RECYCLED_GATE>` 为空串（默认）时以运行时定位的 gate RVA 为准，非空时须为 `0x` 前缀的 32 位十六进制 RVA 并与解析结果相等。`--selftest` 仍执行完整配置合并、ntdll 解析、哈希匹配、SSN 读取/推算、gate 定位与期望值核对，但不调用 `CreateEventW`、不写全局调用槽、不执行任何 `syscall`，便于在隔离靶场先确认版本与布局。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项；`<NT_FUNCTION_NAME>`、`<SSN>`、`<RECYCLED_GATE>` 为清单指定的本卡专用占位符，未写入 D02 固定表，沿用尖括号命名与四层注入规则：

| 占位符 | 类型与默认值（D02 规则） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为扁平对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` 日志过滤级别，低于该级别不写 |
| `<NT_FUNCTION_NAME>` | string，默认 `NtClose`；白名单 `NtClose`、`NtQueryInformationProcess` | `nt_function_name` | `CSKF_NT_FUNCTION_NAME` | `CSKF_NT_FUNCTION_NAME_DEFAULT` | `--function` | 目标 `Nt*` 导出名，用 djb2+异或哈希在 ntdll 导出中匹配 |
| `<SSN>` | uint16，默认 `0`（自动解析）；0 或 1–65535 | `ssn` | `CSKF_SSN` | `CSKF_SSN_DEFAULT` | `--ssn` | 期望的系统服务号；0 表示不核对，非 0 与运行时解析值不符则退出 3 |
| `<RECYCLED_GATE>` | string，默认 `""`（自动定位）；空串或 `0x` 前缀 32 位十六进制 RVA | `recycled_gate` | `CSKF_RECYCLED_GATE` | `CSKF_RECYCLED_GATE_DEFAULT` | `--gate` | 期望的 `0F 05 C3` 相对 ntdll 基址 RVA；空串表示不核对 |

本卡自有选项仅 `--selftest`（只读自检，不发起 `syscall`）与 `--help`（打印用法退出 0）。合并顺序：命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在/不可读退出 1（`E_ARG`，访问被拒退出 4 `E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、嵌套对象/数组、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；环境变量或 JSON 的 `ssn` 非十进制/越界退出 3（`E_VERIFY`）；`log_level` 非枚举、`nt_function_name` 不在白名单、`recycled_gate` 格式非法、`--ssn` 越界退出 1（`E_ARG`）；未知字段忽略并只记一次计数告警，不打印字段名与值。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可复制后用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "log_level": "INFO",
  "nt_function_name": "NtClose",
  "ssn": 0,
  "recycled_gate": ""
}
```
条件：仅在隔离靶场临时目录使用；`ssn` 与 `recycled_gate` 保持默认 `0`/空串表示运行时解析，改成具体值时只用于核对固定 ntdll 版本；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。
检测/噪声：读取配置不产生目标侧改动；`config.loaded` 只记合并后的日志级别、目标名、`ssn`/`gate` 的 `auto` 或期望值标记，不打印配置原文与绝对地址。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：每行一个完整 JSON 对象，UTF-8 无 BOM，行尾 `\n`，单条 ≤4 KiB；固定字段 `ts`（RFC 3339 UTC 毫秒，带 `Z`）、`level`、`component`（固定 `rgcard`）、`event`、`session_id`（固定 `""`）、`task_id`（固定 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`module.loaded`、`export.lookup`、`stub.clean`、`stub.hooked`、`ssn.neighbor`、`ssn.reject`、`ssn.resolved`、`ssn.crosscheck`、`gate.located`、`gate.reject`、`syscall.prepare`、`syscall.done`、`syscall.fail`、`shadow.check`。

一条虚构的成功流程日志示例（时间戳、SSN、RVA 与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"rgcard","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO target=NtClose ssn=auto gate=auto selftest=0"}
{"ts":"2026-12-22T08:00:00.125Z","level":"INFO","component":"rgcard","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll parsed: exports=2418 stubs=476"}
{"ts":"2026-12-22T08:00:00.126Z","level":"INFO","component":"rgcard","event":"export.lookup","session_id":"","task_id":"","rc":0,"msg":"target=NtClose rva=0x9D3E0 hash=0x12345678"}
{"ts":"2026-12-22T08:00:00.127Z","level":"INFO","component":"rgcard","event":"gate.located","session_id":"","task_id":"","rc":0,"msg":"recycled gate: stub_rva=0x9D3E0 gate_rva=0x9D3F2 offset=0x12 borrowed=0 stub_ssn_match=1"}
{"ts":"2026-12-22T08:00:00.128Z","level":"INFO","component":"rgcard","event":"syscall.done","session_id":"","task_id":"","rc":0,"msg":"NtClose: ntstatus=0x00000000 gate_in_ntdll=1 stub_ssn_matches=1","duration_ms":1}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含函数名、相对 RVA、偏移、SSN 与状态，不打印绝对地址、配置原文与凭据。

退出码与错误短码按 D02 第 5 节（本卡不产生网络请求，退出码 2 用于非权限类内部错误）：

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 通过；`NtClose` 或 `NtQueryInformationProcess` 经 RecycledGate 调用返回成功且数据核对通过 |
| 1 | `E_ARG` | 未知参数或缺值、`--log-level` 非枚举、`--function` 不在白名单、`--ssn` 非 uint16、`--gate`/JSON/环境变量 `recycled_gate` 非 `0x` 十六进制、显式 `--config` 不存在或不可读、路径超 260 字符或非 UTF-8 |
| 2 | `E_INTERNAL` | `ntdll` 未加载、`CreateEventW` 失败、配置/文件非权限类 I/O 失败、原生调用返回未归类的负 NTSTATUS、未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、嵌套、顶层非对象、空文件、超 1 MiB、尾随内容（`E_JSON`）；JSON 字段类型不符、环境变量/JSON 的 `ssn` 非十进制或越界、非 MSVC x64、`ntdll` 不在 `System32` 或非 `MEM_IMAGE`、PE/导出表非法、哈希未找到目标导出、目标 RVA 不在可执行节、所有候选桩均被 hook 或无干净邻居、桩内找不到 `0F 05 C3`、gate 不在可执行节、期望 `<SSN>`/`<RECYCLED_GATE>` 不符、`NtQueryInformationProcess` 返回数据不满足 `retlen`/`PebBaseAddress`、原生调用返回 `STATUS_INVALID_PARAMETER`/`STATUS_INVALID_HANDLE`/`STATUS_ACCESS_VIOLATION`（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置文件被拒绝、原生调用返回 `STATUS_ACCESS_DENIED`（`0xC0000022`） |

构建：`ml64 /nologo /c /Fo rgtrampoline.obj rgtrampoline.asm && cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS rgcard.cpp rgtrampoline.obj kernel32.lib /Fe:rgcard.exe`（MSVC 19.3x / VS 2022 x64 工具集含 ml64，Windows SDK 10.0.22621；在 VS x64 Native Tools 命令提示符执行；只存源码，不提交 `.obj`/`.exe`）。

校验：`rgcard.exe --selftest --function NtClose` 退出 0 且 `stderr` 中 `selftest.ok` 的 `stub_ssn_matches` 与目标桩状态一致；再执行 `rgcard.exe --function NtQueryInformationProcess --log-level INFO 2>rgcard.jsonl` 退出 0 且 `syscall.done` 含 `shadow_ok=1`，`jq -c . rgcard.jsonl >/dev/null` 无报错；`dumpbin /disasm rgcard.exe` 复核 `PrepareSyscall` 与 `DoSyscall*` 两次 `call` 之间未改写 `r10`/`r11`。

## 代码单元

源码按职责分为 15 段（`rgcard.cpp` 13 段 + `rgtrampoline.asm` 2 段），下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `rgcard.cpp` 与 `rgtrampoline.asm`。

### 1. rgcard.cpp：文件头、编译期默认宏与 CliError

本段给出 `rgcard.cpp` 的编译前提、头文件、五个编译期默认宏、全局常量与受控异常 `CliError`。宏是四层配置合并中最低优先级的兜底值，正式运行由命令行、`CSKF_*` 环境变量或 JSON 提供；`_M_X64` 护栏拒绝 WOW64/ARM64 构建，`CliError` 把 D02 退出码与短码统一带到 `run` 的 `catch` 写 `fatal` 日志。

```cpp
// rgcard.cpp 第 1/13 段：文件头、编译期默认宏与 CliError
// rgcard.cpp —— R-C2X-210 RecycledGate：复用 ntdll syscall;ret 网关（仅自有隔离靶场进程）
// 用途：只读解析 ntdll 导出，按 djb2+异或哈希匹配目标 Nt*，用 Hell's Gate/Halo's Gate 求 SSN，
//       在选定桩内定位 0F 05 C3 作为 pRecycledGate，经 PrepareSyscall + DoSyscall 调用系统服务。
// 输入：--config <file>、--log-level <LEVEL>、--function <NtClose|NtQueryInformationProcess>、
//       --ssn <uint16>（可选期望值）、--gate <0xHEX>（可选期望 RVA）、--selftest、--help。
// 依赖：MSVC 19.3x x64、Windows SDK 10.0.22621、kernel32.lib、rgtrampoline.obj（MASM x64）。
// 输出：stderr 上 D02 JSON Lines 日志；stdout 一行摘要；退出码 0–4。
// 边界：只读 ntdll，不改写系统内存，不跨进程，不执行载荷，不写真实地址与凭据。
// WIN32_LEAN_AND_MEAN 精简 windows.h；NOMINMAX 避免 min/max 宏与标准库冲突。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
// 未显式定义时提升到 Win10，保证 GetSystemTimePreciseAsFileTime 等声明可见。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
// windows.h/winternl.h 提供 Win32 API、PE 结构与 PROCESS_BASIC_INFORMATION；标准库提供容器与字符串。
#include <windows.h>
#include <winternl.h>
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <map>
#include <set>
#include <stdexcept>
#include <string>
#include <vector>

// 编译期架构护栏：仅允许 MSVC x64；WOW64/ARM64 的 ntdll 桩布局与 0x20 等距假设不同。
#if !defined(_M_X64)
#error "本卡仅支持 MSVC x64 构建（_M_X64）；WOW64/ARM64 桩布局不同，禁止编译"
#endif

// 五个编译期默认宏对应 D02 占位符 <CONFIG_FILE>/<LOG_LEVEL> 与清单占位符
// <NT_FUNCTION_NAME>/<SSN>/<RECYCLED_GATE>，为合并顺序最低层，仅作隔离靶场默认值。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"             // 默认配置入口，不存在时跳过文件层
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"                 // 默认日志阈值 INFO
#endif
#ifndef CSKF_NT_FUNCTION_NAME_DEFAULT
#define CSKF_NT_FUNCTION_NAME_DEFAULT "NtClose"       // 默认目标导出名
#endif
#ifndef CSKF_SSN_DEFAULT
#define CSKF_SSN_DEFAULT 0u                           // 0 表示运行时解析，不预先硬编码 SSN
#endif
#ifndef CSKF_RECYCLED_GATE_DEFAULT
#define CSKF_RECYCLED_GATE_DEFAULT ""                 // 空串表示运行时定位 gate RVA
#endif

// 匿名命名空间：内部链接，全部辅助实现仅本翻译单元可见。
namespace {

// 定长上限与常量：配置 1 MiB（D02）、x64 桩等距 0x20、邻居 ±500 步、桩前 32 字节扫描。
constexpr size_t kMaxConfigBytes = 1024u * 1024u;      // D02：配置文件上限 1 MiB
constexpr DWORD kStubStep = 0x20;                      // Win10/11 x64 桩等距 32 字节
constexpr DWORD kMaxNeighborSteps = 500;               // Halo's Gate 邻居扫描上限
constexpr size_t kStubScanBytes = 32;                  // RecycledGate 桩前 32 字节扫描窗口
// djb2 初值与哈希异或密钥沿用 Hell's Gate/RecycledGate 公开算法；只用于隐藏函数名字符串。
constexpr uint64_t kDjb2Seed = 0x7734773477347734ULL;
constexpr uint64_t kHashXorKey = 0x41424344ULL;

// CliError：携带 D02 退出码（0–4）与错误短码的受控异常；由 run 捕获写 fatal 日志并返回 rc。
// 输入 rc、code、m；构造只保存字段与原因文本，无失败分支。
struct CliError : std::runtime_error {
  int rc;
  std::string code;
  // 构造函数：把原因交 std::runtime_error，同时保存退出码与短码。
  CliError(int r, const std::string& c, const std::string& m)
      : std::runtime_error(m), rc(r), code(c) {}
};
```

条件：见卡头前提；本段另需 MSVC x64 与 Windows SDK 10.0.22621，可在 `cl` 命令行用 `/DCSKF_*_DEFAULT=...` 覆盖默认宏。
检测/噪声：无独立行为，随主流程（配置合并、ntdll 解析与网关调用）触发；只有编译期声明，不产生文件、进程或网络事件。

### 2. rgcard.cpp：Logger 日志器（D02 第 4 节 JSON Lines）

本段实现 `Logger`：把日志级别映射为 0..3 阈值，转义字符串，生成 RFC 3339 UTC 毫秒时间戳，并向 `stderr` 输出单行 JSON Lines。输入为级别名、事件名、结果码、消息与可选 `err`/`bytes`/`duration_ms`；低于阈值的事件直接丢弃，写 `stderr` 失败不改变退出码，`component` 固定 `rgcard`，`session_id`/`task_id` 固定空串。

```cpp
// rgcard.cpp 第 2/13 段：Logger 日志器（D02 第 4 节 JSON Lines）
// Logger：封装日志阈值、级别映射、JSON 字符串转义、UTC 时间戳与 stderr 单行 JSON Lines 输出。
struct Logger {
  // threshold：0=DEBUG、1=INFO、2=WARN、3=ERROR；由 MergeConfig 在合并 log_level 后设置。
  int threshold = 1;  // 默认 INFO；级别顺序 DEBUG=0 < INFO=1 < WARN=2 < ERROR=3
  // LevelOf：输入级别名，返回 0..3 比较值；无法识别返回 -1，配置阶段据此报 E_ARG(1)。
  static int LevelOf(const std::string& s) {
    // 四个枚举按严格程度递增；非法值返回 -1 而非默认 INFO，避免静默放宽配置。
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;  // 非法枚举由 MergeConfig 按 E_ARG 拒绝
  }
  // Escape：把任意字节串转义为合法 JSON 字符串内容（不含外层引号）；无失败分支。
  static std::string Escape(const std::string& in) {
    // 十六进制查表供 \u00xx 使用；预留少量余量减少扩容。
    static const char* kHex = "0123456789abcdef";
    std::string out;
    out.reserve(in.size() + 8);
    // 按无符号字节遍历，避免高位字节被符号扩展误判。
    for (unsigned char c : in) {
      // 双引号与反斜杠前补反斜杠。
      if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
      // 可打印 ASCII 原样保留。
      else if (c >= 0x20 && c < 0x7F) out.push_back(static_cast<char>(c));
      // 其余字节（含控制字符与 UTF-8 多字节）统一按 \u00xx 输出，保证单行合法 JSON。
      else {
        out += "\\u00";
        out.push_back(kHex[(c >> 4) & 0xF]);
        out.push_back(kHex[c & 0xF]);
      }
    }
    return out;
  }
  // UtcNow：生成 RFC 3339 UTC 毫秒时间戳 YYYY-MM-DDTHH:MM:SS.mmmZ；无失败分支。
  static std::string UtcNow() {
    // 取 1601 年起 100ns 精度的 FILETIME。
    FILETIME ft{};
    GetSystemTimePreciseAsFileTime(&ft);
    // 合并高低 32 位为 64 位计数，避免分别运算溢出。
    ULARGE_INTEGER u{};
    u.LowPart = ft.dwLowDateTime;
    u.HighPart = ft.dwHighDateTime;
    // 100ns 转毫秒并减去 1601→1970 的差值 11644473600000 ms，得 Unix 纪元毫秒。
    const unsigned long long unix_ms = (u.QuadPart / 10000ULL) - 11644473600000ULL;
    // 拆分秒与毫秒，_gmtime64_s 按 UTC 转换，不使用本地时区。
    const time_t sec = static_cast<time_t>(unix_ms / 1000ULL);
    struct tm utc{};
    _gmtime64_s(&utc, &sec);
    // 定长缓冲容纳完整时间戳；年份 +1900、月份 +1、毫秒补零三位并以 Z 结尾。
    char buf[32];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03dZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<int>(unix_ms % 1000ULL));
    return buf;
  }
  // Emit：按 D02 第 4 节向 stderr 写一行 JSON Lines；输入 level/event/rc/msg 与可选 err/bytes/duration_ms。
  // 失败分支：LevelOf(level) < threshold 时直接丢弃；stderr 写失败不影响流程与退出码。
  void Emit(const char* level, const char* event, int rc, const std::string& msg,
            const std::string& err = "", long long bytes = -1, long long duration_ms = -1) {
    // 级别过滤：非法级别值（LevelOf<0）或低于阈值的事件不写。
    if (LevelOf(level) < threshold) return;
    // 按固定字段顺序拼装，msg 截断到 256 字符（在转义前截断，避免超长日志）。
    std::string line = "{\"ts\":\"" + UtcNow() + "\",\"level\":\"" + level +
                       "\",\"component\":\"rgcard\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" +
                       std::to_string(rc) + ",\"msg\":\"" +
                       Escape(msg.substr(0, 256)) + "\"";
    // 可选 err：非空才追加并转义、截断。
    if (!err.empty()) line += ",\"err\":\"" + Escape(err.substr(0, 256)) + "\"";
    // 可选 bytes：非负才追加（如日志字节数或返回长度）。
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    // 可选 duration_ms：非负才追加（如原生调用耗时）。
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    // 结束对象补换行并立即刷新 stderr，保证重定向时实时落盘。
    std::fputs((line + "}\n").c_str(), stderr);
    std::fflush(stderr);
  }
};
```

条件：见卡头前提；本段另需 `stderr` 可写（被重定向时由调用方放到仅当前用户可读写的隔离目录，测试后删除）。
检测/噪声：日志为本程序自产记录，不是系统遥测；只含函数名、相对 RVA、偏移、SSN、错误码与耗时，不写绝对地址与凭据。

### 3. rgcard.cpp：UTF-8/UTF-16 转换与环境变量读取

本段提供 `ValidUtf8`、`WideToUtf8`、`Utf8ToWide`、`EnvOrEmpty` 与 `EnvOrDefault`：前者逐码点校验 UTF-8（拒绝 BOM、截断、过长编码与代理区码点），后两者在 Win32 宽字符与 UTF-8 之间严格转换；`EnvOrEmpty` 用 `GetEnvironmentVariableW` 读取 `CSKF_*` 环境变量并统一为 UTF-8，空值与未设置同样处理，不覆盖下层配置。

```cpp
// rgcard.cpp 第 3/13 段：UTF-8/UTF-16 转换与环境变量读取
// ValidUtf8：逐码点严格校验输入是否为合法 UTF-8 且不含 BOM；输入 s，返回 true/false。
// 拒绝非法首字节、截断序列、非法续字节、过长编码、>U+10FFFF 与 UTF-16 代理区码点。
bool ValidUtf8(const std::string& s) {
  // 显式拒绝 UTF-8 BOM（EF BB BF）；配置文件带 BOM 由 JSON 层归 E_JSON。
  if (s.size() >= 3 && static_cast<unsigned char>(s[0]) == 0xEF &&
      static_cast<unsigned char>(s[1]) == 0xBB &&
      static_cast<unsigned char>(s[2]) == 0xBF) return false;
  // 按码点步进扫描，不逐字节简单检查。
  size_t i = 0;
  while (i < s.size()) {
    // 取首字节并按无符号解释。
    const unsigned char c = static_cast<unsigned char>(s[i]);
    // ASCII 单字节直接通过。
    if (c < 0x80) { ++i; continue; }
    // 按首字节高位前缀判断序列总长并取低位作为码点初值。
    size_t n = 0;
    unsigned int cp = 0;
    if ((c & 0xE0) == 0xC0) { n = 2; cp = c & 0x1F; }       // 110xxxxx：2 字节序列
    else if ((c & 0xF0) == 0xE0) { n = 3; cp = c & 0x0F; }  // 1110xxxx：3 字节序列
    else if ((c & 0xF8) == 0xF0) { n = 4; cp = c & 0x07; }  // 11110xxx：4 字节序列
    else return false;  // 孤立续字节或 0xF8 以上首字节非法
    // 剩余字节不足 n 表示截断序列。
    if (i + n > s.size()) return false;
    // 逐续字节校验 10xxxxxx 并把低 6 位拼入码点。
    for (size_t k = 1; k < n; ++k) {
      const unsigned char d = static_cast<unsigned char>(s[i + k]);
      if ((d & 0xC0) != 0x80) return false;
      cp = (cp << 6) | (d & 0x3F);
    }
    // 拒绝过长编码、超出 Unicode 范围与 UTF-16 代理区码点。
    if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
        (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
        (cp >= 0xD800 && cp <= 0xDFFF)) return false;
    // 前移一个完整码点的字节数。
    i += n;
  }
  // 全部字节合法且无 BOM。
  return true;
}

// WideToUtf8：把 UTF-16 宽字符串编码为 UTF-8；输入 s、输出 out。
// 返回 true 表示成功；非法代理或转换失败时清空 out 并返回 false。
bool WideToUtf8(const std::wstring& s, std::string& out) {
  // 空串合法，直接清空输出。
  if (s.empty()) { out.clear(); return true; }
  // WC_ERR_INVALID_CHARS 拒绝孤立代理，先探测所需 UTF-8 字节数。
  const int n = WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, s.data(),
                                    static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);
  if (n <= 0) return false;  // 探测失败直接返回 false
  // 按探测长度分配输出并做二次转换，长度不符时清空 out。
  out.assign(static_cast<size_t>(n), '\0');
  if (WideCharToMultiByte(CP_UTF8, WC_ERR_INVALID_CHARS, s.data(),
                          static_cast<int>(s.size()), &out[0], n, nullptr, nullptr) != n) {
    out.clear();
    return false;
  }
  return true;
}

// Utf8ToWide：把 UTF-8 字节串转换为 UTF-16 路径；输入 s，返回宽字符串。
// 非法 UTF-8 或转换失败抛 CliError(1,"E_ARG",...)，空串返回空宽串。
std::wstring Utf8ToWide(const std::string& s) {
  // 空路径无需调用 Win32 转换。
  if (s.empty()) return L"";
  // MB_ERR_INVALID_CHARS 拒绝非法 UTF-8，先探测所需 UTF-16 字符数。
  const int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                    static_cast<int>(s.size()), nullptr, 0);
  if (n <= 0) throw CliError(1, "E_ARG", "path is not valid UTF-8");
  // 按探测长度分配并零初始化宽字符串后做二次转换。
  std::wstring w(static_cast<size_t>(n), L'\0');
  if (MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                          static_cast<int>(s.size()), &w[0], n) != n) {
    throw CliError(1, "E_ARG", "path conversion failed");
  }
  return w;
}

// EnvOrEmpty：读取 UTF-16 环境变量并转为 UTF-8；输入变量名 name，返回 UTF-8 文本。
// 未设置、空值或读取失败返回空串；值不是合法 UTF-16 时抛 CliError(3,"E_VERIFY",...)。
std::string EnvOrEmpty(const wchar_t* name) {
  // 先探测所需字符数（含结尾 NUL）；返回 0 表示未设置或空值。
  const DWORD need = GetEnvironmentVariableW(name, nullptr, 0);
  if (need == 0) return "";
  // 按探测长度分配缓冲并读取。
  std::wstring w(static_cast<size_t>(need), L'\0');
  const DWORD got = GetEnvironmentVariableW(name, &w[0], need);
  // got 为不含 NUL 的字符数；为 0 或 >= need 说明读取期间变化或失败，按未设置处理。
  if (got == 0 || got >= need) return "";
  w.resize(got);
  // 统一转为 UTF-8；转换失败按校验错误拒绝。
  std::string u8;
  if (!WideToUtf8(w, u8)) throw CliError(3, "E_VERIFY", "environment variable is not valid UTF-16");
  return u8;
}

// EnvOrDefault：读取非空环境变量，未设置或为空时返回 fallback；不抛异常（除值非法 UTF-16）。
std::string EnvOrDefault(const wchar_t* name, const std::string& fallback) {
  const std::string v = EnvOrEmpty(name);       // 空串与未设置按同样处理
  return v.empty() ? fallback : v;              // 非空则采用环境变量，否则回退
}
```

条件：见卡头前提；本段为纯内存转换与本机环境变量读取，`CSKF_*` 只在当前进程临时设置。
检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、进程或网络事件。

### 4. rgcard.cpp：配置文件只读读取与 JSON 字符串解码

本段实现 `ReadTextFileUtf8`（只读打开 `≤1 MiB` 配置文件并区分默认路径缺失与显式路径错误）及 `AppendUtf8`、`ParseHex4`、`ParseJsonString`（JSON 字符串反转义与 `\u` 代理对解码）。读取被拒归 `E_PERM`(4)，显式路径缺失归 `E_ARG`(1)，超 1 MiB 归 `E_JSON`(3)，字符串语法错误返回 `false` 由下一段统一归 `E_JSON`。

```cpp
// rgcard.cpp 第 4/13 段：配置文件只读读取与 JSON 字符串解码辅助
// ReadTextFileUtf8：只读读取配置文件并写入 out；explicit_path 区分显式路径与默认路径。
// 返回 true 表示读取完成；仅「默认配置文件不存在」返回 false（D02：跳过文件层）。
// 失败分支：路径非法/超 260 字符/显式路径不可读 E_ARG(1)，访问被拒 E_PERM(4)，
//          非权限 I/O 失败 E_INTERNAL(2)，超 1 MiB E_JSON(3)。
bool ReadTextFileUtf8(const std::string& path, bool explicit_path, std::string& out) {
  // 先把 UTF-8 路径转为 UTF-16 供 CreateFileW 使用。
  const std::wstring w = Utf8ToWide(path);
  // D02 path 约束：长度不超过 260 字符。
  if (w.size() > 260) throw CliError(1, "E_ARG", "config path exceeds 260 chars");
  // GENERIC_READ + FILE_SHARE_READ + OPEN_EXISTING：只读打开，不创建文件。
  HANDLE h = CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
  if (h == INVALID_HANDLE_VALUE) {
    // 保存 Win32 错误码供分类。
    const DWORD e = GetLastError();
    // 拒绝访问归 E_PERM(4)。
    if (e == ERROR_ACCESS_DENIED) throw CliError(4, "E_PERM", "config access denied");
    // 显式路径不存在或不可读归 E_ARG(1)。
    if (explicit_path) throw CliError(1, "E_ARG", "explicit config not found or unreadable");
    // 默认路径缺失：返回 false 让上层跳过文件层。
    return false;
  }
  // 清空输出缓冲，使用 8 KiB 栈缓冲循环读取。
  out.clear();
  char buf[8192];
  for (;;) {
    // got 接收本次实读字节数。
    DWORD got = 0;
    // 读取失败立即分类并关闭句柄。
    if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
      // 先保存错误码再 CloseHandle，避免句柄关闭后错误码被覆盖。
      const DWORD e = GetLastError();
      CloseHandle(h);
      throw CliError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                     e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                     "config read failed");
    }
    // got==0 即 EOF，退出循环。
    if (got == 0) break;
    // 追加本次读取字节到输出。
    out.append(buf, got);
    // 超过 1 MiB 提前拒绝，防止内存耗尽；按 E_JSON(3) 处理。
    if (out.size() > kMaxConfigBytes + 1) {
      CloseHandle(h);
      throw CliError(3, "E_JSON", "config exceeds 1 MiB");
    }
  }
  // 成功读取并关闭句柄。
  CloseHandle(h);
  return true;
}

// AppendUtf8：把 Unicode 码点编码为 UTF-8 追加到 out；输入码点须合法，无失败分支。
void AppendUtf8(std::string& out, unsigned int cp) {
  // 按 0x80/0x800/0x10000 分界选择 1/2/3/4 字节模板。
  if (cp < 0x80) out.push_back(static_cast<char>(cp));
  // 2 字节：0xC0 起始位 + 5 位，续字节 0x80 + 6 位。
  else if (cp < 0x800) {
    out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  // 3 字节：0xE0 起始位 + 两段 6 位。
  } else if (cp < 0x10000) {
    out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
    out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  // 4 字节：0xF0 起始位 + 三段 6 位。
  } else {
    out.push_back(static_cast<char>(0xF0 | (cp >> 18)));
    out.push_back(static_cast<char>(0x80 | ((cp >> 12) & 0x3F)));
    out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
    out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
  }
}

// ParseHex4：从 t[pos] 起读取 4 位十六进制数字并前移 pos；成功返回 true 并写入 out。
// 剩余不足 4 字符或含非十六进制字符返回 false，pos 可能已前移，调用方按解析失败处理。
bool ParseHex4(const std::string& t, size_t& pos, unsigned int& out) {
  // 剩余不足 4 字符视为 \u 转义截断。
  if (pos + 4 > t.size()) return false;
  unsigned int v = 0;
  // 固定读 4 位，每轮左移 4 位。
  for (int k = 0; k < 4; ++k) {
    const char c = t[pos++];
    v <<= 4;
    // 数字 0-9、小写 a-f、大写 A-F 分别映射到 0..15，其余字符失败。
    if (c >= '0' && c <= '9') v |= static_cast<unsigned int>(c - '0');
    else if (c >= 'a' && c <= 'f') v |= static_cast<unsigned int>(c - 'a' + 10);
    else if (c >= 'A' && c <= 'F') v |= static_cast<unsigned int>(c - 'A' + 10);
    else return false;
  }
  out = v;
  return true;
}

// ParseJsonString：解析 t[pos] 处的一个 JSON 字符串并解码转义；输入 t 与引用 pos，输出 out。
// 成功返回 true 且 pos 指向闭合引号之后；未闭合、未转义控制字符、非法转义或孤立代理返回 false。
bool ParseJsonString(const std::string& t, size_t& pos, std::string& out) {
  // 起始必须是双引号。
  if (pos >= t.size() || t[pos] != '"') return false;
  ++pos;
  out.clear();
  // 逐字节扫描到闭合引号或文本耗尽。
  while (pos < t.size()) {
    const unsigned char c = static_cast<unsigned char>(t[pos++]);
    // 未转义双引号结束字符串。
    if (c == '"') return true;
    // RFC 8259 禁止未转义的 <0x20 控制字符。
    if (c < 0x20) return false;
    // 非反斜杠字节（含 UTF-8 多字节序列）原样追加。
    if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
    // 反斜杠后缺字符即转义截断。
    if (pos >= t.size()) return false;
    const char e = t[pos++];
    // 处理单字符转义。
    switch (e) {
      case '"': out.push_back('"'); break;
      case '\\': out.push_back('\\'); break;
      case '/': out.push_back('/'); break;
      case 'b': out.push_back('\b'); break;
      case 'f': out.push_back('\f'); break;
      case 'n': out.push_back('\n'); break;
      case 'r': out.push_back('\r'); break;
      case 't': out.push_back('\t'); break;
      // \uXXXX：读 4 位码元并处理代理对后编码为 UTF-8。
      case 'u': {
        unsigned int cp = 0;
        if (!ParseHex4(t, pos, cp)) return false;
        // 高代理 D800..DBFF 必须紧跟低代理转义 \uDC00..DFFF。
        if (cp >= 0xD800 && cp <= 0xDBFF) {
          if (pos + 2 > t.size() || t[pos] != '\\' || t[pos + 1] != 'u') return false;
          pos += 2;
          unsigned int lo = 0;
          if (!ParseHex4(t, pos, lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
          // 合并代理对为补充平面码点。
          cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
        // 孤立低代理非法。
        } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
        AppendUtf8(out, cp);
        break;
      }
      // 其余转义字符非法。
      default: return false;
    }
  }
  // 到文本末尾仍未闭合。
  return false;
}
```

条件：见卡头前提；本段另需配置文件路径符合 D02 path 约束（UTF-8、≤260 字符），显式指定时必须可读。
检测/噪声：打开并读取本地配置文件属于本机文件访问，可被文件审计或 EDR 文件读取遥测记录；不创建进程、不写磁盘。

### 5. rgcard.cpp：扁平 JSON 解析与整数/十六进制校验

本段实现 `ParseFlatJson`、`ParseU32Decimal` 与 `ParseHexU32`：只接受顶层扁平对象（值为 JSON 字符串或数字），拒绝 BOM、非 UTF-8、重复键、嵌套对象/数组、空文件、超 1 MiB 与尾随内容，语法错误统一抛 `CliError(3,"E_JSON",...)`；整数与十六进制校验用于区分来源后归 `E_ARG`(1) 或 `E_VERIFY`(3)。数字词法按 RFC 8259 接受小数与指数，但后续解析为 uint32 时因含非十进制字符失败，按字段类型/数值错误处理。

```cpp
// rgcard.cpp 第 5/13 段：扁平 JSON 对象解析与整数/十六进制校验
// FlatValue：扁平 JSON 字段的简化表示；kind 区分字符串与数字，text 保存解码文本或数字原文。
struct FlatValue {
  enum Kind { Str, Num } kind = Str;
  std::string text;
};

// ParseFlatJson：解析顶层扁平 JSON 对象并填充 out；只接受字符串与数字值。
// 失败分支：空文件、超 1 MiB、BOM、非 UTF-8、顶层非对象、重复键、非法语法或尾随内容
// 抛 CliError(3,"E_JSON",...)；嵌套对象/数组因值首字符不是引号/数字而按 E_JSON 拒绝。
void ParseFlatJson(const std::string& t, std::map<std::string, FlatValue>& out) {
  // 空文件与 1 MiB 上限按 D02 归 E_JSON。
  if (t.empty()) throw CliError(3, "E_JSON", "empty config file");
  if (t.size() > kMaxConfigBytes) throw CliError(3, "E_JSON", "config exceeds 1 MiB");
  // 显式检查 UTF-8 BOM（EF BB BF）并做全量 UTF-8 校验。
  if (t.size() >= 3 && static_cast<unsigned char>(t[0]) == 0xEF &&
      static_cast<unsigned char>(t[1]) == 0xBB &&
      static_cast<unsigned char>(t[2]) == 0xBF) throw CliError(3, "E_JSON", "BOM in config");
  if (!ValidUtf8(t)) throw CliError(3, "E_JSON", "invalid UTF-8 in config");
  // 局部 lambda：跳过 RFC 8259 的四种空白。
  auto skip_ws = [&](size_t& p) {
    while (p < t.size() && (t[p] == ' ' || t[p] == '\t' || t[p] == '\r' || t[p] == '\n')) ++p;
  };
  size_t p = 0;
  skip_ws(p);
  // 顶层必须是对象。
  if (p >= t.size() || t[p] != '{') throw CliError(3, "E_JSON", "top-level JSON must be object");
  ++p;
  skip_ws(p);
  // 空对象 {} 合法，但结束后不能有尾随内容。
  if (p < t.size() && t[p] == '}') {
    ++p;
    skip_ws(p);
    if (p != t.size()) throw CliError(3, "E_JSON", "trailing content after JSON value");
    return;
  }
  for (;;) {
    // 键必须是 JSON 字符串，后接冒号。
    skip_ws(p);
    std::string key;
    if (!ParseJsonString(t, p, key)) throw CliError(3, "E_JSON", "expected object key");
    skip_ws(p);
    if (p >= t.size() || t[p] != ':') throw CliError(3, "E_JSON", "expected ':'");
    ++p;
    skip_ws(p);
    if (p >= t.size()) throw CliError(3, "E_JSON", "unexpected end of JSON");
    // 值只接受字符串与数字，嵌套对象/数组/布尔/null 不属本卡扁平配置。
    FlatValue fv;
    if (t[p] == '"') {
      // 字符串值：解码转义并标记 Str。
      fv.kind = FlatValue::Str;
      if (!ParseJsonString(t, p, fv.text)) throw CliError(3, "E_JSON", "invalid JSON string");
    } else if (t[p] == '-' || (t[p] >= '0' && t[p] <= '9')) {
      // 数字值：按 RFC 8259 校验完整词法后保存原文，类型校验留给 MergeConfig。
      fv.kind = FlatValue::Num;
      const size_t start = p;
      if (t[p] == '-') ++p;
      if (p >= t.size() || t[p] < '0' || t[p] > '9') throw CliError(3, "E_JSON", "invalid number");
      // 整数部分禁止前导零：0 之后不能再跟数字，1-9 开头可跟任意位。
      if (t[p] == '0') ++p;
      else while (p < t.size() && t[p] >= '0' && t[p] <= '9') ++p;
      // 可选小数部分：小数点后至少一位数字。
      if (p < t.size() && t[p] == '.') {
        ++p;
        if (p >= t.size() || t[p] < '0' || t[p] > '9') throw CliError(3, "E_JSON", "invalid fraction");
        while (p < t.size() && t[p] >= '0' && t[p] <= '9') ++p;
      }
      // 可选指数部分：e/E 后可带正负号，但必须至少一位数字。
      if (p < t.size() && (t[p] == 'e' || t[p] == 'E')) {
        ++p;
        if (p < t.size() && (t[p] == '+' || t[p] == '-')) ++p;
        if (p >= t.size() || t[p] < '0' || t[p] > '9') throw CliError(3, "E_JSON", "invalid exponent");
        while (p < t.size() && t[p] >= '0' && t[p] <= '9') ++p;
      }
      fv.text = t.substr(start, p - start);
    } else {
      // 布尔、null、数组、嵌套对象与非法 token 均按 E_JSON 拒绝。
      throw CliError(3, "E_JSON", "unsupported JSON value type");
    }
    // 同一对象内重复键按 E_JSON 拒绝。
    if (!out.emplace(key, std::move(fv)).second) throw CliError(3, "E_JSON", "duplicate JSON key");
    skip_ws(p);
    // 成员之间只接受逗号或右花括号，文本提前结束则拒绝。
    if (p >= t.size()) throw CliError(3, "E_JSON", "unterminated object");
    if (t[p] == ',') { ++p; continue; }
    if (t[p] == '}') { ++p; break; }
    throw CliError(3, "E_JSON", "expected ',' or '}'");
  }
  // 对象结束后只允许空白，其余视为尾随内容。
  skip_ws(p);
  if (p != t.size()) throw CliError(3, "E_JSON", "trailing content after JSON value");
}

// ParseU32Decimal：把纯十进制字符串解析为 uint32_t；成功返回 true 并写入 out。
// 空串、超过 10 位、含非数字或超过 0xFFFFFFFF 返回 false。
bool ParseU32Decimal(const std::string& s, uint32_t& out) {
  // 长度上限 10 位（0xFFFFFFFF 共 10 位十进制）。
  if (s.empty() || s.size() > 10) return false;
  uint64_t v = 0;
  // 逐位校验纯十进制数字并用 64 位累加检测 32 位溢出。
  for (char c : s) {
    if (c < '0' || c > '9') return false;
    v = v * 10 + static_cast<uint64_t>(c - '0');
    if (v > 0xFFFFFFFFULL) return false;
  }
  out = static_cast<uint32_t>(v);
  return true;
}

// ParseHexU32：解析 "0x"/"0X" 前缀的 32 位十六进制 RVA；成功返回 true 并写入 out。
// 前缀缺失、长度为 0、超过 8 位或含非十六进制字符返回 false。
bool ParseHexU32(const std::string& s, uint32_t& out) {
  // 必须带 0x 前缀且后面有 1..8 位十六进制数字。
  if (s.size() < 3 || s[0] != '0' || (s[1] != 'x' && s[1] != 'X')) return false;
  if (s.size() > 10) return false;
  uint32_t v = 0;
  // 逐位左移 4 位并拼入十六进制值。
  for (size_t i = 2; i < s.size(); ++i) {
    const char c = s[i];
    v <<= 4;
    if (c >= '0' && c <= '9') v |= static_cast<uint32_t>(c - '0');
    else if (c >= 'a' && c <= 'f') v |= static_cast<uint32_t>(c - 'a' + 10);
    else if (c >= 'A' && c <= 'F') v |= static_cast<uint32_t>(c - 'A' + 10);
    else return false;
  }
  out = v;
  return true;
}
```

条件：见卡头前提；本段另需输入文本已由 `ReadTextFileUtf8` 限制在 1 MiB 内。
检测/噪声：无独立行为，随主流程（四层配置合并）触发；内存解析不产生文件、进程或网络事件。

### 6. rgcard.cpp：Config 结构与命令行解析

本段定义 `Config`、用法文本 `kUsage` 与 `ParseArgs`：解析 `wmain` 的宽字符命令行（`--help`、`--selftest`、`--config`、`--log-level`、`--function`、`--ssn`、`--gate`），把参数转为 UTF-8 并标记来源；`--ssn` 在命令行层即校验为 uint16，`--gate` 的十六进制格式留到合并阶段统一校验。未知参数、缺值或非 UTF-16 参数抛 `E_ARG`(1)；`--config` 未显式给出时按 `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 决定入口，环境变量非空即标记为显式路径。

```cpp
// rgcard.cpp 第 6/13 段：Config 结构与命令行解析
// Config：四层配置合并后的运行选项；cli_* 标记来源以决定命令行是否覆盖下层，
// config_explicit 决定默认配置缺失时跳过文件层还是报 E_ARG，selftest/help 为只读自检与用法开关。
struct Config {
  std::string config_file = CSKF_CONFIG_DEFAULT;          // 配置入口路径
  bool config_explicit = false;                           // 显式 --config 或 CSKF_CONFIG 来源
  std::string log_level = CSKF_LOG_LEVEL_DEFAULT;         // <LOG_LEVEL>
  std::string nt_function_name = CSKF_NT_FUNCTION_NAME_DEFAULT;  // <NT_FUNCTION_NAME>
  uint32_t ssn = CSKF_SSN_DEFAULT;                        // <SSN>，0 表示自动解析不核对
  std::string recycled_gate = CSKF_RECYCLED_GATE_DEFAULT; // <RECYCLED_GATE> RVA，空串表示自动定位
  bool cli_log_level = false;                             // 以下 cli_* 标记命令行走过对应选项
  bool cli_function = false;
  bool cli_ssn = false;
  bool cli_gate = false;
  bool selftest = false;                                  // --selftest 只读模式
  bool help = false;                                      // --help 打印用法退出 0
};

// kUsage：--help 打印的一行用法说明，只列本卡使用的选项。
const char* kUsage =
    "rgcard [--config <file>] [--log-level DEBUG|INFO|WARN|ERROR]\n"
    "       [--function NtClose|NtQueryInformationProcess] [--ssn <uint16>]\n"
    "       [--gate <0xRVA>] [--selftest] [--help]\n";

// ParseArgs：解析 wmain 的宽字符参数并填充 Config；输入 argc/argv，返回 Config。
// 失败分支：未知参数、选项缺值、参数非有效 UTF-16 或 --ssn 非 uint16 抛 CliError(1,"E_ARG",...)；
// 同时按 --config > CSKF_CONFIG > 编译默认确定配置入口，环境变量非空视为显式来源。
Config ParseArgs(int argc, wchar_t** argv) {
  // 以编译期默认宏初始化 Config。
  Config cfg;
  // 从第一个用户参数开始扫描。
  for (int i = 1; i < argc; ++i) {
    // 保留参数 UTF-8 副本便于比较与错误信息截断。
    std::string a;
    if (!WideToUtf8(argv[i], a)) throw CliError(1, "E_ARG", "argument is not valid UTF-16");
    // --help/-h：仅置位，由 Run 打印用法后退出 0。
    if (a == "--help" || a == "-h") { cfg.help = true; }
    // --selftest：仅置位，由 Run 走只读自检流程。
    else if (a == "--selftest") { cfg.selftest = true; }
    // 五个带值选项统一检查是否缺值。
    else if (a == "--config" || a == "--log-level" || a == "--function" ||
             a == "--ssn" || a == "--gate") {
      // 缺值时按 E_ARG(1) 拒绝，错误信息含选项名。
      if (i + 1 >= argc) throw CliError(1, "E_ARG", "option " + a + " requires a value");
      // 前移下标取出选项值并转为 UTF-8。
      std::string v;
      if (!WideToUtf8(argv[++i], v)) throw CliError(1, "E_ARG", "option value is not valid UTF-16");
      // 按选项写入字段并标记命令行来源（最高优先级）。
      if (a == "--config") { cfg.config_file = v; cfg.config_explicit = true; }
      else if (a == "--log-level") { cfg.log_level = v; cfg.cli_log_level = true; }
      else if (a == "--function") { cfg.nt_function_name = v; cfg.cli_function = true; }
      else if (a == "--ssn") {
        // --ssn 只接受十进制 uint16（0 表示自动），非法立即 E_ARG(1)。
        uint32_t x = 0;
        if (!ParseU32Decimal(v, x) || x > 0xFFFFu) throw CliError(1, "E_ARG", "--ssn must be uint16");
        cfg.ssn = x;
        cfg.cli_ssn = true;
      } else { cfg.recycled_gate = v; cfg.cli_gate = true; }
    // 其余参数按未知参数拒绝，错误信息截断到 64 字符防日志膨胀。
    } else {
      throw CliError(1, "E_ARG", "unknown argument: " + a.substr(0, 64));
    }
  }
  // 配置入口路径优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT。
  if (!cfg.config_explicit) {
    const std::string env_cfg = EnvOrEmpty(L"CSKF_CONFIG");
    if (!env_cfg.empty()) {
      // 环境变量非空即视为显式路径，缺失时按 E_ARG 拒绝。
      cfg.config_file = env_cfg;
      cfg.config_explicit = true;
    } else {
      // 都未提供时回退编译期默认路径，不存在时跳过文件层。
      cfg.config_file = CSKF_CONFIG_DEFAULT;
    }
  }
  // 返回命令行层配置，文件/环境/JSON 层留待 MergeConfig 合并。
  return cfg;
}
```

条件：见卡头前提；本段另需按 D02 优先级提供命令行参数或 `CSKF_CONFIG` 环境变量；`--config`/`CSKF_CONFIG` 显式路径必须存在且可读。
检测/噪声：读取环境变量与命令行属于本机操作；未知参数在打开 ntdll 前即拒绝，不产生系统事件。

### 7. rgcard.cpp：四层配置合并与校验

本段实现 `MergeConfig`：读取可选的扁平 JSON 并检查字段类型（类型不符 `E_VERIFY`），按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并 `log_level`、`nt_function_name`、`ssn`、`recycled_gate`，随后校验枚举、函数白名单、`ssn` 范围与 `recycled_gate` 的 `0x` 十六进制格式（失败 `E_ARG`）。未知 JSON 字段只记一次计数告警；成功时更新 `Logger::threshold` 并输出 `config.loaded` 摘要，不回显配置原文。

```cpp
// rgcard.cpp 第 7/13 段：四层配置合并与校验
// MergeConfig：按 D02 第 3.2 节合并配置并校验；输入/输出 cfg 与 log，无返回值。
// 失败分支：JSON 语法/编码问题 E_JSON(3)，字段类型不符或 env/json 的 ssn 非数字 E_VERIFY(3)，
// 枚举/白名单/范围/RVA 格式错误 E_ARG(1)；成功更新 log.threshold 并写 config.loaded。
void MergeConfig(Config& cfg, Logger& log) {
  // 读取配置文件；默认路径不存在时 has_file=false，跳过 JSON 层。
  std::string text;
  const bool has_file = ReadTextFileUtf8(cfg.config_file, cfg.config_explicit, text);
  // 解析为扁平键值表；语法、BOM、UTF-8、重复键、嵌套与大小问题在此抛 E_JSON(3)。
  std::map<std::string, FlatValue> kv;
  if (has_file) ParseFlatJson(text, kv);
  // 字段类型检查：字符串字段必须为 Str，ssn 必须为 Num，否则 E_VERIFY(3)。
  auto need_kind = [&](const char* key, FlatValue::Kind k) {
    auto it = kv.find(key);
    if (it != kv.end() && it->second.kind != k)
      throw CliError(3, "E_VERIFY", std::string("JSON field type mismatch: ") + key);
  };
  need_kind("log_level", FlatValue::Str);
  need_kind("nt_function_name", FlatValue::Str);
  need_kind("ssn", FlatValue::Num);
  need_kind("recycled_gate", FlatValue::Str);
  // log_level 合并：命令行已设则保持，否则环境变量 > JSON > 编译默认。
  if (!cfg.cli_log_level) {
    cfg.log_level = EnvOrDefault(L"CSKF_LOG_LEVEL",
        kv.count("log_level") ? kv["log_level"].text : std::string(CSKF_LOG_LEVEL_DEFAULT));
  }
  // 先更新日志阈值并校验枚举，使后续告警与错误按最终级别过滤。
  log.threshold = Logger::LevelOf(cfg.log_level);
  if (log.threshold < 0) throw CliError(1, "E_ARG", "invalid log_level enum");
  // 未知字段只记一次计数 WARN，不打印字段名与值。
  size_t unknown = 0;
  for (const auto& it : kv) {
    const std::string& k = it.first;
    if (k != "log_level" && k != "nt_function_name" && k != "ssn" && k != "recycled_gate") ++unknown;
  }
  if (unknown > 0) log.Emit("WARN", "config.unknown", 0, "unknown JSON fields ignored (count only)");
  // nt_function_name 合并：命令行 > 环境变量 > JSON > 编译默认。
  if (!cfg.cli_function) {
    cfg.nt_function_name = EnvOrDefault(L"CSKF_NT_FUNCTION_NAME",
        kv.count("nt_function_name") ? kv["nt_function_name"].text
                                     : std::string(CSKF_NT_FUNCTION_NAME_DEFAULT));
  }
  // ssn 合并：命令行已在 ParseArgs 校验，env/json 解析失败或越界归 E_VERIFY(3)。
  if (!cfg.cli_ssn) {
    std::string raw = EnvOrEmpty(L"CSKF_SSN");
    bool present = !raw.empty();
    if (!present && kv.count("ssn")) { raw = kv["ssn"].text; present = true; }
    if (present) {
      uint32_t x = 0;
      if (!ParseU32Decimal(raw, x) || x > 0xFFFFu)
        throw CliError(3, "E_VERIFY", "ssn parse or range failure from env/json");
      cfg.ssn = x;
    } else {
      cfg.ssn = CSKF_SSN_DEFAULT;
    }
  }
  // recycled_gate 合并：空串表示自动定位，非空字符串稍后校验 RVA 格式。
  if (!cfg.cli_gate) {
    cfg.recycled_gate = EnvOrDefault(L"CSKF_RECYCLED_GATE",
        kv.count("recycled_gate") ? kv["recycled_gate"].text
                                  : std::string(CSKF_RECYCLED_GATE_DEFAULT));
  }
  // 目标函数白名单：只允许两个非破坏性演示 API，避免原型不匹配误调其他服务。
  if (cfg.nt_function_name != "NtClose" && cfg.nt_function_name != "NtQueryInformationProcess")
    throw CliError(1, "E_ARG", "nt_function_name must be NtClose or NtQueryInformationProcess");
  // ssn 必须落在 uint16 范围（0 表示自动解析）。
  if (cfg.ssn > 0xFFFFu) throw CliError(1, "E_ARG", "ssn out of uint16 range");
  // recycled_gate 非空时须为 0x 前缀的 32 位十六进制 RVA。
  if (!cfg.recycled_gate.empty()) {
    uint32_t g = 0;
    if (!ParseHexU32(cfg.recycled_gate, g))
      throw CliError(1, "E_ARG", "recycled_gate must be 0x-prefixed 32-bit hex RVA");
  }
  // 配置摘要：只记日志级别、目标名与占位符的 auto/期望值，不打印配置原文。
  log.Emit("INFO", "config.loaded", 0,
           "config loaded: log_level=" + cfg.log_level + " target=" + cfg.nt_function_name +
               " ssn=" + (cfg.ssn ? std::to_string(cfg.ssn) : std::string("auto")) +
               " gate=" + (cfg.recycled_gate.empty() ? std::string("auto") : cfg.recycled_gate) +
               " selftest=" + (cfg.selftest ? "1" : "0"));
}
```

条件：见卡头前提；本段另需按 D02 优先级提供命令行/`CSKF_*` 环境变量/JSON 配置；`nt_function_name` 限定 `NtClose`/`NtQueryInformationProcess`，`recycled_gate` 非空时须为 `0x` 十六进制。
检测/噪声：读取配置与环境变量属于本机操作，不产生目标侧改动；`config.unknown` 只记计数，`config.loaded` 不回显配置原文与绝对地址。

### 8. rgcard.cpp：ntdll 模块校验、只读映像视图与 PE 导出目录检查

本段定义 `ExportRec` 与 `NtdllView`，实现 `ReadImage`（按 `SizeOfImage` 取只读指针）、`IsExecRva`（检查可执行节范围）与 `LoadNtdll`：用 `GetModuleHandleW(L"ntdll.dll")` 取基址，校验路径以 `\system32\ntdll.dll` 结尾、内存类型为 `MEM_IMAGE` 且 `AllocationBase` 等于模块基址，再校验 DOS/NT 头、AMD64 PE32+、节表、导出目录与三张导出表范围。任何结构性不符抛 `E_VERIFY`(3)，模块未加载抛 `E_INTERNAL`(2)；全程只读，不调用 `VirtualProtect` 也不改任何页。

```cpp
// rgcard.cpp 第 8/13 段：ntdll 模块校验、只读映像视图与 PE 导出目录检查
// ExportRec：单条导出记录；name 为 ASCII 导出名，rva 为相对 ntdll 基址的 RVA。
struct ExportRec {
  std::string name;
  DWORD rva = 0;
};

// NtdllView：ntdll 内存映像的只读视图与导出/桩元数据。
// exports 保存全部有效导出；name_to_rva 精确名称查找；rva_to_name 供别名核对；
// stub_rvas 为排序去重后的 Nt*/Zw* 桩候选，stub_set 供邻居候选 O(log n) 判定。
struct NtdllView {
  uintptr_t base = 0;                        // ntdll 模块基址（绝对地址仅存内存，不写日志）
  size_t image_size = 0;                     // OptionalHeader.SizeOfImage，RVA 合法上界
  const IMAGE_NT_HEADERS64* nt = nullptr;    // 已校验的 NT 头
  const IMAGE_SECTION_HEADER* sections = nullptr;  // 节表起点
  WORD num_sections = 0;                     // 节表数量
  DWORD export_rva = 0, export_size = 0;     // 导出目录 RVA 与大小（用于跳过转发导出）
  const IMAGE_EXPORT_DIRECTORY* exp = nullptr;  // 导出目录指针
  std::vector<ExportRec> exports;            // 全部按名称导出的有效记录
  std::map<std::string, DWORD> name_to_rva;  // 精确名称到 RVA
  std::map<DWORD, std::string> rva_to_name;  // RVA 到名称，Nt*/Zw* 同址优先保留 Nt*
  std::vector<DWORD> stub_rvas;              // 排序去重后的桩候选 RVA
  std::set<DWORD> stub_set;                  // 桩候选集合，用于邻居扫描判定
  DWORD min_stub_rva = 0, max_stub_rva = 0;  // 最小/最大桩 RVA，限定邻居扫描上下界
};

// ReadImage：把 RVA 与长度换算为只读映像指针；输入 view/rva/len，返回 data 或 nullptr。
// rva==0、len==0 或 rva+len 超过 SizeOfImage 时返回 nullptr，使用 64 位加法防溢出。
const uint8_t* ReadImage(const NtdllView& v, DWORD rva, size_t len) {
  if (rva == 0 || len == 0) return nullptr;
  const uint64_t end = static_cast<uint64_t>(rva) + len;
  if (end > v.image_size) return nullptr;
  return reinterpret_cast<const uint8_t*>(v.base) + rva;
}

// IsExecRva：检查 [rva, rva+len) 是否完整落在某个 IMAGE_SCN_MEM_EXECUTE 节内。
// 输入 view/rva/len，返回 true 表示可执行且连续；用于限定桩/邻居读取不越出 .text。
bool IsExecRva(const NtdllView& v, DWORD rva, size_t len) {
  const uint64_t end = static_cast<uint64_t>(rva) + len;
  // 遍历节表，只看带 IMAGE_SCN_MEM_EXECUTE 的节。
  for (WORD i = 0; i < v.num_sections; ++i) {
    const IMAGE_SECTION_HEADER& s = v.sections[i];
    if ((s.Characteristics & IMAGE_SCN_MEM_EXECUTE) == 0) continue;
    // 节跨度取 VirtualSize 与 SizeOfRawData 的大者，与内存布局保持一致。
    const uint64_t span = s.VirtualSize > s.SizeOfRawData ? s.VirtualSize : s.SizeOfRawData;
    const uint64_t start = s.VirtualAddress;
    // 区间完整包含才返回 true。
    if (rva >= start && end <= start + span) return true;
  }
  return false;
}

// LoadNtdll：校验 ntdll 来源并解析 PE32+ 头、节表与导出目录，填充 view。
// 失败分支：模块缺失 E_INTERNAL(2)；路径非 System32、非 MEM_IMAGE、非 AMD64/PE32+、
// 导出表越界或数量异常均抛 CliError(3,"E_VERIFY",...)。
void LoadNtdll(NtdllView& v) {
  // 取当前进程已加载的 ntdll；不增加引用计数，不加载新模块。
  HMODULE mod = GetModuleHandleW(L"ntdll.dll");
  if (!mod) throw CliError(2, "E_INTERNAL", "ntdll.dll not loaded");
  // 读取完整模块路径；长度 0 或达到 MAX_PATH（可能截断）时拒绝。
  wchar_t dll_path[MAX_PATH]{};
  const DWORD n = GetModuleFileNameW(mod, dll_path, MAX_PATH);
  if (n == 0 || n >= MAX_PATH) throw CliError(3, "E_VERIFY", "ntdll path unavailable");
  // 转小写做不区分大小写的路径后缀比较。
  std::wstring lower(dll_path, n);
  std::transform(lower.begin(), lower.end(), lower.begin(),
                 [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); });
  const std::wstring suffix = L"\\system32\\ntdll.dll";
  // 仅接受 System32 下的 ntdll，拒绝 DLL 搜索顺序劫持或同目录伪 ntdll。
  if (lower.size() < suffix.size() ||
      lower.compare(lower.size() - suffix.size(), suffix.size(), suffix) != 0)
    throw CliError(3, "E_VERIFY", "ntdll is not loaded from System32");
  // 查询基址页属性，要求 MEM_IMAGE 且 AllocationBase 等于模块基址。
  MEMORY_BASIC_INFORMATION mbi{};
  if (VirtualQuery(reinterpret_cast<LPCVOID>(mod), &mbi, sizeof(mbi)) != sizeof(mbi) ||
      mbi.Type != MEM_IMAGE || mbi.AllocationBase != mod)
    throw CliError(3, "E_VERIFY", "ntdll base is not a MEM_IMAGE allocation");
  const uint8_t* p = reinterpret_cast<const uint8_t*>(mod);
  // DOS 头签名 MZ 与 e_lfanew 合理性检查（e_lfanew 需在 64 KiB 内且不为负）。
  if (p[0] != 'M' || p[1] != 'Z') throw CliError(3, "E_VERIFY", "invalid DOS magic");
  const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(p);
  if (dos->e_lfanew < static_cast<LONG>(sizeof(IMAGE_DOS_HEADER)) || dos->e_lfanew > 0x10000)
    throw CliError(3, "E_VERIFY", "invalid e_lfanew");
  // 读取 NT 头并校验 PE 签名、AMD64 机器类型与 PE32+ 魔数。
  const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(p + dos->e_lfanew);
  if (nt->Signature != IMAGE_NT_SIGNATURE ||
      nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
      nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
    throw CliError(3, "E_VERIFY", "ntdll is not PE32+ AMD64");
  // SizeOfImage 作为全部 RVA 换算的合法上界；拒绝 0 或超过 1 GiB 的异常值。
  const DWORD img = nt->OptionalHeader.SizeOfImage;
  if (img == 0 || img > 0x40000000u) throw CliError(3, "E_VERIFY", "invalid SizeOfImage");
  // 保存已校验的基址、映像大小、NT 头与节数量。
  v.base = reinterpret_cast<uintptr_t>(mod);
  v.nt = nt;
  v.image_size = img;
  v.num_sections = nt->FileHeader.NumberOfSections;
  // 节表紧随 NT 头，整体须落在 SizeOfImage 内。
  const uint64_t sec_off = static_cast<uint64_t>(dos->e_lfanew) + sizeof(IMAGE_NT_HEADERS64);
  if (sec_off + static_cast<uint64_t>(v.num_sections) * sizeof(IMAGE_SECTION_HEADER) > img)
    throw CliError(3, "E_VERIFY", "section table out of bounds");
  v.sections = reinterpret_cast<const IMAGE_SECTION_HEADER*>(p + sec_off);
  // 数据目录数量须覆盖导出目录项。
  if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT)
    throw CliError(3, "E_VERIFY", "no export data directory");
  // 取导出数据目录（RVA 与大小），要求非空且至少容纳 IMAGE_EXPORT_DIRECTORY。
  const IMAGE_DATA_DIRECTORY& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
  if (dir.VirtualAddress == 0 || dir.Size < sizeof(IMAGE_EXPORT_DIRECTORY))
    throw CliError(3, "E_VERIFY", "empty export directory");
  // 记录导出目录范围（用于识别转发导出），并换算导出目录指针。
  v.export_rva = dir.VirtualAddress;
  v.export_size = dir.Size;
  v.exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(
      ReadImage(v, v.export_rva, sizeof(IMAGE_EXPORT_DIRECTORY)));
  if (!v.exp) throw CliError(3, "E_VERIFY", "export directory RVA invalid");
  // 导出数量上限防止畸形 PE 触发超长循环；名称数不得超过函数数。
  if (v.exp->NumberOfFunctions == 0 || v.exp->NumberOfFunctions > 65536 ||
      v.exp->NumberOfNames > v.exp->NumberOfFunctions)
    throw CliError(3, "E_VERIFY", "implausible export counts");
  // 三张导出表（函数地址、名称、名称下标）须连续可读并落在映像内。
  const DWORD nf = v.exp->NumberOfFunctions;
  const DWORD nn = v.exp->NumberOfNames;
  if (!ReadImage(v, v.exp->AddressOfFunctions, static_cast<size_t>(nf) * 4) ||
      !ReadImage(v, v.exp->AddressOfNames, static_cast<size_t>(nn) * 4) ||
      !ReadImage(v, v.exp->AddressOfNameOrdinals, static_cast<size_t>(nn) * 2))
    throw CliError(3, "E_VERIFY", "export lookup tables out of bounds");
}
```

条件：见卡头前提；本段另需 `ntdll.dll` 位于 `System32`、由系统映像加载（`MEM_IMAGE`）且为原生 AMD64 PE32+；本段只读内存，不修改 ntdll。
检测/噪声：`GetModuleHandleW`/`GetModuleFileNameW`/`VirtualQuery` 为只读查询，不产生跨进程事件或内存保护变化；读取本地 ntdll 映像本身不触发 EDR 告警，后续哈希扫描与 `syscall` 调用才形成可观测行为。

### 9. rgcard.cpp：导出表解析、djb2 哈希匹配与桩候选集合

本段实现 `ReadAsciiName`、`IsStubCandidateName`、`Djb2`、`ParseExports` 与 `FindExportByHash`。`ParseExports` 遍历导出名称表，用 `AddressOfNameOrdinals[i]` 作 `AddressOfFunctions` 下标取函数 RVA，跳过空槽与落在导出目录内的转发导出，并构造排序去重后的 `Nt*`/`Zw*` 桩候选集合（过滤 `Ntdll*` 与 `NtGetTickCount`）。`FindExportByHash` 以 `djb2(name) ^ 0x41424344` 匹配 `<NT_FUNCTION_NAME>`，命中后再做精确名称比较排除 64 位哈希碰撞；导出表结构异常或没有任何桩候选抛 `E_VERIFY`(3)。

```cpp
// rgcard.cpp 第 9/13 段：导出表解析、djb2 哈希匹配与桩候选集合
// ReadAsciiName：从 rva 起读取 1..256 字节可打印 ASCII 导出名；不可读、空名、未 NUL 终止或含非法字符返回空串。
std::string ReadAsciiName(const NtdllView& v, DWORD rva) {
  // 先确认起始字节可读，再计算可用长度（受映像上界与 256 字节上限约束）。
  const uint8_t* p = ReadImage(v, rva, 1);
  if (!p) return "";
  size_t avail = v.image_size - static_cast<size_t>(rva);
  if (avail > 256) avail = 256;
  // 扫描到 NUL 终止符或可用末尾，只接受 0x20..0x7E 可打印 ASCII。
  size_t i = 0;
  while (i < avail && p[i] != 0) {
    if (p[i] < 0x20 || p[i] > 0x7E) return "";
    ++i;
  }
  // 空名或未在可用范围内终止视为非法名称，由 ParseExports 跳过。
  if (i == 0 || i == avail) return "";
  return std::string(reinterpret_cast<const char*>(p), i);
}

// IsStubCandidateName：判断导出名是否属于 ntdll 系统调用桩候选。
// 接受 Zw* 与 Nt*，排除 Ntdll* 与 NtGetTickCount 这类不占服务表的导出。
bool IsStubCandidateName(const std::string& n) {
  // Zw* 前缀直接接受。
  if (n.compare(0, 2, "Zw") == 0) return true;
  // 非 Nt* 或 Ntdll* 前缀拒绝。
  if (n.compare(0, 2, "Nt") != 0 || n.compare(0, 5, "Ntdll") == 0) return false;
  // 排除纯用户态导出的 NtGetTickCount。
  return n != "NtGetTickCount";
}

// Djb2：Hell's Gate/RecycledGate 的 djb2 变体，初值 0x7734773477347734；
// 输入 NUL 结尾 ASCII 名，返回 64 位哈希；无失败分支。
uint64_t Djb2(const char* s) {
  uint64_t h = kDjb2Seed;
  // h = h * 33 + c，按无符号字节推进到字符串末尾。
  for (; *s; ++s) h = (h << 5) + h + static_cast<unsigned char>(*s);
  return h;
}

// ParseExports：填充 NtdllView 的导出表与桩候选集合；输入/输出 v。
// 跳过非法名称、越界下标、空槽（rva==0）与转发导出（rva 落在导出目录范围）；
// 无任何 Nt*/Zw* 候选时抛 CliError(3,"E_VERIFY",...)。
void ParseExports(NtdllView& v) {
  // 取导出目录引用与三张表指针（LoadNtdll 已校验范围）。
  const IMAGE_EXPORT_DIRECTORY& e = *v.exp;
  const DWORD* funcs = reinterpret_cast<const DWORD*>(
      ReadImage(v, e.AddressOfFunctions, static_cast<size_t>(e.NumberOfFunctions) * 4));
  const DWORD* names = reinterpret_cast<const DWORD*>(
      ReadImage(v, e.AddressOfNames, static_cast<size_t>(e.NumberOfNames) * 4));
  const WORD* ords = reinterpret_cast<const WORD*>(
      ReadImage(v, e.AddressOfNameOrdinals, static_cast<size_t>(e.NumberOfNames) * 2));
  if (!funcs || !names || !ords) throw CliError(3, "E_VERIFY", "export table pointer invalid");
  // 逐名称项处理。
  for (DWORD i = 0; i < e.NumberOfNames; ++i) {
    // 读取并校验 ASCII 导出名；AddressOfNameOrdinals[i] 是函数表下标而非导出序号。
    const std::string name = ReadAsciiName(v, names[i]);
    const WORD ord = ords[i];
    // 非法名称或下标越界则跳过。
    if (name.empty() || ord >= e.NumberOfFunctions) continue;
    // 从 AddressOfFunctions[ord] 取函数 RVA。
    const DWORD rva = funcs[ord];
    // 0 为空槽；落在导出目录区间内的 RVA 是转发字符串（Forwarder），不是 syscall 桩。
    if (rva == 0 || (rva >= v.export_rva && rva < v.export_rva + v.export_size)) continue;
    // 记录有效导出并写入精确名称表。
    v.exports.push_back({name, rva});
    v.name_to_rva.emplace(name, rva);
    // Nt*/Zw* 别名共享 RVA；反向名称表优先保留 Nt* 名称，不影响地址集合。
    auto it = v.rva_to_name.find(rva);
    if (it == v.rva_to_name.end() ||
        (it->second.compare(0, 2, "Zw") == 0 && name.compare(0, 2, "Nt") == 0))
      v.rva_to_name[rva] = name;
  }
  // 收集系统调用桩候选 RVA，按升序排序并去重 Nt*/Zw* 同址别名。
  for (const auto& rec : v.exports) {
    if (IsStubCandidateName(rec.name)) v.stub_rvas.push_back(rec.rva);
  }
  std::sort(v.stub_rvas.begin(), v.stub_rvas.end());
  v.stub_rvas.erase(std::unique(v.stub_rvas.begin(), v.stub_rvas.end()), v.stub_rvas.end());
  // 写入集合与最小/最大 RVA，限定 Halo's Gate 邻居扫描范围。
  for (DWORD r : v.stub_rvas) v.stub_set.insert(r);
  if (v.stub_rvas.empty()) throw CliError(3, "E_VERIFY", "no Nt*/Zw* stub candidates in ntdll");
  v.min_stub_rva = v.stub_rvas.front();
  v.max_stub_rva = v.stub_rvas.back();
}

// FindExportByHash：按 djb2(name)^0x41424344 在导出表中匹配目标名；输入 view 与目标名，返回 RVA。
// 哈希命中后再做一次精确名称比较以排除 64 位哈希碰撞；未找到返回 0。
DWORD FindExportByHash(const NtdllView& v, const std::string& name) {
  // 计算目标哈希（含异或密钥）；密钥只用于隐藏字符串，不构成安全校验。
  const uint64_t want = Djb2(name.c_str()) ^ kHashXorKey;
  // 遍历代表；先比对哈希，命中后再精确比较名称，碰撞时不返回错误项。
  for (const auto& rec : v.exports) {
    if ((Djb2(rec.name.c_str()) ^ kHashXorKey) != want) continue;
    if (rec.name == name) return rec.rva;
    // 哈希碰撞但名称不同：继续查找下一个同哈希项。
  }
  return 0;
}
```

条件：见卡头前提；本段另需输入 `NtdllView` 已由 `LoadNtdll` 校验 PE32+ 与导出表范围；目标名须在 `nt_function_name` 白名单内。
检测/噪声：遍历导出表与名称字符串属于纯内存计算，不产生独立系统事件；非 ntdll 模块若含大量 `djb2`/`0x7734773477347734` 常量可被内存/静态扫描作为线索，见「对应检测观测」。

### 10. rgcard.cpp：桩模式匹配与 Hell's Gate / Halo's Gate SSN 解析

本段实现 `MatchMovEax`、`ProbeStub` 与 `ResolveTarget`：目标桩前 32 字节出现 `4C 8B D1 B8 <lo> <hi> 00 00` 且高 2 字节为 0 时按 Hell's Gate 读 SSN；遇 `E9` 或入口 `FF 25` 判为被 hook，按 Halo's Gate 以 `±0x20×1..500` 扫描已导出、位于可执行节内的干净邻居桩，用有符号 64 位加减推算 SSN（高地址邻居 `+idx`、低地址邻居 `-idx`），覆盖 Tartarus Gate 的 `mov eax` 位置被 `E9` 覆盖情形。全部候选被 hook 或找不到干净邻居时记 `ssn.reject` 并抛 `E_VERIFY`(3)；排序基线下标只作 `WARN` 级交叉核对。

```cpp
// rgcard.cpp 第 10/13 段：桩模式匹配与 Hell's Gate / Halo's Gate SSN 解析
// StubState：目标/邻居桩的入口判定结果；Clean 可读 SSN，Hooked 入口被跳转覆盖，Unknown 未见模式与 E9。
enum class StubState { Clean, Hooked, Unknown };
// StubProbe：一次入口探测的结果；offset 为命中模式或遇到 E9/C3 的字节偏移。
struct StubProbe {
  StubState state = StubState::Unknown;
  DWORD ssn = 0;
  size_t offset = 0;
};
// Resolution：RecycledGate 解析结果；gate_stub_rva 是最终选定用于取 gate 的桩（目标或邻居），
// gate_rva 是其中 0F 05 C3 的 RVA，neighbor/direction/steps 记录是否借用邻居及方向步数。
struct Resolution {
  DWORD ssn = 0;
  DWORD gate_stub_rva = 0;
  DWORD gate_rva = 0;
  size_t gate_offset = 0;
  bool neighbor = false;
  int direction = 0;
  DWORD steps = 0;
};

// MatchMovEax：检查 p[0..7] 是否为 4C 8B D1 B8 <lo> <hi> 00 00 并取 SSN。
// avail 为可读字节数；匹配且高 2 字节为 0、SSN 在 1..0xFFFF 时返回 true 并写入 ssn。
bool MatchMovEax(const uint8_t* p, size_t avail, DWORD& ssn) {
  if (avail < 8) return false;
  // 4C 8B D1 = mov r10, rcx（syscall 会破坏 rcx，参数 1 需转存 r10）；B8 = mov eax, imm32。
  if (p[0] != 0x4C || p[1] != 0x8B || p[2] != 0xD1 || p[3] != 0xB8) return false;
  // 立即数高 2 字节必须为 00 00。
  if (p[6] != 0 || p[7] != 0) return false;
  // 低 2 字节按小端拼出 16 位 SSN；0 与超过 0xFFFF 均判失配。
  const DWORD val = static_cast<DWORD>(p[4]) | (static_cast<DWORD>(p[5]) << 8);
  if (val == 0 || val > 0xFFFFu) return false;
  ssn = val;
  return true;
}

// ProbeStub：在桩前 32 字节内按 RecycledGate/Tartarus Gate 逻辑判定入口。
// 输入 view 与桩 RVA，返回 StubProbe；入口 FF 25 或扫描中遇到 E9 判为 Hooked，
// 先遇到 C3 或 32 字节内未见模式判为 Unknown，匹配 4C 8B D1 B8 判为 Clean。
StubProbe ProbeStub(const NtdllView& v, DWORD rva) {
  // 取桩前 32 字节；越界视为不可判定。
  const uint8_t* p = ReadImage(v, rva, kStubScanBytes);
  if (!p) return {StubState::Unknown, 0, 0};
  // FF 25（jmp qword ptr [rip+...]）是常见的间接跳转入口 hook 形态。
  if (p[0] == 0xFF && p[1] == 0x25) return {StubState::Hooked, 0, 0};
  // 逐字节扫描：E9 即近相对 jmp（入口或 mov eax 位置被覆盖），Tartarus Gate 亦据此转邻居分支。
  for (size_t i = 0; i < kStubScanBytes; ++i) {
    if (p[i] == 0xE9) return {StubState::Hooked, 0, i};
    // 先遇到 ret，说明已越过桩头而未找到 mov eax, imm32，判为 Unknown。
    if (p[i] == 0xC3) return {StubState::Unknown, 0, i};
    // 在剩余至少 8 字节时尝试匹配完整桩模式。
    if (i + 8 <= kStubScanBytes) {
      DWORD s = 0;
      if (MatchMovEax(p + i, kStubScanBytes - i, s)) return {StubState::Clean, s, i};
    }
  }
  // 32 字节内既无模式也无 E9/C3，按 Unknown 处理（可能为更长 hook 或异常布局）。
  return {StubState::Unknown, 0, 0};
}

// ResolveTarget：解析目标桩的 SSN 与可借用 gate 桩；输入 view、目标 RVA 与日志器，返回 Resolution。
// 目标桩 Clean 时直接读 SSN 且 gate 取目标桩；Hooked/Unknown 时按 ±idx*0x20 找干净邻居桩推算 SSN，
// 借用该邻居桩的 syscall;ret；全部失败记 ssn.reject 并抛 CliError(3,"E_VERIFY",...)。
Resolution ResolveTarget(const NtdllView& v, DWORD target_rva, Logger& log) {
  // 目标 RVA 必须位于可执行节，防止导出表被改指向数据区。
  if (!IsExecRva(v, target_rva, 8)) throw CliError(3, "E_VERIFY", "target export is not executable");
  Resolution r;
  // 第一次探测目标桩入口。
  const StubProbe tp = ProbeStub(v, target_rva);
  if (tp.state == StubState::Clean) {
    // 干净桩：Hell's Gate 直接读取 SSN，gate 从目标桩自身查找。
    r.ssn = tp.ssn;
    r.gate_stub_rva = target_rva;
    r.neighbor = false;
    log.Emit("INFO", "stub.clean", 0,
             "target stub clean: ssn=" + std::to_string(tp.ssn) +
                 " pattern_offset=" + std::to_string(tp.offset));
  } else {
    // 记录入口前 8 字节十六进制摘要，供检测侧留痕与版本对照。
    const uint8_t* ep = ReadImage(v, target_rva, 8);
    static const char* kHex = "0123456789ABCDEF";
    std::string head;
    if (ep) {
      for (int i = 0; i < 8; ++i) {
        head.push_back(kHex[ep[i] >> 4]);
        head.push_back(kHex[ep[i] & 0x0F]);
      }
    }
    log.Emit("WARN", "stub.hooked", 0,
             std::string("target stub hooked/unrecognized: entry=") + head +
                 " state=" + (tp.state == StubState::Hooked ? "hooked" : "unknown"));
    // Halo's Gate：从 idx=1 起，每步同时检查高地址与低地址邻居。
    bool found = false;
    for (DWORD idx = 1; idx <= kMaxNeighborSteps && !found; ++idx) {
      for (int dir : {1, -1}) {
        // 计算 ±idx*0x20 的邻居 RVA，使用 64 位有符号运算防溢出。
        const int64_t cand = static_cast<int64_t>(target_rva) +
                             static_cast<int64_t>(dir) * static_cast<int64_t>(idx) *
                                 static_cast<int64_t>(kStubStep);
        // 候选必须落在最小/最大桩 RVA 之间且属于已导出的 Nt*/Zw* 桩。
        if (cand < static_cast<int64_t>(v.min_stub_rva) ||
            cand > static_cast<int64_t>(v.max_stub_rva)) continue;
        const DWORD cand_rva = static_cast<DWORD>(cand);
        if (v.stub_set.find(cand_rva) == v.stub_set.end()) continue;
        // 候选 8 字节读取必须位于可执行节内，避免上游未检查边界导致的越界读。
        if (!IsExecRva(v, cand_rva, 8)) continue;
        // 邻居也必须是干净桩（入口未 hook），否则继续向外扫。
        const StubProbe np = ProbeStub(v, cand_rva);
        if (np.state != StubState::Clean) continue;
        // 高地址邻居 SSN 更大（+idx），低地址邻居更小（-idx）；用 64 位加减避免借位与优先级问题。
        const int64_t delta = static_cast<int64_t>(dir) * static_cast<int64_t>(idx);
        const int64_t inferred = static_cast<int64_t>(np.ssn) + delta;
        // 推算结果必须落在合法 SSN 范围 1..0xFFFF。
        if (inferred <= 0 || inferred > 0xFFFF) continue;
        // 记录结果：借用该邻居桩作为 gate 来源。
        r.ssn = static_cast<DWORD>(inferred);
        r.gate_stub_rva = cand_rva;
        r.neighbor = true;
        r.direction = dir;
        r.steps = idx;
        found = true;
        log.Emit("INFO", "ssn.neighbor", 0,
                 "SSN inferred from neighbor: idx=" + std::to_string(idx) +
                     " dir=" + (dir > 0 ? "+1" : "-1") +
                     " neighbor_ssn=" + std::to_string(np.ssn) +
                     " inferred=" + std::to_string(r.ssn));
        break;
      }
    }
    // 全部 ±500 步候选都被 hook 或越界：拒绝执行，不把 0 当有效 SSN。
    if (!found) {
      log.Emit("ERROR", "ssn.reject", 3,
               "all candidate stubs hooked or no clean neighbor within +/-500 steps",
               "E_VERIFY: halosgate exhausted");
      throw CliError(3, "E_VERIFY", "all candidate stubs hooked or no clean neighbor");
    }
  }
  // 排序基线交叉核对（SysWhispers2/3 思路）：按地址排序后的下标应接近 SSN；
  // 受 EAT hook、非微软 ntdll 或额外 Nt* 非系统调用导出影响，只记 WARN 不阻断。
  auto it = std::lower_bound(v.stub_rvas.begin(), v.stub_rvas.end(), target_rva);
  if (it != v.stub_rvas.end() && *it == target_rva) {
    const size_t index = static_cast<size_t>(it - v.stub_rvas.begin());
    if (index == r.ssn) {
      log.Emit("DEBUG", "ssn.crosscheck", 0, "sorted baseline matches resolved ssn");
    } else {
      log.Emit("WARN", "ssn.crosscheck", 0,
               "sorted baseline differs: index=" + std::to_string(index) +
                   " resolved=" + std::to_string(r.ssn));
    }
  }
  // 返回解析结果，gate 定位与期望值核对在下一段完成。
  return r;
}
```

条件：见卡头前提；本段另需 `ntdll` 未被完全 hook 且保留 0x20 等距桩；目标桩被 hook 时至少存在一个干净导出邻居桩；只读扫描，不修改任何桩字节。
检测/噪声：只读内存扫描不产生独立系统事件；被 hook 的入口字节与邻居扫描是静态特征，检测侧可通过比较 RIP 所在桩的 `mov eax, imm` 与当前 `eax`、检查 ntdll 内存与磁盘副本差异发现，见「对应检测观测」。

### 11. rgcard.cpp：定位 0F 05 C3 网关、期望占位符核对与结果日志

本段实现 `Hex32`、`Hex64`、`LocateGate` 与 `VerifyResolved`：在选定桩（目标干净桩或借用的邻居桩）前 32 字节内扫描 `0F 05 C3`（`syscall; ret`），记录 gate 相对 ntdll 基址的 RVA 与桩内偏移，复核 gate 位于可执行节；随后核对配置中的 `<SSN>`/`<RECYCLED_GATE>` 期望值（默认 0/空串不核对，不符则 `E_VERIFY`(3)），并输出 `gate.located` 与 `ssn.resolved` 日志，标明 gate 是否借用邻居以及「RIP 所在桩的 SSN 是否与当前 SSN 一致」。

```cpp
// rgcard.cpp 第 11/13 段：定位 0F 05 C3 网关、期望占位符核对与结果日志
// Hex32/Hex64：把 32/64 位整数格式化为大写十六进制文本（不带 0x），仅用于日志；无失败分支。
std::string Hex32(uint32_t x) {
  char b[16];
  std::snprintf(b, sizeof(b), "%X", x);
  return b;
}
std::string Hex64(uint64_t x) {
  char b[32];
  std::snprintf(b, sizeof(b), "%llX", static_cast<unsigned long long>(x));
  return b;
}

// LocateGate：在选定桩前 32 字节内查找 0F 05 C3（syscall; ret），返回偏移；找不到返回 SIZE_MAX。
// 输入 view 与桩 RVA；只读扫描，越界或未命中均返回 SIZE_MAX，由调用方归 E_VERIFY。
size_t LocateGate(const NtdllView& v, DWORD stub_rva) {
  // 取桩前 32 字节只读视图。
  const uint8_t* p = ReadImage(v, stub_rva, kStubScanBytes);
  if (!p) return SIZE_MAX;
  // 逐字节匹配三字节序列 0F 05 C3（Win10 TH2+ 常见 +0x12，早期 +0x8）。
  for (size_t i = 0; i + 2 < kStubScanBytes; ++i) {
    if (p[i] == 0x0F && p[i + 1] == 0x05 && p[i + 2] == 0xC3) return i;
  }
  // 32 字节内未找到，返回失败哨兵，不回退到自有 syscall。
  return SIZE_MAX;
}

// VerifyResolved：定位 gate 并核对期望占位符，返回最终 gate RVA。
// 输入 view、cfg、解析结果 r（原地补全 gate_rva/gate_offset）与 log。
// 失败分支：未找到 0F 05 C3、gate 不在可执行节、期望 <SSN>/<RECYCLED_GATE> 不符均抛 CliError(3,"E_VERIFY",...)。
DWORD VerifyResolved(const NtdllView& v, const Config& cfg, Resolution& r, Logger& log) {
  // 在选定桩（目标或邻居）内查找 syscall; ret。
  const size_t off = LocateGate(v, r.gate_stub_rva);
  if (off == SIZE_MAX) {
    // 找不到 0F 05 C3：拒绝执行，不静默退回自有 .text 的 syscall。
    log.Emit("ERROR", "gate.reject", 3,
             "no 0F 05 C3 (syscall;ret) in selected stub: stub_rva=0x" + Hex32(r.gate_stub_rva),
             "E_VERIFY: recycled gate not found");
    throw CliError(3, "E_VERIFY", "no 0F 05 C3 in selected stub");
  }
  // 记录 gate 偏移与 RVA，并复核三字节位于可执行节内。
  r.gate_offset = off;
  r.gate_rva = r.gate_stub_rva + static_cast<DWORD>(off);
  if (!ReadImage(v, r.gate_rva, 3) || !IsExecRva(v, r.gate_rva, 3))
    throw CliError(3, "E_VERIFY", "recycled gate is not in executable ntdll section");
  // stub_ssn_match：目标干净桩时 gate 属于目标，桩内 imm16 与当前 SSN 一致（1）；
  // 借用邻居桩时邻居 imm16 与当前目标 SSN 必然不同（0），这是检测侧的核心判据。
  const char* match = r.neighbor ? "0" : "1";
  log.Emit("INFO", "gate.located", 0,
           "recycled gate: stub_rva=0x" + Hex32(r.gate_stub_rva) +
               " gate_rva=0x" + Hex32(r.gate_rva) +
               " offset=0x" + Hex32(static_cast<uint32_t>(off)) +
               " borrowed=" + (r.neighbor ? "1" : "0") +
               " stub_ssn_match=" + match);
  // 核对配置 <SSN>（非 0 时）：与运行时解析结果不符即拒绝。
  if (cfg.ssn != 0 && cfg.ssn != r.ssn) {
    log.Emit("ERROR", "crosscheck.fail", 3,
             "expected SSN mismatch: expected=" + std::to_string(cfg.ssn) +
                 " resolved=" + std::to_string(r.ssn),
             "E_VERIFY: ssn mismatch");
    throw CliError(3, "E_VERIFY", "resolved SSN does not match configured <SSN>");
  }
  // 核对配置 <RECYCLED_GATE>（非空时）：解析期望 RVA 并与运行时 gate RVA 比较。
  if (!cfg.recycled_gate.empty()) {
    uint32_t want = 0;
    if (!ParseHexU32(cfg.recycled_gate, want))
      throw CliError(1, "E_ARG", "invalid recycled_gate hex RVA");
    if (want != r.gate_rva) {
      log.Emit("ERROR", "crosscheck.fail", 3,
               "expected gate mismatch: expected=0x" + Hex32(want) +
                   " resolved=0x" + Hex32(r.gate_rva),
               "E_VERIFY: gate RVA mismatch");
      throw CliError(3, "E_VERIFY", "resolved gate RVA does not match configured <RECYCLED_GATE>");
    }
  }
  // 汇总解析结果：函数名、SSN、解析方法、gate RVA/偏移与桩 SSN 一致性。
  log.Emit("INFO", "ssn.resolved", 0,
           "resolved: ssn=" + std::to_string(r.ssn) +
               " method=" + (r.neighbor ? "halosgate" : "hellsgate") +
               " gate_stub_rva=0x" + Hex32(r.gate_stub_rva) +
               " gate_rva=0x" + Hex32(r.gate_rva) +
               " gate_offset=0x" + Hex32(static_cast<uint32_t>(off)) +
               " stub_ssn_matches=" + match);
  // 返回最终 gate 相对 ntdll 基址的 RVA，调用方再与模块基址相加得到绝对地址。
  return r.gate_rva;
}
```

条件：见卡头前提；本段另需选定桩前 32 字节内存在 `0F 05 C3` 且位于可执行节；`<SSN>`/`<RECYCLED_GATE>` 非默认值时须与该 ntdll 版本固定基线一致；全程只读。
检测/噪声：不产生独立系统事件；`gate.located`/`ssn.resolved` 为本程序自产日志，含相对 RVA 与 `stub_ssn_match` 标记，可作对照实验结果留痕，不含绝对地址与凭据。

### 12. rgcard.cpp：MASM 网关声明、Prepare/Do 包装与 NTSTATUS 分类

本段以 `extern "C"` 声明 `rgtrampoline.asm` 导出的 `PrepareSyscall`、`DoSyscall` 与 `DoSyscall5`，定义单线程调用槽 `g_call_ssn`/`g_call_gate` 与两个包装函数：`CallNtClose`（1 参数）与 `CallNtQueryInfo`（5 参数）都只包含「`PrepareSyscall` 调用 + 紧接的 `DoSyscall*` 调用」，中间不插入日志或其它语句；`ClassifyNtStatus` 把 `NTSTATUS` 归入 D02 退出码（`STATUS_ACCESS_DENIED`→4/`E_PERM`，参数/句柄/访问违例→3/`E_VERIFY`，其余→2/`E_INTERNAL`），`NtStatusHex` 只用于日志格式化。

```cpp
// rgcard.cpp 第 12/13 段：MASM 网关声明、Prepare/Do 包装与 NTSTATUS 分类
// 先结束匿名命名空间，在全局作用域以 extern "C" 声明外部 MASM 符号，避免匿名命名空间内部链接影响链接；
// 随后重新打开匿名命名空间放置全局调用槽与包装函数。
}  // namespace
// extern "C"：按 C 链接声明 rgtrampoline.asm 导出的三个符号；x64 下无名称修饰。
extern "C" {
// PrepareSyscall(ssn, gate)：rcx=ssn、rdx=gate；返回时 r11=ssn、r10=gate。
void NTAPI PrepareSyscall(uint32_t ssn, uint64_t gate);
// DoSyscall(HANDLE)：1 参数演示（NtClose）；DoSyscall5 为 5 参数版本，第 5 个参数走 [rsp+0x28]。
NTSTATUS NTAPI DoSyscall(HANDLE);
NTSTATUS NTAPI DoSyscall5(HANDLE, ULONG, PVOID, ULONG, PULONG);
}
namespace {
// g_call_ssn/g_call_gate：包装函数在 PrepareSyscall 前读取的调用目标。
// 用全局槽避免把 ssn/gate 作为额外参数改变业务参数的寄存器/栈布局；仅允许单线程使用。
uint32_t g_call_ssn = 0;
uint64_t g_call_gate = 0;

// CallNtClose：1 参数演示（NtClose）；输入自建事件句柄 h，返回 NTSTATUS。
// 包装体内只有 PrepareSyscall 与紧随的 DoSyscall 两条调用，中间不得插入日志、赋值或函数调用。
__declspec(noinline) NTSTATUS CallNtClose(HANDLE h) {
  PrepareSyscall(g_call_ssn, g_call_gate);  // r11=SSN、r10=gate，随后立即跳转
  return DoSyscall(h);                      // 参数 h 位于 rcx，中间无其它语句
}

// CallNtQueryInfo：5 参数演示（NtQueryInformationProcess）；输入进程句柄/信息类/缓冲/长度/返回长度。
// 第 5 个参数 retLen 由编译器放在 [rsp+0x28]，用于验证 DoSyscall5 的 push/ret 未偏移影子空间。
__declspec(noinline) NTSTATUS CallNtQueryInfo(HANDLE hProc, ULONG cls, PVOID buf, ULONG len,
                                              PULONG retLen) {
  PrepareSyscall(g_call_ssn, g_call_gate);  // 写入 r11/r10 后不得再插入日志或其它调用
  return DoSyscall5(hProc, cls, buf, len, retLen);  // 5 个业务参数按 x64 ABI 摆放
}

// ClassifyNtStatus：把 NTSTATUS 归入 D02 退出码与短码；返回 0–4 并写入 code。
// 失败分支：<0 时按状态码分类；>=0 视为成功（调用方另核对输出数据是否完整）。
int ClassifyNtStatus(NTSTATUS st, std::string& code) {
  // NT_SUCCESS 等价于有符号 32 位值 >= 0。
  if (st >= 0) { code = "E_OK"; return 0; }
  // 按 32 位无符号值匹配常见失败码。
  switch (static_cast<uint32_t>(st)) {
    // 权限类失败归 4/E_PERM。
    case 0xC0000022u: code = "E_PERM"; return 4;  // STATUS_ACCESS_DENIED
    // 参数/句柄/访问违例归 3/E_VERIFY（含影子空间或栈错位导致的 INVALID_PARAMETER）。
    case 0xC000000Du:  // STATUS_INVALID_PARAMETER
    case 0xC0000008u:  // STATUS_INVALID_HANDLE
    case 0xC0000005u:  // STATUS_ACCESS_VIOLATION
      code = "E_VERIFY"; return 3;
    // 其余（NO_MEMORY 等）归 2/E_INTERNAL。
    default: code = "E_INTERNAL"; return 2;
  }
}

// NtStatusHex：把 NTSTATUS 格式化为 0x 加 8 位大写十六进制文本；仅用于日志，无失败分支。
std::string NtStatusHex(NTSTATUS st) {
  char b[16];
  std::snprintf(b, sizeof(b), "0x%08X", static_cast<uint32_t>(st));
  return b;
}
```

条件：见卡头前提；本段另需 `rgtrampoline.obj` 已由 `ml64` 汇编并与 `rgcard.cpp` 链接；`DoSyscall`/`DoSyscall5` 的 C 原型与 `NtClose`/`NtQueryInformationProcess` 原型一致；全局调用槽仅单线程使用。
检测/噪声：包装函数自身不产生系统事件；进入 `DoSyscall*` 后 `syscall` 的 RIP 与内核返回 RIP 位于 ntdll，调用点位于本模块，可被 InstrumentationCallback、ETW-TI 调用栈与内存扫描观测，见「对应检测观测」。

### 13. rgcard.cpp：主流程 Run 与程序入口

本段以 `Run` 串联配置解析与合并、只读加载 ntdll、导出哈希匹配、SSN 解析、gate 定位与期望值核对，并在 `--selftest` 时提前返回；正式运行按 `nt_function_name` 选择 `NtClose` 或 `NtQueryInformationProcess` 演示，调用前复核 gate 字节仍为 `0F 05 C3`，调用后按 `NTSTATUS` 与返回数据判定成功或失败并写对应日志与退出码。末尾 `wmain` 直接转发到 `Run`，捕获 `CliError` 与 `std::exception` 统一写 `fatal` 日志。

```cpp
// rgcard.cpp 第 13/13 段：主流程 Run 与程序入口
// Run：主流程。输入 argc/argv，输出 stderr JSON Lines 与 stdout 摘要；返回 D02 退出码 0–4。
// 串联四层配置、ntdll 只读解析、哈希匹配、SSN 解析、gate 定位、可选 --selftest 提前返回、
// RecycledGate 实际调用与 NTSTATUS/返回数据核对；失败分支按 CliError 的 rc/code 返回。
int Run(int argc, wchar_t** argv) {
  // 配置与日志器在 try 外声明，便于 catch 中写 fatal 日志。
  Config cfg;
  Logger log;
  try {
    // 第 1 步：解析命令行并完成四层配置合并。
    cfg = ParseArgs(argc, argv);
    if (cfg.help) {
      // --help 只打印用法后成功退出，不读 ntdll、不发起调用。
      std::fputs(kUsage, stdout);
      return 0;
    }
    MergeConfig(cfg, log);
    if (cfg.selftest)
      log.Emit("INFO", "selftest.begin", 0, "selftest started (read-only, no syscall issued)");
    // 第 2 步：只读加载 ntdll 并解析导出表与桩候选集合。
    NtdllView view;
    LoadNtdll(view);
    ParseExports(view);
    log.Emit("INFO", "module.loaded", 0,
             "ntdll parsed: exports=" + std::to_string(view.exports.size()) +
                 " stubs=" + std::to_string(view.stub_rvas.size()));
    // 第 3 步：按 djb2+异或哈希在导出表中匹配目标 Nt*。
    const DWORD target_rva = FindExportByHash(view, cfg.nt_function_name);
    if (target_rva == 0) {
      // 哈希未命中任何导出：拒绝并记 E_VERIFY(3)，不猜测地址。
      log.Emit("ERROR", "export.lookup", 3,
               "target export not found by hash: " + cfg.nt_function_name,
               "E_VERIFY: export not found");
      return 3;
    }
    // 记录匹配到的相对 RVA 与 64 位哈希值（不写绝对地址）。
    log.Emit("INFO", "export.lookup", 0,
             "target=" + cfg.nt_function_name + " rva=0x" + Hex32(target_rva) +
                 " hash=0x" + Hex64(Djb2(cfg.nt_function_name.c_str()) ^ kHashXorKey));
    // 目标导出必须位于可执行节，防止导出表被改指向数据区。
    if (!IsExecRva(view, target_rva, 8)) {
      log.Emit("ERROR", "export.lookup", 3, "target export is not in an executable section",
               "E_VERIFY: export RVA");
      return 3;
    }
    // 第 4 步：SSN 解析（Hell's Gate / Halo's Gate）与 0F 05 C3 网关定位及期望值核对。
    Resolution res = ResolveTarget(view, target_rva, log);
    const DWORD gate_rva = VerifyResolved(view, cfg, res, log);
    const uint64_t gate_abs = static_cast<uint64_t>(view.base) + gate_rva;
    // 调用前只读复核 gate 三字节仍为 0F 05 C3，防止解析后内存被其它线程改动。
    const uint8_t* gp = ReadImage(view, gate_rva, 3);
    if (!gp || gp[0] != 0x0F || gp[1] != 0x05 || gp[2] != 0xC3) {
      log.Emit("ERROR", "gate.reject", 3, "gate bytes changed before call",
               "E_VERIFY: gate verify");
      return 3;
    }
    // --selftest：解析与核对均已通过，不写调用槽、不创建事件、不执行 syscall，直接成功退出。
    if (cfg.selftest) {
      log.Emit("INFO", "selftest.ok", 0,
               "selftest ok: target=" + cfg.nt_function_name +
                   " ssn=" + std::to_string(res.ssn) +
                   " method=" + (res.neighbor ? "halosgate" : "hellsgate") +
                   " gate_rva=0x" + Hex32(gate_rva) +
                   " gate_offset=0x" + Hex32(static_cast<uint32_t>(res.gate_offset)) +
                   " stub_ssn_matches=" + (res.neighbor ? "0" : "1"));
      std::printf("selftest ok: target=%s ssn=%lu method=%s gate_rva=0x%lX gate_offset=0x%lX stub_ssn_matches=%d\n",
                  cfg.nt_function_name.c_str(), static_cast<unsigned long>(res.ssn),
                  res.neighbor ? "halosgate" : "hellsgate",
                  static_cast<unsigned long>(gate_rva),
                  static_cast<unsigned long>(res.gate_offset), res.neighbor ? 0 : 1);
      return 0;
    }
    // 第 5 步：写入单线程调用槽并记录调用前日志（日志必须位于 PrepareSyscall 之外）。
    g_call_ssn = res.ssn;
    g_call_gate = gate_abs;
    log.Emit("INFO", "syscall.prepare", 0,
             "prepare syscall: target=" + cfg.nt_function_name +
                 " ssn=" + std::to_string(res.ssn) +
                 " gate_offset=0x" + Hex32(static_cast<uint32_t>(res.gate_offset)) +
                 " stub_ssn_matches=" + (res.neighbor ? "0" : "1"));
    // NTSTATUS 在两种演示分支中汇总返回，默认成功值 0。
    NTSTATUS st = 0;
    if (cfg.nt_function_name == "NtClose") {
      // NtClose 演示：只创建并关闭本进程的自建事件句柄，不触碰他人进程或系统对象。
      HANDLE h = CreateEventW(nullptr, TRUE, FALSE, nullptr);
      if (!h) {
        log.Emit("ERROR", "syscall.fail", 2, "CreateEventW failed", "E_INTERNAL: event handle");
        return 2;
      }
      // 计时只包围 RecycledGate 调用，便于在日志中观察耗时。
      const int64_t t0 = static_cast<int64_t>(GetTickCount64());
      st = CallNtClose(h);
      const int64_t dt = static_cast<int64_t>(GetTickCount64()) - t0;
      if (st < 0) {
        // 原生调用失败：先关闭自建句柄，再按 NTSTATUS 分类返回。
        CloseHandle(h);
        std::string code;
        const int rc = ClassifyNtStatus(st, code);
        log.Emit("ERROR", "syscall.fail", rc,
                 "NtClose returned failure: ntstatus=" + NtStatusHex(st),
                 code + ": NtClose", -1, dt);
        return rc;
      }
      // 成功：事件句柄已被 ntdll 内 syscall 关闭，不再调用 CloseHandle。
      log.Emit("INFO", "syscall.done", 0,
               "NtClose: ntstatus=" + NtStatusHex(st) +
                   " gate_in_ntdll=1 stub_ssn_matches=" + (res.neighbor ? "0" : "1"), "", -1, dt);
    } else {
      // NtQueryInformationProcess 演示：5 参数，第 5 个参数经 [rsp+0x28] 传入。
      PROCESS_BASIC_INFORMATION pbi{};
      ULONG retLen = 0;
      const int64_t t0 = static_cast<int64_t>(GetTickCount64());
      st = CallNtQueryInfo(GetCurrentProcess(), static_cast<ULONG>(ProcessBasicInformation),
                           &pbi, static_cast<ULONG>(sizeof(pbi)), &retLen);
      const int64_t dt = static_cast<int64_t>(GetTickCount64()) - t0;
      if (st < 0) {
        // 原生调用失败：按 NTSTATUS 分类返回（影子空间错位常见 INVALID_PARAMETER）。
        std::string code;
        const int rc = ClassifyNtStatus(st, code);
        log.Emit("ERROR", "syscall.fail", rc,
                 "NtQueryInformationProcess returned failure: ntstatus=" + NtStatusHex(st),
                 code + ": query", -1, dt);
        return rc;
      }
      // 成功返回但长度不足或 PEB 指针为空：说明第 5 个参数（retLen）或栈对齐有误。
      if (retLen < sizeof(PROCESS_BASIC_INFORMATION) || pbi.PebBaseAddress == nullptr) {
        log.Emit("ERROR", "shadow.check", 3,
                 "5-arg call returned unexpected data: retlen=" + std::to_string(retLen),
                 "E_VERIFY: shadow space or ABI mismatch", static_cast<long long>(retLen), dt);
        return 3;
      }
      // 记录成功状态、实际返回长度、shadow_ok 与桩 SSN 一致性。
      log.Emit("INFO", "syscall.done", 0,
               "NtQueryInformationProcess: ntstatus=" + NtStatusHex(st) +
                   " retlen=" + std::to_string(retLen) +
                   " shadow_ok=1 gate_in_ntdll=1 stub_ssn_matches=" + (res.neighbor ? "0" : "1"),
               static_cast<long long>(retLen), dt);
    }
    // 全部步骤成功，返回 E_OK。
    return 0;
  } catch (const CliError& e) {
    // 受控错误：按 CliError 携带的退出码与短码写 fatal 后返回（1/2/3/4）。
    log.Emit("ERROR", "fatal", e.rc, e.what(), e.code);
    return e.rc;
  } catch (const std::exception& e) {
    // 未预期标准异常归 2/E_INTERNAL，不向 stderr 输出未经转义的原始异常文本。
    log.Emit("ERROR", "fatal", 2, "unexpected exception",
             std::string("E_INTERNAL: ") + e.what());
    return 2;
  }
}
}  // namespace

// wmain：宽字符入口，直接转发到 Run；保证非 ASCII 路径在参数解析前不丢失。
int wmain(int argc, wchar_t** argv) {
  return Run(argc, argv);
}
```

条件：见卡头前提；本段另需目标为已确认的自有隔离靶场进程，`--selftest` 不创建事件也不发起 `syscall`；正式运行依赖 `PrepareSyscall`/`DoSyscall*` 两次调用之间未被编译器改写 `r10`/`r11`。
检测/噪声：正常调用时 `syscall` 的 RIP 与内核返回 RIP 位于 ntdll（`gate_in_ntdll=1`），InstrumentationCallback 的粗过滤会放行；被 hook 目标借用邻居 gate 时 RIP 所在桩 `mov eax, imm` 与当前 `eax` 不一致（`stub_ssn_matches=0`），目标桩干净时一致但调用点不是 `call ntdll!Nt*`。本程序自产 `stderr` JSON Lines 属本机留痕，具体事件与字段见「对应检测观测」。

### 14. rgtrampoline.asm：文件头、约定与 PrepareSyscall

本段给出 `rgtrampoline.asm` 的文件头、寄存器约定与 `PrepareSyscall`：C++ 按 x64 ABI 把 `ssn` 放在 `rcx`、`gate` 放在 `rdx` 调用，本段清零 `r11`/`r10` 后写入 `r11=ssn`、`r10=gate` 并 `ret`。本段不执行 `syscall`、不修改 ntdll；`r10`/`r11` 是易失寄存器，调用方必须在本次返回后立即调用 `DoSyscall`/`DoSyscall5`。

```asm
; rgtrampoline.asm 第 1/2 段：文件头、约定与 PrepareSyscall
; 本文件与 rgcard.cpp 配套：C++ 负责配置、ntdll 只读解析与 SSN/gate 定位，
; 本文件只提供 RecycledGate 调用的寄存器准备与 ret 跳转，不解析 PE、不发起 syscall。
; MSVC x64 不支持 __asm 内联汇编，也不能在裸函数中写内联汇编，故独立为 MASM 翻译单元由 ml64 汇编。
; 调用约定（语义对照上游 GateTrampolin.asm，指令为本卡重写并加注释）：
;   PrepareSyscall(UINT32 ssn, UINT64 gate)：rcx=ssn、rdx=gate；
;   清零 r11/r10 后写入 r11=ssn、r10=gate，ret 返回 C++ 调用方。
; r10、r11 均为易失寄存器：C++ 调用方必须在 PrepareSyscall 返回后立即调用
; DoSyscall/DoSyscall5，两次调用之间不得插入日志、赋值、函数调用或其它可能改写它们的语句。
; 调用槽 g_call_ssn/g_call_gate 为单线程约定，多线程交错会跳到错误 gate。
; 汇编期无宏注入、无硬编码 SSN 与绝对地址；SSN 与 gate 全部在运行时来自 rgcard.cpp。
; 本段不执行 syscall，也不修改 ntdll 或任何系统内存；异常/失败由 C++ 侧在调用前校验。
; 寄存器分工与约束（Microsoft x64 ABI）：
;   rcx：第 1 个参数 SSN，本段读出后写入 r11；rcx 本身在 syscall 时会被 CPU 改写。
;   rdx：第 2 个参数 pRecycledGate，本段读出后写入 r10；r10 在 syscall 时承载业务参数 1。
;   r11：调用方（DoSyscall/DoSyscall5）从 r11d 取 SSN 写入 eax；不被本段压栈保存。
;   r10/r11 均为易失寄存器，汇编层不做栈帧、不保存/恢复任何寄存器，以保持返回地址槽不变。
; 为何先 xor 再 mov：清零后写入可避免 64 位寄存器高位残留；r11d 只取低 32 位，
; 但完整清零使 r11 值与 SSN 一一对应，便于在调试器与反汇编中核对。
; 与上游伪代码的对应：上游 PrepareSyscall 写 xor r11,r11; xor r10,r10;
; mov r11,rcx; mov r10,rdx; ret，本段语义一致并补充了本节约束说明。
; 本段末尾的 ret 不改变 rsp 以外的寄存器，也不消耗调用方的影子空间。
.code
; PrepareSyscall(UINT32 ssn, UINT64 gate)
; 输入：rcx=SSN（32 位，写入 r11）、rdx=pRecycledGate（64 位，写入 r10）。
; 输出：r11=SSN、r10=gate；eax/rcx/rdx 等其余寄存器按调用约定视为易失。
; 失败分支：无；SSN 范围、gate 非 0 与 0F 05 C3 字节复核均由 C++ 在调用前完成。
PUBLIC PrepareSyscall
PrepareSyscall PROC
    xor r11, r11        ; 清空 r11 高位，避免残留旧值影响后续 mov eax, r11d
    xor r10, r10        ; 清空 r10，确保 gate 值完整来自 rdx
    mov r11, rcx        ; r11 = SSN：第 1 个参数按 Microsoft x64 ABI 位于 rcx
    mov r10, rdx        ; r10 = pRecycledGate：第 2 个参数位于 rdx
    ret                 ; 返回 C++ 包装函数；随后必须立即进入 DoSyscall/DoSyscall5
PrepareSyscall ENDP
```

条件：见卡头前提；本段另需 `ml64` 按构建行与 `rgcard.cpp` 链接；`PrepareSyscall` 的 C 原型为 `void NTAPI(uint32_t, uint64_t)`，调用方保证单线程且两次调用相邻。
检测/噪声：无独立行为，随主流程（RecycledGate 调用）触发；本段不执行 `syscall`，不产生文件、进程或网络事件。

### 15. rgtrampoline.asm：DoSyscall 与 DoSyscall5

本段提供两个指令相同、原型不同的导出 PROC：`DoSyscall(HANDLE)` 对应 `NtClose` 1 参数演示，`DoSyscall5(HANDLE, ULONG, PVOID, ULONG, PULONG)` 对应 `NtQueryInformationProcess` 5 参数演示。入口时 `r10` 为 gate、`r11` 为 SSN；`push r10` 后用 `ret` 弹出 gate 进入 ntdll 的 `syscall; ret`，`rsp` 在 `syscall` 执行瞬间恢复为入口值，因此 `[rsp]` 是调用方 `call DoSyscall*` 的返回地址、`[rsp+0x28]` 是第 5 个参数；`syscall` 返回后由 ntdll 桩内的 `ret` 直接回到 C++ 调用方，`NTSTATUS` 由 `eax` 返回。

```asm
; rgtrampoline.asm 第 2/2 段：DoSyscall 与 DoSyscall5
; 本段提供两个导出 PROC：DoSyscall(HANDLE) 用于 NtClose 1 参数演示，
; DoSyscall5(HANDLE, ULONG, PVOID, ULONG, PULONG) 用于 NtQueryInformationProcess 5 参数演示。
; 两者指令相同：业务参数寄存器与栈布局由 C++ 调用方按 Microsoft x64 ABI 摆放，
; 本段只把 PrepareSyscall 写入的 gate（r10）压栈并以 ret 弹出作为跳转目标。
; 入口状态（由 C++ call 进入）：[rsp]=调用方返回地址，[rsp+0x28]=第 5 个参数（若存在），
; r10=gate 地址（0F 05 C3 的绝对地址），r11=SSN；rcx/rdx/r8/r9 为前 4 个业务参数。
; 执行顺序：push r10 → xor rax,rax → mov r10,rcx → mov eax,r11d → ret。
; ret 弹出 gate 后 rsp 回到入口值：[rsp] 仍是调用方返回地址，[rsp+0x28] 仍是第 5 个参数。
; 随后 CPU 在 ntdll 映射内的 syscall 指令处进入内核：RIP 在 ntdll，返回 RIP 也在 ntdll；
; 内核返回后执行 ntdll 桩内的 ret，直接回到 C++ 调用方；NTSTATUS 由 eax 返回。
; 注意：本段不校验 gate 是否非 0（由 C++ VerifyResolved 调用前校验并复核 0F 05 C3），
; 也不修改 ntdll；若 r10 为 0 会跳到空指针并触发访问违例，属调用方违约。
; 栈参数与影子空间：内核按 syscall 瞬间的 [rsp+0x28] 读取第 5 个参数；
; 若在 push 与 ret 之间再调整 rsp，或改用 call 进入 gate，会改变返回地址/第 5 参数位置。
.code
; DoSyscall(HANDLE h)：1 参数演示（NtClose）
; 输入：rcx=h（唯一业务参数）、r10=gate、r11=SSN；输出：eax=NTSTATUS。
; 失败分支：本段不判读返回值，由 C++ ClassifyNtStatus 归类。
PUBLIC DoSyscall
DoSyscall PROC
    push r10            ; 把 gate 地址压栈，供随后的 ret 弹出作为跳转目标
    xor rax, rax        ; 清空 rax 高位，eax 稍后写入 32 位 SSN
    mov r10, rcx        ; 参数 1 从 rcx 挪到 r10；syscall 会改写 rcx 与 r11
    mov eax, r11d       ; eax = SSN（只取 r11 低 32 位）
    ret                 ; 弹出 gate 进入 ntdll 的 syscall;ret；rsp 与第 5 参数位置不变
DoSyscall ENDP
; DoSyscall5(HANDLE, ULONG, PVOID, ULONG, PULONG)：5 参数演示（NtQueryInformationProcess）
; 输入：rcx/rdx/r8/r9 为前 4 个参数，[rsp+0x28] 为第 5 个参数，r10=gate、r11=SSN。
; 输出：eax=NTSTATUS；失败分支同 DoSyscall，由 C++ 侧归类与核对 retLen。
PUBLIC DoSyscall5
DoSyscall5 PROC
    push r10            ; 临时把 gate 压栈，仅用于 ret 跳转；ret 后 rsp 恢复入口值
    xor rax, rax        ; 清空 rax 高位
    mov r10, rcx        ; 参数 1 移到 r10，保持与 syscall 约定一致
    mov eax, r11d       ; eax = 目标服务号（仅低 32 位有效）
    ret                 ; 跳入 ntdll syscall;ret；内核按 [rsp+0x28] 读取第 5 个参数
DoSyscall5 ENDP
END ; END 标记汇编源文件结束
```

条件：见卡头前提；本段另需 `r10` 已由 `PrepareSyscall` 写入有效的 ntdll `0F 05 C3` 绝对地址、`r11` 已写入目标 SSN；5 参数调用需调用方按 x64 ABI 预留 32 字节影子空间并把第 5 个参数放在 `[rsp+0x28]`；仅单线程调用。
检测/噪声：`syscall` 的 RIP 与内核返回 RIP 位于 ntdll（借用的桩内），调用栈与 ETW-TI 可见真实服务；被 hook 目标借用邻居 gate 时 RIP 所在桩的 `mov eax, imm16` 与当前 `eax` 不一致，`[rsp]` 返回地址前的调用点是本模块 `call DoSyscall*` 而非 `call ntdll!Nt*`（目标桩干净时），具体判据见「对应检测观测」。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不读 ntdll、不发起调用 | 0 | `E_OK` |
| `--selftest`，目标桩干净 | 完成配置合并、ntdll 解析、哈希匹配、Hell's Gate 读 SSN、目标桩内定位 `0F 05 C3`；不创建事件、不执行 `syscall` | 0 | `E_OK`（`stub.clean`、`gate.located` `borrowed=0` `stub_ssn_match=1`、`selftest.ok`） |
| `--selftest`，目标桩被 hook 且存在干净邻居 | 扫描 `±idx×0x20` 找到干净邻居桩，推算 SSN 并借用该邻居桩的 `0F 05 C3`；不执行 `syscall` | 0 | `E_OK`（`stub.hooked`、`ssn.neighbor`、`gate.located` `borrowed=1` `stub_ssn_match=0`、`selftest.ok`） |
| `--function NtClose` 正常 | 创建自建事件句柄，经 `PrepareSyscall` + `DoSyscall` 调用 `NtClose` 关闭，`NTSTATUS >= 0` | 0 | `E_OK`（`syscall.prepare`、`syscall.done`） |
| `--function NtQueryInformationProcess` 正常 | 5 参数调用 `NtQueryInformationProcess(ProcessBasicInformation)`，`retlen >= sizeof(PROCESS_BASIC_INFORMATION)` 且 `PebBaseAddress != nullptr` | 0 | `E_OK`（`syscall.done` 含 `shadow_ok=1`） |
| 目标桩被 hook 且 `±500` 步内无干净邻居，或所有候选均被 hook | 记 `ssn.reject`，不进入 gate 定位，不执行 `syscall` | 3 | `E_VERIFY` |
| 选定桩前 32 字节内找不到 `0F 05 C3`，或 gate 不在可执行节 | 记 `gate.reject`，不回退到自有 `.text` 的 `syscall` | 3 | `E_VERIFY` |
| 配置的 `<SSN>` 非 0 且与解析值不符，或 `<RECYCLED_GATE>` 非空且与定位 RVA 不符 | `crosscheck.fail`，调用前拒绝 | 3 | `E_VERIFY` |
| `<NT_FUNCTION_NAME>` 不在白名单、`--ssn` 越界/非十进制、`--gate` 非 `0x` 十六进制、未知参数或缺值 | 参数/配置校验拒绝 | 1 | `E_ARG` |
| 显式 `--config` 或 `CSKF_CONFIG` 路径不存在/不可读，或路径超 260 字符/非 UTF-8 | 不继续合并 | 1 | `E_ARG` |
| JSON 语法错误、BOM、非 UTF-8、重复键、嵌套对象/数组、顶层非对象、空文件、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| JSON 字段类型不符（如 `ssn` 为字符串、`log_level` 为数字），或 env/json 的 `ssn` 非十进制/越界 | 配置字段拒绝 | 3 | `E_VERIFY` |
| 未知 JSON 字段 | 忽略并只记一次计数 `WARN`，不打印字段名与值 | 0（继续） | `config.unknown` |
| 读取配置文件被拒绝 | 不继续合并 | 4 | `E_PERM` |
| `ntdll.dll` 未加载 | 启动失败，不进入解析 | 2 | `E_INTERNAL` |
| `ntdll` 不在 `System32`、非 `MEM_IMAGE`、非 AMD64 PE32+、导出目录/表越界、数量异常 | 拒绝解析，不读取桩、不发起调用 | 3 | `E_VERIFY` |
| 哈希未命中目标导出，或目标导出 RVA 不在可执行节 | `export.lookup` 失败，不进入 SSN 解析 | 3 | `E_VERIFY` |
| `CreateEventW` 失败 | 不进入 `DoSyscall` | 2 | `E_INTERNAL`（`syscall.fail`） |
| `NtClose`/`NtQueryInformationProcess` 返回 `STATUS_ACCESS_DENIED`（`0xC0000022`） | 按状态码归类退出，`NtClose` 分支先关闭自建句柄 | 4 | `E_PERM` |
| 原生调用返回 `STATUS_INVALID_PARAMETER`/`STATUS_INVALID_HANDLE`/`STATUS_ACCESS_VIOLATION`（含 5 参数影子空间错位） | 按状态码归类退出 | 3 | `E_VERIFY`（`syscall.fail`） |
| `NtQueryInformationProcess` 返回成功但 `retlen` 不足或 `PebBaseAddress` 为空 | 判影子空间/ABI 异常 | 3 | `E_VERIFY`（`shadow.check`） |
| 原生调用返回其他负 `NTSTATUS`（如 `STATUS_NO_MEMORY`）或未预期 C++ 异常 | 归内部错误 | 2 | `E_INTERNAL` |
| 低于 `<LOG_LEVEL>` 的事件 | 不写 `stderr`，流程与退出码不变 | — | — |

## 对应检测观测

以下观测点依据库内 [检测映射：直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)、[直接与间接系统调用：机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 5 节、[Hell's Gate/Halo's Gate/Tartarus Gate/RecycledGate 算法对照](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md) 第 3 节与 [用户态钩子与解除：检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 整理；本卡只做文档核对，未在实机采集事件，事件号、字段名、规则名与阈值落地前须按目标 Windows/Sysmon/EDR 版本核对，库内检测映射条目**写卡时回填**。

- **`syscall` 落在 ntdll，但 RIP 所在桩与 `eax` 不匹配**：RecycledGate 的目标是让 `syscall` 的 RIP 与内核返回 RIP 都落在 ntdll 映射内，因此只检查「`syscall` 是否位于 ntdll/`wow64cpu.dll` 之外」的粗规则会放行。内核 ETW-TI 或 EDR 调用栈遥测拿到用户态现场（RIP、`eax`、`[rsp]`、栈回溯）时，按 [检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 3 节判据依次核对：① RIP 是否在 ntdll `syscall` 桩范围；② RIP 所在桩前 8 字节 `4C 8B D1 B8 <imm16> 00 00` 中的 `imm16` 是否等于当前事件的服务号（本卡 `stub_ssn_match` 字段给出内部判定：目标桩干净时为 1，借用邻居桩时为 0）；③ `[rsp]` 是否像返回地址；④ `[rsp]` 前的调用点是否是 `call` 到 ntdll 导出（或 `FF 15` 间接调用）。本卡被 hook 目标借用邻居 gate 时第 ② 项失配，是最直接的命中点；目标桩干净时第 ② 项一致，需依赖第 ④ 项（见下条）。
- **返回地址不在期望的 ntdll 调用点**：本卡调用链是 `call PrepareSyscall` → `call DoSyscall*` → `ret` 弹出 gate；`syscall` 执行瞬间 `[rsp]` 是 `call DoSyscall*` 的下一条指令，位于本模块 `.text`（EXE/主机模块或加载器模块），而非某个正常调用 `ntdll!Nt*` 的调用点。正常 `call ntdll!NtXxx` 的返回地址同样位于调用方模块，但返回地址前一条指令是直接/间接 `call` 且目标在 ntdll（导入 thunk 或 `FF 15` 指向 ntdll），且调用点前通常是对该 API 的参数装配；RecycledGate 的返回地址前是调用本模块 `DoSyscall*` 的相对 `call`，再往前是 `call PrepareSyscall` 与业务参数装配，全链没有 ntdll 目标。EDR 对 `[rsp]` 向前反汇编并解析 `call` 目标即可区分；此外本模块内不含 `0F 05 C3`，不呈现 jumper/masked stub 常见的「载荷内 `0F 05 C3`」特征。注意正常调用 ntdll 时栈上同样没有 ntdll 栈帧（桩无 `push rbp`/`sub rsp`），「缺少 ntdll 栈帧」只能作辅助线索，不能单点判定；判据与盲区见 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 5 节与 [检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 5 节。
- **非 ntdll 模块中的 trampoline 与哈希常量（内存扫描/YARA 方向）**：本卡源码编译后，`rgtrampoline.asm` 的两个 PROC 会在自有模块 `.text` 留下可识别字节序列：`PrepareSyscall` 为 `4D 31 DB 4D 31 D2 49 89 CB 49 89 D2 C3`（`xor r11,r11; xor r10,r10; mov r11,rcx; mov r10,rdx; ret`），`DoSyscall`/`DoSyscall5` 为 `41 52 48 31 C0 4C 8B D1 44 89 D8 C3`（`push r10; xor rax,rax; mov r10,rcx; mov eax,r11d; ret`）；数据/只读常量中可见 djb2 初值 `0x7734773477347734` 与哈希异或密钥 `0x41424344`，代码中有 `0x20` 步长与 `500` 上限构成的邻居扫描循环、`0F 05 C3` 三字节比较与 `4C 8B D1 B8` 模式比较。规则应限定「非 `ntdll.dll`、非 `wow64cpu.dll`、非已知运行时/JIT 模块」，并结合模块签名、路径与是否 `MEM_IMAGE` 过滤；误报来源包括调试器、仿真器、加密狗 SDK 与安全产品自带桩，编译器/汇编器版本也可能微调寄存器分配与指令编码，规则需留通配并做版本基线核对。库内方向见 [检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 4 节与 [用户态钩子与解除：检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 4 节；具体 YARA/Sigma 规则名与阈值**写卡时回填**。
- **ntdll 完整性基线与 hook 差集**：本卡在 `ProbeStub` 中把入口 `E9`/`FF 25` 视为 hook 并转入邻居分支，检测侧可对内存 ntdll `.text` 与磁盘 `System32\ntdll.dll` 副本做逐桩比较，标出入口被改写的桩并建立「桩 RVA → `mov eax, imm16`」基线表，用 RIP 所在桩的 imm16 与事件服务号比对；若 EDR 的 inline hook 未覆盖 `0F 05 C3` 字节，RecycledGate 仍能借到干净的 `0F 05 C3`，若覆盖到 `syscall` 字节本身，本卡 `LocateGate` 找不到连续 `0F 05 C3` 会退出 3，不静默降级。用户态 hook 遥测与内核事件存在差集时（内核看到操作、ntdll 入口 hook 未记录），不应把「无用户态事件」判为无害，参见 [检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 1、5 节与 [SysWhispers3 直接/间接系统调用卡](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SysWhispers3直接与间接.md)「对应检测观测」。
- **内核 ETW-TI、内核回调与 Sysmon 的覆盖边界**：`Microsoft-Windows-Threat-Intelligence`（GUID `{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）由内核在敏感服务分派处发出，覆盖内存分配/保护/映射、进程/线程打开、APC、读写内存、创建线程/进程等，附带 PID/TID 与（开启 stackwalk 时）用户栈；消费通常要求反恶意软件签名/ELAM 与 `PS_PROTECTED_ANTIMALWARE_LIGHT` 准入，普通 Sysmon/ETW 会话收不到。本卡的两个演示（`NtClose` 关闭自建事件句柄、`NtQueryInformationProcess` 查询自身 `ProcessBasicInformation`）属于非敏感操作，不一定产生 TI 敏感事件，**不能**以「没有 TI 事件」证明机制未执行；改用敏感操作做对照时，内核回调（线程/进程/映像回调、`ObRegisterCallbacks` 等）与内核 ETW-TI 仍可见，且不经过 ntdll。Sysmon 没有通用 `syscall` 或内存读写事件，EID 1/7/8/10/22 只能作周边关联（进程来源、模块加载、远程线程/进程访问、DNS）；本卡默认示范不跨进程，通常不会触发 EID 8/10，若把同机制接入注入链，则 EID 10 `ProcessAccess`（`GrantedAccess` 含 `0x0008`/`0x0020`/`0x0002`）与 EID 8 `CreateRemoteThread`（`StartModule`/`StartFunction`）可作辅助线索，字段随 Sysmon 版本变化。具体事件 ID、Task/Keyword 与采集配置**写卡时回填**，参见 [内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md) 与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 5.1 节。
- **ATT&CK 与库内映射回填**：本卡属于 `T1106`（Native API，[官方页](https://attack.mitre.org/techniques/T1106/)，Windows，战术 Execution 与 Defense Evasion），对应通过直接调用原生系统服务绕过用户态 API hook 这一类行为；`T1620`（Reflective Code Loading）与本卡无关，不应把本卡的无害演示映射到反射加载。库内已有 [检测映射：直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 3–5 节给出「RIP 在 ntdll 但与 `eax` 不匹配」「`[rsp]` 调用点不是 `call ntdll`」等判据；跨卡检测映射条目（主机与内存检测映射、Sigma/YARA 规则名、ETW-TI 事件 ID 与字段、ATT&CK 对齐行）**写卡时回填**，不在本卡编造规则名与阈值。

## 清理与回滚

- 程序内清理：`NtClose` 路径成功时自建事件句柄已被 ntdll 内的 `syscall; ret` 关闭，不再重复 `CloseHandle`；调用失败时包装分支先 `CloseHandle(h)` 再退出。`NtQueryInformationProcess` 路径只使用 `GetCurrentProcess()` 伪句柄并写入栈上局部结构，无句柄或内存需要释放。本卡全程只读 `ntdll`，不改页保护、不写导出表或桩字节、不写注册表、不建服务或计划任务、不跨进程，无系统状态需要还原。
- 删除测试产物：删除编译生成的 `rgcard.exe`、`rgcard.obj`、`rgtrampoline.obj`、`vc*.pdb`（若开启调试信息），以及隔离目录中的临时 `cskf.json` 与重定向得到的 `rgcard.jsonl`；核对仓库只保留本卡 Markdown，无二进制、日志与临时配置进入提交范围。
- 进程与虚拟机：程序为单进程短运行，正常退出即释放全部私有内存；若因异常或调试暂停残留 `rgcard.exe`，在确认是自建测试实例后结束该进程（`Stop-Process -Name rgcard -Force`），或直接关闭隔离测试虚拟机并恢复测试前快照；不手工修改系统 `ntdll.dll` 或内核结构。
- 恢复环境设置：清除测试会话中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_NT_FUNCTION_NAME`、`CSKF_SSN`、`CSKF_RECYCLED_GATE`（PowerShell：`Remove-Item Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL, Env:CSKF_NT_FUNCTION_NAME, Env:CSKF_SSN, Env:CSKF_RECYCLED_GATE -ErrorAction SilentlyContinue`；Bash：`unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_NT_FUNCTION_NAME CSKF_SSN CSKF_RECYCLED_GATE`）。若为对照观测临时开启 Sysmon、ETW-TI 或审核策略，用备份配置还原并删除采集到的 evtx/日志副本；最后执行 `Get-ChildItem Env:CSKF_*` 确认无残留，并核对测试目录中 `rgcard.*`、`cskf.json` 已删除。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、构建/校验与收尾四节格式及写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符表、四层注入、JSON Lines 日志字段、退出码 0–4、错误短码与依赖基线。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-210 清单行与交付约定。
- [控制通道与远程任务代码卡 README](../README.md)：`syscall/` 子目录位置与代码卡索引（本次交付按限制只写卡文件，未改 README 与交接表）。
- [直接与间接系统调用：机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md)、[检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)、[专题 README](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)：x64 调用约定与栈布局、桩字节形态、SSN 漂移、RecycledGate 调用现场与检测判据/盲区。
- [Hell's Gate、Halo's Gate、Tartarus Gate、RecycledGate 算法对照](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md)：第 3 节 RecycledGate 伪代码、`GateTrampolin.asm` 语义与与 SysWhispers3 `jumper` 的差异；第 1、2 节 Hell's Gate/Halo's Gate/Tartarus Gate 细节。
- [来源说明：直接与间接系统调用](../../../../参考资料/来源说明/红队与对抗/直接与间接系统调用.md)：上游固定提交、许可依据、未复制声明与已知缺口。
- [SSN 解析卡](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SSN解析.md)、[SysWhispers3 直接/间接系统调用卡](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SysWhispers3直接与间接.md)：PE 导出表解析、Halo's Gate 邻居推算边界、`SC_Address`/jumper 对照与检测观测写法。
- [用户态钩子与解除：检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md)、[内核回调与驱动检测：检测映射](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/检测映射.md)：inline hook、ETW-TI 准入与内核回调覆盖边界。

### 官方文档与上游出处（取得日期 2026-12-22）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| thefLink/RecycledGate（仅链接与伪代码对照，未复制源码） | thefLink | <https://github.com/thefLink/RecycledGate> | commit `66a180460c8edf64d83626f6214530a2a3c51949`（库内仅登记，取得 2026-12-20） | 仓库无 LICENSE 文件，未复制；仅按库内算法对照文档的伪代码重写 |
| am0nsec/HellsGate、trickster0/TartarusGate（Hell's Gate/Tartarus Gate 模式对照，未复制源码） | am0nsec；trickster0 | <https://github.com/am0nsec/HellsGate> ；<https://github.com/trickster0/TartarusGate> | commit `1d860c0734c0e35a2f026d9a04856ded19dfdf31`；commit `ebe05eafd5ed466a6bb944b88ab422725a61d4f5` | 两个仓库均无 LICENSE 文件，未复制；仅按算法对照文档描述核对 |
| Halo's Gate（SEKTOR7 / Reenz0h 博文，算法对照） | SEKTOR7 / Reenz0h | <https://blog.sektor7.net/#!res/2021/halosgate.md> | 无 Git 提交，博文未附许可 | 未复制，仅按库内算法对照文档概述核对 |
| Windows SDK Downloads / MSVC 与 ml64 工具集 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x / VS 2022 x64 工具集（按 D02 第 8 节基线，实际版本以卡内 `cl`/`ml64` 输出为准） | 官方文档与工具许可见对应页面 |
| Microsoft x64 calling convention / `PROCESS_BASIC_INFORMATION`（栈布局与结构参考） | Microsoft（MicrosoftDocs/win32；MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention> ；<https://learn.microsoft.com/en-us/windows/win32/api/winternl/ns-winternl-process_basic_information> | 文档随站点更新，核对日期 2026-12-22 | 文档 CC BY 4.0（仅引用事实，不复制长段） |
| MITRE ATT&CK：T1106 Native API | The MITRE Corporation | <https://attack.mitre.org/techniques/T1106/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17、MASM x64 源码为项目原创内容，采用 MIT 许可（项目补写）。thefLink/RecycledGate、am0nsec/HellsGate、trickster0/TartarusGate 与 Halo's Gate 博文未附许可证，本卡仅以库内相对链接与算法伪代码对照，不复制其源码，不构成再授权；文中引用的 Microsoft 产品名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。文中不包含真实 C2 地址、令牌、凭据、密钥、真实 SSN 表或恶意载荷；示例时间戳、RVA、SSN、字节数与日志均为虚构或示意值。

证据状态：文档核对（仅静态撰写与文档/库内机制材料核对，未在 Windows 上编译、运行或采集实机事件）。

取得日期：2026-12-22。
