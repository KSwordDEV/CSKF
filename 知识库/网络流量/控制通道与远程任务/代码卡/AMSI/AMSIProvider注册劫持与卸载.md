# AMSI Provider COM 注册劫持与卸载（R-C2X-193）
语言/运行时：C++17（MSVC x64；纯 COM 接口实现，单源双角色编译为进程内 COM DLL 与管理器 EXE） ｜ 平台与架构：Windows 10/11 x64（仅 x64 宿主进程；32 位宿主需另编 x86 DLL 并写 `Wow6432Node`，本卡不覆盖） ｜ 依赖与版本：Windows SDK 10.0.22621（`amsi.h`、`windows.h`、`objbase.h`、`tlhelp32.h`）、MSVC 19.3x（VS 2022 x64 工具集）、`advapi32.lib`、`ole32.lib`、`amsi.dll`（系统自带）；接口定义以构建机本机 `amsi.h` 为准 ｜ 前提与权限：仅已授权隔离靶场/自有测试虚拟机；写 `HKLM` 与 `HKCR`（映射到 `HKLM\SOFTWARE\Classes`）需管理员；自备未签名或自签的 x64 `<PROVIDER_DLL>`；新起脚本宿主触发加载与核对模块 ｜ 动作：自写 x64 COM DLL 经 `DllGetClassObject → IClassFactory::CreateInstance` 返回实现 `IAntimalwareProvider`（`Scan(IAmsiStream*, AMSI_RESULT*)`、`CloseSession`、`DisplayName`）的对象；用 `RegCreateKeyExW` 写 `HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}` 与 `HKCR\CLSID\{<CLSID>}\InprocServer32`（默认值 `<PROVIDER_DLL>`、`ThreadingModel=Both`）；新起脚本宿主运行 `<TEST_SCRIPT>` 触发加载并核对模块列表；卸载时删除注册表项并调用 `regsvr32 /u <PROVIDER_DLL>`；`Scan` 只记录输入流摘要并按 `<AMSI_RESULT>` 返回，不宣称中和 Defender 等并存 provider ｜ 占位符：`<CLSID>`、`<PROVIDER_DLL>`、`<AMSI_RESULT>`、`<TEST_SCRIPT>`、`<LOG_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-193，面向防守方与隔离靶场学习者，演示「AMSI 第三方 Provider 的 COM 注册、加载链与卸载回滚」这一完整机制。AMSI 本身不是独立服务进程，而是由脚本宿主（如 `powershell.exe`、`cscript.exe`）进程内的 `amsi.dll` 枚举注册表 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 下的 CLSID 子键，经标准 COM 激活（`CoCreateInstance` → `LoadLibrary` → `DllGetClassObject` → `IClassFactory::CreateInstance`）把进程内服务器 DLL 映射进宿主进程，再逐个调用各提供程序的 `IAntimalwareProvider::Scan`。本卡用一份 C++17 源文件 `AmsiProvider注册劫持与卸载.cpp` 编译出两个角色：

1. **自备教学 Provider DLL**：`<PROVIDER_DLL>`（默认编译输出名 `amsi_lab_provider.dll`），实现 `IAntimalwareProvider` 与 `IMarshal`（委托给系统自由线程封送器），导出 `DllGetClassObject`、`DllCanUnloadNow`、`DllRegisterServer`、`DllUnregisterServer` 四个标准 COM 函数。`Scan` 读取 `IAmsiStream` 属性与最多 4 KiB 内容预览，把会话、应用名、内容名、字节数和前 16 字节十六进制摘要按 D02 JSON Lines 追加到 `<LOG_FILE>`，随后把 `*result` 设为 `<AMSI_RESULT>`（默认 `AMSI_RESULT_NOT_DETECTED`，即值 1）并返回 `S_OK`。它不判断恶意，也不修改 `amsi.dll`、其他 provider 注册项或 Defender 任何组件。
2. **注册与核对管理器 EXE**：`amsi_lab_mgr.exe`，提供 `--register`（直接用 `RegCreateKeyExW`/`RegSetValueExW` 写 `HKLM` 与 `HKCR` 键并备份原值）、`--verify-load`（设置子进程环境变量、新起脚本宿主运行 `<TEST_SCRIPT>`，用 `CreateToolhelp32Snapshot` 核对 `<PROVIDER_DLL>` 模块列表与 `amsi.dll` 加载情况）、`--unregister`（调用 `System32\regsvr32.exe /u /s` 并显式 `RegDeleteTreeW` 删除两处键树）、`--write-test-script`（生成无害触发脚本）与默认的 `--selftest`（只读权限、PE 位数、注册表现状与进程内 COM 激活自检，不写注册表、不起子进程）。

边界限定如下：

- **只在隔离靶场使用**。所有路径、CLSID、日志时间与文件名均为隔离靶场示例值，不指向真实杀软 CLSID，不写真实域名、公网 IP、凭据、令牌或密钥。`<CLSID>` 默认 `{7B6C3E90-4F21-4A8D-9C55-2D1E8A90F3B7}` 是本卡自选的虚构靶场 GUID，与任何真实安全产品无关；若靶场已有该键指向其他 DLL，默认拒绝覆盖。
- **只演示 provider 加载链，不宣称中和 Defender 等并存 provider**。`amsi.dll` 维护的是一个 provider 链；本 provider 返回 `AMSI_RESULT_NOT_DETECTED` 的语义是「本提供程序未检出，请继续让其他提供程序扫描」（上游 `AmsiProvider.cpp:187-188` 注释明确此意）。Defender 的 `MpOav.dll` 等已安装 provider 仍在链上，对已知恶意样本仍可能返回 `AMSI_RESULT_DETECTED` 并阻断。上游 README 提到「临时改名其他 provider 键以优先观察示例输出」，本卡**不采用、不执行**该改名步骤。
- **不替代攻击指南，不改系统安全开关**。本卡不改 `FeatureBits` 签名检查值、不关篡改防护、不关 4104 脚本块日志、不做 `amsi.dll`/`AmsiScanBuffer` 内存补丁。`FeatureBits`（Windows 10 1903+）默认 `0x1`（关闭提供程序 Authenticode 检查），因此自备未签名或自签 DLL 在默认配置下可被加载；若靶场启用 `0x2`，未签名或不符合 `/kp` 交叉签名要求的自签 DLL 可能被拒载，具体以 `Microsoft-Windows-CodeIntegrity/Verbose` 的 3040/3041 事件核对。
- 配置注入、JSON Lines 日志、退出码 0–4 与错误短码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元分段与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节；写法与详尽注释按 [写作规范](../../../../../项目文档/写作规范.md)。机制与检测对照库内 [机制与源码拆解](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)、[检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 与 [上游示例拆解注释](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/拆解注释/Windows-classic-samples-AmsiProvider注释.md)。
- 证据状态：**文档核对**。本卡源码与流程按库内归档的官方 `Windows-classic-samples` `AmsiProvider` 源码（commit `434f6002bdf9cf9829406c3ff2b33387982d6168`）、`sdk-api` AMSI 文档与 `amsi.h` 公开接口约定静态核对编写，**未在本机编译、未写 HKLM、未运行脚本宿主、未采集实机 Sysmon/4688/CodeIntegrity 事件**，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **调用链与两步注册缺一不可**。调用顺序为：宿主脚本引擎触发 `AmsiInitialize`/`AmsiOpenSession`/`AmsiScanBuffer` → `amsi.dll` 枚举 `HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}` → 对每个子键名 CLSID 执行 `CoCreateInstance(rclsid, ..., IID_IAntimalwareProvider, ...)` → COM 查 `HKCR\CLSID\{<CLSID>}\InprocServer32`（默认值 `<PROVIDER_DLL>`、`ThreadingModel=Both`）→ 在宿主进程内 `LoadLibraryW` 加载该 DLL → `GetProcAddress("DllGetClassObject")` → `DllGetClassObject` 校验 `rclsid` 并创建 `IClassFactory` → `IClassFactory::CreateInstance` 返回 `IAntimalwareProvider` → 调用 `DisplayName`/`Scan`/`CloseSession`，宿主进程退出或卸载时 `Release` 并在引用计数归零后由 `amsi.dll` 调 `FreeLibrary`。只写 `Providers\{CLSID}` 而漏写 `InprocServer32`，`CoCreateInstance` 返回 `REGDB_E_CLASSNOTREG`（`0x80040154`）；只写 COM 注册而漏写 `Providers` 键，`amsi.dll` 根本不会枚举它。
2. **`HKCR` 与 `HKLM\SOFTWARE\Classes` 的关系及键路径大小写**。`HKEY_CLASSES_ROOT`（`HKCR`）是 `HKLM\SOFTWARE\Classes` 与 `HKCU\Software\Classes` 的合并视图；在已提升管理员令牌下用 `RegCreateKeyExW(HKEY_CLASSES_ROOT, L"CLSID\\{...}\\InprocServer32", ...)` 写入，实际落在 `HKLM\SOFTWARE\Classes\CLSID\{...}`。Sysmon 12/13 的 `TargetObject` 常显示为 `HKLM\SOFTWARE\Classes\CLSID\...` 或规范化后的 `HKCR\CLSID\...`，两种写法在规则中都应覆盖。`InprocServer32` 与上游 `InProcServer32` 在 Windows 注册表中不区分大小写，属同一个键；上游示例用 `HKLM\Software\Classes\CLSID\...`，本卡按需求行字面用 `HKCR` 句柄加 `CLSID\...` 子路径，效果等价。
3. **64 位注册表视图、位数匹配与 `Wow6432Node`**。x64 进程默认访问 64 位注册表视图，本卡代码对 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 显式加 `KEY_WOW64_64KEY` 标志固定 64 位视图。上游 README 指出 provider 是进程内服务器，32 位宿主读 `HKLM\SOFTWARE\Wow6432Node\Microsoft\AMSI\Providers` 与 32 位 `HKCR\CLSID` 视图。因此本卡 x64 DLL 只会被 x64 `powershell.exe`/`cscript.exe` 加载；从 `SysWOW64` 启动的 32 位 `powershell.exe`/`cscript.exe` 看不到本卡的 64 位注册项。若把 x86 或损坏 DLL 的路径写进 64 位 `InprocServer32`，COM 激活或 `LoadLibrary` 会失败：常见返回码为 `0x8007000E`（`E_OUTOFMEMORY`/Win32 `ERROR_NOT_ENOUGH_MEMORY` 在 COM 激活中的映射表现之一，写卡按需求行与 HRESULT 语义记录，具体映射随 `amsi.dll`/COM 实现版本而异）、`0x800700C1`（`HRESULT_FROM_WIN32(ERROR_BAD_EXE_FORMAT)`，不是有效的 Win32 应用程序）或底层加载器 `NTSTATUS` `0xC000007B`（`STATUS_INVALID_IMAGE_FORMAT`，即 `BAD_IMAGE` 类映像格式错误）。本卡在 `--register` 前先用 PE 头校验 `<PROVIDER_DLL>` 的 `Machine == 0x8664`，把位数不符挡在写注册表之前。
4. **`amsi.h` 接口签名、vtable 顺序与 `<amsi.h>` 版本**。`IAntimalwareProvider` 继承 `IUnknown`，按 `amsi.h` 声明顺序排列虚表槽位：先 `QueryInterface`/`AddRef`/`Release`，再 `Scan(IAmsiStream*, AMSI_RESULT*)`、`CloseSession(ULONGLONG)`、`DisplayName(LPWSTR*)`。本卡手写纯 C++ 类并按该顺序声明，禁止重排；编译前用本机 Windows SDK `amsi.h` 核对（不手写接口 UUID，统一用 `__uuidof(IAntimalwareProvider)` 取头文件值）。`DisplayName` 的官方示例用 `const_cast<LPWSTR>` 返回字符串字面量，但常见调用方会对返回指针调 `CoTaskMemFree`；本卡改用 `CoTaskMemAlloc` 分配并复制字符串，调用方无论释放与否都安全（本卡自检测试在读取后负责 `CoTaskMemFree`）。provider 不需要链接 `amsi.lib`——它只实现接口、不调用 `AmsiInitialize`。
5. **`ThreadingModel=Both` 与跨线程封送**。`amsi.dll` 可能从不同线程调用 `Scan`，上游示例继承 `FtmBase`（自由线程封送器）。本卡为免依赖 WRL 工程头，手工向 `CoCreateFreeThreadedMarshaler` 取得系统 FTM 封送器并委托 `IMarshal` 查询接口，等价支撑 `Both` 线程模型。`DllMain` 只做 `DisableThreadLibraryCalls` 与保存 `g_hModule`：绝不在 loader lock 内写注册表、读配置或调用 COM，否则容易死锁。DLL 内写 `<LOG_FILE>` 使用互斥锁和 `FILE_APPEND_DATA` 打开后写文件尾，写失败只丢弃本条日志，绝不让 `Scan` 因日志 I/O 失败而返回失败 HRESULT。
6. **`<AMSI_RESULT>` 语义与返回码约束**。`AMSI_RESULT` 枚举中 `AMSI_RESULT_CLEAN=0`（已知良好）、`AMSI_RESULT_NOT_DETECTED=1`（未检出，未来定义更新可能改变）、`AMSI_RESULT_DETECTED=32768`（检出应阻断），介于 `AMSI_RESULT_BLOCKED_BY_ADMIN_START` 与 `AMSI_RESULT_BLOCKED_BY_ADMIN_END` 之间为管理员策略阻断，1–32767 为提供程序自定义风险估值，≥32768 被 `AmsiResultIsMalware` 判为恶意。本卡把 `<AMSI_RESULT>` 限制为 `AMSI_RESULT_NOT_DETECTED`（默认）或 `AMSI_RESULT_CLEAN`（及数值 `"1"`/`"0"`），拒绝任何阻断/检出值，确保教学 provider 自身不会阻断脚本。即便 `stream->Read` 或属性读取失败，`Scan` 也只记录错误摘要并仍返回 `S_OK` + `<AMSI_RESULT>`（与上游示例 `break` 后仍返回 `NOT_DETECTED` 的行为一致）。
7. **DLL 内 `<CLSID>`、`<AMSI_RESULT>`、`<LOG_FILE>` 的取值来源**。`DllGetClassObject` 必须把传入 `rclsid` 与编译进 DLL 的 `CSKF_CLSID_DEFAULT` 比较，因此**管理器注册的 `<CLSID>` 必须与编译 DLL 时的 `<CLSID>` 一致**（默认都是 `{7B6C3E90-4F21-4A8D-9C55-2D1E8A90F3B7}`）；要换 `<CLSID>` 请用相同 `/DCSKF_CLSID_DEFAULT` 重新编译 DLL。`regsvr32` 调 `DllRegisterServer` 时以 DLL 自身模块路径（`GetModuleFileNameW(g_hModule)`）作为 `InprocServer32` 默认值，并允许用进程环境变量 `CSKF_CLSID` 临时覆盖 `<CLSID>`。宿主进程里的 `Scan` 不依赖当前工作目录下的 JSON（宿主 CWD 不固定），而是从继承的环境变量 `CSKF_LOG_FILE`、`CSKF_AMSI_RESULT` 读取（未设置回退编译默认宏）；管理器在 `CreateProcessW` 前临时设置这两个环境变量，创建后立即恢复原环境，利用子进程环境块拷贝完成注入。
8. **配置/枚举缓存导致需重启宿主**。`amsi.dll` 在进程内完成初始化（`AmsiInitialize`/首次扫描）后会缓存 provider 枚举结果与已激活的 COM 对象指针。因此注册或改注册后，**必须新起脚本宿主进程**才会重新读取 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 并加载新 DLL；卸载或删除注册表后，**已运行的宿主进程仍保留着映射的 DLL 和旧 provider 对象**，继续按旧列表调用 `Scan`，直到该宿主进程退出（对长期驻留、已初始化过 AMSI 的宿主，如长期未关的 Office 或后台进程，可能需要重启该进程甚至注销/重启系统才能让旧 provider 完全卸载）。在 DLL 仍被运行中宿主映射时直接删除 DLL 文件会遇到文件占用（共享冲突），正确顺序是先清注册表与 `regsvr32 /u`，再退出相关脚本宿主，最后删文件。验证加载时管理器在新宿主短暂驻留窗口内（测试脚本末尾 `Start-Sleep`/`WScript.Sleep` 保持进程存活）轮询 `Module32FirstW/Module32NextW` 核对模块路径，而不是等宿主退出后再查空句柄。

## 配置、占位符与日志

本卡用到 4 个清单行自定义占位符（`<CLSID>`、`<PROVIDER_DLL>`、`<AMSI_RESULT>`、`<TEST_SCRIPT>`，按 D02 命名与四层注入规则在卡内声明；跨卡复用前应先登记 D02 第 2 节并同步 D18 术语表）和 3 个 D02 第 2 节已有占位符（`<LOG_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`）。不引入 `<TARGET_PID>`（本卡只新起自有脚本宿主）、`<REG_PATH>`（注册表路径由 `<CLSID>` 按固定规则拼接）等其他占位符。

| 占位符 | 来源与类型/默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<CLSID>` | 本卡声明；string，默认 `{7B6C3E90-4F21-4A8D-9C55-2D1E8A90F3B7}`；接受带花括号 `{...}` 或 36 字符连字符形式，规范化大写 `{...}` | `clsid` | `CSKF_CLSID` | `CSKF_CLSID_DEFAULT` | `--clsid` | `Providers` 子键名与 `HKCR\CLSID\` 子键名；DLL 内 `DllGetClassObject` 用编译宏值比对 `rclsid`，改动需同步重编 DLL；不得填真实安全产品 CLSID |
| `<PROVIDER_DLL>` | 本卡声明；path，默认 `C:\lab\amsi\amsi_lab_provider.dll`；解析全路径后 ≤260 字符，须为存在的 x64 PE32+ DLL | `provider_dll` | `CSKF_PROVIDER_DLL` | `CSKF_PROVIDER_DLL_DEFAULT` | `--provider-dll` | 写入 `InprocServer32` 默认值（`REG_SZ`）；自备未签名或自签 DLL；`DllRegisterServer` 自动用 DLL 自身实际路径 |
| `<AMSI_RESULT>` | 本卡声明；string，默认 `AMSI_RESULT_NOT_DETECTED`；仅允许 `AMSI_RESULT_NOT_DETECTED`/`1` 或 `AMSI_RESULT_CLEAN`/`0` | `amsi_result` | `CSKF_AMSI_RESULT` | `CSKF_AMSI_RESULT_DEFAULT` | `--amsi-result` | `Scan` 写入 `*result` 的值；只允许非阻断语义，检出值（≥32768）与管理员策略阻断区间拒绝（退出 1 `E_ARG`） |
| `<TEST_SCRIPT>` | 本卡声明；path，默认 `C:\lab\amsi\lab_trigger.ps1`；解析全路径后 ≤260 字符；`.ps1` 供 `powershell`，`.vbs` 供 `cscript` | `test_script` | `CSKF_TEST_SCRIPT` | `CSKF_TEST_SCRIPT_DEFAULT` | `--test-script` | 新起脚本宿主执行的自有测试脚本；`--write-test-script` 生成含 `Write-Output`/回显与约 4 秒驻留的无害脚本；文件不存在时 `--verify-load` 退出 1 |
| `<LOG_FILE>` | D02 2.4；path，默认 `C:\lab\amsi\provider_scans.jsonl`（本卡把 D02 默认 `./cskf.jsonl` 在本卡内收敛到靶场目录默认值） | `log_file` | `CSKF_LOG_FILE` | `CSKF_LOG_FILE_DEFAULT` | `--log-file` | 提供程序 `Scan`/`CloseSession` 在宿主进程内追加写入的 UTF-8 JSON Lines 文件；管理器自身日志写 `stderr`，由调用方按需重定向；测试后删除，不提交入库 |
| `<CONFIG_FILE>` | D02 2.4；path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > `CSKF_CONFIG_DEFAULT`；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置文件，≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键；只在管理器进程读取，宿主内 DLL 不读该文件 |
| `<LOG_LEVEL>` | D02 2.4；enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | 管理器 `stderr` 日志级别过滤阈值（宿主内 provider 日志为审计证据，不受阈值过滤） |

合并顺序：命令行 > `CSKF_*` 环境变量（非空才生效）> JSON 字段 > 编译期默认宏。错误分类遵循 D02 第 3.2、5 节：默认配置不存在跳过文件层并记 WARN；显式 `--config`/`CSKF_CONFIG` 文件不存在、格式非法参数（坏 CLSID、路径超 260 字符、`<AMSI_RESULT>` 非允许值、`log_level` 非枚举、路径对应文件不存在）退出 1（`E_ARG`/`E_NOT_FOUND`）；JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件或超 1 MiB 退出 3（`E_JSON`），JSON 已知字段值类型非字符串退出 3（`E_VERIFY`）；写注册表、调 `regsvr32` 或起子进程返回 `ERROR_ACCESS_DENIED` 退出 4（`E_PERM`）；已存在指向其他 DLL 的同名 CLSID 且未加 `--force`、PE 位数不符、注册后新宿主模块列表未出现 `<PROVIDER_DLL>` 退出 3（`E_VERIFY`）；子进程等待超时或 `regsvr32` 进程级失败退出 2（`E_TIMEOUT`/`E_INTERNAL`）。

本卡专有命令行参数：`--selftest`（默认模式，只读自检）、`--register`、`--unregister`、`--verify-load`、`--write-test-script`、`--host <powershell|cscript>`（默认 `powershell`，对应 `.ps1`/`.vbs`）、`--timeout-ms <ms>`（1000–120000，默认 20000，宿主加载等待超时）、`--force`（显式允许覆盖已存在的同名 CLSID 旧值或重写已存在的测试脚本）、`--help`。各模式互斥；不带模式参数直接运行等价于 `--selftest`，避免误写注册表。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验）：

```json
{
  "clsid": "{7B6C3E90-4F21-4A8D-9C55-2D1E8A90F3B7}",
  "provider_dll": "C:\\lab\\amsi\\amsi_lab_provider.dll",
  "amsi_result": "AMSI_RESULT_NOT_DETECTED",
  "test_script": "C:\\lab\\amsi\\lab_trigger.ps1",
  "log_file": "C:\\lab\\amsi\\provider_scans.jsonl",
  "log_level": "INFO"
}
```
条件：仅在已授权隔离靶场临时目录使用；`<PROVIDER_DLL>`、`<TEST_SCRIPT>` 父目录与 `<LOG_FILE>` 父目录先建好并允许当前管理员写入；不含真实令牌、凭据与主机信息，测试后删除，不提交入库。JSON 不支持注释与尾随逗号。
检测/噪声：读取配置本身只产生文件读（若在 Sysmon 11 配置覆盖或 EDR 文件审计下可见），不改注册表；`config.loaded` 只记录 CLSID、日志文件路径、日志级别与模式名，不打印完整 JSON 原文。

管理器日志输出到 `stderr`，按 D02 第 4 节写 JSON Lines 固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `amsiprovider`）、`event`、`session_id`（管理器恒 `""`）、`task_id`（恒 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符，转义引号与反斜杠），可选 `err`、`bytes`。宿主内 provider 的审计记录写入 `<LOG_FILE>`（同为 UTF-8 无 BOM JSON Lines），`session_id` 填 16 位小写十六进制的 AMSI `ULONGLONG` 会话号（符合 D02 `session_id` 正则），事件名为 `provider.scan`、`provider.close_session`，`msg` 含 `app_name`、`content_name`、`content_size`、已读字节数与前 16 字节十六进制预览，不写脚本全文（D02 4.3 脱敏规则）。管理器事件名：`config.load`、`config.loaded`、`fatal`、`reg.precheck`、`reg.key_written`、`reg.rollback`、`reg.registered`、`reg.delete`、`regsvr32.run`、`regsvr32.done`、`host.spawned`、`host.modules`、`load.verified`、`selftest.begin`、`selftest.ok`、`script.written`。

一条虚构的成功注册与加载流程日志示例（时间戳为示意值，不是实测输出；前 4 行为管理器 `stderr`，第 5 行为 `<LOG_FILE>` 内一条 `Scan` 记录）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"amsiprovider","event":"reg.key_written","session_id":"","task_id":"","rc":0,"msg":"registry key written: hive=HKLM scope=amsi_providers disposition=created"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"amsiprovider","event":"reg.registered","session_id":"","task_id":"","rc":0,"msg":"registration completed for CLSID {7B6C3E90-4F21-4A8D-9C55-2D1E8A90F3B7}"}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"amsiprovider","event":"host.spawned","session_id":"","task_id":"","rc":0,"msg":"fresh script host started for load verification: host=powershell"}
{"ts":"2026-12-23T08:00:02.400Z","level":"INFO","component":"amsiprovider","event":"load.verified","session_id":"","task_id":"","rc":0,"msg":"provider DLL found in fresh host module list; amsi.dll loaded=true","bytes":0}
{"ts":"2026-12-23T08:00:01.510Z","level":"INFO","component":"amsiprovider","event":"provider.scan","session_id":"0000000000000001","task_id":"","rc":0,"msg":"Scan stream app_name=Windows PowerShell content_name=Script content_size=88 preview_hex=57454c434f4d452043534b4620","bytes":88}
```
条件：仅在已授权隔离靶场运行并完成后清理时产生；`stderr` 由调用方重定向到仅当前用户可读的临时文件，`msg` 中的路径与名称长度受限且经 JSON 转义；可用 `jq -c .` 逐行校验。
检测/噪声：这些 JSONL 是本程序自产日志，不是 Windows 或 AMSI 原生遥测。防守方不能只依赖 provider 自记日志判断加载（provider 可静默失效）；应以 Sysmon 12/13、Security 4688/4657、Sysmon 7、4104 与 CodeIntegrity 3040/3041 为准。示例中 `bytes:88` 等数值仅作字段格式示意。

| 退出码 | 短码 | 触发场景（本卡管理器实际返回；DLL 内 `DllRegisterServer` 失败另返回 `HRESULT_FROM_WIN32`，如 0x80070005） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；默认/`--selftest` 只读自检通过；`--write-test-script` 成功；`--register` 两处键写入与回读核对成功；`--verify-load` 新宿主模块列表找到 `<PROVIDER_DLL>` 且宿主正常退出；`--unregister` 删除键与 `regsvr32 /u` 完成并核对键已不存在 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、互斥模式同用；`<CLSID>` 非合法 GUID；路径解析失败或超 260 字符；`<AMSI_RESULT>` 非 `NOT_DETECTED`/`CLEAN`（或 `"1"`/`"0"`）；`--log-level`/`--host`/`--timeout-ms` 越界或非法；`--write-test-script` 扩展名非 `.ps1`/`.vbs`；`--verify-load` 脚本扩展名与 `--host` 不符或 `<TEST_SCRIPT>` 不存在；`<PROVIDER_DLL>` 文件不存在（`E_NOT_FOUND`）；显式 `--config` 不存在 |
| 2 | `E_INTERNAL` / `E_TIMEOUT` | 宿主或 `regsvr32` 的 `CreateProcessW` 非权限失败、进程等待/句柄 API 失败；宿主模块核对后未在期限内自行退出（终止本次自建子进程后报 `E_TIMEOUT`）或 `regsvr32` 30 秒超时（`E_TIMEOUT`）；配置文件读取非权限 I/O 失败或测试脚本 `WriteFile` 不完整；`wmain` 兜底 `std::exception` 或未知异常 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 已知字段类型非字符串、`<PROVIDER_DLL>` 非 x64 PE32+、目标 CLSID 已指向其他 DLL 且未给 `--force`、`--write-test-script` 目标已存在且未加 `--force`、`--verify-load` 新宿主模块列表未出现 `<PROVIDER_DLL>`、卸载后两键仍有残留、自检 `LoadLibraryExW`/`DllGetClassObject`/`CreateInstance`/`DisplayName` 失败（`E_VERIFY`） |
| 4 | `E_PERM` | `RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteTreeW`、`CreateProcessW`（起宿主或 `regsvr32`）或 `RegOpenKeyExW`/`RegDeleteTreeW` 返回 `ERROR_ACCESS_DENIED`（5）或 `ERROR_PRIVILEGE_NOT_HELD`；配置文件读取权限被拒；非提升管理员预检未通过（对应 `HRESULT_FROM_WIN32(5)=0x80070005`） |

构建：在 VS 2022 x64 Native Tools Command Prompt（MSVC 19.3x、Windows SDK 10.0.22621）下用同一源文件分别编译 DLL 与管理器 EXE（`cl /nologo /EHsc /std:c++17 /utf-8 /W3 /LD /DCSKF_AMSI_BUILD_DLL "AmsiProvider注册劫持与卸载.cpp" /Fe:amsi_lab_provider.dll /link advapi32.lib ole32.lib && cl /nologo /EHsc /std:c++17 /utf-8 /W3 "AmsiProvider注册劫持与卸载.cpp" /Fe:amsi_lab_mgr.exe /link advapi32.lib ole32.lib`；如需改 DLL 编译 CLSID，在两个 `cl` 上加 `/DCSKF_CLSID_DEFAULT=\"{你的GUID}\"`；产物不提交，`regsvr32` 注册或卸载命令示例：`regsvr32.exe <PROVIDER_DLL>` / `regsvr32.exe /u <PROVIDER_DLL>`）。

校验：先 `jq -e . cskf.json >/dev/null` 校验 JSON，再在隔离靶场执行 `amsi_lab_mgr.exe --selftest --config cskf.json`（只读核对权限、`<PROVIDER_DLL>` 存在性与 x64 PE 头、注册表现状，并在管理器本进程内走一次 `DllGetClassObject → IClassFactory::CreateInstance → DisplayName` 后释放；期望退出码 0、`stdout` 末行 `selftest ok`；`--register`/`--verify-load`/`--unregister` 属靶场变更步骤，非只读校验）。

## 代码单元

源码按职责分为 14 段，下方每段依次给出解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行的 `// AmsiProvider注册劫持与卸载.cpp 第 n/14 段：...` 标注注释）即得单文件 `AmsiProvider注册劫持与卸载.cpp`，可直接由上述 `构建：` 两条 `cl` 命令分别编为 `<PROVIDER_DLL>` 和管理器 `amsi_lab_mgr.exe`。第 1–7 段为 COM 提供程序本体与自注册导出（编入 DLL 与管理器双方，管理器只复用其中的注册写键函数），第 8–14 段为管理器配置合并、注册/卸载、新宿主模块核对与只读自检入口（`wmain` 由 `CSKF_AMSI_BUILD_DLL` 宏隔离，不进入 DLL）。

### 1. 文件头、编译开关、默认宏与全局状态

本段给出 `AmsiProvider注册劫持与卸载.cpp` 的平台宏、头文件与 7 个 D02 风格编译期默认宏（若构建命令未用 `/D` 传入则在此定义靶场默认值），并用 `static_assert` 锁定 64 位编译。`CardError` 统一携带 D02 退出码、短码与错误详情，供管理器 `wmain` 捕获输出 `fatal` 日志；`g_hModule`、`g_objCount`、`g_factoryLocks` 供 COM 导出判断卸载时机。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 1/14 段：文件头、编译开关、默认宏与全局状态
// AMSI Provider COM 注册与卸载教学单元 —— R-C2X-193（仅隔离靶场）
// 角色 A（/DCSKF_AMSI_BUILD_DLL）：进程内 AMSI Provider COM DLL，导出四个标准 COM 函数。
// 角色 B（默认）：注册/核对/卸载/自检管理器 EXE（wmain）。单源拼接后分别用 /LD 与普通 cl 编译。
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10 目标平台宏
#endif
#include <windows.h>
#include <objbase.h>      // CoTaskMemAlloc/CoTaskMemFree、CoCreateFreeThreadedMarshaler、CoInitializeEx
#include <amsi.h>         // 接口与枚举以构建机本机 Windows SDK amsi.h 为准（IAntimalwareProvider/IAmsiStream）
#include <tlhelp32.h>     // CreateToolhelp32Snapshot / Module32FirstW / Module32NextW
#include <algorithm>
#include <cctype>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <cwchar>
#include <exception>
#include <mutex>
#include <new>
#include <string>
#include <utility>
#include <vector>
// 强制 x64 编译：x64 Provider 只能服务 x64 脚本宿主进程。
static_assert(sizeof(void*) == 8, "This lab AMSI provider card requires MSVC x64 build");
// 四层配置中的第 4 层：编译期默认宏（全部为隔离靶场示例值，不是真实杀软 CLSID 或生产路径）。
#ifndef CSKF_CLSID_DEFAULT
#define CSKF_CLSID_DEFAULT "{7B6C3E90-4F21-4A8D-9C55-2D1E8A90F3B7}"
#endif
#ifndef CSKF_PROVIDER_DLL_DEFAULT
#define CSKF_PROVIDER_DLL_DEFAULT "C:\\lab\\amsi\\amsi_lab_provider.dll"
#endif
#ifndef CSKF_AMSI_RESULT_DEFAULT
#define CSKF_AMSI_RESULT_DEFAULT "AMSI_RESULT_NOT_DETECTED"
#endif
#ifndef CSKF_TEST_SCRIPT_DEFAULT
#define CSKF_TEST_SCRIPT_DEFAULT "C:\\lab\\amsi\\lab_trigger.ps1"
#endif
#ifndef CSKF_LOG_FILE_DEFAULT
#define CSKF_LOG_FILE_DEFAULT "C:\\lab\\amsi\\provider_scans.jsonl"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif
// 配置与扫描预览上限：JSON 配置 ≤1 MiB（D02 2.4）；路径 ≤MAX_PATH（兼容传统 Win32/COM 读取路径）；
// Scan 最多读取 4 KiB 预览用于统计与哈希，日志只写前 16 字节 hex，绝不记录完整脚本内容（D02 4.3）。
constexpr size_t kMaxConfigBytes = 1048576;
constexpr size_t kMaxPathChars = MAX_PATH;
constexpr ULONGLONG kScanReadCap = 4096;
constexpr size_t kPreviewBytes = 16;
// 注册在 Providers 键与 CLSID 默认值中的可读名称，只作靶场标识。
constexpr wchar_t kProviderDisplayName[] = L"CSKF Lab AMSI Provider";
constexpr wchar_t kThreadingModelBoth[] = L"Both";
// COM 生命周期全局计数：g_hModule 供 DllRegisterServer 取自身路径；g_objCount 为活跃对象数；
// g_factoryLocks 记录 IClassFactory 实例引用合计与 LockServer 计数，供 DllCanUnloadNow 判断。
HMODULE g_hModule = nullptr;
LONG g_objCount = 0;
LONG g_factoryLocks = 0;
// 管理器 stderr 日志级别阈值：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR。
int g_logLevel = 1;
std::mutex g_fileLogMutex;
// CardError：受控异常；code 取 D02 退出码 0–4，shortCode 为 E_* 短码，detail 仅写简短原因（不含凭据/全文载荷）。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
    const char* what() const noexcept override { return detail.c_str(); }
};
// FieldIndex：6 个进 JSON 的配置字段统一下标，命令行/环境变量/JSON/宏四层合并表驱动复用。
enum FieldIndex { F_CLSID = 0, F_DLL, F_RESULT, F_SCRIPT, F_LOG, F_LEVEL, F_COUNT };
struct FieldSpec { const char* jsonKey; const wchar_t* envName; const char* macroDefault; };
static const FieldSpec kFieldSpecs[F_COUNT] = {
    {"clsid", L"CSKF_CLSID", CSKF_CLSID_DEFAULT},
    {"provider_dll", L"CSKF_PROVIDER_DLL", CSKF_PROVIDER_DLL_DEFAULT},
    {"amsi_result", L"CSKF_AMSI_RESULT", CSKF_AMSI_RESULT_DEFAULT},
    {"test_script", L"CSKF_TEST_SCRIPT", CSKF_TEST_SCRIPT_DEFAULT},
    {"log_file", L"CSKF_LOG_FILE", CSKF_LOG_FILE_DEFAULT},
    {"log_level", L"CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT},
};
```
条件：见卡头前提；本段另需 `<amsi.h>` 位于 Windows SDK Include 路径下（SDK 10.0.22621 自带），以 MSVC x64 目标编译；DLL 编译加 `/DCSKF_AMSI_BUILD_DLL`。
检测/噪声：本段只有宏、常量与静态存储声明，不产生进程、文件或注册表事件；不链接 `amsi.lib`。

### 2. JSON Lines 构造、日志写出与字符编码辅助

本段实现 JSON 转义、UTF-8 与 UTF-16 互转、RFC 3339 UTC 毫秒时间戳，以及两个日志出口：`emitLog` 输出管理器 `stderr` 的 D02 JSONL；`appendProviderLog` 在宿主进程内向 `<LOG_FILE>` 追加一行 provider 审计 JSONL（互斥保护、打开失败或写失败静默返回，绝不阻断 AMSI 扫描）。`wideToLower` 与 `asciiToWide` 供路径比较与环境变量名转换复用。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 2/14 段：JSON Lines 构造、日志写出与字符编码辅助
// levelOf：把日志级别名映射为 0..3；非法输入返回 -1，由上层按 E_ARG 拒绝。
int levelOf(const char* s) {
    if (!std::strcmp(s, "DEBUG")) return 0;
    if (!std::strcmp(s, "INFO")) return 1;
    if (!std::strcmp(s, "WARN")) return 2;
    if (!std::strcmp(s, "ERROR")) return 3;
    return -1;
}
// jsonEscape：按 RFC 8259 转义 UTF-8 文本中的引号、反斜杠与 C0 控制字符；输出不含首尾引号。
std::string jsonEscape(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}
// wideToUtf8：UTF-16 宽字符串转 UTF-8（供 JSON 字段与注册表回读值写日志）；空输入返回空串。
std::string wideToUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.c_str(), static_cast<int>(w.size()), &out[0], n, nullptr, nullptr);
    return out;
}
// utf8ToWide：UTF-8 转 UTF-16；非法序列返回空串，调用方在配置层已先用 validUtf8 排除非法序列。
std::wstring utf8ToWide(const std::string& s) {
    if (s.empty()) return {};
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), nullptr, 0);
    if (n <= 0) return {};
    std::wstring out(static_cast<size_t>(n), L'\0');
    MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, s.c_str(), static_cast<int>(s.size()), &out[0], n);
    return out;
}
// asciiToWide：纯 ASCII 的 JSON 键名或 CLI 标志转宽字符，供统一字符串比较使用。
std::wstring asciiToWide(const char* s) { std::wstring w; for (const char* p = s; *p; ++p) w += static_cast<wchar_t>(static_cast<unsigned char>(*p)); return w; }
// wideToLower：转小写（仅 ASCII 足够覆盖盘符、扩展名与模块名比较）。
std::wstring wideToLower(std::wstring w) {
    for (auto& ch : w) if (ch >= L'A' && ch <= L'Z') ch = static_cast<wchar_t>(ch - L'A' + L'a');
    return w;
}
// utcNow：生成 YYYY-MM-DDTHH:MM:SS.mmmZ 格式的 UTC 时间戳（D02 4.1 要求带 Z）。
std::string utcNow() {
    long long ms = static_cast<long long>(std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count());
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm utc{}; gmtime_s(&utc, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  utc.tm_year + 1900, utc.tm_mon + 1, utc.tm_mday, utc.tm_hour, utc.tm_min, utc.tm_sec, ms % 1000);
    return b;
}
// buildJsonl：组装一行 D02 固定字段 JSONL（不含末尾换行）；sessionId 非空时须为 16 位小写 hex。
std::string buildJsonl(const char* level, const char* event, int rc, const std::string& sessionId,
                       const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + level +
        "\",\"component\":\"amsiprovider\",\"event\":\"" + event +
        "\",\"session_id\":\"" + sessionId + "\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + jsonEscape(msg.substr(0, 256)) + "\"";
    // 可选字段只在提供时写出，避免 null 占位；err 与 msg 同样截断到 256 字节防超限。
    if (err) line += ",\"err\":\"" + jsonEscape(std::string(err).substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    return line + "}";
}
// emitLog：管理器 stderr 日志；低于 g_logLevel 阈值直接丢弃；stderr 写失败不改程序退出码。
void emitLog(int lvl, const char* levelName, const char* event, int rc,
             const std::string& msg, const char* err = nullptr, long long bytes = -1) {
    if (lvl < g_logLevel) return;
    std::fprintf(stderr, "%s\n", buildJsonl(levelName, event, rc, "", msg, err, bytes).c_str());
    std::fflush(stderr);
}
// winErr：把 Win32 错误码格式化为稳定英文短串，避免 FormatMessage 本地化差异。
std::string winErr(DWORD e) { char b[64]; std::snprintf(b, sizeof(b), "Win32 error %lu", static_cast<unsigned long>(e)); return b; }
// sessionHex16：把 AMSI ULONGLONG 会话号格式化为 16 位小写 hex，恰好符合 D02 session_id 正则。
std::string sessionHex16(ULONGLONG s) { char b[24]; std::snprintf(b, sizeof(b), "%016llx", static_cast<unsigned long long>(s)); return b; }
// appendProviderLog：宿主内 provider 专用追加写日志；输入完整 JSONL 行与日志路径。
// 失败分支：路径为空、CreateFileW 打不开、WriteFile 失败都只返回 false，不向 AMSI 抛异常或改变 Scan 返回码。
// 注意：宿主进程（如 powershell.exe）内不能用 stderr（无控制台或被重定向），故落文件审计。
bool appendProviderLog(const std::string& line, const std::wstring& path) {
    if (path.empty() || path.size() >= kMaxPathChars) return false;
    std::lock_guard<std::mutex> lock(g_fileLogMutex);
    // OPEN_ALWAYS 追加打开，父目录须预先存在（管理器 cskf.json 示例所在目录）；只写文件尾，不覆盖旧记录。
    HANDLE h = CreateFileW(path.c_str(), FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE,
                           nullptr, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    std::string bytes = line + "\n";
    DWORD written = 0;
    BOOL ok = WriteFile(h, bytes.data(), static_cast<DWORD>(bytes.size()), &written, nullptr);
    CloseHandle(h);
    return ok == TRUE && written == static_cast<DWORD>(bytes.size());
}
// envOrDefaultW：读取宽字符环境变量；未设置或空串时回退 fallback（非空才覆盖原则）。
std::wstring envOrDefaultW(const wchar_t* name, const std::wstring& fallback) {
    wchar_t buf[32768]; DWORD n = GetEnvironmentVariableW(name, buf, 32768);
    if (n == 0 || n >= 32768) return fallback;
    return std::wstring(buf, n);
}
```
条件：见卡头前提；本段另需 `stderr` 可写（管理器侧）或 `<LOG_FILE>` 父目录存在且宿主进程对 `<LOG_FILE>` 有写权限（provider 侧，非提升脚本宿主须能写该目录——示例靶场目录 `C:\lab\amsi\` 应预先给普通测试用户写权限，否则非提升 `powershell.exe` 内 `Scan` 日志会静默丢弃而 `Scan` 仍返回 `S_OK`）。
检测/噪声：产生本程序自产 JSONL（`stderr` 或 `<LOG_FILE>` 文件追加写）；`appendProviderLog` 的 `CreateFileW(OPEN_ALWAYS)` 在文件不存在时会创建它，可能触发 Sysmon 11（FileCreate）及后续文件写入审计；日志内容不含脚本全文，只含长度与 16 字节预览。

### 3. CLSID、路径规范化、PE 位数检查与 `<AMSI_RESULT>` 解析

本段提供 GUID 解析与规范化（`IIDFromString` + `StringFromGUID2`）、路径转全路径并限长 260 字符、x64 PE 头只读校验（`Machine == IMAGE_FILE_MACHINE_AMD64` 且 `OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC`），以及把 `<AMSI_RESULT>` 字符串严格解析为非阻断枚举值。所有校验都在写注册表或起进程之前完成。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 3/14 段：CLSID、路径规范化、PE 位数检查与 AMSI_RESULT 解析
// normalizeClsid：返回大写标准花括号形式的 CLSID 文本；非法输入抛 CardError(1,"E_ARG")。
std::wstring normalizeClsid(const std::wstring& raw) {
    GUID g{};
    std::wstring t = raw;
    if (t.size() == 36) t = L"{" + t + L"}";
    if (t.size() != 38 || t.front() != L'{' || t.back() != L'}')
        throw CardError(1, "E_ARG", "CLSID must be 36 hex-with-hyphen chars, optionally braced");
    for (wchar_t ch : t) if (ch == L' ' || ch == L'\t' || ch == L'\r' || ch == L'\n')
        throw CardError(1, "E_ARG", "CLSID contains whitespace");
    if (FAILED(IIDFromString(t.c_str(), &g))) throw CardError(1, "E_ARG", "CLSID hex format invalid");
    wchar_t buf[64]{};
    if (StringFromGUID2(g, buf, 64) == 0) throw CardError(1, "E_ARG", "StringFromGUID2 failed");
    // StringFromGUID2 已输出带大写花括号的标准形式；统一再转大写确保键名规范。
    std::wstring out(buf);
    for (auto& ch : out) if (ch >= L'a' && ch <= L'f') ch = static_cast<wchar_t>(ch - L'a' + L'A');
    return out;
}
// guidFromText：把已规范化的 CLSID 转成 GUID 结构供 __uuidof 之外的运行时 CLSID 比较；调用前须已过 normalizeClsid。
GUID guidFromText(const std::wstring& text) { GUID g{}; IIDFromString(text.c_str(), &g); return g; }
// resolvePathW：用 GetFullPathNameW 解析相对路径为全路径并去除长度 >MAX_PATH 风险；失败或超长抛 E_ARG(1)。
std::wstring resolvePathW(const std::wstring& raw, const char* label) {
    if (raw.empty() || raw.find(L'\0') != std::wstring::npos)
        throw CardError(1, "E_ARG", std::string(label) + " path is empty");
    // 拒绝命令行误粘贴的尖括号占位符原文，防止把 "<PROVIDER_DLL>" 当真实路径写进注册表。
    if (raw.find(L'<') != std::wstring::npos || raw.find(L'>') != std::wstring::npos)
        throw CardError(1, "E_ARG", std::string(label) + " still contains unexpanded placeholder brackets");
    DWORD need = GetFullPathNameW(raw.c_str(), 0, nullptr, nullptr);
    if (need == 0 || need > kMaxPathChars) throw CardError(1, "E_ARG", std::string(label) + " full path missing or > MAX_PATH");
    std::vector<wchar_t> buf(need + 2, L'\0');
    DWORD n = GetFullPathNameW(raw.c_str(), static_cast<DWORD>(buf.size()), buf.data(), nullptr);
    if (n == 0 || n >= kMaxPathChars) throw CardError(1, "E_ARG", std::string(label) + " GetFullPathNameW failed");
    return std::wstring(buf.data(), n);
}
// fileExistsW：只读检查普通文件是否存在（目录不算有效 PE/脚本文件）；不抛异常。
bool fileExistsW(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY) == 0;
}
// isAmd64Pe：只读打开文件并核对 MZ 头、e_lfanew 边界、PE 签名、Machine=0x8664 与 PE32+ OptionalHeader 魔数。
// 输入路径与输出机器类型（如 0x14C 为 x86），成功返回 true；打不开、读失败或非 PE 返回 false。
bool isAmd64Pe(const std::wstring& path, USHORT& machineOut) {
    machineOut = 0;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return false;
    IMAGE_DOS_HEADER dos{}; DWORD got = 0;
    bool ok = ReadFile(h, &dos, sizeof(dos), &got, nullptr) && got == sizeof(dos) &&
              dos.e_magic == IMAGE_DOS_SIGNATURE && dos.e_lfanew > 0 && dos.e_lfanew < 16 * 1024 * 1024;
    IMAGE_NT_HEADERS64 nt{};
    if (ok) {
        // SetFilePointer 用 LONGLONG 偏移跳到 NT 头；读取完整 IMAGE_NT_HEADERS64 一次核对两个签名与机器类型。
        LARGE_INTEGER off{}; off.QuadPart = dos.e_lfanew;
        ok = SetFilePointerEx(h, off, nullptr, FILE_BEGIN) &&
             ReadFile(h, &nt, sizeof(nt), &got, nullptr) && got == sizeof(nt) &&
             nt.Signature == IMAGE_NT_SIGNATURE && nt.OptionalHeader.Magic == IMAGE_NT_OPTIONAL_HDR64_MAGIC;
    }
    if (ok) machineOut = nt.FileHeader.Machine;
    CloseHandle(h);
    return ok && machineOut == IMAGE_FILE_MACHINE_AMD64;
}
// parseAmsiResult：把 <AMSI_RESULT> 字符串解析为 AMSI_RESULT 整数值；只允许 CLEAN(0) 与 NOT_DETECTED(1)。
// 失败分支：其他枚举名、检出值或管理员阻断区间一律抛 CardError(1,"E_ARG")，保证教学 provider 不阻断脚本。
AMSI_RESULT parseAmsiResult(const std::wstring& raw) {
    std::wstring s = raw;
    for (auto& ch : s) if (ch >= L'a' && ch <= L'z') ch = static_cast<wchar_t>(ch - L'a' + L'A');
    if (s == L"AMSI_RESULT_NOT_DETECTED" || s == L"NOT_DETECTED" || s == L"1")
        return AMSI_RESULT_NOT_DETECTED;
    if (s == L"AMSI_RESULT_CLEAN" || s == L"CLEAN" || s == L"0")
        return AMSI_RESULT_CLEAN;
    throw CardError(1, "E_ARG", "amsi_result must be AMSI_RESULT_NOT_DETECTED (1) or AMSI_RESULT_CLEAN (0)");
}
```
条件：见卡头前提；`isAmd64Pe` 只读文件字节，不执行 DLL 代码；`resolvePathW` 依赖当前工作目录解析相对路径（注册表写入前应传绝对路径以避免宿主/服务 CWD 差异）。
检测/噪声：`fileExistsW`/`isAmd64Pe` 产生文件属性查询与只读打开（EDR 可见文件读，Sysmon 默认不对纯读产生 FileCreate）；`normalizeClsid` 与 `parseAmsiResult` 纯内存操作，失败时不做任何注册表改动。

### 4. IAmsiStream 属性读取、内容预览与 FNV-1a 摘要

本段封装 `IAmsiStream::GetAttribute` 的定长属性读取与两段式变长字符串读取（先 `dataSize=0` 探长度处理 `E_NOT_SUFFICIENT_BUFFER`，再分配读取），并实现有上限的分块 `Read` 预览与 FNV-1a 摘要。所有读取失败都只记录为部分读取或空值，由 `Scan` 汇总后按 `<AMSI_RESULT>` 正常返回。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 4/14 段：IAmsiStream 属性读取、内容预览与摘要
// readFixedAttr：读取 CONTENT_SIZE/SESSION 等定长属性；stream 为空或 GetAttribute 失败返回 T 的零值。
// 输入：stream、attribute 枚举（amsi.h）；输出：out 引用写入读取值，成功返回 true。
template <typename T>
bool readFixedAttr(IAmsiStream* stream, AMSI_ATTRIBUTE attribute, T& out) {
    out = T{};
    if (!stream) return false;
    ULONG actual = 0;
    // GetAttribute 第 3/4 参为接收缓冲与实收字节数；必须核对 actual == sizeof(T) 防半写入。
    HRESULT hr = stream->GetAttribute(attribute, static_cast<ULONG>(sizeof(T)),
                                      reinterpret_cast<PBYTE>(&out), &actual);
    if (FAILED(hr) || actual != sizeof(T)) { out = T{}; return false; }
    return true;
}
// readStringAttr：读取 APP_NAME/CONTENT_NAME 等 LPWSTR 变长属性；返回 std::wstring，失败返回空串。
// 两段式协议：第一次 dataSize=0, data=nullptr，期望 E_NOT_SUFFICIENT_BUFFER 并返回所需字节数 allocSize。
std::wstring readStringAttr(IAmsiStream* stream, AMSI_ATTRIBUTE attribute) {
    if (!stream) return {};
    ULONG allocSize = 0, actual = 0;
    HRESULT hr = stream->GetAttribute(attribute, 0, nullptr, &allocSize);
    if (hr != E_NOT_SUFFICIENT_BUFFER || allocSize == 0 || allocSize > 65536 || (allocSize % sizeof(wchar_t)) != 0)
        return {};
    // 用 vector 临时缓冲承接宽字符；actual 超分配或仍非 wchar_t 对齐视为异常，返回空串。
    std::vector<BYTE> buf(allocSize, 0);
    hr = stream->GetAttribute(attribute, allocSize, buf.data(), &actual);
    if (FAILED(hr) || actual == 0 || actual > allocSize || (actual % sizeof(wchar_t)) != 0) return {};
    const wchar_t* w = reinterpret_cast<const wchar_t*>(buf.data());
    size_t chars = actual / sizeof(wchar_t);
    // 只取首个 NUL 之前的内容，并限长 160 字符防止单条日志被超长内容名撑爆（D02 msg ≤256 字符约束）。
    size_t len = 0;
    while (len < chars && w[len] != L'\0') ++len;
    return std::wstring(w, std::min<size_t>(len, 160));
}
// fnv1aUpdate：对已读字节块增量计算 FNV-1a 64 位哈希；用于流内容标识，不作密码学签名或密钥用途。
uint64_t fnv1aUpdate(uint64_t h, const BYTE* p, size_t n) {
    for (size_t i = 0; i < n; ++i) { h ^= p[i]; h *= 1099511628211ULL; }
    return h;
}
// hexPrefix：取缓冲前 min(size,16) 字节转十六进制（32 个 hex 字符以内，符合 D02 4.3 载荷摘要规则）。
std::string hexPrefix(const BYTE* p, size_t n) {
    static const char* digits = "0123456789abcdef";
    size_t m = std::min(n, kPreviewBytes);
    std::string out; out.reserve(m * 2);
    for (size_t i = 0; i < m; ++i) { out += digits[(p[i] >> 4) & 0xF]; out += digits[p[i] & 0xF]; }
    return out;
}
// StreamSample：一次 Scan 的内容读取统计；totalBytes 为声明 content_size，readBytes 为实际预览读到的字节数。
struct StreamSample {
    ULONGLONG totalBytes = 0;
    ULONGLONG readBytes = 0;
    uint64_t hash = 14695981039346656037ULL;
    BYTE firstChunk[kPreviewBytes] = {};
    size_t firstCount = 0;
    bool readOk = true;
    std::string errorNote;  // 记录首个失败 HRESULT 的十进制文本，便于排查脚本宿主流语义
};
// sampleStream：优先用 CONTENT_SIZE 决定读取范围，最多读 kScanReadCap(4096) 字节；分块调用 IAmsiStream::Read。
// 失败分支：Read 返回 FAILED(hr) 或单次返回 0 字节时停止循环，置 readOk=false（若无字节）并 break，绝不向上抛异常。
StreamSample sampleStream(IAmsiStream* stream, ULONGLONG declaredSize) {
    StreamSample s;
    s.totalBytes = declaredSize;
    // declaredSize 为 0 或异常大时仍按上限保护；上限 4 KiB 足以演示流读取与生成可核对摘要。
    ULONGLONG target = std::min<ULONGLONG>(declaredSize, kScanReadCap);
    BYTE chunk[1024];
    for (ULONGLONG pos = 0; pos < target;) {
        ULONG want = static_cast<ULONG>(std::min<ULONGLONG>(sizeof(chunk), target - pos));
        ULONG got = 0;
        HRESULT hr = stream ? stream->Read(pos, want, chunk, &got) : E_POINTER;
        if (FAILED(hr) || got == 0) {
            s.readOk = false;
            if (FAILED(hr)) { char b[48]; std::snprintf(b, sizeof(b), "stream Read hr=0x%08lx", static_cast<unsigned long>(hr)); s.errorNote = b; }
            break;
        }
        // 防流实现返回超过请求长度的 got 导致越界；按请求上限截断累计。
        if (got > want) got = want;
        if (s.firstCount < kPreviewBytes) {
            size_t take = std::min<size_t>(got, kPreviewBytes - s.firstCount);
            std::memcpy(s.firstChunk + s.firstCount, chunk, take);
            s.firstCount += take;
        }
        s.hash = fnv1aUpdate(s.hash, chunk, got);
        s.readBytes += got;
        pos += got;
    }
    return s;
}
// hashHex16：把 FNV-1a 64 位摘要转为 16 位小写 hex 文本，写入 msg 供与测试脚本内容核对。
std::string hashHex16(uint64_t h) { char b[24]; std::snprintf(b, sizeof(b), "%016llx", static_cast<unsigned long long>(h)); return b; }
```
条件：见卡头前提；`IAmsiStream` 指针仅在 `amsi.dll` 调用 `Scan` 期间有效，本段函数不保存 `stream` 指针、不跨线程异步使用；`CONTENT_SIZE` 缺失时 `declaredSize=0` 不读流内容。
检测/噪声：`stream->GetAttribute`/`stream->Read` 为 AMSI 进程内接口调用，不产生独立系统事件；读到的预览只用于计算哈希与取首 16 字节 hex，不在本段直接落盘。

### 5. `IAntimalwareProvider` 实现（`Scan`/`CloseSession`/`DisplayName` 与 FTM 封送）

本段实现 COM 提供程序对象 `LabAmsiProvider`。虚表顺序严格按 `amsi.h` 的 `IUnknown` → `Scan` → `CloseSession` → `DisplayName`；`QueryInterface` 额外支持 `IID_IMarshal` 并委托给 `CoCreateFreeThreadedMarshaler` 创建的系统自由线程封送器，配合 `ThreadingModel=Both` 支持跨线程调用。`Scan` 用 `try/catch(...)` 包裹全程，确保任何内存分配或解析异常都不跨 COM 边界抛给 `amsi.dll`。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 5/14 段：IAntimalwareProvider 实现与 FTM 封送委托
// providerResultValue：宿主内 provider 读取 <AMSI_RESULT> 的位置；缓存进程环境变量 CSKF_AMSI_RESULT。
// 静态局部变量初始化线程安全；非法值回退 AMSI_RESULT_NOT_DETECTED(1)，绝不在宿主内抛异常。
int providerResultValue() {
    static int cached = []() -> int {
        std::wstring s = envOrDefaultW(L"CSKF_AMSI_RESULT", asciiToWide(CSKF_AMSI_RESULT_DEFAULT));
        return (s == L"0" || s == L"AMSI_RESULT_CLEAN") ? static_cast<int>(AMSI_RESULT_CLEAN)
                                                       : static_cast<int>(AMSI_RESULT_NOT_DETECTED);
    }();
    return cached;
}
// providerLogFilePath：宿主内 provider 的日志路径；优先继承的 CSKF_LOG_FILE，其次编译默认宏。
std::wstring providerLogFilePath() {
    static std::wstring cached = envOrDefaultW(L"CSKF_LOG_FILE", asciiToWide(CSKF_LOG_FILE_DEFAULT));
    return cached;
}
// LabAmsiProvider：手写 IAntimalwareProvider 实现，继承 IUnknown 与（接口委托用）IMarshal。
// 注意：类声明顺序即 vtable 顺序，必须与本机 amsi.h 的 IAntimalwareProvider 声明一致，不得交换方法位置。
class LabAmsiProvider : public IAntimalwareProvider, public IMarshal {
public:
    // 构造：创建系统自由线程封送器；失败时 m_marshal 留空，由类工厂在 CreateInstance 阶段检查 m_ftmOk。
    LabAmsiProvider() : m_ref(1), m_marshal(nullptr) {
        IUnknown* unk = nullptr;
        HRESULT hr = CoCreateFreeThreadedMarshaler(nullptr, &unk);
        if (SUCCEEDED(hr) && unk) {
            hr = unk->QueryInterface(IID_IMarshal, reinterpret_cast<void**>(&m_marshal));
            unk->Release();
        }
        m_ftmOk = SUCCEEDED(hr) && m_marshal != nullptr;
        InterlockedIncrement(&g_objCount);
    }
    // 析构：释放 FTM 封送器并递减全局活跃对象计数，供 DllCanUnloadNow 使用。
    ~LabAmsiProvider() {
        if (m_marshal) m_marshal->Release();
        InterlockedDecrement(&g_objCount);
    }
    // IUnknown::QueryInterface：支持 IUnknown、IAntimalwareProvider、IMarshal；不支持的 IID 置空并返回 E_NOINTERFACE。
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_INVALIDARG;
        *ppv = nullptr;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, __uuidof(IAntimalwareProvider))) {
            *ppv = static_cast<IAntimalwareProvider*>(this);
            AddRef();
            return S_OK;
        }
        if (IsEqualIID(riid, IID_IMarshal) && m_marshal) {
            // 直接返回底层 FTM 封送器并 AddRef，由 COM 标准封送逻辑驱动 MarshalInterface。
            return m_marshal->QueryInterface(riid, ppv);
        }
        return E_NOINTERFACE;
    }
    // AddRef/Release：x64 原子加减引用计数；Release 归零时销毁自身并返回 0。
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(InterlockedIncrement(&m_ref)); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG left = InterlockedDecrement(&m_ref);
        if (left == 0) delete this;
        return static_cast<ULONG>(left < 0 ? 0 : left);
    }
    // Scan：AMSI 核心回调；输入 stream（仅本次调用期有效）与输出 result。
    // 成功返回 S_OK 且 *result = <AMSI_RESULT>（默认 NOT_DETECTED=1，让其他 provider 继续扫描）。
    // 失败分支：result 或 stream 为空返回 E_INVALIDARG；内部任何异常捕获后回退 NOT_DETECTED 并返回 S_OK。
    HRESULT STDMETHODCALLTYPE Scan(IAmsiStream* stream, AMSI_RESULT* result) override {
        if (!result || !stream) return E_INVALIDARG;
        *result = AMSI_RESULT_NOT_DETECTED;
        try {
            // 读取会话、来源应用名、内容名与声明字节数；属性缺失只留默认值，不视为扫描失败。
            ULONGLONG session = 0, contentSize = 0;
            readFixedAttr<ULONGLONG>(stream, AMSI_ATTRIBUTE_SESSION, session);
            readFixedAttr<ULONGLONG>(stream, AMSI_ATTRIBUTE_CONTENT_SIZE, contentSize);
            std::wstring appName = readStringAttr(stream, AMSI_ATTRIBUTE_APP_NAME);
            std::wstring contentName = readStringAttr(stream, AMSI_ATTRIBUTE_CONTENT_NAME);
            StreamSample sample = sampleStream(stream, contentSize);
            // 组装审计日志：只写名称、长度、FNV-1a 哈希与前 16 字节 hex，不写完整脚本。
            std::string msg = "Scan app_name=" + wideToUtf8(appName) +
                " content_name=" + wideToUtf8(contentName) +
                " content_size=" + std::to_string(sample.totalBytes) +
                " fnv1a64=" + hashHex16(sample.hash) +
                " preview_hex=" + hexPrefix(sample.firstChunk, sample.firstCount);
            int logRc = sample.readOk ? 0 : 3;
            appendProviderLog(buildJsonl(sample.readOk ? "INFO" : "WARN", "provider.scan",
                                         logRc, sessionHex16(session), msg,
                                         sample.errorNote.empty() ? nullptr : sample.errorNote.c_str(),
                                         static_cast<long long>(sample.readBytes)),
                              providerLogFilePath());
            // 按配置写结果；默认 NOT_DETECTED 表示本 provider 未检出且链上其他 provider 继续工作。
            *result = static_cast<AMSI_RESULT>(providerResultValue());
        } catch (...) {
            // 捕获一切分配/字符串异常：宁可按未检出放行也不让宿主 AMSI 调用链抛出未处理异常。
            *result = static_cast<AMSI_RESULT>(AMSI_RESULT_NOT_DETECTED);
        }
        return S_OK;
    }
    // CloseSession：会话结束回调；输入 session 会话号，无返回值，仅写审计日志（失败静默）。
    void STDMETHODCALLTYPE CloseSession(ULONGLONG session) override {
        try {
            appendProviderLog(buildJsonl("INFO", "provider.close_session", 0,
                                         sessionHex16(session), "CloseSession session ended"),
                              providerLogFilePath());
        } catch (...) {}
    }
    // DisplayName：返回提供程序显示名；输入 displayName 二级指针。
    // 用 CoTaskMemAlloc 分配，兼容调用方 CoTaskMemFree；指针空返回 E_INVALIDARG，内存不足返回 E_OUTOFMEMORY。
    HRESULT STDMETHODCALLTYPE DisplayName(LPWSTR* displayName) override {
        if (!displayName) return E_INVALIDARG;
        *displayName = nullptr;
        size_t bytes = (wcslen(kProviderDisplayName) + 1) * sizeof(wchar_t);
        LPWSTR mem = static_cast<LPWSTR>(CoTaskMemAlloc(bytes));
        if (!mem) return E_OUTOFMEMORY;
        std::memcpy(mem, kProviderDisplayName, bytes);
        *displayName = mem;
        return S_OK;
    }
    // 以下 6 个方法属于 IMarshal：全部原样转发给系统 FTM 封送器，保持跨单元封送语义一致。
    HRESULT STDMETHODCALLTYPE GetUnmarshalClass(REFIID riid, void* pv, DWORD ctx, void* pctx, DWORD flags, CLSID* cid) override {
        return m_marshal->GetUnmarshalClass(riid, pv, ctx, pctx, flags, cid);
    }
    HRESULT STDMETHODCALLTYPE GetMarshalSizeMax(REFIID riid, void* pv, DWORD ctx, void* pctx, DWORD flags, DWORD* size) override {
        return m_marshal->GetMarshalSizeMax(riid, pv, ctx, pctx, flags, size);
    }
    HRESULT STDMETHODCALLTYPE MarshalInterface(IStream* stm, REFIID riid, void* pv, DWORD ctx, void* pctx, DWORD flags) override {
        return m_marshal->MarshalInterface(stm, riid, pv, ctx, pctx, flags);
    }
    HRESULT STDMETHODCALLTYPE UnmarshalInterface(IStream* stm, REFIID riid, void** ppv) override {
        return m_marshal->UnmarshalInterface(stm, riid, ppv);
    }
    HRESULT STDMETHODCALLTYPE ReleaseMarshalData(IStream* stm) override { return m_marshal->ReleaseMarshalData(stm); }
    HRESULT STDMETHODCALLTYPE DisconnectObject(DWORD reserved) override { return m_marshal->DisconnectObject(reserved); }
    bool ftmReady() const { return m_ftmOk; }
private:
    LONG m_ref;
    bool m_ftmOk = false;
    IMarshal* m_marshal;  // 系统 FTM 封送器接口指针；QueryInterface(IID_IMarshal) 直接委托它
};
```
条件：见卡头前提；`IAmsiStream` 的 `GetAttribute`/`Read` 行为以 `amsi.dll` 实现为准，部分宿主只提供流式读取不提供 `CONTENT_ADDRESS`，本卡统一走 `Read` 路径兼容；`Scan` 不得保存 `stream` 留待异步使用。
检测/噪声：本段在宿主进程内执行；`Scan` 每次调用向 `<LOG_FILE>` 追加一条 JSONL（Sysmon 11 若配置包含该扩展名可见文件创建，内容修改受 Sysmon 默认规则限制通常不产生 2/13 记录）；不改内存页保护、不 hook 任何函数、不触碰 `MpOav.dll` 或 Defender 进程。

### 6. `IClassFactory`、DLL 入口与 `DllGetClassObject`/`DllCanUnloadNow`

本段实现 `IClassFactory` 类工厂与 DLL 的三个进程内激活入口。`DllGetClassObject` 校验 `rclsid` 等于编译宏 `<CLSID>`（默认 `CSKF_CLSID_DEFAULT`）后创建类工厂；`CreateInstance` 拒绝聚合（`pOuter != nullptr` 返回 `CLASS_E_NOAGGREGATION`）并核对 FTM 封送器已就绪。导出用 `extern "C" __declspec(dllexport)`，x64 下名称无修饰，无需 `.def` 文件即可被 `GetProcAddress` 找到。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 6/14 段：IClassFactory、DllMain、DllGetClassObject 与 DllCanUnloadNow
// expectedDllClsid：返回 DLL 编译期绑定的 CLSID；只解析一次宏 CSKF_CLSID_DEFAULT。
// 若管理器用了另一个 --clsid 注册而 DLL 未重编，这里比对失败返回 CLASS_E_CLASSNOTAVAILABLE，属预期防错。
static const GUID& expectedDllClsid() {
    static const GUID g = guidFromText(normalizeClsid(asciiToWide(CSKF_CLSID_DEFAULT)));
    return g;
}
// LabClassFactory：标准 IClassFactory 实现；每个类工厂实例持有 m_ref 自计数，构造/析构维护 g_factoryLocks。
class LabClassFactory : public IClassFactory {
public:
    LabClassFactory() : m_ref(1) { InterlockedIncrement(&g_factoryLocks); }
    ~LabClassFactory() { InterlockedDecrement(&g_factoryLocks); }
    // QueryInterface：只支持 IID_IUnknown 与 IID_IClassFactory，其他接口返回 E_NOINTERFACE。
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID riid, void** ppv) override {
        if (!ppv) return E_INVALIDARG;
        *ppv = nullptr;
        if (IsEqualIID(riid, IID_IUnknown) || IsEqualIID(riid, IID_IClassFactory)) {
            *ppv = static_cast<IClassFactory*>(this);
            AddRef();
            return S_OK;
        }
        return E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return static_cast<ULONG>(InterlockedIncrement(&m_ref)); }
    ULONG STDMETHODCALLTYPE Release() override {
        LONG left = InterlockedDecrement(&m_ref);
        if (left == 0) delete this;
        return static_cast<ULONG>(left < 0 ? 0 : left);
    }
    // CreateInstance：创建 LabAmsiProvider 并按 riid 查询接口；riid 不符时内部 Release 防泄漏。
    // 失败分支：pOuter 非空返回 CLASS_E_NOAGGREGATION；FTM 封送器不可用返回 E_OUTOFMEMORY；QueryInterface 失败透传 HRESULT。
    HRESULT STDMETHODCALLTYPE CreateInstance(IUnknown* pOuter, REFIID riid, void** ppv) override {
        if (!ppv) return E_INVALIDARG;
        *ppv = nullptr;
        // 本卡不支持对象聚合（outer 非空直接拒绝），与绝大多数 in-proc AMSI provider 一致。
        if (pOuter) return CLASS_E_NOAGGREGATION;
        LabAmsiProvider* obj = new (std::nothrow) LabAmsiProvider();
        if (!obj || !obj->ftmReady()) {
            if (obj) obj->Release();
            return E_OUTOFMEMORY;
        }
        HRESULT hr = obj->QueryInterface(riid, ppv);
        // QueryInterface 内部已 AddRef，此处释放构造时的初始引用；失败时对象归零自动析构。
        obj->Release();
        return hr;
    }
    // LockServer：fLock 为 TRUE 增加驻留锁计数，FALSE 减少；防止 COM 客户端在批量扫描中途卸载 DLL。
    HRESULT STDMETHODCALLTYPE LockServer(BOOL fLock) override {
        if (fLock) InterlockedIncrement(&g_factoryLocks);
        else {
            // 用 CAS 循环避免锁计数减成负数（如客户端未配对调 LockServer(FALSE)）。
            LONG cur = InterlockedCompareExchange(&g_factoryLocks, 0, 0);
            while (cur > 0 && InterlockedCompareExchange(&g_factoryLocks, cur - 1, cur) != cur) {
                cur = InterlockedCompareExchange(&g_factoryLocks, 0, 0);
            }
        }
        return S_OK;
    }
private:
    LONG m_ref;
};
// DllMain：进程内 DLL 入口。loader lock 内只做保存模块句柄与禁用线程通知，绝不调注册表/COM/文件 I/O。
BOOL APIENTRY DllMain(HMODULE module, DWORD reason, LPVOID) {
    if (reason == DLL_PROCESS_ATTACH) {
        g_hModule = module;
        DisableThreadLibraryCalls(module);
    }
    return TRUE;
}
// DllGetClassObject：COM 激活核心导出；COM 根据 HKCR\CLSID\{CLSID}\InprocServer32 加载本 DLL 后调用。
// 成功返回 IClassFactory（按 riid 查询）；rclsid 与编译宏 CLSID 不符返回 CLASS_E_CLASSNOTAVAILABLE。
extern "C" __declspec(dllexport) HRESULT WINAPI DllGetClassObject(REFCLSID rclsid, REFIID riid, LPVOID* ppv) {
    if (!ppv) return E_INVALIDARG;
    *ppv = nullptr;
    if (!IsEqualCLSID(rclsid, expectedDllClsid())) return CLASS_E_CLASSNOTAVAILABLE;
    LabClassFactory* factory = new (std::nothrow) LabClassFactory();
    if (!factory) return E_OUTOFMEMORY;
    HRESULT hr = factory->QueryInterface(riid, ppv);
    factory->Release();
    return hr;
}
// DllCanUnloadNow：无活跃 provider 对象且无类工厂/服务器锁时返回 S_OK，允许 amsi.dll 调 FreeLibrary。
extern "C" __declspec(dllexport) HRESULT WINAPI DllCanUnloadNow(void) {
    return (InterlockedCompareExchange(&g_objCount, 0, 0) == 0 &&
            InterlockedCompareExchange(&g_factoryLocks, 0, 0) == 0) ? S_OK : S_FALSE;
}
```
条件：见卡头前提；`rclsid` 由 COM 传入（来自注册表键名 `{<CLSID>}`），所以注册键名与 DLL 编译宏 `CSKF_CLSID_DEFAULT` 必须一致；`IClassFactory::CreateInstance` 默认被 `amsi.dll` 以 `CLSCTX_INPROC_SERVER` 调用（本地激活 DLL，无 DCOM 跨机）。
检测/噪声：`DllMain`、`DllGetClassObject` 与 `CreateInstance` 均为宿主进程内函数调用，本身不新增 Sysmon 事件；模块映射事件在 `LoadLibraryW` 阶段已产生（Sysmon 7 `ImageLoad`，`ImageLoaded` 指向 `<PROVIDER_DLL>`）。

### 7. 自注册 `DllRegisterServer`/`DllUnregisterServer` 与共享写键函数

本段实现 `DllRegisterServer`/`DllUnregisterServer`（供 `regsvr32 <DLL>` 与 `regsvr32 /u <DLL>` 调用）以及管理器 `--register`/`--unregister` 复用的底层写键/删键函数 `writeRegistration`/`deleteRegistration`。`writeRegistration` 显式使用 `RegCreateKeyExW` 创建 `HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}` 与 `HKCR\CLSID\{<CLSID>}\InprocServer32`（并补 `HKCR\CLSID\{<CLSID>}` 默认值），用 `RegSetValueExW` 写 `ThreadingModel="Both"` 与默认值。返回 Win32 `LONG` 状态码而非直接抛异常，方便映射 `0x80070005` 与 D02 退出码。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 7/14 段：自注册导出与共享注册表写删函数
// setRegSzValue：在指定 root 下以 RegCreateKeyExW 打开/创建子键并写一个 REG_SZ 值（name=nullptr 表示默认值）。
// 输入：root 根句柄、sub 子键路径、name 值名、val 字符串、access 访问标志、disp 输出新建或打开标记。
// 返回：Win32 错误码（NO_ERROR 成功；ERROR_ACCESS_DENIED=5 为权限不足），句柄必关闭。
LONG setRegSzValue(HKEY root, const std::wstring& sub, const wchar_t* name,
                   const std::wstring& val, REGSAM access, DWORD& disp) {
    HKEY hKey = nullptr;
    LONG st = RegCreateKeyExW(root, sub.c_str(), 0, nullptr, REG_OPTION_NON_VOLATILE,
                              access, nullptr, &hKey, &disp);
    if (st != NO_ERROR) return st;
    DWORD cb = static_cast<DWORD>((val.size() + 1) * sizeof(wchar_t));
    st = RegSetValueExW(hKey, name, 0, REG_SZ, reinterpret_cast<const BYTE*>(val.c_str()), cb);
    RegCloseKey(hKey);
    return st;
}
// amsiProviderSubKey：拼 HKLM 下的 AMSI 提供程序列表子路径 SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}。
std::wstring amsiProviderSubKey(const std::wstring& clsidW) {
    return std::wstring(L"SOFTWARE\\Microsoft\\AMSI\\Providers\\") + clsidW;
}
// comClsidSubKey：拼 HKCR 下的 CLSID 子路径 CLSID\{<CLSID>}（HKCR 根句柄自动映射 Software\Classes）。
std::wstring comClsidSubKey(const std::wstring& clsidW) { return L"CLSID\\" + clsidW; }
// writeRegistration：用 RegCreateKeyExW 写齐两处必需的键值。
// 顺序：① HKLM\SOFTWARE\Microsoft\AMSI\Providers\{CLSID}（默认值为显示名）
//       ② HKCR\CLSID\{CLSID}（默认值为显示名）③ ...\InprocServer32（默认值为 DLL 路径）④ ThreadingModel=Both。
// 输出 stepsDone 记录失败前已成功写入的项数（0–4），供管理器失败回滚精确恢复；返回 Win32 状态码。
LONG writeRegistration(const std::wstring& clsidW, const std::wstring& dllPathW,
                       int& stepsDone, DWORD* createdMask = nullptr) {
    stepsDone = 0;
    if (createdMask) *createdMask = 0;
    DWORD disp = 0;
    std::wstring amsiSub = amsiProviderSubKey(clsidW);
    std::wstring comSub = comClsidSubKey(clsidW);
    // ① AMSI 提供程序列表：KEY_WOW64_64KEY 固定写 64 位视图，防止未来重定向混淆。
    LONG st = setRegSzValue(HKEY_LOCAL_MACHINE, amsiSub, nullptr, kProviderDisplayName,
                            KEY_WRITE | KEY_WOW64_64KEY, disp);
    if (st != NO_ERROR) return st;
    if (createdMask && disp == REG_CREATED_NEW_KEY) *createdMask |= (1u << 0);
    ++stepsDone;
    // ② CLSID 根键：HKCR 在提升管理员下写入 HKLM\SOFTWARE\Classes\CLSID\{CLSID}。
    st = setRegSzValue(HKEY_CLASSES_ROOT, comSub, nullptr, kProviderDisplayName, KEY_WRITE, disp);
    if (st != NO_ERROR) return st;
    if (createdMask && disp == REG_CREATED_NEW_KEY) *createdMask |= (1u << 1);
    ++stepsDone;
    // ③ InprocServer32 默认值指向 <PROVIDER_DLL>；要求提供程序路径已解析为全路径。
    st = setRegSzValue(HKEY_CLASSES_ROOT, comSub + L"\\InprocServer32", nullptr, dllPathW,
                       KEY_WRITE, disp);
    if (st != NO_ERROR) return st;
    if (createdMask && disp == REG_CREATED_NEW_KEY) *createdMask |= (1u << 2);
    ++stepsDone;
    // ④ ThreadingModel=Both：让 COM 允许单线程或套间多线程直接调用，与上游示例要求一致。
    st = setRegSzValue(HKEY_CLASSES_ROOT, comSub + L"\\InprocServer32", L"ThreadingModel", kThreadingModelBoth,
                       KEY_WRITE, disp);
    if (st != NO_ERROR) return st;
    ++stepsDone;
    return NO_ERROR;
}
// deleteRegTreeOk：删除整棵子树；键本来就不存在（ERROR_FILE_NOT_FOUND/ERROR_PATH_NOT_FOUND）视为成功幂等。
LONG deleteRegTreeOk(HKEY root, const std::wstring& sub) {
    LONG st = RegDeleteTreeW(root, sub.c_str());
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return NO_ERROR;
    return st;
}
// deleteRegistration：删除卸载所需的两处键树（HKLM Providers\{CLSID} 与 HKCR\CLSID\{CLSID}，含 InprocServer32）。
// 先删 AMSI 列表键可最快阻止新初始化宿主枚举它；返回第一个非权限/非忽略错误，权限错误优先返回以便上层归 E_PERM。
LONG deleteRegistration(const std::wstring& clsidW) {
    LONG st1 = deleteRegTreeOk(HKEY_LOCAL_MACHINE, amsiProviderSubKey(clsidW));
    LONG st2 = deleteRegTreeOk(HKEY_CLASSES_ROOT, comClsidSubKey(clsidW));
    if (st1 == ERROR_ACCESS_DENIED || st2 == ERROR_ACCESS_DENIED) return ERROR_ACCESS_DENIED;
    return st1 != NO_ERROR ? st1 : st2;
}
// resolveDllClsidW：供 DLL 自注册导出解析 CLSID；优先进程环境变量 CSKF_CLSID，其次编译默认宏。
// 输入无参数，返回规范化大写 CLSID；格式非法抛 CardError，由导出函数 catch 后转为 HRESULT。
std::wstring resolveDllClsidW() {
    return normalizeClsid(envOrDefaultW(L"CSKF_CLSID", asciiToWide(CSKF_CLSID_DEFAULT)));
}
// DllRegisterServer：regsvr32 <PROVIDER_DLL> 调用的自注册导出；以 DLL 自身模块文件路径写 InprocServer32。
// 返回 S_OK 或 HRESULT_FROM_WIN32 错误码（如非管理员写 HKLM 失败返回 0x80070005，regsvr32 弹窗/非零退出码即源于此）。
extern "C" __declspec(dllexport) HRESULT WINAPI DllRegisterServer(void) {
    try {
        wchar_t modulePath[MAX_PATH + 2] = {};
        DWORD n = GetModuleFileNameW(g_hModule ? g_hModule : GetModuleHandleW(nullptr), modulePath, MAX_PATH);
        if (n == 0 || n >= MAX_PATH) return HRESULT_FROM_WIN32(ERROR_INSUFFICIENT_BUFFER);
        std::wstring clsidW = resolveDllClsidW();
        int steps = 0;
        LONG st = writeRegistration(clsidW, std::wstring(modulePath, n), steps);
        return st == NO_ERROR ? S_OK : HRESULT_FROM_WIN32(st);
    } catch (const CardError& e) {
        return e.code == 4 ? HRESULT_FROM_WIN32(ERROR_ACCESS_DENIED) : E_INVALIDARG;
    } catch (...) {
        return E_UNEXPECTED;
    }
}
// DllUnregisterServer：regsvr32 /u <PROVIDER_DLL> 调用的卸载导出；删除两处键树，忽略原本不存在的键。
extern "C" __declspec(dllexport) HRESULT WINAPI DllUnregisterServer(void) {
    try {
        std::wstring clsidW = resolveDllClsidW();
        LONG st = deleteRegistration(clsidW);
        return st == NO_ERROR ? S_OK : HRESULT_FROM_WIN32(st);
    } catch (const CardError&) {
        return E_INVALIDARG;
    } catch (...) {
        return E_UNEXPECTED;
    }
}
```
条件：见卡头前提；`DllRegisterServer`/`DllUnregisterServer` 在 `regsvr32` 进程里执行，`regsvr32` 必须提升运行（写 HKLM 与 HKCR）；`DllRegisterServer` 用 DLL 自身实际文件全路径，若用符号链接或重命名路径加载，注册值反映加载时的模块路径。
检测/噪声：`regsvr32.exe` 注册会创建 `regsvr32.exe` 进程（Sysmon 1、Security 4688，命令行含 DLL 路径）并在加载本 DLL 时产生 Sysmon 7；随后 `RegCreateKeyExW`/`RegSetValueExW` 触发 Sysmon 12（RegistryEvent：Key create，非删除项也可能记 12/13 视版本与配置）与 13（RegistryValueSet），Security 4657（需 SACL 审计策略）记录值修改，`TargetObject` 含 `AMSI\Providers` 与 `CLSID\{...}\InprocServer32`。卸载产生 Sysmon 12（`RegistryKeyDelete` 或按 Sysmon 版本归类的 12 子类型/删除值）与 4657/4663 类审计（以目标 Sysmon schema 与策略为准）。

### 8. 严格 JSON 配置解析器（UTF-8、BOM、重复键与字段类型检查）

本段实现纯内存的最小严格 JSON 对象解析器 `MiniJson`（RFC 8259 子集），只提取 6 个已知配置字段为 UTF-8 字符串，其余字段只校验语法并记入未知键列表。拒绝 UTF-8 BOM、非法 UTF-8、重复键、`NaN`/`Infinity`（不在词法内）、尾随内容与超 64 层嵌套；已知字段值非字符串时置 `badType`，供配置层区分 `E_JSON`（3）与 `E_VERIFY`（3）。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 8/14 段：严格 JSON 配置解析器
// validUtf8：按 RFC 3629 校验字节串是否为合法 UTF-8（排除过长编码、超 U+10FFFF 与 D800..DFFF 代理区）。
bool validUtf8(const std::string& s) {
    size_t i = 0;
    while (i < s.size()) {
        unsigned char c = static_cast<unsigned char>(s[i]);
        if (c < 0x80) { ++i; continue; }
        // 按首字节高位模板判断 2/3/4 字节序列；0x80..0xBF 或 0xF8..0xFF 作首字节非法。
        size_t n = (c & 0xE0) == 0xC0 ? 2 : (c & 0xF0) == 0xE0 ? 3 : (c & 0xF8) == 0xF0 ? 4 : 0;
        if (!n || i + n > s.size()) return false;
        unsigned int cp = c & (0x7F >> n);
        for (size_t k = 1; k < n; ++k) {
            unsigned char d = static_cast<unsigned char>(s[i + k]);
            if ((d & 0xC0) != 0x80) return false;
            cp = (cp << 6) | (d & 0x3F);
        }
        if ((n == 2 && cp < 0x80) || (n == 3 && cp < 0x800) || (n == 4 && cp < 0x10000) ||
            cp > 0x10FFFF || (cp >= 0xD800 && cp <= 0xDFFF)) return false;
        i += n;
    }
    return true;
}
// JsonLayer：保存解析出的已知字符串字段（UTF-8）、存在标记、类型不符标记与未知键名列表。
struct JsonLayer {
    std::string vals[F_COUNT];
    bool present[F_COUNT] = {};
    bool badType = false;
    std::vector<std::string> unknownKeys;
};
// MiniJson：仅标准库的递归下降 JSON 解析器；s 为文本引用，p 为游标，depth 限制最大 64 层防栈溢出。
// 失败分支：parse() 返回 false 表示语法/编码/重复键/顶层非对象/尾随内容错误，由调用方统一归 E_JSON(3)。
struct MiniJson {
    const std::string& s;
    size_t p = 0;
    int depth = 0;
    JsonLayer out;
    explicit MiniJson(const std::string& t) : s(t) {}
    // ws：跳过 JSON 规范允许的 4 种空白（空格、制表、回车、换行），不用 isspace 防误吞其他控制字符。
    void ws() { while (p < s.size() && (s[p] == ' ' || s[p] == '\t' || s[p] == '\r' || s[p] == '\n')) ++p; }
    bool lit(const char* v) { size_t n = std::strlen(v); if (s.compare(p, n, v)) return false; p += n; return true; }
    // hex4：读取 4 位十六进制码元并左移累加，失败返回 false。
    bool hex4(unsigned int& o) {
        if (p + 4 > s.size()) return false;
        o = 0;
        for (int k = 0; k < 4; ++k) {
            char c = s[p++];
            int d = (c >= '0' && c <= '9') ? c - '0' : (c >= 'a' && c <= 'f') ? c - 'a' + 10 : (c >= 'A' && c <= 'F') ? c - 'A' + 10 : -1;
            if (d < 0) return false;
            o = (o << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // appendUtf8：把解码后的码点编码成 UTF-8 追加到字符串；代理对已在 parseString 合并。
    static void appendUtf8(std::string& o, unsigned int cp) {
        if (cp <= 0x7F) { o += static_cast<char>(cp); return; }
        int bytes = cp <= 0x7FF ? 2 : cp <= 0xFFFF ? 3 : 4;
        unsigned char lead = static_cast<unsigned char>((0xF0 << (7 - bytes)) | (cp >> (6 * (bytes - 1))));
        o += static_cast<char>(lead);
        for (int k = bytes - 2; k >= 0; --k) o += static_cast<char>(0x80 | ((cp >> (6 * k)) & 0x3F));
    }
    // parseString：解析双引号字符串并还原转义；拒绝未转义控制字符（<0x20）、非法转义与孤立代理项。
    bool parseString(std::string& out) {
        if (p >= s.size() || s[p++] != '"') return false;
        out.clear();
        while (p < s.size()) {
            unsigned char c = static_cast<unsigned char>(s[p++]);
            if (c == '"') return true;
            if (c < 0x20) return false;
            if (c != '\\') { out += static_cast<char>(c); continue; }
            if (p >= s.size()) return false;
            char e = s[p++];
            switch (e) {
                case '"': out += '"'; break; case '\\': out += '\\'; break; case '/': out += '/'; break; case 'b': out += '\b'; break;
                case 'f': out += '\f'; break; case 'n': out += '\n'; break; case 'r': out += '\r'; break; case 't': out += '\t'; break;
                case 'u': {
                    unsigned int cp = 0;
                    if (!hex4(cp)) return false;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        // 高代理后必须紧跟 \uDC00..\uDFFF 低代理才能组成合法代理对。
                        if (p + 2 > s.size() || s[p] != '\\' || s[p + 1] != 'u') return false;
                        p += 2; unsigned int lo = 0;
                        if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (lo - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;
                    appendUtf8(out, cp);
                    break;
                }
                default: return false;
            }
        }
        return false;
    }
    bool digits() { if (p >= s.size() || s[p] < '0' || s[p] > '9') return false; while (p < s.size() && s[p] >= '0' && s[p] <= '9') ++p; return true; }
    // parseNumber：校验可选负号、非前导零整数、可选小数与可选指数，不转浮点（排除 NaN/Infinity 文本）。
    bool parseNumber() {
        if (p < s.size() && s[p] == '-') ++p;
        if (p < s.size() && s[p] == '0') ++p; else if (!digits()) return false;
        if (p < s.size() && s[p] == '.') { ++p; if (!digits()) return false; }
        if (p < s.size() && (s[p] == 'e' || s[p] == 'E')) { ++p; if (p < s.size() && (s[p] == '+' || s[p] == '-')) ++p; if (!digits()) return false; }
        return true;
    }
    // parseValue：递归校验任意 JSON 值；遇到 { 对象时调用 parseObject（顶层与嵌套都支持，但只提取顶层 6 键）。
    bool parseValue(bool topLevel = false) {
        if (++depth > 64) { --depth; return false; }
        ws(); bool ok = false;
        if (p < s.size()) {
            char c = s[p]; std::string tmp;
            if (c == '{') ok = parseObject(topLevel);
            else if (c == '[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == ']') ++p;
                else for (;;) { if (!parseValue()) { ok = false; break; } ws(); if (p >= s.size()) { ok = false; break; } if (s[p] == ',') { ++p; continue; } if (s[p] == ']') { ++p; break; } ok = false; break; }
            } else if (c == '"') ok = parseString(tmp);
            else if (c == 't') ok = lit("true");
            else if (c == 'f') ok = lit("false");
            else if (c == 'n') ok = lit("null");
            else ok = parseNumber();
        }
        --depth;
        return ok;
    }
    // parseObject：对象键查重；仅当 topLevel=true 且键命中 kFieldSpecs 时提取字符串值，否则只校验值语法。
    bool parseObject(bool topLevel) {
        ++p; ws(); std::vector<std::string> keys;
        if (p < s.size() && s[p] == '}') { ++p; return true; }
        for (;;) {
            std::string key;
            ws(); if (!parseString(key) || std::find(keys.begin(), keys.end(), key) != keys.end()) return false;
            keys.push_back(key); ws();
            if (p >= s.size() || s[p++] != ':') return false;
            ws();
            int idx = -1;
            if (topLevel) for (int i = 0; i < F_COUNT; ++i) if (key == kFieldSpecs[i].jsonKey) { idx = i; break; }
            if (idx >= 0) {
                out.present[idx] = true;
                if (p < s.size() && s[p] == '"') { if (!parseString(out.vals[idx])) return false; }
                else { out.badType = true; if (!parseValue()) return false; }
            } else {
                if (topLevel) out.unknownKeys.push_back(key);
                if (!parseValue()) return false;
            }
            ws(); if (p >= s.size()) return false;
            if (s[p] == ',') { ++p; continue; }
            if (s[p] == '}') { ++p; return true; }
            return false;
        }
    }
    // parse：要求顶层必须是对象且游标消费到文本末尾。
    bool parse() { ws(); return p < s.size() && s[p] == '{' && parseObject(true) && (ws(), p == s.size()); }
};
```
条件：见卡头前提；输入 `std::string` 生命周期必须覆盖 `MiniJson` 使用期；JSON 层不识别键名大小写变体（如 `ClsId` 会被记为未知字段而忽略并记 WARN）。
检测/噪声：纯内存解析，不产生系统事件；解析失败只向 `fatal` 日志写固定错误原因，不打印整段配置原文（防误把敏感配置写日志）。

### 9. 命令行解析、配置读取与四层合并校验

本段实现管理器命令行解析（`--selftest`/`--register`/`--unregister`/`--verify-load`/`--write-test-script` 互斥）、配置文件定位与严格 JSON 校验，以及「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期宏」的四层合并。所有路径在合并后统一解析为全路径并限长 260 字符，`<CLSID>` 规范化为大写花括号形式，`<AMSI_RESULT>` 只允许非阻断值。未给任何模式参数时默认 `--selftest`，保证直接运行不改动系统。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 9/14 段：命令行解析、配置读取与四层合并校验
enum Mode { MODE_SELFTEST = 0, MODE_REGISTER, MODE_UNREGISTER, MODE_VERIFY_LOAD, MODE_WRITE_SCRIPT };
// Options：命令行层原始结果；hasCli 标记该字段是否由命令行显式给出，以决定是否覆盖下层。
struct Options {
    std::wstring cli[F_COUNT];
    bool hasCli[F_COUNT] = {};
    std::wstring configPath;
    bool explicitConfig = false, modeSet = false, force = false, showHelp = false;
    Mode mode = MODE_SELFTEST;
    std::wstring hostKind = L"powershell";
    DWORD timeoutMs = 20000;
};
struct Config {
    std::wstring clsid, providerDll, amsiResultText, testScript, logFile, logLevel;
    int amsiResultInt = 1;
};
// usage：向 stdout 打印命令行帮助；无返回值，不读配置。
void usage() {
    std::printf("AMSI Provider COM registration lab tool (R-C2X-193, isolated lab only)\n"
                "  --selftest | --register | --unregister | --verify-load | --write-test-script\n"
                "  --config <file> --clsid <GUID> --provider-dll <path> --amsi-result <NAME>\n"
                "  --test-script <path> --log-file <path> --log-level <L> --host <powershell|cscript>\n"
                "  --timeout-ms <1000..120000> --force --help\n"
                "No mode flag defaults to --selftest (read-only). Modes are mutually exclusive.\n");
}
// setMode：设置运行模式；若已选不同模式则抛 E_ARG(1)，防止一次运行同时写和卸。
void setMode(Options& o, Mode m) {
    if (o.modeSet && o.mode != m) throw CardError(1, "E_ARG", "run modes are mutually exclusive");
    o.mode = m; o.modeSet = true;
}
// parseU32Range：解析十进制无符号整数并核对闭区间 [lo,hi]；非法或越界返回 false。
bool parseU32Range(const wchar_t* s, DWORD lo, DWORD hi, DWORD& out) {
    if (!s || !*s) return false;
    uint64_t v = 0;
    for (const wchar_t* p = s; *p; ++p) { if (*p < L'0' || *p > L'9') return false; v = v * 10 + (*p - L'0'); if (v > hi) return false; }
    if (v < lo) return false;
    out = static_cast<DWORD>(v); return true;
}
// parseArgs：顺序扫描宽字符 argv；所有字符串参数非空；未知参数与缺值统一抛 CardError(1,"E_ARG")。
Options parseArgs(int argc, wchar_t** argv) {
    Options o;
    static const std::pair<const wchar_t*, int> flags[] = {
        {L"--clsid", F_CLSID}, {L"--provider-dll", F_DLL}, {L"--amsi-result", F_RESULT},
        {L"--test-script", F_SCRIPT}, {L"--log-file", F_LOG}, {L"--log-level", F_LEVEL},
    };
    for (int i = 1; i < argc; ++i) {
        std::wstring a(argv[i]);
        auto need = [&](const wchar_t* name) -> std::wstring {
            if (i + 1 >= argc || !argv[i + 1][0]) throw CardError(1, "E_ARG", std::string("missing value for ") + wideToUtf8(name));
            return argv[++i];
        };
        if (a == L"--help") { o.showHelp = true; return o; }
        else if (a == L"--selftest") setMode(o, MODE_SELFTEST);
        else if (a == L"--register") setMode(o, MODE_REGISTER);
        else if (a == L"--unregister") setMode(o, MODE_UNREGISTER);
        else if (a == L"--verify-load") setMode(o, MODE_VERIFY_LOAD);
        else if (a == L"--write-test-script") setMode(o, MODE_WRITE_SCRIPT);
        else if (a == L"--force") o.force = true;
        else if (a == L"--config") { o.configPath = need(L"--config"); o.explicitConfig = true; }
        else if (a == L"--host") {
            o.hostKind = wideToLower(need(L"--host"));
            if (o.hostKind != L"powershell" && o.hostKind != L"cscript") throw CardError(1, "E_ARG", "--host must be powershell or cscript");
        } else if (a == L"--timeout-ms") {
            if (!parseU32Range(need(L"--timeout-ms").c_str(), 1000, 120000, o.timeoutMs))
                throw CardError(1, "E_ARG", "--timeout-ms out of range 1000..120000");
        } else {
            bool hit = false;
            for (const auto& f : flags) if (a == f.first) { o.cli[f.second] = need(f.first); o.hasCli[f.second] = true; hit = true; break; }
            if (!hit) throw CardError(1, "E_ARG", "unknown argument: " + wideToUtf8(a));
        }
    }
    return o;
}
// readConfigFile：按 --config > CSKF_CONFIG > 编译宏解析路径，读取 ≤1 MiB 配置文本并做 BOM/UTF-8 预检。
// 输出 loaded 表示是否实际读到文件；默认文件不存在返回空文本且 loaded=false。
std::string readConfigFile(const Options& o, bool& loaded) {
    loaded = false;
    std::wstring envCfg = envOrDefaultW(L"CSKF_CONFIG", L"");
    bool explicitCfg = o.explicitConfig || !envCfg.empty();
    std::wstring path = o.explicitConfig ? o.configPath : (!envCfg.empty() ? envCfg : asciiToWide(CSKF_CONFIG_DEFAULT));
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit --config / CSKF_CONFIG not found");
            emitLog(2, "WARN", "config.load", 1, "default cskf.json missing; using env/macro defaults");
            return {};
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config read access denied");
        throw CardError(2, "E_INTERNAL", "config open failed: " + winErr(e));
    }
    std::string text; char buf[8192]; DWORD got = 0;
    bool readOk = true;
    for (;;) {
        if (!ReadFile(h, buf, sizeof(buf), &got, nullptr)) { readOk = false; break; }
        if (got == 0) break;
        text.append(buf, got);
        if (text.size() > kMaxConfigBytes) break;
    }
    DWORD closeErr = 0; CloseHandle(h);
    if (!readOk) throw CardError(2, "E_INTERNAL", "config ReadFile failed");
    if (text.empty() || text.size() > kMaxConfigBytes)
        throw CardError(3, "E_JSON", "config empty or exceeds 1 MiB");
    if (text.size() >= 3 && static_cast<unsigned char>(text[0]) == 0xEF &&
        static_cast<unsigned char>(text[1]) == 0xBB && static_cast<unsigned char>(text[2]) == 0xBF)
        throw CardError(3, "E_JSON", "config has UTF-8 BOM");
    if (!validUtf8(text)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
    loaded = true;
    (void)closeErr;
    return text;
}
// loadConfig：读取 JSON 层并按四层优先级合并 6 字段，完成全部格式与值域校验后设置日志阈值。
Config loadConfig(const Options& o) {
    bool loaded = false;
    std::string text = readConfigFile(o, loaded);
    MiniJson mj(text);
    if (loaded) {
        if (!mj.parse()) throw CardError(3, "E_JSON", "config JSON syntax/top-level/duplicate-key error");
        if (mj.out.badType) throw CardError(3, "E_VERIFY", "config field must be string type");
    }
    // 四层合并 lambda：命令行 > 非空环境变量 > JSON 字符串字段 > 编译默认宏。
    auto pick = [&](int idx) -> std::wstring {
        if (o.hasCli[idx]) return o.cli[idx];
        std::wstring ev = envOrDefaultW(kFieldSpecs[idx].envName, L"");
        if (!ev.empty()) return ev;
        if (loaded && mj.out.present[idx]) return utf8ToWide(mj.out.vals[idx]);
        return asciiToWide(kFieldSpecs[idx].macroDefault);
    };
    Config c;
    c.clsid = normalizeClsid(pick(F_CLSID));
    c.providerDll = resolvePathW(pick(F_DLL), "provider_dll");
    c.amsiResultText = pick(F_RESULT);
    c.amsiResultInt = static_cast<int>(parseAmsiResult(c.amsiResultText));
    c.testScript = resolvePathW(pick(F_SCRIPT), "test_script");
    c.logFile = resolvePathW(pick(F_LOG), "log_file");
    c.logLevel = pick(F_LEVEL);
    std::string lvlNarrow = wideToUtf8(c.logLevel);
    int lvl = levelOf(lvlNarrow.c_str());
    if (lvl < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lvl;
    // 未知 JSON 字段只记字段名 WARN，不输出值（D02 3.1）。
    for (const auto& k : mj.out.unknownKeys)
        emitLog(2, "WARN", "config.load", 0, "unknown config field ignored: " + k);
    emitLog(1, "INFO", "config.loaded", 0, "config loaded: clsid=" + wideToUtf8(c.clsid) +
            " log_level=" + lvlNarrow + " json_loaded=" + (loaded ? "1" : "0"));
    return c;
}
```
条件：见卡头前提；命令行字符串由 `wmain` 以 UTF-16 传入，避免中文路径在窄 `argv`（ANSI 代码页）下乱码；`resolvePathW` 按管理器当前工作目录解析相对路径。
检测/噪声：读取显式配置文件产生只读文件打开；配置错误在进入任何注册表或进程动作前退出 1/3/4，`fatal` 日志由 `wmain` 统一写 `stderr`。

### 10. 权限预检、原值快照与 `--register` 写注册表

本段实现管理员提升检查 `isElevatedAdmin`（基于 `CheckTokenMembership` 对 Administrators 组的判断，非提升拆分令牌返回 false）、注册表原值只读快照与失败恢复 `restoreSnaps`，以及 `doRegister`。`doRegister` 先核对 `<PROVIDER_DLL>` 为 x64 PE，再拒绝未加 `--force` 覆盖指向其他 DLL 的既有同名 CLSID（防止误伤真实第三方 provider），随后调用第 7 段共享的 `writeRegistration`（内部即 `RegCreateKeyExW` 写 `HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}` 与 `HKCR\CLSID\{<CLSID>}\InprocServer32`），并回读核对。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 10/14 段：权限预检、原值快照与 --register 写注册表
// isElevatedAdmin：判断当前进程令牌是否启用 Administrators 组（提升后的管理员令牌才为 true）。
bool isElevatedAdmin() {
    BYTE sid[SECURITY_MAX_SID_SIZE]; DWORD sz = sizeof(sid);
    if (!CreateWellKnownSid(WinBuiltinAdministratorsSid, nullptr, sid, &sz)) return false;
    BOOL member = FALSE;
    if (!CheckTokenMembership(nullptr, sid, &member)) return false;
    return member == TRUE;
}
// KeySnap：单个注册表键写入前的快照（是否存在、原默认值、原 ThreadingModel），用于失败回滚与覆盖保护。
struct KeySnap {
    bool existed = false, hadDefault = false, hadThread = false;
    std::wstring defVal, threadVal;
};
// querySzRaw：在已打开的 HKEY 句柄上读取 REG_SZ 值；成功且类型为 REG_SZ/REG_EXPAND_SZ 返回 true。
bool querySzRaw(HKEY h, const wchar_t* name, std::wstring& out) {
    DWORD type = 0, cb = 0;
    LONG st = RegQueryValueExW(h, name, nullptr, &type, nullptr, &cb);
    if (st != NO_ERROR || (type != REG_SZ && type != REG_EXPAND_SZ) || cb == 0 || cb > 65536) return false;
    std::vector<wchar_t> buf(cb / sizeof(wchar_t) + 2, L'\0');
    st = RegQueryValueExW(h, name, nullptr, &type, reinterpret_cast<LPBYTE>(buf.data()), &cb);
    if (st != NO_ERROR) return false;
    out.assign(buf.data());  // 遇 NUL 截断，符合 REG_SZ 语义
    return true;
}
// readKeySnap：以 KEY_READ 只读打开键（绝不 RegCreateKeyEx），记录键与原值；不存在的键 existed=false。
void readKeySnap(HKEY root, const std::wstring& sub, REGSAM wowFlags, KeySnap& out) {
    out = KeySnap{};
    HKEY h = nullptr;
    LONG st = RegOpenKeyExW(root, sub.c_str(), 0, KEY_READ | wowFlags, &h);
    if (st == ERROR_FILE_NOT_FOUND || st == ERROR_PATH_NOT_FOUND) return;
    if (st != NO_ERROR) {
        if (st == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "registry read denied: " + wideToUtf8(sub));
        throw CardError(2, "E_INTERNAL", "RegOpenKeyExW failed: " + winErr(st));
    }
    out.existed = true;
    out.hadDefault = querySzRaw(h, nullptr, out.defVal);
    if (sub.find(L"InprocServer32") != std::wstring::npos) out.hadThread = querySzRaw(h, L"ThreadingModel", out.threadVal);
    RegCloseKey(h);
}
// keyPresent：只读判断键是否存在，供 --verify-load 与卸载复验使用；不创建任何键。
bool keyPresent(HKEY root, const std::wstring& sub, REGSAM wowFlags) {
    HKEY h = nullptr;
    LONG st = RegOpenKeyExW(root, sub.c_str(), 0, KEY_READ | wowFlags, &h);
    if (st != NO_ERROR) return false;
    RegCloseKey(h);
    return true;
}
// restoreOneSnap：按单个键快照恢复；原先不存在的键直接删树，原先存在的键恢复原默认值与原 ThreadingModel。
void restoreOneSnap(HKEY root, const std::wstring& sub, REGSAM wowFlags, const KeySnap& s) {
    if (!s.existed) { deleteRegTreeOk(root, sub); return; }
    DWORD disp = 0;
    if (s.hadDefault) setRegSzValue(root, sub, nullptr, s.defVal, KEY_WRITE | wowFlags, disp);
    if (sub.find(L"InprocServer32") != std::wstring::npos) {
        if (s.hadThread) setRegSzValue(root, sub, L"ThreadingModel", s.threadVal, KEY_WRITE | wowFlags, disp);
        else {
            HKEY h = nullptr;
            if (RegOpenKeyExW(root, sub.c_str(), 0, KEY_SET_VALUE | wowFlags, &h) == NO_ERROR) {
                RegDeleteValueW(h, L"ThreadingModel"); RegCloseKey(h);
            }
        }
    }
}
// restoreSnaps：对 --register 触及的 3 个键执行快照恢复（HKLM Providers 键、HKCR CLSID 根键、InprocServer32 键）。
void restoreSnaps(const std::wstring& clsidW, const KeySnap& amsi, const KeySnap& clsid, const KeySnap& inproc) {
    restoreOneSnap(HKEY_LOCAL_MACHINE, amsiProviderSubKey(clsidW), KEY_WOW64_64KEY, amsi);
    std::wstring comSub = comClsidSubKey(clsidW);
    restoreOneSnap(HKEY_CLASSES_ROOT, comSub, 0, clsid);
    restoreOneSnap(HKEY_CLASSES_ROOT, comSub + L"\\InprocServer32", 0, inproc);
}
// mapRegFailure：把注册表 Win32 错误映射为 D02 CardError（5/权限拒绝 -> 4 E_PERM；其余写失败 -> 2 E_INTERNAL）。
[[noreturn]] void throwRegFailure(LONG st, const char* step) {
    if (st == ERROR_ACCESS_DENIED || st == ERROR_PRIVILEGE_NOT_HELD)
        throw CardError(4, "E_PERM", std::string(step) + " failed: " + winErr(st));
    throw CardError(2, "E_INTERNAL", std::string(step) + " failed: " + winErr(st));
}
// samePathText：不区分大小写比较两个路径字符串（已解析全路径）。
bool samePathText(const std::wstring& a, const std::wstring& b) { return wideToLower(a) == wideToLower(b); }
// doRegister：执行 --register。先校验权限与 DLL 位数，再快照防误覆盖，最后 RegCreateKeyExW 写键并回读核对。
int doRegister(const Config& c, const Options& o) {
    if (!isElevatedAdmin()) throw CardError(4, "E_PERM", "--register requires elevated administrator token (HKLM/HKCR write would fail with ERROR_ACCESS_DENIED)");
    if (!fileExistsW(c.providerDll)) throw CardError(1, "E_NOT_FOUND", "provider DLL not found: " + wideToUtf8(c.providerDll));
    USHORT machine = 0;
    if (!isAmd64Pe(c.providerDll, machine))
        throw CardError(3, "E_VERIFY", "provider DLL is not x64 PE32+; skipping write to avoid 0x8007000E/0x800700C1");
    std::wstring amsiSub = amsiProviderSubKey(c.clsid), comSub = comClsidSubKey(c.clsid);
    KeySnap sAmsi, sClsid, sInproc;
    readKeySnap(HKEY_LOCAL_MACHINE, amsiSub, KEY_WOW64_64KEY, sAmsi);
    readKeySnap(HKEY_CLASSES_ROOT, comSub, 0, sClsid);
    readKeySnap(HKEY_CLASSES_ROOT, comSub + L"\\InprocServer32", 0, sInproc);
    emitLog(1, "INFO", "reg.precheck", 0, "precheck passed: elevated=1 x64_pe=1 prior_clsid_key=" +
            std::to_string(sInproc.existed ? 1 : 0));
    // 覆盖保护：若 InprocServer32 默认值已指向另一个 DLL 路径且未显式 --force，拒绝改写，防劫持真实安全产品。
    if (sInproc.hadDefault && !samePathText(sInproc.defVal, c.providerDll) && !o.force)
        throw CardError(3, "E_VERIFY", "CLSID InprocServer32 already points to another DLL; use a fresh lab CLSID or --force");
    int steps = 0; DWORD createdMask = 0;
    LONG st = writeRegistration(c.clsid, c.providerDll, steps, &createdMask);
    if (st != NO_ERROR) {
        // 写键中途失败（如 HKLM 成功而后续被拒）：立即按写入前快照回滚，避免半注册残留。
        emitLog(2, "WARN", "reg.rollback", 4, "registration failed mid-way; restoring snapshots", winErr(st).c_str());
        restoreSnaps(c.clsid, sAmsi, sClsid, sInproc);
        throwRegFailure(st, "writeRegistration");
    }
    // 回读核对 InprocServer32 默认值与 ThreadingModel，确认写入生效而非被视图重定向到别处。
    KeySnap verify;
    readKeySnap(HKEY_CLASSES_ROOT, comSub + L"\\InprocServer32", 0, verify);
    if (!verify.hadDefault || !samePathText(verify.defVal, c.providerDll) ||
        (verify.hadThread && wideToLower(verify.threadVal) != L"both") || !verify.hadThread)
        throw CardError(3, "E_VERIFY", "registry read-back mismatch after write");
    emitLog(1, "INFO", "reg.key_written", 0, "HKCR InprocServer32 default and ThreadingModel verified; steps=" + std::to_string(steps));
    emitLog(1, "INFO", "reg.registered", 0, "registration completed for CLSID " + wideToUtf8(c.clsid));
    std::printf("register ok: clsid=%s amsi_key_present=%d\n", wideToUtf8(c.clsid).c_str(),
                keyPresent(HKEY_LOCAL_MACHINE, amsiSub, KEY_WOW64_64KEY) ? 1 : 0);
    return 0;
}
```
条件：见卡头前提；`--register` 必须由提升的管理员运行（管理员写 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 与 `HKCR\CLSID`）；写前可手工备份 `reg export "HKLM\SOFTWARE\Microsoft\AMSI\Providers" backup_providers.reg` 与 `reg export "HKCR\CLSID\{<CLSID>}" backup_clsid.reg`；本段只用本卡选定 `<CLSID>` 子键，绝不改名或删除 `Providers` 下其他既有 provider 子键。
检测/噪声：产生 Sysmon 12（新建 `Providers\{GUID}`、`CLSID\{GUID}` 键时的 RegistryEvent；`TargetObject` 含 `SOFTWARE\Microsoft\AMSI\Providers\` 可命中库内 `include_amsi_provider_changes.xml` 方向）、Sysmon 13（`InprocServer32` 默认值、`ThreadingModel`、`Providers\{GUID}` 默认值写入）以及 Security 4657（若配置注册表值 SACL）；写进程 `amsi_lab_mgr.exe` 自身可由 Sysmon 1/4688 关联命令行中的 `--register` 与 `<CLSID>`。

### 11. `--unregister`：删除注册表键并调用 `regsvr32 /u`

本段实现卸载流程：先直接运行 `<System32>\regsvr32.exe /u /s "<PROVIDER_DLL>"`（调用 DLL 的 `DllUnregisterServer` 删除键；`/s` 静默避免模态弹窗卡脚本；使用 `GetSystemDirectoryW` 取系统目录全路径防 PATH 劫持），再由管理器显式执行 `RegDeleteTreeW` 删除 `HKLM` Providers 键与 `HKCR\CLSID` 键（兜底 `DllRegisterServer` 与注册值不一致残留或 `regsvr32` 部分失败的情况），最后只读核对键已不存在。`regsvr32` 退出码非 0 但两键最终已删除干净时记 WARN 并返回 0（以注册表终态为准）；若 DLL 文件已被提前删掉，跳过 `regsvr32` 只清键并记 WARN。`--unregister` 只删注册表，不强杀任何脚本宿主，也不立即删除 `<PROVIDER_DLL>` 文件（文件删除步骤见收尾清理）。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 11/14 段：--unregister 删除键并调用 regsvr32 /u
// runRegsvrUninstall：调用 System32\regsvr32.exe /u /s 执行 DLL 自卸载导出。
// 输入 DLL 全路径与输出进程退出码；CreateProcess/等待失败或超时抛 CardError，仅对本次自建的 regsvr32 子进程兜底终止。
void runRegsvrUninstall(const std::wstring& dllPath, DWORD& exitCode) {
    wchar_t sysDir[MAX_PATH] = {};
    if (!GetSystemDirectoryW(sysDir, MAX_PATH))
        throw CardError(2, "E_INTERNAL", "GetSystemDirectoryW failed");
    // 用系统目录绝对路径定位 regsvr32.exe，避免当前目录或 PATH 中的同名程序被调用。
    std::wstring regsvrExe = std::wstring(sysDir) + L"\\regsvr32.exe";
    std::wstring cmdLine = L"\"" + regsvrExe + L"\" /u /s \"" + dllPath + L"\"";
    // CreateProcessW 要求 lpCommandLine 可写，复制到 vector<wchar_t> 并以 NUL 结尾。
    std::vector<wchar_t> cmdBuf(cmdLine.begin(), cmdLine.end());
    cmdBuf.push_back(L'\0');
    STARTUPINFOW si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(regsvrExe.c_str(), cmdBuf.data(), nullptr, nullptr, FALSE,
                             0, nullptr, nullptr, &si, &pi);
    if (!ok) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "CreateProcessW regsvr32 failed: " + winErr(e));
    }
    emitLog(1, "INFO", "regsvr32.run", 0, "started regsvr32 /u /s against provider DLL path (args fixed, no user shell)");
    // 30 秒超时兜底：DllUnregisterServer 正常仅删两个键应在毫秒级完成。
    DWORD waitRc = WaitForSingleObject(pi.hProcess, 30000);
    if (waitRc == WAIT_TIMEOUT) {
        // 只终止本函数刚创建的 regsvr32 进程句柄对应的子进程，不触碰其他系统进程。
        TerminateProcess(pi.hProcess, 1);
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        throw CardError(2, "E_TIMEOUT", "regsvr32 /u timed out after 30000 ms");
    }
    if (waitRc != WAIT_OBJECT_0) {
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        throw CardError(2, "E_INTERNAL", "WaitForSingleObject on regsvr32 failed");
    }
    exitCode = 0;
    if (!GetExitCodeProcess(pi.hProcess, &exitCode)) {
        CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
        throw CardError(2, "E_INTERNAL", "GetExitCodeProcess on regsvr32 failed");
    }
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
}
// doUnregister：执行 --unregister 完整卸载链并核对两键均不存在；成功返回 0。
int doUnregister(const Config& c) {
    // 预检管理员权限：删除 HKLM\SOFTWARE\Microsoft\AMSI\Providers 子键需要管理员，提前给出明确 E_PERM 而非半途失败。
    if (!isElevatedAdmin()) throw CardError(4, "E_PERM", "--unregister requires elevated administrator token");
    DWORD regsvrExit = 0;
    bool ranRegsvr = false;
    if (fileExistsW(c.providerDll)) {
        // 文件仍存在时先走标准 regsvr32 /u 卸载链，让 DllUnregisterServer 自行清理。
        runRegsvrUninstall(c.providerDll, regsvrExit);
        ranRegsvr = true;
        emitLog(regsvrExit == 0 ? 1 : 2, regsvrExit == 0 ? "INFO" : "WARN", "regsvr32.done",
                regsvrExit == 0 ? 0 : 2, "regsvr32 /u finished; exit_code=" + std::to_string(regsvrExit));
    } else {
        // 文件已被外部提前删除时 regsvr32 无法 LoadLibrary 该 DLL，跳过并依靠下面的显式注册表删除。
        emitLog(2, "WARN", "regsvr32.run", 1, "provider DLL file missing; skip regsvr32 and delete registry keys directly");
    }
    // 显式删除两处键树（HKLM Providers 列表键与 HKCR CLSID 整棵子树），保证即使 regsvr32 部分失败也能收敛。
    LONG st = deleteRegistration(c.clsid);
    if (st != NO_ERROR) throwRegFailure(st, "deleteRegistration");
    // 只读核对：两个键都必须查不到，才算卸载成功。
    bool amsiStill = keyPresent(HKEY_LOCAL_MACHINE, amsiProviderSubKey(c.clsid), KEY_WOW64_64KEY);
    bool clsidStill = keyPresent(HKEY_CLASSES_ROOT, comClsidSubKey(c.clsid), 0);
    emitLog(amsiStill || clsidStill ? 3 : 1, amsiStill || clsidStill ? "ERROR" : "INFO",
            "reg.delete", (amsiStill || clsidStill) ? 3 : 0,
            std::string("registry cleanup checked: amsi_key_present=") + (amsiStill ? "1" : "0") +
            " clsid_key_present=" + (clsidStill ? "1" : "0"));
    if (amsiStill || clsidStill)
        throw CardError(3, "E_VERIFY", "registry keys still present after unregister");
    if (ranRegsvr && regsvrExit != 0)
        emitLog(2, "WARN", "regsvr32.done", 0, "regsvr32 exit was non-zero but registry keys verified absent; treated as clean state");
    std::printf("unregister ok: clsid=%s amsi_key_present=0 clsid_key_present=0 regsvr32_exit=%lu\n",
                wideToUtf8(c.clsid).c_str(), static_cast<unsigned long>(regsvrExit));
    // 提示调用方：已运行宿主仍缓存旧 provider 对象，需关闭宿主后才能彻底释放 DLL 文件占用。
    emitLog(1, "INFO", "reg.delete", 0, "close running script hosts to release mapped DLL before deleting the file");
    return 0;
}
```
条件：见卡头前提；`--unregister` 需管理员令牌；DLL 文件仍存在时 `regsvr32 /u` 会加载该 DLL 并执行 `DllUnregisterServer`（因此 `DllGetClassObject` 所依赖的 COM 环境正常）；即使 `DllUnregisterServer` 因任何原因失败，后续显式 `deleteRegistration` 也会兜底删键。
检测/噪声：产生 `regsvr32.exe` 进程创建（Sysmon 1、Security 4688，命令行含 `/u /s` 与 `<PROVIDER_DLL>`）；加载 DLL 时产生 Sysmon 7（`regsvr32.exe` 作为 `Image`）；`RegDeleteTreeW` 删除键/值产生 Sysmon 12（`RegistryObjectDelete`/`RegistryKeyDelete`/`RegistryValueDelete`，事件子类型名以目标 Sysmon schema 为准）与 4657（若配置 SACL）；与安装期写入事件构成成对时间线。

### 12. 测试脚本生成与宿主启动辅助函数

本段实现 `--write-test-script` 对应的 `doWriteScript`（写无害 ASCII `.ps1`/`.vbs` 测试脚本，末尾带约 4 秒驻留让管理器有时间做模块快照，未加 `--force` 不覆盖既有文件），以及宿主全路径解析 `hostExePath`（固定取 `System32` 下的 64 位宿主）与临时环境变量守卫 `EnvVarSaver`（`CreateProcessW` 后立即恢复原进程环境）。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 12/14 段：测试脚本生成与宿主启动辅助函数
// endsWithLower：不区分大小写判断路径扩展名后缀；用于匹配脚本格式与脚本宿主。
bool endsWithLower(const std::wstring& path, const wchar_t* suffix) {
    std::wstring p = wideToLower(path), s = wideToLower(suffix);
    return p.size() >= s.size() && p.compare(p.size() - s.size(), s.size(), s) == 0;
}
// doWriteScript：生成无害教学触发脚本；纯 ASCII 内容避免 PowerShell 5.1 对无 BOM UTF-8 中文解码歧义。
// 失败分支：扩展名非 .ps1/.vbs 抛 E_ARG(1)；文件已存在且未 --force 抛 E_VERIFY(3)；写文件失败按权限/系统错误分类。
int doWriteScript(const Config& c, const Options& o) {
    bool isVbs = endsWithLower(c.testScript, L".vbs");
    if (!isVbs && !endsWithLower(c.testScript, L".ps1"))
        throw CardError(1, "E_ARG", "test_script extension must be .ps1 or .vbs");
    std::string content = isVbs
        ? "WScript.Echo \"CSKF R-C2X-193 AMSI lab trigger\"\r\nWScript.Sleep 4000\r\nWScript.Echo \"CSKF lab script done\"\r\n"
        : "$ErrorActionPreference = 'Continue'\nWrite-Output 'CSKF R-C2X-193 AMSI lab trigger'\nStart-Sleep -Milliseconds 4000\nWrite-Output 'CSKF lab script done'\n";
    HANDLE h = CreateFileW(c.testScript.c_str(), GENERIC_WRITE, FILE_SHARE_READ, nullptr,
                           o.force ? CREATE_ALWAYS : CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_EXISTS || e == ERROR_ALREADY_EXISTS)
            throw CardError(3, "E_VERIFY", "test script exists; pass --force to overwrite");
        throwRegFailure(e, "CreateFileW(test_script)");
    }
    DWORD written = 0;
    BOOL ok = WriteFile(h, content.data(), static_cast<DWORD>(content.size()), &written, nullptr);
    CloseHandle(h);
    if (!ok || written != content.size())
        throw CardError(2, "E_INTERNAL", "WriteFile test_script incomplete");
    emitLog(1, "INFO", "script.written", 0, "harmless lab trigger script written", nullptr,
            static_cast<long long>(written));
    std::printf("write-test-script ok: path=%s bytes=%lu\n", wideToUtf8(c.testScript).c_str(),
                static_cast<unsigned long>(written));
    return 0;
}
// hostExePath：用 GetSystemDirectoryW 拼出 x64 系统宿主全路径；本进程为 x64，故拿到的是 64 位 System32。
std::wstring hostExePath(const std::wstring& kind) {
    wchar_t sysDir[MAX_PATH] = {};
    if (!GetSystemDirectoryW(sysDir, MAX_PATH)) throw CardError(2, "E_INTERNAL", "GetSystemDirectoryW failed");
    std::wstring p = kind == L"cscript"
        ? std::wstring(sysDir) + L"\\cscript.exe"
        : std::wstring(sysDir) + L"\\WindowsPowerShell\\v1.0\\powershell.exe";
    if (!fileExistsW(p)) throw CardError(1, "E_NOT_FOUND", "script host executable missing: " + wideToUtf8(p));
    return p;
}
// EnvVarSaver：RAII 临时设置进程环境变量；析构恢复原值或删除，用于让子进程继承 provider 需要的参数。
struct EnvVarSaver {
    std::wstring name, oldVal; bool hadOld = false;
    EnvVarSaver(const wchar_t* n, const std::wstring& newVal) : name(n) {
        wchar_t buf[32768]; DWORD len = GetEnvironmentVariableW(name.c_str(), buf, 32768);
        if (len > 0 && len < 32768) { hadOld = true; oldVal.assign(buf, len); }
        SetEnvironmentVariableW(name.c_str(), newVal.c_str());
    }
    ~EnvVarSaver() {
        if (hadOld) SetEnvironmentVariableW(name.c_str(), oldVal.c_str());
        else SetEnvironmentVariableW(name.c_str(), nullptr);
    }
};
```
条件：见卡头前提；`--write-test-script` 只在显式调用时写文件，目标父目录须已存在；脚本内容固定为无害回显与 `Start-Sleep`/`WScript.Sleep` 驻留，不含网络访问或下载；`--force` 仅覆盖测试者明确指定的 `<TEST_SCRIPT>` 路径。
检测/噪声：写 `<TEST_SCRIPT>` 时产生文件创建（Sysmon 11 `FileCreate`，`TargetFilename` 指向 `.ps1` 或 `.vbs`；重定向覆盖时目标已存在记 FileCreate 或文件修改审计），并输出 `script.written` 自产日志；`hostExePath` 只读查询 `GetFileAttributesW` 不执行任何宿主。

### 13. `--verify-load` 新起宿主、模块列表与扫描日志核对

本段实现 `isModuleInHost`（`CreateToolhelp32Snapshot` + `Module32FirstW`/`Module32NextW` 按全路径核对 `<PROVIDER_DLL>` 并顺带查 `amsi.dll`）、`countScanEventsInLog`（只读统计 `<LOG_FILE>` 尾部 `provider.scan` 条数）与 `doVerifyLoad`（校验扩展名与 `--host` 匹配、确认 `<PROVIDER_DLL>` 为 x64 PE，在 `CreateProcessW` 作用域内注入 `CSKF_LOG_FILE`/`CSKF_AMSI_RESULT`，轮询模块列表并等待测试脚本自然退出）。超时只终止本次自建子进程句柄，绝不碰其他进程。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 13/14 段：新起宿主模块核对与扫描日志统计
// isModuleInHost：对指定 PID 拍模块快照，查找 <PROVIDER_DLL> 完整路径并顺带检查 amsi.dll 是否在列。
// 返回是否找到目标 provider DLL；快照创建失败（如进程刚退出或权限瞬时失败）返回 false，由上层轮询重试。
bool isModuleInHost(DWORD pid, const std::wstring& dllPath, bool& amsiLoaded, bool& snapshotOk) {
    amsiLoaded = false; snapshotOk = false;
    HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPMODULE, pid);
    if (snap == INVALID_HANDLE_VALUE) return false;
    snapshotOk = true;
    MODULEENTRY32W me{}; me.dwSize = sizeof(me);
    bool found = false;
    std::wstring want = wideToLower(dllPath);
    if (Module32FirstW(snap, &me)) {
        do {
            std::wstring modPath = wideToLower(me.szExePath);
            std::wstring modName = wideToLower(me.szModule);
            if (modPath == want) found = true;
            if (modName == L"amsi.dll") amsiLoaded = true;
        } while (Module32NextW(snap, &me));
    }
    CloseHandle(snap);
    return found;
}
// countScanEventsInLog：只读统计 <LOG_FILE> 末尾最多 256 KiB 中 provider.scan 记录出现次数；文件不可读返回 -1。
int countScanEventsInLog(const std::wstring& path) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                           nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) return -1;
    LARGE_INTEGER size{}; GetFileSizeEx(h, &size);
    ULONGLONG readSize = size.QuadPart > 262144 ? 262144 : static_cast<ULONGLONG>(size.QuadPart);
    std::string tail(static_cast<size_t>(readSize), '\0');
    DWORD got = 0;
    LARGE_INTEGER off{}; off.QuadPart = size.QuadPart - static_cast<LONGLONG>(readSize);
    bool ok = readSize > 0 && SetFilePointerEx(h, off, nullptr, FILE_BEGIN) &&
              ReadFile(h, &tail[0], static_cast<DWORD>(readSize), &got, nullptr);
    CloseHandle(h);
    if (!ok) return -1;
    tail.resize(got);
    const std::string needle = "\"event\":\"provider.scan\"";
    int count = 0; size_t pos = 0;
    while ((pos = tail.find(needle, pos)) != std::string::npos) { ++count; pos += needle.size(); }
    return count;
}
// doVerifyLoad：新起脚本宿主运行 <TEST_SCRIPT>，核对模块列表与 Scan 日志；成功返回 0。
int doVerifyLoad(const Config& c, const Options& o) {
    // 宿主与脚本格式匹配检查：powershell 对应 .ps1，cscript 对应 .vbs。
    if (o.hostKind == L"cscript" && !endsWithLower(c.testScript, L".vbs"))
        throw CardError(1, "E_ARG", "--host cscript requires .vbs <TEST_SCRIPT>");
    if (o.hostKind != L"cscript" && !endsWithLower(c.testScript, L".ps1"))
        throw CardError(1, "E_ARG", "--host powershell requires .ps1 <TEST_SCRIPT>");
    if (!fileExistsW(c.testScript)) throw CardError(1, "E_ARG", "test script missing; run --write-test-script first");
    if (!fileExistsW(c.providerDll)) throw CardError(1, "E_NOT_FOUND", "provider DLL not found on disk");
    USHORT machine = 0;
    if (!isAmd64Pe(c.providerDll, machine))
        throw CardError(3, "E_VERIFY", "provider DLL is not x64 PE32+");
    bool amsiKeyThere = keyPresent(HKEY_LOCAL_MACHINE, amsiProviderSubKey(c.clsid), KEY_WOW64_64KEY);
    if (!amsiKeyThere) emitLog(2, "WARN", "host.modules", 3, "AMSI Providers key absent before spawn; host load expected to fail");
    std::wstring exe = hostExePath(o.hostKind);
    // 命令行中 -ExecutionPolicy Bypass 只作用于新起的这一个子进程作用域，不写任何策略注册表值。
    std::wstring cmd = o.hostKind == L"cscript"
        ? L"\"" + exe + L"\" //nologo \"" + c.testScript + L"\""
        : L"\"" + exe + L"\" -NoProfile -ExecutionPolicy Bypass -File \"" + c.testScript + L"\"";
    std::vector<wchar_t> cmdBuf(cmd.begin(), cmd.end()); cmdBuf.push_back(L'\0');
    STARTUPINFOW si{}; si.cb = sizeof(si); PROCESS_INFORMATION pi{};
    BOOL spawned = FALSE;
    // 仅在大括号作用域内改环境变量，CreateProcessW 返回后立即由 RAII 恢复原环境。
    {
        EnvVarSaver e1(L"CSKF_LOG_FILE", c.logFile);
        EnvVarSaver e2(L"CSKF_AMSI_RESULT", c.amsiResultText);
        spawned = CreateProcessW(exe.c_str(), cmdBuf.data(), nullptr, nullptr, FALSE,
                                 CREATE_UNICODE_ENVIRONMENT, nullptr, nullptr, &si, &pi);
        if (!spawned) {
            DWORD e = GetLastError();
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "CreateProcessW script host failed: " + winErr(e));
        }
    }
    emitLog(1, "INFO", "host.spawned", 0, "fresh script host started for load verification: host=" + wideToUtf8(o.hostKind));
    // 轮询窗口：宿主测试脚本驻留约 4 秒，默认 timeoutMs=20000 足够在窗口内拍到模块。
    ULONGLONG startTick = GetTickCount64(), deadline = startTick + o.timeoutMs;
    bool found = false, amsiLoaded = false, snapshotOk = false, childExitedEarly = false;
    while (GetTickCount64() < deadline) {
        found = isModuleInHost(pi.dwProcessId, c.providerDll, amsiLoaded, snapshotOk);
        if (found) break;
        DWORD wr = WaitForSingleObject(pi.hProcess, 100);
        if (wr == WAIT_OBJECT_0) { childExitedEarly = true; break; }
        if (wr == WAIT_FAILED) break;
    }
    if (found) {
        // 已找到模块后等待测试脚本自然结束（驻留结束退出进程），避免强杀导致 DLL 映射滞留或日志未写完。
        ULONGLONG now = GetTickCount64();
        DWORD remain = now >= deadline ? 1000 : static_cast<DWORD>(deadline - now) + 5000;
        DWORD wr = WaitForSingleObject(pi.hProcess, remain);
        if (wr != WAIT_OBJECT_0) {
            // 超时只终止本次自建子进程句柄对应的宿主，绝不触碰其他进程。
            TerminateProcess(pi.hProcess, 2);
            CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
            throw CardError(2, "E_TIMEOUT", "host stayed alive after module check; terminated own lab child");
        }
    }
    DWORD childExit = 0;
    GetExitCodeProcess(pi.hProcess, &childExit);
    CloseHandle(pi.hThread); CloseHandle(pi.hProcess);
    int scanEvents = countScanEventsInLog(c.logFile);
    emitLog(found ? 1 : 3, found ? "INFO" : "ERROR", "host.modules", found ? 0 : 3,
            std::string("module check: provider_loaded=") + (found ? "1" : "0") +
            " amsi_dll_loaded=" + (amsiLoaded ? "1" : "0") +
            " exited_early=" + (childExitedEarly ? "1" : "0") +
            " child_exit=" + std::to_string(childExit) + " scan_log_events=" + std::to_string(scanEvents));
    if (!found)
        throw CardError(3, "E_VERIFY", "provider DLL not in fresh host module list; check HKCR InprocServer32, DLL bitness and host exit code");
    emitLog(1, "INFO", "load.verified", 0, "provider DLL found in fresh host module list", nullptr, scanEvents > 0 ? scanEvents : 0);
    std::printf("verify-load ok: clsid=%s provider_loaded=1 amsi_dll_loaded=%d scan_log_events=%d child_exit=%lu\n",
                wideToUtf8(c.clsid).c_str(), amsiLoaded ? 1 : 0, scanEvents, static_cast<unsigned long>(childExit));
    return 0;
}
```
条件：见卡头前提；`<TEST_SCRIPT>` 所在目录与 `<LOG_FILE>` 所在目录对子进程（非提升脚本宿主）可读/可写；子进程为新建 x64 宿主（若希望脚本块日志 4104 完整产生，需靶场已启用 PowerShell ScriptBlockLogging 策略）；不要把正在使用的生产脚本路径传给 `<TEST_SCRIPT>`。
检测/噪声：产生子进程创建（Sysmon 1、Security 4688：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File ...` 或 `cscript.exe //nologo ...`，父进程为 `amsi_lab_mgr.exe`）；宿主启动时加载 `amsi.dll` 与非系统路径 `<PROVIDER_DLL>` 触发 Sysmon 7 `ImageLoad`（`Image` 为宿主路径、`ImageLoaded` 为 `<PROVIDER_DLL>`、`Signed`/`SignatureStatus` 反映未签名或自签状态）；PowerShell 宿主在启用脚本块日志时产生 4104（含测试脚本文本，含 `Start-Sleep` 与回显字符串）及 PowerShell ETW `Amsi_Init` 状态事件。管理器轮询 `CreateToolhelp32Snapshot` 只是读取进程模块快照，不产生 Sysmon 10（`ProcessAccess` 针对 `OpenProcess` 特定掩码，Toolhelp 快照走内核快照机制，通常不产生 EID 10 告警）。

### 14. `--selftest` 只读自检、模式分发与 `wmain` 入口

本段实现默认 `--selftest`：只读检查系统与 DLL 的 x64 架构、只读查询注册表两处键是否存在及 `InprocServer32` 是否指向 `<PROVIDER_DLL>`，然后在**管理器自身进程**内走一次 `LoadLibraryExW → DllGetClassObject → IClassFactory::CreateInstance → DisplayName → Release → FreeLibrary` 链路（不写注册表、不起脚本宿主、不调用 `Scan`），最后输出 `selftest ok` 并以 0 退出。`run` 按互斥模式分发；`wmain` 负责 COM 初始化与统一异常到 D02 退出码的映射（`#ifndef CSKF_AMSI_BUILD_DLL` 保证编译 DLL 时无 `wmain`）。

```cpp
// AmsiProvider注册劫持与卸载.cpp 第 14/14 段：--selftest 只读自检、模式分发与 wmain 入口
// DllGetClassObject 导出函数指针类型；x64 WINAPI 即 __stdcall 统一展开为单个调用约定宏。
using PFN_DllGetClassObject = HRESULT (WINAPI*)(REFCLSID, REFIID, LPVOID*);
// doSelftest：只读自检；除加载 DLL 到管理器自身内存做 COM 激活外，不写注册表、不起子进程、不调用 Scan。
int doSelftest(const Config& c) {
    emitLog(1, "INFO", "selftest.begin", 0, "selftest begin (read-only registry, local COM activation only)");
    SYSTEM_INFO sys{}; GetNativeSystemInfo(&sys);
    if (sys.wProcessorArchitecture != PROCESSOR_ARCHITECTURE_AMD64)
        throw CardError(3, "E_VERIFY", "native OS is not x64");
    if (!fileExistsW(c.providerDll)) throw CardError(1, "E_NOT_FOUND", "provider DLL not found for selftest: " + wideToUtf8(c.providerDll));
    USHORT machine = 0;
    if (!isAmd64Pe(c.providerDll, machine)) throw CardError(3, "E_VERIFY", "provider DLL is not x64 PE32+");
    // 只读核对注册表当前状态：未注册时键不存在属正常，输出 present=0，自检仍可通过（自检不要求已注册）。
    bool amsiPresent = keyPresent(HKEY_LOCAL_MACHINE, amsiProviderSubKey(c.clsid), KEY_WOW64_64KEY);
    bool inprocPresent = keyPresent(HKEY_CLASSES_ROOT, comClsidSubKey(c.clsid) + L"\\InprocServer32", 0);
    int inprocMatch = 0;
    if (inprocPresent) {
        KeySnap snap;
        readKeySnap(HKEY_CLASSES_ROOT, comClsidSubKey(c.clsid) + L"\\InprocServer32", 0, snap);
        inprocMatch = (snap.hadDefault && samePathText(snap.defVal, c.providerDll)) ? 1 : 0;
    }
    // 本地进程内 COM 链路自检：验证导出、rclsid 匹配、IClassFactory、CreateInstance、DisplayName。
    HMODULE h = LoadLibraryExW(c.providerDll.c_str(), nullptr, LOAD_WITH_ALTERED_SEARCH_PATH);
    if (!h) throw CardError(3, "E_VERIFY", "LoadLibraryExW failed in manager process: " + winErr(GetLastError()));
    std::string dispName;
    try {
        auto pfn = reinterpret_cast<PFN_DllGetClassObject>(GetProcAddress(h, "DllGetClassObject"));
        if (!pfn) throw CardError(3, "E_VERIFY", "DllGetClassObject export not found in provider DLL");
        IClassFactory* cf = nullptr;
        HRESULT hr = pfn(guidFromText(c.clsid), IID_IClassFactory, reinterpret_cast<LPVOID*>(&cf));
        if (FAILED(hr) || !cf)
            throw CardError(3, "E_VERIFY", "DllGetClassObject failed (0x" + ([](HRESULT x){ char b[16]; std::snprintf(b,sizeof(b),"%08lX",static_cast<unsigned long>(x)); return std::string(b); })(hr) + "); check <CLSID> matches DLL CSKF_CLSID_DEFAULT macro");
        IAntimalwareProvider* prov = nullptr;
        hr = cf->CreateInstance(nullptr, __uuidof(IAntimalwareProvider), reinterpret_cast<void**>(&prov));
        if (FAILED(hr) || !prov) { if (prov) prov->Release(); cf->Release(); throw CardError(3, "E_VERIFY", "IClassFactory::CreateInstance(IAntimalwareProvider) failed"); }
        LPWSTR name = nullptr;
        hr = prov->DisplayName(&name);
        if (SUCCEEDED(hr) && name) dispName = wideToUtf8(name);
        if (name) CoTaskMemFree(name);
        prov->Release();
        cf->Release();
        if (FAILED(hr) || dispName.empty()) throw CardError(3, "E_VERIFY", "DisplayName returned failure or empty string");
    } catch (...) {
        // 任何异常分支都先释放模块与 COM 引用再向上抛，避免自检失败遗留 DLL 映射。
        FreeLibrary(h);
        throw;
    }
    FreeLibrary(h);
    emitLog(1, "INFO", "selftest.ok", 0, "selftest ok: local COM chain verified; registry untouched");
    std::printf("selftest info: clsid=%s amsi_key_present=%d inproc_present=%d inproc_match=%d display_name=%s\n",
                wideToUtf8(c.clsid).c_str(), amsiPresent ? 1 : 0, inprocPresent ? 1 : 0,
                inprocMatch, dispName.c_str());
    std::printf("selftest ok\n");
    return 0;
}
// run：解析参数 → 帮助早退 → 四层配置合并 → 按互斥模式分发；未指定模式默认走 MODE_SELFTEST。
int run(int argc, wchar_t** argv) {
    Options o = parseArgs(argc, argv);
    if (o.showHelp) { usage(); return 0; }
    Config c = loadConfig(o);
    switch (o.mode) {
        case MODE_REGISTER: return doRegister(c, o);
        case MODE_UNREGISTER: return doUnregister(c);
        case MODE_VERIFY_LOAD: return doVerifyLoad(c, o);
        case MODE_WRITE_SCRIPT: return doWriteScript(c, o);
        case MODE_SELFTEST: default: return doSelftest(c);
    }
}
#ifndef CSKF_AMSI_BUILD_DLL
// wmain：管理器进程入口（DLL 编译加 /DCSKF_AMSI_BUILD_DLL 时排除本函数）。
// 负责初始化 COM 套间（MTA，与 ThreadingModel=Both 及 FTM 封送器配合），并把三类异常映射到 D02 退出码。
int wmain(int argc, wchar_t** argv) {
    HRESULT hrInit = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    bool uninitCom = (hrInit == S_OK || hrInit == S_FALSE);
    if (FAILED(hrInit) && hrInit != RPC_E_CHANGED_MODE) {
        emitLog(3, "ERROR", "fatal", 2, "aborted: CoInitializeEx failed");
        return 2;
    }
    int rc = 0;
    try {
        rc = run(argc, argv);
    } catch (const CardError& e) {
        // 受控错误透传 CardError 的 D02 code（0–4）与短码，err 字段不含脚本全文或配置原文。
        emitLog(3, "ERROR", "fatal", e.code, "aborted", (std::string(e.shortCode) + ": " + e.detail).c_str());
        rc = e.code;
    } catch (const std::exception&) {
        // 标准库异常（如 bad_alloc、bad_cast）统一按内部错误退出 2（E_INTERNAL），不输出可能含路径的 what()。
        emitLog(3, "ERROR", "fatal", 2, "aborted: unexpected std exception", "E_INTERNAL: std::exception");
        rc = 2;
    } catch (...) {
        // 未知异常兜底退出 2，保证进程不会把非 0–4 的异常码暴露给外层脚本。
        emitLog(3, "ERROR", "fatal", 2, "aborted: unknown exception", "E_INTERNAL: unknown");
        rc = 2;
    }
    if (uninitCom) CoUninitialize();
    return rc;
}
#endif  // CSKF_AMSI_BUILD_DLL
```
条件：见卡头前提；`--selftest` 会把 `<PROVIDER_DLL>` 临时加载进管理器进程并调用其 `DisplayName`，因此 DLL 的 `DllMain` 必须无副作用（本卡 `DllMain` 只保存模块句柄，符合该约束）；若把自写其他 DLL 逻辑塞入 `DllMain` 或 `DisplayName`，自检就会执行它，须使用本卡自编译 DLL。
检测/噪声：`--selftest` 只读查询注册表（`RegOpenKeyExW(KEY_READ)` 不产生 Sysmon 12/13 写事件）并写 `selftest.begin`/`selftest.ok` 到 `stderr`；`LoadLibraryExW` 使管理器进程加载 `<PROVIDER_DLL>`，触发一次 Sysmon 7 `ImageLoad`（`Image` 为 `amsi_lab_mgr.exe` 而非脚本宿主，属预期自检行为）；`wmain` 的 `fatal` 按异常分类输出 `rc`（0–4）与 `err` 短码。

## 预期行为与失败分支

正常演示顺序（全部在隔离靶场虚拟机内、提升管理员执行管理器步骤，脚本宿主本身可由非提升测试用户新起）：

1. 编译：`cl /LD /DCSKF_AMSI_BUILD_DLL` 产出 `<PROVIDER_DLL>`（如 `C:\lab\amsi\amsi_lab_provider.dll`），普通 `cl` 产出 `amsi_lab_mgr.exe`；把示例 `cskf.json` 放到 `C:\lab\amsi\` 或当前目录。先运行 `amsi_lab_mgr.exe --selftest --config ...` 确认 `<PROVIDER_DLL>` 为 x64 PE 且本地 `DllGetClassObject → IClassFactory::CreateInstance → DisplayName` 通过（退出 0，`stdout` 末行 `selftest ok`）。
2. 生成测试脚本：`amsi_lab_mgr.exe --write-test-script --config ...`（`<TEST_SCRIPT>` 指向 `C:\lab\amsi\lab_trigger.ps1`，内容为回显 + 4 秒驻留的无害 ASCII 文本）。
3. 注册：`amsi_lab_mgr.exe --register --config ...` 在 `HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}` 写默认值 `CSKF Lab AMSI Provider`，在 `HKCR\CLSID\{<CLSID>}`（实际落 `HKLM\SOFTWARE\Classes\CLSID\{<CLSID>}`）写默认值与 `InprocServer32`（默认值 `<PROVIDER_DLL>`、`ThreadingModel=Both`），退出 0 并输出 `register ok`。
4. 新起宿主触发加载与核对：`amsi_lab_mgr.exe --verify-load --config ...` 新起 64 位 `powershell.exe`（或 `--host cscript` 配 `.vbs` 起 `cscript.exe`），子进程继承 `CSKF_LOG_FILE` 与 `CSKF_AMSI_RESULT`。宿主脚本引擎对 `<TEST_SCRIPT>` 内容触发 `AmsiScanBuffer` → `amsi.dll` 枚举 `Providers` 子键发现 `<CLSID>` → `CoCreateInstance` 按 `InprocServer32` 把 `<PROVIDER_DLL>` `LoadLibrary` 进宿主 → `DllGetClassObject(rclsid, ...)` → `IClassFactory::CreateInstance` 返回 `IAntimalwareProvider` → 调 `DisplayName` 与 `Scan` → `Scan` 向 `<LOG_FILE>` 追加 `provider.scan` JSONL 并写 `*result = <AMSI_RESULT>`（默认 `AMSI_RESULT_NOT_DETECTED=1`）→ 因返回 `NOT_DETECTED`，链上其他 provider（如 Defender `MpOav.dll`）继续扫描 → `CloseSession` 记录会话结束。管理器在宿主存活窗口内通过模块列表核对 `<PROVIDER_DLL>` 已载入，且宿主正常退出，退出 0 并输出 `verify-load ok`。**注意**：若靶场还有其他已注册 provider，链上其他 provider 会与本 provider 一起被调用；本卡结果只证明“本 provider 被加载并被调用”，不证明 Defender 被停用或绕过。对于 EICAR 或任何真实测试检出字符串，并存的真实杀软仍可能阻断——本卡测试脚本刻意只用无害字符串。
5. 卸载：`amsi_lab_mgr.exe --unregister --config ...` 先运行 `System32\regsvr32.exe /u /s "<PROVIDER_DLL>"`（执行 `DllUnregisterServer` 删两处键），再显式 `deleteRegistration` 兜底删两处键树，最后只读核对 `amsi_key_present=0`、`clsid_key_present=0` 并退出 0。也可直接用 `regsvr32.exe /u <PROVIDER_DLL>`（提升命令行，不加 `/s` 会弹窗显示卸载结果）完成卸载；关闭所有测试期间及先前已运行过的脚本宿主后，DLL 映射随之释放，才能无占用删除 `<PROVIDER_DLL>` 文件。

| 场景 | 预期行为或失败结果 | 退出码 / 返回码与日志 |
| --- | --- | --- |
| 不带模式参数或 `--selftest` | 只读检查 OS/DLL 位数、只读查两键存在性、本进程 `LoadLibraryExW` + `DllGetClassObject` + `CreateInstance` + `DisplayName` 后释放；不写注册表、不起宿主、不调 `Scan`；未注册时输出 `amsi_key_present=0` 仍为正常 | 0（`E_OK`，`selftest.ok`）；缺 DLL 1（`E_NOT_FOUND`）；位数不符或本地 COM 失败 3（`E_VERIFY`） |
| `<CLSID>` 在管理器配置与 DLL 编译宏 `CSKF_CLSID_DEFAULT` 不一致 | 本地自检 `DllGetClassObject` 收到管理器 `<CLSID>` 与 DLL 编译值比对失败返回 `CLASS_E_CLASSNOTAVAILABLE`（`0x80040111`）；注册表中虽能枚举该子键，但宿主 `CoCreateInstance` 也会拿到同类失败而跳过本 provider | 自检 3（`E_VERIFY`）；宿主内由 AMSI 聚合逻辑容错处理（不自报阻断） |
| `--write-test-script` 成功 / 目标已存在未加 `--force` | 写入 `.ps1` 或 `.vbs` 无害 ASCII 脚本；已存在时拒绝覆盖 | 成功 0；已存在未加 `--force` 3（`E_VERIFY`）；扩展名非 `.ps1`/`.vbs` 1（`E_ARG`） |
| `--register` 或 `--unregister` 未提升管理员运行 | 预检 `isElevatedAdmin` 为 false 直接拒绝；若绕过预检，`RegCreateKeyExW`/`RegSetValueExW`/`RegDeleteTreeW` 对 `HKLM` 或机器级 `HKCR` 返回 `ERROR_ACCESS_DENIED`（5），DLL 自注册 `DllRegisterServer` 返回 `HRESULT_FROM_WIN32(5)` = **`0x80070005`**，`regsvr32` 报模块加载/调用失败非零退出 | 管理器退出 4（`E_PERM`）；DLL 导出返回 `0x80070005`（不会误写半注册项，管理器侧中途失败已按快照回滚） |
| `<PROVIDER_DLL>` 不存在 / 非 x64 PE（如误传 x86 DLL） | 在写注册表前或自检前拒绝；若外部绕过本工具手改注册表写入 x86 或损坏 DLL 到 64 位 `InprocServer32`，x64 宿主 `LoadLibrary`/`CoCreateInstance` 失败，典型表现为 **`0x8007000E`**（COM 激活返回的 `E_OUTOFMEMORY`/资源类错误映射之一，随系统实现而异）、**`0x800700C1`**（`ERROR_BAD_EXE_FORMAT`）或加载器 **`0xC000007B`**（`STATUS_INVALID_IMAGE_FORMAT`，`BAD_IMAGE` 类映像格式错误，可在 ProcMon/CI 日志中见） | 管理器缺文件 1（`E_NOT_FOUND`）、非 x64 3（`E_VERIFY`）；`regsvr32` 对位数不符 DLL 返回非零退出并提示加载失败（常见 HRESULT `0x8007000E` 或 `0x800700C1`） |
| 目标 `<CLSID>` 的 `InprocServer32` 已指向其他 DLL 且未给 `--force` | 防止误覆盖真实第三方 provider，`--register` 在快照后拒绝写入；`--force` 显式覆盖时中途失败按原快照恢复 | 3（`E_VERIFY`） |
| 注册/卸载配置格式或 JSON 非法 | 未知/缺值参数、坏 GUID、超长路径、`<AMSI_RESULT>` 试图设 `AMSI_RESULT_DETECTED` 或阻断区间值均退出 1；JSON 语法/BOM/编码/重复键退出 3（`E_JSON`），字段类型非字符串退出 3（`E_VERIFY`） | 1（`E_ARG`）或 3（`E_JSON`/`E_VERIFY`），不碰注册表 |
| `--verify-load` 成功 | 新起 x64 宿主模块快照中出现 `<PROVIDER_DLL>` 完整路径，`amsi.dll` 亦加载，宿主正常退出；`<LOG_FILE>` 通常新增 `provider.scan` 记录（`scan_log_events` ≥1；若脚本引擎本次未触发扫描或写日志目录不可写则 `provider_loaded=1` 但 `scan_log_events` 为 0 或 -1） | 0（`E_OK`，`load.verified`） |
| `--verify-load` 找不到 provider 模块 | 新宿主提前退出或整个超时窗口内模块列表无 `<PROVIDER_DLL>`：常见原因是 `amsi.dll` 枚举缓存/宿主未触发扫描、`InprocServer32` 路径错误、位数不符加载失败（宿主侧 0x8007000E/0x800700C1/BAD_IMAGE）、`FeatureBits=0x2` 拦截未签名 DLL 或 32 位宿主读 `Wow6432Node` | 3（`E_VERIFY`，`host.modules` 记 `exited_early` 与 `child_exit`） |
| 注册/卸载后未重启宿主（注册表/提供程序缓存） | `amsi.dll` 在已初始化 AMSI 的宿主进程内缓存 provider 列表与 COM 对象：老 `powershell.exe`/`cscript.exe` 或长期驻留宿主（Office 等）不会加载新 provider 或释放已删注册项的 provider；**必须新起脚本宿主**，必要时重启长期驻留宿主进程或重启靶场系统 | 非程序错误码；观测为老进程模块列表不含新 DLL、仍调旧 provider 的 `Scan`；重启宿主后恢复 |
| `FeatureBits=0x2`（启用 Authenticode 检查）下用未签名/普通自签 DLL | Windows 10 1903+ 若管理员把 `FeatureBits` 设为 `0x2` 并受保护生效，未签名或未经 `/kp` 交叉签名验证的 provider DLL 可能被拒绝加载，宿主仍可由其他已签名 provider（如 Defender）继续扫描，不代表所有扫描失效 | 本卡管理器 `--verify-load` 表现为模块未载入退出 3（`E_VERIFY`）；`Microsoft-Windows-CodeIntegrity/Verbose` 3040/3041 给出缓存/签名状态记录（`Status` 字段见非零状态） |
| `--unregister` 执行 | 文件存在时先 `regsvr32 /u /s` 再显式删两处键并只读复验不存在；文件已不存在则跳过 `regsvr32` 直接清键；`regsvr32` 返回非零但两键确已不存在时记 WARN 仍返回 0；任何一步因权限删不掉键返回 4，删后仍残留返回 3 | 0（`E_OK`）；权限 4（`E_PERM`）；键残留 3（`E_VERIFY`）；`regsvr32` 超时或进程错误 2（`E_TIMEOUT`/`E_INTERNAL`） |

## 对应检测观测

以下观测点依据库内 [检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 第 2.3、2.5、2.6 节、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[T1112 注释](../../../../检测响应/EDR对抗与终端监控/T1112-注册表篡改与终端遥测削弱注释.md) 及库内 Sysmon 模块化配置 [include_amsi_provider_changes.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_amsi_provider_changes.xml) 整理。本卡证据状态为 `文档核对`，未在实机采集事件；字段名与事件子类型以目标 Windows 构建的 manifest 和 Sysmon schema（示例配置为 4.90）为准，具体规则名与阈值**写卡时回填**。

- **Sysmon 12 / 13 注册表新建与写入（核心早期信号）**：重点监控两个路径族——
  - `HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}`（含新建子键默认值 `REG_SZ = CSKF Lab AMSI Provider`）；32 位变体另见 `HKLM\SOFTWARE\WOW6432Node\Microsoft\AMSI\Providers\...`。
  - `HKCR\CLSID\{<CLSID>}\InprocServer32` 在 Sysmon `TargetObject` 中通常展开为 `HKLM\SOFTWARE\Classes\CLSID\{<CLSID>}\InprocServer32`（部分配置/工具显示 `HKCR\CLSID\...`，两者都纳入匹配），字段特征：值名空（默认值）`Details` 为非系统路径的 `<PROVIDER_DLL>`；另有一条 `TargetObject` 以 `\ThreadingModel` 结尾、`Details = Both` 的写入。
  - Sysmon 12 覆盖 `RegistryKeyCreate`/`RegistryKeyDelete`（部分新版本用 `EventType` 字段细分，如 `CreateKey`/`DeleteKey`/`SetValue`——以本地 Sysmon 配置 schema 字段为准），Sysmon 13 对应 `RegistryValueSet`；关键字段：`Image`（写入进程，本卡为 `amsi_lab_mgr.exe` 或 `regsvr32.exe`）、`TargetObject`、`Details`、`ProcessGuid`/`ProcessId`、`User`。库内 `include_amsi_provider_changes.xml` 已给出针对 `\SOFTWARE\Microsoft\AMSI\Providers\` 与 `\SOFTWARE\WOW6432Node\Microsoft\AMSI\Providers\` 的 include 规则示例（其上游 RuleGroup 标 `technique_id=T1685`，本卡按需求行主标 T1562.001/T1112，说明同一路径变更可被多个 ATT&CK 标签引用）。注意 `InprocServer32` 单独变化未必命中仅过滤 `Providers\` 的规则，因此规则需同时覆盖 `HKLM\SOFTWARE\Classes\CLSID\` 与 `HKCR\CLSID\` 下新增、且对应 `Providers` 列表同步新增的 CLSID，或比对 `Providers` 子键 GUID 是否在 `Software\Classes\CLSID` 有非系统路径 `InprocServer32`。
- **Security 4657、4688 与 Sysmon 1 关联**：
  - Security **4657**（Registry Value Modified，需对 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 与 `HKLM\SOFTWARE\Classes\CLSID` 配置 SACL「设置值」审核并启用注册表审核策略；未配置 SACL 时 4657 不产生，不能当作无行为）：含 `Object Name`/`Object Value Name`、`Old Value`/`New Value`（或 `New Value Type`）、`Process ID` 与调用者账户 SID。
  - Security **4688**（Process Creation）与 Sysmon 1（`ProcessCreate`）：捕获 `amsi_lab_mgr.exe --register ...`（命令行含 `--clsid`、`--provider-dll` 或配置文件路径）、`regsvr32.exe /u /s "<PROVIDER_DLL>"`（卸载时 `/u` 参数 + 非系统 DLL 路径）、新起测试宿主 `powershell.exe -NoProfile -ExecutionPolicy Bypass -File <TEST_SCRIPT>` 与 `cscript.exe //nologo <TEST_SCRIPT>`，以及父进程链（`amsi_lab_mgr.exe` 派生脚本宿主和 `regsvr32.exe`）。4688 的 `CommandLine` 依赖本地策略「在进程创建事件中包含命令行」启用，未启用时为空，需靠 Sysmon 1 `CommandLine` 补位。关联键：Sysmon `ProcessGuid` 比 4688 的十进制 `NewProcessId` 更抗 PID 复用，跨源关联用 `ProcessId`/`NewProcessId` + 时间窗口 + `ParentProcessId`/`Creator Process ID`。
  - **4624 联动**：Security **4624**（An account was successfully logged on）记录测试用户或管理员的登录会话（字段 `TargetUserName`、`TargetLogonId`、`LogonType`，如交互式 2 或远程交互式 10）。在虚拟机内按时间顺序把 4624 的 `TargetLogonId` 与 4688 的 `SubjectLogonId`（或 Sysmon 1/7 的 `LogonId`）关联，可区分：**提升管理员会话**写入了 HKLM/HKCR provider 注册（如管理员交互登录或 RunAs 产生的 `TargetLogonId`），随后同一主机上**普通用户会话**启动了脚本宿主并触发非系统 provider DLL 加载；这有助于把「管理员写持久化配置」与「普通用户进程触发加载」串成同一攻击/测试链。若脚本宿主由服务或计划任务启动，`LogonType` 会变为 5 或 4，同样可借 `TargetLogonId` 关联。
- **非系统 provider DLL 载入脚本宿主（Sysmon 7 ImageLoad）**：`amsi.dll` 在 `powershell.exe`/`cscript.exe`（以及任何调用 AMSI 的宿主，如 `wscript.exe`、`mshta.exe`、`pwsh.exe`、Office 进程）内加载 `<PROVIDER_DLL>` 时产生 **Sysmon 7**。关键字段：`Image`（宿主完整路径，如 `...\System32\WindowsPowerShell\v1.0\powershell.exe`）、`ImageLoaded`（本卡为 `C:\lab\amsi\amsi_lab_provider.dll` 等非 `System32`、非已安装杀软目录路径）、`Signed`（未签名通常为 `false`）、`Signature`/`SignatureStatus`（自签证书链不受信时的签名状态）、`Hashes`、`ProcessGuid`/`ProcessId`、`User`。异常判据：脚本宿主或脚本引擎派生进程加载了未签名或自签、位于临时目录/用户可写目录/靶场目录的 DLL，且时间紧随同一宿主或全机 `Providers` 键新增之后；同时同一宿主通常还会加载 `amsi.dll`（应在 `System32`，若 `amsi.dll` 从非系统目录加载则指向另一类 DLL 搜索顺序劫持，本卡不改 `amsi.dll` 路径）。前提：Sysmon 配置启用了 `ImageLoad` 采集并包含非签名/非系统路径过滤（Sysmon 默认规则集并非总是全量记录所有 DLL，部署检测前须核对 `<ImageLoad>` 过滤条件）。
- **4104 脚本块日志与 PowerShell/Defender 日志联动**：启用 PowerShell ScriptBlockLogging（组策略或注册表 `HKLM\SOFTWARE\Policies\Microsoft\Windows\PowerShell\ScriptBlockLogging` `EnableScriptBlockLogging=1`）后，`Microsoft-Windows-PowerShell/Operational` 的 **4104**（`CreateScriptblock text`）记录 `<TEST_SCRIPT>` 的脚本块文本（本卡为 `Write-Output 'CSKF R-C2X-193 AMSI lab trigger'` 与 `Start-Sleep -Milliseconds 4000`），字段含 `ScriptBlockId`、`ScriptBlockText`、`Path`（脚本文件路径）、`MessageNumber`/`MessageTotal`。用 4104 的宿主 `ProcessId` 和时间戳与 Sysmon 7（非系统 DLL 载入）及 4103/400 引擎事件对齐，可确认「脚本内容被交给 AMSI 的时刻」与「provider DLL 被载入的时刻」接近。局限：`cscript.exe` 执行 VBScript 不走 PowerShell 引擎，**不产生 4104**，只能靠 4688/Sysmon 1、Sysmon 7、Sysmon 12/13 与 provider 自身日志/扫描行为观测；4104 也可能被截成多段（`MessageNumber` 拼接），且只证明脚本被提交给引擎，不证明被拦截。PowerShell ETW `Amsi_Init` 状态事件（见 [检测映射](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md) 2.1）可辅助观察 `AmsiInitialize` 是否成功。若测试使用真实检出内容且并存杀软检出，`Microsoft-Windows-Windows Defender/Operational` 1116/1117 仍可能出现——那恰恰说明并存 provider 仍在工作，而非本卡「中和」了 Defender。
- **CodeIntegrity 与 `FeatureBits` 观测**：基线采集 `HKLM\SOFTWARE\Microsoft\AMSI\FeatureBits`（DWORD，值不存在等同 `0x1` 关闭签名检查，`0x2` 开启）。Windows 10 1903+ 在启用提供程序签名检查时，观察 `Microsoft-Windows-CodeIntegrity/Verbose`（Provider GUID `{4ee76bd8-3cf4-44a0-a0ac-3937643e37a3}`）事件 **3040**（开始检索文件代码完整性缓存数据，`Data Name="FileNameBuffer"` 给出 provider 文件路径）与 **3041**（缓存检索完成，`Data Name="Status"` 如 `0x0` 成功或非零如示例 `0xc0000225` 失败）；开启该 Verbose 通道本身会增大日志量，需按靶场基线评估。
- **ATT&CK 映射与误报**：
  - **`T1112` Modify Registry**（<https://attack.mitre.org/techniques/T1112/>）：直接通过 `RegCreateKeyExW`/`regsvr32` 修改 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 与 `HKCR\CLSID\{<CLSID>}\InprocServer32` 实现 COM 提供程序注册。库内参考 [T1112 注释](../../../../检测响应/EDR对抗与终端监控/T1112-注册表篡改与终端遥测削弱注释.md) 与 [T1112.yaml](../../../../检测响应/EDR对抗与终端监控/AtomicRedTeam/atomics/T1112/T1112.yaml)。
  - **`T1562.001` Impair Defenses: Disable or Modify Tools**（<https://attack.mitre.org/techniques/T1562/001/>）：AMSI 提供程序注册链属于终端防御工具的扫描入口配置面。**范围说明**：本卡只新增一个并存的、固定返回非阻断 `<AMSI_RESULT>` 的教学 provider，本身不会移除 Defender；`T1562.001` 的完整攻击语义对应攻击者进一步覆盖/替换/删除现有安全提供程序注册项或令扫描链失效（本卡不演示、不提供删除 Defender 键或 `MpOav.dll` 的步骤）。防守方检测时不应只看「是否加载失败」，更应直接监控 `Providers` 键的基线偏离：任何非变更窗口内的 `Providers\{GUID}` 新增、既有 CLSID 的 `InprocServer32` 指向变更、`FeatureBits` 被复位为 `0x1`/删除，以及非预期未签名 DLL 载入脚本宿主。
  - 误报来源：正常安装/更新第三方 AV/EDR 时安装程序（如 `msiexec.exe`、厂商安装器）也会写 `Providers\{GUID}` 与 `InprocServer32` 并加载自家 DLL；正常 COM/ActiveX 软件安装也会调 `regsvr32.exe`（但通常写 `InprocServer32` 而不写 `AMSI\Providers`）。判据组合：写注册表进程是否为受信安装器、DLL 路径是否在 `Program Files` 下对应厂商受信目录且签名链有效、写入前后是否同时伴随 `Providers` 键变化、是否紧随脚本宿主加载非系统 DLL。卸载或回滚时删除上述键同样触发 Sysmon 12/4657，属于预期回滚噪声。库内未归档本卡专属的 Sigma 规则成品，具体规则名与阈值**写卡时回填**；规则目录入口见库内 Sigma 规则资料。

## 清理与回滚

清理按「先清注册表与卸载 COM → 再退出所有脚本宿主释放模块映射 → 最后删文件」的顺序执行；全程在隔离靶场虚拟机内进行，以下命令中的 `<CLSID>`、`<PROVIDER_DLL>`、`<TEST_SCRIPT>` 必须替换为本卡实际测试使用的值（不要对生产主机执行）：

1. **标准卸载（提升管理员命令提示符或 PowerShell）**：
   - 用管理器执行：`amsi_lab_mgr.exe --unregister --config C:\lab\amsi\cskf.json`（退出 0 即已完成 `regsvr32 /u` 与显式 `RegDeleteTreeW` 并核对键不存在）。
   - 或直接调用系统 `regsvr32`（与需求行命令一致）：`"%SystemRoot%\System32\regsvr32.exe" /u "<PROVIDER_DLL>"`（脚本自动化可加 `/s` 静默；要求 `<PROVIDER_DLL>` 文件仍存在）。
2. **手工兜底删键（仅当确认该 `<CLSID>` 是本卡自建、且非靶场原有键时执行）**：
   - `reg delete "HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}" /f`
   - `reg delete "HKCR\CLSID\{<CLSID>}" /f`（管理员下同步删除 `HKLM\SOFTWARE\Classes\CLSID\{<CLSID>}` 映射项）
   - 若测试期间用过 `--force` 覆盖了靶场原有同名 CLSID 值：先执行 `--unregister` 或上述删除，再用测试前导出的 `reg export` 备份文件恢复：`reg import backup_providers.reg`、`reg import backup_clsid.reg`；若未备份，**直接回滚靶场虚拟机快照**，不要手工猜写旧值。绝不要批量删除 `HKLM\SOFTWARE\Microsoft\AMSI\Providers` 整个父键或删除其他已存在的安全厂商 CLSID 子键。
3. **释放模块映射与文件解锁**：关闭测试新起的全部 `powershell.exe`、`cscript.exe` 窗口；如果测试前就有长期打开的宿主初始化过 AMSI，重启这些自有靶场宿主（或在一次性靶场 VM 中重启系统）。可用 `tasklist /m amsi_lab_provider.dll`（把参数换为 `<PROVIDER_DLL>` 的实际文件名）查看是否仍有进程映射该 DLL；`tasklist` 无匹配后，才删除 `<PROVIDER_DLL>`。若删文件提示被占用或拒绝访问（`ERROR_SHARING_VIOLATION` / Access denied），说明仍有宿主进程未退出或 `DllCanUnloadNow` 因残留引用返回了 `S_FALSE`——继续排查并关闭自有靶场宿主，或用虚拟机快照回滚，不要强行结束不相关进程。
4. **删除测试产物**：删除编译与链接中间产物（`amsi_lab_provider.dll`、`.lib`、`.exp`、`.obj`，管理器 `amsi_lab_mgr.exe` 与 `.obj`——产物本就不提交入库）、`cskf.json`、`regsvr32` 手工备份 `.reg` 副本（若已无回滚需要）、`<TEST_SCRIPT>`、`<LOG_FILE>`（provider 扫描日志）、重定向保存的管理器 `stderr` 日志文件。核对正式仓库目录中只保留本 Markdown，无二进制、日志或配置残留。
5. **清理临时环境变量与靶场采集改动**：清除本卡测试 shell 中设置的 `CSKF_CLSID`、`CSKF_PROVIDER_DLL`、`CSKF_AMSI_RESULT`、`CSKF_TEST_SCRIPT`、`CSKF_LOG_FILE`、`CSKF_CONFIG`、`CSKF_LOG_LEVEL`（PowerShell 逐条 `Remove-Item Env:CSKF_CLSID` 等；Bash `unset CSKF_CLSID CSKF_PROVIDER_DLL CSKF_AMSI_RESULT CSKF_TEST_SCRIPT CSKF_LOG_FILE CSKF_CONFIG CSKF_LOG_LEVEL`；若是 `DllRegisterServer` 测试单独设过 `CSKF_CLSID` 也一并清除）。若测试临时开启过 `Microsoft-Windows-CodeIntegrity/Verbose` 通道、PowerShell ScriptBlockLogging、Security 注册表 SACL 或调整过 Sysmon 配置，按靶场测试前备份恢复并核对 `Get-ChildItem Env:CSKF_*` 无本卡残留变量。
6. **复验方法**：执行 `reg query "HKLM\SOFTWARE\Microsoft\AMSI\Providers\{<CLSID>}"` 与 `reg query "HKCR\CLSID\{<CLSID>}"` 均应返回找不到指定键（`reg` 退出码非 0）；`reg query "HKLM\SOFTWARE\Microsoft\AMSI\Providers"` 下子键列表与测试前基线一致（只剩靶场原有 provider）；`tasklist /m` 在宿主关闭后不再列出测试 DLL；对测试前已启用 AMSI 的宿主，重启该宿主后确认其模块列表与 AMSI 行为回到基线。最干净的整体验证方式是回滚靶场虚拟机快照并确认快照后上述 `reg query` 无测试 CLSID。

## 来源与许可

### 库内文件

- 规范与约定：[数据契约](../../../../../项目文档/数据契约.md)（代码卡格式、卡头 7 字段、分段与收尾四节、写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释）、[代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符四层注入、配置合并与 JSON 规则、JSON Lines 字段、退出码 0–4 与短码、分段 40–150/≤200 行与注释下限）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-193 需求行；按任务要求本次只写卡文件，不改清单、README 与其他文件）。
- 机制、拆解与官方文档归档（均位于 `知识库/检测响应/终端检测机制深挖/AMSI架构与绕过/`）：
  - [机制与源码拆解.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/机制与源码拆解.md)：第 2、3.2、5、6.3、7、9、10.6 节（`amsi.dll` 枚举 `Providers` → `CoCreateInstance` → `Scan` 调用链、接口表、`NOT_DETECTED` 与 `CLEAN` 区别、`FeatureBits` 与位宽表、10.6 两步注册缺一不可）。
  - [检测映射.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/检测映射.md)：第 2.1、2.2、2.3、2.5、2.6 节（PowerShell AMSI 状态 ETW、4104、Sysmon 7、注册表与 CodeIntegrity 3040/3041、Defender 1116/1117）。
  - [拆解注释：Windows-classic-samples-AmsiProvider注释.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/拆解注释/Windows-classic-samples-AmsiProvider注释.md)（`IAntimalwareProvider` 方法契约、`DisplayName` 释放语义、`GetAttribute` 两段式、`DllRegisterServer` 两个键的作用与 `Wow6432Node` 说明）。
  - 上游源码原文（`microsoft/Windows-classic-samples`，commit `434f6002bdf9cf9829406c3ff2b33387982d6168`，MIT，库内取得 2026-12-21；本卡按其机制自写，未整段复制上游代码）：[AmsiProvider.cpp](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/Windows-classic-samples/Samples/AmsiProvider/AmsiProvider.cpp)（`IAntimalwareProvider` 声明第 75–87 行、`Scan` 第 129–190 行、`CloseSession`/`DisplayName` 第 192–202 行、`DllRegisterServer` 第 214–255 行、`DllUnregisterServer` 第 257–279 行）、[AmsiProvider.def](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/Windows-classic-samples/Samples/AmsiProvider/AmsiProvider.def)（四个导出函数）、[README.md](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/Windows-classic-samples/Samples/AmsiProvider/README.md)（32/64 位进程内安装要求、`regsvr32` 安装/卸载命令、测试时其他 provider 优先级的说明——本卡未采用改名其他 provider 的做法）、[stdafx.h](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/Windows-classic-samples/Samples/AmsiProvider/stdafx.h)（`<amsi.h>` 头文件包含关系）。上游许可文本见 [上游原文 README](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/README.md) 与 `Windows-classic-samples` 根 `LICENSE`（MIT）。
  - `sdk-api` 官方文档归档（`MicrosoftDocs/sdk-api`，commit `656e9656bfaef34dd29cd7ee9e1146aec17e924c`，文档 CC BY 4.0；取得 2026-12-21）：[IAntimalwareProvider (amsi.h)](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nn-amsi-iantimalwareprovider.md)（第 51 行继承 `IUnknown`、第 55–72 行 `FeatureBits` 值 `0x1`/`0x2` 及 CodeIntegrity 3040/3041 XML 示例与 Provider GUID）、[AMSI_RESULT enumeration](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/ne-amsi-amsi_result.md)（枚举语义、1–32767 风险估值、≥32768 为恶意、`AmsiResultIsMalware`）、[IAntimalwareProvider::Scan](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-iantimalwareprovider-scan.md)、[IAntimalwareProvider::DisplayName](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-iantimalwareprovider-displayname.md)、[IAntimalwareProvider::CloseSession](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-iantimalwareprovider-closesession.md)、[IAmsiStream::GetAttribute](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-iamsistream-getattribute.md)、[IAmsiStream::Read](../../../../检测响应/终端检测机制深挖/AMSI架构与绕过/上游原文/sdk-api/sdk-api-src/content/amsi/nf-amsi-iamsistream-read.md)。
- 检测与规则资料：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[include_amsi_provider_changes.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_amsi_provider_changes.xml)（Sysmon schema 4.90，覆盖 `SOFTWARE\Microsoft\AMSI\Providers\` 与 `WOW6432Node` 路径的 include 片段；第三方规则片段遵循原目录许可）、[T1112 注册表篡改与终端遥测削弱注释.md](../../../../检测响应/EDR对抗与终端监控/T1112-注册表篡改与终端遥测削弱注释.md)、[T1112.yaml](../../../../检测响应/EDR对抗与终端监控/AtomicRedTeam/atomics/T1112/T1112.yaml)、[T1112.md](../../../../检测响应/EDR对抗与终端监控/AtomicRedTeam/atomics/T1112/T1112.md)（Atomic Red Team 上游固定提交与许可记录见上述注释文首及库内来源说明）。
- 相邻 AMSI 机制代码卡（用于区分本卡「外部 COM 注册加载链」与其他「宿主内 AMSI 降级/内存补丁」路径）：[AMSI反射降级.md](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AMSI反射降级.md)、[AmsiScanBuffer补丁.md](../../../../检测响应/免杀与终端规避/代码卡/规避/AMSI/AmsiScanBuffer补丁.md)；来源说明见 [来源说明：AMSI架构与绕过](../../../../参考资料/来源说明/红队与对抗/AMSI架构与绕过.md)。

### 官方文档与标准（写卡核对以库内归档与下列页面元数据为准）

| 标题 | 发布者 | 原始地址 | 版本/核对范围 | 许可 |
| --- | --- | --- | --- | --- |
| IAntimalwareProvider interface (amsi.h) / IAntimalwareProvider interface sample | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/nn-amsi-iantimalwareprovider> ；<https://github.com/microsoft/Windows-classic-samples/tree/master/Samples/AmsiProvider> | SDK API 页 `ms.date 02/21/2019`（库内归档 commit `656e9656...`）；示例固定 commit `434f6002bdf9cf9829406c3ff2b33387982d6168` | 文档 CC BY 4.0；代码样本 MIT |
| AMSI_RESULT enumeration；IAntimalwareProvider::Scan / CloseSession / DisplayName | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/amsi/ne-amsi-amsi_result> ；<https://learn.microsoft.com/en-us/windows/win32/api/amsi/nf-amsi-iantimalwareprovider-scan> | 库内归档 `amsi` 目录对应页（`ms.date 12/05/2018` 等，以各页 front matter 为准） | 文档 CC BY 4.0 |
| Windows-classic-samples `AmsiProvider` README / LICENSE | Microsoft | <https://github.com/microsoft/Windows-classic-samples> | commit `434f6002bdf9cf9829406c3ff2b33387982d6168`，取得日期 2026-12-21 | MIT |
| Windows SDK / MSVC 工具集 | Microsoft | <https://learn.microsoft.com/en-us/windows/apps/windows-sdk/downloads> ；<https://visualstudio.microsoft.com/vs/> | 基线 Windows SDK 10.0.22621；MSVC 19.3x（按 D02 第 8 节基线，实际以本机构建 `cl` 输出为准）；`amsi.h` 接口以构建机 SDK 头文件为准 | 官方工具与文档许可见对应页面 |
| RegCreateKeyExW / RegSetValueExW / RegDeleteTreeW / CoCreateFreeThreadedMarshaler | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regcreatekeyexw> ；<https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regdeletetreew> | Win32 API 通用契约（句柄访问掩码 `KEY_WRITE`/`KEY_READ`、WOW64 重定向标志、卸载幂等处理；未逐页联网重抓，按 Win32 稳定契约核对） | 文档 CC BY 4.0 |
| MITRE ATT&CK：T1562.001 Disable or Modify Tools；T1112 Modify Registry | The MITRE Corporation | <https://attack.mitre.org/techniques/T1562/001/> ；<https://attack.mitre.org/techniques/T1112/> | 编号与名称仅作出处标注 | CC BY-SA 4.0 |

### 许可与证据状态说明

本卡文字与所附 C++17 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Windows API、`amsi.h` 接口与枚举名、Sysmon 事件号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；上游 `Windows-classic-samples` 与 `sdk-api` 文档版权归 Microsoft，分别按 MIT 与 CC BY 4.0 在库内归档引用，本卡未把上游源码文件改写为库内正式文件、未修改任何归档原文。示例中的 CLSID `{7B6C3E90-4F21-4A8D-9C55-2D1E8A90F3B7}`、路径 `C:\lab\amsi\...`、时间戳、`fnv1a64`/`preview_hex` 均为虚构或靶场占位值，不含真实域名、公网 IP、密钥、令牌、凭据与主机信息。

证据状态：**文档核对**（未编译、未写 HKLM/HKCR、未起脚本宿主、未采集实机 Sysmon/Security/CodeIntegrity 事件；本文所有退出码与返回码表为源码路径静态推导结果，实际靶场验证后如修订行为需同步更新证据状态与原始证据交接记录）。

取得日期：2026-12-23。
