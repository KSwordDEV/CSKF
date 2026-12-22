# Linux 攻击面命令卡

本目录按 RED-HANDOFF 第十节拆分出的 R-LNX-01..03 场景卡：一张卡对应一个服务的一个动作，卡内并列针对同一场景的命令单元。卡片统一使用 `<TARGET_IP>`、`<PORT>`、`<USER>` 等占位符，不写真实目标、凭据与运行记录；命令依据隔离靶场实测整理，具体选项以各工具 `--help`/man 为准。

## 索引

| 编号 | 场景卡 | 服务与动作 | 证据状态 |
| --- | --- | --- | --- |
| R-LNX-01 | [SSH主机密钥采集.md](SSH主机密钥采集.md) | SSH：采集主机公钥与版本线索，管理 known_hosts | 靶场实测 |
| R-LNX-01 | [SSH密钥与口令登录验证.md](SSH密钥与口令登录验证.md) | SSH：验证密钥/口令/受限密钥登录与失败回显 | 靶场实测 |
| R-LNX-01 | [SSH代理转发检查.md](SSH代理转发检查.md) | SSH：检查 ssh-agent 与 `-A` 转发 | 靶场实测 |
| R-LNX-02 | [Docker守护进程套接字访问.md](Docker守护进程套接字访问.md) | Docker：检查 daemon socket 权限与访问控制 | 靶场实测 |
| R-LNX-02 | [容器默认权限与特权检查.md](容器默认权限与特权检查.md) | Docker：对比默认/特权/附加能力容器 | 靶场实测 |
| R-LNX-02 | [容器命名空间与运行时枚举.md](容器命名空间与运行时枚举.md) | Docker/containerd/CRI：枚举容器、命名空间与运行时 | 靶场实测 |
| R-LNX-02 | [容器镜像元数据检查.md](容器镜像元数据检查.md) | Docker：查看镜像元数据与构建历史 | 靶场实测 |
| R-LNX-03 | [Kubernetes kubeconfig与API枚举.md](Kubernetes kubeconfig与API枚举.md) | Kubernetes：检查 kubeconfig 与 API 资源 | 靶场实测 |
| R-LNX-03 | [Kubernetes RBAC权限自检.md](Kubernetes RBAC权限自检.md) | Kubernetes：用 auth can-i 检查授权 | 靶场实测 |
| R-LNX-03 | [etcd mTLS访问与键枚举.md](etcd mTLS访问与键枚举.md) | etcd：mTLS 健康检查与键枚举 | 靶场实测 |

## 判读要点

- SSH 认证失败先看服务端回显中的方法列表（`publickey,password,keyboard-interactive`）与 sshd 日志中的具体原因；`authorized_keys` 或 `.ssh` 权限过宽会直接拒绝。
- 容器默认权限需要同时看 `CapEff`、`Seccomp` 与 `/proc/1/cgroup`；`--privileged` 与 `--cap-add` 的差异体现在 CapEff 位图。
- `docker inspect --format` 读取网络模式时使用 `.HostConfig.NetworkMode`，`.NetworkMode` 不会得到容器网络配置。
- kubeconfig 中的 token 不要直接打印；先用 jsonpath 取长度/前缀确认存在，再按需使用。
- `kubectl auth can-i` 输出 `no` 只是当前身份的授权结果，不代表服务端不存在该资源；`--list` 可看到完整授权表。
- etcd 明文或无客户端证书的拒绝表现是 `DeadlineExceeded`、`broken pipe` 或 `EOF`，不是「端口关闭」。

## 相关目录

- 上级：[Linux攻击面](../README.md)、[Linux 目录](../../README.md)
- 同方向：[Linux 操作命令卡](../../操作命令卡/README.md)
- 机制与检测：[Linux 提权](../../Linux与内核攻防/Linux提权/README.md)、[容器逃逸](../../../云与容器/容器与云原生/容器逃逸/README.md)、[Kubernetes 攻击面](../../../云与容器/容器与云原生/Kubernetes攻击面/README.md)
- 任务来源：[RED-HANDOFF.md](../../../../RED-HANDOFF.md)

## 来源与许可

- 项目自行补写，MIT 许可；命令依据隔离靶场中 OpenSSH、Docker、containerd、kubectl、etcd 等工具的实测输出整理。
