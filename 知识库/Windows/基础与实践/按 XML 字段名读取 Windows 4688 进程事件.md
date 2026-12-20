# 按 XML 字段名读取 Windows 4688 进程事件

在 Windows 10/11 或 Server 2016+ 上，先确认已启用 Audit Process Creation，且账户有权读取 Security 日志。要取得命令行，还须启用 Include command line in process creation events；该策略默认未配置时，CommandLine 通常为空。

```powershell
# 服务端先按日志名、事件号和一小时时间窗筛选，减少回传记录。
$filter = @{LogName='Security'; Id=4688; StartTime=(Get-Date).AddHours(-1)}
Get-WinEvent -FilterHashtable $filter -MaxEvents 100 | ForEach-Object {
    [xml]$xml = $_.ToXml()
    $fields = @{}
    # XML 中的 Name 是稳定映射键；不要依赖 Data 元素排列位置。
    foreach ($item in $xml.Event.EventData.Data) {
        $fields[$item.GetAttribute('Name')] = $item.InnerText
    }
    [pscustomobject]@{
        TimeUtc = $_.TimeCreated.ToUniversalTime().ToString('o')
        RecordId = $_.RecordId
        Image = $fields['NewProcessName']
        ParentPidHex = $fields['ProcessId']
        CommandLine = $fields['CommandLine']
    }
}
```

ProcessId 是创建者进程 ID，原始值为十六进制；NewProcessId 才是新进程 ID。无匹配事件时 Get-WinEvent 会报告查询未找到事件。

官方依据：[4688 字段与命令行审计前提](https://learn.microsoft.com/en-us/windows/security/threat-protection/auditing/event-4688)、[Get-WinEvent FilterHashtable](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.diagnostics/get-winevent?view=powershell-7.5)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

命令使用 Windows PowerShell 5.1 或 Windows 上的 PowerShell 7.x，只读查询本机过去一小时的 Security 日志，最多读取 100 条匹配事件。

预期按 XML 字段名返回进程事件对象。没有启用命令行采集策略时，CommandLine 可能为空。本次未读取真实事件。

## 本地参考原文

- PowerShell75查询Windows事件：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PowerShell75查询Windows事件/原文.html`；许可未核实，未公开分发。
- Windows进程创建审计事件：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Windows进程创建审计事件/原文.html`；许可未核实，未公开分发。
