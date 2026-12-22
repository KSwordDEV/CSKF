# Sysinternals 套件获取与校验（R-WTOOL-01）

- 服务：Sysinternals 套件（Windows 主机诊断与取证工具集）获取 ｜ 端口：443/tcp（HTTPS 下载） ｜ 动作：下载官方套件压缩包、解压到工具目录并校验 Authenticode 签名与版本 ｜ 工具：`Invoke-WebRequest`、`Expand-Archive`、`Get-AuthenticodeSignature`、`Get-ChildItem`、`curl.exe` ｜ 适用系统与版本：Windows 10/11；PowerShell 5.1 / PowerShell 7；Sysinternals Suite 当前发布版 ｜ 前提：能访问外网；解压到专用工具目录（`<TOOL>`） ｜ 占位符：`<TOOL>` ｜ 证据状态：靶场实测

## 下载与解压

`Invoke-WebRequest 'https://download.sysinternals.com/files/SysinternalsSuite.zip' -OutFile 'SysinternalsSuite.zip'`
条件：可访问外网且未被代理拦截时使用，下载官方套件压缩包到当前目录。
作用：`-OutFile` 指定保存文件名；压缩包体积随官方发布变化，下载后核对大小再解压。
`curl.exe -L -o SysinternalsSuite.zip https://download.sysinternals.com/files/SysinternalsSuite.zip`
条件：`Invoke-WebRequest` 超时或被代理拦截时的替代下载方式。
作用：`-L` 跟随重定向，`-o` 指定输出文件。
`Expand-Archive 'SysinternalsSuite.zip' -DestinationPath <TOOL>`
条件：压缩包完整下载后使用；同名文件被占用时会失败。
作用：`-DestinationPath` 指定解压目录，解出可执行文件、帮助与调试符号等。
`(Get-ChildItem <TOOL> -File).Count`
条件：解压后核对落盘文件数量是否与压缩包内容相符。
作用：统计目录内文件个数；数量随套件版本变化，只作完整性粗检。

## 校验签名与版本

`Get-ChildItem <TOOL> -Include autorunsc64.exe,handle64.exe,accesschk64.exe,sigcheck64.exe,procmonc64.exe,procexp64.exe -Recurse | ForEach-Object { $sig = Get-AuthenticodeSignature $_.FullName; [pscustomobject]@{ Name=$_.Name; Status=$sig.Status; Signer=$sig.SignerCertificate.Subject; Version=$_.VersionInfo.FileVersion } }`
条件：只需要核对几个常用工具的签名与版本时使用；先完成解压。
作用：`-Include` 只挑指定文件名，`-Recurse` 递归子目录，`Get-AuthenticodeSignature` 取签名状态与签名者，`[pscustomobject]` 汇总为 `Name`/`Status`/`Signer`/`Version` 表格。

## 预期输出与失败分支

- 下载成功时 `Invoke-WebRequest`/`curl.exe` rc=0；解压后 `<TOOL>` 下出现 `autorunsc64.exe`、`handle64.exe`、`accesschk64.exe`、`sigcheck64.exe`、`procmonc64.exe`、`procexp64.exe` 等文件。
- 签名校验每行含 `Name`、`Status`、`Signer`、`Version`；正常 EXE 的 `Status` 为 `Valid`，`Signer` 为 `CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US`；`Version` 应与各工具卡“核对版本”一致。
- `Invoke-WebRequest` 超时或被代理拦截 → 改用 `curl.exe -L -o` 或浏览器下载，下载后核对大小再解压。
- 解压报文件被占用 → 先关闭正在运行的同名工具（尤其 `procmon64` 会常驻）。
- `VersionInfo.FileVersion` 为空 → 改用 `VersionInfo.ProductVersion`，或运行 `tool.exe /?` 看版本横幅。
- `Get-AuthenticodeSignature` 报 `NotSigned` 或 `Status` 非 `Valid` → 不要运行，重新从官方地址下载。

## 对应检测观测

- 主机上首次落地 Sysinternals 套件会在文件创建日志里留下大量 `.exe`、`.pdb`、`.chm` 文件；批量落地本身不是恶意信号，要和来源、路径、签名一起判定。
- 后续卡片里的 `autorunsc`、`handle`、`accesschk` 等命令字串常出现在攻击者侧工具箱，检测时可与进程创建日志关联（命令行 + 父进程）。

## 来源与许可

- Sysinternals Suite 官方页面与许可条款；`Get-AuthenticodeSignature` 为 PowerShell 内置命令。
- 项目自行补写，许可 MIT。
