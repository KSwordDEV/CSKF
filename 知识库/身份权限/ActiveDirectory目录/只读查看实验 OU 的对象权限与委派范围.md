# 只读查看实验 OU 的对象权限与委派范围

```powershell
# 输入：专用实验 OU 的完整 DN；显式绑定实验 DC，避免查询到默认生产域。
$object = '\\dc01.lab.example.test\OU=AppLab,DC=lab,DC=example,DC=test'
# 不加附加参数时 Dsacls 只显示对象 ACL；此处不读取审计信息。
# 禁止在此查询行顺手加 /G、/D、/R、/N、/S 或 /T，它们涉及权限更改。
& dsacls.exe $object
if ($LASTEXITCODE -ne 0) { throw '对象 ACL 查询失败；核对实验 DC、DN 和读取权限。' }
```

输出是本地化权限文本。记录主体、Allow/Deny、继承及 Applies to/属性限制，别只摘取一个权限缩写。RC 表示读安全信息，WD 表示修改 DACL，WO 表示更改所有者，CC/DC 表示创建/删除子对象，RP/WP 表示读取/写入属性；CC/DC、RP/WP 后若限定对象类型或属性，不能扩写为对全部对象或属性生效。某个 ACE 出现并不等同于当前用户最终可执行操作，还需结合组成员和其他 ACE。

依据是历史官方文档：[Dsacls — Syntax、Parameters、PermissionStatement](https://learn.microsoft.com/en-us/previous-versions/windows/it-pro/windows-server-2012-r2-and-2012/cc771151(v=ws.11))，页面适用列表至 Server 2012。现代实验机先核对 dsacls /? 与组件可用性；本卡未做跨版本实测。

## 出处与适用条件

发布者：本项目。许可：MIT。

[来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)

在 Windows PowerShell 5.1 中指定固定实验 DC 和单个 OU DN。先确认目标机有 AD DS / RSAT 提供的 dsacls.exe，账户可读取该目录对象，并按历史文档使用提升终端。上游文档列出 Windows Server 2003/2008/2012、Windows 8；现代版本需复核本机帮助。命令只查询实验域，不申请变更、不读取秘密属性。

预期显示一个实验 OU 的 ACE。本次未联系域控制器，未更改目录权限。

相关阅读：

- [区分实验域组的直接成员与递归成员](区分实验域组的直接成员与递归成员.md)

## 本地参考原文

- WindowsServer2012旧版命令资料：全文已保存在本机 `知识库/参考资料/引用原文/本地阅读/WindowsServer2012旧版命令资料/原文.html`；许可未核实，未公开分发。
