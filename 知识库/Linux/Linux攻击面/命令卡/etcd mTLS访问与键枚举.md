# etcd mTLS 访问与键枚举（R-LNX-03）

- 服务：etcd v3
- 端口：2379/tcp（客户端）、2380/tcp（对等）
- 动作：用客户端证书检查集群健康、枚举键与读取值，并核对明文/无证书拒绝分支
- 工具：`etcdctl`、`openssl`
- 适用系统与版本：etcd 3.5.x；靶场实测 etcd 3.5.30、etcdctl（ETCDCTL_API=3）
- 前提：已取得 etcd 客户端证书/私钥与 CA；仅访问授权集群
- 占位符：`<TARGET_IP>`、`<CA_FILE>`、`<CERT_FILE>`、`<KEY_FILE>`、`<KEY_PATH>`、`<VALUE>`
- 证据状态：靶场实测

## 证书与健康检查

```bash
openssl x509 -in <CERT_FILE> -noout -subject -ext subjectAltName
```
条件：拿到服务端/客户端证书后核对 CN 与 SAN 是否包含目标 IP/DNS 名时使用。
作用：-in 指定证书，-noout 不输出 PCM 正文，-subject 看主题，-ext 看扩展（SAN）。

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://<TARGET_IP>:2379 --cacert <CA_FILE> --cert <CERT_FILE> --key <KEY_FILE> endpoint health
```
条件：持有 CA 与客户端证书、验证 mTLS 客户端端口是否可用时使用。
作用：ETCDCTL_API=3 使用 v3 API，--endpoints 指定目标，--cacert 校验服务端，--cert/--key 提供客户端证书，endpoint health 提交健康探测。

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://<TARGET_IP>:2379 --cacert <CA_FILE> --cert <CERT_FILE> --key <KEY_FILE> --write-out=table endpoint status
```
条件：确认单节点/多节点状态、DB 大小与 leader 时使用。
作用：--write-out=table 以表格输出 ENDPOINT、ID、VERSION、DB SIZE、IS LEADER 等列。

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://<TARGET_IP>:2379 --cacert <CA_FILE> --cert <CERT_FILE> --key <KEY_FILE> --write-out=table member list
```
条件：查看成员名称、peer/client 地址与 learner 状态时使用。
作用：--write-out=table 输出 member list 表格。

## 键枚举与读取

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://<TARGET_IP>:2379 --cacert <CA_FILE> --cert <CERT_FILE> --key <KEY_FILE> get / --prefix --keys-only
```
条件：确认当前证书能枚举的键空间范围（如 Kubernetes 的 `/registry`）时使用。
作用：--prefix 按前缀遍历，--keys-only 只返回键名不返回值。

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://<TARGET_IP>:2379 --cacert <CA_FILE> --cert <CERT_FILE> --key <KEY_FILE> get <KEY_PATH>
```
条件：读取指定键的值（如 Secret、ServiceAccount token 相关键）时使用；仅限授权验证。
作用：按精确键路径读取原始值。

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://<TARGET_IP>:2379 --cacert <CA_FILE> --cert <CERT_FILE> --key <KEY_FILE> put <KEY_PATH> '<VALUE>'
```
条件：仅在授权靶场确认写权限时使用，测试后按需删除测试键。
作用：put 写入键值并返回 OK。

## 失败与拒绝分支

```bash
ETCDCTL_API=3 etcdctl --endpoints=http://<TARGET_IP>:2379 --command-timeout=3s endpoint health
```
条件：验证明文端口是否被启用或拒绝时使用。
作用：--endpoints 使用 http:// 测明文，--command-timeout 防止长时间等待。

```bash
ETCDCTL_API=3 etcdctl --endpoints=https://<TARGET_IP>:2379 --cacert <CA_FILE> --command-timeout=3s endpoint status
```
条件：验证未提供客户端证书时的 mTLS 拒绝行为。
作用：只给 --cacert 不提供 --cert/--key，测试服务端是否强制客户端证书。

## 预期输出与失败分支

- mTLS 健康：`https://<TARGET_IP>:2379 is healthy: successfully committed proposal: took = ...ms`。
- 状态表含 `VERSION 3.5.x`、`DB SIZE`、`IS LEADER true/false`；member list 显示 `started` 与 peer/client 地址。
- 明文访问：`http://<TARGET_IP>:2379 is unhealthy: failed to commit proposal: context deadline exceeded`，日志含 `error reading server preface: EOF`。
- 缺少客户端证书：`Failed to get the status of endpoint ... (context deadline exceeded)`，日志含 `write: broken pipe`。
- 无权限或不存在的键：`Error: ...`；证书 SAN 不匹配：`x509: certificate is valid for ...`。

## 对应检测观测

- API Server 与 etcd 审计/日志中的异常 watch、get、put 与客户端证书主体。
- 对 `/registry/secrets`、ServiceAccount token 的访问，见 [Kubernetes 攻击面检测映射](../../../云与容器/容器与云原生/Kubernetes攻击面/检测映射.md)。
- 主机侧 etcd 证书文件读取与进程命令行，见 [Linux 提权检测映射](../../Linux与内核攻防/Linux提权/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 etcd 3.5.30 靶场实测及 `etcdctl --help`、`man openssl-x509`。
