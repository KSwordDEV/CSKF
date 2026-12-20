# 逐条查看目录 ACL 的所有者、继承与权限范围

```powershell
# 输入：已有实验目录；LiteralPath 保留名称中的方括号等字符，不把它们当通配符。
$target = 'C:\Lab\App[Demo]'
$acl = Get-Acl -LiteralPath $target -ErrorAction Stop
# AreAccessRulesProtected=True 表示 DACL 已禁止从父目录继续继承。
[pscustomobject]@{ Path=$target; Owner=$acl.Owner; InheritanceBlocked=$acl.AreAccessRulesProtected }
# 每行对应一个 ACE；保留 Deny/Allow 及继承范围，避免只看用户名和权限文本。
$acl.Access | Select-Object IdentityReference, AccessControlType, FileSystemRights,
    IsInherited, InheritanceFlags, PropagationFlags
```

Owner 表示安全描述符所有者，IsInherited 表示该 ACE 是否继承而来。InheritanceFlags 指明是否传播到子文件、子目录，PropagationFlags 则进一步限制传播方式。输出是对象，需要时可显式导出；路径不存在或访问被拒绝时，查询会停止。

这份列表没有计算用户组嵌套、令牌和共享权限叠加后的最终访问。命令只读，也不请求 SACL。

依据：[Get-Acl — LiteralPath、Notes](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/get-acl?view=powershell-7.5)。本卡为原创注释示例。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Windows PowerShell 5.1 或 Windows 上的 PowerShell 7.5，依赖 Microsoft.PowerShell.Security，并要求目标目录的 READ_CONTROL 权限。适用于 Windows 10/11、Windows Server 2016+，输入为单个已有 NTFS 实验目录，不递归读取子项。

预期先返回目录、所有者和继承开关，再逐条返回 ACE。本次未执行命令。

相关阅读：

- [整改前保存单层实验目录 DACL 并写清恢复基准](整改前保存单层实验目录%20DACL%20并写清恢复基准.md)
- [在 Sandbox 移除专用实验组的显式目录授权](在%20Sandbox%20移除专用实验组的显式目录授权.md)

## 本地参考原文

- [PowerShell查询访问控制表：全文](../../参考资料/引用原文/PowerShell查询访问控制表/原文正文.md)
