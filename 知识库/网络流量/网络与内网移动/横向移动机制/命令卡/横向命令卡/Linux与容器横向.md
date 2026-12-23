# Linux 主机与容器横向移动（R-LAT-12）

- 服务：OpenSSH、sudo、Docker Engine、Kubernetes API ｜ 端口：22/tcp、2375/tcp、6443/tcp、Unix 套接字 ｜ 动作：SSH 密钥与 agent 转发、sudo 规则查看、容器套接字访问、Kubernetes 令牌与权限枚举 ｜ 工具：`ssh`、`ssh-keygen`、`ssh-add`、`sudo`、`docker`、`curl`、`kubectl` ｜ 适用系统与版本：Kali GNU/Linux Rolling（OpenSSH 10.6p1、Docker 28.5.2、kubectl 1.36.4） ｜ 前提：已取得授权目标上的密钥、账户或 API 访问能力；容器套接字访问需对应读写权限；Kubernetes 需有效 kubeconfig 或令牌 ｜ 占位符：`<PRIVATE_KEY>`、`<SSH_PORT>`、`<USER>`、`<HOST>`、`<SOCKET>`、`<KUBECONFIG>`、`<POD>`、`<SERVICE_ACCOUNT>`、`<NAMESPACE>` ｜ 证据状态：靶场实测

## SSH 密钥与 agent 转发

`ssh-keygen -y -f <PRIVATE_KEY>`
条件：本地已有私钥且需要导出对应公钥或核对指纹时使用。
作用：从私钥推导 OpenSSH 公钥，输出一行 `ssh-ed25519`/`ssh-rsa` 文本，不连接目标也不修改文件。
`ssh-add -l`
条件：当前 shell 已连接 `ssh-agent`（`SSH_AUTH_SOCK` 存在）时使用。
作用：列出 agent 中的密钥指纹；未启动 agent 时返回 `Could not open a connection to your authentication agent.`。
`ssh-add <PRIVATE_KEY>`
条件：需要把私钥加载进当前 agent 后再登录或转发时使用；私钥文件权限应为 600。
作用：将私钥加入 agent；文件不可读或权限过于宽松时会给出对应错误。
`ssh -A -p <SSH_PORT> -i <PRIVATE_KEY> <USER>@<HOST> 'ssh-add -l'`
条件：目标允许 agent forwarding，且已授权测试该链路时使用。
作用：登录后在远端执行 `ssh-add -l`；若输出本地 agent 的指纹，说明转发成功，可经跳板复用凭据，但会扩大私钥接口暴露面。
`ssh -G -p <SSH_PORT> <USER>@<HOST>`
条件：需要核对客户端实际生效的 SSH 配置（端口、ProxyJump、ForwardAgent）时使用。
作用：只解析配置不连接目标；输出中的 `hostname`、`port`、`forwardagent` 可用于确认参数来源。

判读：本机实测 `ssh-add -l` 无 agent 时报连接失败，启动 agent 并添加密钥后同一命令返回 256 位指纹；`ssh -A` 远端可看到该指纹，不加 `-A` 时远端执行 `ssh-add -l` 仍报无 agent。`ssh -G` 默认显示 `forwardagent no`，只有显式 `-A` 或配置启用时才改变。

## sudo 与容器套接字

`sudo -n -l`
条件：当前账户有 sudo 规则且不希望交互输入口令时使用；需要口令的账户会立即失败而不是挂起。
作用：列出当前账户可执行的 sudo 命令；非免密账户返回需要口令的提示，root 或 NOPASSWD 规则才输出规则列表，不要把口令写进命令行。
`docker -H unix://<SOCKET> version`
条件：当前用户可读 Docker 守护进程 Unix 套接字时使用；未加入 docker 组或不是 root 会报 permission denied。
作用：通过指定套接字读取客户端与服务端版本，确认套接字是否可访问以及 API 版本。
`curl --unix-socket <SOCKET> http://localhost/version`
条件：不依赖 Docker CLI，或需要确认套接字 HTTP 接口可达时使用。
作用：直接请求 Docker Engine API 的 `/version` 并返回 JSON；能读取后可按授权继续枚举容器、镜像与挂载。
`kubectl --kubeconfig <KUBECONFIG> get nodes -o wide`
条件：当前身份有 nodes list 权限时使用；本地精简模拟 API 未提供 nodes 路由，需在真实授权集群核对。
作用：列出节点名、内网地址、操作系统与版本，为 kubelet 与节点侧横向提供入口；失败时先确认权限和资源路由，不要直接判定集群不可达。

判读：本机非 root 账户执行 `sudo -n -l` 只得到需要口令的失败提示，root 下才能列出规则；Docker 套接字在非 root 默认报 `permission denied while trying to connect to the Docker daemon socket`，拥有权限的账户执行 `docker -H unix://<SOCKET> version` 返回服务端版本，`curl --unix-socket` 返回同版本 JSON。服务器返回版本仅证明套接字可达，不等于已获得容器执行权限。

## Kubernetes 令牌与权限

`kubectl --kubeconfig <KUBECONFIG> get pods -n <NAMESPACE>`
条件：kubeconfig 或令牌可用且对 pods 有 list 权限时使用。
作用：列出目标命名空间 Pod 名称与状态，作为日志、令牌和容器访问入口。
`kubectl --kubeconfig <KUBECONFIG> get secrets -n <NAMESPACE>`
条件：当前身份对 secrets 有 list 权限时使用；未授权集群不要尝试。
作用：只列出 Secret 名称与类型，不直接输出值；可发现 ServiceAccount token、镜像拉取密钥或配置对象。
`kubectl --kubeconfig <KUBECONFIG> auth can-i --list`
条件：需要确认当前 ServiceAccount 或用户实际权限时使用。
作用：输出资源与动词矩阵，例如 `pods/exec [create]`、`secrets [get list]`、`serviceaccounts [get list]`，据此选择后续路径。
`kubectl --kubeconfig <KUBECONFIG> auth can-i get secrets --as=system:serviceaccount:<NAMESPACE>:<SERVICE_ACCOUNT>`
条件：当前身份有 impersonate 权限，且需要评估另一个 ServiceAccount 权限时使用。
作用：以 `--as` 冒充 ServiceAccount 做 SubjectAccessReview 查询并输出 `yes`/`no`，不会创建长期对象。
`kubectl --kubeconfig <KUBECONFIG> create token <SERVICE_ACCOUNT> -n <NAMESPACE> --duration=10m`
条件：当前身份有创建 `serviceaccounts/token` 子资源权限时使用。
作用：调用 TokenRequest API 申请指定 ServiceAccount 的短期 JWT；输出即 Bearer 令牌，应只在授权测试期间保存。
`kubectl --kubeconfig <KUBECONFIG> logs <POD> -n <NAMESPACE>`
条件：当前身份对 `pods/log` 有 get 权限时使用。
作用：读取 Pod 日志寻找配置、令牌或服务线索；日志可能含敏感信息，按证据规范脱敏。

判读：本机模拟集群中 `get pods` 返回 Pod 列表，`get secrets` 能列出 Secret 名称，`auth can-i --list` 显示 `pods/exec [create]`、`pods/log [get list]`、`secrets [get list]` 等权限，`create token` 返回短期 JWT；`auth can-i get secrets --as=...` 可区分不同 ServiceAccount 权限。节点、exec 与 port-forward 还依赖具体集群资源与 RBAC，本地精简模拟未实现全部 API，遇到资源类型 NotFound 时转真实授权集群核对。

## 预期输出与失败分支

- `Could not open a connection to your authentication agent.`：未启动 `ssh-agent` 或 `SSH_AUTH_SOCK` 未设置；先在同一 shell 启动 agent 并加载私钥。
- `-A` 登录成功但远端没有 agent 指纹：目标 `sshd` 禁止 `AllowAgentForwarding`，或客户端未实际启用 `ForwardAgent`；检查 `ssh -G` 与目标 `sshd_config`。
- sudo 提示当前账户需要口令：说明不是免密 sudo；属于失败分支，不要尝试未知口令，改用授权规则或 root 环境。
- `permission denied while trying to connect to the Docker daemon socket`：当前用户无权访问 `<SOCKET>`；检查用户组与套接字权限，得到授权后再验证。
- Kubernetes 返回 `Forbidden`/`Unauthorized`：RBAC 或 kubeconfig 权限不足，先用 `auth can-i --list` 缩小可用动作。
- `the server doesn't have a resource type ...`：可能是精简模拟 API 缺少对应路由，也可能是真实集群未安装该资源；以 `api-resources` 与集群版本核对。

## 对应检测观测

- SSH 登录日志中的 `Accepted publickey`、随后由同一会话发起的二次认证，以及 `AllowAgentForwarding`/`ForwardAgent` 配置和 `direct-tcpip` 通道。
- sudo 日志记录 `sudo -n -l` 调用；无口令规则失败也可能在 PAM/sudo 日志留下记录。
- Docker 守护进程 API 的 `/version`、`/containers/json` 等请求，以及 docker 组、套接字权限变更。
- Kubernetes API 审计日志中 `system:serviceaccount` 对 pods、secrets、pods/log、serviceaccounts/token 的 list/get/create 调用和异常 `impersonate` 操作。

## 来源与许可

- 工具版本：OpenSSH 10.6p1、Docker 28.5.2、kubectl 1.36.4（Kali GNU/Linux Rolling 本地隔离环境，2026-12-23 实测）。
- OpenSSH 手册 `ssh(1)`、`sshd_config(5)`、`ssh-add(1)`、`ssh-keygen(1)`；Docker Engine API `/version` 文档；Kubernetes `kubectl auth`、TokenRequest 与 RBAC 文档。
- 许可：OpenSSH BSD，Docker Apache-2.0，Kubernetes Apache-2.0；命令按本地授权测试环境核对。
