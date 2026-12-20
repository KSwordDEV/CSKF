# 整改前保存单层实验目录 DACL 并写清恢复基准

```powershell
# 输入：C:\Lab\AclDemo 已存在，C:\Lab\Evidence 已存在且当前账户可写。
# 从共同父目录操作，让 ACL 文件中的相对路径 AclDemo 与恢复根 C:\Lab 对齐。
Push-Location -LiteralPath 'C:\Lab'
try {
    # /save 写 DACL 文件；此例不加 /T，仅保存 AclDemo 自身。使用新的证据文件名。
    & icacls.exe '.\AclDemo' /save 'C:\Lab\Evidence\AclDemo-before.dacl'
    if ($LASTEXITCODE -ne 0) { throw 'DACL 保存失败，停止后续整改。' }
    # /verify 检查 ACE 顺序及 ACL 长度一致性；它不判断授权是否符合业务要求。
    & icacls.exe '.\AclDemo' /verify
    if ($LASTEXITCODE -ne 0) { throw 'DACL 结构校验失败，需要复核。' }
} finally { Pop-Location }
# 需要回滚时才单独执行下一行；会修改目录 DACL，此处保留注释不执行。
# & icacls.exe 'C:\Lab' /restore 'C:\Lab\Evidence\AclDemo-before.dacl'
```

输出会列出成功和失败数量，还须单独检查原生命令的退出码。/save 只保存 DACL，不是所有者、SACL 或完整性级别的完整备份；恢复时原对象必须仍存在。示例没有使用 /C，部分失败时不能认定整个权限基线已保存。命令只写一个 DACL 证据文件，不自动回滚。

依据：[icacls — /save、/restore、/verify、Examples](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/icacls)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

适用于 Windows 10/11、Windows Server 2016+，使用 Windows PowerShell 5.1 或 Windows 上的 PowerShell 7.5，依赖 icacls.exe。C:\Lab\AclDemo 实验目录和证据目录须事先存在。

预期生成单目录 DACL 文件并检查 ACL 结构。保存操作会写文件；只有明确取消恢复行的注释并执行，才会修改目录权限。本次未执行，恢复命令也仅供后续需要时使用。

相关阅读：

- [逐条查看目录 ACL 的所有者、继承与权限范围](逐条查看目录%20ACL%20的所有者、继承与权限范围.md)
- [在 Sandbox 移除专用实验组的显式目录授权](在%20Sandbox%20移除专用实验组的显式目录授权.md)

## 本地参考原文

- [Windows文件访问控制命令：全文](../../参考资料/引用原文/Windows文件访问控制命令/原文.html)
