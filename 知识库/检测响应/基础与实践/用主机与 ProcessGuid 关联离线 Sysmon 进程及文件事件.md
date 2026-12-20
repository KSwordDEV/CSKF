# 用主机与 ProcessGuid 关联离线 Sysmon 进程及文件事件

输入为人工脱敏的 JSONL：每行包含 Computer、EventID、UtcTime、ProcessGuid、Image，以及按事件可选的 TargetFilename、DestinationIp、DestinationPort。字段名需由导出步骤显式归一化。脚本直接处理这些记录，不读取 EVTX 或解析 XML。

```powershell
# 输入限定为小型离线实验数据，整批载入内存；不读取本机 Sysmon 或 Security 日志。
$rows = @(Get-Content -LiteralPath '.\sysmon-lab.jsonl' -Encoding UTF8 | ForEach-Object {
    if (-not [string]::IsNullOrWhiteSpace($_)) { $_ | ConvertFrom-Json -ErrorAction Stop }
})
# Computer 避免混淆不同主机；ProcessGuid 避免只凭可复用的 PID 合并进程。
$computer = 'LAB-WS01'; $guid = '{11111111-2222-3333-4444-555555555555}'
$rows | Where-Object {
    $_.Computer -eq $computer -and $_.ProcessGuid -eq $guid -and
    [int]$_.EventID -in 1,3,11
} | Sort-Object { [DateTimeOffset]::Parse($_.UtcTime) } |
    Select-Object Computer, UtcTime, EventID, ProcessGuid, Image,
        TargetFilename, DestinationIp, DestinationPort
```

事件 1 是进程创建，3 是网络连接，11 是文件创建或覆盖。UtcTime 输入须为明确 UTC 的可解析时间，例如 2026-12-20T10:00:00Z。相同 ProcessGuid 的关联只说明同一进程的遥测关系，无法单凭关联确定恶意性或因果影响。事件 3 默认不启用；采样、过滤、日志缺失都会让链条不完整。

依据：[Sysmon — Event ID 1、3、11；Process GUID](https://learn.microsoft.com/en-us/sysinternals/downloads/sysmon)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

脚本使用 Windows PowerShell 5.1 / PowerShell 7.5，读取人工导出、归一化并脱敏的离线 Sysmon JSONL，建议不超过 10 MB。需指定明确的 Computer 和 ProcessGuid。源 Sysmon 版本须支持事件 1/3/11；当前官方页支持 Windows 11+、Server 2019+。

预期输出单主机、单 ProcessGuid 的时间序列。本次未执行日志查询或处理数据。

相关阅读：

- [为实验目录与实验程序限定 Sysmon 采集条件](为实验目录与实验程序限定%20Sysmon%20采集条件.md)
- [查询单个 PID 的可执行路径并保留未知状态](../../Windows/基础与实践/查询单个%20PID%20的可执行路径并保留未知状态.md)

## 本地参考原文

- [SysinternalsSysmon说明：全文](../../参考资料/引用原文/SysinternalsSysmon说明/原文.html)
