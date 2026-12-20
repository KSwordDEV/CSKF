# 用 AccessChk 复核指定实验账户的服务对象写权限

```powershell
# 输入：已按工具许可部署的 AccessChk 6.15；示例账户和服务名都需替换为实验对象。
# 首次使用先由操作者阅读并处理 EULA；命令不替用户自动接受许可。
$account = $env:COMPUTERNAME + '\LabUser'
# -c 将最后一个参数解释为服务名；-w 只显示写权限命中；-v 展开具体访问位。
& 'C:\LabTools\accesschk64.exe' -nobanner -c -w -v $account 'LabDemoSvc'
if ($LASTEXITCODE -ne 0) { throw '工具失败；检查服务是否存在、权限及 EULA 状态。' }
```

输出列出的是服务对象权限。出现 SERVICE_CHANGE_CONFIG 时，要核对是否属于批准的权限委派；它与 SERVICE_START、SERVICE_STOP 的含义不同。没有输出时应检查标准错误和退出码，不能直接判定没有风险。

命令不更改服务配置。服务可执行文件或脚本的 NTFS ACL 是另一项检查，应先确认绝对路径，再用 Get-Acl 单独读取。

依据：[AccessChk 6.15 — -c、-w、-v 与服务示例](https://learn.microsoft.com/en-us/sysinternals/downloads/accesschk)、[软件许可](https://learn.microsoft.com/en-us/sysinternals/license-terms)。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

使用 Windows PowerShell 5.1 或 Windows 上的 PowerShell 7.5。须按许可部署 AccessChk 6.15，并准备专用实验账户和服务；工具页面版本为 6.15，Windows 10/11 或 Server 实验环境仍须核对工具支持情况。

每次只检查一个账户和一个服务，不做全主机递归枚举。预期输出该账户对服务对象的具体写访问权限，也可能无命中或报错。本次未运行 AccessChk。

相关阅读：

- [按服务名列出启动账户、映像配置与启动方式](按服务名列出启动账户、映像配置与启动方式.md)
- [逐条查看目录 ACL 的所有者、继承与权限范围](../文件权限/逐条查看目录%20ACL%20的所有者、继承与权限范围.md)

## 本地参考原文

- [Sysinternals访问权限检查：全文](../../参考资料/引用原文/Sysinternals访问权限检查/原文正文.md)
- Sysinternals软件许可条款：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/Sysinternals软件许可条款/原文.html`；许可未核实，未公开分发。
