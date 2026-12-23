# App Paths 与 PATH 环境变量侧加载（R-C2X-228）
语言/运行时：C++17（MSVC x64；Unicode 宽字符入口 `wmain`） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows SDK 10.0.22621、MSVC 19.3x（VS 2022 x64 工具集）、`kernel32.lib`、`advapi32.lib`、`shell32.lib`、`user32.lib`；可选 `reg.exe` 或 PowerShell 5.1 辅助核对 ｜ 前提与权限：仅已授权隔离虚拟机与自备宿主（自建 EXE）、自建同名 DLL；对 `HKCU` App Paths 与 `HKCU\Environment` 当前用户写权限、对 `<WRITABLE_DIR>` 写权限，无需管理员权限；不写 HKLM 与系统 PATH ｜ 动作：`RegSetKeyValueW(HKCU, "Software\Microsoft\Windows\CurrentVersion\App Paths\<HOST_EXE>", "", <HOST_EXE> 全路径)` 与可选 `Path` 值 → 非全路径 `ShellExecuteExW`（App Paths 解析）与非全路径 `CreateProcessW`（父进程 PATH 解析，不查 App Paths）启动自备宿主 → 宿主 `LoadLibraryW(L"<MISSING_DLL>")` 未带路径按加载器搜索顺序在 `HKCU\Environment\Path` 追加的 `<WRITABLE_DIR>` 命中同名 DLL；并用 `SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)`、`LoadLibraryExW(..., LOAD_LIBRARY_SEARCH_APPLICATION_DIR)`、安全搜索模式与相对路径 App Paths 演示失败分支 ｜ 占位符：`<HOST_EXE>`、`<MISSING_DLL>`、`<WRITABLE_DIR>`、`<APPPATH_KEY>`、`<DLL_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-228，面向防守方与隔离靶场学习者，给出三段可分别编译的 C++17 源码：`app_paths_operator.cpp`（配置合并、备份与回滚、App Paths 与用户 PATH 写入、非全路径触发器、失败分支矩阵与只读自检）、`app_paths_host.cpp`（自备宿主，接收模块名与策略并核对 `GetModuleFileNameW` 实际加载路径）、`cskf_missing_dll.cpp`（最小自备同名 DLL，仅导出测试标记函数 `CskfLabPing`）。它把「可执行文件查找（App Paths、PATH）」与「DLL 模块查找（加载器搜索顺序）」两层分开演示，帮助读者理解两类重定向的配置语义、运行条件、易混淆边界与遥测落点。

安全边界写死在源码校验与操作约束中：

- 仅限已授权隔离虚拟机，先建快照；宿主只能是本卡编译的 `LabHost.exe` 副本或自有测试宿主，同名 DLL 只能是本卡编译的自建测试 DLL。禁止写入真实第三方软件的 App Paths 项、禁止向第三方软件安装目录或系统目录投递同名 DLL。
- `<APPPATH_KEY>` 必须位于 `HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\` 下且子键名与 `<HOST_EXE>` 文件名一致；写入前若该项已存在（非本卡创建）默认拒绝覆盖。PATH 只改 `HKCU\Environment\Path`（当前用户），不改 `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\Environment` 系统 PATH。
- `<MISSING_DLL>` 不得属于 KnownDLLs（程序只读枚举 `HKLM\...\KnownDLLs` 拒绝），默认 `cskf-missing.dll`；`<WRITABLE_DIR>` 与 `<HOST_EXE>` 目录均拒绝 Windows/System32 目录。DLL 的 `DllMain` 不做文件、注册表或网络动作，导出函数只返回常量标记 `0x43534B46`（ASCII `"CSKF"`），无真实载荷、无网络连接、无凭据与密钥。
- 本卡只写源码与配置说明，未编译、未运行、未在目标系统采集 Sysmon/EDR 事件，证据状态为 `文档核对`，不写成 `靶场实测`。配置注入、JSON Lines 日志与退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；格式按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。

### 调用链关键约定与易错点

1. **App Paths 项的结构、查找主体与 `Path` 值语义**。App Paths 键布局为 `<Hive>\Software\Microsoft\Windows\CurrentVersion\App Paths\<可执行文件名.exe>`：默认值（`""`）保存 EXE 的全路径，`Path` 值（可选，`REG_SZ` 或 `REG_EXPAND_SZ`）保存以分号分隔的目录列表。32 位非打包与 64 位 Shell 查找时，`ShellExecuteExW`/`ShellExecute` 查 `HKCU\Software\...` 与 `HKLM\Software\...` 下的 App Paths；`HKCU` 下的同名项在用户级覆盖中优先。`Path` 值**不改写用户或系统 PATH**，而是由 Shell 在执行时**前置到该次启动的子进程 PATH 环境块**（per-application、per-process）。这一点必须与 `HKCU\Environment\Path` 区分开：前者只作用于经 App Paths 启动的子进程及其派生进程，后者写入注册表用户环境。
2. **App Paths 只影响 EXE 查找，本身不参与 DLL 搜索**。DLL 标准搜索顺序不含 App Paths 表（对照 [宿主清单与触发点 D07](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md) 第 6 节）。App Paths 影响 DLL 命中的间接途径只有两条：一是 EXE 被重定向到 `<HOST_EXE>` 所在目录后，**应用目录**随之变为该 EXE 的真实目录；二是 App Paths 的 `Path` 值被前置进子进程 PATH 后，其中的目录作为子进程 PATH 项参与搜索。因此清单中「在 `HKCU\Environment\Path` 追加的 `<WRITABLE_DIR>` 命中」走的是用户 PATH，而不是 App Paths 表本身。
3. **非全路径 `ShellExecuteExW` 与非全路径 `CreateProcessW` 的查找顺序不同（核心易错点）**。`CreateProcessW` 官方文档（库内归档 [nf-processthreadsapi-createprocessw.md](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-createprocessw.md) `lpApplicationName` 一节）明确列出：当 `lpApplicationName`/`lpCommandLine` 模块名不含目录时依次查 ① 调用方 EXE 所在目录、② 调用方当前目录、③ 32 位系统目录（System32）、④ 16 位系统目录（System）、⑤ Windows 目录、⑥ 进程 PATH 各目录，并注明**不搜索 App Paths**（需经 App Paths 时用 ShellExecute）。因此 `CreateProcessW(L"<HOST_EXE>")` 在 `<HOST_EXE>` 只是裸文件名且其目录不在进程 PATH/当前目录时，即使 App Paths 默认值写得完全正确，也会返回 `ERROR_FILE_NOT_FOUND`（2）。本卡 `createprocess` 触发模式先刷新自身进程 PATH 再分别记录裸名 `CreateProcessW` 的结果（成功或错误 2 都是教学观测点），并提供经 App Paths 默认值解析出的全路径传给 `CreateProcessW` 的对照方式。`ShellExecuteExW` 则先查 App Paths（再查关联/常规路径），命中后 `lpFile` 保持裸名而子进程实际 `Image` 是解析出的全路径。
4. **App Paths 默认值须全路径，相对路径段不被解析为有效宿主路径**。默认值应写盘符或 UNC 开头的全路径（本卡用 `GetFullPathNameW` 解析为绝对路径并拒绝 Windows 目录内路径），相对路径（如 `.\sub\host.exe`、`..\tools\demo-host.exe`）不含可锚定的目录基准，Shell 无法据此定位到 `App Paths` 项之外的预期文件，查找按失败/忽略处理。App Paths 的 `Path` 值中的相对目录项同样不会相对 `<HOST_EXE>` 目录解析。注意 `ShellExecuteExW` 的 `lpFile` 或 `CreateProcessW` 的 `lpCommandLine` 是「调用方传入的相对命令行」与「App Paths 默认值相对路径」两个不同对象：前者是启动请求，后者是被查表项的值。程序在负例演示中把相对默认值临时写到**本卡刚创建**的 `<APPPATH_KEY>`（且写前核对当前默认值仍等于本卡 `<HOST_EXE>`），使用不存在的相对目录 `.\cskf_nonexistent_rel\`，调用 `ShellExecuteExW` 记录结果后**立即恢复**绝对默认值；该表项修改即时生效，不需要广播环境变更。
5. **`HKCU\Environment\Path` 写入、类型保留与环境继承延迟**。`HKCU\Environment` 的 `Path` 常为 `REG_EXPAND_SZ`（内含未展开的 `%USERPROFILE%\...` 字符串），也可能是 `REG_SZ` 或尚不存在。程序用 `RegQueryValueExW` 读原始字符串与类型，按分号切分做大小写不敏感去重（忽略两端引号与尾部反斜杠），追加 `<WRITABLE_DIR>` 后用**原类型**写回，避免把 `%...%` 提前展开固化或把 `REG_EXPAND_SZ` 降级成 `REG_SZ`。写注册表不会自动刷新已运行进程的内存环境块：已经打开的 cmd/PowerShell 启动子进程仍继承旧 PATH；向桌面窗口广播 `WM_SETTINGCHANGE`（`lParam=L"Environment"`，`SendMessageTimeoutW` 带超时）可让 Explorer 等响应广播的外壳更新环境，对新派生进程生效。程序因此既广播通知，也在自身进程内重算 `PATH`（系统原始 PATH + 用户原始 PATH 后经 `ExpandEnvironmentStringsW` 展开）供后续 `CreateProcessW` 继承；新登录会话则是无需广播的自然刷新点。
6. **DLL 标准搜索顺序、优先级与同名前置条件**。`SafeDllSearchMode=1`（默认，HKLM 值，本卡只读）下未打包应用顺序为：DLL 重定向（`.local`）→ API sets → SxS 清单重定向 → 已加载模块列表 → Known DLLs → 应用目录（`<HOST_EXE>` 所在目录）→ System32 → 16 位系统目录（System）→ Windows 目录 → 当前工作目录（CWD）→ 进程 PATH 各目录（按顺序）。由此得三条判读规则：① `<MISSING_DLL>` 若已在进程内加载（隐式导入或先前 `LoadLibraryW`），第 4 步直接复用，**不产生新的磁盘查找也不产生新的 Sysmon 7**（宿主先用 `GetModuleHandleW` 判重）；② 若是 KnownDLL（如 `kernel32.dll`），第 5 步直接用系统副本，PATH 目录永远轮不到（故程序拒绝 KnownDLL）；③ PATH 排在应用目录、System32 和（默认安全模式下）CWD 之后，只有当 `<MISSING_DLL>` 不在这些更早位置时 `<WRITABLE_DIR>` 才命中——若把同名副本同时放进应用目录，会先命中应用目录而不是 PATH 目录。
7. **失败分支的精确语义与安全搜索模式**。`SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)` 把**当前进程后续** `LoadLibrary` 系列默认目录集合改成只查 System32（不含应用目录、CWD 与 PATH），且进程内**不能恢复**为默认标准顺序（只能结束进程，或由单次 `LoadLibraryExW` 显式标志覆盖）。`LoadLibraryExW(L"<MISSING_DLL>", nullptr, LOAD_LIBRARY_SEARCH_APPLICATION_DIR)` 只查应用目录，不查 PATH、CWD 与 System32（连系统依赖 DLL 也只在该标志集合内解析，需要时可叠加 `LOAD_LIBRARY_SEARCH_SYSTEM32` 或改用 `LOAD_LIBRARY_SEARCH_DEFAULT_DIRS`）。`SetDllDirectoryW(L"")` 只移除 CWD 而保留 PATH。`SafeDllSearchMode=0`（`HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\SafeDllSearchMode`）会把 CWD 移到**应用目录之后、System32 之前**，放大可写 CWD 命中面；该值改动需管理员且重启生效，本卡绝不写它，只读值并在日志和自检中报告。
8. **配置优先级、错误分类与默认只读安全姿态**。四层注入优先级为命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期默认宏。程序不带参数运行时 `--action` 默认为 `selftest`（只读查询与格式校验，不写注册表、不复制 DLL、不启动子进程），必须显式给 `--action apply|trigger|cleanup` 才产生持久状态改动。`apply` 先拒绝已存在的目标 App Paths 键，再把原用户 PATH（原始串、类型、是否存在）写入本地备份文件后才改注册表；写注册表或复制文件中途失败会尝试用备份立即回滚，避免留下半配置状态。

## 配置、占位符与日志

只列本卡用到的占位符。`<HOST_EXE>`、`<DLL_PATH>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` 已在 D02 第 2.4 节定义；`<MISSING_DLL>`、`<WRITABLE_DIR>`、`<APPPATH_KEY>` 按 D02 命名规则在本卡声明（未写入 D02 第 2 节固定表，跨卡复用前应先补登 D02 并同步 D18 术语表，与 [搜索顺序劫持](../../../../Windows/Windows端点攻防/代码卡/白加黑/搜索顺序劫持.md) 对 `<MISSING_DLL>` 的处理一致）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<HOST_EXE>`（D02 2.4） | path，默认 `./host/demo-host.exe`；解析为绝对全路径 | `host_exe` | `CSKF_HOST_EXE` | `CSKF_HOST_EXE_DEFAULT` | `--host-exe` | 自备宿主 EXE 全路径；默认值字符串写进 App Paths 默认值；不得位于 Windows 目录下，文件名须与 `<APPPATH_KEY>` 子键名一致 |
| `<MISSING_DLL>`（本卡声明） | string，默认 `cskf-missing.dll`；裸文件名、`.dll` 结尾、5–64 字符 | `missing_dll` | `CSKF_MISSING_DLL` | `CSKF_MISSING_DLL_DEFAULT` | `--missing-dll` | 宿主 `LoadLibraryW` 的非全路径模块名；不得含 `\`/`/`，不得属于 KnownDLLs |
| `<WRITABLE_DIR>`（本卡声明） | path，默认 `C:\CSKF\lab\path-bin`；解析为绝对目录路径 | `writable_dir` | `CSKF_WRITABLE_DIR` | `CSKF_WRITABLE_DIR_DEFAULT` | `--writable-dir` | 追加到 `HKCU\Environment\Path` 末尾的当前用户可写目录，也是自备同名 DLL 的投放位置；不得位于 Windows 目录下 |
| `<APPPATH_KEY>`（本卡声明） | string，默认 `HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\demo-host.exe` | `apppath_key` | `CSKF_APPPATH_KEY` | `CSKF_APPPATH_KEY_DEFAULT` | `--apppath-key` | App Paths 完整注册表键路径；强制以 `HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\` 开头且无更深层子键，末段等于 `<HOST_EXE>` 文件名 |
| `<DLL_PATH>`（D02 2.4） | path，默认 `C:\CSKF\lab\build\cskf-missing.dll` | `dll_path` | `CSKF_DLL_PATH` | `CSKF_DLL_PATH_DEFAULT` | `--dll-path` | 自编译演示 DLL 的源路径，`apply` 时以不覆盖方式复制到 `<WRITABLE_DIR>\<MISSING_DLL>`；清理时按备份记录删除该副本 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键，未知字段只记 WARN 键名不记值 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

本卡自有选项（非 D02 占位符）：`--action selftest|apply|trigger|cleanup`（默认 `selftest`；`--selftest`/`--apply`/`--trigger`/`--cleanup` 为等价别名）、`--launch all|shell-execute|createprocess`（`trigger` 默认 `all`）、`--with-apppath-path`（`apply` 时同时写 App Paths 的 `Path` 值为 `<WRITABLE_DIR>`，演示按进程前置 PATH）、`--child-cwd <dir>`（子进程工作目录，默认空由 API 决定；建议选不含 `<MISSING_DLL>` 的中性目录以便区分 CWD 与 PATH 命中）、`--backup <file>`（备份文件，默认 `./apppaths_backup.dat`）、`--keep-dll`（清理时保留 `<WRITABLE_DIR>` 中本卡暂存的 DLL 副本）、`--help`。

隔离靶场 `cskf.json` 示例（仅含本卡字段，合法 JSON，可用 `jq -e . cskf.json >/dev/null` 校验）：

```json
{
  "host_exe": "C:\\CSKF\\lab\\host\\demo-host.exe",
  "dll_path": "C:\\CSKF\\lab\\build\\cskf-missing.dll",
  "missing_dll": "cskf-missing.dll",
  "writable_dir": "C:\\CSKF\\lab\\path-bin",
  "apppath_key": "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\demo-host.exe",
  "log_level": "INFO"
}
```
条件：仅在隔离虚拟机临时目录使用，不含真实主机名、用户名、凭据与密钥；测试后按收尾「清理与回滚」删除，不提交入库；`demo-host.exe` 是 `<HOST_EXE>` 的文件名而非真实第三方软件名。JSON 不支持注释与尾随逗号。
检测/噪声：读取 `cskf.json` 只产生文件读取（若开启文件审计或 Sysmon 11 之外的审计策略可能留痕，默认 Sysmon 不记录普通读取）；`config.loaded` 只输出合并后的非敏感字段与级别，未知字段仅记键名。

操作器与宿主日志都写 `stderr` JSON Lines，`component` 统一为 `apppathlab`（D02 第 4.1 节同卡一致），不新增扩展字段；固定字段为 `ts`、`level`、`component`、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（≤256 字符），可选 `err`、`bytes`、`duration_ms`，省略 `remote_addr`（本卡无网络活动）。事件名：`config.default_missing`、`config.unknown_field`、`config.loaded`、`selftest.ok`、`dll.staged`、`reg.apppath_set`、`reg.userpath_append`、`env.broadcast`、`env.process_path_refreshed`、`launch.shell_execute`、`launch.create_process`、`negative.relative_apppath`、`negative.apppath_skipped`、`host.begin`、`host.policy_applied`、`host.loaded`、`host.expected_miss`、`host.miss`、`host.mismatch`、`host.already_loaded`、`verify.case`、`cleanup.restored`、`fatal`。

一条虚构的正常链路日志示例（时间戳为示意值，不是实测输出；路径仅作隔离靶场样例）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"apppathlab","event":"reg.apppath_set","session_id":"","task_id":"","rc":0,"msg":"App Paths default and optional Path value set","bytes":42}
{"ts":"2026-12-23T08:00:00.156Z","level":"INFO","component":"apppathlab","event":"reg.userpath_append","session_id":"","task_id":"","rc":0,"msg":"appended writable dir to HKCU Environment Path; type preserved","bytes":21}
{"ts":"2026-12-23T08:00:00.210Z","level":"INFO","component":"apppathlab","event":"launch.shell_execute","session_id":"","task_id":"","rc":0,"msg":"ShellExecuteExW bare name=demo-host.exe started=1 exit=0","bytes":0}
{"ts":"2026-12-23T08:00:00.225Z","level":"INFO","component":"apppathlab","event":"host.loaded","session_id":"","task_id":"","rc":0,"msg":"LoadLibraryW resolved module inside expected writable PATH dir: C:\\CSKF\\lab\\path-bin\\cskf-missing.dll","bytes":0}
```
条件：仅在已授权隔离靶场运行时查看；`stderr` 由调用方重定向到仅当前用户可读写的临时文件，用 `jq -c .` 校验 JSON 语法，测试后删除、不提交入库；无网络目标因此无 `remote_addr`。
检测/噪声：上述 JSONL 是程序自产记录而非系统遥测；防守判读必须以 Windows 事件日志（Sysmon 1/7/12/13、Security 4688/4657）为准。`msg` 不输出 PATH 完整原文（避免泄露其他目录布局与用户信息），只输出长度、阶段与目标测试路径。

| 退出码 | 短码 | 触发场景（操作器与宿主实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`selftest` 只读检查完成；`apply` 写入与备份成功；`trigger` 各用例结果符合预期（含负例预期失败）；`cleanup` 恢复成功；宿主在 `standard`/`no-cwd` 命中 `<WRITABLE_DIR>` 且导出校验通过、或在受限策略下按预期未加载 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知命令行参数、缺值、`log_level` 非枚举、格式/范围校验失败、路径位于 Windows 目录内、`<APPPATH_KEY>` 非 HKCU App Paths 或与 `<HOST_EXE>` 文件名不符、显式 `--config` 不存在、`cleanup` 找不到备份文件、源 `<DLL_PATH>` 或 `<HOST_EXE>` 文件未就位（`E_ARG`/`E_NOT_FOUND`）；宿主 `standard`/`no-cwd` 下 `LoadLibraryW` 未找到模块（错误 2/3/126，`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | 非权限的文件/注册表 I/O 失败（`WriteFile`/`CopyFileW`/`RegSetKeyValueW` 非拒绝访问错误）、备份编码异常、`SetDefaultDllDirectories` 失败（宿主返回 2）或 `wmain` 未预期异常兜底 |
| 3 | `E_JSON` / `E_VERIFY` | JSON 语法错误、BOM、非 UTF-8、重复键、顶层非对象、超 1 MiB（`E_JSON`）；JSON 已知字段非字符串、`<MISSING_DLL>` 属 KnownDLLs、`<APPPATH_KEY>` 或目标暂存 DLL 已存在拒绝覆盖、负例被意外启动、`trigger` 任一用例结果与预期不符、宿主实际加载目录与 `<WRITABLE_DIR>` 不符或导出标记不符（`E_VERIFY`） |
| 4 | `E_PERM` | `RegSetKeyValueW`/`RegOpenKeyExW`/`RegDeleteTreeW` 返回拒绝访问，`<HOST_EXE>`/Windows 目录写保护导致 `CopyFileW`/`CreateFileW` 失败（`ERROR_ACCESS_DENIED`=5），配置文件或备份文件读写权限被拒（`E_PERM`） |

构建：`cl /nologo /EHsc /std:c++17 /utf-8 /W3 app_paths_operator.cpp /link shell32.lib advapi32.lib user32.lib kernel32.lib /out:AppPathsOperator.exe && cl /nologo /EHsc /std:c++17 /utf-8 /W3 app_paths_host.cpp /link advapi32.lib kernel32.lib /out:LabHost.exe && cl /nologo /LD /std:c++17 /utf-8 /W3 cskf_missing_dll.cpp /link /out:cskf-missing.dll`（MSVC 19.3x 及以上 VS 2022 x64 本机工具提示符，Windows SDK 10.0.22621；三段源码分别由 `代码单元` 第 1–10、11–12、13 小节代码块按序拼合并去掉首行段标注注释保存为 `app_paths_operator.cpp`、`app_paths_host.cpp`、`cskf_missing_dll.cpp`；编译后把 `LabHost.exe` 复制为 `<HOST_EXE>` 配置的 `C:\CSKF\lab\host\demo-host.exe`，`.exe/.dll/.obj` 产物只留在隔离靶场，不提交入库；`reg add`/`reg query`/PowerShell `Get-ItemProperty` 仅用于外部手工核对，程序本身直接调 `RegSetKeyValueW` 等 Win32 API）。

校验：`AppPathsOperator.exe --action selftest --config C:\CSKF\lab\cskf.json > selftest.out 2> selftest.jsonl && jq -c . selftest.jsonl >/dev/null`（`selftest` 只读注册表与文件属性、不启动子进程；退出码 0 且 JSONL 每行可被 jq 1.7+ 解析即通过静态运行入口校验；正式链路在隔离虚拟机按 `apply` → `trigger` → `cleanup` 顺序执行并核对 `reg query HKCU\Environment /v Path`、`reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\demo-host.exe"` 恢复基线）。

## 代码单元

源码分为三个独立编译单元：`app_paths_operator.cpp`（代码单元第 1–10 小节，块内标注第 1/10–10/10 段）、`app_paths_host.cpp`（第 11–12 小节，块内标注第 1/2–2/2 段）与 `cskf_missing_dll.cpp`（第 13 小节，块内标注第 1/1 段）。同一文件的各段按源码顺序拼合（去掉各块首行段标注注释）即为可构建单文件程序；段边界均落在完整函数或类型定义边界，不跨段拆函数。注释遵循每函数用途/输入/输出/失败分支说明与函数体内每 2–4 条语句一条中文注释的要求。

### 1. 文件头、宏、常量与错误类型

本段给出操作器的编译宏、标准库与 Win32 头文件、D02 编译期默认宏、App Paths 固定前缀常量、受控异常 `CardError` 与全局日志级别阈值。`CardError` 只携带 0–4 的 D02 退出码与错误短码，由末尾 `wmain` 统一捕获并输出 `fatal` JSONL 日志。

```cpp
// app_paths_operator.cpp 第 1/10 段：文件头、宏、常量与错误类型
// App Paths 与 PATH 环境变量侧加载 —— R-C2X-228 操作器（仅限已授权隔离靶场与自备宿主）
// 职责：四层配置合并、App Paths/HKCU Environment Path 备份写入与回滚、ShellExecuteExW/CreateProcessW
//       非全路径触发、宿主失败分支矩阵触发与只读自检。默认动作 selftest 不改系统状态。
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00  // Windows 10/11：RegSetKeyValueW 等 Vista+ API 均可用
#endif
#include <windows.h>
#include <shellapi.h>        // ShellExecuteExW、SHELLEXECUTEINFOW、SEE_MASK_*
#include <algorithm>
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
#include <set>
#include <sstream>
#include <string>
#include <vector>

// D02 第 2、6 节四层配置的编译期默认宏层；全部只是隔离靶场默认值，可被上层覆盖。
#ifndef CSKF_HOST_EXE_DEFAULT
#define CSKF_HOST_EXE_DEFAULT "C:\\CSKF\\lab\\host\\demo-host.exe"
#endif
#ifndef CSKF_DLL_PATH_DEFAULT
#define CSKF_DLL_PATH_DEFAULT "C:\\CSKF\\lab\\build\\cskf-missing.dll"
#endif
#ifndef CSKF_MISSING_DLL_DEFAULT
#define CSKF_MISSING_DLL_DEFAULT "cskf-missing.dll"
#endif
#ifndef CSKF_WRITABLE_DIR_DEFAULT
#define CSKF_WRITABLE_DIR_DEFAULT "C:\\CSKF\\lab\\path-bin"
#endif
#ifndef CSKF_APPPATH_KEY_DEFAULT
#define CSKF_APPPATH_KEY_DEFAULT "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\demo-host.exe"
#endif
#ifndef CSKF_CONFIG_DEFAULT
#define CSKF_CONFIG_DEFAULT "./cskf.json"
#endif
#ifndef CSKF_LOG_LEVEL_DEFAULT
#define CSKF_LOG_LEVEL_DEFAULT "INFO"
#endif

// kAppPathsPrefix：限定只写 HKCU 下的 App Paths 固定分支，任何 HKLM 或其他路径在配置阶段拒绝。
const std::wstring kAppPathsPrefix =
    L"HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\";
constexpr DWORD kMaxCfgBytes = 1048576;      // D02 配置文件 1 MiB 硬上限
constexpr DWORD kChildWaitMs = 20000;        // 等待单个测试宿主退出的上限，避免靶场脚本挂死

// CardError：受控失败载体；code 严格取 D02 退出码 0–4，shortCode 取 E_* 短码，detail 只写简短原因。
struct CardError : std::exception {
    int code;
    const char* shortCode;
    std::string detail;
    CardError(int c, const char* sc, std::string d)
        : code(c), shortCode(sc), detail(std::move(d)) {}
};

// g_logLevel：0=DEBUG, 1=INFO, 2=WARN, 3=ERROR；在 loadConfig 合并并校验 log_level 后更新。
int g_logLevel = 1;
```
条件：见卡头前提；以 MSVC 19.3x x64 与 Windows SDK 10.0.22621 编译，需链接 `advapi32.lib`（注册表）、`shell32.lib`（`ShellExecuteExW`）、`user32.lib`（`SendMessageTimeoutW`）与 `kernel32.lib`。
检测/噪声：本段只有编译期声明与宏定义，不产生进程、文件、注册表或网络事件；无独立可观测行为。

### 2. 文本编码、转义与 D02 JSON Lines 日志

本段实现宽字符/UTF-8 互转、大小写归一、JSON 字符串转义、RFC 3339 UTC 毫秒时间戳与 `emitLog`。`emitLog` 固定 `component=apppathlab` 并遵守 D02 字段约束；备份文件使用的十六进制编码辅助也放在这里，供后续备份与恢复段复用。

```cpp
// app_paths_operator.cpp 第 2/10 段：文本编码、JSON 转义与 D02 JSON Lines 日志
// toUtf8：宽字符串转 UTF-8 字节串；输入 w，返回转换结果，失败或空输入返回空串（不抛异常）。
std::string toUtf8(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                                nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                        &out[0], n, nullptr, nullptr);
    return out;
}

// lowerW：生成小写副本供 Windows 路径与键名大小写不敏感比较，不修改原串。
std::wstring lowerW(std::wstring s) {
    for (auto& ch : s) ch = static_cast<wchar_t>(std::towlower(ch));
    return s;
}
// ieq：大小写不敏感相等判断；用于模块名、键名、目录项与配置枚举比较。
bool ieq(const std::wstring& a, const std::wstring& b) { return lowerW(a) == lowerW(b); }
// iStartsWith：大小写不敏感前缀判断；s 短于 p 时直接返回 false。
bool iStartsWith(const std::wstring& s, const std::wstring& p) {
    return s.size() >= p.size() && ieq(s.substr(0, p.size()), p);
}

// jsonEsc：把 UTF-8 字符串按 RFC 8259 转义引号、反斜杠与 C0 控制字符，返回不含外层引号的内容。
std::string jsonEsc(const std::string& u) {
    std::string out;
    for (unsigned char c : u) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}

// utcNow：读取系统时钟并格式化为 RFC 3339 UTC 毫秒时间戳（固定带 Z），供日志 ts 字段使用。
std::string utcNow() {
    auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::system_clock::now().time_since_epoch()).count();
    std::time_t sec = static_cast<std::time_t>(ms / 1000);
    std::tm tmUtc{};
    gmtime_s(&tmUtc, &sec);  // 失败时 tmUtc 全零，仅影响时间显示，不影响控制流
    char buf[40];
    std::snprintf(buf, sizeof(buf), "%04d-%02d-%02dT%02d:%02d:%02d.%03lldZ",
                  tmUtc.tm_year + 1900, tmUtc.tm_mon + 1, tmUtc.tm_mday,
                  tmUtc.tm_hour, tmUtc.tm_min, tmUtc.tm_sec,
                  static_cast<long long>(ms % 1000));
    return buf;
}

// emitLog：按 D02 4.1 写单行 JSON 到 stderr；lvl 低于 g_logLevel 直接丢弃；写失败不改变退出码。
// 固定 session_id/task_id 为空串，不输出 remote_addr（本卡不联网）；bytes/durationMs 传负数表示省略。
void emitLog(int lvl, const char* lvlName, const char* event, int rc,
             const std::wstring& msg, const std::string& err = "",
             long long bytes = -1, long long durationMs = -1) {
    if (lvl < g_logLevel) return;
    std::wstring clipped = msg.size() > 200 ? msg.substr(0, 200) : msg;
    std::string m = jsonEsc(toUtf8(clipped));
    std::string line = "{\"ts\":\"" + utcNow() + "\",\"level\":\"" + lvlName +
        "\",\"component\":\"apppathlab\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + m + "\"";
    if (!err.empty()) line += ",\"err\":\"" + jsonEsc(err.substr(0, 256)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    if (durationMs >= 0) line += ",\"duration_ms\":" + std::to_string(durationMs);
    line += "}";
    std::fprintf(stderr, "%s\n", line.c_str());
    std::fflush(stderr);
}
// hexOf（对应解码函数 hexToW 见第 7 段）：把字符串按 UTF-16LE 编码为十六进制，保证 PATH 单行无歧义存储。
std::string hexOf(const std::wstring& w) {
    static const char* hd = "0123456789abcdef";
    std::string out;
    for (wchar_t ch : w) {
        unsigned short u = static_cast<unsigned short>(ch);
        out += hd[(u & 0xFF) >> 4]; out += hd[u & 0x0F];
        out += hd[(u >> 8) >> 4]; out += hd[(u >> 8) & 0x0F];
    }
    return out;
}
```
条件：见卡头前提；`stderr` 可写（重定向失败时日志静默丢弃，不影响退出码）；本段不读取或写出任何凭据与令牌。
检测/噪声：`emitLog` 只写标准错误句柄，不产生 Windows 事件日志或 Sysmon 事件；若调用方重定向到文件，文件创建归调用方 shell 负责。

### 3. UTF-8 严格解码与最小 JSON 对象解析

本段提供基于 `MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS)` 的严格 UTF-8 校验（拒绝非法序列与截断多字节字符）和 `MiniJson` 单遍解析器。解析器只接受 RFC 8259 合法语法，拒绝重复键、超深嵌套与尾随内容，把顶层字符串字段存入 `strings`，非字符串字段记入 `nonStr` 供上层按 `E_VERIFY` 分类。

```cpp
// app_paths_operator.cpp 第 3/10 段：UTF-8 严格解码与最小 JSON 对象解析
// utf8ToWide：严格把配置原始字节转为 UTF-16 宽字符串；含非法 UTF-8 或孤立字节时返回 false。
bool utf8ToWide(const std::string& bytes, std::wstring& out) {
    if (bytes.empty()) return false;
    int n = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(),
                                static_cast<int>(bytes.size()), nullptr, 0);
    if (n <= 0) return false;
    out.resize(static_cast<size_t>(n));
    int got = MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, bytes.data(),
                                  static_cast<int>(bytes.size()), &out[0], n);
    if (got != n) { out.clear(); return false; }
    return true;
}

// MiniJson：仅校验本卡所需 JSON 语法的最小解析器；s 为外部文本引用，解析期间须保持存活。
// 输入 wstring，parse() 成功返回 true 且填满 strings/nonStr；语法、转义、重复键或深度超限返回 false。
struct MiniJson {
    const std::wstring& s;
    size_t p = 0;
    int depth = 0;
    std::map<std::wstring, std::wstring> strings;
    std::set<std::wstring> nonStr;
    explicit MiniJson(const std::wstring& text) : s(text) {}

    void ws() { while (p < s.size() && (s[p] == L' ' || s[p] == L'\t' || s[p] == L'\r' || s[p] == L'\n')) ++p; }
    bool lit(const wchar_t* v) {
        size_t n = std::wcslen(v);
        if (s.compare(p, n, v) != 0) return false;
        p += n; return true;
    }
    bool hex4(unsigned int& out) {
        if (p + 4 > s.size()) return false;
        out = 0;
        for (int i = 0; i < 4; ++i) {
            wchar_t c = s[p++];
            int d = (c >= L'0' && c <= L'9') ? c - L'0' :
                    (c >= L'a' && c <= L'f') ? c - L'a' + 10 :
                    (c >= L'A' && c <= L'F') ? c - L'A' + 10 : -1;
            if (d < 0) return false;
            out = (out << 4) | static_cast<unsigned int>(d);
        }
        return true;
    }
    // parseStr：解码 JSON 字符串（含 \uXXXX 代理对合并）；未闭合、原始控制字符或非法转义返回 false。
    bool parseStr(std::wstring& out) {
        if (p >= s.size() || s[p++] != L'"') return false;
        out.clear();
        while (p < s.size()) {
            wchar_t c = s[p++];
            if (c == L'"') return true;
            if (c < 0x20) return false;
            if (c != L'\\') { out += c; continue; }
            if (p >= s.size()) return false;
            wchar_t e = s[p++];
            if (e == L'"' || e == L'\\' || e == L'/') out += e;
            else if (e == L'b') out += L'\b';
            else if (e == L'f') out += L'\f';
            else if (e == L'n') out += L'\n';
            else if (e == L'r') out += L'\r';
            else if (e == L't') out += L'\t';
            else if (e == L'u') {
                unsigned int cp = 0;
                if (!hex4(cp)) return false;
                if (cp >= 0xD800 && cp <= 0xDBFF) {  // 高代理必须紧跟低代理
                    if (p + 2 > s.size() || s[p] != L'\\' || s[p + 1] != L'u') return false;
                    p += 2; unsigned int lo = 0;
                    if (!hex4(lo) || lo < 0xDC00 || lo > 0xDFFF) return false;
                    out += static_cast<wchar_t>(cp);
                    out += static_cast<wchar_t>(lo);
                } else if (cp >= 0xDC00 && cp <= 0xDFFF) return false;  // 孤立低代理非法
                else out += static_cast<wchar_t>(cp);
            } else return false;
        }
        return false;
    }
    bool parseNum() {
        if (p < s.size() && s[p] == L'-') ++p;
        if (p < s.size() && s[p] == L'0') ++p;
        else {
            size_t st = p;
            while (p < s.size() && s[p] >= L'0' && s[p] <= L'9') ++p;
            if (p == st) return false;
        }
        if (p < s.size() && s[p] == L'.') {
            ++p; size_t st = p;
            while (p < s.size() && s[p] >= L'0' && s[p] <= L'9') ++p;
            if (p == st) return false;
        }
        if (p < s.size() && (s[p] == L'e' || s[p] == L'E')) {
            ++p; if (p < s.size() && (s[p] == L'+' || s[p] == L'-')) ++p;
            size_t st = p;
            while (p < s.size() && s[p] >= L'0' && s[p] <= L'9') ++p;
            if (p == st) return false;
        }
        return true;
    }
    // parseObjBody：消费 '{' 后的对象体到配对的 '}'；collect=true 时提取字符串字段并标记非字符串键。
    bool parseObjBody(bool collect) {
        std::set<std::wstring> keys;
        ws();
        if (p < s.size() && s[p] == L'}') { ++p; return true; }
        for (;;) {
            ws(); std::wstring k, val;
            if (!parseStr(k) || keys.count(k)) return false;  // 键非字符串或重复键直接判非法
            keys.insert(k); ws();
            if (p >= s.size() || s[p++] != L':') return false;
            ws();
            if (p < s.size() && s[p] == L'"') {  // 字符串值：解析后仅在顶层提取
                if (!parseStr(val)) return false;
                if (collect) strings[k] = val;
            } else {  // 非字符串值：完整递归校验语法，并在顶层记录键名供类型分类
                if (collect) nonStr.insert(k);
                if (!parseVal()) return false;
            }
            ws(); if (p >= s.size()) return false;
            if (s[p] == L',') { ++p; continue; }
            if (s[p] == L'}') { ++p; return true; }
            return false;
        }
    }
    // parseVal：校验非字符串（或任意递归）JSON 值；输入游标位于值起点，语法或嵌套深度非法返回 false。
    bool parseVal() {
        if (++depth > 32) { --depth; return false; }
        ws(); bool ok = false;
        if (p < s.size()) {
            wchar_t c = s[p];
            if (c == L'{') { ++p; ok = parseObjBody(false); }
            else if (c == L'[') {
                ++p; ws(); ok = true;
                if (p < s.size() && s[p] == L']') ++p;
                else for (;;) {
                    if (!parseVal()) { ok = false; break; }
                    ws(); if (p >= s.size()) { ok = false; break; }
                    if (s[p] == L',') { ++p; continue; }
                    if (s[p] == L']') { ++p; break; }
                    ok = false; break;
                }
            } else if (c == L'"') { std::wstring tmp; ok = parseStr(tmp); }
            else if (c == L't') ok = lit(L"true");
            else if (c == L'f') ok = lit(L"false");
            else if (c == L'n') ok = lit(L"null");
            else ok = parseNum();
        }
        --depth; return ok;
    }
    // parse：入口；顶层必须是 JSON 对象且解析完游标到达末尾（拒绝尾随非空白内容）。
    bool parse() {
        ws();
        if (p >= s.size() || s[p] != L'{') return false;
        ++p;
        return parseObjBody(true) && (ws(), p == s.size());
    }
};
```
条件：见卡头前提；`MiniJson` 持有配置文本引用，调用方须保证文本生命周期覆盖 `parse()`；`parse` 只做语法与键值收集，不做字段类型映射。
检测/噪声：纯内存字符串解析，不产生文件、进程、注册表或网络事件；解析失败原因由上层归类为 `E_JSON` 退出 3，日志只记简短说明不打印原文。

### 4. 运行配置结构、帮助与命令行解析

本段定义操作器合并后的 `Config` 结构、`absPathW` 绝对路径解析、`levelOf` 日志级别映射与 `parseCli` 参数扫描。`parseCli` 只做词法级收集，把 D02 字段覆盖项放进 `cliVals` 供四层合并使用，结构字段（如动作名、启动方式）同步校验枚举合法性。

```cpp
// app_paths_operator.cpp 第 4/10 段：运行配置结构、帮助与命令行解析
// Config：四层合并后的运行配置与命令行专有开关；路径字段在 loadConfig 末尾统一转为绝对路径。
struct Config {
    std::wstring hostExe, dllPath, missingDll, writableDir, apppathKey, logLevel;
    std::wstring cfgPath, backupPath = L"./apppaths_backup.dat";
    std::wstring action = L"selftest", launch = L"all", childCwd;
    bool explicitConfig = false, withApppathPath = false, keepDll = false;
    std::map<std::wstring, std::wstring> cliVals;  // 键为小写 D02/卡字段名（如 host_exe）
};

// levelOf：把日志级别字符串映射为 0–3 阈值；非法字符串返回 -1，调用方按 E_ARG 拒绝。
int levelOf(const wchar_t* s) {
    std::wstring v(s);
    if (v == L"DEBUG") return 0;
    if (v == L"INFO") return 1;
    if (v == L"WARN") return 2;
    if (v == L"ERROR") return 3;
    return -1;
}

// absPathW：用 GetFullPathNameW 把相对路径转为基于当前目录的绝对路径；失败抛 E_ARG(1)。
std::wstring absPathW(const std::wstring& p) {
    if (p.empty()) throw CardError(1, "E_ARG", "empty path is not allowed");
    std::vector<wchar_t> buf(MAX_PATH * 4, L'\0');
    DWORD n = GetFullPathNameW(p.c_str(), static_cast<DWORD>(buf.size()), buf.data(), nullptr);
    if (n == 0 || n >= buf.size())
        throw CardError(1, "E_ARG", "GetFullPathNameW failed for path");
    return std::wstring(buf.data(), n);
}

// usage：向 stdout 打印命令行选项与默认只读安全说明；无参数与返回值。
void usage() {
    std::printf("App Paths & User PATH side-loading lab (R-C2X-228, isolated lab only)\n"
        "  --action selftest|apply|trigger|cleanup  default selftest (read-only)\n"
        "  --selftest | --apply | --trigger | --cleanup   aliases for --action\n"
        "  --launch all|shell-execute|createprocess default all\n"
        "  --host-exe <path> --dll-path <path> --missing-dll <name.dll>\n"
        "  --writable-dir <dir> --apppath-key <HKCU\\...\\App Paths\\name.exe>\n"
        "  --with-apppath-path   also set App Paths 'Path' value to <WRITABLE_DIR>\n"
        "  --child-cwd <dir>     child working directory (choose dir without DLL)\n"
        "  --backup <file>       backup file (default ./apppaths_backup.dat)\n"
        "  --keep-dll            keep staged DLL in <WRITABLE_DIR> on cleanup\n"
        "  --config <file> --log-level DEBUG|INFO|WARN|ERROR --help\n");
}

// nextArg：取 argv 中当前选项的下一个参数值；缺值时抛 E_ARG(1)，返回非空宽字符串。
static std::wstring nextArg(int& i, int argc, wchar_t** argv) {
    if (i + 1 >= argc || argv[i + 1][0] == L'\0')
        throw CardError(1, "E_ARG", "missing value for command line option");
    ++i; return argv[i];
}

// parseCli：扫描 argv 构造初始 Config；--help 打印后 std::exit(0)，未知参数或非法枚举抛 E_ARG(1)。
Config parseCli(int argc, wchar_t** argv) {
    Config c;
    c.cfgPath = L"./cskf.json";
    for (int i = 1; i < argc; ++i) {
        std::wstring a = argv[i];
        if (a == L"--help") { usage(); std::exit(0); }
        else if (a == L"--selftest") c.action = L"selftest";
        else if (a == L"--apply") c.action = L"apply";
        else if (a == L"--trigger") c.action = L"trigger";
        else if (a == L"--cleanup") c.action = L"cleanup";
        else if (a == L"--action") c.action = nextArg(i, argc, argv);
        else if (a == L"--launch") c.launch = nextArg(i, argc, argv);
        else if (a == L"--config") { c.cfgPath = nextArg(i, argc, argv); c.explicitConfig = true; }
        else if (a == L"--log-level") c.cliVals[L"log_level"] = nextArg(i, argc, argv);
        else if (a == L"--host-exe") c.cliVals[L"host_exe"] = nextArg(i, argc, argv);
        else if (a == L"--dll-path") c.cliVals[L"dll_path"] = nextArg(i, argc, argv);
        else if (a == L"--missing-dll") c.cliVals[L"missing_dll"] = nextArg(i, argc, argv);
        else if (a == L"--writable-dir") c.cliVals[L"writable_dir"] = nextArg(i, argc, argv);
        else if (a == L"--apppath-key") c.cliVals[L"apppath_key"] = nextArg(i, argc, argv);
        else if (a == L"--with-apppath-path") c.withApppathPath = true;
        else if (a == L"--child-cwd") c.childCwd = nextArg(i, argc, argv);
        else if (a == L"--backup") c.backupPath = nextArg(i, argc, argv);
        else if (a == L"--keep-dll") c.keepDll = true;
        else throw CardError(1, "E_ARG", "unknown command line argument");
    }
    if (c.action != L"selftest" && c.action != L"apply" &&
        c.action != L"trigger" && c.action != L"cleanup")
        throw CardError(1, "E_ARG", "--action must be selftest/apply/trigger/cleanup");
    if (c.launch != L"all" && c.launch != L"shell-execute" && c.launch != L"createprocess")
        throw CardError(1, "E_ARG", "--launch must be all/shell-execute/createprocess");
    return c;
}
```
条件：见卡头前提；参数为 `wmain` 传入的原生宽字符串，中文路径不经 ANSI 代码页转换；`nextArg` 的形参 `opt` 仅保留语义接口，错误消息不回显完整参数值。
检测/噪声：解析阶段只读 argv 与调用 `printf`，不写文件、注册表或环境变量；`--help` 退出码为 0，不产生子进程。

### 5. JSON 配置读取与四层合并、格式校验

本段实现 `envGet`、配置文件读取 `readConfigRaw` 与 `loadConfig`：按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 编译期宏」合并 7 个字段，拒绝 BOM、非 UTF-8、超 1 MiB、语法错误与已知字段非字符串，随后校验 App Paths 键路径、模块裸名与 Windows 目录排除，并设置日志过滤级别。

```cpp
// app_paths_operator.cpp 第 5/10 段：JSON 配置读取与四层合并、格式校验
// envGet：读取当前进程环境变量值；未设置或空串统一返回空 wstring（视为未设置）。
std::wstring envGet(const wchar_t* name) {
    DWORD n = GetEnvironmentVariableW(name, nullptr, 0);
    if (n == 0) return {};
    std::wstring buf(n, L'\0');
    DWORD got = GetEnvironmentVariableW(name, &buf[0], n);
    if (got == 0 || got >= n) return {};
    buf.resize(got);
    return buf;
}

// readConfigRaw：读取配置文件原始字节并写 outExists；默认文件不存在返回空串，显式缺失抛 E_ARG。
std::string readConfigRaw(const std::wstring& path, bool explicitCfg, bool& outExists) {
    outExists = false;
    HANDLE h = CreateFileW(path.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        if (e == ERROR_FILE_NOT_FOUND || e == ERROR_PATH_NOT_FOUND) {
            if (explicitCfg) throw CardError(1, "E_ARG", "explicit --config file not found");
            return {};
        }
        if (e == ERROR_ACCESS_DENIED) throw CardError(4, "E_PERM", "config file read denied");
        throw CardError(2, "E_INTERNAL", "config file open failed");
    }
    outExists = true;
    std::string data;
    char chunk[8192]; DWORD got = 0;
    for (;;) {
        if (!ReadFile(h, chunk, sizeof(chunk), &got, nullptr)) {
            DWORD e = GetLastError(); CloseHandle(h);
            throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                            e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                            "config file read failed");
        }
        if (got == 0) break;
        data.append(chunk, got);
        if (data.size() > kMaxCfgBytes) { CloseHandle(h); throw CardError(3, "E_JSON", "config exceeds 1 MiB"); }
    }
    CloseHandle(h);
    return data;
}

// narrowAscii：把纯 ASCII 窄宏字符串转为宽字符串（编译期默认宏只含 ASCII 路径字符）。
std::wstring narrowAscii(const char* s) {
    std::wstring w;
    for (const char* p = s; *p; ++p) w += static_cast<wchar_t>(static_cast<unsigned char>(*p));
    return w;
}

// loadConfig：完成四层合并与字段约束校验，返回最终 Config；所有错误按 D02 退出码/短码抛出。
Config loadConfig(Config c) {
    // 配置路径优先级：显式 --config > CSKF_CONFIG 环境变量 > 编译默认宏；非空环境变量视为显式指定
    if (!c.explicitConfig) {
        std::wstring envCfg = envGet(L"CSKF_CONFIG");
        if (!envCfg.empty()) { c.cfgPath = envCfg; c.explicitConfig = true; }
        else c.cfgPath = narrowAscii(CSKF_CONFIG_DEFAULT);
    }
    bool exists = false;
    std::string raw = readConfigRaw(c.cfgPath, c.explicitConfig, exists);
    std::map<std::wstring, std::wstring> jsonStr;
    std::set<std::wstring> nonStr;
    std::set<std::wstring> allKeys;
    if (exists) {
        if (raw.size() >= 3 && static_cast<unsigned char>(raw[0]) == 0xEF &&
            static_cast<unsigned char>(raw[1]) == 0xBB && static_cast<unsigned char>(raw[2]) == 0xBF)
            throw CardError(3, "E_JSON", "config has UTF-8 BOM");
        std::wstring wtext;
        if (!utf8ToWide(raw, wtext)) throw CardError(3, "E_JSON", "config is not valid UTF-8");
        MiniJson parser(wtext);
        if (!parser.parse()) throw CardError(3, "E_JSON", "config JSON syntax/structure invalid");
        jsonStr = parser.strings; nonStr = parser.nonStr;
        for (const auto& kv : jsonStr) allKeys.insert(kv.first);
        for (const auto& k : nonStr) allKeys.insert(k);
    }
    const std::set<std::wstring> known = {L"host_exe", L"dll_path", L"missing_dll",
        L"writable_dir", L"apppath_key", L"log_level"};
    for (const auto& k : allKeys) {
        if (nonStr.count(k) && known.count(k))
            throw CardError(3, "E_VERIFY", "config field must be a JSON string");
        if (!known.count(k))
            emitLog(2, "WARN", "config.unknown_field", 0, L"unknown config key ignored (name redacted)");
    }
    if (!exists) emitLog(2, "WARN", "config.default_missing", 0, L"default config missing; using env/macro/CLI defaults");
    // merge 按 CLI > CSKF_* 环境变量 > JSON > 编译宏顺序取第一个非空值
    auto merge = [&](const wchar_t* field, const wchar_t* envName, const char* defMacro) -> std::wstring {
        auto it = c.cliVals.find(field);
        if (it != c.cliVals.end()) return it->second;
        std::wstring e = envGet(envName);
        if (!e.empty()) return e;
        auto j = jsonStr.find(field);
        if (j != jsonStr.end()) return j->second;
        return narrowAscii(defMacro);
    };
    c.hostExe = merge(L"host_exe", L"CSKF_HOST_EXE", CSKF_HOST_EXE_DEFAULT);
    c.dllPath = merge(L"dll_path", L"CSKF_DLL_PATH", CSKF_DLL_PATH_DEFAULT);
    c.missingDll = merge(L"missing_dll", L"CSKF_MISSING_DLL", CSKF_MISSING_DLL_DEFAULT);
    c.writableDir = merge(L"writable_dir", L"CSKF_WRITABLE_DIR", CSKF_WRITABLE_DIR_DEFAULT);
    c.apppathKey = merge(L"apppath_key", L"CSKF_APPPATH_KEY", CSKF_APPPATH_KEY_DEFAULT);
    c.logLevel = merge(L"log_level", L"CSKF_LOG_LEVEL", CSKF_LOG_LEVEL_DEFAULT);
    int lv = levelOf(c.logLevel.c_str());
    if (lv < 0) throw CardError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR");
    g_logLevel = lv;

    // 路径与键名安全边界校验：App Paths 仅限 HKCU 固定分支一层子键，且子键名等于宿主文件名
    c.hostExe = absPathW(c.hostExe);
    c.writableDir = absPathW(c.writableDir);
    c.dllPath = absPathW(c.dllPath);
    if (!c.childCwd.empty()) c.childCwd = absPathW(c.childCwd);
    if (c.hostExe.size() < 5 || !ieq(c.hostExe.substr(c.hostExe.size() - 4), L".exe"))
        throw CardError(1, "E_ARG", "host_exe must be a full .exe path");
    if (!iStartsWith(c.apppathKey, kAppPathsPrefix))
        throw CardError(1, "E_ARG", "apppath_key must start with HKCU App Paths prefix");
    std::wstring leaf = c.apppathKey.substr(kAppPathsPrefix.size());
    std::wstring hostBase = c.hostExe.substr(c.hostExe.find_last_of(L'\\') + 1);
    if (leaf.find(L'\\') != std::wstring::npos || !ieq(leaf, hostBase))
        throw CardError(1, "E_ARG", "apppath_key leaf must equal host_exe filename");
    if (c.missingDll.size() < 5 || c.missingDll.size() > 64 ||
        !ieq(c.missingDll.substr(c.missingDll.size() - 4), L".dll") ||
        c.missingDll.find(L'\\') != std::wstring::npos || c.missingDll.find(L'/') != std::wstring::npos ||
        c.missingDll[0] == L'.')
        throw CardError(1, "E_ARG", "missing_dll must be a bare .dll filename");

    wchar_t winDir[MAX_PATH] = {};
    GetWindowsDirectoryW(winDir, MAX_PATH);
    std::wstring winPrefix = std::wstring(winDir) + L"\\";
    if (iStartsWith(c.hostExe, winPrefix) || iStartsWith(c.writableDir, winPrefix))
        throw CardError(1, "E_ARG", "host_exe or writable_dir must not be inside Windows directory");
    emitLog(1, "INFO", "config.loaded", 0,
            L"config loaded: host=" + hostBase + L" dll=" + c.missingDll +
            L" log_level=" + c.logLevel + L" json_loaded=" + (exists ? L"1" : L"0"));
    return c;
}
```
条件：见卡头前提；本段只读取配置文件与进程环境变量并做内存校验，不写注册表或磁盘；`--action` 与 `--launch` 枚举在 `parseCli` 已校验。
检测/噪声：读取 `cskf.json` 可能产生普通文件读取审计（Sysmon 默认无此类事件）；日志只输出宿主文件名、模块名与级别，不输出完整目录、未知字段值或环境变量内容。

### 6. 注册表原始读取、KnownDLLs 与安全搜索模式查询

本段封装注册表原始值读取 `readRegRaw`（保留 `REG_SZ`/`REG_EXPAND_SZ` 类型与未展开的 `%...%` 串）、写字符串值 `writeRegStr`、删值 `deleteRegVal`，以及只读的 KnownDLLs 枚举 `isKnownDll`、`SafeDllSearchMode` 查询 `readSafeDllSearchMode` 和进程 PATH 刷新 `refreshOwnProcessPath`。

```cpp
// app_paths_operator.cpp 第 6/10 段：注册表读取、KnownDLLs 查询与进程 PATH 刷新
// RawRegValue：保存一次原始注册表读取结果；data 已去掉末尾 NUL，未对 REG_EXPAND_SZ 做环境变量展开。
struct RawRegValue {
    bool keyExists = false, valueExists = false;
    DWORD type = REG_SZ;
    std::wstring data;
};

// readRegRaw：读取 root\sub 下 valName 的原始字符串与类型；拒绝访问抛 E_PERM(4)，其他错误抛 E_INTERNAL(2)。
RawRegValue readRegRaw(HKEY root, const std::wstring& sub, const wchar_t* valName) {
    RawRegValue r;
    HKEY h = nullptr;
    LONG rc = RegOpenKeyExW(root, sub.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (rc == ERROR_FILE_NOT_FOUND) return r;  // 键不存在：keyExists=false，非错误
    if (rc != ERROR_SUCCESS)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2,
                        rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "RegOpenKeyExW read failed: " + std::to_string(rc));
    r.keyExists = true;
    DWORD type = 0, bytes = 0;
    rc = RegQueryValueExW(h, valName, nullptr, &type, nullptr, &bytes);
    if (rc == ERROR_FILE_NOT_FOUND) { RegCloseKey(h); return r; }  // 值不存在
    if (rc != ERROR_SUCCESS) {
        RegCloseKey(h);
        throw CardError(2, "E_INTERNAL", "RegQueryValueExW size query failed");
    }
    std::vector<BYTE> buf(bytes ? bytes : sizeof(wchar_t), 0);
    DWORD cap = static_cast<DWORD>(buf.size());
    rc = RegQueryValueExW(h, valName, nullptr, &type, buf.data(), &cap);
    RegCloseKey(h);
    if (rc != ERROR_SUCCESS)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2,
                        rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "RegQueryValueExW read failed");
    r.valueExists = true; r.type = type;
    if (type == REG_SZ || type == REG_EXPAND_SZ) {
        size_t chars = cap / sizeof(wchar_t);
        r.data.assign(reinterpret_cast<const wchar_t*>(buf.data()), chars);
        while (!r.data.empty() && r.data.back() == L'\0') r.data.pop_back();
    }
    return r;
}

// writeRegStr：调用 RegSetKeyValueW 写 REG_SZ 或 REG_EXPAND_SZ；lpValueName 传空串即写默认值。
void writeRegStr(HKEY root, const std::wstring& sub, const wchar_t* name,
                 DWORD type, const std::wstring& val) {
    DWORD bytes = static_cast<DWORD>((val.size() + 1) * sizeof(wchar_t));  // 必须包含结尾 NUL 字节数
    LONG rc = RegSetKeyValueW(root, sub.c_str(), name, type, val.c_str(), bytes);
    if (rc != ERROR_SUCCESS)
        throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2,
                        rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL",
                        "RegSetKeyValueW failed: " + std::to_string(rc));
}

// isKnownDll：只读枚举 HKLM KnownDLLs 值名与数据，判断候选模块名是否为系统已知模块（KnownDLL 不走磁盘 PATH）。
bool isKnownDll(const std::wstring& dllName) {
    const std::wstring sub = L"SYSTEM\\CurrentControlSet\\Control\\Session Manager\\KnownDLLs";
    HKEY h = nullptr;
    if (RegOpenKeyExW(HKEY_LOCAL_MACHINE, sub.c_str(), 0, KEY_QUERY_VALUE, &h) != ERROR_SUCCESS)
        return false;  // 读取失败时不阻断，宿主路径核对仍会兜底识别非预期加载
    bool found = false;
    for (DWORD idx = 0; !found; ++idx) {
        wchar_t vname[256] = {}, vdata[512] = {};
        DWORD vn = 256, vd = sizeof(vdata), type = 0;
        LONG rc = RegEnumValueW(h, idx, vname, &vn, nullptr, &type,
                                reinterpret_cast<LPBYTE>(vdata), &vd);
        if (rc == ERROR_NO_MORE_ITEMS) break;
        if (rc != ERROR_SUCCESS) continue;
        if (ieq(vname, dllName) || (type == REG_SZ && ieq(std::wstring(vdata), dllName))) found = true;
    }
    RegCloseKey(h);
    return found;
}

// readSafeDllSearchMode：只读查询 HKLM SafeDllSearchMode；默认 1，查询到 0 返回 0，其他异常返回 -1。
int readSafeDllSearchMode() {
    DWORD val = 1, size = sizeof(val), type = 0;
    LONG rc = RegGetValueW(HKEY_LOCAL_MACHINE,
        L"SYSTEM\\CurrentControlSet\\Control\\Session Manager",
        L"SafeDllSearchMode", RRF_RT_REG_DWORD, &type, &val, &size);
    if (rc == ERROR_FILE_NOT_FOUND) return 1;  // 值缺失时系统默认启用安全 DLL 搜索
    if (rc != ERROR_SUCCESS || val > 1) return -1;
    return static_cast<int>(val);
}

// expandEnvW：展开字符串中的 %VAR%（基于当前进程环境块），失败时返回原串。
std::wstring expandEnvW(const std::wstring& raw) {
    if (raw.empty()) return {};
    DWORD n = ExpandEnvironmentStringsW(raw.c_str(), nullptr, 0);
    if (n == 0) return raw;
    std::wstring out(n, L'\0');
    DWORD got = ExpandEnvironmentStringsW(raw.c_str(), &out[0], n);
    if (got == 0 || got > n) return raw;
    out.resize(got - 1);  // 去掉展开结果末尾的 NUL
    return out;
}

// refreshOwnProcessPath：用系统原始 PATH + 用户原始 PATH 重算当前进程 PATH（不影响注册表或其他进程）。
void refreshOwnProcessPath() {
    RawRegValue sys = readRegRaw(HKEY_LOCAL_MACHINE,
        L"SYSTEM\\CurrentControlSet\\Control\\Session Manager\\Environment", L"Path");
    RawRegValue usr = readRegRaw(HKEY_CURRENT_USER, L"Environment", L"Path");
    std::wstring combined = sys.data + L";" + usr.data;
    std::wstring expanded = expandEnvW(combined);
    if (SetEnvironmentVariableW(L"PATH", expanded.c_str()))
        emitLog(1, "INFO", "env.process_path_refreshed", 0, L"process PATH rebuilt from registry for CreateProcess inheritance");
    else
        emitLog(2, "WARN", "env.process_path_refreshed", 2, L"SetEnvironmentVariableW(PATH) failed");
}
```
条件：见卡头前提；KnownDLLs 与 `SafeDllSearchMode` 均只读 HKLM（普通用户可读），不写 HKLM；`refreshOwnProcessPath` 只改本进程环境块。
检测/噪声：只读 HKLM 注册表查询（Sysmon 默认不记录注册表读取）；`SetEnvironmentVariableW` 只影响当前进程内存环境块，不产生 Sysmon 12/13。

### 7. App Paths 与用户 Path 写入、备份回滚与环境广播

本段实现 `WM_SETTINGCHANGE` 广播、PATH 分号项查重追加、`BackupState` 快照读写与恢复。备份在改动注册表前落盘；App Paths 目标键已存在时拒绝覆盖；用户 PATH 按原类型写回，恢复时精确还原原字符串与类型（或删除本卡新建的值）并广播环境变更。

```cpp
// app_paths_operator.cpp 第 7/10 段：App Paths/用户 Path 写入、备份回滚与广播
// subKeyOf：把已校验为 HKCU\... 的完整键路径转为相对 HKEY_CURRENT_USER 的子键路径。
std::wstring subKeyOf(const std::wstring& fullKey) {
    if (!iStartsWith(fullKey, L"HKCU\\")) throw CardError(1, "E_ARG", "only HKCU key allowed");
    return fullKey.substr(5);
}

// broadcastEnvChange：向顶层窗口广播 WM_SETTINGCHANGE(Environment)（5 秒超时/窗口），通知 Explorer 刷新环境。
void broadcastEnvChange() {
    DWORD_PTR result = 0;
    LRESULT ok = SendMessageTimeoutW(HWND_BROADCAST, WM_SETTINGCHANGE, 0,
        reinterpret_cast<LPARAM>(L"Environment"), SMTO_ABORTIFHUNG, 5000, &result);
    emitLog(ok ? 1 : 2, ok ? "INFO" : "WARN", "env.broadcast", ok ? 0 : 2,
            ok ? L"WM_SETTINGCHANGE(Environment) broadcast sent" : L"WM_SETTINGCHANGE broadcast partial/timeout");
}

// trimEntry：去掉 PATH 单项两端空格/引号与末尾反斜杠，便于大小写不敏感比较。
std::wstring trimEntry(std::wstring e) {
    auto cut = [](wchar_t c) { return c == L' ' || c == L'"' || c == L'\t'; };
    while (!e.empty() && cut(e.front())) e.erase(e.begin());
    while (!e.empty() && (cut(e.back()) || e.back() == L'\\')) e.pop_back();
    return e;
}

// userPathContains：把原始 PATH 按分号切分后查重，判断目录是否已在用户 PATH 中（空项跳过）。
bool userPathContains(const std::wstring& list, const std::wstring& dir) {
    std::wstring target = trimEntry(dir), item;
    for (size_t i = 0; i <= list.size(); ++i) {
        if (i == list.size() || list[i] == L';') {
            if (!item.empty() && ieq(trimEntry(item), target)) return true;
            item.clear();
        } else item += list[i];
    }
    return false;
}

// appendUserPath：保留原 REG_SZ/REG_EXPAND_SZ 类型与未展开串，幂等追加 dir；若类型不是字符串型按 E_VERIFY 拒绝。
void appendUserPath(const std::wstring& dir) {
    RawRegValue cur = readRegRaw(HKEY_CURRENT_USER, L"Environment", L"Path");
    if (cur.valueExists && cur.type != REG_SZ && cur.type != REG_EXPAND_SZ)
        throw CardError(3, "E_VERIFY", "HKCU Environment Path has non-string type");
    DWORD type = cur.valueExists ? cur.type : REG_EXPAND_SZ;  // 新建用户 Path 默认 REG_EXPAND_SZ
    if (cur.valueExists && userPathContains(cur.data, dir)) {
        emitLog(1, "INFO", "reg.userpath_append", 0, L"writable dir already present in user PATH; no duplicate added");
        return;
    }
    std::wstring next = cur.data.empty() ? dir : (cur.data.back() == L';' ? cur.data + dir : cur.data + L";" + dir);
    writeRegStr(HKEY_CURRENT_USER, L"Environment", L"Path", type, next);
    emitLog(1, "INFO", "reg.userpath_append", 0, L"appended writable dir to HKCU Environment Path; type preserved",
            "", static_cast<long long>(dir.size()));
}

// BackupState：记录 apply 前的 HKCU Environment Path 原值/类型/存在性以及本卡暂存 DLL 路径。
// App Paths 目标键在 apply 前必须不存在，故回滚策略固定为删除整棵子键，无需逐项还原值。
struct BackupState {
    bool envExisted = false;
    DWORD envType = REG_EXPAND_SZ;
    std::wstring envData, stagedDll;
};

// writeSmallFile：以覆盖方式写小文本文件（备份文件）；失败抛 E_PERM/E_INTERNAL，不返回部分写入结果。
void writeSmallFile(const std::wstring& path, const std::string& text) {
    HANDLE h = CreateFileW(path.c_str(), GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                           FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE) {
        DWORD e = GetLastError();
        throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                        e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "backup file write open failed");
    }
    DWORD written = 0;
    BOOL ok = WriteFile(h, text.data(), static_cast<DWORD>(text.size()), &written, nullptr);
    CloseHandle(h);
    if (!ok || written != text.size()) throw CardError(2, "E_INTERNAL", "backup file WriteFile incomplete");
}

// saveBackup：把快照按 TAB 分隔键值与十六进制字符串编码写盘，保证 PATH 中的特殊字符不破坏行结构。
void saveBackup(const std::wstring& path, const BackupState& b) {
    std::string s;
    auto line = [&](const char* k, const std::string& v) { s += k; s += '\t'; s += v; s += '\n'; };
    line("env_existed", b.envExisted ? "1" : "0");
    line("env_type", std::to_string(b.envType));
    line("env_data", hexOf(b.envData));
    line("staged_dll", hexOf(b.stagedDll));
    writeSmallFile(path, s);
}

// hexToW：把十六进制文本还原为 UTF-16 宽字符串；非十六进制字符或奇数长度时跳过非法位。
std::wstring hexToW(const std::string& s) {
    auto nib = [](char c) -> int {
        if (c >= '0' && c <= '9') return c - '0';
        if (c >= 'a' && c <= 'f') return c - 'a' + 10;
        if (c >= 'A' && c <= 'F') return c - 'A' + 10;
        return -1;
    };
    std::wstring out;
    if (s.size() % 4 != 0) return out;  // 每个 wchar_t 固定编码 4 个十六进制字符
    for (size_t i = 0; i < s.size(); i += 4) {
        int a = nib(s[i]), b = nib(s[i + 1]), c = nib(s[i + 2]), d = nib(s[i + 3]);
        if (a < 0 || b < 0 || c < 0 || d < 0) return {};
        // UTF-16LE 字节序：前两位 a,b 拼低字节，后两位 c,d 拼高字节
        out += static_cast<wchar_t>(((a << 4) | b) | (((c << 4) | d) << 8));
    }
    return out;
}

// restoreFromBackup：读取备份文件恢复 App Paths 与用户 Path，按需删除暂存 DLL 并复验，最后删除备份文件。
// 找不到备份文件时不盲删任何注册表项，只抛 E_ARG(1) 提醒改用快照或手工核对。
void restoreFromBackup(const Config& c, bool removeDll) {
    HANDLE h = CreateFileW(c.backupPath.c_str(), GENERIC_READ, FILE_SHARE_READ, nullptr,
                           OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    if (h == INVALID_HANDLE_VALUE)
        throw CardError(1, "E_ARG", "backup file not found; refusing blind registry deletion");
    std::string text; char buf[4096]; DWORD got = 0;
    while (ReadFile(h, buf, sizeof(buf), &got, nullptr) && got > 0) text.append(buf, got);
    CloseHandle(h);

    std::map<std::string, std::string> kv;
    std::istringstream iss(text); std::string row;
    while (std::getline(iss, row)) {
        if (!row.empty() && row.back() == '\r') row.pop_back();
        size_t tab = row.find('\t');
        if (tab != std::string::npos) kv[row.substr(0, tab)] = row.substr(tab + 1);
    }
    // App Paths 键为 apply 新建：删除整棵子键（不存在则忽略 ERROR_FILE_NOT_FOUND）
    LONG drc = RegDeleteTreeW(HKEY_CURRENT_USER, subKeyOf(c.apppathKey).c_str());
    if (drc != ERROR_SUCCESS && drc != ERROR_FILE_NOT_FOUND)
        throw CardError(drc == ERROR_ACCESS_DENIED ? 4 : 2,
                        drc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "RegDeleteTreeW cleanup failed");
    if (kv["env_existed"] == "1") {
        writeRegStr(HKEY_CURRENT_USER, L"Environment", L"Path",
                    static_cast<DWORD>(std::stoul(kv["env_type"])), hexToW(kv["env_data"]));
    } else {
        RegDeleteKeyValueW(HKEY_CURRENT_USER, L"Environment", L"Path");  // 原本无 Path 值时删除新建值
    }
    if (removeDll && !kv["staged_dll"].empty()) DeleteFileW(hexToW(kv["staged_dll"]).c_str());
    DeleteFileW(c.backupPath.c_str());
    broadcastEnvChange();
    emitLog(1, "INFO", "cleanup.restored", 0, L"restored App Paths and HKCU user Path from backup");
}
```
条件：见卡头前提；`restoreFromBackup` 依赖 `apply` 生成的备份文件（需 `<sstream>` 与 `<string>`，见第 1 段 include）；`RegDeleteKeyValueW`/`RegDeleteTreeW` 只作用于 `HKCU`。
检测/噪声：App Paths 新建子键产生 Sysmon 12（`CreateKey`），默认值/`Path` 值与用户 `Path` 写入产生 Sysmon 13（`SetValue`，`TargetObject` 通常显示 `HKU\<SID>\...`）；`RegDeleteTreeW`/`RegDeleteKeyValueW` 删除时另有 Sysmon 12 `DeleteKey`；`WM_SETTINGCHANGE` 本身不产生注册表事件。

### 8. 非全路径启动封装：ShellExecuteExW 与 CreateProcessW

本段定义启动结果 `LaunchResult`、宿主参数拼接 `buildHostParams` 与两种启动封装。`launchShellExecute` 的 `lpFile` 由调用方传裸文件名以触发 App Paths 查找；`launchCreateProcess` 的 `lpApplicationName` 与可写 `lpCommandLine` 分开传入以复现清单中的 `CreateProcessW` 非全路径调用形态。两者均记录启动错误码、子进程退出码并关闭句柄。

```cpp
// app_paths_operator.cpp 第 8/10 段：ShellExecuteExW 与 CreateProcessW 启动封装
// LaunchResult：一次进程启动的可观测摘要；started 表示进程对象已创建，exited 表示在超时内正常退出。
struct LaunchResult {
    bool started = false, exited = false, timedOut = false;
    DWORD launchErr = 0, exitCode = 0xFFFFFFFF;
};

// quoteArg：为命令行参数中的路径加双引号；拒绝内嵌双引号以防参数注入。
std::wstring quoteArg(const std::wstring& s) {
    if (s.find(L'"') != std::wstring::npos) throw CardError(1, "E_ARG", "quote inside path argument");
    return L"\"" + s + L"\"";
}

// baseNameOf：取路径最后一段文件名，如 C:\CSKF\lab\host\demo-host.exe -> demo-host.exe。
std::wstring baseNameOf(const std::wstring& p) {
    size_t pos = p.find_last_of(L"\\/");
    return pos == std::wstring::npos ? p : p.substr(pos + 1);
}

// buildHostParams：拼接传给自备宿主的命令行参数；只传模块名、预期目录与策略名，不传真实凭据。
std::wstring buildHostParams(const Config& c, const std::wstring& policy) {
    return L"--dll " + quoteArg(c.missingDll) + L" --expect-dir " + quoteArg(c.writableDir) +
           L" --policy " + policy;
}

// launchShellExecute：调用 ShellExecuteExW 启动 fileToken（可传裸 EXE 名触发 App Paths 查找）。
// cwd 为空则 lpDirectory=nullptr（Shell 默认用宿主 EXE 所在目录作 CWD）；失败写 launchErr，超时不强杀进程。
LaunchResult launchShellExecute(const std::wstring& fileToken, const std::wstring& params,
                                const std::wstring& cwd) {
    LaunchResult r;
    SHELLEXECUTEINFOW sei{};
    sei.cbSize = sizeof(sei);
    // NOCLOSEPROCESS 取回子进程句柄用于核对退出码；FLAG_NO_UI 抑制找不到文件时的弹窗阻塞靶场
    sei.fMask = SEE_MASK_NOCLOSEPROCESS | SEE_MASK_FLAG_NO_UI;
    sei.hwnd = nullptr;
    sei.lpVerb = nullptr;  // 默认 open 动词，走 App Paths 解析
    sei.lpFile = fileToken.c_str();
    sei.lpParameters = params.empty() ? nullptr : params.c_str();
    sei.lpDirectory = cwd.empty() ? nullptr : cwd.c_str();
    sei.nShow = SW_HIDE;

    BOOL ok = ShellExecuteExW(&sei);
    DWORD gle = GetLastError();  // 立即保存 GetLastError，避免后续调用覆盖
    if (!ok || sei.hProcess == nullptr) {
        r.launchErr = ok ? ERROR_NO_SYSTEM_RESOURCES : gle;
        // ShellExecuteEx 返回 FALSE 时 hInstApp 在 <=32 区间携带 SE_ERR_* 错误码，一并折算记录
        if (!ok) {
            DWORD hinst = static_cast<DWORD>(reinterpret_cast<INT_PTR>(sei.hInstApp));
            if (hinst > 0 && hinst <= 32) r.launchErr = hinst;
        }
        if (sei.hProcess) CloseHandle(sei.hProcess);
        emitLog(1, "INFO", "launch.shell_execute", 1,
                L"ShellExecuteExW file=" + fileToken + L" failed err=" + std::to_wstring(r.launchErr));
        return r;
    }

    r.started = true;
    DWORD wr = WaitForSingleObject(sei.hProcess, kChildWaitMs);
    if (wr == WAIT_OBJECT_0) {
        r.exited = GetExitCodeProcess(sei.hProcess, &r.exitCode) != 0;
    } else {
        r.timedOut = (wr == WAIT_TIMEOUT);
    }
    CloseHandle(sei.hProcess);  // 宿主为一次性测试进程，不在操作器内遗留句柄；残留进程由收尾按命令行核对
    emitLog(r.exited && r.exitCode == 0 ? 1 : 2,
            (r.exited && r.exitCode == 0) ? "INFO" : "WARN", "launch.shell_execute",
            r.exited && r.exitCode == 0 ? 0 : 3,
            L"ShellExecuteExW file=" + fileToken + L" started=1 child_exit=" +
            std::to_wstring(r.exitCode) + L" timeout=" + (r.timedOut ? L"1" : L"0"),
            "", r.exited ? static_cast<long long>(r.exitCode) : -1LL);
    return r;
}

// launchCreateProcess：调用 CreateProcessW；appName 为 lpApplicationName（可传裸名），cmdInit 为初始命令行。
// 子进程默认继承操作器当前进程环境块（含已刷新 PATH），创建标志不带 CREATE_SUSPENDED 等额外控制。
LaunchResult launchCreateProcess(const std::wstring& appName, const std::wstring& cmdInit,
                                 const std::wstring& cwd) {
    LaunchResult r;
    std::vector<wchar_t> cmd(cmdInit.begin(), cmdInit.end());
    cmd.push_back(L'\0');  // CreateProcessW 要求 lpCommandLine 可写且带终止 NUL
    STARTUPINFOW si{}; si.cb = sizeof(si);
    PROCESS_INFORMATION pi{};
    BOOL ok = CreateProcessW(appName.empty() ? nullptr : appName.c_str(), cmd.data(),
        nullptr, nullptr, FALSE, 0, nullptr,
        cwd.empty() ? nullptr : cwd.c_str(), &si, &pi);
    if (!ok) {
        r.launchErr = GetLastError();
        emitLog(1, "INFO", "launch.create_process", 1,
                L"CreateProcessW failed app=" + (appName.empty() ? L"(null)" : appName) +
                L" err=" + std::to_wstring(r.launchErr));
        return r;
    }
    CloseHandle(pi.hThread);  // 不需要子线程句柄，立即关闭防止句柄泄漏
    r.started = true;
    DWORD wr = WaitForSingleObject(pi.hProcess, kChildWaitMs);
    if (wr == WAIT_OBJECT_0) r.exited = GetExitCodeProcess(pi.hProcess, &r.exitCode) != 0;
    else r.timedOut = (wr == WAIT_TIMEOUT);
    CloseHandle(pi.hProcess);
    emitLog(r.exited && r.exitCode == 0 ? 1 : 2,
            (r.exited && r.exitCode == 0) ? "INFO" : "WARN", "launch.create_process",
            r.exited && r.exitCode == 0 ? 0 : 3,
            L"CreateProcessW app=" + (appName.empty() ? L"(null)" : appName) +
            L" started=1 child_exit=" + std::to_wstring(r.exitCode));
    return r;
}
```
条件：见卡头前提；`<sstream>` 用于第 7 段 `std::istringstream`（见第 1 段 include 补充），本段只需 `<shellapi.h>`；`childCwd` 若指定须为存在目录且不含同名测试 DLL，以免 CWD 先于 PATH 命中干扰对照。
检测/噪声：每次成功创建子进程产生 Sysmon 1 与 Security 4688（若启用命令行审计）：`ShellExecuteExW` 裸名启动时 `CommandLine` 常为解析后的路径或含裸名的拼接形态，`CreateProcessW` 传入裸命令行时 `CommandLine` 以相对名开头而 `Image` 为全路径；随后宿主 DLL 加载产生 Sysmon 7（若启用）。

### 9. 自检、暂存 DLL、apply 事务写入与 cleanup

本段实现只读自检 `runSelftest`、不覆盖暂存 `stageDll`、带回滚保护的 `runApply` 与带复验的 `runCleanup`。`apply` 在写注册表前先保存备份文件（若旧备份仍在则拒绝重复 apply），任何中途异常都触发恢复备份，避免留下改了一半的用户环境。

```cpp
// app_paths_operator.cpp 第 9/10 段：自检、暂存 DLL、apply 与 cleanup 动作
// fileExistsW：判断路径为存在的普通文件（排除目录与不存在）；只读属性，不打开句柄。
bool fileExistsW(const std::wstring& p) {
    DWORD a = GetFileAttributesW(p.c_str());
    return a != INVALID_FILE_ATTRIBUTES && !(a & FILE_ATTRIBUTE_DIRECTORY);
}

// keyExistsW：判断注册表子键是否存在；只查询打开并立即关闭，拒绝访问抛 E_PERM。
bool keyExistsW(HKEY root, const std::wstring& sub) {
    HKEY h = nullptr;
    LONG rc = RegOpenKeyExW(root, sub.c_str(), 0, KEY_QUERY_VALUE, &h);
    if (rc == ERROR_SUCCESS) { RegCloseKey(h); return true; }
    if (rc == ERROR_FILE_NOT_FOUND) return false;
    throw CardError(rc == ERROR_ACCESS_DENIED ? 4 : 2,
                    rc == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "RegOpenKeyExW probe failed");
}

// runSelftest：只读汇总安全搜索模式、App Paths 键/默认值现状、用户 PATH 是否含目录与文件就绪状态。
// 不写注册表、不复制文件、不启动子进程；KnownDLL 冲突仍按校验失败返回 3，提醒更换 <MISSING_DLL>。
int runSelftest(const Config& c) {
    if (isKnownDll(c.missingDll))
        throw CardError(3, "E_VERIFY", "missing_dll is in HKLM KnownDLLs; choose a self-built name");
    int sdsm = readSafeDllSearchMode();
    RawRegValue appDef = readRegRaw(HKEY_CURRENT_USER, subKeyOf(c.apppathKey), L"");
    RawRegValue env = readRegRaw(HKEY_CURRENT_USER, L"Environment", L"Path");
    bool hostOk = fileExistsW(c.hostExe), srcDllOk = fileExistsW(c.dllPath);
    bool dstFree = !fileExistsW(c.writableDir + L"\\" + c.missingDll);
    bool inPath = env.valueExists && userPathContains(env.data, c.writableDir);

    std::string summary =
        "selftest: safe_dll_search_mode=" + std::to_string(sdsm) +
        " apppath_key_exists=" + std::to_string(keyExistsW(HKEY_CURRENT_USER, subKeyOf(c.apppathKey))) +
        " apppath_default_matches=" + std::to_string(appDef.valueExists && appDef.data == c.hostExe) +
        " user_path_has_dir=" + std::to_string(inPath) +
        " host_exe_exists=" + std::to_string(hostOk) +
        " src_dll_exists=" + std::to_string(srcDllOk) +
        " target_dll_free=" + std::to_string(dstFree) + "\n";
    std::fwrite(summary.data(), 1, summary.size(), stdout);
    emitLog(1, "INFO", "selftest.ok", 0,
            L"read-only selftest completed: safe_dll_search_mode=" + std::to_wstring(sdsm) +
            L" host_exists=" + (hostOk ? L"1" : L"0") + L" path_entry_present=" + (inPath ? L"1" : L"0"));
    return 0;
}

// stageDll：把自编译 <DLL_PATH> 以 bFailIfExists=TRUE 复制到 <WRITABLE_DIR>\<MISSING_DLL>，返回目标全路径。
// 目标已存在或源文件缺失时拒绝复制；目录不存在时仅在非 Windows 临时路径创建该目录。
std::wstring stageDll(const Config& c) {
    if (!fileExistsW(c.dllPath))
        throw CardError(1, "E_ARG", "source <DLL_PATH> self-built DLL missing; run build step first");
    if (GetFileAttributesW(c.writableDir.c_str()) == INVALID_FILE_ATTRIBUTES) {
        if (!CreateDirectoryW(c.writableDir.c_str(), nullptr)) {
            DWORD e = GetLastError();
            if (e != ERROR_ALREADY_EXISTS)
                throw CardError(e == ERROR_ACCESS_DENIED ? 4 : 2,
                                e == ERROR_ACCESS_DENIED ? "E_PERM" : "E_INTERNAL", "cannot create writable_dir");
        }
    }
    std::wstring dst = c.writableDir + L"\\" + c.missingDll;
    if (!CopyFileW(c.dllPath.c_str(), dst.c_str(), TRUE)) {
        DWORD e = GetLastError();
        int code = (e == ERROR_ACCESS_DENIED) ? 4 : (e == ERROR_FILE_EXISTS || e == ERROR_ALREADY_EXISTS) ? 3 : 2;
        throw CardError(code, code == 4 ? "E_PERM" : code == 3 ? "E_VERIFY" : "E_INTERNAL",
                        "CopyFileW staging failed: " + std::to_string(e));
    }
    emitLog(1, "INFO", "dll.staged", 0, L"self-built DLL staged into writable_dir", "", 1);
    return dst;
}

// runApply：先备份再写入；任一步失败立即用备份回滚（回滚自身失败只记 ERROR，不掩盖原异常）。
int runApply(const Config& c) {
    if (isKnownDll(c.missingDll)) throw CardError(3, "E_VERIFY", "missing_dll is a KnownDLL");
    std::wstring sub = subKeyOf(c.apppathKey);
    if (keyExistsW(HKEY_CURRENT_USER, sub))
        throw CardError(3, "E_VERIFY", "target App Paths key already exists; refusing overwrite");
    if (fileExistsW(c.backupPath))
        throw CardError(1, "E_ARG", "backup file already exists; run --action cleanup first");

    BackupState b;  // 已确认目标 App Paths 键不存在，回滚时直接 RegDeleteTreeW
    RawRegValue env = readRegRaw(HKEY_CURRENT_USER, L"Environment", L"Path");
    b.envExisted = env.valueExists; b.envType = env.valueExists ? env.type : REG_EXPAND_SZ;
    b.envData = env.data;
    b.stagedDll = c.writableDir + L"\\" + c.missingDll;
    saveBackup(c.backupPath, b);  // 备份先行落盘，确保后续崩溃也有恢复依据

    try {
        stageDll(c);
        // 清单核心调用：RegSetKeyValueW(HKCU, "Software\\...\\App Paths\\<name>", "", <HOST_EXE 全路径>)
        writeRegStr(HKEY_CURRENT_USER, sub, L"", REG_SZ, c.hostExe);
        if (c.withApppathPath)
            writeRegStr(HKEY_CURRENT_USER, sub, L"Path", REG_SZ, c.writableDir);
        emitLog(1, "INFO", "reg.apppath_set", 0, L"App Paths default and optional Path value set",
                "", static_cast<long long>(c.hostExe.size()));
        appendUserPath(c.writableDir);
        broadcastEnvChange();
    } catch (...) {
        try { restoreFromBackup(c, true); }
        catch (...) { emitLog(3, "ERROR", "fatal", 3, L"apply rollback failed; use VM snapshot"); }
        throw;
    }
    std::printf("apply ok: App Paths and HKCU Environment Path updated (user scope only).\n");
    return 0;
}

// runCleanup：按备份恢复注册表并删除暂存 DLL（--keep-dll 时保留），复验 App Paths 子键已消失。
int runCleanup(const Config& c) {
    restoreFromBackup(c, !c.keepDll);
    if (!c.keepDll && fileExistsW(c.writableDir + L"\\" + c.missingDll))
        emitLog(2, "WARN", "cleanup.restored", 3, L"staged DLL file still present after DeleteFileW");
    if (keyExistsW(HKEY_CURRENT_USER, subKeyOf(c.apppathKey)))
        throw CardError(3, "E_VERIFY", "App Paths key still present after cleanup");
    std::printf("cleanup ok: backup restored and verified.\n");
    return 0;
}
```
条件：见卡头前提；`apply` 另需 `<HOST_EXE>` 已由 `LabHost.exe` 复制就位、`<DLL_PATH>` 已由 `cskf_missing_dll.cpp` 编译生成，且目标 `<APPPATH_KEY>` 与目标暂存 DLL 均尚不存在；`cleanup` 需备份文件仍在原路径。
检测/噪声：`selftest` 只读无 Sysmon 7/12/13；`stageDll` 写 `.dll` 文件产生 Sysmon 11（若启用文件创建监控）；`apply` 新建 App Paths 键与写默认值/`Path`/`HKCU\Environment\Path` 产生 Sysmon 12/13；`cleanup` 的恢复写值与 `RegDeleteTreeW` 同样产生 Sysmon 13/12。

### 10. 触发矩阵、相对 App Paths 负例与 wmain

本段实现 `negativeRelativeAppPath`（在本卡自建项上临时写不存在的相对默认值、立即恢复并核对裸名 `ShellExecuteExW` 未启动目标）与 `runTrigger`（覆盖 `ShellExecuteExW` 正例、`CreateProcessW` 裸名对照、App Paths 解析后全路径 `CreateProcessW` 及四种宿主策略对照）。`wmain` 默认分派到只读 `selftest` 并统一兜底异常到 D02 退出码。

```cpp
// app_paths_operator.cpp 第 10/10 段：触发矩阵、相对 App Paths 负例与 wmain
// negativeRelativeAppPath：仅在本卡写入的 App Paths 项（默认值仍等于本卡 hostExe）上测试相对默认值。
// 无论 ShellExecuteExW 结果如何都立即恢复原默认值；返回 true 表示预期未被解析启动。
bool negativeRelativeAppPath(const Config& c) {
    std::wstring sub = subKeyOf(c.apppathKey);
    RawRegValue orig = readRegRaw(HKEY_CURRENT_USER, sub, L"");
    if (!orig.valueExists || orig.data != c.hostExe) {
        emitLog(2, "WARN", "negative.apppath_skipped", 0, L"app paths default changed externally; skip negative write");
        return true;
    }
    // 使用必然不存在的相对目录段，避免相对解析万一命中其他位置文件时执行非预期程序
    std::wstring rel = L".\\cskf_nonexistent_rel\\" + baseNameOf(c.hostExe);
    writeRegStr(HKEY_CURRENT_USER, sub, L"", REG_SZ, rel);
    LaunchResult lr;
    try {
        lr = launchShellExecute(baseNameOf(c.hostExe), buildHostParams(c, L"standard"), c.childCwd);
    } catch (...) {
        writeRegStr(HKEY_CURRENT_USER, sub, L"", REG_SZ, orig.data);  // 异常时同样恢复原默认值
        throw;
    }
    writeRegStr(HKEY_CURRENT_USER, sub, L"", REG_SZ, orig.data);  // 立即恢复绝对全路径默认值
    bool ok = !lr.started;  // 预期相对默认值无法作为有效 EXE 全路径解析并启动子进程
    emitLog(ok ? 1 : 3, ok ? "INFO" : "ERROR", "negative.relative_apppath", ok ? 0 : 3,
            L"relative App Paths default value ignored/not resolved; restored ok=" +
            std::to_wstring(ok ? 1 : 0));
    return ok;
}

// recordCase：把单条触发用例判定写为 verify.case 日志并累加失败数；不因单用例失败提前中止后续遥测采集。
void recordCase(const std::wstring& name, bool pass, int& failures) {
    if (!pass) ++failures;
    emitLog(pass ? 1 : 3, pass ? "INFO" : "ERROR", "verify.case", pass ? 0 : 3,
            L"case=" + name + L" pass=" + (pass ? L"1" : L"0"));
}

// runTrigger：验证 apply 后状态，刷新本进程 PATH 并依次触发正例、CreateProcess 对照与宿主策略失败分支。
int runTrigger(const Config& c) {
    RawRegValue appDef = readRegRaw(HKEY_CURRENT_USER, subKeyOf(c.apppathKey), L"");
    RawRegValue env = readRegRaw(HKEY_CURRENT_USER, L"Environment", L"Path");
    if (!appDef.valueExists || appDef.data != c.hostExe ||
        !env.valueExists || !userPathContains(env.data, c.writableDir))
        throw CardError(3, "E_VERIFY", "lab state not applied; run --action apply first");
    if (!fileExistsW(c.hostExe))
        throw CardError(1, "E_NOT_FOUND", "host_exe file missing; copy built LabHost.exe to <HOST_EXE>");

    refreshOwnProcessPath();  // 已运行进程不会自动拿到新用户 PATH，先刷新本进程再测 CreateProcessW
    std::wstring bare = baseNameOf(c.hostExe);
    int failures = 0;

    if (c.launch == L"all" || c.launch == L"shell-execute") {
        LaunchResult r1 = launchShellExecute(bare, buildHostParams(c, L"standard"), c.childCwd);
        recordCase(L"shell_execute_apppaths_to_user_path", r1.started && r1.exited && r1.exitCode == 0, failures);
    }
    if (c.launch == L"all") {
        // 失败/对照策略：宿主内部核对「预期不加载」或「CWD 保留仍走 PATH」并以退出码 0/非 0 报告结果
        const wchar_t* policies[] = {L"system32-default", L"appdir-only", L"system32-ex", L"no-cwd"};
        for (const wchar_t* p : policies) {
            LaunchResult rp = launchShellExecute(bare, buildHostParams(c, p), c.childCwd);
            recordCase(std::wstring(L"host_policy_") + p, rp.started && rp.exited && rp.exitCode == 0, failures);
        }
        if (!negativeRelativeAppPath(c)) ++failures;
    }
    if (c.launch == L"all" || c.launch == L"createprocess") {
        // 裸名 CreateProcessW(L"<HOST_EXE>")：官方文档注明不查 App Paths，未命中报 ERROR_FILE_NOT_FOUND(2) 属预期对照
        std::wstring cmdBare = bare + L" " + buildHostParams(c, L"standard");
        LaunchResult cb = launchCreateProcess(bare, cmdBare, c.childCwd);
        bool bareOk = (!cb.started && cb.launchErr == ERROR_FILE_NOT_FOUND) ||
                      (cb.started && cb.exited && cb.exitCode == 0);
        recordCase(L"createprocess_bare_no_apppaths_lookup", bareOk, failures);
        // 经 App Paths 默认值解析为全路径后再调 CreateProcessW 的对照方式
        std::wstring cmdFull = L"\"" + c.hostExe + L"\" " + buildHostParams(c, L"standard");
        LaunchResult cf = launchCreateProcess(c.hostExe, cmdFull, c.childCwd);
        recordCase(L"createprocess_with_resolved_full_path", cf.started && cf.exited && cf.exitCode == 0, failures);
    }
    std::printf("trigger finished: failures=%d (registry left in applied state; run --action cleanup)\n", failures);
    if (failures > 0) throw CardError(3, "E_VERIFY", "some trigger cases differed from expectation");
    return 0;
}

// wmain：Unicode 入口；默认 action=selftest 只读。捕获 CardError 映射到 0–4 退出码，未预期异常兜底退出 2。
int wmain(int argc, wchar_t** argv) {
    try {
        Config cli = parseCli(argc, argv);
        Config cfg = loadConfig(std::move(cli));
        if (cfg.action == L"selftest") return runSelftest(cfg);
        if (cfg.action == L"apply") return runApply(cfg);
        if (cfg.action == L"trigger") return runTrigger(cfg);
        return runCleanup(cfg);
    } catch (const CardError& e) {
        emitLog(e.code >= 3 ? 3 : 2, e.code >= 3 ? "ERROR" : "WARN", "fatal", e.code,
                L"operator aborted with controlled error",
                std::string(e.shortCode) + ": " + e.detail.substr(0, 180));
        return e.code;
    } catch (const std::exception& e) {
        emitLog(3, "ERROR", "fatal", 2, L"operator unexpected std exception", std::string("E_INTERNAL: ") + e.what());
        return 2;
    } catch (...) {
        emitLog(3, "ERROR", "fatal", 2, L"operator unknown exception", "E_INTERNAL: unknown");
        return 2;
    }
}
```
条件：见卡头前提；`trigger` 必须在 `apply` 之后执行且 `<HOST_EXE>` 文件已就位；负例仅在 `<APPPATH_KEY>` 当前默认值仍等于本卡 `<HOST_EXE>` 时执行，写完相对路径后无论成败都立即恢复。
检测/噪声：`trigger` 是 Sysmon 1（进程父子链、相对 vs 全路径 `CommandLine`）、Sysmon 7（`<HOST_EXE>` 从 `<WRITABLE_DIR>` 加载 `<MISSING_DLL>`，受限策略下**无**对应 7 事件）的核心观测窗口；负例的临时写值与恢复各产生一次 Sysmon 13（`TargetObject` 为 App Paths 项默认值），EDR 可能因 App Paths 短时间改写产生行为告警。

### 11. 宿主文件头、日志辅助与参数解析

本段给出自备宿主 `app_paths_host.cpp` 的独立编译单元开头。宿主与操作器**不共享源码文件**，编译后把 `LabHost.exe` 复制为 `<HOST_EXE>`；它只接收 `--dll`、`--expect-dir`、`--policy` 三个参数，日志同样输出 `component=apppathlab` 的 D02 JSON Lines 到 `stderr`，不写任何注册表或磁盘文件。

```cpp
// app_paths_host.cpp 第 1/2 段：文件头、日志辅助与宿主参数解析
// App Paths / PATH 侧加载自备宿主（R-C2X-228）：编译为 LabHost.exe 后复制为 <HOST_EXE>。
// 边界：仅加载命令行指定的裸 DLL 模块名（由操作器传入 <MISSING_DLL>），核对路径与导出标记；
//       不联网、不写文件或注册表；SetDefaultDllDirectories 只影响本进程，退出即释放。
#define UNICODE
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0A00
#endif
#include <windows.h>
#include <cstdio>
#include <ctime>
#include <cwctype>
#include <string>

// toUtf8H：宿主内宽字符串转 UTF-8；空输入或失败返回空串，供日志组装使用。
std::string toUtf8H(const std::wstring& w) {
    if (w.empty()) return {};
    int n = WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                                nullptr, 0, nullptr, nullptr);
    if (n <= 0) return {};
    std::string out(static_cast<size_t>(n), '\0');
    WideCharToMultiByte(CP_UTF8, 0, w.data(), static_cast<int>(w.size()),
                        &out[0], n, nullptr, nullptr);
    return out;
}

// escH：对 UTF-8 字符串做最小 JSON 转义（引号、反斜杠与控制字符），返回不含引号的文本。
std::string escH(const std::string& s) {
    std::string out;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') { out += '\\'; out += static_cast<char>(c); }
        else if (c >= 0x20) out += static_cast<char>(c);
        else { char b[8]; std::snprintf(b, sizeof(b), "\\u%04x", c); out += b; }
    }
    return out;
}

// nowH：生成 RFC 3339 UTC 毫秒时间戳，供宿主日志 ts 字段使用。
std::string nowH() {
    std::time_t sec = std::time(nullptr);
    std::tm t{};
    gmtime_s(&t, &sec);
    char b[40];
    std::snprintf(b, sizeof(b), "%04d-%02d-%02dT%02d:%02d:%02d.000Z",
                  t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec);
    return b;
}

// emitH：写一行 D02 JSON Lines 到 stderr；固定 component=apppathlab、session/task 为空串、rc 为 0–4。
void emitH(const char* level, const char* event, int rc, const std::wstring& msg,
           const std::string& err = "", long long bytes = -1) {
    std::wstring m = msg.size() > 200 ? msg.substr(0, 200) : msg;
    std::string line = "{\"ts\":\"" + nowH() + "\",\"level\":\"" + level +
        "\",\"component\":\"apppathlab\",\"event\":\"" + event +
        "\",\"session_id\":\"\",\"task_id\":\"\",\"rc\":" + std::to_string(rc) +
        ",\"msg\":\"" + escH(toUtf8H(m)) + "\"";
    if (!err.empty()) line += ",\"err\":\"" + escH(err.substr(0, 200)) + "\"";
    if (bytes >= 0) line += ",\"bytes\":" + std::to_string(bytes);
    std::fprintf(stderr, "%s\n", (line + "}").c_str());
    std::fflush(stderr);
}

// HostArgs：宿主解析后的参数；dll 为裸模块名，expectDir 为期望命中目录，policy 决定加载 API/标志。
struct HostArgs { std::wstring dll, expectDir, policy = L"standard"; };

// parseHostArgs：从 wmain argv 解析参数；缺少 --dll 或 --expect-dir 或策略非法返回 false，由 wmain 归 E_ARG(1)。
bool parseHostArgs(int argc, wchar_t** argv, HostArgs& a) {
    for (int i = 1; i < argc; ++i) {
        std::wstring k = argv[i];
        if (i + 1 >= argc || argv[i + 1][0] == L'\0') return false;
        if (k == L"--dll") a.dll = argv[++i];
        else if (k == L"--expect-dir") a.expectDir = argv[++i];
        else if (k == L"--policy") a.policy = argv[++i];
        else return false;
    }
    const bool policyOk = a.policy == L"standard" || a.policy == L"no-cwd" ||
        a.policy == L"system32-default" || a.policy == L"appdir-only" || a.policy == L"system32-ex";
    return !a.dll.empty() && !a.expectDir.empty() && policyOk;
}
```
条件：见卡头前提；需链接 `kernel32.lib`（若调用 `RegGetValueW` 另需 `advapi32.lib`，本卡宿主读 `SafeDllSearchMode` 在段 12 使用，故构建行已链 `advapi32.lib`）。
检测/噪声：参数解析与日志写出无独立系统改动；宿主进程被创建时由父进程触发 Sysmon 1（`ParentImage` 为 `ShellExecuteEx` 场景下的宿主父进程或 `CreateProcessW` 场景下的 `AppPathsOperator.exe`）。

### 12. 宿主 LoadLibrary 策略执行、路径核对与 wmain

本段实现宿主加载主流程：先用 `GetModuleHandleW` 排除已加载模块复用，再按 5 种 `--policy` 分别调用 `LoadLibraryW` / `SetDefaultDllDirectories` / `LoadLibraryExW` / `SetDllDirectoryW`，立即捕获 `GetLastError()`，最后用 `GetModuleFileNameW` 与 `CskfLabPing` 导出返回值核对真实命中。退出码保持 0/1/3/4 四档。

```cpp
// app_paths_host.cpp 第 2/2 段：LoadLibrary 策略执行、路径核对与 wmain
// normDirH：提取路径目录并归一化为小写、去尾部反斜杠形式，供与 expectDir 做精确比较。
std::wstring normDirH(std::wstring p) {
    for (auto& ch : p) ch = static_cast<wchar_t>(std::towlower(ch));
    while (!p.empty() && p.back() == L'\\') p.pop_back();
    return p;
}
std::wstring dirOnlyH(const std::wstring& p) {
    size_t pos = p.find_last_of(L'\\');
    return pos == std::wstring::npos ? L"" : p.substr(0, pos);
}

// isNegativePolicy：判断策略是否预期「搜索受限而不加载 PATH 中的同名 DLL」。
bool isNegativePolicy(const std::wstring& p) {
    return p == L"system32-default" || p == L"appdir-only" || p == L"system32-ex";
}

// readSdsmH：只读查询 HKLM SafeDllSearchMode（1 默认启用，0 关闭，-1 读取失败）；不写 HKLM。
int readSdsmH() {
    DWORD v = 1, n = sizeof(v);
    LONG rc = RegGetValueW(HKEY_LOCAL_MACHINE,
        L"SYSTEM\\CurrentControlSet\\Control\\Session Manager",
        L"SafeDllSearchMode", RRF_RT_REG_DWORD, nullptr, &v, &n);
    return (rc == ERROR_SUCCESS && v <= 1) ? static_cast<int>(v) : (rc == ERROR_FILE_NOT_FOUND ? 1 : -1);
}

// wmain：宿主入口。退出码约定：0=结果符合策略预期；1=E_NOT_FOUND 正向策略未找到模块；3=E_VERIFY 路径/标记不符或预期未拦截；4=E_PERM。
int wmain(int argc, wchar_t** argv) {
    HostArgs a;
    if (!parseHostArgs(argc, argv, a)) {
        emitH("ERROR", "host.miss", 1, L"invalid host arguments", "E_ARG: bad host args");
        return 1;
    }
    emitH("INFO", "host.begin", 0, L"host begin policy=" + a.policy +
          L" safe_dll_search_mode=" + std::to_wstring(readSdsmH()));

    // 第 4 步「已加载模块」会短路一切磁盘搜索；若模块已驻留则本次不会产生新的 Sysmon 7，直接判异常
    if (GetModuleHandleW(a.dll.c_str()) != nullptr) {
        emitH("ERROR", "host.already_loaded", 3, L"module already loaded in process; search skipped",
              "E_VERIFY: module preloaded");
        return 3;
    }

    HMODULE h = nullptr;
    if (a.policy == L"standard") {
        // 标准搜索顺序：应用目录 → System32 → System → Windows → CWD（安全模式）→ PATH
        h = LoadLibraryW(a.dll.c_str());
    } else if (a.policy == L"no-cwd") {
        // SetDllDirectoryW(L"") 仅移除 CWD 而保留 PATH；加载后传 nullptr 恢复本进程默认搜索路径
        SetDllDirectoryW(L"");
        h = LoadLibraryW(a.dll.c_str());
        SetDllDirectoryW(nullptr);
    } else if (a.policy == L"system32-default") {
        // 进程级不可逆收窄为仅 System32：不查应用目录、CWD 与 PATH；进程退出即自然失效
        if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)) {
            DWORD se = GetLastError();
            emitH("ERROR", "host.miss", 2, L"SetDefaultDllDirectories failed",
                  "E_INTERNAL: SetDefaultDllDirectories");
            return 2;
        }
        h = LoadLibraryW(a.dll.c_str());
    } else if (a.policy == L"appdir-only") {
        // LOAD_LIBRARY_SEARCH_APPLICATION_DIR 只查宿主 EXE 所在目录，不查 System32/CWD/PATH
        h = LoadLibraryExW(a.dll.c_str(), nullptr, LOAD_LIBRARY_SEARCH_APPLICATION_DIR);
    } else {  // system32-ex：单次 LoadLibraryExW 只查 System32，不改进程默认集合
        h = LoadLibraryExW(a.dll.c_str(), nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
    }
    DWORD gle = h ? 0 : GetLastError();  // 必须在任何其他 Win32 调用前保存加载结果与错误码
    emitH("DEBUG", "host.policy_applied", 0,
          L"policy=" + a.policy + L" module_handle_nonnull=" + (h ? L"1" : L"0") +
          L" last_error=" + std::to_wstring(gle));

    // 负向策略分支：预期因搜索范围不含 PATH/应用目录而失败；若仍加载成功说明前提或放置位置不符
    if (isNegativePolicy(a.policy)) {
        if (!h) {
            emitH("INFO", "host.expected_miss", 0,
                  L"restricted search did not find module (PATH/application dir not searched), err=" +
                  std::to_wstring(gle), "", static_cast<long long>(gle));
            return 0;  // E_OK：预期未命中
        }
        wchar_t pbuf[MAX_PATH] = {};
        GetModuleFileNameW(h, pbuf, MAX_PATH);
        FreeLibrary(h);
        emitH("ERROR", "host.mismatch", 3, L"restricted policy unexpectedly loaded: " + std::wstring(pbuf),
              "E_VERIFY: unexpected load");
        return 3;
    }

    // 正向策略分支：必须成功加载，且磁盘路径精确落在 <WRITABLE_DIR> 内
    if (!h) {
        bool denied = (gle == ERROR_ACCESS_DENIED);
        emitH(denied ? "ERROR" : "WARN", "host.miss", denied ? 4 : 1,
              L"LoadLibrary failed under positive policy, err=" + std::to_wstring(gle),
              denied ? "E_PERM: access denied" : "E_NOT_FOUND: module not found along search order",
              static_cast<long long>(gle));
        return denied ? 4 : 1;
    }

    wchar_t loaded[MAX_PATH] = {};
    DWORD len = GetModuleFileNameW(h, loaded, MAX_PATH);
    using PFN_PING = DWORD (WINAPI*)();
    PFN_PING ping = reinterpret_cast<PFN_PING>(GetProcAddress(h, "CskfLabPing"));
    DWORD marker = (len > 0 && len < MAX_PATH && ping) ? ping() : 0;
    bool dirMatch = (len > 0 && len < MAX_PATH) &&
                    normDirH(dirOnlyH(loaded)) == normDirH(a.expectDir);
    bool markerOk = (marker == 0x43534B46UL);  // 0x43534B46 = 'CSKF'，仅用于确认加载的是本卡自建测试 DLL
    FreeLibrary(h);  // 递减模块引用计数，卸载自备测试 DLL，不在进程内残留测试模块

    if (dirMatch && markerOk) {
        emitH("INFO", "host.loaded", 0, L"loaded from expected writable PATH dir: " + std::wstring(loaded));
        return 0;
    }
    emitH("ERROR", "host.mismatch", 3,
          L"module loaded from other dir or wrong export marker (app dir/CWD beat PATH?): " + std::wstring(loaded),
          "E_VERIFY: loaded path mismatch");
    return 3;
}
```
条件：见卡头前提；需 `AppPathsHost.cpp` 与 DLL 同为 x64 编译；`SetDefaultDllDirectories` 最低 Windows 8（本卡 Windows 10/11 原生支持）；若 CWD 中也放了 `<MISSING_DLL>`，`standard` 命中 CWD 会被判 `dirMatch=false` 返回 3（这正用于证明 CWD 先于 PATH），所以默认不要把 DLL 放进 CWD。
检测/噪声：`standard`/`no-cwd` 命中时产生 Sysmon 7（`Image`=`demo-host.exe` 全路径，`ImageLoaded`=`<WRITABLE_DIR>\cskf-missing.dll`）；`system32-default`/`appdir-only`/`system32-ex` 失败分支**不产生** `<MISSING_DLL>` 的 Sysmon 7，但宿主进程创建本身仍产生 Sysmon 1；`FreeLibrary` 不产生额外加载事件。

### 13. cskf_missing_dll.cpp：最小自备测试 DLL

本段给出唯一同名测试 DLL 的完整源码（独立编译为 `<MISSING_DLL>`，复制进 `<WRITABLE_DIR>`）。它只导出一个返回固定标记 `0x43534B46` 的函数，供宿主确认「确实执行了本卡编译的代码而不是同名系统/第三方文件」。`DllMain` 内不读写文件、注册表或网络，避免在加载器锁（loader lock）内引入死锁或额外噪音。

```cpp
// cskf_missing_dll.cpp 第 1/1 段：最小自备测试 DLL 导出与 DllMain
// cskf_missing_dll.cpp —— R-C2X-228 最小自备同名测试 DLL（无载荷、无持久化、无网络）
// 用途：在隔离靶场演示 LoadLibraryW 搜索顺序与用户 PATH 命中；导出的 CskfLabPing
//       仅返回常量 0x43534B46，宿主凭此核对命中的确为自编译 DLL。
// 编译：cl /nologo /LD /std:c++17 /utf-8 /W3 cskf_missing_dll.cpp /link /out:cskf-missing.dll
// 边界：DllMain 处于加载器锁内，禁止在其中调用 LoadLibrary、创建线程或做复杂同步 IO。
#include <windows.h>

// kLabMarker：ASCII 'C'(0x43) 'S'(0x53) 'K'(0x4B) 'F'(0x46) 组成的 32 位演示标记，不是密钥或哈希。
static const DWORD kLabMarker = 0x43534B46UL;

// CskfLabPing：导出函数，供宿主 GetProcAddress 后调用；输入无，返回值固定为 kLabMarker，无失败分支。
// extern "C" 关闭 C++ 名字修饰，保证宿主可用纯字符串 "CskfLabPing" 找到导出地址；
// __declspec(dllexport) 直接写入 PE 导出表，无需额外 .def 文件；WINAPI(__stdcall) 与宿主函数指针类型一致。
extern "C" __declspec(dllexport) DWORD WINAPI CskfLabPing(void) {
    // 仅返回编译期常量，不触碰全局缓冲区、不读环境变量、不访问磁盘与网络
    return kLabMarker;
}

// DllMain：Windows 加载器入口；hInstDll 为本模块句柄，reason 为附加/分离原因，lpReserved 由系统保留。
// 输入与返回值：只处理 DLL_PROCESS_ATTACH 与默认分支，恒返回 TRUE 表示初始化成功。
BOOL APIENTRY DllMain(HMODULE hInstDll, DWORD reason, LPVOID lpReserved) {
    // lpReserved 参数保留未用，显式转型消除 /W3 警告（不影响参数值）
    (void)lpReserved;
    if (reason == DLL_PROCESS_ATTACH) {
        // 禁止线程附加/分离回调，减少加载器回调次数与无关噪音
        DisableThreadLibraryCalls(hInstDll);
        // OutputDebugStringW 仅输出一条调试字符串（可用 DebugView 观察，不产生 Sysmon 事件或文件写入），
        // 不在加载器锁内打开日志文件，避免多个进程同时加载时争用文件锁。
        OutputDebugStringW(L"cskf lab plugin DLL_PROCESS_ATTACH: self-built marker only\r\n");
    } else if (reason == DLL_PROCESS_DETACH) {
        // FreeLibrary 归零引用时进入；这里只留注释说明卸载边界，不做任何资源释放（本 DLL 无堆分配）
        OutputDebugStringW(L"cskf lab plugin DLL_PROCESS_DETACH: test module unloading\r\n");
    }
    // DLL_THREAD_ATTACH / DLL_THREAD_DETACH 已被 DisableThreadLibraryCalls 屏蔽；统一返回 TRUE
    return TRUE;
}
```
条件：见卡头前提；用 `/LD` 编译为 x64 DLL，文件名改为 `<MISSING_DLL>`（如 `cskf-missing.dll`）后放入 `<WRITABLE_DIR>`（由操作器 `apply` 自动复制），不要放进 System32、KnownDLLs 对应名称或宿主应用目录，除非专门做应用目录优先级对照。
检测/噪声：DLL 落盘产生 Sysmon 11（若启用）；被 `LoadLibraryW` 映射时产生 Sysmon 7（`ImageLoaded`、文件 `Hashes`、`Signed=0` 或自签状态字段、`SignatureStatus`）；`OutputDebugStringW` 只走调试子系统输出，不产生 Sysmon 或 Security 日志事件。

## 预期行为与失败分支

本卡未在编写环境编译或运行，以下为按源码与 Microsoft Learn 机制静态推导的预期行为（不含实测 PID、耗时或主机名）。

正常链路顺序：
1. **准备与自检**：在 x64 本机工具提示符按 `构建：` 编译三个源文件，把 `LabHost.exe` 复制为 `<HOST_EXE>`（示例 `C:\CSKF\lab\host\demo-host.exe`），自建 `cskf-missing.dll` 保持在 `<DLL_PATH>`（由 `apply` 复制到 `<WRITABLE_DIR>`）。运行 `--action selftest`（默认动作）确认 `SafeDllSearchMode`、App Paths 目标键尚未被占用、用户 PATH 尚未含 `<WRITABLE_DIR>`、文件与目录格式校验通过，退出码 0。
2. **配置落地（`apply`）**：程序先把原用户 `Path`（存在性、`REG_SZ`/`REG_EXPAND_SZ` 类型、原始未展开串）与新暂存 DLL 目标路径写入 `./apppaths_backup.dat`，然后调用 `RegSetKeyValueW(HKEY_CURRENT_USER, "Software\\Microsoft\\Windows\\CurrentVersion\\App Paths\\demo-host.exe", L"", REG_SZ, L"<HOST_EXE 全路径>")` 写 App Paths 默认值；若加 `--with-apppath-path` 再写同名 `Path` 值（值为 `<WRITABLE_DIR>`）。随后把 `<WRITABLE_DIR>` 幂等追加到 `HKCU\Environment\Path`（保留原类型，重复追加不生效），并广播 `WM_SETTINGCHANGE("Environment")`。预期产生 Sysmon 12（App Paths 子键创建）、Sysmon 13（默认值与 `Path` 值、`HKU\<SID>\Environment\Path` 值设置）。
3. **触发与 DLL 加载（`trigger`）**：
   - `ShellExecuteExW` 裸名正例：传 `lpFile = L"demo-host.exe"`（无路径、无参数混入文件名），Shell 查到本卡 HKCU App Paths 默认值，解析出 `<HOST_EXE>` 全路径并创建进程。宿主进程 `PATH` 环境块来自父进程环境继承，若父进程是**未刷新环境块的旧 shell**，它拿到的 PATH 里还没有 `<WRITABLE_DIR>`！本卡操作器在 `trigger` 里已先执行 `refreshOwnProcessPath()` 刷新**自己的**进程 PATH，操作器派生的子进程因而继承到含 `<WRITABLE_DIR>` 的新 PATH。宿主 `LoadLibraryW(L"cskf-missing.dll")` 在应用目录（`C:\CSKF\lab\host`）、System32、System、Windows 与 CWD 都找不到该模块后，在最后的 PATH 段按顺序命中 `<WRITABLE_DIR>\cskf-missing.dll`，`GetModuleFileNameW` 核对与 `CskfLabPing()` 返回值均通过，宿主退出 0。
   - 若加 `--with-apppath-path`：Shell 还会把 App Paths 的 `Path` 值前置到子进程 PATH 开头，因此即使父进程旧 PATH 未刷新，该目录也能被子进程搜到——可借此对比「App Paths `Path` 值按进程生效」与「`HKCU\Environment\Path` 需环境刷新/新登录才继承」的区别。
   - `CreateProcessW` 对照：裸名 `CreateProcessW(L"demo-host.exe", ...)` 在 `C:\CSKF\lab\host` 不在进程 PATH 时返回 `ERROR_FILE_NOT_FOUND`（2），程序记录为符合预期的「CreateProcessW 不查 App Paths」对照；随后用 App Paths 解析出的全路径调用 `CreateProcessW` 正常启动宿主并命中 PATH 目录 DLL。
4. **清理（`cleanup`）**：按 `./apppaths_backup.dat` 删除本卡新建的 App Paths 子键（`RegDeleteTreeW`）、恢复或删除 `HKCU\Environment\Path` 原值、删除暂存到 `<WRITABLE_DIR>` 的 DLL 副本、删除备份文件并再次广播 `WM_SETTINGCHANGE`。复验 `<APPPATH_KEY>` 不存在即通过。

| 失败分支 / 对照场景 | 预期行为与结果 | 原因与依据 |
| --- | --- | --- |
| `<APPPATH_KEY>` 已被真实软件占用或残留上次未清理 | `apply` 在备份前退出 3（`E_VERIFY`），不改该键 | 防止覆盖第三方 App Paths 项；先核对键归属，残留本卡项先 `cleanup` |
| `--with-apppath-path` 下 App Paths `Path` 值 | 子进程 PATH **前端**多出 `<WRITABLE_DIR>`，而注册表 `HKCU\Environment\Path` 本身不因该 `Path` 值被追加（用户 PATH 的追加来自另一路 `appendUserPath`） | Shell 将 App Paths `Path` 值前置进本次启动环境块；与 `HKCU\Environment\Path` 追加叠加时子进程 PATH 可能出现同一目录两次，加载器按序先命中前一份，结果路径相同 |
| 负例：App Paths 默认值改为 `.\cskf_nonexistent_rel\demo-host.exe` | `ShellExecuteExW` 传裸 `demo-host.exe` 时返回失败（未启动进程，`started=false`），随后程序立即恢复原全路径默认值；用例判通过 | App Paths 默认值要求可解析的全路径，相对路径段没有锚定目录基准，不作为有效宿主全路径使用 |
| 负例：宿主 `--policy system32-default`（`SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)`） | `LoadLibraryW` 返回 NULL，常见 `GetLastError()=126`（`ERROR_MOD_NOT_FOUND`）；宿主记 `host.expected_miss` 并退出 0（符合预期） | 进程默认目录集合被限定为仅 System32，不查应用目录、CWD 或 PATH；设置不可在进程内回退，宿主退出即销毁状态 |
| 负例：宿主 `--policy appdir-only`（`LoadLibraryExW(..., LOAD_LIBRARY_SEARCH_APPLICATION_DIR)`） | `LoadLibraryExW` 返回 NULL（常见 126/2），宿主记 `host.expected_miss` 退出 0；即使把同名 DLL 放进 System32 也不会命中（仅应用目录被搜索） | 单次调用标志限定搜索目录集合，排除 PATH 与 CWD；该标志同样作用于依赖 DLL 解析，依赖非 KnownDLL 系统组件时需叠加 `LOAD_LIBRARY_SEARCH_SYSTEM32` 或改用 `LOAD_LIBRARY_SEARCH_DEFAULT_DIRS` |
| 对照：宿主 `--policy system32-ex` | 单次 `LoadLibraryExW` 带 `LOAD_LIBRARY_SEARCH_SYSTEM32` 未命中，退出 0 | 不修改进程默认目录集合，仅本次调用受限 |
| 对照：宿主 `--policy no-cwd`（`SetDllDirectoryW(L"")`） | 移除 CWD 搜索项但保留 PATH，仍从 `<WRITABLE_DIR>` 加载成功，退出 0；若 CWD 原先放有同名 DLL，反而说明 CWD 干扰已排除 | `SetDllDirectoryW(L"")` 移除当前目录而不移除 PATH |
| 宿主进程启动时 CWD 或应用目录恰好有同名 DLL | `standard` 下先命中应用目录或 CWD（安全模式开启时 CWD 在 System32/Windows 之后但在 PATH 前），`GetModuleFileNameW` 不等于 `<WRITABLE_DIR>`，宿主记 `host.mismatch` 退出 3 | 应用目录与 CWD 在默认搜索顺序中均早于 PATH；不是 `LoadLibraryW` 失败，而是命中位置不同 |
| `<MISSING_DLL>` 选为 `kernel32.dll` 等 KnownDLL | `selftest`/`apply` 拒绝并退出 3（`E_VERIFY`） | Known DLLs 优先于磁盘目录查找，即使放进 PATH 也永远用系统副本 |
| `<MISSING_DLL>` 是宿主导入表已隐式带入或先前已加载的 DLL | 宿主 `GetModuleHandleW` 非空，记 `host.already_loaded` 退出 3（`E_VERIFY`）；实机上表现为无新模块映射 | 已加载模块列表优先于目录搜索，重复 `LoadLibraryW` 只加引用计数，无新 Sysmon 7 |
| `SafeDllSearchMode=0`（手工在隔离机改 HKLM 并重启后对照） | CWD 移到应用目录之后、System32 之前；若 CWD 可写且放了同名 DLL，CWD 会先于 System32 命中；PATH 仍在 CWD 之后 | 本卡只读该值并在日志输出 `0`；关闭安全搜索模式放大当前目录劫持面，测试后须恢复 1 |
| 在旧 cmd/PowerShell 窗口直接手工运行宿主（不经本操作器 `trigger`） | 若未广播/未重开 shell 也未重登录，宿主继承旧 `PATH`，可能找不到 `<WRITABLE_DIR>` 而返回退出码 1（错误 126） | 用户级环境变量写入注册表不自动改写已运行进程的内存环境块；重开终端、Explorer 重启或注销重登后继承新 PATH |
| 误把 `<MISSING_DLL>` 或 `<HOST_EXE>` 指到 `C:\Windows\...` | 配置校验阶段退出 1（`E_ARG`） | 代码显式拒绝 Windows 目录前缀，避免向系统目录写入测试文件或覆盖系统配置 |
| 安全软件/WDAC/AppLocker 拦截同名 DLL 加载 | `LoadLibraryW` 失败，`gle` 可能为 5（`E_PERM` 退出 4）或 126/577 等（宿主退出 1 或路径核对失败）；操作器判该用例未通过退出 3 | 安全策略拦截属于环境事实，不以关闭防护软件作为完成标准；查安全中心/EDR 拦截记录判读 |

## 对应检测观测

以下观测点按 Microsoft Learn、Sysmon 文档与库内已有资料整理；本卡证据状态为 `文档核对`，**未在真实 Sysmon/EDR 上采集事件**。字段名与是否出现以目标机 `sysmon64 -s` 及实际配置为准。库内衔接材料：[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Windows 审计与 Sysmon：检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[PE 格式与加载器：检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[行为规避与环境指纹：检测映射](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/检测映射.md)、[D07 宿主清单与触发点](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md)。

- **Sysmon 13（RegistryEvent / Value Set）与 12（Object Create/Delete）——清单第一观测面**：
  - 触发位置：`HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\<HOST_EXE 文件名>` 的默认值与可选 `Path` 值写入，以及 `HKCU\Environment` 的 `Path` 值修改。程序负例演示还会出现一次短暂改写默认值后立即恢复的**连续两条 SetValue**。
  - 关键字段：`EventType`（`SetValue`；新建子键在 Sysmon 12 中为 `CreateKey`，清理删键为 `DeleteKey`）、`TargetObject`、`Details`（新值内容或类型提示，长字符串可能被截断展示）、`Image`（写入进程，如 `AppPathsOperator.exe` 或 `reg.exe`/`powershell.exe`）、`ProcessId`/`ProcessGuid`、`User`、`UtcTime`。
  - **路径写法陷阱**：Sysmon 的 `TargetObject` 对当前用户 hive 常规范化为 `HKU\<SID>\Software\Microsoft\Windows\CurrentVersion\App Paths\...` 与 `HKU\<SID>\Environment\Path`（而不是字面 `HKCU\...`）。只写 `HKCU\...` 前缀的过滤规则会漏报；规则条件应分两类写：用户 PATH 用 `TargetObject` `end with \Environment\Path`（覆盖 `HKU\<SID>\Environment\Path` 与 `HKCU\Environment\Path`）；App Paths 用 `TargetObject` `contains \CurrentVersion\App Paths\`（覆盖 HKLM/HKU，需配合自建宿主文件名或排除已知安装程序降噪），或同时兼容 `HKU\`/`HKCU\` 前缀。
  - 与库内规则的关系：库内 [Sysmon App Paths 规则（olafhartong）](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_app_path_hijack.xml) 只包含 `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\Control.exe` 这一条 HKLM 特定项，**不会命中本卡的 HKCU 自建键或用户 Path**；`exclude_windows_misc.xml` 等排除项亦需核对避免误排。若启用 Windows Security 审计（事件 **4657** Registry value modified 及 **4656** 句柄请求，需 SACL 与「Audit Registry」策略），可补充 `Object Value Name`、`New Value` 与进程名；4657 未配置 SACL 时不会产生。
- **Sysmon 7（ImageLoad）——DLL 从 PATH 目录命中的直接证据**：
  - 事件 7 **默认禁用**，必须在 Sysmon 配置中显式包含 `<ImageLoad>` 规则，否则正例和负例都不会有 7 事件。
  - 正例特征：`Image` = `<HOST_EXE>` 解析后的全路径（如 `...\host\demo-host.exe`），`ImageLoaded` = `<WRITABLE_DIR>\<MISSING_DLL>`（非 System32、非宿主应用目录），关键字段 `ProcessGuid`/`ProcessId`、`ImageLoaded`、`Hashes`（SHA256 等）、`Signed`（未签为 `false`）、`Signature`、`SignatureStatus`、`OriginalFileName`（本卡自建 DLL 未填版本资源时为空或与文件名不一致）、`User`。
  - 判读关联：把 `ImageLoaded` 所在目录与用户 PATH 列表做交集（该目录在 PATH 中，且不在该进程应用目录/System32/CWD 中），即为「通过 PATH 找到非系统 DLL」的强信号；对照负例（`SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32)`、`LOAD_LIBRARY_SEARCH_APPLICATION_DIR`）在 `<MISSING_DLL>` 不出现在允许目录时**没有**对应的 7 事件——所以「缺失 7」要结合同期 Sysmon 1 中宿主启动参数 `--policy` 一起解释，不能单独反推。
  - 库内规则映射：[include_suspicious_location.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml) 对 `ImageLoaded` 包含 `\appdata\`、`\temp\`、`ProgramData`、`Downloads`、`Public` 等位置标注 `technique_id=T1574.001`；若 `<WRITABLE_DIR>` 选在 `%LOCALAPPDATA%\...` 下会命中该规则，若选在自建独立目录（如 `C:\CSKF\lab\path-bin`）则不天然命中，需按目录 ACL/可写性基线补充规则。签名字段在 Sysmon 7 中可能异步补全，单条事件 `Signature` 为空需结合后续或哈希判读。
- **Sysmon 1（ProcessCreate）与 Security 4688——父子链与相对/裸名命令行**：
  - 关键字段：Sysmon 1 的 `Image`（实际解析后的子进程全路径 `...\demo-host.exe`）、`CommandLine`（命令行原始文本）、`ParentImage`、`ParentCommandLine`、`ParentProcessGuid`、`ProcessGuid`、`Hashes`、`User`；Security 4688 对应 `New Process Name`、`Creator Process Name`、`Process Command Line`（**命令行字段默认空**，需开启「Include command line in process creation events」组策略）。
  - 观测要点：经 `ShellExecuteExW` 非全路径启动时，子进程 `Image` 是 App Paths 解析后的真实全路径，但 `ParentImage` 仍是发起 `ShellExecuteExW` 的操作器/脚本宿主（Explorer 未介入中转时父进程不变），`CommandLine` 中参数段带 `--dll cskf-missing.dll --expect-dir ...`；经裸名 `CreateProcessW` 调用时，`CommandLine` 以裸文件名（如 `demo-host.exe ...`）开头而 `Image` 是全路径——「命令行首 token 为裸名而 Image 在非常规 PATH/宿主目录」是重定向解析的直接旁证。若通过已有 Explorer（如手工 `Win+R` 输入裸名）触发，则 `ParentImage` 变为 `explorer.exe` 且其父进程环境继承自 Explorer 最新广播状态，这是另一种常见父子链形态。
- **辅助文件与配置事件**：Sysmon 11（FileCreate）记录同名 DLL 复制到 `<WRITABLE_DIR>`（`TargetFilename`、`Image`、`Hashes`）；若改用 `reg.exe add` 或 PowerShell `Set-ItemProperty`/`New-ItemProperty` 手工执行，Sysmon 1/4688 会留下相应命令行（对应 ATT&CK `T1112` Modify Registry 的工具形态；库内 [Atomic T1112](../../../../检测响应/EDR对抗与终端监控/AtomicRedTeam/atomics/T1112/T1112.md) 收录了写 `App Paths` 键的测试，但其示例为 HKLM 需管理员，与本卡 HKCU 普通用户权限不同）。
- **ATT&CK 回填与库内检测映射链接**：
  - **`T1574.007`（Hijack Execution Flow: Path Interception by PATH Environment Variable，<https://attack.mitre.org/techniques/T1574/007/>）**：对应向 `HKCU\Environment\Path` 追加 `<WRITABLE_DIR>` 与 App Paths `Path` 值改变进程 PATH 目录集合的机制（可执行文件/命令解析沿被污染的 PATH 查找）。库内目前没有专门标注 `T1574.007` 的 Sigma/Sysmon 映射条目（在 `Sigma规则` 与 Sysmon 配置目录检索无现成规则），**写卡时回填为库内缺口**，建议在 [Sigma 规则目录](../../../../检测响应/Sigma规则/README.md) 对应规则框架下补充 `TargetObject` 结尾为 `\Environment\Path` 的 SetValue 规则并在隔离靶场验证。
  - **`T1574.001`（Hijack Execution Flow: DLL Search Order Hijacking，<https://attack.mitre.org/techniques/T1574/001/>）**：对应宿主 `LoadLibraryW(L"<MISSING_DLL>")` 不带路径、加载器沿搜索顺序在 PATH 尾部的 `<WRITABLE_DIR>` 命中同名 DLL 的机制。库内已有明确标 `T1574.001` 的 [Sysmon 7 规则片段](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml) 及字段说明映射 [PE 格式与加载器：检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[Windows 审计与 Sysmon：检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)，本卡直接链接复用。
  - 相关区分：App Paths 默认值改写用于重定向 EXE 启动属于可执行文件查找重定向（与 PATH 劫持同属 Hijack Execution Flow 家族语境，其附加副作用是 App Paths 的 `Path` 值进入子进程 PATH）；若以「自备宿主直接加载同目录/指定目录 DLL」为主而不走 PATH 搜索，则另对应 `T1574.002`（DLL Side-Loading，见 [DLL侧加载最小演示](../../../../Windows/Windows端点攻防/代码卡/白加黑/DLL侧加载最小演示.md) 与 [搜索顺序劫持](../../../../Windows/Windows端点攻防/代码卡/白加黑/搜索顺序劫持.md)）。写注册表动作本身在库内 [T1112 材料](../../../../检测响应/EDR对抗与终端监控/AtomicRedTeam/atomics/T1112/T1112.md) 有交叉参考。
- **误报与降噪边界**：正常安装程序会合法写 App Paths 及其 `Path` 值，企业开发工具/脚本也会修改 `HKCU\Environment\Path`（如开发环境 PATH 管理器），大量插件软件会从 AppData 等非系统目录加载 DLL。降噪建议：把「App Paths 新键/默认值写入 + 短时窗口内同用户 `HKCU\Environment\Path` 追加同一非标准目录 + 非安装程序父进程（或 `reg.exe`/脚本宿主/自编译 EXE）+ 随后数秒内该 EXE 进程从该 PATH 目录加载 DLL（Sysmon 7）」做**时间窗与目录交集关联**，而不是单看一条注册表或一条模块加载事件；开发工具白名单应绑定路径哈希与签名主体而非仅目录名。

## 清理与回滚

推荐优先用程序自带备份回滚，再用手工核对；任一环节异常时直接恢复隔离虚拟机实验前快照。

1. **停止测试进程**：确认测试宿主已全部退出（正例与负例均设计为同步等待退出，最多 20 秒超时）。若 `trigger` 出现超时或中断，用 PowerShell `Get-Process | Where-Object { $_.Path -eq '<HOST_EXE 全路径>' }` 定位**本卡自建宿主路径**对应进程，确认路径无误后 `Stop-Process` 结束；不要按宽泛进程名杀不相关进程。
2. **执行本卡备份恢复**：在相同工作目录（保证 `./apppaths_backup.dat` 或 `--backup` 指定路径一致）运行 `AppPathsOperator.exe --action cleanup --config <cskf.json>`。该命令依据备份删除本卡新建的 `<APPPATH_KEY>`、把 `HKCU\Environment\Path` 恢复为原类型与原未展开字符串（若原先不存在则删除新建 `Path` 值）、删除 `<WRITABLE_DIR>` 中本卡暂存的 DLL（`--keep-dll` 未指定时）、删除备份文件并广播 `WM_SETTINGCHANGE`，最后检查 App Paths 键已不存在。
3. **手工兜底清理（仅确认是本卡自建键/值时使用）**：
   - App Paths：先 `reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\demo-host.exe"` 核对默认值仍是本卡 `<HOST_EXE>`，再 `reg delete "HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\demo-host.exe" /f`。若测试前该项原本存在并导出过 `.reg` 备份，用 `reg import <备份.reg>` 恢复而不是直接删除整键。
   - 用户 PATH：切勿用网上常见的 `setx PATH ...` 粗暴覆盖（`setx` 会截断超 1024 字符的 PATH 并把 `REG_EXPAND_SZ` 固化展开）。用 PowerShell 读取备份后恢复原始类型，例如仅对确认由本卡新增且未备份的目录项做精确移除：`$k='HKCU:\Environment'; $p=(Get-ItemProperty $k -Name Path).Path; $items=$p -split ';' | Where-Object { $_.TrimEnd('\') -ne '<WRITABLE_DIR>' }; Set-ItemProperty -Path $k -Name Path -Value ($items -join ';') -Type ExpandString`（若原值类型为 `REG_SZ` 则改 `-Type String`；若原 PATH 本来就有多值分号结构请以事先备份为准）。改完在新开 PowerShell 中 `$env:Path` 复查，或广播 `WM_SETTINGCHANGE` 后重开终端。
4. **删除暂存与编译产物**：确认 `<WRITABLE_DIR>\cskf-missing.dll` 已删除；在隔离机临时构建目录删除 `AppPathsOperator.exe`、`LabHost.exe`、`cskf-missing.dll`、`*.obj`、`selftest.jsonl`、`selftest.out`、`apppaths_backup.dat`、临时导出的 `.reg` 备份与复制的 `<HOST_EXE>` 目录；删除临时编写的 `cskf.json`。
5. **清除临时环境变量与配置**：若 shell 中设置过 `CSKF_HOST_EXE`、`CSKF_DLL_PATH`、`CSKF_MISSING_DLL`、`CSKF_WRITABLE_DIR`、`CSKF_APPPATH_KEY`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG`，PowerShell 执行 `Remove-Item Env:CSKF_HOST_EXE,Env:CSKF_DLL_PATH,Env:CSKF_MISSING_DLL,Env:CSKF_WRITABLE_DIR,Env:CSKF_APPPATH_KEY,Env:CSKF_LOG_LEVEL,Env:CSKF_CONFIG -ErrorAction SilentlyContinue` 后用 `Get-ChildItem Env:CSKF_*` 复查为空。
6. **若手工做过系统级对照（可选步骤的还原）**：若测试者另行把 `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager\SafeDllSearchMode` 改为 0 做过安全模式对照，恢复为 `1`（`REG_DWORD`）并重启虚拟机；若临时改过 Sysmon 配置（启用事件 7 或追加 App Paths/Path 过滤），用 `sysmon64 -c <实验前备份配置.xml>` 恢复；若安装过自签测试证书到受信存储，按指纹核对后仅从测试存储移除。最后复验：新开 PowerShell 运行 `reg query "HKCU\Software\Microsoft\Windows\CurrentVersion\App Paths\demo-host.exe"` 返回找不到项、`reg query HKCU\Environment /v Path` 不含 `<WRITABLE_DIR>`、原位置以全路径直接启动宿主时找不到 `<MISSING_DLL>`（退出 1）即不再从 PATH 残留加载测试 DLL。最稳妥的终态回滚仍是恢复快照并删除导出的快照差异日志/EVTX 副本。

## 来源与许可

### 库内文件

- [代码卡组装公共约定（R-C2X-D02）](../../../../../项目文档/代码卡组装/公共约定.md)：占位符四层注入优先级、JSON/JSONL 格式与脱敏、退出码 0–4 与 `E_*` 短码、第 7.1 节分段与注释规则、第 8 节 MSVC/Windows SDK 基线。`<MISSING_DLL>`、`<WRITABLE_DIR>`、`<APPPATH_KEY>` 为本卡按 D02 规则声明的卡内占位符（本次按任务限制只写本卡，未改 D02 第 2 节表）。
- [数据契约](../../../../../项目文档/数据契约.md)「代码卡」一节与 [写作规范](../../../../../项目文档/写作规范.md)：卡头 7 字段、代码单元排布、收尾四节与详尽注释要求。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-228 需求行（本次按任务限制未运行 git、未改清单与 README；另注 [Windows 端点攻防代码卡 README](../../../../Windows/Windows端点攻防/代码卡/README.md) 中也列有 R-C2X-228 的规划行（指向另一规划路径），与本卡指定落点不同，交由维护者合并索引时统一指向本文件路径）。
- [白加黑宿主选择与侧加载触发点清单（D07）](../../../../Windows/Windows端点攻防/代码卡/白加黑/宿主清单与触发点.md)：宿主选择边界、Sysmon 7 默认关闭、DLL 搜索顺序、签名与误报核对表及官方文档核对日期（2026-12-22）。
- 同主题代码卡：[搜索顺序劫持](../../../../Windows/Windows端点攻防/代码卡/白加黑/搜索顺序劫持.md)（R-C2X-45，`LoadLibraryW`/`LoadLibraryEx`/`SetDefaultDllDirectories`/`SetDllDirectoryW` 与 `SafeDllSearchMode` 顺序核对）、[DLL侧加载最小演示](../../../../Windows/Windows端点攻防/代码卡/白加黑/DLL侧加载最小演示.md)（R-C2X-43）。
- 官方文档库内归档与检测资料：[CreateProcessW 归档原文](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/上游原文/MicrosoftDocs-sdk-api/sdk-api-src/content/processthreadsapi/nf-processthreadsapi-createprocessw.md)（`lpApplicationName` 搜索顺序第 6 项明确不查 App Paths）、[Sysmon App Paths 规则片段](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/12_13_14_registry_event/include_windows_app_path_hijack.xml)、[Sysmon 7 非系统目录 ImageLoaded 规则](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/7_image_load/include_suspicious_location.xml)（`T1574.001` 标注）、[Atomic Red Team T1112](../../../../检测响应/EDR对抗与终端监控/AtomicRedTeam/atomics/T1112/T1112.md)（App Paths 注册表修改测试与说明）、[Windows 审计与 Sysmon 检测映射](../../../../检测响应/检测工程与证据/Windows审计与Sysmon/检测映射.md)、[PE 格式与加载器检测映射](../../../../检测响应/内存与执行环境/PE格式与加载器/检测映射.md)、[行为规避与环境指纹检测映射](../../../../检测响应/终端检测机制深挖/行为规避与环境指纹/检测映射.md)。

### 官方文档与 ATT&CK 页面

以下条目用于机制事实核对（URL 仅作来源标注，本次写卡为离线文档核对，未重新联网抓取页面；访问与适用条件以 Microsoft、MITRE 官方发布条款为准）：

| 标题 | 发布者 | 原始地址 | 核对要点 |
| --- | --- | --- | --- |
| Application registration（App Paths） | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/shell/app-paths> | `App Paths\<file>.exe` 默认值保存全路径；可选 `Path` 值按应用、按进程前置到子进程 PATH |
| ShellExecuteExW / SHELLEXECUTEINFO | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexw> ；<https://learn.microsoft.com/en-us/windows/win32/api/shellapi/ns-shellapi-shellexecuteinfow> | 非全路径 `lpFile` 经 Shell 解析；`SEE_MASK_NOCLOSEPROCESS` 返回子进程句柄；`SEE_MASK_FLAG_NO_UI` 抑制错误 UI |
| CreateProcessW | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-createprocessw> | 非全路径模块名 6 步查找顺序（调用方目录→父进程 CWD→System32→System→Windows→PATH）；不查 App Paths；`lpCommandLine` 可写缓冲 |
| Dynamic-link library search order | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/dlls/dynamic-link-library-search-order> | `SafeDllSearchMode` 默认开启时标准搜索顺序；已加载模块与 Known DLLs 优先；PATH 位置及 App Paths 不参与 DLL 搜索 |
| LoadLibraryW / LoadLibraryExW | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryw> ；<https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-loadlibraryexw> | 非全路径模块名加载语义；`LOAD_LIBRARY_SEARCH_APPLICATION_DIR`、`LOAD_LIBRARY_SEARCH_SYSTEM32` 限定目录集合 |
| SetDefaultDllDirectories / SetDllDirectoryW | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/libloaderapi/nf-libloaderapi-setdefaultdlldirectories> ；<https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-setdlldirectoryw> | 进程级默认搜索集合收窄且不可在进程内恢复标准顺序；`SetDllDirectoryW(L"")` 去 CWD 留 PATH |
| RegSetKeyValueW / RegDeleteTreeW / RegDeleteKeyValueW | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regsetkeyvaluew> | `lpValueName` 为空串写默认值；字节大小含终止 NUL；`REG_SZ` 与 `REG_EXPAND_SZ` 类型保留 |
| WM_SETTINGCHANGE | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/win32/winmsg/wm-settingchange> | `lParam` 指向 `"Environment"` 时通知系统环境变量变更，Explorer 更新后派生进程继承新环境 |
| Sysmon 下载与事件说明 | Microsoft Sysinternals | <https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon> ；<https://learn.microsoft.com/en-us/windows/security/operating-system-security/sysmon/sysmon-events> | 事件 1 进程创建、7 ImageLoad（默认禁用）、11 文件创建、12–14 注册表事件字段与配置方法 |
| Windows Security 4688 / 4657 | Microsoft Learn | <https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4688> ；<https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4657> | 进程创建与注册表值修改审计前提；4688 命令行字段需单独启用策略 |
| ATT&CK T1574.001 / T1574.007 / T1112 | MITRE | <https://attack.mitre.org/techniques/T1574/001/> ；<https://attack.mitre.org/techniques/T1574/007/> ；<https://attack.mitre.org/techniques/T1112/> | `T1574.001` DLL Search Order Hijacking；`T1574.007` Path Interception by PATH Environment Variable；`T1112` Modify Registry（辅助行为归类） |

### 许可

本卡文字与所附三段 C++17 源码均为项目原创内容，采用 **MIT** 许可。文中引用的 Microsoft Windows API 名称、注册表路径、Sysmon 事件编号与官方文档 URL、MITRE ATT&CK 编号及第三方开源规则仓库名称归各自发布方所有，仅作出处标注与事实核对，未复制大段第三方原文；未使用真实 C2 地址、域名、IP、凭据、令牌、密钥或第三方商业宿主，所有路径与模块名（如 `C:\CSKF\lab\...`、`demo-host.exe`、`cskf-missing.dll`、`0x43534B46`）均为隔离靶场自建示例。

取得日期：2026-12-23（本卡离线撰写与静态文档核对日期；D07 与 D02 官方链接的联网核对记录日期见各自原文）。
