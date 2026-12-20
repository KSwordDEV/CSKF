# 限定 OU 清点实验域托管服务账户

```powershell
Import-Module ActiveDirectory -ErrorAction Stop
# 输入：隔离实验域和专用 OU；本例只看 OU 的直接子对象，不遍历全域。
$dc = 'dc01.lab.example.test'
$base = 'OU=ServiceAccounts,DC=lab,DC=example,DC=test'
$params = @{
    Server=$dc; SearchBase=$base; SearchScope='OneLevel'
    Filter='*'; ResultSetSize=100; ErrorAction='Stop'
}
# 只取默认属性；不使用 Properties *，不请求任何托管密码值。
Get-ADServiceAccount @params |
    Select-Object Name, SamAccountName, ObjectClass, Enabled, DistinguishedName
```

SamAccountName 的末尾 $ 是账户名的一部分；ObjectClass 用于区分 msDS-ManagedServiceAccount 与 msDS-GroupManagedServiceAccount。Enabled 表示目录账户状态，不证明某主机已安装该账户或有相应服务正在运行。ResultSetSize=100 是总返回上限，达到 100 条时需标为可能截断；分页大小与总数上限不同。OU 和实际默认 Managed Service Accounts 容器不一定相同，先确认部署位置。

服务运行身份另用 Win32_Service 的 StartName 核对。依据：[Get-ADServiceAccount — Description、SearchBase、SearchScope、Properties、ResultSetSize](https://learn.microsoft.com/en-us/powershell/module/activedirectory/get-adserviceaccount?view=windowsserver2025-ps)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Windows PowerShell 5.1、RSAT ActiveDirectory 模块及可读取实验 OU 的账户，指定固定实验 DC 与专用 OU。适用于 Windows Server 2016–2025 AD DS，不用于 AD LDS；依据为 Server 2025 模块参考。查询只读实验域基础属性，不获取秘密属性，也不读取、导出或分析凭据。

预期最多返回 100 个实验 OU 直接子层的 MSA/gMSA 标识对象。本次未执行查询。

相关阅读：

- [按服务名列出启动账户、映像配置与启动方式](../../Windows/服务管理/按服务名列出启动账户、映像配置与启动方式.md)
- [区分实验域组的直接成员与递归成员](区分实验域组的直接成员与递归成员.md)

## 本地参考原文

- PowerShell查询AD服务账号：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/PowerShell查询AD服务账号/原文.html`；许可未核实，未公开分发。
