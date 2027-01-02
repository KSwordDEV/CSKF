# kubelet 10250 调试端点与 etcd 快照（R-KALI-212）

- 服务：Kubernetes kubelet API（10250/tcp）与 etcd 客户端 API（2379/tcp） ｜ 端口：10250/tcp、2379/tcp ｜ 动作：只读查询 Pod/指标/容器日志，验证 `/run` 命令执行前置，按 etcd v3 API 枚举 Secret 键并保存快照 ｜ 工具：`curl`、`etcdctl`、`etcdutl` ｜ 适用系统与版本：Kubernetes 1.30+（kubelet API 路径按官方文档）；etcdctl/etcdutl v3.5+（v3 API） ｜ 前提：仅限书面授权的 Kubernetes 隔离靶场；kubelet 10250 与 etcd 2379 可达；`/run` 会执行容器命令、etcd 快照包含全量键值，均属高影响操作，必须限定范围、使用无害命令并保护输出 ｜ 占位符：`<NODE_IP>`、`<NAMESPACE>`、`<POD_NAME>`、`<CONTAINER_NAME>`、`<COMMAND>`、`<ETCD_IP>`、`<CA_CERT>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<SNAPSHOT_FILE>` ｜ 证据状态：文档核对

## kubelet 只读端点

`curl -k https://<NODE_IP>:10250/pods`
条件：已确认节点属于授权靶场、10250/tcp 可达，且当前认证方式允许读取 Pod 列表时使用；`-k` 仅用于实验环境跳过证书校验。
作用：GET kubelet `/pods` 返回节点上的 Pod 列表与容器状态；`/pods` 是 kubelet 只读端点，但匿名访问取决于 `--anonymous-auth` 与授权模式，生产应关闭匿名并启用 Webhook；401/403 时改用 Bearer Token 或客户端证书，不要反复猜测。

`curl -k https://<NODE_IP>:10250/metrics`
条件：需要只读查看 kubelet/容器指标且认证允许时使用。
作用：返回 Prometheus 文本指标，可能包含节点、容器、镜像与标签信息；属于只读端点，但仍可能暴露拓扑；需要时加 `Authorization: Bearer` 或客户端证书。

`curl -k 'https://<NODE_IP>:10250/containerLogs/<NAMESPACE>/<POD_NAME>/<CONTAINER_NAME>?tailLines=100'`
条件：已确认命名空间、Pod 与容器名，且授权允许读取容器日志时使用；只取有限行。
作用：GET `/containerLogs/{namespace}/{pod}/{container}` 读取容器日志；`tailLines=100` 限制输出量，`timestamps=true` 可加时间戳；日志可能含密钥或业务数据，按敏感材料处理，404 时核对 Pod/容器名与 UID 形式。

## kubelet 命令执行验证

`curl -k -X POST 'https://<NODE_IP>:10250/run/<NAMESPACE>/<POD_NAME>/<CONTAINER_NAME>?cmd=<COMMAND>'`
条件：仅在明确授权、允许命令执行的隔离靶场使用；`/run` 不是只读端点，必须使用无害命令（如 `id`/`hostname`）并记录影响。
作用：当前 kubelet 的 `getRun` 从 URL query 读取 `cmd`（不是表单 body），在目标容器内执行并返回输出；命令含空格/`&` 时要 URL 编码；需要相应授权，部分集群禁用或由准入策略限制；禁止用于持久化、横向或修改业务。

## etcd 只读枚举与快照

`etcdctl --endpoints=https://<ETCD_IP>:2379 --cacert=<CA_CERT> --cert=<CLIENT_CERT> --key=<CLIENT_KEY> get --prefix --keys-only /registry/secrets`
条件：已取得 etcd 客户端证书、2379/tcp 可达且明确授权读取键空间时使用；`--keys-only` 只列键名，避免直接导出 Secret 值。
作用：按前缀列出 `/registry/secrets` 下的键；去掉 `--keys-only` 会返回键值（通常为 protobuf/敏感内容），只在必要时使用；`-w json` 可结构化输出，结果按最高敏感级别保护。

`etcdctl --endpoints=https://<ETCD_IP>:2379 --cacert=<CA_CERT> --cert=<CLIENT_CERT> --key=<CLIENT_KEY> snapshot save <SNAPSHOT_FILE>`
条件：授权靶场需要留存 etcd 一致性快照时使用；确认磁盘、权限和保存位置，快照包含全量键值与 Secret。
作用：调用 etcdctl v3 `snapshot save` 保存快照；可用 `etcdutl snapshot status <SNAPSHOT_FILE> -w table` 核对 revision/hash；快照不得离开授权环境，测试后按敏感数据清理。

## 预期输出与失败分支

- 10250 返回 401/403：kubelet 关闭了匿名访问或启用 Webhook 授权；使用授权 Token/客户端证书并核对 `--anonymous-auth`、`--authorization-mode`，不要暴力尝试。
- 10250 连接拒绝或 TLS 错误：确认节点 IP、端口、防火墙与证书；`-k` 只解决证书校验，不绕过网络/认证；生产不要用 `-k`。
- `/pods` 返回 404/空：路径或版本不符、认证主体无权、或端点被禁用；对照 `/runningpods`、kubelet 日志与 API 版本，不要把空结果当成无 Pod。
- `/containerLogs` 404：命名空间/Pod/容器名不匹配或 Pod 已重建；核对 UID、容器名与 kubelet 版本，不要用日志端点做文件读取。
- `/run` 返回 405/403 或输出为空：方法必须 POST，且当前 kubelet 从 URL query 读取 `cmd`；任务单中的 `-d 'cmd=...'` 可能被忽略，改用 `?cmd=<COMMAND>` 并确认授权/准入策略，失败时停止。
- etcd 2379 TLS/认证失败：核对 `--cacert`/`--cert`/`--key`、SNI/证书 CN 与 endpoint；未授权时不要使用跳过校验或匿名访问。
- `get --prefix` 输出二进制/乱码：etcd v3 中 Secret 值为 protobuf/二进制；用 `--keys-only` 先枚举，确需读取时用 `-w json` 并限制范围。
- `snapshot save` 失败：检查磁盘、目录权限、etcd 健康与客户端证书；快照包含敏感数据，失败/成功产物都要登记和清理。
- 鉴权差异：kubelet 默认匿名请求会映射为 `system:anonymous`，默认授权模式可能放行；不同发行版/kubeadm 会加固，必须以目标 kubelet 启动参数和实际 401/403 为准。

## 对应检测观测

- kubelet/节点：10250 的 `/pods`、`/metrics`、`/containerLogs`、`/run` 请求、HTTP 状态与来源；kubelet 日志、节点审计/EDR 中的 `curl` 命令行与 TLS 连接。
- etcd：2379 的客户端证书 CN、TLS 连接、`get --prefix`/`snapshot save` 请求；etcd 日志与指标、快照文件落地和磁盘写入。
- 集群审计：API Server 对 `nodes/proxy` 的 `get`/`create`（若经 API Server 代理）、`nodes/pods`/`nodes/metrics` 细粒度授权、ServiceAccount Token 使用；结合 Kubernetes 审计日志与 [Kubernetes 攻击面检测映射](../../Kubernetes攻击面/检测映射.md)。
- ATT&CK：容器与资源发现对应 T1613（Container and Resource Discovery），未受保护的容器 API/Secret 访问对应 T1552.007（Container API）；`/run` 命令执行属于容器管理面操作，需单独授权与记录。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未在真实集群运行 `curl`/`etcdctl`，未读取真实 Secret 或执行容器命令。
- Kubernetes 官方文档 `Kubelet authentication/authorization`（匿名请求、Webhook、`nodes/proxy` 与 `/pods`/`/metrics` 细粒度授权）；`kubernetes/kubernetes` 的 kubelet server 路由（`/pods`、`/metrics`、`/containerLogs`、`/run`）。
- etcd v3.5 文档：`etcdctl snapshot save`、`etcdutl snapshot status`、etcdctl v3 `get --prefix` 与 `--cacert`/`--cert`/`--key` 客户端 TLS；curl `-k`/`--data-urlencode` 文档。
- 取得 2027-01-01 UTC；仅限授权 Kubernetes 隔离靶场，其他版本/发行版的 kubelet 认证与 etcd 配置需按目标文档复核。
