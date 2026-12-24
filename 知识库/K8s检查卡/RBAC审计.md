# Kubernetes RBAC 权限审计

适用系统与版本：Kubernetes 1.25–1.32（RBAC 默认授权模式，`kubectl` 1.25+、`jq` 1.6+；含 EKS/AKS/GKE 与自建集群） ｜ 权限与前提：集群只读权限（`get/list` ClusterRole、ClusterRoleBinding、Role、RoleBinding、ServiceAccount、Pod、Secret 元数据、Namespace）；`kubectl auth can-i --as=...` 需 `impersonate` 权限；只读审计，不创建/修改/删除 RBAC 对象、不创建 TokenRequest/Secret、不读取 Secret `data`、不执行 `kubectl exec` ｜ 完整命令：见下节，覆盖身份与权限清单、cluster-admin/高权限绑定、通配符与提权动词、非系统主体、ServiceAccount 自动挂载与长期 Token、匿名与过宽组绑定 ｜ 预期输出或字段样例：`clusterrolebindings` 的 `roleRef.name`/`subjects`、ClusterRole `rules[].verbs/resources` 含 `*`/`escalate`/`bind`/`impersonate`、ServiceAccount `automountServiceAccountToken`、Secret `type: kubernetes.io/service-account-token` 元数据 ｜ 失败或空结果判据：`Forbidden`/`Unauthorized` 为权限或 kubeconfig 问题；`cannot impersonate` 缺少 impersonate；`kubectl auth can-i` 返回 `no` 属正常判定；空列表需确认 contexts/namespace 与 `-A`；Secret 仅元数据为预期边界 ｜ 对应事件与日志字段：Kubernetes 审计事件（`verb=create/update/patch/delete`，`objectRef.resource=clusterrolebindings|rolebindings|clusterroles|roles|serviceaccounts|secrets`，`user.username`、`annotations["authorization.k8s.io/decision"]`）、`<LOG_PATH>` 审计日志、审计事件 `auditID`/`<EVENT_ID>` ｜ 来源与许可：Kubernetes RBAC Authorization、Service Accounts、API Server 认证/匿名文档、kubectl 参考；版本写卡时核对；取得 2026-12-24；库内自写 MIT；仅用于授权集群只读审计 ｜ 证据状态：文档核对

## 适用系统与版本

- RBAC 为 Kubernetes 默认授权组件（常见 `--authorization-mode=Node,RBAC`）；`system:masters` 组绕过 RBAC（恒有 cluster-admin 权限），证书含该组的用户/`admin.conf` 持有者等同全权限。
- 聚合 ClusterRole（`aggregationRule`）会把带匹配标签的其他规则合并，需单独检查被聚合角色，不能只看目标角色自身 `rules`。
- 1.24+ 不再自动为 ServiceAccount 创建长期 Secret Token；仍可能由旧版本升级保留或人工创建 `type: kubernetes.io/service-account-token` Secret；1.22+ 有 `serviceaccounts/token` 子资源（TokenRequest，短时令牌），开此创建权限等同可签发被绑定 SA 的令牌。
- 托管集群控制面配置（`--anonymous-auth` 等）不可直接读本地文件，需通过云侧文档/控制面日志或授权的只读 API 核对；工作节点与 RBAC 对象用 `kubectl` 检查。

## 权限与前提

- 只读需求：`get/list` `clusterroles`、`clusterrolebindings`、`roles`、`rolebindings`、`serviceaccounts`、`pods`、`namespaces`、`secrets`（只读 metadata）、`clusterroles.rbac.authorization.k8s.io` 等；查看审计日志另需审计日志/云日志只读权限。
- 禁止：`create/update/patch/delete` 任何 RBAC 对象、`kubectl create token`/创建 Secret、`kubectl exec/port-forward`、读取 Secret `data`（`kubectl get secret -o yaml` 会泄露凭据，本卡只输出名称/类型/创建时间）；不修改 `system:masters` 或匿名认证配置。
- `kubectl auth can-i --as=system:serviceaccount:<NS>:<SA>` 只做授权判定，不产生实际业务调用，但需 `impersonate` 权限；无权限时不要通过提升权限绕过，改用离线 RBAC 对象分析。
- 占位符：`<NS>`、`<SA>`、`<USER>`、`<ROLE_NAME>`、`<ROLE_BINDING>`、`<POD_NAME>`、`<CONTEXT>`、`<LOG_PATH>`、`<EVENT_ID>`、`<AUDIT_ID>`。
- 主体名称、绑定名、集群名与命名空间属内部信息，按授权范围保存，不写入公开文档。

## 完整命令

```bash
# 0) 上下文与当前身份可做操作
kubectl config current-context
kubectl config get-contexts
kubectl auth can-i --list 2>/dev/null | head -60
kubectl auth can-i --list -n <NS> 2>/dev/null | head -40

# 1) cluster-admin / admin / edit 绑定与所有主体（含 User/Group/ServiceAccount）
kubectl get clusterrolebindings -o json | jq -r '
  .items[] | select(.roleRef.name | test("^(cluster-admin|admin|edit)$")) |
  .metadata.name as $b | .roleRef.name as $r |
  .subjects[]? | [$b,$r,.kind,(.namespace//"-"),.name] | @tsv' | head -80
# 非系统主体绑定（排除 system: 前缀默认绑定，聚焦用户/自定义组/SA）
kubectl get clusterrolebindings -o json | jq -r '
  .items[] | select((.subjects//[]) | any((.name//"") | startswith("system:") | not)) |
  [.metadata.name,.roleRef.name,([.subjects[]? | "\(.kind):\(.namespace//"-")/\(.name)"] | join(","))] | @tsv' | head -80
kubectl get rolebindings -A -o json | jq -r '
  .items[] | select((.subjects//[]) | any((.name//"") | startswith("system:") | not)) |
  [.metadata.namespace,.metadata.name,.roleRef.name,([.subjects[]? | "\(.kind):\(.namespace//"-")/\(.name)"] | join(","))] | @tsv' | head -80

# 2) 通配符、提权动词与高危资源规则（角色侧）
kubectl get clusterroles -o json | jq -r '
  .items[] | select((.rules//[]) | any(
    ((.verbs//[]) | index("*")) or ((.resources//[]) | index("*")) or
    ((.verbs//[]) | any(. == "escalate" or . == "bind" or . == "impersonate")) or
    ((.resources//[]) | any(. == "secrets" or . == "serviceaccounts/token" or . == "pods/exec" or . == "clusterrolebindings"))
  )) | [.metadata.name, (.aggregationRule != null | tostring), ([.rules[]? | "\((.verbs//[])|join(",")):\((.resources//[])|join(",")):\((.apiGroups//[])|join(","))"] | join(" | "))] | @tsv' | head -80
kubectl get roles -A -o json | jq -r '
  .items[] | select((.rules//[]) | any(
    ((.verbs//[]) | index("*")) or ((.resources//[]) | index("*")) or
    ((.verbs//[]) | any(. == "escalate" or . == "bind" or . == "impersonate")) or
    ((.resources//[]) | any(. == "secrets" or . == "serviceaccounts/token" or . == "pods/exec"))
  )) | [.metadata.namespace,.metadata.name,([.rules[]? | "\((.verbs//[])|join(",")):\((.resources//[])|join(","))"] | join(" | "))] | @tsv' | head -80
# 通配权限角色被谁绑定（cluster 级 + 命名空间级）
kubectl get clusterroles -o json | jq -r '.items[] | select((.rules//[]) | any(((.verbs//[])|index("*")) or ((.resources//[])|index("*")))) | .metadata.name' > /tmp/k8s_wild_roles.txt 2>/dev/null
kubectl get clusterrolebindings -o json | jq -r --slurpfile r /tmp/k8s_wild_roles.txt \
  '.items[] | select(.roleRef.name as $n | ($r[0][] | select(. == $n))) | [.metadata.name,.roleRef.name,([.subjects[]? | "\(.kind):\(.namespace//"-")/\(.name)"] | join(","))] | @tsv' | head -60
# 聚合角色与被聚合角色
kubectl get clusterroles -o json | jq -r '.items[] | select(.aggregationRule != null) | [.metadata.name, ([.aggregationRule.clusterRoleSelectors[]? | tostring] | join(" "))] | @tsv' | head -30

# 3) ServiceAccount 自动挂载、默认 SA 与长期 Token Secret（只看元数据，不读 data）
kubectl get serviceaccounts -A 2>/dev/null | head -60
kubectl get pods -A -o json | jq -r '
  .items[] | select((.spec.automountServiceAccountToken // true) == true and (.spec.serviceAccountName // "default") == "default") |
  [.metadata.namespace,.metadata.name,.spec.serviceAccountName] | @tsv' | head -60
kubectl get secrets -A --field-selector type=kubernetes.io/service-account-token \
  -o custom-columns=NS:.metadata.namespace,NAME:.metadata.name,CREATED:.metadata.creationTimestamp,SA:.metadata.annotations.kubernetes\.io/service-account\.name 2>/dev/null | head -60
kubectl get clusterrolebindings -o json | jq -r '
  .items[] | .subjects[]? | select(.kind=="ServiceAccount") |
  [.namespace,.name,.kind] | @tsv' 2>/dev/null | head -40

# 4) 匿名与过宽组（system:anonymous / system:unauthenticated / system:authenticated / system:serviceaccounts）
kubectl get clusterrolebindings,rolebindings -A -o json 2>/dev/null \
  | jq -r '.. | objects | select(has("subjects")) | .metadata.name as $n | .subjects[]? | select(.name=="system:anonymous" or .name=="system:unauthenticated" or .name=="system:authenticated" or .name=="system:serviceaccounts") | [$n,.kind,(.namespace//"-"),.name] | @tsv' | head -60
# 匿名认证开关（自建节点可读；托管集群以云文档/控制面审计为准）
grep -nE 'anonymous-auth|authorization-mode' /etc/kubernetes/manifests/kube-apiserver.yaml 2>/dev/null
# 授权评估（需 impersonate；无权限会报 Forbidden）
kubectl auth can-i get secrets --as=system:anonymous -A 2>&1 | head -5
kubectl auth can-i --list --as=system:serviceaccount:<NS>:<SA> -n <NS> 2>&1 | head -30
kubectl auth can-i create clusterrolebindings --as=system:serviceaccount:<NS>:<SA> 2>&1

# 5) 默认 SA 与关键命名空间绑定核查
kubectl get rolebindings -n kube-system -o json | jq -r '.items[] | [.metadata.name,.roleRef.name,([.subjects[]? | "\(.kind):\(.namespace//"-")/\(.name)"]|join(","))] | @tsv' 2>/dev/null | head -40
kubectl get clusterrolebindings -o json | jq -r '.items[] | select(.subjects[]?.kind=="ServiceAccount" and .subjects[]?.name=="default") | [.metadata.name,.roleRef.name] | @tsv' 2>/dev/null | head -30
```

参数简述：`-A` 为全命名空间；`--field-selector type=kubernetes.io/service-account-token` 只筛长期 Token Secret 类型；`-o custom-columns` 只输出元数据列（不包含 `data`）；`kubectl auth can-i` 只做授权判定，`--as` 模拟主体需要 impersonate 权限。

## 预期输出或字段样例

- `kubectl auth can-i --list` 列 `Resources Non-Resource URLs Resource Names Verbs`；危险行如 `*.* [] [] [*]`、`secrets [] [] [get list]`、`pods/exec [] [] [create]`、`clusterrolebindings [] [] [create]`。
- 绑定输出行（合成）：`cluster-admin-binding	cluster-admin	User	-	<USER>`、`sa-admin-bind	cluster-admin	ServiceAccount	<NS>	<SA>`、`dev-edit	edit	Group	-	<GROUP>`；非系统主体出现 `ServiceAccount` 绑定 `cluster-admin` 或 `system:masters` 需重点核实用途。
- 通配规则样例：`{"rules":[{"apiGroups":["*"],"resources":["*"],"verbs":["*"]}]}`；或 `verbs:["get","list","create"]` + `resources:["secrets"]` + `apiGroups:[""]`；或 `verbs:["escalate"]` 在 `clusterroles`/`roles`、`verbs:["bind"]` 在 `clusterrolebindings`/`rolebindings`、`verbs:["impersonate"]` 在 `users`/`groups`/`serviceaccounts` —— 这些权限本身可导致权限提升。
- ServiceAccount 输出：Pod `automountServiceAccountToken` 未显式关闭且使用 `default` SA 的行（合成）`<NS>\t<POD_NAME>\tdefault`；长期 Token Secret 行（合成）`<NS>\t<SA>-token-abcde\t2026-01-05T00:00:00Z\t<SA>`（只示元数据，不展示 `data.token`）。
- 匿名绑定样例：`system:public-info-viewer` 绑定到 `Group system:unauthenticated` 属常见默认只读；若 `system:anonymous`/`system:unauthenticated` 被绑定到自定义角色、`edit`、`admin`、`cluster-admin` 或可读 `secrets` 的角色，则为高风险。`kubectl auth can-i get secrets --as=system:anonymous -A` 期望 `no`（或 `Forbidden` 表示无 impersonate 权限，需离线核对绑定）。
- 典型异常：非系统主体持有 `cluster-admin`/通配 `*.*`；ServiceAccount 默认自动挂载且绑定 cluster-admin/写全命名空间资源；存在长期有效的 `kubernetes.io/service-account-token` Secret；角色拥有 `escalate`/`bind`/`impersonate` 或可创建 `serviceaccounts/token`；`system:authenticated` 组被授予 `secrets` 读或 RBAC 写权限；default SA 在业务命名空间有写权限；RBAC 对象无 owner 标签/无变更记录。

## 失败或空结果判据

- `kubectl` 报 `The connection to the server ... was refused`/`Unable to connect to the server`：kubeconfig/网络/VPN 问题；先核对 context。
- `Unauthorized`：kubeconfig 证书/token 过期；重新认证（授权流程），不修改集群证书。
- `Forbidden`：当前身份缺少 `list/get` 对应资源权限；记录资源与 verb，申请只读审计权限；`kubectl auth can-i --as=...` 报 `cannot impersonate` 属预期，改用管理员导出的 RBAC JSON 或直接读对象离线分析。
- `kubectl auth can-i` 返回 `no`：授权评估结果，不是命令失败；需以实际角色绑定与规则为准，不据此认定无风险。
- `kubectl get ... -o json | jq` 无输出：`kubectl` 错误输出到 stdout 导致 JSON 解析失败，或该对象确实为空；先检查管道首段单独执行是否成功，再确认命名空间/字段。
- 通配角色列表为空：可能确实无通配角色、或 jq 字段结构差异（`rules` 可能无 `apiGroups`）；用 `kubectl get clusterrole <ROLE_NAME> -o yaml` 抽样核对。
- Secret 元数据为空或未看到 Token：1.24+ 可能不存在长期 Token Secret（正常使用 projected token），不代表 SA 无权限；仍需看 Pod 挂载与 TokenRequest 权限。
- 匿名判定返回 `no`：仅代表当前评估路径；需同时检查 apiserver `--anonymous-auth`（若为 `true` 且 `system:anonymous` 被授权则可能被利用）、过宽组绑定与网络暴露面。
- 托管集群读不到 apiserver 静态 Pod 文件：属预期；通过云侧文档核对控制面匿名认证/授权设置，并以 `kubectl auth can-i`/绑定清单为准。
- 本卡未在真实集群执行；RBAC 输出字段与默认绑定随 Kubernetes 版本变化，上线前需按目标版本核对。

## 对应事件与日志字段

- Kubernetes 审计事件（若已启用，审计日志 `<LOG_PATH>`，见 [审计日志.md](审计日志.md)）：关注 RBAC 与凭据相关写/读操作：
  - 资源与动词：`objectRef.resource` 为 `clusterroles`/`clusterrolebindings`/`roles`/`rolebindings`/`serviceaccounts`/`secrets`/`pods`，`objectRef.subresource` 为 `token`（`serviceaccounts/token`）或 `exec`；`verb` 为 `create`/`update`/`patch`/`delete`/`deletecollection`/`get`/`list`。
  - 身份与授权：`user.username`（普通用户、`system:serviceaccount:<NS>:<SA>`、`system:node:<NODE>`、`system:anonymous`）、`user.groups`（`system:authenticated`、`system:unauthenticated`、`system:serviceaccounts:<NS>`、`system:masters`）、`impersonatedUser`、`sourceIPs`、`requestURI`、`responseStatus.code`（`200`/`201`/`403`）、`annotations["authorization.k8s.io/decision"]`/`reason`，事件唯一键 `auditID`（对应 `<EVENT_ID>`）。
- apiserver 日志与启动参数：`--authorization-mode`、`--anonymous-auth`、`--enable-admission-plugins`（如 `NodeRestriction`）；认证失败/匿名请求在 `journalctl -u kube-apiserver` 或容器日志中出现 `Unauthorized`/`anonymous`。
- 云托管 RBAC/身份变更审计：EKS 控制面审计日志（CloudWatch Logs）、AKS 诊断设置 `kube-audit`/`kube-audit-admin`、GKE Cloud Audit Logs（`k8s.io` `protoPayload.methodName`）可查 `create/update/patch` RBAC 调用；云 IAM 侧的集群管理角色变更见 [CloudTrail关键事件.md](../云检查卡/CloudTrail关键事件.md)、[身份变更.md](../云检查卡/身份变更.md)、[Azure与GCP日志.md](../云检查卡/Azure与GCP日志.md)。
- 关联要点：RBAC 静态配置（谁有权）与审计事件（谁实际发起、是否 `allow`/`forbid`）需交叉核对；高权限 SA 挂载 + `secrets` 读取 + `serviceaccounts/token` 创建 + `pods/exec` 常构成横向链路；数值 `<EVENT_ID>` 不适用，Kubernetes 使用 UUID `auditID`。

## 来源与许可

- 来源：Kubernetes 官方文档——RBAC Authorization（https://kubernetes.io/docs/reference/access-authn-authz/rbac/）、Service Accounts（https://kubernetes.io/docs/concepts/security/service-accounts/）、Managing Service Accounts、kube-apiserver 认证/授权/匿名文档、kubectl auth 参考（https://kubernetes.io/docs/reference/kubectl/generated/kubectl_auth/）；AWS EKS/AKS/GKE 控制面审计文档；库内 [Kubernetes.md](../云与容器/防守检查命令卡/Kubernetes.md)。
- 版本：对照 Kubernetes 1.25–1.32 文档与 RBAC/ServiceAccount 字段；TokenRequest/Secret 行为与默认角色随版本变化，取得时间 2026-12-24，上线前在目标版本复核。
- 许可：本卡为库内自写，采用 MIT；Kubernetes 文档 CC BY 4.0（代码示例 Apache-2.0），云厂商文档归各自发布者；仅作事实核对，未复制原文。
- 适用条件：仅用于本人管理或已取得书面授权的 Kubernetes 集群只读审计；RBAC 主体名、绑定关系与审计日志按授权范围保护，不写入公开文档；不修改 RBAC、不创建令牌/Secret、不读取 Secret 内容、不 exec 进入 Pod。

## 证据状态

文档核对。本卡未在真实 Kubernetes 集群执行命令，未采集真实 RBAC 清单或审计事件；命令、字段与判据依据 Kubernetes 官方文档与 CLI 参考整理，上线前需在目标集群版本与托管方式下核对默认绑定、输出字段与权限结果。
