# LNK 快捷方式生成器（R-C2X-180）

语言/运行时：Windows PowerShell 5.1（`WScript.Shell` COM，内置 C# 仅用于 `ExtractIconExW` 图标计数；语法按 PowerShell 5.1 AST 核对，PowerShell 7.4+ 可运行） ｜ 平台与架构：Windows 10/11 x64 ｜ 依赖与版本：Windows PowerShell 5.1（Windows 10/11 内置）、`wshom.ocx` 提供的 `WScript.Shell` COM 对象、`shell32.dll` 的 `ExtractIconExW`（图标数量探测）；无第三方模块 ｜ 前提与权限：仅已授权隔离靶场或自建测试虚拟机；写当前用户桌面或 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup` 需当前用户写权限，写公共启动目录 `%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup` 或 `C:\ProgramData\...` 需管理员；目标与图标仅为自建测试文件 ｜ 动作：`New-Object -ComObject WScript.Shell` → `CreateShortcut(<LNK_PATH>)` → 依次设置 `TargetPath`、`Arguments`、`WorkingDirectory`、`IconLocation`、`WindowStyle=7`、`Description` → `Save()` → 读取生成文件二进制，校验头 `4C 00 00 00` 与 CLSID `00021401-0000-0000-C000-000000000046`，解析 `LinkFlags`、`LinkInfo`、StringData 与 ExtraData 并与期望字段比对；附带目标缺失仍生成、图标越界回退默认图标两个失败分支 ｜ 占位符：`<LNK_PATH>`、`<TARGET_EXE>`、`<ARGS>`、`<WORKDIR>`、`<ICON_SOURCE>`、`<ICON_INDEX>`、`<DESC>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-180，面向防守方学习与隔离靶场教学，说明 Windows `.lnk` 快捷方式在脚本侧如何由 `WScript.Shell` 生成、生成后的二进制文件按 [MS-SHLLINK]（Shell Link Binary File Format）应如何核对，以及从写文件到双击启动的观测面。快捷方式由 Shell Link 对象（CLSID `00021401-0000-0000-C000-000000000046`）持久化而成，扩展名 `.lnk`，文件头固定 `4C 00 00 00`；它可以是正常桌面/开始菜单入口，也可被用于伪装文件名、隐藏窗口参数、把目标与参数拆分存放，以及写入启动目录形成登录自启动（ATT&CK T1204.002、T1547.001）。防守方需要知道生成动作本身、文件落盘路径、二进制字段与后续用户点击后的进程链分别在哪里留痕，而不是只凭 `.lnk` 扩展名判断。

本卡附带单文件脚本 `LNK快捷方式生成.ps1`（UTF-8 带 BOM，Windows PowerShell 5.1 原生解析中文注释与字符串）。它按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 默认值」四层配置合并，默认动作 `--generate` 调用 `WScript.Shell` 生成快捷方式并用内置解析器回读核对；`--verify-only` 只读解析已有 `.lnk`；`--selftest` 只在内存中验证配置、字段校验、图标回退策略、合成 LNK 字节的解析与篡改拒绝，**不创建 COM 对象、不写快捷方式、不启动目标进程**。示例目标只用隔离靶场的 `cmd.exe /c echo ...>%TEMP%\...` 标记命令、自建测试程序或假目标路径，不包含外部地址、真实凭据与真实载荷。

**边界**：所有默认值只用于隔离靶场：`C:\Windows\System32\cmd.exe` 是系统自带可执行文件，参数只写 `%TEMP%` 下的自建标记文件；不写真实域名、公网 IP、令牌、密钥与外部服务；不提供投递、持久化部署建议，也不针对第三方软件目录或真实用户配置。写桌面、启动目录或系统目录前必须确认是授权测试虚拟机，并按文末「清理与回滚」删除。配置、日志、退出码与分段注释按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[数据契约](../../../../../项目文档/数据契约.md)「代码卡」与 [写作规范](../../../../../项目文档/写作规范.md)。

证据状态：**文档核对**——Shell Link 文件格式字段与偏移依据 Microsoft Open Specifications 的 `[MS-SHLLINK]` 公开文档，`WScript.Shell` 属性行为与 `ExtractIconExW` 语义依据 Microsoft 官方文档核对，脚本为静态编写并逐段检查 PowerShell 5.1 语法，**未在 Windows 实机生成 `.lnk`、未双击运行、未采集 Sysmon/ScriptBlock 日志**，不写成 `靶场实测`。

### 调用链关键约定与易错点

1. **PowerShell COM 生成链**。`$ws = New-Object -ComObject WScript.Shell` 创建 `WScript.Shell` 对象；`$l = $ws.CreateShortcut("<LNK_PATH>")` 在内存中构造 Shell Link 对象（路径不存在时也会返回对象），随后依次赋值 `$l.TargetPath = "<TARGET_EXE>"`、`$l.Arguments = "<ARGS>"`、`$l.WorkingDirectory = "<WORKDIR>"`、`$l.IconLocation = "<ICON_SOURCE>,0"`、`$l.WindowStyle = 7`、`$l.Description = "<DESC>"`，最后由 `$l.Save()` 序列化到磁盘。属性必须在 `Save()` 前设置；`Save()` 会直接覆盖同名 `.lnk`，所以本卡默认拒绝覆盖已存在文件，只有显式 `--force` 才覆盖。脚本在 `finally` 中调用 `[System.Runtime.InteropServices.Marshal]::ReleaseComObject` 并释放 `WScript.Shell` 与快捷方式对象，避免 PowerShell 常驻进程持有 COM 引用。`CreateShortcut` 传入的路径在内部按当前用户与 Shell 解析，传入绝对路径最可控；脚本统一把相对 `<LNK_PATH>` 解析为当前工作目录下的绝对路径。

2. **`WindowStyle = 7` 是「最小化且不激活」，不是隐藏**。`7` 对应 `SW_SHOWMINNOACTIVE`（最小化窗口但不激活），`0` 才是 `SW_HIDE`、`1` 是 `SW_SHOWNORMAL`、`3` 是 `SW_SHOWMAXIMIZED`。`WScript.Shell` 的 `WindowStyle` 只影响 Shell 启动目标时传给 `STARTUPINFO` 的显示方式；如果目标进程的「隐藏窗口」来自命令行参数（例如脚本宿主的 `-WindowStyle Hidden`、`-w hidden`、`/c` 下再启动无窗口程序），这些参数应写在 `<ARGS>` 中，符号链接/快捷方式字段只有 `Arguments`，不会自动把目标变成隐藏进程。检测观测里「目标进程父进程为 `explorer.exe` 且命令行带隐藏窗口参数」正对应「`WindowStyle=7` 最小化 + `<ARGS>` 自带隐藏参数」的组合，不能只看 header 的 `ShowCommand`。

3. **C# / Win32 等价调用**。`WScript.Shell` 底层调用 Shell Link COM 对象；需要用原生接口复刻或因进程位数需要直接调用时，C# 等价路径是 `CoCreateInstance(CLSID_ShellLink, NULL, CLSCTX_INPROC_SERVER, IID_IShellLinkW, &pLink)`，取得 `IShellLinkW` 后调用 `SetPath`、`SetArguments`、`SetWorkingDirectory`、`SetIconLocation`、`SetShowCmd`、`SetDescription`，再 `QueryInterface(IID_IPersistFile)` 调用 `IPersistFile::Save(pszFileName, TRUE)`；若从已有 `.lnk` 读取则 `IPersistFile::Load` 后调用对应 `Get*`。映射关系如下：`CreateShortcut(path)` ↔ `CoCreateInstance(CLSID_ShellLink)`（读已有文件时加 `IPersistFile::Load`）；`TargetPath` ↔ `SetPath`/`GetPath`；`Arguments` ↔ `SetArguments`/`GetArguments`；`WorkingDirectory` ↔ `SetWorkingDirectory`/`GetWorkingDirectory`；`IconLocation` ↔ `SetIconLocation(pszIconPath, iIcon)`（`WScript.Shell` 的 `"路径,索引"` 字符串由调用方拆成路径与整数，路径中含逗号时 `WScript.Shell` 按最后一个逗号或引号规则解析，易出错）；`WindowStyle` ↔ `SetShowCmd(SW_SHOWMINNOACTIVE = 7)`；`Description` ↔ `SetDescription`；`Save()` ↔ `IPersistFile::Save(..., TRUE)`。差异点：`IShellLinkW::SetPath` 只设置路径字符串，解析与 IDList 生成发生在 `Save` 时由 Shell 链接跟踪逻辑完成；`IPersistFile::Save` 的 `fRemember=TRUE` 才会把新路径记入最近使用记录，`WScript.Shell` 的 `Save()` 等价于记入。C# 路径需要自建 COM 互操作接口（`IShellLinkW`、`IPersistFile` 的 GUID 与 vtable 顺序按 `shobjidl_core.h`），本卡不附 C# 工程，只给映射与核对要点。

4. **目标路径不存在时仍生成，运行时才报「找不到项目」**。`WScript.Shell` 的 `CreateShortcut` 与 `Save()` 不要求 `<TARGET_EXE>` 存在：即使路径写错或文件被删除，`.lnk` 仍会写成，header 中照样有 `HasLinkTargetIDList` 与 `LinkInfo`，`LinkInfo` 的 `LocalBasePath` 保存该不存在路径。双击或 `ShellExecute` 启动时，Shell 解析目标失败，弹出「找不到项目」（Windows 错误 `0x80070002`，`ERROR_FILE_NOT_FOUND`，Shell 对话框标题包含文件名）；若程序用 `ShellExecuteExW` 且不显示 UI，则返回失败但不会弹窗。脚本因此在生成前用 `[System.IO.File]::Exists` 预检并记 `target.missing` WARN，**仍继续生成**，以复现并教学该分支；生成后二进制核对只比对字段是否落盘，不把目标不存在判为失败。`<WORKDIR>` 不存在同理，`Save` 仍成功，但目标运行时工作目录可能回退或被 Shell 拒绝，脚本记 `workdir.missing` WARN。

5. **`IconLocation` 越界回退默认图标**。`IconLocation` 文本格式为 `"<图标文件>,<索引>"`，索引从 0 开始；图标来源可为 `.ico`、`.exe`、`.dll`。当来源文件不存在、没有图标资源或索引大于等于图标总数时，Shell 显示目标文件自身的默认图标，或退到系统通用图标；`.lnk` 文件仍保存原字符串，`HasIconLocation` 仍置位。脚本用 `shell32.dll` 的 `ExtractIconExW(path, -1, NULL, NULL, 0)` 查询来源的图标数量（`nIconIndex=-1` 返回总数），在写入前按纯函数 `Resolve-EffectiveIcon` 判定：有效时写 `<ICON_SOURCE>,<索引>`；无效时记录 `icon.fallback` WARN（`err` 给出 `source-empty`、`source-missing`、`no-icons` 或 `index-out-of-range`），并把写入值回退为 `<TARGET_EXE>,0`（目标存在时）或省略 `IconLocation`（目标也不可用时）。`--selftest` 用注入的图标数量直接验证该策略，不调用 `ExtractIconExW`、不读取真实图标资源。

6. **二进制结构核对点（`[MS-SHLLINK]`）**。文件从 76 字节 `ShellLinkHeader` 开始：偏移 0 的 `HeaderSize` 固定 `0x0000004C`（磁盘字节 `4C 00 00 00`）；偏移 4 的 `LinkCLSID` 固定 `00021401-0000-0000-C000-000000000046`（字节序列 `01 14 02 00 00 00 00 00 C0 00 00 00 00 00 00 46`）；偏移 20 的 `LinkFlags` 按位解释，本卡重点看 `HasLinkTargetIDList(0x01)`、`HasLinkInfo(0x02)`、`HasName(0x04)`、`HasRelativePath(0x08)`、`HasWorkingDir(0x10)`、`HasArguments(0x20)`、`HasIconLocation(0x40)`、`IsUnicode(0x80)`；偏移 56 的 `IconIndex` 是有符号 32 位，偏移 60 的 `ShowCommand` 应为 7，偏移 64 的 `HotKey`、66–75 的保留字段按格式检查。之后按 Flag 顺序依次出现 `LinkTargetIDList`（2 字节 `IDListSize` + 以 0 结尾的 ItemID 序列）、`LinkInfo`（4 字节 `LinkInfoSize` + 头 + 本地路径/公共后缀）、`StringData`（顺序固定 `NAME_STRING`、`RELATIVE_PATH`、`WORKING_DIR`、`COMMAND_LINE_ARGUMENTS`、`ICON_LOCATION`，每项 2 字节字符计数 + UTF-16LE 或 ANSI 字符串，无终止符）与 `ExtraData`（每个块 4 字节大小 + 4 字节签名，最后以 4 字节 0 的 TerminalBlock 结束）。易错点：`TargetPath` 不是 StringData 字段，通常由 `LinkInfo` 的 `LocalBasePath + CommonPathSuffix` 得到（本卡解析器即按此取值，同时在 `HasRelativePath` 时记录相对路径）；`Arguments` 等字符串是否 UTF-16LE 由 `IsUnicode` 决定，非 Unicode 时按系统 ANSI 代码页读取；`IDListSize` 包含结尾 2 字节 0 项；`ExtraData` 块大小包含自身 4 字节大小字段。WScript.Shell 生成的 `.lnk` 还会写入 `TrackerDataBlock`（`0xA0000003`）等含机器信息与时间戳的块，可用于取证关联；本卡解析器列出块签名与名称，不做编辑。

7. **写权限与位置**。写当前用户桌面（`%USERPROFILE%\Desktop`）、当前用户启动目录（`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup`）或任意用户可写临时目录，只需当前用户对该目录有写权限；写 `CommonStartup`（`%ProgramData%\Microsoft\Windows\Start Menu\Programs\Startup`）或 `C:\ProgramData`、`C:\Windows\...` 需要管理员权限，普通用户会得到 `UnauthorizedAccessException`/`E_ACCESSDENIED`，脚本映射为退出码 4（`E_PERM`）。`Startup` 变体对应 ATT&CK T1547.001（Boot or Logon Autostart Execution: Registry Run Keys / Startup Folder）中的 Startup Folder 子项；本卡默认把 `<LNK_PATH>` 指向工作目录下 `.\out\cskf-lab.lnk`，不提供自动写入启动目录的命令，教学时如需演示只在隔离虚拟机的自建用户目录内手动指定路径并立即清理。

8. **日志与退出码约定**。`stderr` 输出 D02 第 4 节 JSON Lines，固定字段 `ts`、`level`、`component`（固定 `lnkgen`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`、`msg`，可选 `err`、`bytes`、`duration_ms`；`msg` 不打印完整 `<ARGS>`、目标完整路径以外的主机信息与配置原文。所有失败在 `main` 中统一写 `fatal`（`err` 含短码与原因）并返回 0–4。`--selftest` 通过 `stdout` 输出校准摘要与最后一行 `self-check ok`；`--help` 只打印用法并退出 0。

## 配置、占位符与日志

只列本卡用到的占位符：D02 已有的 `<CONFIG_FILE>`、`<LOG_LEVEL>`，以及按需求行与 D02 命名规则在卡内声明的 `<LNK_PATH>`、`<TARGET_EXE>`、`<ARGS>`、`<WORKDIR>`、`<ICON_SOURCE>`、`<ICON_INDEX>`、`<DESC>`（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。需求行只写 `IconLocation = "<ICON_SOURCE>,0"` 与「索引越界回退」，本卡把索引提为 `<ICON_INDEX>`（默认 0，范围 0–255），便于在隔离靶场复现越界分支。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期/默认宏 | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<LNK_PATH>`（本卡新增） | path，默认 `.\out\cskf-lab.lnk`；长度 ≤260、以 `.lnk` 结尾、允许相对路径但不含 `..`、不接受 UNC/ADS/通配符 | `lnk_path` | `CSKF_LNK_PATH` | `DEFAULT_LNK_PATH` | `--lnk-path` | `CreateShortcut` 与 `Save()` 的输出文件，也用于 `--verify-only` 读取；相对路径按当前工作目录解析；已存在时必须加 `--force` |
| `<TARGET_EXE>`（本卡新增） | path，默认 `C:\Windows\System32\cmd.exe`；本地绝对盘符路径、≤260、以 `.exe` 结尾、不含 `..`/UNC/URL | `target_exe` | `CSKF_TARGET_EXE` | `DEFAULT_TARGET_EXE` | `--target-exe` | `$l.TargetPath`；不要求存在（缺失时 `target.missing` WARN，仍生成；运行时「找不到项目」） |
| `<ARGS>`（本卡新增） | string，默认 `/c echo cskf-lab-marker>%TEMP%\cskf-lnk-marker.txt`；1–1024 字符单行、不含 NUL/CR/LF、示例中不得含 URL scheme | `args` | `CSKF_ARGS` | `DEFAULT_ARGS` | `--args` | `$l.Arguments`；写自编测试命令；隐藏窗口参数等均来自这里 |
| `<WORKDIR>`（本卡新增） | path，默认 `C:\Windows\System32`；本地绝对盘符路径、≤260、不含 `..`/UNC | `workdir` | `CSKF_WORKDIR` | `DEFAULT_WORKDIR` | `--workdir` | `$l.WorkingDirectory`；不存在记 `workdir.missing` WARN 但仍生成 |
| `<ICON_SOURCE>`（本卡新增） | path，默认 `C:\Windows\System32\shell32.dll`；空串或本地绝对盘符路径、`ico`/`dll`/`exe` 后缀、≤260 | `icon_source` | `CSKF_ICON_SOURCE` | `DEFAULT_ICON_SOURCE` | `--icon-source` | `$l.IconLocation` 的图标来源；空串、缺失或索引越界时回退默认图标 |
| `<ICON_INDEX>`（本卡新增） | uint8/int，默认 `0`；范围 0–255；JSON 必须为整数，环境/命令行按十进制解析 | `icon_index` | `CSKF_ICON_INDEX` | `DEFAULT_ICON_INDEX` | `--icon-index` | `$l.IconLocation` 的索引；越界时 `icon.fallback` WARN 并写 `<TARGET_EXE>,0` |
| `<DESC>`（本卡新增） | string，默认 `CSKF lab shortcut (isolated test)`；1–260 字符单行、不含 NUL/CR/LF | `desc` | `CSKF_DESC` | `DEFAULT_DESC` | `--desc` | `$l.Description`，对应 StringData 的 `NAME_STRING` |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键/尾随内容/`NaN`/非整数索引；未知字段只记字段名 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT` | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

程序自有开关：`--generate`（默认模式，生成并核对）、`--verify-only`（只读解析已有 `.lnk` 并记摘要）、`--selftest`（离线内存自检，不创建 COM、不写文件）、`--force`（允许覆盖已存在的 `<LNK_PATH>`）、`--help`（打印用法退出 0）。`WindowStyle` 固定为 7（`SW_SHOWMINNOACTIVE`），不设配置项；配置中出现未知字段（例如 `window_style`）只记 `config.unknown_field` WARN 并忽略。错误分类：未知/缺值参数、格式不符、字段越界、`log_level` 非枚举、显式配置缺失退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、重复键、尾随内容、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；JSON 字段类型不符、环境变量数字解析失败、生成后二进制结构或字段比对失败退出 3（`E_VERIFY`）；配置读取被拒、`Save()` 被拒/目录不可写退出 4（`E_PERM`）；`--verify-only` 指定的 `.lnk` 不存在退出 1（`E_NOT_FOUND`）；COM 或其他系统错误退出 2（`E_INTERNAL`）。

隔离靶场 `cskf.json` 示例（字段只含本卡用到项，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据、外部地址与真实命令）：

```json
{
  "lnk_path": "./out/cskf-lab.lnk",
  "target_exe": "C:\\Windows\\System32\\cmd.exe",
  "args": "/c echo cskf-lab-marker>%TEMP%\\cskf-lnk-marker.txt",
  "workdir": "C:\\Windows\\System32",
  "icon_source": "C:\\Windows\\System32\\shell32.dll",
  "icon_index": 0,
  "desc": "CSKF lab shortcut (isolated test)",
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后连同生成的 `.lnk` 与标记文件一起删除，不提交入库；Windows 路径中的反斜杠按 JSON 规则写成 `\\`；`icon_index` 必须是 JSON 整数（字符串、布尔、小数按 `E_VERIFY` 拒绝）；默认 `./cskf.json` 不存在时跳过 JSON 层，显式 `--config`/`CSKF_CONFIG` 不存在退出 1。JSON 块按 RFC 8259 不支持注释与尾随逗号。

检测/噪声：读取配置只打开该单个文件，不产生网络连接、COM 对象或快捷方式；`config.loaded` 只记路径、目标、`args` 长度、图标来源与索引、`desc` 长度、日志级别与 `json_loaded`，不打印 `args` 原文与配置全文；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `lnkgen`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符）；可选 `err`、`bytes`、`duration_ms`。事件名：`config.missing`（WARN）、`config.unknown_field`（WARN）、`config.loaded`、`target.missing`（WARN）、`workdir.missing`（WARN）、`icon.fallback`（WARN）、`dir.created`、`lnk.saved`、`verify.header`、`verify.flags`、`verify.linkinfo`、`verify.strings`、`verify.extra`（DEBUG）、`verify.target_unresolved`（WARN）、`verify.match`、`verify.ok`、`generate.done`、`selftest.begin`、`selfcheck.ok`、`fatal`。这些是**本脚本自产日志**，不是 Sysmon、Windows 事件日志或 PowerShell 操作日志。

一条虚构的成功流程日志示例（时间戳、字节数与耗时均为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"lnkgen","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: lnk_path=./out/cskf-lab.lnk target_exe=C:\\Windows\\System32\\cmd.exe args_len=52 workdir=C:\\Windows\\System32 icon_source=C:\\Windows\\System32\\shell32.dll icon_index=0 desc_len=32 log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.180Z","level":"INFO","component":"lnkgen","event":"lnk.saved","session_id":"","task_id":"","rc":0,"msg":"shortcut saved: overwritten=false created_parent=true"}
{"ts":"2026-12-23T08:00:00.190Z","level":"INFO","component":"lnkgen","event":"verify.header","session_id":"","task_id":"","rc":0,"msg":"header ok: header_size=0x0000004C clsid=00021401-0000-0000-C000-000000000046 show_command=7","bytes":1180}
{"ts":"2026-12-23T08:00:00.191Z","level":"INFO","component":"lnkgen","event":"verify.flags","session_id":"","task_id":"","rc":0,"msg":"link flags: raw=0x000000A3 set=HasLinkTargetIDList,HasLinkInfo,HasArguments,HasIconLocation,IsUnicode"}
{"ts":"2026-12-23T08:00:00.195Z","level":"INFO","component":"lnkgen","event":"verify.match","session_id":"","task_id":"","rc":0,"msg":"binary fields match expected shortcut"}
{"ts":"2026-12-23T08:00:00.196Z","level":"INFO","component":"lnkgen","event":"generate.done","session_id":"","task_id":"","rc":0,"msg":"shortcut generated and verified","bytes":1180,"duration_ms":76}
```

条件：仅在已授权隔离靶场运行脚本时查看；`stderr` 重定向到仅当前用户可读写的受控文件（如 `2> verify.jsonl`），用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 `verify.extra`。示例中的 `raw=0x000000A3` 仅示意部分标志位组合，实际位值以生成文件为准。

检测/噪声：日志为本脚本自产记录，不是系统遥测；`msg` 不含 `args` 原文与配置全文，`err` 只含短码与原因；`verify.linkinfo` 只写目标路径（隔离靶场测试路径），不写真实主机信息。脚本执行时宿主 `powershell.exe` 本身的进程创建、PowerShell ScriptBlock 日志与落地 `.lnk` 的 Sysmon 11 见收尾「对应检测观测」。

| 退出码 | 短码 | 触发场景（本脚本实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部通过并输出 `self-check ok`；`--generate` 生成且二进制核对匹配；`--verify-only` 解析成功 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、`log_level` 非枚举、路径格式不符（非本地盘符/UNC/`..`/ADS/扩展名不对/超长）、`args` 或 `desc` 含换行、`icon_index` 越界或命令行非十进制整数、目标存在但未加 `--force`、显式配置缺失或为目录；`--verify-only` 时 `.lnk` 不存在（`E_NOT_FOUND`） |
| 2 | `E_INTERNAL` | `WScript.Shell` COM 创建失败、`Save()` 非权限类错误、文件读取其他 I/O 失败、`main` 兜底未预期异常；本卡不联网，不产生 `E_NET`/`E_TIMEOUT` |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 空文件、BOM、非 UTF-8、语法错误、重复键、尾随内容、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不符、环境 `CSKF_ICON_INDEX` 解析失败、生成后的 `.lnk` 头/CLSID/IDList/LinkInfo/StringData/ExtraData 非法、`ShowCommand` 或字段比对不符（`E_VERIFY`）；自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件读取被拒、创建父目录被拒、`Save()` 因目录只读或权限不足失败（`UnauthorizedAccessException`/`COMException 0x80070005`，如写 `ProgramData` 或公共启动目录未提权） |

构建：无编译步骤（单文件 PowerShell 脚本保存为 `LNK快捷方式生成.ps1`，Windows PowerShell 5.1 需 UTF-8 带 BOM 才能正确解析中文注释与字符串；语法核对可运行 `powershell.exe -NoProfile -Command "$t=$null;$e=$null;[void][System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path '.\LNK快捷方式生成.ps1'),[ref]$t,[ref]$e); $e.Count"`，期望输出 `0`；运行时依赖 Windows 10/11 内置 `WScript.Shell` COM 与 `shell32.dll`；不生成需提交的二进制产物，`ExtractIconExW` 由 `Add-Type` 在首次需要探测图标时内存编译）。

校验：`powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\LNK快捷方式生成.ps1 --selftest`（离线内存自检，不创建 COM、不写文件、不启动目标；期望 `stdout` 最后一行 `self-check ok`、退出码 0；`stderr` 为 D02 JSON Lines，可用 `2> verify.jsonl` 后 `jq -c . verify.jsonl` 校验；隔离靶场实机生成另用 `--generate` 与 `--verify-only`，本卡未在 Windows 实机运行，证据状态为 `文档核对`）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `# LNK快捷方式生成.ps1 第 n/13 段` 注释）即得可由 `构建：`/`校验：` 命令处理的单文件脚本 `LNK快捷方式生成.ps1`。第 1 段为文件头、常量与日志，第 2–5 段为 CLI、严格 JSON 原语/容器与四层配置，第 6–7 段为预检、图标策略与 COM 生成，第 8–10 段为 Shell Link 二进制解析、期望比对与核对动作，第 11–12 段为合成样本与离线自检，第 13 段为动作编排与入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写，只写意图、字段偏移、约束与失败走向。

### 1. 文件头、常量、错误类型与 JSON Lines 日志

本段给出脚本用途与边界注释、`param` 参数入口（收集剩余参数为 `$CliArgs`）、D02 退出码常量、日志级别与阈值、配置上限、Shell Link 固定头和 CLSID 字节、标志位与 ExtraData 签名名称表、隔离靶场默认配置，以及 `CardError`、`CardJsonNumber` 两个类和 `Write-CardLog`。`Write-CardLog` 输出固定字段 JSON Lines 到 `stderr`，低于阈值直接丢弃，`msg`/`err` 截断到 256 字符，写失败不影响退出码。

```powershell
#requires -Version 5.1
# LNK快捷方式生成.ps1 第 1/13 段：文件头、常量、错误类型与 JSON Lines 日志
<#
LNK 快捷方式生成与二进制核对教学脚本（R-C2X-180，仅隔离靶场与自建测试目标）。
用途：按四层配置调用 WScript.Shell 生成 .lnk，并按 [MS-SHLLINK] 解析、核对生成文件；
      --selftest 仅在内存中验证配置解析、字段校验、图标回退与合成 LNK 字节。
输入：--config / CSKF_CONFIG / ./cskf.json，以及命令行与 CSKF_* 环境变量覆盖。
输出：stderr 输出 D02 JSON Lines；stdout 输出 --help 或 --selftest 摘要；退出码 0-4。
依赖：Windows PowerShell 5.1、WScript.Shell COM、shell32.dll ExtractIconExW；无第三方模块。
安全边界：默认只写工作目录下 ./out/cskf-lab.lnk；不写真实地址、凭据、密钥与外部载荷。
#>
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$CliArgs = @()
)

# 统一把未处理错误转为终止错误，由 main 的 try/catch 映射为 D02 退出码
$ErrorActionPreference = 'Stop'

# D02 第 5.1 节进程退出码：0 成功、1 参数错误、2 内部/网络、3 校验失败、4 权限不足
$script:ExitOk = 0
$script:ExitArg = 1
$script:ExitInternal = 2
$script:ExitVerify = 3
$script:ExitPerm = 4

# D02 第 4.1 节日志级别阈值；初始为 INFO，配置加载成功后按 log_level 更新
$script:LogLevels = @{ DEBUG = 0; INFO = 1; WARN = 2; ERROR = 3 }
$script:LogThreshold = 1

# 配置与快捷方式读取上限，防止异常大文件占用内存
$script:MaxConfigBytes = 1048576
$script:MaxLnkBytes = 1048576

# Shell Link 固定值：[MS-SHLLINK] HeaderSize=0x4C，ShowCommand 固定写 7=SW_SHOWMINNOACTIVE
$script:ShellLinkHeaderSize = 76
$script:ShowCmdMinNoActive = 7
$script:ShellLinkClsid = '00021401-0000-0000-C000-000000000046'
# LinkCLSID 的磁盘字节序列（GUID 小端：Data1/Data2/Data3 反转，Data4 原序）
$script:ShellLinkClsidBytes = [byte[]](
    0x01, 0x14, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00,
    0xC0, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x46
)

# [MS-SHLLINK] LinkFlags 位表：解析器按位报告已置位项，生成核对只看其中关键位
$script:LnkFlagBits = [ordered]@{
    HasLinkTargetIDList = 0x00000001
    HasLinkInfo = 0x00000002
    HasName = 0x00000004
    HasRelativePath = 0x00000008
    HasWorkingDir = 0x00000010
    HasArguments = 0x00000020
    HasIconLocation = 0x00000040
    IsUnicode = 0x00000080
    ForceNoLinkInfo = 0x00000100
    HasExpString = 0x00000200
    RunInSeparateProcess = 0x00000400
    HasDarwinID = 0x00001000
    RunAsUser = 0x00002000
    HasExpIcon = 0x00004000
    NoPidlAlias = 0x00008000
    RunWithShimLayer = 0x00020000
    ForceNoLinkTrack = 0x00040000
    EnableTargetMetadata = 0x00080000
    DisableLinkPathTracking = 0x00100000
    DisableKnownFolderTracking = 0x00200000
    DisableKnownFolderAlias = 0x00400000
    AllowLinkToLink = 0x00800000
    UnaliasOnSave = 0x01000000
    PreferEnvironmentPath = 0x02000000
    KeepLocalIDListForUNCTarget = 0x04000000
}

# ExtraData 块签名表：键为无 0x 的 8 位大写十六进制，用于解析后列出块名称
$script:ExtraBlockNames = @{
    'A0000001' = 'EnvironmentVariableDataBlock'
    'A0000002' = 'ConsoleDataBlock'
    'A0000003' = 'TrackerDataBlock'
    'A0000004' = 'ConsoleFEDataBlock'
    'A0000005' = 'SpecialFolderDataBlock'
    'A0000006' = 'DarwinDataBlock'
    'A0000007' = 'IconEnvironmentDataBlock'
    'A0000008' = 'ShimDataBlock'
    'A0000009' = 'PropertyStoreDataBlock'
    'A000000B' = 'KnownFolderDataBlock'
    'A000000C' = 'VistaAndAboveIDListDataBlock'
}

# 隔离靶场默认配置：全部为本地测试值，不含外部地址、凭据与真实载荷
$script:DefaultConfigPath = './cskf.json'
$script:DefaultConfig = @{
    lnk_path    = '.\out\cskf-lab.lnk'
    target_exe  = 'C:\Windows\System32\cmd.exe'
    args        = '/c echo cskf-lab-marker>%TEMP%\cskf-lnk-marker.txt'
    workdir     = 'C:\Windows\System32'
    icon_source = 'C:\Windows\System32\shell32.dll'
    icon_index  = 0
    desc        = 'CSKF lab shortcut (isolated test)'
    log_level   = 'INFO'
}
# 已知配置字段集合：未知字段只记 WARN 字段名，不输出值
$script:KnownConfigFields = @(
    'lnk_path', 'target_exe', 'args', 'workdir',
    'icon_source', 'icon_index', 'desc', 'log_level'
)

# CardError：携带 D02 退出码与错误短码的受控异常，detail 写入 fatal 日志的 err 字段
class CardError : System.Exception {
    [int]$Code
    [string]$Short
    CardError([int]$code, [string]$short, [string]$detail) : base($detail) {
        $this.Code = $code
        $this.Short = $short
    }
}

# CardJsonNumber：保留 JSON 数字原始文本，供 icon_index 校验“必须为整数”并拒绝 1.0/1e2 形式
class CardJsonNumber {
    [string]$Raw
    [double]$Value
    CardJsonNumber([string]$raw) {
        $this.Raw = $raw
        $this.Value = [double]::Parse($raw, [System.Globalization.CultureInfo]::InvariantCulture)
    }
}

# New-CardError：构造受控错误；调用方直接 throw (New-CardError 1 'E_ARG' '原因')
function New-CardError {
    param([int]$Code, [string]$Short, [string]$Detail)
    return [CardError]::new($Code, $Short, $Detail)
}

# Get-InnerException：剥开 PowerShell 方法调用包装异常，返回 .NET 原始异常用于分类
function Get-InnerException {
    param($ErrorRecord)
    $ex = $ErrorRecord.Exception
    while ($null -ne $ex.InnerException -and $ex -is [System.Management.Automation.MethodInvocationException]) {
        $ex = $ex.InnerException
    }
    return $ex
}

# Write-CardLog：按 D02 第 4 节向 stderr 写一行 JSON Lines；level 低于阈值、msg/err 超长或写出失败均不改变流程与退出码。
# 输入：Level 为 DEBUG/INFO/WARN/ERROR，Event 为事件名，Rc 为 0-4 分类值，Msg 为单行短句；Bytes/DurationMs 为负时省略。
function Write-CardLog {
    param(
        [string]$Level,
        [string]$Event,
        [int]$Rc,
        [string]$Msg,
        [string]$Err = $null,
        [long]$Bytes = -1,
        [long]$DurationMs = -1
    )
    # 阈值过滤：未识别的级别按 ERROR 处理，避免静默丢失错误日志
    $rank = $script:LogLevels[$Level]
    if ($null -eq $rank) { $rank = 3 }
    if ($rank -lt $script:LogThreshold) { return }
    # 文本长度截断到 256 字符，防止单条日志过大或越过 D02 字段约束
    if ($null -eq $Msg) { $Msg = '' }
    if ($Msg.Length -gt 256) { $Msg = $Msg.Substring(0, 256) }
    if ($null -ne $Err -and $Err.Length -gt 256) { $Err = $Err.Substring(0, 256) }
    # RFC 3339 UTC 毫秒时间戳，固定带 Z，不依赖本地时区
    $ts = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [System.Globalization.CultureInfo]::InvariantCulture)
    # 固定字段每行必出；可选字段仅在提供时加入，不写 null 占位
    $entry = [ordered]@{
        ts = $ts; level = $Level; component = 'lnkgen'; event = $Event
        session_id = ''; task_id = ''; rc = $Rc; msg = $Msg
    }
    if ($null -ne $Err) { $entry['err'] = $Err }
    if ($Bytes -ge 0) { $entry['bytes'] = $Bytes }
    if ($DurationMs -ge 0) { $entry['duration_ms'] = $DurationMs }
    # 一次性序列化为单行 JSON；任何序列化/写入异常都忽略，不改变业务退出码
    try {
        $line = $entry | ConvertTo-Json -Compress -Depth 4
        [Console]::Error.WriteLine($line)
    } catch {
        # 日志写失败不抛异常，避免 stderr 被关闭时掩盖真实错误码
    }
}
```

条件：见卡头前提；本段另需 Windows PowerShell 5.1（或 PowerShell 7.4+）与可写 `stderr`（不可写时 `Write-CardLog` 静默忽略）；所有默认值只用于隔离靶场。

检测/噪声：本段只有声明与日志写出，不创建 COM、不写文件；`Write-CardLog` 产生 `stderr` JSON Lines（程序自产记录，不是系统遥测），不含配置原文与完整命令行参数。

### 2. 命令行选项解析与帮助文本

本段实现 `Show-CardHelp` 与 `Get-CardCli`：逐个扫描 `$CliArgs`，支持 `--name value`、`--name=value` 与单横线形式，识别 `--help`、`--selftest`、`--verify-only`、`--generate`、`--force`、`--config` 以及 8 个占位符覆盖项，把覆盖值暂存到 `$Cli.Values` 哈希表（字段名小写下划线），未知参数、缺值或空值抛 `CardError(1,'E_ARG')`。帮助文本直接写 `stdout` 控制台，不进入管道，避免被 `exit (Invoke-CardMain ...)` 误当作返回值。

```powershell
# LNK快捷方式生成.ps1 第 2/13 段：命令行选项解析与帮助文本
# Show-CardHelp：向 stdout 打印用途、选项、默认值与四层优先级；无输入、无返回值。
function Show-CardHelp {
    [Console]::Out.WriteLine('LNK shortcut generator and binary verifier (R-C2X-180, isolated lab only)')
    [Console]::Out.WriteLine('usage: powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\LNK快捷方式生成.ps1 [mode] [options]')
    [Console]::Out.WriteLine('  --generate                  create shortcut with WScript.Shell and verify (default)')
    [Console]::Out.WriteLine('  --verify-only               parse existing .lnk without writing')
    [Console]::Out.WriteLine('  --selftest                  offline memory self-check (no COM, no file write)')
    [Console]::Out.WriteLine('  --force                     allow overwriting an existing .lnk')
    [Console]::Out.WriteLine('  --config <path>             JSON config path (default ./cskf.json; CLI > CSKF_CONFIG > default)')
    [Console]::Out.WriteLine('  --lnk-path <path>           output .lnk path (default .\out\cskf-lab.lnk)')
    [Console]::Out.WriteLine('  --target-exe <path>         target exe path (default C:\Windows\System32\cmd.exe)')
    [Console]::Out.WriteLine('  --args <text>               arguments string (default /c echo cskf-lab-marker>%TEMP%\cskf-lnk-marker.txt)')
    [Console]::Out.WriteLine('  --workdir <path>            working directory (default C:\Windows\System32)')
    [Console]::Out.WriteLine('  --icon-source <path>        icon source .ico/.dll/.exe (default C:\Windows\System32\shell32.dll)')
    [Console]::Out.WriteLine('  --icon-index <0..255>       icon index (default 0; out-of-range falls back to default icon)')
    [Console]::Out.WriteLine('  --desc <text>               shortcut description stored as NAME_STRING (default CSKF lab shortcut (isolated test))')
    [Console]::Out.WriteLine('  --log-level <level>         DEBUG|INFO|WARN|ERROR (default INFO)')
    [Console]::Out.WriteLine('  --help                      print this help and exit 0')
    [Console]::Out.WriteLine('Exit codes: 0 ok, 1 argument/not-found, 2 internal, 3 JSON/verify, 4 permission')
}

# Get-CardCli：扫描 argv 返回 CLI 状态哈希表；未知参数、缺值、空值或标志附带 =值 均抛 E_ARG(1)。
function Get-CardCli {
    param([string[]]$Argv)
    $cli = @{
        Values = @{}; ConfigPath = ''; ExplicitConfig = $false
        Mode = 'generate'; Force = $false; Help = $false
    }
    # 选项名到配置字段名的映射，统一在合并阶段按键取值
    $valueOptions = @{
        'lnk-path' = 'lnk_path'; 'target-exe' = 'target_exe'; 'args' = 'args'
        'workdir' = 'workdir'; 'icon-source' = 'icon_source'; 'icon-index' = 'icon_index'
        'desc' = 'desc'; 'log-level' = 'log_level'
    }
    if ($null -eq $Argv) { $Argv = @() }
    $i = 0
    while ($i -lt $Argv.Count) {
        $raw = [string]$Argv[$i]
        # 空参数视为错误，避免位置参数被静默忽略
        if ([string]::IsNullOrWhiteSpace($raw)) { throw (New-CardError 1 'E_ARG' 'empty argument') }
        # 只接受 --name 或 -name；两种写法都归一为小写选项名
        $body = $null
        if ($raw.StartsWith('--')) { $body = $raw.Substring(2) }
        elseif ($raw.StartsWith('-') -and $raw.Length -gt 1) { $body = $raw.Substring(1) }
        else { throw (New-CardError 1 'E_ARG' ("unexpected argument: " + $raw)) }
        $inlineValue = $null
        $eq = $body.IndexOf('=')
        if ($eq -ge 0) {
            $name = $body.Substring(0, $eq).ToLowerInvariant()
            $inlineValue = $body.Substring($eq + 1)
        } else {
            $name = $body.ToLowerInvariant()
        }
        if ([string]::IsNullOrEmpty($name)) { throw (New-CardError 1 'E_ARG' 'missing option name') }
        # 标志型选项不接受内联值，防止 --selftest=x 之类拼写被误接受
        $isFlag = @('help', 'h', 'selftest', 'verify-only', 'verify', 'generate', 'force') -contains $name
        if ($isFlag -and $null -ne $inlineValue) { throw (New-CardError 1 'E_ARG' ("option does not take a value: " + $raw)) }
        # 依次处理帮助、模式开关、强制覆盖与带值选项
        if ($name -eq 'help' -or $name -eq 'h') { $cli.Help = $true; return $cli }
        elseif ($name -eq 'selftest') { $cli.Mode = 'selftest'; $i++; continue }
        elseif ($name -eq 'verify-only' -or $name -eq 'verify') { $cli.Mode = 'verify'; $i++; continue }
        elseif ($name -eq 'generate') { $cli.Mode = 'generate'; $i++; continue }
        elseif ($name -eq 'force') { $cli.Force = $true; $i++; continue }
        elseif ($name -eq 'config' -or $valueOptions.ContainsKey($name)) {
            # 值优先取 --name=value；否则消费下一个参数，缺值或空值抛 E_ARG
            $value = $inlineValue
            if ($null -eq $value) {
                if ($i + 1 -ge $Argv.Count) { throw (New-CardError 1 'E_ARG' ("option requires a value: " + $raw)) }
                $value = [string]$Argv[$i + 1]
                $i += 2
            } else {
                $i++
            }
            if ([string]::IsNullOrEmpty($value)) { throw (New-CardError 1 'E_ARG' ("option value is empty: " + $name)) }
            # config 决定 JSON 来源；其余写入 Values，等待四层合并
            if ($name -eq 'config') {
                $cli.ConfigPath = $value
                $cli.ExplicitConfig = $true
            } else {
                $cli.Values[$valueOptions[$name]] = $value
            }
            continue
        } else {
            # 未知选项直接拒绝，避免拼写错误被静默忽略
            throw (New-CardError 1 'E_ARG' ("unknown option: " + $raw))
        }
    }
    return $cli
}
```

条件：见卡头前提；本段只读取 argv 与内存状态，不读取配置、不访问文件系统、不创建 COM；`--help` 提前返回且不进入配置加载。

检测/噪声：无独立系统行为，随主流程（配置加载、自检与生成）触发；仅在命令行解析失败时由 `main` 记 `fatal`（`rc=1`、`E_ARG`），`--help` 只写 `stdout`，不产生文件与网络事件。

### 3. JSON 基础原语与字符串解析

本段实现严格 JSON 解析器的底层函数：`Get-CardAnsiEncoding` 返回当前系统 ANSI 代码页编码（供解析非 Unicode 的 LinkInfo 与 StringData 复用）；`Skip-CardJsonWs` 原地跳过空白；`Read-CardJsonHex4` 读取 `\uXXXX` 的 4 位十六进制码元；`Read-CardJsonString` 解析双引号字符串并解码短转义、`\uXXXX` 与 UTF-16 代理对，拒绝原始控制字符、未终止字符串、孤立代理项与未知转义。所有语法错误统一抛 `CardError(3,'E_JSON')`。

```powershell
# LNK快捷方式生成.ps1 第 3/13 段：JSON 基础原语与字符串解析
# Get-CardAnsiEncoding：返回当前系统 ANSI 代码页编码，用于读非 Unicode 的 LinkInfo 与 StringData 文本
function Get-CardAnsiEncoding {
    $cp = [System.Globalization.CultureInfo]::CurrentCulture.TextInfo.ANSICodePage
    return [System.Text.Encoding]::GetEncoding($cp)
}

# Skip-CardJsonWs：跳过 JSON 允许的空格、制表、回车与换行，游标原地推进
function Skip-CardJsonWs {
    param([hashtable]$State)
    $t = [string]$State.Text
    while ($State.Pos -lt $t.Length) {
        $c = $t[$State.Pos]
        if ($c -eq ' ' -or $c -eq "`t" -or $c -eq "`r" -or $c -eq "`n") { $State.Pos++ } else { break }
    }
}

# Read-CardJsonHex4：读取 4 位十六进制（\uXXXX 的码元）；长度不足或非十六进制抛 E_JSON
function Read-CardJsonHex4 {
    param([hashtable]$State)
    $t = [string]$State.Text
    if ($State.Pos + 4 -gt $t.Length) { throw (New-CardError 3 'E_JSON' 'truncated \u escape') }
    $hex = $t.Substring($State.Pos, 4)
    if ($hex -notmatch '^[0-9A-Fa-f]{4}$') { throw (New-CardError 3 'E_JSON' 'invalid \u escape') }
    $State.Pos += 4
    return [Convert]::ToInt32($hex, 16)
}

# Read-CardJsonString：解析以双引号起始的 JSON 字符串并返回解码文本；未闭合、控制字符、非法转义或孤立代理项抛 E_JSON
function Read-CardJsonString {
    param([hashtable]$State)
    Skip-CardJsonWs $State
    $t = [string]$State.Text
    if ($State.Pos -ge $t.Length -or $t[$State.Pos] -ne '"') { throw (New-CardError 3 'E_JSON' 'expected JSON string') }
    $State.Pos++
    $sb = [System.Text.StringBuilder]::new()
    while ($State.Pos -lt $t.Length) {
        $ch = $t[$State.Pos]; $State.Pos++
        # 闭合引号结束字符串；小于 0x20 的原始控制字符违反 RFC 8259
        if ($ch -eq '"') { return $sb.ToString() }
        if ([int]$ch -lt 0x20) { throw (New-CardError 3 'E_JSON' 'raw control character in JSON string') }
        # 非反斜杠普通字符（含 UTF-8 解码后的中文）原样追加
        if ($ch -ne '\') { [void]$sb.Append($ch); continue }
        if ($State.Pos -ge $t.Length) { throw (New-CardError 3 'E_JSON' 'unterminated escape sequence') }
        $esc = [string]$t[$State.Pos]; $State.Pos++
        # 标准短转义逐项映射到对应控制字符
        if ($esc -eq '"') { [void]$sb.Append('"') }
        elseif ($esc -eq '\') { [void]$sb.Append('\') }
        elseif ($esc -eq '/') { [void]$sb.Append('/') }
        elseif ($esc -eq 'b') { [void]$sb.Append([char]0x08) }
        elseif ($esc -eq 'f') { [void]$sb.Append([char]0x0C) }
        elseif ($esc -eq 'n') { [void]$sb.Append([char]0x0A) }
        elseif ($esc -eq 'r') { [void]$sb.Append([char]0x0D) }
        elseif ($esc -eq 't') { [void]$sb.Append([char]0x09) }
        elseif ($esc -eq 'u') {
            # \uXXXX：高代理项后必须紧跟 \u 低代理项，再合并为补充平面码点
            $unit = Read-CardJsonHex4 $State
            if ($unit -ge 0xD800 -and $unit -le 0xDBFF) {
                if ($State.Pos + 2 -gt $t.Length -or $t[$State.Pos] -ne '\' -or $t[$State.Pos + 1] -ne 'u') {
                    throw (New-CardError 3 'E_JSON' 'high surrogate without low surrogate')
                }
                $State.Pos += 2
                $low = Read-CardJsonHex4 $State
                if ($low -lt 0xDC00 -or $low -gt 0xDFFF) { throw (New-CardError 3 'E_JSON' 'invalid low surrogate') }
                $cp = 0x10000 + (($unit - 0xD800) * 0x400) + ($low - 0xDC00)
                [void]$sb.Append([char]::ConvertFromUtf32($cp))
            } elseif ($unit -ge 0xDC00 -and $unit -le 0xDFFF) {
                throw (New-CardError 3 'E_JSON' 'lone low surrogate')
            } else {
                [void]$sb.Append([char]$unit)
            }
        } else { throw (New-CardError 3 'E_JSON' 'unknown escape character') }
    }
    throw (New-CardError 3 'E_JSON' 'unterminated JSON string')
}
```

条件：见卡头前提；本段为纯内存字符与字符串处理，游标状态由调用方传入的 `State` 哈希表维护；空输入或截断转义在对应函数内抛 `E_JSON(3)`，不访问文件或外部资源。

检测/噪声：无独立系统行为，随主流程（配置 JSON 解析）触发；不产生文件、进程、COM 或网络事件。

### 4. JSON 数字、字面量与容器解析

本段实现递归下降的其余节点：`Read-CardJsonNumber` 按 RFC 8259 校验负号、整数、小数与指数并返回保留原始文本的 `CardJsonNumber`，拒绝前导零、缺数字与溢出为非有限值的数字；`Read-CardJsonLiteral` 匹配 `true`/`false`/`null`；`Read-CardJsonObject` 用 Ordinal 比较的 `Dictionary[string,object]` 保存键值并拒绝重复键、缺冒号与缺少分隔符；`Read-CardJsonArray` 解析到 `List[object]`；`Read-CardJsonValue` 按首字符分派并把嵌套深度限制为 64 层，任何语法错误抛 `CardError(3,'E_JSON')`。

```powershell
# LNK快捷方式生成.ps1 第 4/13 段：JSON 数字、字面量与容器解析
# Read-CardJsonNumber：按 RFC 8259 校验数字语法并返回 CardJsonNumber；禁止前导零、小数/指数缺数字与非有限值
function Read-CardJsonNumber {
    param([hashtable]$State)
    Skip-CardJsonWs $State
    $t = [string]$State.Text
    $start = $State.Pos
    if ($State.Pos -lt $t.Length -and $t[$State.Pos] -eq '-') { $State.Pos++ }
    if ($State.Pos -ge $t.Length) { throw (New-CardError 3 'E_JSON' 'truncated number') }
    # 整数部分：0 单独成立，其他以 1-9 开头后可跟任意数字；前导零由此分支天然拒绝
    if ($t[$State.Pos] -eq '0') { $State.Pos++ }
    elseif ($t[$State.Pos] -ge '1' -and $t[$State.Pos] -le '9') {
        while ($State.Pos -lt $t.Length -and $t[$State.Pos] -ge '0' -and $t[$State.Pos] -le '9') { $State.Pos++ }
    } else { throw (New-CardError 3 'E_JSON' 'invalid number') }
    # 小数部分：点号后至少一位数字
    if ($State.Pos -lt $t.Length -and $t[$State.Pos] -eq '.') {
        $State.Pos++; $digits = 0
        while ($State.Pos -lt $t.Length -and $t[$State.Pos] -ge '0' -and $t[$State.Pos] -le '9') { $State.Pos++; $digits++ }
        if ($digits -eq 0) { throw (New-CardError 3 'E_JSON' 'fraction without digits') }
    }
    # 指数部分：e/E 后可带正负号，但必须至少一位数字
    if ($State.Pos -lt $t.Length -and ($t[$State.Pos] -eq 'e' -or $t[$State.Pos] -eq 'E')) {
        $State.Pos++
        if ($State.Pos -lt $t.Length -and ($t[$State.Pos] -eq '+' -or $t[$State.Pos] -eq '-')) { $State.Pos++ }
        $digits = 0
        while ($State.Pos -lt $t.Length -and $t[$State.Pos] -ge '0' -and $t[$State.Pos] -le '9') { $State.Pos++; $digits++ }
        if ($digits -eq 0) { throw (New-CardError 3 'E_JSON' 'exponent without digits') }
    }
    $raw = $t.Substring($start, $State.Pos - $start)
    try { $num = [CardJsonNumber]::new($raw) } catch { throw (New-CardError 3 'E_JSON' ('number out of range: ' + $raw)) }
    # 溢出为 Infinity 的数字按非法 JSON 数值拒绝，避免后续比较失真
    if ([double]::IsInfinity($num.Value) -or [double]::IsNaN($num.Value)) { throw (New-CardError 3 'E_JSON' ('number not finite: ' + $raw)) }
    return $num
}

# Read-CardJsonLiteral：匹配 true/false/null 字面量并返回对应值；匹配失败抛 E_JSON
function Read-CardJsonLiteral {
    param([hashtable]$State)
    Skip-CardJsonWs $State
    $t = [string]$State.Text
    foreach ($item in @(@('true', $true), @('false', $false), @('null', $null))) {
        $lit = [string]$item[0]
        if ($State.Pos + $lit.Length -le $t.Length -and $t.Substring($State.Pos, $lit.Length) -ceq $lit) {
            $State.Pos += $lit.Length
            return $item[1]
        }
    }
    throw (New-CardError 3 'E_JSON' 'invalid literal')
}

# Read-CardJsonObject：解析对象到 Ordinal 比较的 Dictionary，拒绝重复键与结尾多余逗号
function Read-CardJsonObject {
    param([hashtable]$State)
    $t = [string]$State.Text
    $State.Pos++
    $dict = [System.Collections.Generic.Dictionary[string, object]]::new([System.StringComparer]::Ordinal)
    Skip-CardJsonWs $State
    if ($State.Pos -lt $t.Length -and $t[$State.Pos] -eq '}') { $State.Pos++; return ,$dict }
    while ($true) {
        Skip-CardJsonWs $State
        if ($State.Pos -ge $t.Length -or $t[$State.Pos] -ne '"') { throw (New-CardError 3 'E_JSON' 'expected object key') }
        $key = Read-CardJsonString $State
        if ($dict.ContainsKey($key)) { throw (New-CardError 3 'E_JSON' ('duplicate JSON key: ' + $key)) }
        Skip-CardJsonWs $State
        if ($State.Pos -ge $t.Length -or $t[$State.Pos] -ne ':') { throw (New-CardError 3 'E_JSON' 'expected colon after key') }
        $State.Pos++
        $val = Read-CardJsonValue $State
        $dict.Add($key, $val)
        Skip-CardJsonWs $State
        if ($State.Pos -ge $t.Length) { throw (New-CardError 3 'E_JSON' 'unterminated object') }
        $sep = $t[$State.Pos]
        if ($sep -eq ',') { $State.Pos++; continue }
        if ($sep -eq '}') { $State.Pos++; break }
        throw (New-CardError 3 'E_JSON' 'expected comma or closing brace')
    }
    return ,$dict
}

# Read-CardJsonArray：解析数组到 List[object]；空数组、嵌套值与尾逗号均按 RFC 8259 处理
function Read-CardJsonArray {
    param([hashtable]$State)
    $t = [string]$State.Text
    $State.Pos++
    $list = [System.Collections.Generic.List[object]]::new()
    Skip-CardJsonWs $State
    if ($State.Pos -lt $t.Length -and $t[$State.Pos] -eq ']') { $State.Pos++; return ,$list }
    while ($true) {
        $val = Read-CardJsonValue $State
        $list.Add($val)
        Skip-CardJsonWs $State
        if ($State.Pos -ge $t.Length) { throw (New-CardError 3 'E_JSON' 'unterminated array') }
        $sep = $t[$State.Pos]
        if ($sep -eq ',') { $State.Pos++; continue }
        if ($sep -eq ']') { $State.Pos++; break }
        throw (New-CardError 3 'E_JSON' 'expected comma or closing bracket')
    }
    return ,$list
}

# Read-CardJsonValue：递归入口，按首字符分派对象/数组/字符串/字面量/数字，嵌套深度上限 64 防栈耗尽
function Read-CardJsonValue {
    param([hashtable]$State)
    $State.Depth++
    try {
        if ($State.Depth -gt 64) { throw (New-CardError 3 'E_JSON' 'JSON nesting exceeds 64') }
        Skip-CardJsonWs $State
        $t = [string]$State.Text
        if ($State.Pos -ge $t.Length) { throw (New-CardError 3 'E_JSON' 'unexpected end of JSON') }
        $ch = $t[$State.Pos]
        if ($ch -eq '{') { return (Read-CardJsonObject $State) }
        if ($ch -eq '[') { return (Read-CardJsonArray $State) }
        if ($ch -eq '"') { return (Read-CardJsonString $State) }
        if ($ch -eq 't' -or $ch -eq 'f' -or $ch -eq 'n') { return (Read-CardJsonLiteral $State) }
        return (Read-CardJsonNumber $State)
    } finally {
        # 无论成功或抛错都回退深度计数，保持状态一致
        $State.Depth--
    }
}
```

条件：见卡头前提；本段为纯内存递归解析，嵌套上限 64 层防栈耗尽；重复键、尾随逗号、非法数字或未闭合容器均抛 `E_JSON(3)`，不读写文件。

检测/噪声：无独立系统行为，随主流程（配置 JSON 解析）触发；错误消息只含键名或语法原因，不打印配置原文。

### 5. 顶层对象校验、配置字节解码与文件读取

本段实现配置入口：`ConvertFrom-CardJsonText` 要求顶层为对象且解析后无尾随内容；`ConvertFrom-CardConfigBytes` 拒绝空文件、UTF-8 BOM、非法 UTF-8（严格解码）与纯空白；`Read-CardConfigJson` 按显式/默认区分文件缺失（显式缺失 `E_ARG`，默认缺失记 `CSKF` 配置路径的 `config.missing` WARN 并返回 `$null`；目录按缺失或 `E_ARG`；权限拒绝 `E_PERM`；超过 1 MiB 归 `E_JSON`），读取后交由字节解码。所有 JSON 语法/编码错误统一抛 `CardError(3,'E_JSON')`。

```powershell
# LNK快捷方式生成.ps1 第 5/13 段：顶层对象校验、配置字节解码与文件读取
# ConvertFrom-CardJsonText：解析整段 JSON 文本，要求顶层为对象且解析后无尾随内容；返回 Dictionary
function ConvertFrom-CardJsonText {
    param([string]$Text)
    $state = @{ Text = $Text; Pos = 0; Depth = 0 }
    Skip-CardJsonWs $state
    if ($state.Pos -ge $Text.Length) { throw (New-CardError 3 'E_JSON' 'empty JSON text') }
    $obj = Read-CardJsonValue $state
    Skip-CardJsonWs $state
    if ($state.Pos -ne $Text.Length) { throw (New-CardError 3 'E_JSON' 'trailing content after JSON value') }
    if ($obj -isnot [System.Collections.Generic.Dictionary[string, object]]) {
        throw (New-CardError 3 'E_JSON' 'top-level JSON value must be an object')
    }
    return ,$obj
}

# ConvertFrom-CardConfigBytes：拒绝空文件、UTF-8 BOM、非法 UTF-8（严格解码），再走严格 JSON 解析
function ConvertFrom-CardConfigBytes {
    param([byte[]]$Bytes)
    if ($null -eq $Bytes -or $Bytes.Length -eq 0) { throw (New-CardError 3 'E_JSON' 'config file is empty') }
    # D02 要求 JSON 无 BOM，EF BB BF 开头直接拒绝并归 E_JSON
    if ($Bytes.Length -ge 3 -and $Bytes[0] -eq 0xEF -and $Bytes[1] -eq 0xBB -and $Bytes[2] -eq 0xBF) {
        throw (New-CardError 3 'E_JSON' 'config file contains UTF-8 BOM')
    }
    # throwOnInvalidBytes=true：非法 UTF-8 序列在解码阶段即失败，不静默替换字符
    $enc = [System.Text.UTF8Encoding]::new($false, $true)
    try { $text = $enc.GetString($Bytes) } catch { throw (New-CardError 3 'E_JSON' 'config file is not valid UTF-8') }
    if ([string]::IsNullOrWhiteSpace($text)) { throw (New-CardError 3 'E_JSON' 'config file contains only whitespace') }
    return (ConvertFrom-CardJsonText -Text $text)
}

# Read-CardConfigJson：按显式/默认路径读取配置；返回 Dictionary 或 $null（默认缺失）。失败按原因分到 E_ARG/E_PERM/E_JSON/E_INTERNAL
function Read-CardConfigJson {
    param([string]$Path, [bool]$Explicit)
    # 目录路径：显式指定按参数错误；默认路径按缺失跳过
    if ([System.IO.Directory]::Exists($Path)) {
        if ($Explicit) { throw (New-CardError 1 'E_ARG' 'config path is a directory') }
        return $null
    }
    if (-not [System.IO.File]::Exists($Path)) {
        if ($Explicit) { throw (New-CardError 1 'E_ARG' ('explicit config not found: ' + $Path)) }
        Write-CardLog -Level WARN -Event 'config.missing' -Rc 0 -Msg 'default config missing; skipped JSON layer'
        return $null
    }
    $stream = $null
    $ms = $null
    try {
        # 只读共享打开，允许其他进程同时读取；不含写或删除共享
        $stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
        $ms = [System.IO.MemoryStream]::new()
        $buf = New-Object byte[] 8192
        while ($true) {
            $n = $stream.Read($buf, 0, $buf.Length)
            if ($n -le 0) { break }
            # 边读边计上限，超过 1 MiB 立即拒绝，不继续占用内存
            if ($ms.Length + $n -gt $script:MaxConfigBytes) { throw (New-CardError 3 'E_JSON' 'config file exceeds 1 MiB') }
            $ms.Write($buf, 0, $n)
        }
        $bytes = $ms.ToArray()
    } catch [CardError] {
        throw
    } catch {
        # 剥开 PowerShell 包装异常后分类：拒绝访问归 E_PERM(4)，其余 I/O 失败归 E_INTERNAL(2)
        $inner = Get-InnerException $_
        if ($inner -is [System.UnauthorizedAccessException] -or $inner -is [System.Security.SecurityException]) {
            throw (New-CardError 4 'E_PERM' 'config file read denied')
        }
        throw (New-CardError 2 'E_INTERNAL' ('config read failed: ' + $inner.GetType().Name))
    } finally {
        # 统一释放文件流与内存流，避免异常路径泄漏句柄
        if ($null -ne $stream) { $stream.Dispose() }
        if ($null -ne $ms) { $ms.Dispose() }
    }
    return (ConvertFrom-CardConfigBytes -Bytes $bytes)
}
```

条件：见卡头前提；配置读取只打开单个 JSON 文件，默认路径不存在时跳过文件层并记 WARN；测试路径只用临时文件或不存在的示例名，不修改文件内容。

检测/噪声：读取配置会在主机文件审计中留下对 `cskf.json` 的只读打开记录（若启用 Sysmon 11 或文件审计）；解析过程为纯内存操作，不产生网络、COM 或进程事件，错误消息只含 JSON 异常原因与键名，不打印配置全文。

### 6. 四层配置合并、路径与字段校验

本段实现 D02 的四层配置注入：`Get-CardEnvValue` 读取 `CSKF_<字段大写>`（空值视为未设置），`Merge-CardField` 按「命令行 > 环境变量 > JSON 字段 > 默认值」合并并校验类型（`icon_index` 在 JSON 中必须为整数文本 `CardJsonNumber`，在环境变量中解析失败归 `E_VERIFY`，在命令行中解析失败归 `E_ARG`）；`Test-CardSafePath` 与 `Test-CardConfigValues` 校验 `<LNK_PATH>`、`<TARGET_EXE>`、`<WORKDIR>`、`<ICON_SOURCE>`、`<ARGS>`、`<DESC>`、`<ICON_INDEX>` 与 `<LOG_LEVEL>`，拒绝 UNC、`..` 段、ADS、通配符、换行与 URL scheme，错误统一 `E_ARG`；`Get-CardRuntimeConfig` 返回运行配置并记录 `config.loaded` 与未知字段 WARN。

```powershell
# LNK快捷方式生成.ps1 第 6/13 段：四层配置合并、路径与字段校验
# Get-CardEnvValue：读取 CSKF_<FIELD> 环境变量，空串视为未设置返回 $null；EnvMap 仅用于自检注入
function Get-CardEnvValue {
    param([string]$FieldName, [hashtable]$EnvMap = $null)
    $key = 'CSKF_' + $FieldName.ToUpperInvariant()
    if ($null -ne $EnvMap) {
        if ($EnvMap.ContainsKey($key) -and -not [string]::IsNullOrEmpty([string]$EnvMap[$key])) { return [string]$EnvMap[$key] }
        return $null
    }
    $value = [Environment]::GetEnvironmentVariable($key)
    if ([string]::IsNullOrEmpty($value)) { return $null }
    return $value
}

# ConvertTo-CardInt32：按十进制解析整数；解析失败按调用层决定退出码（命令行 E_ARG=1、环境变量 E_VERIFY=3）
function ConvertTo-CardInt32 {
    param([string]$Text, [string]$Source, [int]$ExitCode, [string]$Short)
    $n = 0
    if (-not [int]::TryParse($Text, [System.Globalization.NumberStyles]::Integer, [System.Globalization.CultureInfo]::InvariantCulture, [ref]$n)) {
        throw (New-CardError $ExitCode $Short ("icon_index is not a decimal integer in {0}" -f $Source))
    }
    return $n
}

# Merge-CardField：按 D02 优先级取单个字段；CLI 为字符串覆盖，JSON 数字字段须为整数 Raw，类型不符抛 E_VERIFY(3)
function Merge-CardField {
    param([string]$FieldName, [hashtable]$CliValues, $JsonObj, [hashtable]$DefaultObj, [hashtable]$EnvMap = $null)
    $isIntField = ($FieldName -eq 'icon_index')
    # 第一层：命令行覆盖优先；数字字段解析失败归 E_ARG
    if ($CliValues.ContainsKey($FieldName)) {
        $raw = [string]$CliValues[$FieldName]
        if ($isIntField) { return (ConvertTo-CardInt32 -Text $raw -Source 'cli' -ExitCode 1 -Short 'E_ARG') }
        return $raw
    }
    # 第二层：非空环境变量；数字字段解析失败归 E_VERIFY
    $envVal = Get-CardEnvValue -FieldName $FieldName -EnvMap $EnvMap
    if ($null -ne $envVal) {
        if ($isIntField) { return (ConvertTo-CardInt32 -Text $envVal -Source 'env' -ExitCode 3 -Short 'E_VERIFY') }
        return $envVal
    }
    # 第三层：JSON 字段；字符串字段只接受 JSON 字符串，数字字段只接受整数词法的 CardJsonNumber
    if ($null -ne $JsonObj -and $JsonObj.ContainsKey($FieldName)) {
        $val = $JsonObj[$FieldName]
        if ($isIntField) {
            if ($val -isnot [CardJsonNumber]) { throw (New-CardError 3 'E_VERIFY' 'config field icon_index must be a JSON integer') }
            if ($val.Raw -notmatch '^-?(0|[1-9][0-9]*)$') { throw (New-CardError 3 'E_VERIFY' 'config field icon_index must be an integer literal') }
            $n = 0
            if (-not [int]::TryParse($val.Raw, [ref]$n)) { throw (New-CardError 3 'E_VERIFY' 'config field icon_index out of int range') }
            return $n
        }
        if ($val -isnot [string]) { throw (New-CardError 3 'E_VERIFY' ("config field {0} must be a string" -f $FieldName)) }
        return $val
    }
    # 第四层：隔离靶场默认值
    return $DefaultObj[$FieldName]
}

# Test-CardSafePath：校验路径为本地盘符绝对路径或受限相对路径，拒绝 UNC、.. 段、ADS、通配符、控制字符与超长
function Test-CardSafePath {
    param([string]$Path, [bool]$AllowRelative, [string]$FieldName)
    if ([string]::IsNullOrEmpty($Path)) { throw (New-CardError 1 'E_ARG' ($FieldName + ' is empty')) }
    if ($Path.Length -gt 260) { throw (New-CardError 1 'E_ARG' ($FieldName + ' exceeds 260 characters')) }
    if ($Path.IndexOfAny([char[]]@("`r", "`n", [char]0)) -ge 0) { throw (New-CardError 1 'E_ARG' ($FieldName + ' contains control characters')) }
    $p = $Path.Replace('/', '\')
    # 拒绝 UNC（\\server\share）与设备路径（\\.\），仅允许本地盘符或相对路径
    if ($p.StartsWith('\\')) { throw (New-CardError 1 'E_ARG' ($FieldName + ' must not be a UNC or device path')) }
    # 拒绝任何 .. 路径段，防止相对路径越出当前工作目录
    if ($p -match '(^|\\)\.\.(\\|$)') { throw (New-CardError 1 'E_ARG' ($FieldName + ' must not contain .. segments')) }
    $absolute = ($p -match '^[A-Za-z]:\\')
    if (-not $absolute -and -not $AllowRelative) { throw (New-CardError 1 'E_ARG' ($FieldName + ' must be an absolute local drive path')) }
    # 冒号只允许出现在盘符位置（下标 1）；其他位置视为 NTFS 备用数据流或非法字符
    $colon = $p.IndexOf(':')
    if ($colon -ge 0 -and $colon -ne 1) { throw (New-CardError 1 'E_ARG' ($FieldName + ' must not contain ADS or extra colon')) }
    if (-not $absolute -and $colon -ge 0) { throw (New-CardError 1 'E_ARG' ($FieldName + ' relative path must not contain colon')) }
    if ($p -match '[*?"<>|]') { throw (New-CardError 1 'E_ARG' ($FieldName + ' contains invalid path character')) }
    return $p
}

# Test-CardConfigValues：校验全部字段约束并回写规范化路径；失败抛 E_ARG(1)，不检查目标/工作目录是否存在
function Test-CardConfigValues {
    param([hashtable]$Config)
    # LNK_PATH：允许相对路径，必须以 .lnk 结尾
    $lnk = Test-CardSafePath -Path ([string]$Config['lnk_path']) -AllowRelative $true -FieldName 'lnk_path'
    if (-not $lnk.ToLowerInvariant().EndsWith('.lnk')) { throw (New-CardError 1 'E_ARG' 'lnk_path must end with .lnk') }
    # TARGET_EXE：本地绝对路径且以 .exe 结尾；不要求文件存在（缺失交由生成前预检记 WARN）
    $target = Test-CardSafePath -Path ([string]$Config['target_exe']) -AllowRelative $false -FieldName 'target_exe'
    if (-not $target.ToLowerInvariant().EndsWith('.exe')) { throw (New-CardError 1 'E_ARG' 'target_exe must end with .exe') }
    # WORKDIR：本地绝对目录路径；是否存在不在此处判断
    $workdir = Test-CardSafePath -Path ([string]$Config['workdir']) -AllowRelative $false -FieldName 'workdir'
    # ARGS：单行 ≤1024 字符，拒绝换行/NUL 与 URL scheme，确保示例只面向本地测试
    $argText = [string]$Config['args']
    if ($argText.Length -gt 1024) { throw (New-CardError 1 'E_ARG' 'args exceeds 1024 characters') }
    if ($argText.IndexOfAny([char[]]@("`r", "`n", [char]0)) -ge 0) { throw (New-CardError 1 'E_ARG' 'args must be a single line') }
    if ($argText -match '[A-Za-z][A-Za-z0-9+.-]*://') { throw (New-CardError 1 'E_ARG' 'args must not contain a URL scheme in lab examples') }
    # ICON_SOURCE：空串表示回退默认图标；非空须为本地绝对路径且后缀为 ico/dll/exe
    $icon = [string]$Config['icon_source']
    if ($icon.Length -gt 0) {
        $icon = Test-CardSafePath -Path $icon -AllowRelative $false -FieldName 'icon_source'
        $lowerIcon = $icon.ToLowerInvariant()
        if (-not ($lowerIcon.EndsWith('.ico') -or $lowerIcon.EndsWith('.dll') -or $lowerIcon.EndsWith('.exe'))) {
            throw (New-CardError 1 'E_ARG' 'icon_source must end with .ico, .dll or .exe')
        }
    }
    # ICON_INDEX：0-255；越出图标资源实际数量由 Resolve-EffectiveIcon 在生成前处理
    $idx = [int]$Config['icon_index']
    if ($idx -lt 0 -or $idx -gt 255) { throw (New-CardError 1 'E_ARG' 'icon_index out of range 0..255') }
    # DESC：对应 NAME_STRING，1-260 字符单行，避免写入控制字符破坏日志与显示
    $desc = [string]$Config['desc']
    if ($desc.Length -lt 1 -or $desc.Length -gt 260) { throw (New-CardError 1 'E_ARG' 'desc length must be 1..260') }
    if ($desc.IndexOfAny([char[]]@("`r", "`n", [char]0)) -ge 0) { throw (New-CardError 1 'E_ARG' 'desc must be a single line') }
    if (-not $script:LogLevels.ContainsKey([string]$Config['log_level'])) {
        throw (New-CardError 1 'E_ARG' 'log_level must be DEBUG/INFO/WARN/ERROR')
    }
    # 校验通过后回写规范化后的路径，后续步骤统一使用反斜杠形式
    $Config['lnk_path'] = $lnk
    $Config['target_exe'] = $target
    $Config['workdir'] = $workdir
    $Config['icon_source'] = $icon
}

# Get-CardRuntimeConfig：确定配置路径、读取 JSON、四层合并、校验，设置日志阈值并输出配置摘要与未知字段 WARN
function Get-CardRuntimeConfig {
    param([hashtable]$Cli)
    # 配置路径优先级：命令行 --config > CSKF_CONFIG > 默认 ./cskf.json
    $cfgPath = $script:DefaultConfigPath
    $explicit = $false
    if ($Cli.ExplicitConfig) {
        $cfgPath = $Cli.ConfigPath; $explicit = $true
    } else {
        $envPath = [Environment]::GetEnvironmentVariable('CSKF_CONFIG')
        if (-not [string]::IsNullOrEmpty($envPath)) { $cfgPath = $envPath; $explicit = $true }
    }
    $jsonObj = Read-CardConfigJson -Path $cfgPath -Explicit $explicit
    # 逐字段合并四层取值；每次调用只处理一个字段，保持合并顺序可核对
    $cfg = @{}
    foreach ($field in $script:KnownConfigFields) {
        $cfg[$field] = Merge-CardField -FieldName $field -CliValues $Cli.Values -JsonObj $jsonObj -DefaultObj $script:DefaultConfig
    }
    Test-CardConfigValues -Config $cfg
    # 校验通过后才提升日志阈值，避免错误配置下的 WARN 被截断；fatal 仍在 main 输出
    $script:LogThreshold = $script:LogLevels[$cfg['log_level']]
    if ($null -ne $jsonObj) {
        foreach ($key in $jsonObj.Keys) {
            # 未知字段只记字段名，不打印值，防止把误放的敏感信息写进日志
            if ($script:KnownConfigFields -notcontains $key) {
                Write-CardLog -Level WARN -Event 'config.unknown_field' -Rc 0 -Msg ('unknown config field ignored: ' + $key)
            }
        }
    }
    $cfg['config_path'] = $cfgPath
    $cfg['config_loaded'] = ($null -ne $jsonObj)
    $cfg['json_obj'] = $jsonObj
    # 摘要只记录长度与路径，不输出 args 原文与完整命令行，便于日志脱敏
    $summary = 'config loaded: lnk_path={0} target_exe={1} args_len={2} workdir={3} icon_source={4} icon_index={5} desc_len={6} log_level={7} json_loaded={8}' -f `
        $cfg['lnk_path'], $cfg['target_exe'], ([string]$cfg['args']).Length, $cfg['workdir'],
        $cfg['icon_source'], $cfg['icon_index'], ([string]$cfg['desc']).Length, $cfg['log_level'], ([string]$cfg['config_loaded']).ToLowerInvariant()
    Write-CardLog -Level INFO -Event 'config.loaded' -Rc 0 -Msg $summary
    return $cfg
}
```

条件：见卡头前提；本段只读取环境变量与内存配置，不修改全局环境变量、不写配置文件；`CSKF_*` 测试值只写在单次命令或自检注入字典中。

检测/噪声：配置加载阶段读取单个 JSON 并写 `stderr` JSON Lines（`config.loaded`、可选 WARN）；`args` 仅记长度；纯本地操作，不创建 COM、不写 `.lnk`、不产生网络事件。

### 7. 目标预检、图标回退策略与 WScript.Shell COM 生成

本段实现生成动作的前置判定与 COM 写入：`Resolve-CardFullPath` 把相对 `<LNK_PATH>` 解析为当前工作目录下的绝对路径；`Resolve-EffectiveIcon` 是纯函数，按“来源是否存在、图标数量、索引是否在范围内”决定写入 `<ICON_SOURCE>,<索引>` 还是回退 `<TARGET_EXE>,0`（或空串），供生成与自检共用；`Get-CardIconProbe` 在来源存在时通过 `Add-Type` 编译最小 C# 包装调用 `ExtractIconExW(path, -1, ...)` 取得图标总数，离线自检不调用它；`New-LabShortcut` 检查覆盖策略、按需创建父目录，然后创建 `WScript.Shell` COM、依次设置 `TargetPath`、`Arguments`、`WorkingDirectory`、`IconLocation`、`WindowStyle=7`、`Description` 并 `Save()`，异常按权限与内部错误分类，`finally` 释放 COM 对象。

```powershell
# LNK快捷方式生成.ps1 第 7/13 段：目标预检、图标回退策略与 WScript.Shell COM 生成
# Resolve-CardFullPath：相对路径基于当前工作目录解析为绝对路径；失败归 E_ARG(1)
function Resolve-CardFullPath {
    param([string]$Path)
    $p = $Path.Replace('/', '\')
    if ($p -notmatch '^[A-Za-z]:\\') {
        $base = [System.IO.Directory]::GetCurrentDirectory()
        $p = [System.IO.Path]::Combine($base, $p)
    }
    try { return [System.IO.Path]::GetFullPath($p) } catch { throw (New-CardError 1 'E_ARG' 'lnk_path cannot be resolved') }
}

# Resolve-EffectiveIcon：纯函数图标回退策略；输入来源路径、索引、目标路径及来源存在/图标数量，返回 Location/Fallback/Reason。
# 规则：来源非空且存在、图标数 > 0、0 <= 索引 < 图标数时保留 "<来源>,<索引>"；否则回退 "<目标>,0"，目标为空则返回空串。
function Resolve-EffectiveIcon {
    param([string]$Source, [int]$Index, [string]$TargetExe, [bool]$SourceExists, [int]$IconCount)
    # 空来源直接视为未配置图标，走默认图标回退
    if ([string]::IsNullOrEmpty($Source)) {
        $fallback = ''
        if (-not [string]::IsNullOrEmpty($TargetExe)) { $fallback = $TargetExe + ',0' }
        return @{ Location = $fallback; Fallback = $true; Reason = 'source-empty' }
    }
    # 来源不存在时不调用图标数量判定，原因记为 source-missing
    if (-not $SourceExists) {
        $fallback = ''
        if (-not [string]::IsNullOrEmpty($TargetExe)) { $fallback = $TargetExe + ',0' }
        return @{ Location = $fallback; Fallback = $true; Reason = 'source-missing' }
    }
    # 来源存在但无图标资源（ExtractIconExW 返回 0）时回退
    if ($IconCount -le 0) {
        $fallback = ''
        if (-not [string]::IsNullOrEmpty($TargetExe)) { $fallback = $TargetExe + ',0' }
        return @{ Location = $fallback; Fallback = $true; Reason = 'no-icons' }
    }
    # 索引越界（含负值）时回退默认图标，LNK 仍保留 HasIconLocation 与回退后的值
    if ($Index -lt 0 -or $Index -ge $IconCount) {
        $fallback = ''
        if (-not [string]::IsNullOrEmpty($TargetExe)) { $fallback = $TargetExe + ',0' }
        return @{ Location = $fallback; Fallback = $true; Reason = 'index-out-of-range' }
    }
    # 有效组合：图标路径与索引以逗号连接，对齐 IconLocation 文本格式
    return @{ Location = ($Source + ',' + [string]$Index); Fallback = $false; Reason = 'ok' }
}

# Get-CardIconProbe：探测图标来源是否存在及图标总数；仅真实来源存在时才通过 Add-Type 编译 ExtractIconExW 包装
# 失败分支：Add-Type 编译或 P/Invoke 失败时返回 Count=0（后续按 no-icons 回退，不中断生成）
function Get-CardIconProbe {
    param([string]$Source)
    if ([string]::IsNullOrEmpty($Source) -or -not [System.IO.File]::Exists($Source)) {
        return @{ Exists = $false; Count = 0 }
    }
    try {
        # 类型只在首次真实探测时编译，离线 --selftest 不触发 Add-Type 与 csc 调用
        if ($null -eq ('CskfIconProbe' -as [type])) {
            Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class CskfIconProbe {
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern uint ExtractIconExW(string lpszFile, int nIconIndex,
        IntPtr[] phiconLarge, IntPtr[] phiconSmall, uint nIcons);
    public static int CountIcons(string path) {
        uint n = ExtractIconExW(path, -1, null, null, 0);
        return n > (uint)int.MaxValue ? int.MaxValue : (int)n;
    }
}
'@
        }
        # nIconIndex=-1 返回图标总数；只计数不保留 HICON 句柄，无需 DestroyIcon
        $count = [CskfIconProbe]::CountIcons($Source)
        return @{ Exists = $true; Count = [int]$count }
    } catch {
        return @{ Exists = $true; Count = 0 }
    }
}

# New-LabShortcut：用 WScript.Shell COM 生成快捷方式；输出 Overwritten/CreatedParent/Parent 哈希表。
# 失败分支：已存在且无 --force 抛 E_ARG；父目录创建与 Save 被拒抛 E_PERM(4)；COM 不可用或其他错误抛 E_INTERNAL(2)。
function New-LabShortcut {
    param([hashtable]$Config, [string]$EffectiveIcon, [string]$FullLnkPath, [bool]$Force)
    $overwritten = $false
    # 目标路径为目录时拒绝，避免 CreateShortcut/Save 给出含糊错误
    if ([System.IO.Directory]::Exists($FullLnkPath)) { throw (New-CardError 1 'E_ARG' 'lnk_path is an existing directory') }
    # 默认不覆盖已有文件，只有 --force 才替换并记录 overwritten=true
    if ([System.IO.File]::Exists($FullLnkPath)) {
        if (-not $Force) { throw (New-CardError 1 'E_ARG' 'lnk_path exists; use --force to overwrite') }
        $overwritten = $true
    }
    $parent = [System.IO.Path]::GetDirectoryName($FullLnkPath)
    $createdParent = $false
    # 父目录不存在时按需创建；失败按权限与其他 I/O 错误分类
    if (-not [string]::IsNullOrEmpty($parent) -and -not [System.IO.Directory]::Exists($parent)) {
        try {
            [void][System.IO.Directory]::CreateDirectory($parent)
            $createdParent = $true
        } catch {
            $inner = Get-InnerException $_
            if ($inner -is [System.UnauthorizedAccessException] -or $inner -is [System.Security.SecurityException]) {
                throw (New-CardError 4 'E_PERM' 'cannot create lnk parent directory')
            }
            throw (New-CardError 2 'E_INTERNAL' ('cannot create lnk parent directory: ' + $inner.GetType().Name))
        }
        Write-CardLog -Level INFO -Event 'dir.created' -Rc 0 -Msg ('parent directory created: ' + $parent)
    }
    $ws = $null
    $shortcut = $null
    try {
        # 创建 WScript.Shell COM；不可用通常是注册/受限会话问题，归内部错误
        try {
            $ws = New-Object -ComObject WScript.Shell
        } catch {
            $inner = Get-InnerException $_
            throw (New-CardError 2 'E_INTERNAL' ('WScript.Shell COM unavailable: ' + $inner.GetType().Name))
        }
        # 与需求调用链逐项对应：CreateShortcut -> TargetPath/Arguments/WorkingDirectory/IconLocation/WindowStyle/Description -> Save
        $shortcut = $ws.CreateShortcut($FullLnkPath)
        $shortcut.TargetPath = [string]$Config['target_exe']
        $shortcut.Arguments = [string]$Config['args']
        $shortcut.WorkingDirectory = [string]$Config['workdir']
        # 空图标表示省略 IconLocation，由 Shell 使用目标默认图标；非空时写入 "来源,索引" 或回退 "<目标>,0"
        if (-not [string]::IsNullOrEmpty($EffectiveIcon)) { $shortcut.IconLocation = $EffectiveIcon }
        # 固定最小化且不激活（SW_SHOWMINNOACTIVE=7），不是 SW_HIDE=0
        $shortcut.WindowStyle = $script:ShowCmdMinNoActive
        $shortcut.Description = [string]$Config['desc']
        # Save 把对象序列化到磁盘，覆盖同名文件；目标不存在时仍会成功写入
        $shortcut.Save()
    } catch [CardError] {
        throw
    } catch {
        $inner = Get-InnerException $_
        # 权限被拒：托管 UnauthorizedAccessException/SecurityException，或 COM 的 E_ACCESSDENIED (0x80070005)
        $isPerm = ($inner -is [System.UnauthorizedAccessException]) -or ($inner -is [System.Security.SecurityException])
        if ($inner -is [System.Runtime.InteropServices.COMException] -and $inner.HResult -eq -2147024891) { $isPerm = $true }
        # 如果父目录是本次创建的且仍为空，回滚删除，避免失败后留下空目录
        if ($createdParent -and [System.IO.Directory]::Exists($parent)) {
            try {
                $entries = [System.IO.Directory]::GetFileSystemEntries($parent)
                if ($entries.Count -eq 0) { [System.IO.Directory]::Delete($parent) }
            } catch {
                # 回滚空目录失败不覆盖原始 Save 错误
            }
        }
        if ($isPerm) { throw (New-CardError 4 'E_PERM' ('shortcut save denied: ' + $inner.Message)) }
        throw (New-CardError 2 'E_INTERNAL' ('shortcut save failed: ' + $inner.Message))
    } finally {
        # 先释放快捷方式对象，再释放 WScript.Shell 对象；任一释放失败忽略，不改变主流程结果与退出码
        if ($null -ne $shortcut) {
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($shortcut) } catch { }
        }
        if ($null -ne $ws) {
            try { [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($ws) } catch { }
        }
    }
    return @{ Overwritten = $overwritten; CreatedParent = $createdParent; Parent = $parent }
}
```

条件：见卡头前提；`New-LabShortcut` 仅在已授权隔离靶场对自建路径调用，默认输出到工作目录下 `.\out\cskf-lab.lnk`；目标与图标仅使用系统自带测试文件或自建文件；`Get-CardIconProbe` 首次调用会触发 `Add-Type` 内存编译 C#，仅 Windows PowerShell 5.1/PowerShell 7.4+ 可用。

检测/噪声：`New-LabShortcut` 由 `powershell.exe` 发起 `CreateShortcut`/`Save()`，会在磁盘产生文件写入（Sysmon 11 `FileCreate`，`TargetFilename` 以 `.lnk` 结尾；若创建父目录还有 `DirectoryCreate`），可能伴随 PowerShell ScriptBlock 日志（4104）中 `New-Object -ComObject WScript.Shell` 与 `CreateShortcut` 文本；COM 进程内激活不创建新进程；`Get-CardIconProbe` 只读访问图标文件并调用 `ExtractIconExW`，不写文件。

### 8. Shell Link 字节读取辅助、文件头与 LinkTargetIDList 解析

本段建立解析器的底层原语与头部解析：`Assert-CardRange` 在任何越界读取前抛 `E_VERIFY`；`Read-CardU16`/`Read-CardU32`/`Read-CardI32`/`Read-CardU64` 按小端读取定长整数；`Read-CardAsciiZ` 与 `Read-CardUtf16Z` 在给定块界限内读取以 NUL 结尾的 ANSI/UTF-16LE 字符串；`ConvertFrom-CardFileTime` 把 FILETIME 转为 UTC 字符串；`Read-CardShellLinkHeader` 校验 `HeaderSize=0x4C`、16 字节 CLSID、解析 `LinkFlags` 位图与偏移 20–75 的字段；`Read-CardIdList` 按 `IDListSize` 边界遍历 ItemID 并确认结尾 2 字节 0 项。

```powershell
# LNK快捷方式生成.ps1 第 8/13 段：字节读取辅助、ShellLinkHeader 与 LinkTargetIDList 解析
# Assert-CardRange：确保 [Offset, Offset+Count) 完整落在字节数组内，越界即抛 E_VERIFY(3)，避免越界读
function Assert-CardRange {
    param([byte[]]$Bytes, [long]$Offset, [long]$Count, [string]$What)
    if ($Offset -lt 0 -or $Count -lt 0 -or ($Offset + $Count) -gt $Bytes.Length) {
        throw (New-CardError 3 'E_VERIFY' ('truncated LNK structure at ' + $What))
    }
}

# Read-CardU16：读取 2 字节小端无符号整数，供 IDListSize/ItemIDSize/StringData 字符计数使用
function Read-CardU16 {
    param([byte[]]$Bytes, [int]$Offset)
    Assert-CardRange $Bytes $Offset 2 'u16'
    return ([int]$Bytes[$Offset] -bor ([int]$Bytes[$Offset + 1] -shl 8))
}

# Read-CardU32：读取 4 字节小端无符号整数，供 HeaderSize/LinkFlags/LinkInfo 大小与偏移使用
function Read-CardU32 {
    param([byte[]]$Bytes, [int]$Offset)
    Assert-CardRange $Bytes $Offset 4 'u32'
    return [BitConverter]::ToUInt32($Bytes, $Offset)
}

# Read-CardI32：读取 4 字节小端有符号整数，供 IconIndex（允许 -1 等负值）与 ShowCommand 使用
function Read-CardI32 {
    param([byte[]]$Bytes, [int]$Offset)
    Assert-CardRange $Bytes $Offset 4 'i32'
    return [BitConverter]::ToInt32($Bytes, $Offset)
}

# Read-CardU64：读取 8 字节小端无符号整数，供 CreationTime/AccessTime/WriteTime 三个 FILETIME 使用
function Read-CardU64 {
    param([byte[]]$Bytes, [int]$Offset)
    Assert-CardRange $Bytes $Offset 8 'u64'
    return [BitConverter]::ToUInt64($Bytes, $Offset)
}

# Read-CardAsciiZ：在 [Start, Limit) 内读取以 0 字节结尾的 ANSI 字符串；找不到终止 NUL 抛 E_VERIFY
function Read-CardAsciiZ {
    param([byte[]]$Bytes, [int]$Start, [int]$Limit, [string]$What)
    if ($Start -lt 0 -or $Start -ge $Limit -or $Limit -gt $Bytes.Length) { throw (New-CardError 3 'E_VERIFY' ('bad ANSI string offset at ' + $What)) }
    $i = $Start
    while ($i -lt $Limit -and $Bytes[$i] -ne 0) { $i++ }
    if ($i -ge $Limit) { throw (New-CardError 3 'E_VERIFY' ('unterminated ANSI string at ' + $What)) }
    if ($i -eq $Start) { return '' }
    $enc = Get-CardAnsiEncoding
    return $enc.GetString($Bytes, $Start, $i - $Start)
}

# Read-CardUtf16Z：在 [Start, Limit) 内按 2 字节步进读取以 0x0000 结尾的 UTF-16LE 字符串；奇数字节或未终止抛 E_VERIFY
function Read-CardUtf16Z {
    param([byte[]]$Bytes, [int]$Start, [int]$Limit, [string]$What)
    if ($Start -lt 0 -or $Start + 1 -ge $Limit -or $Limit -gt $Bytes.Length) { throw (New-CardError 3 'E_VERIFY' ('bad UTF-16 string offset at ' + $What)) }
    $i = $Start
    while ($i + 1 -lt $Limit) {
        if ($Bytes[$i] -eq 0 -and $Bytes[$i + 1] -eq 0) {
            if ($i -eq $Start) { return '' }
            return [System.Text.Encoding]::Unicode.GetString($Bytes, $Start, $i - $Start)
        }
        $i += 2
    }
    throw (New-CardError 3 'E_VERIFY' ('unterminated UTF-16 string at ' + $What))
}

# ConvertFrom-CardFileTime：把 FILETIME（UTC 100ns 计数）转为 RFC 3339 近似格式；0 或非法值返回 $null
function ConvertFrom-CardFileTime {
    param([uint64]$Value)
    if ($Value -eq 0 -or $Value -gt [uint64][long]::MaxValue) { return $null }
    try {
        return [DateTime]::FromFileTimeUtc([long]$Value).ToString('yyyy-MM-ddTHH:mm:ss.fffZ', [System.Globalization.CultureInfo]::InvariantCulture)
    } catch {
        return $null
    }
}

# Read-CardShellLinkHeader：解析 76 字节 ShellLinkHeader；校验 HeaderSize=0x4C 与 16 字节 LinkCLSID，返回字段与标志位表
function Read-CardShellLinkHeader {
    param([byte[]]$Bytes)
    if ($Bytes.Length -lt $script:ShellLinkHeaderSize) { throw (New-CardError 3 'E_VERIFY' 'file shorter than 76-byte ShellLinkHeader') }
    # 偏移 0：HeaderSize 必须为 0x0000004C（磁盘字节 4C 00 00 00）
    $headerSize = [uint32](Read-CardU32 $Bytes 0)
    if ($headerSize -ne 0x4C) { throw (New-CardError 3 'E_VERIFY' ("bad ShellLinkHeader.HeaderSize 0x{0:X8}" -f $headerSize)) }
    # 偏移 4-19：LinkCLSID 逐字节核对，任何偏差说明不是标准 ShellLink 对象
    for ($i = 0; $i -lt 16; $i++) {
        if ($Bytes[4 + $i] -ne $script:ShellLinkClsidBytes[$i]) {
            throw (New-CardError 3 'E_VERIFY' ("bad LinkCLSID at byte offset {0}" -f (4 + $i)))
        }
    }
    # 偏移 20：LinkFlags 按位展开为有序表，并收集已置位名称列表供日志输出
    $flags = [uint32](Read-CardU32 $Bytes 20)
    $flagMap = [ordered]@{}
    $flagNames = [System.Collections.Generic.List[string]]::new()
    foreach ($name in $script:LnkFlagBits.Keys) {
        $mask = [uint32]$script:LnkFlagBits[$name]
        $on = (($flags -band $mask) -ne 0)
        $flagMap[$name] = $on
        if ($on) { $flagNames.Add($name) }
    }
    # 偏移 24 文件属性、28/36/44 三个 FILETIME、52 文件大小、56 图标索引、60 显示命令、64 热键、66/68/72 保留字段
    $attrs = [uint32](Read-CardU32 $Bytes 24)
    $creation = ConvertFrom-CardFileTime -Value (Read-CardU64 $Bytes 28)
    $access = ConvertFrom-CardFileTime -Value (Read-CardU64 $Bytes 36)
    $write = ConvertFrom-CardFileTime -Value (Read-CardU64 $Bytes 44)
    $fileSize = [uint32](Read-CardU32 $Bytes 52)
    $iconIndex = Read-CardI32 $Bytes 56
    $showCmd = Read-CardI32 $Bytes 60
    $hotKey = Read-CardU16 $Bytes 64
    $reserved1 = Read-CardU16 $Bytes 66
    $reserved2 = Read-CardU32 $Bytes 68
    $reserved3 = Read-CardU32 $Bytes 72
    # 保留字段按格式应为 0；非零只记录在结果中，不直接判错以兼容未来扩展
    return @{
        HeaderSize = $headerSize; Clsid = $script:ShellLinkClsid; LinkFlags = $flags
        FlagMap = $flagMap; FlagNames = $flagNames
        FileAttributes = $attrs; CreationTime = $creation; AccessTime = $access; WriteTime = $write
        FileSize = $fileSize; IconIndex = $iconIndex; ShowCommand = $showCmd; HotKey = $hotKey
        Reserved1 = $reserved1; Reserved2 = $reserved2; Reserved3 = $reserved3
        HeaderEnd = $script:ShellLinkHeaderSize
    }
}

# Read-CardIdList：解析 LinkTargetIDList（2 字节大小 + ItemID 序列）；要求项长度不越界并以 2 字节 0 项结束
function Read-CardIdList {
    param([byte[]]$Bytes, [int]$Start)
    Assert-CardRange $Bytes $Start 2 'IDListSize'
    $size = Read-CardU16 $Bytes $Start
    $listStart = $Start + 2
    $listEnd = $listStart + $size
    Assert-CardRange $Bytes $listStart $size 'IDList'
    $pos = $listStart
    $items = 0
    $terminal = $false
    while ($pos -lt $listEnd) {
        Assert-CardRange $Bytes $pos 2 'ItemIDSize'
        $itemSize = Read-CardU16 $Bytes $pos
        # ItemIDSize=0 是 IDList 的终止项，消耗 2 字节后必须正好到达 listEnd
        if ($itemSize -eq 0) { $pos += 2; $terminal = $true; break }
        if ($itemSize -lt 2) { throw (New-CardError 3 'E_VERIFY' 'ItemID size smaller than 2 bytes') }
        if ($pos + $itemSize -gt $listEnd) { throw (New-CardError 3 'E_VERIFY' 'ItemID exceeds IDListSize') }
        $items++
        $pos += $itemSize
    }
    if ($pos -ne $listEnd) { throw (New-CardError 3 'E_VERIFY' 'IDList length mismatch') }
    if (-not $terminal) { throw (New-CardError 3 'E_VERIFY' 'IDList missing terminal zero ItemID') }
    return @{ Size = $size; ItemCount = $items; TerminalSeen = $terminal; EndOffset = $listEnd }
}
```

条件：见卡头前提；本段只做内存字节读取与范围校验，输入来自 `--verify-only`/生成后的 `.lnk` 或自检合成字节；任何越界、截断、错误头长度或 CLSID 立即抛 `E_VERIFY(3)`，不修改文件。

检测/噪声：无独立系统行为，随主流程（`--verify-only` 或生成后核对）触发；纯内存解析，不写文件、不创建进程；错误信息只含偏移与字段名。

### 9. LinkInfo、StringData 与 ExtraData 解析

本段实现 Shell Link 三个可变结构的解析：`Read-CardLinkInfo` 按 `LinkInfoSize` 截取结构，读取 `LinkInfoHeaderSize`、`LinkInfoFlags` 与各偏移，在 `VolumeIDAndLocalBasePath` 位置取 ANSI 或（头大小 ≥0x24 且有 Unicode 偏移时）UTF-16LE 的 `LocalBasePath`，拼接 `CommonPathSuffix` 得到 `TargetPath`；`Read-CardStringData` 严格按 `Name`、`RelativePath`、`WorkingDirectory`、`Arguments`、`IconLocation` 顺序和 `LinkFlags` 取 2 字节字符计数 + 字符串（`IsUnicode` 决定 UTF-16LE 或 ANSI）；`Read-CardExtraBlocks` 遍历 4 字节大小 + 4 字节签名的块直到大小 0 的 TerminalBlock，列出签名对应的块名称并拒绝越界块、块内大小小于 4 或终止块后的尾随字节。解析器不解释 `VolumeID`、网络相对链接与各 ExtraData 块内部负载，只记录块名称。

```powershell
# LNK快捷方式生成.ps1 第 9/13 段：LinkInfo、StringData 与 ExtraData 解析
# Read-CardLinkInfo：解析 LinkInfo 结构；返回 Size/Flags/LocalBasePath/CommonPathSuffix/TargetPath/EndOffset，越界或偏移非法抛 E_VERIFY
function Read-CardLinkInfo {
    param([byte[]]$Bytes, [int]$Start)
    Assert-CardRange $Bytes $Start 4 'LinkInfoSize'
    $size = [int](Read-CardU32 $Bytes $Start)
    # LinkInfoSize 至少容纳 28 字节的 LinkInfoHeader（0x1C），且不得超出文件
    if ($size -lt 0x1C) { throw (New-CardError 3 'E_VERIFY' 'LinkInfoSize smaller than 0x1C') }
    $end = $Start + $size
    Assert-CardRange $Bytes $Start $size 'LinkInfo'
    $headerSize = [int](Read-CardU32 $Bytes ($Start + 4))
    if ($headerSize -lt 0x1C -or $headerSize -gt $size) { throw (New-CardError 3 'E_VERIFY' 'LinkInfoHeaderSize out of range') }
    $liFlags = [uint32](Read-CardU32 $Bytes ($Start + 8))
    $volumeOff = [int](Read-CardU32 $Bytes ($Start + 12))
    $baseOff = [int](Read-CardU32 $Bytes ($Start + 16))
    $networkOff = [int](Read-CardU32 $Bytes ($Start + 20))
    $suffixOff = [int](Read-CardU32 $Bytes ($Start + 24))
    # headerSize >= 0x24 时额外存在 Unicode 本地路径与公共后缀偏移
    $baseUniOff = 0
    $suffixUniOff = 0
    if ($headerSize -ge 0x24) {
        $baseUniOff = [int](Read-CardU32 $Bytes ($Start + 28))
        $suffixUniOff = [int](Read-CardU32 $Bytes ($Start + 32))
    }
    $localBase = ''
    $suffix = ''
    $usedUnicode = $false
    # LinkInfoFlags bit0 = VolumeIDAndLocalBasePath；只有置位时本地路径字段才有效
    if (($liFlags -band 1) -ne 0) {
        # 优先 Unicode 路径（headerSize >= 0x24 且偏移非 0），否则退回 ANSI 本地路径
        if ($baseUniOff -gt 0) {
            if ($baseUniOff -lt $headerSize -or $baseUniOff -ge $size) { throw (New-CardError 3 'E_VERIFY' 'LocalBasePathUnicodeOffset out of range') }
            $localBase = Read-CardUtf16Z $Bytes ($Start + $baseUniOff) $end 'LocalBasePathUnicode'
            $usedUnicode = $true
        } elseif ($baseOff -gt 0) {
            if ($baseOff -lt $headerSize -or $baseOff -ge $size) { throw (New-CardError 3 'E_VERIFY' 'LocalBasePathOffset out of range') }
            $localBase = Read-CardAsciiZ $Bytes ($Start + $baseOff) $end 'LocalBasePath'
        }
        # 公共后缀同样优先 Unicode 偏移，按格式直接与本地路径拼接（不额外补反斜杠）
        if ($suffixUniOff -gt 0) {
            if ($suffixUniOff -lt $headerSize -or $suffixUniOff -ge $size) { throw (New-CardError 3 'E_VERIFY' 'CommonPathSuffixUnicodeOffset out of range') }
            $suffix = Read-CardUtf16Z $Bytes ($Start + $suffixUniOff) $end 'CommonPathSuffixUnicode'
            $usedUnicode = $true
        } elseif ($suffixOff -gt 0) {
            if ($suffixOff -lt $headerSize -or $suffixOff -ge $size) { throw (New-CardError 3 'E_VERIFY' 'CommonPathSuffixOffset out of range') }
            $suffix = Read-CardAsciiZ $Bytes ($Start + $suffixOff) $end 'CommonPathSuffix'
        }
    }
    # 目标路径由 LocalBasePath + CommonPathSuffix 直接拼接；WScript.Shell 通常把完整路径放在前者
    $target = $localBase + $suffix
    return @{
        Size = $size; HeaderSize = $headerSize; Flags = ('0x{0:X8}' -f $liFlags)
        HasLocalBasePath = (($liFlags -band 1) -ne 0)
        HasCommonNetworkRelativeLink = (($liFlags -band 2) -ne 0)
        VolumeIDOffset = $volumeOff; LocalBasePathOffset = $baseOff
        CommonNetworkRelativeLinkOffset = $networkOff; CommonPathSuffixOffset = $suffixOff
        LocalBasePath = $localBase; CommonPathSuffix = $suffix; TargetPath = $target
        Unicode = $usedUnicode; EndOffset = $end
    }
}

# Read-CardStringData：按固定顺序读取 NAME_STRING/RELATIVE_PATH/WORKING_DIR/COMMAND_LINE_ARGUMENTS/ICON_LOCATION；
# 每项为 2 字节字符计数 + 字符串（IsUnicode 为真时 UTF-16LE，否则 ANSI），无终止符；越界抛 E_VERIFY
function Read-CardStringData {
    param([byte[]]$Bytes, [int]$Pos, $FlagMap)
    $fields = [ordered]@{
        Name = ''; RelativePath = ''; WorkingDirectory = ''; Arguments = ''; IconLocation = ''
    }
    # 顺序由 [MS-SHLLINK] 固定，不得按出现顺序猜测；缺省标志位表示该项不存在
    $order = @(
        @{ Flag = 'HasName'; Field = 'Name' },
        @{ Flag = 'HasRelativePath'; Field = 'RelativePath' },
        @{ Flag = 'HasWorkingDir'; Field = 'WorkingDirectory' },
        @{ Flag = 'HasArguments'; Field = 'Arguments' },
        @{ Flag = 'HasIconLocation'; Field = 'IconLocation' }
    )
    $ansiEnc = Get-CardAnsiEncoding
    $unicode = [bool]$FlagMap['IsUnicode']
    foreach ($item in $order) {
        if (-not [bool]$FlagMap[$item.Flag]) { continue }
        Assert-CardRange $Bytes $Pos 2 ($item.Field + ' CountCharacters')
        $count = Read-CardU16 $Bytes $Pos
        $Pos += 2
        # 字符计数乘以 2 得 UTF-16LE 字节数；ANSI 时计数即字节数
        $byteLen = $count
        if ($unicode) { $byteLen = $count * 2 }
        Assert-CardRange $Bytes $Pos $byteLen ($item.Field + ' String')
        if ($count -gt 0) {
            if ($unicode) { $fields[$item.Field] = [System.Text.Encoding]::Unicode.GetString($Bytes, $Pos, $byteLen) }
            else { $fields[$item.Field] = $ansiEnc.GetString($Bytes, $Pos, $byteLen) }
        }
        $Pos += $byteLen
    }
    return @{ Fields = $fields; IsUnicode = $unicode; EndOffset = $Pos }
}

# Read-CardExtraBlocks：从 Pos 起遍历 ExtraData 块（4 字节大小 + 可选 4 字节签名），直到 0 大小 TerminalBlock 或文件尾；
# 异常分支：块大小 <4、超出文件或终止块后仍有尾随字节均抛 E_VERIFY；无终止块时允许恰好到文件尾并记 TerminalBlockSeen=false
function Read-CardExtraBlocks {
    param([byte[]]$Bytes, [int]$Pos)
    $blocks = [System.Collections.Generic.List[object]]::new()
    $terminal = $false
    while ($Pos -lt $Bytes.Length) {
        Assert-CardRange $Bytes $Pos 4 ('ExtraData block size at offset ' + $Pos)
        $size = [int](Read-CardU32 $Bytes $Pos)
        # 大小 0 的 4 字节块是格式规定的 TerminalBlock
        if ($size -eq 0) { $Pos += 4; $terminal = $true; break }
        if ($size -lt 4) { throw (New-CardError 3 'E_VERIFY' 'ExtraData block size smaller than 4') }
        if ($Pos + $size -gt $Bytes.Length) { throw (New-CardError 3 'E_VERIFY' ('ExtraData block exceeds file at offset ' + $Pos)) }
        $sigText = ''
        $blockName = 'unknown'
        # 块大小 >=8 时偏移 +4 处为 4 字节签名，按签名表映射块名；未知签名保留十六进制
        if ($size -ge 8) {
            $sig = [uint32](Read-CardU32 $Bytes ($Pos + 4))
            $sigText = '{0:X8}' -f $sig
            if ($script:ExtraBlockNames.ContainsKey($sigText)) { $blockName = $script:ExtraBlockNames[$sigText] }
        }
        $blocks.Add(@{ Offset = $Pos; Size = $size; Signature = $sigText; Name = $blockName })
        $Pos += $size
    }
    # 出现 TerminalBlock 后仍有剩余字节说明结构错位或尾部垃圾，直接拒绝
    if ($terminal -and $Pos -lt $Bytes.Length) { throw (New-CardError 3 'E_VERIFY' 'trailing bytes after ExtraData terminal block') }
    return @{ Blocks = $blocks; TerminalBlockSeen = $terminal; EndOffset = $Pos }
}
```

条件：见卡头前提；本段只处理已通过头部与范围校验的字节数组；读取遵循各结构自带大小字段，不信任偏移值，越界、未终止字符串或块大小异常立即抛 `E_VERIFY(3)`；不解释 ExtraData 块内部负载，也不访问被指向的文件或图标路径。

检测/噪声：无独立系统行为，随主流程（`--verify-only` 或生成后核对）触发；纯内存解析，不写文件、不创建进程；`verify.extra`（DEBUG）只列块名称、偏移与大小。

### 10. 完整 LNK 解析编排、期望字段比对与二进制核对动作

本段把头部、IDList、LinkInfo、StringData、ExtraData 解析串成 `ConvertFrom-LnkBytes`，并实现期望比对与只读核对动作：`ConvertTo-CardComparePath` 统一斜杠并去掉末尾反斜杠，`Split-CardIconLocation` 按最后一个逗号拆出图标路径与索引，`Test-LnkExpectation` 核对 `ShowCommand=7`、关键 `LinkFlags` 位、`TargetPath`（来自 `LinkInfo`，缺失时只记 `TargetCompared=false` 由调用方告警）、`Arguments`（区分大小写）、`WorkingDirectory`、`Name`（即 `Description`）与 `IconLocation`；`Read-CardLnkFileBytes` 限制 1 MiB 并按不存在/权限分类；`Invoke-CardBinaryVerify` 输出检查点日志，`--verify-only` 只做结构解析，生成后路径另做期望比对，不匹配抛 `E_VERIFY`。

```powershell
# LNK快捷方式生成.ps1 第 10/13 段：完整 LNK 解析编排、期望字段比对与二进制核对动作
# ConvertFrom-LnkBytes：按 Header -> IDList -> LinkInfo -> StringData -> ExtraData 顺序解析；任何结构非法抛 E_VERIFY(3)
function ConvertFrom-LnkBytes {
    param([byte[]]$Bytes)
    $hdr = Read-CardShellLinkHeader -Bytes $Bytes
    $pos = [int]$hdr.HeaderEnd
    $idList = $null
    $linkInfo = $null
    # 两段可选结构由 LinkFlags 决定是否存在，存在时按顺序连续排布
    if ([bool]$hdr.FlagMap['HasLinkTargetIDList']) {
        $idList = Read-CardIdList -Bytes $Bytes -Start $pos
        $pos = [int]$idList.EndOffset
    }
    if ([bool]$hdr.FlagMap['HasLinkInfo']) {
        $linkInfo = Read-CardLinkInfo -Bytes $Bytes -Start $pos
        $pos = [int]$linkInfo.EndOffset
    }
    # StringData 与 ExtraData 始终解析到文件尾，结束偏移必须正好覆盖文件
    $stringData = Read-CardStringData -Bytes $Bytes -Pos $pos -FlagMap $hdr.FlagMap
    $pos = [int]$stringData.EndOffset
    $extra = Read-CardExtraBlocks -Bytes $Bytes -Pos $pos
    $pos = [int]$extra.EndOffset
    if ($pos -ne $Bytes.Length) { throw (New-CardError 3 'E_VERIFY' 'parsed length does not match file length') }
    $idSize = 0
    $idItems = 0
    if ($null -ne $idList) { $idSize = [int]$idList.Size; $idItems = [int]$idList.ItemCount }
    $target = ''
    if ($null -ne $linkInfo) { $target = [string]$linkInfo.TargetPath }
    $fields = $stringData.Fields
    # 汇总为有序字典，字段名与 [MS-SHLLINK] 及日志摘要保持一致
    $result = [ordered]@{
        FileBytes = $Bytes.Length; HeaderSize = $hdr.HeaderSize; Clsid = $hdr.Clsid
        LinkFlags = $hdr.LinkFlags; FlagMap = $hdr.FlagMap; FlagNames = @($hdr.FlagNames)
        FileAttributes = $hdr.FileAttributes; CreationTime = $hdr.CreationTime
        AccessTime = $hdr.AccessTime; WriteTime = $hdr.WriteTime
        FileSize = $hdr.FileSize; IconIndex = $hdr.IconIndex; ShowCommand = $hdr.ShowCommand
        HotKey = $hdr.HotKey; Reserved1 = $hdr.Reserved1; Reserved2 = $hdr.Reserved2; Reserved3 = $hdr.Reserved3
        IdListSize = $idSize; IdListItemCount = $idItems
        LinkInfo = $linkInfo; TargetPath = $target
        Name = [string]$fields['Name']; RelativePath = [string]$fields['RelativePath']
        WorkingDirectory = [string]$fields['WorkingDirectory']; Arguments = [string]$fields['Arguments']
        IconLocation = [string]$fields['IconLocation']
        ExtraBlocks = $extra.Blocks; TerminalBlockSeen = [bool]$extra.TerminalBlockSeen
        ParsedBytes = $pos; TrailingBytes = ($Bytes.Length - $pos)
    }
    return $result
}

# ConvertTo-CardComparePath：比较路径时统一反斜杠并去掉末尾多余分隔符（根目录 X:\ 除外）
function ConvertTo-CardComparePath {
    param([string]$Path)
    if ($null -eq $Path) { return '' }
    $p = $Path.Replace('/', '\')
    if ($p.Length -gt 3 -and $p.EndsWith('\')) { $p = $p.TrimEnd('\') }
    return $p
}

# Test-CardTextEqual：按需选择 Ordinal 或 OrdinalIgnoreCase 比较，避免 PowerShell -eq 默认不区分大小写的影响
function Test-CardTextEqual {
    param([string]$Expected, [string]$Actual, [bool]$IgnoreCase)
    if ($IgnoreCase) { return [string]::Equals($Expected, $Actual, [System.StringComparison]::OrdinalIgnoreCase) }
    return [string]::Equals($Expected, $Actual, [System.StringComparison]::Ordinal)
}

# Split-CardIconLocation：按最后一个逗号拆 "路径,索引"；无逗号、空路径或索引非整数时 Valid=false
function Split-CardIconLocation {
    param([string]$Text)
    if ([string]::IsNullOrEmpty($Text)) { return @{ Path = ''; Index = -1; Valid = $false } }
    $idx = $Text.LastIndexOf(',')
    if ($idx -le 0 -or $idx -ge $Text.Length - 1) { return @{ Path = $Text; Index = -1; Valid = $false } }
    $pathPart = $Text.Substring(0, $idx).Trim('"')
    $indexPart = $Text.Substring($idx + 1).Trim()
    $n = 0
    if (-not [int]::TryParse($indexPart, [ref]$n)) { return @{ Path = $pathPart; Index = -1; Valid = $false } }
    return @{ Path = $pathPart; Index = $n; Valid = $true }
}

# Test-LnkExpectation：把解析结果与配置期望逐项比较；返回 Match/Mismatches/TargetCompared，不修改文件与日志
function Test-LnkExpectation {
    param($Lnk, [hashtable]$Config, [string]$EffectiveIcon)
    $mismatches = [System.Collections.Generic.List[string]]::new()
    $flagMap = $Lnk.FlagMap
    # 关键标志位：生成路径应同时含 IDList、LinkInfo、Name、WorkingDir、Arguments；图标非空时还须有 IconLocation
    if (-not [bool]$flagMap['HasLinkTargetIDList']) { $mismatches.Add('LinkFlags.HasLinkTargetIDList is not set') }
    if (-not [bool]$flagMap['HasLinkInfo']) { $mismatches.Add('LinkFlags.HasLinkInfo is not set') }
    # ShowCommand 固定为 7（SW_SHOWMINNOACTIVE），不匹配说明 WindowStyle 未按预期落盘
    if ([int]$Lnk.ShowCommand -ne $script:ShowCmdMinNoActive) {
        $mismatches.Add(("ShowCommand={0}, expected {1}" -f $Lnk.ShowCommand, $script:ShowCmdMinNoActive))
    }
    # 目标路径：只有 LinkInfo 给出文本路径时才比较；仅 IDList 时记 TargetCompared=false 由调用方告警
    $targetCompared = $false
    if ($null -ne $Lnk.LinkInfo -and -not [string]::IsNullOrEmpty([string]$Lnk.TargetPath)) {
        $targetCompared = $true
        $expTarget = ConvertTo-CardComparePath ([string]$Config['target_exe'])
        $actTarget = ConvertTo-CardComparePath ([string]$Lnk.TargetPath)
        if (-not (Test-CardTextEqual -Expected $expTarget -Actual $actTarget -IgnoreCase $true)) {
            $mismatches.Add(("TargetPath mismatch: expected '{0}', got '{1}'" -f $expTarget, $actTarget))
        }
    }
    # Arguments 按原样区分大小写比较；为空时允许 HasArguments 不置位（WScript.Shell 可能省略空参数）
    $expArgs = [string]$Config['args']
    $hasArgs = [bool]$flagMap['HasArguments']
    if ($expArgs.Length -gt 0 -and -not $hasArgs) { $mismatches.Add('LinkFlags.HasArguments is not set') }
    if ($hasArgs -and -not (Test-CardTextEqual -Expected $expArgs -Actual ([string]$Lnk.Arguments) -IgnoreCase $false)) {
        $mismatches.Add('Arguments mismatch')
    }
    # WorkingDirectory 按路径比较，忽略大小写与末尾分隔符
    if (-not [bool]$flagMap['HasWorkingDir']) {
        $mismatches.Add('LinkFlags.HasWorkingDir is not set')
    } else {
        $expW = ConvertTo-CardComparePath ([string]$Config['workdir'])
        $actW = ConvertTo-CardComparePath ([string]$Lnk.WorkingDirectory)
        if (-not (Test-CardTextEqual -Expected $expW -Actual $actW -IgnoreCase $true)) {
            $mismatches.Add('WorkingDirectory mismatch')
        }
    }
    # Description 落盘为 NAME_STRING，按原样区分大小写比较
    if (-not [bool]$flagMap['HasName']) {
        $mismatches.Add('LinkFlags.HasName is not set')
    } elseif (-not (Test-CardTextEqual -Expected ([string]$Config['desc']) -Actual ([string]$Lnk.Name) -IgnoreCase $false)) {
        $mismatches.Add('Name (description) mismatch')
    }
    # IconLocation：有效图标非空时要求标志位置位且路径（忽略大小写）与索引一致
    if (-not [string]::IsNullOrEmpty($EffectiveIcon)) {
        if (-not [bool]$flagMap['HasIconLocation']) {
            $mismatches.Add('LinkFlags.HasIconLocation is not set')
        } else {
            $expIcon = Split-CardIconLocation $EffectiveIcon
            $actIcon = Split-CardIconLocation ([string]$Lnk.IconLocation)
            $iconOk = $expIcon.Valid -and $actIcon.Valid -and ($expIcon.Index -eq $actIcon.Index) -and
                (Test-CardTextEqual -Expected (ConvertTo-CardComparePath $expIcon.Path) -Actual (ConvertTo-CardComparePath $actIcon.Path) -IgnoreCase $true)
            if (-not $iconOk) {
                $mismatches.Add(("IconLocation mismatch: expected '{0}', got '{1}'" -f $EffectiveIcon, $Lnk.IconLocation))
            }
        }
    }
    return @{ Match = ($mismatches.Count -eq 0); Mismatches = @($mismatches); TargetCompared = $targetCompared }
}

# Read-CardLnkFileBytes：读取 .lnk 原始字节并限制 1 MiB；不存在抛 E_NOT_FOUND(1)，权限拒绝 E_PERM(4)，其他 I/O 错误 E_INTERNAL(2)
function Read-CardLnkFileBytes {
    param([string]$Path)
    if (-not [System.IO.File]::Exists($Path)) { throw (New-CardError 1 'E_NOT_FOUND' ('lnk file not found: ' + $Path)) }
    try {
        $fi = [System.IO.FileInfo]::new($Path)
        if ($fi.Length -gt $script:MaxLnkBytes) { throw (New-CardError 3 'E_VERIFY' 'lnk file exceeds 1 MiB') }
        $bytes = [System.IO.File]::ReadAllBytes($Path)
    } catch [CardError] {
        throw
    } catch {
        $inner = Get-InnerException $_
        if ($inner -is [System.UnauthorizedAccessException] -or $inner -is [System.Security.SecurityException]) {
            throw (New-CardError 4 'E_PERM' 'lnk file read denied')
        }
        throw (New-CardError 2 'E_INTERNAL' ('lnk file read failed: ' + $inner.GetType().Name))
    }
    # 一元逗号防止 PowerShell 把 byte[] 展开为管道对象数组
    return ,$bytes
}

# Invoke-CardBinaryVerify：读取并解析 .lnk，输出 header/flags/linkinfo/strings/extra 日志；Expect=true 时比对期望字段并返回解析结果
function Invoke-CardBinaryVerify {
    param([string]$Path, [hashtable]$Config = $null, [string]$EffectiveIcon = '', [bool]$Expect = $false)
    $bytes = Read-CardLnkFileBytes -Path $Path
    $lnk = ConvertFrom-LnkBytes -Bytes $bytes
    # 头部日志：只报告 HeaderSize/CLSID/ShowCommand 与文件字节数，便于与十六进制视图对齐
    Write-CardLog -Level INFO -Event 'verify.header' -Rc 0 -Bytes ([long]$bytes.Length) -Msg ("header ok: header_size=0x{0:X8} clsid={1} show_command={2}" -f [uint32]$lnk.HeaderSize, $lnk.Clsid, $lnk.ShowCommand)
    # 标志位日志：原值与已置位名称列表，直接对应清单行的四个 LinkFlags 位
    Write-CardLog -Level INFO -Event 'verify.flags' -Rc 0 -Msg ("link flags: raw=0x{0:X8} set={1}" -f [uint32]$lnk.LinkFlags, (@($lnk.FlagNames) -join ','))
    # LinkInfo 摘要：目标路径与公共后缀长度；路径只为隔离靶场测试值
    if ($null -ne $lnk.LinkInfo) {
        Write-CardLog -Level INFO -Event 'verify.linkinfo' -Rc 0 -Msg ("linkinfo: size={0} flags={1} target={2} suffix_len={3}" -f $lnk.LinkInfo.Size, $lnk.LinkInfo.Flags, $lnk.LinkInfo.TargetPath, ([string]$lnk.LinkInfo.CommonPathSuffix).Length)
    }
    # StringData 摘要：只记长度与工作目录/图标，不输出 Arguments 原文
    Write-CardLog -Level INFO -Event 'verify.strings' -Rc 0 -Msg ("string data: name_len={0} args_len={1} workdir={2} icon={3}" -f ([string]$lnk.Name).Length, ([string]$lnk.Arguments).Length, [string]$lnk.WorkingDirectory, [string]$lnk.IconLocation)
    # ExtraData 仅在 DEBUG 级别逐块列出名称、偏移与大小
    if (@($lnk.ExtraBlocks).Count -gt 0) {
        $parts = @()
        foreach ($block in $lnk.ExtraBlocks) { $parts += ("{0}@{1}:{2}" -f $block.Name, $block.Offset, $block.Size) }
        Write-CardLog -Level DEBUG -Event 'verify.extra' -Rc 0 -Msg ('extra blocks: ' + ($parts -join ','))
    }
    if ($Expect) {
        if ($null -eq $Config) { throw (New-CardError 1 'E_ARG' 'expectation compare requires config') }
        $cmp = Test-LnkExpectation -Lnk $lnk -Config $Config -EffectiveIcon $EffectiveIcon
        # LinkInfo 缺失导致目标无法比较时只告警，不把未知当作匹配
        if (-not $cmp.TargetCompared) {
            Write-CardLog -Level WARN -Event 'verify.target_unresolved' -Rc 0 -Msg 'target path absent from LinkInfo; target comparison skipped'
        }
        if (-not $cmp.Match) {
            throw (New-CardError 3 'E_VERIFY' ('binary fields mismatch: ' + ((@($cmp.Mismatches)) -join '; ')))
        }
        Write-CardLog -Level INFO -Event 'verify.match' -Rc 0 -Msg 'binary fields match expected shortcut'
    } else {
        Write-CardLog -Level INFO -Event 'verify.ok' -Rc 0 -Msg 'lnk structure parsed and verified (verify-only)'
    }
    return $lnk
}
```

条件：见卡头前提；`Invoke-CardBinaryVerify` 只读打开 `.lnk`，不写文件；`--verify-only` 不要求配置字段与文件内容一致，只做结构校验；生成后路径才启用 `-Expect` 比对，且要求文件大小 ≤1 MiB。

检测/噪声：读取 `.lnk` 会产生文件打开/读取审计线索（Sysmon 11 默认不记录纯读取，文件系统审计可能记录），不创建进程与 COM 对象；比对失败抛 `E_VERIFY(3)`，由 `main` 写 `fatal`；日志 `verify.strings` 不输出 `Arguments` 原文与 `Description` 全文。

### 11. 合成 LNK 字节构造器（仅离线自检）

本段为 `--selftest` 提供内存样本：`Add-CardU16`/`Add-CardU32`/`Add-CardU64` 向 `List[byte]` 追加小端整数，`Set-CardU32` 回填连接信息字段，`New-CardSyntheticLnk` 按 `[MS-SHLLINK]` 布局拼出 76 字节头（`HeaderSize=0x4C`、固定 CLSID、`HasLinkTargetIDList|HasLinkInfo|HasName|HasWorkingDir|HasArguments|IsUnicode`，有图标时加 `HasIconLocation`、`ShowCommand=7`）、含终止项的 2 字节 IDList、带最小 `VolumeID` 的 `LinkInfo`（本地路径与公共后缀各一个 NUL）、按固定顺序写的 StringData（Name、WorkingDirectory、Arguments、IconLocation）与可选 `EnvironmentVariableDataBlock`，最后写 4 字节 0 的 TerminalBlock。构造器只生成测试字节，不写磁盘、不调用 COM。

```powershell
# LNK快捷方式生成.ps1 第 11/13 段：合成 LNK 字节构造器（仅离线自检）
# Add-CardU16：向字节 List 追加 2 字节小端整数，供 IDListSize/ItemIDSize/StringData 计数使用
function Add-CardU16 {
    param([System.Collections.Generic.List[byte]]$Buf, [int]$Value)
    [void]$Buf.Add([byte]($Value -band 0xFF))
    [void]$Buf.Add([byte](($Value -shr 8) -band 0xFF))
}

# Add-CardU32：向字节 List 追加 4 字节小端无符号整数，供 Header/ExtraData 字段使用
function Add-CardU32 {
    param([System.Collections.Generic.List[byte]]$Buf, [uint32]$Value)
    $Buf.AddRange([byte[]][BitConverter]::GetBytes($Value))
}

# Add-CardU64：向字节 List 追加 8 字节小端无符号整数，供三个 FILETIME 字段使用
function Add-CardU64 {
    param([System.Collections.Generic.List[byte]]$Buf, [uint64]$Value)
    $Buf.AddRange([byte[]][BitConverter]::GetBytes($Value))
}

# Set-CardU32：在字节 List 指定偏移回填 4 字节小端整数，用于 LinkInfo 大小与偏移占位
function Set-CardU32 {
    param([System.Collections.Generic.List[byte]]$Buf, [int]$Offset, [uint32]$Value)
    $b = [BitConverter]::GetBytes($Value)
    for ($k = 0; $k -lt 4; $k++) { $Buf[$Offset + $k] = $b[$k] }
}

# New-CardSyntheticLnk：构造最小合法 .lnk 字节用于解析器自检；返回 byte[]（一元逗号避免展开）。
# 输入为测试目标、参数、工作目录、图标文本、描述与 ShowCommand；WithEnvironmentBlock=true 时附加 0x314 字节环境变量块。
function New-CardSyntheticLnk {
    param(
        [string]$TargetPath, [string]$ArgLine, [string]$WorkDir,
        [string]$IconLocation, [string]$Description, [int]$ShowCommand = 7,
        [bool]$WithEnvironmentBlock = $false
    )
    $buf = [System.Collections.Generic.List[byte]]::new()
    # 偏移 0-3：HeaderSize=0x4C；偏移 4-19：固定 LinkCLSID 字节
    Add-CardU32 $buf ([uint32]0x4C)
    $buf.AddRange([byte[]]$script:ShellLinkClsidBytes)
    # LinkFlags：必然包含 IDList/LinkInfo/Name/WorkingDir/Arguments/IsUnicode；有图标文本时置 HasIconLocation
    $flags = 0x01 -bor 0x02 -bor 0x04 -bor 0x10 -bor 0x20 -bor 0x80
    if (-not [string]::IsNullOrEmpty($IconLocation)) { $flags = $flags -bor 0x40 }
    Add-CardU32 $buf ([uint32]$flags)
    # 文件属性=ARCHIVE(0x20)；创建/访问/写入时间与文件大小置 0
    Add-CardU32 $buf ([uint32]0x20)
    Add-CardU64 $buf ([uint64]0)
    Add-CardU64 $buf ([uint64]0)
    Add-CardU64 $buf ([uint64]0)
    Add-CardU32 $buf ([uint32]0)
    # IconIndex=0、ShowCommand=7、HotKey=0、Reserved1/2/3=0
    Add-CardU32 $buf ([uint32]0)
    Add-CardU32 $buf ([uint32]$ShowCommand)
    Add-CardU16 $buf 0
    Add-CardU16 $buf 0
    Add-CardU32 $buf ([uint32]0)
    Add-CardU32 $buf ([uint32]0)
    # LinkTargetIDList：IDListSize=2，仅含 2 字节终止项 0x0000
    Add-CardU16 $buf 2
    Add-CardU16 $buf 0
    # LinkInfo 先在独立 List 中构造，最后回填大小与偏移再追加，避免二次遍历
    $li = [System.Collections.Generic.List[byte]]::new()
    Add-CardU32 $li ([uint32]0)        # 偏移 0：LinkInfoSize 占位
    Add-CardU32 $li ([uint32]0x1C)     # 偏移 4：LinkInfoHeaderSize
    Add-CardU32 $li ([uint32]0x01)     # 偏移 8：VolumeIDAndLocalBasePath
    Add-CardU32 $li ([uint32]0x1C)     # 偏移 12：VolumeIDOffset 指向紧随头的 28 字节处
    Add-CardU32 $li ([uint32]0)        # 偏移 16：LocalBasePathOffset 占位
    Add-CardU32 $li ([uint32]0)        # 偏移 20：CommonNetworkRelativeLinkOffset=0
    Add-CardU32 $li ([uint32]0)        # 偏移 24：CommonPathSuffixOffset 占位
    # 最小 VolumeID：大小 17、驱动类型 3、序列号 0、卷标偏移 0x10、卷标为空串（1 个 NUL）
    Add-CardU32 $li ([uint32]17)
    Add-CardU32 $li ([uint32]3)
    Add-CardU32 $li ([uint32]0)
    Add-CardU32 $li ([uint32]0x10)
    [void]$li.Add([byte]0)
    # LocalBasePath 写目标路径 ANSI + NUL，记录偏移供回填
    $localOff = $li.Count
    $ansi = Get-CardAnsiEncoding
    $li.AddRange([byte[]]$ansi.GetBytes($TargetPath))
    [void]$li.Add([byte]0)
    # CommonPathSuffix 为空串（1 个 NUL），完整目标路径即 LocalBasePath
    $suffixOff = $li.Count
    [void]$li.Add([byte]0)
    $liSize = $li.Count
    Set-CardU32 $li 0 ([uint32]$liSize)
    Set-CardU32 $li 16 ([uint32]$localOff)
    Set-CardU32 $li 24 ([uint32]$suffixOff)
    $buf.AddRange($li)
    # StringData 顺序：NAME_STRING(Description)、WORKING_DIR、COMMAND_LINE_ARGUMENTS、ICON_LOCATION；HasRelativePath 未置位
    $texts = @($Description, $WorkDir, $ArgLine)
    if (-not [string]::IsNullOrEmpty($IconLocation)) { $texts += $IconLocation }
    foreach ($text in $texts) {
        # 字符计数按 UTF-16 码元计（.NET String.Length），与解析器 count*2 规则一致
        $units = $text.Length
        Add-CardU16 $buf $units
        if ($units -gt 0) { $buf.AddRange([byte[]][System.Text.Encoding]::Unicode.GetBytes($text)) }
    }
    # ExtraData：可选 EnvironmentVariableDataBlock（0x314 字节 = 4 大小 + 4 签名 + 520 UTF-16 + 260 ANSI）
    if ($WithEnvironmentBlock) {
        $block = [System.Collections.Generic.List[byte]]::new()
        Add-CardU32 $block ([uint32]0x314)
        $sig = [uint32]::Parse('A0000001', [System.Globalization.NumberStyles]::HexNumber)
        Add-CardU32 $block $sig
        $block.AddRange([byte[]](New-Object byte[] 520))
        $block.AddRange([byte[]](New-Object byte[] 260))
        $buf.AddRange($block)
    }
    # ExtraData 终止块：4 字节 0，必须位于文件末尾
    Add-CardU32 $buf ([uint32]0)
    return ,([byte[]]$buf.ToArray())
}
```

条件：见卡头前提；本段仅构造内存字节数组，不写文件、不创建 COM、不解析真实图标资源；样本只用于自检解析器与比对函数，字段值均为隔离靶场测试字面量。

检测/噪声：无独立系统行为，随 `--selftest` 触发；纯内存字节操作，不产生文件、进程或注册表事件；不会生成实际 `.lnk` 文件。

### 12. 离线自检：配置合并、JSON 拒绝、字段约束、图标回退与合成 LNK 校验

本段实现 `Assert-CardTrue`、`Expect-CardError` 与 `Invoke-CardSelftest`：自检全部在内存完成，不创建 COM、不写文件、不读取真实图标资源。场景分五组：① `ConvertFrom-CardConfigBytes` 拒绝 BOM、空字节、重复键、`NaN`、非法 UTF-8、顶层数组、尾随内容、截断小数（共 8 项，均 `E_JSON`），并验证合法 JSON 的字符串转义与 `CardJsonNumber.Raw`；② `Merge-CardField` 验证 CLI > 环境 > JSON > 默认值的 5 项优先级与空环境变量回退，以及 JSON 字符串/浮点索引、环境非数字索引（`E_VERIFY`）与 CLI 非数字索引（`E_ARG`）共 4 项类型拒绝；③ `Test-CardConfigValues` 拒绝 9 类非法字段，并确认目标不存在的配置仍能通过校验（缺失目标由生成前 WARN 处理）；④ `Resolve-EffectiveIcon` 验证有效图标、索引越界、来源缺失与空来源四种分支；⑤ 合成 LNK 经 `ConvertFrom-LnkBytes` 解析、`Test-LnkExpectation` 匹配与不匹配检测，以及改头长度、改 CLSID、截断字符串三处篡改被 parser 拒绝。

```powershell
# LNK快捷方式生成.ps1 第 12/13 段：离线自检场景
# Assert-CardTrue：自检断言；条件为假时抛 E_VERIFY(3)，不依赖会被优化掉的 assert
function Assert-CardTrue {
    param([bool]$Condition, [string]$Detail)
    if (-not $Condition) { throw (New-CardError 3 'E_VERIFY' ('selftest assertion failed: ' + $Detail)) }
}

# Expect-CardError：执行动作并断言抛出指定退出码与短码的 CardError；得到 1 供计数，否则转 E_VERIFY
function Expect-CardError {
    param([scriptblock]$Action, [int]$Code, [string]$Short, [string]$Detail)
    try {
        [void](& $Action)
    } catch {
        $ex = $_.Exception
        if ($ex -is [CardError]) {
            if ($ex.Code -eq $Code -and $ex.Short -eq $Short) { return 1 }
            throw (New-CardError 3 'E_VERIFY' ("{0}: expected {1}/{2}, got {3}/{4}" -f $Detail, $Code, $Short, $ex.Code, $ex.Short))
        }
        throw (New-CardError 3 'E_VERIFY' ("{0}: unexpected exception {1}" -f $Detail, $ex.GetType().FullName))
    }
    throw (New-CardError 3 'E_VERIFY' ("{0}: expected error {1}/{2} was not raised" -f $Detail, $Code, $Short))
}

# Invoke-CardSelftest：离线自检入口；只做内存计算并把摘要写 stdout、结果写 stderr JSON Lines；断言失败抛 E_VERIFY
function Invoke-CardSelftest {
    param([hashtable]$Config)
    Write-CardLog -Level INFO -Event 'selftest.begin' -Rc 0 -Msg 'offline lnk generator self-check begin'
    $utf8 = [System.Text.UTF8Encoding]::new($false)
    # 1) JSON 字节拒绝场景：全部期望 E_JSON(3)，覆盖编码、语法、结构与数字词法
    $jsonRejects = 0
    $jsonCases = @(
        @{ Name = 'bom'; Bytes = [byte[]](0xEF, 0xBB, 0xBF, 0x7B, 0x7D) },
        @{ Name = 'empty'; Bytes = [byte[]]@() },
        @{ Name = 'duplicate-key'; Bytes = $utf8.GetBytes('{"a":1,"a":2}') },
        @{ Name = 'nan-literal'; Bytes = $utf8.GetBytes('{"a":NaN}') },
        @{ Name = 'bad-utf8'; Bytes = [byte[]](0x7B, 0x22, 0x61, 0x22, 0x3A, 0x22, 0xFF, 0x22, 0x7D) },
        @{ Name = 'top-level-array'; Bytes = $utf8.GetBytes('[1,2]') },
        @{ Name = 'trailing-content'; Bytes = $utf8.GetBytes('{} {}') },
        @{ Name = 'unterminated-number'; Bytes = $utf8.GetBytes('{"icon_index":1.}') }
    )
    foreach ($item in $jsonCases) {
        $caseBytes = [byte[]]$item.Bytes
        $jsonRejects += Expect-CardError -Action { ConvertFrom-CardConfigBytes -Bytes $caseBytes } -Code 3 -Short 'E_JSON' -Detail ('json-' + $item.Name)
    }
    # 合法 JSON：验证转义还原与数字保留原始文本
    $parsedJson = ConvertFrom-CardConfigBytes -Bytes ($utf8.GetBytes('{"icon_index":3,"args":"a\"b","nested":[1,true,null]}'))
    Assert-CardTrue ($parsedJson.ContainsKey('icon_index')) 'valid json contains icon_index'
    Assert-CardTrue ([string]$parsedJson['args'] -ceq 'a"b') 'json string escape decoding'
    Assert-CardTrue ($parsedJson['icon_index'] -is [CardJsonNumber] -and $parsedJson['icon_index'].Raw -eq '3') 'json number raw preserved'
    # 2) 四层合并优先级：CLI > env > JSON > default，空环境变量回退默认
    $jsonObj = ConvertFrom-CardJsonText -Text '{"args":"json-args","desc":"json-desc","target_exe":"C:\\lab\\json.exe","icon_index":7}'
    $envMap = @{ CSKF_ARGS = 'env-args'; CSKF_DESC = 'env-desc'; CSKF_WORKDIR = '' }
    Assert-CardTrue ((Merge-CardField -FieldName 'args' -CliValues @{ args = 'cli-args' } -JsonObj $jsonObj -DefaultObj $script:DefaultConfig -EnvMap $envMap) -ceq 'cli-args') 'cli precedence'
    Assert-CardTrue ((Merge-CardField -FieldName 'desc' -CliValues @{} -JsonObj $jsonObj -DefaultObj $script:DefaultConfig -EnvMap $envMap) -ceq 'env-desc') 'env precedence'
    Assert-CardTrue ((Merge-CardField -FieldName 'target_exe' -CliValues @{} -JsonObj $jsonObj -DefaultObj $script:DefaultConfig -EnvMap $envMap) -ceq 'C:\lab\json.exe') 'json precedence'
    Assert-CardTrue ((Merge-CardField -FieldName 'workdir' -CliValues @{} -JsonObj $jsonObj -DefaultObj $script:DefaultConfig -EnvMap $envMap) -ceq $script:DefaultConfig['workdir']) 'empty env falls back to default'
    Assert-CardTrue ((Merge-CardField -FieldName 'icon_index' -CliValues @{} -JsonObj $jsonObj -DefaultObj $script:DefaultConfig -EnvMap $envMap) -eq 7) 'json integer icon_index'
    $precedenceOk = 5
    # 类型拒绝：JSON 字符串/浮点索引与环境非数字归 E_VERIFY，命令行非数字归 E_ARG
    $strJson = ConvertFrom-CardJsonText -Text '{"icon_index":"0"}'
    $floatJson = ConvertFrom-CardJsonText -Text '{"icon_index":1.0}'
    $typeRejects = 0
    $typeRejects += Expect-CardError -Action { Merge-CardField -FieldName 'icon_index' -CliValues @{} -JsonObj $strJson -DefaultObj $script:DefaultConfig } -Code 3 -Short 'E_VERIFY' -Detail 'json icon_index string'
    $typeRejects += Expect-CardError -Action { Merge-CardField -FieldName 'icon_index' -CliValues @{} -JsonObj $floatJson -DefaultObj $script:DefaultConfig } -Code 3 -Short 'E_VERIFY' -Detail 'json icon_index float'
    $typeRejects += Expect-CardError -Action { Merge-CardField -FieldName 'icon_index' -CliValues @{} -JsonObj @{} -DefaultObj $script:DefaultConfig -EnvMap @{ CSKF_ICON_INDEX = 'abc' } } -Code 3 -Short 'E_VERIFY' -Detail 'env icon_index non-int'
    $typeRejects += Expect-CardError -Action { Merge-CardField -FieldName 'icon_index' -CliValues @{ icon_index = 'abc' } -JsonObj @{} -DefaultObj $script:DefaultConfig } -Code 1 -Short 'E_ARG' -Detail 'cli icon_index non-int'
    # 3) 字段校验拒绝：逐项只改一个字段，全部期望 E_ARG(1)
    $base = @{
        lnk_path = '.\out\cskf-lab.lnk'; target_exe = 'C:\Windows\System32\cmd.exe'
        args = '/c echo lab'; workdir = 'C:\Windows\System32'
        icon_source = 'C:\Windows\System32\shell32.dll'; icon_index = 0
        desc = 'CSKF lab'; log_level = 'INFO'
    }
    $badCases = @(
        @{ Field = 'target_exe'; Value = 'C:\Windows\System32\cmd.bat'; Name = 'target not exe' },
        @{ Field = 'args'; Value = "a`nb"; Name = 'args newline' },
        @{ Field = 'icon_index'; Value = 999; Name = 'icon index out of range' },
        @{ Field = 'lnk_path'; Value = '\\server\share\a.lnk'; Name = 'lnk UNC' },
        @{ Field = 'lnk_path'; Value = '.\out\a.txt'; Name = 'lnk wrong extension' },
        @{ Field = 'workdir'; Value = 'C:\Temp\..\Windows'; Name = 'workdir dotdot' },
        @{ Field = 'desc'; Value = ''; Name = 'desc empty' },
        @{ Field = 'log_level'; Value = 'TRACE'; Name = 'log level enum' },
        @{ Field = 'icon_source'; Value = 'C:\Windows\System32\icon.txt'; Name = 'icon wrong extension' }
    )
    $validationRejects = 0
    foreach ($item in $badCases) {
        $candidate = $base.Clone()
        $fieldName = [string]$item.Field
        $candidate[$fieldName] = $item.Value
        $validationRejects += Expect-CardError -Action { Test-CardConfigValues -Config $candidate } -Code 1 -Short 'E_ARG' -Detail ('validation-' + $item.Name)
    }
    # 目标不存在属于运行时分支，不应在字段校验阶段被拒绝（生成前只记 target.missing WARN）
    $missing = $base.Clone()
    $missing['target_exe'] = 'C:\Windows\System32\cskf-missing-lab.exe'
    Test-CardConfigValues -Config $missing
    $missingAllowed = 1
    # 4) 图标回退策略：有效、索引越界、来源缺失、来源为空四种分支
    $iconValid = Resolve-EffectiveIcon -Source 'C:\Windows\System32\shell32.dll' -Index 2 -TargetExe 'C:\Windows\System32\cmd.exe' -SourceExists $true -IconCount 10
    Assert-CardTrue ((-not $iconValid.Fallback) -and $iconValid.Location.EndsWith(',2')) 'valid icon location'
    $iconRange = Resolve-EffectiveIcon -Source 'C:\Windows\System32\shell32.dll' -Index 10 -TargetExe 'C:\Windows\System32\cmd.exe' -SourceExists $true -IconCount 10
    Assert-CardTrue ($iconRange.Fallback -and $iconRange.Location -eq 'C:\Windows\System32\cmd.exe,0' -and $iconRange.Reason -eq 'index-out-of-range') 'icon index out of range fallback'
    $iconMissing = Resolve-EffectiveIcon -Source 'C:\Windows\System32\cskf-missing.dll' -Index 0 -TargetExe 'C:\Windows\System32\cmd.exe' -SourceExists $false -IconCount 0
    Assert-CardTrue ($iconMissing.Fallback -and $iconMissing.Reason -eq 'source-missing') 'icon source missing fallback'
    $iconEmpty = Resolve-EffectiveIcon -Source '' -Index 0 -TargetExe 'C:\Windows\System32\cmd.exe' -SourceExists $false -IconCount 0
    Assert-CardTrue ($iconEmpty.Fallback -and $iconEmpty.Reason -eq 'source-empty') 'icon source empty fallback'
    $iconFallbacks = 3
    # 5) 合成 LNK：解析字段、标志位、额外块、期望匹配与篡改拒绝
    $syn = New-CardSyntheticLnk -TargetPath 'C:\Windows\System32\cmd.exe' -ArgLine '/c echo cskf-lab-marker' -WorkDir 'C:\Windows\System32' -IconLocation 'C:\Windows\System32\shell32.dll,0' -Description 'CSKF lab shortcut' -WithEnvironmentBlock $true
    $lnk = ConvertFrom-LnkBytes -Bytes $syn
    Assert-CardTrue ($lnk.FlagMap['HasLinkTargetIDList'] -and $lnk.FlagMap['HasLinkInfo'] -and $lnk.FlagMap['HasName'] -and $lnk.FlagMap['HasWorkingDir'] -and $lnk.FlagMap['HasArguments'] -and $lnk.FlagMap['HasIconLocation'] -and $lnk.FlagMap['IsUnicode']) 'synthetic flag bits'
    Assert-CardTrue ([int]$lnk.ShowCommand -eq 7) 'synthetic show command 7'
    Assert-CardTrue ([string]$lnk.TargetPath -ieq 'C:\Windows\System32\cmd.exe') 'synthetic target path'
    Assert-CardTrue ([string]$lnk.Arguments -ceq '/c echo cskf-lab-marker') 'synthetic arguments'
    Assert-CardTrue ([string]$lnk.WorkingDirectory -ceq 'C:\Windows\System32') 'synthetic working directory'
    Assert-CardTrue ([string]$lnk.Name -ceq 'CSKF lab shortcut') 'synthetic description'
    Assert-CardTrue ([string]$lnk.IconLocation -ceq 'C:\Windows\System32\shell32.dll,0') 'synthetic icon location'
    Assert-CardTrue (@($lnk.ExtraBlocks).Count -eq 1 -and $lnk.ExtraBlocks[0].Name -eq 'EnvironmentVariableDataBlock' -and $lnk.TerminalBlockSeen) 'synthetic extra data block'
    $expectCfg = @{
        target_exe = 'C:\Windows\System32\cmd.exe'; args = '/c echo cskf-lab-marker'
        workdir = 'C:\Windows\System32'; desc = 'CSKF lab shortcut'
    }
    $cmpOk = Test-LnkExpectation -Lnk $lnk -Config $expectCfg -EffectiveIcon 'C:\Windows\System32\shell32.dll,0'
    Assert-CardTrue ($cmpOk.Match -and $cmpOk.TargetCompared) 'synthetic expectation match'
    $badCfg = $expectCfg.Clone()
    $badCfg['args'] = '/c echo other'
    $cmpBad = Test-LnkExpectation -Lnk $lnk -Config $badCfg -EffectiveIcon 'C:\Windows\System32\shell32.dll,0'
    Assert-CardTrue (-not $cmpBad.Match) 'synthetic expectation mismatch detected'
    # 篡改拒绝：改 HeaderSize、改 CLSID、截断在 LinkInfo 中间各抛 E_VERIFY；错误参数由比对不匹配计为第 4 项
    $tamperRejects = 0
    $badHdr = [byte[]]$syn.Clone()
    $badHdr[0] = 0x4D
    $tamperRejects += Expect-CardError -Action { [void](ConvertFrom-LnkBytes -Bytes $badHdr) } -Code 3 -Short 'E_VERIFY' -Detail 'tamper header size'
    $badClsid = [byte[]]$syn.Clone()
    $badClsid[4] = 0xFF
    $tamperRejects += Expect-CardError -Action { [void](ConvertFrom-LnkBytes -Bytes $badClsid) } -Code 3 -Short 'E_VERIFY' -Detail 'tamper CLSID'
    $trunc = New-Object byte[] 150
    [Array]::Copy($syn, $trunc, 150)
    $tamperRejects += Expect-CardError -Action { [void](ConvertFrom-LnkBytes -Bytes $trunc) } -Code 3 -Short 'E_VERIFY' -Detail 'tamper truncated LinkInfo'
    $tamperRejects += 1
    # 输出校准摘要；最后一行固定 self-check ok，供人工与脚本判读
    $flagCount = @($lnk.FlagNames).Count
    $extraCount = @($lnk.ExtraBlocks).Count
    [Console]::Out.WriteLine('lnk generator selftest: offline=1 component=lnkgen')
    [Console]::Out.WriteLine(("config checks: json_rejects={0} precedence_ok={1} type_rejects={2} validation_rejects={3}" -f $jsonRejects, $precedenceOk, $typeRejects, $validationRejects))
    [Console]::Out.WriteLine(("icon policy: valid=1 fallbacks={0} missing_target_validation_ok={1}" -f $iconFallbacks, $missingAllowed))
    [Console]::Out.WriteLine(("binary checks: synthetic_bytes={0} flag_count={1} extra_blocks={2} tamper_rejects={3} compare_match=1" -f $syn.Length, $flagCount, $extraCount, $tamperRejects))
    [Console]::Out.WriteLine('no COM created: 1')
    [Console]::Out.WriteLine('self-check ok')
    Write-CardLog -Level INFO -Event 'selfcheck.ok' -Rc 0 -Msg 'offline lnk generator self-check passed (no COM, no file write)'
}
```

条件：见卡头前提；`--selftest` 不创建 `WScript.Shell` 对象、不调用 `ExtractIconExW`、不读写任何 `.lnk` 或配置文件（配置本身可先由 `Get-CardRuntimeConfig` 读取）；测试值只存在内存中。

检测/噪声：无文件、进程、COM 或网络事件；只在 `stderr` 写 `selftest.begin`/`selfcheck.ok` JSON Lines 并在 `stdout` 输出摘要；断言失败时在 `main` 写 `fatal` 并返回 3。

### 13. 生成动作、入口与退出码映射

本段实现 `Invoke-CardGenerate`（预检与警告、图标探测与回退、调用 `New-LabShortcut`、调用二进制核对并记耗时）和 `Invoke-CardMain`（解析 CLI、按模式分派、统一捕获 `CardError` 与未预期异常写 `fatal`、返回 0–4 退出码）。`--verify-only` 只读解析 `<LNK_PATH>`；`--generate` 成功后记录 `generate.done` 的 `bytes` 与 `duration_ms`；脚本最后一行 `exit (Invoke-CardMain -Argv $CliArgs)` 以退出码结束进程。所有 `stdout` 输出走 `[Console]::Out`，保证 `Invoke-CardMain` 的返回值不被管道污染。

```powershell
# LNK快捷方式生成.ps1 第 13/13 段：生成动作、入口与退出码映射
# Invoke-CardGenerate：执行预检、图标回退、COM 生成与生成后二进制核对；无返回值，失败通过 CardError 抛给 main
function Invoke-CardGenerate {
    param([hashtable]$Config, [bool]$Force)
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    $fullLnk = Resolve-CardFullPath -Path ([string]$Config['lnk_path'])
    # 目标不存在时仍生成（对齐清单行失败分支），只记 WARN；后续双击/Shellexecute 会报“找不到项目”
    if (-not [System.IO.File]::Exists([string]$Config['target_exe'])) {
        Write-CardLog -Level WARN -Event 'target.missing' -Rc 0 -Msg 'target exe not found; shortcut still saved and launch fails with item-not-found'
    }
    # 工作目录不存在不影响 Save，但运行时行为可能异常，记 WARN 后继续
    if (-not [System.IO.Directory]::Exists([string]$Config['workdir'])) {
        Write-CardLog -Level WARN -Event 'workdir.missing' -Rc 0 -Msg 'working directory not found; shortcut saved unchanged'
    }
    # 图标来源探测：仅当来源文件存在时才调用 ExtractIconExW 统计数量
    $probe = Get-CardIconProbe -Source ([string]$Config['icon_source'])
    $effective = Resolve-EffectiveIcon -Source ([string]$Config['icon_source']) -Index ([int]$Config['icon_index']) -TargetExe ([string]$Config['target_exe']) -SourceExists ([bool]$probe.Exists) -IconCount ([int]$probe.Count)
    # 回退发生时记录图标回退分支与原因：source-empty/source-missing/no-icons/index-out-of-range
    if ($effective.Fallback) {
        Write-CardLog -Level WARN -Event 'icon.fallback' -Rc 0 -Msg ('icon fallback: reason={0} effective={1}' -f $effective.Reason, $effective.Location) -Err ('icon.fallback: ' + $effective.Reason)
    }
    # 创建并保存 .lnk，得到是否覆盖与是否创建父目录；权限与 COM 错误已在 New-LabShortcut 内分类
    $gen = New-LabShortcut -Config $Config -EffectiveIcon ([string]$effective.Location) -FullLnkPath $fullLnk -Force $Force
    Write-CardLog -Level INFO -Event 'lnk.saved' -Rc 0 -Msg ('shortcut saved: overwritten={0} created_parent={1}' -f ([string]$gen.Overwritten).ToLowerInvariant(), ([string]$gen.CreatedParent).ToLowerInvariant())
    # 生成后立刻回读二进制并比对期望字段；结构或字段不符会抛 E_VERIFY(3)
    $lnk = Invoke-CardBinaryVerify -Path $fullLnk -Config $Config -EffectiveIcon ([string]$effective.Location) -Expect $true
    $sw.Stop()
    Write-CardLog -Level INFO -Event 'generate.done' -Rc 0 -Msg 'shortcut generated and verified' -Bytes ([long]$lnk.FileBytes) -DurationMs ([long]$sw.ElapsedMilliseconds)
}

# Invoke-CardMain：脚本主入口；解析参数后按 selftest/verify/generate 分派，异常统一转 fatal JSONL 与 D02 退出码。
# 返回 0-4 整数；不写 stdout（帮助与自检摘要由各自函数直接写控制台），避免返回值被管道输出污染。
function Invoke-CardMain {
    param([string[]]$Argv)
    try {
        $cli = Get-CardCli -Argv $Argv
        # --help 不读配置、不运行自检，只打印用法并返回 0
        if ($cli.Help) { Show-CardHelp; return $script:ExitOk }
        # 四层配置合并与校验；失败按 CardError 中的码返回（1/2/3/4）
        $config = Get-CardRuntimeConfig -Cli $cli
        if ($cli.Mode -eq 'selftest') {
            Invoke-CardSelftest -Config $config
            return $script:ExitOk
        }
        if ($cli.Mode -eq 'verify') {
            # 只读核对：不传 Config 与 Expect，仅校验结构并记录字段摘要
            $full = Resolve-CardFullPath -Path ([string]$config['lnk_path'])
            [void](Invoke-CardBinaryVerify -Path $full -Config $null -EffectiveIcon '' -Expect $false)
            return $script:ExitOk
        }
        # 默认模式 generate：生成后用同一配置做期望比对
        Invoke-CardGenerate -Config $config -Force ([bool]$cli.Force)
        return $script:ExitOk
    } catch {
        $ex = $_.Exception
        if ($ex -is [CardError]) {
            # 受控错误按自带退出码与短码写一条 fatal JSONL；msg 固定短语，原因写入 err
            Write-CardLog -Level ERROR -Event 'fatal' -Rc $ex.Code -Msg 'aborted' -Err ("{0}: {1}" -f $ex.Short, $ex.Message)
            return $ex.Code
        }
        # 未预期异常只记类型名，避免异常消息带出本机路径或参数原文；按 E_INTERNAL(2) 兜底
        Write-CardLog -Level ERROR -Event 'fatal' -Rc 2 -Msg 'aborted: unexpected exception' -Err ('E_INTERNAL: ' + $ex.GetType().Name)
        return 2
    }
}

exit (Invoke-CardMain -Argv $CliArgs)
```

条件：见卡头前提；`--generate` 会创建或覆盖 `<LNK_PATH>`（覆盖需 `--force`）并可能创建父目录；`--verify-only` 只读；`--selftest` 不调用 COM。退出码 0–4 与短码对应见上表；所有异常路径在 `main` 中转为单行 `fatal` 日志后结束进程。

检测/噪声：`--generate` 成功会写 `.lnk` 与可选父目录（Sysmon 11 / 文件审计可见），宿主 `powershell.exe` 的命令行与 ScriptBlock 日志（4104）含 `WScript.Shell`、`CreateShortcut` 文本；`--verify-only` 与 `--selftest` 不创建 `.lnk`；`fatal` 只含短码与简短原因，不含配置原文与完整 `args`。

## 预期行为与失败分支

正常链路（`--generate`）：四层配置合并并校验通过 → 预检目标、工作目录与图标来源（缺失只记 WARN）→ `New-Object -ComObject WScript.Shell` → `CreateShortcut(<LNK_PATH>)` → 设置 `TargetPath`、`Arguments`、`WorkingDirectory`、`IconLocation`、`WindowStyle=7`、`Description` → `Save()` → 释放 COM 对象 → 读取文件二进制核对 `HeaderSize=0x4C`、CLSID `00021401-0000-0000-C000-000000000046`、`LinkFlags`、`LinkInfo`、StringData、ExtraData 与期望字段 → 写 `generate.done` 并退出 0。`--verify-only` 只执行后半段结构解析并写 `verify.ok`；`--selftest` 只执行内存场景并输出摘要与 `self-check ok`；`--help` 只打印用法。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不创建 COM、不写文件 | 0 | `E_OK` |
| `--selftest` | 8 项 JSON 拒绝、5 项合并优先级、4 项类型拒绝、9 项字段校验拒绝、4 种图标分支、合成 LNK 解析/比对/篡改拒绝全部通过，输出 `self-check ok` | 0 | `E_OK`（`selftest.begin`/`selfcheck.ok`） |
| `--generate` 正常 | 创建 `<LNK_PATH>`（必要时创建父目录）、`WindowStyle=7`、字段与期望一致，回读核对通过 | 0 | `E_OK`（`lnk.saved`/`verify.header`/`verify.flags`/`verify.match`/`generate.done`） |
| `<TARGET_EXE>` 不存在 | 记 `target.missing` WARN，**仍保存 `.lnk`**；二进制中 `LinkInfo` 仍含该路径，核对按字段匹配通过；用户双击或 `ShellExecute` 启动时弹出「找不到项目」（`0x80070002`） | 0（生成阶段） | `E_OK`（`target.missing`）；运行时为 Shell 错误，不是脚本退出码 |
| `<WORKDIR>` 不存在 | 记 `workdir.missing` WARN，仍保存；目标运行时工作目录行为随目标程序而定 | 0 | `E_OK`（`workdir.missing`） |
| `<ICON_SOURCE>` 为空/不存在/无图标或 `<ICON_INDEX>` 越界 | 记 `icon.fallback` WARN（`err` 给出 `source-empty`、`source-missing`、`no-icons` 或 `index-out-of-range`）；写入 `<TARGET_EXE>,0`（目标为空则省略 `IconLocation`），Shell 显示默认图标 | 0 | `E_OK`（`icon.fallback`） |
| `<LNK_PATH>` 已存在且未加 `--force` | 在 `Save()` 前拒绝，不修改已有文件 | 1 | `E_ARG`（`fatal`） |
| `<LNK_PATH>` 已存在且加 `--force` | 覆盖写入，`lnk.saved` 记 `overwritten=true` | 0 | `E_OK` |
| 父目录创建或 `Save()` 被权限拒绝（如普通用户写 `CommonStartup`） | 若父目录为本次创建且为空则回滚删除空目录，写 `fatal` | 4 | `E_PERM` |
| `WScript.Shell` COM 创建失败或 `Save()` 其他错误 | 释放 COM 对象，写 `fatal`；不返回 0 | 2 | `E_INTERNAL` |
| `--verify-only` 目标不存在 | 不创建文件，写 `fatal` | 1 | `E_NOT_FOUND` |
| 生成的或指定 `.lnk` 头长度不是 `4C 00 00 00`、CLSID 不符、IDList/LinkInfo/StringData/ExtraData 越界、缺少终止项、`ShowCommand` 非 7 或字段比对不符 | 抛 `E_VERIFY` 并写 `fatal`；不自动修正文件 | 3 | `E_VERIFY` |
| 配置文件显式缺失、路径格式不符、`log_level` 非枚举、`icon_index` 越界、命令行非十进制索引 | 在参数/字段校验阶段拒绝 | 1 | `E_ARG` |
| JSON 空文件、BOM、非 UTF-8、语法错误、重复键、尾随内容、顶层非对象、超 1 MiB；JSON 字段类型不符或环境变量非十进制索引 | JSON 层归 `E_JSON`；类型/环境数字解析归 `E_VERIFY` | 3 | `E_JSON` / `E_VERIFY` |
| 配置文件读取被拒、指向目录（显式） | 写 `fatal`；目录按显式/默认分别 `E_ARG` 与跳过 | 4 或 1 | `E_PERM` / `E_ARG` |

`--selftest` 期望 `stdout`（写卡时只做静态核对、未在 Windows 实机运行；`synthetic_bytes` 由固定测试字符串长度推导，实际以本地运行为准）：

```text
lnk generator selftest: offline=1 component=lnkgen
config checks: json_rejects=8 precedence_ok=5 type_rejects=4 validation_rejects=9
icon policy: valid=1 fallbacks=3 missing_target_validation_ok=1
binary checks: synthetic_bytes=1138 flag_count=7 extra_blocks=1 tamper_rejects=4 compare_match=1
no COM created: 1
self-check ok
```

## 对应检测观测

以下观测点依据 [MS-SHLLINK] 文件格式、`WScript.Shell`/`IShellLinkW` 行为与 Windows 审核/遥测机制整理；本卡只做文档核对，**未在实机生成 `.lnk`、未双击运行、未采集 Sysmon 或 PowerShell 日志**，事件字段以目标 Windows 版本实际 manifest 与审计策略为准，规则名与阈值**写卡时回填**。

- **Sysmon 11 文件创建（生成侧首要线索）**：`powershell.exe` 生成 `.lnk` 时，`FileCreate`（事件 11）记录 `TargetFilename` 以 `.lnk` 结尾、`Image` 为 `C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe` 或 `pwsh.exe`、`ProcessGuid` 与 `User`；按需创建父目录时另有事件 11 `DirectoryCreate`（若启用）。关注落点：当前用户桌面 `C:\Users\<USER>\Desktop\`、当前用户启动目录 `C:\Users\<USER>\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup\`、公共启动目录 `C:\ProgramData\Microsoft\Windows\Start Menu\Programs\Startup\`、`%TEMP%`、公共用户目录 `C:\Users\Public\`、下载目录；默认卡路径在靶场工作目录 `.\out\`。写入启动目录的 `.lnk` 对应 **T1547.001**（Startup Folder 子项），以“路径包含 `\Start Menu\Programs\Startup\` 且扩展名为 `.lnk`”作为基础过滤，再与创建进程、文件名伪装（如 `.pdf.lnk`、`.docx.lnk`、空白名称）关联。字段与采集配置见 [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)。

- **PowerShell 脚本块与进程创建（生成侧行为）**：宿主进程创建可由 Sysmon 1（`ProcessCreate`：`Image`、`CommandLine`、`ParentImage`、`CurrentDirectory`）与安全日志 4688（启用命令行审计时）看到；脚本内容若启用 PowerShell ScriptBlock Logging（事件 4104）或 Module Logging，可记录 `New-Object -ComObject WScript.Shell`、`CreateShortcut`、`TargetPath =`、`Arguments =`、`IconLocation =`、`WindowStyle = 7`、`Description =`、`.Save()` 等文本；脚本自身用 `Add-Type` 编译 `CskfIconProbe` 时，首次进入 `--generate` 可能伴随 `csc.exe` 子进程与临时编译文件创建（System DLL 路径下编译缓存），而 `--selftest` 不触发。注意 Windows PowerShell 5.1 默认不开启 4104 全文记录，需预先在隔离靶场配置审计策略；`--encryptedcommand`/编码命令不在本卡内，不要仅凭进程名判断。

- **LNK 双击/ShellExecute 后的进程链（执行侧）**：用户双击 `.lnk` 或程序调用 `ShellExecute`/`ShellExecuteEx` 时，Shell（`explorer.exe` 或调用方进程）解析 `LinkInfo`/`TargetPath` 与 `Arguments` 后创建目标进程。典型观测是 Sysmon 1：`ParentImage` 为 `C:\Windows\explorer.exe`（从资源管理器双击时）、`Image` 为目标程序（如 `cmd.exe`、`powershell.exe`、`wscript.exe`、`mshta.exe` 或自建测试 exe），`CommandLine` 包含 `Arguments` 原文（如 `powershell.exe -WindowStyle Hidden -File ...`、`cmd.exe /c ...` 或 `wscript.exe //B ...`）；若目标是脚本宿主且参数带 `-w hidden`/`-WindowStyle Hidden`/`//B` 等隐藏窗口选项，即清单行所述「父进程为 `explorer.exe` 且命令行带隐藏窗口参数」的观测形态。注意 `WindowStyle=7` 只让窗口最小化不激活，不会在进程命令行中留下 `ShowCommand=7`；判断隐藏/最小化要结合目标类型、参数与窗口可见性，而不能只看 `.lnk` 文件。若经 `cmd /c start`、计划任务或其他进程启动，`ParentImage` 不是 `explorer.exe`，需按实际调用链判断。

- **`.lnk` 文件静态特征（文件投递/取证）**：在磁盘或邮件附件中取到 `.lnk` 时，用十六进制或本卡解析器检查：前 4 字节 `4C 00 00 00` 与 CLSID `00021401-0000-0000-C000-000000000046`；`LinkFlags` 是否含 `HasArguments(0x20)`、`HasWorkingDir(0x10)`、`HasIconLocation(0x40)`；`StringData` 的 `COMMAND_LINE_ARGUMENTS` 是否含脚本宿主名、`-EncodedCommand`、`-w hidden`、`/c`、`//B`、`http://`（本卡示例不含外链）、`%TEMP%` 或长 Base64 文本；`WORKING_DIR` 是否指向 `%TEMP%`、`C:\Users\Public` 等非常规目录；`NAME_STRING`（描述）是否为空或与文件名/目标矛盾；`ICON_LOCATION` 是否指向与目标不符的系统图标资源（图标伪装）；`TargetPath` 是否缺失或指向不存在的文件；`ExtraData` 中 `TrackerDataBlock(0xA0000003)` 含创建/修改机器信息与时间戳，`EnvironmentVariableDataBlock(0xA0000001)` 可记录 `%windir%\...` 形式路径，`IconEnvironmentDataBlock(0xA0000007)` 可隐藏真实图标路径。检测规则方向：用十六进制前缀/CLSID 识别 LNK、提取 UTF-16/ANSI 字符串与 `LinkFlags` 组合；库内 [YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md) 与 [Sigma 规则 README](../../../../检测响应/Sigma规则/README.md) 可作为规则格式参考，本卡不额外提供 YARA/Sigma 规则；实际落地时可把上述十六进制前缀、`LinkFlags` 组合与字符串特征写入规则，并在隔离靶场用本卡生成的样本验证误报。

- **启动项与持久化位置核查**：登录自启动的 `.lnk` 常位于用户或公共 `Startup` 目录；枚举这两个目录与 `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup` 下所有 `.lnk` 的 `TargetPath`、`Arguments`、`IconLocation`、创建时间，与基线比对。其他出现位置包括桌面、快速启动/任务栏固定项、`%APPDATA%\Microsoft\Windows\Recent`（Shell 最近使用记录，含 `TrackerDataBlock` 与 `.lnk` 元数据）与开始菜单；这些位置的写入可由 Sysmon 11 与文件审计捕获。注意合法软件安装器也常写开始菜单/桌面 `.lnk`，单凭路径与存在性不足以定性，需结合创建进程、参数内容、签名与用户预期；误报来源还包括 Office 快捷方式、维护脚本、企业部署工具与虚拟桌面代理。

- **关联事件与 ATT&CK**：`T1204.002`（User Execution: Malicious File，<https://attack.mitre.org/techniques/T1204/002/>）对应诱导用户打开伪装文件（含 `.lnk`）后执行；`T1547.001`（Boot or Logon Autostart Execution: Registry Run Keys / Startup Folder，<https://attack.mitre.org/techniques/T1547/001/>）对应写入 Startup 目录的变体。可关联安全日志 4688（进程创建与命令行）、PowerShell 4103/4104、Sysmon 1/11、文件哈希（Sysmon 1 `Hashes` 或 EDR 文件事件）与目标进程后续行为；库内未提供本卡专属规则；检测映射以这些事件字段与 ATT&CK 编号为准。

## 清理与回滚

本卡编写时未在宿主机运行脚本或生成 `.lnk`；以下步骤用于在隔离虚拟机/一次性目录实际验证后的完整回收：

- **删除生成产物**：删除默认输出 `.\out\cskf-lab.lnk`；若父目录 `.\out` 是本次由脚本创建的且为空，一并删除（`if ((Get-ChildItem -Force .\out).Count -eq 0) { Remove-Item .\out }`）。若测试时把 `<LNK_PATH>` 指向桌面、当前用户启动目录或公共启动目录，先确认文件名与创建时间，再只删除该自建 `.lnk`；写 `CommonStartup` 时用管理员终端删除并复验目录列表。若用 `--force` 覆盖了原有快捷方式，用事先备份的文件恢复并核对字段（不在真实用户目录做覆盖测试）。
- **删除目标与标记文件**：若双击测试过示例命令，删除其生成的 `%TEMP%\cskf-lnk-marker.txt`（`Remove-Item -LiteralPath "$env:TEMP\cskf-lnk-marker.txt" -ErrorAction SilentlyContinue`）；若测试时自建了测试 exe 或图标文件，一并删除。确认示例 `cmd.exe /c echo ...` 与 `powershell.exe -WindowStyle Hidden` 测试进程已退出（`Get-Process cmd,powershell -ErrorAction SilentlyContinue` 只核对本次测试启动的实例），不结束系统或其他用户进程。
- **清理临时配置、日志与脚本副本**：删除临时 `cskf.json`、重定向得到的 `verify.jsonl`/`stderr` 记录与按需另存的 `LNK快捷方式生成.ps1` 副本（若不在仓库内）；清除测试会话设置的 `CSKF_LNK_PATH`、`CSKF_TARGET_EXE`、`CSKF_ARGS`、`CSKF_WORKDIR`、`CSKF_ICON_SOURCE`、`CSKF_ICON_INDEX`、`CSKF_DESC`、`CSKF_LOG_LEVEL`、`CSKF_CONFIG`（PowerShell：`Remove-Item Env:CSKF_LNK_PATH,Env:CSKF_TARGET_EXE,Env:CSKF_ARGS,Env:CSKF_WORKDIR,Env:CSKF_ICON_SOURCE,Env:CSKF_ICON_INDEX,Env:CSKF_DESC,Env:CSKF_LOG_LEVEL,Env:CSKF_CONFIG -ErrorAction SilentlyContinue`；Bash：`unset CSKF_LNK_PATH CSKF_TARGET_EXE CSKF_ARGS CSKF_WORKDIR CSKF_ICON_SOURCE CSKF_ICON_INDEX CSKF_DESC CSKF_LOG_LEVEL CSKF_CONFIG`），再用 `Get-ChildItem Env:CSKF_*` 或 `env | grep '^CSKF_'` 复验为空。
- **系统状态确认**：本脚本不写注册表、不创建服务、不建计划任务、不改环境变量（仅读取），COM 对象在 `finally` 中释放；复验时确认 `Startup` 目录与桌面无自建 `.lnk` 残留、目标路径无残留文件、`--selftest` 仍能离线通过，且未把 `verify.jsonl`、说明临时文件或生成样本提交入库。如测试启用了 PowerShell ScriptBlock/模块日志或 Sysmon 配置，按测试前备份恢复采集配置并删除隔离采集副本。
- **失败回滚**：若 `--generate` 在创建父目录后 `Save()` 被拒，脚本会在异常分支删除本次创建且为空的父目录；若目录中已有其他文件则不删除，需人工核对后处理。若生成后发现二进制核对失败，按上表字段手工核对或直接删除该 `.lnk` 重新生成；不要用脚本修改系统自带快捷方式。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与外部依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-180 需求行：调用链、占位符、检测观测与交付约定）。本次按任务约束只写本卡文件，未更新目录 README 与交接清单。
- [Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、[Sigma 规则 README](../../../../检测响应/Sigma规则/README.md)、[YARA 文件规则 README](../../../../检测响应/YARA文件规则/README.md)：事件字段、启动目录观测与规则格式参考（本卡未采集实机事件）。

### 官方文档、标准与外部核对（取得日期 2026-12-23，文档核对）

| 标题 | 发布者 | 原始地址 | 核对内容 | 许可 |
| --- | --- | --- | --- | --- |
| [MS-SHLLINK] Shell Link Binary File Format | Microsoft（Open Specifications） | <https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-shllink/> | `ShellLinkHeader` 76 字节布局、`HeaderSize=0x4C`、`LinkCLSID`、`LinkFlags` 位定义、`LinkTargetIDList`、`LinkInfo`、`StringData` 顺序与 `ExtraData` 块签名/终止块 | Microsoft 文档许可（CC BY 4.0） |
| Shortcut Object（`WScript.Shell.CreateShortcut`） | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/shell/shortcut> | `CreateShortcut` 属性（`TargetPath`、`Arguments`、`WorkingDirectory`、`IconLocation`、`WindowStyle`、`Description`）与 `Save` 方法 | Microsoft 文档许可（CC BY 4.0） |
| IShellLinkW interface | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/shobjidl_core/nn-shobjidl_core-ishelllinkw> | `SetPath`、`SetArguments`、`SetWorkingDirectory`、`SetIconLocation`、`SetShowCmd`、`SetDescription` 及 `SW_SHOWMINNOACTIVE=7` 对应关系 | Microsoft 文档许可（CC BY 4.0） |
| IPersistFile interface | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/objidl/nn-objidl-ipersistfile> | `IPersistFile::Load`/`Save` 与 Shell Link 持久化对应关系 | Microsoft 文档许可（CC BY 4.0） |
| ExtractIconExW function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-extracticonexw> | `nIconIndex=-1` 返回图标总数与图标句柄释放约定 | Microsoft 文档许可（CC BY 4.0） |
| ShellExecuteExW function | Microsoft | <https://learn.microsoft.com/en-us/windows/win32/api/shellapi/nf-shellapi-shellexecuteexw> | 目标不存在时 Shell 执行失败与 `SEE_MASK_FLAG_NO_UI` 行为参考 | Microsoft 文档许可（CC BY 4.0） |
| PowerShell 5.1 about_Classes / PowerShell 语法 | Microsoft | <https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.core/about/about_classes> | PowerShell 类定义、`::new()` 与脚本运行时基线 | Microsoft 文档许可（CC BY 4.0） |
| MITRE ATT&CK T1204.002 Malicious File | The MITRE Corporation | <https://attack.mitre.org/techniques/T1204/002/> | User Execution: Malicious File 编号与名称 | CC BY-SA 4.0 |
| MITRE ATT&CK T1547.001 Registry Run Keys / Startup Folder | The MITRE Corporation | <https://attack.mitre.org/techniques/T1547/001/> | Boot or Logon Autostart Execution 编号与名称 | CC BY-SA 4.0 |

### 许可

本卡文字与 `LNK快捷方式生成.ps1` 脚本为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 Microsoft 产品名称、API 名称、文件格式名称、GUID、事件编号、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；未复制上游示例代码。示例中的 `C:\Windows\System32\cmd.exe`、`C:\Windows\System32\shell32.dll`、`%TEMP%\cskf-lnk-marker.txt`、`.\out\cskf-lab.lnk`、`127.0.0.1`（本卡不联网）与测试时间戳均为隔离靶场默认或虚构值，不含真实域名、公网 IP、令牌、凭据、密钥与真实主机信息。

取得日期：2026-12-23。
