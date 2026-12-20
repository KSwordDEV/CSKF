# SAM 与 LSA 机密转储：T1003.002、T1003.004 片段注释

T1003.002（Security Account Manager）的 8 个原子从注册表配置单元、卷影副本或 `esentutl` 复制中取得 `SAM`、`SYSTEM`、`SECURITY` 文件，用于离线提取本地账户 NTLM 哈希；T1003.004（LSA Secrets）的 2 个原子以 SYSTEM 身份导出 `SECURITY\Policy\Secrets`（服务账户口令、自动登录口令、LSA 机密），或从 LSA 读取 Kerberos 票据。两者都直接读取受保护的注册表配置单元，依赖管理员或 SYSTEM 权限。

原文位置：[T1003.002.yaml](AtomicRedTeam/atomics/T1003.002/T1003.002.yaml)（193 行）、[T1003.004.yaml](AtomicRedTeam/atomics/T1003.004/T1003.004.yaml)（49 行）。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command`/`cleanup_command` 字段，属于测试定义，未在本机执行。

## 原子：reg save 导出三个配置单元（T1003.002 第 4 行定义，第 14 行命令）

```bat
reg save HKLM\sam %temp%\sam
reg save HKLM\system %temp%\system
reg save HKLM\security %temp%\security
```

- 用途：把 SAM、SYSTEM、SECURITY 三个注册表配置单元保存为文件到 `%temp%`。SAM 存本地账户哈希，SYSTEM 存解密所需的 SysKey（boot key），SECURITY 存 LSA 机密与缓存域凭据；三个文件合起来可离线还原口令哈希。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true（管理员；`HKLM\security` 实际仅 SYSTEM 可读，管理员直接 `reg save` 该单元常失败，上游把三条并列写，实际可读性取决于权限，未在本机核实）。上游未限定版本，`reg save` 自 Windows NT 起存在。`%temp%` 随执行账户变化。
- 参数：`reg save <键路径> <文件>` 保存配置单元；`/y` 在清理与后续原子中用于覆盖已存在文件。上游第 15–17 行（`command` 块内）没有 `/y`，文件已存在时会提示确认。
- 预期观察：`%temp%` 下出现 `sam`、`system`、`security` 三个无扩展名文件（注册表配置单元格式）。文件是敏感凭据材料，不应提交或长期明文保存。
- 检测线索：`HKLM\SAM`、`HKLM\SYSTEM`、`HKLM\SECURITY` 的句柄访问与 `reg.exe` 命令行（4688）；Sysmon 事件 ID 11 文件创建于 `%TEMP%`；`reg save` 目录中有 `sam`/`system` 等无扩展名文件。审核前提见 [Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)，事件字段见 [Windows 审计证据](../../检测响应/Windows审计证据/README.md)。
- 清理与回滚：第 18–20 行 `del %temp%\sam >nul 2> nul`、`del %temp%\system >nul 2> nul`、`del %temp%\security >nul 2> nul`；`reg save` 不修改系统状态，删除文件即回滚。

## 原子：esentutl 复制被占用的 SAM（T1003.002 第 65 行定义，第 86 行命令）

```bat
esentutl.exe /y /vss #{file_path} /d #{copy_dest}/#{file_name}
```

- 用途：用系统自带的 `esentutl.exe` 以卷影快照（`/vss`）方式读取正在被占用的 `SAM` 文件并复制到目标路径，绕过文件锁。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；`esentutl` 自 Windows Vista/Server 2008 起提供 `/vss` 选项（Windows Server 2003 资源工具包版本较旧，行为不同）。默认 `file_path=%SystemRoot%/system32/config/SAM`、`file_name=SAM`、`copy_dest=%temp%`。
- 参数：`/y` 覆盖目标同名文件不询问；`/vss` 使用卷影快照读取；`/d <目标路径>` 指定输出；路径用正斜杠写注册表默认值字符串，`esentutl` 接受正斜杠。
- 预期观察：`%temp%\SAM` 生成，大小与原始文件一致；`esentutl` 输出复制进度与结果。
- 检测线索：`esentutl.exe` 命令行含 `/vss` 与 `config\SAM`；`SAM` 文件读取会触发对象访问审核（若开启 SACL 审核）；该工具的合法用途多为 ESE 数据库维护，出现在 `config\SAM` 上较可疑。规则与字段参考 [Sigma 规则目录](../../检测响应/Sigma规则/README.md) 与 [Windows 审计证据](../../检测响应/Windows审计证据/README.md)。
- 清理与回滚：第 91 行 `del #{copy_dest}\#{file_name} >nul 2>&1`。

## 原子：以 SYSTEM 身份导出 LSA Secrets（T1003.004 第 4 行定义，第 28 行命令）

```bat
"#{psexec_exe}" -accepteula -s reg save HKLM\security\policy\secrets %temp%\secrets /y
```

- 用途：用 PsExec 以 `SYSTEM` 身份运行 `reg save`，导出 `HKLM\security\policy\secrets` 键（LSA 机密存放位置）。该键只有 SYSTEM 可读，所以先借 PsExec 提权到 SYSTEM。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；YAML 的 dependency 要求 `#{psexec_exe}` 指向 `ExternalPayloads\T1003.004\bin\PsExec.exe`，该二进制未归档。PsExec 以服务方式启动 SYSTEM 进程，本身会在系统日志与服务列表留下痕迹，且常被防护拦截，未在本机核实。`%temp%\secrets` 会被 `/y` 覆盖。
- 参数：`-accepteula` 接受许可；`-s` 以本地 SYSTEM 运行；`reg save <键> <文件> /y` 导出并覆盖。原子 2（第 34 行）则下载 `dumper.ps1` 从 LSA 读取 Kerberos 票据，不含清理命令。
- 预期观察：`%temp%\secrets` 生成注册表配置单元文件，内含 LSA 机密（如服务账户口令、默认登录口令、DPAPI 相关材料，取决于主机配置）；同时系统日志出现 PsExec 服务安装记录（7045）与 `PSEXESVC` 服务短暂存在。
- 检测线索：Sysmon 进程创建中 `services.exe` 拉起 `PSEXESVC.exe` 或 `reg.exe` 以 `NT AUTHORITY\SYSTEM` 运行；安全日志 4688 与 4624 类型 5（服务登录）的关联；`HKLM\SECURITY\Policy\Secrets` 的对象访问审核。服务安装事件说明见 [4697 事件说明](../../检测响应/Windows审计证据/官方事件与策略/本地阅读/站点文章/4697(S) A service was installed in the system-5566faa5adcc/正文.md)。
- 清理与回滚：第 30 行 `del %temp%\secrets >nul 2> nul`；PsExec 在进程退出后自行删除 `PSEXESVC` 服务，若异常中断需人工检查 `sc query PSEXESVC` 并删除残余服务与 `%SystemRoot%\PSEXESVC.exe`。

## 其余原子

| 位置 | 起始行 | 概要 |
| --- | --- | --- |
| T1003.002 原子 2 | 25 | pypykatz `live lsa` 直接在线解析 |
| T1003.002 原子 4 | 93 | `Invoke-PowerDump` 从注册表读取并输出哈希（脚本在 ExternalPayloads） |
| T1003.002 原子 5、6 | 112 / 136 | 从 `HarddiskVolumeShadowCopyN` 直接读 `config\<hive>`，分别用 `certutil -encodehex` 与 `System.IO.File` |
| T1003.002 原子 7 | 164 | WinPwn 的 `samfile` 收集 |
| T1003.002 原子 8 | 175 | `reg export` 导出三个单元（导出为 `.reg` 文本，带 `/y` 覆写） |
| T1003.004 原子 2 | 34 | 下载并执行 `dumper.ps1` 读取 LSA 中的 Kerberos 票据，无清理命令 |

## 关联检测与防御资料

- [Windows 审计证据](../../检测响应/Windows审计证据/README.md)、[Windows 日志分析源码归档](../../检测响应/Windows日志分析/Windows日志分析源码-sans-blue-team/README.md)。
- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：进程创建、文件创建与注册表访问。
- [Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)、[Sigma 规则目录](../../检测响应/Sigma规则/README.md)。
- [YARA 文件规则](../../检测响应/YARA文件规则/README.md)：转储文件头与工具二进制特征；[Windows 取证痕迹手册](../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)。
- 相邻主题：[LSASS 内存转储](LSASS内存转储-T1003.001.md)、[NTDS 目录数据库提取](NTDS目录数据库提取-T1003.003.md)。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1003.002.yaml](AtomicRedTeam/atomics/T1003.002/T1003.002.yaml)、[T1003.004.yaml](AtomicRedTeam/atomics/T1003.004/T1003.004.yaml)。本篇为补写注释，未执行测试；PsExec、PowerDump、WinPwn、dumper.ps1 均未归档，权限与产物细节为阅读推断。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
