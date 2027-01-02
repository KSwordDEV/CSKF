# AWS 密钥读取、SSM 执行与 Lambda 调用（R-KALI-203）

- 服务：AWS Secrets Manager、Systems Manager（SSM）、Lambda 与 S3 数据操作 ｜ 端口：443/tcp（AWS API） ｜ 动作：列取/读取测试 Secret、向托管实例下发 SSM 命令并取回结果、同步调用 Lambda、从测试 S3 前缀同步数据 ｜ 工具：`aws`（AWS CLI 2.38.1） ｜ 适用系统与版本：Kali GNU/Linux Rolling 的 awscli 2.38.1；AWS 服务端 API 与区域配置按目标账号 ｜ 前提：仅限书面授权的 AWS 沙箱/测试账号；使用最小权限测试凭据；读取 Secret、SSM 执行、Lambda 调用和 S3 同步都会留下 CloudTrail/服务日志并可能改变资源，必须先记录范围、使用测试资源并准备清理 ｜ 占位符：`<PROFILE>`、`<REGION>`、`<SECRET_ID>`、`<INSTANCE_ID>`、`<COMMAND_ID>`、`<FUNCTION_NAME>`、`<OUT_FILE>`、`<BUCKET>`、`<PREFIX>`、`<LOCAL_DIR>` ｜ 证据状态：文档核对

## Secrets Manager 读取

`aws secretsmanager list-secrets --region <REGION> --profile <PROFILE> --query 'SecretList[].Name' --output text`
条件：已确认测试账号、区域与权限，只需要枚举 Secret 元数据时使用；先 `aws sts get-caller-identity` 核对身份。
作用：列出 Secret 名称，不返回值；`--query` 缩小输出，`--profile`/`--region` 固定身份与区域；不要在生产账号批量枚举。

`aws secretsmanager get-secret-value --secret-id <SECRET_ID> --region <REGION> --profile <PROFILE> --query SecretString --output text`
条件：仅对明确授权的测试 Secret 使用；返回值可能含口令/令牌，禁止写入报告、日志或聊天。
作用：读取指定 Secret 的 `SecretString`；`VersionStage`/`VersionId` 可指定版本，KMS 解密还需相应权限；CloudTrail 会记录调用，输出按最高敏感级别保护并清理终端历史。

## SSM 命令执行

`aws ssm send-command --region <REGION> --profile <PROFILE> --targets 'Key=instanceids,Values=<INSTANCE_ID>' --document-name 'AWS-RunShellScript' --parameters 'commands=["id"]' --query 'Command.CommandId' --output text`
条件：仅限授权测试实例、SSM Agent 在线且 IAM 允许 `ssm:SendCommand`；先用无害命令（`id`）验证。
作用：向托管实例下发 `AWS-RunShellScript` 命令并返回 CommandId；可改用 `--instance-ids` 指定实例；命令会在目标上执行，禁止对生产实例或业务脚本使用。

`aws ssm get-command-invocation --region <REGION> --profile <PROFILE> --command-id <COMMAND_ID> --instance-id <INSTANCE_ID> --query '[Status,StandardOutputContent,StandardErrorContent]' --output text`
条件：已取得 CommandId、确认目标实例，并需要读取执行状态与输出时使用；状态可能仍为 Pending/InProgress。
作用：查询单实例的命令状态、stdout/stderr；输出可能含主机信息或凭据，按敏感材料处理；失败时记录状态与错误，不重复下发破坏性命令。

## Lambda 调用

`aws lambda invoke --region <REGION> --profile <PROFILE> --function-name <FUNCTION_NAME> --payload '{"key":"value"}' --cli-binary-format raw-in-base64-out <OUT_FILE>`
条件：已确认测试函数、输入 schema 与调用权限；同步调用会执行函数代码并可能产生副作用。
作用：同步调用 Lambda，响应写入 `<OUT_FILE>`；AWS CLI v2 用 `--cli-binary-format raw-in-base64-out` 传原始 JSON，异步可加 `--invocation-type Event`；检查 `StatusCode` 与函数日志，payload 上限同步 6 MB、异步 1 MB。

## S3 数据同步

`aws s3 sync s3://<BUCKET>/<PREFIX> <LOCAL_DIR> --region <REGION> --profile <PROFILE> --dryrun`
条件：已确认测试桶/前缀、只读权限和本地隔离目录；先 dryrun 核对将下载的对象。
作用：预览从测试 S3 前缀到 `<LOCAL_DIR>` 的同步；确认后移除 `--dryrun` 才实际下载；`--delete` 会删除目标端多余对象，反向同步/上传会修改桶，禁止对生产桶使用。

## 预期输出与失败分支

- `NoCredentials`/`ExpiredToken`/`AccessDenied`：先 `aws sts get-caller-identity` 核对 profile、SSO/临时凭据和 region；不要在不明确身份时重试或换用更高权限。
- Secret 读取失败：核对 `<SECRET_ID>`、区域、版本阶段与 KMS 解密权限；CloudTrail 记录调用，但响应内容仍可能含敏感值，禁止粘贴。
- SSM `InvalidInstanceId`/命令 Pending 或 Agent 离线：检查实例是否由 SSM 管理、IAM 实例配置文件、Agent 与网络；命令可能超时，失败后不要循环重发。
- SSM 执行状态 Failed/TimedOut：读取 stdout/stderr 与状态原因，记录目标实例与命令 ID；破坏性脚本不应在排障时重试。
- Lambda `ResourceNotFound`/`AccessDenied`/payload 错误：检查函数名、区域、执行角色、输入 JSON 与 `--cli-binary-format`；同步/异步大小限制不同。
- S3 sync 误删/误传：`--delete`、源/目标顺序和 `--exact-timestamps` 会改变结果；先 `--dryrun`，启用版本控制/备份，禁止对生产桶执行。
- 日志与成本：这些 API 会写入 CloudTrail/服务日志并可能计费；测试后清理本地 `<OUT_FILE>`、同步目录与临时 Secret/函数/实例资源。

## 对应检测观测

- CloudTrail：`ListSecrets`、`GetSecretValue`、`SendCommand`、`GetCommandInvocation`、`Invoke`、S3 数据事件；关注调用者、源 IP、区域、异常 Secret/函数/实例与短时间批量操作。
- 服务侧：SSM Command history/实例日志、Lambda CloudWatch Logs、S3 server access logs/GuardDuty、KMS 解密事件；结合 IAM 权限变更与测试账号基线。
- 主机/端点：`aws` CLI 进程与命令行、临时凭据文件、下载的 Secret/响应文件；凭据与输出不得留在共享目录。
- ATT&CK：凭据读取对应 T1552（Unsecured Credentials），云管理命令执行对应 T1651（Cloud Administration Command），云存储数据访问对应 T1530（Data from Cloud Storage）。检测入口见 [云审计日志.md](云审计日志.md)。

## 来源与许可

- 项目自行补写，MIT 许可；证据状态 `文档核对`，未连接真实 AWS 账号，未读取 Secret、未执行 SSM/Lambda 或同步 S3 数据。
- AWS CLI 2.38.1（Kali awscli 包）与 AWS CLI 命令参考：`secretsmanager list-secrets/get-secret-value`、`ssm send-command/get-command-invocation`、`lambda invoke`、`s3 sync` 的参数与限制。
- AWS CloudTrail/GuardDuty、SSM、Lambda、S3 文档；AWS CLI 按 Apache-2.0 许可；取得 2027-01-01 UTC。
- 仅限书面授权的 AWS 沙箱/测试账号；生产账号、真实 Secret、生产实例与生产桶均不在本卡适用范围。
