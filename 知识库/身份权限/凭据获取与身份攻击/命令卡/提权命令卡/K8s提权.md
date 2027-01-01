# 容器与 Kubernetes 提权（R-PE-07）

服务：Kubernetes API Server、RBAC、kubelet（10250）、etcd（2379）与节点容器运行时 ｜ 端口：6443/tcp、10250/tcp、2379/tcp ｜ 动作：只读核对当前 kubeconfig 权限、RBAC 提权动词（escalate/bind/impersonate/update）、节点代理与 kubelet 匿名/认证入口、etcd 与特权容器条件；在授权测试集群创建/应用 RBAC 绑定、describe 验证与 kubectl cp 文件核对 ｜ 工具：`kubectl`、`curl`、`jq`、`etcdctl` ｜ 适用系统与版本：Kubernetes 1.2x–1.3x；kubectl 1.36.4、etcdctl 3.5.30（隔离靶场核对） ｜ 前提：授权隔离集群或本地模拟 API/kubelet；原卡只读；R-KALI-210 补写的 create/apply/cp 会创建/修改 RBAC 或复制 Pod 文件，必须在测试集群、测试 ServiceAccount 上记录、验证并回滚 ｜ 占位符：`<NODE_IP>`、`<NAMESPACE>`、`<SA_NAME>`、`<KUBECONFIG_FILE>`、`<BINDING>`、`<RBAC_YAML>`、`<POD_NAME>`、`<POD_PATH>`、`<LOCAL_PATH>`、`<CONTAINER>`、`<CA_CERT>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<SECRET_NAME>` ｜ 证据状态：靶场实测（原卡）；文档核对（R-KALI-210 补写）

## 身份与 RBAC 权限自检

`kubectl --kubeconfig <KUBECONFIG_FILE> auth whoami -o json`
条件：确认当前上下文使用哪个用户/ServiceAccount 与绑定的组，作为权限核对起点时使用。
作用：`auth whoami` 在 1.27+ 可用，输出 `username` 与 `groups`；对替身（impersonate）请求会显示 `Impersonate-User`；旧版本用 `kubectl auth can-i --list` 替代。
`kubectl --kubeconfig <KUBECONFIG_FILE> auth can-i --list --namespace <NAMESPACE>`
条件：枚举当前身份在指定命名空间内的全部允许动词与资源，寻找 RBAC 提权面时使用。
作用：输出 `Resources`/`Non-Resource URLs`/`Resource Names`/`Verbs` 四列；常见提权项包括 `escalate`/`bind`（roles/rolebindings）与 `impersonate`（users/groups/serviceaccounts）。
`kubectl --kubeconfig <KUBECONFIG_FILE> auth can-i create rolebindings --all-namespaces`
条件：只想判断能否创建/批准角色绑定以完成 RBAC 提权时使用。
作用：输出 `yes`/`no`；返回 `yes` 还需确认被绑定角色权限高于当前身份且允许 `rbac.authorization.k8s.io` 资源写入；对其他资源（如 secrets、pods/exec）用同样命令替换资源名。
`kubectl --kubeconfig <KUBECONFIG_FILE> auth can-i escalate clusterroles --all-namespaces`
条件：判断当前身份是否有 `escalate` 动词可直接改写高权限角色时使用。
作用：`escalate` 允许绕过 RBAC 的权限提升授权检查；只有显式授予该动词才返回 `yes`，否则即使有 `update clusterroles` 也会被拒绝，以 `no - no RBAC policy matched` 呈现。

## nodes/proxy、kubelet 10250 与 etcd

`kubectl --kubeconfig <KUBECONFIG_FILE> get --raw /api/v1/nodes/<NODE_IP>/proxy/pods | jq '.items | length'`
条件：当前身份被授予 `nodes/proxy` 或 `nodes` 子资源时，验证能否代理到 kubelet 与容器数据、作为绕过 API Server 的提权/逃逸路径前检查。
作用：`get --raw` 读取 API 原始响应，`/nodes/<NODE_IP>/proxy/` 前缀由 API Server 转发到该节点的 kubelet；被授权 `nodes/proxy` 时可读取 pods、metrics、logs 甚至 exec，需警惕。
`curl -k https://<NODE_IP>:10250/pods`
条件：确认 kubelet 未启用匿名/弱认证或可读取 Pod 列表、评估 10250 暴露面时使用；仅在授权网络内。
作用：`-k` 忽略自签证书；匿名认证被禁用时返回 `401 Unauthorized` 或 `403 Forbidden`，未禁用时返回 Pod 列表 JSON 含 `<NODE_IP>` 上的容器与挂载信息；`/run/`、`/exec/`、`/logs/` 等调试路由的成功依赖 Authentication/Authorization 配置。
`etcdctl --endpoints=https://<NODE_IP>:2379 --cacert=<CA_CERT> --cert=<CLIENT_CERT> --key=<CLIENT_KEY> get /registry/secrets/<NAMESPACE>/<SECRET_NAME> --keys-only`
条件：取得 etcd 客户端证书与地址（常来自 control-plane 节点静态 Pod manifest 挂载目录）时，核对能否直接读取 API 对象存储时使用。
作用：mTLS 三参数指定 CA 与客户端证书，`--keys-only` 只列键不输出值；正常集群 2379 不对普通节点开放，且 etcd 证书权限通常为 root；缺少证书时返回 `x509: certificate signed by unknown authority` 或 `dial tcp ... connect: connection refused`。

## 特权容器与宿主挂载核对

`kubectl --kubeconfig <KUBECONFIG_FILE> get pods -A -o json | jq -r '.items[] | select(.spec.hostPID==true or .spec.hostNetwork==true or (.spec.containers[].securityContext.privileged==true)) | "\(.metadata.namespace)/\(.metadata.name) hostPID=\(.spec.hostPID // false) hostNet=\(.spec.hostNetwork // false)"'`
条件：枚举已有特权、hostPID、hostNetwork Pod，或验证自己创建测试 Pod 时是否符合条件时使用。
作用：`jq` 筛选三类特权字段并输出命名空间/名称；`privileged: true` 的容器可访问宿主机设备与内核接口，`hostPID` 可看到宿主机进程（`/proc` 与 `nsenter`），是节点提权与逃逸的首要判断条件。
`kubectl --kubeconfig <KUBECONFIG_FILE> get pods -A -o json | jq -r '.items[] | .metadata.namespace + "/" + .metadata.name + " " + ((.spec.volumes // []) | map(select(.hostPath != null) | "hostPath:" + .hostPath.path) | join(","))'`
条件：检查 Pod 是否挂载宿主机路径（如 `/`、`/var/run/docker.sock`、`/var/lib/kubelet`）、判断容器逃逸条件时使用。
作用：`jq` 把 `spec.volumes[].hostPath.path` 拼成列表；只读节点路径可导致凭据/令牌泄露，可写路径可提权到节点 root；空列表说明没有宿主挂载。
`kubectl --kubeconfig <KUBECONFIG_FILE> get clusterrolebindings -o json | jq -r '.items[] | select(.subjects[]?.kind=="ServiceAccount") | .metadata.name + " -> " + .roleRef.name'`
条件：核对默认 ServiceAccount 是否被绑定到 cluster-admin 等高权限角色时使用。
作用：`jq` 过滤 ServiceAccount 主体并投影绑定名与角色名；若 `default` SA 出现在 `cluster-admin` 绑定中，任何能创建 Pod 的主体都可以借其令牌提权，属最高优先级发现。

## RBAC 绑定与文件落地（R-KALI-210 补写）

以下命令会创建/修改集群对象或从 Pod 复制文件；只在授权测试集群、测试 ServiceAccount/测试 Pod 上执行，先记录原对象并在结束前删除。

`kubectl --kubeconfig <KUBECONFIG_FILE> create clusterrolebinding <BINDING> --clusterrole=cluster-admin --serviceaccount=<NAMESPACE>:<SA_NAME>`
条件：已确认测试集群、测试 SA 与 `create clusterrolebindings`/`bind` 权限，且明确允许验证 cluster-admin 绑定时使用；这是高权限变更。
作用：创建 ClusterRoleBinding，把 `cluster-admin` 授予指定 ServiceAccount；成功后用 `describe`/`auth can-i --as` 验证，测试结束必须 `delete clusterrolebinding <BINDING>` 清理；同名对象已存在时改用 apply 或先核对。

`kubectl --kubeconfig <KUBECONFIG_FILE> apply -f <RBAC_YAML>`
条件：已审查 YAML 中的 Role/ClusterRole/RoleBinding/ClusterRoleBinding、namespace、subjects 与 roleRef，并先在测试集群执行 `--dry-run=server` 时使用。
作用：按清单创建或更新 RBAC 对象；`-n` 指定命名空间，`--dry-run=server` 只做服务端校验；apply 可能修改已有同名对象，必须保留原始 YAML 与回滚步骤，结束后 `delete -f <RBAC_YAML>`。

`kubectl --kubeconfig <KUBECONFIG_FILE> describe clusterrolebinding <BINDING>`
条件：绑定创建后，需要只读核对 subjects、roleRef 与创建结果时使用。
作用：显示绑定主体和角色引用；describe 只能证明对象存在，不能证明权限已生效，仍需 `kubectl auth can-i --list --as=system:serviceaccount:<NAMESPACE>:<SA_NAME>` 或实际最小动作验证。

`kubectl --kubeconfig <KUBECONFIG_FILE> cp <NAMESPACE>/<POD_NAME>:<POD_PATH> <LOCAL_PATH>`
条件：仅复制授权测试 Pod 的测试文件；需要 pods/exec 权限且容器内有 `tar`，路径/容器名已确认。
作用：经 API Server 的 exec/tar 通道从 Pod 复制到本地，`-c <CONTAINER>` 指定容器；源路径可为文件/目录，符号链接与权限可能不完整；反向复制会写入 Pod，需单独授权并清理。

`kubectl --kubeconfig <KUBECONFIG_FILE> delete clusterrolebinding <BINDING>`
条件：确认该绑定由本次测试创建、没有其他主体依赖时使用；只删测试绑定。
作用：删除指定 ClusterRoleBinding；删除后再次 `get`/`describe` 确认不存在，并检查是否还需清理 RoleBinding/测试 SA/命名空间。

`kubectl --kubeconfig <KUBECONFIG_FILE> delete -f <RBAC_YAML>`
条件：确认清单只包含本次测试创建的对象、命名空间正确时使用；按清单逆序清理。
作用：删除 YAML 中的 RBAC 资源；执行前核对 `namespace`/`metadata.name`，避免误删共享 ClusterRole/ClusterRoleBinding；删除后复查对象与审计日志。

## 预期输出与失败分支

- `Forbidden`（`error: You must be logged in to the server (Unauthorized)`）表示 kubeconfig 凭据过期或权限不足，先换凭据或改用 `--as` 验证 impersonate 是否被允许。
- `auth can-i` 返回 `no - no RBAC policy matched` 与 `no - RBAC policy matched but denied` 区别在于是否存在 ClusterRole 授权被拒绝项，不能只看 yes/no。
- `curl -k .../pods` 返回 `403 Forbidden` 说明匿名认证开但授权关闭；连接 `connection refused` 说明 kubelet 未监听该地址或端口被网络策略阻断。
- `etcdctl` 缺少参数报 `ETCDCTL_API=3` 或 `--cacert` 必填；`--keys-only` 不支持某些 3.5 命令组合时报错需检查子命令位置。
- `kubectl get pods` 空列表可能是当前身份受 namespace 隔离（需 `-A` + ClusterRole），不代表集群无 Pod。
- `create clusterrolebinding` 报 `Forbidden`/`already exists`：检查 `create clusterrolebindings`、`bind` 权限与同名对象；不要在权限不足时改用更高权限账号，也不要在生产集群创建 cluster-admin 绑定。
- `apply -f` 修改了已有对象：apply 是创建或更新，可能覆盖共享 Role/Binding；先 `--dry-run=server`、备份原对象并确认 namespace/name，测试后按清单删除。
- `describe` 显示绑定但权限未生效：describe 只反映对象字段；用 `auth can-i --list --as=system:serviceaccount:<NAMESPACE>:<SA_NAME>` 或最小动作验证，不要仅凭对象存在下结论。
- `kubectl cp` 失败：容器缺少 `tar`、路径不存在、pods/exec 权限不足或符号链接/权限特殊；先 `kubectl exec -- ls` 核对，复制出的文件按敏感数据保护，反向复制会写入 Pod。
- 清理不完整：删除 ClusterRoleBinding 后还要检查 RoleBinding、测试 SA、命名空间和 `delete -f` 清单对象；保留对象会造成持久化后门或测试权限残留。
- RBAC 变更影响面大：不要把 cluster-admin 绑定、宽泛 `bind`/`escalate` 权限留在集群；只在测试 SA/测试命名空间使用，记录变更人和回滚结果。

## 判读要点

- RBAC 提权项链：`create`/`update` ClusterRole/ClusterRoleBinding（含 `escalate`/`bind`）、`impersonate`、`nodes/proxy`、未受限的 `secrets` 读取是最常见的四类；先从 `auth can-i --list` 与 `--all-namespaces` 判断当前边界，再逐项验证最小动作。
- kubelet 10250 与 etcd 2379 涉及节点网络与客户端证书，通常只有 control-plane/节点侧可达；从 Pod 内探测时需确认是否具备 hostNetwork 或节点网络权限。
- 特权容器/宿主挂载的判断以 Pod spec 字段为准，不凭镜像名；`hostPath` 只读路径与特权标志要分开评估。

## 对应检测观测

- Kubernetes 审计日志：`system:unauthenticated` 或普通 SA 的 `impersonate`、`create rolebindings`、`escalate clusterroles`、`get nodes/proxy` 请求；kubelet 日志的 401/403 与异常 `/pods`、`/exec` 访问。
- 容器侧：Sysmon/EDR 的容器运行时进程、hostPID 节点中 `nsenter`、`/proc` 读取与 `hostPath` 写入；`nodes/proxy` 访问伴随 API Server 与 kubelet 双向连接。
- 对应检测映射：[Kubernetes 攻击面检测映射](../../../../云与容器/容器与云原生/Kubernetes攻击面/检测映射.md)、[容器逃逸检测映射](../../../../云与容器/容器与云原生/容器逃逸/检测映射.md)。
- RBAC/文件落地审计：Kubernetes 审计日志中的 `create/update/delete clusterrolebindings/rolebindings`、`bind`/`escalate`、`impersonate`、`pods/exec`（`kubectl cp` 使用 exec/tar）与 `get secrets`；关注测试 SA 之外的主体、非维护窗口和 cluster-admin 绑定。
- ATT&CK：RBAC 绑定/权限修改对应 T1098（Account Manipulation），容器内命令/文件操作对应 T1609（Container Administration Command）；与既有只读枚举区分，落地操作必须单独授权。
- 相关枚举卡：[容器与运行时](../../../../Linux/Linux攻击面/命令卡/容器逃逸.md)、[docker socket 访问](../../../../Linux/Linux攻击面/命令卡/容器默认权限与特权检查.md)。

## 相关

- 机制正文：[Kubernetes 攻击面](../../../../云与容器/容器与云原生/Kubernetes攻击面/README.md)、[容器逃逸](../../../../云与容器/容器与云原生/容器逃逸/README.md)、[云与容器](../../../../云与容器/README.md)
- 拆解注释：[k8s RBAC 提权与反提升校验](../../../../云与容器/容器与云原生/Kubernetes攻击面/拆解注释/01-k8s-RBAC提权与反提升校验.md)、[kubelet 认证过滤](../../../../云与容器/容器与云原生/Kubernetes攻击面/拆解注释/03-k8s-Kubelet认证过滤与调试路由.md)
- 云身份：[云IAM提权.md](云IAM提权.md)、[云SaaS 红队](../../../../云与容器/云SaaS红队/README.md)
- 既有命令卡：[Linux内核与容器.md](Linux内核与容器.md)、[Linux权限枚举.md](Linux权限枚举.md)
- 目录索引：[提权命令卡/README.md](README.md)、[命令卡/README.md](../README.md)

## 来源与许可

库内出自，项目补写（MIT）；RBAC 动词、kubelet 路由与 Pod spec 字段依据 Kubernetes 官方文档与库内拆解注释，kubectl 1.36.4 与 etcdctl 3.5.30 的语法在隔离靶场核对；未对真实集群执行创建/修改类操作。
- R-KALI-210 补写（`文档核对`）：kubectl 1.36.4 的 `create clusterrolebinding`/`apply -f`/`describe`/`cp`/`delete` 语法与 RBAC `bind`/`escalate` 前提，按 Kubernetes 官方 RBAC 文档与 `kubectl --help` 核对；未在真实/授权集群执行创建、复制或删除。取得 2027-01-01 UTC。
