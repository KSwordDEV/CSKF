# 云 SaaS API 轮询通道（GitHub Gist/Issues、Slack、S3、Notion）

语言/运行时：Python 3.11+（仅标准库，无第三方包） ｜ 平台与架构：Linux/Windows/macOS（x86_64/arm64，纯 Python 跨平台） ｜ 依赖与版本：Python 3.11+ 标准库（`urllib.request`、`ssl`、`json`、`hmac`、`hashlib`、`time`、`random`、`pathlib`） ｜ 前提与权限：仅已授权隔离实验；使用自建的测试账号与私有 Gist、私有仓库 Issue、私有 Slack 频道、私有 S3 桶对象、私有 Notion 数据源；令牌按后端最小权限申请且只经环境变量或未入库配置注入；测试机可出站访问所选后端的官方 API 域名（或仅回环本地 mock） ｜ 动作：轮询所选 SaaS 后端的 JSON 任务（`GET 任务 → 解析 JSON → 执行 → POST/PATCH/PUT 结果`），仅执行 `echo` 或 `--dry-run` 只写本地输出，支持 `ETag`/`If-None-Match` 条件请求、`304`/`204`/`410`/`429 Retry-After`、指数退避与抖动、`time.monotonic()` 单调时钟 ｜ 占位符：`<BACKEND>`、`<API_BASE>`、`<CHANNEL_ID>`、`<SAAS_TOKEN>`、`<POLL_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<OUTPUT_FILE>`、`<LOG_LEVEL>`、`<BUCKET>`、`<CLOUD_REGION>`、`<AWS_ACCESS_KEY_ID>`、`<AWS_SECRET_ACCESS_KEY>` ｜ 证据状态：文档核对

## 用途、边界与五个后端差异

本卡把已授权的云 SaaS 空间当作“信箱式”任务通道演示：控制器把任务 JSON 放进自建私有资源，植入端或实验客户端周期性读取、解析、执行受限动作（本卡只有 `echo` 与 `--dry-run`），再把结果写回同一资源。它借用 [协议与帧格式约定](../协议与帧格式约定.md)（D03）第 7.2、7.3 节的业务字段（任务 `command`/`args`/`timeout_s`，结果 `rc`/`err`/`data`），但不使用 D03 外层信封与 4 字节长度前缀，也不调用 [server/API契约](../server/API契约.md)（D04）的 `/register`、`/poll`、`/result`；配置注入、日志、退出码按 [公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（D02）。差异集中在：任务/结果由各 SaaS 资源的 JSON 内容承载；`session_id` 在日志中固定写空串；S3 用 `PutObject` 覆盖对象而非 POST；Slack 错误常以 HTTP 200 + `ok:false` 返回；这些均在代码注释中对应。

**不要用于未授权的第三方服务。** 只有自建测试账号、自有私有空间和已获书面授权的实验环境才可使用轮询行为。把第三方 SaaS 当作 C2 通道常违反其服务条款与可接受使用政策，结果是被限流、禁用令牌、封禁应用或账号，且服务端审计日志与工作区管理员都能看到调用来源、令牌标识、资源变更与时间；本卡不提供隐藏归属、滥用他人账号或规避审计的做法。

各后端的最小权限建议（多申请一个写权限都会扩大被滥用后的影响面）：

| 后端 | 最小权限/作用域 | 说明 |
| --- | --- | --- |
| GitHub Gist | classic token 的 `gist`，或 fine-grained token 仅对自有 Gist 授予 Gists 读写 | 读任务与写回结果需要写；不要授予仓库、组织或其它无关 scope |
| GitHub Issues | fine-grained token 仅对测试仓库授予 Issues 读写；必须用 classic token 时才用 `repo` | 读取 Issue 列表需读，贴结果评论需写；私有仓库权限不足时 GitHub 可能返回 404 而非 403 |
| Slack | bot token（`xoxb-` 类，本卡不写前缀）：公有频道 `channels:history`，私有频道 `groups:history`，发消息 `chat:write` | bot 只拉进测试频道；结果消息以 `CSKF_RESULT ` 开头；不要用用户 token 或 `chat:write.public` |
| Amazon S3 | IAM 策略只允许对测试桶的单个对象键授予 `s3:GetObject` 与 `s3:PutObject` | 不要授予 `s3:*` 或整桶写；对象用 SSE-KMS 时另需 KMS 权限；测试用独立访问密钥 |
| Notion | 连接只授权读取测试数据源/页面并开启插入评论能力 | 评论能力默认关闭，未开启时 `POST /comments` 返回 403；只把测试数据源和页面共享给连接，不共享整个工作区 |

五个适配器（`<BACKEND>` 取值）的端点、鉴权与分页/限流差异：

| 后端（`<BACKEND>`） | 端点（`<API_BASE>` + 路径） | 鉴权头 | 分页、增量与条件请求 | 限流与典型错误 |
| --- | --- | --- | --- | --- |
| `github_gist` | `GET /gists/{<CHANNEL_ID>}`；`PATCH /gists/{<CHANNEL_ID>}` | `Authorization: Bearer <SAAS_TOKEN>`、`Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2026-03-10` | 单个 Gist 无分页；`files["task.json"].content` 承载任务，结果用 PATCH 覆盖同一文件；响应带 `ETag`，下一轮带 `If-None-Match`，未变返回 `304`；单文件 >1 MB 或文件数 >300 时 `truncated:true` | 主限流按身份类型分档，响应头 `x-ratelimit-limit/remaining/reset` 为准；`304` 不计主限流；次级限流可能返回 `403`/`429` 并带 `Retry-After`；401 令牌失效，403 权限或次级限流 |
| `github_issues` | `GET /repos/{owner}/{repo}/issues?state=open&per_page=20&sort=updated&direction=desc`；`POST /repos/{owner}/{repo}/issues/{number}/comments` | 同上 | Issue 列表 `per_page` 最大 100（本卡 20）；结果以评论追加；每页响应若带 `ETag` 则下一轮条件请求，服务端若忽略并返回 `200` 照常解析；跳过带 `pull_request` 键的条目 | 与 Gist 共用令牌级限流；写评论要求 Issues 写权限；404 可能来自无权限的私有仓库 |
| `slack` | `GET /conversations.history?channel=…&limit=20[&oldest=…]`；`POST /chat.postMessage` | `Authorization: Bearer <SAAS_TOKEN>` | 游标分页用 `response_metadata.next_cursor`，时间分页用 `oldest`/`latest` 与 `has_more`（单页最多 100 条）；本卡用 `oldest=上次最大 ts` 增量，不依赖 ETag | 按“方法×工作区×应用”分 Tier 1–4（history 属 Tier 3，约 50+ 次/分；`chat.postMessage` 每频道约 1 条/秒并受工作区每分钟数百条限制）；`429 Retry-After` 与 HTTP 200 的 `ok:false,error:"ratelimited"` 都要退避；`missing_scope`/`not_in_channel` 为权限问题 |
| `s3` | `GET /{<BUCKET>}/{key}`（GetObject）；`PUT /{<BUCKET>}/{key}`（PutObject） | `Authorization: AWS4-HMAC-SHA256 …`、`Host`、`x-amz-date`、`x-amz-content-sha256`（由 `<AWS_ACCESS_KEY_ID>` 与 `<AWS_SECRET_ACCESS_KEY>` 现算，`<SAAS_TOKEN>` 不用于 S3） | 单对象无分页；GetObject 支持 `If-None-Match`，ETag 未变返回 `304`；写回用 `PutObject` 覆盖同一键并带 `If-Match` 防止并发改写（`412`）；`ListObjectsV2` 才有 `ContinuationToken`/`NextContinuationToken`（`MaxKeys` 最大 1000），本卡不调用 | 不按应用令牌分级，按桶/前缀请求速率与账号配额限流，超限返回 `503 SlowDown`；`403 AccessDenied` 为 IAM/签名问题；SSE-KMS 缺 KMS 权限也表现为 403 |
| `notion` | `POST /data_sources/{<CHANNEL_ID>}/query`；`POST /comments` | `Authorization: Bearer <SAAS_TOKEN>`、`Notion-Version: 2026-12-01`、`Content-Type: application/json` | 查询体 `page_size`（1–100）与 `start_cursor`；响应 `results`/`has_more`/`next_cursor`，游标不透明、原样回传；任务 JSON 放在页面标题属性（2026-12-01 起未指定 `filter_properties` 时只返回标题属性）；结果写为页面评论（`rich_text` 每项 ≤2000 字符、最多 100 项） | 每连接每 60 秒窗口 180 次（Business/Enterprise 600 次），另有工作区共享额度；超出返回 `429` + `Retry-After`；`529 service_overload` 同样退避重试；`403` 常见于未开启评论能力 |

## 统一抽象、条件请求与单调时钟

`SaasBackend` 是最小抽象基类，只有两个公开动作：`fetch_task()` 返回 `FetchResult(kind="task"|"none"|"not_modified"|"gone")`，`post_result(task, result_obj)` 写回结果。五个子类只负责各自请求格式、鉴权头、响应解析与错误码映射；重试、退避、限流等待、日志格式都在基类 `_send()` 与客户端 `SaasPollClient` 中统一。

- **ETag 缓存**：只保存在内存，键为 `后端|空间|资源`；支持条件请求的 Gist、Issues、S3 在 `200` 后记录 `ETag`，下一轮带 `If-None-Match`，收到 `304 Not Modified` 即“本轮无新任务”，不解析体、不计结果、继续按间隔休眠。Gist/S3 的结果写回会改变对象内容，因此写回后更新/删除该缓存键，下一轮重新判定。Slack 与 Notion 官方文档未给 ETag 条件请求，分别用 `oldest ts` 增量与 `start_cursor` 翻页，并保留进程内 `handled` 任务 ID 集合防止重复执行。
- **状态处理**：`204` 与 `304` 都表示无新任务；`410 Gone`（资源被删除或永远不可用）与 `404` 都退出 1（`E_NOT_FOUND`）；`401` 退出 4（`E_AUTH`）；`403` 按权限不足退出 4（`E_PERM`），但若带 `Retry-After` 或 `x-ratelimit-remaining: 0` 则识别为 GitHub 次级限流而重试；`422`、`412`、`413`、其它 `3xx/4xx` 分别映射为 `E_VERIFY`/`E_FRAME` 等退出 3。
- **重试矩阵**：只读请求（GET 与 Notion 查询 POST）在超时/网络错误、`429` 或限流 `403`、`5xx`（含 `529`）时最多尝试 3 次；写请求（Gist PATCH、Issue 评论 POST、Slack 消息 POST、S3 PUT、Notion 评论 POST）只在 `429` 或 Slack `ratelimited` 时等待后重试，网络超时与 `5xx` 不重发，避免服务端已写入造成重复结果。重定向不自动跟随（避免 `Authorization` 被带到其它主机），按 `E_VERIFY` 失败。
- **等待策略**：优先 `Retry-After` 十进制秒（封顶 300 秒）；其次 GitHub 的 `x-ratelimit-remaining: 0` 加 `x-ratelimit-reset`（UTC 纪元秒，仅此换算用挂钟 `time.time()`）；都没有时用指数退避加抖动：第 1 次约 2 s、第 2 次约 4 s……上限 60 s，再叠加 ±25% 抖动。测试写请求遇 `429` 也遵循同一上限。
- **`GetTickCount64` 等价单调时钟**：轮询间隔（`<POLL_INTERVAL> ×（1 ± <JITTER>/100）`）、退避、休眠截止点全部用 `time.monotonic()` 的毫秒差计算（语义对应 Windows `GetTickCount64` 的只增不减毫秒计数），不读系统挂钟。原因是挂钟会被 NTP 校时、手动改时间或夏令时跳变，导致休眠变负、变长或轮询周期异常；单调时钟只表示“经过了多久”。唯一需要挂钟的地方是服务端返回的 Unix 纪元秒 `x-ratelimit-reset` 换算。
- **任务与结果形状**：任务对象 `{"v":1,"tid":"<16位小写十六进制>","command":"echo","args":["a","b"],"timeout_s":30}`；`v`、`tid`、`args`、`timeout_s` 可省略（`v` 默认 1，`tid` 由后端/空间/资源标识 SHA-256 派生前 16 位十六进制，`args` 默认 `[]` 且最多 32 项、每项 ≤512 UTF-8 字节且不含换行，`timeout_s` 1–3600 默认 30，仅校验记录，本卡不创建子进程）。结果对象 `{"v":1,"type":"result","tid":"…","rc":0,"err":"E_OK","data":"a b","ts":1797897602500}`。只有 `command="echo"` 被执行；其它命令回 `rc=1`、`err=E_ARG` 的拒绝结果，不执行系统调用。
- **各后端的承载位置**：Gist 为 `task.json` 文件内容（结果 PATCH 覆盖同一文件）；Issues 为 Issue 正文纯 JSON（结果追加评论）；Slack 消息文本以 `CSKF_TASK ` 开头携带任务 JSON（结果消息以 `CSKF_RESULT ` 开头）；S3 为对象体（结果 PUT 覆盖同一对象）；Notion 为页面标题属性中的 JSON 文本（结果写为页面评论，超 2000 字符自动分片）。
- **进程内去重与至少一次语义**：`handled` 集合只存在内存，退出即失效。Gist 与 S3 的结果覆盖了原任务对象，重启后读到 `type:"result"` 且无 `command` 会判为无任务；Issues 评论、Notion 评论、Slack 历史消息不会移除原任务，重启后可能再次读到同一任务（至少一次投递），需要控制器在读取结果后关闭 Issue、归档页面或按 `tid` 去重。

## 占位符、配置注入与示例文件

D02 已有占位符沿用其类型、校验与环境变量命名；带“本卡补充”的占位符按 D02 同一规则在卡内声明，D02/D18 表登记由维护者合并。所有默认值只用于回环或隔离实验，不是可部署配置。

| 占位符 | 类型与默认值 | JSON 字段 | 环境变量 | 说明 |
| --- | --- | --- | --- | --- |
| `<BACKEND>`（本卡补充） | enum，默认 `github_gist` | `backend` | `CSKF_BACKEND` | `github_gist`、`github_issues`、`slack`、`s3`、`notion` |
| `<API_BASE>` | url，默认按后端取官方 API 基址（Gist/Issues `https://api.github.com`，Slack `https://slack.com/api`，S3 `https://s3.<CLOUD_REGION>.amazonaws.com`，Notion `https://api.notion.com/v1`），不带末尾 `/` | `api_base` | `CSKF_API_BASE` | 绝对 `https`；明文 `http` 仅允许 `127.0.0.1`、`::1`、`localhost` 本地 mock；不得含 userinfo、查询串或片段 |
| `<CHANNEL_ID>`（本卡补充） | string，默认 `cskf-lab-channel`，1–128 字符 `[A-Za-z0-9._:/-]` | `channel_id` | `CSKF_CHANNEL_ID` | 语义按后端：Gist ID / `owner/repo` / Slack 频道 ID / S3 对象键 / Notion 数据源 ID；不得含 `..` 或 `//` |
| `<SAAS_TOKEN>`（本卡补充） | secret，无默认（必填，16–512 字符 `[A-Za-z0-9._~-]`） | `saas_token` | `CSKF_SAAS_TOKEN` | 仅环境变量或未入库配置；不设命令行参数、不入日志；S3 后端不使用 |
| `<POLL_INTERVAL>`（本卡补充） | uint32 秒，默认 `60`（1–86400） | `poll_interval` | `CSKF_POLL_INTERVAL` | 实际间隔 = 本值 ×（1 ± `<JITTER>`/100） |
| `<JITTER>` | int 百分比，默认 `20`（0–90） | `jitter` | `CSKF_JITTER` | 0 为固定周期；上限 90 保证下界不低于 10% |
| `<MAX_FRAME>` | uint32 字节，默认 `1048576`（1024–4194304） | `max_frame` | `CSKF_MAX_FRAME` | 单个请求体、响应体、任务与结果内容上限；超限 `E_FRAME` 退出 3 |
| `<OUTPUT_FILE>` | path，默认 `./out/result.bin`，≤260 字符 | `output_file` | `CSKF_OUTPUT_FILE` | 写入 `echo` 成功时的输出文本；不得含 `..` 路径段；父目录不存在时创建 |
| `<LOG_LEVEL>` | enum，默认 `INFO`（`DEBUG`/`INFO`/`WARN`/`ERROR`） | `log_level` | `CSKF_LOG_LEVEL` | 低于该级别的日志不写；日志固定到 `stderr` |
| `<BUCKET>` | string，默认 `cskf-lab-bucket`（3–63 位小写 `[a-z0-9.-]`，非 IP 形式） | `bucket` | `CSKF_BUCKET` | 仅 S3 使用 |
| `<CLOUD_REGION>` | string，默认 `us-east-1`（`^[a-z]{2}-[a-z]+-[0-9]$`） | `cloud_region` | `CSKF_CLOUD_REGION` | 仅 S3 使用，参与 SigV4 签名范围与默认基址 |
| `<AWS_ACCESS_KEY_ID>`（本卡补充） | string，无默认（16–128 位大写字母数字） | `aws_access_key_id` | `CSKF_AWS_ACCESS_KEY_ID` | 仅 S3 使用；可视为标识，不设命令行参数 |
| `<AWS_SECRET_ACCESS_KEY>`（本卡补充） | secret，无默认（16–128 字符 `[A-Za-z0-9+/=_-]`） | `aws_secret_access_key` | `CSKF_AWS_SECRET_ACCESS_KEY` | 仅 S3 使用；只从环境变量或未入库配置读取，不设命令行参数、不入日志 |

另有本卡程序自定义（非 D02 占位符）的命令行参数：`--config`、`--backend`、`--api-base`、`--channel-id`、`--poll-interval`、`--jitter`、`--max-frame`、`--output-file`、`--log-level`、`--max-polls`（完成 N 轮后退出 0，0 为持续轮询）、`--timeout`（单次 HTTP 超时 1–120 秒，默认 15）、`--dry-run`、`--selftest`、`--help`。配置优先级为 `命令行 > CSKF_* 环境变量 > JSON 字段 > 默认值`；配置文件路径为 `--config > CSKF_CONFIG > ./cskf.json`，显式指定但不存在退出 1（`E_ARG`），默认路径不存在则跳过文件层；JSON 拒绝 BOM、重复键、`NaN/Infinity`，字段类型不符或环境变量整数解析失败退出 3（`E_JSON`/`E_VERIFY`）。

配置示例（`cskf.json`，合法 JSON，示例值均为虚构；`saas_token` 与 `aws_secret_access_key` 留空表示不在该文件提供，运行时由环境变量注入）：

```json
{
  "backend": "github_gist",
  "api_base": "https://api.github.com",
  "channel_id": "0123456789abcdef0123456789abcdef",
  "poll_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "output_file": "./out/result.bin",
  "log_level": "INFO",
  "bucket": "cskf-lab-bucket",
  "cloud_region": "us-east-1",
  "saas_token": "",
  "aws_access_key_id": "",
  "aws_secret_access_key": ""
}
```
条件：仅用于已授权的隔离实验或本地 mock；含真实令牌的配置文件不得入库，运行前用 `CSKF_SAAS_TOKEN`（S3 用 `CSKF_AWS_ACCESS_KEY_ID`、`CSKF_AWS_SECRET_ACCESS_KEY`）临时注入，或放在不入库的临时目录并在结束时删除。
检测/噪声：该文件只是本地配置，本身不产生网络流量；若磁盘上留有含令牌的副本，文件审计或备份可能看到明文，需用后删除并检查权限。配置 JSON 可用 `jq -e . cskf.json` 校验。

日志输出到 `stderr`（每行一个 JSON 对象，字段按 D02 第 4 节：`ts`、`level`、`component` 固定为 `saas-poll`、`event`、`session_id` 固定 `""`、`task_id`、`rc`、`msg`，可选 `err`、`remote_addr`、`bytes`、`duration_ms`）；`config.loaded` 把令牌字段写成 `***`，不输出 `Authorization` 头、请求体、令牌与 S3 签名。示例（时间戳、ID 与字节数为虚构值）：

```jsonl
{"ts":"2026-12-22T08:00:00.123Z","level":"INFO","component":"saas-poll","event":"config.loaded","session_id":"","task_id":"","rc":0,"msg":"backend=github_gist channel_id=cskf-lab-channel poll_interval=60s jitter=20% max_frame=1048576 timeout=15.0s dry_run=False saas_token=*** aws_secret_access_key=***"}
{"ts":"2026-12-22T08:00:00.456Z","level":"INFO","component":"saas-poll","event":"task.recv","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"task parsed from github_gist/task.json: command=echo args=2","bytes":132}
{"ts":"2026-12-22T08:00:00.701Z","level":"INFO","component":"saas-poll","event":"result.sent","session_id":"","task_id":"0f1e2d3c4b5a6978","rc":0,"msg":"result written to gist task.json: task_rc=0 task_err=E_OK","remote_addr":"api.github.com:443","bytes":148,"duration_ms":212}
{"ts":"2026-12-22T08:00:36.910Z","level":"INFO","component":"saas-poll","event":"poll.not_modified","session_id":"","task_id":"","rc":0,"msg":"gist not modified (304); no new task","remote_addr":"api.github.com:443","bytes":0,"duration_ms":190}
```
条件：只在已授权实验中将 `stderr` 重定向到受控文件；日志文件仅当前用户可读写，不提交，不复制作证据原样入库。
检测/噪声：日志是本机自产记录，不是服务端遥测；排查按 `event`（`task.recv`、`result.sent`、`poll.not_modified`、`request.rate_limited`、`request.backoff`、`task.rejected`、`fatal`）与 `rc` 过滤，`err` 只含短码与简短原因。

## 代码单元：完整可运行单文件

下面代码块是完整可运行的 Python 3.11+ 单文件，保存为 `云SaaS轮询.py`（UTF-8 无 BOM）；不依赖卡外自定义文件、第三方包或二进制。每段中文注释说明用途、参数、分支与失败处理；`--selftest` 只用本地 `MockTransport` 与假单调时钟，不联网、不访问真实 SaaS。

```python
#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# cskf-saas-poll.py — R-C2X-09 云 SaaS API 轮询通道（公开教学/授权隔离环境演示）
#
# 用途：轮询已获授权的自建/私有 SaaS 空间里的 JSON 任务，本地只执行 echo（不回显则 dry-run），
#       再把结果写回同一空间。支持 GitHub Gist、GitHub Issues、Slack、Amazon S3、Notion 五个后端适配器。
# 输入：命令行、CSKF_* 环境变量、JSON 配置文件（--config > CSKF_CONFIG > ./cskf.json）与编译默认值。
#       <SAAS_TOKEN> 只从 CSKF_SAAS_TOKEN 或未入库配置的 saas_token 读取，不接受命令行参数、不写日志。
# 输出：stderr 上的 D02 JSON Lines 日志；可选 echo 输出写入 <OUTPUT_FILE>；进程退出码 0–4。
# 依赖：Python 3.11+ 标准库（urllib.request、json、ssl、hmac、hashlib、time 等），无第三方包。
# 安全：仅允许 https 的 API 基址；明文 http 只允许 127.0.0.1/::1/localhost 本地 mock。
#       不跟随 HTTP 重定向（避免 Authorization 被带到其它主机）；不执行任意系统命令、不创建子进程；
#       本卡未对真实云服务实测，--selftest 只用本地 MockTransport 与假时钟验证逻辑。
#
# 本文件与 D03 自研信封（v/type/sid/tid/...）不同：任务与结果业务字段借用 D03 §7.2/§7.3 的
# command/args/timeout_s 与 rc/err/data，但外层由各 SaaS 资源承载；配置、日志、退出码按 D02。

from __future__ import annotations

import abc
import dataclasses
import datetime as _dt
import hashlib
import hmac
import http.client
import io
import json
import os
import random
import re
import socket
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Optional, Sequence, TextIO

# ---------------------------------------------------------------------------
# 一、常量与占位符默认值（D02：源码不写真实地址、账号、令牌；默认只用于隔离靶场/本地 mock）
# ---------------------------------------------------------------------------

COMPONENT = "saas-poll"                      # D02 日志 component 短名
PROTO_VERSION = 1                            # 任务/结果业务对象版本；≠1 返回 E_VERSION
GITHUB_API_VERSION = "2026-03-10"            # GitHub REST 版本头，官方示例值（2026-12-22 核对）
NOTION_VERSION = "2026-12-01"                # Notion-Version 必填头，官方当前最新（2026-12-22 核对）
USER_AGENT = "CSKF-Lab-SaaSPoll/1.0"         # 明确的实验 UA，便于授权方在访问日志中识别
DEFAULT_CONFIG_FILE = "./cskf.json"          # 对应 CSKF_CONFIG_DEFAULT
MAX_CONFIG_BYTES = 1024 * 1024               # D02：配置文件 ≤1 MiB

# 后端枚举与官方 API 基址（官方服务基址不是攻击者基础设施；实际运行请用自建测试账号的私有空间）。
BACKENDS = ("github_gist", "github_issues", "slack", "s3", "notion")
DEFAULT_BACKEND = "github_gist"
# <API_BASE> 在本卡按后端取默认基址；显式配置时以配置为准，末尾不带 "/"。
# S3 的默认基址随 <CLOUD_REGION> 变化，在 resolve_api_base() 中拼接。
DEFAULT_API_BASES = {
    "github_gist": "https://api.github.com",
    "github_issues": "https://api.github.com",
    "slack": "https://slack.com/api",
    "notion": "https://api.notion.com/v1",
}

# S3 SigV4 常量：空请求体的 SHA-256，用于 GET 的 x-amz-content-sha256。
EMPTY_SHA256 = hashlib.sha256(b"").hexdigest()
S3_SERVICE = "s3"

# 轮询与重试参数（不是占位符）：重试上限固定为 3 次，退避基数 2 s、上限 60 s，
# Retry-After 最大等待 300 s（防止服务端异常头导致进程无限挂起）。
MAX_REQUEST_ATTEMPTS = 3
BACKOFF_BASE_MS = 2000
BACKOFF_CAP_MS = 60000
MAX_RETRY_AFTER_S = 300
SLEEP_SLICE_MS = 200.0                       # 单调时钟休眠切片，便于 Ctrl+C 及时退出

# 任务字段约束（借用 D03 §7.2 业务字段；与 D03 外层信封无关）。
COMMAND_RE = re.compile(r"^[A-Za-z0-9_.-]{1,128}$")
TID_RE = re.compile(r"^[0-9a-f]{16}$")
MAX_TASK_ARGS = 32
MAX_ARG_UTF8_BYTES = 512
DEFAULT_TIMEOUT_S = 30

# 校验用正则（D02 风格：限定字符集与长度，拒绝控制字符与路径穿越）。
CHANNEL_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,128}$")
BUCKET_RE = re.compile(r"^[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]$")
REGION_RE = re.compile(r"^[a-z]{2}-[a-z]+-[0-9]$")
TOKEN_RE = re.compile(r"^[A-Za-z0-9._~-]{16,512}$")
AWS_AK_RE = re.compile(r"^[A-Z0-9]{16,128}$")
AWS_SK_RE = re.compile(r"^[A-Za-z0-9+/=_-]{16,128}$")
GITHUB_REPO_RE = re.compile(r"^[A-Za-z0-9._-]+/[A-Za-z0-9._-]+$")
LOG_LEVELS = {"DEBUG": 10, "INFO": 20, "WARN": 30, "ERROR": 40}

# 配置文件中允许出现的键（D02 全表 + 本卡新增字段 + 本卡使用的 D02 字段）。
KNOWN_CONFIG_KEYS = {
    "backend", "api_base", "channel_id", "saas_token", "poll_interval", "jitter", "max_frame",
    "output_file", "log_level", "bucket", "cloud_region", "aws_access_key_id", "aws_secret_access_key",
    "max_polls", "timeout_s",
    # D02 其它已知字段：读到也不告警，避免把公共 cskf.json 里的无关键误报为未知。
    "c2_host", "c2_port", "uri", "beacon_interval", "max_chunk", "frame_encoding", "lease_seconds",
    "max_attempts", "auth_token", "session_id", "task_id", "tls_ca", "tls_cert", "tls_key",
    "tls_pin_sha256", "insecure", "log_file", "shellcode_file", "payload_pe", "host_exe", "dll_path",
    "target_host", "target_ip", "port", "target_pid", "domain", "dns_server", "proxy_url",
    "listen_host", "local_port", "service_name", "reg_path", "schtask_name", "queue_url", "topic",
}


# ---------------------------------------------------------------------------
# 二、错误模型与 D02 日志（JSON Lines 到 stderr；脱敏：不打印令牌、Authorization、请求体内容）
# ---------------------------------------------------------------------------

class CsKfError(Exception):
    """带 D02 退出码（0–4）与错误短码（E_*）的受控错误；main 统一记日志并按 rc 退出。"""

    def __init__(self, rc: int, err: str, msg: str, detail: str = ""):
        super().__init__(msg)
        self.rc = rc
        self.err = err
        self.msg = msg
        self.detail = detail

    def err_field(self) -> str:
        # D02 第 4 节：err 写成 "E_短码: 简短原因"，不写令牌与载荷。
        return f"{self.err}: {self.detail}" if self.detail else self.err


def rc_for_err(err: str) -> int:
    """D02 第 5.1/5.2 节：短码到退出码分类（0 成功、1 参数、2 网络/远端、3 校验、4 权限）。"""
    if err == "E_OK":
        return 0
    if err in ("E_ARG", "E_NOT_FOUND"):
        return 1
    if err in ("E_NET", "E_TIMEOUT", "E_RATE_LIMIT", "E_INTERNAL"):
        return 2
    if err in ("E_VERIFY", "E_FRAME", "E_JSON", "E_VERSION", "E_TYPE", "E_FRAG"):
        return 3
    if err in ("E_PERM", "E_AUTH"):
        return 4
    return 3


class TransportError(Exception):
    """传输层失败（无 HTTP 响应）：code 取 E_NET / E_TIMEOUT / E_VERIFY。"""

    def __init__(self, code: str, detail: str):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def utc_now_ms_str() -> str:
    """D02 ts：RFC 3339 UTC 毫秒时间戳，固定以 Z 结尾（不写本地时区）。"""
    now = _dt.datetime.now(_dt.timezone.utc)
    return now.strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def unix_now_ms() -> int:
    """任务/结果对象里的 Unix 毫秒 ts（只用于协议时间戳，不用于计时/退避）。"""
    return int(time.time() * 1000)


def one_line(text: str, limit: int = 256) -> str:
    """日志 msg ≤256 字符且不含换行；按字符截断，避免把多行内容带进单行 JSONL。"""
    out = "".join(" " if ch in "\r\n" else ch for ch in str(text))
    return out[:limit]


class Logger:
    """D02 第 4 节 JSON Lines 日志器：按 level 过滤，输出到 stderr，每行一个紧凑 JSON 对象。"""

    def __init__(self, level: str = "INFO", stream: Optional[TextIO] = None):
        self.threshold = LOG_LEVELS.get(level.upper(), LOG_LEVELS["INFO"])
        self.stream = stream if stream is not None else sys.stderr

    def enabled(self, level: str) -> bool:
        return LOG_LEVELS.get(level, 100) >= self.threshold

    def log(self, level: str, event: str, rc: int, msg: str, *, task_id: str = "",
            err: Optional[str] = None, remote_addr: Optional[str] = None,
            bytes_: Optional[int] = None, duration_ms: Optional[int] = None) -> None:
        if not self.enabled(level):
            return
        rec: dict[str, Any] = {
            "ts": utc_now_ms_str(),
            "level": level,
            "component": COMPONENT,
            "event": event,
            "session_id": "",          # SaaS 通道无 D03 sid，按 D02 固定写空串（本卡声明）
            "task_id": task_id if TID_RE.match(task_id or "") else "",
            "rc": int(rc),
            "msg": one_line(msg),
        }
        # 可选字段不适用时省略，不写 null 占位。
        if err:
            rec["err"] = one_line(err, 512)
        if remote_addr:
            rec["remote_addr"] = remote_addr
        if bytes_ is not None and bytes_ >= 0:
            rec["bytes"] = int(bytes_)
        if duration_ms is not None and duration_ms >= 0:
            rec["duration_ms"] = int(duration_ms)
        line = json.dumps(rec, ensure_ascii=False, separators=(",", ":"))
        self.stream.write(line + "\n")
        self.stream.flush()


# ---------------------------------------------------------------------------
# 三、单调时钟（GetTickCount64 等价物）：轮询间隔、退避、等待全部用单调时间
# ---------------------------------------------------------------------------

class MonoClock:
    """生产时钟：time.monotonic() 提供只增不减的单调秒数，语义对应 Windows GetTickCount64。

    为什么不用挂钟 time.time()：系统对时（NTP）或用户改时间会让两次读数差为负或突然跳变，
    导致休眠变长/变短、退避失真、轮询节奏异常；单调时钟不受系统时间调整影响，适合测“经过了多久”。
    唯一的挂钟用途是解析服务端 x-ratelimit-reset（它本身是 Unix 纪元秒），在 choose_retry_delay_ms 中换算。
    """

    def now_ms(self) -> float:
        return time.monotonic() * 1000.0

    def sleep_ms(self, ms: float) -> None:
        # 按 ≤200 ms 分片睡到单调截止点；KeyboardInterrupt（Ctrl+C）会立即打断并向上传播。
        deadline = self.now_ms() + max(0.0, ms)
        while True:
            remain = deadline - self.now_ms()
            if remain <= 0:
                break
            time.sleep(min(remain, SLEEP_SLICE_MS) / 1000.0)


class FakeClock:
    """自检用假单调时钟：记录每次休眠毫秒并推进虚拟时间，不真实等待、不联网。"""

    def __init__(self) -> None:
        self.t_ms = 1000.0
        self.sleeps: list[float] = []

    def now_ms(self) -> float:
        return self.t_ms

    def sleep_ms(self, ms: float) -> None:
        self.sleeps.append(ms)
        self.t_ms += ms


def compute_poll_delay_ms(interval_s: int, jitter_pct: int, rng: random.Random) -> int:
    """轮询休眠：interval × (1 ± jitter/100)。

    jitter 在 [-jitter, +jitter] 百分比内均匀取整数，避免固定周期形成明显节律；
    jitter=0 时为精确 interval 秒；jitter 上限 90 保证下界至少 10%。
    """
    base_ms = interval_s * 1000
    if jitter_pct <= 0:
        return base_ms
    delta = rng.randint(-jitter_pct, jitter_pct)
    ms = base_ms * (100 + delta) // 100
    return max(ms, base_ms // 10)


def backoff_ms(attempt: int, rng: random.Random, base_ms: int = BACKOFF_BASE_MS,
               cap_ms: int = BACKOFF_CAP_MS) -> int:
    """指数退避 + 抖动：第 1 次约 base、第 2 次约 2×base……上限 cap，再叠加 ±25% 抖动。

    attempt 从 1 开始；指数部分先封顶 cap，加抖动后再夹到 [100, cap]，防止重试同步重放。
    """
    exp = min(cap_ms, base_ms * (1 << max(0, min(attempt - 1, 10))))
    pct = rng.randint(-25, 25)
    jittered = exp * (100 + pct) // 100
    return max(100, min(cap_ms, jittered))


def parse_retry_after(headers: Mapping[str, str]) -> Optional[int]:
    """解析 Retry-After：只接受“十进制整数秒”，0–300 原样/封顶；HTTP-date 形式不解析，返回 None。"""
    raw = (headers.get("retry-after") or "").strip()
    if not raw or len(raw) > 10 or not raw.isdigit():
        return None
    sec = int(raw)
    return min(sec, MAX_RETRY_AFTER_S)


def choose_retry_delay_ms(headers: Mapping[str, str], attempt: int, rng: random.Random,
                          wall_now_s: Callable[[], float] = time.time) -> tuple[int, str]:
    """决定本次限流/错误后的等待毫秒与依据：Retry-After > x-ratelimit-reset > 指数退避。"""
    ra = parse_retry_after(headers)
    if ra is not None:
        return ra * 1000, "retry-after"
    # GitHub 主限流耗尽：x-ratelimit-remaining: 0，x-ratelimit-reset 为 UTC 纪元秒。
    if (headers.get("x-ratelimit-remaining") or "").strip() == "0":
        reset = (headers.get("x-ratelimit-reset") or "").strip()
        if reset.isdigit():
            delta = int(reset) - int(wall_now_s())
            if delta >= 1:
                return min(delta, MAX_RETRY_AFTER_S) * 1000, "x-ratelimit-reset"
    return backoff_ms(attempt, rng), "backoff"


# ---------------------------------------------------------------------------
# 四、配置加载、合并与校验（D02 第 2、3 节：命令行 > CSKF_* > JSON 字段 > 默认值）
# ---------------------------------------------------------------------------

@dataclass
class Config:
    backend: str = DEFAULT_BACKEND
    api_base: str = ""                         # 空串表示尚未解析；最终由 resolve_api_base() 补齐
    channel_id: str = "cskf-lab-channel"
    poll_interval: int = 60                    # 秒，1–86400；实际间隔 = poll_interval × (1 ± jitter/100)
    jitter: int = 20                           # 百分比，0–90
    max_frame: int = 1048576                   # 字节，1024–4194304；单个请求/响应体上限
    output_file: str = "./out/result.bin"      # echo 输出的本地落盘位置（默认值仅示意）
    log_level: str = "INFO"                    # DEBUG/INFO/WARN/ERROR
    bucket: str = "cskf-lab-bucket"            # 仅 s3 使用
    cloud_region: str = "us-east-1"            # 仅 s3 SigV4 使用
    saas_token: str = ""                       # secret：仅环境变量或配置；不设命令行参数
    aws_access_key_id: str = ""                # 仅 s3 SigV4 使用（访问密钥 ID，非 secret）
    aws_secret_access_key: str = ""            # secret：仅环境变量或配置；不设命令行参数
    timeout_s: float = 15.0                    # 单次 HTTP 读写超时（秒），1–120
    max_polls: int = 0                         # 0=持续轮询；>0 完成 N 轮后退出 0（便于自检/演示）
    dry_run: bool = False                      # 只取任务与写输出文件，不回传结果（仍按任务返回 rc）


@dataclass
class CliOptions:
    values: dict[str, str] = field(default_factory=dict)
    config_path: Optional[str] = None
    config_explicit: bool = False
    dry_run: bool = False
    selftest: bool = False
    help: bool = False


VALUE_OPTIONS = {
    "--config": "config", "--backend": "backend", "--api-base": "api_base",
    "--channel-id": "channel_id", "--poll-interval": "poll_interval", "--jitter": "jitter",
    "--max-frame": "max_frame", "--output-file": "output_file", "--log-level": "log_level",
    "--max-polls": "max_polls", "--timeout": "timeout_s",
}
FLAG_OPTIONS = {"--dry-run", "--selftest", "--help"}


def usage_text() -> str:
    return (
        "usage: cskf-saas-poll [--config PATH] [--backend NAME] [--api-base URL] [--channel-id ID]\n"
        "                      [--poll-interval SEC] [--jitter PCT] [--max-frame BYTES]\n"
        "                      [--output-file PATH] [--log-level LEVEL] [--max-polls N]\n"
        "                      [--timeout SEC] [--dry-run] [--selftest] [--help]\n"
        "backend: github_gist | github_issues | slack | s3 | notion (default github_gist)\n"
        "secrets: set CSKF_SAAS_TOKEN (or JSON saas_token); for s3 set CSKF_AWS_ACCESS_KEY_ID and\n"
        "         CSKF_AWS_SECRET_ACCESS_KEY (or JSON aws_access_key_id / aws_secret_access_key).\n"
        "secrets are never accepted on the command line and never logged.\n"
        "default api_base is the official API base of the selected backend; plain http is allowed\n"
        "only for loopback mock endpoints (127.0.0.1, ::1, localhost).\n"
    )


def parse_cli(argv: Sequence[str]) -> CliOptions:
    """解析命令行：未知参数、缺值或重复冲突一律 E_ARG 退出 1；不接受令牌类参数。"""
    opts = CliOptions()
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--help":
            opts.help = True
            i += 1
            continue
        if arg == "--selftest":
            opts.selftest = True
            i += 1
            continue
        if arg == "--dry-run":
            opts.dry_run = True
            i += 1
            continue
        if arg in VALUE_OPTIONS:
            if i + 1 >= len(argv):
                raise CsKfError(1, "E_ARG", f"missing value for {arg}")
            val = argv[i + 1]
            if val.startswith("--"):
                raise CsKfError(1, "E_ARG", f"missing value for {arg}")
            if arg == "--config":
                opts.config_path = val
                opts.config_explicit = True
            else:
                opts.values[arg] = val
            i += 2
            continue
        raise CsKfError(1, "E_ARG", f"unknown argument: {arg}")
    return opts


def _json_pairs_no_duplicates(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """json.loads 的 object_pairs_hook：同一对象内重复键直接拒绝（按 E_JSON 处理）。"""
    obj: dict[str, Any] = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key in JSON object: {key}")
        obj[key] = value
    return obj


def _json_reject_constant(token: str) -> Any:
    """拒绝 NaN/Infinity/-Infinity，保持 RFC 8259 严格 JSON。"""
    raise ValueError(f"non-standard JSON constant: {token}")


def decode_json_text(text: str) -> Any:
    """严格解析 JSON 文本：拒绝重复键、NaN/Infinity；失败抛 E_JSON（rc 3）。"""
    try:
        return json.loads(text, object_pairs_hook=_json_pairs_no_duplicates,
                          parse_constant=_json_reject_constant)
    except ValueError as exc:
        raise CsKfError(3, "E_JSON", "invalid JSON", str(exc)[:128]) from None


def decode_json_body(resp: "HttpResponse") -> Any:
    """解析 HTTP 响应体：拒绝空体、UTF-8 BOM、非法 UTF-8 与非标准 JSON（D02 E_JSON）。"""
    if not resp.body:
        raise CsKfError(3, "E_JSON", "empty response body")
    if resp.body.startswith(b"\xef\xbb\xbf"):
        raise CsKfError(3, "E_JSON", "UTF-8 BOM is not allowed")
    try:
        text = resp.body.decode("utf-8")
    except UnicodeDecodeError:
        raise CsKfError(3, "E_JSON", "response body is not valid UTF-8") from None
    return decode_json_text(text)


def parse_dec_int(raw: str, name: str, env: bool = False) -> int:
    """严格十进制整数：只接受可选负号与数字；环境变量解析失败归 E_VERIFY（rc 3），其余 E_ARG。"""
    if not re.fullmatch(r"-?[0-9]{1,18}", raw or ""):
        if env:
            raise CsKfError(3, "E_VERIFY", f"{name} is not a decimal integer")
        raise CsKfError(1, "E_ARG", f"invalid integer for {name}")
    return int(raw)


def env_nonempty(env: Mapping[str, str], key: str) -> Optional[str]:
    val = env.get(key)
    return val if isinstance(val, str) and val != "" else None


def load_config(argv: Sequence[str], env: Optional[Mapping[str, str]] = None) -> Config:
    """按 D02 顺序读取命令行、配置文件、环境变量并校验；返回最终 Config。

    优先级：命令行（非 secret）> CSKF_<NAME> 环境变量 > JSON 字段 > 默认值。
    secret（saas_token、aws_secret_access_key）只认环境变量与 JSON 字段，绝不接受命令行。
    """
    env = os.environ if env is None else env
    opts = parse_cli(argv)

    # 1) 配置文件路径：--config > CSKF_CONFIG > ./cskf.json；显式指定但不存在退出 1（E_ARG）。
    cfg_path: str
    explicit = False
    if opts.config_explicit and opts.config_path is not None:
        cfg_path = opts.config_path
        explicit = True
    elif env_nonempty(env, "CSKF_CONFIG") is not None:
        cfg_path = env_nonempty(env, "CSKF_CONFIG") or ""
        explicit = True
    else:
        cfg_path = DEFAULT_CONFIG_FILE

    root: Optional[dict[str, Any]] = None
    raw_bytes: Optional[bytes] = None
    path = Path(cfg_path)
    if path.exists():
        try:
            raw_bytes = path.read_bytes()
        except OSError as exc:
            raise CsKfError(1, "E_ARG", f"config file is not readable: {cfg_path}", str(exc)[:128]) from None
    elif explicit:
        raise CsKfError(1, "E_ARG", f"config file not found: {cfg_path}")
    if raw_bytes is not None:
        if len(raw_bytes) > MAX_CONFIG_BYTES:
            raise CsKfError(3, "E_JSON", "config file exceeds 1 MiB")
        if raw_bytes.startswith(b"\xef\xbb\xbf"):
            raise CsKfError(3, "E_JSON", "config file has UTF-8 BOM")
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError:
            raise CsKfError(3, "E_JSON", "config file is not valid UTF-8") from None
        parsed = decode_json_text(text)
        if not isinstance(parsed, dict):
            raise CsKfError(3, "E_JSON", "config top-level must be a JSON object")
        root = parsed
        unknown = [k for k in root.keys() if k not in KNOWN_CONFIG_KEYS]
        if unknown:
            # 只记数量，不打印未知键名与值，避免把意外粘贴的秘密带进日志。
            Logger(os.environ.get("CSKF_LOG_LEVEL", "INFO")).log(
                "WARN", "config.unknown", 0, f"unknown config fields ignored: {len(unknown)}")

    def cli_get(name: str) -> Optional[str]:
        return opts.values.get(name)

    def json_field(name: str) -> Any:
        if root is None or name not in root:
            return None
        return root[name]

    def pick_str(opt: str, env_key: str, jkey: str, default: str) -> str:
        v = cli_get(opt)
        if v is not None:
            return v
        ev = env_nonempty(env, env_key)
        if ev is not None:
            return ev
        jv = json_field(jkey)
        if jv is not None:
            if not isinstance(jv, str):
                raise CsKfError(3, "E_VERIFY", f"{jkey} must be a string")
            if jv != "":
                return jv
        return default

    def pick_int(opt: str, env_key: str, jkey: str, default: int, lo: int, hi: int) -> int:
        value: Optional[int] = None
        v = cli_get(opt)
        if v is not None:
            value = parse_dec_int(v, opt, env=False)
        else:
            ev = env_nonempty(env, env_key)
            if ev is not None:
                value = parse_dec_int(ev, env_key, env=True)
            else:
                jv = json_field(jkey)
                if jv is not None:
                    # bool 是 int 的子类，必须显式排除；浮点/字符串同样拒绝。
                    if isinstance(jv, bool) or not isinstance(jv, int):
                        raise CsKfError(3, "E_VERIFY", f"{jkey} must be an integer")
                    value = jv
        if value is None:
            value = default
        if value < lo or value > hi:
            raise CsKfError(1, "E_ARG", f"{jkey} out of range", f"{value} not in [{lo}, {hi}]")
        return value

    cfg = Config()
    cfg.backend = pick_str("--backend", "CSKF_BACKEND", "backend", DEFAULT_BACKEND)
    cfg.channel_id = pick_str("--channel-id", "CSKF_CHANNEL_ID", "channel_id", cfg.channel_id)
    cfg.poll_interval = pick_int("--poll-interval", "CSKF_POLL_INTERVAL", "poll_interval", 60, 1, 86400)
    cfg.jitter = pick_int("--jitter", "CSKF_JITTER", "jitter", 20, 0, 90)
    cfg.max_frame = pick_int("--max-frame", "CSKF_MAX_FRAME", "max_frame", 1048576, 1024, 4194304)
    cfg.output_file = pick_str("--output-file", "CSKF_OUTPUT_FILE", "output_file", cfg.output_file)
    cfg.log_level = pick_str("--log-level", "CSKF_LOG_LEVEL", "log_level", cfg.log_level).upper()
    cfg.bucket = pick_str("", "CSKF_BUCKET", "bucket", cfg.bucket)
    cfg.cloud_region = pick_str("", "CSKF_CLOUD_REGION", "cloud_region", cfg.cloud_region)
    # api_base 未配置时先留空，等 backend 校验通过后再取该后端官方基址（见 resolve_api_base）。
    cfg.api_base = pick_str("--api-base", "CSKF_API_BASE", "api_base", "")
    cfg.timeout_s = float(pick_int("--timeout", "CSKF_TIMEOUT", "timeout_s", 15, 1, 120))
    cfg.max_polls = pick_int("--max-polls", "CSKF_MAX_POLLS", "max_polls", 0, 0, 1_000_000)
    cfg.dry_run = opts.dry_run

    # secret 合并：环境变量 > JSON 字段；空串视为未设置；不写默认、不打印。
    def pick_secret(env_key: str, jkey: str) -> str:
        ev = env_nonempty(env, env_key)
        if ev is not None:
            return ev
        jv = json_field(jkey)
        if jv is not None:
            if not isinstance(jv, str):
                raise CsKfError(3, "E_VERIFY", f"{jkey} must be a string")
            return jv
        return ""

    cfg.saas_token = pick_secret("CSKF_SAAS_TOKEN", "saas_token")
    cfg.aws_access_key_id = pick_str("", "CSKF_AWS_ACCESS_KEY_ID", "aws_access_key_id", "")
    cfg.aws_secret_access_key = pick_secret("CSKF_AWS_SECRET_ACCESS_KEY", "aws_secret_access_key")

    validate_config(cfg)
    return cfg


def is_loopback_host(host: str) -> bool:
    h = host.strip().lower()
    if h.startswith("[") and h.endswith("]"):
        h = h[1:-1]
    return h in ("127.0.0.1", "::1", "localhost")


def validate_api_base(cfg: Config) -> str:
    """校验并返回最终 api_base：绝对 http(s) URL，≤512，无 userinfo/查询串/片段/末尾斜杠。

    安全约束：只允许 https；明文 http 仅限回环主机（本地 mock），防止令牌明文上网。
    """
    base = cfg.api_base.strip()
    if base == "":
        if cfg.backend == "s3":
            base = f"https://s3.{cfg.cloud_region}.amazonaws.com"
        else:
            base = DEFAULT_API_BASES[cfg.backend]
    if len(base) > 512 or base.endswith("/"):
        raise CsKfError(1, "E_ARG", "api_base must be <=512 chars and have no trailing '/'")
    if any(ch.isspace() or ord(ch) < 0x20 for ch in base):
        raise CsKfError(1, "E_ARG", "api_base contains whitespace or control characters")
    parts = urllib.parse.urlsplit(base)
    if parts.scheme not in ("https", "http") or not parts.hostname:
        raise CsKfError(1, "E_ARG", "api_base must be an absolute http(s) URL")
    if parts.username is not None or parts.password is not None or "@" in parts.netloc:
        raise CsKfError(1, "E_ARG", "api_base must not contain userinfo")
    if parts.query or parts.fragment:
        raise CsKfError(1, "E_ARG", "api_base must not contain query or fragment")
    try:
        _ = parts.port  # 端口非法时抛 ValueError
    except ValueError:
        raise CsKfError(1, "E_ARG", "api_base has an invalid port") from None
    if parts.scheme == "http" and not is_loopback_host(parts.hostname):
        raise CsKfError(1, "E_ARG", "plain http api_base is allowed only for loopback mock endpoints")
    return base.rstrip("/")


def validate_output_file(raw: str) -> str:
    """校验 <OUTPUT_FILE>：≤260 字符，无控制字符，不允许任何 '..' 路径段或空文件名。"""
    if not raw or len(raw) > 260 or any(ord(ch) < 0x20 for ch in raw):
        raise CsKfError(1, "E_ARG", "output_file is empty, too long or contains control characters")
    p = Path(raw)
    if any(part == ".." for part in p.parts):
        raise CsKfError(1, "E_ARG", "output_file must not contain '..' path components")
    if not p.name or p.name in (".", ".."):
        raise CsKfError(1, "E_ARG", "output_file must name a file")
    return raw


def validate_config(cfg: Config) -> None:
    """最终配置校验：所有失败按 D02 退出 1（E_ARG）并带简短原因，不打印秘密值。"""
    if cfg.backend not in BACKENDS:
        raise CsKfError(1, "E_ARG", f"backend must be one of: {', '.join(BACKENDS)}")
    cfg.api_base = validate_api_base(cfg)

    cid = cfg.channel_id
    if not CHANNEL_RE.match(cid) or ".." in cid or "//" in cid or cid.startswith("/") or cid.endswith("/"):
        raise CsKfError(1, "E_ARG", "channel_id must be 1-128 chars of [A-Za-z0-9._:/-] without '..' or '//'")
    if cfg.backend == "github_issues" and not GITHUB_REPO_RE.match(cid):
        raise CsKfError(1, "E_ARG", "github_issues channel_id must be owner/repo")

    if not BUCKET_RE.match(cfg.bucket) or ".." in cfg.bucket or re.fullmatch(r"[0-9.]+", cfg.bucket):
        raise CsKfError(1, "E_ARG", "bucket format is invalid (3-63 lowercase [a-z0-9.-], not an IP)")
    if not REGION_RE.match(cfg.cloud_region):
        raise CsKfError(1, "E_ARG", "cloud_region must look like us-east-1")

    if cfg.log_level not in LOG_LEVELS:
        raise CsKfError(1, "E_ARG", "log_level must be DEBUG, INFO, WARN or ERROR")
    validate_output_file(cfg.output_file)

    if cfg.backend == "s3":
        if not AWS_AK_RE.match(cfg.aws_access_key_id):
            raise CsKfError(1, "E_ARG", "s3 backend requires aws_access_key_id (set CSKF_AWS_ACCESS_KEY_ID)")
        if not AWS_SK_RE.match(cfg.aws_secret_access_key):
            raise CsKfError(1, "E_ARG", "s3 backend requires aws_secret_access_key (set CSKF_AWS_SECRET_ACCESS_KEY)")
    else:
        if not cfg.saas_token:
            raise CsKfError(1, "E_ARG", "saas_token is required (set CSKF_SAAS_TOKEN or JSON saas_token)")
        if not TOKEN_RE.match(cfg.saas_token):
            raise CsKfError(1, "E_ARG", "saas_token format invalid: 16-512 chars of [A-Za-z0-9._~-]")


# ---------------------------------------------------------------------------
# 五、HTTP 传输层（urllib.request；禁重定向、限体长、TLS 默认校验证书、映射网络错误）
# ---------------------------------------------------------------------------

@dataclass
class HttpResponse:
    status: int
    headers: dict[str, str]          # 键统一小写，便于读取 etag / retry-after
    body: bytes
    duration_ms: int
    remote_addr: str                 # 仅 host:port，不写 URL userinfo


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """禁用自动重定向：urllib 默认会把 Authorization 头带到重定向目标，可能泄露到其它主机。"""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        return None


def _remote_addr_of(url: str) -> str:
    parts = urllib.parse.urlsplit(url)
    host = parts.hostname or ""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"
    port = parts.port or (443 if parts.scheme == "https" else 80)
    return f"{host}:{port}"


class HttpTransport:
    """真实网络传输：发送一个 HTTP 请求并返回受限长度的响应。

    - 证书：ssl.create_default_context() 使用系统信任库校验服务端证书与主机名；无跳过校验开关。
    - 响应体：最多读 max_frame + 1 字节，超过即判 E_FRAME，防止被超大响应耗尽内存。
    - 超时：timeout_s 同时作用于连接与读写；超时归 E_TIMEOUT，DNS/拒绝/重置归 E_NET，
      证书校验失败归 E_VERIFY；TLS 握手等其它 SSL 错误归 E_NET。
    """

    def __init__(self, timeout_s: float, max_frame: int):
        self.timeout_s = timeout_s
        self.max_frame = max_frame
        ctx = ssl.create_default_context()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ctx), _NoRedirect())

    def request(self, method: str, url: str, headers: Mapping[str, str],
                body: Optional[bytes] = None) -> HttpResponse:
        if body is not None and len(body) > self.max_frame:
            raise CsKfError(3, "E_FRAME", "request body exceeds max_frame")
        req = urllib.request.Request(url, data=body, method=method)
        for key, value in headers.items():
            req.add_header(key, value)
        if not req.has_header("User-agent"):
            req.add_header("User-Agent", USER_AGENT)
        remote = _remote_addr_of(url)
        start_ms = time.monotonic() * 1000.0
        status = 0
        hdrs: dict[str, str] = {}
        raw = b""
        try:
            with self._opener.open(req, timeout=self.timeout_s) as resp:
                status = int(resp.status)
                hdrs = {k.lower(): v for k, v in resp.headers.items()}
                raw = resp.read(self.max_frame + 1)
        except urllib.error.HTTPError as exc:
            # 4xx/5xx/3xx 也是 HTTP 响应；读取错误体用于解析 JSON 错误说明，仍受 max_frame 限制。
            status = int(exc.code)
            hdrs = {k.lower(): v for k, v in (exc.headers.items() if exc.headers else [])}
            try:
                raw = exc.read(self.max_frame + 1)
            except Exception:
                raw = b""
            finally:
                exc.close()
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise TransportError("E_TIMEOUT", "request timed out") from None
            if isinstance(reason, ssl.SSLCertVerificationError):
                raise TransportError("E_VERIFY", "TLS certificate verification failed") from None
            if isinstance(reason, ssl.SSLError):
                raise TransportError("E_NET", f"TLS error: {type(reason).__name__}") from None
            raise TransportError("E_NET", f"network error: {type(reason).__name__}") from None
        except (socket.timeout, TimeoutError):
            raise TransportError("E_TIMEOUT", "request timed out") from None
        except ssl.SSLCertVerificationError:
            raise TransportError("E_VERIFY", "TLS certificate verification failed") from None
        except ssl.SSLError:
            raise TransportError("E_NET", "TLS handshake failed") from None
        except http.client.HTTPException as exc:
            # 响应读到一半断开、状态行非法、分块编码损坏等：按本地网络错误 E_NET，不抛裸 traceback。
            raise TransportError("E_NET", f"HTTP protocol error: {type(exc).__name__}") from None
        except OSError as exc:
            raise TransportError("E_NET", f"network error: {type(exc).__name__}") from None
        duration_ms = int(time.monotonic() * 1000.0 - start_ms)
        if len(raw) > self.max_frame:
            raise CsKfError(3, "E_FRAME", "response body exceeds max_frame")
        return HttpResponse(status=status, headers=hdrs, body=raw, duration_ms=duration_ms, remote_addr=remote)


# ---------------------------------------------------------------------------
# 六、任务模型、解析与受限执行（只允许 echo；不启动子进程、不执行系统命令）
# ---------------------------------------------------------------------------

@dataclass
class Task:
    tid: str
    command: str
    args: list[str]
    timeout_s: int
    resource_ref: str = ""      # 回传结果所需的后端定位符：Issue 编号 / Slack ts / 对象键 / Notion page id 等
    source: str = ""            # 后端名与资源名（仅用于日志，不含秘密）


@dataclass
class TaskResult:
    rc: int
    err: str
    text: str


@dataclass
class FetchResult:
    kind: str                   # "task" | "none" | "not_modified" | "gone"
    task: Optional[Task] = None
    etag: Optional[str] = None  # 本次响应携带的 ETag（用于下次 If-None-Match）
    status: int = 0
    bytes_: int = 0
    resource_ref: str = ""


def derive_tid(*parts: str) -> str:
    """SaaS 资源未带 tid 时，由后端名/空间/资源标识派生 16 位十六进制任务 ID（稳定、可复现）。"""
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()
    return digest[:16]


def parse_task_object(obj: Any, *, derive_parts: Sequence[str], resource_ref: str,
                      source: str, raw_bytes: int) -> Task:
    """校验任务业务对象并返回 Task；字段缺失/类型不符返回 E_VERIFY（rc 3），版本不符 E_VERSION。

    期望形状（借用 D03 §7.2 业务字段）：
      {"v":1,"tid":"0f1e2d3c4b5a6978","command":"echo","args":["a","b"],"timeout_s":30}
    v、tid、args、timeout_s 可省略（v 默认 1、tid 派生、args 默认 []、timeout_s 默认 30）。
    """
    if not isinstance(obj, dict):
        raise CsKfError(3, "E_VERIFY", "task is not a JSON object")
    ver = obj.get("v", PROTO_VERSION)
    if isinstance(ver, bool) or not isinstance(ver, int):
        raise CsKfError(3, "E_VERIFY", "task v must be an integer")
    if ver != PROTO_VERSION:
        raise CsKfError(3, "E_VERSION", f"unsupported task version: {ver}")
    command = obj.get("command")
    if not isinstance(command, str) or not COMMAND_RE.match(command):
        raise CsKfError(3, "E_VERIFY", "task command missing or invalid (1-128 chars [A-Za-z0-9_.-])")
    args_raw = obj.get("args", [])
    if not isinstance(args_raw, list) or len(args_raw) > MAX_TASK_ARGS:
        raise CsKfError(3, "E_VERIFY", f"task args must be a list of <= {MAX_TASK_ARGS} strings")
    args: list[str] = []
    for item in args_raw:
        if not isinstance(item, str):
            raise CsKfError(3, "E_VERIFY", "task args items must be strings")
        if len(item.encode("utf-8")) > MAX_ARG_UTF8_BYTES:
            raise CsKfError(3, "E_VERIFY", "task arg exceeds 512 UTF-8 bytes")
        if any(ch in "\r\n\x00" for ch in item):
            raise CsKfError(3, "E_VERIFY", "task arg contains control characters")
        args.append(item)
    timeout_raw = obj.get("timeout_s", DEFAULT_TIMEOUT_S)
    if isinstance(timeout_raw, bool) or not isinstance(timeout_raw, int) or not (1 <= timeout_raw <= 3600):
        raise CsKfError(3, "E_VERIFY", "task timeout_s must be an integer in 1-3600")
    tid = obj.get("tid")
    if tid is None or tid == "":
        tid = derive_tid(*derive_parts)
    if not isinstance(tid, str) or not TID_RE.match(tid):
        raise CsKfError(3, "E_VERIFY", "task tid must be 16 lowercase hex chars")
    if raw_bytes > 4 * 1024 * 1024:
        raise CsKfError(3, "E_FRAME", "task object exceeds 4 MiB")
    return Task(tid=tid, command=command, args=args, timeout_s=int(timeout_raw),
                resource_ref=resource_ref, source=source)


def execute_task(task: Task) -> TaskResult:
    """受限执行：只有 echo 返回 rc=0/E_OK（把 args 用单个空格拼接）；其它 command 拒绝为 rc=1/E_ARG。

    本卡不创建子进程、不调用 shell、不读写任意文件；真正的任务执行由专门的命令执行卡接入。
    """
    if task.command == "echo":
        return TaskResult(rc=0, err="E_OK", text=" ".join(task.args))
    return TaskResult(rc=1, err="E_ARG", text=f"command not allowed in this card: {task.command}")


def build_result_obj(task: Task, result: TaskResult) -> dict[str, Any]:
    """结果业务对象：borrow D03 §7.3 result 的 rc/err/data 语义，外层由各 SaaS 后端承载。"""
    return {
        "v": PROTO_VERSION,
        "type": "result",
        "tid": task.tid,
        "rc": result.rc,
        "err": result.err,
        "data": result.text,
        "ts": unix_now_ms(),
    }


def compact_json(obj: Any) -> str:
    """紧凑 UTF-8 JSON（无多余空白），用于请求体与资源内容。"""
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------------------
# 七、SaaS 后端统一抽象与四个（五个变体）适配器
# ---------------------------------------------------------------------------

class SaasBackend(abc.ABC):
    """统一后端接口：fetch_task() 取任务，post_result() 回传结果。

    共用能力：
    - _send()：GET/POST/PATCH/PUT 统一重试策略（429/限流 403 遵循 Retry-After；幂等请求对
      5xx、网络超时做指数退避+抖动；非幂等写请求只在 429 时重试，避免重复写副作用）。
    - ETag 缓存：支持条件请求的后端在内存保存 (backend, channel, resource) -> ETag，
      下次请求带 If-None-Match；304 视为“本轮无新任务”，不计入主限流（GitHub 文档）。
    - handled：进程内已处理的 tid 集合，避免同一任务在下一轮被重复执行（仅内存，退出即失效）。
    """

    supports_conditional: bool = False
    name: str = "base"

    def __init__(self, cfg: Config, transport: Any, logger: Logger, clock: Any,
                 rng: random.Random, wall_now_s: Callable[[], float] = time.time):
        self.cfg = cfg
        self.transport = transport
        self.logger = logger
        self.clock = clock
        self.rng = rng
        self.wall_now_s = wall_now_s
        self.etags: dict[str, str] = {}
        self.handled: set[str] = set()

    @abc.abstractmethod
    def fetch_task(self) -> FetchResult:
        raise NotImplementedError

    @abc.abstractmethod
    def post_result(self, task: Task, result_obj: dict[str, Any]) -> None:
        raise NotImplementedError

    def _backoff_wait(self, event: str, attempt: int, reason: str, task_id: str = "") -> None:
        """按指数退避+抖动等待，并记 WARN 日志（含等待毫秒与原因，不含请求头原文）。"""
        delay = backoff_ms(attempt, self.rng)
        self.logger.log("WARN", event, 2, f"{reason}; retrying in {delay} ms (attempt {attempt}/{MAX_REQUEST_ATTEMPTS})",
                        task_id=task_id)
        self.clock.sleep_ms(delay)

    def _rate_limit_wait(self, event: str, headers: Mapping[str, str], attempt: int, task_id: str = "") -> None:
        """限流等待：优先 Retry-After / x-ratelimit-reset，缺失时退回指数退避+抖动。"""
        delay, basis = choose_retry_delay_ms(headers, attempt, self.rng, self.wall_now_s)
        self.logger.log("WARN", event, 2,
                        f"rate limited; waiting {delay} ms by {basis} (attempt {attempt}/{MAX_REQUEST_ATTEMPTS})",
                        task_id=task_id)
        self.clock.sleep_ms(delay)

    def _map_status_error(self, resp: HttpResponse, method: str) -> CsKfError:
        """把非成功 HTTP 状态码映射为 D02 短码；400 参数、401 鉴权、403 权限、404/410 未找到等。"""
        s = resp.status
        if s == 400:
            return CsKfError(1, "E_ARG", f"HTTP 400 bad request ({method})")
        if s == 401:
            return CsKfError(4, "E_AUTH", f"HTTP 401 authentication failed ({method})")
        if s == 403:
            return CsKfError(4, "E_PERM", f"HTTP 403 forbidden or scope insufficient ({method})")
        if s == 404:
            return CsKfError(1, "E_NOT_FOUND", f"HTTP 404 resource not found ({method})")
        if s == 410:
            return CsKfError(1, "E_NOT_FOUND", f"HTTP 410 channel gone ({method})")
        if s == 412:
            return CsKfError(3, "E_VERIFY", f"HTTP 412 precondition failed ({method})")
        if s == 413:
            return CsKfError(3, "E_FRAME", f"HTTP 413 payload too large ({method})")
        if s == 422:
            return CsKfError(3, "E_VERIFY", f"HTTP 422 validation failed ({method})")
        if 300 <= s < 400:
            return CsKfError(3, "E_VERIFY", f"HTTP {s} redirect not followed ({method})")
        if s == 429:
            return CsKfError(2, "E_RATE_LIMIT", f"HTTP 429 rate limited after retries ({method})")
        if 500 <= s < 600:
            return CsKfError(2, "E_INTERNAL", f"HTTP {s} remote service unavailable ({method})")
        return CsKfError(3, "E_VERIFY", f"unexpected HTTP {s} ({method})")

    def _send(self, method: str, url: str, headers: Mapping[str, str], body: Optional[bytes] = None,
              *, idempotent: bool = True, task_id: str = "") -> HttpResponse:
        """发送请求并按状态/异常执行有限次重试；返回 2xx/304 响应，其余抛出 CsKfError。

        重试规则：
        - 传输层超时/网络错误/E_VERIFY：幂等请求重试（E_VERIFY 不重试，直接 rc 3）；
          非幂等写请求不重试（可能已在服务端生效，重发会重复写结果）。
        - 429，或带 Retry-After / x-ratelimit-remaining: 0 的 403：按限流等待后重试（读写都安全，服务端未处理）。
        - 5xx（含 Notion 529）：仅幂等请求按指数退避+抖动重试；写请求直接失败退出 2。
        - 3xx：不跟随，E_VERIFY。
        """
        attempt = 1
        while True:
            try:
                resp = self.transport.request(method, url, headers, body)
            except TransportError as exc:
                if exc.code == "E_VERIFY":
                    raise CsKfError(3, "E_VERIFY", exc.detail) from None
                if idempotent and attempt < MAX_REQUEST_ATTEMPTS:
                    self._backoff_wait("request.net_retry", attempt, f"{exc.code}: {exc.detail}", task_id)
                    attempt += 1
                    continue
                rc = rc_for_err(exc.code)
                raise CsKfError(rc, exc.code, f"{exc.detail} ({method})") from None

            status = resp.status
            if 200 <= status < 300 or status == 304:
                return resp

            rate_limited = status == 429 or (
                status == 403 and ("retry-after" in resp.headers or
                                   (resp.headers.get("x-ratelimit-remaining") or "").strip() == "0"))
            if rate_limited:
                if attempt < MAX_REQUEST_ATTEMPTS:
                    self._rate_limit_wait("request.rate_limited", resp.headers, attempt, task_id)
                    attempt += 1
                    continue
                raise CsKfError(2, "E_RATE_LIMIT", f"HTTP {status} rate limited; retries exhausted ({method})")

            if 500 <= status < 600 or status == 529:
                if idempotent and attempt < MAX_REQUEST_ATTEMPTS:
                    self._backoff_wait("request.backoff", attempt, f"HTTP {status} from remote", task_id)
                    attempt += 1
                    continue
                raise CsKfError(2, "E_INTERNAL", f"HTTP {status} remote service unavailable ({method})")

            raise self._map_status_error(resp, method)

    @staticmethod
    def _etag_key(*parts: str) -> str:
        return "|".join(parts)

    def _remember_etag(self, key: str, resp: HttpResponse) -> Optional[str]:
        etag = resp.headers.get("etag")
        if etag:
            self.etags[key] = etag.strip()
        return etag.strip() if etag else None

    def _is_result_mailbox(self, obj: Any) -> bool:
        """信箱（任务被结果覆盖）场景：对象是 result 且没有 command，说明本轮无新任务。"""
        return isinstance(obj, dict) and obj.get("type") == "result" and "command" not in obj

    def _pick_task_from_objects(self, candidates: Iterable[tuple[Any, Sequence[str], str, str, int]]) -> Optional[Task]:
        """从若干 (对象, tid 派生片段, resource_ref, source, 字节数) 候选中选第一个未处理的合法任务。"""
        for obj, derive_parts, resource_ref, source, size in candidates:
            task = parse_task_object(obj, derive_parts=derive_parts, resource_ref=resource_ref,
                                     source=source, raw_bytes=size)
            if task.tid in self.handled:
                continue
            return task
        return None


# ---- 7.1 GitHub 公共请求头 ----

def github_headers(cfg: Config, extra: Optional[Mapping[str, str]] = None) -> dict[str, str]:
    """GitHub REST 必需/推荐头：Bearer 鉴权、JSON 媒体类型、API 版本头；不记录 Authorization。"""
    headers = {
        "Authorization": f"Bearer {cfg.saas_token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": GITHUB_API_VERSION,
    }
    if extra:
        headers.update(extra)
    return headers


# ---- 7.2 GitHub Gist：单文件 task.json 作为任务/结果信箱 ----

class GitHubGistBackend(SaasBackend):
    """GitHub Gist 适配器：GET /gists/{gist_id} 读 task.json；PATCH 覆盖同一文件写回结果。

    - 条件请求：GET 保存 ETag，下次带 If-None-Match；304 表示 Gist 未变，本轮无任务。
    - 文件截断：Gist API 单文件 >1 MB 时 content 只返回一部分且 truncated=true，本卡按 E_FRAME 拒绝。
    - 鉴权：Authorization: Bearer <SAAS_TOKEN>；读私有 Gist 与写回需要对应 Gist 权限的测试令牌。
    """

    supports_conditional = True
    name = "github_gist"
    TASK_FILE = "task.json"

    def fetch_task(self) -> FetchResult:
        key = self._etag_key(self.name, self.cfg.channel_id, self.TASK_FILE)
        etag = self.etags.get(key)
        url = f"{self.cfg.api_base}/gists/{urllib.parse.quote(self.cfg.channel_id, safe='')}"
        headers = github_headers(self.cfg)
        if etag:
            headers["If-None-Match"] = etag
        resp = self._send("GET", url, headers, idempotent=True)
        if resp.status == 304:
            self.logger.log("INFO", "poll.not_modified", 0, "gist not modified (304); no new task",
                            remote_addr=resp.remote_addr, bytes_=0, duration_ms=resp.duration_ms)
            return FetchResult("not_modified", etag=etag, status=304, bytes_=0)
        if resp.status == 204:
            return FetchResult("none", status=204, bytes_=0)
        obj = decode_json_body(resp)
        new_etag = self._remember_etag(key, resp)
        if not isinstance(obj, dict):
            raise CsKfError(3, "E_VERIFY", "gist response is not a JSON object")
        if obj.get("truncated") is True:
            raise CsKfError(3, "E_FRAME", "gist response is truncated; reduce task.json size")
        files = obj.get("files")
        if not isinstance(files, dict):
            raise CsKfError(3, "E_VERIFY", "gist response missing files object")
        entry = files.get(self.TASK_FILE)
        if entry is None:
            self.logger.log("DEBUG", "task.none", 0, "gist has no task.json mailbox yet")
            return FetchResult("none", etag=new_etag, status=resp.status, bytes_=len(resp.body))
        if not isinstance(entry, dict) or not isinstance(entry.get("content"), str):
            raise CsKfError(3, "E_VERIFY", "gist task.json entry has no string content")
        if entry.get("truncated") is True:
            raise CsKfError(3, "E_FRAME", "gist task.json content is truncated (1 MB API limit)")
        content = entry["content"]
        if len(content.encode("utf-8")) > self.cfg.max_frame:
            raise CsKfError(3, "E_FRAME", "gist task.json exceeds max_frame")
        task_obj = decode_json_text(content)
        if self._is_result_mailbox(task_obj):
            self.logger.log("INFO", "poll.no_task", 0, "gist mailbox already holds a result; no new task",
                            remote_addr=resp.remote_addr, bytes_=len(resp.body), duration_ms=resp.duration_ms)
            return FetchResult("none", etag=new_etag, status=resp.status, bytes_=len(resp.body))
        task = parse_task_object(task_obj, derive_parts=(self.name, self.cfg.channel_id, self.TASK_FILE),
                                 resource_ref=self.TASK_FILE, source="github_gist/task.json",
                                 raw_bytes=len(content.encode("utf-8")))
        if task.tid in self.handled:
            return FetchResult("none", etag=new_etag, status=resp.status, bytes_=len(resp.body))
        return FetchResult("task", task=task, etag=new_etag, status=resp.status,
                           bytes_=len(resp.body), resource_ref=self.TASK_FILE)

    def post_result(self, task: Task, result_obj: dict[str, Any]) -> None:
        url = f"{self.cfg.api_base}/gists/{urllib.parse.quote(self.cfg.channel_id, safe='')}"
        content = compact_json(result_obj)
        if len(content.encode("utf-8")) > self.cfg.max_frame:
            raise CsKfError(3, "E_FRAME", "result content exceeds max_frame")
        body = compact_json({"files": {self.TASK_FILE: {"content": content}}}).encode("utf-8")
        headers = github_headers(self.cfg, {"Content-Type": "application/json"})
        # PATCH 是写请求：仅 429 会重试，5xx/超时不重发，避免重复覆盖产生歧义。
        resp = self._send("PATCH", url, headers, body, idempotent=False, task_id=task.tid)
        if not (200 <= resp.status < 300):
            raise CsKfError(3, "E_VERIFY", f"unexpected PATCH gist status {resp.status}")
        # 结果覆盖后，同一 ETag 不再代表任务内容；更新缓存为响应 ETag，或删除让下轮重新判断。
        key = self._etag_key(self.name, self.cfg.channel_id, self.TASK_FILE)
        if resp.headers.get("etag"):
            self.etags[key] = resp.headers["etag"].strip()
        else:
            self.etags.pop(key, None)
        self.logger.log("INFO", "result.sent", 0,
                        f"result written to gist task.json: task_rc={result_obj['rc']} task_err={result_obj['err']}",
                        task_id=task.tid, remote_addr=resp.remote_addr, bytes_=len(body),
                        duration_ms=resp.duration_ms)


# ---- 7.3 GitHub Issues：Issue body 承载任务 JSON，结果写为 Issue 评论 ----

class GitHubIssuesBackend(SaasBackend):
    """GitHub Issues 适配器：GET /repos/{owner}/{repo}/issues 取任务；POST 评论回传结果。

    - 跳过带 pull_request 键的条目（GitHub 文档：Issues API 也返回 PR）。
    - 普通 issue 正文解析为 JSON 对象且含 command 才当作任务；不合法 JSON 的正文直接忽略。
    - 结果通过 POST /repos/{owner}/{repo}/issues/{number}/comments 追加评论；写评论需要 Issues 写权限。
    - 同一 issue 在进程内通过 handled 去重；跨重启需操作端关闭 issue 或按评论去重。
    """

    supports_conditional = True
    name = "github_issues"
    PAGE_SIZE = 20

    def fetch_task(self) -> FetchResult:
        key = self._etag_key(self.name, self.cfg.channel_id, "issues")
        etag = self.etags.get(key)
        url = (f"{self.cfg.api_base}/repos/{self.cfg.channel_id}/issues"
               f"?state=open&per_page={self.PAGE_SIZE}&sort=updated&direction=desc")
        headers = github_headers(self.cfg)
        if etag:
            headers["If-None-Match"] = etag
        resp = self._send("GET", url, headers, idempotent=True)
        if resp.status == 304:
            self.logger.log("INFO", "poll.not_modified", 0, "issue list not modified (304); no new task",
                            remote_addr=resp.remote_addr, bytes_=0, duration_ms=resp.duration_ms)
            return FetchResult("not_modified", etag=etag, status=304, bytes_=0)
        if resp.status == 204:
            return FetchResult("none", status=204, bytes_=0)
        obj = decode_json_body(resp)
        if not isinstance(obj, list):
            raise CsKfError(3, "E_VERIFY", "issues response is not a JSON array")
        new_etag = self._remember_etag(key, resp)
        candidates: list[tuple[Any, Sequence[str], str, str, int]] = []
        for issue in obj[: self.PAGE_SIZE]:
            if not isinstance(issue, dict):
                continue
            if "pull_request" in issue:      # PR 也出现在 issues 列表；本卡不把 PR 当任务
                continue
            number = issue.get("number")
            if isinstance(number, bool) or not isinstance(number, int) or number <= 0:
                continue
            body_text = issue.get("body")
            if not isinstance(body_text, str):
                continue
            stripped = body_text.strip()
            if not stripped.startswith("{"):
                continue
            try:
                task_obj = decode_json_text(stripped)
            except CsKfError:
                continue                     # 普通正文不是任务 JSON：跳过，不算致命错误
            if not isinstance(task_obj, dict) or "command" not in task_obj:
                continue
            candidates.append((task_obj, (self.name, self.cfg.channel_id, str(number)),
                               str(number), f"github_issues#{number}", len(stripped.encode("utf-8"))))
        task = self._pick_task_from_objects(candidates)
        if task is None:
            return FetchResult("none", etag=new_etag, status=resp.status, bytes_=len(resp.body))
        return FetchResult("task", task=task, etag=new_etag, status=resp.status,
                           bytes_=len(resp.body), resource_ref=task.resource_ref)

    def post_result(self, task: Task, result_obj: dict[str, Any]) -> None:
        if not task.resource_ref.isdigit():
            raise CsKfError(3, "E_VERIFY", "issue number missing for result comment")
        url = f"{self.cfg.api_base}/repos/{self.cfg.channel_id}/issues/{task.resource_ref}/comments"
        body = compact_json({"body": compact_json(result_obj)}).encode("utf-8")
        if len(body) > self.cfg.max_frame:
            raise CsKfError(3, "E_FRAME", "result comment exceeds max_frame")
        headers = github_headers(self.cfg, {"Content-Type": "application/json"})
        resp = self._send("POST", url, headers, body, idempotent=False, task_id=task.tid)
        if not (200 <= resp.status < 300):
            raise CsKfError(3, "E_VERIFY", f"unexpected comment status {resp.status}")
        self.logger.log("INFO", "result.sent", 0,
                        f"result posted as issue comment: task_rc={result_obj['rc']} task_err={result_obj['err']}",
                        task_id=task.tid, remote_addr=resp.remote_addr, bytes_=len(body),
                        duration_ms=resp.duration_ms)


# ---- 7.4 Slack：conversations.history 轮询消息，chat.postMessage 回传 ----

SLACK_TASK_PREFIX = "CSKF_TASK "
SLACK_RESULT_PREFIX = "CSKF_RESULT "


class SlackBackend(SaasBackend):
    """Slack Web API 适配器：GET conversations.history 取消息任务；POST chat.postMessage 回传。

    - 鉴权：Authorization: Bearer <SAAS_TOKEN>（bot token，需 channels:history 与 chat:write；
      私有频道还需把应用拉进频道）。Slack 官方文档未提供 ETag 条件请求，本卡用 oldest=上次最大 ts 做增量。
    - Slack 错误常以 HTTP 200 + {"ok": false, "error": ...} 返回，必须检查 ok 字段。
    - 限流：HTTP 429 带 Retry-After 由 _send 处理；HTTP 200 的 ratelimited 由 _slack_call 处理。
    - 任务消息格式："CSKF_TASK {JSON}"；结果消息："CSKF_RESULT {JSON}"，结果消息不会被当作任务。
    """

    supports_conditional = False
    name = "slack"
    HISTORY_LIMIT = 20

    def __init__(self, *args: Any, **kwargs: Any):
        super().__init__(*args, **kwargs)
        self._oldest_ts: Optional[str] = None   # 已见消息的最大 ts，下次作为 oldest 增量拉取

    @staticmethod
    def _slack_error_to_cs(err: str) -> CsKfError:
        """Slack ok:false 错误码映射：鉴权类 4/E_AUTH，作用域/权限类 4/E_PERM，找不到 1，其余 3。"""
        if err in ("invalid_auth", "not_authed", "token_expired", "token_revoked",
                   "account_inactive", "token_type_not_supported", "invalid_token"):
            return CsKfError(4, "E_AUTH", f"slack authentication failed: {err}")
        if err == "missing_scope":
            # 只提示需要 channels:history / chat:write，不回显令牌与所需 scope 之外的敏感信息。
            return CsKfError(4, "E_PERM", "slack token missing required scope (need channels:history, chat:write)")
        if err in ("not_in_channel", "is_archived", "restricted_action", "no_permission",
                   "restricted_action_read_only_channel", "restricted_action_thread_only_channel",
                   "restricted_action_thread_locked"):
            return CsKfError(4, "E_PERM", f"slack permission denied: {err}")
        if err == "channel_not_found":
            return CsKfError(1, "E_NOT_FOUND", "slack channel not found")
        if err in ("invalid_channel", "invalid_arguments", "missing_argument", "no_text"):
            return CsKfError(3, "E_VERIFY", f"slack request rejected: {err}")
        return CsKfError(3, "E_VERIFY", f"slack API error: {err}")

    def _slack_call(self, method: str, url: str, headers: Mapping[str, str], body: Optional[bytes],
                    *, idempotent: bool, task_id: str = "") -> tuple[dict[str, Any], HttpResponse]:
        """调用 Slack Web API 并检查 ok 字段；处理 HTTP 200 的 ratelimited 重试与常见错误码。"""
        attempt = 1
        while True:
            resp = self._send(method, url, headers, body, idempotent=idempotent, task_id=task_id)
            if resp.status == 204:
                return {"ok": True}, resp
            obj = decode_json_body(resp)
            if not isinstance(obj, dict) or "ok" not in obj:
                raise CsKfError(3, "E_VERIFY", "slack response missing boolean ok")
            if obj.get("ok") is True:
                return obj, resp
            err = str(obj.get("error") or "unknown_error")
            if err in ("ratelimited", "rate_limited"):
                if attempt < MAX_REQUEST_ATTEMPTS:
                    self._rate_limit_wait("slack.rate_limited", resp.headers, attempt, task_id)
                    attempt += 1
                    continue
                raise CsKfError(2, "E_RATE_LIMIT", "slack API ratelimited; retries exhausted")
            raise self._slack_error_to_cs(err)

    def fetch_task(self) -> FetchResult:
        headers = {"Authorization": f"Bearer {self.cfg.saas_token}", "Accept": "application/json"}
        params: dict[str, str] = {"channel": self.cfg.channel_id, "limit": str(self.HISTORY_LIMIT)}
        if self._oldest_ts:
            # oldest 不含边界本身；用上次最大 ts 只取更新的消息。
            params["oldest"] = self._oldest_ts
        url = f"{self.cfg.api_base}/conversations.history?{urllib.parse.urlencode(params)}"
        obj, resp = self._slack_call("GET", url, headers, None, idempotent=True)
        messages = obj.get("messages", [])
        if not isinstance(messages, list):
            raise CsKfError(3, "E_VERIFY", "slack messages is not an array")
        max_ts: Optional[str] = None
        for msg in messages:
            if isinstance(msg, dict) and isinstance(msg.get("ts"), str):
                if max_ts is None or float(msg["ts"]) > float(max_ts):
                    max_ts = msg["ts"]
        # messages 按新到旧排列；倒序遍历，优先执行较旧的任务，减少饥饿。
        candidates: list[tuple[Any, Sequence[str], str, str, int]] = []
        for msg in reversed(messages):
            if not isinstance(msg, dict):
                continue
            text = msg.get("text")
            ts = msg.get("ts")
            if not isinstance(text, str) or not isinstance(ts, str):
                continue
            if not text.startswith(SLACK_TASK_PREFIX):
                continue                             # 普通聊天消息、CSKF_RESULT 与其它文本一律忽略
            payload = text[len(SLACK_TASK_PREFIX):].strip()
            if len(payload.encode("utf-8")) > self.cfg.max_frame:
                raise CsKfError(3, "E_FRAME", "slack task message exceeds max_frame")
            task_obj = decode_json_text(payload)
            candidates.append((task_obj, (self.name, self.cfg.channel_id, ts),
                               ts, f"slack/{ts}", len(payload.encode("utf-8"))))
        if max_ts is not None:
            self._oldest_ts = max_ts
        task = self._pick_task_from_objects(candidates)
        if task is None:
            self.logger.log("INFO", "poll.no_task", 0, "no new slack task message",
                            remote_addr=resp.remote_addr, bytes_=len(resp.body), duration_ms=resp.duration_ms)
            return FetchResult("none", status=resp.status, bytes_=len(resp.body))
        return FetchResult("task", task=task, status=resp.status, bytes_=len(resp.body),
                           resource_ref=task.resource_ref)

    def post_result(self, task: Task, result_obj: dict[str, Any]) -> None:
        url = f"{self.cfg.api_base}/chat.postMessage"
        text = SLACK_RESULT_PREFIX + compact_json(result_obj)
        body = compact_json({"channel": self.cfg.channel_id, "text": text}).encode("utf-8")
        if len(body) > self.cfg.max_frame:
            raise CsKfError(3, "E_FRAME", "slack result message exceeds max_frame")
        headers = {"Authorization": f"Bearer {self.cfg.saas_token}",
                   "Content-Type": "application/json; charset=utf-8", "Accept": "application/json"}
        obj, resp = self._slack_call("POST", url, headers, body, idempotent=False, task_id=task.tid)
        # 结果消息自身也要推进 oldest，避免下一轮再把它读回（它不是任务，但会浪费一次扫描）。
        result_ts = obj.get("ts")
        if isinstance(result_ts, str):
            try:
                if self._oldest_ts is None or float(result_ts) > float(self._oldest_ts):
                    self._oldest_ts = result_ts
            except ValueError:
                pass
        self.logger.log("INFO", "result.sent", 0,
                        f"result posted to slack channel: task_rc={result_obj['rc']} task_err={result_obj['err']}",
                        task_id=task.tid, remote_addr=resp.remote_addr, bytes_=len(body),
                        duration_ms=resp.duration_ms)


# ---- 7.5 Amazon S3：SigV4 签名、GetObject 条件读取、PutObject 覆盖写回 ----

def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def sigv4_headers(method: str, url: str, region: str, access_key: str, secret_key: str,
                  payload: bytes, now_utc: _dt.datetime, extra_headers: Mapping[str, str]) -> dict[str, str]:
    """生成 AWS Signature Version 4 请求头（S3 用）。

    返回包含 Host、x-amz-date、x-amz-content-sha256、Authorization 以及调用方传入的额外头。
    步骤：规范化请求 -> 待签字符串 -> 派生签名密钥 -> Authorization。秘密只在内存参与 HMAC，不进日志。
    """
    parts = urllib.parse.urlsplit(url)
    host = parts.netloc
    amz_date = now_utc.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now_utc.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(payload).hexdigest()

    # 参与签名的头：host 与所有调用方提供的头；名字转小写、值去首尾空白并合并连续空格。
    to_sign: dict[str, str] = {"host": host, "x-amz-content-sha256": payload_hash, "x-amz-date": amz_date}
    for key, value in extra_headers.items():
        lk = key.lower().strip()
        if lk == "authorization":
            continue
        to_sign[lk] = re.sub(r"\s+", " ", value.strip())
    names = sorted(to_sign.keys())
    canonical_headers = "".join(f"{name}:{to_sign[name]}\n" for name in names)
    signed_headers = ";".join(names)

    canonical_uri = parts.path or "/"
    canonical_query = parts.query or ""
    canonical_request = "\n".join([
        method.upper(), canonical_uri, canonical_query, canonical_headers, signed_headers, payload_hash,
    ])
    scope = f"{date_stamp}/{region}/{S3_SERVICE}/aws4_request"
    string_to_sign = "\n".join([
        "AWS4-HMAC-SHA256", amz_date, scope, hashlib.sha256(canonical_request.encode("utf-8")).hexdigest(),
    ])
    k_date = _hmac_sha256(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, S3_SERVICE)
    k_signing = _hmac_sha256(k_service, "aws4_request")
    signature = hmac.new(k_signing, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    headers = dict(extra_headers)
    headers["Host"] = host
    headers["x-amz-date"] = amz_date
    headers["x-amz-content-sha256"] = payload_hash
    headers["Authorization"] = (
        f"AWS4-HMAC-SHA256 Credential={access_key}/{scope}, SignedHeaders={signed_headers}, Signature={signature}"
    )
    return headers


class S3Backend(SaasBackend):
    """Amazon S3 适配器：GET 对象（If-None-Match）取任务；PUT 同一对象覆盖写回结果。

    - <CHANNEL_ID> 在本后端表示对象键（key），<BUCKET> 与 <CLOUD_REGION> 取 D02 占位符。
    - 路径风格 URL：{api_base}/{bucket}/{key}，GET/PUT 都由 SigV4 签名；GET 空载荷哈希，
      PUT 对结果体哈希；PutObject 携带 If-Match=任务 ETag，控制器若同时改写对象会得到 412。
    - 条件读取：S3 GetObject 支持 If-None-Match/If-Modified-Since，ETag 未变返回 304（不计传输数据）。
    - 写回语义：S3 无 POST 对象接口，用 PutObject（PUT）覆盖任务对象为结果；下一轮读取看到 result
      对象即视为无任务并 304，避免对象未清空导致重复执行。
    """

    supports_conditional = True
    name = "s3"

    def _object_url(self) -> str:
        bucket = urllib.parse.quote(self.cfg.bucket, safe="")
        key = urllib.parse.quote(self.cfg.channel_id, safe="/")
        return f"{self.cfg.api_base}/{bucket}/{key}"

    def _signed(self, method: str, url: str, payload: bytes, extra: Mapping[str, str]) -> dict[str, str]:
        now = _dt.datetime.now(_dt.timezone.utc)
        return sigv4_headers(method, url, self.cfg.cloud_region, self.cfg.aws_access_key_id,
                             self.cfg.aws_secret_access_key, payload, now, extra)

    def fetch_task(self) -> FetchResult:
        key = self._etag_key(self.name, self.cfg.bucket, self.cfg.channel_id)
        etag = self.etags.get(key)
        url = self._object_url()
        extra: dict[str, str] = {"Accept": "application/json"}
        if etag:
            extra["If-None-Match"] = etag
        headers = self._signed("GET", url, b"", extra)
        resp = self._send("GET", url, headers, None, idempotent=True)
        if resp.status == 304:
            self.logger.log("INFO", "poll.not_modified", 0, "s3 object not modified (304); no new task",
                            remote_addr=resp.remote_addr, bytes_=0, duration_ms=resp.duration_ms)
            return FetchResult("not_modified", etag=etag, status=304, bytes_=0)
        if resp.status == 204:
            return FetchResult("none", status=204, bytes_=0)
        obj = decode_json_body(resp)
        new_etag = self._remember_etag(key, resp)
        if self._is_result_mailbox(obj):
            self.logger.log("INFO", "poll.no_task", 0, "s3 mailbox object already holds a result; no new task",
                            remote_addr=resp.remote_addr, bytes_=len(resp.body), duration_ms=resp.duration_ms)
            return FetchResult("none", etag=new_etag, status=resp.status, bytes_=len(resp.body))
        task = parse_task_object(obj, derive_parts=(self.name, self.cfg.bucket, self.cfg.channel_id),
                                 resource_ref=self.cfg.channel_id, source=f"s3/{self.cfg.bucket}/{self.cfg.channel_id}",
                                 raw_bytes=len(resp.body))
        if task.tid in self.handled:
            return FetchResult("none", etag=new_etag, status=resp.status, bytes_=len(resp.body))
        return FetchResult("task", task=task, etag=new_etag, status=resp.status,
                           bytes_=len(resp.body), resource_ref=task.resource_ref)

    def post_result(self, task: Task, result_obj: dict[str, Any]) -> None:
        url = self._object_url()
        payload = compact_json(result_obj).encode("utf-8")
        if len(payload) > self.cfg.max_frame:
            raise CsKfError(3, "E_FRAME", "s3 result object exceeds max_frame")
        key = self._etag_key(self.name, self.cfg.bucket, self.cfg.channel_id)
        extra: dict[str, str] = {"Content-Type": "application/json", "Accept": "application/json"}
        etag = self.etags.get(key)
        if etag:
            extra["If-Match"] = etag     # 条件写：对象被他人改动则 412 Precondition Failed，避免覆盖冲突
        headers = self._signed("PUT", url, payload, extra)
        resp = self._send("PUT", url, headers, payload, idempotent=False, task_id=task.tid)
        if not (200 <= resp.status < 300):
            raise CsKfError(3, "E_VERIFY", f"unexpected PUT status {resp.status}")
        if resp.headers.get("etag"):
            self.etags[key] = resp.headers["etag"].strip()
        self.logger.log("INFO", "result.sent", 0,
                        f"result written to s3 object: task_rc={result_obj['rc']} task_err={result_obj['err']}",
                        task_id=task.tid, remote_addr=resp.remote_addr, bytes_=len(payload),
                        duration_ms=resp.duration_ms)


# ---- 7.6 Notion：查询数据源页面，任务放在标题属性，结果写为页面评论 ----

class NotionBackend(SaasBackend):
    """Notion API 适配器：POST /data_sources/{id}/query 取页面任务；POST /comments 回传结果。

    - 必须带 Notion-Version 头（本卡固定 2026-12-01）；Authorization: Bearer <SAAS_TOKEN>。
    - 2026-12-01 起未指定 filter_properties 时查询只返回每页标题属性，因此任务 JSON 放在数据源
      的标题（title）属性中；适配器也兼容 rich_text 属性中的 JSON（旧版本行为）。
    - 分页：请求体 page_size、start_cursor；响应 results、has_more、next_cursor（游标按原样回传）。
      本卡最多翻 5 页（每页 10 条）寻找首个任务，防失控翻页。
    - 结果：POST /comments，parent.page_id 为页面 ID，rich_text 每项 ≤2000 字符、最多 100 项；
      连接需开启评论插入能力（默认关闭，未开启返回 403 → E_PERM）。
    """

    supports_conditional = False
    name = "notion"
    PAGE_SIZE = 10
    MAX_QUERY_PAGES = 5
    COMMENT_CHUNK_CHARS = 2000
    COMMENT_MAX_ITEMS = 100

    def _base_headers(self, with_json: bool = False) -> dict[str, str]:
        headers = {
            "Authorization": f"Bearer {self.cfg.saas_token}",
            "Notion-Version": NOTION_VERSION,
            "Accept": "application/json",
        }
        if with_json:
            headers["Content-Type"] = "application/json"
        return headers

    @staticmethod
    def _extract_texts_from_properties(properties: Any) -> Iterable[str]:
        """遍历页面 properties 中的 title / rich_text 数组，拼接 plain_text 供 JSON 解析。"""
        if not isinstance(properties, dict):
            return
        for prop in properties.values():
            if not isinstance(prop, dict):
                continue
            for field_name in ("title", "rich_text"):
                arr = prop.get(field_name)
                if not isinstance(arr, list):
                    continue
                pieces: list[str] = []
                for item in arr:
                    if not isinstance(item, dict):
                        continue
                    plain = item.get("plain_text")
                    if isinstance(plain, str):
                        pieces.append(plain)
                        continue
                    text = item.get("text")
                    if isinstance(text, dict) and isinstance(text.get("content"), str):
                        pieces.append(text["content"])
                if pieces:
                    yield "".join(pieces)

    def fetch_task(self) -> FetchResult:
        url = f"{self.cfg.api_base}/data_sources/{urllib.parse.quote(self.cfg.channel_id, safe='')}/query"
        headers = self._base_headers(with_json=True)
        query_body: dict[str, Any] = {"page_size": self.PAGE_SIZE}
        last_resp: Optional[HttpResponse] = None
        total_bytes = 0
        found_task: Optional[Task] = None
        pages_seen = 0
        while pages_seen < self.MAX_QUERY_PAGES and found_task is None:
            pages_seen += 1
            body = compact_json(query_body).encode("utf-8")
            # 查询是只读 POST，失败可按幂等重试（包括 529/5xx 退避）。
            resp = self._send("POST", url, headers, body, idempotent=True)
            if resp.status == 204:
                return FetchResult("none", status=204, bytes_=0)
            last_resp = resp
            total_bytes += len(resp.body)
            if total_bytes > self.cfg.max_frame:
                raise CsKfError(3, "E_FRAME", "notion query responses exceed max_frame")
            obj = decode_json_body(resp)
            if not isinstance(obj, dict) or not isinstance(obj.get("results"), list):
                raise CsKfError(3, "E_VERIFY", "notion query response missing results array")
            for page in obj["results"]:
                if found_task is not None:
                    break
                if not isinstance(page, dict):
                    continue
                page_id = page.get("id")
                if not isinstance(page_id, str) or not page_id:
                    continue
                # 2026-12-01 起默认仅返回 title；兼容旧版本的 rich_text。
                for text in self._extract_texts_from_properties(page.get("properties")):
                    stripped = text.strip()
                    if not stripped.startswith("{"):
                        continue
                    try:
                        task_obj = decode_json_text(stripped)
                    except CsKfError:
                        continue
                    if not isinstance(task_obj, dict) or "command" not in task_obj:
                        continue
                    task = parse_task_object(task_obj, derive_parts=(self.name, self.cfg.channel_id, page_id),
                                             resource_ref=page_id, source=f"notion/page/{page_id}",
                                             raw_bytes=len(stripped.encode("utf-8")))
                    if task.tid in self.handled:
                        continue                  # 进程内已回传的页面跳过，继续找本页/后续页的新任务
                    found_task = task
                    break
            if found_task is not None:
                break                             # 找到未处理任务即停止翻页，减少请求与配额消耗
            has_more = obj.get("has_more") is True
            next_cursor = obj.get("next_cursor")
            if not has_more or not isinstance(next_cursor, str) or not next_cursor:
                break
            # 游标是不透明值：不改写、不解析，原样作为 start_cursor 回传。
            query_body = {"page_size": self.PAGE_SIZE, "start_cursor": next_cursor}
        if found_task is None:
            self.logger.log("INFO", "poll.no_task", 0, "no notion task page found in scanned results",
                            remote_addr=last_resp.remote_addr if last_resp else None,
                            bytes_=total_bytes, duration_ms=last_resp.duration_ms if last_resp else None)
            return FetchResult("none", status=last_resp.status if last_resp else 0, bytes_=total_bytes)
        return FetchResult("task", task=found_task, status=last_resp.status if last_resp else 0,
                           bytes_=total_bytes, resource_ref=found_task.resource_ref)

    def post_result(self, task: Task, result_obj: dict[str, Any]) -> None:
        if not task.resource_ref:
            raise CsKfError(3, "E_VERIFY", "notion page id missing for result comment")
        payload_text = compact_json(result_obj)
        chunks = [payload_text[i:i + self.COMMENT_CHUNK_CHARS]
                  for i in range(0, max(1, len(payload_text)), self.COMMENT_CHUNK_CHARS)]
        if len(chunks) > self.COMMENT_MAX_ITEMS:
            raise CsKfError(3, "E_FRAME", "notion comment exceeds 100 rich_text items")
        url = f"{self.cfg.api_base}/comments"
        body_obj = {
            "parent": {"page_id": task.resource_ref},
            "rich_text": [{"type": "text", "text": {"content": chunk}} for chunk in chunks],
        }
        body = compact_json(body_obj).encode("utf-8")
        if len(body) > self.cfg.max_frame:
            raise CsKfError(3, "E_FRAME", "notion comment request exceeds max_frame")
        headers = self._base_headers(with_json=True)
        resp = self._send("POST", url, headers, body, idempotent=False, task_id=task.tid)
        if not (200 <= resp.status < 300):
            raise CsKfError(3, "E_VERIFY", f"unexpected notion comment status {resp.status}")
        obj = decode_json_body(resp)
        if not isinstance(obj, dict) or obj.get("object") != "comment":
            raise CsKfError(3, "E_VERIFY", "notion comment response missing object=comment")
        self.logger.log("INFO", "result.sent", 0,
                        f"result posted as notion comment: task_rc={result_obj['rc']} task_err={result_obj['err']}",
                        task_id=task.tid, remote_addr=resp.remote_addr, bytes_=len(body),
                        duration_ms=resp.duration_ms)


def make_backend(cfg: Config, transport: Any, logger: Logger, clock: Any, rng: random.Random,
                 wall_now_s: Callable[[], float] = time.time) -> SaasBackend:
    """按 backend 字段实例化适配器；未知后端已在配置校验阶段拒绝。"""
    table: dict[str, type[SaasBackend]] = {
        "github_gist": GitHubGistBackend,
        "github_issues": GitHubIssuesBackend,
        "slack": SlackBackend,
        "s3": S3Backend,
        "notion": NotionBackend,
    }
    cls = table[cfg.backend]
    return cls(cfg, transport, logger, clock, rng, wall_now_s)


# ---------------------------------------------------------------------------
# 八、客户端主流程：GET 任务 -> 解析 JSON -> 执行（echo/dry-run）-> 写输出 -> POST 结果 -> 抖动休眠
# ---------------------------------------------------------------------------

def write_output_file(cfg: Config, text: str, logger: Logger, task_id: str) -> None:
    """把 echo 任务输出写入 <OUTPUT_FILE>（UTF-8，覆盖写，自动建父目录）。

    失败分支：父目录无法创建/无写权限 → E_PERM（rc 4）；其它 I/O 错误 → E_ARG（rc 1）。
    仅用于授权实验的记录文件，输出不含令牌；实验结束后删除。
    """
    path = Path(cfg.output_file)
    try:
        if path.parent and str(path.parent) not in ("", "."):
            path.parent.mkdir(parents=True, exist_ok=True)
        data = text.encode("utf-8")
        path.write_bytes(data)
    except PermissionError as exc:
        raise CsKfError(4, "E_PERM", "output_file is not writable", str(exc)[:128]) from None
    except OSError as exc:
        raise CsKfError(1, "E_ARG", "failed to write output_file", str(exc)[:128]) from None
    logger.log("INFO", "output.written", 0, f"echo output written to {cfg.output_file}",
               task_id=task_id, bytes_=len(text.encode("utf-8")))


class SaasPollClient:
    """一次轮询事务的编排：取任务、去重、执行、写输出（可选）、回传结果、记日志。"""

    def __init__(self, cfg: Config, backend: SaasBackend, logger: Logger):
        self.cfg = cfg
        self.backend = backend
        self.logger = logger

    def poll_once(self) -> None:
        outcome = self.backend.fetch_task()
        if outcome.kind == "task" and outcome.task is not None:
            task = outcome.task
            if task.tid in self.backend.handled:
                # 极端情况：后端缓存/游标未前进导致同一任务再次出现；只跳过不重复执行。
                self.logger.log("DEBUG", "task.duplicate", 0, "task already handled in this process; skipped",
                                task_id=task.tid)
                return
            self.logger.log("INFO", "task.recv", 0,
                            f"task parsed from {task.source}: command={task.command} args={len(task.args)}",
                            task_id=task.tid, bytes_=outcome.bytes_,
                            remote_addr=None)
            result = execute_task(task)
            result_obj = build_result_obj(task, result)
            result_bytes = len(compact_json(result_obj).encode("utf-8"))
            if result.rc == 0:
                # 只在 echo 成功时写本地输出；未知命令的拒绝文本不需要落盘。
                write_output_file(self.cfg, result.text, self.logger, task.tid)
            if result.rc != 0:
                self.logger.log("WARN", "task.rejected", result.rc, result.text, task_id=task.tid,
                                err=f"{result.err}: command not allowed")
            if self.cfg.dry_run:
                self.logger.log("INFO", "task.dry_run", 0,
                                f"dry-run: result not submitted (task_rc={result.rc} task_err={result.err})",
                                task_id=task.tid, bytes_=result_bytes)
                self.backend.handled.add(task.tid)
                return
            self.backend.post_result(task, result_obj)
            self.backend.handled.add(task.tid)
            return
        if outcome.kind == "not_modified":
            return                                # 已在适配器记 poll.not_modified，不重复记
        if outcome.kind == "gone":
            raise CsKfError(1, "E_NOT_FOUND", "channel is gone (HTTP 410); stop polling")
        # kind == "none"：无任务；只记 DEBUG，避免空闲轮询刷屏（INFO 以下默认不输出）。
        self.logger.log("DEBUG", "poll.idle", 0, "no task in this poll")


def run_poll_loop(cfg: Config, client: SaasPollClient, logger: Logger, rng: random.Random,
                  clock: Any) -> int:
    """有限（--max-polls N）或持续轮询循环；每轮后按 poll_interval×(1±jitter/100) 休眠。

    KeyboardInterrupt（Ctrl+C）按正常停止处理：记 poll.stop 并返回 0。
    任何请求重试耗尽后的 CsKfError 向上抛出，由 main 记录 fatal 并按 rc 退出（不吞错误）。
    """
    polls = 0
    while True:
        try:
            # 轮询开始前记 DEBUG，包含后端与间隔元信息（不含令牌）。
            logger.log("DEBUG", "poll.begin", 0,
                       f"polling backend={cfg.backend} interval={cfg.poll_interval}s jitter={cfg.jitter}%")
            client.poll_once()
            polls += 1
            if cfg.max_polls and polls >= cfg.max_polls:
                logger.log("INFO", "poll.done", 0, f"completed {polls} poll(s); exiting")
                return 0
            delay_ms = compute_poll_delay_ms(cfg.poll_interval, cfg.jitter, rng)
            logger.log("DEBUG", "poll.sleep", 0, f"sleeping {delay_ms} ms before next poll")
            clock.sleep_ms(delay_ms)
        except KeyboardInterrupt:
            logger.log("INFO", "poll.stop", 0, "interrupted by user; stopping")
            return 0


# ---------------------------------------------------------------------------
# 九、离线自检（--selftest）：MockTransport + FakeClock，不联网、不读写真实服务、不真实等待
# ---------------------------------------------------------------------------

def make_resp(status: int = 200, body: Any = None, headers: Optional[Mapping[str, str]] = None,
              remote: str = "127.0.0.1:443") -> HttpResponse:
    """构造自检用 HttpResponse：dict/list 自动编码为 JSON，headers 统一转小写。"""
    if body is None:
        raw = b""
    elif isinstance(body, (bytes, bytearray)):
        raw = bytes(body)
    elif isinstance(body, str):
        raw = body.encode("utf-8")
    else:
        raw = compact_json(body).encode("utf-8")
    return HttpResponse(status=status, headers={k.lower(): v for k, v in (headers or {}).items()},
                        body=raw, duration_ms=1, remote_addr=remote)


class MockTransport:
    """自检用假传输：按脚本返回 HttpResponse 或抛 TransportError，并记录每次调用用于断言。"""

    def __init__(self, script: Sequence[Any]):
        self.script = list(script)
        self.calls: list[dict[str, Any]] = []
        self.idx = 0

    def request(self, method: str, url: str, headers: Mapping[str, str],
                body: Optional[bytes] = None) -> HttpResponse:
        self.calls.append({"method": method, "url": url, "headers": dict(headers), "body": body})
        if self.idx >= len(self.script):
            raise AssertionError(f"MockTransport script exhausted at call {self.idx + 1}: {method} {url}")
        item = self.script[self.idx]
        self.idx += 1
        if isinstance(item, Exception):
            raise item
        if callable(item):
            return item(self.calls[-1])
        return item


def _selftest_config(backend: str = "github_gist", **overrides: Any) -> Config:
    # 全部是明显的虚构测试值，不是任何服务的真实凭据。
    cfg = Config(
        backend=backend,
        api_base={
            "github_gist": "https://api.github.com", "github_issues": "https://api.github.com",
            "slack": "https://slack.com/api", "s3": "https://s3.us-east-1.amazonaws.com",
            "notion": "https://api.notion.com/v1",
        }[backend],
        channel_id="cskf-lab-channel",
        poll_interval=30, jitter=20, max_frame=65536, output_file="./out/result.bin",
        log_level="ERROR", bucket="cskf-lab-bucket", cloud_region="us-east-1",
        saas_token="lab-only-saas-token-0000000000",
        aws_access_key_id="LABACCESSKEY00000001",
        aws_secret_access_key="lab-only-secret-key-0000000000",
        timeout_s=5.0, max_polls=0, dry_run=False,
    )
    for key, value in overrides.items():
        setattr(cfg, key, value)
    return cfg


def _assert(cond: bool, message: str) -> None:
    if not cond:
        raise AssertionError(message)


def _expect_cskf_error(fn: Callable[[], Any], rc: int, err: str, label: str) -> CsKfError:
    try:
        fn()
    except CsKfError as exc:
        _assert(exc.rc == rc and exc.err == err, f"{label}: expected rc={rc} {err}, got rc={exc.rc} {exc.err}")
        return exc
    raise AssertionError(f"{label}: expected CsKfError rc={rc} {err}, but call succeeded")


def _quiet_logger() -> Logger:
    return Logger("ERROR", stream=io.StringIO())


def selftest_1_config_and_validation(tmp_root: Path) -> None:
    """配置合并优先级、秘密来源、配置格式与校验失败退出码。"""
    cfg_file = tmp_root / "cskf-test.json"
    cfg_file.write_text(json.dumps({
        "backend": "slack", "channel_id": "CSKF-LAB-CHANNEL", "poll_interval": 40, "jitter": 10,
        "saas_token": "", "log_level": "INFO", "unknown_extra": 1,
    }), encoding="utf-8")
    env = {
        "CSKF_SAAS_TOKEN": "lab-only-env-token-1234567890",
        "CSKF_POLL_INTERVAL": "45",
        "CSKF_LOG_LEVEL": "WARN",
    }
    cfg = load_config(["--config", str(cfg_file), "--poll-interval", "50"], env)
    _assert(cfg.poll_interval == 50, "CLI must override env and JSON (poll_interval)")
    _assert(cfg.log_level == "WARN", "env must override JSON (log_level)")
    _assert(cfg.jitter == 10 and cfg.backend == "slack", "JSON fields applied")
    _assert(cfg.saas_token == "lab-only-env-token-1234567890", "env secret must override JSON")
    _assert(cfg.api_base == "https://slack.com/api", "default api_base for slack")

    # 环境变量整数解析失败 → E_VERIFY rc 3；JSON 类型不符 → E_VERIFY rc 3。
    _expect_cskf_error(lambda: load_config(["--config", str(cfg_file)], {**env, "CSKF_POLL_INTERVAL": "abc"}),
                       3, "E_VERIFY", "env int parse failure")
    bad_type = tmp_root / "bad-type.json"
    bad_type.write_text('{"poll_interval": "60", "saas_token": "lab-only-token-0123456789"}', encoding="utf-8")
    _expect_cskf_error(lambda: load_config(["--config", str(bad_type)], {}), 3, "E_VERIFY", "JSON type mismatch")
    # 重复键与非 UTF-8 → E_JSON rc 3。
    dup = tmp_root / "dup.json"
    dup.write_text('{"backend":"slack","backend":"s3"}', encoding="utf-8")
    _expect_cskf_error(lambda: load_config(["--config", str(dup)], {}), 3, "E_JSON", "duplicate JSON key")
    # 显式配置不存在 → E_ARG rc 1；未知参数 → E_ARG rc 1。
    _expect_cskf_error(lambda: load_config(["--config", str(tmp_root / "nope.json")], {}), 1, "E_ARG", "missing config")
    _expect_cskf_error(lambda: load_config(["--no-such-flag"], {}), 1, "E_ARG", "unknown flag")
    # 缺少令牌 / 明文公网 http / 越界 / '..' 输出路径 / 错误 backend → E_ARG rc 1。
    _expect_cskf_error(lambda: load_config([], {"CSKF_BACKEND": "slack"}), 1, "E_ARG", "missing token")
    _expect_cskf_error(lambda: load_config([], {"CSKF_SAAS_TOKEN": "lab-only-token-0123456789",
                                                "CSKF_API_BASE": "http://example.invalid/api"})
                       , 1, "E_ARG", "public plain http base rejected")
    _expect_cskf_error(lambda: load_config(["--jitter", "91"], {"CSKF_SAAS_TOKEN": "lab-only-token-0123456789"})
                       , 1, "E_ARG", "jitter out of range")
    _expect_cskf_error(lambda: load_config(["--output-file", "../escape.bin"],
                                           {"CSKF_SAAS_TOKEN": "lab-only-token-0123456789"})
                       , 1, "E_ARG", "output_file traversal")
    _expect_cskf_error(lambda: load_config(["--backend", "ftp"], {"CSKF_SAAS_TOKEN": "lab-only-token-0123456789"})
                       , 1, "E_ARG", "bad backend")
    # s3 不需要 saas_token，但必须有 AWS 访问密钥对；回环 http mock 允许。
    s3cfg = load_config(["--backend", "s3", "--channel-id", "cskf/task.json",
                         "--api-base", "http://127.0.0.1:4566"],
                        {"CSKF_AWS_ACCESS_KEY_ID": "LABACCESSKEY00000001",
                         "CSKF_AWS_SECRET_ACCESS_KEY": "lab-only-secret-key-0000000000"})
    _assert(s3cfg.api_base == "http://127.0.0.1:4566", "loopback http allowed for s3 mock")
    # 秘密不允许出现在命令行（未知参数）。
    _expect_cskf_error(lambda: load_config(["--saas-token", "x" * 20], {}), 1, "E_ARG", "secret on CLI rejected")


def selftest_2_clock_backoff_retry_headers() -> None:
    """轮询抖动范围、指数退避+抖动、Retry-After 与 x-ratelimit-reset 解析、假时钟。"""
    rng = random.Random(20261222)
    _assert(compute_poll_delay_ms(60, 0, rng) == 60000, "jitter=0 must be exact interval")
    for _ in range(300):
        ms = compute_poll_delay_ms(60, 20, rng)
        _assert(48000 <= ms <= 72000, f"poll delay out of [48s,72s]: {ms}")
    _assert(compute_poll_delay_ms(1, 90, rng) >= 100, "min delay clamp >= 10%")
    for _ in range(50):
        d1 = backoff_ms(1, rng)
        d2 = backoff_ms(2, rng)
        d_big = backoff_ms(20, rng)
        _assert(1500 <= d1 <= 2500, f"attempt1 backoff out of range: {d1}")
        _assert(3000 <= d2 <= 5000, f"attempt2 backoff out of range: {d2}")
        _assert(100 <= d_big <= 60000, f"backoff cap violated: {d_big}")
    _assert(parse_retry_after({"retry-after": "7"}) == 7, "integer Retry-After")
    _assert(parse_retry_after({"retry-after": "999"}) == 300, "Retry-After cap 300")
    _assert(parse_retry_after({"retry-after": "Wed, 21 Oct 2015 07:28:00 GMT"}) is None, "HTTP-date ignored")
    _assert(parse_retry_after({}) is None, "missing Retry-After")
    delay, basis = choose_retry_delay_ms({"retry-after": "3"}, 1, rng)
    _assert(delay == 3000 and basis == "retry-after", "Retry-After precedence")
    delay, basis = choose_retry_delay_ms({"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1012"},
                                         1, rng, wall_now_s=lambda: 1000.0)
    _assert(delay == 12000 and basis == "x-ratelimit-reset", "x-ratelimit-reset delta")
    delay, basis = choose_retry_delay_ms({}, 1, rng)
    _assert(1500 <= delay <= 2500 and basis == "backoff", "fallback backoff")
    fc = FakeClock()
    fc.sleep_ms(250.5)
    _assert(fc.sleeps == [250.5] and fc.now_ms() == 1250.5, "fake clock records and advances")


def selftest_3_task_parse_and_execute() -> None:
    """任务字段校验、tid 派生、echo 执行与未知命令拒绝（不创建子进程）。"""
    task = parse_task_object({"command": "echo", "args": ["alpha", "beta", "gamma"]},
                             derive_parts=("test", "chan", "res"), resource_ref="res", source="unit", raw_bytes=64)
    _assert(TID_RE.match(task.tid) is not None and task.timeout_s == 30, "derived tid and default timeout")
    res = execute_task(task)
    _assert(res.rc == 0 and res.err == "E_OK" and res.text == "alpha beta gamma", "echo joins args by space")
    result_obj = build_result_obj(task, res)
    _assert(result_obj["v"] == 1 and result_obj["type"] == "result" and result_obj["tid"] == task.tid
            and result_obj["rc"] == 0 and result_obj["err"] == "E_OK", "result object shape")
    unknown = parse_task_object({"tid": "0f1e2d3c4b5a6978", "command": "whoami"},
                                derive_parts=("x",), resource_ref="r", source="u", raw_bytes=10)
    bad = execute_task(unknown)
    _assert(bad.rc == 1 and bad.err == "E_ARG" and "not allowed" in bad.text, "non-echo command rejected rc=1")
    _expect_cskf_error(lambda: parse_task_object({"args": ["x"]}, derive_parts=("x",), resource_ref="r",
                                                source="u", raw_bytes=10), 3, "E_VERIFY", "missing command")
    _expect_cskf_error(lambda: parse_task_object({"command": "echo", "v": 2}, derive_parts=("x",),
                                                resource_ref="r", source="u", raw_bytes=10), 3, "E_VERSION", "bad v")
    _expect_cskf_error(lambda: parse_task_object({"command": "echo", "args": ["a"] * 33}, derive_parts=("x",),
                                                resource_ref="r", source="u", raw_bytes=10),
                       3, "E_VERIFY", "too many args")
    _expect_cskf_error(lambda: parse_task_object({"command": "echo", "args": ["x" * 513]}, derive_parts=("x",),
                                                resource_ref="r", source="u", raw_bytes=10),
                       3, "E_VERIFY", "arg too long")
    _expect_cskf_error(lambda: parse_task_object({"command": "echo", "tid": "ABCDEF0123456789"}, derive_parts=("x",),
                                                resource_ref="r", source="u", raw_bytes=10),
                       3, "E_VERIFY", "tid must be lowercase hex")


def selftest_4_github_gist_flow() -> None:
    """Gist：首次 200 取任务 + PATCH 写回；第二次带 If-None-Match 收到 304；任务被覆盖后不再执行。"""
    cfg = _selftest_config("github_gist", channel_id="0123456789abcdef0123456789abcdef")
    task_json = compact_json({"tid": "0f1e2d3c4b5a6978", "command": "echo", "args": ["gist", "ok"]})
    gist_body = {"id": cfg.channel_id, "truncated": False,
                 "files": {"task.json": {"filename": "task.json", "truncated": False, "content": task_json}}}
    transport = MockTransport([
        make_resp(200, gist_body, {"ETag": '"e1"'}),
        make_resp(200, {"id": cfg.channel_id}, {"ETag": '"e2"'}),
        make_resp(304, None, {"ETag": '"e2"'}),
    ])
    clock = FakeClock()
    logger = _quiet_logger()
    backend = make_backend(cfg, transport, logger, clock, random.Random(1))
    client = SaasPollClient(cfg, backend, logger)
    client.poll_once()
    _assert(len(transport.calls) == 2 and transport.calls[0]["method"] == "GET", "gist GET then PATCH")
    _assert("if-none-match" not in {k.lower() for k in transport.calls[0]["headers"]}, "first GET carries no ETag")
    _assert(transport.calls[0]["headers"]["X-GitHub-Api-Version"] == GITHUB_API_VERSION, "GitHub version header")
    _assert(transport.calls[0]["headers"]["Accept"] == "application/vnd.github+json", "GitHub accept header")
    _assert(transport.calls[1]["method"] == "PATCH", "result written via PATCH")
    patch_body = json.loads(transport.calls[1]["body"].decode("utf-8"))
    _assert("task.json" in patch_body["files"], "PATCH updates task.json")
    posted = json.loads(patch_body["files"]["task.json"]["content"])
    _assert(posted["rc"] == 0 and posted["data"] == "gist ok" and posted["tid"] == "0f1e2d3c4b5a6978",
            "PATCH carries result JSON")
    _assert(cfg.saas_token not in json.dumps(posted), "token never in result body")
    client.poll_once()
    _assert(len(transport.calls) == 3, "second poll only sends GET")
    _assert(transport.calls[2]["headers"].get("If-None-Match") == '"e2"', "conditional GET uses cached ETag")
    _assert(len(clock.sleeps) == 0, "client poll_once itself does not sleep")


def selftest_5_retry_rate_limit_and_backoff() -> None:
    """429 Retry-After、503 指数退避、写请求不重试 5xx、重试耗尽与传输层超时。"""
    rng = random.Random(7)
    cfg = _selftest_config("github_gist", channel_id="0123456789abcdef0123456789abcdef")
    task_json = compact_json({"tid": "0f1e2d3c4b5a6978", "command": "echo", "args": ["retry"]})
    gist_body = {"files": {"task.json": {"content": task_json}}, "truncated": False}
    # 429 Retry-After: 3 → 503 → 200；假时钟应记录 3000ms 与退避区间值。
    transport = MockTransport([
        make_resp(429, {"message": "slow down"}, {"Retry-After": "3"}),
        make_resp(503, {"message": "unavailable"}, {}),
        make_resp(200, gist_body, {"ETag": '"e1"'}),
        make_resp(200, {"id": cfg.channel_id}, {"ETag": '"e2"'}),
    ])
    clock = FakeClock()
    logger = _quiet_logger()
    backend = make_backend(cfg, transport, logger, clock, rng)
    backend.fetch_task()
    _assert(clock.sleeps[0] == 3000.0, "429 waits Retry-After seconds")
    _assert(3000 <= clock.sleeps[1] <= 5000, "503 after one retry waits attempt-2 backoff with jitter")

    # 429 连续 3 次耗尽 → rc 2 E_RATE_LIMIT，共 3 次请求、2 次等待。
    transport = MockTransport([
        make_resp(429, {}, {"Retry-After": "1"}), make_resp(429, {}, {"Retry-After": "1"}),
        make_resp(429, {}, {"Retry-After": "1"}),
    ])
    clock = FakeClock()
    backend = make_backend(cfg, transport, _quiet_logger(), clock, random.Random(8))
    _expect_cskf_error(backend.fetch_task, 2, "E_RATE_LIMIT", "429 exhausted")
    _assert(len(transport.calls) == 3 and clock.sleeps == [1000.0, 1000.0], "two waits before exhaustion")

    # 403 + Retry-After 属于次级限流 → 重试；无该头则为 E_PERM rc 4 不重试。
    transport = MockTransport([make_resp(403, {}, {"Retry-After": "1"}), make_resp(200, gist_body, {"ETag": '"e9"'})])
    clock = FakeClock()
    make_backend(cfg, transport, _quiet_logger(), clock, random.Random(9)).fetch_task()
    _assert(len(transport.calls) == 2 and clock.sleeps == [1000.0], "403 secondary limit retried with Retry-After")
    transport = MockTransport([make_resp(403, {"message": "forbidden"}, {})])
    backend = make_backend(cfg, transport, _quiet_logger(), FakeClock(), random.Random(9))
    _expect_cskf_error(backend.fetch_task, 4, "E_PERM", "plain 403 is permission error")
    _assert(len(transport.calls) == 1, "403 without retry-after not retried")

    # 401 → E_AUTH rc 4；410/404 → E_NOT_FOUND rc 1；301 不跟随 → E_VERIFY rc 3。
    for status, rc, err in ((401, 4, "E_AUTH"), (404, 1, "E_NOT_FOUND"), (410, 1, "E_NOT_FOUND"),
                            (301, 3, "E_VERIFY"), (412, 3, "E_VERIFY"), (413, 3, "E_FRAME")):
        tr = MockTransport([make_resp(status, {}, {"Location": "https://other.invalid/"})])
        be = make_backend(cfg, tr, _quiet_logger(), FakeClock(), random.Random(10))
        _expect_cskf_error(be.fetch_task, rc, err, f"HTTP {status} mapping")
        _assert(len(tr.calls) == 1, f"HTTP {status} not retried")

    # 传输超时：GET 重试后退避；消耗完 → rc 2 E_TIMEOUT。
    transport = MockTransport([TransportError("E_TIMEOUT", "request timed out"),
                               TransportError("E_TIMEOUT", "request timed out"),
                               make_resp(200, gist_body, {"ETag": '"e3"'})])
    clock = FakeClock()
    make_backend(cfg, transport, _quiet_logger(), clock, random.Random(11)).fetch_task()
    _assert(len(transport.calls) == 3 and len(clock.sleeps) == 2, "timeouts retried twice then success")
    _assert(1500 <= clock.sleeps[0] <= 2500 and 3000 <= clock.sleeps[1] <= 5000,
            "network retry uses attempt-1 then attempt-2 backoff with jitter")
    transport = MockTransport([TransportError("E_TIMEOUT", "t")] * 3)
    backend = make_backend(cfg, transport, _quiet_logger(), FakeClock(), random.Random(12))
    _expect_cskf_error(backend.fetch_task, 2, "E_TIMEOUT", "timeout exhausted")
    # 证书校验失败不重试 → rc 3 E_VERIFY。
    transport = MockTransport([TransportError("E_VERIFY", "certificate verify failed")])
    backend = make_backend(cfg, transport, _quiet_logger(), FakeClock(), random.Random(13))
    _expect_cskf_error(backend.fetch_task, 3, "E_VERIFY", "TLS verify failure not retried")
    _assert(len(transport.calls) == 1, "TLS failure not retried")

    # 写请求（PATCH）遇 503 不重试，直接 rc 2 E_INTERNAL；遇 429 仍可重试。
    task = Task(tid="0f1e2d3c4b5a6978", command="echo", args=["x"], timeout_s=30, resource_ref="task.json")
    transport = MockTransport([make_resp(503, {})])
    backend = make_backend(cfg, transport, _quiet_logger(), FakeClock(), random.Random(14))
    _expect_cskf_error(lambda: backend.post_result(task, {"v": 1, "type": "result", "rc": 0, "err": "E_OK",
                                                          "data": "x", "tid": task.tid, "ts": 0}),
                       2, "E_INTERNAL", "write 503 not retried")
    _assert(len(transport.calls) == 1, "PATCH failed once without retry")
    transport = MockTransport([make_resp(429, {}, {"Retry-After": "2"}), make_resp(200, {"id": cfg.channel_id})])
    clock = FakeClock()
    backend = make_backend(cfg, transport, _quiet_logger(), clock, random.Random(15))
    backend.post_result(task, {"v": 1, "type": "result", "rc": 0, "err": "E_OK", "data": "x",
                               "tid": task.tid, "ts": 0})
    _assert(len(transport.calls) == 2 and clock.sleeps == [2000.0], "write 429 retried after Retry-After")


def selftest_6_github_issues_flow() -> None:
    """Issues：跳过 PR、按 issue 正文解析任务、评论回传、进程内去重与 ETag 复用。"""
    cfg = _selftest_config("github_issues", channel_id="cskf-lab/private-repo")
    issue_task = {"tid": "1111222233334444", "command": "echo", "args": ["issue", "ok"]}
    issues = [
        {"number": 1, "body": "ordinary text, not a task", "id": 101},
        {"number": 2, "body": compact_json({"command": "echo", "args": ["should", "skip"]}),
         "id": 102, "pull_request": {"url": "https://api.github.com/repos/cskf-lab/private-repo/pulls/2"}},
        {"number": 7, "body": compact_json(issue_task), "id": 107},
    ]
    transport = MockTransport([
        make_resp(200, issues, {"ETag": '"issues-e1"'}),
        make_resp(201, {"id": 9001}, {"ETag": '"irrelevant"'}),
        make_resp(200, issues, {"ETag": '"issues-e2"'}),
    ])
    clock = FakeClock()
    logger = _quiet_logger()
    backend = make_backend(cfg, transport, logger, clock, random.Random(21))
    client = SaasPollClient(cfg, backend, logger)
    client.poll_once()
    _assert(len(transport.calls) == 2, "GET issues then POST comment")
    _assert(transport.calls[0]["url"].startswith("https://api.github.com/repos/cskf-lab/private-repo/issues?"),
            "issues list URL")
    _assert(transport.calls[1]["method"] == "POST" and
            transport.calls[1]["url"].endswith("/repos/cskf-lab/private-repo/issues/7/comments"),
            "comment posted to issue 7, PR skipped")
    comment_body = json.loads(transport.calls[1]["body"].decode("utf-8"))
    posted = json.loads(comment_body["body"])
    _assert(posted["tid"] == "1111222233334444" and posted["data"] == "issue ok" and posted["rc"] == 0,
            "comment body carries result JSON")
    # 下一轮列表再次返回同一 issue（评论不改变 issue body），进程内 handled 去重，不再评论。
    client.poll_once()
    _assert(len(transport.calls) == 3, "second poll only GET (task deduplicated in-process)")
    _assert(transport.calls[2]["headers"].get("If-None-Match") == '"issues-e1"',
            "issues conditional header uses previous ETag")


def selftest_7_slack_flow() -> None:
    """Slack：ok 字段检查、前缀任务解析、oldest 增量、错误码映射与 ok:false 限流重试。"""
    cfg = _selftest_config("slack", channel_id="C000LAB0001")
    task_text = SLACK_TASK_PREFIX + compact_json({"tid": "aaaa1111bbbb2222", "command": "echo", "args": ["slack"]})
    history = {"ok": True, "messages": [
        {"ts": "1700000002.000200", "text": SLACK_RESULT_PREFIX + "{}"},
        {"ts": "1700000001.000100", "text": task_text},
    ], "has_more": False, "response_metadata": {"next_cursor": ""}}
    transport = MockTransport([
        make_resp(200, history),
        make_resp(200, {"ok": True, "channel": cfg.channel_id, "ts": "1700000003.000300"}),
        make_resp(200, {"ok": True, "messages": [], "has_more": False}),
    ])
    clock = FakeClock()
    logger = _quiet_logger()
    backend = make_backend(cfg, transport, logger, clock, random.Random(31))
    client = SaasPollClient(cfg, backend, logger)
    client.poll_once()
    _assert(transport.calls[0]["url"].startswith("https://slack.com/api/conversations.history?"), "history URL")
    _assert(transport.calls[0]["headers"]["Authorization"].startswith("Bearer lab-only-"), "Slack Bearer header")
    _assert(transport.calls[1]["url"] == "https://slack.com/api/chat.postMessage", "postMessage URL")
    post_body = json.loads(transport.calls[1]["body"].decode("utf-8"))
    _assert(post_body["channel"] == "C000LAB0001" and post_body["text"].startswith(SLACK_RESULT_PREFIX),
            "Slack result message prefix")
    posted = json.loads(post_body["text"][len(SLACK_RESULT_PREFIX):])
    _assert(posted["tid"] == "aaaa1111bbbb2222" and posted["data"] == "slack", "Slack result JSON")
    client.poll_once()
    _assert("oldest=1700000003.000300" in transport.calls[2]["url"],
            "second history call uses oldest=max ts including posted result")

    # 错误映射：missing_scope → 4/E_PERM；invalid_auth → 4/E_AUTH；channel_not_found → 1；普通 200 错误。
    for err_code, rc, short in (("missing_scope", 4, "E_PERM"), ("invalid_auth", 4, "E_AUTH"),
                                ("token_revoked", 4, "E_AUTH"), ("channel_not_found", 1, "E_NOT_FOUND"),
                                ("not_in_channel", 4, "E_PERM"), ("invalid_arguments", 3, "E_VERIFY")):
        tr = MockTransport([make_resp(200, {"ok": False, "error": err_code})])
        be = make_backend(_selftest_config("slack", channel_id="C000LAB0001"), tr, _quiet_logger(),
                          FakeClock(), random.Random(32))
        _expect_cskf_error(be.fetch_task, rc, short, f"slack error {err_code}")
        _assert(len(tr.calls) == 1, f"slack error {err_code} not retried")

    # HTTP 200 + ratelimited + Retry-After: 2 → 等待 2000ms 后重试成功。
    transport = MockTransport([
        make_resp(200, {"ok": False, "error": "ratelimited"}, {"Retry-After": "2"}),
        make_resp(200, {"ok": True, "messages": [], "has_more": False}),
    ])
    clock = FakeClock()
    make_backend(cfg, transport, _quiet_logger(), clock, random.Random(33)).fetch_task()
    _assert(len(transport.calls) == 2 and clock.sleeps == [2000.0], "slack soft rate limit retried")
    # HTTP 429 也由 _send 处理并重试。
    transport = MockTransport([make_resp(429, {}, {"Retry-After": "1"}),
                               make_resp(200, {"ok": True, "messages": [], "has_more": False})])
    clock = FakeClock()
    make_backend(cfg, transport, _quiet_logger(), clock, random.Random(34)).fetch_task()
    _assert(len(transport.calls) == 2 and clock.sleeps == [1000.0], "slack HTTP 429 retried")


def selftest_8_s3_sigv4_flow() -> None:
    """S3：SigV4 头存在且不含密钥明文、GetObject If-None-Match/304、PutObject If-Match 写回。"""
    cfg = _selftest_config("s3", channel_id="cskf/task.json")
    task_obj = {"tid": "5555666677778888", "command": "echo", "args": ["s3", "ok"]}
    raw_task = compact_json(task_obj).encode("utf-8")
    transport = MockTransport([
        make_resp(200, raw_task, {"ETag": '"s3-e1"'}),
        make_resp(200, None, {"ETag": '"s3-e2"'}),
        make_resp(304, None, {"ETag": '"s3-e2"'}),
    ])
    clock = FakeClock()
    logger = _quiet_logger()
    backend = make_backend(cfg, transport, logger, clock, random.Random(41))
    client = SaasPollClient(cfg, backend, logger)
    client.poll_once()
    _assert(len(transport.calls) == 2, "S3 GET then PUT")
    get_call, put_call = transport.calls[0], transport.calls[1]
    _assert(get_call["method"] == "GET" and get_call["url"] ==
            "https://s3.us-east-1.amazonaws.com/cskf-lab-bucket/cskf/task.json", "S3 path-style URL")
    auth = get_call["headers"]["Authorization"]
    _assert(auth.startswith("AWS4-HMAC-SHA256 Credential=LABACCESSKEY00000001/"), "SigV4 credential scope")
    _assert("/us-east-1/s3/aws4_request," in auth and "SignedHeaders=accept;host;" in auth,
            "SigV4 region/service and sorted signed headers")
    _assert("Signature=" in auth and cfg.aws_secret_access_key not in json.dumps(get_call["headers"]),
            "secret key never appears in headers")
    _assert(get_call["headers"]["x-amz-content-sha256"] == EMPTY_SHA256, "GET signs empty payload hash")
    _assert("If-None-Match" not in get_call["headers"], "first S3 GET has no If-None-Match")
    _assert(put_call["method"] == "PUT" and put_call["headers"].get("If-Match") == '"s3-e1"',
            "PUT uses If-Match with task ETag")
    put_hash = hashlib.sha256(put_call["body"]).hexdigest()
    _assert(put_call["headers"]["x-amz-content-sha256"] == put_hash, "PUT signs payload hash")
    put_json = json.loads(put_call["body"].decode("utf-8"))
    _assert(put_json["rc"] == 0 and put_json["data"] == "s3 ok", "PUT body is result JSON")
    client.poll_once()
    _assert(len(transport.calls) == 3 and transport.calls[2]["headers"].get("If-None-Match") == '"s3-e2"',
            "second S3 GET uses If-None-Match")
    # 304 直接 no task。
    _assert(transport.idx == 3, "all mocked S3 calls consumed")
    # 同一输入签名的确定性（固定时间），以及不同 payload 产生不同签名。
    now = _dt.datetime(2026, 12, 22, 8, 0, 0, tzinfo=_dt.timezone.utc)
    h1 = sigv4_headers("GET", "https://s3.us-east-1.amazonaws.com/b/k", "us-east-1", "AK", "SK", b"", now, {})
    h2 = sigv4_headers("GET", "https://s3.us-east-1.amazonaws.com/b/k", "us-east-1", "AK", "SK", b"", now, {})
    h3 = sigv4_headers("GET", "https://s3.us-east-1.amazonaws.com/b/k", "us-east-1", "AK", "SK", b"x", now, {})
    _assert(h1["Authorization"] == h2["Authorization"] and h1["Authorization"] != h3["Authorization"],
            "SigV4 deterministic per payload")
    _assert(h1["x-amz-date"] == "20261222T080000Z", "SigV4 UTC date stamp")


def selftest_9_notion_flow() -> None:
    """Notion：Notion-Version 头、数据源查询 + 游标翻页、标题属性任务、评论回传、429/529 重试。"""
    cfg = _selftest_config("notion", channel_id="d9824bdc-8445-4327-be8b-5b47500af6ce")

    def page(pid: str, task: dict[str, Any]) -> dict[str, Any]:
        return {"object": "page", "id": pid, "properties": {
            "Name": {"id": "title", "type": "title",
                     "title": [{"type": "text", "plain_text": compact_json(task),
                                "text": {"content": compact_json(task)}}]}}}

    task = {"tid": "9999aaaabbbbcccc", "command": "echo", "args": ["notion"]}
    first_page = {"object": "list", "results": [page("page-1", task)], "has_more": True, "next_cursor": "opaque-cursor-1"}
    transport = MockTransport([
        make_resp(200, first_page),
        make_resp(200, {"object": "comment", "id": "comment-1"}),
        make_resp(200, {"object": "list", "results": [], "has_more": False, "next_cursor": None}),
    ])
    clock = FakeClock()
    logger = _quiet_logger()
    backend = make_backend(cfg, transport, logger, clock, random.Random(51))
    client = SaasPollClient(cfg, backend, logger)
    client.poll_once()
    _assert(len(transport.calls) == 2, "Notion query then comment POST")
    q = transport.calls[0]
    _assert(q["method"] == "POST" and q["url"] ==
            "https://api.notion.com/v1/data_sources/d9824bdc-8445-4327-be8b-5b47500af6ce/query", "query URL")
    _assert(q["headers"]["Notion-Version"] == NOTION_VERSION, "Notion-Version header on query")
    _assert(q["headers"]["Authorization"].startswith("Bearer lab-only-"), "Notion Bearer header")
    _assert(json.loads(q["body"]) == {"page_size": 10}, "query body page_size")
    c = transport.calls[1]
    _assert(c["url"] == "https://api.notion.com/v1/comments" and c["headers"]["Notion-Version"] == NOTION_VERSION,
            "comment URL and version header")
    cbody = json.loads(c["body"])
    _assert(cbody["parent"] == {"page_id": "page-1"}, "comment parent page_id")
    sent = json.loads("".join(item["text"]["content"] for item in cbody["rich_text"]))
    _assert(sent["tid"] == "9999aaaabbbbcccc" and sent["data"] == "notion", "comment carries result JSON")
    # 第二轮：结果为空列表 → none；虽然第一页游标仍在，但不重复评论。
    client.poll_once()
    _assert(len(transport.calls) == 3, "second poll only queries")
    _assert("start_cursor" not in json.loads(transport.calls[2]["body"]), "first query has no cursor")

    # 游标翻页：第一页 has_more=true 且无任务，第二页有任务 → 第二次查询带 start_cursor 原值。
    page2 = {"object": "list", "results": [page("page-2", task)], "has_more": False, "next_cursor": None}
    transport = MockTransport([
        make_resp(200, {"object": "list", "results": [], "has_more": True,
                        "next_cursor": "opaque-cursor-1"}),
        make_resp(200, page2),
        make_resp(200, {"object": "comment", "id": "comment-2"}),
    ])
    backend = make_backend(cfg, transport, _quiet_logger(), FakeClock(), random.Random(52))
    client = SaasPollClient(cfg, backend, _quiet_logger())
    client.poll_once()
    _assert(json.loads(transport.calls[1]["body"]) == {"page_size": 10, "start_cursor": "opaque-cursor-1"},
            "next page sends opaque start_cursor")
    _assert(json.loads(transport.calls[2]["body"])["parent"] == {"page_id": "page-2"}, "second page task replied")

    # 429 Retry-After: 4 → 等待 4000ms 重试；529 按 5xx 退避重试（只读查询可重试）。
    transport = MockTransport([
        make_resp(429, {"object": "error", "status": 429, "code": "rate_limited"}, {"Retry-After": "4"}),
        make_resp(529, {"object": "error", "status": 529, "code": "service_overload"}),
        make_resp(200, {"object": "list", "results": [], "has_more": False, "next_cursor": None}),
    ])
    clock = FakeClock()
    make_backend(cfg, transport, _quiet_logger(), clock, random.Random(53)).fetch_task()
    _assert(len(transport.calls) == 3 and clock.sleeps[0] == 4000.0 and 3000 <= clock.sleeps[1] <= 5000,
            "Notion 429 Retry-After then 529 attempt-2 backoff")


def selftest_10_dry_run_and_output_file(tmp_root: Path) -> None:
    """dry-run：写 echo 输出到 <OUTPUT_FILE>、不发结果；未知命令仍回传拒绝结果但不写输出文件。"""
    out_file = tmp_root / "nested" / "result.txt"
    cfg = _selftest_config("github_gist", channel_id="0123456789abcdef0123456789abcdef",
                           dry_run=True, output_file=str(out_file))
    task_json = compact_json({"tid": "0f1e2d3c4b5a6978", "command": "echo", "args": ["file", "content"]})
    transport = MockTransport([make_resp(200, {"files": {"task.json": {"content": task_json}},
                                               "truncated": False}, {"ETag": '"d1"'})])
    logger = _quiet_logger()
    client = SaasPollClient(cfg, make_backend(cfg, transport, logger, FakeClock(), random.Random(61)), logger)
    client.poll_once()
    _assert(len(transport.calls) == 1, "dry-run must not POST/PATCH result")
    _assert(out_file.read_text(encoding="utf-8") == "file content", "echo output written to output_file")

    # 未知命令：dry-run 下不写输出文件；非 dry-run 下 PATCH 一份 rc=1/E_ARG 的 result。
    unknown_json = compact_json({"tid": "deadbeefdeadbeef", "command": "whoami", "args": []})
    cfg2 = _selftest_config("github_gist", channel_id="0123456789abcdef0123456789abcdef", dry_run=False,
                            output_file=str(tmp_root / "never.txt"))
    transport = MockTransport([
        make_resp(200, {"files": {"task.json": {"content": unknown_json}}, "truncated": False}, {"ETag": '"u1"'}),
        make_resp(200, {"id": "g"}, {"ETag": '"u2"'}),
    ])
    logger = _quiet_logger()
    client = SaasPollClient(cfg2, make_backend(cfg2, transport, logger, FakeClock(), random.Random(62)), logger)
    client.poll_once()
    _assert(len(transport.calls) == 2, "rejected task still posts result")
    sent = json.loads(json.loads(transport.calls[1]["body"])["files"]["task.json"]["content"])
    _assert(sent["rc"] == 1 and sent["err"] == "E_ARG", "unknown command result rc=1 E_ARG")
    _assert(not (tmp_root / "never.txt").exists(), "rejected task writes no output file")


def selftest_11_log_format_and_redaction() -> None:
    """D02 日志字段、级别过滤、单行截断与令牌不落日志。"""
    buf = io.StringIO()
    logger = Logger("INFO", stream=buf)
    logger.log("DEBUG", "hidden.event", 0, "should be filtered")
    _assert(buf.getvalue() == "", "DEBUG filtered at INFO")
    logger.log("WARN", "task.sample", 2, "line1\nline2 " + "x" * 400, task_id="0f1e2d3c4b5a6978",
               err="E_ARG: bad field", remote_addr="127.0.0.1:8443", bytes_=12, duration_ms=3)
    lines = buf.getvalue().splitlines()
    _assert(len(lines) == 1, "one JSONL line per event")
    rec = json.loads(lines[0])
    for key in ("ts", "level", "component", "event", "session_id", "task_id", "rc", "msg"):
        _assert(key in rec, f"log field missing: {key}")
    _assert(rec["component"] == COMPONENT and rec["session_id"] == "" and rec["task_id"] == "0f1e2d3c4b5a6978",
            "log fixed fields")
    _assert(rec["ts"].endswith("Z") and "T" in rec["ts"] and len(rec["ts"]) == 24, "RFC3339 UTC ms ts")
    _assert("\n" not in rec["msg"] and len(rec["msg"]) <= 256, "msg single line <=256 chars")
    _assert(rec["err"] == "E_ARG: bad field" and rec["remote_addr"] == "127.0.0.1:8443"
            and rec["bytes"] == 12 and rec["duration_ms"] == 3, "optional fields")
    logger.log("ERROR", "fatal", 4, "auth failed", err="E_AUTH: token rejected (len=24)")
    rec2 = json.loads(buf.getvalue().splitlines()[1])
    _assert("bytes" not in rec2 and "remote_addr" not in rec2, "absent optional fields omitted")


def run_selftest() -> int:
    """运行全部离线自检用例；任一断言失败记 E_VERIFY 并返回 3。"""
    import tempfile
    logger = Logger("INFO")
    cases: list[tuple[str, Callable[[Path], None]]] = [
        ("config_and_validation", selftest_1_config_and_validation),
        ("clock_backoff_retry_headers", lambda _: selftest_2_clock_backoff_retry_headers()),
        ("task_parse_and_execute", lambda _: selftest_3_task_parse_and_execute()),
        ("github_gist_flow", lambda _: selftest_4_github_gist_flow()),
        ("retry_rate_limit_and_backoff", lambda _: selftest_5_retry_rate_limit_and_backoff()),
        ("github_issues_flow", lambda _: selftest_6_github_issues_flow()),
        ("slack_flow", lambda _: selftest_7_slack_flow()),
        ("s3_sigv4_flow", lambda _: selftest_8_s3_sigv4_flow()),
        ("notion_flow", lambda _: selftest_9_notion_flow()),
        ("dry_run_and_output_file", selftest_10_dry_run_and_output_file),
        ("log_format_and_redaction", lambda _: selftest_11_log_format_and_redaction()),
    ]
    passed = 0
    try:
        with tempfile.TemporaryDirectory(prefix="cskf-saas-selftest-") as td:
            tmp_root = Path(td)
            for name, fn in cases:
                try:
                    fn(tmp_root)
                except AssertionError as exc:
                    logger.log("ERROR", "selftest.fail", 3, f"case {name} failed: {exc}",
                               err="E_VERIFY: assertion failed")
                    return rc_for_err("E_VERIFY")
                except CsKfError as exc:
                    logger.log("ERROR", "selftest.fail", exc.rc, f"case {name} raised {exc.err}: {exc.msg}",
                               err=exc.err_field())
                    return exc.rc if exc.rc else 3
                except Exception as exc:      # 防御：自检自身缺陷也按校验失败退出 3，不抛裸堆栈
                    logger.log("ERROR", "selftest.fail", 3, f"case {name} unexpected {type(exc).__name__}: {exc}",
                               err="E_VERIFY: unexpected selftest exception")
                    return 3
                passed += 1
                logger.log("INFO", "selftest.case", 0, f"case {name}: ok")
    except OSError as exc:
        logger.log("ERROR", "selftest.fail", 1, "cannot create temporary directory for selftest",
                   err=f"E_ARG: {exc}")
        return 1
    logger.log("INFO", "selftest.ok", 0, f"all {passed}/{len(cases)} offline cases passed (mock transport, no network)")
    return 0


# ---------------------------------------------------------------------------
# 十、入口：--help / --selftest / 正常轮询；统一异常处理与退出码
# ---------------------------------------------------------------------------

def main(argv: Sequence[str]) -> int:
    # 1) 先解析命令行；--help 与 --selftest 不读取配置、不读取秘密。
    try:
        opts = parse_cli(argv)
    except CsKfError as exc:
        Logger("INFO").log("ERROR", "fatal", exc.rc, exc.msg, err=exc.err_field())
        return exc.rc
    if opts.help:
        sys.stdout.write(usage_text())
        return 0
    if opts.selftest:
        return run_selftest()

    logger = Logger("INFO")
    try:
        cfg = load_config(argv)
        logger = Logger(cfg.log_level)
        # 记录合并结果（不含令牌；只写后端、通道、间隔、超时、是否 dry-run）。
        logger.log("INFO", "config.loaded", 0,
                   f"backend={cfg.backend} channel_id={cfg.channel_id} poll_interval={cfg.poll_interval}s "
                   f"jitter={cfg.jitter}% max_frame={cfg.max_frame} timeout={cfg.timeout_s}s "
                   f"dry_run={cfg.dry_run} saas_token=*** aws_secret_access_key=***")
        rng = random.Random()                       # 轮询抖动与退避抖动共用一个进程内随机源
        clock = MonoClock()
        transport = HttpTransport(cfg.timeout_s, cfg.max_frame)
        backend = make_backend(cfg, transport, logger, clock, rng)
        client = SaasPollClient(cfg, backend, logger)
        return run_poll_loop(cfg, client, logger, rng, clock)
    except CsKfError as exc:
        logger.log("ERROR", "fatal", exc.rc, exc.msg, err=exc.err_field())
        return exc.rc
    except KeyboardInterrupt:
        logger.log("INFO", "poll.stop", 0, "interrupted by user; stopping")
        return 0
    except BrokenPipeError:
        return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
```
条件：仅在已授权的自有测试账号与私有空间运行；先以最小权限令牌注入环境变量（GitHub/Slack/Notion 用 `CSKF_SAAS_TOKEN`，S3 用 `CSKF_AWS_ACCESS_KEY_ID` 与 `CSKF_AWS_SECRET_ACCESS_KEY`），不把令牌写入源码、配置范本或提交记录；默认只执行 `echo` 且不创建子进程，`--dry-run` 不回传结果；明文 `http` 仅允许回环 mock；不自动跟随 HTTP 重定向。`<API_BASE>` 指向各后端官方基址或本地 mock，不使用真实攻击基础设施。
检测/噪声：运行后在所选 SaaS 侧留下周期性 API 调用（带固定实验 UA `CSKF-Lab-SaaSPoll/1.0`、条件请求或游标）、Gist/Issue 评论/Slack 消息/S3 对象/Notion 标题与评论的写入记录；本机留下 JSONL 日志、`<OUTPUT_FILE>` 输出文件以及 `py_compile` 生成的 `__pycache__`；本卡输出不含令牌，但网络侧 `Authorization` 头包含真实令牌。观测见「对应检测观测」。

校验：`python -m py_compile 云SaaS轮询.py && python 云SaaS轮询.py --selftest`（Python 3.11+，仅标准库；`--selftest` 不需要令牌、不联网）。本机以 Python 3.13.14 运行上述离线自检，11/11 用例通过（配置合并与校验、轮询抖动与退避、任务解析与 echo 拒绝、Gist 304/PATCH、429/503/超时重试与写请求不重试、Issues 评论、Slack `ok` 与限流、S3 SigV4 与 If-Match、Notion 版本头/游标/评论、dry-run 与输出文件、日志字段与脱敏）；**未对真实 GitHub/Slack/S3/Notion 服务实测**，证据状态为「文档核对」。运行示例（Bash，先把占位符换成本人测试值）：`export CSKF_SAAS_TOKEN='<SAAS_TOKEN>'` 后执行 `python 云SaaS轮询.py --backend github_gist --channel-id <CHANNEL_ID> --max-polls 1 --dry-run 2>saas.jsonl`，确认日志与 `<OUTPUT_FILE>` 正常后再去掉 `--dry-run` 做单次回传练习。

## 预期行为与失败分支

正常链路：`config.loaded` → 按后端发送带鉴权的任务读取请求（条件请求或游标）→ `200` 且资源含合法任务时解析为 `task.recv`，`echo` 拼接 `args` 并以单个空格分隔写入 `<OUTPUT_FILE>`（`output.written`）→ 非 `--dry-run` 时把结果对象写回（`result.sent`，Gist PATCH / Issue 评论 / Slack 消息 / S3 PUT / Notion 评论）→ 把 `tid` 加入进程内 `handled` → 若未达 `--max-polls`，按 `poll_interval ×（1 ± jitter/100）` 休眠进入下一轮（`poll.sleep` 仅 `DEBUG`）→ 达到轮数记 `poll.done` 退出 0。下一轮若资源未变：Gist/S3 带 `If-None-Match` 得 `304`（`poll.not_modified`）；Slack 无新消息；Notion 扫描无新任务页。

| 情况 | 程序行为 | 退出码 | 短码/日志 |
| --- | --- | --- | --- |
| 未知参数、缺值、数字格式错、数值越界、缺必填令牌、后端/通道/桶/区域格式非法、`api_base` 非 https（非回环）或含 userinfo、`output_file` 含 `..` | 不联网，立即退出 | 1 | `E_ARG`（`fatal`） |
| 显式 `--config`/`CSKF_CONFIG` 不存在或不可读；配置文件 >1 MiB 之外的读取失败 | 立即退出 | 1 | `E_ARG`（读取失败在代码中按不可读处理） |
| 配置文件带 BOM、非 UTF-8、JSON 语法错误、重复键、`NaN/Infinity`、顶层非对象、超过 1 MiB；响应体为空/带 BOM/非法 UTF-8/非法 JSON | 立即退出 | 3 | `E_JSON` |
| JSON 字段类型不符、环境变量整数解析失败、任务对象缺 `command`、`args` 超限、`tid` 非法、结果/评论响应缺必需字段 | 立即退出 | 3 | `E_VERIFY` |
| 任务 `v` 不是 1 | 立即退出，不提交结果 | 3 | `E_VERSION` |
| 任务 `command` 不是 `echo`（如 `whoami`） | 不执行，回传 `rc=1`、`err=E_ARG` 的拒绝结果并记 `task.rejected`；进程继续/记 `poll.done` 退出 0；不写输出文件 | 0（任务结果 `rc=1`） | `E_ARG`（结果对象） |
| 请求或响应、Gist 文件内容、任务/结果对象超过 `<MAX_FRAME>`，或 Gist `truncated:true` | 立即退出 | 3 | `E_FRAME` |
| `401`；Slack `invalid_auth`/`not_authed`/`token_expired`/`token_revoked`/`account_inactive`；Notion `unauthorized` | 不重试，立即退出 | 4 | `E_AUTH` |
| `403` 作用域/权限不足（GitHub token 缺 Gist/Issues 写权限、Slack `missing_scope`/`not_in_channel`、S3 `AccessDenied`、Notion 未开启评论能力）；`403` 不带限流头 | 不重试，立即退出 | 4 | `E_PERM`（Slack `missing_scope` 日志提示需 `channels:history`/`chat:write`，不含令牌） |
| `403` 带 `Retry-After` 或 `x-ratelimit-remaining: 0`（GitHub 次级限流） | 与 `429` 同路径：等待后重试，最多 3 次 | 2（耗尽） | `E_RATE_LIMIT` |
| `429 Too Many Requests`（GitHub/Slack/Notion），或 Slack HTTP 200 的 `ok:false,error:"ratelimited"` | 按 `Retry-After` 秒数等待（封顶 300 秒；缺失时退回指数退避+抖动）后重试；第 3 次仍限流退出 | 2 | `request.rate_limited`/`slack.rate_limited` → `E_RATE_LIMIT` |
| `500`/`502`/`503`/`504`/Notion `529 service_overload`、S3 `503 SlowDown` | 只读请求按 2 s、4 s（±25% 抖动，上限 60 s）退避重试 2 次后仍失败退出；写请求不重试直接退出 | 2 | `request.backoff` → `E_INTERNAL`（`529` 同） |
| DNS 解析失败、连接被拒/重置、TLS 握手失败、HTTP 协议错误 | 只读请求按指数退避+抖动重试，耗尽退出；写请求不重试；Slack/Notion 软错误不适用 | 2 | `E_NET` |
| 连接或读写超时（单次 `<timeout>`，默认 15 秒） | 只读请求退避重试，耗尽退出；写请求不重发（可能已生效，重发会重复） | 2 | `E_TIMEOUT` |
| TLS 证书不受信任或主机名不匹配 | 不重试，立即退出 | 3 | `E_VERIFY` |
| `404`（资源不存在；私有仓库无权限也可能返回 404）或 `410 Gone`（资源被删除/永久不可用） | 不重试，立即退出；`410` 提示 channel gone | 1 | `E_NOT_FOUND` |
| `412 Precondition Failed`（S3 `If-Match` 发现任务对象被并发改写）、`422 Unprocessable Entity`、异常 `3xx`（不跟随重定向） | 不重试，立即退出 | 3 | `E_VERIFY` |
| 响应超限 `413` | 不重试，立即退出 | 3 | `E_FRAME` |
| 输出文件父目录无法创建或写被拒 | 立即退出 | 4 | `E_PERM` |
| 输出文件其它 I/O 错误 | 立即退出 | 1 | `E_ARG` |
| 用户 Ctrl+C（`KeyboardInterrupt`） | 记 `poll.stop`，正常停止 | 0 | — |
| 配额与限流 | 重试耗尽后按 `E_RATE_LIMIT` 退出 2；长时间持续限流时缩短轮询频率或停止实验，不通过并发/多令牌绕过配额 | 2 | `E_RATE_LIMIT` |

说明：GitHub Issues 列表端点的官方参考页未单独列出 `304` 状态码，而 GitHub 最佳实践说明多数端点返回 `ETag` 并支持条件请求；代码在收到 `200` 时照常解析，收到 `304` 时按无新任务处理，两种响应都兼容。Slack 与 Notion 官方文档没有 ETag 条件请求，代码不为它们发送 `If-None-Match`。结果对象 `rc` 与进程退出码只在 `0`–`4` 上数值一致；未知命令的任务结果 `rc=1` 不代表进程失败。

## 对应检测观测

以下按官方文档与库内检测资料整理，供授权方在自己的 SaaS 审计日志、出口代理与主机日志中核对；本卡未采集真实服务的审计事件，具体事件名/字段以测试账号所在计划的日志导出为准，未写入的细项标“写卡时回填”。

- **服务端审计与访问记录**：
  - GitHub：组织/企业审计日志与 API 请求日志（如启用 log streaming/audit log API）记录令牌或 OAuth 应用、操作者、仓库/Gist 目标、来源 IP 与时间；重点看自有测试 Gist 的 PATCH、测试仓库 Issue 列表读取与 Issue 评论创建。Gist 与 Issues 的 API 访问是否逐条进入审计取决于账号计划与日志配置（具体 `action` 名称写卡时回填）。
  - Slack：工作区管理后台审计日志与企业版审计日志 API、应用访问日志记录方法调用、应用/用户、IP、时间与结果；对应 `conversations.history` 周期读取与 `chat.postMessage` 写入，错误侧可见 `missing_scope`、`not_in_channel`、`ratelimited` 及 429 的 `Retry-After`（字段名写卡时回填）。
  - Amazon S3：CloudTrail **数据事件**（默认不开启，需为测试桶启用）记录 `eventName` 为 `GetObject`/`PutObject`、`eventSource` 为 `s3.amazonaws.com`、`requestParameters.bucketName` 与对象键、`sourceIPAddress`、`userAgent`、`errorCode`（如 `AccessDenied`、`PreconditionFailed`）与 `eventTime`；S3 服务器访问日志另有请求行、状态码、字节数与 ETag/条件请求结果。`304` 是否单独记入访问日志与计费以 AWS 实际记录为准。
  - Notion：工作区审计日志（企业版功能）与连接活动记录可核对集成对测试数据源的查询与评论创建、连接能力变更与来源；具体事件字段与是否覆盖评论写操作写卡时回填。
- **出站网络与节奏**：目的域名依次为 `api.github.com`、`slack.com`、`s3.<CLOUD_REGION>.amazonaws.com`、`api.notion.com`（或本地 mock 回环地址）；同一进程按 `poll_interval ×（1 ± jitter/100）` 周期请求，抖动区间为设置值的 ±`jitter`%，没有抖动时呈固定周期。DNS 查询、代理 CONNECT 日志与 TLS SNI 可看到这些官方域名；HTTPS 下请求路径与头部只在代理终止 TLS 或对应 SaaS 服务端可见。
- **应用层特征（授权方可观测时）**：固定 `User-Agent: CSKF-Lab-SaaSPoll/1.0`（出现在请求头；属实验标识，易被修改，不能作唯一判据）；GitHub 请求带 `Accept: application/vnd.github+json`、`X-GitHub-Api-Version: 2026-03-10`，Gist 为 `GET/PATCH /gists/{id}`，Issues 为 `GET /repos/{owner}/{repo}/issues` 与 `POST …/issues/{n}/comments`，条件轮询时出现 `If-None-Match` 与 `304`；Slack 为 `GET /api/conversations.history` 与 `POST /api/chat.postMessage`，消息文本含 `CSKF_TASK ` / `CSKF_RESULT ` 前缀；S3 为 SigV4 `Authorization: AWS4-HMAC-SHA256 Credential=<AWS_ACCESS_KEY_ID>/…/s3/aws4_request`、`x-amz-content-sha256`，条件请求带 `If-None-Match`、覆盖写带 `If-Match`；Notion 带 `Notion-Version: 2026-12-01`，调用 `POST /v1/data_sources/{id}/query` 与 `POST /v1/comments`。这些都是“已获授权的实验通道”特征，正常自动化也可能使用同类 API，需要结合令牌归属、主机资产与时间相关性判定。
- **令牌权限与作用域异常**：只应看到测试令牌对单个私有资源的最小权限调用；出现为已有读自动化令牌新增 `gist`/`repo`/`chat:write`/`s3:PutObject`/Notion 评论能力，或同一令牌从非受管主机/非常规进程发起周期写调用，应重点核查。GitHub 与 Slack 对异常或越权调用会返回 401/403 并可能触发次级限流；Notion 未开启评论能力时写评论为 403；S3 签名或 IAM 不匹配为 403 `AccessDenied`。
- **ATT&CK 对照与库内检测映射**：T1102（Web Service，命令与控制）、T1102.002（Web Service: Bidirectional Communication）、T1071.001（Application Layer Protocol: Web Protocols）。T1102 官方页列有检测策略 DET0425「Suspicious Use of Web Services for C2」与分析项 AN1189–AN1192（异常进程访问 Web 服务、脚本/代理发起的 HTTPS Web 服务调用、无计划或非预期 API 调用），具体规则需按本方环境基线取舍。库内可衔接资料：[C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)（含明文 HTTP/S 与加密 TLS C2 的 T1071.001 检测条目）、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)、[Sysmon 日志采集](../../../../检测响应/Sysmon日志采集/README.md)（主机侧进程/网络关联）。库内专门的 ATT&CK 技术映射条目：写卡时回填。

## 清理与回滚

- **停止程序**：前台运行按 Ctrl+C（记 `poll.stop` 并退出 0），确认没有残留的 Python 进程继续请求（Windows 用任务管理器或 `Get-Process python`，Linux/macOS 用 `ps -ef | grep 云SaaS轮询`）；`--dry-run` 与 `--max-polls 1` 最易确认只执行一轮。
- **吊销与删除服务端测试资源（按实际用到的后端逐项做）**：
  - GitHub：在账号设置中吊销/删除本次测试 token；删除测试 Gist、测试 Issue 评论或整个测试仓库（仅删除自建内容）。
  - Slack：在应用管理页吊销/轮换 token 并从测试工作区卸载测试应用；删除测试频道中的 `CSKF_TASK`/`CSKF_RESULT` 消息或整个测试频道。
  - S3：停用或删除测试访问密钥（`AWS_ACCESS_KEY_ID` 对应项）；删除测试对象、桶内其余测试内容或测试桶，删除或收紧只授予该对象的 IAM 策略/用户。
  - Notion：在集成设置中移除/刷新本次测试连接令牌，按需关闭评论能力；删除测试页面、评论与测试数据源，撤销页面共享。
- **清理本地状态与文件**：清除当前 shell 的 `CSKF_SAAS_TOKEN`、`CSKF_AWS_ACCESS_KEY_ID`、`CSKF_AWS_SECRET_ACCESS_KEY`（Bash `unset …`，PowerShell `Remove-Item Env:…`）；删除重定向的 `saas.jsonl` 日志、`<OUTPUT_FILE>`（如 `out/result.bin`）、运行期间临时创建且含令牌的 `cskf.json`、`python -m py_compile` 生成的 `__pycache__`。ETag 缓存与 `handled` 集合只在本进程内存，退出即清除，程序不写任何缓存文件。
- **凭据轮换**：若令牌或密钥曾出现在屏幕、日志、聊天或提交记录中，按已泄露处理：先吊销/轮换，再清理对应文件与历史记录；确认测试期间日志只有 `saas_token=***`/`aws_secret_access_key=***` 而没有令牌原文。
- **复验**：用已吊销的旧令牌调用对应 API 应得到 401/403；测试 Gist、Issue、Slack 频道、S3 对象与 Notion 数据源/评论已删除或不可见；新旧会话中不再存在 `CSKF_*` 测试环境变量；工作目录不含 `__pycache__`、日志、输出文件或含密钥的配置临时文件。

## 来源与许可

### 库内文件

- [数据契约](../../../../../项目文档/数据契约.md)：代码卡卡头、代码单元、收尾四节与写入边界。
- [写作规范](../../../../../项目文档/写作规范.md)：写法与详尽注释要求。
- [代码卡组装公共约定](../../../../../项目文档/代码卡组装/公共约定.md)（R-C2X-D02）：占位符、配置注入、日志字段与退出码/短码。
- [协议与帧格式约定](../协议与帧格式约定.md)（R-C2X-D03）：任务/结果业务字段参考（本卡不使用外层信封与分片）。
- [自研 HTTP(S) C2 服务端 API 契约](../server/API契约.md)（R-C2X-D04）：说明本卡与自研端点 `/register`、`/poll`、`/result` 的差异。
- [控制通道与远程任务代码卡 README](../README.md)：目录导航与 R-C2X-09 用途说明。
- [C2 流量与协议特征检测映射](../../C2流量与协议特征/检测映射.md)、[控制通道的审计、隔离、可停止性与检测关联](../../控制通道审计隔离与停止条件.md)、[网络检测与协议日志检测映射](../../../../检测响应/检测工程与证据/网络检测与协议日志/检测映射.md)、[Sysmon 日志采集 README](../../../../检测响应/Sysmon日志采集/README.md)：检测观测衔接资料（只作相对链接，未复制其正文）。
- [RED-C2X-HANDOFF.md](../../../../../RED-C2X-HANDOFF.md)：R-C2X-09 需求行、使用说明与完成标准。

### 官方文档与第三方资料（取得日期 2026-12-22）

| 来源 | URL | 核对内容 |
| --- | --- | --- |
| GitHub Docs：Best practices for using the REST API | <https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api> | 经身份验证的条件请求（`ETag` + `If-None-Match`）未变化返回 `304` 且不计主限流；稳定参数以获得更多 `304`；处理 `x-ratelimit-remaining`/`x-ratelimit-reset`、`Retry-After` 与次级限流；不跟随未确认的重定向需自行处理 |
| GitHub Docs：REST API endpoints for gists | <https://docs.github.com/en/rest/gists/gists> | `GET /gists/{gist_id}`、`PATCH /gists/{gist_id}`、Bearer 头、`gist` scope / Gists 写权限、响应码含 `304`、`files` 结构、单文件 1 MB 与 300 文件截断、列表 `per_page` 最大 100 与 `since` |
| GitHub Docs：REST API endpoints for issues | <https://docs.github.com/en/rest/issues/issues> | `GET /repos/{owner}/{repo}/issues`、`per_page` 最大 100、`since` 等参数、PR 也出现在 Issues 列表（`pull_request` 键）、细粒度 Issues 读权限及评论所需写权限、私有仓库无权限可能 404（最佳实践页说明） |
| GitHub Docs：REST API endpoints for events（`ETag`/`X-Poll-Interval` 示例） | <https://docs.github.com/en/rest/activity/events> | 轮询用 `ETag` 与 `If-None-Match` 收到 `304` 且速率限制不变；`X-Poll-Interval` 指定最小轮询间隔（本卡未调用该端点，只核对机制） |
| Slack Developer Docs：Rate limits | <https://docs.slack.dev/apis/web-api/rate-limits> | Web API Tier 1–4（Tier 1 1+/分、Tier 2 20+/分、Tier 3 50+/分、Tier 4 100+/分）；按方法×工作区×应用；`429` + `Retry-After`；`chat.postMessage` 每频道约 1 条/秒、工作区每分钟数百条；非 Marketplace 应用更低限额 |
| Slack Developer Docs：conversations.history | <https://docs.slack.dev/reference/methods/conversations.history> | `GET https://slack.com/api/conversations.history`；`channels:history` 等 scope；`channel` 必填，`limit` 最大 999，`cursor`/`next_cursor` 与 `oldest`/`latest` 分页；必须检查 `ok` 字段；Tier 3 与未上架应用限制 |
| Slack Developer Docs：chat.postMessage | <https://docs.slack.dev/reference/methods/chat.postMessage> | `POST https://slack.com/api/chat.postMessage`；`chat:write` scope；`token` 与 `channel` 必填；支持 `application/json`；响应 `ok`/`channel`/`ts`/`message`；特殊限流与 `ratelimited`/`missing_scope` 等错误 |
| Amazon S3 API Reference：GetObject | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetObject.html> | 支持 `If-None-Match`（ETag 相同返回 `304`）、`If-Match`（不同返回 `412`）、`If-Modified-Since`/`If-Unmodified-Since`；`404`/`403` 依 `s3:ListBucket` 权限而定；SSE-KMS 需 KMS 权限 |
| Amazon S3 User Guide：Conditional requests | <https://docs.aws.amazon.com/AmazonS3/latest/userguide/conditional-requests.html> | 条件读支持 `GET`/`HEAD`/`COPY`，基于 ETag 或修改时间；条件写可用于 `PutObject` 等；条件请求不额外收费，失败请求按原费率计费 |
| Amazon S3 API Reference：ListObjectsV2 | <https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListObjectsV2.html> | `GET /?list-type=2`；单次最多 1000 键；`prefix`、`continuation-token`、`max-keys`、`start-after`；响应 `IsTruncated`、`NextContinuationToken`、`KeyCount`、`Contents`（`Key`/`LastModified`/`ETag`/`Size`）；该页未列出条件请求头 |
| Notion Docs：Request limits | <https://developers.notion.com/reference/request-limits> | 每连接 60 秒窗口 180 次（Business/Enterprise 600 次）与工作区共享额度；数据源查询约 3 次/秒独立限制；`429` + `Retry-After`（可为整数秒至 60 秒以上）；`529 service_overload` 同 429 处理；重试上限与退避抖动建议 |
| Notion Docs：Versioning | <https://developers.notion.com/reference/versioning> | `Notion-Version` 头必填，当前最新 `2026-12-01`；未版本化变更（新增字段、游标不透明、链接格式等）应忽略未知字段并原样回传游标 |
| Notion Docs：Pagination | <https://developers.notion.com/reference/pagination> | `start_cursor` 原样回传 `next_cursor`；`page_size` 多数端点 1–100；响应 `results`/`has_more`/`next_cursor`；`object:"list"` |
| Notion Docs：Query a data source | <https://developers.notion.com/reference/query-a-data-source> | `POST https://api.notion.com/v1/data_sources/{data_source_id}/query`；`Notion-Version` 必填；`page_size`/`start_cursor`、`filter_properties`；2026-12-01 起未给 `filter_properties` 只返回标题属性；404/429/503 响应说明 |
| Notion Docs：Create comment | <https://developers.notion.com/reference/create-a-comment> | `POST /v1/comments`；`parent.page_id`、`rich_text` 最多 100 项；连接需开启插入评论能力，未开启返回 403；`Notion-Version` 必填 |
| MITRE ATT&CK：T1102 Web Service | <https://attack.mitre.org/techniques/T1102/> | 技术定义、子技术 T1102.001–003、检测策略 DET0425 与分析项 AN1189–AN1192、最后修改 2026-09-03 |
| MITRE ATT&CK：T1102.002 Web Service: Bidirectional Communication | <https://attack.mitre.org/techniques/T1102/002/> | 命令与控制战术下的双向 Web 服务通信；最后修改 2026-09-03 |
| MITRE ATT&CK：T1071.001 Application Layer Protocol: Web Protocols | <https://attack.mitre.org/techniques/T1071/001/> | 命令与控制战术下的 Web 协议承载；最后修改 2026-09-11 |

### 许可

本卡源码与文字为项目原创内容，采用 MIT 许可，编写日期 2026-12-22。Python 为 Python Software Foundation 许可；GitHub、Slack、Amazon S3 与 Notion 的文档与 API 归各自发布方所有，MITRE ATT&CK 归 The MITRE Corporation 所有；以上仅作出处标注，未复制其代码或正文。示例中的令牌、通道 ID、对象键、任务/结果 ID、时间戳与字节数均为虚构测试值；文中不含真实凭据、真实私有资源标识或攻击者基础设施地址。

取得日期：2026-12-22。
