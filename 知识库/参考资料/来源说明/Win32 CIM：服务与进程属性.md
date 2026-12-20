# Win32 CIM：服务与进程属性

本条登记 Microsoft 的 Win32 CIM 服务与进程参考，入口为 https://learn.microsoft.com/en-us/windows/win32/cimwin32prov/win32-service 。参考范围为 desktop-src/CIMWin32Prov/win32-service.md、desktop-src/CIMWin32Prov/win32-process.md，尚未归档正文；不收 **/images/**、**/*.dll、**/*.exe，也不延伸至 SDK 二进制或第三方代码。

已核对公开文档仓库 LICENSE 为 CC-BY-4.0，归档、提取或改写须署名并标注修改。许可地址为 https://raw.githubusercontent.com/MicrosoftDocs/win32/docs/LICENSE 。

本批代码面向 Windows 10/11、Windows Server 2016+，使用 Windows PowerShell 5.1 或 PowerShell 7.5 的 CimCmdlets。DelayedAutoStart 自 Windows 10 / Server 2016 起支持。

