# 持久化与启动链

本主题归档 Atomic Red Team（Red Canary, Inc.，MIT）中与开机/登录自启动、计划任务、系统服务、WMI 事件订阅、COM 劫持、账户创建与账户操纵相关的 16 个技术目录的 YAML 测试定义与 Markdown 文档，并为每类机制补写中文注释。上游原文按原相对路径保存在 [AtomicRedTeam/](AtomicRedTeam/README.md) 下，中文注释单独成文，不改写上游文件；所有测试定义只作阅读和检测规则设计材料，本库没有执行它们。

## 主题文档

| 文档 | 覆盖技术 | 内容 |
| --- | --- | --- |
| [注册表Run键与启动目录-T1547.001.md](注册表Run键与启动目录-T1547.001.md) | T1547.001 | HKCU Run、RunOnceEx、启动目录快捷方式、Policies\Explorer\Run 等 4 个原子逐项注释，其余 17 个列索引 |
| [Winlogon与ActiveSetup-T1547.004-014.md](Winlogon与ActiveSetup-T1547.004-014.md) | T1547.004、T1547.014 | HKCU/HKLM Winlogon Shell、Userinit、Notify，Active Setup 组件的 StubPath 与 Version |
| [Windows计划任务与系统服务-T1053.005-T1543.003.md](Windows计划任务与系统服务-T1053.005-T1543.003.md) | T1053.005、T1543.003 | schtasks、Register-ScheduledTask、按 XML 注册；sc create、sc config、New-Service |
| [Linux-cron与systemd服务-T1053.003-T1543.002.md](Linux-cron与systemd服务-T1053.003-T1543.002.md) | T1053.003、T1543.002 | crontab 替换、/etc/cron.d、系统级与用户级 systemd 单元、linger、rc/init.d 脚本 |
| [WMI事件订阅与COM劫持-T1546.003-015.md](WMI事件订阅与COM劫持-T1546.003-015.md) | T1546.003、T1546.015 | CommandLineEventConsumer 三元组、mofcomp、HKCU InprocServer32 与 TreatAs |
| [账户创建-T1136.md](账户创建-T1136.md) | T1136.001、T1136.002、T1136.003 | Windows/Linux/域/AWS 创建账户与加入组 |
| [账户与凭据操纵-T1098.md](账户与凭据操纵-T1098.md) | T1098、T1098.001、T1098.003、T1098.004 | DSRM 口令同步、AWS IAM 组与访问密钥、Azure AD 角色追加、SSH authorized_keys |

## 已归档的上游技术

| 技术 | 名称 | 原子数 | YAML 行数 | 上游原文 |
| --- | --- | --- | --- | --- |
| T1547.001 | Registry Run Keys / Startup Folder | 21 | 481 | [yaml](AtomicRedTeam/atomics/T1547.001/T1547.001.yaml) / [md](AtomicRedTeam/atomics/T1547.001/T1547.001.md) |
| T1547.004 | Winlogon Helper DLL | 5 | 114 | [yaml](AtomicRedTeam/atomics/T1547.004/T1547.004.yaml) / [md](AtomicRedTeam/atomics/T1547.004/T1547.004.md) |
| T1547.014 | Active Setup | 3 | 68 | [yaml](AtomicRedTeam/atomics/T1547.014/T1547.014.yaml) / [md](AtomicRedTeam/atomics/T1547.014/T1547.014.md) |
| T1053.005 | Scheduled Task | 14 | 422 | [yaml](AtomicRedTeam/atomics/T1053.005/T1053.005.yaml) / [md](AtomicRedTeam/atomics/T1053.005/T1053.005.md) |
| T1053.003 | Cron | 4 | 100 | [yaml](AtomicRedTeam/atomics/T1053.003/T1053.003.yaml) / [md](AtomicRedTeam/atomics/T1053.003/T1053.003.md) |
| T1543.003 | Windows Service | 6 | 221 | [yaml](AtomicRedTeam/atomics/T1543.003/T1543.003.yaml) / [md](AtomicRedTeam/atomics/T1543.003/T1543.003.md) |
| T1543.002 | Systemd Service | 4 | 213 | [yaml](AtomicRedTeam/atomics/T1543.002/T1543.002.yaml) / [md](AtomicRedTeam/atomics/T1543.002/T1543.002.md) |
| T1546.003 | WMI Event Subscription | 4 | 173 | [yaml](AtomicRedTeam/atomics/T1546.003/T1546.003.yaml) / [md](AtomicRedTeam/atomics/T1546.003/T1546.003.md) |
| T1546.015 | Component Object Model Hijacking | 4 | 153 | [yaml](AtomicRedTeam/atomics/T1546.015/T1546.015.yaml) / [md](AtomicRedTeam/atomics/T1546.015/T1546.015.md) |
| T1136.001 | Create Account: Local Account | 10 | 219 | [yaml](AtomicRedTeam/atomics/T1136.001/T1136.001.yaml) / [md](AtomicRedTeam/atomics/T1136.001/T1136.001.md) |
| T1136.002 | Create Account: Domain Account | 5 | 185 | [yaml](AtomicRedTeam/atomics/T1136.002/T1136.002.yaml) / [md](AtomicRedTeam/atomics/T1136.002/T1136.002.md) |
| T1136.003 | Create Account: Cloud Account | 3 | 105 | [yaml](AtomicRedTeam/atomics/T1136.003/T1136.003.yaml) / [md](AtomicRedTeam/atomics/T1136.003/T1136.003.md) |
| T1098 | Account Manipulation | 17 | 1015 | [yaml](AtomicRedTeam/atomics/T1098/T1098.yaml) / [md](AtomicRedTeam/atomics/T1098/T1098.md) |
| T1098.001 | Additional Cloud Credentials | 3 | 176 | [yaml](AtomicRedTeam/atomics/T1098.001/T1098.001.yaml) / [md](AtomicRedTeam/atomics/T1098.001/T1098.001.md) |
| T1098.003 | Additional Cloud Roles | 2 | 117 | [yaml](AtomicRedTeam/atomics/T1098.003/T1098.003.yaml) / [md](AtomicRedTeam/atomics/T1098.003/T1098.003.md) |
| T1098.004 | SSH Authorized Keys | 1 | 21 | [yaml](AtomicRedTeam/atomics/T1098.004/T1098.004.yaml) / [md](AtomicRedTeam/atomics/T1098.004/T1098.004.md) |

原子数合计 106 个，全部为上游 YAML 中的 `atomic_tests` 条目；只归档了各技术目录下的 `.yaml` 与 `.md`，以及仓库根部的 `LICENSE.txt`、`README.md`。

## 命令卡与代码卡

- [命令卡/README.md](命令卡/README.md)：R-PERS-01/03/04/08 场景卡，覆盖 Windows 冷门启动点与服务组件、Linux 补缺、检测映射与回滚。
- [代码卡/README.md](代码卡/README.md)：R-PERS-02/05/06/07 离线核对脚本，覆盖 Windows 认证与扩展、macOS 补缺、云与 SaaS、容器与 CI/CD 持久化面。

## 目录结构

- `AtomicRedTeam/LICENSE.txt`、`AtomicRedTeam/README.md`：上游仓库根文件，原样保存。
- `AtomicRedTeam/atomics/T<编号>/`：每个技术的 `T<编号>.yaml`（测试定义：`atomic_tests`、`input_arguments`、`executor`、`dependencies`、`supported_platforms`）与 `T<编号>.md`（上游生成的说明文档）。
- `SHA256SUMS.txt`：`AtomicRedTeam/` 下每个文件的 SHA-256 与相对路径，共 34 条，取得日期 2026-12-20，对应提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`。
- 各篇中文注释放在本目录根部，文件名标注覆盖的 ATT&CK 技术编号。

## 选择与排除范围

- 选定：上表 16 个技术目录的 `.yaml` 与 `.md`。挑选依据是每个技术的原子数量、测试定义的篇幅与平台覆盖，持久化方向同时保留 Windows 与 Linux 两侧以及云身份的账户操纵。
- 排除：上游 `bin/`、`src/` 中的所有二进制（`.exe`、`.dll`、`.cs` 编译产物等）、载荷脚本、MOF、任务 XML、注册表模板、Terraform 文件与测试数据。注释中已逐处标注这些文件被哪个原子引用；需要时可从上游按同路径另行取得。
- 单文件上限 5 MB；本主题实际最大文件为 `T1098.yaml`（约 53 KB）。

## 使用与检测关联

注释文档中标注的“预期观察”和“检测线索”来自阅读 YAML 与公开文档的推断，不是本机实验结论；上游 `dependencies` 写的先决条件与权限前提请按目标环境核实。检测侧可从以下资料继续：

- [Sigma 规则](../../检测响应/Sigma规则/README.md)：服务路径（7045）、进程创建（4688）与登录事件规则写法。
- [Windows 审计证据](../../检测响应/Windows审计证据/README.md)：4697、4698、4702、4720、4732 等事件字段。
- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：进程、注册表与 WMI 事件采集配置。
- [Windows 服务管理](../../Windows/服务管理/README.md)、[Windows 安全基线](../../Windows/安全基线/README.md)：服务配置核查与审计基线。
- [Linux systemd 服务](../../Linux/systemd服务/README.md)、[Linux 审计日志](../../Linux/审计日志/README.md)：cron 与 unit 文件的审计和约束。
- [身份权限/ActiveDirectory 目录](../../身份权限/ActiveDirectory目录/README.md)：域组、OU 委派与托管服务账户清点。
- [数字取证/Windows痕迹](../../数字取证/Windows痕迹/README.md)：注册表、服务与用户痕迹的离线位置。
- 相邻主题：[凭据获取与身份攻击](../../身份权限/凭据获取与身份攻击/README.md)。

## 来源、许可与版本

- 发布者：Red Canary, Inc.；仓库 <https://github.com/redcanaryco/atomic-red-team>；固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`；取得日期 2026-12-20。
- 许可：MIT，许可全文保留在 [AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)（Copyright (c) 2018 Red Canary, Inc.）。原文未改写；中文注释与整理部分为本库补写。
- 统一来源说明见 [AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。

<!-- kb-navigation:start -->

- [AtomicRedTeam/](AtomicRedTeam/README.md)
- [Linux持久化全景/](Linux持久化全景/README.md)
- [Windows启动链全景/](Windows启动链全景/README.md)
- [macOS持久化/](macOS持久化/README.md)
- [代码卡/](代码卡/README.md)
- [命令卡/](命令卡/README.md)
- [Linux-cron与systemd服务-T1053.003-T1543.002.md](Linux-cron与systemd服务-T1053.003-T1543.002.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [WMI事件订阅与COM劫持-T1546.003-015.md](WMI事件订阅与COM劫持-T1546.003-015.md)
- [Windows计划任务与系统服务-T1053.005-T1543.003.md](Windows计划任务与系统服务-T1053.005-T1543.003.md)
- [Winlogon与ActiveSetup-T1547.004-014.md](Winlogon与ActiveSetup-T1547.004-014.md)
- [注册表Run键与启动目录-T1547.001.md](注册表Run键与启动目录-T1547.001.md)
- [账户与凭据操纵-T1098.md](账户与凭据操纵-T1098.md)
- [账户创建-T1136.md](账户创建-T1136.md)

<!-- kb-navigation:end -->
