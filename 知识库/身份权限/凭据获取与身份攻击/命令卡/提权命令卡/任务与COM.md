# 计划任务与 COM 提权线索（R-CRD-12）

- 适用系统与版本：Windows 10 Pro for Workstations 10.0.19045.7943（管理员高完整性会话）；accesschk 6.15。
- 前提：管理员可读 `C:\Windows\System32\Tasks` 与 SOFTWARE 注册表；只读检查，未创建或修改任务、未劫持 COM。
- 占位符：`<TASK_NAME>`、`<CLSID>`。
- 证据状态：靶场实测（`work/redteam/lab-20261234/raw/run_w4.txt`）。

## 计划任务清单与动作

```powershell
# 概览（CSV 行很长，先存文件）
schtasks /query /fo csv /nh > C:\temp\tasks.csv
# 单个任务的完整动作与运行账户（含隐藏任务需 /tn 精确名）
schtasks /query /tn "<TASK_NAME>" /xml
```

实测（`run_w4.txt:540-625`）：`schtasks /query /fo csv /nh` 共 256 个任务条目（`run_w4.txt:610`），包含 `\CampusNetworkAutoLogin`、`\Clash Verge (Admin)`、`\FRP-frpc`、`\MATLAB R2025b 启动加速器`、`\OneDrive Reporting Task-S-1-5-21-...-500` 等。动作明细样例（`run_w4.txt:611-625`）：
- `\CampusNetworkAutoLogin`：`python.exe args="D:\Software\Campus-Autologin\campus_autologin.py" --retry user=SYSTEM runlevel=Highest`
- `\FRP-frpc`：`frpc.exe -c ...frpc.toml user=SYSTEM runlevel=Highest`
- `\Clash Verge (Admin)`：`user=Administrator runlevel=Highest`
- `\MATLAB R2025b 启动加速器`：`user=SYSTEM runlevel=Highest`
- `\OneDrive Reporting Task-...-500`：`user=Administrator runlevel=Limited`

## 任务文件 ACL：看普通用户能否改写

```powershell
accesschk64.exe -accepteula -nobanner "C:\Windows\System32\Tasks"
# 或有针对性地看可疑任务文件
accesschk64.exe -accepteula -nobanner "C:\Windows\System32\Tasks\<TASK_NAME>"
```

实测（`run_w4.txt:627-714`）：多数任务文件为 `RW NT AUTHORITY\SYSTEM` + `RW BUILTIN\Administrators`；值得注意：
- `QuarkUpdaterUser` 对 `NT AUTHORITY\Authenticated Users`、`NETWORK SERVICE`、`LOCAL SERVICE` 有 `W`（`run_w4.txt:692-697`）——任意认证用户可写，是提权面；
- `Kaspersky_Upgrade_Launcher_{278ADC42-419D-4547-A6CA-5B74BE0AD901}` 为 `RW BUILTIN\Administrators` + `RW BUILTIN\Users`（`run_w4.txt:643-645`）；
- `OneDrive Per-Machine Standalone Update Task` 有 `R Everyone`（只读，非写，`run_w4.txt:674`）；
- `NvDriverUpdateCheckDaily_...` 有 `R BUILTIN\Users`（只读，`run_w4.txt:664-667`）。

## COM 对象 LocalServer32 抽样

```powershell
# 抽样查 CLSID 的 LocalServer32 指向，找非 System32 路径
Get-ChildItem 'HKLM:\SOFTWARE\Classes\CLSID' | Select-Object -First 5 | ForEach-Object {
  $v = (Get-ItemProperty ($_.PSPath + '\LocalServer32') -ErrorAction SilentlyContinue).'(default)'
  if ($v) { "$($_.PSChildName) -> $v" }
}
```

实测（`run_w4.txt:716-731`）：抽样仅取 5 个 CLSID（`clsid_sample_count=5`），`LocalServer32` 命中 `C:\Program Files\Microsoft Office\Root\Office16\GRAPH.EXE /automation`、`EXCEL.EXE /automation` 等（`run_w4.txt:724-731`）。本批未扫描 HKCU 的 CLSID 劫持路径，也没有发现异常。

## 失败输出与下一分支

- `schtasks /query /tn` 名带反斜杠开头（如 `\CampusNetworkAutoLogin`），`/tn` 要写精确的相对路径；任务较多时先导出全部 CSV 再筛。
- `schtasks /query /xml` 遇到隐藏任务需在 SYSTEM 下读；本机用管理员读到过 XML（前一批 `run2.txt:288-310`）。
- COM 抽样 5 个不足以判定有无劫持；若要完整检查，按 CLSID 枚举后过滤 HKCU 下与可写 `LocalServer32`，本批未做。
- 同样属于本地提权面：服务可写路径见 [服务与安装器.md](服务与安装器.md)，UAC 自动提升清单见 [UAC绕过.md](UAC绕过.md)。

## 对应检测观测

- 任务创建/修改：安全日志 4698、4657（任务注册表），`Microsoft-Windows-TaskScheduler/Operational` 的 106/200/201 事件。
- 任务目录 ACL 变更会降低门槛；`QuarkUpdaterUser` 这类 `Authenticated Users` 可写任务建议作为基线项拉清单比对。
- COM 注册表写入在 4657（若开启审核）或 Sysmon 12/13 事件可见；本批未产生此类事件。

## 相关

- 同一批次：[服务与安装器.md](服务与安装器.md)、[Windows令牌.md](Windows令牌.md)
- 检测规则：[持久化与启动链](../../../../检测响应/持久化与启动链/README.md)

## 来源与许可

- `schtasks`、`reg`（Windows 自带）；AccessChk 6.15（Sysinternals，Microsoft 许可）；项目自行补写。
- 原始输出在 `work/redteam/lab-20261234/raw/run_w4.txt`（本地，被 `.gitignore` 忽略）。
