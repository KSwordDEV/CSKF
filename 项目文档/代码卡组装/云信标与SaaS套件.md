# 云信标与 SaaS 套件组装（R-C2X-D13）

> **过期说明提示（R-AUDIT-64，2026-12-24 核对，证据状态 `文档核对`）**：下文 L30、L867、L966（行号指插入本提示前的原文件）写「D17 尚未交付/未交付文档只写计划路径不建链接」。D17 [隔离靶场与证据规范](隔离靶场与证据规范.md) 现已交付且已标 `已交付`，快照准备、证据脱敏与留存规则请直接按该文执行；下方「未交付前先按公共约定第 4.3 节脱敏」的降级口径仅作历史记录。登记见 [目录设计.md](../目录设计.md#导航同步与过期说明登记r-audit-64)。

本文是 [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md) 中 R-C2X-D13 的组装配方：在已授权的隔离靶场、单机回环或自建测试账号中，按 [公共约定](公共约定.md)（R-C2X-D02）统一占位符、配置、日志与错误码，把云与 SaaS 通道代码卡（R-C2X-09、10、113–128）和自研 HTTP C2 服务端（R-C2X-95）组装成可离线自检、可回环复现、可在受控测试账号中逐通道验证的云信标与 SaaS 套件，并用令牌权限配额审计脚本（R-C2X-128）做上线前静态门禁。

配方状态：文档核对（2026-12-23）。关联代码卡在清单中均已标为「已交付」，其自身证据状态均为「文档核对」：09 卡的离线自检在编写环境跑过 11/11 用例，10 卡的 `--selftest` 在编写环境跑过 27 项 PASS、未部署到云平台，95 卡与其余通道卡多按标准库/官方文档静态编写，未在真实测试账号中做端到端实测。本配方只做静态核对与离线/回环步骤编排，不声称已完成真实云账号、真实 SaaS 工作区或公网测试域名的端到端验收，也不含靶场实测结果。文中命令与断言按各卡 `构建：`/`校验：`、本卡清理步骤与 D13 需求行写定；在授权测试账号执行后需另行回填证据状态与可迁移判读，不把文档核对写成靶场实测。

## 1. 目标、适用范围与安全边界

目标：用统一占位符与最小权限策略，完成一类「云通道信标」的组装与验证闭环：

1. 离线基线：对每张通道卡做语法检查与纯标准库/纯内存 `--selftest`，确认不联网、不读令牌即可通过。
2. 回环链路：在 `127.0.0.1` 上启动各卡自带的本地 mock 或回环 HTTP 模拟器，复现 `204/304` 无任务、`429` 限流退避、`401/403` 权限失败、结果写回与日志脱敏。
3. 受控测试账号：在专用测试账号、测试项目/工作区与 `.test` 保留测试域名下创建最小权限令牌、私有资源与审计告警，按「单次 `/poll` → 任务解析 → 受限执行 → 结果回传 → 审计核对 → 吊销清理」验证。
4. 上线前门禁：用 R-C2X-128 的 `audit_saas.py` 离线检查清单 `<MANIFEST>` 与策略 `<POLICY>`，发现宽权限、超额速率、长期未轮换、共享账号、审计缺失与告警缺项。
5. 失败与清理：覆盖 `204/304`、`429 Retry-After`、`5xx`、`401` 令牌失效/吊销、`403` scope 不足、`404/410` 资源失效与欠费/禁用，并能在实验后删除资源、吊销令牌、恢复快照。

适用范围：

- 仅限已授权的隔离靶场、单机回环、自建测试云账号/测试租户/测试工作区与自建的 `.test` 测试域名；不把他人账号、他人工作区、公共频道、生产桶/队列或真实业务域名用作任务/结果通道。
- 仅使用测试数据与教学动作：09 卡只执行 `echo` 与 `--dry-run`，10 卡默认仅允许 `echo`，其余通道卡以 `ping`/`echo` 或只解析不回显正文的受限动作验证；不投递真实载荷，不连接真实主机。
- 客户端与服务端默认都在回环：`127.0.0.1`、`<LOCAL_PORT>`（默认 `8080`）、10 卡默认 `http://127.0.0.1:8787`；跨主机验证只在隔离靶场私网地址（`10.0.0.0/8`、`172.16.0.0/12`、`192.168.0.0/16`）进行，不写公网 IP。
- 版本基线按 [公共约定](公共约定.md) 第 8 节：Python 3.11+、Node.js 20+（123 卡）、Go 1.22+（95 卡）、OpenSSL 3.2+（核对按 3.5 LTS）、curl 8.x、jq 1.7+、nginx 1.26+（仅作为本地回环反代时可选用）、Wrangler 3.80+（123 卡）、SAM CLI 1.100+（124 卡）、Mosquitto 2.x（125 卡）、Redis 7.2+（126 卡）。各卡第三方库的精确版本以卡头「依赖与版本」为准。

安全边界：

- 文档只写尖括号占位符与隔离靶场默认值：`<C2_HOST>`、`<C2_PORT>`、`<LOCAL_PORT>`、`<API_BASE>`、`<CHANNEL_ID>`、`<SAAS_TOKEN>`、`<AUTH_TOKEN>`、`<IMPLANT_ID>`、`<BUCKET>`、`<QUEUE_URL>`、`<TOPIC>`、`<CLOUD_REGION>`、`<FUNCTION_URL>`、`<MANIFEST>`、`<POLICY>` 等；示例中的 `127.0.0.1`、`8443`、`8787`、`lab.test`、`cskf-lab-*`、`a1b2c3d4e5f60718`、`0f1e2d3c4b5a6978` 均为虚构或回环值。不写真实云厂商 API 域名、账号 ID、工作区 ID、令牌、密钥、桶名、函数 URL、Webhook URL 或真实域名。
- 令牌与密钥只经环境变量 `CSKF_*` 或未入库的本地临时配置注入；不写入源码、命令行参数、文档示例、日志与提交记录。排查时只记长度、摘要或 `***`。SaaS 平台的令牌在服务端审计中属于可定位主体，本配方不提供隐藏归属、规避审计、绕过配额或滥用他人资源的方法。
- 测试账号必须是独立专用账号，不与个人或生产账号共用；测试资源使用 `cskf-lab-*` 前缀与私有可见性（私有仓库、私有频道、私有桶/队列、私有数据库页、App Folder），并禁止公共访问。
- 测试域名只用 `.test` 保留域名或仅本机/隔离网段的解析服务；涉及证书时只在隔离靶场目录用 OpenSSL 自签 CA、服务端与客户端证书，不提交私钥、不导入生产或公共信任库、不写进抓包归档。
- 开始前按项目计划中的隔离靶场证据规范准备主机/网络快照（D17 尚未交付，计划路径为 `项目文档/代码卡组装/隔离靶场与证据规范.md`），记录测试账号/资源清单、令牌创建时间、scope、审计保留期、配额与告警配置；改动在清理时逐项恢复。原始输出与脱敏按 D17 交付后的规则执行，未交付前先按 [公共约定](公共约定.md) 第 4.3 节脱敏。
- 导入与检索不执行文档中的代码；所有命令仅在实验者自有的隔离环境执行。云平台会产生资源与费用，测试后必须删除函数、URL 配置、Worker/路由、表、桶、队列、主题、订阅、日志组与测试证书。

## 2. 拓扑、通道分层与组件

### 2.1 三条验证路径

```text
路径 A：离线自检（不联网、不需要令牌）
  [卡内 --selftest / selftest.mjs / 内存 FakeCloudPort]
     ├─ 配置合并与严格 JSON 校验
     ├─ 任务解析、受限执行（echo/ping）、结果对象生成
     ├─ 错误码与退出码映射（E_ARG/E_JSON/E_VERIFY/E_FRAME/E_AUTH/E_PERM/E_RATE_LIMIT/E_TIMEOUT/E_INTERNAL）
     └─ 日志字段与脱敏断言（令牌只出现 *** 或长度）
         |
路径 B：单机回环（127.0.0.1）
  [测试控制器 / 卡内 mock] ── http://127.0.0.1:<LOCAL_PORT> ──► [回环模拟端点]
        │                                                      │
        ├─ 无任务：204（无响应体）或 304（ETag 未变）          │
        ├─ 有任务：200 + 任务 JSON / D03 task 信封             │
        ├─ 限流：429 + Retry-After → 退避后重试                │
        └─ 结果写回：200 ACK / PUT / PATCH                     │
         |
路径 C：受控测试账号 / 测试租户 / 测试工作区（仅授权隔离实验）
  [自建测试客户端] ── HTTPS 443 ──► [SaaS API / 云资源 / 自建测试域名]
        │                               ├─ 私有资源：Bucket/Queue/Topic/DB/Channel/Repo/Gist/Mailbox
        │                               ├─ 最小权限令牌（环境变量 CSKF_* 注入）
        │                               ├─ 审计日志（保留 >=30 天，告警 401/403/429/new_ip）
        │                               └─ 配额与限流（按平台响应头与控制台配额核对）
        └─ 自研 HTTP C2 服务端 R-C2X-95（回环对照：自签 TLS 1.3、204 空任务、令牌分开）
```

条件：三条路径都只用于已授权的隔离靶场或自建测试账号；真实测试账号路径必须叠加最小权限、专用账号、审计与配额上限，不在文档或配置中写真实端点与令牌。
检测/噪声：路径 A 不产生网络流量，但会在本机留下 `__pycache__`、配置与日志；路径 B 会产生回环连接、本地日志与 mock 数据；路径 C 会在平台审计/访问日志、指标、计费与邮件/消息内容中留下明确记录，属于高可见性通道。

### 2.2 组件与端口/端点占位

| 组件 | 对应卡 | 角色与数据流 | 地址/端口（占位） | 关键配置 |
| --- | --- | --- | --- | --- |
| 云 SaaS API 轮询客户端 | [R-C2X-09 云SaaS轮询](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/云SaaS轮询.md) | 五个后端（GitHub Gist/Issues、Slack、S3、Notion）轮询任务、写回结果；条件请求与游标、限流退避、`echo`/`--dry-run` | `<API_BASE>`（默认按后端取官方基址或 `http://127.0.0.1:<LOCAL_PORT>` mock） | `<BACKEND>`、`<CHANNEL_ID>`、`<SAAS_TOKEN>` 或 `<AWS_ACCESS_KEY_ID>`/`<AWS_SECRET_ACCESS_KEY>`、`<POLL_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<OUTPUT_FILE>`、`<LOG_LEVEL>` |
| 云函数/Serverless 端点 | [R-C2X-10 云函数C2](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/云函数C2.md) | Lambda handler + `--poll` 客户端 + `--selftest` 回环模拟；`GET /poll`（204/200）→ 受限执行 → `POST /result`（200 ACK） | `<FUNCTION_URL>`（默认 `http://127.0.0.1:8787`），本地回环随机端口自检 | `<IMPLANT_ID>`、`<AUTH_TOKEN>`、`<BEACON_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<MAX_ATTEMPTS>`、`<REQUEST_TIMEOUT>`、`<ALLOWED_COMMANDS>`、`<LOG_LEVEL>` |
| 自研 HTTP C2 服务端 | [R-C2X-95 自研HTTPC2服务端](../../知识库/网络流量/控制通道与远程任务/代码卡/server/自研HTTPC2服务端.md) | 回环对照服务端：注册、`GET /poll` 204 或任务、`POST /result` 落盘、`POST /task` 入队；自签 TLS 1.3；令牌与会话令牌分离 | 监听 `<LISTEN_ADDR>:<C2_PORT>`（默认 `127.0.0.1:8443`） | `<OPERATOR_TOKEN>`、`<AGENT_TOKEN_SEED>`、`<POLL_INTERVAL>`、`<JITTER>`、`<MAX_FRAME>`、`<TLS_CA>`、`<TLS_CERT>`、`<TLS_KEY>`、`<RESULTS_FILE>`、`<LOG_FILE>`、`<LOG_LEVEL>` |
| 协作/消息通道 | 113、114、117、118、119 | Bot 长轮询/网关/Webhook、频道历史、数据库/页面、文件游标；任务与结果以消息/页面/文件承载 | 各卡 `<*_API_BASE>`；测试时只连测试账号或回环 mock | 各卡令牌与频道/仓库/数据库/目录占位符；scopes 见第 5.6 节 |
| 代码/云文档与邮件通道 | 115、116 | Graph 邮件/OneDrive；GitHub Issues/Gist/Actions；delta/ETag/游标增量 | 各卡 `<*_API_BASE>`；测试账号与本地 mock 二选一 | 应用权限/最小 PAT；`<MAILBOX>`、`<SITE_ID>`、`<OWNER>`、`<REPO>` 等 |
| 对象/队列/存储通道 | 120、121、122、127 | AWS S3+SQS、Azure Blob+Queue、GCP GCS+Pub/Sub、预签名分块上传下载；结果先持久化再确认/删除消息 | `<BUCKET>`、`<QUEUE_URL>`、`<TOPIC>`、`<BLOB_ENDPOINT>`、`<QUEUE_ENDPOINT>`、`<CONTROL_URL>` | IAM/RBAC/自定义角色最小权限、SSE-KMS/托管标识/附加服务账号、租约与去重 |
| 边缘/Serverless 通道 | 123、124、10 | Cloudflare Worker+KV/D1、Lambda Function URL；`204` 空任务、原子租约、HMAC/令牌校验、本地模拟 | `<URI_PREFIX>`、`<FUNCTION_URL>`；本地 `wrangler dev --local` 回环；`sam validate` 离线校验 | `<CHANNEL_TOKEN>`/`<HMAC_SECRET>` 经 secret/环境变量注入；绑定仅必要 KV/D1/DynamoDB |
| Broker/缓存通道 | 125、126 | Mosquitto 2.x mTLS 发布订阅；Redis 7.2+ List+ACL+TLS；回环/隔离靶场自建实例 | `<MQTT_HOST>:<MQTT_PORT>`（默认占位 8883）、`<REDIS_HOST>:<REDIS_TLS_PORT>` | 自建 CA/客户端证书、ACL 仅限测试命名空间、关闭匿名与明文端口 |
| 令牌权限配额审计脚本 | [R-C2X-128 SaaS令牌权限配额审计脚本](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/SaaS令牌权限配额审计脚本.md) | 离线静态体检：凭据键/URL 扫描、scopes 子集、配额与最小间隔、TTL/轮换、专用账号、审计与告警 | 不联网，不监听 | `<MANIFEST>`、`<POLICY>`、`<REPORT_PATH>`、`<SAFETY_FACTOR>`、`<MAX_ROTATE_DAYS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` |
| 本地回环 mock / 测试控制器 | 各卡内置 mock 与自检；10 卡 `--selftest`；113–122、125–126 `--mock`/内存 `FakeCloudPort`；123 `selftest.mjs`/`wrangler d1 --local` | 模拟 204/304/200/401/403/409/429/5xx 与审计/状态，供离线复现 | 仅 `127.0.0.1:<LOCAL_PORT>` | 不连外网、不需要真实令牌；测试后删除 mock 状态与日志 |

### 2.3 与 D03/D04 的关系及差异

本配方统一沿用 D02 的占位符命名、四层配置优先级、JSON Lines 日志、退出码与错误短码，但不把云通道卡强行套进 D03/D04 的信封与端点：

- 09 卡只借用 [协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（D03）第 7.2、7.3 节的业务字段（任务 `command`/`args`/`timeout_s`，结果 `rc`/`err`/`data`），不使用 D03 外层信封与 4 字节长度前缀，也不调用 [server/API契约](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md)（D04）的 `/register`、`/poll`、`/result`；日志 `session_id` 固定空串；S3 用 `PutObject` 覆盖对象。
- 10 卡使用 D03 的 `task`/`result`/`ack`/`error` 信封与 D04 的 `/poll`、`/result` 路由语义，但省略 `/register`（首次 `/poll` 生成 `sid`）、任务租约与重投、多分片结果（只收 `seq=0,total=1`）、操作端 HTTP 接口与长轮询；错误响应 `sid`/`tid` 统一空串。需要完整 D04 语义时按 10 卡「与 D03/D04 的对应与差异」表补齐，不在配方层自行改码。
- 95 卡按需求行实现 `GET /poll`、`POST /task`、独立 JSON `/register` 与 `{task_id, command, args, timeout_s}` 任务响应，与 D04 的 `POST /poll` + `beacon` 信封、`/operator/tasks`、`/poll` 租约与 429 最小间隔不同；95 在本配方中作为回环对照服务端与 204/TLS/令牌分离的观测基线，不作为 09/10 客户端协议后端的默认替代。
- 113–127 各卡是独立教学实现：以 `--selftest`、`--mock`、内存 `FakeCloudPort` 或 `selftest.mjs` 验证逻辑；部分卡带 D03 信封字段（如 10、124），部分只约定业务对象与 HTTP 状态码。组装时先看各卡「与 D03/D04 的对应与差异」或「代码单元关键约定」，不要假设所有云卡能互换信封。
- 各卡记录的 API 版本头与限额可能是不同时点的值（例如 09 卡与 116/118 卡记录的 API 版本头不同，114 卡写消息正文 2000 字符，113 卡写 4096 字符），实现与验收以**当前所运行卡与其测试账号控制台**为准，不把一张卡的版本头硬套到另一张卡。

## 3. 卡清单与组件表（按组装顺序）

### 3.1 必选与可选卡

按 [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md)「组装配方总表」中「云与 SaaS 信标套件」一行：必选 09、10、95、113、114、123、127、D13；可选 115–122、124–126、128、D03、D04。本配方把 113–128 全部纳入逐卡核对，实际组装可分阶段：先完成 09/10/95 的离线与回环基线，再接入 113/114/123/127 的测试账号链路，其余可选卡按所需平台逐个加入。

| 编号 | 卡名与状态 | 职责 | 依赖与对接点 |
| --- | --- | --- | --- |
| R-C2X-09 | [channel/云SaaS轮询.md](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/云SaaS轮询.md)（已交付，文档核对；自检 11/11 在编写环境运行） | 五个 SaaS 后端轮询与结果写回：任务 JSON、`echo`/`--dry-run`、ETag/`If-None-Match`、`304`/`204`/`410`/`429 Retry-After`、退避与抖动、`time.monotonic()` | D02 配置/日志/退出码；D03 第 7.2、7.3 节业务字段；不调用 D04 端点；每后端最小权限见第 5.6 节 |
| R-C2X-10 | [channel/云函数C2.md](../../知识库/网络流量/控制通道与远程任务/代码卡/channel/云函数C2.md)（已交付，文档核对；`--selftest` 27 项 PASS 在编写环境运行、未部署） | Lambda handler + `--poll` 客户端 + `--selftest` 回环；`GET /healthz`、`GET /poll?id=<IMPLANT_ID>`（204/200 task）、`POST /result`（200 ACK）；单帧、内存存储、重试上限、`allowed_commands` | 近似 D04 路由语义；不实现 `/register`、租约、分片、操作端接口；`<FUNCTION_URL>` 默认回环 `8787` |
| R-C2X-95 | [server/自研HTTPC2服务端.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/自研HTTPC2服务端.md)（已交付，文档核对；未编译运行，含 `--selftest`） | Go 1.22+ HTTPS 服务端：`POST /register`、`GET /poll`（204 或任务）、`POST /result`、`POST /task`；会话令牌与操作员令牌分离；自签 TLS 1.3；结果原子落盘；优雅退出 | D02 占位符/日志/退出码；D04 差异见 95 卡第 10 条；回环 `<LISTEN_ADDR>:<C2_PORT>` |
| R-C2X-113 | [cloud/TelegramBot轮询通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/TelegramBot轮询通道.md)（已交付，文档核对） | Telegram Bot `getMe` 自检 → `getUpdates` 长轮询（`timeout`、`offset`、`allowed_updates`）→ 文本前缀任务解析 → `sendMessage` 回传（超 4096 字符分片）；`409` webhook 冲突、`429 retry_after` | 测试 Bot 与专用测试私聊/群；`<TELEGRAM_API_BASE>`、`<BOT_TOKEN>`、`<CHAT_ID>`、`<ALLOWED_USER_ID>`、`<TASK_PREFIX>`、`<LONG_POLL_SEC>`、`<STATE_FILE>` |
| R-C2X-114 | [cloud/Discord网关与Webhook通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/Discord网关与Webhook通道.md)（已交付，文档核对） | 网关发现、WSS `Hello`、`Identify`（限定三个 intent）、心跳、`MESSAGE_CREATE` 五重过滤、`message_reference` 回复、`Resume`；Webhook 仅结果出站与 REST 历史轮询；`4014/4004` 关闭码 | 测试服务器/频道；`<DISCORD_API_BASE>`、`<BOT_TOKEN>`、`<GUILD_ID>`、`<CHANNEL_ID>`、`<WEBHOOK_ID>`、`<WEBHOOK_TOKEN>`、`<TASK_PREFIX>`、`<LAST_MESSAGE_ID>` |
| R-C2X-115 | [cloud/Graph邮件与OneDrive轮询.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/Graph邮件与OneDrive轮询.md)（已交付，文档核对） | 令牌获取（优先证书凭据）→ Graph 邮件 delta/`sendMail` 或 OneDrive `children`/`content`/上传会话；`eTag`/`deltaLink` 去重；`401` 刷新一次、`429 Retry-After` | 测试租户、应用注册；`Mail.ReadWrite`/`Mail.Send` 限 `<MAILBOX>`，`Sites.Selected` 限 `<SITE_ID>`；证书入测试密钥库 |
| R-C2X-116 | [cloud/GitHub议题Gist与Actions轮询.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/GitHub议题Gist与Actions轮询.md)（已交付，文档核对） | Issues 轮询 + `If-None-Match` 304 + 评论回传；Gist 条件请求与 `PATCH`；Actions `workflow_dispatch`/runs/artifact 下载；403/429 按 `Retry-After` 与 `x-ratelimit-reset` 退避 | 测试账号、自建测试仓库/独立 Gist；fine-grained PAT 仅本仓库 Issues 或 Actions + Contents Read；Gist 用另一测试账号短期 classic PAT |
| R-C2X-117 | [cloud/Slack频道轮询与回复.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/Slack频道轮询与回复.md)（已交付，文档核对） | `auth.test` → `conversations.history`（`oldest` 增量、`limit`、游标）→ 消息过滤 → `chat.postMessage`（线程回复、分片/文件）；`ok:false` 按 `error` 分支；429 `Retry-After` | 测试工作区与专用频道；最小 scopes：`channels:read`/`channels:history`（私有换 `groups:read`/`groups:history`）+ `chat:write`；不授 `chat:write.public`/`admin`/`channels:manage` |
| R-C2X-118 | [cloud/Notion数据库页面轮询.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/Notion数据库页面轮询.md)（已交付，文档核对） | 数据库 query（状态过滤、`last_edited_time` 排序、游标）→ 标 RUNNING → 结果 blocks 追加 → 标 DONE/ERROR；纯页面分支比较 `last_edited_time`；总速率 ≤3 请求/秒，`429 Retry-After`、`409` 重读 | Notion 测试工作区与测试数据库/页面；集成仅共享目标库/页；能力仅 Read/Update/Insert content；`<NOTION_TOKEN>`、`<DATABASE_ID>`、`<PAGE_ID>`、状态占位符 |
| R-C2X-119 | [cloud/Dropbox文件轮询通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/Dropbox文件轮询通道.md)（已交付，文档核对） | 刷新令牌换短期 token → `list_folder`/`continue` 找收件目录 → `download` 校验 `content_hash` → `upload`（大文件会话）→ `move_v2` 归档；`401` 刷新一次、`429 Retry-After`、cursor 失效重建 | 测试账号与测试应用；App Folder 权限；scopes `files.content.read`/`files.content.write`/`files.metadata.read`；refresh token 放环境变量/测试密钥库 |
| R-C2X-120 | [cloud/S3对象与SQS队列通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/S3对象与SQS队列通道.md)（已交付，文档核对；`--selftest` 纯内存） | 工作负载角色临时凭据 → SQS 长轮询 → S3 `GetObject`（`IfNoneMatch`、元数据哈希）→ `PutObject`（SSE-KMS）→ 成功后 `DeleteMessage`；失败重投、DLQ；`ListObjectsV2` 补扫 | AWS 测试账号；私有桶、前缀、标准队列与 DLQ；角色仅授前缀读写、队列收删与属性、KMS 解密/生成数据密钥；不授 `s3:*`/`sqs:SendMessage` |
| R-C2X-121 | [cloud/AzureBlob与Queue通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/AzureBlob与Queue通道.md)（已交付，文档核对；`--selftest` 纯内存） | `DefaultAzureCredential` 托管标识 → Blob list/条件下载/`upload_blob(overwrite=false)`；Queue 唤醒与可见性超时；Blob 租约或任务 ID 幂等；`404/409/412/429` 分支、`dequeue_count` 告警 | Azure 测试订阅；StorageV2 关闭共享密钥、TLS 1.2+；容器级 `Storage Blob Data Contributor`、队列级 `Storage Queue Data Message Processor`；不授账户 Contributor/密钥操作 |
| R-C2X-122 | [cloud/GCS对象与PubSub通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/GCS对象与PubSub通道.md)（已交付，文档核对；`--selftest` 纯内存） | ADC（附加服务账号或 Workload Identity）→ GCS list/条件下载（ETag、MD5/CRC32C）→ `upload_from_string(if_generation_match=0)`；Pub/Sub `pull`/`subscribe`、`modify_ack_deadline`、死信主题；`generation`/`message_id` 幂等 | GCP 测试项目；私有桶/前缀、主题/订阅/死信；仅桶级 `objectViewer`+`objectCreator`（或自定义 get/list/create）、订阅级 `pubsub.subscriber`；禁用长期 JSON 密钥 |
| R-C2X-123 | [cloud/WorkerKV与D1轮询端点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/WorkerKV与D1轮询端点.md)（已交付，文档核对） | Worker `POST <URI_PREFIX>`：Bearer 令牌摘要常量时间比较、`implant_id` 与 64 KiB 上限；D1 原子租约+`batch` 提交结果；KV 队列轮转与 TTL；`204 no-store`；`401` 不落日志；迁移表与索引 | 测试账号、自有测试域名、Worker/KV/D1；Node 20+、Wrangler 3.80+；secret 用 `wrangler secret put`；绑定仅 `TASKS`/`DB`；`wrangler deploy --dry-run` 与本地迁移/dev 校验 |
| R-C2X-124 | [cloud/LambdaFunctionURL轮询端点.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/LambdaFunctionURL轮询端点.md)（已交付，文档核对） | SAM 模板、Function URL、handler 解析 v2 事件；`X-Timestamp` ±300 秒、`X-Channel-Token`、`X-Signature` HMAC-SHA256 常量时间比较；`POST /<URI_PREFIX>/poll` 结果先幂等写入再条件更新租约；204 no-store；503+`Retry-After`；冷启动与 6 MB 上限 | AWS 测试账号；SAM CLI 1.100+、Python 3.12；DynamoDB 任务表+TTL；角色仅该表/索引 `GetItem`/`Query`/`UpdateItem`/`PutItem`+日志；`AuthType=NONE` 仅隔离测试并叠加 HMAC/WAF/并发上限 |
| R-C2X-125 | [cloud/MQTT主题发布订阅通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/MQTT主题发布订阅通道.md)（已交付，文档核对） | Mosquitto 2.x TLS 监听 8883 + `require_certificate` + `allow_anonymous false` + ACL 按客户端 ID 绑定主题；`paho-mqtt` 2.x 订阅 cmd、QoS 发布 res、`MessageExpiryInterval`、断线重连 | 测试 Broker 与自建 CA/服务端/客户端证书；broker 仅测试网段可达；ACL `pattern read/write <NS>/%c/...`；不用匿名/明文 1883 |
| R-C2X-126 | [cloud/Redis列表键空间通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/Redis列表键空间通道.md)（已交付，文档核对） | Redis 7.2+ `port 0` + `tls-port` + mTLS + `aclfile`；ACL 仅限 `<<NS>:tasks/processing/results:<IMPLANT_ID>:*` 与命令白名单；控制器 `LPUSH/LTRIM/EXPIRE`；客户端 `BLMOVE`→执行→`LREM`→`RPUSH`+EXPIRE；`ACL DRYRUN` 校验 | 测试实例与自建证书；`<REDIS_HOST>`、`<REDIS_TLS_PORT>`、`<NS>`、`<REDIS_USER>`、`<REDIS_PASS>`、`<CA_PEM>`、`<SERVER_CERT>`、`<SERVER_KEY>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`；redis-py 5.x；测试后 `DEL` 键并轮换口令 |
| R-C2X-127 | [cloud/预签名URL分块传输通道.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/预签名URL分块传输通道.md)（已交付，文档核对；`--selftest` 纯内存） | 控制端 `create_multipart_upload`（SSE-KMS、SHA256）→ 每片预签名 `upload_part` → 客户端直 PUT（≥5 MiB，末片除外）→ 校验分片后 `complete` 或 `abort`；结果分片 `get_object` 预签名+`Range`；生命周期 1 天清理未完成分片；nonce 防重放 | AWS 测试账号；私有桶/前缀/KMS；控制端 IAM 仅该前缀 multipart+GetObject+KMS；客户端不持长期凭据、预签名 URL 只在内存、禁落盘/日志；分片数 ≤10000 |
| R-C2X-128 | [cloud/SaaS令牌权限配额审计脚本.md](../../知识库/网络流量/控制通道与远程任务/代码卡/cloud/SaaS令牌权限配额审计脚本.md)（已交付，文档核对；未运行） | 离线检查 `<MANIFEST>`/`<POLICY>`：凭据键/带凭据 URL、scopes 子集与危险 scope、配额与 `min_interval_sec >= ceil(60/rpm)`、TTL/轮换/专用账号、audit_log/retention≥30 天/alert_on、token_env 格式与环境变量存在性；输出 findings，high/medium 退出 2、失败输入退出 1、通过退出 0 | Python 3.11+ 仅标准库；不联网、不读/打印 token 值；报告 0600；覆盖 T1078.004、T1552.001 的配置侧线索 |

目录导航见 [控制通道与远程任务代码卡 README](../../知识库/网络流量/控制通道与远程任务/代码卡/README.md)、[控制通道与远程任务 README](../../知识库/网络流量/控制通道与远程任务/README.md)；检测背景见 [C2流量与协议特征检测映射](../../知识库/网络流量/控制通道与远程任务/C2流量与协议特征/检测映射.md)、[云身份与OAuth滥用检测映射](../../知识库/云与容器/容器与云原生/云身份与OAuth滥用/检测映射.md) 与 [控制通道审计隔离与停止条件](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)。

### 3.2 分通道调用链与关键观测摘要

| 编号 | 关键调用与状态分支 | 本配方验收关注点 | 检测/审计落点（按卡内记录） |
| --- | --- | --- | --- |
| 09 | `GET` 任务（条件/游标）→ 解析 → `echo`/拒绝 → `PATCH`/评论/消息/`PUT` 结果；`304`/`204` 无任务；`401` 退出 4、`403` 权限退出 4、`429` 重试后退 2 | 五后端只合入所需；令牌不落日志；`--dry-run` 不写回；`--max-polls` 收尾 | 测试账号审计/访问日志中的 API 路径、条件请求 304 比例、限流响应；出站目标与周期；T1071.001、T1102.002 |
| 10 | `--selftest` 回环 → `GET /healthz` 200；缺/错令牌 401；空队列 204 无体；入队后 task 信封；`POST /result` 200 ACK；重复幂等、冲突 409；超 6 MB/413 | 自检 27 项 PASS；客户端 `--poll --once` 遇 204 不解析响应体；单帧限制；不允许命令返回 `rc=1` | Function URL/API 网关访问日志、指标 `UrlRequestCount`/`Url4xxCount`/`Url5xxCount`、CloudWatch/CloudTrail 管理事件与数据事件（若启用）；T1102.002 |
| 95 | `POST /register` → `GET /poll`（令牌）→ 204 或任务 → `POST /result` → `POST /task` 入队；错误按 D02 短码与状态码 | 会话令牌与操作员令牌不可互换；`204` 无 `Content-Type`/`Content-Length`；TLS 1.3；`auth.fail` 脱敏 | 服务端 JSON Lines 日志、`sessions`/`tasks`/结果 JSON、TLS 指纹与访问日志；T1071.001 |
| 113 | `getMe` → `getUpdates(timeout, offset, allowed_updates)` → 过滤 `chat.id`/`from.id`/前缀 → `sendMessage`；推进并持久化 `offset`；`409` 先移除测试 webhook；`429 retry_after` | `<LONG_POLL_SEC>` 建议 25 不超过 50；`sendMessage` 4096 字符分片；令牌只在 URL 路径不进日志 | 测试 Bot 侧/出口日志可见长连接、`getUpdates`/`sendMessage` 周期、401/409/429；T1102.002、T1071.001 |
| 114 | `GET gateway/bot` → WSS `Hello` → `Identify`（GUILDS/GUILD_MESSAGES/MESSAGE_CONTENT）→ 心跳 → `MESSAGE_CREATE` 过滤 → REST 回复/Webhook；`Resume`；4014/4004 | 只开测试应用特权 intent；Webhook 仅结果出站；`message_reference` 回复；关闭码映射 | 网关 WSS 长连接与约 41 秒心跳、REST/Webhook 路径、401/403/429、关闭码 4014/4004；测试服务器审计中的 bot 添加/消息操作 |
| 115 | 令牌（证书凭据优先）→ 邮件 delta/`sendMail` 或 OneDrive list/download/上传会话；`eTag`/`deltaLink`；401 刷新一次；429 `Retry-After` | 不授租户级 `User.Read.All`/`Files.ReadWrite.All`；Exchange `ApplicationAccessPolicy` 限测试邮箱组；证书指纹替换 | 登录日志服务主体 `client_credentials`/证书认证；邮箱 `MailItemsAccessed`/`Send`/`Set-Mailbox`；SharePoint `FileAccessed`/`FileUploaded`/`FileModified` |
| 116 | Issues（ETag 304、评论、标签）或 Gist（PATCH）或 Actions dispatch/runs/artifact；403/429 退避 | fine-grained PAT 仅本仓库最小权限；Gist 另账号短期 classic PAT；不跟随非白名单重定向 | 仓库/组织审计流 PAT 使用、issue/comment、workflow dispatch、artifact 下载；304 比例、限流余量；PAT 近 30 天未用权限 |
| 117 | `auth.test` → `conversations.history(oldest, cursor)` → 过滤（非 bot、无非 text subtype、指定 user、前缀）→ `chat.postMessage`（thread）；`ok:false` 分支 | 公开/私有 scope 二选一；只把测试频道纳入 bot 范围；不用用户 token；`missing_scope`/`invalid_auth` 停轮询 | 工作区访问/审计日志中 history/postMessage、token 来源 IP 与新装应用；429、`invalid_auth`、`missing_scope` |
| 118 | `POST databases/<DATABASE_ID>/query`（状态过滤、排序、游标）→ 页面属性任务 → PATCH RUNNING → blocks 追加 → PATCH DONE/ERROR；或 `GET pages/<PAGE_ID>` 比较时间 | 总速率 ≤3 请求/秒；只共享目标库/页；409 重读；保留 `next_cursor` | Notion 集成活动/工作区审计（套餐支持时）、数据库 query 频率、blocks 追加、429/409、被分享页面范围 |
| 119 | 刷新 token → `list_folder`/continue → download 校验 `content_hash` → 执行 → upload/会话 → `move_v2` → 保存 cursor | App Folder；refresh token 环境变量；`path/not_found` 跳过告警；cursor 失效重建 | 应用连接、令牌刷新、列目录/下载/上传/移动；429/401；App Folder 外访问尝试；T1102.002、T1567.002 |
| 120 | STS 临时凭据 → SQS `ReceiveMessage(WaitTimeSeconds=20, VisibilityTimeout=30)` → S3 GetObject（`IfNoneMatch`）→ PutObject（KMS）→ 成功后 DeleteMessage；DLQ | 角色仅前缀读写与队列收删；不授 `s3:*`/`sqs:SendMessage`；结果先持久化再删消息；`ApproximateReceiveCount` 超限转 DLQ | CloudTrail 管理事件+S3 数据事件、S3 访问日志；SQS 指标 `NumberOfMessagesReceived`/`ApproximateAgeOfOldestMessage`/DLQ；GuardDuty；VPC 流日志 |
| 121 | 托管标识 → Blob list/条件下载/`upload_blob(overwrite=false)`；Queue `receive_messages(visibility_timeout=30)`；成功后 `delete_message`；租约/幂等 | 关闭共享密钥;`allowSharedKeyAccess=false`；容器级/队列级 RBAC；`dequeue_count` 告警；412/409 处理 | 存储诊断日志 Blob Read/Write/Delete、Queue Get/Delete 与 callerObjectId；Activity Log RBAC 变更；Defender for Storage；429/412 |
| 122 | ADC → GCS list（前缀、`start_offset`）→ 条件下载（ETag、MD5/CRC32C）→ 执行 → `upload_from_string(if_generation_match=0)` → Pub/Sub pull/订阅 → 成功后 ack/deadline/死信 | 无长期 JSON 密钥；桶级 get/list/create、订阅级 subscriber；不授 `storage.admin`/`pubsub.publisher`/项目 Editor；`generation`/`message_id` 幂等 | Cloud Audit Logs 数据访问；GCS 访问日志；Pub/Sub `num_undelivered_messages`/`oldest_unacked_message_age`/死信指标；密钥创建告警 |
| 123 | Worker `POST <URI_PREFIX>`：Bearer 摘要常量时间比较 → 解析 `{implant_id, result?}` → 先写结果 → D1 原子租约或 KV 队列轮转 → 204 no-store；401 不落日志 | `wrangler.toml` 不写 `CHANNEL_TOKEN`；secret 用 `wrangler secret put`；绑定仅 TASKS/DB；64 KiB 上限；KV 最终一致仅单消费者 | Worker Analytics/Logpush 路径/状态码/子请求/CPU；401/204/200 比例、D1 错误与查询次数、KV 操作量；来源 IP/ASN 突变 |
| 124 | SAM 部署 Function URL → handler 解析 v2 事件 → `X-Timestamp`/`X-Channel-Token`/`X-Signature` 校验 → 结果先幂等写入 → 条件租约 → 204/200；异常 503+Retry-After | Function URL `AuthType=NONE` 仅隔离测试并叠加 HMAC/WAF/并发上限，更严用 `AWS_IAM`+SigV4；同步 6 MB；客户端超时 45 秒 > 函数 30 秒 | CloudWatch `Invocations`/`Duration`/`Errors`/`Throttles`/`ConcurrentExecutions`；日志 `REPORT` 的 `Init Duration`；Function URL/WAF 日志 204/200/401/429/5xx；管理事件 |
| 125 | Mosquitto mTLS 8883 → `tls_set` → `connect(keepalive=30)` → 订阅 `<NS>/<IMPLANT_ID>/cmd`（QoS1、非 retained）→ 去重执行 → 发布 `res`（QoS、`MessageExpiryInterval`）→ 重连退避 | `require_certificate true`、`allow_anonymous false`；ACL 按 `%c` 绑定；不用明文 1883；主题/载荷不放凭据；broker 仅测试网段 | Broker 日志新客户端/订阅发布/ACL 拒绝/QoS1 重投；受控 TLS 终止侧 CONNECT/SUBSCRIBE/PUBLISH；T1071.005、T1573.002 |
| 126 | `redis.conf` 关明文端口开 TLS+mTLS+ACL → 控制器 `LPUSH/LTRIM/EXPIRE` → 客户端 `BLMOVE` 取任务 → `LREM` → `RPUSH` 结果+EXPIRE；`ACL DRYRUN` | 默认用户 off；ACL 仅测试命名空间前缀与命令白名单；`maxmemory-policy noeviction`；测试后删限定键并轮换口令 | `ACL LOG` 认证失败/命令拒绝；`CLIENT LIST`/`INFO` 非常规长连接；测试实例 `MONITOR`/slowlog 可见 `BLMOVE`/`LPUSH`/`LREM`/`RPUSH`；TLS 指纹 |
| 127 | 控制端 `create_multipart_upload` → 每片 `upload_part` 预签名 → 客户端 PUT ≥5 MiB 分片→控制端校验后 complete/abort；结果 `get_object` 预签名+`Range`+整体 SHA-256；nonce 防重放 | 客户端无长期凭据；预签名 URL 只在内存、不进日志/Referer/磁盘；单任务 ≤10000 片；生命周期 1 天清理未完成分片 | S3 访问日志与 CloudTrail 数据事件（CreateMultipartUpload/UploadPart/Complete/GetObject(Range)/Abort）；403 `SignatureDoesNotMatch`、过期 URL、多 IP 同 UploadId；T1567.002 |
| 128 | 读 manifest/policy → 凭据扫描 → scopes 子集/危险 scope → 配额/最小间隔 → TTL/轮换/专用账号 → audit_log/retention/alert_on → token_env 检查 → findings → 退出 0/2/1 | 不联网、不读 token 值；`last_rotated` 在 30 天内；findings 严格四字段；报告 0600；high/medium 退出 2 | 审计结果接入巡检：宽权限/30 天未用 scope、401/403/429 频发、超期未轮换、新 IP/ASN、非专用账号、无审计的通道；T1078.004、T1552.001 |

## 4. 占位符与配置示例

取值与映射以 [公共约定](公共约定.md) 第 2 节为准。默认值只用于单机回环或隔离靶场；注入优先级为：命令行参数 > `CSKF_<NAME>` 环境变量 > JSON 配置文件字段（小写加下划线） > 编译期默认宏。令牌类占位符禁止编译期宏与命令行参数，仅经环境变量或未入库临时配置注入。

### 4.1 D02 基线占位符（本配方使用）

| 占位符 | 类型 | 隔离靶场默认值 / 取值（D02） | JSON 字段 | 环境变量 | 本配方用途 |
| --- | --- | --- | --- | --- | --- |
| `<C2_HOST>` | host | `127.0.0.1`；回环或私网地址，不含 scheme/端口/路径 | `c2_host` | `CSKF_C2_HOST` | 95 回环对照与本地测试端点主机 |
| `<C2_PORT>` | uint16 | `8443`；1–65535 | `c2_port` | `CSKF_C2_PORT` | 95 监听端口 |
| `<URI>` | string | `/api/v1`；以 `/` 开头，仅 `[A-Za-z0-9._~/-]` | `uri` | `CSKF_URI` | 端点前缀（95/123/124 各自使用） |
| `<API_BASE>` | url | `https://127.0.0.1:8443/api/v1`；绝对 URL 末尾不带 `/` | `api_base` | `CSKF_API_BASE` | 09 卡后端基址；明文 `http` 仅允许 `127.0.0.1`/`::1`/`localhost` mock |
| `<BEACON_INTERVAL>` | uint32 | `60` 秒；1–86400 | `beacon_interval` | `CSKF_BEACON_INTERVAL` | 10 卡轮询间隔与 95 注册响应 |
| `<POLL_INTERVAL>` | uint32 | `60` 秒；1–86400（09/10 卡补充/别名） | `poll_interval` | `CSKF_POLL_INTERVAL` | 09 卡与 10 卡（需求行别名）轮询间隔 |
| `<JITTER>` | int | `20`；0–90 | `jitter` | `CSKF_JITTER` | 实际间隔 = 间隔 ×（1 ± 抖动/100） |
| `<MAX_FRAME>` | uint32 | `1048576`；1024–4194304 | `max_frame` | `CSKF_MAX_FRAME` | 单请求/响应/帧上限，超限 `E_FRAME` |
| `<MAX_ATTEMPTS>` | uint32 | `3`；1–10 | `max_attempts` | `CSKF_MAX_ATTEMPTS` | 10 卡 429/5xx/网络重试上限 |
| `<AUTH_TOKEN>` | secret | 无默认，必填；16–256 字符 `[A-Za-z0-9._~-]` | `auth_token` | `CSKF_AUTH_TOKEN` | 10 卡 Bearer 令牌、本地服务端令牌 |
| `<OPERATOR_TOKEN>` | secret | 无默认，必填（95 卡） | `operator_token` | `CSKF_OPERATOR_TOKEN` | 95 `/task` 操作员令牌 |
| `<AGENT_TOKEN_SEED>` | secret | 无默认，必填（95 卡） | `agent_token_seed` | `CSKF_AGENT_TOKEN_SEED` | 95 会话令牌 HMAC 种子；结束轮换 |
| `<TLS_CA>` | path | `./certs/ca.crt` | `tls_ca` | `CSKF_TLS_CA` | 自签测试 CA 校验 |
| `<TLS_CERT>` | path | `./certs/server.crt` | `tls_cert` | `CSKF_TLS_CERT` | 服务端证书（自签或测试 CA 签发） |
| `<TLS_KEY>` | path | `./certs/server.key` | `tls_key` | `CSKF_TLS_KEY` | 服务端私钥；不提交、不写日志 |
| `<LOG_FILE>` | path | `./cskf.jsonl` | `log_file` | `CSKF_LOG_FILE` | 服务端/工具 JSON Lines 日志 |
| `<LOG_LEVEL>` | enum | `INFO`；`DEBUG`/`INFO`/`WARN`/`ERROR` | `log_level` | `CSKF_LOG_LEVEL` | 日志过滤 |
| `<OUTPUT_FILE>` | path | `./out/result.bin` | `output_file` | `CSKF_OUTPUT_FILE` | 09 卡 `echo` 输出 |
| `<CONFIG_FILE>` | path | `./cskf.json` | —（入口） | `CSKF_CONFIG` | 可选 JSON 配置；显式指定不存在退出 1 |
| `<LISTEN_HOST>` / `<LISTEN_ADDR>` | host | `127.0.0.1` | `listen_host` / `listen_addr` | `CSKF_LISTEN_HOST` / `CSKF_LISTEN_ADDR` | 回环/私网监听（95 卡用 `listen_addr`） |
| `<LOCAL_PORT>` | uint16 | `8080` | `local_port` | `CSKF_LOCAL_PORT` | 本地 mock 或回环测试端口，避免与 `<C2_PORT>` 冲突 |
| `<DOMAIN>` | host | `lab.test` | `domain` | `CSKF_DOMAIN` | 测试域名占位，只用 `.test` 保留域 |
| `<BUCKET>` | string | `cskf-lab-bucket`；3–63 位小写 `[a-z0-9.-]`，非 IP 形式 | `bucket` | `CSKF_BUCKET` | S3/GCS 测试桶；结束清空或删除 |
| `<QUEUE_URL>` | url | `http://127.0.0.1:4566/000000000000/cskf-lab-queue` | `queue_url` | `CSKF_QUEUE_URL` | 本地模拟端点与全零测试账号；不写真实账号 ID |
| `<TOPIC>` | string | `cskf-lab-topic`；1–256 字符 `[A-Za-z0-9_-]` | `topic` | `CSKF_TOPIC` | 测试主题名 |
| `<CLOUD_REGION>` | string | `us-east-1`；`^[a-z]{2}-[a-z]+-[0-9]$` | `cloud_region` | `CSKF_CLOUD_REGION` | 与测试账号区域一致 |
| `<PROXY_URL>` | url | `http://127.0.0.1:8080` | `proxy_url` | `CSKF_PROXY_URL` | 隔离靶场观测代理；不带 `user:pass@` |

### 4.2 云通道卡补充占位符（按卡取值，不跨卡混用）

| 卡 | 占位符（只列关键项） | JSON 字段 / 环境变量 | 约束与默认（按卡） |
| --- | --- | --- | --- |
| 09 | `<BACKEND>` | `backend` / `CSKF_BACKEND` | 枚举 `github_gist`、`github_issues`、`slack`、`s3`、`notion`；默认 `github_gist` |
| 09 | `<CHANNEL_ID>` | `channel_id` / `CSKF_CHANNEL_ID` | 1–128 字符 `[A-Za-z0-9._:/-]`；默认 `cskf-lab-channel`；语义按后端为 Gist、`owner/repo`、频道、对象键、数据源 |
| 09 | `<SAAS_TOKEN>` | `saas_token` / `CSKF_SAAS_TOKEN` | secret，必填，16–512 字符 `[A-Za-z0-9._~-]`；S3 不用；不入日志 |
| 09 | `<AWS_ACCESS_KEY_ID>`、`<AWS_SECRET_ACCESS_KEY>` | `aws_access_key_id`、`aws_secret_access_key` / `CSKF_AWS_ACCESS_KEY_ID`、`CSKF_AWS_SECRET_ACCESS_KEY` | 仅 S3；测试用独立密钥；secret 只从环境/未入库配置读取 |
| 09 | `<BACKEND>` 相关开关：`--max-polls`、`--dry-run`、`--selftest`、`--timeout`、`--backend`、`--api-base` | 命令行 | `--timeout` 1–120 秒默认 15；`--max-polls` 0 为持续轮询；`--dry-run` 不写回 |
| 10 | `<FUNCTION_URL>` | `function_url` / `CSKF_FUNCTION_URL` | URL，默认 `http://127.0.0.1:8787`，末尾斜杠自动去掉；真实部署填控制台函数 URL，不写源码 |
| 10 | `<IMPLANT_ID>` | `implant_id` / `CSKF_IMPLANT_ID` | 1–64 字符 `^[A-Za-z0-9._-]{1,64}$`；默认 `lab-implant-01` |
| 10 | `<REQUEST_TIMEOUT>`、`<ALLOWED_COMMANDS>` | `request_timeout`、`allowed_commands` / `CSKF_REQUEST_TIMEOUT`、`CSKF_ALLOWED_COMMANDS` | 超时 1–120 秒默认 15；命令列表默认 `["echo"]`，环境变量逗号分隔 |
| 113 | `<TELEGRAM_API_BASE>`、`<BOT_TOKEN>`、`<CHAT_ID>`、`<ALLOWED_USER_ID>`、`<TASK_PREFIX>`、`<LONG_POLL_SEC>`、`<STATE_FILE>` | 按 113 卡字段 | 测试 Bot 与专用测试私聊/群；`<LONG_POLL_SEC>` 建议 25 不超过 50；令牌不入日志与完整 URL |
| 114 | `<DISCORD_API_BASE>`、`<BOT_TOKEN>`、`<GUILD_ID>`、`<CHANNEL_ID>`、`<WEBHOOK_ID>`、`<WEBHOOK_TOKEN>`、`<TASK_PREFIX>`、`<LAST_MESSAGE_ID>` | 按 114 卡字段 | bot token 仅环境变量；Webhook 单独测试频道且只用于结果出站；不授管理员 |
| 115 | `<ENTRA_TOKEN_BASE>`、`<GRAPH_BASE>`、`<TENANT_ID>`、`<CLIENT_ID>`、`<CERT_THUMBPRINT>`、`<MAILBOX>`、`<FOLDER>`、`<SITE_ID>`、`<CHANNEL_DIR>`、`<LAST_TS>`、`<STATE_FILE>` | 按 115 卡字段 | 证书入测试密钥库；`Sites.Selected` 仅目标站点；不授租户级 `User.Read.All`/`Files.ReadWrite.All` |
| 116 | `<GITHUB_API_BASE>`、`<OWNER>`、`<REPO>`、`<TASK_LABEL>`、`<LAST_UPDATED>`、`<WORKFLOW_ID>`、`<GIST_ID>`、`<ETAG_STATE>` | 按 116 卡字段 | fine-grained PAT 仅目标仓库；Gist 用另一测试账号短期 classic PAT；不授 `repo`/`workflow`/组织 admin |
| 117 | `<SLACK_API_BASE>`、`<SLACK_BOT_TOKEN>`、`<CHANNEL_ID>`、`<ALLOWED_USER_ID>`、`<TASK_PREFIX>`、`<LAST_TS>`、`<STATE_FILE>` | 按 117 卡字段 | bot token 最小 scopes；只把测试频道纳入 bot 可用范围；不授 `chat:write.public`/`admin`/`channels:manage` |
| 118 | `<NOTION_API_BASE>`、`<NOTION_TOKEN>`、`<DATABASE_ID>`、`<PAGE_ID>`、`<TASK_STATUS_PENDING>`、`<TASK_STATUS_RUNNING>`、`<TASK_STATUS_DONE>`、`<POLL_INTERVAL>`、`<STATE_FILE>` | 按 118 卡字段 | 集成仅 Read/Update/Insert content；只共享目标库/页；总速率 ≤3 请求/秒 |
| 119 | `<DROPBOX_API_BASE>`、`<DROPBOX_CONTENT_BASE>`、`<DROPBOX_REFRESH_TOKEN>`、`<APP_KEY>`、`<APP_SECRET>`、`<INBOX_DIR>`、`<OUTBOX_DIR>`、`<DONE_DIR>`、`<CURSOR_STATE>` | 按 119 卡字段 | App Folder；scopes `files.content.read`/`files.content.write`/`files.metadata.read`；不授 `account_info.read`/`sharing.*`/`files.permanent_delete` |
| 120 | `<AWS_REGION>`、`<BUCKET>`、`<PREFIX>`、`<QUEUE_URL>`、`<KMS_KEY_ID>`、`<MAX_RECEIVE>`、`<ETAG>`、`<LAST_KEY>` | 按 120 卡字段 | 默认端点指向回环 `127.0.0.1:4566`；角色最小权限；SSE-KMS；DLQ |
| 121 | `<BLOB_ENDPOINT>`、`<QUEUE_ENDPOINT>`、`<CONTAINER>`、`<QUEUE>`、`<PREFIX>`、`<CLIENT_ID>`、`<MAX_DEQUEUE>` | 按 121 卡字段 | 测试订阅；容器/队列级 RBAC；关闭共享密钥；可选私有终结点 |
| 122 | `<PROJECT_ID>`、`<BUCKET>`、`<PREFIX>`、`<TOPIC>`、`<SUBSCRIPTION>`、`<DLQ_TOPIC>`、`<PULL_TIMEOUT>`、`<STATE_FILE>` | 按 122 卡字段 | 附加服务账号或 Workload Identity；桶级 objectViewer/objectCreator、订阅级 subscriber；不建长期 JSON 密钥 |
| 123 | `<CLOUDFLARE_ACCOUNT_ID>`、`<KV_NAMESPACE_ID>`、`<D1_DATABASE_ID>`、`<URI_PREFIX>`、`<CHANNEL_TOKEN>`、`<IMPLANT_ID>`、`<TASK_TTL>`、`<LEASE_SEC>` | `wrangler.toml` 与 Worker secret/环境变量 | secret 用 `wrangler secret put CHANNEL_TOKEN`，不写 `vars`；绑定只含 `TASKS`/`DB`；迁移先建表 |
| 124 | `<FUNCTION_URL>`、`<URI_PREFIX>`、`<TASKS_TABLE>`、`<CHANNEL_TOKEN>`、`<HMAC_SECRET>`、`<STATE_FILE>` | SAM 模板/环境变量 | Lambda 角色仅任务表/索引 `GetItem`/`Query`/`UpdateItem`/`PutItem`+日志；`AuthType=NONE` 仅隔离测试并叠加 HMAC/WAF/并发上限 |
| 125 | `<MQTT_HOST>`、`<MQTT_PORT>`（8883）、`<NS>`、`<IMPLANT_ID>`、`<CA_PEM>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<QOS>`、`<MSG_TTL>`、`<SESSION_TTL>` | 客户端/ Broker 配置 | 自建 CA 与 mTLS；ACL 按 `%c` 绑定；不用匿名或明文 1883；主题/载荷不放凭据 |
| 126 | `<REDIS_HOST>`、`<REDIS_TLS_PORT>`、`<NS>`、`<IMPLANT_ID>`、`<REDIS_USER>`、`<REDIS_PASS>`、`<CA_PEM>`、`<SERVER_CERT>`、`<SERVER_KEY>`、`<CLIENT_CERT>`、`<CLIENT_KEY>`、`<TTL>`、`<MAX_QUEUE>`、`<TASK_JSON>` | `redis.conf`/`users.acl`/客户端 | 关闭明文端口与默认用户远程登录；ACL 仅测试前缀与命令；测试后 `DEL` 限定键并轮换口令 |
| 127 | `<BUCKET>`、`<PREFIX>`、`<TASK_ID>`、`<KMS_KEY_ID>`、`<URL_TTL_SEC>`、`<CHUNK_BYTES>`、`<CONTROL_URL>`、`<CHANNEL_TOKEN>` | 控制端/客户端配置 | 私有桶+SSE-KMS；生命周期 1 天中止未完成分片；分片 ≥5 MiB（末片除外）且 ≤10000 片；URL 只在内存 |
| 128 | `<MANIFEST>`、`<POLICY>`、`<REPORT_PATH>`、`<SAFETY_FACTOR>`、`<MAX_ROTATE_DAYS>`、`<CONFIG_FILE>`、`<LOG_LEVEL>` | `manifest`、`policy`、`report_path`、`safety_factor`、`max_rotate_days` 等 | `safety_factor` 默认 `0.8` 范围 `(0,1]`；`max_rotate_days` 默认 30 范围 1–3650；报告 0600；不读 token 值 |

除 D02 表中已登记的占位符外，本配方引用的 `<BACKEND>`、`<CHANNEL_ID>`、`<SAAS_TOKEN>`、`<POLL_INTERVAL>`、`<FUNCTION_URL>`、`<IMPLANT_ID>`、`<REQUEST_TIMEOUT>`、`<ALLOWED_COMMANDS>`、`<MANIFEST>`、`<POLICY>`、`<REPORT_PATH>`、`<SAFETY_FACTOR>`、`<MAX_ROTATE_DAYS>` 以及 113–127 的通道专用占位符，均由对应代码卡按 D02 第 2.1 节四层规则在本卡声明；D02/D18 总表登记由维护者合并，本配方不改公共表。

### 4.3 隔离靶场统一配置示例（回环基线，写入实验临时目录，不提交）

合法 JSON，无注释与尾随逗号，可复制后用 `jq -e . cskf.json >/dev/null` 校验；所有令牌字段留空，运行时用 `CSKF_*` 环境变量注入；该文件不提交，清理时删除。

```json
{
  "c2_host": "127.0.0.1",
  "c2_port": 8443,
  "uri": "/api/v1",
  "api_base": "http://127.0.0.1:8080",
  "beacon_interval": 60,
  "poll_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "max_attempts": 3,
  "auth_token": "",
  "operator_token": "",
  "agent_token_seed": "",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO",
  "output_file": "./out/result.bin",
  "listen_host": "127.0.0.1",
  "local_port": 8080,
  "domain": "lab.test",
  "bucket": "cskf-lab-bucket",
  "queue_url": "http://127.0.0.1:4566/000000000000/cskf-lab-queue",
  "topic": "cskf-lab-topic",
  "cloud_region": "us-east-1",
  "proxy_url": "http://127.0.0.1:8080"
}
```

### 4.4 分卡配置示例（回环值，不写真实令牌与端点）

09 卡回环 mock 配置（S3 后端示例；可加 `--api-base http://127.0.0.1:<LOCAL_PORT>`、`--max-polls 1 --dry-run` 覆盖）：

```json
{
  "backend": "s3",
  "api_base": "http://127.0.0.1:18080",
  "channel_id": "lab/tasks/task.json",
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

10 卡回环配置（`auth_token` 省略，运行时 `CSKF_AUTH_TOKEN` 注入）：

```json
{
  "function_url": "http://127.0.0.1:8787",
  "implant_id": "lab-implant-01",
  "beacon_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "request_timeout": 15,
  "max_attempts": 3,
  "allowed_commands": ["echo"],
  "log_level": "INFO"
}
```

95 卡回环配置（令牌留空，运行时注入；证书路径只在本机实验目录）：

```json
{
  "listen_addr": "127.0.0.1",
  "c2_port": 8443,
  "poll_interval": 60,
  "jitter": 20,
  "max_frame": 1048576,
  "operator_token": "",
  "agent_token_seed": "",
  "tls_ca": "./certs/ca.crt",
  "tls_cert": "./certs/server.crt",
  "tls_key": "./certs/server.key",
  "log_file": "./cskf.jsonl",
  "log_level": "INFO",
  "results_file": "./out/results.json"
}
```

128 卡策略 `<POLICY>` 与清单 `<MANIFEST>` 的最小示例（`endpoint` 指向本机回环 mock，不写真实平台地址；令牌只写环境变量名，示例故意不设置变量，在 `require_token_env_present=false` 下仅报 `low`）：

```json
{
  "quota_per_min": 60,
  "max_ttl_days": 30,
  "allow_dangerous_scopes": [],
  "require_token_env_present": false,
  "channels": {
    "github_issues": {
      "allowed_scopes": ["issues:read", "issues:write", "contents:read"],
      "quota_per_min": 60,
      "max_ttl_days": 30,
      "allow_dangerous_scopes": []
    },
    "slack_poll": {
      "allowed_scopes": ["channels:history", "channels:read", "chat:write"],
      "quota_per_min": 30,
      "max_ttl_days": 14
    }
  }
}
```

```json
{
  "channels": [
    {
      "channel": "github_issues",
      "token_env": "LAB_GH_TOKEN",
      "endpoint": "http://127.0.0.1:8080/api/mock/github",
      "scopes": ["issues:read", "issues:write"],
      "scope_idle_days": {"issues:read": 5, "issues:write": 12},
      "max_requests_per_min": 30,
      "min_interval_sec": 2,
      "token_ttl_days": 14,
      "last_rotated": "2026-12-20",
      "dedicated_account": true,
      "audit_log": "lab-audit-github-stream",
      "retention_days": 90,
      "alert_on": ["401", "403", "429", "new_ip"]
    },
    {
      "channel": "slack_poll",
      "token_env": "LAB_SLACK_TOKEN",
      "scopes": ["channels:history", "chat:write"],
      "max_requests_per_min": 20,
      "min_interval_sec": 3,
      "token_ttl_days": 7,
      "last_rotated": "2026-12-21",
      "dedicated_account": true,
      "audit_log": {"stream": "lab-slack-audit", "sink": "local-file"},
      "retention_days": 30,
      "alert_on": [401, 403, "429", "new_ip"]
    }
  ]
}
```

说明：`last_rotated` 须与运行时的 UTC 日期相距不超过 `<MAX_ROTATE_DAYS>`（默认 30 天）；示例日期过期后复跑需改为当前 30 天内的日期。清单里的 `scopes` 只是本地策略示例，必须与测试账号实际授予的权限逐项一致；实际运行前用控制台/令牌自检的权限返回核对，不凭示例假设权限成立。

## 5. 分步骤操作与命令

以下命令默认在隔离靶场工作目录（相对路径 `./`）执行，不是仓库目录；生成的证书、配置、日志、mock 状态、编译产物与测试数据均不提交。Bash 示例适用于受控 Linux/Git Bash 会话；不要在 `set -x` 下运行含令牌的命令，不要把终端记录、日志或抓包提交入库。Windows 无 `python3` 别名时改用 `python -m ...`。

### 5.1 前置检查、实验目录与令牌环境

```bash
# 工具版本核对（按实际使用的卡选取，缺失的卡先跳过并记录缺口）
python3 --version        # 期望 3.11+（09/10/115–122/127/128 等）
go version               # 期望 1.22+（95 卡）
node --version           # 期望 20+（123 卡）
openssl version          # 期望 3.2+（核对按 3.5 LTS）
curl --version           # 期望 8.x
jq --version             # 期望 1.7+
wrangler --version       # 期望 3.80+（123 卡，可选）
sam --version            # 期望 1.10x（124 卡，可选）
mosquitto -h >/dev/null 2>&1 && echo mosquitto-ok   # 125 卡，可选
redis-server --version   # 期望 7.2+（126 卡，可选）

# 在仓库外的临时目录建立隔离实验目录；结束后整个目录删除
mkdir -p ./cskf-lab-cloud/{certs,out,logs,state}
cd ./cskf-lab-cloud

# 本机回环测试令牌：仅用于 mock/回环与临时本地模拟，不冒充平台令牌
export CSKF_AUTH_TOKEN="$(openssl rand -hex 16)"
export CSKF_OPERATOR_TOKEN="$(openssl rand -hex 16)"
export CSKF_AGENT_TOKEN_SEED="$(openssl rand -hex 16)"
test "${#CSKF_AUTH_TOKEN}" -ge 16 && echo 'local token length ok'

# 平台测试令牌：从测试账号控制台/应用管理页获取后，只在当前会话静默读入，不进命令历史
# read -r -s -p 'CSKF_SAAS_TOKEN: ' CSKF_SAAS_TOKEN; echo; export CSKF_SAAS_TOKEN
# read -r -s -p 'LAB_GH_TOKEN: ' LAB_GH_TOKEN; echo; export LAB_GH_TOKEN
# 不要 echo "$CSKF_SAAS_TOKEN"；排查时只核对长度：
# test "${#CSKF_SAAS_TOKEN}" -ge 16 && echo 'platform token length ok'
```

说明：`CSKF_AUTH_TOKEN` 为 16–256 字符 `[A-Za-z0-9._~-]`；平台令牌的实际长度/字符集以各平台签发为准，只经环境变量或未入库临时文件注入。`CSKF_OPERATOR_TOKEN` 与 `CSKF_AGENT_TOKEN_SEED` 仅供 95 卡回环，服务端重启后内存会话清空，令牌与种子实验结束一律轮换。

### 5.2 回环基线：95 服务端构建、自检与启动

按 95 卡把卡内 15 段源码按段序拼合为 `自研HTTPC2服务端.go`（UTF-8 无 BOM，去掉段标注注释后保存）。构建、校验与启动：

```bash
# 构建（Go 1.22+ 标准库；输出到实验目录，不提交）
go build -o c2server.exe 自研HTTPC2服务端.go
gofmt -l 自研HTTPC2服务端.go        # 期望无输出

# 只读离线自检：临时目录生成/加载自签 CA 与服务端证书、校验 TLS1.3、令牌派生与恒定时间比较、
# 内存注册/入队/出队/结果落盘并回读；不打开监听端口，退出时删除临时目录
CSKF_OPERATOR_TOKEN="$CSKF_OPERATOR_TOKEN" CSKF_AGENT_TOKEN_SEED="$CSKF_AGENT_TOKEN_SEED" \
  ./c2server.exe --selftest
# 预期末行含 selftest ok: ... no_network=1，退出码 0

# 前台启动回环服务端（另开受控终端做下面的 204 与注册/轮询序列；Ctrl+C 优雅退出，退出码 0）
CSKF_OPERATOR_TOKEN="$CSKF_OPERATOR_TOKEN" CSKF_AGENT_TOKEN_SEED="$CSKF_AGENT_TOKEN_SEED" \
  ./c2server.exe --listen-addr 127.0.0.1 --c2-port 8443 --log-level INFO
```

预期启动日志含 `cert.generated`（首次自动生成自签测试证书）与 `server.started`，`remote_addr` 为 `127.0.0.1:8443`；服务端只监听回环、固定 TLS 1.3，不提供 `0.0.0.0` 通配监听。自检失败或证书目录权限不足时退出码非 0：配置/参数问题 1（`E_ARG`），证书/JSON/校验问题 3（`E_JSON`/`E_VERIFY`），权限问题 4（`E_PERM`），端口占用/监听错误 2（`E_NET`）。

回环 204 与令牌分离的最小观测（在已导出同一令牌的另一个受控终端执行；响应体与状态码写入本地临时文件）：

```bash
# 1) 注册（本卡 /register 为独立 JSON，不要求 Bearer——与 D04 的差异见 95 卡第 10 条）
curl -sS -k -H 'Content-Type: application/json' \
  --data-binary '{"agent_id":"lab-agent-01","hostname":"lab-win01","arch":"x64"}' \
  -o register.json -w 'register HTTP %{http_code}\n' https://127.0.0.1:8443/register
jq -e '.session_id and .session_token' register.json >/dev/null
SESSION_TOKEN="$(jq -r .session_token register.json)"   # 仅内存变量，不打印

# 2) 空队列轮询：期望 HTTP 204 且响应体为空（204 不是错误，不记失败）
curl -sS -k -H "Authorization: Bearer ${SESSION_TOKEN}" \
  -o poll.out -w 'poll HTTP %{http_code}\n' https://127.0.0.1:8443/poll
test -s poll.out && echo 'unexpected body' || echo '204 empty body: ok'
```

注意：95 卡 `--selftest` 不验证真实监听，`curl -k` 只用于本机回环自签证书最低限度观察；正式验收优先用 95 卡自带 `tls_ca`（由程序自动生成）或按 95 卡说明用 `--cacert` 校验，服务端停止后删除 `./certs` 与 `results.json`。95 卡不是 09/10 的默认协议后端；它在本配方中提供回环对照、204 语义与令牌分离基线。

### 5.3 09 卡：离线自检与回环单轮

按 09 卡把源码保存为 `云SaaS轮询.py`（或按卡内文件名，UTF-8 无 BOM）。09 卡纯标准库，不需要令牌即可运行 `--selftest`：

```bash
# 构建/语法检查与离线自检（不联网、不需要令牌）
python -m py_compile 云SaaS轮询.py
python 云SaaS轮询.py --selftest
# 预期日志含 selftest.ok 且给出 11/11 用例通过，退出码 0

# 回环 mock 单轮：把后端基址指向本机回环 mock；--dry-run 只写本地输出、不回写结果
python 云SaaS轮询.py --backend s3 \
  --api-base http://127.0.0.1:18080 --channel-id lab/tasks/task.json \
  --poll-interval 60 --jitter 20 --max-polls 1 --dry-run \
  --output-file ./out/result.bin --log-level INFO 2> ./logs/saas-s3.jsonl
# 预期退出码 0；日志含 config.loaded（令牌写成 ***）、task.recv 或 poll.not_modified、output.written、poll.done
# 不做 --dry-run 时才会把结果写回 mock/SaaS 资源；首次验证保持 --dry-run
```

说明：09 卡 `--api-base` 只允许 `https://`；明文 `http://` 仅允许 `127.0.0.1`、`::1`、`localhost` 回环 mock。S3 后端用 `<BUCKET>`、`<CLOUD_REGION>` 与 `CSKF_AWS_ACCESS_KEY_ID`/`CSKF_AWS_SECRET_ACCESS_KEY` 签名，不使用 `<SAAS_TOKEN>`；其他后端用 `CSKF_SAAS_TOKEN`。`--max-polls 1` 便于单轮验收，持续模式设 0 或省略并保持 60 秒 ×（1±20%）间隔；不要在循环里用小于 `poll_min_gap_s` 的间隔硬冲破限流。

### 5.4 10 卡：离线自检与回环 204

按 10 卡把源码保存为 `c2_lambda.py`（UTF-8 无 BOM）；`--selftest` 只监听 `127.0.0.1` 随机端口，不访问外网：

```bash
# 语法检查与离线回环自检：覆盖 healthz 200、401、204 空体、task 信封、result/ack、幂等、409/413/400 等
python -m py_compile c2_lambda.py
python c2_lambda.py --selftest
# 预期退出码 0，输出 27 项 PASS、0 项 FAIL

# 单次轮询客户端（对本地回环模拟端点或测试 Function URL）：验证 204 分支不解析空响应体
export CSKF_FUNCTION_URL="http://127.0.0.1:8787"
export CSKF_IMPLANT_ID="lab-implant-01"
CSKF_AUTH_TOKEN="$CSKF_AUTH_TOKEN" python c2_lambda.py --poll --once
# 无任务时预期退出码 0；连续失败按 max_attempts 重试后退出 2（E_NET/E_TIMEOUT）
```

条件：仅对本地回环 mock 或自有测试 Function URL 使用；`AuthType=NONE` 的测试 Function URL 仅限隔离实验并叠加令牌校验、限流与并发上限，更严格的测试改用 `AWS_IAM` 并在客户端另加 SigV4（10 卡客户端未实现 SigV4）。客户端只执行 `allowed_commands` 中的命令（默认仅 `echo`），不调用 shell。

### 5.5 113–127 逐卡构建/校验命令表

所有卡先按卡内代码单元拼合源码文件（去掉段标注注释），文件名与命令如下；`--selftest` 均为离线、不联网、不需要真实令牌。回环选项只在隔离靶场使用，运行后按第 9 节清理状态目录与 `__pycache__`。

| 卡 | 源码/脚本文件 | 构建/语法检查 | 校验（离线与回环可选项） | 预期与备注 |
| --- | --- | --- | --- | --- |
| 113 | `telegram_bot_poll.py` | `python3 -m py_compile telegram_bot_poll.py` | `python3 telegram_bot_poll.py --selftest`；回环：`python3 telegram_bot_poll.py --mock --long-poll-sec 2 --log-level DEBUG`（需 `requests>=2.32,<3`） | 自检输出 `self-check ok`、`stderr` 含 `selftest.ok`、退出 0；回环仅连 `127.0.0.1`，运行后删生成的 state 与 tasks 目录 |
| 114 | `discord_gateway_lab.py` | `python3 -m py_compile discord_gateway_lab.py` | `python3 discord_gateway_lab.py --selftest`；`--run` 需 `websockets>=12.0,<16` 与 `httpx>=0.27` 及令牌，先在回环模式验证 | 自检输出 `self-check ok`、退出 0；不打印令牌，Webhook URL 仅保留脱敏形式 |
| 115 | `graph_mail_onedrive_poll.py` | `python3 -m py_compile graph_mail_onedrive_poll.py` | `python3 graph_mail_onedrive_poll.py --selftest`；回环：`python3 graph_mail_onedrive_poll.py --mock --log-level DEBUG` | 自检 `self-check ok`、含 `selftest.ok`、无令牌/secret 原文、退出 0；回环含约 1 秒 429 退避，输出 `mock ok: ...`，不写 `<STATE_FILE>` |
| 116 | `github_issue_gist_actions.py` | `python3 -m py_compile github_issue_gist_actions.py` | `python3 github_issue_gist_actions.py --selftest`；回环：`python3 github_issue_gist_actions.py --mode mock --local-port 8080 --log-level DEBUG` | 自检 `self-check ok`、`stderr` 含 `selftest.ok`、退出 0；回环后删 `<ETAG_STATE>` 与 `__pycache__` |
| 117 | `slack_poll_lab.py` | `python3 -m py_compile slack_poll_lab.py` | `python3 slack_poll_lab.py --selftest`；回环：`python3 slack_poll_lab.py --mock --local-port 18080`；可加 `--inject missing_scope`/`not_in_channel`/`invalid_auth`（退出 4）或 `--inject 429`（1 秒退避后成功） | 自检 `self-check ok`、退出 0；回环输出 `mock ok inject=none posts=3 history_calls=2 ...`、退出 0 |
| 118 | `notion_poll.py` | `python3 -m py_compile notion_poll.py` | `python3 notion_poll.py --selftest`；回环：`python3 notion_poll.py --mock --log-level DEBUG` | 自检 `self-check ok`、含 `selftest.ok`、退出 0；回环仅连 `127.0.0.1:<LOCAL_PORT>`，虚拟时钟驱动退避与限速，输出 `mock ok: ...`，不写 `<STATE_FILE>` |
| 119 | `dropbox_poll.py` | `python3 -m py_compile dropbox_poll.py` | `python3 dropbox_poll.py --selftest`；回环：`python3 dropbox_poll.py --mock --log-level DEBUG`（需 `requests>=2.32,<3`） | 自检 `self-check ok`、含 `selftest.ok`、无凭据原文、退出 0；回环后删 state 目录 |
| 120 | `s3_sqs_channel.py` | `python3 -m py_compile s3_sqs_channel.py` | `python3 s3_sqs_channel.py --selftest` | 纯内存 `FakeCloudPort`，不导入 `boto3`、不联网、不读写磁盘，输出 `self-check ok`、退出 0 |
| 121 | `azure_blob_queue_channel.py` | `python3 -m py_compile azure_blob_queue_channel.py` | `python3 azure_blob_queue_channel.py --selftest` | 内存 `FakeCloudPort`，不导入 Azure SDK、不联网，输出 `self-check ok`、退出 0 |
| 122 | `gcs_pubsub_channel.py` | `python3 -m py_compile gcs_pubsub_channel.py` | `python3 gcs_pubsub_channel.py --selftest` | 内存 `FakeCloudPort`/`MemoryStateStore`，不导入 `google-cloud-*`、不联网，输出 `self-check ok`、退出 0 |
| 123 | `worker.js`、`selftest.mjs`、`wrangler.toml`、`migrations/0001_init.sql` | `node --input-type=module --check < worker.js && node --check selftest.mjs` | `node selftest.mjs`；`wrangler deploy --dry-run --outdir dist`（替换测试占位符，校验后删 `dist/`）；本地：`wrangler d1 migrations apply DB --local` 后在 `.dev.vars` 写本地测试 `CHANNEL_TOKEN` 并 `wrangler dev --local --port 8787` | 自检末行 `self-check ok`、退出 0；401 不产生日志；D1 原子租约与 KV 轮转断言通过；本地联调用 `curl` 向 `http://127.0.0.1:8787/<URI_PREFIX>` 验证 401/200/204 |
| 124 | `lambda_function.py`、`template.yaml` | `python3 -m py_compile lambda_function.py` | `python3 lambda_function.py --selftest` 与 `sam validate --lint --template-file template.yaml`（SAM CLI 1.100+）；`jq -e . cskf.json >/dev/null` | `--selftest` 退出 0；模板与配置静态校验通过；不部署前不产生云资源 |
| 125 | `mqtt_topic_channel.py` | `python3 -m py_compile mqtt_topic_channel.py` | `python3 mqtt_topic_channel.py --selftest`；配 Broker：`python3 mqtt_topic_channel.py --emit-config ./lab-mosquitto` 后 `python3 mqtt_topic_channel.py --check-broker ./lab-mosquitto/mosquitto.conf`（或 `mosquitto -c ./lab-mosquitto/mosquitto.conf -v` 前台确认） | 自检输出 `self-check ok`、退出 0；配置检查通过后启动自建 Broker，不开放匿名或明文 1883 |
| 126 | `redis_list_channel.py` | `python3 -m py_compile redis_list_channel.py` | `python3 redis_list_channel.py --selftest`；配实例：`python3 redis_list_channel.py --emit-config ./lab-redis`；授权校验：`redis-cli --tls --cacert <CA_PEM> --cert <CLIENT_CERT> --key <CLIENT_KEY> --user <ADMIN_USER> ACL DRYRUN <REDIS_USER> BLMOVE <KEY> <KEY> LEFT RIGHT 1` | 自检输出 `self-check ok`、退出 0；`ACL DRYRUN` 对目标前缀命令返回 OK，对非白名单键/命令拒绝 |
| 127 | `presigned_multipart_channel.py` | `python3 -m py_compile presigned_multipart_channel.py` | `python3 -B presigned_multipart_channel.py --selftest` | 纯标准库离线自检，不导入 `boto3`/`requests`、不打开套接字、不读写磁盘，输出 `self-check ok`、退出 0 |

补充：113–122、125–126 在安装第三方客户端库前先跑 `--selftest`（纯标准库模块级自检不应要求已安装 `requests`/`boto3`/SDK/paho/redis-py）；回环 `--mock` 需另装对应库时按卡内版本区间安装并校验发行版签名或 SHA-256，检查后删除 `__pycache__`。128 卡见 5.7 节；09/10/95 见 5.2–5.4 节。

### 5.6 测试账号、测试域名与最小权限令牌搭建步骤

#### 5.6.1 通用步骤（所有通道共同执行）

1. **专用测试账号与测试项目/租户/工作区**：为本次实验单独创建或指定隔离测试账号/项目/工作区，使用 `cskf-lab-` 前缀命名；不共用个人账号、生产账号、组织管理员账号。记录账号标识、创建日期与归属，结束时按第 9 节清理或停用。
2. **测试域名**：需要自有域名/路由的通道（123 的 Worker 路由、124 的自定义域或函数域由测试账号提供）只用 `.test` 保留域名或自建隔离 DNS，例如 `<DOMAIN>`=`lab.test`、`hosts` 中 `127.0.0.1 lab.test`（需管理员权限时先备份 hosts，清理时还原）。不要把真实域名解析到测试资源，也不要把测试资源绑定到真实业务域。
3. **资源私有化**：私有仓库/私有 Gist、私有频道（bot 仅拉入该频道）、私有数据库/页面（只分享给集成）、私有桶与私有队列/主题（阻止公共访问）、App Folder、仅测试站点/邮箱；对象与消息正文只放教学任务 JSON 与结果，不放凭据、真实主机信息或载荷。
4. **最小权限令牌**：按各通道 5.6.2 节表格在平台创建应用/令牌，只勾选允许的 scope/权限/资源范围；`client_secret`/refresh token/私钥/长期密钥能不用则不用，优先证书凭据、工作负载身份、附加服务账号或托管标识；令牌放入当前进程环境变量或未入库的临时密钥文件，不贴到命令行、聊天、issue、提交或文档。
5. **审计与告警**：打开该通道可用的审计/访问日志（仓库/组织审计流、工作区审计、租户登录与邮箱/站点审计、云审计与数据访问日志、存储访问日志、Worker/Function 日志、Broker/Redis 日志等），保留期设为 `>=30` 天（测试可先设 30 天并验证记录落盘），告警至少覆盖 `401`、`403`、`429` 与 `new_ip`；记录审计逻辑名到 `<MANIFEST>` 的 `audit_log`。
6. **配额与速率**：在 `<MANIFEST>` 中写入 `max_requests_per_min` 与 `min_interval_sec`，保证 `max_requests_per_min <= 平台配额 × <SAFETY_FACTOR>`（默认 `0.8`）且 `min_interval_sec >= ceil(60 / max_requests_per_min)`；轮询间隔由 `<POLL_INTERVAL>`/`<BEACON_INTERVAL>` 与 `<JITTER>` 决定，不靠缩短等待压测配额。
7. **令牌寿命与轮换**：优先短期令牌/可过期令牌，`token_ttl_days <= <POLICY>.max_ttl_days`；记录 `last_rotated`（UTC 日期），距运行日期不超过 `<MAX_ROTATE_DAYS>`；到期即轮换并更新环境变量与清单，旧令牌在平台侧吊销，不只删除本地文件。
8. **先只读后写回**：先以 `--dry-run`、`--selftest`、单轮 `--max-polls 1` 或只读轮询验证解析与日志；确认无错误后再开启结果写回。观察到 `401/403/429` 或审计缺项时先停下核对权限与配额，不通过扩大 scope 或关闭审计“解决”。

#### 5.6.2 消息、协作与页面通道（113、114、117、118）

| 通道 | 创建与测试资源 | 最小权限与令牌 | 配额/限制（卡内记录） | 审计与核对 | 吊销/清理 |
| --- | --- | --- | --- | --- | --- |
| 113 Telegram Bot | 创建测试 Bot；建立专用测试私聊或仅含测试成员的测试群/频道；记录 `<CHAT_ID>`、`<ALLOWED_USER_ID>`、`<TASK_PREFIX>` | Bot token 只放 `CSKF`/本地环境变量，不写入 URL 日志；关闭 privacy mode 或使用私聊测试；只接受指定 chat 与 user、前缀 `/` 的消息 | 长轮询 `<LONG_POLL_SEC>` 建议 25、不超过 50；`sendMessage` 单条 4096 字符分片；`getUpdates` 仅 `message`/`channel_post`；`429 retry_after` 退避；`409` 表示 webhook 冲突 | 出口/TLS 代理可见约 25 秒长连接与 `getUpdates`/`sendMessage` 周期；`409`/`429`/异常重试；确认 token 只在 URL 路径与内存；Bot 管理侧核对 | 在 Bot 管理界面撤销/重置 token；移除测试 webhook（如有）；退出测试群；删 `<STATE_FILE>` 与任务目录 |
| 114 Discord 网关/Webhook | 测试服务器与专用测试频道；创建测试应用与 bot；Webhook 放单独测试频道且只用于结果出站 | bot scope 仅 `bot`；频道权限仅 View Channels、Read Message History、Send Messages；intent 仅 `GUILDS`、`GUILD_MESSAGES`、`MESSAGE_CONTENT`（特权 intent 只对测试应用开启）；不授管理员 | 心跳约 41 秒一轮；消息正文按卡内 2000 字符上限处理；`4014` 关闭码表示 intent 未授权、`4004` 认证失败，不降级硬重连；`401/403/429` 退避 | 网关 WSS 长连接与心跳、REST/Webhook 路径；测试服务器审计中的 bot 添加、消息删除与权限变更；核对关闭码日志 | 删除测试 Webhook；重置 bot token 或删除测试应用；移除 bot 与新增权限；删除测试频道消息 |
| 117 Slack | 测试工作区与专用测试频道；创建仅用于测试的 App 并安装到工作区；拉 bot 进测试频道 | 公开频道 `channels:read`、`channels:history`，私有频道改 `groups:read`、`groups:history`，另加 `chat:write`；不授 `chat:write.public`、`admin`、`channels:manage`；不用用户 token | 按方法×工作区×应用分 Tier；`conversations.history` 游标/`oldest` 增量；`chat.postMessage` 每频道约 1 条/秒且受工作区每分钟上限；`429 Retry-After` 与 HTTP 200 `ok:false,error:"ratelimited"` 都退避；`missing_scope`/`not_in_channel`/`invalid_auth` 按失败分支停止 | 工作区访问/审计日志中的 `conversations.history`、`chat.postMessage`、token 来源 IP 与新装应用；核对 bot 只在测试频道；429/`missing_scope` 计数 | 在 App 管理页撤销 token/卸载应用；从测试频道移除 bot；删除测试消息；删除 `<STATE_FILE>` |
| 118 Notion | 测试工作区与测试数据库/页面；创建内部集成；只把目标数据库或页面共享给集成 | 集成能力仅 Read content、Update content、Insert content（评论能力未开启时 `POST /comments` 返回 `403`）；`<NOTION_TOKEN>` 仅环境变量；不共享整个工作区 | 每连接每 60 秒窗口 180 次（Business/Enterprise 600 次），总速率控制 ≤3 请求/秒；`page_size` 1–100；`empty` 游标原样回传；`429 Retry-After`、`529 service_overload` 退避；`409` 重读后重试 | 工作区审计（套餐支持时）与集成活动；核对数据库 query 频率、blocks 追加、分享范围只含测试库/页；检查 429/409 | 在集成设置中删除/停用集成或撤销 token；取消页面/数据库共享；删除测试页面与数据库 |

#### 5.6.3 代码托管、云文档、邮件与文件通道（115、116、119）

| 通道 | 创建与测试资源 | 最小权限与令牌 | 配额/限制（卡内记录） | 审计与核对 | 吊销/清理 |
| --- | --- | --- | --- | --- | --- |
| 115 Microsoft Graph | 测试租户；Entra 应用注册；测试邮箱 `<MAILBOX>`、测试文件夹 `<FOLDER>`；测试站点 `<SITE_ID>` 与 `<CHANNEL_DIR>`；客户端证书入测试密钥库 | 应用权限仅 `Mail.ReadWrite`、`Mail.Send`，并用 Exchange `ApplicationAccessPolicy` 将访问限制到只含 `<MAILBOX>` 的测试邮件组；OneDrive 仅 `Sites.Selected` 并对 `<SITE_ID>` 授权；优先 `client_assertion` 证书凭据而非 client secret；不授 `User.Read.All`、`Files.ReadWrite.All` 等租户级权限 | Microsoft Graph delta/OneDrive 列表分页与增量；小文件直接 PUT、大文件 `createUploadSession` 分片；`401` 刷新令牌一次；`429` 读 `Retry-After`；客户端证书按 `<CERT_THUMBPRINT>` 替换 | Entra 登录日志：服务主体 `client_credentials`、证书认证、异常 IP/UA；Exchange 邮箱审计 `MailItemsAccessed`、`Send`、`Set-Mailbox` 与策略变更；SharePoint/OneDrive 审计 `FileAccessed`、`FileUploaded`、`FileModified`；权限同意变更 | 删除/禁用测试应用注册与证书；撤销应用权限同意；移除 `ApplicationAccessPolicy` 与 `Sites.Selected` 授权；删除测试邮件/文件与站点内容；删除密钥库中的测试证书 |
| 116 GitHub | GitHub 测试账号；自建私有测试仓库 `<OWNER>/<REPO>`；独立测试 Gist；默认分支放 `workflow_dispatch` 测试工作流 | fine-grained PAT 仅授权 `<OWNER>/<REPO>`：`Issues: Read and write` 或 `Actions: Read and write` 加 `Contents: Read`；`workflow_dispatch` 工作流在默认分支；Gist 用另一测试账号与短期 classic PAT（`gist`）；不授 `repo`、`workflow`、组织 admin | `per_page` 最大 100（116 卡用 30）；Issues 条件请求 ETag/`304` 跳过；Actions runs `per_page` 10；403/429 按 `Retry-After` 与 `X-RateLimit-Reset` 退避；核对近 30 天未使用权限 | 仓库/组织审计流 PAT 使用、issue/comment、workflow dispatch、artifact 下载；API 304 比例、限流余量；PAT 来源 IP、UA、权限范围与有效期；核对 artifact 下载只跟随白名单对象存储重定向 | 在账号设置中吊销/删除 finer-grained PAT 与测试 classic PAT；删除/归档测试仓库与 Gist；清理 Actions 运行记录与 artifact；移除协作者与组织权限 |
| 119 Dropbox | 测试账号与测试应用；仅选 App Folder 权限；准备 `<INBOX_DIR>`、`<OUTBOX_DIR>`、`<DONE_DIR>` | 最小 scopes：`files.content.read`、`files.content.write`、`files.metadata.read`；不授 `account_info.read`、`sharing.*`、`files.permanent_delete`；`<DROPBOX_REFRESH_TOKEN>`、`<APP_KEY>`、`<APP_SECRET>` 只从环境变量或测试密钥库读取 | 单次 `list_folder` `limit=100`、`recursive=false`；上传单请求上限内，大文件走 `upload_session`；`401` 刷新令牌一次；`429 Retry-After`；`path/not_found` 跳过并告警；cursor 失效重建 | 应用连接、令牌刷新、列目录、下载、上传、移动记录；核对只访问 App Folder 内路径；出站/流量与 429/401；`content_hash` 校验失败告警 | 在应用管理页停用/删除测试应用并撤销 refresh token 与 app secret；删除 App Folder 内测试文件；删除 cursor 状态文件与本地配置 |

#### 5.6.4 对象、队列、分块与绑定通道（120、121、122、127）

| 通道 | 创建与测试资源 | 最小权限与令牌/身份 | 配额/限制（卡内记录） | 审计与核对 | 吊销/清理 |
| --- | --- | --- | --- | --- | --- |
| 120 AWS S3+SQS | AWS 测试账号；私有 S3 桶 `<BUCKET>` 与前缀 `<PREFIX>/`；标准 SQS 队列 `<QUEUE_URL>` 与 DLQ；SSE-KMS 密钥 `<KMS_KEY_ID>`；桶阻止公共访问并开版本控制 | 工作负载角色最小权限：`s3:ListBucket` 带 prefix 条件、`s3:GetObject`/`s3:PutObject` 仅 `<BUCKET>/<PREFIX>/*`、`sqs:ReceiveMessage`/`DeleteMessage`/`GetQueueAttributes` 仅该队列；SSE-KMS 另授 `kms:Decrypt`、`kms:GenerateDataKey`；不授 `s3:*`、`sqs:SendMessage`、桶管理权限 | `ReceiveMessage`：`MaxNumberOfMessages=10`、`WaitTimeSeconds=20`、`VisibilityTimeout=30`；失败不删等可见性超时重投；`ApproximateReceiveCount > <MAX_RECEIVE>` 转 DLQ 并告警；`PutObject` 带 `ServerSideEncryption=aws:kms` 与 `SSEKMSKeyId=<KMS_KEY_ID>`；`ListObjectsV2` 补扫以任务 ID/`IfNoneMatch` 去重 | CloudTrail 管理事件+S3 数据事件（`GetObject`、`PutObject`、`ListObjectsV2`）与 S3 服务器访问日志；SQS 指标 `NumberOfMessagesReceived`、`ApproximateAgeOfOldestMessage`、DLQ 指标（SQS 数据面不在 CloudTrail）；VPC 流日志/对象存储端点；异常角色会话、跨账号、4xx 激增；GuardDuty | 删除测试桶/前缀对象与队列/DLQ（先清空）；删除工作负载角色与附加策略；停用/删除测试 KMS 密钥；确认桶策略无公共访问 |
| 121 Azure Blob+Queue | Azure 测试订阅；StorageV2 账户，`allowSharedKeyAccess=false`、最低 TLS 1.2；容器 `<CONTAINER>`、队列 `<QUEUE>`；用户或系统分配托管标识；可选私有终结点并禁用公网访问 | RBAC 只在容器级授 `Storage Blob Data Contributor`、队列级授 `Storage Queue Data Message Processor`；不授账户 Contributor 或密钥操作；客户端用 `DefaultAzureCredential`，不写连接字符串/共享密钥 | Blob list 带前缀、条件下载 `IfNotModified`；`upload_blob(overwrite=false, metadata={"task_id": ...})`；Queue `receive_messages(max_messages=10, visibility_timeout=30)`；`dequeue_count > <MAX_DEQUEUE>` 告警；`BlobLeaseClient.acquire(lease_duration=30)` 或任务 ID 幂等；404/409/412/429 处理 | 存储诊断日志 Blob Read/Write/Delete、Queue Get/Delete 与 callerObjectId；Activity Log RBAC 与账户配置变更；Defender for Storage 告警；出站到 Blob/Queue 终结点与 404/412/429；`x-ms-client-request-id`/UA 异常 | 删除容器与队列内测试数据后删除容器/队列；移除角色分配；删除托管标识或测试资源；确认关闭公网访问与共享密钥；释放私有终结点 |
| 122 GCP GCS+Pub/Sub | GCP 测试项目与计费账号；私有 GCS 桶 `<BUCKET>` 与前缀 `<PREFIX>/`；Pub/Sub 主题 `<TOPIC>`、订阅 `<SUBSCRIPTION>` 与死信主题 `<DLQ_TOPIC>`，配置死信策略与保留期；仅附加服务账号或 Workload Identity | IAM 只授桶级 `roles/storage.objectViewer` 与 `roles/storage.objectCreator`（或仅含 `storage.objects.get`、`list`、`create` 的自定义角色）、订阅级 `roles/pubsub.subscriber`；不授 `storage.admin`、`pubsub.publisher`、项目 Editor；禁用长期 JSON 密钥 | `list_blobs` 前缀与 `start_offset`；`download_as_bytes(if_etag_match=<ETAG>)` 校验 `md5_hash`/`crc32c`；`upload_from_string(if_generation_match=0)`；`pull(max_messages=10, timeout=<PULL_TIMEOUT>)`；结果写入成功后才 `acknowledge`，长任务 `modify_ack_deadline`，`delivery_attempt` 超限进死信；`generation`/`message_id` 幂等 | Cloud Audit Logs 数据访问（`storage.objects.get`、`list`、`create`，Pub/Sub 数据访问以实际审计支持为准）；GCS 访问日志与 Pub/Sub 指标 `num_undelivered_messages`、`oldest_unacked_message_age`、`pull_message_operation_count`、死信指标；服务账号密钥创建告警；VPC 流日志 | 删除测试桶/对象、主题/订阅/死信主题；移除 IAM 绑定；删除测试服务账号/Workload Identity 绑定；检查无长期密钥；确认审计日志保留到期后清理 |
| 127 预签名分块 | AWS 测试账号；私有桶 `<BUCKET>`、前缀 `<PREFIX>/`、KMS 密钥 `<KMS_KEY_ID>`；桶阻止公共访问、默认 SSE-KMS、生命周期 1 天中止未完成分片 | 控制端 IAM 只授该前缀 multipart 与 `GetObject` 及 KMS `Decrypt`、`GenerateDataKey`；客户端不持长期 AWS 凭据，预签名 URL 按短期 bearer 能力管理；`<CONTROL_URL>` 与控制面令牌 `<CHANNEL_TOKEN>` 只走 TLS | 单任务分片数不超过 10000；单分片 `<CHUNK_BYTES>` ≥5 MiB（末片除外）；每片预签名 `ExpiresIn=<URL_TTL_SEC>`；清单带 nonce 防重放；失败或超时 `abort_multipart_upload`；结果下载 `Range: bytes=<START>-<END>` 校验 `ContentRange`、分片长度与整体 SHA-256；URL 只在内存、禁日志/Referer/落盘 | S3 访问日志与 CloudTrail 数据事件：`CreateMultipartUpload`、`UploadPart`、`CompleteMultipartUpload`、`GetObject`（Range）、`AbortMultipartUpload`；403 `SignatureDoesNotMatch`、过期 URL、分片数异常、同一 UploadId 来自多 IP；直接访问 S3 而从未调用控制端的主机；T1567.002、T1102.002 | 中止未完成 multipart 并删除对象与测试桶；删除控制端角色与 KMS 密钥；删除生命周期规则；清理本地清单、URL 缓存与测试日志，确认预签名 URL 未被写入任何文件 |

#### 5.6.5 边缘与 Serverless 通道（123、124、10）

| 通道 | 创建与测试资源 | 最小权限与 secret | 配额/限制（卡内记录） | 审计与核对 | 吊销/清理 |
| --- | --- | --- | --- | --- | --- |
| 123 Cloudflare Worker+KV/D1 | 测试账号、自有 `.test` 测试域与测试 Worker；绑定 `TASKS` KV 与 `DB` D1；迁移 SQL 先建 `tasks`/`results` 表与索引；关闭 `preview_urls` 减少公开入口 | `wrangler.toml` 的 `[vars]` 只放非敏感 `URI_PREFIX`、`BACKEND`、`LEASE_SEC`、`TASK_TTL`；`<CHANNEL_TOKEN>` 由 `wrangler secret put CHANNEL_TOKEN` 写入，不写 `vars`/不提交；绑定仅 `TASKS`/`DB` | 仅 `POST <URI_PREFIX>`；请求体上限 64 KiB，超限 413 `E_FRAME`；认证失败 401 不落日志、`Cache-Control: no-store`；无任务 204 空体；D1 原子租约+`env.DB.batch` 提交；KV 最终一致且仅单消费者；`401/413/503` 与 `Retry-After: 5` | Worker Analytics/Logpush 的路径、状态码、子请求、CPU 时间；401/204/200 比例、请求体大小、D1 错误与查询次数、KV 操作量；来源 IP/ASN 突变；Worker 出站 | 删除测试 Worker 与路由；`wrangler kv`/控制台删除测试 KV 命名空间与 D1 数据库；删除 secret；清理本地 `dist/`、`.wrangler/`、`.dev.vars` 与迁移测试数据 |
| 124 AWS Lambda Function URL | AWS 测试账号；SAM CLI 1.100+、Python 3.12；DynamoDB 表 `<TASKS_TABLE>`（按 `implant_id`、`status`、`created_at` 建主键或 GSI，开 TTL 清理过期任务）；Function URL `AuthType=NONE` 仅隔离测试并叠加 HMAC、WAF 限速与账户并发上限，更严测试改 `AWS_IAM` 走 SigV4 | Lambda 角色只授该表及索引的 `dynamodb:GetItem`、`Query`、`UpdateItem`、`PutItem` 与日志写入；`<CHANNEL_TOKEN>` 与 `<HMAC_SECRET>` 经环境变量/密钥管理注入；不同时把 `BUFFERED` 超时设得超过客户端等待上限 | handler 解析 v2 事件，`X-Timestamp` ±300 秒、`X-Channel-Token` 与 `X-Signature` HMAC-SHA256 常量时间比较；`POST /<URI_PREFIX>/poll` 结果先 `PutItem`（`attribute_not_exists(task_id)` 幂等）再条件更新租约；无任务 204 no-store；异常 503+`Retry-After`；同步请求/响应各 6 MB，函数超时测试建议 5–10 秒、客户端超时 45 秒 > 函数 30 秒；冷启动顶层复用 SDK | Lambda CloudWatch 指标 `Invocations`、`Duration`、`Errors`、`Throttles`、`ConcurrentExecutions`；日志 `REPORT` 的 `Init Duration` 识别冷启动；Function URL/WAF 访问日志状态码、路径、来源 IP；204/200/401/429/5xx 比例；CloudTrail 中 Function URL 配置与 IAM 变更 | 删除 Function URL 配置、函数、角色、DynamoDB 测试表与日志组；清理 WAF 规则与并发上限设置；删除本地 `.aws-sam/`、`__pycache__` 与测试配置 |
| 10 云函数最小端点 | 同上测试账号或本地回环模拟；`c2_lambda.py` 作为代码包（Python 3.11+ 运行时、最小内存、超时 5–10 秒）；函数环境变量设 `CSKF_AUTH_TOKEN`、`CSKF_MAX_FRAME`、`CSKF_LOG_LEVEL` | 函数执行角色保持最小权限（写日志即可）；`AuthType=NONE` 时由 handler 校验 Bearer 令牌；`AWS_IAM` 时另加 SigV4 签名层；令牌不入代码/模板 | 单帧 `seq=0,total=1`；`max_frame` 受 6 MB 同步上限约束；客户端 `request_timeout` 默认 15 秒、`max_attempts` 默认 3；内存队列冷启动/并发实例丢失；不实现租约与分片 | Function URL 与 CloudWatch 侧周期性 `UrlRequestCount`、访问日志、函数日志 `request.done`/`task.leased`/`result.stored`、`REPORT Init Duration`；CloudTrail 配置类事件与（若开启）数据事件 | 删除 Function URL 配置、函数、角色与日志组；删除测试数据与本地临时文件；确认无未鉴权测试入口残留 |

#### 5.6.6 Broker 与缓存通道（125、126）

| 通道 | 创建与测试资源 | 最小权限与证书 | 配额/限制（卡内记录） | 审计与核对 | 吊销/清理 |
| --- | --- | --- | --- | --- | --- |
| 125 MQTT | 测试 Mosquitto 2.x Broker 与自建 CA、服务端与客户端证书；只允许测试客户端网段访问 `<MQTT_PORT>`（占位 8883）；主题命名空间 `<NS>` 使用测试普通命名空间，不冒用第三方真实前缀 | `listener 8883`、`cafile <CA_PEM>`、`certfile <BROKER_CERT>`、`keyfile <BROKER_KEY>`、`require_certificate true`、`allow_anonymous false`、`acl_file`；ACL `pattern read <NS>/%c/cmd`、`pattern write <NS>/%c/res` 绑定客户端 ID；paho-mqtt 2.x 用 TLS1.2、保持认证；用户名口令改 `password_file` 与 `%u`；仅授权靶场 | `connect(keepalive=30)`；订阅 cmd（QoS 1、非 retained）；按 `task_id` 去重；发布 res（`<QOS>`、`retain=False`、`MessageExpiryInterval=<MSG_TTL>`）；断线重连与退避；`<SESSION_TTL>` 控制会话；不使用匿名或明文 1883 | Broker 日志 `New client connected`、订阅/发布主题、ACL 拒绝、QoS 1 重投；受控 TLS 终止侧可见 CONNECT、SUBSCRIBE、PUBLISH；主题命名异常、连接抖动与异常保留消息；TLS 证书指纹；T1071.005、T1573.002 | 停止测试 Broker；删除 `./lab-mosquitto` 配置、ACL、证书与持久化数据；停用客户端证书/CA；确认 8883 与 1883 无监听 |
| 126 Redis | Redis 7.2+ 测试实例与 TLS 端口 `<REDIS_TLS_PORT>`；自建 CA、服务端/客户端证书；`<REDIS_HOST>` 仅回环或隔离网段；`<NS>` 用测试命名空间做伪装练习，不冒用第三方真实前缀 | `port 0`、`tls-port <REDIS_TLS_PORT>`、`tls-auth-clients yes`、`aclfile`、`maxmemory-policy noeviction`；ACL `user default off`，用户 `<REDIS_USER>` 仅 `<<NS>:tasks:<IMPLANT_ID>:*`、`processing`、`results` 前缀与命令白名单（`+ping +quit +blmove +lrem +lpush +rpush +lrange +ltrim +expire +ttl`）；`redis-py` 5.x 带 CA 与客户端证书 | `BLMOVE <NS>:tasks:<IMPLANT_ID> <NS>:processing:<IMPLANT_ID> LEFT RIGHT 15`；控制器 `LPUSH`/`LTRIM 0 <MAX_QUEUE-1>`/`EXPIRE <TTL>`；执行后 `LREM`、`RPUSH` 结果并 `EXPIRE`；空队列重试、断线退避、任务 ID 幂等；`ACL DRYRUN` 校验授权 | `ACL LOG` 认证失败与命令拒绝；`CLIENT LIST`/`INFO` 非常规长连接与客户端名；测试实例 `MONITOR` 或 slowlog 可见 `BLMOVE`/`LPUSH`/`LREM`/`RPUSH` 模式与键前缀；TLS 证书指纹；T1071、T1573.002 | 停止测试实例；`DEL` 限定命名空间键；删除 `./lab-redis` 配置、ACL 文件与证书；删除/轮换 `<REDIS_USER>` ACL 口令与客户端证书；确认明文端口与默认用户远程登录关闭 |

搭建顺序建议：先完成 5.2–5.5 的离线与回环自检（不创建任何云资源），再选一条通道按 5.6 建测试资源与最小权限令牌，以 5.7 的门禁和 5.8 的单轮命令验证，最后清理；不要一次创建全部平台资源，避免审计与计费噪声混在一起难以定位。

### 5.7 128 审计脚本运行与门禁

按 128 卡拼合 `audit_saas.py`（9 段，UTF-8 无 BOM），以 `<POLICY>` 限制各通道允许 scope、平台配额、最大 TTL 与危险 scope 例外，以 `<MANIFEST>` 描述待上线通道。运行不联网、不读取令牌内容，只判断环境变量键是否存在。

```bash
# 语法检查（在隔离临时目录执行，生成 __pycache__ 后删除）
python -m py_compile audit_saas.py
rm -rf __pycache__

# 正向基线：示例 manifest/policy 无 high/medium（缺环境变量在默认 require_token_env_present=false 下仅 low）
python audit_saas.py --manifest manifest.json --policy policy.json --report ./logs/audit-pass.json
echo "audit rc=$?"        # 期望 0；报告 findings 为空或仅 low

# 可选：先核对报告权限（POSIX 下脚本收紧为 0600）
# stat -c '%a' ./logs/audit-pass.json

# 负向：用回环临时副本把一个通道的 scope 改成过宽、min_interval_sec 改小、last_rotated 改为超过 30 天
# 仅修改临时副本，不修改基线文件；期望退出码 2，并输出 high/medium findings
jq '(.channels[0].scopes) += ["repo"] | (.channels[0].min_interval_sec) = 0' manifest.json > manifest-bad.json
jq '(.channels[0].scopes) += ["*"]' policy.json > policy-bad.json
python audit_saas.py --manifest manifest-bad.json --policy policy-bad.json > ./logs/audit-bad.json
echo "audit bad rc=$?"    # 期望 2：scope_not_allowed / dangerous_scope / min_interval_too_small 等
jq -e '.findings | length > 0' ./logs/audit-bad.json

# 输入错误：缺失清单或非法 JSON → 退出码 1（不是 2）
python audit_saas.py --manifest ./logs/not-exist.json --policy policy.json >/dev/null 2>./logs/audit-err.jsonl
echo "audit input rc=$?"  # 期望 1
```

说明：审计结果作为门禁，high/medium 时不得上线；修复路径按报告 `fix` 在测试账号后台或配置中执行，若怀疑令牌曾以明文写入 manifest/提交/日志，修复必须包含**吊销并轮换令牌**，仅删除字符串不能消除已泄漏凭据风险。128 卡的退出码约定覆盖 D02 默认分类：0 通过（或仅 low）、2 存在 high/medium、1 参数/输入错误；`stderr` 日志的 `err` 仍保留 `E_ARG`/`E_JSON`/`E_NOT_FOUND`/`E_PERM`/`E_VERIFY` 等短码说明原因。

### 5.8 回环与测试账号验收命令序列（占位符，不写真实令牌）

在已导出环境变量且处于实验临时目录的受控 Bash 中执行；`AUTH` 数组与临时变量只在内存中保存令牌。不要开启 `set -x`，不要把终端记录或日志提交入库。以下为本地离线与回环断言的可复制骨架，真实测试账号步骤按 5.6 逐通道替换 `<API_BASE>` 与资源标识，并保持最小权限。

```bash
# 0) 公共变量：全部取回环或占位符默认值
LAB_DIR="./cskf-lab-cloud"
LOCAL_PORT="${CSKF_LOCAL_PORT:-8080}"
C2_HOST="${CSKF_C2_HOST:-127.0.0.1}"
C2_PORT="${CSKF_C2_PORT:-8443}"
LOG_DIR="${LAB_DIR}/logs"

# 1) 所有已拼合卡脚本的离线自检（不需要平台令牌；失败即停）
set -e
for f in telegram_bot_poll.py discord_gateway_lab.py graph_mail_onedrive_poll.py \
         github_issue_gist_actions.py slack_poll_lab.py notion_poll.py dropbox_poll.py \
         s3_sqs_channel.py azure_blob_queue_channel.py gcs_pubsub_channel.py \
         mqtt_topic_channel.py redis_list_channel.py presigned_multipart_channel.py; do
  # 语法检查后清掉 __pycache__，避免实验产物残留
  python3 -m py_compile "$f" && rm -rf __pycache__
  # 逐卡离线自检：期望 stdout 含 self-check ok 或 selftest.ok 且退出 0
  python3 - "$f" <<'PY'
import subprocess, sys
f = sys.argv[1]
r = subprocess.run([sys.executable, f, "--selftest"], capture_output=True, text=True)
print(f"{f}: rc={r.returncode}")
if r.returncode != 0:
    print(r.stdout[-500:]); print(r.stderr[-500:]); raise SystemExit(1)
PY
done
set +e

# 2) 10 卡离线自检（回环随机端口，不联网）
python3 -m py_compile c2_lambda.py && rm -rf __pycache__
python3 c2_lambda.py --selftest; echo "c2_lambda selftest rc=$?"   # 期望 0

# 3) 09 卡离线自检与回环单轮 dry-run（仅连 127.0.0.1 mock）
python3 -m py_compile 云SaaS轮询.py && rm -rf __pycache__
python3 云SaaS轮询.py --selftest; echo "saas selftest rc=$?"       # 期望 0
python3 云SaaS轮询.py --backend s3 \
  --api-base "http://127.0.0.1:${LOCAL_PORT}" --channel-id "lab/tasks/task.json" \
  --max-polls 1 --dry-run --output-file "./out/result.bin" \
  2> "${LOG_DIR}/saas-loopback.jsonl"
echo "saas loopback rc=$?"                                       # 期望 0
jq -c . "${LOG_DIR}/saas-loopback.jsonl" >/dev/null && echo 'saas jsonl ok'
grep -c 'Bearer\|CSKF_AWS_SECRET_ACCESS_KEY' "${LOG_DIR}/saas-loopback.jsonl" || true  # 期望 0

# 4) 117 卡回环注入失败分支：权限/认证失败退出 4，429 退避后成功
python3 slack_poll_lab.py --mock --local-port 18080 >/dev/null; echo "slack mock rc=$?"      # 期望 0
python3 slack_poll_lab.py --mock --local-port 18081 --inject missing_scope >/dev/null 2>&1
echo "slack missing_scope rc=$?"                                                             # 期望 4
python3 slack_poll_lab.py --mock --local-port 18082 --inject 429 >/dev/null 2>&1; echo "slack 429 rc=$?"  # 期望 0（退避后成功）

# 5) 128 卡门禁：正向通过退出 0，负向 high/medium 退出 2，输入错误退出 1
python3 -m py_compile audit_saas.py && rm -rf __pycache__
python3 audit_saas.py --manifest manifest.json --policy policy.json > "${LOG_DIR}/audit.json"; echo "audit pass rc=$?"
python3 audit_saas.py --manifest manifest-bad.json --policy policy-bad.json > "${LOG_DIR}/audit-bad.json"; echo "audit bad rc=$?"
```

说明：步骤 1 的循环脚本只跑纯标准库离线自检；123/124 使用各自 Node/SAM 校验命令，不混入该循环。09 卡回环断言里的 `grep -c 'Bearer\|CSKF_AWS_SECRET_ACCESS_KEY'` 用于确认日志没有 `Authorization` 头或密钥原文；若命中非 0，立即停止并按第 8 节排查日志脱敏。平台测试账号的单轮验收（每通道一次只读轮询、一次结果写回、一次审计查询、一次吊销后的 401 复验）在 5.6 资源就绪后逐通道执行，执行记录只留脱敏后的判读结论，不提交原始令牌、Cookie、签名 URL 或日志。

## 6. 配额、限流、204/失效与失败分支

### 6.1 204、304 与无任务分支

| 场景 | 预期行为 | 判定与处理 |
| --- | --- | --- |
| 10 卡 `GET /poll?id=<IMPLANT_ID>` 队列为空 | HTTP `204`，无响应体；不记错误 | 客户端遇到 204 直接跳过 JSON 解析与执行，按 `<BEACON_INTERVAL>` ×（1±抖动）休眠；不要把 204 当失败重试 |
| 95 卡 `GET /poll` 空队列 | HTTP `204`，无 `Content-Type`/`Content-Length` | 服务端日志 `poll.empty`、`rc=0`；代理不解析空响应体；不要把 204 写进错误计数 |
| 123 卡 Worker 无任务 | HTTP `204` 空体并带 `Cache-Control: no-store` | 客户端不缓存、不解析；确认响应头存在；`401` 不落日志而 `204` 是正常轮询结果 |
| 124 卡 Handler 无任务 | 返回 `{"statusCode":204,"headers":{"Cache-Control":"no-store"},"body":""}` | 客户端超时 45 秒 > 函数 30 秒；收到 204 直接跳过解析；平台 HTML 错误页不得当任务 |
| 09 卡 Gist/Issues/S3 带 `If-None-Match` | HTTP `304` 即本轮无新任务 | 不解析响应体、不计结果、不计主限流（GitHub 记录 304 不计主限流），继续休眠；结果写回后更新/删除 ETag 缓存键 |
| 09 卡 Slack/Notion 无变化 | Slack 无新消息、Notion 扫描无新任务页 | 用 `oldest` 增量/`start_offset` 游标与内存 `handled` 去重；不把空结果当错误 |
| 113 卡 `getUpdates` 空响应 | `ok:true`、`result:[]` | 继续轮询；不推进无效 offset；不要因空结果缩短长轮询间隔 |
| 114 卡 REST 历史轮询无新消息 | 返回空数组 | 推进 `after`/`LAST_MESSAGE_ID` 游标不越界；保持心跳与重连 |
| 118 卡 query 返回空/游标 | `results:[]`、`has_more:false` | 按 `<POLL_INTERVAL>` 休眠；保留 `next_cursor` 不丢页 |

### 6.2 429、限流头与退避

| 通道/卡 | 限流信号 | 退避与重试规则（按卡） | 失败退出 |
| --- | --- | --- | --- |
| 09 卡 | HTTP `429` + `Retry-After`；GitHub 次级限流 `403` 带 `Retry-After` 或 `x-ratelimit-remaining: 0`；S3 `503 SlowDown`；Slack HTTP 200 `ok:false,error:"ratelimited"`；Notion `529 service_overload` | 优先 `Retry-After` 十进制秒（封顶 300 秒）；其次 GitHub `x-ratelimit-remaining: 0` + `x-ratelimit-reset`（UTC 纪元秒仅此处用挂钟换算）；否则指数退避+抖动（约 2s、4s…上限 60s，±25% 抖动）。只读请求超时/网络/429/5xx/529 最多 3 次；写请求只在 429/Slack ratelimited 等待重试，网络超时与 5xx 不重发 | 重试耗尽退出 2（`E_RATE_LIMIT` 或 `E_INTERNAL`） |
| 10 卡 | 平台 429/5xx/网络抖动，优先 `Retry-After`，否则 0.5 秒起指数退避加抖动 | 每次操作最多 `<MAX_ATTEMPTS>` 次（默认 3，范围 1–10）；连续 8 次轮询失败退出 2；不把平台错误当任务 | 退出 2（`E_NET`/`E_TIMEOUT`/`E_RATE_LIMIT`/`E_INTERNAL`） |
| 113 卡 | `429` + `retry_after`；`ok=false` 的 `description`；`409` webhook 冲突 | 按 `retry_after` 退避并尊重 `ok=false`；`409` 先确认并移除测试 bot 的 webhook 再轮询，不盲目重连 | 按 113 卡错误分类（权限/参数/网络）退出 |
| 114 卡 | `401/403/429` REST；Webhook 429 退避重试一次；关闭码 4014/4004 | 429 按 `Retry-After`/JSON 退避（封顶 300 秒）；`Resume` 失败由 op 9 兜底；`Invalid Session` 才重新 `Identify`；`4014` 不降级重试 | 认证失败退出 4；限流/网络退出 2 |
| 115 卡 | Graph `429 Retry-After`；`401` 刷新令牌一次；delta 高频轮询告警 | `429` 严格读 `Retry-After`；`401` 只刷新一次，再失败退出 4；不发租户级请求 | 权限/认证退出 4，网络/限流退出 2 |
| 116 卡 | `403/429` 按 `Retry-After`、`X-RateLimit-Reset` 与限流余量头 | 先看余量与重置时间，再等待重试；`304` 不计主限流；不自动跟随非白名单重定向 | 限流耗尽退出 2；权限退出 4 |
| 117 卡 | `429 Retry-After`；`ok:false`（`ratelimited`、`missing_scope`、`not_in_channel`、`invalid_auth`） | `429`/`ratelimited` 退避重试；`missing_scope`/`not_in_channel` 按权限错误退出 4 并提示所需 scope/邀请 bot；`invalid_auth` 停止轮询退出 4 | 退出 4 或 2（按短码） |
| 118 卡 | 每连接每 60 秒 180 次（Business/Enterprise 600 次）；`429 Retry-After`；`529 service_overload`；`409` 冲突 | 客户端总速率限制在 3 请求/秒以内；429/529 退避；409 重读页面后重试；保留并原样回传 `next_cursor` | 限流耗尽退出 2，权限退出 4 |
| 119 卡 | `429 Retry-After`；`401` 刷新令牌一次；`path/not_found`；cursor 失效 | 429 等待；401 只刷新一次；`path/not_found` 跳过并告警；cursor 失效重建后继续 | 认证失败退出 4，限流/网络退出 2 |
| 120/121/122/127 | `Throttling`/`SlowDown`/`429`、`503`、`412`/`409`/`404`、SQS/Queue 可见性超时重投 | 结果先持久化再确认/删除消息；可见性超时或租约过期重投；`ApproximateReceiveCount`/`dequeue_count`/`delivery_attempt` 超限转 DLQ/死信并告警；`IfNoneMatch`/ETag/`generation`/`message_id` 幂等防重 | 瞬时错误不退出，连续失败/权限错误退出 2/4 |
| 123/124 | Worker/Lambda 平台限流与 `401/403/413/429/503`；123 的 64 KiB 上限与 124 的 6 MB 上限 | 不重试已写成功的写请求；返回 `Retry-After` 时按值退避；401 不落日志；503 由平台/函数返回并带 `Retry-After`；不把平台 HTML 错误页当任务 | 退出 2/4 按卡内映射 |
| 125/126 | Broker/Redis 连接错误、QoS 1 重投、ACL 拒绝、空队列 | 断线重连并退避；空队列重试/`BLMOVE` 阻塞等待；任务 ID 幂等；ACL 拒绝立即停止并核对用户/键前缀 | 认证/权限退出 4，网络/超限退出 2 |
| 128 卡 | 非网络脚本，不访问云端 | 用 findings 的 `fix` 修复后在隔离副本复跑；high/medium 退出 2；输入/策略非法退出 1 | 0/2/1 专用约定 |

### 6.3 401/403、令牌失效/吊销、404/410 与过期资源

| 场景 | 典型信号 | 处理 |
| --- | --- | --- |
| 令牌缺失/格式错 | 本地即退出 1（`E_ARG`）或服务端 400；日志不写令牌原文 | 检查环境变量是否存在且长度/字符集符合；不要从命令行传令牌；用静默读入或未入库配置注入 |
| 令牌错误/过期/已吊销 | 10/95/09 等：HTTP `401`，`error` 信封 `rc=4`、`err="E_AUTH"` 或平台 `401`/`invalid_auth`/`token_expired`/`token_revoked`/`unauthorized`；退出 4 | 不重试（除 115/119 按卡刷新令牌一次外）；核对平台令牌状态与到期时间，在平台轮换后更新环境变量，重跑门禁与单轮验收；不要用旧令牌反复冲击 |
| 权限/scope 不足 | 09/117/Vault 等：`403` 或 HTTP 200 `ok:false`、`missing_scope`/`not_in_channel`/`AccessDenied`/`Forbidden`；退出 4（`E_PERM`）；GitHub 私有仓库权限不足可能返回 404 | 按 5.6 表核对最小 scope 与资源范围（bot 是否在测试频道、PAT 是否覆盖目标仓库、RBAC 是否在容器/队列级、应用是否共享到目标邮箱组/站点）；补授权只到必要资源并在清单同步，完成后复跑 128 卡 |
| `403` 实为限流 | GitHub `403` 带 `Retry-After` 或 `x-ratelimit-remaining: 0` | 按限流路径重试并计 `E_RATE_LIMIT`，不当权限失败直接退出 |
| 资源不存在/失效 | `404`/`410 Gone`/`path/not_found`/`NoSuchQueue`/`QueueDoesNotExist`/`not found` | 09 卡 `410`/`404` 退出 1（`E_NOT_FOUND`）；119 卡 `path/not_found` 跳过并告警；检查测试资源是否被删除、Gist/页面/频道/桶/队列是否仍存在，重建资源并更新占位符；不要在生产资源上试 |
| 资源失效/欠费/停用/配额耗尽 | 平台拒绝服务、`403`/`429`/资源不可用、429 长期不退、审计中断，令牌仍在但无权限 | 立即停止轮询，核对测试账号状态/配额/账单与平台通告；不尝试绕过配额或换用共享账号；记录事件后清理并重新评估 |
| 浏览器/Webhook 冲突 | 113 卡 `409` 表示 webhook 冲突；117 `not_in_channel`；114 `4014` intent 未授权、`4004` 认证失败 | 113 先确认并移除测试 bot 的 webhook；117 邀请 bot 到测试频道并核对 scope；114 核对测试应用 intent 与 bot token，`4014` 不降级 |
| 内容校验失败 | 签名/HMAC/摘要不符、对象元数据哈希不符、内容冲突 `409` | 120/127 校验对象元数据/分片 SHA-256，不符不执行并告警；123/124 常量时间比较失败返回 401/403 并记事件（不落令牌）；结果冲突按 `E_FRAG`/409 处理，不覆盖他人结果 |

### 6.4 分通道配额与限制速查

| 通道 | 关键限制（按卡内记录；实际以测试账号控制台为准） | 触发后的现象 |
| --- | --- | --- |
| 09（五后端） | 每请求/响应/内容上限 `<MAX_FRAME>` 默认 1 MiB、最大 4 MiB；Gist 单文件 >1 MB 或文件数 >300 时 `truncated:true`；Issues `per_page` 最大 100（卡用 20）；Slack history 单页最多 100、每频道 `chat.postMessage` 约 1 条/秒；S3 超速 `503 SlowDown`；Notion 评论 `rich_text` 每项 ≤2000 字符、最多 100 项 | 超限 `E_FRAME` 退出 3；`truncated:true` 也退出 3；Slack 429 或 `ratelimited` 退避；Notion 429/529 退避 |
| 10 | 同步请求/响应各 6 MB；请求行与请求头合计 1 MB；每实例每秒最多 10 个同步请求；每函数每 10 秒最多扩展到 1000 执行环境；超时默认 3 秒可调、测试建议 5–10 秒；Init 阶段限时 10 秒；内存队列不跨冷启动保留 | 413/6 MB 拒绝；429/5xx 按 `<MAX_ATTEMPTS>` 重试后退 2；冷启动后任务丢失只能由外部存储补齐 |
| 95 | 请求体上限 `<MAX_FRAME>` 默认 1 MiB（硬上限 4 MiB）；`output` 单条上限 512 KiB；`ReadHeaderTimeout 5s`/`ReadTimeout 10s`/`WriteTimeout 15s`/`IdleTimeout 60s`；`Shutdown` 5 秒超时 | 413 `E_FRAME`；输出超限/写盘失败按 `E_PERM`/`E_INTERNAL`；优雅退出超时退出 2 |
| 113 | `getUpdates` 长轮询建议 25 秒、不超过 50 秒；`sendMessage` 4096 字符分片；`getUpdates` 仅允许 `message`/`channel_post`；409 webhook 冲突、429 `retry_after` | 长轮询超时/409/429 按卡内分支；分片发送避免超长 |
| 114 | 心跳约 41 秒；消息正文按卡内 2000 字符处理；网关关闭码 4014/4004；Webhook 429；REST 分页 `after/limit=100` | 关闭码映射到退出码；429 退避一次；4014 不降级 |
| 115 | Graph delta/OneDrive 分页增量；大文件上传会话分片；`429 Retry-After`；`401` 刷新一次；证书按指纹替换 | 401 刷新失败退出 4；429 退避；未授租户级权限时 403 |
| 116 | Issues `per_page` 最大 100（卡用 30）；Actions runs `per_page=10`；PAT 近 30 天未用权限提示；403/429 按 `Retry-After`/`X-RateLimit-Reset` | 304 跳过；403 权限或次级限流按头区分；限流耗尽退出 2 |
| 117 | Tier 1–4（history 约 50+ 次/分）；`chat.postMessage` 每频道约 1 条/秒并受工作区每分钟数百条限制；history 单页最多 100 | 429 与 HTTP 200 `ok:false` 都退避；`missing_scope`/`not_in_channel` 退出 4 |
| 118 | 每连接每 60 秒窗口 180 次（Business/Enterprise 600 次）另有工作区共享额度；`page_size` 1–100；评论 `rich_text` 每项 ≤2000、最多 100 项；卡内客户端总速率 ≤3 请求/秒 | 429/529 退避；403 常见于未开启评论能力；409 重读 |
| 119 | `list_folder` 单页 `limit=100`；上传单请求上限，大文件走 `upload_session`；`429 Retry-After`；App Folder 外访问被拒 | 401 刷新一次；429 退避；cursor 失效重建 |
| 120 | SQS `MaxNumberOfMessages=10`、`WaitTimeSeconds=20`、`VisibilityTimeout=30`；`ApproximateReceiveCount > <MAX_RECEIVE>` 转 DLQ；`ListObjectsV2` `MaxKeys` 最大 1000（卡调用 `ListObjectsV2` 补扫） | 失败不删等重投；超限转 DLQ 并告警；403/401 退出 4 |
| 121 | `receive_messages(max_messages=10, visibility_timeout=30)`；`dequeue_count > <MAX_DEQUEUE>` 告警；Blob 租约 30 秒；`upload_blob(overwrite=false)` | 404/409/412/429 按卡内分支；权限/密钥类型错误 403 退出 4 |
| 122 | Pub/Sub `pull(max_messages=10, timeout=<PULL_TIMEOUT>)`；死信按 `delivery_attempt` 超限；GCS `list_blobs` 前缀/`start_offset`；条件下载 ETag、条件创建 `if_generation_match=0` | 结果写入成功后才 ack；长任务 `modify_ack_deadline`；死信与未投递指标告警 |
| 123 | 请求体上限 64 KiB；仅 `POST <URI_PREFIX>`；D1 原子租约、KV TTL `<TASK_TTL>` 与租约 `<LEASE_SEC>`；KV 最终一致仅单消费者；`401` 不落日志；413/503 带 `Retry-After: 5` | 超限 413 `E_FRAME`；认证失败 401 零日志；D1/KV 异常 503 `E_INTERNAL` |
| 124 | 同步请求/响应各 6 MB；函数超时测试建议 5–10 秒、模板默认 30 秒；客户端超时 45 秒 > 函数 30 秒；`X-Timestamp` ±300 秒；`AuthType=NONE` 仅隔离测试并叠加 HMAC/WAF/并发上限 | 超时/越界 401/403；超限 413；平台 429/502/503 由客户端按退避处理，连续 8 次退出 2 |
| 125 | TLS 8883、mTLS、`require_certificate true`、`allow_anonymous false`；`keepalive=30`；QoS 1 重投；`MessageExpiryInterval=<MSG_TTL>`；`<SESSION_TTL>` 控制会话 | ACL 拒绝即断开；重投按 `task_id` 去重；断线退避重连 |
| 126 | `port 0` 关闭明文；`maxmemory-policy noeviction`；`BLMOVE ... 15` 阻塞 15 秒；`LTRIM 0 <MAX_QUEUE-1>`、`EXPIRE <TTL>`；ACL 命令与键前缀白名单 | 队列满由 LTRIM 截断防膨胀；ACL 拒绝记 `ACL LOG`；内存满 `noeviction` 报错不丢已有键 |
| 127 | 单任务 ≤10000 片；单片 `<CHUNK_BYTES>` ≥5 MiB（末片除外）；`ExpiresIn=<URL_TTL_SEC>`；`IfNoneMatch`/nonce 防重放；生命周期 1 天中止未完成分片 | 过期 URL 403；分片哈希不符中止并 `abort_multipart_upload`；多 IP 同 UploadId 告警 |
| 128 | `safety_factor <= 1`、`max_requests_per_min <= quota_per_min × safety_factor`、`min_interval_sec >= ceil(60 / rpm)`；`retention_days >= 30`；`max_rotate_days` 默认 30 | 违规记 high/medium finding 并退出 2；输入/策略非法退出 1 |

### 6.5 审计日志与令牌权限核对清单

在每次单通道验收后逐项勾选，发现缺项先修复再继续：

- [ ] **专用账号**：测试账号/项目/工作区独立于个人与生产，资源名使用 `cskf-lab-*`，无共享成员或管理员例外。
- [ ] **令牌状态**：令牌来源、创建日期、到期/刷新策略、主体、scope/权限与资源范围在控制台可读；环境中只有变量名/键存在性，不把令牌原文写入日志、报告、提交或聊天。
- [ ] **最小权限核对**：实际授予的 scopes 是 `<POLICY>` 中 `allowed_scopes` 的子集，无 `*`、无 `admin`/`admin:*`、无未审批的 `offline_access`；云 IAM/RBAC 只覆盖测试前缀/容器/队列/表/订阅；未授租户级 `User.Read.All`/`Files.ReadWrite.All`/`s3:*`/`storage.admin`/`pubsub.publisher`/账户 Contributor/密钥操作。
- [ ] **资源隔离**：私有可见性、无公共访问/公共路由；URL/函数/Webhook/预签名 URL 只在内存或临时变量，不进日志/Referer/磁盘；测试域名只用 `.test` 或仅隔离解析。
- [ ] **审计开启与保留**：平台审计/访问日志/数据日志已开启，逻辑名写入 `<MANIFEST>.audit_log`，`retention_days >= 30`；确认一次测试轮询在审计中可查到对应主体、动作、资源、时间与来源 IP/UA（按平台能力，SQS 数据面等不在管理审计中的要单独看指标/访问日志）。
- [ ] **告警覆盖**：`alert_on` 至少含 `401`、`403`、`429`、`new_ip`；对异常 IP/ASN、宽权限、30 天未用 scope、令牌超期未轮换、删除审计/策略变更设置告警或巡检。
- [ ] **配额与速率**：`max_requests_per_min` 不超过平台配额 × 安全余量；`min_interval_sec` 满足整数秒公式；轮询间隔与抖动符合 `<POLL_INTERVAL>`/`<BEACON_INTERVAL>` ×（1±`<JITTER>`%）；未通过缩短等待或并发多客户端共用同一身份冲击配额。
- [ ] **失效处置**：401/403/429/404/410/409/412/413/5xx 各有明确处理与退出码；令牌吊销后复验返回 401 且不再重试；资源欠费/停用/配额耗尽时停止轮询并记录。
- [ ] **门禁通过**：`audit_saas.py` 对当前 `<MANIFEST>`/`<POLICY>` 退出 0（或仅 low），报告 findings 为空或已解释；报告文件权限 0600（POSIX）或 NTFS 仅当前用户可读；high/medium 未清零前不上线。
- [ ] **清理与吊销留痕**：令牌在平台侧已吊销/轮换、测试资源已删除、审计中可查到吊销动作与后续 401；本地状态/日志/证书/配置已删除，快照或检查表确认无残留。

### 6.6 常见失败分支与退出码对照

| 失败场景 | 退出码 | 短码 | 本配方中的典型位置 |
| --- | --- | --- | --- |
| 未知参数、缺值、必填占位符缺失、数值越界、枚举/URL/路径非法、显式配置文件不存在 | 1 | `E_ARG` | 所有卡 CLI 与四层配置校验；128 卡参数/输入错误统一 1 |
| 资源不存在（404/410/`NoSuchQueue`/`path/not_found`） | 1 | `E_NOT_FOUND` | 09 卡 410/404、120 预检 `NoSuchQueue`、95 未知 `task_id`、10 未知 `tid` |
| 连接被拒、DNS 解析失败、连接重置、TLS 握手失败 | 2 | `E_NET` | 09/10/95 与 113–127 网络失败；不返回 0 |
| 请求/响应超时、重试耗尽、`Shutdown` 超时 | 2 | `E_TIMEOUT` | 10/95 与各通道超时分支 |
| 429 限流重试耗尽、平台 503/502 | 2 | `E_RATE_LIMIT`/`E_INTERNAL` | 09/10/114–124 等 |
| JSON 语法错、BOM、非 UTF-8、重复键、顶层非对象 | 3 | `E_JSON` | 所有读配置/响应的卡；128 卡输入错误退出 1 但日志短码 `E_JSON` |
| 字段类型/格式不符、签名/HMAC/摘要/证书校验失败、任务版本不支持 | 3 | `E_VERIFY`/`E_VERSION` | 四层配置合并、123/124 签名校验、证书校验 |
| 帧/请求体/单帧超限、媒体类型不支持、分片/重组冲突 | 3 | `E_FRAME`/`E_TYPE`/`E_FRAG` | 95 413、10/123/124 超限、115/120/127 分片与冲突 |
| 令牌缺失/错误/过期/吊销（服务端 401）、权限/scope 不足（403） | 4 | `E_AUTH`/`E_PERM` | 09/10/95/113–127 的认证与权限分支 |
| 文件/注册表/进程/端口/证书目录访问被拒 | 4 | `E_PERM` | 95 证书/结果目录、128 报告写失败（退出 1）、本机证书/配置权限 |
| 任务 `command` 不在允许列表 | 任务结果 `rc=1`（进程可退出 0） | 结果对象 `E_ARG` | 09 卡拒绝 `whoami` 等并回传拒绝结果；10 卡不允许命令记 `failed` |

说明：128 卡按需求行只用 0/1/2，覆盖 D02 默认分类（0 通过或仅 low、2 存在 high/medium、1 输入/参数错误），其 `stderr` 的 `err` 仍保留 `E_*` 短码；不要把这套 0/1/2 误套到其他卡。10 卡与 09 卡在服务端/记录侧返回的错误信封 `rc` 只取 0–4 分类值，与实际 HTTP 状态码（200/204/400/401/403/404/409/413/429/503）按 D02 第 5.2 节映射；不得把平台原始状态码或异常文本直接写进结果帧 `rc`。

## 7. 验收断言与命令序列

### 7.1 验收断言表

每条断言给出执行条件、预期输出/状态码与退出码。`curl` 默认对 4xx/5xx 仍退出 0；需要非零退出时用 `--fail-with-body`（得到 22），验收以 `-w '%{http_code}'` 与 `jq -e` 断言为准。平台测试账号断言（A25 起）只在 5.6 资源与最小权限令牌就绪后执行，记录只写脱敏判读，不提交原始输出。

| 编号 | 动作与条件 | 预期结果与退出码 |
| --- | --- | --- |
| A1 | 5.1 工具版本与回环令牌长度检查；在仓库外新建 `./cskf-lab-cloud` 临时目录 | 所选工具版本满足基线；`${#CSKF_AUTH_TOKEN}` ≥16；目录内只有实验文件、不含仓库文件；命令退出 0 |
| A2 | 09 卡 `python -m py_compile 云SaaS轮询.py && python 云SaaS轮询.py --selftest` | 语法检查通过；自检退出 0，日志含 `selftest.ok` 与 11/11 用例通过；不联网、不需要令牌 |
| A3 | 09 卡对回环 mock 单轮 `--backend s3 --api-base http://127.0.0.1:<LOCAL_PORT> --max-polls 1 --dry-run` | 退出 0；日志 `config.loaded` 中令牌字段为 `***`；有 `task.recv` 或 `poll.not_modified`、`output.written`、`poll.done`；日志不含 `Authorization` 头、`Bearer` 或密钥原文 |
| A4 | 09 卡 `--api-base` 给非回环明文 `http://` 或含 `user:pass@`/查询串 | 不联网，立即退出 1（`E_ARG`）；不对明文 URL 继续请求 |
| A5 | `c2_lambda.py` 的 `python -m py_compile` 与 `--selftest` | 语法检查通过；自检退出 0，输出 27 项 PASS、0 项 FAIL；只监听 `127.0.0.1` 随机端口 |
| A6 | 10 卡 `--poll --once` 指向 `<FUNCTION_URL>=http://127.0.0.1:8787` 空队列端点 | HTTP 204 时客户端退出 0，不解析响应体；缺令牌退出 1（`E_ARG`）；错令牌/401 退出 4（`E_AUTH`）；连续连接失败按 `max_attempts` 重试后退出 2（`E_NET`/`E_TIMEOUT`） |
| A7 | 95 卡 `go build -o c2server.exe 自研HTTPC2服务端.go`、`gofmt -l` 与 `--selftest` | 构建成功、`gofmt -l` 无输出；自检末行含 `selftest ok: ... no_network=1`、退出 0；不打开监听端口 |
| A8 | 95 卡回环启动后 `POST /register` 与空队列 `GET /poll` | `/register` HTTP 200，返回 `session_id` 与 `session_token`；`/poll` HTTP 204、响应体为空、无 `Content-Type`/`Content-Length`；日志有 `register.ok` 与 `poll.empty`（`rc=0`） |
| A9 | 95 卡用错令牌或拿会话令牌调 `/task`（或拿操作员令牌调 `/poll`） | HTTP 401、`error` 信封 `rc=4`、`err="E_AUTH"`；响应带 `WWW-Authenticate`；日志记 `auth.fail` 且不含令牌原文；进程继续服务不退出 |
| A10 | 113–122、125–126、127 各脚本 `py_compile` 后 `--selftest`（127 用 `-B`） | 语法检查通过且清理 `__pycache__`；全部自检退出 0，stdout 含 `self-check ok`（09 卡为 `selftest.ok` 与用例数）；均不联网、不需要平台令牌 |
| A11 | 113 卡回环 `--mock --long-poll-sec 2 --log-level DEBUG`（需 `requests`） | 退出 0，仅连 `127.0.0.1`；日志无 Bot token 原文与完整带 token URL；state/tasks 目录生成后按第 9 节删除 |
| A12 | 114 卡 `--selftest`；有依赖时 `--run` 仅对回环/测试服务器验证 | 自检 `self-check ok`、退出 0；`4014`/`4004` 关闭码被映射为对应退出码，不降级重试；Webhook URL 日志脱敏 |
| A13 | 115 卡 `--selftest` 与回环 `--mock --log-level DEBUG` | 自检 `self-check ok`、无令牌/secret 原文、退出 0；回环含约 1 秒 429 退避并输出 `mock ok: ...`，不写 `<STATE_FILE>` |
| A14 | 116 卡 `--selftest` 与回环 `--mode mock --local-port 8080 --log-level DEBUG` | 自检 `self-check ok`、退出 0；回环 304/200 分支与评论回传日志正常，日志不含 PAT；删除 `<ETAG_STATE>` 与 `__pycache__` |
| A15 | 117 卡 `--selftest`、回环 `--mock`，及 `--inject missing_scope`/`not_in_channel`/`invalid_auth`/`429` | 自检退出 0；正常回环退出 0 并输出 `mock ok ...`；权限/认证注入退出 4（`E_PERM`/`E_AUTH`）；429 注入 1 秒退避后仍成功退出 0 |
| A16 | 118 卡 `--selftest` 与回环 `--mock --log-level DEBUG` | 自检 `self-check ok`、退出 0；回环仅连 `127.0.0.1:<LOCAL_PORT>`，虚拟时钟驱动退避/限速断言，输出 `mock ok: ...`，不写 `<STATE_FILE>` |
| A17 | 119 卡 `--selftest` 与回环 `--mock --log-level DEBUG` | 自检 `self-check ok`、无凭据原文、退出 0；回环仅连回环，运行后删除 state 目录与 `__pycache__` |
| A18 | 120/121/122/127 卡 `--selftest` | 纯内存 `FakeCloudPort`/`FakeS3` 自检，不导入 SDK/`boto3`、不打开套接字、不读写磁盘、不需要云凭据；输出 `self-check ok`、退出 0 |
| A19 | 123 卡 `node --input-type=module --check < worker.js && node --check selftest.mjs`、`node selftest.mjs`、替换占位符后 `wrangler deploy --dry-run --outdir dist` | Node 语法检查通过、不生成产物；`selftest.mjs` 末行 `self-check ok`、退出 0（401 零日志、D1 原子租约、KV 轮转断言通过）；Wrangler 只打包校验不发布；校验后删除 `dist/`、`.wrangler/`、`.dev.vars` |
| A20 | 124 卡 `python3 -m py_compile lambda_function.py`、`python3 lambda_function.py --selftest`、`sam validate --lint --template-file template.yaml`、`jq -e . cskf.json >/dev/null` | 语法与配置校验通过；`--selftest` 退出 0；不部署函数、不创建 DynamoDB/URL 资源；模板/配置校验退出 0 |
| A21 | 125 卡 `--selftest`、`--emit-config ./lab-mosquitto`、`--check-broker ./lab-mosquitto/mosquitto.conf` | 自检 `self-check ok`、退出 0；生成的 `mosquitto.conf`/ACL 检查通过；配置含 `require_certificate true`、`allow_anonymous false`、`port` 无明文 1883 |
| A22 | 126 卡 `--selftest`、`--emit-config ./lab-redis`、启动测试实例后执行 `redis-cli --tls ... ACL DRYRUN <REDIS_USER> BLMOVE <KEY> <KEY> LEFT RIGHT 1` | 自检 `self-check ok`、退出 0；生成的配置含 `port 0`、`tls-port`、`aclfile`、`user default off`；`ACL DRYRUN` 对目标前缀命令返回允许、对白名单外键/命令拒绝；不开放明文端口 |
| A23 | 128 卡对回环示例 `<MANIFEST>`/`<POLICY>` 运行 `python audit_saas.py --manifest manifest.json --policy policy.json --report ./logs/audit-pass.json` | 退出 0；报告 `findings` 为空或仅 `low`（未设置环境变量时 `token_env_missing` 为 low）；报告文件存在且权限为 0600（POSIX）或 NTFS 已收紧；不读取/打印令牌值 |
| A24 | 128 卡对临时负向副本运行：scope 增加 `repo`/`*`、`min_interval_sec` 设 0、`last_rotated` 超期 | 退出 2；报告 `findings` 含 `scope_not_allowed`/`dangerous_scope`/`min_interval_too_small`/`token_rotation_overdue` 等，每项只有 `severity`/`check`/`channel`/`fix` 四字段；不输出带凭据的原始字符串 |
| A25 | 128 卡输入错误：`--manifest` 指向不存在文件、或清单含 BOM/重复键/非法 JSON、或 `policy` 缺 `channels` | 退出 1（不是 2）；`stderr` JSONL 含对应 `E_ARG`/`E_JSON`/`E_NOT_FOUND`/`E_VERIFY` 说明；不输出 stdout 报告 |
| A26 | 测试账号单通道最小权限核对：将实际授予的 scopes 与 `<POLICY>.allowed_scopes`、平台控制台权限页逐项比对；把实际 scope 集临时写入回环 `<MANIFEST>` 副本跑 128 卡 | 实际 scope ⊆ 允许集合；多授或漏授均在 128 卡中表现为 finding（过宽退出 2、过窄导致运行期 403 退出 4）；不使用通配/管理员/未审批 `offline_access` |
| A27 | 测试账号审计核对：单轮只读轮询后，在平台审计/访问日志按主体、时间窗、资源、动作检索 | 能查到对应的轮询请求（如 `getUpdates`、`conversations.history`、`GetObject`/`ReceiveMessage`、Worker/Function 调用等，按通道能力）与来源 IP/UA；401/403/429 测试有一次记录；保留期 ≥30 天；SQS/Redis 等不在管理审计的数据面改看指标/slowlog/访问日志 |
| A28 | 令牌吊销复验：在测试账号平台吊销/轮换该通道令牌（或删除应用/撤销 refresh token/PAT/bot token），保持旧值在本机环境变量中，执行一次单轮只读轮询 `--max-polls 1 --dry-run` | 平台返回 401/`invalid_auth`/`E_AUTH` 等；进程退出 4；不重试（115/119 至多刷新一次后退出 4）；平台审计记录吊销动作；更新环境变量为无效测试值退出，不写入日志 |
| A29 | 资源失效与配额分支（按所选平台能力）：删除测试资源、或把测试配额/限流触发到 429 后再复测；09 卡 410/404、120 `NoSuchQueue` | 09 卡 410/404 退出 1（`E_NOT_FOUND`）；120 预检缺队列/桶退出 1；429 按 6.2 节退避后仍限流退出 2（`E_RATE_LIMIT`）；资源失效不误当成功，也不输出令牌或载荷 |
| A30 | 清理复验：停止全部自建进程、删除实验目录与平台测试资源并吊销令牌后，检查环境变量、监听端口、本地文件与平台资源列表 | 新会话中 `env | grep '^CSKF_'` 无输出、`env | grep -E '^LAB_(GH|SLACK)_TOKEN='` 无输出；`8443/8787/8080/8883/<REDIS_TLS_PORT>/18080` 无自建监听；实验目录、证书、日志、状态、`__pycache__`、`dist/`、`.wrangler/` 已删除；平台测试资源为空、令牌列表无本次令牌；快照或检查表确认恢复 |

### 7.2 回环验收命令片段

以下片段在 5.1 的 `./cskf-lab-cloud` 目录、已导出回环令牌的受控 Bash 中执行；只针对回环 mock 与本地脚本，不访问真实平台。不要开启 `set -x`，不要把输出目录提交入库。

```bash
# A2/A3：09 卡离线自检与回环单轮断言（日志不出现凭据/Bearer）
python3 云SaaS轮询.py --selftest > ./logs/saas-selftest.out 2>&1
echo "09 selftest rc=$?"   # 期望 0

python3 云SaaS轮询.py --backend s3 \
  --api-base "http://127.0.0.1:${LOCAL_PORT}" --channel-id "lab/tasks/task.json" \
  --max-polls 1 --dry-run --output-file "./out/result.bin" \
  > ./logs/saas-run.out 2> ./logs/saas-run.jsonl
echo "09 loopback rc=$?"   # 期望 0
jq -e 'select(.event=="config.loaded") | .msg | contains("***")' ./logs/saas-run.jsonl >/dev/null
grep -c -E 'Bearer[[:space:]]+[A-Za-z0-9._~-]{16,}|CSKF_AWS_SECRET_ACCESS_KEY' ./logs/saas-run.jsonl || true
# 上一行命中应为 0；若命中说明日志脱敏失败，停止并排查

# A4：09 卡拒绝非回环明文 http（不发起请求）
python3 云SaaS轮询.py --backend s3 --api-base http://10.0.0.10:8080 --max-polls 1 --dry-run \
  > ./logs/saas-http.out 2> ./logs/saas-http.jsonl
echo "09 plain-http rc=$?"  # 期望 1（E_ARG）

# A5/A6：10 卡自检与 204 单次轮询
python3 c2_lambda.py --selftest > ./logs/lambda-selftest.out 2>&1
echo "10 selftest rc=$?"    # 期望 0
CSKF_FUNCTION_URL="http://127.0.0.1:8787" CSKF_IMPLANT_ID="lab-implant-01" \
  CSKF_AUTH_TOKEN="$CSKF_AUTH_TOKEN" python3 c2_lambda.py --poll --once \
  > ./logs/lambda-poll.out 2> ./logs/lambda-poll.jsonl
echo "10 poll-once rc=$?"   # 空队列 204 时期望 0

# A10/A15：代表卡的回环注入分支（117 权限失败退出 4；429 退避后成功）
python3 slack_poll_lab.py --selftest >/dev/null; echo "117 selftest rc=$?"
python3 slack_poll_lab.py --mock --local-port 18080 >/dev/null; echo "117 mock rc=$?"
python3 slack_poll_lab.py --mock --local-port 18081 --inject invalid_auth >/dev/null 2>&1
echo "117 invalid_auth rc=$?"   # 期望 4
python3 slack_poll_lab.py --mock --local-port 18082 --inject 429 >/dev/null 2>&1
echo "117 429 rc=$?"             # 期望 0（退避后仍成功）

# A23/A24/A25：128 卡正向、负向与输入错误退出码
python3 audit_saas.py --manifest manifest.json --policy policy.json > ./logs/audit-pass.json 2> ./logs/audit-pass.jsonl
echo "128 pass rc=$?"            # 期望 0
python3 audit_saas.py --manifest manifest-bad.json --policy policy-bad.json > ./logs/audit-bad.json 2> ./logs/audit-bad.jsonl
echo "128 bad rc=$?"             # 期望 2
python3 audit_saas.py --manifest ./logs/not-exist.json --policy policy.json >/dev/null 2> ./logs/audit-err.jsonl
echo "128 missing-manifest rc=$?"  # 期望 1
jq -e '.findings | all(if type=="object" then (keys|sort)==["channel","check","fix","severity"] else false end)' ./logs/audit-bad.json >/dev/null
```

平台测试账号部分（A26–A29）按 5.6 逐通道手动执行：每通道只做一次只读轮询、一次 `--dry-run` 回写演练、一次审计查询、一次吊销后复验；命令中的端点、资源标识、scope 与审计字段全部取测试账号值，不把真实值写入本文或提交记录。平台侧原始响应含令牌/签名/Cookie 时，按 [公共约定](公共约定.md) 第 4.3 节脱敏后再留作交接说明，正式文档只写可迁移判读。

## 8. 常见失败与排查

| 现象与判定依据 | 可能原因 | 处理 |
| --- | --- | --- |
| 所有 `--selftest` 在导入阶段报缺包（如 `requests`、`paho.mqtt`、`redis`、`boto3`、`websockets`） | 使用了需第三方库的回环/运行模式，或源码未按卡内代码单元完整拼合；`--selftest` 本身应为纯标准库 | 先按 5.5 节只跑 `--selftest`，确认拼合后的单文件顶层层级与卡内一致；需要回环/实时模式时再按卡内精确版本区间安装（如 `requests>=2.32,<3`、`websockets>=12.0,<16`、`httpx>=0.27`）并校验签名/SHA-256；检查后删 `__pycache__` |
| 09 卡退出 1（`E_ARG`）：`plain http api_base is allowed only for loopback mock endpoints` | `<API_BASE>` 用了明文 `http://` 且主机不是 `127.0.0.1`/`::1`/`localhost`；或 `api_base` 含 userinfo/查询串/片段 | 回环 mock 改为 `http://127.0.0.1:<LOCAL_PORT>`；测试账号/真实端点必须用 `https://`；去掉 URL 中的凭据、查询串与片段；不要关闭 TLS 校验绕过 |
| 09 卡退出 3（`E_JSON`/`E_VERIFY`/`E_FRAME`）：配置或响应解析失败、`truncated:true`、超 `<MAX_FRAME>` | 配置文件带 UTF-8 BOM、重复键、`NaN/Infinity`、顶层非对象或 >1 MiB；PowerShell 5 `Out-File` 默认 UTF-16LE/带 BOM；Gist 单文件 >1 MB 或文件数 >300；响应非法 JSON/字段类型不符 | 用 UTF-8 无 BOM 保存配置（PowerShell 7 `-Encoding utf8NoBOM` 或 `[IO.File]::WriteAllText(..., [Text.UTF8Encoding]::new($false))`）；`jq -e . cskf.json` 校验；缩小任务/结果或改用支持分区的后端；保持 `<MAX_FRAME>` 在 1024–4194304 内并两端一致 |
| 09 卡退出 4（`E_AUTH`/`E_PERM`）：401、`invalid_auth`/`token_expired`/`token_revoked`/`unauthorized`、`missing_scope`/`not_in_channel`/403 | 令牌缺失/过期/被吊销；作用域不足（缺 Gist/Issues 写、缺 Slack `channels:history` 或 `chat:write`、Notion 评论能力未开、S3 IAM 未授前缀对象或 KMS）；私有仓库权限不足可能返回 404 | 在平台核对令牌状态、到期日与 scope；按 5.6.2/5.6.3 最小权限补齐到具体资源；Slack 邀请 bot 入测试频道；Notion 开启评论能力；S3 核对前缀与 KMS 权限；修正后复跑 128 卡；若曾泄漏令牌先吊销轮换 |
| 429 限流与 `Retry-After` 处理不如预期：日志重复 `request.rate_limited`/`slack.rate_limited`，或写请求被重复提交 | 客户端间隔过短或未按 `Retry-After` 等待；平台把 429 包在 HTTP 200 的 `ok:false` 中（Slack）或 GitHub 次级限流为 403；写请求在超时/5xx 时不适合重发 | 按 6.2 节：优先 `Retry-After`（封顶 300 秒），其次限流余量/重置时间，否则指数退避+抖动；写请求仅在 429/Slack ratelimited 重试；离线测试用 `--inject 429` 或卡内 mock 验证；真实限流时降低 `max_requests_per_min` 并复跑 128 卡，不硬缩短间隔 |
| 204 被当成失败：客户端报 JSON 解析错误或重试风暴 | 把 204 当 200 解析空响应体；95 卡 204 无 `Content-Type`/`Content-Length`；10/123/124 的 204 也无正文 | 客户端先判状态码：204/304 直接跳过解析、按间隔休眠；95 卡查日志是否为 `poll.empty` 且 `rc=0`；123 检查 `Cache-Control: no-store`；不要因 204 记错误或退出 |
| 409/412/404/410 资源冲突或失效：113 `409`、118 `409`、120/121/122 预检失败、127 过期 URL、09 `410` | 113 测试 bot 仍设置 webhook；118 页面/游标并发更新；队列/桶/表/主题/函数被删除或名称写错；127 预签名 TTL 过期或 nonce 重放；09 资源被删/移 | 113 移除测试 bot webhook 后再轮询；118 重读页面后重试；120–122 核对测试资源名、区域与前缀并重建；127 重新生成 URL、缩短轮询到 `ExpiresIn` 内、检查 nonce；09 按 5.6 重建测试资源并更新 `<CHANNEL_ID>`/`<BUCKET>` |
| 123/124 校验失败：`wrangler.toml` 缺绑定/secret 写在 `vars`；`wrangler deploy --dry-run` 失败；`sam validate` 失败；handler 返回 503/401 | `wrangler.toml` 仍含尖括号占位符或误把 `CHANNEL_TOKEN` 写进 `vars`；D1 迁移未先建表；`.dev.vars` 缺失或权限过宽；SAM 模板参数/运行时/角色写错；`X-Timestamp` 超出 ±300 秒或 HMAC 不符 | 先在临时目录替换占位符，secret 用 `wrangler secret put CHANNEL_TOKEN`，`[vars]` 只留非敏感项；先本地迁移再 `wrangler dev --local`；SAM 按 124 卡模板核对 `Timeout: 30`、`MemorySize: 512`、角色仅表/索引与日志；时钟同步并按 124 卡重新计算 `X-Signature`；校验后删除 `dist/`、`.wrangler/`、`.dev-vars`、`.aws-sam/` |
| 125/126 配置或 ACL 失败：Mosquitto 拒绝启动、客户端 TLS 失败、`ACL DRYRUN` 拒绝、`NOAUTH`/`NOPERM` | 证书 CN/SAN/客户端证书与 CA 不匹配；仍开放匿名或 1883；ACL 用户/客户端 ID/主题前缀不匹配；Redis 未 `user default off`、客户端未带 `--cert`/`--key` 或密码错；键前缀与 ACL 不一致 | 用自建 CA 重新签发并核对证书用途；确认 `require_certificate true`/`allow_anonymous false`、Redis `port 0`/`tls-port`/`tls-auth-clients yes`/`aclfile`；对 Redis 用 `ACL DRYRUN` 逐命令核对 `BLMOVE` 与键前缀；修正后重启测试实例，不临时改开放配置 |
| 128 卡报告异常：退出 1 而非 2、`last_rotated` 过期、findings 全量误报、报告权限未收紧 | 参数/文件/JSON/策略结构错误应退出 1；`last_rotated` 距当前 UTC 超过 `<MAX_ROTATE_DAYS>`；危险 scope 放行列表写成 glob 误解（精确字面量匹配）；`token_env` 写了令牌值而非变量名；POSIX 已存在文件宽松权限未被收紧 | 修正输入或策略后复跑；把 `last_rotated` 改为当前 30 天内日期；`allow_dangerous_scopes` 仅写精确 scope 名；`token_env` 只写环境变量名；POSIX 下确认报告 `0600`、Windows 下核对 NTFS ACL；报告只含四字段，敏感键扫描只报字段路径，若怀疑令牌落入文件，吊销轮换后再清理 |
| 本机残留/端口占用：`8443`/`8787`/`8080`/`8883`/`18080` owned、`__pycache__`/`state`/`dist` 残留、环境变量仍在 | 回环服务端、模拟器或 mock 未停止；实验目录不在 `./cskf-lab-cloud` 或被复制到仓库；`CSKF_*`/`LAB_*` 留在会话或用户环境 | 按第 9 节只停止自建进程（按监听端口查 PID，不按名称误杀）；删除整个实验临时目录并确认路径；退出/新开 shell 后检查 `env | grep '^CSKF_'` 无输出；不要在仓库目录运行生成 `__pycache__`、证书或状态文件 |

## 9. 清理、吊销与回滚

按 D17 的快照与证据规范执行；D17 未交付，计划路径为 `项目文档/代码卡组装/隔离靶场与证据规范.md`。原始输出如需留存，先按 [公共约定](公共约定.md) 第 4.3 节脱敏（去掉令牌、Cookie、`Authorization`、签名 URL、私钥、完整响应体），不提交证书、私钥、令牌、日志与测试数据。清理顺序为「停进程 → 吊销令牌 → 删云资源 → 删本地与系统改动 → 复验」。

1. **停止本地进程与回环监听**：先确认进程都属于本次实验，再按端口查 PID 结束；不要按名称批量结束系统或他人进程。

   ```bash
   # 查看实验相关进程与监听端口（输出仅用于核对，不贴入提交）
   ps -ef | grep -E 'c2server|c2_lambda|云SaaS轮询|telegram_bot_poll|discord_gateway_lab|graph_mail_onedrive_poll|github_issue_gist_actions|slack_poll_lab|notion_poll|dropbox_poll|s3_sqs_channel|azure_blob_queue_channel|gcs_pubsub_channel|mqtt_topic_channel|redis_list_channel|presigned_multipart_channel|audit_saas|mosquitto|redis-server' \
     | grep -v grep || true
   ss -ltnp | grep -E ':(8443|8787|8080|8883|18080|18081|18082|18083|18084|18085)\b' || true
   # 对确认属于本次实验的 PID 逐个结束（示例；替换为核对后的 PID）
   # kill <TARGET_PID>
   # 必要时先优雅停止：95 卡前台 Ctrl+C（Shutdown 5 秒）、各卡 Ctrl+C（状态文件保留）

   # Windows 查看端口与进程（示例）
   # netstat -ano | findstr -E ":(8443|8787|8080|8883|18080)\b"
   # taskkill /PID <TARGET_PID> /F
   ```

   停止后确认上述端口无自建监听、无遗留 `python c2_lambda.py --poll`/服务端进程；若使用了 `wrangler dev --local`、`mosquitto`、`redis-server`，一并停止并确认端口释放。

2. **本地令牌环境与临时文件处置**：清除当前会话与任何未入库配置文件中的令牌；检查环境变量与命令历史没有留下令牌值（只显示变量名/空行）。

   ```bash
   # 清除当前会话变量（逐项 unset；不要在子 shell 里执行后以为全局已清）
   unset CSKF_AUTH_TOKEN CSKF_OPERATOR_TOKEN CSKF_AGENT_TOKEN_SEED \
         CSKF_SAAS_TOKEN CSKF_AWS_ACCESS_KEY_ID CSKF_AWS_SECRET_ACCESS_KEY \
         CSKF_BOT_TOKEN CSKF_SLACK_BOT_TOKEN CSKF_NOTION_TOKEN \
         CSKF_DROPBOX_REFRESH_TOKEN CSKF_APP_SECRET CSKF_CHANNEL_TOKEN \
         CSKF_HMAC_SECRET CSKF_REDIS_PASS LAB_GH_TOKEN LAB_SLACK_TOKEN

   # 新开 shell 或再次核对：期望无 CSKF_* 与测试前缀令牌变量输出
   env | grep -E '^(CSKF_|LAB_GH_TOKEN=|LAB_SLACK_TOKEN=)' || echo 'env clean'
   # 检查临时配置文件不残留令牌（只列文件名与匹配行数，不打印内容）
   grep -RIl -E 'Bearer [A-Za-z0-9._~-]{16,}|(token|secret|password)["'"'"']?[[:space:]]*[:=][[:space:]]*["'"'"'][A-Za-z0-9._~-]{16,}' \
     ./cskf-lab-cloud 2>/dev/null || true
   ```

3. **平台侧吊销与轮换（按已搭建通道逐项执行）**：先在平台管理页吊销/轮换，再删除本地引用；记录吊销时间与 401 复验结果，不复用旧令牌。各通道动作：

   - 113：Bot 管理界面撤销/重置 token；移除测试 bot 的 webhook；退出测试群/频道。
   - 114：删除测试 Webhook；重置 bot token 或删除测试应用；移除 bot 与新增权限；清理测试频道消息。
   - 115：删除/禁用 Entra 测试应用注册与客户端证书；撤销权限同意；移除 Exchange `ApplicationAccessPolicy` 与 `Sites.Selected` 授权；清理密钥库测试证书。
   - 116：吊销/删除 fine-grained PAT 与另一测试账号的短期 classic PAT；删除/归档测试仓库与 Gist；清理 Actions 运行记录、artifact 与协作者。
   - 117：在 App 管理页撤销 token/卸载测试应用；从测试频道移除 bot；删测试消息；删 `<STATE_FILE>`。
   - 118：删除/停用测试集成或撤销 token；取消数据库/页面共享；删除测试页面/数据库。
   - 119：停用/删除测试应用并撤销 refresh token 与 app secret；清空 App Folder 内测试文件；删除 cursor 状态。
   - 120/127：删除测试桶/前缀对象与队列/DLQ（先清空/中止未完成 multipart）；删除工作负载角色/控制端角色与策略；停用/删除测试 KMS 密钥；检查无公共访问与生命周期残留。
   - 121：删除容器/队列内测试数据后删除容器/队列；移除 RBAC 角色分配；删除托管标识或测试资源；关闭公网访问与共享密钥；释放私有终结点。
   - 122：删除测试桶/对象、主题/订阅/死信主题；移除 IAM 绑定；删除测试服务账号/Workload Identity 绑定；确认无长期 JSON 密钥。
   - 123：删除测试 Worker 与路由；删除测试 KV 命名空间与 D1 数据库；删除 secret；清理 `dist/`、`.wrangler/`、`.dev.vars`。
   - 124 与 10：删除 Function URL 配置、函数、执行角色、DynamoDB 测试表与日志组；清理 WAF 规则/并发设置；删除 `.aws-sam/`、`__pycache__`。
   - 125：停止测试 Broker；删除 `./lab-mosquitto` 配置、ACL、证书与持久化数据；停用客户端证书/CA；确认 8883/1883 无监听。
   - 126：停止测试实例；`DEL` 限定命名空间键；删除 `./lab-redis` 配置、ACL 文件与证书；删除/轮换 `<REDIS_USER>` 口令与客户端证书。
   - 128：删除巡检报告（或在保留期内按脱敏后的只读归档保存）、临时 manifest/policy 副本与 `__pycache__`；撤销用于巡检的测试令牌。

4. **删除实验目录、日志、证书与构建产物**：先打印并确认路径只指向本次实验目录，再删除；仓库目录内不得产生或残留这些文件。

   ```bash
   # 路径守卫：只有当前目录名恰为 cskf-lab-cloud 时才删除
   case "$(basename "$PWD")" in
     cskf-lab-cloud)
       rm -rf ./certs ./out ./logs ./state ./lab-mosquitto ./lab-redis \
              ./dist ./.wrangler ./.dev.vars ./.aws-sam ./__pycache__ \
              ./c2server.exe ./c2server ./*.json ./manifest*.json ./policy*.json \
              ./register.json ./poll.out ./cskf.json ./saas*.jsonl ./beacon.jsonl
       rmdir "$PWD" 2>/dev/null || true
       ;;
     *) echo 'refuse: not in cskf-lab-cloud, check path manually' ;;
   esac

   # 若曾在仓库目录误运行，按文件类型/路径检查并只删除自建临时产物（不要删仓库源码）
   # git status --short   # 只用于人工核对，清理前确认不是他人改动
   ```

   说明：95 卡自动生成的 `./certs/ca.crt`、`server.crt`、`server.key` 与 `./out/results.json` 一并删除，私钥不归档；若曾把自签测试 CA 导入系统或测试机信任库，按系统工具从当前用户信任库移除并核对无残留；测试域名解析（hosts 或本地 DNS）恢复原备份。任何通过 PowerShell `Out-File` 生成的 UTF-16/带 BOM 配置文件同样删除。

5. **主机与系统改动回滚**：恢复实验前快照优先；若没有快照，逐项核对：hosts 已还原、临时防火墙规则已删除（如 `Remove-NetFirewallRule -DisplayName 'CSKF-Lab-*'`）、代理设置恢复、无自建计划任务/服务/注册表项/环境变量残留（会话级 `CSKF_*` 与用户级/系统级环境变量都检查）、本地测试 CA 未留在公共信任库、没有额外开放在系统上的 8883/TLS Redis 端口。改动过的系统配置写恢复命令与备份位置，不把未恢复状态留在靶机。

6. **吊销与资源清理复验**：
   - 本地：新会话执行 `env | grep '^CSKF_'` 与 `env | grep -E '^LAB_(GH|SLACK)_TOKEN='` 无输出；上述端口无自建监听；`./cskf-lab-cloud` 不存在；仓库无证书/私钥/日志/状态/`__pycache__`/`dist` 残留。
   - 平台：测试账号资源列表无本次桶/队列/主题/订阅/DB/Worker/函数/表/路由/Webhook/仓库/Gist/频道/消息/文件/邮箱内容；令牌/应用/证书/refresh token/PAT 已吊销或删除；审计中能查到吊销动作与随后 401 复验；审计日志保留到期后自动清理。
   - 令牌吊销复验：若平台仍缓存旧令牌超过预期，按平台文档等待失效传播并用单轮只读请求确认返回 401（退出 4），不继续轮询；不要把旧令牌重新放回环境变量。
   - 证据归档：只保留脱敏后的判读/审计字段截图说明与清理记录（按 D17 交付后的规范）；不归档含令牌、Cookie、签名 URL、私钥或未脱敏响应体的原始输出；正式配方文档只记证据状态，不写单机目录、主机名与运行记录。

## 10. 来源与许可

### 库内文件

- [数据契约](../数据契约.md)：目录和写入边界、代码卡格式、出处与许可写法。
- [写作规范](../写作规范.md)：写法与详尽注释要求。
- [公共约定](公共约定.md)（R-C2X-D02）：占位符表、配置优先级、日志字段、脱敏规则、退出码与错误短码、允许依赖基线。
- [最小HTTP-C2套件](最小HTTP-C2套件.md)（R-C2X-D08）：自研 HTTP(S) C2 闭环配方与 curl 自检序列的写法参照。
- [RED-C2X-HANDOFF.md](../../RED-C2X-HANDOFF.md)：R-C2X-D13 需求行、云与 SaaS 信标套件配方行与组装工作流。
- [协议与帧格式约定](../../知识库/网络流量/控制通道与远程任务/代码卡/协议与帧格式约定.md)（R-C2X-D03）：信封字段、编码、分片与非法帧处理。
- [server/API契约.md](../../知识库/网络流量/控制通道与远程任务/代码卡/server/API契约.md)（R-C2X-D04）：`/register`、`/poll`、`/result`、`/operator/*`、`/healthz`、TLS 与 curl 自检、清理。
- [控制通道与远程任务代码卡 README](../../知识库/网络流量/控制通道与远程任务/代码卡/README.md)、[控制通道与远程任务 README](../../知识库/网络流量/控制通道与远程任务/README.md)：目录导航与卡状态。
- [C2流量与协议特征检测映射](../../知识库/网络流量/控制通道与远程任务/C2流量与协议特征/检测映射.md)、[云身份与OAuth滥用检测映射](../../知识库/云与容器/容器与云原生/云身份与OAuth滥用/检测映射.md)、[控制通道审计隔离与停止条件](../../知识库/网络流量/控制通道与远程任务/控制通道审计隔离与停止条件.md)：云通道与审计检测背景。
- 代码卡 09、10、95 与 113–128 的库内文件均已在第 3.1 节逐张以相对链接列出：`channel/云SaaS轮询.md`、`channel/云函数C2.md`、`server/自研HTTPC2服务端.md`、`cloud/TelegramBot轮询通道.md`、`cloud/Discord网关与Webhook通道.md`、`cloud/Graph邮件与OneDrive轮询.md`、`cloud/GitHub议题Gist与Actions轮询.md`、`cloud/Slack频道轮询与回复.md`、`cloud/Notion数据库页面轮询.md`、`cloud/Dropbox文件轮询通道.md`、`cloud/S3对象与SQS队列通道.md`、`cloud/AzureBlob与Queue通道.md`、`cloud/GCS对象与PubSub通道.md`、`cloud/WorkerKV与D1轮询端点.md`、`cloud/LambdaFunctionURL轮询端点.md`、`cloud/MQTT主题发布订阅通道.md`、`cloud/Redis列表键空间通道.md`、`cloud/预签名URL分块传输通道.md`、`cloud/SaaS令牌权限配额审计脚本.md`。

未交付文档只写计划路径、不建链接：`项目文档/代码卡组装/隔离靶场与证据规范.md`（R-C2X-D17）。

### 核对范围与证据状态

- 本配方证据状态：**文档核对**（2026-12-23）。编写时逐张读了 09、10、95 与 113–128 卡头、占位符/配置表、`构建：`/`校验：`与失败分支，以及 D02 公共约定与 D08 配方格式；未在真实云账号、真实 SaaS 工作区、公网测试域名或端到端隔离靶场中执行本配方的平台路径，未重新抓取云平台官方文档与配额页，不把文档核对写成靶场实测。
- 关联卡自身证据状态均为**文档核对**：09 卡记录本机离线自检 11/11 用例通过、未对真实服务实测；10 卡记录本机 `py_compile` 与 `--selftest` 27 项 PASS、退出码分支实测、未部署到云平台；95 卡记录未编译运行、提供 `--selftest`；113–122、125–127 卡多在编写环境未运行、以 `--selftest`/内存模拟提供离线验证；123/124 为静态配置与本地校验步骤；128 卡编写时未执行 `py_compile` 与审计运行。上述均为各卡内记录，本配方未复跑，统一保持文档核对。
- 云平台配额、限流分档、超时上限、日志字段与权限名称随平台版本/套餐/账号调整；文中数字与 scope 名来自各卡内记录，仅作隔离教学与最小权限设计参照，实际部署前以测试账号控制台、平台官方文档与运行响应头核对。平台审计覆盖范围不同（例如部分数据面/队列操作不在管理审计事件中），检测时需同时看访问日志、指标或实例日志（见第 6.5 节与各卡检测观测）。
- 文中 `sid`、`tid`、主机名、用户名、令牌占位、证书、时间戳、通道 ID、桶/队列/主题/表名与 URL 均为虚构或回环测试值，不含真实云地址、域名、账号 ID、令牌、凭据与密钥。

### 标准与平台文档

RFC 9110（HTTP Semantics）、RFC 6585 第 4 节（429 Too Many Requests）、RFC 8259（JSON）、RFC 9700（OAuth 2.0 Security Best Current Practice，BCP 240）等标准编号与平台官方文档版本以各代码卡文末「来源与许可」为准；本配方本次未重新抓取平台官方页面，因此不在此重复列出外部地址与版本断言，避免把过期配额或文档地址写死。第三方工具（Python、Node.js、Go、OpenSSL、curl、jq、Wrangler、SAM CLI、Mosquitto、Redis、云平台 SDK/SDK 组件）名称、版本与许可归各自发布方所有，仅作出处标注；第三方组件的使用与分发遵守其原许可。

### 许可

本文为项目原创内容，采用 MIT 许可，编写日期 2026-12-23。文中示例与命令只用于已授权的隔离靶场、单机回环或自建测试账号；不提供针对真实目标、他人账号或生产资源的滥用步骤，不含真实令牌、密钥或外部服务地址。

取得日期：2026-12-23。
