# Winlogon 与 Active Setup 自动启动：T1547.004、T1547.014 片段注释

T1547.004（Winlogon Helper DLL）的原子改写 Winlogon 配置下的 `Shell`、`Userinit` 与 `Notify` 项，让登录过程加载指定程序或 DLL；T1547.014（Active Setup）的原子在 `HKLM\SOFTWARE\Microsoft\Active Setup\Installed Components` 下注册组件，用 `StubPath` 在每位用户首次登录时执行一次。两类的共同点是都挂在登录流程上，不依赖 Run 键。

原文位置：[T1547.004.yaml](AtomicRedTeam/atomics/T1547.004/T1547.004.yaml)（114 行，5 个原子）、[T1547.014.yaml](AtomicRedTeam/atomics/T1547.014/T1547.014.yaml)（68 行，3 个原子）。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command` 字段，属于测试定义，未在本机执行。

## 原子：HKCU Winlogon Shell 值（T1547.004 第 5 行定义，第 19 行命令）

```powershell
Set-ItemProperty "HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon\" "Shell" "explorer.exe, #{binary_to_execute}" -Force
```

- 用途：把当前用户注册表单元中的 Winlogon `Shell` 值从 `explorer.exe` 改成 `explorer.exe, <程序>`，尝试让 Winlogon 在登录时依次启动 shell 与附加程序。
- 适用与前提：windows、powershell 执行器，`elevation_required` 未设；`#{binary_to_execute}` 默认 `C:\Windows\System32\cmd.exe`。上游同时给出 HKCU（原子 1、2、3）与 HKLM（原子 4、5）两组写法；Winlogon 的默认配置读取 HKLM，HKCU 下的同名值是否被具体 Windows 版本采用未在本机核实。若写成不带 `explorer.exe` 的单个路径，替换的是整个 shell。
- 参数：`Set-ItemProperty` 的 `-Force` 覆盖已有值；值数据用逗号加空格分隔多个程序，这是 Winlogon 解析 `Userinit`/`Shell` 的格式。
- 预期观察：值被改写为新字符串；下次登录若被 Winlogon 采用，会先运行 `explorer.exe` 再运行指定程序。恢复前不改回 `Shell` 会改变登录界面行为。
- 检测线索：注册表写入路径 `\Microsoft\Windows NT\CurrentVersion\Winlogon`，Sysmon 事件 ID 13 可见；进程侧关注登录后 `winlogon.exe` 子进程链与 `userinit.exe` 之后的异常子进程，事件字段见 [Windows 审计证据](../../检测响应/Windows审计证据/README.md) 的 4688/4624 章节，审计策略前提见 [Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)；离线痕迹见 [Windows 取证痕迹手册](../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)。
- 清理与回滚：YAML 第 22 行 `Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon\" -Name "Shell" -Force -ErrorAction Ignore`，删掉 HKCU 值后回落到 HKLM 默认。上游原子把新值写死为 `explorer.exe, cmd.exe`，不保存原值，清理即删除而非还原；若 HKCU 原本有自定义 `Shell`，删除会丢失原配置。

## 原子：HKCU Winlogon Userinit 值（T1547.004 第 25 行定义，第 39 行命令）

```powershell
Set-ItemProperty "HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon\" "Userinit" "Userinit.exe, #{binary_to_execute}" -Force
```

- 用途：改写 `Userinit` 值，Winlogon 登录时先运行 `Userinit.exe`，再按逗号分隔的列表运行附加程序。
- 适用与前提：同上一节，`elevation_required` 未设，默认追加 `C:\Windows\System32\cmd.exe`。HKLM 版本见原子 5（第 95 行定义，第 109 行命令）。
- 参数：`Userinit.exe, <路径>` 保留原用户初始化程序；`-Force` 直接覆盖。
- 预期观察：登录时在 `userinit.exe` 之后出现额外进程；写入本身只改注册表值。
- 检测线索：关注 `userinit.exe` 的子进程是否包含非 `explorer.exe` 目标；注册表与进程两类遥测对照 [Sigma 规则目录](../../检测响应/Sigma规则/README.md) 的进程创建规则前提。
- 清理与回滚：第 42 行 `Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon\" -Name "Userinit" -Force -ErrorAction Ignore`。

## 原子：HKLM Winlogon Shell 值（T1547.004 第 75 行定义，第 89 行命令）

```powershell
Set-ItemProperty "HKLM:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon\" "Shell" "explorer.exe, #{binary_to_execute}" -Force
```

- 用途：机器级改写，对所有登录用户生效；原子 5 同法改写 HKLM 的 `Userinit`。
- 适用与前提：HKLM 写入需管理员（上游 `elevation_required` 字段对原子 4 仍标未设，实际权限依赖键的 ACL）。HKLM 的 `Shell`/`Userinit` 是 Winlogon 实际读取的位置。
- 参数：同 HKCU 版本；默认 `binary_to_execute` 为 `C:\Windows\System32\cmd.exe`。
- 预期观察：`HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon\Shell` 变为 `explorer.exe, cmd.exe`；登录时加载 cmd。写入后若 `Shell` 格式写错，可能导致登录后只有命令行或桌面不加载，测试应在可回滚的快照内进行。
- 检测线索：HKLM 注册表写入要求管理员上下文；`winlogon.exe` 加载异常模块或用 [YARA 文件规则](../../检测响应/YARA文件规则/README.md) 检查被指向的二进制；[Windows 服务与启动项查看方式](../../Windows/服务管理/按服务名列出启动账户、映像配置与启动方式.md) 可对照系统服务配置，但 Winlogon 值不在服务列表中，需单独查注册表。
- 清理与回滚：第 92 行 `Remove-ItemProperty -Path "HKLM:\Software\Microsoft\Windows NT\CurrentVersion\Winlogon\" -Name "Shell" -Force -ErrorAction Ignore`。注意清理是删除值而不是恢复 `explorer.exe`：HKCU 下若有同名值会重新生效，HKLM 下若无 `Shell` 值，Winlogon 行为依赖系统默认，回滚前应先用 `reg export` 备份整个 Winlogon 键。

## 原子：Active Setup 新建组件（T1547.014 第 4 行定义，第 23 行命令）

```powershell
New-Item "HKLM:\SOFTWARE\Microsoft\Active Setup\Installed Components" -Name "atomic_test" -Force
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Active Setup\Installed Components\atomic_test" "(Default)" "ART TEST" -Force
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Active Setup\Installed Components\atomic_test" "StubPath" "#{payload}" -Force 
& $env:SYSTEMROOT\system32\runonce.exe /AlternateShellStartup
```

- 用途：在 Active Setup 的已安装组件下新建 `atomic_test` 键，写默认值（显示名）与 `StubPath`，再调用 `runonce.exe /AlternateShellStartup` 触发用户级一次性初始化流程。Active Setup 的判定方式是：HKLM 组件存在而 HKCU 下没有同名 `Version` 时，登录运行 `StubPath` 并写入 HKCU `Version`。
- 适用与前提：windows、powershell，`elevation_required` 为 true（写 HKLM）。`#{payload}` 默认 `C:\Windows\System32\calc.exe`。`runonce.exe /AlternateShellStartup` 是系统自带程序，上游用它模拟下一次登录时的 Active Setup 处理。
- 参数：键名 `atomic_test` 决定组件 ID；`(Default)` 是键的默认值，可任意；`StubPath` 为要执行的命令行；`/AlternateShellStartup` 让 runonce 执行 Active Setup 的未完成项。
- 预期观察：HKLM 出现 `atomic_test` 键；运行 runonce 后弹出计算器（测试目标），同时 HKCU 对应路径生成 `Version` 值。此后同一用户登录不再重复执行。
- 检测线索：进程侧出现 `runonce.exe` 子进程（`cmd.exe` 或测试载荷），再出现 `StubPath` 指向的程序；注册表侧关注 `Active Setup\Installed Components` 下新建键与 HKCU `Version` 写入；审计前提见 [Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)，进程与注册表采集见 [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)。
- 清理与回滚：YAML 第 28–30 行清理 HKLM 与 HKCU 两处的 `atomic_test` 键（`Remove-Item ... -Force -ErrorAction Ignore`）；HKCU 的 `Version` 在清理列表中，否则只删 HKLM 键会留下已执行标记。

## 原子：改写已有组件的 StubPath（T1547.014 第 33 行定义，第 47 行命令）

```powershell
Set-ItemProperty "HKLM:\SOFTWARE\Microsoft\Active Setup\Installed Components\{C9E9A340-D1F1-11D0-821E-444553540600}" "StubPath" "#{payload}" -Force
& $env:SYSTEMROOT\system32\runonce.exe /AlternateShellStartup
```

- 用途：不新建组件，而是改写系统已有的 `Internet Explorer Core Fonts` 组件（CLSID `{C9E9A340-D1F1-11D0-821E-444553540600}`）的 `StubPath`，并触发执行。原子 3（第 55 行定义）则把 HKCU 下该组件的 `Version` 改为 `0,0,0,0`，让 Active Setup 认为版本变化而重新执行原 StubPath。
- 适用与前提：windows、powershell、需管理员；`#{payload}` 默认 `C:\Windows\System32\calc.exe`。改写系统组件会覆盖原 `StubPath`（上游不备份原值）。
- 参数：CLSID 对应系统组件；`-Force` 覆盖；`Version` 值用逗号分隔的四段版本号做新旧比较。
- 预期观察：原 `StubPath` 被替换，触发后执行载荷；因为版本比较依赖 HKCU `Version`，清理时需同时删 HKCU 的 `Version` 与还原 HKLM `StubPath`。
- 检测线索：系统组件 `StubPath` 被改成非 `%SystemRoot%` 路径是强特征；可用文件与注册表基线比较，检测思路见 [Windows 日志分析源码归档](../../检测响应/Windows日志分析/Windows日志分析源码-sans-blue-team/README.md) 与 [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)。
- 清理与回滚：YAML 第 50–52 行清理删除 HKLM 的 `StubPath` 值并删除 HKCU 的 `Version`。删除 `StubPath` 后该组件不再触发，但系统组件原本的 `StubPath` 已被覆盖而丢失，恢复需从改写前的 `reg export` 回导；只删 HKCU `Version` 会让组件在下次登录重新执行当前 `StubPath`。

## 其余原子

- T1547.004 原子 3（第 45 行定义，第 65 行命令）：新建 `HKCU\Software\Microsoft\Windows NT\CurrentVersion\Winlogon\Notify\AtomicRedTeam`，写入 `DllName`、`Logon`、`Impersonate`、`Asynchronous` 值，模拟 Winlogon 通知包加载 DLL。`Notify` 机制在较新 Windows 版本中已被限制或移除，上游未标注适用版本，未在本机核实。其清理命令删除整个 `Notify` 键（`Remove-Item "HKCU:\...\Winlogon\Notify" -Force`），会连带删除其他软件写入的通知项，比原子 1、2 的清理范围更大。
- T1547.014 原子 3（第 55 行定义，第 63 行命令）：把 HKCU 下 `{C9E9A340-...}` 的 `Version` 改为 `0,0,0,0`，再运行 `runonce.exe /AlternateShellStartup`，版本号变化使组件重新执行，没有自带 `cleanup_command`。

## 检测与防御关联

- [注册表 Run 键与启动目录：T1547.001 片段注释](注册表Run键与启动目录-T1547.001.md)：同属登录自启动，注册表遥测字段共用。
- [Windows 审计证据](../../检测响应/Windows审计证据/README.md)：4688 进程创建、4624 登录事件；[Windows 日志分析源码](../../检测响应/Windows日志分析/Windows日志分析源码-sans-blue-team/README.md)。
- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)、[osquery 文件完整性监控](../../检测响应/基础与实践/osquery文件完整性监控/README.md)。
- [威胁狩猎数据工程教程](../../检测响应/威胁狩猎/威胁狩猎数据工程教程-OTRF/README.md)：把注册表变更与进程链拼成时间线。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；许可全文 [AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1547.004.yaml](AtomicRedTeam/atomics/T1547.004/T1547.004.yaml)、[T1547.014.yaml](AtomicRedTeam/atomics/T1547.014/T1547.014.yaml)。本篇为补写注释，预期观察与检测线索是阅读推断，未运行验证；HKCU Winlogon 是否被具体版本读取未核实。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
