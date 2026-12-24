# Kubernetes 权限与审计

适用系统与版本：Kubernetes 1.26–1.32（托管 EKS/AKS/GKE 与自建 kubeadm/RKE 集群；`kubectl` 1.26+、`jq` 1.6+、节点侧 `crictl` 可选） ｜ 权限与前提：需有集群只读权限（可读 RBAC、Pod、Events 与 apiserver 配置/日志的 kubeconfig 或节点 root）；检查审计策略与审计日志通常需控制面节点 root 或集群管理员权限；只读查询，不创建/修改/删除资源、不生成 Token、不修改 RBAC 或审计策略 ｜ 完整命令：见下节，覆盖上下文与版本、RBAC 与 cluster-admin 绑定、ServiceAccount 与令牌挂载、特权 Pod/hostPath、审计策略与审计日志、Events 与 API 访问 ｜ 预期输出或字段样例：`kubectl auth can-i --list`、`kubectl get clusterrolebindings` 的 `roleRef/subjects`、`kubectl get pods -A -o json` 的 `hostNetwork/privileged/hostPath`、`--audit-policy-file`/`--audit-log-path` 启动参数、审计事件 JSON 的 `verb`/`user.username`/`objectRef`/`responseStatus.code` ｜ 失败或空结果判据：`kubectl` 报 `The connection to the server ... was refused`/`Unauthorized`/`Forbidden` 表示集群不可达或 kubeconfig 权限不足；`kubectl auth can-i` 返回 `no` 属权限判定结果而非命令失败；审计日志文件不存在/为空表示未启用审计或输出到 Webhook/远端；`crictl` 报 runtime 连接失败表示节点未配置 CRI 或需 root ｜ 对应事件与日志字段：Kubernetes 审计事件（`audit.k8s.io/v1`，字段 `verb`、`user.username`、`user.groups`、`user.uid`、`sourceIPs`、`objectRef.resource/namespace/name/subresource`、`requestURI`、`responseStatus.code`、`stage`、`stageTimestamp`、`annotations.authorization.k8s.io/decision`/`reason`）；kube-apiserver 日志、kubelet 日志、Events（`reason`、`involvedObject`、`source.component`、`message`、`count`）、`/var/log/kube-audit/audit.log`、`/var/log/kubernetes/audit/`、云托管控制面审计（CloudWatch/EKS、Azure Activity/Diagnostic、Cloud Logging） ｜ 来源与许可：Kubernetes 官方文档（RBAC、Audit、ServiceAccount、Pod Security、Events）、kubectl 参考、crictl/containerd 文档、各云厂商托管 K8s 审计文档；库内自写 MIT；取得 2026-12-24；仅用于授权集群只读检查 ｜ 证据状态：文档核对

## 适用系统与版本

- `kubectl version --short` 在新版本已弃用，改用 `kubectl version -o json` 或 `kubectl version --client`；Pod Security Admission（PSA）在 1.25+ 稳定，替代 PodSecurityPolicy（1.25 移除），能力检查项仍以 PodSecurity 配置与 RBAC 为主。
- RBAC 为默认授权模式（通常 `--authorization-mode=Node,RBAC`）；不同发行版/云厂商的 apiserver 启动方式不同：kubeadm 为 `/etc/kubernetes/manifests/kube-apiserver.yaml` 静态 Pod，EKS 在托管控制面（本地不可见 apiserver 进程，需用云审计/配置查询），AKS/GKE 类似。
- 审计日志输出形式：`--audit-log-path <AUDIT_LOG_PATH>`（文件）、`--audit-webhook-config-file`/`--audit-webhook-mode`（远端）、云托管平台的托管审计（EKS 控制面审计日志需开启 `audit`/`authenticator`/`controllerManager`/`scheduler` 日志类型并投递到 CloudWatch Logs；AKS 通过诊断设置；GKE 通过 Cloud Logging 默认收集 Admin Activity 等）。
- 版本字段差异：审计事件 API 版本 `audit.k8s.io/v1`（1.19+ 正式）；旧集群可能为 `audit.k8s.io/v1beta1`（字段略有不同）。`kubectl auth can-i --list` 需 1.18+。

## 权限与前提

- 只读检查需要：`get/list` ClusterRole/ClusterRoleBinding/Role/RoleBinding、ServiceAccount、Pod、Secret 元数据、Event；读取审计策略/日志、apiserver 日志、kubelet 日志需节点 root 或云平台只读日志权限；模拟其他账号权限用 `kubectl auth can-i --as=...` 需要 `impersonate` 权限（集群管理员通常有，普通只读账号没有）。
- 只读边界：不执行 `kubectl create/apply/patch/delete/exec/cp/port-forward`、不创建 TokenRequest/Secret、不修改 RBAC、不滚动重启控制面；`kubectl auth can-i --as=system:serviceaccount:...` 只做权限判定，不产生实际调用；读取 Secret 内容（`kubectl get secret -o yaml`）会暴露凭据，本卡只查元数据与类型，不读取 `data`/`stringData`。
- 占位符 `<NS>`、`<SA>`、`<POD_NAME>`、`<CLUSTER_NAME>`、`<APISERVER_POD>`、`<AUDIT_POLICY_PATH>`、`<AUDIT_LOG_PATH>`、`<NODE>`、`<PROJECT_ID>`/云侧占位按现场替换。
- 多集群：`kubectl config get-contexts` 确认上下文；对每个上下文分别执行或显式加 `--context <CONTEXT>`，避免误查集群。

## 完整命令

```bash
# 1) 上下文、版本与集群基本信息
kubectl config current-context
kubectl config get-contexts
kubectl cluster-info
kubectl version -o json 2>/dev/null | jq -r '.serverVersion.gitVersion, .clientVersion.gitVersion' 2>/dev/null || kubectl version --client
kubectl get nodes -o wide

# 2) RBAC 权限清单：当前身份能做什么、特权绑定、通配规则、非系统主体
kubectl auth can-i --list
kubectl auth can-i --list -n <NS>
# 以 ServiceAccount 身份评估（只判定，不实际调用；需 impersonate 权限）
kubectl auth can-i --list --as=system:serviceaccount:<NS>:<SA> -n <NS>
kubectl auth can-i create clusterrolebindings --as=system:serviceaccount:<NS>:<SA>
# 绑定到 cluster-admin 的所有主体（含 Group/User/ServiceAccount）
kubectl get clusterrolebindings -o json | jq -r '.items[] | select(.roleRef.name=="cluster-admin") | .metadata.name as $n | .subjects[]? | "\($n)\t\(.kind)\t\(.namespace // "-")\t\(.name)"'
# 通配权限（verbs 或 resources 含 "*"）的 ClusterRole/Role 及其绑定
kubectl get clusterroles -o json | jq -r '.items[] | select(any(.rules[]?; ((.verbs // []) | index("*")) or ((.resources // []) | index("*")))) | .metadata.name' | sort
kubectl get clusterrolebindings -o json | jq -r '.items[] | select(.roleRef.name as $r | ($r=="cluster-admin") or ($r=="edit") or ($r=="admin")) | "\(.metadata.name)\t\(.roleRef.name)\t\([.subjects[]? | "\(.kind):\(.namespace // "-")/\(.name)"] | join(","))"'
# 非系统主体绑定（排除 system: 前缀的默认绑定，关注 user/自定义组/SA）
kubectl get clusterrolebindings -o json | jq -r '.items[] | select((.subjects // []) | any((.name // "") | startswith("system:") | not)) | [.metadata.name, .roleRef.name, ([.subjects[]? | "\(.kind):\(.namespace // "-")/\(.name)"] | join(","))] | @tsv' | head -60
kubectl get rolebindings -A -o wide
# 自定义 RBAC 对象与聚合角色
kubectl get clusterroles,roles -A -o json | jq -r '.items[] | select(.metadata.labels == null or (.metadata.labels["kubernetes.io/bootstrapping"] // "") != "rbac-defaults") | [.kind, (.metadata.namespace // "-"), .metadata.name, (.aggregationRule != null | tostring)] | @tsv' | head -60

# 3) ServiceAccount 与令牌挂载：默认 SA 自动挂载、绑定高风险角色、长期 token Secret
kubectl get serviceaccounts -A
kubectl get serviceaccounts -A -o json | jq -r '.items[] | select(.automountServiceAccountToken != false) | "\(.metadata.namespace)/\(.metadata.name)"' | head -80
# 默认 SA 是否自动挂载（Pod 级 automountServiceAccountToken 未显式关闭时继承）
kubectl get pods -A -o json | jq -r '.items[] | select((.spec.automountServiceAccountToken // true) == true and ((.spec.serviceAccountName // "default") == "default")) | "\(.metadata.namespace)/\(.metadata.name)"' | head -60
# 旧式长期 token Secret 元数据（只看名称与类型，不读 data）
kubectl get secrets -A --field-selector type=kubernetes.io/service-account-token -o custom-columns=NS:.metadata.namespace,NAME:.metadata.name,AGE:.metadata.creationTimestamp 2>/dev/null | head -40
# 关键命名空间（kube-system）中的高权限 SA 绑定
kubectl get clusterrolebindings -o json | jq -r '.items[] | .subjects[]? | select(.kind=="ServiceAccount") | "\(.namespace)/\(.name)\t\(.roleRef.name // "")"' 2>/dev/null | head -40
kubectl get rolebindings -n kube-system -o json | jq -r '.items[] | .subjects[]? | select(.kind=="ServiceAccount") | "\(.namespace)/\(.name)"' 2>/dev/null | sort -u

# 4) Pod 安全基线：特权容器、host 命名空间、hostPath、危险 capability、以 root 运行、未限制 seccomp
kubectl get pods -A -o json | jq -r '.items[] | select(.spec.hostNetwork==true or .spec.hostPID==true or .spec.hostIPC==true or any(.spec.containers[]?; (.securityContext.privileged // false) == true) or any(.spec.volumes[]?; has("hostPath"))) | [.metadata.namespace, .metadata.name, (.spec.hostNetwork|tostring), (.spec.hostPID|tostring), (.spec.hostIPC|tostring), ([.spec.volumes[]? | select(has("hostPath")) | "\(.hostPath.path)(\(.hostPath.type // "-"))"] | join(",")), ([.spec.containers[]? | select((.securityContext.privileged // false)==true) | .name] | join(","))] | @tsv' 2>/dev/null
# hostPath 路径重点是 /var/run/docker.sock、/run/containerd/containerd.sock、/var/lib/kubelet、/etc、/root、/、/proc、/sys
kubectl get pods -A -o json | jq -r '.items[] | .metadata.namespace as $ns | .metadata.name as $p | .spec.volumes[]? | select(has("hostPath")) | select(.hostPath.path | test("docker.sock|containerd.sock|crio.sock|/var/lib/kubelet|^/$|^/etc$|^/root|^/proc|^/sys|/var/run$")) | "\($ns)/\($p)\t\(.hostPath.path)"' 2>/dev/null
# 危险 capability 与 root 运行、seccomp/AppArmor 配置
kubectl get pods -A -o json | jq -r '.items[] | select(any(.spec.containers[]?; ((.securityContext.capabilities.add // []) | any(. == "SYS_ADMIN" or . == "NET_ADMIN" or . == "PTRACE" or . == "SYS_PTRACE" or . == "ALL" or . == "SYS_MODULE")))) | "\(.metadata.namespace)/\(.metadata.name)"' 2>/dev/null
# Namespace 安全标签（Pod Security Admission）
kubectl get ns -o json | jq -r '.items[] | [.metadata.name, (.metadata.labels["pod-security.kubernetes.io/enforce"] // "-"), (.metadata.labels["pod-security.kubernetes.io/audit"] // "-"), (.metadata.labels["pod-security.kubernetes.io/warn"] // "-")] | @tsv' | head -60

# 5) 审计策略与 apiserver 启动参数（控制面节点；托管集群改查云侧配置/审计日志）
ps -ef | grep '[k]ube-apiserver' | tr ' ' '\n' | grep -E '^--(audit|authorization|anonymous|enable-admission)' | sort
ls -la /etc/kubernetes/manifests/kube-apiserver.yaml 2>/dev/null
grep -nE 'audit|admission|authorization-mode|anonymous-auth|encryption-provider|profiling' /etc/kubernetes/manifests/kube-apiserver.yaml 2>/dev/null | head -40
# 读取有效审计策略（若为文件挂载或 ConfigMap 指向的路径）
ls -la <AUDIT_POLICY_PATH> 2>/dev/null
grep -nE 'level:|resources:|verbs:|namespaces:|omitStages:|userGroups:|users:' <AUDIT_POLICY_PATH> 2>/dev/null | head -80
# 审计日志文件与最近事件（限制读取量；常见 /var/log/kube-audit/audit.log、/var/log/kubernetes/audit/audit.log）
ls -la /var/log/kube-audit/ /var/log/kubernetes/audit/ 2>/dev/null
tail -n 2000 <AUDIT_LOG_PATH> 2>/dev/null | jq -c 'select(.kind=="Event") | {ts:.stageTimestamp, verb, user:.user.username, groups:.user.groups, src:.sourceIPs, obj:(.objectRef | if . == null then null else "\(.resource)/\(.namespace // "-")/\(.name // "-")/\(.subresource // "-")" end), code:.responseStatus.code, uri:.requestURI}' | tail -30
# 高危 API 操作聚焦：Secrets 读取、RBAC 变更、exec/attach/portforward、集群级资源
tail -n 50000 <AUDIT_LOG_PATH> 2>/dev/null | jq -c 'select(.kind=="Event") | select(.verb=="create" or .verb=="patch" or .verb=="update" or .verb=="delete" or .verb=="get" or .verb=="list") | select((.objectRef.resource // "") | test("^(secrets|clusterrolebindings|rolebindings|clusterroles|roles|pods/exec|pods/attach|pods/portforward|serviceaccounts/token|nodes)$")) | {ts:.stageTimestamp, verb, user:.user.username, src:.sourceIPs, obj:"\(.objectRef.resource)/\(.objectRef.namespace // "-")/\(.objectRef.name // "-")/\(.objectRef.subresource // "-")", code:.responseStatus.code}' | tail -40

# 6) Events、控制面与 kubelet 日志：本地/节点视角补充
kubectl get events -A --sort-by=.lastTimestamp 2>/dev/null | tail -40
kubectl get events -A --field-selector type=Warning 2>/dev/null | tail -40
# 控制面与节点日志（自建集群在控制面/节点本地执行；按发行版服务名不同）
journalctl -u kube-apiserver --since "-24h" --no-pager 2>/dev/null | tail -60
journalctl -u kubelet --since "-24h" --no-pager 2>/dev/null | grep -iE 'error|forbidden|unauthorized|exec|hostpath|privileged|failed' | tail -60
journalctl -u kube-controller-manager -u kube-scheduler --since "-24h" --no-pager 2>/dev/null | tail -40
ls -la /var/log/pods/ /var/log/containers/ 2>/dev/null | head -20
# 节点运行时与 kubeconfig/静态 Pod 配置
ls -la /etc/kubernetes/ 2>/dev/null | head -20
stat -c '%a %U:%G %n' /etc/kubernetes/admin.conf /etc/kubernetes/kubelet.conf /etc/kubernetes/controller-manager.conf /etc/kubernetes/scheduler.conf 2>/dev/null
```

## 预期输出或字段样例

- `kubectl auth can-i --list` 输出表格列 `Resources Non-Resource URLs Resource Names Verbs`，形如 `pods/exec [] [] [create]`、`secrets [] [] [get list]`、`*.* [] [] [*]`（最后一种为全通配，需重点确认）。
- `kubectl get clusterrolebindings -o json | jq ...` 输出形如 `cluster-admin-bind\tGroup\t-\tsystem:masters`、`<CUSTOM_CRB>\tServiceAccount\t<NS>\t<SA>`。
- `kubectl get clusterroles` 通配筛选输出形如 `cluster-admin`、`system:masters` 或自定义 `<CUSTOM_ROLE>`；需逐一核对谁绑定。
- `kubectl get pods -A -o json | jq ...` 高危行形如 `<NS>\t<POD>\thostNetwork=false\thostPID=false\thostIPC=false\t/var/run/docker.sock(File)\t`、`<NS>\t<POD>\t...\t/var/lib/kubelet(Directory)\t<CONTAINER>`。
- 审计事件 JSON（合成样例）：
  `{"kind":"Event","apiVersion":"audit.k8s.io/v1","level":"RequestResponse","auditID":"<AUDIT_ID>","stage":"ResponseComplete","requestURI":"/api/v1/namespaces/<NS>/secrets/<NAME>","verb":"get","user":{"username":"system:serviceaccount:<NS>:<SA>","groups":["system:serviceaccounts","system:serviceaccounts:<NS>","system:authenticated"],"uid":"<UID>"},"sourceIPs":["192.0.2.10"],"objectRef":{"resource":"secrets","namespace":"<NS>","name":"<NAME>","apiVersion":"v1"},"responseStatus":{"metadata":{},"code":200},"stageTimestamp":"2026-01-05T00:00:00.000000Z","annotations":{"authorization.k8s.io/decision":"allow","authorization.k8s.io/reason":"RBAC: allowed by ClusterRoleBinding..."}}`
- apiserver 启动参数输出形如 `--audit-log-path=/var/log/kube-audit/audit.log`、`--audit-policy-file=/etc/kubernetes/audit/policy.yaml`、`--authorization-mode=Node,RBAC`、`--anonymous-auth=false`；缺失审计参数或 `--anonymous-auth=true` 需在基线中确认风险与设计意图。
- Events 行形如 `5m <NS> <POD> Warning FailedCreate ...`、`... Normal Scheduled ...`；`kubectl get events -A` 列 `LAST SEEN TYPE REASON OBJECT MESSAGE`。
- 典型异常：非系统主体绑定 `cluster-admin`/通配权限（尤其 `ServiceAccount` 可读全集群 `secrets` 或 `pods/exec`）；`default` ServiceAccount 自动挂载且具写权限；Pod 使用 `privileged`/`hostPID`/`hostNetwork`/`hostPath` 挂载运行时 socket；审计策略缺少对 `secrets`、`pods/exec`、RBAC 变更的 `Metadata`/`RequestResponse` 记录；审计日志为空/被停用；`--anonymous-auth=true` 且 RBAC 给 `system:anonymous` 权限；`admin.conf` 可被非 root 读取；kubelet 日志出现大量 `Forbidden`/`Unauthorized` 探测。

## 失败或空结果判据

- `kubectl` 报 `The connection to the server <API_SERVER>:6443 was refused`、`Unable to connect to the server`：kubeconfig 未配置、VPN/跳板网络不通或集群故障；先 `kubectl config current-context`、检查 KUBECONFIG 环境变量。
- `error: You must be logged in to the server (Unauthorized)`：凭据过期/证书过期/OIDC token 失效；重新认证（需授权流程），不要修改集群证书。
- `Error from server (Forbidden)`：当前身份缺少对应资源 `get/list` 权限；属权限判定结果，记录具体资源与 verb，申请只读审计权限，不使用 `--as` 越权（除非已获 impersonate 授权）。
- `kubectl auth can-i --as=...` 报 `Forbidden: ... cannot impersonate`：缺少 impersonate 权限；改用管理员提供的 RBAC 清单或 JQ 读 API，或请集群管理员导出只读摘要。
- `kubectl get pods -A -o json | jq` 无输出或报 `parse error`：`kubectl` 报错输出到 stdout 被 jq 当作 JSON；分离 stderr 并先验证 `kubectl get pods -A -o json | jq -r '.items | length'` 非 0。
- 审计日志文件不存在或 `tail` 为空：apiserver 未启用文件审计、输出到 webhook/远端、路径非默认，或当前节点非控制面；查 `ps -ef | grep kube-apiserver` 参数与云侧托管审计配置（EKS/AKS/GKE 需在云侧开启与查询）。
- 审计日志中 `kind` 非 `Event` 或字段缺失：可能是旧版 `audit.k8s.io/v1beta1` 或日志被截断/行非完整 JSON；先用 `head -1` 看实际格式，再用 `jq -R 'fromjson? // empty'` 容错，勿将解析失败当作“无审计事件”。
- `journalctl -u kube-apiserver` 无日志：静态 Pod 日志通常在节点 journald 的 `kubelet`/容器运行时日志或 `/var/log/pods/kube-system_kube-apiserver-<NODE>/...`；托管集群控制面日志不在节点本地。
- `kubectl get secrets ...` 只看到元数据：这是预期行为（本卡不读取 Secret `data`）；若需检查 Secret 数量/类型/创建时间，使用 `-o custom-columns` 与 `--field-selector type=...`。
- `kubectl get events` 默认保留时间短（通常 1 小时左右，取决于 `--event-ttl`），历史事件需从审计日志或监控系统获取；空 Events 不代表无操作。
- 无靶场/集群实际执行：本卡所有命令与字段为文档核对，实际输出字段和权限结果取决于集群版本、云厂商托管方式与 RBAC 配置。

## 对应事件与日志字段

- Kubernetes 审计事件（`audit.k8s.io/v1`，JSON 行格式，文件/Webhook/云日志）：
  - 身份与来源：`user.username`（普通用户、`system:serviceaccount:<NS>:<SA>`、`system:node:<NODE>`）、`user.groups`（`system:authenticated`、`system:serviceaccounts:<NS>`、`system:masters`）、`user.uid`、`sourceIPs[]`、`userAgent`。
  - 请求与对象：`verb`（`get`/`list`/`watch`/`create`/`update`/`patch`/`delete`/`deletecollection`）、`requestURI`、`objectRef.resource`（`secrets`、`pods`、`pods/exec`、`clusterrolebindings`、`serviceaccounts` 等）、`objectRef.subresource`（`exec`/`attach`/`portforward`/`token`）、`objectRef.namespace`、`objectRef.name`、`objectRef.apiGroup`、`requestObject`/`responseObject`（依审计级别 `level` 决定是否记录：`None`/`Metadata`/`Request`/`RequestResponse`）。
  - 结果与阶段：`responseStatus.code`（`200`/`201`/`403`/`404` 等）、`stage`（`RequestReceived`/`ResponseStarted`/`ResponseComplete`/`Panic`）、`stageTimestamp`、`annotations["authorization.k8s.io/decision"]`（`allow`/`forbid`）、`annotations["authorization.k8s.io/reason"]`（RBAC 绑定名）、`level`。
  - 审计策略：`--audit-policy-file` 引用 YAML，规则含 `level`、`resources`（`group`/`resources`/`resourceNames`）、`verbs`、`namespaces`、`userGroups`、`users`、`omitStages`；缺少对 `secrets`/`pods/exec`/`rbac.authorization.k8s.io` 的规则会导致关键行为无记录。
- kube-apiserver 日志：默认 stderr → 节点 journald/kubelet 日志或容器日志；常见字段/行包含 `verb`、`resource`、`namespace`、`user`、`HTTP status`、`requestURI`；Webhook 审计配置含 `--audit-webhook-config-file`、`--audit-webhook-mode=batch|blocking`。
- kubelet 与容器运行时：`journalctl -u kubelet` 含 Pod 创建/失败/镜像拉取/`Forbidden`；`/var/log/pods/<NS>_<POD>_<UID>/<CONTAINER>/*.log`、`/var/log/containers/<POD>_<NS>_<CONTAINER>-<ID>.log`（符号链接）。
- Kubernetes Events：字段 `metadata.name`、`involvedObject.{kind,namespace,name,uid}`、`reason`、`message`、`type`（`Normal`/`Warning`）、`count`、`firstTimestamp`/`lastTimestamp`、`source.component`/`host`；常见安全相关 `reason`：`FailedCreate`、`FailedMount`、`FailedAttachVolume`、`BackOff`、`Killing`、`Unauthorized`。
- 云托管集群审计来源（仅文档核对方向，具体字段见对应云 CLI 检查卡）：
  - EKS：控制面审计日志需在集群 `logging` 配置中启用 `audit` 等类型并写入 CloudWatch Logs（日志组 `/aws/eks/<CLUSTER_NAME>/cluster`）。
  - AKS：Azure Diagnostic Settings 将 `kube-audit`/`kube-audit-admin` 类别送到 Log Analytics/Storage/Event Hub。
  - GKE：Cloud Audit Logs 中的 Admin Activity/Data Access 审计（`k8s.io` `protoPayload.methodName` 等），见 `Azure与GCP.md`。
- 关联要点：RBAC 静态配置（谁能做什么）与审计日志（谁实际做了什么）需交叉核对；高权限 ServiceAccount 令牌挂载 + `secrets` 读取 + `pods/exec` 通常是横向/提权链关键节点；Pod Security 配置与特权 Pod 清单用于确认基线。

## 来源与许可

- 依据：Kubernetes 官方文档（https://kubernetes.io/docs/）——RBAC Authorization、Auditing、Service Accounts、Pod Security Admission、Events、`kubectl` 参考（https://kubernetes.io/docs/reference/kubectl/）；Kubernetes API 参考（`audit.k8s.io/v1`）；crictl（https://github.com/kubernetes-sigs/cri-tools）与 containerd 文档；AWS EKS 控制面日志文档（https://docs.aws.amazon.com/eks/）、Azure AKS 诊断日志文档（https://learn.microsoft.com/azure/aks/）、Google GKE 审计日志文档（https://cloud.google.com/kubernetes-engine/docs/）。
- 版本：对照 Kubernetes 1.26–1.32 文档与当前稳定版 `kubectl` 参考；RBAC/审计字段与 `kubectl` 输出随版本微调，云托管控制面审计配置以各云厂商当前文档为准。取得时间：2026-12-24；个别 jq 表达式与云侧日志类别需在目标集群版本上核对。
- 许可：本卡为库内自写，采用 MIT；Kubernetes 文档为 CC BY 4.0，代码示例为 Apache-2.0，各云厂商文档版权归其所有，仅作事实核对，未复制原文。第三方材料遵守原许可，详见各项目/厂商发布页。
- 适用条件：仅用于本人管理或已取得书面授权的 Kubernetes 集群只读检查；RBAC、ServiceAccount、Secret 元数据与审计日志属敏感信息，按授权范围采集；不读取 Secret 内容、不修改集群资源与配置、不执行 `exec/port-forward`；任何变更（RBAC、审计策略、Pod 配置）须另行授权并准备回滚。

## 证据状态

文档核对。本卡未在真实集群或靶场执行命令，未采集真实审计事件与日志；所有命令、字段与判据依据 Kubernetes 官方文档、CLI 参考与云厂商文档整理，上线前需在目标 Kubernetes 版本、运行时与托管平台上复核权限结果、字段与输出差异。
