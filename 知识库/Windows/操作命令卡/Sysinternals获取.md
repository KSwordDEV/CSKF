# Sysinternals 套件获取与校验（R-WTOOL-01）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045，PowerShell 5.1。
- 前提：能访问外网；解压到专用工具目录（示例 `<TOOL>`）。
- 占位符：`<TOOL>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run1b.txt:1-8`、`run4.txt:1-20`。

## 下载与解压

```powershell
# 下载官方套件压缩包（约 360 MB）
Invoke-WebRequest 'https://download.sysinternals.com/files/SysinternalsSuite.zip' -OutFile 'SysinternalsSuite.zip'
# 解压到工具目录
Expand-Archive 'SysinternalsSuite.zip' -DestinationPath <TOOL>
# 核对文件数量与体积
(Get-ChildItem <TOOL> -File).Count
```

实测压缩包 377,893,883 B，解压 167 个文件。

## 校验签名与版本

```powershell
# 只挑几个常用工具看签名与版本
Get-ChildItem <TOOL> -Include autorunsc64.exe,handle64.exe,accesschk64.exe,sigcheck64.exe,procmonc64.exe,procexp64.exe -Recurse |
  ForEach-Object {
    $sig = Get-AuthenticodeSignature $_.FullName
    [pscustomobject]@{ Name=$_.Name; Status=$sig.Status; Signer=$sig.SignerCertificate.Subject; Version=$_.VersionInfo.FileVersion }
  }
```

实测结论：各 EXE 的 `Status` 均为 `Valid`，签名者是 `Microsoft Corporation`。版本号见文首。

## 失败输出与下一分支

- `Invoke-WebRequest` 超时或被代理拦截 → 用浏览器下载，或 `curl.exe -L -o`；下载后核对大小再解压。
- 解压报文件被占用 → 先关闭正在运行的同名工具（尤其 `procmon64` 会常驻）。
- 版本信息里的 `FileVersion` 为空 → 用 `VersionInfo.ProductVersion` 或直接运行 `tool.exe /?` 看版本横幅。
- `Get-AuthenticodeSignature` 报 `NotSigned` → 不要运行；重新从官方地址下载。

## 对应检测观测

- 在主机上首次落地 Sysinternals 套件会在文件创建日志里留下大量 `.exe`、`.pdb`、`.chm` 文件；批量落地本身不是恶意信号，但要和来源、路径、签名一起判定。
- 后续卡片里的 `autorunsc`、`handle`、`accesschk` 等命令字串常出现在攻击者侧的工具箱，检测时可与进程创建日志关联（命令行 + 父进程）。

## 来源与许可

- Sysinternals Suite 官方页面与许可；本机实测输出 `work/redteam/lab-20261231/raw/run1b.txt`、`run4.txt`。
- 项目自行补写，许可 MIT。
