# Shell 扩展处理程序劫持（R-C2X-232）

语言/运行时：C++17（MSVC x64；单源文件双构建，默认构建为自备 Shell 扩展 DLL，定义 `/DCSKF_BUILD_CONTROL_EXE` 构建注册/清理控制台工具） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`ole32.lib`、`advapi32.lib`、`shell32.lib`、`uuid.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅在已授权隔离测试机使用自备 DLL；当前用户可写 `HKCU\Software\Classes` 与 `Folder\shellex`；`explorer.exe`、控制程序与 DLL 同为 x64、同一交互用户；写入前由控制程序保存状态文件备份 ｜ 动作：注册 `HKCU\Software\Classes\*\shellex\ContextMenuHandlers\<HANDLER_NAME>` 与 `Directory\shellex\ContextMenuHandlers\<HANDLER_NAME>` 默认值为 `{<HANDLER_CLSID>}`、`HKCU\Software\Classes\CLSID\{<HANDLER_CLSID>}\InprocServer32` 默认值为 `<SELF_DLL>` 且 `ThreadingModel=Apartment`，IconHandler 变体另写 `HKCU\Software\Classes\Folder\shellex\IconHandler` 默认值为 `{<HANDLER_CLSID>}` → `SHChangeNotify(SHCNE_ASSOCCHANGED)` → 资源管理器右键加载 `DllGetClassObject`/`IClassFactory`/`IShellExtInit`/`IContextMenu`（或 `IExtractIcon`/`IPersistFile`）→ 清理恢复 HKCU 键并可重启 `explorer.exe` ｜ 占位符：`<HANDLER_NAME>`、`<HANDLER_CLSID>`、`<SELF_DLL>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-232，面向防守方学习与隔离靶场教学，说明 Windows Shell 扩展处理程序（Shell Extension Handler）如何通过当前用户 `HKCU\Software\Classes` 下的 `shellex` 注册项，在 `explorer.exe` 构建右键菜单与渲染图标时被进程内加载。主链为：控制程序把 `<HANDLER_NAME>` 注册到 `*\shellex\ContextMenuHandlers` 与 `Directory\shellex\ContextMenuHandlers`（默认值为 `{<HANDLER_CLSID>}`），把 `{<HANDLER_CLSID>}\InprocServer32` 默认值写为解析后的绝对 `<SELF_DLL>` 路径并写 `ThreadingModel=Apartment`，再调用 `SHChangeNotify(SHCNE_ASSOCCHANGED)` 通知外壳；资源管理器右键文件或文件夹背景时按注册项加载 `<SELF_DLL>`，依次调用 `DllGetClassObject` → `IClassFactory::CreateInstance` → `IShellExtInit::Initialize` → `IContextMenu::QueryContextMenu`，点击菜单项时调用 `InvokeCommand`。清单行中的 IconHandler 变体在同一 DLL 中实现 `IExtractIconW` 与 `IPersistFile`，由控制程序把 `{<HANDLER_CLSID>}` 写入 `HKCU\Software\Classes\Folder\shellex\IconHandler` 的默认值，供文件夹图标渲染测试。清理时恢复或删除上述 HKCU 键并再次通知外壳；已加载进 `explorer.exe` 的 DLL 需重启 `explorer.exe` 或重新登录才会释放/重新读取。

本卡是单源文件 `ShellExtHijack.cpp` 的双构建：默认编译为自备 64 位 DLL `ShellExtHijack.dll`，只导出 `DllGetClassObject`、`DllCanUnloadNow`，DLL 内处理器对象只做内存记录与一个只读 `MessageBoxW` 提示，不执行外部命令、不写文件、不联网；定义 `CSKF_BUILD_CONTROL_EXE` 时编译为控制台工具 `ShellExtControl.exe`，实现 D02 四层配置、严格 JSON 与日志、`--selftest` 只读校验、`--register` 写入与 RAII 回滚、`--status` 只读查询、`--cleanup` 恢复/保守清理（可选 `--restart-explorer`）。`<HANDLER_NAME>` 默认 `CSKFLabShellExt`，`<HANDLER_CLSID>` 默认 `7A5C0010-0000-4000-8000-000000000010`（本卡自建测试 GUID，不对应任何真实 COM 组件），`<SELF_DLL>` 默认 `./ShellExtHijack.dll`。只写 `HKCU\Software\Classes` 下由配置派生的自建键，不写 `HKLM`，不修改系统盘文件，不接入真实用户日常环境；`Folder\shellex\IconHandler` 是共享键，故控制程序写入前必须快照、清理时按快照恢复。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法与注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与观测参考库内 [T1546.003/T1546.015 片段注释](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md)、[T1546.015 Atomic 测试](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.md)、[Sysmon shell hijack 规则片段](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_shell_hijack.xml) 与 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。本卡为静态撰写与文档核对，**未在 Windows 隔离机编译、未注册 HKCU 键、未启动资源管理器触发、未采集 Sysmon 事件**，证据状态为 `文档核对`，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **注册表布局与三类键的区别**。`ContextMenuHandlers` 下可以有多个处理器，所以每个处理器是**具名子键**：`HKCU\Software\Classes\*\shellex\ContextMenuHandlers\<HANDLER_NAME>` 与 `HKCU\Software\Classes\Directory\shellex\ContextMenuHandlers\<HANDLER_NAME>` 的**默认值**写 `{<HANDLER_CLSID>}`（`*` 对应文件等通配对象，`Directory` 对应文件夹空白处右键，二者缺一会导致一类右键不出现扩展）。`InprocServer32` 是 COM 类注册：`HKCU\Software\Classes\CLSID\{<HANDLER_CLSID>}\InprocServer32` 默认值写 `<SELF_DLL>` 的**绝对路径**，并写 `REG_SZ` 值 `ThreadingModel=Apartment`，使 `explorer.exe` 的 STA 线程可加载进程内组件。`IconHandler` 只有单个处理器，注册形态不同：`HKCU\Software\Classes\Folder\shellex\IconHandler` 键自身的默认值写 `{<HANDLER_CLSID>}`（不是具名子键）；`Folder` 类键是共享键，写入前必须备份原默认值并在清理时恢复。`HKCU\Software\Classes` 与 `HKLM\SOFTWARE\Classes` 合并成 `HKEY_CLASSES_ROOT` 视图，当前交互用户的 HKCU 项优先，但只对加载同一用户 hive 的进程生效；换用户、提权到其他上下文或以服务启动的进程看不到当前用户 HKCU 覆盖，本卡不写 HKLM。

2. **Shell 扩展的进程内加载顺序与 `QueryInterface` 静默失败**。`explorer.exe` 读取 HKCU 注册项后按 CLSID 调用 `CoCreateInstance` 式加载：`LoadLibrary` 加载 `InprocServer32` 指向的 DLL → 调 `DllGetClassObject(CLSID, IID_IClassFactory, &factory)` → `IClassFactory::CreateInstance` 创建处理器对象 → 对菜单处理器 `QueryInterface(IID_IShellExtInit)` 与 `QueryInterface(IID_IContextMenu)`，对图标处理器 `QueryInterface(IID_IPersistFile)` 与 `QueryInterface(IID_IExtractIconW)`。任一必需 `QueryInterface` 返回 `E_NOINTERFACE` 或 `CreateInstance` 失败时，资源管理器通常**静默跳过**该处理器（菜单项直接缺失、图标保持默认），不会弹错误框，也不一定写事件日志；因此“右键没看到菜单项”不等于 DLL 未加载，需结合 Sysmon 7 是否已出现 `explorer.exe` 加载该 DLL 判断。`IShellExtInit::Initialize` 只应快速记录路径并返回，不能在里做弹窗、网络或长耗时操作，否则会拖慢或卡住 `explorer.exe`；本卡 `Initialize` 从 `IDataObject` 的 `CF_HDROP` 取第一个文件路径，文件夹背景右键退回 `pidlFolder` 路径，失败仍返回 `S_OK`。

3. **位数不符与宿主约束**。Shell 扩展必须与宿主 `explorer.exe` 位数一致：Windows 10/11 x64 的 `explorer.exe` 是 64 位进程，只会加载 x64（`IMAGE_FILE_MACHINE_AMD64`、PE32+）DLL；x86 或 ARM64 DLL 无法被 x64 资源管理器进程内加载（常见加载失败如 `0x800700C1`/`0x8007000B` 或静默跳过菜单项），DLL 还需带 `IMAGE_FILE_DLL` 特征并导出 `DllGetClassObject`。本卡控制程序在 `--selftest` 与 `--register` 前只读解析 PE 头与导出表，自动拒绝非 x64、非 PE32+、缺少导出或缺少 DLL 标志的文件，并拒绝自身以 32 位编译；这些判断不调用 `LoadLibrary`，不执行 DLL 代码。宿主进程是资源管理器，DLL 崩溃或挂起会直接影响桌面外壳，因此 DLL 内所有函数只做轻量内存操作，`DllMain` 仅调用 `DisableThreadLibraryCalls`，不在加载器锁内做 COM、UI 或注册表操作。

4. **`SHChangeNotify` 与生效时机**。控制程序写入或删除键后调用 `SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr)`，通知外壳关联已变化；但 `explorer.exe` 可能已缓存菜单处理器列表，且已加载进进程的 DLL 不会自动卸载，所以注册后首次右键可能仍看不到菜单项，删除后菜单项也可能残留，需要重启 `explorer.exe` 或注销重新登录再验证。资源管理器重启在隔离测试机由控制程序 `--cleanup --restart-explorer` 的可选分支执行（枚举 `explorer.exe`、`TerminateProcess` 后从 `%SystemRoot%` 重新 `CreateProcessW`）；该动作会中断桌面窗口，只在已授权隔离测试机使用，默认 `--cleanup` 不自动重启，只调用通知并提示人工重启。DLL 文件仍被 `explorer.exe` 占用时，删除/覆盖 DLL 会失败，须先结束占用它的 `explorer.exe` 或重启机器。

5. **IconHandler 变体的接口与共享键风险**。`IExtractIconW::GetIconLocation` 返回图标文件路径、索引与标志，`Extract` 返回 `S_FALSE` 时由外壳按前者结果提取图标；`IPersistFile::Load` 由外壳传入目标文件/文件夹路径，函数只保存路径副本，`GetCurFile` 用 `CoTaskMemAlloc` 返回副本。本卡 `GetIconLocation` 统一返回系统 `shell32.dll` 的演示索引（关闭/打开文件夹分别取索引 3/4），不引入外部图标资源；`Extract` 返回 `S_FALSE` 让外壳自行提取，不同 Windows 版本对 `S_FALSE`/`S_OK` 路径的处理可能不同，属于待实机核对的细节。`Folder\shellex\IconHandler` 作用于所有未单独配置图标的文件夹，写入前控制程序快照原值，`--cleanup` 优先按状态文件恢复；无状态文件时只删除与配置完全匹配的值，遇到不一致值记 WARN 并以退出码 3 结束，绝不强制覆盖或删除不认识的配置。

6. **控制程序事务与失败分支**。`--register` 顺序为：校验配置与 DLL PE → 检查状态文件不存在 → 采集五槽位快照并拒绝覆盖非字符串类型 → 先写状态文件 `./shellex-state.json` → 再写 HKCU 键 → `SHChangeNotify` → 结束。写键中途失败时 `RegRollback` 析构用内存快照回滚并删除状态文件；程序被强杀来不及回滚时，状态文件仍在，可执行 `--cleanup` 按它恢复。`--cleanup` 有状态文件时先校验 `handler_name`/`handler_clsid`/`variant` 与当前配置一致再恢复并删除状态文件；无状态文件时进入保守分支，只删除值类型为 `REG_SZ`/`REG_EXPAND_SZ` 且内容与预期完全一致的值（CLSID 与路径比较忽略大小写），其余跳过并最终返回 `E_VERIFY`。`--status` 与 `--selftest` 均为只读；`--selftest` 为默认动作，不写注册表、不调用 `SHChangeNotify`、不加载 DLL；`--notify` 只发送一次 `SHChangeNotify(SHCNE_ASSOCCHANGED)`。各动作互斥，未知参数、缺值、动作冲突、`--variant` 非法、`--restart-explorer` 未配 `--cleanup` 均退出 1（`E_ARG`）。

7. **本卡 DLL 的观察动作与边界**。处理器对象同时实现 `IShellExtInit`、`IContextMenu`、`IExtractIconW`、`IPersistFile`，由注册路径决定外壳查询哪组接口；`QueryContextMenu` 在非 `CMF_DEFAULTONLY` 时插入 1 个菜单项“CSKF Lab Shell Extension”（命令偏移 0），返回命令数 1；`InvokeCommand` 只弹出 `MessageBoxW` 显示目标路径，不执行命令、不写文件、不联网；`GetCommandString` 支持 `GCS_VERB*`/`GCS_HELPTEXT*`/`GCS_VALIDATE*` 的 A/W 变体；引用计数用 `InterlockedIncrement`/`InterlockedDecrement` 维护，`DllGetClassObject` 不绑定固定 CLSID（由注册表决定加载目标），只检查请求的接口为 `IID_IClassFactory`/`IID_IUnknown`，否则返回 `CLASS_E_CLASSNOTAVAILABLE`；`DllCanUnloadNow` 在对象与 `LockServer` 计数都为 0 时返回 `S_OK`。写卡时未在实机编译或注入 `explorer.exe`，HRESULT 与事件号均为文档核对值，按实际系统版本核对。

## 配置、占位符与日志

本卡只使用以下占位符：任务给定的 `<HANDLER_NAME>`、`<HANDLER_CLSID>`、`<SELF_DLL>`，以及 D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`。前三个为本卡新增，跨卡复用前应登记到 D02 第 2 节并同步术语表；源码不硬编码真实组件标识、真实路径与凭据。`variant` 是程序字段（`context`/`icon`/`both`），不是独立占位符，可用命令行 `--variant`、环境变量 `CSKF_VARIANT` 或 JSON 字段 `variant` 注入。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<HANDLER_NAME>`（本卡新增） | string，默认 `CSKFLabShellExt`；1–64 字符，仅 `[A-Za-z0-9_-]` | `handler_name` | `CSKF_HANDLER_NAME` | `CSKF_HANDLER_NAME_DEFAULT` | `--handler-name` | `ContextMenuHandlers` 下的具名子键名；默认值带 `CSKF-` 风格前缀以便与真实处理器区分，不覆盖既有处理器名 |
| `<HANDLER_CLSID>`（本卡新增） | string，默认 `7A5C0010-0000-4000-8000-000000000010`；`8-4-4-4-12` 十六进制，可带 `{}`，规范化为 `{大写}`；不得为真实在用系统/第三方 CLSID | `handler_clsid` | `CSKF_HANDLER_CLSID` | `CSKF_HANDLER_CLSID_DEFAULT` | `--handler-clsid` | 处理器 CLSID；用于 `ContextMenuHandlers` 默认值、`CLSID\{...}\InprocServer32` 与 `Folder\shellex\IconHandler` 默认值 |
| `<SELF_DLL>`（本卡新增） | path，默认 `./ShellExtHijack.dll`；长度 ≤260 字符，扩展名 `.dll`，不含 `..`、引号、通配符、`<>|` 与控制字符；写注册表前解析为绝对路径 | `self_dll` | `CSKF_SELF_DLL` | `CSKF_SELF_DLL_DEFAULT` | `--self-dll` | 本卡自备 Shell 扩展 DLL；`--selftest`/`--register` 只读校验文件存在、x64 PE32+、DLL 标志与导出 `DllGetClassObject`/`DllCanUnloadNow`，不加载 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键；未知字段只记 WARN 字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

控制程序动作（命令行专有，互斥）：`--selftest`（默认，只读）、`--register`（备份状态、写 HKCU 键、通知外壳）、`--status`（只读列出五槽位现状与匹配标记）、`--cleanup`（有状态文件按快照恢复，否则保守删除匹配值）、`--notify`（只调用 `SHChangeNotify(SHCNE_ASSOCCHANGED)`）、`--restart-explorer`（仅与 `--cleanup` 合用，隔离测试机重启 `explorer.exe`）、`--help`。四层合并顺序为命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏；错误分类：未知/缺值参数、动作冲突、`variant` 非枚举、`handler_name`/`handler_clsid`/`self_dll` 格式不符、`log_level` 非枚举、显式配置不存在退出 1（`E_ARG`）；需要读取 DLL 时文件不存在退出 1（`E_NOT_FOUND`）；JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB、尾随内容退出 3（`E_JSON`）；已知字段非字符串、受管注册表值为非字符串类型、DLL 位数/PE/导出不符、状态文件冲突或损坏、保守清理遇到不匹配值、32 位构建运行退出 3（`E_VERIFY`）；配置/DLL/状态文件读取被拒或注册表写入/删除被拒退出 4（`E_PERM`）；非常见 I/O、注册表非权限错误、explorer 重启失败与未预期异常退出 2（`E_INTERNAL`）。本卡不联网，不产生 `E_NET`/`E_TIMEOUT`/`E_AUTH`。

隔离靶场 `cskf.json` 示例（合法 JSON，字段只含本卡使用项，可复制后用 `jq -e . cskf.json >/dev/null` 校验；测试后删除，不提交入库）：

```json
{
  "handler_name": "CSKFLabShellExt",
  "handler_clsid": "7A5C0010-0000-4000-8000-000000000010",
  "self_dll": "./ShellExtHijack.dll",
  "variant": "context",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用；`handler_clsid` 为自建测试 GUID，`./ShellExtHijack.dll` 指向同目录构建产物；`variant=icon`/`both` 会写共享键 `Folder\shellex\IconHandler`，先确认测试机允许快照恢复；默认配置缺失时跳过 JSON 层并记 WARN。

检测/噪声：读取配置只产生本程序自产 `config.loaded` 日志与可能的 `config.unknown_field`/`config.default_missing` WARN（未知字段只记字段名）；纯本地文件读取，不写注册表、不调用 `SHChangeNotify`、不加载 DLL、不发起网络连接。

`stderr` 按 D02 第 4 节输出 JSON Lines，不新增固定字段，本卡扩展字段为 `handler_name`、`handler_clsid`、`dll_path`、`variant`、`reg_path`（均为占位符取值、自建路径或自建状态文件路径，不含真实主机、用户名、凭据与密钥；日志不提交入库）。固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `shellext_ctl`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown_field`、`config.default_missing`、`dll.verify`、`selftest.begin`、`selftest.ok`、`reg.status`、`state.present`、`reg.backup`、`reg.write`、`notify.sent`、`reg.rollback`、`reg.restore`、`cleanup.nostate`、`cleanup.skip`、`cleanup.partial`、`cleanup.done`、`explorer.restarted`、`run.done`、`fatal`。

虚构的成功 `--register` 流程日志示例（时间戳、路径与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"shellext_ctl","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: handler=CSKFLabShellExt clsid={7A5C0010-0000-4000-8000-000000000010} variant=context log_level=INFO json_loaded=true","handler_name":"CSKFLabShellExt","handler_clsid":"{7A5C0010-0000-4000-8000-000000000010}","dll_path":"C:\\lab\\shell-ext\\ShellExtHijack.dll","variant":"context"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"shellext_ctl","event":"dll.verify","session_id":"","task_id":"","rc":0,"msg":"self DLL verified: x64 PE32+ with DllGetClassObject/DllCanUnloadNow","handler_name":"CSKFLabShellExt","handler_clsid":"{7A5C0010-0000-4000-8000-000000000010}","dll_path":"C:\\lab\\shell-ext\\ShellExtHijack.dll","variant":"context","bytes":184320}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"shellext_ctl","event":"reg.backup","session_id":"","task_id":"","rc":0,"msg":"pre-registration registry state saved","handler_name":"CSKFLabShellExt","handler_clsid":"{7A5C0010-0000-4000-8000-000000000010}","dll_path":"C:\\lab\\shell-ext\\ShellExtHijack.dll","variant":"context","reg_path":"./shellex-state.json"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"shellext_ctl","event":"reg.write","session_id":"","task_id":"","rc":0,"msg":"InprocServer32 default value written","handler_name":"CSKFLabShellExt","handler_clsid":"{7A5C0010-0000-4000-8000-000000000010}","dll_path":"C:\\lab\\shell-ext\\ShellExtHijack.dll","variant":"context","reg_path":"HKCU\\Software\\Classes\\CLSID\\{7A5C0010-0000-4000-8000-000000000010}\\InprocServer32","bytes":78}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"shellext_ctl","event":"reg.write","session_id":"","task_id":"","rc":0,"msg":"star ContextMenuHandlers default value written","handler_name":"CSKFLabShellExt","handler_clsid":"{7A5C0010-0000-4000-8000-000000000010}","dll_path":"C:\\lab\\shell-ext\\ShellExtHijack.dll","variant":"context","reg_path":"HKCU\\Software\\Classes\\*\\shellex\\ContextMenuHandlers\\CSKFLabShellExt","bytes":76}
{"ts":"2026-12-23T08:00:00.160Z","level":"INFO","component":"shellext_ctl","event":"notify.sent","session_id":"","task_id":"","rc":0,"msg":"SHChangeNotify(SHCNE_ASSOCCHANGED) sent","handler_name":"CSKFLabShellExt","handler_clsid":"{7A5C0010-0000-4000-8000-000000000010}","dll_path":"C:\\lab\\shell-ext\\ShellExtHijack.dll","variant":"context"}
{"ts":"2026-12-23T08:00:00.170Z","level":"INFO","component":"shellext_ctl","event":"run.done","session_id":"","task_id":"","rc":0,"msg":"register completed; explorer restart or re-logon may be required","handler_name":"CSKFLabShellExt","handler_clsid":"{7A5C0010-0000-4000-8000-000000000010}","dll_path":"C:\\lab\\shell-ext\\ShellExtHijack.dll","variant":"context"}
```

条件：仅在已授权隔离靶场运行并查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；示例中的时间戳、路径、字节数与条数不是实测数据；`--log-level DEBUG` 不改变本卡当前事件集合。

检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 与扩展字段不含配置原文、现有注册表敏感值、DLL 内容与凭据；`reg.write`/`notify.sent` 对应的主机侧效果应以 Sysmon 12/13 与资源管理器行为为准，日志本身不构成系统审计证据。

| 退出码 | 短码 | 触发场景（本卡控制程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 只读校验通过；`--status` 查询完成（无论是否已注册）；`--notify` 成功；`--register` 写入并通知成功；`--cleanup` 恢复或保守清理成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值或空值；动作冲突；`--restart-explorer` 未配 `--cleanup`；`variant`、`log_level` 非枚举；`handler_name`/`handler_clsid`/`self_dll` 格式不符；显式 `--config`/`CSKF_CONFIG` 路径不存在；需要检查 DLL 时文件不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 配置/状态文件读取的非常见 I/O 失败；注册表操作的非权限错误；`--restart-explorer` 时快照或重新启动 `explorer.exe` 失败；`main` 兜底未预期异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；已知字段非字符串；受管注册表值为非字符串类型；DLL 非 x64、非 PE32+、无 DLL 标志或缺少导出；状态文件损坏、十六进制非法或与当前配置不匹配；`--register` 发现状态文件已存在；保守清理遇到不匹配值；32 位构建运行 |
| 4 | `E_PERM` | 配置文件/DLL/状态文件读取被拒；`RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteValueW` 返回 `ERROR_ACCESS_DENIED`(5) 或 `ERROR_PRIVILEGE_NOT_HELD`(1314)；状态文件创建被拒 |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /LD ShellExtHijack.cpp /Fe:ShellExtHijack.dll /link ole32.lib advapi32.lib shell32.lib uuid.lib`（自备 Shell 扩展 DLL）；`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /DCSKF_BUILD_CONTROL_EXE ShellExtHijack.cpp /Fe:ShellExtControl.exe /link ole32.lib advapi32.lib shell32.lib uuid.lib`（控制程序；MSVC 19.3x、Windows SDK 10.0.22621；编译产物、`.obj` 与 `.lib` 不提交，可用 `dumpbin /exports ShellExtHijack.dll` 核对两个导出）。

校验：`ShellExtControl.exe --selftest`（需与刚构建的 `ShellExtHijack.dll` 同目录或 `--self-dll` 指向它；只读，期望 `stdout` 末行为 `selftest ok: ... no_registry_write=1` 且退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>selftest.jsonl` 后 `jq -c . selftest.jsonl`；随后在隔离测试机依次跑 `--register`、右键观察、`--status`、`--cleanup --restart-explorer`；本卡未在实机运行）。

## 代码单元

源码按职责分为 19 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// ShellExtHijack.cpp 第 n/19 段` 注释）即得单源文件 `ShellExtHijack.cpp`。第 1 段为共享头，第 2–15 段位于 `#ifdef CSKF_BUILD_CONTROL_EXE` 分支（控制程序 EXE），第 16–19 段位于 `#else` 分支（默认 DLL 构建），最后一段以 `#endif` 结束。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节编写，每个函数上方写明用途、输入输出与失败分支，分支、API 标志与回滚步骤逐处注释。

### 1. 文件头、双构建开关与共享声明

本段给出 `ShellExtHijack.cpp` 的用途、编译前提、头文件与链接库、五个编译期默认宏、全局上限常量，以及控制程序分支的 `CardError` 与扩展日志上下文 `LogCtx`。段尾的 `#ifdef CSKF_BUILD_CONTROL_EXE` 打开控制程序分支，直到第 16 段的 `#else` 才切换到 DLL 分支。

```cpp
// ShellExtHijack.cpp 第 1/19 段：文件头、双构建开关与共享声明
// ShellExtHijack.cpp —— R-C2X-232 Shell 扩展处理程序劫持（仅隔离测试机自备 DLL）
// 用途：默认构建为自备 Shell 扩展 DLL（IShellExtInit+IContextMenu，兼有 IExtractIconW/IPersistFile 变体）；
//       定义 CSKF_BUILD_CONTROL_EXE 时同一源文件构建控制台工具，负责四层配置、HKCU 注册表备份/写入/恢复与 SHChangeNotify。
// 输入：控制台工具 --config/CSKF_CONFIG（D02 四层）、--handler-name、--handler-clsid、--self-dll、--variant、--log-level；
//       动作 --selftest（默认）| --register | --status | --notify | --cleanup [--restart-explorer]。
// 依赖：Windows SDK 10.0.22621、ole32.lib、advapi32.lib、shell32.lib、uuid.lib、MSVC 19.3x x64；不依赖自定义头文件。
// 输出：控制台工具 stderr 输出 D02 JSON Lines，stdout 仅 --help/--selftest/--status 摘要，退出码 0-4；
//       DLL 调试信息只走 OutputDebugStringW，不写文件、不联网、不执行外部命令。
// 边界：只写 HKCU\Software\Classes 下由 <HANDLER_NAME> 与 <HANDLER_CLSID> 派生的键，不写 HKLM；
//       不提交编译产物、日志与真实凭据；不会加载或运行非本卡自备 DLL。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <objbase.h>
#include <shlobj.h>
#include <shellapi.h>
#include <tlhelp32.h>
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <cwctype>
#include <exception>
#include <map>
#include <new>
#include <string>
#include <vector>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "shell32.lib")
#pragma comment(lib, "uuid.lib")
// 编译期默认宏（D02 第 2.1、6.1 节最低优先级）；GUID 为自建测试标识，不对应任何真实组件。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_HANDLER_NAME_DEFAULT
#define CSKF_HANDLER_NAME_DEFAULT "CSKFLabShellExt"
#endif
#ifndef CSKF_HANDLER_CLSID_DEFAULT
#define CSKF_HANDLER_CLSID_DEFAULT "7A5C0010-0000-4000-8000-000000000010"
#endif
#ifndef CSKF_SELF_DLL_DEFAULT
#define CSKF_SELF_DLL_DEFAULT "./ShellExtHijack.dll"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 全局上限：配置 1 MiB、DLL 读取 64 MiB、路径 260 字符；状态文件固定在当前工作目录。
constexpr DWORD kMaxConfigBytes = 1048576;
constexpr DWORD kMaxDllBytes = 64u * 1024u * 1024u;
constexpr size_t kMaxPathChars = 260;
constexpr const char* kStateFile = "./shellex-state.json";
#ifdef CSKF_BUILD_CONTROL_EXE
// CardError：受控异常，code 取 D02 第 5.1 节退出码 0-4，shortCode 取 5.2 节短码，detail 写入 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
// LogCtx：本卡声明的 5 个扩展日志字段，取占位符值或自建路径；由 emitLog 按非空追加，不输出空字段。
struct LogCtx {
    std::string handler_name, handler_clsid, dll_path, variant, reg_path;
};
```

条件：见卡头前提；本段仅编译期声明，需在包含 Windows 头文件前定义 `WIN32_LEAN_AND_MEAN`、`NOMINMAX`、`_WIN32_WINNT`；默认 GUID、路径与处理器名均为隔离靶场自建值。

检测/噪声：无独立行为，随主流程（配置合并、注册表事务与 DLL 导出）触发；只有编译期声明与静态常量，不产生注册表、文件、进程或镜像加载事件。

### 2. 控制程序：日志级别、JSON Lines 输出与 Win32 文本辅助

本段在控制程序分支内实现 `stderr` 的 D02 JSON Lines 输出与文本辅助：`levelOf` 映射级别阈值，`jsonEscape` 转义字段，`utcNow` 生成 UTC 毫秒时间戳，`emitLog` 按阈值写出固定字段与 `LogCtx` 扩展字段，`utf8ToWide`/`wideToUtf8` 在 UTF-8 与 UTF-16 间转换，`winErr` 格式化 Win32 错误码。日志写失败不影响流程与退出码。

```cpp
// ShellExtHijack.cpp 第 2/19 段：控制程序日志级别、JSON Lines 输出与 Win32 文本辅助
namespace {
// 日志阈值 0=DEBUG,1=INFO,2=WARN,3=ERROR；低于阈值的日志直接丢弃
int g_logLevel = 1;
// levelOf：把级别名映射为阈值，非法名返回 -1 由配置校验按 E_ARG 拒绝
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，不输出外层引号
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        // 引号与反斜杠前补反斜杠；可打印字节与 UTF-8 多字节原样保留
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        // 其余控制字符转成 \u00XX
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳（固定带 Z），供每行日志的 ts 字段使用
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    // 拆分秒与毫秒；gmtime_s 按 UTC 展开日历字段
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：按 D02 第 4 节向 stderr 写单行 JSON Lines；lvl 为级别阈值，rc 为 0-4 分类值。
// 固定字段必出；err/bytes/duration_ms 与 LogCtx 的 5 个扩展字段仅非空/非负时追加，写失败不改退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1,
             const LogCtx* ctx = nullptr, long long duration_ms = -1) {
    // 小于当前阈值直接返回，避免 DEBUG 细节进入 INFO 级日志
    if (lvl < g_logLevel) return;
    // 先拼固定字段；session_id/task_id 按本卡无会话上下文固定为空串
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"shellext_ctl\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选字段按需追加并同样限长 256
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    // 5 个扩展字段仅输出非空项，避免 null 占位
    if (ctx) {
        if (!ctx->handler_name.empty()) line += ",\"handler_name\":\"" + jsonEscape(ctx->handler_name) + "\"";
        if (!ctx->handler_clsid.empty()) line += ",\"handler_clsid\":\"" + jsonEscape(ctx->handler_clsid) + "\"";
        if (!ctx->dll_path.empty()) line += ",\"dll_path\":\"" + jsonEscape(ctx->dll_path) + "\"";
        if (!ctx->variant.empty()) line += ",\"variant\":\"" + jsonEscape(ctx->variant) + "\"";
        if (!ctx->reg_path.empty()) line += ",\"reg_path\":\"" + jsonEscape(ctx->reg_path) + "\"";
    }
    // 写 stderr 并立即刷新；写失败不改变流程与退出码
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// utf8ToWide：UTF-8 文本转 UTF-16；输入非法字节序列返回空串，调用方按 E_ARG 拒绝
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                        static_cast<int>(s.size()), &w[0], n);
    return w;
}
// wideToUtf8：UTF-16 路径/注册表值转 UTF-8 用于日志与状态文件；空输入返回空串
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                                nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                        &s[0], n, nullptr, nullptr);
    return s;
}
// winErr：把 Win32 错误码格式化为稳定短文本，不依赖本地化 FormatMessage
std::string winErr(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
```

条件：见卡头前提；本段另需可写 `stderr`，写失败被忽略；日志上限按 D02 第 4.1 节（单条 ≤4 KiB，msg/err 均截断到 256 字节）。

检测/噪声：本段只有声明与日志写出；`emitLog` 产生 `stderr` JSON Lines（程序自产记录，非系统遥测），不写配置原文、DLL 内容或注册表敏感值。

### 3. 控制程序：JSON 游标与字符串/数字词法

本段实现 `JsonCursor`：`ws` 跳过空白，`lit` 匹配 `true/false/null`，`hex4` 与 `appendUtf8` 处理 `\uXXXX` 转义与代理对，`parseString` 校验字符串转义，`digits`/`parseNumber` 按 RFC 8259 校验数值语法。它只做词法游标与校验，不构造 DOM，供第 4 段 `MiniJson` 复用。

```cpp
// ShellExtHijack.cpp 第 3/19 段：控制程序 JSON 游标与字符串/数字词法
// JsonCursor：RFC 8259 子集的最小词法游标；s 为外部文本引用，p 为当前位置，depth 限制嵌套深度防栈耗尽。
struct JsonCursor {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    explicit JsonCursor(const std::string& t) : s(t) {}
    // ws：跳过 JSON 允许的空白字符，不移动其他字符
    void ws() {
        while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p;
    }
    // lit：匹配 true/false/null 字面量；成功前移游标，失败不移动
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s.compare(p, n, v) != 0) return false;
        p += n;
        return true;
    }
    // hex4：读取 4 位十六进制码元写入 out；不足 4 位或含非十六进制字符返回 false
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++];
            // 兼容大小写十六进制，非法字符记 -1
            int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                    (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                    (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把 \uXXXX 解码后的码点按 1-4 字节 UTF-8 写入 out
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        // 先写后续字节，每个字节为 10xxxxxx 形式
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        // 再写首字节，n 字节前缀分别对应 0x00/0xC0/0xE0/0xF0
        o += static_cast<char>(((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF)) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析 JSON 双引号字符串并解码转义；未闭合、控制字符、非法转义或孤立代理项返回 false
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false; // 原始控制字符非法
            // 普通字节（含 UTF-8 多字节序列）原样追加
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            // 单字符转义：引号、反斜杠、斜杠与原 JSON 空白控制符
            if (e == '"' || e == '\\' || e == '/') { out += e; continue; }
            if (e == 'b') { out += '\b'; continue; }
            if (e == 'f') { out += '\f'; continue; }
            if (e == 'n') { out += '\n'; continue; }
            if (e == 'r') { out += '\r'; continue; }
            if (e == 't') { out += '\t'; continue; }
            if (e != 'u') return false; // 未知转义
            unsigned int cp = 0;
            if (!hex4(cp)) return false;
            // 高位代理必须紧跟 \u 低位代理，合并为补充平面码点；孤立低代理直接拒绝
            if (cp >= 0xD800 && cp <= 0xDBFF) {
                if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                p += 2;
                unsigned int lo = 0;
                if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
            } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
            appendUtf8(out, cp);
        }
        return false; // 字符串未闭合
    }
    // digits：消费至少一位十进制数字，返回是否成功，供数值词法复用
    bool digits() {
        if (p >= s.size() || !std::isdigit(static_cast<unsigned char>(s[p]))) return false;
        while (p < s.size() && std::isdigit(static_cast<unsigned char>(s[p]))) ++p;
        return true;
    }
    // parseNumber：校验可选负号、整数、小数与指数；禁止前导零，不转换数值，只验证语法
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        // 整数部分：单个 0 或以非零数字开头
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;
        // 小数部分与指数部分按 RFC 8259 校验
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
};
```

条件：见卡头前提；本段为纯内存词法，输入文本由第 6 段限制在 1 MiB 内并已排除 UTF-8 BOM，`JsonCursor` 持有文本引用，解析期间文本必须保持有效。

检测/噪声：无独立行为，随主流程（配置合并）触发；不产生文件、网络、注册表或镜像加载事件。

### 4. 控制程序：MiniJson 顶层对象解析与字段类型标记

本段在 `JsonCursor` 之上实现 `MiniJson`：顶层必须是对象，拒绝重复键与尾随内容；字符串字段存入 `fields[key]`（`isString=true` 并解码转义），非字符串字段仍递归做完整语法校验后标记 `isString=false`，以便上层把语法错误归 `E_JSON`、字段类型错误归 `E_VERIFY`。嵌套深度超过 64 直接拒绝。

```cpp
// ShellExtHijack.cpp 第 4/19 段：控制程序 MiniJson 顶层对象解析与字段类型标记
// JsonField：记录每个顶层字段是否为字符串；非字符串值也完整做语法校验，供上层区分 E_JSON 与 E_VERIFY。
struct JsonField { bool isString = false; std::string value; };
// MiniJson：在 JsonCursor 之上实现 RFC 8259 子集；顶层必须是对象，重复键拒绝，嵌套深度超过 64 拒绝。
struct MiniJson : public JsonCursor {
    std::map<std::string, JsonField> fields;
    explicit MiniJson(const std::string& t) : JsonCursor(t) {}
    // parseValue：递归校验任意 JSON 值（对象、数组、字符串、字面量、数值）；成功返回 true 并前移游标
    bool parseValue() {
        if (++depth > 64) { --depth; return false; } // 嵌套过深视为非法，避免栈耗尽
        ws();
        bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            // 对象：键值对循环，拒绝缺少冒号与尾随逗号
            if (c == '{') {
                ++p; ws();
                if (p < s.size() && s[p] == '}') { ++p; ok = true; }
                else for (;;) {
                    ws();
                    std::string k;
                    if (!parseString(k)) break;
                    ws();
                    if (p >= s.size() || s[p++] != ':') break;
                    if (!parseValue()) break;
                    ws();
                    if (p >= s.size()) break;
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; ok = true; break; }
                    break;
                }
            // 数组：逐元素递归校验，允许空数组
            } else if (c == '[') {
                ++p; ws();
                if (p < s.size() && s[p] == ']') { ++p; ok = true; }
                else for (;;) {
                    if (!parseValue()) break;
                    ws();
                    if (p >= s.size()) break;
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == ']') { ++p; ok = true; break; }
                    break;
                }
            // 字符串、字面量、数值分支
            } else if (c == '"') {
                std::string tmp;
                ok = parseString(tmp);
            } else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    // parseTopObject：解析顶层对象，把字符串值原样存入 fields，非字符串值仅校验语法并标记 isString=false
    bool parseTopObject() {
        if (p >= s.size() || s[p] != '{') return false; // 顶层必须是对象
        ++p; ws();
        if (p < s.size() && s[p] == '}') { ++p; return true; } // 空对象合法
        for (;;) {
            ws();
            std::string key;
            if (!parseString(key)) return false;
            // 重复键按 E_JSON 拒绝，与 D02 第 3.2 节一致
            if (fields.find(key) != fields.end()) return false;
            ws();
            if (p >= s.size() || s[p++] != ':') return false;
            ws();
            JsonField f{};
            if (p < s.size() && s[p] == '"') {
                if (!parseString(f.value)) return false;
                f.isString = true;
            } else {
                // 非字符串值仍完整校验，用于后续按字段类型归 E_VERIFY
                if (!parseValue()) return false;
                f.isString = false;
            }
            fields.emplace(key, std::move(f));
            ws();
            if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; return true; }
            return false; // 既非逗号也非右花括号
        }
    }
    // parse：完整解析入口；要求顶层对象后无尾随内容
    bool parse() {
        ws();
        if (!parseTopObject()) return false;
        ws();
        return p == s.size();
    }
};
```

条件：见卡头前提；本段要求输入已通过第 6 段的大小、BOM 与 UTF-8 检查；`MiniJson` 持有文本引用，调用期间文本对象必须存活（调用方把文本保存在局部 `std::string` 中）。

检测/噪声：无独立行为，随主流程（配置合并）触发；纯内存解析，不产生文件、网络、注册表或镜像加载事件。

### 5. 控制程序：命令行选项、动作互斥与用法

本段定义 `Options` 保存命令行显式覆盖值、动作标记与 `--restart-explorer` 开关，`usage` 打印用途、选项与隔离默认值，`parseArgs` 顺序扫描 `argv`：支持 `--config`、`--handler-name`、`--handler-clsid`、`--self-dll`、`--variant`、`--log-level`、五个互斥动作与 `--help`。缺值、空值、未知参数、动作冲突、`--restart-explorer` 未配 `--cleanup` 均抛 `CardError(1,"E_ARG")`；无动作时默认 `--selftest`。

```cpp
// ShellExtHijack.cpp 第 5/19 段：控制程序命令行选项、动作互斥与用法
// Options：命令行解析结果；字段值为空串表示该覆盖项未提供，由后续四层合并回退到环境变量/JSON/默认宏。
struct Options {
    std::string configPath, handlerName, handlerClsid, selfDll, logLevel, variant;
    bool help = false;
    bool actSelftest = false, actRegister = false, actStatus = false, actNotify = false, actCleanup = false;
    bool restartExplorer = false;
};
// usage：向 stdout 打印控制程序用途、全部选项、隔离默认值与安全提示；无输入、无返回值。
void usage() {
    std::printf("ShellExtHijack control tool (R-C2X-232, isolated lab only)\n"
                "  --config <file>         JSON config (D02: CLI > env > JSON > macro, default ./cskf.json)\n"
                "  --handler-name <name>   ContextMenuHandlers subkey name (default CSKFLabShellExt)\n"
                "  --handler-clsid <guid>  8-4-4-4-12 GUID (default 7A5C0010-0000-4000-8000-000000000010)\n"
                "  --self-dll <path>       self-built x64 shell extension DLL (default ./ShellExtHijack.dll)\n"
                "  --variant <v>           context|icon|both (default context)\n"
                "  --log-level <L>         DEBUG|INFO|WARN|ERROR (default INFO)\n"
                "  --selftest              read-only config/PE/registry check (default action)\n"
                "  --register              back up state, write HKCU keys, call SHChangeNotify\n"
                "  --status                read-only show managed HKCU slots and match flags\n"
                "  --notify                only call SHChangeNotify(SHCNE_ASSOCCHANGED)\n"
                "  --cleanup               restore from state file, else conservative value-match delete\n"
                "  --restart-explorer      with --cleanup: terminate and restart explorer.exe (lab only)\n"
                "  --help                  print this message and exit 0\n");
}
// parseArgs：扫描 argv 并返回 Options；--help 立即返回 Help 标记；非法参数统一抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, char** argv) {
    Options o;
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        // need：取下一个参数作为值；缺失或空串按 E_ARG 使参数错误退出
        auto need = [&](const char* name) -> std::string {
            if (i + 1 >= argc || !argv[i + 1] || !argv[i + 1][0])
                throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
            return argv[++i];
        };
        // --help 不解析其余选项，直接由调用方打印用法并退出 0
        if (a == "--help") { o.help = true; return o; }
        // 字段覆盖选项：原样记录，格式与范围在第 7 段统一校验
        else if (a == "--config") o.configPath = need("--config");
        else if (a == "--handler-name") o.handlerName = need("--handler-name");
        else if (a == "--handler-clsid") o.handlerClsid = need("--handler-clsid");
        else if (a == "--self-dll") o.selfDll = need("--self-dll");
        else if (a == "--log-level") o.logLevel = need("--log-level");
        else if (a == "--variant") o.variant = need("--variant");
        // 动作标记；互斥性在循环结束后统一判断
        else if (a == "--selftest") o.actSelftest = true;
        else if (a == "--register") o.actRegister = true;
        else if (a == "--status") o.actStatus = true;
        else if (a == "--notify") o.actNotify = true;
        else if (a == "--cleanup") o.actCleanup = true;
        else if (a == "--restart-explorer") o.restartExplorer = true;
        else throw CardError(1, "E_ARG", "unknown argument: " + a); // 拼写错误不静默忽略
    }
    int actions = (o.actSelftest ? 1 : 0) + (o.actRegister ? 1 : 0) + (o.actStatus ? 1 : 0) +
                  (o.actNotify ? 1 : 0) + (o.actCleanup ? 1 : 0);
    // 多个动作同时给出会改变预期行为，按参数错误拒绝
    if (actions > 1) throw CardError(1, "E_ARG", "actions are mutually exclusive");
    if (actions == 0) o.actSelftest = true; // 默认只读自检，不产生任何注册表写入
    // 重启资源管理器仅作为清理的可选收尾，单独出现时拒绝
    if (o.restartExplorer && !o.actCleanup)
        throw CardError(1, "E_ARG", "--restart-explorer requires --cleanup");
    return o;
}
```

条件：见卡头前提；本段只读 `argv`，不访问文件、注册表或环境变量；`--help` 在参数解析阶段即返回，不读取配置。

检测/噪声：无独立行为，随主流程触发；仅打印 `--help` 文本到 `stdout` 或抛出受控错误，不产生系统状态改动。

### 6. 控制程序：配置模型、UTF-8 校验、字段格式与严格文件读取

本段定义运行配置结构 `Config`，实现 RFC 3629 UTF-8 校验 `validUtf8`、GUID 规范化 `normalizeClsid`（接受带或不带花括号，输出 `{大写}`）、处理器名/变体/DLL 路径格式校验，以及 `envOrEmpty` 与严格文本读取 `readTextFile`（1 MiB 上限、拒绝 BOM/空文件/非 UTF-8；显式路径缺失抛 `E_ARG`，默认缺失返回 `false`，读取被拒抛 `E_PERM`）。

```cpp
// ShellExtHijack.cpp 第 6/19 段：控制程序配置模型、UTF-8 校验、字段格式与严格文件读取
// Config：合并并校验后的运行配置；同时保留 UTF-8 文本与 Win32 宽字符形式。
struct Config {
    std::string handler_name;       // ContextMenuHandlers 子键名
    std::string handler_clsid;      // 规范化大写并带花括号的 {GUID}
    std::string self_dll;           // 配置或命令行给出的 DLL 路径原值
    std::string self_dll_abs_utf8;  // 解析后的绝对路径（UTF-8，写日志与注册表）
    std::wstring self_dll_abs;      // 绝对路径（UTF-16，写注册表）
    std::string variant;            // context | icon | both
    std::string log_level;          // DEBUG/INFO/WARN/ERROR
    std::string config_path;
    bool config_loaded = false;
};
// validUtf8：按 RFC 3629 校验字节串是否为合法 UTF-8，拒绝截断、非法续字节、过长编码、越界与代理区码点
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; } // ASCII 单字节直接跳过
        // 按首字节高位判断序列长度，非法首字节长度记 0
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n); // 首字节有效位作为码点初值
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false; // 续字节必须形如 10xxxxxx
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、超过 U+10FFFF 与 UTF-16 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// normalizeClsid：接受带或不带花括号的 GUID 文本，校验 8-4-4-4-12 并规范为 {大写}；非法返回空串
std::string normalizeClsid(const std::string& raw) {
    std::string s = raw;
    // 允许调用方带花括号或省略，统一剥离后再按 36 字符校验
    if (s.size() == 38 && s.front() == '{' && s.back() == '}') s = s.substr(1, 36);
    if (s.size() != 36) return {};
    for (int i = 0; i < 36; ++i) {
        // 固定位置必须是连字符，其余必须是十六进制字符
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (s[i] != '-') return {};
            continue;
        }
        if (!std::isxdigit(static_cast<unsigned char>(s[i]))) return {};
        s[i] = static_cast<char>(std::toupper(static_cast<unsigned char>(s[i])));
    }
    return "{" + s + "}";
}
// validHandlerName：子键名 1-64 字符，仅允许 [A-Za-z0-9_-]，避免空格、反斜杠与点号造成路径歧义
bool validHandlerName(const std::string& s) {
    if (s.empty() || s.size() > 64) return false;
    for (unsigned char c : s) {
        if (!(std::isalnum(c) || c == '_' || c == '-')) return false;
    }
    return true;
}
// validVariant：仅接受 context（菜单处理器）、icon（图标处理器）与 both
bool validVariant(const std::string& s) {
    return s == "context" || s == "icon" || s == "both";
}
// validDllPathText：路径长度 1-260、扩展名 .dll、不含控制字符/引号/通配符/重定向符号与 .. 穿越段
bool validDllPathText(const std::string& s) {
    if (s.empty() || s.size() > kMaxPathChars) return false;
    for (unsigned char c : s) {
        if (c < 0x20) return false;
        if (c == '"' || c == '*' || c == '?' || c == '<' || c == '>' || c == '|') return false;
    }
    if (s.find("..") != std::string::npos) return false; // 拒绝相对穿越段
    if (s.size() < 5) return false;
    // 扩展名比较忽略大小写，只接受 .dll
    std::string ext = s.substr(s.size() - 4);
    for (char& c : ext) c = static_cast<char>(std::tolower(static_cast<unsigned char>(c)));
    return ext == ".dll";
}
// envOrEmpty：读取 CSKF_<NAME> 环境变量；空值视为未设置，返回空串
std::string envOrEmpty(const char* name) {
    const char* v = std::getenv(name);
    return (v && *v) ? std::string(v) : std::string();
}
// readTextFile：以 UTF-8 严格读取配置/状态文本；默认路径缺失返回 false，显式路径缺失抛 E_ARG。
// 上限 1 MiB；拒绝 BOM、空文件、非 UTF-8；读取被拒归 E_PERM，其余 I/O 失败归 E_INTERNAL。
bool readTextFile(const std::string& path, bool explicitFlag, std::string& out) {
    std::wstring wpath = utf8ToWide(path);
    if (wpath.empty()) throw CardError(1, "E_ARG", "config path is not valid UTF-8");
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitFlag) throw CardError(1, "E_ARG", "explicit config or state file not found");
            return false; // 默认配置缺失跳过文件层
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    std::string data;
    char buf[4096];
    DWORD got = 0;
    for (;;) {
        // 分块读入，超过 1 MiB 立即中止，避免超大文件进入内存
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "config read failed: " + winErr(e));
        }
        if (got == 0) break;
        data.append(buf, got);
        if (data.size() > kMaxConfigBytes) {
            CloseHandle(h);
            throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        }
    }
    CloseHandle(h);
    // D02 第 3.2 节：BOM、空文件与非 UTF-8 均拒绝，格式类错误归 E_JSON
    if (data.size() >= 3 && static_cast<unsigned char>(data[0]) == 0xEF &&
        static_cast<unsigned char>(data[1]) == 0xBB && static_cast<unsigned char>(data[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config has UTF-8 BOM");
    if (data.find_first_not_of(" \t\r\n") == std::string::npos)
        throw CardError(3, "E_JSON", "config is empty");
    if (!validUtf8(data)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    out = std::move(data);
    return true;
}
```

条件：见卡头前提；本段只做内存校验与一次只读文件打开；`readTextFile` 对默认配置缺失静默返回 `false`（由第 7 段记 WARN），对 `./shellex-state.json` 这类显式文件缺失按 `E_ARG` 拒绝。

检测/噪声：读取配置会访问文件系统（若主机审计/EDR 开启文件访问审计可能产生读取记录），不写文件、不联网、不写注册表；错误消息只含短码与字段名，不打印配置正文。

### 7. 控制程序：四层配置合并与运行配置构建

本段实现 D02 第 2、3、6 节的配置注入：`loadConfig` 先按 `--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT` 解析路径，读取并严格解析 JSON（`MiniJson`），再按命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏合并 `handler_name`、`handler_clsid`、`self_dll`、`variant`、`log_level`；逐项校验后解析 `<SELF_DLL>` 的绝对路径、设置日志阈值，记录未知字段与默认配置缺失 WARN，最后输出 `config.loaded` 摘要。`baseCtx` 构造配置级日志扩展字段。

```cpp
// ShellExtHijack.cpp 第 7/19 段：控制程序四层配置合并与运行配置构建
// baseCtx：构造日志扩展字段上下文，固定填入处理器名、规范化 CLSID、绝对 DLL 路径与变体。
LogCtx baseCtx(const Config& c) {
    LogCtx x;
    x.handler_name = c.handler_name;
    x.handler_clsid = c.handler_clsid;
    x.dll_path = c.self_dll_abs_utf8;
    x.variant = c.variant;
    return x;
}
// isKnownConfigField：白名单字段；未知字段只记字段名 WARN，不打印值。
bool isKnownConfigField(const std::string& k) {
    return k == "handler_name" || k == "handler_clsid" || k == "self_dll" ||
           k == "variant" || k == "log_level";
}
// loadConfig：按 命令行 > CSKF_* 环境变量 > JSON 字段 > 编译期默认宏 合并配置并校验；返回最终配置。
// 失败分支：JSON 语法/编码/重复键/顶层层级 E_JSON(3)；已知 JSON 字段非字符串 E_VERIFY(3)；
//           格式、枚举与相对路径问题 E_ARG(1)；权限与 I/O 由 readTextFile 抛出。
Config loadConfig(const Options& o) {
    const std::string envCfg = envOrEmpty("CSKF_CONFIG");
    // 配置路径优先级：--config > CSKF_CONFIG > CSKF_CONFIG_DEFAULT；前两者存在即视为显式路径
    std::string path = !o.configPath.empty() ? o.configPath :
                       (!envCfg.empty() ? envCfg : CSKF_CONFIG_DEFAULT);
    bool explicitPath = !o.configPath.empty() || !envCfg.empty();
    std::string text;
    bool loaded = readTextFile(path, explicitPath, text);
    std::map<std::string, JsonField> fields;
    if (loaded) {
        MiniJson mj(text);
        // 语法错误、重复键、非对象顶层或无尾随内容失败均归 E_JSON
        if (!mj.parse())
            throw CardError(3, "E_JSON", "config JSON syntax error, duplicate key or non-object top level");
        fields = std::move(mj.fields);
    }
    // pick：按四层优先级取单个字段；JSON 字段类型不是字符串时归 E_VERIFY
    auto pick = [&](const std::string& cli, bool hasCli, const char* envName,
                    const char* key, const char* def) -> std::string {
        if (hasCli) return cli; // 命令行优先级最高，空值已在 parseArgs 拒绝
        std::string ev = envOrEmpty(envName);
        if (!ev.empty()) return ev; // 非空环境变量次之
        auto it = fields.find(key);
        if (it != fields.end()) {
            if (!it->second.isString)
                throw CardError(3, "E_VERIFY", std::string("config field must be string: ") + key);
            return it->second.value;
        }
        return def; // 四层都未提供时用编译期默认宏
    };
    Config c;
    c.handler_name = pick(o.handlerName, !o.handlerName.empty(), "CSKF_HANDLER_NAME",
                          "handler_name", CSKF_HANDLER_NAME_DEFAULT);
    std::string rawClsid = pick(o.handlerClsid, !o.handlerClsid.empty(), "CSKF_HANDLER_CLSID",
                                "handler_clsid", CSKF_HANDLER_CLSID_DEFAULT);
    c.self_dll = pick(o.selfDll, !o.selfDll.empty(), "CSKF_SELF_DLL",
                      "self_dll", CSKF_SELF_DLL_DEFAULT);
    c.log_level = pick(o.logLevel, !o.logLevel.empty(), "CSKF_LOG_LEVEL",
                       "log_level", CSKF_LOG_LEVEL_DEFAULT);
    c.variant = pick(o.variant, !o.variant.empty(), "CSKF_VARIANT", "variant", "context");
    // 逐项校验格式；失败统一归 E_ARG(1)，由 main 输出 fatal
    if (!validHandlerName(c.handler_name))
        throw CardError(1, "E_ARG", "handler_name must be 1-64 chars of [A-Za-z0-9_-]");
    c.handler_clsid = normalizeClsid(rawClsid);
    if (c.handler_clsid.empty())
        throw CardError(1, "E_ARG", "handler_clsid must be 8-4-4-4-12 hex GUID");
    if (!validDllPathText(c.self_dll))
        throw CardError(1, "E_ARG", "self_dll must be a <=260 char .dll path without traversal or wildcards");
    if (!validVariant(c.variant))
        throw CardError(1, "E_ARG", "variant must be context, icon or both");
    int lvl = levelOf(c.log_level.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR");
    // 解析绝对路径：写注册表必须用绝对路径，避免 explorer 按自身工作目录解析 DLL 失败
    std::wstring rawWide = utf8ToWide(c.self_dll);
    if (rawWide.empty()) throw CardError(1, "E_ARG", "self_dll is not valid UTF-8");
    wchar_t full[1024] = {};
    DWORD n = GetFullPathNameW(rawWide.c_str(), 1024, full, nullptr);
    if (n == 0 || n >= 1024) throw CardError(1, "E_ARG", "cannot resolve self_dll to absolute path");
    c.self_dll_abs = full;
    // 解析后仍受 260 字符上限约束，避免超出 InprocServer32 路径约定
    if (c.self_dll_abs.size() > kMaxPathChars)
        throw CardError(1, "E_ARG", "resolved self_dll exceeds 260 chars");
    c.self_dll_abs_utf8 = wideToUtf8(c.self_dll_abs);
    if (c.self_dll_abs_utf8.empty())
        throw CardError(1, "E_ARG", "resolved self_dll is not valid UTF-8");
    c.config_path = path;
    c.config_loaded = loaded;
    g_logLevel = lvl; // 校验通过后应用日志阈值，后续 WARN/INFO 才按最终级别过滤
    // 未知字段只记字段名 WARN；map 按字典序遍历，输出顺序可复现
    for (const auto& kv : fields)
        if (!isKnownConfigField(kv.first))
            emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + kv.first);
    if (!loaded)
        emitLog(2, "WARN", "config.default_missing", 0, "default config missing; defaults used");
    LogCtx ctx = baseCtx(c);
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: handler=" + c.handler_name + " clsid=" + c.handler_clsid +
            " variant=" + c.variant + " log_level=" + c.log_level +
            " json_loaded=" + (loaded ? "true" : "false"), nullptr, -1, &ctx);
    return c;
}
```

条件：见卡头前提；配置路径与默认值仅用于隔离靶场或临时目录；合并过程只读环境变量与内存 JSON，不修改全局环境、不写文件、不写注册表。

检测/噪声：配置加载读取一个可选文件并写 `stderr` JSON Lines（`config.loaded` 与可选 WARN）；`config.unknown_field` 仅含字段名，不包含值；纯本地操作，无网络流量、无监听端口。

### 8. 控制程序：注册表槽位与读写删除辅助

本段定义五个受管注册表路径 `RegPaths` 与 `RegValue`，实现 `readRegString`（`valueName=nullptr` 表示默认值，非字符串类型只记录 `type` 不读内容）、`writeRegString`（`RegCreateKeyExW` + `RegSetValueExW`，数据含结尾 NUL）、`deleteRegValue` 与 `deleteKeyIfEmpty`。路径全部相对 `HKEY_CURRENT_USER`，拒绝访问与权限不足归 `E_PERM`，其他注册表错误归 `E_INTERNAL`。

```cpp
// ShellExtHijack.cpp 第 8/19 段：控制程序注册表槽位与读写删除辅助
// RegPaths：本卡管理的 HKCU 路径（相对 HKEY_CURRENT_USER，均以 Software\Classes 开头）。
struct RegPaths {
    std::wstring star;         // *\shellex\ContextMenuHandlers\<HANDLER_NAME>
    std::wstring dir;          // Directory\shellex\ContextMenuHandlers\<HANDLER_NAME>
    std::wstring clsid_parent; // CLSID\{HANDLER_CLSID}
    std::wstring inproc;       // clsid_parent\InprocServer32
    std::wstring icon;         // Folder\shellex\IconHandler（共享键）
};
// makeRegPaths：由已校验配置派生五个注册表路径；handlers/CLSID 来自配置而非硬编码。
RegPaths makeRegPaths(const Config& c) {
    std::wstring name = utf8ToWide(c.handler_name);
    std::wstring clsid = utf8ToWide(c.handler_clsid);
    RegPaths p;
    // 通配文件类 * 与文件夹类 Directory 各登记一个具名处理器子键；默认值稍后写 {CLSID}
    p.star = L"Software\\Classes\\*\\shellex\\ContextMenuHandlers\\" + name;
    p.dir = L"Software\\Classes\\Directory\\shellex\\ContextMenuHandlers\\" + name;
    // COM 类注册路径与图标处理器共享键
    p.clsid_parent = L"Software\\Classes\\CLSID\\" + clsid;
    p.inproc = p.clsid_parent + L"\\InprocServer32";
    p.icon = L"Software\\Classes\\Folder\\shellex\\IconHandler";
    return p;
}
// hkcuDisplay：把相对子键格式化成日志展示路径，仅用于日志/状态文件，不参与 API 调用。
std::string hkcuDisplay(const std::wstring& sub) { return "HKCU\\" + wideToUtf8(sub); }
// RegValue：一个注册表值的存在性、类型与字符串内容；keyOpen 记录父键读取前是否存在。
struct RegValue {
    bool keyOpen = false;
    bool exists = false;
    DWORD type = 0;
    std::wstring value;
};
// readRegString：读取 HKCU 子键下指定值（valueName 为 nullptr 表示默认值）；非字符串类型只记 type 不读内容。
// 键或值不存在返回空结构；读取被拒归 E_PERM，其它错误归 E_INTERNAL。
RegValue readRegString(HKEY root, const std::wstring& subkey, const wchar_t* valueName) {
    RegValue out;
    HKEY h = nullptr;
    LSTATUS st = RegOpenKeyExW(root, subkey.c_str(), 0, KEY_QUERY_VALUE, &h);
    // 键不存在不是错误，返回 keyOpen=false；权限与非不存在错误按 D02 分类
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return out;
    if (st == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "registry read denied: " + hkcuDisplay(subkey));
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "registry open failed: " + winErr(static_cast<DWORD>(st)));
    out.keyOpen = true;
    DWORD type = 0, cb = 0;
    // 先查询类型与字节数，再按需分配缓冲
    st = RegQueryValueExW(h, valueName, nullptr, &type, nullptr, &cb);
    if (st == ERROR_FILE_NOT_FOUND) { RegCloseKey(h); return out; }
    if (st != ERROR_SUCCESS) {
        RegCloseKey(h);
        throw CardError(2, "E_INTERNAL", "registry query failed: " + winErr(static_cast<DWORD>(st)));
    }
    out.exists = true;
    out.type = type;
    // 只有 REG_SZ/REG_EXPAND_SZ 需要备份与比较；其它类型留给上层拒绝覆盖
    if (type != REG_SZ && type != REG_EXPAND_SZ) { RegCloseKey(h); return out; }
    std::vector<wchar_t> buf(cb / sizeof(wchar_t) + 2, L'\0');
    DWORD cb2 = static_cast<DWORD>(buf.size() * sizeof(wchar_t));
    st = RegQueryValueExW(h, valueName, nullptr, &type, reinterpret_cast<LPBYTE>(buf.data()), &cb2);
    RegCloseKey(h);
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "registry value read failed: " + winErr(static_cast<DWORD>(st)));
    buf.back() = L'\0';
    out.value.assign(buf.data()); // 截到第一个 NUL；注册表字符串以 NUL 结尾
    return out;
}
// writeRegString：在 HKCU 子键下写入 REG_SZ/REG_EXPAND_SZ 值，缺失的路径键由 RegCreateKeyExW 创建。
// 写入数据含结尾 NUL；拒绝访问或权限不足归 E_PERM，其它错误归 E_INTERNAL。
void writeRegString(HKEY root, const std::wstring& subkey, const wchar_t* valueName,
                    const std::wstring& value, DWORD type = REG_SZ) {
    HKEY h = nullptr;
    // RegCreateKeyExW 会创建子键路径中缺失的各级键；当前用户对 HKCU\Software\Classes 有写权限
    LSTATUS st = RegCreateKeyExW(root, subkey.c_str(), 0, nullptr, REG_OPTION_NON_VOLATILE,
                                 KEY_SET_VALUE, nullptr, &h, nullptr);
    if (st == ERROR_ACCESS_DENIED || st == ERROR_PRIVILEGE_NOT_HELD)
        throw CardError(4, "E_PERM", "registry write denied: " + hkcuDisplay(subkey));
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "registry create failed: " + winErr(static_cast<DWORD>(st)));
    // 字节数包含结尾 NUL，与 RegQueryValueExW 返回的字节数口径一致
    DWORD bytes = static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t));
    st = RegSetValueExW(h, valueName, 0, type, reinterpret_cast<const BYTE*>(value.c_str()), bytes);
    RegCloseKey(h);
    if (st == ERROR_ACCESS_DENIED || st == ERROR_PRIVILEGE_NOT_HELD)
        throw CardError(4, "E_PERM", "registry value write denied: " + hkcuDisplay(subkey));
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "registry value write failed: " + winErr(static_cast<DWORD>(st)));
}
// deleteRegValue：删除 HKCU 子键下指定值；键或值不存在视为成功，拒绝访问归 E_PERM。
void deleteRegValue(HKEY root, const std::wstring& subkey, const wchar_t* valueName) {
    HKEY h = nullptr;
    LSTATUS st = RegOpenKeyExW(root, subkey.c_str(), 0, KEY_SET_VALUE, &h);
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return;
    if (st == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "registry delete denied: " + hkcuDisplay(subkey));
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "registry open for delete failed: " + winErr(static_cast<DWORD>(st)));
    st = RegDeleteValueW(h, valueName);
    RegCloseKey(h);
    if (st == ERROR_FILE_NOT_FOUND) return;
    if (st == ERROR_ACCESS_DENIED)
        throw CardError(4, "E_PERM", "registry value delete denied: " + hkcuDisplay(subkey));
    if (st != ERROR_SUCCESS)
        throw CardError(2, "E_INTERNAL", "registry value delete failed: " + winErr(static_cast<DWORD>(st)));
}
// deleteKeyIfEmpty：仅删除空键；非空或不存在时错误被忽略，避免误删其它处理器或系统键。
void deleteKeyIfEmpty(HKEY root, const std::wstring& subkey) {
    RegDeleteKeyW(root, subkey.c_str());
}
```

条件：见卡头前提；本段只操作 `HKEY_CURRENT_USER` 下的相对子键，不打开 `HKLM`；`RegCreateKeyExW` 需要当前用户对 `HKCU\Software\Classes` 的写权限。

检测/噪声：`readRegString` 为只读查询，不产生注册表写入；`writeRegString`/`deleteRegValue`/`deleteKeyIfEmpty` 会产生 Sysmon 12/13（注册表对象修改，视配置采集）或主机审计记录，具体事件见收尾「对应检测观测」。

### 9. 控制程序：注册表快照与恢复

本段在五个槽位上实现只读快照与恢复：`captureRegistry` 一次读取 `star`、`dir`、`clsid_default`、`clsid_threading`、`icon`；`slotUnsupported`/`snapshotHasUnsupportedType` 识别已有非字符串类型值，供 `--selftest` 与 `--register` 拒绝覆盖；`restoreSnapshot` 原来存在则按原类型写回，原来不存在则删除值，并仅当某键读取前不存在时尝试删除空键（共享的 `Folder\shellex\IconHandler` 不删除键本身）。

```cpp
// ShellExtHijack.cpp 第 9/19 段：控制程序注册表快照与恢复
// RegSnapshot：写入前对五个受管值的快照；用于冲突检测、失败回滚与 --cleanup 精确恢复。
struct RegSnapshot {
    RegValue star, dir, clsid_default, clsid_threading, icon;
};
// isStringType / slotUnsupported：判断注册表值是否为可备份的字符串类型。
bool isStringType(const RegValue& v) { return v.type == REG_SZ || v.type == REG_EXPAND_SZ; }
bool slotUnsupported(const RegValue& v) { return v.exists && !isStringType(v); }
// captureRegistry：只读采集五个受管值；键不存在时 RegValue.keyOpen=false。
RegSnapshot captureRegistry(const RegPaths& p) {
    RegSnapshot s;
    s.star = readRegString(HKEY_CURRENT_USER, p.star, nullptr);
    s.dir = readRegString(HKEY_CURRENT_USER, p.dir, nullptr);
    s.clsid_default = readRegString(HKEY_CURRENT_USER, p.inproc, nullptr);
    s.clsid_threading = readRegString(HKEY_CURRENT_USER, p.inproc, L"ThreadingModel");
    s.icon = readRegString(HKEY_CURRENT_USER, p.icon, nullptr);
    return s;
}
// snapshotHasUnsupportedType：存在非字符串类型的受管值时为 true，register/selftest 据此拒绝覆盖。
bool snapshotHasUnsupportedType(const RegSnapshot& s) {
    return slotUnsupported(s.star) || slotUnsupported(s.dir) || slotUnsupported(s.clsid_default) ||
           slotUnsupported(s.clsid_threading) || slotUnsupported(s.icon);
}
// restoreSnapshot：把五个值恢复成快照状态；原来不存在则删除值，原来存在的空键按 keyOpen 决定是否删除。
void restoreSnapshot(const RegPaths& p, const RegSnapshot& s) {
    // 值级恢复：存在则按原类型写回，不存在则删除本次新增的值
    auto restoreOne = [](const std::wstring& key, const wchar_t* valueName, const RegValue& v) {
        if (v.exists) writeRegString(HKEY_CURRENT_USER, key, valueName, v.value, v.type);
        else deleteRegValue(HKEY_CURRENT_USER, key, valueName);
    };
    restoreOne(p.star, nullptr, s.star);
    restoreOne(p.dir, nullptr, s.dir);
    restoreOne(p.inproc, nullptr, s.clsid_default);
    restoreOne(p.inproc, L"ThreadingModel", s.clsid_threading);
    restoreOne(p.icon, nullptr, s.icon);
    // 只清理注册前不存在的自建键；共享的 IconHandler 键只恢复值，不删除键本身
    if (!s.star.keyOpen) deleteKeyIfEmpty(HKEY_CURRENT_USER, p.star);
    if (!s.dir.keyOpen) deleteKeyIfEmpty(HKEY_CURRENT_USER, p.dir);
    if (!s.clsid_default.keyOpen) {
        deleteKeyIfEmpty(HKEY_CURRENT_USER, p.inproc);
        deleteKeyIfEmpty(HKEY_CURRENT_USER, p.clsid_parent);
    }
}
```

条件：见卡头前提；快照与恢复只操作 `HKCU\Software\Classes` 下的五个受管值，不触碰其它处理器或系统键；恢复依赖状态完整且当前用户仍有写权限。

检测/噪声：`captureRegistry` 为只读注册表查询；`restoreSnapshot` 在被调用时产生注册表写入/删除（Sysmon 12/13，视配置采集），失败由调用方日志记录。

### 10. 控制程序：十六进制 TSV 状态文件写入与加载

本段用当前工作目录的 `./shellex-state.json`（内容为 `key<TAB>hex(value)` 行文本，文件名沿用 `.json` 便于识别，但格式不是 JSON）保存配置标识与五槽位快照。`hexEncode`/`hexDecode` 把 UTF-8 文本编码为十六进制，避免注册表值中分隔符、换行或非 ASCII 影响解析；`saveStateFile` 在注册写入前落盘，`loadStateFile` 校验 `handler_name`/`handler_clsid`/`variant` 与当前配置一致后返回快照，损坏或错配按 `E_VERIFY` 拒绝。

```cpp
// ShellExtHijack.cpp 第 10/19 段：控制程序十六进制 TSV 状态文件写入与加载
// hexEncode：把 UTF-8 文本编码为小写十六进制；状态文件用 TSV 保存任意注册表字符串而不怕分隔符/换行。
std::string hexEncode(const std::string& in) {
    static const char* digits = "0123456789abcdef";
    std::string out;
    out.reserve(in.size() * 2);
    for (unsigned char c : in) {
        out += digits[c >> 4];
        out += digits[c & 0x0F];
    }
    return out;
}
// hexDecode：十六进制文本还原字节串；奇数长度或含非十六进制字符返回 false。
bool hexDecode(const std::string& in, std::string& out) {
    // nib：单字符十六进制值转 0-15，非法返回 -1
    auto nib = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    };
    if (in.size() % 2) return false;
    out.clear();
    for (size_t i = 0; i < in.size(); i += 2) {
        // 高 4 位与低 4 位分别解释，任一非法即拒绝整段
        int hi = nib(in[i]), lo = nib(in[i + 1]);
        if (hi < 0 || lo < 0) return false;
        out += static_cast<char>((hi << 4) | lo);
    }
    return true;
}
// stateFileExists / removeStateFile：状态文件位于控制程序当前工作目录 ./shellex-state.json。
bool stateFileExists() { return GetFileAttributesW(L"./shellex-state.json") != INVALID_FILE_ATTRIBUTES; }
void removeStateFile() { DeleteFileW(L"./shellex-state.json"); }
// saveStateFile：先写配置标识再写五个槽位；字段顺序固定，值为十六进制编码的 UTF-8 文本。
void saveStateFile(const Config& cfg, const RegSnapshot& snap) {
    // 文件头四行用于清理时确认状态文件属于当前 handler/clsid/variant
    std::string text = "handler_name\t" + hexEncode(cfg.handler_name) + "\n";
    text += "handler_clsid\t" + hexEncode(cfg.handler_clsid) + "\n";
    text += "self_dll\t" + hexEncode(cfg.self_dll_abs_utf8) + "\n";
    text += "variant\t" + hexEncode(cfg.variant) + "\n";
    // 每槽位 4 行：keyOpen、exists、type、value（UTF-16 宽字符串先转 UTF-8 再十六进制编码）
    auto addSlot = [&](const char* prefix, const RegValue& v) {
        std::string p = std::string(prefix) + "_";
        text += p + "key\t" + (v.keyOpen ? "1" : "0") + "\n";
        text += p + "exists\t" + (v.exists ? "1" : "0") + "\n";
        text += p + "type\t" + std::to_string(v.type) + "\n";
        text += p + "value\t" + hexEncode(wideToUtf8(v.value)) + "\n";
    };
    addSlot("star", snap.star);
    addSlot("dir", snap.dir);
    addSlot("clsid", snap.clsid_default);
    addSlot("threading", snap.clsid_threading);
    addSlot("icon", snap.icon);
    // 用 CREATE_ALWAYS 创建/覆盖；写入失败删除半成品，避免留下不完整备份
    HANDLE h = CreateFileW(L"./shellex-state.json", GENERIC_WRITE, 0, nullptr,
                           CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "state file create failed: " + winErr(e));
    }
    DWORD written = 0;
    BOOL ok = WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
    DWORD e = ok ? 0 : GetLastError();
    CloseHandle(h);
    if (!ok || written != text.size()) {
        DeleteFileW(L"./shellex-state.json");
        throw CardError(2, "E_INTERNAL", "state file write failed: " + winErr(e));
    }
}
// loadStateFile：读取并校验状态文件；handler_name/handler_clsid/variant 与当前配置不一致时拒绝恢复。
RegSnapshot loadStateFile(const Config& cfg) {
    std::string text;
    if (!readTextFile(kStateFile, true, text))
        throw CardError(1, "E_NOT_FOUND", "state file missing");
    // 解析 TSV 到 map：每行 key<TAB>hexvalue；空行忽略，CRLF 去掉结尾 \r
    std::map<std::string, std::string> kv;
    size_t pos = 0;
    while (pos < text.size()) {
        size_t nl = text.find('\n', pos);
        std::string line = text.substr(pos, (nl == std::string::npos) ? std::string::npos : nl - pos);
        pos = (nl == std::string::npos) ? text.size() : nl + 1;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        size_t tab = line.find('\t');
        if (tab == std::string::npos) throw CardError(3, "E_VERIFY", "state file line malformed");
        std::string raw;
        if (!hexDecode(line.substr(tab + 1), raw))
            throw CardError(3, "E_VERIFY", "state file hex value invalid");
        kv[line.substr(0, tab)] = raw;
    }
    // need：取必填字段，缺失按状态文件损坏归 E_VERIFY
    auto need = [&](const std::string& k) -> const std::string& {
        auto it = kv.find(k);
        if (it == kv.end()) throw CardError(3, "E_VERIFY", "state file missing field: " + k);
        return it->second;
    };
    // getVal：允许空的字段（空值也是合法值），缺失视为空串
    auto getVal = [&](const std::string& k) -> std::string {
        auto it = kv.find(k);
        return it == kv.end() ? std::string() : it->second;
    };
    // 状态文件必须属于当前配置，防止清理错配覆盖别的键
    std::string storedClsid = normalizeClsid(need("handler_clsid"));
    if (need("handler_name") != cfg.handler_name || storedClsid != cfg.handler_clsid ||
        need("variant") != cfg.variant)
        throw CardError(3, "E_VERIFY", "state file does not match current handler configuration");
    RegSnapshot snap;
    // readSlot：读取某槽位的 keyOpen/exists/type/value 四行并还原为 RegValue
    auto readSlot = [&](const char* prefix, RegValue& out) {
        std::string p = std::string(prefix) + "_";
        const std::string& keyStr = need(p + "key");
        const std::string& exStr = need(p + "exists");
        const std::string& tyStr = need(p + "type");
        std::string valHex = getVal(p + "value");
        if ((keyStr != "0" && keyStr != "1") || (exStr != "0" && exStr != "1"))
            throw CardError(3, "E_VERIFY", "state file slot flag invalid");
        out.keyOpen = (keyStr == "1");
        out.exists = (exStr == "1");
        if (out.exists) {
            // 快照只接受 REG_SZ(1)/REG_EXPAND_SZ(2)，其它类型视为损坏
            if (tyStr == "1") out.type = REG_SZ;
            else if (tyStr == "2") out.type = REG_EXPAND_SZ;
            else throw CardError(3, "E_VERIFY", "state file value type is not REG_SZ/REG_EXPAND_SZ");
            std::string raw;
            if (!hexDecode(valHex, raw)) throw CardError(3, "E_VERIFY", "state file slot value hex invalid");
            out.value = utf8ToWide(raw);
            if (!raw.empty() && out.value.empty())
                throw CardError(3, "E_VERIFY", "state file slot value is not valid UTF-8");
        } else {
            out.type = 0;
        }
    };
    readSlot("star", snap.star);
    readSlot("dir", snap.dir);
    readSlot("clsid", snap.clsid_default);
    readSlot("threading", snap.clsid_threading);
    readSlot("icon", snap.icon);
    return snap;
}
```

条件：见卡头前提；状态文件写在控制程序当前工作目录 `./shellex-state.json`，不含 DLL 内容、凭据或真实主机信息；`loadStateFile` 要求配置的处理器名、CLSID 与 `variant` 与保存时一致，否则拒绝恢复。

检测/噪声：保存/删除状态文件产生普通文件创建/写入事件（Sysmon 11 FileCreate 或文件审计，视采集配置）；加载读取状态文件不修改系统；状态文件内的注册表值以十六进制保存，日志不打印其内容。

### 11. 控制程序：自备 DLL 的 PE 头与导出表只读校验

本段只读校验 `<SELF_DLL>`：`readFileBytes` 按 64 MiB 上限读入文件（缺失归 `E_NOT_FOUND`，拒绝访问归 `E_PERM`）；`verifySelfDll` 解析 DOS/NT 头，确认 `MZ`、`PE\0\0`、`IMAGE_FILE_DLL`、`IMAGE_FILE_MACHINE_AMD64`（x64）与 PE32+ 魔数，再在导出目录中确认 `DllGetClassObject` 与 `DllCanUnloadNow` 两个导出。任何一条不符按 `E_VERIFY` 拒绝，整个校验不调用 `LoadLibrary`、不执行 DLL 代码。

```cpp
// ShellExtHijack.cpp 第 11/19 段：控制程序自备 DLL 的 PE 头与导出表只读校验
// readFileBytes：按上限读取二进制文件；不存在归 E_NOT_FOUND(1)，拒绝访问归 E_PERM(4)，大小非法归 E_VERIFY(3)。
std::vector<BYTE> readFileBytes(const std::wstring& path, DWORD maxBytes, const char* what) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", std::string(what) + " not found");
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", std::string(what) + " read denied");
        throw CardError(2, "E_INTERNAL", std::string(what) + " open failed: " + winErr(e));
    }
    // 读取文件大小并在分配前检查上限，拒绝空文件与超大文件
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz) || sz.QuadPart <= 0 || sz.QuadPart > static_cast<LONGLONG>(maxBytes)) {
        CloseHandle(h);
        throw CardError(3, "E_VERIFY", std::string(what) + " size invalid");
    }
    std::vector<BYTE> data(static_cast<size_t>(sz.QuadPart));
    size_t total = 0;
    // 分 1 MiB 块循环读取，短路 EOF 时校验 total 与分配大小一致
    while (total < data.size()) {
        DWORD got = 0;
        DWORD want = static_cast<DWORD>(std::min<size_t>(data.size() - total, 1u << 20));
        if (!ReadFile(h, data.data() + total, want, &got, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2, e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            std::string(what) + " read failed: " + winErr(e));
        }
        if (got == 0) break;
        total += got;
    }
    CloseHandle(h);
    if (total != data.size()) throw CardError(3, "E_VERIFY", std::string(what) + " short read");
    return data;
}
// rvaInImage：判断 RVA + len 是否完整落在镜像缓冲内，避免越界读取伪造 PE。
bool rvaInImage(size_t imgSize, DWORD rva, size_t len) {
    return static_cast<size_t>(rva) <= imgSize && len <= imgSize - static_cast<size_t>(rva);
}
// equalsBounded：在 avail 范围内比较以 NUL 结尾的导出名，要求 NUL 也在镜像内。
bool equalsBounded(const char* p, size_t avail, const char* name) {
    size_t n = std::strlen(name);
    if (n + 1 > avail) return false;
    for (size_t k = 0; k < n; ++k)
        if (p[k] != name[k]) return false;
    return p[n] == '\0';
}
// hasNamedExport：在导出目录的 AddressOfNames 表中查找指定名称；成功返回 true 并回填名称总数。
bool hasNamedExport(const std::vector<BYTE>& img, DWORD exportRva, DWORD exportSize,
                    const char* name, DWORD& nameCount) {
    nameCount = 0;
    // 导出目录本身必须完整落在镜像内
    if (exportRva == 0 || exportSize == 0 || !rvaInImage(img.size(), exportRva, exportSize)) return false;
    IMAGE_EXPORT_DIRECTORY dir{};
    std::memcpy(&dir, img.data() + exportRva, sizeof(dir));
    if (dir.NumberOfNames == 0 || dir.NumberOfNames > 65535) return false;
    nameCount = dir.NumberOfNames;
    // 名称 RVA 数组必须完整落在镜像内
    if (!rvaInImage(img.size(), dir.AddressOfNames,
                    static_cast<size_t>(dir.NumberOfNames) * sizeof(DWORD))) return false;
    for (DWORD i = 0; i < dir.NumberOfNames; ++i) {
        DWORD nameRva = 0;
        std::memcpy(&nameRva, img.data() + dir.AddressOfNames + static_cast<size_t>(i) * sizeof(DWORD),
                    sizeof(nameRva));
        if (!rvaInImage(img.size(), nameRva, 1)) continue; // 越界名称跳过
        const char* p = reinterpret_cast<const char*>(img.data() + nameRva);
        size_t avail = img.size() - static_cast<size_t>(nameRva);
        if (equalsBounded(p, avail, name)) return true;
    }
    return false;
}
// DllInfo：只读 PE 解析结果摘要，用于日志与 stdout 摘要。
struct DllInfo {
    DWORD bytes = 0;
    WORD machine = 0;
    bool hasDllFlag = false;
    bool hasGetClassObject = false;
    bool hasCanUnloadNow = false;
};
// verifySelfDll：校验 DOS/NT 头、PE32+ x64、DLL 特征与两个导出名；失败抛 E_VERIFY，不修改系统。
DllInfo verifySelfDll(const Config& cfg) {
    std::vector<BYTE> data = readFileBytes(cfg.self_dll_abs, kMaxDllBytes, "self DLL");
    // DOS 头：最小长度、MZ 签名与 e_lfanew 范围
    if (data.size() < sizeof(IMAGE_DOS_HEADER))
        throw CardError(3, "E_VERIFY", "self DLL too small for DOS header");
    IMAGE_DOS_HEADER dos{};
    std::memcpy(&dos, data.data(), sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE)
        throw CardError(3, "E_VERIFY", "self DLL missing MZ signature");
    if (dos.e_lfanew < 0 ||
        !rvaInImage(data.size(), static_cast<DWORD>(dos.e_lfanew), sizeof(IMAGE_NT_HEADERS64)))
        throw CardError(3, "E_VERIFY", "self DLL PE header out of range");
    IMAGE_NT_HEADERS64 nt{};
    std::memcpy(&nt, data.data() + dos.e_lfanew, sizeof(nt));
    if (nt.Signature != IMAGE_NT_SIGNATURE)
        throw CardError(3, "E_VERIFY", "self DLL missing PE signature");
    DllInfo info;
    info.bytes = static_cast<DWORD>(data.size());
    info.machine = nt.FileHeader.Machine;
    info.hasDllFlag = (nt.FileHeader.Characteristics & IMAGE_FILE_DLL) != 0;
    // 位数不符（x86/ARM64）在这里直接拒绝：x64 explorer 只加载 AMD64 PE32+ DLL
    if (nt.FileHeader.Machine != IMAGE_FILE_MACHINE_AMD64)
        throw CardError(3, "E_VERIFY", "self DLL is not x64 (machine=" + std::to_string(info.machine) + ")");
    if (!info.hasDllFlag)
        throw CardError(3, "E_VERIFY", "self DLL lacks IMAGE_FILE_DLL characteristic");
    if (nt.OptionalHeader.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC)
        throw CardError(3, "E_VERIFY", "self DLL is not PE32+");
    // 在导出目录中查找 COM 必需的两个导出名
    IMAGE_DATA_DIRECTORY exp = nt.OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT];
    DWORD count = 0;
    info.hasGetClassObject = hasNamedExport(data, exp.VirtualAddress, exp.Size, "DllGetClassObject", count);
    if (!info.hasGetClassObject)
        throw CardError(3, "E_VERIFY", "self DLL missing export DllGetClassObject");
    info.hasCanUnloadNow = hasNamedExport(data, exp.VirtualAddress, exp.Size, "DllCanUnloadNow", count);
    if (!info.hasCanUnloadNow)
        throw CardError(3, "E_VERIFY", "self DLL missing export DllCanUnloadNow");
    return info;
}
```

条件：见卡头前提；`<SELF_DLL>` 须为控制程序可读的自备 DLL；本段只读文件与内存解析，不调用 `LoadLibrary`、不调用 `CoCreateInstance`，不执行 DLL 代码。

检测/噪声：只读打开 DLL 与解析内存头，不产生镜像加载事件（Sysmon 7）与注册表写入；若主机启用文件读取审计可能看到控制程序读取该 DLL（Sysmon 11 是创建事件，不含读取）。

### 12. 控制程序：只读自检、状态查询与 Shell 通知

本段实现只读动作：`runSelftest` 先校验配置、DLL PE/导出（`verifySelfDll`）与受管注册表值类型，发现非字符串类型或状态文件残留时给出提示，最后打印 `selftest ok:` 摘要并记录 `selftest.ok`；`runStatus` 只读列出五槽位是否存在、是否匹配预期（CLSID 与绝对路径比较忽略大小写，`ThreadingModel` 为 `Apartment`），计算 `registered` 标记；`runNotify` 只发送 `SHChangeNotify(SHCNE_ASSOCCHANGED)` 并记录日志。三者都不写注册表。

```cpp
// ShellExtHijack.cpp 第 12/19 段：控制程序只读自检、状态查询与 Shell 通知
// runSelftest：只读校验配置、DLL PE/导出、受管注册表值类型与状态文件残留；不写注册表、不调用 SHChangeNotify。
void runSelftest(const Config& cfg, const RegPaths& paths) {
    LogCtx ctx = baseCtx(cfg);
    emitLog(1, "INFO", "selftest.begin", 0, "read-only selftest begin", nullptr, -1, &ctx);
    // 先校验 DLL：位数、PE32+、DLL 标志与两个导出；任何不符由 verifySelfDll 抛 E_VERIFY
    DllInfo info = verifySelfDll(cfg);
    emitLog(1, "INFO", "dll.verify", 0,
            "self DLL verified: x64 PE32+ with DllGetClassObject/DllCanUnloadNow",
            nullptr, info.bytes, &ctx);
    // 只读采集五槽位；若存在非字符串类型，--register 会拒绝覆盖，自检提前报 E_VERIFY
    RegSnapshot snap = captureRegistry(paths);
    if (snapshotHasUnsupportedType(snap))
        throw CardError(3, "E_VERIFY",
                        "an existing managed registry value is not REG_SZ/REG_EXPAND_SZ; --register would refuse");
    bool stateExists = stateFileExists();
    if (stateExists)
        emitLog(2, "WARN", "state.present", 0, "state file exists; run --cleanup before --register", nullptr, -1, &ctx);
    emitLog(1, "INFO", "selftest.ok", 0, "read-only selftest passed; no registry write performed", nullptr, -1, &ctx);
    // stdout 摘要只含占位符取值与自建路径，供人工核对
    std::printf("selftest ok: handler=%s clsid=%s variant=%s dll=%s dll_bytes=%lu x64=1 exports=2 state_file=%d no_registry_write=1\n",
                cfg.handler_name.c_str(), cfg.handler_clsid.c_str(), cfg.variant.c_str(),
                cfg.self_dll_abs_utf8.c_str(), static_cast<unsigned long>(info.bytes), stateExists ? 1 : 0);
}
// slotMatches：判断快照槽位是否与期望字符串相等（忽略大小写）；非字符串或不存在均不匹配。
bool slotMatches(const RegValue& v, const std::wstring& expected) {
    if (!v.exists || !isStringType(v)) return false;
    return _wcsicmp(v.value.c_str(), expected.c_str()) == 0;
}
// logStatusSlot：输出一条 reg.status 日志，字段包含注册表展示路径、标签、存在/匹配标记与类型。
void logStatusSlot(const LogCtx& base, const std::wstring& key, const char* label,
                   bool exists, bool match, DWORD type) {
    LogCtx c = base;
    c.reg_path = hkcuDisplay(key);
    const char* state = !exists ? "absent" : (match ? "match" : "mismatch");
    emitLog(1, "INFO", "reg.status", 0,
            std::string(label) + ": state=" + state + " type=" + std::to_string(type), nullptr, -1, &c);
}
// runStatus：只读打印五槽位现状与 registered 标记（按 variant 判断需要的菜单/图标槽位）；不修改注册表。
void runStatus(const Config& cfg, const RegPaths& paths) {
    LogCtx ctx = baseCtx(cfg);
    RegSnapshot snap = captureRegistry(paths);
    std::wstring clsidW = utf8ToWide(cfg.handler_clsid);
    bool needContext = (cfg.variant == "context" || cfg.variant == "both");
    bool needIcon = (cfg.variant == "icon" || cfg.variant == "both");
    // 逐槽位计算期望值：菜单/图标默认为 {CLSID}，InprocServer32 为绝对路径，ThreadingModel 为 Apartment
    bool starOk = needContext && slotMatches(snap.star, clsidW);
    bool dirOk = needContext && slotMatches(snap.dir, clsidW);
    bool inprocOk = slotMatches(snap.clsid_default, cfg.self_dll_abs);
    bool threadOk = slotMatches(snap.clsid_threading, L"Apartment");
    bool iconOk = needIcon && slotMatches(snap.icon, clsidW);
    logStatusSlot(ctx, paths.star, "star", snap.star.exists, starOk, snap.star.type);
    logStatusSlot(ctx, paths.dir, "dir", snap.dir.exists, dirOk, snap.dir.type);
    logStatusSlot(ctx, paths.inproc, "inproc", snap.clsid_default.exists, inprocOk, snap.clsid_default.type);
    logStatusSlot(ctx, paths.inproc, "threading(ThreadingModel)", snap.clsid_threading.exists, threadOk,
                  snap.clsid_threading.type);
    logStatusSlot(ctx, paths.icon, "icon", snap.icon.exists, iconOk, snap.icon.type);
    // registered 要求当前 variant 需要的槽位全部匹配，且 COM 两值匹配
    bool registered = inprocOk && threadOk && (!needContext || (starOk && dirOk)) && (!needIcon || iconOk);
    std::printf("status: handler=%s clsid=%s variant=%s registered=%d star=%d dir=%d inproc=%d threading=%d icon=%d\n",
                cfg.handler_name.c_str(), cfg.handler_clsid.c_str(), cfg.variant.c_str(), registered ? 1 : 0,
                starOk ? 1 : 0, dirOk ? 1 : 0, inprocOk ? 1 : 0, threadOk ? 1 : 0, iconOk ? 1 : 0);
}
// runNotify：只发送一次 SHChangeNotify(SHCNE_ASSOCCHANGED)；不写注册表、不重启 explorer。
void runNotify(const Config& cfg) {
    LogCtx ctx = baseCtx(cfg);
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr);
    emitLog(1, "INFO", "notify.sent", 0, "SHChangeNotify(SHCNE_ASSOCCHANGED) sent", nullptr, -1, &ctx);
    emitLog(1, "INFO", "run.done", 0, "notify completed", nullptr, -1, &ctx);
}
```

条件：见卡头前提；`runSelftest` 要求 `<SELF_DLL>` 存在且可读（缺失归 `E_NOT_FOUND`）；`runStatus` 只读五槽位；三者都不修改注册表、不启动进程、不加载 DLL。

检测/噪声：`runSelftest` 只读打开 DLL 与注册表，`runStatus` 只读查询五槽位，`runNotify` 仅广播 `SHCNE_ASSOCCHANGED` 壳层通知（可能在资源管理器侧引起一次刷新，无注册表变化）；本程序自产 JSONL 日志写到 `stderr`，不是系统遥测。

### 13. 控制程序：注册写入与 RAII 回滚

本段实现 `--register` 主链：`verifySelfDll` 校验 DLL → 检查状态文件不存在 → `captureRegistry` 采集快照并拒绝非字符串类型 → `saveStateFile` 落盘备份 → `RegRollback` 守卫就绪 → `writeRegistration` 依次写 `InprocServer32` 默认值、`ThreadingModel=Apartment` 与由 `variant` 决定的 `ContextMenuHandlers`/`Folder\shellex\IconHandler` 默认值 → `SHChangeNotify(SHCNE_ASSOCCHANGED)` → `guard.dismiss()` 后保留键与状态文件供外壳加载和后续清理。中途任何 `CardError` 都会在 `RegRollback` 析构时按内存快照恢复并删除状态文件。

```cpp
// ShellExtHijack.cpp 第 13/19 段：控制程序注册写入与 RAII 回滚
// RegRollback：注册事务守卫；armed 为 true 时析构回滚注册表并删除状态文件，成功路径调用 dismiss() 解除。
class RegRollback {
public:
    RegRollback(const RegPaths& paths, const RegSnapshot& snap)
        : m_paths(paths), m_snap(snap), m_armed(true) {}
    ~RegRollback() {
        if (!m_armed) return;
        // 析构中执行回滚；回滚自身失败只记录 ERROR，避免异常逃出析构终止程序
        try {
            restoreSnapshot(m_paths, m_snap);
            removeStateFile();
            emitLog(2, "WARN", "reg.rollback", 0, "registry restored after aborted register");
        } catch (...) {
            emitLog(3, "ERROR", "reg.rollback", 3,
                    "rollback failed; restore manually with --cleanup or registry backup");
        }
    }
    void dismiss() { m_armed = false; } // 成功后保留写入的键与状态文件，不再回滚
private:
    RegPaths m_paths;
    RegSnapshot m_snap;
    bool m_armed;
};
// writeRegistration：按 variant 写入全部受管值；每写一项输出 reg.write（含 reg_path 与字节数）。
// 任一写入失败抛出 CardError，由调用方 RAII 守卫恢复。
void writeRegistration(const Config& cfg, const RegPaths& paths, const LogCtx& base) {
    LogCtx c = base;
    std::wstring clsidW = utf8ToWide(cfg.handler_clsid);
    // COM 类注册：InprocServer32 默认值为绝对 DLL 路径，ThreadingModel 为 Apartment
    c.reg_path = hkcuDisplay(paths.inproc);
    writeRegString(HKEY_CURRENT_USER, paths.inproc, nullptr, cfg.self_dll_abs, REG_SZ);
    emitLog(1, "INFO", "reg.write", 0, "InprocServer32 default value written", nullptr,
            static_cast<long long>((cfg.self_dll_abs.size() + 1) * sizeof(wchar_t)), &c);
    const std::wstring threading = L"Apartment";
    writeRegString(HKEY_CURRENT_USER, paths.inproc, L"ThreadingModel", threading, REG_SZ);
    emitLog(1, "INFO", "reg.write", 0, "ThreadingModel=Apartment written", nullptr,
            static_cast<long long>((threading.size() + 1) * sizeof(wchar_t)), &c);
    bool needContext = (cfg.variant == "context" || cfg.variant == "both");
    bool needIcon = (cfg.variant == "icon" || cfg.variant == "both");
    // 菜单处理器：* 与 Directory 两个具名子键的默认值写 {CLSID}
    if (needContext) {
        c.reg_path = hkcuDisplay(paths.star);
        writeRegString(HKEY_CURRENT_USER, paths.star, nullptr, clsidW, REG_SZ);
        emitLog(1, "INFO", "reg.write", 0, "star ContextMenuHandlers default value written", nullptr,
                static_cast<long long>((clsidW.size() + 1) * sizeof(wchar_t)), &c);
        c.reg_path = hkcuDisplay(paths.dir);
        writeRegString(HKEY_CURRENT_USER, paths.dir, nullptr, clsidW, REG_SZ);
        emitLog(1, "INFO", "reg.write", 0, "Directory ContextMenuHandlers default value written", nullptr,
                static_cast<long long>((clsidW.size() + 1) * sizeof(wchar_t)), &c);
    }
    // IconHandler 变体：共享键 Folder\shellex\IconHandler 默认值写 {CLSID}
    if (needIcon) {
        c.reg_path = hkcuDisplay(paths.icon);
        writeRegString(HKEY_CURRENT_USER, paths.icon, nullptr, clsidW, REG_SZ);
        emitLog(1, "INFO", "reg.write", 0, "Folder IconHandler default value written", nullptr,
                static_cast<long long>((clsidW.size() + 1) * sizeof(wchar_t)), &c);
    }
}
// runRegister：--register 流程；写键前先保存状态文件，写键失败由 RegRollback 回滚，成功则通知外壳并保留配置。
void runRegister(const Config& cfg, const RegPaths& paths) {
    LogCtx ctx = baseCtx(cfg);
    DllInfo info = verifySelfDll(cfg);
    emitLog(1, "INFO", "dll.verify", 0,
            "self DLL verified: x64 PE32+ with DllGetClassObject/DllCanUnloadNow",
            nullptr, info.bytes, &ctx);
    // 已有状态文件说明上次注册的状态未清理，拒绝覆盖以防丢失原始备份
    if (stateFileExists())
        throw CardError(3, "E_VERIFY", "state file exists; run --cleanup before --register");
    RegSnapshot snap = captureRegistry(paths);
    // 受管位置已有非字符串类型值时不猜测、不覆盖，直接拒绝
    if (snapshotHasUnsupportedType(snap))
        throw CardError(3, "E_VERIFY",
                        "an existing managed registry value is not REG_SZ/REG_EXPAND_SZ; refusing to overwrite");
    saveStateFile(cfg, snap); // 先落盘备份，强杀后仍可按状态文件清理
    LogCtx stateCtx = ctx;
    stateCtx.reg_path = kStateFile;
    emitLog(1, "INFO", "reg.backup", 0, "pre-registration registry state saved", nullptr, -1, &stateCtx);
    RegRollback guard(paths, snap); // 从这里开始任何异常都会触发回滚
    writeRegistration(cfg, paths, ctx);
    // 通知 shell 关联变化；已加载的扩展 DLL 仍需重启 explorer.exe 或重新登录才会释放/重载
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr);
    emitLog(1, "INFO", "notify.sent", 0, "SHChangeNotify(SHCNE_ASSOCCHANGED) sent", nullptr, -1, &ctx);
    guard.dismiss(); // 写入与通知成功，保留键与状态文件供 shell 加载与 --cleanup 恢复
    emitLog(1, "INFO", "run.done", 0,
            "register completed; explorer restart or re-logon may be required", nullptr, -1, &ctx);
}
```

条件：见卡头前提；`--register` 需要 `./shellex-state.json` 不存在且当前用户可写 `HKCU\Software\Classes`；`variant=icon`/`both` 会写共享键 `Folder\shellex\IconHandler`，仅在可恢复原值的隔离测试机上使用。

检测/噪声：写入产生 Sysmon 12/13（HKCU Classes 写入，目标对象为 `...\ContextMenuHandlers\...`、`...\CLSID\{...}\InprocServer32`、`...\Folder\shellex\IconHandler`）与普通文件创建（状态文件，Sysmon 11）；`notify.sent` 仅是一次壳层通知，不直接产生进程事件。

### 14. 控制程序：清理、保守删除与 explorer 重启

本段实现 `--cleanup`：有状态文件时先经 `loadStateFile` 核对配置一致，再 `restoreSnapshot` 精确恢复并删除状态文件；无状态文件时进入 `conservativeCleanup`，只删除类型为 `REG_SZ`/`REG_EXPAND_SZ` 且值内容与预期一致（CLSID/路径忽略大小写）的受管值，不一致或非字符串值记 `cleanup.skip` WARN 并以 `E_VERIFY` 结束，不强制覆盖。`restartExplorer` 仅由 `--cleanup --restart-explorer` 调用：用 `CreateToolhelp32Snapshot` 枚举并 `TerminateProcess` 结束 `explorer.exe`，再从 `%SystemRoot%\explorer.exe` 启动新进程。

```cpp
// ShellExtHijack.cpp 第 14/19 段：控制程序清理、保守删除与 explorer 重启
// sameText：宽字符比较，忽略大小写；用于 CLSID、绝对路径与 ThreadingModel 的保守匹配。
bool sameText(const std::wstring& a, const std::wstring& b) {
    return _wcsicmp(a.c_str(), b.c_str()) == 0;
}
// conservativeCleanup：无状态文件时的保守清理；只删除与预期完全一致的受管值，其余保留并计数。
// 存在不一致值时抛 CardError(3,"E_VERIFY")，此时已删除的匹配值不回滚（由调用方提示人工核对）。
void conservativeCleanup(const Config& cfg, const RegPaths& paths) {
    LogCtx ctx = baseCtx(cfg);
    RegSnapshot cur = captureRegistry(paths);
    std::wstring clsidW = utf8ToWide(cfg.handler_clsid);
    bool needContext = (cfg.variant == "context" || cfg.variant == "both");
    bool needIcon = (cfg.variant == "icon" || cfg.variant == "both");
    int deleted = 0, mismatches = 0;
    // removeIfMatch：值存在且类型/内容与预期一致才删除，否则记 WARN 并累加 mismatches
    auto removeIfMatch = [&](const std::wstring& key, const wchar_t* valueName, const RegValue& v,
                             const std::wstring& expected, const char* label) {
        if (!v.exists) return;
        bool ok = isStringType(v) && sameText(v.value, expected);
        if (ok) {
            deleteRegValue(HKEY_CURRENT_USER, key, valueName);
            ++deleted;
            return;
        }
        ++mismatches;
        LogCtx c = ctx;
        c.reg_path = hkcuDisplay(key);
        emitLog(2, "WARN", "cleanup.skip", 0,
                std::string("value mismatch or non-string; kept: ") + label, nullptr, -1, &c);
    };
    // 先处理 COM 两值，再按 variant 处理菜单/图标键
    removeIfMatch(paths.inproc, nullptr, cur.clsid_default, cfg.self_dll_abs, "InprocServer32 default");
    removeIfMatch(paths.inproc, L"ThreadingModel", cur.clsid_threading, L"Apartment", "ThreadingModel");
    if (needContext) {
        removeIfMatch(paths.star, nullptr, cur.star, clsidW, "star ContextMenuHandlers default");
        removeIfMatch(paths.dir, nullptr, cur.dir, clsidW, "Directory ContextMenuHandlers default");
    }
    if (needIcon)
        removeIfMatch(paths.icon, nullptr, cur.icon, clsidW, "Folder IconHandler default");
    if (mismatches > 0) {
        emitLog(3, "ERROR", "cleanup.partial", 3,
                "conservative cleanup skipped mismatched values", nullptr, -1, &ctx);
        throw CardError(3, "E_VERIFY",
                        "cleanup skipped " + std::to_string(mismatches) + " mismatched value(s); state file absent");
    }
    // 仅在确实删除了匹配值时尝试删除空键，避免误删系统既有空键；IconHandler 共享键不删除
    if (deleted > 0) {
        if (needContext) {
            deleteKeyIfEmpty(HKEY_CURRENT_USER, paths.star);
            deleteKeyIfEmpty(HKEY_CURRENT_USER, paths.dir);
        }
        deleteKeyIfEmpty(HKEY_CURRENT_USER, paths.inproc);
        deleteKeyIfEmpty(HKEY_CURRENT_USER, paths.clsid_parent);
    }
    LogCtx c2 = ctx;
    c2.reg_path = kStateFile;
    emitLog(1, "INFO", "cleanup.done", 0,
            "conservative cleanup removed " + std::to_string(deleted) + " matching value(s)", nullptr, -1, &c2);
}
// restartExplorer：隔离测试机专用；枚举并结束 explorer.exe，再启动一个新的 explorer.exe。
// 仅由 --cleanup --restart-explorer 调用；跳过无法打开的进程（权限不足），创建失败抛 E_INTERNAL。
void restartExplorer() {
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    if (snap == INVALID_HANDLE_VALUE)
        throw CardError(2, "E_INTERNAL", "CreateToolhelp32Snapshot failed: " + winErr(GetLastError()));
    PROCESSENTRY32W pe{};
    pe.dwSize = sizeof(pe);
    int terminated = 0, skipped = 0;
    // 遍历进程快照，命中 explorer.exe 就尝试终止并等待最多 3 秒
    if (Process32FirstW(snap, &pe)) {
        do {
            if (_wcsicmp(pe.szExeFile, L"explorer.exe") != 0) continue;
            HANDLE hp = OpenProcess(PROCESS_TERMINATE | SYNCHRONIZE, FALSE, pe.th32ProcessID);
            if (!hp) { ++skipped; continue; } // 不同会话或受保护进程无法打开，只记录跳过
            if (TerminateProcess(hp, 0)) {
                WaitForSingleObject(hp, 3000);
                ++terminated;
            } else {
                ++skipped;
            }
            CloseHandle(hp);
        } while (Process32NextW(snap, &pe));
    }
    CloseHandle(snap);
    // 给桌面外壳退出与对象清理留出短暂窗口，再从 %SystemRoot% 启动新 explorer.exe
    Sleep(500);
    wchar_t winDir[MAX_PATH] = {};
    if (!GetWindowsDirectoryW(winDir, MAX_PATH))
        throw CardError(2, "E_INTERNAL", "GetWindowsDirectoryW failed: " + winErr(GetLastError()));
    std::wstring exe = std::wstring(winDir) + L"\\explorer.exe";
    STARTUPINFOW si{};
    si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    // CreateProcessW 不等待新 explorer 退出；句柄立即关闭避免泄漏
    if (!CreateProcessW(exe.c_str(), nullptr, nullptr, nullptr, FALSE, 0, nullptr, nullptr, &si, &pi))
        throw CardError(2, "E_INTERNAL", "CreateProcessW(explorer.exe) failed: " + winErr(GetLastError()));
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    emitLog(1, "INFO", "explorer.restarted", 0,
            "explorer.exe restarted (terminated=" + std::to_string(terminated) +
            " skipped=" + std::to_string(skipped) + ")");
}
// runCleanup：--cleanup 流程；优先按状态文件精确恢复，无状态文件则保守清理，最后通知并可选择重启 explorer。
void runCleanup(const Config& cfg, const RegPaths& paths, bool restartFlag) {
    LogCtx ctx = baseCtx(cfg);
    if (stateFileExists()) {
        // 状态文件存在：核对配置一致后逐值恢复；loadStateFile 不匹配时抛 E_VERIFY 不删除任何值
        RegSnapshot snap = loadStateFile(cfg);
        restoreSnapshot(paths, snap);
        removeStateFile();
        LogCtx c = ctx;
        c.reg_path = kStateFile;
        emitLog(1, "INFO", "reg.restore", 0, "registry restored from state file", nullptr, -1, &c);
    } else {
        emitLog(2, "WARN", "cleanup.nostate", 0,
                "state file missing; conservative value-match cleanup only", nullptr, -1, &ctx);
        conservativeCleanup(cfg, paths); // 只删除与当前配置完全匹配的值
    }
    // 删除或恢复后通知外壳关联变化
    SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, nullptr, nullptr);
    emitLog(1, "INFO", "notify.sent", 0, "SHChangeNotify(SHCNE_ASSOCCHANGED) sent", nullptr, -1, &ctx);
    if (restartFlag) restartExplorer(); // 仅在显式 --restart-explorer 时重启桌面外壳
    emitLog(1, "INFO", "run.done", 0, "cleanup completed", nullptr, -1, &ctx);
}
```

条件：见卡头前提；有状态文件时按备份恢复，要求 `./shellex-state.json` 与当前 `handler_name`/`handler_clsid`/`variant` 一致；无状态文件时只删除内容与预期完全一致的受管值；`--restart-explorer` 会终止并重启当前会话的 `explorer.exe`，仅在隔离测试机使用。

检测/噪声：恢复/删除产生 Sysmon 12/13 注册表写入/删除与状态文件删除（Sysmon 23 或文件审计，视配置）；无状态文件且值不匹配时保留原值并记 `cleanup.skip`；`--restart-explorer` 产生 `explorer.exe` 进程退出（4689/进程审计）与新进程创建（Sysmon 1），桌面窗口会短暂中断。

### 15. 控制程序：入口 main 与退出码兜底

本段关闭控制程序匿名命名空间，实现 `runControl` 与 `main`：`runControl` 先拒绝非 x64 构建，再解析参数（`--help` 打印用法退出 0）、加载配置、按动作分发到自检/状态/通知/注册/清理；`main` 分层捕获 `CardError`、`std::exception` 与未知异常，向 `stderr` 写 `fatal` JSONL 与简短文本并返回 D02 退出码（`CardError.code`、未预期异常返回 2）。

```cpp
// ShellExtHijack.cpp 第 15/19 段：控制程序入口 main 与退出码兜底
} // namespace
// runControl：按动作分发；任何受控错误以 CardError 抛出，由 main 统一记录 fatal 与返回退出码。
int runControl(int argc, char** argv) {
#ifndef _WIN64
    // x64 校验是 PE 只读检查与 x64 explorer 加载的前提，32 位控制程序直接拒绝
    throw CardError(3, "E_VERIFY", "x64 build required");
#endif
    Options o = parseArgs(argc, argv);
    if (o.help) { usage(); return 0; } // --help 不读配置、不碰注册表
    Config cfg = loadConfig(o);       // 四层配置合并与日志阈值设置在此完成
    RegPaths paths = makeRegPaths(cfg);
    // 动作互斥已在 parseArgs 保证，这里只需顺序分发
    if (o.actSelftest) { runSelftest(cfg, paths); return 0; }
    if (o.actStatus) { runStatus(cfg, paths); return 0; }
    if (o.actNotify) { runNotify(cfg); return 0; }
    if (o.actRegister) { runRegister(cfg, paths); return 0; }
    if (o.actCleanup) { runCleanup(cfg, paths, o.restartExplorer); return 0; }
    // 理论上不可达：无动作时 parseArgs 已默认 --selftest
    throw CardError(1, "E_ARG", "no action selected");
}
// main：程序入口；CardError 原样透传 code 与短码，标准/未知异常兜底为 E_INTERNAL(2)。
int main(int argc, char** argv) {
    try {
        return runControl(argc, argv);
    } catch (const CardError& e) {
        // 受控错误：写一条 fatal JSONL 与一行文本；短码与原因不包含配置原文或注册表敏感值
        emitLog(3, "ERROR", "fatal", e.code, "aborted",
                (std::string(e.shortCode) + ": " + e.detail).c_str());
        std::fprintf(stderr, "fatal [%s]: %s\n", e.shortCode, e.detail.c_str());
        return e.code;
    } catch (const std::exception& e) {
        // 未预期标准异常按 E_INTERNAL(2) 兜底，不修改已写注册表（由 RegRollback 已处理）
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected exception", e.what());
        return 2;
    } catch (...) {
        // 未知异常不泄漏异常内容，同样按 E_INTERNAL(2) 兜底
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception");
        return 2;
    }
}
```

条件：见卡头前提；`--help` 不读配置直接返回 0；`--register` 的异常回滚由第 13 段 `RegRollback` 完成，`main` 只负责写 `fatal` 与返回退出码；非 x64 构建在进入任何动作前即返回 `E_VERIFY`。

检测/噪声：成功路径不产生额外系统事件，仅程序自产 JSONL 日志；`fatal` 日志含短码与原因，不含配置原文、DLL 内容或注册表敏感值；本段不创建进程、不写注册表。

### 16. DLL 分支：处理器对象声明、引用计数与 IUnknown 实现

本段进入 `#else` 默认 DLL 构建分支：定义调试追踪宏 `CSKF_TRACE`（只写 `OutputDebugStringW`）、全局存活对象计数 `g_liveObjects` 与 `LockServer` 锁计数 `g_serverLocks`、菜单文本/verb 常量、处理器对象 `CShellExtObj` 的完整声明（同时继承 `IShellExtInit`、`IContextMenu`、`IExtractIconW`、`IPersistFile`），并给出构造/析构、`QueryInterface`、`AddRef`、`Release` 实现。`QueryInterface` 对五类接口返回对应基类指针，其它 IID 返回 `E_NOINTERFACE`（外壳会静默跳过处理器）。

```cpp
#else
// ShellExtHijack.cpp 第 16/19 段：DLL 分支处理器对象声明、引用计数与 IUnknown 实现
// 默认构建（未定义 CSKF_BUILD_CONTROL_EXE）生成自备 Shell 扩展 DLL；调试追踪仅写 OutputDebugStringW。
namespace {
// 调试追踪宏：只接受字符串字面量，避免在 explorer.exe 宿主内分配内存或写文件
#define CSKF_TRACE(msg) OutputDebugStringW(L"[cskf-shellext] " msg L"\n")
// 全局存活对象数与 LockServer 计数，供 DllCanUnloadNow 判断是否可卸载
volatile LONG g_liveObjects = 0;
volatile LONG g_serverLocks = 0;
// 命令偏移固定为 0，与 QueryContextMenu 返回的命令数 1 对应
constexpr UINT kMenuCmdOffset = 0;
// 菜单显示文本、verb 与帮助文本常量；verb 同时用于 InvokeCommand 与 GetCommandString 的 GCS_VERB*
const wchar_t kMenuText[] = L"CSKF Lab Shell Extension";
const char kVerbAnsi[] = "cskflab";
const wchar_t kVerbWide[] = L"cskflab";
const wchar_t kHelpTextW[] = L"CSKF lab shell extension (shows a message only)";
const char kHelpTextA[] = "CSKF lab shell extension (shows a message only)";
// CShellExtObj：同一对象实现 IShellExtInit/IContextMenu（右键扩展）与 IExtractIconW/IPersistFile（图标处理器变体）。
// 所有方法均在 explorer.exe 进程内执行；Initialize 与 QueryContextMenu 只做内存与少量字符串操作，不弹 UI、不写文件。
class CShellExtObj final : public IShellExtInit, public IContextMenu,
                           public IExtractIconW, public IPersistFile {
public:
    CShellExtObj();
    ~CShellExtObj();
    // IUnknown（多接口继承只实现一份 QueryInterface/AddRef/Release）
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override;
    STDMETHODIMP_(ULONG) AddRef() override;
    STDMETHODIMP_(ULONG) Release() override;
    // IShellExtInit
    STDMETHODIMP Initialize(PCIDLIST_ABSOLUTE pidlFolder, IDataObject* pdtobj, HKEY hkeyProgID) override;
    // IContextMenu
    STDMETHODIMP QueryContextMenu(HMENU hmenu, UINT indexMenu, UINT idCmdFirst, UINT idCmdLast, UINT uFlags) override;
    STDMETHODIMP InvokeCommand(CMINVOKECOMMANDINFO* pici) override;
    STDMETHODIMP GetCommandString(UINT_PTR idCmd, UINT uType, UINT* pReserved, LPSTR pszName, UINT cchMax) override;
    // IExtractIconW
    STDMETHODIMP GetIconLocation(UINT uFlags, LPWSTR szIconFile, UINT cchMax, int* piIndex, UINT* pwFlags) override;
    STDMETHODIMP Extract(LPCWSTR pszFile, UINT nIconIndex, HICON* phiconLarge, HICON* phiconSmall, UINT nIconSize) override;
    // IPersist / IPersistFile
    STDMETHODIMP GetClassID(CLSID* pclsid) override;
    STDMETHODIMP Load(LPCOLESTR pszFileName, DWORD dwMode) override;
    STDMETHODIMP Save(LPCOLESTR pszFileName, BOOL fRemember) override;
    STDMETHODIMP SaveCompleted(LPCOLESTR pszFileName) override;
    STDMETHODIMP GetCurFile(LPOLESTR* ppszFileName) override;
private:
    volatile LONG m_ref = 1;
    wchar_t m_targetPath[MAX_PATH] = {}; // 最近一次 Initialize/Load 传入的目标文件或文件夹路径
};
// CShellExtObj 构造：登记存活对象计数，供 DllCanUnloadNow 判断
CShellExtObj::CShellExtObj() { InterlockedIncrement(&g_liveObjects); }
// CShellExtObj 析构：减少存活对象计数；不在析构中做 COM 或 UI 操作
CShellExtObj::~CShellExtObj() { InterlockedDecrement(&g_liveObjects); }
// QueryInterface：按 shell 请求的 IID 返回对应基类指针；不支持时返回 E_NOINTERFACE，不递增引用计数。
// 注意 QueryInterface 失败会让 shell 静默跳过本处理器（菜单项不显示、图标不变），属清单列出的失败分支。
STDMETHODIMP CShellExtObj::QueryInterface(REFIID riid, void** ppv) {
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    // 按接口族分别转换为对应基类指针；多继承下不能把 IShellExtInit* 直接当 IContextMenu* 用
    if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IShellExtInit))
        *ppv = static_cast<IShellExtInit*>(this);
    else if (IsEqualIID(riid, IID_IContextMenu))
        *ppv = static_cast<IContextMenu*>(this);
    else if (IsEqualIID(riid, IID_IExtractIconW))
        *ppv = static_cast<IExtractIconW*>(this);
    else if (IsEqualIID(riid, IID_IPersistFile))
        *ppv = static_cast<IPersistFile*>(this);
    else
        return E_NOINTERFACE; // shell 只按已注册接口查询，失败时静默跳过
    AddRef(); // 成功返回接口指针前增加引用计数
    return S_OK;
}
// AddRef：原子增加引用计数并返回新值
STDMETHODIMP_(ULONG) CShellExtObj::AddRef() {
    return static_cast<ULONG>(InterlockedIncrement(&m_ref));
}
// Release：原子减少引用计数；归零时 delete 自身，返回剩余计数
STDMETHODIMP_(ULONG) CShellExtObj::Release() {
    LONG r = InterlockedDecrement(&m_ref);
    if (r == 0) delete this;
    return static_cast<ULONG>(r);
}
```

条件：见卡头前提；DLL 必须为 x64 构建并由 HKCU 注册表指向；调试追踪只在附加调试器或启用 DebugView 等工具时可见，不影响功能。

检测/噪声：本段无系统 API 调用；`CSKF_TRACE` 仅调用 `OutputDebugStringW`，不写文件、不联网；后续段在 `explorer.exe` 内加载时由 Sysmon 7（ImageLoad）观测。

### 17. DLL 分支：IShellExtInit 与 IContextMenu 实现

本段实现右键菜单处理器的核心方法：`Initialize` 从 `IDataObject` 的 `CF_HDROP` 读取第一个文件路径（文件夹背景右键退回 `pidlFolder` 路径），失败仍返回 `S_OK` 且不阻塞；`QueryContextMenu` 在非 `CMF_DEFAULTONLY` 时用 `InsertMenuItemW` 插入一项演示菜单并返回命令数 1；`InvokeCommand` 只识别本扩展的命令偏移 0 或字符串 verb，点击后弹出显示目标路径的只读 `MessageBoxW`，不执行外部命令、不写文件；`GetCommandString` 为 verb/帮助文本与有效性查询提供 A/W 文本。

```cpp
// ShellExtHijack.cpp 第 17/19 段：DLL 分支 IShellExtInit 与 IContextMenu 实现
// Initialize：从 IDataObject 的 CF_HDROP 取第一个文件路径（文件右键），取不到时退回 pidlFolder 路径（文件夹背景右键）。
// 只记录路径，不修改文件；任何失败都返回 S_OK 并保留空路径，避免拖慢或中断 explorer 菜单构建。
STDMETHODIMP CShellExtObj::Initialize(PCIDLIST_ABSOLUTE pidlFolder, IDataObject* pdtobj, HKEY hkeyProgID) {
    (void)hkeyProgID; // ProgID 键句柄本卡不使用，不据此限制扩展范围
    CSKF_TRACE("IShellExtInit::Initialize");
    m_targetPath[0] = L'\0';
    // 1) 优先读取 CF_HDROP：一次性取得选中项列表，只取第 0 项
    if (pdtobj) {
        FORMATETC fe{};
        fe.cfFormat = CF_HDROP;
        fe.dwAspect = DVASPECT_CONTENT;
        fe.lindex = -1;
        fe.tymed = TYMED_HGLOBAL;
        STGMEDIUM stg{};
        if (SUCCEEDED(pdtobj->GetData(&fe, &stg))) {
            HDROP hdrop = static_cast<HDROP>(GlobalLock(stg.hGlobal));
            if (hdrop) {
                DragQueryFileW(hdrop, 0, m_targetPath, MAX_PATH);
                GlobalUnlock(stg.hGlobal);
            }
            ReleaseStgMedium(&stg); // 归还 GetData 分配的介质
        }
    }
    // 2) 文件夹空白处右键时没有 CF_HDROP，退回 pidlFolder 根路径
    if (!m_targetPath[0] && pidlFolder) {
        SHGetPathFromIDListW(pidlFolder, m_targetPath);
    }
    return S_OK;
}
// QueryContextMenu：在右键菜单插入一项演示命令，返回本次占用的命令数 1。
STDMETHODIMP CShellExtObj::QueryContextMenu(HMENU hmenu, UINT indexMenu, UINT idCmdFirst, UINT idCmdLast, UINT uFlags) {
    if (!hmenu) return E_INVALIDARG;
    // CMF_DEFAULTONLY 表示只取默认动作（双击/回车），此时不插入扩展菜单项
    if (uFlags & CMF_DEFAULTONLY) return MAKE_HRESULT(SEVERITY_SUCCESS, FACILITY_NULL, 0);
    // 命令 id 从 idCmdFirst 起分配 1 个；无足够 id 范围时返回失败，由 shell 继续其他处理器
    if (idCmdFirst >= idCmdLast) return E_FAIL;
    MENUITEMINFOW mii{};
    mii.cbSize = sizeof(mii);
    mii.fMask = MIIM_ID | MIIM_STATE | MIIM_FTYPE | MIIM_STRING;
    mii.fType = MFT_STRING;
    mii.fState = MFS_ENABLED;
    mii.wID = idCmdFirst + kMenuCmdOffset;
    mii.dwTypeData = const_cast<LPWSTR>(kMenuText);
    // indexMenu 为 shell 指定的插入位置；TRUE 表示按菜单项位置索引
    if (!InsertMenuItemW(hmenu, indexMenu, TRUE, &mii))
        return HRESULT_FROM_WIN32(GetLastError());
    return MAKE_HRESULT(SEVERITY_SUCCESS, FACILITY_NULL, 1);
}
// InvokeCommand：仅处理本扩展的命令偏移/verb；动作只弹一个只读提示框，不执行外部命令、不写文件、不联网。
STDMETHODIMP CShellExtObj::InvokeCommand(CMINVOKECOMMANDINFO* pici) {
    if (!pici) return E_INVALIDARG;
    // lpVerb 高 16 位为 0 时低 16 位是命令偏移；否则按字符串 verb 比较
    bool match = false;
    ULONG_PTR verb = reinterpret_cast<ULONG_PTR>(pici->lpVerb);
    if (HIWORD(verb) == 0)
        match = (LOWORD(verb) == kMenuCmdOffset);
    else if (pici->lpVerb)
        match = (lstrcmpiA(pici->lpVerb, kVerbAnsi) == 0);
    if (!match) return E_FAIL; // 非本扩展命令，交回 shell 处理
    // 提示框显示 Initialize/Load 记录的目标路径，用于靶场观察触发与加载
    std::wstring msg = L"CSKF lab shell extension invoked.\nTarget: ";
    msg += (m_targetPath[0] ? m_targetPath : L"(unavailable)");
    MessageBoxW(pici->hwnd, msg.c_str(), kMenuText, MB_OK | MB_ICONINFORMATION);
    return S_OK;
}
// GetCommandString：向 shell 提供 verb、帮助文本与有效性查询；Unicode 请求把 LPSTR 缓冲按 wchar_t* 写入，长度以字符计。
STDMETHODIMP CShellExtObj::GetCommandString(UINT_PTR idCmd, UINT uType, UINT* pReserved, LPSTR pszName, UINT cchMax) {
    (void)pReserved; // 保留参数，按文档忽略
    if (idCmd != kMenuCmdOffset) return S_FALSE; // 非本扩展命令不提供文本
    if (uType == GCS_VALIDATEA || uType == GCS_VALIDATEW) return S_OK; // 命令偏移有效
    if (!pszName || cchMax == 0) return E_INVALIDARG;
    // 4 个文本查询按宽/窄与 verb/help 分支复制并截断，wcsncpy_s/strncpy_s 以 cchMax 为字符数上限
    switch (uType) {
    case GCS_VERBW:
        wcsncpy_s(reinterpret_cast<wchar_t*>(pszName), cchMax, kVerbWide, _TRUNCATE);
        return S_OK;
    case GCS_HELPTEXTW:
        wcsncpy_s(reinterpret_cast<wchar_t*>(pszName), cchMax, kHelpTextW, _TRUNCATE);
        return S_OK;
    case GCS_VERBA:
        strncpy_s(pszName, cchMax, kVerbAnsi, _TRUNCATE);
        return S_OK;
    case GCS_HELPTEXTA:
        strncpy_s(pszName, cchMax, kHelpTextA, _TRUNCATE);
        return S_OK;
    default:
        return E_NOTIMPL; // 未定义的 uType 交回 E_NOTIMPL
    }
}
```

条件：见卡头前提；`Initialize`/`QueryContextMenu`/`GetCommandString` 在 `explorer.exe` 线程内调用，必须保持短耗时、无阻塞；`InvokeCommand` 的 `MessageBoxW` 仅用于隔离靶场观察，点击“确定”后返回。

检测/噪声：`explorer.exe` 加载本 DLL 时产生 Sysmon 7（ImageLoad：`ImageLoaded` 指向 `<SELF_DLL>`，`Signed` 可能为 false，`Image` 为 `explorer.exe`）；点击菜单项没有文件或网络副作用，仅在桌面出现提示框；`QueryContextMenu` 插入菜单本身不产生注册表或文件事件。

### 18. DLL 分支：IExtractIconW 与 IPersistFile 实现

本段实现 IconHandler 变体所需接口：`IExtractIconW::GetIconLocation` 返回 `%SystemRoot%\System32\shell32.dll` 与演示图标索引（`GIL_OPENICON` 取 4，否则取 3），`Extract` 返回 `S_FALSE` 让外壳按前者结果提取；`IPersistFile` 的 `Load` 保存外壳传入的文件/文件夹路径，`GetCurFile` 用 `CoTaskMemAlloc` 返回路径副本，`GetClassID` 返回 `E_NOTIMPL`、`Save` 返回 `E_NOTIMPL`、`SaveCompleted` 返回 `S_OK`。接口只读文件路径，不读取文件内容。

```cpp
// ShellExtHijack.cpp 第 18/19 段：DLL 分支 IExtractIconW 与 IPersistFile 实现
// GetIconLocation：图标处理器变体接口；返回系统 shell32.dll 的演示图标文件与索引，不捆绑外部图标资源。
STDMETHODIMP CShellExtObj::GetIconLocation(UINT uFlags, LPWSTR szIconFile, UINT cchMax, int* piIndex, UINT* pwFlags) {
    if (!szIconFile || !piIndex || !pwFlags || cchMax == 0) return E_INVALIDARG;
    wchar_t sysDir[MAX_PATH] = {};
    if (!GetSystemDirectoryW(sysDir, MAX_PATH))
        return HRESULT_FROM_WIN32(GetLastError());
    // 系统目录 + shell32.dll；关闭/打开文件夹使用不同演示索引，便于观察图标变化
    std::wstring iconPath = std::wstring(sysDir) + L"\\shell32.dll";
    if (iconPath.size() >= cchMax) return E_FAIL; // 缓冲不足时不截断路径，直接失败
    wcsncpy_s(szIconFile, cchMax, iconPath.c_str(), _TRUNCATE);
    *piIndex = (uFlags & GIL_OPENICON) ? 4 : 3;
    *pwFlags = 0; // 0 表示由 shell 从 szIconFile + piIndex 提取
    return S_OK;
}
// Extract：返回 S_FALSE 让 shell 按 GetIconLocation 的结果自行提取图标；本卡不创建或缓存 HICON。
STDMETHODIMP CShellExtObj::Extract(LPCWSTR pszFile, UINT nIconIndex, HICON* phiconLarge, HICON* phiconSmall, UINT nIconSize) {
    (void)pszFile; (void)nIconIndex; (void)phiconLarge; (void)phiconSmall; (void)nIconSize;
    return S_FALSE;
}
// GetClassID：IPersist 基接口；本卡不依赖固定 CLSID，返回 E_NOTIMPL 由 shell 走 IPersistFile::Load。
STDMETHODIMP CShellExtObj::GetClassID(CLSID* pclsid) {
    if (!pclsid) return E_POINTER;
    *pclsid = CLSID_NULL;
    return E_NOTIMPL;
}
// Load：图标处理器变体由 shell 传入被绘制文件/文件夹的完整路径；只保存副本，不做文件读取。
STDMETHODIMP CShellExtObj::Load(LPCOLESTR pszFileName, DWORD dwMode) {
    (void)dwMode;
    if (!pszFileName) return E_INVALIDARG;
    size_t len = wcslen(pszFileName);
    if (len == 0 || len >= MAX_PATH) return E_FAIL; // 超长路径不记录，返回失败不影响 shell 回退默认图标
    wcsncpy_s(m_targetPath, MAX_PATH, pszFileName, _TRUNCATE);
    CSKF_TRACE("IPersistFile::Load");
    return S_OK;
}
// Save：图标处理器只读，不支持写回，返回 E_NOTIMPL；SaveCompleted 满足接口语义返回 S_OK。
STDMETHODIMP CShellExtObj::Save(LPCOLESTR pszFileName, BOOL fRemember) {
    (void)pszFileName; (void)fRemember;
    return E_NOTIMPL;
}
STDMETHODIMP CShellExtObj::SaveCompleted(LPCOLESTR pszFileName) {
    (void)pszFileName;
    return S_OK;
}
// GetCurFile：用 COM 任务分配器返回最近一次 Load 的路径副本；无路径时返回 S_FALSE 并置空指针。
STDMETHODIMP CShellExtObj::GetCurFile(LPOLESTR* ppszFileName) {
    if (!ppszFileName) return E_POINTER;
    *ppszFileName = nullptr;
    if (!m_targetPath[0]) return S_FALSE;
    size_t chars = wcslen(m_targetPath) + 1;
    LPOLESTR copy = static_cast<LPOLESTR>(CoTaskMemAlloc(chars * sizeof(wchar_t)));
    if (!copy) return E_OUTOFMEMORY;
    wcsncpy_s(copy, chars, m_targetPath, _TRUNCATE);
    *ppszFileName = copy;
    return S_OK;
}
```

条件：见卡头前提；仅当控制程序以 `variant=icon` 或 `both` 注册 `Folder\shellex\IconHandler` 时，外壳才会查询 `IExtractIconW`/`IPersistFile`；不同 Windows 版本对 `Extract` 返回 `S_FALSE` 的处理与 `GIL_OPENICON` 语义可能略有差异，需实机核对。

检测/噪声：无独立文件或网络行为；图标渲染在 `explorer.exe` 内进行，若发生崩溃会表现为桌面外壳异常（加载前已由第 11 段 PE 校验降低此风险）；图标变化本身需结合注册表写入与 Sysmon 7 观测。

### 19. DLL 分支：类工厂、DllGetClassObject/DllCanUnloadNow 与 DllMain

本段定义标准类工厂 `CClassFactory`（`QueryInterface` 只暴露 `IUnknown`/`IClassFactory`，拒绝聚合，`CreateInstance` 创建 `CShellExtObj` 后按请求 `riid` 查询接口，`LockServer` 增减 `g_serverLocks`），关闭匿名命名空间后导出 `DllGetClassObject`（只接受 `IID_IClassFactory`/`IID_IUnknown`，不绑定固定 CLSID，其余返回 `CLASS_E_CLASSNOTAVAILABLE`）、`DllCanUnloadNow`（对象与锁计数都为 0 时返回 `S_OK`）与 `DllMain`（仅 `DLL_PROCESS_ATTACH` 时 `DisableThreadLibraryCalls`），最后用 `#endif` 结束双构建条件。

```cpp
// ShellExtHijack.cpp 第 19/19 段：DLL 分支类工厂、DllGetClassObject/DllCanUnloadNow 与 DllMain
// CClassFactory：返回 CShellExtObj 的标准类工厂，维护自身引用计数并计入全局存活对象数。
class CClassFactory final : public IClassFactory {
public:
    CClassFactory() { InterlockedIncrement(&g_liveObjects); }
    ~CClassFactory() { InterlockedDecrement(&g_liveObjects); }
    // QueryInterface：类工厂只暴露 IUnknown 与 IClassFactory，其它 IID 返回 E_NOINTERFACE
    STDMETHODIMP QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (!IsEqualIID(riid, IID_IUnknown) && !IsEqualIID(riid, IID_IClassFactory))
            return E_NOINTERFACE;
        *ppv = static_cast<IClassFactory*>(this);
        AddRef();
        return S_OK;
    }
    // AddRef/Release：原子维护工厂自身引用计数，归零时 delete 自身
    STDMETHODIMP_(ULONG) AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&m_ref));
    }
    STDMETHODIMP_(ULONG) Release() override {
        LONG r = InterlockedDecrement(&m_ref);
        if (r == 0) delete this;
        return static_cast<ULONG>(r);
    }
    // CreateInstance：拒绝聚合；创建处理器对象后按调用方请求的 riid 做 QueryInterface。
    // 请求到不支持的接口时返回 E_NOINTERFACE，此时对象随即释放，shell 可能静默跳过处理器。
    STDMETHODIMP CreateInstance(IUnknown* pUnkOuter, REFIID riid, void** ppv) override {
        if (pUnkOuter) return CLASS_E_NOAGGREGATION;
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        auto* obj = new (std::nothrow) CShellExtObj();
        if (!obj) return E_OUTOFMEMORY;
        HRESULT hr = obj->QueryInterface(riid, ppv);
        obj->Release(); // 抵消构造时的初始引用计数（m_ref=1），调用方接口指针自持一份
        return hr;
    }
    // LockServer：配合 DllCanUnloadNow，锁定期间禁止卸载 DLL
    STDMETHODIMP LockServer(BOOL fLock) override {
        if (fLock) InterlockedIncrement(&g_serverLocks);
        else InterlockedDecrement(&g_serverLocks);
        return S_OK;
    }
private:
    volatile LONG m_ref = 1;
};
} // namespace
// DllGetClassObject：COM 加载入口；只接受 IClassFactory/IUnknown 请求，不绑定固定 CLSID。
// 本卡把 CLSID 绑定交给 HKCU 注册表（InprocServer32 路径）与隔离靶场配置；shell 传入注册的 CLSID 时接受任意值。
extern "C" __declspec(dllexport) HRESULT __stdcall DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    (void)rclsid; // CLSID 仅用于 shell 定位本 DLL，工厂本身不按 CLSID 区分行为
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (!IsEqualIID(riid, IID_IUnknown) && !IsEqualIID(riid, IID_IClassFactory))
        return CLASS_E_CLASSNOTAVAILABLE; // 请求的类工厂接口不提供
    auto* factory = new (std::nothrow) CClassFactory();
    if (!factory) return E_OUTOFMEMORY;
    HRESULT hr = factory->QueryInterface(riid, ppv);
    factory->Release();
    return hr;
}
// DllCanUnloadNow：无存活对象且无 LockServer 锁定时返回 S_OK，shell 可卸载本 DLL。
extern "C" __declspec(dllexport) HRESULT __stdcall DllCanUnloadNow() {
    return (g_liveObjects == 0 && g_serverLocks == 0) ? S_OK : S_FALSE;
}
// DllMain：进程附加时禁用线程附加通知以减少加载器锁内工作，不做 COM、UI 或文件操作。
extern "C" BOOL APIENTRY DllMain(HMODULE hModule, DWORD ulReason, LPVOID lpReserved) {
    (void)lpReserved;
    if (ulReason == DLL_PROCESS_ATTACH)
        DisableThreadLibraryCalls(hModule);
    return TRUE;
}
#endif // CSKF_BUILD_CONTROL_EXE
```

条件：见卡头前提；DLL 由 `explorer.exe` 按 `InprocServer32` 加载；导出名 `DllGetClassObject`/`DllCanUnloadNow` 与第 11 段 PE 校验期望一致（32 位构建会被 `--selftest`/`--register` 拒绝，且 x64 资源管理器不会加载 x86 DLL）。

检测/噪声：`explorer.exe` 加载 DLL 产生 Sysmon 7（ImageLoad）；后续创建/释放处理器对象本身无系统事件；`DllMain` 只调用 `DisableThreadLibraryCalls`，不写文件、不联网、不访问注册表。

## 预期行为与失败分支

正常链路（隔离测试机）：构建 `ShellExtHijack.dll` 与 `ShellExtControl.exe` 到同一目录 → 在测试目录放置可选 `cskf.json` → `ShellExtControl.exe --selftest` 通过（只读）→ `ShellExtControl.exe --register` 保存 `./shellex-state.json` 并写入 `HKCU\Software\Classes\*\shellex\ContextMenuHandlers\<HANDLER_NAME>`、`Directory\shellex\ContextMenuHandlers\<HANDLER_NAME>`、`CLSID\{<HANDLER_CLSID>}\InprocServer32`（默认值为 `<SELF_DLL>` 绝对路径，`ThreadingModel=Apartment`），同时发出 `SHChangeNotify(SHCNE_ASSOCCHANGED)` → 必要时重启 `explorer.exe` 或注销重登后右键文件/文件夹背景，出现“CSKF Lab Shell Extension”菜单项，点击后只弹出带目标路径的提示框；`--status` 显示 `registered=1`；`--cleanup` 按状态文件恢复原值并删除状态文件，再次重启 `explorer.exe` 后菜单项消失。若 `variant=icon` 或 `both`，还会写 `HKCU\Software\Classes\Folder\shellex\IconHandler` 默认值，重启资源管理器后文件夹图标按 `shell32.dll` 演示索引变化。

| 情况 | 预期行为或失败结果 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法与隔离默认值，不读配置、不碰注册表 | 0 | `E_OK` |
| `--selftest`（默认） | 校验配置、DLL 为 x64 PE32+ 且导出 `DllGetClassObject`/`DllCanUnloadNow`、受管注册表值为字符串类型；`stdout` 输出 `selftest ok: ... no_registry_write=1` | 0 | `E_OK`（`selftest.begin`/`dll.verify`/`selftest.ok`） |
| `--status` | 只读打印五槽位状态与 `registered` 标记，不要求 DLL 存在 | 0 | `E_OK`（`reg.status`） |
| `--notify` | 仅调用 `SHChangeNotify(SHCNE_ASSOCCHANGED)` | 0 | `E_OK`（`notify.sent`/`run.done`） |
| `--register` 正常 | 落盘状态文件 → 写键 → 通知；保留键与状态文件供资源管理器加载 | 0 | `E_OK`（`reg.backup`/`reg.write`/`notify.sent`/`run.done`） |
| 写键中途失败（访问被拒） | `RegRollback` 按内存快照恢复已写部分并删除状态文件；若回滚也失败记 `reg.rollback` ERROR | 4 或 3 | `E_PERM` 或回滚失败 `E_VERIFY` |
| `--register` 时状态文件已存在 | 拒绝覆盖旧备份，不改注册表 | 3 | `E_VERIFY` |
| 受管位置已有非字符串类型值 | `--selftest` 与 `--register` 均拒绝，避免破坏既有系统配置 | 3 | `E_VERIFY` |
| `<SELF_DLL>` 不存在 | `--selftest`/`--register` 在写注册表前失败 | 1 | `E_NOT_FOUND` |
| DLL 为 x86/ARM64、非 PE32+、无 DLL 特征或缺少导出 | 在写注册表前拒绝；x64 资源管理器本身也不会加载 x86 DLL | 3 | `E_VERIFY` |
| 注册成功但右键看不到菜单项 | 可能原因：`SHChangeNotify` 后 `explorer.exe` 仍缓存旧处理器列表或旧 DLL；需重启 `explorer.exe` 或注销重登；也可能是 DLL `QueryInterface` 未返回 `IContextMenu` 被外壳静默跳过（Sysmon 7 已有加载时重点查接口实现） | — | 控制程序不改退出码；看 `--status` 与 `explorer.exe` 加载记录 |
| 删除键后菜单项/图标仍残留 | 运行中的 `explorer.exe` 仍持有已加载 DLL，重启或注销后消失；DLL 被占用时删除 DLL 文件会失败 | — | 见「清理与回滚」 |
| `--cleanup` 有状态文件 | 核对配置一致后恢复五槽位原值、删除状态文件、通知外壳；可选 `--restart-explorer` 重启 `explorer.exe` | 0 | `E_OK`（`reg.restore`/`notify.sent`/`run.done`） |
| `--cleanup` 无状态文件 | 仅删除与当前配置完全匹配的字符串值；遇到不一致/非字符串值保留并记 WARN | 0 或 3 | `E_VERIFY`（`cleanup.skip`/`cleanup.partial`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在 | 不进入配置合并 | 1 | `E_ARG` |
| JSON 语法错误、BOM、重复键、非 UTF-8、空文件、顶层非对象、超 1 MiB、尾随内容 | 文件层拒绝 | 3 | `E_JSON` |
| 已知字段非字符串；`--register` 状态文件损坏或与当前配置不匹配；32 位构建运行 | 校验失败，不继续写入 | 3 | `E_VERIFY` |
| 配置/DLL/状态文件读取被拒；注册表写入被拒 | 不继续或由守卫回滚 | 4 | `E_PERM` |

本卡 `--selftest` 期望 `stdout`（写卡时未在本机运行，以下数字除 `dll_bytes` 外均为固定文案，实际以本地运行为准）：

```text
selftest ok: handler=CSKFLabShellExt clsid={7A5C0010-0000-4000-8000-000000000010} variant=context dll=C:\lab\shell-ext\ShellExtHijack.dll dll_bytes=<文件字节数> x64=1 exports=2 state_file=0 no_registry_write=1
```

## 对应检测观测

以下观测点来自本卡注册表结构、Shell 加载链与库内检测资料（[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[T1546.015 Atomic 测试](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.md)、[T1546.003/T1546.015 片段注释](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md) 与 [olafhartong Sysmon shell hijack 规则片段](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_shell_hijack.xml)）；本卡只做文档核对，**未在实机采集 Sysmon 或其他遥测**，事件号与字段名以目标 Windows 版本 manifest 为准，具体规则名、阈值与抑制条件**在隔离机采集后回填**。

- **Sysmon 7（ImageLoad，资源管理器加载自备 DLL）**：`--register` 后的右键触发或资源管理器启动时，`explorer.exe` 按 `InprocServer32` 加载 `<SELF_DLL>`，产生事件 7：`Image` 为 `C:\Windows\Explorer.EXE`（或 `C:\Windows\explorer.exe`），`ImageLoaded` 为 `<SELF_DLL>` 的绝对路径，`Hashes`/`Signed`/`Signature`/`SignatureStatus` 显示未签名或签名与路径不符，`User` 为当前测试用户。典型特征：`ImageLoaded` 位于用户可写目录（如 `C:\lab\...`、`%APPDATA%`、`%TEMP%`、下载目录），不在 `System32`/`WinSxS`/Program Files；同一 `explorer.exe` 进程短时间内出现多个非系统 DLL 或此前未出现过的 `DllGetClassObject` 导出模块。注意 sysmon 默认配置可能用 `ImageLoad` 排除/仅记录特定路径，须确认 `ImageLoad` 采集开启且未把该目录加入排除列表；未签名 DLL 在启用 Smart App Control/AppLocker/策略时可能直接加载失败，此时 Sysmon 7 可能不出现，需结合注册表事件与外壳行为判断。`--cleanup`/重启 `explorer.exe` 后若不再加载，可对比重启前后事件。
- **Sysmon 12/13（注册表对象创建/删除与值写入）**：控制程序 `--register` 写入 HKCU 产生注册表事件（Sysmon 12 为键创建/删除，13 为值设置；创建键并在其中写值可能表现为先 12 后 13 或单条 13，取决于 Sysmon 版本与配置）。关注字段 `TargetObject` 与 `Details`：`HKCU\Software\Classes\*\shellex\ContextMenuHandlers\<HANDLER_NAME>` 的 `(Default)` 值变为 `{<HANDLER_CLSID>}`；`HKCU\Software\Classes\Directory\shellex\ContextMenuHandlers\<HANDLER_NAME>` 同上；`HKCU\Software\Classes\CLSID\{<HANDLER_CLSID>}\InprocServer32` 默认值为 `<SELF_DLL>` 绝对路径且 `ThreadingModel` 值为 `"Apartment"`；`variant=icon`/`both` 时 `HKCU\Software\Classes\Folder\shellex\IconHandler` 默认值变为 `{<HANDLER_CLSID>}`。库内 olafhartong 配置的 `technique_id=T1546.015` 规则片段会包含 `\Classes\Directory`、`\Classes\Folder`、`\ShellEx\ContextMenuHandlers`（以及 `\Classes\AllFilesystemObjects`、`\Classes\Drive` 等）并采集 `RegistryEvent`；本卡 `*` 路径的 `\Classes\*` 不一定被该片段的 `contains` 名单覆盖，若需覆盖应对 `TargetObject` 增加 `\shellex\ContextMenuHandlers`/`\shellex\IconHandler`/`\CLSID\` 且 `InprocServer32` 的包含匹配，并在隔离机取基线。`--cleanup` 删除/恢复时产生对应的 12/13 或值删除事件，可用来核对清理是否完成。
- **Sysmon 11（FileCreate）**：`--register` 在控制程序当前工作目录创建 `./shellex-state.json`（值已十六进制编码，不含明文系统配置），产生事件 11：`Image` 为 `ShellExtControl.exe`，`TargetFilename` 以 `shellex-state.json` 结尾；把 `<SELF_DLL>` 复制到测试目录也会产生 DLL 的 FileCreate（`Image` 为复制工具或控制程序，`TargetFilename` 为 `<SELF_DLL>`）。若 DLL 经共享目录或解压释放，结合 11 的 `Hashes`/`CreationUtcTime` 与 7 的 `ImageLoaded` 关联。`--cleanup` 删除状态文件通常表现为 Sysmon 23（FileDelete，若启用）或文件审计，而非 11。
- **进程与行为线索（Sysmon 1 / 4688）**：运行 `ShellExtControl.exe --register/--cleanup` 产生进程创建事件：`Image` 为 `ShellExtControl.exe`，`CommandLine` 含动作与可选占位符值，`ParentImage` 为测试终端或脚本宿主；`--restart-explorer` 产生 `explorer.exe` 终止与重新创建（Sysmon 1 或安全日志 4688、进程退出审计；具体退出事件号随审计策略）。点击菜单项只弹提示框，不产生子进程、文件或网络事件，这是本卡 DLL 与真实恶意扩展的区别，但检测规则不应依赖“无后续行为”来判定良性。
- **注册表基线与误报面**：合法软件也会注册 Shell 扩展：`ContextMenuHandlers` 下常见 7-Zip、TortoiseGit/SVN、压缩软件、杀毒、云盘、截图与开发工具；`InprocServer32` 指向已签名且在 `Program Files`/`System32` 的 DLL；`Folder\shellex\IconHandler` 可能由 OneDrive 等合法组件使用。判别重点是多字段组合：HKCU 而非 HKLM、新建 `<HANDLER_NAME>` 子键默认值指向不寻常或自建 CLSID、同 CLSID 的 `InprocServer32` 默认值位于用户可写目录、DLL 未签名或签名者与软件不符、`explorer.exe` 随后加载该路径（Sysmon 7）、以及同一时刻出现状态文件或其他脚本行为。误报来源包括开发/测试环境安装壳层工具、便携软件注册 HKCU 扩展、沙箱分析工具；需在隔离测试机采集“无本卡机制”的基线（常见软件安装前后、资源管理器启动时的 Sysmon 7/13）后再定阈值。库内规则目录见 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)；本卡未提供专属 Sigma/YARA 规则，规则名与阈值**在隔离机采集后回填**。
- **ATT&CK 回填**：Shell 扩展处理程序通过修改 `HKCU\Software\Classes` 的 `shellex` 与 COM `InprocServer32` 让 `explorer.exe` 加载自备 DLL，属于 **T1546.015 Event Triggered Execution: Component Object Model Hijacking**（<https://attack.mitre.org/techniques/T1546/015/>，清单行候选技术 ID 已核对为该项）；库内 [WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md) 与 [T1546.015 Atomic 测试](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.md) 记录了 CLSID `InprocServer32`/`TreatAs` 类劫持，而本卡的触发点为 `explorer.exe` 按 `shellex` 注册加载，属于 T1546.015 的 Shell 扩展变体；若后续库内检测映射新增 Shell 扩展条目，应把规则链接回填到本节。注意本卡不提供真实恶意载荷，检测应聚焦注册项位置、DLL 路径/签名与 `explorer.exe` 模块加载关系，而非仅匹配测试用默认名 `CSKFLabShellExt`（更名后该字面特征即失效）。

## 清理与回滚

本卡编写时未在宿主环境执行注册、未写注册表、未启动资源管理器；以下步骤用于在隔离测试机实际运行后的清理与验证，按顺序执行：

- **程序内清理（优先）**：确认 `./shellex-state.json` 仍在控制程序工作目录时，执行 `.\ShellExtControl.exe --cleanup`，程序会核对状态文件与当前配置一致后按快照恢复五槽位原值并删除状态文件，再调用 `SHChangeNotify(SHCNE_ASSOCCHANGED)`；在隔离测试机可加 `--restart-explorer`（`.\ShellExtControl.exe --cleanup --restart-explorer`），由程序结束并重新启动 `explorer.exe`。状态文件丢失时才使用保守清理（同一命令自动进入），它只删除与当前配置完全匹配的值，遇到不匹配值会保留并以退出码 3 结束，此时人工核对后处理，不要强行删除不认识的值。清理完成后运行 `.\ShellExtControl.exe --status`，确认 `registered=0`（且五槽位均为 `absent` 或回到原值）。
- **手动回滚（状态文件损坏或需离线清理时）**：先结束占用 DLL 的 `explorer.exe` 或重启机器，再在命令提示符逐项删除/恢复，执行前建议先 `reg export` 备份当前值用于核对：
  - `reg delete "HKCU\Software\Classes\*\shellex\ContextMenuHandlers\<HANDLER_NAME>" /f`
  - `reg delete "HKCU\Software\Classes\Directory\shellex\ContextMenuHandlers\<HANDLER_NAME>" /f`
  - `reg delete "HKCU\Software\Classes\CLSID\{<HANDLER_CLSID>}" /f`（仅删除由 `<HANDLER_CLSID>` 指向的自建类键；若该 CLSID 上曾有其它值，应按状态文件或事先 `reg export` 的备份恢复，不应用通配符删除整个 `CLSID` 分支）
  - 若注册过 IconHandler 变体：先 `reg query "HKCU\Software\Classes\Folder\shellex\IconHandler" /ve` 核对默认值是否为 `{<HANDLER_CLSID>}`，确认后才执行 `reg delete "HKCU\Software\Classes\Folder\shellex\IconHandler" /ve /f`；若原值不是自建 CLSID，应改用快照/备份恢复原值，绝不能删除共享键下原有合法配置。
- **重启资源管理器与复验**：手动或程序清理后执行 `taskkill /F /IM explorer.exe`，再 `start explorer.exe`（PowerShell 可用 `Stop-Process -Name explorer -Force; Start-Process explorer.exe`；仅在隔离测试机、确认没有未保存桌面工作后使用）。复验：`reg query "HKCU\Software\Classes\*\shellex\ContextMenuHandlers\<HANDLER_NAME>"` 与 `Directory` 对应路径应返回找不到或不再指向 `{<HANDLER_CLSID>}`；`reg query "HKCU\Software\Classes\CLSID\{<HANDLER_CLSID>}\InprocServer32"` 找不到；`tasklist /m ShellExtHijack.dll` 在重启后不再显示 `explorer.exe` 加载该模块；右键菜单项与图标变体不再出现。
- **删除测试产物**：删除 `./shellex-state.json`、编译产生的 `ShellExtHijack.dll`、`ShellExtHijack.lib`、`ShellExtHijack.exp`、`ShellExtHijack.obj`、`ShellExtControl.exe`、`ShellExtControl.obj`、受控 JSONL 日志文件（如 `selftest.jsonl`）与临时 `cskf.json`；核对仓库中只保留本卡 Markdown，无 DLL、可执行文件、日志或配置残留。若清除了 `CSKF_CONFIG`、`CSKF_HANDLER_NAME`、`CSKF_HANDLER_CLSID`、`CSKF_SELF_DLL`、`CSKF_LOG_LEVEL`、`CSKF_VARIANT` 等临时环境变量，在 PowerShell 执行 `Remove-Item Env:CSKF_* -ErrorAction SilentlyContinue` 或在 Bash 执行 `unset CSKF_CONFIG CSKF_HANDLER_NAME CSKF_HANDLER_CLSID CSKF_SELF_DLL CSKF_LOG_LEVEL CSKF_VARIANT`，并复核 `Get-ChildItem Env:CSKF_*` 为空。
- **失败兜底**：若 `explorer.exe` 重启失败、桌面异常或状态文件无法恢复，直接恢复隔离测试机快照/系统还原点，或在安全环境用事先导出的 `.reg` 备份导入；若 DLL 文件被占用无法删除，先在任务管理器结束测试用户的 `explorer.exe` 或重启机器后再删除；不要把含自建 Shell 扩展注册项的快照或镜像提交入库。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（代码卡格式、写入边界与收尾四节）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-232 需求行与交付约定）。
- [同目录 TreatAs 类重定向劫持](../../com/TreatAs类重定向劫持.md)（单源文件双构建、注册表事务与日志组织方式的同目录参考）、[代码卡 README](../README.md)（本次按限制只写卡文件，未改 README 与交接表）。
- [WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md)、[T1546.015 原子说明](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.md)、[T1546.015 YAML](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.yaml)：T1546.015 的 `InprocServer32`/`TreatAs` 类劫持片段与清理思路（静态阅读，未执行）。
- [olafhartong Sysmon shell hijack 规则片段](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_shell_hijack.xml)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)、[Windows 日志分析](../../../../检测响应/Windows日志分析/README.md)：注册表事件匹配字段、模块加载与文件创建观测面。

### 官方文档与外部核对（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 核对内容 |
| --- | --- | --- | --- |
| Context Menu Handlers | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/shell/context-menu-handlers> | `ContextMenuHandlers` 具名子键默认值为 CLSID、`IShellExtInit::Initialize`/`IContextMenu::QueryContextMenu` 调用顺序与 `HKCU\Software\Classes` 合并视图 |
| Shell Extensions | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/shell/shell-exts> | Shell 扩展类型、进程内 COM 加载与注册要求 |
| IShellExtInit（shlobj_core.h） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nn-shlobj_core-ishellextinit> | `Initialize(pidlFolder, pdtobj, hkeyProgID)` 语义与 `IDataObject` 传递 |
| IContextMenu（shlobj_core.h） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nn-shlobj_core-icontextmenu> | `QueryContextMenu` 返回值与 `CMF_DEFAULTONLY`、`InvokeCommand`、`GetCommandString` 的 A/W 变体 |
| IExtractIconW（shlobj_core.h） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nn-shlobj_core-iextracticonw> | `GetIconLocation` 与 `Extract` 返回值约定、`GIL_OPENICON` 标志 |
| IPersistFile（objbase.h） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/objbase/nn-objbase-ipersistfile> | `Load`/`Save`/`SaveCompleted`/`GetCurFile` 与 `CoTaskMemAlloc` 返回路径 |
| DllGetClassObject / DllCanUnloadNow | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-dllgetclassobject> ；<https://learn.microsoft.com/en-us/windows/win32/api/combaseapi/nf-combaseapi-dllcanunloadnow> | COM DLL 导出入口、类工厂返回与卸载约定 |
| RegCreateKeyExW / RegSetValueExW | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regcreatekeyexw> ；<https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regsetvalueexw> | 子键创建、`REG_SZ` 字节长度与访问权限返回码 |
| SHChangeNotify | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/shlobj_core/nf-shlobj_core-shchangenotify> | `SHCNE_ASSOCCHANGED`、`SHCNF_IDLIST` 通知语义与生效时机限制 |
| MITRE ATT&CK T1546.015 | The MITRE Corporation | <https://attack.mitre.org/techniques/T1546/015/> | Event Triggered Execution: Component Object Model Hijacking；候选技术编号回填 |
| CreateToolhelp32Snapshot / Process32FirstW | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot> | 隔离测试机枚举 `explorer.exe` 与 `TerminateProcess` 重启步骤的 API 语义 |

### 许可

本卡文字与所附 C++17 单源文件为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。文中引用的 Microsoft 产品名称、API 名称、接口/IID 名称、Sysmon 事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；库内引用文件按各自既有许可保留。示例中的 `CSKFLabShellExt`、`7A5C0010-0000-4000-8000-000000000010`、`./ShellExtHijack.dll`、`C:\lab\shell-ext\...`、`shellex-state.json`、`127.0.0.1` 等均为隔离靶场占位或自建测试值，不含真实域名、公网 IP、令牌、凭据、密钥、真实主机信息与真实恶意代码；本卡未执行任何实机注册或资源管理器加载操作。

取得日期：2026-12-23。
