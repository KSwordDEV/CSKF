# COM 与 DLL 劫持维持（R-POST-15）

服务：Windows COM 注册与 DLL 搜索顺序 ｜ 端口：— ｜ 动作：核对可写目录与服务路径权限，注册/清理测试 COM 对象，验证 DLL 搜索顺序写入条件 ｜ 工具：`accesschk`、`New-Item`、`reg`、`Get-ItemProperty`、`icacls` ｜ 适用系统与版本：Windows 10/11；AccessChk v6.15 ｜ 前提：授权主机；受控测试只写到 HKCU 可回滚项，不部署真实 DLL ｜ 占位符：`<DLL_PATH>`、`<CLSID>` ｜ 证据状态：靶场实测

## 目录与服务权限

`accesschk64.exe -accepteula -w -d -q "C:\Program Files"`
条件：检查目录是否允许普通用户写入 DLL 时使用。
作用：`-w` 只列可写对象、`-d` 只看目录、`-q` 去掉版权头；无匹配表示当前用户不可写。
`accesschk64.exe -accepteula -w -c "*"`
条件：检查哪些服务的可执行路径或配置可被当前用户修改时使用。
作用：输出服务名与其可写权限主体；默认工作站多为 SYSTEM/Administrators 可写。
`accesschk64.exe -accepteula -q -w "C:\Windows\Temp"`
条件：核对常见可写目录（Temp、ProgramData、Public）是否可被低权用户写入时使用。
作用：结果含写权限说明；可写目录若在服务搜索路径中才构成劫持条件。

## COM 注册与清理

`New-Item -Path "HKCU:\Software\Classes\CLSID\<CLSID>" -Force; New-Item -Path "HKCU:\Software\Classes\CLSID\<CLSID>\InprocServer32" -Force`
条件：验证当前用户是否可以在 HKCU 注册 COM 对象时使用（受控测试）。
作用：HKCU CLSID 可覆盖 HKLM 同名 CLSID；创建成功返回新键；测试后删除。
`Set-ItemProperty -Path "HKCU:\Software\Classes\CLSID\<CLSID>\InprocServer32" -Name "(default)" -Value "<DLL_PATH>"`
条件：给测试 COM 对象设置 InprocServer32 路径时使用。
作用：写入默认值即指定加载的 DLL；实际部署需 DLL 存在且位数匹配，本批只写占位路径。
`Get-ItemProperty -Path "HKCU:\Software\Classes\CLSID\<CLSID>\InprocServer32" -Name "(default)"`
条件：核对 COM 注册写入结果时使用。
作用：返回 `(default)` 值；用于确认注册生效后再清理。
`Remove-Item -Path "HKCU:\Software\Classes\CLSID\<CLSID>" -Recurse -Force`
条件：清理测试 COM 注册项时使用。
作用：递归删除 CLSID 键及其子键，删除后再查无该项。

## DLL 搜索顺序与触发

`Get-ItemProperty "HKLM:\Software\Classes\CLSID" | Measure-Object`
条件：统计系统已有 CLSID 数量以评估 COM 面时使用。
作用：输出 Count；本批实测计数为数千项，逐个枚举成本高，应结合缺失 DLL 与服务加载路径定点排查。
`reg query "HKLM\SYSTEM\CurrentControlSet\Services" /s /v ImagePath | findstr /i /v "\"`
条件：查找服务 ImagePath 中含未加引号路径的情况时使用。
作用：未加引号的含空格路径可能产生路径空闲空格劫持；在非管理员会话下仍可读服务配置。

## 预期输出与失败分支

- `accesschk -w -d` 对 Program Files、ProgramData 等目录在非管理员下无写权限输出，属正常结果。
- 服务权限检查显示多数服务仅 SYSTEM/Administrators 可写，低权用户无法利用。
- `HKCU\Software\Classes\CLSID` 写入成功且可回滚；真正触发还需宿主机加载对应 COM 对象与 DLL，本批未部署 DLL。
- `icacls` 查看目录 ACL 可辅助确认可写性；`icacls` 写入会改变 ACL，仅用于受控测试目录。

## 判读要点

- 劫持成立需要同时满足：可信进程/服务加载路径可被低权用户写入，且目标 DLL 名被搜索。
- HKCU COM 注册只对当前用户生效；HKLM 注册需管理员，检测面也不同。
- 白加黑与侧加载组合见 [Windows端点攻防 代码卡](../../../Windows/Windows端点攻防/代码卡/README.md)。

## 对应检测观测

- 新注册 COM 对象与 DLL 加载产生 4657、Sysmon 7（Image loaded）与 12/13 注册表事件。
- 检测规则入口：[Sysmon日志采集](../../../检测响应/Sysmon日志采集/README.md)。

## 相关

- 上级索引：[后渗透命令卡 README](README.md)；同批：[Windows持久化](Windows持久化.md)、[后门账户](后门账户.md)。

## 来源与许可

库内出处：项目补写（MIT）；命令依据隔离靶场中对应系统工具实测与官方文档核对整理。
