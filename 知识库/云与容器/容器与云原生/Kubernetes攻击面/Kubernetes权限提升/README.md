# Kubernetes 权限提升

本专题回应 RED-HANDOFF 扩展研究方向中「容器与 Kubernetes 攻防深化」组的研究问题：RBAC、RoleBinding、ClusterRole、聚合角色、ServiceAccount、TokenRequest、Projected Token、impersonate、escalate、bind、create pods/exec。

本页为项目补写的研究专题说明，证据状态为 **文档核对**。正文用于组织资料、核对机制与制定授权环境检查步骤；未归档上游原文，未在真实目标执行，也不把规划、来源报告或静态说明当作实测结论。

## 核心问题拆解

- RBAC、RoleBinding、ClusterRole、聚合角色、ServiceAccount、TokenRequest、Projected Token、impersonate、escalate、bind、create pods/exec

- 记录条件：组件或系统版本、主体与权限、配置来源、触发输入、失败结果和恢复方式。
- 核对面：正常路径、边界输入、拒绝路径、部分成功/超时以及策略或配置变更后的行为。

## 机制与参与方

容器与 Kubernetes 攻防深化关注从 Pod 到节点、控制面、云身份和其他租户的权限链。核对时把镜像、运行时、RBAC、ServiceAccount、kubelet/etcd、网络策略和云元数据分别列出，记录可利用前提与日志痕迹。

| 参与方或组件 | 主要作用 | 核对问题 |
| --- | --- | --- |
| Pod 与 ServiceAccount | 工作负载身份、令牌投射和挂载 | TokenRequest 受众、过期、挂载和权限绑定 |
| 控制面与 etcd | API Server 鉴权、准入、审计与存储 | 匿名访问、证书、聚合层和备份保护 |
| 节点与运行时 | kubelet、shim、runc 与节点权限 | 10250 接口、运行时 socket 和 host 挂载 |
| 网络与入口 | CNI、NetworkPolicy、Ingress 与服务网格 | 跨命名空间、出口和策略绕过条件 |
| 镜像与供应链 | 基础镜像、构建、签名和拉取策略 | 标签漂移、私有仓库凭据与扫描覆盖 |

## 常见失效与判断误区

- 把命名空间隔离等同于强租户隔离，忽略 cluster-scoped 资源与节点访问。
- ServiceAccount 长期令牌或权限过高，能创建 Pod、读取 Secret 或 exec。
- kubelet、etcd 或容器运行时接口暴露，未启用双向证书或鉴权。
- NetworkPolicy 仅覆盖部分 CNI 或未包含 DNS/出口路径。

## 观测与取证字段

- Kubernetes 审计事件中的用户、资源、子资源、状态码和响应。
- RBAC 绑定、Role/ClusterRole、ServiceAccount 和 TokenRequest。
- 节点 kubelet 日志、容器运行时事件和主机进程/文件变化。
- NetworkPolicy、eBPF/Cilium 流日志、DNS 查询与镜像拉取记录。

记录时同时保存时间来源、主体标识、对象标识、策略/版本、请求或会话标识和结果；跨主机或跨云调查先校验时钟与时区。日志缺失时先检查采集配置、过滤规则和版本，再判断为未发生。

## 授权环境验证步骤

1. 在隔离集群创建受限账户，逐项验证 RBAC、TokenRequest 与 exec/port-forward。
2. 检查 Pod 对节点文件、运行时 socket 和云元数据的可达性。
3. 用测试 NetworkPolicy 验证允许/拒绝和 DNS 行为。
4. 记录清理：删除测试命名空间、角色、DaemonSet 和令牌。

验证前确认书面授权、隔离环境和快照；只生成合成身份与测试数据。每一步记录前置条件、实际观察、失败分支和恢复结果。

## 资料线索

以下为公开文档、标准或工具的检索线索，正式引用前核对版本、条款与许可：

- Kubernetes 官方 RBAC、ServiceAccount、Audit 与 NetworkPolicy 文档
- NIST SP 800-190 与 CIS Kubernetes Benchmark
- MITRE ATT&CK Container 技术与云原生安全公开研究
- containerd/crun/runc 官方安全公告与文档

## 目录关系

- [上级分组](../README.md)
- 本专题属于 [RED-HANDOFF.md](../../../../../RED-HANDOFF.md) 候选研究方向的交付入口。

## 来源与适用

本页为项目补写内容，采用 MIT 许可；编写日期 2026-12-24，作者 WangWei_CM。材料依据为 RED-HANDOFF 表格中的研究问题及上列公开标准/文档线索，未保存第三方原文；引用或再分发第三方资料时遵循其原许可。
