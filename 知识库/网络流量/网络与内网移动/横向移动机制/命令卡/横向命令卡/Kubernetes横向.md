# Kubernetes 横向（R-LAT-26）

- 服务：Kubernetes API、kubelet、容器工作负载与服务账号 ｜ 端口：6443/tcp、10250/tcp、10255/tcp ｜ 动作：枚举 Pod/Secret/日志、检查 RBAC、签发短期 ServiceAccount 令牌、验证 exec/port-forward 与云身份联动 ｜ 工具：`kubectl`、`curl`、`jq` ｜ 适用系统与版本：Kali GNU/Linux Rolling（kubectl 1.36.4；本地隔离 Kubernetes API 模拟） ｜ 前提：持有有效 kubeconfig 或 ServiceAccount 令牌；需授权集群、命名空间及测试账户；真实集群的节点、kubelet 与镜像版本自行核对 ｜ 占位符：`<KUBECONFIG>`、`<API_SERVER>`、`<TOKEN>`、`<NAMESPACE>`、`<POD>`、`<SERVICE_ACCOUNT>`、`<COMMAND>`、`<LOCAL_PORT>`、`<REMOTE_PORT>`、`<NODE_IP>`、`<KUBELET_PORT>`、`<METADATA_IP>` ｜ 证据状态：靶场实测

## 工作负载、Secret 与权限枚举

`kubectl --kubeconfig <KUBECONFIG> get pods -n <NAMESPACE>`
条件：kubeconfig 或令牌可用且对 pods 有 list 权限时使用。
作用：列出目标命名空间 Pod 名称与状态，作为后续日志、令牌和容器访问入口。
`kubectl --kubeconfig <KUBECONFIG> get secrets -n <NAMESPACE>`
条件：当前身份对 secrets 有 list 权限时使用；未授权集群不要尝试。
作用：只列出 Secret 名称与类型，不直接输出值；可发现 ServiceAccount token、镜像拉取密钥或配置对象。
`kubectl --kubeconfig <KUBECONFIG> auth can-i --list`
条件：需要确认当前 ServiceAccount 或用户可执行动作时使用。
作用：输出资源与动词矩阵，例如 `pods/exec [create]`、`secrets [get list]`、`serviceaccounts [get list]`，据此判断横向路径。
`kubectl --kubeconfig <KUBECONFIG> auth can-i get secrets --as=system:serviceaccount:<NAMESPACE>:<SERVICE_ACCOUNT>`
条件：当前身份有 impersonate 权限，且需要评估其他 ServiceAccount 权限时使用。
作用：以 `--as` 冒充 ServiceAccount 做 SubjectAccessReview 查询并输出 `yes`/`no`，不创建长期对象。
`kubectl --kubeconfig <KUBECONFIG> get pods -o name`
条件：只需要 Pod 名称做后续循环或脚本输入时使用。
作用：输出 `pod/` 加 Pod 名称的列表；与 `-n <NAMESPACE>` 组合可限定测试范围。

判读：本机模拟集群中 `get pods` 返回三个测试 Pod，`get secrets` 能列出 Secret 名称，`auth can-i --list` 显示 `pods/exec [create]`、`pods/log [get list]`、`pods/secrets/serviceaccounts [get list]` 等权限；`--as` 查询可区分只读与高权限 ServiceAccount。只看到 Secret 名称不代表能读取 Secret 内容，需继续核对 `get secrets` 与 RBAC。

## ServiceAccount 令牌、日志与直接 API

`kubectl --kubeconfig <KUBECONFIG> create token <SERVICE_ACCOUNT> -n <NAMESPACE> --duration=10m`
条件：当前身份有创建 `serviceaccounts/token` 子资源权限时使用。
作用：调用 TokenRequest API 签发指定 ServiceAccount 的短期 JWT；输出即 Bearer 令牌，只在授权测试期间使用。
`kubectl --server=<API_SERVER> --token=<TOKEN> --insecure-skip-tls-verify=true get pods -n <NAMESPACE>`
条件：已有短期令牌或导入的 ServiceAccount 令牌，并确认 `<API_SERVER>` 属于授权测试集群时使用。
作用：绕过 kubeconfig 直接以 `<TOKEN>` 访问 API；成功返回 Pod 列表，`401` 表示令牌无效，`403` 表示 RBAC 拒绝。
`kubectl --kubeconfig <KUBECONFIG> logs <POD> -n <NAMESPACE>`
条件：当前身份对 `pods/log` 有 get 权限时使用。
作用：读取 Pod 日志寻找配置、令牌或内部服务线索；日志可能含敏感信息，采集时脱敏。
`kubectl --kubeconfig <KUBECONFIG> exec <POD> -n <NAMESPACE> -- <COMMAND>`
条件：当前身份有 `pods/exec` 的 create 权限，且目标 Pod 处于运行状态、明确授权进入容器时使用。
作用：在容器内执行 `<COMMAND>` 验证权限或读取配置；本地精简模拟未实现 WebSocket 升级，会返回 404/NotFound。
`kubectl --kubeconfig <KUBECONFIG> port-forward <POD> <LOCAL_PORT>:<REMOTE_PORT> -n <NAMESPACE>`
条件：允许 port-forward 且 Pod 正在运行时使用；仅用于授权测试服务连通性。
作用：把本地端口转发到 Pod 端口；Pod 未运行或 API 不支持升级时会返回 `unable to forward port`。
`curl -sk https://<NODE_IP>:<KUBELET_PORT>/pods`
条件：仅在授权测试环境验证 kubelet 只读端点可达性时使用；禁止对未授权节点请求。
作用：查询 kubelet 暴露的 Pod 列表或确认未认证访问是否开放；返回 401/403/404 表示端点存在但被拒绝或不存在。

判读：本机实测 `create token` 返回短期 JWT，`--server`/`--token` 直接调用 API 能列出 Pod；`auth can-i get secrets` 对测试令牌返回 `yes`。`logs` 返回 Pod 日志；本地模拟的 `exec` 返回 `unable to upgrade connection`，`port-forward` 返回 `pod is not running`，这是模拟实现边界，真实集群应按 Pod 状态与 RBAC 核对。kubelet 10250 端点未在本机模拟，按授权环境实测。

## 云身份联动与横向落点

`kubectl --kubeconfig <KUBECONFIG> get pods -n <NAMESPACE> --show-labels`
条件：需要发现带云身份、工作负载或环境标签的 Pod 时使用。
作用：列出 Pod 标签，可识别 `app`、`env`、云平台/工作负载身份相关标记，为云侧权限枚举提供线索。
`curl -s -H "Metadata-Flavor: Google" http://<METADATA_IP>/computeMetadata/v1/instance/service-accounts/default/token`
条件：仅在已进入授权容器/Pod 后，把 `<METADATA_IP>` 指向受控元数据模拟服务时使用；真实环境需确认网络策略。
作用：验证 Pod 是否可读取 GCP 工作负载身份令牌；返回访问令牌说明元数据面可访问，可继续核对云侧 IAM 绑定。
`kubectl --kubeconfig <KUBECONFIG> get serviceaccounts -n <NAMESPACE>`
条件：当前身份对 serviceaccounts 有 list 权限时使用。
作用：列出命名空间中的 ServiceAccount，结合 Pod 的 `serviceAccountName` 判断哪些身份可被冒充或以其运行负载。

判读：本机模拟环境的 `get pods --show-labels`、`get serviceaccounts` 服务端路由需按真实集群核对；元数据命令按 [云与SaaS横向](云与SaaS横向.md) 的受控模拟验证。Kubernetes 到云的横向边界由 Pod 的 ServiceAccount、云工作负载身份绑定和节点元数据策略共同决定；在容器内看到令牌后仍应使用独立授权范围验证，不把令牌写入命令历史。CDK/badPods 一类容器内工具与特权 Pod 创建属于高风险动作，需单独授权并按对应工具文档核对。

## 预期输出与失败分支

- `401 Unauthorized`：令牌缺失、已过期或签名不被 API 接受；确认 `--token` 来源与有效期。
- `403 Forbidden`：令牌有效但 RBAC 拒绝；先用 `auth can-i --list` 或 `--as` 查询确认权限。
- `the server doesn't have a resource type "sa"/"nodes"`：精简模拟 API 缺少资源路由；在真实集群用 `api-resources` 确认资源名和版本。
- `unable to upgrade connection`：`exec` 需要 WebSocket/SPDY 升级，可能被代理、API 版本或本地模拟拒绝；检查 `pods/exec` 权限与 Pod 状态。
- `unable to forward port because pod is not running`：Pod 未运行或端口未声明；先看 `get pods` 状态与容器端口。
- kubelet 端点超时或连接拒绝：`<NODE_IP>`/`<KUBELET_PORT>` 不可达或被网络策略拦截；不要把单次超时等同于未认证开放。

## 对应检测观测

- Kubernetes API 审计日志：对 pods、secrets、pods/log、pods/exec、serviceaccounts 与 `serviceaccounts/token` 的 list/get/create 调用，以及异常 `impersonate`。
- 服务账号令牌异常创建、短时间大量 TokenRequest、Pod 内 curl 访问元数据服务与出站到云 API。
- `exec`/`port-forward` 的连接升级日志、容器内进程与临时文件；节点 kubelet 10250/10255 访问与 401/403 记录。
- 云侧 CloudTrail/GCP Audit Logs 中出现来自集群节点的服务账号令牌调用；结合 Pod 标签、ServiceAccount 与工作负载身份映射排查。

## 来源与许可

- 工具版本：kubectl 1.36.4、curl 8.x（Kali GNU/Linux Rolling 本地隔离环境，2026-12-23 实测）；本地模拟集群只用于验证 API 与权限分支。
- Kubernetes 文档：RBAC、`kubectl auth`、ServiceAccount TokenRequest、Pod 日志、exec/port-forward、kubelet API 与审计日志；云工作负载身份文档。
- 许可：Kubernetes Apache-2.0，kubectl Apache-2.0；CDK/badPods 等第三方工具按其上游许可，使用前确认授权与版本。
