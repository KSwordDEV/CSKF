# AWS EC2 实例枚举（R-CLD-01）

- 服务：AWS EC2
- 端口：443/tcp
- 动作：枚举实例 ID、私网 IP、状态与关联的实例配置文件
- 工具：`aws`（AWS CLI v2）
- 适用系统与版本：AWS CLI 2.x；靶场实测 aws-cli 2.36.17
- 前提：当前身份具备 `ec2:DescribeInstances` 权限
- 占位符：`<REGION>`
- 证据状态：靶场实测

## 实例清单

```bash
aws ec2 describe-instances --region <REGION> --query 'Reservations[].Instances[].[InstanceId,PrivateIpAddress,State.Name,IamInstanceProfile.Arn]' --output table
```
条件：需要快速列出区域内容器/主机资产及其实例角色以判断横向路径时使用。
作用：--region 指定查询区域，--query 用 JMESPath 投影 `Reservations[].Instances[]` 的五个字段，注意实例配置文件字段是 `IamInstanceProfile.Arn`，--output table 表格显示。

```bash
aws ec2 describe-instances --region <REGION> --filters 'Name=instance-state-name,Values=running' --query 'Reservations[].Instances[].InstanceId' --output json
```
条件：只想看运行中实例的 ID 列表时使用。
作用：--filters 按 `instance-state-name=running` 过滤，--query 投影 InstanceId，--output json 输出 JSON 数组。

## 预期输出与失败分支

- 表格输出列：`InstanceId | PrivateIpAddress | State.Name | IamInstanceProfile.Arn`，行如 `<i-...> | <私网IP> | running | arn:aws:iam::<账号>:instance-profile/<名称>`。
- 过滤输出：`["i-..."]`；无运行实例时为 `[]`。
- 权限不足：`An error occurred (UnauthorizedOperation) when calling the DescribeInstances operation: ...`，`rc=254`。
- 区域缺失：`NoRegion`；凭据缺失：`NoCredentials`。
- 查询键写错（如 `InstanceProfile.Arn`）会得到空值而不是报错，注意字段名必须为 `IamInstanceProfile.Arn`。

## 对应检测观测

- CloudTrail `DescribeInstances` 调用与调用者身份、区域与来源 IP。
- 实例元数据/角色与跨实例横向后的关联行为，见 [AWS 权限求值检测映射](../../容器与云原生/云身份与资源权限/AWS权限求值/检测映射.md)。
- 跨区域枚举模式，见 [云身份与 OAuth 滥用检测映射](../../容器与云原生/云身份与OAuth滥用/检测映射.md)。

## 来源与许可

- 项目自行补写，MIT 许可；命令依据 aws-cli 2.36.17 靶场实测及 `aws ec2 describe-instances help`。
