# 提权命令卡（R-CRD-06..12 与 R-CRD-09..12）

本目录收录 `RED-HANDOFF.md`「九、命令卡：凭据获取与本地提权」中 Linux 与 Windows 本地权限枚举/提权线索的 7 张命令卡。Linux 侧在 Kali Rolling 2026.3（WSL2，内核 6.18.33.2-microsoft-standard-WSL2）以 root 身份检查；Windows 侧在宿主机管理员高完整性会话（Windows 10 Pro for Workstations 10.0.19045.7943）检查。全部为只读枚举与配置核对，未执行任何提权利用，未修改服务、任务或 UAC 配置。

## 索引

| 编号 | 命令卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-CRD-06 | [Linux权限枚举.md](Linux权限枚举.md) | `sudo -l` 与 sudoers.d、34 个 SUID、SGID、`getcap` 4 项、world-writable 误报 | 靶场实测 |
| R-CRD-07 | [systemd与PAM.md](systemd与PAM.md) | 可写 unit/配置、8 个定时器、PAM 文件属主、cron.d 清单 | 靶场实测 |
| R-CRD-08 | [Linux内核与容器.md](Linux内核与容器.md) | uname/CapEff、docker/containerd socket 与组、unshare 与 max_user_namespaces | 靶场实测 |
| R-CRD-09 | [Windows令牌.md](Windows令牌.md) | `whoami /all` 25 特权、High 完整性标签、`runas /trustlevel` 降权对比、进程属主 | 靶场实测 |
| R-CRD-10 | [UAC绕过.md](UAC绕过.md) | UAC 注册表 5 项、6 个 autoElevate 清单 | 配置与清单实测；利用命令未执行 |
| R-CRD-11 | [服务与安装器.md](服务与安装器.md) | 未加引号路径过滤、`accesschk -uwc *`、spoolsv 权限、AlwaysInstallElevated | 靶场实测（只读） |
| R-CRD-12 | [任务与COM.md](任务与COM.md) | 256 个任务与动作、任务文件 ACL、COM LocalServer32 抽样 | 靶场实测（只读） |
| R-PE-01 | [Potato家族.md](Potato家族.md) | SeImpersonate 版本矩阵与 JuicyPotato/PrintSpoofer/GodPotato/RoguePotato/EfsPotato/SweetPotato 前提、补丁与失败输出 | 靶场实测 |
| R-PE-02 | [特权与备份.md](特权与备份.md) | SeBackup/SeRestore/SeTakeOwnership/SeManageVolume/SeDebug 权限、复制读取路径与检测 | 靶场实测 |
| R-PE-03 | [服务与ACL.md](服务与ACL.md) | 弱服务/注册表 ACL、未加引号路径、AlwaysInstallElevated、DLL 劫持、UAC COM 清单与 AppDomainManager | 靶场实测 |
| R-PE-04 | [漏洞与中继提权.md](../../代码卡/漏洞与中继提权.md) | PrintNightmare、HiveNightmare、PetitPotam、KrbRelayUp 前提与检测；代码卡 | 文档核对 |
| R-PE-05 | [Linux新链.md](../../代码卡/Linux新链.md) | CVE-2025-6018/6019、CVE-2023-4911、Dirty Pipe、CVE-2024-1086、overlayfs、sudo CVE-2025-32462/63；代码卡 | 文档核对 |
| R-PE-06 | [云IAM提权.md](云IAM提权.md) | AWS PassRole/策略版本/信任策略/联盟令牌；Entra 应用凭据；Azure RBAC 与托管身份；GCP actAs/setIamPolicy | 靶场实测 |
| R-PE-07 | [K8s提权.md](K8s提权.md) | RBAC escalate/bind/impersonate、nodes/proxy、kubelet 10250、etcd、特权容器与宿主挂载；clusterrolebinding/apply/describe/cp 落地（R-KALI-210 补写） | 靶场实测；文档核对（R-KALI-210 补写） |
| R-PE-08 | [检测与修复映射.md](检测与修复映射.md) | 事件 ID/日志、文件与注册表痕迹、失败原因、修复回滚验证与检测规则对照 | 文档核对 |
| R-KALI-190 | [SUID二进制提权.md](SUID二进制提权.md) | SUID/SGID 枚举与 GTFOBins 高频条目（find/bash/python/env/tar/vi/cp/mv）的授权核对与失败边界 | 文档核对 |
| R-KALI-189 | [sudo允许列表命令提权.md](sudo允许列表命令提权.md) | `sudo -l`/`-l -l`/`-V` 判读与 GTFOBins sudo 高频条目（find/vi/mawk/perl/python/tar/zip/env/less/man/git）的失败边界 | 文档核对 |
| R-KALI-192 | [Windows自动化枚举提权脚本.md](Windows自动化枚举提权脚本.md) | Seatbelt、winPEAS、PowerUp、SharpUp 的固定版本调用、参数与失败边界 | 文档核对 |

## 实测环境与证据

- 原始输出：`work/redteam/lab-20261234/raw/run_w1.txt`..`run_w4.txt`（Windows）、`run_k1.txt`..`run_k3.txt`（Kali），位于本地且被 `.gitignore` 忽略。
- 工具版本：accesschk 6.15、sigcheck 2.93（Sysinternals）；`find`、`getcap`、`sudo`、`unshare`、`docker` 28.5.2、`ctr` 2.1.9（Kali 2026.3）。
- 卡片中的账户名、SID 来自本机实测样本；不包含口令或哈希。
- R-KALI-190 的 `SUID二进制提权.md` 为文档核对：依据库内 GTFOBins 固定提交与工具 man 页整理，未在真实主机执行提权；SUID 条目需在授权靶场按 `id`、`findmnt` 与实际输出复核。
- R-KALI-189 的 `sudo允许列表命令提权.md` 为文档核对：依据库内 GTFOBins 固定提交与 sudo 1.9.17p2 man 页整理，未在真实主机执行 sudo 提权；实际规则需在授权靶场用 `sudo -l` 复核。
- R-KALI-192 的 `Windows自动化枚举提权脚本.md` 为文档核对：依据库内 Seatbelt v1.2.1 README 与 PEASS-ng/PowerSploit/SharpUp 固定提交整理，未在真实主机运行；工具参数与输出需在授权靶场复核。

## 相关

- 机制正文：[令牌与权限模型](../../令牌与权限模型/README.md)、[口令攻击与凭据复用](../../口令攻击与凭据复用/README.md)
- 相邻命令卡：[凭据命令卡/README.md](../凭据命令卡/README.md)、[身份命令卡/README.md](../身份命令卡/README.md)、[补充工具/README.md](../补充工具/README.md)
- 检测规则：[Windows审计证据](../../../../检测响应/Windows审计证据/README.md)、[持久化与启动链](../../../../检测响应/持久化与启动链/README.md)、[Sysmon日志采集](../../../../检测响应/Sysmon日志采集/README.md)
- 系统命令：[Linux/操作命令卡](../../../../Linux/操作命令卡/README.md)

## 来源与许可

- 各工具许可按上游：Sysinternals 工具（Microsoft 许可）、Kali 预装工具（各自上游许可，如 GPL/MIT/BSD）。
- 项目自行补写；靶场输出在 `work/redteam/lab-20261234/raw/`。
- `SUID二进制提权.md` 依据库内 GTFOBins（提交 `acd52462`，GPL-3.0）与 findutils 4.11.0、bash 5.3、GNU tar 1.35、coreutils 9.12 对照，未执行提权；命令只限授权靶场。
- `sudo允许列表命令提权.md` 依据库内 GTFOBins（提交 `acd52462`，GPL-3.0）与 Kali `sudo 1.9.17p2-14` man 页（deb SHA-256 `089fa83b51fb23a7e50b5f93b978fc695097e18134a2b802ef265cf093c836a3`）核对，未执行提权；命令只限授权靶场。
- `Windows自动化枚举提权脚本.md` 依据库内 Seatbelt v1.2.1 README（源码提交 `392171df`，BSD-3-Clause）、PEASS-ng release `20261231-ef747286`、PowerSploit `d943001a` 与 SharpUp `8a757917` 的 README/源码核对，未执行；命令只限授权靶场。

<!-- kb-navigation:start -->

- [K8s提权.md](K8s提权.md)
- [Linux内核与容器.md](Linux内核与容器.md)
- [Linux权限枚举.md](Linux权限枚举.md)
- [Potato家族.md](Potato家族.md)
- [SUID二进制提权.md](SUID二进制提权.md)
- [UAC绕过.md](UAC绕过.md)
- [Windows令牌.md](Windows令牌.md)
- [sudo允许列表命令提权.md](sudo允许列表命令提权.md)
- [Windows自动化枚举提权脚本.md](Windows自动化枚举提权脚本.md)
- [systemd与PAM.md](systemd与PAM.md)
- [云IAM提权.md](云IAM提权.md)
- [任务与COM.md](任务与COM.md)
- [服务与ACL.md](服务与ACL.md)
- [服务与安装器.md](服务与安装器.md)
- [检测与修复映射.md](检测与修复映射.md)
- [特权与备份.md](特权与备份.md)

<!-- kb-navigation:end -->
