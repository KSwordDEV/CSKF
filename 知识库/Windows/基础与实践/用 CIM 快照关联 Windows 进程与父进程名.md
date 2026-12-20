# 用 CIM 快照关联 Windows 进程与父进程名

```powershell
# 一次获取本机进程；权限不足时 ExecutablePath 等属性可能为空。
$rows = @(Get-CimInstance -ClassName Win32_Process)
$byId = @{}
foreach ($p in $rows) { $byId[[uint32]$p.ProcessId] = $p }
$rows | ForEach-Object {
    $parent = $byId[[uint32]$_.ParentProcessId]
    [pscustomobject]@{
        ProcessId = $_.ProcessId
        ParentProcessId = $_.ParentProcessId
        ParentName = $parent.Name
        Name = $_.Name
        CreationDate = $_.CreationDate
        ExecutablePath = $_.ExecutablePath
    }
}
```

命令把 CIM 返回的当前进程列表整理成 PowerShell 对象。父进程已经退出时，ParentName 为空；父 PID 被复用时，也可能错误关联到后来出现的进程。要确认创建关系，应结合 4688 事件、进程创建时间，并保留快照采集时间。

官方依据：[Win32_Process — CreationDate、ParentProcessId、ExecutablePath](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-process)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Windows PowerShell 5.1 或 Windows 上的 PowerShell 7.x，需要 CimCmdlets 和本机 CIM 访问权限。输入为 Win32_Process 当前快照，只读本机 CIM。

预期输出进程及同次快照中可关联的父进程名，PID 复用仍须通过事件核对。本次未采集进程。

## 本地参考原文

- [Windows进程WMI接口：全文](../../参考资料/引用原文/Windows进程WMI接口/原文.html)
