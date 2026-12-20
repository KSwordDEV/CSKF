# 查询单个 PID 的可执行路径并保留未知状态

```powershell
# 输入：实验中已知的十进制 PID；不要赋值给 PowerShell 自动变量 $PID。
$targetPid = [uint32]1234
$p = Get-CimInstance Win32_Process -Filter "ProcessId = $targetPid" -ErrorAction Stop
if ($null -eq $p) {
    [pscustomobject]@{ ProcessId=$targetPid; PathStatus='NotFoundAtQuery'; Image=$null }
} else {
    # 可执行路径可能因权限或进程类型为空；不能用 Name 或 CommandLine 猜出完整路径。
    $status = if ([string]::IsNullOrWhiteSpace($p.ExecutablePath)) { 'Unavailable' } else { 'Observed' }
    [pscustomobject]@{
        ProcessId=$p.ProcessId; CreationDate=$p.CreationDate; Name=$p.Name
        Image=$p.ExecutablePath; PathStatus=$status
        CollectedAtUtc=[DateTime]::UtcNow.ToString('o')
    }
}
```

PID 可能被复用，因此同时记录 ProcessId 和 CreationDate，以便确认这次观察对应哪个进程。NotFoundAtQuery 表示本次查询没有找到实例，Unavailable 表示实例存在但路径不可用；若 CIM 查询本身失败，ErrorAction Stop 会保留错误。

ExecutablePath 的官方权限限定包含 SeDebugPrivilege。即使提权，读取仍可能受进程保护等机制限制，不能因路径为空就认定存在隐藏行为。示例不获取父进程快照、不更改权限，也不终止进程。

依据：[Win32_Process — ExecutablePath、CreationDate、ProcessId](https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-process)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

适用于 Windows 10/11、Windows Server 2016+，使用 Windows PowerShell 5.1 或 Windows 上的 PowerShell 7.5，依赖 CimCmdlets。输入为单个已知实验 PID，不枚举父子关系。

预期返回已观察到路径、路径不可用、本次未找到三种状态之一；查询故障则明确报错。本次未执行查询。

相关阅读：

- [按服务名列出启动账户、映像配置与启动方式](../服务管理/按服务名列出启动账户、映像配置与启动方式.md)
- [用主机与 ProcessGuid 关联离线 Sysmon 进程及文件事件](../../检测响应/基础与实践/用主机与%20ProcessGuid%20关联离线%20Sysmon%20进程及文件事件.md)

## 本地参考原文

- [Windows进程WMI接口：全文](../../参考资料/引用原文/Windows进程WMI接口/原文.html)
