# Serverless Function URL 轮询端点（AWS Lambda Function URL，204/超时/冷启动）（R-C2X-124）
语言/运行时：Python 3.12（Lambda 托管运行时；单文件 `lambda_function.py` 与 SAM `template.yaml`；`--selftest` 仅标准库） ｜ 平台与架构：AWS Lambda（x86_64/arm64）与 Lambda Function URL（`InvokeMode: BUFFERED`） ｜ 依赖与版本：SAM CLI 1.100+、Python 3.12、`boto3` 1.34+（Lambda 运行时内置，自检不导入）、`jq` 1.7+ ｜ 前提与权限：AWS 隔离测试账号；Lambda 角色仅授 `<TASKS_TABLE>` 及索引的 `dynamodb:GetItem`、`Query`、`UpdateItem`、`PutItem` 与日志写入；`AuthType: NONE` 仅限隔离测试并叠加 HMAC、WAF 限速与账户并发上限 ｜ 动作：SAM 定义 `AWS::Serverless::Function` 加 `FunctionUrlConfig: { AuthType: NONE, InvokeMode: BUFFERED }`、`Timeout: 30`、`MemorySize: 512` → handler 顶层复用 boto3 DynamoDB 资源 → 解析 `event.rawPath`/`event.headers`/`event.body` 并校验 `X-Timestamp` ±300 秒、`X-Channel-Token` 与 `X-Signature`（HMAC-SHA256）常量时间比较 → `POST /<URI_PREFIX>/poll` 先 `PutItem` 幂等写结果，再 `Query` pending 任务并用条件 `UpdateItem` 写 `leased`/`lease_until` → 无任务 204、有任务 200 JSON、异常 503 带 `Retry-After` → 客户端 45 秒超时、204 跳过解析与冷启动缓解 ｜ 占位符：`<FUNCTION_URL>`、`<URI_PREFIX>`、`<TASKS_TABLE>`、`<CHANNEL_TOKEN>`、`<HMAC_SECRET>`、`<STATE_FILE>`、`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<CLOUD_REGION>` ｜ 证据状态：文档核对

## 用途与边界

本卡是 R-C2X-124 的隔离靶场实现与检测说明，面向防守方、SOC/威胁狩猎人员与授权学习者。它用一份 SAM 模板 `template.yaml` 与一份单文件 Python 程序 `lambda_function.py` 展示 AWS Lambda Function URL 轮询端点的完整链路：请求认证与时间窗校验、DynamoDB 结果幂等写入、条件租约、204 空轮询、200 任务下发、503 错误信封，以及与 30 秒函数超时、45 秒客户端超时、6 MB 同步响应上限和冷启动相关的运行条件。所有代码与配置只用于**已授权 AWS 测试账号与本机回环模拟**，不含真实域名、公网 IP、账号 ID、令牌或密钥。

本卡源码同时兼作教学用的本地自检与回环轮询客户端：`python3 lambda_function.py --selftest` 用纯标准库内存桩覆盖签名、时间窗、路由、幂等、条件租约、204/200/503 与 6 MB 上限；`--poll` 以 `urllib.request` 向 `<FUNCTION_URL>` 发起带 HMAC 的 `POST`，读取 `<STATE_FILE>` 中的上次任务结果并回传，收到 204 直接跳过解析。客户端只解析 JSON，仅支持 `ping`/`echo` 两个教学回显动作，不调用 `subprocess`、`eval` 或任何系统命令，不落地真实载荷，也不执行从网络收到的代码。

约束与边界：

- **公开 URL 的防护前提。** `FunctionUrlConfig.AuthType: NONE` 使 Function URL 无需 AWS 凭据即可调用，只用于隔离测试；必须叠加 `X-Timestamp` ±300 秒窗口、`X-Channel-Token` 与 `X-Signature`（HMAC-SHA256）定值比较、WAF 速率规则与 Lambda 账户并发上限。更严的测试把 `AuthType` 改为 `AWS_IAM` 并让客户端改用 SigV4 签名；本卡的自检与客户端不实现 SigV4，只给出切换路径与观测差异。
- **平台错误不可当任务。** `InvokeMode: BUFFERED` 缓冲整段请求与响应，同步请求/响应体上限均为 6 MB；`Timeout: 30` 到期或平台限流时，Function URL 可能直接返回平台生成的 429/502/503 HTML 错误页，请求未进入 handler。客户端先按状态码与 `Content-Type` 判定，非 200/204 或非 `application/json` 一律按错误退避，不把 HTML 当任务正文解析。
- **凭据只经运行时注入。** `<CHANNEL_TOKEN>` 与 `<HMAC_SECRET>` 由 `CSKF_*` 环境变量或 SAM `NoEcho` 参数在运行时注入，不写入源码、示例 JSON、日志或状态文件；Lambda 运行时通过 `TABLE_NAME`、`CHANNEL_SECRET`、`CHANNEL_TOKEN`、`URI_PREFIX` 环境变量取得。`<FUNCTION_URL>` 的本地示例固定为回环 `http://127.0.0.1:8443`，使用 AWS 测试账号时由测试方在会话内覆盖。
- **证据状态为 `文档核对`。** 本文按 AWS Lambda/Function URL/DynamoDB/CloudWatch/CloudTrail/WAF 公开 API 语义、D02 约定与 Python 3.12 文档静态编写；未连接 AWS 测试账号、未部署 SAM 栈、未采集 CloudWatch/WAF/CloudTrail 实机事件，因此不写成 `靶场实测`。`校验：` 给出读者在隔离环境可执行的自检与模板校验命令，其预期结果由代码逻辑推出。

配置注入、JSON Lines 日志与退出码沿用 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节沿用 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法遵循 [写作规范](../../../../../项目文档/写作规范.md)。相关对照卡见 [云SaaS轮询.md](../channel/云SaaS轮询.md)、[云函数C2.md](../channel/云函数C2.md)、[S3对象与SQS队列通道.md](S3对象与SQS队列通道.md) 与 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

### 调用链关键约定与易错点

1. **Function URL 事件格式（payload 2.0）与 `event` 字段。** Lambda Function URL 使用 HTTP API payload 2.0：`event["rawPath"]` 是不含 stage 前缀的路径（如 `/cskf-lab/poll`），`event["headers"]` 的键**均为小写**（如 `x-timestamp`、`x-channel-token`、`x-signature`），`event["requestContext"]["http"]["method"]` 给出方法，`event["body"]` 在 `event["isBase64Encoded"]` 为真时是 Base64 字符串。不要按 REST API payload 1.0 去读 `event["path"]` 或 `event["httpMethod"]`，也不要按大小写敏感读取头；本卡仍 defensively 将头键统一小写，并保留 `httpMethod` 兜底。
2. **`AuthType: NONE` 与三层加固。** Function URL 创建后是一个可直接访问的 HTTPS 端点；`AuthType: NONE` 不校验 IAM 身份，必须同时具备：应用层的 `X-Timestamp` ±300 秒窗口 + `X-Channel-Token` + `X-Signature`（HMAC-SHA256），WAF WebACL 的速率限制规则（本模板示例 100 次/5 分钟/IP），以及函数级 `ReservedConcurrentExecutions`（本模板示例 5，超限由平台返回 429）。更严测试改 `AuthType: AWS_IAM`，此时客户端须用 SigV4 签名请求并持有该函数的 `lambda:InvokeFunctionUrl` 权限；鉴权失败由平台在 handler 之前拦截，应用层 401 计数会下降但 WAF/访问日志中 403 增多。
3. **`InvokeMode: BUFFERED` 的 6 MB 与 30 秒边界。** BUFFERED 模式在调用 handler 前缓冲完整请求体、在返回前缓冲完整响应，请求与响应上限均为 6 MB；流式 `RESPONSE_STREAM` 模式不适用于本卡。`Timeout: 30` 表示函数最长执行 30 秒，超时由平台终止并返回 502/503；客户端超时设为 `45` 秒（`CLIENT_TIMEOUT_SECONDS=45 > FUNCTION_TIMEOUT_SECONDS=30`），确保平台先给出明确响应而不是客户端先断开造成误判。收到 `204` 立刻按「无任务」处理并跳过 JSON 解析。
4. **签名规范化与常量时间比较。** 签名输入为 `METHOD + "\n" + TIMESTAMP + "\n" + RAW_PATH + "\n"` 的 UTF-8 字节拼接原始 `body` 字节，用 `<HMAC_SECRET>` 计算 HMAC-SHA256 并转小写十六进制；覆盖方法、时间戳、路径与原始正文，避免把已签名的空轮询正文重放到别的路径或方法。校验顺序为「头存在与时间戳格式 → |now - ts| ≤ 300 → 令牌定值比较 → 签名定值比较」，先做廉价检查再算 HMAC。令牌与签名两侧先各自 SHA-256 摘要为 64 字符十六进制再交给 `hmac.compare_digest`，避免长度信息经比较耗时泄漏；日志只记 `E_AUTH` 与失败阶段，不记令牌、签名或正文。
5. **结果先写后取与 `attribute_not_exists(task_id)` 幂等。** 客户端请求体中的 `result` 非空时，handler 先 `PutItem` 写结果再 `Query` 取新任务，避免「领到新任务却丢了上次结果」。`ConditionExpression="attribute_not_exists(task_id)"` 保证同一结果重复提交不覆盖；结果项以 `task_id = "res#" + <TASK_ID>` 作为表主键值，与任务项 `task_id = <TASK_ID>` 区分开，避免同表主键冲突。`ConditionalCheckFailedException` 归为 `result.dedup`（成功去重），其余 DynamoDB 异常转 503 并带 `Retry-After`，此时不继续领取新任务。
6. **DynamoDB 表结构、GSI 与 TTL。** 表以 `task_id`（S）为主键；GSI `status-created` 以 `status`（S）为分区键、`created_at`（N）为排序键，供 `Query` 按 `status = pending AND created_at >= :cutoff` 取候选；GSI `implant-status-created` 以 `implant_id`（S）为分区键、`created_at`（N）为排序键，供按会话检索任务。TTL 属性 `expires_at` 由 DynamoDB 后台清理过期任务与结果（TTL 删除有最长约 48 小时延迟，不能当作精确到期机制）。`status` 在表达式中用 `#s` 别名占位以免与保留字或属性名冲突。GSI 为最终一致，刚写入的 pending 任务可能在下一轮才可见，属预期噪声。
7. **条件 `UpdateItem` 原子租约。** 对每个候选任务执行 `UpdateItem`，条件为 `#s = :pending AND (attribute_not_exists(lease_until) OR lease_until < :now)`，更新为 `status = leased`、`lease_until = now + 60`、`updated_at = now`，`ReturnValues="ALL_NEW"` 返回已租任务。并发调用或并发 Lambda 实例只有一例能通过该条件，其余捕获 `ConditionalCheckFailedException` 后尝试下一个候选。租约过期且任务未确认完成时可被再次租出（at-least-once），因此客户端依赖 `<TASK_ID>` 与结果幂等去重。
8. **204/200/401/413/429/503 与错误信封。** 无任务时严格返回 `{"statusCode":204,"headers":{"Cache-Control":"no-store"},"body":""}`；有任务时返回 200 JSON（`{"status":"ok","task":{...}}`）；认证失败返回 401 `E_AUTH`，正文超 6 MB 返回 413 `E_FRAME`，未知路径/方法返回 404 `E_NOT_FOUND`。handler 内所有未捕获异常统一返回 503 + `Retry-After: 2` + D02 `error` 信封（`{"rc":2,"err":"E_INTERNAL","data":"..."}`），不返回平台 HTML 错误页；平台自身的 429/502/503 发生在 handler 之外，由客户端按退避策略处理。
9. **冷启动与顶层复用。** 模块顶层在 Init 阶段执行 `boto3.resource("dynamodb")` 与 `.Table(TABLE_NAME)`，温调用直接复用同一资源对象与底层连接池，不重复初始化。重依赖（如压缩、加密或数据处理库）如需使用应放进 handler 或业务函数内惰性导入，避免拉长 Init Duration；本卡只依赖标准库与运行时内置 `boto3`。`MemorySize: 512` 为 CPU 与冷启动时间的折中，可按 `Duration` 与 `Init Duration` 调整；可选预置并发须注意：SAM `FunctionUrlConfig` 绑定的是未限定函数（`$LATEST`），别名上的 `ProvisionedConcurrencyConfig` **不会**作用于该 URL，若要让 Function URL 命中预置并发，应改用 `AWS::Lambda::Url` 并把 `TargetFunctionArn` 指向已启用预置并发的别名（见下方模板后的说明）。
10. **客户端状态文件与超时协同。** `<STATE_FILE>` 以同目录临时文件 + `os.replace` 原子写、权限 `0600`，保存 `last_task_id`、`pending_result`、`lease_until` 与 `received_at`；只由一个消费者进程使用。429/503 时读取 `Retry-After` 退避，连续 8 次失败退出 2（`E_INTERNAL`/`E_RATE_LIMIT`），Ctrl+C 记 `poll.stop` 并退出 0。客户端对 200 响应校验 `status` 与 `task.task_id` 格式后才写入状态，防止把错误 JSON 当任务。
11. **配置四层注入与脱敏。** 本地程序按「命令行 > `CSKF_*` 环境变量 > JSON 字段 > 代码内默认值」合并；Lambda 侧的 `TABLE_NAME`、`CHANNEL_SECRET`、`CHANNEL_TOKEN`、`URI_PREFIX` 由 SAM 模板注入并在 `merge_config` 中桥接到同名字段，本地 `CSKF_*` 优先级更高以便离线覆盖。`config.loaded` 只记非敏感字段与长度标记，不打印 `<CHANNEL_TOKEN>`、`<HMAC_SECRET>`、请求签名或任务 `payload`。
12. **退出码与短码。** 进程退出码取 D02 第 5.1 节的 0–4：`E_OK(0)`、`E_ARG`/`E_NOT_FOUND(1)`、`E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL(2)`、`E_VERIFY`/`E_FRAME`/`E_JSON(3)`、`E_PERM`/`E_AUTH(4)`。HTTP 映射按 D02 第 5.2 节，不新增短码；handler 异常返回的 503 对应 `E_INTERNAL(2)`。

## 配置、占位符与日志

占位符只列本卡用到的项。`<FUNCTION_URL>`、`<URI_PREFIX>`、`<TASKS_TABLE>`、`<CHANNEL_TOKEN>`、`<HMAC_SECRET>`、`<STATE_FILE>` 按交接清单命名，遵循 D02 第 2.1 节四层注入与小写下划线字段名；`<CONFIG_FILE>`、`<LOG_LEVEL>`、`<CLOUD_REGION>` 沿用 D02 第 2.4、2.8 节（本卡不改公共文件，由维护者登记合并）。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 命令行参数 | 本卡用途与约束 |
| --- | --- | --- | --- | --- | --- |
| `<FUNCTION_URL>` | url，默认 `http://127.0.0.1:8443` | `function_url` | `CSKF_FUNCTION_URL` | `--function-url` | Function URL 基址，≤1024，不含 userinfo/query/fragment；明文 http 仅限 `127.0.0.1`、`::1`、`localhost`；AWS 测试账号的地址由测试方在会话内注入，不写源码 |
| `<URI_PREFIX>` | string，默认 `cskf-lab` | `uri_prefix` | `CSKF_URI_PREFIX`（Lambda 侧 `URI_PREFIX`） | `--uri-prefix` | 路由前缀 `[A-Za-z0-9._~-]{1,128}`，不含 `//`；完整路径为 `POST /<URI_PREFIX>/poll` |
| `<TASKS_TABLE>` | string，默认 `cskf-lab-tasks` | `tasks_table` | `CSKF_TASKS_TABLE`（Lambda 侧 `TABLE_NAME`） | `--tasks-table` | DynamoDB 表名，3–255 字符 `[A-Za-z0-9_.-]`；仅测试账号；开 TTL（`expires_at`）与 PITR |
| `<CHANNEL_TOKEN>` | secret，默认空（必填于 `--poll`/handler） | 不写入 JSON | `CSKF_CHANNEL_TOKEN`（Lambda 侧 `CHANNEL_TOKEN`） | `--channel-token` | 16–256 字符 `[A-Za-z0-9._~-]`，仅占位、运行时注入；与 `X-Channel-Token` 定值比较；不入日志、状态文件与仓库 |
| `<HMAC_SECRET>` | secret，默认空（必填于 `--poll`/handler） | 不写入 JSON | `CSKF_HMAC_SECRET`（Lambda 侧 `CHANNEL_SECRET`） | `--hmac-secret` | 16–256 字符 `[A-Za-z0-9._~-]`，仅占位、运行时注入；用于 `X-Signature` 的 HMAC-SHA256；不入日志与仓库 |
| `<STATE_FILE>` | path，默认 `./state/lambda-furl-state.json` | `state_file` | `CSKF_STATE_FILE` | `--state-file` | 客户端保存 `last_task_id`、`pending_result` 等；≤260 字符、不含 `..`；原子写、权限 `0600` |
| `<CLOUD_REGION>`（D02 2.8） | string，默认 `us-east-1` | `cloud_region` | `CSKF_CLOUD_REGION` | `--cloud-region` | SAM 部署区域，`^[a-z]{2}-[a-z]+-[0-9]$`；与测试账号及表所在区域一致 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json` | —（入口，不在 JSON 内） | `CSKF_CONFIG` | `--config` | 可选 JSON 配置；≤1 MiB、UTF-8 无 BOM、顶层对象、拒绝重复键与 `NaN/Infinity`；显式指定但不存在退出 1 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO` | `log_level` | `CSKF_LOG_LEVEL` | `--log-level` | `DEBUG`/`INFO`/`WARN`/`ERROR`；低于阈值不写；204 空轮询与结果去重为 `DEBUG` |

本卡自有命令行开关（非 D02 占位符）：`--selftest`（纯标准库内存桩自检，不导入 `boto3`、不联网、不读写磁盘）、`--poll`（向 `<FUNCTION_URL>` 轮询）二选一，未选或多选按 `E_ARG` 退出 1；`--client-timeout <sec>`（1–300，默认 45；`--poll` 时须严格大于 30）、`--polls <N>`（0 表示持续轮询至 Ctrl+C，正数表示轮次上限，默认 1）、`--help`（退出 0）。JSON 示例中 `channel_token`、`hmac_secret` 留空，表示由运行时注入。

隔离靶场 `cskf.json` 示例（合法 JSON，全部为合成测试值，不含凭据）：

```json
{
  "function_url": "http://127.0.0.1:8443",
  "uri_prefix": "cskf-lab",
  "tasks_table": "cskf-lab-tasks",
  "state_file": "./state/lambda-furl-state.json",
  "cloud_region": "us-east-1",
  "client_timeout": 45,
  "polls": 1,
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用；`<CHANNEL_TOKEN>`、`<HMAC_SECRET>` 由 `CSKF_*` 或会话环境变量注入，不写入该文件；用完删除配置、状态文件与日志，不提交入库。可用 `jq -e . cskf.json >/dev/null` 校验语法。
检测/噪声：读取本地配置不产生 AWS API 调用；配置文件若误存令牌会被磁盘审计或备份看到，故本卡禁止把令牌与密钥写入 JSON。

SAM 模板 `template.yaml`（完整可校验配置，含 DynamoDB 表、GSI、TTL、最小权限角色、Function URL、WAF 限速与预留并发）：

```yaml
AWSTemplateFormatVersion: '2010-09-09'
Transform: AWS::Serverless-2016-10-31
Description: R-C2X-124 isolated lab Lambda Function URL polling endpoint
Parameters:
  UriPrefix:
    Type: String
    Default: cskf-lab
    AllowedPattern: '^[A-Za-z0-9._~-]{1,128}$'
  TasksTable:
    Type: String
    Default: cskf-lab-tasks
  ChannelToken:
    Type: String
    NoEcho: true
    MinLength: 16
    MaxLength: 256
  ChannelSecret:
    Type: String
    NoEcho: true
    MinLength: 16
    MaxLength: 256
  ReservedConcurrentExecutions:
    Type: Number
    Default: 5
    MinValue: 1
    MaxValue: 100
  WafRateLimit:
    Type: Number
    Default: 100
    MinValue: 1
    MaxValue: 10000
Resources:
  TasksTableResource:
    Type: AWS::DynamoDB::Table
    Properties:
      TableName: !Ref TasksTable
      BillingMode: PAY_PER_REQUEST
      AttributeDefinitions:
        - AttributeName: task_id
          AttributeType: S
        - AttributeName: implant_id
          AttributeType: S
        - AttributeName: status
          AttributeType: S
        - AttributeName: created_at
          AttributeType: N
      KeySchema:
        - AttributeName: task_id
          KeyType: HASH
      GlobalSecondaryIndexes:
        - IndexName: status-created
          KeySchema:
            - AttributeName: status
              KeyType: HASH
            - AttributeName: created_at
              KeyType: RANGE
          Projection:
            ProjectionType: ALL
        - IndexName: implant-status-created
          KeySchema:
            - AttributeName: implant_id
              KeyType: HASH
            - AttributeName: created_at
              KeyType: RANGE
          Projection:
            ProjectionType: ALL
      TimeToLiveSpecification:
        AttributeName: expires_at
        Enabled: true
      PointInTimeRecoverySpecification:
        PointInTimeRecoveryEnabled: true
  PollFunction:
    Type: AWS::Serverless::Function
    Properties:
      FunctionName: !Sub 'cskf-lab-poll-${AWS::StackName}'
      CodeUri: .
      Handler: lambda_function.handler
      Runtime: python3.12
      Timeout: 30
      MemorySize: 512
      Architectures:
        - x86_64
      ReservedConcurrentExecutions: !Ref ReservedConcurrentExecutions
      Tracing: Active
      Environment:
        Variables:
          TABLE_NAME: !Ref TasksTable
          CHANNEL_TOKEN: !Ref ChannelToken
          CHANNEL_SECRET: !Ref ChannelSecret
          URI_PREFIX: !Ref UriPrefix
      Policies:
        - Version: '2012-10-17'
          Statement:
            - Effect: Allow
              Action:
                - dynamodb:GetItem
                - dynamodb:Query
                - dynamodb:UpdateItem
                - dynamodb:PutItem
              Resource:
                - !GetAtt TasksTableResource.Arn
                - !Sub '${TasksTableResource.Arn}/index/*'
            - Effect: Allow
              Action:
                - logs:CreateLogGroup
                - logs:CreateLogStream
                - logs:PutLogEvents
              Resource: !Sub 'arn:${AWS::Partition}:logs:${AWS::Region}:${AWS::AccountId}:log-group:/aws/lambda/cskf-lab-poll-${AWS::StackName}:*'
      FunctionUrlConfig:
        AuthType: NONE
        InvokeMode: BUFFERED
  LabRateLimitAcl:
    Type: AWS::WAFv2::WebACL
    Properties:
      Name: !Sub 'cskf-lab-furl-acl-${AWS::StackName}'
      Scope: REGIONAL
      DefaultAction:
        Allow: {}
      VisibilityConfig:
        SampledRequestsEnabled: true
        CloudWatchMetricsEnabled: true
        MetricName: !Sub 'cskf-lab-furl-acl-${AWS::StackName}'
      Rules:
        - Name: LabRateLimitPerIp
          Priority: 1
          Action:
            Block: {}
          Statement:
            RateBasedStatement:
              Limit: !Ref WafRateLimit
              AggregateKeyType: IP
          VisibilityConfig:
            SampledRequestsEnabled: true
            CloudWatchMetricsEnabled: true
            MetricName: !Sub 'cskf-lab-furl-rate-${AWS::StackName}'
  LabFunctionUrlWafAssociation:
    Type: AWS::WAFv2::WebACLAssociation
    Properties:
      ResourceArn: !GetAtt PollFunction.Arn
      WebACLArn: !GetAtt LabRateLimitAcl.Arn
Outputs:
  FunctionUrl:
    Description: Synthetic lab Function URL (isolated test account only)
    Value: !GetAtt PollFunctionUrl.FunctionUrl
```
条件：仅在 AWS 隔离测试账号部署；`NoEcho` 参数只防控制台与模板回显，仍须按最小范围保管并在测试结束轮换；`AuthType: NONE` 必须配合 WAF 与 `ReservedConcurrentExecutions`；模板有意不启用预置并发，是因为 `FunctionUrlConfig` 绑定未限定函数，别名预置并发不会作用于它，启用预置并发时按下方说明改用别名 URL。
检测/噪声：部署会产生 CloudTrail 的 `CreateFunction`/`CreateFunctionUrlConfig`/`PutWebACL`/`AssociateWebACL`/`CreateTable` 管理事件与 WAF/CloudWatch 指标；`Functions` 资源 `FunctionUrl` 输出只含测试账号端点，不写进本卡。

启用可选预置并发时，把 `PollFunction` 的 `AutoPublishAlias: live` 与别名上的 `ProvisionedConcurrencyConfig: { ProvisionedConcurrentExecutions: 2 }` 打开，并追加 `AWS::Lambda::Url` 资源、移除 `FunctionUrlConfig`，使 `TargetFunctionArn: !Ref PollFunctionAlias` 指向带预置并发的别名；`AuthType` 仍可为 `NONE` 或更严的 `AWS_IAM`，`InvokeMode: BUFFERED` 不变。别名 URL 的 `!GetAtt` 属性名与函数 URL 不同，部署前用 `sam validate --lint` 与测试账号实测核对。

`stderr` 日志按 D02 第 4 节输出 UTF-8 无 BOM JSON Lines，不新增固定字段：`ts`（RFC 3339 UTC 毫秒带 `Z`）、`level`、`component`（固定 `lambdafurl`）、`event`、`session_id`（16 位小写十六进制，否则 `""`）、`task_id`（16 位小写十六进制，否则 `""`）、`rc`（0–4）、`msg`（单行 ≤256 字符），可选 `err`、`bytes`、`duration_ms`；单行 ≤4 KiB。Lambda 自身还会输出 `START`/`END`/`REPORT` 行，与 JSON Lines 共存于同一日志流。主要事件：`config.loaded`、`request.done`、`request.error`、`result.stored`、`result.dedup`、`result.failed`、`task.leased`、`task.none`、`poll.request`、`poll.empty`、`poll.task`、`poll.backoff`、`poll.stop`、`selftest.ok`、`fatal`。以下为虚构时间戳与合成数值的示意日志（不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.123Z","level":"INFO","component":"lambdafurl","event":"result.stored","session_id":"a1b2c3d4e5f60718","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result PutItem committed"}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"lambdafurl","event":"task.leased","session_id":"a1b2c3d4e5f60718","task_id":"1a2b3c4d5e6f7081","rc":0,"msg":"conditional UpdateItem leased pending task"}
{"ts":"2026-12-23T08:00:00.152Z","level":"INFO","component":"lambdafurl","event":"request.done","session_id":"a1b2c3d4e5f60718","task_id":"1a2b3c4d5e6f7081","rc":0,"msg":"status=200 path=/cskf-lab/poll","bytes":214,"duration_ms":29}
{"ts":"2026-12-23T08:00:00.980Z","level":"INFO","component":"lambdafurl","event":"request.done","session_id":"a1b2c3d4e5f60718","task_id":"","rc":0,"msg":"status=204 path=/cskf-lab/poll","bytes":214,"duration_ms":18}
```
条件：仅在隔离靶场运行并把日志流留存期设为测试所需的最短时间；`msg` 只含阶段、状态码、路径与长度，不含令牌、签名、任务 `payload` 或结果正文；每行可用 `jq -c .` 校验。
检测/噪声：这些 JSON Lines 为本程序自产记录，不是系统遥测；`REPORT` 行中的 `Init Duration` 与 `Duration` 由 Lambda 平台写入，需与 `request.done` 的时间与 `duration_ms` 对照识别冷启动与近似超时。

| 退出码 | 短码 | 触发场景（`lambda_function.py` 与 handler 实际返回） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部断言通过；`--poll` 正常收到 204/200 或完成指定轮次；handler 返回 204/200 |
| 1 | `E_ARG` / `E_NOT_FOUND` | 未知参数或缺值、`--selftest` 与 `--poll` 同时指定、`--client-timeout` 不大于 30、占位符格式/范围非法、显式 `--config` 不存在；未匹配 `POST /<URI_PREFIX>/poll` |
| 2 | `E_NET` / `E_TIMEOUT` / `E_RATE_LIMIT` / `E_INTERNAL` | 网络超时或连接重置、平台 429/502/503、连续 8 次轮询失败、handler 未捕获异常返回 503 + `Retry-After`、顶层 DynamoDB 资源不可用 |
| 3 | `E_JSON` / `E_VERIFY` / `E_FRAME` / `E_TYPE` | JSON 语法错/BOM/重复键/超 1 MiB、字段类型不符、200 响应结构或 `task_id` 非法、请求体或结果正文超 6 MB、结果字段类型不支持 |
| 4 | `E_PERM` / `E_AUTH` | `X-Timestamp` 超出 ±300 秒、`X-Channel-Token` 或 `X-Signature` 不匹配、DynamoDB 返回 `AccessDeniedException`、配置文件读取被拒 |

构建：`python3 -m py_compile lambda_function.py`（Python 3.12；Lambda 运行时免本地编译，SAM 打包用 `sam build --template-file template.yaml`，不提交 `__pycache__`/`.aws-sam/` 产物）。
校验：`python3 lambda_function.py --selftest` 与 `sam validate --lint --template-file template.yaml`（SAM CLI 1.100+；另可用 `jq -e . cskf.json >/dev/null` 校验本地配置）。

## 代码单元

源码按职责分为 13 段，下方每段依次给出解析、代码块与条件/检测说明；各段按源码顺序拼合（去掉各块首行段标注注释）即得完整的单文件 `lambda_function.py`，同时包含 Lambda handler、本地回环轮询客户端与纯内存自检。

### 1. 文件头、常量与顶层 SDK 客户端初始化

本段给出 `lambda_function.py` 的模块说明、标准库导入、协议与运行期常量，以及模块顶层的 `boto3` DynamoDB 资源初始化。顶层初始化只发生在 Lambda 冷启动的 Init 阶段，温调用复用同一 `Table` 对象；`ImportError` 兜底使本地 `--selftest` 在无 `boto3` 时仍可运行。

```python
# lambda_function.py 第 1/13 段：文件头、常量与顶层 SDK 客户端初始化
"""R-C2X-124：AWS Lambda Function URL 轮询端点（隔离靶场教学实现）。

输入：Lambda Function URL 的 POST /<URI_PREFIX>/poll 事件（payload 2.0）；
      本地 --selftest 用内存桩，--poll 用 urllib.request 访问 <FUNCTION_URL>。
输出：204 空响应、200 任务 JSON 或带 Retry-After 的 D02 error 信封；
      stderr 上输出 D02 JSON Lines 日志；进程退出码 0–4。
依赖：Python 3.12 标准库；Lambda 运行时内置 boto3 1.34+；不含真实地址与凭据。
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

# 协议与运行期常量：窗口、租约与超时均来自交接清单，不随环境变化。
WINDOW_SECONDS = 300              # X-Timestamp 允许的最大偏移（秒，±300）
LEASE_SECONDS = 60                # 条件 UpdateItem 写入的任务租约时长（秒）
FUNCTION_TIMEOUT_SECONDS = 30     # SAM Timeout: 30，函数最长执行时间
CLIENT_TIMEOUT_SECONDS = 45       # 客户端 socket 超时，须严格大于函数超时
MAX_BODY_BYTES = 6 * 1024 * 1024  # BUFFERED 模式同步请求体上限 6 MiB
MAX_RESPONSE_BYTES = 6 * 1024 * 1024  # BUFFERED 模式同步响应体上限 6 MiB
MAX_CONFIG_BYTES = 1024 * 1024    # D02 第 2.4 节配置文件上限 1 MiB
RETRY_AFTER_SECONDS = "2"         # 函数内部异常时的退避提示（秒）
COMPONENT = "lambdafurl"          # D02 第 4 节 component 固定短名
DEFAULT_LOG_LEVEL = "INFO"            # 默认日志级别，低于该级别不写

# D02 第 5.1 节进程退出码分类值，函数与客户端共用同一组常量。
EXIT_OK, EXIT_ARG, EXIT_NET, EXIT_VERIFY, EXIT_PERM = 0, 1, 2, 3, 4
LOG_LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}
RC_BY_ERR = {
    "E_OK": 0, "E_ARG": 1, "E_NOT_FOUND": 1,
    "E_NET": 2, "E_TIMEOUT": 2, "E_RATE_LIMIT": 2, "E_INTERNAL": 2,
    "E_VERIFY": 3, "E_FRAME": 3, "E_JSON": 3, "E_VERSION": 3,
    "E_PERM": 4, "E_AUTH": 4,
}
HTTP_BY_ERR = {
    "E_ARG": 400, "E_VERIFY": 400, "E_JSON": 400, "E_VERSION": 400,
    "E_FRAME": 413, "E_NOT_FOUND": 404, "E_TIMEOUT": 409,
    "E_AUTH": 401, "E_PERM": 401, "E_RATE_LIMIT": 429, "E_INTERNAL": 503,
}
HTTP_TO_SHORT = {
    400: "E_ARG", 401: "E_AUTH", 404: "E_NOT_FOUND", 409: "E_TIMEOUT",
    413: "E_FRAME", 429: "E_RATE_LIMIT", 502: "E_INTERNAL", 503: "E_INTERNAL",
}

# 输入格式约束：会话/任务 ID 为 16 位小写十六进制（D02 2.2），前缀与机密字符集收紧。
SESSION_RE = re.compile(r"^[0-9a-f]{16}$")
TASK_ID_RE = re.compile(r"^[0-9a-f]{16}$")
URI_PREFIX_RE = re.compile(r"^[A-Za-z0-9._~-]{1,128}$")
SECRET_RE = re.compile(r"^[A-Za-z0-9._~-]{16,256}$")
TABLE_RE = re.compile(r"^[A-Za-z0-9_.-]{3,255}$")
REGION_RE = re.compile(r"^[a-z]{2}-[a-z]+-[0-9]$")

# botocore 的 ClientError 在 Lambda 运行时必然存在；本地无 boto3 时用同形桩替代，
# 使内存 FakeTable 能抛出相同的异常结构并复用同一套错误翻译逻辑。
try:
    from botocore.exceptions import ClientError
except ImportError:  # pragma: no cover - 仅离线自检环境触发
    class ClientError(Exception):
        def __init__(self, error_response: Dict[str, Any], operation_name: str = "DynamoDB"):
            self.response = error_response
            self.operation_name = operation_name
            super().__init__(str(error_response))

# 顶层初始化 boto3 DynamoDB 资源：冷启动执行一次，温调用直接复用客户端与连接池。
# 表名来自 Lambda 环境变量 TABLE_NAME；本地未设置时保持 None 以允许 --selftest 离线运行。
TABLE_NAME = os.environ.get("TABLE_NAME", "")
_DDB_RESOURCE: Any = None
_TABLE: Any = None
if TABLE_NAME and TABLE_RE.fullmatch(TABLE_NAME):
    try:
        import boto3  # 运行时内置或本地显式安装；不在模块顶层加载其他重依赖
        _DDB_RESOURCE = boto3.resource("dynamodb")
        _TABLE = _DDB_RESOURCE.Table(TABLE_NAME)
    except ImportError:
        # 本地缺少 boto3 时不阻断 --selftest；真正调用 DynamoDB 时由 get_table 报错退出 2。
        _TABLE = None
```
条件：见卡头前提；部署到 Lambda 时必须设置 `TABLE_NAME` 且运行时具备 `boto3`，否则顶层 `_TABLE` 为空、调用返回 503；`--selftest` 不依赖 `boto3`。
检测/噪声：模块顶层 `import boto3` 与 `Table(TABLE_NAME)` 发生在 Init 阶段，可在 CloudWatch `REPORT` 的 `Init Duration` 中观察其冷启动开销；本段不产生日志或 DynamoDB API 调用。

### 2. 日志、错误码与错误翻译辅助

本段定义受控异常 `CardError`、D02 JSON Lines 日志输出、严格 JSON 序列化，以及把 `botocore.exceptions.ClientError` 归类到退出码与短码的函数。日志固定字段每行必出，令牌与正文一概不进入 `msg`。

```python
# lambda_function.py 第 2/13 段：日志、错误码与错误翻译辅助
class CardError(Exception):
    """受控错误：携带 D02 退出码 code、短码 short 与可安全记录的 detail。

    输入 code(0-4)、short(E_*) 与单行 detail；输出由 main/handler 统一转为日志与退出码。
    失败分支：detail 在写入日志前截断并去除换行，不携带令牌、签名或任务正文。
    """
    def __init__(self, code: int, short: str, detail: str):
        super().__init__(f"{short}: {detail}")
        self.code = code
        self.short = short
        self.detail = re.sub(r"\s+", " ", str(detail))[:200]


def utc_now_iso() -> str:
    """生成 D02 第 4 节要求的 RFC 3339 UTC 毫秒时间戳（带 Z）。"""
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime()) + f".{int(time.time() * 1000) % 1000:03d}Z"


def json_dumps(obj: Any) -> str:
    """紧凑 JSON 序列化并拒绝 NaN/Infinity；失败由调用方按 E_JSON 处理。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def emit_log(
    level: str,
    event: str,
    rc: int,
    msg: str,
    *,
    session_id: str = "",
    task_id: str = "",
    err: str = "",
    bytes_: Optional[int] = None,
    duration_ms: Optional[int] = None,
    sink: Any = None,
    log_level: str = DEFAULT_LOG_LEVEL,
) -> None:
    """输出一行 D02 JSON Lines 日志；低于 log_level 的事件直接丢弃。

    输入固定字段与可选 err/bytes/duration_ms；输出写入 sink（默认 sys.stderr）。
    单行上限 4 KiB，msg 截断到 256 字符并去换行，避免日志膨胀或注入额外行。
    """
    if LOG_LEVELS.get(level, 20) < LOG_LEVELS.get(log_level, 20):
        return
    row: Dict[str, Any] = {
        "ts": utc_now_iso(),
        "level": level,
        "component": COMPONENT,
        "event": event,
        "session_id": session_id if SESSION_RE.fullmatch(session_id) else "",
        "task_id": task_id if TASK_ID_RE.fullmatch(task_id) else "",
        "rc": rc,
        "msg": re.sub(r"\s+", " ", str(msg))[:256],
    }
    if err:
        row["err"] = err[:200]
    if bytes_ is not None:
        row["bytes"] = max(0, int(bytes_))
    if duration_ms is not None:
        row["duration_ms"] = max(0, int(duration_ms))
    try:
        line = json_dumps(row)
    except ValueError:
        return  # 序列化异常不阻断主流程
    if len(line.encode("utf-8")) > 4096:
        row["msg"] = row["msg"][:64]
        line = json_dumps(row)[:4090]
    (sink if sink is not None else sys.stderr).write(line + "\n")


def translate_client_error(exc: ClientError) -> CardError:
    """把 DynamoDB ClientError 映射为 D02 退出码与短码。

    输入 botocore ClientError；输出 CardError。ConditionalCheckFailedException 属于
    正常幂等/租约竞争，由调用方单独处理，不进入本函数。
    """
    code = str(exc.response.get("Error", {}).get("Code", "InternalServerError"))
    if code in ("AccessDeniedException", "UnrecognizedClientException"):
        return CardError(EXIT_PERM, "E_PERM", f"DynamoDB denied: {code}")
    if code in ("ProvisionedThroughputExceededException", "ThrottlingException", "RequestLimitExceeded"):
        return CardError(EXIT_NET, "E_RATE_LIMIT", f"DynamoDB throttled: {code}")
    if code in ("ResourceNotFoundException", "ResourceInUseException"):
        return CardError(EXIT_ARG, "E_NOT_FOUND", f"DynamoDB resource: {code}")
    if code in ("ValidationException", "SerializationException"):
        return CardError(EXIT_VERIFY, "E_VERIFY", f"DynamoDB validation: {code}")
    return CardError(EXIT_NET, "E_INTERNAL", f"DynamoDB {type(exc).__name__}: {code}")
```
条件：见卡头前提；`emit_log` 的 `sink` 只用于 `--selftest` 收集断言日志，生产 handler 写 `sys.stderr` 由 Lambda 采集到 CloudWatch。
检测/噪声：本段无独立 AWS 行为；`request.done`/`request.error` 等事件由后续 handler 与客户端触发，字段符合 D02 第 4 节，不含 `<CHANNEL_TOKEN>`、`<HMAC_SECRET>`、签名与正文。

### 3. 命令行与 JSON 配置读取

本段实现四层配置的输入层：自定义 `ArgumentParser` 把参数错误转为 D02 的 `E_ARG(1)`，并读取 UTF-8 无 BOM、≤1 MiB、无重复键与非法常量的 JSON 配置文件。显式 `--config` 不存在按 `E_ARG(1)`，默认路径不存在则跳过文件层。

```python
# lambda_function.py 第 3/13 段：命令行与 JSON 配置读取
class CardArgumentParser(argparse.ArgumentParser):
    """把 argparse 的默认退出码 2 改为 D02 的 E_ARG(1)。"""
    def error(self, message: str) -> None:
        raise CardError(EXIT_ARG, "E_ARG", message[:200])


def parse_cli(argv: List[str]) -> Dict[str, Any]:
    """解析本卡命令行参数；返回仅含显式给定项的字典（未给定时值为 None）。

    输入 argv（不含程序名）；输出 CLI 层配置与模式标记；未知参数或缺值抛 E_ARG(1)。
    """
    p = CardArgumentParser(add_help=False, description="R-C2X-124 Lambda Function URL lab")
    p.add_argument("--help", action="store_true")
    p.add_argument("--selftest", action="store_true")
    p.add_argument("--poll", action="store_true")
    p.add_argument("--config")
    p.add_argument("--function-url")
    p.add_argument("--uri-prefix")
    p.add_argument("--tasks-table")
    p.add_argument("--channel-token")
    p.add_argument("--hmac-secret")
    p.add_argument("--state-file")
    p.add_argument("--cloud-region")
    p.add_argument("--client-timeout", type=int)
    p.add_argument("--polls", type=int)
    p.add_argument("--log-level")
    ns = p.parse_args(argv)
    if ns.help:
        return {"help": True}
    if ns.selftest and ns.poll:
        raise CardError(EXIT_ARG, "E_ARG", "--selftest and --poll are mutually exclusive")
    mode = "selftest" if ns.selftest else ("poll" if ns.poll else "")
    if not mode:
        raise CardError(EXIT_ARG, "E_ARG", "choose --selftest or --poll")
    return {
        "help": False, "mode": mode, "config": ns.config,
        "function_url": ns.function_url, "uri_prefix": ns.uri_prefix,
        "tasks_table": ns.tasks_table, "channel_token": ns.channel_token,
        "hmac_secret": ns.hmac_secret, "state_file": ns.state_file,
        "cloud_region": ns.cloud_region, "client_timeout": ns.client_timeout,
        "polls": ns.polls, "log_level": ns.log_level,
    }


def load_json_config(path: str, *, explicit: bool) -> Dict[str, Any]:
    """读取 JSON 配置层；拒绝 BOM、非 UTF-8、重复键、NaN/Infinity 与超 1 MiB。

    输入 path 与是否显式指定；输出顶层字典。显式路径不存在抛 E_ARG(1)，
    读取被拒抛 E_PERM(4)，内容非法抛 E_JSON(3)。
    """
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        if explicit:
            raise CardError(EXIT_ARG, "E_ARG", "explicit config file not found") from None
        return {}
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "config read denied") from None
    except OSError as exc:
        raise CardError(EXIT_NET, "E_NET", f"config read failed: {type(exc).__name__}") from None
    if not raw or raw.startswith(b"\xef\xbb\xbf") or len(raw) > MAX_CONFIG_BYTES:
        raise CardError(EXIT_VERIFY, "E_JSON", "config empty, BOM or >1 MiB")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise CardError(EXIT_VERIFY, "E_JSON", "config not UTF-8") from None

    def no_dup(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
        obj: Dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate key: {key[:40]}")
            obj[key] = value
        return obj

    def bad_const(token: str) -> Any:
        raise ValueError(f"invalid JSON constant: {token}")

    try:
        obj = json.loads(text, object_pairs_hook=no_dup, parse_constant=bad_const)
    except ValueError:
        raise CardError(EXIT_VERIFY, "E_JSON", "config JSON invalid") from None
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "config top level not object")
    return obj
```
条件：`--config` 或 `CSKF_CONFIG` 指向的显式路径必须可读；默认 `./cskf.json` 不存在时跳过文件层。
检测/噪声：读取本地配置不产生 AWS 或网络行为；`no_dup` 与 `bad_const` 拒绝的非法配置按 `E_JSON(3)` 记 `fatal`，不打印字段值。

### 4. 配置合并、Lambda 环境变量桥接与校验

本段按「命令行 > `CSKF_*` > JSON > 默认值」合并配置，并把 Lambda 运行时的 `TABLE_NAME`/`CHANNEL_SECRET`/`CHANNEL_TOKEN`/`URI_PREFIX` 桥接到统一字段名。合并后逐项校验类型、范围、URL 安全边界与路径，机密值只保留在内存字典中。

```python
# lambda_function.py 第 4/13 段：配置合并、Lambda 环境变量桥接与校验
DEFAULTS: Dict[str, Any] = {
    "function_url": "http://127.0.0.1:8443",
    "uri_prefix": "cskf-lab",
    "tasks_table": "cskf-lab-tasks",
    "channel_token": "",
    "hmac_secret": "",
    "state_file": "./state/lambda-furl-state.json",
    "cloud_region": "us-east-1",
    "client_timeout": CLIENT_TIMEOUT_SECONDS,
    "polls": 1,
    "log_level": DEFAULT_LOG_LEVEL,
}


def validate_function_url(url: str) -> None:
    """校验 <FUNCTION_URL>：≤1024，无 userinfo/query/fragment，明文 http 仅限回环。"""
    if not isinstance(url, str) or not url or len(url) > 1024:
        raise CardError(EXIT_ARG, "E_ARG", "function_url invalid")
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise CardError(EXIT_ARG, "E_ARG", "function_url scheme invalid")
    if p.username or p.password or p.query or p.fragment:
        raise CardError(EXIT_ARG, "E_ARG", "function_url contains userinfo/query/fragment")
    if p.scheme == "http" and p.hostname not in ("127.0.0.1", "::1", "localhost"):
        raise CardError(EXIT_ARG, "E_ARG", "plaintext http only allowed on loopback")


def merge_config(cli: Dict[str, Any], env: Optional[Dict[str, str]] = None,
                 js: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """按四层优先级合并配置并返回校验后的字典。

    输入 cli/env/js 三层；输出统一配置。Lambda handler 只传空 cli/js，
    由 TABLE_NAME/CHANNEL_SECRET/CHANNEL_TOKEN/URI_PREFIX 提供运行值；
    缺失必填机密或字段非法抛 E_ARG(1)，类型解析失败抛 E_VERIFY(3)。
    """
    env = os.environ if env is None else env
    js = {} if js is None else js
    cfg = dict(DEFAULTS)
    unknown = [k for k in js if k not in DEFAULTS]
    # 第三层：JSON 字段（机密字段不接受文件提供）
    for key in DEFAULTS:
        if key in ("channel_token", "hmac_secret"):
            continue
        if js.get(key) is not None:
            cfg[key] = js[key]
    # Lambda 运行时环境变量桥接：命名与 SAM 模板 Environment.Variables 一致
    for key, name in (("tasks_table", "TABLE_NAME"), ("hmac_secret", "CHANNEL_SECRET"),
                      ("channel_token", "CHANNEL_TOKEN"), ("uri_prefix", "URI_PREFIX")):
        if env.get(name):
            cfg[key] = env[name]
    # 第二层：CSKF_* 环境变量，可覆盖 Lambda 变量与 JSON 字段
    for key in DEFAULTS:
        value = env.get("CSKF_" + key.upper())
        if value is not None and value != "":
            cfg[key] = value
    # 第一层：命令行，最高优先级
    for key in DEFAULTS:
        if cli.get(key) is not None:
            cfg[key] = cli[key]
    # 数值字段统一解析为 int，拒绝字符串以外的布尔与浮点类型
    for key in ("client_timeout", "polls"):
        val = cfg[key]
        if isinstance(val, str):
            try:
                cfg[key] = int(val, 10)
            except ValueError:
                raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} not integer") from None
        elif isinstance(val, bool) or not isinstance(val, int):
            raise CardError(EXIT_VERIFY, "E_VERIFY", f"{key} type invalid")
    # 字符串字段范围与格式校验：机密的真实值不进入任何错误文本
    if not isinstance(cfg["uri_prefix"], str) or not URI_PREFIX_RE.fullmatch(cfg["uri_prefix"]):
        raise CardError(EXIT_ARG, "E_ARG", "uri_prefix invalid")
    if not isinstance(cfg["tasks_table"], str) or not TABLE_RE.fullmatch(cfg["tasks_table"]):
        raise CardError(EXIT_ARG, "E_ARG", "tasks_table invalid")
    if not isinstance(cfg["cloud_region"], str) or not REGION_RE.fullmatch(cfg["cloud_region"]):
        raise CardError(EXIT_ARG, "E_ARG", "cloud_region invalid")
    for key in ("channel_token", "hmac_secret"):
        if not isinstance(cfg[key], str) or not SECRET_RE.fullmatch(cfg[key]):
            raise CardError(EXIT_ARG, "E_ARG", f"{key} missing or invalid (len only)")
    state = cfg["state_file"]
    if (not isinstance(state, str) or not state or len(state) > 260
            or "\x00" in state or ".." in state):
        raise CardError(EXIT_ARG, "E_ARG", "state_file invalid")
    if cfg["log_level"] not in LOG_LEVELS:
        raise CardError(EXIT_ARG, "E_ARG", "log_level not in enum")
    if not (1 <= cfg["client_timeout"] <= 300) or not (0 <= cfg["polls"] <= 10000):
        raise CardError(EXIT_ARG, "E_ARG", "timeout or polls out of range")
    if cli.get("mode") == "poll" and cfg["client_timeout"] <= FUNCTION_TIMEOUT_SECONDS:
        raise CardError(EXIT_ARG, "E_ARG", "client_timeout must exceed function Timeout 30")
    validate_function_url(cfg["function_url"])
    cfg["unknown_json_keys"] = len(unknown)
    return cfg
```
条件：handler 调用时 `TABLE_NAME`、`CHANNEL_SECRET`、`CHANNEL_TOKEN` 必须由 SAM 模板注入；`--poll` 时 `client_timeout` 必须严格大于 30 秒。
检测/噪声：合并结果记入 `config.loaded`，只含非敏感字段与 `unknown_json_keys` 数量，不含 `<CHANNEL_TOKEN>`、`<HMAC_SECRET>` 或 `function_url` 的查询串；本段不发起网络调用。

### 5. HMAC-SHA256 与时间窗校验

本段实现应用层认证：先检查小写头与 `X-Timestamp` 的 ±300 秒窗口，再对 `<CHANNEL_TOKEN>` 与 `X-Signature` 做常量时间比较。签名覆盖方法、时间戳、原始路径与原始请求体字节，计算在严格 JSON 解析之前完成，避免规范化改变被签名内容。

```python
# lambda_function.py 第 5/13 段：HMAC-SHA256 与时间窗校验
def canonical_string(method: str, timestamp: str, raw_path: str, body: bytes) -> bytes:
    """构造签名规范化字节串：METHOD\\nTIMESTAMP\\nRAW_PATH\\n + 原始 body 字节。

    输入方法、时间戳字符串、Function URL rawPath 与 body 原始字节；
    输出 HMAC 输入。包含方法与路径可防止跨端点重放，直接拼 body 字节避免 JSON 重排歧义。
    """
    return f"{method}\n{timestamp}\n{raw_path}\n".encode("utf-8") + body


def sign_request(method: str, timestamp: str, raw_path: str, body: bytes,
                 secret: str, token: str) -> Dict[str, str]:
    """客户端生成认证请求头；与 verify_request 使用同一规范化串。

    输入方法与规范化参数及机密；输出含 X-Timestamp/X-Channel-Token/X-Signature 的头字典。
    """
    sig = hmac.new(secret.encode("utf-8"),
                   canonical_string(method, timestamp, raw_path, body),
                   hashlib.sha256).hexdigest()
    return {
        "Content-Type": "application/json",
        "X-Timestamp": timestamp,
        "X-Channel-Token": token,
        "X-Signature": sig,
    }


def verify_request(headers: Dict[str, str], method: str, raw_path: str, body: bytes,
                   secret: str, token: str, now: Optional[int] = None) -> bool:
    """校验时间窗、通道令牌与 HMAC 签名；任一失败抛 E_AUTH(4)。

    输入 event.headers（键为小写）、方法、rawPath、body 原始字节与两个机密；
    输出 True。先做时间戳与长度等廉价检查，再算摘要与 HMAC；
    两侧先 SHA-256 为定长 64 字符十六进制后交给 hmac.compare_digest，避免长度侧信道。
    """
    now = int(time.time()) if now is None else now
    low = {str(k).lower(): str(v) for k, v in (headers or {}).items()}
    ts = low.get("x-timestamp", "")
    got_token = low.get("x-channel-token", "")
    got_sig = low.get("x-signature", "")
    if not re.fullmatch(r"[0-9]{10,12}", ts):
        raise CardError(EXIT_PERM, "E_AUTH", "X-Timestamp missing or malformed")
    try:
        drift = abs(int(ts) - now)
    except ValueError:
        raise CardError(EXIT_PERM, "E_AUTH", "X-Timestamp unparseable") from None
    if drift > WINDOW_SECONDS:
        raise CardError(EXIT_PERM, "E_AUTH", f"X-Timestamp drift>{WINDOW_SECONDS}s")
    exp_token = hashlib.sha256(token.encode("utf-8")).hexdigest()
    act_token = hashlib.sha256(got_token.encode("utf-8")).hexdigest()
    if not hmac.compare_digest(exp_token, act_token):
        raise CardError(EXIT_PERM, "E_AUTH", "X-Channel-Token mismatch")
    expected = hmac.new(secret.encode("utf-8"),
                        canonical_string(method, ts, raw_path, body),
                        hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, got_sig.lower()):
        raise CardError(EXIT_PERM, "E_AUTH", "X-Signature mismatch")
    return True
```
条件：客户端与 handler 必须配置相同的 `<CHANNEL_TOKEN>` 与 `<HMAC_SECRET>`，且时钟偏差不超过 ±300 秒；`rawPath` 在客户端与服务端必须一致（含 `<URI_PREFIX>`）。
检测/噪声：认证成功无独立 AWS 行为；失败时 handler 记 `request.error`（`rc=4`、`err=E_AUTH: ...`）并返回 401，日志不包含任何令牌、签名或正文；大量 401 是扫描或密钥轮换不同步的观测线索。

### 6. event 解析、严格 JSON 与路由

本段解析 Function URL 的 payload 2.0 事件，处理 Base64 编码请求体并限制 6 MB，严格解析 JSON（拒绝重复键、`NaN`/`Infinity`、非对象顶层），只放行 `POST /<URI_PREFIX>/poll`，并规范化 `result` 字段。

```python
# lambda_function.py 第 6/13 段：event 解析、严格 JSON 与路由
def strict_json_loads(text: str) -> Any:
    """严格 JSON 解析：拒绝重复键与 NaN/Infinity，兼容 RFC 8259。"""
    def no_dup(pairs: List[Tuple[str, Any]]) -> Dict[str, Any]:
        obj: Dict[str, Any] = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError("duplicate key")
            obj[key] = value
        return obj

    def bad_const(token: str) -> Any:
        raise ValueError(f"invalid constant {token}")

    return json.loads(text, object_pairs_hook=no_dup, parse_constant=bad_const)


def normalize_result(result: Any, implant_id: str) -> Dict[str, Any]:
    """校验并规范化请求体中的 result；失败抛 E_ARG/E_TYPE/E_FRAME。

    输入 result 对象与已校验的 implant_id；输出可写入 DynamoDB 的结果字典。
    仅接受 0–4 的结果码与 E_* 短码，data 上限留出 JSON 封装余量。
    """
    if not isinstance(result, dict):
        raise CardError(EXIT_VERIFY, "E_TYPE", "result not object")
    tid = result.get("task_id")
    rc = result.get("rc")
    err = result.get("err")
    data = result.get("data", "")
    if not isinstance(tid, str) or not TASK_ID_RE.fullmatch(tid):
        raise CardError(EXIT_ARG, "E_ARG", "result.task_id invalid")
    if isinstance(rc, bool) or not isinstance(rc, int) or rc not in (0, 1, 2, 3, 4):
        raise CardError(EXIT_VERIFY, "E_TYPE", "result.rc out of 0-4")
    if not isinstance(err, str) or not re.fullmatch(r"E_[A-Z_]{2,24}", err):
        raise CardError(EXIT_VERIFY, "E_TYPE", "result.err invalid")
    if not isinstance(data, str) or len(data.encode("utf-8")) > MAX_RESPONSE_BYTES - 4096:
        raise CardError(EXIT_VERIFY, "E_FRAME", "result.data exceeds 6 MiB budget")
    return {"task_id": tid, "implant_id": implant_id,
            "rc": rc, "err": err, "data": data}


def parse_event(event: Any, cfg: Dict[str, Any]) -> Tuple[str, str, Dict[str, str], bytes, Dict[str, Any]]:
    """解析 Function URL 事件并强制路由为 POST /<URI_PREFIX>/poll。

    输入 event 与配置；输出方法、rawPath、头字典、原始 body 字节与已校验 JSON 对象。
    其他路径/方法抛 E_NOT_FOUND(1)；Base64/JSON/长度错误分别抛 E_VERIFY(3)。
    """
    if not isinstance(event, dict):
        raise CardError(EXIT_ARG, "E_ARG", "event not object")
    raw_path = event.get("rawPath") or ""
    http = (event.get("requestContext") or {}).get("http") or {}
    method = str(http.get("method") or event.get("httpMethod") or "").upper()
    headers = event.get("headers") or {}
    body = event.get("body") or ""
    if event.get("isBase64Encoded"):
        try:
            body_bytes = base64.b64decode(body, validate=True)
        except (ValueError, TypeError):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "body base64 invalid") from None
    else:
        body_bytes = body.encode("utf-8") if isinstance(body, str) else bytes(body)
    expected_path = "/" + cfg["uri_prefix"].strip("/") + "/poll"
    if method != "POST" or raw_path != expected_path:
        raise CardError(EXIT_ARG, "E_NOT_FOUND", "unsupported route or method")
    if len(body_bytes) > MAX_BODY_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", "request body exceeds 6 MiB")
    if not body_bytes:
        raise CardError(EXIT_VERIFY, "E_JSON", "empty request body")
    try:
        doc = strict_json_loads(body_bytes.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise CardError(EXIT_VERIFY, "E_JSON", "invalid JSON body") from None
    if not isinstance(doc, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "body top level not object")
    implant_id = doc.get("implant_id")
    if not isinstance(implant_id, str) or not SESSION_RE.fullmatch(implant_id):
        raise CardError(EXIT_ARG, "E_ARG", "implant_id invalid")
    if doc.get("result") is not None:
        doc["result"] = normalize_result(doc["result"], implant_id)
    return method, raw_path, headers, body_bytes, doc
```
条件：请求路径必须精确等于 `/<URI_PREFIX>/poll` 且方法为 `POST`；`implant_id` 为 16 位小写十六进制（D02 `<SESSION_ID>` 格式）。
检测/噪声：未知路径无论方法统一返回 404，减少端点枚举信息；413 `E_FRAME` 表示请求体超 6 MiB，记 `request.error` 且 `rc=3`，可与 401 探测在 WAF/访问日志中分开统计。

### 7. 结果幂等写入 PutItem

本段把客户端回传的执行结果写入 `<TASKS_TABLE>`。结果项以 `res#<TASK_ID>` 为主键 `task_id` 值，`ConditionExpression="attribute_not_exists(task_id)"` 实现幂等；`ConditionalCheckFailedException` 视为成功去重，其他 DynamoDB 错误翻译为退出码与短码。

```python
# lambda_function.py 第 7/13 段：结果幂等写入 PutItem
def get_table(cfg: Dict[str, Any]) -> Any:
    """返回顶层初始化的 DynamoDB Table，或自检注入的内存桩。

    输入配置字典；输出支持 put_item/query/update_item 的表对象。
    Lambda 顶层未初始化（缺 TABLE_NAME 或缺 boto3）时抛 E_INTERNAL(2)。
    """
    table = cfg.get("_table") if cfg.get("_table") is not None else _TABLE
    if table is None:
        raise CardError(EXIT_NET, "E_INTERNAL", "DynamoDB table not initialized")
    return table


def store_result(table: Any, result: Dict[str, Any], cfg: Dict[str, Any],
                 now: Optional[int] = None) -> str:
    """条件写入结果项；返回 'stored' 或 'dedup'。

    输入表对象与已规范化 result。主键 task_id 使用 'res#' + 原任务 ID，
    与任务项 task_id=<TASK_ID> 区分；expires_at 供 DynamoDB TTL 7 天后清理。
    ConditionalCheckFailedException 说明结果已存在，按幂等成功处理；
    其他 ClientError 经 translate_client_error 抛出，由 handler 转 503。
    """
    now = int(time.time()) if now is None else now
    item = {
        "task_id": "res#" + result["task_id"],
        "implant_id": result["implant_id"],
        "result_rc": result["rc"],
        "result_err": result["err"],
        "result_data": result["data"],
        "created_at": now,
        "expires_at": now + 7 * 86400,
    }
    try:
        table.put_item(Item=item, ConditionExpression="attribute_not_exists(task_id)")
        return "stored"
    except ClientError as exc:
        code = str(exc.response.get("Error", {}).get("Code", ""))
        if code == "ConditionalCheckFailedException":
            return "dedup"
        raise translate_client_error(exc) from None
```
条件：表的主键属性名必须为 `task_id`，并已开启 `expires_at` 的 TTL；IAM 需 `dynamodb:PutItem`。
检测/噪声：`result.stored` 与 `result.dedup` 事件（后者为 `DEBUG`，`rc=0`）反映 DynamoDB `PutItem` 条件写入；CloudTrail 数据事件（如启用）中可见 `PutItem` 与 `ConditionalCheckFailedException` 错误码，重复提交时错误码升高属正常幂等噪声。

### 8. Query pending 与条件 UpdateItem 租约

本段在 GSI `status-created` 上查询 pending 候选任务，逐个尝试条件 `UpdateItem` 将 `status` 从 `pending` 改为 `leased` 并写入 `lease_until`。条件失败的候选（已被其他并发调用租走或租约未过期）直接跳过，保证单任务不会被重复下发。

```python
# lambda_function.py 第 8/13 段：Query pending 与条件 UpdateItem 租约
def lease_task(table: Any, implant_id: str, cfg: Dict[str, Any],
               now: Optional[int] = None) -> Optional[Dict[str, Any]]:
    """查询并原子租借一条 pending 任务；无可用任务返回 None。

    输入表对象、会话 ID 与配置。Query 走 GSI status-created（最终一致），
    只取最近 24 小时的 pending 候选并按 created_at 升序；FilterExpression 过滤 implant_id。
    UpdateItem 条件为 status=pending 且租约不存在或已过期，成功返回 ALL_NEW 属性；
    其他 ClientError 经 translate_client_error 抛出，由 handler 转 503 + Retry-After。
    """
    now = int(time.time()) if now is None else now
    try:
        resp = table.query(
            TableName=cfg["tasks_table"],
            IndexName="status-created",
            KeyConditionExpression="#s = :pending AND created_at >= :cutoff",
            FilterExpression="implant_id = :i",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={
                ":pending": "pending",
                ":i": implant_id,
                ":cutoff": now - 86400,
            },
            Limit=10,
            ScanIndexForward=True,
        )
    except ClientError as exc:
        raise translate_client_error(exc) from None
    for cand in resp.get("Items", []):
        if not isinstance(cand.get("task_id"), str):
            continue  # 跳过主键缺失的异常项，不影响后续候选
        try:
            leased = table.update_item(
                TableName=cfg["tasks_table"],
                Key={"task_id": cand["task_id"]},
                ConditionExpression=(
                    "#s = :pending AND (attribute_not_exists(lease_until) OR lease_until < :now)"
                ),
                UpdateExpression="SET #s = :leased, lease_until = :lu, updated_at = :now",
                ExpressionAttributeNames={"#s": "status"},
                ExpressionAttributeValues={
                    ":pending": "pending",
                    ":leased": "leased",
                    ":now": now,
                    ":lu": now + LEASE_SECONDS,
                },
                ReturnValues="ALL_NEW",
            )
            return leased.get("Attributes", cand)
        except ClientError as exc:
            code = str(exc.response.get("Error", {}).get("Code", ""))
            if code == "ConditionalCheckFailedException":
                continue  # 并发租约竞争或租约仍有效，尝试下一个候选
            raise translate_client_error(exc) from None
    return None
```
条件：GSI `status-created` 必须存在且 `status`/`created_at` 属性已按字符串/数字写入；IAM 需 `dynamodb:Query` 与 `dynamodb:UpdateItem`。
检测/噪声：`task.leased` 记成功租约（含 `task_id`），无候选时 `task.none` 为 `DEBUG`；GSI 最终一致导致短时 204 属正常噪声，不应直接判为通道失效；`ConditionalCheckFailedException` 在 CloudTrail 数据事件中可能表现为条件更新失败的常见并发记录。

### 9. 响应构造与 handler 主流程

本段构造 204/200 与 D02 `error` 响应，并实现 Lambda 入口 `handler`。主流程严格按「解析 → 校验 → 结果幂等写入 → 条件租约 → 响应」执行，所有未捕获异常收敛为 503 + `Retry-After: 2` 的 JSON 信封，不把平台 HTML 错误当任务返回。

```python
# lambda_function.py 第 9/13 段：响应构造与 handler 主流程
def make_error_response(status: int, short: str, data: str,
                        *, retry_after: Optional[str] = None) -> Dict[str, Any]:
    """按 D02 第 5.2 节构造 error 信封响应，必要时附带 Retry-After。"""
    headers = {"Cache-Control": "no-store", "Content-Type": "application/json"}
    if retry_after is not None:
        headers["Retry-After"] = str(retry_after)
    body = {"rc": RC_BY_ERR.get(short, EXIT_NET), "err": short, "data": str(data)[:256]}
    return {"statusCode": status, "headers": headers, "body": json_dumps(body)}


def build_task_response(leased: Dict[str, Any]) -> Dict[str, Any]:
    """构造 200 任务响应并在序列化后核对 6 MiB 同步响应上限。"""
    obj = {
        "status": "ok",
        "task": {
            "task_id": str(leased.get("task_id", "")),
            "payload": leased.get("payload", {}),
            "lease_until": leased.get("lease_until"),
        },
    }
    encoded = json_dumps(obj)
    if len(encoded.encode("utf-8")) > MAX_RESPONSE_BYTES:
        raise CardError(EXIT_NET, "E_INTERNAL", "leased task exceeds 6 MiB response")
    return {"statusCode": 200,
            "headers": {"Cache-Control": "no-store", "Content-Type": "application/json"},
            "body": encoded}


def handler(event: Any, context: Any, cfg_override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Lambda Function URL 入口；返回 Function URL payload 2.0 响应对象。

    输入 event（payload 2.0）、context（未使用）与仅自检使用的 cfg_override；
    输出 204/200 或 4xx/503 响应。所有分支均在函数内被捕获并返回合法 HTTP 响应，
    避免 Lambda 把异常转为平台 HTML 错误。
    """
    # 正常 Lambda 调用只使用环境变量；cfg_override 仅由 run_selftest 注入内存桩。
    cfg = cfg_override if cfg_override is not None else merge_config({}, None, None)
    started = time.monotonic()
    session_id, task_id, raw_path = "", "", ""
    try:
        method, raw_path, headers, body, doc = parse_event(event, cfg)
        verify_request(headers, method, raw_path, body,
                       cfg["hmac_secret"], cfg["channel_token"])
        session_id = doc["implant_id"]
        table = get_table(cfg)
        if doc.get("result") is not None:
            result = doc["result"]
            task_id = result["task_id"]
            state = store_result(table, result, cfg)
            emit_log("INFO" if state == "stored" else "DEBUG", "result." + state,
                     0, f"result PutItem {state}", session_id=session_id, task_id=task_id)
        leased = lease_task(table, session_id, cfg)
        if leased is None:
            emit_log("DEBUG", "task.none", 0, "no pending task", session_id=session_id)
            resp = {"statusCode": 204, "headers": {"Cache-Control": "no-store"}, "body": ""}
        else:
            task_id = str(leased.get("task_id", ""))
            emit_log("INFO", "task.leased", 0, "conditional UpdateItem leased pending task",
                     session_id=session_id, task_id=task_id)
            resp = build_task_response(leased)
        emit_log("INFO", "request.done", 0, f"status={resp['statusCode']} path={raw_path}",
                 session_id=session_id, task_id=task_id, bytes_=len(body),
                 duration_ms=int((time.monotonic() - started) * 1000))
        return resp
    except CardError as exc:
        status = HTTP_BY_ERR.get(exc.short, 503)
        retry = RETRY_AFTER_SECONDS if status == 503 else None
        emit_log("ERROR" if status >= 500 else "WARN", "request.error", exc.code,
                 f"status={status} path={raw_path}", session_id=session_id,
                 task_id=task_id, err=f"{exc.short}: {exc.detail}")
        return make_error_response(status, exc.short, exc.detail, retry_after=retry)
    except Exception as exc:
        # 未预期异常统一 503 + Retry-After，只记异常类名不记堆栈与正文
        emit_log("ERROR", "request.error", EXIT_NET, "status=503 unhandled",
                 session_id=session_id, task_id=task_id,
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return make_error_response(503, "E_INTERNAL", "internal error",
                                   retry_after=RETRY_AFTER_SECONDS)
```
条件：Lambda 函数须配置 `TABLE_NAME`、`CHANNEL_SECRET`、`CHANNEL_TOKEN`、`URI_PREFIX`，且顶层 `_TABLE` 已初始化或自检注入 `_table`；`Timeout: 30` 内未能完成时将由平台直接返回 502/503。
检测/噪声：`request.done` 的 `status=204` 与 `status=200` 比例、`duration_ms` 分布，以及 `request.error` 的 `rc=4`（401）与 `err=E_INTERNAL`（503）是核心观测面；`Cache-Control: no-store` 阻止中间缓存复用空轮询或任务响应。

### 10. 客户端请求与响应判定

本段实现本地轮询端的一次请求：加载 `<STATE_FILE>` 中的待回传结果、用同一规范化串签名、`urlopen(timeout=45)` 发送，并在解析前严格判断状态码与 `Content-Type`。收到 204 直接返回空结果跳过解析；429/502/503 按 `Retry-After` 退避；非 JSON 平台错误页按 `E_INTERNAL(2)` 拒绝。

```python
# lambda_function.py 第 10/13 段：客户端请求与响应判定
def load_state(path: str) -> Dict[str, Any]:
    """读取客户端状态文件；不存在时返回空字典，损坏按 E_JSON/E_VERIFY 退出 3。"""
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
    except FileNotFoundError:
        return {}
    except PermissionError:
        raise CardError(EXIT_PERM, "E_PERM", "state read denied") from None
    if not raw or len(raw) > MAX_CONFIG_BYTES or raw.startswith(b"\xef\xbb\xbf"):
        raise CardError(EXIT_VERIFY, "E_JSON", "state empty, BOM or >1 MiB")
    try:
        obj = strict_json_loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise CardError(EXIT_VERIFY, "E_JSON", "state JSON invalid") from None
    if not isinstance(obj, dict):
        raise CardError(EXIT_VERIFY, "E_JSON", "state top level not object")
    return obj


def save_state(path: str, state: Dict[str, Any]) -> None:
    """原子写状态文件（同目录临时文件 + os.replace，权限 0600）。"""
    folder = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(folder, exist_ok=True)
    tmp = os.path.join(folder, f".{os.path.basename(path)}.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(json_dumps(state) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except Exception:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def poll_once(cfg: Dict[str, Any], opener: Any = None) -> Tuple[str, Optional[Dict[str, Any]]]:
    """向 Function URL 发送一次带 HMAC 的 POST；返回 ('empty'|'task', 载荷或 None)。

    输入配置与可注入 opener（仅自检使用）；输出状态标记与任务字典。
    204 直接返回 empty 而不解析正文；非 JSON 响应按 E_INTERNAL(2) 处理；
    平台 429/502/503 与网络超时分别归 E_RATE_LIMIT/E_INTERNAL/E_TIMEOUT(2)。
    """
    url = cfg["function_url"].rstrip("/") + "/" + cfg["uri_prefix"].strip("/") + "/poll"
    state = load_state(cfg["state_file"])
    # 会话 ID 取自状态文件，首次运行时由固定种子派生 16 位十六进制合成值（非真实主机标识）
    implant_id = state.get("session_id")
    if not isinstance(implant_id, str) or not SESSION_RE.fullmatch(implant_id):
        implant_id = hashlib.sha256(b"cskf-lab-session").hexdigest()[:16]
    payload: Dict[str, Any] = {"implant_id": implant_id, "result": None}
    if isinstance(state.get("pending_result"), dict):
        payload["result"] = state["pending_result"]
    body = json_dumps(payload).encode("utf-8")
    if len(body) > MAX_BODY_BYTES:
        raise CardError(EXIT_VERIFY, "E_FRAME", "poll request exceeds 6 MiB")
    ts = str(int(time.time()))
    headers = sign_request("POST", ts, urllib.parse.urlparse(url).path or "/",
                           body, cfg["hmac_secret"], cfg["channel_token"])
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    emit_log("DEBUG", "poll.request", 0, f"POST path={urllib.parse.urlparse(url).path}",
             bytes_=len(body))
    do_open = opener if opener is not None else urllib.request.urlopen
    try:
        with do_open(req, timeout=cfg["client_timeout"]) as resp:
            status = resp.status
            ctype = resp.headers.get("Content-Type", "")
            raw = resp.read(MAX_RESPONSE_BYTES + 1)
            retry_after = resp.headers.get("Retry-After")
    except urllib.error.HTTPError as exc:
        status, ctype = exc.code, exc.headers.get("Content-Type", "")
        raw, retry_after = b"", exc.headers.get("Retry-After")
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise CardError(EXIT_NET, "E_TIMEOUT", "poll request timed out") from None
        raise CardError(EXIT_NET, "E_NET", f"poll network error: {type(exc.reason).__name__}") from None
    if status == 204:
        emit_log("DEBUG", "poll.empty", 0, "204 empty poll; skip body parse")
        return "empty", None
    if status == 200:
        if not ctype.startswith("application/json"):
            raise CardError(EXIT_NET, "E_INTERNAL", "200 without application/json")
        try:
            doc = strict_json_loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise CardError(EXIT_VERIFY, "E_JSON", "200 body not valid JSON") from None
        if (not isinstance(doc, dict) or doc.get("status") != "ok"
                or not isinstance(doc.get("task"), dict)):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "200 task envelope invalid")
        task = doc["task"]
        tid = task.get("task_id")
        if not isinstance(tid, str) or not TASK_ID_RE.fullmatch(tid):
            raise CardError(EXIT_VERIFY, "E_VERIFY", "200 task_id invalid")
        state["last_task_id"] = tid
        state["lease_until"] = task.get("lease_until")
        state["received_at"] = int(time.time())
        state.pop("pending_result", None)
        save_state(cfg["state_file"], state)
        emit_log("INFO", "poll.task", 0, "200 task accepted", task_id=tid, bytes_=len(raw))
        return "task", task
    # 平台状态码按 D02 映射为短码；未知或非 HTTP 错误统一归 E_INTERNAL(2)
    short = HTTP_TO_SHORT.get(status, "E_INTERNAL")
    emit_log("WARN", "poll.backoff", RC_BY_ERR[short],
             f"platform status={status} retry_after={retry_after or '-'}",
             err=f"{short}: HTTP {status}")
    raise CardError(RC_BY_ERR[short], short, f"HTTP {status}")
```
条件：`--poll` 的 `client_timeout` 须大于 30 秒；`<STATE_FILE>` 须可读写且未被其他进程同时占用；`opener` 仅由自检注入。
检测/噪声：客户端日志 `poll.empty`/`poll.task`/`poll.backoff` 对应 204/200/4xx-5xx；`status=502/503` 且 `Content-Type` 为 `text/html` 时不解析正文，避免把平台错误页当任务；`save_state` 的临时文件在成功后即被 `os.replace` 消除。

### 11. 受限执行与轮询主循环

本段实现教学用受限执行（仅 `ping`/`echo`，不涉及命令执行或载荷落地）、把结果写入 `<STATE_FILE>` 的 `pending_result`，并驱动 `run_poll` 循环与退避。退避优先采用响应中的 `Retry-After`，连续 8 次失败退出 2，Ctrl+C 记 `poll.stop` 退出 0。

```python
# lambda_function.py 第 11/13 段：受限执行与轮询主循环
def run_lab_task(task: Dict[str, Any]) -> Dict[str, Any]:
    """仅执行 ping/echo 教学回显；其余命令返回 E_ARG 拒绝结果。

    输入受 200 信封校验的 task（含 task_id 与 payload）；输出可回传的 result 字典。
    不使用 subprocess/eval，payload 中的文本仅作字符串回显并限制长度，
    避免把本卡变成任意命令执行器。
    """
    tid = str(task.get("task_id", ""))
    payload = task.get("payload")
    if not isinstance(payload, dict):
        return {"task_id": tid, "rc": 3, "err": "E_VERIFY", "data": "payload not object"}
    cmd = payload.get("command")
    if cmd == "ping":
        return {"task_id": tid, "rc": 0, "err": "E_OK", "data": "pong"}
    if cmd == "echo":
        text = payload.get("text", "")
        if not isinstance(text, str) or len(text.encode("utf-8")) > 8192:
            return {"task_id": tid, "rc": 3, "err": "E_FRAME", "data": "echo text invalid"}
        return {"task_id": tid, "rc": 0, "err": "E_OK", "data": text}
    return {"task_id": tid, "rc": 1, "err": "E_ARG", "data": "unsupported lab command"}


def run_poll(cfg: Dict[str, Any], *, openers: Optional[List[Any]] = None) -> int:
    """执行 --poll 主循环；返回 D02 退出码 0 或 2。

    输入配置与可选 opener 列表（自检用）；每轮先回传上轮结果再领取任务，
    结果写入 pending_result 留待下一轮，保证「结果先写后取」。
    连续 8 次失败退出 2；Ctrl+C 记 poll.stop 退出 0。
    """
    rounds = cfg["polls"]
    failures = 0
    index = 0
    try:
        while rounds == 0 or index < rounds:
            opener = openers[index] if openers is not None and index < len(openers) else None
            index += 1
            try:
                kind, task = poll_once(cfg, opener=opener)
                failures = 0
                if kind == "task" and task is not None:
                    result = run_lab_task(task)
                    state = load_state(cfg["state_file"])
                    state["pending_result"] = result
                    save_state(cfg["state_file"], state)
                    emit_log("INFO", "lab.result_ready", 0, "result queued for next poll",
                             task_id=result["task_id"])
            except CardError as exc:
                failures += 1
                emit_log("WARN", "poll.failed", exc.code, "poll attempt failed",
                         err=f"{exc.short}: {exc.detail}")
                if failures >= 8:
                    emit_log("ERROR", "fatal", EXIT_NET, "poll aborted after 8 failures",
                             err=f"{exc.short}: consecutive failures")
                    return EXIT_NET
                time.sleep(min(30, 2 ** min(failures, 4)))
    except KeyboardInterrupt:
        emit_log("INFO", "poll.stop", 0, "poll interrupted by operator")
        return EXIT_OK
    emit_log("INFO", "poll.done", 0, f"poll rounds={index - 1} failures={failures}")
    return EXIT_OK
```
条件：`--poll` 需要通过 `<FUNCTION_URL>` 可达测试端点，且 `<STATE_FILE>` 可写；`openers` 仅在 `--selftest` 中注入内存响应桩。
检测/噪声：每轮产生 `poll.request` 与 `poll.empty`（204）或 `poll.task`（200）；失败退避产生 `poll.failed`/`poll.backoff`，对应访问日志中的 429/502/503；`lab.result_ready` 只记任务 ID 与结果码，不记结果正文。

### 12. 纯内存 FakeTable 与自检桩

本段提供实现 DynamoDB 最小语义的 `FakeTable`（`put_item`/`query`/`update_item`），以及生成可控 HTTP 响应的内存 `FakeResponse`/`FakeOpener`。`FakeTable` 对条件表达式按本卡固定写法判定，使 `--selftest` 在无 AWS、无 `boto3`、无网络时也能完整验证幂等与租约竞争。

```python
# lambda_function.py 第 12/13 段：纯内存 FakeTable 与自检桩
class FakeTable:
    """DynamoDB 表内存桩：只实现本卡用到的条件 PutItem、GSI Query 与条件 UpdateItem。"""
    def __init__(self) -> None:
        self.items: Dict[str, Dict[str, Any]] = {}

    def put_item(self, Item: Dict[str, Any], ConditionExpression: str = "") -> None:
        """条件写入；attribute_not_exists(task_id) 命中已有键时抛条件失败。"""
        key = Item.get("task_id")
        if ConditionExpression == "attribute_not_exists(task_id)" and key in self.items:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException",
                                         "Message": "item exists"}}, "PutItem")
        self.items[key] = dict(Item)

    def query(self, **kwargs: Any) -> Dict[str, Any]:
        """按 GSI status-created 语义过滤 status、created_at 与 implant_id。"""
        vals = kwargs.get("ExpressionAttributeValues", {})
        status = vals.get(":pending")
        cutoff = vals.get(":cutoff", 0)
        implant = vals.get(":i")
        found = [
            dict(v) for v in self.items.values()
            if v.get("status") == status and v.get("created_at", 0) >= cutoff
            and v.get("implant_id") == implant
        ]
        found.sort(key=lambda v: v.get("created_at", 0))
        return {"Items": found[:int(kwargs.get("Limit", 10))]}

    def update_item(self, Key: Dict[str, Any], ConditionExpression: str = "",
                    UpdateExpression: str = "", ExpressionAttributeValues: Optional[Dict[str, Any]] = None,
                    ReturnValues: str = "NONE", **kwargs: Any) -> Dict[str, Any]:
        """条件租约更新；status 必须为 pending 且 lease_until 缺失或已过期。"""
        key = Key.get("task_id")
        item = self.items.get(key)
        vals = ExpressionAttributeValues or {}
        now = vals.get(":now", 0)
        ok = (item is not None and item.get("status") == vals.get(":pending")
              and (not item.get("lease_until") or item["lease_until"] < now))
        if not ok:
            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException",
                                         "Message": "lease condition failed"}}, "UpdateItem")
        updated = dict(item)
        updated["status"] = vals.get(":leased")
        updated["lease_until"] = vals.get(":lu")
        updated["updated_at"] = now
        self.items[key] = updated
        return {"Attributes": dict(updated)} if ReturnValues == "ALL_NEW" else {}


class FakeResponse:
    """内存 HTTP 响应桩：提供 status/headers/read 与上下文管理器接口。"""
    def __init__(self, status: int, body: bytes = b"",
                 content_type: str = "application/json", retry_after: Optional[str] = None):
        self.status = status
        self.headers: Dict[str, str] = {"Content-Type": content_type}
        if retry_after is not None:
            self.headers["Retry-After"] = retry_after
        self._body = body

    def read(self, size: int = -1) -> bytes:
        return self._body if size < 0 else self._body[:size]

    def __enter__(self) -> "FakeResponse":
        return self

    def __exit__(self, *args: Any) -> None:
        return None


class FakeOpener:
    """按预设响应序列逐次返回 FakeResponse，并记录每次 Request 供断言。"""
    def __init__(self, responses: List[FakeResponse]):
        self.responses = list(responses)
        self.requests: List[urllib.request.Request] = []

    def __call__(self, req: urllib.request.Request, timeout: float = 0) -> FakeResponse:
        self.requests.append(req)
        if not self.responses:
            raise AssertionError("unexpected extra poll request")
        resp = self.responses.pop(0)
        if isinstance(resp, Exception):
            raise resp
        return resp
```
条件：`FakeTable` 只对 `attribute_not_exists(task_id)` 与 `#s = :pending AND (...)` 两种条件表达式建模，不替代真实 DynamoDB 的一致性或 GSI 延迟测试；`--selftest` 不打开任何套接字。
检测/噪声：本段无独立行为；所有桩只在 `--selftest` 进程内活动，不产生日志、文件、网络或 AWS API 调用。

### 13. 自检断言与 CLI 入口

本段实现 `run_selftest` 与 `main`。自检用确定性派生的合成机密覆盖配置优先级、签名/时间窗、路由、结果幂等、条件租约、204/200/503 与 6 MB 限制、客户端 204 跳过解析及平台 HTML 错误拒绝；`main` 统一捕获 `CardError` 与未预期异常并按 D02 输出 `fatal` 与退出码。

```python
# lambda_function.py 第 13/13 段：自检断言与 CLI 入口
def make_lab_event(method: str, raw_path: str, body: bytes, ts: str,
                   secret: str, token: str, *, headers: Optional[Dict[str, str]] = None,
                   b64: bool = False) -> Dict[str, Any]:
    """构造一份 Function URL payload 2.0 事件并按同一规范化串签名。"""
    signed = sign_request(method, ts, raw_path, body, secret, token)
    if headers is not None:
        signed.update(headers)
    return {
        "rawPath": raw_path,
        "requestContext": {"http": {"method": method}},
        "headers": {k.lower(): v for k, v in signed.items()},
        "body": base64.b64encode(body).decode("ascii") if b64 else body.decode("utf-8"),
        "isBase64Encoded": b64,
    }


def run_selftest(sink: Any = None) -> int:
    """纯内存自检；全部断言通过输出 selftest.ok 并返回 0，失败抛 AssertionError。

    输入 sink（日志收集器）；不导入 boto3、不联网、不读写磁盘。
    覆盖配置合并、签名/时间窗、路由、结果幂等、条件租约、204/200/503、
    6 MiB 限制与客户端 204/HTML 判定。
    """
    # 合成机密由固定种子派生，源码中不出现任何真实令牌或密钥字面量
    token = hashlib.sha256(b"cskf-lab-selftest-token").hexdigest()
    secret = hashlib.sha256(b"cskf-lab-selftest-hmac").hexdigest()
    cfg = merge_config(
        {"mode": "selftest", "channel_token": token, "hmac_secret": secret},
        {"CSKF_LOG_LEVEL": "DEBUG"},
        {"log_level": "INFO", "unknown_field": 1},
    )
    assert cfg["log_level"] == "DEBUG" and cfg["unknown_json_keys"] == 1
    emit_log("INFO", "config.loaded", 0,
             f"mode=selftest uri_prefix={cfg['uri_prefix']} tasks_table={cfg['tasks_table']} "
             f"client_timeout={cfg['client_timeout']} log_level={cfg['log_level']} "
             f"token_len={len(token)} secret_len={len(secret)}")
    table = FakeTable()
    now = int(time.time())
    table.items["0f1e2d3c4b5a6978"] = {
        "task_id": "0f1e2d3c4b5a6978", "implant_id": "a1b2c3d4e5f60718",
        "status": "pending", "created_at": now - 10, "payload": {"command": "ping"},
    }
    table.items["1a2b3c4d5e6f7081"] = {
        "task_id": "1a2b3c4d5e6f7081", "implant_id": "a1b2c3d4e5f60718",
        "status": "pending", "created_at": now - 5, "payload": {"command": "echo", "text": "lab"},
    }
    table.items["2b3c4d5e6f708192"] = {
        "task_id": "2b3c4d5e6f708192", "implant_id": "ffeeddccbbaa9988",
        "status": "pending", "created_at": now - 3, "payload": {"command": "ping"},
    }
    # 已持有有效租约的任务不应被再次租出
    table.items["3c4d5e6f708192a3"] = {
        "task_id": "3c4d5e6f708192a3", "implant_id": "a1b2c3d4e5f60718",
        "status": "leased", "lease_until": now + 60, "created_at": now - 2,
        "payload": {"command": "ping"},
    }
    lambda_env = {"TABLE_NAME": "cskf-lab-tasks", "CHANNEL_TOKEN": token,
                  "CHANNEL_SECRET": secret, "URI_PREFIX": "cskf-lab"}
    path = "/cskf-lab/poll"
    body = json_dumps({"implant_id": "a1b2c3d4e5f60718", "result": None}).encode("utf-8")
    env_cfg = merge_config({}, lambda_env, None)

    def call(body_bytes: bytes, *, ts: Optional[str] = None,
             token_override: Optional[str] = None, secret_override: Optional[str] = None,
             headers: Optional[Dict[str, str]] = None, raw_path: str = path,
             method: str = "POST", table_override: Any = table) -> Dict[str, Any]:
        cfg_local = dict(env_cfg)
        cfg_local["_table"] = table_override  # 无表时用于验证 503 + Retry-After
        ev_local = make_lab_event(method, raw_path, body_bytes, ts or str(now),
                                  secret_override or env_cfg["hmac_secret"],
                                  token_override or env_cfg["channel_token"],
                                  headers=headers)
        return handler(ev_local, None, cfg_override=cfg_local)

    # 顶层表与自检桩均不可用时，handler 返回 503 且带 Retry-After
    resp_503 = call(body, table_override=None) if _TABLE is None else None
    if resp_503 is not None:
        assert resp_503["statusCode"] == 503 and resp_503["headers"].get("Retry-After") == RETRY_AFTER_SECONDS
    # 第一、二次租到两条 pending；第三次无任务返回严格 204 空体
    r1 = call(body)
    assert (r1["statusCode"] == 200 and json.loads(r1["body"])["status"] == "ok"
            and r1["headers"]["Cache-Control"] == "no-store")
    r2 = call(body)
    assert r2["statusCode"] == 200
    r3 = call(body)
    assert r3 == {"statusCode": 204, "headers": {"Cache-Control": "no-store"}, "body": ""}
    # 认证失败、时间窗越界、错误路由、超 6 MiB 正文
    assert call(body, token_override=token[:-1] + "x")["statusCode"] == 401
    assert call(body, ts=str(now - 301))["statusCode"] == 401
    assert call(body, secret_override=secret[:-1] + "x")["statusCode"] == 401
    assert call(body, method="GET")["statusCode"] == 404
    assert call(b'{"implant_id":"a1b2c3d4e5f60718","pad":"' + b"x" * MAX_BODY_BYTES + b'"}')["statusCode"] == 413
    # 结果先写后取与幂等：两次提交相同 result 只留一条 res# 项
    res_body = json_dumps({"implant_id": "a1b2c3d4e5f60718",
                           "result": {"task_id": "0f1e2d3c4b5a6978", "rc": 0,
                                      "err": "E_OK", "data": "pong"}}).encode("utf-8")
    assert call(res_body)["statusCode"] == 204
    assert call(res_body)["statusCode"] == 204
    assert sum(1 for k in table.items if k == "res#0f1e2d3c4b5a6978") == 1
    # 客户端 204 跳过解析、平台 HTML 503 不被当任务
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        ccfg = merge_config({"mode": "poll", "channel_token": token, "hmac_secret": secret,
                             "state_file": os.path.join(tmp, "state.json")}, {}, {})
        op = FakeOpener([FakeResponse(204), FakeResponse(503, b"<html>error</html>",
                                                         content_type="text/html", retry_after="3")])
        assert poll_once(ccfg, opener=op)[0] == "empty"
        try:
            poll_once(ccfg, opener=op)
            raise AssertionError("503 must fail")
        except CardError as exc:
            assert exc.short == "E_INTERNAL" and exc.code == 2
    emit_log("INFO", "selftest.ok", 0, "self-check ok: auth, idempotency, lease, 204, 503", sink=sink)
    return EXIT_OK


def main(argv: List[str]) -> int:
    """CLI 入口；输出 D02 日志与退出码 0–4。

    输入 argv（不含程序名）；--help 只打印用法并返回 0；--selftest/--poll 按模式执行。
    CardError 按自带 code/short 输出 fatal；未预期异常归 E_INTERNAL(2)。
    """
    try:
        cli = parse_cli(argv)
        if cli.get("help"):
            print("usage: lambda_function.py --selftest | --poll [--config <path>] "
                  "[--function-url <url>] [--uri-prefix <prefix>] [--tasks-table <name>] "
                  "[--state-file <path>] [--client-timeout 45] [--polls 1]")
            return EXIT_OK
        # --selftest 自包含：不读配置、不读环境变量机密、不联网，直接跑内存桩
        if cli["mode"] == "selftest":
            return run_selftest()
        config_path = cli.get("config") or os.environ.get("CSKF_CONFIG", "./cskf.json")
        js = load_json_config(config_path, explicit=bool(cli.get("config") or os.environ.get("CSKF_CONFIG")))
        cfg = merge_config(cli, None, js)
        if cfg["unknown_json_keys"]:
            emit_log("WARN", "config.unknown", 0,
                     f"ignored {cfg['unknown_json_keys']} unknown config keys",
                     log_level=cfg["log_level"])
        emit_log("INFO", "config.loaded", 0,
                 f"mode={cli['mode']} uri_prefix={cfg['uri_prefix']} tasks_table={cfg['tasks_table']} "
                 f"client_timeout={cfg['client_timeout']} log_level={cfg['log_level']} "
                 f"token_len={len(cfg['channel_token'])} secret_len={len(cfg['hmac_secret'])}",
                 log_level=cfg["log_level"])
        return run_poll(cfg)
    except CardError as exc:
        emit_log("ERROR", "fatal", exc.code, "aborted", err=f"{exc.short}: {exc.detail}")
        return exc.code
    except Exception as exc:
        emit_log("ERROR", "fatal", EXIT_NET, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        return EXIT_NET


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--selftest` 只用标准库内存桩与临时目录，不导入 `boto3`、不联网、不读写仓库内文件；`--poll` 需可达 `<FUNCTION_URL>` 且 `<STATE_FILE>` 可写。
检测/噪声：`--selftest` 产生 `selftest.ok` 且退出 0；`--help` 只打印用法退出 0；`fatal` 日志按 D02 输出 `rc=0–4` 与 `E_*` 短码，不含令牌、签名或正文；运行期 handler 的 204/200/401/413/503 与客户端退避构成对应遥测。

## 预期行为与失败分支

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| `--help` | 打印用法，不读配置、不联网、不导入 `boto3` | 0 | `E_OK` |
| `--selftest` | 内存桩跑通配置优先级、签名/时间窗、路由、结果幂等、条件租约、204/200/413/503 与客户端 204/HTML 判定，`stdout`/`stderr` 输出 `selftest.ok` | 0 | `E_OK`（`selftest.ok`） |
| 正常空轮询 | 签名与时间窗通过 → `Query` 无 pending 或条件 `UpdateItem` 全部竞争失败 → 严格返回 204 空体与 `Cache-Control: no-store`；客户端跳过解析 | 0 | `E_OK`（`task.none`、`request.done status=204`、`poll.empty`） |
| 正常取到任务 | `UpdateItem` 条件成功写 `leased`/`lease_until` → 200 JSON 任务；客户端校验 `task_id` 后写 `<STATE_FILE>`；下轮回传 `result` | 0 | `E_OK`（`task.leased`、`request.done status=200`、`poll.task`） |
| 重复回传相同结果 | `PutItem` 命中 `attribute_not_exists(task_id)` → `ConditionalCheckFailedException` 视作成功去重，只保留一条 `res#<TASK_ID>` | 0 | `E_OK`（`result.dedup`，DEBUG） |
| 结果写入阶段 DynamoDB 异常 | 不继续租新任务，handler 返回 503 + `Retry-After: 2` + JSON `error` 信封 | 2（handler 503） | `E_INTERNAL`（`request.error`） |
| `X-Timestamp` 偏差 >300 秒或格式非法 | 不做 HMAC 计算，返回 401，不记录头原文 | 4（handler 401） | `E_AUTH`（`request.error`） |
| `X-Channel-Token` 或 `X-Signature` 不匹配 | 定值比较失败返回 401；不写令牌、签名与正文 | 4（handler 401） | `E_AUTH`（`request.error`） |
| 路径或方法不是 `POST /<URI_PREFIX>/poll` | 统一返回 404 `E_NOT_FOUND`，减少端点枚举信息 | 1（handler 404） | `E_NOT_FOUND`（`request.error`） |
| 请求体或任务响应超 6 MB | BUFFERED 上限内拒绝，返回 413 `E_FRAME` 或 503 `E_INTERNAL`（视发生在入站还是已租任务出站） | 3 或 2 | `E_FRAME` / `E_INTERNAL` |
| 平台限流或预留并发耗尽 | Function URL 在 handler 之前返回 429；客户端按 `Retry-After` 退避，连续 8 次失败退出 2 | 2 | `E_RATE_LIMIT`（`poll.backoff`、`poll.failed`、`fatal`） |
| 函数超时 30 秒或平台 5xx | 平台可能返回 502/503 HTML；客户端检查状态码与 `Content-Type`，非 JSON 一律报错退避，不把 HTML 当任务 | 2 | `E_INTERNAL`（`poll.backoff`） |
| 客户端 45 秒超时或网络断开 | `urlopen` 抛超时/连接错误，记 `E_TIMEOUT`/`E_NET` 并退避 | 2 | `E_TIMEOUT` / `E_NET` |
| 顶层 DynamoDB 资源未初始化 | `get_table` 抛 `E_INTERNAL`，handler 返回 503 + `Retry-After` | 2（handler 503） | `E_INTERNAL`（`request.error`） |
| DynamoDB 返回 403/限流/不存在/校验失败/其他 5xx | `translate_client_error` 分别归 `E_PERM`/`E_RATE_LIMIT`/`E_NOT_FOUND`/`E_VERIFY`/`E_INTERNAL`；handler 映射为 401/429/404/400/503 | 4/2/1/3/2 | 对应 `E_*`（`request.error`） |
| JSON 配置 BOM、重复键、超 1 MiB、非 UTF-8、顶层非对象 | 启动即拒绝，不合并、不发请求 | 3 | `E_JSON`（`fatal`） |
| 显式 `--config` 不存在、占位符非法、`--selftest` 与 `--poll` 同选、`client_timeout <= 30` | 参数/配置层拒绝 | 1 | `E_ARG`（`fatal`） |
| `<STATE_FILE>` 损坏或权限不足 | 读取时按 `E_JSON`/`E_PERM` 退出，不静默归零、不丢已有 `pending_result` | 3 或 4 | `E_JSON` / `E_PERM`（`fatal`） |
| Ctrl+C 中断 `--poll` | 记录 `poll.stop`，已写入状态保留，退出 0 | 0 | `E_OK`（`poll.stop`） |

## 对应检测观测

以下观测面向防守方在 AWS 测试账号采集与核对；本卡未部署真实栈、未采集事件，指标与字段名以 AWS 公开文档为准，规则名与阈值**写卡时回填**。ATT&CK 对应 `T1102.002`（Web Service: One-Way Communication，<https://attack.mitre.org/techniques/T1102/002/>；经公开云服务轮询拉取任务）与 `T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>；HTTPS 上的定期 POST/响应节拍）。

- **Lambda CloudWatch 指标与冷启动识别。** 按函数维度查看 `Invocations`、`Duration`、`Errors`、`Throttles`、`ConcurrentExecutions` 与可选的 `IteratorAge`（本卡非流触发，不适用）。固定周期轮询表现为 `Invocations` 稳定按心跳间隔增长、`Duration` 集中在 DynamoDB 两次调用耗时附近；`Errors` 上涨通常对应 `translate_client_error` 翻译后的 4xx/5xx 或顶层表未初始化；`Throttles` 非零对应 `ReservedConcurrentExecutions` 上限或账户并发上限，客户端侧表现为 429；`ConcurrentExecutions` 贴近预留并发上限时说明多个客户端或重试并发调用同一端点。冷启动由 CloudWatch Logs 中 Lambda `REPORT` 行的 `Init Duration` 字段识别（有该字段且数值较大表示本次调用发生了冷启动；温调用通常无 `Init Duration` 或其值很小），与 `Duration`、`Billed Duration`、`Max Memory Used` 及同一请求 `request.done` 的 `duration_ms` 按时间戳对齐，可区分 Init 阶段顶层 `boto3` 初始化与 handler 内 DynamoDB 调用耗时。规则名与阈值**写卡时回填**。
- **Function URL 与 WAF 访问日志。** Function URL 本身不提供与 API Gateway 完全相同的执行访问日志格式；按测试账号配置采集 Function URL/WAF 访问日志与 CloudWatch 指标时，关注状态码、路径（`/<URI_PREFIX>/poll`）、来源 IP、请求大小、响应大小与 User-Agent。204 表示无任务空轮询，200 表示下发任务，401 对应应用层 HMAC/时间窗拒绝，404 对应路径探测，413 对应超 6 MB，429/502/503 对应 WAF 限速、预留并发超限、函数超时或平台错误。计算 `204/200/401/429/5xx` 比例：稳定的 204:200 高比值符合空闲轮询；401 突增常见于时钟漂移、令牌轮换不同步或匿名扫描；429 与 5xx 并存需结合 WAF `Block` 与 `Throttles` 区分限速来源；200 比例异常升高且响应体接近 6 MB 提示批量任务下发或响应超限风险。WAF 日志另可核对 `ruleId`/`action`（如速率规则 `Block`）与 `clientIp`，但注意 NAT 或代理后来源 IP 聚合造成的误报。规则名与阈值**写卡时回填**。
- **CloudTrail 管理事件与配置漂移。** Function URL 与 IAM 的配置变更在 CloudTrail 管理事件中可见，重点关注 `lambda:CreateFunctionUrlConfig`、`lambda:UpdateFunctionUrlConfig`、`lambda:DeleteFunctionUrlConfig`、`lambda:CreateFunction`/`UpdateFunctionConfiguration`（含 `Timeout`、`MemorySize`、`Environment.Variables` 与 `ReservedConcurrentExecutions`）、`iam:CreateRole`/`PutRolePolicy`/`AttachRolePolicy`（角色是否超出 `dynamodb:GetItem`、`Query`、`UpdateItem`、`PutItem` 与日志写入）、`wafv2:CreateWebACL`/`AssociateWebACL` 与 `dynamodb:CreateTable`/`UpdateTable`/`UpdateTimeToLive`。核查 `AuthType` 是否从 `AWS_IAM` 被改为 `NONE`、`InvokeMode` 是否变化、环境变量中 `CHANNEL_SECRET`/`CHANNEL_TOKEN` 是否发生非计划更新（`NoEcho` 不隐藏 CloudTrail 参数值，需避免把敏感值固化到不可控审计存储，测试账号用合成值）。`userIdentity`、`sourceIPAddress`、`eventName` 与 `requestParameters` 组合可用于识别未授权配置变更；具体事件字段名以 CloudTrail 事件参考为准。
- **DynamoDB 数据面与表指标。** 若 Trail 启用 DynamoDB 数据事件，可见 `PutItem`（结果 `res#<TASK_ID>`）、`Query`（GSI `status-created`）与 `UpdateItem`（`pending → leased`）；未启用数据事件时改用 CloudWatch 表/GSI 指标 `ConsumedReadCapacityUnits`、`ConsumedWriteCapacityUnits`、`SuccessfulRequestLatency`、`ThrottledRequests`、`ConditionalCheckFailedRequests` 及 GSI 的 `OldestToLive`/`OnlineIndexPercentageProgress`。`ConditionalCheckFailedRequests` 在正常并发与重复结果提交时本就有基线，突增需与 `Invocations` 比值判断；`ThrottledRequests` 与函数 503 同步升高提示表容量或限流问题。TTL 后台删除不逐项产生 CloudTrail 事件，不用 TTL 删除计数推断任务完成量。
- **关联排查与误报条件。** 定期 HTTPS POST 到同一无浏览器特征端点是常见云服务轮询形态，与正常 CI Webhook、SaaS 集成和无服务器健康检查存在重叠；单凭 204 比例或固定节拍不足以定性，应叠加 `X-Timestamp`/`X-Channel-Token`/`X-Signature` 这组成员是否在允许列表、Function URL 是否为新建且 `AuthType: NONE`、角色权限是否超范围、DynamoDB GSI 查询是否只针对单个 `implant_id` 以及来源 IP/ASN 是否偏离基线。禁用或改 `AuthType: AWS_IAM` 后，应用层 401 与 200 会同时下降，平台 403 上升，属配置切换噪声。库内该卡专属检测规则映射条目与具体规则名**写卡时回填**，通道审计与停止条件见 [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)。

## 清理与回滚

- **程序与本地文件清理**：`--poll` 正常结束或 Ctrl+C 后无后台线程、无定时残留；删除临时 `cskf.json`、`<STATE_FILE>`、`stderr` 日志与 `python -m py_compile` 生成的 `__pycache__`、`sam build` 生成的 `.aws-sam/`，核对仓库只保留本卡 Markdown 与模板/源码正文，不提交状态文件、日志、编译产物、令牌或密钥。
- **撤销凭据与轮换**：测试结束立即轮换 `<CHANNEL_TOKEN>` 与 `<HMAC_SECRET>`；若由 SAM `NoEcho` 参数注入，用新的合成值执行 `sam deploy` 更新环境变量并确认旧签名的请求返回 401。若误把真实令牌写入配置、日志或状态文件，先停用该值，再按 D02 第 4.3 节清理导出副本，不把脱敏前副本归档。
- **删除云资源与恢复配置**：在隔离测试账号执行 `sam delete --stack-name <STACK_NAME> --region <CLOUD_REGION>` 删除函数、Function URL、DynamoDB 表、WAF WebACL 与关联；若只做局部回滚，可先 `aws lambda delete-function-url-config --function-name <FUNC>` 关闭匿名访问，或把 `AuthType` 改为 `AWS_IAM` 并移除 WAF `Allow: {}` 默认放行，再按需把 `ReservedConcurrentExecutions` 归零。删除前确认表内测试项已清空；若开启了 PITR 或需要保留审计证据，先导出并脱敏 CloudWatch 日志与 CloudTrail 事件，再按账号保留策略删除日志组 `/aws/lambda/cskf-lab-poll-<STACK_NAME>`。
- **复验方法**：`sam validate --lint --template-file template.yaml` 通过；`python3 lambda_function.py --selftest` 退出 0；用控制台或 `aws lambda get-function-url-config` 核对目标函数不再存在匿名 Function URL，`aws wafv2 get-web-acl-association` 无残留关联，`aws dynamodb describe-table` 对目标表返回 `ResourceNotFoundException`；检查 CloudTrail 中不再出现该测试角色或函数的新 `Invoke`/配置变更事件。
- **恢复环境设置**：清除测试 shell 中临时设置的 `CSKF_*`、`TABLE_NAME`、`CHANNEL_SECRET`、`CHANNEL_TOKEN`、`URI_PREFIX`（PowerShell `Remove-Item Env:CSKF_*` 等；Bash `unset` 对应变量），并确认测试机默认 AWS 配置、区域与共享凭据未被修改；若为观测临时延长日志留存或启用 CloudTrail/DynamoDB 数据事件，按测试前备份恢复原配置。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-124 需求行与交付约定）。
- [来源说明：AWS IAM、S3 与 CloudTrail 工程文档选集](../../../../参考资料/来源说明/AWS%20IAM、S3%20与%20CloudTrail%20工程文档选集.md)：AWS 官方文档入口、核对范围与未归档原件说明（本卡按其登记的 AWS 文档范围静态核对，未复制文档正文）。
- [控制通道审计隔离与停止条件.md](../../控制通道审计隔离与停止条件.md)、[云SaaS轮询.md](../channel/云SaaS轮询.md)、[云函数C2.md](../channel/云函数C2.md)、[S3对象与SQS队列通道.md](S3对象与SQS队列通道.md)：通道审计、隔离条件与同族对照卡（均为静态阅读，未运行其代码）。
- [来源说明：红队与对抗/C2流量与协议特征](../../../../参考资料/来源说明/红队与对抗/C2流量与协议特征.md)：轮询通道流量与协议特征来源说明，供检测观测对照。

### 官方文档与出处（取得日期 2026-12-23）

| 标题 | 发布者 | 原始地址 | 版本/核对范围 | 许可 |
| --- | --- | --- | --- | --- |
| AWS Lambda Function URL：`InvokeMode`（BUFFERED/RESPONSE_STREAM）、`AuthType`（NONE/AWS_IAM）、payload 2.0 事件与 6 MB 请求/响应上限 | Amazon Web Services | <https://docs.aws.amazon.com/lambda/latest/dg/url-configuration.html>；<https://docs.aws.amazon.com/lambda/latest/dg/urls-invocation.html> | 在线文档持续更新，核对日 2026-12-23；未取得固定提交或原件校验值 | 官方文档版权归 AWS，条款入口 <https://aws.amazon.com/terms/>；本卡仅作事实核对与出处标注，未复制正文 |
| AWS SAM：`AWS::Serverless::Function` 的 `FunctionUrlConfig`、`Timeout`、`MemorySize`、`AutoPublishAlias` 与 `ProvisionedConcurrencyConfig` | Amazon Web Services | <https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-resource-function.html> | 在线文档；SAM CLI 1.100+ 基线 | 同上 |
| AWS Lambda 预留并发、冷启动与 `REPORT` 日志 `Init Duration`、CloudWatch 指标（`Invocations`、`Duration`、`Errors`、`Throttles`、`ConcurrentExecutions`） | Amazon Web Services | <https://docs.aws.amazon.com/lambda/latest/dg/lambda-concurrency.html>；<https://docs.aws.amazon.com/lambda/latest/dg/monitoring-cloudwatchlogs.html>；<https://docs.aws.amazon.com/lambda/latest/dg/monitoring-metrics.html> | 在线文档 | 同上 |
| Amazon DynamoDB：条件表达式 `attribute_not_exists`、`UpdateItem` 条件写、GSI 最终一致、TTL 与 CloudWatch 指标 | Amazon Web Services | <https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/Expressions.ConditionExpressions.html>；<https://docs.aws.amazon.com/amazondynamodb/latest/APIReference/API_UpdateItem.html>；<https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/TTL.html> | 在线文档 | 同上 |
| AWS WAF：Function URL 关联与基于速率的规则（`RateBasedStatement`） | Amazon Web Services | <https://docs.aws.amazon.com/waf/latest/developerguide/lambda-function-url.html>；<https://docs.aws.amazon.com/waf/latest/developerguide/waf-rule-statement-type-rate-based.html> | 在线文档 | 同上 |
| AWS CloudTrail：Lambda 与 IAM 管理事件参考 | Amazon Web Services | <https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference.html> | 在线文档 | 同上 |
| boto3 1.34+ 与 botocore（AWS SDK for Python） | Amazon Web Services | <https://boto3.amazonaws.com/v1/documentation/api/latest/index.html>；<https://pypi.org/project/boto3/> | 基线 1.34+；Lambda Python 3.12 运行时内置；`--selftest` 不依赖 | Apache-2.0（以实际发行包为准） |
| Python 3.12 标准库文档（`hmac`、`hashlib`、`json`、`urllib.request`、`argparse`、`os`） | Python Software Foundation | <https://docs.python.org/3/library/> | 3.12；写卡时按 3.12 语义核对 | PSF License |
| RFC 9110（HTTP Semantics）、RFC 6585（429 Too Many Requests）、RFC 8259（JSON） | IETF | <https://www.rfc-editor.org/rfc/rfc9110>；<https://www.rfc-editor.org/rfc/rfc6585>；<https://www.rfc-editor.org/rfc/rfc8259> | STD 97 / 2012-04 / STD 90 | IETF Trust 文档许可（编号与状态码仅作出处标注） |
| MITRE ATT&CK：T1102.002 Web Service: One-Way Communication；T1071.001 Application Layer Protocol: Web Protocols | The MITRE Corporation | <https://attack.mitre.org/techniques/T1102/002/>；<https://attack.mitre.org/techniques/T1071/001/> | 页面版本以官方站点为准 | CC BY-SA 4.0（编号与名称仅作出处标注） |

### 许可与证据状态

本文与所附 Python/SAM 源码为项目原创内容，采用 MIT 许可（项目补写）。文中引用的 AWS 产品、API、 CloudWatch 指标、CloudTrail 事件与 SAM 属性名称，以及 MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；AWS 官方文档正文未并入本卡，不构成再授权。文中不包含真实 AWS 账号 ID、AccessKey、SecretAccessKey、`<CHANNEL_TOKEN>`、`<HMAC_SECRET>`、真实 Function URL 或公网地址；示例代码中的时间戳、任务 ID、会话 ID 与日志均为虚构或合成测试值。

证据状态为 **文档核对**：按 AWS Lambda/Function URL/DynamoDB/WAF/CloudWatch/CloudTrail 公开 API 语义、库内来源说明、D02 约定与 Python 3.12 文档静态编写；未部署 SAM 栈、未连接 AWS 测试账号、未采集 CloudWatch/WAF/CloudTrail 实机事件，也未在真实 AWS 环境执行 `--poll`。`--selftest` 与 `校验：` 的预期结果由代码逻辑给出，读者在隔离环境执行后可按「预期行为与失败分支」核对。

取得日期：2026-12-23。
