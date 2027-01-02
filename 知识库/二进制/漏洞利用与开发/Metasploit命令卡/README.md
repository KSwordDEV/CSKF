# Metasploit 命令卡（R-MSF）

本目录把 [RED-HANDOFF](../../../../RED-HANDOFF.md) 第九节「命令卡：Metasploit 工具链」的 25 条任务（R-MSF-01 至 R-MSF-25）落成完整可复制语句。命令统一用占位符（`<TARGET_IP>`、`<TARGET_PORT>`、`<LHOST>`、`<LPORT>`、`<SESSION_ID>` 等），不写真实目标或真实凭据；参数释义写在语句行内注释，具体选项以 `msfconsole -h` / `msfvenom -h` 为准。

## 证据状态与靶场说明

- 本批卡片在 Kali GNU/Linux Rolling 2026.3（WSL2）的本地授权靶场执行，原始输出保存在 `work/redteam/lab-20261224/raw/run1.txt`–`run14.txt`（本地，被 `.gitignore` 忽略）。靶场全部在 `127.0.0.1` 内操作，未访问外部目标。
- 靶场内容：本地 Flask 服务（`127.0.0.1:8080`，`app.py` 来自 `work/redteam/lab-20261221/`）、`msfconsole 6.5.7-dev`（`msfdb init` 后用 postgresql 连接）、`msfvenom` 生成 ELF/raw/exe/脚本等格式载荷、`exploit/multi/handler` 监听回连、shell 会话与 Meterpreter 会话、`portfwd` 端口转发、`post/linux/gather/*` 后渗透模块、`route` 路由表。
- 本机环境限制（影响证据状态）：`msfdb` 需 root 执行；`msfconsole` 在 WSL 中启动到 handler 监听约 70–90 秒，rc 脚本需留足等待；WSL 内无 OpenCL/CUDA；Meterpreter `getprivs` 在 x64/linux 不支持；`post/linux/gather/enum_system` 超时被 SIGTERM；`-x` 引号内多行在 PowerShell→WSL 传递时会丢换行，故统一用 `.rc` 文件 + `-r`。
- 每条卡开头写明「证据状态」：`靶场实测` 附 raw 文件行号；未执行或依赖外部环境的条目标注 `文档核对`。

## 实测得到的判读要点

- `msfconsole -n` 表示不连数据库（输出 `No database driver installed.`）；数据库初始化要 root 跑 `msfdb init`，之后普通用户 `msfconsole` 可连 postgresql（`db_status` → `Connected to msf. Connection type: postgresql.`）。
- `msfconsole` 启动慢（WSL 下 ~70–90 秒），在外层用 `ss -lnt | grep -q ':<LPORT> '` 轮询确认 handler 已监听后再投放 payload，比固定 `sleep` 可靠。
- 带活动会话退出需 `exit -y`。
- `sessions -l` 无会话时 `sessions -k 1` 报 `Invalid session identifier: 1`。
- auxiliary 模块 `check` 报 `This module does not support check.`；exploit 缺 `RHOSTS` 报 `Msf::OptionValidateError One or more options failed to validate: RHOSTS.`；目标不可达时 auxiliary 仍打印 `Auxiliary module execution completed`，退出码不代表成功。
- `unset` 全局变量会警告仍沿用全局值，建议 `set --clear` 或 `unsetg`。
- Meterpreter 会话建立时控制台打印 `Sending stage (... bytes) to ...`；`portfwd add -l` 不能写 `addr:port` 形式（会报 `Rex::BindFailed`）；`upload` 本地路径按 WSL 内路径（`/mnt/e/...`）而非 `/tmp/...`。

## 命令卡索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-MSF-01 | [启动与工作区.md](启动与工作区.md) | 版本、无库/资源脚本启动、`msfdb` 状态；`workspace`、`db_nmap`/`--save`、`db_import`、`save` 与 msfdb 用户差异 | 靶场实测；工作区/数据库命令为文档核对 |
| R-MSF-02 | [搜索与模块信息.md](搜索与模块信息.md) | `search` 过滤、`use`/`info`/`show options` | 靶场实测 |
| R-MSF-03 | [目标与参数.md](目标与参数.md) | `set`/`setg`/`unset`、`RHOSTS`/`RPORT`、批量目标与线程 | 靶场实测 |
| R-MSF-04 | [执行模块.md](执行模块.md) | `check`、`run`/`exploit`、`-j`、超时与失败输出 | 靶场实测 |
| R-MSF-05 | [Payload选择.md](Payload选择.md) | staged 与 stageless、Windows/Linux、meterpreter 与 shell | 靶场实测（结构）+ 文档核对 |
| R-MSF-06 | [监听Handler.md](监听Handler.md) | `exploit/multi/handler`、`ExitOnSession`、后台监听、端口占用 | 靶场实测 |
| R-MSF-07 | [会话管理.md](会话管理.md) | `sessions`/`-i`/`-k`、后台切换、会话编号与日志 | 靶场实测 |
| R-MSF-08 | [路由与代理.md](路由与代理.md) | `route`、`socks_proxy`、`portfwd`、`autoroute` | 靶场实测 |
| R-MSF-09 | [msfvenom基础.md](msfvenom基础.md) | `-p`/`-f`/`-o`、LHOST/LPORT、架构与文件类型 | 靶场实测 |
| R-MSF-10 | [msfvenom格式.md](msfvenom格式.md) | `exe`/`elf`/`raw`/`c`/`python`/`powershell`/`bash` | 靶场实测 |
| R-MSF-11 | [msfvenom编码.md](msfvenom编码.md) | `-e`/`-i`/`-b`、`--smallest`、编码器与检测影响 | 靶场实测 |
| R-MSF-12 | [载荷检查.md](载荷检查.md) | `file`/`checksec`/`strings`、入口结构、加载失败原因 | 靶场实测 |
| R-MSF-13 | [辅助扫描模块.md](辅助扫描模块.md) | 端口扫描、服务枚举、爆破模块选择与 safe/aggressive | 靶场实测 |
| R-MSF-14 | [Meterpreter基础.md](Meterpreter基础.md) | `sysinfo`/`getuid`/`ipconfig`/`ps`/`pwd`/`ls`/`cat` | 靶场实测 |
| R-MSF-15 | [Meterpreter文件.md](Meterpreter文件.md) | `download`/`upload`、路径限制、失败原因 | 靶场实测 |
| R-MSF-16 | [Meterpreter提权.md](Meterpreter提权.md) | `getsystem`/`getprivs`/本地提权模块入口 | 靶场实测（getprivs 不支持）+ 文档核对 |
| R-MSF-17 | [Meterpreter凭据.md](Meterpreter凭据.md) | `hashdump`/`kiwi`/`screenshot`/`webcam_snap` 前提与日志 | 文档核对 |
| R-MSF-18 | [Meterpreter网络.md](Meterpreter网络.md) | `portfwd`/`route`/`arp_scanner`、命令桥 | 靶场实测（portfwd/route） |
| R-MSF-19 | [后渗透模块.md](后渗透模块.md) | `post/linux/gather/*` 等模块选择与输出解读 | 靶场实测 |
| R-MSF-20 | [进程迁移.md](进程迁移.md) | `migrate` 选择、权限要求、失败原因与恢复 | 文档核对 |
| R-MSF-21 | [持久化模块.md](持久化模块.md) | 计划任务/服务/启动项模块、残留清理与检测 | 文档核对 |
| R-MSF-22 | [资源脚本.md](资源脚本.md) | `.rc` 结构、`-r` 批量执行、变量与错误处理 | 靶场实测 |
| R-MSF-23 | [日志与证据.md](日志与证据.md) | `spool`、`notes`/`loot`/`creds` 列表与清理 | 靶场实测（notes/loot/creds） |
| R-MSF-24 | [版本与依赖.md](版本与依赖.md) | Ruby/gem 依赖、模块加载错误、payload 缺失排查 | 靶场实测（版本/帮助）+ 文档核对 |
| R-MSF-25 | [失败判读.md](失败判读.md) | 不可达、参数缺失、payload 不匹配、反连失败回显对照 | 靶场实测 |

## 失败输出与判读

各卡在「失败输出与下一分支」小节给出实测错误原文、成因与下一步；共性原则：先区分**启动时序**（handler 未监听就投放 payload → `No active sessions.`）、**参数缺失**（`Msf::OptionValidateError`）与**环境限制**（`msfdb` 需 root、无 OpenCL、Meterpreter 类型不支持某命令）。

## 对应检测观测

- 回连型载荷会在目标侧产生外连 TCP 会话与持续监听进程的父子关系；Meterpreter stage 为大块私有可执行内存（`Sending stage`）。
- 落地文件（`msfvenom -o` 生成的 ELF/EXE/脚本）是静态检测对象；`post/*/gather` 的大量文件读取会在主机审计日志留下痕迹。

## 相关

- 上级：[漏洞利用与开发](../README.md)
- Shellcode 与载荷基础：[Shellcode命令卡](../Shellcode命令卡/README.md)
- 漏洞利用基础：[漏洞利用基础](../漏洞利用基础/README.md)
- 进程注入与内存执行：[进程注入家族](../../../检测响应/内存与执行环境/进程注入家族/README.md)

## 来源与许可

- Metasploit Framework 6.5.7-dev、msfvenom、PostgreSQL 在 Kali GNU/Linux Rolling 2026.3 实测；Metasploit Framework 为 BSD-3-Clause（Rapid7）。
- 靶场配置、脚本与原始输出在 `work/redteam/lab-20261224/`（本地，被 `.gitignore` 忽略）。

<!-- kb-navigation:start -->

- [Meterpreter凭据.md](Meterpreter凭据.md)
- [Meterpreter基础.md](Meterpreter基础.md)
- [Meterpreter提权.md](Meterpreter提权.md)
- [Meterpreter文件.md](Meterpreter文件.md)
- [Meterpreter网络.md](Meterpreter网络.md)
- [Payload选择.md](Payload选择.md)
- [msfvenom基础.md](msfvenom基础.md)
- [msfvenom格式.md](msfvenom格式.md)
- [msfvenom编码.md](msfvenom编码.md)
- [会话管理.md](会话管理.md)
- [后渗透模块.md](后渗透模块.md)
- [启动与工作区.md](启动与工作区.md)
- [失败判读.md](失败判读.md)
- [执行模块.md](执行模块.md)
- [持久化模块.md](持久化模块.md)
- [搜索与模块信息.md](搜索与模块信息.md)
- [日志与证据.md](日志与证据.md)
- [版本与依赖.md](版本与依赖.md)
- [监听Handler.md](监听Handler.md)
- [目标与参数.md](目标与参数.md)
- [资源脚本.md](资源脚本.md)
- [路由与代理.md](路由与代理.md)
- [载荷检查.md](载荷检查.md)
- [辅助扫描模块.md](辅助扫描模块.md)
- [进程迁移.md](进程迁移.md)

<!-- kb-navigation:end -->
