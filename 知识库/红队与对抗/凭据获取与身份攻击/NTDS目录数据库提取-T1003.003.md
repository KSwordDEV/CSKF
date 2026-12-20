# NTDS.dit 提取：T1003.003 片段注释

T1003.003（OS Credential Dumping: NTDS）针对域控制器上的 Active Directory 数据库 `C:\Windows\NTDS\NTDS.dit`，其中保存域内全部账户的 NTLM 哈希与 Kerberos 密钥。该文件被 `lsass`/AD DS 独占打开，因此 11 个原子围绕“造出可读副本”展开：`vssadmin`/WMI/`diskshadow` 创建卷影副本、`ntdsutil` 的 IFM 导出、符号链接到设备路径、以及底层 NTFS 解析复制。上游把多数原子标为需要域控制器并 `elevation_required: true`。

原文位置：[T1003.003.yaml](AtomicRedTeam/atomics/T1003.003/T1003.003.yaml)（326 行）、[T1003.003.md](AtomicRedTeam/atomics/T1003.003/T1003.003.md)。行号为固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6` 的 YAML 行号；代码块摘自上游 `command` 字段，属于测试定义，未在本机执行。

## 原子 1：vssadmin 创建卷影副本（第 4 行定义，第 25 行命令）

```bat
vssadmin.exe create shadow /for=#{drive_letter}
```

- 用途：为指定卷创建卷影副本（Volume Shadow Copy），使被占用的 `NTDS.dit` 有一份可复制的快照读视图。后续原子 2 从快照路径取文件。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；YAML 的 dependency 要求目标为域控制器。`vssadmin` 是 Windows Server 2008 起内置（Windows 7 起桌面版也有），需管理员。默认 `drive_letter=C:`。
- 参数：`create shadow /for=<卷>` 指定卷；输出会给出新快照的 `Shadow Copy ID` 与 `Shadow Copy Volume` 设备路径（形如 `\\?\GLOBALROOT\Device\HarddiskVolumeShadowCopyN`）。
- 预期观察：`vssadmin list shadows` 多出一条快照记录，系统卷占用上升；快照会一直保留到被删除或卷空间回收。该原子**没有 `cleanup_command`**，上游测试后不会自动删快照，需要手动清理。
- 检测线索：事件日志中 VSS 的 8224/8226（卷影副本创建完成）与 `vssadmin.exe` 命令行（4688）；安全日志 4688 出现 `vssadmin create shadow`，这是勒索软件与凭据转储共有的前兆行为。字段与规则参考 [Windows 审计证据](../../检测响应/Windows审计证据/README.md)、[Sigma 规则目录](../../检测响应/Sigma规则/README.md)、[Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)。
- 清理与回滚：手动执行 `vssadmin list shadows` 找到对应快照，再用 `vssadmin delete shadows /shadow=<ID> /quiet` 删除（原子 7 的清理写法即此）；也可按 `/for=C:` 删除该卷全部快照，但会连同系统还原点一起删除。

## 原子 2：从卷影副本复制 NTDS.dit 与 SYSTEM（第 30 行定义，第 71 行命令）

```bat
copy #{vsc_name}\Windows\NTDS\NTDS.dit #{extract_path}\ntds.dit
copy #{vsc_name}\Windows\System32\config\SYSTEM #{extract_path}\VSC_SYSTEM_HIVE
reg save HKLM\SYSTEM #{extract_path}\SYSTEM_HIVE
```

- 用途：从卷影设备路径复制 `NTDS.dit` 与快照里的 `SYSTEM` 配置单元，同时再用 `reg save` 保存一份当前 `SYSTEM` 单元作对照。有 `NTDS.dit` 加 `SYSTEM`（boot key）即可离线提取全部域账户哈希。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；依赖已存在的卷影副本，默认 `vsc_name=\\?\GLOBALROOT\Device\HarddiskVolumeShadowCopy1`、`extract_path=C:\Windows\Temp`。设备路径以 `\\?\GLOBALROOT\` 开头，`copy` 可直接读取。
- 参数：前两条 `copy` 从快照取 `ntds.dit` 与 `VSC_SYSTEM_HIVE`；第三条 `reg save` 需要 `extract_path` 目录已存在（原子 1 不创建目录）。
- 预期观察：`C:\Windows\Temp` 下生成 `ntds.dit`（域内规模决定大小，通常数百 MB）、`VSC_SYSTEM_HIVE`、`SYSTEM_HIVE`。产物是完整域凭据材料，不得提交或明文留存。
- 检测线索：`copy` 的源路径含 `HarddiskVolumeShadowCopy` 或 `GLOBALROOT`；`ntds.dit` 大小文件的创建与 `reg save HKLM\SYSTEM`（4688）；Sysmon 事件 ID 11 对大体积文件写入 `\Temp` 目录。可结合 [威胁狩猎数据工程教程](../../检测响应/威胁狩猎/威胁狩猎数据工程教程-OTRF/README.md) 做文件路径与进程父子关系的关联。
- 清理与回滚：第 75–77 行 `del "#{extract_path}\ntds.dit" >nul 2> nul`、`del "#{extract_path}\VSC_SYSTEM_HIVE" >nul 2> nul`、`del "#{extract_path}\SYSTEM_HIVE" >nul 2> nul`；卷影副本不在此清理范围，需另行删除。

## 原子 3：ntdsutil 的 IFM 导出（第 82 行定义，第 107 行命令）

```bat
mkdir #{output_folder}
ntdsutil "ac i ntds" "ifm" "create full #{output_folder}" q q
```

- 用途：用 AD DS 自带的 `ntdsutil` 以“从介质安装”（Install From Media）格式导出目录数据库，输出目录包含 `Active Directory\ntds.dit` 与 `registry\SYSTEM`、`SECURITY` 等文件，等价于一份可用于还原或离线解析的备份。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；YAML 的 dependency 要求目标为域控制器，执行者需域管理员或具备备份权限的账户；输出目录不应位于正在作为 IFM 源的同一目录。默认 `output_folder=C:\Windows\Temp\ntds_T1003`。`ntdsutil` 随 AD DS 角色安装。
- 参数：`ac i ntds` 进入 `ntdsutil` 后激活实例 `ntds`；`ifm` 进入从介质安装子模式；`create full <目录>` 生成完整快照集；两个 `q` 逐级退出。命令以多个独立参数传入，也可以用交互方式逐行输入。
- 预期观察：`C:\Windows\Temp\ntds_T1003` 下出现 `Active Directory`、`registry` 两个子目录；`ntdsutil` 输出导出进度并以退出码 0 结束。该目录包含域内全部账户哈希材料。
- 检测线索：`ntdsutil.exe` 命令行含 `ifm` 与 `create full`（4688）；辅以输出目录的文件创建事件（Sysmon ID 11）。Windows 11/Server 2025 起默认把 `ntdsutil` 的参数与调用者写入目录服务日志，旧版本需依赖命令行审核或进程遥测。审计前提见 [Windows 权限与审计基线](../../Windows/安全基线/Windows权限与审计基线/README.md)。
- 清理与回滚：第 111 行 `rmdir /q /s #{output_folder} >nul 2>&1`；不涉及目录数据库本身改动，删除输出目录即回滚。

## 原子 4：WMI 创建卷影副本（第 115 行定义，第 136 行命令）

```bat
wmic shadowcopy call create Volume=#{drive_letter}
```

- 用途：通过 WMI 的 `Win32_ShadowCopy.Create` 创建卷影副本，与原子 1 的 `vssadmin` 效果相同，但进程是 `wmic.exe`，检测特征不同。
- 适用与前提：windows、command_prompt，`elevation_required` 为 true；默认 `drive_letter=C:\`（注意与原子 1 的 `C:` 不同，这里带反斜杠）。`wmic` 在 Windows 11 24H2 与 Server 2025 起为可选功能并默认不安装，旧版本自带。dependency 要求域控制器（对该原子而言并非硬性，成员机也能创建卷影副本）。
- 参数：`shadowcopy call create Volume=<卷>` 调用 `Win32_ShadowCopy` 的 `Create` 方法；返回 `ReturnValue=0` 与 `ShadowID`。原子 5 追加 `/node:"<主机>"` 远程调用，原子 6 通过 `process call create` 远程执行 `esentutl /vss`。
- 预期观察：新快照出现在 `vssadmin list shadows` 或 `Get-CimInstance Win32_ShadowCopy` 中；该原子同样**没有 `cleanup_command`**。
- 检测线索：`wmic.exe` 命令行含 `shadowcopy call create`；WMI 活动日志中 `Win32_ShadowCopy` 方法调用；结合 `esentutl` 与 `ntdsutil` 的出现判断目的。事件字段见 [Windows 审计证据](../../检测响应/Windows审计证据/README.md)。
- 清理与回滚：按原子 7 的方式取得 `ShadowID` 后 `vssadmin delete shadows /shadow=<ID> /quiet`；WMI 调用本身不留注册表项。

## 其余原子

| 序号 | 起始行 | 概要 |
| --- | --- | --- |
| 5 | 141 | `wmic /node:"#{target_host}" shadowcopy call create` 远程创建快照 |
| 6 | 170 | `wmic /node:"…" process call create "cmd.exe /c esentutl.exe /y /vss …"` 经 DCOM 远程复制 |
| 7 | 203 | PowerShell `(gwmi -list win32_shadowcopy).Create(...)`，把 `ShadowId` 写 `%TEMP%\shadow_id.txt`，清理按 ID 删除 |
| 8 | 227 | `vssadmin create shadow` 后 `mklink /D` 建符号链接指向快照卷，便于用普通路径访问 |
| 9 | 251 | `mkdir c:\exfil` + `diskshadow.exe /s #{filename}`；脚本默认取 `src/diskshadow.txt`，该文件未归档，且硬编码输出目录 `c:\exfil`，清理未覆盖 |
| 10、11 | 269 / 298 | 用 Underlay（MFT 解析 / `fsutil` 元数据）从活动卷复制 `ntds.dit` 与 `SYSTEM`，脚本从 `script_url` 下载，URL 为上游参数 |

## 关联检测与防御资料

- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：进程创建、文件创建与命令行。
- [Windows 审计证据](../../检测响应/Windows审计证据/README.md)、[Windows 日志分析源码归档](../../检测响应/Windows日志分析/Windows日志分析源码-sans-blue-team/README.md)。
- [Sigma 规则：按主机统计五分钟内的服务路径候选事件](../../检测响应/Sigma规则/按主机统计五分钟内的服务路径候选事件.md)：同页可参考时间窗聚合的写法。
- [YARA 文件规则](../../检测响应/YARA文件规则/README.md)：`ntds.dit` 副本与工具二进制特征。
- [Windows 取证痕迹手册](../../数字取证/Windows痕迹/Windows取证痕迹手册-Psmths/README.md)、[身份权限/ActiveDirectory 目录](../../身份权限/ActiveDirectory目录/README.md)。
- 相邻主题：[SAM 与 LSA 机密](SAM与LSA机密-T1003.002-004.md)、[LSASS 内存转储](LSASS内存转储-T1003.001.md)。

## 来源与加工说明

- 上游：Atomic Red Team（Red Canary, Inc.），<https://github.com/redcanaryco/atomic-red-team>，提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`，取得日期 2026-12-20，MIT；[AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)。
- 原文：[T1003.003.yaml](AtomicRedTeam/atomics/T1003.003/T1003.003.yaml)。本篇为补写注释，未执行测试；`src/diskshadow.txt` 与 Underlay 脚本未归档，事件编号与版本差异未逐项核实，文中已标明推断处。
- 统一来源说明：[AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。
