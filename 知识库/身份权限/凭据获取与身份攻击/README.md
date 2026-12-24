# 凭据获取与身份攻击

本主题归档 Atomic Red Team（Red Canary, Inc.，MIT）中与操作系统凭据转储、文件与历史记录中的凭据、浏览器与密码管理器凭据、Kerberos 票据与哈希传递、口令猜测与喷洒、云身份滥用相关的 14 个技术目录的 YAML 测试定义与 Markdown 文档，并补写中文注释。上游原文按原相对路径保存在 [AtomicRedTeam/](AtomicRedTeam/README.md) 下，不改写；所有 YAML 与命令只作为阅读与检测规则设计材料，本库没有执行它们，也没有保存任何真实凭据、私钥或密钥材料。

## 主题文档

| 文档 | 覆盖技术 | 内容 |
| --- | --- | --- |
| [LSASS内存转储-T1003.001.md](LSASS内存转储-T1003.001.md) | T1003.001 | ProcDump `-ma`、comsvcs MiniDump、Mimikatz 离线解析，其余 11 个原子索引 |
| [SAM与LSA机密-T1003.002-004.md](SAM与LSA机密-T1003.002-004.md) | T1003.002、T1003.004 | `reg save` 三配置单元、esentutl `/vss` 复制、PsExec `-s` 导出 LSA 机密 |
| [NTDS目录数据库提取-T1003.003.md](NTDS目录数据库提取-T1003.003.md) | T1003.003 | vssadmin 卷影副本、从快照复制 NTDS.dit 与 SYSTEM、ntdsutil IFM、WMI 创建快照 |
| [文件与历史记录凭据搜索-T1552.md](文件与历史记录凭据搜索-T1552.md) | T1552.001、T1552.003、T1552.004 | grep 搜索、unattend.xml、DPAPI 凭据目录、.env 查找、bash 历史筛选、SSH/TLS 私钥文件查找 |
| [浏览器与密码管理器凭据-T1555.003-005.md](浏览器与密码管理器凭据-T1555.003-005.md) | T1555.003、T1555.005 | esentutl 复制 Chrome Login Data、macOS sqlite3 只读查询、Safari Cookie、KeePass 库查找（Linux/PowerShell） |
| [Kerberoasting与哈希传递-T1558.003-T1550.002.md](Kerberoasting与哈希传递-T1558.003-T1550.002.md) | T1558.003、T1550.002 | setspn 枚举、PowerShell 申请 TGS、批量申请、Rubeus kerberoast、Mimikatz PtH、crackmapexec |
| [口令猜测与喷洒-T1110.md](口令猜测与喷洒-T1110.md) | T1110.001、T1110.003 | net use 猜口令与喷洒、kerbrute bruteuser 与 passwordspray，其余原子索引 |
| [云账户与服务账号滥用-T1078.004.md](云账户与服务账号滥用-T1078.004.md) | T1078.004 | GCP 服务账号与密钥、Azure 自动化 Runbook、GCP 自定义角色 |

## 已归档的上游技术

| 技术 | 名称 | 原子数 | YAML 行数 | 上游原文 |
| --- | --- | --- | --- | --- |
| T1003.001 | LSASS Memory | 14 | 433 | [yaml](AtomicRedTeam/atomics/T1003.001/T1003.001.yaml) / [md](AtomicRedTeam/atomics/T1003.001/T1003.001.md) |
| T1003.002 | Security Account Manager | 8 | 193 | [yaml](AtomicRedTeam/atomics/T1003.002/T1003.002.yaml) / [md](AtomicRedTeam/atomics/T1003.002/T1003.002.md) |
| T1003.003 | NTDS | 11 | 326 | [yaml](AtomicRedTeam/atomics/T1003.003/T1003.003.yaml) / [md](AtomicRedTeam/atomics/T1003.003/T1003.003.md) |
| T1003.004 | LSA Secrets | 2 | 49 | [yaml](AtomicRedTeam/atomics/T1003.004/T1003.004.yaml) / [md](AtomicRedTeam/atomics/T1003.004/T1003.004.md) |
| T1552.001 | Credentials In Files | 32 | 637 | [yaml](AtomicRedTeam/atomics/T1552.001/T1552.001.yaml) / [md](AtomicRedTeam/atomics/T1552.001/T1552.001.md) |
| T1552.003 | Shell History | 4 | 104 | [yaml](AtomicRedTeam/atomics/T1552.003/T1552.003.yaml) / [md](AtomicRedTeam/atomics/T1552.003/T1552.003.md) |
| T1552.004 | Private Keys | 17 | 472 | [yaml](AtomicRedTeam/atomics/T1552.004/T1552.004.yaml) / [md](AtomicRedTeam/atomics/T1552.004/T1552.004.md) |
| T1555.003 | Credentials from Web Browsers | 18 | 614 | [yaml](AtomicRedTeam/atomics/T1555.003/T1555.003.yaml) / [md](AtomicRedTeam/atomics/T1555.003/T1555.003.md) |
| T1555.005 | Password Managers | 5 | 182 | [yaml](AtomicRedTeam/atomics/T1555.005/T1555.005.yaml) / [md](AtomicRedTeam/atomics/T1555.005/T1555.005.md) |
| T1558.003 | Kerberoasting | 7 | 176 | [yaml](AtomicRedTeam/atomics/T1558.003/T1558.003.yaml) / [md](AtomicRedTeam/atomics/T1558.003/T1558.003.md) |
| T1110.001 | Password Guessing | 8 | 301 | [yaml](AtomicRedTeam/atomics/T1110.001/T1110.001.yaml) / [md](AtomicRedTeam/atomics/T1110.001/T1110.001.md) |
| T1110.003 | Password Spraying | 9 | 321 | [yaml](AtomicRedTeam/atomics/T1110.003/T1110.003.yaml) / [md](AtomicRedTeam/atomics/T1110.003/T1110.003.md) |
| T1550.002 | Pass the Hash | 3 | 116 | [yaml](AtomicRedTeam/atomics/T1550.002/T1550.002.yaml) / [md](AtomicRedTeam/atomics/T1550.002/T1550.002.md) |
| T1078.004 | Cloud Accounts | 3 | 179 | [yaml](AtomicRedTeam/atomics/T1078.004/T1078.004.yaml) / [md](AtomicRedTeam/atomics/T1078.004/T1078.004.md) |

原子数合计 141 个，均为上游 YAML 中的 `atomic_tests` 条目。T1003.005–T1003.008（缓存域凭据、DLT、ProcDump 变体等）与 T1558 的其他子技术未在本批选定范围内。

## 目录结构

- `AtomicRedTeam/LICENSE.txt`、`AtomicRedTeam/README.md`：上游仓库根文件，原样保存。
- `AtomicRedTeam/atomics/T<编号>/`：每个技术的 `T<编号>.yaml` 与 `T<编号>.md`。
- `SHA256SUMS.txt`：`AtomicRedTeam/` 下每个文件的 SHA-256 与相对路径，共 30 条，取得日期 2026-12-20，对应提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`。
- 中文注释放在本目录根部，文件名标注覆盖的 ATT&CK 技术编号。

## 选择与排除范围

- 选定：上表 14 个技术目录的 `.yaml` 与 `.md`，覆盖 Windows 本地凭据数据库、Linux/macOS 文件与历史、浏览器与密码管理器、域 Kerberos 与 NTLM、口令猜测/喷洒以及云身份。
- 排除：所有 `bin/`、`src/` 文件，包括 `T1555.003/bin/WebBrowserPassView.exe` 与 `.cfg`、`T1003.001/src/Out-Minidump.ps1`、`T1003.003/src/diskshadow.txt`、`T1098.001/bin/aws_secret.sh`、`T1110.001/src/*.sh` 与口令表、`T1110.003/src/*.txt`、`T1552.005`/`T1555.003/src` 下的测试数据库样本（`Login Data`、`key4.db`、`logins.json`）等。注释中已标注这些文件被哪个原子引用。
- 归档内容经扫描不含 `-----BEGIN ... PRIVATE KEY-----` 私钥块、AWS 访问密钥 ID、GitHub 令牌、JWT 或 Slack 令牌形态的字符串；YAML 中的口令、用户名、NTLM 哈希串均为上游测试占位值。上游 `T1552.004` 的默认 `optional_flags` 与 `T1110.001`/`T1110.003` 的 `src/` 属于“运行后产生敏感输出”的定义，归档保留了 YAML 原文但未保存任何运行产物。
- 单文件上限 5 MB；本主题实际最大文件为 `T1552.001.yaml`（约 24 KB）。

## 使用与检测关联

注释文档的“预期观察”“检测线索”来自阅读 YAML 与公开事件文档的推断，不是本机实测；口令猜测、Kerberos 与 NTLM 相关原子会真实发出认证请求并可能锁定账户，只能在隔离环境按单独授权验证。检测侧可继续阅读：

- [Windows 审计证据](../../检测响应/Windows审计证据/README.md)：4624、4625、4648、4768、4769、4776、4720、4732 等事件字段。
- [Sigma 规则](../../检测响应/Sigma规则/README.md)：失败登录关联、进程创建筛选与跨平台规则写法。
- [Sysmon 日志采集](../../检测响应/Sysmon日志采集/模块化Sysmon检测配置-olafhartong/README.md)：进程访问 LSASS、文件创建与命令行。
- [YARA 文件规则](../../检测响应/YARA文件规则/README.md)：DLL、转储与工具二进制特征。
- [数字取证](../../数字取证/README.md)、[数字取证/Windows 痕迹](../../数字取证/Windows痕迹/README.md)。
- [Linux 审计规则与说明](../../Linux/审计日志/Linux审计规则与说明-Neo23x0/README.md)、[osquery 主机查询](../../检测响应/osquery主机查询/README.md)：文件读取与 execve 观测。
- [身份权限/ActiveDirectory 目录](../../身份权限/ActiveDirectory目录/README.md)、[身份权限/最小权限](../../身份权限/最小权限/README.md)。
- 相邻主题：[持久化与启动链](../../检测响应/持久化与启动链/README.md)。
- 命令卡：[补充工具/README.md](命令卡/补充工具/README.md)（kerbrute/medusa/hydra/patator/crowbar/netcat/socat/ligolo/chisel/proxychains/sshuttle/frp/gost/DNS隧道/sslh/ssh-audit/出口验证）、[身份命令卡/README.md](命令卡/身份命令卡/README.md)、[凭据命令卡/README.md](命令卡/凭据命令卡/README.md)（LSASS 转储、SAM 与 LSA、DPAPI 与浏览器、Kerberos 票据、Linux 本地凭据）、[提权命令卡/README.md](命令卡/提权命令卡/README.md)（Linux 权限枚举、systemd/PAM、内核与容器、Windows 令牌与 UAC、服务与任务权限；R-PE-01..03/06..08 提权深化）、[代码卡/README.md](代码卡/README.md)（R-PE-04/05 提权漏洞与 Linux 新链核对脚本）、[后渗透命令卡/README.md](后渗透命令卡/README.md)（Windows/Linux 后渗透 28 张场景卡）。

## 来源、许可与版本

- 发布者：Red Canary, Inc.；仓库 <https://github.com/redcanaryco/atomic-red-team>；固定提交 `a0e3f9bc69fed2fd711bd1f1aa87a40c33482fe6`；取得日期 2026-12-20。
- 许可：MIT，许可全文保留在 [AtomicRedTeam/LICENSE.txt](AtomicRedTeam/LICENSE.txt)（Copyright (c) 2018 Red Canary, Inc.）。原文未改写；中文注释与整理部分为本库补写。
- 统一来源说明见 [AtomicRedTeam-持久化与凭据.md](../../参考资料/来源说明/红队与对抗/AtomicRedTeam-持久化与凭据.md)。

<!-- kb-navigation:start -->

- [ADCS与PKI攻击/](ADCS与PKI攻击/README.md)
- [AtomicRedTeam/](AtomicRedTeam/README.md)
- [DPAPI与浏览器凭据/](DPAPI与浏览器凭据/README.md)
- [Kerberos攻击族/](Kerberos攻击族/README.md)
- [LSASS保护与凭据读取/](LSASS保护与凭据读取/README.md)
- [NTLM与认证中继/](NTLM与认证中继/README.md)
- [代码卡/](代码卡/README.md)
- [令牌与权限模型/](令牌与权限模型/README.md)
- [企业身份与信任关系/](企业身份与信任关系/README.md)
- [口令攻击与凭据复用/](口令攻击与凭据复用/README.md)
- [后渗透命令卡/](后渗透命令卡/README.md)
- [命令卡/](命令卡/README.md)
- [Kerberoasting与哈希传递-T1558.003-T1550.002.md](Kerberoasting与哈希传递-T1558.003-T1550.002.md)
- [LSASS内存转储-T1003.001.md](LSASS内存转储-T1003.001.md)
- [NTDS目录数据库提取-T1003.003.md](NTDS目录数据库提取-T1003.003.md)
- [SAM与LSA机密-T1003.002-004.md](SAM与LSA机密-T1003.002-004.md)
- [SHA256SUMS.txt](SHA256SUMS.txt)
- [云账户与服务账号滥用-T1078.004.md](云账户与服务账号滥用-T1078.004.md)
- [口令猜测与喷洒-T1110.md](口令猜测与喷洒-T1110.md)
- [文件与历史记录凭据搜索-T1552.md](文件与历史记录凭据搜索-T1552.md)
- [浏览器与密码管理器凭据-T1555.003-005.md](浏览器与密码管理器凭据-T1555.003-005.md)

<!-- kb-navigation:end -->
