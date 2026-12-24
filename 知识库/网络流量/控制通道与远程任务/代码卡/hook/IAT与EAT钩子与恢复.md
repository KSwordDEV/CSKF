# IAT/EAT Hook 与恢复（R-C2X-201）

语言/运行时：C++17（MSVC x64；单文件，仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程；`<MODULE_NAME>` 已加载到当前进程且其 IAT/EAT 所在页可经 `VirtualProtect` 改为可写；EAT 演示依赖本 EXE 自建导出表，不跨进程、不写系统 DLL 与磁盘文件 ｜ 动作：`GetModuleHandleW(<MODULE_NAME>) → 解析 IMAGE_NT_HEADERS → IMAGE_DIRECTORY_ENTRY_IMPORT → 遍历 IMAGE_IMPORT_DESCRIPTOR → 经 OriginalFirstThunk（缺失时回退 FirstThunk）取名字、在 FirstThunk 定位槽 → VirtualProtect 改可写 → 槽位写 <HOOK_FN> → 恢复保护`；EAT：解析 `IMAGE_DIRECTORY_ENTRY_EXPORT` 的 AddressOfNames/AddressOfNameOrdinals/AddressOfFunctions，备份原函数 RVA 后改为自写导出/跳板，卸载时按备份恢复；覆盖延迟导入 DELAY_IMPORT、绑定导入与转发导出（RVA 位于导出目录内） ｜ 占位符：`<MODULE_NAME>`、`<IMPORT_NAME>`、`<EXPORT_NAME>`、`<HOOK_FN>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-201 的完整可编译 C++17 单文件实现，源文件保存为 `IAT与EAT钩子与恢复.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内演示两种 PE 导入/导出表钩子及其恢复：IAT 路径按 `GetModuleHandleW(<MODULE_NAME>) → IMAGE_NT_HEADERS → IMAGE_DIRECTORY_ENTRY_IMPORT → IMAGE_IMPORT_DESCRIPTOR → OriginalFirstThunk/FirstThunk` 定位 `<IMPORT_NAME>` 的 8 字节槽，`VirtualProtect` 改可写后写入 `<HOOK_FN>` 对应 detour 的完整虚拟地址并恢复原保护；EAT 路径解析 `IMAGE_DIRECTORY_ENTRY_EXPORT` 的三个数组，备份 `<EXPORT_NAME>` 的 4 字节函数 RVA、替换为同映像自写 detour 的 RVA，验证后按备份恢复。两条路径都通过 `SlotJournal` 在异常路径按备份逆序回滚，供防守方理解钩子组成、运行条件、失败分支与可观测面。

默认 `<MODULE_NAME>` 为 `self`（当前主模块），`<IMPORT_NAME>` 为 `GetTickCount64`（本文件调用该函数，链接器在主模块 IAT 中生成槽位），`<EXPORT_NAME>` 为 `lab_export_target`（本文件用 `__declspec(dllexport)` 自建的真实导出），`<HOOK_FN>` 从内置 detour 注册表选择（`lab_iat_detour` 或 `lab_eat_detour`），源码不硬编码 detour 地址、真实域名、公网 IP、令牌或密钥。程序不跨进程、不联网、不改系统 DLL、不写磁盘 PE 文件；EAT 修改只存在于当前进程的映像副本，进程退出即消失。延迟导入（`IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT`）与绑定导入（`IMAGE_DIRECTORY_ENTRY_BOUND_IMPORT`）只做只读枚举与条件性延迟槽改写；转发导出只识别并跳过，不改写其字符串。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制依据 Windows SDK 官方文档（`GetModuleHandleW`、`VirtualProtect`、`FlushInstructionCache`、`GetProcAddress`）与 PE/COFF 规范；库内导航见 [代码卡 README](../README.md)，同目录相近主题参考 [x64 内联钩子引擎](x64内联钩子引擎.md) 与 [Caldera HTML 接触点](../caldera/HTML接触点.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **IAT 目录与两张平行数组**。`IMAGE_DIRECTORY_ENTRY_IMPORT` 指向 `IMAGE_IMPORT_DESCRIPTOR` 数组，以全零描述符结束。每个描述符给出 `Name`（导入 DLL 的 ANSI 名）、`OriginalFirstThunk`（INT，导入名称表）与 `FirstThunk`（IAT，导入地址表）。用 INT 的第 j 项取名字或序号，用 **IAT 的第 j 项**作为待写槽；两者下标一一对应。INT 为 0 时（常见于绑定导入或旧链接器）必须回退到 FirstThunk 取名，此时名字取自 `IMAGE_IMPORT_BY_NAME` 与已解析地址混合的槽位，绑定导入的 IAT 已填真实 VA 而非 RVA，不能把该值当 RVA 再换算。
2. **名字与序号编码**。`OriginalFirstThunk`/`FirstThunk` 为 8 字节数组；最高位 `IMAGE_ORDINAL_FLAG64`（`0x8000000000000000ULL`）置位表示按序号导入，低 16 位为序号（`IMAGE_ORDINAL64`），本卡支持 `<IMPORT_NAME>` 写成 `#N` 形式匹配序号；否则低 31 位是 `IMAGE_IMPORT_BY_NAME` 的 RVA，其中 `Hint` 为 2 字节建议序号、`Name` 为以 NUL 结尾的 ANSI 函数名，`_stricmp` 不区分大小写。名称字符串与 DLL 名都是 ANSI，不是 UTF-16。
3. **`<MODULE_NAME>` 解析与模块未加载分支**。`self` 映射到 `GetModuleHandleW(nullptr)`（当前主 EXE）；其他值先按原样试 `GetModuleHandleW`，再用 `GetModuleHandleA` 与 `GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, ...)` 核对当前进程已加载模块；返回 `ERROR_MOD_NOT_FOUND` 归 `E_NOT_FOUND`（退出 1）。`<MODULE_NAME>` 指**拥有 IAT 的模块**，不是被导入 DLL 的名字；默认 `self` 的 IAT 导入 `GetTickCount64`，而把 `<MODULE_NAME>` 设为 `kernel32.dll` 则解析 kernel32 自身的导入表，通常找不到 `GetTickCount64`。
4. **IAT 槽位宽度与只读共享页写失败**。x64 的 IAT 槽为 8 字节完整 VA；写入前用 `VirtualProtect(slot, 8, PAGE_READWRITE, &old)`，按 `VirtualQuery`/`GetLastError` 区分 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`/`ERROR_WRITE_PROTECT`（映射为只读共享页、共享节或受保护模块，退出 4 `E_PERM`）与其他失败（退出 2 `E_INTERNAL`）。`VirtualProtect` 成功后无论写入是否成功都要用保存的 `old` 恢复原保护；某些只读共享节无法在进程中变可写，这是预期失败面，不绕过策略。
5. **`<HOOK_FN>` 的来源与目标地址换算**。`<HOOK_FN>` 是卡头占位符，源码中对应内置 detour 注册表返回的**当前进程函数地址**：`lab_iat_detour` 为 `ULONGLONG WINAPI()`，写入 IAT 槽的是完整 VA；`lab_eat_detour` 为 `DWORD WINAPI(DWORD)`，写入 EAT `AddressOfFunctions` 的是 `detourVA - moduleBase` 得到的 4 字节 RVA。跨模块 detour 时 IAT 槽仍可写绝对 VA，但 EAT RVA 只在目标模块映像范围内有效；若 detour 位于其他模块，需自建跳板（参见 [x64 内联钩子引擎](x64内联钩子引擎.md)），本卡不实现。
6. **EAT 三数组、序号基值与备份恢复**。`IMAGE_EXPORT_DIRECTORY` 给出 `Base`（起始序号）、`NumberOfFunctions`、`NumberOfNames`、`AddressOfFunctions`（DWORD[]，长度 `NumberOfFunctions`）、`AddressOfNames`（DWORD[]，长度 `NumberOfNames`）与 `AddressOfNameOrdinals`（WORD[]，长度 `NumberOfNames`）。按名字匹配后，`ordinals[i]` 是 `AddressOfFunctions` 的**下标**，真实导出序号为 `Base + ordinals[i]`。备份 `AddressOfFunctions[ordinals[i]]` 的 4 字节原 RVA，写入 detour RVA，调用 `GetProcAddress` 验证，再写回原 RVA；`NumberOfNames` 与 `NumberOfFunctions` 可不等（存在仅按序号导出的函数），越界下标必须拒绝。
7. **转发导出判定**。`AddressOfFunctions` 中的 RVA 若落在 `[ExportDirectory.VirtualAddress, ExportDirectory.VirtualAddress + ExportDirectory.Size)` 内，则该项不是函数入口，而是指向 `"DLL.Function"` 或 `"DLL.#ordinal"` 形式的 ASCII 转发字符串。本卡识别转发导出并记录 `export.forwarded`，**拒绝改写**：改写会破坏转发字符串或损坏相邻导出目录数据。
8. **延迟导入 DELAY_IMPORT**。延迟导入目录由 `ImgDelayDescr`（PE32+ 中 8 个 DWORD：`grAttrs`、`szName`、`phmod`、`pIAT`、`pINT`、`pBoundIAT`、`pUnloadIAT`、`dwTimeStamp`）组成。`grAttrs & 1`（`dlattrRva`）置位时字段为 RVA，未置位时为绝对 VA；名称与名字表查询与常规导入相同。未触发首次调用时延迟 IAT 指向延迟加载辅助函数而非真实目标，改写会被首次解析覆盖；本卡默认只读枚举，`--include-delay` 仅在 `GetProcAddress(GetModuleHandleA(dll), name)` 与槽值相等（已解析）时才改写。
9. **绑定导入**。绑定导入目录由 `IMAGE_BOUND_IMPORT_DESCRIPTOR` 组成，`OffsetModuleName` 是**相对绑定导入目录起始 RVA** 的字节偏移（不是相对映像基址），后跟 `NumberOfModuleForwarderRefs` 个 `IMAGE_BOUND_FORWARDER_REF`，以全零描述符结束。绑定导入把解析后的绝对地址预写入 IAT，并带 `TimeDateStamp` 供加载器核对；时间戳不匹配时加载器重绑定并覆盖 IAT。本卡只读枚举并给出 `bound.rebind_risk` 判读，不改写绑定描述符。
10. **多线程与缓存一致性**。8 字节槽位写入和 4 字节 EAT RVA 写入都不是原子操作，其他线程可能在半写状态取到混合值；本卡要求单线程或低并发靶场运行，不实现跨线程冻结（需要时可在写入前用 `CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD)` + `SuspendThread` 冻结其他线程，参见 [x64 内联钩子引擎](x64内联钩子引擎.md)）。写入后调用 `FlushInstructionCache`，对数据槽属于保守与遥测对齐步骤，若槽位后续被当作跳转目标则必需。
11. **恢复与幂等**。`SlotJournal` 记录每个已改槽的地址、宽度与原始字节，按写入逆序恢复， destructor 在异常栈展开时兜底；正常路径显式调用 `restoreAll()` 后再复核调用结果与槽值回到基线。EAT 路径修改的只是当前进程内存中的 `.edata`/`.rdata` 副本，磁盘文件与 KnownDlls 不受影响；重映射或重启进程即恢复，EDR 若在钩子生效期间做映像完整性校验会看到导出表与磁盘不一致。
12. **失败分支汇总**。`GetModuleHandleW` 失败 → `E_NOT_FOUND`（1）；`<IMPORT_NAME>`/`<EXPORT_NAME>` 未找到、转发导出、槽值越界、`NumberOfNames`/`NumberOfFunctions` 越界、验证结果与基线不符 → `E_VERIFY`（3）；`VirtualProtect` 在只读共享页被拒 → `E_PERM`（4）；`VirtualAlloc`/配置读取的其他 I/O 失败 → `E_INTERNAL`（2）；参数、JSON 字段类型或四层合并校验失败按 D02 第 3、5 节返回 1/3/4。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 已有项；`<MODULE_NAME>`、`<IMPORT_NAME>`、`<EXPORT_NAME>`、`<HOOK_FN>` 为本卡新增，跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<MODULE_NAME>`（本卡新增） | string，默认 `self`；`self` 或当前进程已加载模块文件名，1–260 字符，不区分大小写 | `module_name` | `CSKF_MODULE_NAME` | `CSKF_MODULE_NAME_DEFAULT` | `--module-name` | 指定拥有 IAT 的模块；`GetModuleHandleW` 找不到时退出 1（`E_NOT_FOUND`），非 `self` 时仅按文件名核对不加载新 DLL |
| `<IMPORT_NAME>`（本卡新增） | string，默认 `GetTickCount64`；1–128 字符，`[A-Za-z0-9_@?$]`，或 `#<十进制序号>` | `import_name` | `CSKF_IMPORT_NAME` | `CSKF_IMPORT_NAME_DEFAULT` | `--import-name` | 在 `<MODULE_NAME>` 的导入名称表中定位 IAT 槽；未命中退出 3（`E_VERIFY`） |
| `<EXPORT_NAME>`（本卡新增） | string，默认 `lab_export_target`；1–128 字符，`[A-Za-z0-9_@?$]` | `export_name` | `CSKF_EXPORT_NAME` | `CSKF_EXPORT_NAME_DEFAULT` | `--export-name` | 在本进程主模块导出表中定位 EAT 项；命中转发导出时拒绝改写并退出 3（`E_VERIFY`） |
| `<HOOK_FN>`（本卡新增） | enum，默认 `lab_iat_detour`；取 `lab_iat_detour`、`lab_eat_detour` | `hook_fn` | `CSKF_HOOK_FN` | `CSKF_HOOK_FN_DEFAULT` | `--hook-fn` | 从本文件 detour 注册表选择替换函数；IAT 路径取完整 VA，EAT 路径换算成 RVA；未知值退出 1（`E_ARG`） |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项：`--mode iat|eat|all`（默认 `all`，对应 `mode`、`CSKF_MODE`、`CSKF_MODE_DEFAULT`）、`--include-delay`（开关，默认 `false`，对应 `include_delay`、`CSKF_INCLUDE_DELAY`、`CSKF_INCLUDE_DELAY_DEFAULT`；仅在延迟 IAT 已解析时尝试改写）、`--selftest`（合成 PE 目录离线解析自检，不写内存）、`--help`（打印用法后退出 0，不读配置）。合并顺序为命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏；命令行已给出的字段标记为锁定，JSON 文件层不得覆盖。失败分类：未知参数/缺值/越界/枚举非法/显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）；其他 I/O 失败退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "module_name": "self",
  "import_name": "GetTickCount64",
  "export_name": "lab_export_target",
  "hook_fn": "lab_iat_detour",
  "mode": "all",
  "include_delay": false,
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；默认配置文件不存在时跳过 JSON 层并记 WARN；`module_name` 默认 `self` 表示当前主模块，改成具体 DLL 名时该 DLL 必须已在当前进程加载，程序不会替调用方 `LoadLibraryW`。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置不改写任何 PE 目录、不调用 `VirtualProtect`；`config.loaded` 只记最终选项名与级别，不打印配置文件原文；未知字段只记字段名（`config.unknown_field`，WARN）。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `iathook`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`（本卡 `bytes` 用于槽位宽度 8/4、目录字节数与延迟/绑定描述符计数）。事件名：`config.loaded`、`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`module.resolved`、`import.descriptors`、`import.slot`、`delay.descriptors`、`delay.slot`、`bound.descriptors`、`export.slot`、`export.forwarded`、`protect.armed`、`protect.restored`、`slot.patched`、`slot.verified`、`slot.restored`、`iat.hooked`、`eat.hooked`、`selftest.ok`、`fatal`。这些是**本程序自产日志**，不是系统遥测，也不等同于 Sysmon/ETW 事件。

一条虚构的成功流程日志示例（时间戳为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"iathook","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: module=self import=GetTickCount64 export=lab_export_target hook_fn=lab_iat_detour mode=all delay=0 log_level=INFO json=1"}
{"ts":"2026-12-23T08:00:00.102Z","level":"INFO","component":"iathook","event":"module.resolved","session_id":"","task_id":"","rc":0,"msg":"module resolved: self"}
{"ts":"2026-12-23T08:00:00.103Z","level":"INFO","component":"iathook","event":"import.slot","session_id":"","task_id":"","rc":0,"msg":"IAT slot found: dll=KERNEL32.dll name=GetTickCount64 hint=0 by_ordinal=0","bytes":8}
{"ts":"2026-12-23T08:00:00.105Z","level":"INFO","component":"iathook","event":"slot.patched","session_id":"","task_id":"","rc":0,"msg":"IAT slot patched and protection restored: detour=lab_iat_detour","bytes":8}
{"ts":"2026-12-23T08:00:00.106Z","level":"INFO","component":"iathook","event":"iat.hooked","session_id":"","task_id":"","rc":0,"msg":"IAT detour verified; slot restored and baseline call matched"}
{"ts":"2026-12-23T08:00:00.108Z","level":"INFO","component":"iathook","event":"export.slot","session_id":"","task_id":"","rc":0,"msg":"EAT entry found: name=lab_export_target ordinal=1 forwarded=0","bytes":4}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"iathook","event":"eat.hooked","session_id":"","task_id":"","rc":0,"msg":"EAT detour verified; original RVA restored and baseline call matched"}
```

条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；失败时最后一条为 `fatal`，`err` 含短码与原因。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg`/`err` 只含模块名、函数名、序号、宽度与错误短码，不含绝对地址、槽字节内容或密钥。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 合成 PE 目录用例全部通过；所选模式的钩子安装、验证、按备份恢复与基线复核全部完成 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；数值或布尔环境变量非法；`log_level`/`mode`/`hook_fn` 非枚举；`module_name`/`import_name`/`export_name` 长度或字符集非法；显式配置不存在或为目录；`GetModuleHandleW` 找不到 `<MODULE_NAME>`（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 配置文件读取的其他 I/O 失败；`VirtualProtect` 返回非权限类错误；`main` 兜底未预期 C++ 异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；JSON 字段类型不符、PE 头/目录越界、`<IMPORT_NAME>`/`<EXPORT_NAME>` 未找到、命中转发导出、EAT 下标越界、延迟槽未解析、写入后槽值或调用结果验证不符、恢复后基线不符（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件存在但打开被拒；`VirtualProtect` 在只读共享页或受保护页上返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`/`ERROR_WRITE_PROTECT`；本卡未使用 `E_AUTH` |

构建：`cl /nologo /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS IAT与EAT钩子与恢复.cpp kernel32.lib`（MSVC 19.3x x64 及以上，VS 2022 x64 工具集；Windows SDK 10.0.22621；仅依赖 `kernel32.lib`；输出 `IAT与EAT钩子与恢复.exe`，编译产物不提交）。

校验：`IAT与EAT钩子与恢复.exe --selftest`（离线只读校验：只解析程序内合成 PE 目录，不改真实内存；期望 `stdout` 输出 `selftest ok: import=3 ordinal=1 export=3 forwarder=1 delay=2 bound=1`、退出码 0；随后在隔离靶场运行默认模式，观察 `iat.hooked` 与 `eat.hooked`；`stderr` 可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// IAT与EAT钩子与恢复.cpp 第 n/13 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `IAT与EAT钩子与恢复.cpp`。第 1–2 段为常量、导出测试函数、日志与页保护守卫，第 3–4 段为 D02 配置解析与四层合并，第 5–9 段为 PE 目录解析、槽位定位与 RAII 恢复，第 10–11 段为 IAT/EAT 主流程，第 12–13 段为离线自检与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、编译开关、常量、导出测试函数与全局状态

本段给出 `IAT与EAT钩子与恢复.cpp` 的编译前提、PE 结构常量与自证数据：`lab_export_target`/`lab_export_helper` 用 `__declspec(dllexport)` 让主 EXE 拥有真实导出目录，`lab_iat_detour`/`lab_eat_detour` 作为 `<HOOK_FN>` 的可选 detour，命中计数与偏置用 `volatile` 防止优化消除验证调用。`Options` 保存四层合并结果及命令行锁定标记，`CardError` 统一承载 D02 退出码与短码。

```cpp
// IAT与EAT钩子与恢复.cpp 第 1/13 段：文件头、编译开关、常量、导出测试函数与全局状态
// IAT/EAT Hook 与恢复 —— R-C2X-201 单文件教学实现（仅当前进程 / 已授权隔离靶场）
// 用途：在当前进程内定位 IAT/EAT 槽位，VirtualProtect 改可写后写入 detour，
//       验证命中后按备份恢复原保护与原值；只读枚举延迟导入与绑定导入，识别转发导出。
// 输入：--config/CSKF_CONFIG（D02 四层配置）、--module-name、--import-name、
//       --export-name、--hook-fn、--mode、--include-delay、--log-level、--selftest、--help。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64。
// 输出：stderr 上 D02 JSON Lines 日志，stdout 上 --selftest/--help 摘要；退出码 0–4。
// 边界：不跨进程、不写系统 DLL、不写磁盘 PE、不联网；目标均为本文件自建导出/导入。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：VirtualProtect/GetModuleHandleExW 等声明要求
#endif
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <stdexcept>
#include <string>
#include <vector>

// PE32+ 按序号导入/导出的最高位标志；显式定义以免旧 SDK 宏名差异
#ifndef IMAGE_ORDINAL_FLAG64
#define IMAGE_ORDINAL_FLAG64 0x8000000000000000ULL
#endif
#ifndef IMAGE_ORDINAL64
#define IMAGE_ORDINAL64(Ordinal) ((Ordinal) & 0xFFFFULL)
#endif
constexpr DWORD kDlAttrRva = 1;             // ImgDelayDescr.grAttrs 的 dlattrRva：字段为 RVA
constexpr size_t kMaxJsonBytes = 1u << 20;  // D02：配置文件上限 1 MiB
constexpr size_t kMaxName = 260;            // 模块名/路径上限，与 D02 path 约束一致
constexpr size_t kMaxSymbol = 128;          // 导入/导出名长度上限
constexpr size_t kMaxThunks = 4096;         // 单个描述符的名称/槽位扫描上限，防御损坏 PE 死循环
constexpr ULONGLONG kDetourTick = 0x0000000123456789ULL;  // IAT detour 的确定性测试返回值
constexpr DWORD kExportProbe = 0x00001234u;               // EAT 验证用固定入参
constexpr DWORD kExportBias = 7u;                         // 自建导出函数的基线偏置
constexpr DWORD kDetourMask = 0x00005A5Au;                // EAT detour 的异或掩码

// ImgDelayDescr：延迟导入目录项，PE32+ 下仍为 8 个 DWORD（字段可为 RVA 或绝对 VA）
struct LabImgDelayDescr {
    DWORD grAttrs; DWORD szName; DWORD phmod; DWORD pIAT;
    DWORD pINT; DWORD pBoundIAT; DWORD pUnloadIAT; DWORD dwTimeStamp;
};

// 四层配置合并后的最终选项；lock* 标记命令行显式给出，禁止 JSON 层覆盖
struct Options {
    std::string moduleName, importName, exportName, hookFn, mode, configFile;
    std::string logLevelText;       // 命令行显式给出的日志级别原始文本
    int logLevel = 1;               // INFO
    bool includeDelay = false;
    bool lockModule = false, lockImport = false, lockExport = false, lockHook = false;
    bool lockMode = false, lockDelay = false, lockLevel = false;
    bool configExplicit = false;
};

// CardError：受控错误类型，code 取 D02 退出码 0–4，shortCode 为 E_* 短码
struct CardError : std::runtime_error {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, const std::string& d)
        : std::runtime_error(d), code(c), shortCode(sc), detail(d) {}
};

// 自建主模块导出：使主 EXE 的 IMAGE_DIRECTORY_ENTRY_EXPORT 非空，供 EAT 路径自证
extern "C" __declspec(dllexport) DWORD WINAPI lab_export_target(DWORD v) {
    return v + kExportBias;  // 基线行为：固定偏置，验证恢复后调用结果回到原状
}
extern "C" __declspec(dllexport) DWORD WINAPI lab_export_helper(DWORD v) {
    return v ^ 0x0F0Fu;  // 相邻导出项，用于核对 EAT 数组下标与 Name/Ordinal 对齐
}
static volatile LONG g_iatDetourHits = 0;   // IAT detour 命中计数
static volatile LONG g_eatDetourHits = 0;   // EAT detour 命中计数
static int g_logLevel = 1;                  // 全局日志阈值，供所有辅助函数按 D02 过滤

// lab_iat_detour：<HOOK_FN>=lab_iat_detour 时写入 IAT 槽的替换函数；返回确定性测试值
static ULONGLONG WINAPI lab_iat_detour() {
    InterlockedIncrement(&g_iatDetourHits);  // 计数用于确认调用经过槽位而非原函数
    return kDetourTick;                      // 固定返回值，不含真实时间或主机信息
}
// lab_eat_detour：<HOOK_FN>=lab_eat_detour 时写入 EAT 项的替换函数；返回异或结果
static DWORD WINAPI lab_eat_detour(DWORD v) {
    InterlockedIncrement(&g_eatDetourHits);
    return v ^ kDetourMask;                  // 与基线 v+kExportBias 区分，便于恢复核验
}
// callImportedTick：经主模块 IAT 调用 GetTickCount64；外部导入不被内联，必然走槽位
static ULONGLONG callImportedTick() {
    return GetTickCount64();  // 链接器生成 call qword ptr [__imp_GetTickCount64]
}
```

条件：见卡头前提；`__declspec(dllexport)` 必须作用在主 EXE 内，编译后主模块才有非空导出目录；`callImportedTick` 依赖 `/O2` 下仍保留 DLL 导入调用（外部 kernel32 符号不会内联）。
检测/噪声：本段只定义函数与全局状态，不执行写槽或改保护；导出测试函数出现在主模块导出目录及 Sysmon 1/4688 的进程创建记录中，detour 地址与主模块同映像，不产生模块外指向。

### 2. 日志、错误文本、页保护写入守卫与槽位日志

本段实现 D02 第 4 节 JSON Lines 日志（固定字段齐全、`msg` 转义、按级别过滤）、Win32 错误文本转换，以及 `PageWriteGuard` 与 `SlotJournal`：前者用 `VirtualProtect` 临时放开目标页并在析构恢复原保护，后者记录每个被改槽的地址、宽度与原始字节以保证逆序回滚。权限类失败映射为 `E_PERM`（4），其余页保护失败映射为 `E_INTERNAL`（2）。

```cpp
// IAT与EAT钩子与恢复.cpp 第 2/13 段：日志、错误文本、页保护写入守卫与槽位日志
#include <chrono>
#include <ctime>
#include <sstream>

// jsonEscape：转义单行日志字符串中的引号、反斜杠与控制字符，避免破坏 JSON Lines
static std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (unsigned char c : s) {
        if (c == '"') out += "\\\"";
        else if (c == '\\') out += "\\\\";
        else if (c < 0x20) { char b[8]; std::snprintf(b, sizeof b, "\\u%04x", c); out += b; }
        else out += static_cast<char>(c);
    }
    return out;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（带 Z），供 D02 日志 ts 字段使用
static std::string utcNow() {
    const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    const std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    gmtime_s(&utc, &sec);
    char buf[40];
    std::snprintf(buf, sizeof buf, "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec,
                  static_cast<long long>(ms % 1000));
    return buf;
}
// emitLog：向 stderr 输出一条 D02 JSON Lines；level 取 0=DEBUG/1=INFO/2=WARN/3=ERROR
static void emitLog(int level, const char* event, int rc, const std::string& msg,
                    const char* err = nullptr, long long bytes = -1) {
    static const char* kLevels[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    if (level < g_logLevel || level < 0 || level > 3) return;  // 低于阈值不写
    std::string m = msg.size() > 256 ? msg.substr(0, 256) : msg;  // D02：msg ≤256 字符
    std::ostringstream os;
    os << "{\"ts\":\"" << utcNow() << "\",\"level\":\"" << kLevels[level]
       << "\",\"component\":\"iathook\",\"event\":\"" << event
       << "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" << rc
       << ",\"msg\":\"" << jsonEscape(m) << "\"";
    if (err) os << ",\"err\":\"" << jsonEscape(err) << "\"";     // 可选：短码加原因
    if (bytes >= 0) os << ",\"bytes\":" << bytes;                // 可选：槽位宽度或目录计数
    os << "}\n";
    std::fputs(os.str().c_str(), stderr);  // 单行输出，不写绝对地址与槽内容
}
// winErr：把 GetLastError 转为可读文本，用于 fatal/err 字段；不含主机与路径隐私
static std::string winErr(DWORD e) {
    char* raw = nullptr;
    FormatMessageA(FORMAT_MESSAGE_ALLOCATE_BUFFER | FORMAT_MESSAGE_FROM_SYSTEM |
                   FORMAT_MESSAGE_IGNORE_INSERTS, nullptr, e, 0,
                   reinterpret_cast<LPSTR>(&raw), 0, nullptr);
    std::string s = raw ? raw : "unknown Win32 error";
    if (raw) LocalFree(raw);
    while (!s.empty() && (s.back() == '\r' || s.back() == '\n')) s.pop_back();
    return s;
}
// PageWriteGuard：把 [addr, addr+len) 所在页临时改为 PAGE_READWRITE，析构按旧保护恢复
class PageWriteGuard {
public:
    PageWriteGuard() = default;
    ~PageWriteGuard() { restore(); }  // 异常栈展开时同样恢复原保护
    PageWriteGuard(const PageWriteGuard&) = delete;
    PageWriteGuard& operator=(const PageWriteGuard&) = delete;
    // arm：调用 VirtualProtect；只读共享页或受保护页被拒时抛出 E_PERM(4)
    void arm(void* addr, size_t len, const char* tag) {
        if (armed_) return;
        if (!VirtualProtect(addr, len, PAGE_READWRITE, &old_)) {
            DWORD e = GetLastError();
            bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS ||
                         e == ERROR_WRITE_PROTECT);
            throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL",
                            std::string("VirtualProtect failed on ") + tag + ": " + winErr(e));
        }
        addr_ = addr; len_ = len; armed_ = true;
        emitLog(1, "protect.armed", 0, std::string("page writable: ") + tag);
    }
    // restore：用 arm 返回的 old_ 还原保护；失败记 WARN，不覆盖既有错误
    void restore() {
        if (!armed_) return;
        DWORD dummy = 0;
        BOOL ok = VirtualProtect(addr_, len_, old_, &dummy);
        armed_ = false;
        emitLog(ok ? 1 : 2, "protect.restored", ok ? 0 : 4,
                ok ? "original page protection restored" : "failed to restore protection",
                ok ? nullptr : "E_PERM: VirtualProtect restore failed");
    }
private:
    void* addr_ = nullptr;
    size_t len_ = 0;
    DWORD old_ = 0;
    bool armed_ = false;
};
```

条件：见卡头前提；`VirtualProtect` 作用于覆盖槽位的整页，调用方传入的 `len` 为槽位实际宽度（IAT 8 字节、EAT 4 字节）；只读共享页写失败按 `E_PERM` 退出。
检测/噪声：`protect.armed`/`protect.restored` 对应 ETW-TI 的 `NtProtectVirtualMemory`（需消费权限）及 `.rdata` 页保护翻转；本程序自产日志不记录虚拟地址，宿主侧可采样 `VirtualQuery` 的 `Protect` 变化。

### 3. 严格 JSON 对象读取器：UTF-8、重复键与未知值跳过

本段实现 D02 第 3 节配置文件的最小严格解析器：拒绝 UTF-8 BOM、非法 UTF-8、超 1 MiB、重复键、尾随内容与顶层非对象；值支持字符串、数字、布尔、`null`，嵌套对象/数组由 `skipValue` 跳过以兼容未知字段而不改变其行为。解析失败返回 `E_JSON`（3），调用方再按期望类型做字段校验（不符归 `E_VERIFY`）。

```cpp
// IAT与EAT钩子与恢复.cpp 第 3/13 段：严格 JSON 对象读取器
#include <cerrno>
#include <cmath>

// JsonField：扁平顶层字段值；未知嵌套值直接跳过，不进入结果表
struct JsonField {
    enum Type { Str, Num, Bool, Null } type = Null;
    std::string s;
    double num = 0;
    bool b = false;
};
// JsonReader：RFC 8259 子集解析器，严格顺序扫描；所有方法失败返回 false
class JsonReader {
public:
    explicit JsonReader(const std::string& t) : t_(t) {}
    // parse：解析顶层对象；err 返回简短错误原因，重复键与非法 UTF-8 均拒绝
    bool parse(std::map<std::string, JsonField>& out, std::string& err) {
        if (t_.size() > kMaxJsonBytes) { err = "config exceeds 1 MiB"; return false; }
        if (t_.size() >= 3 && static_cast<unsigned char>(t_[0]) == 0xEF &&
            static_cast<unsigned char>(t_[1]) == 0xBB &&
            static_cast<unsigned char>(t_[2]) == 0xBF) { err = "UTF-8 BOM"; return false; }
        if (!validUtf8(t_)) { err = "invalid UTF-8"; return false; }
        ws();
        if (!consume('{')) { err = "top-level must be object"; return false; }
        ws();
        if (consume('}')) { ws(); return p_ == t_.size(); }
        for (;;) {
            ws();
            std::string key;
            if (!str(key)) { err = "invalid object key"; return false; }
            ws();
            if (!consume(':')) { err = "missing colon"; return false; }
            ws();
            JsonField v;
            if (!value(v, 0)) { err = "invalid value"; return false; }
            if (!out.emplace(key, v).second) { err = "duplicate key"; return false; }
            ws();
            if (consume('}')) break;       // 对象结束
            if (!consume(',')) { err = "missing comma"; return false; }
        }
        ws();
        if (p_ != t_.size()) { err = "trailing content"; return false; }
        return true;
    }
private:
    const std::string& t_;
    size_t p_ = 0;
    void ws() { while (p_ < t_.size() && (t_[p_] == ' ' || t_[p_] == '\t' ||
                                          t_[p_] == '\r' || t_[p_] == '\n')) ++p_; }
    bool consume(char c) { if (p_ < t_.size() && t_[p_] == c) { ++p_; return true; } return false; }
    // validUtf8：逐字节校验 UTF-8 序列长度与续字节范围，拒绝非法编码与孤立代理
    static bool validUtf8(const std::string& s) {
        size_t i = 0;
        while (i < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[i]);
            size_t n = c < 0x80 ? 1 : (c >= 0xC2 && c <= 0xDF) ? 2 :
                       (c >= 0xE0 && c <= 0xEF) ? 3 : (c >= 0xF0 && c <= 0xF4) ? 4 : 0;
            if (!n || i + n > s.size()) return false;
            for (size_t k = 1; k < n; ++k)
                if ((static_cast<unsigned char>(s[i + k]) & 0xC0) != 0x80) return false;
            i += n;
        }
        return true;
    }
    // hex4：解析 \uXXXX 四位十六进制，失败返回 -1
    static int hex4(const std::string& s, size_t pos) {
        int v = 0;
        for (size_t i = 0; i < 4; ++i) {
            char c = s[pos + i];
            int d = c >= '0' && c <= '9' ? c - '0' :
                    c >= 'a' && c <= 'f' ? c - 'a' + 10 :
                    c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
            if (d < 0) return -1;
            v = (v << 4) | d;
        }
        return v;
    }
    // str：解析 JSON 字符串并把 \uXXXX 编码成 UTF-8；拒绝未转义控制字符
    bool str(std::string& out) {
        if (!consume('"')) return false;
        out.clear();
        while (p_ < t_.size()) {
            unsigned char c = static_cast<unsigned char>(t_[p_++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p_ >= t_.size()) return false;
            char e = t_[p_++];
            switch (e) {
                case '"': out += '"'; break;  case '\\': out += '\\'; break;
                case '/': out += '/'; break;  case 'b': out += '\b'; break;
                case 'f': out += '\f'; break;  case 'n': out += '\n'; break;
                case 'r': out += '\r'; break;  case 't': out += '\t'; break;
                case 'u': {
                    if (p_ + 4 > t_.size()) return false;
                    int cp = hex4(t_, p_);
                    if (cp < 0) return false;
                    p_ += 4;
                    if (cp >= 0xD800 && cp <= 0xDBFF && p_ + 6 <= t_.size() &&
                        t_[p_] == '\\' && t_[p_ + 1] == 'u') {
                        int lo = hex4(t_, p_ + 2);
                        if (lo >= 0xDC00 && lo <= 0xDFFF) {
                            cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                            p_ += 6;
                        }
                    }
                    if (cp < 0x80) out += static_cast<char>(cp);
                    else if (cp < 0x800) { out += static_cast<char>(0xC0 | (cp >> 6));
                                           out += static_cast<char>(0x80 | (cp & 0x3F)); }
                    else if (cp <= 0xFFFF) { out += static_cast<char>(0xE0 | (cp >> 12));
                                             out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                                             out += static_cast<char>(0x80 | (cp & 0x3F)); }
                    else { out += static_cast<char>(0xF0 | (cp >> 18));
                           out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
                           out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
                           out += static_cast<char>(0x80 | (cp & 0x3F)); }
                    break;
                }
                default: return false;
            }
        }
        return false;  // 未闭合字符串
    }
    // num：按 RFC 8259 语法读取数字并转换 double；拒绝 nan/inf 与溢出
    bool num(double& out) {
        size_t start = p_;
        if (p_ < t_.size() && t_[p_] == '-') ++p_;
        if (p_ >= t_.size()) return false;
        if (t_[p_] == '0') ++p_;
        else if (t_[p_] >= '1' && t_[p_] <= '9') { while (p_ < t_.size() && std::isdigit(static_cast<unsigned char>(t_[p_]))) ++p_; }
        else return false;
        if (p_ < t_.size() && t_[p_] == '.') {
            ++p_;
            if (p_ >= t_.size() || !std::isdigit(static_cast<unsigned char>(t_[p_]))) return false;
            while (p_ < t_.size() && std::isdigit(static_cast<unsigned char>(t_[p_]))) ++p_;
        }
        if (p_ < t_.size() && (t_[p_] == 'e' || t_[p_] == 'E')) {
            ++p_;
            if (p_ < t_.size() && (t_[p_] == '+' || t_[p_] == '-')) ++p_;
            if (p_ >= t_.size() || !std::isdigit(static_cast<unsigned char>(t_[p_]))) return false;
            while (p_ < t_.size() && std::isdigit(static_cast<unsigned char>(t_[p_]))) ++p_;
        }
        out = std::strtod(t_.substr(start, p_ - start).c_str(), nullptr);
        return std::isfinite(out);
    }
    // skipValue：递归跳过未知字段的嵌套对象/数组，depth 限制防御恶意深嵌套
    bool skipValue(int depth) {
        if (depth > 32) return false;
        ws();
        if (p_ >= t_.size()) return false;
        char c = t_[p_];
        if (c == '"') { std::string tmp; return str(tmp); }
        if (c == '{' || c == '[') {
            char close = c == '{' ? '}' : ']';
            ++p_; ws();
            if (consume(close)) return true;
            for (;;) {
                if (c == '{') { std::string k; ws(); if (!str(k)) return false; ws(); if (!consume(':')) return false; }
                if (!skipValue(depth + 1)) return false;
                ws();
                if (consume(close)) return true;
                if (!consume(',')) return false;
            }
        }
        JsonField tmp;
        return value(tmp, depth);
    }
    // value：分发到字符串/数字/布尔/null 或递归 skipValue
    bool value(JsonField& v, int depth) {
        if (p_ >= t_.size()) return false;
        char c = t_[p_];
        if (c == '"') { v.type = JsonField::Str; return str(v.s); }
        if (c == 't' && t_.compare(p_, 4, "true") == 0) { p_ += 4; v.type = JsonField::Bool; v.b = true; return true; }
        if (c == 'f' && t_.compare(p_, 5, "false") == 0) { p_ += 5; v.type = JsonField::Bool; v.b = false; return true; }
        if (c == 'n' && t_.compare(p_, 4, "null") == 0) { p_ += 4; v.type = JsonField::Null; return true; }
        if (c == '-' || (c >= '0' && c <= '9')) { v.type = JsonField::Num; return num(v.num); }
        if (c == '{' || c == '[') { return skipValue(depth); }
        return false;
    }
};
```

条件：配置文件 ≤1 MiB、UTF-8 无 BOM、顶层对象；未知字段允许嵌套但深度 ≤32，解析时跳过并仅记字段名。
检测/噪声：纯字符串解析，不访问 PE 内存、不调用 `VirtualProtect`；`E_JSON`/`E_VERIFY` 失败只写 `fatal` 日志，不打印配置内容。

### 4. 命令行参数解析与四层配置合并

本段按 D02 第 3.2 节实现命令行解析、配置文件定位与四层合并：优先级为命令行 > `CSKF_*` 环境变量（非空生效）> JSON 字段 > 编译期默认宏。数值/布尔环境变量解析失败归 `E_VERIFY`（3），必填项格式、枚举与路径越界归 `E_ARG`（1），显式配置不存在归 `E_ARG`（1），配置读取被拒归 `E_PERM`（4）；未知字段只记字段名并忽略。

```cpp
// IAT与EAT钩子与恢复.cpp 第 4/13 段：命令行参数解析与四层配置合并
#ifndef CSKF_MODULE_NAME_DEFAULT
#define CSKF_MODULE_NAME_DEFAULT "self"             // 仅靶场默认：当前主模块
#endif
#ifndef CSKF_IMPORT_NAME_DEFAULT
#define CSKF_IMPORT_NAME_DEFAULT "GetTickCount64"   // 仅靶场默认：主模块 IAT 中的系统导入
#endif
#ifndef CSKF_EXPORT_NAME_DEFAULT
#define CSKF_EXPORT_NAME_DEFAULT "lab_export_target"  // 仅靶场默认：本文件自建导出
#endif
#ifndef CSKF_HOOK_FN_DEFAULT
#define CSKF_HOOK_FN_DEFAULT "lab_iat_detour"       // 仅靶场默认：内置 detour 注册表项
#endif
#ifndef CSKF_MODE_DEFAULT
#define CSKF_MODE_DEFAULT "all"
#endif
#ifndef CSKF_INCLUDE_DELAY_DEFAULT
#define CSKF_INCLUDE_DELAY_DEFAULT "false"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

// validSymbol：校验导入/导出名字符集；`#N` 形式用于按序号导入
static bool validSymbol(const std::string& s, bool allowOrdinal) {
    if (s.empty() || s.size() > kMaxSymbol) return false;
    if (allowOrdinal && s[0] == '#') {
        if (s.size() < 2 || s.size() > 6) return false;
        for (size_t i = 1; i < s.size(); ++i)
            if (!std::isdigit(static_cast<unsigned char>(s[i]))) return false;
        return std::strtoul(s.c_str() + 1, nullptr, 10) <= 0xFFFF;
    }
    for (char c : s)
        if (!(std::isalnum(static_cast<unsigned char>(c)) || c == '_' ||
              c == '@' || c == '?' || c == '$')) return false;
    return true;
}
// parseBool：D02 布尔环境变量与 JSON 布尔的公共校验，仅接受 true/false/1/0
static bool parseBool(const std::string& s, bool& out) {
    if (s == "true" || s == "1") { out = true; return true; }
    if (s == "false" || s == "0") { out = false; return true; }
    return false;
}
// parseArgs：读取命令行并锁定显式给出的字段；未知参数、缺值或非法值抛 E_ARG(1)
static void parseArgs(int argc, char** argv, Options& o, bool& help, bool& selftest) {
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help") { help = true; continue; }
        if (a == "--selftest") { selftest = true; continue; }
        if (a == "--include-delay") { o.includeDelay = true; o.lockDelay = true; continue; }
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + name);
            return argv[++i];
        };
        if (a == "--config") { o.configFile = need(a.c_str()); o.configExplicit = true; }
        else if (a == "--module-name") { o.moduleName = need(a.c_str()); o.lockModule = true; }
        else if (a == "--import-name") { o.importName = need(a.c_str()); o.lockImport = true; }
        else if (a == "--export-name") { o.exportName = need(a.c_str()); o.lockExport = true; }
        else if (a == "--hook-fn") { o.hookFn = need(a.c_str()); o.lockHook = true; }
        else if (a == "--mode") { o.mode = need(a.c_str()); o.lockMode = true; }
        else if (a == "--log-level") { o.logLevel = -1; o.logLevelText = need(a.c_str()); o.lockLevel = true; }
        else throw CardError(1, "E_ARG", "unknown argument: " + a.substr(0, 64));
    }
}
// envOr：读取非空 CSKF_* 环境变量，未设置或为空时回退 fallback
static std::string envOr(const char* key, const char* fallback) {
    const char* v = std::getenv(key);
    return (v && *v) ? std::string(v) : std::string(fallback);
}
// loadConfig：按命令行 > 环境 > JSON > 编译宏合并并校验；返回是否加载了 JSON 文件
static bool loadConfig(Options& o) {
    const std::string cfgPath = o.configExplicit ? o.configFile : envOr("CSKF_CONFIG", CSKF_CONFIG_DEFAULT);
    if (cfgPath.empty() || cfgPath.size() > kMaxName)
        throw CardError(1, "E_ARG", "invalid config path length");
    std::map<std::string, JsonField> fields;
    bool loaded = false;
    FILE* f = std::fopen(cfgPath.c_str(), "rb");
    if (f) {
        std::string text;
        char buf[4096];
        size_t n;
        while ((n = std::fread(buf, 1, sizeof buf, f)) > 0) text.append(buf, n);
        std::fclose(f);
        std::string err;
        if (!JsonReader(text).parse(fields, err))
            throw CardError(3, "E_JSON", "config parse failed: " + err);
        loaded = true;
    } else if (o.configExplicit) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 1,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_ARG",
                        "explicit config unavailable: " + winErr(e));
    } else {
        emitLog(2, "config.default_missing", 0, "default config not found; JSON layer skipped");
    }
    // 未知字段只记字段名与一次 WARN，不打印字段值（D02 第 3.2 节）
    static const char* kKnown[] = {"module_name", "import_name", "export_name", "hook_fn",
                                   "mode", "include_delay", "log_level"};
    for (const auto& kv : fields) {
        bool known = false;
        for (const char* k : kKnown)
            if (kv.first == k) { known = true; break; }
        if (!known)
            emitLog(2, "config.unknown_field", 0, "unknown config field ignored: " + kv.first.substr(0, 64));
    }
    // 以下按四层优先级合并：命令行锁定 > 环境非空 > JSON 字段类型匹配 > 编译默认宏
    auto pick = [&](const char* envKey, const char* jsonKey, const char* def,
                    bool locked, const std::string& cliValue) -> std::string {
        if (locked) return cliValue;
        const char* ev = std::getenv(envKey);
        if (ev && *ev) return std::string(ev);
        auto it = fields.find(jsonKey);
        if (it != fields.end()) {
            if (it->second.type != JsonField::Str)
                throw CardError(3, "E_VERIFY", std::string("JSON field must be string: ") + jsonKey);
            return it->second.s;
        }
        return def;
    };
    o.moduleName = pick("CSKF_MODULE_NAME", "module_name", CSKF_MODULE_NAME_DEFAULT, o.lockModule, o.moduleName);
    o.importName = pick("CSKF_IMPORT_NAME", "import_name", CSKF_IMPORT_NAME_DEFAULT, o.lockImport, o.importName);
    o.exportName = pick("CSKF_EXPORT_NAME", "export_name", CSKF_EXPORT_NAME_DEFAULT, o.lockExport, o.exportName);
    o.hookFn     = pick("CSKF_HOOK_FN", "hook_fn", CSKF_HOOK_FN_DEFAULT, o.lockHook, o.hookFn);
    o.mode       = pick("CSKF_MODE", "mode", CSKF_MODE_DEFAULT, o.lockMode, o.mode);
    // 日志级别为整数枚举，单独按四层合并并校验
    std::string lvl = o.lockLevel ? o.logLevelText : envOr("CSKF_LOG_LEVEL", "");
    if (!o.lockLevel && lvl.empty()) {
        auto it = fields.find("log_level");
        if (it != fields.end()) {
            if (it->second.type != JsonField::Str)
                throw CardError(3, "E_VERIFY", "JSON field must be string: log_level");
            lvl = it->second.s;
        } else lvl = CSKF_LOG_LEVEL_DEFAULT;
    }
    if (lvl == "DEBUG") o.logLevel = 0;
    else if (lvl == "INFO") o.logLevel = 1;
    else if (lvl == "WARN") o.logLevel = 2;
    else if (lvl == "ERROR") o.logLevel = 3;
    else throw CardError(1, "E_ARG", "invalid log_level");
    // include_delay：命令行 > 环境 > JSON 布尔 > 编译默认
    if (!o.lockDelay) {
        std::string d = envOr("CSKF_INCLUDE_DELAY", "");
        if (!d.empty()) {
            if (!parseBool(d, o.includeDelay)) throw CardError(3, "E_VERIFY", "invalid CSKF_INCLUDE_DELAY");
        } else {
            auto it = fields.find("include_delay");
            if (it != fields.end()) {
                if (it->second.type != JsonField::Bool)
                    throw CardError(3, "E_VERIFY", "JSON field must be bool: include_delay");
                o.includeDelay = it->second.b;
            } else if (!parseBool(CSKF_INCLUDE_DELAY_DEFAULT, o.includeDelay))
                throw CardError(3, "E_VERIFY", "invalid CSKF_INCLUDE_DELAY_DEFAULT");
        }
    }
    // 最终取值校验：不确定项在写任何内存之前拒绝
    if (o.moduleName.empty() || o.moduleName.size() > kMaxName)
        throw CardError(1, "E_ARG", "invalid module_name");
    if (!validSymbol(o.importName, true)) throw CardError(1, "E_ARG", "invalid import_name");
    if (!validSymbol(o.exportName, false)) throw CardError(1, "E_ARG", "invalid export_name");
    if (o.hookFn != "lab_iat_detour" && o.hookFn != "lab_eat_detour")
        throw CardError(1, "E_ARG", "unknown hook_fn");
    if (o.mode != "iat" && o.mode != "eat" && o.mode != "all")
        throw CardError(1, "E_ARG", "unknown mode");
    g_logLevel = o.logLevel;
    emitLog(1, "config.loaded", 0,
            "config loaded: module=" + o.moduleName + " import=" + o.importName +
            " export=" + o.exportName + " hook_fn=" + o.hookFn + " mode=" + o.mode +
            " delay=" + (o.includeDelay ? "1" : "0") + " log_level=" + lvl +
            (loaded ? " json=1" : " json=0"));
    return loaded;
}
```

条件：见卡头前提；显式 `--config` 指向不存在文件退出 1（`E_ARG`），存在但打开被拒退出 4（`E_PERM`）；默认 `./cskf.json` 不存在时跳过 JSON 层并记 `config.default_missing`（WARN）。
检测/噪声：`config.loaded` 与 `config.unknown_field` 只含选项名与级别，不含配置原文、凭据或地址；本段不改任何 PE 目录。

### 5. PE 头、目录与 RVA/VA 转换基础

本段为后续 IAT/EAT/延迟/绑定解析提供公共只读原语：`getNtHeaders` 校验 DOS/NT 签名与 PE32+ Magic，`getDir` 取目录 RVA/Size，`isMappedRva` 确认范围落在映像头或节区内，`rvaPtr` 完成 RVA 到当前映像指针的换算，`readCstr`/`readWstr` 安全读取以 NUL 结尾的名称。所有函数都接收显式 `base` 指针，因此同一套代码既能处理真实加载模块，也能处理 `--selftest` 的合成 PE 映像。

```cpp
// IAT与EAT钩子与恢复.cpp 第 5/13 段：PE 头、目录与 RVA/VA 转换基础
// getNtHeaders：校验 DOS/PE 签名与 PE32+ 可选头；不合法返回 nullptr
static const IMAGE_NT_HEADERS64* getNtHeaders(const uint8_t* base) {
    if (!base) return nullptr;
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return nullptr;
    if (dos->e_lfanew < 0 || static_cast<size_t>(dos->e_lfanew) > (1u << 20)) return nullptr;
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return nullptr;
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return nullptr;
    if (nt->OptionalHeader.NumberOfRvaAndSizes < 16) return nullptr;  // 需覆盖延迟/绑定导入目录索引
    return nt;
}
// getDir：返回指定目录的 RVA 与大小；越界或空目录返回 nullptr
static const IMAGE_DATA_DIRECTORY* getDir(const uint8_t* base, int index) {
    const auto* nt = getNtHeaders(base);
    if (!nt || index < 0 || index >= 16) return nullptr;
    const auto& d = nt->OptionalHeader.DataDirectory[index];
    if (d.VirtualAddress == 0 || d.Size == 0) return nullptr;
    return &d;
}
// isMappedRva：核对 [rva, rva+len) 落在 SizeOfImage 且位于映像头或某个节区虚拟范围内
static bool isMappedRva(const uint8_t* base, uint64_t rva, size_t len = 1) {
    const auto* nt = getNtHeaders(base);
    if (!nt) return false;
    const auto& oh = nt->OptionalHeader;
    if (rva > oh.SizeOfImage || len > oh.SizeOfImage - rva) return false;
    if (rva < oh.SizeOfHeaders && rva + len <= oh.SizeOfHeaders) return true;
    const auto* sec = IMAGE_FIRST_SECTION(nt);
    for (WORD i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        uint64_t start = sec[i].VirtualAddress;
        uint64_t span = std::max(sec[i].VirtualSize, sec[i].SizeOfRawData);
        if (span > 0 && rva >= start && rva - start + len <= span) return true;
    }
    return false;
}
// rvaPtr：把已校验的 RVA 换算为当前映像内指针；越界返回 nullptr
static const uint8_t* rvaPtr(const uint8_t* base, uint64_t rva, size_t len = 1) {
    return isMappedRva(base, rva, len) ? base + rva : nullptr;
}
// readCstr：从映像指针读取 ANSI NUL 结尾字符串，maxLen 限制防御未终止字符串
static std::string readCstr(const uint8_t* p, size_t maxLen = kMaxSymbol) {
    if (!p) return "";
    std::string s;
    for (size_t i = 0; i < maxLen; ++i) {
        if (!p[i]) return s;
        s += static_cast<char>(p[i]);
    }
    return "";
}
// readWstr：从映像指针读取 UTF-16LE NUL 结尾字符串，用于模块名核对
static std::string readWstr(const uint8_t* p, size_t maxLen = kMaxName) {
    if (!p) return "";
    std::string s;
    for (size_t i = 0; i < maxLen; ++i) {
        uint16_t u = static_cast<uint16_t>(p[2 * i]) | (static_cast<uint16_t>(p[2 * i + 1]) << 8);
        if (!u) return s;
        s += (u < 0x80) ? static_cast<char>(u) : '?';  // 模块名仅作 ASCII 比对
    }
    return "";
}
```

条件：仅处理 PE32+ 映像；目录索引 0–15 齐全（`NumberOfRvaAndSizes >= 16`），`isMappedRva` 不访问磁盘文件、不做节区对齐修正。
检测/噪声：纯只读解析，无独立系统行为，随主流程（IAT/EAT 解析与 `--selftest`）触发，不产生额外事件。

### 6. IAT 解析：导入描述符、INT/IAT 与名字/序号定位

本段实现清单行的 IAT 主链：`GetModuleHandleW(<MODULE_NAME>)` 解析模块基址后，遍历 `IMAGE_IMPORT_DESCRIPTOR`，以 `OriginalFirstThunk`（为 0 时回退 `FirstThunk`）取名字或序号，再在平行的 `FirstThunk` 中定位 8 字节槽。支持 `<IMPORT_NAME>` 的 `#N` 按序号写法与 `IMAGE_ORDINAL_FLAG64` 判定；未命中返回 `E_VERIFY`（3），模块未加载由 `resolveModule` 返回 `E_NOT_FOUND`（1）。

```cpp
// IAT与EAT钩子与恢复.cpp 第 6/13 段：IAT 解析与模块定位
// ImportHit：一次 IAT 命中的完整上下文，含导入 DLL、名字/序号、INT/IAT 槽指针与原值
struct ImportHit {
    std::string dll;
    uint16_t hint = 0;
    uint16_t ordinal = 0;
    bool byOrdinal = false;
    bool intFallback = false;       // OriginalFirstThunk 为 0，回退 FirstThunk 取名
    ULONGLONG* intSlot = nullptr;
    ULONGLONG* iatSlot = nullptr;
    uint64_t original = 0;
};
// resolveModule：把 <MODULE_NAME> 解析成当前进程已加载模块基址；不加载新 DLL
static HMODULE resolveModule(const std::string& name) {
    HMODULE h = nullptr;
    if (name == "self") {
        h = GetModuleHandleW(nullptr);  // 主 EXE 映像基址
    } else if (name.size() <= kMaxName) {
        std::vector<wchar_t> wide(name.size() + 1, 0);
        for (size_t i = 0; i < name.size(); ++i)
            wide[i] = static_cast<wchar_t>(static_cast<unsigned char>(name[i]));
        h = GetModuleHandleW(wide.data());
        if (!h) h = GetModuleHandleA(name.c_str());  // ANSI 回退，兼容大小写与短名
        // GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT：只取句柄，不增加引用计数
        HMODULE tmp = nullptr;
        if (!h && GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                                     wide.data(), &tmp)) h = tmp;
    }
    if (!h) throw CardError(1, "E_NOT_FOUND", "module not loaded in current process: " + name.substr(0, 64));
    return h;
}
// matchImportName：名字或 `#序号` 与 INT 项比较；thunkIsVa 用于延迟导入 grAttrs=0 的绝对 VA 布局
static bool matchImportName(const std::string& want, const uint64_t thunk, const uint8_t* base,
                            ImportHit& hit, bool thunkIsVa = false) {
    if (thunk & IMAGE_ORDINAL_FLAG64) {
        uint16_t ord = static_cast<uint16_t>(IMAGE_ORDINAL64(thunk));
        if (want.size() > 1 && want[0] == '#') {
            unsigned long target = std::strtoul(want.c_str() + 1, nullptr, 10);
            if (target == ord) { hit.byOrdinal = true; hit.ordinal = ord; return true; }
        }
        return false;
    }
    const auto* ibn = reinterpret_cast<const IMAGE_IMPORT_BY_NAME*>(
        thunkIsVa ? reinterpret_cast<const uint8_t*>(static_cast<uintptr_t>(thunk))
                  : rvaPtr(base, thunk, 2));
    if (!ibn) return false;
    std::string got = readCstr(reinterpret_cast<const uint8_t*>(ibn->Name), kMaxSymbol);
    if (_stricmp(got.c_str(), want.c_str()) == 0) {
        hit.hint = ibn->Hint;
        hit.byOrdinal = false;
        return true;
    }
    return false;
}
// findImportSlot：遍历 IMAGE_DIRECTORY_ENTRY_IMPORT，定位 <IMPORT_NAME> 的 IAT 槽；未找到返回 false
static bool findImportSlot(const uint8_t* base, const std::string& want, ImportHit& hit) {
    const auto* dir = getDir(base, IMAGE_DIRECTORY_ENTRY_IMPORT);
    if (!dir) return false;
    const auto* desc = reinterpret_cast<const IMAGE_IMPORT_DESCRIPTOR*>(rvaPtr(base, dir->VirtualAddress, dir->Size));
    if (!desc) return false;
    size_t count = std::min<size_t>(dir->Size / sizeof(IMAGE_IMPORT_DESCRIPTOR), kMaxThunks);
    size_t descriptors = 0;
    for (size_t i = 0; i < count && desc[i].Name != 0; ++i) {
        ++descriptors;
        std::string dll = readCstr(rvaPtr(base, desc[i].Name), kMaxName);
        uint64_t intRva = desc[i].OriginalFirstThunk ? desc[i].OriginalFirstThunk : desc[i].FirstThunk;
        uint64_t iatRva = desc[i].FirstThunk;
        if (!intRva || !iatRva) continue;
        for (size_t j = 0; j < kMaxThunks; ++j) {
            uint64_t off = j * sizeof(uint64_t);
            const uint8_t* intP = rvaPtr(base, intRva + off, 8);
            const uint8_t* iatP = rvaPtr(base, iatRva + off, 8);
            if (!intP || !iatP) break;
            uint64_t thunk = *reinterpret_cast<const uint64_t*>(intP);
            if (thunk == 0) break;  // INT 以全零项结束
            ImportHit cand;
            cand.dll = dll;
            cand.intFallback = (desc[i].OriginalFirstThunk == 0);
            cand.intSlot = reinterpret_cast<ULONGLONG*>(const_cast<uint8_t*>(intP));
            cand.iatSlot = reinterpret_cast<ULONGLONG*>(const_cast<uint8_t*>(iatP));
            cand.original = *reinterpret_cast<const uint64_t*>(iatP);
            if (matchImportName(want, thunk, base, cand)) {
                hit = cand;
                emitLog(1, "import.descriptors", 0, "IAT descriptors scanned", static_cast<long long>(descriptors));
                return true;
            }
        }
    }
    emitLog(1, "import.descriptors", 0, "IAT descriptors scanned", static_cast<long long>(descriptors));
    return false;
}
```

条件：`OriginalFirstThunk` 非零时从 INT 取名；为 0 时（绑定导入常见）从 `FirstThunk` 取名且 `intFallback=1`。`<IMPORT_NAME>` 为 `#N` 时按序号匹配，序号范围 0–65535。
检测/噪声：本段只读枚举导入目录，不调用 `VirtualProtect`；`import.descriptors` 记录扫描数量，随 IAT 流程触发。

### 7. 延迟导入与绑定导入枚举

本段覆盖清单行要求的两类特殊导入：`IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT` 的 `ImgDelayDescr` 需按 `grAttrs & dlattrRva` 区分 RVA 与绝对 VA 布局，`findDelayImportSlot` 在需要时才定位延迟 IAT 槽并检查目标 DLL 是否已解析；`forEachBoundImport` 只读枚举 `IMAGE_BOUND_IMPORT_DESCRIPTOR` 及其转发引用，按相对绑定目录起点的 `OffsetModuleName` 取模块名。两类解析都不改写绑定元数据。

```cpp
// IAT与EAT钩子与恢复.cpp 第 7/13 段：延迟导入与绑定导入枚举
// DelayHit：延迟导入槽命中结果；resolved 表示槽值已等于目标导出真实地址
struct DelayHit {
    std::string dll;
    bool rvaAttrs = true;
    bool byOrdinal = false;
    uint16_t ordinal = 0;
    ULONGLONG* iatSlot = nullptr;
    uint64_t original = 0;
    bool resolved = false;
};
// delayAddr：grAttrs&dlattrRva 为真时字段为 RVA，否则为 32 位绝对 VA（仅适用于低 4GB 映像）
static const uint8_t* delayAddr(const uint8_t* base, DWORD field, bool asRva, size_t imageSize = 0) {
    if (field == 0) return nullptr;
    if (asRva) return rvaPtr(base, field);
    uintptr_t va = static_cast<uintptr_t>(field);
    uintptr_t lo = reinterpret_cast<uintptr_t>(base);
    if (imageSize == 0) return va >= lo ? reinterpret_cast<const uint8_t*>(va) : nullptr;
    return (va >= lo && va - lo < imageSize) ? reinterpret_cast<const uint8_t*>(va) : nullptr;
}
// delayIsResolved：调用 GetProcAddress 核对延迟槽是否已被加载器解析为真实函数地址
static bool delayIsResolved(const std::string& dll, const std::string& want,
                            const DelayHit& hit) {
    HMODULE h = GetModuleHandleA(dll.c_str());  // 不触发加载，只读查询
    if (!h) return false;
    FARPROC real = GetProcAddress(h, hit.byOrdinal ? MAKEINTRESOURCEA(hit.ordinal) : want.c_str());
    return real && reinterpret_cast<uintptr_t>(real) == static_cast<uintptr_t>(hit.original);
}
// findDelayImportSlot：遍历 DELAY_IMPORT 描述符，返回 <IMPORT_NAME> 的延迟 IAT 槽；未命中返回 false
static bool findDelayImportSlot(const uint8_t* base, const std::string& want, DelayHit& hit) {
    const auto* dir = getDir(base, IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT);
    if (!dir) return false;
    const auto* nt = getNtHeaders(base);
    const size_t imgSize = nt ? nt->OptionalHeader.SizeOfImage : 0;
    size_t count = std::min<size_t>(dir->Size / sizeof(LabImgDelayDescr), 64);
    size_t descriptors = 0;
    for (size_t i = 0; i < count; ++i) {
        const auto* d = reinterpret_cast<const LabImgDelayDescr*>(base + dir->VirtualAddress) + i;
        if (d->szName == 0 && d->pIAT == 0 && d->pINT == 0) break;  // 全零终止项
        ++descriptors;
        bool asRva = (d->grAttrs & kDlAttrRva) != 0;
        std::string dll = readCstr(delayAddr(base, d->szName, asRva, imgSize), kMaxName);
        DWORD nameField = d->pINT ? d->pINT : d->pIAT;  // pINT 为 0 时回退 pIAT
        if (!nameField || !d->pIAT) continue;
        for (size_t j = 0; j < kMaxThunks; ++j) {
            DWORD nameF = static_cast<DWORD>(nameField + j * 8);
            DWORD iatF = static_cast<DWORD>(d->pIAT + j * 8);
            const uint8_t* np = delayAddr(base, nameF, asRva, imgSize);
            const uint8_t* ip = delayAddr(base, iatF, asRva, imgSize);
            if (!np || !ip) break;
            uint64_t thunk = *reinterpret_cast<const uint64_t*>(np);
            if (thunk == 0) break;
            ImportHit cand;
            if (!matchImportName(want, thunk, base, cand, !asRva)) continue;
            hit.dll = dll;
            hit.rvaAttrs = asRva;
            hit.byOrdinal = cand.byOrdinal;
            hit.ordinal = cand.ordinal;
            hit.iatSlot = reinterpret_cast<ULONGLONG*>(const_cast<uint8_t*>(ip));
            hit.original = *reinterpret_cast<const uint64_t*>(ip);
            hit.resolved = delayIsResolved(dll, want, hit);
            emitLog(1, "delay.slot", 0,
                    "delay IAT slot found: dll=" + dll + " rva_attrs=" + (asRva ? "1" : "0") +
                    " resolved=" + (hit.resolved ? "1" : "0"), 8);
            return true;
        }
    }
    emitLog(1, "delay.descriptors", 0, "delay-import descriptors scanned", static_cast<long long>(descriptors));
    return false;
}
// forEachBoundImport：只读枚举绑定导入描述符及其转发引用；返回绑定模块数
static size_t forEachBoundImport(const uint8_t* base) {
    const auto* dir = getDir(base, IMAGE_DIRECTORY_ENTRY_BOUND_IMPORT);
    if (!dir) return 0;
    const uint64_t start = dir->VirtualAddress;
    size_t count = std::min<size_t>(dir->Size / sizeof(IMAGE_BOUND_IMPORT_DESCRIPTOR), 256);
    size_t modules = 0, forwarders = 0;
    for (size_t i = 0; i < count; ++i) {
        const uint64_t off = start + i * sizeof(IMAGE_BOUND_IMPORT_DESCRIPTOR);
        const auto* b = reinterpret_cast<const IMAGE_BOUND_IMPORT_DESCRIPTOR*>(rvaPtr(base, off, sizeof(IMAGE_BOUND_IMPORT_DESCRIPTOR)));
        if (!b || (b->TimeDateStamp == 0 && b->OffsetModuleName == 0 &&
                   b->NumberOfModuleForwarderRefs == 0)) break;  // 全零终止项
        // OffsetModuleName 相对绑定目录起点，不是相对映像基址
        std::string dll = readCstr(rvaPtr(base, start + b->OffsetModuleName), kMaxName);
        ++modules;
        for (WORD k = 0; k < b->NumberOfModuleForwarderRefs; ++k) {
            const uint64_t foff = off + sizeof(IMAGE_BOUND_IMPORT_DESCRIPTOR) +
                                  k * sizeof(IMAGE_BOUND_FORWARDER_REF);
            const auto* fr = reinterpret_cast<const IMAGE_BOUND_FORWARDER_REF*>(rvaPtr(base, foff, sizeof(IMAGE_BOUND_FORWARDER_REF)));
            if (!fr) break;
            readCstr(rvaPtr(base, start + fr->OffsetModuleName), kMaxName);  // 转发 DLL 名仅计数
            ++forwarders;
        }
    }
    emitLog(1, "bound.descriptors", 0,
            "bound-import modules=" + std::to_string(modules) +
            " forwarders=" + std::to_string(forwarders) + " (read-only; rebind risk)");
    return modules;
}
```

条件：延迟导入 `grAttrs` 决定字段解释，绝对 VA 布局要求映像位于低 4GB，否则 `delayAddr` 返回空并跳过；`--include-delay` 仅在 `resolved=1` 时允许改写延迟槽。
检测/噪声：本段只读枚举，不改延迟或绑定元数据；`delay.descriptors`、`delay.slot`、`bound.descriptors` 随主流程输出，绑定导入的时间戳不匹配会由加载器重绑定并覆盖 IAT。

### 8. 导出表解析：三数组、序号基值与转发导出识别

本段实现 EAT 主链的只读部分：`IMAGE_DIRECTORY_ENTRY_EXPORT` 的 `AddressOfNames` 与 `AddressOfNameOrdinals` 配对按名查找，`AddressOfNameOrdinals[i]` 作为 `AddressOfFunctions` 的下标，`Base + index` 为导出序号；若函数 RVA 落在导出目录自身范围内则判为转发导出并读出转发字符串，随后由调用方拒绝改写。下标越界抛 `E_VERIFY`（3）。

```cpp
// IAT与EAT钩子与恢复.cpp 第 8/13 段：导出表解析与转发导出识别
// ExportHit：一次 EAT 命中的完整上下文，含 4 字节 RVA 槽指针与原 RVA
struct ExportHit {
    std::string dllName;
    uint32_t baseOrdinal = 0;
    uint32_t index = 0;         // AddressOfFunctions 下标
    uint32_t ordinal = 0;       // 真实导出序号 = Base + index
    uint32_t originalRva = 0;
    DWORD* entryPtr = nullptr;
    bool forwarded = false;
    std::string forwarder;
};
// isForwarderRva：PE 规范规定 RVA 落在导出目录范围内时为转发字符串而非函数入口
static bool isForwarderRva(const IMAGE_DATA_DIRECTORY& dir, uint32_t rva) {
    return rva >= dir.VirtualAddress && rva < dir.VirtualAddress + dir.Size;
}
// findExportSlot：按名字在 AddressOfNames/AddressOfNameOrdinals/AddressOfFunctions 中定位 EAT 项
static bool findExportSlot(const uint8_t* base, const std::string& want, ExportHit& hit) {
    const auto* dir = getDir(base, IMAGE_DIRECTORY_ENTRY_EXPORT);
    if (!dir) return false;
    const auto* ed = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(
        rvaPtr(base, dir->VirtualAddress, sizeof(IMAGE_EXPORT_DIRECTORY)));
    if (!ed) return false;
    const uint32_t nFunc = ed->NumberOfFunctions, nNames = ed->NumberOfNames;
    if (nFunc == 0 || nNames == 0 || nFunc > 65536 || nNames > 65536) return false;
    const DWORD* funcs = reinterpret_cast<const DWORD*>(rvaPtr(base, ed->AddressOfFunctions, nFunc * sizeof(DWORD)));
    const DWORD* names = reinterpret_cast<const DWORD*>(rvaPtr(base, ed->AddressOfNames, nNames * sizeof(DWORD)));
    const WORD* ords = reinterpret_cast<const WORD*>(rvaPtr(base, ed->AddressOfNameOrdinals, nNames * sizeof(WORD)));
    if (!funcs || !names || !ords) return false;  // 目录越界，拒绝继续
    for (uint32_t i = 0; i < nNames; ++i) {
        std::string got = readCstr(rvaPtr(base, names[i]), kMaxSymbol);
        if (_stricmp(got.c_str(), want.c_str()) != 0) continue;
        uint32_t idx = ords[i];  // AddressOfNameOrdinals 存的是下标而非含 Base 的序号
        if (idx >= nFunc)
            throw CardError(3, "E_VERIFY", "EAT name ordinal index out of range");
        hit.dllName = readCstr(rvaPtr(base, ed->Name), kMaxName);
        hit.baseOrdinal = ed->Base;
        hit.index = idx;
        hit.ordinal = ed->Base + idx;
        hit.originalRva = funcs[idx];
        hit.entryPtr = const_cast<DWORD*>(funcs + idx);
        hit.forwarded = isForwarderRva(*dir, hit.originalRva);
        hit.forwarder = hit.forwarded ? readCstr(rvaPtr(base, hit.originalRva), kMaxSymbol) : "";
        emitLog(1, "export.slot", 0,
                "EAT entry found: name=" + want + " ordinal=" + std::to_string(hit.ordinal) +
                " forwarded=" + (hit.forwarded ? "1" : "0"), 4);
        if (hit.forwarded)
            emitLog(2, "export.forwarded", 3,
                    "forwarded export refused: " + hit.forwarder.substr(0, 96));
        return true;
    }
    return false;
}
```

条件：仅解析 PE32+ 导出目录；`NumberOfFunctions`/`NumberOfNames` 上限 65536，`AddressOfNameOrdinals` 值须小于 `NumberOfFunctions`，否则退出 3（`E_VERIFY`）。
检测/噪声：本段只读解析；转发导出记 `export.forwarded`（WARN），不改写转发字符串，不产生页保护翻转。

### 9. 槽位备份、写入与 RAII 恢复

本段定义 `SlotJournal`：写入前用 `PageWriteGuard` 临时放开页保护，分别提供 IAT 8 字节 VA 与 EAT 4 字节 RVA 的写入函数，写入后 `FlushInstructionCache` 并恢复原保护，再把地址、宽度与原始值压入日志。析构或显式 `restoreAll()` 按写入逆序把原始字节写回，保证任一后续校验失败都能回到基线。

```cpp
// IAT与EAT钩子与恢复.cpp 第 9/13 段：槽位备份、写入与 RAII 恢复
// readSlotU64 前置声明：供 SlotJournal::patchU64 读取写入前的原始槽值
static uint64_t readSlotU64(const ULONGLONG* slot);
// SlotRecord：单个已改槽的备份；width 为 8（IAT VA）或 4（EAT RVA）
struct SlotRecord {
    void* addr;
    uint64_t original;
    size_t width;
    std::string tag;
};
// SlotJournal：按写入顺序登记槽位，逆序恢复；异常栈展开时自动回滚
class SlotJournal {
public:
    ~SlotJournal() { restoreAll(); }  // 兜底：任何失败路径都按备份恢复
    SlotJournal(const SlotJournal&) = delete;
    SlotJournal& operator=(const SlotJournal&) = delete;
    // patchU64：把 IAT 槽改为 detour 完整 VA；保护失败由 PageWriteGuard 抛出
    void patchU64(ULONGLONG* slot, uint64_t value, const std::string& tag) {
        PageWriteGuard g;
        g.arm(slot, sizeof(uint64_t), tag.c_str());  // 只读共享页此处抛出 E_PERM(4)
        uint64_t orig = readSlotU64(slot);
        *reinterpret_cast<volatile uint64_t*>(slot) = value;
        FlushInstructionCache(GetCurrentProcess(), slot, sizeof(uint64_t));
        g.restore();
        recs_.push_back({slot, orig, sizeof(uint64_t), tag});
        emitLog(1, "slot.patched", 0, "IAT slot patched: " + tag, nullptr, 8);
    }
    // patchU32：把 EAT AddressOfFunctions 项改为 detour RVA；宽度 4 字节
    void patchU32(DWORD* slot, DWORD value, const std::string& tag) {
        PageWriteGuard g;
        g.arm(slot, sizeof(DWORD), tag.c_str());
        DWORD orig = *reinterpret_cast<volatile DWORD*>(slot);
        *reinterpret_cast<volatile DWORD*>(slot) = value;
        FlushInstructionCache(GetCurrentProcess(), slot, sizeof(DWORD));
        g.restore();
        recs_.push_back({slot, orig, sizeof(DWORD), tag});
        emitLog(1, "slot.patched", 0, "EAT entry patched: " + tag, nullptr, 4);
    }
    // restoreAll：逆序写回原始字节并恢复保护；清空记录保证幂等
    void restoreAll() {
        for (auto it = recs_.rbegin(); it != recs_.rend(); ++it) {
            PageWriteGuard g;
            g.arm(it->addr, it->width, it->tag.c_str());
            uint64_t bytes = it->original;  // x64 小端：低 width 字节即原值
            std::memcpy(it->addr, &bytes, it->width);
            FlushInstructionCache(GetCurrentProcess(), it->addr, it->width);
            g.restore();
            emitLog(1, "slot.restored", 0, std::string("slot restored: ") + it->tag,
                    nullptr, static_cast<long long>(it->width));
        }
        recs_.clear();
    }
    size_t size() const { return recs_.size(); }
private:
    std::vector<SlotRecord> recs_;
};
// readSlotU64：以 volatile 读取 8 字节 IAT 槽，防止编译器缓存旧槽值
static uint64_t readSlotU64(const ULONGLONG* slot) {
    return *reinterpret_cast<const volatile uint64_t*>(slot);
}
```

条件：见卡头前提；单线程或低并发靶场运行，写入非原子；`PageWriteGuard` 恢复原保护后再记录槽位，保证恢复失败会经异常路径回滚。
检测/噪声：`slot.patched`/`slot.restored` 与 `protect.armed`/`protect.restored` 成对出现；宿主侧可见 `.rdata` 页保护 `RX/R → RW → RX/R` 翻转与 IAT/EAT 槽与磁盘副本短时不一致。

### 10. IAT 钩子主流程：写入、验证、按备份恢复与延迟导入条件路径

本段把 `<MODULE_NAME>` 解析、IAT 定位、`<HOOK_FN>` 写入与验证串成完整生命周期：`SlotJournal` 在作用域退出时按备份还原 8 字节槽，随后复核槽值与经原函数指针调用的结果回到基线；延迟导入默认只读枚举，`--include-delay` 且延迟槽已解析时才做同样的验证与恢复。`<HOOK_FN>` 在此路径要求 `lab_iat_detour`（签名 `ULONGLONG WINAPI()`），否则拒绝写入。

```cpp
// IAT与EAT钩子与恢复.cpp 第 10/13 段：IAT 钩子主流程
// resolveDetour：按 <HOOK_FN> 返回本文件内 detour 地址；未知值按 E_ARG(1) 拒绝
static void* resolveDetour(const std::string& hookFn) {
    if (hookFn == "lab_iat_detour") return reinterpret_cast<void*>(&lab_iat_detour);
    if (hookFn == "lab_eat_detour") return reinterpret_cast<void*>(&lab_eat_detour);
    throw CardError(1, "E_ARG", "unknown hook_fn");
}
// runIatHook：IAT 定位 → 写 <HOOK_FN> → 验证命中 → 按备份恢复 → 复核基线；延迟导入按开关处理
static void runIatHook(const Options& o) {
    using TickFn = ULONGLONG (WINAPI*)();
    HMODULE mod = resolveModule(o.moduleName);  // 模块未加载在此抛出 E_NOT_FOUND(1)
    const uint8_t* base = reinterpret_cast<const uint8_t*>(mod);
    emitLog(1, "module.resolved", 0, "module resolved: " + o.moduleName);
    ImportHit hit;
    if (!findImportSlot(base, o.importName, hit))
        throw CardError(3, "E_VERIFY", "import not found in IAT: " + o.importName);
    emitLog(1, "import.slot", 0,
            "IAT slot found: dll=" + hit.dll + " name=" + o.importName +
            " hint=" + std::to_string(hit.hint) + " by_ordinal=" + (hit.byOrdinal ? "1" : "0") +
            " int_fallback=" + (hit.intFallback ? "1" : "0"), 8);
    if (o.hookFn != "lab_iat_detour")
        throw CardError(1, "E_ARG", "IAT import requires lab_iat_detour signature");
    uintptr_t detour = reinterpret_cast<uintptr_t>(resolveDetour(o.hookFn));
    LONG before = InterlockedCompareExchange(&g_iatDetourHits, 0, 0);  // 取钩子前计数
    {
        SlotJournal journal;  // 作用域退出或异常展开时按备份恢复槽位与保护
        journal.patchU64(hit.iatSlot, detour, "IAT:" + o.importName);
        if (readSlotU64(hit.iatSlot) != detour)
            throw CardError(3, "E_VERIFY", "IAT slot readback mismatch");
        ULONGLONG got = callImportedTick();  // 经主模块 IAT 调用，期望命中 detour
        LONG after = InterlockedCompareExchange(&g_iatDetourHits, 0, 0);
        if (got != kDetourTick || after != before + 1)
            throw CardError(3, "E_VERIFY", "IAT detour verification failed");
        emitLog(1, "slot.verified", 0, "IAT detour hit matched", 8);
    }
    if (readSlotU64(hit.iatSlot) != hit.original)
        throw CardError(3, "E_VERIFY", "IAT slot restore mismatch");
    ULONGLONG baseTick = reinterpret_cast<TickFn>(hit.original)();  // 原函数指针作基线
    ULONGLONG restoredTick = callImportedTick();
    if (restoredTick < baseTick)
        throw CardError(3, "E_VERIFY", "IAT baseline call did not recover");
    // 延迟导入始终只读枚举；未解析的槽不写，避免首次调用被加载器覆盖
    DelayHit dh;
    if (findDelayImportSlot(base, o.importName, dh)) {
        if (!o.includeDelay) {
            emitLog(2, "delay.slot", 0, "delay IAT enumerated read-only (use --include-delay)");
        } else if (!dh.resolved) {
            emitLog(2, "delay.slot", 3, "delay IAT not resolved; skipped",
                    "E_VERIFY: delay helper thunk still present");
        } else {
            LONG dbefore = InterlockedCompareExchange(&g_iatDetourHits, 0, 0);
            {
                SlotJournal dj;
                dj.patchU64(dh.iatSlot, detour, "DELAY:" + o.importName);
                if (callImportedTick() != kDetourTick ||
                    InterlockedCompareExchange(&g_iatDetourHits, 0, 0) != dbefore + 1)
                    throw CardError(3, "E_VERIFY", "delay IAT detour verification failed");
            }
            if (readSlotU64(dh.iatSlot) != dh.original)
                throw CardError(3, "E_VERIFY", "delay IAT slot restore mismatch");
        }
    }
    forEachBoundImport(base);  // 绑定导入只读核对，不改写绑定元数据
    emitLog(1, "iat.hooked", 0, "IAT detour verified; slot restored and baseline call matched");
}
```

条件：见卡头前提；`<MODULE_NAME>` 的 IAT 中须有 `<IMPORT_NAME>`；`<HOOK_FN>` 须为 `lab_iat_detour`；`--include-delay` 仅在延迟槽已解析为真实导出地址时改写。
检测/噪声：IAT 槽短暂指向本模块 `.text` 内的 detour（非模块外地址，模块外 detour 属真实攻击观测面）；`VirtualProtect` 改 `.rdata` 可写并恢复，形成页保护翻转；`iat.hooked` 标志恢复与基线复核通过。

### 11. EAT 钩子主流程：RVA 换写、GetProcAddress 验证与按备份恢复

本段对 `<MODULE_NAME>` 的导出目录执行 EAT 改写：拒绝转发导出，把 `<HOOK_FN>`（`lab_eat_detour`）地址减去模块基址得到 4 字节 RVA，写入 `AddressOfFunctions[index]` 后用 `GetProcAddress` 与固定入参验证 detour 命中；`SlotJournal` 退出作用域时写回备份的原 RVA，再核对 `GetProcAddress` 与函数返回值回到基线。改动只影响当前进程内存副本，不写磁盘文件。

```cpp
// IAT与EAT钩子与恢复.cpp 第 11/13 段：EAT 钩子主流程
// runEatHook：定位 EAT 项 → 拒绝转发导出 → 写 detour RVA → GetProcAddress 验证 → 按备份恢复
static void runEatHook(const Options& o) {
    using ExpFn = DWORD (WINAPI*)(DWORD);
    HMODULE mod = resolveModule(o.moduleName);  // EAT 目标默认 self（主 EXE 自建导出）
    const uint8_t* base = reinterpret_cast<const uint8_t*>(mod);
    emitLog(1, "module.resolved", 0, "module resolved: " + o.moduleName);
    ExportHit hit;
    if (!findExportSlot(base, o.exportName, hit))
        throw CardError(3, "E_VERIFY", "export not found in EAT: " + o.exportName);
    if (hit.forwarded)
        throw CardError(3, "E_VERIFY", "refused to hook forwarded export: " + hit.forwarder.substr(0, 96));
    if (o.hookFn != "lab_eat_detour")
        throw CardError(1, "E_ARG", "EAT export requires lab_eat_detour signature");
    const auto* nt = getNtHeaders(base);
    if (!nt) throw CardError(3, "E_VERIFY", "invalid PE headers on EAT target");
    uintptr_t detour = reinterpret_cast<uintptr_t>(resolveDetour(o.hookFn));
    uintptr_t detourRva = detour - reinterpret_cast<uintptr_t>(base);
    if (detourRva >= nt->OptionalHeader.SizeOfImage || detourRva == 0)
        throw CardError(3, "E_VERIFY", "detour outside EAT target image");
    LONG before = InterlockedCompareExchange(&g_eatDetourHits, 0, 0);
    {
        SlotJournal journal;
        journal.patchU32(hit.entryPtr, static_cast<DWORD>(detourRva), "EAT:" + o.exportName);
        DWORD now = *reinterpret_cast<volatile DWORD*>(hit.entryPtr);
        if (now != static_cast<DWORD>(detourRva))
            throw CardError(3, "E_VERIFY", "EAT RVA readback mismatch");
        FARPROC resolved = GetProcAddress(mod, o.exportName.c_str());  // 从改写后的导出表解析
        if (reinterpret_cast<uintptr_t>(resolved) != reinterpret_cast<uintptr_t>(base) + detourRva)
            throw CardError(3, "E_VERIFY", "GetProcAddress did not return detour RVA");
        DWORD got = reinterpret_cast<ExpFn>(resolved)(kExportProbe);
        LONG after = InterlockedCompareExchange(&g_eatDetourHits, 0, 0);
        if (got != (kExportProbe ^ kDetourMask) || after != before + 1)
            throw CardError(3, "E_VERIFY", "EAT detour verification failed");
        emitLog(1, "slot.verified", 0, "EAT detour hit matched", 4);
    }
    DWORD restoredRva = *reinterpret_cast<volatile DWORD*>(hit.entryPtr);
    if (restoredRva != hit.originalRva)
        throw CardError(3, "E_VERIFY", "EAT RVA restore mismatch");
    FARPROC restored = GetProcAddress(mod, o.exportName.c_str());
    if (reinterpret_cast<uintptr_t>(restored) != reinterpret_cast<uintptr_t>(base) + hit.originalRva)
        throw CardError(3, "E_VERIFY", "GetProcAddress did not return original RVA");
    if (reinterpret_cast<ExpFn>(restored)(kExportProbe) != kExportProbe + kExportBias)
        throw CardError(3, "E_VERIFY", "EAT baseline call did not recover");
    forEachBoundImport(base);  // 同模块的绑定导入只读核对
    emitLog(1, "eat.hooked", 0, "EAT detour verified; original RVA restored and baseline call matched");
}
```

条件：见卡头前提；`<EXPORT_NAME>` 须为非转发导出且 `<MODULE_NAME>` 拥有该导出（默认 `self`）；detour 须位于同一映像以保证 4 字节 RVA 可表达；仅修改当前进程副本。
检测/噪声：导出表 `AddressOfFunctions` 的 4 字节项短时偏离磁盘映射，`.edata`（常与 `.rdata` 合并）页保护翻转；宿主侧可由内存映像与磁盘 PE 导出 RVA 比对发现差异，恢复后差异消失。

### 12. 离线自检：合成 PE 目录覆盖 IAT/EAT/延迟/绑定/转发

本段在 `std::vector<std::uint8_t>` 中构造一个 16 KiB 的 PE32+ 合成映像，填入导入（含 INT 名字、序号导入与 `OriginalFirstThunk=0` 回退）、导出（含转发导出）、延迟导入（RVA/VA 两种 `grAttrs`）与绑定导入（含转发引用）目录，再调用前 8 段的只读解析器逐项断言。全程不写真实进程内存、不调用 `VirtualProtect`，供 `校验：` 行离线运行。

```cpp
// IAT与EAT钩子与恢复.cpp 第 12/13 段：合成 PE 目录与离线自检
// putU16/putU32/putU64：向合成 PE 缓冲区写小端整数，避免依赖宿主结构体对齐
static void putU16(std::vector<uint8_t>& img, size_t off, uint16_t v) {
    img[off] = static_cast<uint8_t>(v);
    img[off + 1] = static_cast<uint8_t>(v >> 8);
}
static void putU32(std::vector<uint8_t>& img, size_t off, uint32_t v) {
    for (int i = 0; i < 4; ++i) img[off + i] = static_cast<uint8_t>(v >> (8 * i));
}
static void putU64(std::vector<uint8_t>& img, size_t off, uint64_t v) {
    for (int i = 0; i < 8; ++i) img[off + i] = static_cast<uint8_t>(v >> (8 * i));
}
// putStr：写入 NUL 结尾 ANSI 字符串，调用方保证缓冲区充足
static void putStr(std::vector<uint8_t>& img, size_t off, const char* s) {
    size_t n = std::strlen(s);
    std::memcpy(img.data() + off, s, n);
    img[off + n] = 0;
}
// buildSyntheticPe：构造 0x4000 字节 PE32+ 映像，覆盖五类目录的只读解析用例
static void buildSyntheticPe(std::vector<uint8_t>& img) {
    img.assign(0x4000, 0);
    auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(img.data());
    dos->e_magic = IMAGE_DOS_SIGNATURE;
    dos->e_lfanew = 0x80;
    auto* nt = reinterpret_cast<IMAGE_NT_HEADERS64*>(img.data() + 0x80);
    nt->Signature = IMAGE_NT_SIGNATURE;
    nt->FileHeader.Machine = IMAGE_FILE_MACHINE_AMD64;
    nt->FileHeader.NumberOfSections = 1;
    nt->FileHeader.SizeOfOptionalHeader = sizeof(IMAGE_OPTIONAL_HEADER64);
    nt->OptionalHeader.Magic = IMAGE_NT_OPTIONAL_HDR64_MAGIC;
    nt->OptionalHeader.SizeOfImage = 0x4000;
    nt->OptionalHeader.SizeOfHeaders = 0x400;
    nt->OptionalHeader.NumberOfRvaAndSizes = 16;
    nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT] = {0x1400, 0x200};
    nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT] = {0x1000, 0x50};
    nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BOUND_IMPORT] = {0x1A00, 0x60};
    nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT] = {0x1800, 0x60};
    auto* sec = reinterpret_cast<IMAGE_SECTION_HEADER*>(img.data() + 0x80 + sizeof(IMAGE_NT_HEADERS64));
    std::memcpy(sec->Name, ".rdata", 6);
    sec->VirtualAddress = 0x1000; sec->VirtualSize = 0x2800; sec->SizeOfRawData = 0x2800;
    sec->Characteristics = IMAGE_SCN_CNT_INITIALIZED_DATA | IMAGE_SCN_MEM_READ;
    // 导入描述符 0：INT 名字与序号各一项；描述符 1：OriginalFirstThunk=0 回退测试
    putU32(img, 0x1000 + 0x00, 0x1100); putU32(img, 0x1000 + 0x0C, 0x12E0);
    putU32(img, 0x1000 + 0x10, 0x1180);
    putU32(img, 0x1028 + 0x00, 0);      putU32(img, 0x1028 + 0x0C, 0x12F0);
    putU32(img, 0x1028 + 0x10, 0x11C0);
    putU64(img, 0x1100, IMAGE_ORDINAL_FLAG64 | 7);  // 按序号导入 #7
    putU64(img, 0x1108, 0x1200);                    // IMAGE_IMPORT_BY_NAME "GetTickCount64"
    putU64(img, 0x1180, 0x0000000180001000ULL);     // IAT 槽 0（已解析绝对地址）
    putU64(img, 0x1188, 0x0000000180002000ULL);     // IAT 槽 1
    putU16(img, 0x1200, 1); putStr(img, 0x1202, "GetTickCount64");
    putU64(img, 0x11C0, 0x1210);                    // 回退路径：FirstThunk 内是名字 RVA
    putU64(img, 0x11C8, 0);
    putU16(img, 0x1210, 0x29); putStr(img, 0x1212, "ExitProcess");
    putStr(img, 0x12E0, "lab_import.dll"); putStr(img, 0x12F0, "kernel32.dll");
    // 导出目录：3 个函数，第 3 个 RVA 落在导出目录内，是转发字符串
    putU32(img, 0x1400 + 0x0C, 0x1428); putU32(img, 0x1400 + 0x10, 1);
    putU32(img, 0x1400 + 0x14, 3);      putU32(img, 0x1400 + 0x18, 3);
    putU32(img, 0x1400 + 0x1C, 0x1500); putU32(img, 0x1400 + 0x20, 0x1520);
    putU32(img, 0x1400 + 0x24, 0x1538);
    putStr(img, 0x1428, "lab_export.dll");
    putStr(img, 0x1480, "KERNEL32.GetTickCount64");  // 转发导出字符串
    putU32(img, 0x1500, 0x1700); putU32(img, 0x1504, 0x1710);
    putU32(img, 0x1508, 0x1480);                     // 转发项 RVA 在 [0x1400, 0x1600)
    putU32(img, 0x1520, 0x1600); putU32(img, 0x1524, 0x1620); putU32(img, 0x1528, 0x1640);
    putU16(img, 0x1538, 0);      putU16(img, 0x153A, 1);      putU16(img, 0x153C, 2);
    putStr(img, 0x1600, "lab_export_target"); putStr(img, 0x1620, "lab_export_helper");
    putStr(img, 0x1640, "lab_forwarded");
    // 延迟导入：d0 为 RVA 布局，d1 为绝对 VA 布局（高位假 VA 应被跳过而非当 RVA）
    putU32(img, 0x1800 + 0x00, 1);          putU32(img, 0x1800 + 0x04, 0x1900);
    putU32(img, 0x1800 + 0x10, 0x1960);     putU32(img, 0x1800 + 0x14, 0x1940);
    putU32(img, 0x1820 + 0x00, 0);          putU32(img, 0x1820 + 0x04, 0xFFFFFF00);
    putU32(img, 0x1820 + 0x10, 0xFFFFFF40); putU32(img, 0x1820 + 0x14, 0xFFFFFF20);
    putStr(img, 0x1900, "lab_delay.dll");
    putU16(img, 0x1920, 2); putStr(img, 0x1922, "Sleep");
    putU64(img, 0x1940, 0x1920); putU64(img, 0x1960, 0x0000000180003000ULL);
    // 绑定导入：1 个模块 + 1 个转发引用，OffsetModuleName 相对 0x1A00
    putU32(img, 0x1A00, 0x65000000); putU16(img, 0x1A04, 8); putU16(img, 0x1A06, 1);
    putStr(img, 0x1A08, "lab_bound.dll");
    putU32(img, 0x1A18, 0x65000001); putU16(img, 0x1A1C, 0x20);
    putStr(img, 0x1A20, "lab_forwarder.dll");
}
// require：合成 PE 自检断言；失败抛 E_VERIFY(3)，不写真实内存
static void require(bool ok, const char* what) {
    if (!ok) throw CardError(3, "E_VERIFY", std::string("selftest failed: ") + what);
}
// runSelftest：只读校验五类目录解析、RVA 越界与转发导出判定；stdout 输出摘要
static void runSelftest() {
    std::vector<uint8_t> img;
    buildSyntheticPe(img);
    const uint8_t* p = img.data();
    require(getNtHeaders(p) != nullptr, "PE32+ headers");
    require(isMappedRva(p, 0x1500, 4) && !isMappedRva(p, 0x4000, 1), "RVA bounds");
    ImportHit ih;
    require(findImportSlot(p, "GetTickCount64", ih) && ih.hint == 1 &&
            ih.dll == "lab_import.dll" && ih.original == 0x0000000180002000ULL &&
            !ih.intFallback && ih.iatSlot == reinterpret_cast<ULONGLONG*>(img.data() + 0x1188),
            "IAT name lookup via INT");
    ImportHit io;
    require(findImportSlot(p, "#7", io) && io.byOrdinal && io.ordinal == 7, "IAT ordinal import");
    ImportHit ifb;
    require(findImportSlot(p, "ExitProcess", ifb) && ifb.intFallback && ifb.original == 0x1210,
            "IAT OriginalFirstThunk fallback");
    ExportHit eh;
    require(findExportSlot(p, "lab_export_target", eh) && eh.originalRva == 0x1700 &&
            eh.ordinal == 1 && !eh.forwarded, "EAT name/ordinal lookup");
    ExportHit ef;
    require(findExportSlot(p, "lab_forwarded", ef) && ef.forwarded &&
            ef.forwarder == "KERNEL32.GetTickCount64", "forwarded export detection");
    DelayHit dh;
    require(findDelayImportSlot(p, "Sleep", dh) && dh.rvaAttrs && !dh.resolved &&
            dh.dll == "lab_delay.dll", "delay import RVA lookup");
    DelayHit miss;
    require(!findDelayImportSlot(p, "NoSuchSymbol", miss), "delay import VA branch skipped");
    require(forEachBoundImport(p) == 1, "bound import enumeration");
    emitLog(1, "selftest.ok", 0, "synthetic PE directory checks passed");
    std::printf("selftest ok: import=3 ordinal=1 export=3 forwarder=1 delay=2 bound=1\n");
}
```

条件：`--selftest` 仅构造栈/堆上的合成 PE 字节，不加载 DLL、不 `VirtualProtect`、不写真实进程槽位；合成映像 `e_lfanew=0x80`、`.rdata` 节覆盖 RVA `0x1000–0x3800`。
检测/噪声：本段无独立宿主侧行为；解析断言结果只输出到 `stdout` 与 `selftest.ok` 日志，不改变进程映像。

### 13. 用法打印、run 编排与 main 异常兜底

本段给出 `run` 的编排顺序（命令行解析 → 配置合并 → 离线自检或 IAT/EAT 主流程）与 `main` 的分层异常兜底：`CardError` 原样透传退出码 0–4 与 `E_*` 短码，未预期 C++ 异常归 `E_INTERNAL`（2）。所有已写入的槽位由各主流程中的 `SlotJournal` 在栈展开时恢复。

```cpp
// IAT与EAT钩子与恢复.cpp 第 13/13 段：用法打印、run 编排与 main 异常兜底
// printUsage：向 stdout 打印用法；不读配置、不访问 PE 内存
static void printUsage() {
    std::fputs(
        "R-C2X-201 IAT/EAT hook and restore (current process, isolated lab only)\n"
        "  --config <file>         JSON config (default ./cskf.json)\n"
        "  --module-name <name>    module owning IAT/EAT (default self)\n"
        "  --import-name <name>    IAT import name or #ordinal (default GetTickCount64)\n"
        "  --export-name <name>    EAT export name (default lab_export_target)\n"
        "  --hook-fn <name>        lab_iat_detour | lab_eat_detour (default lab_iat_detour)\n"
        "  --mode <iat|eat|all>    lifecycle to run (default all)\n"
        "  --include-delay         patch delay IAT only when already resolved\n"
        "  --log-level <level>     DEBUG | INFO | WARN | ERROR (default INFO)\n"
        "  --selftest              offline synthetic PE checks; no memory writes\n"
        "  --help                  print this usage\n", stdout);
}
// run：主流程编排；help 与 selftest 不触碰真实进程 PE 目录，失败统一由 CardError 抛出
static int run(int argc, char** argv) {
    Options o;
    bool help = false, selftest = false;
    parseArgs(argc, argv, o, help, selftest);  // D02 四层优先级：命令行 > 环境 > JSON > 编译宏
    if (help) { printUsage(); return 0; }
    loadConfig(o);
    if (selftest) { runSelftest(); return 0; }
    if (o.mode == "iat" || o.mode == "all") runIatHook(o);
    if (o.mode == "eat" || o.mode == "all") runEatHook(o);
    emitLog(1, "hook.ok", 0, "IAT/EAT hook lifecycle completed");
    return 0;
}
// main：统一捕获 CardError/std::exception/未知异常，写 fatal 日志并返回 D02 退出码 0–4
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误按自带退出码与短码输出 fatal，不打印绝对地址或槽字节
        emitLog(3, "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常归 E_INTERNAL(2)，已改槽由 SlotJournal 在栈展开时恢复
        emitLog(3, "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`--help` 与 `--selftest` 不修改真实进程内存；`main` 返回码严格落在 D02 第 5.1 节的 0–4。
检测/噪声：`fatal` 日志含 `err` 短码与原因，不含绝对地址、槽字节或密钥；`hook.ok` 表示所选模式的全部恢复与基线复核通过。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不解析配置、不访问 PE 目录 | 0 | `E_OK` |
| `--selftest` | 在合成 PE 上校验 IAT 名字/序号/INT 回退、EAT 名字/序号/转发、延迟导入 RVA/VA、绑定导入与 RVA 越界；`stdout` 输出 `selftest ok: import=3 ordinal=1 export=3 forwarder=1 delay=2 bound=1`；不写真实内存 | 0 | `E_OK`（`selftest.ok`） |
| 默认 `all` 模式 | 解析 `self` 的 `GetTickCount64` IAT 槽并写 `lab_iat_detour`、验证后按备份恢复；再解析 `self` 的 `lab_export_target` EAT 项并写 `lab_eat_detour` RVA、经 `GetProcAddress` 验证后按备份恢复；只读列出延迟与绑定导入 | 0 | `E_OK`（`iat.hooked`/`eat.hooked`/`hook.ok`） |
| `--mode iat` 或 `--mode eat` | 只执行对应单条生命周期，仍只读枚举绑定导入 | 0 | `E_OK` |
| `<MODULE_NAME>` 未加载到当前进程 | `GetModuleHandleW`/`GetModuleHandleA`/`GetModuleHandleExW` 均失败，不调用 `LoadLibraryW`，不写任何槽 | 1 | `E_NOT_FOUND`（`fatal`） |
| `<IMPORT_NAME>` 不在 IAT 或 `<EXPORT_NAME>` 不在 EAT | 目录解析完成但未命中，不写槽 | 3 | `E_VERIFY`（`fatal`） |
| `<EXPORT_NAME>` 命中转发导出 | `isForwarderRva` 判定 RVA 落入导出目录，记录转发字符串并拒绝改写 | 3 | `E_VERIFY`（`export.forwarded`/`fatal`） |
| EAT 下标越界、`AddressOfFunctions`/`AddressOfNames`/`AddressOfNameOrdinals` 越界、PE 头非 PE32+ | 只读校验阶段拒绝，不写槽 | 3 | `E_VERIFY`（`fatal`） |
| `VirtualProtect` 在只读共享页/受保护页返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`/`ERROR_WRITE_PROTECT` | 不写入槽位或写入前中止，按原保护恢复；该失败面为预期边界，不绕过策略 | 4 | `E_PERM`（`fatal`） |
| `VirtualProtect` 返回其他错误、`VirtualAlloc`/配置读取其他 I/O 失败 | 不继续写入 | 2 | `E_INTERNAL`（`fatal`） |
| 写入后槽值回读、`GetProcAddress` 返回地址、detour 命中计数或返回值与基线不符 | `SlotJournal` 按备份逆序写回原槽并恢复保护 | 3 | `E_VERIFY`（`slot.restored`/`fatal`） |
| `--include-delay` 但延迟槽未解析（仍指向延迟加载辅助函数） | 跳过该槽，保留只读枚举；避免首次调用被加载器覆盖 | 0 | `delay.slot`（WARN，`E_VERIFY` 提示） |
| `<HOOK_FN>` 与所选路径签名不匹配（如在 IAT 路径选 `lab_eat_detour`） | 在写槽前拒绝，不改页保护 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或为目录；参数越界/枚举非法；`CSKF_INCLUDE_DELAY` 非布尔 | 参数或配置校验失败，不进入 PE 解析 | 1 或 3 | `E_ARG` / `E_VERIFY` |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB | 文件层拒绝 | 3 | `E_JSON` |
| 配置文件存在但打开被拒 | 不继续合并 | 4 | `E_PERM` |

## 对应检测观测

以下观测点面向宿主侧防御与隔离靶场采集，按本卡实际调用链整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本 manifest/ETW provider 为准，库内规则名与阈值**写卡时回填**。

- **IAT 槽位指向模块外地址**：常规 IAT 槽指向其 `IMAGE_IMPORT_DESCRIPTOR.Name` 所指 DLL 的导出地址；钩子生效期间槽值改为 `<HOOK_FN>`。真实攻击中 detour 常位于私有可执行页、反射加载映像或另一个非导入 DLL，因此「槽值所属模块 ≠ 描述符声明的导入 DLL」是核心判据；本卡 detour 位于主模块 `.text`，命中该判据需额外核对槽值是否为该导入 DLL 的真实导出地址。检测做法：按节区解析每个导入描述符的 INT/IAT 平行数组，用 `GetProcAddress` 或磁盘 PE 导出表计算期望值，标记所有与期望值不符的槽，并跳过延迟导入未解析项与加载器热补丁白名单。误报来自 delay-load 辅助 thunk、API 重定向（shim）、绑定导入重绑定与处理器特定导入。
- **导出表函数 RVA 偏离磁盘映射**：把进程内 `IMAGE_DIRECTORY_ENTRY_EXPORT` 的 `AddressOfFunctions` 与同名磁盘 PE 文件（或 `NtCreateSection(SEC_IMAGE)` 只读映射）逐项比对，可发现 EAT 改写造成的 4 字节 RVA 差异；同时应排除 `Base+index` 与 `AddressOfNameOrdinals` 下标解释错误。转发导出项（RVA 落在导出目录内、内容为 `"DLL.Func"`）本身不等于篡改，必须单独分类。EAT 改写只影响当前进程内存副本，重启或重映射即恢复；系统 DLL 的 EAT 改写还会触发映像与 KnownDlls 不一致。
- **`.rdata` 页保护翻转**：IAT 与 EAT 通常位于 `.rdata`/`.edata`（常合并为只读节），写入前 `VirtualProtect(slot, 8/4, PAGE_READWRITE, &old)` 使该页短暂变为 `PAGE_READWRITE`（`0x04`）或 `PAGE_WRITECOPY`（`0x08`），写回后恢复 `PAGE_READONLY`（`0x02`）或 `PAGE_EXECUTE_READ`（`0x20`）。宿主侧可观测：`VirtualQuery` 连续采样（`MEMORY_BASIC_INFORMATION.Protect`/`State`/`Type`）的 `R → RW → R` 翻转；ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtProtectVirtualMemory` 事件带 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与 `CallStack`/`Rip`（字段随 build 变化，需 Anti-Malware PPL/LightProtection 消费权限）。Sysmon 无通用「页保护切换」事件，不能凭「无 Sysmon 告警」判无行为。对应规则名与阈值**写卡时回填**。
- **延迟导入与绑定导入的旁证**：延迟导入描述符的 `grAttrs` 决定其字段按 RVA 还是绝对 VA 解释；未解析的延迟 IAT 指向延迟加载辅助函数，已解析后才指向目标导出，因此扫描器要区分这两个状态，否则把辅助函数误报为 IAT hook。绑定导入带 `TimeDateStamp` 与转发引用，时间戳不匹配时加载器重绑定并覆盖 IAT，可能与一次性钩子写入竞争；只读枚举绑定目录可解释这类短时不一致。
- **Sysmon 与关联事件**：本卡在**当前进程**内改保护与写槽，通常**不产生** Sysmon 8（`CreateRemoteThread`）与 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20/`PROCESS_VM_OPERATION` 0x8）；跨进程写 IAT/EAT 时才会出现上述事件并另关联 ATT&CK T1055。直接运行靶场 EXE 可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（启用命令行审计时）。Sysmon 7（`ImageLoad`）在本卡不加载新模块，不直接命中。字段与配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；规则方向见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。
- **ATT&CK 回填**：`T1562.001`（Impair Defenses: Disable or Modify Tools，<https://attack.mitre.org/techniques/T1562.001/>；关联对进程内检测/安全函数或导入导出表的修改，清单行指定主编号）；跨进程写入时另见 `T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>）。库内该卡专属检测映射条目与具体规则名、阈值**写卡时回填**；同目录相邻机制见 [x64 内联钩子引擎](x64内联钩子引擎.md) 与 [代码卡 README](../README.md)。

## 清理与回滚

- 程序内正常清理：每条主流程的 `SlotJournal` 在作用域退出时按写入逆序把备份的原 8 字节 IAT 值或原 4 字节 EAT RVA 写回，调用 `FlushInstructionCache`，再由 `PageWriteGuard` 用 `VirtualProtect` 恢复原页保护；随后重新读取槽值并经函数指针/`GetProcAddress` 复核基线。`--selftest` 与 `--help` 不写真实进程内存，无需回滚。
- 异常与崩溃回滚：任何 `CardError`、C++ 异常或栈展开都会触发 `SlotJournal` 与 `PageWriteGuard` 析构，按备份恢复已改槽与页保护；若进程在补丁生效期间被强制终止，改动只存在于该进程内存映像，结束自有靶场进程或恢复测试虚拟机快照即可回到磁盘原状，不手工改写系统 DLL，也不跨进程修补第三方程序。
- 复验方法：先运行 `--selftest` 核对五类目录解析；正式运行后检查 `stderr` 最后一条为 `hook.ok`（异常时为 `fatal`），确认 `slot.restored` 与 `protect.restored` 成对出现；再次运行 `--mode iat`/`--mode eat` 应能重复命中并回到基线。宿主侧可用 `VirtualQuery` 核对 `.rdata` 页保护与运行前一致，或将内存导出表与磁盘 PE 副本逐项比对确认 RVA 无差异。
- 删除测试产物：删除编译产生的 `IAT与EAT钩子与恢复.exe`、`.obj`、重定向的 `stderr` 日志（如 `verify.jsonl`）与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_MODULE_NAME`、`CSKF_IMPORT_NAME`、`CSKF_EXPORT_NAME`、`CSKF_HOOK_FN`、`CSKF_MODE`、`CSKF_INCLUDE_DELAY`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_MODULE_NAME CSKF_IMPORT_NAME CSKF_EXPORT_NAME CSKF_HOOK_FN CSKF_MODE CSKF_INCLUDE_DELAY CSKF_LOG_LEVEL`）；若为采集临时启用 ETW 会话或 Sysmon 配置，用备份恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-201 需求行与交付约定）；本次按限制只写卡文件，未改 README 与交接清单。
- [控制通道与远程任务代码卡 README](../README.md)（目录导航与公共约定）、[x64 内联钩子引擎](x64内联钩子引擎.md)（同目录相近主题，线程冻结与 trampoline 对照）、[Caldera HTML 接触点](../caldera/HTML接触点.md)（同目录已交付参考卡，用于对照卡头、分段与收尾格式）。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)：事件字段、规则方向与 ATT&CK 编号对照。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/说明 | 许可 |
| --- | --- | --- | --- | --- |
| PE Format（Import Directory、Export Directory、Delay-Load Import Tables、Bound Import） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | `IMAGE_IMPORT_DESCRIPTOR`、`IMAGE_EXPORT_DIRECTORY`、`ImgDelayDescr`、`IMAGE_BOUND_IMPORT_DESCRIPTOR` 与转发导出约定 | 文档 CC BY 4.0 |
| GetModuleHandleW function (libloaderapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulehandlew> | 已加载模块基址查询与 `ERROR_MOD_NOT_FOUND` | 文档 CC BY 4.0 |
| VirtualProtect function (memoryapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 改页保护与旧保护输出、只读共享页失败面 | 文档 CC BY 4.0 |
| FlushInstructionCache function (processthreadsapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 修改映像后刷新指令缓存 | 文档 CC BY 4.0 |
| GetProcAddress function (libloaderapi.h) | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getprocaddress> | 按名字/序号解析导出与转发导出行为 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| RFC 8259: The JavaScript Object Notation (JSON) Data Interchange Format | IETF | <https://www.rfc-editor.org/rfc/rfc8259> | STD 90，2017-12；配置文件语法依据 | IETF Trust 版权条款 |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools；T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562.001/> ；<https://attack.mitre.org/techniques/T1055/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、PE 结构体名、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；本卡未复制第三方 hook 库源码，也未引入外部依赖。文中不包含真实域名、公网地址、令牌、凭据、密钥与真实恶意代码，示例配置、时间戳、日志与合成 PE 名称均为虚构或运行时生成。

取得日期：2026-12-23。



