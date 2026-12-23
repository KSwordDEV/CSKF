# AWS API Gateway/Lambda 重定向器（SAM 或 CloudFormation YAML）（R-C2X-101）
语言/运行时：YAML（AWS SAM / CloudFormation）+ Python 3.12（Lambda 标准库；离线自检 Python 3.12） ｜ 平台与架构：AWS Lambda x86_64/arm64、API Gateway HTTP API v2（载荷格式 2.0；离线自检在 127.0.0.1 回环） ｜ 依赖与版本：AWS SAM CLI 1.100+（含 `cfn-lint`）、Python 3.12；`handler.py` 与 `selftest.py` 仅用 Python 标准库，无 pip 依赖 ｜ 前提与权限：AWS 自有测试账号与 SAM CLI 测试凭证；Lambda 执行角色仅 `AWSLambdaBasicExecutionRole`（CloudWatch Logs 写权限）；放 VPC 时须另配 NAT/出网到 `<C2_ORIGIN_HOST>`；仅授权隔离靶场 ｜ 动作：`AWS::Serverless::HttpApi` 以 `Path: /{proxy+}`、`Method: ANY` 触发 `AWS::Serverless::Function`（`Timeout: 15`、`MemorySize: 256`）；handler 读 `rawPath`、`rawQueryString`、`requestContext.http.sourceIp`、小写 headers 与 `isBase64Encoded`，校验方法、`<URI_PREFIX>`、UA 含 `<UA_TOKEN>`、`X-Channel-Token` 与 `<CHANNEL_TOKEN>` 常量时间比较；失败回 404 诱饵 HTML 加 `Cache-Control: no-store`；通过后用 `http.client.HTTPSConnection(<C2_ORIGIN_HOST>, <C2_PORT>, timeout=10)` 转发白名单头与请求体，响应超 4 MiB 拒绝、上游超时回 502；HTTP API 访问日志只记 6 个指定字段；`sam validate --lint` 与 `sam build` 校验 ｜ 占位符：`<C2_ORIGIN_HOST>`、`<C2_PORT>`、`<URI_PREFIX>`、`<UA_TOKEN>`、`<CHANNEL_TOKEN>`、`<DECOY_HTML>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` ｜ 证据状态：文档核对

## 用途与边界

本卡对应交接需求 R-C2X-101，用于在隔离靶场与自有 AWS 测试账号中读懂、部署并观测一个无服务器 HTTP 重定向器：API Gateway HTTP API 把所有路径/方法交给 Python 3.12 Lambda，Lambda 只在方法、路径前缀、UA 片段与 `X-Channel-Token` 四项同时满足时，才用 `http.client.HTTPSConnection` 向自有回源 `<C2_ORIGIN_HOST>:<C2_PORT>` 转发；其余请求与配置故障统一返回同一份 404 诱饵 HTML，不回源、不泄漏拒绝原因。用途是让防守方与学习者验证无服务器重定向器的过滤链、回源形态、访问日志/CloudWatch 口径与配置变更审计，而不是公网生产代理或独立认证机制。

卡内三份文件按段序拼合：`template.yaml`（SAM 模板，含 `AWS::Serverless::HttpApi`、`AWS::Serverless::Function`、访问日志与最小权限角色）、`handler.py`（Lambda 入口与四层配置、过滤、转发、脱敏日志）和 `selftest.py`（Python 3.12 离线自检，复用 D02 配置/日志/退出码，只在 `127.0.0.1` 随机端口启动回环源站，不调用 AWS API、不访问外部网络）。业务信封与端点契约见 [协议与帧格式约定](../协议与帧格式约定.md)（D03）与 [server/API契约](../server/API契约.md)（D04）；同目录 nginx/iptables、Cloudflare Worker 与 Caddy 对照见 [nginx与iptables规则](../redirector/nginx与iptables规则.md)、[Worker重定向与诱饵回退](Worker重定向与诱饵回退.md) 与 [Caddy过滤与诱饵站](Caddy过滤与诱饵站.md)。

边界：只用自有测试账号、自有回源与回环测试地址；不写真实域名、公网 IP、密钥、令牌或第三方服务地址；`<UA_TOKEN>` 与 `<CHANNEL_TOKEN>` 只是可伪造的过滤条件，回源侧必须另行校验身份并限制来源；诱饵 HTML 只放静态内容，不加载外部脚本或统计像素。部署产生的 `.aws-sam/`、`samconfig.toml`、临时 `cskf.json`、打包目录与日志不提交入库。

配置注入、JSON Lines 日志与退出码按 [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）；卡头、代码单元与收尾四节按 [数据契约](../../../../../项目文档/数据契约.md)「代码卡」；写法按 [写作规范](../../../../../项目文档/写作规范.md)。检测观测见 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md) 与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)。

证据状态：**文档核对**。模板语法按 SAM/CloudFormation 公开文档与需求行静态核对，`handler.py` 与 `selftest.py` 按 Python 3.12 标准库语义静态核对；**未在 AWS 测试账号部署、未执行 `sam validate --lint`/`sam build`、未采集真实 API Gateway 访问日志或 CloudTrail 事件**，因此不写成 `靶场实测`。离线自检仅覆盖回环模型，不能替代真实 HTTP API 集成、VPC 出网与 IAM 权限验证。

### 调用链关键约定与易错点

1. **SAM 资源与超时/响应上限**。模板用 `Transform: AWS::Serverless-2016-10-31` 定义 `AWS::Serverless::HttpApi` 与 `AWS::Serverless::Function`；`Events` 以 `Type: HttpApi` 接 `Path: /{proxy+}`、`Method: ANY`，`Timeout: 15`、`MemorySize: 256`。HTTP API 与 Lambda 的**同步集成**存在约 30 秒网关上限与约 6 MB 响应体上限，而本卡把 `Timeout` 设为 15 秒、回源读取上限设为 4 MiB、回源连接超时设为 10 秒，均低于平台硬上限，避免由平台先返回 504/502 而丢失自己的日志与错误分类。`Timeout: 15` 与 `timeout=10` 叠加留出配置加载与日志写出余量。
2. **载荷格式 2.0 字段口径**。HTTP API 默认向 Lambda 传载荷格式 2.0：路径在 `rawPath`（不含查询串）、查询串在 `rawQueryString`、客户端来源在 `requestContext.http.sourceIp`、请求头在 `headers` 且键名已由 API Gateway 规范化为小写；`isBase64Encoded` 为 `true` 时 `body` 是 Base64 文本，需 `base64.b64decode(..., validate=True)` 后再转发，否则按 UTF-8 编码为字节。请求体超过 4 MiB 时直接回诱饵 404，不在 Lambda 内存中无限缓冲；响应 `body` 亦可 Base64 编码，由 `isBase64Encoded` 声明。
3. **四级过滤与常量时间比较**。`handle_event` 依次检查方法（仅 `GET`/`POST`）、`rawPath.startswith(<URI_PREFIX>)`、UA 含 `<UA_TOKEN>`（区分大小写）、`X-Channel-Token` 与 `<CHANNEL_TOKEN>` 的 `hmac.compare_digest` 常量时间比较。比较前先校验长度与字符集，避免 `compare_digest` 对非 ASCII 抛 `TypeError`；失败即停，不读请求体、不建立上游连接。所有拒绝原因只进内部日志 `reason` 字段，对外响应完全相同，防止探测者按响应差异枚举过滤条件。
4. **路径边界与请求头注入防护**。转发目标为 `rawPath` 加 `?` 与 `rawQueryString`，回源主机固定来自配置，因此不会成为开放代理；但仍需拒绝控制字符、反斜杠、连续 `//` 开头与 `..` 路径段，防止把 CRLF 注入 `http.client` 的请求行或让上游路由出现歧义。`<URI_PREFIX>` 建议以 `/` 结尾，否则 `startsWith("/api/v1")` 会同时放行 `/api/v10/...`。
5. **回源连接与白名单头**。`open_connection` 返回 `http.client.HTTPSConnection(<C2_ORIGIN_HOST>, <C2_PORT>, timeout=10)`，使用系统默认 TLS 校验（不关闭证书验证），不为省事设置 `check_hostname=False`；只复制请求头白名单 `content-type`、`accept`、`accept-language`、`content-language`、`user-agent`、`cache-control`，`Host`/`Content-Length`/逐跳头/`Cookie`/`Authorization`/客户端伪造的 `X-Channel-Token` 均不复制。回源不做自动重试，防止重复提交 `POST` 任务结果；`selftest.py` 仅把 `open_connection` 临时替换为回环 `HTTPConnection`，`handler.py` 生产路径保持 `HTTPSConnection`。
6. **4 MiB 响应上限、超时与 502**。上游响应按 64 KiB 分块读取，累计超过 4 MiB 即关闭连接并回 502（不向下游发送被截断的半个 JSON 帧）；`socket.timeout`/`TimeoutError` 回 502 并记 `E_TIMEOUT`，其他连接/SSL/HTTP 协议异常回 502 并记 `E_NET`。502 响应体为静态短 JSON、带 `Cache-Control: no-store`，与 404 诱饵区分，便于计算“404 诱饵占比”而不把上游故障算进探测流量。
7. **访问日志与 CloudWatch 脱敏**。HTTP API 的 `AccessLogSettings.Format` 只记录 `$context.requestId`、`$context.httpMethod`、`$context.path`、`$context.status`、`$context.responseLength`、`$context.identity.sourceIp` 六项，JSON 中状态与长度写成字符串以避免空值破坏 JSONL；不记录 `User-Agent`、`X-Channel-Token`、查询串或请求体。Lambda 侧 `stderr` 按 D02 第 4 节输出 JSON Lines（`component: "apigw_lambda"`），事件名 `config.invalid`、`request.decoy`、`request.forward`、`upstream.timeout`、`upstream.oversize`、`upstream.error`、`fatal`；不打印令牌、Cookie、查询串、请求体或异常堆栈。CloudWatch `REPORT` 行另提供 `Duration`/`Billed Duration`/`Memory Size`/`Max Memory Used`/`Init Duration`（冷启动），用于关联超时与冷启动噪声。
8. **权限、VPC 出网与 secret 注入**。Lambda 角色只挂 `AWSLambdaBasicExecutionRole`；Secrets 在 SAM 中可用 `NoEcho: true` 参数或 Secrets Manager 动态引用 `{{resolve:secretsmanager:...}}` 注入 `CSKF_UA_TOKEN`/`CSKF_CHANNEL_TOKEN` 环境变量。`NoEcho` 只遮蔽控制台输出，不等同于密钥库，生产应改用 Secrets Manager 并按最小权限授权。Lambda 放入 VPC 后默认无公网出口，必须配置 NAT Gateway 或 VPC Endpoint 才能连到 `<C2_ORIGIN_HOST>`，否则所有放行请求都会因连接超时回 502；HTTP API 公共阶段不能直接用 VPC 私有集成替代这一段。
9. **限流、并发与成本噪声**。`DefaultRouteSettings` 给出测试用 `ThrottlingRateLimit`/`ThrottlingBurstLimit`，超限由 API Gateway 直接回 429（不进入 Lambda）；高频探测主要放大 Lambda 调用、日志写入与计费。冷启动、并发扩缩与回源超时都会改变 `REPORT` 的 `Duration`/`Init Duration`，检测时应与 404 诱饵占比、同一 `sourceIp` 频率联合判读，而非只看单次延迟。
10. **离线自检边界**。`selftest.py` 在 `127.0.0.1` 随机端口启动回环测试源站，构造 API Gateway 载荷格式 2.0 事件直接调用 `handler.handle_event`，覆盖拒绝分支、白名单头、Base64 请求体、4 MiB 超限、超时、上游 500 与配置加载；它不调用 AWS API、不解析 `template.yaml`，因此 SAM 模板仍须由 `sam validate --lint` 与 `sam build` 单独校验。

## 配置、占位符与日志

占位符按 D02 第 2 节与 R-C2X-101 需求行，只列本卡用到的项：`D02` 的 `<C2_PORT>`（2.2）、`<CONFIG_FILE>` 与 `<LOG_LEVEL>`（2.4）；`<C2_ORIGIN_HOST>`、`<URI_PREFIX>`、`<UA_TOKEN>`、`<CHANNEL_TOKEN>`、`<DECOY_HTML>` 为本卡按需求行声明（跨卡复用前应先登记到 D02 第 2 节并同步 D18 术语表）。SAM 模板 `Parameters` 与 Lambda `Environment.Variables` 使用 `CSKF_*` 环境变量注入；`selftest.py` 支持完整四层优先级（命令行 > `CSKF_*` > JSON > 默认值），`handler.py` 在 Lambda 中无命令行层，按 `CSKF_*` > JSON（可选随包 `cskf.json`）> 模块默认值合并，两枚 token 无默认值、必填。

| 占位符 | 类型与默认值 | JSON 字段 / 环境变量 / 命令行 / SAM 参数 | 本卡用途与约束 |
| --- | --- | --- | --- |
| `<C2_ORIGIN_HOST>`（本卡新增） | host，默认 `127.0.0.1`（仅回环自检）；1–253 字符，小写域名或 IPv4/IPv6，不含 scheme、端口与路径 | `c2_origin_host` / `CSKF_C2_ORIGIN_HOST` / `--c2-origin-host` / `C2OriginHost` | `HTTPSConnection` 的目标主机；真实部署须填自有 HTTPS 回源，自检用回环地址覆盖 |
| `<C2_PORT>`（D02 2.2） | uint16，默认 `8443`；1–65535 | `c2_port` / `CSKF_C2_PORT` / `--c2-port` / `C2Port` | `HTTPSConnection` 的目标端口；须与回源 TLS 监听端口一致 |
| `<URI_PREFIX>`（本卡新增） | string，默认 `/api/v1`；以 `/` 开头，仅 `[A-Za-z0-9._~/-]`，1–256 字符，不含 `?`/`#`/空格/`//` | `uri_prefix` / `CSKF_URI_PREFIX` / `--uri-prefix` / `UriPrefix` | `rawPath.startswith()` 的路径前缀；建议以 `/` 结尾，转发时不剥离 |
| `<UA_TOKEN>`（本卡新增，secret） | secret，无默认值（必填）；16–256 字符，仅 `[A-Za-z0-9._~-]` | `ua_token`（留空表示不在文件提供）/ `CSKF_UA_TOKEN` / 不设命令行 / `UAToken`（`NoEcho: true`） | 请求头 `User-Agent` 必须包含此片段；不入源码、日志与提交记录 |
| `<CHANNEL_TOKEN>`（本卡新增，secret） | secret，无默认值（必填）；16–256 字符，仅 `[A-Za-z0-9._~-]` | `channel_token`（留空表示不在文件提供）/ `CSKF_CHANNEL_TOKEN` / 不设命令行 / `ChannelToken`（`NoEcho: true`） | 请求头 `X-Channel-Token` 须与它常量时间相等；仅在本层校验，不转发给回源 |
| `<DECOY_HTML>`（本卡新增） | string，默认小型静态 404 HTML；UTF-8 1–65536 字节 | `decoy_html` / `CSKF_DECOY_HTML` / `--decoy-html` / `DecoyHtml` | 所有拒绝与配置闭锁共用的 404 页面正文；静态、无外部资源 |
| `<CONFIG_FILE>`（D02 2.4） | path，默认 `./cskf.json`；`--config` > `CSKF_CONFIG` > 默认；显式指定但不存在退出 1 | —（入口，不在 JSON 内）/ `CSKF_CONFIG` / `--config` / — | 仅离线自检的四层配置入口；≤1 MiB、UTF-8 无 BOM、顶层对象 |
| `<LOG_LEVEL>`（D02 2.4） | enum，默认 `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` / `CSKF_LOG_LEVEL` / `--log-level` / `LogLevel` | `handler.py` 与 `selftest.py` 的 `stderr` JSON Lines 过滤阈值 |

`selftest.py` 自有选项：`--selftest`（默认模式，离线回环自检）、`--help`，以及非敏感字段覆盖 `--config`、`--c2-origin-host`、`--c2-port`、`--uri-prefix`、`--decoy-html`、`--log-level`。合并顺序：命令行 > `CSKF_*` 环境变量（空串视为未设置）> JSON 字段 > 默认值；两枚 token 不设命令行参数，避免出现在进程列表，用 `CSKF_UA_TOKEN`/`CSKF_CHANNEL_TOKEN` 或不入库的临时 JSON 注入。错误分类：未知参数、缺值、字段校验不合法、显式配置不存在退出 1（`E_ARG`）；JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象、超 1 MiB 或字段类型不符退出 3（`E_JSON`/`E_VERIFY`）；配置读取权限被拒退出 4（`E_PERM`）；未预期异常或回环监听失败退出 2（`E_INTERNAL`）；自检断言失败退出 3（`E_VERIFY`）。

隔离靶场 `cskf.json` 示例（只含本卡字段；合法 JSON，可用 `jq -e . cskf.json` 校验；两枚 token 留空表示不在文件提供，运行时用 `CSKF_UA_TOKEN`/`CSKF_CHANNEL_TOKEN` 注入测试值；不含真实令牌、凭据与主机信息）：

```json
{
  "c2_origin_host": "127.0.0.1",
  "c2_port": 8443,
  "uri_prefix": "/api/v1",
  "ua_token": "",
  "channel_token": "",
  "decoy_html": "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Not Found</title></head><body><h1>Not Found</h1></body></html>",
  "log_level": "INFO"
}
```
条件：仅在隔离靶场临时目录使用，测试后删除，不提交入库；`c2_origin_host` 默认只指向回环，真实部署在 SAM 参数中改为自有 HTTPS 回源；默认配置不存在时跳过 JSON 层并记 WARN；JSON 块按 RFC 8259 不支持注释与尾随逗号。
检测/噪声：读取配置只访问本机文件，不产生 API Gateway 请求、Lambda 调用或回源流量；`config.loaded` 只记主机、端口、前缀、日志级别、是否加载 JSON 与两枚 token 是否设置，不打印 token 值。

`handler.py` 的 `stderr` 输出按 D02 第 4 节固定字段（含 `component: "apigw_lambda"`、`session_id: ""`、`task_id: ""`），可选 `err`、`remote_addr`、`bytes`、`duration_ms`；`remote_addr` 记 API Gateway 传入的 `requestContext.http.sourceIp`（可含端口时截断到 64 字符），`bytes` 记请求体或响应体字节数，不新增扩展字段。`selftest.py` 的 `component` 固定为 `apigwcheck`，事件为 `config.loaded`、`config.default_missing`、`config.unknown_field`、`selftest.begin`、`origin.listen`、`selftest.ok`、`fatal`。API Gateway 访问日志是另一条独立通道，只含模板指定的 6 个字段，详见「对应检测观测」。

一条虚构的成功流程日志示例（时间戳、端口与请求 ID 为示意值，不是实测输出）：

```jsonl
{"ts":"2026-12-23T08:00:00.120Z","level":"INFO","component":"apigwcheck","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"config loaded: c2_origin_host=127.0.0.1 c2_port=8443 uri_prefix=/api/v1 log_level=INFO json_loaded=true ua_token_set=true channel_token_set=true"}
{"ts":"2026-12-23T08:00:00.125Z","level":"INFO","component":"apigwcheck","event":"selftest.begin","session_id":"","task_id":"","rc":0,"msg":"offline apigw/lambda redirector self-check begin"}
{"ts":"2026-12-23T08:00:00.130Z","level":"INFO","component":"apigw_lambda","event":"request.decoy","session_id":"","task_id":"","rc":0,"msg":"request rejected: ua","remote_addr":"127.0.0.1","duration_ms":1}
{"ts":"2026-12-23T08:00:00.140Z","level":"INFO","component":"apigw_lambda","event":"request.forward","session_id":"","task_id":"","rc":0,"msg":"request forwarded to origin","remote_addr":"127.0.0.1","bytes":128,"duration_ms":6}
{"ts":"2026-12-23T08:00:00.900Z","level":"INFO","component":"apigwcheck","event":"selftest.ok","session_id":"","task_id":"","rc":0,"msg":"offline apigw/lambda self-check passed (loopback only, no AWS)"}
```
条件：仅在已授权隔离靶场运行自检时查看；`stderr` 重定向到仅当前用户可读写文件，用完删除，不提交入库；每行一个完整 JSON 对象，可用 `jq -c .` 校验；`--log-level DEBUG` 才会出现 DEBUG 级日志；`apigw_lambda` 行来自 `handler.py` 自产记录，不等同于 API Gateway 访问日志或 CloudWatch `REPORT`。
检测/噪声：日志为程序自产记录而非系统遥测；`msg`、`err` 与可选字段不含查询串、请求头、Cookie、UA 原文、两枚 token、请求体或异常堆栈；真实部署的检测以 API Gateway 访问日志、CloudWatch `REPORT` 与 CloudTrail 为主。

| 退出码 | 短码 | 触发场景（`selftest.py` 与校验命令；Lambda 运行时无进程退出码） |
| --- | --- | --- |
| 0 | `E_OK` | `--help`；`--selftest` 全部回环场景与配置检查通过并输出 `self-check ok`；`python -m py_compile` 通过；`sam validate --lint` 与 `sam build` 成功 |
| 1 | `E_ARG` | 未知参数、缺值或空值；配置字段格式不合法（主机大写/非法、端口越界、前缀无 `/` 或含 `//`、token 长度或字符集不符、`decoy_html` 为空或超 64 KiB、`log_level` 非枚举、必填 token 缺失）；显式 `--config`/`CSKF_CONFIG` 不存在或指向目录 |
| 2 | `E_INTERNAL` | `main` 兜底未预期异常；回环源站监听失败；`handler.py` 的回源网络异常在 `handle_event` 内转为 HTTP 502 并由日志观测，不使自检进程非零退出（除非断言失败归 3） |
| 3 | `E_JSON` / `E_VERIFY` | 配置 JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象、超 1 MiB（`E_JSON`）；JSON 字段类型不是字符串、自检断言失败（`E_VERIFY`） |
| 4 | `E_PERM` | 配置文件存在但读取权限被拒；本卡未使用 `E_AUTH` |

构建：`sam build --template-file template.yaml`（AWS SAM CLI 1.100+；先替换 `<...>` 占位符或填入自有测试参数，构建仅整理部署包到 `.aws-sam/build/`、不部署，`handler.py` 无第三方依赖；构建产物不提交）。

校验：`sam validate --lint --template-file template.yaml && python -m py_compile handler.py selftest.py && python selftest.py --selftest`（`sam validate --lint` 校验 SAM 模板语法与 cfn-lint 规则；Python 3.12 下先注入测试 `CSKF_UA_TOKEN`/`CSKF_CHANNEL_TOKEN` 再运行自检，仅 `127.0.0.1` 回环，期望 `stdout` 末行 `self-check ok`、退出码 0，`stderr` 为可用 `jq -c .` 校验的 JSON Lines）。

## 代码单元

源码按职责分为 13 段：`template.yaml` 2 段、`handler.py` 6 段、`selftest.py` 5 段；各段按文件名与段序拼合（去掉每块首行的段标注注释）即得三个同目录文件。下方每个小节依次给出解析、代码块与紧邻的 `条件：`、`检测/噪声：` 两行。

### 1. SAM 模板头、参数与 HTTP API 访问日志

本段给出 `template.yaml` 的第 1/2 段：`Transform` 声明 SAM 版本，参数区承接 `<C2_ORIGIN_HOST>`、`<C2_PORT>`、`<URI_PREFIX>`、`<UA_TOKEN>`、`<CHANNEL_TOKEN>`、`<DECOY_HTML>`（两枚 token 用 `NoEcho: true`），并定义仅保留 7 天日志的 `AWS::Logs::LogGroup` 与 `AWS::Serverless::HttpApi`。`AccessLogSettings.Format` 严格只输出需求行的 6 个字段，限流参数把探测噪声控制在测试配额内。

```yaml
# template.yaml 第 1/2 段：SAM 头、参数、日志组与 AWS::Serverless::HttpApi
# 仅用于自有 AWS 测试账号与隔离靶场；不要把真实令牌、密钥填入 Default 或提交入库。
# 部署前将 CSKF_UA_TOKEN / CSKF_CHANNEL_TOKEN 对应的参数值用 NoEcho 参数或 Secrets Manager 动态引用注入。
AWSTemplateFormatVersion: '2010-09-09'
Transform: AWS::Serverless-2016-10-31
Description: 'R-C2X-101 lab HTTP API/Lambda redirector (isolated test account only)'

Parameters:
  C2OriginHost:
    Type: String
    Default: '127.0.0.1'          # <C2_ORIGIN_HOST> 注入点；真实部署须填自有 HTTPS 回源主机
    AllowedPattern: '^[a-z0-9][a-z0-9.-]{0,252}$'
    Description: 'Upstream origin host, lab loopback default only'
  C2Port:
    Type: Number
    Default: 8443                 # <C2_PORT> 注入点；与回源 TLS 监听端口一致
    MinValue: 1
    MaxValue: 65535
    Description: 'Upstream origin TLS port'
  UriPrefix:
    Type: String
    Default: '/api/v1'            # <URI_PREFIX> 注入点；建议以 / 结尾避免兄弟前缀误放行
    AllowedPattern: '^/[A-Za-z0-9._~/-]{0,255}$'
    Description: 'Allowed rawPath prefix, not stripped on forwarding'
  UAToken:
    Type: String
    NoEcho: true                  # <UA_TOKEN>；NoEcho 只遮蔽输出，不等于密钥库
    Description: 'Substring required in User-Agent (16..256 chars)'
  ChannelToken:
    Type: String
    NoEcho: true                  # <CHANNEL_TOKEN>；仅本层常量时间校验，不转发给回源
    Description: 'Exact value required in X-Channel-Token (16..256 chars)'
  DecoyHtml:
    Type: String
    Default: '<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Not Found</title></head><body><h1>Not Found</h1></body></html>'
    Description: '<DECOY_HTML> static 404 body, 1..65536 UTF-8 bytes, no external assets'
  LogLevel:
    Type: String
    Default: 'INFO'               # <LOG_LEVEL>；DEBUG/INFO/WARN/ERROR
    AllowedValues: ['DEBUG', 'INFO', 'WARN', 'ERROR']
    Description: 'Lambda stderr JSON Lines threshold'

Resources:
  ApiAccessLogGroup:
    Type: AWS::Logs::LogGroup
    Properties:
      # 不固定 LogGroupName，避免同一测试账号重复部署时名称冲突
      RetentionInDays: 7          # 测试期短保留，降低日志留存与成本

  RedirectorHttpApi:
    Type: AWS::Serverless::HttpApi
    Properties:
      StageName: '$default'       # HTTP API 默认阶段，路径直接落在根域下
      DefaultRouteSettings:
        # 测试用限流：超限由 API Gateway 直接回 429，不进入 Lambda
        ThrottlingBurstLimit: 100
        ThrottlingRateLimit: 50
      AccessLogSettings:
        DestinationArn: !GetAtt ApiAccessLogGroup.Arn
        # 只记录需求行指定的 6 个字段；status 与 responseLength 写成字符串避免空值破坏 JSONL
        Format: '{"requestId":"$context.requestId","httpMethod":"$context.httpMethod","path":"$context.path","status":"$context.status","responseLength":"$context.responseLength","sourceIp":"$context.identity.sourceIp"}'
```
条件：见卡头前提；本段另需 AWS SAM CLI 1.100+ 与测试账号，真实部署前把 `C2OriginHost`/`C2Port` 改为自有 HTTPS 回源并用安全方式注入两枚 token；`$default` 阶段若已存在同名测试栈需先删除旧栈。
检测/噪声：`sam validate --lint` 与 `sam build` 只在本机解析模板，不产生 AWS 资源；部署后 CloudTrail 记录 `APIGateway.CreateApi`/`CreateStage` 与 `Logs.CreateLogGroup`，访问日志字段由本段的 `Format` 决定，不含 UA、token、查询串与请求体。

### 2. SAM Lambda 函数、事件映射与最小权限

本段给出 `template.yaml` 的第 2/2 段：`AWS::Serverless::Function` 设 `Runtime: python3.12`、`Timeout: 15`、`MemorySize: 256`，只挂 `AWSLambdaBasicExecutionRole`；`Environment.Variables` 把参数映射为 `CSKF_*` 供 `handler.py` 按 D02 优先级读取；`Events` 以 `Type: HttpApi` 接 `/{proxy+}` 的 `ANY` 方法；`VpcConfig` 以注释给出放 VPC 时的出网前提，`Outputs` 只输出 API 端点。

```yaml
  RedirectorFunction:
    Type: AWS::Serverless::Function
    Properties:
      CodeUri: .                  # 同目录的 handler.py 随部署包上传（不含 .aws-sam 与本地日志）
      Handler: handler.lambda_handler
      Runtime: python3.12         # Lambda Python 3.12；仅标准库，无需 Dependencies 层
      Architectures: [x86_64]     # 需要 arm64 时改为 [arm64] 并在同架构下重新自检
      Timeout: 15                 # 小于 HTTP API 同步集成约 30 秒网关上限
      MemorySize: 256             # 满足 4 MiB 请求/响应缓冲与标准库开销
      Policies:
        - AWSLambdaBasicExecutionRole   # 仅 CloudWatch Logs 写权限，不赋予 S3/DynamoDB/Secrets 读取
      Environment:
        Variables:
          CSKF_C2_ORIGIN_HOST: !Ref C2OriginHost
          CSKF_C2_PORT: !Ref C2Port
          CSKF_URI_PREFIX: !Ref UriPrefix
          CSKF_DECOY_HTML: !Ref DecoyHtml
          CSKF_LOG_LEVEL: !Ref LogLevel
          # 生产改用 Secrets Manager 动态引用，如 '{{resolve:secretsmanager:cskf-lab-token:SecretString:ua_token}}'
          CSKF_UA_TOKEN: !Ref UAToken
          CSKF_CHANNEL_TOKEN: !Ref ChannelToken
      # 放 VPC 时取消下面注释并传入自有 SubnetIds/SecurityGroupIds；
      # Lambda 在 VPC 内默认无公网出口，须另配 NAT Gateway 或 VPC Endpoint 到 <C2_ORIGIN_HOST>。
      # VpcConfig:
      #   SubnetIds: ['自有私有子网 ID A', '自有私有子网 ID B']
      #   SecurityGroupIds: ['自有安全组 ID']
      Events:
        ProxyAny:
          Type: HttpApi           # HTTP API v2 载荷格式 2.0 触发 Lambda
          Properties:
            ApiId: !Ref RedirectorHttpApi
            Path: '/{proxy+}'     # 贪婪代理路径；单段根路径 / 是否命中须在靶场核对
            Method: ANY           # 由 handler.py 再收紧为仅 GET/POST

Outputs:
  RedirectorApiEndpoint:
    Description: 'API Gateway HTTP API endpoint (test account only)'
    Value: !Sub 'https://${RedirectorHttpApi}.execute-api.${AWS::Region}.amazonaws.com'
```
条件：见卡头前提；`CodeUri: .` 目录内需有 `handler.py` 且不含 `cskf.json`、日志或 `.aws-sam/`；放 VPC 时须先验证 NAT/出网可到达 `<C2_ORIGIN_HOST>:<C2_PORT>`，否则放行请求全部回 502。
检测/噪声：`sam build` 生成 `.aws-sam/build/` 本地打包目录；部署后 CloudTrail 记录 `Lambda.CreateFunction`/`UpdateFunctionConfiguration`/`APIGateway.CreateIntegration`，`GET /2015-03-31/functions/<name>/configuration` 可见环境变量键名（NoEcho 参数值以密文形式管理）；CloudWatch `REPORT` 行给出 `Duration`/`Init Duration`/`Max Memory Used`，用于观察超时与冷启动。

### 3. handler 文件头、常量、受控错误与 JSON Lines 日志

本段是 `handler.py` 的第 1/6 段：声明 Python 3.12 标准库依赖、隔离靶场默认值、请求/响应头白名单与上限常量，定义 `ConfigError`/`UpstreamError` 受控异常，并实现 `utc_now` 与 `emit_log`。日志按 D02 第 4 节写单行 JSON 到 `stderr`，固定 `component: "apigw_lambda"`，不打印令牌、查询串、请求体或异常堆栈；写日志失败不改变请求结果。

```python
# handler.py 第 1/6 段：文件头、常量、受控错误与 D02 JSON Lines 日志
"""AWS API Gateway/Lambda 重定向器（R-C2X-101，仅自有测试账号与隔离靶场）。

输入：API Gateway HTTP API v2 载荷格式 2.0 事件与 CSKF_* 环境变量；
输出：HTTP API 响应字典（放行回源响应、404 诱饵 HTML 或 502 错误），
      stderr 上 D02 JSON Lines 日志；无进程退出码，失败分类见 E_* 短码。
"""
import base64
import binascii
import hmac
import http.client
import json
import os
import re
import socket
import ssl
import sys
import time
from datetime import datetime, timezone
from typing import Any

# 组件短名与日志级别阈值；_LOG_THRESHOLD 由配置加载阶段设置
COMPONENT = "apigw_lambda"
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_THRESHOLD = 1

# 上限与超时：均低于 HTTP API 同步集成约 30 秒 / 约 6 MB 的平台硬上限
MAX_CONFIG_BYTES = 1048576       # 可选随包 cskf.json 上限 1 MiB
MAX_DECOY_BYTES = 65536          # 诱饵 HTML UTF-8 字节上限
MAX_REQUEST_BODY_BYTES = 4194304  # 请求体上限 4 MiB，与 D02 MAX_FRAME 上限对齐
MAX_UPSTREAM_RESPONSE_BYTES = 4194304  # 上游响应上限 4 MiB，超出即拒绝而非截断
UPSTREAM_TIMEOUT_SECONDS = 10    # HTTPSConnection 连接与读取超时
UPSTREAM_READ_CHUNK = 65536      # 分块读取粒度，避免一次分配整块响应

# 仅放行 GET/POST；其余方法（含 OPTIONS 预检）一律回诱饵 404
ALLOWED_METHODS = frozenset({"GET", "POST"})
# 回源请求头白名单（小写）；Cookie、Authorization、X-Channel-Token 与逐跳头均不复制
FORWARD_HEADERS = frozenset({
    "content-type", "accept", "accept-language",
    "content-language", "user-agent", "cache-control",
})
# 回源响应头白名单；Host/Transfer-Encoding/Connection/Set-Cookie 不透传
RESPONSE_HEADERS = frozenset({"content-type", "content-language", "etag"})

# 字段格式正则；token 限定 ASCII 以便 hmac.compare_digest 稳定比较
SECRET_RE = re.compile(r"^[A-Za-z0-9._~-]{16,256}$")
HOST_RE = re.compile(r"^[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?$")
PREFIX_RE = re.compile(r"^/[A-Za-z0-9._~/-]{0,255}$")
PATH_RE = re.compile(r"^/[A-Za-z0-9._~/%:@!$&'()*+,;=-]*$")

# 隔离靶场默认值；两枚 token 无默认值，必须由 CSKF_* 或临时 JSON 注入
DEFAULT_C2_ORIGIN_HOST = "127.0.0.1"
DEFAULT_C2_PORT = 8443
DEFAULT_URI_PREFIX = "/api/v1"
DEFAULT_DECOY_HTML = (
    '<!doctype html><html lang="en"><head><meta charset="utf-8">'
    '<title>Not Found</title></head><body><h1>Not Found</h1></body></html>'
)
# 配置闭锁时的兜底诱饵页，与默认诱饵同形，避免泄漏配置故障
FALLBACK_DECOY_HTML = DEFAULT_DECOY_HTML


class ConfigError(Exception):
    """配置合并或校验失败；code 为 D02 退出码分类，short 为 E_* 短码。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


class UpstreamError(Exception):
    """回源超时、超限或网络失败；统一映射为 HTTP 502，不回显异常内容。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


def utc_now() -> str:
    """生成 RFC 3339 UTC 毫秒时间戳（带 Z）；输入与输出均为系统时钟与字符串。"""
    now = datetime.now(timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, remote_addr: str | None = None,
             bytes_count: int | None = None, duration_ms: int | None = None) -> None:
    """按 D02 第 4 节写单行 JSON Lines 到 stderr；低于阈值或写出失败均不改变流程。"""
    if LOG_LEVELS.get(level, 3) < _LOG_THRESHOLD:
        return
    record = {
        "ts": utc_now(), "level": level, "component": COMPONENT,
        "event": event, "session_id": "", "task_id": "", "rc": rc,
        "msg": msg[:256],
    }
    # 可选字段按非空出现，不写 null 占位；文本截断并去除换行保证单行 JSON
    if err:
        record["err"] = err.replace("\n", " ")[:256]
    if remote_addr:
        record["remote_addr"] = remote_addr[:64]
    if bytes_count is not None and bytes_count >= 0:
        record["bytes"] = int(bytes_count)
    if duration_ms is not None and duration_ms >= 0:
        record["duration_ms"] = max(0, int(duration_ms))
    try:
        sys.stderr.write(json.dumps(record, ensure_ascii=False) + "\n")
        sys.stderr.flush()
    except OSError:
        # CloudWatch 日志写入失败不阻挡请求处理，避免日志依赖造成可用性问题
        pass
```
条件：见卡头前提；本段为模块级声明与 `stderr` 日志，Lambda 运行时需允许写 `stderr`；所有默认值仅用于回环或隔离靶场，两枚 token 无默认值。
检测/噪声：无网络或文件行为，随主流程（配置加载、请求过滤与回源）触发；`emit_log` 输出的是程序自产记录，`msg`/`err` 不含令牌、查询串、请求体或堆栈。

### 4. 四层配置合并、字段校验与配置事件

本段是 `handler.py` 的第 2/6 段：`merge_field` 按「`CSKF_*` 环境变量 > 可选 JSON 文件 > 模块默认值」取值（`selftest.py` 在其外层补命令行层，构成 D02 完整四层）；`validate_config` 校验主机、端口、前缀、两枚 token、诱饵正文与日志级别；`load_config` 读取可选随包 `cskf.json` 并写不含 token 值的 `config.loaded` 摘要。

```python
# handler.py 第 2/6 段：四层配置合并、字段校验与配置事件
def merge_field(name: str, env: dict[str, str], json_obj: dict[str, Any],
                default: str) -> str:
    """取单个字符串字段：环境变量 > JSON > 默认值；JSON 字段类型不符归 E_VERIFY。"""
    env_value = env.get(f"CSKF_{name.upper()}")
    if env_value:
        return env_value
    # 空环境变量视为未设置，让下层 JSON 或默认值继续生效
    if name in json_obj:
        value = json_obj[name]
        if not isinstance(value, str):
            raise ConfigError(3, "E_VERIFY", f"config field {name} must be a string")
        return value
    return default


def validate_config(values: dict[str, Any]) -> dict[str, Any]:
    """校验合并后的配置并返回规范化副本；非法字段按 E_ARG(1) 拒绝且不打印值。"""
    host = values["c2_origin_host"]
    # 回源主机必须小写且不含 scheme、端口与路径，避免把任意 URL 拼进 HTTPSConnection
    if not isinstance(host, str) or not (4 <= len(host) <= 253) or not HOST_RE.fullmatch(host):
        raise ConfigError(1, "E_ARG", "c2_origin_host must be a lowercase host")
    port = values["c2_port"]
    # 端口接受字符串（环境变量）或整数（JSON），拒绝 bool 与非十进制输入
    if isinstance(port, bool):
        raise ConfigError(3, "E_VERIFY", "c2_port must be an integer in 1..65535")
    if isinstance(port, int):
        port_num = port
    elif isinstance(port, str) and port.isdigit():
        port_num = int(port)
    else:
        raise ConfigError(3, "E_VERIFY", "c2_port must be an integer in 1..65535")
    if not (1 <= port_num <= 65535):
        raise ConfigError(1, "E_ARG", "c2_port out of range 1..65535")
    prefix = values["uri_prefix"]
    if not isinstance(prefix, str) or not PREFIX_RE.fullmatch(prefix) or "//" in prefix:
        raise ConfigError(1, "E_ARG", "uri_prefix invalid")
    # 两枚 token 必填且字符集受限；比较失败只提示字段名，不提示实际值
    for field in ("ua_token", "channel_token"):
        token = values[field]
        if not isinstance(token, str) or not SECRET_RE.fullmatch(token):
            raise ConfigError(1, "E_ARG", f"{field} must be 16..256 chars of [A-Za-z0-9._~-]")
    decoy = values["decoy_html"]
    if not isinstance(decoy, str) or not decoy or len(decoy.encode("utf-8")) > MAX_DECOY_BYTES:
        raise ConfigError(1, "E_ARG", "decoy_html must be 1..65536 UTF-8 bytes")
    level = values["log_level"]
    if level not in LOG_LEVELS:
        raise ConfigError(1, "E_ARG", "log_level must be DEBUG/INFO/WARN/ERROR")
    return {**values, "c2_port": port_num}


def load_config(env: dict[str, str] | None = None) -> dict[str, Any]:
    """读取可选随包 JSON 并合并 CSKF_* 环境变量，返回校验后的配置；失败抛 ConfigError。"""
    environ = dict(os.environ if env is None else env)
    explicit = bool(environ.get("CSKF_CONFIG"))
    cfg_path = environ.get("CSKF_CONFIG") or "./cskf.json"
    json_obj: dict[str, Any] = {}
    json_loaded = False
    try:
        with open(cfg_path, "rb") as handle:
            raw = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        # 默认路径缺失时跳过文件层；显式指定路径缺失按 E_ARG 拒绝
        if explicit:
            raise ConfigError(1, "E_ARG", "explicit CSKF_CONFIG not found") from None
        emit_log("WARN", "config.default_missing", 1, "default config missing; skipped")
    except PermissionError:
        raise ConfigError(4, "E_PERM", "config read denied") from None
    except OSError:
        raise ConfigError(2, "E_INTERNAL", "config open failed") from None
    else:
        # 超过 1 MiB、带 BOM、非 UTF-8 或语法错误均归 E_JSON(3)
        if len(raw) > MAX_CONFIG_BYTES:
            raise ConfigError(3, "E_JSON", "config exceeds 1 MiB")
        if raw.startswith(b"\xef\xbb\xbf"):
            raise ConfigError(3, "E_JSON", "config contains UTF-8 BOM")
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            raise ConfigError(3, "E_JSON", "config is not valid JSON/UTF-8") from None
        if not isinstance(parsed, dict):
            raise ConfigError(3, "E_JSON", "config top level is not an object")
        json_obj, json_loaded = parsed, True
    merged = {
        # 逐字段按环境变量 > JSON > 默认值合并；两枚 token 默认空串以触发必填校验
        "c2_origin_host": merge_field("c2_origin_host", environ, json_obj, DEFAULT_C2_ORIGIN_HOST),
        "c2_port": merge_field("c2_port", environ, json_obj, DEFAULT_C2_PORT),
        "uri_prefix": merge_field("uri_prefix", environ, json_obj, DEFAULT_URI_PREFIX),
        "ua_token": merge_field("ua_token", environ, json_obj, ""),
        "channel_token": merge_field("channel_token", environ, json_obj, ""),
        "decoy_html": merge_field("decoy_html", environ, json_obj, DEFAULT_DECOY_HTML),
        "log_level": merge_field("log_level", environ, json_obj, "INFO"),
    }
    cfg = validate_config(merged)
    global _LOG_THRESHOLD
    _LOG_THRESHOLD = LOG_LEVELS[cfg["log_level"]]
    # 未知字段只记字段名，便于发现拼写错误且不打印可能误放的敏感值
    for key in sorted(json_obj):
        if key not in merged:
            emit_log("WARN", "config.unknown_field", 0, f"unknown config field ignored: {key[:64]}")
    emit_log("INFO", "config.loaded", 0,
             f"config loaded: c2_origin_host={cfg['c2_origin_host']} c2_port={cfg['c2_port']} "
             f"uri_prefix={cfg['uri_prefix']} log_level={cfg['log_level']} "
             f"json_loaded={str(json_loaded).lower()} "
             f"ua_token_set={bool(cfg['ua_token'])} channel_token_set={bool(cfg['channel_token'])}")
    return cfg
```
条件：见卡头前提；本段只读本地可选配置与 `CSKF_*` 环境变量，不写回配置；`CSKF_UA_TOKEN` 与 `CSKF_CHANNEL_TOKEN` 缺失或非法会在 `validate_config` 抛 `ConfigError(1,"E_ARG")`。
检测/噪声：可能产生本机文件读取审计；`config.loaded` 只记主机名、端口、前缀、日志级别与两枚 token 是否设置，不含 token 值、配置正文或真实凭据。

### 5. 事件解析、路径安全与四级过滤

本段是 `handler.py` 的第 3/6 段：`parse_event` 从 HTTP API v2 载荷格式 2.0 事件提取 `rawPath`、`rawQueryString`、`requestContext.http.sourceIp`、小写 headers 与 `isBase64Encoded` 对应的字节请求体；`safe_target_path` 校验转发路径不含有害字符；`validate_request` 依次检查方法、路径前缀、UA 片段与 `X-Channel-Token` 常量时间比较，返回 `(是否放行, 内部拒绝原因)`。

```python
# handler.py 第 3/6 段：事件解析、路径安全与四级过滤
def parse_event(event: dict[str, Any]) -> dict[str, Any]:
    """解析 API Gateway HTTP API v2 事件；返回规范字典，Base64 或结构非法时抛 ValueError。"""
    if not isinstance(event, dict):
        raise ValueError("event is not an object")
    ctx = event.get("requestContext") or {}
    http_ctx = ctx.get("http") or {}
    # 载荷格式 2.0 中方法与来源 IP 在 requestContext.http；兼容 httpMethod/identity 兜底
    method = str(http_ctx.get("method") or event.get("httpMethod") or "").upper()
    source_ip = str(http_ctx.get("sourceIp") or (ctx.get("identity") or {}).get("sourceIp") or "")
    raw_path = event.get("rawPath")
    if not isinstance(raw_path, str) or not raw_path.startswith("/"):
        raise ValueError("rawPath missing or invalid")
    raw_query = event.get("rawQueryString") or ""
    if not isinstance(raw_query, str):
        raise ValueError("rawQueryString must be a string")
    # API Gateway 已把头名转小写；此处仍小写化并跳过非字符串值，重复键后者覆盖
    headers: dict[str, str] = {}
    for key, value in (event.get("headers") or {}).items():
        if isinstance(key, str) and value is not None:
            headers[key.lower()] = str(value)
    raw_body = event.get("body")
    is_base64 = bool(event.get("isBase64Encoded"))
    if raw_body is None:
        body = b""
    elif is_base64:
        # validate=True 拒绝非 Base64 字符，避免把脏数据转发给回源
        try:
            body = base64.b64decode(str(raw_body), validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("invalid base64 body") from None
    else:
        body = str(raw_body).encode("utf-8")
    return {
        "method": method,
        "raw_path": raw_path,
        "raw_query": raw_query,
        "source_ip": source_ip[:64],
        "request_id": str(ctx.get("requestId") or "")[:64],
        "headers": headers,
        "body": body,
    }


def safe_target_path(raw_path: str, raw_query: str) -> str | None:
    """构造回源请求行；路径含控制字符、反斜杠、连续 // 或 .. 段时返回 None。"""
    # 只允许 RFC 3986 路径字符，阻断 CRLF 注入 http.client 请求行
    if not PATH_RE.fullmatch(raw_path) or "//" in raw_path:
        return None
    # 查询串同样禁止 CR/LF 与空白；查询串中的令牌只在自产日志中被排除，不在此解析
    if any(ord(ch) < 0x20 or ch == "\x7f" or ch.isspace() for ch in raw_query):
        return None
    # 拒绝 .. 路径段，防止上游按目录穿越语义路由到别处
    if any(seg == ".." for seg in raw_path.split("/")):
        return None
    return raw_path + ("?" + raw_query if raw_query else "")


def validate_request(parsed: dict[str, Any], config: dict[str, Any]) -> tuple[bool, str]:
    """按方法→路径→UA→X-Channel-Token 顺序过滤；返回 (放行, 内部原因)，失败不回源。"""
    if parsed["method"] not in ALLOWED_METHODS:
        return False, "method"
    if not parsed["raw_path"].startswith(config["uri_prefix"]):
        return False, "path"
    if safe_target_path(parsed["raw_path"], parsed["raw_query"]) is None:
        return False, "bad_path"
    if len(parsed["body"]) > MAX_REQUEST_BODY_BYTES:
        return False, "body_oversize"
    # UA 片段区分大小写；这是低强度过滤，不是身份认证
    if config["ua_token"] not in parsed["headers"].get("user-agent", ""):
        return False, "ua"
    provided = parsed["headers"].get("x-channel-token", "")
    expected = config["channel_token"]
    # 格式不符时仍做一次哑比较，避免提前返回造成可测的耗时差异
    if not SECRET_RE.fullmatch(provided):
        hmac.compare_digest(expected, expected)
        return False, "channel_token"
    # ASCII 字符串上的常量时间比较，避免逐字符提前退出泄漏 token 前缀
    if not hmac.compare_digest(provided, expected):
        return False, "channel_token"
    return True, "allowed"
```
条件：见卡头前提；本段只解析内存中的事件对象，不建立上游连接；`X-Channel-Token` 须为 16–256 字符 `[A-Za-z0-9._~-]`，与 `template.yaml` 的 `ChannelToken` 参数一致。
检测/噪声：拒绝请求在 API Gateway 访问日志中表现为 `status=404` 且无上游调用；`request.decoy` 的 `reason` 字段只进 Lambda 自产日志，不进入 HTTP 响应；`source_ip` 只记前 64 字符，不含请求头或查询串。

### 6. HTTPSConnection 回源、白名单头与 4 MiB 响应上限

本段是 `handler.py` 的第 4/6 段：`open_connection` 是唯一的出网入口，返回 `http.client.HTTPSConnection(<C2_ORIGIN_HOST>, <C2_PORT>, timeout=10)`（离线自检可替换为回环连接）；`build_forward_headers` 只复制白名单请求头；`forward_upstream` 分块读取响应，超过 4 MiB 即拒绝，超时与网络异常统一抛 `UpstreamError` 由上层回 502。

```python
# handler.py 第 4/6 段：HTTPSConnection 回源、白名单头与 4 MiB 响应上限
def open_connection(config: dict[str, Any]) -> http.client.HTTPConnection:
    """创建到自有回源的 HTTPS 连接；输入规范化配置，返回带 10 秒超时的连接对象。"""
    # 使用系统默认 TLS 校验，不禁用证书与主机名验证；SSLContext 由 http.client 默认构造
    return http.client.HTTPSConnection(
        config["c2_origin_host"], config["c2_port"],
        timeout=UPSTREAM_TIMEOUT_SECONDS,
    )


def build_forward_headers(parsed: dict[str, Any]) -> dict[str, str]:
    """按白名单复制请求头；Host/Content-Length/X-Channel-Token/Cookie 等一律不复制。"""
    headers: dict[str, str] = {}
    for name in FORWARD_HEADERS:
        if name in parsed["headers"]:
            headers[name] = parsed["headers"][name][:4096]
    # Host 由 http.client 依据目标主机和端口自动生成，避免客户端 Host 污染回源路由
    return headers


def encode_response_body(data: bytes, content_type: str) -> tuple[str, bool]:
    """把上游响应体编码为 HTTP API 响应；可 UTF-8 解码则直传，否则 Base64 编码。"""
    if "text" in content_type or "json" in content_type or content_type == "":
        # 文本与 JSON 尝试直传，含控制字符（除制表/换行/回车）时退回 Base64
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            pass
        else:
            if all(ord(ch) >= 0x20 or ch in "\t\r\n" for ch in text):
                return text, False
    # 二进制或无法安全直传的字节用 Base64 表示，由 isBase64Encoded 声明
    return base64.b64encode(data).decode("ascii"), True


def forward_upstream(parsed: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """向 <C2_ORIGIN_HOST>:<C2_PORT> 转发请求并返回 HTTP API 响应字典；失败抛 UpstreamError。"""
    target = safe_target_path(parsed["raw_path"], parsed["raw_query"])
    if target is None:
        raise UpstreamError(3, "E_VERIFY", "unsafe target path")
    conn = open_connection(config)
    try:
        # 仅发送白名单头与原始请求体；GET 无体时传 None，不自动重试 POST
        conn.request(parsed["method"], target, body=parsed["body"] or None,
                     headers=build_forward_headers(parsed))
        resp = conn.getresponse()
        chunks: list[bytes] = []
        total = 0
        while True:
            # 每块最多 64 KiB；多读 1 字节即可在超限时判定，而不必读完整个大响应
            chunk = resp.read(UPSTREAM_READ_CHUNK)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_UPSTREAM_RESPONSE_BYTES:
                # 超限直接拒绝，不向客户端发半个可能被当作完整帧的截断响应
                raise UpstreamError(2, "E_FRAME", "upstream response exceeds 4 MiB")
            chunks.append(chunk)
        body = b"".join(chunks)
        # 响应头只透传白名单，并强制 no-store 防止边缘或客户端缓存混合诱饵与真实响应
        resp_headers = {name: resp.getheader(name) for name in RESPONSE_HEADERS
                        if resp.getheader(name) is not None}
        resp_headers["cache-control"] = "no-store"
        text_body, is_base64 = encode_response_body(body, resp_headers.get("content-type", ""))
        return {
            "statusCode": resp.status,
            "headers": resp_headers,
            "body": text_body,
            "isBase64Encoded": is_base64,
        }
    except (socket.timeout, TimeoutError):
        # 连接或读取超时映射为 502，日志仅记 E_TIMEOUT，不回显目标地址与堆栈
        raise UpstreamError(2, "E_TIMEOUT", "upstream timeout") from None
    except (OSError, ssl.SSLError, http.client.HTTPException):
        # DNS、连接重置、TLS 握手失败与协议异常统一归 E_NET
        raise UpstreamError(2, "E_NET", "upstream connection failed") from None
    finally:
        # 无论成功、超限还是异常都关闭连接，避免 Lambda 容器复用残留套接字
        conn.close()
```
条件：见卡头前提；本段另需 Lambda 可解析并 TLS 连接到 `<C2_ORIGIN_HOST>:<C2_PORT>`（放 VPC 时需 NAT/出网）；上游响应上限 4 MiB，回源不自动重试。
检测/噪声：放行请求在 API Gateway 访问日志中记录 `status=200` 或上游实际状态与 `responseLength`；上游超时/超限/连接失败在访问日志表现为 `status=502`，并在 CloudWatch Lambda 日志产生 `upstream.timeout`/`upstream.oversize`/`upstream.error` 与 `REPORT` 行，可按同一 `requestId` 关联。

### 7. 诱饵/错误响应与主流程编排

本段是 `handler.py` 的第 5/6 段：`make_decoy_response` 构造所有拒绝共用的 404 诱饵 HTML 与 `Cache-Control: no-store`；`make_error_response` 构造 502 静态错误 JSON；`handle_event` 串联解析、过滤、转发与分层异常兜底，保证任何分支都不回显拒绝原因、令牌或堆栈，且 `bytes` 字段统一记录请求体字节数。

```python
# handler.py 第 5/6 段：诱饵/错误响应与主流程编排
def make_decoy_response(config: dict[str, Any] | None) -> dict[str, Any]:
    """构造统一 404 诱饵响应；配置缺失时用内置同形 HTML，不携带拒绝原因。"""
    html = config["decoy_html"] if config else FALLBACK_DECOY_HTML
    return {
        "statusCode": 404,
        "headers": {
            "content-type": "text/html; charset=utf-8",
            "cache-control": "no-store",
        },
        "body": html,
        "isBase64Encoded": False,
    }


def make_error_response(short: str) -> dict[str, Any]:
    """构造 502 静态错误响应；不回显上游地址、异常消息或堆栈，便于与 404 诱饵区分。"""
    return {
        "statusCode": 502,
        "headers": {
            "content-type": "application/json; charset=utf-8",
            "cache-control": "no-store",
        },
        "body": json.dumps({"rc": 2, "err": short, "data": "bad gateway"},
                           separators=(",", ":")),
        "isBase64Encoded": False,
    }


def handle_event(event: dict[str, Any], config: dict[str, Any]) -> dict[str, Any]:
    """处理单次 API Gateway 事件；输入事件与已校验配置，返回响应字典，不抛异常。"""
    started = time.monotonic()
    try:
        parsed = parse_event(event)
    except ValueError:
        # 非法 Base64 或事件结构缺失时按诱饵处理，不解析请求体、不连接上游
        emit_log("WARN", "request.decoy", 3, "request rejected: bad_body",
                 err="E_VERIFY: malformed event or base64", bytes_count=0,
                 duration_ms=int((time.monotonic() - started) * 1000))
        return make_decoy_response(config)

    allowed, reason = validate_request(parsed, config)
    if not allowed:
        # 所有拒绝共用同一诱饵响应；reason 仅写进自产日志，不进入 HTTP 响应
        emit_log("INFO", "request.decoy", 0, f"request rejected: {reason}",
                 remote_addr=parsed["source_ip"], bytes_count=len(parsed["body"]),
                 duration_ms=int((time.monotonic() - started) * 1000))
        return make_decoy_response(config)

    try:
        result = forward_upstream(parsed, config)
    except UpstreamError as exc:
        # 按短码区分超时、超限与网络错误；三者均回 502，且只记短码与简短原因
        event_name = {
            "E_TIMEOUT": "upstream.timeout",
            "E_FRAME": "upstream.oversize",
            "E_VERIFY": "upstream.error",
        }.get(exc.short, "upstream.error")
        emit_log("ERROR", event_name, exc.code, "upstream request failed",
                 err=f"{exc.short}: {exc.detail}", remote_addr=parsed["source_ip"],
                 bytes_count=len(parsed["body"]),
                 duration_ms=int((time.monotonic() - started) * 1000))
        return make_error_response(exc.short)
    except Exception as exc:
        # 兜底只记异常类名，不输出堆栈或请求内容，避免通过日志泄漏内部实现
        emit_log("ERROR", "fatal", 2, "unexpected handler exception",
                 err=f"E_INTERNAL: {type(exc).__name__}", remote_addr=parsed["source_ip"],
                 bytes_count=len(parsed["body"]),
                 duration_ms=int((time.monotonic() - started) * 1000))
        return make_error_response("E_INTERNAL")

    emit_log("INFO", "request.forward", 0, "request forwarded to origin",
             remote_addr=parsed["source_ip"], bytes_count=len(parsed["body"]),
             duration_ms=int((time.monotonic() - started) * 1000))
    return result
```
条件：见卡头前提；本段不访问文件系统或网络（除经 `forward_upstream`）；`bytes` 统一表示请求体字节数，`duration_ms` 为本事件处理耗时。
检测/噪声：拒绝路径在访问日志中 `status=404`、`responseLength` 为诱饵 HTML 长度且无上游调用；502 分支在访问日志 `status=502`，与 `upstream.*`/`fatal` 日志按 `requestId` 与时间戳关联；日志不含 token、UA 原文、查询串、请求体与堆栈。

### 8. Lambda 入口与配置缓存

本段是 `handler.py` 的第 6/6 段：`get_config` 在 Lambda 执行环境内缓存首次成功加载的配置以减少每请求文件读取；`lambda_handler` 在配置失败时失败闭锁回内置诱饵 404，并把异常按 `ConfigError.code` 写入 `config.invalid`，其余路径交给 `handle_event`。模块顶层不执行出网或读文件操作，导入安全。

```python
# handler.py 第 6/6 段：Lambda 入口与容器级配置缓存
_CONFIG: dict[str, Any] | None = None


def get_config(env: dict[str, str] | None = None) -> dict[str, Any]:
    """返回当前 Lambda 容器的缓存配置；首次调用时加载并校验，失败抛 ConfigError。"""
    global _CONFIG
    if _CONFIG is None:
        # 仅成功完成四层合并与字段校验后才缓存，避免把错误配置留在容器内
        _CONFIG = load_config(env)
    return _CONFIG


def lambda_handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    """AWS Lambda 入口；输入 API Gateway HTTP API v2 事件，返回响应字典，不抛异常。"""
    try:
        config = get_config()
    except ConfigError as exc:
        # 配置闭锁：不回源、不打印 token 与配置正文，尽量沿用通过长度校验的诱饵正文
        emit_log("ERROR", "config.invalid", exc.code, "config invalid; fail closed",
                 err=f"{exc.short}: {exc.detail}")
        fallback = None
        try:
            candidate = (os.environ.get("CSKF_DECOY_HTML") or "").encode("utf-8")
            if candidate and len(candidate) <= MAX_DECOY_BYTES:
                fallback = {"decoy_html": os.environ["CSKF_DECOY_HTML"]}
        except (OSError, UnicodeError):
            fallback = None
        return make_decoy_response(fallback)
    return handle_event(event, config)
```
条件：见卡头前提；本段在 Lambda 冷启动或容器首次调用时读取配置，配置变更后需新容器或重新部署才生效；`context` 参数未使用但须保留以符合 Lambda 入口签名。
检测/噪声：配置闭锁产生 `config.invalid` 与 404 诱饵，访问日志中无上游调用；`config.invalid` 只记短码与字段级原因，不含 token 值；冷启动阶段 `REPORT` 行的 `Init Duration` 可与 `config.loaded` 时间对齐。

### 9. 自检程序文件头、常量与 JSON Lines 日志

本段是 `selftest.py` 的第 1/5 段：声明仅用 Python 3.12 标准库与同目录 `handler.py`、D02 退出码与日志级别、命令行覆盖映射与已知 JSON 字段集合，定义 `CheckError` 与 `emit_log`（`component: "apigwcheck"`）。日志按 D02 固定字段写到 `stderr`，不打印 token 值与配置正文。

```python
#!/usr/bin/env python3
# selftest.py 第 1/5 段：文件头、D02 常量、受控错误与 JSON Lines 日志
"""离线自检：在 127.0.0.1 回环验证 handler.py 的过滤、转发、诱饵与配置分支。

只调用 handler.handle_event / load_config / validate_config，不调用 AWS API、不联网。
退出码 0–4 与 JSON Lines 日志按 D02 第 4、5 节。
"""
import base64
import contextlib
import http.client
import http.server
import json
import os
import sys
import threading
import time
from datetime import datetime, timezone
from typing import Any

import handler

# D02 第 5.1 节进程退出码
EXIT_OK = 0
EXIT_ARG = 1
EXIT_INTERNAL = 2
EXIT_VERIFY = 3
EXIT_PERM = 4

# D02 第 4.1 节日志级别与阈值
LOG_LEVELS = {"DEBUG": 0, "INFO": 1, "WARN": 2, "ERROR": 3}
_LOG_STATE = {"threshold": 1, "level": "INFO"}

# 配置上限与默认值（仅隔离靶场）
MAX_CONFIG_BYTES = 1048576
DEFAULT_CONFIG_PATH = "./cskf.json"
DEFAULT_C2_ORIGIN_HOST = "127.0.0.1"
DEFAULT_C2_PORT = 8443
DEFAULT_URI_PREFIX = "/api/v1"
DEFAULT_DECOY_HTML = handler.DEFAULT_DECOY_HTML
DEFAULT_LOG_LEVEL = "INFO"

# 非敏感命令行覆盖；两枚 token 不设命令行参数，避免出现在进程列表
CLI_VALUE_FLAGS = {
    "--c2-origin-host": "c2_origin_host",
    "--c2-port": "c2_port",
    "--uri-prefix": "uri_prefix",
    "--decoy-html": "decoy_html",
    "--log-level": "log_level",
}
KNOWN_CONFIG_FIELDS = {
    "c2_origin_host", "c2_port", "uri_prefix", "ua_token",
    "channel_token", "decoy_html", "log_level",
}


class CheckError(Exception):
    """受控错误，携带 D02 退出码、E_* 短码与简短原因，供 main 统一输出 fatal。"""

    def __init__(self, code: int, short: str, detail: str) -> None:
        super().__init__(detail)
        self.code = code
        self.short = short
        self.detail = detail


def emit_log(level: str, event: str, rc: int, msg: str, *,
             err: str | None = None, remote_addr: str | None = None,
             bytes_count: int | None = None, duration_ms: int | None = None) -> None:
    """按 D02 第 4 节写单行 JSON Lines 到 stderr；阈值过滤与写失败不影响退出码。"""
    if LOG_LEVELS.get(level, 3) < _LOG_STATE["threshold"]:
        return
    now = datetime.now(timezone.utc)
    record = {
        "ts": now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z",
        "level": level, "component": "apigwcheck",
        "event": event, "session_id": "", "task_id": "", "rc": rc,
        "msg": msg[:256],
    }
    # 可选字段仅在提供时出现，不写 null 占位，文本截断保证单行
    if err:
        record["err"] = err.replace("\n", " ")[:256]
    if remote_addr:
        record["remote_addr"] = remote_addr[:64]
    if bytes_count is not None and bytes_count >= 0:
        record["bytes"] = int(bytes_count)
    if duration_ms is not None and duration_ms >= 0:
        record["duration_ms"] = max(0, int(duration_ms))
    try:
        sys.stderr.write(json.dumps(record, ensure_ascii=False) + "\n")
        sys.stderr.flush()
    except OSError:
        # stderr 不可写时继续自检，结果仍由返回值与 stdout 摘要给出
        pass
```
条件：见卡头前提；本段另需 Python 3.12 与同目录 `handler.py`，`stderr` 可写；所有默认值只用于回环或隔离靶场。
检测/噪声：只有声明与 `stderr` 日志写出，不产生网络或文件访问；`emit_log` 输出的是自检程序自产记录，不含 token 值、请求体与配置正文。

### 10. 命令行、严格 JSON 读取与四层配置合并

本段是 `selftest.py` 的第 2/5 段：实现完整 D02 四层优先级（命令行 > `CSKF_*` > JSON > 默认值）的前半部分，包括参数解析、配置路径解析、1 MiB 上限与权限分类读取、拒绝 BOM/非 UTF-8/空文件/顶层非对象的 JSON 解析，以及字段合并和 `handler.validate_config` 校验；最后写不含 token 值的 `config.loaded` 并同步 `handler._LOG_THRESHOLD`。

```python
# selftest.py 第 2/5 段：命令行、严格 JSON 读取与四层配置合并
def usage() -> None:
    """向 stdout 打印自检程序用法与四层配置说明，无输入/返回值。"""
    sys.stdout.write(
        "AWS API Gateway/Lambda redirector offline self-check (R-C2X-101, loopback only)\n"
        "  --config <file>          JSON config path (CLI > CSKF_CONFIG > ./cskf.json)\n"
        "  --c2-origin-host <host>  upstream host, lab default 127.0.0.1\n"
        "  --c2-port <port>         upstream port, default 8443\n"
        "  --uri-prefix <path>      allowed rawPath prefix, default /api/v1\n"
        "  --decoy-html <html>      static 404 body, 1..65536 UTF-8 bytes\n"
        "  --log-level <L>          DEBUG|INFO|WARN|ERROR, default INFO\n"
        "  --selftest               run loopback self-check (default mode)\n"
        "  --help                   print this message\n"
        "  secrets: inject CSKF_UA_TOKEN and CSKF_CHANNEL_TOKEN (16..256 chars) via environment\n"
    )


def parse_args(argv: list[str]) -> dict[str, Any]:
    """顺序扫描 argv，返回选项字典；未知参数、缺值或空值抛 CheckError(E_ARG)。"""
    opts: dict[str, Any] = {"config_path": "", "explicit": False,
                            "help": False, "values": {}}
    index = 0
    while index < len(argv):
        arg = argv[index]
        if arg == "--help":
            opts["help"] = True
            return opts
        if arg == "--selftest":
            index += 1
            continue
        if arg == "--config":
            if index + 1 >= len(argv) or not argv[index + 1]:
                raise CheckError(EXIT_ARG, "E_ARG", "--config requires a non-empty path")
            opts["config_path"] = argv[index + 1]
            opts["explicit"] = True
            index += 2
            continue
        if arg in CLI_VALUE_FLAGS:
            if index + 1 >= len(argv) or not argv[index + 1]:
                raise CheckError(EXIT_ARG, "E_ARG", f"{arg} requires a non-empty value")
            opts["values"][CLI_VALUE_FLAGS[arg]] = argv[index + 1]
            index += 2
            continue
        raise CheckError(EXIT_ARG, "E_ARG", f"unknown argument: {arg}")
    return opts


def resolve_config_path(opts: dict[str, Any]) -> tuple[str, bool]:
    """按 --config > CSKF_CONFIG > 默认 ./cskf.json 返回 (路径, 是否显式)。"""
    if opts["config_path"]:
        return opts["config_path"], True
    env_path = os.environ.get("CSKF_CONFIG") or ""
    return (env_path, True) if env_path else (DEFAULT_CONFIG_PATH, False)


def read_config_bytes(path: str, explicit: bool) -> bytes | None:
    """读取配置字节并限制 1 MiB；默认缺失返回 None，显式缺失/权限/超限抛 CheckError。"""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_CONFIG_BYTES + 1)
    except FileNotFoundError:
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "explicit config path not found") from None
        return None
    except IsADirectoryError:
        if explicit:
            raise CheckError(EXIT_ARG, "E_ARG", "explicit config path is a directory") from None
        return None
    except PermissionError:
        raise CheckError(EXIT_PERM, "E_PERM", "config read denied") from None
    except OSError as exc:
        raise CheckError(EXIT_INTERNAL, "E_INTERNAL",
                         f"config read failed: {type(exc).__name__}") from None
    if len(data) > MAX_CONFIG_BYTES:
        raise CheckError(EXIT_VERIFY, "E_JSON", "config exceeds 1 MiB")
    return data


def parse_json_object(raw: bytes) -> dict[str, Any]:
    """把配置字节解析为 JSON 对象；BOM、非 UTF-8、空文件或顶层非对象归 E_JSON(3)。"""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise CheckError(EXIT_VERIFY, "E_JSON", "config contains UTF-8 BOM")
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise CheckError(EXIT_VERIFY, "E_JSON", "config is not valid UTF-8") from None
    if not text.strip():
        raise CheckError(EXIT_VERIFY, "E_JSON", "config is empty")
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        raise CheckError(EXIT_VERIFY, "E_JSON", "config JSON syntax invalid") from None
    if not isinstance(obj, dict):
        raise CheckError(EXIT_VERIFY, "E_JSON", "config top level is not an object")
    return obj


def merge_field(name: str, cli: dict[str, str], env: dict[str, str],
                json_obj: dict[str, Any], default: str) -> str:
    """按命令行 > CSKF_* > JSON > 默认值取字符串字段；JSON 类型不符归 E_VERIFY。"""
    if name in cli:
        return cli[name]
    env_value = env.get(f"CSKF_{name.upper()}")
    if env_value:
        return env_value
    if name in json_obj:
        value = json_obj[name]
        if not isinstance(value, str):
            raise CheckError(EXIT_VERIFY, "E_VERIFY",
                             f"config field {name} must be a string")
        return value
    return default


def load_runtime_config(opts: dict[str, Any]) -> dict[str, Any]:
    """完成四层合并、字段校验与日志摘要；返回规范化配置，失败抛 CheckError。"""
    path, explicit = resolve_config_path(opts)
    raw = read_config_bytes(path, explicit)
    json_loaded = raw is not None
    json_obj = parse_json_object(raw) if raw is not None else {}
    merged = {
        "c2_origin_host": merge_field("c2_origin_host", opts["values"], os.environ,
                                      json_obj, DEFAULT_C2_ORIGIN_HOST),
        "c2_port": merge_field("c2_port", opts["values"], os.environ,
                               json_obj, DEFAULT_C2_PORT),
        "uri_prefix": merge_field("uri_prefix", opts["values"], os.environ,
                                  json_obj, DEFAULT_URI_PREFIX),
        "ua_token": merge_field("ua_token", opts["values"], os.environ, json_obj, ""),
        "channel_token": merge_field("channel_token", opts["values"], os.environ, json_obj, ""),
        "decoy_html": merge_field("decoy_html", opts["values"], os.environ,
                                  json_obj, DEFAULT_DECOY_HTML),
        "log_level": merge_field("log_level", opts["values"], os.environ,
                                 json_obj, DEFAULT_LOG_LEVEL),
    }
    try:
        # 复用 handler 的字段校验，保证自检与 Lambda 运行时的配置口径一致
        cfg = handler.validate_config(merged)
    except handler.ConfigError as exc:
        raise CheckError(exc.code, exc.short, exc.detail) from None
    # 同步 handler 日志阈值，使自检期间 handler 自产日志与 --log-level 一致
    _LOG_STATE["threshold"] = LOG_LEVELS[cfg["log_level"]]
    _LOG_STATE["level"] = cfg["log_level"]
    handler._LOG_THRESHOLD = LOG_LEVELS[cfg["log_level"]]
    for key in sorted(json_obj):
        if key not in merged:
            emit_log("WARN", "config.unknown_field", EXIT_OK,
                     f"unknown config field ignored: {key[:64]}")
    if not json_loaded:
        emit_log("WARN", "config.default_missing", EXIT_OK,
                 "default config missing; defaults and environment used")
    emit_log("INFO", "config.loaded", EXIT_OK,
             f"config loaded: c2_origin_host={cfg['c2_origin_host']} c2_port={cfg['c2_port']} "
             f"uri_prefix={cfg['uri_prefix']} log_level={cfg['log_level']} "
             f"json_loaded={str(json_loaded).lower()} "
             f"ua_token_set={bool(cfg['ua_token'])} channel_token_set={bool(cfg['channel_token'])}")
    return cfg
```
条件：见卡头前提；本段只读 argv、进程环境与可选本地配置，不写文件、不联网；两枚 token 为空或非法时抛 `CheckError(1,"E_ARG")`，须先注入测试值。
检测/噪声：仅可能产生本机文件读取审计；`config.loaded` 不含 token 值、配置正文或真实凭据；`config.unknown_field` 只记字段名。

### 11. 回环测试源站与 open_connection 替换上下文

本段是 `selftest.py` 的第 3/5 段：`make_origin_handler`/`start_origin` 在 `127.0.0.1` 随机端口启动仅本机可访问的 HTTP 测试源站，记录每次命中并提供 200 回显、`/__500`、`/__drop`、`/__big`（超 4 MiB）与 `/__slow` 五类行为；`patch_connection` 临时把 `handler.open_connection` 指向该回环源站，退出上下文即恢复，绝不修改生产转发代码。

```python
# selftest.py 第 3/5 段：回环测试源站与 open_connection 替换上下文
def make_origin_handler(state: dict[str, Any]) -> type[http.server.BaseHTTPRequestHandler]:
    """构造回环源站处理器类；所有请求记录进 state['hits']，按路径后缀返回测试响应。"""
    class OriginHandler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"  # 每个响应都显式写 Content-Length，支持连接复用

        def log_message(self, fmt: str, *args: Any) -> None:
            # 静默 BaseHTTPRequestHandler 默认 stderr 输出，避免破坏 JSON Lines 日志
            pass

        def _handle(self) -> None:
            """读取请求并记录命中，再按路径后缀分流；无返回值。"""
            try:
                length = int(self.headers.get("content-length") or "0")
            except ValueError:
                length = 0
            body = self.rfile.read(min(max(length, 0), 5 * 1024 * 1024))
            # 深拷贝请求头与正文副本，供断言核对白名单与 Base64 解码结果
            state["hits"].append({
                "method": self.command,
                "path": self.path,
                "headers": dict(self.headers),
                "body": body,
            })
            pathname = self.path.split("?", 1)[0]
            if pathname.endswith("/__drop"):
                # 直接断开连接，触发 handler 的 E_NET 分支
                self.close_connection = True
                return
            if pathname.endswith("/__slow"):
                # 与临时调小的 UPSTREAM_TIMEOUT_SECONDS 配合触发 E_TIMEOUT
                time.sleep(0.6)
            if pathname.endswith("/__big"):
                # 返回 4 MiB + 1 字节，触发 handler 的 4 MiB 响应上限拒绝
                payload = b"x" * (handler.MAX_UPSTREAM_RESPONSE_BYTES + 1)
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                # 超限触发时 handler 会提前关闭连接，源站写失败属预期，不污染 stderr
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    self.close_connection = True
                return
            if pathname.endswith("/__500"):
                # 固定 500，验证上游 HTTP 错误按原状态透传，不被当作异常
                payload = b"origin error"
                self.send_response(500)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)
                return
            # 默认 200：回显方法、路径、请求头与 Base64 正文，供断言核对转发内容
            payload = json.dumps({
                "method": self.command,
                "path": self.path,
                "headers": dict(self.headers),
                "body_b64": base64.b64encode(body).decode("ascii"),
            }).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            # 超时或客户端断开时写入可能失败，静默收尾以免污染 JSON Lines 日志
            try:
                self.wfile.write(payload)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

        def do_GET(self) -> None:
            """处理 GET 请求，委托 _handle。"""
            self._handle()

        def do_POST(self) -> None:
            """处理 POST 请求，委托 _handle。"""
            self._handle()

    return OriginHandler


def start_origin() -> dict[str, Any]:
    """在 127.0.0.1 随机端口启动回环源站；返回含 origin、state 与 close 的字典。"""
    state: dict[str, Any] = {"hits": []}
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), make_origin_handler(state))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return {
        "server": server,
        "state": state,
        "origin": f"http://127.0.0.1:{server.server_address[1]}",
        "close": lambda: (server.shutdown(), server.server_close(), thread.join(timeout=2)),
    }


@contextlib.contextmanager
def patch_connection(origin: dict[str, Any]):
    """临时把 handler.open_connection 替换为回环 HTTPConnection，退出即恢复原函数。"""
    saved = handler.open_connection
    port = origin["server"].server_address[1]

    def loopback_open(config: dict[str, Any]) -> http.client.HTTPConnection:
        # 仍读取 handler.UPSTREAM_TIMEOUT_SECONDS，使超时场景可用临时缩短值验证
        return http.client.HTTPConnection("127.0.0.1", port,
                                          timeout=handler.UPSTREAM_TIMEOUT_SECONDS)

    handler.open_connection = loopback_open
    try:
        yield
    finally:
        # 无论断言成功或失败都恢复生产入口，避免影响后续调用
        handler.open_connection = saved
```
条件：见卡头前提；本段另需本机回环可监听随机端口，`handler.py` 的 `open_connection` 可被替换；`start_origin` 只监听 `127.0.0.1`，不 bind `0.0.0.0`。
检测/噪声：仅产生本机回环 TCP 连接与临时监听端口；`patch_connection` 只在自检进程内生效，不改变 `handler.py` 源码中的 `HTTPSConnection` 定义；源站不写磁盘、不访问外部网络。

### 12. HTTP API v2 事件构造与断言辅助

本段是 `selftest.py` 的第 4/5 段：`make_event` 按载荷格式 2.0 构造事件（含 `rawPath`、`rawQueryString`、`requestContext.http.sourceIp`、小写 headers 与 `isBase64Encoded`），`assert_decoy`/`assert_status` 统一核对响应状态、缓存头与诱饵正文，`reset_hits` 清空回环源站命中记录以独立断言每个场景。

```python
# selftest.py 第 4/5 段：HTTP API v2 事件构造与断言辅助
def make_event(config: dict[str, Any], *, method: str = "GET",
               path: str | None = None, query: str = "",
               ua_valid: bool = True, token_valid: bool = True,
               headers: dict[str, str] | None = None,
               body: bytes = b"", is_base64: bool = False,
               source_ip: str = "127.0.0.1", request_id: str = "req-lab-0001") -> dict[str, Any]:
    """构造一份 HTTP API v2 事件；spec 默认值对应合法白名单请求，可逐项覆盖以触发拒绝分支。"""
    raw_path = path if path is not None else config["uri_prefix"].rstrip("/") + "/echo"
    merged_headers = {"content-type": "application/json"}
    if ua_valid:
        # 合法 UA 在固定测试片段前加普通浏览器样式前缀
        merged_headers["user-agent"] = "cskf-lab/1.0 " + config["ua_token"]
    if token_valid:
        merged_headers["x-channel-token"] = config["channel_token"]
    if headers:
        # 显式传入的头覆盖默认值，用于测试 UA 令牌错误、缺失或伪造头
        merged_headers.update(headers)
    encoded_body = base64.b64encode(body).decode("ascii") if is_base64 else body.decode("utf-8")
    return {
        "version": "2.0",
        "routeKey": "$default",
        "rawPath": raw_path,
        "rawQueryString": query,
        "headers": merged_headers,
        "requestContext": {
            "requestId": request_id,
            "http": {"method": method, "path": raw_path,
                     "protocol": "HTTP/1.1", "sourceIp": source_ip},
        },
        "body": encoded_body,
        "isBase64Encoded": is_base64,
    }


def check(condition: bool, detail: str) -> None:
    """自检断言；失败抛 CheckError(E_VERIFY)，不依赖可被运行参数移除的 assert。"""
    if not condition:
        raise CheckError(EXIT_VERIFY, "E_VERIFY", f"self-check assertion failed: {detail}")


def assert_decoy(response: dict[str, Any], decoy_html: str, label: str) -> None:
    """断言响应是统一 404 诱饵；核对状态、两个响应头与正文完全一致。"""
    check(response.get("statusCode") == 404, f"{label}: expected 404")
    headers = response.get("headers") or {}
    check(headers.get("content-type") == "text/html; charset=utf-8",
          f"{label}: content-type mismatch")
    check(headers.get("cache-control") == "no-store", f"{label}: cache-control mismatch")
    check(response.get("body") == decoy_html, f"{label}: decoy body mismatch")
    check(response.get("isBase64Encoded") is False, f"{label}: decoy must not be base64")


def assert_status(response: dict[str, Any], status: int, label: str) -> None:
    """断言响应状态码与 no-store 缓存头；用于 200/500/502 分支。"""
    check(response.get("statusCode") == status,
          f"{label}: expected {status}, got {response.get('statusCode')}")
    check((response.get("headers") or {}).get("cache-control") == "no-store",
          f"{label}: cache-control must be no-store")


def reset_hits(origin: dict[str, Any]) -> None:
    """清空回环源站命中记录，供每个场景独立断言是否发生回源。"""
    origin["state"]["hits"].clear()
```
条件：见卡头前提；`make_event` 只构造内存字典并做 UTF-8 编码，不解析 URL、不产生 DNS 查询；`body` 须为可 UTF-8 编码的测试字节，二进制正文用 `is_base64=True` 传入。
检测/噪声：无独立网络或文件行为，随主流程触发；`source_ip` 仅写固定测试回环值，不引用任何真实主机地址。

### 13. 自检场景集合与 main 退出码兜底

本段是 `selftest.py` 的第 5/5 段：`check_config_cases` 与 `run_selftest` 覆盖拒绝与零回源、GET/POST 转发与头白名单、Base64 正文、上游 500/断连/超限/超时以及配置四层优先级；`main` 按 D02 退出码把受控错误转 `fatal` 与简短摘要，未预期异常归 `E_INTERNAL(2)`，只在 `127.0.0.1` 回环运行。

```python
# selftest.py 第 5/5 段：自检场景集合与 main 退出码兜底
def error_short(response: dict[str, Any]) -> str:
    """从 502 静态错误响应中读取 err 短码；解析失败返回空串供断言报错。"""
    try:
        return str(json.loads(response.get("body", "{}")).get("err", ""))
    except (TypeError, json.JSONDecodeError):
        return ""


def check_config_cases() -> int:
    """校验非法配置拒绝与四层优先级合并；返回非法配置拒绝数，失败抛 CheckError。"""
    base = {
        "c2_origin_host": "127.0.0.1", "c2_port": 8443, "uri_prefix": "/api/v1",
        "ua_token": "0123456789abcdef", "channel_token": "0123456789abcdef",
        "decoy_html": DEFAULT_DECOY_HTML, "log_level": "INFO",
    }
    bad_cases = [
        {**base, "c2_origin_host": "HTTPS://127.0.0.1"},  # 主机含 scheme
        {**base, "c2_port": 70000},                        # 端口越界
        {**base, "uri_prefix": "api/v1"},                  # 前缀无 /
        {**base, "uri_prefix": "/api//v1"},                # 连续斜杠
        {**base, "ua_token": "short"},                     # token 过短
        {**base, "channel_token": ""},                     # 必填 token 缺失
        {**base, "decoy_html": ""},                        # 诱饵为空
        {**base, "log_level": "TRACE"},                    # 日志级别非法
    ]
    rejected = 0
    for case in bad_cases:
        # 任一非法配置未被 handler.validate_config 拒绝即断言失败
        try:
            handler.validate_config(case)
        except handler.ConfigError:
            rejected += 1
    check(rejected == len(bad_cases), "config validation rejects mismatch")
    # 四层合并：命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值
    cli = {"uri_prefix": "/cli"}
    env = {"CSKF_URI_PREFIX": "/env", "CSKF_C2_PORT": "9443"}
    json_obj = {"uri_prefix": "/json", "c2_port": 8443, "log_level": "DEBUG"}
    check(merge_field("uri_prefix", cli, env, json_obj, DEFAULT_URI_PREFIX) == "/cli",
          "CLI precedence")
    check(merge_field("uri_prefix", {}, env, json_obj, DEFAULT_URI_PREFIX) == "/env",
          "environment precedence")
    check(merge_field("uri_prefix", {}, {}, json_obj, DEFAULT_URI_PREFIX) == "/json",
          "JSON precedence")
    check(merge_field("uri_prefix", {}, {}, {}, DEFAULT_URI_PREFIX) == DEFAULT_URI_PREFIX,
          "default precedence")
    check(merge_field("c2_port", {}, env, json_obj, DEFAULT_C2_PORT) == "9443",
          "environment port precedence")
    return rejected


def run_selftest(config: dict[str, Any]) -> None:
    """在 127.0.0.1 回环执行全部场景；断言失败抛 CheckError(E_VERIFY)。"""
    emit_log("INFO", "selftest.begin", EXIT_OK,
             "offline apigw/lambda redirector self-check begin")
    origin = start_origin()
    emit_log("INFO", "origin.listen", EXIT_OK, "loopback origin ready",
             remote_addr=f"127.0.0.1:{origin['server'].server_address[1]}")
    try:
        with patch_connection(origin):
            decoy = config["decoy_html"]
            base_path = config["uri_prefix"].rstrip("/") + "/echo"
            # 拒绝场景：逐项断言诱饵 404、no-store 与零回源
            rejections = [
                ("method", make_event(config, method="OPTIONS")),
                ("path", make_event(config, path="/probe/echo")),
                ("ua", make_event(config, ua_valid=False)),
                ("channel_token", make_event(config, token_valid=False)),
                ("bad_path", make_event(config, path=base_path + "/../secret")),
                ("body_oversize", make_event(config,
                                             body=b"A" * (handler.MAX_REQUEST_BODY_BYTES + 1))),
            ]
            for label, event in rejections:
                reset_hits(origin)
                assert_decoy(handler.handle_event(event, config), decoy, "decoy:" + label)
                check(len(origin["state"]["hits"]) == 0, "decoy:" + label + " must not hit origin")

            # 合法 GET：查询串保留、白名单头复制、Cookie/Authorization 剥离
            reset_hits(origin)
            get_resp = handler.handle_event(
                make_event(config, query="k=v", headers={
                    "cookie": "sid=lab", "authorization": "Bearer lab",
                    "accept": "application/json",
                }), config)
            assert_status(get_resp, 200, "forward:get")
            check(len(origin["state"]["hits"]) == 1, "forward:get must hit origin once")
            hit = origin["state"]["hits"][0]
            check(hit["path"] == base_path + "?k=v", "query string preserved")
            check("accept" in hit["headers"], "whitelisted header copied")
            check("cookie" not in hit["headers"] and "authorization" not in hit["headers"],
                  "sensitive headers stripped")
            check("x-channel-token" not in hit["headers"], "channel token not forwarded")

            # 合法 POST：Base64 请求体解码后原样送达上游
            reset_hits(origin)
            payload = b"\x00\x01\xfflab"
            post_resp = handler.handle_event(
                make_event(config, method="POST", body=payload, is_base64=True), config)
            assert_status(post_resp, 200, "forward:post")
            check(len(origin["state"]["hits"]) == 1, "forward:post must hit origin once")
            check(origin["state"]["hits"][0]["body"] == payload, "base64 body decoded")

            # 上游 500、断连与超 4 MiB 响应：分别断言 500 透传、E_NET 与 E_FRAME
            reset_hits(origin)
            assert_status(handler.handle_event(make_event(config, path=base_path + "/__500"),
                                               config), 500, "origin:500")
            reset_hits(origin)
            drop_resp = handler.handle_event(make_event(config, path=base_path + "/__drop"),
                                             config)
            assert_status(drop_resp, 502, "origin:drop")
            check(error_short(drop_resp) == "E_NET", "origin drop must be E_NET")
            reset_hits(origin)
            big_resp = handler.handle_event(make_event(config, path=base_path + "/__big"),
                                            config)
            assert_status(big_resp, 502, "origin:big")
            check(error_short(big_resp) == "E_FRAME", "oversize response must be E_FRAME")

            # 上游超时：仅在自检内临时缩短超时，结束后恢复常量
            saved_timeout = handler.UPSTREAM_TIMEOUT_SECONDS
            handler.UPSTREAM_TIMEOUT_SECONDS = 0.2
            try:
                reset_hits(origin)
                slow_resp = handler.handle_event(make_event(config, path=base_path + "/__slow"),
                                                 config)
                assert_status(slow_resp, 502, "origin:slow")
                check(error_short(slow_resp) == "E_TIMEOUT", "slow origin must be E_TIMEOUT")
            finally:
                handler.UPSTREAM_TIMEOUT_SECONDS = saved_timeout

            # 配置拒绝与优先级检查，以及显式配置缺失的 E_ARG 分支
            rejects = check_config_cases()
            try:
                read_config_bytes("./cskf-lab-missing.json", True)
                check(False, "explicit missing config must raise E_ARG")
            except CheckError as exc:
                check(exc.code == EXIT_ARG, "explicit missing config code")
    finally:
        # 回环源站无论成功失败都要关闭，避免残留监听端口
        origin["close"]()

    emit_log("INFO", "selftest.ok", EXIT_OK,
             "offline apigw/lambda self-check passed (loopback only, no AWS)")
    sys.stdout.write(
        f"apigw check: c2_origin_host={config['c2_origin_host']} c2_port={config['c2_port']} "
        f"uri_prefix={config['uri_prefix']} log_level={config['log_level']}\n"
        f"rejections: decoy_404={len(rejections)} origin_hits_on_decoy=0\n"
        f"forwarding: get_status=200 post_body_bytes={len(payload)} "
        f"channel_token_forwarded=0\n"
        f"origin behavior: upstream_500=1 net_error=1 oversize_error=1 timeout_error=1\n"
        f"config checks: validation_rejects={rejects} precedence=5 explicit_missing=1\n"
    )
    sys.stdout.write("self-check ok\n")


def main(argv: list[str]) -> int:
    """入口；--help 只打印用法并退出 0，其余加载配置后运行自检并统一处理错误。"""
    try:
        opts = parse_args(argv)
        if opts["help"]:
            usage()
            return EXIT_OK
        config = load_runtime_config(opts)
        run_selftest(config)
        return EXIT_OK
    except CheckError as exc:
        # 受控错误原样透传 code/short/detail；未预期异常只记类型名归 E_INTERNAL(2)
        emit_log("ERROR", "fatal", exc.code, "aborted",
                 err=f"{exc.short}: {exc.detail}")
        sys.stderr.write(f"self-check failed [{exc.short}]: {exc.detail}\n")
        return exc.code
    except Exception as exc:
        emit_log("ERROR", "fatal", EXIT_INTERNAL, "aborted: unexpected exception",
                 err=f"E_INTERNAL: {type(exc).__name__}")
        sys.stderr.write(f"self-check failed [E_INTERNAL]: {type(exc).__name__}\n")
        return EXIT_INTERNAL


if __name__ == "__main__":
    # 使用 sys.exit 返回 D02 退出码；stdout/stderr 已在各写出点 flush
    sys.exit(main(sys.argv[1:]))
```
条件：见卡头前提；`--help` 不读配置直接退出 0；`--selftest` 只运行回环模型，不调用 AWS API、不写磁盘；显式配置缺失或字段非法退出 1，JSON/断言失败退出 3，配置读取权限被拒退出 4，未预期异常兜底退出 2。
检测/噪声：成功自检只产生回环连接、`stderr` JSON Lines 与 `stdout` 摘要；`fatal` 日志只含短码与简短原因，不含配置原文、请求体或 token 值；`stdout` 摘要不是系统遥测。

## 预期行为与失败分支

API Gateway HTTP API 与 Lambda 侧（无进程退出码，以 HTTP 状态、响应头与日志判断）：

| 情况 | 程序行为 | 响应与日志 |
| --- | --- | --- |
| 方法、路径前缀、UA 片段与 `X-Channel-Token` 四项全满足 | 解析并校验事件，只复制白名单头与请求体，以 `HTTPSConnection(<C2_ORIGIN_HOST>, <C2_PORT>, timeout=10)` 转发 | 原样返回上游响应（附 `Cache-Control: no-store`）；访问日志 `status=200` 与 `responseLength`；`request.forward` |
| 方法非 GET/POST（含 HEAD、OPTIONS、PUT、DELETE、PATCH） | `validate_request` 返回 `reason=method`，不读请求体、不回源 | 统一诱饵 404（`text/html; charset=utf-8`、`no-store`）；`request.decoy` |
| `rawPath` 不以 `<URI_PREFIX>` 开头、含 `..` 或非法字符 | `reason=path`/`bad_path`，不回源 | 同上；`request.decoy` |
| UA 缺失或不含 `<UA_TOKEN>`（区分大小写） | `reason=ua`，不回源 | 同上；`request.decoy` |
| `X-Channel-Token` 缺失、格式不符或与 `<CHANNEL_TOKEN>` 不等 | `hmac.compare_digest` 常量时间比较失败，`reason=channel_token`，不回源 | 同上；`request.decoy` |
| 事件结构非法、`isBase64Encoded=true` 但正文非合法 Base64 | `parse_event` 抛 `ValueError`，不回源 | 诱饵 404；`request.decoy` rc=3、`err=E_VERIFY: malformed event or base64` |
| 请求体超过 4 MiB | `reason=body_oversize`，不在 Lambda 内存中继续缓冲 | 诱饵 404；`request.decoy` rc=0 |
| 上游响应超过 4 MiB | 分块读取超限时关闭连接，不发送截断响应 | 502 静态 JSON（`err=E_FRAME`）；`upstream.oversize` |
| 上游连接或读取超过 10 秒 | `socket.timeout`/`TimeoutError` 转 502，不自动重试 | 502 静态 JSON（`err=E_TIMEOUT`）；`upstream.timeout` |
| 上游 DNS、TLS 或连接失败、连接被断开 | `OSError`/`ssl.SSLError`/`http.client.HTTPException` 转 502，不回显异常 | 502 静态 JSON（`err=E_NET`）；`upstream.error` |
| 上游返回 4xx/5xx | 属于已解析响应，按原状态与白名单响应头透传 | 上游状态码；访问日志 `status` 与上游一致 |
| 配置缺失、token 非法或 JSON 损坏 | `lambda_handler` 失败闭锁，不回源、不打印 token | 内置同形诱饵 404；`config.invalid`（rc 1/3/4） |
| Lambda 执行超过 15 秒或上游响应超过约 6 MB | 平台先于 handler 终止调用，不产生自定义错误体 | API Gateway 504/502；CloudWatch `REPORT` 中 `Duration` 接近或超过 15000 ms，应按「对应检测观测」与 502 区分 |
| 请求速率超过 `DefaultRouteSettings` 限流 | API Gateway 直接回 429，不进入 Lambda | 429 且无 `request.decoy`/`request.forward`/`REPORT` 行 |

`selftest.py` 侧（默认回环配置、注入测试 token 时）：

| 情况 | 自检行为 | 退出码与短码 |
| --- | --- | --- |
| `--help` | 只打印用法，不读配置、不监听端口 | 0，`E_OK` |
| 6 个拒绝场景（方法/路径/UA/令牌/路径穿越/请求体超限） | 逐一断言诱饵 404、no-store 与零回源 | 0，`E_OK` |
| 合法 GET/POST、头白名单、Base64 正文 | 断言查询串与正文保留、Cookie/Authorization/`X-Channel-Token` 被剥离 | 0，`E_OK` |
| `/__500`、`/__drop`、`/__big`、`/__slow` | 断言 500 透传、502 `E_NET`、502 `E_FRAME`、502 `E_TIMEOUT` | 0，`E_OK` |
| 配置自检 | 8 组非法配置拒绝、5 项四层优先级、显式配置缺失 1 项 | 0，`E_OK` |
| 未知参数、缺值、字段格式非法、显式配置不存在或为目录、token 缺失 | 不启动自检，输出 `fatal` | 1，`E_ARG` |
| 配置 JSON 语法错误、BOM、非 UTF-8、空文件、顶层非对象、超 1 MiB、字段类型不符、任一断言失败 | 停止自检并输出 `fatal` | 3，`E_JSON` / `E_VERIFY` |
| 配置文件存在但读取权限被拒 | 不启动自检 | 4，`E_PERM` |
| 未预期异常、回环源站监听失败 | 输出 `fatal`，不含配置原文 | 2，`E_INTERNAL` |

按默认配置与测试 token 运行 `python selftest.py --selftest` 时，期望 `stdout` 形如（端口、时间与 token 不打印；写卡时只做静态核对，实际以本地运行为准）：

```text
apigw check: c2_origin_host=127.0.0.1 c2_port=8443 uri_prefix=/api/v1 log_level=INFO
rejections: decoy_404=6 origin_hits_on_decoy=0
forwarding: get_status=200 post_body_bytes=10 channel_token_forwarded=0
origin behavior: upstream_500=1 net_error=1 oversize_error=1 timeout_error=1
config checks: validation_rejects=8 precedence=5 explicit_missing=1
self-check ok
```

`sam validate --lint --template-file template.yaml` 期望退出 0 且无 cfn-lint 错误；`sam build --template-file template.yaml` 期望退出 0 并在 `.aws-sam/build/` 生成部署包。占位符或参数值不合法、模板语法错误时命令非零退出，按输出修正后重跑，校验后删除 `.aws-sam/`。

## 对应检测观测

以下观测点来自 R-C2X-101 需求行、AWS 公开日志口径与库内 [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)（域前置与重定向观测）；本卡为文档核对，**未在 AWS 测试账号部署、未采集真实访问日志或 CloudTrail 事件**，字段名以目标区域与 API Gateway 运行时为准，规则名与阈值**写卡时回填**。

- **API Gateway 访问日志 JSON（主判据）**：本卡 `AccessLogSettings.Format` 只输出 `requestId`、`httpMethod`、`path`、`status`、`responseLength`、`sourceIp` 六个字段，日志写入 `ApiAccessLogGroup`。判据：白名单路径（`<URI_PREFIX>` 前缀 + `GET`/`POST` + 正确 UA 与 `X-Channel-Token`）出现 `status=200` 或上游实际状态，且 `responseLength` 与上游响应长度一致；探测、错误令牌、错误方法返回 `status=404`，`responseLength` 稳定等于 `<DECOY_HTML>` 的 UTF-8 字节数，且没有对应上游调用。访问日志不记录 UA、token、查询串与请求体，因此不能用它判断是哪一层过滤命中；`reason` 只存在于 Lambda 自产 `request.decoy` 日志中。误报：普通站点 404、浏览器 `OPTIONS` 预检、扫描器例行探测与健康检查。
- **404 诱饵占比与同一 `sourceIp` 频率**：按 `sourceIp` 聚合单位时间窗口内的 `status=404` 数量、404/200 比值与 `path` 分布，可发现试错 UA 片段、路径前缀或令牌的枚举行为；正常客户端通常有稳定 `path`、方法、周期与来源。配合 `httpMethod` 分布（大量 `OPTIONS`/`HEAD`/`PUT`）与 `responseLength` 是否恒等于诱饵长度，可区分“过滤命中”与“普通资源不存在”。误报来自公网扫描器、健康检查与 CDN 探针；阈值需按测试账号基线校准，**写卡时回填**。
- **请求体大小与响应大小异常**：访问日志的 `responseLength` 反映诱饵与真实响应的大小差；本卡请求体上限 4 MiB、上游响应上限 4 MiB，超过后分别表现为 `status=404`（诱饵长度）与 `status=502`（短 JSON 长度）。持续出现大 `responseLength`、与固定诱饵长度不符的 404，或同一 `sourceIp` 反复触发 502，应结合 Lambda 日志 `request.decoy`/`upstream.oversize`/`upstream.timeout` 判断是探测、上游故障还是配置不匹配。
- **CloudWatch Lambda 日志与 `REPORT` 行**：`stderr` 的 JSON Lines 事件（`config.loaded`、`request.decoy`、`request.forward`、`upstream.timeout`、`upstream.oversize`、`upstream.error`、`config.invalid`、`fatal`）按 D02 固定字段记录 `ts`/`level`/`component`/`event`/`rc`/`msg` 与可选 `err`/`remote_addr`/`bytes`/`duration_ms`，不含 token、UA 原文、查询串与请求体；`bytes` 为请求体字节数。CloudWatch `REPORT` 行提供 `RequestId`、`Duration`、`Billed Duration`、`Memory Size`、`Max Memory Used`、`Init Duration`（冷启动）。把 `requestId` 与访问日志 `requestId`、`REPORT` 的 `RequestId` 对齐，可区分“404 诱饵（无上游调用）”“上游超时 502（`Duration` 接近 10 秒）”“冷启动噪声（`Init Duration` 明显偏高）”“Lambda 15 秒超时（平台终止，无自定义 502 体）”。`ERROR` 级 `fatal`/`config.invalid` 增多提示部署或 secret 注入异常，不是攻击流量。
- **API Gateway 限流与 AWS WAF 命中**：访问日志或 CloudWatch 指标中 `Count`/`4XXError`/`5XXError`/`Latency` 与 `ThrottlingRateLimit`/`ThrottlingBurstLimit` 触发的 429 可用于识别高频探测（429 不进入 Lambda，因此没有 `request.decoy` 与 `REPORT`）。若在 HTTP API 阶段关联 AWS WAF WebACL，可观测 `RuleId`/`Action`（BLOCK/COUNT）命中与命中规则对应的 `sourceIp`；WAF 403 与本卡诱饵 404 属于不同层，不应混算为“诱饵占比”。误报：合法流量突发触发限流、WAF 通用托管规则误伤，规则名与阈值**写卡时回填**。
- **CloudTrail 配置变更与 IAM 审计**：部署或篡改模板会在 CloudTrail 留下 `APIGateway.CreateApi`/`CreateStage`/`UpdateStage`/`UpdateIntegration`/`DeleteApi`、`Lambda.CreateFunction`/`UpdateFunctionCode`/`UpdateFunctionConfiguration`/`DeleteFunction`、`Logs.CreateLogGroup`/`PutRetentionPolicy`、`IAM.CreateRole`/`AttachRolePolicy` 等事件；访问日志 `AccessLogSettings.Format`、Lambda 环境变量键名与 `VpcConfig` 变更是重点核对项。对比基线模板与 CloudTrail 变更时间线可发现关闭访问日志、放宽 `<URI_PREFIX>`、改动 `CSKF_*` 指向或扩大 IAM 权限的行为。误报来自正常 CI/CD 部署，需按测试账号与变更窗口过滤。
- **回源与主机侧关联**：自有回源应只接受来自本卡 Lambda 出口（或 NAT EIP/VPC 内网）的请求并单独校验身份，不记录 token 值；若回源出现非预期来源直连，说明 `<C2_ORIGIN_HOST>` 暴露或安全组过宽。隔离靶场客户端侧 DNS 查询、TLS SNI 与 HTTP `Host` 均指向自有 HTTP API 端点，可结合 [Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md) 与出口代理/Zeek 日志关联进程；误报来自正常访问同一 AWS 区域 API 的业务流量。
- **ATT&CK 回填**：`T1090.002`（Proxy: External Proxy，<https://attack.mitre.org/techniques/T1090/002/>；HTTP API/Lambda 作为外部跳板隐藏真实回源 `<C2_ORIGIN_HOST>`）、`T1071.001`（Application Layer Protocol: Web Protocols，<https://attack.mitre.org/techniques/T1071/001/>；HTTPS 承载控制通道）。库内 [检测映射](../../C2流量与协议特征/检测映射.md) 的“域前置与重定向”行与 [控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md) 给出观测层分工；本卡专属 CloudWatch Logs Insights 查询、Sigma 规则名与阈值**写卡时回填**。

## 清理与回滚

- **删除测试栈与云资源**：在含替换后参数的临时目录执行 `sam delete --stack-name cskf-lab-apigw-redirector --no-prompts`（AWS SAM CLI 1.100+；或 `aws cloudformation delete-stack --stack-name cskf-lab-apigw-redirector` 并等待 `DELETE_COMPLETE`），随后核对 HTTP API、Lambda 函数、`ApiAccessLogGroup` 日志组与自动创建的执行角色均已删除。复验：从隔离靶场对部署时记录的 API 端点加 `<URI_PREFIX>/probe` 执行 `curl -sS -o /dev/null -w '%{http_code}\n'`，预期连接失败或不再由本卡 Lambda 响应；不要对任何非自有端点执行该命令。
- **轮换与清除 secret**：删除或轮换 `<UA_TOKEN>` 与 `<CHANNEL_TOKEN>` 以及回源侧用于校验的测试密钥；若通过 Secrets Manager 动态引用注入，删除测试 Secret 并撤销对应读取策略。删除临时 `cskf.json`、重定向的 `stderr` 日志、shell 历史中含测试 token 的记录；不得把 token 写入提交记录或卡片。
- **清理本地构建与缓存产物**：删除 `sam build` 生成的 `.aws-sam/`、本地 `samconfig.toml`、临时 `template.yaml`/`handler.py`/`selftest.py` 副本与 `__pycache__/`；核对仓库只保留本卡 Markdown。
- **恢复网络与账号侧配置**：停止按卡搭建的测试回源服务，恢复安全组、NACL、NAT Gateway 与 VPC Endpoint 到测试前状态；若测试期间关联过 AWS WAF WebACL，先解除关联再删除测试 WebACL；导出并分析完访问日志后删除本地日志副本。核对 CloudTrail 中无残留测试资源变更，并确认测试账号不再产生与本项目相关的请求与日志计费。
- **恢复本机测试环境**：`selftest.py` 的回环源站在 `finally` 中关闭，异常退出后可用 `ss -lnt`（Linux）或 `Get-NetTCPConnection -State Listen`（Windows）核对无残留随机端口；清除当前会话临时设置的 `CSKF_CONFIG`、`CSKF_C2_ORIGIN_HOST`、`CSKF_C2_PORT`、`CSKF_URI_PREFIX`、`CSKF_UA_TOKEN`、`CSKF_CHANNEL_TOKEN`、`CSKF_DECOY_HTML`、`CSKF_LOG_LEVEL`（Bash `unset`，PowerShell `Remove-Item Env:CSKF_*`）；清空后运行 `python selftest.py --selftest` 应因缺少 token 退出 1（`E_ARG`），可确认测试值未残留。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)（卡头、代码单元、收尾四节与写入边界）、[写作规范](../../../../../项目文档/写作规范.md)（写法与详尽注释要求）。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02：占位符、四层注入、JSON Lines 字段、退出码 0–4 与依赖基线）、[RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)（R-C2X-101 需求行与交付约定）、[控制通道与远程任务代码卡 README](../README.md)（`重定向器/` 计划路径；本次按限制只写卡文件，未改 README 与交接表）。
- [Worker重定向与诱饵回退](Worker重定向与诱饵回退.md)（R-C2X-100 边缘过滤、诱饵回退与离线自检写法对照）、[nginx与iptables规则](../redirector/nginx与iptables规则.md)（R-C2X-11 自建边缘反代对照）、[协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）、[server/API契约](../server/API契约.md)（R-C2X-D04）。
- [C2流量与协议特征/检测映射](../../C2流量与协议特征/检测映射.md)（域前置与重定向观测）、[控制通道审计隔离与停止条件](../../控制通道审计隔离与停止条件.md)、[控制通道与远程任务 README](../../README.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)（主机侧关联观测）。

### 官方文档、标准与外部核对

| 来源 | 地址 | 核对内容 |
| --- | --- | --- |
| AWS SAM 文档：Template anatomy / Resources | <https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-specification-template-anatomy.html> ；<https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-resource-function.html> ；<https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-resource-httpapi.html> | `Transform: AWS::Serverless-2016-10-31`、`AWS::Serverless::HttpApi`、`AWS::Serverless::Function` 与 `Type: HttpApi` 事件 |
| AWS SAM CLI：`sam validate` / `sam build` / `sam delete` | <https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-validate.html> ；<https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-build.html> ；<https://docs.aws.amazon.com/serverless-application-model/latest/developerguide/sam-cli-command-reference-sam-delete.html> | `--lint`（cfn-lint）与本地构建、删除栈命令口径 |
| API Gateway HTTP API：Payload format 2.0 | <https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-develop-integrations-lambda.html> | `rawPath`、`rawQueryString`、`requestContext.http.sourceIp`、小写 `headers`、`isBase64Encoded` 与 Lambda 响应格式 |
| API Gateway HTTP API：Access logging / Throttling | <https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-logging.html> ；<https://docs.aws.amazon.com/apigateway/latest/developerguide/http-api-throttling.html> | `AccessLogSettings.Format`、`$context.*` 变量与默认路由限流 |
| AWS Lambda：Python 3.12 / Function configuration / VPC | <https://docs.aws.amazon.com/lambda/latest/dg/lambda-python.html> ；<https://docs.aws.amazon.com/lambda/latest/dg/configuration-function-common.html> ；<https://docs.aws.amazon.com/lambda/latest/dg/configuration-vpc.html> | `Runtime: python3.12`、`Timeout`、`MemorySize` 与 VPC 出网前提 |
| AWS Lambda：CloudWatch Logs 与 `REPORT` | <https://docs.aws.amazon.com/lambda/latest/dg/monitoring-cloudwatchlogs.html> | `REPORT` 的 `Duration`/`Billed Duration`/`Init Duration`/`Max Memory Used` 与 `stderr` 采集 |
| IAM：`AWSLambdaBasicExecutionRole` / CloudTrail / WAF / Secrets Manager | <https://docs.aws.amazon.com/aws-managed-policy/latest/reference/AWSLambdaBasicExecutionRole.html> ；<https://docs.aws.amazon.com/awscloudtrail/latest/userguide/cloudtrail-event-reference.html> ；<https://docs.aws.amazon.com/waf/latest/developerguide/logging.html> ；<https://docs.aws.amazon.com/secretsmanager/latest/userguide/retrieving-secrets.html> | 仅 CloudWatch Logs 写权限、配置变更审计、WAF 命中与动态引用注入 |
| Python 文档：`http.client`、`hmac` | <https://docs.python.org/3.12/library/http.client.html> ；<https://docs.python.org/3.12/library/hmac.html> | `HTTPSConnection(host, port, timeout=...)` 与 `hmac.compare_digest` 常量时间比较 |
| RFC Editor：RFC 8259；RFC 9110；RFC 6585 | <https://www.rfc-editor.org/rfc/rfc8259> ；<https://www.rfc-editor.org/rfc/rfc9110> ；<https://www.rfc-editor.org/rfc/rfc6585> | JSON 语法、HTTP 语义与状态码（404/429/502） |
| MITRE ATT&CK：T1090.002；T1071.001 | <https://attack.mitre.org/techniques/T1090/002/> ；<https://attack.mitre.org/techniques/T1071/001/> | 外部代理与 Web 协议承载控制通道的技术编号，仅作出处标注 |

以上官方页面只列作入口与核对依据，页面路径、字段名与命令参数可能随 AWS/Python/SAM CLI 版本调整；本卡未联网抓取、未执行 `sam validate`/`sam build`、未在 AWS 测试账号实测，部署前以目标账号控制台、SAM CLI 帮助输出与区域文档为准。

### 许可

本文与所附 `template.yaml`、`handler.py`、`selftest.py` 示例为项目原创内容，采用 MIT 许可（项目补写，编写日期 2026-12-23）。文中引用的 AWS 产品名称、资源类型、`$context.*` 变量、CloudTrail 事件名、Python 标准库 API、MITRE ATT&CK 编号与 URL 归各自发布方所有，仅作出处标注与事实核对；第三方组件的使用遵守其原许可。示例中的 `lab.test`、`127.0.0.1`、`8443`、`/api/v1`、`cskf-lab-*`、时间戳与测试 token 占位均为隔离靶场示意值，不包含真实域名、公网 IP、令牌、凭据、密钥与主机信息。

取得日期：2026-12-23。
