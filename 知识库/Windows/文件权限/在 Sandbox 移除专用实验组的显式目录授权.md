# 在 Sandbox 移除专用实验组的显式目录授权

隔离实验机须已有专用本地组 LabWriters 和目录 C:\Lab\AclDemo，且已确认该组的全部显式 Allow ACE 都是本次实验误配。操作前先[保存原 DACL](整改前保存单层实验目录%20DACL%20并写清恢复基准.md)，操作者须有修改 DACL 的权限。目录不能用于生产任务、系统文件或真实服务。

```powershell
$target = 'C:\Lab\AclDemo'
# 使用本机名称限定组，避免误选同名域组；这是专用实验组，不使用 Everyone。
$group = $env:COMPUTERNAME + '\LabWriters'
# 先列出显式 Allow ACE，人工核对本次将删除的对象、权限和对子项的继承范围。
(Get-Acl -LiteralPath $target).Access | Where-Object {
    $_.IdentityReference.Value -eq $group -and -not $_.IsInherited -and
    $_.AccessControlType -eq 'Allow'
} | Select-Object IdentityReference, FileSystemRights, IsInherited, InheritanceFlags, PropagationFlags
# /remove:g 删除该主体在本对象上的显式授予；不使用 /T 显式遍历子项。
# 若删除的 ACE 可继承，允许继承的子对象权限仍可能随父目录更新。
& icacls.exe $target /remove:g $group
if ($LASTEXITCODE -ne 0) { throw '移除授权失败，检查当前 DACL 后再继续。' }
# 返回全部 ACE，核对其他主体仍在，并确认没有从父目录继承同等权限。
(Get-Acl -LiteralPath $target).Access | Select-Object IdentityReference, FileSystemRights, IsInherited
```

/remove:g 删除的是该组在所选对象上的全部显式 Allow 权限，并非只去掉 Modify 中的某一位。继承权限须到实际来源父目录检查，通过其他组获得的权限也可能仍在。恢复时使用事先保存的 DACL，不要用 /reset 猜测原权限。

依据：[icacls — /remove、/reset 与 Remarks](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/icacls)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

适用于 Windows 10/11、Windows Server 2016+，使用 Windows PowerShell 5.1 或 Windows 上的 PowerShell 7.5 和 icacls.exe。输入限于实验专用目录及其错误显式授权，并须具备上述专用组和 DACL 恢复文件。

命令会修改实验目录的 DACL。虽然没有用 /T 显式遍历子项，删除可继承 ACE 仍可能更新允许继承的子对象权限；不会启动服务或任务。预期实验组的显式 Allow 被移除，是否仍可写还要核对继承权限和组成员关系。本次未执行实验。

相关阅读：

- [整改前保存单层实验目录 DACL 并写清恢复基准](整改前保存单层实验目录%20DACL%20并写清恢复基准.md)
- [逐条查看目录 ACL 的所有者、继承与权限范围](逐条查看目录%20ACL%20的所有者、继承与权限范围.md)

## 本地参考原文

- [Windows文件访问控制命令：全文](../../参考资料/引用原文/Windows文件访问控制命令/原文.html)
