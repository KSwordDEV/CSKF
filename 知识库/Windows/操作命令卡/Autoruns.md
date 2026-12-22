# Autoruns 检查（R-WTOOL-02）

- 适用系统与版本：Windows 10/11；实测 Windows 10 专业工作站版 10.0.19045，Autoruns v14.31。
- 前提：以管理员身份运行可看到更多系统级项；非管理员也能导出用户级项。
- 占位符：`<TOOL>`、`<OUT>`。
- 证据状态：靶场实测（宿主机 Windows 10 专业工作站版 19045；`work/redteam/lab-20261231/raw/run1b.txt` 等）。 `run1b.txt:1-30`、`run3.txt:184-196`。

## 导出全部启动项

```powershell
# -accepteula 首次接受协议；-a 全部类别；-c 输出 CSV；-nobanner 去横幅
& <TOOL>\autorunsc64.exe -accepteula -nobanner -a -c -o <OUT>\autoruns.csv
```

实测（`run1b.txt:9-30`）：CSV 1734 行 / 474,630 B；表头 `Time,Entry Location,Entry,Enabled,Category,Profile,Description,Company,Image Path,Version,Launch String`。

## 读结果：类别与启用状态

实测类别计数（`run1b.txt:12-13`）：`Drivers=463; Services=342; Codecs=199; Explorer=189; Scheduled Tasks=181; Winlogon=77; Known DLLs=65; Logon=51; Winsock Providers=50; Office=40`（Print Monitors 12，Internet Explorer 14）。`enabled` 值里 `enabled=1572`、`disabled=60`。

```powershell
# 快速统计（把 CSV 当普通对象读）
$rows = Import-Csv <OUT>\autoruns.csv
$rows | Group-Object Category | Sort-Object Count -Descending | Select-Object Name,Count
# 只看启用的 Logon 项
$rows | Where-Object { $_.Category -eq 'Logon' -and $_.Enabled -eq 'enabled' } | Select-Object -First 15 Entry,ImagePath
```

实测前几条 Logon 项（`run1b.txt:16-29`）：`rdpclip`（HKLM\...\Terminal Server\Wds\rdpwd\StartupPrograms）、`Everything`、`PDF24`、`SecurityHealth`、`explorer.exe`、`cmd.exe`（SafeBoot AlternateShell）、`userinit.exe`、`SystemPropertiesPerformance.exe /pagefile`、多条 Active Setup。

## 判读要点

- 优先看 `Company` 为空、路径在用户名下 `AppData`、`Temp` 或有解压/脚本解释器迹象的项。
- `Winsock Providers`、`Print Monitors`、`Known DLLs` 是较少变动的类别，新增项值得复核。
- **不要**把列全部都是 Microsoft 的项当作异常；`Time` 列是文件时间，不是安装时间。

## 失败输出与下一分支

- 直接运行 `autorunsc64 -?` 把帮助写到标准错误，PowerShell 捕获为空（`run1b.txt:1-8`）→ 把 stderr 重定向到文件再看。
- 导出为空或行数远少于预期 → 用管理员会话重跑，并确认没有 `-o` 路径权限问题。
- 想把 CSV 转成可读列表 → `Import-Csv` 后 `Format-Table -Wrap`，不要手工用 `Select-String` 截断长行。

## 对应检测观测

- 启动项变更在注册表审计或 Sysmon Registry 事件里可见（`CurrentVersion\Run`、`Winlogon`、`Services` 等路径）。
- 计划任务项变化对应 4698/4702 或 Security 日志；结合 `schtasks` 的 XML 字段一起看。

## 来源与许可

- Autoruns 官方文档（`-accepteula`、`-a`、`-c`）；本机实测 `run1b.txt`。
- 项目自行补写，许可 MIT。
