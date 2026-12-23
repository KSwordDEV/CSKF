# 横向命令卡

本目录是横向移动机制的命令卡入口，面向已授权测试环境中的 Linux、容器、Kubernetes、云与 SaaS、多级跳板及 Linux 到 AD 场景。每张卡按“服务、端口、动作、工具、适用版本、前提、占位符、证据状态”单行卡头组织，命令单元给出条件和作用，末尾给出预期输出与失败分支、对应检测观测和来源许可。

## 命令卡索引

| 编号 | 文件 | 适用场景 | 关键工具 | 证据状态 |
| --- | --- | --- | --- | --- |
| R-LAT-12 | [Linux与容器横向](Linux与容器横向.md) | SSH 私钥与 agent 转发、sudo 规则、Docker socket、Kubernetes ServiceAccount 令牌 | `ssh`、`ssh-add`、`sudo`、`docker`、`kubectl`、`curl` | 靶场实测 |
| R-LAT-13 | [云与SaaS横向](云与SaaS横向.md) | AWS STS/IAM/S3、GCP 项目与服务账号、Azure 登录状态、SaaS API 与元数据服务 | `aws`、`gcloud`、`az`、`curl`、`jq` | 靶场实测 |
| R-LAT-14 | [多级pivot](多级pivot.md) | 端口转发、反向隧道、SSH 动态代理、ProxyChains 与退出清理 | `socat`、`chisel`、`ssh`、`proxychains4` | 靶场实测 |
| R-LAT-24 | [Linux到AD](Linux到AD.md) | Kerberos 票据/keytab、LDAP 查询、SPN 枚举、SMB/WinRM 与 SSSD | `kinit`、`klist`、`kvno`、`ldapsearch`、`nxc`、`impacket-*`、`evil-winrm` | 靶场实测 |
| R-LAT-26 | [Kubernetes横向](Kubernetes横向.md) | Pod/Secret/RBAC 枚举、ServiceAccount 令牌、日志、exec/port-forward 与云身份联动 | `kubectl`、`curl`、`jq` | 靶场实测 |

## 判读要点

- 横向路径成立需要同时满足身份可用、网络可达和目标授权，不要因为单个命令成功就跳过后续权限验证。
- Linux 侧优先确认当前身份与可读凭证：`ssh -G` 看客户端选项，`ssh-add -l` 看 agent，`sudo -n -l` 看无口令规则，Docker socket 与 kubeconfig 的权限决定容器/Kubernetes 落点。
- 云侧以调用者身份为起点：先确认 `sts get-caller-identity` 或项目/订阅上下文，再枚举角色信任、策略模拟与对象存储；跨账号 AssumeRole 失败时结合信任策略与错误消息区分权限拒绝与配置错误。
- Kubernetes 侧先跑 `auth can-i --list` 与 `--as` 查询，再决定读取 Secret、签发 Token 或进入容器；`exec` 和 `port-forward` 依赖 API 升级能力与 Pod 状态。
- 多级 pivot 每增加一跳都要记录入口、出站策略、DNS 解析与关闭动作；测试结束按 [多级pivot](多级pivot.md) 清理本地监听、隧道进程和临时文件。
- Linux 到 AD 要区分 ccache、keytab、GSSAPI 与 LDAP/SMB/WinRM 四条链路；SSSD 未安装或域控不可达时只保留失败分支，不把本地模拟输出当作域控证据。

## 相关导航

- [横向移动机制总览](../../README.md)
- [横向检测映射](../../检测映射.md)
- [信息收集命令卡](../信息收集/README.md)
- [横向判据](../判据/README.md)
- [工具差异](../工具差异/README.md)
- [控制通道与远程任务](../../../../控制通道与远程任务/README.md)
- [云工具命令卡](../../../../../云与容器/云SaaS红队/命令卡/云工具命令卡/README.md)
- [Kubernetes 命令卡](../../../../../云与容器/容器与云原生/命令卡/K8s命令卡/README.md)
- [凭据获取与身份攻击](../../../../../身份权限/凭据获取与身份攻击/README.md)
- [Sigma 规则](../../../../../检测响应/Sigma规则/README.md)
- [Suricata 流量检测](../../../../../检测响应/Suricata流量检测/README.md)
- [数据契约](../../../../../../项目文档/数据契约.md)
- [RED-HANDOFF](../../../../../../RED-HANDOFF.md)
