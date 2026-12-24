# Linux 与云提权索引（TA0004，R-PRIV-02）

范围：以 MITRE ATT&CK Enterprise `v20.2` 的 `TA0004 Privilege Escalation` 为基准，整理 Linux 本地提权（sudo、SUID/SGID、capabilities、PAM、内核与容器逃逸）与云身份提权（云账号、IAM 角色链、临时提权、Kubernetes）两条主线，并指向库内 `R-LNX2`、`R-CLD3`、`R-PE` 命令卡与代码卡。适用前提是书面授权的隔离靶场、自建测试租户或本地模拟端点；不提供针对真实第三方主机或云账号的提权步骤。占位符统一为 `<TARGET_HOST>`、`<TARGET_USER>`、`<PATH>`、`<SERVICE_NAME>`、`<ROLE_ARN>`、`<TENANT_ID>`、`<PROJECT_ID>`，示例仅用 `192.0.2.0/24`、`lab.test`。

证据状态：**静态摘录**。本文只摘录 MITRE ATT&CK 官方页面静态文本与库内既有命令卡/代码卡索引；未在本机执行任何提权利用、未修改 sudoers/PAM/SUID 配置、未访问真实云账号。

## 1. TA0004 战术定义与 Linux/云相关父技术

上游 [TA0004.html](上游原文/文档/TA0004.html) 原文：「Privilege Escalation consists of techniques that adversaries use to gain higher-level permissions on a system or network. Adversaries can often enter and explore a network with unprivileged access but require elevated permissions to follow through on their objectives. Common approaches are to take advantage of system weaknesses, misconfigurations, and vulnerabilities.」

与本目录相关的父技术/子技术：`T1548` Abuse Elevation Control Mechanism（`.001` Setuid and Setgid、`.003` Sudo and Sudo Caching、`.004` Elevated Execution with Prompt、`.005` Temporary Elevated Cloud Access、`.006` TCC Manipulation）、`T1068` Exploitation for Privilege Escalation、`T1556` Modify Authentication Process（`.003` Pluggable Authentication Modules）、`T1611` Escape to Host、`T1078` Valid Accounts（`.004` Cloud Accounts）、`T1098` Account Manipulation（`.001` Additional Cloud Credentials、`.003` Additional Cloud Roles）。`T1543.002` Systemd Service、`T1546.004` Unix Shell Configuration Modification、`T1574.006` Dynamic Linker Hijacking 等同时属于持久化/执行战术，写卡时按实际行为回填。

## 2. Linux 本地提权线

### 2.1 SUID/SGID 与文件能力（T1548.001）

上游 [T1548.001.html](上游原文/文档/T1548.001.html) 原文：「On Linux or macOS, when the setuid or setgid bits are set for an application binary, the application will run with the privileges of the owning user or group respectively. ... Instead of creating an entry in the sudoers file, a program can be given setuid or setgid permissions.」检测策略 `DET0110` / `AN0307`–`AN0308` 关注 `chmod` 设置 setuid/setgid 位后出现 `EUID != UID` 的特权执行，尤其是用户可写或异常路径。文件能力位（capabilities）在 ATT&CK 页面中与权限边界同属提权面，库内按 GTFOBins/linPEAS 静态阅读整理。

库内落点：[SUID与capabilities.md](../../知识库/Linux/Linux攻击面/命令卡/SUID与capabilities.md)（R-LNX2-03，SUID/SGID、`getcap` 与进程能力状态）、[本地枚举.md](../../知识库/Linux/Linux攻击面/命令卡/本地枚举.md)（R-LNX2-01，发行版/内核/账户/提权面基线）、[Linux 提权/机制与源码拆解.md](../../知识库/Linux/Linux与内核攻防/Linux提权/机制与源码拆解.md)（GTFOBins 条目、SUID 与能力位枚举注释）、[Linux 提权/检测映射.md](../../知识库/Linux/Linux与内核攻防/Linux提权/检测映射.md)。

### 2.2 sudo 与 polkit（T1548.003）

上游 [T1548.003.html](上游原文/文档/T1548.003.html) 原文：「Within Linux and MacOS systems, sudo (sometimes referred to as "superuser do") allows users to perform commands from terminals with elevated privileges and to control who can perform these commands on the system. ... Since sudo was made for the system administrator, it has a number of configuration options that are useful for establishing and deleting accounts, setting passwords, and other tasks.」检测策略 `DET0052` / `AN0142`–`AN0143` 关注 `sudo` 后 `euid=0`、`tty_tickets` 关闭或 `timestamp_timeout` 滥用、`NOPASSWD` 配置与随后立即执行的特权命令。

库内落点：[sudo与polkit.md](../../知识库/Linux/Linux攻击面/命令卡/sudo与polkit.md)（R-LNX2-02，sudo 规则、版本、口令失败分支、pkexec 授权链）、[Linux权限枚举.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Linux权限枚举.md)（R-CRD-06，`sudo -l`、sudoers.d、SUID/SGID/getcap 与误报）、[Linux 提权/拆解注释/linPEAS-sudo配置与版本检查注释.md](../../知识库/Linux/Linux与内核攻防/Linux提权/拆解注释/linPEAS-sudo配置与版本检查注释.md)。

### 2.3 PAM 与认证过程修改（T1556）

上游 [T1556.html](上游原文/文档/T1556.html) 原文：「The authentication process is handled by mechanisms, such as the Local Security Authentication Server (LSASS) process and the Security Accounts Manager (SAM) on Windows, pluggable authentication modules (PAM) on Unix-based systems, and authorization plugins on MacOS systems, responsible for gathering, storing, and validating credentials. By modifying an authentication process, an adversary may be able to authenticate to a service or system without using Valid Accounts.」子技术 `T1556.003` Pluggable Authentication Modules；检测策略 `DET0104` / `AN0288` 关注 `/etc/pam.d/` 文件修改、未授权新 PAM 模块与访问 PAM 相关二进制的异常进程。

库内落点：[systemd与PAM.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/systemd与PAM.md)（R-CRD-07，可写 unit/配置、PAM 文件属主、cron.d 清单）、[持久化.md](../../知识库/Linux/Linux攻击面/命令卡/持久化.md)（R-LNX2-06，cron、systemd unit/timer、ld.so.preload、PAM、SSH、模块加载）、[Linux 审计日志](../../知识库/Linux/审计日志/README.md)。

### 2.4 内核漏洞与容器逃逸（T1068 / T1611）

- 上游 [T1068.html](上游原文/文档/T1068.html) 原文：「Exploitation of a software vulnerability occurs when an adversary takes advantage of a programming error in a program, service, or within the operating system software or kernel itself to execute adversary-controlled code.」检测策略 `DET0514` / `AN1420`、`AN1422` 关注易受攻击的 setuid 二进制/内核模块、`/proc/kallsyms`、`/dev/kmem` 访问与容器逃逸后的宿主交互。
- 上游 [T1611.html](上游原文/文档/T1611.html) 原文：「Adversaries may break out of a container or virtualized environment to gain access to the underlying host. This can allow an adversary access to other containerized or virtualized resources from the host level or to the host itself.」示例包括以 bind 参数挂载宿主文件系统的容器、特权容器与宿主工具执行；检测策略 `DET0219` / `AN0612`–`AN0615` 关注异常卷挂载、`docker.sock` 滥用、`unshare`/`keyctl`/`mount` 系统调用与跨命名空间进程。
- 库内落点：[内核提权核对.md](../../知识库/Linux/Linux攻击面/命令卡/内核提权核对.md)（R-LNX2-04，内核版本/编译配置/sysctl/命名空间/overlayfs/CVE 条件）、[容器逃逸.md](../../知识库/Linux/Linux攻击面/命令卡/容器逃逸.md)（R-LNX2-07，socket 权限、特权/能力、挂载、命名空间与 cgroup）、[Linux内核与容器.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Linux内核与容器.md)（R-CRD-08）、[Linux新链.md](../../知识库/身份权限/凭据获取与身份攻击/代码卡/Linux新链.md)（R-PE-05，CVE-2025-6018/6019、CVE-2023-4911、Dirty Pipe、CVE-2024-1086、overlayfs、sudo CVE-2025-32462/63；文档核对）、[容器逃逸/README.md](../../知识库/云与容器/容器与云原生/容器逃逸/README.md)。

## 3. 云身份与 Kubernetes 提权线

### 3.1 云账号、IAM 角色链与临时提权（T1078.004 / T1098 / T1548.005）

- 上游 [T1078.004.html](上游原文/文档/T1078.004.html) 原文：「Valid accounts in cloud environments may allow adversaries to perform actions to achieve Initial Access, Persistence, Privilege Escalation, or Defense Evasion. Cloud accounts are those created and configured by an organization for use by users, remote support, services, or for administration of resources within a cloud service provider or SaaS application.」检测策略 `DET0546` / `AN1503`–`AN1506` 关注异常地理/旧协议登录、超出正常范围的 IAM 变更与从未使用过的服务调用、批量下载/外部分享，以及偏离用户画像的登录模式。
- 上游 [T1098.html](上游原文/文档/T1098.html) 原文：「Account manipulation may consist of any action that preserves or modifies adversary access to a compromised account, such as modifying credentials or permission groups. ... However, account manipulation may also lead to privilege escalation where modifications grant additional privileges.」云子技术：`T1098.001` Additional Cloud Credentials、`T1098.003` Additional Cloud Roles；检测策略 `DET0096` / `AN0265`–`AN0269` 覆盖账号属性、角色与 SSO/SAML 属性变更。`T1548.005` Temporary Elevated Cloud Access 来自 [TA0004.html](上游原文/文档/TA0004.html) 子技术清单，页面未单独抓取，检测字段 **写卡时核对**。
- 库内落点：[云IAM提权.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/云IAM提权.md)（R-PE-06，AWS PassRole/策略版本/信任策略/联盟令牌、Entra 应用凭据、Azure RBAC 与托管身份、GCP actAs/setIamPolicy）、[跨账号链.md](../../知识库/云与容器/云SaaS红队/命令卡/跨账号链.md)（R-CLD3-03，STS/IAM 角色信任条件键与 AssumeRole 拒绝分支）、[身份提供方.md](../../知识库/云与容器/云SaaS红队/命令卡/身份提供方.md)（R-CLD3-04，Entra 应用注册、redirect URI、同意 scope 与应用凭据）、[元数据.md](../../知识库/云与容器/云SaaS红队/命令卡/元数据.md)（R-CLD3-01，IMDS/ECS/GCP Metadata/Azure IMDS 请求头与临时凭据）、[云持久化.md](../../知识库/云与容器/云SaaS红队/命令卡/云持久化.md)（R-CLD3-08）、[云审计日志.md](../../知识库/云与容器/云SaaS红队/命令卡/云审计日志.md)（R-CLD3-09）。

### 3.2 Kubernetes 与容器身份（T1611 / RBAC）

`T1611` Escape to Host 与 `T1098` Account Manipulation 的容器/集群子面（如 `T1098.006` Additional Container Cluster Roles）在库内按 Kubernetes RBAC、ServiceAccount、kubelet 与宿主挂载整理。库内落点：[K8s提权.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/K8s提权.md)（R-PE-07，RBAC escalate/bind/impersonate、nodes/proxy、kubelet 10250、etcd、特权容器与宿主挂载）、[K8s云身份.md](../../知识库/云与容器/云SaaS红队/代码卡/K8s云身份.md)（R-CLD3-07，ServiceAccount 云身份注解、Projected 令牌与令牌声明核对，文档核对）、[CI_OIDC.md](../../知识库/云与容器/云SaaS红队/代码卡/CI_OIDC.md)（R-CLD3-06，GitHub Actions/OIDC 信任与 workflow 权限，文档核对）、[Kubernetes 攻击面](../../知识库/云与容器/容器与云原生/Kubernetes攻击面/README.md)。

## 4. 与 R-LNX2 / R-CLD3 / R-PE 命令卡映射

| 专题 | 命令卡/代码卡 | 内容 | 证据状态 |
| --- | --- | --- | --- |
| R-LNX2-01 | [本地枚举.md](../../知识库/Linux/Linux攻击面/命令卡/本地枚举.md) | 发行版/内核/账户/提权面/计划任务/网络基线 | 靶场实测 |
| R-LNX2-02 | [sudo与polkit.md](../../知识库/Linux/Linux攻击面/命令卡/sudo与polkit.md) | sudo 规则、版本、口令失败分支、pkexec 授权链 | 靶场实测 |
| R-LNX2-03 | [SUID与capabilities.md](../../知识库/Linux/Linux攻击面/命令卡/SUID与capabilities.md) | SUID/SGID、文件能力、能力位图与进程状态 | 靶场实测 |
| R-LNX2-04/07 | [内核提权核对.md](../../知识库/Linux/Linux攻击面/命令卡/内核提权核对.md)、[容器逃逸.md](../../知识库/Linux/Linux攻击面/命令卡/容器逃逸.md) | 内核/CVE 条件、Docker/containerd 逃逸面 | 靶场实测 |
| R-LNX2-05/06/08/09/10 | [凭据材料.md](../../知识库/Linux/Linux攻击面/命令卡/凭据材料.md)、[持久化.md](../../知识库/Linux/Linux攻击面/命令卡/持久化.md)、[内核观测.md](../../知识库/Linux/Linux攻击面/命令卡/内核观测.md)、[横向.md](../../知识库/Linux/Linux攻击面/命令卡/横向.md)、[痕迹与清理.md](../../知识库/Linux/Linux攻击面/命令卡/痕迹与清理.md) | 凭据、持久化、auditd/eBPF、横向与日志残留 | 靶场实测 |
| R-CLD3-01–05 | [元数据.md](../../知识库/云与容器/云SaaS红队/命令卡/元数据.md)、[对象存储公开面.md](../../知识库/云与容器/云SaaS红队/命令卡/对象存储公开面.md)、[跨账号链.md](../../知识库/云与容器/云SaaS红队/命令卡/跨账号链.md)、[身份提供方.md](../../知识库/云与容器/云SaaS红队/命令卡/身份提供方.md)、[共享与邮箱规则.md](../../知识库/云与容器/云SaaS红队/命令卡/共享与邮箱规则.md) | 元数据、对象存储、跨账号、IdP 与共享/邮箱规则 | 靶场实测 |
| R-CLD3-06–10 | [CI_OIDC.md](../../知识库/云与容器/云SaaS红队/代码卡/CI_OIDC.md)、[K8s云身份.md](../../知识库/云与容器/云SaaS红队/代码卡/K8s云身份.md)、[云持久化.md](../../知识库/云与容器/云SaaS红队/命令卡/云持久化.md)、[云审计日志.md](../../知识库/云与容器/云SaaS红队/命令卡/云审计日志.md)、[云清理撤收.md](../../知识库/云与容器/云SaaS红队/命令卡/云清理撤收.md) | CI OIDC、K8s 云身份、持久化、审计日志与逆序清理 | 靶场实测/文档核对 |
| R-CRD-06/07/08 | [Linux权限枚举.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Linux权限枚举.md)、[systemd与PAM.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/systemd与PAM.md)、[Linux内核与容器.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/Linux内核与容器.md) | sudo/SUID/getcap、systemd/PAM、内核与容器 socket | 靶场实测（只读） |
| R-PE-05/06/07 | [Linux新链.md](../../知识库/身份权限/凭据获取与身份攻击/代码卡/Linux新链.md)、[云IAM提权.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/云IAM提权.md)、[K8s提权.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/K8s提权.md) | Linux 公开漏洞链、云 IAM、K8s RBAC | 文档核对/靶场实测 |

完整目录见 [Linux 攻击面命令卡/README.md](../../知识库/Linux/Linux攻击面/命令卡/README.md)、[云SaaS红队/命令卡/README.md](../../知识库/云与容器/云SaaS红队/命令卡/README.md)、[云SaaS红队/代码卡/README.md](../../知识库/云与容器/云SaaS红队/代码卡/README.md)、[提权命令卡/README.md](../../知识库/身份权限/凭据获取与身份攻击/命令卡/提权命令卡/README.md)。

## 5. 检测观测与核对清单

| 主线 | 信号 | 日志/事件字段 | 误报边界 | ATT&CK ID | 上游检测策略 |
| --- | --- | --- | --- | --- | --- |
| SUID/SGID 与能力 | `chmod` 设置 setuid/setgid 后特权执行、异常路径二进制 | auditd 文件属性变更、execve 与 UID/EUID、`getcap`/文件能力、进程 CapEff | 软件包安装与管理员维护会合法设置 SUID；按路径、属主与变更单核对 | `T1548.001` | [T1548.001 DET0110](上游原文/文档/T1548.001.html) / AN0307–AN0308 |
| sudo/polkit | `sudo` 后 `euid=0`、NOPASSWD/tty_tickets 变更、pkexec 授权链 | `/var/log/auth.log`、journald、sudo 日志、sudoers 修改审计、polkit 日志 | 运维自动化与 sudo 会话缓存会误报；按账号、TTY 与命令基线核对 | `T1548.003` | [T1548.003 DET0052](上游原文/文档/T1548.003.html) / AN0142–AN0143 |
| PAM/认证修改 | `/etc/pam.d/` 或 PAM 模块变更、认证二进制异常访问 | auditd 文件监控、PAM 模块加载、登录/认证失败日志 | 系统更新与合法认证模块升级会触发；按包管理与签名核对 | `T1556`、`T1556.003` | [T1556 DET0104](上游原文/文档/T1556.html) / AN0288 |
| 内核漏洞/容器逃逸 | 内核异常、`/proc/kallsyms`/`/dev/kmem` 访问、异常挂载与命名空间调用 | auditd、eBPF/内核日志、`unshare`/`mount`/`keyctl` 系统调用、容器运行时日志 | 调试、内核模块加载与容器编排会产生相似调用；按主机/容器基线核对 | `T1068`、`T1611` | [T1068 DET0514](上游原文/文档/T1068.html) / AN1420、AN1422；[T1611 DET0219](上游原文/文档/T1611.html) / AN0612–AN0615 |
| 云账号与 IAM 角色链 | 异常地理/旧协议登录、IAM 变更、跨账号 AssumeRole、角色/凭据新增 | CloudTrail/Activity Log/Audit Logs、IdP 风险登录、AssumeRole 与策略变更事件 | 运维自动化、CI 角色与合规扫描会调用同类 API；按基线、审批与来源账号核对 | `T1078.004`、`T1098`、`T1098.001`、`T1098.003` | [T1078.004 DET0546](上游原文/文档/T1078.004.html) / AN1503–AN1506；[T1098 DET0096](上游原文/文档/T1098.html) / AN0265–AN0269 |
| Kubernetes | RBAC 绑定/角色变更、特权 Pod、宿主挂载、异常 ServiceAccount 令牌使用 | Kubernetes 审计日志、RBAC 变更、Pod spec、节点与 kubelet 日志、云审计 | 平台组件与运维 Job 会产生相似权限变更；按命名空间与操作者基线核对 | `T1611`、`T1098.006` | 写卡时核对 |

核对清单：

- [ ] Linux 本地核对优先只读（`sudo -l`、`find -perm`、`getcap`、`ss`/`unshare` 状态），任何写配置或利用只在有快照的隔离靶机执行。
- [ ] 结论区分「存在 SUID/能力位/sudo 规则」与「存在可利用路径」；结合版本、补丁、挂载与权限条件。
- [ ] PAM/systemd 变更检查同时记录文件属主、时间戳、包管理校验与审计日志，不只看文件内容。
- [ ] 云核对只使用自建测试账号或本地模拟端点，记录调用者身份、来源 IP、角色信任条件与资源范围，不导出真实凭据。
- [ ] K8s 核对使用测试集群或 `kubectl auth can-i` 只读检查，写操作仅在授权测试命名空间执行并按清理卡撤收。
- [ ] 未抓取页面的 `T1548.004`、`T1548.005`、`T1548.006`、`T1556.003`、`T1098.006` 具体检测字段写「写卡时核对」。

## 6. 来源与许可

- **证据状态**：`静态摘录`。仅摘录 MITRE ATT&CK 官方页面静态文本与库内既有命令卡/代码卡索引；未执行任何提权利用、未修改系统或云配置。
- **上游文档**：MITRE ATT&CK <https://attack.mitre.org/>，页面内容 `ATT&CK content v20.2`（网站 `v5.2.2`），取得时间 2026-12-24，许可 MITRE ATT&CK 许可（[上游原文/ATTACK-LICENSE.txt](上游原文/ATTACK-LICENSE.txt)），**独立归档，不并入自写 MIT 内容**。归档与哈希见 [上游原文/README.md](上游原文/README.md)、[上游原文/SHA256SUMS.txt](上游原文/SHA256SUMS.txt)。
- **库内材料**：Linux 提权专题的 GTFOBins/linux-exploit-suggester/PEASS-ng 上游为 GPL-3.0，独立归档于 [Linux提权/上游原文/README.md](../../知识库/Linux/Linux与内核攻防/Linux提权/上游原文/README.md)；命令卡与代码卡证据状态以各卡卡头为准；云 SaaS 与提权命令卡为项目补写（MIT）。
- **本项目补写**：Linux/云两条主线归纳、R-LNX2/R-CLD3 映射表与检测核对清单为原创内容，采用 MIT 许可；仅用于授权演练、隔离靶场与检测规则设计。
