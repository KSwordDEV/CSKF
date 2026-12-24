# 容器/K8s 控制面审计（B-AUDIT-28）

面向 Kubernetes 控制面（kube-apiserver、etcd、kubelet、kube-scheduler/controller-manager）与 Dashboard 的只读配置核对、访问日志查询与异常事件规则方向。覆盖 etcd 访问暴露与认证、kubelet 端口/证书认证、Dashboard 暴露与 RBAC、API 审计日志字段及基线；容器逃逸条件与运行态检查见 B-K8S-04/B-AUDIT-22。

适用系统与版本：Kubernetes 1.24+（审计、RBAC、kubelet 配置结构以 1.24–1.30 文档为准；1.24 起移除内置 `kube-dashboard` 部署方式需另装）、etcd 3.5+、kubeadm 或托管控制面；`kubectl` 1.24+、`jq` 1.6+、`ss`/`journalctl`；Linux 控制面节点（systemd/static Pod） ｜ 权限与前提：只读 `kubectl get/describe/auth can-i` 与读取节点日志/静态 Pod 清单需受限只读账户或节点管理员；API 审计日志需集群预先启用 `--audit-policy-file` 与 `--audit-log-path`/webhook 输出；kubelet/etcd 日志与配置读取需节点 SSH/日志平台权限；本卡只读，不修改 RBAC、审计策略、kubelet 配置、etcd 数据、Dashboard 部署或防火墙 ｜ 完整命令：见下节，覆盖 `kubectl` 配置与 RBAC/Dashboard 查询、节点进程/端口/静态 Pod 参数、kubelet 配置与日志、etcd 监听与认证核对、API 审计日志 `jq` 过滤 ｜ 预期输出或字段样例：`authorization-mode=Node,RBAC`、`anonymous-auth=false`、`client-cert-auth=true`；kubelet `authentication.anonymous.enabled: false`、`authorization.mode: Webhook`；审计 `verb=create resource=secrets responseStatus.code=201`、`user.username=system:anonymous`、`401/403` 突增；Dashboard Service 类型 `LoadBalancer`/`NodePort`；clusterrolebinding 指向 `cluster-admin` ｜ 失败或空结果判据：集群未启用审计时无 audit 日志（不能证明无可疑 API 调用）；托管集群可能无法直接读控制面节点/日志，需改用云审计与 API Server 日志平台；`kubectl` 权限不足返回 `Forbidden` 时记录采样缺口；etcd 端口仅监听 `127.0.0.1` 时外部无连接属正常；kubelet 10250 返回 401 不等于未暴露认证面，需看匿名认证与授权模式 ｜ 对应事件与日志字段：Kubernetes Audit 字段 `auditID`、`stage`、`requestURI`、`verb`、`user.username`、`user.groups`、`sourceIPs`、`userAgent`、`objectRef.resource`/`namespace`/`name`、`responseStatus.code`、`annotations.authorization.k8s.io/decision`；kubelet journald/日志、etcd 日志、API Server 日志（各组件日志路径 `<LOG_PATH>`）；云侧 LB/Flow 日志补充外部访问；字段 `authentication`/`authorization` 决策 ｜ 来源与许可：Kubernetes 官方文档（Auditing、kube-apiserver 参数、kubelet 配置、RBAC Good Practices、Dashboard）、etcd 文档、Linux journald/ss 手册、NIST SP 800-190/800-204、MITRE ATT&CK T1609/T1610/T1611/T1613；库内自写 MIT；取得 2026-12-24；仅用于授权集群与自建隔离实验集群 ｜ 证据状态：文档核对

## 适用系统与版本

- kube-apiserver：控制面入口（6443/tcp，可自定义）；关键参数包括 `--authorization-mode`、`--anonymous-auth`、`--audit-policy-file`、`--audit-log-path`、`--audit-log-maxage/maxbackup/maxsize`、`--audit-webhook-config-file`、`--kubelet-certificate-authority`、`--kubelet-client-certificate/key`、`--tls-cert-file/key`、`--client-ca-file`、`--enable-bootstrap-token-auth`、`--service-account-issuer` 等；1.20+ 已移除 `--insecure-port`。kubeadm 集群静态 Pod 清单通常位于 `/etc/kubernetes/manifests/`。
- 审计日志是 Kubernetes API 访问的核心证据：`audit-policy.yaml` 需显式配置规则与级别（`None`/`Metadata`/`Request`/`RequestResponse`），未配置时默认不记录或只在 cloud provider 审计里保留；`Metadata` 级别可满足多数行为审计，`Request`/`RequestResponse` 会记录请求体/响应体（需防敏感数据如 Secret、Token 落盘）。
- etcd：通常监听 2379（client）与 2380（peer），kubeadm 默认经本地回环或控制面网络通信；重要参数 `--client-cert-auth=true`、`--trusted-ca-file`、`--cert-file`/`--key-file`、`--peer-client-cert-auth`、`--listen-client-urls`、`--advertise-client-urls`。etcd 集群本身不产生类似 API 审计的应用审计日志，访问审计主要依赖 API 审计、网络流量/防火墙与 etcd 自身日志中的认证/连接错误；高敏感数据在 `/registry/...` 路径下，禁止在检查中导出 Secret 明文。
- kubelet：HTTPS 端口 10250/tcp（认证/授权后提供 API），10248 健康检查；旧版 10255 只读端口已默认禁用/移除。认证由 `authentication.x509.clientCAFile`、`authentication.anonymous.enabled`（默认 false）、`authentication.webhook.enabled`；授权由 `authorization.mode`（推荐 `Webhook`，对应 API Server 的 `--authorization-mode` 包含 Node）。kubelet 配置通常在 `/var/lib/kubelet/config.yaml`（kubeadm）或 `KubeletConfiguration`。
- Dashboard：新版本仅通过 Helm/清单单独部署，默认命名空间 `kubernetes-dashboard`；风险点在 Service 暴露为 `NodePort`/`LoadBalancer`/Ingress 公网、参数 `--enable-skip-login`/`--enable-insecure-login`、绑定 `cluster-admin` 的 ServiceAccount、以及绕过认证的 Ingress 配置；新版 Dashboard 默认仅支持 token 登录但仍需确认部署参数与 RBAC。

## 权限与前提

- 只读集群检查使用低权限/只读 kubeconfig，避免使用 `cluster-admin` 日常排查；`kubectl auth can-i --list --as=...` 为只读模拟查询，不创建资源。
- 节点侧 `ps`、`ss`、读取 `/etc/kubernetes/manifests`、`/var/lib/kubelet/config.yaml`、`journalctl` 需要节点授权与 SSH 审计记录；多节点/多 master 需逐一或批量只读采集并记录节点名。
- 审计日志通常体量大且可能含敏感请求体，读取前确认保留期与访问审批；`jq` 过滤只输出审计字段，不导出完整 Secret/Token/请求体；原始日志留在授权平台/`work/`。
- 本卡只读：不执行 `kubectl create/apply/patch/delete`、不执行 `kubectl exec/attach/port-forward` 到业务 Pod、不修改 RBAC 与 etcd、不重启控制面；隔离验证在自建 kind/minikube/kubeadm 实验集群进行，保存集群配置、日志、清理记录。
- 占位符：`<KUBECONFIG>`、`<NODE>`、`<MASTER_IP>`、`<NODE_IP>`、`<AUDIT_LOG>`、`<LOG_PATH>`、`<START_TIME>`、`<END_TIME>`、`<NS>`、`<SA>`、`<USER>`、`<SOURCE_IP>`。

## 完整命令

### 集群信息、控制面参数与暴露面（只读）

```bash
# 1) 上下文、版本与系统组件
kubectl --kubeconfig <KUBECONFIG> config current-context
kubectl --kubeconfig <KUBECONFIG> version
kubectl --kubeconfig <KUBECONFIG> get nodes -o wide
kubectl --kubeconfig <KUBECONFIG> get pods -n kube-system -o wide

# 2) API Server 启动参数（托管/静态 Pod 均可尝试从 Pod spec 读取）
kubectl --kubeconfig <KUBECONFIG> get pod -n kube-system -l component=kube-apiserver \
  -o jsonpath='{range .items[*]}{.metadata.name}{"\n"}{range .spec.containers[0].command[*]}{@}{" "}{end}{"\n"}{end}'

# 3) 匿名认证与授权：system:anonymous 不应有有效权限
kubectl --kubeconfig <KUBECONFIG> auth can-i --list --as=system:anonymous
kubectl --kubeconfig <KUBECONFIG> get clusterrolebinding -o json |
  jq -r '.items[] | select((.subjects // [])[]?.name == "system:anonymous" or (.subjects // [])[]?.name == "system:unauthenticated") |
  [.metadata.name, .roleRef.name, (.subjects // [] | map(.name // .kind) | join(","))] | @tsv'

# 4) 全集群高权限绑定/通配权限与 ServiceAccount token 暴露（只读）
kubectl --kubeconfig <KUBECONFIG> get clusterrolebindings -o json |
  jq -r '.items[] | select(.roleRef.name == "cluster-admin") | [.metadata.name, (.subjects // [] | map((.kind // "") + ":" + (.namespace // "-") + ":" + (.name // "")) | join(","))] | @tsv'
kubectl --kubeconfig <KUBECONFIG> get roles,rolebindings -A -o json |
  jq -r '.items[] | select(.rules != null and ((.rules[] | select(.verbs[]? == "*" or .resources[]? == "*" or .apiGroups[]? == "*")) // null) != null) | [.kind, .metadata.namespace, .metadata.name] | @tsv'
```

参数说明：`jsonpath` 直接打印启动参数，避免整份 Pod YAML 过长；托管集群可能无法读取控制面 Pod 参数，此时改用云审计/托管日志与控制台配置核对并记录缺口；`auth can-i --list --as=` 只模拟权限，不产生修改。

### 节点侧：控制面进程、监听端口、kubelet 与 etcd（只读，逐节点执行）

```bash
# 1) 控制面进程命令行（只读；systemd 托管则用 systemctl cat 辅助核对）
ps -eo pid,user,args | grep -E 'kube-apiserver|kube-controller-manager|kube-scheduler|etcd|kubelet' | grep -v grep
# 静态 Pod 清单（kubeadm）：只查看 command/flags，不修改
ls -l /etc/kubernetes/manifests/ 2>/dev/null
grep -nE 'authorization-mode|anonymous-auth|audit|client-cert-auth|listen-client-urls|insecure|kubelet-certificate-authority' \
  /etc/kubernetes/manifests/kube-apiserver.yaml /etc/kubernetes/manifests/etcd.yaml 2>/dev/null

# 2) 控制面相关监听端口与进程（需要 root 看全量进程）
ss -lntp | grep -E ':(6443|2379|2380|10248|10250|10257|10259|8443|3000|8001)\b' || true

# 3) kubelet 配置与运行状态（只读）
systemctl status kubelet --no-pager 2>/dev/null | head -30
grep -nE 'clientCAFile|anonymous|mode:|x509|webhook|port:|rotateCertificates' /var/lib/kubelet/config.yaml 2>/dev/null
ls -l /var/lib/kubelet/pki/ 2>/dev/null

# 4) 控制面组件近时间窗异常日志（错误/认证失败/证书/etcd 连接）
journalctl -u kubelet --since '<START_TIME>' --until '<END_TIME>' --no-pager |
  grep -Ei 'certificate|rotat|unauthorized|forbidden|failed|error|token' | tail -120
journalctl -u etcd --since '<START_TIME>' --until '<END_TIME>' --no-pager |
  grep -Ei 'auth|tls|reject|error|leader|raft|embed' | tail -120
# kubeadm 静态 Pod 日志常落在 /var/log/pods 或 /var/log/containers，无 systemd unit 时改用：
ls /var/log/pods/kube-system_kube-apiserver-* 2>/dev/null | head
```

参数说明：`ss -lntp` 中应重点核对 etcd 2379 是否监听 `0.0.0.0`/公网地址、kubelet 10250 是否对非节点网络开放；`grep` 配置只读列关键项，不打印证书私钥；静态 Pod 日志路径因 kubeadm/CRI 版本不同以节点实际目录为准。

### etcd 认证与只读健康核对（使用既有证书或只读权限）

```bash
# 端点与健康状态（需提供授权客户端证书与 CA；不要输出证书私钥）
ETCDENDPOINTS="https://<MASTER_IP>:2379"
etcdctl --endpoints="${ETCDENDPOINTS}" \
  --cacert=<CA_CERT> --cert=<CLIENT_CERT> --key=<CLIENT_KEY> \
  endpoint health --cluster
etcdctl --endpoints="${ETCDENDPOINTS}" \
  --cacert=<CA_CERT> --cert=<CLIENT_CERT> --key=<CLIENT_KEY> \
  endpoint status --cluster -w table

# 若检查认证配置：核对监听地址、client-cert-auth 与 AWS/Azure 托管 etcd 差异
ps -eo args | grep -E '[e]tcd' | tr ' ' '\n' | grep -E 'listen-client-urls|advertise-client-urls|client-cert-auth|trusted-ca-file|peer-client-cert-auth'
```

参数说明：`etcdctl endpoint health/status` 只读取端点状态，不读写键值；不要在排查中用 `etcdctl get /registry/...` 导出 Secret 或大量数据，如确需核对键存在性须经授权并最小化字段。托管集群（EKS/AKS/GKE 等）通常不暴露 etcd，应以云审计和 API 审计为准并在证据中注明。

### Dashboard 暴露与 RBAC（只读）

```bash
# 1) 查找 Dashboard 工作负载、Service、Ingress 与参数
kubectl --kubeconfig <KUBECONFIG> get deploy,svc,ingress -A | grep -i dashboard || true
kubectl --kubeconfig <KUBECONFIG> get deploy -n <NS> -o json |
  jq -r '.items[] | select(.metadata.name|test("dashboard";"i")) |
    [.metadata.name, (.spec.template.spec.containers[0].args // [] | join(" "))] | @tsv'

# 2) Dashboard 使用的 ServiceAccount 与绑定（含 cluster-admin 绑定）
kubectl --kubeconfig <KUBECONFIG> get sa -n <NS> -o wide 2>/dev/null || true
kubectl --kubeconfig <KUBECONFIG> get clusterrolebindings,rolebindings -A -o json |
  jq -r '.items[] | select((.subjects // [])[]?.namespace == "<NS>" or ((.subjects // [])[]?.name // "")|test("dashboard";"i")) |
    [.kind, .metadata.namespace, .metadata.name, .roleRef.name,
     ((.subjects // [] | map((.kind // "") + ":" + (.name // "")) | join(",")))] | @tsv'

# 3) 模拟 Dashboard SA 权限（不执行任何资源操作）
kubectl --kubeconfig <KUBECONFIG> auth can-i --list \
  --as=system:serviceaccount:<NS>:<SA>
```

参数说明：Dashboard Deployment 参数中 `--enable-skip-login`、`--enable-insecure-login` 为高风险配置；Service `type=NodePort/LoadBalancer` 或 Ingress 指向公网需结合云安全组/防火墙核对实际暴露面；`auth can-i` 输出中 `*` 表示通配权限，需与业务必要性核对。

### API 审计日志过滤（离线，字段按 `<AUDIT_LOG>` 格式核对）

```bash
# 1) 高风险动作：Secret 读取/创建、Pod exec/attach/port-forward、RBAC 修改、匿名请求
jq -c 'select(.verb=="create" or .verb=="update" or .verb=="patch" or .verb=="delete" or .verb=="get" or .verb=="list") |
  select((.objectRef.resource // "") == "secrets" or
         (.requestURI // "")|test("/(exec|attach|portforward|proxy)(/|\\?)") or
         (.objectRef.resource // "")|test("^(roles|rolebindings|clusterroles|clusterrolebindings|serviceaccounts|pods)$") or
         (.user.username // "")|test("^system:anonymous$|^system:serviceaccount:")) |
  {ts:.requestReceivedTimestamp, stage:.stage, verb:.verb, user:.user.username,
   groups:.user.groups, ip:(.sourceIPs // [] | join(",")), ua:.userAgent,
   uri:.requestURI, ns:.objectRef.namespace, name:.objectRef.name,
   code:.responseStatus.code, decision:.annotations["authorization.k8s.io/decision"],
   reason:.annotations["authorization.k8s.io/reason"]}' <AUDIT_LOG> | head -200

# 2) 认证/授权失败与未知敏感操作突增（401/403 初筛）
jq -r 'select(.responseStatus.code == 401 or .responseStatus.code == 403) |
  [.requestReceivedTimestamp, .responseStatus.code, .verb, .user.username,
   (.sourceIPs // [] | join(",")), .requestURI, .userAgent] | @tsv' <AUDIT_LOG> | head -200

# 3) 外部源 IP 访问（排除节点/管理网段后人工复核；网段以合成示例表示）
jq -c 'select(((.sourceIPs // []) | map(test("^(10\\.|192\\.168\\.|172\\.(1[6-9]|2[0-9]|3[01])\\.|127\\.|::1$") | not) | any)) |
  {ts:.requestReceivedTimestamp, user:.user.username, verb:.verb, uri:.requestURI,
   ip:.sourceIPs, code:.responseStatus.code, ua:.userAgent}' <AUDIT_LOG> | head -100
```

参数说明：`<AUDIT_LOG>` 可能是每行一个 JSON 的本地日志或由 webhook/日志平台导出的 JSONL，先确认格式（`head -1`）；字段名以 Kubernetes 审计事件结构（`audit.k8s.io/v1`）为准；只输出必要字段，不导出 `requestObject`/`responseObject` 中的 Secret 与令牌。

## 预期输出或字段样例

```text
# kubectl auth can-i --list --as=system:anonymous（合成）
Resources  Non-Resource URLs  Resource Names  Verbs
# 若出现 selfsubjectaccessreviews / healthz 之外的通配权限需复核 API Server 匿名认证与绑定

# API Server 参数片段（合成）
--authorization-mode=Node,RBAC --anonymous-auth=false --audit-policy-file=/etc/kubernetes/audit-policy.yaml --audit-log-path=/var/log/kube-apiserver/audit.log --client-cert-auth=true

# kubelet 配置片段（合成）
authentication:
  anonymous:
    enabled: false
  x509:
    clientCAFile: /etc/kubernetes/pki/ca.crt
authorization:
  mode: Webhook

# 审计事件（合成）
{"kind":"Event","apiVersion":"audit.k8s.io/v1","level":"Metadata","stage":"ResponseComplete",
 "requestReceivedTimestamp":"2026-12-24T01:00:00Z","verb":"create","user":{"username":"system:serviceaccount:default:ci"},
 "sourceIPs":["192.0.2.25"],"userAgent":"kubectl/v1.30",
 "objectRef":{"resource":"pods","namespace":"prod","name":"debug","apiGroup":""},
 "requestURI":"/api/v1/namespaces/prod/pods/debug/exec?command=sh&stdin=true",
 "responseStatus":{"code":101},"annotations":{"authorization.k8s.io/decision":"allow"}}

# Dashboard 暴露（合成）
kubernetes-dashboard  LoadBalancer  192.0.2.50  <port>/<port>
```

判读要点：重点核对 `--anonymous-auth` 是否被显式关闭、`authorization-mode` 是否包含 `RBAC`/`Node`、审计是否启用且覆盖 Secrets/exec/attach/RBAC/认证失败；`sourceIPs` 出现公网或非管理网段且 `user.username` 为高权限/`system:anonymous`/异常 ServiceAccount 为高优先级；Dashboard 的 skip-login、cluster-admin 绑定、NodePort/LoadBalancer/Ingress 暴露与无认证访问需结合网络边界日志复核；kubelet 若监听非回环地址且匿名认证开启/授权 `AlwaysAllow` 属高风险配置，需验证从非节点网络是否可达（仅授权范围）。

## 失败或空结果判据

- `kubectl` 返回 `Unauthorized`/`Forbidden`/无法连接：kubeconfig 失效、权限不足或 API Server 不可达；记录缺口并改用有权限的只读角色/日志平台，不能把无输出当作无风险。
- 集群未启用审计或 `<AUDIT_LOG>` 为空：无法从审计侧回溯 API 调用，需确认 `kubectl get pod -n kube-system ...` 参数中是否配置 `--audit-policy-file`/`--audit-log-path` 或云审计；空结果不代表没有 exec/Secret 访问。
- 托管控制面（EKS/AKS/GKE 等）看不到 etcd/kubelet 参数与节点 SSH：属架构差异，改用云审计日志、云平台控制面日志、节点池配置与安全组/暴露面核对，并在报告标注不可得项。
- `journalctl -u etcd` 无 unit：etcd 以静态 Pod/容器运行；改查 `/var/log/pods`、`/var/log/containers` 或通过 `kubectl logs -n kube-system etcd-<NODE>`（只读日志，不进入容器）并按节点定位。
- `ss` 看不到进程名/完整端口：非 root 权限；升级只读采集权限或改由节点管理器/安全基线平台采集，记录采集视角。
- Dashboard 未在 `<NS>` 找到：可能安装在自定义命名空间或未部署；用全集群 `grep -i dashboard` 搜索并核对 Helm release，不要把未搜到当作不存在。
- 审计字段缺失：审计级别为 `None` 或策略未覆盖该资源；核对 `audit-policy.yaml` 规则级别与输出后端，必要时在授权变更窗口调整并复验（本卡不执行修改）。
- 隔离验证注意：仅在自建 kind/minikube/kubeadm 实验集群验证审计事件与规则命中，保存实验集群配置、审计日志、规则命中与清理记录，不向生产集群写入测试资源或对真实控制面做暴露探测。

## 对应事件与日志字段

- Kubernetes Audit（`audit.k8s.io/v1`）：`auditID`、`stage`（RequestReceived/ResponseStarted/ResponseComplete/Panic）、`requestReceivedTimestamp`、`requestURI`、`verb`、`user.username`、`user.groups`、`user.uid`、`impersonatedUser`、`sourceIPs`、`userAgent`、`objectRef.resource`/`namespace`/`name`/`apiGroup`/`apiVersion`、`responseStatus.code`、`requestObject`/`responseObject`（仅在高审计级别出现，注意敏感数据）、`annotations["authorization.k8s.io/decision"]`、`annotations["authorization.k8s.io/reason"]`；日志路径 `/var/log/kube-apiserver/audit.log` 或 webhook 接收端 `<LOG_PATH>`。
- kubelet：`journalctl -u kubelet`/kubelet 日志，关注 `certificate rotation`、`unauthorized`、`failed to authenticate`、`x509`、`TLS handshake`、`authorization denied`、镜像拉取与容器启动失败；配置 `/var/lib/kubelet/config.yaml` 与 `/var/lib/kubelet/pki/` 证书到期时间。
- etcd：etcd 日志 `journalctl -u etcd`/容器日志中的 `tls: failed to verify client certificate`、`authentication`、`raft`、`leader`、`rejected connection`、`embed`；缺少应用级审计，需要外部网络/防火墙连接日志补充；不要记录 `--key-file` 私钥内容。
- API Server/其他控制面：`kube-apiserver` 访问/错误日志、`kube-scheduler`/`kube-controller-manager` 日志；`kubectl get events -A`（只读但保留期短，需结合采集）。
- 网络与云侧：API Server 6443、kubelet 10250、etcd 2379/2380 的防火墙/安全组/云 Flow/VPC Flow 日志（`srcaddr`、`dstaddr`、`dstport`、`action`、`bytes`）；负载均衡/Ingress 访问日志用于核对 Dashboard 外部暴露。
- 主机与运行时：Linux `audit`/`journald`/进程与网络事件（B-AUDIT-22）、容器运行时日志、镜像/供应链校验记录；相关字段与路径占位符统一 `<AUDIT_LOG>`、`<LOG_PATH>`、`<START_TIME>`、`<END_TIME>`。

## 检测规则方向与误报基线

- 规则方向：`system:anonymous`/`system:unauthenticated` 成功执行查询或写操作；401/403 在短时间内大量出现（凭据失效、令牌暴力或 ServiceAccount 权限探测）；高权限操作如创建/修改 RBAC、创建 ClusterRoleBinding 到 cluster-admin、读取大量 Secret、`pods/exec`/`attach`/`port-forward`、创建特权 Pod/挂载 hostPath、修改 audit 配置；非预期 `sourceIPs`（公网、办公网外、非管理网段）访问 6443/10250/2379；异常 `userAgent`（curl、不常见 kube 客户端、自动化脚本）或同一身份多源 IP 并发；Dashboard Service 暴露类型变更、绑定 cluster-admin、`--enable-skip-login` 参数出现；kubelet 匿名认证开启/授权 AlwaysAllow、etcd 监听公网或 `client-cert-auth=false`；节点侧异常进程访问 `/var/lib/kubelet/pki`、`/etc/kubernetes`、etcd 数据目录或控制面端口扫描线索（需结合主机/网络事件）。
- 误报基线：正常 CI/CD ServiceAccount 批量创建 Pod/Secret 与 `kubectl` 集群管理操作、健康探针与监控对 `/healthz`/`/metrics` 的匿名/受限访问、kubeadm 证书轮换与节点加入时的 401/证书错误、弹性伸缩与发布窗口的集中 API 调用、云厂商控制面探针、合规扫描器的只读 list/get、Dashboard 维护窗口、节点网络变更导致的源 IP 变化。建议以角色/ServiceAccount 基线、管理源 IP 白名单、变更日历、审计级别与保留期建模，规则分级：匿名成功/Secret 批量读取/cluster-admin 绑定变更为高优先级，单次 403 或 list 调用先关联上下文再判断。

## 来源与许可

- 来源：Kubernetes 官方文档：Auditing <https://kubernetes.io/docs/tasks/debug/debug-cluster/audit/>、kube-apiserver 参数参考 <https://kubernetes.io/docs/reference/command-line-tools-reference/kube-apiserver/>、kubelet 配置与认证/授权 <https://kubernetes.io/docs/reference/access-authn-authz/kubelet-authn-authz/>、RBAC Good Practices <https://kubernetes.io/docs/concepts/security/rbac-good-practices/>、Dashboard 文档 <https://kubernetes.io/docs/tasks/access-application-cluster/web-ui-dashboard/>；etcd 文档与配置 <https://etcd.io/docs/>；Linux `ss`/`journalctl` 手册页；NIST SP 800-190（容器安全指南）、NIST SP 800-204 系列；MITRE ATT&CK T1609（Container Administration Command）、T1610（Deploy Container）、T1611（Escape to Host）、T1613（Container and Resource Discovery）。版本：Kubernetes 1.24–1.30 公开文档、etcd 3.5；取得时间：2026-12-24；许可：Kubernetes 文档 CC BY 4.0（按其条款署名使用）、etcd 文档 Apache-2.0 等按其许可证提供，仅作事实核对与命令整理；适用条件：仅用于授权 Kubernetes 集群与控制面节点只读检查，隔离实验仅限自建集群。
- 项目补写部分（命令组合、字段归纳、判据、规则方向与误报基线）：MIT，见 [来源及许可说明](../../参考资料/来源说明/本项目自写片段.md)。
- 证据状态：文档核对（命令、参数、审计字段与事件按 Kubernetes/etcd 官方文档与工具手册整理，未在真实集群或实验集群运行；上线前按目标 Kubernetes/etcd 版本、托管方式与日志后端复核命令、字段与审计策略）。
