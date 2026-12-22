# AWS 当前身份确认（R-CLD-01）

- 服务：AWS STS / IAM（身份服务）
- 端口：443/tcp
- 动作：确认 AWS CLI 当前使用的凭据来源、区域与调用者身份
- 工具：`aws`（AWS CLI v2）
- 适用系统与版本：AWS CLI 2.x；靶场实测 aws-cli 2.36.17
- 前提：已配置环境变量、共享凭据文件或实例角色之一；需要显式 region
- 占位符：`<ACCESS_KEY>`、`<SECRET_KEY>`、`<REGION>`
- 证据状态：靶场实测

## 凭据来源

```bash
aws configure list
```
条件：确认当前 shell 的 access key/secret key/region 来自环境变量、配置文件还是未设置时使用。
作用：configure list 以 NAME/VALUE/TYPE/LOCATION 表格显示凭据来源，并对 key 值做掩码。

```bash
AWS_ACCESS_KEY_ID=<ACCESS_KEY> AWS_SECRET_ACCESS_KEY=<SECRET_KEY> AWS_DEFAULT_REGION=<REGION> aws sts get-caller-identity --output json
```
条件：临时凭据或环境变量优先于共享凭据文件时使用；不要在历史记录留下真实值。
作用：三个环境变量分别提供 access key、secret 与默认区域，get-caller-identity 返回身份，--output json 输出 JSON。

```bash
env -u AWS_ACCESS_KEY_ID -u AWS_SECRET_ACCESS_KEY -u AWS_SESSION_TOKEN -u AWS_PROFILE AWS_SHARED_CREDENTIALS_FILE=/dev/null AWS_CONFIG_FILE=/dev/null aws sts get-caller-identity --region <REGION>
```
条件：验证「无凭据」分支和错误回显时使用；只读空配置文件即可触发。
作用：env -u 清除环境变量，两个 AWS_*FILE 指向空文件屏蔽共享配置，--region 显式给区域避免先触发 NoRegion。

## 身份查询

```bash
aws sts get-caller-identity --output json
```
条件：拿到凭据后第一件事确认当前身份、账号与 ARN 时使用。
作用：--output json 输出 UserId、Account、Arn 三个字段。

```bash
aws --endpoint-url http://<TARGET_IP>:<PORT> sts get-caller-identity --output json
```
条件：测试本地模拟端点或自定义 STS 端点时使用；公有 AWS 不需要 --endpoint-url。
作用：--endpoint-url 覆盖默认 STS 地址，其余参数同上。

## 预期输出与失败分支

- `aws configure list`：`access_key : ****************XXXX : env` 或 `shared-credentials-file`；`region : <REGION> : config-file / env`；未配置时为 `<not set>`。
- 成功：JSON 含 `"UserId": "AIDA.../AROA..."`、`"Account": "<12位账号>"`、`"Arn": "arn:aws:iam::<账号>:user/<用户名>"`。
- 缺少区域：`An error occurred (NoRegion): You must specify a region...`，`rc=253`。
- 缺少凭据：`An error occurred (NoCredentials): Unable to locate credentials...`，`rc=253`。
- 端点不可达：`Could not connect to the endpoint URL: "http://<TARGET_IP>:<PORT>/"`，`rc=255`。

## 对应检测观测

- CloudTrail 中的 `GetCallerIdentity` 调用、调用者 ARN 与 User-Agent。
- 异常来源 IP/时间对 `sts` 与 `iam` API 的访问，见 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 身份枚举与跨账号探测，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 aws-cli 2.36.17 靶场实测及 `aws help`、`aws sts get-caller-identity help`。
