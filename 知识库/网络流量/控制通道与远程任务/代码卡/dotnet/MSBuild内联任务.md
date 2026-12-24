# MSBuild 内联任务执行配置（R-C2X-178）
语言/运行时：MSBuild XML 项目文件（`.proj`，MSBuild 2003 XML 命名空间）＋内联 C#（`Language="cs"`，`Type="Fragment"`）；随附 Python 3.11+ 单文件模板生成、静态校验与隔离靶场运行辅助器 ｜ 平台与架构：Windows 10/11 x64（辅助器 `--selftest`/`--write` 跨平台可运行，`--run` 仅 Windows） ｜ 依赖与版本：.NET Framework 4.x MSBuild（`%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe` 与同目录 `Microsoft.Build.Tasks.v4.0.dll`）或 VS 2017/2019/2022 Build Tools MSBuild（15.0+/`Current`，`Microsoft.Build.Tasks.Core.dll` 中的 `RoslynCodeTaskFactory`）；Python 3.11+（仅标准库） ｜ 前提与权限：仅已授权隔离靶场与自建测试虚拟机；当前用户权限运行、无需管理员；仅用自写 `.proj` 与无害测试命令（默认只经 `cmd.exe` 向 `%TEMP%` 写一行标记文本）；.NET SDK 的 `dotnet msbuild` 不支持 `CodeTaskFactory` ｜ 动作：按四层配置渲染 `CodeTaskFactory` `.proj`（`<UsingTask>`、`<ParameterGroup/>`、`Type="Fragment"` 片段 `System.Diagnostics.Process.Start("<COMMAND>")`、`<Target Name="Build"><TASK_NAME/></Target>`）或 `RoslynCodeTaskFactory` 对照模板（`Microsoft.Build.Tasks.Core.dll` 与 `System.Diagnostics.Process` 引用）→ XML 解析与结构校验 → 探测并预检 MSBuild 宿主与工具集目录 DLL → 运行 `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe <PROJ_FILE> /nologo /v:minimal /t:Build`（可关 `/nr` 节点重用）并归类失败分支 ｜ 占位符：`<PROJ_FILE>`、`<TASK_NAME>`、`<COMMAND>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-178，面向防守方学习与隔离靶场教学，拆解「自写 `.proj` 内联任务 → `UsingTask` 指定任务工厂 → MSBuild 现场编译 C# 片段 → `Build` 目标调用自定义任务 → `Process.Start` 拉起子进程」这条执行链的配置语义、工具集/程序集前提、失败分支与主机遥测。MSBuild 是微软签名的系统自带生成引擎（Windows 10/11 的 .NET Framework 4.x 自带 v4.0.30319 版本），攻击者常借它绕过应用程序白名单执行代码；库内 LOLBAS 条目 [Msbuild.yml](../../../../参考资料/引用原文/开源红队工具手册/lolbas/yml/OSBinaries/Msbuild.yml) 将其归类为 `AWL Bypass` / `Execute`（`Privileges: User`，`MitreID: T1127.001`），支持 `.xml`、`.csproj`、`.proj`、Logger DLL 与 `.rsp` 响应文件等多种触发形态。本卡只聚焦 `.proj` 中的 `CodeTaskFactory` 内联任务与新版 `RoslynCodeTaskFactory` 对照，不涉及 Logger DLL、XSL 转换或远程投递。

本卡附带单文件 `msbuild_inline_check.py`（Python 3.11+，仅标准库），承担四项职责：

1. **模板生成与静态校验**：按四层配置合并出 `<PROJ_FILE>`、`<TASK_NAME>`、`<COMMAND>` 后生成完整自写 `.proj`（严格按清单行的 `CodeTaskFactory` 模板结构，或 `RoslynCodeTaskFactory` 对照结构），自动做 C# 字符串字面量转义，并用 `xml.etree.ElementTree` 回读校验 XML 命名空间、`UsingTask`/`TaskFactory`/`AssemblyFile`/`ParameterGroup`/`Reference`/`Code`/`Target` 结构与片段回读一致性。`--inspect <file>` 只读解析已有 `.proj`（不执行 MSBuild），输出任务工厂、引用集、代码哈希与危险 API 指示位，供蓝队排查可疑项目文件。
2. **宿主发现与预检**：静态核对 .NET Framework 64/32 位 `v4.0.30319` 目录、常见 Visual Studio / Build Tools 安装路径与 PATH 上的 `dotnet`，检查 `Microsoft.Build.Tasks.v4.0.dll`、`Microsoft.Build.Tasks.Core.dll` 与 `csc.exe` 是否位于预测的 `$(MSBuildToolsPath)` 目录，提前标出 `CodeTaskFactory` 遇 .NET SDK 宿主、`ToolsVersion` 与宿主工具集错位等高风险组合。
3. **受控写入与靶场运行**：`--write` 把生成的 `.proj` 写到 `<PROJ_FILE>`（默认拒绝覆盖不同内容，须 `--force`；内容完全相同则不重写以免多刷文件时间线）；`--write --run` 写入并在 Windows 靶场调用 MSBuild，`--run` 单独使用时要求磁盘上的 `<PROJ_FILE>` 与当前配置渲染结果一致。运行参数固定为 `<PROJ_FILE> /nologo /v:minimal /t:Build`（可选 `--no-node-reuse` 追加 `/nr:false`），捕获输出并按 D02 退出码映射结果。
4. **离线自检**：默认动作（无动作开关时等同 `--selftest`）在纯内存与注入的虚拟文件表上测试两种模板渲染、XML 回读、C#/XML 转义边界、四层配置优先级、`Process.Start` 参数陷阱说明对应的命令构造、宿主预检失败分支与 MSBuild 输出归类；**不写任何文件、不启动任何子进程、不联网**。

**安全边界**：

- 只在已授权隔离靶场、自建测试虚拟机或一次性测试目录中使用。`.proj` 内联任务不是沙箱：一旦把 `<COMMAND>` 换成其他命令，编译出的任务就会在运行 MSBuild 的当前用户身份下真实调用 `System.Diagnostics.Process.Start` 执行它。默认 `<COMMAND>` 为 `cmd.exe /c echo cskf-lab-msbuild-marker>"%TEMP%\cskf-msbuild-marker.txt"`，只经本机 `cmd.exe` 在 `%TEMP%` 写入一行测试文本，不联网、不下载、不持久化、不写注册表、不创建服务或计划任务。
- 源码与模板不写真实域名、公网 IP、令牌、凭据、密钥或外部服务地址；尖括号占位符只出现在卡头与说明/模板文字中，Python 源码只读取合并后的配置值。
- 配置注入、JSON Lines 日志与退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、分段与收尾格式按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；注释与文风按 [写作规范](../../../../../项目文档/写作规范.md)。相邻机制可参考同目录 [AddType内存编译.md](AddType内存编译.md)（R-C2X-168）与脚本宿主类卡片。
- **证据状态：文档核对**。本卡编写环境未运行 `MSBuild.exe`、未执行 `csc.exe`、未运行本卡 Python 自检脚本（离线静态编写与库内文件交叉核对），也未采集实机 Sysmon、4688、ETW 或 AppLocker/WDAC 事件；所有预期现象均按 MSBuild/.NET 机制与库内归档条目推理写明，不标作 `靶场实测`。

### 调用链关键约定与易错点

1. **清单行标准模板与调用顺序**。自写 `.proj` 模板（供阅读的单行紧凑形态，卡片生成器输出等价的多行缩进版本）为：
   ```xml
   <Project ToolsVersion="4.0" xmlns="http://schemas.microsoft.com/developer/msbuild/2003"><UsingTask TaskName="<TASK_NAME>" TaskFactory="CodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)\Microsoft.Build.Tasks.v4.0.dll"><ParameterGroup/><Task><Reference Include="System"/><Code Type="Fragment" Language="cs"><![CDATA[ System.Diagnostics.Process.Start("<COMMAND>"); ]]></Code></Task></UsingTask><Target Name="Build"><TASK_NAME/></Target></Project>
   ```
   条件：仅用于已授权隔离靶场自写 `.proj` 静态阅读；`<TASK_NAME>` 为合法 C# 标识符兼 XML 名，`<COMMAND>` 已转义且不含 `]]>`，实际构建需 .NET Framework MSBuild（非 `dotnet msbuild`）。
   检测/噪声：执行构建时产生 `MSBuild.exe` 加载 `Microsoft.Build.Tasks.v4.0.dll` 及 CodeDOM `csc.exe` 子进程，随后由 MSBuild 拉起 `<COMMAND>` 子进程。
   执行时 MSBuild 依次完成：加载 XML 并校验 `ToolsVersion` 工具集 → 注册 `<UsingTask>` 声明的自定义任务 `<TASK_NAME>` → 通过 `AssemblyFile` 指定的程序集找到 `TaskFactory`（`CodeTaskFactory`）→ 用任务工厂把 `<Task>` 内的 `Reference` 与 `Code` 编译成托管任务类（`Fragment` 片段被包进任务 `Execute()` 方法体，末尾默认补 `return true;`）→ 构建 `<Target Name="Build">` 并执行其中的 `<TASK_NAME/>` → 调用该任务的 `Execute()`，在 MSBuild 进程内执行 `System.Diagnostics.Process.Start("<COMMAND>")` 创建子进程。模板根元素**必须带 `xmlns="http://schemas.microsoft.com/developer/msbuild/2003"`**，且模板没有设置 `DefaultTargets`，因此运行命令显式带 `/t:Build` 指定目标；`/nologo` 关闭版权横幅，`/v:minimal` 只输出错误、警告与关键摘要，减少无关构建日志噪声。

2. **三个占位符的转义与作用域（最易出错处）**。
   - `<PROJ_FILE>`：传入 MSBuild 的项目文件路径，本卡辅助器限定以 `.proj` 结尾（排除 `.sln`/`.csproj` 以便与正常开发项目区分，也与清单行「非 `.sln`/`.csproj` 的 `.proj`」检测观测对齐），不含 `<`、`>`、NUL，长度 ≤260 字符。
   - `<TASK_NAME>`：同时出现在 XML 属性 `TaskName="..."`、子元素标签 `<TASK_NAME/>` 和生成的 C# 类名中，因此必须是合法 C# 标识符兼 XML 名（本卡限定 `^[A-Za-z_][A-Za-z0-9_]{0,127}$`，如 `CskfLabTask`）。含 `-`、空格或以数字开头都会在 XML 解析或类名编译阶段失败。
   - `<COMMAND>`：嵌入在 CDATA 内的 **C# 字符串字面量**中，所以要过两道关：① C# 字符串转义——反斜杠 `\` 须变成 `\\`，双引号 `"` 须变成 `\"`，控制字符转成 `\uXXXX`（例如命令含 Windows 路径 `C:\tools\a.exe`，写进 C# 源码时必须是 `"C:\\tools\\a.exe"`）；② XML CDATA 约束——命令里**不能出现 `]]>`**，否则会提前闭合 `<![CDATA[` 造成 XML 语法错误（本卡校验器直接以 `E_ARG` 拒绝含 `]]>`、换行或 NUL 的命令，拒绝拼写错误静默变成坏模板）。此外 `<Code>` 文本会经过 MSBuild 属性展开：命令中若含 `$(Xxx)`，MSBuild 会先按项目属性求值；本卡默认命令用 `%TEMP%`（百分号形式）交给子进程 `cmd.exe` 展开，不触发 MSBuild 的 `$(...)` 属性替换。

3. **运行命令、32/64 位目录与节点重用（决定进程树形态）**。清单行指定：
   ```text
   %SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe <PROJ_FILE> /nologo /v:minimal /t:Build
   ```
   - 在默认不带 `/m`（multi-process）的单节点构建里，内联任务的 `Execute()` 在主 `MSBuild.exe` 进程内执行，`Process.Start` 拉起的 `<COMMAND>` 子进程的父进程就是这台 `MSBuild.exe`。若调用方加了 `/m` 或宿主配置了外部节点，任务可能在子节点 `MSBuild.exe`（父进程仍为外层 `MSBuild.exe`）中运行，`<COMMAND>` 变成外层 `MSBuild.exe` 的**孙进程**——检测关联应按进程树回溯而不只看一层 `ParentProcessId`。
   - 命令行 MSBuild 默认开启 `/nodeReuse:true`（`/nr`）：构建结束后某些 `MSBuild.exe` 节点会驻留约 15 分钟等待复用，主进程在本场景不派生额外节点时仍会及时退出，但加上 `/nr:false`（辅助器 `--no-node-reuse`）可保证所有工作节点在构建结束即退出，避免后台驻留进程干扰后续实验与父子链时间线。
   - 若从 **32 位**进程（如 32 位 `cmd.exe`、`SysWOW64\WindowsPowerShell\v1.0\powershell.exe`）启动 `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe`，Windows WOW64 文件系统重定向可能把路径重定向到 32 位 `Framework` 目录，得到 32 位 MSBuild；不影响本卡纯托管片段与 `cmd.exe` 测试，但文件路径审计会出现 `SysWOW64` 重定向记录。
   - 这条链在默认测试命令下**没有任何网络连接**（无 Sysmon 3 / Sysmon 22），也不需要管理员权限；但 LOLBAS 与部分厂商规则（见 `Msbuild.yml` 第 61–72 行）专门把「MSBuild 发起网络连接」列为强特征，防守规则应区分本机编译噪声与网络外联。

4. **`CodeTaskFactory` 与 CodeDOM：为什么会有 `csc.exe` 子进程和 `%TEMP%` 随机 `.cs`/`.dll`**。`CodeTaskFactory`（`Microsoft.Build.Tasks.CodeTaskFactory`）位于 `Microsoft.Build.Tasks.v4.0.dll`，底层走 .NET Framework **CodeDOM**（`CSharpCodeProvider`）。在经典 .NET Framework 上，CodeDOM 编译器包装器会调用框架目录下的命令行编译器 `csc.exe` 完成实际编译，并在有效临时目录（当前用户的 `%TEMP%`，常见形如 `C:\Users\<用户>\AppData\Local\Temp\`，由 `GetTempPath()` 决定）创建临时源文件、编译器命令行/响应文件和临时输出 DLL。即使任务工厂以内存方式装载编译结果，临时文件在磁盘上的**创建（Sysmon 11 FileCreate）与随后删除（Sysmon 23 FileDelete，前提是配置了删除审计）**仍会成对出现；若进程被强杀（`TerminateProcess`）或崩溃导致清理逻辑未跑完，随机临时文件会残留在 `%TEMP%`。此外内嵌 `csc.exe` 路径形如 `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe`，其命令行带 `/out:` 临时路径与临时 `.cs` 文件名，父进程为 `MSBuild.exe`（或编译节点）——这是 CodeTaskFactory 分支**独有的编译子进程遥测**，它出现的时点早于 `<COMMAND>` 子进程。另一个实用边界：随 .NET Framework 4.x 自带的老版 `csc.exe` 仅支持到 C# 5 语法，片段里写现代 C# 语法（如字符串插值 `$""`、模式匹配）会报 `CSxxxx` 编译错误。

5. **`RoslynCodeTaskFactory` 对照模板：工具集、程序集与引用集差异**。VS 2017 及以上 / Build Tools 的 MSBuild（15.0+）提供 `RoslynCodeTaskFactory`，放在 `Microsoft.Build.Tasks.Core.dll` 中，用 Roslyn（`Microsoft.CodeAnalysis.CSharp`）**在当前 MSBuild 进程内编译并直接 `Assembly.Load` 内存字节**：
   - 对照模板核心写法（多行展开版）：
     ```xml
     <Project ToolsVersion="Current" xmlns="http://schemas.microsoft.com/developer/msbuild/2003">
       <UsingTask TaskName="CskfLabTask" TaskFactory="RoslynCodeTaskFactory" AssemblyFile="$(MSBuildToolsPath)\Microsoft.Build.Tasks.Core.dll">
         <ParameterGroup />
         <Task>
           <Reference Include="System" />
           <Reference Include="System.Diagnostics.Process" />
           <Code Type="Fragment" Language="cs"><![CDATA[
     System.Diagnostics.Process.Start("cmd.exe /c echo cskf-lab-msbuild-marker>\"%TEMP%\\cskf-msbuild-marker.txt\"");
     ]]></Code>
         </Task>
       </UsingTask>
       <Target Name="Build">
         <CskfLabTask />
       </Target>
     </Project>
     ```
   - **`Reference` 必须含 `System.Diagnostics.Process` 所在程序集**。清单行特别提示 `Language="cs"` 时 `<Reference>` 需覆盖 `System.Diagnostics.Process`：在 Roslyn 按显式引用集编译时，框架默认引用集并不保证包含该类型所在程序集（现代 .NET/框架门面拆分下它在 `System.Diagnostics.Process.dll`，经典 .NET Framework 下类型转发与实现分布在 `System.dll`/`System.Diagnostics.Process`），缺引用会出现 `CS0103`（`Process` 不存在）、`CS0246` 或 `CS0012`（缺少程序集引用）编译错误。对照模板同时给出 `System` 与 `System.Diagnostics.Process` 两个 `<Reference>`，兼顾经典与现代宿主引用解析。
   - **与 `CodeTaskFactory` 的检测分界**：Roslyn 进程内编译**不派生 `csc.exe`**，也**不向 `%TEMP%` 写随机 `.cs`/`.dll` 任务程序集文件**（除非另开 `/bl` 二进制日志或 MSBuild 自身临时文件），所以只靠 Sysmon 11 `%TEMP%` 随机 `.cs`/`.dll` 会漏掉 `RoslynCodeTaskFactory`；共同可靠的观测仍是 Sysmon 1 `MSBuild.exe` 命令行与父进程、`MSBuild.exe`（或其工作节点）创建 `<COMMAND>` 子进程、以及加载阶段模块/程序集特征。
   - **`Process.Start(string)` 的重载陷阱**：在 .NET Framework 下 `Process.Start(string)` 常能借 ShellExecute 处理带参数的单串命令；而在 .NET（Core/5+，如部分新版 Build Tools 或 `dotnet msbuild` 宿主）上 `Process.Start(string)` 会把整串当作可执行文件路径，含空格参数时抛 `Win32Exception`（「系统找不到指定的文件」）。本卡保留清单行的 `Process.Start("<COMMAND>")` 单串形式并在失败表中写明该差异；若实验环境属于现代 .NET 且命令带复杂参数，应把片段改写为 `Process.Start(new System.Diagnostics.ProcessStartInfo("<EXE>", "<ARGS>"))`（手改自写 `.proj` 即可，或先用不含参数的可执行文件路径验证链路）。
   - `<ParameterGroup/>` 为空表示该内联任务无公开参数、`<TASK_NAME/>` 不带属性，命令在模板生成期就固化进 C# 片段；正常项目开发若把参数放在 `<ParameterGroup><Parameter Name="Cmd" Type="System.String" Required="true" /></ParameterGroup>` 并在 `<TASK_NAME Cmd="..." />` 传入，可避免命令字面量固化在片段里，但 `<UsingTask>`/`TaskFactory` 结构特征不变（本卡按清单行采用空 `ParameterGroup`）。

6. **失败分支一：仅有 .NET SDK 的 `MSBuild.exe` / `dotnet msbuild` 缺 `CodeTaskFactory`**。.NET SDK（例如 `C:\Program Files\dotnet\sdk\<版本>\MSBuild.dll`，经 `dotnet msbuild` 或对应宿主启动）运行在 **.NET（Core 系）运行时**上。`CodeTaskFactory` 依赖 .NET Framework 的 CodeDOM 外部编译器机制，微软明确其**不支持在 .NET Core / .NET 5+ 的 `dotnet msbuild` 中使用**：项目加载到 `<UsingTask>` 实例化任务工厂时会报任务工厂无法加载/找不到（常见错误码形如 `MSB4062`，文本含 `task factory`、`could not be loaded`、`CodeTaskFactory` 或本地化「任务工厂」提示），MSBuild 以非零退出码（通常 `1`）结束，`<Target>` 不会执行，`Process.Start` 也不会发生。此时即使把 `AssemblyFile` 硬指到 `C:\Windows\Microsoft.NET\Framework64\v4.0.30319\Microsoft.Build.Tasks.v4.0.dll`，跨运行时装载 .NET Framework 任务程序集同样会失败。对照下，**VS / Build Tools 自带 MSBuild（跑在 .NET Framework 4.x 上的桌面版 MSBuild.exe）既支持 `CodeTaskFactory` 也支持 `RoslynCodeTaskFactory`**——因此本卡「.NET SDK 宿主」与「VS Build Tools 宿主」必须严格区分，不能把所有带 `MSBuild` 字样的路径当成同一运行时。

7. **失败分支二：`ToolsVersion` 与宿主不匹配，`$(MSBuildToolsPath)` 指向错误目录**。`AssemblyFile="$(MSBuildToolsPath)\Microsoft.Build.Tasks.v4.0.dll"` 依赖宏 `$(MSBuildToolsPath)` 的解析结果，而不是固定绝对路径：
   - 当宿主是 `%SystemRoot%\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe` 且项目 `ToolsVersion="4.0"` 时，`$(MSBuildToolsPath)` 正常解析为 `...\Microsoft.NET\Framework64\v4.0.30319\`，该目录自带 `Microsoft.Build.Tasks.v4.0.dll` 与 `csc.exe`，链路成立。
   - 当把这份 `ToolsVersion="4.0"` 的模板交给 **VS 2017/2019/2022 Build Tools 的 `MSBuild.exe`** 运行时，`ToolsVersion="4.0"` 属于旧工具集版本，MSBuild 的工具集解析会按宿主注册/内置工具集表映射 `MSBuildToolsPath`（常指向 VS 的 `MSBuild\Current\Bin` 或对应工具集目录）；该目录通常只有 `Microsoft.Build.Tasks.Core.dll` 而没有旧名 `Microsoft.Build.Tasks.v4.0.dll`，于是任务工厂程序集找不到（典型 `MSB4062`「任务无法从程序集加载 / 找不到指定程序集」），任务不执行。
   - 反过来，把 `ToolsVersion` 写成超出当前宿主支持集合的版本（例如给只认旧工具集的宿主传不支持的版本号），项目会在进入目标执行**之前**就因工具集版本无效而报错退出；本卡辅助器允许用 `--tools-version` 显式覆盖模板值（如把 `CodeTaskFactory` 模板改成 `ToolsVersion="16.0"` 或把 Roslyn 模板改成 `ToolsVersion="4.0"`），专门用于在隔离靶场复现「预检 WARN 提示 `$(MSBuildToolsPath)` 预测目录缺 DLL → 实跑 MSBuild 报任务工厂/工具集错误」的教学对照。预检只记录预测与告警、不替 MSBuild 做决定（宿主可执行文件本身不存在时才拒绝启动），保证失败现象来自真实 MSBuild 输出。

8. **其他常见失败分支与策略拦截**。
   - `Process.Start` 目标不可执行或路径不存在：任务 `Execute()` 内抛 `System.ComponentModel.Win32Exception` / `FileNotFoundException`，未捕获异常沿任务边界冒泡，MSBuild 报任务执行失败（输出异常类型与简短原因），MSBuild 进程返回非零；此时内联任务编译本身可能已成功，所以 `%TEMP%` 的 `.cs`/`.dll` 编译痕迹与 Sysmon 11 已产生，但 `<COMMAND>` 子进程未创建。
   - `<PROJ_FILE>` 语法错误或 XML 不闭合：MSBuild 项目解析阶段报错退出（非零），不创建编译临时文件。
   - 输出目录或 `%TEMP%` 写入被拒：写 `.proj` 阶段由辅助器抛 `E_PERM`（退出 4）；MSBuild 编译写临时文件被拒或 `Process.Start` 访问被拒则表现为构建失败或权限异常。
   - **AppLocker / SRP / WDAC（App Control for Business）**：若策略拒绝 `MSBuild.exe` 本身，`CreateProcess` 返回 Win32 错误 **1260**（`ERROR_ACCESS_DISABLED_BY_POLICY`，「此程序被组策略阻止」）或 5（拒绝访问）；若 MSBuild 能启动但 DLL/任务程序集被 WDAC 策略拦截，任务工厂或动态程序集加载失败并产生 `Microsoft-Windows-AppLocker` / `AppControl`（CodeIntegrity）事件日志。微软「推荐阻止规则」（LOLBAS `Msbuild.yml` 第 72 行引用）在受管工作站上建议直接拦截 MSBuild 等开发者工具。`Msbuild.yml` 第 73 行的防守基线也写明：**工作站（非构建服务器）上正常不应出现 `Msbuild.exe` 运行**——在开发/构建服务器上则需按构建账号与目录白名单建基线，避免误伤 CI 构建。

9. **ATT&CK 归属与本卡自检边界**。本机制的主映射为 **T1127.001**（Trusted Developer Utilities Proxy Execution: MSBuild，子技术属于 T1127 家族）以及需求行列出的 **T1218**（System Binary Proxy Execution，系统二进制代理执行上位技术语境；MSBuild 在 LOLBAS 中作为受信任微软签名二进制代理执行代码）。本卡 Python 辅助器本身不是攻击程序：它的 `--selftest` 与 `--inspect` 不启动 MSBuild；`--write` 只写自写 XML；只有显式加 `--run` 才会在 Windows 靶场启动 MSBuild，并把 MSBuild 进程的真实退出码记录在 JSONL 日志 `msg` 中、对外返回按 D02 0–4 归类的辅助器退出码（避免把 MSBuild 非标准退出码直接当作 D02 退出码）。

## 配置、占位符与日志

只列本卡用到的占位符：`<PROJ_FILE>`、`<TASK_NAME>`、`<COMMAND>` 不在 D02 第 2 节固定表中，按需求行与 D02 `<NAME>` 命名/四层注入规则在本卡声明为卡内占位符（跨卡复用前应先登记 D02 第 2 节并同步术语表，做法同库内 R-C2X-87、R-C2X-168、R-C2X-175 卡）；`<CONFIG_FILE>`、`<LOG_LEVEL>` 来自 D02 第 2.4 节。Python 源码内不出现尖括号占位符字面量，只读取合并后的配置字段。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 编译期宏（Python 对应常量） | 命令行 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- | --- |
| `<PROJ_FILE>`（本卡声明） | path，默认 `./out/inline-task.proj`；长度 1–260，不含 `<`、`>`、NUL，须以 `.proj` 结尾（大小写不敏感） | `proj_file` | `CSKF_PROJ_FILE` | `CSKF_PROJ_FILE_DEFAULT`（`DEFAULT_PROJ_FILE`） | `--proj-file` | 生成的自写项目文件路径；传给 MSBuild 的位置参数，`<PROJ_FILE>` 不存在时按是否显式给出及动作决定行为 |
| `<TASK_NAME>`（本卡声明） | string，默认 `CskfLabTask`；`^[A-Za-z_][A-Za-z0-9_]{0,127}$` | `task_name` | `CSKF_TASK_NAME` | `CSKF_TASK_NAME_DEFAULT`（`DEFAULT_TASK_NAME`） | `--task-name` | 同时写入 `UsingTask TaskName`、C# 任务类名与 `Build` 目标内的 `<TASK_NAME/>` 元素名 |
| `<COMMAND>`（本卡声明） | string，默认 `cmd.exe /c echo cskf-lab-msbuild-marker>"%TEMP%\cskf-msbuild-marker.txt"`；长度 1–512，单行，不含 `]]>` 与 NUL | `command` | `CSKF_COMMAND` | `CSKF_COMMAND_DEFAULT`（`DEFAULT_COMMAND`） | `--command` | 嵌入 C# 片段 `System.Diagnostics.Process.Start("...")` 的命令；生成器自动做 C# 字面量转义；只填无害测试命令 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定不存在退出 1 | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `CSKF_CONFIG_DEFAULT`（`DEFAULT_CONFIG_PATH`） | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN`/`Infinity`；未知字段只记字段名（WARN） |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | `CSKF_LOG_LEVEL_DEFAULT`（`DEFAULT_LOG_LEVEL`） | `--log-level` | `stderr` JSON Lines 过滤阈值，低于该级别不写 |

脚本自有选项（不属于 D02 固定占位符，同样支持 `--msbuild`/`--mode` 等显式控制）：

- 动作开关（互斥规则见下）：`--selftest`（默认；纯内存与虚拟文件表离线自检，不写文件、不起子进程）、`--write`（把生成并校验过的 `.proj` 写到 `<PROJ_FILE>`，跨平台可用）、`--run`（仅 Windows；单独用时要求 `<PROJ_FILE>` 已存在且与当前配置渲染一致；可与 `--write` 同用表示先写后跑）、`--inspect <file>`（只读解析已有 `.proj` 并输出结构与风险指示摘要，不启动 MSBuild）、`--list-hosts`（只读列出本机候选 MSBuild 宿主及 DLL 检查结果，不启动任何程序）。`--selftest` 不能与 `--write`/`--run`/`--inspect`/`--list-hosts` 组合；不带任何动作开关时默认执行 `--selftest`。
- 模板与宿主选项：`--mode codetask|roslyn`（默认 `codetask`；对应 JSON `mode`、环境变量 `CSKF_MODE`）、`--tools-version <版本>`（默认随模式取 `4.0` 或 `Current`；可故意填不匹配版本以测试 `ToolsVersion` 失败分支；JSON `tools_version`、环境变量 `CSKF_TOOLS_VERSION`）、`--msbuild <MSBuild.exe或dotnet路径>`（显式指定宿主，覆盖自动发现；JSON `msbuild_path`、环境变量 `CSKF_MSBUILD_PATH`）、`--timeout <秒>`（默认 `60`，范围 1–300；JSON `timeout_sec` 整数）、`--no-node-reuse`（向 MSBuild 追加 `/nr:false`，避免工作节点驻留）、`--force`（允许 `--write` 覆盖不同内容的已有 `<PROJ_FILE>`）、`--help`（打印用法退出 0，不读配置）。

合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 默认常量。JSON 中 `proj_file`/`task_name`/`command`/`log_level`/`mode`/`tools_version`/`msbuild_path` 必须是字符串，`timeout_sec` 必须是整数（布尔不算整数）；类型不符退出 3（`E_VERIFY`）。JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB 退出 3（`E_JSON`）；格式/范围/枚举不符、显式 `--config` 不存在或 `--write` 目标已存在不同内容但未加 `--force` 退出 1（`E_ARG`）；配置读取权限被拒退出 4（`E_PERM`）。`<COMMAND>` 为脱敏起见**不写入 JSONL 日志**，只记长度（`command_len`）与 SHA-256 前 8 位十六进制（`command_sha8`）。

隔离靶场 `cskf.json` 示例（仅列常用字段，合法 JSON，可用 `jq -e . cskf.json` 校验；不含真实令牌、凭据、主机与外部地址）：

```json
{
  "proj_file": "./out/inline-task.proj",
  "task_name": "CskfLabTask",
  "command": "cmd.exe /c echo cskf-lab-msbuild-marker>\"%TEMP%\\cskf-msbuild-marker.txt\"",
  "mode": "codetask",
  "tools_version": "4.0",
  "timeout_sec": 60,
  "log_level": "INFO"
}
```

条件：仅在隔离靶场临时目录使用，测试后连同生成的 `.proj` 和标记文件一起删除，不提交入库；JSON 字符串中的 `\\` 解码后对应命令里的单个反斜杠 `\`，`\"` 解码后对应命令里的双引号 `"`（生成器会再按 C# 规则转成 `\\` 与 `\"` 写入 `.proj`）。默认 `./cskf.json` 不存在时跳过 JSON 层并记 WARN，显式 `--config` 不存在退出 1。JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只访问该单个文件（主机文件审计可能见读取记录），不产生子进程或网络连接；`config.loaded` 只记模式、工具集版本、任务名、命令长度与摘要前 8 位、日志级别，不输出 `<COMMAND>` 原文或配置文件全文；未知字段只记字段名。

`stderr` 日志按 D02 第 4 节输出 JSON Lines，不新增固定字段：固定字段 `ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `msbuildlab`）、`event`、`session_id`（空串）、`task_id`（空串）、`rc`（0–4）、`msg`（单行 ≤256 字符，去换行），可选 `err`、`bytes`、`duration_ms`（不使用 `remote_addr`，本卡流程无网络对端）。事件名集合：`config.loaded`、`config.unknown_field`（WARN）、`config.default_missing`（WARN）、`proj.written`、`proj.reused`（内容相同未重写）、`proj.unchanged`（`--run` 复用已有一致文件）、`preflight.checked`、`preflight.mismatch`（WARN）、`hosts.listed`（DEBUG）、`inspect.done`、`selftest.begin`、`selftest.case`（DEBUG）、`selfcheck.ok`、`run.start`、`run.result`、`interrupted`、`fatal`。这些是**本辅助器自产日志**，不是 MSBuild 构建日志，也不是 Windows 事件或 Sysmon 记录。

一条虚构的成功流程日志示例（时间戳、摘要与字节数为示意值，不是实测输出；演示 `--write --run` 默认标记命令链路）：

```jsonl
{"ts":"2026-12-23T08:00:00.100Z","level":"INFO","component":"msbuildlab","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: mode=codetask tv=4.0 task=CskfLabTask command_len=67 command_sha8=1a2b3c4d log_level=INFO json_loaded=true"}
{"ts":"2026-12-23T08:00:00.108Z","level":"INFO","component":"msbuildlab","event":"proj.written","session_id":"","task_id":"","rc":0,"msg":"proj written: status=created task=CskfLabTask factory=CodeTaskFactory","bytes":614}
{"ts":"2026-12-23T08:00:00.112Z","level":"INFO","component":"msbuildlab","event":"preflight.checked","session_id":"","task_id":"","rc":0,"msg":"preflight: has_v4=1 has_core=0 has_csc=1 compatible=1 predicted_tools_dir_matches_mode"}
{"ts":"2026-12-23T08:00:00.115Z","level":"INFO","component":"msbuildlab","event":"run.start","session_id":"","task_id":"","rc":0,"msg":"starting msbuild host: C:\\Windows\\Microsoft.NET\\Framework64\\v4.0.30319\\MSBuild.exe /nologo /v:minimal /t:Build"}
{"ts":"2026-12-23T08:00:01.420Z","level":"INFO","component":"msbuildlab","event":"run.result","session_id":"","task_id":"","rc":0,"msg":"msbuild finished: msbuild_rc=0 marker_present=true out_sha8=8f00e123","bytes":210,"duration_ms":1305}
```

条件：仅在已授权隔离靶场运行辅助器时查看；`stderr` 重定向到仅当前用户可读写的受控文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；示例中的 `command_sha8`、`bytes`、`duration_ms` 仅示意字段形态。
检测/噪声：日志为辅助器自产记录而非系统遥测；`msg`/`err` 不含 `<COMMAND>` 原文、C# 片段全文、凭据或令牌；`run.result` 的 `msbuild_rc` 是 MSBuild 子进程退出码，日志行的 `rc` 是 D02 0–4 分类码。

| 退出码 | 短码 | 触发场景（本卡辅助器实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部离线断言通过并输出 `self-check ok`；`--inspect`/`--list-hosts`/`--write` 成功；`--run` 中 MSBuild 返回 0 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数、缺值、动作开关冲突、`task_name` 非标识符、`command` 含 `]]>`/换行/超 512 字符、`proj_file` 不以 `.proj` 结尾、`tools_version` 或 `mode` 非法、`timeout_sec` 越界或非整数、显式 `--config` 不存在、`--write` 目标已有不同内容且未加 `--force`（`E_ARG`）；宿主 `MSBuild.exe`/`dotnet` 路径不存在、内联任务工厂程序集在预测 `$(MSBuildToolsPath)` 缺失而实跑失败归入缺件（`E_NOT_FOUND`） |
| 2 | `E_TIMEOUT` / `E_INTERNAL` | `--run` 等待 MSBuild 超过 `--timeout`（`E_TIMEOUT`）；写 `.proj` 非权限 I/O 失败、辅助器未预期异常、用户中断 `KeyboardInterrupt`（`E_INTERNAL`） |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、重复键、`NaN`/`Infinity`、顶层非对象、空文件、超 1 MiB（`E_JSON`）；JSON 字段类型不符、XML 解析失败/命名空间错误/`UsingTask` 或 `Target` 结构不符/片段回读不一致、MSBuild 实跑非零且属于编译错误/XML 错误/ToolsVersion 无效或 C# 片段报错（`E_VERIFY`） |
| 4 | `E_PERM` | 配置、已有 `.proj` 或输出目录读取/写入权限被拒（`PermissionError`）；MSBuild 实跑输出命中访问被拒或 AppLocker/WDAC/SRP 策略拦截（WinError 1260/5、`Access is denied`、`拒绝访问`） |

构建：无编译步骤（辅助器为 Python 3.11+ 仅标准库脚本，保存为 `msbuild_inline_check.py`；如需语法检查可在隔离目录运行 `python -m py_compile msbuild_inline_check.py` 并随后删除生成的 `__pycache__`；真实执行内联任务需 Windows 10/11 x64 的 .NET Framework 4.x MSBuild（含 `Microsoft.Build.Tasks.v4.0.dll`）或 VS 2017+ Build Tools MSBuild（含 `Microsoft.Build.Tasks.Core.dll`），不在库内提交 `.proj` 编译产物或临时 DLL）。

校验：`python msbuild_inline_check.py --selftest`（离线纯内存自检，用注入的虚拟文件表核对模板渲染、XML 解析、转义、四层配置、宿主预检与退出码归类，不写文件、不启动 MSBuild、不联网；期望 `stdout` 最后一行 `self-check ok`、进程退出码 0，`stderr` 为 D02 JSON Lines，可另加 `2>verify.jsonl` 后用 `jq -c . verify.jsonl` 核对；靶场实机运行另用 `python msbuild_inline_check.py --write --run --no-node-reuse`，预期退出 0 且 `%TEMP%\cskf-msbuild-marker.txt` 内容为 `cskf-lab-msbuild-marker`；本卡未实机执行这两条命令）。

## 代码单元

辅助器源码按职责分为 10 段，下方每段依次给出解析、一个代码块与紧邻的 `条件：`、`检测/噪声：` 两行；各段按源码顺序拼合（去掉各块首行 `# msbuild_inline_check.py 第 n/10 段` 注释后拼接也等价）即得可由 `构建：`/`校验：` 命令处理的单文件 `msbuild_inline_check.py`。第 1–3 段为常量日志、命令行与四层配置合并，第 4–5 段为 `.proj` 模板渲染与 XML 结构校验，第 6 段为 MSBuild 宿主发现与工具集预检，第 7–8 段为文件写入、MSBuild 命令/失败归类、只读检查与进程运行，第 9–10 段为离线自检与 `main` 入口。注释按 [写作规范](../../../../../项目文档/写作规范.md)「详尽注释」与 D02 第 7.1 节补写。

### 1. 文件头、常量、受控错误与 JSON Lines 日志

本段给出 `msbuild_inline_check.py` 的模块说明、标准库导入、D02 退出码与日志阈值、大小/长度上限、隔离靶场默认常量、字段正则、`CheckError` 受控错误类与 `emit_log`。`emit_log` 向 `stderr` 写单行 JSON（`component` 固定为 `msbuildlab`），低于阈值丢弃，`msg`/`err` 限长并去掉换行，写失败不改变程序退出码；不在源码中硬编码任何尖括号占位符字面量。

```python
# msbuild_inline_check.py 第 1/10 段：文件头、常量、受控错误与 JSON Lines 日志
"""MSBuild 内联任务（.proj UsingTask CodeTaskFactory / RoslynCodeTaskFactory）教学辅助器。

仅用于已授权隔离靶场：按四层配置生成自写 .proj、做 XML 结构校验、只读检查已有
项目文件、静态探测 MSBuild 宿主并在显式 --run 时启动 MSBuild 执行无害测试命令。
所有默认值只写本机 %TEMP% 测试标记文件，不联网、不写真实域名/令牌/密钥。
日志字段、四层配置与退出码 0-4 按 R-C2X-D02 公共约定。
"""
from __future__ import annotations

import datetime
import hashlib
import json
import locale
import os
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field, replace
from typing import Any, Callable

# D02 第 5.1 节进程退出码：0 成功、1 参数/缺件、2 超时/内部错误、3 校验失败、4 权限不足。
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# D02 第 4.1 节日志级别阈值；低于当前阈值的日志不输出。
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_STATE = {"threshold": 1}

# 大小与超时上限：配置文件 ≤1 MiB（D02），单个 .proj ≤256 KiB，运行输出捕获上限 4 MiB。
MAX_CONFIG_BYTES = 1048576
MAX_PROJ_BYTES = 262144
MAX_RUN_OUTPUT_CHARS = 4194304

# MSBuild 项目文件的固定 XML 命名空间；缺失该命名空间会导致元素无法被 MSBuild 识别。
MSBUILD_NS = "http://schemas.microsoft.com/developer/msbuild/2003"

# 隔离靶场默认值；只指向本机相对路径、测试任务名与 %TEMP% 文本标记，不含网络地址。
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_PROJ_FILE = "./out/inline-task.proj"
DEFAULT_TASK_NAME = "CskfLabTask"
DEFAULT_COMMAND = 'cmd.exe /c echo cskf-lab-msbuild-marker>"%TEMP%\\cskf-msbuild-marker.txt"'
DEFAULT_LOG_LEVEL = "INFO"
DEFAULT_MODE = "codetask"
DEFAULT_TIMEOUT_SEC = 60

# 字段格式：任务名必须同时是合法 C# 标识符与 XML 元素名；工具集版本限 Current 或数字点分。
TASK_NAME_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,127}$")
TOOLS_VERSION_RE = re.compile(r"^(?:Current|[0-9]{1,2}\.[0-9]{1,2}(?:\.[0-9]{1,4})?)$")
PLACEHOLDER_RE = re.compile(r"<[A-Z][A-Z0-9_]{1,31}>")
MSBUILD_ERROR_LINE_RE = re.compile(r"^.*\berror\s+(?:MSB|CS)\d+.*$", re.IGNORECASE | re.MULTILINE)

# 本卡识别的 JSON 字段集合；未列出的字段只记字段名 WARN，不读取也不打印其值。
KNOWN_CONFIG_FIELDS = {
    "proj_file", "task_name", "command", "log_level",
    "mode", "tools_version", "timeout_sec", "msbuild_path",
}


class CheckError(Exception):
    """受控错误：code 为 D02 退出码（0-4），short 为 E_* 短码，detail 为简短中文原因。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


def _json_escape(value: str) -> str:
    """把文本转成 JSON 字符串内部内容（不含外层引号）；非 ASCII 字符原样保留。"""
    # 复用标准库 JSON 编码器保证引号、反斜杠与控制字符转义完全符合 RFC 8259
    return json.dumps(value, ensure_ascii=False)[1:-1]


def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, bytes_count: int | None = None,
             duration_ms: int | None = None) -> None:
    """按 D02 第 4 节向 stderr 输出一条 JSON Lines；输入级别、事件名、rc 与摘要。

    输出：无返回值；低于 _LOG_STATE['threshold'] 时不写。session_id/task_id 恒空串，
    msg 与可选 err 去除换行并截断到 256 字符；stderr 写异常被忽略，不影响退出码。
    """
    # 级别过滤：未知级别按 ERROR 处理，正常调用方传入 DEBUG/INFO/WARN/ERROR
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        return
    now = datetime.datetime.now(datetime.timezone.utc)
    # RFC 3339 UTC 毫秒时间戳，固定以 Z 结尾，不使用本地时区
    ts = now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"
    clean_msg = msg.replace("\r", " ").replace("\n", " ")[:256]
    line = (
        '{"ts":"' + ts + '","level":"' + level + '","component":"msbuildlab",'
        '"event":"' + _json_escape(event) + '","session_id":"","task_id":"",'
        '"rc":' + str(int(rc)) + ',"msg":"' + _json_escape(clean_msg) + '"'
    )
    # 可选字段只在传入时出现，避免写 null 占位（D02 4.1）
    if err is not None:
        clean_err = err.replace("\r", " ").replace("\n", " ")[:256]
        line += ',"err":"' + _json_escape(clean_err) + '"'
    if bytes_count is not None:
        line += ',"bytes":' + str(max(0, int(bytes_count)))
    if duration_ms is not None:
        line += ',"duration_ms":' + str(max(0, int(duration_ms)))
    # 写出并立即刷新；管道关闭或磁盘满等写失败不改变主流程结果
    try:
        sys.stderr.write(line + "}\n")
        sys.stderr.flush()
    except Exception:
        pass
```

条件：见卡头前提；本段另需 Python 3.11+ 标准库与可写 `stderr`（不可写时静默降级，不影响退出码）；所有默认路径与命令仅指向隔离靶场本机临时文件。
检测/噪声：本段只有常量定义与函数声明；`emit_log` 写出 `stderr` JSON Lines 属辅助器自产日志，不是系统遥测，重定向到文件时由 shell 产生文件写入。

### 2. 命令行解析、用法与严格 JSON 配置读取

本段定义 `CliOptions` 保存命令行原始输入，`parse_args` 手工扫描参数（不用 `argparse` 默认退出码 2，以便统一映射 D02 退出码 1 `E_ARG`），`resolve_config_path` 按 `--config` > `CSKF_CONFIG` > 默认路径解析配置位置，`read_config_bytes`/`parse_json_object` 完成 1 MiB 上限、UTF-8 无 BOM、非空、顶层对象、重复键与 `NaN`/`Infinity` 拒绝。动作开关默认回落到 `selftest`；互斥冲突抛 `E_ARG`。

```python
# msbuild_inline_check.py 第 2/10 段：命令行解析、用法与严格 JSON 配置读取
@dataclass
class CliOptions:
    """命令行解析结果：只保存未合并的原始字符串与布尔开关，格式校验收归配置层。"""

    config_path: str = ""
    explicit_config: bool = False
    do_selftest: bool = False
    do_write: bool = False
    do_run: bool = False
    force: bool = False
    no_node_reuse: bool = False
    help: bool = False
    inspect_path: str = ""
    list_hosts: bool = False
    mode_override: str = ""
    tools_version_override: str = ""
    msbuild_override: str = ""
    timeout_text: str = ""
    values: dict[str, str] = field(default_factory=dict)


# --选项名 -> 对应占位符/JSON 字段名；供 parse_args 统一登记字符串覆盖值。
CLI_VALUE_FLAGS = {
    "--proj-file": "proj_file",
    "--task-name": "task_name",
    "--command": "command",
    "--log-level": "log_level",
}


def usage() -> None:
    """打印命令行帮助文本到 stdout；不读配置、不写文件、不启动进程，返回 None。"""
    print("msbuild_inline_check.py - MSBuild inline task lab helper (R-C2X-178)")
    print("usage: python msbuild_inline_check.py [action] [options]")
    print("  --selftest                 offline memory self-check (default; no file/process)")
    print("  --write                    write rendered .proj to <proj_file> (needs --force to replace)")
    print("  --run                      run MSBuild on Windows (alone requires matching existing .proj)")
    print("  --inspect <file>           read-only parse and summarize a .proj (never executes MSBuild)")
    print("  --list-hosts               list candidate MSBuild hosts and sibling task DLLs (read-only)")
    print("  --config <path>            JSON config path (default ./cskf.json; env CSKF_CONFIG)")
    print("  --mode codetask|roslyn     task factory mode (default codetask)")
    print("  --tools-version <ver>      Project ToolsVersion override (4.0 for codetask, Current for roslyn)")
    print("  --msbuild <path>           explicit MSBuild.exe or dotnet host path (overrides discovery)")
    print("  --timeout <seconds>        --run timeout, 1..300 (default 60)")
    print("  --no-node-reuse            append /nr:false so MSBuild worker nodes exit after build")
    print("  --force                    allow --write to overwrite a different existing file")
    print("  --proj-file / --task-name / --command / --log-level <value>  override fields")
    print("  --help                     show this help and exit 0")


def parse_args(argv: list[str]) -> CliOptions:
    """扫描 argv 返回 CliOptions；未知参数、缺值、空值或动作冲突抛 CheckError(E_ARG)。"""
    opts = CliOptions()
    index = 0
    # 取选项值的小工具：要求下一个参数存在且非空，避免把下一个选项误吞成路径
    def take_value(flag: str) -> str:
        nonlocal index
        if index + 1 >= len(argv) or not argv[index + 1]:
            raise CheckError(EXIT_ARG, "E_ARG", f"{flag} 需要非空参数值")
        value = argv[index + 1]
        index += 2
        return value

    # 逐个参数分类登记；此处只做结构解析，具体范围与格式交给 load_runtime_config
    while index < len(argv):
        arg = argv[index]
        if arg == "--help":
            opts.help = True
            index += 1
        elif arg == "--selftest":
            opts.do_selftest = True
            index += 1
        elif arg == "--write":
            opts.do_write = True
            index += 1
        elif arg == "--run":
            opts.do_run = True
            index += 1
        elif arg == "--force":
            opts.force = True
            index += 1
        elif arg == "--no-node-reuse":
            opts.no_node_reuse = True
            index += 1
        elif arg == "--list-hosts":
            opts.list_hosts = True
            index += 1
        elif arg == "--config":
            opts.config_path = take_value("--config")
            opts.explicit_config = True
        elif arg == "--inspect":
            opts.inspect_path = take_value("--inspect")
        elif arg == "--mode":
            opts.mode_override = take_value("--mode")
        elif arg == "--tools-version":
            opts.tools_version_override = take_value("--tools-version")
        elif arg == "--msbuild":
            opts.msbuild_override = take_value("--msbuild")
        elif arg == "--timeout":
            opts.timeout_text = take_value("--timeout")
        elif arg in CLI_VALUE_FLAGS:
            opts.values[CLI_VALUE_FLAGS[arg]] = take_value(arg)
        else:
            raise CheckError(EXIT_ARG, "E_ARG", f"未知命令行参数：{arg}")

    # 动作互斥：离线自检、只读检查、宿主列表与写入/运行动作不能混在同一次调用
    exclusive_count = sum(1 for flag in (
        opts.do_selftest, opts.do_write or opts.do_run,
        bool(opts.inspect_path), opts.list_hosts,
    ) if flag)
    if exclusive_count > 1:
        raise CheckError(EXIT_ARG, "E_ARG", "动作参数互斥：--selftest/--inspect/--list-hosts 不可与 --write/--run 混用")
    # 未给任何动作时默认离线自检，保证直接运行脚本不会意外写盘或拉起 MSBuild
    if exclusive_count == 0:
        opts.do_selftest = True
    return opts


def resolve_config_path(opts: CliOptions) -> tuple[str, bool]:
    """按 --config > CSKF_CONFIG > ./cskf.json 返回 (路径, 是否显式指定)。"""
    # 命令行路径优先；显式给出时后续文件缺失须报错而不是静默跳过
    if opts.config_path:
        return opts.config_path, True
    env_path = os.environ.get("CSKF_CONFIG", "")
    if env_path:
        return env_path, True
    return DEFAULT_CONFIG_PATH, False


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json.loads 的 object_pairs_hook：同一对象内重复键抛 ValueError 归 E_JSON。"""
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def _reject_constant(token: str) -> Any:
    """json.loads 的 parse_constant：拒绝 RFC 8259 之外的 NaN/Infinity/-Infinity。"""
    raise ValueError(f"invalid JSON constant: {token}")


def read_config_bytes(path: str, explicit: bool) -> bytes | None:
    """读取配置文件字节并限制 ≤1 MiB；默认路径缺失返回 None，显式缺失抛 E_ARG(1)。"""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError as exc:
        # 默认 ./cskf.json 不存在属正常情况（跳过 JSON 层）；显式指定缺失是用户参数错误
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置文件不存在") from exc
        return None
    except IsADirectoryError as exc:
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "显式配置路径是目录而非文件") from exc
        return None
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "配置文件读取权限被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL",
                         f"配置文件读取失败：{type(exc).__name__}") from exc
    if len(data) > MAX_CONFIG_BYTES:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件超过 1 MiB 上限")
    return data


def parse_json_object(raw: bytes) -> dict[str, Any]:
    """把配置字节解析为 JSON 对象；BOM、非 UTF-8、空文本、重复键或非对象均抛 E_JSON(3)。"""
    # D02 要求 UTF-8 无 BOM；带 BOM 的配置视为格式非法而非自动剥除
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件含 UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件不是合法 UTF-8") from exc
    if not text.strip():
        raise CheckError(EXIT_VERIFY, "E_JSON", "配置文件为空")
    try:
        obj = json.loads(text, object_pairs_hook=_reject_duplicate_keys,
                         parse_constant=_reject_constant)
    except (json.JSONDecodeError, ValueError) as exc:
        raise CheckError(EXIT_VERIFY, "E_JSON", f"JSON 语法非法：{str(exc)[:120]}") from exc
    if not isinstance(obj, dict):
        raise CheckError(EXIT_VERIFY, "E_JSON", "JSON 顶层必须是对象")
    return obj
```

条件：见卡头前提；本段 `--help` 不读配置直接返回；`read_config_bytes` 只读不创建文件；显式配置路径指向不存在目录时不会自动创建该目录。
检测/噪声：解析参数与 JSON 纯内存完成；读取配置文件只产生本地文件读取（若启用文件访问审计可观察到，进程为 Python 解释器）；`E_JSON` 错误消息只含解析器简述，不回显整段配置内容。

### 3. 四层配置合并、字段校验与运行配置

本段定义 `Config` 结构、`env_lookup`（读取 `CSKF_<字段大写>`，空串视为未设置）与 `merge_str`，按命令行 > 环境变量 > JSON 字段 > 默认常量合并字符串字段，并统一校验路径后缀、任务名标识符、命令单行与 CDATA 禁用序列、模式/工具集枚举和超时范围。`load_runtime_config` 在合并通过后设置日志阈值、记录未知字段与默认配置缺失 WARN，最后只输出命令长度与摘要前 8 位的 `config.loaded` 日志。

```python
# msbuild_inline_check.py 第 3/10 段：四层配置合并、字段校验与运行配置
@dataclass
class Config:
    """校验后的运行配置：源码只读这里的值，不写尖括号占位符字面量。"""

    proj_file: str
    task_name: str
    command: str
    log_level: str
    mode: str
    tools_version: str
    msbuild_path: str
    timeout_sec: int
    no_node_reuse: bool
    config_path: str = DEFAULT_CONFIG_PATH
    config_loaded: bool = False


def env_lookup(field_name: str, environ: dict[str, str] | None = None) -> str | None:
    """读取 CSKF_<字段名大写> 环境变量；未设置或空字符串返回 None（不覆盖下层）。"""
    env = os.environ if environ is None else environ
    # 环境变量命名严格按 D02：CSKF_ + JSON 字段名大写
    value = env.get("CSKF_" + field_name.upper())
    return value if value not in (None, "") else None


def merge_str(field_name: str, cli_value: str, json_obj: dict[str, Any],
              default: str, environ: dict[str, str] | None = None) -> str:
    """按 命令行 > CSKF_* > JSON 字段 > 默认常量 合并字符串；JSON 类型非字符串抛 E_VERIFY(3)。"""
    if cli_value:
        return cli_value
    env_value = env_lookup(field_name, environ)
    if env_value is not None:
        return env_value
    if field_name in json_obj:
        value = json_obj[field_name]
        if not isinstance(value, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", f"配置字段 {field_name} 必须是字符串")
        return value
    return default


def merge_timeout(opts: CliOptions, json_obj: dict[str, Any]) -> int:
    """合并并校验 timeout_sec：CLI/环境十进制字符串或 JSON 整数，范围 1..300 秒。"""
    env_value = env_lookup("timeout_sec")
    raw_text = opts.timeout_text or env_value or ""
    if raw_text:
        # 命令行与环境变量必须全为十进制数字，拒绝负号、空格和浮点写法
        if not re.fullmatch(r"[0-9]{1,5}", raw_text):
            raise CheckError(EXIT_ARG, "E_ARG", "timeout_sec 必须是十进制正整数")
        value = int(raw_text, 10)
    elif "timeout_sec" in json_obj:
        jval = json_obj["timeout_sec"]
        # Python 中 bool 是 int 子类，须显式排除 True/False
        if not isinstance(jval, int) or isinstance(jval, bool):
            raise CheckError(EXIT_VERIFY, "E_VERIFY", "JSON timeout_sec 必须是整数")
        value = jval
    else:
        value = DEFAULT_TIMEOUT_SEC
    if value < 1 or value > 300:
        raise CheckError(EXIT_ARG, "E_ARG", "timeout_sec 超出 1..300 秒范围")
    return value


def validate_fields(cfg: Config) -> None:
    """校验合并后的任务名、命令、项目路径、模式、工具集版本与日志级别。

    失败分支：格式/枚举/范围问题统一抛 CheckError(1, E_ARG)；本函数不修改外部状态。
    """
    if not TASK_NAME_RE.fullmatch(cfg.task_name):
        raise CheckError(EXIT_ARG, "E_ARG", "task_name 须为 1-128 位合法 C#/XML 标识符")
    # 命令单行且不含 CDATA 结束符 ]]>，否则会在 XML 解析前破坏模板结构
    if (not cfg.command or len(cfg.command) > 512 or "\r" in cfg.command
            or "\n" in cfg.command or "\x00" in cfg.command or "]]>" in cfg.command):
        raise CheckError(EXIT_ARG, "E_ARG", "command 须为 1-512 字符单行且不含 NUL 或 ]]>")
    if (not cfg.proj_file or len(cfg.proj_file) > 260 or "<" in cfg.proj_file
            or ">" in cfg.proj_file or "\x00" in cfg.proj_file
            or not cfg.proj_file.lower().endswith(".proj")):
        raise CheckError(EXIT_ARG, "E_ARG", "proj_file 须为不含 <> 的 .proj 路径（长度 <=260）")
    if cfg.mode not in ("codetask", "roslyn"):
        raise CheckError(EXIT_ARG, "E_ARG", "mode 必须是 codetask 或 roslyn")
    if not TOOLS_VERSION_RE.fullmatch(cfg.tools_version):
        raise CheckError(EXIT_ARG, "E_ARG", "tools_version 须为 Current 或数字点分版本")
    if cfg.log_level not in LOG_LEVELS:
        raise CheckError(EXIT_ARG, "E_ARG", "log_level 必须是 DEBUG/INFO/WARN/ERROR")


def load_runtime_config(opts: CliOptions) -> Config:
    """执行 D02 3.2 配置加载：读取 JSON、四层合并、字段校验并输出 config.loaded 摘要。

    失败分支沿用 read_config_bytes/parse_json_object/merge_* 抛出的受控错误。
    """
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    json_obj: dict[str, Any] = parse_json_object(raw) if raw is not None else {}
    mode = opts.mode_override or merge_str("mode", "", json_obj, DEFAULT_MODE)
    # 工具集默认值随模式走：CodeTaskFactory 用 4.0，RoslynCodeTaskFactory 用 Current
    default_tv = "Current" if mode == "roslyn" else "4.0"
    tools_version = opts.tools_version_override or merge_str(
        "tools_version", "", json_obj, default_tv)
    cfg = Config(
        proj_file=merge_str("proj_file", opts.values.get("proj_file", ""), json_obj, DEFAULT_PROJ_FILE),
        task_name=merge_str("task_name", opts.values.get("task_name", ""), json_obj, DEFAULT_TASK_NAME),
        command=merge_str("command", opts.values.get("command", ""), json_obj, DEFAULT_COMMAND),
        log_level=merge_str("log_level", opts.values.get("log_level", ""), json_obj, DEFAULT_LOG_LEVEL),
        mode=mode,
        tools_version=tools_version,
        msbuild_path=opts.msbuild_override or merge_str("msbuild_path", "", json_obj, ""),
        timeout_sec=merge_timeout(opts, json_obj),
        no_node_reuse=opts.no_node_reuse,
        config_path=path,
        config_loaded=raw is not None,
    )
    validate_fields(cfg)
    # 校验通过后再设置阈值，保证加载阶段的 WARN/INFO 按最终级别过滤
    _LOG_STATE["threshold"] = LOG_LEVELS[cfg.log_level]
    for key in sorted(json_obj):
        if key not in KNOWN_CONFIG_FIELDS:
            emit_log("WARN", "config.unknown_field", EXIT_OK,
                     f"unknown config field ignored: {key}")
    if not cfg.config_loaded:
        emit_log("WARN", "config.default_missing", EXIT_OK, "default config missing; defaults used")
    cmd_sha = hashlib.sha256(cfg.command.encode("utf-8")).hexdigest()[:8]
    # 不打印 command 原文，只记长度与 SHA-256 前 8 位用于同一命令的关联比对
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: mode={cfg.mode} tv={cfg.tools_version} task={cfg.task_name} "
             f"command_len={len(cfg.command)} command_sha8={cmd_sha} "
             f"log_level={cfg.log_level} json_loaded={str(cfg.config_loaded).lower()}")
    return cfg
```

条件：见卡头前提；`load_runtime_config` 只读环境变量与配置文件，不改写系统/用户级环境变量，也不创建 `<PROJ_FILE>` 目录。
检测/噪声：本段只写 `config.unknown_field`、`config.default_missing`、`config.loaded` 等 `stderr` 日志；日志不含 `<COMMAND>` 原文与文件内容，纯本地操作无网络事件。

### 4. C# 片段转义与两种任务工厂 `.proj` 模板渲染

本段提供 `factory_spec(mode)` 固定映射任务工厂名、`AssemblyFile` 宏路径与 `<Reference>` 列表；`csharp_escape` 把命令文本转义为 C# 字符串字面量内部内容（`\` → `\\`、`"` → `\"`、控制字符 → `\uXXXX`）；`render_proj` 输出带 MSBuild 2003 命名空间、`ToolsVersion`、`ParameterGroup`、`<Target Name="Build">` 与 CDATA 片段的完整 `.proj` 文本。这里手工拼接 CDATA 而不交给 `ElementTree` 序列化，是为了让输出严格保留 `<![CDATA[ ... ]]>` 形态（`ElementTree` 默认只输出 XML 实体转义文本）。

```python
# msbuild_inline_check.py 第 4/10 段：C# 片段转义与两种任务工厂 .proj 模板渲染
def ns_tag(local: str) -> str:
    """返回带 MSBuild 2003 命名空间的 Clark 记法标签，供 ElementTree find/findall 使用。"""
    return "{" + MSBUILD_NS + "}" + local


def local_name(tag: str) -> str:
    """去掉 Clark 记法的 {命名空间} 前缀，只留元素本地名（如 CskfLabTask、Code）。"""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def sha8(text: str) -> str:
    """计算 UTF-8 文本 SHA-256 的前 8 位小写十六进制；仅用于摘要关联，不作安全签名。"""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:8]


def factory_spec(mode: str) -> tuple[str, str, tuple[str, ...]]:
    """按模式返回 (TaskFactory 名, AssemblyFile 属性值, Reference Include 元组)。

    codetask 对应清单行 CodeTaskFactory + Microsoft.Build.Tasks.v4.0.dll；
    roslyn 对应 RoslynCodeTaskFactory + Microsoft.Build.Tasks.Core.dll，
    并额外加入 System.Diagnostics.Process 引用以解析 Process 类型。
    """
    if mode == "codetask":
        return ("CodeTaskFactory",
                r"$(MSBuildToolsPath)\Microsoft.Build.Tasks.v4.0.dll",
                ("System",))
    if mode == "roslyn":
        return ("RoslynCodeTaskFactory",
                r"$(MSBuildToolsPath)\Microsoft.Build.Tasks.Core.dll",
                ("System", "System.Diagnostics.Process"))
    raise CheckError(EXIT_ARG, "E_ARG", f"未知任务工厂模式：{mode}")


def csharp_escape(text: str) -> str:
    """把普通命令字符串转成可放进 C# 双引号字面量内部的转义文本；返回新字符串。

    只处理字符映射，不引入换行；surrogate 码点在合法 UTF-8 解码文本中本就不存在。
    """
    out: list[str] = []
    for ch in text:
        if ch == "\\":
            out.append("\\\\")
        elif ch == '"':
            out.append('\\"')
        elif ord(ch) < 32 or ord(ch) == 127:
            # 制表符/控制字符统一写 \uXXXX，避免 C# 源码里出现不可见原始控制字符
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    return "".join(out)


def build_fragment(cfg: Config) -> str:
    """生成清单行规定的 C# 片段：System.Diagnostics.Process.Start(\"<命令>\");。"""
    # 片段作为 Execute() 方法体的一部分编译，任务工厂会自动补上 bool 返回
    return 'System.Diagnostics.Process.Start("' + csharp_escape(cfg.command) + '");'


def render_proj(cfg: Config) -> str:
    """渲染完整自写 .proj（UTF-8 无 BOM 文本，末尾带换行）；输入须已过 validate_fields。

    task_name 与 tools_version 已由严格白名单正则限定，无 XML 属性注入风险；
    command 只经 csharp_escape 后放进 CDATA，且 validate_fields 已拒绝 ]]>。
    """
    factory, assembly, refs = factory_spec(cfg.mode)
    fragment = build_fragment(cfg)
    ref_lines = "\n".join(f'          <Reference Include="{ref}" />' for ref in refs)
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<Project ToolsVersion="{cfg.tools_version}" xmlns="{MSBUILD_NS}">\n'
        f'  <UsingTask TaskName="{cfg.task_name}" TaskFactory="{factory}" AssemblyFile="{assembly}">\n'
        '    <ParameterGroup />\n'
        '    <Task>\n'
        f'{ref_lines}\n'
        '      <Code Type="Fragment" Language="cs"><![CDATA[\n'
        f'{fragment}\n'
        ']]></Code>\n'
        '    </Task>\n'
        '  </UsingTask>\n'
        '  <Target Name="Build">\n'
        f'    <{cfg.task_name} />\n'
        '  </Target>\n'
        '</Project>\n'
    )
```

条件：见卡头前提；`render_proj` 只产生字符串，不落盘；调用前须经过 `validate_fields`，确保 `task_name`/`tools_version` 字符安全且 `command` 不含 `]]>`。
检测/噪声：无独立系统行为，随主流程（`--write`、 `--run` 与自检）触发；本段纯内存字符串处理，不产生文件、进程或网络事件。

### 5. `.proj` XML 结构校验与生成结果回读断言

本段实现 `validate_proj_xml(text, strict)`：用 `xml.etree.ElementTree` 解析文本（纯内存解析，不执行目标、不解析远程 DTD），检查根元素必须为 MSBuild 2003 命名空间下的 `Project`，汇总全部 `UsingTask` 的工厂、程序集、参数组、引用与代码属性及全部 `Target` 的子元素调用列表；`strict=True` 时还要求至少一个 `UsingTask` 与 `Build` 目标。`require_generated_shape` 在写盘或运行前回读生成结果，核对任务工厂、程序集、`Reference`、C# 片段原文（去首尾空白）与 `Build` 内 `<TASK_NAME/>` 调用完全一致。

```python
# msbuild_inline_check.py 第 5/10 段：.proj XML 结构校验与生成结果回读断言
def validate_proj_xml(text: str, strict: bool = True) -> dict[str, Any]:
    """解析 .proj XML 并返回结构摘要字典；输入文本，输出 UsingTask 与 Target 汇总。

    失败分支：XML 语法错误、根元素或命名空间错误、strict 模式缺 UsingTask/Build 目标
    均抛 CheckError(3, E_VERIFY)。strict=False 供 --inspect 宽松汇总合法 MSBuild XML。
    """
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"XML 解析失败：{str(exc)[:120]}") from exc
    if root.tag != ns_tag("Project"):
        raise CheckError(EXIT_VERIFY, "E_VERIFY",
                         "根元素须为带 http://schemas.microsoft.com/developer/msbuild/2003 命名空间的 Project")
    using_list: list[dict[str, Any]] = []
    for node in root.findall(ns_tag("UsingTask")):
        task_el = node.find(ns_tag("Task"))
        code_el = task_el.find(ns_tag("Code")) if task_el is not None else None
        code_text = (code_el.text or "") if code_el is not None else ""
        refs = [r.get("Include", "") for r in task_el.findall(ns_tag("Reference"))] \
            if task_el is not None else []
        lower_code = code_text.lower()
        # 静态风险指示位只用于蓝队排查摘要，不参与本卡生成器的正常/失败判定
        flags = {
            "process_start": "process.start" in lower_code,
            "web_download": "downloadstring" in lower_code or "webclient" in lower_code,
            "assembly_load": "assembly.load" in lower_code,
            "base64": "frombase64string" in lower_code,
        }
        using_list.append({
            "task_name": node.get("TaskName", ""),
            "factory": node.get("TaskFactory", ""),
            "assembly_file": node.get("AssemblyFile", ""),
            "has_param_group": node.find(ns_tag("ParameterGroup")) is not None,
            "references": refs,
            "code_type": code_el.get("Type", "") if code_el is not None else "",
            "language": code_el.get("Language", "") if code_el is not None else "",
            "code_text": code_text.strip(),
            "code_sha8": sha8(code_text.strip()),
            "code_len": len(code_text.strip()),
            "flags": flags,
        })
    targets: list[dict[str, Any]] = []
    for node in root.findall(ns_tag("Target")):
        # 收集目标直接子任务的元素本地名；PropertyGroup/ItemGroup 等也可能混入，单列名称
        child_names = [local_name(child.tag) for child in node]
        targets.append({"name": node.get("Name", ""), "children": child_names})
    if strict and (not using_list or not any(t["name"] == "Build" for t in targets)):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "项目缺少 UsingTask 或名为 Build 的 Target")
    return {
        "tools_version": root.get("ToolsVersion", ""),
        "using_tasks": using_list,
        "targets": targets,
        "xml_bytes": len(text.encode("utf-8")),
    }


def require_generated_shape(summary: dict[str, Any], cfg: Config, fragment: str) -> None:
    """断言渲染结果与配置严格一致；任何结构/内容偏差抛 CheckError(3, E_VERIFY)。"""
    if summary["tools_version"] != cfg.tools_version:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "生成 .proj 的 ToolsVersion 与配置不符")
    if len(summary["using_tasks"]) != 1:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "生成 .proj 应恰含一个 UsingTask")
    item = summary["using_tasks"][0]
    factory, assembly, refs = factory_spec(cfg.mode)
    # 逐项核对清单行模板的固定骨架，防止后续改代码时意外破坏模板结构
    if item["task_name"] != cfg.task_name or item["factory"] != factory:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "UsingTask TaskName 或 TaskFactory 不符")
    if item["assembly_file"] != assembly or not item["has_param_group"]:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "AssemblyFile 或 ParameterGroup 不符")
    if any(ref not in item["references"] for ref in refs):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "Task 内缺少必需 Reference 程序集引用")
    if item["code_type"] != "Fragment" or item["language"] != "cs":
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "Code 元素必须为 Type=Fragment Language=cs")
    # 通过 ElementTree 回读出的 code_text 必须与原片段逐字一致，验证 CDATA 边界无误
    if item["code_text"] != fragment:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "CDATA 片段回读文本与期望 C# 代码不一致")
    if PLACEHOLDER_RE.search(item["task_name"]):
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "任务名仍残留未替换的占位符形态")
    build_targets = [t for t in summary["targets"] if t["name"] == "Build"]
    if len(build_targets) != 1 or cfg.task_name not in build_targets[0]["children"]:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "Build 目标未按预期调用自定义任务元素")
```

条件：见卡头前提；本段只解析传入字符串，不读取或导入外部项目引用的 `.targets` 文件（故意不用 MSBuild 引擎展开 `<Import>`），因此即使输入含 `<Import>` 也不会触发副作用。
检测/噪声：纯内存 XML 解析，不产生文件创建、子进程或网络事件；摘要中的 `code_text` 仅供程序内部比对，`--inspect` 对外输出时只给 `code_sha8`、`code_len` 与 `flags`（见第 8 段）。

### 6. MSBuild 宿主发现与工具集/任务工厂程序集预检

本段只读探测三类候选宿主：.NET Framework 64/32 位 `v4.0.30319\MSBuild.exe`、常见 VS 2017/2019/2022 与 Build Tools 目录下的 `MSBuild.exe`、PATH 中的 `dotnet`。`choose_host_exe` 按模式挑选默认宿主或验证显式 `--msbuild` 路径；`preflight_host` 在预测的 `$(MSBuildToolsPath)` 目录检查 `Microsoft.Build.Tasks.v4.0.dll`、`Microsoft.Build.Tasks.Core.dll` 与 `csc.exe`，并对「.NET SDK 宿主 + CodeTaskFactory」「ToolsVersion 偏移导致程序集不在预测目录」给出 `compatible=False` 与告警说明。所有文件判断经 `is_file`/`which` 回调注入，便于自检在虚拟文件表上离线测试；本段**不启动任何子进程**（包括不运行 `vswhere.exe`）。

```python
# msbuild_inline_check.py 第 6/10 段：MSBuild 宿主发现与工具集/任务工厂程序集预检
def framework_msbuild_path(arch64: bool = True, environ: dict[str, str] | None = None) -> str:
    """拼出 .NET Framework v4.0.30319 MSBuild.exe 路径；用反斜杠拼接保证跨平台测试一致。"""
    env = os.environ if environ is None else environ
    root = env.get("SystemRoot", r"C:\Windows").rstrip("\\/")
    sub = r"\Microsoft.NET\Framework64\v4.0.30319\MSBuild.exe" if arch64 \
        else r"\Microsoft.NET\Framework\v4.0.30319\MSBuild.exe"
    return root + sub


def vs_msbuild_candidates(environ: dict[str, str] | None = None) -> list[str]:
    """列出常见 VS 2017/2019/2022（含 BuildTools）MSBuild.exe 候选绝对路径，不访问磁盘。"""
    env = os.environ if environ is None else environ
    base = env.get("ProgramFiles(x86)", r"C:\Program Files (x86)").rstrip("\\/")
    paths: list[str] = []
    for year in ("2022", "2019"):
        for edition in ("BuildTools", "Community", "Professional", "Enterprise"):
            root = base + "\\Microsoft Visual Studio\\" + year + "\\" + edition + "\\MSBuild"
            paths.append(root + r"\Current\Bin\MSBuild.exe")
            paths.append(root + r"\15.0\Bin\MSBuild.exe")
    return paths


def _win_dir(path: str) -> str:
    """按 Windows 分隔符取目录部分；无目录分隔符时返回空串（如裸命令名 dotnet）。"""
    norm = path.replace("/", "\\")
    return norm.rsplit("\\", 1)[0] if "\\" in norm else ""


def discover_hosts(is_file: Callable[[str], bool] | None = None,
                   environ: dict[str, str] | None = None,
                   which: Callable[[str], str | None] | None = None) -> list[dict[str, Any]]:
    """只读枚举候选宿主并记录同目录任务 DLL 与 csc.exe 是否存在；不启动进程、不写文件。"""
    check_file = os.path.isfile if is_file is None else is_file
    find_on_path = shutil.which if which is None else which
    raw_candidates: list[tuple[str, str]] = [
        ("framework64", framework_msbuild_path(True, environ)),
        ("framework32", framework_msbuild_path(False, environ)),
    ]
    raw_candidates.extend(("vs", p) for p in vs_msbuild_candidates(environ))
    dotnet_path = find_on_path("dotnet")
    if dotnet_path:
        raw_candidates.append(("dotnet-sdk", dotnet_path))
    results: list[dict[str, Any]] = []
    for kind, exe in raw_candidates:
        exists = bool(check_file(exe))
        tdir = _win_dir(exe)
        has_v4 = check_file(tdir + r"\Microsoft.Build.Tasks.v4.0.dll") if tdir else False
        has_core = check_file(tdir + r"\Microsoft.Build.Tasks.Core.dll") if tdir else False
        has_csc = check_file(tdir + r"\csc.exe") if tdir else False
        # 去重：同一 exe 路径只保留第一次出现的来源标签
        if not any(row["exe"].lower() == exe.lower() for row in results):
            results.append({
                "kind": kind, "exe": exe, "exists": exists, "tools_dir": tdir,
                "has_v4": has_v4, "has_core": has_core, "has_csc": has_csc,
            })
    return results


def choose_host_exe(cfg: Config, is_file: Callable[[str], bool] | None = None,
                    which: Callable[[str], str | None] | None = None) -> str:
    """按显式 --msbuild 优先、否则按模式自动选择宿主路径；完全找不到抛 E_NOT_FOUND(1)。"""
    check_file = os.path.isfile if is_file is None else is_file
    find_on_path = shutil.which if which is None else which
    if cfg.msbuild_path:
        # 支持传裸命令名（如 dotnet）：经 PATH 解析成实际路径后再检查存在性
        resolved = find_on_path(cfg.msbuild_path) if "\\" not in cfg.msbuild_path \
            and "/" not in cfg.msbuild_path else None
        candidate = resolved or cfg.msbuild_path
        if not check_file(candidate):
            raise CheckError(EXIT_ARG, "E_NOT_FOUND", "显式指定的 --msbuild 宿主路径不存在")
        return candidate
    if cfg.mode == "codetask":
        # CodeTaskFactory 优先用系统自带 .NET Framework 64 位 MSBuild，其次 32 位
        for exe in (framework_msbuild_path(True), framework_msbuild_path(False)):
            if check_file(exe):
                return exe
        # 系统缺 Framework MSBuild 但 PATH 有 dotnet 时返回 dotnet，供复现 CodeTaskFactory 失败分支
        dotnet_path = find_on_path("dotnet")
        if dotnet_path:
            return dotnet_path
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", "未找到 .NET Framework 4.x MSBuild.exe 或 dotnet")
    # roslyn 模式优先选带 Microsoft.Build.Tasks.Core.dll 的 VS MSBuild，再退到任一 VS MSBuild
    candidates = [p for p in vs_msbuild_candidates() if check_file(p)]
    for exe in candidates:
        if check_file(_win_dir(exe) + r"\Microsoft.Build.Tasks.Core.dll"):
            return exe
    if candidates:
        return candidates[0]
    raise CheckError(EXIT_ARG, "E_NOT_FOUND", "未找到 VS Build Tools 的 MSBuild.exe；请用 --msbuild 指定路径")


def preflight_host(msbuild_exe: str, cfg: Config,
                   is_file: Callable[[str], bool] | None = None) -> dict[str, Any]:
    """预测 $(MSBuildToolsPath) 目录并检查工厂程序集；只返回结论，不阻止 MSBuild 实跑。

    compatible=False 仅表示按配置预测会失败；调用方在 --run 时仍让 MSBuild 实际运行，
    由真实构建日志验证清单行的失败分支，保证观测来自 MSBuild 而非本脚本猜测。
    """
    check_file = os.path.isfile if is_file is None else is_file
    norm = msbuild_exe.replace("/", "\\")
    low = norm.lower()
    base = norm.rsplit("\\", 1)[-1].lower()
    # dotnet.exe 本体在 dotnet 根目录，而 MSBuildToolsPath 指向 sdk\<版本> 子目录
    is_dotnet = base in ("dotnet", "dotnet.exe") or "\\dotnet\\sdk\\" in low
    tdir = _win_dir(norm)
    has_v4 = check_file(tdir + r"\Microsoft.Build.Tasks.v4.0.dll") if tdir else False
    has_core = check_file(tdir + r"\Microsoft.Build.Tasks.Core.dll") if tdir else False
    has_csc = check_file(tdir + r"\csc.exe") if tdir else False
    warnings: list[str] = []
    if cfg.mode == "codetask":
        if is_dotnet:
            warnings.append("CodeTaskFactory unsupported on .NET SDK dotnet msbuild: task factory not found")
        elif not has_v4:
            warnings.append("Microsoft.Build.Tasks.v4.0.dll missing in predicted MSBuildToolsPath (ToolsVersion mismatch?)")
        if cfg.tools_version != "4.0":
            warnings.append(f"ToolsVersion={cfg.tools_version} may remap $(MSBuildToolsPath) away from v4.0.30319")
    else:
        if not is_dotnet and not has_core:
            warnings.append("Microsoft.Build.Tasks.Core.dll missing in predicted MSBuildToolsPath (ToolsVersion mismatch?)")
        if cfg.mode == "roslyn" and is_dotnet:
            warnings.append("RoslynCodeTaskFactory on dotnet msbuild depends on SDK reference assemblies")
    return {
        "tools_dir": tdir, "is_dotnet": is_dotnet, "has_v4": has_v4,
        "has_core": has_core, "has_csc": has_csc,
        "compatible": not warnings, "warnings": warnings,
    }
```

条件：见卡头前提；本段只用 `os.path.isfile`/`shutil.which` 做只读路径查询（自检时完全替换为内存回调），不调用 `vswhere`、不启动 `MSBuild.exe`、不读项目内容。
检测/噪声：若启用文件/进程审计，本段只产生目录/文件属性查询记录（多数 Sysmon 配置不记录普通 `stat` 查询），不产生 Sysmon 1 进程创建或 Sysmon 11 文件创建事件。

### 7. `.proj` 写入、MSBuild 命令构造与构建失败归类

本段实现 `write_proj_file`（拒绝未加 `--force` 覆盖不同内容、相同内容直接复用以减少文件修改噪声，UTF-8 无 BOM 写盘，容量上限 256 KiB）、`build_msbuild_command`（原生 `MSBuild.exe` 按清单行拼 `<PROJ_FILE> /nologo /v:minimal /t:Build`，`dotnet` 宿主插入 `msbuild` 子命令，可选追加 `/nr:false`）与 `classify_msbuild_result`（把 MSBuild 真实退出码和输出文本归类为 D02 退出码 0–4 与短码）。`subprocess` 调用固定用参数列表且 `shell=False`，`<PROJ_FILE>` 不经过 shell 二次解析。

```python
# msbuild_inline_check.py 第 7/10 段：.proj 写入、MSBuild 命令构造与构建失败归类
def write_proj_file(path: str, content: str, force: bool) -> str:
    """把 .proj 文本以 UTF-8 无 BOM 写入 path，返回 created/updated/unchanged 并记日志。

    失败分支：目标已存在且内容不同但未加 force 抛 E_ARG(1)；权限拒绝抛 E_PERM(4)；
    其他 I/O 异常抛 E_INTERNAL(2)；路径父级是普通文件按 E_ARG 拒绝。
    """
    data = content.encode("utf-8")
    if len(data) > MAX_PROJ_BYTES:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "生成的 .proj 超过 256 KiB 上限")
    existed = os.path.isfile(path)
    # 若已有同内容文件直接复用：不重写可保留原 mtime，减少多余文件写入事件
    if existed:
        try:
            with open(path, "rb") as handle:
                old = handle.read(MAX_PROJ_BYTES + 1)
        except PermissionError as exc:
            raise CheckError(EXIT_PERM, "E_PERM", "读取已有 .proj 权限被拒") from exc
        if old == data:
            emit_log("INFO", "proj.reused", EXIT_OK, "identical .proj exists; write skipped", bytes_count=len(data))
            return "unchanged"
        if not force:
            raise CheckError(EXIT_ARG, "E_ARG", "目标 .proj 已存在不同内容；确认隔离靶场后加 --force 覆盖")
    parent = os.path.dirname(os.path.abspath(path))
    try:
        if os.path.isfile(parent):
            raise CheckError(EXIT_ARG, "E_ARG", ".proj 父目录路径被普通文件占用")
        os.makedirs(parent, exist_ok=True)
        with open(path, "wb") as handle:
            handle.write(data)
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "创建目录或写入 .proj 权限被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL", f"写入 .proj 失败：{type(exc).__name__}") from exc
    status = "updated" if existed else "created"
    emit_log("INFO", "proj.written", EXIT_OK, f"proj written: status={status}", bytes_count=len(data))
    return status


def build_msbuild_command(msbuild_exe: str, proj_file: str,
                          no_node_reuse: bool = False) -> list[str]:
    """构造 MSBuild 参数列表：原生 MSBuild.exe 不带子命令，dotnet 宿主带 msbuild 子命令。"""
    proj_abs = os.path.abspath(proj_file)
    base = msbuild_exe.replace("/", "\\").rsplit("\\", 1)[-1].lower()
    cmd = [msbuild_exe]
    # dotnet msbuild 需要先给 msbuild 动词；直接 MSBuild.exe 则首参就是项目文件
    if base in ("dotnet", "dotnet.exe"):
        cmd.append("msbuild")
    cmd.extend([proj_abs, "/nologo", "/v:minimal", "/t:Build"])
    # /nr:false 让工作节点在构建结束后立即退出，方便核对进程退出与清理
    if no_node_reuse:
        cmd.append("/nr:false")
    return cmd


def classify_msbuild_result(returncode: int, stdout_text: str,
                            stderr_text: str) -> tuple[int, str, str]:
    """把 MSBuild 退出码与输出归类为 (D02 退出码, E_* 短码, 单行简述)；不返回原始输出全文。"""
    if returncode == 0:
        return EXIT_OK, "E_OK", "msbuild build target succeeded"
    combined_raw = stdout_text + "\n" + stderr_text
    combined = combined_raw.lower()
    match = MSBUILD_ERROR_LINE_RE.search(combined_raw)
    # 提取首个 MSB/CS 错误编号（如 MSB4062、CS0246）供检索，不截取可能含命令的整行源码
    err_code_match = re.search(r"\berror\s+((?:MSB|CS)\d+)", combined, re.IGNORECASE)
    tag = err_code_match.group(1).upper() if err_code_match else "NO_CODE"
    line_hint = f"first_err_line_seen={str(match is not None).lower()}"

    # 1) 策略拦截与权限拒绝：WinError 1260 组策略阻止、访问被拒、AppLocker/WDAC 阻止
    perm_markers = ("error 1260", "access is denied", "access denied", "was blocked by group policy",
                    "denied by group policy", "拒绝访问", "被组策略阻止", "app locker")
    if any(m in combined for m in perm_markers):
        return EXIT_PERM, "E_PERM", f"msbuild failed ({tag}): policy or permission denied"

    # 2) 任务工厂或工厂程序集找不到：CodeTaskFactory 遇到 .NET SDK、或 v4.0 DLL 路径不对
    factory_markers = ("task factory", "任务工厂", "could not be loaded from the assembly",
                       "could not load file or assembly", "无法加载文件或程序集", "msb4062")
    if any(m in combined for m in factory_markers):
        return EXIT_ARG, "E_NOT_FOUND", f"msbuild task factory/assembly load failed ({tag}); {line_hint}"

    # 3) ToolsVersion 不受支持或工具集解析失败
    if "toolsversion" in combined and ("invalid" in combined or "不支持" in combined or "无效" in combined):
        return EXIT_VERIFY, "E_VERIFY", f"msbuild invalid ToolsVersion ({tag})"

    # 4) Process.Start 找不到目标可执行文件等子进程创建失败
    if any(m in combined for m in ("win32exception", "system cannot find the file specified",
                                   "系统找不到指定的文件")):
        return EXIT_ARG, "E_NOT_FOUND", f"msbuild child process target not found ({tag})"

    # 5) 其余非零退出（C# 编译 CS 错误、XML 结构错误、任务内部异常等）归校验/构建失败
    return EXIT_VERIFY, "E_VERIFY", f"msbuild build failed msbuild_rc={returncode} ({tag})"
```

条件：见卡头前提；`write_proj_file` 只在显式 `--write`（或 `--write --run`）时调用，`--selftest` 绝不调用；`classify_msbuild_result` 对非零退出的分类顺序是「权限/策略 > 任务工厂缺件 > ToolsVersion > 子进程目标缺失 > 其他编译/执行失败」。
检测/噪声：`write_proj_file` 写入 `.proj` 会触发 Sysmon 11（进程为 Python 解释器，路径扩展名 `.proj`）与文件写入审计；MSBuild 命令本身为参数列表（`shell=False`），不经 `cmd.exe` 包装。

### 8. 只读检查已有 `.proj`、编码解码与 MSBuild 实跑捕获

本段实现 `decode_proj_bytes`（兼容 MSBuild 常见的 UTF-8 无 BOM、UTF-8 BOM、UTF-16LE/BE BOM 编码，拒绝解码后含 NUL 的二进制文件）、`inspect_proj_file`（蓝队只读分析入口：读取 ≤256 KiB 的项目文件，调用 `validate_proj_xml(..., strict=False)`，向 `stdout` 输出任务工厂、程序集、引用、片段哈希与 `Process.Start`/下载/程序集加载/Base64 指示位，**不输出片段原文、不执行任何任务**）与 `run_msbuild`（仅 Windows，受控超时与本地代码页解码运行 MSBuild，捕获受限输出、计算摘要、识别默认标记文件是否存在，按归类结果写 `run.result` 日志并返回字典）。

```python
# msbuild_inline_check.py 第 8/10 段：只读检查已有 .proj、编码解码与 MSBuild 实跑捕获
def decode_proj_bytes(raw: bytes) -> str:
    """把 .proj 原始字节解码为文本；支持 UTF-8/UTF-16 BOM，默认严格 UTF-8。

    失败分支：非 UTF-8/UTF-16 编码、解码异常或文本含 NUL（疑似二进制）抛 E_VERIFY(3)。
    """
    try:
        if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = raw.decode("utf-16")
        elif raw.startswith(b"\xef\xbb\xbf"):
            text = raw.decode("utf-8-sig")
        else:
            text = raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", ".proj 不是合法 UTF-8/UTF-16 文本") from exc
    if "\x00" in text:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", ".proj 文本含 NUL 字节，拒绝按 XML 解析")
    return text


def inspect_proj_file(path: str) -> dict[str, Any]:
    """只读解析指定 .proj 并向 stdout 打印结构摘要；绝不启动 MSBuild 或执行内联代码。

    失败分支：文件不存在 E_NOT_FOUND(1)、读取被拒 E_PERM(4)、超限/非文本/XML 非法 E_VERIFY(3)。
    """
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_PROJ_BYTES + 1)
    except FileNotFoundError as exc:
        raise CheckError(EXIT_ARG, "E_NOT_FOUND", "待检查 .proj 文件不存在") from exc
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "读取待检查 .proj 权限被拒") from exc
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL", f"读取 .proj 失败：{type(exc).__name__}") from exc
    if len(raw) > MAX_PROJ_BYTES:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "待检查 .proj 超过 256 KiB 上限")
    text = decode_proj_bytes(raw)
    summary = validate_proj_xml(text, strict=False)
    print(f"inspect file={os.path.basename(path)} tools_version={summary['tools_version']} "
          f"using_count={len(summary['using_tasks'])} target_count={len(summary['targets'])}")
    for item in summary["using_tasks"]:
        # 只打印元数据、哈希与布尔指示位；不打印 C# 代码原文，避免终端日志被载荷污染
        flag_str = ",".join(k for k, v in item["flags"].items() if v) or "none"
        print(f"using task={item['task_name']} factory={item['factory']} "
              f"assembly={item['assembly_file']} refs={','.join(item['references'])} "
              f"type={item['code_type']} lang={item['language']} code_len={item['code_len']} "
              f"code_sha8={item['code_sha8']} flags={flag_str}")
    for target in summary["targets"]:
        print(f"target name={target['name']} children={','.join(target['children'])}")
    emit_log("INFO", "inspect.done", EXIT_OK,
             f"inspected proj read-only: using_count={len(summary['using_tasks'])}")
    return summary


def run_msbuild(cfg: Config, msbuild_exe: str) -> dict[str, Any]:
    """在 Windows 隔离靶场运行 MSBuild 并捕获结果；返回含 D02 code/short 的结果字典。

    失败分支：非 Windows 抛 E_ARG(1)；超时抛 CheckError(2, E_TIMEOUT)；启动被拒/策略阻止
    抛 E_PERM(4) 或返回分类结果；MSBuild 正常返回非零时以返回字典 code 表示失败而非抛异常。
    """
    if sys.platform != "win32":
        raise CheckError(EXIT_ARG, "E_ARG", "--run 仅允许在 Windows 10/11 隔离靶场执行")
    cmd = build_msbuild_command(msbuild_exe, cfg.proj_file, cfg.no_node_reuse)
    # 日志只记 MSBuild 可执行文件路径与固定标志，不回显项目内嵌命令
    emit_log("INFO", "run.start", EXIT_OK,
             f"starting msbuild: {msbuild_exe} flags=/nologo,/v:minimal,/t:Build")
    start = time.monotonic()
    # 使用本机首选编码（中文 Windows 常为 cp936）配合 replace 解码本地化 MSBuild 输出
    encoding = locale.getpreferredencoding(False) or "utf-8"
    try:
        proc = subprocess.run(cmd, capture_output=True, timeout=cfg.timeout_sec,
                              encoding=encoding, errors="replace", shell=False)
    except subprocess.TimeoutExpired as exc:
        ms = int((time.monotonic() - start) * 1000)
        emit_log("ERROR", "run.result", 2, "msbuild timed out; process tree may need check",
                 err="E_TIMEOUT: subprocess timeout", duration_ms=ms)
        raise CheckError(2, "E_TIMEOUT", f"MSBuild 运行超过 {cfg.timeout_sec} 秒超时") from exc
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "启动 MSBuild.exe 权限被拒") from exc
    except OSError as exc:
        # WinError 1260 为 ERROR_ACCESS_DISABLED_BY_POLICY（AppLocker/SRP/WDAC 策略拦截）
        win_err = getattr(exc, "winerror", None)
        if win_err == 1260:
            raise CheckError(EXIT_PERM, "E_PERM", "MSBuild.exe 被组策略/AppLocker/WDAC 阻止（WinError 1260）") from exc
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL", f"启动 MSBuild 失败：{type(exc).__name__}") from exc

    duration_ms = int((time.monotonic() - start) * 1000)
    out_text = (proc.stdout or "")[:MAX_RUN_OUTPUT_CHARS]
    err_text = (proc.stderr or "")[:MAX_RUN_OUTPUT_CHARS]
    code, short, detail = classify_msbuild_result(proc.returncode, out_text, err_text)
    # 仅在默认测试命令场景检查标记文件是否落盘，用于核对 Execute() 确已执行
    marker_present = False
    if "cskf-msbuild-marker.txt" in cfg.command:
        temp_dir = os.environ.get("TEMP", "")
        marker_present = bool(temp_dir and os.path.isfile(os.path.join(temp_dir, "cskf-msbuild-marker.txt")))
    bytes_out = len(out_text.encode("utf-8", errors="replace"))
    out_sha = sha8(out_text + err_text)
    level = "INFO" if code == EXIT_OK else "ERROR"
    emit_log(level, "run.result", code,
             f"msbuild finished: msbuild_rc={proc.returncode} marker_present={str(marker_present).lower()} "
             f"out_sha8={out_sha} result={short}",
             err=None if code == EXIT_OK else f"{short}: {detail}",
             bytes_count=bytes_out, duration_ms=duration_ms)
    return {"code": code, "short": short, "detail": detail, "msbuild_rc": proc.returncode,
            "marker_present": marker_present, "stdout_tail": out_text[-3000:]}
```

条件：见卡头前提；`--inspect` 在任意平台只读运行；`run_msbuild` 只在显式 `--run` 且宿主路径存在时被 `main` 调用，子进程参数 `shell=False`、超时 1–300 秒。
检测/噪声：`inspect_proj_file` 只读文件并写 `stdout`/`stderr` 摘要；`run_msbuild` 会产生 Sysmon 1 `MSBuild.exe`（及可能的 `csc.exe`、`<COMMAND>` 子进程）事件；CodeTaskFactory 路径下预期 `%TEMP%` 临时 `.cs`/`.dll` 短暂创建（Sysmon 11），超时路径只终止直接子进程句柄，残留孙进程需按清理节核对。

### 9. 离线自检：模板、转义、四层优先级、宿主预检与失败归类

本段定义 `require` 断言与 `expect_error` 受控错误断言，并用固定基线配置与注入的虚拟文件表 `fake_is_file` 执行离线测试：两种任务工厂模板与 CDATA 片段回读、C# 转义往返与 `]]>`/非法任务名/非 `.proj` 后缀拒绝、.NET Framework/VS/`dotnet` 三类宿主预检分支（含 `ToolsVersion` 错位与 CodeTaskFactory 遇 .NET SDK）、四层配置合并优先级、MSBuild 命令参数顺序和 `classify_msbuild_result` 退出码归类。全程**不写文件、不启动子进程、不联网**（唯一一次真实路径访问是对确定不存在的目录尝试只读打开配置）。

```python
# msbuild_inline_check.py 第 9/10 段：离线自检场景与断言
def require(condition: bool, detail: str) -> None:
    """自检断言：不成立时抛 CheckError(3, E_VERIFY)；不依赖可被 -O 移除的 assert。"""
    if not condition:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"自检断言失败：{detail}")


def expect_error(fn: Callable[[], Any], code: int, short: str, label: str) -> int:
    """执行 fn 并确认抛出指定 code/short 的 CheckError；符合预期返回 1，否则抛 E_VERIFY。"""
    try:
        fn()
    except CheckError as exc:
        require(exc.code == code and exc.short == short,
                f"{label} 期望 {code}/{short}，实际 {exc.code}/{exc.short}")
        return 1
    raise CheckError(EXIT_VERIFY, "E_VERIFY", f"{label} 未按预期抛错")


def run_selftest(cfg: Config) -> None:
    """运行全部纯内存自检场景，向 stdout 输出校准摘要与末行 self-check ok。"""
    emit_log("INFO", "selftest.begin", EXIT_OK, "offline msbuild inline self-check begin")
    # 用固定基线参数，不受用户额外传入的 --tools-version 等覆盖干扰
    base = replace(cfg, proj_file=DEFAULT_PROJ_FILE, task_name=DEFAULT_TASK_NAME,
                   command=DEFAULT_COMMAND, log_level="INFO",
                   mode="codetask", tools_version="4.0", msbuild_path="")

    # 场景 1：CodeTaskFactory 模板渲染、XML 解析与逐字段回读一致性
    ct_text = render_proj(base)
    ct_summary = validate_proj_xml(ct_text, strict=True)
    require_generated_shape(ct_summary, base, build_fragment(base))
    emit_log("DEBUG", "selftest.case", EXIT_OK, "case codetask template render and shape ok")
    for needle in ('TaskFactory="CodeTaskFactory"',
                   r'AssemblyFile="$(MSBuildToolsPath)\Microsoft.Build.Tasks.v4.0.dll"',
                   '<Reference Include="System" />',
                   '<Code Type="Fragment" Language="cs"><![CDATA['):
        require(needle in ct_text, f"codetask 模板缺少片段：{needle}")

    # 场景 2：RoslynCodeTaskFactory 对照模板（Core DLL + Process 引用 + Current 工具集）
    ros_cfg = replace(base, mode="roslyn", tools_version="Current")
    ros_text = render_proj(ros_cfg)
    require_generated_shape(validate_proj_xml(ros_text, True), ros_cfg, build_fragment(ros_cfg))
    require('<Reference Include="System.Diagnostics.Process" />' in ros_text,
            "roslyn 模板缺少 System.Diagnostics.Process 引用")

    # 场景 3：C# 字面量转义往返（含反斜杠与双引号）与非法输入拒绝计数
    special = replace(base, command=r'C:\Windows\System32\whoami.exe "lab arg"')
    sp_summary = validate_proj_xml(render_proj(special), True)
    require(sp_summary["using_tasks"][0]["code_text"] == build_fragment(special),
            "特殊字符命令的 CDATA 回读不一致")
    reject_cnt = 0
    reject_cnt += expect_error(lambda: validate_fields(replace(base, command="echo ]]>")),
                               1, "E_ARG", "命令含 CDATA 结束符")
    reject_cnt += expect_error(lambda: validate_fields(replace(base, task_name="1BadTask")),
                               1, "E_ARG", "数字开头任务名")
    reject_cnt += expect_error(lambda: validate_fields(replace(base, task_name="Bad-Task")),
                               1, "E_ARG", "连字符任务名")
    reject_cnt += expect_error(lambda: validate_fields(replace(base, proj_file="./demo.csproj")),
                               1, "E_ARG", "csproj 扩展名")
    reject_cnt += expect_error(lambda: merge_str("command", "", {"command": 123},
                                                 DEFAULT_COMMAND, {}),
                               3, "E_VERIFY", "JSON command 类型非字符串")
    # 只读尝试打开确定不存在的子目录中的显式配置；open 失败直接抛 FileNotFoundError，不创建任何文件
    reject_cnt += expect_error(
        lambda: read_config_bytes("./cskf-no-such-dir-msbuild-9f31/cskf.json", True),
        1, "E_ARG", "显式配置缺失")

    # 场景 4：四层优先级（命令行 > 环境变量 > JSON > 默认），全部传入独立 environ 不污染全局
    j_obj = {"task_name": "JsonTask"}
    v1 = merge_str("task_name", "CliTask", j_obj, DEFAULT_TASK_NAME, {"CSKF_TASK_NAME": "EnvTask"})
    v2 = merge_str("task_name", "", j_obj, DEFAULT_TASK_NAME, {"CSKF_TASK_NAME": "EnvTask"})
    v3 = merge_str("task_name", "", j_obj, DEFAULT_TASK_NAME, {})
    v4 = merge_str("task_name", "", {}, DEFAULT_TASK_NAME, {})
    require((v1, v2, v3, v4) == ("CliTask", "EnvTask", "JsonTask", DEFAULT_TASK_NAME),
            "四层合并优先级顺序错误")

    # 场景 5：宿主预检（虚拟文件表模拟 .NET Framework 目录、VS 目录与 dotnet SDK）
    fw64 = framework_msbuild_path(True, {"SystemRoot": r"C:\Windows"})
    vs_exe = r"C:\Program Files\VS\MSBuild\Current\Bin\MSBuild.exe"
    dotnet_exe = r"C:\Program Files\dotnet\dotnet.exe"
    fake_files = {
        fw64.lower(), fw64.lower().replace("MSBuild.exe", "Microsoft.Build.Tasks.v4.0.dll"),
        fw64.lower().replace("MSBuild.exe", "csc.exe"),
        vs_exe.lower(), vs_exe.lower().replace("MSBuild.exe", "Microsoft.Build.Tasks.Core.dll"),
    }
    fake_is_file = lambda p: p.replace("/", "\\").lower() in fake_files
    require(preflight_host(fw64, base, fake_is_file)["compatible"], "Framework64 正常组合应兼容")
    # 故意改 ToolsVersion 或改用只有 Core DLL 的 VS 目录，验证预检能指出缺件/路径错位
    tv_bad = preflight_host(fw64, replace(base, tools_version="Current"), fake_is_file)
    vs_for_ct = preflight_host(vs_exe, base, fake_is_file)
    ros_on_vs = preflight_host(vs_exe, ros_cfg, fake_is_file)
    ct_on_dotnet = preflight_host(dotnet_exe, base, fake_is_file)
    require(not tv_bad["compatible"] and not vs_for_ct["compatible"], "ToolsVersion 错位预检应判不兼容")
    require(ros_on_vs["compatible"], "Roslyn 配 VS Core DLL 应兼容")
    require(not ct_on_dotnet["compatible"] and
            any("unsupported on .NET SDK" in w for w in ct_on_dotnet["warnings"]),
            "CodeTaskFactory 遇 dotnet msbuild 应预检不兼容")

    # 场景 6：虚拟文件表仅含 dotnet 时自动回退到 dotnet（供复现 CodeTaskFactory 缺件），并拒绝不存在的显式宿主
    only_dot_fw = lambda p: p == dotnet_exe
    picked_virtual = choose_host_exe(base, is_file=only_dot_fw,
                                     which=lambda name: dotnet_exe if name == "dotnet" else None)
    require(picked_virtual == dotnet_exe, "缺 Framework MSBuild 时应回退到 dotnet 以复现失败分支")
    expect_error(lambda: choose_host_exe(replace(base, msbuild_path=r"C:\no-such-msbuild.exe"),
                                        is_file=lambda p: False, which=lambda name: None),
                 1, "E_NOT_FOUND", "显式宿主不存在")

    # 场景 7：MSBuild 命令行构造（含 dotnet 子命令差异与 /nr:false 开关）与失败归类
    ct_cmd = build_msbuild_command(fw64, DEFAULT_PROJ_FILE, False)
    ct_nr = build_msbuild_command(fw64, DEFAULT_PROJ_FILE, True)
    dn_cmd = build_msbuild_command(dotnet_exe, DEFAULT_PROJ_FILE, False)
    require(ct_cmd[-3:] == ["/nologo", "/v:minimal", "/t:Build"] and ct_cmd[1].endswith(".proj"),
            "原生 MSBuild 参数顺序不符合清单行")
    require(ct_nr[-1] == "/nr:false" and dn_cmd[1] == "msbuild",
            "节点重用或 dotnet 子命令构造不符")
    c0, s0, _ = classify_msbuild_result(0, "Build succeeded.", "")
    c1, s1, _ = classify_msbuild_result(1, "error MSB4062: task could not be loaded from the assembly", "")
    c4, s4, _ = classify_msbuild_result(1, "MSBuild : error : Access is denied.", "")
    c3, s3, _ = classify_msbuild_result(1, "Inline.cs(1,1): error CS0103: name does not exist", "")

    # 汇总输出为固定结构，便于离线学习者核对判读点
    ros_ref_count = len(factory_spec("roslyn")[2])
    print(f"selftest templates: codetask=ok roslyn=ok fragment_echo=ok refs_roslyn={ros_ref_count}")
    print(f"selftest rejects: expected_rejects={reject_cnt} of 6 passed")
    print(f"selftest hosts: fw_ok=1 tv_bad=1 vs_ct_bad=1 vs_ros_ok=1 dotnet_ct_bad=1 fallback_dotnet={str(picked_virtual == dotnet_exe).lower()}")
    print(f"selftest merge: precedence_ok=4 merge_cases=({v1},{v2},{v3})")
    print(f"selftest classify: ok={c0}/{s0} factory={c1}/{s1} perm={c4}/{s4} compile={c3}/{s3} cmd_flags=ok")
    emit_log("INFO", "selfcheck.ok", EXIT_OK,
             "offline msbuild inline self-check passed (no files written, no MSBuild started)")
    print("self-check ok")
```

条件：见卡头前提；本段自检只用固定测试字符串与内存虚拟文件表，不调用 `write_proj_file` 或 `run_msbuild`；`choose_host_exe` 虚拟分支显式传 `is_file` 回调，不触碰真实 MSBuild 文件。
检测/噪声：纯内存计算加一次确定失败的只读 `open`（不产生文件创建或子进程）；输出仅为 `stdout` 摘要行与 `stderr` JSON Lines（`selftest.begin`、`selfcheck.ok`），无 Sysmon 事件。

### 10. 动作编排、运行入口 `main` 与异常兜底

本段把各段函数串成完整 CLI 动作链：`--help` 直接打印用法退出 0；`--list-hosts` 只读列出候选宿主（`stdout` 可读列表 + DEBUG 日志 `hosts.listed`）；`--inspect` 调用第 8 段只读解析；默认/`--selftest` 运行第 9 段离线自检。`--write`/`--run` 在动作前先渲染并做 `require_generated_shape` 静态回读校验；`--run` 在非 Windows 直接退出 1（`E_ARG`），未配 `--write` 时要求磁盘 `<PROJ_FILE>` 已存在且内容一致（防旧文件误跑），随后做宿主选择与预检（预检预测不兼容只记 WARN `preflight.mismatch` 并继续让 MSBuild 实跑，以真实 MSBuild 输出呈现失败分支），最后输出 MSBuild 输出尾部与结果摘要并按归类码退出。所有 `CheckError` 统一记 `fatal` JSONL 并返回 D02 退出码，未预期异常兜底返回 2。

```python
# msbuild_inline_check.py 第 10/10 段：动作编排、main 入口与异常兜底
def _read_existing_for_run(path: str, expected_text: str) -> None:
    """--run 单独使用时核对已有 .proj 存在且与当前配置渲染一致；不一致抛 E_ARG(1)。"""
    try:
        with open(path, "rb") as handle:
            raw = handle.read(MAX_PROJ_BYTES + 1)
    except FileNotFoundError as exc:
        raise CheckError(EXIT_ARG, "E_ARG", ".proj 不存在；请先加 --write 生成或 --write --run 一起执行") from exc
    except PermissionError as exc:
        raise CheckError(EXIT_PERM, "E_PERM", "读取已有 .proj 权限被拒") from exc
    if len(raw) > MAX_PROJ_BYTES:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", "已有 .proj 超过 256 KiB 上限")
    existing_text = decode_proj_bytes(raw)
    # 允许末尾换行差异，其余文本须完全一致，避免拿旧配置生成的文件跑出意外命令
    if existing_text.strip() != expected_text.strip():
        raise CheckError(EXIT_ARG, "E_ARG", "已有 .proj 与当前配置不一致；请加 --write --force 重新生成")
    validate_proj_xml(existing_text, strict=True)
    emit_log("INFO", "proj.unchanged", EXIT_OK, "existing .proj matches current config; reuse for run")


def main(argv: list[str]) -> int:
    """程序入口：解析命令行、加载四层配置、分发动作并按 D02 退出码返回 0–4。"""
    try:
        opts = parse_args(argv)
        if opts.help:
            # 帮助路径不读配置、不查宿主，干净退出 0
            usage()
            return EXIT_OK
        cfg = load_runtime_config(opts)

        if opts.list_hosts:
            rows = discover_hosts()
            for row in rows:
                print(f"host kind={row['kind']} exists={int(row['exists'])} "
                      f"has_v4={int(row['has_v4'])} has_core={int(row['has_core'])} "
                      f"has_csc={int(row['has_csc'])} exe={row['exe']}")
            emit_log("DEBUG", "hosts.listed", EXIT_OK, f"candidate hosts listed: count={len(rows)}")
            return EXIT_OK
        if opts.inspect_path:
            inspect_proj_file(opts.inspect_path)
            return EXIT_OK
        if opts.do_selftest:
            run_selftest(cfg)
            return EXIT_OK

        # 写盘或运行前统一先做内存渲染与 XML 回读自检，坏模板不会进入 MSBuild
        rendered = render_proj(cfg)
        require_generated_shape(validate_proj_xml(rendered, strict=True), cfg, build_fragment(cfg))
        if opts.do_write:
            write_proj_file(cfg.proj_file, rendered, opts.force)
        if not opts.do_run:
            # 只给 --write 时完成写入即退出 0
            return EXIT_OK

        # --run 单独使用（未加 --write）时，确保磁盘文件就是本次配置对应的模板
        if not opts.do_write:
            _read_existing_for_run(cfg.proj_file, rendered)
        msbuild_exe = choose_host_exe(cfg)
        pf = preflight_host(msbuild_exe, cfg)
        if pf["compatible"]:
            emit_log("INFO", "preflight.checked", EXIT_OK,
                     "preflight ok: predicted task factory assemblies present for mode")
        else:
            # 不兼容预检只告警，继续运行以收集 MSBuild 真实失败报错与进程遥测
            emit_log("WARN", "preflight.mismatch", EXIT_OK,
                     "preflight warnings: " + "; ".join(pf["warnings"])[:180])
        res = run_msbuild(cfg, msbuild_exe)
        if res["stdout_tail"].strip():
            print("---- msbuild stdout tail ----")
            print(res["stdout_tail"])
        print(f"run summary: msbuild_rc={res['msbuild_rc']} code={res['code']} "
              f"short={res['short']} marker_present={int(res['marker_present'])}")
        return int(res["code"])
    except CheckError as exc:
        # 受控错误写一条 fatal JSONL；detail 由本脚本生成，不含命令原文或配置全文
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        print(f"failed [{exc.short}] (exit {exc.code}): {exc.detail}", file=sys.stderr)
        return exc.code
    except KeyboardInterrupt:
        # 用户 Ctrl+C：只结束当前辅助器；若 MSBuild 已启动，按清理节核对进程树
        emit_log("WARN", "interrupted", EXIT_INTERNAL, "interrupted by user; check lab process tree",
                 err="E_INTERNAL: KeyboardInterrupt")
        return EXIT_INTERNAL
    except Exception as exc:
        # 兜底未预期异常只记异常类型名，避免异常字符串携带本机绝对路径或环境信息
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted by unexpected error",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        print(f"unexpected failure [E_INTERNAL]: {type(exc).__name__}", file=sys.stderr)
        return EXIT_INTERNAL


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```

条件：见卡头前提；`--write` 可在非 Windows 运行（只写 XML 文本），`--run` 仅限 `sys.platform == "win32"`；非 `--write` 的 `--run` 不创建或修改 `<PROJ_FILE>`。
检测/噪声：`--selftest`/`--inspect`/`--list-hosts`/`--help` 均不创建子进程；`--run` 实跑时产生 Sysmon 1 `MSBuild.exe`（及 `<COMMAND>` 子进程、CodeTaskFactory 编译路径下的 `csc.exe`）事件与辅助器 `run.result`/`fatal` 自产日志。

## 预期行为与失败分支

正常链路（`codetask` 默认模式）：辅助器把四层配置合并成 `task_name` 与 `command`，生成带 `xmlns="http://schemas.microsoft.com/developer/msbuild/2003"` 和 `ToolsVersion="4.0"` 的 `.proj`；XML 回读通过后写入 `<PROJ_FILE>`。Windows 上 `MSBuild.exe <PROJ_FILE> /nologo /v:minimal /t:Build` 启动：解析工具集时 `$(MSBuildToolsPath)` 指向 `...\Microsoft.NET\Framework64\v4.0.30319\`；`UsingTask` 从该目录的 `Microsoft.Build.Tasks.v4.0.dll` 加载 `CodeTaskFactory`；任务工厂用 CodeDOM（调用同目录 `csc.exe`）把 `System.Diagnostics.Process.Start("<转义后的命令>");` 包进任务 `Execute()` 编译成临时程序集并在 MSBuild 进程内加载执行；临时编译文件在清理阶段删除（时间线上留下创建/删除记录），`Execute()` 调用 `Process.Start` 创建 `<COMMAND>` 子进程（默认 `cmd.exe` 向 `%TEMP%\cskf-msbuild-marker.txt` 写入 `cskf-lab-msbuild-marker`）；`Build` 目标成功后 MSBuild 退出 0，辅助器归类 `E_OK` 并退出 0。若启动时加了 `--no-node-reuse`，命令行末尾追加 `/nr:false`，所有工作节点在构建结束即退出。`roslyn` 模式链路相同，只是改用 VS MSBuild 的 `Microsoft.Build.Tasks.Core.dll` 中 `RoslynCodeTaskFactory`，Roslyn 在 MSBuild 进程内完成编译，**不产生 `csc.exe` 子进程与 `%TEMP%` 随机 `.cs`/`.dll` 编译临时文件**，但最终 `<COMMAND>` 子进程仍由执行任务的 MSBuild 进程树创建。

`--selftest` 离线自检期望 `stdout`（静态推导的预期形态；本卡编写环境未运行该脚本，实际数值以本地 Python 运行为准）：

```text
selftest templates: codetask=ok roslyn=ok fragment_echo=ok refs_roslyn=2
selftest rejects: expected_rejects=6 of 6 passed
selftest hosts: fw_ok=1 tv_bad=1 vs_ct_bad=1 vs_ros_ok=1 dotnet_ct_bad=1 fallback_dotnet=true
selftest merge: precedence_ok=4 merge_cases=(CliTask,EnvTask,JsonTask)
selftest classify: ok=0/E_OK factory=1/E_NOT_FOUND perm=4/E_PERM compile=3/E_VERIFY cmd_flags=ok
self-check ok
```

下表区分「辅助器自身退出码（D02 0–4）」「MSBuild 原生退出码」和失败发生在哪一步，避免教学排错时把两者混为一谈：

| 场景 | 预期行为与现象 | 辅助器退出码 / 短码（MSBuild 原生退出码） | 依据与定位要点 |
| --- | --- | --- | --- |
| 正常默认 `codetask` 模板 + Framework64 MSBuild + `Build` 目标 | MSBuild 输出最小构建摘要，编译期间 `csc.exe` 短暂出现后消失，子进程 `cmd.exe` 创建 `%TEMP%\cskf-msbuild-marker.txt`，MSBuild 退出 | 辅助器 0 / `E_OK`（MSBuild 0） | 清单行命令链；LOLBAS `Msbuild.yml` `Execute`/`T1127.001` |
| 正常 `roslyn` 对照模板 + VS Build Tools MSBuild | 无 `csc.exe` 子进程、无 `%TEMP%` 任务 `.cs`/`.dll`；任务在 MSBuild 进程内编译执行并拉起 `cmd.exe` 写标记文件 | 辅助器 0 / `E_OK`（MSBuild 0） | `RoslynCodeTaskFactory` 进程内 Roslyn 编译；`<Reference>` 已含 `System.Diagnostics.Process` |
| **仅有 .NET SDK 的 `MSBuild.exe` / `dotnet msbuild` 跑 `CodeTaskFactory` 模板** | 加载 `<UsingTask>` 时找不到/无法装载 `CodeTaskFactory`（常见 `MSB4062` 或 `task factory ... could not be loaded` 文本，含本地化「任务工厂」提示）；`Build` 目标不执行，无标记文件、无 `<COMMAND>` 子进程 | 辅助器 `run` 返回 1 / `E_NOT_FOUND`（MSBuild 非零，通常 1）；预检 WARN `unsupported on .NET SDK` | 清单行失败分支；CodeTaskFactory 依赖 .NET Framework CodeDOM，`dotnet msbuild` 不支持 |
| **`ToolsVersion` 与宿主不匹配导致 `$(MSBuildToolsPath)` 指错目录** | 例如 `ToolsVersion="4.0"` 的 `v4.0.dll` 模板在 VS MSBuild 下 `$(MSBuildToolsPath)` 解析到不含 `Microsoft.Build.Tasks.v4.0.dll` 的目录，任务工厂程序集装载失败（`MSB4062`）；若 `ToolsVersion` 值本身不被宿主工具集表接受，则在项目加载早期报无效 `ToolsVersion` | 工厂 DLL 缺失归 1 / `E_NOT_FOUND`（MSBuild 非零）；`ToolsVersion` 无效文本命中 `toolsversion` 规则时归 3 / `E_VERIFY`（MSBuild 非零） | 清单行失败分支；本卡 `--tools-version` 可注入错位版本复现，预检只 WARN 不代跑 |
| `roslyn` 模板缺 `System.Diagnostics.Process`（手改 `.proj` 去掉该 `<Reference>`） | Roslyn 编译阶段报 `CS0103`（`Process` 未定义）或 `CS0012`（缺少程序集引用）；任务不执行，`<COMMAND>` 不产生 | 辅助器 3 / `E_VERIFY`（MSBuild 非零） | 清单行「`Language="cs"` 需 `<Reference>` 含 `System.Diagnostics.Process` 所在程序集」 |
| `<TASK_NAME>` 非标识符或 `<COMMAND>` 含 `]]>` / 换行 | 辅助器在写盘前 `validate_fields` 拒绝；若为手改 `.proj` 含 `]]>` 或标签非法，MSBuild XML 解析报错 | 辅助器写前拦截为 1 / `E_ARG`（不启动 MSBuild）；手改坏 XML 实跑归 3 / `E_VERIFY`（MSBuild 非零） | C# 标识符/XML 名约束与 CDATA 词法约束 |
| C# 语法过新（如给 CodeDOM 老 `csc.exe` 写 `$"..."`） | 老版 `csc.exe` 返回 `CS1056` 等语法错误，内联任务编译失败；目标不执行 | 辅助器 3 / `E_VERIFY`（MSBuild 非零） | Framework 目录内置老版 CodeDOM 编译器语法级别受限；改用 `RoslynCodeTaskFactory` 可支持新语法 |
| 现代 .NET 宿主上 `Process.Start("<整串带参命令>")` | `Process.Start(string)` 把整串当可执行文件名，含空格参数时抛 `Win32Exception`（「系统找不到指定的文件」），MSBuild 报任务执行失败；此前编译环节已成功 | 命中「系统找不到指定的文件」归 1 / `E_NOT_FOUND`（MSBuild 非零）；否则归 3 / `E_VERIFY` | `Process.Start(string)` 重载在 .NET Framework 与现代 .NET 上的行为差异；改用 `ProcessStartInfo(FileName, Arguments)` 分离 |
| `<COMMAND>` 目标不存在（如 `C:\no-such-demo.exe`） | 任务 `Execute()` 内抛异常，MSBuild 报任务失败并返回非零；`%TEMP%` 编译临时文件曾短暂创建，目标子进程未创建 | 1 / `E_NOT_FOUND` 或 3 / `E_VERIFY`（按错误文本匹配；MSBuild 非零） | 编译成功 ≠ 子进程创建成功；检测上会出现 `MSBuild.exe` 运行但无子进程的分支 |
| 运行中 `<PROJ_FILE>` 被改成与当前配置不同 | `--run` 未加 `--write` 时 `_read_existing_for_run` 拒绝，避免误跑磁盘上别的项目文件 | 1 / `E_ARG`（不启动 MSBuild） | 辅助器防误执行设计 |
| MSBuild 工作节点驻留 | 未加 `--no-node-reuse`（默认 `/nr` 行为）时，若 MSBuild 派生了工作节点，构建结束后部分 `MSBuild.exe` 仍驻留一段时间（默认空闲超时约 15 分钟）；内联任务本身同步执行完毕 | 不影响退出码（MSBuild 0 / 辅助器 0） | 默认命令未加 `/m` 通常主进程内直接完成；`/nr:false` 强制节点退出 |
| AppLocker/SRP/WDAC 阻止 `MSBuild.exe` | `CreateProcess` 失败（WinError 1260 或 5）或策略拦截内联任务程序集；无内联代码执行 | 4 / `E_PERM`（辅助器捕获 WinError 1260/权限异常，或从 MSBuild 输出文本匹配策略/拒绝访问） | 微软推荐阻止规则含 MSBuild；事件见 `AppLocker/EXE and DLL` 8004 与 CodeIntegrity |
| 写入 `<PROJ_FILE>` 目录被拒 / `--timeout` 超时 | 写盘被拒直接报 `E_PERM`；运行超时时辅助器终止直接子进程等待并报超时（孙进程可能残留，需按清理节处理） | 写盘拒绝 4 / `E_PERM`；超时 2 / `E_TIMEOUT` | D02 退出码 0–4 约定 |
| `--selftest` / `--inspect` | 纯离线内存自检或只读解析已有 `.proj`；不启动 MSBuild，不执行内联代码 | 0 / `E_OK`（参数或格式错误则按表返回 1、3、4） | 卡内自检与蓝队只读检查入口 |

## 对应检测观测

以下观测点按本卡链路、库内 Sysmon 规则片段与 LOLBAS `Msbuild.yml` 检测引用整理；本卡未在实机采集事件，阈值与白名单须先在隔离靶场采集基线。**同一次 `CodeTaskFactory` 运行会按固定先后顺序留下多条不同来源的进程/文件线索，单条规则容易误报或漏报，应按进程树与时间窗口做序列关联。**

1. **Sysmon 1（ProcessCreate）——首要观测面**。
   - 外层命令行：`<Image>` 为 `...\MSBuild.exe`，`<CommandLine>` 含 `<PROJ_FILE>`（尤其以 `.proj` 结尾而非 `.sln`/`.csproj`）及 `/nologo`、`/v:minimal`、`/t:Build`。若调用方改名运行 MSBuild，`<Image>` 文件名会变，而 `<OriginalFileName>` 仍为 `MSBuild.exe`——库内 olafhartong 模块化配置 [include_msbuild.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/1_process_creation/include_msbuild.xml) 正是用 `<OriginalFileName condition="is">MSBuild.exe</OriginalFileName>` 做包含匹配（标注 `technique_id=T1127`）。同理可用 4688 的可执行路径配合文件版本信息交叉核对。
   - 父进程链：清单行指出「父进程为脚本宿主或 `cmd`」——典型异常链是 `cmd.exe`/`powershell.exe`/`pwsh.exe`/`wscript.exe`/`cscript.exe`/`mshta.exe`（甚至 Office 进程）→ `MSBuild.exe`。LOLBAS `Msbuild.yml` 第 62、66、69–71 行引用的 Sigma/Elastic 规则（如 `proc_creation_win_msbuild_susp_parent_process`、`msbuild_started_by_script`、由 Office 启动、重命名 MSBuild）也聚焦这些异常父进程与启动形态。
   - `CodeTaskFactory` 编译子进程：`MSBuild.exe`（或其工作节点）短暂派生框架目录 `csc.exe`，命令行含 `/out:` 与指向 `%TEMP%` 的临时源/输出路径——这是区分 `CodeTaskFactory`（CodeDOM）与 `RoslynCodeTaskFactory`（进程内编译）的强信号。而 `<COMMAND>` 子进程（默认 `cmd.exe`）的父进程同样是执行任务的 `MSBuild.exe`（若启用 `/m` 外部节点则是子节点 `MSBuild.exe`），形成 `父脚本/cmd → MSBuild.exe → cmd.exe` 三层短生命周期链。
   - 4688 对应观测：开启组策略「审核进程创建」（成功）和「在进程创建事件中包含命令行」后，`Security` 日志 4688 的 `NewProcessName`、`CommandLine`、`ParentProcessName`（Windows 10 1809+ 该字段可用性依版本）提供同源证据；Sysmon 1 额外提供 `OriginalFileName`、`Hashes` 等字段。
   - 节点重用盲区：若未关 `/nr`，部分驻留 `MSBuild.exe` 节点的创建时间早于当前 `.proj` 触发时间，按「进程创建时间窗口」拉取日志时要向前放宽时间窗，并追踪同一 `ParentProcessId` 或 `ProcessGuid` 链。
2. **Sysmon 11（FileCreate）与 Sysmon 23（FileDelete）——落地文件与清理痕迹**。
   - 任务文件落地：`.proj` 写入临时目录/用户可写目录时产生 Sysmon 11，`<Image>` 常为编辑器、脚本宿主（`powershell.exe`/`cmd.exe`/`wscript.exe`）或下载器，而不是 `MSBuild.exe`（MSBuild 是读它而非写它）。库内 [include_microsoft_msbuild_scripts.xml](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/11_file_create/include_microsoft_msbuild_scripts.xml) 用 `<TargetFilename condition="end with">.*proj</TargetFilename>` 和 `.sln` 做包含——**注意 `.*proj` 同时命中正常 `.csproj` 和可疑 `.proj`**，部署时应收窄到 `end with` 为 `.proj` 但排除 `.csproj`（Sysmon XML 规则组内 exclude 关系），否则开发机上噪声很大。
   - 编译临时文件：`CodeTaskFactory` 编译时 `%TEMP%` 下出现随机命名的 `.cs` 源文件、`.dll` 输出（以及伴随的临时命令行/响应文件），`<Image>` 指向 `MSBuild.exe` 或 `csc.exe`；随后正常清理产生 Sysmon 23（FileDelete，需 Sysmon 配置启用 FileDelete 规则，否则只有 11 没有 23）。强杀 `MSBuild.exe`/`csc.exe` 后这些文件可能残留，成为事后磁盘取证或 `%TEMP%` 扫描线索。**`RoslynCodeTaskFactory` 没有这组 `%TEMP%` `.cs`/`.dll` 编译痕迹**，所以检测不能只靠 Sysmon 11 临时文件。
   - 动作结果文件：本卡默认 `<COMMAND>` 由子进程 `cmd.exe` 创建 `%TEMP%\cskf-msbuild-marker.txt`（Sysmon 11 `<Image>` 为 `cmd.exe`）。在真实攻击模拟中同理会出现重定向/临时下载/结果文件写入，具体路径取决于 `<COMMAND>`。
   - 其他 Sysmon 事件区分：本卡默认命令不联网，**不应**出现指向外部地址的 Sysmon 3（NetworkConnection）/Sysmon 22（DnsQuery）；若靶场看到 `MSBuild.exe` 主动联网（NuGet 还原、远程 Logger 下载或改写的内联代码访问 URL），反而是比本机内联任务更强的告警点（LOLBAS `Msbuild.yml` 第 63、68 行专门列出 MSBuild 网络连接与 SilentTrinity MSBuild stager 网络检测）。库内还归档了 [include_msbuild.xml（文件可执行检测）](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/29_file_executable_detected/include_msbuild.xml)，按 `<Image condition="image">MSBuild.exe</Image>` 纳入监测，可配合文件扫描侧记录使用（Sysmon 日志采集总则见 [Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)）。
3. **程序集/模块与 .NET ETW 观测**。托管内联任务程序集在进程内加载并 JIT 编译，可靠的观测是 .NET 运行时 ETW（Provider `Microsoft-Windows-DotNETRuntime`，GUID `{E13C0D23-CCBC-4E12-931B-D9CC2EEE27E4}`）的 `AssemblyLoad`/`MethodJit`（以及 CodeDOM 的 `csc.exe` 子进程生命周期）。Sysmon 7（ImageLoaded）主要记录经映像加载器的模块装载：可观察 `MSBuild.exe` 进程加载相关原生依赖，但不要把「Sysmon 7 必定出现随机内联 DLL 名」当作硬条件（内存加载的程序集或裁剪配置下可能没有对应 Sysmon 7 记录）。若内联代码或子进程创建远程线程/访问其他进程，才进入 Sysmon 8/10 观测面（本卡默认 `Process.Start` 不跨进程写内存，不产生这类事件）。
4. **脚本宿主与命令行审计（4104/400）**。从 PowerShell 启动本链时，PowerShell 4104（ScriptBlock Logging，`Microsoft-Windows-PowerShell/Operational`）记录包含 `MSBuild.exe`、`.proj`、`CodeTaskFactory` 等关键字的调用脚本块；若 `<PROJ_FILE>` 路径或整个 XML 内容以命令行/字符串方式传给脚本，4104 可留存模板文本特征。PowerShell 引擎状态日志 400 记录会话启动。注意若脚本经 `-EncodedCommand` 传入，Sysmon 1 命令行只显示 Base64，需离线解码后才看到 `.proj` 参数，而 4104 记录的是解码后的脚本块。
5. **策略拦截与缓解观测**。
   - AppLocker：`Microsoft-Windows-AppLocker/EXE and DLL` 通道的 8004（规则拒绝）/8003（仅审计模式下本会被拒）事件给出被拦文件路径与规则名；DLL 规则策略若限制非白名单目录 DLL 加载，也会影响临时编译输出 DLL 装载。LOLBAS `Msbuild.yml` 第 72 行链接微软「推荐的阻止规则」把 MSBuild 列入受管工作站建议拦截名单。
   - WDAC（App Control for Business）：强制策略拦截时见 `Microsoft-Windows-CodeIntegrity/Operational` 的 3077（审计模式常见 3076）等阻止/审计事件，按 `PolicyName`、文件路径或签名信息关联。应用控制是预防层：事件 3077/8004 一旦产生且进程未运行，内联任务就不会执行。
   - 工作站立项基线：在普通办公终端/服务器非构建角色上，任何非 CI/开发者明确发起的 `MSBuild.exe` 都值得高优先级排查；在构建服务器上则结合服务账号、CI agent 父进程（如构建服务进程而非脚本宿主）和项目目录白名单降噪。
6. **蓝队只读排查辅助与 ATT&CK / 规则回填**。发现磁盘上的可疑 `.proj` 时，先用本卡 `python msbuild_inline_check.py --inspect <文件>` 只读提取 `TaskFactory`、`AssemblyFile`、`References`、`code_sha8` 与 `process_start`/`web_download`/`assembly_load`/`base64` 指示位，不运行 MSBuild 即可初筛。
   - **ATT&CK 映射**：**T1127.001**（Trusted Developer Utilities Proxy Execution: MSBuild，<https://attack.mitre.org/techniques/T1127/001/>，本卡主技术，LOLBAS `Msbuild.yml` 第 12/21/30/38 行一致）；同时按清单行上下文归入 **T1218**（System Binary Proxy Execution，<https://attack.mitre.org/techniques/T1218/>，系统二进制代理执行上位语境，库内相关测试参考 [T1218/T1218.md](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1218/T1218.md)）。注意 Microsoft Learn/旧配置里常写父级 `T1127`（如 olafhartong XML 的 `name` 标注），落规则时建议用子技术 `T1127.001`。
   - **Sigma / 第三方规则来源与库内现状**：LOLBAS `Msbuild.yml` 第 61–71 行列出的规则类别包括：写入可疑目录的脚本文件（`file_event_win_shell_write_susp_directory`）、可疑父进程启动 MSBuild（`proc_creation_win_msbuild_susp_parent_process`）、SilentTrinity/一般 MSBuild 网络连接（`net_connection_win_silenttrinity_stager_msbuild_activity` 等）、Splunk 的异常 MSBuild spawn/重命名/脚本派生规则，以及 Elastic 的 MSBuild beacon 序列、网络连接、脚本/Office 启动、重命名规则。这些规则正文不在本库归档（库内 [Sigma规则目录](../../../../检测响应/Sigma规则/README.md) 只归档了少量教学规则），具体 Sigma `id`、YAML 字段版本与阈值**写卡时回填**（以官方 Sigma/Elastic/Splunk 仓库核对为准），此处不编造规则 ID 或版本号。

## 清理与回滚

本卡不改注册表、系统服务、计划任务、证书信任库或防火墙规则，也不需要管理员权限；实际在靶场改动过的只有自写 `.proj`、可选配置文件、可选日志重定向文件、内联任务拉起的测试进程及其输出文件（本卡默认是 `%TEMP%\cskf-msbuild-marker.txt`），以及驻留的 MSBuild 工作节点（未加 `/nr:false` 时）。清理步骤全部在隔离靶场虚拟机内执行：

1. **先确认并结束本实验启动的残留进程**：
   - 若 `--run` 正常结束且加了 `--no-node-reuse`，MSBuild 与测试子进程通常已退出。若曾超时中断、强杀或启用了节点重用，先在 PowerShell 查看残余：
     ```powershell
     Get-CimInstance Win32_Process -Filter "Name='MSBuild.exe' OR Name='csc.exe' OR Name='cmd.exe'" |
       Where-Object { $_.CommandLine -like '*inline-task.proj*' -or $_.CommandLine -like '*cskf-lab-msbuild-marker*' }
     ```
   - 只对上面核对出**明确属于本实验命令行**的进程执行 `Stop-Process -Id <对应PID>`（不要批量强杀共享构建机上别人的 `MSBuild.exe`）。未加 `/nr:false` 的 MSBuild 空闲工作节点也会在约 15 分钟空闲超时后自行退出。若曾配置过 `--run` 执行其他自写测试命令，按对应子进程命令行特征一并核对并关闭。
2. **删除自写 `.proj`、配置、辅助器副本与日志产物**（在保存这些文件的目录执行 PowerShell）：
   - `Remove-Item -LiteralPath '.\out\inline-task.proj' -Force -ErrorAction SilentlyContinue`（若改过 `<PROJ_FILE>` 路径则按实际路径删除）；若输出目录 `.\out` 是本次专门新建且已确认清空，再 `Remove-Item '.\out' -Force -ErrorAction SilentlyContinue`。
   - `Remove-Item -LiteralPath '.\cskf.json','.\verify.jsonl' -Force -ErrorAction SilentlyContinue`；删除辅助器脚本 `msbuild_inline_check.py` 与语法检查产生的 `__pycache__`（若是你手动复制进靶场的临时副本），不要删库内正式 Markdown 卡片。
3. **清理 `%TEMP%` 标记文件与可能残留的随机编译临时文件**：
   - 标记文件：`Remove-Item -LiteralPath "$env:TEMP\cskf-msbuild-marker.txt" -Force -ErrorAction SilentlyContinue`（若启动 MSBuild 的用户/会话不同，到对应用户的 `AppData\Local\Temp` 核对同名文件）。
   - CodeDOM 编译临时文件正常已被自动删除；若因强杀残留，先确认当前没有正在运行的 `MSBuild.exe`/`csc.exe`，再按**本次实验开始时间之后创建**的条件筛选并人工核对扩展名与内容后再删，**不要**直接清空整个 `%TEMP%` 目录：
     ```powershell
     $since = (Get-Date).AddHours(-1)  # 改成实验实际开始时间，避免误删其他临时文件
     Get-ChildItem -Path $env:TEMP -File -Include *.cs,*.dll |
       Where-Object { $_.CreationTime -ge $since } |
       Select-Object FullName, CreationTime
     # 逐条核对确认为本次 CodeDOM 临时编译产物后，再对列出的明确路径执行 Remove-Item -LiteralPath <路径>
     ```
4. **清进程环境变量覆盖并复验**：
   - 当前 PowerShell 会话若设置过覆盖项：`Remove-Item Env:CSKF_PROJ_FILE,Env:CSKF_TASK_NAME,Env:CSKF_COMMAND,Env:CSKF_CONFIG,Env:CSKF_LOG_LEVEL,Env:CSKF_MODE,Env:CSKF_TOOLS_VERSION,Env:CSKF_TIMEOUT_SEC,Env:CSKF_MSBUILD_PATH -ErrorAction SilentlyContinue`；Bash 下用 `unset CSKF_PROJ_FILE CSKF_TASK_NAME CSKF_COMMAND CSKF_CONFIG CSKF_LOG_LEVEL CSKF_MODE CSKF_TOOLS_VERSION CSKF_TIMEOUT_SEC CSKF_MSBUILD_PATH`。核对 `Get-ChildItem Env:CSKF_*` 无本次残留（这些变量仅设在进程环境时随终端关闭自动消失，不写注册表）。
   - 复验：`Test-Path "$env:TEMP\cskf-msbuild-marker.txt"` 返回 `False`；实验目录中无残留 `.proj` 与 `verify.jsonl`；`python msbuild_inline_check.py --selftest`（若保留辅助器用于后续教学）仍返回 0 且 `self-check ok`。
5. **最彻底回滚**：靶场为专用隔离虚拟机时，直接回滚到实验前快照，可同时清除 `%TEMP%` 残留、驻留进程与所有文件系统痕迹；AppLocker/WDAC 若是为对照实验临时开启的 Audit/Enforce 策略，按实验前导出的策略备份恢复并运行 `gpupdate /force` 或重启靶场生效（恢复策略属于改变主机安全姿态的操作，只在靶场管理员明确授权下执行）。

## 来源与许可

### 库内文件（相对路径链接，已核对存在）

- 任务与规范：[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-178 行）、[数据契约](../../../../../项目文档/数据契约.md)「代码卡」、[公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）、[写作规范](../../../../../项目文档/写作规范.md)。
- 同族与相邻代码卡：[AddType内存编译.md](AddType内存编译.md)（R-C2X-168，D02 配置/日志与 .NET 进程内编译观测写法参照）、[HTML接触点.md](../caldera/HTML接触点.md)（R-C2X-87，分段与收尾格式参照）、[HTA应用启动链.md](../scripts/HTA应用启动链.md)（R-C2X-175，自写模板生成/静态校验/WinError 1260 策略拦截映射写法参照）。
- 公开红队工具手册与 LOLBAS 归档：[Msbuild.yml](../../../../参考资料/引用原文/开源红队工具手册/lolbas/yml/OSBinaries/Msbuild.yml)（第 1–89 行：`.xml`/`.csproj`/`.proj`/Logger/`.rsp` 命令、AWL Bypass、T1127.001、完整路径列表与 Sigma/Splunk/Elastic/WDAC 阻止规则引用；作者 Oddvar Moe，创建于 2018-05-25）与库内随附 [LOLBAS LICENSE](../../../../参考资料/引用原文/开源红队工具手册/lolbas/LICENSE)（本地归档为 GPL-3.0 文本；本卡只做链接与条目字段事实引用，未复制其脚本或规则正文）。
- Sysmon 采集与模块化过滤配置：[Sysmon日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)、olafhartong 模块化 Sysmon 配置中的 [include_msbuild.xml（ProcessCreate）](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/1_process_creation/include_msbuild.xml)、[include_microsoft_msbuild_scripts.xml（FileCreate）](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/11_file_create/include_microsoft_msbuild_scripts.xml)、[include_msbuild.xml（FileExecutableDetected）](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/29_file_executable_detected/include_msbuild.xml) 与 [license.md](../../../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/原文/license.md)（MIT）。
- 相关检测与规则目录：[T1218/T1218.md](../../../../检测响应/免杀与终端规避/AtomicRedTeam/atomics/T1218/T1218.md)（T1218 家族 Atomic Red Team 测试参考，非 MSBuild 专属）、[Sigma规则 README](../../../../检测响应/Sigma规则/README.md)（库内无 MSBuild 专属 Sigma 规则正文，已在正文注明写卡时回填）。

### 官方文档与外部核对

下表为编写时按公开文档机制与清单行内容核对参考的官方出处；本卡编写过程在离线环境完成，未重新联网抓取网页，也未在靶场实跑验证，取得/编写日期记 2026-12-23，后续实机复核时以目标版本在线文档为准。

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| Microsoft Learn：UsingTask element (MSBuild) | <https://learn.microsoft.com/en-us/visualstudio/msbuild/usingtask-element> | `TaskName`、`TaskFactory`、`AssemblyFile` 属性与 `ParameterGroup`/`Task`/`Reference`/`Code` 子元素结构 |
| Microsoft Learn：CodeTaskFactory class | <https://learn.microsoft.com/en-us/dotnet/api/microsoft.build.tasks.codetaskfactory> | `CodeTaskFactory` 类归属与 CodeDOM 内联任务工厂机制（`Microsoft.Build.Tasks.v4.0.dll`） |
| Microsoft Learn：RoslynCodeTaskFactory class | <https://learn.microsoft.com/en-us/dotnet/api/microsoft.build.tasks.roslyncodetaskfactory> | `RoslynCodeTaskFactory`（`Microsoft.Build.Tasks.Core.dll`）与 `Reference`/`Code` 内联 C# 编译配置 |
| Microsoft Learn：CodeDomProvider class | <https://learn.microsoft.com/en-us/dotnet/api/system.codedom.compiler.codedomprovider> | CodeDOM 编译器提供程序与编译输出/临时文件语义（对应 `csc.exe` 与 `%TEMP%` 痕迹） |
| Microsoft Learn：Process.Start method | <https://learn.microsoft.com/en-us/dotnet/api/system.diagnostics.process.start> | `Process.Start(String)` 重载及不同 .NET 实现下对文件名与参数串的处理差异 |
| Microsoft Learn：dotnet msbuild | <https://learn.microsoft.com/en-us/dotnet/core/tools/dotnet-msbuild> | .NET SDK 的 `dotnet msbuild` 命令入口与基于 .NET 运行时的 MSBuild 宿主形态（对照清单行 CodeTaskFactory 不支持分支） |
| Microsoft Learn：MSBuild 文档总览 | <https://learn.microsoft.com/en-us/visualstudio/msbuild/msbuild> | `ToolsVersion` 工具集概念、`$(MSBuildToolsPath)` 保留属性、`/t`/`/nologo`/`/v`/`/nr` 等命令行选项 |
| MITRE ATT&CK T1127.001 | <https://attack.mitre.org/techniques/T1127/001/> | Trusted Developer Utilities Proxy Execution: MSBuild（子技术名称、平台与检测思路） |
| MITRE ATT&CK T1218 | <https://attack.mitre.org/techniques/T1218/> | System Binary Proxy Execution（清单行列出的系统二进制代理执行上位技术语境） |
| LOLBAS：Msbuild | <https://github.com/LOLBAS-Project/LOLBAS/blob/master/yml/OSBinaries/Msbuild.yml> | 上游同名条目位置（本地归档副本见上方库内链接） |

### 许可与证据状态

本卡文字与随附 `msbuild_inline_check.py` 代码均为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。`.proj` 示例模板按 R-C2X-178 需求行的语法结构编写；MSBuild/.NET 相关类名、API 与命令行参数名称归其发布者（Microsoft）所有，本卡未复制或分发任何微软二进制文件或源码。库内 LOLBAS `Msbuild.yml` 按本地归档的 GPL-3.0 许可原文保留在库内，olafhartong 模块化 Sysmon 配置按其随附 MIT 许可发布，本卡仅链接原文件并引用少量字段说明。示例中的 `CskfLabTask`、`cskf-lab-msbuild-marker` 与默认 `cmd.exe /c echo` 标记命令均为隔离靶场无害测试值，不含真实域名、公网 IP、凭据、令牌或密钥。

证据状态：**文档核对**（静态编写并与库内归档 YAML/XML 配置交叉核对；未编译或运行 MSBuild、未运行本卡 Python 自检脚本、未采集实机 Sysmon/4688/ETW/AppLocker/WDAC 事件）。

