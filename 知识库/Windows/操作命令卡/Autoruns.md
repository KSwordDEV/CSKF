# Autoruns 检查（R-WTOOL-02）

- 服务：Windows 启动项与自启动配置（Autoruns 集合） ｜ 端口：— ｜ 动作：导出全部自启动项并按类别、启用状态统计与筛选 ｜ 工具：`autorunsc64.exe`、`Import-Csv` ｜ 适用系统与版本：Windows 10/11；Autoruns v14.x（核对 v14.31） ｜ 前提：管理员会话可见更多系统级项，非管理员也能导出用户级项；首次运行需接受 EULA ｜ 占位符：`<TOOL>`、`<OUT>` ｜ 证据状态：靶场实测

## 导出全部启动项

`& <TOOL>\autorunsc64.exe -accepteula -nobanner -a -c -o <OUT>\autoruns.csv`
条件：在管理员会话下导出全部类别的自启动项；`<TOOL>` 为 Sysinternals 解压目录，`<OUT>` 需可写。
作用：`-accepteula` 首次接受协议，`-nobanner` 去横幅，`-a` 导出全部类别，`-c` 输出 CSV，`-o` 指定输出文件。

## 读结果：类别与启用状态

`$rows = Import-Csv <OUT>\autoruns.csv`
条件：在当前 PowerShell 会话中加载上一步导出的 CSV，供后续统计复用。
作用：`Import-Csv` 把带表头的 CSV 读成对象集合，属性名取自首行表头（如 `Category`、`Enabled`、`Entry`、`Image Path`）。
`$rows | Group-Object Category | Sort-Object Count -Descending | Select-Object Name,Count`
条件：`$rows` 已加载，用于按类别计数并按数量降序排列。
作用：`Group-Object` 按 `Category` 分组并给出每组 `Count`，`Sort-Object -Descending` 按数量降序，`Select-Object` 只保留类别名与数量。
`$rows | Where-Object { $_.Category -eq 'Logon' -and $_.Enabled -eq 'enabled' } | Select-Object -First 15 Entry,'Image Path'`
条件：只看启用状态的 Logon 类项时使用。
作用：`Where-Object` 同时过滤 `Category` 与 `Enabled`，`Select-Object -First 15` 只取前 15 条并只显示 `Entry` 与 `Image Path` 两列。

## 判读要点

- 优先看 `Company` 为空、路径在用户 `AppData`、`Temp` 或带解压/脚本解释器迹象的项。
- `Winsock Providers`、`Print Monitors`、`Known DLLs` 属于较少变动的类别，新增项值得复核。
- 不要把列全部是 Microsoft 的项当作异常；`Time` 列是文件时间，不是安装时间。
- 类别与启用状态的分布可作主机间横向比较的基线，具体条数随已装软件与服务变化。

## 预期输出与失败分支

- 导出成功时 rc=0，CSV 表头固定为 `Time,Entry Location,Entry,Enabled,Category,Profile,Description,Company,Image Path,Version,Launch String`。
- `Category` 常见取值：`Drivers`、`Services`、`Codecs`、`Explorer`、`Scheduled Tasks`、`Winlogon`、`Known DLLs`、`Logon`、`Winsock Providers`、`Office`、`Print Monitors`、`Internet Explorer`；`Enabled` 取 `enabled` 或 `disabled`。
- 统计结果中数量最多的通常是驱动、服务、编解码器与资源管理器扩展；`Logon` 类常见 `rdpclip`（`Terminal Server\Wds\rdpwd\StartupPrograms`）、`SecurityHealth`、安全软件与输入法组件等合法项，要看路径与签名而不是看名字。
- `autorunsc64 -?` 的帮助写到标准错误，PowerShell 直接捕获为空（需 `2>&1` 或重定向 stderr）→ 把 stderr 合并到输出后再读。
- 导出为空或条目明显偏少 → 用管理员会话重跑，并确认 `-o` 指向的目录可写、磁盘有空间。
- 想把 CSV 转成可读列表 → `Import-Csv` 后 `Format-Table -Wrap`，不要手工用 `Select-String` 截断长行。

## 对应检测观测

- 启动项变更在注册表审计或 Sysmon Registry 事件里可见（`CurrentVersion\Run`、`Winlogon`、`Services` 等路径）。
- 计划任务项变化对应 4698/4702 或 Security 日志；结合 [schtasks.md](schtasks.md) 的 XML 字段一起看。

## 来源与许可

- Autoruns 官方文档与 `autorunsc64 /?` 帮助（`-accepteula`、`-a`、`-c`、`-nobanner` 等参数语义）。
- 项目自行补写，许可 MIT。
