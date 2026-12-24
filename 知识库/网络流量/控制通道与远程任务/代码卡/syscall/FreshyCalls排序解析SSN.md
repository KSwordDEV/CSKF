# FreshyCalls：按导出函数地址排序解析 SSN（R-C2X-208）
语言/运行时：C++17（MSVC 19.3x x64；单文件，仅当前进程） ｜ 平台与架构：Windows 10/11 x64（原生 x64 进程，不含 WOW64/ARM64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅已授权隔离靶场、自有测试虚拟机与自建当前进程；只读已加载 `ntdll.dll` 导出与代码页，无需特殊权限或管理员权限；当前进程 ｜ 动作：`GetModuleHandleW(L"ntdll.dll") → 解析 PE 导出目录 AddressOfNames/AddressOfNameOrdinals/AddressOfFunctions → 收集 Nt*/Zw* 名称对应函数地址 → 过滤非系统调用导出（NtGetTickCount、NtQuerySystemTime、NtCurrentTeb 等，配合入口桩特征 4C 8B D1 B8 校验）→ 按地址升序排序 → 目标函数下标即 SSN；命中后读取目标入口 B8 imm32 立即数做一致性自检，失配则回退 TartarusGate` ｜ 占位符：`<NT_FUNCTION_NAME>`、`<MAX_SSN>`、`<SSN_CACHE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-208 的完整可编译 C++17 单文件实现，源文件保存为 `freshycalls_ssn.cpp`（UTF-8 无 BOM）。面向防守方与学习者说明 FreshyCalls 式 SSN（System Service Number，系统服务号）解析机制：在当前进程内用 `GetModuleHandleW(L"ntdll.dll")` 取得 `ntdll` 基址，解析 PE 导出目录的三张表，筛选 `Nt*`/`Zw*` 导出并合并同址别名、过滤非系统调用导出与转发导出，按函数 RVA 升序排序，以目标在排序表中的下标作为候选 SSN；随后读取目标桩入口 `B8 imm32`（`mov eax, imm32`）立即数做一致性自检，失配或入口被 inline hook 改写时回退 TartarusGate 读号/邻居推算路径，并报告所采用的解析路径、RVA、排序下标与自检结果。

**安全边界**：本卡程序**只做解析与核对，不生成也不执行任何 `syscall` 指令**，不调用 `VirtualProtect`/`VirtualAlloc`，不修改 `ntdll` 或自身可执行页，不打开其他进程，不发起网络连接。解析阶段只读当前进程已映射的 `ntdll` 映像与可选配置文件；仅当显式传入 `--save-cache`（且非 `--selftest`）时才向 `<SSN_CACHE>` 指定的本地路径写入缓存文本。`--selftest` 在内存中构造合成 PE 映像验证正常排序、SSN 空洞、入口 hook、EAT 越界、转发、地址重复与 TartarusGate 邻居耗尽分支，并对本进程真实 `ntdll` 做只读解析，全程不写缓存文件、不执行系统调用桩。所有示例只使用本机进程与占位值，不含真实域名、公网 IP、凭据、密钥或令牌。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制依据库内 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 1–5 节、[FreshyCalls 桩与解析注释](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/FreshyCalls-桩与解析注释.md)、[算法对照](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md) 第 2 节与上游归档 [syscall.cpp](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/FreshyCalls/syscall.cpp)、[syscall.hpp](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/FreshyCalls/syscall.hpp)。

本卡证据状态为 **`文档核对`**：仅做静态撰写与库内源码/文档核对，**未在 Windows 上编译、未运行程序、未采集 ETW-TI、InstrumentationCallback 或 EDR 遥测**，不得把文中输出形态写成 `靶场实测`。上游 FreshyCalls 采用 MPL-2.0（见文末来源与许可），本卡 C++ 源码为按机制与清单调用链独立编写的教学实现，未复制上游函数体；TartarusGate 上游仓库无 `LICENSE` 未归档原文，本卡按其公开算法描述清洁重写并补上边界与有符号运算防护。

### 调用链关键约定与易错点

1. **`GetModuleHandleW` 与上游 PEB 取基址的差别**。清单指定 `GetModuleHandleW(L"ntdll.dll")`，它返回**当前进程已加载**的 `ntdll` 基址，不触发 DLL 加载。上游 FreshyCalls 在 `syscall.cpp:66-70` 直接读 `gs:[0x60]` 取 PEB，再取 `InLoadOrderModuleList.Flink->Flink` 假设「第 1 个是主映像、第 2 个是 ntdll」——遇到加载顺序差异或手工映射模块会取错模块。本卡用 `GetModuleHandleW` 取代该链表偏移假设，并额外用 `GetModuleFileNameW` 与 `GetSystemDirectoryW` 核对模块完整路径等于 `<System32>\ntdll.dll`（`_wcsicmp` 不区分大小写），防止把同名劫持模块当作系统 `ntdll` 解析。

2. **PE 导出三张表与序号（Ordinal）换算**。`IMAGE_EXPORT_DIRECTORY` 位于 `OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT]` 指向的 RVA。`AddressOfNames` 是 `NumberOfNames` 个名称 RVA；`AddressOfNameOrdinals` 是 `NumberOfNames` 个 16 位**函数表下标**（不是导出序号本身），取 `ord = AddressOfNameOrdinals[i]` 后必须校验 `ord < NumberOfFunctions`，再从 `AddressOfFunctions[ord]` 取函数 RVA；导出序号是 `Base + ord`。函数 RVA 为 0 是空槽应跳过；函数 RVA 落在导出目录区间 `[ExportRva, ExportRva + ExportSize)` 内表示**转发导出**（内容为 `DLL.Name` 字符串而非代码），必须排除。所有 RVA 访问前用 `SizeOfImage` 与 `VirtualQuery` 核对范围与可读页，避免 EAT 损坏导致越界读崩溃。

3. **`Nt*`/`Zw*` 别名、`Ntdll*` 前缀与 `compare` 陷阱**。x64 用户态 `ntdll!NtClose` 与 `ntdll!ZwClose` 指向**同一个地址**；若同时收 `Nt*` 与 `Zw*` 而不去重，每个服务被计两次，排序下标与 SSN 错位。本卡把 `Zw` 前缀归一化为 `Nt` 后合并同址项，并在地址层面二次去重。上游 FreshyCalls 只收 `Nt` 前缀并用 `function_name.rfind("Nt", 0) == 0 && function_name.rfind("Ntdll", 0) == std::string::npos && function_name.compare("NtGetTickCount")` 过滤：`rfind("Ntdll", 0)` 只在位置 0 起匹配即排除 `Ntdll*` 用户态辅助导出；`std::string::compare` 返回 0 表示相等，故 `compare("NtGetTickCount")` 非零才表示「不等于」（`!compare` 的同义写法），这是常见误读点。

4. **非系统调用导出过滤不能只靠黑名单**。`NtGetTickCount`（直接读 `KUSER_SHARED_DATA`）、`NtCurrentTeb`（返回 `gs:[0x30]` 的 TEB 指针）、`NtQuerySystemTime`（用户态封装/读取共享时钟而非独立 SSDT 槽位，具体形态随 build 而异）等 `Nt*` 前缀导出不占或不应按 `KiServiceTable` 桩处理，本卡默认排除表显式过滤这三项。硬编码黑名单无法穷举未来 build 的新导出，因此还要结合**入口桩特征 `4C 8B D1 B8`**（`mov r10, rcx; mov eax, imm32`）与所在可执行节校验：非标准桩入口的 `Nt*` 候选不进入干净桩基线核对，并在自检阶段参与异常计数。

5. **inline hook 与 EAT hook 对「过滤」的影响相反——最易踩坑**。把桩入口 `4C 8B D1 B8` 校验写成「不匹配就不放进排序数组」在 EDR inline hook（桩首写 `E9 rel32`）场景下会**漏掉真实服务槽位，使其后所有候选下标减 1，SSN 全部错位**。正确区分是：**inline hook** 只改桩字节不改导出 RVA，地址顺序不变，应**保留在地址排序候选集中**，只在读 `imm32` 自检时转入 TartarusGate 邻居推算（TartarusGate 额外检查 `+0` 与 `+3` 处的 `E9`）；**EAT hook** 改导出表 RVA（指向 `.text` 外跳板、其他模块或重复地址），会破坏地址顺序或造成重复，属于排序假设失效场景。本卡对 inline hook 保留排序位置、对越出可执行节的 RVA 剔除并记入 `outOfExecNames` 供目标级 `E_VERIFY` 报错，对多个不同 canonical 名共享同一 RVA 计数 `sharedRvaAnomalies` 并按 RVA 去重排序，避免重复地址直接推高后续下标。

6. **排序下标即 SSN 的前提与「imm32 自检 + TartarusGate 回退」语义**。`KiServiceTable` 下标按 `ntoskrnl` 服务例程地址排序分配，ntdll 桩按 SSN 升序紧密排列，因此把过滤后的桩地址升序排序、下标从 0 起计数即得候选 SSN（上游 `syscall.hpp:65-72` 的 `ExtractSyscallsNumbers` 正是 `uint32_t syscall_no = 0` 逐项递增；注意 SSN 0 是合法下标，不能像部分 Hell's Gate 示例那样把 0 一律当无效）。本卡排序下标**只是假设值**：命中后用目标桩 `B8` 后 4 字节小端立即数（校验高 2 字节为 `00 00`）核对 `imm32 == sortedIndex`；相等则 `method=freshycalls_sort` 返回。若不相等（如清单行指出的部分 Windows 11 版本 SSN 非连续/存在空洞、EAT/重复地址扰动排序）且目标入口 `imm32` 可读，则回退 TartarusGate 读取目标 `imm32`，并额外检查前后最近的干净邻居 `imm32` 严格单调递增以排除单桩 `mov eax` 篡改，通过则 `method=tartarusgate_imm32` 返回桩立即数而非错误下标。若目标入口被 `E9` hook 挡住，TartarusGate 在 `±0x20×idx`（`idx=1..500`，先高地址后低地址）找干净邻居，按 `邻居 imm32 - dir*idx`（`dir=+1` 表示高地址邻居、`dir=-1` 表示低地址邻居；高地址邻居 SSN 比目标大 `idx` 故减去 `idx`）推算；推算结果若与排序下标同时存在却不一致，抛 `E_VERIFY`（退出 3），绝不把 0 或未核对值当成功返回。

7. **TartarusGate 的边界与残余盲区**。上游 TartarusGate 用 `(high << 8) | low - idx` 时 `|` 优先级低于 `-`（先减再或，低字节借位污染高位），且不检查 `±idx*0x20` 是否越出代码页。本卡清洁重写改用 64 位有符号加减 `int64_t(nSsn) + int64_t(dir)*idx`，限定候选在可执行节内且属于已收集的导出 RVA 集合，结果须在 `0..<MAX_SSN>` 内。残余盲区须照实告知学习者：当目标与相邻桩**同时被 hook** 且附近恰有 SSN 空洞时，排序下标与 `邻居 imm32 - dir*idx` 可能同时偏离真实 SSN 而恰好互相一致；因此 `method=tartarusgate_neighbor` 的结果在靶场教学中应再与磁盘未 hook `ntdll` 基线或内核侧事件交叉核对（磁盘桩核对方法见同主题卡 [SSN解析.md](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SSN解析.md)）。

8. **桩内 `syscall` 指令偏移与解析的独立关系**。FreshyCalls `FindSyscallInstruction`（`syscall.hpp:78-96`）依次检查 `+0x12`（Win10 TH2+：`4C 8B D1 B8 imm32` 后有 10 字节 `test [7FFE0308h],1; jne`）与 `+0x8`（早期布局）是否为 `0F 05`，找不到时上游 `CallSyscall` 回退到载荷 `.text` 的 `manual_syscall_stub`。本卡把这两个偏移作为 `syscall_offset` 观测字段一并报告，便于防守方理解「排序不依赖桩内指令偏移，但间接桩定位 `syscall` 依赖偏移」。`FindSyscallInstruction` 只查两字节 `0F 05` 不核对前序指令，不能单独作为桩未被改写的证据。

9. **`<MAX_SSN>` 与 `<SSN_CACHE>` 的安全语义**。`<MAX_SSN>` 是候选 SSN 与推算结果的上界护栏（默认 4096，允许 64–65535）：目标 `imm32` 或推算值超过该上限即视为异常，不当作合法号使用。`<SSN_CACHE>` 是本地缓存文件路径，文件首行记录当前 `ntdll` 的 PE 指纹四元组（`TimeDateStamp`、`SizeOfImage`、`CheckSum`、`NumberOfFunctions`），第二行记录 `canonical_name ssn rva_hex`。缓存只在 `--use-cache` 时读取，且**只作交叉核对提示**：指纹不符、格式错误或缓存值与实时自检结果不一致时记 `cache.miss` 并采用实时自检结果，绝不让过期缓存覆盖当前进程的解析结论；`--selftest` 只在内存中测试缓存指纹匹配/失配，不落盘。

## 配置、占位符与日志

占位符按 D02 第 2 节与第 6 节命名规则注入，只列本卡用到的项。前三个为清单 R-C2X-208 指定的卡内专用占位符（未列入 D02 第 2.2–2.8 固定表，按 D02 四层规则在卡内声明）；后两个为 D02 第 2.4 节固定占位符：

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<NT_FUNCTION_NAME>`（本卡清单声明） | string，默认 `NtClose`；`^(Nt\|Zw)[A-Za-z0-9]{1,60}$`，拒绝 `Ntdll` 前缀与 `NtGetTickCount`/`NtQuerySystemTime`/`NtCurrentTeb` 黑名单名 | `nt_function_name` | `CSKF_NT_FUNCTION_NAME` | `CSKF_NT_FUNCTION_NAME_DEFAULT` | `--function` | 要解析的导出函数名；`Zw` 自动归一化为 `Nt` 查表；属于非系统调用黑名单时按参数错误退出 1（`E_ARG`） |
| `<MAX_SSN>`（本卡清单声明） | uint32，默认 `4096`；十进制整数，范围 64–65535 | `max_ssn`（JSON 整数，非字符串） | `CSKF_MAX_SSN` | `CSKF_MAX_SSN_DEFAULT` | `--max-ssn` | SSN 合理性上界护栏：限制排序下标、`imm32` 与邻居推算值不得超过该值；越界即自检失败并回退或退出 3 |
| `<SSN_CACHE>`（本卡清单声明） | path，默认 `./ssn_cache.txt`；非空、无 NUL、长度 ≤260 字符 | `ssn_cache` | `CSKF_SSN_CACHE` | `CSKF_SSN_CACHE_DEFAULT` | `--ssn-cache` | 单目标缓存文件路径（两行至多，UTF-8 无 BOM 纯文本）；仅 `--use-cache` 读取、`--save-cache` 写入，绑定 ntdll PE 指纹 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB，UTF-8 无 BOM，顶层对象，拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有布尔/流程选项（非 D02 占位符）：`--selftest`（只读自检：内存合成 PE 模型场景 + 本进程 `ntdll` 只读解析，不写缓存、不执行 syscall）、`--use-cache`（读取 `<SSN_CACHE>` 并与实时自检结果核对）、`--save-cache`（把本次自检通过的解析结果写入 `<SSN_CACHE>`，与 `--selftest` 同用时忽略写入）、`--help`（打印用法退出 0）。

合并顺序：命令行 > `CSKF_*` 环境变量（非空才覆盖）> JSON 字段 > 编译期默认宏。默认配置文件不存在时跳过文件层并记一次 WARN；显式 `--config` 或 `CSKF_CONFIG` 指向的文件不存在退出 1（`E_ARG`）、读取被拒退出 4（`E_PERM`）。错误分类按 D02 第 3.2 节细分：JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、嵌套超 64 层或尾随内容退出 3（`E_JSON`）；JSON 字段类型不符（如字符串字段给了数值、`max_ssn` 给了字符串或浮点数）与 `CSKF_MAX_SSN` 环境变量非十进制数字退出 3（`E_VERIFY`）；`max_ssn` 数值越界（含 JSON 负数整数）、`log_level` 非枚举、`nt_function_name` 格式非法或命令行参数错误退出 1（`E_ARG`）。未知 JSON 字段忽略，只把字段名记入一次 `WARN` 日志，不打印字段值。

隔离靶场 `cskf.json` 示例（仅本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "nt_function_name": "NtClose",
  "max_ssn": 4096,
  "ssn_cache": "./ssn_cache.txt"
}
```
条件：仅在已授权隔离靶场的临时目录使用；测试后删除，不提交入库；JSON 块按 RFC 8259 不支持注释与尾随逗号，`max_ssn` 必须写 JSON 数字而非字符串。
检测/噪声：读取配置只访问本地文件（可能出现在主机文件读取审计中），不写配置原文到日志；`config.loaded` 只记合并后的级别、目标名、上限与模式布尔值。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，UTF-8 无 BOM，每行一个完整 JSON 对象，行尾 `\n`，单条 ≤4 KiB：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `freshycalls`）、`event`、`session_id`（空串 `""`）、`task_id`（空串 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`（短码加简短原因）、`bytes`、`duration_ms`，不适用时省略不写 `null`。事件名：`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`config.loaded`、`module.loaded`、`export.parsed`、`export.anomaly`（WARN）、`selfcheck.ok`、`selfcheck.fallback`（WARN）、`tartarus.neighbor`、`cache.hit`、`cache.miss`（WARN）、`cache.written`、`selftest.begin`、`selftest.case`、`selftest.ok`、`result.ok`、`fatal`（ERROR）。

一条虚构的成功流程日志示例（时间戳、RVA 与数值均为示意，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"freshycalls","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO target=NtClose max_ssn=4096 selftest=0"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"freshycalls","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll System32 module verified: size_of_image=0x266000 num_funcs=2450"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"freshycalls","event":"export.parsed","session_id":"","task_id":"","rc":0,"msg":"sorted unique stubs=470 forwarders_skipped=1 non_syscall_skipped=2 shared_rva_anomalies=0"}
{"ts":"2026-12-23T08:00:00.127Z","level":"INFO","component":"freshycalls","event":"selfcheck.ok","session_id":"","task_id":"","rc":0,"msg":"target=NtClose sorted_index=15 imm32=15 consistent=1 method=freshycalls_sort"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"freshycalls","event":"result.ok","session_id":"","task_id":"","rc":0,"msg":"resolved: target=NtClose ssn=15 method=freshycalls_sort tartarus_fallback=0"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方按需重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验；非默认配置不存在时才会出现 `config.default_missing`。
检测/噪声：这些日志是程序自产记录，不是 Windows 系统遥测；`msg` 只含函数名、下标、SSN 与计数，不输出绝对内存地址（VA）、配置原文、凭据或令牌。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部内存模型断言与本进程只读解析通过；正常模式解析与一致性自检成功（含经 TartarusGate 回退且自检通过的 `tartarusgate_imm32`/`tartarusgate_neighbor` 路径） |
| 1 | `E_ARG` | 未知参数、选项缺值；`--log-level` 非枚举；`<NT_FUNCTION_NAME>` 格式非法、带 `Ntdll` 前缀或属于非系统调用黑名单；`--max-ssn` 非十进制数字或越出 64–65535；JSON `max_ssn` 为整数但为负或越界；`<SSN_CACHE>` 为空/超 260 字符/含 NUL；显式 `--config` 或 `CSKF_CONFIG` 指向的配置文件不存在 |
| 2 | `E_INTERNAL` | 未预期 C++ 标准异常或未知异常；配置文件打开/读取发生非权限类 I/O 失败；`--save-cache` 写缓存发生非权限类失败（本卡不联网，不产生 `E_NET`/`E_TIMEOUT`） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、嵌套超深、尾随内容（`E_JSON`）；JSON 字段类型不符、`CSKF_MAX_SSN` 非十进制数字（`E_VERIFY`）；`ntdll` 未加载或路径不在 System32、PE 头/导出表/序号越界非法、目标为转发导出、目标 RVA 不在可执行节、TartarusGate 邻居耗尽、推算值越界或与排序下标冲突、邻居单调性核对失败（`E_VERIFY`） |
| 4 | `E_PERM` | 读取配置文件被系统拒绝（`ERROR_ACCESS_DENIED`）；`--save-cache` 写缓存文件被拒（缓存读取失败只记 `cache.miss` WARN，不导致退出 4） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W4 /O2 /D_CRT_SECURE_NO_WARNINGS freshycalls_ssn.cpp /link /MACHINE:X64 kernel32.lib`（MSVC 19.3x / VS 2022 x64 工具集，Windows SDK 10.0.22621；默认生成 `freshycalls_ssn.exe`；编译期宏覆盖用 `/DCSKF_NT_FUNCTION_NAME_DEFAULT=\"NtClose\"`、数字宏 `/DCSKF_MAX_SSN_DEFAULT=4096` 不加引号，规则见 D02 第 6.1 节；`.exe`/`.obj` 不提交入库）。

校验：`jq -e . cskf.json >/dev/null && ./freshycalls_ssn.exe --selftest 2>verify.jsonl && jq -c . verify.jsonl >/dev/null`（Windows cmd/PowerShell 把 `./freshycalls_ssn.exe` 写成 `freshycalls_ssn.exe`；需先构建且存在已校验的 `cskf.json` 或直接运行 `./freshycalls_ssn.exe --selftest`；`--selftest` 只读内存模型与本进程 `ntdll`，期望退出码 0、`stdout` 末行 `selftest ok`，`verify.jsonl` 用后可删；本卡写卡时未实际编译运行）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块（块首句标注文件名与段序）与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行段标注注释，并整体置于第 14 段收束的匿名命名空间结构内）即得可由 `构建：` 命令处理的单文件 `freshycalls_ssn.cpp`。所有导出解析与桩读取均做 RVA 范围与可读内存页检查；程序不调用任何 `Nt*`/`Zw*` 函数指针，也不含 `syscall` 机器码执行路径。

### 1. 文件头、编译期宏、常量与受控错误类型

本段给出编译护栏（仅 `_M_X64`）、标准头文件、五个编译期默认宏、过滤常量与非系统调用黑名单判定，以及携带 D02 退出码和短码的 `CardError`。所有解析逻辑放在匿名命名空间内，避免污染外部链接。

```cpp
// freshycalls_ssn.cpp 第 1/14 段：文件头、编译期宏、常量与受控错误类型
// freshycalls_ssn.cpp —— R-C2X-208 FreshyCalls：按导出函数地址排序解析 SSN（仅教学核对，只读）
// 用途：在当前进程只读解析 ntdll PE 导出，收集/过滤 Nt* 与 Zw* 桩并排序求候选 SSN，
//       再以目标入口 B8 imm32 立即数自检，失配时回退 TartarusGate 算法；不执行任何 syscall。
// 输入：D02 四层配置（--config/--log-level/--function/--max-ssn/--ssn-cache 与对应 CSKF_* 环境变量）
//       以及 --selftest、--use-cache、--save-cache、--help。
// 依赖：MSVC 19.3x x64（_M_X64）、Windows SDK 10.0.22621、kernel32.lib 与 C++17 标准库。
// 输出：stdout 一行结果摘要或自检摘要；stderr 输出 D02 JSON Lines；退出码 0–4。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // 目标平台 Windows 10/11
#endif
#include <windows.h>
#include <winnt.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>

#if !defined(_M_X64)
#error "本卡仅支持 MSVC x64（_M_X64）；32 位/WOW64 的 ntdll 桩布局与 gs:[0x30] 等假设不同"
#endif

// 编译期默认宏：D02 四层合并的最低优先级兜底，均可由 /D 覆盖；只放隔离靶场默认值。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_NT_FUNCTION_NAME_DEFAULT
#define CSKF_NT_FUNCTION_NAME_DEFAULT "NtClose"
#endif
#ifndef CSKF_MAX_SSN_DEFAULT
#define CSKF_MAX_SSN_DEFAULT 4096
#endif
#ifndef CSKF_SSN_CACHE_DEFAULT
#define CSKF_SSN_CACHE_DEFAULT "./ssn_cache.txt"
#endif

namespace {
// 限制与常量：配置文件上限 1 MiB（D02）、JSON 嵌套深度上限 64、导出名字符串最长 512 字节。
constexpr uint64_t kMaxConfigBytes = 1048576;
constexpr int kMaxJsonDepth = 64;
constexpr uint32_t kMaxExportNameLen = 512;
// 桩等距步长 0x20 与 TartarusGate 邻居扫描最大步数 500（与库内算法对照一致）。
constexpr uint32_t kStubStep = 0x20, kTartarusMaxIdx = 500;
// 缓存文本上限 64 KiB（本卡缓存只有两行，留足裕量防异常大文件占内存）与路径长度上限 260。
constexpr uint64_t kMaxCacheBytes = 65536;
constexpr size_t kMaxPathLen = 260;
// 未挂钩 x64 系统调用桩前 4 字节：mov r10, rcx（3 字节）+ mov eax, imm32（B8）。
constexpr uint8_t kStubOpcode[4] = {0x4C, 0x8B, 0xD1, 0xB8};

// IsNonSyscallNtName：判断 canonical Nt* 名是否属于已知非独立系统调用导出黑名单。
// 输入为已归一化为 Nt 前缀的名字，返回 true 表示应在收集排序时剔除；这些函数不占常规 SSDT 桩槽位。
bool IsNonSyscallNtName(const std::string& canonical) {
    static const char* const kList[] = {"NtGetTickCount", "NtQuerySystemTime", "NtCurrentTeb"};
    for (const char* n : kList) if (canonical == n) return true;
    return false;
}

// CardError：受控异常；code 为 D02 退出码 0–4，shortCode 为 D02 短码，detail 为简短原因（不含地址/凭据）。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
int g_logThreshold = 1;  // 默认 INFO（0=DEBUG, 1=INFO, 2=WARN, 3=ERROR），配置合并后更新
```

条件：见卡头前提；本段需以 MSVC 19.3x x64 编译，`/utf-8` 保证中文注释与字符串字面量编码一致，源码保存为 UTF-8 无 BOM。
检测/噪声：本段只有宏、常量与类型声明，无独立运行行为；随主流程加载时不产生额外系统事件。

### 2. JSON Lines 日志与通用文本/路径辅助

本段实现 D02 第 4 节的 `stderr` JSON Lines 日志输出 `EmitLog`，以及级别解析、JSON 字符串转义、RFC 3339 UTC 毫秒时间戳、十六进制格式化与 ANSI 转宽字符路径辅助。日志统一固定 `component=freshycalls`、`session_id`/`task_id` 为空串，不写绝对 VA。

```cpp
// freshycalls_ssn.cpp 第 2/14 段：JSON Lines 日志与通用文本/路径辅助
// LevelOf：把级别名映射为 0..3；输入非 DEBUG/INFO/WARN/ERROR 时返回 -1 供调用方判 E_ARG。
int LevelOf(const std::string& s) {
    if (s == "DEBUG") return 0;
    if (s == "INFO") return 1;
    if (s == "WARN") return 2;
    if (s == "ERROR") return 3;
    return -1;
}

// JsonEscape：转义 JSON 字符串内部字符；输入任意字节串，控制字符转为 \u00XX，UTF-8 字节原样保留。
std::string JsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c < 0x20) {
            char buf[8]; std::snprintf(buf, sizeof(buf), "\\u%04x", c); out += buf;
        } else out += static_cast<char>(c);
    }
    return out;
}

// UtcNow：取系统时钟格式化为 YYYY-MM-DDTHH:MM:SS.mmmZ（RFC 3339 UTC 毫秒）；gmtime_s 失败时返回全零占位时间。
std::string UtcNow() {
    auto now = std::chrono::system_clock::now();
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(now.time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm tmUtc{};
    if (gmtime_s(&tmUtc, &sec) != 0) return "1970-01-01T00:00:00.000Z";
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  tmUtc.tm_year + 1900, tmUtc.tm_mon + 1, tmUtc.tm_mday,
                  tmUtc.tm_hour, tmUtc.tm_min, tmUtc.tm_sec, static_cast<long long>(ms % 1000));
    return buf;
}

// EmitLog：按 D02 固定字段向 stderr 写一行 JSON Lines；lvl 低于 g_logThreshold 直接丢弃。
// 输入级别数值/名称、事件名、rc、msg、可选 err 与 bytes/durationMs；写失败不改变程序退出码。
void EmitLog(int lvl, const char* levelName, const std::string& event, int rc,
             const std::string& msg, const std::string& err = std::string(),
             long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logThreshold) return;
    std::string line = "{\"ts\":\"" + UtcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"freshycalls\",\"event\":\"" + JsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + JsonEscape(msg.substr(0, 256)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + JsonEscape(err.substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}

// HexU64：输出小写无 0x 前缀十六进制，供 stdout/缓存记录 RVA；纯内存格式化，无失败分支。
std::string HexU64(uint64_t v) {
    const char* digits = "0123456789abcdef";
    char buf[20]; size_t n = 0;
    do { buf[n++] = digits[v & 0xF]; v >>= 4; } while (v && n < sizeof(buf));
    std::string out; out.reserve(n);
    while (n > 0) out.push_back(buf[--n]);
    return out;
}

// ToWide：把 ANSI argv/配置字符串转成 UTF-16 供 Win32 宽字符 API 使用；空串或转换失败返回空 wstring。
std::wstring ToWide(const std::string& s) {
    if (s.empty()) return std::wstring();
    int n = MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return std::wstring();
    std::wstring w(static_cast<size_t>(n), L'\0');
    if (!MultiByteToWideChar(CP_ACP, 0, s.c_str(), -1, &w[0], n)) return std::wstring();
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
```

条件：见卡头前提；本段需可写 `stderr`（重定向失败时 `fprintf` 失败被忽略，不改退出码）；路径参数经 `CP_ACP` 转换，含非 ANSI 字符路径建议用 UTF-8 代码页或 ASCII 路径测试。
检测/噪声：`EmitLog` 写出 `stderr` 管道或重定向文件（文件创建由调用方 shell 完成）；其余函数纯内存计算，无独立系统遥测。

### 3. UTF-8 校验、配置 JSON 层结构与字符串解析

本段提供 RFC 3629 UTF-8 合法性检查，定义只保存本卡 4 个 JSON 字段提取结果与未知键列表的 `JsonLayer`、解析游标 `JsonParser`，以及带深度保护的 `DepthGuard` 和严格 JSON 字符串解析（含 UTF-16 代理对处理）。

```cpp
// freshycalls_ssn.cpp 第 3/14 段：UTF-8 校验、配置 JSON 层结构与字符串解析
// ValidUtf8：按 RFC 3629 校验字节串 UTF-8 编码；拒绝截断序列、非 10xxxxxx 续字节、过长编码、>U+10FFFF 与代理区。
bool ValidUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接前进
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;  // 续字节高位模式必须为 10
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}

// JsonLayer：JSON 文件层提取结果；has* 标记字段是否出现，bad* 标记类型不符（调用方归 E_VERIFY）。
// maxSsnText 保存整数字面量原文（如 "-1" 或 "999999"），越界与否留给数值校验层判 E_ARG。
struct JsonLayer {
    bool loaded = false;
    bool hasLog = false, badLog = false; std::string logLevel;
    bool hasFunc = false, badFunc = false; std::string func;
    bool hasMaxSsn = false, badMaxSsn = false; std::string maxSsnText;
    bool hasCache = false, badCache = false; std::string cache;
    std::vector<std::string> unknown;
};

// JsonParser：单遍递归下降游标；s 引用外部文本（生命周期须覆盖解析全程），p 为字节偏移。
struct JsonParser { const std::string& s; size_t p = 0; int depth = 0; JsonLayer* out = nullptr; };

// DepthGuard：进入作用域深度 +1、析构 -1，保证任何提前 return 都不会泄漏递归深度计数。
struct DepthGuard { int& d; explicit DepthGuard(int& v) : d(v) { ++d; } ~DepthGuard() { --d; } };

// JsonWs：跳过 RFC 8259 允许的四种空白字符（空格、Tab、CR、LF）。
void JsonWs(JsonParser& jp) {
    while (jp.p < jp.s.size()) {
        char c = jp.s[jp.p];
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n') ++jp.p; else break;
    }
}

// JsonHex4：读取恰好 4 位十六进制字符到 out；不足 4 位或含非十六进制字符返回 false。
bool JsonHex4(JsonParser& jp, unsigned int& out) {
    if (jp.p + 4 > jp.s.size()) return false;
    out = 0;
    for (int k = 0; k < 4; ++k) {
        char c = jp.s[jp.p++];
        int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
        if (d < 0) return false;
        out = (out << 4) | static_cast<unsigned int>(d);
    }
    return true;
}

// AppendUtf8：把已排除代理项的 Unicode 码点编码为 1–4 字节 UTF-8 追加到 out。
void AppendUtf8(std::string& out, unsigned int cp) {
    if (cp <= 0x7F) out += static_cast<char>(cp);
    else if (cp <= 0x7FF) {
        out += static_cast<char>(0xC0 | (cp >> 6)); out += static_cast<char>(0x80 | (cp & 0x3F));
    } else if (cp <= 0xFFFF) {
        out += static_cast<char>(0xE0 | (cp >> 12)); out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F));
        out += static_cast<char>(0x80 | (cp & 0x3F));
    } else {
        out += static_cast<char>(0xF0 | (cp >> 18)); out += static_cast<char>(0x80 | ((cp >> 12) & 0x3F));
        out += static_cast<char>(0x80 | ((cp >> 6) & 0x3F)); out += static_cast<char>(0x80 | (cp & 0x3F));
    }
}

// JsonParseString：解析带双引号的 JSON 字符串并解码转义到 out；未闭合、未转义控制字符、非法转义或孤立代理返回 false。
bool JsonParseString(JsonParser& jp, std::string& out) {
    if (jp.p >= jp.s.size() || jp.s[jp.p] != '"') return false;
    ++jp.p; out.clear();
    while (jp.p < jp.s.size()) {
        unsigned char c = static_cast<unsigned char>(jp.s[jp.p++]);
        if (c == '"') return true;
        if (c < 0x20) return false;  // RFC 8259 禁止字符串内出现未转义 C0 控制字符
        if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
        if (jp.p >= jp.s.size()) return false;
        char e = jp.s[jp.p++];
        switch (e) {
            case '"': out.push_back('"'); break;   case '\\': out.push_back('\\'); break;
            case '/': out.push_back('/'); break;   case 'b': out.push_back('\b'); break;
            case 'f': out.push_back('\f'); break;  case 'n': out.push_back('\n'); break;
            case 'r': out.push_back('\r'); break;  case 't': out.push_back('\t'); break;
            case 'u': {
                unsigned int cp = 0, lo = 0;
                if (!JsonHex4(jp, cp)) return false;
                // 高代理 D800..DBFF 后必须紧跟 \uDC00..\uDFFF；孤立低代理直接拒绝
                if (cp >= 0xD800 && cp <= 0xDBFF) {
                    if (jp.p + 2 > jp.s.size() || jp.s[jp.p] != '\\' || jp.s[jp.p + 1] != 'u') return false;
                    jp.p += 2;
                    if (!JsonHex4(jp, lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                AppendUtf8(out, cp);
                break;
            }
            default: return false;
        }
    }
    return false;
}
```

条件：见卡头前提；`JsonParser.s` 必须在解析期间保持有效且已确认无 BOM、UTF-8 合法；本段只做内存字符串处理。
检测/噪声：无独立行为，随主流程（配置合并与 JSON 解析）触发；纯内存计算，不产生文件、注册表或进程事件。

### 4. 严格 JSON 值解析与配置文件读取

本段实现数值/字面量词法、递归值解析与顶层对象提取（拒绝重复键，提取 4 个已知字段并记录未知字段名），以及 `LoadJsonLayer` 配置文件读取：默认路径缺失跳过文件层，显式路径缺失抛 `E_ARG`、权限被拒抛 `E_PERM`、超限或 JSON 非法抛 `E_JSON`。

```cpp
// freshycalls_ssn.cpp 第 4/14 段：严格 JSON 值解析与配置文件读取
// 前向声明：对象与任意值互相递归；kind 约定 0=仅校验语法跳过、1=期望字符串、2=期望整数、4=根对象。
bool JsonParseObject(JsonParser& jp, bool isRoot);
bool JsonParseValue(JsonParser& jp, int kind, std::string& strOut, std::string& numOut, bool& badType);

// JsonMatchLit：在游标处精确匹配 true/false/null 字面量；命中前移游标并返回 true，否则不动游标。
bool JsonMatchLit(JsonParser& jp, const char* lit) {
    size_t n = std::strlen(lit);
    if (jp.s.compare(jp.p, n, lit) != 0) return false;
    jp.p += n; return true;
}

// JsonParseNumber：校验 RFC 8259 数值词法；tok 保存原始数字文本，isInt 标记是否不含小数点与指数（即整数）。
bool JsonParseNumber(JsonParser& jp, std::string& tok, bool& isInt) {
    size_t start = jp.p;
    bool hasFracOrExp = false;
    if (jp.p < jp.s.size() && jp.s[jp.p] == '-') ++jp.p;  // 可选负号
    if (jp.p >= jp.s.size()) return false;
    if (jp.s[jp.p] == '0') ++jp.p;  // 前导 0 后不得紧跟其他数字
    else {
        if (jp.s[jp.p] < '1' || jp.s[jp.p] > '9') return false;
        while (jp.p < jp.s.size() && jp.s[jp.p] >= '0' && jp.s[jp.p] <= '9') ++jp.p;
    }
    if (jp.p < jp.s.size() && jp.s[jp.p] == '.') {
        hasFracOrExp = true; ++jp.p;
        size_t ds = jp.p;
        while (jp.p < jp.s.size() && jp.s[jp.p] >= '0' && jp.s[jp.p] <= '9') ++jp.p;
        if (jp.p == ds) return false;  // 小数点后至少一位数字
    }
    if (jp.p < jp.s.size() && (jp.s[jp.p] == 'e' || jp.s[jp.p] == 'E')) {
        hasFracOrExp = true; ++jp.p;
        if (jp.p < jp.s.size() && (jp.s[jp.p] == '+' || jp.s[jp.p] == '-')) ++jp.p;
        size_t ds = jp.p;
        while (jp.p < jp.s.size() && jp.s[jp.p] >= '0' && jp.s[jp.p] <= '9') ++jp.p;
        if (jp.p == ds) return false;
    }
    isInt = !hasFracOrExp;
    tok = jp.s.substr(start, jp.p - start);
    return true;
}

// JsonParseObject：解析 { ... } 并拒绝重复键；isRoot 为 true 时向 jp.out 写入已知字段值与类型错误标记。
bool JsonParseObject(JsonParser& jp, bool isRoot) {
    if (jp.p >= jp.s.size() || jp.s[jp.p] != '{') return false;
    ++jp.p;
    std::set<std::string> keys;
    JsonWs(jp);
    if (jp.p < jp.s.size() && jp.s[jp.p] == '}') { ++jp.p; return true; }
    for (;;) {
        JsonWs(jp);
        std::string key;
        if (!JsonParseString(jp, key) || !keys.insert(key).second) return false;
        JsonWs(jp);
        if (jp.p >= jp.s.size() || jp.s[jp.p] != ':') return false;
        ++jp.p; JsonWs(jp);
        int kind = 0;
        if (isRoot && jp.out) {
            if (key == "log_level" || key == "nt_function_name" || key == "ssn_cache") kind = 1;
            else if (key == "max_ssn") kind = 2;
        }
        std::string strOut, numOut; bool badType = false;
        if (!JsonParseValue(jp, kind, strOut, numOut, badType)) return false;
        if (isRoot && jp.out) {
            JsonLayer& L = *jp.out;
            if (key == "log_level" && kind == 1) { L.hasLog = true; L.badLog = badType; if (!badType) L.logLevel = strOut; }
            else if (key == "nt_function_name" && kind == 1) { L.hasFunc = true; L.badFunc = badType; if (!badType) L.func = strOut; }
            else if (key == "ssn_cache" && kind == 1) { L.hasCache = true; L.badCache = badType; if (!badType) L.cache = strOut; }
            else if (kind == 2) { L.hasMaxSsn = true; L.badMaxSsn = badType; if (!badType) L.maxSsnText = numOut; }
            else if (kind == 0) L.unknown.push_back(key);
        }
        JsonWs(jp);
        if (jp.p >= jp.s.size()) return false;
        if (jp.s[jp.p] == ',') { ++jp.p; continue; }
        if (jp.s[jp.p] == '}') { ++jp.p; return true; }
        return false;
    }
}

// JsonParseValue：按 kind 解析当前值；kind 1/2 遇到非期望类型时置 badType 并以 kind 0 完成语法校验后返回 true。
// 返回 false 仅表示 JSON 语法本身非法（调用方归 E_JSON）。
bool JsonParseValue(JsonParser& jp, int kind, std::string& strOut, std::string& numOut, bool& badType) {
    DepthGuard dg(jp.depth);
    if (jp.depth > kMaxJsonDepth) return false;
    JsonWs(jp);
    if (jp.p >= jp.s.size()) return false;
    char c = jp.s[jp.p];
    bool dummyBad = false;
    if (kind == 1 && c != '"') { badType = true; return JsonParseValue(jp, 0, strOut, numOut, dummyBad); }
    if (kind == 2) {
        if (c != '-' && (c < '0' || c > '9')) { badType = true; return JsonParseValue(jp, 0, strOut, numOut, dummyBad); }
        std::string tok; bool isInt = false;
        if (!JsonParseNumber(jp, tok, isInt)) return false;
        if (!isInt) badType = true; else numOut = tok;
        return true;
    }
    if (kind == 4 && c != '{') return false;  // 顶层必须是 JSON 对象
    if (c == '{') return JsonParseObject(jp, kind == 4);
    if (c == '[') {
        ++jp.p; JsonWs(jp);
        if (jp.p < jp.s.size() && jp.s[jp.p] == ']') { ++jp.p; return true; }
        for (;;) {
            if (!JsonParseValue(jp, 0, strOut, numOut, dummyBad)) return false;
            JsonWs(jp);
            if (jp.p >= jp.s.size()) return false;
            if (jp.s[jp.p] == ',') { ++jp.p; continue; }
            if (jp.s[jp.p] == ']') { ++jp.p; return true; }
            return false;
        }
    }
    if (c == '"') return JsonParseString(jp, strOut);
    if (c == 't') return JsonMatchLit(jp, "true");
    if (c == 'f') return JsonMatchLit(jp, "false");
    if (c == 'n') return JsonMatchLit(jp, "null");
    if (c == '-' || (c >= '0' && c <= '9')) { std::string tok; bool isInt = false; return JsonParseNumber(jp, tok, isInt); }
    return false;
}

// ReadSmallFile：只读打开 path 并读取至多 maxBytes+1 字节到 data；文件不存在返回 false，权限拒绝抛 E_PERM(4)，其余 I/O 失败抛 E_INTERNAL(2)。
bool ReadSmallFile(const std::wstring& path, uint64_t maxBytes, std::string& data, bool isConfig) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) return false;
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "file read access denied");
        throw CardError(2, "E_INTERNAL", "file open failed with Win32 error " + std::to_string(e));
    }
    data.clear();
    char buf[8192]; DWORD got = 0;
    bool ok = true;
    for (;;) {
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) { ok = false; break; }
        if (got == 0) break;
        data.append(buf, got);
        // 超过上限立即停止，避免恶意大文件耗尽内存
        if (data.size() > maxBytes) break;
    }
    CloseHandle(h);
    if (!ok) throw CardError(2, "E_INTERNAL", "file read failed");
    if (data.size() > maxBytes)
        throw CardError(3, isConfig ? "E_JSON" : "E_VERIFY", "file exceeds size limit");
    return true;
}

// LoadJsonLayer：解析配置路径（--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT）并读取校验 JSON 层到 out。
// 显式路径不存在抛 E_ARG(1)；默认路径不存在跳过文件层；JSON 非法抛 E_JSON(3)。
void LoadJsonLayer(const std::string& cliPath, bool cliExplicit, JsonLayer& out) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = cliExplicit || (envCfg && *envCfg);
    std::string path = !cliPath.empty() ? cliPath : (envCfg && *envCfg ? envCfg : CSKF_CONFIG_DEFAULT);
    std::wstring wpath = ToWide(path);
    if (wpath.empty()) throw CardError(1, "E_ARG", "config path encoding invalid or empty");
    std::string text;
    bool exists = ReadSmallFile(wpath, kMaxConfigBytes, text, true);
    if (!exists) {
        if (explicitCfg) throw CardError(1, "E_ARG", "explicit config file not found");
        EmitLog(2, "WARN", "config.default_missing", 0, "default config missing; using defaults/other layers");
        return;
    }
    // 拒绝 UTF-8 BOM 与非 UTF-8 文本（D02 3.2）
    if (text.size() >= 3 && static_cast<uint8_t>(text[0]) == 0xEF &&
        static_cast<uint8_t>(text[1]) == 0xBB && static_cast<uint8_t>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config has UTF-8 BOM");
    if (!ValidUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    JsonParser jp{text}; jp.out = &out;
    std::string so, no; bool bad = false;
    if (!JsonParseValue(jp, 4, so, no, bad)) throw CardError(3, "E_JSON", "config JSON syntax or root object invalid");
    JsonWs(jp);
    if (jp.p != text.size()) throw CardError(3, "E_JSON", "trailing content after top-level JSON object");
    out.loaded = true;
}
```

条件：见卡头前提；本段读取的配置文件 ≤1 MiB，路径长度与编码须可转为有效 Win32 宽字符路径；`LoadJsonLayer` 在 `MergeConfig` 之前调用。
检测/噪声：只读打开配置文件会产生本地文件读取行为（受文件审计策略影响时可见），不写文件、不改配置；失败通过 `CardError` 上抛，由 `main` 统一记一条 `fatal` JSONL。

### 5. 命令行选项解析与十进制无符号数解析

本段定义 `CliOptions` 保存命令行层覆盖值与流程开关，`Usage` 打印用法，`ParseArgs` 严格检查参数名与值（未知参数、缺值或空值均抛 `E_ARG`），并提供严格十进制 `ParseU32Dec` 供命令行、`max_ssn` 与缓存文本解析复用。

```cpp
// freshycalls_ssn.cpp 第 5/14 段：命令行选项解析与十进制无符号数解析
// CliOptions：命令行解析结果；cli map 的键使用 JSON 字段名（log_level/nt_function_name/max_ssn/ssn_cache）便于四层合并。
struct CliOptions {
    std::string configPath;
    bool explicitConfig = false, selftest = false, useCache = false, saveCache = false, help = false;
    std::map<std::string, std::string> cli;
};

// Usage：向 stdout 打印命令行帮助，无返回值；示例全部指向本机进程与相对路径占位值。
void Usage() {
    std::printf(
        "FreshyCalls sorted-export SSN resolver (R-C2X-208, lab self-process only, no syscall executed)\n"
        "  --config <path>        JSON config path (default ./cskf.json; > CSKF_CONFIG > macro)\n"
        "  --log-level <L>        DEBUG|INFO|WARN|ERROR\n"
        "  --function <Nt|ZwName> target ntdll export name (default NtClose)\n"
        "  --max-ssn <64..65535>  SSN sanity upper bound (default 4096)\n"
        "  --ssn-cache <path>     cache file path <=260 chars (default ./ssn_cache.txt)\n"
        "  --use-cache            read cache and cross-check against live self-check result\n"
        "  --save-cache           write verified result to cache file (ignored with --selftest)\n"
        "  --selftest             in-memory synthetic PE scenarios + read-only ntdll parse; no cache write\n"
        "  --help                 print this help and exit 0\n");
}

// ParseArgs：顺序扫描 argv[1..]；--help 立即标记 help 并结束扫描，其余未知/缺值参数抛 CardError(1,"E_ARG")。
CliOptions ParseArgs(int argc, char** argv) {
    CliOptions o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i] ? argv[i] : "";
        // 取下一个非空参数值；缺值或空串统一按 E_ARG 拒绝
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc || !argv[i + 1] || !argv[i + 1][0])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return std::string(argv[++i]);
        };
        if (a == "--help") { o.help = true; return o; }
        if (a == "--selftest") o.selftest = true;
        else if (a == "--use-cache") o.useCache = true;
        else if (a == "--save-cache") o.saveCache = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") o.cli["log_level"] = need("--log-level");
        else if (a == "--function") o.cli["nt_function_name"] = need("--function");
        else if (a == "--max-ssn") o.cli["max_ssn"] = need("--max-ssn");
        else if (a == "--ssn-cache") o.cli["ssn_cache"] = need("--ssn-cache");
        else throw CardError(1, "E_ARG", "unknown argument: " + a.substr(0, 64));
    }
    return o;
}

// ParseU32Dec：严格按十进制解析无符号 32 位整数；只接受 '0'..'9'，拒绝正负号、空白、0x 前缀与超 UINT32_MAX 溢出。
bool ParseU32Dec(const std::string& s, uint32_t& out) {
    if (s.empty()) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<uint64_t>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;  // 防止 uint32 回绕绕过范围检查
    }
    out = static_cast<uint32_t>(v);
    return true;
}
```

条件：见卡头前提；`argc`/`argv` 来自 MSVC CRT 入口；本段不读取环境变量，环境变量合并在第 6 段完成。
检测/噪声：只读 argv 与 `stdout`（仅 `--help`）；`stdout` 帮助文本不是系统遥测，不产生文件或网络行为。

### 6. 四层配置合并与字段校验

本段完成 D02 四层合并：字符串字段按命令行 > 环境变量 > JSON > 编译宏取值，JSON 类型不符抛 `E_VERIFY`；`max_ssn` 区分「命令行/JSON 数值语法错或越界归 `E_ARG`」与「环境变量非十进制数字归 `E_VERIFY`」。校验通过后设置日志阈值、记录未知字段与 `config.loaded` 摘要。

```cpp
// freshycalls_ssn.cpp 第 6/14 段：四层配置合并与字段校验
// RuntimeConfig：合并并校验后的运行配置；targetCanonical 为归一化后的 Nt* 名，selftest/useCache/saveCache 控制流程。
struct RuntimeConfig {
    std::string logLevel, targetCanonical, cachePath;
    uint32_t maxSsn = 4096;
    bool selftest = false, useCache = false, saveCache = false;
};

// MergeConfig：按 D02 优先级合并并校验全部字段；失败抛对应退出码与短码的 CardError，无返回值。
RuntimeConfig MergeConfig(const CliOptions& cli, const JsonLayer& json) {
    // 字符串字段合并辅助：CLI 非空 > 环境变量非空 > JSON（检查 bad 类型标记）> 默认值。
    auto mergeStr = [&](const char* cliKey, const char* envKey, bool jHas, bool jBad,
                        const std::string& jVal, const std::string& defVal) -> std::string {
        auto it = cli.cli.find(cliKey);
        if (it != cli.cli.end()) return it->second;
        const char* ev = std::getenv(envKey);
        if (ev && *ev) return std::string(ev);
        if (jHas) {
            if (jBad) throw CardError(3, "E_VERIFY", std::string("JSON field type mismatch: ") + cliKey);
            return jVal;
        }
        return defVal;
    };
    RuntimeConfig cfg;
    cfg.logLevel = mergeStr("log_level", "CSKF_LOG_LEVEL", json.hasLog, json.badLog, json.logLevel, CSKF_LOG_LEVEL_DEFAULT);
    cfg.cachePath = mergeStr("ssn_cache", "CSKF_SSN_CACHE", json.hasCache, json.badCache, json.cache, CSKF_SSN_CACHE_DEFAULT);
    std::string funcRaw = mergeStr("nt_function_name", "CSKF_NT_FUNCTION_NAME", json.hasFunc, json.badFunc, json.func,
                                   CSKF_NT_FUNCTION_NAME_DEFAULT);

    // max_ssn 合并：CLI > CSKF_MAX_SSN > JSON > CSKF_MAX_SSN_DEFAULT；解析与范围分开归类错误。
    uint32_t maxSsn = static_cast<uint32_t>(CSKF_MAX_SSN_DEFAULT);
    auto itMax = cli.cli.find("max_ssn");
    const char* envMax = std::getenv("CSKF_MAX_SSN");
    if (itMax != cli.cli.end()) {
        if (!ParseU32Dec(itMax->second, maxSsn)) throw CardError(1, "E_ARG", "--max-ssn must be decimal uint32");
    } else if (envMax && *envMax) {
        // D02 3.2：环境变量数字按十进制解析失败归 E_VERIFY(3)
        if (!ParseU32Dec(envMax, maxSsn)) throw CardError(3, "E_VERIFY", "CSKF_MAX_SSN must be decimal uint32");
    } else if (json.hasMaxSsn) {
        if (json.badMaxSsn) throw CardError(3, "E_VERIFY", "JSON max_ssn must be an integer number");
        // JSON 负数整数或非 uint32 字面量属于数值越界，归 E_ARG(1)
        if ((!json.maxSsnText.empty() && json.maxSsnText[0] == '-') || !ParseU32Dec(json.maxSsnText, maxSsn))
            throw CardError(1, "E_ARG", "JSON max_ssn out of uint32 range");
    }
    if (maxSsn < 64 || maxSsn > 65535) throw CardError(1, "E_ARG", "max_ssn must be within 64..65535");

    int lv = LevelOf(cfg.logLevel);
    if (lv < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logThreshold = lv;  // 阈值在后续日志写出前生效

    // 目标名格式校验：Nt/Zw 后 1..60 位字母数字，不允许 Ntdll 前缀或内嵌 NUL。
    bool prefixOk = funcRaw.size() >= 3 && funcRaw.size() <= 62 &&
                    ((funcRaw[0] == 'N' && funcRaw[1] == 't') || (funcRaw[0] == 'Z' && funcRaw[1] == 'w'));
    if (!prefixOk || funcRaw.rfind("Ntdll", 0) == 0) throw CardError(1, "E_ARG", "target name must match Nt*/Zw* without Ntdll prefix");
    for (size_t i = 2; i < funcRaw.size(); ++i) {
        unsigned char c = static_cast<unsigned char>(funcRaw[i]);
        if (c >= 0x80 || !std::isalnum(c)) throw CardError(1, "E_ARG", "target name contains non-alphanumeric character");
    }
    cfg.targetCanonical = (funcRaw[0] == 'Z') ? "Nt" + funcRaw.substr(2) : funcRaw;
    // 黑名单中的非系统调用导出名直接拒绝作为解析目标，避免教学误用（排序内部同样会过滤它们）
    if (IsNonSyscallNtName(cfg.targetCanonical))
        throw CardError(1, "E_ARG", "target is a known non-syscall ntdll export");

    // 缓存路径边界：非空、无内嵌 NUL、长度不超过 260 字符。
    if (cfg.cachePath.empty() || cfg.cachePath.size() > kMaxPathLen || cfg.cachePath.find('\0') != std::string::npos)
        throw CardError(1, "E_ARG", "ssn_cache path invalid (empty, >260 chars or contains NUL)");
    cfg.maxSsn = maxSsn; cfg.selftest = cli.selftest; cfg.useCache = cli.useCache; cfg.saveCache = cli.saveCache;

    // 未知 JSON 字段只记字段名不记值；超过 16 个只汇总前 16 个防日志刷屏。
    size_t nWarn = std::min<size_t>(json.unknown.size(), 16);
    for (size_t i = 0; i < nWarn; ++i)
        EmitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + json.unknown[i].substr(0, 64));
    EmitLog(1, "INFO", "config.loaded", 0,
            "config loaded: log_level=" + cfg.logLevel + " target=" + cfg.targetCanonical +
            " max_ssn=" + std::to_string(cfg.maxSsn) + " selftest=" + (cfg.selftest ? "1" : "0"));
    return cfg;
}
```

条件：见卡头前提；须先执行 `LoadJsonLayer` 再调用 `MergeConfig`；`std::isalnum` 参数先转 `unsigned char` 并限定 ASCII，避免高位字节 UB。
检测/噪声：读取 `CSKF_*` 环境变量与内存 JSON 值；写 `stderr` 日志（`config.loaded` 与可选 WARN），不修改环境变量、不写配置文件。

### 7. 内存映像只读边界检查与 PE 导出表解析

本段实现 `VirtualQuery` 可读页检查、`PeView` 结构与导出目录解析：校验 `MZ`/`PE` 签名、AMD64 机器类型、可选头魔数、节表与三张导出表的 RVA/大小均在 `SizeOfImage` 内且内存页可读。真实 `ntdll` HMODULE 与 `--selftest` 的合成字节缓冲区共用同一解析器。

```cpp
// freshycalls_ssn.cpp 第 7/14 段：内存映像只读边界检查与 PE 导出表解析
// IsReadableRange：用 VirtualQuery 逐区域确认 [ptr, ptr+bytes) 已提交、非 PAGE_GUARD 且页保护允许读取；bytes=0 恒真。
bool IsReadableRange(const void* ptr, size_t bytes) {
    if (bytes == 0) return true;
    if (!ptr) return false;
    uintptr_t cur = reinterpret_cast<uintptr_t>(ptr), end = cur + bytes;
    if (end < cur) return false;  // 指针加法溢出防护
    while (cur < end) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (VirtualQuery(reinterpret_cast<LPCVOID>(cur), &mbi, sizeof(mbi)) != sizeof(mbi)) return false;
        if (mbi.State != MEM_COMMIT || (mbi.Protect & PAGE_GUARD) != 0) return false;
        DWORD p = mbi.Protect & 0xFF;
        bool readable = p == PAGE_READONLY || p == PAGE_READWRITE || p == PAGE_WRITECOPY ||
                        p == PAGE_EXECUTE_READ || p == PAGE_EXECUTE_READWRITE || p == PAGE_EXECUTE_WRITECOPY;
        if (!readable) return false;
        uintptr_t next = reinterpret_cast<uintptr_t>(mbi.BaseAddress) + mbi.RegionSize;
        if (next <= cur) return false;  // 区域大小异常导致死循环防护
        cur = next;
    }
    return true;
}

// InImage：判断 [rva, rva+bytes) 是否完整落在 [0, imageSize) 内；用 uint64_t 计算避免 32 位加法回绕。
bool InImage(uint32_t rva, uint64_t bytes, uint32_t imageSize) {
    return rva < imageSize && bytes <= static_cast<uint64_t>(imageSize - rva);
}

// PeView：只读 PE 导出视图；base 为模块内存基址（非磁盘文件偏移），execSections 记录各可执行节的 (起始 RVA, 长度)。
struct PeView {
    const uint8_t* base = nullptr;
    uint32_t sizeOfImage = 0, exportRva = 0, exportSize = 0, numFuncs = 0, numNames = 0;
    uint32_t timeDateStamp = 0, checkSum = 0;
    const uint32_t* addrFuncs = nullptr;
    const uint32_t* addrNames = nullptr;
    const uint16_t* nameOrds = nullptr;
    std::vector<std::pair<uint32_t, uint64_t>> execSections;
};

// RvaData：把模块内 RVA 与字节数转为可读内存指针；越出 SizeOfImage 或所在页不可读返回 nullptr。
const uint8_t* RvaData(const PeView& pv, uint32_t rva, uint64_t bytes) {
    if (!pv.base || !InImage(rva, bytes, pv.sizeOfImage) || bytes == 0) return nullptr;
    const uint8_t* p = pv.base + rva;
    return IsReadableRange(p, static_cast<size_t>(bytes)) ? p : nullptr;
}

// InExecSection：判断 [rva, rva+bytes) 是否完整落在某个带 IMAGE_SCN_MEM_EXECUTE 属性的节内。
bool InExecSection(const PeView& pv, uint32_t rva, uint64_t bytes) {
    for (const auto& sec : pv.execSections) {
        uint64_t start = sec.first, len = sec.second;
        if (rva >= start && static_cast<uint64_t>(rva) - start < len &&
            bytes <= len - (static_cast<uint64_t>(rva) - start)) return true;
    }
    return false;
}

// ParsePeView：只读解析 baseAddr 处的 PE 头与导出目录填充 pv；签名、架构、范围或表越界均抛 E_VERIFY(3)。
void ParsePeView(const void* baseAddr, PeView& pv) {
    if (!baseAddr || !IsReadableRange(baseAddr, sizeof(IMAGE_DOS_HEADER)))
        throw CardError(3, "E_VERIFY", "module base headers unreadable");
    const uint8_t* base = static_cast<const uint8_t*>(baseAddr);
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 || dos->e_lfanew > 0x100000)
        throw CardError(3, "E_VERIFY", "invalid DOS header or e_lfanew");
    // NT 头按字节偏移读取前先检查连续内存可读，避免 e_lfanew 指向未映射页
    if (!IsReadableRange(base + dos->e_lfanew, sizeof(IMAGE_NT_HEADERS64)))
        throw CardError(3, "E_VERIFY", "NT headers out of readable memory");
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        throw CardError(3, "E_VERIFY", "not an AMD64 PE32+ image");
    uint32_t imgSize = nt->OptionalHeader.SizeOfImage;
    if (imgSize < 0x10000 || imgSize > 512u * 1024u * 1024u)
        throw CardError(3, "E_VERIFY", "SizeOfImage out of plausible range");
    WORD nsec = nt->FileHeader.NumberOfSections;
    if (nsec == 0 || nsec > 96) throw CardError(3, "E_VERIFY", "NumberOfSections invalid");
    const uint8_t* secBase = reinterpret_cast<const uint8_t*>(&nt->OptionalHeader) + nt->FileHeader.SizeOfOptionalHeader;
    if (!IsReadableRange(secBase, nsec * sizeof(IMAGE_SECTION_HEADER)))
        throw CardError(3, "E_VERIFY", "section table unreadable");
    const IMAGE_SECTION_HEADER* secs = reinterpret_cast<const IMAGE_SECTION_HEADER*>(secBase);

    pv = PeView{}; pv.base = base; pv.sizeOfImage = imgSize;
    pv.timeDateStamp = nt->FileHeader.TimeDateStamp; pv.checkSum = nt->OptionalHeader.CheckSum;
    for (WORD i = 0; i < nsec; ++i) {
        uint64_t len = secs[i].VirtualSize > secs[i].SizeOfRawData ? secs[i].VirtualSize : secs[i].SizeOfRawData;
        if ((secs[i].Characteristics & IMAGE_SCN_MEM_EXECUTE) != 0 && len > 0 && secs[i].VirtualAddress < imgSize)
            pv.execSections.push_back({secs[i].VirtualAddress, std::min<uint64_t>(len, imgSize - secs[i].VirtualAddress)});
    }
    const IMAGE_DATA_DIRECTORY& dir = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    pv.exportRva = dir.VirtualAddress; pv.exportSize = dir.Size;
    if (dir.VirtualAddress == 0 || dir.Size < sizeof(IMAGE_EXPORT_DIRECTORY))
        throw CardError(3, "E_VERIFY", "export directory missing");
    const uint8_t* expBytes = RvaData(pv, pv.exportRva, sizeof(IMAGE_EXPORT_DIRECTORY));
    if (!expBytes) throw CardError(3, "E_VERIFY", "export directory RVA unreadable");
    const IMAGE_EXPORT_DIRECTORY* exp = reinterpret_cast<const IMAGE_EXPORT_DIRECTORY*>(expBytes);
    if (exp->NumberOfFunctions == 0 || exp->NumberOfFunctions > 0x100000 || exp->NumberOfNames > 0x100000)
        throw CardError(3, "E_VERIFY", "export table counts implausible");
    pv.numFuncs = exp->NumberOfFunctions; pv.numNames = exp->NumberOfNames;
    // 三张表分别按各自元素宽度校验整块可读，防止 NameOrdinals 按 4 字节误算越界
    if (!RvaData(pv, exp->AddressOfFunctions, uint64_t(pv.numFuncs) * 4) ||
        !RvaData(pv, exp->AddressOfNames, uint64_t(pv.numNames) * 4) ||
        !RvaData(pv, exp->AddressOfNameOrdinals, uint64_t(pv.numNames) * 2))
        throw CardError(3, "E_VERIFY", "one of AddressOfFunctions/Names/NameOrdinals out of image");
    pv.addrFuncs = reinterpret_cast<const uint32_t*>(pv.base + exp->AddressOfFunctions);
    pv.addrNames = reinterpret_cast<const uint32_t*>(pv.base + exp->AddressOfNames);
    pv.nameOrds = reinterpret_cast<const uint16_t*>(pv.base + exp->AddressOfNameOrdinals);
}

// ReadNameAtRva：从模块内 RVA 读取以 NUL 结尾的可打印 ASCII 导出名（上限 512 字节）；越界、不可读或含控制字节返回 false。
bool ReadNameAtRva(const PeView& pv, uint32_t rva, std::string& out) {
    out.clear();
    for (uint32_t i = 0; i < kMaxExportNameLen; ++i) {
        if (static_cast<uint64_t>(rva) + i >= pv.sizeOfImage) return false;
        const uint8_t* p = RvaData(pv, rva + i, 1);
        if (!p) return false;
        if (*p == 0) return true;
        if (*p < 0x20 || *p > 0x7E) return false;
        out.push_back(static_cast<char>(*p));
    }
    return false;
}
```

条件：见卡头前提；本段只读调用 `VirtualQuery` 与内存解引用，输入模块（真实 `ntdll` 或 `--selftest` 内存合成 PE 向量）在调用期间必须保持映射/存活。
检测/噪声：`VirtualQuery` 与只读页访问属于当前进程内内存查询，不产生 Sysmon 8/10、页保护修改或网络事件；遍历大量导出名页会被具备内存读监控的用户态钩子观察到，详见「对应检测观测」。

### 8. 导出筛选、黑名单/转发过滤与地址升序排序表

本段实现 `BuildSortedTable`：遍历 `AddressOfNames` 收集 `Nt*`/`Zw*`，排除 `Ntdll*`、非系统调用黑名单、空槽、转发导出与 `.text` 外 RVA，把 `Zw` 归一为 `Nt` 合并同址别名，最后用地址有序的 `std::map` 去重并按 RVA 升序编号，同时记录各类异常计数供自检核对。

```cpp
// freshycalls_ssn.cpp 第 8/14 段：导出筛选、黑名单/转发过滤与地址升序排序表
// SortedTable：排序后的候选基线与诊断信息；rvaToIndex 的 value 是从 0 起的排序下标（候选 SSN）。
struct SortedTable {
    std::vector<uint32_t> rvas;
    std::map<uint32_t, size_t> rvaToIndex;
    std::map<std::string, uint32_t> nameToRva, forwarderNames, outOfExecNames;
    std::set<std::string> conflictNames;  // 同名 canonical 对应多个不同 RVA 的异常项
    size_t forwardersSkipped = 0, nonSyscallSkipped = 0, outOfExecSkipped = 0;
    size_t zwAliasMerged = 0, sharedRvaAnomalies = 0, canonicalConflicts = 0;
};

// IsForwarderRva：函数 RVA 落在导出目录自身数据区间 [exportRva, exportRva+exportSize) 内即为转发导出。
bool IsForwarderRva(const PeView& pv, uint32_t rva) {
    return rva >= pv.exportRva && static_cast<uint64_t>(rva) < static_cast<uint64_t>(pv.exportRva) + pv.exportSize;
}

// BuildSortedTable：构建按地址升序的候选排序表；输入已通过 ParsePeView 的 pv。
// 注意：inline hook（E9）不改导出 RVA，其 RVA 仍保留在排序候选集中，避免漏掉服务槽位导致后续下标整体减 1。
// 导出 ordinal 越界或名称不可读说明导出表结构损坏，直接抛 CardError(3,"E_VERIFY")。
SortedTable BuildSortedTable(const PeView& pv) {
    SortedTable t;
    std::map<uint32_t, std::string> byRva;  // 键为去重后的 RVA，std::map 键序天然完成地址升序排序
    for (uint32_t i = 0; i < pv.numNames; ++i) {
        std::string name;
        if (!ReadNameAtRva(pv, pv.addrNames[i], name))
            throw CardError(3, "E_VERIFY", "export name RVA unreadable or non-ASCII string");
        // 只收 Nt/Zw 前缀；排除 Ntdll* 用户态辅助导出（上游 rfind("Ntdll",0) 同义）
        bool isZw = name.size() >= 2 && name[0] == 'Z' && name[1] == 'w';
        bool isNt = name.size() >= 2 && name[0] == 'N' && name[1] == 't';
        if (!isNt && !isZw) continue;
        if (name.rfind("Ntdll", 0) == 0) continue;

        uint16_t ord = pv.nameOrds[i];  // 名称序数项是 AddressOfFunctions 的下标，不是 Base+序号
        if (ord >= pv.numFuncs) throw CardError(3, "E_VERIFY", "AddressOfNameOrdinals entry exceeds NumberOfFunctions");
        uint32_t rva = pv.addrFuncs[ord];
        if (rva == 0) continue;  // 空导出槽位跳过
        std::string canonical = isZw ? ("Nt" + name.substr(2)) : name;

        if (IsNonSyscallNtName(canonical)) { ++t.nonSyscallSkipped; continue; }
        if (IsForwarderRva(pv, rva)) {
            ++t.forwardersSkipped;
            t.forwarderNames.emplace(canonical, rva);  // 记录以便目标恰为转发导出时给出明确报错
            continue;
        }
        if (!InExecSection(pv, rva, 8)) {
            // RVA 指向非可执行节：疑似 EAT hook 指向外部跳板或数据区，不纳入干净桩候选，但单独登记
            ++t.outOfExecSkipped;
            t.outOfExecNames.emplace(canonical, rva);
            continue;
        }

        auto exist = t.nameToRva.find(canonical);
        if (exist != t.nameToRva.end()) {
            if (exist->second == rva) { if (isZw) ++t.zwAliasMerged; }  // Nt/Zw 同址别名正常合并
            else { ++t.canonicalConflicts; t.conflictNames.insert(canonical); }  // 同名不同址属异常
            continue;
        }
        t.nameToRva[canonical] = rva;
        if (byRva.find(rva) != byRva.end()) ++t.sharedRvaAnomalies;  // 两个不同 canonical 名共享同一地址（非 Nt/Zw 对）
        else byRva.emplace(rva, canonical);
    }
    size_t idx = 0;
    for (const auto& kv : byRva) {
        t.rvas.push_back(kv.first);
        t.rvaToIndex[kv.first] = idx++;
    }
    return t;
}
```

条件：见卡头前提；`pv` 须已通过 `ParsePeView` 且底层模块内存/合成向量在调用期间保持有效。
检测/噪声：本段顺序扫描 `NumberOfNames` 项名称并读取 `AddressOfFunctions` 部分表项；只读内存，无 `GetProcAddress` 调用与模块加载，不触发 Sysmon 7。

### 9. 桩字节检查与 TartarusGate 回退算法（清洁重写）

本段实现 `InspectStub`（入口 `4C 8B D1 B8` 与高 16 位 `00 00` 校验、提取 `imm32`、`+0`/`+3` 处 `E9` hook 检测、FreshyCalls `+0x12`/`+0x8` 的 `0F 05` 偏移探测）与 `TartarusGateResolve`（非 hook 时直读目标 `imm32`，被 hook 时在边界与导出表约束下做 `±0x20×idx` 邻居推算，修复上游位运算优先级与越界缺陷）。

```cpp
// freshycalls_ssn.cpp 第 9/14 段：桩字节检查与 TartarusGate 回退算法（清洁重写）
// StubInfo：目标或邻居桩前 20 字节的只读检查结果；imm32Ok 要求入口为 4C 8B D1 B8 且 imm32 高 2 字节为 00 00（允许 SSN=0）。
struct StubInfo {
    bool readable = false, cleanEntry = false, imm32Ok = false;
    uint32_t imm32 = 0;
    bool hooked0 = false, hooked3 = false;
    int syscallOffset = -1;  // FreshyCalls 布局探测结果：0x12、0x8 或 -1（未识别）
};

// InspectStub：只读检查 rva 处前 20 字节；页不可读或越出映像返回 readable=false，不抛异常（由调用方按策略处理）。
StubInfo InspectStub(const PeView& pv, uint32_t rva) {
    StubInfo s;
    const uint8_t* p = RvaData(pv, rva, 20);  // 覆盖 +0x12/+0x13 的 0F 05 检查
    if (!p) return s;
    s.readable = true;
    s.hooked0 = (p[0] == 0xE9);       // 入口 5 字节 JMP rel32 跳板
    s.hooked3 = (p[3] == 0xE9);       // TartarusGate 补充：mov r10,rcx 之后在 +3 处下 JMP
    s.cleanEntry = (std::memcmp(p, kStubOpcode, 4) == 0);
    s.imm32 = static_cast<uint32_t>(p[4]) | (static_cast<uint32_t>(p[5]) << 8) |
              (static_cast<uint32_t>(p[6]) << 16) | (static_cast<uint32_t>(p[7]) << 24);
    s.imm32Ok = s.cleanEntry && p[6] == 0x00 && p[7] == 0x00;
    // FreshyCalls FindSyscallInstruction 只匹配 0F 05 两字节，不核对前序 test/jne 或 imm32
    if (p[0x12] == 0x0F && p[0x13] == 0x05) s.syscallOffset = 0x12;
    else if (p[8] == 0x0F && p[9] == 0x05) s.syscallOffset = 0x08;
    return s;
}

// TartarusResult：TartarusGate 解析结果；viaNeighbor 标记是否由邻居推算（false 表示直读目标桩 imm32）。
struct TartarusResult {
    bool ok = false, viaNeighbor = false;
    uint32_t ssn = 0, neighborSsn = 0, neighborRva = 0;
    int idx = 0, dir = 0;
};

// TartarusGateResolve：清洁重写 TartarusGate 算法（上游仓库无 LICENSE，仅按库内算法对照描述实现）。
// 输入目标 RVA 与已排序候选表 tbl、上界 maxSsn；目标未被 E9 hook 且入口干净时直接返回其 imm32（<=maxSsn）；
// 否则按 idx=1..500、先 +0x20 高地址后 -0x20 低地址扫描干净且属于导出 RVA 集合的邻居，按 邻居 SSN - dir*idx 推算（dir=+1 高地址）。
// 修复上游两处缺陷：1) 用 int64_t 有符号加减替代 (high<<8)|low-idx 的优先级/借位错误；2) 候选限制在可执行节内，防越界读。
TartarusResult TartarusGateResolve(const PeView& pv, uint32_t targetRva,
                                   const SortedTable& tbl, uint32_t maxSsn) {
    TartarusResult res;
    StubInfo ti = InspectStub(pv, targetRva);
    // TartarusGate 分支 1：目标入口未在 +0/+3 被 E9 覆盖且匹配 4C 8B D1 B8，直接读 imm32（本卡仍要求 <= maxSsn）
    if (ti.imm32Ok && !ti.hooked0 && !ti.hooked3) {
        if (ti.imm32 <= maxSsn) { res.ok = true; res.ssn = ti.imm32; }
        return res;
    }
    const int dirs[2] = {+1, -1};  // TartarusGate DOWN=+32（高地址）先查，UP=-32（低地址）后查
    for (uint32_t idx = 1; idx <= kTartarusMaxIdx; ++idx) {
        for (int k = 0; k < 2; ++k) {
            int dir = dirs[k];
            int64_t cand64 = static_cast<int64_t>(targetRva) + static_cast<int64_t>(dir) * idx * kStubStep;
            if (cand64 <= 0 || cand64 >= pv.sizeOfImage) continue;
            uint32_t candRva = static_cast<uint32_t>(cand64);
            // 候选必须落在可执行节内且是已收集的导出桩 RVA，避免扫描到普通代码里的巧合字节
            if (!InExecSection(pv, candRva, 8) || !tbl.rvaToIndex.count(candRva)) continue;
            StubInfo ns = InspectStub(pv, candRva);
            if (!ns.imm32Ok) continue;  // 邻居也被 hook 或布局不符，继续外扩搜索
            // 地址升序对应 SSN 升序：高地址邻居（dir=+1）的 SSN = 目标 SSN + idx，故目标 = 邻居 SSN - dir*idx；
            // 低地址邻居（dir=-1）的 SSN = 目标 SSN - idx，同式即 邻居 SSN + idx（注：部分二手伪代码此处 +/- 写反）
            int64_t inferred = static_cast<int64_t>(ns.imm32) - static_cast<int64_t>(dir) * static_cast<int64_t>(idx);
            if (inferred < 0 || inferred > static_cast<int64_t>(maxSsn)) continue;
            res.ok = true; res.viaNeighbor = true; res.ssn = static_cast<uint32_t>(inferred);
            res.neighborSsn = ns.imm32; res.neighborRva = candRva; res.idx = static_cast<int>(idx); res.dir = dir;
            return res;
        }
    }
    return res;  // 500 步内无干净等距导出邻居：ok=false，绝不返回默认 0 冒充成功
}
```

条件：见卡头前提；邻居推算要求 ntdll 桩在目标附近保持约 `0x20` 等距且相邻步内 SSN 连续（与 TartarusGate 原生假设一致）。
检测/噪声：本段对目标与相邻候选桩代码页做只读字节读取，相比正常 `call NtXxx` 多出相邻桩 `4C 8B D1 B8` 模式扫描行为；不修改任何桩字节。

### 10. 排序自检与 TartarusGate 回退编排（ResolveTarget）

本段把「按地址升序取下标 → `B8 imm32` 自检 → 失配回退 TartarusGate」串成单一入口 `ResolveTarget`：一致时走 `freshycalls_sort`；目标 `imm32` 可读但与下标不一致时走 `tartarusgate_imm32` 并核对邻居单调性；目标入口被 `E9` hook 或布局异常时走 `tartarusgate_neighbor` 并要求与可用排序下标一致，否则退出 3。

```cpp
// freshycalls_ssn.cpp 第 10/14 段：排序自检与 TartarusGate 回退编排（ResolveTarget）
// ResolveOutcome：一次解析的结果与自检轨迹；method 取值 freshycalls_sort / tartarusgate_imm32 / tartarusgate_neighbor。
struct ResolveOutcome {
    std::string targetName, method;
    uint32_t targetRva = 0, ssn = 0, sortedIndex = 0, imm32 = 0, syscallOffset = 0xFFFFFFFFu;
    bool sortedIndexValid = false, imm32Ok = false, tartarusUsed = false;
};

// CheckNeighborBracket：在目标地址前后各最多 4 个 0x20 步内找最近的干净导出邻居，核对 imm32 严格单调递增。
// 目的：防止单桩 B8 imm32 被单独篡改时直接信任其立即数；找不到某侧邻居（如靠近边界）不算矛盾，发现逆序立即返回 false。
bool CheckNeighborBracket(const PeView& pv, const SortedTable& tbl, uint32_t targetRva, uint32_t ssn) {
    bool haveLo = false, haveHi = false;
    for (uint32_t step = 1; step <= 4 && !(haveLo && haveHi); ++step) {
        for (int dir = -1; dir <= 1; dir += 2) {
            if ((dir < 0 && haveLo) || (dir > 0 && haveHi)) continue;
            int64_t r = static_cast<int64_t>(targetRva) + static_cast<int64_t>(dir) * step * kStubStep;
            if (r < 0 || r >= pv.sizeOfImage) continue;
            uint32_t nrva = static_cast<uint32_t>(r);
            if (!InExecSection(pv, nrva, 8) || !tbl.rvaToIndex.count(nrva)) continue;
            StubInfo ns = InspectStub(pv, nrva);
            if (!ns.imm32Ok) continue;  // 邻居被 hook 时跳过找下一个干净邻居
            if (dir < 0) { if (ns.imm32 >= ssn) return false; haveLo = true; }  // 低地址邻居 SSN 必须更小
            else { if (ns.imm32 <= ssn) return false; haveHi = true; }          // 高地址邻居 SSN 必须更大
        }
    }
    return true;
}

// ResolveTarget：主解析函数；先查排序下标，再用目标入口 imm32 自检，失配或被 hook 时按 TartarusGate 回退。
// 任何分支无法同时满足自身一致性约束（或推算 SSN 超出 maxSsn、与排序下标冲突）均抛 CardError(3,"E_VERIFY")，不返回未核对号。
ResolveOutcome ResolveTarget(const PeView& pv, const SortedTable& tbl, const RuntimeConfig& cfg) {
    ResolveOutcome out; out.targetName = cfg.targetCanonical;
    // 0. 先拦截同名对应多个不同 RVA 的冲突导出，避免静默使用第一个地址
    if (tbl.conflictNames.count(cfg.targetCanonical))
        throw CardError(3, "E_VERIFY", "target canonical name has conflicting RVAs in export table");
    auto itN = tbl.nameToRva.find(cfg.targetCanonical);
    if (itN == tbl.nameToRva.end()) {
        if (tbl.forwarderNames.count(cfg.targetCanonical))
            throw CardError(3, "E_VERIFY", "target is a forwarded export, not a syscall stub");
        if (tbl.outOfExecNames.count(cfg.targetCanonical))
            throw CardError(3, "E_VERIFY", "target RVA outside executable sections (possible EAT hook)");
        throw CardError(3, "E_VERIFY", "target export not found among filtered ntdll Nt stubs");
    }
    out.targetRva = itN->second;
    auto itIdx = tbl.rvaToIndex.find(out.targetRva);
    if (itIdx != tbl.rvaToIndex.end()) {
        out.sortedIndex = static_cast<uint32_t>(itIdx->second);
        out.sortedIndexValid = (out.sortedIndex <= cfg.maxSsn);
    }
    StubInfo info = InspectStub(pv, out.targetRva);
    out.imm32Ok = info.imm32Ok; out.imm32 = info.imm32;
    out.syscallOffset = info.syscallOffset >= 0 ? static_cast<uint32_t>(info.syscallOffset) : 0xFFFFFFFFu;

    // 1. 一致路径：目标入口干净可读且 imm32 == 排序下标（<= maxSsn），FreshyCalls 排序结论得到立即数印证
    if (info.imm32Ok && out.sortedIndexValid && info.imm32 == out.sortedIndex) {
        out.ssn = info.imm32; out.method = "freshycalls_sort";
        EmitLog(1, "INFO", "selfcheck.ok", 0,
                "target=" + out.targetName + " sorted_index=" + std::to_string(out.sortedIndex) +
                " imm32=" + std::to_string(out.imm32) + " consistent=1 method=freshycalls_sort");
        return out;
    }

    // 2. 目标 imm32 可读但排序下标失配（如 SSN 空洞、EAT/重复地址扰动）：排序假设不可信，回退 TartarusGate 读 imm32
    if (info.imm32Ok) {
        TartarusResult tr = TartarusGateResolve(pv, out.targetRva, tbl, cfg.maxSsn);
        if (!tr.ok || tr.ssn > cfg.maxSsn || !CheckNeighborBracket(pv, tbl, out.targetRva, tr.ssn))
            throw CardError(3, "E_VERIFY", "tartarusgate_imm32 fallback failed or neighbor monotonicity mismatch");
        out.ssn = tr.ssn; out.method = "tartarusgate_imm32"; out.tartarusUsed = true;
        EmitLog(2, "WARN", "selfcheck.fallback", 0,
                "sort index disagreed with imm32; fallback used: target=" + out.targetName +
                " sorted_index=" + (out.sortedIndexValid ? std::to_string(out.sortedIndex) : "n/a") +
                " imm32=" + std::to_string(out.imm32) + " chosen_ssn=" + std::to_string(out.ssn),
                "E_VERIFY: sorted index inconsistent, used stub imm32");
        return out;
    }

    // 3. 目标入口被 hook 或入口特征缺失（imm32 不可直接信任）：TartarusGate 邻居扫描推算 SSN
    TartarusResult tr = TartarusGateResolve(pv, out.targetRva, tbl, cfg.maxSsn);
    if (!tr.ok)
        throw CardError(3, "E_VERIFY", "tartarusgate fallback failed: no clean spaced neighbor within 500 steps");
    if (tr.viaNeighbor && out.sortedIndexValid && tr.ssn != out.sortedIndex) {
        EmitLog(2, "WARN", "selfcheck.fallback", 3,
                "tartarusgate neighbor SSN disagrees with sorted index", "E_VERIFY: cross-check mismatch");
        throw CardError(3, "E_VERIFY", "tartarusgate neighbor SSN conflicts with sorted index");
    }
    out.ssn = tr.ssn; out.tartarusUsed = true;
    out.method = tr.viaNeighbor ? "tartarusgate_neighbor" : "tartarusgate_imm32";
    if (tr.viaNeighbor)
        EmitLog(1, "INFO", "tartarus.neighbor", 0,
                "neighbor inferred SSN: target=" + out.targetName + " idx=" + std::to_string(tr.idx) +
                " dir=" + (tr.dir > 0 ? "+1" : "-1") + " neighbor_ssn=" + std::to_string(tr.neighborSsn) +
                " neighbor_rva=0x" + HexU64(tr.neighborRva) + " ssn=" + std::to_string(out.ssn));
    EmitLog(1, "INFO", "selfcheck.ok", 0,
            "target=" + out.targetName + " ssn=" + std::to_string(out.ssn) + " method=" + out.method);
    return out;
}
```

条件：见卡头前提；目标名须已由 `MergeConfig` 校验格式并通过非系统调用黑名单；排序下标仅在候选数合理且未越 `<MAX_SSN>` 时参与核对。
检测/噪声：按解析路径读取目标与相邻 `ntdll` 代码页字节（只读），发出 `selfcheck.ok`、`selfcheck.fallback`、`tartarus.neighbor` 自产日志；不执行桩指令，不产生内核系统调用事件。

### 11. System32 模块核验与 SSN 缓存读写

本段实现 `OpenNtdllSystem32`（`GetModuleHandleW(L"ntdll.dll")` 定位并核对完整路径位于 `System32`）以及两行为格式的 `<SSN_CACHE>` 文本缓存序列化、严格解析与文件读写。缓存首行绑定 `TimeDateStamp`、`SizeOfImage`、`CheckSum`、`NumberOfFunctions` 四元组指纹。

```cpp
// freshycalls_ssn.cpp 第 11/14 段：System32 模块核验与 SSN 缓存读写
// OpenNtdllSystem32：用 GetModuleHandleW(L"ntdll.dll") 取当前进程已加载模块，并核对路径恰为 <System32>\ntdll.dll。
void OpenNtdllSystem32(PeView& pv) {
    HMODULE mod = GetModuleHandleW(L"ntdll.dll");
    if (!mod) throw CardError(3, "E_VERIFY", "GetModuleHandleW for ntdll.dll returned NULL");
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    DWORD n = GetModuleFileNameW(mod, path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH || GetSystemDirectoryW(sys, MAX_PATH) == 0)
        throw CardError(2, "E_INTERNAL", "module path query failed");
    std::wstring expected = std::wstring(sys) + L"\\ntdll.dll";
    if (_wcsicmp(path, expected.c_str()) != 0)
        throw CardError(3, "E_VERIFY", "loaded ntdll path differs from System32 ntdll.dll");
    ParsePeView(mod, pv);
    EmitLog(1, "INFO", "module.loaded", 0,
            "ntdll System32 module verified: size_of_image=0x" + HexU64(pv.sizeOfImage) +
            " num_funcs=" + std::to_string(pv.numFuncs));
}

// ParseHexU32：严格解析不带 0x 前缀的十六进制 uint32 文本（1..8 位十六进制字符），供缓存行解析。
bool ParseHexU32(const std::string& s, uint32_t& out) {
    if (s.empty() || s.size() > 8) return false;
    uint32_t v = 0;
    for (char c : s) {
        int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
        if (d < 0) return false;
        v = (v << 4) | static_cast<uint32_t>(d);
    }
    out = v; return true;
}

// StripCr：去掉 Windows CRLF 文本行尾的 '\r'。
void StripCr(std::string& line) { if (!line.empty() && line.back() == '\r') line.pop_back(); }

// SerializeCache：把本次自检通过的解析结果编码为两行文本：首行 CSKF_SSN_CACHE_V1 与 4 个 PE 指纹字段，次行 目标名 SSN RVA(hex)。
std::string SerializeCache(const PeView& pv, const ResolveOutcome& out) {
    std::string h = "CSKF_SSN_CACHE_V1 " + std::to_string(pv.timeDateStamp) + " " +
                    std::to_string(pv.sizeOfImage) + " " + std::to_string(pv.checkSum) + " " +
                    std::to_string(pv.numFuncs) + "\n";
    return h + out.targetName + " " + std::to_string(out.ssn) + " " + HexU64(out.targetRva) + "\n";
}

// ParseCacheText：解析并校验缓存文本；仅当四元组指纹与当前 ntdll 完全一致、字段严格为数字/十六进制且名字相符时返回 true。
// 任何格式错误、多余字段、BOM、指纹不符或目标名不符均返回 false（由调用方按 cache.miss 处理），不抛异常。
bool ParseCacheText(const std::string& text, const PeView& pv, const std::string& canonical,
                    uint32_t& ssnOut, uint32_t& rvaOut) {
    if (text.empty() || (text.size() >= 3 && static_cast<uint8_t>(text[0]) == 0xEF &&
        static_cast<uint8_t>(text[1]) == 0xBB && static_cast<uint8_t>(text[2]) == 0xBF)) return false;
    std::istringstream iss(text);
    std::string l1, l2, l3;
    if (!std::getline(iss, l1) || !std::getline(iss, l2)) return false;
    if (std::getline(iss, l3)) { StripCr(l3); if (!l3.empty()) return false; }  // 第三行只允许空白空行
    StripCr(l1); StripCr(l2);
    std::string tag, t1, t2, t3, t4, tail;
    std::istringstream h1(l1);
    if (!(h1 >> tag >> t1 >> t2 >> t3 >> t4) || tag != "CSKF_SSN_CACHE_V1") return false;
    h1 >> tail; if (!tail.empty()) return false;
    uint32_t ts = 0, sz = 0, cs = 0, nf = 0;
    if (!ParseU32Dec(t1, ts) || !ParseU32Dec(t2, sz) || !ParseU32Dec(t3, cs) || !ParseU32Dec(t4, nf)) return false;
    if (ts != pv.timeDateStamp || sz != pv.sizeOfImage || cs != pv.checkSum || nf != pv.numFuncs) return false;
    std::string name, ssnS, rvaS;
    std::istringstream h2(l2);
    if (!(h2 >> name >> ssnS >> rvaS) || name != canonical) return false;
    h2 >> tail; if (!tail.empty()) return false;
    return ParseU32Dec(ssnS, ssnOut) && ParseHexU32(rvaS, rvaOut);
}

// SaveCacheFile：把缓存文本以 UTF-8 无 BOM 写入 path（覆盖写）；权限拒绝抛 E_PERM(4)，其余写入失败抛 E_INTERNAL(2)。
void SaveCacheFile(const std::string& path, const std::string& text) {
    std::wstring wp = ToWide(path);
    if (wp.empty()) throw CardError(1, "E_ARG", "cache path cannot convert to wide string");
    HANDLE h = CreateFileW(wp.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "cache file open for write failed: " + std::to_string(e));
    }
    DWORD written = 0;
    BOOL ok = WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
    CloseHandle(h);
    if (!ok || written != text.size()) throw CardError(2, "E_INTERNAL", "cache file write incomplete");
}
```

条件：见卡头前提；本卡解析不调用 `LoadLibraryW`，只取当前进程已加载模块；缓存写入仅由 `--save-cache` 在非 `--selftest` 模式显式触发。
检测/噪声：`OpenNtdllSystem32` 只读模块路径，不触发 Sysmon 7（`ntdll` 早已加载）；`SaveCacheFile` 使用 `CREATE_ALWAYS` 会在执行 `--save-cache` 时产生文件覆盖写（Sysmon 11 `FileCreate` 与文件修改时间变化），默认模式与 `--selftest` 不执行此动作。

### 12. 内存合成 PE 模型（用于确定性离线自检）

本段定义 `SynthNtdll`：在 `std::vector<std::uint8_t>` 中构造带合法 DOS/NT/节头与导出目录的合成映像，含 18 个按 `0x20` 等距、SSN 从 0 递增的服务桩、对应的 `Nt*`/`Zw*` 同址别名对、两个非系统调用黑名单导出、`NtdllHelper` 前缀导出与转发导出。该内存缓冲区可直接交给第 7–10 段同一套解析器运行。

```cpp
// freshycalls_ssn.cpp 第 12/14 段：内存合成 PE 模型（用于确定性离线自检）
// SynthNtdll：仅在当前进程堆内存构造的假 PE 映像；所有字节是数据而非可执行代码，程序从不跳转或执行其中任何地址。
struct SynthNtdll {
    static constexpr int kSvc = 18;       // 服务桩数量，SSN 依次为 0..17，对应 RVA 从 0x1200 起每 0x20 一个槽
    static constexpr int kFuncs = 20;     // ord 0=非系统调用辅助桩，ord 1..18=服务桩，ord 19=转发导出
    static constexpr int kNames = 40;     // 36 个 Nt/Zw 别名 + NtGetTickCount + NtCurrentTeb + NtForwardMe + NtdllHelper
    std::vector<uint8_t> img;
    uint32_t strNext = 0x4400;            // 导名字符串写入游标（位于 .edata 0x4000..0x6000 内）

    uint32_t StubRva(int i) const { return 0x1200 + static_cast<uint32_t>(i) * kStubStep; }

    void WriteStub(uint32_t rva, uint32_t ssn) {
        uint8_t* p = img.data() + rva;
        // 写入标准 Win10 TH2+ 形态：mov r10,rcx; mov eax,ssn; test byte ptr [7FFE0308h],1; jne +3; syscall; ret; int 2Eh; ret
        const uint8_t tpl[20] = {0x4C, 0x8B, 0xD1, 0xB8, 0, 0, 0, 0,
                                 0xF6, 0x04, 0x25, 0x08, 0x03, 0xFE, 0x7F, 0x01, 0x75, 0x03, 0x0F, 0x05};
        std::memcpy(p, tpl, sizeof(tpl));
        p[4] = static_cast<uint8_t>(ssn & 0xFF); p[5] = static_cast<uint8_t>((ssn >> 8) & 0xFF);
        p[6] = 0; p[7] = 0; p[20] = 0xC3;
    }

    // 构造函数：填 PE 头、节表、导出目录三张表与名称字符串；不调用任何真实 PE API 写内存。
    SynthNtdll() : img(0x10000, 0) {
        // .text（0x1000..0x4000）先填 0xCC，保证非桩字节不会巧合匹配 4C 8B D1 B8
        std::memset(img.data() + 0x1000, 0xCC, 0x3000);
        auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(img.data());
        dos->e_magic = IMAGE_DOS_SIGNATURE; dos->e_lfanew = 0x80;
        auto* nt = reinterpret_cast<IMAGE_NT_HEADERS64*>(img.data() + 0x80);
        nt->Signature = IMAGE_NT_SIGNATURE; nt->FileHeader.Machine = IMAGE_FILE_MACHINE_AMD64;
        nt->FileHeader.NumberOfSections = 2; nt->FileHeader.SizeOfOptionalHeader = sizeof(IMAGE_OPTIONAL_HEADER64);
        nt->FileHeader.TimeDateStamp = 0x11223344;  // 非平凡指纹，用于测试缓存绑定
        nt->OptionalHeader.Magic = IMAGE_NT_OPTIONAL_HDR64_MAGIC; nt->OptionalHeader.SizeOfImage = 0x10000;
        nt->OptionalHeader.CheckSum = 0x55667788;
        nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress = 0x4000;
        nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size = 0x2000;
        auto* secs = reinterpret_cast<IMAGE_SECTION_HEADER*>(reinterpret_cast<uint8_t*>(&nt->OptionalHeader) + sizeof(IMAGE_OPTIONAL_HEADER64));
        std::memcpy(&secs[0].Name[0], ".text\0\0\0", 8);
        secs[0].VirtualAddress = 0x1000; secs[0].VirtualSize = 0x3000; secs[0].SizeOfRawData = 0x3000;
        secs[0].Characteristics = IMAGE_SCN_MEM_EXECUTE | IMAGE_SCN_MEM_READ | IMAGE_SCN_CNT_CODE;
        std::memcpy(&secs[1].Name[0], ".edata\0\0", 8);
        secs[1].VirtualAddress = 0x4000; secs[1].VirtualSize = 0x2000; secs[1].SizeOfRawData = 0x2000;
        secs[1].Characteristics = IMAGE_SCN_MEM_READ | IMAGE_SCN_CNT_INITIALIZED_DATA;

        auto* exp = reinterpret_cast<IMAGE_EXPORT_DIRECTORY*>(img.data() + 0x4000);
        exp->Name = 0x4F00; exp->Base = 1; exp->NumberOfFunctions = kFuncs; exp->NumberOfNames = kNames;
        exp->AddressOfFunctions = 0x4100; exp->AddressOfNames = 0x4200; exp->AddressOfNameOrdinals = 0x4300;
        std::memcpy(img.data() + 0x4F00, "ntdll.dll\0", 10);
        auto* aof = reinterpret_cast<uint32_t*>(img.data() + 0x4100);
        // 非系统调用辅助桩放在 0x1050（在 .text 内但入口不是 4C 8B D1 B8），ord 0 供多个非服务导出共用
        aof[0] = 0x1050;
        img[0x1050] = 0x48; img[0x1051] = 0x31; img[0x1052] = 0xC0; img[0x1053] = 0xC3;
        aof[19] = 0x4E00;  // ord 19：RVA 落在导出目录区间 [0x4000,0x6000) 内，构成转发导出
        std::memcpy(img.data() + 0x4E00, "WIN32U.NtForwardMe\0", 18);
        int k = 0;
        auto addName = [&](const char* nm, uint16_t ord) {
            std::memcpy(img.data() + strNext, nm, std::strlen(nm) + 1);
            reinterpret_cast<uint32_t*>(img.data() + 0x4200)[k] = strNext;
            reinterpret_cast<uint16_t*>(img.data() + 0x4300)[k] = ord;
            strNext += static_cast<uint32_t>(std::strlen(nm) + 1); ++k;
        };
        for (int i = 0; i < kSvc; ++i) {
            aof[i + 1] = StubRva(i); WriteStub(StubRva(i), static_cast<uint32_t>(i));
            addName(("NtTestSvc" + std::to_string(i)).c_str(), static_cast<uint16_t>(i + 1));
            addName(("ZwTestSvc" + std::to_string(i)).c_str(), static_cast<uint16_t>(i + 1));
        }
        addName("NtGetTickCount", 0); addName("NtCurrentTeb", 0);
        addName("NtForwardMe", 19); addName("NtdllHelper", 0);
    }

    // 三个变异辅助：直接改 imm32（模拟空洞/篡改）、在 +0 或 +3 写 E9（模拟 inline hook）、改导出函数 RVA（模拟 EAT hook）。
    void SetSvcImm(int i, uint32_t ssn) { uint8_t* p = img.data() + StubRva(i); p[4] = ssn & 0xFF; p[5] = (ssn >> 8) & 0xFF; }
    void HookSvc0(int i) { img[StubRva(i)] = 0xE9; }
    void HookSvc3(int i) { img[StubRva(i) + 3] = 0xE9; }
    void RedirectFuncRva(int i, uint32_t rva) { reinterpret_cast<uint32_t*>(img.data() + 0x4100)[i + 1] = rva; }
};
```

条件：见卡头前提；`img` 为 `std::vector` 连续可读写堆内存，字节内容仅作数据被解析器读取，不会被执行。
检测/噪声：只在当前进程分配与填充普通堆缓冲区，不调用 `VirtualAlloc`/`VirtualProtect`，不产生可执行私有内存或页保护翻转遥测。

### 13. 自检场景编排与只读实进程核对（RunSelftest）

本段实现 `ResolveInModel`、`ExpectVerifyError` 与 `RunSelftest`：在合成模型上确定性覆盖正常排序（含 `Zw` 别名合并、黑名单与转发过滤）、SSN 空洞、入口 `E9`（`+0` 与 `+3`）hook、TartarusGate 邻居耗尽、转发目标、EAT 越界与共享地址重复场景，再做内存缓存指纹核对，最后对本进程真实 `ntdll` 做一次只读解析。

```cpp
// freshycalls_ssn.cpp 第 13/14 段：自检场景编排与只读实进程核对（RunSelftest）
// ResolveInModel：对合成映像跑完整 ParsePeView -> BuildSortedTable -> ResolveTarget 管线；可选输出 tbl 供断言计数。
ResolveOutcome ResolveInModel(SynthNtdll& syn, const RuntimeConfig& baseCfg,
                              const std::string& target, SortedTable* tblOut) {
    PeView pv;
    ParsePeView(syn.img.data(), pv);
    SortedTable tbl = BuildSortedTable(pv);
    if (tblOut) *tblOut = tbl;
    RuntimeConfig c = baseCfg; c.targetCanonical = target;
    return ResolveTarget(pv, tbl, c);
}

// ExpectVerifyError：断言指定模型目标解析抛出 E_VERIFY(3) 的 CardError；若未抛出或抛出其他错误码返回 false。
bool ExpectVerifyError(SynthNtdll& syn, const RuntimeConfig& baseCfg, const std::string& target) {
    try {
        (void)ResolveInModel(syn, baseCfg, target, nullptr);
        return false;  // 没有按预期拒绝属自检失败
    } catch (const CardError& e) {
        return e.code == 3 && std::string(e.shortCode) == "E_VERIFY";
    }
}

// RunSelftest：执行合成模型场景、内存缓存指纹核对与本进程 ntdll 只读解析；任一断言失败抛 E_VERIFY(3)。
// 不写任何缓存或配置文件，不执行 syscall。cfg 提供用户通过配置/命令行指定的目标名与 maxSsn 供实进程核对。
void RunSelftest(const RuntimeConfig& cfg) {
    EmitLog(1, "INFO", "selftest.begin", 0, "offline selftest begin (no syscall, no cache write)");
    int okCases = 0, rejectCases = 0;

    // 场景 1：正常排序——18 个唯一服务桩，Zw 别名合并，非系统调用与转发各过滤 1/2 项，NtTestSvc3 下标与 imm32 均为 3
    SynthNtdll s1; SortedTable t1;
    ResolveOutcome r1 = ResolveInModel(s1, cfg, "NtTestSvc3", &t1);
    if (r1.ssn != 3 || r1.method != "freshycalls_sort" || r1.tartarusUsed || t1.rvas.size() != 18 ||
        t1.nonSyscallSkipped != 2 || t1.forwardersSkipped != 1 || t1.sharedRvaAnomalies != 0 ||
        r1.syscallOffset != 0x12u)
        throw CardError(3, "E_VERIFY", "selftest scenario 1 (normal sort) failed");
    ++okCases;

    // 场景 2：SSN 空洞——第 5 个服务起 imm32 全部 +1，排序下标比真实号小 1；自检必须检出并回退采用 imm32=8
    SynthNtdll s2;
    for (int i = 5; i < SynthNtdll::kSvc; ++i) s2.SetSvcImm(i, static_cast<uint32_t>(i + 1));
    ResolveOutcome r2 = ResolveInModel(s2, cfg, "NtTestSvc7", nullptr);
    if (r2.ssn != 8 || r2.method != "tartarusgate_imm32" || !r2.tartarusUsed)
        throw CardError(3, "E_VERIFY", "selftest scenario 2 (SSN hole fallback) failed");
    ++okCases;

    // 场景 3/4：inline hook 分别在 +0 与 +3 写 E9——排序 RVA 不变，TartarusGate 邻居推算 SSN 且与排序下标一致
    SynthNtdll s3; s3.HookSvc0(6);
    ResolveOutcome r3 = ResolveInModel(s3, cfg, "NtTestSvc6", nullptr);
    SynthNtdll s4; s4.HookSvc3(8);
    ResolveOutcome r4 = ResolveInModel(s4, cfg, "NtTestSvc8", nullptr);
    if (r3.ssn != 6 || r3.method != "tartarusgate_neighbor" || r4.ssn != 8 || r4.method != "tartarusgate_neighbor")
        throw CardError(3, "E_VERIFY", "selftest scenario 3/4 (hooked stub TartarusGate) failed");
    okCases += 2;

    // 场景 5：全部服务入口 hook 使邻居扫描 500 步耗尽——必须抛 E_VERIFY，绝不把默认 0 当成功 SSN 返回
    SynthNtdll s5; for (int i = 0; i < SynthNtdll::kSvc; ++i) s5.HookSvc0(i);
    if (!ExpectVerifyError(s5, cfg, "NtTestSvc6")) throw CardError(3, "E_VERIFY", "selftest scenario 5 failed");
    ++rejectCases;

    // 场景 6/7：目标为转发导出、目标被 EAT hook 指向 .text 外 RVA 0x7000——都应抛 E_VERIFY
    SynthNtdll s6;
    if (!ExpectVerifyError(s6, cfg, "NtForwardMe")) throw CardError(3, "E_VERIFY", "selftest scenario 6 failed");
    SynthNtdll s7; s7.RedirectFuncRva(4, 0x7000);
    if (!ExpectVerifyError(s7, cfg, "NtTestSvc4")) throw CardError(3, "E_VERIFY", "selftest scenario 7 failed");
    rejectCases += 2;

    // 场景 8：地址重复扰动——把服务 9 的导出 RVA 改指服务 8 的 RVA，唯一地址少一个使后续下标前移；
    // 自检必须在解析 NtTestSvc10 时检测出 sorted_index=9 != imm32=10 并回退取 imm32=10
    SynthNtdll s8; s8.RedirectFuncRva(9, s8.StubRva(8));
    SortedTable t8;
    ResolveOutcome r8 = ResolveInModel(s8, cfg, "NtTestSvc10", &t8);
    if (t8.sharedRvaAnomalies < 1 || r8.ssn != 10 || !r8.tartarusUsed)
        throw CardError(3, "E_VERIFY", "selftest scenario 8 (duplicate RVA) failed");
    ++okCases;

    // 缓存内存核对：相同指纹可解析回同一 SSN，改动 TimeDateStamp 指纹后必须判失配（全程不写磁盘）
    PeView spv; ParsePeView(s1.img.data(), spv);
    std::string ctext = SerializeCache(spv, r1);
    uint32_t cssn = 0, crva = 0;
    bool hitOk = ParseCacheText(ctext, spv, r1.targetName, cssn, crva) && cssn == r1.ssn && crva == r1.targetRva;
    spv.timeDateStamp ^= 1;
    bool missOk = !ParseCacheText(ctext, spv, r1.targetName, cssn, crva);
    if (!hitOk || !missOk) throw CardError(3, "E_VERIFY", "selftest cache fingerprint check failed");

    // 实进程只读核对：对当前进程真实 ntdll 运行同一解析管线，验证 cfg 指定的目标函数（默认 NtClose）
    PeView livePv; OpenNtdllSystem32(livePv);
    SortedTable liveTbl = BuildSortedTable(livePv);
    ResolveOutcome live = ResolveTarget(livePv, liveTbl, cfg);
    EmitLog(1, "INFO", "selftest.ok", 0,
            "selftest passed: live_target=" + live.targetName + " ssn=" + std::to_string(live.ssn) +
            " method=" + live.method + " model_ok=" + std::to_string(okCases) +
            " model_rejects=" + std::to_string(rejectCases));

    std::printf("selftest synthetic: ok_cases=%d expected_rejects=%d cache_fingerprint_checks=2\n", okCases, rejectCases);
    std::printf("selftest live: target=%s rva=0x%s ssn=%u method=%s candidates=%zu syscall_offset=%s\n",
                live.targetName.c_str(), HexU64(live.targetRva).c_str(), live.ssn, live.method.c_str(),
                liveTbl.rvas.size(),
                live.syscallOffset == 0xFFFFFFFFu ? "none" : ("0x" + HexU64(live.syscallOffset)).c_str());
    std::printf("no_syscall_executed=1 cache_file_written=0\nselftest ok\n");
}
```

条件：见卡头前提；`--selftest` 在原生 x64 Windows 10/11 运行，本进程已加载 System32 的 `ntdll.dll`；`cfg.maxSsn` 默认 4096 足以覆盖真实 SSN。
检测/噪声：`--selftest` 产生大量内存向量读写（纯用户态堆内存）与一次本进程 `ntdll` 只读解析；自产日志含 `selftest.begin`、`module.loaded`、各分支 `selfcheck.*` 与 `selftest.ok`；不写缓存文件、不执行 syscall、不产生跨进程或网络遥测。

### 14. 主流程编排（Run）与入口异常兜底（main）

本段实现 `Run`（命令行、JSON 层与四层合并 → 只读自检或正式只读解析 → 可选缓存交叉核对与显式保存）以及闭合匿名命名空间后的 `main`。`main` 分层捕获 `CardError`、`std::exception` 与未知异常，统一写一条 `fatal` JSONL 并返回 D02 退出码。

```cpp
// freshycalls_ssn.cpp 第 14/14 段：主流程编排（Run）与入口异常兜底（main）
// FormatOptHex：把可选 32 位值格式化为 0x 十六进制文本；invalidVal 哨兵时输出 none。
std::string FormatOptHex(uint32_t v, uint32_t invalidVal = 0xFFFFFFFFu) {
    return v == invalidVal ? "none" : ("0x" + HexU64(v));
}

// Run：主流程；返回 0 表示成功，其他错误均以 CardError 抛出交由 main 映射退出码。
int Run(int argc, char** argv) {
    CliOptions cli = ParseArgs(argc, argv);
    if (cli.help) { Usage(); return 0; }  // 帮助路径不读配置文件、不查模块
    JsonLayer json;
    LoadJsonLayer(cli.configPath, cli.explicitConfig, json);
    RuntimeConfig cfg = MergeConfig(cli, json);  // 内部会更新 g_logThreshold 并输出 config.loaded

    if (cfg.selftest) {
        RunSelftest(cfg);
        return 0;  // --selftest 强制不写缓存文件，即使同时给了 --save-cache
    }

    // 正式只读解析：定位 System32 ntdll、构建排序表并记录过滤统计与异常计数
    PeView pv; OpenNtdllSystem32(pv);
    SortedTable tbl = BuildSortedTable(pv);
    EmitLog(1, "INFO", "export.parsed", 0,
            "sorted unique stubs=" + std::to_string(tbl.rvas.size()) +
            " forwarders_skipped=" + std::to_string(tbl.forwardersSkipped) +
            " non_syscall_skipped=" + std::to_string(tbl.nonSyscallSkipped) +
            " shared_rva_anomalies=" + std::to_string(tbl.sharedRvaAnomalies));
    if (tbl.sharedRvaAnomalies || tbl.canonicalConflicts || tbl.outOfExecSkipped)
        EmitLog(2, "WARN", "export.anomaly", 0,
                "export anomalies observed: shared_rva=" + std::to_string(tbl.sharedRvaAnomalies) +
                " conflicts=" + std::to_string(tbl.canonicalConflicts) +
                " out_of_exec=" + std::to_string(tbl.outOfExecSkipped));

    ResolveOutcome out = ResolveTarget(pv, tbl, cfg);

    // 可选缓存核对：缓存读取/解析失败一律按 cache.miss WARN 处理，绝不阻断已被实时自检确认的结果
    if (cfg.useCache) {
        bool matched = false;
        std::string text;
        try { matched = ReadSmallFile(ToWide(cfg.cachePath), kMaxCacheBytes, text, false); }
        catch (const CardError&) { matched = false; }  // 权限或 I/O 失败同样只作缓存未命中
        uint32_t cSsn = 0, cRva = 0;
        if (matched && ParseCacheText(text, pv, out.targetName, cSsn, cRva) &&
            cSsn == out.ssn && cRva == out.targetRva)
            EmitLog(1, "INFO", "cache.hit", 0, "ssn cache matched live verified result");
        else
            EmitLog(2, "WARN", "cache.miss", 0, "ssn cache absent, stale or mismatched; live result kept");
    }

    EmitLog(1, "INFO", "result.ok", 0,
            "resolved: target=" + out.targetName + " ssn=" + std::to_string(out.ssn) +
            " method=" + out.method + " tartarus_fallback=" + (out.tartarusUsed ? "1" : "0"));

    // stdout 只输出 RVA/SSN 等偏移与序号，不打印绝对 VA 地址
    std::string sortedStr = out.sortedIndexValid ? std::to_string(out.sortedIndex) : "n/a";
    std::string immStr = out.imm32Ok ? std::to_string(out.imm32) : "unreadable";
    std::string syscallOff = out.syscallOffset == 0xFFFFFFFFu ? "none" : ("0x" + HexU64(out.syscallOffset));
    std::printf("target=%s rva=0x%s ssn=%u sorted_index=%s imm32=%s method=%s tartarus_fallback=%d syscall_offset=%s\n",
                out.targetName.c_str(), HexU64(out.targetRva).c_str(), out.ssn, sortedStr.c_str(),
                immStr.c_str(), out.method.c_str(), out.tartarusUsed ? 1 : 0, syscallOff.c_str());

    // 只有显式 --save-cache 才落盘；此时缓存已先通过 ResolveTarget 的一致性自检
    if (cfg.saveCache) {
        SaveCacheFile(cfg.cachePath, SerializeCache(pv, out));
        EmitLog(1, "INFO", "cache.written", 0, "verified ssn cache written");
    }
    return 0;
}
}  // namespace

// main：程序入口；只负责调用 Run 并把受控/未预期异常映射为 D02 退出码与 fatal JSONL 日志。
// 错误 detail 仅含短码说明与短码类文本，不输出内存绝对地址、配置原文或凭据。
int main(int argc, char** argv) {
    try { return Run(argc, argv); }
    catch (const CardError& e) {
        EmitLog(3, "ERROR", "fatal", e.code, "aborted",
                std::string(e.shortCode) + ": " + e.detail);
        return e.code;
    } catch (const std::exception&) {
        EmitLog(3, "ERROR", "fatal", 2, "aborted: unexpected std exception", "E_INTERNAL: exception");
        return 2;
    } catch (...) {
        EmitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception", "E_INTERNAL: unknown");
        return 2;
    }
}
```

条件：见卡头前提；非自检模式只读 `ntdll` 映像，只有显式传入 `--save-cache` 才写 `<SSN_CACHE>` 文件；`--help` 与 `--selftest` 均不进入缓存写分支。
检测/噪声：正常模式自产日志 `config.loaded`、`module.loaded`、`export.parsed`（可选 `export.anomaly`/`selfcheck.fallback`/`cache.*`）与 `result.ok` 或 `fatal`；`--save-cache` 触发文件写入事件，其余路径无文件写入与网络活动。

## 预期行为与失败分支

本卡程序的行为单位是「解析并核对一个 SSN」，**不发起任何系统调用**。正常模式与 `--selftest` 对本进程 `ntdll` 的行为完全一致：只读 `GetModuleHandleW(L"ntdll.dll")` 返回的已加载映像，按 RVA 解析导出目录，过滤与排序后求下标并用目标桩 `B8 imm32` 自检，失配或被 hook 时按规则回退 TartarusGate。正常模式默认不写任何文件；只有显式加 `--save-cache`（非 `--selftest`）才写 `<SSN_CACHE>`。

预期 `stdout` 摘要形态（写卡时未运行，以下为静态格式说明，`<...>` 表示随构建与机器变化的运行时数值，非实测记录）：

- 正常模式一行：`target=<Nt名称> rva=0x<十六进制RVA> ssn=<十进制SSN> sorted_index=<下标或n/a> imm32=<立即数或unreadable> method=freshycalls_sort|tartarusgate_imm32|tartarusgate_neighbor tartarus_fallback=0|1 syscall_offset=0x12|0x8|none`。
- `--selftest` 固定输出行结构：`stdout` 依次打印 `selftest synthetic: ok_cases=5 expected_rejects=3 cache_fingerprint_checks=2`（计数来自代码中 5 个成功模型场景与 3 个预期拒绝场景）、一行 `selftest live: target=<目标名> ...` 实时只读解析摘要、`no_syscall_executed=1 cache_file_written=0` 和末行 `selftest ok`。`--selftest` 成功的前提是内存合成模型断言全部成立**且**本进程 System32 `ntdll` 的 `cfg.targetCanonical`（默认 `NtClose`）解析自检通过；若宿主 EDR 同时大规模 hook 相邻全部桩导致 TartarusGate 邻居也找不到干净桩，则自检在 live 步骤抛 `E_VERIFY`（退出 3），不会把失败伪装成通过。

| 场景 | 程序行为与最终结果 | 退出码 | 短码 / 关键日志 |
| --- | --- | --- | --- |
| `--help` | 只打印用法到 `stdout`，不读配置、不查 `ntdll` | 0 | `E_OK`（无 `fatal`） |
| `--selftest`（正常宿主与配置） | 跑合成 PE 模型 5 个成功场景、3 个预期拒绝场景与内存缓存指纹核对（不写盘），再只读解析本进程 `ntdll` 目标名；输出 `selftest ok` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常未 hook 目标（排序连续） | `sorted_index == imm32` 且不超过 `max_ssn`，采用 `method=freshycalls_sort` | 0 | `E_OK`（`selfcheck.ok`、`result.ok`） |
| 目标 inline hook（`+0` 或 `+3` 处 `E9`），邻居干净且 `0x20` 等距 | 导出 RVA 未变所以保留排序位置；入口 `imm32` 不可直接信任，TartarusGate 找高/低地址干净邻居按 `邻居 SSN - dir*idx` 推算，与排序下标一致后返回 `method=tartarusgate_neighbor` | 0 | `E_OK`（`tartarus.neighbor`、`selfcheck.ok`） |
| 目标未 hook 但 SSN 存在空洞/非连续，或排序因地址重复/EAT 部分扰动而下标偏离 | `imm32 != sorted_index`：不信任下标，回退 TartarusGate 直读目标 `imm32`，并通过前后最近干净邻居严格单调递增核对后返回 `method=tartarusgate_imm32` | 0 | `E_OK`（WARN `selfcheck.fallback`、`result.ok`） |
| 目标为转发导出（函数 RVA 在导出目录区间内） | 收集阶段跳过并记入 `forwarderNames`；请求该名为目标时明确拒绝，绝不把转发字符串当代码读 | 3 | `E_VERIFY`（`fatal`） |
| 目标 RVA 不在可执行节内（如 EAT hook 指向数据区或模块外跳板） | 收集阶段记入 `outOfExecNames` 并不放入干净桩候选；请求该目标时抛错 | 3 | `E_VERIFY`（`fatal`） |
| `Nt*` 与 `Zw*` 同址别名 | 按 canonical `Nt` 名归并，只计一次服务槽位；不计入 `sharedRvaAnomalies` | 不影响 | 计数体现在 `export.parsed` 统计中 |
| 地址重复：两个不同 canonical 名指向同一 RVA（非 `Nt`/`Zw` 对） | 按 RVA 去重后排序，避免重复地址直接推高后续下标，但 `sharedRvaAnomalies` 计数增加并触发 WARN `export.anomaly`；若目标排序下标因此被挤偏则回退 `imm32` 自检；若推无可推则退出 3 | 0 或 3 | `E_OK` 或 `E_VERIFY`（`export.anomaly`、可选 `selfcheck.fallback`/`fatal`） |
| 同名 canonical 出现在不同 RVA（导出表严重异常） | `conflictNames` 记录，解析该目标直接拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 目标与附近邻居全被 hook、间距不再 `0x20`、超过 500 步仍无干净邻居 | TartarusGate 返回 `ok=false`，抛错退出；绝不把默认 `0` 当 SSN 返回 | 3 | `E_VERIFY`（`fatal`） |
| 目标被 hook 时 TartarusGate 推算值与排序下标冲突，或邻居单调性核对失败 | 两个基线互相矛盾时拒绝给出结果，记 WARN `selfcheck.fallback` 后抛 `E_VERIFY` | 3 | `E_VERIFY`（`fatal`） |
| 推算或目标 `imm32` 超过 `<MAX_SSN>`（1–65535 外，本卡限 64–65535 配置范围） | 超过护栏上限视为异常：直接路径不采纳，`max_ssn` 配置越界在合并阶段即拒绝 | 1 或 3 | 配置越界 `E_ARG`(1)；运行值超上限 `E_VERIFY`(3) |
| `--use-cache` 但缓存不存在、指纹过期、格式损坏或与实时自检结果不同 | 仅记 WARN `cache.miss` 并继续使用实时自检通过的 SSN，不中断任务 | 0（若实时解析成功） | `E_OK`（`cache.miss`） |
| `--use-cache` 且缓存指纹、目标名、SSN 与 RVA 全部与实时结果一致 | 记 `cache.hit`，返回值与实时自检值相同 | 0 | `E_OK`（`cache.hit`） |
| `--save-cache` 写入成功 / 权限被拒 | 成功写两行文本并记 `cache.written` 退出 0；写被拒退出 4；读取缓存被拒只记 `cache.miss` 不退出 4 | 0 或 4 | `E_OK` / `E_PERM`（`cache.written` 或 `fatal`） |
| 未知参数、缺值、`<NT_FUNCTION_NAME>` 格式非法/黑名单名、`--max-ssn` 命令行非数字或越界、`log_level` 非枚举、`ssn_cache` 空/超长/含 NUL、显式配置不存在 | 合并或参数校验失败，不解析模块 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB、嵌套超 64 层、尾随内容 | 文件层语法校验失败 | 3 | `E_JSON`（`fatal`） |
| JSON 字段类型不符、`CSKF_MAX_SSN` 环境变量非十进制、`ntdll` 不在 System32、PE/序号越界非法、导出名不可读 | 类型或内存 PE 结构校验失败 | 3 | `E_VERIFY`（`fatal`） |
| 配置文件读取被拒 | 不进入解析，写 `fatal` | 4 | `E_PERM`（`fatal`） |
| 未预期标准异常/未知异常 | 兜底记 `fatal`，不泄漏异常内部指针 | 2 | `E_INTERNAL`（`fatal`） |

编译期限制：非 MSVC x64（未定义 `_M_X64`，如 32 位 x86 或 ARM64 交叉编译）在预处理阶段被 `#error` 直接拒绝，不生成可执行文件。

## 对应检测观测

以下观测整理自库内 [检测映射：直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 1–5 节（**库内检测映射已入库并在此回填链接**）、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md) 第 4.2、4.6、5、7 节与 [FreshyCalls 桩与解析注释](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/FreshyCalls-桩与解析注释.md)。本卡证据状态为 `文档核对`，**未在实机开启 ETW-TI、未配置 Sysmon、未采集 InstrumentationCallback 或 EDR 告警**；事件 ID、字段名与栈字段随 Windows 构建、Sysmon/ETW 配置和 EDR 产品而异。本卡专属 Sigma/YARA 规则名、具体命中阈值与误报白名单在库内尚未入库，均标注 **写卡时回填**。

- **解析阶段（本卡程序自身）仅只读 ntdll 导出与代码页**：程序遍历 `AddressOfNames`/`AddressOfNameOrdinals`/`AddressOfFunctions`，读取候选函数 RVA 与目标/邻居桩前 20 字节，全程不经过 `GetProcAddress`（`LdrGetProcedureAddress`）也不执行桩入口。后果有两面：① 只在 `ntdll` 导出桩入口下 inline hook 的用户态监控看不到这次解析（因为桩从未被调用）；② 能看到它的观测面是带用户态内存访问/扫描遥测的 EDR（同一非系统线程在短时间内顺序读数百至上千个导出字符串指针并伴随相邻桩 `4C 8B D1 B8` 字节比较）。本卡同进程读取**不产生** Sysmon 10（`ProcessAccess`）；若有外部转储工具读取本进程内存才会出现 Sysmon 10（关注 `SourceImage`、`TargetImage`、`GrantedAccess` 如 `0x1010`/`0x1400` 含读/查询权限、`CallTrace` 字段视版本可用性）。
- **进程、模块与文件周边事件（Sysmon / Windows 安全日志）**：启动 `freshycalls_ssn.exe` 产生 Sysmon 1 `ProcessCreate`（`Image`、`CommandLine`、`ParentImage`、`ParentCommandLine`、`Hashes`、`IntegrityLevel`）与安全日志 4688（需开启审核进程创建并启用命令行记录，否则 `CommandLine` 为空）；`ntdll.dll` 在进程启动时已由系统加载，本卡不 `LoadLibrary` 新模块，故正常不产生新的 Sysmon 7 `ImageLoad`。读取 `cskf.json`/缓存受文件审计配置影响；仅当加 `--save-cache` 写 `<SSN_CACHE>` 时会产生文件创建/覆盖写（Sysmon 11 `FileCreate`：`Image`、`TargetFilename`、`CreationUtcTime`）。日志字段与采集配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析 README](../../../../检测响应/Windows日志分析/README.md)。Sigma 周边关联方向（临时目录未签名程序、脚本宿主/Office 子进程执行解析器）可参考 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)；专属 Sigma 规则名与误报阈值 **写卡时回填**。
- **解析结果被下游「直接 syscall」消费后的调用现场（本卡不执行，供靶场对照理解）**：当学习者后续在同主题实验里把解析出的 SSN 交给载荷自带桩（如 FreshyCalls `manual_syscall_stub`、SysWhispers 类 `embedded` 桩）执行时，**`syscall` 指令的 RIP 不在 `ntdll`**，而落在载荷 `.text` 或私有可执行内存；InstrumentationCallback 在每次内核返回用户态时拿到的返回 RIP 同样落在 ntdll 之外（FreshyCalls 设计 masked stub 正是为了针对这一点）。此时 `syscall` 执行瞬间调用栈/栈帧常表现为「缺 ntdll 帧」，但要注意库内 `机制与源码拆解.md` 第 5 节的纠正：**正常 `call ntdll!NtXxx` 在栈回溯里通常也没有 ntdll 栈帧**（ntdll 桩只有几条指令、不建标准栈帧），因此「缺 ntdll 帧」只能作辅助弱信号；更可靠的组合判据是：① 事件发生时的内核记录 RIP / `syscall` 指令地址所属模块不在 `ntdll`（且进程非 WOW64——WOW64 正常返回 RIP 本来就在 `wow64cpu.dll`）；② FreshyCalls manual stub 在 `syscall` 前执行 `add rsp, 8`，使 `syscall` 时 `[rsp]` 不是代码返回地址而是调用者阴影区槽位，真实返回地址退到 `[rsp-8]`；③ `[rsp]` 指向处的前序字节不是 `call ntdll` 导出指令。判据与盲区详见库内 [检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 3、5 节。
- **解析结果被下游「间接 syscall」消费后的调用现场（masked/jumper 类）**：若走 FreshyCalls `masked_syscall_stub`（`jmp r14` 到目标桩 `+0x12` 或 `+0x8` 的 `syscall`），`syscall` 的 RIP 与内核返回 RIP 都在 `ntdll` 内，能通过「返回 RIP 必须在 ntdll」和 InstrumentationCallback 检查，也绕过桩入口 inline hook；破绽转移到：① **`[rsp]` 栈顶返回地址**指向载荷 `.text` 通用 masked 桩内 `call r11` 的下一条指令，而不是调用方模块里 `call ntdll!NtXxx` 的下一条；② 同一进程对多个不同系统调用（`NtOpenProcess`、`NtAllocateVirtualMemory` 等）的内核事件采集时，栈顶返回地址或栈回溯中**反复收敛到同一个通用桩地址**；③ 若调用点进一步借用别的桩 gate（RecycledGate 类），还会出现 `RIP 所在桩 mov eax, imm` 与当前 `eax`（实际 SSN）不一致。反之，若 EDR 把 hook 覆盖到 `+0x12`/`+0x8` 的 `syscall` 字节或 hook 了 `NtContinue` 等底层路径，观测点也随之变化。规则名与阈值 **写卡时回填**。
- **内核态遥测与「用户态钩子缺口」对齐**：直接/间接 syscall 绕过的只是用户态 `ntdll` 层钩子；进入内核后 `PreviousMode` 仍是 `UserMode`，内核回调与 ETW-TI 照常触发：① ETW `Microsoft-Windows-Threat-Intelligence`（ETW-TI）在敏感服务分派处产生内存分配/保护/映射、进程/线程打开、APC、远程读写等事件，可带用户 RIP 与调用栈（具体事件 ID 与字段随 build 变化，消费端通常需 Anti-Malware PPL/ELAM 权限；未部署消费端时**无 ETW-TI 不等于无行为**，应记录为遥测覆盖缺口）；② 内核回调（`PsSetCreateProcessNotifyRoutineEx`、线程/映像回调、`ObRegisterCallbacks`、文件微过滤）产生 Sysmon 8 `CreateRemoteThread`（`SourceImage`、`TargetImage`、`StartAddress`、`StartModule`、`StartFunction`）与 Sysmon 10 `ProcessAccess`（`SourceImage`、`TargetImage`、`GrantedAccess`、`CallTrace`）等事件——这些事件不受 `syscall` 是否在 ntdll 影响。防守核心做法是把「用户态 ntdll 钩子应记未记的调用」与「ETW-TI/内核回调/EDR 内核驱动实际看到的敏感操作」按 `ProcessGuid`、进程与时间窗求差。ETW-TI 具体事件 ID 与字段映射本卡不编造，按目标环境 manifest **写卡时回填**。
- **静态/内存 YARA 特征与误报边界**：本卡所附源码本身只含解析逻辑与放在 `.rdata` 中的 20 字节合成桩模板数据，不生成可执行的独立 `syscall` 桩；若同一实验把 SSN 用于手写直接桩或嵌入 FreshyCalls 上游桩，YARA 可在**非 `ntdll.dll`、`wow64cpu.dll`** 的模块 `.text` 或私有可执行内存中匹配 `4C 8B D1 B8 ?? ?? 00 00` 紧接短距离内 `0F 05 C3`、`B8 ?? ?? 00 00 0F 05 C3`，以及按地址排序扫描循环（如 `0x20` 步长、`500`/`600` 上限常量组合）。库内 [检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md) 第 4 节明确提醒：调试器、模拟器、加密狗 SDK 与安全产品自身也会嵌入 `syscall` 桩，YARA 命中必须结合模块路径、数字签名（Sysmon 7 `Signed`/`SignatureStatus`）与进程来源判断，不能直接定性恶意。规则目录与测试方法见 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)；本卡专用 YARA/Sigma 规则名与阈值 **写卡时回填**。
- **ATT&CK 技术与库内映射回填**：本卡对应 **`T1106` Native API**（Application Layer 下的 Native API 执行，<https://attack.mitre.org/techniques/T1106/>）——解析 SSN 并走向直接/间接系统调用是 Native API 调用的实现机制。库内映射与测试参考：本卡直接回填链接 [直接与间接系统调用/检测映射.md](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)（其观测层次、调用栈判据与本卡一一对应，该专题未单独绑定单一 ATT&CK ID 字段），并链接库内 [T1620-T1106 反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md) 与归档的 [Atomic Red Team T1106.yaml](../../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1106/T1106.yaml)（其中 `syscall.exe -debug` 测试与 `CreateProcess` 测试均标注未在本机执行；对应文件哈希/提交见注释页）。相邻方法可对照同库卡 [Halo's Gate / Hell's Gate SSN 解析](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SSN解析.md)（R-C2X-34）与 [SysWhispers3 直接/间接系统调用](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SysWhispers3直接与间接.md)（R-C2X-33）。该卡专属检测规则条目名称若需单列 **写卡时回填**，不虚构规则文件名。

## 清理与回滚

- **内存与系统状态**：程序默认只读当前进程 `ntdll` 映像与可选配置，不改写 `ntdll` 字节、不改页保护、不分配可执行内存、不执行 syscall、不访问其他进程、不写注册表/服务/计划任务，也不产生网络连接；进程退出后没有任何驻留内存改动需要回滚。严禁在教学中手工改写磁盘或内存中的 `System32\ntdll.dll`；若另做 EDR hook 模拟实验，应在隔离快照虚拟机内进行。
- **缓存与编译产物清理**：若在靶场执行过 `--save-cache`，删除写出的缓存文件（默认 `./ssn_cache.txt` 或 `<SSN_CACHE>` 指定的临时路径；PowerShell `Remove-Item .\ssn_cache.txt -ErrorAction SilentlyContinue`，cmd `del /q ssn_cache.txt`）并确认文件已不存在。删除编译产物 `freshycalls_ssn.exe`、`freshycalls_ssn.obj`（或自定义输出目录中的同名文件）以及校验时重定向的 `verify.jsonl`、临时 `cskf.json`（测试用配置不含真实令牌，用完即删）。仓库工作区最终只保留本卡 Markdown（及任务允许提交的源码，本卡按只交单文件要求不额外提交 `.cpp`）。
- **环境变量回滚**：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_NT_FUNCTION_NAME`、`CSKF_MAX_SSN`、`CSKF_SSN_CACHE`。PowerShell 用 `Remove-Item Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL,Env:CSKF_NT_FUNCTION_NAME,Env:CSKF_MAX_SSN,Env:CSKF_SSN_CACHE -ErrorAction SilentlyContinue`（只删这五个测试键，不要盲目清空整个用户环境）；Git Bash 用 `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_NT_FUNCTION_NAME CSKF_MAX_SSN CSKF_SSN_CACHE`。复验 `Get-ChildItem Env:CSKF_*` 无测试残留。
- **遥测采集与虚拟机回滚**：若采集阶段临时开启过 ETW 会话、ETW-TI 消费端或调整过 Sysmon 配置，先用测试前备份恢复 Sysmon 配置（`Sysmon64.exe -c backup.xml`）或停止自建 ETW 会话（`logman stop <会话名> -ets`），删除导出的 `.etl`、`.evtx` 临时副本（其中可能含本机路径与进程命令行）。在隔离靶场完成对照后关闭自建测试进程，或直接回滚测试虚拟机到实验前快照；复验本进程不再运行、`cskf.json`/`ssn_cache.txt`/`verify.jsonl`/二进制产物已删除、`System32\ntdll.dll` 哈希未变。

## 来源与许可

### 库内文件

- 规范与交接：[数据契约](../../../../../项目文档/数据契约.md)（代码卡格式、卡头 7 字段、分段与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：四层配置注入、JSON Lines 字段、退出码 0–4 与短码、依赖基线、第 7.1 节分段规则）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-208 需求行；按任务要求本次只写目标卡文件，未改清单与目录 README）。
- 机制、拆解与检测映射：[机制与源码拆解](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/机制与源码拆解.md)（第 1–5 节：SSN 与 `KiServiceTable`、桩布局、地址排序法、FreshyCalls 两种桩、调用现场对照）、[检测映射](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/检测映射.md)（观测层次、Sysmon/ETW-TI 字段、调用栈判据、YARA/Sigma 方向、盲区）、[FreshyCalls 桩与解析注释](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/FreshyCalls-桩与解析注释.md)、[HellGate-Halo-Tartarus-RecycledGate 算法对照](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/拆解注释/HellGate-Halo-Tartarus-RecycledGate算法对照.md)、[直接与间接系统调用 README](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)。
- 上游归档与来源说明：[上游原文 README](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/README.md)、[FreshyCalls/syscall.cpp](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/FreshyCalls/syscall.cpp)（第 65–97 行 `ExtractStubs`）、[FreshyCalls/syscall.hpp](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/FreshyCalls/syscall.hpp)（第 65–96 行序号递增与 `FindSyscallInstruction`、第 160–176 行 `CallSyscall` 回退）、[FreshyCalls/README.md](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/FreshyCalls/README.md)、[FreshyCalls/LICENSE.md](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/FreshyCalls/LICENSE.md)、[SHA256SUMS.txt](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/SHA256SUMS.txt)、[SysWhispers v1 syscall_numbers.json](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/上游原文/SysWhispers/data/syscall_numbers.json)（版本漂移示例，止于 Win10 21H1）、[来源说明：直接与间接系统调用](../../../../参考资料/来源说明/红队与对抗/直接与间接系统调用.md)。上游取得日期均为 2026-12-20，仅静态归档与阅读，未执行。
- 同库相邻卡与日志/ATT&CK 资料：[SSN解析.md](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SSN解析.md)（R-C2X-34）、[SysWhispers3直接与间接.md](../../../../检测响应/免杀与终端规避/代码卡/规避/syscall/SysWhispers3直接与间接.md)（R-C2X-33）、[T1620-T1106 反射加载与本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[T1106.yaml](../../../../检测响应/内存驻留与进程执行/AtomicRedTeam/atomics/T1106/T1106.yaml)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析 README](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

### 官方文档与上游出处（库内归档取得日期 2026-12-20，本卡文档核对日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| FreshyCalls（Syscalls Freshly Squeezed!） | ElephantSe4l（仓库现属 crummie5） | <https://github.com/crummie5/FreshyCalls> | 固定提交 `112bdf0db63a5f7104ba5243af6a672bc098a1ad`（库内归档全部 8 个文本文件） | MPL-2.0（`LICENSE.md`，源码头 `Copyright (c) 2020 ElephantSe4l`）；README 另有 “academic purposes only” 声明，两者并存情况照实记录 |
| TartarusGate | trickster0 | <https://github.com/trickster0/TartarusGate> | 固定提交 `ebe05eafd5ed466a6bb944b88ab422725a61d4f5` | 仓库无 `LICENSE` 文件，未复制原文；本卡仅依据公开算法描述清洁重写并修正方向/边界细节 |
| Halo's Gate（博文） | SEKTOR7 / Reenz0h | <https://blog.sektor7.net/#!res/2021/halosgate.md> | 博文无 Git 提交，未附许可 | 未声明许可，仅在来源说明登记 |
| PE Format（`IMAGE_EXPORT_DIRECTORY`、节表、导出转发） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | Windows SDK 10.0.22621（`winnt.h` 结构定义） | 文档 CC BY 4.0 |
| GetModuleHandleW / GetModuleFileNameW / GetSystemDirectoryW | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulehandlew> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-getmodulefilenamew> ；<https://learn.microsoft.com/en-us/windows/win32/api/sysinfoapi/nf-sysinfoapi-getsystemdirectoryw> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| VirtualQuery / `MEMORY_BASIC_INFORMATION` | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualquery> | Windows SDK 10.0.22621 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本基线 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（D02 第 8 节基线） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1106 Native API | The MITRE Corporation | <https://attack.mitre.org/techniques/T1106/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、PE 结构、Windows 事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对。上游 FreshyCalls 版权归 ElephantSe4l（2020）并按 MPL-2.0 在库内归档；本卡源码为按机制独立编写的解析与自检实现，未复制上游 `ExtractStubs`/桩字节函数体，不构成 MPL-2.0 文件修改再发布；无 `LICENSE` 的 TartarusGate、Halo's Gate、Hell's Gate 仅以文字与算法思想描述，未并入其原文。文中不包含真实 C2 地址、公网 IP、令牌、凭据、密钥或真实恶意载荷，示例时间戳、`0x11223344`/`0x55667788` 指纹与 `NtTestSvc*` 名称均为隔离靶场合成数据；`<...>` 形式的占位值由运行时配置注入。

证据状态：文档核对（静态撰写与库内源码/文档核对，未编译、未运行、未采集遥测）。
取得日期：2026-12-23。


