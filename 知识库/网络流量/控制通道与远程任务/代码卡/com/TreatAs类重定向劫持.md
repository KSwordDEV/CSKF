# COM TreatAs 类重定向劫持（R-C2X-230）

语言/运行时：C++17（MSVC x64；单源文件双构建，默认客户端 EXE，定义 `/DCSKF_BUILD_IMPL_DLL` 生成自备实现 DLL） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、`ole32.lib`、`advapi32.lib`、`uuid.lib`、MSVC 19.3x（VS 2022 x64 工具集） ｜ 前提与权限：仅在已授权隔离靶场使用自备或明确允许测试的 CLSID；当前用户可写 `HKCU\Software\Classes\CLSID`；客户端与实现 DLL 同为 x64；写入前导出 `.reg` 备份 ｜ 动作：写 HKCU CLSID TreatAs 与实现类 InprocServer32 → CoCreateInstance 加载自备 DLL 并核对标记 → 恢复并复验 ｜ 占位符：`<TARGET_CLSID>`、`<IMPL_CLSID>`、`<SELF_DLL>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-230，面向防守方学习与隔离靶场教学，说明 Windows COM 的 `TreatAs` 类重定向如何把目标 CLSID 的激活转交给实现 CLSID，以及实现类的 `InprocServer32`（默认值加 `ThreadingModel`）如何决定客户端进程内加载哪个 DLL。主链为：在 `HKCU\Software\Classes\CLSID\{<TARGET_CLSID>}` 下登记 `TreatAs` 指向 `{<IMPL_CLSID>}`，在 `HKCU\Software\Classes\CLSID\{<IMPL_CLSID>}\InprocServer32` 写入 `<SELF_DLL>` 与 `Apartment`，再由同一用户上下文的自备 x64 COM 客户端以 `CLSCTX_INPROC_SERVER` 激活目标 CLSID；客户端用 `CoGetTreatAsClass` 查询当前生效映射，并用自建测试接口 `ICskfLabMarker` 核对加载的确实是本卡 DLL。正常路径结束前由 RAII 回滚对象恢复或删除本次写入的键值，并重新读取注册表复验。

本卡是单源文件 `TreatAsCom.cpp`：默认编译为 `TreatAsClient.exe`，带 `/DCSKF_BUILD_IMPL_DLL` 时编译为 `TreatAsImpl.dll`。DLL 只导出 `DllGetClassObject` 与 `DllCanUnloadNow`，类工厂返回最小 `IUnknown` 对象并通过自建接口返回固定测试标记 `CSKF_LAB_TREATAS_IMPL`；不含真实载荷、不联网、不持久化、不提权、不写服务、计划任务或 HKLM。客户端只写由 `<TARGET_CLSID>` 与 `<IMPL_CLSID>` 派生出的 HKCU 自建键，提供五种动作：`--selftest`（默认，只读校验）、`--apply`（备份、写入、查询、激活、恢复）、`--query`（只查生效映射）、`--activate`（只触发激活）与 `--cleanup`（按配置足迹清理）。

默认 `<TARGET_CLSID>` 为 `{7A5C0001-0000-4000-8000-000000000001}`，`<IMPL_CLSID>` 为 `{7A5C0002-0000-4000-8000-000000000002}`，二者为本卡自建测试标识，不对应任何真实 COM 组件；操作员应用 `CoCreateGuid` 或 `uuidgen` 另行生成并登记归属。`<TARGET_CLSID>` 只允许自备类或已获明确书面授权且无业务依赖的测试类，禁止覆盖真实在用的系统或第三方 COM 组件；`<SELF_DLL>` 只指向本卡构建的自备 DLL。写入前在隔离机执行 `reg export` 备份目标与实现 CLSID 子树，结束后按备份核对。全部示例只使用本机默认值、自建路径与自建 GUID，不含真实域名、公网地址、令牌、密钥或凭据；配置注入、JSON Lines 日志与退出码遵循 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02），卡头、代码单元与收尾四节遵循 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节，写法与注释遵循 [写作规范](../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点

1. **TreatAs 的注册表位置与两种写法**。COM 的 `TreatAs` 让本机解析把某个 CLSID 当作另一个 CLSID 的实现，官方 [TreatAs 文档](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/treatas.md) 记为 `CLSID\{CLSID}` 下的 `REG_SZ` 值 `TreatAs = {CLSID_TreatAs}`，而需求行与部分公开测试（如 [T1546.015.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.yaml) 第 143–144 行）使用 `reg add ...\TreatAs /ve /d ...` 创建 `TreatAs` 子键并写默认值。本卡按需求行先用 `RegCreateKeyExW(HKCU, "Software\Classes\CLSID\{<TARGET_CLSID>}\TreatAs")` 建子键并写默认值，同时在 `Software\Classes\CLSID\{<TARGET_CLSID>}` 上写同名 `REG_SZ` 值 `TreatAs`，使 `CoGetTreatAsClass` 与 `CoCreateInstance` 实际能读到映射；备份、清理与复验同时覆盖子键默认值和同名值，两种写入都会产生 `TargetObject` 含 `\CLSID\{...}\TreatAs` 的 Sysmon 12/13 事件。只写子键默认值可能因注册表键名与值名分属不同命名空间而查不到，这是复现时最常见的失败点。

2. **HKCU 合并视图、权限边界与每机/提权客户端失败分支**。`HKCU\Software\Classes` 与 `HKLM\SOFTWARE\Classes` 共同组成 `HKEY_CLASSES_ROOT` 的合并视图，COM 解析 CLSID 时当前用户的 HKCU 项优先，因此普通用户无需管理员即可重定向自备 CLSID 或覆盖同名 HKLM 注册。合并只对加载了同一用户 hive 的进程生效：以其他身份、系统服务或隔离的每机客户端上下文（需求行概括为“以提权令牌调用的每机 COM 客户端”）激活时，看不到当前交互用户的 HKCU 覆盖，仍按 HKLM 原注册加载原 DLL；若目标 CLSID 在 HKLM 也未注册，则 `CoCreateInstance` 返回 `REGDB_E_CLASSNOTREG`（`0x80040154`）。本卡 `--query` 与 `--apply` 通过只读 `probeMachineTarget` 记录 HKLM 上目标类是否存在原 `TreatAs`/`InprocServer32`，检测到提权令牌时记 `context.elevated` 警告；复现失败分支需在隔离机用单独测试账户或服务上下文运行 `--activate` 或独立客户端，观察本次 HKCU 映射不生效。

3. **实现类的 InprocServer32、ThreadingModel 与套间选择**。`InprocServer32` 默认值为 DLL 路径（`REG_SZ`，本卡写入解析后的绝对路径），`ThreadingModel` 写 `Apartment`：客户端以 `COINIT_APARTMENTTHREADED` 初始化时 COM 在同一 STA 加载 DLL。若线程已用另一套间模式初始化 COM，`CoInitializeEx` 返回 `RPC_E_CHANGED_MODE`（`0x80010106`），属套间不匹配而非注册表失败，此时不能调用 `CoUninitialize`。DLL 位数须与客户端一致：本卡 `--selftest` 与 `--apply` 在写注册表前用只读 PE 解析核对 DLL 为 x64（`IMAGE_FILE_MACHINE_AMD64`、PE32+）并导出 `DllGetClassObject` 与 `DllCanUnloadNow`，不加载 DLL、不执行其代码。

4. **`CoGetTreatAsClass` 查询与激活结果判读**。`CoGetTreatAsClass(target, &effective)` 在存在 `TreatAs` 时返回 `S_OK` 并把 `effective` 填为实现 CLSID；无重定向时通常返回 `S_FALSE` 并令 `effective` 等于 `target`；目标类未注册或查询失败时返回错误 HRESULT（常见 `REGDB_E_CLASSNOTREG=0x80040154`）。本卡把“查询成功且 `effective` 等于 `{<IMPL_CLSID>}`”判为映射生效；`CoCreateInstance` 返回 `S_OK` 只代表拿到 `IUnknown`，还须 `QueryInterface(IID_ICskfLabMarker)` 与 `GetMarker` 返回固定标记，才说明加载的是本卡自备 DLL 而非同名类在 HKLM 的原有实现。代理 DLL 缺 `DllGetClassObject` 时 `CoCreateInstance` 返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`），此时 DLL 可能已被加载（Sysmon 7 可见），不能把激活失败等同于未加载；实现 DLL 位数不符常映射为 `0x800700C1`，依赖缺失常见 `0x8007007E`。

5. **备份、回滚与异常安全**。`--apply` 写入前读取 HKCU 下目标键 `TreatAs` 值、`TreatAs` 子键默认值、实现键 `InprocServer32` 默认值与 `ThreadingModel`，记录是否存在、类型与字符串值；如既有值不是 `REG_SZ`/`REG_EXPAND_SZ` 则拒绝覆盖并退出 3（`E_VERIFY`），避免破坏真实组件。`RegRollback` 在写入前 `Arm()`，正常结束、激活失败或抛出 `CardError` 时都在析构或显式 `Restore(true)` 中按备份恢复或删除：原本不存在的子键用 `RegDeleteTreeW` 删除，原本存在的逐值恢复或删除本次新增值，自动新建的 CLSID 父键只在为空时用 `RegDeleteKeyW` 删除，不强制删除非空键。恢复后重新捕获快照逐字段比较，不一致记 `reg.restore.verify` 并以退出码 3 结束。程序被强杀来不及回滚时，只能按 `.reg` 备份人工恢复或使用 `--cleanup`。

6. **`--cleanup` 的保守删除条件**。`--cleanup` 不带内存备份，只删除“值内容与当前配置完全匹配”的自建足迹：目标键 `TreatAs` 值与 `TreatAs` 子键默认值必须等于 `{<IMPL_CLSID>}`，`InprocServer32` 默认值必须等于解析后的 `<SELF_DLL>`；任一项不匹配即记 WARN 跳过并最终退出 3，避免误删他人或真实组件配置。删除后只用 `RegDeleteKeyW` 尝试删除空父键，父键非空则保留。

7. **单文件双构建与 DLL 边界**。`TreatAsCom.cpp` 第 1 段在 `#ifndef CSKF_BUILD_IMPL_DLL` 前只放共享头文件、默认宏、自建接口与错误类型；客户端逻辑全部位于 `#ifndef` 分支，最后一段位于 `#else` 分支实现 DLL。DLL 的 `DllMain` 只调用 `DisableThreadLibraryCalls`，不在加载器锁内做 COM、线程或文件操作；`DllGetClassObject` 不绑定具体 CLSID 字面值，接受任意传入 CLSID 并只校验 `IID_IClassFactory`/`IID_IUnknown`，由客户端在隔离靶场注入自建 `<IMPL_CLSID>`；对象与工厂引用计数和 `LockServer` 计数用 `Interlocked*` 维护，`DllCanUnloadNow` 仅在无存活对象和锁时返回 `S_OK`。

8. **动作与安全默认值**。未指定动作时默认 `--selftest`，只做配置合并、CLSID/路径/DLL PE 校验与只读 HKLM 探测，不写注册表、不调用 `CoCreateInstance`；`--apply` 是唯一写注册表的动作并由 RAII 回滚；`--query` 与 `--activate` 只读，可用于验证回滚后或跨用户上下文下的失败分支；`--cleanup` 只做匹配足迹清理。各动作都向 `stderr` 写同一套 D02 JSON Lines；`--help` 与 `--selftest` 在 `stdout` 输出可迁移摘要。证据状态为 `文档核对`：机制、注册表结构、HRESULT 与事件号来自库内文档与静态源码核对，**未在 Windows 隔离机编译运行、未采集 Sysmon 或 COM 激活遥测**，不写成 `靶场实测`。

## 配置、占位符与日志

本卡只使用以下占位符：任务给定的 `<TARGET_CLSID>`、`<IMPL_CLSID>`、`<SELF_DLL>`，以及 D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`。三个 COM/路径占位符为本卡新增，跨卡复用前应登记到 D02 第 2 节并同步术语表；源码不硬编码真实组件标识、真实主机路径与凭据。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<TARGET_CLSID>`（本卡新增） | string，默认 `{7A5C0001-0000-4000-8000-000000000001}`；`{8-4-4-4-12}` 十六进制，大小写不敏感，且不得与实现 CLSID 相同 | `target_clsid` | `CSKF_TARGET_CLSID` | `CSKF_TARGET_CLSID_DEFAULT` | `--target-clsid` | 被重定向的目标 CLSID；仅自备或明确允许测试的类，默认值为自建测试标识 |
| `<IMPL_CLSID>`（本卡新增） | string，默认 `{7A5C0002-0000-4000-8000-000000000002}`；格式同上 | `impl_clsid` | `CSKF_IMPL_CLSID` | `CSKF_IMPL_CLSID_DEFAULT` | `--impl-clsid` | 实现类 CLSID；`TreatAs` 指向它，并在其 `InprocServer32` 写入 `<SELF_DLL>` |
| `<SELF_DLL>`（本卡新增） | path，默认 `./TreatAsImpl.dll`；长度不超过 260 字符，不含 `..`、双引号、通配符、尖括号、竖线与控制字符，扩展名 `.dll`；写注册表前解析为绝对路径 | `self_dll` | `CSKF_SELF_DLL` | `CSKF_SELF_DLL_DEFAULT` | `--self-dll` | 本卡自备实现 DLL；`--selftest`/`--apply` 只读校验文件存在、x64 PE 与导出表 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；不超过 1 MiB，UTF-8 无 BOM，严格顶层对象，拒绝重复键与尾随内容 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

动作参数（命令行专有）：`--selftest`（默认，只读校验）、`--apply`（完整备份、写入、查询、激活、恢复）、`--query`（`CoGetTreatAsClass` 查询生效映射并探测 HKLM）、`--activate`（只触发激活并核对标记）、`--cleanup`（按配置足迹清理）、`--help`。同时给出多个动作按参数错误（退出 1，`E_ARG`）处理。四层合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏；显式 `--config` 或 `CSKF_CONFIG` 不存在退出 1（`E_ARG`），读取被拒退出 4（`E_PERM`）；JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB 或尾随内容退出 3（`E_JSON`）；已知字段为非字符串退出 3（`E_VERIFY`）；CLSID 或路径格式不符、`log_level` 非枚举、参数缺值或未知参数退出 1（`E_ARG`）；需要检查文件时 `<SELF_DLL>` 不存在退出 1（`E_NOT_FOUND`），存在但 PE、导出或位数不符退出 3（`E_VERIFY`）。

隔离靶场 `cskf.json` 示例（合法 JSON，字段只含本卡使用项，不含真实令牌、凭据与主机信息；可复制后用 `jq -e . cskf.json >/dev/null` 校验，测试后删除不提交入库）：

```json
{
  "target_clsid": "{7A5C0001-0000-4000-8000-000000000001}",
  "impl_clsid": "{7A5C0002-0000-4000-8000-000000000002}",
  "self_dll": "./TreatAsImpl.dll",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用；示例 CLSID 为自建测试标识，`./TreatAsImpl.dll` 指向同目录构建产物，换路径时须同步 `--self-dll` 或 JSON 字段；默认配置缺失时跳过 JSON 层并记 WARN；显式指定路径不存在按 `E_ARG` 拒绝。  
检测/噪声：读取配置只产生本程序自产 `config.loaded` 日志与可能的 `config.unknown_field`/`config.default_missing` WARN（未知字段只记字段名，不打印值）；纯本地文件读取，不写注册表、不加载 DLL、不发起网络连接。

`stderr` 按 D02 第 4 节输出 JSON Lines，不新增固定字段，扩展字段为 `target_clsid`、`impl_clsid`、`dll_path`、`reg_path`、`hresult`（均为占位符取值、自建路径或 HRESULT 十六进制文本，不含真实主机、用户名、凭据与密钥；日志不提交入库）。固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `com_treatas`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行不超过 256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.loaded`、`config.unknown_field`、`config.default_missing`、`fatal`、`selftest.begin`、`selftest.config`、`selftest.dll`、`selftest.ok`、`reg.backup`、`reg.write`、`reg.restore`、`reg.restore.verify`、`com.query`、`com.activate`、`machine.probe`、`context.elevated`、`cleanup.done`、`run.done`。

虚构的成功 `--apply` 流程日志示例（时间戳、路径与字节数为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"com_treatas","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: target={7A5C0001-0000-4000-8000-000000000001} impl={7A5C0002-0000-4000-8000-000000000002} dll=./TreatAsImpl.dll log_level=INFO","target_clsid":"{7A5C0001-0000-4000-8000-000000000001}","impl_clsid":"{7A5C0002-0000-4000-8000-000000000002}","dll_path":"./TreatAsImpl.dll"}
{"ts":"2026-12-23T08:00:00.110Z","level":"INFO","component":"com_treatas","event":"reg.backup","session_id":"","task_id":"","rc":0,"msg":"HKCU target/impl CLSID state captured; TreatAs subkey existed=0 impl InprocServer32 existed=0","target_clsid":"{7A5C0001-0000-4000-8000-000000000001}","impl_clsid":"{7A5C0002-0000-4000-8000-000000000002}","reg_path":"HKCU\\Software\\Classes\\CLSID\\{7A5C0002-0000-4000-8000-000000000002}\\InprocServer32"}
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"com_treatas","event":"reg.write","session_id":"","task_id":"","rc":0,"msg":"HKCU TreatAs subkey default value and REG_SZ value written","target_clsid":"{7A5C0001-0000-4000-8000-000000000001}","impl_clsid":"{7A5C0002-0000-4000-8000-000000000002}","reg_path":"HKCU\\Software\\Classes\\CLSID\\{7A5C0001-0000-4000-8000-000000000001}\\TreatAs","bytes":114}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"com_treatas","event":"reg.write","session_id":"","task_id":"","rc":0,"msg":"HKCU impl InprocServer32 default value and ThreadingModel=Apartment written","target_clsid":"{7A5C0001-0000-4000-8000-000000000001}","impl_clsid":"{7A5C0002-0000-4000-8000-000000000002}","dll_path":"C:\\lab\\TreatAs\\TreatAsImpl.dll","reg_path":"HKCU\\Software\\Classes\\CLSID\\{7A5C0002-0000-4000-8000-000000000002}\\InprocServer32","bytes":92}
{"ts":"2026-12-23T08:00:00.150Z","level":"INFO","component":"com_treatas","event":"com.query","session_id":"","task_id":"","rc":0,"msg":"CoGetTreatAsClass effective={7A5C0002-0000-4000-8000-000000000002} mapped_to_impl=1 elevated=0","target_clsid":"{7A5C0001-0000-4000-8000-000000000001}","impl_clsid":"{7A5C0002-0000-4000-8000-000000000002}","hresult":"0x00000000"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"com_treatas","event":"com.activate","session_id":"","task_id":"","rc":0,"msg":"CoCreateInstance succeeded; marker=CSKF_LAB_TREATAS_IMPL","target_clsid":"{7A5C0001-0000-4000-8000-000000000001}","impl_clsid":"{7A5C0002-0000-4000-8000-000000000002}","hresult":"0x00000000","duration_ms":12}
{"ts":"2026-12-23T08:00:00.200Z","level":"INFO","component":"com_treatas","event":"run.done","session_id":"","task_id":"","rc":0,"msg":"apply completed: TreatAs mapping verified, DLL marker verified, registry restored"}
```

条件：仅在已授权隔离靶场运行并查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；示例中的时间戳、路径、字节数与耗时不是实测数据。  
检测/噪声：日志为本程序自产记录，不是系统遥测；`msg` 与扩展字段不含配置原文、DLL 内容与凭据；`reg.write`/`com.activate` 等业务事件会对应主机侧 Sysmon/COM 遥测，日志本身不是检测证据来源。

| 退出码 | 短码 | 触发场景（本卡程序实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部只读校验通过；`--query` 查询成功（含 `S_FALSE` 无映射）；`--activate` 激活并取得测试标记；`--apply` 映射、激活标记与回滚复验均成功；`--cleanup` 已完成或本就无匹配足迹 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值或空值；多动作冲突；`log_level` 非枚举；CLSID 格式非法或目标与实现相同；`<SELF_DLL>` 语法、扩展名或解析后超长；显式 `--config`/`CSKF_CONFIG` 路径不存在或指向目录；需要检查文件时 DLL 文件不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 配置文件非常见 I/O 失败；注册表写入或删除返回非权限错误；`main` 兜底未预期异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB、尾随内容（`E_JSON`）；已知字段非字符串；DLL 非 x64、无 `DllGetClassObject` 或无 `DllCanUnloadNow`；`CoInitializeEx` 失败；`CoGetTreatAsClass` 失败或未映射到 `<IMPL_CLSID>`；`CoCreateInstance` 失败（含 `0x80040154`、`0x80040111`、`0x800700C1`）；既有注册表值非字符串类型拒绝覆盖；`--cleanup` 遇到不匹配值保留；恢复后复验不一致 |
| 4 | `E_PERM` | 配置文件读取被拒；`RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteTreeW`/`RegDeleteKeyW` 返回 `ERROR_ACCESS_DENIED`(5) 或 `ERROR_PRIVILEGE_NOT_HELD`(1314)；DLL 文件读取被拒；COM 激活返回访问拒绝类 HRESULT |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 TreatAsCom.cpp /Fe:TreatAsClient.exe /link ole32.lib advapi32.lib uuid.lib`（客户端 EXE）；`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /O2 /DCSKF_BUILD_IMPL_DLL /LD TreatAsCom.cpp /Fe:TreatAsImpl.dll /link ole32.lib advapi32.lib uuid.lib`（自备实现 DLL；MSVC 19.3x、Windows SDK 10.0.22621；编译产物与 `.obj` 不提交，可用 `dumpbin /exports TreatAsImpl.dll` 核对两个导出）。

校验：`TreatAsClient.exe --selftest`（只读，期望 `stdout` 末行为 `selftest ok:` 摘要且退出码 0；`stderr` 为 D02 JSON Lines，可用 `2>selftest.jsonl` 后 `jq -c . selftest.jsonl`；随后在隔离机以 `--apply` 跑完整链，以 `--query`/`--activate` 验证回滚后或跨用户失败分支；本卡未在实机运行）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// TreatAsCom.cpp 第 n/14 段` 注释）即得单源文件 `TreatAsCom.cpp`。第 1 段为双构建共享声明，第 2–13 段为客户端默认分支（日志、配置、校验、注册表事务、COM 激活与动作入口），第 14 段为 `/DCSKF_BUILD_IMPL_DLL` 分支下的自备实现 DLL。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节编写，每个函数上方写明用途、输入输出与失败分支，函数体内每 2–4 条语句有中文注释。

### 1. 文件头、编译模式开关与共享 COM 测试接口

本段定义 `TreatAsCom.cpp` 的编译前提、头文件与链接库、五个编译期默认宏、自建测试接口 `ICskfLabMarker` 及 IID、全局上限、`CardError` 与扩展日志字段 `LogCtx`。这些声明在客户端与 DLL 两种构建间共享；段尾的 `#ifndef CSKF_BUILD_IMPL_DLL` 决定后续编译客户端分支还是末尾 DLL 分支。

```cpp
// TreatAsCom.cpp 第 1/14 段：文件头、编译模式开关与共享 COM 测试接口
// 用途：在已授权隔离靶场演示 HKCU CLSID TreatAs 重定向与实现类 InprocServer32 加载。
// 构建：默认生成客户端 EXE；定义 CSKF_BUILD_IMPL_DLL 时同一文件生成自备实现 DLL。
// 输入：--config/CSKF_CONFIG 四层配置、--target-clsid、--impl-clsid、--self-dll、--log-level；
//       动作 --selftest（默认）|--apply|--query|--activate|--cleanup。
// 输出：stderr 上 JSON Lines（D02 4.1 固定字段 + 本卡 5 个扩展字段），stdout 仅 --help/--selftest 摘要；
//       退出码 0-4 按 D02 5.1。依赖 Windows SDK 10.0.22621、ole32.lib、advapi32.lib、MSVC 19.3x x64。
// 边界：只写 HKCU 下由两个自建 CLSID 派生的键，不写 HKLM；不提交编译产物、日志与真实凭据。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <objbase.h>
#include <algorithm>
#include <cctype>
#include <cwctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <exception>
#include <map>
#include <new>
#include <string>
#include <vector>
#pragma comment(lib, "ole32.lib")
#pragma comment(lib, "advapi32.lib")
#pragma comment(lib, "uuid.lib")
// 编译期默认宏（D02 第 2.1、6.1 节最低优先级）；CLSID 为自建测试标识，不对应任何真实组件。
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_TARGET_CLSID_DEFAULT
#define CSKF_TARGET_CLSID_DEFAULT "{7A5C0001-0000-4000-8000-000000000001}"
#endif
#ifndef CSKF_IMPL_CLSID_DEFAULT
#define CSKF_IMPL_CLSID_DEFAULT "{7A5C0002-0000-4000-8000-000000000002}"
#endif
#ifndef CSKF_SELF_DLL_DEFAULT
#define CSKF_SELF_DLL_DEFAULT "./TreatAsImpl.dll"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
namespace {
// 自建测试接口 IID，对应 {7A5C0003-0000-4000-8000-000000000003}，仅本卡客户端与 DLL 使用。
static const IID IID_ICskfLabMarker = {
    0x7a5c0003, 0x0000, 0x4000,
    {0x80, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x03}};
// ICskfLabMarker：激活成功后取回 DLL 内固定测试标记，证明加载的是自备实现 DLL。
struct ICskfLabMarker : public IUnknown {
    virtual HRESULT STDMETHODCALLTYPE GetMarker(wchar_t* buffer, DWORD cch) = 0;
};
// 全局上限与测试标记：1 MiB 配置上限、64 MiB DLL 读取上限、260 字符路径上限。
constexpr DWORD kMaxCfgBytes = 1048576;
constexpr DWORD kMaxDllBytes = 64u * 1024u * 1024u;
constexpr DWORD kMaxPathChars = 260;
const wchar_t kMarkerText[] = L"CSKF_LAB_TREATAS_IMPL";
// CardError：受控异常，code 取 D02 5.1 退出码 0-4，shortCode 取 5.2 短码，detail 写入 fatal 日志。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
// LogCtx：本卡声明的 5 个扩展日志字段，均为占位符取值或自建路径，不含凭据与真实主机信息。
struct LogCtx {
    std::string target_clsid, impl_clsid, dll_path, reg_path, hresult;
};
int g_logLevel = 1;  // 0=DEBUG, 1=INFO, 2=WARN, 3=ERROR
#ifndef CSKF_BUILD_IMPL_DLL
```
条件：见卡头前提；本段仅编译期声明，需在包含 Windows 头文件前定义 `WIN32_LEAN_AND_MEAN`、`NOMINMAX` 与 `_WIN32_WINNT`；默认 CLSID、IID 与路径均为隔离靶场自建值。  
检测/噪声：无独立行为，随主流程（配置合并、注册表事务与 COM 激活）触发；只有静态存储与类型声明，不产生注册表、文件、进程或镜像加载事件。

### 2. 日志级别、JSON Lines 输出与 UTF-8/Win32 辅助

本段实现 `stderr` 的 D02 JSON Lines 输出与文本辅助：`levelOf` 映射级别阈值，`jsonEscape` 转义字段，`utcNow` 生成带 `Z` 的 UTC 毫秒时间戳，`emitLog` 按阈值写出固定字段与可选扩展字段，`utf8ToWide`/`wideToUtf8` 服务 Win32 与 UTF-8 互转，`winErr` 格式化错误码。空消息或写失败不影响退出码，日志不含密钥与 DLL 内容。

```cpp
// TreatAsCom.cpp 第 2/14 段：日志级别、JSON Lines 输出与 UTF-8/Win32 辅助
// levelOf：把日志级别名映射为 0..3 阈值；输入配置值或常量字符串，未知值返回 -1 由调用方按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义引号、反斜杠与 C0 控制字符，不输出外层引号；UTF-8 多字节原样保留。
std::string jsonEscape(const std::string& s) {
    std::string out;
    // 逐字节处理，避免高位字节按负 char 解释
    for (unsigned char c : s) {
        // 引号与反斜杠前补反斜杠
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        // 可打印 ASCII 与 UTF-8 多字节原样追加
        else if (c >= 0x20) out += static_cast<char>(c);
        // 其他控制字符转为 \u00XX 形式
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// utcNow：生成 RFC 3339 UTC 毫秒时间戳并固定带 Z；输入系统时钟，返回字符串，gmtime_s 失败概率极低不设回退。
// 旧 utcNow 草稿行已合并到下方，以下两行保留为注释：
// 取系统时钟毫秒数，再拆成秒与毫秒两部分
//<|place_holder_mm_span_0442|>(roundtrip + проверка低空_ZUGRIX 偶opt 失败不重复转换。
std::string utcNow() {
    // 取系统时钟毫秒数，再拆成秒与毫秒两部分
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{};
    gmtime_s(&utc, &sec);
    // 按固定宽度格式化，毫秒不足三位时补零
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday,
                  utc.tm_hour, utc.tm_min, utc.tm_sec, static_cast<long long>(ms % 1000));
    return b;
}
// emitLog：向 stderr 写单行 JSON Lines；lvl 数值与 levelName 对应 D02 4.1，rc 为 0-4 分类值。
// msg/err 截断到 256 字节，写失败不影响调用方流程；ctx 非空时追加本卡 5 个扩展字段，不写空字段。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1,
             const LogCtx* ctx = nullptr, long long duration_ms = -1) {
    // 低于当前日志阈值时直接丢弃，避免 DEBUG 细节淹没关键失败
    if (lvl < g_logLevel) return;
    // 按固定顺序拼出前部固定字段，ts 使用 UTC 毫秒时间戳
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + levelName +
        "\",\"component\":\"com_treatas\",\"event\":\"" + jsonEscape(event) +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选 err 仅在非空时出现，同样转义并限长
    if (err && *err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    // 可选 bytes 仅在非负时出现，记录写入注册表的字节数或 DLL 字节数
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    // 可选 duration_ms 仅在非负时出现，用于激活耗时观测
    if (duration_ms >= 0) line += ",\"duration_ms\":" + std::to_string(duration_ms);
    // 扩展字段按 LogCtx 中非空项追加，避免输出 null 占位
    if (ctx) {
        if (!ctx->target_clsid.empty()) line += ",\"target_clsid\":\"" + jsonEscape(ctx->target_clsid) + "\"";
        if (!ctx->impl_clsid.empty()) line += ",\"impl_clsid\":\"" + jsonEscape(ctx->impl_clsid) + "\"";
        if (!ctx->dll_path.empty()) line += ",\"dll_path\":\"" + jsonEscape(ctx->dll_path) + "\"";
        if (!ctx->reg_path.empty()) line += ",\"reg_path\":\"" + jsonEscape(ctx->reg_path) + "\"";
        if (!ctx->hresult.empty()) line += ",\"hresult\":\"" + jsonEscape(ctx->hresult) + "\"";
    }
    // 写 stderr 并立即刷新，保证重定向日志时顺序可见；写失败不改退出码
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}
// utf8ToWide：按 CP_UTF8 把配置与命令行文本转为 UTF-16，供 W 版 Win32 API 使用；空串或非法序列返回空 wstring。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    // 先查询所需 wchar_t 数量（含结尾 NUL），失败说明编码非法
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                                static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    // 分配后正式转换并返回，保留结尾 NUL 作为 Win32 字符串终止符
    std::wstring w(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.data(),
                        static_cast<int>(s.size()), &w[0], n);
    w.resize(static_cast<size_t>(n - 1));
    return w;
}
// wideToUtf8：把 Win32 API 返回的 UTF-16 文本转为 UTF-8 供 JSON 日志；空串或转换失败返回空串。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    // 查询目标缓冲字节数，无法转换时返回空串
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                                nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    // 正式转换并保留实际字节数
    std::string s(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                        &s[0], n, nullptr, nullptr);
    return s;
}
// winErr：把 Win32 错误码格式化为简短十进制文本，不调用 FormatMessage 以避免本地化差异与额外依赖。
std::string winErr(DWORD e) {
    char b[64];
    std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e));
    return b;
}
```
条件：见卡头前提；本段另需可写 `stderr`（写失败被忽略）与 MSVC 19.3x x64、Windows SDK 10.0.22621；日志消息与扩展字段只取配置、占位符与自建路径。  
检测/噪声：本段仅输出程序自产 JSON Lines 日志（`component=com_treatas`），不调用注册表、文件或 COM API；日志不是系统遥测，不含凭据与 DLL 内容。

### 3. UTF-8 合法性校验

本段提供 `validUtf8`：在 JSON 解析前按 RFC 3629 逐码点校验配置文本，拒绝截断序列、非法续字节、过长编码、超过 U+10FFFF 与 UTF-16 代理区码点。输入为完整配置文本，返回布尔值；失败由配置加载归为 `E_JSON`（退出 3）。

```cpp
// TreatAsCom.cpp 第 3/14 段：UTF-8 合法性校验
// validUtf8：按 RFC 3629 校验输入字节串是否为合法 UTF-8；输入 s，返回 true 表示全部码点合法。
// 失败分支：截断序列、非法续字节、过长编码、码点越界或代理项均返回 false，由调用方归 E_JSON。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    // 逐码点扫描，i 始终指向当前码点的起始字节
    while (i < s.size()) {
        // 以无符号字节读取，避免高位字节被当作负 char
        unsigned char c = static_cast<unsigned char>(s[i]);
        // ASCII 单字节直接跳过
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位确定 2/3/4 字节序列长度，其余首字节模式非法
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 :
                   (c & 0xF8) == 0xF0 ? 4 : 0;
        // 剩余字节不足或长度前缀为 0 时立即拒绝
        if (!n || i + n > s.size()) return false;
        // 取首字节低位有效位作为码点初值
        unsigned int cp = c & (0x7F >> n);
        // 逐个校验续字节并拼出码点
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            // 续字节必须形如 10xxxxxx
            if ((d & 0xC0) != 0x80) return false;
            // 把续字节低 6 位拼入码点
            cp = (cp << 6) | (d & 0x3F);
        }
        // 拒绝过长编码、大于 U+10FFFF 以及 D800..DFFF 代理区码点
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) ||
            (n == 4 && cp < 0x10000) || cp > 0x10FFFF ||
            (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        // 前移一个码点的字节数，继续扫描
        i += n;
    }
    // 全部字节合法后返回 true
    return true;
}
```
条件：见卡头前提；本段为纯内存字节校验，输入已由配置加载限制在 1 MiB 内并在调用前排除 UTF-8 BOM。  
检测/噪声：无独立行为，随主流程（配置加载）触发；纯内存计算，不产生注册表、文件、进程或 COM 事件。

### 4. 最小严格 JSON 对象解析器

本段以 `MiniJson` 实现 RFC 8259 子集的单遍递归下降解析，顶层必须是对象；只提取顶层字符串值，其余字段仅做语法校验并记录非字符串键名。解析器拒绝重复键、尾随内容、深度超过 64 的嵌套与非法数值写法；语法错误由配置加载归 `E_JSON`（退出 3），已知字段非字符串归 `E_VERIFY`。

```cpp
// TreatAsCom.cpp 第 4/14 段：最小严格 JSON 对象解析器
// JsonObject：顶层对象解析结果；strings 存字符串字段，keys 列全部顶层键，non_string_keys 记录非字符串值键名。
struct JsonObject {
    std::map<std::string, std::string> strings;
    std::vector<std::string> keys;
    std::vector<std::string> non_string_keys;
};
// MiniJson：持有配置文本引用，parse() 返回 true 时 out 可用；构造不复制文本，调用期间文本必须有效。
class MiniJson {
public:
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    JsonObject out;
    explicit MiniJson(const std::string& text) : s(text) {}
    // ws：跳过 JSON 允许的空格、制表、回车与换行，不移动其他字符。
    void ws() { while (p < s.size() && std::isspace(static_cast<unsigned char>(s[p]))) ++p; }
    // lit：在游标处匹配 true/false/null 字面量；成功前移对应长度并返回 true，失败不移动游标。
    bool lit(const char* v) {
        size_t n = std::strlen(v);
        if (s.compare(p, n, v)) return false;
        p += n;
        return true;
    }
    // hex4：读取 4 位十六进制码元写入 out；剩余不足或遇非十六进制字符返回 false。
    bool hex4(unsigned int& outv) {
        // 先确认剩余字符足够 4 位
        if (p + 4 > s.size()) return false;
        outv = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++];
            // 兼容大小写十六进制，非法字符记 d=-1
            int d = std::isdigit(static_cast<unsigned char>(c)) ? c - '0' :
                (c >= 'a' && c <= 'f') ? c - 'a' + 10 :
                (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            outv = (outv << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把已排除代理项的码点编码为 1-4 字节 UTF-8 追加到 out。
    static void appendUtf8(std::string& o, unsigned int cp) {
        unsigned int n = cp <= 0x7F ? 1 : cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        // 续字节依次写入，低位在前
        for (unsigned int k = 1; k < n; ++k)
            o += static_cast<char>(0x80 | ((cp >> (6 * (n - 1 - k))) & 0x3F));
        o += static_cast<char>((n == 1 ? 0 : (0xFF << (8 - n)) & 0xFF) | (cp >> (6 * (n - 1))));
    }
    // parseString：解析双引号起始的 JSON 字符串并解码转义；未闭合、控制字符、非法转义或孤立代理项返回 false。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            // 闭合引号结束字符串；原始控制字符非法
            if (c == '"') return true;
            if (c < 0x20) return false;
            // 普通字节（含 UTF-8 多字节序列）原样追加
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            // 处理单字符转义
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break;
                case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break;
                case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    // 高代理必须紧跟低代理，合并为补充平面码点
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2;
                        unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    // 孤立低代理直接非法
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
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
    // parseNumber：按 RFC 8259 校验可选负号、整数、小数与指数部分；禁止前导零，不转数值。
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p;
        else if (!digits()) return false;
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) {
            ++p;
            if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p;
            if (!digits()) return false;
        }
        return true;
    }
    // parseAny：解析任意 JSON 值（供非字符串字段与非顶层值语法校验）；depth 超过 64 或语法错误返回 false。
    bool parseAny() {
        if (++depth > 64) return false;
        ws();
        bool ok = false;
        if (p < s.size()) {
            char c = s[p];
            std::string tmp;
            if (c == '{') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == '}') ++p;
                else for (;;) {
                    ws();
                    if (!parseString(tmp)) { ok = false; break; }
                    ws();
                    if (p >= s.size() || s[p++] != ':') { ok = false; break; }
                    ws();
                    if (!parseAny()) { ok = false; break; }
                    ws();
                    if (p >= s.size()) { ok = false; break; }
                    if (s[p] == ',') { ++p; continue; }
                    if (s[p] == '}') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == '[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) {
                    if (!parseAny()) { ok = false; break; }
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
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    // parseObjectTop：只接受顶层对象并拒绝重复键；字符串值存入 strings，非字符串值记录键名并只做语法校验。
    bool parseObjectTop() {
        ws();
        if (p >= s.size() || s[p] != '{') return false;
        ++p; ws();
        std::map<std::string, bool> seen;
        if (p < s.size() && s[p] == '}') { ++p; return true; }
        for (;;) {
            ws();
            std::string key;
            if (!parseString(key)) return false;
            // 顶层重复键按 E_JSON 拒绝
            if (seen.count(key)) return false;
            seen[key] = true;
            ws();
            if (p >= s.size() || s[p++] != ':') return false;
            ws();
            if (p < s.size() && s[p] == '"') {
                std::string val;
                if (!parseString(val)) return false;
                out.strings[key] = val;
            } else {
                if (!parseAny()) return false;
                out.non_string_keys.push_back(key);
            }
            out.keys.push_back(key);
            ws();
            if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; break; }
            return false;
        }
        return true;
    }
    // parse：配置解析入口；顶层必须为对象且解析结束后游标位于文本末尾，拒绝尾随内容。
    bool parse() {
        ws();
        if (!parseObjectTop()) return false;
        ws();
        return p == s.size();
    }
};
```
条件：见卡头前提；本段另需输入文本已通过 BOM 与 UTF-8 校验且不超过 1 MiB；`MiniJson` 持有文本引用，调用期间源字符串必须保持有效。  
检测/噪声：无独立行为，随主流程（配置加载）触发；纯内存解析，不产生注册表、文件、进程或 COM 事件。

### 5. 命令行选项、动作枚举与用法文本

本段定义五种动作枚举、`Options` 结构（记录配置路径、是否显式指定、动作与命令行覆盖字段）以及 `parseArgs`：逐项识别 `--help`、`--selftest`、`--apply`、`--query`、`--activate`、`--cleanup`、`--config`、`--log-level` 与三个占位符覆盖选项。未知参数、缺值、空值或重复动作抛 `CardError(1,"E_ARG")`；`--help` 立即返回不读配置。

```cpp
// TreatAsCom.cpp 第 5/14 段：命令行选项、动作枚举与用法文本
// Action：本卡五种动作；默认 Selftest 为只读校验，Apply 是唯一写注册表的动作。
enum class Action { Selftest, Apply, Query, Activate, Cleanup };
// Options：命令行解析结果；cli 的键与 JSON 字段名一致，供四层合并使用。
struct Options {
    std::string config_path;
    bool explicit_config = false, help = false;
    Action action = Action::Selftest;
    bool action_set = false;
    std::map<std::string, std::string> cli;
};
// actionName：返回动作的稳定英文名，供日志与 --help 使用；不抛异常。
const char* actionName(Action a) {
    switch (a) {
        case Action::Apply: return "apply";
        case Action::Query: return "query";
        case Action::Activate: return "activate";
        case Action::Cleanup: return "cleanup";
        default: return "selftest";
    }
}
// usage：向 stdout 打印本卡用途、选项与配置优先级；不读配置、不写注册表，无返回值。
void usage() {
    std::printf("TreatAsCom (R-C2X-230) - HKCU CLSID TreatAs redirect lab\n"
                "usage: TreatAsClient.exe [--selftest|--apply|--query|--activate|--cleanup]\n"
                "  --config <CONFIG_FILE>       JSON config (CLI > CSKF_* > JSON > macro)\n"
                "  --target-clsid <CLSID>       target CLSID to redirect (default lab GUID)\n"
                "  --impl-clsid <CLSID>         implementation CLSID (default lab GUID)\n"
                "  --self-dll <SELF_DLL>        own x64 implementation DLL (default ./TreatAsImpl.dll)\n"
                "  --log-level <L>              DEBUG|INFO|WARN|ERROR (default INFO)\n"
                "  --apply                      backup, write HKCU TreatAs/InprocServer32, activate, restore\n"
                "  --query                      query CoGetTreatAsClass and probe HKLM only\n"
                "  --activate                   activate configured target and verify DLL marker\n"
                "  --cleanup                    remove matching HKCU lab footprint only\n"
                "  --help                       print this help and exit 0\n");
}
// parseArgs：顺序扫描 argv；未知参数、缺值、空值或重复动作抛 CardError(1,"E_ARG")；--help 提前返回。
Options parseArgs(int argc, char** argv) {
    Options o;
    // 取值辅助：缺下一个参数或值为空时按参数错误抛出
    auto needValue = [&](int& i, const char* name) -> std::string {
        if (i + 1 >= argc || !argv[i + 1][0])
            throw CardError(1, "E_ARG", std::string(name) + " requires a non-empty value");
        return std::string(argv[++i]);
    };
    // 动作设置辅助：同一命令行只允许一个动作，避免写与读动作混用
    auto setAction = [&](Action a) {
        if (o.action_set)
            throw CardError(1, "E_ARG", "multiple actions specified");
        o.action = a;
        o.action_set = true;
    };
    for (int i = 1; i < argc; ++i) {
        std::string a(argv[i]);
        if (a == "--help" || a == "-h") { o.help = true; return o; }
        else if (a == "--selftest") setAction(Action::Selftest);
        else if (a == "--apply") setAction(Action::Apply);
        else if (a == "--query") setAction(Action::Query);
        else if (a == "--activate") setAction(Action::Activate);
        else if (a == "--cleanup") setAction(Action::Cleanup);
        else if (a == "--config") {
            o.config_path = needValue(i, "--config");
            o.explicit_config = true;
        } else if (a == "--target-clsid") o.cli["target_clsid"] = needValue(i, "--target-clsid");
        else if (a == "--impl-clsid") o.cli["impl_clsid"] = needValue(i, "--impl-clsid");
        else if (a == "--self-dll") o.cli["self_dll"] = needValue(i, "--self-dll");
        else if (a == "--log-level") o.cli["log_level"] = needValue(i, "--log-level");
        else throw CardError(1, "E_ARG", "unknown argument: " + a);
    }
    return o;
}
```
条件：见卡头前提；`--target-clsid`、`--impl-clsid`、`--self-dll`、`--log-level` 只接受非空值并覆盖下层配置；动作参数互斥，不写注册表的选择在任何动作参数解析失败时直接退出 1。  
检测/噪声：参数解析阶段只读 `argv`，不访问注册表、文件、DLL 或 COM；`--help` 仅写 `stdout` 后退出 0，不产生系统遥测。

### 6. CLSID 格式、CLSID 文本与 DLL 路径校验

本段实现 `parseClsidText`（严格 `{8-4-4-4-12}` 格式并调用 `CLSIDFromString` 生成 GUID）、`clsidToUtf8`（把 GUID 格式化回带花括号文本用于日志）、`validPathSyntax`（限制长度、非法字符、`..` 与 `.dll` 扩展名）与 `resolveAbsolute`（`GetFullPathNameW` 解析绝对路径并再次限制长度）。失败返回 false，由配置加载与动作按 `E_ARG` 拒绝。

```cpp
// TreatAsCom.cpp 第 6/14 段：CLSID 格式、CLSID 文本与 DLL 路径校验
// isHexChar：判断单字符是否为 ASCII 十六进制数字。
bool isHexChar(char c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
}
// parseClsidText：严格校验带花括号 8-4-4-4-12 CLSID 文本并解析为 GUID；非法格式或 CLSIDFromString 失败返回 false。
bool parseClsidText(const std::string& text, CLSID& out) {
    // 长度必须为 38，首尾必须是花括号
    if (text.size() != 38 || text[0] != '{' || text[37] != '}') return false;
    // 逐位检查连字符位置与十六进制字符
    for (size_t i = 1; i < 37; ++i) {
        if (i == 9 || i == 14 || i == 19 || i == 24) {
            if (text[i] != '-') return false;
            continue;
        }
        if (!isHexChar(text[i])) return false;
    }
    // 转为宽字符后交由 ole32 解析，保留其兼容性校验
    std::wstring w = utf8ToWide(text);
    if (w.empty()) return false;
    return SUCCEEDED(CLSIDFromString(w.c_str(), &out));
}
// clsidToUtf8：把 REFCLSID 格式化为带花括号文本；StringFromGUID2 失败时返回空串。
std::string clsidToUtf8(REFCLSID id) {
    wchar_t buf[64] = {};
    if (StringFromGUID2(id, buf, 64) <= 0) return {};
    return wideToUtf8(buf);
}
// validPathSyntax：校验 DLL 路径语法；输入宽字符路径，requireDll 为 true 时要求 .dll 扩展名，返回布尔值。
bool validPathSyntax(const std::wstring& path, bool requireDll) {
    // 路径非空、长度不超过 260 个字符且不含双点父目录
    if (path.empty() || path.size() > kMaxPathChars) return false;
    if (path.find(L"..") != std::wstring::npos) return false;
    // 拒绝双引号、通配符、尖括号、竖线和 ASCII 控制字符
    for (wchar_t c : path) {
        if (c < 0x20) return false;
        if (c == L'"' || c == L'*' || c == L'?' || c == L'<' || c == L'>' || c == L'|')
            return false;
    }
    // 需要检查扩展名时，要求路径以 .dll 结尾（大小写不敏感）
    if (requireDll) {
        if (path.size() < 4) return false;
        std::wstring tail = path.substr(path.size() - 4);
        std::transform(tail.begin(), tail.end(), tail.begin(),
                       [](wchar_t c) { return static_cast<wchar_t>(std::towlower(c)); });
        if (tail != L".dll") return false;
    }
    return true;
}
// resolveAbsolute：用 GetFullPathNameW 把路径解析为绝对路径并复核长度；失败返回 false。
bool resolveAbsolute(const std::wstring& in, std::wstring& out) {
    // 使用 1024 字符临时缓冲，返回值包含结尾 NUL
    std::vector<wchar_t> buf(1024, L'\0');
    DWORD n = GetFullPathNameW(in.c_str(), static_cast<DWORD>(buf.size()), buf.data(), nullptr);
    if (n == 0 || n >= buf.size()) return false;
    // 去掉结尾 NUL 后复核长度与语法，禁止解析后再出现超长或非法字符
    out.assign(buf.data(), n);
    if (out.size() > kMaxPathChars) return false;
    return validPathSyntax(out, false);
}
```
条件：见卡头前提；CLSID 文本只接受带花括号的规范格式且由 `CLSIDFromString` 复核；路径校验在转换为绝对路径前后各执行一次，目标与实现 CLSID 相同在配置加载中另行拒绝。  
检测/噪声：`CLSIDFromString` 与 `GetFullPathNameW` 仅做本地解析与字符串计算，不访问注册表写路径、不加载 DLL、不产生 COM 激活或文件读取事件。

### 7. 自备 DLL 的只读 PE 检查与导出核对

本段实现 `readFileLimited`（按 64 MiB 上限一次读入 DLL 字节）、`rvaToFileOffset`（按节表把 RVA 映射到文件偏移）、`inspectPeDll`（核对 MZ/PE 签名、x64 机器类型、PE32+ 魔数与导出目录中的 `DllGetClassObject`/`DllCanUnloadNow`）以及 `requireSelfDllOk`（把读取或校验失败映射为 D02 错误）。该流程只读文件内容，不调用 `LoadLibraryW`，避免 `--selftest` 产生镜像加载事件。

```cpp
// TreatAsCom.cpp 第 7/14 段：自备 DLL 的只读 PE 检查与导出核对
// PeCheck：只读 PE 核对结果；why 说明首个失败原因，便于写入 E_VERIFY 日志。
struct PeCheck {
    bool x64 = false, get_class = false, can_unload = false;
    std::string why;
};
// readFileLimited：读取整个文件到 data，文件不存在、空文件、超过 maxBytes 或读失败返回 false 并回传 Win32 码。
bool readFileLimited(const std::wstring& path, DWORD maxBytes, std::vector<BYTE>& data, DWORD& win32) {
    data.clear();
    win32 = 0;
    // 只读共享打开，不锁文件且不请求写权限
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) { win32 = GetLastError(); return false; }
    // 先取文件大小并拒绝空文件与超过上限的文件
    LARGE_INTEGER sz{};
    if (!GetFileSizeEx(h, &sz)) { win32 = GetLastError(); CloseHandle(h); return false; }
    if (sz.QuadPart <= 0 || static_cast<unsigned long long>(sz.QuadPart) > maxBytes) {
        win32 = ERROR_BAD_FORMAT;
        CloseHandle(h);
        return false;
    }
    data.resize(static_cast<size_t>(sz.QuadPart));
    size_t done = 0;
    // 循环读取直到填满缓冲；短读或读失败时清空并返回错误
    while (done < data.size()) {
        DWORD chunk = 0;
        DWORD want = static_cast<DWORD>(std::min<size_t>(data.size() - done, 1u << 20));
        if (!ReadFile(h, data.data() + done, want, &chunk, nullptr) || chunk == 0) {
            win32 = chunk == 0 ? ERROR_READ_FAULT : GetLastError();
            CloseHandle(h);
            data.clear();
            return false;
        }
        done += chunk;
    }
    CloseHandle(h);
    return true;
}
// rvaToFileOffset：按节表将 RVA 换算为文件偏移；RVA 不在任何节的有效范围内或偏移越界返回 false。
bool rvaToFileOffset(const std::vector<BYTE>& data, const std::vector<IMAGE_SECTION_HEADER>& sections,
                     DWORD rva, DWORD& offset) {
    // 逐个节比较 VirtualAddress 区间，优先使用 SizeOfRawData 校验可映射字节
    for (const auto& sec : sections) {
        DWORD va = sec.VirtualAddress;
        DWORD raw = sec.SizeOfRawData ? sec.SizeOfRawData : sec.Misc.VirtualSize;
        if (raw == 0 || rva < va) continue;
        unsigned long long delta = static_cast<unsigned long long>(rva) - va;
        if (delta >= raw) continue;
        unsigned long long off = static_cast<unsigned long long>(sec.PointerToRawData) + delta;
        if (off >= data.size() || delta >= sec.SizeOfRawData) return false;
        offset = static_cast<DWORD>(off);
        return true;
    }
    return false;
}
// inspectPeDll：只读解析 PE 头与导出名称表；校验 x64、PE32+ 与两个必导出函数，任意失败在 why 写原因。
PeCheck inspectPeDll(const std::vector<BYTE>& data) {
    PeCheck r;
    // 先核对 DOS 头、e_lfanew 偏移与 PE 签名
    if (data.size() < sizeof(IMAGE_DOS_HEADER)) { r.why = "file too small for DOS header"; return r; }
    IMAGE_DOS_HEADER dos{};
    std::memcpy(&dos, data.data(), sizeof(dos));
    if (dos.e_magic != IMAGE_DOS_SIGNATURE || dos.e_lfanew <= 0) {
        r.why = "bad DOS signature or e_lfanew";
        return r;
    }
    // 核算 NT 头起始偏移与最小长度，防止越界读取
    size_t nt_off = static_cast<size_t>(dos.e_lfanew);
    if (nt_off > data.size() || data.size() - nt_off < sizeof(DWORD) + sizeof(IMAGE_FILE_HEADER)) {
        r.why = "NT header out of range";
        return r;
    }
    DWORD sig = 0;
    std::memcpy(&sig, data.data() + nt_off, sizeof(sig));
    if (sig != IMAGE_NT_SIGNATURE) { r.why = "bad PE signature"; return r; }
    // 读取文件头并限制为 x64（AMD64）机器类型
    IMAGE_FILE_HEADER fh{};
    std::memcpy(&fh, data.data() + nt_off + sizeof(DWORD), sizeof(fh));
    if (fh.Machine != IMAGE_FILE_MACHINE_AMD64) {
        r.why = "DLL is not x64 (AMD64)";
        return r;
    }
    // 可选头必须为 PE32+ 且完整落在缓冲内
    size_t opt_off = nt_off + sizeof(DWORD) + sizeof(IMAGE_FILE_HEADER);
    if (fh.SizeOfOptionalHeader < sizeof(IMAGE_OPTIONAL_HEADER64) ||
        opt_off + fh.SizeOfOptionalHeader > data.size()) {
        r.why = "optional header out of range";
        return r;
    }
    IMAGE_OPTIONAL_HEADER64 opt{};
    std::memcpy(&opt, data.data() + opt_off, sizeof(opt));
    if (opt.Magic != IMAGE_NT_OPTIONAL_HDR64_MAGIC) {
        r.why = "optional header is not PE32+";
        return r;
    }
    r.x64 = true;
    // 读取节表并限制节数上限，避免畸形文件导致大分配
    size_t sec_off = opt_off + fh.SizeOfOptionalHeader;
    if (fh.NumberOfSections == 0 || fh.NumberOfSections > 96 ||
        sec_off + static_cast<size_t>(fh.NumberOfSections) * sizeof(IMAGE_SECTION_HEADER) > data.size()) {
        r.why = "section table invalid";
        return r;
    }
    std::vector<IMAGE_SECTION_HEADER> sections(fh.NumberOfSections);
    std::memcpy(sections.data(), data.data() + sec_off,
                sections.size() * sizeof(IMAGE_SECTION_HEADER));
    // 导出目录 RVA 与大小必须非零，再映射为文件偏移
    DWORD exp_rva = opt.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].VirtualAddress;
    DWORD exp_size = opt.DataDirectory[IMAGE_DIRECTORY_ENTRY_EXPORT].Size;
    if (exp_rva == 0 || exp_size == 0) { r.why = "no export directory"; return r; }
    DWORD exp_off = 0;
    if (!rvaToFileOffset(data, sections, exp_rva, exp_off) ||
        exp_off > data.size() || data.size() - exp_off < sizeof(IMAGE_EXPORT_DIRECTORY)) {
        r.why = "export directory out of range";
        return r;
    }
    // 读取导出目录并限制名称数量上限，防畸形表导致循环过长
    IMAGE_EXPORT_DIRECTORY exp{};
    std::memcpy(&exp, data.data() + exp_off, sizeof(exp));
    if (exp.NumberOfNames == 0 || exp.NumberOfNames > 4096) {
        r.why = "export name count invalid";
        return r;
    }
    DWORD names_off = 0;
    if (!rvaToFileOffset(data, sections, exp.AddressOfNames, names_off) ||
        names_off > data.size() ||
        data.size() - names_off < static_cast<size_t>(exp.NumberOfNames) * sizeof(DWORD)) {
        r.why = "export name array out of range";
        return r;
    }
    // 遍历导出名称表，逐个映射到文件偏移并做有界字符串比较
    for (DWORD i = 0; i < exp.NumberOfNames; ++i) {
        DWORD name_rva = 0;
        std::memcpy(&name_rva, data.data() + names_off + static_cast<size_t>(i) * sizeof(DWORD),
                    sizeof(name_rva));
        DWORD name_off = 0;
        if (!rvaToFileOffset(data, sections, name_rva, name_off) || name_off >= data.size())
            continue;
        // 只在剩余字节内寻找结尾 NUL，找不到则跳过该名称
        const char* name = reinterpret_cast<const char*>(data.data() + name_off);
        size_t remain = data.size() - name_off;
        if (!std::memchr(name, 0, remain)) continue;
        std::string n(name);
        if (n == "DllGetClassObject") r.get_class = true;
        else if (n == "DllCanUnloadNow") r.can_unload = true;
    }
    // 记录缺失导出以便调用方给出可迁移错误信息
    if (!r.get_class || !r.can_unload)
        r.why = std::string("missing required export: ") +
                (!r.get_class ? "DllGetClassObject " : "") +
                (!r.can_unload ? "DllCanUnloadNow" : "");
    return r;
}
// requireSelfDllOk：按路径读取并检查自备 DLL；不存在 E_NOT_FOUND(1)，读取被拒 E_PERM(4)，PE 或导出不符 E_VERIFY(3)。
void requireSelfDllOk(const std::wstring& abs_path) {
    std::vector<BYTE> data;
    DWORD e = 0;
    if (!readFileLimited(abs_path, kMaxDllBytes, data, e)) {
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND)
            throw CardError(1, "E_NOT_FOUND", "<SELF_DLL> file not found");
        if (e == ERROR_ACCESS_DENIED)
            throw CardError(4, "E_PERM", "<SELF_DLL> read denied");
        throw CardError(3, "E_VERIFY", "<SELF_DLL> read failed: " + winErr(e));
    }
    // 只读解析 PE 与导出表，不调用 LoadLibraryW，避免 selftest 触发镜像加载
    PeCheck pc = inspectPeDll(data);
    if (!pc.x64 || !pc.get_class || !pc.can_unload)
        throw CardError(3, "E_VERIFY", "DLL check failed: " + pc.why);
}
```
条件：见卡头前提；`--selftest` 与 `--apply` 在写注册表前调用 `requireSelfDllOk`；检查只读文件内容，DLL 须为 x64 PE32+ 且同时导出 `DllGetClassObject` 与 `DllCanUnloadNow`，文件读取被拒不调用加载器。  
检测/噪声：仅产生对 `<SELF_DLL>` 的只读文件访问（按主机审计可能记文件读取，不产生进程创建或 Sysmon 7 镜像加载）；不修改文件、不加载 DLL、不写注册表。

### 8. 四层配置合并、路径解析与运行配置

本段定义 `Config`（保存最终文本、解析后的 CLSID 与绝对 DLL 路径）与 `makeCtx`（构造扩展日志字段），并实现 `loadConfig`：按 `--config` > `CSKF_CONFIG` > 默认路径确定 JSON 文件，读取并做 1 MiB、BOM、UTF-8、严格对象校验；随后按命令行 > 环境变量 > JSON 字段 > 编译期默认宏合并四个字段，校验 `log_level` 枚举、CLSID 格式与互异、路径语法与绝对路径，最后记录未知字段与 `config.loaded` 摘要。

```cpp
// TreatAsCom.cpp 第 8/14 段：四层配置合并、路径解析与运行配置
// Config：校验后的运行配置；*_id 为解析后的 GUID，self_dll_abs_wide/self_dll_abs 为写注册表用的绝对路径。
struct Config {
    std::string target_clsid, impl_clsid, self_dll, self_dll_abs, log_level;
    CLSID target_id{}, impl_id{};
    std::wstring self_dll_wide, self_dll_abs_wide;
};
// makeCtx：构造日志扩展字段；reg_path 可空，dll_path 优先使用解析后的绝对路径，未解析时使用用户输入。
LogCtx makeCtx(const Config& cfg, const std::wstring& reg_path = L"") {
    LogCtx c;
    c.target_clsid = cfg.target_clsid;
    c.impl_clsid = cfg.impl_clsid;
    c.dll_path = cfg.self_dll_abs.empty() ? cfg.self_dll : cfg.self_dll_abs;
    c.reg_path = reg_path.empty() ? "" : wideToUtf8(reg_path);
    return c;
}
// loadJsonLayer：读取并校验可选 JSON 配置；显式路径缺失或目录按 E_ARG，读取被拒 E_PERM，JSON 问题 E_JSON。
// 返回值写入 json；loaded 表示是否实际加载了文件，默认路径缺失时置 false 跳过文件层。
void loadJsonLayer(const Options& o, JsonObject& json, bool& loaded) {
    json = JsonObject{};
    loaded = false;
    // 按命令行 > CSKF_CONFIG > 默认路径确定配置路径与是否显式指定
    std::string path = o.config_path;
    bool explicit_path = o.explicit_config;
    if (path.empty()) {
        const char* env = std::getenv("CSKF_CONFIG");
        if (env && *env) { path = env; explicit_path = true; }
        else path = CSKF_CONFIG_DEFAULT;
    }
    // 转为 UTF-16 供 CreateFileW 使用，转换失败按参数错误拒绝
    std::wstring wpath = utf8ToWide(path);
    if (wpath.empty()) throw CardError(1, "E_ARG", "config path is not valid UTF-8");
    // 只读共享打开配置；按错误码区分默认缺失跳过、显式缺失 E_ARG、拒绝访问 E_PERM、其他 E_INTERNAL
    HANDLE h = CreateFileW(wpath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicit_path) throw CardError(1, "E_ARG", "explicit config file not found");
            emitLog(2, "WARN", "config.default_missing", 0, "default config missing; skipped", winErr(e).c_str());
            return;
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    // 分块读取并累计字节数，超过 1 MiB 立即关闭句柄并按 E_JSON 拒绝
    std::string raw;
    char buf[4096];
    for (;;) {
        DWORD got = 0;
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) {
            DWORD e = GetLastError();
            CloseHandle(h);
            if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read denied");
            throw CardError(2, "E_INTERNAL", "config read failed: " + winErr(e));
        }
        if (got == 0) break;
        raw.append(buf, got);
        if (raw.size() > kMaxCfgBytes) {
            CloseHandle(h);
            throw CardError(3, "E_JSON", "config exceeds 1 MiB");
        }
    }
    CloseHandle(h);
    loaded = true;
    // 拒绝 UTF-8 BOM、空文件、非法 UTF-8，再交给 MiniJson 做严格对象解析
    if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
        static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config has UTF-8 BOM");
    if (!validUtf8(raw)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    bool all_space = true;
    for (unsigned char c : raw) if (!std::isspace(c)) { all_space = false; break; }
    if (all_space) throw CardError(3, "E_JSON", "config is empty");
    MiniJson parser(raw);
    if (!parser.parse()) throw CardError(3, "E_JSON", "config JSON invalid");
    json = std::move(parser.out);
}
// loadConfig：完成四层合并与字段校验；失败按 D02 退出码与短码抛出 CardError，成功返回最终配置并写 config.loaded。
Config loadConfig(const Options& o) {
    JsonObject json;
    bool json_loaded = false;
    loadJsonLayer(o, json, json_loaded);
    // 已知 JSON 字段若为非字符串，直接按校验失败拒绝，不因命令行覆盖而忽略
    static const char* kKnown[] = {"target_clsid", "impl_clsid", "self_dll", "log_level"};
    for (const auto& key : json.non_string_keys) {
        for (const char* known : kKnown) {
            if (key == known)
                throw CardError(3, "E_VERIFY", "config field must be a string: " + key);
        }
    }
    // 单字段合并函数：命令行 > 非空环境变量 > JSON 字符串 > 编译期默认宏
    auto pick = [&](const char* field, const char* env_name, const char* def) -> std::string {
        auto it = o.cli.find(field);
        if (it != o.cli.end()) return it->second;
        const char* ev = std::getenv(env_name);
        if (ev && *ev) return ev;
        auto jt = json.strings.find(field);
        if (jt != json.strings.end()) return jt->second;
        return def;
    };
    Config cfg;
    cfg.target_clsid = pick("target_clsid", "CSKF_TARGET_CLSID", CSKF_TARGET_CLSID_DEFAULT);
    cfg.impl_clsid = pick("impl_clsid", "CSKF_IMPL_CLSID", CSKF_IMPL_CLSID_DEFAULT);
    cfg.self_dll = pick("self_dll", "CSKF_SELF_DLL", CSKF_SELF_DLL_DEFAULT);
    cfg.log_level = pick("log_level", "CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT);
    // 日志级别决定后续 WARN/INFO 是否写出，非法枚举按 E_ARG 拒绝
    int lv = levelOf(cfg.log_level.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;
    // 未知 JSON 字段只记字段名，不打印值
    for (const auto& key : json.keys) {
        bool known = false;
        for (const char* k : kKnown) if (key == k) { known = true; break; }
        if (!known) emitLog(2, "WARN", "config.unknown_field", 0, "unknown config field ignored: " + key);
    }
    // 校验两个 CLSID 的格式与互异关系，失败统一按 E_ARG 退出
    if (!parseClsidText(cfg.target_clsid, cfg.target_id))
        throw CardError(1, "E_ARG", "target_clsid must be {8-4-4-4-12} hex");
    if (!parseClsidText(cfg.impl_clsid, cfg.impl_id))
        throw CardError(1, "E_ARG", "impl_clsid must be {8-4-4-4-12} hex");
    if (IsEqualCLSID(cfg.target_id, cfg.impl_id))
        throw CardError(1, "E_ARG", "target_clsid and impl_clsid must differ");
    // 路径先做原始语法校验，再解析为绝对路径并复核；失败按 E_ARG，不在此阶段要求文件存在
    cfg.self_dll_wide = utf8ToWide(cfg.self_dll);
    if (!validPathSyntax(cfg.self_dll_wide, true))
        throw CardError(1, "E_ARG", "self_dll path syntax invalid");
    if (!resolveAbsolute(cfg.self_dll_wide, cfg.self_dll_abs_wide))
        throw CardError(1, "E_ARG", "self_dll path cannot be resolved");
    cfg.self_dll_abs = wideToUtf8(cfg.self_dll_abs_wide);
    // 记录配置摘要与是否加载 JSON；不打印配置文件原文
    LogCtx ctx = makeCtx(cfg);
    emitLog(1, "INFO", "config.loaded", 0,
            "config loaded: target=" + cfg.target_clsid + " impl=" + cfg.impl_clsid +
            " dll=" + cfg.self_dll + " log_level=" + cfg.log_level +
            " json_loaded=" + (json_loaded ? "true" : "false"), nullptr, -1, &ctx);
    return cfg;
}
```
条件：见卡头前提；配置路径与 `<SELF_DLL>` 只使用隔离靶场临时目录或自建 DLL；`<SELF_DLL>` 仅在 `--selftest`/`--apply` 中额外要求文件存在并做 PE 校验，`--cleanup` 可在文件已删除后按路径文本比较；JSON 字段类型错误按 `E_VERIFY` 拒绝。  
检测/噪声：配置加载读取一个本地 JSON 文件（主机文件审计可见）并写 `stderr` 日志（`config.loaded`、未知字段 WARN），不写注册表、不加载 DLL、不发起网络连接。

### 9. 注册表错误映射、快照结构与只读查询

本段定义 `regExitClass`/`regShortCode`（把 Win32 注册表错误映射为 D02 分类）、`RegValueState` 与 `RegBackup`（记录目标键 `TreatAs` 值、`TreatAs` 子键默认值、实现键 `InprocServer32` 默认值与 `ThreadingModel` 的存在性、类型和字符串）、只读查询 `queryRegState` 与 `keyExists`。既有非字符串值按 `ERROR_INVALID_DATA` 拒绝，供上层归 `E_VERIFY`。

```cpp
// TreatAsCom.cpp 第 9/14 段：注册表错误映射、快照结构与只读查询
// regExitClass：注册表访问拒绝映射为 4（E_PERM），其他错误映射为 2（E_INTERNAL）。
int regExitClass(LONG lr) {
    return (lr == ERROR_ACCESS_DENIED || lr == ERROR_PRIVILEGE_NOT_HELD) ? 4 : 2;
}
// regShortCode：与 regExitClass 配套的短码文本。
const char* regShortCode(LONG lr) { return regExitClass(lr) == 4 ? "E_PERM" : "E_INTERNAL"; }
// RegValueState：一个注册表键或其值的只读快照；键存在性与值存在性分开记录。
struct RegValueState {
    bool key_existed = false;
    bool value_existed = false;
    DWORD type = 0;
    std::wstring value;
};
// RegBackup：一次 --apply 前的完整 HKCU 快照与路径；恢复与复验均依赖这些字段。
struct RegBackup {
    std::wstring target_clsid_path, target_treatas_path, impl_clsid_path, inproc_path;
    RegValueState target_value, target_sub_default, impl_inproc_default, impl_threading;
    bool target_key_existed = false, impl_key_existed = false;
};
// queryRegState：读取子键字符串值（valueName 为 nullptr 时读默认值）；键不存在返回 true 且 key_existed=false。
// 失败分支：打开或查询错误置 err 返回 false；值类型非 REG_SZ/REG_EXPAND_SZ 或超过 64 KiB 置 ERROR_INVALID_DATA。
bool queryRegState(HKEY root, const std::wstring& subkey, const wchar_t* valueName,
                   RegValueState& out, DWORD& err) {
    out = RegValueState{};
    err = 0;
    // 以只读权限打开键；路径不存在视为“键不存在”而非错误
    HKEY h = nullptr;
    LONG lr = RegOpenKeyExW(root, subkey.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (lr == ERROR_FILE_NOT_FOUND || lr == ERROR_PATH_NOT_FOUND) return true;
    if (lr != ERROR_SUCCESS) { err = static_cast<DWORD>(lr); return false; }
    out.key_existed = true;
    // 第一次查询取类型与所需字节数；值不存在视为正常分支
    DWORD type = 0, size = 0;
    lr = RegQueryValueExW(h, valueName, nullptr, &type, nullptr, &size);
    if (lr == ERROR_FILE_NOT_FOUND) { RegCloseKey(h); return true; }
    if (lr != ERROR_SUCCESS) { err = static_cast<DWORD>(lr); RegCloseKey(h); return false; }
    // 仅接受 REG_SZ/REG_EXPAND_SZ，最大 64 KiB 且至少含一个宽字符
    if ((type != REG_SZ && type != REG_EXPAND_SZ) || size < sizeof(wchar_t) ||
        size > 65536u * sizeof(wchar_t)) {
        RegCloseKey(h);
        err = ERROR_INVALID_DATA;
        return false;
    }
    // 多分配两个宽字符并保证结尾 NUL，再执行第二次查询取实际值
    std::vector<wchar_t> buf(size / sizeof(wchar_t) + 2, L'\0');
    DWORD cap = static_cast<DWORD>(buf.size() * sizeof(wchar_t));
    lr = RegQueryValueExW(h, valueName, nullptr, &type,
                          reinterpret_cast<BYTE*>(buf.data()), &cap);
    RegCloseKey(h);
    if (lr != ERROR_SUCCESS) { err = static_cast<DWORD>(lr); return false; }
    buf.back() = L'\0';
    out.type = type;
    out.value.assign(buf.data());
    out.value_existed = true;
    return true;
}
// keyExists：只判断子键是否存在；不存在返回 true 且 exists=false，其他打开错误置 err 返回 false。
bool keyExists(HKEY root, const std::wstring& subkey, bool& exists, DWORD& err) {
    exists = false;
    err = 0;
    HKEY h = nullptr;
    LONG lr = RegOpenKeyExW(root, subkey.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (lr == ERROR_SUCCESS) {
        exists = true;
        RegCloseKey(h);
        return true;
    }
    if (lr == ERROR_FILE_NOT_FOUND || lr == ERROR_PATH_NOT_FOUND) return true;
    err = static_cast<DWORD>(lr);
    return false;
}
```
条件：见卡头前提；查询只读 HKCU 自建键路径与可能存在的同名键，不写入也不删除；`valueName` 传 `nullptr` 读取默认值，读取类型非字符串按 `E_VERIFY` 由上层拒绝。  
检测/噪声：仅读取 HKCU 注册表，通常不产生 Sysmon 12/13 写入事件；不加载 DLL、不启动进程、不发起网络连接。

### 10. HKCU 快照、恢复一次/校验与 RAII 回滚

本段实现 `clsidKeyPath`（由已解析 GUID 生成规范 HKCU 子键路径）、`captureBackup`（记录四个值位置与两个 CLSID 键的存在性）、`stateEqual`/`verifyRestored`（快照逐字段比较）、`restoreOne`/`deleteKeyIfNew`（逐值恢复或删除，原本不存在的子键用 `RegDeleteTreeW` 清除、自动新建的父键仅在为空时用 `RegDeleteKeyW` 删除）以及 `RegRollback`（构造不写注册表，`Arm` 后析构或显式 `Restore(true)` 触发恢复与复验）和 `CoInitGuard`（`CoInitializeEx` 成功时配对 `CoUninitialize`）。所有错误按 D02 分类抛出。

```cpp
// TreatAsCom.cpp 第 10/14 段：HKCU 快照、恢复一次/校验与 RAII 回滚
// clsidKeyPath：由已解析 GUID 生成规范 HKCU CLSID 子键路径，统一大小写与花括号格式。
std::wstring clsidKeyPath(REFCLSID id) {
    std::string s = clsidToUtf8(id);
    return L"Software\\Classes\\CLSID\\" + utf8ToWide(s);
}
// captureBackup：读取四个值位置与两个 CLSID 键的存在性；失败按拒绝访问/非字符串/其他分类抛出。
void captureBackup(const Config& cfg, RegBackup& b) {
    b = RegBackup{};
    // 先拼出四个子键路径：目标 CLSID、其 TreatAs 子键、实现 CLSID 与其 InprocServer32
    b.target_clsid_path = clsidKeyPath(cfg.target_id);
    b.target_treatas_path = b.target_clsid_path + L"\\TreatAs";
    b.impl_clsid_path = clsidKeyPath(cfg.impl_id);
    b.inproc_path = b.impl_clsid_path + L"\\InprocServer32";
    DWORD err = 0;
    // 统一错误处理：值类型非字符串按 E_VERIFY 拒绝，拒绝访问按 E_PERM，其他按 E_INTERNAL
    auto must = [&](bool ok, const char* what) {
        if (ok) return;
        if (err == ERROR_INVALID_DATA)
            throw CardError(3, "E_VERIFY", std::string(what) + ": existing value is not a string");
        if (err == ERROR_ACCESS_DENIED || err == ERROR_PRIVILEGE_NOT_HELD)
            throw CardError(4, "E_PERM", std::string(what) + ": " + winErr(err));
        throw CardError(2, "E_INTERNAL", std::string(what) + ": " + winErr(err));
    };
    // 依次读取目标键 TreatAs 值、TreatAs 子键默认值、InprocServer32 默认值与 ThreadingModel
    must(queryRegState(HKCU, b.target_clsid_path, L"TreatAs", b.target_value, err),
         "read target TreatAs value");
    must(queryRegState(HKCU, b.target_treatas_path, nullptr, b.target_sub_default, err),
         "read target TreatAs subkey default");
    must(queryRegState(HKCU, b.inproc_path, nullptr, b.impl_inproc_default, err),
         "read impl InprocServer32 default");
    must(queryRegState(HKCU, b.inproc_path, L"ThreadingModel", b.impl_threading, err),
         "read impl ThreadingModel");
    // 另记两个 CLSID 父键在写入前是否存在，恢复时只删除本次自动新建的空父键
    must(keyExists(HKCU, b.target_clsid_path, b.target_key_existed, err), "probe target CLSID key");
    must(keyExists(HKCU, b.impl_clsid_path, b.impl_key_existed, err), "probe impl CLSID key");
}
// stateEqual：比较两个注册表值快照；值不存在时不再比较类型与内容。
bool stateEqual(const RegValueState& a, const RegValueState& b) {
    return a.key_existed == b.key_existed && a.value_existed == b.value_existed &&
           (!a.value_existed || (a.type == b.type && a.value == b.value));
}
// verifyRestored：重新捕获快照并与预写入快照逐字段比较；不一致时在 why 写首项差异并返回 false。
bool verifyRestored(const Config& cfg, const RegBackup& want, std::wstring& why) {
    try {
        RegBackup cur;
        captureBackup(cfg, cur);
        // 四个值位置逐个比较，再比较两个父键的存在性
        if (!stateEqual(want.target_value, cur.target_value)) { why = L"target TreatAs value"; return false; }
        if (!stateEqual(want.target_sub_default, cur.target_sub_default)) { why = L"TreatAs subkey default"; return false; }
        if (!stateEqual(want.impl_inproc_default, cur.impl_inproc_default)) { why = L"InprocServer32 default"; return false; }
        if (!stateEqual(want.impl_threading, cur.impl_threading)) { why = L"ThreadingModel"; return false; }
        if (want.target_key_existed != cur.target_key_existed) { why = L"target CLSID key existence"; return false; }
        if (want.impl_key_existed != cur.impl_key_existed) { why = L"impl CLSID key existence"; return false; }
        return true;
    } catch (const CardError& e) {
        why = utf8ToWide(e.detail);
        return false;
    }
}
// restoreOne：按单个值快照恢复：子键原本不存在则删子树；值原本存在则写回原类型与内容，否则删值。
void restoreOne(const std::wstring& subkey, const wchar_t* valueName, const RegValueState& st) {
    // 原本没有该子键：整棵子树是本次创建的，直接删除；不存在视为已恢复
    if (!st.key_existed) {
        LONG lr = RegDeleteTreeW(HKCU, subkey.c_str());
        if (lr != ERROR_SUCCESS && lr != ERROR_FILE_NOT_FOUND && lr != ERROR_PATH_NOT_FOUND)
            throw CardError(regExitClass(lr), regShortCode(lr), "restore delete key failed: " + winErr(lr));
        return;
    }
    // 子键仍在：以读写权限打开，准备写回原值或删除本次新增值
    HKEY h = nullptr;
    LONG lr = RegOpenKeyExW(HKCU, subkey.c_str(), 0, KEY_QUERY_VALUE | KEY_SET_VALUE, &h);
    if (lr != ERROR_SUCCESS)
        throw CardError(regExitClass(lr), regShortCode(lr), "restore open key failed: " + winErr(lr));
    if (st.value_existed) {
        // 写回快照中的原类型与原字符串，长度包含结尾 NUL
        DWORD bytes = static_cast<DWORD>((st.value.size() + 1) * sizeof(wchar_t));
        lr = RegSetValueExW(h, valueName, 0, st.type,
                            reinterpret_cast<const BYTE*>(st.value.c_str()), bytes);
        RegCloseKey(h);
        if (lr != ERROR_SUCCESS)
            throw CardError(regExitClass(lr), regShortCode(lr), "restore write value failed: " + winErr(lr));
    } else {
        // 原值不存在：删除本次新增值，值本就不存在按成功处理
        lr = RegDeleteValueW(h, valueName);
        RegCloseKey(h);
        if (lr != ERROR_SUCCESS && lr != ERROR_FILE_NOT_FOUND)
            throw CardError(regExitClass(lr), regShortCode(lr), "restore delete value failed: " + winErr(lr));
    }
}
// deleteKeyIfNew：父键原本不存在时尝试用 RegDeleteKeyW 删除；非空或不存在均保留，不升级为错误。
void deleteKeyIfNew(const std::wstring& subkey, bool existed_before) {
    if (existed_before) return;
    LONG lr = RegDeleteKeyW(HKCU, subkey.c_str());
    if (lr == ERROR_SUCCESS || lr == ERROR_FILE_NOT_FOUND || lr == ERROR_PATH_NOT_FOUND) return;
    if (lr == ERROR_ACCESS_DENIED || lr == ERROR_PRIVILEGE_NOT_HELD)
        throw CardError(4, "E_PERM", "restore delete empty key denied: " + winErr(lr));
    // 键内仍有子键或其他值时保留原键，只写 WARN 供人工核对
    if (lr != ERROR_DIR_NOT_EMPTY)
        emitLog(2, "WARN", "reg.restore", 0, "parent key kept: " + winErr(lr));
}
// RegRollback：RAII 回滚对象；未 Arm 或已 Restore 时析构不动作，显式 Restore(true) 额外复验快照。
class RegRollback {
public:
    explicit RegRollback(const Config& cfg) : cfg_(cfg) {}
    RegRollback(const RegRollback&) = delete;
    RegRollback& operator=(const RegRollback&) = delete;
    // 析构兜底：异常路径下尽量恢复，恢复失败只写 ERROR 日志，不再抛出
    ~RegRollback() {
        if (armed_ && !restored_) {
            try {
                Restore(false);
            } catch (const CardError& e) {
                emitLog(3, "ERROR", "reg.restore", e.code, "rollback failed: " + e.detail);
            } catch (...) {
                emitLog(3, "ERROR", "reg.restore", 2, "rollback failed: unknown error");
            }
        }
    }
    // Arm：写入注册表前绑定快照，标记需要回滚
    void Arm(const RegBackup& b) {
        backup_ = b;
        armed_ = true;
        restored_ = false;
    }
    // Restore：按快照恢复四个值位置与两个父键，必要时复验；返回 true 表示恢复动作完成
    bool Restore(bool verify) {
        if (!armed_ || restored_) return true;
        restoreOne(backup_.target_clsid_path, L"TreatAs", backup_.target_value);
        restoreOne(backup_.target_treatas_path, nullptr, backup_.target_sub_default);
        restoreOne(backup_.inproc_path, nullptr, backup_.impl_inproc_default);
        restoreOne(backup_.inproc_path, L"ThreadingModel", backup_.impl_threading);
        deleteKeyIfNew(backup_.target_clsid_path, backup_.target_key_existed);
        deleteKeyIfNew(backup_.impl_clsid_path, backup_.impl_key_existed);
        LogCtx ctx = makeCtx(cfg_, backup_.target_clsid_path);
        emitLog(1, "INFO", "reg.restore", 0,
                "HKCU lab values restored or removed per snapshot", nullptr, -1, &ctx);
        restored_ = true;
        armed_ = false;
        // 复验：重新捕获快照并逐字段比较，不一致按 E_VERIFY 抛出
        if (verify) {
            std::wstring why;
            if (!verifyRestored(cfg_, backup_, why)) {
                std::string detail = "registry restore verify mismatch: " + wideToUtf8(why);
                emitLog(3, "ERROR", "reg.restore.verify", 3, detail);
                throw CardError(3, "E_VERIFY", detail);
            }
            emitLog(1, "INFO", "reg.restore.verify", 0,
                    "restored HKCU state matches pre-apply snapshot", nullptr, -1, &ctx);
        }
        return true;
    }
    bool armed() const { return armed_; }

private:
    const Config& cfg_;
    RegBackup backup_;
    bool armed_ = false;
    bool restored_ = false;
};
// CoInitGuard：包装 CoInitializeEx(COINIT_APARTMENTTHREADED) 与 CoUninitialize 配对；
// 仅当初始化成功（S_OK/S_FALSE）时析构调用 CoUninitialize，RPC_E_CHANGED_MODE 等失败不调用。
class CoInitGuard {
public:
    CoInitGuard() = default;
    CoInitGuard(const CoInitGuard&) = delete;
    CoInitGuard& operator=(const CoInitGuard&) = delete;
    ~CoInitGuard() {
        if (should_uninit_) CoUninitialize();
    }
    HRESULT Init() {
        hr_ = CoInitializeEx(nullptr, COINIT_APARTMENTTHREADED);
        should_uninit_ = SUCCEEDED(hr_);
        return hr_;
    }
    HRESULT hr() const { return hr_; }

private:
    HRESULT hr_ = E_FAIL;
    bool should_uninit_ = false;
};
```
条件：见卡头前提；`RegRollback` 只在本进程成功 `--apply` 写入后 `Arm`，析构或显式 `Restore` 只读写当前用户 HKCU 下由两个自建 CLSID 派生的键；`captureBackup` 遇到既有非字符串值按 `E_VERIFY` 拒绝覆盖；跨进程强杀时 RAII 无法执行，须按 `.reg` 备份人工恢复。  
检测/噪声：`captureBackup` 只读 HKCU；`Restore` 在 `--apply` 结束时写回或删除 HKCU 键值，产生对应 Sysmon 12/13 删除/设置事件；`CoInitGuard::Init` 只初始化当前线程套间，不加载 DLL、不发起网络连接。

### 11. HKLM 只读探测、HRESULT 辅助、TreatAs 查询与 COM 激活

本段先实现 `hrText`/`comExitClass`/`comShortCode` 三个 HRESULT 辅助，再实现只读 `probeMachineTarget`（查询 HKLM 上目标 CLSID、`TreatAs` 值与 `InprocServer32` 默认值，用于解释每机/提权失败分支）和 `isProcessElevated`/`warnIfElevated`（提权令牌时记 `context.elevated`）。随后是 `doQuery`（调用 `CoGetTreatAsClass` 判读生效映射）与 `doActivate`（`CoInitializeEx(COINIT_APARTMENTTHREADED)` → `CoCreateInstance(CLSCTX_INPROC_SERVER)` → `QueryInterface(IID_ICskfLabMarker)` → `GetMarker` 核对固定标记，再用 `CoInitGuard` 配对 `CoUninitialize`）。失败按 HRESULT 归 `E_VERIFY` 或访问拒绝类 `E_PERM`。

```cpp
// TreatAsCom.cpp 第 11/14 段：HKLM 只读探测、HRESULT 辅助、TreatAs 查询与 COM 激活
// hrText：把 HRESULT 格式化为 0x 加八位十六进制文本，供日志 hresult 扩展字段使用。
std::string hrText(HRESULT hr) {
    char b[16];
    std::snprintf(b, sizeof(b), "0x%08lX", static_cast<unsigned long>(hr));
    return b;
}
// comExitClass：访问拒绝类 HRESULT 映射为 4（E_PERM），其他 COM 失败映射为 3（E_VERIFY）。
int comExitClass(HRESULT hr) {
    return (hr == E_ACCESSDENIED) ? 4 : 3;
}
// comShortCode：与 comExitClass 配套的短码文本。
const char* comShortCode(HRESULT hr) { return comExitClass(hr) == 4 ? "E_PERM" : "E_VERIFY"; }
// MachineProbe：HKLM 只读探测结果；记录目标 CLSID 是否存在、原 TreatAs 指向与 InprocServer32 默认值。
struct MachineProbe {
    bool clsid_exists = false;
    bool has_treatas = false;
    bool has_inproc = false;
    std::string treatas_to, inproc_dll;
};
// probeMachineTarget：只读查询 HKLM 合并前原注册并写 machine.probe 日志；失败只写 WARN 并返回 false，不抛异常。
bool probeMachineTarget(const Config& cfg, MachineProbe& out) {
    out = MachineProbe{};
    std::wstring base = L"Software\\Classes\\CLSID\\" + utf8ToWide(clsidToUtf8(cfg.target_id));
    DWORD err = 0;
    RegValueState v;
    bool ok = true;
    // 三个只读步骤：CLSID 键存在性、同名 TreatAs 值、InprocServer32 默认值
    if (!keyExists(HKEY_LOCAL_MACHINE, base, out.clsid_exists, err)) ok = false;
    if (ok && !queryRegState(HKEY_LOCAL_MACHINE, base, L"TreatAs", v, err)) ok = false;
    if (ok && v.key_existed && v.value_existed) {
        out.has_treatas = true;
        out.treatas_to = wideToUtf8(v.value);
    }
    if (ok) {
        v = RegValueState{};
        if (!queryRegState(HKEY_LOCAL_MACHINE, base + L"\\InprocServer32", nullptr, v, err)) ok = false;
        else if (v.value_existed) {
            out.has_inproc = true;
            out.inproc_dll = wideToUtf8(v.value);
        }
    }
    LogCtx ctx = makeCtx(cfg, L"HKLM\\" + base);
    if (!ok) {
        ctx.hresult = hrText(HRESULT_FROM_WIN32(err));
        emitLog(2, "WARN", "machine.probe", 0, "HKLM probe failed: " + winErr(err), nullptr, -1, &ctx);
        return false;
    }
    // 只记录存在性与原 DLL 路径，用于判断失败分支是否回落到 HKLM 原注册
    ctx.hresult = hrText(S_OK);
    emitLog(1, "INFO", "machine.probe", 0,
            std::string("HKLM probe: clsid_exists=") + (out.clsid_exists ? "1" : "0") +
            " treatas=" + (out.has_treatas ? out.treatas_to : std::string("none")) +
            " inprocserver32=" + (out.has_inproc ? out.inproc_dll : std::string("none")),
            nullptr, -1, &ctx);
    return true;
}
// isProcessElevated：查询当前进程令牌的 TokenElevation；无法查询时按未提权处理，不抛出。
bool isProcessElevated() {
    HANDLE tok = nullptr;
    if (!OpenProcessToken(GetCurrentProcess(), TOKEN_QUERY, &tok)) return false;
    TOKEN_ELEVATION te{};
    DWORD len = 0;
    BOOL ok = GetTokenInformation(tok, TokenElevation, &te, sizeof(te), &len);
    CloseHandle(tok);
    return ok && te.TokenIsElevated != 0;
}
// warnIfElevated：提权令牌下写 context.elevated 警告；该上下文激活仍用本用户 HKCU，但每机/其他用户客户端看不到映射。
void warnIfElevated(const Config& cfg) {
   if (!isProcessElevated()) return;
    LogCtx ctx = makeCtx(cfg);
    emitLog(2, "WARN", "context.elevated", 0,
            "elevated token detected; HKCU TreatAs mapping is per-user and invisible to per-machine/elevated clients",
            nullptr, -1, &ctx);
}
// doQuery：调用 CoGetTreatAsClass 读取生效映射；require_mapped 为 true 时未映射到实现 CLSID 按 E_VERIFY 抛出。
bool doQuery(const Config& cfg, bool require_mapped) {
    CLSID effective{};
    HRESULT hr = CoGetTreatAsClass(cfg.target_id, &effective);
    LogCtx ctx = makeCtx(cfg);
    ctx.hresult = hrText(hr);
    if (FAILED(hr)) {
        emitLog(3, "ERROR", "com.query", comExitClass(hr),
                "CoGetTreatAsClass failed: " + hrText(hr), nullptr, -1, &ctx);
        throw CardError(comExitClass(hr), comShortCode(hr),
                        "CoGetTreatAsClass failed: " + hrText(hr));
    }
    // 查询成功时 effective 为目标自身（无映射）或实现 CLSID；与配置实现 CLSID 比较
    bool mapped = IsEqualCLSID(effective, cfg.impl_id);
    std::string eff = clsidToUtf8(effective);
    emitLog(1, "INFO", "com.query", 0,
            "CoGetTreatAsClass effective=" + eff + " mapped_to_impl=" + (mapped ? "1" : "0") +
            " elevated=" + (isProcessElevated() ? "1" : "0"), nullptr, -1, &ctx);
    if (require_mapped && !mapped) {
        emitLog(3, "ERROR", "com.query", 3,
                "TreatAs mapping not effective: expected impl " + cfg.impl_clsid, nullptr, -1, &ctx);
        throw CardError(3, "E_VERIFY",
                        "TreatAs mapping not effective, effective=" + eff);
    }
    return mapped;
}
// doActivate：在 STA 中激活目标 CLSID（进程内服务器）并核对自备 DLL 标记；返回标记文本，失败抛 CardError。
std::string doActivate(const Config& cfg) {
    // 套间初始化：失败（含 RPC_E_CHANGED_MODE）按 E_VERIFY/E_PERM 抛出，守卫不会误调 CoUninitialize
    CoInitGuard co;
    HRESULT hr = co.Init();
    LogCtx ctx = makeCtx(cfg);
    if (FAILED(hr)) {
        ctx.hresult = hrText(hr);
        emitLog(3, "ERROR", "com.activate", comExitClass(hr),
                "CoInitializeEx failed: " + hrText(hr), nullptr, -1, &ctx);
        throw CardError(comExitClass(hr), comShortCode(hr), "CoInitializeEx failed: " + hrText(hr));
        /*
                        "CoInitializeEx(COIN<|place_holder_mm_span_0442|> 3. FRESH ) failed: " + hr;
        */
    }
    // 记录激活计时起点，失败分支一并写 hresult 与耗时供排查
    auto t0 = std::chrono::steady_clock::now();
    IUnknown* unk = nullptr;
    // 以 CLSCTX_INPROC_SERVER 激活目标 CLSID，COM 先读 TreatAs 再加载实现类 InprocServer32
    hr = CoCreateInstance(cfg.target_id, nullptr, CLSCTX_INPROC_SERVER, IID_IUnknown,
                          reinterpret_cast<void**>(&unk));
    auto ms = [&]() {
        return std::chrono::duration_cast<std::chrono::milliseconds>(
                   std::chrono::steady_clock::now() - t0).count();
    };
    if (FAILED(hr) || !unk) {
        if (unk) { unk->Release(); unk = nullptr; }
        ctx.hresult = hrText(hr);
        emitLog(3, "ERROR", "com.activate", comExitClass(hr),
                "CoCreateInstance failed: " + hrText(hr), nullptr, -1, &ctx, ms());
        throw CardError(comExitClass(hr), comShortCode(hr),
                        "CoCreateInstance failed: " + hrText(hr));
    }
    // 要求自建接口：QueryInterface 失败或返回空对象说明加载的不是本卡 DLL，按 E_VERIFY 处理
    ICskfLabMarker* marker = nullptr;
    hr = unk->QueryInterface(IID_ICskfLabMarker, reinterpret_cast<void**>(&marker));
    unk->Release();
    unk = nullptr;
    if (FAILED(hr) || !marker) {
        if (marker) { marker->Release(); marker = nullptr; }
        ctx.hresult = hrText(hr);
        emitLog(3, "ERROR", "com.activate", 3,
                "QueryInterface(IID_ICskfLabMarker) failed: " + hrText(hr), nullptr, -1, &ctx, ms());
        throw CardError(3, "E_VERIFY",
                        "loaded COM server does not expose ICskfLabMarker: " + hrText(hr));
    }
    // 读取固定测试标记并与 kMarkerText 比较，随后立即释放接口指针
    wchar_t buf[64] = {};
    hr = marker->GetMarker(buf, 64);
    marker->Release();
    marker = nullptr;
    if (FAILED(hr)) {
        ctx.hresult = hrText(hr);
        emitLog(3, "ERROR", "com.activate", 3, "GetMarker failed: " + hrText(hr), nullptr, -1, &ctx, ms());
        throw CardError(3, "E_VERIFY", "GetMarker failed: " + hrText(hr));
    }
    std::string got = wideToUtf8(buf);
    std::string want = wideToUtf8(kMarkerText);
    ctx.hresult = hrText(S_OK);
    emitLog(1, "INFO", "com.activate", 0,
            "CoCreateInstance succeeded; marker=" + got, nullptr, -1, &ctx, ms());
    if (got != want) {
        emitLog(3, "ERROR", "com.activate", 3, "unexpected DLL marker: " + got, nullptr, -1, &ctx);
        throw CardError(3, "E_VERIFY", "unexpected DLL marker: " + got);
    }
    return got;
}
```
条件：见卡头前提；`probeMachineTarget` 只读 HKLM（`KEY_QUERY_VALUE`），不修改每机注册；`doQuery`/`doActivate` 只作用于配置中的自建或已授权测试 CLSID，激活只在当前用户、当前 STA 进程内加载 `<SELF_DLL>`；`--query` 允许 `S_FALSE` 无映射并返回 0，`--apply` 要求映射与标记同时成立。  
检测/噪声：`probeMachineTarget` 只读 HKLM，通常不产生注册表写入事件；`com.activate` 成功时在客户端进程加载 `<SELF_DLL>`，Sysmon 7 `ImageLoad` 与安全产品 COM 激活遥测可见（用户目录 DLL 被宿主进程加载）；`HRESULT` 失败（如 `0x80040154`）不会加载 DLL。`CoInitializeEx`/`CoUninitialize` 本身不产生外部事件。

### 12. 注册表写入、`--apply` 事务与按足迹清理

本段是写操作实现层：`setRegString` 封装 `RegCreateKeyExW`/`RegSetValueExW` 写入 REG_SZ；`doApply` 依次完成 DLL PE 校验、`captureBackup`、绑定 `RegRollback`、写 `TreatAs` 与 `InprocServer32`、`doQuery(cfg,true)`、`doActivate` 与 `Restore(true)`；`removeMatchingValue`、`tryDeleteEmptyKey` 与 `doCleanup` 只在值内容与配置完全一致时删除自建足迹，空键才删除。

```cpp
// TreatAsCom.cpp 第 12/14 段：写入与回滚调用、按足迹清理、只读自检与入口
// setRegString：创建或打开子键并以 REG_SZ 写入一个字符串值；失败按 regExitClass 抛出 CardError。
void setRegString(HKEY root, const std::wstring& subkey, const wchar_t* valueName,
                  const std::wstring& value, const char* what) {
    HKEY h = nullptr;
    DWORD disp = 0;
    // 创建或打开目标子键，保留已有其他值
    LONG lr = RegCreateKeyExW(root, subkey.c_str(), 0, nullptr, 0,
                              KEY_QUERY_VALUE | KEY_SET_VALUE, nullptr, &h, &disp);
    if (lr != ERROR_SUCCESS)
        throw CardError(regExitClass(lr), regShortCode(lr), std::string(what) + " open/create failed: " + winErr(lr));
    // 写入含结尾 NUL 的宽字符串，长度为字节数
    DWORD bytes = static_cast<DWORD>((value.size() + 1) * sizeof(wchar_t));
    lr = RegSetValueExW(h, valueName, 0, REG_SZ,
                              reinterpret_cast<const BYTE*>(value.c_str()), bytes);
    RegCloseKey(h);
    if (lr != ERROR_SUCCESS)
        throw CardError(regExitClass(lr), regShortCode(lr), std::string(what) + " write failed: " + winErr(lr));
}
// removeMatchingValue：仅当现有字符串值与 expect 完全一致时删除该值；不存在返回 true；
// 非字符串或不匹配时置 mismatch=true 并保留，返回 false；读取或删除被拒按 D02 抛出。
bool removeMatchingValue(const Config& cfg, const std::wstring& subkey, const wchar_t* valueName,
                         const std::wstring& expect, bool& mismatch) {
    DWORD err = 0;
    RegValueState st;
    LogCtx ctx = makeCtx(cfg, subkey);
    // 读取失败：类型非字符串视为不匹配保留，其他错误按拒绝访问或内部错误抛出
    if (!queryRegState(HKCU, subkey, valueName, st, err)) {
        if (err == ERROR_INVALID_DATA) {
            mismatch = true;
            emitLog(2, "WARN", "cleanup.done", 0, "non-string value kept during cleanup", nullptr, -1, &ctx);
            return false;
        }
        LONG e = static_cast<LONG>(err);
        throw CardError(regExitClass(e), regShortCode(e), "cleanup read failed: " + winErr(err));
    }
    if (!st.value_existed) return true;
    // 值存在但不等于配置的期望值：保留并标记，避免误删他人或真实组件配置
    if (st.value != expect) {
        mismatch = true;
        emitLog(2, "WARN", "cleanup.done", 0, "value does not match lab config; kept", nullptr, -1, &ctx);
        return false;
    }
    // 值匹配：以写权限打开子键并删除该值
    HKEY h = nullptr;
    LONG lr = RegOpenKeyExW(HKCU, subkey.c_str(), 0, KEY_SET_VALUE, &h);
    if (lr == ERROR_FILE_NOT_FOUND || lr == ERROR_PATH_NOT_FOUND) return true;
    if (lr != ERROR_SUCCESS)
        throw CardError(regExitClass(lr), regShortCode(lr), "cleanup open failed: " + winErr(lr));
    lr = RegDeleteValueW(h, valueName);
    RegCloseKey(h);
    if (lr != ERROR_SUCCESS && lr != ERROR_FILE_NOT_FOUND)
        throw CardError(regExitClass(lr), regShortCode(lr), "cleanup delete value failed: " + winErr(lr));
    return true;
}
// tryDeleteEmptyKey：仅在子键既无子键也无值时用 RegDeleteKeyW 删除；不存在或非空都保留，探测被拒按 E_PERM 抛出。
void tryDeleteEmptyKey(const std::wstring& subkey) {
    HKEY h = nullptr;
    LONG lr = RegOpenKeyExW(HKCU, subkey.c_str(), 0, KEY_READ, &h);
    if (lr == ERROR_FILE_NOT_FOUND || lr == ERROR_PATH_NOT_FOUND) return;
    if (lr != ERROR_SUCCESS) {
        if (lr == ERROR_ACCESS_DENIED || lr == ERROR_PRIVILEGE_NOT_HELD)
            throw CardError(4, "E_PERM", "cleanup probe denied: " + winErr(lr));
        emitLog(2, "WARN", "cleanup.done", 0, "key probe skipped: " + winErr(lr));
        return;
    }
    // 读取子键数与值数，任一非零则保留该键
    DWORD subkeys = 0, values = 0;
    lr = RegQueryInfoKeyW(h, nullptr, nullptr, nullptr, &subkeys, nullptr, nullptr,
                          &values, nullptr, nullptr, nullptr, nullptr);
    RegCloseKey(h);
    if (lr != ERROR_SUCCESS) {
        emitLog(2, "WARN", "cleanup.done", 0, "key info skipped: " + winErr(lr));
        return;
    }
    if (subkeys != 0 || values != 0) return;
    // 空键删除失败（并发新增或拒绝访问）只记录，不升级为错误
    lr = RegDeleteKeyW(HKCU, subkey.c_str());
    if (lr != ERROR_SUCCESS && lr != ERROR_FILE_NOT_FOUND && lr != ERROR_PATH_NOT_FOUND &&
        lr != ERROR_DIR_NOT_EMPTY && lr != ERROR_ACCESS_DENIED)
        emitLog(2, "WARN", "cleanup.done", 0, "empty key delete skipped: " + winErr(lr));
}
// doApply：完整 --apply 流程：DLL 校验、备份、Arm 回滚、写 TreatAs 与 InprocServer32、查询、激活、恢复并复验。
int doApply(const Config& cfg) {
    // 写入前先核对自备 DLL 为 x64 且导出齐全，失败抛 E_NOT_FOUND/E_VERIFY/E_PERM
    requireSelfDllOk(cfg.self_dll_abs_wide);
    RegBackup b;
    captureBackup(cfg, b);
    // 记录快照摘要，供人工对照 .reg 备份
    {
        LogCtx c = makeCtx(cfg, b.target_treatas_path);
        emitLog(1, "INFO", "reg.backup", 0,
                std::string("HKCU state captured; TreatAs subkey existed=") +
                (b.target_sub_default.key_existed ? "1" : "0") +
                " impl InprocServer32 existed=" + (b.impl_inproc_default.key_existed ? "1" : "0"),
                nullptr, -1, &c);
    }
    warnIfElevated(cfg);
    MachineProbe mp;
    probeMachineTarget(cfg, mp);
    // Arm 后任何异常路径都由析构恢复；显式 Restore(true) 额外复验快照
    RegRollback rb(cfg);
    rb.Arm(b);
    // 写 TreatAs 子键默认值与目标 CLSID 同名 REG_SZ 值，二者都指向实现 CLSID
    std::wstring impl_text = utf8ToWide(clsidToUtf8(cfg.impl_id));
    setRegString(HKCU, b.target_treatas_path, nullptr, impl_text, "write TreatAs subkey default");
    setRegString(HKCU, b.target_clsid_path, L"TreatAs", impl_text, "write target TreatAs value");
    {
        LogCtx c = makeCtx(cfg, b.target_treatas_path);
        emitLog(1, "INFO", "reg.write", 0,
                "HKCU TreatAs subkey default and REG_SZ value written", nullptr,
                static_cast<long long>((impl_text.size() + 1) * sizeof(wchar_t)), &c);
    }
    // 写实现类的 InprocServer32 默认值与 ThreadingModel=Apartment
    setRegString(HKCU, b.inproc_path, nullptr, cfg.self_dll_abs_wide, "write InprocServer32 default");
    setRegString(HKCU, b.inproc_path, L"ThreadingModel", L"Apartment", "write ThreadingModel");
    {
        LogCtx c = makeCtx(cfg, b.inproc_path);
        emitLog(1, "INFO", "reg.write", 0,
                "HKCU impl InprocServer32 default and ThreadingModel=Apartment written", nullptr,
                static_cast<long long>((cfg.self_dll_abs_wide.size() + 1) * sizeof(wchar_t)), &c);
    }
    // 查询生效映射（必须映射到实现 CLSID）并激活核对 DLL 标记
    doQuery(cfg, true);
    doActivate(cfg);
    // 恢复并复验；失败抛 E_VERIFY，退出 3
    rb.Restore(true);
    emitLog(1, "INFO", "run.done", 0,
            "apply completed: TreatAs mapping verified, DLL marker verified, registry restored");
    return 0;
}
// doCleanup：只删除与当前配置完全匹配的 HKCU 足迹；任一不匹配即保留并以 E_VERIFY 退出 3。
int doCleanup(const Config& cfg) {
    std::wstring target_path = clsidKeyPath(cfg.target_id);
    std::wstring treatas_sub = target_path + L"\\TreatAs";
    std::wstring impl_path = clsidKeyPath(cfg.impl_id);
    std::wstring inproc = impl_path + L"\\InprocServer32";
    std::wstring impl_text = utf8ToWide(clsidToUtf8(cfg.impl_id));
    bool mismatch = false;
    bool kept = false;
    // 逐个足迹比较并删除：TreatAs 值、TreatAs 子键默认值、InprocServer32 默认值、ThreadingModel
    if (!removeMatchingValue(cfg, target_path, L"TreatAs", impl_text, mismatch)) kept = true;
    if (!removeMatchingValue(cfg, treatas_sub, nullptr, impl_text, mismatch)) kept = true;
    if (!removeMatchingValue(cfg, inproc, nullptr, cfg.self_dll_abs_wide, mismatch)) kept = true;
    if (!removeMatchingValue(cfg, inproc, L"ThreadingModel", L"Apartment", mismatch)) kept = true;
    // 只尝试删除已为空的子键与父键，非空键保留
    tryDeleteEmptyKey(treatas_sub);
    tryDeleteEmptyKey(inproc);
    tryDeleteEmptyKey(target_path);
    tryDeleteEmptyKey(impl_path);
    LogCtx ctx = makeCtx(cfg, target_path);
    if (mismatch || kept) {
        emitLog(2, "WARN", "cleanup.done", 0,
                "cleanup kept non-matching values; inspect registry footprint", nullptr, -1, &ctx);
        throw CardError(3, "E_VERIFY", "cleanup skipped non-matching values");
    }
    emitLog(1, "INFO", "cleanup.done", 0,
            "matching HKCU lab footprint removed; empty keys deleted", nullptr, -1, &ctx);
    return 0;
}
```
条件：见卡头前提；`--apply` 只在自建或已授权测试 CLSID 下写 HKCU，写入前必须 `captureBackup` 并 `Arm`；`--cleanup` 仅在值内容等于配置的 `<IMPL_CLSID>`/`<SELF_DLL>` 时删除；`--selftest` 只读。  
检测/噪声：`--apply` 产生 HKCU CLSID `TreatAs`/`InprocServer32` 写入/删除与客户端进程加载 `<SELF_DLL>` 的 Sysmon 7 事件；`--cleanup` 只写 HKCU 匹配足迹、不加载 DLL、不涉及 HKLM；`--selftest` 只读注册表与文件，不写注册表、不加载 DLL、不发起网络连接。

### 13. 只读自检、动作分派与 wmain 入口

本段实现默认只读动作 `doSelftest`（写 `selftest.begin/config/dll/ok` 日志，在 `stdout` 输出 `selftest ok:` 摘要）、动作分派 `run`（`--help` 直接返回 0；`--query` 允许无映射并返回 0；`--apply` 走完整事务；`--activate` 只激活核对标记；`--cleanup` 按足迹清理）与 `wmain` 入口（宽字符参数转 UTF-8 后交给 `parseArgs`，统一把 `CardError` 按 `code`/`shortCode` 记 `fatal` 并返回对应 0–4 退出码，未预期异常返回 2）。本段是客户端分支最后一段，其后 `#else` 进入 DLL 构建。

```cpp
// TreatAsCom.cpp 第 13/14 段：只读自检、动作分派与 wmain 入口
// doSelftest：默认只读动作：校验 DLL PE、只读探测 HKLM、提示提权上下文，不写注册表、不激活 COM。
int doSelftest(const Config& cfg) {
    emitLog(1, "INFO", "selftest.begin", 0, "selftest begin (read-only)");
    emitLog(1, "INFO", "selftest.config", 0,
            "config ok: target=" + cfg.target_clsid + " impl=" + cfg.impl_clsid +
            " dll=" + cfg.self_dll_abs);
    requireSelfDllOk(cfg.self_dll_abs_wide);
    emitLog(1, "INFO", "selftest.dll", 0,
            "DLL ok: x64 PE32+ with DllGetClassObject and DllCanUnloadNow: " + cfg.self_dll_abs);
    warnIfElevated(cfg);
    MachineProbe mp;
    probeMachineTarget(cfg, mp);
    emitLog(1, "INFO", "selftest.ok", 0, "selftest ok (read-only): config, DLL check, HKLM probe");
    std::printf("selftest ok: target=%s impl=%s dll=%s\n",
                cfg.target_clsid.c_str(), cfg.impl_clsid.c_str(), cfg.self_dll_abs.c_str());
    return 0;
}
// run：按动作分派；--help 只打印用法并返回 0，其余动作先加载配置再执行。
int run(const Options& o) {
    if (o.help) {
        usage();
        return 0;
    }
    Config cfg = loadConfig(o);
    switch (o.action) {
        case Action::Selftest: return doSelftest(cfg);
        case Action::Apply: return doApply(cfg);
        case Action::Query: {
            warnIfElevated(cfg);
            MachineProbe mp;
            probeMachineTarget(cfg, mp);
            doQuery(cfg, false);
            return 0;
        }
        case Action::Activate:
            doActivate(cfg);
            return 0;
        case Action::Cleanup: return doCleanup(cfg);
    }
    return 2;
}
// wmain：把宽字符参数转为 UTF-8 窄串，调用 parseArgs 与 run，统一把异常映射为 D02 退出码与 fatal 日志。
int wmain(int argc, wchar_t** wargv) {
    try {
        std::vector<std::string> args;
        args.reserve(static_cast<size_t>(argc));
        for (int i = 0; i < argc; ++i) {
            std::string a = wideToUtf8(wargv[i]);
            if (wargv[i][0] != L'\0' && a.empty())
                throw CardError(1, "E_ARG", "argument is not valid UTF-16");
            args.push_back(a);
        }
        // 构造指针数组供 parseArgs 使用；args 在调用期间保持有效
        std::vector<char*> argv;
        argv.reserve(args.size());
        for (auto& a : args) argv.push_back(&a[0]);
        Options o = parseArgs(argc, argv.data());
        return run(o);
    } catch (const CardError& e) {
        emitLog(3, "ERROR", "fatal", e.code, e.detail, e.shortCode);
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, std::string("unexpected exception: ") + e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, "unexpected non-standard exception");
        return 2;
    }
}
```
条件：见卡头前提；`--selftest` 只读校验本机 DLL 与 HKLM；`--query`/`--activate` 只读注册表并只按配置 CLSID 激活；`--apply` 只在自建键内写入并由 RAII 恢复；参数、配置、DLL 或 COM 失败由 `wmain` 映射到 D02 退出码 0–4。  
检测/噪声：`--selftest` 只产生文件读取、HKCU/HKLM 读取与自产日志；`--query` 只调用 `CoGetTreatAsClass` 不加载 DLL；`--activate` 与 `--apply` 加载 `<SELF_DLL>` 时产生 Sysmon 7 与 COM 激活遥测；不发起网络连接。

### 14. 自备实现 DLL 分支：对象、类工厂与导出

本段位于 `#else` 分支（仅 `/DCSKF_BUILD_IMPL_DLL` 构建编译），实现最小进程内 COM 服务器：`MarkerObject` 实现 `ICskfLabMarker` 并通过 `GetMarker` 返回固定标记 `CSKF_LAB_TREATAS_IMPL`；`MarkerFactory` 实现 `IClassFactory`，`CreateInstance` 拒绝聚合并创建对象；`DllGetClassObject` 不绑定具体 CLSID 字面值、接受任意传入 CLSID 但只接受 `IID_IClassFactory`/`IID_IUnknown`；`DllCanUnloadNow` 仅在无存活对象与 `LockServer` 计数时返回 `S_OK`；`DllMain` 只在进程附加时调用 `DisableThreadLibraryCalls`，不在加载器锁内做 COM 或文件操作。段尾关闭匿名命名空间与 `#endif`。

```cpp
#else  // CSKF_BUILD_IMPL_DLL
// TreatAsCom.cpp 第 14/14 段：自备实现 DLL 分支：对象、类工厂与导出
// 全局计数用 Interlocked* 维护：g_objectCount 统计工厂与对象实例，g_lockCount 统计 LockServer 锁。
LONG g_objectCount = 0;
LONG g_lockCount = 0;
// MarkerObject：最小 ICskfLabMarker 实现；引用计数归零时 delete 自身，GetMarker 返回固定测试标记。
class MarkerObject : public ICskfLabMarker {
public:
    MarkerObject() { InterlockedIncrement(&g_objectCount); }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        // 只支持 IUnknown 与自建 ICskfLabMarker 两个接口
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_ICskfLabMarker)) {
            *ppv = static_cast<ICskfLabMarker*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&refs_));
    }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG n = static_cast<ULONG>(InterlockedDecrement(&refs_));
        if (n == 0) delete this;
        return n;
    }
    // GetMarker：把 kMarkerText 复制到调用方缓冲；容量不足返回 ERROR_INSUFFICIENT_BUFFER 并写空串。
    HRESULT STDMETHODCALLTYPE GetMarker(wchar_t* buffer, DWORD cch) override {
        if (!buffer || cch == 0) return E_INVALIDARG;
        const size_t need = sizeof(kMarkerText) / sizeof(wchar_t);
        if (cch < need) {
            buffer[0] = L'\0';
            return HRESULT_FROM_WIN32(ERROR_INSUFFICIENT_BUFFER);
        }
        for (size_t i = 0; i < need; ++i) buffer[i] = kMarkerText[i];
        return S_OK;
    }

private:
    ~MarkerObject() { InterlockedDecrement(&g_objectCount); }
    LONG refs_ = 1;
};
// MarkerFactory：IClassFactory 实现；CreateInstance 拒绝聚合，LockServer 增减 g_lockCount。
class MarkerFactory : public IClassFactory {
public:
    MarkerFactory() { InterlockedIncrement(&g_objectCount); }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IClassFactory)) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override {
        return static_cast<ULONG>(InterlockedIncrement(&refs_));
    }
    ULONG STDMETHODCALLTYPE Release() override {
        ULONG n = static_cast<ULONG>(InterlockedDecrement(&refs_));
        if (n == 0) delete this;
        return n;
    }
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* outer, REFIID riid, void** ppv) override {
        if (!ppv) return E_POINTER;
        *ppv = nullptr;
        // 不支持聚合：外部传入非空 outer 按 CLASS_E_NOAGGREGATION 拒绝
        if (outer) return CLASS_E_NOAGGREGATION;
        MarkerObject* obj = new (std::nothrow) MarkerObject();
        if (!obj) return E_OUTOFMEMORY;
        HRESULT hr = obj->QueryInterface(riid, ppv);
        obj->Release();
        return hr;
    }
    HRESULT STDMETHODCALLTYPE LockServer(BOOL lock) override {
        if (lock) InterlockedIncrement(&g_lockCount);
        else InterlockedDecrement(&g_lockCount);
        return S_OK;
    }

private:
    ~MarkerFactory() { InterlockedDecrement(&g_objectCount); }
    LONG refs_ = 1;
};
// DllGetClassObject：导出入口；不接受具体 CLSID 约束（由客户端注入 <IMPL_CLSID>），只核对接口并返回类工厂。
extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE
DllGetClassObject(REFCLSID rclsid, REFIID riid, void** ppv) {
    (void)rclsid;
    if (!ppv) return E_POINTER;
    *ppv = nullptr;
    if (!IsEqualIID(riid, IID_IClassFactory) && !IsEqualIID(riid, IID_IUnknown))
        return E_NOINTERFACE;
    MarkerFactory* f = new (std::nothrow) MarkerFactory();
    if (!f) return E_OUTOFMEMORY;
    HRESULT hr = f->QueryInterface(riid, ppv);
    f->Release();
    return hr;
}
// DllCanUnloadNow：只有无工厂/对象存活且无 LockServer 锁时返回 S_OK，否则返回 S_FALSE。
extern "C" __declspec(dllexport) HRESULT STDAPICALLTYPE DllCanUnloadNow() {
    return (g_objectCount == 0 && g_lockCount == 0) ? S_OK : S_FALSE;
}
// DllMain：仅在进程附加时禁用线程通知，不在加载器锁内执行 COM、注册表或文件操作。
BOOL APIENTRY DllMain(HMODULE hmod, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) DisableThreadLibraryCalls(hmod);
    return TRUE;
}
#endif  // CSKF_BUILD_IMPL_DLL
}  // namespace
```
条件：见卡头前提；仅以 `/DCSKF_BUILD_IMPL_DLL /LD` 构建为自备测试 DLL，产物只放在隔离靶场目录并登记归属；DLL 不包含真实载荷、不联网、不读配置、不写注册表，`DllGetClassObject` 接受任意 CLSID 是本卡测试约定，真实组件应只响应自己的 CLSID。  
检测/噪声：DLL 被 COM 加载时在宿主进程产生 Sysmon 7 `ImageLoad`（`ImageLoaded` 指向自备 `<SELF_DLL>`，签名与路径可核对）；`DllGetClassObject` 被调用对应 COM 激活遥测；DLL 自身不产生注册表写入、网络连接或子进程。

## 预期行为与失败分支

下表按本卡源码路径列出在隔离靶场可预期的结果与失败分支；证据状态为 `文档核对`，各行是静态核对结论，不是实机运行记录。

| 场景 | 预期结果与失败分支 | 退出码 / 短码 |
| --- | --- | --- |
| `--help` | `stdout` 打印用法，不读配置、不写日志 | 0 / `E_OK` |
| `--selftest`（默认） | `stderr` 写 `selftest.begin/config/dll/ok`，`stdout` 末行 `selftest ok: ...`；只读配置、DLL 文件、HKCU/HKLM | 0 / `E_OK` |
| `--selftest` 的 `<SELF_DLL>` 不存在 | `requireSelfDllOk` 读取失败，记 `fatal`；不写注册表 | 1 / `E_NOT_FOUND` |
| `--selftest` 的 DLL 非 x64、非 PE32+ 或缺 `DllGetClassObject`/`DllCanUnloadNow` | `inspectPeDll` 在 `why` 记录首个原因，按校验失败退出 | 3 / `E_VERIFY` |
| `--apply`（同用户、非提权、STA） | 写 HKCU `TreatAs` 子键默认值与同名 `REG_SZ` 值，再写实现类 `InprocServer32` 默认值与 `ThreadingModel=Apartment`；`CoGetTreatAsClass` 返回 `S_OK` 且 `effective={IMPL_CLSID}`；`CoCreateInstance(CLSCTX_INPROC_SERVER)` 返回 `S_OK` 且 `GetMarker=CSKF_LAB_TREATAS_IMPL`；`Restore(true)` 复验一致，记 `run.done` | 0 / `E_OK` |
| `--apply` 写入后同用户 `--query` | `com.query` 记 `mapped_to_impl=1`；`machine.probe` 记录 HKLM 上目标类与原 DLL（若有） | 0 / `E_OK` |
| 清理后再 `--query` 或目标类无 `TreatAs` | `CoGetTreatAsClass` 返回 `S_FALSE` 或 `S_OK` 且 `effective` 等于目标自身，`mapped_to_impl=0`；查询本身成功 | 0 / `E_OK` |
| `--apply` 查询未映射到实现 CLSID | `doQuery(cfg,true)` 记 `ERROR com.query`，按未生效退出；`RegRollback` 析构恢复 | 3 / `E_VERIFY` |
| 其他用户、每机或提权后隔离令牌的客户端激活（失败分支） | 看不到当前交互用户的 HKCU 覆盖；若 HKLM 有原注册则加载原 DLL，`QueryInterface(IID_ICskfLabMarker)` 常返回 `E_NOINTERFACE`（`0x80004002`），按标记不符退出；若 HKLM 也无该 CLSID，`CoCreateInstance` 返回 `REGDB_E_CLASSNOTREG`（`0x80040154`） | 3 / `E_VERIFY` |
| 实现 DLL 缺 `DllGetClassObject` 或加载失败 | `CoCreateInstance` 常见 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`）；此时 DLL 可能已被映射，Sysmon 7 仍可见 | 3 / `E_VERIFY` |
| 位数不符或依赖缺失 | 位数不符常见 `0x800700C1`；依赖 DLL 缺失常见 `0x8007007E`；均按激活失败退出 | 3 / `E_VERIFY` |
| `CoInitializeEx` 返回 `RPC_E_CHANGED_MODE`（`0x80010106`） | 已有不同套间模式，按初始化失败退出；`CoInitGuard` 不调用 `CoUninitialize` | 3 / `E_VERIFY` |
| COM 激活返回 `E_ACCESSDENIED`（`0x80070005`） | `comExitClass` 映射为访问拒绝 | 4 / `E_PERM` |
| 既有注册表值为非字符串类型 | `queryRegState` 置 `ERROR_INVALID_DATA`，`captureBackup`/`--cleanup` 按校验失败拒绝，不覆盖不改值 | 3 / `E_VERIFY` |
| 显式 `--config`/`CSKF_CONFIG` 不存在；未知参数、缺值、多动作、`log_level` 非枚举、CLSID 格式或相同、路径语法不符 | 参数解析或配置校验拒绝 | 1 / `E_ARG` |
| 默认 `./cskf.json` 不存在 | 跳过 JSON 层并记 `config.default_missing` WARN，继续用环境变量与默认值 | 取决于后续动作 |
| JSON 语法错误、BOM、非 UTF-8、空文件、重复键、顶层非对象、超 1 MiB、尾随内容 | `E_JSON`；已知字段为非字符串则为 `E_VERIFY` | 3 / `E_JSON` 或 `E_VERIFY` |
| 配置文件、DLL 或注册表读取被拒 | 按权限失败退出 | 4 / `E_PERM` |
| `--cleanup` 某足迹值不匹配或类型不符 | 保留该值并记 `WARN cleanup.done`，最终按校验失败退出 | 3 / `E_VERIFY` |
| `--cleanup` 足迹均不存在 | 不写注册表，记 `cleanup.done` | 0 / `E_OK` |
| 回滚后复验与备份不一致 | 记 `ERROR reg.restore.verify` | 3 / `E_VERIFY` |
| 注册表写入/删除返回非权限错误 | 记 `fatal` 并按内部错误退出；已 `Arm` 的回滚仍会尝试恢复 | 2 / `E_INTERNAL` |
| 程序被强制终止 | RAII 来不及回滚，HKCU 可能残留自建键值；按 `.reg` 备份人工恢复或用 `--cleanup` | 由终止方决定 |

## 对应检测观测

本卡机制对应 ATT&CK `T1546.015`（Event Triggered Execution: Component Object Model Hijacking），检测设计可参考库内 [Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.6 节与 [WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md)。以下观测点为文档核对结论，规则阈值、白名单和误报率需在隔离靶场实测后回填，本卡未取得实测计数。

1. **Sysmon 事件 ID 12/13（注册表对象创建与值设置）**。`--apply` 写入时预期出现以下 `TargetObject`（实际前缀为 `HKU\<SID>` 或 `HKCU`，视 Sysmon 版本展开方式）：
   - `\REGISTRY\USER\<SID>\Software\Classes\CLSID\{<TARGET_CLSID>}\TreatAs` 的默认值（`Details: (Default)`，数据 `{<IMPL_CLSID>}`）与同名 `TreatAs` 值（`Details: TreatAs`，数据 `{<IMPL_CLSID>}`）；
   - `...\CLSID\{<IMPL_CLSID>}\InprocServer32` 的默认值（`Details: (Default)`，数据为 `<SELF_DLL>` 的绝对路径）与 `ThreadingModel` 值（数据 `Apartment`）。
   `--apply` 结束的 `Restore(true)` 与 `--cleanup` 还会产生同一路径的 `DeleteValue`/`DeleteKey` 事件；基线中应把“短时间内在 HKCU CLSID 下写入 TreatAs 并紧跟 InprocServer32、随后删除”的序列作为高置信信号，但删除事件本身可能被安全软件普遍产生。
2. **库内 Sysmon 配置匹配**。模块化配置 [include_com_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_com_hijack.xml) 针对 `Software\Classes\CLSID` 的 `InprocServer32`、`LocalServer32`、`TreatAs` 写入并带 `technique_id=T1546.015` 标签；同目录的 `include_windows_com_objects.xml` 覆盖 COM 对象注册相关路径。规则对 HKCU/HKLM 都匹配时，需在本卡场景中用 `ContextInfo`/用户名与配置的 `target_clsid` 区分自建测试与真实组件变更，阈值与排除项待靶场回填。
3. **Sysmon 事件 ID 7（ImageLoad）**。`--activate` 或 `--apply` 的 `CoCreateInstance(CLSCTX_INPROC_SERVER)` 成功时，`TreatAsClient.exe` 进程会加载 `<SELF_DLL>`：`Image` 为客户端路径，`ImageLoaded` 为 `<SELF_DLL>` 绝对路径，二者处于同一 `ProcessGuid`，`Signed`/`Signature` 显示自备 DLL 的签名状态（实验室构建通常未签名）。若加载发生但 `CoCreateInstance` 返回 `0x80040111`，仍会留下 `ImageLoad`，不能以激活失败推断未加载。
4. **COM 激活遥测**。Windows 审计/安全产品对 `CoCreateInstance`、`CoGetTreatAsClass` 与 `InprocServer32` 进程内加载的遥测（不同 EDR 字段名不同）预期显示：客户端进程在短时间窗内查询目标 CLSID 的 `TreatAs` 并随后在自身进程内映射实现 DLL；同一 CLSID 的 `TreatAs` 值从未出现到指向新实现类、随后恢复，是值得聚合的变更序列。若使用进程创建遥测，本卡不创建子进程，只会看到 `TreatAsClient.exe` 自身启动。
5. **HKCU 与 HKLM 对照观测**。`machine.probe` 记录 HKLM 上目标 CLSID、原 `TreatAs` 与原 `InprocServer32`；当 HKCU 存在映射而 HKLM 不存在时，可解释“其他用户/每机客户端激活失败并返回 `REGDB_E_CLASSNOTREG`”。反向地，若 HKLM 已有值而 HKCU 未写，`--activate` 加载的是 HKLM 原 DLL，标记校验必然失败；此时 Sysmon 7 的 `ImageLoaded` 指向系统/原厂路径而非 `<SELF_DLL>`。
6. **提权/跨用户上下文**。`context.elevated` 仅提示当前进程令牌已提权；真正复现失败分支需在隔离机另建测试账户或以服务/每机客户端方式运行 `--activate`。观测上应对比同一 CLSID 在 HKCU 写入前后、不同用户 SID 的注册表查询，以及客户端返回的 HRESULT（`0x80040154` 或 `0x80004002`）。
7. **ATT&CK 与来源说明**。技术条目见 [T1546.015](https://attack.mitre.org/techniques/T1546/015/)；库内原子测试参考 [T1546.015.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.yaml)（第 143–144 行的 `TreatAs` 子键默认值写法）。Microsoft 官方行为见 [TreatAs](https://learn.microsoft.com/windows/win32/com/treatas) 与 [InprocServer32](https://learn.microsoft.com/windows/win32/com/inprocserver32)。本卡证据状态为 `文档核对`：未采集 Sysmon 12/13/7 或 COM 遥测，规则命中与噪声数据留待隔离靶场实测补充。

## 清理与回滚

正常结束的 `--apply` 由 `RegRollback::Restore(true)` 自动恢复，异常退出时由析构 `Restore(false)` 兜底；`--cleanup` 按当前配置足迹清理。手工兜底按以下顺序在隔离机执行，示例 CLSID 为本卡自建默认值，实际替换为配置值且只操作自建或已授权测试类：

1. **写入前备份**（`.reg` 放受控临时目录，用完删除不提交入库）：
   ```bat
   reg export "HKCU\Software\Classes\CLSID\{7A5C0001-0000-4000-8000-000000000001}" target_before.reg /y
   reg export "HKCU\Software\Classes\CLSID\{7A5C0002-0000-4000-8000-000000000002}" impl_before.reg /y
   ```
2. **程序足迹匹配时优先用 `--cleanup`**：`TreatAsClient.exe --cleanup` 只删除值内容等于 `{<IMPL_CLSID>}` 的 `TreatAs` 与等于解析后 `<SELF_DLL>` 的 `InprocServer32` 默认值，并尝试删除已为空的子键；出现 `WARN cleanup.done` 或退出 3 时不要强删，先核对值来源。
3. **手工删除残留**（仅当确认键下只有本卡写入的值；`/ve` 删除默认值，`/v` 删除指定值，带 `/f` 不询问）：
   ```bat
   reg delete "HKCU\Software\Classes\CLSID\{7A5C0001-0000-4000-8000-000000000001}\TreatAs" /ve /f
   reg delete "HKCU\Software\Classes\CLSID\{7A5C0001-0000-4000-8000-000000000001}" /v TreatAs /f
   reg delete "HKCU\Software\Classes\CLSID\{7A5C0002-0000-4000-8000-000000000002}\InprocServer32" /ve /f
   reg delete "HKCU\Software\Classes\CLSID\{7A5C0002-0000-4000-8000-000000000002}\InprocServer32" /v ThreadingModel /f
   ```
   随后在确认子键已为空时删除空键（非空键不要用 `/f` 强删父键，以免删掉同 CLSID 下其他值）：
   ```bat
   reg query "HKCU\Software\Classes\CLSID\{7A5C0001-0000-4000-8000-000000000001}\TreatAs" >nul 2>&1 && reg delete "HKCU\Software\Classes\CLSID\{7A5C0001-0000-4000-8000-000000000001}\TreatAs" /f
   reg query "HKCU\Software\Classes\CLSID\{7A5C0002-0000-4000-8000-000000000002}\InprocServer32" >nul 2>&1 && reg delete "HKCU\Software\Classes\CLSID\{7A5C0002-0000-4000-8000-000000000002}\InprocServer32" /f
   ```
   若父 CLSID 键是本次新建且已为空，再按 `reg delete "HKCU\Software\Classes\CLSID\{<CLSID>}" /f` 删除；已有其他子键时保留。
4. **曾覆盖既有值时按备份恢复**：`reg import target_before.reg` 与 `reg import impl_before.reg`，再用 `reg query` 对照备份文件中的值与类型。
5. **清理构建与运行产物**（均不入库）：删除 `TreatAsClient.exe`、`TreatAsImpl.dll`、`*.obj`、`*.exp`、`*.lib`、`cskf.json`、`selftest.jsonl`/`apply.jsonl` 等临时日志；清除本次设置的环境变量，如 PowerShell `Remove-Item Env:CSKF_CONFIG,Env:CSKF_TARGET_CLSID,Env:CSKF_IMPL_CLSID,Env:CSKF_SELF_DLL,Env:CSKF_LOG_LEVEL -ErrorAction SilentlyContinue`（`cmd` 下用 `set CSKF_...=`）。只删除本卡生成的文件，不删除唯一原件或他人资料。
6. **清理后复验**：`TreatAsClient.exe --query` 应返回 0 且日志 `com.query` 记 `mapped_to_impl=0`；`TreatAsClient.exe --selftest` 仍应通过；`reg query` 确认目标键下无 `TreatAs` 值或子键、实现键下无 `InprocServer32`。若 `--query` 仍显示映射，检查是否在其他用户 hive、是否残留子键默认值或 HKLM 原注册存在（后者不是本次写入）。

## 来源与许可

- **原创部分**：本卡文字、示例 JSON/JSONL、`TreatAsCom.cpp` 源码与注释由本项目编写，采用 MIT 许可（见仓库根目录 `LICENSE`；仓库根目录未单独放置时以维护者说明为准）。示例中的 CLSID、IID、路径、时间戳与字节数为自建或虚构值，不含真实组件标识、主机名、令牌与凭据。
- **项目规范与模板**（相对路径）：[AGENTS.md](../../../../../AGENTS.md)、[数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节、[写作规范](../../../../../项目文档/写作规范.md)、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-230 行）；格式参照 [Ekko计时器.md](../../../../检测响应/免杀与终端规避/代码卡/规避/sleep/Ekko计时器.md) 与同目录已交付的 [HTML接触点.md](../caldera/HTML接触点.md)。
- **库内相关材料**：同族参考卡 [COM劫持.md](../../../../Windows/Windows端点攻防/代码卡/白加黑/COM劫持.md)（R-C2X-46）；[WMI事件订阅与COM劫持-T1546.003-015.md](../../../../检测响应/持久化与启动链/WMI事件订阅与COM劫持-T1546.003-015.md)；[Windows启动链全景/检测映射.md](../../../../检测响应/持久化与启动链/Windows启动链全景/检测映射.md) 第 2.6 节；Sysmon 模块化配置 [include_com_hijack.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_com_hijack.xml) 与同目录 `include_windows_com_objects.xml`；[T1546.015.yaml](../../../../检测响应/持久化与启动链/AtomicRedTeam/atomics/T1546.015/T1546.015.yaml)（Atomic Red Team，MIT 许可，库内版本取得时上游提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`）。
- **上游原文（库内副本）**：[treatas.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/treatas.md)、[autotreatas.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/autotreatas.md)、[inprocserver32.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/inprocserver32.md)、[clsid-key-hklm.md](../../../../检测响应/持久化与启动链/Windows启动链全景/上游原文/MicrosoftDocs-win32/desktop-src/com/clsid-key-hklm.md)。对应在线文档：[TreatAs](https://learn.microsoft.com/windows/win32/com/treatas)、[InprocServer32](https://learn.microsoft.com/windows/win32/com/inprocserver32)、[CLSID Key](https://learn.microsoft.com/windows/win32/com/clsid-key-hklm)。Microsoft Learn 文档除页面另有说明外采用 CC BY 4.0；本地副本保留原文，修改仅限路径与格式转换。
- **ATT&CK**：[T1546.015 Event Triggered Execution: Component Object Model Hijacking](https://attack.mitre.org/techniques/T1546/015/)，© The MITRE Corporation，CC BY-SA 4.0；库内引用与改写遵守相同许可与署名。
- **版本与取得时间**：Windows 10/11 x64 行为、Windows SDK 10.0.22621 头文件、MSVC 19.3x（VS 2022 x64 工具集）、`ole32.lib`/`advapi32.lib`；库内文档、Sysmon 配置与 ATT&CK 条目的取得日期为 2026-12-23（以仓库提交历史为准）。证据状态：`文档核对`（机制、注册表结构、HRESULT 与事件号来自库内文档与静态源码核对；未在实机编译运行，未采集 Sysmon 或 COM 激活遥测）。

<!-- 旧草稿行保留在注释中（不显示）：`--clean<|place_holder_mm_span_0442|> Together` 不等同于避 defendant...于启，不涉及 HKLM，只读 `--cleanup` 强劲永，不写注册表、不加载 DLL，不`collect...`/噪声：仅作为描述。æng原件库不加载 DLL、不写出 12/13 并不加载 DLL、不加载 DLL、不发起访问 badges。 12 写入与回滚调用 `dll`。不，并发起不产生网络连接。 -->


<div hidden><|place_holder_mm_span_0442|>32.lib advapi32.lib`
