# Lolbins 执行链（R-EVA-15）

- 服务：Windows 签名二进制代理执行与系统工具查询分支的本地核对 ｜ 端口：不适用（本机进程与标准工具） ｜ 动作：调用 certutil、mshta、rundll32、regsvr32、wmic、msbuild 与 installutil 的帮助/查询/无害入口，记录输出、退出码与命令行 ｜ 工具：Windows 10 内置工具、.NET Framework InstallUtil、MSBuild、PowerShell Start-Process ｜ 适用系统与版本：Windows 10 Pro 19045；MSBuild 17.14.51、InstallUtil 4.8.9221、PowerShell 5.1 ｜ 前提：只执行帮助、查询或自动关闭的无害分支；不加载未知 DLL、不抓取远程 HTA、不修改系统配置；结束后确认无残留进程 ｜ 占位符：`<FILE>`、`<MSHTA_SCRIPT>`、`<FUNCTION>`、`<DLL_NAME>`、`<INSTALLUTIL>` ｜ 证据状态：靶场实测

## 系统工具无害分支

`certutil -hashfile "<FILE>" SHA256`
条件：需要核对 certutil 作为文件哈希工具的合法用法时使用；`<FILE>` 为隔离目录内的自有测试文件，不使用敏感文件或系统目录。
作用：本机输出 SHA-256 一行与文件路径；certutil 同时具备编码、解码、URL 缓存等子命令，检测时应看完整子命令与参数，而不是只看进程名。
`$p = Start-Process mshta.exe -ArgumentList "<MSHTA_SCRIPT>" -PassThru -WindowStyle Hidden; if (-not $p.WaitForExit(6000)) { $p.Kill() }; $p.ExitCode`
条件：需要在隔离、非交互桌面验证 mshta 启动后可自动关闭的最短脚本分支时使用；`<MSHTA_SCRIPT>` 为无害表达式（例如立即关闭窗口的脚本），不加载远程或未知 HTA。
作用：本机以 `javascript:close()` 作为测试表达式时进程在超时前退出，退出码为 0；mshta 的窗口、脚本引擎与 ActiveX 依赖桌面会话，真实环境可能因策略或交互而阻塞，不能把一次成功退出当作恶意执行成功。
`rundll32.exe advapi32.dll,<FUNCTION>`
条件：需要验证 rundll32 调用标准 DLL 中无害入口的退出行为时使用；`<FUNCTION>` 选择本机无界面、无副作用的测试入口（例如资源/空闲任务类入口），不指向未知 DLL 或恶意导出。
作用：本机调用 `advapi32.dll,ProcessIdleTasks` 在 5 秒内返回退出码 0；rundll32 的很多其他入口会打开 GUI 或改变系统状态，测试前应查入口说明，避免锁屏、关机或修改配置。
`regsvr32.exe /s /n /i:1 "<DLL_NAME>"`
条件：需要验证注册/反注册 DLL 的静默错误分支与退出码时使用；`<DLL_NAME>` 使用隔离目录中的测试路径或不存在的占位模块，开启 `/s` 抑制弹窗。
作用：本机对不存在的模块返回退出码 3 且无弹窗；真实恶意用法常结合 `/s /n /u /i:` 后接远程地址等参数，但本卡只验证错误分支，不加载远程脚本或执行未知 DLL。
`wmic os get Caption /value`
条件：需要核对旧版 WMI 命令行是否仍在当前 Windows 10 版本可用时使用；只做只读系统信息查询，不修改 WMI 订阅或配置。
作用：本机返回 `Caption=Microsoft Windows 10 专业工作站版`；`wmic` 在较新 Windows 版本中已弃用或被移除，检测与响应不能假设每台主机都保留该工具。
`msbuild -version`
条件：需要确认本机是否安装 MSBuild 及其版本、以便后续静态评估构建宿主时使用；只运行版本查询，不编译或执行项目文件。
作用：本机返回 .NET Framework MSBuild 17.14.51 版本行；没有 Visual Studio Build Tools 的主机可能找不到 `msbuild`，MSBuild 的工程文件与目标任务会改变行为。
`& "<INSTALLUTIL>" /?`
条件：需要确认 .NET Framework InstallUtil 路径和帮助输出时使用；`<INSTALLUTIL>` 指向本机框架目录中的 InstallUtil.exe，只查看帮助，不安装服务或执行程序集。
作用：本机输出 .NET Framework 安装实用工具版本与帮助；实际安装/卸载分支会执行程序集中的安装器，必须只在自建测试程序集和授权环境中验证。

## 预期输出与失败分支

- 本机实测覆盖：`certutil -hashfile` 输出 SHA-256；`Start-Process mshta` 使用立即关闭的无害表达式返回退出码 0；`rundll32 advapi32.dll,ProcessIdleTasks` 返回 0；`regsvr32 /s /n /i:1` 对不存在模块返回 3；`wmic os get Caption /value` 返回系统名称；`msbuild -version` 返回版本行；`InstallUtil /?` 输出帮助。
- 常见失败包括：工具不在 PATH 或当前系统版本已移除（如新版 Windows 的 `wmic`）；`mshta` 在非交互或受限桌面会话中阻塞/超时；`regsvr32` 对 32/64 位 DLL 或权限不足报不同错误；`msbuild` 未安装；`InstallUtil` 路径随 .NET Framework 版本变化；引号或参数分隔错误导致工具只显示帮助。
- 只执行查询、帮助和无害入口；加载未知 DLL、远程 HTA、恶意 MSBuild 项目或未审查的程序集可能造成真实代码执行，不属于本卡测试范围。

## 对应检测观测

- 进程侧重点看父子链与完整命令行：办公程序/浏览器/脚本宿主启动 `certutil.exe`、`mshta.exe`、`rundll32.exe`、`regsvr32.exe`、`msbuild.exe`、`InstallUtil.exe`、`wmic.exe` 的参数、目标路径与退出码。
- Windows 安全日志 4688（需启用命令行审计）、PowerShell ScriptBlock/模块日志、AppLocker/WDAC、Sysmon 进程创建与网络连接都可作为观测点；日志字段和是否可用以实际采集策略为准。
- 网络侧关注这些进程发起的外联、下载或 UNC/HTTP 目标；本机测试未产生外联，不以本机输出断言生产环境检测覆盖。

## 来源与许可

- 项目自行补写，MIT 许可；在 Windows 10 Pro 19045 隔离环境使用 Windows 内置 CERTUTIL/MSHTA/RUNDLL32/REGSVR32/WMIC、MSBuild 17.14.51 与 .NET Framework 4.8 InstallUtil 完成本地验证。
- 工具行为参考 Microsoft 公开文档与各工具帮助输出；MSBuild、InstallUtil 与 Windows 组件按各自许可使用。
- 卡片不包含真实远程地址、真实 DLL、真实凭据或测试夹具字面值；文件路径、表达式、入口名与模块名均以占位符表示。
