# WMI 永久事件订阅（__EventFilter / __FilterToConsumerBinding / 标准消费者）与 COM 类注册逐段注释

对象：归档的 MicrosoftDocs/win32 文档
[`WmiSdk/receiving-events-at-all-times.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/receiving-events-at-all-times.md)（72 行）、
[`WmiSdk/--eventfilter.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/--eventfilter.md)（194 行）、
[`WmiSdk/--filtertoconsumerbinding.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/--filtertoconsumerbinding.md)（235 行）、
[`WmiSdk/activescripteventconsumer.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/activescripteventconsumer.md)（232 行）、
[`WmiSdk/commandlineeventconsumer.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/commandlineeventconsumer.md)（675 行，本批最大文件）、
[`WmiSdk/monitoring-and-responding-to-events-with-standard-consumers.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/monitoring-and-responding-to-events-with-standard-consumers.md)（210 行）、
[`WmiSdk/binding-an-event-filter-with-a-logical-consumer.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/binding-an-event-filter-with-a-logical-consumer.md)（66 行）、
[`WmiSdk/securing-wmi-events.md`](../上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/securing-wmi-events.md)（30 行），
以及 COM 注册表结构文档
[`com/clsid-key-hklm.md`](../上游原文/MicrosoftDocs-win32/desktop-src/com/clsid-key-hklm.md)（74 行）、
[`com/inprocserver32.md`](../上游原文/MicrosoftDocs-win32/desktop-src/com/inprocserver32.md)（94 行）、
[`com/treatas.md`](../上游原文/MicrosoftDocs-win32/desktop-src/com/treatas.md)（50 行）、
[`com/autotreatas.md`](../上游原文/MicrosoftDocs-win32/desktop-src/com/autotreatas.md)（40 行）、
[`com/appid-clsid.md`](../上游原文/MicrosoftDocs-win32/desktop-src/com/appid-clsid.md)（40 行）、
[`com/dll-surrogates.md`](../上游原文/MicrosoftDocs-win32/desktop-src/com/dll-surrogates.md)（32 行）。
来源仓库 [MicrosoftDocs/win32](https://github.com/MicrosoftDocs/win32)，固定提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`；许可 CC BY 4.0（[LICENSE](../上游原文/MicrosoftDocs-win32/LICENSE)）。行号指该提交的归档文件；仅静态阅读，未在 WMI 命名空间创建任何实例。

## 1. 永久事件消费者的组成与加载时机（receiving-events-at-all-times.md:12–24、55–61 行）

原文要点：

- 12–24 行：永久事件消费者比临时消费者更耗资源，且必须满足**特殊安全要求**；它由五部分组成：物理消费者（COM 对象）、消费者类、逻辑消费者实例、事件 filter、绑定。
- 14 行：**永久事件消费者会持续接收事件，直到它的注册被显式取消**。
- 24 行：`When signaled, WMI automatically loads the COM object that represents the permanent event consumer into active memory. Typically, this occurs during startup or in response to a triggering event.`
- 55 行：`A single event filter can be associated with multiple logical event consumers. Furthermore, multiple event filters can be associated with a single logical event consumer.`
- 57 行：`An NT Log event is generated when a permanent event consumer's query fails. The event's source is WinMgmt, the event ID is 10, and the event type is Error.`
- 61 行：**`__FilterToConsumerBinding`** 把 filter 与 logical consumer 关联；事件消费者提供程序（`__EventConsumerProviderRegistration`）用来定位实现该逻辑消费者的物理 COM 对象。

注释：

- **触发时点**：第 24 行说明 WMI 在**启动时或响应触发事件时**把消费者 COM 对象加载进内存。对 `CommandLineEventConsumer`/`ActiveScriptEventConsumer`，它本身不常驻（除非被事件激活）；订阅在 WMI 服务（`Winmgmt`）启动时就绪，所以从开机起即“武装”。
- 五元组 = **Filter（查什么） + Consumer（做什么） + Binding（谁连谁） + 物理 COM 对象 + 消费者类注册**。检测时只查到 `__EventFilter` 还不够，必须顺着 `__FilterToConsumerBinding` 找到 Consumer 实例，再看其 `ScriptText`/`CommandLineTemplate`/`ExecutablePath`。
- 第 57 行的 **WinMgmt 事件 ID 10**是永久订阅出错的日志标记；但注意它只在“查询失败”时出现，不是订阅成功/触发的标记。
- 第 55 行的多对多关系：一个 filter 可能被多个 consumer 绑定，反之亦然；只删一个 binding 未必停掉整个订阅。

## 2. `__EventFilter` 类定义（--eventfilter.md:34–42 行）

原文（类语法，删去注释与链接）：

```text
class __EventFilter : __IndicationRelated
{
  uint8  CreatorSID[] = {1,1,0,0,0,0,0,5,18,0,0,0};
  string EventAccess;
  string EventNamespace;
  string Name;
  string Query;
  string QueryLanguage;
};
```

其余要点：66 行 `CreatorSID` 保存创建者 SID 或 Administrator SID；79–87 行 `EventAccess` 是 SDDL 形式的安全描述符，示例 `O:BAG:BAD:(A;;0x80;;;BA)`（`WBEM_RIGHT_PUBLISH` 0x80）；103 行 `EventNamespace` 可指向别的命名空间；119 行 `Name` 建议用 GUID 字符串；132 行 `Query` 是 WQL；145 行 `QueryLanguage` 必须为 `"WQL"`。

注释：

- 订阅的“查询”由 `Query`（WQL）+ `QueryLanguage` 定义；`EventNamespace` 决定在哪个命名空间里监听事件——最常被引用的跨命名空间目标之一是 `root\default` 的注册表事件提供程序（见 monitoring-…standard-consumers.md:56）。
- **`CreatorSID` 是安全核心**：它在 filter、consumer、binding 三个实例上都必须一致（monitoring-…:122）。管理员创建时写的是**本地 Administrators 组 SID**，不是个人 SID（binding-…:53）。
- 第 79–87 行的 `EventAccess` SDDL 示例含义是“只允许 BA（Built-in Administrators）发布（0x80）”；这是一个允许管理员创建订阅的 ACL 写法示例，不是恶意样本。

## 3. `__FilterToConsumerBinding` 类定义（--filtertoconsumerbinding.md:35–44 行）

```text
class __FilterToConsumerBinding : __IndicationRelated
{
  __EventConsumer REF Consumer;
  uint8               CreatorSID[];
  boolean             DeliverSynchronously = False;
  uint32              DeliveryQoS;
  __EventFilter   REF Filter;
  boolean             MaintainSecurityContext = False;
  boolean             SlowDownProviders = False;
};
```

- 28 行：绑定把 `__EventConsumer` 与 `__EventFilter` 连起来。
- 97 行：`DeliverSynchronously` 已过时，改用 `DeliveryQoS`；116–136 行：0 = SYNCHRONOUS 同步、1 = EXPRESS 异步投递。
- 167 行：`MaintainSecurityContext` 仅对 in-process DLL 消费者有意义。
- 193 行：`After the filter and consumer are bound together, WMI can forward events that match the filter to the corresponding consumer.`

注释：

- **绑定实例是“对着装”的那一条记录**：按 51 行 `binding-an-event-filter-with-a-logical-consumer.md:51`，`ActiveScriptEventConsumer` 与 `CommandLineEventConsumer` **只有在创建者是本地 Administrators 组成员时才可用**——绑定创建者的权限必须够。
- 第 193 行给出最简检测模型：有绑定才有效。删除绑定（binding-…:37）等于停用订阅，不需要删 filter/consumer。
- `DeliveryQoS = 0`（同步）会让触发事件的现场等待消费者处理完成（binding-…:24–26：只有能在大约 100 微秒内完成才可用同步），这给“事件 → 消费者执行”的时延带来可观测特征（预期推理）。

## 4. `ActiveScriptEventConsumer`（activescripteventconsumer.md:43–54 行，183–193 行）

原文类语法（43–54 行）：

```text
[AMENDMENT]
class ActiveScriptEventConsumer : __EventConsumer
{
  uint8  CreatorSID[] = {1,1,0,0,0,0,0,5,18,0,0,0};
  uint32 KillTimeout = 0;
  string MachineName;
  uint32 MaximumQueueSize;
  string Name;
  string ScriptingEngine;
  string ScriptFileName;
  string ScriptText;
};
```

要点：

- 15 行：它用任意可用脚本引擎运行一段预定义脚本。
- 32–34 行：用 `Mofcomp -n:root\<namespace> scrcons.mof` 注册。
- 91 行：`KillTimeout` 单位秒，0 表示不限制。
- 104 行：`MachineName` 按约定不能指向远程机器。
- 146 行：`ScriptFileName` 与 `ScriptText` **互斥、恰有一个不为 NULL**。
- 148–149 行：**必须保护脚本文件的 ACL**，否则脚本可被替换。
- 164 行：`ScriptingEngine` 不能为 NULL。
- 183 行：在 `root\subscription` 命名空间。
- 185 行：脚本通过环境变量 `TargetEvent` 访问触发它的事件实例。
- 187 行（原文）：`The scripts run in the LocalSystem security context. As a security measure, only a local system administrator or a domain administrator can configure the scripting consumer. Access rights are not checked until run time. After the consumer is configured, any user can trigger the event.`
- 189 行：引擎加载、解析或超时都计为失败。
- 193 行：WMI 作为服务运行时脚本**没有屏幕输出**，`WScript` 对象不可用。

注释：

- 第 187 行是整篇最关键的句子：**脚本在 LocalSystem 上下文运行**；配置订阅需要管理员，但**配置完成后任何用户都能触发事件**（注意“访问权限运行时才检查”只约束配置，不约束触发）。因此“恶意订阅一旦由管理员/白盒工具配好，普通用户的一个动作即可触发提权执行”是这一机制的核心威胁（来源报告+预期推理）。
- 第 148–149 行：当 `ScriptFileName` 指向磁盘脚本文件时，订阅的安全边界退化为那个文件的 ACL——脚本文件可被低权限替换就等于持久化劫持。
- 第 146–147 行的互斥性让检测时可以二选一看：`ScriptText` 内联在 WMI 仓库中（可被 WMI 仓库/对象枚举看到），或 `ScriptFileName` 指向磁盘。
- 第 193 行的“无屏幕输出”说明这类消费者适合做无窗后台动作。

## 5. `CommandLineEventConsumer`（commandlineeventconsumer.md:65–78、448–459、600、608–609、650–651 行）

原文要点：

- 类属性（60–80 行左右）包括 `CommandLineTemplate`（65 行）、`ExecutablePath`（71 行）、`RunInteractively`（78 行）。
- 114 行：`CommandLineTemplate` 可为 NULL，此时用 `ExecutablePath` 作命令行。
- 209 行：`ExecutablePath` 可为 NULL，此时模块名须取 `CommandLineTemplate` 的第一个以空白分隔的 token（含空格的长文件名要加引号）。
- **448–459 行**：`RunInteractively` 属性；**459 行**：`Starting with Windows Vista, the process running the CommandLineEventConsumer instance is started under the LocalSystem account and is in session 0. Services which run in session 0 cannot interact with user sessions.`
- 600 行：内部用 `CreateProcess`，把 `ExecutablePath` 与 `CommandLineTemplate` 分别作为 `lpApplicationName`/`lpCommandLine` 传入。
- 608–609 行的示例：`ExecutablePath = "C:\\windows\\system32\\cscript.exe"; CommandLineTemplate = "C:\\scripts\\MyScript.js param1 param2"`。
- 650–651 行：MOF 文件 `Wbemcons.mof`，DLL `Wbemcons.dll`。

注释：

- **事件到达即在 LocalSystem 下启动任意进程**；Vista 起这个进程在 **session 0**（与 `RunInteractively` 无关，因为它就是服务会话）。这意味着这类消费者拉起的进程没有桌面、不能与用户交互（见 服务/交互服务文档的同类结论）。
- 第 600 行给出的内部调用说明：父进程是 `WmiPrvSE.exe`（WMI 提供程序宿主，WMI 服务机制），而不是 Explorer；命令行由 `ExecutablePath`+`CommandLineTemplate` 拼出——这是检测时判断“父进程 + 命令行”组合的依据。
- 第 608–609 行的官方示例本身就是“用 cscript 跑一个 js 文件”：一个正常的 WMI 事件驱动示例，可见“WMI 订阅 + 脚本解释器”并不必然是恶意，需结合 `__EventFilter` 查询、创建时间与 `CreatorSID` 判断。
- 该文件 675 行，未逐行引用；上述行号已核对。其余属性（`CreateNewConsole`、`CreateSeparateWowVdm`、`Priority`、`ShowWindowCommand` 等，见 16–30 行的 api_name 清单）属 `CreateProcess` 的启动参数透传。

## 6. 标准消费者与完整 MOF 示例（monitoring-and-responding-to-events-with-standard-consumers.md:17–149 行）

- 17 行：介绍标准消费者；
- 32–38 行表：`ActiveScriptEventConsumer`、`LogFileEventConsumer`、`NTEventLogEventConsumer`、`SMTPEventConsumer`、`CommandLineEventConsumer`；
- 48–53 行：`#pragma namespace ("\\\\.\\root\\subscription")`；
- 56 行：`RegistryKeyChangeEvent` 等事件在 `root\default` 命名空间，由 System Registry Provider 触发；
- 58 行：`EventNamespace` 可指向其他命名空间；
- 70–86 行：`NTEventLogEventConsumer` 示例（`SourceName` 为 `WSH`、`EventID` 为 8）；
- 88–104 行：用 `RegistryTreeChangeEvent` 监控 `HKLM\Software\Microsoft\Windows\CurrentVersion\Run` 的 `__EventFilter` 示例（`EventNamespace="root\\default"`）；
- 122 行：`__EventFilter`、`__EventConsumer`、`__FilterToConsumerBinding` **必须使用相同的 `CreatorSID`**；
- 142 行：单 filter 多 consumer / 多 filter 单 consumer；
- 146–149 行：`__ConsumerFailureEvent`、`__EventDroppedEvent` 表示消费者失败/事件被丢弃；
- 155–197 行：完整 MOF 示例。

注释：

- 第 88–104 行的示例很特别：**用 WMI 订阅去监控 `Run` 键的变化**——说明 WMI 订阅也能被用于防御（盯住持久化键），而不只是攻击工具。
- 第 122 行的“同一 CreatorSID”是**结构约束**：三种实例必须属于同一创建者权限组，否则不生效；检测时 CreatorSID 不一致的孤立对象可能是残留或失败的配置。
- 第 146–149 行的 `__ConsumerFailureEvent`/`__EventDroppedEvent` 是同步/异步投递失败的可观测痕迹（配合接收事件文档 57 行的 WinMgmt/ID 10）。

## 7. 绑定示例与创建者 SID（binding-an-event-filter-with-a-logical-consumer.md:24–55 行）

- 24–26 行：`DeliverSynchronously = TRUE` 仅当永久消费者能在约 **100 微秒**内完成处理时使用；
- 37 行：删除 binding 即停用注册；
- 40–48 行示例：

```text
instance of __FilterToConsumerBinding
{
    Filter = $FILTER;
    Consumer = $CONSUMER;
    DeliverSynchronously=FALSE;
    // this is the Administrators SID in array of bytes format
    CreatorSID = {1,2,0,0,0,0,0,5,32,0,0,0,32,2,0,0};
};
```

- 51 行：`Two consumers, ActiveScriptEventConsumer and CommandLineEventConsumer, will not work unless their creator is a member of the local Administrators group.`
- 53 行：管理员创建订阅时，`CreatorSID` 用本地 Administrators 组 SID 而非个人 SID；
- 55 行：绑定后事件会被 **ETW（Tracing WMI Activity）** 记录。

注释：

- 第 47 行的 16 字节 SID 是 **Administrators 组 SID `S-1-5-32-544`** 的字节数组（修订 2、6 个子权威、NT 权威 5、32、544）。`1,2,0,0,0,0,0,5,32,0,0,0,32,2,0,0` 逐字节读即此；`--eventfilter.md:36` 的默认 `{1,1,0,0,0,0,0,5,18,0,0,0}` 是 `S-1-5-18`（LocalSystem）。**这些字节串可以用于在 WMI 仓库中匹配 `CreatorSID`**。
- 第 55 行说明 WMI 活动 ETW 提供程序（`Microsoft-Windows-WMI-Activity`，见 [检测映射.md](../检测映射.md)）能记录绑定/事件交付；这是 WMI 订阅最重要的日志通道（来源报告：WMI 活动日志位于 `Applications and Services Logs\Microsoft\Windows\WMI-Activity\Operational`，本库仅静态说明）。
- securing-wmi-events.md:12 给出事件安全模型：事件由提供程序交付给临时/永久消费者，用**事件的安全描述符**与用户 SID 比较控制访问。

## 8. COM 类注册表结构（com/clsid-key-hklm.md:17–59 行）

原文：

> **HKEY_LOCAL_MACHINE\SOFTWARE\Classes\CLSID\{CLSID}**　（L17）
>
> 子键：AppID、AutoConvertTo、AutoTreatAs、AuxUserType、Control、Conversion、DataFormats、DefaultIcon、InprocHandler、InprocHandler32、InprocServer、InprocServer32、Insertable、Interface、LocalServer、LocalServer32、MiscStatus、ProgID、ToolBoxBitmap32、TreatAs、Verb、Version、VersionIndependentProgID　（L23–45）
>
> `HKEY_LOCAL_MACHINE\SOFTWARE\Classes` 对应 `HKEY_CLASSES_ROOT`。　（L53）
>
> CLSID 是花括号内的 128 位十六进制数。　（L59）

其余：`inprocserver32.md:17–23` 的注册表结构——`HKEY_LOCAL_MACHINE\SOFTWARE\Classes\CLSID\{CLSID}\InprocServer32`，默认值为 DLL 路径，`ThreadingModel` 为值名；33–36 行：`Apartment`、`Both`、`Free`、`Neutral`；42 行：同一服务器内所有对象必须使用相同 `ThreadingModel`；44 行：无 `ThreadingModel` 时载入**首个 STA**（由 COM 而非 `CoInitialize` 初始化时称 Host STA）；50–55、65–69、75 行给出公寓装载映射；77 行：32 位需要注册 `InprocHandler32`、`InprocServer`、`InprocServer32`、`Insertable`。

`treatas.md:17–29`：`TreatAs = {CLSID_TreatAs}`（REG_SZ），本地解析；远程激活时由**客户端**用 `TreatAs` 指定 CLSID；**即使 `CoCreateInstance` 指定远程服务器，DCOM 仍看本地的 `TreatAs`**。
`autotreatas.md:13–25`：`AutoTreatAs` 是自动设置的 `TreatAs` CLSID，REG_SZ。
`appid-clsid.md:13–25`：`AppID` 关联 CLSID，`{AppID_GUID}`，REG_SZ。
`dll-surrogates.md:11–18`：DLL 服务器可被载入代理（surrogate）EXE 进程；好处是故障隔离、多客户端、远程、沙箱保护、获得代理安全上下文；可用默认代理或自定义代理。
`com-registry-keys.md:15–23`：注册表键一览（AppID、CLSID、ProgID、VersionIndependentProgID、file_extension、Interface、Ole）；23 行 `Ole` 控制 DCOM 默认启动/访问权限与 call-level 安全，**仅管理员完全访问，其余用户只读**。

注释：

- **`CLSID\{...}\InprocServer32` 的默认值是一个 DLL 路径**：写它 = 决定 `CoCreateInstance` 加载哪个 DLL。这是“COM 劫持”最直接的形式；同一 CLSID 的 `LocalServer32`（EXE 路径）同理。
- **`TreatAs` / `AutoTreatAs` 是间接重定向**：即便调用方请求 CLSID_A，本地 `TreatAs` 可使它使用 CLSID_B 的实现；第 29 行特别说明远程激活时仍看**客户端的** `TreatAs`，意味着这类劫持影响的是调用方所在机器的解析。
- **`AppID`** 把 CLSID 关联到 DCOM 配置（身份、访问权限）；`Ole` 键（`com-registry-keys.md:23`）控制 DCOM 全局默认访问，只读给普通用户（管理员可写）。
- **`dll-surrogates.md`**：`DllSurrogate` 让 DLL 在 `dllhost.exe` 中运行。攻击者利用它把 DLL 加载到一个提权/不同令牌的代理进程中——`CLSID\{...}` 下的 `AppID` 指向带 `DllSurrogate` 的 AppID 时即成立（预期推理）。
- 与计划任务 `ComHandler` 动作的连接：任务 `ClassId` → 该 CLSID 的 `InprocServer32`（见 [计划任务触发器与安全上下文.md](计划任务触发器与安全上下文.md) 第 9 节）。
- 未归档的 `com/appid-key.md`、`localserver32.md`、`progid.md`、`autoconvertto.md` 等：本注释不引用其行号，只按文本说明。

## 9. 小结：WMI 订阅与 COM 的观测要点

| 对象 | 关键属性/位置 | 观测价值 | 出处 |
| --- | --- | --- | --- |
| `__EventFilter` | `Query`(WQL), `EventNamespace`, `CreatorSID` | 查什么、在哪个命名空间、创建者 | --eventfilter.md:36–42 |
| `__FilterToConsumerBinding` | `Filter`/`Consumer` REF, `DeliveryQoS` | 是否存在有效绑定 | --filtertoconsumerbinding.md:35–44 |
| `ActiveScriptEventConsumer` | `ScriptingEngine`, `ScriptText`/`ScriptFileName`, `KillTimeout` | LocalSystem 脚本；无屏幕输出 | activescripteventconsumer.md:43–54,187,193 |
| `CommandLineEventConsumer` | `ExecutablePath`, `CommandLineTemplate`, `RunInteractively` | LocalSystem session 0 起进程 | commandlineeventconsumer.md:448–459,600 |
| 失败痕迹 | `__ConsumerFailureEvent`, `__EventDroppedEvent`, WinMgmt ID 10 | 订阅异常 | receiving-events…:57; monitoring…:146–149 |
| 绑定 ETW | Tracing WMI Activity | WMI 活动日志 | binding…:55 |
| CLSID | `InprocServer32`(默认值), `LocalServer32`, `TreatAs`, `AppID` | COM 劫持入口 | clsid-key-hklm.md:17–45; inprocserver32.md:17–23; treatas.md:17–29 |

## 出处与许可

- 来源：MicrosoftDocs/win32，<https://github.com/MicrosoftDocs/win32>，提交 `bc82a65f74ef2c4f2f44a3d7db5f7cfebfdc3583`，取得 2026-12-21。
- 原文路径前缀：`上游原文/MicrosoftDocs-win32/desktop-src/WmiSdk/` 与 `.../com/`；上述文件原样保存，未改写。
- 许可：CC BY 4.0，[LICENSE](../上游原文/MicrosoftDocs-win32/LICENSE)；署名 Microsoft Corporation 及仓库贡献者。中文注释为本库补写。
