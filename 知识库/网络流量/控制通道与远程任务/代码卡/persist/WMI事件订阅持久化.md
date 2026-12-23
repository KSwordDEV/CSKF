# WMI 事件订阅持久化（R-C2X-233）

语言/运行时：Windows PowerShell 5.1（`Set-WmiInstance`、`Get-WmiObject`、`Remove-WmiObject` 仅 5.1 内置；PowerShell 7 不自带这组 `*-Wmi*` cmdlet） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows PowerShell 5.1 内置 `Microsoft.PowerShell.Management` 模块（WMI cmdlet）、系统 Winmgmt 服务、`root/subscription` 与 `root/cimv2` 命名空间；无第三方模块 ｜ 前提与权限：本地管理员（Administrators 组成员）PowerShell 写 `root/subscription`；`install`/`cleanup` 另需写权限，`inspect` 只读、`plan`/`selftest` 离线；仅隔离靶场与自备宿主 ｜ 动作：`Set-WmiInstance` 在 `root/subscription` 依次创建 `__EventFilter`（Name=`<FILTER_NAME>`、EventNamespace=`root/cimv2`、Query=`SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA 'Win32_PerfFormattedData_PerfOS_System' AND TargetInstance.SystemUpTime >= <MIN_UPTIME>`）→ `CommandLineEventConsumer`（Name=`<CONSUMER_NAME>`、CommandLineTemplate=`<HOST_EXE>`）→ `__FilterToConsumerBinding`（Filter 与 Consumer 均取返回对象的 `__RELPATH`）→ 轮询条件满足时由 `WmiPrvSE.exe` 拉起宿主；清理按 Name 查三类对象后先绑定、再消费者与过滤器的顺序 `Remove-WmiObject`；失败分支覆盖非管理员访问拒绝、路径含空格引号与 `__RELPATH` 错误 `0x80041002` ｜ 占位符：`<FILTER_NAME>`、`<CONSUMER_NAME>`、`<HOST_EXE>`、`<MIN_UPTIME>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-233，面向防守方与学习者，在隔离靶场中说明 WMI 永久事件订阅（WMI Permanent Event Subscription）的组成、创建顺序、运行条件、失败分支、清理顺序与检测观测。本卡给出单文件脚本 `wmi_subscription_persist.ps1`（UTF-8 无 BOM），提供五种模式：`selftest`（默认，纯内存离线自检）、`plan`（只输出将执行的 `Set-WmiInstance` 文本，不连接 WMI）、`inspect`（只读枚举 `root/subscription` 对象并按 Name 回查）、`install`（按清单行三步创建并回读校验，失败时回滚本次已建对象）、`cleanup`（按 Name 定位并先删绑定、再删消费者与过滤器，最后复验为空）。

安全边界：只在已授权隔离虚拟机/一次性靶场快照上执行 `install` 或 `cleanup`。`<HOST_EXE>` 仅指自备演示宿主或合法公开宿主（D02 2.4 节 `<HOST_EXE>` 约束），不针对第三方商业软件投毒，不使用真实凭据、令牌、公网地址或真实 C2 域名；本机制本身在本机 WMI 仓库内完成持久化与进程拉起，脚本不发起网络连接、不监听端口。上游 Atomic Red Team 测试使用 `notepad.exe`（`T1546.003.yaml` 第 26 行），本卡默认 `<HOST_EXE>` 为自备 `./host/demo-host.exe`（写入前解析为绝对路径），不以系统工具作为默认持久化载荷。清理后须确认自起的演示进程已终止、三类对象均无残留，或直接回滚虚拟机快照。

运行时版本说明：交接清单写「管理员 PowerShell 5.1+ 或自备脚本」，其中 `Set-WmiInstance`/`Get-WmiObject`/`Remove-WmiObject` 属于 Windows PowerShell 5.1 内置 cmdlet；PowerShell 7（`pwsh`）已移除这组 cmdlet，改用 `*-Cim*` 系列，本卡按清单原样使用 `Set-WmiInstance` 等写法，因此固定以 `powershell.exe`（Windows PowerShell 5.1）运行，并在脚本中对非 5.1 环境给出明确拒绝分支。本卡机制核对依据库内归档 MicrosoftDocs、Sysmon 官方手册提取、Atomic Red Team 固定提交与库内检测映射；配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），格式按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」，写法按 [写作规范](../../../../../项目文档/写作规范.md)。本卡为静态撰写与文档核对，**未在本机运行脚本、未写入任何 WMI 对象、未采集实机 Sysmon 事件**，证据状态为 `文档核对`。

### 调用链关键约定与易错点

1. **三元组缺一不可，物理消费者另有其 COM 组件**。永久订阅的逻辑三元组是 `__EventFilter`（订阅条件）、逻辑消费者 `CommandLineEventConsumer`（动作）与 `__FilterToConsumerBinding`（绑定）。只有 Filter 和 Consumer 而没有 Binding，WMI 不会把事件转交消费者（[--filtertoconsumerbinding.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/--filtertoconsumerbinding.md):193）；删 Binding 即停用订阅（[binding-an-event-filter-with-a-logical-consumer.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/binding-an-event-filter-with-a-logical-consumer.md):37）。完整永久消费者还包括物理消费者 COM 对象与消费者类注册，例如 `CommandLineEventConsumer` 的提供程序实现位于系统 `Wbemcons.dll`，由 `Wbemcons.mof` 注册（[commandlineeventconsumer.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/commandlineeventconsumer.md):650–651、[receiving-events-at-all-times.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/receiving-events-at-all-times.md):12–30）。
2. **多对多关系与 `CreatorSID` 一致性**。一个 Filter 可绑定多个 Consumer，一个 Consumer 也可绑定多个 Filter（receiving-events-at-all-times.md:55）；因此清理时不能只删「消费者名匹配的那一条绑定」，还要核查是否还有指向同一 Filter 的其他绑定（本卡脚本只清理与本次指定 Filter/Consumer `__RELPATH` 匹配的绑定，复验时同样按引用关系核查）。三类实例的 `CreatorSID` 必须一致才能生效（[monitoring-and-responding-to-events-with-standard-consumers.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/monitoring-and-responding-to-events-with-standard-consumers.md):122）；由管理员通过 `Set-WmiInstance` 创建时由提供程序填入创建者 SID，若手工补写 `CreatorSID` 而三者不一致会造成「对象都在但不触发」或孤立残留。
3. **权限前提：写需管理员，执行在 LocalSystem 且 session 0**。写 `root/subscription` 受命名空间 ACL 保护，默认仅管理员可写；`CommandLineEventConsumer` 与 `ActiveScriptEventConsumer` 只有在其创建者属于本地 Administrators 组时才工作（binding-an-event-filter-with-a-logical-consumer.md:51）。事件到达时 WMI 内部调用 `CreateProcess`，把 `ExecutablePath` 与 `CommandLineTemplate` 分别作为 `lpApplicationName` 与 `lpCommandLine` 传入（commandlineeventconsumer.md:600）；自 Windows Vista 起该进程以 **LocalSystem** 账户、**session 0** 运行，无法与用户桌面交互，且 `RunInteractively=True` 不改变 session 0 约束（commandlineeventconsumer.md:457–459）。配置需要管理员，但配置完成后事件条件本身可由普通用户活动满足（activescripteventconsumer.md:187 对脚本消费者的说明体现了同一安全模型）。本卡仅使用本机管理员权限做配置验证，不把它包装成提权绕过工具。
4. **WQL 轮询与「无上界」条件的关键差别**。清单行 `Query` 为 `SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA 'Win32_PerfFormattedData_PerfOS_System' AND TargetInstance.SystemUpTime >= <MIN_UPTIME>`，`EventNamespace` 为 `root/cimv2`（反斜杠写法 `root\cimv2` 同样常见，命名空间不区分大小写），`QueryLanguage` 应设 `WQL`（`--eventfilter.md`:145）。`__InstanceModificationEvent` 配合 `WITHIN 60` 表示 WMI 约每 60 秒从 `root/cimv2` 性能提供程序拉取一次实例并比对属性变化，触发周期是「约 60 秒 + 提供程序/队列延迟」，不是精确 60 秒定时器。`SystemUpTime` 为系统启动以来的秒数（Atomic Red Team 描述「online for 4 minutes」对应 `>= 240`，见 `T1546.003.yaml` 第 7–8、22 行）。**清单行只有 `>=` 下界、没有 `<` 上界**：只要运行时间已超过阈值，之后每一轮轮询都会命中并反复拉起 `<HOST_EXE>`，会累积多个宿主进程实例；若靶场当前已开机时间大于 `<MIN_UPTIME>`，不必重启，下一次轮询（约 1 分钟内）就会触发。Atomic Red Team 的 `>= 240 AND < 325` 则是有 85 秒宽度的单次窗口。本卡严格保留清单行的无上界 WQL，教学观测到一次触发后应立即 `cleanup` 或回滚快照。
5. **`Set-WmiInstance` 是「创建或更新」，不是纯新增**。`Name` 是上述三类的键属性，`Set-WmiInstance` 遇到同名实例会更新其属性而非报错；若靶场已有同名过滤器或消费者（例如运维监控或实验残留），直接执行会覆盖原有 `Query`/`CommandLineTemplate`。本卡脚本默认先按 Name 查重，发现已存在同名对象且未显式加 `--overwrite` 时退出 1（`E_ARG`），不改动原对象；`--overwrite` 覆盖后若需恢复旧属性，只能靠事先备份或快照回滚。对照：`New-CimInstance`（Atomic Red Team 第 4–40 行）创建同名实例的行为与引用传参 `[Ref]$Filter` 不同，不要把两套 cmdlet 的参数语义混用。
6. **绑定属性的 `__RELPATH` 写法与三个高频坑**。`__FilterToConsumerBinding` 的 `Filter` 与 `Consumer` 都是 `REF` 引用属性（类型分别为 `__EventFilter REF` 与 `__EventConsumer REF`，`--filtertoconsumerbinding.md`:35–44）。清单行要求两者均填上一步返回对象的 `__RELPATH`：例如 `__EventFilter.Name="CSKF-Lab-WMIFilter"`、`CommandLineEventConsumer.Name="CSKF-Lab-WMIConsumer"`，它们是相对于 `root/subscription` 的相对路径，`wmic` 的 `Filter="__EventFilter.Name=\"...\""` 创建语法也采用同一形态（见 PayloadsAllTheThings 归档）。易错点：① 在哈希表里写 `Filter = "$Filter.__RELPATH"`（多一对双引号）——PowerShell 双引号字符串只展开变量 `$Filter` 再拼接字面量 `.__RELPATH`，得到 `System.Management.ManagementObject...__EventFilter.__RELPATH` 这类错误字符串；必须写 `Filter = $Filter.__RELPATH`（裸表达式）或 `Filter = "$($Filter.__RELPATH)"`；② 手工拼错类名、键名（漏 `.Name=`）、`Name` 值与已建对象不一致或引号未闭合，WMI 解析不到被引用实例时返回 `0x80041002`（`WBEM_E_NOT_FOUND`）；③ 把 PowerSploit `Persistence.psm1`（第 583 行）的 `Filter=$Filter`（直接传 `ManagementObject` 对象引用）或 `New-CimInstance` 的 `[Ref]$Filter` 与 `__RELPATH` 字符串写法交叉混写到同一步，或先漏传 `__RELPATH` 导致其为 `$null`。本卡脚本显式校验两个 `__RELPATH` 非空且符合 `类名.Name="..."` 形态后才创建绑定。
7. **`CommandLineTemplate` 含空格须加引号，且失败常在触发时才暴露**。清单行只设 `CommandLineTemplate`（不设 `ExecutablePath`），后者为 NULL 时模块名取 `CommandLineTemplate` 第一个以空白分隔的 token；长文件名或路径含空格必须用引号标出边界（commandlineeventconsumer.md:209）。例如 `C:\lab demo\host.exe` 不加引号会被 `CreateProcess` 的 `lpCommandLine` 解析截成 `C:\lab`，或因后续参数错位找不到目标文件；本卡统一输出 `"<绝对路径>"`（外层双引号），保证 `argv[0]` 是完整 exe 路径（对比官方错误示例只把脚本路径写进 `CommandLineTemplate` 导致 `argv[0]` 错位的问题，commandlineeventconsumer.md:605–633）。注意 WMI **在注册时不做可执行文件存在性或命令行可运行性验证**，只存字符串——路径引号写错往往在 `Set-WmiInstance` 成功、Sysmon 20 已记录之后才在触发时表现为 `CreateProcess` 失败、宿主未启动。微软文档另建议生产场景同时显式设置 `ExecutablePath` 以防模板字段被事件参数改写（commandlineeventconsumer.md:211–212）；本卡按清单行只演示 `CommandLineTemplate`，仅限隔离靶场自备宿主。
8. **非管理员失败分支与「能读不能写」**。非管理员尝试写 `root/subscription`（`Set-WmiInstance` 或 `Remove-WmiObject`）会报访问拒绝，常见错误码为 Win32 `ERROR_ACCESS_DENIED` 包装的 `0x80070005` 或 WMI `WBEM_E_ACCESS_DENIED` `0x80041003`（`wmi.py` 常量表亦收录 `0x80041003` = `WBEM_E_ACCESS_DENIED`）。但读 `root/subscription` 在部分默认配置下非管理员也能查到现有对象（库内 [持久化组合.md](../../../../检测响应/免杀与终端规避/命令卡/免杀命令卡/持久化组合.md) 第 27–29 行实测记录非提权会话可读 `__EventFilter`），所以**只读查询成功不代表有创建/删除权限**。本卡 `install`/`cleanup` 先用 `WindowsPrincipal.IsInRole(Administrator)` 与 cmdlet 存在性做前置检查（失败退出 4 `E_PERM`），调用中仍捕获 `0x80070005`/`0x80041003`/`UnauthorizedAccessException` 归入退出码 4。HResult 常量值 `0x80041002`/`0x80041003`/`0x80041017` 等已与库内 impacket `wmi.py` 常量核对。
9. **触发链路的进程树特征与持久化位置**。订阅持久化写入 WMI 仓库 `%SystemRoot%\System32\wbem\Repository`（`OBJECTS.DATA`），不写 Run 键、不建服务或计划任务文件，因此只排查 `HKLM\...\Run`、`sc query` 或任务目录会漏掉。订阅随 Winmgmt 服务启动即就绪（receiving-events-at-all-times.md:24），WMI 服务通常在启动阶段已加载订阅。触发时由 WMI 提供程序宿主 `WmiPrvSE.exe` 内部 `CreateProcess` 拉起 `<HOST_EXE>`，所以进程创建事件的 `ParentImage`（Sysmon 1）或 `Creator Process Name`（Security 4688）指向 `WmiPrvSE.exe`，而 `<HOST_EXE>` 的用户上下文为 LocalSystem/session 0；不是 Explorer 或操作者 PowerShell 拉起宿主。清理时若已有 `<HOST_EXE>` 被拉起，删对象不会杀掉已运行进程，须单独终止自备演示进程或回滚快照。
10. **失败 HResult 与 D02 退出码映射**。`Set-WmiInstance`/`Get-WmiObject`/`Remove-WmiObject` 抛出的 `ManagementException` 的 `HResult` 与 `ErrorCode`（枚举整数值）可能是同一个或不同层的错误码，本卡沿 `InnerException` 链同时收集两者并转为大写十六进制后归类：`0x80070005`/`0x80041003` → 退出 4 `E_PERM`；`0x80041002`（`WBEM_E_NOT_FOUND`，绑定引用目标不存在）→ 退出 1 `E_NOT_FOUND`（D02 第 5.1 节退出码 1 覆盖 `E_NOT_FOUND`）；`0x8004103a`（`WBEM_E_INVALID_OBJECT_PATH`）、`0x80041017`（`WBEM_E_INVALID_QUERY`）、`0x8004100e`（`WBEM_E_INVALID_NAMESPACE`）等 → 退出 3 `E_VERIFY`；其余提供程序/内部失败（如 `0x80041004` `WBEM_E_PROVIDER_FAILURE`）→ 退出 2 `E_INTERNAL`。本卡全部 WMI 调用为本地 `root/subscription` 操作，不产生远程网络 `E_NET` 场景。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<HOST_EXE>`（2.4 节）、`<CONFIG_FILE>`、`<LOG_LEVEL>`（均 2.4 节），以及按交接需求行与 D02 命名规则在卡内声明的 `<FILTER_NAME>`、`<CONSUMER_NAME>`、`<MIN_UPTIME>`（跨卡复用前应登记 D02 第 2 节并同步术语表）。PowerShell 没有 C/C++ 编译期宏，表中的编译期宏名对应脚本第 1 段的 `$script:Default*` 默认常量（例如 `CSKF_HOST_EXE_DEFAULT` 对应 `$script:DefaultHostExe`）；尖括号占位符只出现在卡头、表格与正文说明中，不写进脚本常量或命令行示例硬编码执行。

| 占位符 | 类型与默认值（D02 / 本卡） | JSON 字段 | 环境变量 | 编译期宏（对应脚本默认常量） | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<FILTER_NAME>`（本卡新增） | string，默认 `CSKF-Lab-WMIFilter`；1–128 字符，`^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$`，建议 `CSKF-` 前缀 | `filter_name` | `CSKF_FILTER_NAME` | `CSKF_FILTER_NAME_DEFAULT` | `--filter-name` | `__EventFilter.Name` 与查询/清理过滤键；禁空格、单引号、`*`，杜绝 WQL 注入与通配误删 |
| `<CONSUMER_NAME>`（本卡新增） | string，默认 `CSKF-Lab-WMIConsumer`；字符集同 `<FILTER_NAME>` | `consumer_name` | `CSKF_CONSUMER_NAME` | `CSKF_CONSUMER_NAME_DEFAULT` | `--consumer-name` | `CommandLineEventConsumer.Name`；与 `<FILTER_NAME>` 用同名前缀便于靶场识别 |
| `<HOST_EXE>`（D02 2.4） | path，D02 默认 `./host/demo-host.exe`；本卡写入订阅前解析为绝对路径并加双引号 | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | 仅隔离靶场自备宿主 PE；原始路径允许含空格（禁内嵌双引号、控制字符，≤260 字符）；`install` 时须已存在且后缀 `.exe` |
| `<MIN_UPTIME>`（本卡新增） | uint32（单位秒），默认 `300`；取值范围 1–86400 | `min_uptime` | `CSKF_MIN_UPTIME` | `CSKF_MIN_UPTIME_DEFAULT` | `--min-uptime` | WQL `TargetInstance.SystemUpTime >= <MIN_UPTIME>` 下界秒数；无上界时超阈值后每轮轮询都会命中 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity`；未知字段只记 WARN 字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有程序选项：`--mode <selftest|plan|inspect|install|cleanup>`（默认 `selftest`）、`--selftest`（等价 `--mode selftest`；若与 `--mode` 同时给出且 `--mode` 非 `selftest` 则报 `E_ARG`）、`--overwrite`（仅 `install` 生效，允许覆盖同名已有对象，默认关闭）、`--help`（直接打印用法退出 0，不读配置、不查 WMI）。合并顺序为命令行 > 非空 `CSKF_*` 环境变量 > JSON 字段 > 脚本默认常量。错误分类：未知/缺值/重复参数、枚举或格式非法、数值越界、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、空文件、超 1 MiB、顶层非对象退出 3（`E_JSON`）；JSON/环境/命令行字段类型无法转换（如 `min_uptime` 非整数字符串）退出 3（`E_VERIFY`）；配置文件读取被拒、非管理员写入、`0x80070005`/`0x80041003` 退出 4（`E_PERM`）；绑定引用目标不存在 `0x80041002` 或宿主 exe 不存在退出 1（`E_NOT_FOUND`）；其他 WMI 服务/提供程序失败退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（字段只含本卡用到的 JSON 字段，合法 JSON，可用 `jq -e . cskf.json` 校验；`C:\lab\host\demo-host.exe` 为占位路径，不含真实单机目录）：

```json
{
  "filter_name": "CSKF-Lab-WMIFilter",
  "consumer_name": "CSKF-Lab-WMIConsumer",
  "host_exe": "C:\\lab\\host\\demo-host.exe",
  "min_uptime": 240,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`<HOST_EXE>` 若用相对路径 `./host/demo-host.exe`，在 `plan` 模式不检查存在性、在 `install` 模式按调用方 PowerShell 当前目录解析绝对路径并要求文件存在。默认 `./cskf.json` 不存在时跳过 JSON 层并记 WARN；显式 `--config` 或 `CSKF_CONFIG` 指定但不存在退出 1。JSON 按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置文件只产生本地文件读（主机审计可能记录文件访问），不创建订阅、不连网；`config.loaded` 只记模式、`filter_name`、`consumer_name`、`min_uptime` 与日志级别，不打印配置原文；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增扩展字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `wmipersist`）、`event`、`session_id`（空串 `""`）、`task_id`（空串 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`（不适用时省略，不写 `null`）。事件名：`config.default_missing`（WARN）、`config.unknown_field`（WARN）、`config.loaded`、`inspect.done`、`plan.done`、`filter.created`、`consumer.created`、`binding.created`、`install.conflict`（WARN）、`install.rollback`（WARN）、`install.ok`、`binding.removed`、`consumer.removed`、`filter.removed`、`cleanup.ok`、`selftest.ok`、`fatal`。这些是**本脚本自产日志**，不是 Sysmon、WMI-Activity 或 Windows 安全日志。

一条虚构的成功 `install` 流程与一条 `0x80041002` 失败日志示例（时间戳为示意值，不是实测输出；失败示例只展示 `err` 格式）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"wmipersist","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=install filter=CSKF-Lab-WMIFilter consumer=CSKF-Lab-WMIConsumer min_uptime=240 log_level=INFO"}
{"ts":"2026-12-23T08:00:00.240Z","level":"INFO","component":"wmipersist","event":"filter.created","session_id":"","task_id":"","rc":0,"msg":"__EventFilter created via Set-WmiInstance"}
{"ts":"2026-12-23T08:00:00.310Z","level":"INFO","component":"wmipersist","event":"consumer.created","session_id":"","task_id":"","rc":0,"msg":"CommandLineEventConsumer created with quoted host path"}
{"ts":"2026-12-23T08:00:00.380Z","level":"INFO","component":"wmipersist","event":"binding.created","session_id":"","task_id":"","rc":0,"msg":"__FilterToConsumerBinding created using __RELPATH"}
{"ts":"2026-12-23T08:00:00.460Z","level":"INFO","component":"wmipersist","event":"install.ok","session_id":"","task_id":"","rc":0,"msg":"three subscription objects verified; trigger pending WQL polling","duration_ms":337}
{"ts":"2026-12-23T08:10:00.100Z","level":"ERROR","component":"wmipersist","event":"fatal","session_id":"","task_id":"","rc":1,"msg":"aborted: binding.create","err":"E_NOT_FOUND: 0x80041002 referenced object not found"}
```
条件：仅在已授权隔离靶场运行；`stderr` 由调用方重定向到仅当前用户可读写的受控文件（如 `2>verify.jsonl`），每行一个完整 JSON 对象，可用 `jq -c . verify.jsonl` 校验，测试后删除，不提交入库。
检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg`/`err` 不含凭据、令牌或完整配置原文，只含测试过滤器/消费者名、阶段名与短码；即便删除本地 `.jsonl` 日志，Sysmon 19/20/21、WMI 仓库与进程审计仍独立保留痕迹。

| 退出码 | 短码 | 触发场景（本卡脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest`（默认）全部离线断言通过并输出 `self-check ok`；`plan` 输出预览；`inspect` 完成只读查询；`install` 三对象创建且回读校验通过；`cleanup` 删除目标对象并复验无残留 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知、缺值或重复命令行参数；`--selftest` 与非 `selftest` 的 `--mode` 冲突；`filter_name`/`consumer_name` 格式非法；`min_uptime` 越出 1–86400；`log_level`/`mode` 非枚举；`host_exe` 含双引号、超长或后缀非 `.exe`；显式配置文件不存在（`E_ARG`）；`install` 未加 `--overwrite` 遇到同名对象（`E_ARG`）；宿主 exe 文件不存在或绑定引用目标报 `0x80041002`（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 未归类 WMI 服务/提供程序失败（如 `0x80041004` `WBEM_E_PROVIDER_FAILURE`）、Winmgmt 服务异常或 `main` 未预期异常兜底；`msg` 仅写异常类型名 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件或超 1 MiB（`E_JSON`）；字段类型不是字符串/整数、`min_uptime` 为非整数字符串（`E_VERIFY`）；非 5.1 环境缺少 `*-Wmi*` cmdlet；`__RELPATH` 为空或形态不合法；`0x80041017`/`0x8004103a` 等查询或路径错误；`install` 回读校验未通过、`cleanup` 复验仍有残留、`selftest` 断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | `install`/`cleanup` 前置管理员检查失败（非本地 Administrators）；`Set-WmiInstance`/`Get-WmiObject`/`Remove-WmiObject` 抛 `0x80070005` 或 `0x80041003`（访问拒绝）；配置文件读取被拒（`E_PERM`） |

构建：无编译步骤（Windows PowerShell 5.1 内置 `Microsoft.PowerShell.Management` cmdlet；将各段按序拼合保存为 UTF-8 无 BOM 的 `wmi_subscription_persist.ps1`；可用 5.1 解析器做 AST 语法校验 `powershell.exe -NoProfile -Command "$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile('wmi_subscription_persist.ps1',[ref]$t,[ref]$e);if($e.Count -gt 0){exit 1}"`；不产生需提交的二进制产物）。

校验：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File wmi_subscription_persist.ps1 --selftest`（纯内存离线自检，不需要管理员、不连接 WMI、不创建/删除订阅；期望 `stdout` 最后一行 `self-check ok`、退出码 0，`stderr` JSON Lines 可用 `2>verify.jsonl` 重定向后 `jq -c . verify.jsonl` 校验；本卡编写时未实机执行，实际以本地 5.1 运行结果为准）。

## 代码单元

源码按职责分为 12 段，下方每段依次给出解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `# wmi_subscription_persist.ps1 第 n/12 段` 标注注释）即得可由上述 `构建：`/`校验：` 命令处理的单文件 `wmi_subscription_persist.ps1`。所有函数边界完整落在段内，函数注释与函数体每 2–4 条语句注释按 [写作规范](../../../../../项目文档/写作规范.md) 与 D02 第 7.1 节编写。

### 1. 文件头、D02 常量、默认配置常量与受控错误

本段给出脚本用途说明、严格模式与错误停止策略、D02 退出码与日志阈值、WMI 命名空间与隔离靶场默认常量，以及构造 `{Code, Short, Detail}` 受控错误的 `New-CardError`。脚本不使用顶层 `param()`，而是让 `$args` 进入第 3 段的手工解析器，以便统一按 D02 把未知参数归为退出码 1，而不是由 PowerShell 参数绑定器抛出宿主错误。默认常量只作靶场示例，不含真实路径、凭据或地址。

```powershell
# wmi_subscription_persist.ps1 第 1/12 段：文件头、D02 常量、默认配置常量与受控错误
<#
.SYNOPSIS
  WMI 事件订阅持久化教学与隔离靶场核查脚本（R-C2X-233）。
.DESCRIPTION
  演示 root/subscription 下 __EventFilter、CommandLineEventConsumer 与
  __FilterToConsumerBinding 三元组的创建、只读核查与先绑定后消费者的清理。
  selftest/plan 完全离线；inspect 只读；install/cleanup 需管理员且仅限隔离靶场。
#>
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# D02 第 5.1 节退出码：0 成功、1 参数/对象未找到、2 内部错误、3 校验失败、4 权限不足。
$script:ExitOK = 0
$script:ExitArg = 1
$script:ExitInternal = 2
$script:ExitVerify = 3
$script:ExitPerm = 4

# D02 第 4.1 节日志阈值与固定组件名；stderr 输出 JSON Lines，stdout 只给摘要。
$script:LogLevels = @{ DEBUG = 0; INFO = 1; WARN = 2; ERROR = 3 }
$script:LogThreshold = 1
$script:Component = 'wmipersist'

# 目标命名空间与事件监听命名空间按清单行固定；用户只可在四个配置项上覆盖。
$script:SubNamespace = 'root/subscription'
$script:EventNamespace = 'root/cimv2'

# 默认配置对应 D02 编译期宏的 PowerShell 形态；值仅限隔离靶场占位。
$script:DefaultConfigPath = './cskf.json'
$script:DefaultFilterName = 'CSKF-Lab-WMIFilter'
$script:DefaultConsumerName = 'CSKF-Lab-WMIConsumer'
$script:DefaultHostExe = './host/demo-host.exe'
$script:DefaultMinUptime = 300

# 限制配置体积防止内存膨胀；Name 白名单字符集排除引号、空格与星号，防 WQL 注入和误删。
$script:MaxConfigBytes = 1048576
$script:NamePattern = '^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$'
$script:ValidModes = @('selftest', 'plan', 'inspect', 'install', 'cleanup')
$script:KnownJsonFields = @('filter_name', 'consumer_name', 'host_exe', 'min_uptime', 'log_level')

# New-CardError：构造携带 D02 退出码、短码与单行原因的受控错误对象。
# 输入 Code(0-4)、Short(E_*)、Detail(原因)；返回 pscustomobject，由 throw 包装后在 catch 的 TargetObject 取回。
# 失败分支：Detail 强制去换行并截断到 180 字符，避免错误文本撑大单行 JSON 日志。
function New-CardError {
    param([int]$Code, [string]$Short, [string]$Detail)
    # 压缩换行为空格，保证日志 msg/err 单行
    $safeDetail = ($Detail -replace '[\r\n]+', ' ').Trim()
    if ($safeDetail.Length -gt 180) { $safeDetail = $safeDetail.Substring(0, 180) }
    return [pscustomobject]@{ Code = $Code; Short = $Short; Detail = $safeDetail }
}
```
条件：仅作为脚本第 1 段加载；要求 Windows PowerShell 5.1 语法（`Set-StrictMode` 与 `pscustomobject` 在 5.1 可用）；本段不调用任何 WMI cmdlet。
检测/噪声：无独立系统行为，随脚本整体加载执行；若脚本文件落盘，可能被 Sysmon 11（FileCreate）记录文件创建，与后续订阅行为无关。

### 2. JSON Lines 日志输出与严格 JSON 配置读取

本段实现 `Write-CardLog`（按阈值写 `stderr` 固定字段 JSON Lines，写失败不改流程与退出码）、`Test-DuplicateTopLevelKeys`（状态机扫描顶层键防重复键）与 `Read-StrictJsonConfig`（读取 ≤1 MiB UTF-8 无 BOM JSON 对象并转成 hashtable）。配置读取权限被拒单独归 `E_PERM(4)`，编码/语法问题归 `E_JSON(3)`。

```powershell
# wmi_subscription_persist.ps1 第 2/12 段：JSON Lines 日志与严格 JSON 配置读取
# Write-CardLog：按 D02 第 4 节写一条 JSON Lines 到 stderr；低级别丢弃，写管道失败吞掉以保证业务退出码不被日志改变。
function Write-CardLog {
    param([string]$Level, [string]$Event, [int]$Rc, [string]$Msg,
          [string]$Err = '', [long]$Bytes = -1, [int]$DurationMs = -1)
    # 未知级别按 INFO 处理；低于当前阈值直接返回
    if (-not $script:LogLevels.ContainsKey($Level)) { $Level = 'INFO' }
    if ($script:LogLevels[$Level] -lt $script:LogThreshold) { return }
    # UTC 毫秒时间戳带 Z，不使用本地时区；消息去换行并限长 256
    $ts = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [Globalization.CultureInfo]::InvariantCulture)
    $cleanMsg = ($Msg -replace '[\r\n]+', ' ').Trim()
    if ($cleanMsg.Length -gt 256) { $cleanMsg = $cleanMsg.Substring(0, 256) }
    $record = [ordered]@{
        ts = $ts; level = $Level; component = $script:Component; event = $Event
        session_id = ''; task_id = ''; rc = $Rc; msg = $cleanMsg
    }
    # 可选字段仅在有值时输出，不塞 null；err 同样去换行限长
    if ($Err) {
        $cleanErr = ($Err -replace '[\r\n]+', ' ').Trim()
        if ($cleanErr.Length -gt 256) { $cleanErr = $cleanErr.Substring(0, 256) }
        $record['err'] = $cleanErr
    }
    if ($Bytes -ge 0) { $record['bytes'] = $Bytes }
    if ($DurationMs -ge 0) { $record['duration_ms'] = $DurationMs }
    # 绕过 PowerShell 流包装直接写 stderr，保持每行纯 JSON；失败不影响脚本退出码
    try { [Console]::Error.WriteLine(($record | ConvertTo-Json -Compress -Depth 4)) } catch { }
}

# Test-DuplicateTopLevelKeys：在 ConvertFrom-Json 前扫描顶层键（PowerShell 5.1 解析器默认大小写不敏感地合并键）。
# 输入完整 JSON 文本；返回 $true 表示括号平衡、字符串闭合且顶层无重复键（比较时统一转小写）。纯内存操作。
function Test-DuplicateTopLevelKeys {
    param([string]$Json)
    $seen = @{}; $depth = 0; $inString = $false; $escaped = $false; $keyStart = 0; $i = 0
    while ($i -lt $Json.Length) {
        $ch = $Json[$i]
        if ($inString) {
            # 转义字符只跳过一次反斜杠后的字符，避免 \" 被误判为字符串结束
            if ($escaped) { $escaped = $false; $i++; continue }
            if ([int]$ch -eq 92) { $escaped = $true; $i++; continue }
            if ($ch -eq '"') {
                # 只有 depth=1 且后接冒号的闭合字符串才是顶层键
                if ($depth -eq 1) {
                    $key = $Json.Substring($keyStart, $i - $keyStart).ToLowerInvariant()
                    $j = $i + 1
                    while ($j -lt $Json.Length -and [char]::IsWhiteSpace($Json[$j])) { $j++ }
                    if ($j -lt $Json.Length -and $Json[$j] -eq ':') {
                        if ($seen.ContainsKey($key)) { return $false }
                        $seen[$key] = $true
                    }
                }
                $inString = $false
            }
            $i++; continue
        }
        # 字符串外只关心引号与括号层级；深度出现负值说明结构已坏
        if ($ch -eq '"') {
            if ($depth -eq 1) { $keyStart = $i + 1 }
            $inString = $true
        } elseif ($ch -eq '{' -or $ch -eq '[') { $depth++ }
        elseif ($ch -eq '}' -or $ch -eq ']') { $depth--; if ($depth -lt 0) { return $false } }
        $i++
    }
    return ($depth -eq 0 -and -not $inString -and -not $escaped)
}

# Read-StrictJsonConfig：读取配置文件为键值 hashtable；输入 Path 字符串，返回 hashtable，文件不存在由调用方先判。
# 失败分支：读取拒绝 E_PERM(4)、超 1 MiB/BOM/非 UTF-8/重复键/语法错/顶层非对象 E_JSON(3)、其他 IO 失败 E_INTERNAL(2)。
function Read-StrictJsonConfig {
    param([string]$Path)
    try { $bytes = [IO.File]::ReadAllBytes($Path) }
    catch [UnauthorizedAccessException] { throw (New-CardError $script:ExitPerm 'E_PERM' 'config file read denied') }
    catch { throw (New-CardError $script:ExitInternal 'E_INTERNAL' 'config read I/O error') }
    if ($bytes.Length -gt $script:MaxConfigBytes) { throw (New-CardError $script:ExitVerify 'E_JSON' 'config exceeds 1 MiB') }
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        throw (New-CardError $script:ExitVerify 'E_JSON' 'UTF-8 BOM not allowed')
    }
    # 严格 UTF-8 解码：throwOnInvalidBytes=true 拒绝非法字节序列
    $utf8 = [Text.UTF8Encoding]::new($false, $true)
    try { $raw = $utf8.GetString($bytes) }
    catch { throw (New-CardError $script:ExitVerify 'E_JSON' 'config is not valid UTF-8') }
    if ([string]::IsNullOrWhiteSpace($raw)) { throw (New-CardError $script:ExitVerify 'E_JSON' 'config is empty') }
    if ($raw -match '(?<![A-Za-z0-9_])(NaN|Infinity|-[ \t]*Infinity)(?![A-Za-z0-9_])') {
        throw (New-CardError $script:ExitVerify 'E_JSON' 'NaN/Infinity not allowed in JSON')
    }
    if (-not (Test-DuplicateTopLevelKeys $raw)) {
        throw (New-CardError $script:ExitVerify 'E_JSON' 'duplicate top-level keys or unbalanced JSON')
    }
    try { $parsed = $raw | ConvertFrom-Json -ErrorAction Stop }
    catch { throw (New-CardError $script:ExitVerify 'E_JSON' 'JSON syntax error') }
    if ($parsed -isnot [pscustomobject]) { throw (New-CardError $script:ExitVerify 'E_JSON' 'top-level JSON must be object') }
    # 只提取顶层标量/原值，类型合法性留给 ConvertTo-ValidatedConfig 判定
    $result = @{}
    foreach ($prop in $parsed.PSObject.Properties) { $result[$prop.Name] = $prop.Value }
    return $result
}
```
条件：见卡头前提；本段只做本地配置读取与内存解析，配置路径来自合并后的 `config_file`；读文件时文件须可读且不超过 1 MiB。
检测/噪声：读取配置可能产生本地文件读取审计，不产生网络连接或 WMI 仓库写入；`stderr` 日志为本脚本自产 JSON Lines，重定向到文件后由 shell 创建该文件。

### 3. 用法文本与命令行参数解析

本段输出教学用法文本并实现 `Parse-CardArguments`：支持 7 个带值选项与 `--help`/`--selftest`/`--overwrite` 三个开关，所有结果写入同一个 `$opts` hashtable。重复给出同一选项、缺值或空值、未知参数以及 `--selftest` 与非 `selftest` 的 `--mode` 冲突都抛 `E_ARG(1)`；`--help` 只置标记，由 `Invoke-CardMain` 直接退出 0。

```powershell
# wmi_subscription_persist.ps1 第 3/12 段：用法文本与命令行参数解析
# Write-CardUsage：向 stdout 打印本卡命令行选项与四种运行模式边界，无输入参数、无返回值，不访问 WMI。
function Write-CardUsage {
    Write-Output 'wmi_subscription_persist.ps1 - WMI subscription persistence teaching unit (R-C2X-233)'
    Write-Output 'Usage: powershell.exe -NoProfile -File wmi_subscription_persist.ps1 [options] (Windows PowerShell 5.1)'
    Write-Output '  --mode <selftest|plan|inspect|install|cleanup>  default selftest; install/cleanup touch root/subscription'
    Write-Output '  --selftest              offline in-memory self-check only (no WMI connection)'
    Write-Output '  --config <PATH>         JSON config path (--config > CSKF_CONFIG > ./cskf.json)'
    Write-Output '  --log-level <LEVEL>     DEBUG|INFO|WARN|ERROR'
    Write-Output '  --filter-name <NAME>    <FILTER_NAME> (1-128 chars [A-Za-z0-9_.-], CSKF- prefix recommended)'
    Write-Output '  --consumer-name <NAME>  <CONSUMER_NAME> (same charset)'
    Write-Output '  --host-exe <PATH>       <HOST_EXE> self-built lab host PE; absolute path used in CommandLineTemplate'
    Write-Output '  --min-uptime <SEC>      <MIN_UPTIME> seconds 1..86400 (WQL SystemUpTime >= value, no upper bound)'
    Write-Output '  --overwrite             allow install to replace same-name filter/consumer'
    Write-Output '  --help                  print this help and exit 0'
}

# Parse-CardArguments：把 $args 顺序解析为 hashtable；未知参数、缺值、重复键或模式冲突抛 New-CardError(E_ARG, 1)。
# 输入 object[] 命令行参数；输出 hashtable（仅含显式给出的键，外加 help/overwrite 布尔默认值）。
function Parse-CardArguments {
    param([object[]]$Argv)
    # valueMap 将命令行开关映射到配置键名；switchMap 为布尔开关
    $valueMap = @{
        '--mode' = 'mode'; '--config' = 'config_file'; '--log-level' = 'log_level'
        '--filter-name' = 'filter_name'; '--consumer-name' = 'consumer_name'
        '--host-exe' = 'host_exe'; '--min-uptime' = 'min_uptime'
    }
    $opts = @{ help = $false; overwrite = $false; selftest_flag = $false }
    $i = 0
    while ($i -lt $Argv.Count) {
        $arg = [string]$Argv[$i]
        # 三个无值开关单独处理；--selftest 先记标记，循环结束后与 --mode 做一致性检查
        if ($arg -eq '--help') { $opts['help'] = $true; $i++; continue }
        if ($arg -eq '--overwrite') {
            if ($opts['overwrite']) { throw (New-CardError $script:ExitArg 'E_ARG' 'duplicate --overwrite') }
            $opts['overwrite'] = $true; $i++; continue
        }
        if ($arg -eq '--selftest') {
            if ($opts['selftest_flag']) { throw (New-CardError $script:ExitArg 'E_ARG' 'duplicate --selftest') }
            $opts['selftest_flag'] = $true; $i++; continue
        }
        if ($valueMap.ContainsKey($arg)) {
            # 带值选项必须后跟非空白值，且同一配置键只允许出现一次
            if (($i + 1) -ge $Argv.Count -or [string]::IsNullOrWhiteSpace([string]$Argv[$i + 1])) {
                throw (New-CardError $script:ExitArg 'E_ARG' ($arg + ' requires a non-empty value'))
            }
            $key = [string]$valueMap[$arg]
            if ($opts.ContainsKey($key)) { throw (New-CardError $script:ExitArg 'E_ARG' ('duplicate option for ' + $key)) }
            $opts[$key] = [string]$Argv[$i + 1]
            $i += 2
            continue
        }
        # 未知参数（含误写 -filter-name 少一个横线）一律拒绝，不静默忽略
        throw (New-CardError $script:ExitArg 'E_ARG' ('unknown argument: ' + $arg))
    }
    # 显式 --mode 与 --selftest 同时出现时，若目标模式不同则判参数冲突
    if ($opts['selftest_flag']) {
        if ($opts.ContainsKey('mode') -and $opts['mode'] -ne 'selftest') {
            throw (New-CardError $script:ExitArg 'E_ARG' '--selftest conflicts with non-selftest --mode')
        }
        $opts['mode'] = 'selftest'
    }
    return $opts
}
```
条件：见卡头前提；本段只读参数数组，不读环境变量、不读配置文件；参数中的路径与名称字符串需先按系统命令行编码原样传入。
检测/噪声：纯参数解析无系统副作用；参数错误在进入 WMI 前以退出码 1 结束。若通过 `powershell.exe -File ... --filter-name ...` 启动脚本，参数本身会出现在 Sysmon 1 / Security 4688 的命令行字段中。

### 4. 四层配置合并与配置文件加载

本段按 D02 第 3.2 节实现配置合并：`Get-LayerEnv` 从传入的环境映射或进程环境读 `CSKF_*`（空值视为未设置）；`Merge-CardLayers` 做纯内存的「命令行 > 环境 > JSON > 默认值」合并，供正式运行与自检共用；`Merge-CardConfig` 处理配置文件路径解析、默认缺失跳过/显式缺失报错、未知字段 WARN，并调用第 5 段的校验函数后设置日志阈值。

```powershell
# wmi_subscription_persist.ps1 第 4/12 段：环境层读取与四层配置合并
# Get-LayerEnv：读取环境变量层值；EnvValues 为 $null 时读真实进程环境，否则读测试字典（供自检不污染进程环境）。
# 空字符串与缺失都视为未设置返回 $null；非空返回字符串。
function Get-LayerEnv {
    param([hashtable]$EnvValues, [string]$Key)
    if ($null -ne $EnvValues) {
        if ($EnvValues.ContainsKey($Key) -and -not [string]::IsNullOrWhiteSpace([string]$EnvValues[$Key])) {
            return [string]$EnvValues[$Key]
        }
        return $null
    }
    $v = [Environment]::GetEnvironmentVariable($Key)
    if ([string]::IsNullOrWhiteSpace($v)) { return $null }
    return $v
}

# Merge-CardLayers：纯函数合并四层值（CLI > 环境 > JSON > 默认常量），返回尚未校验的原始配置 hashtable。
# 不读写文件、不改环境；$JsonObj 与 $EnvValues 传空 hashtable 表示对应层为空。
function Merge-CardLayers {
    param([hashtable]$Cli, [hashtable]$EnvValues, [hashtable]$JsonObj)
    $raw = @{
        config_file   = $script:DefaultConfigPath
        log_level     = 'INFO'
        filter_name   = $script:DefaultFilterName
        consumer_name = $script:DefaultConsumerName
        host_exe      = $script:DefaultHostExe
        min_uptime    = $script:DefaultMinUptime
        mode          = 'selftest'
        overwrite     = $false
        json_loaded   = $false
    }
    # 先铺 JSON 层；只取本卡认识的键（未知键由 Merge-CardConfig 记 WARN 后忽略）
    foreach ($name in $script:KnownJsonFields) {
        if ($JsonObj.ContainsKey($name)) { $raw[$name] = $JsonObj[$name] }
    }
    # 环境层覆盖 JSON；字段名映射为 CSKF_<大写下划线> 形式
    $envKeys = @{
        filter_name = 'CSKF_FILTER_NAME'; consumer_name = 'CSKF_CONSUMER_NAME'
        host_exe = 'CSKF_HOST_EXE'; min_uptime = 'CSKF_MIN_UPTIME'; log_level = 'CSKF_LOG_LEVEL'
    }
    foreach ($field in $envKeys.Keys) {
        $ev = Get-LayerEnv $EnvValues $envKeys[$field]
        if ($null -ne $ev) { $raw[$field] = $ev }
    }
    # 命令行层优先级最高；overwrite 只来自显式 --overwrite 布尔开关
    foreach ($name in $script:KnownJsonFields + @('mode', 'config_file')) {
        if ($Cli.ContainsKey($name)) { $raw[$name] = $Cli[$name] }
    }
    if ($Cli.ContainsKey('overwrite') -and $Cli['overwrite']) { $raw['overwrite'] = $true }
    return $raw
}

# Merge-CardConfig：处理配置文件加载层并调用 ConvertTo-ValidatedConfig 得到强类型运行配置。
# 输入命令行解析出的 $Cli；输出校验后的 hashtable。显式配置不存在 E_ARG(1)，未知字段只记字段名 WARN。
function Merge-CardConfig {
    param([hashtable]$Cli)
    $cfgEnv = Get-LayerEnv $null 'CSKF_CONFIG'
    # --config > CSKF_CONFIG > 默认 ./cskf.json；CLI 或环境任一显式指定即标记 explicit
    $cfgPath = $script:DefaultConfigPath
    if ($Cli.ContainsKey('config_file')) { $cfgPath = [string]$Cli['config_file'] }
    elseif ($cfgEnv) { $cfgPath = $cfgEnv }
    $explicit = ($Cli.ContainsKey('config_file') -or -not [string]::IsNullOrEmpty($cfgEnv))
    $jsonObj = @{}; $loaded = $false
    if (Test-Path -LiteralPath $cfgPath -PathType Leaf) {
        $jsonObj = Read-StrictJsonConfig $cfgPath
        $loaded = $true
        # 未知字段只记字段名，不打印值，避免误放的敏感值进入日志
        foreach ($key in @($jsonObj.Keys)) {
            if ($script:KnownJsonFields -notcontains $key) {
                Write-CardLog 'WARN' 'config.unknown_field' 0 ('ignored unknown config field: ' + [string]$key)
            }
        }
    } elseif ($explicit) {
        throw (New-CardError $script:ExitArg 'E_ARG' 'explicit config file not found or not a file')
    } else {
        Write-CardLog 'WARN' 'config.default_missing' 0 'default config missing; using defaults and env/CLI'
    }
    # 合并四层并做严格类型/格式/范围校验；json_loaded/config_file 回填到最终配置
    $cfg = ConvertTo-ValidatedConfig (Merge-CardLayers $Cli $null $jsonObj)
    $cfg['json_loaded'] = $loaded
    $cfg['config_file'] = $cfgPath
    # 先更新日志阈值再写 config.loaded，确保低级别配置生效后过滤行为一致
    $script:LogThreshold = $script:LogLevels[$cfg['log_level']]
    Write-CardLog 'INFO' 'config.loaded' 0 ('config loaded: mode=' + $cfg['mode'] + ' filter=' + $cfg['filter_name'] + ' consumer=' + $cfg['consumer_name'] + ' min_uptime=' + [string]$cfg['min_uptime'] + ' log_level=' + $cfg['log_level'])
    return $cfg
}
```
条件：见卡头前提；配置文件须位于调用方可读路径，显式指定的路径若是目录也按显式缺失拒绝（退出 1 `E_ARG`）；环境变量读取只限 `CSKF_*` 键。
检测/噪声：读取默认配置文件会产生文件读；`config.default_missing`/`config.unknown_field` 为 WARN 自产日志；不修改用户级或机器级环境变量，也不写配置文件。

### 5. 配置值校验、WQL 查询与带引号宿主命令行构造

本段把合并后的松散值转换为严格类型并做格式/范围校验（类型不符归 `E_VERIFY(3)`、格式或范围越界归 `E_ARG(1)`），然后提供两个纯构造函数：`New-UptimeFilterQuery` 原样生成清单行无上限 WQL，`Get-QuotedHostCommandLine` 把 `<HOST_EXE>` 解析成 PowerShell 当前位置对应的绝对路径、校验 `.exe` 后缀后加双引号作为 `CommandLineTemplate`。

```powershell
# wmi_subscription_persist.ps1 第 5/12 段：配置值校验、WQL 与命令行构造
# ConvertTo-ValidatedConfig：把 Merge-CardLayers 的原始值转为强类型配置；任何类型错误抛 E_VERIFY(3)，格式/范围错误抛 E_ARG(1)。
# 字符串字段拒绝非字符串类型（数组、对象、数字直接判类型错）；min_uptime 接受整数或可解析为整数的十进制字符串。
function ConvertTo-ValidatedConfig {
    param([hashtable]$Raw)
    # 字符串字段先查类型再查值；布尔值/对象/数组不能被 [string] 悄悄转换掩盖类型错误
    foreach ($field in @('mode', 'log_level', 'filter_name', 'consumer_name', 'host_exe')) {
        if ($Raw[$field] -isnot [string]) {
            throw (New-CardError $script:ExitVerify 'E_VERIFY' ($field + ' must be a string'))
        }
    }
    if ($script:ValidModes -notcontains $Raw['mode']) { throw (New-CardError $script:ExitArg 'E_ARG' 'mode must be selftest/plan/inspect/install/cleanup') }
    if (-not $script:LogLevels.ContainsKey($Raw['log_level'])) { throw (New-CardError $script:ExitArg 'E_ARG' 'log_level must be DEBUG/INFO/WARN/ERROR') }
    # Name 白名单排除空格、单引号与通配符，确保后续 -Filter "Name = '...'" 无注入风险
    foreach ($field in @('filter_name', 'consumer_name')) {
        if ($Raw[$field] -notmatch $script:NamePattern) {
            throw (New-CardError $script:ExitArg 'E_ARG' ($field + ' violates safe name pattern'))
        }
    }
    $hostExe = $Raw['host_exe']
    # 宿主路径允许空格，但禁内嵌双引号与换行控制符；长度按 D02 path 上限 260 约束
    if ([string]::IsNullOrWhiteSpace($hostExe) -or $hostExe.Length -gt 260 -or $hostExe.Contains('"') -or $hostExe -match '[\r\n]') {
        throw (New-CardError $script:ExitArg 'E_ARG' 'host_exe has invalid characters or length')
    }
    # min_uptime：JSON 整数(int/long)直接收；字符串必须纯十进制数字，拒绝 1.5/负数/科学计数法
    $mu = $Raw['min_uptime']
    if ($mu -is [int] -or $mu -is [long]) { $muInt = [int64]$mu }
    elseif ($mu -is [string] -and $mu -match '^\d+$') { $muInt = [int64]::Parse($mu, [Globalization.CultureInfo]::InvariantCulture) }
    else { throw (New-CardError $script:ExitVerify 'E_VERIFY' 'min_uptime must be an integer value') }
    if ($muInt -lt 1 -or $muInt -gt 86400) { throw (New-CardError $script:ExitArg 'E_ARG' 'min_uptime must be between 1 and 86400 seconds') }
    return @{
        config_file = [string]$Raw['config_file']; log_level = $Raw['log_level']; mode = $Raw['mode']
        filter_name = $Raw['filter_name']; consumer_name = $Raw['consumer_name']
        host_exe = $hostExe; min_uptime = [int]$muInt; overwrite = [bool]$Raw['overwrite']
    }
}

# New-UptimeFilterQuery：按清单行原样拼接 WQL；输入秒数 MinUptime（已校验），输出 WQL 字符串。
# 刻意不加 SystemUpTime 上界：与清单行一致，超阈值后每轮 WITHIN 60 轮询都会命中；Set-WmiInstance 设置 QueryLanguage='WQL'。
function New-UptimeFilterQuery {
    param([int]$MinUptime)
    # TargetInstance ISA 约束事件来源类，SystemUpTime 单位秒
    return "SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA 'Win32_PerfFormattedData_PerfOS_System' AND TargetInstance.SystemUpTime >= $MinUptime"
}

# Get-QuotedHostCommandLine：把 <HOST_EXE> 解析为绝对路径并加双引号生成 CommandLineTemplate；输出完整带引号字符串。
# MustExist=true 时要求文件存在（install 用）；plan/selftest 传 false 只验证路径与后缀格式。
# 失败分支：路径解析失败或后缀非 .exe 归 E_ARG(1)；文件不存在归 E_NOT_FOUND(1)。
function Get-QuotedHostCommandLine {
    param([string]$HostExe, [bool]$MustExist)
    try {
        # 用 PowerShell 会话路径解析器处理相对路径，避免与进程 CWD 不一致
        $full = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($HostExe)
    } catch {
        throw (New-CardError $script:ExitArg 'E_ARG' 'host_exe path cannot be resolved')
    }
    if ([string]::IsNullOrEmpty($full) -or -not $full.ToLowerInvariant().EndsWith('.exe')) {
        throw (New-CardError $script:ExitArg 'E_ARG' 'host_exe must end with .exe')
    }
    if ($MustExist -and -not (Test-Path -LiteralPath $full -PathType Leaf)) {
        throw (New-CardError $script:ExitArg 'E_NOT_FOUND' 'host_exe file does not exist')
    }
    # 外层固定包英文双引号：CommandLineTemplate 不含 ExecutablePath 时首个空白分隔 token 即模块路径
    return ('"' + $full + '"')
}
```
条件：本段不直接访问 WMI；`Get-QuotedHostCommandLine` 用 `$ExecutionContext.SessionState.Path` 解析路径，需在脚本正常会话上下文调用；`install` 模式传 `MustExist=$true`，要求 `<HOST_EXE>` 文件已存在于靶场磁盘。
检测/噪声：纯内存字符串与 `Test-Path` 文件存在性查询；`Test-Path` 可能产生本地文件访问审计，但不会创建订阅或触发宿主执行。无上界 WQL 一旦触发会在每次轮询命中时产生一次新的宿主进程创建事件（Sysmon 1 / 4688）。

### 6. `__RELPATH` 形态校验、HResult 错误映射与管理员判定

本段实现四项基础判定：`Test-InstanceRelPath` 在进入绑定创建前拦截空值、绝对路径与类名/格式错误的 `__RELPATH`；`Get-CardErrorFromCodes` 把十六进制错误码集合映射为 D02 退出码与短码（纯函数，便于自检）；`ConvertFrom-WmiException` 沿异常链收集 `HResult`/`ErrorCode` 后调用前者；`Test-IsAdministrator` 查询当前令牌是否属于本地 Administrators 组。

```powershell
# wmi_subscription_persist.ps1 第 6/12 段：__RELPATH 校验、HResult 映射与管理员判定
# Test-InstanceRelPath：检查字符串是否为指定类的相对 __RELPATH，形如 __EventFilter.Name="..."；返回布尔值，不访问 WMI。
# 拒绝：空串/空白、UNC 或机器前缀开头（含 \\ 或命名空间冒号）、类名不符、Name 值空或引号不闭合。
function Test-InstanceRelPath {
    param([string]$RelPath, [string]$ExpectedClass)
    if ([string]::IsNullOrWhiteSpace($RelPath)) { return $false }
    if ($RelPath.StartsWith('\\') -or $RelPath.Contains(':')) { return $false }
    # 构造精确类名前缀正则，避免 __EventFilter2 之类拼错类名蒙混过关
    $pattern = '^' + [regex]::Escape($ExpectedClass) + '\.Name="[^"\r\n]+"$'
    return ($RelPath -match $pattern)
}

# Get-CardErrorFromCodes：纯函数把候选十六进制错误码（不区分大小写与 0x 大小写）映射为受控错误；未识别归 E_INTERNAL(2)。
# 映射优先级：权限拒绝(4) > 引用对象未找到(1) > 路径/查询/参数校验失败(3) > 其他内部/提供程序错误(2)。
function Get-CardErrorFromCodes {
    param([string[]]$Codes, [string]$Stage)
    $norm = @($Codes | Where-Object { $_ } | ForEach-Object { ([string]$_).ToLowerInvariant() })
    if (@($norm | Where-Object { $_ -in @('0x80070005', '0x80041003') }).Count -gt 0) {
        return (New-CardError $script:ExitPerm 'E_PERM' ($Stage + ': access denied 0x80070005/0x80041003 (admin required)'))
    }
    if ($norm -contains '0x80041002') {
        return (New-CardError $script:ExitArg 'E_NOT_FOUND' ($Stage + ': 0x80041002 referenced WMI object not found (__RELPATH)'))
    }
    if (@($norm | Where-Object { $_ -in @('0x8004103a', '0x80041017', '0x80041018', '0x8004100e', '0x80041010', '0x80041005', '0x80041008') }).Count -gt 0) {
        return (New-CardError $script:ExitVerify 'E_VERIFY' ($Stage + ': invalid WQL query, object path, class or argument'))
    }
    return (New-CardError $script:ExitInternal 'E_INTERNAL' ($Stage + ': WMI call failed with unclassified provider/service error'))
}

# ConvertFrom-WmiException：把 PowerShell catch 收到的 ErrorRecord 分类为 CardError；自身抛出的 CardError 直接透传不改码。
# 输入 $ErrorRecord（对象）与阶段名 Stage；返回 New-CardError 产生的 pscustomobject，调用方用 throw 继续上抛。
function ConvertFrom-WmiException {
    param($ErrorRecord, [string]$Stage)
    # 优先检查 TargetObject：本脚本 throw 的 New-CardError pscustomobject 保存在这里
    $target = $ErrorRecord.TargetObject
    if ($target -is [pscustomobject] -and $target.PSObject.Properties.Name -contains 'Short' -and $target.PSObject.Properties.Name -contains 'Code') {
        return $target
    }
    $codes = @(); $ex = $ErrorRecord.Exception; $depth = 0
    # 最多沿 InnerException 走 8 层，防止循环引用；同时收集 HResult 与 ManagementException.ErrorCode
    while ($null -ne $ex -and $depth -lt 8) {
        if ($ex.PSObject.Properties['HResult'] -and $null -ne $ex.HResult) {
            $codes += ('0x{0:X8}' -f [uint32]([int64]$ex.HResult -band 0xFFFFFFFFL))
        }
        if ($ex.PSObject.Properties['ErrorCode'] -and $null -ne $ex.ErrorCode) {
            $codes += ('0x{0:X8}' -f [uint32]([int64]$ex.ErrorCode -band 0xFFFFFFFFL))
        }
        # 明确的 .NET 权限拒绝异常补入 0x80070005，覆盖非 HResult 包装场景
        if ($ex.GetType().Name -eq 'UnauthorizedAccessException') { $codes += '0x80070005' }
        $ex = $ex.InnerException; $depth++
    }
    # 只把阶段名传入 detail，不把完整异常消息（可能含本地路径堆栈）写入日志
    return (Get-CardErrorFromCodes $codes $Stage)
}

# Test-IsAdministrator：查询当前进程 Windows 令牌是否启用 Administrators 组成员身份；任何查询异常按非管理员处理返回 $false。
function Test-IsAdministrator {
    try {
        $id = [Security.Principal.WindowsIdentity]::GetCurrent()
        $principal = New-Object Security.Principal.WindowsPrincipal($id)
        return [bool]$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    } catch {
        return $false
    }
}
```
条件：见卡头前提；`ConvertFrom-WmiException` 只接受 PowerShell `catch` 上下文中的 `$_`（ErrorRecord）或等效对象；`Test-IsAdministrator` 仅做只读令牌查询，不触发 UAC 提权。
检测/噪声：本段纯本地内存与令牌检查，不产生 Sysmon 19/20/21；WMI 访问被拒本身在目标侧可能留下 WMI-Activity/Operational 失败记录（如 5858，取决于通道与版本），本脚本日志只输出归类后的短码。

### 7. cmdlet/管理员前置检查、WMI 查询辅助与只读核查 `inspect`

本段封装运行环境检查（确认 `*-Wmi*` cmdlet 存在、`install`/`cleanup` 确认管理员令牌）、按 Name 精确查询对象、按 `__RELPATH` 后缀匹配关联绑定（兼容 `.Filter`/`.Consumer` 带机器前缀或命名空间前缀的完整路径），以及只读 `inspect` 模式。`Get-MatchingBindings` 只处理传入的对象数组，不访问 WMI，因此也能在离线自检中用假对象验证匹配逻辑。

```powershell
# wmi_subscription_persist.ps1 第 7/12 段：前置检查、WMI 查询辅助与 inspect
# Assert-WmiCmdlets：检查 Windows PowerShell 5.1 的 *-Wmi* cmdlet 是否可用；缺失抛 E_VERIFY(3) 提示改用 powershell.exe 而非 pwsh。
# 输入 cmdlet 名字符串数组；无返回值。不绕过环境限制，也不尝试导入未知来源模块。
function Assert-WmiCmdlets {
    param([string[]]$Names)
    foreach ($cmd in $Names) {
        # 只查当前会话已注册命令；Get-Command 找不到时返回 $null
        $found = Get-Command -Name $cmd -CommandType Cmdlet -ErrorAction SilentlyContinue
        if ($null -eq $found) {
            throw (New-CardError $script:ExitVerify 'E_VERIFY' ($cmd + ' missing; run with Windows PowerShell 5.1 powershell.exe'))
        }
    }
}

# Assert-WriteAdmin：写操作前置门禁——确认 5.1 三个必需 cmdlet 存在且当前令牌属于本地 Administrators 组。
# 非管理员抛 E_PERM(4)，在进入 Set-WmiInstance/Remove-WmiObject 前失败，避免留下半套订阅对象。
function Assert-WriteAdmin {
    Assert-WmiCmdlets @('Get-WmiObject', 'Set-WmiInstance', 'Remove-WmiObject')
    if (-not (Test-IsAdministrator)) {
        throw (New-CardError $script:ExitPerm 'E_PERM' 'writing root/subscription requires local Administrators membership')
    }
}

# Get-NamedWmiObjects：在 root/subscription 按类名与 Name 精确查询实例；返回实例数组（调用方统一用 @(...) 接收）。
# Name 已通过白名单校验不含单引号，拼入 WQL -Filter 无注入风险；查询异常经 ConvertFrom-WmiException 归类上抛。
function Get-NamedWmiObjects {
    param([string]$ClassName, [string]$Name)
    $wqlFilter = "Name = '$Name'"
    try {
        $items = @(Get-WmiObject -Namespace $script:SubNamespace -Class $ClassName -Filter $wqlFilter -ErrorAction Stop)
        return $items
    } catch {
        throw (ConvertFrom-WmiException $_ ('query ' + $ClassName))
    }
}

# Get-MatchingBindings：纯函数，从绑定对象集合筛出 Filter 或 Consumer 引用指向任一给定 __RELPATH 的绑定。
# 兼容 .Filter/.Consumer 形如 \\HOST\root\subscription:__EventFilter.Name="..." 的绝对/带前缀文本，故用 OrdinalIgnoreCase EndsWith。
# 输入可能为 $null/空集合的 $Bindings 与相对路径列表 $RelPaths；返回匹配到的绑定数组。
function Get-MatchingBindings {
    param([object[]]$Bindings, [string[]]$RelPaths)
    $matched = @()
    foreach ($b in @($Bindings)) {
        if ($null -eq $b) { continue }
        $hit = $false
        foreach ($rel in @($RelPaths)) {
            if ([string]::IsNullOrEmpty($rel)) { continue }
            # 只比较后缀：Filter 属性和 Consumer 属性任一匹配都算命中该订阅相关绑定
            $fOk = ($null -ne $b.Filter -and $b.Filter.EndsWith($rel, [StringComparison]::OrdinalIgnoreCase))
            $cOk = ($null -ne $b.Consumer -and $b.Consumer.EndsWith($rel, [StringComparison]::OrdinalIgnoreCase))
            if ($fOk -or $cOk) { $hit = $true; break }
        }
        if ($hit) { $matched += $b }
    }
    return $matched
}

# Invoke-InspectMode：只读统计 root/subscription 三类对象总数，并按配置的 Name 回查本卡目标三元组详情。
# 不修改任何对象；部分系统非管理员也可读（能读不代表能写）。输出摘要到 stdout，统计写入 inspect.done 日志。
function Invoke-InspectMode {
    param([hashtable]$Cfg)
    Assert-WmiCmdlets @('Get-WmiObject')
    try {
        # 全量三类计数用于了解命名空间基线规模（正常机器也常有合法订阅）
        $allF = @(Get-WmiObject -Namespace $script:SubNamespace -Class '__EventFilter' -ErrorAction Stop)
        $allC = @(Get-WmiObject -Namespace $script:SubNamespace -Class 'CommandLineEventConsumer' -ErrorAction Stop)
        $allB = @(Get-WmiObject -Namespace $script:SubNamespace -Class '__FilterToConsumerBinding' -ErrorAction Stop)
    } catch {
        throw (ConvertFrom-WmiException $_ 'inspect.query_all')
    }
    # 按 Name 精确回查本卡指定名称；关联绑定通过 Filter/Consumer 的 __RELPATH 后缀双向匹配
    $fList = @(Get-NamedWmiObjects '__EventFilter' $Cfg['filter_name'])
    $cList = @(Get-NamedWmiObjects 'CommandLineEventConsumer' $Cfg['consumer_name'])
    $rels = @()
    foreach ($f in $fList) { $rels += [string]$f.__RELPATH }
    foreach ($c in $cList) { $rels += [string]$c.__RELPATH }
    $relB = @(Get-MatchingBindings $allB $rels)
    Write-Output ('inspect total: filters=' + $allF.Count + ' consumers=' + $allC.Count + ' bindings=' + $allB.Count)
    Write-Output ('inspect matched: filter=' + $fList.Count + ' consumer=' + $cList.Count + ' bindings=' + $relB.Count)
    foreach ($f in $fList) {
        Write-Output ('  filter Name=' + $f.Name + ' EventNamespace=' + $f.EventNamespace + ' Query=' + $f.Query)
    }
    foreach ($c in $cList) {
        Write-Output ('  consumer Name=' + $c.Name + ' CommandLineTemplate=' + $c.CommandLineTemplate)
    }
    foreach ($b in $relB) {
        Write-Output ('  binding Filter=' + $b.Filter + ' Consumer=' + $b.Consumer)
    }
    Write-CardLog 'INFO' 'inspect.done' 0 ('inspect completed: matched_f=' + $fList.Count + ' matched_c=' + $cList.Count + ' related_b=' + $relB.Count)
}
```
条件：见卡头前提；`inspect` 需能读取 `root/subscription` 及 5.1 `Get-WmiObject` cmdlet；本机只读枚举在本卡编写环境未执行，若目标命名空间 ACL 收紧导致读取被拒，按 `0x80070005`/`0x80041003` 退出 4。
检测/噪声：`inspect` 不创建/修改/删除订阅，因此不产生 Sysmon 19/20/21；但它会对 `root/subscription` 发出 WMI 查询，可能被 WMI-Activity 或 Tracing WMI Activity ETW 记录查询操作；输出中的 `Query`/`CommandLineTemplate` 是目标机现有配置内容，落到重定向文件后应按本地敏感日志处理并删除。

### 8. 调用链预览 `plan` 与三个 `Set-WmiInstance` 步骤函数

本段给出 `Invoke-PlanMode`（不连接 WMI、无需管理员，打印即将执行的三条 `Set-WmiInstance` 语句与清理顺序）以及严格对应清单行三步的独立函数：`New-LabFilterObject`（`__EventFilter`）、`New-LabConsumerObject`（`CommandLineEventConsumer`）与 `New-LabBindingObject`（`__FilterToConsumerBinding`，先验 `__RELPATH` 再绑定）。每个函数捕获本步异常并按本步阶段名归类。

```powershell
# wmi_subscription_persist.ps1 第 8/12 段：plan 预览与三个 Set-WmiInstance 步骤函数
# Invoke-PlanMode：把合并后的 Query 与带引号 CommandLineTemplate 渲染成可直接阅读的 PowerShell 命令文本。
# 不调用任何 WMI cmdlet、不检查管理员；输出到 stdout 供教学审阅或人工复制到已授权靶场会话。
function Invoke-PlanMode {
    param([hashtable]$Cfg)
    $query = New-UptimeFilterQuery ([int]$Cfg['min_uptime'])
    $cmdLine = Get-QuotedHostCommandLine ([string]$Cfg['host_exe']) $false
    # 模板中占位串由 Replace 替换：Query 内含单引号故外层用双引号；CommandLineTemplate 自带外层双引号故外层用单引号
    $tpl = @'
$Filter = Set-WmiInstance -Class __EventFilter -Namespace 'root/subscription' -Arguments @{ Name='__FNAME__'; EventNamespace='root/cimv2'; QueryLanguage='WQL'; Query="__Q__" }
$Consumer = Set-WmiInstance -Class CommandLineEventConsumer -Namespace 'root/subscription' -Arguments @{ Name='__CNAME__'; CommandLineTemplate='__CMD__' }
Set-WmiInstance -Class __FilterToConsumerBinding -Namespace 'root/subscription' -Arguments @{ Filter=$Filter.__RELPATH; Consumer=$Consumer.__RELPATH }
'@
    $rendered = $tpl.Replace('__FNAME__', [string]$Cfg['filter_name']).Replace('__CNAME__', [string]$Cfg['consumer_name']).Replace('__Q__', $query).Replace('__CMD__', $cmdLine)
    Write-Output 'plan (dry-run, nothing written to WMI):'
    foreach ($line in ($rendered -split "`r?`n")) { Write-Output $line }
    Write-Output ('cleanup order: Remove-WmiObject on __FilterToConsumerBinding -> CommandLineEventConsumer(Name=' + $Cfg['consumer_name'] + ') -> __EventFilter(Name=' + $Cfg['filter_name'] + ')')
    Write-CardLog 'INFO' 'plan.done' 0 'dry-run commands rendered; no WMI calls made'
}

# New-LabFilterObject：清单行第 1 步——在 root/subscription 创建/更新 __EventFilter；输入 Name 与 WQL Query，返回 ManagementObject。
# 失败分支：访问拒绝 0x80070005/0x80041003 归 E_PERM(4)；WQL 错误 0x80041017 归 E_VERIFY(3)。设置 QueryLanguage='WQL'。
function New-LabFilterObject {
    param([string]$FilterName, [string]$Query)
    # EventNamespace 使用清单行的 root/cimv2（WQL 监听目标命名空间），QueryLanguage 显式 WQL
    $props = @{ Name = $FilterName; EventNamespace = $script:EventNamespace; QueryLanguage = 'WQL'; Query = $Query }
    try {
        $obj = Set-WmiInstance -Class '__EventFilter' -Namespace $script:SubNamespace -Arguments $props -ErrorAction Stop
    } catch {
        throw (ConvertFrom-WmiException $_ 'filter.create')
    }
    Write-CardLog 'INFO' 'filter.created' 0 'step 1/3: __EventFilter Set-WmiInstance succeeded'
    return $obj
}

# New-LabConsumerObject：清单行第 2 步——创建/更新 CommandLineEventConsumer；输入 Name 与已加双引号的 CommandLineTemplate。
# 只传 Name 与 CommandLineTemplate（ExecutablePath 保持 NULL）；注册成功只代表字符串入库，宿主在事件触发时才被拉起。
function New-LabConsumerObject {
    param([string]$ConsumerName, [string]$CommandLine)
    # CommandLine 已由 Get-QuotedHostCommandLine 包双引号，路径含空格时 argv[0] 不会被截断
    $props = @{ Name = $ConsumerName; CommandLineTemplate = $CommandLine }
    try {
        $obj = Set-WmiInstance -Class 'CommandLineEventConsumer' -Namespace $script:SubNamespace -Arguments $props -ErrorAction Stop
    } catch {
        throw (ConvertFrom-WmiException $_ 'consumer.create')
    }
    Write-CardLog 'INFO' 'consumer.created' 0 'step 2/3: CommandLineEventConsumer Set-WmiInstance succeeded'
    return $obj
}

# New-LabBindingObject：清单行第 3 步——把 Filter 与 Consumer 的 __RELPATH 字符串传给 REF 属性创建绑定。
# 先用 Test-InstanceRelPath 本地拦截空值/绝对路径/错类名；若引用目标不存在则 WMI 返回 0x80041002，映射为 E_NOT_FOUND(1)。
function New-LabBindingObject {
    param([string]$FilterRel, [string]$ConsumerRel)
    # 本地格式校验与远端引用存在性校验分开：格式不对归 E_VERIFY(3)，远端找不到目标报 0x80041002 归 E_NOT_FOUND(1)
    if (-not (Test-InstanceRelPath $FilterRel '__EventFilter') -or -not (Test-InstanceRelPath $ConsumerRel 'CommandLineEventConsumer')) {
        throw (New-CardError $script:ExitVerify 'E_VERIFY' 'invalid __RELPATH format for Filter or Consumer binding')
    }
    # 不加双引号字符串包裹变量表达式：直接传裸 __RELPATH 字符串值，避免 "$Filter.__RELPATH" 插值坑
    $bindArgs = @{ Filter = $FilterRel; Consumer = $ConsumerRel }
    try {
        $obj = Set-WmiInstance -Class '__FilterToConsumerBinding' -Namespace $script:SubNamespace -Arguments $bindArgs -ErrorAction Stop
    } catch {
        throw (ConvertFrom-WmiException $_ 'binding.create')
    }
    Write-CardLog 'INFO' 'binding.created' 0 'step 3/3: __FilterToConsumerBinding Set-WmiInstance succeeded'
    return $obj
}
```
条件：本段仅 `Invoke-PlanMode` 可离线运行；`New-Lab*` 三个函数只能在 `install` 流程中经 `Assert-WriteAdmin` 后调用，且要求当前会话为 Windows PowerShell 5.1。
检测/噪声：`plan` 不触碰 WMI、无系统遥测；三个 `New-Lab*` 函数各对应一次真实 `Set-WmiInstance` 写操作——预期分别触发 Sysmon 19（WmiEventFilter，`Name` 与 `Query`）、20（WmiEventConsumer，`Type='Command Line'`、`Destination` 为带引号路径）与 21（WmiEventConsumerToFilter，关联 Filter 与 Consumer 路径），前提是 Sysmon 配置已包含 `WmiEvent` include 规则。

### 9. 三元组编排、回读校验与失败部分回滚 `install`

本段实现 `Invoke-InstallMode`：先检查管理员与宿主文件存在性、按 Name 查同名冲突（未加 `--overwrite` 直接退出 1），再依次调用第 8 段三步函数；三步完成后用 `Get-NamedWmiObjects` 和 `Get-MatchingBindings` 回读确认三对象及绑定确实就位。任一步失败时捕获并归类异常，在 `catch` 中按「绑定 → 消费者 → 过滤器」顺序回滚本次已创建的对象，随后把原始分类错误继续抛给主入口。`install` 本身不等待事件触发、不直接启动宿主。

```powershell
# wmi_subscription_persist.ps1 第 9/12 段：install 编排、回读校验与失败回滚
# Invoke-InstallMode：按清单行顺序建立三元组并回读验证；失败回滚本次新建项后重抛 CardError。
# 输入已校验配置 $Cfg；无返回值（成功即返回）；失败抛 Code 1/2/3/4 的受控错误对象，由 Invoke-CardMain 统一输出 fatal 与退出码。
function Invoke-InstallMode {
    param([hashtable]$Cfg)
    # 写权限与 cmdlet 前置门禁：非管理员直接退出 4，不尝试半提权写入
    Assert-WriteAdmin
    $hostExe = [string]$Cfg['host_exe']
    # install 强制要求宿主 PE 在磁盘存在（MustExist=$true），避免写入一个触发时必然失败的命令行
    $cmdLine = Get-QuotedHostCommandLine $hostExe $true
    $query = New-UptimeFilterQuery ([int]$Cfg['min_uptime'])

    # 查同名冲突：Set-WmiInstance 对相同 Name 是覆盖更新，未显式 --overwrite 时拒绝覆盖既有订阅
    $existF = @(Get-NamedWmiObjects '__EventFilter' ([string]$Cfg['filter_name']))
    $existC = @(Get-NamedWmiObjects 'CommandLineEventConsumer' ([string]$Cfg['consumer_name']))
    if (($existF.Count -gt 0 -or $existC.Count -gt 0) -and -not [bool]$Cfg['overwrite']) {
        Write-CardLog 'WARN' 'install.conflict' 1 'same-name filter or consumer already exists; use fresh lab names or --overwrite'
        throw (New-CardError $script:ExitArg 'E_ARG' 'target Name already exists in root/subscription')
    }

    # 记录本步实际创建的对象与相对路径，供失败时精确回滚，不误删同名既有对象（未 overwrite 时不会进入覆盖分支）
    $filter = $null; $consumer = $null; $createdFilter = $false; $createdConsumer = $false
    $fRel = ''; $cRel = ''
    try {
        # 步骤 1：__EventFilter；成功后记录 __RELPATH 与创建标记
        $filter = New-LabFilterObject ([string]$Cfg['filter_name']) $query
        $createdFilter = $true
        $fRel = [string]$filter.__RELPATH
        # 步骤 2：CommandLineEventConsumer（CommandLineTemplate 已带引号）
        $consumer = New-LabConsumerObject ([string]$Cfg['consumer_name']) $cmdLine
        $createdConsumer = $true
        $cRel = [string]$consumer.__RELPATH
        # 步骤 3：Filter 与 Consumer 均填上一步返回对象的 __RELPATH
        $null = New-LabBindingObject $fRel $cRel

        # 回读验证：不是只看 Set-WmiInstance 返回值，而是从 root/subscription 再查一次对象和绑定引用
        $verifyF = @(Get-NamedWmiObjects '__EventFilter' ([string]$Cfg['filter_name']))
        $verifyC = @(Get-NamedWmiObjects 'CommandLineEventConsumer' ([string]$Cfg['consumer_name']))
        $allB = @()
        try { $allB = @(Get-WmiObject -Namespace $script:SubNamespace -Class '__FilterToConsumerBinding' -ErrorAction Stop) }
        catch { throw (ConvertFrom-WmiException $_ 'install.verify_binding_query') }
        $verifyB = @(Get-MatchingBindings $allB @($fRel, $cRel))
        # 若绑定回读为 0 视为写入未生效（例如仓库提交后异常），抛 E_VERIFY 进入 catch 回滚
        if ($verifyF.Count -eq 0 -or $verifyC.Count -eq 0 -or $verifyB.Count -eq 0) {
            throw (New-CardError $script:ExitVerify 'E_VERIFY' 'read-back verification failed for filter/consumer/binding')
        }
        Write-Output ('install ok: filter=' + $Cfg['filter_name'] + ' consumer=' + $Cfg['consumer_name'] + ' bindings_verified=' + $verifyB.Count)
        Write-Output ('note: WmiPrvSE.exe launches host only when WQL matches; min_uptime=' + [string]$Cfg['min_uptime'] + ' has NO upper bound (repeat fires). Run --mode cleanup after observation.')
        Write-CardLog 'INFO' 'install.ok' 0 ('subscription triple verified: related_bindings=' + [string]$verifyB.Count)
        return
    } catch {
        # 统一把任意异常转换为 CardError；后续回滚失败不掩盖原始失败原因
        $classified = ConvertFrom-WmiException $_ 'install'
        $rollbackOk = $true
        # 回滚第一步：删指向本次 Filter 或 Consumer __RELPATH 的绑定；查询失败只记回滚失败标记继续尝试删对象
        try {
            $curB = @(Get-WmiObject -Namespace $script:SubNamespace -Class '__FilterToConsumerBinding' -ErrorAction Stop)
            $dropB = @(Get-MatchingBindings $curB @($fRel, $cRel))
            foreach ($b in $dropB) {
                try { $b | Remove-WmiObject -ErrorAction Stop }
                catch { $rollbackOk = $false }
            }
        } catch { $rollbackOk = $false }
        # 回滚第二步：只在本次确实新建了消费者时删除它
        if ($createdConsumer -and $null -ne $consumer) {
            try { $consumer | Remove-WmiObject -ErrorAction Stop }
            catch { $rollbackOk = $false }
        }
        # 回滚第三步：最后删本次新建的过滤器，保持「先解绑、后删实体」顺序
        if ($createdFilter -and $null -ne $filter) {
            try { $filter | Remove-WmiObject -ErrorAction Stop }
            catch { $rollbackOk = $false }
        }
        # 若使用了 --overwrite 覆盖了同名既有对象，回滚删除的是覆盖后的实例，旧属性需靠快照/备份恢复（见收尾说明）
        $rbMsg = 'install failed; partial rollback of this run attempted (rollback_ok=' + [string]$rollbackOk + ')'
        Write-CardLog 'WARN' 'install.rollback' [int]$classified.Code $rbMsg ($classified.Short + ': ' + $classified.Detail)
        throw $classified
    }
}
```
条件：见卡头前提；必须以 Windows PowerShell 5.1 管理员会话运行，`<HOST_EXE>` 须是已落盘的自备 `.exe`；靶场需已备份快照或接受 `--overwrite` 覆盖同名对象后的不可自动还原性。
检测/噪声：正常执行依次产生 Sysmon 19、20、21（配置开启时）与 WMI-Activity 操作记录；中途失败触发回滚时会额外产生绑定/消费者/过滤器的删除操作日志，甚至留下部分未删净对象的告警日志；触发成功前不产生 `WmiPrvSE.exe` 子进程事件。

### 10. 绑定→消费者→过滤器顺序清理与复验 `cleanup`

本段实现 `Invoke-CleanupMode`：先按 `<CONSUMER_NAME>` 与 `<FILTER_NAME>` 查出消费者和过滤器实例并收集各自 `__RELPATH`，再枚举 `__FilterToConsumerBinding` 找出引用这两个端点中任意一个的全部绑定。删除严格分三轮进行：**先删绑定**（解除触发关系）、**再删消费者**、**最后删过滤器**，每轮失败即按分类异常退出，不带着残留绑定继续删实体；全部删除后重新查询并复验为零。因 `<FILTER_NAME>`/`<CONSUMER_NAME>` 已禁通配符，不会误删全库对象。

```powershell
# wmi_subscription_persist.ps1 第 10/12 段：绑定优先清理与复验
# Invoke-CleanupMode：按 Name 定位目标对象，先删关联 __FilterToConsumerBinding，再删 CommandLineEventConsumer，最后删 __EventFilter。
# 输入已校验配置 $Cfg；无返回值；清理中任何一步 Remove-WmiObject 失败抛分类 CardError，复验仍有残留抛 E_VERIFY(3)。
function Invoke-CleanupMode {
    param([hashtable]$Cfg)
    # 清理同样需要管理员权限（写 root/subscription 的安全描述符）；非管理员直接 E_PERM(4)
    Assert-WriteAdmin
    # 按配置 Name 精确取回目标消费者与过滤器；数组包裹确保空/单个/多个结果都有 .Count
    $cList = @(Get-NamedWmiObjects 'CommandLineEventConsumer' ([string]$Cfg['consumer_name']))
    $fList = @(Get-NamedWmiObjects '__EventFilter' ([string]$Cfg['filter_name']))
    # 收集这些实例的全部 __RELPATH，既用于查绑定也用于最后复验绑定确实消失
    $relPaths = @()
    foreach ($c in $cList) { $relPaths += [string]$c.__RELPATH }
    foreach ($f in $fList) { $relPaths += [string]$f.__RELPATH }

    # 枚举命名空间内绑定，按 Filter/Consumer 引用后缀筛出与目标相关的绑定（等价于双向 REFERENCES OF 覆盖）
    $allB = @()
    try { $allB = @(Get-WmiObject -Namespace $script:SubNamespace -Class '__FilterToConsumerBinding' -ErrorAction Stop) }
    catch { throw (ConvertFrom-WmiException $_ 'cleanup.query_binding') }
    $bindList = @(Get-MatchingBindings $allB $relPaths)

    # 若三项皆空，直接报告无匹配，不发出任何删除请求（幂等清理）
    if ($bindList.Count -eq 0 -and $cList.Count -eq 0 -and $fList.Count -eq 0) {
        Write-Output 'cleanup ok: no matching filter, consumer or binding found (nothing changed)'
        Write-CardLog 'INFO' 'cleanup.ok' 0 'nothing to clean; namespace untouched'
        return
    }

    # 第一轮：先删全部关联绑定——绑定是订阅生效的关键（binding 文档:37 删绑定即停用注册），先断开可避免清理中再触发
    foreach ($b in $bindList) {
        try { $b | Remove-WmiObject -ErrorAction Stop }
        catch { throw (ConvertFrom-WmiException $_ 'cleanup.remove_binding') }
    }
    Write-CardLog 'INFO' 'binding.removed' 0 ('round 1/3 removed bindings=' + [string]$bindList.Count)

    # 第二轮：绑定已清，再删 CommandLineEventConsumer 实例；失败即停并保留剩余对象供排查
    foreach ($c in $cList) {
        try { $c | Remove-WmiObject -ErrorAction Stop }
        catch { throw (ConvertFrom-WmiException $_ 'cleanup.remove_consumer') }
    }
    Write-CardLog 'INFO' 'consumer.removed' 0 ('round 2/3 removed consumers=' + [string]$cList.Count)

    # 第三轮：最后删 __EventFilter，避免留下仍引用已删实体或孤立的绑定/消费者
    foreach ($f in $fList) {
        try { $f | Remove-WmiObject -ErrorAction Stop }
        catch { throw (ConvertFrom-WmiException $_ 'cleanup.remove_filter') }
    }
    Write-CardLog 'INFO' 'filter.removed' 0 ('round 3/3 removed filters=' + [string]$fList.Count)

    # 复验：重新按 Name 查过滤器与消费者，并按原 __RELPATH 后缀重查绑定，确认无残留
    $leftC = @(Get-NamedWmiObjects 'CommandLineEventConsumer' ([string]$Cfg['consumer_name']))
    $leftF = @(Get-NamedWmiObjects '__EventFilter' ([string]$Cfg['filter_name']))
    $remainB = @()
    try {
        $allBAfter = @(Get-WmiObject -Namespace $script:SubNamespace -Class '__FilterToConsumerBinding' -ErrorAction Stop)
        $remainB = @(Get-MatchingBindings $allBAfter $relPaths)
    } catch {
        throw (ConvertFrom-WmiException $_ 'cleanup.verify_binding')
    }
    if ($leftC.Count -gt 0 -or $leftF.Count -gt 0 -or $remainB.Count -gt 0) {
        throw (New-CardError $script:ExitVerify 'E_VERIFY' 'post-cleanup verification found leftover objects')
    }
    Write-Output ('cleanup ok: bindings_removed=' + $bindList.Count + ' consumers_removed=' + $cList.Count + ' filters_removed=' + $fList.Count)
    Write-CardLog 'INFO' 'cleanup.ok' 0 'all target subscription objects removed and verified absent'
}
```
条件：见卡头前提；需管理员 PowerShell 5.1；只删除与传入 `<FILTER_NAME>`/`<CONSUMER_NAME>` 精确匹配的实例及其绑定引用，若同名绑定还关联了第三方消费者（多对多）本函数只删被判定为「关联目标 Filter/Consumer」的绑定记录本身——多对多关系下务必先 `inspect` 看清绑定两端再执行。
检测/噪声：清理会在 `Remove-WmiObject` 成功时产生订阅对象删除/变更活动，WMI-Activity/Operational 或 Tracing WMI Activity 可记录删除操作；Sysmon 19/20/21 主要记录 `Created` 类注册活动（配置为 `Operation is Created` 时删除不一定产生同号告警），因此「清理时没看到 Sysmon 19/20/21」不能当作清理未发生的证据，须以在线 `inspect` 复验为准。

### 11. 离线自检断言与 `selftest` 场景

本段实现 `Assert-CardTrue`（失败抛 `E_VERIFY(3)`，不依赖 `assert`）与 `Invoke-SelfTest`：在纯内存中核对默认配置、四层优先级（命令行 > 环境 > JSON > 默认）、七类非法配置拒绝、命令行参数冲突拒绝、精确 WQL 文本与无上界语义、含空格路径的引号包裹、`__RELPATH` 正反例、`0x80070005`/`0x80041003`/`0x80041002` 等 HResult 与真实 `COMException` 到 `ErrorRecord` 的分类、CardError 透传，以及 `Get-MatchingBindings` 的引用匹配。全程**不连接 WMI、不要求管理员、不读写磁盘文件、不启动任何子进程**。

```powershell
# wmi_subscription_persist.ps1 第 11/12 段：离线自检断言与 selftest
# Assert-CardTrue：简单断言辅助；Condition 为 false 时抛 E_VERIFY(3) 并带场景标签，供 selftest 快速定位。
function Assert-CardTrue {
    param([bool]$Condition, [string]$Label)
    if (-not $Condition) { throw (New-CardError $script:ExitVerify 'E_VERIFY' ('selftest assertion failed: ' + $Label)) }
}

# Invoke-SelfTest：运行全部离线自检场景；成功打印摘要与末行 self-check ok 并记 selftest.ok 日志，失败抛 CardError 由主入口返回非零。
function Invoke-SelfTest {
    Write-CardLog 'INFO' 'config.loaded' 0 'selftest running offline assertions (no WMI access)'
    # 1. 默认值与类型转换：空三层输入得到靶场默认 filter/consumer/min_uptime=300
    $base = ConvertTo-ValidatedConfig (Merge-CardLayers @{} @{} @{})
    Assert-CardTrue ($base['filter_name'] -eq 'CSKF-Lab-WMIFilter') 'default filter name'
    Assert-CardTrue ($base['consumer_name'] -eq 'CSKF-Lab-WMIConsumer') 'default consumer name'
    Assert-CardTrue ($base['min_uptime'] -eq 300 -and $base['mode'] -eq 'selftest') 'default min_uptime/mode'

    # 2. 四层优先级：filter_name 命令行胜出；min_uptime 环境覆盖 JSON 后转 int；log_level 未被覆盖时取 JSON
    $jsonL = @{ filter_name = 'JsonFilter'; min_uptime = 100; log_level = 'WARN' }
    $envL = @{ CSKF_FILTER_NAME = 'EnvFilter'; CSKF_MIN_UPTIME = '200' }
    $cliL = @{ filter_name = 'CliFilter' }
    $prio = ConvertTo-ValidatedConfig (Merge-CardLayers $cliL $envL $jsonL)
    Assert-CardTrue ($prio['filter_name'] -eq 'CliFilter') 'CLI precedence over env/JSON'
    Assert-CardTrue ($prio['min_uptime'] -eq 200 -and $prio['log_level'] -eq 'WARN') 'env over JSON and int conversion'

    # 3. 非法配置逐项拒绝：通配符、单引号、越界秒数、非数字/小数字符串、非枚举级别/模式、内嵌双引号
    $badCases = @(
        @{ filter_name = '*' }, @{ consumer_name = "bad'name" },
        @{ min_uptime = 0 }, @{ min_uptime = 86401 },
        @{ min_uptime = 'abc' }, @{ min_uptime = 300.5 },
        @{ log_level = 'TRACE' }, @{ mode = 'bogus' },
        @{ host_exe = 'C:\lab\bad"name.exe' }
    )
    foreach ($over in $badCases) {
        $raw = Merge-CardLayers @{} @{} @{}
        foreach ($k in $over.Keys) { $raw[$k] = $over[$k] }
        $rejected = $false
        try { $null = ConvertTo-ValidatedConfig $raw } catch { $rejected = $true }
        Assert-CardTrue $rejected ('invalid config case must be rejected: ' + ($over.Keys -join ','))
    }
    # 非 .exe 后缀在宿主路径构造函数中被拒绝
    $batRejected = $false
    try { $null = Get-QuotedHostCommandLine 'C:\lab\tool.bat' $false } catch { $batRejected = $true }
    Assert-CardTrue $batRejected 'non-exe host suffix rejected'

    # 4. 命令行参数解析：合法覆盖生效；未知参数与 --selftest/--mode 冲突抛 E_ARG
    $parsed = Parse-CardArguments @('--mode', 'install', '--filter-name', 'LabF', '--min-uptime', '120')
    Assert-CardTrue ($parsed['mode'] -eq 'install' -and $parsed['min_uptime'] -eq '120') 'CLI parser valid values'
    $conflictRejected = $false
    try { $null = Parse-CardArguments @('--selftest', '--mode', 'cleanup') } catch { $conflictRejected = $true }
    Assert-CardTrue $conflictRejected 'selftest/mode conflict rejected'

    # 5. WQL 与命令行引号：Query 与清单行逐字一致且无上界；含空格路径被双引号完整包住
    $q240 = New-UptimeFilterQuery 240
    $expectQ = 'SELECT * FROM __InstanceModificationEvent WITHIN 60 WHERE TargetInstance ISA ''Win32_PerfFormattedData_PerfOS_System'' AND TargetInstance.SystemUpTime >= 240'
    Assert-CardTrue ($q240 -eq $expectQ) 'exact checklist WQL text'
    Assert-CardTrue (-not $q240.Contains('SystemUpTime <')) 'WQL has no upper bound as specified'
    $quoted = Get-QuotedHostCommandLine 'C:\lab demo\demo-host.exe' $false
    $expectCmd = '"' + 'C:\lab demo\demo-host.exe' + '"'
    Assert-CardTrue ($quoted -eq $expectCmd) 'space-containing path wrapped in double quotes'

    # 6. __RELPATH 正反例：正确类名与闭合 Name 通过；空 Name、未闭合引号、绝对路径、错类名拒绝
    $goodRel = '__EventFilter.Name="CSKF-Lab-WMIFilter"'
    Assert-CardTrue (Test-InstanceRelPath $goodRel '__EventFilter') 'valid __EventFilter __RELPATH'
    Assert-CardTrue (-not (Test-InstanceRelPath $goodRel 'CommandLineEventConsumer')) 'wrong class __RELPATH rejected'
    Assert-CardTrue (-not (Test-InstanceRelPath '__EventFilter.Name=""' '__EventFilter')) 'empty Name rejected'
    Assert-CardTrue (-not (Test-InstanceRelPath '__EventFilter.Name="open' '__EventFilter')) 'unclosed quote rejected'
    Assert-CardTrue (-not (Test-InstanceRelPath '\\LAB\root\subscription:__EventFilter.Name="X"' '__EventFilter')) 'absolute path rejected'

    # 7. HResult 纯映射：访问拒绝(4)、引用对象不存在(1)、查询/路径错(3)、未知提供程序错(2)
    Assert-CardTrue ((Get-CardErrorFromCodes @('0x80070005') 's').Short -eq 'E_PERM') '0x80070005 maps E_PERM'
    Assert-CardTrue ((Get-CardErrorFromCodes @('0X80041003') 's').Code -eq 4) '0x80041003 maps exit 4 case-insensitively'
    Assert-CardTrue ((Get-CardErrorFromCodes @('0x80041002') 's').Code -eq 1) '0x80041002 maps E_NOT_FOUND exit 1'
    Assert-CardTrue ((Get-CardErrorFromCodes @('0x8004103A') 's').Short -eq 'E_VERIFY') '0x8004103A maps E_VERIFY'
    Assert-CardTrue ((Get-CardErrorFromCodes @('0x80041004') 's').Code -eq 2) 'unknown provider code maps exit 2'

    # 8. 真实 ErrorRecord 包装测试：COMException 的 HResult 十进制 -2147221502 = 0x80041002；-2147221501 = 0x80041003
    $fromCom = $null
    try { throw [System.Runtime.InteropServices.COMException]::new('mock not found', -2147221502) }
    catch { $fromCom = ConvertFrom-WmiException $_ 'selftest.binding' }
    Assert-CardTrue ($fromCom.Code -eq 1 -and $fromCom.Short -eq 'E_NOT_FOUND') 'COMException 0x80041002 HResult extraction'
    try { throw [System.Runtime.InteropServices.COMException]::new('mock denied', -2147221501) }
    catch { $fromCom = ConvertFrom-WmiException $_ 'selftest.perm' }
    Assert-CardTrue ($fromCom.Code -eq 4 -and $fromCom.Short -eq 'E_PERM') 'COMException 0x80041003 HResult extraction'

    # 9. 已分类 CardError 经 throw/catch 后透传不丢码；绑定引用后缀匹配逻辑用假对象离线验证
    $passOk = $false
    try { throw (New-CardError 4 'E_PERM' 'selftest card error') }
    catch { $m = ConvertFrom-WmiException $_ 'selftest.pass'; $passOk = ($m.Code -eq 4 -and $m.Short -eq 'E_PERM') }
    Assert-CardTrue $passOk 'CardError TargetObject pass-through'
    $b1 = [pscustomobject]@{ Filter = ('\\LAB\root\subscription:' + $goodRel); Consumer = 'other' }
    $b2 = [pscustomobject]@{ Filter = '__EventFilter.Name="Other"'; Consumer = 'other' }
    $hits = @(Get-MatchingBindings @($b1, $b2) @($goodRel))
    Assert-CardTrue ($hits.Count -eq 1) 'binding Filter suffix matching'

    Write-CardLog 'INFO' 'selftest.ok' 0 'all offline WMI subscription teaching assertions passed'
    Write-Output 'selftest: config precedence/validation, CLI conflict, WQL text, quoting, __RELPATH checks ok'
    Write-Output 'selftest: 0x80070005/0x80041003 E_PERM(4), 0x80041002 E_NOT_FOUND(1) mappings and binding match ok'
    Write-Output 'self-check ok (offline only: no WMI calls, no admin needed, no files written)'
}
```
条件：在任意 Windows 主机（含未提权会话、未安装 Sysmon 的干净快照）均可用 Windows PowerShell 5.1 执行；不调用 `Set-WmiInstance`/`Get-WmiObject`/`Remove-WmiObject`，不访问 `root/subscription`。`Get-QuotedHostCommandLine` 用 `GetUnresolvedProviderPathFromPSPath` 解析路径字符串但不检查文件存在（`MustExist=$false`），因此测试用的 `C:\lab demo\demo-host.exe` 不必真实存在。
检测/噪声：纯内存断言与字符串计算，不产生 Sysmon 19/20/21、WmiPrvSE 子进程或网络连接；只有脚本进程自身的 PowerShell 启动（Sysmon 1 / 4688，命令行含 `--selftest`）与 `stderr` 日志输出。

### 12. 主入口模式分发、异常统一兜底与退出码返回

本段实现模式分发辅助 `Invoke-SelectedMode` 与总入口 `Invoke-CardMain`：`Invoke-CardMain` 先解析命令行（`--help` 直接输出帮助返回 0，不读配置不碰 WMI），再加载四层配置并调用 `Invoke-SelectedMode` 按 `mode` 分发到五个模式函数，正常路径统一返回退出码 `0`；任何异常在 `catch` 中经 `ConvertFrom-WmiException` 归一化为 `CardError`，向 `stderr` 写一条 `fatal` JSON Lines（含对应 `rc` 与 `E_*` 短码），把 `Code`（0–4）作为进程退出码交给末尾 `exit`。

```powershell
# wmi_subscription_persist.ps1 第 12/12 段：主入口分发与退出码返回
# Invoke-SelectedMode：按已校验的 $Cfg['mode'] 调用对应模式函数；未知模式兜底抛 E_ARG(1)。
# 输入已校验配置 $Cfg；无返回值；模式内部失败以 throw 形式向上传递给 Invoke-CardMain 的 catch。
function Invoke-SelectedMode {
    param([hashtable]$Cfg)
    $mode = [string]$Cfg['mode']
    switch ($mode) {
        # selftest 纯内存自检；plan 只打印预览文本；inspect 只读查询；install/cleanup 由各自函数先做管理员门禁
        'selftest' { Invoke-SelfTest; break }
        'plan'     { Invoke-PlanMode $Cfg; break }
        'inspect'  { Invoke-InspectMode $Cfg; break }
        'install'  { Invoke-InstallMode $Cfg; break }
        'cleanup'  { Invoke-CleanupMode $Cfg; break }
        default    { throw (New-CardError $script:ExitArg 'E_ARG' ('unsupported mode: ' + $mode)) }
    }
}

# Invoke-CardMain：脚本唯一业务入口；输入命令行参数数组，返回 D02 进程退出码（0–4），所有分支异常统一在此记 fatal。
function Invoke-CardMain {
    param([object[]]$Argv)
    try {
        # 参数解析错误在配置读取前发生，直接由下方 catch 归类为退出 1 并写 fatal
        $cli = Parse-CardArguments $Argv
        # --help 不加载配置、不访问环境变量与 WMI，立即返回 0
        if ($cli['help']) {
            Write-CardUsage
            return $script:ExitOK
        }
        # 合并 CLI > CSKF_* > JSON > 默认值并校验；该步内部已更新日志阈值并写 config.loaded
        $cfg = Merge-CardConfig $cli
        # 进入已分派模式；任一模式内部抛出的 CardError 或原始 WMI 异常都由下方 catch 统一捕获
        Invoke-SelectedMode $cfg
        return $script:ExitOK
    } catch {
        # ConvertFrom-WmiException 对已是 CardError 的异常透传（保留原退出码与短码），对原始异常提取 HResult 后归类
        $card = ConvertFrom-WmiException $_ 'runtime'
        $rc = [int]$card.Code
        # 确保越界码不会逃逸（理论只可能是 0–4，但兜底把非 1..4 非 0 收敛到 E_INTERNAL 2）
        if ($rc -lt 0 -or $rc -gt 4) { $rc = $script:ExitInternal }
        # fatal 日志的 rc 与进程退出码一致（D02 第 4、5 节），err 为「短码: 原因」；msg 不含换行与堆栈
        Write-CardLog 'ERROR' 'fatal' $rc ('aborted: ' + [string]$card.Short) ([string]$card.Short + ': ' + [string]$card.Detail)
        return $rc
    }
}

# 脚本唯一调用点：所有函数已在上方定义完毕，exit 把 0–4 退出码透传给 powershell.exe 调用方。
# 注意：此处用脚本自动变量 $args 原样交给解析器，不依赖顶层 param() 绑定。
exit (Invoke-CardMain $args)
```
条件：见卡头前提；脚本须以 `powershell.exe -NoProfile -File wmi_subscription_persist.ps1 ...` 方式运行以获得真实进程退出码（在交互式会话内直接 dot-source 会因末尾 `exit` 关闭宿主会话，故不建议 dot-source）。
检测/噪声：分发本身只读配置与写 `stderr` 日志；各分支的遥测见对应段落。非零退出码（1/2/3/4）说明对应阶段失败或拒绝，脚本不会把失败吞成退出码 0；若 `install` 报错后清理回滚，仍应以 `--mode inspect` 再核对一次 `root/subscription` 实际残留。

## 预期行为与失败分支

正常流程分两个阶段：**配置阶段**与**触发阶段**。`install` 成功只完成配置阶段——在 `root/subscription` 写入 `__EventFilter`、`CommandLineEventConsumer` 与 `__FilterToConsumerBinding` 三个对象并回读确认，随即退出 0，**不会当场拉起 `<HOST_EXE>`**。触发阶段由常驻 Winmgmt 服务按 `WITHIN 60` 轮询 `root/cimv2` 的性能实例：若当前 `SystemUpTime` 已大于等于 `<MIN_UPTIME>`（含重启前已运行较久或重启后达到阈值），下一轮轮询命中后由 `WmiPrvSE.exe` 以 LocalSystem/session 0 `CreateProcess` 启动 `CommandLineTemplate`（本卡脚本已加双引号的 `<HOST_EXE>` 绝对路径）。由于清单行 WQL **无上界**，超过阈值后每约 60 秒一轮的轮询都可能再次触发，清理前可能已出现多个宿主实例。

`--selftest`（默认无参模式）在离线内存中断言全部配置、WQL、引号、`__RELPATH` 与 HResult 映射规则，预期 `stdout` 末行为 `self-check ok (offline only: no WMI calls, no admin needed, no files written)`、退出码 `0`。在 Windows PowerShell 5.1 下的预期输出形态（静态推导，未实机运行）：

```text
selftest: config precedence/validation, CLI conflict, WQL text, quoting, __RELPATH checks ok
selftest: 0x80070005/0x80041003 E_PERM(4), 0x80041002 E_NOT_FOUND(1) mappings and binding match ok
self-check ok (offline only: no WMI calls, no admin needed, no files written)
```

| 场景 | 预期行为与结果 | 退出码 | 短码 / 关键日志或错误码 |
| --- | --- | --- | --- |
| `--help` | 只打印用法文本，不读 `cskf.json`、不读 `CSKF_*`、不查 WMI | 0 | `E_OK`，无日志 |
| 默认或 `--mode selftest` | 离线内存断言全部通过，打印 2 行摘要加 `self-check ok...`；不改 WMI、不查管理员 | 0 | `E_OK`（`selftest.ok`）；断言失败为退出 3 `E_VERIFY` |
| `--mode plan` | 打印三条 `Set-WmiInstance` 命令文本与清理顺序；Query 外层双引号、`CommandLineTemplate` 内层双引号外层单引号；不连接 WMI、不要求宿主存在 | 0 | `E_OK`（`plan.done`） |
| `--mode inspect`（无同名项） | 打印命名空间三类对象总数，`matched: filter=0 consumer=0 bindings=0`；有同名项则列出其 `Query`、`CommandLineTemplate` 与关联绑定 | 0 | `E_OK`（`inspect.done`）；ACL 拒绝读时退出 4 `E_PERM` |
| `--mode install`（正常且未触发） | 依次建 Filter、Consumer（`CommandLineTemplate` 为带引号宿主绝对路径）、Binding（Filter/Consumer 取 `__RELPATH`），回读三者齐在 | 0 | `E_OK`（`filter.created`/`consumer.created`/`binding.created`/`install.ok`）；预期随后有 Sysmon 19/20/21（若配置开启） |
| `--mode install` 后触发 | 下一轮 `WITHIN 60` 轮询条件满足时由 `WmiPrvSE.exe` 拉起宿主（LocalSystem、session 0）；当前 uptime 已超阈值时约 1 分钟内即可触发，不必重启；无上界导致后续轮询可重复触发 | —（宿主独立运行） | 宿主产生 Sysmon 1 / 4688，父进程为 `WmiPrvSE.exe`；脚本早已退出 0 |
| 非管理员执行 `install`/`cleanup` | 前置 `Test-IsAdministrator` 失败即中止，未发出写请求；若绕过前置或 ACL 在调用中拒绝（如自定义命名空间 ACL），`Set-WmiInstance`/`Remove-WmiObject` 抛访问拒绝同样被归类 | 4 | `E_PERM`（`fatal`；原始码常为 `0x80070005` 或 `0x80041003`） |
| `<HOST_EXE>` 文件不存在或非 `.exe`（`install`） | 在创建任何对象前拒绝；非 `.exe` 为格式 `E_ARG`、不存在为 `E_NOT_FOUND` | 1 | `E_ARG` / `E_NOT_FOUND`（`fatal`） |
| `CommandLineTemplate` 路径含空格但未加引号（手工命令） | **注册时 `Set-WmiInstance` 通常仍成功**（WMI 只存字符串），Sysmon 20 照记；触发时 `CreateProcess` 把第一个空白分隔 token 当模块名，如 `C:\lab demo\host.exe` 被截成 `C:\lab`，宿主不启动或报错。本卡脚本始终加引号消除该坑 | 脚本 0 / 手工触发失败 | 注册阶段无错误码；触发失败看进程审计缺失、WMI 投递失败事件/`__ConsumerFailureEvent`（视配置）而非 Sysmon 19/20/21 |
| 绑定 `__RELPATH` 拼错（手工写错 Name 值、类名、漏 `.Name=`） | 绑定步骤失败报 `0x80041002`（`WBEM_E_NOT_FOUND`）或对象路径错误 `0x8004103a`；脚本路径下 `catch` 自动回滚本次已建 Filter/Consumer（回滚结果看 `install.rollback` 日志） | `0x80041002`→1；`0x8004103a`→3 | `E_NOT_FOUND` 或 `E_VERIFY`（`install.rollback` + `fatal`） |
| 手工把 `Filter` 写成 `"$Filter.__RELPATH"` 或传 `$null` | 前者展开成错误类型路径字符串、后者为空引用，WMI 无法解析到已建 Filter，绑定失败（常见 `0x80041002` 或无效参数） | 1 或 3 | `E_NOT_FOUND` / `E_VERIFY` |
| 同名 Filter/Consumer 已存在且未加 `--overwrite` | 冲突检查拦截，不覆盖原对象属性，不写任何新对象 | 1 | `E_ARG`（`install.conflict` + `fatal`） |
| WQL 语法非法 / 命名空间写错 | `Set-WmiInstance` 返回 `0x80041017`（`WBEM_E_INVALID_QUERY`）或 `0x8004100e`（`WBEM_E_INVALID_NAMESPACE`），进入回滚 | 3 | `E_VERIFY`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或 JSON 非法/类型错 | 文件不存在退出 1 `E_ARG`；JSON 语法/编码/重复键/超 1 MiB 退出 3 `E_JSON`；字段类型非字符串/非整数退出 3 `E_VERIFY` | 1 或 3 | `E_ARG` / `E_JSON` / `E_VERIFY`（`fatal`） |
| `--mode cleanup` | 先删匹配 Filter 或 Consumer `__RELPATH` 的全部绑定，再删 `<CONSUMER_NAME>` 消费者，最后删 `<FILTER_NAME>` 过滤器；复验三者均为 0 | 0 | `E_OK`（`binding.removed`/`consumer.removed`/`filter.removed`/`cleanup.ok`）；中途失败非零并保留未删项 |
| 已触发的宿主仍在运行 | `cleanup` 只删订阅对象，**不终止已启动的 `<HOST_EXE>`**；已运行进程继续存活直至退出或被结束，但因绑定已删，后续轮询不再新拉起 | —（0） | 须按收尾步骤结束自备宿主进程或回滚快照 |

## 对应检测观测

本卡检测观测链已核对并链接库内检测资料：主映射见 [Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) **第 2.5 节「WMI 永久事件订阅」**（含观测点、证据类别、盲区与 Sigma 规则方向）与 [机制与源码拆解.md](../../../../检测响应/持久化与启动链/Windows启动链全景/机制与源码拆解.md) **第 6.2 节与第 7 节触发时机表**；逐段说明见 [WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md) 与 [WMI永久事件订阅与COM类注册.md](../../../../检测响应/持久化与启动链/Windows启动链全景/拆解注释/WMI永久事件订阅与COM类注册.md)。**本卡只做文档核对，未实机采集下述事件**，字段名随 Sysmon schema / 事件 manifest 版本变化时以目标机为准；库内未收录的专用 Sigma/Sysmon 规则名与告警阈值**写卡时回填**。

- **Sysmon 19（WmiEventFilter / `WmiEventFilter activity detected`）**：注册 `__EventFilter` 时记录。官方说明其记录命名空间、过滤器名与过滤器表达式（[Sysmon 可读原文](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md) Event ID 19 节）；对应字段关注 `Operation`（本卡创建为 `Created`）、`User`（创建者账户，注意权限提升后的上下文）、`EventNamespace`（本卡为 `root/cimv2`，部分工具或版本显示为 `root\cimv2`）、`Name`（`<FILTER_NAME>`）、`Query`（完整 WQL，含 `__InstanceModificationEvent`、`WITHIN 60`、`Win32_PerfFormattedData_PerfOS_System`、`SystemUpTime >= ...`）。启用前提：已安装 Sysmon 且生效配置启用 `<WmiEvent onmatch="include">` 规则（库内 [include_wmi_create.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/19_20_21_wmi_event/include_wmi_create.xml) 明确匹配 `Operation` 为 `Created` 并标注 `technique_id=T1546.003`）；精简配置未包含或被排除规则过滤时**没有 19 事件**。
- **Sysmon 20（WmiEventConsumer / `WmiEventConsumer activity detected`）**：注册消费者时记录消费者名称与目的。本卡为 `CommandLineEventConsumer`，重点关注 `Operation`=`Created`、`Name`（`<CONSUMER_NAME>`）、`Type`（`Command Line` 类型）与 `Destination`（对应 `CommandLineTemplate`，可见宿主路径及外层双引号），以及 `User`。防御要点：其他消费者类型（如 `ActiveScriptEventConsumer` 的脚本内容、`LogFileEventConsumer` 等）也产生 20 事件，不能只按事件号过滤掉非 Command Line 的记录。
- **Sysmon 21（WmiEventConsumerToFilter / `WmiEventConsumerToFilter activity detected`）**：消费者绑定到过滤器时记录，官方说明记录消费者名称与过滤器路径；对应字段 `Consumer`（消费者名）与 `Filter`（过滤器相对路径，形如 `__EventFilter.Name="..."`）。把同一时刻窗口（毫秒至秒级）内的 **19 → 20 → 21** 三条事件按名称/`__RELPATH` 拼起来，正好还原本卡的三步创建顺序与绑定两端；三条中缺 21 而只有 19/20，说明只有孤立对象、绑定失败或漏采。
- **Sysmon 1（ProcessCreate）**：
  - **配置阶段**：操作者 PowerShell 启动脚本或命令（`Image` 为 `powershell.exe`，`CommandLine` 可见脚本名或 `Set-WmiInstance`/`__EventFilter` 关键字；通过脚本文件执行时命令行只有脚本路径，WMI 写操作内容要看 19/20/21 或 4104 脚本块日志）。父进程可能是 `explorer.exe`、终端宿主或远程执行器，用于回溯配置来源。
  - **触发阶段**：`<HOST_EXE>` 由 `WmiPrvSE.exe` 拉起——`ParentImage` 为 `...\WmiPrvSE.exe`（注意全名含路径），`Image` 为 `<HOST_EXE>` 绝对路径，`CommandLine` 带双引号模板，`User`/`Integrity` 呈 LocalSystem（SYSTEM 高完整性）特征，且普通用户会话桌面不可见。`WmiPrvSE.exe` 自身的父进程（常为 `svchost.exe` 加特定 `-k` 参数）可作为上下文佐证。字段定义见 Sysmon 官方说明 Event ID 1 节；同类 Security 审计为 **Security 4688**（需开启 Audit Process Creation，命令行需另开「Include command line in process creation events」才有 `Process Command Line`，否则命令行为空），重点字段 `New Process Name`、`Creator Process Name`、`Process Command Line`。
- **Sysmon 7（ImageLoad）**：观察**宿主被触发运行后加载的 DLL**，而不是订阅注册本身。官方手册明确 Sysmon 7 **默认关闭**（需 `-l` 选项或 `<ImageLoad>` 配置开启，且全量采集日志量大），字段关注 `Image`（加载者，即宿主进程）、`ImageLoaded`（被加载模块路径）、`Hashes`、`Signed`、`Signature`、`SignatureStatus`（签名字段异步生成，加载后文件被删时 `imphash`/签名校验状态也可能异常，见 [宿主清单与触发点.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md) 与 [Sysmon 可读原文](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md) Event ID 7 节）。若自备演示宿主只加载 `System32` 常规微软签名 DLL，事件噪声大且多为正常；检测价值在于 `ImageLoaded` 落在用户可写目录（如 `%TEMP%`、自建实验目录）或签名不匹配/未签 DLL 与 `WmiPrvSE.exe` 子进程链同时出现。
- **WMI-Activity 与 System / Security 日志**：
  - `Microsoft-Windows-WMI-Activity/Operational`：库内 [持久化组合.md](../../../../检测响应/免杀与终端规避/命令卡/免杀命令卡/持久化组合.md) 第 37、49 行指出关注 **5861/5858**；该通道需确认已启用，具体事件体字段未在库内归档原文中逐字收录（[检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 标注为预期推理/未实测日志体），落地字段与事件模板以目标机 `wevtutil` manifest 为准；底层还有 Tracing WMI Activity ETW 记录绑定后的事件交付（binding-an-event-filter-with-a-logical-consumer.md:55）。
  - **System 日志来源 `WinMgmt`、事件 ID 10（Error）**：官方文档明确只在**永久事件消费者的查询失败**时产生（receiving-events-at-all-times.md:57）；正常创建、正常触发**不会**产生 ID 10，ID 10 出现也不能单独定性为恶意。触发投递/消费失败面还可关注 `__ConsumerFailureEvent`、`__EventDroppedEvent`（monitoring-and-responding-to-events-with-standard-consumers.md:146–149，需相应事件订阅才能看到）。
  - **Security 4662**：库内已归档 Sigma 规则 [win_security_wmi_persistence.yml](../../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_wmi_persistence.yml)（标题 `WMI Persistence - Security`，`logsource.service: security`，检测 `EventID: 4662` 且 `ObjectType: 'WMI Namespace'` 且 `ObjectName` 含 `subscription`，标签含 `attack.persistence`、`attack.privilege-escalation`、`attack.t1546.003`，级别 `medium`）。它依赖对象访问审计/SACL 事先启用——默认策略未对 WMI 命名空间配置 SACL 时不会有 4662，且 `selection` 较宽（任何命中 subscription 命名空间访问的 4662），需结合其他字段过滤误报。PowerShell 侧还可辅助查看 Script Block Logging（**4104**）与 Module Logging，启用后能看到 `Set-WmiInstance` 的完整调用参数与脚本原文。
- **WMI 仓库在线枚举、离线取证与 `CreatorSID`**：在线排查命令示例 `Get-WmiObject -Namespace root/subscription -Class __EventFilter`、`-Class CommandLineEventConsumer`、`-Class __FilterToConsumerBinding`（本卡 `--mode inspect` 即封装只读查询），或 `REFERENCES OF {__EventFilter.Name="..."} WHERE ResultClass = __FilterToConsumerBinding`（Atomic Red Team 清理段同款查询）。离线取证从 WMI 仓库 `%SystemRoot%\System32\wbem\Repository\OBJECTS.DATA` 提取残留对象文本（见 [Windows取证痕迹手册 README](../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md) 与上述 T1546.003 片段），但仓库文件含历史残留/删除未压缩痕迹，**离线字符串命中不等于当前生效订阅**，必须与在线查询交叉。核对 `CreatorSID`：管理员创建的订阅常用本地 Administrators 组 SID `S-1-5-32-544`（16 字节序列 `{1,2,0,0,0,0,0,5,32,0,0,0,32,2,0,0}`，binding 文档:182），三实例应一致。若 Sysmon 全被绕过或未安装，订阅依然写进仓库并在条件满足时触发——不能只凭「无 Sysmon 19/20/21」排除。
- **ATT&CK 映射、误报面与基线**：
  - 技术编号：**T1546.003 — Event Triggered Execution: Windows Management Instrumentation Event Subscription**（Persistence 与 Privilege Escalation 战术，<https://attack.mitre.org/techniques/T1546/003/>）。库内 [include_wmi_create.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/19_20_21_wmi_event/include_wmi_create.xml) 第 5 行、`win_security_wmi_persistence.yml` 第 17 行、`T1546.003.yaml` 第 1 行均核对为 `T1546.003`。与 [T1546.015 COM 劫持](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md) 区分：后者写 `HKCU\...\CLSID` 注册表，不走 19/20/21。
  - 误报面：SCCM/SCOM 等企业运维、监控告警与资产软件也会合法创建 `__EventFilter` 与命令行/脚本消费者（`CommandLineEventConsumer` 官方文档本身就是正常运行程序的机制）。良性基线常见系统自带或软件安装时一次性建立的对象；高危线索组合是：**`Type='Command Line'` / `CommandLineTemplate` 指向用户可写或临时目录二进制或带编码参数的解释器 + `Query` 使用 `SystemUpTime` 轮询窗口 + 非运维基线的新建 Name（或仿冒系统名）+ 创建进程非常见管理工具 + `WmiPrvSE.exe` 随后在 session 0 拉起该路径**。19/20/21 中 `User` 字段、创建时间、哈希（Sysmon 1 `Hashes`）与 WMI 对象 `CreatorSID` 一起用于排除已知运维基线。库内 Sigma 快照仅收录了上述 Security 4662 规则，未收录对应 19/20/21 或 `WmiPrvSE.exe` 子进程的专用 Sigma 规则正文，具体规则名、严重级别与阈值**写卡时回填**；Sysmon 配置与规则资源见 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[模块化 Sysmon 配置说明](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)、[Sigma规则 README](../../../../检测响应/Sigma规则/README.md)、[Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md)、[Windows审计证据 README](../../../../检测响应/Windows审计证据/README.md)。
  - Sysmon 版本注意：库内归档官方手册为 Sysmon v15.31（2026-12-15 发布，示例 schema 4.82，页面列出当前支持范围为 Windows 11+/Server 2019+）；在 Windows 10 靶场部署时应选用仍支持 Windows 10 的 Sysmon 发行版本，19/20/21 事件机制本身早于该版本已存在，但具体 schema 字段以所用二进制版本 manifest 为准。

## 清理与回滚

本卡在编写环境**未写入任何 WMI 对象、未创建文件或进程**；以下清理步骤针对在隔离虚拟机实际运行 `install` 后的恢复。最干净、最推荐的最终回滚方式始终是**回滚实验前拍摄的虚拟机快照**。

- **首选：用本卡脚本清理订阅三元组**。在 Windows PowerShell 5.1 管理员会话、与 `install` 时相同的 `<FILTER_NAME>`、`<CONSUMER_NAME>` 配置下执行 `--mode cleanup`（或通过 `--filter-name`/`--consumer-name`/`--config` 传入原值）。脚本先删匹配这两个端点 `__RELPATH` 的全部 `__FilterToConsumerBinding`，再 `Remove-WmiObject` 删消费者与过滤器，最后复验均为 0，退出 0 表示清理完成。清理后立即复验只读查询：

  ```powershell
  Get-WmiObject -Namespace root/subscription -Class __EventFilter -Filter "Name = '<FILTER_NAME>'"
  Get-WmiObject -Namespace root/subscription -Class CommandLineEventConsumer -Filter "Name = '<CONSUMER_NAME>'"
  Get-WmiObject -Namespace root/subscription -Class __FilterToConsumerBinding
  ```
  前两条查询应无输出；第三条人工核对其中不再有指向本测试 Filter/Consumer 的残留绑定（注意别把系统或其他实验的绑定误删）。
- **手工等价清理（脚本不可用时）**：与 Atomic Red Team 清理段（`T1546.003.yaml` 第 35–40 行）同构——先取消费者与过滤器对象，用 `REFERENCES OF {$consumer.__RELPATH} WHERE ResultClass = __FilterToConsumerBinding`（若 Filter 上还有绑定也应按 Filter 查一次）找出绑定并 `Remove-WmiObject`，然后依次对消费者、过滤器 `Remove-WmiObject`。**顺序必须是绑定 → 消费者 → 过滤器**：若先删过滤器而绑定残留，会留下引用已不存在对象的孤立绑定，且多对多场景下同一消费者可能仍通过别的绑定继续被触发。PowerSploit `Persistence.psm1` 第 574–576 行的清理示例若只按消费者过滤器查询删除而未覆盖全部多对多绑定，也可能漏掉共享 Filter 的其他绑定，教学时应以引用枚举为准。
- **处理已触发的 `<HOST_EXE>` 进程**：因为本卡 WQL 只有 `SystemUpTime >= <MIN_UPTIME>` 下界，在 `cleanup` 完成前可能已经拉起了一个或多个宿主实例；删除订阅对象**不会杀掉这些已运行进程**。在靶场用 `Get-CimInstance Win32_Process -Filter "Name = '<宿主文件名>.exe'"` 核对 `ExecutablePath` 与 `CommandLine` 确认全部是本实验自备路径后，只对这些 PID 执行 `Stop-Process -Id <PID>`（或在 LocalSystem/session 0 场景从管理员 PowerShell 执行）；不要按模糊名称杀系统进程。执行完再观察两个轮询周期（约 120 秒）确认不再出现新实例（不再出现新的 Sysmon 1 / 4688 且 `ParentImage` 为 `WmiPrvSE.exe` 的记录）。
- **覆盖、部分失败与离线残留的回滚**：`--overwrite` 覆盖了同名既有对象后，本卡回滚只能删除当前对象，**不能自动恢复原 `Query`/`CommandLineTemplate` 等属性**；若实验前未备份，只能用事先导出的配置恢复（如备份时的对象属性记录或 MOF 导出）或回滚虚拟机快照。若 `install` 中途失败且 `install.rollback` 日志显示 `rollback_ok=False`，先跑 `--mode inspect` 找出残留的 Filter/Consumer 名称与相关绑定 `Filter`/`Consumer` 路径，再按上面顺序手工删除并复查 `REFERENCES OF`。
- **测试文件、环境变量与遥测配置恢复**：删除靶场临时目录中的 `wmi_subscription_persist.ps1` 副本、临时 `cskf.json`、`verify.jsonl` 等 `stderr` 日志以及自备演示宿主的编译产物/测试目录（仓库内只保留本卡 Markdown，不提交 exe/日志/配置）。清除当前会话临时环境变量（PowerShell：`Get-ChildItem Env:CSKF_*` 核对后 `Remove-Item Env:CSKF_FILTER_NAME, Env:CSKF_CONSUMER_NAME, Env:CSKF_HOST_EXE, Env:CSKF_MIN_UPTIME, Env:CSKF_CONFIG, Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`，并复验 `Get-ChildItem Env:CSKF_*` 为空；Bash 用 `unset`）。若为采集临时修改了 Sysmon 配置或 SACL，用事先备份的 `sysmon -c <备份.xml>` 恢复原配置，关闭临时开启的 Audit Object Access / SACL 或 WMI-Activity 调试配置；导出的 `.evtx` 副本若含真实用户名/路径须脱敏后处理，不提交入库。最后再次运行只读 `--mode inspect` 或回滚快照确认系统回到基线。

## 来源与许可

### 库内文件与归档原文

- 契约与协作约定：[数据契约](../../../../../项目文档/数据契约.md)「代码卡」、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码与短码、第 7.1 节分段与注释规则）、[写作规范](../../../../../项目文档/写作规范.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-233 需求行；按任务要求本次只写本卡文件，未修改 README、清单或 git 状态）。
- 库内机制注释与检测映射：[WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md)、[Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md)（第 2.5、6 节）、[Windows启动链全景/机制与源码拆解.md](../../../../检测响应/持久化与启动链/Windows启动链全景/机制与源码拆解.md)（第 6.2、7 节与误解 5/9 条）、[WMI永久事件订阅与COM类注册.md](../../../../检测响应/持久化与启动链/Windows启动链全景/拆解注释/WMI永久事件订阅与COM类注册.md)（第 1–7、9 节）、[持久化组合.md](../../../../检测响应/免杀与终端规避/命令卡/免杀命令卡/持久化组合.md)（WMI 只读查询非提权可读、`Set-WmiInstance` 三步与先绑定后实体清理、WMI-Activity 5861/5858 线索）。
- 归档 MicrosoftDocs/win32 原文（提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，CC BY 4.0）：[receiving-events-at-all-times.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/receiving-events-at-all-times.md)（第 12–24、55–61 行）、[--eventfilter.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/--eventfilter.md)（34–42、66、119、132、145 行）、[--filtertoconsumerbinding.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/--filtertoconsumerbinding.md)（35–44、193 行）、[binding-an-event-filter-with-a-logical-consumer.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/binding-an-event-filter-with-a-logical-consumer.md)（24–55 行）、[monitoring-and-responding-to-events-with-standard-consumers.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/monitoring-and-responding-to-events-with-standard-consumers.md)（88–122、146–149 行）、[commandlineeventconsumer.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/commandlineeventconsumer.md)（65–78、114、209–212、448–459、593–651 行）、[activescripteventconsumer.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/activescripteventconsumer.md)（187 行）、[securing-wmi-events.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/securing-wmi-events.md)（12 行）。中文补写与代码为本库原创。
- 上游测试与公开参考资料：[T1546.003.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.003/T1546.003.yaml)（第 1–40、56–84 行）与 [T1546.003.md](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.003/T1546.003.md)、[AtomicRedTeam LICENSE](../../../../检测响应/持久化与启动链/AtomicRedTeam/LICENSE.txt) 及 [来源说明：AtomicRedTeam 持久化与凭据](../../../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)；[PayloadsAllTheThings Windows Persistence](<../../../../参考资料/引用原文/公开文章与工具选编/PayloadsAllTheThings/Windows - Persistence.md>)（`wmic` 用 `__RELPATH` 字符串建绑定、PowerShell 创建与 `REFERENCES OF` 清理示例）；[PowerSploit Persistence.psm1](../../../../参考资料/引用原文/开源红队工具手册/PowerSploit/Persistence/Persistence.psm1)（第 573–588 行 `Set-WmiInstance` 传对象引用写法与清理）；impacket 错误码常量定义 `知识库/网络流量/网络与内网移动/横向移动机制/上游原文/impacket/impacket/dcerpc/v5/dcom/wmi.py`（`0x80041002` = `WBEM_E_NOT_FOUND`、`0x80041003` = `WBEM_E_ACCESS_DENIED`、`0x80041017` = `WBEM_E_INVALID_QUERY` 等常量值核对）。
- Sysmon、Sigma、宿主与取证资料：[Sysmon 官方手册可读原文](../../../../参考资料/引用原文/SysinternalsSysmon说明/可读原文.md)（Event ID 1、7、19、20、21 说明；对应版本 v15.31，发布于 2026-12-15）、[来源说明：Sysinternals Sysmon 与 AccessChk 官方手册](<../../../../参考资料/来源说明/Sysinternals：Sysmon 与 AccessChk 官方手册.md>)、[include_wmi_create.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/19_20_21_wmi_event/include_wmi_create.xml) 与 [模块化 Sysmon 配置 README](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)、[宿主清单与触发点.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md)（`<HOST_EXE>` 边界与 Sysmon 7 字段说明）、[win_security_wmi_persistence.yml](../../../../检测响应/Sigma规则/跨平台日志检测规则-SigmaHQ/原文/rules/windows/builtin/security/win_security_wmi_persistence.yml) 与 [Sigma规则 README](../../../../检测响应/Sigma规则/README.md)、[Windows取证痕迹手册 README](../../../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)、[Windows审计证据 README](../../../../检测响应/Windows审计证据/README.md)、[Windows日志分析 README](../../../../检测响应/Windows日志分析/README.md)。

### 官方文档与标准出处（库内归档于 2026-12-20 至 2026-12-22 取得，本卡于 2026-12-23 核对）

| 标题 / 项目 | 发布者 | 原始地址 | 版本 / 提交与许可 |
| --- | --- | --- | --- |
| CommandLineEventConsumer class、\_\_EventFilter、\_\_FilterToConsumerBinding、Receiving Events at All Times 等 WMI SDK 文档 | Microsoft（MicrosoftDocs/win32） | <https://github.com/MicrosoftDocs/win32>（提交页 `https://github.com/MicrosoftDocs/win32/commit/bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`） | 固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；文档 CC BY 4.0（署名 Microsoft 及贡献者） |
| Set-WmiInstance / Get-WmiObject / Remove-WmiObject（Windows PowerShell 5.1 cmdlet） | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/set-wmiinstance?view=powershell-5.1> | Windows PowerShell 5.1 内置模块 cmdlet（PowerShell 7 不内置 `*-Wmi*` 组）；随 Microsoft 文档许可提供 |
| Sysmon v15.31（Event ID 1/7/19/20/21 与 ImageLoad 默认关闭说明） | Microsoft Sysinternals（Mark Russinovich、Thomas Garnier） | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> | 库内归档页面发布日期 2026-12-15、示例 schema 4.82；文档 CC BY 4.0，软件本体受 Sysinternals EULA 约束（不在库内分发二进制） |
| Atomic Red Team T1546.003 | Red Canary, Inc. | <https://github.com/redcanaryco/atomic-red-team> | 固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得 2026-12-20；MIT（Copyright (c) 2018 Red Canary, Inc.） |
| Sigma 规则 `win_security_wmi_persistence.yml`（Florian Roth 等） | SigmaHQ 贡献者 | 库内归档提交 `5ba74f214919cf937f1f1c37ea0044940913eca0` 对应规则文件 | 规则 `modified: 2022-11-29`、`status: test`；遵循 SigmaHQ 上游仓库许可与署名要求，本卡仅链接库内原文 |
| MITRE ATT&CK：T1546.003 Event Triggered Execution: Windows Management Instrumentation Event Subscription | The MITRE Corporation | <https://attack.mitre.org/techniques/T1546/003/> | 页面版本以官方站点为准；ATT&CK 编号与名称按 CC BY-SA 4.0 仅作出处标注 |

### 许可

本卡文字与所附 PowerShell 5.1 脚本为项目原创内容，采用 **MIT 许可**（项目补写），未复制 Atomic Red Team、PowerSploit 或 PayloadsAllTheThings 的完整实现代码；仅按公开机制语义编写 `Set-WmiInstance`/`Get-WmiObject`/`Remove-WmiObject` 调用并用本库补写注释说明。归档 Microsoft 文档段落按 CC BY 4.0 署名引用；上游 Atomic Red Team 按其 MIT 许可在来源说明中标注；Sysmon 二进制本体按 Microsoft Sysinternals EULA 使用。文中 `CSKF-Lab-WMIFilter`、`CSKF-Lab-WMIConsumer`、`./host/demo-host.exe`、`C:\lab\host\demo-host.exe` 等均为隔离靶场默认占位或虚构示例路径，不含真实 C2 地址、公网 IP、令牌、凭据、密钥与真实主机信息；示例 JSONL 时间戳与计数均为虚构示意，证据状态为 `文档核对`（未实机执行、未采集事件）。

取得日期：2026-12-23。


