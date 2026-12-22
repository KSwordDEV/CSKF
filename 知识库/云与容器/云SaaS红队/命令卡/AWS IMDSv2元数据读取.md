# AWS IMDSv2 元数据读取（R-CLD-02）

- 服务：AWS Instance Metadata Service
- 端口：80/tcp（`169.254.169.254`）
- 动作：确认 IMDSv1/v2 配置，获取会话令牌并读取实例身份与临时凭据
- 工具：`curl`
- 适用系统与版本：EC2 实例元数据服务 IMDSv2；靶场实测 curl 8.22.0
- 前提：位于 EC2 实例或可访问 `169.254.169.254` 的环境；仅对授权实例操作
- 占位符：`<ROLE_NAME>`
- 证据状态：靶场实测

## IMDSv1 探测与会话令牌

```bash
curl -s -o /dev/null -w '%{http_code}\n' http://169.254.169.254/latest/meta-data/
```
条件：未带令牌先确认实例是否强制 IMDSv2 或仍接受 v1 时使用。
作用：-s 静默，-o /dev/null 丢弃响应体，-w 只打印 HTTP 状态码。

```bash
TOKEN=$(curl -s -X PUT -H 'X-aws-ec2-metadata-token-ttl-seconds: 300' http://169.254.169.254/latest/api/token); echo "${#TOKEN}"
```
条件：需要获取 IMDSv2 会话令牌时使用；TTL 按探测时间设置。
作用：-X PUT 向令牌端点发起 PUT，-H 设置令牌有效期，$(...) 把令牌存入 TOKEN，`${#TOKEN}` 打印长度。

## 元数据读取

```bash
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/
```
条件：已拿到 IMDSv2 令牌后枚举元数据顶层键时使用。
作用：-H 携带令牌头，-s 静默。

```bash
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/iam/security-credentials/
```
条件：需要确认实例绑定了哪个 IAM 角色时使用。
作用：访问 security-credentials 目录列出角色名称。

```bash
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/meta-data/iam/security-credentials/<ROLE_NAME>
```
条件：需要读取该角色的临时 AWS 凭据时使用；输出含敏感字段，仅保存到授权环境。
作用：在角色名后读取临时凭据 JSON。

```bash
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/dynamic/instance-identity/document
```
条件：需要实例 ID、区域、账号 ID、私网 IP 与实例配置文件 ARN 时使用。
作用：访问 instance-identity/document 返回实例身份 JSON。

```bash
curl -s -H "X-aws-ec2-metadata-token: $TOKEN" http://169.254.169.254/latest/user-data
```
条件：需要查看实例启动时注入的 user-data（可能含引导脚本/凭据引用）时使用。
作用：读取 `/latest/user-data` 文本。

## 预期输出与失败分支

- 无令牌访问 `/latest/meta-data/`：HTTP `401`（IMDSv2 强制）或 200 列表（v1 仍启用）。
- 令牌请求：返回 35 位左右的不透明字符串；长度编码正确时 `echo ${#TOKEN}` 输出数字。
- 列表输出：`ami-id`、`hostname`、`iam/`、`instance-id`、`local-ipv4`、`security-groups` 等逐行键名。
- 角色凭据 JSON：含 `AccessKeyId`、`SecretAccessKey`、`Token`、`Expiration`、`Type: "AWS-HMAC"`。
- 身份文档 JSON：含 `instanceId`、`region`、`accountId`、`privateIp`、`iam.info`。
- 不在实例网络：连接 `169.254.169.254` 超时/拒绝；角色未绑定：`404 - Not Found`。

## 对应检测观测

- VPC Flow Logs 对 `169.254.169.254` 的访问（本地链路往往不经 VPC 流日志，需结合主机层）。
- CloudTrail 中使用临时凭据的后续 API 调用，见 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 异常进程读取元数据端点与 user-data 的行为，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 curl 8.22.0 与本地 IMDS 模拟端点靶场实测，并对照 AWS 实例元数据服务文档。
