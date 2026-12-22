# Kubernetes kubeconfig 与 API 枚举（R-LNX-03）

- 服务：Kubernetes API Server
- 端口：6443/tcp（或 kubeconfig 中 server 指定的端口）
- 动作：检查 kubeconfig 配置（隐去令牌）、确认 API 可达性与可枚举资源
- 工具：`kubectl`、`grep`、`awk`
- 适用系统与版本：kubectl 1.30+；靶场实测 kubectl 1.36.4 对 1.34 API
- 前提：持有可用的 kubeconfig 或显式 `--server`/令牌；仅访问授权集群
- 占位符：`<KUBECONFIG>`、`<TARGET_IP>`、`<PORT>`、`<PATH>`
- 证据状态：靶场实测

## kubeconfig 检查

```bash
grep -v token <KUBECONFIG>
```
条件：查看集群、上下文与用户结构但不想把令牌打印到终端历史时使用。
作用：-v 反向匹配，过滤掉包含 `token` 的行后再显示。

```bash
kubectl config view --minify --raw -o jsonpath='{.users[0].user.token}' | awk '{print "len=" length($0), "head=" substr($0,1,4) "..."}'
```
条件：需要确认当前上下文令牌是否存在及其长度时使用，不输出完整令牌。
作用：--minify 只显示当前上下文，--raw 取原始值不脱敏，-o jsonpath 取出 token，awk 只打印长度与前 4 位。

```bash
kubectl config current-context
```
条件：确认 kubectl 当前使用的 context（集群+用户+命名空间）时使用。
作用：打印当前生效的上下文名称。

## API 可达性与资源

```bash
kubectl version
```
条件：确认客户端与服务端版本及是否存在版本偏差时使用。
作用：同时打印 Client/Server 版本；版本偏差超出 ±1 个次版本会给出 warning。

```bash
kubectl api-resources
```
条件：枚举服务端支持的 API 资源类型、命名空间属性与 Kind 时使用。
作用：打印 NAME、SHORTNAMES、APIVERSION、NAMESPACED、KIND 表。

```bash
kubectl cluster-info
```
条件：查看控制面与附加服务入口时使用；需要对应 API 资源可访问。
作用：输出 cluster-info 端点，失败时提示 `kubectl cluster-info dump`。

```bash
kubectl --server=https://<TARGET_IP>:<PORT> --request-timeout=2s version
```
条件：绕过 kubeconfig 直接测试目标 API 端口可达性时使用。
作用：--server 指定 API Server 地址，--request-timeout 限制连接/请求等待时间。

```bash
KUBECONFIG=<PATH> kubectl get pods
```
条件：验证指定 kubeconfig 路径有效性与错误回退行为时使用。
作用：KUBECONFIG 环境变量覆盖配置路径；路径不存在时客户端回退到 `localhost:8080`。

## 预期输出与失败分支

- 版本输出：`Client Version: vX.Y.Z`、`Server Version: vX.Y.Z`；偏差过大出现 `Warning: version difference ... exceeds the supported minor version skew of +/-1`。
- 资源表：按 `NAME SHORTNAMES APIVERSION NAMESPACED KIND` 列出如 `nodes v1 false Node`、`pods v1 true Pod`。
- 未知资源：`error: the server doesn't have a resource type "<名>"`；服务端 NotFound：`Error from server (NotFound): Unable to list "/v1, Resource=pods": the server could not find the requested resource`。
- 端口不可达：`The connection to the server <TARGET_IP>:<PORT> was refused - did you specify the right host or port?`。
- 配置路径错误：日志出现 `couldn't get current server API group list: Get "http://localhost:8080/api?timeout=32s": dial tcp 127.0.0.1:8080: connect: connection refused`。

## 对应检测观测

- API Server 审计日志中的 `configmaps`/`pods` 列表、`system:anonymous` 或异常 User-Agent 请求。
- 未授权枚举资源类型与 cluster-info 探测，见 [Kubernetes 攻击面检测映射](../../../云与容器/容器与云原生/Kubernetes攻击面/检测映射.md)。
- 网络层的 6443 端口扫描与频繁 401/403，见 [网络检测与协议日志检测映射](../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 kubectl 1.36.4 靶场实测及 `kubectl --help`、`kubectl auth --help`。
