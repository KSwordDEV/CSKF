# Linux 攻击面命令卡

本目录收录 RED-HANDOFF 第十节（R-LNX-01..03）与第三十八节（R-LNX2-01..10）拆出的场景卡：一张卡对应一个服务或对象的一个动作，卡内并列针对同一场景的命令单元。卡片统一使用 `<TARGET_IP>`、`<PORT>`、`<USER>`、`<PATH>` 等占位符，不写真实目标、凭据与运行记录；命令依据隔离靶场实测整理，具体选项以各工具 `--help`/man 为准。

## 索引

| 编号 | 场景卡 | 服务与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-LNX-01 | [SSH主机密钥采集.md](SSH主机密钥采集.md) | SSH：采集主机公钥与版本线索，管理 known_hosts | 靶场实测 |
| R-LNX-01 | [SSH密钥与口令登录验证.md](SSH密钥与口令登录验证.md) | SSH：验证密钥/口令/受限密钥登录与失败回显 | 靶场实测 |
| R-LNX-01 | [SSH代理转发检查.md](SSH代理转发检查.md) | SSH：检查 ssh-agent 与 `-A` 转发 | 靶场实测 |
| R-LNX-02 | [Docker守护进程套接字访问.md](Docker守护进程套接字访问.md) | Docker：检查 daemon socket 权限与访问控制 | 靶场实测 |
| R-KALI-208 | [Docker容器交互与文件操作.md](Docker容器交互与文件操作.md) | Docker：exec/cp、save/load、build、Compose、bind mount 与 socket 挂载 | 文档核对 |
| R-LNX-02 | [容器默认权限与特权检查.md](容器默认权限与特权检查.md) | Docker：对比默认/特权/附加能力容器 | 靶场实测 |
| R-LNX-02 | [容器命名空间与运行时枚举.md](容器命名空间与运行时枚举.md) | Docker/containerd/CRI：枚举容器、命名空间与运行时 | 靶场实测 |
| R-LNX-02 | [容器镜像元数据检查.md](容器镜像元数据检查.md) | Docker：查看镜像元数据与构建历史 | 靶场实测 |
| R-LNX-03 | [Kubernetes kubeconfig与API枚举.md](Kubernetes kubeconfig与API枚举.md) | Kubernetes：检查 kubeconfig 与 API 资源 | 靶场实测 |
| R-LNX-03 | [Kubernetes RBAC权限自检.md](Kubernetes RBAC权限自检.md) | Kubernetes：用 auth can-i 检查授权 | 靶场实测 |
| R-LNX-03 | [etcd mTLS访问与键枚举.md](etcd mTLS访问与键枚举.md) | etcd：mTLS 健康检查与键枚举 | 靶场实测 |
| R-LNX2-01 | [本地枚举.md](本地枚举.md) | Linux 主机：发行版/内核/账户/提权面/计划任务/网络基线 | 靶场实测 |
| R-LNX2-02 | [sudo与polkit.md](sudo与polkit.md) | sudo / polkit：规则、版本、口令失败分支、pkexec 授权链 | 靶场实测 |
| R-LNX2-03 | [SUID与capabilities.md](SUID与capabilities.md) | Linux 权限：SUID/SGID、文件能力、能力位图与进程状态 | 靶场实测 |
| R-LNX2-04 | [内核提权核对.md](内核提权核对.md) | Linux 内核：版本/编译配置/sysctl/命名空间/overlayfs/CVE 条件 | 靶场实测 |
| R-LNX2-05 | [凭据材料.md](凭据材料.md) | Linux 本机凭据：SSH 密钥/agent、Kerberos、环境变量、历史与云配置 | 靶场实测 |
| R-LNX2-06 | [持久化.md](持久化.md) | Linux 持久化：cron、systemd unit/timer、ld.so.preload、PAM、SSH、模块加载 | 靶场实测 |
| R-LNX2-07 | [容器逃逸.md](容器逃逸.md) | Docker/containerd：socket 权限、特权/能力、挂载、命名空间与 cgroup | 靶场实测 |
| R-LNX2-08 | [内核观测.md](内核观测.md) | Linux 观测：auditd/journald、tracefs kprobe、eBPF、AppArmor、完整性 | 靶场实测 |
| R-LNX2-09 | [横向.md](横向.md) | SSH/编排/K8s 节点：版本、密钥登录与 agent、工具存在性、元数据路由 | 靶场实测 |
| R-LNX2-10 | [痕迹与清理.md](痕迹与清理.md) | Linux 日志：auth.log/journald/wtmp/btmp/历史与清理残留 | 靶场实测 |
| R-KALI-191 | [自动化枚举与提权脚本.md](自动化枚举与提权脚本.md) | Linux：linPEAS、linux-exploit-suggester、linuxprivchecker、pspy 的固定版本调用与输出边界 | 文档核对 |

## 判读要点

- SSH 认证失败先看服务端回显中的方法列表（`publickey,password,keyboard-interactive`）与 sshd 日志中的具体原因；`authorized_keys` 或 `.ssh` 权限过宽会直接拒绝。
- 容器默认权限需要同时看 `CapEff`、`Seccomp` 与 `/proc/1/cgroup`；`--privileged` 与 `--cap-add` 的差异体现在 CapEff 位图。
- Docker socket 挂载等同于宿主 root 级控制，bind mount 可写时也能修改宿主目录；`docker build` 的上下文和 `RUN` 会真实执行，Compose `down -v` 会删除卷，均只在授权靶场使用并清理。
- `docker inspect --format` 读取网络模式时使用 `.HostConfig.NetworkMode`，`.NetworkMode` 不会得到容器网络配置。
- kubeconfig 中的 token 不要直接打印；先用 jsonpath 取长度/前缀确认存在，再按需使用。
- `kubectl auth can-i` 输出 `no` 只是当前身份的授权结果，不代表服务端不存在该资源；`--list` 可看到完整授权表。
- etcd 明文或无客户端证书的拒绝表现是 `DeadlineExceeded`、`broken pipe` 或 `EOF`，不是「端口关闭」。
- 自动化枚举脚本先固定版本（linPEAS release tag、LES/LPC/pspy 提交或 release），下载后核对哈希；linPEAS `-a`/`-P` 的噪声与口令暴露、`-V` 外发清单、LES 的 `-k`/`--checksec` 互斥、pspy 的架构与 inotify 上限是主要失败点。

## 相关目录

- 上级：[Linux攻击面](../README.md)、[Linux 目录](../../README.md)
- 同方向：[Linux 操作命令卡](../../操作命令卡/README.md)
- 机制与检测：[Linux 提权](../../Linux与内核攻防/Linux提权/README.md)、[容器逃逸](../../../云与容器/容器与云原生/容器逃逸/README.md)、[Kubernetes 攻击面](../../../云与容器/容器与云原生/Kubernetes攻击面/README.md)
- 任务来源：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)

## 来源与许可

- 项目自行补写，MIT 许可；命令依据隔离靶场中 OpenSSH、Docker、containerd、kubectl、etcd 等工具的实测输出整理。
- `自动化枚举与提权脚本.md`（R-KALI-191）为文档核对：依据 PEASS-ng release `20261231-ef747286`、linux-exploit-suggester 提交 `ac83741d8f`、linuxprivchecker 提交 `0d701080bb`、pspy release `v1.2.1` 的 README/脚本帮助核对，未在真实主机运行。

<!-- kb-navigation:start -->

- [Docker守护进程套接字访问.md](Docker守护进程套接字访问.md)
- [Docker容器交互与文件操作.md](Docker容器交互与文件操作.md)
- [Kubernetes RBAC权限自检.md](Kubernetes%20RBAC权限自检.md)
- [Kubernetes kubeconfig与API枚举.md](Kubernetes%20kubeconfig与API枚举.md)
- [SSH主机密钥采集.md](SSH主机密钥采集.md)
- [SSH代理转发检查.md](SSH代理转发检查.md)
- [SSH密钥与口令登录验证.md](SSH密钥与口令登录验证.md)
- [SUID与capabilities.md](SUID与capabilities.md)
- [etcd mTLS访问与键枚举.md](etcd%20mTLS访问与键枚举.md)
- [sudo与polkit.md](sudo与polkit.md)
- [内核提权核对.md](内核提权核对.md)
- [内核观测.md](内核观测.md)
- [凭据材料.md](凭据材料.md)
- [容器命名空间与运行时枚举.md](容器命名空间与运行时枚举.md)
- [容器逃逸.md](容器逃逸.md)
- [容器镜像元数据检查.md](容器镜像元数据检查.md)
- [容器默认权限与特权检查.md](容器默认权限与特权检查.md)
- [持久化.md](持久化.md)
- [本地枚举.md](本地枚举.md)
- [横向.md](横向.md)
- [痕迹与清理.md](痕迹与清理.md)
- [自动化枚举与提权脚本.md](自动化枚举与提权脚本.md)

<!-- kb-navigation:end -->
